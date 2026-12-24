"""Pintura do simbionte na língua do LoL (skill `estilo-lol`): o preto é índigo, a luz vem de cima e é azul, como nos quadrinhos.
Massas grandes e limpas, brilho desenhado em poucas formas, branco só no que importa: olhos, aranha, dentes, garras."""
import os
import numpy as np
from PIL import Image
from comum import CENTRO, COL_ARMA, COMP_ARMA, ESCALA_UV, MODELOS, OLHO_AZ_EL, P, UV_ARMA, UV_BOCA, UV_BRACO, UV_CRANIO, UV_CORPO, UV_GARRA, UV_TENT, aranha, boca, cranio, u_para_az
from forja import formatos as fm
from corpo import CABECA, CORPO
from forja.escultura import campo, gradiente, oclusao, sulcos
from forja.esqueleto import Esqueleto
from forja.malha import Malha, reamostrar
from forja.projeto import paralelo
from forja.pintura import (degrau, desfocar, dilatar, distancia_segmentos, faixa, hexa, hsv, luz, misturar, poligono, rampa,
                           rasterizar, relevo, ruido, tela, veias)

N = 1024 if os.environ.get('FORJA_RASCUNHO') else 2048
# sombra violeta -> massa índigo -> luz azul-gelo. Nunca 0 nem 100 %: é a faixa de personagem do guia da Riot
PRETO = ([0, .16, .38, .58, .76, .90, 1], ['#0c0a16', '#141122', '#20223f', '#2d3a6d', '#4566a8', '#8db3e2', '#d3ebfb'])
OSSO = ([0, .25, .6, 1], ['#4a4f86', '#8d9cc9', '#d3deef', '#f3f7fb'])
VEIA = '#5b7cc0'
BRILHOS = (((.42, -.52, .78), .81, .94, .34), ((.30, .62, .74), .84, .95, .22), ((.95, -.10, .35), .86, .96, .16))      # janela de luz: de onde, começa, cheia, força
TRONCO = [m for m in CORPO if m.osso in ('tronco', 'Neck', 'Clavicle')]
BRACO = [m for m in CORPO if m.osso in ('Shoulder', 'Elbow')]
EIXO_BRACO = np.array([.36, -.30, -.88]) / np.linalg.norm([.36, -.30, -.88])


def gosma(eixo=None, m=0., k=1.):
    """Altura do simbionte (m): tendões ao comprido, gosma escorrida e rugas finas. eixo/m: direção do braço."""
    def f(q):
        x = q * [1, 1, .30]
        if eixo is not None:
            x = x * (1 - m) + (q - .70 * (q @ eixo)[..., None] * eixo) * m
        t = x + .020 * np.stack([ruido(q, 11, 2, 90 + i) - .5 for i in range(3)], -1)
        return k * (.0170 * ruido(t, 11, 2, 19, True) + .0022 * ruido(t, 26, 2, 7, True))
    return f


def molhar(n, h, ao, extra=0., liso=None):
    """Luz pintada (0..1). A forma grande manda; o relevo só quebra a borda do brilho. Vão escuro, crista clara."""
    g = n if liso is None else liso
    m = g + (.42 if liso is not None else 1.) * (n - g)
    m = m / np.maximum(1e-6, np.linalg.norm(m, axis=-1, keepdims=True))
    u = lambda v: np.array(v) / np.linalg.norm(v)
    fundo = degrau(h, np.percentile(h, 8), np.percentile(h, 80))
    ceu = np.clip(.5 + .5 * g[..., 2], 0, 1)                                    # luz de cima: a única regra que nunca muda
    base = .14 + .30 * ceu ** 1.3 + .10 * np.clip(m @ u((.35, -.7, .6)), 0, 1)
    brilho = sum(k * degrau(m @ u(v), a, b) for v, a, b, k in BRILHOS)
    aro = .15 * np.clip(1 - np.abs(g[..., 1]), 0, 1) ** 3 * ceu
    return (base * (.80 + .24 * fundo) + brilho * (.60 + .45 * fundo) + aro + extra) * (.42 + .58 * ao ** 1.3)


