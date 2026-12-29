"""A prévia ao vivo: o que está em `skins/NOME` agora, no visor, sem rodar etapa nenhuma e sem gravar nada no projeto nem no jogo.

  projetos()                        -> {projetos: [{nome, titulo}], aviso}, o mexido por último primeiro
  estado(projeto)                   -> {nome, titulo, revisao, estado, aviso, skin, modelos, varredura, alterado, clipe, texturas, efeitos, mudancas, mudancas_total, pendentes, editando, inicial}
  mudancas(projeto, vez)            -> {vez, total, mudancas}: a gravação inteira, quando `estado` só trouxe o começo dela
  textura(projeto, revisao, id)     -> bytes PNG
  efeito(projeto, revisao, id)      -> {quadros: [dataURL], fps, avisos}
Pedido que não dá é ValueError, com o motivo pronto para mostrar.

Quem descobre a mudança é a própria consulta a `estado`: não há thread. Ela olha tamanho e hora dos arquivos, e cada um que mudou entra quando fica quieto por `ESPERA`
e abre inteiro: os prontos aparecem enquanto os outros ainda são escritos. O que está em `Projeto.arquivos_previa` foi publicado inteiro e entra na hora, por cima do pacote;
quando sai de lá, vale o pacote de novo. Arquivo que não abre, ou malha que não combina com o esqueleto, segura só a si mesmo: fica a última versão boa dele.
`gravando` e `erro` dizem que nada novo entrou nesta consulta, e a revisão mostrada continua boa. `editando`: há prévia ou gravação em curso. `inicial`: primeiro retrato, ainda não houve edição.
Efeito se desenha de uma cópia temporária dos arquivos da revisão, que some com ela: não depende do que está sendo escrito.

A revisão é do conteúdo: desfazer uma edição volta à revisão de antes. A skin dela é `mod-vivo<digest>-ch/slot`, que `visor_pacote.obter` acha, então modelo, clipes,
cena e detalhe são as rotas de sempre. As camadas são a prévia e as de `Projeto.novo`: pacote, original e, no que falta ou é igual, o WAD instalado.
Ficam as `REVISOES` últimas de até `PROJETOS` projetos, só com o que difere do jogo; arquivo igual entre revisões é o mesmo objeto.
O que sai para a página são ids: nenhum caminho entra por pedido.

`mudancas` diz tudo o que mudou, a mais recente primeiro: {id, vez, revisao, tipo, nome, acao, vista, alvo, clipe, aviso}. `vez` conta as gravações; as de maior `vez` são da última,
que teve `mudancas_total` itens: `estado` traz até `MOSTRA`, e `mudancas` a dá inteira.
`vista` é onde ver (modelo, textura, efeito) e `alvo` o id nela; sem `vista`, `aviso` diz por que a prévia não mostra. Som, dado do jogo e código não trocam a revisão.
Código de etapa nunca roda aqui: compara-se o arquivo e o carimbo que `./f construir` deixa em `trabalho/construido.json`.
`pendentes`, {total, nomes} ou None: o que já mudou no disco e ainda não virou revisão.
`modelos`, [{modelo, skin, arquivos}]: o principal e os que o jogo carrega junto, como a sombra; `arquivos` dá a cada clipe o nome que `./f folha` usa.
`varredura`, {quando, velha, lacunas, achados} ou None: o que a última construção achou, com o clipe e o quadro do visor. `velha`: o pacote foi gravado depois dela.
"""
import copy
import hashlib
import io
import json
import math
import os
import re
import stat
import threading
import time
from collections import OrderedDict
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

try:
    from compression import zstd
except ImportError:                                                     # antes do Python 3.14 a prévia guarda os blocos crus
    zstd = None

from . import estudo, formatos as fm, grafo, projeto as pj, visor_mudancas as vm, visor_pacote as vp
from .base import cor
from .base.catalogo import categoria
from .visor_catalogo import ACOES
from .visor_mudancas import GRAFO, MATERIAL, SKIN, TIPOS, VFX           # noqa: F401  nomes que já eram daqui
from .visor_projecao import VISTAS

MB = 1 << 20
ESPERA = .6                                                             # s sem um arquivo mudar para considerar que a gravação dele acabou
GRUDA = 20.                                                             # s, depois da última gravação oficial, em que a prévia do que ela ainda não refez continua à vista
REPETE = 10.                                                            # s até tentar de novo o que falhou sem o projeto mudar (jogo atualizando, por exemplo)
REVISOES, PROJETOS, PRONTOS = 6, 3, 12                                  # numa escrita longa saem várias por minuto, e a página ainda está abrindo a anterior
MOSTRA, GUARDA = 60, 300                                                # mudanças em cada resposta e na memória de um projeto; a última gravação fica sempre inteira
MAX_ARQUIVO, MAX_ITENS, MAX_GUARDADO, MAX_PRONTO = 256 * MB, 20_000, 512 * MB, 64 * MB
VAZIO = 'Nenhum projeto em skins/. Crie um com ./f iniciar NOME --campeao annie --skin 0 e depois ./f extrair NOME.'
FALHAS = (*vp.FALHAS, MemoryError, ZeroDivisionError)
_TRAVA, _DESENHO = threading.RLock(), threading.Lock()                  # a primeira é só do registro, e nunca espera por leitura nem desenho; efeito se desenha um por vez
_ESTADOS, _PRONTOS = OrderedDict(), OrderedDict()


