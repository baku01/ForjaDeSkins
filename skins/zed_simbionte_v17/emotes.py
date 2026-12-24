"""Interações do simbionte, à mão: provocação, piada, dança e risada. Registram em `clipes.NOVOS`.

Referencial das mãos (ver forja/atuacao.py): a partir do ombro, x > 0 para fora, y < 0 para a frente, z para cima.
Ficha rápida: mD=(-.2, -.4, .1) põe a garra direita diante da boca; mE=(-.14, -.43, -.1) alcança o punho direito ali.
Piada: a fome vira lambida na própria garra, a mão do Zed não deixa, briga de mãos, mordida. No ciclo o Zed escapa,
respira e leva um tapa da própria mão, que fecha a máscara.
"""
from forja import formatos as fm, grafo
from forja.animacao import curva, pose_final
from forja.atuacao import Cena

from comum import P
from clipes import ESPREITA, NOVOS, PE_D, PE_E, CHAO_D, CHAO_E, assenta, espelho, novo, parado

# abertura da casca na piada (ciclo): abre em 90 por 26 quadros, o tapa fecha em 248 por 26
ABRE_PIADA = (90, 26, 248, 26)

# cabeça erguida, peito para fora, garra direita exibida: fim do preparo e quadro 0 do ciclo
CONVENCIDO = dict(quadril=(.02, .04, .99), giro=(2, 2, 12), coluna=(-4, -2, -10), olhar=(.04, -1, .22), inclina=6, boca=14,
                  clE=(14, -4), clD=(16, -6), mE=(.44, -.10, -.26), cE=(1, .7, .1), hE=(0, 0, -20), dE=14,
                  mD=(.30, -.36, .02), cD=(1, .5, -.2), hD=(-10, 0, -10), dD=26)

_CORPO = ('Root', 'RootUpper', 'Root_lower', 'Jaw')
_PARTES = ('Clavicle', 'Shoulder', 'Elbow', 'Hand', 'Hip', 'KneeUpper', 'KneeLower', 'Foot', 'Toe')


def eventos(b):
    """Chamada por `so_simbionte`: some com os adereços e partículas da skin espacial e abre a casca na piada."""
    grafo.trocar_submesh(b, {'Joke_Props_Mat': None, 'Boombox_Mat': None})
    for anm in ('joke_windup.anm', 'joke.anm', 'laugh.anm'):
        grafo.calar_efeitos(P, b, anm, ('Zed_Z_Joke_Goo', 'Zed_Z_Joke_Fire', 'Zed_Z_Joke_Dirt', 'Zed_Z_Joke_Orb'))
    a0, _, f0, df = ABRE_PIADA
    assert grafo.mostrar(P, b, 'joke.anm', a0, f0 + df, ('Head_MAT', 'Body_MAT'), ('Suit_MAT',))


def encosta(outro, quadros=10):
    """O fim deste clipe chega exatamente no quadro 0 do clipe seguinte (preparo -> ciclo)."""
    def f(a):
        E = a.E
        base = fm.ler_anm(P.orig(P.anims()['zed_skin13_' + outro]), E.sk)[:3]
        alvo = tuple(x[0] for x in NOVOS[outro][0](E, base).fazer().saida())
        ossos = [i for i, n in enumerate(E.nomes) if n in _CORPO or n.startswith(('Spine', 'Neck', 'Head')) or n[2:] in _PARTES
                 or n[2:].startswith(('Thumb', 'Index', 'Middle', 'Ring', 'Pinky'))]
        a.W = E.fk(*pose_final(E, *a.saida(), alvo, quadros, True, ossos))
        a.mexidos |= set(ossos)
    return f


