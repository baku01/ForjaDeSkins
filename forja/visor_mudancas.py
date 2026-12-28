"""O que mudou num projeto entre duas olhadas: acha, classifica e monta a lista que a prévia ao vivo mostra.

Recebe o retrato (`R`) e o anterior (`antes`) de `visor_vivo` e devolve itens e o que lembrar até a próxima. Não troca revisão, não tem trava e não guarda nada:
isso é de `visor_vivo`. Do disco lê só o código do projeto e o carimbo de `./f construir`, e nunca executa nada.

O item é {tipo, nome, acao, vista, alvo, clipe, aviso}. `anotar` acrescenta {id, vez, revisao}. Sem `vista`, `aviso` diz por que a prévia não mostra.
"""
import hashlib
import json
import re
import shlex
import time

from . import estudo, formatos as fm, visor_pacote as vp
from .assinaturas import FORA

MAX_FONTE = 32 << 20                                                    # acima disso, arquivo do projeto se compara pela hora
TIPOS = dict(anm='animacao', skn='modelo', skl='modelo', tex='textura', dds='textura', bin='modelo', scb='efeito', sco='efeito')     # os que o visor abre; o BIN se decide pelo que mudou nele
VFX, GRAFO, SKIN, MATERIAL = map(fm.H, ('VfxSystemDefinitionData', 'animationGraphData', 'SkinCharacterDataProperties', 'StaticMaterialDef'))


def digest(d):
    return hashlib.blake2b(d, digest_size=12).digest()


def ident(*x):
    return hashlib.blake2b('\0'.join(x).encode(), digest_size=9).hexdigest()


# ------------------------------------------------------------------ o que mudou
def _entradas(d):
    b = fm.Bin(d)
    return {e.hash: (e.classe, fm._nucleo().bin_gravar(b.versao, [], [(e.hash, e.classe, e.dado)], b'')) for e in b.entradas}


def partes(novo, velho):
    """{classe: {hash da entrada: (nova ou None, velha ou None)}} só do que difere entre dois BINs."""
    (a, x), (b, y) = ((_entradas(d), {e.hash: e for e in fm.Bin(d).entradas}) if d else ({}, {}) for d in (novo, velho))
    r = {}
    for h in a.keys() | b.keys():
        if a.get(h) != b.get(h):
            r.setdefault((a.get(h) or b[h])[0], {})[h] = x.get(h), y.get(h)
    return r


def _tipo_do_bin(rel, partes):
    if '/animations/' in rel:
        return 'animacao'
    return 'efeito' if VFX in partes else 'animacao' if GRAFO in partes else 'modelo'


def diferem(R, antes, campo='arquivos'):
    """-> (caminhos cujo conteúdo não é o da revisão anterior, os que hoje diferem da origem). Na primeira, contra o original e o jogo."""
    de = lambda x: {k: y.digest for k, y in getattr(x, campo).items() if y.mudou} if x else {}
    agora, velho = de(R), de(antes)
    return [k for k in agora.keys() | velho.keys() if agora.get(k) != velho.get(k)], agora


def ultimo(R, antes, partes, F):
    """-> ((caminho mexido por último, tipo), ids dos efeitos que voltaram ao original). O que a skin mostrada não alcança só decide quando nada mais mudou junto. Contra a revisão anterior; na primeira, contra o original e o jogo."""
    L, agora = diferem(R, antes)
    if not L:
        return ((None, None), []) if antes is None else (antes.ultimo, antes.volta)
    corpo, tocam = _corpo(F), clipes(F)
    alcanca = lambda k: fm.hash_caminho(k) in tocam if k.endswith('.anm') else fm.hash_caminho(k) in corpo if k.endswith(('.skn', '.skl')) else _ligado(k, F) or VFX in partes[k] if k.endswith('.bin') else True
    volta, rel = [], max(L, key=lambda k: (alcanca(k), R.arquivos[k].hora if k in agora else 0, k))
    tipo = TIPOS[rel.rsplit('.', 1)[-1]]
    if tipo == 'textura' and ('/particles/' in rel or any(rel in e.arquivos for e in R.efeitos)) and fm.hash_caminho(rel) not in _pele(F):
        tipo = 'efeito'
    if rel.endswith('.bin'):
        tipo = _tipo_do_bin(rel, partes[rel])
    if tipo == 'efeito' and antes:
        volta = _restaurados(R, antes, rel, set(L), rel not in agora)
    solta = rel in agora and rel.endswith(('.tex', '.dds'))
    if tipo == 'efeito' and not volta and (R.efeitos or R.mudos) and (solta or rel not in agora or any(rel in e.arquivos for e in R.mudos)) and not any(a in agora for e in R.efeitos for a in e.arquivos):
        tipo = 'textura' if solta else 'modelo'                         # o efeito mexido saiu ou não tem imagem, e nenhum outro difere
    return (rel, tipo), volta