def corpo_riot(rel):
    """Pintura da Riot no canto reservado; o resto é das peças novas."""
    k = round(N * ESCALA_UV)
    r = np.zeros((N, N, 3))
    r[:k, :k] = np.asarray(Image.fromarray(fm.ler_tex(P.orig(rel))[..., :3]).resize((k, k), Image.LANCZOS), float) / 255
    return r


RAIOS = [((.075, .070, 1.86), (.7, -.4, -.3), .34, .0030), ((.060, .150, 1.87), (.8, .3, -.2), .36, .0030), ((.16, .06, 1.79), (.5, -.6, -.6), .30, .0028),
         ((.20, .20, 1.80), (.4, .4, -.8), .36, .0030), ((.09, .27, 1.72), (.3, .2, -1), .42, .0028), ((.29, .11, 1.80), (.6, -.3, -.8), .40, .0032),
         ((.33, .20, 1.77), (.4, .3, -.9), .38, .0030), ((.40, .10, 1.62), (.3, -.4, -.9), .36, .0028), ((.36, .20, 1.50), (.4, .1, -.9), .34, .0026),
         ((.47, .06, 1.34), (.4, -.3, -.9), .26, .0024), ((.22, .16, 1.46), (-.2, .2, -1), .26, .0024), ((.19, -.03, 1.40), (-.4, -.1, -1), .24, .0024),
         ((.20, .06, 1.12), (.1, -.3, -1), .30, .0024), ((.13, .20, 1.10), (.2, .1, -1), .26, .0022), ((.16, .14, .60), (.1, -.1, -1), .22, .0020), ((.12, -.06, 1.02), (.2, -.1, -1), .30, .0024), ((.14, -.02, .58), (.0, -.1, -1), .24, .0020)]


def semear(f, n, sem=1):
    """Raízes de cordão espalhadas pelo corpo, correndo ao comprido de cada membro."""
    g = np.random.default_rng(sem)
    ms = [m for m in CORPO if m.osso not in ('Toe',)]
    r = []
    for k in range(n):
        m = ms[g.integers(len(ms))]
        c, R = np.array(m.a, float), np.max(m.r)
        d = g.normal(size=3)
        p = c + d / np.linalg.norm(d) * R
        p[0] = abs(p[0])
        eixo = EIXO_BRACO if m.osso in ('Shoulder', 'Elbow') else np.array([.10 * g.normal(), .10 * g.normal(), -1.])
        r.append((p, eixo + .28 * g.normal(size=3), g.uniform(.22, .50), g.uniform(.0095, .0165)))
    return r


