"""Dois comandos em volta de cada pedido, e o portão que os lê. O modelo decide COMO resolver; aqui se cobra o que precisa estar investigado e provado.

  ./f investigar NOME ID                     antes de mexer: fotografa a skin de agora e levanta suspeitas (Riot × agora) na região do pedido E nas ligadas a ela
  ./f investigar NOME ID --conclui F.json    a sua conclusão: hipóteses, causa, referências vistas e critérios numéricos. O código confere cada um
  ./f investigar NOME --aceita "attack1:bracos.cotovelo_eixo_l" --porque "..."     escolha nesta versão; várias com o mesmo motivo, em seguida
  ./f investigar NOME ID --exagero giro:run --ate 110 --referencia zed/13 --fala "..."     exagero que o DONO pediu, com alcance e teto
  ./f investigar NOME --renova               a ferramenta mudou: refaz as contas de todos os pedidos abertos, da mesma partida e com a conclusão que já estava escrita
  ./f validar NOME                           depois de mexer: cobertura, critérios, regressões em TODOS os clipes e efeitos, estrutura, integridade e pacote

`validar` reutiliza medidas pelo conteúdo das entradas.

Medidas aceitas nos critérios: `run:pernas.pe_aponta_l` (./f funcional), `vfx:R_Tar_pop_Kill.auge`, `contato:run.pior`, `varredura:idle1.apêndice atravessa` (o que a varredura diz entre colchetes; 0 = ela não acusa), `estrutura:malha.total.nao_variedade`, `proporcao:comprimento_mao_l` (./f acervo proporcoes avaliar NOME --detalhe --json). Alvo: [mínimo, máximo] ou "riot±8".

Região que o pedido não pode mexer: `protege` na conclusão (formato em `protecao.py`), relida da versão de partida e da nova. Sem nenhuma, diga por quê em `sem_protecao`.
No clipe e na região de um pedido de movimento, medida que a Riot tem e a versão nova perdeu conta como regressão: sem número não há prova de que ficou bom.

O que isto NÃO prova: que ficou bonito, nem que o dono vai gostar. Critério que passa não aprova a skin.
"""
import difflib
import io
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from . import estado, funcional as fu, integral, operacao, protecao
from .assinaturas import chave as _sha, conferencia
from .portao import entradas, entrega, ferramenta, ja_dito, pendencias, portao
from .projeto import CACHE, Projeto, ProjetoExportado, clonar, paralelo

GUARDA = CACHE / 'validacao'
PESQUISA = dict(pernas=(12, 14), tronco=(15, 16, 17, 19), bracos=(15, 17, 19), cabeca=(22, 23), soltas=(13, 20, 21), troca=(9, 10, 11, 12), efeito=(27, 28, 29, 30, 31, 34, 35), cor=(32, 33, 36), forma=(19, 26), geral=(4, 39))
TIPOS = dict(mostrar=r'^\W*((me )?(gere|gera|mostr\w+|manda)\b|quero (ver|de)\b|(de|vista) (frente|lado|costas|lateral)|frame a frame)', efeito=r'efeito|part[íi]cul|\bult(imate)?\b|\bvfx\b|habilidade|m[íi]ssil|rastro|explos|clar[ãa]o|boca de ult',
             cor=r'\bcor(es)?\b|paleta|escur|apagad|satura|contraste', forma=r'malha|m[úu]sculo|silhueta|textura|rasg|espinho|v[ée]rtice|topolog')


def tipo_da(fala):
    """O que o pedido exige: mostrar (só a imagem), efeito, cor, forma, movimento ou geral."""
    from .decisao.intencao import interpretar
    for k, r in TIPOS.items():
        if re.search(r, fala, re.I):
            return k
    x = interpretar(fala)
    return 'movimento' if x['construtos'] or x['regioes'] or re.search(r'anima|movimen|passada|corrida|\band(a|ar|ando)\b|\bcai\b|aterriss|estica|squash|stretch|pose|golpe|cintura|virad', fala, re.I) else 'geral'


def regioes_da(fala):
    from .decisao.intencao import regioes_da as r
    f = r(fala) + (['tronco'] if re.search(r'cintura|queda|aterriss|\bcai\b|estica|stretch', fala, re.I) else [])
    return list(dict.fromkeys(f)) or ['corpo']


FICA = 'encolhe_que_fica'                                                   # tronco.*: quanto a coluna termina mais curta que o repouso
DIZ = fu.DIZ | {FICA: 'tronco que encolheu e não voltou, no fim do clipe (0 = recuperou)'}




# ------------------------------------------------------------------ medir, guardando pelo conteúdo
def _guarda(chave):
    """O que já foi medido sob esta chave, ou None. Arquivo ilegível é o mesmo que ausente: mede de novo."""
    try:
        return json.loads((GUARDA / f'{chave}.json').read_text(encoding='utf8'))
    except (OSError, ValueError):
        return None


def _guardar(chave, r):
    integral.trocar(GUARDA / f'{chave}.json', json.dumps(r, default=float))
    return r


def _guardado(chave, faz):
    r = _guarda(chave)
    return _guardar(chave, faz()) if r is None else r


def efeito(v, nome, px=90):
    """{leitura, auge (ms), some (ms), area}: quando o efeito é mais forte e quando deixa de aparecer. None se quase nada aparece."""
    from . import regua_vfx
    try:
        ts, I, chao = regua_vfx.quadros(v, nome, px, largura=650.)
        if not len(I):
            return None
    except (KeyError, ValueError, IndexError, TypeError, AttributeError):
        return None
    D = np.array([np.abs(i - chao).max(-1) for i in I]); F = np.where(D > .09, D, 0).sum((1, 2)) / px ** 2 * 100
    if not len(F) or F.max() < .05:
        return None
    vivo = np.flatnonzero(F > .1 * F.max())
    return dict(leitura=float(np.sort(F)[-2:].mean()), auge=float(ts[F.argmax()] * 1000), some=float(ts[vivo[-1]] * 1000), area=float((D > .09).mean((1, 2)).max()))


def _efeito(pasta, nome, orig):
    from .previa_vfx import Previa
    v = Previa(Projeto(pasta, leitura=True), orig)
    return efeito(v, nome)


def fotografia(proj, orig=False, efeitos=True):
    """Tudo o que se compara de uma versão: {clipes: {modelo:clipe: medidas}, contato, vfx, erros}. `orig`: a skin da Riot do mesmo projeto. `contato` só recebe o que um critério cita, por `_citadas`."""
    from .esqueleto import Esqueleto
    from .previa_vfx import Previa
    if not orig:
        proj = ProjetoExportado(proj.pasta, leitura=True)
    ab, F, r = proj.orig if orig else proj.novo, ferramenta(), dict(clipes={}, contato={}, vfx={}, erros={}, lista={})
    for m in proj.modelos():
        A, skl = proj.anims(m), ab(proj.rel(m, 'skl'))
        grafo = ab(proj.rel(m, 'bin_anim')) if proj.modelos()[m].get('bin_anim') else ''
        base = _sha(skl, F, m, grafo, str(proj.pasta.resolve()))
        def todos(m=m, skl=skl):
            E, L = Esqueleto(skl), proj.curtos(m)
            if fu.arcos.achar(E) is None:
                return {'!': 'esqueleto sem as juntas de gente: sem dossiê funcional'}
            return fu.ler(proj, ab, L, m, E)
        try:
            C = _guardado('fu_' + _sha(base, *(ab(x) for x in A.values()), *A), todos)
        except Exception as x:                                             # noqa: BLE001  o erro aparece na cobertura, não some
            C = {'!': f'{type(x).__name__}: {str(x)[:160]}'}
        if '!' in C:
            r['erros'][f'{m}:*'] = C.pop('!')
        r['clipes'].update({f'{m}:{c}': fu.linhas(d) for c, d in C.items()})
        r.setdefault('lista', {})[m] = sorted(proj.curtos(m))
    if efeitos:
        try:
            v = Previa(proj, orig)
            nomes = sorted(k for k in v.S if k)
        except (KeyError, ValueError, FileNotFoundError, SystemExit) as exc:
            r['erros']['vfx'] = str(exc)
            nomes = []
        raizes = [proj.original] if orig else [proj.original, proj.pacote]
        sinal = estado._assinatura([x for raiz in raizes for x in estado._arquivos(raiz)
                                   if x.suffix.lower() in ('.bin', '.tex', '.dds', '.scb', '.sco', '.skn', '.skl')], F)
        if nomes:
            def mede():
                print(f'  medindo {len(nomes)} efeitos {"do original" if orig else "desta versão"}', flush=True)
                return dict(zip(nomes, paralelo([(_efeito, str(proj.pasta), n, orig) for n in nomes], 3)))
            r['vfx'] = _guardado('fx_' + _sha(sinal, proj.nome if not orig else 'riot', *nomes), mede)
    return r


def _citadas(foto, proj, medidas, orig=False):
    """Põe em `foto` o que estas medidas citam e custaria medir sempre: o contato de um clipe (`contato:run.braco dentro de tronco`) e o que a varredura acusa (`varredura:idle1.apêndice atravessa`)."""
    from . import varredura
    from .contato import _medir
    if any(k.startswith('varredura:') for k in medidas) and 'varredura' not in foto:
        foto['varredura'] = V = {f'{m}:{c}': {} for m in proj.modelos() for c in proj.curtos(m)}
        for x in () if orig else varredura.varrer(proj)['achados']:
            for c, v in x['casos'].items():
                y = V.setdefault(c if ':' in c else 'principal:' + c, {})
                y[x['tipo']] = max(float(v), y.get(x['tipo'], 0.))
    _medir.g.clear()                                                        # a malha aberta pode ser a de antes da última construção
    quais = sorted({c if ':' in c else 'principal:' + c for k in medidas if k.startswith('contato:') for c in [k[8:].rpartition('.')[0]]} - foto['contato'].keys())
    proj = proj if orig else ProjetoExportado(proj.pasta, leitura=True)
    for k in quais:
        m, _, n = k.partition(':')
        if m in proj.modelos() and n in proj.curtos(m):
            foto['contato'][k] = {d: [float(x[0]), int(x[1]), float(x[2])] for d, x in _medir(proj, m, n, orig).items()}
    return foto


