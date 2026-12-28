"""O que uma edição alcança: dito antes de editar e medido depois. Existe para corrigir uma vez só, porque quem mexe num osso sem saber o que ele puxa conserta um lugar e estraga outro.

Antes: `./f inspecionar NOME --impacto ALVO`, com um osso, uma submalha ou um clipe. Só lê: a versão de agora, a última varredura e o índice das skins da Riot. O que a skin ainda não tem (peça
nova, clipe novo) não aparece.
Depois: `./f construir` compara o pacote com o de quando começou (`mudou`) e diz que peças e clipes mudaram, em que osso e quanto. Nenhum dos dois diz se a mudança é boa."""
import ast
import collections
import json
import re

import numpy as np

from . import anatomia, contato, estudo, formatos as fm, grafo, varredura as va
from .base import banco
from .esqueleto import Esqueleto, para_interno
from .projeto import ProjetoExportado, no_disco


def _lista(s, k=6):
    return ', '.join(map(str, s[:k])) + (f' e mais {len(s) - k}' if len(s) > k else '')


def _conta(c, k=6):
    return _lista([f'{n} ({v})' for n, v in c.most_common()], k)


def _cm(x):
    return f'{x:.1f}'.replace('.', ',') + ' cm'


def _pai(E, i):
    return E.nomes[E.pai[i]] if E.pai[i] >= 0 else 'nenhum: é a raiz'


ESTACIONA = 15.      # m


# ------------------------------------------------------------------ antes de editar
def comando(proj, a):
    """./f inspecionar NOME --impacto ALVO [ALVO ...]"""
    P, falta = ProjetoExportado(proj.pasta, leitura=True), []
    for alvo in a.impacto:
        L = achar(P, alvo)
        falta += [] if L else [alvo]
        for tipo, modelo, nome in L:
            print(f'{tipo} {nome}' + ('' if modelo == 'principal' else f' ({modelo})'))
            print(*dict(osso=osso, submalha=submalha, clipe=clipe)[tipo](P, modelo, nome), sep='\n')
    if falta:
        raise SystemExit(f'nenhum osso, submalha ou clipe chamado {_lista(falta)}. Os nomes estão em ./f inspecionar {proj.nome} --ossos')


def achar(proj, alvo):
    """[(tipo, modelo, nome)] do que se chama `alvo` no projeto, sem ligar para maiúscula."""
    r, igual = [], lambda n: n.lower() == alvo.lower()
    for modelo in proj.modelos():
        m = va._abrir(proj, modelo, False)[0]
        r += [('osso', modelo, n) for n in m.E.nomes if igual(n)] + [('submalha', modelo, n) for n in m.nomes if igual(n)] + [('clipe', modelo, n) for n in proj.curtos(modelo) if igual(n)]
        r += [('clipe', modelo, nome) for nome, rel in proj.curtos(modelo).items() if igual(rel.rsplit('/', 1)[-1].removesuffix('.anm')) and ('clipe', modelo, nome) not in r]
    for modelo in proj.modelos() if not r else ():                      # `idle1` de annie_2012_idle1, como os outros comandos aceitam
        try:
            r.append(('clipe', modelo, proj.nome_curto(alvo, modelo)))
        except SystemExit:
            pass
    return r


def _posados(proj, modelo):
    """{clipe: (T, R, S, trilhas)} do que o jogo toca nesta versão."""
    m, toca = va._abrir(proj, modelo, False)[0], grafo.tocados(proj, modelo)
    return {n: fm.ler_anm(m.pega(rel), m.E.sk) for n, rel in proj.curtos(modelo).items() if rel.lower() in toca and m.pega(rel).is_file()}


