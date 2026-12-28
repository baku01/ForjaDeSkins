"""O que se VÊ do movimento, na câmera do jogo e no tamanho do jogo, em vez do que os ossos fazem.

A régua de ossos (`estudo`) dava 90 % de aprovação a uma versão que a pessoa rejeitou: todo osso pesa igual, esteja ele escondido atrás de um tentáculo ou não. Aqui a malha é
desenhada em baixa resolução (o personagem tem o tamanho que ocupa numa tela 1080p) e cada medida é do pixel: quem ocupa a silhueta, quem se mexe nela, o que tapa o quê,
quanto a silhueta muda e se braço e perna se separam do tronco. Câmera do LoL: 56 graus para baixo, a pessoa vista de oito rumos.
"""
import collections
import json
import re
import tempfile
from pathlib import Path
import numpy as np
from . import folhas, formatos as fm
from .esqueleto import Esqueleto, deformar, para_interno, rot, suavizar
from .projeto import CACHE

ALTURA_PX = 64              # o corpo em pé. Zed em 1080p, zoom de jogo: cerca de 75 px na vertical da tela
INCLINA = 56.               # graus da câmera do LoL para baixo
RUMOS = tuple(range(0, 360, 45))
PASTA = CACHE / 'percepcao'
REGUA = Path(__file__).with_name('regua_tela.json')
APENDICE, ARMA, CORPO = 1, 2, 0
MEMBROS = ('tronco', 'cabeca', 'bracoE', 'bracoD', 'pernaE', 'pernaD')


class Alvo:
    """Pontos espalhados na malha por área, com a parte de cada um."""

    def __init__(self, E, pos, ossos, w, F, apendices, n=5000, W=None):
        """W: quadros do clipe. A garra cresce o dobro no golpe: espalhados pela área do repouso, os pontos dela ficavam ralos e ela sumia da medida."""
        from .regua import partes
        self.E = E
        area = lambda q: np.linalg.norm(np.cross(q[F[:, 1]] - q[F[:, 0]], q[F[:, 2]] - q[F[:, 0]]), axis=-1)
        A = area(pos)
        if W is not None:
            k = np.unique(np.linspace(0, len(W) - 1, 8).astype(int))
            A = np.max([area(q) for q in deformar(pos, ossos, w, W[k] @ E.inv)], 0)
        g = np.random.default_rng(3)
        f = F[np.searchsorted(np.cumsum(A) / A.sum(), (np.arange(n) + .5) / n).clip(0, len(F) - 1)]
        u = np.sort(g.random((n, 2)), axis=1)
        b = np.stack([u[:, 0], u[:, 1] - u[:, 0], 1 - u[:, 1]], -1)
        self.V, k = np.unique(f, return_inverse=True)
        self.k, self.b, self.f = k.reshape(f.shape), b, f
        self.pos, self.ossos, self.w = pos[self.V], ossos[self.V], w[self.V]
        dom = ossos[np.arange(len(ossos)), w.argmax(1)][f[np.arange(n), b.argmax(1)]]
        p = partes(E)
        ap = {i for c in apendices for i in c}
        de = {}
        rot_ = dict(cabeca='cabeca', cotE='bracoE', maoE='bracoE', cotD='bracoD', maoD='bracoD', joeE='pernaE', peE='pernaE', joeD='pernaD', peD='pernaD', ombE='bracoE', ombD='bracoD', coxE='pernaE', coxD='pernaD')
        dono = {i: rot_.get(k, 'tronco') for k, i in p.items()}
        for c in ('E', 'D'):                                                      # braço inteiro, desde o osso acima do cotovelo
            for a, m in (('cot' + c, 'braco' + c), ('joe' + c, 'perna' + c)):
                if a in p and E.pai[p[a]] >= 0 and E.pai[p[a]] not in dono:
                    dono[int(E.pai[p[a]])] = m
        for i in E.ordem:
            q = int(E.pai[i])
            if i in ap or (q >= 0 and de.get(q, (0,))[0] == APENDICE and i not in p.values()):
                de[i] = (APENDICE, 0)
            elif i in dono:
                de[i] = (CORPO, MEMBROS.index(dono[i]))
            elif re.search(r'(?i)weapon|sword|blade|axe|gun|staff|shield|bow|spear|hammer', E.nomes[i]):
                de[i] = (ARMA, 0)
            else:
                de[i] = de.get(q, (CORPO, 0))
        self.tipo, self.membro = np.array([de[i][0] for i in dom]), np.array([de[i][1] for i in dom])
        x = E.bind[list(p.values()), 2, 3]
        self.alt = max(float(np.ptp(x)), .3) * 1.12

    def pontos(self, W):
        P = deformar(self.pos, self.ossos, self.w, W @ self.E.inv)
        return np.einsum('nkci,kc->nki', P[:, self.k], self.b)


def tela(P, alt, rumo):
    """-> (x, y para baixo em px, fundura) no referencial do chão da pessoa"""
    Q = P @ rot((0, 0, 1), rumo).T
    a = np.radians(INCLINA)
    s = ALTURA_PX / alt
    return Q[..., 0] * s, -(Q[..., 2] * np.cos(a) + Q[..., 1] * np.sin(a)) * s, -Q[..., 1] * np.cos(a) + Q[..., 2] * np.sin(a)