@novo('taunt')
def taunt(E, base):
    """Ergue os punhos, esmaga o chão, arrasta as garras abrindo, sobe serpenteando, ruge e aponta: você é o próximo."""
    c = Cena(E, base)
    e = ESPREITA
    c.pose(0, **e)
    c.pose(5, quadril=(.02, .14, .80), giro=(24, 0, 12), coluna=(46, 0, -8), boca=4, mE=(.30, -.30, -.44), mD=(.30, -.30, -.42))
    c.pose(12, quadril=(.0, .10, 1.09), giro=(-10, 0, 0), coluna=(-24, 0, 0), olhar=(0, -1, .20), boca=30, clE=(34, -10), clD=(34, -10), mE=(.16, .02, .64), mD=(.16, .02, .64), cE=(1, -.2, .2), cD=(1, -.2, .2), dE=60, dD=60)
    c.pose(15, quadril=(.0, .06, 1.10), giro=(-12, 0, 0), coluna=(-28, 0, 0), mE=(.16, .12, .62), mD=(.16, .12, .62))
    c.pose(18.5, quadril=(.0, .04, .62), giro=(44, 0, 0), coluna=(50, 0, 0), olhar=(0, -1, -.15), boca=38, clE=(4, 30), clD=(4, 30), mE=(.10, -.65, -.05), mD=(.10, -.65, -.05), cE=(1, .3, .3), cD=(1, .3, .3), hE=(0, 0, 0), hD=(0, 0, 0))
    c.pose(22, quadril=(.0, .05, .58), giro=(47, 0, 0), coluna=(54, 0, 0), boca=8)
    # as garras riscam o chão abrindo, e a cabeça levanta antes do corpo: olho no inimigo
    c.pose(29, quadril=(-.07, .06, .63), giro=(40, 4, -6), coluna=(46, 6, -10), olhar=(.25, -1, .20), inclina=16, boca=20, mE=(.40, -.55, -.08), mD=(.20, -.62, -.04), dE=34, dD=34)
    c.pose(37, quadril=(.09, .06, .72), giro=(32, -5, 14), coluna=(38, -8, 14), olhar=(-.30, -1, .28), inclina=-20, boca=10, mE=(.62, -.34, -.10), mD=(.52, -.45, -.14), cE=(1, .5, .2), cD=(1, .5, .2), clE=(14, 8), clD=(20, 2))
    c.pose(46, quadril=(-.06, .08, .90), giro=(16, 4, -4), coluna=(30, 6, -8), olhar=(.20, -1, -.10), inclina=14, boca=6, mE=(.40, -.34, -.34), mD=(.46, -.30, -.28), dE=44, dD=44, clE=(6, 8), clD=(8, 6))
    c.pose(55, quadril=(.03, .0, .98), giro=(-8, 3, 10), coluna=(-28, 0, 0), olhar=(0, -1, .75), inclina=0, boca=46, clE=(16, -32), clD=(16, -32), mE=(.56, .10, -.02), mD=(.56, .10, .02), cE=(.5, 1, -.5), cD=(.5, 1, -.5), hE=(-24, 0, 0), hD=(-24, 0, 0), dE=6, dD=6)
    c.pose(61, olhar=(.34, -1, .66), inclina=14, coluna=(-24, 8, 8), boca=40, quadril=(.07, .0, .95), mE=(.58, .08, .08), mD=(.52, .12, -.10))
    c.pose(67, olhar=(-.34, -1, .60), inclina=-14, coluna=(-20, -8, -8), boca=46, quadril=(-.04, .0, .93), mE=(.52, .12, -.10), mD=(.58, .08, .08))
    # recolhe, estende a garra aberta para o inimigo e a fecha devagar no alto: vou esmagar a sua cabeça
    c.pose(73, quadril=(.0, .14, .94), giro=(4, 0, -20), coluna=(6, 0, -20), olhar=(0, -1, .05), inclina=8, boca=12, mD=(.36, .14, .16), cD=(1, .6, .2), hD=(0, 0, 0), dD=55, mE=(.40, -.30, -.30), cE=(1, .7, .2), hE=(0, 0, 0), dE=30, clD=(20, 14))
    c.pose(77, quadril=(.02, -.10, .86), giro=(8, 0, 4), coluna=(8, 0, 2), olhar=(0, -1, .34), inclina=-8, boca=32, mD=(.50, -.30, .36), cD=(1, .4, -.4), hD=(-25, 0, 0), dD=0, mE=(.50, .08, -.22), clD=(24, -18), clE=(8, 14))
    c.pose(84, quadril=(.04, -.11, .85), giro=(11, 0, 4), coluna=(12, 2, 2), olhar=(.06, -1, .40), inclina=16, boca=18, mD=(.34, -.48, .40), dD=80, hD=(10, 0, 40))
    c.pose(90, quadril=(.0, -.06, .88), giro=(16, 0, 18), coluna=(22, -2, 6), olhar=(-.06, -1, .16), inclina=-8, boca=28, mD=(.16, -.42, .02), mE=(.48, -.02, -.28), clE=(20, 0), clD=(20, 0))
    c.dosar(.62, 90).balancar(1.9, 70, 90)
    c.ergue = .13
    c.pe('L', (0, PE_E, CHAO_E), (6, PE_E, CHAO_E), (12, (.24, -.36), {'fora': 24, 'alto': .44, 'ponta': 24}), (15, (.26, -.34), {'fora': 26, 'alto': .46, 'ponta': 20}), (18.5, (.36, -.20), {'fora': 34}), (50, (.36, -.20), {'fora': 34}), (55, (.50, -.12), {'fora': 40, 'arco': .12}), (72, (.50, -.12), {'fora': 40}), (78, (.36, -.20), {'fora': 34}), (86, (.36, -.20), {'fora': 34}), (95, PE_E, CHAO_E))
    c.pe('R', (0, PE_D, CHAO_D), (6, PE_D, CHAO_D), (11, (-.36, .16), {'fora': 40}), (59, (-.36, .16), {'fora': 40}), (62, (-.38, .16), {'fora': 40, 'alto': .16, 'ponta': 20}), (65, (-.42, .16), {'fora': 40}), (71, (-.36, .16), {'fora': 40}), (77, (-.30, -.30), {'fora': 26, 'arco': .14}), (88, (-.30, -.30), {'fora': 26}), (97, PE_D, CHAO_D))
    return assenta(c).impacto(19, .04, 5).impacto(56, .01, 3, 24).impacto(77, .02, 2, 10)