def _nas_etapas(proj, *nomes):
    """['golpes.py:41'] em que o código do projeto cita um destes nomes: inteiro, sem o lado (`Hand`) ou por padrão (`[LR]_Hand`)."""
    r, nomes = [], {*nomes, *(n[2:] for n in nomes if n[:2] in ('L_', 'R_'))}
    for f in sorted(proj.pasta.glob('*.py')):
        for x in ast.walk(ast.parse(f.read_text(encoding='utf8'))):
            if isinstance(x, ast.Constant) and isinstance(x.value, str) and 1 < len(x.value) < 400 and '\n' not in x.value and ' ' not in x.value:
                try:
                    casa = any(x.value.lower() == n.lower() or re.search(r'[\^$\[(|]', x.value) and re.search(x.value, n) for n in nomes)
                except re.error:
                    casa = False
                if casa and (onde := f'{f.name}:{x.lineno}') not in r:
                    r.append(onde)
    return r


def _quem_mais(proj, coluna, rel):
    """Outras skins da Riot que usam o mesmo arquivo: se ele for trocado no lugar, mudam junto."""
    try:
        L = banco.consultar(f'SELECT ch, skin, chroma FROM skins WHERE {coluna}=? ORDER BY ch, skin', f'{fm.hash_caminho(rel.lower()):016x}')
    except SystemExit:
        return None
    return [f'{x["ch"]}/{x["skin"]}' + (' (croma)' if x['chroma'] else '') for x in L]


def _achados(proj, serve):
    """Do laudo da última varredura, os achados em que `serve(achado)`."""
    f = proj.trabalho / 'varredura.json'
    L = json.loads(f.read_text(encoding='utf8')).get('achados', []) if f.is_file() else []
    return [f'{"de propósito" if x["aceito"] else "DEFEITO" if x["defeito"] else "conferir"} {x["clipe"]}:{x["quadro"]} {x["chave"].rpartition(": ")[2]}' for x in L if serve(x)]