def _desenha(x, y, z, L):
    """Índice do ponto da frente em cada pixel (-1 = fundo). Um ponto cobre 2x2."""
    r = np.full(L * L, -1)
    o = np.argsort(z)
    i, j = (x[o] + L / 2).astype(int), (y[o] + L * .62).astype(int)
    for di, dj in ((0, 0), (1, 0), (0, 1), (1, 1)):
        a, b = i + di, j + dj
        ok = (a >= 0) & (a < L) & (b >= 0) & (b < L)
        q = b[ok] * L + a[ok]
        k = np.full(L * L, -1)
        k[q] = np.flatnonzero(ok)                                                   # o último (mais perto) ganha
        r = np.maximum(r, k)
    return np.where(r >= 0, o[r], -1)


def _casco(m):
    """Área ÷ área do casco convexo: 1 = bloco fechado, baixo = braço e perna separados do corpo."""
    ls = np.flatnonzero(m.any(1))
    if len(ls) < 4:
        return 1.
    e, d = m[ls].argmax(1), m.shape[1] - m[ls][:, ::-1].argmax(1)
    p = [*zip(e.tolist(), ls.tolist()), *zip(d.tolist(), ls.tolist()), (int(e[-1]), int(ls[-1]) + 1), (int(d[-1]), int(ls[-1]) + 1)]
    p.sort()

    def meia(q):
        r = []
        for z in q:
            while len(r) > 1 and (r[-1][0] - r[-2][0]) * (z[1] - r[-2][1]) - (r[-1][1] - r[-2][1]) * (z[0] - r[-2][0]) <= 0:
                r.pop()
            r.append(z)
        return r
    c = np.array(meia(p)[:-1] + meia(p[::-1])[:-1], float)
    return m.sum() / max(abs((c[:, 0] * np.roll(c[:, 1], -1) - c[:, 1] * np.roll(c[:, 0], -1)).sum()) / 2, 1)


def medir(alvo, W, fps, rumos=RUMOS, max_q=40):
    """W (n,J,4,4) -> medidas do que aparece. Velocidades em alturas do corpo por segundo; áreas em fração."""
    n = len(W)
    if n < 6:
        return None
    k = np.unique(np.linspace(0, n - 1, min(n, max_q)).round().astype(int))
    P = alvo.pontos(W)
    V = np.gradient(P, axis=0) * fps
    base = P[:, alvo.tipo == CORPO].mean(1)
    P = P - base[:1] * [1, 1, 0]
    L = ALTURA_PX * 5
    r = collections.defaultdict(list)
    passo = max(1, int(round(.1 * fps)))
    corpo, tudo = alvo.tipo == CORPO, np.ones(len(alvo.tipo), bool)
    for g in rumos:
        x, y, z = tela(P, alvo.alt, g)
        vx, vy, _ = tela(V, alvo.alt, g)
        v = np.hypot(vx, vy) / ALTURA_PX
        S, C, e = [], [], []
        for f in k:
            a = _desenha(x[f], y[f], z[f], L)
            q = a[a >= 0]
            t = alvo.tipo[q]
            c = _desenha(x[f][corpo], y[f][corpo], z[f][corpo], L)
            S.append(a >= 0)
            C.append(c >= 0)
            nc = (c >= 0).sum()
            r['ap_area'].append((t == APENDICE).mean())
            r['corpo_tapado'].append(1 - (t == CORPO).sum() / max(nc, 1))
            vq = v[f][q]
            ec, ea = vq[t == CORPO].sum(), vq[t == APENDICE].sum()
            e.append((ec, ea))
            r['vel_corpo'].append(vq[t == CORPO].mean() if (t == CORPO).any() else 0)
            r['vel_ap'].append(vq[t == APENDICE].mean() if (t == APENDICE).any() else np.nan)
            qc = np.flatnonzero(corpo)[c[c >= 0]]
            for i, m in enumerate(MEMBROS):
                s = alvo.membro[qc] == i
                if s.any():
                    r['vel_' + m].append(v[f][qc][s].mean())
            r['solidez'].append(_casco((c >= 0).reshape(L, L)))
        e = np.array(e)
        r['parte_do_corpo'].append(e[:, 0].sum() / max(e.sum(), 1e-9))
        r['pulso'].append(e[:, 0].std() / max(e[:, 0].mean(), 1e-9))
        for nome, X in (('sil', S), ('corpo', C)):
            X = np.array(X)
            i = np.arange(len(k))
            j = np.searchsorted(k, k + passo)
            i, j = i[j < len(k)], j[j < len(k)]
            iou = lambda a, b: 1 - (X[a] & X[b]).sum(-1) / np.maximum((X[a] | X[b]).sum(-1), 1)
            if len(i):
                r[f'muda_{nome}'].append(iou(i, j).mean())
            m = np.linspace(0, len(k) - 1, min(10, len(k))).astype(int)
            a, b = np.triu_indices(len(m), 1)
            r[f'varia_{nome}'].append(np.percentile(iou(m[a], m[b]), 90))
    for i, m in enumerate(MEMBROS):                                                # o quanto o membro passeia em volta do tronco, na tela
        s = corpo & (alvo.membro == i)
        if i and s.sum() > 5:
            d = P[:, s].mean(1) - P[:, corpo & (alvo.membro == 0)].mean(1)
            r['passeia_' + m].append(np.mean([np.hypot(*(np.ptp(c) for c in tela(d, alvo.alt, g)[:2])) / ALTURA_PX for g in rumos]))
    d = {q: round(float(np.nanmean(x)), 4) for q, x in r.items() if not np.all(np.isnan(x))}
    d['solidez_varia'] = round(float(np.std(r['solidez'])), 4)
    for a in ('vel_', 'passeia_'):
        for m in ('braco', 'perna'):
            q = [d[a + m + l] for l in 'ED' if a + m + l in d]
            if q:
                d[a + m] = round(float(np.mean(q)), 4)
    return d


