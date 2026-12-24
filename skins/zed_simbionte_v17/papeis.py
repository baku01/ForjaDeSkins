"""O papel de cada braço das costas em cada clipe: quem finca, quem bate, quem reage, quem descansa.

Braços: AE/AD de cima (esquerda/direita DELE), BE/BD de baixo. Chave: (quadro, ponto[, peso]); ponto None = solto.
Ponto (x para FORA do próprio braço, -y à frente, z para cima; ver `_ponto` na 03):
  (x, y, z)  no ar, girando com o clipe        ('chao', x, y)  fincado
  ('passada', x, y0, y1, alto, fase, apoio)  pata que anda, parada no chão durante o apoio
  ('L_Hand', (x, y, z))  preso a um osso       ('passo', pé, x, y0, k)  acompanha um pé   ('gira', atraso, (x, y, z))
"""

from direcao import VAR

AE, BE, AD, BD = 'Tent_AE', 'Tent_BE', 'Tent_AD', 'Tent_BD'
PAPEIS, GOLPES, FORCA = {}, {}, {}


def clipe(nome, golpes=None, forca=None, **bracos):
    PAPEIS[nome] = {globals()[k]: [(q, p, *w) for q, p, *w in v] for k, v in bracos.items()}
    GOLPES[nome] = {globals()[k]: v for k, v in (golpes or {}).items()}
    FORCA[nome] = {globals()[k]: v for k, v in (forca or {}).items()}


def chao(x, y):
    return ('chao', x, y)


# ---------------------------------------------------------------- espera e passada
# um investiga e segue a cabeça; os outros descansam em alturas diferentes (um deles com a ponta no chão)
_H = lambda *o: ('Head', o)
# parado: os de baixo são pernas (pontas cravadas, o corpo sobe e desce sobre elas); os de cima, ferrões armados e abertos, em alturas diferentes
# (até a 1.4.0 os quatro tinham a ponta presa a um ponto do MUNDO com peso .8 a 1: o corpo respirava e corria, eles não. Medido: a ponta fazia 9 a 12 % do que caudas e asas
# da Riot fazem e o peito não os levava. Agora só um finca, de apoio; os outros são levados pelo peito em `tecido.mando_do_corpo`)
# A e C: nenhum tem alvo, vão curtos e levados pelo peito. B: os quatro são pernas (pisam em diagonal: AE+BD, AD+BE), e o corpo responde a eles (`clipes.aranha`)
if VAR == 'B':
    clipe('idle1', forca=dict(AE=.4, AD=.4, BE=.4, BD=.4), AE=[(0, chao(1.30, -.50))], AD=[(0, chao(1.45, -.15))], BE=[(0, chao(1.25, .95))], BD=[(0, chao(1.35, .75))])
    for _c, _n, _v in (('run', 28, .107), ('run_fast', 30, .139), ('run_homeguard', 34, .166), ('haste', 38, .148)):
        _q = .46 * _n * _v                                      # metros que o chão anda enquanto a ponta está fincada
        _q, _ap = min(_q, 1.9), min(_q, 1.9) / (_n * _v)
        clipe(_c, forca=dict(AE=.35, AD=.35, BE=.35, BD=.35),
              AE=[(0, ('passada', 1.15, -1.30, -1.30 + _q, .75, .0, _ap))], BD=[(0, ('passada', 1.35, -.15, -.15 + _q, .60, .06, _ap))],
              AD=[(0, ('passada', 1.15, -1.30, -1.30 + _q, .75, .5, _ap))], BE=[(0, ('passada', 1.35, -.15, -.15 + _q, .60, .56, _ap))])
else:
    for _c in ('idle1', 'run', 'run_fast', 'run_homeguard', 'haste'):
        clipe(_c)