def pinta_corpo(pos, nor):
    """Luz calculada da escultura mais o relevo da gosma: vão escuro, crista clara, reflexo molhado quebrado."""
    q = np.stack([np.abs(pos[..., 0]), pos[..., 1], pos[..., 2]], -1).reshape(-1, 3)
    n = np.stack([np.where(pos[..., 0] < 0, -1, 1) * nor[..., 0], nor[..., 1], nor[..., 2]], -1).reshape(-1, 3)
    f = lambda x: campo(CORPO, x)
    dt, db = campo(TRONCO, q), campo(BRACO, q)
    braco = degrau(dt - db, -.01, .03)
    x, y, z = q.T
    seg = veias(f, RAIOS, semente=4)
    seg[:, 6:] *= 1.35
    dv = distancia_segmentos(q, seg)
    v = 1 - degrau(dv, .55, 1.15)
    # símbolo na frente e nas costas, medido pelo arco do tronco para envolver as costelas
    ar = np.maximum(.2 * np.arctan2(x, .09 - y), 0), np.maximum(.2 * np.arctan2(x, y - .09), 0)
    e = np.maximum(aranha(ar[0], z), aranha(ar[1], z - .03)) * (1 - degrau(dt - db, -.004, .010))
    # onde há símbolo a gosma estica e fica lisa, com o músculo aparecendo
    # cordões de gosma (a mesma linguagem dos tentáculos) + pele enrugada
    cord = veias(f, semear(f, 46), .014, .18, .05, semente=11)
    pele = gosma(EIXO_BRACO, braco[:, None], 1.)

    def altura(x):
        d = np.minimum(distancia_segmentos(x, cord, .022), 1.6)
        return pele(x) + .0100 * np.sqrt(np.clip(1 - d * d, 0, 1)) - .0030 * np.exp(-((d - 1.15) / .20) ** 2)
    m, h = relevo(altura, q, n, 1.15)
    m2 = n + (.45 * (m - n)) * e[:, None] + (m - n) * (1 - e)[:, None]
    m = m2 / np.linalg.norm(m2, axis=-1, keepdims=True)
    ao = oclusao(f, q, n, (.012, .03, .055))
    sul = sulcos(CORPO, q, .010)
    l = molhar(m, h, ao, .05 * (ruido(q, 5, 2, 12) - .5), n) * (.64 + .50 * degrau(z, .15, 1.60)) * (1 - .55 * sul) * (1 - .10 * degrau(z, 1.62, 1.80))        # degradê do pé ao ombro
    c = rampa(np.clip(l, 0, 1), *PRETO)
    sombra = np.exp(-np.clip(dv - 1, 0, None) ** 2 / 2.2) * np.isfinite(dv)     # a veia é saltada: escurece em volta
    c = c * (1 - .28 * sombra * (1 - v))[:, None]
    c = misturar(c, hexa(VEIA) * (.55 + .9 * l)[:, None], v * .62 * (1 - e) * degrau(z, .9, 1.5))      # veia azul, só onde o olho deve ir
    c = misturar(c, c * [1.12, .92, 1.10], .6 * degrau(z, 1.0, .1))                                    # pernas puxam para o violeta e recuam
    c = misturar(c, rampa(np.clip((.52 + .55 * l + .18 * (m[:, 2] - n[:, 2])) * (.45 + .55 * ao) * (1 - .45 * sul), 0, 1), *OSSO), e)
    return c.reshape(pos.shape)


OLHO = reamostrar(np.c_[OLHO_AZ_EL, 0 * OLHO_AZ_EL[:, 0]], 60)[:, :2]