def osso(proj, modelo, nome):
    m, S, s = va._abrir(proj, modelo, False)
    E = m.E
    i, linhas = E.id(nome), []
    ramo = np.array(E.descendentes(i))
    dele, so = ((np.isin(S.b, x) * S.w).sum(1) * s.usado for x in (ramo, [i]))
    diz = lambda k, v: linhas.append(f'  {k}: {v}') if v else None
    peca = lambda v: collections.Counter(S.nomes[k] for k in S.sub[v])
    outro = {'l': 'R', 'r': 'L', 'L': 'R', 'R': 'L'}
    vira = lambda n: outro[n[0]] + n[1:] if n[:2].lower() in ('l_', 'r_') else n
    par = next((k for k, n in enumerate(E.nomes) if n.lower() == vira(nome).lower()), i)      # o osso do outro lado
    diz('pai', _pai(E, i) + (f'. ATENÇÃO: {E.nomes[par]} é filho de {_pai(E, par)}, e os dois lados não se movem igual' if par != i and vira(_pai(E, i)).lower() != _pai(E, par).lower() else ''))
    diz('leva junto', f'{len(ramo) - 1} ossos: ' + _lista([E.nomes[k] for k in ramo if k != i], 10) if len(ramo) > 1 else 'nenhum outro osso')
    diz('pele', f'{(dele > .01).sum()} vértices seguem o ramo, {(so > .01).sum()} por este osso ({s.area[dele > .5].sum() / s.area[s.usado].sum():.0%} da área): {_conta(peca(dele > .01))}' if (dele > .01).any()
        else 'nenhuma: só leva outros ossos, efeitos ou encaixes')
    fora = lambda par: np.isin(par, ramo).sum(1) == 1
    vizinho = lambda par: collections.Counter(E.nomes[k] for k in par[fora(par)].ravel() if k not in ramo)
    diz('divisa, onde a malha estica se só ele mudar', _conta(vizinho(S.par)))
    diz('emenda com pesos diferentes, onde pode abrir', _conta(vizinho(S.par_emenda)))
    diz('peça que encosta nele, ou ele nela', _conta(collections.Counter(S.nomes[S.sub[a[0]]] for a, b, *_ in S.pecas if (dele[a] > .5).mean() > .5 != ((dele[b] > .5).mean() > .5))))
    P, partes = contato.pares(m)
    seu = {k for k, p in partes.items() if any(re.search(p['ossos'], E.nomes[k2]) for k2 in ramo)}
    diz('contato a conferir', _lista([f'{a} com {b}' for a, b in P if (a in seu) != (b in seu) or a in seu and a == b], 8))
    C, mexe, some = _posados(proj, modelo), [], []
    for c, (T, R, X, _, tem) in C.items():
        g = np.degrees(2 * np.arccos(np.clip(np.abs((R[:, i] * R[0, i]).sum(-1)), 0, 1)))
        mexe.append((float(g.max()), int(g.argmax()), c))
        if (np.abs(X[:, i]).max(-1) <= .3).all():
            some.append(c)
    mexe.sort(reverse=True)
    diz('gira mais em', _lista([f'{c}:{q} ({g:.0f}°)' for g, q, c in mexe if g > 2]) or f'nenhum dos {len(C)} clipes')
    diz('escondido por escala em', f'{len(some)} de {len(C)} clipes: {_lista(some)}' if some else None)
    nomes = {E.nomes[k].lower() for k in ramo}
    H = {fm.H(n): n for n in nomes}
    ev = collections.defaultdict(set)
    por = {k: c for c, rel in proj.curtos(modelo).items() for k in grafo.tocados(proj, modelo).get(rel.lower(), ())}
    for k, c, _ in grafo.clipes(proj, modelo):
        for _, e in fm.valor(c, 'mEventDataMap', []) or []:
            for y in fm.percorrer(e):
                if isinstance(getattr(y, 'dado', None), int) and not isinstance(y.dado, bool) and y.dado in H:
                    ev[estudo.nome(e.classe).removesuffix('EventData'), H[y.dado]].add(por.get(k, estudo.nome(k)))
    diz('eventos presos a ele', _lista([f'{t} em {n} ({_lista(sorted(c), 3)})' for (t, n), c in ev.items()]))
    outros = []
    for o in proj.modelos():
        if o != modelo:
            Eo = va._abrir(proj, o, False)[0].E
            outros.append(f'{o} tem o mesmo osso' + ('' if (Eo.pai[Eo.id(nome)] >= 0 and Eo.nomes[Eo.pai[Eo.id(nome)]]) == (E.pai[i] >= 0 and E.nomes[E.pai[i]]) else ', com outro pai') if nome in Eo.nomes else f'{o} não tem este osso')
    diz('outros corpos do projeto', '; '.join(outros))
    diz('a varredura já diz', _lista(_achados(proj, lambda x: (x['clipe'].rpartition(':')[0] or 'principal') == modelo and (nomes & {z.lower() for z in x.get('ossos') or [x.get('osso') or '']}
                                                                                                                      or x.get('junta') in {k for k, j in S.C.items() if j in ramo}))))
    diz('o projeto já mexe nele em', _lista(_nas_etapas(proj, nome), 10))
    skl, skn = (_quem_mais(proj, k, proj.rel(modelo, k)) for k in ('skl', 'skn'))
    linhas += [f'  se mudar o repouso, o pai ou o tamanho: o esqueleto, e os {len(C)} clipes que o jogo toca precisam ser regravados' + (f'. O original serve a {_lista(skl)}' if skl else ''),
               f'  se mudar os pesos: só a malha' + (f'. A original serve a {_lista(skn)}' if skn else ''), '  se mudar a pose: só o clipe editado, e as trocas dele com os vizinhos']
    if mexe and mexe[0][0] > 2:
        linhas.append(f'  ver antes e depois: ./f folha {proj.nome} {" ".join(f"{c}:{q}" for _, q, c in mexe[:3])} --contra --vistas frente,lado' + ('' if modelo == 'principal' else f' --modelo {modelo}'))
    return linhas


