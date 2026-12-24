"""Atuação do rosto, por clipe e por quadro. Clipe sem entrada em EXPRESSOES segue o olho automático de `olhar`.

COMO ACRESCENTAR (cada dono mexe só nas suas chaves):
    'attack1': [(0, 'atento'), (5, 'raiva'), (9, 'furia', {'ling': 1.4}), (30, 'neutro')],
(quadro, cara, ajustes): no quadro a cara JÁ está posta; a troca leva TROCA quadros e a anterior fica segurada até lá.
Quadro negativo conta do fim. Escreva o quadro do gesto: os olhos saem sozinhos ANTES_OLHO quadros antes, a boca no
quadro, a língua ATRASO_LINGUA depois. PISCA = {clipe: [quadros]} para as viradas de cabeça.

Canais: olho (altura: 1 = repouso, .1 fechado, 1.38 arregalado), raiva (graus: + canto de dentro desce, - sobe = dor/dó),
boca (graus somados à mandíbula), ling (comprimento), lsobe (curva a língua para cima, graus por junta), llado (para o
lado, + = esquerda dele), vira/acena/tomba (cabeça, graus; acena + = para baixo).
Com a máscara aberta, o Zed: palp (1 = aberta, 0 fechada), sobr (+ sobe), cenho (+ franze de raiva), labio (+ desce),
face (bochecha sobe, no riso). `olhoE`, `olhoD`, `raivaE`, `raivaD`, `palpE`, `palpD`, `sobrE`, `sobrD` separam os lados.
"""
import numpy as np
from forja.animacao import curva
from forja.esqueleto import em_torno, orto, rot

TROCA, ANTES_OLHO, ATRASO_LINGUA = 5, 3, 3

NEUTRO = dict(olho=1., raiva=0., boca=0., ling=1., lsobe=0., llado=0., vira=0., acena=0., tomba=0.,
              palp=1., sobr=0., cenho=0., labio=0., face=0.)

CARAS = {
    'neutro': {},
    'atento': dict(olho=.85, raiva=4, cenho=.2),
    'raiva': dict(olho=.50, raiva=11, ling=.9, sobr=-.6, cenho=1, palp=.8),
    'furia': dict(olho=1.30, raiva=15, ling=1.35, lsobe=6, boca=4, sobr=-.3, cenho=1, palp=1.3, labio=.8, acena=-4),
    'surpresa': dict(olho=1.38, raiva=-4, ling=.55, sobr=1, cenho=-.3, palp=1.5, labio=.5, acena=-6),
    'susto': dict(olho=1.38, raiva=-11, ling=.5, lsobe=-8, sobr=1, cenho=-1, palp=1.6, labio=1, boca=6),
    'deboche': dict(olhoE=.40, olhoD=1.05, raivaE=12, raivaD=-3, llado=9, sobrE=-.7, sobrD=1, face=.6, palpE=.5, palpD=.95, tomba=8),
    'prazer': dict(olho=.20, raiva=-7, ling=1.35, lsobe=16, palp=.15, sobr=.6, face=.5, acena=-5),
    'fome': dict(olho=.68, raiva=6, ling=1.40, lsobe=-7, palp=.7, sobr=-.3, labio=.4),
    'riso': dict(olho=.34, raiva=-5, ling=1.30, lsobe=-5, palp=.25, sobr=.7, face=1, labio=.8),
    'dor': dict(olho=.14, raiva=-13, ling=.7, palp=.05, sobr=-.3, cenho=-.8, face=.8, labio=.6, acena=6),
    'esforco': dict(olho=.32, raiva=14, ling=.6, palp=.4, sobr=-1, cenho=1, face=.5),
    'desconfia': dict(olhoE=.30, olhoD=.62, raiva=9, ling=.8, sobrE=-.8, sobrD=.3, palp=.6, tomba=-6),
    'alivio': dict(olho=.60, raiva=-9, ling=.7, palp=.45, sobr=.9, cenho=-.6, labio=.3),
    'nojo': dict(olhoE=.35, olhoD=.80, raivaE=-6, raivaD=9, lsobe=-12, llado=-8, palp=.5, sobrE=-.8, sobrD=.6, face=.7, tomba=-7),
    'cansado': dict(olho=.45, raiva=-10, ling=.9, palp=.45, sobr=.4, cenho=-.7, labio=.6, acena=5),
}