@novo('joke_windup')
def joke_windup(E, base):
    """Admira a própria garra e lambe com gosto; a mão do Zed agarra o punho; cabo de guerra; o simbionte morde a mão e ganha."""
    c = Cena(E, base, vida=1.3)
    c.pose(0, **ESPREITA)
    # fome: olha a barriga, depois acha o petisco, a própria garra
    c.pose(12, quadril=(.0, .10, .92), giro=(14, 0, 10), coluna=(34, 0, -8), olhar=(.0, -1, -.70), inclina=8, boca=4, mE=(.02, -.24, -.40), cE=(1, .4, -.3), mD=(.36, -.30, -.24))
    c.pose(30, quadril=(.02, .06, .99), giro=(2, 0, 4), coluna=(2, -4, -12), olhar=(-.20, -1, .10), inclina=-16, boca=10, mD=(-.06, -.46, .28), cD=(1, .3, -.6), hD=(0, 0, 60), dD=4, mE=(.44, -.06, -.34), cE=(1, .7, .2), dE=20)
    c.pose(44, olhar=(.10, -1, .06), inclina=16, hD=(0, 0, -60), dD=34, boca=18, quadril=(.0, .07, .97))
    # abre a bocarra para cima e mergulha na garra
    c.pose(54, coluna=(-16, 0, -10), giro=(-6, 0, 4), olhar=(0, -1, .75), inclina=0, boca=46, quadril=(.0, .12, 1.03), mD=(.0, -.46, .22), hD=(0, 0, 0), dD=6, clE=(20, -10), clD=(22, -12))
    c.pose(61, coluna=(30, 0, -12), giro=(16, 0, 8), olhar=(-.10, -1, -.62), inclina=-18, boca=40, quadril=(.0, -.02, .90), mD=(-.18, -.46, .24), clE=(10, 4), clD=(10, 4))
    # a língua sobe pela garra, devagar, e a garra desce
    c.pose(80, coluna=(2, 0, -6), giro=(2, 0, 6), olhar=(.04, -1, .46), inclina=12, boca=30, quadril=(.0, .03, 1.0), mD=(-.16, -.48, .04), hD=(30, 0, 0))
    c.pose(86, olhar=(.30, -1, .40), inclina=22, boca=4, coluna=(-4, 4, 0), mD=(-.08, -.48, .08))
    c.pose(90, olhar=(-.24, -1, .40), inclina=-20, boca=10, coluna=(-4, -4, -10))
    c.pose(96, olhar=(-.28, -1, -.45), inclina=20, boca=42, coluna=(28, -4, -4), giro=(14, 0, 14), quadril=(-.03, -.01, .91), mD=(-.20, -.46, .28), hD=(-20, 0, 0))
    c.pose(114, olhar=(.22, -1, .50), inclina=-20, boca=34, coluna=(-6, 4, -12), giro=(0, 0, 6), quadril=(.03, .05, 1.01), mD=(-.14, -.48, .06), hD=(30, 0, 0), mE=(.52, -.02, -.20), dE=44)
    c.pose(118, mE=(.62, .10, .14), cE=(1, .6, 0), dE=2, clE=(24, -6), inclina=-6)
    # a mão esquerda é do Zed: agarra o punho
    c.pose(122, mE=(-.14, -.45, -.10), cE=(1, .2, -.5), hE=(0, 0, 0), dE=62, mD=(-.14, -.44, -.04), hD=(0, 0, 0), dD=4, coluna=(14, -2, -8), olhar=(.0, -1, -.05), boca=26, clE=(6, 24), inclina=0)
    c.pose(127, boca=2, quadril=(.0, .08, .95), olhar=(.10, -1, -.45), inclina=14, coluna=(20, 2, -4))
    c.pose(140, olhar=(.42, -1, -.55), inclina=22, coluna=(22, 4, 2), boca=6, mD=(-.16, -.42, -.02), quadril=(.01, .08, .96))
    # cabo de guerra
    c.pose(148, quadril=(.14, .06, .90), giro=(8, 10, 26), coluna=(14, 12, 14), olhar=(.50, -1, -.10), inclina=18, boca=24, mE=(.32, -.36, .26), mD=(-.46, -.42, .26), dD=50)
    c.pose(158, quadril=(-.14, .10, .90), giro=(8, -10, -16), coluna=(12, -12, -26), olhar=(-.50, -1, .0), inclina=-18, boca=30, mE=(-.46, -.40, .26), mD=(.30, -.34, .26))
    c.pose(169, quadril=(.17, .04, .84), giro=(14, 14, 34), coluna=(20, 14, 20), olhar=(.55, -1, -.25), inclina=20, boca=8, mE=(.46, -.30, .16), mD=(-.50, -.40, .16), clE=(18, -10))
    c.pose(179, quadril=(-.17, .12, .86), giro=(-4, -14, -26), coluna=(-14, -12, -28), olhar=(-.40, -1, .35), inclina=-20, boca=34, mE=(-.46, -.34, .16), mD=(.30, -.14, .26), clD=(30, 0))
    c.pose(190, quadril=(.02, .12, 1.04), giro=(-8, 0, 6), coluna=(-22, 0, -6), olhar=(0, -1, .60), inclina=8, boca=20, mE=(-.12, -.32, .46), mD=(-.12, -.32, .46), cE=(1, .1, 0), cD=(1, .1, 0), clE=(30, -10), clD=(30, -10))
    c.pose(201, quadril=(.04, .04, .88), giro=(20, 4, 18), coluna=(30, 4, 6), olhar=(.60, -1, -.35), inclina=24, boca=46, mE=(-.02, -.46, -.06), mD=(-.20, -.40, -.10), cE=(1, .3, -.5), cD=(1, .3, -.5), clE=(12, 8), clD=(8, 12))
    # mordida
    c.pose(212, coluna=(-18, 0, -8), giro=(-6, 0, 10), olhar=(.05, -1, .70), inclina=-12, boca=46, quadril=(.0, .12, 1.03), mE=(-.10, -.44, -.02))
    c.pose(217, coluna=(36, 6, 8), giro=(22, 0, 22), olhar=(.30, -1, -.75), inclina=20, boca=2, quadril=(.04, -.06, .84), mE=(-.14, -.42, -.02), mD=(.08, -.40, -.20), dE=2, dD=20)
    c.pose(223, olhar=(.70, -1, -.50), inclina=34, coluna=(30, 8, 22), mE=(.02, -.46, .02))
    c.pose(228, olhar=(-.40, -1, -.55), inclina=-28, coluna=(32, -8, -20), mE=(-.34, -.42, -.02), mD=(.30, -.26, -.26))
    c.pose(233, olhar=(.65, -1, -.45), inclina=30, coluna=(28, 8, 18), mE=(.0, -.46, .04))
    # larga: a mão esquerda abana de dor
    c.pose(240, olhar=(.45, -1, .05), inclina=10, coluna=(8, 2, 6), giro=(8, 0, 14), quadril=(.0, .06, .96), boca=30, mE=(.55, -.30, .02), cE=(1, .5, -.2), hE=(40, 0, 0), dE=-6, mD=(.38, -.30, -.18), dD=20, clE=(28, -4))
    for i, q in enumerate(range(244, 261, 4)):
        c.pose(q, mE=(.56, -.30, .12 if i % 2 else -.14), hE=(-40 if i % 2 else 40, 0, 0), boca=30 - 4 * i, quadril=(.0, .06, .975 if i % 2 else .955))
    # o dono do corpo, convencido
    c.pose(268, **{**CONVENCIDO, 'olhar': (.45, -1, -.20), 'mE': (.50, -.16, -.34), 'boca': 6})
    c.pose(277, **{**CONVENCIDO, 'quadril': (.02, .06, 1.02), 'coluna': (-14, 0, -10), 'olhar': (0, -1, .48), 'boca': 34, 'clE': (26, -8), 'clD': (28, -10)})
    c.pose(283, coluna=(-4, 0, -10), boca=14, quadril=(.02, .05, .97), clE=(10, 0), clD=(12, 0))
    c.pose(295, **CONVENCIDO)
    parado(c)
    c.pe('L', (0, PE_E, CHAO_E), (143, PE_E, CHAO_E), (149, (.48, -.18), {'fora': 30}), (163, (.48, -.18), {'fora': 30}), (170, (.54, -.10), {'fora': 36}),
         (184, (.54, -.10), {'fora': 36}), (193, PE_E, CHAO_E))
    c.pe('R', (0, PE_D, CHAO_D), (152, PE_D, CHAO_D), (159, (-.50, .22), {'fora': 40}), (173, (-.50, .22), {'fora': 40}), (180, (-.54, .28), {'fora': 46}),
         (210, (-.54, .28), {'fora': 46}), (217, PE_D, CHAO_D))
    c.ergue = .13
    c.depois(encosta('joke'))
    return c.impacto(122, .02, 3, 8).impacto(217, .04, 4).exagerar(1.2, 290).dosar(.72, 290).balancar(1.25, 40, 290)