class _Mudou(Exception):
    """O projeto foi gravado enquanto era lido."""


class _Ruins(Exception):
    """{caminho: por que este arquivo não pode entrar}."""


# ------------------------------------------------------------------ os projetos
def _pastas():
    try:
        with os.scandir(pj.SKINS) as L:
            return {x.name: pj.SKINS / x.name for x in L if not x.name.startswith('.') and x.is_dir(follow_symlinks=False) and (pj.SKINS / x.name / 'skin.toml').is_file()}
    except OSError:
        return {}


def _abrir(nome):
    """-> Projeto só de leitura. Só abre nome que está na lista: o texto do pedido nunca vira caminho."""
    pasta = _pastas().get(nome) if isinstance(nome, str) else None
    if pasta is None:
        raise ValueError('projeto desconhecido: ' + (vp._texto(nome, 60) or 'sem nome'))
    try:
        return pj.Projeto(str(pasta), leitura=True)
    except FALHAS as e:
        raise ValueError(f'skin.toml não abre: {str(e)[:200] or type(e).__name__}') from None


def _titulo(P, nome):
    return vp._texto(P.cfg.get('titulo')) or nome


def _varrer(raiz):
    """Os arquivos que o visor abre e os outros, cada um {caminho interno: (hora, tamanho, inode, caminho no disco)}. Atalho para fora da pasta não é seguido."""
    r, outros, fila = {}, {}, [(raiz, '')]
    while fila:
        pasta, rel = fila.pop()
        try:
            with os.scandir(pasta) as L:
                for x in L:
                    if x.name.startswith('.'):
                        continue
                    if x.is_dir(follow_symlinks=False):
                        fila.append((x.path, rel + x.name + '/'))
                    elif x.is_file(follow_symlinks=False):
                        s = x.stat(follow_symlinks=False)
                        (r if x.name.rsplit('.', 1)[-1].lower() in TIPOS else outros)[(rel + x.name).lower()] = s.st_mtime_ns, s.st_size, s.st_ino, x.path
        except FileNotFoundError:                                       # ainda não construído, ou a pasta trocada neste instante
            continue
        if len(r) > MAX_ITENS:
            raise ValueError(f'o projeto tem mais de {MAX_ITENS} arquivos do jogo')
    return r, outros


CAMADAS = 'pacote', 'outros', 'original', 'previa'


def _previa(P, pacote):
    """O que o agente publicou e ainda não construiu, como em `_varrer`. Quem decide o que vale é `Projeto`."""
    r = {}
    for rel, x in P.arquivos_previa(pacote=pacote).items():
        try:
            s = os.stat(x, follow_symlinks=False)
        except FileNotFoundError:                                       # retirado neste instante
            continue
        if stat.S_ISREG(s.st_mode) and rel.rsplit('.', 1)[-1].lower() in TIPOS:
            r[rel.lower()] = s.st_mtime_ns, s.st_size, s.st_ino, str(x)
    return r


def _assinar(P):
    """O que está no disco agora, sem ler conteúdo: compara-se com `==`."""
    s = (P.pasta / 'skin.toml').stat()
    pacote, outros = _varrer(P.pacote)
    return dict(toml=(s.st_mtime_ns, s.st_size, s.st_ino), pacote=pacote, outros=outros, original=_varrer(P.original)[0], previa=_previa(P, outros | pacote))      # o resto do original são as cópias .png de `extrair`


def _hora(A, camadas=('pacote',)):
    return max((x[0] for k in camadas for x in A[k].values()), default=0)


def projetos():
    L = []
    for nome, pasta in _pastas().items():
        titulo, hora = nome, 0
        try:
            hora = (pasta / 'skin.toml').stat().st_mtime_ns
            P = _abrir(nome)
            titulo, hora = _titulo(P, nome), max(hora, _hora(dict(pacote=_varrer(P.pacote)[0])))
        except (ValueError, OSError):                                   # continua na lista: `estado` diz o que há de errado
            pass
        L.append((-hora, nome, titulo))
    return dict(projetos=[dict(nome=n, titulo=t) for _, n, t in sorted(L)], aviso='' if L else VAZIO)


# ------------------------------------------------------------------ ler
def _ler(x):
    if x[1] > MAX_ARQUIVO:
        raise ValueError(f'{os.path.basename(x[3])} passa de {MAX_ARQUIVO // MB} MiB')
    try:
        with open(x[3], 'rb') as f:
            d = f.read(x[1] + 1)
            s = os.fstat(f.fileno())
    except FileNotFoundError:
        raise _Mudou from None
    if (s.st_mtime_ns, s.st_size, s.st_ino) != x[:3] or len(d) != x[1]:
        raise _Mudou
    return d