REGIOES = (*MEMBROS, 'apendice', 'arma')
MINIMO_PX = 12              # região menor que isto na tela não tem forma que se meça: sem número, nunca zero
VISAO = dict(area=('área à vista', 'pixels, com o corpo em pé em 64'), oculto=('escondido', 'fração da região'), mov_oculto=('movimento escondido', 'fração do movimento da região'),
             livre=('contorno contra o fundo', 'fração do contorno à vista'), pedacos=('pedaços à vista', 'contagem'), grossura=('maior grossura à vista', 'alturas do corpo'),
             vel=('rapidez do que se vê', 'alturas do corpo por segundo'), muda=('forma à vista que muda em 0,1 s', 'fração, 1 - interseção/união'), varre=('área varrida no clipe', 'vezes a área média da região'))
VISAO_LIMITES = ('Pontos da malha em baixa resolução, sem textura, luz, efeito, transparência nem cenário. Uma região tapada só por outra parte do próprio personagem conta como escondida. '
                 'Sem faixa da Riot no catálogo para estas medidas: contra a Riot o resultado é inconclusivo, e nenhuma delas aprova nem reprova.')


def visao(alvo, W, fps, rumos=RUMOS, max_q=16):
    """O que se vê de cada região (braço, perna, cabeça, tronco, apêndice, arma) em cada rumo, com OpenCV sobre as máscaras de `_desenha`. Complementa `medir`, que não olha o que o apêndice tapa em
    cada membro. -> dict(rumos={rumo: {regiao: medidas}}, regioes={regiao: médias, pior rumo}, unidades, limites, avisos, lacuna) ou None em clipe curto. None numa medida: não há o que medir.
    Sem OpenCV que sirva, `lacuna` diz o motivo e não há região nem rumo: nenhum número."""
    from . import visao as olho
    n = len(W)
    if n < 6:
        return None
    comum = dict(unidades={m: u for m, (_, u) in VISAO.items()}, limites=VISAO_LIMITES)
    if motivo := olho.falta():
        return dict(rumos={}, regioes={}, **comum, avisos=[f'visão por região sem medida: {motivo}'], quadros=[], opencv=None, lacuna=motivo)
    cv2 = olho.cv2
    k = np.unique(np.linspace(0, n - 1, min(n, max_q)).round().astype(int))
    P = alvo.pontos(W)
    V = np.gradient(P, axis=0) * fps
    P = P - P[:, alvo.tipo == CORPO].mean(1)[:1] * [1, 1, 0]
    L, passo, nucleo = ALTURA_PX * 5, max(1, int(round(.1 * fps))), np.ones((3, 3), np.uint8)
    reg = np.where(alvo.tipo == APENDICE, len(MEMBROS), np.where(alvo.tipo == ARMA, len(MEMBROS) + 1, alvo.membro))
    tem = [i for i in range(len(REGIOES)) if (reg == i).any()]
    fecha = lambda m: cv2.morphologyEx(m.reshape(L, L).astype(np.uint8), cv2.MORPH_CLOSE, nucleo)              # o vão entre dois pontos vizinhos não é buraco da peça
    por_rumo, fora = {}, 0.
    linhas = cv2.getNumThreads()
    cv2.setNumThreads(1)                                                             # imagens de 320 px: mais linhas só disputam a máquina
    try:
        for g in rumos:
            x, y, z = tela(P, alvo.alt, g)
            vx, vy, _ = tela(V, alvo.alt, g)
            v = np.hypot(vx, vy) / ALTURA_PX
            fora = max(fora, float(((np.abs(x[k]) >= L / 2) | (y[k] < -L * .62) | (y[k] >= L * .38)).mean()))
            r = {i: collections.defaultdict(list) for i in tem}
            uniao = {i: np.zeros((L, L), np.uint8) for i in tem}
            for f in k:
                a = _desenha(x[f], y[f], z[f], L)
                quem = np.where(a >= 0, reg[a], -1)
                fundo = fecha(a >= 0) == 0
                h = f + passo
                depois = _desenha(x[h], y[h], z[h], L) if h < n else None
                quem_depois = None if depois is None else np.where(depois >= 0, reg[depois], -1)
                for i in tem:
                    d, so = r[i], np.flatnonzero(reg == i)
                    c = _desenha(x[f][so], y[f][so], z[f][so], L)                       # a região sozinha: o que se veria se nada a tapasse
                    inteira = int((c >= 0).sum())
                    if inteira < MINIMO_PX:
                        continue
                    ve = quem == i
                    area = int(ve.sum())
                    d['inteira'].append(inteira)
                    d['area'].append(area)
                    d['oculto'].append(max(0., 1 - area / inteira))
                    e = v[f][so[c[c >= 0]]].sum()
                    d['energia'].append(e)
                    d['energia_vista'].append(min(e, v[f][a[ve]].sum()))
                    cv2.bitwise_or(uniao[i], fecha(c >= 0), uniao[i])
                    m = fecha(ve)
                    if quem_depois is not None:
                        m2 = fecha(quem_depois == i)
                        u = cv2.countNonZero(m | m2)
                        if u >= MINIMO_PX:
                            d['muda'].append(1 - cv2.countNonZero(m & m2) / u)
                    if area < MINIMO_PX:
                        continue
                    d['vel'].append(v[f][a[ve]].mean())
                    anel = (cv2.dilate(m, nucleo) > 0) & (m == 0)
                    d['livre'].append((anel & fundo).sum() / max(anel.sum(), 1))
                    _, _, dados, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
                    d['pedacos'].append(int((dados[1:, cv2.CC_STAT_AREA] >= MINIMO_PX).sum()))
                    d['grossura'].append(2 * float(cv2.distanceTransform(m, cv2.DIST_L2, 5).max()) / ALTURA_PX)
            por_rumo[int(g)] = {}
            for i, d in r.items():
                q = {m: round(float(np.mean(d[m])), 4) if d[m] else None for m in VISAO}
                e = sum(d['energia'])
                q['mov_oculto'] = round(float(1 - sum(d['energia_vista']) / e), 4) if d['energia'] and e / sum(d['inteira']) > .02 else None    # parada: não há movimento para esconder
                q['varre'] = round(cv2.countNonZero(uniao[i]) / float(np.mean(d['inteira'])), 4) if d['inteira'] else None
                por_rumo[int(g)][REGIOES[i]] = q
    finally:
        cv2.setNumThreads(linhas)
    regioes = {}
    for i in tem:
        nome = REGIOES[i]
        q = {m: round(float(np.mean(x)), 4) if (x := [d[nome][m] for d in por_rumo.values() if d[nome][m] is not None]) else None for m in VISAO}
        pior = max((g for g in por_rumo if por_rumo[g][nome]['oculto'] is not None), key=lambda g: por_rumo[g][nome]['oculto'], default=None)
        q.update(pior_rumo=pior, oculto_pior=None if pior is None else por_rumo[pior][nome]['oculto'])
        regioes[nome] = q
    avisos = [f'{fora:.0%} dos pontos saem do quadro no pior rumo: as medidas valem só para o que ficou dentro'] if fora > .01 else []
    return dict(rumos=por_rumo, regioes=regioes, **comum, avisos=avisos, quadros=[int(f) for f in k], opencv=cv2.__version__, lacuna=None)