def submalha(proj, modelo, nome):
    m, S, s = va._abrir(proj, modelo, False)
    k, linhas = m.nomes.index(nome), []
    diz = lambda t, v: linhas.append(f'  {t}: {v}') if v else None
    F = S.F[S.sub[S.F[:, 0]] == k]
    v = np.unique(F)
    diz('tamanho', f'{len(v)} vértices, {len(F)} triângulos, {s.area[v].sum() / s.area[s.usado].sum():.0%} da pele do modelo')
    diz('ossos que a puxam', _conta(collections.Counter(S.E.nomes[i] for i in S.dom[v]), 8))
    usado = np.flatnonzero(s.usado)
    ponto = np.full(len(S.p), -1)
    ponto[usado] = va.linhas(np.round(S.p[usado] * 1e4).astype(np.int64))
    abre = {int(x) for x in ponto[S.emendas[(S.sub[S.emendas] == k).sum(1) == 1]].ravel()}
    junto = []
    for j, n in enumerate(m.nomes):
        if j != k and len(c := np.intersect1d(ponto[v], ponto[usado[S.sub[usado] == j]])):
            pesos = sum(int(x) in abre for x in c)
            junto.append((len(c), f'{n} em {len(c)} pontos' + (f', {pesos} com pesos diferentes, que podem abrir' if pesos else '')))
    diz('costura com', '; '.join(x for _, x in sorted(junto, reverse=True)[:5]))
    tx = proj.cfg['modelo'][modelo].get('texturas', {})
    da = lambda n: next((x for c, x in tx.items() if c.lower() == n.lower()), tx.get('*'))
    if da(nome):
        mesma = [n for n in m.nomes if n != nome and da(n) == da(nome)]
        pinta = lambda n: _uv(S.F[S.sub[S.F[:, 0]] == m.nomes.index(n)], m.uv)
        minha = pinta(nome)
        cobre = {n: (minha & pinta(n)).sum() / max(1, minha.sum()) for n in mesma}
        diz('textura', da(nome).rsplit('/', 1)[-1] + (f', a mesma de {_lista(mesma)}' if mesma else '')
            + (f'. Pintar aqui pinta também: {_lista([f"{n} ({x:.0%} da área dela)" for n, x in sorted(cobre.items(), key=lambda y: -y[1]) if x > .02])}' if max(cobre.values(), default=0) > .02 else ''))
    sempre, nunca, troca = [], [], []
    for c, (T, *_) in _posados(proj, modelo).items():
        for vis in m.aparencias(c, range(len(T))):
            x = vis[:, k]
            (sempre if x.all() else nunca if not x.any() else troca).append(c if x.all() or not x.any() else f'{c}:{int(np.flatnonzero(np.diff(x.astype(int)))[0]) + 1}')
    diz('aparece', f'em {len(sempre)} clipes inteiros' + (f'; entra ou sai no meio de {_lista(troca)}' if troca else '') + (f'; escondida em {len(nunca)}' + (f' ({_lista(nunca)})' if len(nunca) <= len(sempre) else '') if nunca else ''))
    diz('partes de [colisao] que a leem', _lista([p for p, x in proj.cfg.get('colisao', {}).get('partes', {}).items() if nome in x.get('submesh', [])]))
    diz('outros corpos do projeto', '; '.join(f'{o} tem a mesma peça' for o in proj.modelos() if o != modelo and nome in va._abrir(proj, o, False)[0].nomes))
    diz('a varredura já diz', _lista(_achados(proj, lambda x: (x['clipe'].rpartition(':')[0] or 'principal') == modelo and x.get('vertice') is not None and S.sub[x['vertice']] == k)))
    diz('o projeto já mexe nela em', _lista(_nas_etapas(proj, nome), 10))
    dela = _quem_mais(proj, 'skn', proj.rel(modelo, 'skn'))
    linhas += ['  se mudar a forma ou os pesos: a malha inteira é um arquivo só, e as costuras acima andam juntas' + (f'. A original serve a {_lista(dela)}' if dela else ''),
               '  se mudar a UV ou a textura: confira as peças que dividem a imagem']
    if ver := troca or [f'{c}:0' for c in sempre]:
        linhas.append(f'  ver antes e depois: ./f folha {proj.nome} {" ".join(ver[:3])} --contra --vistas frente,lado' + ('' if modelo == 'principal' else f' --modelo {modelo}'))
    return linhas


def _uv(F, uv, lado=256):
    """Máscara (lado, lado) dos pontos da imagem que estas faces usam."""
    from PIL import Image, ImageDraw
    im = Image.new('1', (lado, lado))
    d = ImageDraw.Draw(im)
    for t in (uv[F] % 1.0001 * lado).reshape(-1, 6):
        d.polygon([*t], fill=1)
    return np.array(im)