def _rir(a, b, passo=4.5):
    """Sílabas de gargalhada: a boca e os olhos batem junto com os ombros."""
    return [(float(q), 'riso', dict(olho=.20, boca=5, lsobe=-12, acena=-5) if i % 2 == 0 else dict(olho=.46, boca=-7, lsobe=3, acena=4))
            for i, q in enumerate(np.arange(a, b, passo))]


EXPRESSOES = {
    # corridas: quatro passos, uma frase (`clipes.fala`): fareja de um lado, do outro, rosna, morde. (quadros de 2 voltas; até a 1.5.0 corrida nenhuma tinha rosto)
    'run': [(0, 'atento'), (7, 'desconfia', dict(llado=10)), (21, 'fome', dict(llado=-12, lsobe=6)), (30, 'raiva'), (39, 'furia', dict(boca=0, ling=1.5)), (47, 'esforco', dict(olho=.45, ling=.8)), (-1, 'atento')],
    'run_fast': [(0, 'raiva'), (10, 'fome', dict(llado=12, olho=.8)), (24, 'raiva', dict(llado=-12)), (41, 'furia', dict(boca=0, ling=1.55)), (52, 'esforco', dict(olho=.45)), (-1, 'raiva')],
    'run_homeguard': [(0, 'raiva'), (12, 'fome', dict(llado=12, olho=.8)), (28, 'raiva', dict(llado=-12)), (47, 'furia', dict(boca=0, ling=1.55)), (59, 'esforco', dict(olho=.45)), (-1, 'raiva')],
    'haste': [(0, 'raiva'), (13, 'fome', dict(llado=12, olho=.8)), (31, 'raiva', dict(llado=-12)), (52, 'furia', dict(boca=0, ling=1.55)), (66, 'esforco', dict(olho=.45)), (-1, 'raiva')],
    # golpes básicos: o olho aperta ao armar, a boca abre na batida, rosnado no acompanhamento; cada um com a sua cara
    'attack1': [(0, 'atento'), (4, 'raiva'), (8, 'furia'), (16, 'esforco', dict(boca=-4)), (22, 'raiva', dict(boca=4, ling=1.2)), (33, 'desconfia'), (-1, 'neutro')],
    'attack2': [(0, 'desconfia'), (4, 'esforco'), (9, 'furia', dict(llado=-12)), (18, 'deboche', dict(ling=1.35, llado=14)), (32, 'prazer', dict(olho=.45, raiva=7)), (-1, 'atento')],
    'attack3': [(0, 'atento'), (4, 'esforco', dict(boca=-4, ling=.5)), (8, 'furia', dict(olho=1.38)), (19, 'furia', dict(llado=10, boca=0)), (29, 'fome'), (-1, 'neutro')],
    'attack4': [(0, 'fome'), (5, 'raiva', dict(olho=.35)), (10, 'surpresa', dict(raiva=10, boca=3)), (17, 'riso', dict(raiva=9)), (23, 'esforco', dict(boca=-6)),
                (29, 'raiva', dict(boca=5, ling=1.3)), (40, 'desconfia'), (-1, 'neutro')],
    'taunt': [(0, 'atento'), (5, 'esforco'), (12, 'furia'), (18.5, 'esforco', dict(boca=6, ling=1.3)), (27, 'desconfia', dict(llado=14, lsobe=10, ling=1.2)),
              (37, 'deboche', dict(llado=-12, raivaE=-3, raivaD=12, olhoE=1.05, olhoD=.4, tomba=-8)), (47, 'raiva'), (55, 'furia', dict(olho=1.38, ling=1.45, lsobe=-6)),
              (61, 'furia', dict(llado=16, olhoE=1.15)), (67, 'furia', dict(llado=-16, olhoD=1.15)), (73, 'raiva', dict(ling=.6)),
              (78, 'furia', dict(olho=1.25)), (84, 'deboche', dict(ling=1.3, lsobe=12)), (92, 'prazer', dict(olho=.5, raiva=8)), (-1, 'atento')],
    'joke_windup': [(0, 'atento'), (12, 'fome', dict(olho=.45, acena=8)), (30, 'surpresa', dict(ling=1.1)), (44, 'fome', dict(lsobe=4, llado=8)),
                    (54, 'fome', dict(olho=1.25, ling=1.45, lsobe=14, boca=4)), (62, 'prazer', dict(lsobe=-8)), (72, 'prazer', dict(lsobe=22, llado=12)),
                    (82, 'prazer', dict(lsobe=26, llado=-12, olho=.3)), (87, 'riso'), (91, 'prazer'), (98, 'fome', dict(olho=.35, lsobe=-10)),
                    (108, 'prazer', dict(lsobe=24, llado=-10)), (116, 'prazer', dict(lsobe=8)),
                    # a mão agarrou!
                    (123, 'surpresa', dict(boca=-10)), (131, 'desconfia', dict(olhoE=.9, olhoD=1.25, raiva=0)), (141, 'desconfia'),
                    (148, 'esforco'), (159, 'raiva', dict(ling=1.2, llado=14)), (170, 'esforco', dict(boca=-4)), (180, 'surpresa', dict(llado=-14, ling=1.1)),
                    (190, 'esforco', dict(olho=1.2, boca=6)), (201, 'furia'), (212, 'furia', dict(boca=6, ling=1.45, olho=1.38)),
                    (218, 'esforco', dict(olho=.16, ling=.35)), (228, 'raiva', dict(llado=18, ling=.8)), (233, 'raiva', dict(llado=-18, ling=.8)),
                    (241, 'dor', dict(olhoE=.15, olhoD=1.1, ling=1.3, llado=12)), (252, 'dor', dict(olhoE=.3, olhoD=.9)),
                    (264, 'deboche', dict(ling=1.2)), (277, 'riso'), (287, 'deboche'), (-1, 'deboche')],
    'joke': [(0, 'deboche'), (12, 'riso'), (19, 'riso', dict(olho=.2, boca=6)), (26, 'riso', dict(olho=.5, boca=-5)), (33, 'riso', dict(olho=.2, boca=6)),
             (46, 'prazer', dict(olhoE=.2, olhoD=.7, lsobe=20, llado=14)), (56, 'surpresa', dict(llado=-10)), (63, 'desconfia', dict(olho=1.2)),
             (74, 'esforco'), (83, 'dor'), (92, 'dor', dict(olho=.1, acena=12)),
             # o Zed escapa
             (105, 'surpresa', dict(labio=1.2, boca=5)), (117, 'alivio', dict(labio=1, boca=4)), (130, 'cansado', dict(palp=.15)), (139, 'cansado', dict(boca=-6, palp=.6)),
             (147, 'cansado', dict(boca=4, palp=.2)), (161, 'alivio'), (171, 'nojo'), (182, 'nojo', dict(palp=.35, face=1)), (192, 'raiva', dict(palp=.7, sobr=-.3)),
             (204, 'prazer', dict(palp=0, sobr=1.2, face=.8, labio=.6)), (216, 'alivio', dict(palp=.3)),
             (226, 'desconfia', dict(palp=1.1, sobr=.4)), (233, 'surpresa', dict(palp=1.6)), (238, 'raiva', dict(palp=.9, cenho=1)),
             (245, 'susto'), (250, 'dor', dict(boca=-5)), (258, 'dor', dict(palpE=0, palpD=.5, olhoE=.1, olhoD=.6, tomba=16)), (266, 'cansado'),
             # o simbionte volta
             (278, 'raiva', dict(olho=.3, ling=.5)), (285, 'desconfia', dict(tomba=12)), (295, 'deboche'), (302, 'raiva'),
             (311, 'furia'), (322, 'raiva', dict(ling=1.3, llado=16)), (329, 'deboche', dict(llado=-16, ling=1.35)), (340, 'riso', dict(raiva=8)),
             (348, 'riso', dict(olho=.2, boca=6, raiva=6)), (355, 'riso', dict(olho=.5, boca=-5)), (362, 'riso', dict(olho=.2, boca=6, raiva=6)), (370, 'riso', dict(olho=.5)),
             (381, 'deboche'), (-1, 'deboche')],
    'dance': [(0, 'deboche', dict(ling=1.2)), (10, 'prazer', dict(llado=16, tomba=10, olhoE=.2, olhoD=.65)), (17, 'deboche'), (24, 'riso', dict(llado=10)),
              (31, 'deboche', dict(olhoE=1.05, olhoD=.4, raivaE=-3, raivaD=12, llado=-9, sobrE=1, sobrD=-.7, palpE=.95, palpD=.5, tomba=-8)),
              (40, 'prazer', dict(llado=-16, tomba=-10, olhoE=.65, olhoD=.2)), (47, 'deboche', dict(llado=-10)), (54, 'riso', dict(llado=-10)),
              (61, 'atento', dict(olho=.6, ling=.8)), (68, 'furia', dict(sobr=.8, cenho=0, face=1)), (76, 'prazer'), (83, 'furia', dict(llado=12, sobr=.8, cenho=0, face=1)),
              (90, 'surpresa', dict(boca=4, ling=1.2)), (96, 'esforco', dict(olho=.14, palp=.1)), (105, 'deboche', dict(llado=14, lsobe=12)), (112, 'riso'), (-1, 'deboche', dict(ling=1.2))],
    'dance_leadin': [(0, 'atento'), (8, 'esforco'), (15, 'dor'), (21, 'surpresa', dict(ling=1.3, boca=4)), (29, 'riso'), (-1, 'deboche', dict(ling=1.2))],
    'laugh': [(0, 'atento'), (7, 'esforco', dict(face=1, ling=.5)), (13, 'desconfia', dict(face=1, raiva=-4)), (18, 'surpresa', dict(ling=1.4, face=.8, labio=1.2, boca=4)),
              *_rir(23, 57), (61, 'riso', dict(olho=.14, palp=0, raiva=-10)), (66, 'dor', dict(face=1, boca=-4)), (70, 'riso', dict(olho=.2)),
              (76, 'surpresa', dict(olhoE=.3, raivaE=-8, face=1, ling=1.2)), (80, 'riso', dict(olho=.12, palp=0, boca=6)), (87, 'cansado', dict(face=.8, ling=1.2)),
              *_rir(97, 117, 5), (119, 'dor', dict(face=.8, palp=.2)), (125, 'esforco'), (131, 'furia', dict(palp=1.3)),
              (139, 'deboche'), (146, 'raiva', dict(olhoE=1.1, ling=1.3, llado=10, face=.8)), (151, 'riso', dict(raiva=8)), (157, 'deboche', dict(llado=-12)), (-1, 'atento')],
    # habilidades e passiva: o olho aperta ao armar, arregala e a boca abre na batida; o rosto chega antes do corpo
    **{f'spell1_{d}': [(0, 'atento'), (3, 'esforco'), (7, 'furia', dict(ling=1.4)), (13, 'furia', dict(llado=12, boca=-4)), (19, 'fome'), (-1, 'neutro')] for d in (-180, -90, 0, 90, 180)},
    'spell1_toidle': [(0, 'furia'), (6, 'fome'), (12, 'desconfia'), (20, 'deboche'), (-1, 'neutro')],
    'spell1_torun': [(0, 'furia'), (8, 'raiva'), (-1, 'atento')],
    **{f'spell2_cast{m}': [(0, 'esforco'), (2, 'dor'), (6, 'furia', dict(olho=1.38, ling=1.45)), (10, 'furia', dict(llado=-12)), (14, 'raiva', dict(boca=4)), (19, 'desconfia'), (-1, 'atento')] for m in ('', '_move')},
    'spell3': [(0, 'raiva'), (2, 'esforco'), (5, 'furia', dict(ling=1.45, llado=14)), (9, 'riso', dict(raiva=9)), (13, 'raiva'), (-1, 'raiva')],
    'spell3_toidle': [(0, 'raiva'), (3, 'surpresa', dict(raiva=8)), (7, 'esforco', dict(boca=4)), (11, 'furia'), (17, 'desconfia'), (23, 'deboche'), (-1, 'neutro')],
    **{f'spell3_{c}': [(0, 'raiva'), (3, 'surpresa', dict(raiva=8)), (7, 'esforco', dict(boca=4)), (12, 'furia'), (-1, 'atento')] for c in ('torun', 'torunfast')},
    'spell4_leadin': [(0, 'raiva'), (3, 'surpresa', dict(raiva=10)), (8, 'furia'), (24, 'desconfia'), (-1, 'raiva')],
    'spell4_dash': [(0, 'esforco'), (3, 'furia', dict(olho=1.38, ling=1.45)), (6, 'esforco', dict(boca=5)), (10, 'furia', dict(llado=-14)), (16, 'riso', dict(raiva=9)), (22, 'deboche'), (-1, 'atento')],
    **{k: [(0, 'atento'), (3, 'fome'), (6, 'surpresa', dict(raiva=10)), (9, 'furia', dict(ling=1.4)), (15, 'esforco'), (20, 'furia', dict(llado=l)), (26, 'riso', dict(raiva=9)),
           (33, 'prazer', dict(olho=.45, raiva=7)), (39, 'desconfia'), (-1, 'neutro')] for k, l in (('attackpass', 14), ('attackpass2', -14), ('attackpass3', 14))},
    **{f'attackpassive{i}_to_{c}': [(0, 'furia'), (8, 'raiva'), (-1, 'atento')] for i in ('', '2', '3') for c in ('run', 'runfast')},
}
PISCA = {'taunt': [24, 44, 90], 'joke_windup': [22, 118, 136, 258], 'joke': [40, 96, 155, 198, 221, 272, 304, 376], 'dance': [32, 58], 'laugh': [164]}