def _imprime_visao(rotulo, r):
    """A parte de `visao` em `./f tela NOME CLIPE --medir`: uma linha por região."""
    if r is None:
        print(f'  visão por região, {rotulo}: clipe com menos de 6 quadros, sem medida')
        return
    if r['lacuna']:
        print(f'  visão por região, {rotulo}: LACUNA, sem medida. {r["lacuna"]}. As medidas acima não dependem dele; para ter estas, rode ./preparar.sh')
        return
    n = lambda x, c=100, casas=0: f'{"-" if x is None else format(x * c, f".{casas}f"):>9}'
    print(f'  visão por região, {rotulo} (OpenCV {r["opencv"]}; {len(r["rumos"])} rumos, {len(r["quadros"])} quadros)')
    print(f'    {"":10}' + ''.join(f'{c:>9}' for c in ('área px', 'oculto %', 'pior %', 'no rumo', 'mov.oc %', 'livre %', 'pedaços', 'gross. %', 'alt/s', 'muda %', 'varre x')))
    for nome, q in r['regioes'].items():
        print(f'    {nome:10}' + n(q['area'], 1) + n(q['oculto']) + n(q['oculto_pior']) + n(q['pior_rumo'], 1) + n(q['mov_oculto']) + n(q['livre']) + n(q['pedacos'], 1, 1) + n(q['grossura'])
              + n(q['vel'], 1, 2) + n(q['muda']) + n(q['varre'], 1, 1))
    for x in r['avisos']:
        print('    aviso: ' + x)


def _chao(Lx, Ly, s, rumo, anda):
    """Placas de 1 m no chão, que correm com o personagem: pé que patina aparece."""
    X, Y = np.meshgrid((np.arange(2 * Lx) + .5 - Lx) / s, -(np.arange(2 * Ly) + .5 - Ly * 1.2) / (s * np.sin(np.radians(INCLINA))))
    q = np.stack([X, Y], -1) @ rot((0, 0, 1), rumo)[:2, :2]
    q[..., 1] -= anda
    borda = (np.abs(q - np.round(q)).min(-1) < .025)
    quadro = (np.floor(q).sum(-1) % 2)
    return (np.array([92., 101, 92]) + 7 * quadro[..., None] - 13 * borda[..., None]).reshape(-1, 3)