@novo('joke', True)
def joke(E, base):
    """Ri sozinho; o Zed força para sair e abre a casca; respira aliviado, até a própria mão subir e dar o tapa que fecha; ameaça."""
    c = Cena(E, base, True, vida=1.3)
    v = CONVENCIDO
    c.pose(0, **v)
    # risadinha olhando para a câmera, admirando a garra
    for q, k in ((12, 1), (19, 0), (26, 1), (33, 0)):
        c.pose(q, quadril=(.07 if q in (12, 33) else -.05, .05, .955 if k else 1.01), giro=(2, 2, 12 if q in (12, 33) else -2), coluna=(4 if k else -10, -2, -10), clE=(8 if k else 24, -4), clD=(10 if k else 26, -6), boca=12 if k else 30, olhar=(.06, -1, .24))
    c.pose(46, olhar=(-.30, -1, .14), inclina=-14, coluna=(2, -6, -18), mD=(.14, -.46, .10), hD=(0, 0, 60), dD=6, boca=20)
    # o hospedeiro cutuca por dentro
    c.pose(56, olhar=(.45, -1, .0), inclina=24, coluna=(14, 10, 12), quadril=(.08, .06, .93), boca=4, mD=(.34, -.20, -.20), clE=(30, 0), clD=(0, 10))
    c.pose(63, olhar=(-.40, -1, -.20), inclina=-22, coluna=(20, -10, -22), quadril=(-.07, .08, .91), boca=30, clE=(0, 10), clD=(30, 0), mE=(.30, -.34, -.14))
    c.pose(74, olhar=(.20, -1, -.55), inclina=12, coluna=(40, 4, -6), quadril=(.02, .10, .84), mE=(-.08, -.40, .12), mD=(-.08, -.40, .14), cE=(1, .1, -.5), cD=(1, .1, -.5), dE=40, dD=40, boca=40, clE=(16, 16), clD=(16, 16))
    c.pose(83, olhar=(-.20, -1, -.55), inclina=-14, coluna=(44, -4, -14), quadril=(.0, .12, .80), boca=10)
    c.pose(92, olhar=(0, -1, -.70), inclina=0, coluna=(54, 0, -8), giro=(22, 0, 12), quadril=(.02, .13, .76), boca=2)
    # abre: rasga para os lados e puxa ar
    c.pose(102, olhar=(0, -1, .60), coluna=(-24, 0, -6), giro=(-6, 0, 10), quadril=(.0, .0, 1.04), mE=(.52, -.14, .24), mD=(.52, -.14, .26), cE=(1, .6, -.3), cD=(1, .6, -.3), hE=(-20, 0, 0), hD=(-20, 0, 0), dE=4, dD=4, boca=30, clE=(26, -24), clD=(26, -24))
    c.pose(115, olhar=(.06, -1, .50), coluna=(-28, 2, -6), mE=(.58, -.02, .10), mD=(.58, -.02, .14), boca=24, quadril=(.01, .0, 1.05))
    # mãos nos joelhos, fôlego
    c.pose(130, olhar=(.0, -1, -.20), coluna=(36, 0, -6), giro=(18, 0, 8), quadril=(.0, .10, .86), mE=(.10, -.34, -.46), mD=(.10, -.32, -.44), cE=(1, .2, .2), cD=(1, .2, .2), hE=(0, 0, 0), hD=(0, 0, 0), dE=34, dD=34, boca=20, clE=(14, 4), clD=(14, 4))
    c.pose(138, coluna=(30, 0, -6), clE=(22, 0), clD=(22, 0), boca=6, quadril=(.0, .10, .89))
    c.pose(146, coluna=(38, 0, -6), clE=(10, 6), clD=(10, 6), boca=18, quadril=(.0, .10, .85))
    # ergue o rosto, aliviado, e limpa a gosma do ombro
    c.pose(160, olhar=(.05, -1, .30), inclina=8, coluna=(6, 0, -8), giro=(4, 0, 12), quadril=(.02, .04, 1.0), mE=(.36, -.14, -.40), mD=(.34, -.18, -.38), dE=14, dD=14, boca=12, clE=(2, 0), clD=(2, 0))
    c.pose(170, olhar=(.45, -1, -.30), inclina=16, coluna=(10, 4, 14), mD=(-.30, -.28, .02), cD=(1, .2, -.5), hD=(20, 0, 0), dD=18, boca=6)
    c.pose(176, olhar=(.40, -1, -.25), mD=(.34, -.40, -.10), hD=(-30, 0, 0), dD=4, coluna=(8, 0, -4))
    c.pose(182, mD=(-.28, -.28, .02), hD=(20, 0, 0), coluna=(10, 4, 12))
    c.pose(188, mD=(.42, -.36, -.14), hD=(-30, 0, 0), coluna=(6, -2, -8), olhar=(-.10, -1, .05), inclina=-6)
    # espreguiça, livre
    c.pose(204, olhar=(.0, -1, .42), inclina=12, coluna=(-18, 6, -4), quadril=(.07, .0, 1.09), mE=(.26, .04, .56), mD=(.22, .06, .50), cE=(1, .2, 0), cD=(1, .2, 0), hD=(0, 0, 0), dE=30, dD=30, boca=36, clE=(30, -6), clD=(30, -6))
    c.pose(214, inclina=-10, coluna=(-20, -6, -6), quadril=(-.06, .0, 1.09), boca=30)
    # a mão direita sobe sozinha; ele percebe tarde
    c.pose(224, olhar=(-.55, -1, .20), inclina=-10, coluna=(-4, -2, -18), quadril=(.02, .06, .98), mE=(.40, -.20, -.30), cE=(1, .7, .2), dE=18, mD=(.20, -.46, .18), cD=(1, .4, -.4), dD=2, boca=10, clE=(6, 0), clD=(20, -10))
    c.pose(232, olhar=(-.30, -1, .16), inclina=14, mD=(.14, -.50, .20), boca=24, coluna=(-10, 4, -16))
    c.pose(237, olhar=(-.48, -1, .14), inclina=-14, coluna=(-12, -6, -18), mE=(.30, -.40, -.06), dE=4)
    c.pose(244, olhar=(-.35, -1, .24), inclina=0, coluna=(-18, -4, -34), giro=(-4, 0, -4), mD=(.52, -.24, .26), cD=(1, .6, 0), hD=(-40, 0, 0), boca=34, quadril=(.0, .08, 1.01))
    # tapa: a máscara fecha
    c.pose(249, olhar=(.45, -1, .30), inclina=26, coluna=(-8, 8, 14), giro=(4, 0, 22), mD=(-.22, -.36, .26), cD=(1, .1, -.4), hD=(20, 0, 0), dD=8, boca=2, quadril=(.07, .10, .93), mE=(.52, -.06, .0), clE=(26, -10))
    c.pose(256, olhar=(.55, -1, .05), inclina=20, coluna=(14, 10, 16), quadril=(.09, .12, .88), boca=16)
    c.pose(265, olhar=(-.10, -1, -.45), inclina=-18, coluna=(36, -6, -4), giro=(16, 0, 8), quadril=(-.03, .10, .86), mD=(.22, -.34, -.24), mE=(.24, -.34, -.26), dE=30, dD=30, clE=(8, 8), clD=(8, 8), boca=8)
    # o simbionte volta: estala o pescoço dos dois lados
    c.pose(277, olhar=(0, -1, -.30), inclina=0, coluna=(30, 0, -10), quadril=(.0, .09, .88), boca=4)
    c.pose(284, olhar=(.10, -1, .10), inclina=34, coluna=(12, 4, -10), quadril=(.02, .07, .94), mE=(.48, -.10, -.34), mD=(.48, -.14, -.32), cE=(1, .7, .2), cD=(1, .7, .2), clE=(20, 4), clD=(4, 4))
    c.pose(289, inclina=30, boca=14)
    c.pose(294, olhar=(-.10, -1, .10), inclina=-34, coluna=(12, -4, -10), clE=(4, 4), clD=(20, 4), boca=4)
    c.pose(300, inclina=-28, boca=16)
    # ameaça: aponta, passa a garra no pescoço, sorri
    c.pose(311, olhar=(0, -1, .10), inclina=6, coluna=(14, 0, 12), giro=(14, 0, 20), quadril=(.02, -.06, .88), mD=(-.02, -.62, .24), cD=(1, .3, -.2), hD=(-20, 0, 0), dD=2, mE=(.46, .06, -.24), dE=36, boca=26, clD=(10, -18), clE=(14, 8))
    c.pose(322, olhar=(.20, -1, .30), inclina=-12, coluna=(0, -4, 8), giro=(4, 0, 16), mD=(-.48, -.36, .24), cD=(1, -.1, .3), hD=(0, 30, 0), dD=4, boca=6, quadril=(.04, .0, .95))
    c.pose(328, olhar=(-.30, -1, .24), inclina=22, coluna=(-6, 8, -20), giro=(0, 0, 4), mD=(.46, -.40, .22), hD=(0, -30, 0), boca=30, quadril=(-.03, .0, .96))
    c.pose(340, olhar=(.0, -1, .34), inclina=10, coluna=(-12, 2, -14), mD=(.56, -.24, .08), boca=38, quadril=(.0, .04, 1.0), clE=(22, -8), clD=(24, -8))
    for q, k in ((348, 1), (355, 0), (362, 1), (370, 0)):
        c.pose(q, quadril=(.07 if q in (348, 370) else -.05, .05, .955 if k else 1.01), giro=(2, 2, 14 if q in (348, 370) else 0), coluna=(8 if k else -10, 0, -10), clE=(6 if k else 24, -4), clD=(8 if k else 26, -4), boca=10 if k else 32)
    c.pose(381, **{**v, 'olhar': (.20, -1, .14), 'inclina': -4})
    parado(c)
    c.dosar(.70).balancar(1.6, 75)
    c.ergue = .13
    larg = (.42, -.20)
    c.pe('L', (0, PE_E, CHAO_E), (51, PE_E, CHAO_E), (57, (.52, -.24), {'fora': 34, 'arco': .14}), (66, (.52, -.24), {'fora': 34}), (72, PE_E, CHAO_E), (96, PE_E, CHAO_E), (103, larg, {'fora': 26}), (150, larg, {'fora': 26}), (160, (.26, -.22), {'fora': 22}),
         (198, (.26, -.22), {'fora': 22}), (205, (.26, -.22), {'fora': 22, 'ponta': 26}), (215, (.26, -.22), {'fora': 22, 'ponta': 26}), (221, (.26, -.22), {'fora': 22}), (247, (.26, -.22), {'fora': 22}), (252, (.56, -.08), {'fora': 44, 'arco': .16}), (268, (.56, -.08), {'fora': 44}), (277, PE_E, CHAO_E))
    c.pe('R', (0, PE_D, CHAO_D), (58, PE_D, CHAO_D), (64, (-.50, .34), {'fora': 50, 'arco': .14}), (76, (-.50, .34), {'fora': 50}), (83, PE_D, CHAO_D), (100, PE_D, CHAO_D), (108, (-.42, .20), {'fora': 38}), (150, (-.42, .20), {'fora': 38}), (164, (-.28, .10), {'fora': 34}),
         (199, (-.28, .10), {'fora': 34}), (206, (-.28, .10), {'fora': 34, 'ponta': 26}), (215, (-.28, .10), {'fora': 34, 'ponta': 26}), (222, (-.28, .10), {'fora': 34}), (253, (-.28, .10), {'fora': 34}), (259, (-.16, .22), {'fora': 40, 'arco': .10}), (270, (-.16, .22), {'fora': 40}), (280, (-.40, .20), {'fora': 40}),
         (305, (-.40, .20), {'fora': 40}), (311, (-.30, -.40), {'fora': 26, 'arco': .22}), (342, (-.30, -.40), {'fora': 26}), (352, PE_D, CHAO_D))
    return c.impacto(249, .03, 5, 10).impacto(311, .02, 2, 9)