def curvas(curto, n, ciclo):
    """{canal: (n,)} do clipe, ou None se ele não tem atuação escrita."""
    ch = EXPRESSOES.get(curto)
    if not ch:
        return None
    chaves = sorted(((q if q >= 0 else n + q), c, (o[0] if o else {})) for q, c, *o in ch)
    caras = []
    for q, c, o in chaves:
        f = {**NEUTRO, **CARAS[c], **o}
        for k in ('olho', 'raiva', 'palp', 'sobr'):
            f.setdefault(k + 'E', f[k])
            f.setdefault(k + 'D', f[k])
        caras.append((q, f))
    saida, t = {}, np.arange(n, dtype=float)
    for k in caras[0][1]:
        pontos = [(caras[0][0], caras[0][1][k])]
        for (qa, a), (qb, b) in zip(caras, caras[1:]):
            meio = max(qa, qb - TROCA)
            if meio > pontos[-1][0]:
                pontos.append((meio, a[k]))
            if qb > pontos[-1][0]:
                pontos.append((qb, b[k]))
        v = curva(n, pontos) if len(pontos) > 1 else np.full(n, pontos[0][1], float)
        adianta = -ATRASO_LINGUA if k in ('ling', 'lsobe', 'llado') else 0 if k == 'boca' else ANTES_OLHO
        if k.endswith('D') and k != 'lsobe':
            adianta -= 1                        # um lado se atrasa do outro
        i = t + adianta
        saida[k] = np.interp(np.mod(i, n - 1) if ciclo else i, t, v)
    pisca = np.ones(n)
    for q in PISCA.get(curto, ()):
        pisca *= 1 - .9 * np.interp(t - q, [-2, 0, 1, 5], [0, 1, 1, 0])
    for k in ('olhoE', 'olhoD', 'palpE', 'palpD'):
        saida[k] = saida[k] * pisca
    return saida