def _menor(im, lado=512):
    """Textura reduzida por média: do tamanho em que aparece no jogo. Lida inteira, cada pixel sorteava um grão e a prévia saía granulada."""
    while max(im.shape[:2]) > lado:
        im = im[:im.shape[0] // 2 * 2, :im.shape[1] // 2 * 2].astype(float)
        im = (im[::2, ::2] + im[1::2, ::2] + im[::2, 1::2] + im[1::2, 1::2]) / 4
    return im.astype(float)


def _raster(x, y, z, F, extra, L):
    """-> (atributos (L,L,k), triângulo de cada pixel ou -1). Do fundo para a frente: o último a cobrir ganha."""
    from . import forja_nucleo as nu
    ca = lambda a, t='<f4': np.ascontiguousarray(a, t).tobytes()
    A, dono = nu.rasterizar(ca(np.c_[x / L, y / L]), ca(F, '<i4'), ca(extra), extra.shape[1], L, 0.)
    return np.frombuffer(A, '<f4').reshape(L, L, extra.shape[1]), np.frombuffer(dono, '<i4').reshape(L, L)


def pintar(V, F, M, uv, tex, rumo, px=75, alt=1.85, anda=None, visivel=None, largura=3.6, fundo=None):
    """O personagem no ângulo e no tamanho do jogo, sem Blender: uma imagem por quadro de V (q,v,3). M: submesh de cada triângulo; visivel (q, submeshes); anda: metros já
    andados em cada quadro (o chão corre). Superfície cheia, no dobro do tamanho e reduzida; luz de cima, contraluz fria e sombra redonda no chão. Não são os materiais do jogo."""
    tex = [_menor(np.asarray(t)) for t in tex]
    larg, alto = int(px * largura) // 2 * 2, int(px * largura * .92) // 2 * 2
    L, s = 2 * larg, 2 * px / alt
    G, sol = rot((0, 0, 1), rumo), np.array([-.32, -.38, .87])
    r = []
    for q, v in enumerate(V):
        f = F if visivel is None else F[visivel[q][M]]
        m = M if visivel is None else M[visivel[q][M]]
        if not len(f):                                                                  # tudo escondido: só o chão
            r.append(_chao(larg, alto, s, rumo, 0).reshape(alto, 2, larg, 2, 3).mean((1, 3)).astype(np.uint8))
            continue
        x, y, z = tela(v, alt, rumo)
        x, y = x * 2 * px / ALTURA_PX + L / 2, y * 2 * px / ALTURA_PX + 2 * alto * .60
        n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
        N = np.stack([np.bincount(f.ravel(), np.repeat(n[:, k], 3), len(v)) for k in range(3)], -1)
        N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
        N = N @ G.T
        olho = np.array([0, -np.cos(np.radians(INCLINA)), np.sin(np.radians(INCLINA))])
        N *= np.where((N @ olho)[:, None] < 0, -1, 1)
        luz = .60 + .50 * np.clip(N @ sol, 0, 1) + .10 * N[:, 2]
        borda = np.clip(1 - np.abs(N @ olho), 0, 1) ** 3
        o = np.argsort(z[f].mean(1))
        f, m = f[o], m[o]
        A, dono = _raster(x, y, z, f, np.c_[uv, luz, borda], L)
        A, dono = A[:2 * alto], dono[:2 * alto]
        if fundo is None:
            im = _chao(larg, alto, s, rumo, 0 if anda is None else anda[q]).reshape(2 * alto, L, 3).copy()
        else:
            im = np.broadcast_to(np.asarray(fundo,float), (2 * alto,L,3)).copy()
        w = v[np.unique(f)]
        pe = w[w[:, 2] < .35]                                                            # sombra embaixo de quem pisa
        c = (pe if len(pe) else w)[:, :2].mean(0)
        cx, cy, _ = tela(np.r_[c, 0.], alt, rumo)
        Y, X = np.mgrid[0:2 * alto, 0:L]
        d = ((X - cx * 2 * px / ALTURA_PX - L / 2) / (.55 * s)) ** 2 + ((Y - cy * 2 * px / ALTURA_PX - 2 * alto * .60) / (.55 * s * np.sin(np.radians(INCLINA)))) ** 2
        im *= (1 - .42 * np.exp(-1.6 * d))[..., None]
        for k in np.unique(m):
            b, a = np.nonzero((dono >= 0) & (m[dono] == k))
            t, w = tex[k], A[b, a]
            h, l = t.shape[:2]
            im[b, a] = t[(w[:, 1] * h).astype(int) % h, (w[:, 0] * l).astype(int) % l, :3] * w[:, 2:3] + w[:, 3:4] * [26, 40, 66]
        r.append(im.reshape(alto, 2, larg, 2, 3).mean((1, 3)).clip(0, 255).astype(np.uint8))
    return r


ANDA = {'run': 345., 'run_fast': 450., 'run_homeguard': 580., 'haste': 520.}          # unidades do jogo por segundo em que cada corrida costuma tocar


def _modelo(proj, versao):
    """'riot', 'nova', a pasta de um pacote construído ou um .fantome -> Modelo"""
    import copy
    from .imagens import Modelo
    if versao in ('riot', 'nova'):
        return Modelo(proj, original=versao == 'riot')
    q = copy.copy(proj)
    from .projeto import abrir_fantome
    q.pacote = abrir_fantome(proj, versao) if str(versao).endswith('.fantome') and Path(versao).is_file() else Path(versao)
    if not q.pacote.is_dir():
        raise SystemExit(f'pacote não encontrado: {versao}')
    q.trabalho = q.pacote.parent / (q.pacote.name + '_previa')
    q.trabalho.mkdir(exist_ok=True)
    return Modelo(q)


def _ritmo(m, clipe):
    """Quadros por segundo com que o jogo toca este clipe, nesta versão"""
    from . import grafo
    return 30. if clipe == 'bind' else grafo.ritmo(m.proj, m.arquivo(clipe), m.modelo, m.original)


def _versao(proj, rotulo, versao, pedidos, emenda, rumos, px, largura=3.6, video=False):
    """{rumo: [imagens]} de uma versão; serve à folha e ao vídeo (a 30 por segundo, no ritmo do jogo)."""
    from PIL import Image
    from . import imagens as im
    from .grafo import em_trinta
    m = _modelo(proj, versao)
    tex = [np.array(Image.open(t).convert('RGB')) for t in m.tex]
    r = {g: [] for g in rumos}
    if emenda:
        L = [(*im.emendar(m, m.proj, pedidos), None)]
    else:
        L = []
        for ped in pedidos:
            c, _, q = ped.partition(':')
            T = m.matrizes(c)
            fps = _ritmo(m, c)
            q = folhas.quadros(q, len(T), c) if q else em_trinta(len(T), fps) if video else folhas.espalhados(len(T))
            passo = ANDA.get(c, 0) / 107. / fps
            L.append((deformar(m.pos, m.ossos, m.w, T[list(q)]), m.mostra(c, q), [f'{c} q{k} {k / fps * 1000:.0f} ms' for k in q], np.array(q) * passo if passo else None))
    for V, vis, nomes, anda in L:
        for g in rumos:
            r[g] += pintar(V, m.F, m.M, m.uv, tex, g, px, anda=anda, visivel=vis, largura=largura)
    return rotulo, r, [x for l in L for x in l[2]]


def _alvo(proj, versao, clipe, original):
    from . import estudo as e
    m = _modelo(proj, versao)
    W = m.matrizes(clipe) @ m.E.bind
    cad = [c for c, _ in e.correntes(m.E)] if original else [m.E.ids(proj.cfg.get('percepcao', {}).get('apendices', r'^(Tent|Tentaculo|Cauda|Asa)_'))]
    vis = m.mostra(clipe, range(len(W))).mean(0) > .5
    return Alvo(m.E, m.pos, m.ossos, m.w, m.F[vis[m.M]], cad, W=W), W, _ritmo(m, clipe)


PRINCIPAIS = ('ap_area', 'corpo_tapado', 'parte_do_corpo', 'vel_corpo', 'vel_perna', 'vel_braco', 'vel_cabeca', 'muda_corpo')
DIZ = dict(ap_area='área que é apêndice', corpo_tapado='corpo tapado', parte_do_corpo='movimento que é do corpo', vel_corpo='rapidez do corpo', vel_perna='rapidez da perna',
           vel_braco='rapidez do braço', vel_cabeca='rapidez da cabeça', muda_corpo='silhueta que muda em 0,1 s')


# Medido em 41 campeões (golpe) e 29 (corrida) da Riot, 23/12/2026: (p25, p50, p75). A média escondia as duas coisas que a pessoa viu: golpe que não para e corrida sem batida.
POSE_MS, CONTRASTE = (117, 183, 483), (1.51, 1.69, 1.84)


# Corrida vista de LADO: inclinação do tronco (quadril -> pescoço) em 86 campeões da Riot, 23/12/2026, p10 p50 p90.
DORSO = dict(media=(-7, 24, 42), arco=(2, 6, 16), vel=(8, 40, 95), acel=(112, 643, 1676))


def dorso(quadril, pescoco, fps):
    """O balanço das costas visto de lado, num clipe em ciclo. (n,3) cada um -> graus à frente da vertical: média, arco (máximo - mínimo), velocidade e aceleração (p95).
    É o que a pessoa chama de "suave": o tronco MANTÉM a inclinação e respira em volta dela. Somar dobra em cada pose vira reverência (59 graus por passo; Riot 1 a 16)."""
    d = np.asarray(pescoco) - np.asarray(quadril)
    a = suavizar(np.degrees(np.unwrap(np.arctan2(-d[:, 1], d[:, 2]))), .7, True)
    der = lambda x: np.gradient(np.r_[x[-3:-1], x, x[1:3]])[2:-2] * fps
    v = der(a)
    return dict(media=float(a.mean()), arco=float(np.ptp(a)), vel=float(np.percentile(np.abs(v), 95)), acel=float(np.percentile(np.abs(der(v)), 95)))


def contraste(X, fps):
    """Rapidez de pico da malha / mediana: 1 = desliza sempre igual, 1,7 = corrida da Riot, 40 = golpe que estala e congela. X (n,p,3): pontos da malha toda."""
    v = np.linalg.norm(np.diff(X, axis=0), axis=-1).mean(1) * fps
    return float(np.percentile(v, 97) / max(1e-6, np.median(v)))


def pose_do_golpe(X, fps, alt):
    """X (n,m,3): mãos ou armas. -> dict(varrida ms, pose ms: quanto tempo a mão fica onde o golpe acabou) ou None se nada bate."""
    v = np.linalg.norm(np.diff(X, axis=0), axis=-1) / alt * fps / 30.
    v[min(len(X) - 1, int(.9 * fps)):] = 0
    b = int(v.max(0).argmax())
    x, u = X[:, b], v[:, b]
    k = int(u.argmax())
    if u[k] < .04:
        return None
    a = z = k
    while a > 0 and u[a - 1] > .5 * u[k]:
        a -= 1
    while z < len(u) - 1 and u[z + 1] > .5 * u[k]:
        z += 1
    f = z + 1
    while f < len(u) - 1 and u[f] > .25 * u[k]:
        f += 1
    longe = np.linalg.norm(x - x[min(f, len(x) - 1)], axis=-1) / alt
    g = f
    while g < len(x) - 1 and longe[g + 1] < .18:
        g += 1
    return dict(varrida=(z - a + 1) / fps * 1000, pose=(g - f + 1) / fps * 1000)


def faixa(cat):
    """{medida: um valor por campeão da Riot}, de `regua_tela.json` (feito por `regua`: só medianas, nenhum dado da Riot)."""
    return collections.defaultdict(list, json.loads(REGUA.read_text()).get(cat, {}))


def regua():
    """Refaz `regua_tela.json` com a skin padrão de cada campeão instalado; retoma do que já está em .cache/percepcao. Leva horas: pergunte ao dono antes."""
    from . import estudo as e
    from .projeto import paralelo
    list(paralelo([(_riot, ch) for ch in sorted(e.campeoes())], 4))
    r = {}
    for f in sorted(PASTA.glob('*_*.json')):
        d = {} if f.stem.startswith('nossa') else json.loads(f.read_text())
        x = [v for v in d.values() if isinstance(v, dict)]
        for cat in {v['cat'] for v in x}:
            for m in PRINCIPAIS:
                q = [v[m] for v in x if v['cat'] == cat and m in v and (m not in ('ap_area', 'corpo_tapado', 'parte_do_corpo') or v['ap_area'] > .08)]
                if q:
                    r.setdefault(cat, {}).setdefault(m, []).append(round(float(np.median(q)), 4))
    REGUA.write_text(json.dumps(r, sort_keys=True))


def comando(proj, a):
    """./f tela: mede e mostra o que se vê na câmera do jogo; várias versões lado a lado, no mesmo quadro."""
    import subprocess
    from PIL import Image, ImageDraw
    from .imagens import _pasta
    from .projeto import paralelo
    versoes = [x.partition('=')[::2] if '=' in x else (x, x) for x in a.versoes]
    if a.medir:
        from . import estudo as e
        for c in dict.fromkeys(x.split(':')[0] for x in a.clipes):                 # a medida é do clipe inteiro: a lista de quadros só vale para a imagem
            cat = e.categoria('x_' + c)
            R = faixa(cat)
            if not R:
                print(f'sem régua para "{cat}": só corrida, parado, ataque e magia têm uma')
            print(f'== {c} ({cat}; régua: {len(R["vel_corpo"])} campeões)   Riot p10 p50 p90 | ' + ' | '.join(f'{r:>13.13}' for r, _ in versoes))
            D, C, G, B, O = [], [], [], [], []
            for _, v in versoes:
                al, W, fps = _alvo(proj, v, c, v == 'riot')
                D.append(medir(al, W, fps, RUMOS[::2], 16))
                O.append(visao(al, W, fps))
                C.append(contraste(al.pontos(W), fps))                       # todos os pontos: foi assim que a régua da Riot foi medida
                G.append(pose_do_golpe(W[:, al.E.ids('^[LR]_Hand$')][:, :, :3, 3], fps, al.alt) if cat == 'ataque' else None)
                q, n = al.E.ids('^(C_)?(Pelvis|RootUpper)$'), al.E.ids('^(C_)?Neck1?$')
                B.append(dorso(W[:, q[0], :3, 3], W[:, n[0], :3, 3], fps) if cat.startswith('corre') and len(q) and len(n) else None)
            for m in PRINCIPAIS:
                if R[m]:
                    x = np.array(R[m])
                    print(f'  {DIZ[m]:27}{np.percentile(x, 10):6.2f}{np.percentile(x, 50):6.2f}{np.percentile(x, 90):6.2f}         | ' + ' | '.join(f"{d.get(m, np.nan):6.2f} ({(x < d.get(m, np.nan)).mean() * 100:3.0f}%)" for d in D))
            if cat.startswith('corre'):
                print(f'  {"contraste (batida)":27}{CONTRASTE[0]:6.2f}{CONTRASTE[1]:6.2f}{CONTRASTE[2]:6.2f} (p25/75)| ' + ' | '.join(f'{x:13.2f}' for x in C))
            for m, d in (('media', 'tronco de lado, graus'), ('arco', 'arco do tronco, graus'), ('vel', 'inclina a, graus/s'), ('acel', 'acelera a, graus/s2')) if any(B) else ():
                print(f'  {d:27}{DORSO[m][0]:6.0f}{DORSO[m][1]:6.0f}{DORSO[m][2]:6.0f}         | ' + ' | '.join(f'{x[m] if x else np.nan:13.0f}' for x in B))
            if any(G):
                print(f'  {"pose do golpe, ms":27}{POSE_MS[0]:6.0f}{POSE_MS[1]:6.0f}{POSE_MS[2]:6.0f} (p25/75)| ' + ' | '.join(f'{x["pose"] if x else 0:13.0f}' for x in G))
            for (rotulo, _), x in zip(versoes, O):
                _imprime_visao(rotulo, x)
            if any(x and not x['lacuna'] for x in O):
                print('  ' + VISAO_LIMITES)
        return
    if not a.clipes:
        raise SystemExit(f'diga o clipe e os quadros: ./f tela {proj.nome} run:0,4,8')
    rumos = [int(x) for x in a.rumos.split(',')]
    L = paralelo([(_versao, proj, r, v, a.clipes, a.emenda, rumos, a.px, a.largura, a.video) for r, v in versoes], 3)
    pasta = _pasta(proj, 'tela')

    def rotula(im, txt):
        im = Image.fromarray(im)
        ImageDraw.Draw(im).text((4, 3), folhas.limpo(txt), fill=(255, 255, 255))
        return np.array(im)
    if a.video:
        olhar = []
        n = max(len(r[rumos[0]]) for _, r, _ in L)
        for q in range(n * a.voltas if not a.emenda else n):
            lin = []
            for g in rumos:
                lin.append(np.hstack([rotula(r[g][q % len(r[g])], f'{rot_}' if g == rumos[0] else '') for rot_, r, _ in L]))
            t = np.vstack(lin)
            if q < n:
                olhar.append(rotula(t, f'{versoes[0][0]}   quadro {q}, {q / 30 * 1000:.0f} ms'))
            if a.zoom > 1:
                t = np.array(Image.fromarray(t).resize((t.shape[1] * a.zoom, t.shape[0] * a.zoom), Image.LANCZOS))
            t = t[:t.shape[0] // 2 * 2, :t.shape[1] // 2 * 2]
            Image.fromarray(t).save(pasta / f'{q:04d}.png')
        saida = Path(a.saida or proj.trabalho / 'tela.mp4')
        subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-framerate', f'{30 / a.lento:g}', '-i', str(pasta / '%04d.png'), '-c:v', 'libx264', '-crf', '17', '-r', '30', '-pix_fmt', 'yuv420p',
                        '-movflags', '+faststart', str(saida)], check=True)
        print(f'vídeo, para o dono: {saida.resolve()}\no mesmo em quadros, para você:')
        L = [Image.fromarray(olhar[i]) for i in folhas.espalhados(n, 18 if a.emenda else 9)]
        folhas.gravar(saida.with_suffix('.quadros.png'), [folhas.tira(x) for x in folhas.fatias(L, folhas.colunas(L[0].width))])
    else:
        B = []                                                         # por rumo: as versões uma embaixo da outra, mesmos quadros
        for g in rumos:
            for k in range(0, len(L[0][2]), cabe := folhas.colunas(L[0][1][g][0].shape[1])):
                B.append(folhas.pilha([folhas.tira([Image.fromarray(rotula(x, f'{rot_} {n} rumo {g}' if not i else n.partition(' ')[2] if n.split()[0] == nomes[k].split()[0] else n)) for i, (x, n) in enumerate(zip(r[g][k:k + cabe], nomes[k:k + cabe]))]) for rot_, r, nomes in L if r[g][k:k + cabe]]))
        folhas.gravar(a.saida or proj.trabalho / 'tela.png', B)


