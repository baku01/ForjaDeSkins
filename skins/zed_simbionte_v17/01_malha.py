"""Corpo do simbionte esculpido sobre os ossos do Zed + cabeça, língua, tentáculos, garras e lâminas."""
import numpy as np
import os
from comum import FOICE, foice_no_repouso, CASCA, CENTRO, COL_ARMA, COMP_ARMA, GOSMA, UV_ARMA, ESCALA_UV, LINGUA, MODELOS, P, TENT, CENTRO_OLHO, OLHOS, OLHO_AZ_EL, U_DENTE, U_GARGANTA, U_OLHO, UV_BOCA, UV_BRACO, UV_CRANIO, UV_CORPO, UV_GARRA, UV_TENT, VEIAS, PONTAS, az_para_u, boca, cranio
from corpo import ALTURAS, CABECA, CORPO
from forja import escultura as es, formatos as fm, malha as ml, tecido as tc
from forja.esqueleto import Esqueleto, base_jogo, mover, unit
from forja.escultura import raio
from forja.pintura import degrau, ruido


ABRE = 27.      # graus de boca aberta no repouso


def caixa(u, v, r):
    return np.stack([r[0] + (r[2] - r[0]) * u, r[1] + (r[3] - r[1]) * v], -1)


def foice(E, t_):
    """No E o tentáculo vira lâmina: um corpo só, que nasce em volta dele com a mesma largura, alarga e escorre para um crescente.

    Desenhada deitada no espaço da lâmina (comum.FOICE): x = para fora, y = para onde gira, z = para cima, eixo do corpo na origem.
    A superfície é um leque de linhas do contorno de dentro (chifre, lado do tentáculo, raiz, outro lado, chifre) ao fio de fora.
    O fim do tentáculo corre por dentro do chifre de trás e é a espinha dele. Rígida num osso só; fora do E a 03 a encolhe dentro do tentáculo.
    """
    R, o = FOICE['raio'], FOICE['pulso']
    # fio de fora: mais curvo que o círculo, chifre longo atrás do giro; dois degraus afiados quebram a linha (gosma que endureceu em camadas)
    g = np.r_[np.linspace(-52, -31.2, 9), np.linspace(-30.8, -14.2, 7), np.linspace(-13.8, 9.8, 11), np.linspace(10.2, 30, 9)]
    r = R - .30 * np.where(g < 0, (g / 52) ** 2, (g / 36) ** 2)
    for a, h in ((-31.2, .09), (-14.2, .11), (10.2, .09)):
        r = np.where(np.isclose(g, a), r + h, r)
    r = np.minimum(r, R + .04)
    fora = np.stack([r * np.cos(np.radians(g)), r * np.sin(np.radians(g))], -1)
    fora[0] = [1.50, -1.92]
    fora[-1] = [2.10, 1.26]
    n = len(g)
    # contorno de dentro, no sentido do giro
    linha = lambda k, m: ml.reamostrar([(x, y, 0) for x, y in k], m)[:, :2]
    tras = linha([fora[0], (1.76, -1.44), (2.01, -1.02), (2.14, -.62), (2.12, -.32), (o + .22, -.165), (o + .03, -.128), (o - .22, -.118), (o - .36, -.09)], 17)
    fim = np.array([[o - .42, -.05], [o - .44, 0], [o - .42, .05]])
    frente = linha([(o - .36, .09), (o - .22, .118), (o + .03, .128), (o + .22, .165), (2.13, .30), (2.18, .54), (2.14, .88), fora[-1]], 16)
    dentro = np.concatenate([tras, fim, frente])
    assert len(dentro) == n, (len(dentro), n)
    dentro[5] += [-.09, -.05]                                   # farpa de dentro, virada para o braço
    dentro[-5] += [-.05, .03]
    u = np.r_[0, .07, .17, .31, .48, .66, .84, 1]    # do fio para dentro
    q = fora[:, None] * (1 - u[None, :, None]) + dentro[:, None] * u[None, :, None]

    def perto(q, c):
        a, b = c[:-1], c[1:]
        t = np.clip(((q[..., None, :] - a) * (b - a)).sum(-1) / ((b - a) ** 2).sum(-1), 0, 1)
        return np.linalg.norm(q[..., None, :] - a - t[..., None] * (b - a), axis=-1).min(-1)
    de, di = perto(q, fora), perto(q, dentro)
    vai = degrau(q[..., 0], o + .05, o + .52)                                      # 0 braço, 1 lâmina
    lado = np.clip(di / (.125 + .05 * vai), 0, 1)
    z = (.120 * (1 - vai) + .052 * vai) * np.sqrt(1 - (1 - lado) ** 2) * np.minimum(1, de / (.10 + .30 * vai)) ** .9
    z += .022 * vai * lado * np.exp(-((de - .33) / .07) ** 2)                      # espinha: onde a carne acaba e o fio começa
    z[:, 0] = z[:, -1] = 0
    z[0] = z[-1] = 0
    base = .05 + .52 * np.clip((q[..., 0] - o + .4) / 1.15, 0, 1)
    v = base + (1 - base) * (1 - degrau(de, .0, .24)) ** 1.3
    arco = np.r_[0, np.cumsum(np.linalg.norm(np.diff(fora, axis=0), axis=1))]
    uu = np.abs((arco / 1.1) % 2 - 1)[:, None] * np.ones(len(u))                    # vai e volta na faixa: não estica nem tem emenda
    uv = caixa(.04 + .92 * uu, np.clip(v, .02, .985), UV_BRACO).reshape(-1, 2)
    partes = [(np.concatenate([q, s * z[..., None]], -1).reshape(-1, 3), ml.grade(n, len(u))[:, ::-s], uv) for s in (1, -1)]
    alto = lambda p: float(z.reshape(-1)[np.argmin(np.linalg.norm(q.reshape(-1, 2) - p, axis=1))])
    # tendões: nascem no antebraço, abraçam a raiz e afundam na lâmina
    for k in ([(o - .36, .07), (o - .10, -.05), (o + .24, -.13), (2.19, -.60), (2.08, -1.12)], [(o - .34, -.06), (o - .06, .06), (o + .24, .13), (2.24, .52), (2.24, .90)]):
        c = ml.reamostrar([(x, y, 0) for x, y in k], 10)
        e = np.interp(np.linspace(0, 1, 10), [0, .15, .45, .8, 1], [.020, .044, .036, .022, .002])
        c[:, 2] = np.maximum(np.convolve(np.pad([alto(x) for x in c[:, :2]], 1, 'edge'), [.25, .5, .25], 'valid') - .25 * e, 0)
        x = ml.tubo(c, e, 5)
        partes.append((x[0], x[1], caixa(.05 + .30 * x[2][:, 0], .06 + .62 * x[2][:, 1], UV_BRACO)))
    G = foice_no_repouso(E, t_)                                  # leva x, giro e cima a um trio canhoto: vira as faces
    p, f, uv = ml.juntar(*[(p, f[:, ::-1] if np.linalg.det(G[:3, :3]) < 0 else f, uv) for p, f, uv in partes])
    return p @ G[:3, :3].T + G[:3, 3], f, uv, *ml.rigido(len(p), E.id(FOICE['lamina'][t_][0]))