def _guardar(d):
    """O bloco como `visor_pacote` os guarda, comprimido quando compensa."""
    if zstd is not None and len(z := zstd.compress(d, 1)) < .9 * len(d):
        return (0, 0, len(z), len(d), 3), z
    return (0, 0, len(d), len(d), 0), d


def _conteudo(g):
    return bytes(fm._nucleo().wad_abrir(*g))


def _abre(rel, d, skl):
    """Escrita parcial não vira revisão: cada arquivo novo tem de abrir inteiro."""
    tipo = rel.rsplit('.', 1)[-1]
    try:
        if tipo == 'skn':
            vp._nucleo(fm.ler_skn, d)
        elif tipo == 'skl':
            vp._nucleo(fm.ler_skl, d)
        elif tipo == 'bin':
            vp._nucleo(fm.Bin, d)
        elif tipo == 'anm' and skl is not None:
            vp._nucleo(fm.ler_anm, d, skl)
        elif tipo in ('tex', 'dds'):
            vp._nucleo(cor._abrir_tex, d)
        elif tipo == 'scb':
            _, faces, _, n = fm._scb(d)
            if len(d) < faces + 100 * n:
                raise ValueError('arquivo cortado')
        elif not d:
            raise ValueError('arquivo vazio')
    except Exception as e:                                              # o leitor recusa de muitos jeitos, e todos querem dizer a mesma coisa
        raise ValueError(f'{rel.rsplit("/", 1)[-1]} não abre: {str(e)[:160] or type(e).__name__}') from None


def _camadas(P, A, antes):
    """{caminho: arquivo que vale}. Cada um: hora, digest, `guardado` (None se é igual ao do jogo), `mudou` (difere do original e do jogo) e `novo` (não veio da revisão anterior)."""
    jogo, r, total = fm.Wad(estudo.wad_catalogo(P.wad.lower())), {}, 0
    velho = antes.arquivos if antes else {}
    for rel in A['original'].keys() | A['pacote'].keys() | A['previa'].keys():
        x, o = A['previa'].get(rel) or A['pacote'].get(rel), A['original'].get(rel)
        chave = x and x[:3], o and o[:3]
        if (v := velho.get(rel)) and v.chave == chave:
            r[rel] = v
        else:
            d, h = _ler(x or o), fm.hash_caminho(rel)
            g = vm.digest(d)
            b = jogo.blocos.get(h)
            igual = b is not None and b[3] == len(d) and jogo.ler(h) == d
            mudou = x is not None and not igual and not (o and o[1] == len(d) and _ler(o) == d)
            mesmo = v and v.digest == g and (v.guardado is None) == igual       # só regravado: o conteúdo já está guardado, e já se sabe que abre
            r[rel] = SimpleNamespace(chave=chave, hora=(x or o)[0], digest=g, hash=h, guardado=v.guardado if mesmo else None if igual else _guardar(d), mudou=mudou, conferido=x is None or igual or bool(mesmo and v.conferido))
        total += r[rel].guardado[0][2] if r[rel].guardado else 0
        if total > MAX_GUARDADO:
            raise ValueError(f'o projeto passa de {MAX_GUARDADO // MB} MiB de arquivos diferentes do jogo')
    return r, jogo


def _outros(P, A, jogo, antes):
    """O que o pacote leva e o visor não abre: só o digest, para dizer que mudou."""
    r, velho = {}, antes.outros if antes else {}
    for rel, x in A['outros'].items():
        v = velho.get(rel)
        if not v or v.chave != x[:3]:
            o, h = P.original / rel, fm.hash_caminho(rel)
            if x[1] > MAX_ARQUIVO:                                      # grande demais para comparar: vale a hora
                v = SimpleNamespace(chave=x[:3], hora=x[0], digest=x[:3], mudou=True)
            else:
                d = _ler(x)
                igual = o.is_file() and o.stat().st_size == len(d) and o.read_bytes() == d or h in jogo.blocos and jogo.blocos[h][3] == len(d) and jogo.ler(h) == d
                v = SimpleNamespace(chave=x[:3], hora=x[0], digest=vm.digest(d), mudou=not igual)
        r[rel] = v
    return r


def _slot(P, modelo='principal'):
    m = re.fullmatch(r'data/characters/(\w+)/skins/skin(\d+)\.bin', P.cfg['modelo'][modelo].get('bin', '').lower())
    if not m:
        raise ValueError(f'skin.toml sem o `bin` do modelo {modelo}: não se sabe que skin ele troca')
    return f'{m[1]}/{int(m[2])}'


