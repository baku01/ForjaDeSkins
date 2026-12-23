"""Para onde o corpo aponta quando o alvo ou o rumo muda: viradas em movimento e olhar (`./f base direcao`).

Fonte: os clipes que o motor escolhe por ÂNGULO (ParametricClipData + updater de virada, de rumo ou de alvo). Cada clipe é comparado com o de ângulo zero na mesma fração da duração
(ou com o repouso, se é aditivo); a diferença é a resposta do corpo àquele ângulo. Entre dois ângulos gravados, o motor mistura os vizinhos em linha reta.
Sinal: valor e resposta positivos = para a DIREITA do personagem. Em clipe de virada a resposta negativa é atraso: o motor já virou o modelo e a parte fica para trás.

  viradas / olhar    (grafo, clipe, ângulo, parte): quanto, quando, quanto passa do ponto, quando some
"""
import collections
import json
import re
import numpy as np
from .. import estudo as es, formatos as fm
from ..esqueleto import orto
from . import BASE, banco, extrair as ex, medir
from .trocas import Graf, _amostra, _pc

VIRA = ('TurnAngle', 'TotalTurnAngle', 'TurnAngleRemaining', 'IsTurning')
RUMO = ('FacingAndMovementAngle', 'MovementDirection')
OLHA = ('LookAtSpellTargetAngle', 'LookAtInterestAngle', 'LookAtGoldRedirectTargetAngle')
ANGULOS = (5, 15, 30, 45, 60, 90, 120, 135, 150, 180)
PARTES = ('cabeca', 'pescoco', 'ombro_l', 'ombro_r', 'peito', 'quadril', 'joelho_l', 'joelho_r', 'pe_l', 'pe_r', 'mao_l', 'mao_r')


def delta(atual, destino):
    """Δθ em graus, com sinal, entre dois vetores do chão (x, y): atan2(det, produto). + = anti-horário visto de cima = para a esquerda de quem anda."""
    a, b = np.asarray(atual, float), np.asarray(destino, float)
    return np.degrees(np.arctan2(a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0], (a * b).sum(-1)))


def vizinhos(valores, a):
    """O motor pega os dois clipes gravados em volta do ângulo e mistura em linha reta; fora da faixa, o extremo. -> (i, j, peso de j)"""
    v = sorted(valores)
    if a <= v[0]:
        return v[0], v[0], 0.
    if a >= v[-1]:
        return v[-1], v[-1], 0.
    i = int(np.searchsorted(v, a))
    return v[i - 1], v[i], (a - v[i - 1]) / (v[i] - v[i - 1])


def resposta(m, W, W0):
    """Giro de cada parte contra a referência -> {parte: (direita°, tomba para a direita°, frente°)} por quadro, em eixos do personagem"""
    E, C, r = m['E'], m['C'], {}
    partes = {k: C[k] for k in PARTES if k in C}
    partes.update({f'solta:{E.nomes[c[0]]}:{q}': i for c, _ in m['cad'][:6] for q, i in (('raiz', c[0]), ('ponta', c[-1]))})
    i = list(partes.values())
    D = orto(W[:, i, :3, :3]) @ np.swapaxes(orto(W0[:, i, :3, :3]), -1, -2)
    yaw = -np.degrees(np.unwrap(np.arctan2(D[..., 1, 0] - D[..., 0, 1], D[..., 0, 0] + D[..., 1, 1]), axis=0))
    lado, frente = -np.degrees(np.arctan2(D[..., 0, 2], D[..., 2, 2])), np.degrees(np.arctan2(-D[..., 1, 2], D[..., 2, 2]))
    return {k: (yaw[:, j], lado[:, j], frente[:, j]) for j, k in enumerate(partes)}


def _linha(y, fps, s):
    """Uma curva (graus, já no sinal do ângulo) -> pico, quando, começo, metade, volta e o que sobra"""
    ms = 1000 / fps
    q = int(np.abs(y).argmax())
    p = float(y[q])
    r = dict(pico=p, media=float(y.mean()), comeco=float(y[0]), fim=float(y[-1]), pico_ms=q * ms)
    if abs(p) > 3:
        a = np.abs(y) / abs(p)
        r.update(t10_ms=float(np.argmax(a >= .1) * ms), t50_ms=float(np.argmax(a >= .5) * ms), some_ms=float((np.flatnonzero(a[q:] < .1)[0] + q) * ms) if (a[q:] < .1).any() else None, passa=float(-min(0, (y[q:] * np.sign(p)).min())),
                 vel_p95=float(np.percentile(np.abs(np.gradient(y)) * fps, 95)) if len(y) > 3 else None,
                 acel_p95=float(np.percentile(np.abs(medir.derivadas(y[:, None], fps, False, 2)[2]), 95)) if len(y) > 5 else None)
    return r