def pinta_cabeca(img):
    x0, y0, x1, y1 = np.rint(UV_CRANIO * N).astype(int)
    S = 3
    H, W = y1 - y0, x1 - x0

    def grade_(h, w):
        V, U = (np.mgrid[0:h, 0:w] + .5) / np.array([h, w])[:, None, None]
        az = u_para_az(U)
        # v 0..0.62 = calota (el 88 -> boca); 0.72..1 = mandíbula (boca -> -82); entre = gengiva
        linha = boca(az)
        return V, az, np.where(V < .67, 88 - (88 - linha) * V / .62, linha - (linha + 82) * (V - .72) / .28)
    # luz na forma esculpida + relevo fino que varre da testa para a nuca
    V, az, el = grade_(H, W)
    p = cranio(az, el)
    f = lambda x: campo(CABECA, x)
    n = gradiente(f, p)
    alt = lambda q: .0060 * ruido((q - CENTRO) * [1, .22, .45] + .012 * (ruido(q, 14, 2, 3) - .5)[..., None], 20, 2, 21, True)
    m, h = relevo(alt, p, n, .5)
    l = 1.16 * molhar(m, h, oclusao(f, p, n, (.010, .025, .050)), 0., n)
    dv = distancia_segmentos(p.reshape(-1, 3), veias(f, [((.095, .06, 1.96), (.1, .4, -.8), .16, .0022)], semente=9)).reshape(p.shape[:-1])
    sobe = lambda a: np.asarray(Image.fromarray(np.float32(a)).resize((W * S, H * S), Image.BICUBIC), float)
    l, vv = sobe(l), sobe(1 - degrau(np.where(np.isfinite(dv), dv, 9), .55, 1.2))
    V, az, el = grade_(H * S, W * S)
    c = misturar(rampa(np.clip(l, 0, 1), *PRETO), hexa(VEIA), vv * .5)
    q = np.stack([az, el], -1)
    cal = V < .62
    e = poligono(q, OLHO, .8) * cal
    o = OLHO.mean(0)
    borda = poligono(q, (OLHO - o) * [1.16, 1.20] + o, 7.) * cal
    c = misturar(c, hexa('#0b0816'), .90 * borda * (1 - e))
    fio = poligono(q, (OLHO - o) * [1.20, 1.26] + o + [1, 1], 3.) * cal * (1 - poligono(q, (OLHO - o) * [1.13, 1.17] + o, 3.))
    c = tela(c, fio[..., None] * hexa('#5f7fc4') * degrau(el, 0, 30)[..., None])     # pálpebra de gosma pega luz em cima
    c = misturar(c, hexa('#07050f') * (1 + .8 * l[..., None]), e)            # órbita: o branco é uma chapa por cima, que aperta e arregala
    # lábio fino e gengiva
    lab = np.exp(-((V - .62) / .012) ** 2) + np.exp(-((V - .72) / .012) ** 2)
    frente = 1 - degrau(az, 66, 84)
    c = misturar(c, hexa('#5a1a24'), np.clip(lab, 0, 1) * frente * .55)
    g = rampa(np.clip(.5 + .8 * (ruido(np.stack([az / 30, el / 30, 0 * az], -1), 3, 3, 4) - .5) - 9 * np.abs(V - .67), 0, 1), [0, .5, 1], ['#0a0203', '#3a0c12', '#8a3038'])
    c = misturar(c, g, (np.abs(V - .67) < .043) * 1.)
    img[y0:y1, x0:x1] = c.reshape(H, S, W, S, 3).mean((1, 3))


def pinta_boca(img):
    """Faixa esquerda = dentes (marfim); direita = língua."""
    x0, y0, x1, y1 = np.rint(UV_BOCA * N).astype(int)
    h, w = y1 - y0, x1 - x0
    V, U = (np.mgrid[0:h, 0:w] + .5) / np.array([h, w])[:, None, None]
    d = rampa(np.clip(V + .18 * (ruido(np.stack([U * 90, V * 3, 0 * V], -1), 1.5, 2, 3) - .5), 0, 1), [0, .20, .42, .70, 1], ['#2a0c0c', '#6e4a38', '#c9b48e', '#efe6cf', '#fffdf6'])
    d = np.where((U > .087)[..., None], rampa((V - .04) / .92, *OSSO), d)
    d = np.where((U > .104)[..., None], rampa(np.clip(V + .10 * (ruido(np.stack([U * 9, V * 6, 0 * V], -1), 2, 2, 5) - .5), 0, 1), [0, .3, .7, 1], ['#050102', '#1f0509', '#5a141e', '#8a2a34']), d)
    a = (U - .127) / .873 * 2 * np.pi
    n = ruido(np.stack([np.cos(a), np.sin(a), V * 6], -1), 5, 3, 9)
    l = rampa(np.clip(.52 + .30 * np.sin(a) + .35 * (n - .5) - .30 * np.exp(-((np.sin(a) - 1) / .05) ** 2) + .1 * V, 0, 1),
              [0, .35, .65, 1], ['#24060a', '#7d2430', '#c65560', '#ffd9d6'])
    img[y0:y1, x0:x1] = np.where((U < .122)[..., None], d, l)