def clipe(proj, modelo, nome):
    m, linhas = va._abrir(proj, modelo, False)[0], []
    diz = lambda t, v: linhas.append(f'  {t}: {v}') if v else None
    rel = proj.curtos(modelo)[nome]
    toca, curto = grafo.tocados(proj, modelo), {r.lower(): c for c, r in proj.curtos(modelo).items()}
    f = m.pega(rel)
    diz('arquivo', rel)
    if f.is_file():
        T, R, X, fps, tem = fm.ler_anm(f, m.E.sk)
        ritmo = grafo.ritmo(proj, rel, modelo)
        diz('tamanho', f'{len(T)} quadros, {(len(T) - 1) / ritmo:.2f} s no jogo, {int(tem.sum())} de {len(m.E)} ossos com trilha')
    seus = toca.get(rel.lower(), [])
    diz('clipes do grafo que o tocam', _lista([estudo.nome(k) for k in seus]) or 'nenhum: o jogo não toca este arquivo')
    T = grafo.trocas_de_clipe(proj, modelo)
    antes, depois = (sorted({curto.get(p[j], p[j]) for p in T if p[1 - j] == rel.lower() and p[j] != rel.lower()}) for j in (0, 1))
    diz('entra depois de', _lista(antes, 8))
    diz('dá lugar a', _lista(depois, 8))
    ev = collections.defaultdict(list)
    for k, c, _ in grafo.clipes(proj, modelo):
        if k in seus:
            for _, e in fm.valor(c, 'mEventDataMap', []) or []:
                ev[estudo.nome(e.classe).removesuffix('EventData')].append(int(fm.valor(e, 'mStartFrame', 0) or 0))
    diz('eventos presos a quadro', '; '.join(f'{t} em {_lista([f"q{q}" for q in sorted(set(Q))])}' for t, Q in sorted(ev.items())))
    diz('outros corpos do projeto', '; '.join(f'{o} toca o mesmo arquivo' if any(r.lower() == rel.lower() for r in proj.curtos(o).values()) else f'{o} tem o seu {nome}'
                                               for o in proj.modelos() if o != modelo and (nome in proj.curtos(o) or any(r.lower() == rel.lower() for r in proj.curtos(o).values()))))
    diz('a varredura já diz', _lista(_achados(proj, lambda x: x['clipe'] == (nome if modelo == 'principal' else f'{modelo}:{nome}') or x['chave'].endswith(f' de {nome}'))))
    diz('o projeto já mexe nele em', _lista(_nas_etapas(proj, nome, rel.rsplit('/', 1)[-1].removesuffix('.anm')), 10))
    try:
        usa = [x['grafo'] for x in banco.consultar('SELECT DISTINCT grafo FROM clipes WHERE anm=? ORDER BY grafo', f'{fm.hash_caminho(rel.lower()):016x}')]
    except SystemExit:
        usa = []
    diz('no jogo, tocam o arquivo original os grafos de', _lista(usa, 8))
    linhas += ['  se mudar a pose do começo ou do fim: as trocas acima saltam, e a do ciclo também', '  se mudar a duração ou o ritmo: os eventos acima saem do instante, e o dano do jogo não acompanha']
    linhas.append(f'  ver antes e depois: ./f video {proj.nome} {nome}' + ('' if modelo == 'principal' else f' --modelo {modelo}'))
    return linhas

# ------------------------------------------------------------------ depois de editar
def _pesos(E, v):
    W = np.zeros((len(v), len(E)), 'f4')
    np.add.at(W, (np.arange(len(v))[:, None], E.infl[v['b']]), v['w'])
    return W