def alvo_da_riot(ch, sk, d):
    """(Alvo, {categoria: [(nome, W, fps)]}) de um campeão instalado. d: pasta temporária"""
    from . import estudo as e
    w = fm.Wad(e.campeoes()[ch])
    b = fm.Bin(w.ler(f'data/characters/{ch}/skins/skin{sk}.bin'))
    p = next(f for x in b.entradas for f in fm.percorrer(x) if f.hash == fm.H('skinMeshProperties'))
    a = Path(d) / 'a'

    def pega(rel):
        a.write_bytes(w.ler(rel if isinstance(rel, int) else rel.lower()))
        return a
    E = Esqueleto(pega(fm.valor(p, 'skeleton')))
    m = fm.ler_skn(pega(fm.valor(p, 'simpleSkin')))
    fora = {x.lower() for x in (fm.valor(p, 'initialSubmeshToHide') or '').replace(',', ' ').split()}
    F = np.concatenate([m['idx'][i0:i0 + ni].reshape(-1, 3).astype(int) for s, v0, nv, i0, ni in m['subs'] if s.lower() not in fora])
    v = m['v']
    W = v['w'].astype(float)
    alvo = Alvo(E, para_interno(v['p']), np.where(W > 0, E.infl[v['b']], 0), W, F, [c for c, _ in e.correntes(E)])
    return alvo, e.grafo_de(w, ch, sk) or e.grafo_de(w, ch, 0), w, pega