def tira_gosma(h, w, comprimento=.9, raio=.055, ponta=.90, fio=0., semente=0, veias_=.25, fibra=0., tom=1., garra=OSSO, passa=.13):
    """Faixa enrolável de gosma (u = volta, v = comprimento): tendões torcidos, veia clara e ponta de garra."""
    V, U = (np.mgrid[0:h, 0:w] + .5) / np.array([h, w])[:, None, None]
    a = 2 * np.pi * U
    n = np.stack([np.cos(a), -np.sin(a), 0 * a], -1)
    p = np.stack([raio * np.cos(a), -raio * np.sin(a), 1 - comprimento * V + 3.7 * semente], -1)

    def alt(q):                         # torce o relevo junto com o tronco
        g = 7. * q[..., 2]
        t = np.stack([q[..., 0] * np.cos(g) - q[..., 1] * np.sin(g), q[..., 0] * np.sin(g) + q[..., 1] * np.cos(g), q[..., 2] * .22], -1)
        return raio * (.19 * ruido(t, 1.0 / raio, 2, 6, True) + .02 * ruido(t * [1, 1, 2.2], 2.2 / raio, 2, 8, True) + (.10 * degrau(ruido(t * [1, 1, 1.6], 2.0 / raio, 2, 15, True), .55, .9) if fio else 0)
                       + fibra * ruido(t * [1, 1, .55], 2.6 / raio, 2, 21, True))
    m, x = relevo(alt, p, n, 1.)
    # de cima a câmera vê o lado de sin(a) > 0: luz pintada ali
    cima = np.abs(np.sin(a)) if fio else np.sin(a)          # lâmina: as duas faces pegam luz
    m = np.stack([m[..., 0] * 1.2, m[..., 1] * (-1 if fio else 1), .75 * cima + m[..., 2] * 1.2], -1)
    m /= np.linalg.norm(m, axis=-1, keepdims=True)
    liso = np.stack([np.cos(a) * .6, -np.abs(np.cos(a)) * .3, .8 * cima], -1)
    liso /= np.linalg.norm(liso, axis=-1, keepdims=True)
    c = rampa(np.clip(molhar(m, x, np.ones_like(U), 0., liso) * tom, 0, 1), *PRETO)
    veia = 1 - degrau(np.abs(ruido(np.stack([np.cos(a) * .05, np.sin(a) * .05, V * .5], -1), 13, 3, 31) - .5), .004, .016)
    c = misturar(c, hexa(VEIA), veia * veias_ * degrau(V, .04, .2) * (1 - degrau(V, .75, .9)))
    if fio:                             # os dois gumes (u = 0 e u = .5) pegam luz: lê como lâmina de longe
        g = np.exp(-(np.minimum(np.abs((U + .25) % .5 - .25), 1) / .022) ** 2) * degrau(V + .35 * (ruido(p, 5, 3, 12) - .5), .10, .55)
        c = misturar(c, rampa(np.clip(.45 + .6 * V, 0, 1), *OSSO), g * fio)
    x = degrau(V + .06 * (ruido(p, 14, 2, 9) - .5), ponta - .54 * passa, min(1, ponta + .46 * passa))
    return misturar(c, rampa(np.clip(.55 + .5 * luz(c) , 0, 1), *garra), x * .85)


def pinta_tentaculo(img):
    x0, y0, x1, y1 = np.rint(UV_TENT * N).astype(int)
    img[y0:y1, x0:x1] = tira_gosma(y1 - y0, x1 - x0, garra=([0, 1], [VEIA, '#a9c3e8']))        # fios e garras pequenas: ponta azul, não pontinho branco
    x0, y0, x1, y1 = np.rint(UV_GARRA * N).astype(int)     # unhas: uma massa limpa que acende da base à ponta
    t = np.linspace(0, 1, x1 - x0)
    img[y0 - 2:y1 + 2, x0:x1] = rampa(t, [0, .16, .40, .75, 1], ['#131b3a', '#33509a', '#6f9ad8', '#a9cdf2', '#d6ebfb'])
    x0, y0, x1, y1 = np.rint(UV_BRACO * N).astype(int)
    img[y0:y1, x0:x1] = tira_gosma(y1 - y0, x1 - x0, .92, .10, .80, semente=2, veias_=0., fibra=.013, tom=.72, passa=.36, garra=([0, .5, 1], ['#33509a', '#6f9ad8', '#d6ebfb']))        # um degrau abaixo do corpo; a luz cresce para a ponta e repete o acento na silhueta, como a Riot faz em Kayn e Bel'Veth