# ------------------------------------------------------------------ dança: 8 tempos de 15 quadros. O hospedeiro de traje preto, convencido, dançando na rua: ginga com arminha de dedo, quadril para a frente, giro num
# pé só, a queda agachada do Aranha (os quatro das costas cravam junto, como patas) e o gesto de lançar a teia. Até aqui os dois pés ficavam 4 segundos no mesmo lugar e só o tronco dobrava: "dura e travada".
# Medido em 170 danças da Riot (`./f arcos`): coxa varre 59 graus, joelho 73 e estica inteiro, quadril viaja 35% da altura por segundo e gira; o tronco, 46 (o nosso varria 95).

_ARMA = dict(mD=(.12, -.55, .08), cD=(1, .35, -.3), hD=(0, 0, 0), dD=6, mE=(.34, .10, -.30), cE=(.5, 1, .1), hE=(0, 0, 0), dE=34)
_GINGA = (  # um tempo: o peso cai na perna esquerda, o quadril estala para fora, os ombros vão ao contrário e a arminha direita dispara; o seguinte é o espelho
    (0, dict(quadril=(.15, .0, 1.03), giro=(0, -14, -18), coluna=(-6, 17, 30), olhar=(-.22, -1, .08), inclina=-14, boca=12, clE=(4, -14), clD=(16, 22), **_ARMA)),
    (4, dict(quadril=(.16, .01, 1.02), giro=(1, -15, -20), coluna=(-8, 18, 32), olhar=(-.24, -1, .12), inclina=-17, boca=16, mD=(.13, -.52, .15), clD=(20, 16))),          # coice da arminha
    (9.5, dict(quadril=(.02, .04, .94), giro=(6, 0, 0), coluna=(2, 0, 2), olhar=(.0, -1, .04), inclina=0, boca=8, mD=(.26, -.32, -.10), mE=(.26, -.32, -.16), cE=(1, .7, .1), clE=(8, 6), clD=(8, 4), dE=22, dD=20)),
)
_VOLTA = [(58, 0), (63, 14), (67.5, -24), (75, -196), (82, -326), (88, -360)]                # o giro: enrola para um lado, chicoteia para o outro
_CHEGA = 97                                                                                  # a queda do Aranha