def _clipe(m, w, G, nome, c, cache):
    """Um clipe paramétrico por ângulo -> linhas"""
    L = {}
    for v, filho in json.loads(c['pares'] or '[]'):
        f = G.folha(filho)
        if f is None:
            continue
        x = G.C[f]
        if x['anm'] not in cache:
            try:
                W, R, _, _, _, _, soma = ex.ler(w, x['anm'], m['E'])
                cache[x['anm']] = (W, 1 / x['tique'] if x['tique'] else 30., soma)
            except (KeyError, ValueError):
                cache[x['anm']] = None
        if cache[x['anm']]:
            L[float(v)] = (*cache[x['anm']], x['anm'])
    if len(L) < 2 or len({x[3] for x in L.values()}) < 2:
        return []
    soma = all(x[2] for x in L.values())
    v0, v1, p = vizinhos(L, 0.)
    r = []
    from ..estudo import categoria  # noqa: F401
    alt, q = m['alt'], m['C'].get('quadril')
    for v, (W, fps, _, anm) in L.items():
        if abs(v) < 5 or len(W) < 4:
            continue
        n = len(W)
        if soma:
            W0 = np.tile(m['E'].bind, (n, 1, 1, 1))
        else:
            t = np.linspace(0, 1, n)
            pega = lambda k: L[k][0][np.rint(t * (len(L[k][0]) - 1)).astype(int)]
            if anm == L[v0 if p < .5 else v1][3]:                                  # só a própria referência fica de fora: excluir os dois vizinhos do zero apagava o lado esquerdo inteiro
                continue
            W0 = pega(v0 if p < .5 else v1)                                       # referência: o clipe gravado mais perto do zero
        s = np.sign(v)
        for k, (y, l, f) in resposta(m, W, W0).items():
            x = _linha(y * s, fps, s)
            if abs(x['pico']) < 1 and np.abs(l).max() < 1 and np.abs(f).max() < 1:
                x.update(mexe=0)
            else:
                x.update(mexe=1)
            u = np.linspace(0, 1, 16)
            r.append(medir._curto(dict(grafo=G.g, ch=G.g.split('/')[0], clipe=nome, motor=c['motor'].replace('ParametricUpdater', ''), valor=v, parte=k, aditivo=int(soma), ref=float(0 if soma else (v0 if p < .5 else v1)), s=(n - 1) / fps, categoria=c['categoria'], **x,
                                       tomba=float((l * s)[np.abs(l).argmax()]), frente=float(f[np.abs(f).argmax()]), fracao=x['pico'] / abs(v), curva=json.dumps([round(float(z), 1) for z in np.interp(u, np.linspace(0, 1, n), y * s)]))))
        if q is not None and r:
            d = (W[:, q, :3, 3] - W0[:, q, :3, 3]) / alt * 100
            r[-1]['quadril_desce'] = medir._curto(dict(x=float(d[:, 2].min())))['x']
            if m['massa'] is not None and m['massa'].vale.any():                       # centro de massa: quanto vai para o lado da virada, para a frente e para baixo
                d = (m['massa'].centro(W) - m['massa'].centro(W0)) / alt * 100
                r[-1].update(medir._curto(dict(cm_lado=float(-(d[:, 0] * s)[np.abs(d[:, 0]).argmax()]), cm_frente=float(-d[np.abs(d[:, 1]).argmax(), 1]), cm_desce=float(d[:, 2].min()))))
    return r


def _grafo(g, wad, ch, skin, skl, skn=None):
    w = fm.Wad(str(es.campeoes()[wad]))
    try:
        m = ex.abrir_modelo(w, ch, skin, skl, skn)
    except (KeyError, ValueError, AssertionError):
        return 0
    G, cache = Graf(g), {}
    A = {'viradas': [], 'olhar': []}
    for n, c in G.C.items():
        k = (c['motor'] or '').replace('ParametricUpdater', '')
        if k in VIRA + RUMO + OLHA:
            A['olhar' if k in OLHA else 'viradas'] += _clipe(m, w, G, n, c, cache)
    c = banco.abrir()
    with c:
        for t, l in A.items():
            banco.gravar(c, t, l, ['grafo', 'clipe', 'valor', 'parte'])
    c.close()
    return sum(map(len, A.values()))