def _pele_aberta(d, E):
    """Por osso, as arestas com face de um lado só (borda ou furo) e os triângulos do avesso, que o jogo não desenha: contra a normal dos vértices, ou com o sentido trocado em duas arestas.
    Soldado por posição: costura de UV e divisa entre peças não contam."""
    F, v = np.asarray(d['idx'], int).reshape(-1, 3), d['v']

    def lados(desloca):
        j = np.unique(np.floor(v['p'] * 50 + desloca), axis=0, return_inverse=True)[1].ravel()[F]      # 0,2 mm
        some = (j[:, 0] == j[:, 1]) | (j[:, 1] == j[:, 2]) | (j[:, 0] == j[:, 2])
        a = np.concatenate([j[:, [0, 1]], j[:, [1, 2]], j[:, [2, 0]]])
        a[np.tile(some, 3)] = -1
        _, onde, n = np.unique(np.sort(a, 1), axis=0, return_inverse=True, return_counts=True)
        onde, vai, fica = onde.ravel(), a[:, 0] < a[:, 1], a[:, 0] >= 0
        return (n[onde] == 1) & fica, (n[onde] == 2) & np.isin(np.bincount(onde, vai)[onde], (0, 2)) & fica
    (abre, troca), (abre2, troca2) = lados(0.), lados(.5)      # duas grades: ponto na divisa de uma célula não vira furo
    N = np.cross(v['p'][F[:, 1]] - v['p'][F[:, 0]], v['p'][F[:, 2]] - v['p'][F[:, 0]])
    n = v['n'][F].sum(1)
    contra = (N * n).sum(1) / np.maximum(np.linalg.norm(N, axis=1) * np.linalg.norm(n, axis=1), 1e-9)
    avesso = (contra * (np.sign(np.sign(contra).sum()) or 1) < -.2) | ((troca & troca2).reshape(3, -1).sum(0) >= 2)
    avesso &= np.linalg.norm(N, axis=1) > .04      # a lasca de menos de 2 mm² não se vê
    dono = E.infl[v['b'][np.arange(len(v)), v['w'].argmax(1)]]
    return [collections.Counter(E.nomes[k] for k in dono[x]) for x in (F.T.ravel()[abre & abre2], F[avesso, 0])]


def _malha(a, b, A, B):
    """O que mudou em cada peça, da malha `a` para a `b` (de `ler_skn`), com os esqueletos delas."""
    velhas, linhas = {s[0]: s[1:3] for s in a['subs']}, []
    for nome, v0, n, *_ in b['subs']:
        if nome not in velhas:
            linhas.append(f'{nome} é nova ({n} vértices)')
            continue
        i, m = velhas.pop(nome)
        if m != n:
            linhas.append(f'{nome} foi de {m} para {n} vértices')
            continue
        x, y, dito = a['v'][i:i + n], b['v'][v0:v0 + n], []
        d = np.linalg.norm(para_interno(y['p']) - para_interno(x['p']), axis=1) * 100
        if (d > .01).any():
            dito.append(f'forma em {(d > .01).sum()} vértices, até {_cm(d.max())}')
        P, Q = _pesos(A, x), _pesos(B, y)
        comuns = [k for k in B.nomes if k in A.nomes]
        D = Q.copy()
        D[:, [B.id(k) for k in comuns]] -= P[:, [A.id(k) for k in comuns]]
        if (m := np.abs(D).max(1) > .01).any():
            ganha = D[m].clip(0).sum(0)
            dito.append(f'pesos em {m.sum()} vértices, para {_lista([B.nomes[k] for k in np.argsort(-ganha)[:4] if ganha[k] > .05 * ganha.sum()])}')
        if (u := np.abs(x['uv'] - y['uv']).max(1) > 1e-3).any():
            dito.append(f'UV em {u.sum()}')
        if dito:
            linhas.append(f'{nome}: ' + '; '.join(dito))
    for era, e, o_que in zip(_pele_aberta(a, A), _pele_aberta(b, B), ('arestas abertas (furo, ou borda de peça nova)', 'triângulos do avesso, que o jogo não desenha')):
        if (mais := e - era).total() > 2:      # um furo tem três arestas ou mais
            linhas.append(f'mais {mais.total()} {o_que}: {_conta(mais, 4)}')
    return linhas + [f'{nome} saiu' for nome in velhas]