# ---------------------------------------------------------------- ataques: a garra é a estrela
# só UM age: o de cima, do lado OPOSTO à garra, brota inteiro e completa o golpe depois dela. Os outros três se recolhem (`direcao.tamanho`): até a 1.5.0
# os quatro se mexiam juntos e tapavam o corpo, e o golpe lia fraco


def ataque(nome, garra, bate, arma=(1.2, .55, 2.8), alvo=(.75, -1.85, .55), fim=(.85, -1.6, .35)):
    """garra: 'E' ou 'D' (lado da mão que bate); bate: quadro da garra."""
    o = 'D' if garra == 'E' else 'E'
    q = bate + 5
    meio = tuple(.45 * a + .55 * b + (c_ if k == 0 else 0) for k, (a, b, c_) in enumerate(zip(arma, alvo, (.45, 0, 0))))
    clipe(nome, golpes={f'A{o}': (2.5, q, q + 6, q + 18)}, forca=dict(AE=.6, AD=.6, BE=.6, BD=.6),
          **{f'A{o}': [(0, None), (3, arma), (bate + 2, meio), (q, alvo), (q + 7, fim), (q + 20, None)]})


ataque('attack1', 'D', 8)
ataque('attack2', 'E', 8)
ataque('attack3', 'D', 7, alvo=(.9, -1.75, .9), fim=(1.0, -1.5, .6))
ataque('attack4', 'D', 8, arma=(1.35, -.1, .45), alvo=(.95, -1.6, 2.0), fim=(1.1, -1.0, 2.95))        # a garra sobe: ele sobe junto

# ---------------------------------------------------------------- passiva e volta do R: a forma vem das garras das costas do Zed, junta por junta (03, `garras`); sem alvo aqui
_F = lambda x, y: chao(x, y)
for _c in ('attackpass', 'attackpass2', 'attackpass3', 'spell4_dash'):
    clipe(_c)

# saída correndo: começam ainda apontados para a frente e recolhem por fora, um depois do outro (quem os segura no começo é `solto_do_golpe`)
for _c in ('attackpassive', 'attackpassive2', 'attackpassive3'):
    for _r in ('_to_run', '_to_runfast'):
        clipe(_c + _r, forca=dict(BE=.6, BD=.6))

# ataque que corta para a corrida e volta à espera: o par de cima passa por fora e por trás, não por dentro do tronco
for _c, _q, _f in (('attack1_to_runfast', 14, 30), ('attack2_to_runfast', 26, 44), ('attack2_to_run', 18, 32), ('idle_enter', 16, 32)):
    clipe(_c, AE=[(0, None), (_q, (1.45, .9, 2.75), .8), (_f, (1.45, .9, 2.75), .8), (10 ** 4, None)], AD=[(0, None), (_q + 2, (1.6, .95, 2.55), .8), (_f, (1.6, .95, 2.55), .8), (10 ** 4, None)])

# ---------------------------------------------------------------- renascer: os quatro abrem junto com o urro
clipe('respawn', **{_n: [(0, None), (90 + _i, None), (100 + _i, _p), (114 + _i, _p), (128 + _i, None)]
                    for _i, (_n, _p) in enumerate((('AE', (1.5, .35, 3.0)), ('AD', (1.95, .45, 2.65)), ('BE', (2.4, .4, 1.75)), ('BD', (2.15, .7, 1.0))))})