def _restaurados(R, antes, rel, L, desfez):
    """Os ids dos efeitos que a última gravação devolveu ao original, na ordem em que estavam: já não têm arquivo mexido que os ponha na frente."""
    usa = lambda efeitos, quais: [e.id for e in efeitos if e.arquivos & quais]
    if desfez:
        r = usa(antes.efeitos, L) + usa(antes.mudos, L) + usa(R.efeitos, L)
    else:                                                               # o BIN ainda difere, por outro efeito; se ela também mexeu num novo, vale o novo
        era, e_ = usa(antes.efeitos + antes.mudos, {rel}), usa(R.efeitos + R.mudos, {rel})
        r = [] if set(e_) - set(era) else [i for i in era if i not in e_]
    ha = {e.id for e in R.efeitos}
    return [i for i in dict.fromkeys(r) if i in ha]


def clipes(F):
    """{hash do .anm: nome, no grafo, do clipe que o toca; o mais legível, se houver vários}."""
    r = {}
    for k, c in F.grafo().items():
        if (a := estudo.arquivo_do(c)) is not None:
            r.setdefault(a if isinstance(a, int) else fm.hash_caminho(a.lower()), []).append(estudo.nome(k))
    return {h: min(L, key=lambda n: (bool(re.fullmatch('[0-9a-f]{8}', n)), len(n), n)) for h, L in r.items()}


def _hashes(L):
    """O BIN guarda o caminho em texto ou já como hash."""
    return {x if isinstance(x, int) else fm.hash_caminho(x.lower()) for x in L if x}


def _corpo(F):
    """Hashes da malha e do esqueleto mostrados."""
    a = F.aspecto()
    return _hashes((a['skn'], a['skl']))


def _pele(F):
    """Hashes das texturas de cor da malha mostrada, das partes trocadas inclusive."""
    a = F.aspecto()
    return _hashes(x for parte in ('', *a['ov']) for x in F.cor_de(a, parte)[0])


def _ligado(rel, F):
    return rel == f'data/characters/{F.ch}/skins/skin{F.skin}.bin' or fm.hash_caminho(rel) in map(fm.hash_caminho, F.links)


def dono(rel, F):
    """O personagem da pasta do arquivo, se não for o mostrado: a sombra usa os mesmos nomes de arquivo do campeão."""
    m = re.search(r'(?:^|/)characters/([^/]+)/', rel)
    return m[1] if m and m[1] != F.ch else None


def _sem_imagem(s):
    """Sistema sem nenhum emissor ligado: `visor_efeito` não tem o que desenhar."""
    return all(fm.valor(e, 'disabled') for k in ('complexEmitterDefinitionData', 'simpleEmitterDefinitionData') for e in fm.valor(s, k) or [])


def mudo(e, arquivos, conteudo):
    """O BIN só está em `arquivos` do efeito que mudou nele. Os nomes ficam no próprio arquivo, que passa de revisão em revisão: cada conteúdo se lê uma vez."""
    for x in (arquivos[a] for a in e.arquivos if a.endswith('.bin') and a in arquivos and arquivos[a].guardado):
        if not hasattr(x, 'mudos'):
            x.mudos = {vp._texto(fm.valor(s, 'particleName')) for s in fm.Bin(conteudo(x.guardado)).entradas if s.classe == VFX and _sem_imagem(s)}
        if e.nome in x.mudos or re.sub(r' \([^()]*\)$', '', e.nome) in x.mudos:
            return True
    return False