def _curto(k, modelo='principal'):
    return k.removeprefix(modelo + ':')


def _clipe_da(medida):
    """O clipe de que a medida fala, em `run:pernas.x`, `contato:run.x` ou `varredura:run.x`."""
    antes, _, depois = medida.removeprefix('principal:').partition(':')
    return depois.removeprefix('principal:').rpartition('.')[0] if antes in ('contato', 'varredura') else antes


def valor(foto, medida, est=None):
    """Número de uma medida numa fotografia; None se não existe."""
    if medida.startswith('vfx:'):
        n, _, p = medida[4:].rpartition('.')
        candidatos = {k.lower(): d for k, d in foto['vfx'].items() if n and k.lower().endswith(n.lower())}
        x = candidatos.get(n.lower()) if len(candidatos) != 1 else next(iter(candidatos.values()))
        return x and x.get(p)
    if medida.startswith('contato:'):
        c, _, p = medida[8:].rpartition('.')
        x = foto['contato'].get(c if ':' in c else 'principal:' + c)
        if not x:
            return None
        return max(d[0] for d in x.values()) if p == 'pior' else x.get(p, [None])[0]
    if medida.startswith('varredura:'):
        c, _, p = medida[10:].rpartition('.')
        x = foto.get('varredura', {}).get(c if ':' in c else 'principal:' + c)
        return None if x is None else x.get(p, 0.)
    if medida.startswith('estrutura:'):
        return (est or {}).get(medida[10:])
    if medida.startswith('proporcao:'):
        k = medida[10:]
        return (est or {}).get('proporcao:' + (k if ':' in k else 'principal:' + k))
    c, _, p = medida.rpartition(':')
    return foto['clipes'].get(c if ':' in c else 'principal:' + c, {}).get(p)


def _raiox(proj):
    from .estrutura import medir as raiox
    dados = estado._arquivos(proj.original) + estado._arquivos(proj.trabalho / 'base')
    return _guardado('rx_' + estado._assinatura(dados, ferramenta(), estado.marca(proj.pasta)), lambda: raiox(proj))


def _estruturas(proj):
    """{versão: números rasos} do modelo principal; vazio se o projeto não tem esqueleto de campeão."""
    from .estrutura import plano
    x = _raiox(proj)
    return {v: plano({k: d[k] for k in ('esqueleto', 'malha', 'pesos', 'proporcoes', 'mecanismos')}) | _proporcoes(proj, v) for v, d in x['versoes'].items()}, x


def _proporcoes(proj, versao):
    """{proporcao:modelo:id: número} da Riot ou da versão de agora, para os critérios."""
    if versao not in ('riot', 'nova'):
        return {}
    from . import validacao_proporcoes as vp
    mapa, abre = integral.modelos(proj.cfg), proj.orig if versao == 'riot' else proj.novo
    dados = [abre(x[k]) for x in mapa.values() for k in ('skl', 'skn', 'bin') if x.get(k)]
    M = _guardado('pr_' + _sha(ferramenta(), json.dumps(mapa, sort_keys=True), *dados), lambda: vp.medir(mapa, abre))
    return {f'proporcao:{m}:{k}': v for m, x in M.items() for k, v in x['medidas'].items()}


# ------------------------------------------------------------------ séries da ação inteira, para `integral`
def _clipe_curto(r, nome):
    """`integral_medidas` cala o giro em clipe de um quadro: aqui a ausência vira lacuna com o motivo."""
    n = r['dependencias']['clipes'].get(nome, {}).get('quadros')
    if n == 1 and not any(s['propriedade'] == 'passo_de_rotacao' for s in r['series']):
        r['lacunas'].append(f'{nome}: clipe curto demais para passo_de_rotacao: 1 quadro, a conta precisa de 2')


def _series(pasta, chave, orig, pintura=()):
    """Um clipe, movimento e rosto. Erro vira lacuna com o motivo: sem série, o registro bloqueia."""
    from . import integral_medidas
    modelo, _, clipe = chave.partition(':')
    nome = clipe if modelo == 'principal' else chave
    try:
        r = integral_medidas.medir(ProjetoExportado(pasta, leitura=True), [nome], original=orig, pintura=pintura, so=integral._PROPS, abertos=_ABERTOS)
        _clipe_curto(r, nome)
        return integral.normalizar(r)
    except (SystemExit, OSError, KeyError, ValueError, TypeError, IndexError) as x:
        return dict(series=[], lacunas=[f'{nome}: clipe não medido: {type(x).__name__}: {str(x)[:200]}'], arquivos={}, clipes={})


_ABERTOS = {}                                                              # por processo: abrir malha, esqueleto e grafo custa mais que medir um clipe


def series_integrais(proj, chaves, orig=False, pintura=None):
    """Séries dos clipes pedidos, no formato de `integral.normalizar`. Reaproveita por clipe: a chave diz projeto, versão e bytes do ANM, e a leitura confere cada arquivo que a medida abriu (as emendas abrem os vizinhos).

    `pintura`: `integral.por_clipe` dos limites fixados. Só o clipe que tem limite paga a conta."""
    pintura = pintura or {}
    pasta, agora = proj.pasta, integral.manifesto(proj.pasta, orig)
    visual = integral.selo({k: v for k, v in agora.items() if not k.endswith('.anm')})
    base = _sha(ferramenta(), str(pasta.resolve()), visual, bool(orig), json.dumps(sorted(k for k in agora if k.endswith('.anm'))), json.dumps([proj.cfg['colisao'], proj.modelos()], sort_keys=True, default=str))
    anm = _anms(proj, agora, orig)
    chave = lambda c: f'in_{_sha(base, c, anm[c], agora[anm[c]], *([json.dumps(pintura[c])] if c in pintura else []))}'
    serve = lambda c, x: bool(x) and anm[c] in x['arquivos'] and all(agora.get(k) == s for k, s in x['arquivos'].items())
    r = {c: x if serve(c, x := _guarda(chave(c))) else None for c in chaves}
    if falta := [c for c in chaves if r[c] is None]:
        print(f'  medindo a ação inteira em {len(falta)} clipes {"do original" if orig else "desta versão"}', flush=True)
        for c, x in zip(falta, paralelo([(_series, str(pasta), c, orig, pintura.get(c, ())) for c in falta], 3)):
            r[c] = x
            if serve(c, x):                                                  # clipe não medido, ou arquivo trocado no meio, não se guarda
                _guardar(chave(c), x)
    return integral.juntar(r[c] for c in chaves)


def _anms(proj, manifesto, orig=False):
    """{modelo:clipe: caminho do .anm} de tudo o que o jogo toca nesta versão."""
    return integral.clipes(integral.modelos(proj.cfg, integral.tocados(proj.pasta, proj.cfg, orig)), manifesto)


# ------------------------------------------------------------------ investigar
def _dir(p):
    d = p / '.investigacao'; d.mkdir(exist_ok=True)
    return d


def _ler(f, senao=None):
    return json.loads(f.read_text(encoding='utf8')) if f.exists() else senao


def _suspeitas(R, N, clipes, regs, n=8):
    """As propriedades mais longe do original em cada clipe, só nas regiões do pedido e nas ligadas."""
    r = {}
    for c in clipes:
        x, y = R['clipes'].get('principal:' + c, {}), N['clipes'].get('principal:' + c, {})
        L = sorted(((abs(x[k] - y[k]) / fu.nota(k.split('.', 1)[1]), k) for k in x.keys() & y.keys() if k.split('.')[0] in regs), reverse=True)
        r[c] = [dict(medida=f'{c}:{k}', riot=x[k], agora=y[k], vezes=round(u, 1), o_que=DIZ.get(re.sub('_[lr]$', '', k.split('.', 1)[1]), '')) for u, k in L[:n] if u >= 1]
    return r


def _copia(proj, d, marca):
    """Guarda a versão de partida em `.investigacao/partida_MARCA`, um projeto que se abre sozinho: quando a ferramenta muda, as contas se refazem dela, e a partida de verdade já foi editada. -> nome da pasta"""
    c = d / f'partida_{marca[:12]}'
    if not c.is_dir():
        (c / 'trabalho').mkdir(parents=True)
        shutil.copy2(proj.pasta / 'skin.toml', c)
        if proj.pacote.is_dir():
            clonar(proj.pacote, c / 'trabalho/pacote')
        try:
            (c / 'original').symlink_to(Path('../../original'), target_is_directory=True)
        except OSError:                                                     # Windows sem permissão para atalho
            shutil.copytree(proj.original, c / 'original')
    return c.name


def renovar(proj):
    """A ferramenta mudou, e com ela as contas. Refaz a fotografia e a conclusão de cada pedido aberto, da mesma partida e com o que já estava escrito."""
    p = proj.pasta; d = _dir(p); falta = []
    for x in estado.ler(p)['pedidos']:
        i, f = x['id'], d / f'{x["id"]}.json'
        inv = _ler(f)
        if x['situacao'] != 'aberto' or inv and not pendencias(p, x, inv):
            continue
        de = inv and (str(d / inv['copia']) if inv.get('copia') else inv['antes_de'])
        if not inv or not inv.get('crua') or de == 'agora' and inv['marca'] != estado.marca(p):
            falta.append(f'{i}: ' + ('sem conclusão guardada' if not (inv or {}).get('crua') else 'a versão de partida não foi guardada e já mudou') + f'. Investigue e conclua à mão: ./f investigar {p.name} {i}' + ' --refaz' * bool(inv))
            continue
        guarda, tela, base = f.with_suffix('.antes'), io.StringIO(), dict(id=i, aceita=None, porque=None, conclui=None, exagero=None, tipo=None, clipes=None, antes=None, refaz=False, regiao=None)
        guarda.unlink(missing_ok=True)
        clonar(f, guarda)                                                   # não ocupa disco: se ele encher no meio, a conclusão volta inteira
        try:
            with redirect_stdout(tela):
                investigar(proj, SimpleNamespace(**base | dict(refaz=True, tipo=inv['tipo'], antes=None if de == 'agora' else de)))
                with tempfile.TemporaryDirectory() as t:
                    c = Path(t) / 'conclusao.json'
                    c.write_text(json.dumps(inv['crua'], ensure_ascii=False), encoding='utf8')
                    investigar(proj, SimpleNamespace(**base | dict(conclui=c)))
                for z in inv.get('exageros') or []:
                    investigar(proj, SimpleNamespace(**base | dict(exagero=f'{z["verificacao"]}:{z["clipe"]}', ate=z['ate'], referencia=z['referencia'], fala=z['fala'])))
            print(f'{i}: refeito', flush=True)
        except BaseException as z:
            guarda.replace(f)
            if not isinstance(z, SystemExit):
                raise
            falta.append(f'{i}: ' + '; '.join(y.strip('- ') for y in [*tela.getvalue().splitlines(), str(z)] if y.startswith('- ') or y == str(z) and y not in ('', '1'))[:600])
        guarda.unlink(missing_ok=True)
    if falta:
        sys.exit('\n'.join(falta))
    print(f'investigações em dia. Agora ./f validar {p.name}')