def _clipe(a, b, A, B, pele):
    """(ossos mexidos, cm, osso, quadro, quadros mudados) de um clipe, ou None se nada que se vê mudou. `pele`: os ossos de B que levam pele."""
    x, y = fm.ler_anm(a, A.sk)[:3], fm.ler_anm(b, B.sk)[:3]
    if len(x[0]) != len(y[0]):
        return f'de {len(x[0])} para {len(y[0])} quadros'
    ids = [(A.id(n), B.id(n)) for n in B.nomes if n in A.nomes]
    i, j = np.array(ids).T
    V, W = A.fk(*x)[:, i], B.fk(*y)[:, j]
    # quanto anda um ponto a 10 cm da junta: o que o osso saiu do lugar e o que girou
    d = (np.linalg.norm(V[..., :3, 3] - W[..., :3, 3], axis=-1) + .1 / 2 ** .5 * np.linalg.norm(V[..., :3, :3] - W[..., :3, :3], axis=(-2, -1))) * 100
    vis = lambda M: np.linalg.norm(M[..., :3, :3], axis=-2).max(-1) > .3
    longe = lambda M: np.linalg.norm(M[..., :3, 3], axis=-1) > ESTACIONA      # a peça que a Riot guarda a dezenas de metros enquanto não usa: sair de lá não é andar tantos metros
    d = np.where((vis(V) | vis(W)) & np.isin(j, pele) & ~(longe(V) | longe(W)), d, 0)
    if d.max() < .1:
        return None
    (T, R, S), (T1, R1, S1) = ([v[:, k] for v in z] for z, k in ((x, i), (y, j)))
    mexe = (np.abs(T - T1).max((0, 2)) > 5e-4) | (np.abs((R * R1).sum(-1)).min(0) < np.cos(np.radians(.25))) | (np.abs(S - S1).max((0, 2)) > .01)
    q, k = np.unravel_index(d.argmax(), d.shape)
    return [B.nomes[z] for z in j[mexe]], float(d.max()), B.nomes[j[k]], int(q), int((d.max(1) > .1).sum())


def _pintura(X, velho, rel):
    """Que parte do corpo mudou de cor com esta textura, e em quanto da área dela."""
    a, b = (np.asarray(fm.ler_tex(f))[..., :3].astype(int) for f in (velho(rel), X.novo(rel)))
    pega = lambda t, uv: t[tuple((uv[:, ::-1] % 1 * t.shape[:2]).astype(int).T)]
    area = collections.defaultdict(lambda: np.zeros(2))
    for modelo, m in X.modelos().items():
        T = {k.lower(): v.lower() for k, v in m.get('texturas', {}).items()}
        d, E = fm.ler_skn(X.novo(X.rel(modelo, 'skn'))), Esqueleto(X.novo(X.rel(modelo, 'skl')))
        parte = {o: va.ESCRITO.get(k, k) for k, v in anatomia.volumes(E).items() if k in ('cabeca', 'tronco', 'braco', 'perna') for o in v}
        dono = E.infl[d['v']['b'][np.arange(len(d['v'])), d['v']['w'].argmax(1)]]
        for nome, _, _, i0, ni in d['subs']:
            if T.get(nome.lower(), T.get('*')) != rel or not ni:
                continue
            F = np.asarray(d['idx'][i0:i0 + ni], int).reshape(-1, 3)
            p, uv = d['v']['p'][F], d['v']['uv'][F]
            A = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1)
            muda = np.mean([np.abs(pega(a, q) - pega(b, q)).max(1) > 8 for q in (uv.mean(1), *(uv.mean(1) * .5 + uv[:, k] * .5 for k in range(3)))], 0)
            for k in np.unique(dono[F[:, 0]]):
                s = dono[F[:, 0]] == k
                area[parte.get(E.nomes[k], 'peças')] += A[s].sum(), (A * muda)[s].sum()
    por = {k: round(100 * y / max(x, 1e-9)) for k, (x, y) in area.items()}
    foi = [f'{k} {v} %' for k, v in sorted(por.items(), key=lambda x: -x[1]) if v]
    return (', '.join(foi) + ' da área' if foi else 'só onde nenhuma face da malha olha') + (f'; igual em {", ".join(k for k, v in por.items() if not v)}' if foi and not all(por.values()) else '')