# ------------------------------------------------------------------ a lista
def _item(tipo, nome, acao, vista=None, alvo=None, clipe=None, aviso='', **mais):
    return dict(tipo=tipo, nome=vp._texto(nome) or '?', acao=acao, vista=vista, alvo=alvo, clipe=clipe, aviso=aviso, **mais)


def _do_bin(rel, R, partes, F, desfeito):
    """Um BIN guarda de tudo: um item por efeito e por clipe do grafo que mudou, e um por classe no resto."""
    acao = lambda n, v: 'restaurado' if desfeito else 'criado' if v is None else 'removido' if n is None else 'alterado'
    ligado, r = _ligado(rel, F), []
    arq, fora = rel.rsplit('/', 1)[-1], 'É de outra skin ou de outro modelo do projeto, e a prévia mostra só o principal.'
    por_nome = {}
    for e in R.efeitos:
        por_nome.setdefault(re.sub(r' \([^()]*\)$', '', e.nome), e)
        por_nome[e.nome] = e
    for classe, L in partes[rel].items():
        if classe == VFX:
            for n, v in L.values():
                nome = vp._texto(fm.valor(n or v, 'particleName')) or 'Efeito'
                e = por_nome.get(nome) if n is not None else None
                r.append(_item('efeito', nome, 'restaurado' if e and e.id in R.volta else acao(n, v), 'efeito' if e else None, e and e.id,
                               aviso='' if e else 'O efeito saiu do arquivo.' if n is None else 'Todos os emissores deste efeito estão desligados: não há o que desenhar.' if _sem_imagem(n) else 'O efeito não está entre os que a skin liga: a prévia não o alcança.'))
        elif classe == GRAFO:
            meu = fm.valor(fm.campo(F.e, 'SkinAnimationProperties'), 'AnimationGraphData')
            for h, (n, v) in L.items():
                a, b = (dict(fm.valor(g, 'mClipDataMap') or []) if g is not None else {} for g in (n, v))
                forma = lambda c: c and fm._nucleo().bin_gravar(3, [], [(0, 0, c.dado)], b'') + c.classe.to_bytes(4, 'little')
                mudou = [k for k in a.keys() | b.keys() if forma(a.get(k)) != forma(b.get(k))]
                for k in sorted(mudou, key=lambda k: str(estudo.nome(k))):
                    ve = h == meu and k in a
                    r.append(_item('animacao', estudo.nome(k), acao(a.get(k), b.get(k)), 'modelo' if ve else None, clipe=estudo.nome(k) if ve else None, aviso='' if ve else 'O clipe saiu do grafo.' if k not in a else fora))
                if not mudou:
                    r.append(_item('animacao', f'Grafo de animação ({arq})', acao(n, v), aviso='Mudou a troca entre clipes ou outro dado do grafo. A prévia toca um clipe por vez: confira no jogo.'))
        elif classe in (SKIN, MATERIAL):
            r.append(_item('modelo', ('Dados da skin' if classe == SKIN else 'Material') + f' ({arq})', acao(*next(iter(L.values()))), 'modelo' if ligado else None, aviso='' if ligado else fora))
        else:
            r.append(_item('dados', f'{estudo.nome(classe)} ({arq})', acao(*next(iter(L.values()))), aviso='Dado do jogo sem imagem na prévia: confira no jogo.'))
    return r or [_item('dados', arq, 'restaurado' if desfeito else 'alterado', aviso='Mudou só a lista de arquivos ligados ou a ordem dentro do arquivo. A prévia não tem o que mostrar.')]