def investigar(proj, a):
    p = proj.pasta; e = estado.ler(p); d = _dir(p)
    if getattr(a, 'renova', False):
        return renovar(proj)
    if a.aceita:
        quais = [a.aceita] if isinstance(a.aceita, str) else a.aceita
        if any(c in x for x in quais for c in '*?['):
            sys.exit('aceite só medidas exatas da versão atual')
        if len(a.porque or '') < 40:
            sys.exit('diga em --porque (40 letras ou mais) por que esta piora é uma escolha e o que ela compra')
        f = d / 'aceitas.json'; L = _ler(f, [])
        integral.trocar(f, json.dumps([x for x in L if x['medida'] not in quais] + [dict(medida=x, marca=estado.marca(p), porque=a.porque, quando=estado.agora()) for x in quais], ensure_ascii=False, indent=1))
        return print(f'{_conta(len(quais), "guardada", "guardadas")}: o dono vai ouvir esta ressalva')
    if not a.id:
        sys.exit('qual pedido? ' + ', '.join(x['id'] for x in e['pedidos']))
    x = estado.item(e, a.id); f = d / f'{a.id}.json'
    if f.parent != d or a.id in ('aceitas', '.', '..') or a.id.startswith('antes_'):
        sys.exit('ID inválido ou reservado')
    if a.conclui:
        return _concluir(proj, x, f, a)
    if getattr(a, 'exagero', None):
        inv = _ler(f) or sys.exit(f'{a.id}: sem investigação')
        nome, _, clipe = a.exagero.partition(':')
        ref, erros = integral.exagerar(p, x, e, inv, nome, clipe, a.ate, a.referencia, a.fala)
        if erros:
            sys.exit('\n'.join(erros))
        inv['plano'] = ref
        integral.trocar(f, json.dumps(inv, ensure_ascii=False, indent=1))
        return print(f'plano v{ref["versao"]}: exagero de {a.exagero} até {a.ate:g}. Rode ./f validar {p.name}')
    if f.exists() and not a.refaz:
        sys.exit(f'{a.id} já tem fotografia inicial. Use --conclui ou, para nova investigação, --refaz')
    velha = _ler(f) or {}                                                   # o que foi dito da primeira vez continua valendo na repetição
    tipo = a.tipo or x.get('tipo') or velha.get('tipo') or tipo_da(x['fala'])
    if tipo == 'geral' and re.search(r'\bqueda\b', x['fala'], re.I):
        tipo = 'movimento'
    clipes = list(dict.fromkeys(x['clipes'] + (a.clipes or velha.get('clipes') or [])))
    for c in clipes:
        proj.nome_anim(c)
    if tipo in ('movimento', 'geral') and not clipes:
        clipes = sorted(fu.curtos(proj))                                    # pedido amplo é amplo: não se encolhe calado
    antes = Projeto(a.antes, leitura=True) if a.antes else proj
    if antes.campeao != proj.campeao or antes.rel('principal', 'bin') != proj.rel('principal', 'bin'):
        sys.exit('a referência de partida precisa ter o mesmo campeão e slot')
    marca = estado.marca(p)
    catalogo = integral.consultar(p)                                        # antes de comparar qualquer coisa
    if catalogo['estado'] != 'ok':
        sys.exit(f'COMPARAÇÃO RECUSADA, catálogo inconclusivo: {catalogo["motivo"]}\nPrévia sem comparar: ./f folha {proj.nome} CLIPE')
    if a.antes and (de_la := integral.consultar(antes.pasta))['estado'] != 'ok':
        sys.exit(f'COMPARAÇÃO RECUSADA, catálogo inconclusivo na versão de partida {a.antes}: {de_la["motivo"]}')
    R, N = fotografia(proj, True), fotografia(antes)
    estrutura, rx = _estruturas(antes)
    N['estrutura'] = estrutura['nova']
    N['riscos'] = rx['riscos']
    if estado.marca(p) != marca:
        sys.exit('a versão mudou durante a investigação')
    foto = d / f'antes_{_sha(json.dumps(N, sort_keys=True))[:12]}.json'
    integral.trocar(foto, json.dumps(N))
    regs = [a.regiao] if a.regiao else velha.get('regioes') or regioes_da(x['fala'])
    todas = list(dict.fromkeys(y for r in regs for y in fu.regioes(r)))
    from .decisao.intencao import interpretar
    inv = dict(id=a.id, fala=x['fala'], tipo=tipo, clipes=clipes, regioes=regs, ligadas=[r for r in todas if r not in regs], antes=foto.name, antes_de=a.antes or 'agora', marca=estado.marca(p), quando=estado.agora(),
               suspeitas=_suspeitas(R, N, clipes, todas, 8 if len(clipes) < 8 else 3) if tipo in ('movimento', 'geral') else {},
               hipoteses_da_tabela=[dict(causa=h['causa'], olhe=h.get('olhe', '')) for c in interpretar(x['fala'])['construtos'] for h in c['hipoteses']],
               pesquisa=[f'docs/pesquisa p.{n}' for n in dict.fromkeys(n for r in ([*todas] if tipo in ('movimento', 'geral') else [tipo]) for n in PESQUISA.get(r, ()))], conclusao=None)
    dentro = a.antes and Path(a.antes).resolve().parent == d.resolve()      # a cópia que a própria ferramenta guardou não é revisão retrospectiva
    inv.update(copia=Path(a.antes).name if dentro else None if a.antes else _copia(proj, d, marca), catalogo=catalogo, catalogo_partida=de_la if a.antes else None, sha_antes=estado.sha(foto), rejeicoes=x['rejeicoes'], ferramenta=ferramenta(), marca_antes=estado.marca(antes.pasta))
    if re.search(r'queda|aterriss|impacto', x['fala'], re.I):
        inv['pesquisa'] += [f'docs/pesquisa p.{n}' for n in PESQUISA['efeito']]
        inv['ligadas'] = list(dict.fromkeys([*inv['ligadas'], 'efeito']))
    integral.trocar(f, json.dumps(inv, ensure_ascii=False, indent=1))
    usadas = {(_ler(g) or {}).get('copia') for g in d.glob('*.json') if g.stem in {y['id'] for y in e['pedidos']}}
    for c in d.glob('partida_*'):
        if c.is_dir() and c.name not in usadas:
            shutil.rmtree(c)
    print(f'# {a.id}: "{x["fala"]}"\ntipo {tipo}; região {", ".join(regs)}; ligadas a ela: {", ".join(inv["ligadas"]) or "nenhuma"}; clipes: {len(clipes)}')
    for c, L in inv['suspeitas'].items():
        print(f'\n{c}')
        for s in L:
            print(f'  {s["medida"]:42} Riot {s["riot"]:<8g} agora {s["agora"]:<8g} {s["vezes"]:g}x o que se nota   {s["o_que"]}')
    vistos = [(x, [c for c in x['casos'] if not clipes or c in clipes]) for x in _ler(antes.trabalho / 'varredura.json', {}).get('achados', ())]      # a última varredura desta versão: não se mede de novo aqui
    if vistos := [(x, max(L, key=x['casos'].get), len(L) - 1) for x, L in vistos if L]:
        print('\no que a varredura já acusa aqui. Se é a queixa, vira critério com alvo [0, 0]:')
        for x, c, n in vistos[:12]:
            medida = f'varredura:{c}.{x["tipo"]}'
            outros = f'; e em mais {_conta(n, "clipe", "clipes")}' if n else ''
            print(f'  {medida:46} {x["casos"][c]:g} {x["un"]}   {x["diz"]}{outros}')
    if inv['hipoteses_da_tabela']:
        print('\nhipóteses que costumam explicar esta fala:', *(f'{h["causa"]}  ({h["olhe"]})' for h in inv['hipoteses_da_tabela'][:10]), sep='\n- ')
    modelos = [f'CONSERTO, quando algo está errado e você explica por quê:\n{MODELO}', f'CRIAÇÃO, para skin nova ou peça nova, que não tem defeito a explicar:\n{CRIACAO}']
    if not any(q.is_file() for q in antes.pacote.rglob('*')):
        modelos = [modelos[1] + '\nNada foi construído ainda: se o pedido é a skin nova, use este.', modelos[0]]
    print('\nleia:', ', '.join(inv['pesquisa']), '\nraio-X: ./f estrutura', proj.nome, '\n\nSuspeita é pista: abra a imagem do mesmo quadro. Depois conclua com --conclui F.json, por um destes dois modelos.\n\n' + '\n\n'.join(modelos))