def cabeca(E):
    jaw, head, neck = E.id('Jaw'), E.id('Head'), E.id('Neck')
    az = np.r_[np.linspace(-180, -80, 7)[:-1], np.linspace(-80, 80, 33), np.linspace(80, 180, 7)[1:]]
    abre = ABRE * (1 - degrau(np.abs(az), 40, 74))         # boca já entreaberta no repouso
    partes = []
    m = len(az)

    def casca(eles, ks, vs, mand):
        """eles/ks (linhas, colunas)."""
        A = np.broadcast_to(az, eles.shape)
        p = cranio(A, eles, ks).reshape(-1, 3)
        f = ml.grade(len(eles), m)
        q = p[f]
        fora = (np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]) * (q.mean(1) - CENTRO)).sum(-1)
        n = len(f) // 2
        if np.median(fora[:n]) < 0:
            f = f[:, [0, 2, 1]]
        uv = caixa(az_para_u(A), vs, UV_CRANIO).reshape(-1, 2)
        b, w = np.zeros((len(p), 4), int), np.zeros((len(p), 4))
        wj = (mand * (1 - degrau(np.abs(A), 35, 82))).ravel()
        wn = (degrau(-eles, 48, 78)).ravel() * (1 - wj)
        b[:, 0], b[:, 1], b[:, 2] = head, jaw, neck
        w[:, 0], w[:, 1], w[:, 2] = 1 - wj - wn, wj, wn
        return p, f, uv, b, w
    # calota: do topo à linha da boca, e a borda dobra para dentro
    t = np.linspace(0, 1, 19)[:, None]
    lab = boca(az)[None] + abre * .35
    el = 89.9 - (89.9 - lab) * t
    den = lab + np.array([2, 12, 34.])[:, None]
    partes.append(casca(np.concatenate([el, den]), np.concatenate([np.ones_like(el), np.array([.90, .80, .55])[:, None] * np.ones((3, m))]),
                        np.concatenate([.62 * np.broadcast_to(t, el.shape), .62 + np.array([.03, .05, .07])[:, None] * np.ones((3, m))]), np.zeros((22, 1))))
    # mandíbula
    lab = boca(az)[None] - abre * .65
    t = np.linspace(0, 1, 9)[:, None]
    el = lab - (lab + 82) * t
    den = lab - np.array([2, 12, 34.])[:, None]
    k = np.array([.55, .80, .90])[:, None] * np.ones((3, m))
    partes.append(casca(np.concatenate([den[::-1], el]), np.concatenate([k, np.ones_like(el)]),
                        np.concatenate([.62 + np.array([.07, .05, .03])[:, None] * np.ones((3, m)), .72 + .28 * np.broadcast_to(t, el.shape)]), np.ones((12, 1))))
    # dentes: pirâmides de 4 lados com base sob o lábio
    rng = np.random.default_rng(5)
    for cima, qtd in ((1, 12), (0, 11)):
        for s in (1, -1):
            for i in range(qtd):
                a = (3.2 + 62 * (i / (qtd - 1)) ** 1.05 + (0 if cima else 2.6)) * s
                ab = ABRE * (1 - degrau(abs(a), 40, 74))
                e0 = boca(np.array(a)) + (ab * .35 if cima else -ab * .65)
                L = (.046 + .016 * rng.random()) * (1 - .45 * abs(a) / 66) * (1.25 if i in (2, 5) else 1) * (1 if cima else .8)
                base = cranio(np.array(a), np.array(e0 + (3 if cima else -3)), np.array(.945))
                lado = unit(cranio(np.array(a + 2.), np.array(e0), np.array(.945)) - cranio(np.array(a - 2.), np.array(e0), np.array(.945)))
                fora = unit((base - CENTRO) * [1, 1, 0])
                r = .0056 + L * .045
                cantos = np.array([base + lado * r, base + fora * r * .8, base - lado * r, base - fora * r * .8])
                ponta = base + np.array([0, 0, -L if cima else L]) + fora * L * .20
                p = np.r_[cantos, ponta[None]]
                f = np.array([[j, (j + 1) % 4, 4] for j in range(4)])
                for j in range(4):
                    x = p[f[j]]
                    if np.cross(x[1] - x[0], x[2] - x[0]) @ (x.mean(0) - base) < 0:
                        f[j] = f[j][[0, 2, 1]]
                uv = caixa(np.array([*U_DENTE, *U_DENTE, .05]), np.array([.06, .06, .06, .06, .92]), UV_BOCA)
                partes.append((p, f, uv, *ml.rigido(5, head if cima else jaw)))
    return ml.juntar(*partes)


