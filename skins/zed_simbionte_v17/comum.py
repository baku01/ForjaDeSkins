"""Medidas partilhadas pelas etapas do Zed Simbionte."""
import os
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from forja.projeto import Projeto
from forja.escultura import raio
from forja.pintura import membro, poligono
from corpo import CABECA
P = Projeto(os.environ.get('FORJA_PROJETO', Path(__file__).parent))

# a UV da Riot vai para o canto (ESCALA_UV); o resto da textura fica para as peças novas. x0, y0, x1, y1
ESCALA_UV = .64
UV_CRANIO = np.array([.66, .01, .99, .27])
UV_BOCA = np.array([.66, .285, .99, .385])
UV_TENT = np.array([.66, .40, .80, .64])
UV_BRACO = np.array([.812, .40, .988, .64])   # os quatro braços das costas
UV_ARMA = np.array([.005, .005, .995, .495])   # na textura das armas (a metade de baixo é da WeaponD)
COL_ARMA, COMP_ARMA = 8, 1.25     # a faixa das armas tem 8 colunas; a altura dela vale 1,25 m de lâmina
UV_GARRA = np.array([.66, .388, .99, .398])      # rampa das unhas: u = comprimento, base escura -> ponta de gelo
UV_CORPO = np.array([.01, .655, .99, .99])
CENTRO = np.array([0, .035, 1.975])     # centro da cabeça do simbionte
MODELOS = {'principal': 'Suit_MAT', 'sombra': 'Skin13_Mat'}
LINGUA = np.array([[0, -.040, 1.872], [0, -.110, 1.868], [.008, -.168, 1.832], [.024, -.202, 1.768], [.028, -.246, 1.715], [-.004, -.302, 1.722]])
_t = lambda s, *p: np.array(p) * [s, 1, 1]
_par = lambda **q: {f'{n}{l}': _t(s, *c) for l, s in (('E', 1), ('D', -1)) for n, c in q.items()}
# Braços das costas: pernas articuladas. Sobem acima da cabeça, dobram
# num joelho e descem como lança; o par A cai para a frente e o B para trás quando o corpo se inclina.
TENT = _par(Tent_A=[(.17, .17, 1.68), (.34, .46, 1.92), (.62, .56, 2.36), (.96, .36, 2.50), (1.20, .02, 2.16), (1.27, -.24, 1.66), (1.20, -.42, 1.08)],
            Tent_B=[(.16, .19, 1.46), (.37, .52, 1.54), (.74, .70, 1.80), (1.12, .60, 1.74), (1.36, .38, 1.32), (1.44, .20, .84), (1.40, .04, .34)])
# fios de gosma menores: (osso que segura, curva). Dois ossos cada: o esqueleto todo tem que caber em 255
GOSMA = {k + l: (o.format('L' if l == 'E' else 'R'), _t(1 if l == 'E' else -1, *c)) for l in 'ED' for k, (o, c) in dict(
    Gos_O=('{}_Clavicle', [(.35, .21, 1.71), (.43, .29, 1.74), (.55, .39, 1.79)]),            # atrás do ombro: mais alto, o ombro erguido a punha na cabeça
    Gos_B=('{}_Elbow', [(.50, .13, 1.30), (.56, .20, 1.34), (.65, .33, 1.37)]),
    Gos_C=('{}_Hip', [(.20, .08, 1.02), (.27, .14, 1.06), (.36, .23, 1.08)])).items()}


def ang(az, el):
    """Direção na cabeça: az 0 = frente, + = esquerda; el em graus."""
    a, e = np.radians(az), np.radians(el)
    return np.stack([np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)], -1)


def boca(az):
    """Linha do sorriso: baixa na frente, rasga para cima até perto da orelha."""
    return -19 + 24 * np.clip(np.abs(az) / 80, 0, 1) ** 2.2


def cranio(az, el, k=1.):
    """Superfície da cabeça esculpida. `k` < 1 = parede interna da boca."""
    d = ang(np.abs(az), el)
    p = CENTRO + d * (raio(CABECA, CENTRO, d) * np.asarray(k))[..., None]
    p[..., 0] = np.where(az < 0, -p[..., 0], p[..., 0])
    return p