MODELO = '''{"causa": "a causa mecânica, não o sintoma",
 "hipoteses": [{"causa": "...", "medida": "run:pernas.pe_aponta_l", "resultado": "confirmada", "porque": "..."}, {"causa": "...", "medida": "run:pernas.separa_pes", "resultado": "descartada", "porque": "..."}],
 "dependencias": {"tronco": "o que muda lá por causa disto, ou por que não muda", "troca": "como entra e sai do clipe"},
 "referencias": [{"imagem": "trabalho/previas/x.png", "ensina": "o que se vê, com quadro"}, {"fonte": "docs/pesquisa p.31", "ensina": "..."}],
 "protege": [{"nome": "rosto", "ossos": "^(Head|Jaw)$", "ancora": "Neck"}],
 "criterios": [{"medida": "run:pernas.pe_aponta_l", "alvo": "riot±12"}, {"medida": "run:pernas.separa_pes", "alvo": "riot±8"}]}
Sem região a proteger, troque `protege` por "sem_protecao": "o motivo".
Para queda ou contraste inclua "cenas": {"nome_do_clipe": []}. A lista aceita disparos manuais como em ./f cena --mais.
Se o pedido não envolve efeito, explique em "sem_cena" por que a composição não se aplica.
Opcionais: "direcao" (a direção artística sem citar a queixa, para a passagem cega), "intencoes" e "rejeicoes" ([{"fala": "trecho literal", "verifica": ["criterio:run:...", "visual"]}]),
"muda" (arquivos além dos do pedido que a edição vai tocar, ex.: ["*.tex"]) e "id": "personagem/slot" em cada referência de outra skin, resolvida pelo catálogo.
"pintura" fixa o máximo de distorção da pintura numa região: [{"clipe": "run", "regiao": "coxa", "lado": "esquerdo", "medida": "anisotropia", "max": 1.6, "area_pct": 2, "porque": "de onde saiu o máximo"}].
Medidas: estica, comprime, anisotropia, eixo_u, eixo_v e cisalha (graus), contra o repouso; texel, o pixel na pele, que também vê UV esticada já no repouso. `area_pct` é quanto da área visível pode passar.'''
CRIACAO = '''{"tipo": "criacao",
 "direcao": "o que a skin passa a ser, sem repetir a fala do dono",
 "muda": ["*.skn", "*.skl", "*.tex", "*.anm"],
 "referencias": [{"imagem": "trabalho/previas/x.png", "ensina": "o que se vê no original ou em outra skin, com quadro"}],
 "protege": [{"nome": "rosto", "ossos": "^(Head|Jaw)$", "ancora": "Neck"}],
 "sem_medida": "por que só o olho julga e o que ele vai olhar, em 60 letras ou mais"}
Havendo número que diga quando está bom, `criterios` entra no lugar de `sem_medida`. Sem região a proteger, `sem_protecao` com o motivo. Os opcionais do conserto também valem.'''
# O que a conclusão tem no topo: (forma, exemplo). O exemplo sai junto de cada recusa.
CAMPOS = dict(
    tipo=(str, '"tipo": "criacao"'),
    causa=(str, '"causa": "o quadril trava no apoio e o joelho compensa para fora"'),
    hipoteses=(list, '"hipoteses": [{"causa": "...", "medida": "run:pernas.pe_aponta_l", "resultado": "confirmada", "porque": "..."}]'),
    dependencias=(dict, '"dependencias": {"tronco": "não muda: a bacia gira como antes"}'),
    direcao=(str, '"direcao": "massa escura de basalto, com o cabelo como a parte mais clara"'),
    muda=(list, '"muda": ["*.skn", "*.tex"]'),
    referencias=(list, '"referencias": [{"imagem": "trabalho/previas/x.png", "ensina": "..."}, {"fonte": "base/VFX.md", "ensina": "..."}]'),
    protege=(list, '"protege": [{"nome": "rosto", "ossos": "^(Head|Jaw)$", "ancora": "Neck"}]'),
    sem_protecao=(str, '"sem_protecao": "a skin inteira muda, e o dono ainda não aprovou parte nenhuma"'),
    criterios=(list, '"criterios": [{"medida": "run:pernas.pe_aponta_l", "alvo": "riot±8"}]'),
    sem_medida=(str, '"sem_medida": "só o olho julga: na câmera do jogo a roupa se lê como pedra e a rachadura não vira ruído"'),
    pintura=(list, '"pintura": [{"clipe": "run", "regiao": "coxa", "lado": "esquerdo", "medida": "anisotropia", "max": 1.6, "area_pct": 2, "porque": "..."}]'),
    cenas=(dict, '"cenas": {"run": []}'),
    sem_cena=(str, '"sem_cena": "por que nenhum efeito entra nisto"'),
    intencoes=(list, '"intencoes": [{"fala": "trecho literal", "verifica": ["visual"]}]'),
    rejeicoes=(list, '"rejeicoes": [{"fala": "o que o dono disse", "verifica": ["visual"]}]'))
FORMAS = {str: 'um texto', list: 'uma lista', dict: 'um objeto'}
ITENS = dict(criterios=('medida', 'alvo'), hipoteses=('causa', 'medida', 'imagem', 'resultado', 'porque'), referencias=('imagem', 'fonte', 'id', 'ensina'), protege=tuple(protecao.CAMPOS),
             pintura=('clipe', 'regiao', 'lado', 'medida', 'max', 'area_pct', 'porque'), intencoes=('fala', 'muda', 'verifica'), rejeicoes=('fala', 'verifica'))


def _alvo(alvo, riot):
    if isinstance(alvo, str) and (m := re.fullmatch(r'riot\s*(?:±|\+-)\s*(\d+(?:\.\d+)?)', alvo)):
        return None if riot is None else (riot - float(m[1]), riot + float(m[1]))
    if isinstance(alvo, list) and len(alvo) == 2 and all(type(v) in (int, float) and math.isfinite(v) for v in alvo) and alvo[0] <= alvo[1]:
        return tuple(alvo)
    sys.exit(f'{alvo!r} não vale, use [mínimo, máximo] ou "riot±8"')


def _forma(c):
    """-> (o que dá para conferir, erros de lugar e de forma). Campo posto no lugar errado conta como se estivesse no certo: a recusa é uma só, e não uma cascata."""
    if not isinstance(c, dict):
        return {}, ['o JSON é um objeto, {"campo": ...}, com os campos de um dos modelos']
    r, erros = {}, []
    ex = lambda k: f'Ex.: {CAMPOS[k][1]}'
    for k, v in c.items():
        if k not in CAMPOS:
            if dono := next((d for d, xs in ITENS.items() if k in xs), None):
                erros.append(f'{k}, no topo: vai dentro de um item de `{dono}`. {ex(dono)}')
            elif perto := difflib.get_close_matches(k, CAMPOS, 1, .75):
                erros.append(f'{k}, no topo: esse campo não existe. É `{perto[0]}`? {ex(perto[0])}')
            else:
                r[k] = v
        elif not isinstance(v, CAMPOS[k][0]):
            erros.append(f'{k}, no topo: tem de ser {FORMAS[CAMPOS[k][0]]}. {ex(k)}')
        elif k not in ITENS:
            r[k] = v
        else:
            r[k] = []
            for n, z in enumerate(v):
                onde = f'{k}[{n}]'
                if not isinstance(z, dict):
                    erros.append(f'{onde}: cada item é um objeto. {ex(k)}')
                    continue
                for q in [q for q in z if q in CAMPOS and q not in ITENS[k]]:
                    erros.append(f'{q}, dentro de {onde}: o lugar dele é o topo do JSON, ao lado de `{k}`. {ex(q)}')
                    if q not in c and isinstance(z[q], CAMPOS[q][0]):
                        r[q] = z[q]
                    z = {a: b for a, b in z.items() if a != q}
                if ruins := [q for q in ('medida', 'imagem', 'fonte', 'id', 'causa', 'porque', 'ensina') if q in ITENS[k] and not isinstance(z.get(q, ''), str)]:
                    erros.append(f'{onde}.{ruins[0]}: tem de ser um texto. {ex(k)}')
                elif k == 'criterios' and not z.get('medida'):
                    if z:
                        erros.append(f'{onde}.medida: falta dizer o que se mede. {ex(k)}')
                elif z:
                    r[k].append(z)
                    z['_onde'] = onde
    return r, erros


def _fora_de_hora(proj, inv, a):
    """Opção de investigar que veio junto de --conclui e mudaria o que já foi fotografado."""
    tem, L = {proj.nome_anim(c) for c in inv['clipes']}, []
    for c in a.clipes or []:
        try:
            L += [c] * (proj.nome_anim(c) not in tem)
        except SystemExit as z:
            return [f'--clipes {c}: {z}']
    L = ([f'--clipes {" ".join(L)}'] if L else []) + [f'--{k} {v}' for k, v, ja in (('tipo', a.tipo, [inv['tipo']]), ('regiao', a.regiao, inv['regioes']), ('antes', a.antes, [inv['antes_de']])) if v and v not in ja]
    return [f'{" ".join(L)}: isso se diz ao investigar, antes da conclusão. Rode ./f investigar {proj.nome} {inv["id"]} {" ".join(L)} --refaz, que reaproveita o que já mediu, e conclua de novo'] if L else []