def volta_da_danca(n):
    return curva(n, [(0, 0), *_VOLTA, (n - 1, -360)])


def gesto(a, l, peso, fecha):
    """Dedo por dedo, por cima da mão já posta: fecha = {'Index': graus...}, peso 0..1 por quadro."""
    from forja.esqueleto import unit
    import numpy as np
    E, s = a.E, 1 if l == 'L' else -1
    for nome, g in fecha.items():
        for k in (1, 2):
            i, f = E.id(f'{l}_{nome}{k}'), E.id(f'{l}_{nome}2')
            d = unit(E.bind[E.id(f'{l}_{nome}2'), :3, 3] - E.bind[E.id(f'{l}_{nome}1'), :3, 3])
            a.girar_local(i, unit(np.cross(d, unit(np.array([-s, .0, -.25])))), g * peso)


@novo('dance', True)
def dance(E, base):
    """Ginga e arminha (0 a 30), a batida de quadril e a mão no cabelo (30 a 58), giro num pé só (60 a 88), queda do Aranha (97), teia (112) e volta à ginga."""
    c = Cena(E, base, True, vida=.7, arrasto=1.1, atraso={'cabeca': .8, 'bracoE': .6})
    c.ergue = .12
    for k in (0, 1):
        for q, p in _GINGA:
            c.pose(q + 15 * k, **(espelho(p) if k else p))
    # quadril: recua, bate e segura; os cotovelos puxam para trás na batida. A mão sobe e joga o cabelo
    c.pose(32, quadril=(.02, .11, .93), giro=(17, -4, 6), coluna=(4, 4, -4), olhar=(.05, -1, .06), inclina=4, boca=8, mE=(.22, -.48, -.06), mD=(.22, -.48, -.06), cE=(1, .5, .1), cD=(1, .5, .1), dE=20, dD=20, clE=(6, 14), clD=(6, 14))
    c.pose(40.5, quadril=(-.03, -.19, 1.01), giro=(-20, 7, -6), coluna=(6, -9, 6), olhar=(-.10, -1, .26), inclina=-8, boca=30, mE=(.36, .08, -.34), mD=(.36, .08, -.34), cE=(.3, 1, .1), cD=(.3, 1, .1), dE=56, dD=56, clE=(10, -20), clD=(10, -20))
    c.pose(44, quadril=(-.04, -.17, 1.0), giro=(-17, 8, -6), coluna=(3, -10, 5), inclina=-10)
    c.pose(52, quadril=(-.15, .02, 1.0), giro=(-2, 14, 14), coluna=(-6, -16, -20), olhar=(.26, -1, .20), inclina=20, boca=14, mD=(.10, -.20, .36), cD=(1, -.2, .5), hD=(-20, 0, 0), dD=10, clD=(26, 0), mE=(.40, -.06, -.40), cE=(1, .8, .2), dE=20, clE=(2, 0))
    c.pose(56.5, quadril=(-.10, .03, .95), giro=(2, 10, 6), coluna=(-12, -10, -12), olhar=(-.10, -1, .42), inclina=-14, boca=24, mD=(.30, .10, .34), hD=(-34, 0, 0), dD=-4)
    # enrola, gira em cima do pé direito, abre
    c.pose(63, quadril=(.02, .03, .86), giro=(10, -4, 16), coluna=(8, 4, 30), olhar=(-.30, -1, .05), inclina=0, boca=4, mE=(.52, .06, .0), cE=(.7, 1, .1), mD=(.0, -.44, .04), cD=(1, .3, -.2), dD=30, dE=10, hD=(0, 0, 0), clD=(6, 18), clE=(8, -14))
    c.pose(69.5, quadril=(-.05, .0, 1.07), giro=(-2, 4, -12), coluna=(-6, -4, -22), olhar=(-.50, -1, .10), inclina=-6, boca=14, mE=(.02, -.38, .10), mD=(.06, -.36, .02), cE=(1, .2, -.2), cD=(1, .2, -.2), dE=44, dD=44, clE=(12, 12), clD=(12, 12))
    c.pose(80, quadril=(-.05, .0, 1.09), giro=(-4, 4, -6), coluna=(-10, -4, -14), olhar=(-.36, -1, .16), boca=22, mE=(.10, -.36, .16), mD=(.10, -.36, .10))
    c.pose(89.5, quadril=(-.02, -.02, 1.14), giro=(-10, -6, 6), coluna=(-20, 6, 8), olhar=(.0, -1, .36), inclina=8, boca=42, mE=(.52, .06, .34), mD=(.44, .10, .44), cE=(.6, 1, -.2), cD=(.6, 1, -.2), hE=(-20, 0, 0), hD=(-20, 0, 0), dE=-6, dD=-6, clE=(26, -24), clD=(26, -24))
    # a queda: uma perna dobrada, a outra riscada para o lado, uma garra no chão e o outro braço armado atrás
    c.pose(_CHEGA, quadril=(-.12, .10, .47), giro=(30, 7, -8), coluna=(16, 6, -14), olhar=(.16, -1, .14), inclina=10, boca=26, mE=(.16, -.44, -.42), cE=(1, .3, .3), hE=(-40, 0, 0), dE=4, mD=(.46, .34, .34), cD=(.5, 1, -.3), hD=(-10, 0, 0), dD=24, clE=(4, 22), clD=(22, -30))
    c.pose(103, quadril=(-.10, .10, .50), giro=(28, 7, -6), coluna=(13, 6, -11), olhar=(-.22, -1, .20), inclina=-12, boca=12, mD=(.44, .36, .40))
    # sobe chicoteando o braço: a teia
    c.pose(107.5, quadril=(.0, .10, .82), giro=(12, 0, -12), coluna=(6, 0, -20), olhar=(-.10, -1, .12), inclina=-4, boca=18, mE=(.44, -.10, -.32), cE=(1, .8, .1), hE=(0, 0, 0), dE=26, mD=(.34, .12, .30), clD=(20, -14), clE=(6, -4))
    c.pose(112.5, quadril=(.10, -.08, .97), giro=(6, -8, -2), coluna=(4, 10, 26), olhar=(-.06, -1, .16), inclina=-8, boca=34, mD=(.02, -.62, .16), cD=(1, .1, -.2), hD=(-30, 0, 0), dD=0, clD=(18, 30), mE=(.36, .14, -.26), cE=(.5, 1, .1), dE=34, clE=(4, -16))
    # pés. Ginga: um planta, o outro pontua com a ponta e vem para baixo do corpo; no giro o direito é o eixo e o esquerdo encosta no joelho
    fe, fd = {'fora': 16}, {'fora': 20}
    toca = {'ponta': 34, 'fora': 34}
    c.pe('L', (0, (.17, -.06), fe), (9, (.17, -.06), {'fora': 16, 'ponta': 16}), (15, (.36, -.18), toca), (19, (.36, -.18), toca), (28, (.22, -.04), {'fora': 22, 'arco': .08}), (43, (.22, -.04), {'fora': 22}), (51, (.30, -.10), {'fora': 34, 'ponta': 34, 'arco': .05}),
         (55, (.30, -.10), {'fora': 34, 'ponta': 34}), (62, (.30, .18), {'fora': 34, 'ponta': 24, 'arco': .06}), (65, (.30, .18), {'fora': 34, 'ponta': 34}), (72, (.12, -.20), {'alto': .46, 'ponta': 48}), (83, (.09, -.20), {'alto': .54, 'ponta': 50}), (89.5, (.32, .02), {'alto': .32, 'ponta': 40}),
         (_CHEGA - .5, (.74, -.02), {'fora': 40}), (103, (.74, -.02), {'fora': 40}), (112, (.17, -.06), {'fora': 16, 'arco': .08}))
    c.pe('R', (0, (-.36, -.18), toca), (4, (-.36, -.18), toca), (13, (-.17, -.06), {'fora': 16, 'arco': .08}), (24, (-.17, -.06), {'fora': 16, 'ponta': 14}), (31, (-.22, .02), {'fora': 24, 'arco': .06}), (54, (-.22, .02), {'fora': 24}),
         (61, (-.05, .0), {'fora': 14, 'arco': .06}), (66, (-.05, .0), {'fora': 14, 'ponta': 22, 'desliza': True}), (84, (-.05, .0), {'fora': 14, 'ponta': 24, 'desliza': True}), (90, (-.14, .04), {'alto': .16, 'ponta': 46}), (_CHEGA - .5, (-.26, -.04), {'fora': 40, 'ponta': 10}), (110, (-.26, -.04), {'fora': 34, 'ponta': 10}), (118, (-.36, -.18), {'ponta': 34, 'fora': 34, 'arco': .08}))
    v = volta_da_danca(c.n)

    def fim(a):
        a.corpo_todo(graus=v, efeitos=False)
        arma = dict(Index=-10, Middle=74, Ring=80, Pinky=82, Thumb=-16)
        k = lambda *ch: curva(c.n, [(0, ch[0][1]), *ch[1:], (c.n - 1, ch[0][1])])
        gesto(a, 'R', k((0, 1), (6, 1), (11, 0), (115, 0), (118.5, .8)), arma)
        gesto(a, 'L', k((0, 0), (10, 0), (15, 1), (21, 1), (26, 0)), arma)
        gesto(a, 'R', k((0, 0), (107, 0), (111, 1), (114, 1), (118, 0)), dict(Index=-14, Pinky=-14, Middle=84, Ring=84, Thumb=-10))          # teia: indicador e mindinho esticados
    c.depois(fim)
    return c.impacto(_CHEGA, .03, 2.5, 7)