def az_para_u(az):
    """Metade frontal ganha 78 % da largura da textura."""
    a = np.abs(az)
    return np.where(a < 95, a / 95 * .78, .78 + (a - 95) / 85 * .22)


def u_para_az(u):
    return np.where(u < .78, u / .78 * 95, 95 + (u - .78) / .22 * 85)


def aranha(u, z):
    """Símbolo: corpo que desce pelo abdômen e quatro patas em zigue-zague que abraçam as costelas. u = arco do peito."""
    p2 = np.stack([u, z], -1)
    corpo_ = [(-.01, 1.655), (.008, 1.655), (.017, 1.690), (.026, 1.655), (.024, 1.630), (.034, 1.610), (.034, 1.560), (.022, 1.538), (.052, 1.512), (.060, 1.470),
              (.052, 1.400), (.040, 1.335), (.044, 1.262), (.022, 1.290), (.010, 1.272), (0, 1.300), (-.01, 1.300)]
    patas = [membro([(.022, 1.616), (.070, 1.640), (.142, 1.738), (.182, 1.672), (.250, 1.690), (.345, 1.664)], (.009, .013, .013, .015, .012, .006))]
    for i in range(1, 4):
        q = -.0365 * i
        patas.append(membro([(.022, 1.618 + .62 * q), (.082, 1.632 + q), (.140, 1.692 + 1.02 * q), (.186, 1.640 + q), (.250, 1.656 + q), (.345, 1.630 + q)], (.007, .0105, .0115, .012, .011, .005)))
    return np.max([poligono(p2, x) for x in [corpo_, *patas]], 0)


# A casca: cada metade do simbionte abre por duas dobras. {osso: (pai, posição, lado)}; peito em dois andares
CASCA = {f'Casca_{k}{l}{j + 1}': (pai if j == 0 else f'Casca_{k}{l}1', _t(1 if l == 'E' else -1, *c[j]))
         for l in 'ED' for k, (pai, c) in dict(H=('Head', [(.070, .150, 1.95), (.112, .020, 1.95)]),
                                             P=('Spine3', [(.205, .030, 1.62), (.130, -.075, 1.62)]),
                                             B=('Spine2', [(.160, .020, 1.38), (.090, -.070, 1.38)])).items() for j in (0, 1)}

# A abertura é líquida: tentáculos nascem da borda e teias esticam entre as metades. Os ossos são 28 da Riot que nenhuma peça visível usa
# (o limite de 255 não deixa criar outros). {nome: (ossos, pétala que segura, curva fechada)}
VEIAS = {n + l: ([f'{"L" if l == 'E' else "R"}_{o}' for o in oss], f'Casca_{n[0]}{l}2', _t(1 if l == 'E' else -1, *c)) for l in 'ED' for n, (oss, c) in dict(
    Ha=(('CritA_1', 'CritA_2', 'CritA_3'), [(.030, .000, 2.065), (.026, -.110, 2.140), (.012, -.230, 2.170), (.040, -.360, 2.110)]),
    Hb=(('CritB_1', 'CritB_2', 'CritB_3'), [(.030, -.010, 1.875), (.024, -.120, 1.860), (.014, -.230, 1.815), (.040, -.330, 1.850)]),
    Pa=(('WeaponD_3', 'WeaponD_4', 'WeaponD_5'), [(.030, -.060, 1.635), (.026, -.200, 1.680), (.016, -.350, 1.690), (.045, -.510, 1.610)]),
    Ba=(('WeaponD_6', 'WeaponD_7', 'WeaponD_8'), [(.030, -.055, 1.395), (.026, -.185, 1.370), (.016, -.315, 1.400), (.045, -.440, 1.470)])).items()}
PONTAS = {(k, l): f'{"L" if l == "E" else "R"}_WeaponD_{i}' for l in 'ED' for k, i in (('H', 1), ('P', 2))}       # onde as duas metades de cada teia se encontram

# Olhos: chapa branca sobre a órbita preta, presa a um osso que a Riot deixou solto e cujo eixo z já é a altura do olho (a 18 graus).
# Encolher esse eixo aperta o olho; a textura não precisa mudar.
OLHO_AZ_EL = np.array([(8, -1), (15, -7), (28, -8), (42, -4), (55, 5), (66, 19), (74, 38), (77, 57), (70, 44), (60, 33), (47, 25), (32, 18), (19, 11), (10, 5)], float)
OLHOS = {'E': 'R_Hand_blade2', 'D': 'L_Hand_blade2'}
CENTRO_OLHO = np.array([.0776, -.0654, 2.0122])          # esquerdo
U_DENTE, U_OLHO, U_GARGANTA = (.02, .080), .095, .112     # fatias da faixa dos dentes em UV_BOCA