def olhos(E):
    """Duas chapas brancas 3 mm acima da órbita, uma por osso. A cor (branco com sombra embaixo) vem da altura no olho."""
    borda = ml.reamostrar(np.c_[OLHO_AZ_EL, 0 * OLHO_AZ_EL[:, 0]][list(range(len(OLHO_AZ_EL))) + [0]], 27)[:-1, :2]
    c, aneis = borda.mean(0), (1., .82, .5, .2)
    q = np.concatenate([c + (borda - c) * k for k in aneis] + [c[None]])
    n, m = len(borda), len(aneis)
    f = [[i * n + a, i * n + b, (i + 1) * n + b] for i in range(m - 1) for a in range(n) for b in [(a + 1) % n]]
    f += [[i * n + a, (i + 1) * n + b, (i + 1) * n + a] for i in range(m - 1) for a in range(n) for b in [(a + 1) % n]]
    f = np.array(f + [[(m - 1) * n + a, (m - 1) * n + (a + 1) % n, m * n] for a in range(n)])
    p = cranio(q[:, 0], q[:, 1], np.r_[np.full(n, 1.012), np.full(len(q) - n, 1.045)])
    x = p[f]
    if np.median((np.cross(x[:, 1] - x[:, 0], x[:, 2] - x[:, 0]) * (x.mean(1) - CENTRO)).sum(-1)) < 0:
        f = f[:, [0, 2, 1]]
    leite = np.clip(.98 - .42 * degrau(q[:, 1] - .55 * q[:, 0], -4, -34) - .25 * degrau(q[:, 1] - .5 * q[:, 0], 0, 12), 0, 1)
    uv = caixa(np.full(len(q), U_OLHO), .04 + .92 * leite, UV_BOCA)
    w = np.zeros((len(p), 4))
    w[:, 0] = 1 - .85 * degrau(q[:, 0], 40, 72)       # a cauda do olho dá a volta no crânio: fica quase presa à cabeça, senão afunda nele
    w[:, 1] = 1 - w[:, 0]
    b = lambda l: np.tile([E.id(OLHOS[l]), E.id('Head'), 0, 0], (len(p), 1))
    return ml.juntar((p, f, uv, b('E'), w), (p * [-1, 1, 1], f[:, [0, 2, 1]], uv, b('D'), w))


def garganta(E):
    """Bolsa de carne atrás dos dentes: sem ela a boca aberta mostrava o pescoço por dentro, da cor da pele."""
    az = np.linspace(-80, 80, 25)
    abre = ABRE * (1 - degrau(np.abs(az), 40, 74))
    fundo, r = np.array([0, .035, 1.885]), []
    for cima in (1, 0):
        t = np.array([0, .3, .62, 1.])[:, None]
        lab = boca(az) + (abre * .35 + 30 if cima else -abre * .65 - 30)
        p0 = cranio(az, lab, np.full(len(az), .60))
        p = (p0[None] * (1 - t[..., None]) + fundo * t[..., None] + (np.sin(np.pi * t) * (.014 if cima else -.012))[..., None] * [0, 0, 1.]).reshape(-1, 3)
        f = ml.grade(4, len(az))
        x = p[f]
        meio = np.array([0, -.07, 1.905])
        if np.median((np.cross(x[:, 1] - x[:, 0], x[:, 2] - x[:, 0]) * (meio - x.mean(1))).sum(-1)) < 0:
            f = f[:, [0, 2, 1]]
        T = np.repeat(t[:, 0], len(az))
        b, w = np.zeros((len(p), 4), int), np.zeros((len(p), 4))
        wj = 0 * T if cima else (1 - T) * np.tile(1 - degrau(np.abs(az), 35, 82), 4)
        b[:, 0], b[:, 1], w[:, 0], w[:, 1] = E.id('Head'), E.id('Jaw'), 1 - wj, wj
        r.append((p, f, caixa(np.full(len(p), U_GARGANTA), .96 - .92 * T, UV_BOCA), b, w))
    n, lados = len(az), []
    for k in (0, n - 1):                        # bochecha: fecha o vão entre o céu e o assoalho, nos dois cantos
        q = [np.concatenate([x[j].reshape(4, n, -1)[:, k] for x in r]) for j in (0, 2, 3, 4)]
        f = np.array([t for i in range(3) for t in ((i, i + 1, i + 5), (i, i + 5, i + 4))])
        x = q[0][f]
        if np.median((np.cross(x[:, 1] - x[:, 0], x[:, 2] - x[:, 0]) * (np.array([0, -.07, 1.905]) - x.mean(1))).sum(-1)) < 0:
            f = f[:, [0, 2, 1]]
        lados.append((q[0], f, q[1], q[2].astype(int), q[3]))
    return ml.juntar(*r, *lados)