def _concluir(proj, x, f, a):
    """Confere a conclusão contra os números e diz tudo o que falta de uma vez, com o lugar de cada campo. Recusa a que não investigou; não opina sobre a solução."""
    inv = _ler(f) or sys.exit(f'rode antes ./f investigar {proj.nome} {x["id"]}')
    if inv.get('conclusao') or inv['marca'] != estado.marca(proj.pasta):
        sys.exit('defina os critérios antes da edição. Para uma revisão retrospectiva use --refaz --antes PROJETO')
    try:
        crua = json.loads(Path(a.conclui).read_text(encoding='utf8'))
    except (OSError, ValueError) as z:
        sys.exit(f'{a.conclui}: não se lê como JSON. {z}')
    c = json.loads(json.dumps(crua))
    c, erros = _forma(c)
    erros += _fora_de_hora(proj, inv, a)
    ex = lambda k: f'Ex.: {CAMPOS[k][1]}'
    falta = lambda k, diz: erros.append(f'{k}, no topo: {diz}. {ex(k)}')
    texto = lambda z, k: str(z.get(k) or '').strip()
    H, K, refs = (c.get(k) or [] for k in ('hipoteses', 'criterios', 'referencias'))
    onde = {id(z): z.pop('_onde') for k in ITENS for z in c.get(k) or []}
    criacao = c.get('tipo') == 'criacao'
    if 'tipo' in c and c['tipo'] not in ('criacao', 'conserto'):
        falta('tipo', f'{c["tipo"]!r} não vale. Só "criacao", para skin ou peça nova; conserto não leva este campo')
    ids = integral.externas(c)
    if ruins := [r for r in ids if not integral.REF.fullmatch(r)]:
        erros.append(f'referencias: `id` no formato personagem/slot, não {", ".join(ruins)}. Ex.: "id": "zed/13"')
    catalogo = integral.consultar(proj.pasta, [r for r in ids if r not in ruins])
    if catalogo['estado'] != 'ok' and ids and (dela := integral.consultar(proj.pasta))['estado'] == 'ok':
        erros.append(f'referencias: {catalogo["motivo"]}')
        catalogo = dela
    if catalogo['estado'] != 'ok':
        sys.exit(f'COMPARAÇÃO RECUSADA, catálogo inconclusivo: {catalogo["motivo"]}')
    R, A, (E, _) = fotografia(proj, True), _ler(f.parent / inv['antes']), _estruturas(proj)
    citadas = [str(z.get('medida') or '') for z in (*H, *K)]
    _citadas(R, proj, citadas, True), _citadas(A, proj if inv['antes_de'] == 'agora' else Projeto(inv['antes_de'], leitura=True), citadas)
    mede = inv['tipo'] in ('movimento', 'efeito') and not criacao
    base = lambda m: valor(A, m, A['estrutura'])
    if criacao:
        if x['rejeicoes']:
            falta('tipo', 'o dono já rejeitou este pedido, então há um defeito a explicar. Tire `tipo` e diga `causa` e `hipoteses`')
        if len(texto(c, 'direcao')) < 30:
            falta('direcao', 'diga em 30 letras ou mais o que a skin passa a ser')
        elif x['fala'].casefold() in c['direcao'].casefold():
            falta('direcao', 'não repita a fala do dono: quem revisa às cegas lê a direção')
        if not c.get('muda'):
            falta('muda', 'liste os arquivos que a criação vai tocar')
    else:
        if len(texto(c, 'causa')) < 30:
            falta('causa', 'diga o mecanismo em 30 letras ou mais. Skin ou peça nova não tem causa: use "tipo": "criacao"')
        causas = {texto(h, 'causa').casefold() for h in H}
        if '' in causas or len(causas) < (2 if mede else 1):
            falta('hipoteses', 'descreva a causa de cada uma e, para movimento ou efeito, teste uma alternativa distinta')
        for h in H:
            if h.get('resultado') not in ('confirmada', 'descartada', 'em_aberto'):
                erros.append(f'{onde[id(h)]}.resultado: confirmada, descartada ou em_aberto')
            if len(texto(h, 'porque')) < 20:
                erros.append(f'{onde[id(h)]}.porque: diga em 20 letras ou mais o que você viu ou mediu')
            if h.get('medida'):
                h['riot'], h['antes'] = valor(R, h['medida'], E.get('riot')), base(h['medida'])
                if h['antes'] is None and h['riot'] is None:
                    erros.append(f'{onde[id(h)]}.medida: {h["medida"]} não existe nesta skin. As que existem saem em ./f funcional {proj.nome} CLIPE --tudo')
            elif mede and not any(r.get('imagem') == h.get('imagem') and h.get('imagem') for r in refs):
                erros.append(f'{onde[id(h)]}: falta a `medida` ou a `imagem` que a testou. A imagem vai também em `referencias`')
        if H and not any(h.get('resultado') == 'confirmada' for h in H):
            falta('hipoteses', 'nenhuma está confirmada, ainda não há causa')
        for r in inv['ligadas'] if inv['tipo'] == 'movimento' else ():
            if len(texto(c.get('dependencias') or {}, r)) < 20:
                erros.append(f'dependencias.{r}: diga em 20 letras ou mais o que muda ali, ou por que não muda. Ex.: "dependencias": {{"{r}": "não muda: ..."}}')
    vistas = [r for r in refs if r.get('imagem')]
    for r in vistas:
        g = proj.pasta / r['imagem']
        if not estado.midia(g):
            erros.append(f'{onde[id(r)]}.imagem: {r["imagem"]} não abre. O caminho é relativo a {proj.pasta}')
        else:
            r['sha_imagem'] = estado.sha(g)
        if len(texto(r, 'ensina')) < 30:
            erros.append(f'{onde[id(r)]}.ensina: diga em 30 letras ou mais o que a imagem ensina, com quadro')
    if not vistas:
        falta('referencias', 'nenhuma imagem do original ou de outra skin aberta')
    if mede and not any(r.get('fonte') for r in refs):
        falta('referencias', 'nenhuma fonte de dados. Use `fonte` com docs/pesquisa p.N ou base/ARQUIVO.md')
    if mede and inv['tipo'] == 'movimento' and 'efeito' in inv['ligadas']:
        fontes = {r.get('fonte') for r in refs}
        if not fontes.intersection({'base/VFX.md', *(f'docs/pesquisa p.{n}' for n in PESQUISA['efeito'])}):
            falta('referencias', 'queda ou impacto: confronte também o efeito de contato com a pesquisa de VFX')
    for r in refs:
        if not r.get('fonte'):
            continue
        g = re.fullmatch(r'docs/pesquisa p\.(\d+)|base/[\w/-]+\.md', r['fonte'])
        if not g or (g[1] and not 1 <= int(g[1]) <= 42):
            erros.append(f'{onde[id(r)]}.fonte: {r["fonte"]!r} não vale, use docs/pesquisa p.1 a p.42 ou base/ARQUIVO.md')
            continue
        r['arquivo'] = 'docs/pesquisa/FORJA_ANIMACAO_E_VFX.pdf' if g[1] else r['fonte']
        arquivo = estado.RAIZ / r['arquivo']
        if not arquivo.is_file() or not texto(r, 'ensina'):
            erros.append(f'{onde[id(r)]}: ' + (f'{r["fonte"]} não existe' if not arquivo.is_file() else f'falta `ensina`, o que {r["fonte"]} ensina'))
        else:
            r['sha_arquivo'] = estado.sha(arquivo)
    erros.extend(_exigir_cenas(inv, c))
    if mede and (inv['tipo'] == 'movimento' or c.get('medir_queda')) and K:
        escopo = {proj.nome_curto(n) for n in inv['clipes']}
        if not any(_clipe_da(k['medida']) in escopo for k in K):
            falta('criterios', 'falta um critério de movimento no clipe do pedido, ' + ', '.join(sorted(escopo)))
    falhava = 0
    for k in K:
        k['riot'], k['antes'] = valor(R, k['medida'], E.get('riot')), base(k['medida'])
        try:
            k['faixa'] = _alvo(k.get('alvo'), k['riot'])
        except SystemExit as z:
            k['faixa'] = None
            erros.append(f'{onde[id(k)]}.alvo: {z}')
            continue
        if k['faixa'] is None or k['antes'] is None:
            erros.append(f'{onde[id(k)]}.medida: {k["medida"]} não tem número ' + ('nesta versão' if k['antes'] is None else 'no original, e o alvo é "riot±"'))
        elif not k['faixa'][0] <= k['antes'] <= k['faixa'][1]:
            falhava += 1
    lidos = all(k['faixa'] and k['antes'] is not None for k in K)
    if not K and not c.get('pintura') and len(texto(c, 'sem_medida')) < 60:
        falta('criterios', 'ao menos um número que diga quando está resolvido. Se só o olho julga, `sem_medida`, também no topo, com 60 letras ou mais')
    if inv['tipo'] == 'efeito' and K and not any(k['medida'].startswith('vfx:') for k in K):
        erros.append('criterios, no topo: falta um critério do próprio efeito. Ex.: "criterios": [{"medida": "vfx:Q_tar.leitura", "alvo": [2, 9]}]')
    if mede and inv['tipo'] == 'movimento' and len({re.sub('_[lr]$', '', k['medida'].rpartition(':')[2]) for k in K}) == 1 and not K[0]['medida'].startswith('varredura:'):      # a varredura já diz o defeito inteiro
        falta('criterios', 'um só número mede a manifestação. Acrescente um de outra propriedade ligada à causa')
    erros.extend(f'criterios, {z}' for z in _deformacao(K, None if criacao else H))
    memoria = operacao.ler(estado, proj.pasta)
    erros.extend(f'criterios, {z}' for z in operacao.contra_criterios(memoria, x['id'], K))
    antes = proj if inv['antes_de'] == 'agora' else Projeto(inv['antes_de'], leitura=True)
    if estado.marca(antes.pasta) != inv.get('marca_antes'):
        erros.append('a versão de partida mudou desde a fotografia. Use --refaz')
    if inv['antes_de'] != 'agora' and (r := integral.reconferir(antes.pasta, inv.get('catalogo_partida')))[0] != 'aprovado':
        sys.exit(f'COMPARAÇÃO RECUSADA, catálogo inconclusivo na versão de partida {inv["antes_de"]}: {r[1]}')
    m0, m1 = integral.manifesto(antes.pasta), integral.manifesto(proj.pasta, True)
    pedidos = ['principal:' + proj.nome_curto(n) for n in inv['clipes']]
    acao, da_riot = integral.acao_completa(pedidos, _anms(antes, m0)), _anms(proj, m1, True)
    limites = {}
    if c.get('pintura'):
        c['pintura'], ruins = integral.pinturas(c['pintura'], acao)
        limites = integral.por_clipe(c['pintura'])
        ruins = ruins or integral.partida_da_pintura(c['pintura'], series_integrais(antes, sorted(limites), pintura=limites), series_integrais(proj, [k for k in sorted(limites) if k in da_riot], True, limites))
        erros.extend(ruins)
        falhava += sum((k.get('antes') or 0) > k['max'] for k in c['pintura'])
    if not criacao and lidos and (K or c.get('pintura') and not c.get('sem_medida')) and not falhava:      # em criação o critério é guarda: não há queixa que ele meça
        falta('criterios', 'todos os critérios já passavam antes do conserto: nenhum deles mede a queixa')
    if 'protege' in c and 'sem_protecao' in c:
        erros.append('protege e sem_protecao, no topo: use um ou outro, não os dois')
    elif 'protege' in c:
        c['protege'], ruins = protecao.preparar(ProjetoExportado(proj.pasta, leitura=True), antes.novo, c['protege'], inv['clipes'])
        erros.extend(ruins)
        if not ruins and not c['protege']:
            falta('protege', 'lista vazia não protege nada. Se não há região a proteger, diga por quê em `sem_protecao`, também no topo')
    elif 'sem_protecao' in c and len(texto(c, 'sem_protecao')) < 40:
        falta('sem_protecao', 'diga em 40 letras ou mais por que nada precisa ficar igual')
    elif 'sem_protecao' not in c and (ok := [y['id'] for y in estado.ler(proj.pasta)['pedidos'] if y['situacao'] == 'aprovado']):
        falta('protege', f'o dono já aprovou {", ".join(ok)}: declare as regiões que não podem mudar, ou o motivo em `sem_protecao`')
    elif 'sem_protecao' not in c and criacao:
        falta('protege', 'diga o que a skin nova não pode estragar, quase sempre o rosto, ou por que nada, em `sem_protecao`')
    e = estado.ler(proj.pasta)
    erros.extend(integral.intencoes(x['fala'], integral.rejeicoes(e, x['id']), c)[2])
    if not all(isinstance(g, str) for g in c.get('muda', [])):
        falta('muda', 'lista de arquivos ou padrões')
    if erros:
        print(f'A INVESTIGAÇÃO AINDA NÃO FECHA. {len(erros)} pontos a acertar em {a.conclui}, e estão todos aqui:', *erros, sep='\n- ')
        sys.exit(1)
    if alheios := sorted(set(c) - set(CAMPOS) - {'medir_queda', 'quando', 'marca'}):
        print('campos que a ferramenta não lê, guardados sem efeito:', ', '.join(alheios))
    if c.get('protege'):
        pasta = f'protecao_{x["id"]}'
        inv['protegidos'] = dict(pasta=pasta, arquivos=protecao.congelar(proj, antes.novo, c['protege'], f.parent / pasta))
    _com_a_prova(proj.pasta, f.parent, c, crua)
    inv['conclusao'], inv['crua'] = {**c, 'quando': estado.agora(), 'marca': estado.marca(proj.pasta)}, crua      # `crua`: como foi escrita, para `--renova`
    inv.pop('exageros', None)
    partida = dict(origem=inv['antes_de'], pasta=str(antes.pasta), catalogo=inv.get('catalogo_partida'), marca=inv['marca_antes'], manifesto=m0, de_fora=integral.tocados(antes.pasta, antes.cfg), original=integral.selo(m1), dados=series_integrais(antes, sorted(acao), pintura=limites))
    inv['plano'] = integral.planejar(proj.pasta, x, e, inv, proj.cfg, partida, series_integrais(proj, [k for k in sorted(acao) if k in da_riot], True, limites), pedidos, catalogo)
    integral.trocar(f, json.dumps(inv, ensure_ascii=False, indent=1))
    if memoria is not None:
        operacao.da_investigacao(estado, proj.pasta, x, c)
    print(f'{x["id"]}: investigação guardada. {len(K) + len(c.get("pintura") or [])} critérios, {falhava} ainda por cumprir na versão de partida.')
    plano = _ler(proj.pasta / integral.PASTA / inv['plano']['arquivo'])
    ja = plano['preexistentes']
    print(f'plano v{plano["versao"]}: {_conta(len(plano["esperados"]), "verificação", "verificações")} em {_conta(len(plano["acao"]), "clipe", "clipes")} ({", ".join(_curto(k) for k in plano["acao"])}). Já na partida, ' + (f'{_conta(len(ja), "pede", "pedem")} correção ou investigação:' if ja else 'nada pede correção'),
          *ja[:8], sep='\n- ')