def _conferir_modelo(P, F, base):
    """Malha e esqueleto gravados em momentos diferentes não se encaixam: a malha não pode citar influência que o esqueleto não tem."""
    ch, skin = base.split('/')
    a = cor.Ficha(F, ch, int(skin)).aspecto()
    skl, v = fm.ler_skl(F.bytes(a['skl'])), fm.ler_skn(F.bytes(a['skn']))['v']
    if len(v) and (usa := v['b'][v['w'] > 0]).size and int(usa.max()) >= len(skl.influencias):
        raise ValueError(f'a malha usa a influência {int(usa.max())} e o esqueleto tem {len(skl.influencias)}: falta gravar um dos dois')


def _outros_modelos(P, nome, digest, B, avisos):
    """{modelo: Skin} do que o jogo carrega junto com o principal. O que não abre é dito e não esconde o resto."""
    r = {}
    for k in P.cfg['modelo']:
        if k == 'principal':
            continue
        try:
            s = vp.viva(digest, _slot(P, k), B, f'{_titulo(P, nome)}, {k}', P.cfg.get('versao'), P.cfg.get('autor'))
            F = s.fonte()
            try:
                _conferir_modelo(P, F, s.ficha['base'])
            finally:
                F.fecha()
            r[k] = s
        except FALHAS as e:
            avisos.append(f'{k}: {str(e)[:160] or type(e).__name__}')
    return r


# ------------------------------------------------------------------ o que a construção achou
def _nomes_dos_clipes(P):
    """{modelo: {nome curto do arquivo: [clipes do grafo que o tocam]}}. O nome curto é o de ./f folha e da varredura."""
    N, r = pj.ProjetoExportado(str(P.pasta), leitura=True), {}
    for m in N.modelos():
        toca = grafo.tocados(N, m)
        r[m] = {n: [estudo.nome(h) for h in toca.get(c.lower(), ())] for n, c in N.curtos(m).items()}
    return r


def _achado(x, nomes):
    modelo, _, arquivo = x['clipe'].rpartition(':')
    L = nomes.get(modelo := modelo or 'principal', {}).get(arquivo, [])
    vista = f'foto-{x["vista"]}' if f'foto-{x.get("vista")}' in VISTAS else x.get('vista')      # as da folha que têm o mesmo nome de outra câmera do visor
    clipe = next((n for n in L if n.lower() == arquivo), L[0] if L else None)
    return dict(modelo=modelo, clipe=clipe, acao=ACOES.get(categoria(arquivo), 'outro'), arquivo=arquivo, quadro=int(x['quadro']), diz=str(x['diz']), valor=x['valor'], un=x['un'], original=x.get('original'),
                riot=x.get('riot'), defeito=bool(x['defeito']), motivo=x.get('aceito') or None, mudou=x.get('mudou') or '', vista=vista if vista in VISTAS else None, mais=[str(c) for c in x.get('clipes', [])[1:]])