def tubo(E, curva, raios, ids, raiz, r, lados, ach, passos):
    c = ml.reamostrar(curva, passos)
    p, f, uv, s = ml.tubo(c, np.interp(np.linspace(0, 1, passos), *raios), lados, ach)
    return p, f, caixa(uv[:, 0], uv[:, 1], r), *ml.pesos_cadeia(s, ids, raiz)


def corpo():
    """Metade esquerda esculpida uma vez; principal e sombra usam a mesma."""
    p, f, uv, il = es.esculpir(CORPO, .0125, 6400, lambda p, n: .004 * (ruido(p * [1, 1, .4], 30, 3, 3, True) - .55))
    r = UV_CORPO
    return p, f, es.empacotar(uv, il, r[2] - r[0], r[3] - r[1]) + r[:2]


def partes(E, base, b0, w0, b_osso):
    """Corta nas emendas da Riot (cintura e cotovelo): hospedeiro aparece quando o tronco some."""
    p, f, uv = MEIO
    b, w = es.pesos(CORPO, p, E, ALTURAS)
    # onde há pele do Zed perto, valem os pesos dele; o esculpido completa o resto
    bz, wz = es.pesos_vizinhos(p, base[base[:, 0] > -.02], b0[base[:, 0] > -.02], w0[base[:, 0] > -.02], len(E))
    J = len(E)
    A, B = np.zeros((len(p), J)), np.zeros((len(p), J))
    np.add.at(A, (np.arange(len(p))[:, None], b), w)
    np.add.at(B, (np.arange(len(p))[:, None], bz), wz)
    d = np.array([np.linalg.norm(base - x, axis=1).min() for x in p])
    m = (.65 * (1 - degrau(d, .03, .08)) * (p[:, 0] > .05))[:, None] * (B[:, b_osso].sum(1, keepdims=True) > .95)
    W = A * (1 - m) + B * m
    b = np.argsort(-W, 1)[:, :4]
    w = np.take_along_axis(W, b, 1)
    w /= w.sum(1, keepdims=True)
    b, w = ml.suavizar_pesos(p, f, b, w, J, int(os.environ.get('SUAVE', 10)))
    c = p[f].mean(1)
    v = c - CENTRO                               # topo do pescoço, dentro do crânio: aparecia no fundo da boca aberta
    l = np.linalg.norm(v, axis=1)
    R = raio(CABECA, CENTRO, v / l[:, None])
    dentro = (c[:, 2] > 1.80) & (l < .86 * R) & (c[:, 1] < .14) | (c[:, 2] > 1.74) & (l < .80 * R) & (c[:, 1] < .06)        # na frente corta mais baixo: de cabeça erguida o pescoço aparecia dentro da boca
    f, c = f[~dentro], c[~dentro]
    cot, pun = E.bind[E.id('L_Elbow'), :3, 3], E.bind[E.id('L_Hand'), :3, 3]
    ante = ((c - cot) @ unit(pun - cot) > .02) & (c[:, 0] > .30) & (c[:, 2] > .9)
    fixo = ante | ((c[:, 2] < 1.235) & ~ante & (c[:, 0] < .34))
    r = {}
    for nome, sel in (('fixo', fixo), ('roupa', ~fixo)):
        lados = [(p, f[sel], uv, b, w), es.espelhar(p, f[sel], uv, b, w, E)]
        q = ml.juntar(*lados)
        n = np.concatenate([N_MEIO, N_MEIO * [-1, 1, 1]])
        q = (*q, n)
        if nome == 'fixo':          # tampa cintura e cotovelos, vistos quando o tronco dá lugar ao hospedeiro
            for l in es.tampar(q[0], q[1]):
                if len(l) < 8:
                    continue
                o = len(q[0])
                cen = q[0][l].mean(0)
                peso = np.zeros(J)
                np.add.at(peso, q[3][l], q[4][l])
                bb = np.argsort(-peso)[:4]
                aba = (np.r_[q[0][l], cen[None]], np.array([[i, (i + 1) % len(l), len(l)] for i in range(len(l))])[:, ::-1],
                       np.tile(q[2][l[0]], (len(l) + 1, 1)), np.r_[q[3][l], bb[None]], np.r_[q[4][l], (peso[bb] / peso[bb].sum())[None]],
                       np.tile(unit(np.cross(q[0][l[1]] - cen, q[0][l[0]] - cen)), (len(l) + 1, 1)))
                q = ml.juntar(q, aba)
        r[nome] = q
    return r


def petalas(E, l):
    return [E.id(f'Casca_{k}{l}{j}') for k in 'PBH' for j in (1, 2)]