def mudou(proj, antes):
    """O que a construção mudou de fato, contra `antes`, a cópia do pacote de quando ela começou: peças da malha, clipes que o jogo toca, ossos mexidos e quanto anda a pele a 10 cm deles. -> linhas,
    ou [] se nada mudou"""
    X, linhas = ProjetoExportado(proj.pasta, leitura=True), []
    velho = lambda rel: p if (p := antes / no_disco(rel)).is_file() else proj.orig(rel)
    igual = lambda rel: velho(rel).read_bytes() == X.novo(rel).read_bytes()
    for modelo in X.modelos():
        de = '' if modelo == 'principal' else f' ({modelo})'
        skl, skn = (X.rel(modelo, k) for k in ('skl', 'skn'))
        A, B = Esqueleto(velho(skl)), Esqueleto(X.novo(skl))
        n = fm.ler_skn(X.novo(skn))
        if not igual(skl):
            foi = [k for k in B.nomes if k not in A.nomes or np.abs(A.bind[A.id(k)] - B.bind[B.id(k)]).max() > 1e-4 or _pai(A, A.id(k)) != _pai(B, B.id(k))]
            linhas.append(f'  esqueleto{de}: ' + (_lista(foi) if foi else 'só a ordem dos ossos, ou osso que saiu'))
        if not igual(skn):
            linhas += [f'  malha{de}: {x}' for x in _malha(fm.ler_skn(velho(skn)), n, A, B)]
        if 'bin_anim' not in X.modelos()[modelo]:
            continue
        toca, pele = grafo.tocados(X, modelo), np.unique(B.infl[n['v']['b'][n['v']['w'] > .01]])
        L = {c: rel for c, rel in X.curtos(modelo).items() if rel.lower() in toca}
        por, quietos = collections.defaultdict(list), 0
        for c, rel in L.items():
            if not velho(rel).is_file():
                por['clipe novo'].append((0, c))
            elif igual(rel) and igual(skl) or (r := _clipe(velho(rel), X.novo(rel), A, B, pele)) is None:
                quietos += 1
            elif isinstance(r, str):
                por[r].append((0, c))
            else:
                ossos, cm, osso, q, quantos = r
                por['em ' + _lista(list(dict.fromkeys(o[2:] if o[:2] in ('L_', 'R_') else o for o in ossos)), 5) if ossos else 'pelo esqueleto'].append((cm, f'{c} {_cm(cm)} ({osso}, quadro {q}, {quantos} quadros)'))
        grupos = sorted(por.items(), key=lambda x: -max(x[1])[0])
        linhas += [f'  {len(C)} {"clipe" if len(C) == 1 else "clipes"}{de} {onde}: ' + _lista([x for _, x in sorted(C, reverse=True)], 4) for onde, C in grupos[:6]]
        if resto := [x for _, C in grupos[6:] for x in C]:
            linhas.append(f'  mais {len(resto)} clipes{de}, em outros ossos: {_lista([x for _, x in sorted(resto, reverse=True)], 4)}')
        if por:
            linhas.append(f'  iguais{de}: {quietos} clipes')
    da_pele = {v.lower() for m in X.modelos().values() for v in m.get('texturas', {}).values()}
    linhas += [f'  pintura {rel.rsplit("/", 1)[-1]}: {_pintura(X, velho, rel)}' for rel in sorted(da_pele) if X.novo(rel).is_file() and velho(rel).is_file() and not igual(rel)]
    L = [p for p in sorted(proj.pacote.rglob('*')) if p.is_file() and p.suffix not in ('.anm', '.skl', '.skn') and p.relative_to(proj.pacote).as_posix().lower() not in da_pele]
    L = [p.name for p in L if p.read_bytes() != (q.read_bytes() if (q := velho(p.relative_to(proj.pacote).as_posix())).is_file() else b'')]
    return linhas + ([f'  outros arquivos: {_lista(L)}'] if L else [])