def _com_a_prova(p, d, *conclusoes):
    """Guarda na investigação as imagens que moram em `trabalho` e aponta as conclusões para lá: aquela pasta se refaz e se limpa, e a prova sumia junto."""
    for z in (z for c in conclusoes for k in ('hipoteses', 'referencias') for z in c.get(k) or []):
        g = (p / str(z.get('imagem') or '')).resolve()
        if g.is_file() and g.is_relative_to((p / 'trabalho').resolve()):
            nova = d / 'imagens' / f'{estado.sha(g)[:8]}_{g.name}'
            if not nova.is_file():
                nova.parent.mkdir(exist_ok=True)
                clonar(g, nova)
            z['imagem'] = nova.relative_to(p).as_posix()


def _exigir_cenas(inv, c):
    """O diagnóstico pode incluir uma cena. Queda ou leitura com efeito exigem uma por clipe."""
    fala = inv['fala']
    queda = bool(re.search(r'\bquedas?\b|aterriss|\bcai(?:r|ndo|u)?\b|\bpous[ao]\w*|\bimpactos? (?:no|com o) (?:ch[ãa]o|solo)', fala, re.I))
    contraste = bool(re.search(r'contraste|legibil|[ií]?leg[ií]ve|leitura|apagad|\bler\b|some no ch[ãa]o', fala, re.I))
    pede_vfx = bool(re.search(TIPOS['efeito'], fala, re.I) or
                    any(k['medida'].startswith('vfx:') for k in c.get('criterios', [])))
    cenas = c.get('cenas', {})
    if not isinstance(cenas, dict) or not all(isinstance(v, list) and all(isinstance(s, str) for s in v)
                                              for v in cenas.values()):
        return ['cenas, no topo: um objeto com clipe e lista de disparos manuais, vazia para só os do grafo. ' + 'Ex.: ' + CAMPOS['cenas'][1]]
    c.pop('medir_queda', None)
    if 'sem_cena' in c:
        if cenas or pede_vfx or not isinstance(c['sem_cena'], str) or not c['sem_cena'].strip():
            return ['sem_cena, no topo: exige o motivo e só vale para pedido sem efeito e sem `cenas`']
        return []
    if queda or contraste or cenas:
        if not cenas or set(cenas) != set(inv['clipes']):
            tem = inv['clipes'] or list(cenas) or ['run']
            return ['cenas, no topo: um item para cada clipe do pedido, que ' + ('são ' + ', '.join(inv['clipes']) if inv['clipes'] else 'não tem clipe nenhum') + '. Ex.: "cenas": ' + json.dumps({k: [] for k in tem})
                    + ('' if set(cenas) <= set(inv['clipes']) and inv['clipes'] else f'. Clipe novo se diz ao investigar: --clipes {" ".join(tem if not inv["clipes"] else sorted(set(cenas) - set(inv["clipes"])))} --refaz')]
        c['medir_queda'] = queda
    return []


def _medir_cenas(proj, inv, feitas):
    """(clipe, medida) de cada cena da conclusão. `feitas`: as dos outros pedidos desta validação, que muitas vezes são as mesmas."""
    from .cena_validacao import analisar
    c = inv['conclusao']
    for n, (clipe, mais) in enumerate(c['cenas'].items()):
        chave = clipe, *mais, c['medir_queda']
        if chave in feitas:
            yield clipe, feitas[chave]
            continue
        destino = proj.trabalho / 'previas' / f"cena_{inv['id']}_{n}.png"
        try:
            r = analisar(proj, clipe, mais=mais, saida=destino, queda=c['medir_queda'])
            r['pranchas'] = {str(Path(f).relative_to(proj.pasta)): estado.sha(Path(f)) for f in r['imagens']}
        except (OSError, ValueError, KeyError, RuntimeError, SystemExit) as exc:
            r = dict(ok=False, pendencias=[str(exc)], pranchas={})
        feitas[chave] = r
        yield clipe, r


def _deformacao(K, H):
    """Esticar ou encolher só com diagnóstico (H None: criação, não há o que diagnosticar), e encolher só com a volta junto. Critério que já passava é guarda, não pedido de mudança."""
    familia = lambda m: re.search(r'(?:^|_)(estica|encolhe)', m.rpartition('.')[2])
    clipe = lambda m: _curto(m).rpartition(':')[0]
    r = []
    for k in K:
        m = k['medida']
        if not familia(m) or m.endswith(FICA) or not k.get('faixa') or k.get('antes') is None or k['faixa'][0] <= k['antes'] <= k['faixa'][1]:
            continue
        if H is not None and not any(h.get('resultado') == 'confirmada' and h.get('medida') and familia(h['medida']) and clipe(h['medida']) == clipe(m) for h in H):
            r.append(f'{m}: mudar o comprimento pede uma hipótese confirmada com medida de estica ou encolhe neste clipe')
        if m.endswith('tronco_encolhe') and not any(_curto(q['medida']) == f'{clipe(m)}:tronco.{FICA}' for q in K):
            r.append(f'{m}: compressão sem recuperação não resolve. Acrescente o critério {clipe(m)}:tronco.{FICA}')
    return r


# ------------------------------------------------------------------ validar
def escopo(proj, inv):
    """{(clipe, região)} de um pedido de movimento: onde a falta de medida não pode passar em silêncio."""
    if inv['tipo'] != 'movimento' and not inv['conclusao'].get('medir_queda'):
        return set()
    regs = {y for r in inv['regioes'] for y in (fu.LIGADAS['corpo'] if r == 'corpo' else [r])}
    return {('principal:' + proj.nome_curto(c), r) for c in inv['clipes'] for r in regs}