@novo('dance_leadin')
def dance_leadin(E, base):
    """Encolhe, estoura o peito para fora (a casca abre aqui) e cai no primeiro tempo."""
    c = Cena(E, base, arrasto=.7)
    c.pose(0, **ESPREITA)
    c.pose(8, quadril=(.0, .12, .80), giro=(22, 0, 8), coluna=(44, 0, -6), olhar=(0, -1, -.55), boca=2, mE=(-.04, -.30, -.14), mD=(-.04, -.32, -.10), cE=(1, .2, -.3), cD=(1, .2, -.3), dE=55, dD=55, clE=(18, 20), clD=(18, 20))
    c.pose(15, quadril=(.0, .13, .76), coluna=(50, 0, -6), olhar=(.1, -1, -.65))
    c.pose(21, quadril=(.0, .0, 1.06), giro=(-10, 0, 8), coluna=(-24, 0, 0), olhar=(0, -1, .55), boca=34, mE=(.34, .06, .60), mD=(.34, .06, .60), cE=(1, .2, .2), cD=(1, .2, .2), dE=0, dD=0, clE=(32, -28), clD=(32, -28))
    c.pose(26, quadril=(.10, .02, .88), giro=(6, -12, 16), coluna=(4, -14, 16), olhar=(.3, -1, .10), inclina=16, boca=12, mE=(.60, .08, -.20), mD=(.36, -.30, .44), clE=(6, -16), clD=(26, 4))
    c.pose(31, quadril=(-.10, .02, 1.02), giro=(-4, 10, -14), coluna=(-14, 12, -16), olhar=(-.3, -1, .30), inclina=-18, boca=24, mE=(.36, -.30, .46), mD=(.60, .08, -.20), clE=(26, 4), clD=(6, -16))
    c.pose(38, **_GINGA[0][1])
    parado(c)
    c.pe('L', (0, PE_E, CHAO_E), (15, PE_E, CHAO_E), (21, (.36, -.18), {'fora': 24}), (24, (.36, -.18), {'fora': 24}), (30, (.17, -.06), {'fora': 16}))
    c.pe('R', (0, PE_D, CHAO_D), (28, PE_D, CHAO_D), (36, (-.38, -.20), {'ponta': 34, 'fora': 34, 'arco': .14}))
    c.depois(encosta('dance', 7))
    return c.impacto(21, .02, 3, 8)