def corpo(modelo):
    E = Esqueleto(P.novo(P.rel(modelo, 'skl')))
    M = Malha(P.novo(P.rel(modelo, 'skn')), E)
    tx = P.cfg['modelo'][modelo]['texturas']
    img = corpo_riot(tx['*'])
    usa = [i for i, n in enumerate(M.nomes) if n not in tx]
    F = np.concatenate([M.F[i] for i in usa])
    dono = np.concatenate([np.full(len(M.F[i]), i) for i in usa])
    dom = M.dominante()
    A, t = rasterizar(M.uv, F, np.c_[M.p, M.n], N, .6)
    cheio = t >= 0
    A = dilatar(A, cheio, 6)
    pos, nor = A[..., :3], A[..., 3:]
    pos = np.stack([np.abs(pos[..., 0]), pos[..., 1], pos[..., 2]], -1)          # UV espelhada: pinta simétrico
    sub = np.where(cheio, dono[t], -1)
    d1 = np.where(cheio, dom[F[t, 0]], -1)
    h, s, v = hsv(img)
    l = luz(img)
    nome = lambda *q: np.isin(sub, [i for i, n in enumerate(M.nomes) if n in q])
    host, shur = nome('Head_MAT', 'Body_MAT'), nome('Shuriken_Mat')
    if modelo == 'sombra':                      # a sombra guarda tudo em Skin13_Mat
        shur = np.isin(d1, E.ids('Shuriken'))
        host = np.zeros_like(shur)
    # mãos e carne sobre o hospedeiro: a luz da Riot dá os dedos, o relevo dá a gosma
    cor = np.zeros_like(img)
    n0 = nor[cheio] / np.maximum(1e-6, np.linalg.norm(nor[cheio], axis=-1, keepdims=True))
    pele = gosma(EIXO_BRACO, 1., .8)
    m_, h_ = relevo(lambda x: pele(x), pos[cheio], n0, 1.)
    cor[cheio] = rampa(np.clip(.62 * np.minimum(molhar(m_, h_, np.ones(len(h_)), 0., n0), .85) * (.35 + 1.2 * degrau(l[cheio], .02, .45)) + .30 * degrau(l[cheio], .10, .8), 0, 1), *PRETO)
    if host.any():
        # hospedeiro: pele pálida, simbionte subindo da cintura, dos braços e do pescoço
        lp = np.clip(l * 1.12, 0, 1)            # a luz é da Riot; a cor cósmica vira pele de gente, pálida e fria nas sombras
        pele = rampa(lp, [0, .15, .35, .55, .75, .92, 1], ['#100c0f', '#2f2023', '#6b4d4a', '#a37f77', '#cfada2', '#ecd7cc', '#fff6f0'])
        pele = np.where((nome('Head_MAT') & (v > .8) & (s > .45) & (pos[..., 2] < 1.99))[..., None], img, pele)
        cab = nome('Head_MAT')
        cresce = ruido(pos, 13, 4, 41, True)
        z = pos[..., 2]
        nivel = np.where(cab, degrau(z, 1.83, 1.77), np.maximum(degrau(z, 1.44, 1.22), degrau(pos[..., 0], .16, .30)))
        m = degrau(cresce + 1.05 * nivel, .86, 1.0)
        cabelo = cab & (v > .55) & (s < .30) & (z > 1.985)
        dourado = faixa(h, 20, 65, 14) * degrau(s, .25, .45)
        nova = misturar(pele, cor, np.clip(np.maximum(m, dourado), 0, 1))
        cor = np.where(host[..., None], np.where(cabelo[..., None], rampa(np.clip(l, 0, 1), [0, .45, .75, 1], ['#17181c', '#5d626c', '#b9c0ca', '#ffffff']), nova), cor)
    m = np.zeros((N, N), bool)
    x0, y0, x1, y1 = np.rint(UV_CORPO * N).astype(int)
    m[y0:y1, x0:x1] = True
    m &= cheio
    n_ = nor[m] / np.maximum(1e-6, np.linalg.norm(nor[m], axis=-1, keepdims=True))
    cor[m] = pinta_corpo(A[..., :3][m], n_)
    if modelo == 'sombra':
        cor = np.where(shur[..., None], cor, np.clip(cor * .55 + hexa('#46586f') * (.10 + .9 * luz(cor)[..., None]), 0, 1))
    img = np.where(cheio[..., None], cor, 0)
    pinta_cabeca(img)
    pinta_boca(img)
    pinta_tentaculo(img)
    for r in (UV_CRANIO, UV_BOCA, UV_TENT, UV_BRACO):
        x0, y0, x1, y1 = np.rint(r * N).astype(int)
        cheio[y0:y1, x0:x1] = True
    img = dilatar(img, cheio, 12)
    Image.fromarray(np.uint8(np.clip(img, 0, 1) * 255)).save(P.trabalho / f'textura_{modelo}.png')
    fm.gravar_tex(P.saida(tx['*'].lower()), img * 255, P.orig(tx['*'].lower()))