def pioras(R, A, N, foco=()):
    """O que ficou pior que na partida e que na original, em tudo o que se mede: [{medida, riot, antes, agora, quanto}]. Contato, giro e malha são da varredura, que vê todo quadro de todo clipe.

    Em `foco` ({(clipe, região)} do pedido) basta piorar o que se nota, e medida que sumiu conta, com `agora` None: perna reta não tem eixo, e a queixa sai do número sem sair do corpo."""
    r = []
    for c in N['clipes']:
        x, y, z = R['clipes'].get(c, {}), A['clipes'].get(c, {}), N['clipes'][c]
        for k in x.keys() & y.keys():
            reg, prop = k.split('.', 1)
            dentro, feia = (c, reg) in foco, re.sub('_[lr]$', '', prop) in fu.FEIO
            quanto = fu.piora(prop, x[k], y[k], z[k]) if k in z else 9. * (dentro and feia)
            if quanto > (1 if dentro else 1.5) + 1e-9:
                r.append(dict(medida=f'{_curto(c)}:{k}', riot=x[k], antes=y[k], agora=z.get(k), quanto=round(quanto, 1)))
    atuais = {k.lower(): d for k, d in N['vfx'].items()}
    for s in A['vfx']:
        z = atuais.get(s.lower())
        x = next((d for k, d in R['vfx'].items() if k.lower() == s.lower()), None)
        y = next((d for k, d in A['vfx'].items() if k.lower() == s.lower()), None)
        if x and y and z is None:
            r.append(dict(medida=f'vfx:{s}.leitura', riot=x['leitura'], antes=y['leitura'], agora=0., quanto=9.))
        if not (x and y and z):
            continue
        if z['leitura'] < .7 * x['leitura'] and z['leitura'] < .9 * y['leitura']:
            r.append(dict(medida=f'vfx:{s}.leitura', riot=x['leitura'], antes=y['leitura'], agora=z['leitura'], quanto=round(3 * (1 - z['leitura'] / x['leitura']), 1)))
        for k, u in (('auge', 60.), ('some', 200.)):
            da, dn = abs(y[k] - x[k]) / u, abs(z[k] - x[k]) / u
            if dn > da + 1 and dn > 1.5:
                r.append(dict(medida=f'vfx:{s}.{k}', riot=x[k], antes=y[k], agora=z[k], quanto=round(dn - da, 1)))
    return sorted(r, key=lambda x: -x['quanto'])


def o_que_mudou(antes, agora, n=4):
    """O que mais mudou no movimento de um clipe, por extenso e sem juízo: é por onde o revisor começa a olhar. '' se quase nada mudou."""
    L = sorted(((abs(antes[k] - agora[k]) / fu.nota(k.split('.', 1)[1]), k) for k in antes.keys() & agora.keys()), reverse=True)
    vistas = {}
    for u, k in L:
        if u >= 2:
            vistas.setdefault(re.sub('_[lr]$', '', k), k)
    return '; '.join(f'{DIZ.get(x.partition(".")[2], x).partition(" (")[0]}, {_n(antes[k])} para {_n(agora[k])}' for x, k in list(vistas.items())[:n])


_conta = lambda n, um, muitos: f'{n} {um if n == 1 else muitos}'


def piora_dita(novas, aceitas, nome):
    """-> (a contagem das regressões, o que fazer com elas: o comando que explica a primeira, ou '')"""
    return (f'{_conta(len(novas), "piora", "pioras")} por explicar, {_conta(aceitas, "aceita", "aceitas")} por escrito',
            f'Sem querer, corrija. De propósito: ./f investigar {nome} --aceita "{novas[0]["medida"]}" --porque "o que ela compra, em 40 letras ou mais". As que têm o mesmo motivo vão juntas, uma depois da outra em --aceita' if novas else '')


def medida_dita(q):
    """Uma piora por extenso: os três números, onde e o que a medida é, porque `vfx:X.auge 783 -> 417` não diz a ninguém que o efeito acende antes."""
    m, prop = q['medida'], q['medida'].rpartition('.')[2]
    o_que = dict(auge='ms até o efeito ficar mais forte', some='ms até ele sumir', leitura='quanto se destaca do chão').get(prop, '') if m.startswith('vfx:') else 'em cm' if m.startswith('contato:') else DIZ.get(re.sub('_[lr]$', '', prop), '')
    return f'{m}: Riot {_n(q["riot"])}, antes {_n(q["antes"])}, agora {_n(q["agora"])}' + (f' no quadro {q["quadro"]}' if 'quadro' in q else '') + (f', {o_que}' if o_que else '')


def provas_ditas(itens):
    """Uma linha por prova. O que ficou sem resposta se separa em quem responde: o revisor, olhando, ou uma medida que falta."""
    r = []
    for p, n in integral.cobertura(itens).items():
        sem = [i['fase'] == 'revisao' for i in itens if i['prova'] == p and i['estado'] in ('inconclusivo', 'nao_executado')]
        quem = [_conta(k, *v) for k, *v in ((sum(sem), 'espera o revisor', 'esperam o revisor'), (len(sem) - sum(sem), 'espera medida ou conserto', 'esperam medida ou conserto')) if k]
        r.append(f'prova de {p}: {_conta(n["aplicaveis"], "verificação cabe", "verificações cabem")} nesta versão. {_conta(n["aprovado"], "passou", "passaram")}, {_conta(n["reprovado"], "reprovou", "reprovaram")} e {len(sem)} ainda sem resposta'
                 + (': ' + ', '.join(quem) if quem else '') + (f'. {_conta(n["nao_aplicavel"], "não cabe", "não cabem")}' if n['nao_aplicavel'] else ''))
    return r


def _pacote_igual(proj):
    """O .fantome desta versão tem os mesmos bytes da construção? -> (ok, detalhe). ok=None: ainda não há pacote."""
    from . import formatos as fm
    from .empacotar import montar
    s = entrega(proj.pasta)
    if not s.exists():
        return None, 'ainda não empacotada'
    arqs = {fm.hash_caminho(k): v for k, v in montar(proj).items()}
    with zipfile.ZipFile(s) as z:
        esperado = f'WAD/{proj.wad}.wad.client'
        if [n for n in z.namelist() if n.lower().endswith('.wad.client')] != [esperado] or z.testzip():
            return False, 'WAD ausente, extra ou arquivo corrompido'
        t = proj.trabalho / f'.confere_{_sha(s)[:8]}.wad'
        t.write_bytes(z.read(esperado))
    try:
        w = fm.Wad(t)
        dif = [k for k, d in arqs.items() if k not in w.blocos or w.ler(k) != d] + [k for k in w.blocos if k not in arqs]
    finally:
        t.unlink()
    return not dif, f'{s.name}: {len(arqs)} arquivos iguais' if not dif else f'{s.name} é de outra construção: {len(dif)} arquivos diferentes. Rode ./f empacotar {proj.nome}'


def _roda(proj, *cmd):
    r = subprocess.run([sys.executable, '-m', 'forja', *cmd], capture_output=True, text=True, cwd=estado.RAIZ)
    fim = [x for x in (r.stdout + r.stderr).splitlines() if x.strip()]
    return r.returncode == 0, ' | '.join(fim[-1:])[:300]