def listar(R, antes, partes, jogo, A, F, P):
    """Um item por coisa que esta gravação mudou, a mais recente primeiro; a que decide `alterado` na frente."""
    r, (L, agora) = [], diferem(R, antes)
    velho = {k for k, x in antes.arquivos.items() if x.mudou} | {k for k, x in antes.outros.items() if x.mudou} if antes else set()
    existe = lambda k: k in A['original'] or (P.original / k).is_file() or fm.hash_caminho(k) in jogo.blocos
    acao = lambda k, tem: 'alterado' if tem and (k in velho or existe(k)) else 'criado' if tem else 'restaurado' if existe(k) else 'removido'
    corpo, tocam, pele = _corpo(F), clipes(F), _pele(F)
    for k in sorted(L, key=lambda k: (k == R.ultimo[0], R.arquivos[k].hora if k in agora else 0, k), reverse=True):
        nome, ext, faz = k.rsplit('/', 1)[-1], k.rsplit('.', 1)[-1], acao(k, k in agora)
        e, fora = next((e for e in R.efeitos if k in e.arquivos), None), f'é de {d}.' if (d := dono(k, F)) else 'é de outro modelo ou ficou solto.'
        if ext == 'bin':
            novos = _do_bin(k, R, partes, F, k not in agora)
            r += sorted(novos, key=lambda x: (k, x['tipo']) != R.ultimo)
        elif ext in ('tex', 'dds'):
            alvo = ident(P.pasta.name, 'textura', k) if k in agora else None
            meu = fm.hash_caminho(k) in pele                            # do corpo e de efeitos ao mesmo tempo: abre a textura, e cada efeito vem logo depois
            r.append(_item('efeito', nome, faz, 'efeito', e.id) if e and not meu else _item('textura', nome, faz, 'textura', alvo) if alvo else _item('textura', nome, faz, 'modelo'))
            r += [_item('efeito', x.nome, faz, 'efeito', x.id) for x in R.efeitos if meu and k in x.arquivos]
        elif ext == 'anm':
            c = tocam.get(fm.hash_caminho(k))
            r.append(_item('animacao', nome, faz, 'modelo' if c else None, clipe=c, aviso='' if c else 'Nenhum clipe da skin mostrada toca este arquivo: ' + fora))
        elif ext in ('skn', 'skl'):
            meu = fm.hash_caminho(k) in corpo
            r.append(_item('modelo', nome, faz, 'modelo' if meu else None, aviso='' if meu else 'Não é a malha nem o esqueleto da skin mostrada: ' + fora))
        else:
            r.append(_item('efeito', nome, faz, 'efeito' if e else None, e and e.id, aviso='' if e else 'Nenhum efeito com imagem usa esta malha.'))
    M, tem = diferem(R, antes, 'outros')
    for k in sorted(M, key=lambda k: (R.outros[k].hora if k in tem else 0, k), reverse=True):
        ext = k.rsplit('.', 1)[-1] if '.' in k.rsplit('/', 1)[-1] else ''
        som = ext in ('bnk', 'wpk')
        r.append(_item('som' if som else 'outro', k.rsplit('/', 1)[-1], acao(k, k in tem), aviso='A prévia não toca som: ouça no jogo.' if som else f'A prévia não abre arquivo {"." + ext if ext else "sem extensão"}: confira no jogo.'))
    return r


# ------------------------------------------------------------------ código e etapas
def _fontes(p):
    """As de `estado.fontes`, sem as cópias de ensaio de `controle/`: são centenas de MB que ninguém edita ali, e isto roda a cada consulta."""
    r = []
    for x in sorted(p.iterdir()):
        if not x.name.startswith(('.', 'copia_')) and x.name not in (*FORA, 'controle', 'estado.json'):
            r += [f for f in ([x] if x.is_file() else sorted(x.rglob('*'))) if f.is_file() and '__pycache__' not in f.parts and not f.name.startswith('.') and f.suffix != '.md']
    return r


def codigo(P, fontes):
    """-> (itens, {arquivo: (chave, digest)}, hora da última construção). Itens dos arquivos do projeto (etapas, `comum.py`, dados) que mudaram desde a última consulta; na primeira, dos mais novos que a construção. Nada é executado."""
    r, agora = [], {}
    f = P.trabalho / 'construido.json'
    feito = f.stat().st_mtime_ns if f.is_file() else None
    for x in _fontes(P.pasta):
        try:
            if x.is_symlink():
                continue
            s, rel = x.stat(), x.relative_to(P.pasta).as_posix()
            chave, velho = (s.st_mtime_ns, s.st_size, s.st_ino), (fontes or {}).get(rel)
            agora[rel] = velho if velho and velho[0] == chave else (chave, digest(x.read_bytes()) if s.st_size <= MAX_FONTE else chave)
        except OSError:                                                 # trocado neste instante: a próxima consulta o vê
            if rel in (fontes or {}):
                agora[rel] = fontes[rel]
    for rel in sorted(agora.keys() | (fontes or {}).keys()):
        a, b = agora.get(rel), (fontes or {}).get(rel)
        if (a and b and a[1] == b[1]) or fontes is None and (feito is None or a[0][0] <= feito):
            continue
        r.append(_item('fonte', rel.rsplit('/', 1)[-1], 'alterado' if a and (b or fontes is None) else 'criado' if a else 'removido', fonte=a[0][0] if a else time.time_ns(),
                       aviso=f'Ainda não construído, então não aparece na skin: ./f construir {shlex.quote(P.pasta.name)}' + (f' --desde {shlex.quote(rel)}' if rel in P.cfg.get('etapas', []) else '')))
    return r, agora, feito