def rosto(E, a, curto, ciclo):
    """No Animador, antes da física: cabeça, mandíbula e o rosto do Zed (a língua parte da cabeça já posta)."""
    c = curvas(curto, a.n, ciclo)
    if c is None:
        return
    for osso, peso in (('Neck', .35), ('Head', .65)):
        for k, eixo in (('vira', (0, 0, 1)), ('acena', (1, 0, 0)), ('tomba', (0, 1, 0))):
            a.girar_local(E.id(osso), eixo, c[k] * peso)
    a.mandibula(c['boca'])
    frente = orto(a.W[:, E.id('Head')] @ E.inv[E.id('Head')])

    def mexe(osso, sobe, gira=None):
        i = E.id(osso)
        G = np.tile(np.eye(4), (a.n, 1, 1))
        if gira is not None:
            G = em_torno(np.stack([rot(x, g) for x, g in zip(frente[:, :, 1], gira)]), a.W[:, i, :3, 3])
        G[:, :3, 3] += frente[:, :, 2] * np.broadcast_to(sobe, a.n)[:, None]
        a._aplicar(i, G)
    for lado, s, L in (('E', 1, 'L'), ('D', -1, 'R')):
        mexe(L + '_Brow', .009 * c['sobr' + lado] - .003 * c['cenho'], s * 16 * c['cenho'])
        mexe(L + '_EyeLid', np.where(c['palp' + lado] < 1, -.011 * (1 - c['palp' + lado]), .006 * (c['palp' + lado] - 1)))
        mexe(L + '_Cheek', .008 * c['face'])
    mexe('Lip', -.007 * c['labio'])


def lingua(E, W, c):
    """Depois da física: comprimento e curva da língua, no referencial da cabeça."""
    h = E.id('Head')
    H = orto(W[:, h] @ E.inv[h])
    ids = E.ids('^Lingua_')
    raiz = W[:, ids[0], :3, 3].copy()
    for i in ids:
        W[:, i, :3, 3] = raiz + (W[:, i, :3, 3] - raiz) * c['ling'][:, None]
        W[:, i, :3, :3] *= c['ling'][:, None, None]
    for j, i in enumerate(ids[:-1]):
        p = W[:, i, :3, 3].copy()
        R = np.stack([rot(z, ld) @ rot(x, -sb) for x, z, sb, ld in zip(H[:, :, 0], H[:, :, 2], c['lsobe'] * (.4 + .2 * j), c['llado'] * (.5 + .15 * j))])
        W[:, ids[j:]] = em_torno(R, p)[:, None] @ W[:, ids[j:]]
    return W