def validar(proj, a):
    p = proj.pasta; e = estado.ler(p); d = _dir(p); m = estado.marca(p)
    abertos = [x for x in e['pedidos'] if x['situacao'] == 'aberto']
    I = {x['id']: _ler(d / f'{x["id"]}.json') for x in abertos}
    erros = [msg for x in abertos for msg in pendencias(p, x, I[x['id']])]
    if erros or not abertos:
        sys.exit('\n'.join(erros) or 'nenhum pedido aberto')
    assinaturas, memoria = {k: entradas(p, v) for k, v in I.items()}, operacao.ler(estado, p)
    lida = operacao.vinculo(memoria, I)
    versao, pacote, excecoes = ferramenta(), estado._assinatura([entrega(p)]), estado._assinatura([d / 'aceitas.json'])
    planos, comeco, aprovados, erros = integral.abrir(p, e, I)
    erros += integral.recusas(p, planos, comeco, I)
    if erros:
        sys.exit('\n'.join(erros))
    avisos = []
    print('medindo e reutilizando comparações válidas...', flush=True)
    R, N = fotografia(proj, True), fotografia(proj)
    _citadas(N, proj, [k['medida'] for v in I.values() for k in v['conclusao'].get('criterios') or []] + [k['medida'] for z in aprovados for k in z.get('criterios') or []]
                 + [nome for i in I for _, nome, *_ in (operacao.exigencias(memoria, i) if memoria else ())])
    E, rx = _estruturas(proj)
    itens, cenas, protecoes, a_ver, desenhadas, iguais = [], {}, {}, [], {}, {}
    def diz(nome, ok, detalhe, lista=(), faca=''):
        itens.append(dict(nome=nome, ok=ok, detalhe=detalhe, lista=list(lista)) | (dict(faca=faca) if faca else {}))
    esperados = [f'{k}:{c}' for k, L in N['lista'].items() for c in L]
    originais = {f'{k}:{c}' for k, L in R['lista'].items() for c in L}
    extras = set(esperados) - originais
    if extras:
        avisos.append('sem clipe equivalente na Riot: ' + ', '.join(sorted(extras)))
    faltam = [c for c in esperados if c not in N['clipes'] or c in originais and (c not in R['clipes'] or R['clipes'][c] and not N['clipes'][c])]
    vazios = [c for c in esperados if c not in faltam and not N['clipes'][c]]
    falhas = [*faltam, *(f'{v} {k}: {s}' for v, foto in [('Riot', R), ('nova', N)] for k, s in foto['erros'].items())]
    from . import estudo, grafo
    novo = ProjetoExportado(p, leitura=True)
    for k in (k for k, v in proj.modelos().items() if v.get('bin_anim')):    # pelo clipe, e não pelo arquivo: trocar o arquivo que o clipe toca é o jeito normal de fazer uma skin
        falhas.extend(f'{k}: o grafo perdeu o clipe {estudo.nomes_bin().get(h, f"{h:08x}")}' for h in sorted({h for h, *_ in grafo.clipes(proj, k, True)} - {h for h, *_ in grafo.clipes(novo, k)}))
    declarados = {rel for m in proj.modelos() for rel in ProjetoExportado(p, leitura=True).anims(m).values()}
    falhas.extend(f'ANM fora dos modelos: {arq.relative_to(proj.pacote)}' for arq in proj.pacote.rglob('*.anm')
                  if arq.relative_to(proj.pacote).as_posix() not in declarados)
    if vazios:
        avisos.append('clipes sem medidas funcionais: ' + ', '.join(vazios))
    if any(i['tipo'] == 'efeito' for i in I.values()) and not all(any(f['vfx'].values()) for f in (R, N)):
        falhas.append('efeitos sem comparação mensurável')
    sem_leitura = [s for s, v in N['vfx'].items() if not v]
    if sem_leitura:
        avisos.append('efeitos sem leitura mensurável: ' + ', '.join(sem_leitura))
    medidos = len(esperados) - len(faltam) - len(vazios)
    diz('cobertura', medidos > 0 and not falhas, f'{medidos} de {len(esperados)} clipes e {len(N["vfx"]) - len(sem_leitura)} efeitos medidos', falhas)
    for x in abertos:
        inv = I[x['id']]
        c = (inv or {}).get('conclusao')
        for k in (c or {}).get('criterios', []):
            k['agora'] = valor(N, k['medida'], E.get('nova'))
            k['ok'] = k['agora'] is not None and k['faixa'][0] <= k['agora'] <= k['faixa'][1]
        if c and c.get('criterios'):
            ruim = [k for k in c['criterios'] if not k['ok']]
            t = lambda k: f'{k["medida"]}: antes {_n(k["antes"])}, agora {_n(k["agora"])}, alvo {_n(k["faixa"][0])} a {_n(k["faixa"][1])}, Riot {_n(k["riot"])}'
            diz(f'criterios {x["id"]}', not ruim, f'{len(c["criterios"]) - len(ruim)} de {len(c["criterios"])}', map(t, ruim))
        if L := operacao.medir(memoria, x['id'], lambda k: valor(N, k, E.get('nova'))):
            ruim = [k for k in L if k['ok'] is not True]
            diz(f'memoria {x["id"]}', not ruim if not ruim or any(k['ok'] is False for k in ruim) else None, f'{len(L) - len(ruim)} de {len(L)} exigências da memória',
                (f'{k["id"]}, {k["medida"]}: agora {_n(k["agora"])}, pedido {_n(k["faixa"][0])} a {_n(k["faixa"][1])}' for k in ruim))
        if c and c.get('cenas'):
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                cenas[x['id']] = dict(_medir_cenas(proj, inv, desenhadas))
            for clipe, cena in cenas[x['id']].items():
                diz(f"cena {x['id']} {clipe}", True if cena['ok'] else None,
                    'medida local' if cena['ok'] else 'inconclusiva', cena['pendencias'])
                avisos.extend(f"{clipe}: {a}" for a in cena.get('avisos', []) + cena.get('cliente', []))
        if c and c.get('protege'):
            chave = json.dumps([c['protege'], inv['protegidos']['arquivos']], sort_keys=True)      # as mesmas regiões, contra os mesmos bytes: uma conta só
            L = iguais[chave] = iguais.get(chave) or protecao.conferir(proj, c['protege'], d / inv['protegidos']['pasta'])
            protecoes[x['id']] = L
            ruim = [z for z in L if z['estado'] not in ('ok', 'ausente')]
            diz(f'protecao {x["id"]}', not ruim if not ruim or any(z['estado'] == 'mudou' for z in ruim) else None, f'{len(L) - len(ruim)} de {len(L)} regiões preservadas',
                (f'{z["nome"]}, {z["estado"]}: {z["detalhe"]}' for z in ruim))
    partidas = {(inv or {}).get('antes') for inv in I.values()} - {None}
    P = {}
    for f in partidas:
        partida = _ler(d / f)
        removidos = sorted(partida['clipes'].keys() - N['clipes'].keys())
        if partida['erros']:
            diz('comparação inicial', False, 'erros na versão de partida', partida['erros'].items())
        if removidos:
            diz('clipes removidos', False, 'faltam variantes da versão de partida', removidos)
        foco = set().union(*(escopo(proj, inv) for inv in I.values() if inv['antes'] == f))
        for q in pioras(R, partida, N, foco):
            if q['medida'] not in P or P[q['medida']]['quanto'] < q['quanto']:
                P[q['medida']] = q
    aceitas = [z for z in _ler(d / 'aceitas.json', []) if z.get('marca') == m]
    novas = [q for q in P.values() if q['medida'] not in {z['medida'] for z in aceitas}]
    if partidas:
        novas.sort(key=lambda q: -q['quanto'])
        dito, faca = piora_dita(novas, len(P) - len(novas), proj.nome)
        diz('regressoes', not novas, dito, map(medida_dita, novas), faca)
    if rx:
        anteriores = [_ler(d / f)['riscos'] for f in partidas]
        graves = [y for y in rx['riscos'] if y['grave'] and any(y not in riscos for riscos in anteriores)]
        diz('estrutura', not graves, f'{len(rx["riscos"])} diferenças com efeito no movimento, {len(graves)} graves criadas por nós', (f'{y["titulo"]}: {y["efeito"]}' for y in graves))
    if not proj.cfg.get('sintetico'):
        from . import varredura
        w = varredura.varrer(proj)
        ruim = varredura.pendentes(w)
        diz('varredura', not ruim and not w['lacunas'], f'{w["clipes"]} clipes e {w["quadros"]} quadros, {len(ruim)} defeitos demonstrados', [*w['lacunas'], *map(varredura._linha, ruim)])
        avisos.extend(f'de propósito, segundo o skin.toml: {varredura._linha(x)}. {x["aceito"]}' for x in w['achados'] if x['aceito'])
        avisos.extend(w['notas'])
        a_ver = [dict(clipe=x['clipe'], diz=varredura._linha(x)) for x in w['achados'] if not x['aceito'] and not x['defeito']]
        ok, fim = _roda(proj, 'conferir', str(p))
        diz('integridade', ok, fim)
        ok, fim = _pacote_igual(proj)
        diz('pacote', ok, fim)
    if m != estado.marca(p) or pacote != estado._assinatura([entrega(p)]) or versao != ferramenta():
        sys.exit('a construção, a ferramenta ou o pacote mudou durante a validação')
    r = dict(marca=m, ferramenta=versao, entrega=pacote, excecoes=excecoes, quando=estado.agora(), itens=itens, avisos=avisos,
             aceitas=[dict(z, casos=int(z['medida'] in P or z['medida'].startswith('mudou:'))) for z in aceitas], varredura=a_ver, investigacoes=assinaturas,
             cenas=cenas, protecoes=protecoes, memoria=lida,
             criterios={k: v['conclusao'].get('criterios', []) for k, v in I.items()}, regressoes=list(P.values()))
    # Terceira parte: a ação inteira e o que os hashes dizem que mudou, contra original, partida e aprovadas
    r['historico'] = {z['id']: {k['medida']: valor(N, k['medida'], E.get('nova')) for k in z.get('criterios') or []} for z in aprovados}
    eram = {i: _ler(d / v['antes'])['clipes'] for i, v in I.items()}
    r['estilo'] = {c: t for z in planos for c in z['acao'] if (t := o_que_mudou(eram[z['id']].get(c, {}), N['clipes'].get(c, {})))}
    acao = sorted({c for z in planos for c in z['acao']} | {c for z in aprovados for c in z.get('clipes', [])})
    da_riot, desta = _anms(proj, integral.manifesto(p, True), True), _anms(proj, integral.manifesto(p))
    limites = integral.por_clipe([k for z in planos for k in z.get('pintura') or []])
    r['integral'], registro = integral.montar(p, e, m, r, I, proj.cfg, dict(
        original=series_integrais(proj, [c for c in acao if c in da_riot], True, limites), exportacao=series_integrais(proj, [c for c in acao if c in desta], pintura=limites)))
    with conferencia():                                                     # a última palavra é do disco, não da cache de assinaturas
        mudou = m != estado.marca(p) or versao != ferramenta() or any(assinaturas[k] != entradas(p, v) for k, v in I.items())
        outra = operacao.vinculo(operacao.ler(estado, p), I) != lida
    if mudou:
        sys.exit('a construção, a investigação ou a ferramenta mudou durante a validação')
    if outra:
        sys.exit('a memória do pedido mudou durante a validação. Releia e valide de novo')
    integral.trocar(proj.trabalho / 'validacao.json', json.dumps(r, ensure_ascii=False, indent=1))
    for i in itens:
        print(f'{"ok   " if i["ok"] else "falta" if i["ok"] is None else "FALHA"} {i["nome"]:28} {i["detalhe"]}')
        for z in i['lista'][:a.mostrar]:
            print('       -', z)
        if len(i['lista']) > a.mostrar:
            print(f'       ... e mais {len(i["lista"]) - a.mostrar}: trabalho/validacao.json')
        if i.get('faca'):
            print('      ', i['faca'])
    if cenas:
        print('cenas desenhadas, para abrir: trabalho/previas/cena_PEDIDO_*.png')
    print(*provas_ditas(registro), sep='\n')
    erros, avisos = portao(p, e, m)
    ditos = [x for x in avisos if x.startswith('de propósito, ')]
    for aviso in avisos:
        if aviso not in ditos:
            print('Ressalva:', aviso)
    if ditos:
        print(f'Ressalva: {_conta(len(ditos), "achado declarado", "achados declarados")} de propósito no skin.toml, com motivo. O dono ouve cada um: ./f estado pode {proj.nome} os lista')
    if erros:
        falham = [i['nome'] for i in itens if i['ok'] is not True]
        sys.exit('\n'.join([x for x in erros if not ja_dito(x, falham)] + [f'NÃO PASSOU: {_conta(len(falham), "linha marcada", "linhas marcadas")} com FALHA ou falta na tabela'] * bool(falham)))
    for k in lida:
        operacao.do_laudo(estado, p, k, m)
    print(f'Medidas em ordem. Agora as provas, a passagem cega (./f estado cega {proj.nome}) e a informada (./f estado rodada {proj.nome})')


def _n(v):
    return '–' if v is None else f'{v:.4g}'