def armas(rel):
    """Metade de cima: tira das garras orgânicas. O resto (peças que ficaram da Riot) vira gosma pela luminância."""
    k = 1024
    img = np.asarray(Image.fromarray(fm.ler_tex(P.orig(rel))[..., :3]).resize((k, k), Image.LANCZOS), float) / 255
    l = np.clip(luz(img) * (1. if '/zed/' in rel else 2.2), 0, 1)
    Y, X = np.mgrid[0:k, 0:k] / k
    p = np.stack([X, Y, 0 * X], -1)
    m, h = relevo(lambda q: .010 * ruido(q * [1, .35, 1], 26, 3, 2, True) + .004 * ruido(q, 70, 2, 4, True), p, np.broadcast_to([0, 0, 1.], p.shape), 1., .002)
    c = rampa(np.clip(.8 * molhar(m, h, np.ones((k, k))) * (.4 + degrau(l, .05, .6)) + .45 * degrau(l, .45, 1) ** 2, 0, 1), *PRETO)
    x0, y0, x1, y1 = np.rint(UV_ARMA * k).astype(int)
    faixa_ = np.concatenate([tira_gosma(y1 - y0, len(c_), COMP_ARMA, .05, .95, .70, i + 1, veias_=.12, tom=.86) for i, c_ in enumerate(np.array_split(np.arange(x1 - x0), COL_ARMA))], 1)
    t = np.zeros((k // 2, k, 3))
    t[:] = dilatar(np.pad(faixa_, ((y0, k // 2 - y1), (x0, k - x1), (0, 0))), np.pad(np.ones((y1 - y0, x1 - x0), bool), ((y0, k // 2 - y1), (x0, k - x1))), 6)
    c[:k // 2] = t
    if '/zed/' not in rel:
        c = np.clip(c * .75 + hexa('#46586f') * .22 * luz(c)[..., None], 0, 1)
    fm.gravar_tex(P.saida(rel), np.clip(c, 0, 1) * 255, P.orig(rel))


if __name__ == '__main__':
    a = {x.lower() for m in MODELOS for x in P.cfg['modelo'][m]['texturas'].values() if 'weapons' in x}
    paralelo([(corpo, m) for m in MODELOS] + [(armas, x) for x in sorted(a)])