# ---------------------------------------------------------------- Q: os de cima dão a gosma na mão que arma, vão atrás do tiro num arco só e descansam; os de baixo ficam fincados: são o apoio
_TIRO = dict(AE=(.70, -2.15, 1.75), AD=(1.05, -2.0, 1.45))
_PAIRA = dict(AE=(1.55, -.75, 2.15), AD=(1.65, -1.45, 1.70))         # abertos: no bote o peito está virado, e com o alvo estreito os dois se cruzavam atrás da cabeça
_FINCA = dict(BE=(1.35, .70), BD=(1.45, 1.0))
_RECOLHE = dict(AE=(.95, -.85, 2.20), AD=(1.10, -1.05, 1.90))                  # na meia-volta, tentáculo aberto varre o dobro do caminho
for _d in (-180, -90, 0, 90, 180):
    clipe(f'spell1_{_d}', golpes={n: (4.2, 9 + i, 14 + i, 25) for i, n in enumerate(('AE', 'AD'))}, forca=dict(AE=.5, AD=.5, BE=.3, BD=.3),
          **{n: [(0, ('R_Hand', (.10, -.05, .20))), (3.6 + .4 * i, ('R_Hand', (.06, -.05, .16))), (9 + i, _TIRO[n]), (14 + i, (_RECOLHE if abs(_d) == 180 else _PAIRA)[n]), (25, _PAIRA[n])] for i, n in enumerate(('AE', 'AD'))},
          **{n: [(0, chao(*p)), (25, chao(*p))] for n, p in _FINCA.items()})
clipe('spell1_toidle', forca=dict(AE=.5, AD=.5, BE=.4, BD=.4), **{n: [(0, _PAIRA[n]), (3, _PAIRA[n]), (15, None)] for n in ('AE', 'AD')}, **{n: [(0, chao(*p)), (3, chao(*p)), (15, None)] for n, p in _FINCA.items()})

# ---------------------------------------------------------------- W: agarrados à pele do peito e das costas, abrem com o corpo num gesto só, seguram abertos e voltam; os de baixo são o apoio
for _c in ('spell2_cast', 'spell2_cast_move'):
    clipe(_c, forca=dict(AE=.5, AD=.5, BE=.3, BD=.3),
          AE=[(0, ('Spine3', (.45, -.38, .25))), (4.8, (1.75, -1.05, 2.35)), (13, (1.60, -1.15, 2.15)), (24, None)],
          AD=[(0, ('Spine3', (.55, -.32, .05))), (5.4, (2.00, -.85, 1.90)), (14, (1.85, -.95, 1.75)), (25, None)],
          BE=[(0, chao(1.25, .75)), (16, chao(1.25, .75)), (25, None)], BD=[(0, chao(1.40, 1.0)), (17, chao(1.40, 1.0)), (25, None)])

# ---------------------------------------------------------------- E: os quatro viram foices. Forma escrita junta por junta em 03, virar_foice (sem alvo aqui)

# saída do E: aparam a queda junto com as mãos e soltam logo; correndo, empurram o chão para trás e já caem na passada
clipe('spell3_toidle', forca=dict(AE=.6, AD=.6, BE=.5, BD=.5),
      **{_n: [(0, None), (7, chao(_x, _y)), (12, chao(_x, _y)), (20 + _i, None)] for _i, (_n, _x, _y) in enumerate((('AE', .78, -.66), ('AD', .92, -.48), ('BE', 1.02, .30), ('BD', .95, .52)))})
for _c in ('spell3_torun', 'spell3_torunfast'):
    clipe(_c, forca=dict(AE=.5, AD=.5, BE=.4, BD=.4),
          **{_n: [(0, None), (7, chao(_x, _y)), (10, chao(_x, _y + .45)), (15, None)] for _n, _x, _y in (('AE', .78, -.62), ('AD', .90, -.48), ('BE', .98, .20), ('BD', .92, .42))})

# ---------------------------------------------------------------- R: puxam para dentro do chão; chegam antes, cravam e erguem
_R = dict(AE=(.9, -1.0), AD=(1.15, -.55), BE=(1.55, .35), BD=(1.3, .95))
clipe('spell4_leadin', **{n: [(0, None), (3 + i, ('Head', (.55, -.3, .7))), (8 + i, chao(*_R[n])), (35, chao(_R[n][0] * .65, _R[n][1] * .65))]
                          for i, n in enumerate(('AE', 'AD', 'BE', 'BD'))})