def rodar(processos=4):
    from ..projeto import paralelo
    nomes = ','.join(f"'{x}ParametricUpdater'" for x in VIRA + RUMO + OLHA)
    L = banco.consultar(f'''SELECT s.grafo g, k.wad, s.ch, MIN(s.skin) skin, s.skl, s.skn FROM skins s JOIN campeoes k ON k.ch=s.ch WHERE k.papel!='modo_jade' AND (s.chroma=0 OR s.skin=0) AND s.skl IS NOT NULL
                            AND s.grafo IN (SELECT DISTINCT grafo FROM clipes WHERE motor IN ({nomes})) GROUP BY s.grafo''')
    r = paralelo([(_grafo, x['g'], x['wad'], x['ch'], x['skin'], x['skl'], x['skn']) for x in L], processos)
    print(len(L), 'grafos,', sum(r), 'linhas')
    return modelar(), sequencia()


# ------------------------------------------------------------------------------------------------------------------ modelos R_j = f(Δθ)
def _por_campeao(tabela, motores, parte, so_grafos_base=False):
    """{campeão: [(|ângulo|, pico no sinal do ângulo)]} de quem reage naquela parte (algum pico > 5°)"""
    d = collections.defaultdict(list)
    for r in banco.consultar(f"SELECT ch, valor, pico, parte FROM {tabela} WHERE motor IN ({','.join('?' * len(motores))}) AND parte {'LIKE' if '%' in parte else '='} ?", *motores, parte):
        if abs(r['valor']) <= 185:
            d[r['ch']].append((abs(r['valor']), r['pico']))
    return {c: np.array(v) for c, v in d.items() if max(abs(y) for _, y in v) > 5}


MODELOS = dict(proporcional=(lambda a, k: k[0] * a, 1), satura=(lambda a, k: k[0] * np.tanh(a / np.maximum(k[1], 5)) * 1., 2), degrau=(lambda a, k: k[0] * np.ones_like(a), 1), quadratico=(lambda a, k: k[0] * a + k[1] * a * a / 180, 2))


def _ajusta(f, nk, a, y):
    if nk == 1:
        b = f(a, [1.])
        return [float(b @ y / max(b @ b, 1e-9))]
    if f is MODELOS['satura'][0]:
        melhor = None
        for s in (15, 25, 40, 60, 90, 130, 200):
            b = np.tanh(a / s)
            k = float(b @ y / max(b @ b, 1e-9))
            e = ((k * b - y) ** 2).sum()
            if melhor is None or e < melhor[0]:
                melhor = e, [k, s]
        return melhor[1]
    M = np.stack([a, a * a / 180], 1)
    return [float(x) for x in np.linalg.lstsq(M, y, rcond=None)[0]]