@novo('laugh')
def laugh(E, base):
    """Segura, estoura de rir com a cabeça para trás, sacode os ombros, dobra, bate na coxa, fecha a máscara e aponta."""
    c = Cena(E, base, vida=1.1, arrasto=.7)
    c.pose(0, **ESPREITA)
    # segura o riso: encolhe, ombros sobem
    c.pose(8, quadril=(.0, .10, .85), giro=(18, 0, 8), coluna=(36, 0, -6), olhar=(0, -1, -.45), boca=4, clE=(30, 10), clD=(30, 10), mE=(.06, -.30, -.30), mD=(.06, -.32, -.26), cE=(1, .3, -.1), cD=(1, .3, -.1), dE=34, dD=34)
    # explode: a casca abre junto
    c.pose(17, quadril=(.0, .0, 1.04), giro=(-10, 0, 6), coluna=(-28, 0, -4), olhar=(0, -1, 1.0), boca=46, clE=(30, -26), clD=(30, -26), mE=(.56, .04, -.02), mD=(.56, .04, .02), cE=(.6, 1, -.4), cD=(.6, 1, -.4), dE=4, dD=4)
    # HA HA HA: cada sílaba derruba os ombros e dobra o peito
    for i, q in enumerate((23, 32, 41, 50)):
        s = 1 if i % 2 else -1
        c.pose(q, quadril=(.10 * s, .05, .93), giro=(-2, -9 * s, 6 + 9 * s), coluna=(-4, 12 * s, -4 - 8 * s), olhar=(.14 * s, -1, .48), inclina=9 * s, boca=20, clE=(4, -10), clD=(4, -10), mE=(.50, -.14, -.20), mD=(.50, -.14, -.18))
        c.pose(q + 4, quadril=(.12 * s, .03, 1.04), giro=(-6, -10 * s, 6 + 11 * s), coluna=(-20 + 3 * i, 13 * s, -4 - 9 * s), olhar=(.08 * s, -1, .88 - .08 * i), boca=44, clE=(30, -20), clD=(30, -20), mE=(.56, -.04, -.02), mD=(.56, -.04, .02))
    # dobra de tanto rir, mãos na barriga
    c.pose(60, quadril=(.0, .10, .90), giro=(14, 0, 6), coluna=(16, 0, -4), olhar=(0, -1, .28), inclina=0, boca=40, clE=(10, 10), clD=(10, 10), mE=(-.02, -.30, -.28), mD=(-.02, -.32, -.24), cE=(1, .2, -.1), cD=(1, .2, -.1), dE=30, dD=30)
    c.pose(65, coluna=(26, 0, -4), quadril=(.0, .11, .86), clE=(26, 10), clD=(26, 10), boca=22)
    c.pose(69, coluna=(14, 0, -4), quadril=(.0, .10, .90), clE=(6, 10), clD=(6, 10), boca=42)
    c.pose(74, coluna=(20, -4, -18), giro=(8, -8, -10), quadril=(.12, .08, .96), mD=(.46, -.22, .24), cD=(1, .5, .2), hD=(-20, 0, 0), dD=6, boca=34, olhar=(-.3, -1, .0))
    c.pose(79, coluna=(22, 6, 12), giro=(12, -8, 16), quadril=(.14, .08, .94), mD=(.06, -.22, -.50), cD=(1, .3, .1), hD=(0, 0, 0), dD=8, boca=44, olhar=(.2, -1, .12), mE=(.44, -.16, -.20))
    c.pose(86, coluna=(18, 0, 4), quadril=(.02, .10, .86), boca=20, clE=(24, 4), clD=(24, 4), mD=(.14, -.30, -.38))
    # sobe de novo, urrando de rir
    c.pose(97, quadril=(.0, .02, 1.03), giro=(-8, 0, 8), coluna=(-24, 0, -6), olhar=(.1, -1, .85), inclina=10, boca=46, clE=(30, -22), clD=(30, -22), mE=(.58, .0, .06), mD=(.58, .0, .10), cE=(.6, 1, -.4), cD=(.6, 1, -.4), dE=8, dD=8)
    c.pose(102, coluna=(-10, 4, -6), boca=22, clE=(8, -10), clD=(8, -10), quadril=(.10, .05, .95), giro=(-4, -8, 16), inclina=-6)
    c.pose(107, coluna=(-20, -10, -6), boca=42, clE=(28, -20), clD=(28, -20), quadril=(-.12, .04, 1.03), giro=(-6, 10, -6), inclina=8)
    c.pose(112, coluna=(-4, 4, -8), boca=18, clE=(8, -6), clD=(8, -6), quadril=(.02, .04, .94), olhar=(.0, -1, .4), inclina=-6)
    # a máscara volta: a cabeça sacode enquanto fecha
    c.pose(119, olhar=(.35, -1, .10), inclina=18, coluna=(16, 6, 4), boca=26, mE=(.40, -.24, -.18), mD=(.40, -.28, -.20), cE=(1, .6, .1), cD=(1, .6, .1), dE=30, dD=30, quadril=(.03, .07, .90))
    c.pose(125, olhar=(-.30, -1, -.20), inclina=-18, coluna=(30, -6, -12), boca=8, mE=(.10, -.28, -.24), quadril=(-.02, .09, .86))
    # estalo da garra esquerda no alto (a faísca do quadro 130)
    c.pose(130, olhar=(.10, -1, .34), inclina=-8, coluna=(-10, -6, 10), giro=(0, 0, 18), boca=40, mE=(.34, -.26, .46), cE=(1, .4, -.2), dE=62, clE=(30, -10), mD=(.46, -.04, -.30), quadril=(.02, .03, 1.02))
    c.pose(137, olhar=(.20, -1, .26), coluna=(-6, -4, 12), boca=24, mE=(.36, -.28, .40), dE=50)
    # aponta e ainda ri
    c.pose(146, olhar=(0, -1, .20), inclina=10, coluna=(14, 0, 16), giro=(14, 0, 22), quadril=(.02, -.05, .90), mD=(-.02, -.62, .06), cD=(1, .3, -.4), dD=30, mE=(.48, -.02, -.26), dE=20, clE=(6, 0), boca=38)
    c.pose(151, clE=(20, -4), clD=(22, -4), boca=14, coluna=(8, 0, 14), quadril=(.02, -.04, .94))
    c.pose(156, clE=(4, 0), clD=(6, 0), boca=34, coluna=(18, 0, 14), quadril=(.02, -.05, .89), inclina=-10)
    parado(c)
    # cada gargalhada joga o peso numa perna e solta a outra do chão; no 77 a coxa direita sobe para levar o tapa
    pi = lambda q, x, y, fora: ((q - 3.5, (x, y), {'fora': fora}), (q, (x, y), {'fora': fora, 'alto': .15, 'ponta': 24}), (q + 4, (x, y), {'fora': fora}))
    c.pe('L', (0, PE_E, CHAO_E), (11, PE_E, CHAO_E), (17, (.34, -.20), {'fora': 28}), *pi(27, .34, -.20, 28), *pi(45, .34, -.20, 28), *pi(107, .34, -.20, 28), (152, (.34, -.20), {'fora': 28}), (162, PE_E, CHAO_E))
    c.pe('R', (0, PE_D, CHAO_D), (12, PE_D, CHAO_D), (20, (-.32, .12), {'fora': 34}), *pi(36, -.32, .12, 34), *pi(54, -.32, .12, 34), (69, (-.32, .12), {'fora': 34}), (76, (-.24, -.26), {'fora': 24, 'alto': .46, 'ponta': 18}), (80, (-.24, -.24), {'fora': 24, 'alto': .40, 'ponta': 26}), (87, (-.36, .10), {'fora': 38}),
         *pi(98, -.36, .10, 38), (156, (-.36, .10), {'fora': 38}), (166, PE_D, CHAO_D))
    c.dosar(.72, 150)
    c.ergue = .13
    return assenta(c).impacto(17, .02, 3, 10).impacto(79, .02, 4)