# ---------------------------------------------------------------- provocação
clipe('taunt',
      AE=[(0, None), (12, (1.0, .15, 3.2)), (15, (.9, .35, 3.25)), (18.5, chao(.65, -1.35)), (22, chao(.7, -1.35)), (40, chao(2.1, -.75)),
          (48, (2.3, .35, 2.95)), (56, (2.35, .4, 2.85)), (60, (1.0, -1.6, 2.2)), (66, (2.0, .2, 3.0)), (76, (.6, -1.9, 2.1)), (80, (.65, -1.85, 2.05)),
          (84, (.2, -1.7, 1.95)), (90, (.2, -1.7, 1.95)), (99, None)],
      AD=[(0, None), (13, (1.25, .2, 3.1)), (16, (1.2, .4, 3.15)), (19.5, chao(.95, -1.15)), (23, chao(1.0, -1.15)), (41, chao(2.3, -.4)),
          (49, (2.5, .45, 2.3)), (58, (2.5, .5, 2.2)), (63, (1.2, -1.5, 1.4)), (69, (2.2, .3, 2.4)), (77, (.8, -1.85, 1.55)), (81, (.85, -1.8, 1.5)),
          (84, (.25, -1.65, 1.4)), (91, (.25, -1.65, 1.4)), (99, None)],
      BE=[(0, None), (14, (1.8, .7, 2.4)), (20, chao(1.5, -.55)), (24, chao(1.5, -.55)), (38, chao(2.2, .55)), (50, (2.45, .65, 1.6)), (64, (2.0, -.7, 1.0)),
          (72, (2.2, .5, 1.3)), (79, (1.2, -1.6, .9)), (85, (.4, -1.55, .85)), (92, (.4, -1.55, .85)), (99, None)],
      BD=[(0, None), (15, (1.9, .8, 1.9)), (21, chao(1.6, -.2)), (25, chao(1.6, -.2)), (39, chao(2.0, .95)), (52, (2.1, .9, 1.0)), (67, (2.45, -.2, 1.7)),
          (74, (2.2, .6, .8)), (80, (1.35, -1.5, .45)), (86, (.6, -1.5, .4)), (93, (.6, -1.5, .4)), (99, None)])

# ---------------------------------------------------------------- piada (preparo): curiosos na garra, brigam por ela
_ME = lambda *o: ('L_Hand', o)
_MD = lambda *o: ('R_Hand', o)


def _puxa(quadro, perto, longe, mao):
    """Vem de trás, agarra a mão, puxa para o próprio lado, solta."""
    return [(quadro - 7, longe), (quadro, mao), (quadro + 3, mao), (quadro + 9, longe)]