def abertura(braco=None):
    """Quanto cada ponto participa da abertura e em qual pétala: solto na linha do meio, preso no flanco e na nuca."""
    def f(p):
        x, y, z = np.abs(p[:, 0]), p[:, 1], p[:, 2]
        giro = np.degrees(np.arctan2(x, .05 - y))                                  # 0 = esterno, 90 = flanco
        tronco = (1 - degrau(giro, 58, 98)) * degrau(z, 1.225, 1.36) * (1 - degrau(x, .19, .26))
        cab = 1 - degrau(y, .04, .19)
        h = degrau(z, 1.77, 1.87)
        ab = np.clip(tronco * (1 - h) + cab * h, 0, 1) * (1 - (0 if braco is None else braco))
        ponta = (1 - degrau(giro, 22, 56)) * (1 - h) + (1 - degrau(y, -.06, .07)) * h
        a = degrau(z, 1.40, 1.58)
        andar = np.stack([a * (1 - h), (1 - a) * (1 - h), h], -1)
        return ab, np.stack([andar[:, i // 2] * (ponta if i % 2 else 1 - ponta) for i in range(6)], -1)
    return f


def casca(E, tronco, rosto):
    """Cópia do tronco e da cabeça partida ao meio, com face de dentro e fios de gosma. Mora em Body_MAT: o jogo já a mostra com o Zed."""
    r, dentro = [], lambda p: caixa(.06 + .88 * np.mod(np.arctan2(p[:, 0], .05 - p[:, 1]) / np.pi, 1), np.clip((p[:, 2] - 1.15) / 1.05, .02, .80), UV_TENT)
    n = len(tronco[0]) // 2
    meio = (tronco[1] < n).all(1)
    pb, fb, ub, bb, wb = rosto
    nb = ml.normais(pb, fb)
    dente = ml.componentes(pb, fb)
    dente = np.bincount(dente, minlength=len(pb))[dente] < 8           # dente é fechado: não precisa de face de dentro
    for l, s, sel, o in (('E', 1, meio, 0), ('D', -1, ~meio, n)):
        t = tuple(x[o:o + n] if i != 1 else tronco[1][sel] - o for i, x in enumerate(tronco))
        braco = (t[4] * np.isin(t[3], E.ids('^[LR]_(Clavicle|Shoulder|Elbow)$'))).sum(1)
        r.append(ml.casca(t, E, petalas(E, l), abertura(np.clip(braco * 1.6, 0, 1)), dentro))
        c = pb[fb].mean(1)[:, 0]
        u, i = np.unique(fb[(c > 0) if s > 0 else (c <= 0)], return_inverse=True)
        i = i.reshape(-1, 3)
        so = dente[u][i].all(1)
        for sel_, forro in ((~so, True), (so, False)):
            v, j = np.unique(i[sel_], return_inverse=True)
            v = u[v]
            r.append(ml.casca((pb[v], j.reshape(-1, 3), ub[v], bb[v], wb[v], nb[v]), E, petalas(E, l), abertura(), dentro, .010, forro))
    g, pares, teia = np.random.default_rng(3), [], []
    uvf = UV_TENT + [.02, .10, -.02, -.10]
    pele = np.concatenate([tronco[0], pb])
    pele = pele[np.abs(pele[:, 0]) < .025]

    def frente(z):                      # superfície da frente na linha do corte
        return np.array([pele[np.abs(pele[:, 2] - h) < .025][:, 1].min(initial=.05) for h in np.atleast_1d(z)])
    # borda rasgada: farpas intercaladas; de um lado cai onde o outro tem vão
    alturas = {'E': np.r_[np.linspace(1.33, 1.70, 11), np.linspace(1.84, 2.13, 8)], 'D': np.r_[np.linspace(1.35, 1.72, 11), np.linspace(1.86, 2.11, 7)]}
    for l, s in (('E', 1), ('D', -1)):
        z = alturas[l] + .010 * g.random(len(alturas[l]))
        cab = z > 1.8
        L = np.where(cab, .030 + .035 * g.random(len(z)), .045 + .075 * g.random(len(z)) ** 1.5)
        rz = np.stack([np.full(len(z), s * .012), frente(z) + .030, z], -1)
        pt = np.stack([-s * L, frente(z) + .034 + 1.5 * L ** 2, z - .25 * L + .3 * L * (g.random(len(z)) - .5)], -1)
        r.append(ml.farpas(rz, pt, np.where(cab, .010, .016) * (.8 + .6 * g.random(len(z))), abertura(), petalas(E, l), uvf))
        # fios que seguram a casca no corpo de dentro
        for z in (1.36, 1.43, 1.50, 1.55, 1.61, 1.66, 1.71):
            k = 'P' if z > 1.49 else 'B'
            pares.append(((s * .035, -.075, z + .02 * g.random()), E.id(f'Casca_{k}{l}2'), (s * (.05 + .05 * g.random()), .02, z + .10 * (g.random() - .5)), E.id('Spine3' if z > 1.46 else 'Spine2')))
        for y, z in ((-.06, 1.86), (-.075, 1.93), (-.07, 2.00), (.0, 2.08)):
            pares.append(((s * .03, y, z), E.id(f'Casca_H{l}2'), (s * (.045 + .02 * g.random()), .06, z - .03), E.id('Head')))
    # teias entre as metades: cada uma é feita de duas meias que se encontram num osso de ponta
    for k, zs, dz in (('H', np.linspace(1.86, 2.08, 6), .09), ('P', np.linspace(1.36, 1.69, 8), .20)):
        for z in zs:
            m = z + dz * (g.random() - .5)
            for l, s in (('E', 1), ('D', -1)):
                zb = z + dz * (g.random() - .5)
                pares_osso = E.id(f'Casca_{"H" if k == "H" else "P" if zb > 1.49 else "B"}{l}2')
                teia.append(((s * .022, float(frente(zb)[0]) + .032, zb), pares_osso, (0, float(frente(m)[0]) + .032, m), E.id(PONTAS[k, l])))
    r.append(ml.fios(pares, uvf, .0075))
    r.append(ml.fios(teia, uvf, np.repeat(.006 + .016 * g.random(len(teia) // 2) ** 2, 2), 8, 4, meia=True))          # poucos grossos, muitos finos
    for i, (ossos, pet, c) in enumerate(VEIAS.values()):
        L = np.linalg.norm(c[-1] - c[0])
        q = ml.tentaculo(c, ([0, .12, .5, .85, 1], np.array([.085, .062, .046, .026, .002]) * (.55 + 1.4 * L)), 7, 16, 1, 1, semente=120 + i, ramo=.30)
        x = (q[0], q[1], caixa(q[2][:, 0], q[2][:, 1], UV_TENT), *ml.pesos_cadeia(q[3], E.ids('^(' + '|'.join(ossos) + ')$')))
        r.append((*x, ml.normais(x[0], x[1])))
    return ml.juntar(*r)


HUMANOS = r'^(Root(Upper|_lower)|Spine\d|Neck|Head|Jaw|(L|R)_(Clavicle|Shoulder|Elbow|Hand|Hip|KneeUpper|KneeLower|Foot|Toe))$'
def dorso(E, l):
    """(normal das costas da mão, eixo pulso -> dedo médio) no repouso."""
    p = {k: E.bind[E.id(f'{l}_{k}'), :3, 3] for k in ('Hand', 'Index1', 'Middle1', 'Pinky1')}
    d = unit(p['Middle1'] - p['Hand'])
    return unit(np.cross(p['Index1'] - p['Pinky1'], d)) * (1 if l == 'L' else -1), d


MEIO = corpo()
N_MEIO = es.gradiente(lambda q: es.campo(CORPO, q), MEIO[0])
N_MEIO[MEIO[0][:, 0] == 0, 0] = 0
N_MEIO = unit(.6 * unit(N_MEIO) + .4 * ml.normais(MEIO[0], MEIO[1]))
N_MEIO[MEIO[0][:, 0] == 0, 0] = 0

for modelo, sub in MODELOS.items():
    rk, rs = P.rel(modelo, 'skl'), P.rel(modelo, 'skn')
    E0 = Esqueleto(P.orig(rk))
    M = ml.Malha(P.orig(rs), E0)
    E, cad = E0, {}
    for nome, pai, curva in [('Lingua', 'Jaw', LINGUA)] + [(n, 'Spine3', c) for n, c in TENT.items()] + [(n, *q) for n, q in GOSMA.items()]:
        novos = tc.criar_cadeia(E, E.id(pai), curva, nome)
        fm.acrescentar_ossos(P.orig(rk) if E is E0 else P.saida(rk), P.saida(rk), [(n, p, base_jogo(m)) for n, p, m in novos],
                             [*E0.ids(HUMANOS), *map(E0.id, OLHOS.values()), *(E0.id(x[0]) for x in FOICE['lamina'].values())])
        cad[nome] = list(range(len(E), len(E) + len(novos)))
        E = Esqueleto(P.novo(rk))
    if modelo == 'principal':           # ossos da casca: em repouso, paralelos ao mundo e colados no osso pai
        n0, ids = len(E), {k: len(E) + i for i, k in enumerate(CASCA)}
        fm.acrescentar_ossos(P.saida(rk), P.saida(rk), [(k, ids[pai] if pai in ids else E.id(pai), base_jogo(mover(c))) for k, (pai, c) in CASCA.items()], [*E0.ids(HUMANOS), *map(E0.id, OLHOS.values())])
        E = Esqueleto(P.novo(rk))
    fm.reparentar(P.saida(rk), P.saida(rk), {**{E.id(x): E.id('Head') for x in OLHOS.values()}, **{E.id(f'{l}_WeaponD_1'): E.id('Spine3') for l in 'LR'}, **{E.id(x[0]): E.id('Root') for x in FOICE['lamina'].values()}})          # olho é do rosto, fenda é do peito: no cotovelo, saíam voando entre dois quadros
    E = Esqueleto(P.novo(rk))
    dom, tx = M.dominante(), P.cfg['modelo'][modelo]['texturas']
    if modelo == 'sombra':              # pernas de aço da passiva: os braços das costas já fazem esse papel, e os ossos delas agora são da fenda
        aco = np.isin(dom, E.ids('_WeaponD_'))
        M.F = [f[~aco[f].any(1)] for f in M.F]
    M.uv = np.where(np.isin(M.sub, [i for i, n in enumerate(M.nomes) if n not in tx])[:, None], M.uv * ESCALA_UV, M.uv)
    # sai toda a roupa do Zed; mãos, hospedeiro, shuriken e armas continuam sendo a malha da Riot
    roupa = [n for n in ('Suit_MAT', 'Skin13_Mat', 'Weapon0_MAT') if n in M.nomes]
    guarda = np.isin(dom, E0.ids('Shuriken'))
    # lâminas e shuriken da Riot viram garras orgânicas: mesma silhueta, mesmos ossos, mesmos eventos
    garra = []
    for k, n in enumerate(M.nomes):
        if not (n.startswith('Weapon') and n[6] in '12ABC' or n in ('Blob_MAT', 'Shadow_Weapons_Mat', 'Shuriken_Mat', roupa[-1 if modelo == 'sombra' else 0])):
            continue
        if n.startswith('Weapon') and n[6] in 'ABC':     # lâminas de braço saem: quem bate é a mão (abaixo). Um triângulo nulo guarda a submesh
            M.F[k] = np.full_like(M.F[k][:1], M.F[k][0, 0])
            continue
        so = M.F[k][guarda[M.F[k]].all(1)] if n in roupa else M.F[k]
        if n == 'Shadow_Weapons_Mat':
            so = so[~np.isin(dom[so], E0.ids(r'_Weapon[ABC]_')).any(1)]
            M.F[k] = M.F[k][~np.isin(dom[M.F[k]], E0.ids(r'_Weapon[ABC]_')).any(1)]
        costas = n in roupa or n == 'Shuriken_Mat'
        c = ml.componentes(M.p, so) if len(so) else []
        if n == 'Shuriken_Mat':                  # as duas metades encostam, mas cada uma é de uma mão: juntas, esticavam de uma à outra
            c = np.asarray(c) * len(E0) + dom
        for g in np.unique(c[so]) if len(so) else []:
            t = so[c[so[:, 0]] == g]
            u = np.unique(t)
            tam = np.ptp(M.p[u], axis=0).max()
            if tam < .03:
                continue
            q = ml.derreter(M.p, t, M.b, M.w, len(E0), 8 if costas else 12, 9 if costas else 17, 1.6 if costas else 1.05, .8 if costas else .60,
                            1 if costas else 4, semente=len(garra), fios=0 if costas else 2)
            if costas:
                x = caixa(.55 * q[2][:, 0], .93 - (1 - q[2][:, 1]) * min(.9, tam / .95), UV_TENT)
            else:                # densidade igual nos dois sentidos: uma coluna por peça, comprimento em metros
                L = np.linalg.norm(np.ptp(M.p[u], axis=0))
                x = caixa((len(garra) % COL_ARMA + .04 + .92 * q[2][:, 0]) / COL_ARMA, 1 - (1 - q[2][:, 1]) * min(1, L / COMP_ARMA), UV_ARMA)
            garra.append((n, (*q[:2], x, *q[3:])))
        M.F[k] = M.F[k][~np.isin(M.F[k], so).all(1)] if len(so) else M.F[k]
    base = np.isin(M.sub, [M.nomes.index(n) for n in roupa if n != 'Weapon0_MAT']) & ~guarda & ~np.isin(dom, E0.ids('ShoulderPad|Head|Jaw|Weapon'))
    base, b0, w0 = M.p[base], M.b[base], M.w[base]
    for n in roupa:
        M.remover(n, M.sub == M.nomes.index(n))
    humanos = E0.ids(HUMANOS)
    q = partes(E, base, b0, w0, humanos)
    M.E = E
    # o pulso da Riot segue o suporte de shuriken, que sumiu: com o braço em outra pose ele rasgava a mão
    for l in 'LR':
        for x in E0.ids(f'^{l}_ShurikenHouseing'):
            M.b[M.b == x] = E0.id(f'{l}_Elbow')
    # mãos maiores e com garras, para o tamanho do braço novo
    h = M.nomes.index('Hands_Mat')
    v = np.unique(M.F[h])
    nh = ml.normais(M.p, M.F[h])[v]
    M.p[v] += nh * .0075
    garras = []
    for i in E0.ids(r'(Index|Middle|Ring|Pinky|Thumb)2$'):
        u = v[dom[v] == i]
        o, pai = E0.bind[i, :3, 3], E0.bind[E0.pai[i], :3, 3]
        ax = unit(o - pai)
        a = M.p[u][((M.p[u] - o) @ ax).argmax()]
        a = o + ax * ((a - o) @ ax)
        # unha em foice pelo dorso do dedo, presa à ponta: cresce com a mão no golpe (03: guardar_lamina)
        n = dorso(E0, E0.nomes[i][0])[0]
        leq = unit(o - E0.bind[E0.id(E0.nomes[i][0] + '_Hand'), :3, 3])
        d = unit(ax + .35 * (leq - ax))                          # abre em leque
        curva = [o + n * .010, a + n * .011, a + d * .040 + n * .012, a + d * .080 - n * .004, a + d * .104 - n * .040]
        t = ml.tubo(ml.reamostrar(curva, 7), np.array([.012, .0165, .0150, .0118, .0080, .0042, .0006]), 6)
        garras.append((*t[:2], caixa(t[2][:, 1], t[2][:, 0], UV_GARRA), *ml.rigido(len(t[0]), i)))      # base escura, ponta azul-gelo
        o1 = E0.bind[E0.pai[i], :3, 3]                           # gume nas costas da primeira falange: cinco riscos claros saindo do punho
        u1 = v[dom[v] == E0.pai[i]]
        h = max(.012, np.percentile((M.p[u1] - (o1 + o) / 2) @ n, 92)) if len(u1) else .02          # rente à pele, do lado de fora
        t = ml.tubo(ml.reamostrar([o1 + n * h, (o1 + o) / 2 + n * (h + .008), o + n * .014 + ax * .008], 5), np.array([.004, .0105, .011, .0085, .003]), 5)
        garras.append((*t[:2], caixa(.18 + .55 * t[2][:, 1], t[2][:, 0], UV_GARRA), *ml.rigido(len(t[0]), E0.pai[i])))
    garras += [foice(E, t) for t in FOICE['lamina']]
    g = ml.juntar(*garras)
    M.acrescentar('Hands_Mat', ml.Peca(*g))
    x = q['fixo']
    M.acrescentar('Skin13_Mat', ml.Peca(*x))
    x = q['roupa']
    M.acrescentar(sub, ml.Peca(*x))
    rosto, lingua = ml.juntar(cabeca(E), olhos(E)), tubo(E, LINGUA, ([0, .15, .6, 1], [.030, .034, .024, .002]), cad['Lingua'], E.id('Jaw'), UV_BOCA + [.042, 0, 0, 0], 8, .38, 14)
    c, solto = [rosto, garganta(E), lingua], []
    if modelo == 'principal':
        # o Zed de dentro afina onde a clavícula puxa: com o braço erguido o ombro dele furava o simbionte
        k = M.nomes.index('Body_MAT')
        v = np.unique(M.F[k])
        cl = (M.w[v] * np.isin(M.b[v], E.ids('^[LR]_(Clavicle|Shoulder)$'))).sum(1)
        M.p[v] -= ml.normais(M.p, M.F[k])[v] * (.024 * degrau(cl, .05, .5) * degrau(M.p[v][:, 2], 1.3, 1.45))[:, None]
        M.acrescentar('Body_MAT', ml.Peca(*casca(E, q['roupa'], rosto)))
        M.acrescentar('Body_MAT', ml.Peca(*lingua))
    for i, (nome, k) in enumerate(TENT.items()):
        q = ml.tentaculo(k, ([0, .07, .22, .42, .50, .66, .84, .95, 1], [.135, .108, .088, .080, .100, .122, .078, .030, .001]), 12, 34, 3, 2,
                          semente=40 + i, ramo=.10, serra=15, dobras=3)
        solto.append((q[0], q[1], caixa(q[2][:, 0], q[2][:, 1], UV_BRACO), *ml.pesos_cadeia(q[3], cad[nome], E.id('Spine3'))))
    preso = []
    for i, (nome, (osso, k)) in enumerate(GOSMA.items()):
        q = ml.tentaculo(k, ([0, .15, .5, .85, 1], [.040, .022, .013, .010, .001]), 6, 11, 0, 3, semente=70 + i, ramo=.42)
        x = (q[0], q[1], caixa(q[2][:, 0], q[2][:, 1], UV_TENT), *ml.pesos_cadeia(q[3], cad[nome], E.id(osso)))
        preso.append(x)
    M.acrescentar(sub, ml.Peca(*ml.juntar(*c)))
    M.acrescentar('Skin13_Mat', ml.Peca(*ml.juntar(*solto)))        # braços das costas ficam quando o tronco dá lugar à casca
    # garras dos pés
    for s, l in ((1, 'L'), (-1, 'R')):
        for x0, x1, y1 in ((.072, .046, -.165), (.106, .100, -.200), (.142, .156, -.190), (.172, .212, -.145)):
            d = unit(np.array([x1 - x0, y1 + .02, 0]))
            o = np.array([x1, y1, .040]) - d * .01
            t = ml.tubo(ml.reamostrar([o, o + d * .035 + [0, 0, .012], o + d * .068 + [0, 0, .002], o + d * .090 + [0, 0, -.026]], 6), np.array([.026, .024, .018, .012, .006, .0005]), 6)
            preso.append((t[0] * [s, 1, 1], t[1] if s > 0 else t[1][:, [0, 2, 1]], caixa(t[2][:, 0], .5 + .5 * t[2][:, 1], UV_TENT), *ml.rigido(len(t[0]), E.id(f'{l}_Toe'))))
    M.acrescentar('Skin13_Mat', ml.Peca(*ml.juntar(*preso)))
    for n in dict.fromkeys(n for n, _ in garra):
        M.acrescentar(n, ml.Peca(*ml.juntar(*[q for m, q in garra if m == n])))
    # antebraço: espinhos de gosma nos ossos de arma da Riot, que ela encolhe ao trocar de lâmina
    if 'Weapon0_MAT' in M.nomes:
        f = []
        for l, s in (('L', 1), ('R', -1)):
            cot, pun = E.bind[E.id('L_Elbow'), :3, 3], E.bind[E.id('L_Hand'), :3, 3]
            for i, (a, L) in enumerate(((.05, .25), (.13, .21), (.21, .16), (.17, .12))):
                o = cot + a * unit(pun - cot) + ([.045, .045, 0] if i < 3 else [.02, .075, 0])
                k = o + np.array([[-.035, -.03, -.01], [.035, .045, .02], [.075, .085, .05 + L * .35], [.062, .150, .04 + L * .78], [.085, .165, L * 1.05]])
                q = ml.tentaculo(k, ([0, .2, .5, .8, 1], [.050, .040, .026, .013, .0006]), 8, 11, 1, 1, semente=90 + i, ramo=.30)
                f.append((q[0] * [s, 1, 1], q[1] if s > 0 else q[1][:, [0, 2, 1]], caixa(q[2][:, 0], q[2][:, 1], UV_TENT), *ml.rigido(len(q[0]), E.id(f'{l}_Weapon0'))))
        M.acrescentar('Weapon0_MAT', ml.Peca(*ml.juntar(*f)))
    # emagrece onde a forma não muda. Mais folga no que só se vê aberto (casca) ou em golpe rápido (lâminas)
    if modelo == 'principal':               # pernas de aço e adereço da passiva: nenhum clipe mostra; um triângulo guarda a submesh
        for n in ('WeaponD_MAT', 'Passive_Mat'):
            M.F[M.nomes.index(n)] = M.F[M.nomes.index(n)][:1]
    r = {n: M.simplificar(n, e) for n, e in ((n, .0049 if n == 'Body_MAT' else .004 if n.startswith(('Weapon', 'Blob', 'Shuriken', 'Shadow')) and n != 'WeaponD_MAT' else .0038)
                                             for n in M.nomes) if n in ('Skin13_Mat', 'Body_MAT', 'Suit_MAT', 'Shuriken_Mat', 'Blob_MAT', 'Shadow_Weapons_Mat') or n.startswith(('Weapon1', 'Weapon2', 'Weapon0'))}
    print({n: f'{a}->{b}' for n, (a, b) in r.items()})
    nv = M.gravar(P.saida(rs), E)
    print(f'{modelo}: {nv} vértices, {sum(map(len, M.F))} triângulos, {len(E)} ossos')