def _riot(nome, cats=('corre', 'corre_rapido', 'parado', 'ataque', 'magia'), por=4):
    from . import estudo as e
    ch, _, sk = nome.partition('/')
    sk = int(sk or 0)
    arq = PASTA / f'{ch}_{sk}.json'
    if arq.exists():
        return nome
    r = {}
    try:
        with tempfile.TemporaryDirectory(prefix='percepcao_') as d:
            alvo, (clipes, _), w, pega = alvo_da_riot(ch, sk, d)
            cat, conta = {}, collections.Counter()
            for h, c in clipes.items():
                q, f = e.categoria_do(clipes, h, cat), e.arquivo_do(c)
                if f is None or q not in cats or conta[q] >= por:
                    continue
                try:
                    T, R, S, _, _ = fm.ler_anm(pega(f), alvo.E.sk)
                    t = fm.valor(c, 'mTickDuration')                             # o ritmo do jogo, não o do arquivo
                    fps = 1 / t if t else 30.
                    if len(T) < 8 or len(T) > 400:
                        continue
                    x = medir(alvo, alvo.E.fk(T, R, S), fps, RUMOS[::2], 16)
                except (KeyError, ValueError, IndexError):
                    continue
                if x:
                    conta[q] += 1
                    r[e.nome(h)] = dict(cat=q, n=len(T), fps=fps, **x)
    except (KeyError, StopIteration, ValueError, AttributeError, TypeError, IndexError) as x:
        r = {'erro': f'{type(x).__name__} {str(x)[:90]}'}
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps(r))
    return nome