# Física do jogo ao virar (`grafo.seguir_caminho` + `grafo.trilha`): (1º osso solto, último, ajustes); clipes em que liga;
# e de quem os ossos novos herdam o peso nas máscaras (a língua sai da mandíbula, que fica fora de "corpo de cima")
FISICA = [(f'{t}_2', f'{t}_{len(c) - 1}', dict(maximo=30)) for t, c in TENT.items()] + [('Lingua_2', f'Lingua_{len(LINGUA) - 1}', dict(maximo=20))]
TRILHA = ('idle1', 'idle1_sh', 'run', 'run_fast', 'run_homeguard', 'run_in', 'run_fast_in', 'run_homeguard_runin', 'run_homeguard_trans_to_run', 'run_homeguard_trans_to_run_fast', 'haste', 'haste_in')
COMO = {'Lingua_1': 'Head'}
# Virar com peso (forja/virada.py), com os números medidos na Riot: os pés já saem no rumo novo, a bacia e o peito atrasam 41°, a cabeça olha o destino e as costas
# ficam para trás até 96° na ponta. Até a 1.4.0 era ao contrário: o corpo inteiro girava 61° com os pés juntos e os tentáculos quase nada, e lia como boneco duro.
VIRADA = dict(raiz='Root', corpo=[('RootUpper', .28), ('Spine1', .22), ('Spine2', .25), ('Spine3', .25)], cabeca=[('Neck', .45), ('Head', .55)],
              pendentes=[[f'{t}_{j}' for j in range(1, 7)] for t in TENT] + [dict(ossos=[f'Lingua_{j}' for j in range(2, 5)], ponta=75)])

# E: a metade de fora dos tentáculos das costas se achata e vira foice. raio: até onde o fio vai, a partir do eixo do corpo; pulso: onde a lâmina nasce
# do tentáculo (a 5ª junta). lamina: {tentáculo: (osso, azimute no corpo em graus: 0 = esquerda dele e 90 = costas; no corte e no alto), tamanho, inclinação do fio, raio da junta)}.
# Os ossos são sobras do rig da Riot (nenhuma malha, efeito ou contato usa); 01 os passa para filhos do Root,
# que gira com o E: presa ao peito, que torce ao contrário, a lâmina descolava 60 cm do tentáculo ENTRE dois quadros.
FOICE = dict(raio=2.62, pulso=1.72, lamina=dict(
    Tent_AE=('L_Toe_end_new', (0, 0), 1., 7, 1.72), Tent_AD=('R_Toe_end_new', (180, 180), 1., -7, 1.72),
    Tent_BE=('L_Foot_end_temp', (46, 56), .56, 9, 1.42), Tent_BD=('R_Foot_end_temp', (136, 124), .56, 9, 1.42)))


def espaco_da_foice(radial, junta, cima=(0, 0, 1.)):
    """(n,4,4) espaço da lâmina: x = para fora, y = para onde o E gira (horário visto de cima), z = cima; a 5ª junta do tentáculo fica em x = pulso."""
    x = radial / np.linalg.norm(radial, axis=-1, keepdims=True)
    cima = np.broadcast_to(np.asarray(cima, float), x.shape)
    z = cima - x * (x * cima).sum(1)[:, None]
    z = z / np.linalg.norm(z, axis=-1, keepdims=True)
    M = np.tile(np.eye(4), (len(x), 1, 1))
    M[:, :3, 0], M[:, :3, 1], M[:, :3, 2] = x, np.cross(x, z), z
    M[:, :3, 3] = junta - x * FOICE['pulso']
    return M


def foice_no_repouso(E, t):
    """No repouso a lâmina é desenhada em volta do próprio osso: é dele que ela cresce."""
    return espaco_da_foice(np.array([[1., 0, 0]]), E.bind[E.id(FOICE['lamina'][t][0]), :3, 3][None])[0]