def modelar():
    """Que forma liga o ângulo à resposta? Cada campeão é escalado pela própria resposta média; a nota sai de campeões que não entraram no ajuste."""
    R = {}
    for nome, tab, mot in (('virada', 'viradas', ('TurnAngle', 'TotalTurnAngle')), ('olhar', 'olhar', OLHA)):
        for parte in ('cabeca', 'peito', 'quadril', 'solta:%:ponta', 'solta:%:raiz', 'pe_l'):
            D = {c: v for c, v in _por_campeao(tab, mot, parte).items() if len(set(v[:, 0])) >= 2}
            if len(D) < 5:
                continue
            nota = {}
            N = {c: np.c_[v[:, 0], v[:, 1] / np.abs(v[:, 1]).mean() * np.sign(np.sum(v[:, 1]) or 1)] for c, v in D.items()}
            for m, (f, nk) in MODELOS.items():
                sob = tot = 0.
                for fora in N:
                    T = np.concatenate([v for c, v in N.items() if c != fora])
                    k = _ajusta(f, nk, T[:, 0], T[:, 1])
                    e = f(N[fora][:, 0], k)
                    e = e * ((e @ N[fora][:, 1]) / max(e @ e, 1e-9))                # a escala é do campeão; só a FORMA é julgada
                    sob += ((e - N[fora][:, 1]) ** 2).sum() / len(e)
                    tot += (N[fora][:, 1] ** 2).sum() / len(e)
                T = np.concatenate(list(N.values()))
                nota[m] = dict(explica=round(1 - sob / tot, 3), k=[round(float(x), 4) for x in _ajusta(f, nk, T[:, 0], T[:, 1])])
            am = [np.median(np.abs(v[np.abs(v[:, 0] - 90) <= 25][:, 1])) for v in D.values() if (np.abs(v[:, 0] - 90) <= 25).any()]
            R[f'{nome}: {parte.replace("%:", "")}'] = dict(campeoes=len(D), modelos=nota, melhor=max(nota, key=lambda m: nota[m]['explica']), graus_em_90=_pc(am), a_favor=round(float(np.mean([v[:, 1].sum() > 0 for v in D.values()])), 2))
    A = {}
    for a in ANGULOS:
        A[a] = {}
        for tab, mot in (('viradas', ('TurnAngle', 'TotalTurnAngle')), ('olhar', OLHA)):
            por = collections.defaultdict(lambda: collections.defaultdict(dict))
            for r in banco.consultar(f"SELECT ch, grafo, clipe, valor, parte, pico, tomba, some_ms, pico_ms FROM {tab} WHERE motor IN ({','.join('?' * len(mot))}) AND parte NOT LIKE 'solta%'", *mot):
                por[r['parte']][r['ch'], r['grafo'], r['clipe']][r['valor']] = r
            for parte in ('cabeca', 'pescoco', 'peito', 'quadril', 'ombro_l', 'pe_l', 'mao_r'):
                for lado in (-1, 1):
                    v = collections.defaultdict(list)
                    for (ch, *_), V in por[parte].items():
                        if max(abs(x['pico']) for x in V.values()) < 5:
                            continue
                        W = {0.: dict(pico=0., tomba=0.), **V}
                        i, j, p = vizinhos(W, lado * a)
                        if lado * a < min(W) - 5 or lado * a > max(W) + 5:
                            continue
                        v[ch].append([W[i][k] * (1 - p) + W[j][k] * p for k in ('pico', 'tomba')])
                    z = [np.median(x, 0) for x in v.values()]
                    if len(z) >= 4:
                        A[a][f"{tab}: {parte} {'esquerda' if lado < 0 else 'direita'}"] = dict(campeoes=len(z), gira=_pc([x[0] for x in z], (25, 50, 75)), tomba=_pc([x[1] for x in z], (25, 50, 75)))
    r = dict(angulos=A, modelos=R, nota='gira: + = para o lado do ângulo, - = fica para trás. Entre ângulos gravados: mistura linear dos vizinhos, como o motor.')
    (BASE / 'dados/virada_modelo.json').write_text(json.dumps(r, ensure_ascii=False, indent=1))
    return r


OLHO = re.compile(r'(^|_)(l|r|left|right)?_?eye(ball)?s?(_|\d|$)|eyeball|pupil', re.I)
ETAPAS = ('olhos', 'cabeca', 'pescoco', 'ombros', 'peito', 'quadril', 'pes')


def _sinal(a, b):
    """P de um lado ganhar por acaso (teste do sinal, duas caudas)"""
    from math import comb
    n, k = a + b, max(a, b)
    return min(1., 2 * sum(comb(n, i) for i in range(k, n + 1)) / 2 ** n) if n else 1.


def _ordem(m, W, fps, W0=None, minimo=15.):
    """Quem vira primeiro: ms em que cada etapa chega a 10% e 50% do próprio giro. Só partes que viram mais que `minimo`."""
    W0 = np.repeat(W[:1], len(W), 0) if W0 is None else W0
    Y = resposta(m, W, W0)
    olhos = [i for i, n in enumerate(m['E'].nomes) if OLHO.search(n) and not re.search('brow|lid|lash|socket', n, re.I)][:4]
    if olhos:                                                                      # rumo do olho no mundo: cabeça + o que o olho gira por conta própria
        D = orto(W[:, olhos, :3, :3]) @ np.swapaxes(orto(W0[:, olhos, :3, :3]), -1, -2)
        Y['olhos'] = (-np.degrees(np.unwrap(np.arctan2(D[..., 1, 0] - D[..., 0, 1], D[..., 0, 0] + D[..., 1, 1]), axis=0)).mean(1), 0, 0)
    r = {}
    for e, ks in dict(olhos=('olhos',), cabeca=('cabeca',), pescoco=('pescoco',), ombros=('ombro_l', 'ombro_r'), peito=('peito',), quadril=('quadril',), pes=('pe_l', 'pe_r')).items():
        y = [Y[k][0] for k in ks if k in Y]
        if not y:
            continue
        y = np.mean(y, 0)
        y = y - y[0]
        t = abs(y[-1])
        if t < minimo or t < .5 * np.abs(y).max():                                 # foi e voltou: não é mudança de rumo
            continue
        p = y * np.sign(y[-1]) / t
        ate = lambda v: (lambda i: 0. if i == 0 else i - 1 + (v - p[i - 1]) / max(p[i] - p[i - 1], 1e-6))(int(np.argmax(p >= v))) * 1000 / fps
        r[e] = (ate(.1), ate(.5), float(y[-1]), float(p.max() - 1))
    return r