clipe('joke_windup', forca=dict(BE=.7, BD=.7),
      AE=[(0, None), (14, _ME(.35, -.25, .35)), (30, _ME(.15, -.3, .2)), (44, _ME(.3, -.2, -.1)), (62, _ME(.6, -.35, .5)), (90, _ME(.3, -.4, .3)), (114, _ME(.2, -.25, .15)),
          (122, (1.6, .9, 2.9)), (136, (1.5, .5, 2.6))] + _puxa(148, None, (1.9, .6, 2.0), _ME(.05, -.05, .05))
         + _puxa(169, None, (2.2, .2, 2.2), _ME(.05, -.05, .05)) + [(196, (1.5, .3, 2.6)), (202, (1.2, .1, 3.3)), (213, (1.2, .1, 3.3)), (218, chao(.9, -1.2)), (238, chao(.9, -1.2)),
          (245, (1.5, -.3, 1.8)), (260, (1.55, -.35, 1.85)), (277, (1.75, .2, 3.0)), (288, (1.9, .2, 2.9)), (295, None)],
      AD=[(0, None), (30, _MD(.6, -.4, .8)), (48, _ME(-.2, -.3, .35)), (70, ('Head', (.9, -.6, .5))), (105, ('Head', (.8, -.75, .3))), (122, (1.8, .8, 2.7)), (140, (1.7, .5, 2.4))]
         + _puxa(158, None, (2.1, .5, 2.1), _MD(.05, -.05, .05)) + _puxa(179, None, (2.3, .1, 2.3), _MD(.05, -.05, .05))
         + [(197, (1.7, .3, 2.5)), (204, (2.1, .2, 3.0)), (214, (2.1, .2, 3.0)), (220, chao(1.2, -1.0)), (239, chao(1.2, -1.0)), (247, (1.9, -.1, 1.5)), (262, (1.95, -.15, 1.55)),
            (279, (2.3, .2, 2.4)), (289, (2.35, .2, 2.3)), (295, None)],
      BE=[(0, None), (40, chao(1.7, .5)), (116, chao(1.7, .5)), (124, (2.0, 1.1, 1.6)), (200, (2.2, .5, 2.1)), (217, chao(1.7, -.3)), (240, chao(1.7, -.3)),
          (278, (2.4, .3, 1.7)), (295, None)],
      BD=[(0, None), (55, (1.9, .9, .7)), (116, (1.85, .8, .8)), (126, (2.1, 1.0, 1.9)), (203, (2.45, .4, 1.6)), (222, chao(1.9, .1)), (242, chao(1.9, .1)),
          (281, (2.45, .4, 1.0)), (295, None)])

# piada: riem, fecham-se, são afastados pelo Zed, ficam moles, um sobe com a mão, estala, reerguem-se, pontas para a câmera
_RISO = lambda q0, q1, a, b, passo=9: [(q, a if i % 2 else b) for i, q in enumerate(range(q0, q1 + 1, passo))]
_MOLE = dict(AE=chao(1.55, .55), AD=chao(1.8, .85), BE=chao(1.9, -.1), BD=chao(1.45, 1.2))
_CAM = dict(AE=(.65, -1.7, 2.55), AD=(1.1, -1.6, 2.1), BE=(1.55, -1.35, 1.4), BD=(1.75, -1.1, .9))
_ALTO = dict(AE=(1.1, .3, 3.1), AD=(1.6, .5, 2.75), BE=(2.3, .5, 1.9), BD=(2.2, .8, 1.3))
_FECHA = dict(AE=('Head', (.45, -.45, .35)), AD=('Head', (.8, -.40, .15)), BE=('Spine3', (.85, -.60, .0)), BD=('RootUpper', (.7, -.35, .15)))
_FORA = dict(AE=(2.4, .3, 2.2), AD=(2.45, .4, 1.6), BE=(2.35, .6, .9), BD=(2.1, 1.0, .5))
_joke = {}
for _i, _n in enumerate(('AE', 'AD', 'BE', 'BD')):
    _a = _ALTO[_n]
    _b = (_a[0] + .25, _a[1] - .2, _a[2] - .65)
    _k = [(0, None)] + [(q + _i * 2, p) for q, p in _RISO(12, 39, _a, _b)]
    _k += [(56 + _i * 3, _b), (68 + _i * 3, _FECHA[_n]), (92 + _i * 2, _FECHA[_n]), (102 + _i, _FORA[_n]), (116 + _i * 2, _FORA[_n]),
           (132 + _i * 4, _MOLE[_n]), (214 + _i, _MOLE[_n])]
    if _n == 'AE':
        _k += [(224, _ME(.35, -.1, .25)), (244, _ME(.3, -.15, .35)), (249, (.7, -1.6, 2.6)), (254, (1.4, .6, 3.0)), (266, _MOLE[_n])]
    else:
        _k += [(230 + _i * 3, _MOLE[_n]), (249, _MOLE[_n]), (253, (_FORA[_n][0], _FORA[_n][1], _FORA[_n][2] + .5)), (264 + _i * 2, _MOLE[_n])]
    _k += [(278 + _i * 4, _MOLE[_n]), (300 + _i * 3, _a), (311 + _i * 2, _CAM[_n]), (340 + _i, _CAM[_n])]
    _k += [(q + _i * 2, p) for q, p in _RISO(348, 376, _a, _b)] + [(390, None)]
    _joke[_n] = _k