def _varredura(E, P):
    """O laudo da última construção. None se não há: o projeto nunca foi construído inteiro."""
    try:
        s = os.stat(f := P.trabalho / 'varredura.json')
        if E.laudo is None or E.laudo[0] != (s.st_mtime_ns, s.st_size):
            r, nomes = json.loads(f.read_text(encoding='utf8')), _nomes_dos_clipes(P)
            E.laudo = (s.st_mtime_ns, s.st_size), dict(quando=s.st_mtime_ns // 1_000_000, lacunas=[str(x) for x in r['lacunas']], achados=[_achado(x, nomes) for x in r['achados']])
    except FileNotFoundError:
        return None
    except FALHAS:                                                      # sendo escrita agora, ou de outra versão: fica a anterior
        if E.laudo is None:
            return None
    return E.laudo[1] | dict(velha=any(x.mudou and x.hora > E.laudo[0][0] for x in E.ultimo.arquivos.values()))


def _lados(rel, R, antes, jogo, A):
    """-> (conteúdo que vale agora, o que valia), None se não havia."""
    de = lambda x: x and x.guardado and _conteudo(x.guardado)
    base = de(antes.arquivos.get(rel)) if antes else _ler(A['original'][rel]) if rel in A['original'] else None
    h = fm.hash_caminho(rel)
    do_jogo = jogo.ler(h) if h in jogo.blocos else None                 # vale quando o arquivo é igual ao do jogo ou saiu do projeto
    return de(R.arquivos.get(rel)) or do_jogo, base or do_jogo


def _efeitos(P, nome, arquivos, avisos):
    """[{id, nome}] de `visor_efeito.listar`, os que usam arquivo mexido por último primeiro. `arquivos` de cada um é opcional."""
    try:
        from . import visor_efeito
    except ImportError:
        avisos.append('a prévia de efeitos não está disponível nesta versão')
        return []
    try:
        L = [SimpleNamespace(id=vm.ident(nome, 'efeito', str(x['id'])), nome=vp._texto(x['nome']) or 'Efeito', dele=x['id'], arquivos=frozenset(str(a).lower() for a in x.get('arquivos') or ())) for x in visor_efeito.listar(P)]
    except FALHAS as e:                                                 # efeito que não se lê não esconde o modelo
        avisos.append(f'efeitos não listados: {str(e)[:160] or type(e).__name__}')
        return []
    return sorted(L, key=lambda e: -max((arquivos[a].hora for a in e.arquivos if a in arquivos and arquivos[a].mudou), default=0))


# ------------------------------------------------------------------ o que já pode entrar
def _assentar(E, A, P):
    """A assinatura do que já pode valer. Arquivo ainda sendo escrito, ou que já se viu que não abre, fica como na revisão atual; `E.falta` diz se há o primeiro caso."""
    base, agora, vistos, V, presos = E.ultimo and E.ultimo.assinatura, time.monotonic(), {}, dict(toml=A['toml']), set()
    E.falta = False
    velho = lambda c: base[c] if base else {}

    def segura(c, rel):
        if rel in velho(c):
            V[c][rel] = velho(c)[rel]
        else:
            V[c].pop(rel, None)
        if c == 'pacote':
            presos.add(rel)
    for c in CAMADAS:
        V[c] = dict(A[c])
        for rel in A[c].keys() | velho(c).keys():
            x = A[c].get(rel)
            if x == velho(c).get(rel) or c == 'previa':                 # a prévia já chega inteira
                continue
            desde = E.vistos[c, rel][1] if (c, rel) in E.vistos and E.vistos[c, rel][0] == x else agora
            vistos[c, rel] = x, desde
            if agora - desde < ESPERA and not (base is None and x and time.time() - x[0] / 1e9 >= ESPERA):
                E.falta = True
                segura(c, rel)
    E.vistos = vistos
    E.modelo = sorted((c, rel, x[:3]) for c in CAMADAS for rel, x in V[c].items() if rel.endswith(('.skn', '.skl')))
    E.ruins = {k: r for k, r in E.ruins.items() if A[k[0]].get(k[1]) == r[0] and r[1] in (None, E.modelo)}      # mudou ele, ou o modelo com que não combinava: tenta de novo
    for c, rel in E.ruins:
        segura(c, rel)
    # A primeira gravação oficial tira o lote inteiro da prévia. Cada arquivo fica nela até o oficial dele entrar, ou até a construção parar sem o refazer.
    # Com o pacote de quando ela valia, `Projeto` ainda a oferece se só foi superada; retirada ou vencida, não, e aí ela sai na hora.
    if A['previa']:
        E.gruda, E.sob = 0, A['outros'] | A['pacote']
    elif E.sob is None or not P.arquivos_previa(pacote=E.sob):
        E.gruda, E.sob = 0, None
    elif any(c == 'pacote' and (c, rel) not in E.ruins for c, rel in vistos):
        E.gruda = agora + GRUDA
    for rel, x in velho('previa').items():
        if rel not in A['previa'] and (rel in presos or agora < E.gruda and A['pacote'].get(rel) == base['pacote'].get(rel)):
            V['previa'][rel] = x
    return V


def _recusar(E, V, ruins):
    """Anota os arquivos que não podem entrar. False se não há o que segurar."""
    novos = {}
    for rel, motivo in ruins.items():
        c = next((c for c in ('previa', 'pacote', 'original') if rel in V[c]), None)
        if c and (c, rel) not in E.ruins:
            novos[c, rel] = V[c][rel], E.modelo if rel.endswith(('.skn', '.skl', '.anm', '.bin')) else None, motivo
    E.ruins |= novos
    return bool(novos)


def _espelhar(P, A, arquivos, antes):
    """-> (pasta temporária, projeto que a tem por pacote). Só leva o que difere do jogo; arquivo igual ao da revisão anterior é o mesmo no disco."""
    tmp = pj.temporaria('vivo')
    for rel in A['pacote'].keys() | A['previa'].keys():
        x, f = arquivos[rel], Path(tmp.name) / rel
        if not x.guardado:
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        try:
            if not (antes and antes.espelho and antes.arquivos.get(rel) is x):
                raise FileNotFoundError
            os.link(Path(antes.espelho.name) / rel, f)
        except OSError:                                                 # novo, ou disco sem ligação entre arquivos
            f.write_bytes(_conteudo(x.guardado))
            os.utime(f, ns=(x.hora, x.hora))
    Q = copy.copy(P)
    Q.pacote, Q.arquivos_previa = Path(tmp.name), lambda pacote=None: {}
    return tmp, Q


# ------------------------------------------------------------------ o retrato
def _retratar(nome, P, A, antes):
    avisos = []
    arquivos, jogo = _camadas(P, A, antes)
    try:
        pega = lambda rel: _conteudo(x.guardado) if (x := arquivos.get(rel)) and x.guardado else jogo.ler(rel) if fm.hash_caminho(rel) in jogo.blocos else None
        rel = P.rel('principal', 'skl').lower()
        d = pega(rel)
    except KeyError as e:
        raise ValueError(f'skin.toml sem {e} no modelo principal') from None
    ruins = {}

    def abre(rel, *a):
        try:
            _abre(rel, *a)
        except ValueError as e:
            ruins[rel] = str(e)
    if d:
        abre(rel, d, None)
    if ruins:
        raise _Ruins(ruins)
    skl = fm.ler_skl(d) if d else None
    for rel, x in arquivos.items():
        if not x.conferido:
            abre(rel, _conteudo(x.guardado), skl)
            x.conferido = rel not in ruins
    if ruins:
        raise _Ruins(ruins)
    novos = {rel for rel, x in arquivos.items() if not antes or antes.arquivos.get(rel) is not x}
    B = {x.hash: (x.guardado, x.digest) for x in arquivos.values() if x.guardado}
    base = _slot(P)
    digest = hashlib.blake2b(b''.join([repr((nome, base, _titulo(P, nome), P.cfg.get('versao'))).encode(), *(h.to_bytes(8, 'little') + B[h][1] for h in sorted(B))]), digest_size=10).hexdigest()
    R = SimpleNamespace(revisao=digest, assinatura=A, arquivos=arquivos, outros=_outros(P, A, jogo, antes), mudancas=[], skin=None, efeitos=[], mudos=[], ultimo=(None, None), volta=[], clipe=None, avisos=avisos, espelho=None, projeto=None, inicial=antes is None)
    try:
        R.espelho, R.projeto = _espelhar(P, A, arquivos, antes)
    except OSError as e:
        avisos.append(f'efeitos não listados: {str(e)[:160] or type(e).__name__}')
    for e in _efeitos(R.projeto, nome, arquivos, avisos) if R.projeto else ():
        (R.mudos if vm.mudo(e, arquivos, _conteudo) else R.efeitos).append(e)
    def culpa(e, *tipos):
        """O conjunto não fecha: quem entrou agora espera, e o resto segue."""
        L = [rel for rel in novos if rel.endswith(tipos) and vm.dono(rel, SimpleNamespace(ch=base.split('/')[0])) is None]
        return _Ruins(dict.fromkeys(L, str(e))) if L else e
    try:
        skin = vp.viva(digest, base, B, _titulo(P, nome), P.cfg.get('versao'), P.cfg.get('autor'))
    except ValueError as e:
        raise culpa(e, '.skn', '.skl', '.bin') from None
    F = skin.fonte()
    try:
        try:
            _conferir_modelo(P, F, base)
        except ValueError as e:
            raise culpa(e, '.skn', '.skl') from None
        ficha = cor.Ficha(F, base.split('/')[0], int(base.split('/')[1]))
        partes = {k: vm.partes(*_lados(k, R, antes, jogo, A)) for k in vm.diferem(R, antes)[0] if k.endswith('.bin')}
        R.ultimo, R.volta = vm.ultimo(R, antes, partes, ficha)
        R.efeitos.sort(key=lambda e: R.volta.index(e.id) if e.id in R.volta else len(R.volta))
        if R.ultimo[0] and R.ultimo[1] == 'animacao' and R.ultimo[0].endswith('.anm') and R.ultimo[0] in arquivos:
            R.clipe = vm.clipes(ficha).get(fm.hash_caminho(R.ultimo[0]))
            if R.clipe is None:
                de = vm.dono(R.ultimo[0], ficha)
                avisos.append((f'{de}: ' if de else '') + f'{R.ultimo[0].rsplit("/", 1)[-1]} mudou, mas nenhum clipe do grafo desta skin o toca')
        R.mudancas = vm.listar(R, antes, partes, jogo, A, ficha, P)
    finally:
        F.fecha()
    R.skin, R.modelos = skin, dict(principal=skin, **_outros_modelos(P, nome, digest, B, avisos))
    try:
        R.nomes = {m: {clipe: arquivo for arquivo, L in C.items() for clipe in L} for m, C in _nomes_dos_clipes(P).items()}
    except FALHAS as e:                                                 # sem os nomes, só o texto copiado perde o comando
        avisos.append(f'nomes dos clipes não lidos: {str(e)[:160] or type(e).__name__}')
        R.nomes = {}
    L = sorted(((-x.hora, rel) for rel, x in arquivos.items() if x.mudou and rel.endswith(('.tex', '.dds'))))
    R.texturas = [SimpleNamespace(id=vm.ident(nome, 'textura', rel), nome=rel.rsplit('/', 1)[-1], rel=rel) for _, rel in L]
    if not any(x.mudou for x in (*arquivos.values(), *R.outros.values())):
        avisos.append('nada construído ainda: a imagem é a da skin original')
    for c in ('pacote', 'outros', 'original'):                          # o que entrou agora tem de ser o que ainda está no disco; o resto pode seguir mudando
        for rel, x in A[c].items():
            if (not antes or antes.assinatura[c].get(rel) != x) and _no_disco(x[3]) != x[:3]:
                raise _Mudou
    if _no_disco(P.pasta / 'skin.toml') != A['toml']:
        raise _Mudou
    return R


def _no_disco(f):
    try:
        s = os.stat(f, follow_symlinks=False)
    except FileNotFoundError:
        return None
    return s.st_mtime_ns, s.st_size, s.st_ino


def _peso():
    """Bytes guardados por todas as revisões, contando uma vez o arquivo que elas partilham."""
    return sum(len(g[1]) for g in {id(x.guardado): x.guardado for E in _ESTADOS.values() for R in E.revisoes.values() for x in R.arquivos.values() if x.guardado}.values())


def _soltar(R):
    for s in R.modelos.values():
        vp.tirar_viva(s.ficha['id'])


def _aceitar(E, R):
    with _TRAVA:
        E.revisoes.pop(R.revisao, None)
        E.revisoes[R.revisao] = E.ultimo = R
        for s in R.modelos.values():
            vp.por_viva(s)
        while len(E.revisoes) > REVISOES:
            _soltar(E.revisoes.popitem(last=False)[1])
        while _peso() > MAX_GUARDADO:                                   # a que acabou de entrar nunca sai
            dono = next((x for x in _ESTADOS.values() if len(x.revisoes) > (x is E)), None)
            if dono is None:
                break
            _, velha = dono.revisoes.popitem(last=False)
            _soltar(velha)
            if velha is dono.ultimo:
                dono.ultimo = None


def _estado(nome):
    with _TRAVA:
        E = _ESTADOS.get(nome)
        if E is None:
            E = _ESTADOS[nome] = SimpleNamespace(nome=nome, trava=threading.Lock(), titulo=nome, ultimo=None, revisoes=OrderedDict(), aberto=time.monotonic(), vistos={}, ruins={}, modelo=None, falta=False, gruda=0, sob=None, falha=None, mudancas=[], vez=0, pendentes=None, fontes=None, feito=None, carimbos=None, laudo=None, laudo_atual=None)
        _ESTADOS.move_to_end(nome)
        while len(_ESTADOS) > PROJETOS:
            for R in _ESTADOS.popitem(last=False)[1].revisoes.values():
                _soltar(R)
        return E


def _anotar(E, itens, revisao):
    if itens:
        with _TRAVA:
            E.vez += 1
            E.mudancas = vm.anotar(E.mudancas, itens, E.vez, revisao, GUARDA)


def _mostrar(E, itens):
    R = E.ultimo
    return vm.mostrar(itens, {x.id for x in (*R.texturas, *R.efeitos)} if R else set(), E.feito)


def _corpo(E, estado, aviso=''):
    with _TRAVA:
        R = E.ultimo
        if R:
            for s in R.modelos.values():
                vp.por_viva(s)                                          # `visor_pacote.limpar` pode tê-la esquecido
        par = lambda L: [dict(id=x.id, nome=x.nome) for x in L]
        return dict(nome=E.nome, titulo=E.titulo, revisao=R.revisao if R else '', estado=estado, aviso='. '.join(filter(None, [aviso, *(R.avisos if R else [])])), skin=R.skin.ficha if R else None,
                    modelos=[dict(modelo=m, skin=s.ficha, arquivos=R.nomes.get(m, {})) for m, s in R.modelos.items()] if R else [], varredura=E.laudo_atual if R else None,
                    alterado=R.ultimo[1] if R else None, clipe=R.clipe if R else None, texturas=par(R.texturas) if R else [], efeitos=par(R.efeitos) if R else [], mudancas=_mostrar(E, E.mudancas[:MOSTRA]),
                    mudancas_total=sum(x['vez'] == E.vez for x in E.mudancas), pendentes=E.pendentes,
                    editando=bool(E.falta or R and R.assinatura['previa']), inicial=bool(R and R.inicial))


def estado(projeto):
    """Nunca espera por outra leitura do mesmo projeto: quem chega no meio recebe a revisão anterior como `gravando`."""
    if not isinstance(projeto, str) or projeto not in _pastas():
        _abrir(projeto)                                                 # recusa com o motivo
    E = _estado(projeto)
    if not E.trava.acquire(blocking=False):
        return _corpo(E, 'gravando', '' if E.ultimo else 'Abrindo o projeto')
    try:
        V = None
        try:
            P = _abrir(projeto)
            carimbos = vm.carimbos(P)                                     # antes de olhar o pacote: o que a etapa gravou já está nele quando ela carimba
            E.titulo, A = _titulo(P, projeto), _assinar(P)
            E.pendentes = vm.faltam(E.ultimo and E.ultimo.assinatura, A)
            codigo, E.fontes, E.feito = vm.codigo(P, E.fontes)
            _anotar(E, codigo, E.ultimo.revisao if E.ultimo else '')
            V, entrou, agora = _assentar(E, A, P), False, time.monotonic()
            if E.ultimo is None and E.falta and agora - E.aberto < ESPERA:
                return _corpo(E, 'gravando')
            while not (E.ultimo and E.ultimo.assinatura == V):
                if E.falha and E.falha[0] == V and agora - E.falha[2] < REPETE:
                    return _corpo(E, 'erro', E.falha[1])
                try:
                    R = _retratar(projeto, P, V, E.ultimo)
                except _Ruins as x:
                    if not _recusar(E, V, x.args[0]):
                        raise ValueError(next(iter(x.args[0].values()))) from None
                    V = _assentar(E, A, P)
                    continue
                _aceitar(E, R)
                _anotar(E, R.mudancas, R.revisao)
                entrou = True
            E.falha, E.pendentes, E.laudo_atual = None, vm.faltam(E.ultimo.assinatura, A), _varredura(E, P)
            ruins = '. '.join(dict.fromkeys(m for *_, m in E.ruins.values()))
            if not (E.falta or ruins):                                  # só com tudo aceito se sabe se a etapa deu em algo
                etapas, E.carimbos = vm.etapas(E.ultimo, E.carimbos, *carimbos)
                _anotar(E, etapas, E.ultimo.revisao)
            return _corpo(E, 'pronto' if entrou or not (E.falta or ruins) else 'erro' if ruins else 'gravando', ruins)
        except _Mudou:
            E.vistos = {}
            return _corpo(E, 'gravando')
        except FALHAS as e:
            E.falha = V, str(e)[:300] or type(e).__name__, time.monotonic()
            return _corpo(E, 'erro', E.falha[1])
    finally:
        E.trava.release()


def mudancas(projeto, vez):
    with _TRAVA:
        E = _ESTADOS.get(projeto) if isinstance(projeto, str) else None
        L = [x for x in E.mudancas if str(x['vez']) == str(vez)] if E else []
        if not L:
            raise ValueError('esta gravação não está mais na memória. Peça o estado do projeto de novo')
        return dict(vez=L[0]['vez'], total=len(L), mudancas=_mostrar(E, L))


# ------------------------------------------------------------------ textura e efeito de uma revisão
def _pegar(projeto, revisao, ident, lista):
    with _TRAVA:
        E = _ESTADOS.get(projeto) if isinstance(projeto, str) else None
        R = E.revisoes.get(revisao) if E and isinstance(revisao, str) else None
        if R is None:
            raise ValueError('esta revisão não está mais na memória. Peça o estado do projeto de novo')
        x = next((x for x in getattr(R, lista) if x.id == ident), None)
        if x is None:
            raise ValueError('id desconhecido nesta revisão')
        return E, R, x


def _pronto(chave, conta):
    """O que já foi feito para (projeto, revisão, id), os usados por último. A chave tem a revisão: conteúdo novo nunca responde com o velho."""
    with _TRAVA:
        if chave in _PRONTOS:
            _PRONTOS.move_to_end(chave)
            return _PRONTOS[chave][0]
    r = conta()
    n = len(r) if isinstance(r, bytes) else sum(map(len, r['quadros']))
    with _TRAVA:
        if n <= MAX_PRONTO:
            _PRONTOS[chave] = r, n
        while len(_PRONTOS) > PRONTOS or sum(x[1] for x in _PRONTOS.values()) > MAX_PRONTO:
            _PRONTOS.popitem(last=False)
    return r


def textura(projeto, revisao, id):
    _, R, x = _pegar(projeto, revisao, id, 'texturas')

    def conta():
        s = io.BytesIO()
        Image.fromarray(vp._nucleo(cor._abrir_tex, _conteudo(R.arquivos[x.rel].guardado))).save(s, 'PNG', compress_level=3)
        return s.getvalue()
    return _pronto((projeto, revisao, x.id), conta)


def efeito(projeto, revisao, id):
    """Desenha da cópia da revisão: o projeto pode estar sendo gravado."""
    _, R, x = _pegar(projeto, revisao, id, 'efeitos')

    def conta():
        from . import visor_efeito
        try:
            r = visor_efeito.renderizar(R.projeto, x.dele)
        except FALHAS as e:
            raise ValueError(f'{x.nome}: {str(e)[:200] or type(e).__name__}') from None
        quadros, fps = r.get('quadros'), r.get('fps')
        if not isinstance(quadros, list) or not all(isinstance(q, str) and q.startswith('data:image/') for q in quadros) or not isinstance(fps, (int, float)) or not math.isfinite(fps) or fps <= 0:
            raise ValueError(f'{x.nome}: o desenho do efeito não veio no formato esperado')
        return dict(quadros=quadros, fps=float(fps), avisos=[str(a) for a in r.get('avisos') or []])
    with _DESENHO:                                                      # quem esperou por este mesmo efeito já o acha pronto
        r = _pronto((projeto, revisao, x.id), conta)
    return dict(r, quadros=list(r['quadros']), avisos=list(r['avisos']))


def limpar():
    with _TRAVA:
        for E in _ESTADOS.values():
            for R in E.revisoes.values():
                _soltar(R)
        _ESTADOS.clear()
        _PRONTOS.clear()