def _vira_o_corpo(ch, wad, skin, skl, itens):
    w = fm.Wad(str(es.campeoes()[wad]))
    try:
        m = ex.abrir_modelo(w, ch, skin, skl, None)
    except (KeyError, ValueError, AssertionError):
        return []
    r = []
    for k, anm, cat, fps in itens:
        try:
            W, _, _, _, _, _, soma = ex.ler(w, anm, m['E'])
        except (KeyError, ValueError):
            continue
        if soma or not 6 <= len(W) <= 400:
            continue
        o = _ordem(m, W, fps)
        if len(o) >= 3 and len({np.sign(x[2]) for x in o.values()}) == 1:
            r.append(dict(ch=ch, conteudo=k, categoria=cat, ordem=o))
    return r


def sequencia():
    """A sequência de dez etapas (olhos, cabeça, pescoço, ombros, tronco, bacia, pés...) existe? Todo clipe em que o corpo termina virado 15° ou mais no próprio lugar."""
    from ..projeto import paralelo
    q = banco.consultar('''SELECT x.conteudo, x.anm, x.categoria, x.fps, x.ch, x.skin, x.skl, k.wad FROM medidas x JOIN campeoes k ON k.ch=x.ch WHERE k.papel='campeao' AND x.ciclo=0 AND x.aditivo=0 AND x.quadril_gira>15 AND x.n<=400
                           AND x.categoria IN ('entra_na_corrida','sai_da_corrida','gira_no_lugar','virada','sai_do_ataque','sai_da_magia','magia','ataque','parado_variante')''')
    por = collections.defaultdict(list)
    for r in q:
        por[r['ch'], r['wad'], r['skin'], r['skl']].append((r['conteudo'], r['anm'], r['categoria'], r['fps']))
    L = [y for x in paralelo([(_vira_o_corpo, *k, v) for k, v in por.items()], 4) for y in x]
    pares = [(a, b) for i, a in enumerate(ETAPAS) for b in ETAPAS[i + 1:]]
    grupos = dict(todos=None, locomocao=('entra_na_corrida', 'sai_da_corrida', 'gira_no_lugar', 'virada', 'sai_do_ataque', 'sai_da_magia'), golpes=('ataque', 'magia'))
    R = {}
    for g, cats in grupos.items():
        d = {}
        for a, b in pares:
            v = collections.defaultdict(list)
            for x in L:
                if (cats is None or x['categoria'] in cats) and a in x['ordem'] and b in x['ordem']:
                    v[x['ch']].append([x['ordem'][b][i] - x['ordem'][a][i] for i in (0, 1)])
            z = np.array([np.median(x, 0) for x in v.values()]) if v else np.zeros((0, 2))
            if len(z) >= 8:
                sim, nao = int((z[:, 1] > 5).sum()), int((z[:, 1] < -5).sum())
                d[f'{a} antes de {b}'] = dict(campeoes=len(z), clipes=sum(map(len, v.values())), adiantado_ms=_pc(z[:, 1]), adiantado_no_comeco_ms=_pc(z[:, 0]), sim=sim, nao=nao, junto=len(z) - sim - nao, p=round(_sinal(sim, nao), 5))
        R[g] = d
    r = dict(clipes=len(L), campeoes=sorted({x['ch'] for x in L}), pares=R, nota='adiantado: quanto a primeira parte chega à metade do próprio giro antes da segunda. Um valor por campeão (mediana dos clipes). Olhos: rumo do osso do olho no mundo, só em esqueleto que tem um.',
             passa_do_ponto={e: _pc([100 * x['ordem'][e][3] for x in L if e in x['ordem']]) for e in ETAPAS})
    (BASE / 'dados/sequencia.json').write_text(json.dumps(r, ensure_ascii=False, indent=1))
    return r