def carimbos(P):
    """{etapa: (marca, vez)} da última construção, e a hora do arquivo. Meio gravado, (None, None): fica para a próxima consulta."""
    f = P.trabalho / 'construido.json'
    try:
        d = json.loads(f.read_text(encoding='utf8'))
        return {str(k): (x.get('marca'), x.get('vez')) for k, x in d['etapas'].items()}, f.stat().st_mtime_ns
    except FileNotFoundError:
        return {}, 0
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return None, None


def etapas(R, visto, agora, hora):
    """-> (itens, o que guardar em `visto` até a próxima consulta). Itens das construções que não deixaram nada para ver: a que tem resultado já aparece pelos arquivos dela."""
    if agora is None:
        return [], visto
    tudo = {k: x.digest for L in (R.arquivos, R.outros) for k, x in L.items() if x.mudou}
    if visto is None or visto[1] == hora:
        return [], visto or (agora, hora, tudo)
    velhos, _, era = visto
    feitas, perdidas = [k for k, x in agora.items() if velhos.get(k) != x], [k for k in velhos if k not in agora]
    r = []
    if feitas and tudo == era:
        r = [_item('etapa', k, 'construida', aviso='Rodou inteira e não mudou nenhum arquivo da skin.') for k in feitas]
    elif perdidas and not feitas:
        r = [_item('etapa', ', '.join(perdidas), 'alterado', aviso='Começou e ainda não terminou inteira: em andamento, em rascunho, com opções extras ou com falha. O que ela gravou aparece aqui.')]
    elif not feitas and tudo == era:
        r = [_item('etapa', 'Construção', 'alterado', aviso='Rodou sem terminar uma etapa inteira (rascunho, opções extras ou falha) e não mudou nenhum arquivo da skin.')]
    # Etapa que só começou guarda a base de antes: o resultado dela se compara com o que havia quando partiu.
    return r, (agora, hora, tudo if feitas else era)


# ------------------------------------------------------------------ histórico
def anotar(historico, itens, vez, revisao, guarda):
    """O histórico com esta gravação na frente. Guarda até `guarda` itens, e a última gravação sempre inteira."""
    return [*(dict(x, id=f'{vez}-{i}', vez=vez, revisao=revisao) for i, x in enumerate(itens)), *historico][:max(guarda, len(itens))]


def mostrar(itens, ha, feito):
    """A lista como sai agora, com `ha`, os ids que a revisão tem, e `feito`, a hora da última construção: o alvo que uma gravação mais nova desfez já não abre, e o código que já foi construído não está mais pendente."""
    r = []
    for x in itens:
        x = dict(x)
        hora = x.pop('fonte', None)
        if x['alvo'] and x['alvo'] not in ha:
            x.update(vista=None, alvo=None, aviso='Uma gravação mais nova desfez esta mudança.')
        if hora and feito and feito > hora:
            x['aviso'] = 'O projeto já foi construído depois desta edição. O que ela mudou na skin aparece nos outros itens.'
        r.append(x)
    return r


def faltam(velho, A):
    """O que está no disco e ainda não virou revisão. `velho` é a assinatura da revisão atual, ou None."""
    velho = velho or dict(pacote={}, outros={}, previa={})
    L = {}
    for c in ('pacote', 'outros', 'previa'):
        for k in A[c].keys() | velho[c].keys():
            if A[c].get(k) != velho[c].get(k):
                L[k] = max(L.get(k, 0), A[c].get(k, (0,))[0])
    return dict(total=len(L), nomes=[vp._texto(k.rsplit('/', 1)[-1]) for k in sorted(L, key=lambda k: (L[k], k), reverse=True)[:8]]) if L else None