clipe('joke', forca=dict(AE=.8, AD=.65, BE=.6, BD=.6), **_joke)

# ---------------------------------------------------------------- dança: tempo de 15 quadros
_abre = dict(AE=(1.2, .2, 3.15), AD=(1.9, .3, 2.6), BE=(2.45, .3, 1.5), BD=(2.1, .6, .7))
_junta = dict(AE=('Head', (.4, -.4, .25)), AD=('Head', (.85, -.25, .05)), BE=('Spine3', (.7, -.4, -.25)), BD=('RootUpper', (.7, -.2, .1)))
clipe('dance_leadin', **{n: [(0, None), (8 + i, _junta[n]), (15 + i, _junta[n]), (21 + i, _abre[n]), (25 + i, _abre[n]), (34, None), (38, None)] for i, n in enumerate(('AE', 'AD', 'BE', 'BD'))})
# quatro patas de aranha na queda; antes e depois ninguém tem alvo: quem dança é o corpo
_d = {n: [(0, None), (86, None), (91 + i, (x + .25, y * .6, 2.0 if n[0] == 'A' else 1.3)), (97 + i, chao(x, y)), (103 + i, chao(x, y)), (113, None), (120, None)]
      for i, (n, x, y) in enumerate((('AE', 1.15, -1.0), ('AD', 1.25, -.85), ('BE', 1.45, .35), ('BD', 1.35, .60)))}
clipe('dance', forca=dict(AE=.8, AD=.8, BE=.8, BD=.8), **_d)

# ---------------------------------------------------------------- risada
_AB = dict(AE=(1.7, .5, 2.95), AD=(2.3, .5, 2.3), BE=(2.45, .7, 1.25), BD=(2.0, 1.2, .8))
_DOBRA = dict(AE=chao(1.3, -.9), AD=(2.1, -.3, .9), BE=chao(1.9, .1), BD=chao(1.6, 1.0))
_l = {}
for _i, _n in enumerate(('AE', 'AD', 'BE', 'BD')):
    _a = _AB[_n]
    _b = (_a[0] - .2, _a[1] - .35, _a[2] - .6)
    _k = [(0, None), (8 + _i, _FECHA[_n]), (17 + _i, _a)] + [(q + _i * 2, p) for q, p in _RISO(23, 55, _a, _b)]
    _k += [(64 + _i * 3, _DOBRA[_n]), (84 + _i, _DOBRA[_n]), (97 + _i, (_a[0] * .8, _a[1], _a[2] + .25)), (110 + _i, _b), (119 + _i * 2, _FECHA[_n]), (130 + _i, _FECHA[_n])]
    _k += ([(146, (.55, -2.0, 1.7)), (160, (.6, -1.95, 1.65)), (170, None)] if _n == 'AE' else [(146 + _i * 2, _b, .7), (170, None)])
    _l[_n] = _k
clipe('laugh', **_l)

# nas interações eles entram com 70% do tamanho (`direcao.tamanho`): os alvos encolhem junto, senão ficam esticados como vara tentando alcançar


def _perto(p, k=.62):
    if p is None or p[0] in ('L_Hand', 'R_Hand', 'Head', 'Spine3', 'RootUpper'):
        return p
    if p[0] == 'chao':
        return ('chao', .45 + (p[1] - .45) * k, p[2] * k)
    return (.35 + (p[0] - .35) * k * .9, p[1] * k, 1.55 + (p[2] - 1.55) * k)


for _c in ('taunt', 'joke', 'joke_windup', 'laugh'):
    PAPEIS[_c] = {n: [(q, _perto(p), *w) for q, p, *w in v] for n, v in PAPEIS[_c].items()}
