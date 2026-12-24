"""Animações do simbionte: clipes novos (poses próprias com IK) + física de língua e tentáculos em todos."""
import re, sys
import numpy as np
from comum import FOICE, VIRADA, espaco_da_foice, foice_no_repouso, CASCA, CENTRO_OLHO, COMO, FISICA, TRILHA, GOSMA, OLHOS, LINGUA, MODELOS, P, PONTAS, TENT, VEIAS
from forja import contato, formatos as fm, grafo, rosto, tecido as tc, virada
from forja.atuacao import spline
from forja.animacao import Animador, entrar_no_ciclo, entre_ciclos, fluir, fundir, curva, onda, pose_final, proximidade
from forja.esqueleto import Esqueleto, em_torno, giro_entre, misturar, orto, quat, rot, suavizar, unit
from forja.projeto import paralelo

E = Esqueleto(P.novo(P.rel('principal', 'skl')))
RAPIDO = {'run', 'run_fast', 'run_homeguard', 'haste'}
CICLOS = ('idle1', 'run', 'run_fast', 'run_homeguard', 'haste')      # destinos das transições
from forja import deforma
from clipes import CORRE, ESTICA, NOVOS, rumo_da_queda              # as poses, escritas à mão, ficam em clipes.py
import emotes                             # provocação, piada, dança e risada
import expressoes                         # a atuação do rosto, por clipe e quadro
import direcao                            # tamanho e recuo de cada braço das costas; as versões A, B e C


def cadeias(solto=1.):
    """Língua, os quatro braços das costas (só a geometria: quem os move é `tc.serpentear`) e os fios de gosma."""
    r = [tc.Cadeia(E.ids(r'^Lingua_'), LINGUA[-1], tc.Material((240, 105), (16, 10), 2., .06, .5 * solto, limite=50), (.02, .008))]
    r += [tc.Cadeia(E.ids(f'^{n}_'), c[-1], raio=(.10, .04)) for n, c in TENT.items()]
    for n, (_, c) in GOSMA.items():
        r.append(tc.Cadeia(E.ids(f'^{n}_'), c[-1], tc.Material((420, 240), (18, 13), .5, .05, 1.5 * solto, limite=45), (.0, .0)))
    return r


# Coreografia dos braços das costas: {braço: [(quadro, ponta no mundo ou None = solto)]}, com x > 0 para FORA e o
# personagem olhando para -Y (também aceita ponto no chão ou preso a um osso: ver `_ponto`). Regra: um par bate por golpe, os outros recolhem para trás e deixam o corpo ser lido.
_ALTO, _FRENTE = (.75, .35, 3.0), (.12, -1.75, .30)


def _bote(arma, bate, solta, volta, alvo, alto=_ALTO):
    return [(0, None), (arma, alto), (bate, alvo), (solta, alvo), (volta, None)]


def _dois(k, *a):
    return {k + 'E': _bote(*a), k + 'D': _bote(*a)}


ALVOS = {
    'attack1': {'Tent_AE': _bote(6, 12, 22, 38, _FRENTE)},
    'attack2': {'Tent_AD': _bote(6, 12, 22, 38, _FRENTE), 'Tent_BD': [(0, None), (4, (1.75, .75, 1.7)), (20, (1.8, .7, 1.4)), (38, None)]},
    'attack3': _dois('Tent_A', 5, 9, 22, 36, (.55, -1.95, .95), (.95, .55, 2.7)),
    'attack4': _dois('Tent_A', 12, 21, 29, 41, (.95, -1.30, .10), (1.3, .1, 3.0)),
    'attackpass': _dois('Tent_A', 4, 8, 20, 34, (.30, -1.75, .08)) | _dois('Tent_B', 5, 10, 21, 36, (.85, -1.25, .08), (1.5, .3, 2.4)),
    'attackpass2': {'Tent_AE': _bote(3, 8, 19, 32, (.0, -1.8, .08)), 'Tent_BE': _bote(5, 10, 20, 33, (.65, -1.35, .08), (1.4, .3, 2.4)), 'Tent_AD': _bote(7, 13, 21, 34, (.35, -1.5, .10))},
    'attackpass3': {'Tent_AD': _bote(3, 8, 19, 32, (.0, -1.8, .08)), 'Tent_BD': _bote(5, 10, 20, 33, (.65, -1.35, .08), (1.4, .3, 2.4)), 'Tent_AE': _bote(6, 13, 21, 34, (.45, -1.45, .10), (1.15, .35, 2.6))},
    **{f'spell1_{d}': _dois('Tent_A', 3, 8, 13, 23, (.80, -2.0, .95), (1.4, .3, 2.6)) for d in (-180, -90, 0, 90, 180)},
    **{f'spell2_cast{m}': {k: [(0, None), (2, (.9, -.55, 1.6) if k[5] == 'A' else (.9, -.3, .6)), (6, (1.95, .2, 2.7) if k[5] == 'A' else (2.05, .35, 1.0)), (16, (1.85, .2, 2.5) if k[5] == 'A' else (1.95, .35, .9)), (25, None)] for k in TENT} for m in ('', '_move')},
    'taunt': {k: [(0, None), (13, (1.0, .1, 3.3) if a else (1.7, .4, 2.5)), (18.5, (.65, -1.25, .06) if a else (1.45, -.7, .06)), (34, (.65, -1.25, .06) if a else (1.45, -.7, .06)),
                  (56, (1.45, .25, 3.1) if a else (2.05, .4, 1.9)), (82, (1.5, .25, 3.0) if a else (2.05, .4, 1.8)), (99, None)] for k in TENT for a in [k[5] == 'A']},
    # recall: os quatro braços fincam no chão e erguem o Zed, como faziam as lâminas da Riot
    'recall': {k: [(0, None), (44, p), (84, p), (112, None), (138, None), (156, (1.2, .1, 3.0) if a else (1.8, .5, 2.0)), (168, (1.05, -.75, .03) if a else (1.25, .75, .03)), (269, (.95, -.65, .03) if a else (1.24, .74, .03))] for k in TENT for a in [k[5] == 'A'] for p in [(1.5, .5, 1.7) if a else (1.75, .8, 1.5)]},
    'recall_winddown': {k: [(0, (.95, -.65, .03) if a else (1.24, .74, .03)), (14, (.95, -.65, .03) if a else (1.24, .74, .03)), (34, None)] for k in TENT for a in [k[5] == 'A']},
    'idle3': {k: [(0, None), (26, (.7, -.55, 1.3) if a else (.9, -.5, .5)), (38, (.65, -.6, 1.2) if a else (.85, -.55, .45)), (54, (1.6, .5, 2.7) if a else (1.95, .6, 1.0)), (110, (1.45, .5, 2.5) if a else (1.8, .5, .7)),
                  (156, (.6, -.65, 1.1) if a else (.85, -.6, .4)), (166, (.6, -.65, 1.05) if a else (.85, -.6, .4)), (180, (1.5, .2, 3.1) if a else (2.05, .4, 1.9)), (212, (1.55, .2, 3.0) if a else (2.05, .4, 1.8)), (240, None)] for k in TENT for a in [k[5] == 'A']},
}
ALVOS['laugh'] = {k: [(0, None), (12, (1.45, .5, 2.7) if a else (1.95, .6, 1.2)), (26, (1.7, .5, 2.9) if a else (2.05, .5, 1.5)), (112, (1.55, .5, 2.6) if a else (1.95, .6, 1.1)), (132, (1.3, .3, 2.9) if a else (1.9, .5, 1.6)), (168, None)] for k in TENT for a in [k[5] == 'A']}      # abrem espaço para o rosto
for _c, _i, _f in (('run_homeguard_idlein', 14, 138), ('run_homeguard_runin', 12, 40), ('joke_windup', 14, 112), ('attack3_to_run', 14, 50)):         # braço erguido ou para trás: o leque sobe e recua
    ALVOS[_c] = {k: [(0, None), (_i, p), (_f, p), (10 ** 4, None)] for k in TENT for p in [(1.35, .75, 2.9) if k[5] == 'A' else (1.7, 1.15, 1.7)]}
ALVOS['idle2'] = {k: [(0, None), (40, p), (58, p), (68, None), (118, None)] for k, p in (('Tent_AD', (1.75, .1, 1.5)), ('Tent_AE', (1.6, .3, 2.2)))}         # dão passagem quando ele vira
VIDA = {'death': .5, 'recall': .62, 'recall_winddown': .62, 'dance': .62, 'spinningshuriken': .62, 'joke': .62, 'run_fast': .78, 'haste': .78, 'run_homeguard': .78}          # adereço na mão ou corpo no chão: menos folga
RECUA = {**{f'attack{i}': 34 for i in (1, 2, 3, 4)}, **{f'spell1_{d}': 30 for d in (-180, -90, 0, 90, 180)}}      # graus para trás de quem não bate


# o papel de cada braço na cena (coreografia por clipe) manda sobre o que houver acima
from papeis import FORCA, GOLPES, PAPEIS
ALVOS.update(PAPEIS)


def ondula(forca):
    """Língua e fios de gosma: ondulação somada à pose antes das molas."""
    def f(i, s, t):
        n = len(t)
        v = np.round(max(1, n / 46)) + (i % 2 if n > 60 else 0)
        a = 2 * np.pi * (v * t - .80 * s + .37 * i)
        k = forca * s ** 1.3 * (.035 if i == 0 else .030)
        r = np.stack([k * np.sin(a) + .35 * k * np.sin(2 * a + 1), .75 * k * np.sin(a + 1.3), k * np.sin(a + 2.4) + .35 * k * np.sin(2 * a + .4)], -1)
        if i == 0:                                          # folga para não lamber o próprio peito quando ele fica ereto
            r = r + s ** 1.4 * np.array([0, -.085, .05])
        return r
    return f


def _ponto(p, lado, W, g, curto=''):
    """Onde a chave de um alvo está em cada quadro (n,3). x > 0 é para FORA do braço; eixos giram com o clipe (`g`).

    (x, y, z)              ponto do mundo
    ('passo', pé, x, y0, k) no chão com o pé pedido: vai e sobe com ele (k = quanto amplia o curso)
    ('passada', x, y0, y1, alto, fase, apoio) pata que anda: finca em y0, o chão a leva a y1 em `apoio` da volta, e volta pelo ar
    ('gira', atraso, p)    ponto que gira com o clipe, atrasado `atraso` quadros (a ponta fica para trás na roda)
    ('chao', x, y)         no chão
    ('L_Hand', (x, y, z))  preso a um osso (mão, 'Head', 'Jaw'...), com folga a partir dele; '{l}_Hand' = a do mesmo lado
    """
    n = len(W)
    if isinstance(p[0], str):
        if p[0] == 'passo':
            _, pe, x, y0, k = p
            r = np.einsum('nji,nj->ni', rot((0, 0, 1), g), W[:, E.id(pe), :3, 3])
            z = r[:, 2] - r[:, 2].min()
            v = np.stack([np.full(n, x * lado), y0 + k * (r[:, 1] - r[:, 1].mean()), .05 + 1.3 * z], -1)
            return np.einsum('nij,nj->ni', rot((0, 0, 1), g), v)
        if p[0] == 'passada':                                   # pata: finca à frente, fica PARADA no chão enquanto o corpo passa, solta e volta em arco
            _, x, y0, y1, alto, fase_, apoio = p
            u = np.mod(direcao.VOLTAS.get(curto, 1) * np.arange(n) / (n - 1) - fase_, 1.)
            v = np.clip((u - apoio) / (1 - apoio), 0, 1)
            e = v * v * (3 - 2 * v)
            y = np.where(u < apoio, y0 + (y1 - y0) * u / apoio, y1 + (y0 - y1) * e)
            z = .03 + alto * np.sin(np.pi * v ** .8) ** 1.2
            return np.einsum('nij,nj->ni', rot((0, 0, 1), g), np.stack([lado * (x + .22 * np.sin(np.pi * v)), y, z], -1))
        if p[0] == 'gira':
            d = np.interp(np.arange(n) - p[1], np.arange(n), g)
            return np.einsum('nij,j->ni', rot((0, 0, 1), d), np.array(p[2], float) * [lado, 1, 1]) + [0, 0, 0]
        if p[0] == 'chao':
            p = (p[1], p[2], .03)
        else:
            i = E.id(p[0].format(l='L' if lado > 0 else 'R'))
            return W[:, i, :3, 3] + np.einsum('nij,j->ni', rot((0, 0, 1), g), np.array(p[1], float) * [lado, 1, 1])
    return np.einsum('nij,j->ni', rot((0, 0, 1), g), np.array(p, float) * [lado, 1, 1])


def _alvo(nome, curto, W, g, corpo, k=1.):
    """k: tamanho do braço por quadro (quem alcança com meio braço mira o dobro longe). (ponta desejada no mundo (n,3), peso (n,)) de um braço das costas, ou None."""
    n, al = len(W), ALVOS.get(curto, {}).get(nome)
    i = list(TENT).index(nome)
    lado = 1 if nome[6] == 'E' else -1
    o = E.ids(f'^{nome}_')
    raiz = W[:, o[0], :3, 3]
    if al:
        x = {min(q, n - 1): (p, 0. if p is None else w[0] if w else 1.) for q, p, *w in al}          # chaves que caem no fim: vale a última
        x = [(q, *v) for q, v in sorted(x.items())]
        peso = np.clip(curva(n, [(q, w) for q, _, w in x]), 0, 1)
        x = [(q, p) for q, p, _ in x if p is not None]
        # cada chave é um ponto que anda (preso ao mundo, ao chão ou a um osso); entre elas, direção e distância se
        # misturam separadas: o meio do golpe é um arco aberto, não um atalho por dentro do corpo
        v = np.stack([_ponto(p, lado, W, g, curto) - raiz for _, p in x])                        # (chaves, n, 3)
        b = np.stack([curva(n, [(q, float(i == k)) for i, (q, _) in enumerate(x)]).reshape(n) for k in range(len(x))])
        b /= np.maximum(1e-6, b.sum(0))
        dist = np.linalg.norm(v, axis=-1)
        u = np.einsum('kn,knj->nj', b, v / np.maximum(1e-6, dist)[..., None])
        ponta = raiz + u / np.maximum(1e-6, np.linalg.norm(u, axis=1, keepdims=True)) * (b * dist).sum(0)[:, None]
        # preso a osso ou ao chão é CONTATO: a cadeia toda olha o mesmo quadro, senão a raiz mira onde a mão ainda vai estar
        if any(isinstance(p[0], str) for _, p in x):
            return raiz + (ponta - raiz) / k, peso, 0.
        # ponto no ar não é prego no mundo: o peito leva junto, com o atraso medido da ponta
        q = np.clip(np.arange(n) - corpo['chega'][1], 0, n - 1)
        v = np.stack([np.interp(q, np.arange(n), corpo['giro'][:, k]) for k in range(3)], -1) * .8 * corpo['borda'][:, None]
        d = (ponta - raiz) / k
        return raiz + np.einsum('nij,nj->ni', rot(unit(v + [0, 0, 1e-9]), np.degrees(np.linalg.norm(v, axis=1))), d), peso
    return None


def independentes(W, g, curto, ciclo, postura):
    """A POSTURA dos braços das costas (a média lenta do peito): só parte da torção e da inclinação, em leque atrás. O MOVIMENTO do peito vai inteiro, em `serpentear`."""
    R = postura
    torce = suavizar(np.degrees(np.sin(np.arctan2(R[:, 1, 0], R[:, 0, 0]) - np.radians(g))), 1., ciclo)        # seno: contínuo mesmo se o corpo capotar
    inc = np.degrees(np.arcsin(np.clip(np.einsum('ni,ni->n', R[:, :, 2], rot((0, 0, 1), g) @ np.array([0, -1., 0])), -1, 1)))
    n, W = len(W), W.copy()
    rec = RECUA.get(curto, 0) * curva(n, [(0, .4), (min(5, n - 2), 1), (n * .5, .8), (n - 1, 0)])
    al = ALVOS.get(curto, {})
    for nome in TENT:
        r = 0 * rec if nome in al else np.maximum(rec, direcao.recuo(curto, nome, n))
        D = rot((0, 0, 1), g + .35 * torce) @ rot((1, 0, 0), .45 * inc - r)
        ids = E.ids(f'^{nome}_')
        raiz = W[:, ids[0], :3, 3].copy()
        for i in ids:
            W[:, i, :3, :3] = D @ E.bind[i, :3, :3]
            W[:, i, :3, 3] = raiz + np.einsum('nij,j->ni', D, E.bind[i, :3, 3] - E.bind[ids[0], :3, 3])
    return W


CARREGA, CHEGA = (1.15, 1.7), (40, 230)      # medido na Riot: quanto do giro do peito a raiz e a ponta do apêndice levam, e quantos ms depois
ATRASO_MS = 50      # ms de um gomo ao seguinte. Riot (medido, mediana por categoria): 35 no golpe, 42 na saída, 64 na corrida, 83 no parado
VENTO = {'run': (0, .5, .1), **{c: (0, .95, .40) for c in ('run_fast', 'run_homeguard', 'haste')}, 'idle1': (0, .3, 0)}
BALANCO = {'ciclo': .52, 'parado': .32, 'golpe': .5, 'resto': .6}        # quanto da dobra-padrão de `serpentear` o ritmo do corpo escreve em cada junta


# Graus por junta, da raiz à ponta. Medido em 12 campeões da Riot (correndo: 20, 20, 26, 34, 32, 32; atacando: 46, 44, 34, 38, 40, 38): a dobra é quase IGUAL do começo ao fim.
# Até a 1.5.0 era (2, 4, 8, 18, 40, 60): só a ponta dobrava, e a base lia como uma vara presa num pino ("base dura, grudada nas costas")
DOBRA = (20, 22, 22, 24, 28, 32)


def raiz_viva(W, ids, corpo, i, tam, ciclo, forca=1.):
    """A raiz não é um pino: fica para trás quando o peito arranca, incha e recolhe com a respiração e sai da carne quando o braço brota (metros; a ponta quase não sai do lugar).
    Na Riot a raiz do apêndice desliza de 2,6 a 5,3 % do comprimento na corrida; aqui era zero."""
    n, t, sp = len(W), np.arange(len(W), dtype=float), E.id('Spine3')
    p = W[:, sp, :3, 3]
    tarde = tc._no_tempo(p, t - 3.2, ciclo)
    atras = tarde - p
    v = np.linalg.norm(atras, axis=1, keepdims=True)
    atras = atras * np.minimum(1, .08 / np.maximum(v, 1e-6)) * .55
    R = orto(W[:, sp] @ E.inv[sp])
    s = 1 if i % 2 == 0 else -1
    volta = max(1, round((n - 1) / 38)) * 2 * np.pi * t / max(1, n - 1) + 1.7 * i
    borda = np.ones(n) if ciclo else corpo['borda']
    nada = np.stack([s * .020 * np.sin(volta), .014 * np.sin(volta + 1.1), .028 * np.sin(volta + 2.2)], -1)                # passeia pela carne das costas num oito achatado
    k0 = tam[0] if not ciclo else tam.mean()
    fora = unit(E.bind[ids[1], :3, 3] - E.bind[ids[0], :3, 3])
    d = atras + np.einsum('nij,nj->ni', R, nada * borda[:, None] + fora * (.10 * (tam - k0))[:, None])
    if not ciclo:
        d = d * np.clip(t / 5, 0, 1)[:, None] * np.clip((n - 1 - t) / 5, 0, 1)[:, None] if n > 12 else d * 0
    d = suavizar(d, .8, ciclo) * forca * (1.7 if ciclo and tam.mean() < .7 else 1.)
    for j, o in enumerate(ids):
        W[:, o, :3, 3] += d * (1 - j / len(ids)) ** 1.3
    return W


GROSSO = ([0, .07, .22, .42, .50, .66, .84, .95, 1], [.135, .108, .088, .080, .100, .122, .078, .030, .001])          # raio ao longo do braço: o mesmo da malha (01)
FIRMES = {}                       # por clipe: quanto cada braço está ocupado (alvo) em cada quadro


def corpo_em_capsulas():
    return [(E.id(a), E.id(b), x) for a, b, x in (('RootUpper', 'Spine2', .17), ('Spine2', 'Neck', .20), ('Neck', 'Head', .15), *(
        (f'{l}_{a}', f'{l}_{b}', x) for l in 'LR' for a, b, x in (('Shoulder', 'Elbow', .11), ('Elbow', 'Hand', .10), ('Hand', 'Middle2', .12), ('Hip', 'KneeLower', .13), ('KneeLower', 'Foot', .09))))]


def apartar(W, curto, ciclo):
    """Nenhum braço das costas atravessa outro nem o corpo. Até a 1.5.0 ninguém media isso: correndo, eles se cruzavam em 69 % dos quadros, até 16 cm."""
    if curto.startswith('spell3') and '_to' not in curto:
        return W
    c = cadeias()[1:1 + len(TENT)]
    return tc.separar(E, W, c, GROSSO, corpo_em_capsulas(), FIRMES.get(curto), ciclo, peito=E.id('Spine3'))


NASCE = {'A': (2.1, 2.1), 'B': (0, 0), 'C': (1.7, 1.7)}[direcao.VAR]          # correndo: força com que a base sai DE PÉ das costas (par de cima, de baixo)


def nascenca(W, curto, ciclo):
    """Correndo, para onde cada base aponta: para fora das costas e para o lado, em leque; os de cima sobem, os de baixo abrem. Deitados pelo vento eles corriam colados no lombo e no quadril."""
    if not NASCE[0] or curto.startswith(('spell3', *direcao.INTEIRO)):          # nas cenas em que os quatro são atores, quem manda são os alvos
        return None
    forca = 1. if 'corre' in direcao.pontas(curto) or 'rapido' in direcao.pontas(curto) else .75
    sp = E.id('Spine3')
    R = suavizar(orto(W[:, sp] @ E.inv[sp]).reshape(len(W), 9), 2., ciclo).reshape(-1, 3, 3)
    r = []
    for n in TENT:
        s, alto = 1 if n[6] == 'E' else -1, n[5] == 'A'
        r.append(orto(R) @ unit(np.array([s * (.55 if alto else 1.05), .80 if alto else .70, .55 if alto else .05])) * NASCE[0 if alto else 1] * forca)
    return r


def calma(curto):
    return BALANCO['ciclo' if curto in RAPIDO else 'parado' if curto.startswith(('idle', 'channel')) else 'golpe' if curto.startswith(('attack', 'spell')) and '_to' not in curto else 'resto']


def acabar(W, ciclo, solto=1., curto='', g=None):
    """g: para onde o clipe está virado em cada quadro (graus)."""
    caps = [(E.id('RootUpper'), E.id('Spine3'), .19), (E.id('Spine3'), E.id('Neck'), .19), (E.id('Neck'), E.id('Head'), .15),
            (E.id('L_Shoulder'), E.id('L_Elbow'), .13), (E.id('R_Shoulder'), E.id('R_Elbow'), .13),
            (E.id('L_Elbow'), E.id('L_Hand'), .15), (E.id('R_Elbow'), E.id('R_Hand'), .15),
            (E.id('L_Hand'), E.id('L_Middle2'), .17), (E.id('R_Hand'), E.id('R_Middle2'), .17)]     # a garra é grande
    c = cadeias(solto)
    k = 1 + len(TENT)
    sp = E.id('Spine3')
    corpo = tc.mando_do_corpo(orto(W[:, sp] @ E.inv[sp]), W[:, sp, :3, 3], [1 if n[6] == 'E' else -1 for n in TENT], ciclo=ciclo, rumo=g, chega=CHEGA,
                              **(dict(carrega=(1., 2.3), vontade=.22) if curto in RAPIDO else dict(carrega=CARREGA, vontade=.28)))
    W = independentes(W, g, curto, ciclo, corpo['postura'])
    W = tc.viver(E, W, c[:1], ciclo, 1.15, semente=5, voltas=max(1, round(len(W) / 32)), sempre=True)     # a língua não para nunca
    alvos, golpes, tam = [], [], []
    for nome in TENT:
        q = [f for f, *_ in ALVOS.get(curto, {}).get(nome, ())]
        derivado = tuple(q[1:]) if curto not in GOLPES and len(q) == 5 and curto.startswith(('attack', 'spell1')) else None
        golpes.append(GOLPES.get(curto, {}).get(nome, derivado))            # quem bate enrola, desenrola e passa do ponto
        tam.append(direcao.tamanho(curto, nome, len(W), golpes[-1]))
        alvos.append(_alvo(nome, curto, W, g, corpo, tam[-1][:, None]))
    W = tc.serpentear(E, W, c[1:k], alvos, golpes, caps, ciclo, [calma(curto) * VIDA.get(curto, 1.) * FORCA.get(curto, {}).get(n, .75 if curto in RECUA else 1.) for n in TENT], frente=.25,
                      vento=VENTO.get(curto, (0, 0, 0)), atraso=ATRASO_MS * .03, corpo=corpo, nasce=nascenca(W, curto, ciclo), abre=.45 if curto in RAPIDO else .5, amplitude=DOBRA, enrola=(4, 7, 10, 14, 22, 30))
    for x, q in zip(c[1:k], tam):                                              # recolhido: a cadeia inteira encolhe para a própria raiz
        p = W[:, x.ossos[0], :3, 3].copy()
        G = np.tile(np.eye(4), (len(W), 1, 1))
        G[:, :3, :3] *= q[:, None, None]
        G[:, :3, 3] = p * (1 - q)[:, None]
        W[:, x.ossos] = G[:, None] @ W[:, x.ossos]
    if not curto.startswith('spell3'):
        for i, (x, q) in enumerate(zip(c[1:k], tam)):
            raiz_viva(W, x.ossos, corpo, i, q, ciclo)
    FIRMES[curto] = [np.zeros(len(W)) if a is None else np.clip(a[1], 0, 1) for a in alvos]
    W = apartar(W, curto, ciclo)
    W = tc.viver(E, W, c[k:], ciclo, 1.5, semente=2, voltas=max(1, round(len(W) / 34)))
    return tc.simular(E, W, c[:1] + c[k:], E.id('Spine3'), caps, ciclo, onda=ondula(solto), pontas=(curto != 'recall_winddown', curto != 'recall'))


ACERTA = re.compile(r'^(attack(?!2$)|run_homeguard$|joke|dance)')         # (attack2: a raiz encosta no ombro erguido, girar piora) clipes em que `revisar` achou o tentáculo dentro do corpo; o E fica fora: ali o braço É a lâmina


CORRIDA = {}
DESTINO = {'run_in': ('run', -14, 0), 'run_fast_in': ('run_fast', -14, 0), 'haste_in': ('haste', -12, 0), 'run_homeguard_runin': ('run_homeguard', -14, 0)}       # já acabam no quadro 0 com o corpo


def para_a_corrida(W, curto):
    """Passagem que termina correndo: os braços chegam à forma que terão na corrida, no mesmo quadro dela que o corpo (acaba no quadro 0).
    Sem isso a ponta saltava até 1,4 m no corte."""
    alvo = PASSA.get(curto) or DESTINO.get(curto) or ((TROCA[curto][1], 0, 14) if curto in TROCA else None)
    if not alvo:
        return W
    ciclo, q0, q1 = alvo[:3]
    if ciclo not in CORRIDA:
        M = E.fk(*mestre(ciclo)[1])
        CORRIDA[ciclo] = acabar(M, True, .5, ciclo, np.zeros(len(M)))
    ref = CORRIDA[ciclo]
    n, volta, t = len(W), len(ref) - 1, np.arange(len(W))
    q0, q1 = (n + q0, n - 1) if q0 < 0 else (q0, max(q1, min(n - 1, q0 + 12)))           # o apêndice chega depois do corpo
    w = np.clip((t - q0) / max(1, q1 - q0), 0, 1)
    c = cadeias()[1:1 + len(TENT)]
    return tc.puxar(E, W, c, ref[(t - (n - 1)) % volta], w * w * (3 - 2 * w))


def recolher(a, k, quais='ABC'):
    """Encolhe as lâminas longas pela escala do osso, como a Riot faz ao trocar de arma."""
    for i in E.ids(rf'_Weapon[{quais}]_1$'):
        p = a.W[:, i, :3, 3]
        G = np.tile(np.eye(4) * [k, k, k, 1], (a.n, 1, 1))
        G[:, :3, 3] = p * (1 - k)
        a._aplicar(i, G)


RECOLHE = {'run_fast': (.01, 'ABC'), 'haste': (.01, 'ABC'), 'taunt': (.01, 'ABCD')}


def atuar(curto, base):
    f, _ = NOVOS[curto]
    a = f(E, base).fazer()
    if curto in RECOLHE:
        recolher(a, *RECOLHE[curto])
    return a


def ler(nome, orig=True):
    rel = P.anims()[nome]
    x = fm.ler_anm(P.orig(rel) if orig else P.novo(rel), E.sk)
    v = direcao.VOLTAS.get(nome.removeprefix('zed_skin13_'), 1) if orig else 1
    return x if v == 1 else (*(np.concatenate([y[:-1]] * (v - 1) + [y]) for y in x[:3]), *x[3:])


PELE = {}
BRACO = r'^{}_(Elbow|Hand|Thumb.|Index.|Middle.|Ring.|Pinky.|Weapon[^D].*|Blob.)$'


def pele():
    if not PELE:
        from forja.contato import Pele
        from forja.imagens import Modelo
        PELE[0] = Pele(Modelo(P))
    return PELE[0]


def volumes():
    s = pele()
    return [s.parte('^(Spine[123]|RootUpper|Root_lower|Neck|[LR]_(Hip|KneeUpper|KneeLower|Foot))$', ('Suit_MAT', 'Skin13_Mat'), 2),
            s.parte('^(Head|Jaw)$', ('Suit_MAT', 'Skin13_Mat'))]            # o pescoço sobe por dentro do crânio: volumes separados


def soltar_tentaculos(T, R, S, vis, ciclo):
    """Último acerto, com a pose que vai para o arquivo: `fluir` alisa a cadeia e a põe de volta dentro do braço."""
    s, W = pele(), E.fk(T, R, S)
    corpo = volumes()
    corpo[0] = np.r_[corpo[0], s.parte('^[LR]_(Shoulder|Elbow|Hand|Weapon[^D].*|Blob.)$', passo=3)]
    for js, graus in (((1, 2, 3), (3, 6, 10, 15, 22, 30)), ((2, 3, 4), (4, 9, 15, 22, 32)), ((1, 2), (8, 16, 26, 38, 52))):
        W = contato.desviar(s, W, [(s.parte(f'^{t}_[2-6]$', passo=2), [E.id(f'{t}_{j}') for j in js]) for t in TENT], corpo, vis, ciclo, .010, 10, graus=graus, melhora=.95)
    return E.para_local(W, (T, R, S), E.ids('^Tent_'))


def desencostar(W, curto, ciclo, vis, fase, recuo=None):
    """fase 'corpo': pés no chão e braços fora do tronco e das coxas. 'gosma': tentáculos, língua e fios, já com os braços no lugar."""
    s = pele()
    corpo = volumes()
    tronco_ = corpo[0]
    if fase == 'corpo':
        m = []
        for l in 'LR':
            armas = [i for i in E.ids(rf'^{l}_(Weapon[^D]|Blob)') if not E.nomes[E.pai[i]][2:].startswith(('Weapon', 'Blob'))]
            m.append((s.parte(BRACO.format(l), passo=3), [(E.id(f'{l}_Shoulder'), .45), (E.id(f'{l}_Elbow'), .55), *((i, .6) for i in armas)]))
        if curto in RAPIDO:                                      # corrida: 3 cm de contato viravam 60 cm de desvio e o braço desenhado sumia. Aqui o acerto é só um retoque
            return contato.afastar(s, W, m, corpo, vis, ciclo, suave=3., maximo=9.)
        W = contato.afastar(s, W, m, corpo, vis, ciclo)
        m = [(s.parte(BRACO.format(l), passo=2), [E.id(f'{l}_Shoulder'), E.id(f'{l}_Elbow')]) for l in 'LR']
        W = contato.desviar(s, W, m, corpo, vis, ciclo)
        m = [(s.parte(BRACO.format(l)), j) for l, (_, j) in zip('LR', m)]                   # acabamento com todos os pontos, os mesmos da revisão
        for graus, rampa in (((3, 6, 10, 15, 22, 32), 7), ((3, 7, 12, 18, 26), 8)):       # cada volta parte da pose que a anterior deixou
            W = contato.desviar(s, W, m, corpo, vis, ciclo, .010, rampa, graus=graus, melhora=.93)
        return W
    tronco = s.parte('^(Spine[123]|RootUpper|L_Clavicle|R_Clavicle)$', ('Suit_MAT',))
    W = contato.afastar(s, W, [(s.parte('^Lingua_[2-5]$'), [(E.id('Lingua_1'), .5), (E.id('Lingua_2'), .5), (E.id('Lingua_3'), .5)])], tronco, vis, ciclo, .012, 20)
    W, _ = contato.encolher(s, W, s.parte('^Lingua_[2-5]$'), E.id('Lingua_1'), tronco, vis, ciclo)
    m = [(s.parte(f'^{t}_[3-6]$', passo=4), [(E.id(f'{t}_{i}'), p) for i, p in ((1, .4), (2, .4), (3, .4), (4, .3))]) for t in TENT]
    membros = [np.r_[tronco_, s.parte('^[LR]_(Shoulder|Elbow|Hand|Weapon[^D].*|Blob.)$', passo=4)], corpo[1]]
    W = contato.afastar(s, W, m, membros, vis, ciclo, .01, 9, 2.)
    for js, passo, graus in (((1, 3), 3, (5, 10, 16, 24, 34)), ((2, 4), 1, (4, 8, 14, 22, 32))):
        W = contato.desviar(s, W, [(s.parte(f'^{t}_[3-6]$', passo=passo), [E.id(f'{t}_{j}') for j in js]) for t in TENT], membros, vis, ciclo, .010, 8, graus=graus, melhora=.9)
    m = [(s.parte(f'^{g}_2$'), [(E.id(f'{g}_1'), .8)]) for g in GOSMA]
    W = contato.afastar(s, W, m, corpo, vis, ciclo)
    W = contato.desviar(s, W, [(i, [j[0][0]]) for i, j in m], corpo, vis, ciclo, rampa=6, graus=(8, 16, 26, 40, 60))
    for i, j in m:                              # sem para onde girar: o fio recolhe para dentro da pele
        W, k = contato.encolher(s, W, i, j[0][0], corpo, vis, ciclo, minimo=.05)
        if recuo is not None:
            recuo[j[0][0]] = k
    return W


ESCALA = 107.                      # unidades do jogo por metro: 100 x a escala da skin


def guardar_shuriken(W, curto, crua):
    """O shuriken só existe no Q: as duas metades se juntam deitadas na palma DIREITA, giram e endurecem até a mão soltar (quadro 7.5). -> escala por osso

    `R_Shuriken` vira a âncora do efeito `Q_Forma` (04): anda com a palma, virada para onde o tiro vai, sem girar com a mão.
    """
    par = [E.id(f'{l}_Shuriken_Offset') for l in 'LR']
    if not curto.startswith('spell1_') or '_to' in curto:
        return {i: np.full(len(W), .01) for i in par}
    n, t = len(W), np.arange(len(W), dtype=float)
    R = rot((0, 0, 1), np.full(n, Animador(E, crua).rumo()[0]))
    palma = W[:, E.id('R_Middle2'), :3, 3]
    solta = palma[7] + .5 * (palma[8] - palma[7])
    # solto, escorrega para cima da linha do míssil (sai do osso do chão; 1700/s, 1 m alto, 0,7 à frente, em unidades do jogo) e em 9 é o míssil: ninguém vê a troca
    chao = E.fk(*crua)[:, E.id('Buffbone_Glb_Ground_Loc'), :3, 3]
    missil = .5 * (chao[7] + chao[8]) + ([0, 0, 100 / ESCALA] + (R[0] @ [0, -1., 0]) * ((70 + 1700 / 30 * (t - 7.5)) / ESCALA)[:, None])
    entra = np.clip((t - 7.5) / 1.5, 0, 1)[:, None]
    p = np.where(t[:, None] < 7.5, palma, (solta + (t[:, None] - 7.5) * (palma[8] - palma[7])) * (1 - entra) + missil * entra)
    k = np.interp(t, [0, 1, 3, 5, 6, 7.5, 9, 9.5, 10], [.01, .12, .55, 1.0, .92, .95, .95, .4, .01])
    G = R @ rot((0, 0, 1), -34. * t) @ rot((1, 0, 0), np.full(n, 90.))
    meio, esc = E.bind[par, :3, 3].mean(0), {}
    for l, i in zip('LR', par):
        a, A, M = E.id(f'{l}_Shuriken'), *np.tile(np.eye(4), (2, n, 1, 1))
        A[:, :3, :3], A[:, :3, 3] = R @ rot((0, 0, 1), np.full(n, 180.)), p
        M[:, :3, :3], M[:, :3, 3] = G @ orto(E.bind[i]), p + np.einsum('nij,j->ni', G, E.bind[i, :3, 3] - meio) * k[:, None]
        W[:, a], W[:, i], esc[a], esc[i] = A, M, np.ones(n), k
    return esc


# E: quanto do tentáculo já virou lâmina, por quadro. Como no Zed: aberta só no corte (0 a 4) e recolhendo aos poucos até o fim. Segurar a foice inteira por 20 quadros (0,65 s; ele: 5) foi rejeitado: "permanece muito".
FOICE_K = {'spell3': [(0, .60), (1, 1.), (2, 1.08), (4, .96), (5, .76), (6, .50), (7, .32), (8, .22), (10, .11), (12, .05), (14, .02), (15, .01)],
           **{c: [(0, .01), (6, .01)] for c in ('spell3_toidle', 'spell3_torun', 'spell3_torunfast')}}
FOICE_CURTO = .52                         # quanto do tentáculo sobra para fora quando o clipe do E acaba; as saídas partem daí


# E: para onde cada lâmina aponta: (quadro, volta em graus: 0 = esquerda dele, 90 = costas, 180 = direita; elevação). Do 15 em diante são as saídas.
# No corte (0 a 4) as duas grandes varrem o chão em roda, inclinadas; na subida uma vai ao alto e a outra desce, o corpo vira uma linha; no fim
# flutua quase parado (a Riot anda 3 a 8 cm por quadro ali) e, já na saída, as duas armam o martelo e descem com a queda. As de baixo abrem no corte e viram a cauda da subida. Tudo na horizontal o tempo todo era um avião.
FOICE_RUMO = dict(
    Tent_AE=[(0, 0, -12), (1.5, 0, -16), (3.5, 2, 12), (6, 8, 62), (8, 14, 76), (15, 20, 80), (17.5, 20, 72), (20.5, 0, 22), (22, -8, 0)],
    Tent_AD=[(0, 180, 20), (1.5, 180, 24), (3.5, 180, -4), (6, 186, -46), (8, 188, -58), (15, 184, -50), (17.5, 187, -24), (20.5, 192, 4), (22, 194, 0)],
    Tent_BE=[(0, 40, 36), (3.5, 44, 40), (6, 58, 40), (8, 66, 22), (15, 68, -6), (17.5, 62, -8), (20.5, 52, 0), (22, 50, 0)],
    Tent_BD=[(0, 140, 46), (3.5, 136, 50), (6, 122, 34), (8, 114, 12), (15, 112, -10), (17.5, 119, -10), (20.5, 128, 0), (22, 130, 0)])


def virar_foice(W, curto, g):
    """E: os tentáculos esticam em roda e a ponta deles vira lâmina. -> (W, {osso da lâmina: escala})

    Forma escrita à mão, junta por junta: quatro gomos em arco da raiz à junta da lâmina, dois por dentro do chifre de trás. A raiz puxa e a lâmina
    chega depois (o arco torce com a velocidade do giro). Nas saídas as juntas voltam para a pose de `serpentear` enquanto a lâmina murcha.
    """
    n, esc, W = len(W), {}, W.copy()
    ativo, t = curto in FOICE_K, np.arange(n, dtype=float)
    if ativo:
        k = np.interp(t, *zip(*FOICE_K[curto]))
        entra = curto == 'spell3'
        w = np.ones(n) if entra else 1 - _liso((t - 2.) / 4.)
        atraso = 34 * np.exp(-t / 1.3) - 9 * np.exp(-((t - 4) / 1.6) ** 2) if entra else 0 * t                     # chega arrastando a ponta e passa do ponto
        pressa = np.clip(-np.gradient(g) / 34, -.4, 1.2) if entra else 0 * t
        vivo = np.sin(np.pi * np.clip(t / 15, 0, 1)) if entra else 0 * t
    for i_, (nome, (osso, az, tam, incl, junta)) in enumerate(FOICE['lamina'].items()):
        i, o = E.id(osso), E.ids(f'^{nome}_')
        if not ativo:
            W[:, i], esc[i] = E.bind[i], np.full(n, .01)
            W[:, i, :3, 3] = W[:, o[4], :3, 3]
            continue
        baixo = nome[5] == 'B'                                                       # as duas de baixo são coadjuvantes: do tamanho das outras tapavam pernas e cabeça
        esc[i] = np.maximum(k * tam * (.60 if baixo else 1.), .01)
        P0 = np.vstack([E.bind[o, :3, 3], TENT[nome][-1]])
        L, r = np.linalg.norm(np.diff(P0, axis=0), axis=1), unit(np.diff(P0, axis=0))
        giro = rot((0, 0, 1), g + atraso * (1 if tam == 1 else 1.5))
        q_, az, el = np.array(FOICE_RUMO[nome], float).T
        az, el = spline(q_, np.radians(np.stack([az, el], 1)), t if entra else t + 15).T
        plano = np.einsum('nij,nj->ni', giro, np.stack([np.cos(az), np.sin(az), 0 * t], -1))
        alto = np.array([0, 0, 1.])
        fora = plano * np.cos(el)[:, None] + alto * np.sin(el)[:, None]
        N = alto * np.cos(el)[:, None] - plano * np.sin(el)[:, None]              # o 'cima' desta lâmina
        p0 = W[:, o[0], :3, 3].copy()
        eixo0 = W[:, E.id('Spine3'), :3, 3] * [1, 1, 0] * np.sin(np.abs(el))[:, None] + p0 * [0, 0, 1]      # deitada, a roda é centrada no chão do E; erguida, no peito
        h = eixo0 + fora * junta - p0
        h = h - N * (h * N).sum(1)[:, None]
        longe = np.linalg.norm(h, axis=1)
        sobe = np.array([1., .5, -.9, -.15])                        # o arco: sai para cima, passa por cima do ombro e desce até a junta
        grade_ = np.radians(np.linspace(0, 78, 40))
        beta = np.interp(-longe, -(np.cos(grade_[:, None] * sobe) * L[:4]).sum(1), grade_)
        beta = suavizar(np.clip(beta, np.radians(20), np.radians(60)), 1.2)      # a raiz anda com o peito: sem isto o arco ia de reto a dobrado num quadro
        d = np.zeros((6, n, 3))
        for j in range(4):
            b = beta * sobe[j] + np.radians(9) * vivo * np.sin(2 * np.pi * (t / 9 - .16 * j) + 1.7 * i_)
            u = np.einsum('nij,nj->ni', rot((0, 0, 1), -np.array([34, 14, -14, -12])[j] * pressa), unit(h))
            d[j] = u * np.cos(b)[:, None] + N * np.sin(b)[:, None]
        J = p0 + (d[:4] * L[:4, None, None]).sum(0)
        cabe = (FOICE['raio'] + .08 - np.linalg.norm(J[:, :2], axis=1)) / (FOICE['raio'] + .04 - FOICE['pulso'])       # o fio não passa da área do E
        esc[i] = np.minimum(esc[i], np.maximum(cabe, .01))
        v = J - eixo0
        eixo = unit(unit(v - N * (v * N).sum(1)[:, None]) + N * np.tan(np.radians(incl)))
        M = espaco_da_foice(eixo, J, N)
        for j, v in ((4, (.85, -.53, 0)), (5, (-.10, -1., 0))):                       # o fim do tentáculo é a espinha do chifre
            d[j] = M[:, :3, :3] @ unit(np.array(v))
        G, p = rot((0, 0, 1), g), p0
        for j, x in enumerate(o):
            G = G @ giro_entre(r[j], np.einsum('nji,nj->ni', G, d[j]))
            A = np.tile(np.eye(4), (n, 1, 1))
            A[:, :3, :3] = G @ E.bind[x, :3, :3]
            W[:, x] = misturar(W[:, x], A, w)
            W[:, x, :3, 3] = p
            p = p + np.einsum('nij,j->ni', orto(W[:, x] @ E.inv[x]), r[j]) * L[j]
        gomo = np.einsum('nij,j->ni', orto(W[:, o[3]] @ E.inv[o[3]]), r[3])           # na volta ela murcha apontando para onde o tentáculo já vai
        W[:, i] = espaco_da_foice(unit(eixo * w[:, None] + gomo * (1 - w)[:, None]), W[:, o[4], :3, 3], unit(N * w[:, None] + [0, 0, 1e-3])) @ np.linalg.inv(foice_no_repouso(E, nome)) @ E.bind[i]
        q = (.66 if baixo and entra else 1.) - ((.66 if baixo and entra else 1.) - FOICE_CURTO) * (_liso((t - 3.) / 6.) if entra else 1 - _liso((t - 9.) / 24.))          # a cadeia inteira encolhe para a raiz enquanto a lâmina murcha
        G = np.tile(np.eye(4), (n, 1, 1))
        G[:, :3, :3] *= q[:, None, None]
        G[:, :3, 3] = p0 * (1 - q)[:, None]
        W[:, [*o, i]] = G[:, None] @ W[:, [*o, i]]
    if ativo:
        braco_vira_foice(W, esc, entra)
    return W, esc


# Passiva e volta do R: os quatro fazem o que as garras das costas do Zed fazem. Medido na malha dele, a partir do Spine3 (`.cache/lab/garras.py`): (quadro, distância em cm, rumo, elevação).
# rumo: 0 = frente, 180 = costas, para o lado do próprio braço; elevação + = para cima. Passiva: recolhidas nas costas até o 5, BROTAM para trás no 6, as de cima sobem por cima do ombro, as de baixo abrem de lado, e
# ESTALAM à frente em UM quadro (baixo no 9, cima no 10: 255 cm por quadro), recuam 15 % e ficam apontadas, quase paradas. Volta do R: retas e juntas para trás, uma cauda, que levanta aos poucos.
_CIMA = [(3, 42, 150, 20), (5, 38, 155, 16), (6, 86, 160, 13), (7, 96, 153, 34), (8, 104, 143, 46), (9, 136, 70, 60), (10, 272, 7, 3), (11, 238, 6, 11), (12, 228, 6, 13), (14, 222, 7, 14), (23, 214, 8, 14), (27, 200, 14, 22), (30, 160, 60, 45), (33, 130, 120, 52)]
_BAIXO = [(3, 40, 135, -30), (5, 36, 140, -40), (6, 97, 146, -23), (7, 134, 122, -4), (8, 148, 88, -6), (9, 242, 9, -13), (10, 204, 16, -10), (11, 193, 16, -9), (13, 187, 16, -9), (24, 183, 17, -10), (28, 176, 30, -14), (31, 150, 72, -16), (34, 125, 115, -10)]
_FORTE = lambda t, k: [(q, d * (k if 9 <= q <= 26 else 1), r, e) for q, d, r, e in t]
_CAUDA_A = [(0, 362, 176, -4), (1, 362, 176, -8), (2, 360, 176, -12), (3, 370, 175, -14), (5, 372, 175, -12), (8, 374, 175, -7), (12, 373, 176, 0), (17, 360, 176, 1), (27, 360, 176, 0)]
_CAUDA_B = [(0, 388, 166, -14), (1, 388, 166, -17), (2, 386, 167, -22), (3, 395, 163, -24), (5, 396, 162, -23), (8, 396, 162, -20), (12, 393, 163, -15), (17, 382, 163, -16), (27, 385, 163, -15)]
GARRAS = {      # braço: (tabela, atraso em quadros, (entra: de, até), (sai: de, até))
    'attackpass': dict(Tent_AE=(_CIMA, 0, (0, 3), (28, 38)), Tent_AD=(_CIMA, .0, (0, 3), (30, 40)), Tent_BE=(_BAIXO, 0, (0, 3), (29, 39)), Tent_BD=(_BAIXO, .0, (0, 3), (31, 41))),
    'attackpass2': dict(Tent_AE=(_FORTE(_CIMA, 1.08), 0, (0, 3), (25, 35)), Tent_BE=(_FORTE(_BAIXO, 1.24), 0, (0, 3), (27, 37))),          # na 2 só o lado esquerdo bate, na 3 só o direito, e os dois mais longe
    'attackpass3': dict(Tent_AD=(_FORTE(_CIMA, 1.10), 0, (0, 3), (25, 35)), Tent_BD=(_FORTE(_BAIXO, 1.18), 0, (0, 3), (27, 37))),
    'spell4_dash': dict(Tent_AE=(_CAUDA_A, 0, (-2, -1), (90, 99)), Tent_AD=(_CAUDA_A, .4, (-2, -1), (90, 99)), Tent_BE=(_CAUDA_B, .7, (-2, -1), (90, 99)), Tent_BD=(_CAUDA_B, 1., (-2, -1), (90, 99)))}


def garras(W, curto, g):
    """Escreve a forma dos braços de GARRAS por cima da pose de `serpentear`, com peso. -> W. Cada braço é uma curva só (sai das costas, passa por fora do corpo e aponta), redividida nas seis juntas;
    o comprimento muda por escala da cadeia inteira: é assim que ele brota e estica no estalo."""
    n, t = len(W), np.arange(len(W), dtype=float)
    if curto not in GARRAS:
        return W
    W, giro, s = W.copy(), rot((0, 0, 1), g), W[:, E.id('Spine3'), :3, 3]
    for i_, (nome, (tab, atraso, entra, sai)) in enumerate(GARRAS[curto].items()):
        o, lado, alto = E.ids(f'^{nome}_'), 1 if nome[6] == 'E' else -1, nome[5] == 'A'
        P0 = np.vstack([E.bind[o, :3, 3], TENT[nome][-1]])
        L, r = np.linalg.norm(np.diff(P0, axis=0), axis=1), unit(np.diff(P0, axis=0))
        w = _liso((t - entra[0]) / (entra[1] - entra[0])) * (1 - _liso((t - sai[0]) / (sai[1] - sai[0])))
        q_, d, rumo, el = np.array(tab, float).T
        d, rumo, el = (np.interp(t - atraso, q_, x) for x in (d / 100, np.radians(rumo), np.radians(el)))
        firme = np.clip((t - 11) / 4, 0, 1) if tab[0][0] else np.ones(n)
        rumo, el = rumo + firme * np.radians(1.6) * np.sin(2 * np.pi * t / 17 + 1.9 * i_), el + firme * np.radians(1.8) * np.sin(2 * np.pi * t / 13 + 2.3 * i_)          # vivo, não parado: 1 a 5 cm por quadro, como as dele
        dire = np.stack([lado * np.sin(rumo) * np.cos(el), -np.cos(rumo) * np.cos(el), np.sin(el)], -1)
        raiz = W[:, o[0], :3, 3].copy()
        X = s + np.einsum('nij,nj->ni', giro, dire * d[:, None])
        frente = _liso((np.radians(135) - rumo) / np.radians(110))[:, None]                # 0 = para trás, reta; 1 = passa por fora do corpo e aponta
        saida = unit(np.einsum('nij,nj->ni', giro, dire * (1 - frente) + frente * np.array([lado * (.55 if alto else 1.), .10 if alto else .30, .80 if alto else -.10])))
        ponta = unit(np.einsum('nij,nj->ni', giro, dire * (1 - frente) + frente * unit(np.stack([0 * t, -np.ones(n), -.25 * np.ones(n) if alto else .05 * np.ones(n)], -1))))
        D = np.linalg.norm(X - raiz, axis=1)[:, None]
        a, b = D * (.33 - .06 * frente), D * (.33 + .05 * frente)
        u = np.linspace(0, 1, 40)[None, :, None]
        c = [p[:, None] for p in (raiz, raiz + saida * a, X - ponta * b, X)]
        Q = (1 - u) ** 3 * c[0] + 3 * u * (1 - u) ** 2 * c[1] + 3 * u ** 2 * (1 - u) * c[2] + u ** 3 * c[3]
        cur = np.concatenate([W[:, o][:, :, :3, 3], (W[:, o[-1]] @ E.inv[o[-1]] @ np.r_[P0[-1], 1])[:, None, :3]], 1)
        onda_ = (.05 if not tab[0][0] else .02) * np.sin(2 * np.pi * (t[:, None] / 8 - .9 * u[0, :, 0]) + 1.7 * i_) * np.sin(np.pi * u[0, :, 0] * .5) * (1 - u[0, :, 0] ** 6)          # ondula ao vento, a ponta no lugar
        Q[..., 2] += onda_
        acum = np.cumsum(np.r_['1', np.zeros((n, 1)), np.linalg.norm(np.diff(Q, axis=1), axis=2)], 1)
        f = np.r_[0, np.cumsum(L)] / L.sum()
        N = np.stack([np.stack([np.interp(f * acum[k, -1], acum[k], Q[k, :, j]) for j in range(3)], -1) for k in range(n)])
        # mistura em volta da raiz: direção de cada gomo e tamanho separados (pelo meio dos pontos a peça encolheria atravessando o corpo)
        g0, g1 = np.diff(cur, axis=1), np.diff(N, axis=1)
        k0, k1 = np.linalg.norm(g0, axis=2).sum(1) / L.sum(), np.linalg.norm(g1, axis=2).sum(1) / L.sum()
        k = np.exp((1 - w) * np.log(np.maximum(k0, .05)) + w * np.log(np.maximum(k1, .05)))
        lado_ = np.einsum('nij,j->ni', giro, np.array([lado, .35, .1]))
        ds = unit((1 - w)[:, None, None] * unit(g0) + w[:, None, None] * unit(g1) + (.9 * w * (1 - w))[:, None, None] * lado_[:, None])
        G, p = giro.copy(), raiz
        for j, x in enumerate(o):
            G = G @ giro_entre(r[j], np.einsum('nji,nj->ni', G, ds[:, j]))
            R0 = orto(W[:, x] @ E.inv[x])
            R0 = giro_entre(np.einsum('nij,j->ni', R0, r[j]), ds[:, j]) @ R0
            A, B = np.tile(np.eye(4), (2, n, 1, 1))
            A[:, :3, :3], B[:, :3, :3] = R0 @ E.bind[x, :3, :3], G @ E.bind[x, :3, :3]
            M = misturar(A, B, w)
            M[:, :3, :3] *= (k / np.maximum(np.linalg.norm(M[:, :3, 0], axis=1) / np.linalg.norm(E.bind[x, :3, 0]), 1e-6))[:, None, None]
            M[:, :3, 3] = p
            W[:, x] = np.where((w > 1e-4)[:, None, None], M, W[:, x])
            p = p + ds[:, j] * (L[j] * k)[:, None]
    return W


BRACO_K = {True: ([(0, .55), (1, 1), (4, 1), (5, .90), (6, .70), (7, .48), (8, .30), (10, .09), (11.5, 0), (15, 0)], [(0, .55), (1, .12), (2, .01), (5, .02), (7, .22), (9, .58), (11, .90), (12.5, 1.), (15, 1)]),          # entrada: quanto o braço já é lâmina; tamanho da mão
           False: ([(0, 0), (8, 0)], [(0, 1), (8, 1)])}


def braco_vira_foice(W, esc, entra):
    """E: o braço vira a lâmina grande do seu lado, como no Zed: estica reto até o chifre e a mão se desfaz nele; na queda encolhe e a mão brota. Muda W e `esc`.

    O osso do ombro estica no próprio eixo x (escala que o cotovelo herda); por isso o braço fica reto enquanto é lâmina."""
    t = np.arange(len(W), dtype=float)
    k, mao = (np.interp(t, *zip(*x)) for x in BRACO_K[entra])
    for l, nome in (('L', 'Tent_AE'), ('R', 'Tent_AD')):
        om, co, pu = (E.id(f'{l}_{x}') for x in ('Shoulder', 'Elbow', 'Hand'))
        comp = sum(np.linalg.norm(E.bind[b, :3, 3] - E.bind[a, :3, 3]) for a, b in ((om, co), (co, pu)))
        p = W[:, om, :3, 3].copy()
        i = E.id(FOICE['lamina'][nome][0])
        F = W[:, i] @ E.inv[i] @ foice_no_repouso(E, nome)                                 # espaço da lâmina: x = para fora
        alvo = F[:, :3, 3] + F[:, :3, 0] * (FOICE['pulso'] + .10) - p
        longe = np.linalg.norm(alvo, axis=1)
        for a, b in ((om, co), (co, pu)):                                  # vira o segmento para a lâmina; tudo abaixo vai junto
            seg = unit(W[:, b, :3, 3] - W[:, a, :3, 3])
            G = giro_entre(seg, unit(seg * (1 - k)[:, None] + unit(alvo) * k[:, None]))
            M = em_torno(G, W[:, a, :3, 3].copy())
            for x in sorted({a, *E.descendentes(a)}):
                W[:, x] = M @ W[:, x]
        estica = 1 + (np.maximum(longe / comp, 1) - 1) * k
        esc[om] = np.stack([estica, 1 + .12 * k, 1 + .12 * k], 1)
        esc[co] = np.ones(len(W))
        esc[pu] = mao
        for x in E.ids(f'^Gos_B{"E" if l == "L" else "D"}_1$'):                    # espinhos do antebraço: esticados viravam entulho
            esc[x] = np.maximum(1 - k, .01)


# O rosto atua em todo clipe, não só nos escritos à mão: [(quadro, graus de boca)]; quadro negativo conta do fim. O repouso já é entreaberto.
BOCA = {'death': [(0, 8), (4, 40), (16, 32), (40, 14), (70, 30), (92, 34), (99, 20), (112, 24), (-1, 24)],         # urra, perde a força, última golfada, e PARA
        'spell4_leadin': [(0, 8), (10, 2), (-1, 34)], 'spell4_dash': [(0, 34), (6, 40), (-1, 12)],
        'channel_windup': [(0, 8), (12, 0), (24, 30), (-1, 24)], 'channel': [(0, 24), (-1, 24)],
        'recall': [(0, 8), (20, 3), (60, 16), (110, 5), (148, 30), (170, 12), (-1, 12)], 'recall_winddown': [(0, 12), (14, 26), (28, 4), (-1, 8)],
        'respawn': [(0, 10), (84, 12), (100, 38), (112, 30), (-1, 8)],
        'spinningshuriken': [(0, 8), (30, 2), (-1, 8)]}


def boca(curto, n, ciclo):
    """Curva da mandíbula nos clipes da Riot: atuação (BOCA) + respiração que nasce e morre com o clipe, para a emenda não saltar."""
    t = np.arange(n) / max(1, n - 1)
    k = BOCA.get(curto, [(0, 8), (-1, 8)])
    k = {(q if q >= 0 else n - 1): v for q, v in k if q < n - 1}
    r = curva(n, sorted(k.items()))
    env = np.ones(n) if ciclo else np.sin(np.pi * t) ** .7
    if curto == 'death':
        env = env * np.clip((90 - np.arange(n)) / 40, 0, 1)
    r = r + env * (2.2 if curto in ('channel', 'channel_windup') else 3.5) * np.sin(2 * np.pi * max(1, round(n / 34)) * t)
    if curto in ABRE:                           # o Zed está à mostra: a boca é dele, e quem a anima é a Riot
        r = r * (1 - np.clip(fase(n, ABRE[curto]), 0, 1))
    return r


def firmar_mao(R, S, curto):
    """Enquanto a lâmina da Riot cobre a mão (encolhida), a rotação gravada é lixo: vale a dos quadros bons vizinhos."""
    for l in 'LR':
        i = E.id(l + '_Hand')
        ruim = np.convolve(S[:, i].min(1) < .6, np.ones(5), 'same') > 0
        if curto in NOVOS or not ruim.any() or ruim.all():
            continue
        bom = np.flatnonzero(~ruim)
        for j in E.descendentes(i):
            q = R[:, j].copy()
            for k in range(1, len(q)):
                q[k] *= 1 if q[k] @ q[k - 1] >= 0 else -1
            q = np.stack([np.interp(np.arange(len(q)), bom, q[bom, k]) for k in range(4)], -1)
            R[:, j] = q / np.linalg.norm(q, axis=1, keepdims=True)


def firmar_dedos(T, curto):
    """Dedo não translada: onde a Riot encolhia a mão embaixo da lâmina, a posição gravada é lixo e a mão devolvida rasgava."""
    for i in E.ids(r'^[LR]_(Thumb|Index|Middle|Ring|Pinky)\d$'):
        T[:, i] = mestre('idle1')[0][0][0, i]     # a mesma em todos os clipes da Riot


# quem bate em cada golpe: a mão que vira garra
MAOS = {'attack1': 'R', 'attack2': 'L', 'attack3': 'L', 'attack4': 'R', 'attackpass': 'LR', 'attackpass2': 'LR', 'attackpass3': 'LR', 'attack_r': 'LR'}      # canalizando ele não bate: mão comum, que cabe perto do rosto e da coxa
GARRA_MAO, GARRA_DEDO = .95, .50                 # quanto a mão e a ponta dos dedos (com a unha) crescem
LEQUE = {'Thumb': 24, 'Index': 17, 'Middle': 2, 'Ring': 13, 'Pinky': 28}     # graus que cada dedo abre
OLHO_JOGO = np.array([-.10, -.45, .89])            # as costas da mão apontam para cá: a câmera olha de cima


def _liso(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def dorso(l):
    """(normal das costas da mão, eixo pulso -> dedo médio) no repouso."""
    p = {k: E.bind[E.id(f'{l}_{k}'), :3, 3] for k in ('Hand', 'Index1', 'Middle1', 'Pinky1')}
    d = unit(p['Middle1'] - p['Hand'])
    return unit(np.cross(p['Index1'] - p['Pinky1'], d)) * (1 if l == 'L' else -1), d


def curva_garra(curto, n, fim_riot):
    """0 = mão comum, 1 = garra inteira. Brota em 2 quadros, passa do tamanho na antecipação e na batida, recolhe na volta."""
    t = np.arange(n, dtype=float)
    if '_to' in curto:                             # corte para a corrida logo depois da batida: ainda aberta, fecha correndo
        return 1.08 * (1 - _liso((t - (9 if curto[:7] in SEGURA else 2)) / 8.))              # quem bate e anda leva a garra aberta nos primeiros passos
    if curto == 'channel':
        return np.ones(n)
    if curto in SEGURA:
        fim_riot = max(fim_riot, 33)               # a pose fica até o 26: a garra não pode encolher no meio dela
    k = .25 + .75 * _liso(t / 2.5) + .14 * np.exp(-((t - 4) / 2.) ** 2) + .16 * np.exp(-((t - 8) / 2.4) ** 2)
    return k * (1 - _liso((t - fim_riot + 5) / 12.))


def guardar_lamina(T, R, S, curto):
    """O simbionte não saca lâmina: a MÃO que bate vira uma garra enorme, de dedos abertos. -> (R, {lado: curva})

    Os ossos de lâmina da Riot só ainda mexem a gosma do antebraço (Weapon1/2, Blob): abrem e fecham no tempo dela.
    """
    n, t = len(S), np.arange(len(S))
    if curto.startswith(('spell4', 'respawn')):                                      # corpo encolhido em bola: os espinhos do antebraço entravam na coxa
        S[:, E.ids('_Weapon0$')] = .01
    golpe = curto.startswith(('attack', 'channel')) and '_to' not in curto
    for l in 'LR':                                                      # a Riot encolhe a mão que a lâmina engole
        S[:, E.id(l + '_Hand')] = 1
    fim = {}
    for i in E.ids(r'_(Weapon[ABC]_1|Weapon1_Bot|Weapon2|Blob1)$'):
        k = np.zeros(n)
        abre = np.flatnonzero(S[:, i].min(1) > .5)
        if 'Weapon' in E.nomes[i] and E.nomes[i][-3] in 'ABC' and len(abre):
            fim[E.nomes[i][0]] = max(fim.get(E.nomes[i][0], 0), abre[-1])
        if len(abre) and golpe:
            a, b = abre[0], abre[-1]
            if curto == 'channel':                                      # já chega aberta e fica
                k[:] = 1
            else:
                u = np.clip((t - max(1, a - 2)) / 4., 0, 1)
                k = u * u * (3 - 2 * u) + .07 * np.exp(-((t - max(1, a - 2) - 5) / 1.6) ** 2)
                if b < n - 1:
                    v = np.clip((t - b + 3) / 7., 0, 1)
                    k = k * (1 - v * v * (3 - 2 * v))
        elif len(abre) and abre[0] <= 2 and curto.startswith('attack'):  # corte para a corrida no meio do golpe
            v = np.clip(t / 7., 0, 1)
            k = 1 - v * v * (3 - 2 * v)
        k = np.maximum(k, .01)[:, None]
        cheio = np.median(S[abre, i], 0) if len(abre) else np.ones(3)
        S[:, i] = cheio * k
        for j in E.ids('.'):                                            # segunda junta: atrasa dois quadros enquanto brota
            if E.pai[j] == i and golpe and len(abre) and curto != 'channel':
                w = np.clip((t - max(1, abre[0] - 2) - 1) / 5., .25, 1)
                S[:, j] = np.median(S[abre, j], 0) * w[:, None]
    S[:, E.ids(r'_Weapon[ABC]_1$')] = .01                        # nesses ossos hoje só mora a lâmina do E: aberta aqui, ela empurraria o braço no contato
    base = curto.split('_to')[0].replace('attackpassive', 'attackpass')
    garra = {l: curva_garra(curto, n, fim.get(l, int(n * .65))) for l in MAOS.get(base, '')}
    repouso = E.para_local(E.bind[None])[1][0]
    for l, k in garra.items():
        S[:, E.id(l + '_Hand')] = 1 + GARRA_MAO * k[:, None]
        for d in LEQUE:
            S[:, E.id(f'{l}_{d}2')] = 1 + GARRA_DEDO * np.roll(k, 1)[:, None] if n > 1 else 1      # a unha cresce um quadro depois da mão
            S[0, E.id(f'{l}_{d}2')] = 1 + GARRA_DEDO * k[0]
            for i in (E.id(f'{l}_{d}1'), E.id(f'{l}_{d}2')):           # os dedos saem do punho fechado e abrem
                q = np.where((R[:, i] @ repouso[i] < 0)[:, None], -repouso[i], repouso[i])
                w = np.clip(k, 0, 1)[:, None] * .85
                q = R[:, i] * (1 - w) + q * w
                R[:, i] = q / np.linalg.norm(q, axis=1, keepdims=True)
    if garra:
        a = Animador(E, (T, R, S))
        for l, k in garra.items():
            N, eixo = dorso(l)
            meio = E.bind[E.id(f'{l}_Middle1'), :3, 3]
            for d, graus in LEQUE.items():
                v = E.bind[E.id(f'{l}_{d}1'), :3, 3]
                lado = v - (meio if d != 'Middle' else E.bind[E.id(f'{l}_Ring1'), :3, 3])
                sinal = np.sign(np.cross(N, eixo) @ lado) or 1.
                a.girar_local(E.id(f'{l}_{d}1'), N, sinal * graus * np.clip(k, 0, 1.15))
        R = a.saida()[1]
    return R, garra


def firmar_bracos(R):
    """Média no tempo dos ombros e cotovelos, sem mexer no primeiro quadro (a emenda com o golpe)."""
    n = len(R)
    peso = np.clip(np.arange(n) / 2., 0, 1)[:, None]
    for i in E.ids(r'^[LR]_(Shoulder|Elbow)$'):
        q = R[:, i].copy()
        for k in range(1, n):
            q[k] *= 1 if q[k] @ q[k - 1] >= 0 else -1
        m = q * (1 - peso) + suavizar(q, 1.6) * peso
        R[:, i] = m / np.linalg.norm(m, axis=1, keepdims=True)


def virar_garra(a, garra, ciclo):
    """Gira o pulso em volta do próprio eixo até a palma da garra aparecer de chapa: de perfil ela vira um risco."""
    for l, k in garra.items():
        i = E.id(l + '_Hand')
        N, eixo = dorso(l)
        G = orto(a.W[:, i] @ E.inv[i])
        n_, d = unit(G @ N), unit(G @ eixo)
        alvo = unit(OLHO_JOGO - d * (d @ OLHO_JOGO)[:, None])
        graus = np.degrees(np.arctan2((np.cross(n_, alvo) * d).sum(1), (n_ * alvo).sum(1)))
        graus = np.degrees(np.unwrap(np.radians(graus)))
        graus -= 360 * np.round(np.median(graus[k > .5] if (k > .5).any() else graus) / 360)     # a volta mais curta durante o golpe
        graus = suavizar(np.clip(graus, -175, 175), 1.6, ciclo) * np.clip(k, 0, 1)
        cot = E.id(l + '_Elbow')                                   # o antebraço leva parte da torção: só no pulso, a pele torcia como bala
        osso = unit(a.W[:, i, :3, 3] - a.W[:, cot, :3, 3])
        G = np.stack([rot(x, g) for x, g in zip(osso, .45 * graus)])
        a._aplicar(cot, em_torno(G, a.W[:, cot, :3, 3].copy()))
        a.girar_local(i, eixo, .55 * graus)


# para onde os dedos apontam enquanto a pose do golpe fica: (para fora, para a frente, para baixo). O braço termina descendo, e vista de cima a garra virava um toco
CRAVA = {'attack1': (.55, .85, .22), 'attack3': (-.10, 1., .12)}


def espalmar(a, garra, curto):
    """Na pose que fica, o pulso dobra: a palma espalma rente ao chão, dedos em leque de chapa para a câmera. O antebraço não muda."""
    base = curto.split('_to')[0]
    if base not in CRAVA:
        return
    t = np.arange(a.n, dtype=float)
    w = 1 - _liso((t - 8) / 8.) if '_to' in curto else _liso((t - 8.6) / 2.4) * (1 - _liso((t - 26) / 8.))
    fora, frente, baixo = CRAVA[base]
    for l in garra:
        i = E.id(l + '_Hand')
        N, eixo = dorso(l)
        G = orto(a.W[:, i] @ E.inv[i])
        x = a.W[:, i, :3, 3].copy()
        lado = -1 if l == 'L' else 1                                    # a mão direita terminou cruzada, do lado esquerdo do corpo
        d1 = unit(np.array([lado * fora, -frente, -baixo]))
        n1 = unit(OLHO_JOGO - d1 * (d1 @ OLHO_JOGO))
        B0, B1 = np.stack([eixo, N, np.cross(eixo, N)], 1), np.stack([d1, n1, np.cross(d1, n1)], 1)
        falta = quat((B1 @ B0.T)[None] @ np.swapaxes(G, 1, 2))          # giro que leva a mão de agora à mão espalmada
        falta *= np.where(falta[:, 3:] < 0, -1, 1)
        ang = 2 * np.arccos(np.clip(falta[:, 3], -1, 1))
        eixo_ = unit(falta[:, :3] + 1e-9)
        g = np.minimum(np.degrees(ang), 95) * w                         # pulso de gente não passa muito disto; o resto fica
        a._aplicar(i, em_torno(np.stack([rot(e_, k_) for e_, k_ in zip(eixo_, g)])[:, :3, :3], x))


def um(nome):
    """Faz e grava um clipe. -> resumo."""
    curto = nome.removeprefix('zed_skin13_')
    T, R, S, fps, tem = ler(nome)
    ciclo = curto in NOVOS and NOVOS[curto][1] or bool(np.abs((R[0] * R[-1]).sum(-1)).min() > .9995 and len(T) > 5)
    extra, crua = '', (T, R, S)
    if curto in NOVOS:
        a = atuar(curto, (T, R, S))
        T, R, S = a.saida()
        extra = f' NOVO {a.fora or ""}'
        if curto in SAI:
            T, R, S = do_golpe(T, R, S, curto)
        if curto in FREIA:                                      # a passada em curso termina por baixo da freada
            ref, w = mestre(FREIA[curto])[1], np.clip(1 - np.arange(len(T)) / 7, 0, 1)
            q = (fase_central(FREIA[curto]) + np.arange(len(T))) % (len(ref[0]) - 1)
            T, R, S = fundir(tuple(x[q] for x in ref), (T, R, S), np.repeat(1 - (w * w * (3 - 2 * w))[:, None], len(E), 1))
        if curto in PASSA:
            T, R, S = correndo(T, R, S, *PASSA[curto])
        elif curto in ('spell1_toidle', 'spell3_toidle'):       # encosta no parado no quadro em que o jogo espera
            T, R, S, lig = ligar(curto, T, R, S, crua, (True,))
            extra += lig
    else:
        a = Animador(E, crua)
        f = LEVE.get(curto, 1.)
        if f:                                   # a ação é da Riot, o corpo é do simbionte
            a.encarnar(baixa=.0, curva=11., forca=f)          # sem baixar o quadril: a altura na tela é a do Zed
        if curto in ABRE_BRACO:                 # pose da Riot em que o braço largo não cabe: o ombro dá espaço antes do contato
            sobe, avanca, fora = ABRE_BRACO[curto]
            for l in 'LR':
                a.clavicula(l, sobe, avanca)
                a.girar(E.id(l + '_Shoulder'), (0, 1, 0), -fora * (1 if l == 'L' else -1))
        if f or curto in ABRE_BRACO:
            T, R, S = a.saida()
        a = Animador(E, (T, R, S))
        a.mandibula(boca(curto, a.n, ciclo))
        T, R, S = a.saida()
        if curto in TROCA:
            T, R, S = entre_ciclos(mestre(TROCA[curto][0])[1], mestre(TROCA[curto][1])[1], len(T))
        else:
            T, R, S, extra = ligar(curto, T, R, S, crua)         # depois da boca: ela também encosta na do ciclo de destino
            if curto in SAI:
                T, R, S = do_golpe(T, R, S, curto)
        if curto in PASSA:
            T, R, S = correndo(T, R, S, *PASSA[curto])
        if curto in COMECA:
            f = fase_central(COMECA[curto]) if COMECA[curto] != 'idle1' else 0
            T, R, S = pose_final(E, T, R, S, tuple(x[f] for x in mestre(COMECA[curto])[1]), min(10, len(T) // 3), False)
    vis = pele().m.mostra(curto, range(len(T)))
    firmar_mao(R, S, curto)
    firmar_dedos(T, curto)
    R, garra = guardar_lamina(T, R, S, curto)   # antes do contato: mão que a Riot encolhe e nós devolvemos também ocupa lugar
    a = Animador(E, (T, R, S))
    expressoes.rosto(E, a, curto, ciclo)
    pl = pele()
    rosto.levantar_queixo(a, pl, pl.parte('^Jaw$', 'Suit_MAT'), pl.parte('^(Spine[123]|[LR]_Clavicle)$', ('Suit_MAT', 'Skin13_Mat')), vis, ciclo, ('Suit_MAT',))
    if curto not in ('death', 'spell4_dash'):                    # no R ele sai de DENTRO do chão e voa: pisar puxava os pés para cima do corpo
        contato.pisar(a, pele(), ciclo=ciclo)
    a.W = desencostar(a.W, curto, ciclo, vis, 'corpo')
    virar_garra(a, garra, ciclo)
    espalmar(a, garra, curto)
    a.mexidos |= {E.id(f'{l}_{o}') for l in garra for o in ('Elbow', 'Hand')}
    a.mexidos |= set(E.ids(r'^[LR]_(Shoulder|Elbow|Weapon[^D].*|Blob.)$'))
    T, R, S = a.saida()
    if curto.startswith('attack') and '_to' in curto:          # no corte para a corrida o desvio do braço ligava e desligava: tranco de 160 cm
        firmar_bracos(R)
        W = E.fk(T, R, S)                                      # alisar devolve a mão para dentro da coxa: o acerto vem DEPOIS, com rampa larga para não virar tranco
        m = [(pele().parte(BRACO.format(l)), [E.id(f'{l}_Shoulder'), E.id(f'{l}_Elbow')]) for l in 'LR']
        W = contato.desviar(pele(), W, m, volumes(), vis, ciclo, .010, 9, graus=(3, 6, 10, 15, 22, 30), melhora=.95)
        T, R, S = E.para_local(W, (T, R, S), E.ids(r'^[LR]_(Shoulder|Elbow)$'))
    W = E.fk(T, R, S)
    if curto in NOVOS:
        g = Animador(E, crua).rumo() if curto.startswith('spell3') else emotes.volta_da_danca(len(T)) if curto == 'dance' else np.zeros(len(T))
        if curto.startswith('spell3_torun'):
            g = rumo_da_queda(g)
        if curto.startswith('spell1_') and '_to' not in curto:         # o corpo sai virado e volta: a mesma conta de `clipes.virado`
            o = Animador(E, crua).rumo()
            g = o + (np.round(o[-1] / 360) * 360 - o) * curva(len(T), [(0, 0), (len(T) * .55, 0), (len(T) - 1, 1)])
    else:
        g = suavizar(Animador(E, crua).rumo(), 7, ciclo)
    solto = .5 if curto in RAPIDO else 1.
    recuo = {}
    W2 = desencostar(solto_do_golpe(para_a_corrida(acabar(W, ciclo, solto, curto, g), curto), curto), curto, ciclo, vis, 'gosma', recuo)
    W2 = olhar(abrir(W2, curto), curto, ciclo)
    aco = guardar_shuriken(W2, curto, crua)
    W2, foice = virar_foice(W2, curto, g)
    aco |= foice
    novos = [i for i in range(len(E)) if E.nomes[i].startswith(('Lingua_', 'Tent_', 'Gos_', 'Casca_'))] + [E.id(x) for x in OLHOS.values()] + list(aco)
    novos += E.ids(r'_(CritA|CritB|WeaponD)_\d$')
    tam = {i: np.linalg.norm(W2[:, i, :3, 0], axis=1) / np.linalg.norm(E.bind[i, :3, 0]) for i in E.ids('^Tent_.._1$')}
    T, R, S = E.para_local(W2, (T, R, S), novos)
    S[:, [i for i in novos if E.nomes[i].startswith(('Tent_', 'Gos_'))]] = 1
    for i, k in {**tam, **recuo}.items():
        S[:, i] = k[:, None]
    if curto in ABRE:               # a língua recolhe para dentro enquanto o rosto está aberto
        ab = np.clip(fase(len(T), ABRE[curto]) * 2.5, 0, 1)
        S[:, E.id('Lingua_1')] *= (1 - .99 * ab)[:, None]
    erro = np.abs(E.fk(T, R, S)[:, novos, :3, 3] - W2[:, novos, :3, 3])[5:].max()       # sem a língua, que encolhe de propósito
    if curto in NOVOS and not curto.startswith('spell3'):        # no E as lâminas são de outro osso: alisar em separado as descolava do tentáculo; lá o ritmo é escrito
        dono = pele().m.dom
        T, R, sg = fluir(E, T, R, S, crua, np.bincount(dono, minlength=len(E)), ciclo,
                         ossos=E.ids(r'^(Tent|Gos|Lingua)_') if curto.startswith('attack') else None)     # no golpe o corpo TEM de estalar: só o que é solto amacia
        extra += f' liso {sg}' if sg else ''
    if ACERTA.match(curto):
        T, R, S = soltar_tentaculos(T, R, S, vis, ciclo)
    T, R, S = E.para_local(apartar(E.fk(T, R, S), curto, ciclo), (T, R, S), E.ids('^Tent_'))              # por último: o que veio antes (alisar, tirar do corpo) os punha um dentro do outro
    for i, k in aco.items():
        S[:, i] = k if k.ndim == 2 else k[:, None]
    if ciclo:
        T[-1], R[-1], S[-1] = T[0], R[0], S[0]
    if curto in ESTICA:                       # por último: qualquer alisada depois daqui apagaria um esticão de dois quadros
        T = deforma.esticar(E, T, ESTICA[curto])
    if curto in GARRAS:                       # idem: o estalo é de UM quadro
        ids = E.ids('^Tent_')
        W2 = garras(E.fk(T, R, S), curto, g)
        if curto == 'spell4_dash':                      # quatro caudas lado a lado, cada uma mais grossa que a garra do Zed: abre só o que se encosta
            FIRMES[curto] = [np.zeros(len(T)) for _ in TENT]
            W2 = apartar(W2, curto, False)
        T, R, S = E.para_local(W2, (T, R, S), ids)
        S[:, ids] = 1
        for i in E.ids('^Tent_.._1$'):
            S[:, i] = (np.linalg.norm(W2[:, i, :3, 0], axis=1) / np.linalg.norm(E.bind[i, :3, 0]))[:, None]
    if curto in NOVOS and curto.startswith('attack') or curto == 'haste_toidle':                         # a garra cresce na batida e o tronco deita: ela passava 46 cm do chão
        m = [(pele().parte(rf'^{l}_(Hand|Thumb|Index|Middle|Ring|Pinky)'), E.id(f'{l}_Shoulder')) for l in 'LR']
        T, R, S = E.para_local(contato.levantar_maos(pele(), E.fk(T, R, S), m, .0, vis), (T, R, S), [x for _, x in m])
    fm.gravar_anm(P.saida(P.anims()[nome]), T, R, S, E.sk, fps)
    return f'{curto:32s}{len(T):4d}{" ciclo" if ciclo else ""}  erro {erro * 100:.2f} cm{extra}'


MESTRES = {}


def mestre(c):
    """Pose nova e da Riot (T,R,S) de um ciclo de destino."""
    if c not in MESTRES:
        T, R, S, _, _ = ler('zed_skin13_' + c)
        a = atuar(c, (T, R, S))
        MESTRES[c] = ((T, R, S), a.saida())
    return MESTRES[c]


LEVE = {'recall': .5, 'recall_winddown': .5, 'respawn': .1, 'death': .5, 'spinningshuriken': .4, 'haste_in': .8}      # adereço na mão: postura quase intacta


ABRE_BRACO = {'channel': (0, 14, 6), 'channel_windup': (0, 12, 5), 'haste_in': (0, 4, 8), 'recall_winddown': (0, 6, 3), 'haste_toidle': (0, 5, 4)}       # graus: clavícula sobe, avança; ombro para fora


def familia(curto):
    """attack1_to_run sai de attack1; attackpassive2_to_run, de attackpass2; spell1_torun, de spell1_0."""
    c = curto.split('_to')[0].replace('attackpassive', 'attackpass')
    return [x for x in (c, c + '_0') if x in NOVOS and x != curto]


def ligar(curto, T, R, S, crua, pontas=(False, True)):
    """Se a transição da Riot começa/termina na pose de um ciclo que refizemos, encosta na pose nova."""
    ossos = [E.id(x) for x in ('Spine1', 'Spine2', 'Spine3', 'Neck', 'L_Shoulder', 'R_Shoulder', 'L_Elbow', 'R_Elbow', 'L_Hip', 'R_Hip', 'L_KneeLower', 'R_KneeLower')]
    corpo = [i for i, n in enumerate(E.nomes) if n in ('Root', 'RootUpper', 'Root_lower', 'Jaw') or n.startswith(('Spine', 'Neck', 'Head'))
             or n[2:].startswith('Weapon') or n[2:] in ('Clavicle', 'Shoulder', 'Elbow', 'Hand', 'Hip', 'KneeUpper', 'KneeLower', 'Foot', 'Toe')]
    r = ''
    for fim in pontas:
        k = -1 if fim else 0
        melhor = (99., None, 0)
        for c in (*CICLOS, *(() if fim else familia(curto))):
            o, nv = mestre(c)
            for f in range(0, len(o[0]) - 1):
                d = proximidade(E, (crua[0][k], crua[1][k]), (o[0][f], o[1][f]), ossos)
                if d < melhor[0]:
                    melhor = (d, c, f)
        if melhor[1] and melhor[1] not in CICLOS and melhor[0] > 25:       # nenhum quadro casa: emenda no fim do golpe, nunca no começo
            melhor = (melhor[0], melhor[1], len(mestre(melhor[1])[1][0]) - 1)
        if melhor[0] < (9. if melhor[1] in CICLOS else 75.):
            nv = mestre(melhor[1])[1]
            alvo = tuple(x[melhor[2]].copy() for x in nv)
            T, R, S2 = pose_final(E, T, R, S, alvo, min(12, max(3, len(T) // 3)), fim, corpo)
            r += f' {"termina" if fim else "começa"} em {melhor[1]}:{melhor[2]} ({melhor[0]:.1f}°)'
    return T, R, S, r


# Passagens: onde cada uma acaba e começa. Medido na Riot (`./f estudo transicoes`): toda passagem para a corrida acaba no quadro 0 dela, na fase certa. Até a 1.4.0 as dos
# quatro ataques acabavam a 33 graus da nossa corrida e estalavam no fim; as da corrida rápida começavam a 33-41 graus do nosso parado.
PASSA = {**CORRE, **{f'attack{i}_to_{c}': (d, *((8, 25) if i < 4 else (4, 15)), 4.5) for i in (1, 2, 3, 4) for c, d in (('run', 'run'), ('runfast', 'run_fast'))},
         'spell2_cast_move': ('run', 12, 22)}
TROCA = {'run_homeguard_trans_to_run': ('run_homeguard', 'run'), 'run_homeguard_trans_to_run_fast': ('run_homeguard', 'run_fast')}           # corrida -> corrida: a passada não quebra
COMECA = {'run_fast_in': 'idle1', 'haste_in': 'idle1'}
FREIA = {'idle_enter': 'run', 'idle_enter_fast': 'run_fast'}


def fase_central(ciclo):
    """O quadro do ciclo mais parecido com todos os outros: quem corre pode parar em qualquer passada, e daqui o salto médio é o menor."""
    return int(_entre_quadros(ciclo).mean(1).argmin())


def fase_do_golpe(golpe, desde=9):
    """O quadro do golpe de onde a passagem parte: o menor salto (quadrático) para quem sai em qualquer quadro depois da batida. Medido (`ferramentas/fase_ataque.py`): com o
    começo que a Riot escreveu para os golpes DELA o salto médio era 27 a 41 graus nos nossos; a Riot nos dela tem 14 a 27."""
    d = _entre_quadros(golpe)[desde:, desde:]
    return desde + int((d ** 2).mean(1).argmin())


def _entre_quadros(c):
    R = mestre(c)[1][1]
    ossos = [E.id(x) for x in ('Spine2', 'Neck', 'L_Shoulder', 'R_Shoulder', 'L_Elbow', 'R_Elbow', 'L_Hip', 'R_Hip', 'L_KneeLower', 'R_KneeLower')]
    return np.degrees(2 * np.arccos(np.clip(np.abs(np.einsum('aoi,boi->abo', R[:, ossos], R[:, ossos])), 0, 1))).mean(-1)


SAI = {f'{a}{i}_to_{c}': f'{b}{i}' for a, b, l in (('attack', 'attack', '1234'), ('attackpassive', 'attackpass', ('', '2', '3'))) for i in l for c in ('run', 'runfast')}
LARGA = 17         # quadros em que o golpe ainda anda por baixo da passagem: ele termina de se recolher enquanto a perna já vai (a Riot não congela a pose na troca)


SEGURA = ('attack1', 'attack2', 'attack3')      # pose do golpe segurada (`clipes.congela`): quem bate e sai andando ainda tem de VER o golpe; a corrida o apagava em 0,13 s


def _golpe(curto, n):
    """(golpe, quadros dele que tocam por baixo da passagem, peso)."""
    c = SAI[curto]
    f, t = fase_do_golpe(c, 27 if c == 'attack4' else 9), np.arange(n)          # o gancho cai no 24: antes disso as costas ainda estão no tranco do pouso
    w = np.clip(1 - t / LARGA, 0, 1)
    return c, np.minimum(f + (t * .55).round().astype(int) if c in SEGURA else f + t, len(mestre(c)[1][0]) - 1), w * w * (3 - 2 * w)


def do_golpe(T, R, S, curto):
    c, q, w = _golpe(curto, len(T))
    return fundir(tuple(x[q] for x in mestre(c)[1]), (T, R, S), np.repeat(1 - w[:, None], len(E), 1))


def solto_do_golpe(W, curto):
    """As costas também saem de onde o golpe as deixou."""
    if curto not in SAI:
        return W
    c, q, w = _golpe(curto, len(W))
    if c not in CORRIDA:
        M = E.fk(*mestre(c)[1])
        CORRIDA[c] = garras(acabar(M, False, 1., c, np.zeros(len(M))), c, np.zeros(len(M)))
    return tc.puxar(E, W, cadeias()[1:1 + len(TENT)], CORRIDA[c][q], w)


def correndo(T, R, S, ciclo, q0, q1, perna=None):
    """Do quadro q0 ao q1 a corrida (a nossa) entra por cima do clipe e manda até o fim, que é o quadro 0 dela."""
    return entrar_no_ciclo(T, R, S, mestre(ciclo)[1], q0, q1, E.ids(r'^(Root|[LR]_(Hip|Knee|Foot|Toe))' if perna else r'^[LR]_(Hip|Knee|Foot|Toe)'), quando=perna)


# quando o simbionte se abre e mostra o Zed: (fase, quadro de início, duração). Os quadros casam com os eventos de visibilidade da Riot.
ABRE = {'laugh': (10, 26, 112, 19), 'dance_leadin': (17, 22, None, 0), 'dance': (None, 0, None, 0), 'recall': (152, 30, None, 0),
        'recall_winddown': (None, 0, 8, 22), 'respawn': (None, 0, 62, 32), 'death': (0, 24, None, 0), 'idle3': (43, 26, 138, 24),
        'joke': emotes.ABRE_PIADA}      # abre em, por; fecha em, por
MOSTRA = (43, 162)          # janela do idle3 em que o Zed aparece (evento criado por nós)
DOBRAS = {'H': (52, 46, 12), 'P': (72, 78, 8), 'B': (60, 74, 0)}         # graus da dobra da raiz, da dobra da borda e queda para os ombros
ATRASO = {('H', 'E'): 0., ('H', 'D'): .20, ('P', 'E'): .16, ('P', 'D'): .28, ('B', 'E'): .32, ('B', 'D'): .40}     # meio rosto antes; o rasgo desce


def _abre(x):
    """Gosma não abre por igual: a fenda treme e segura, cede de repente, passa do ponto e assenta. x: 0..1."""
    return np.interp(x, [0, .10, .16, .24, .34, .62, .78, .90, 1], [0, .05, .03, .11, .14, .92, 1.10, .97, 1])


def fase(n, ch, atraso=0., larg=.60):
    """Abertura 0..1 (passa de 1 no estalo) e fechamento, com atraso em fração da duração total."""
    a0, da, f0, df = ch
    t = np.arange(n, dtype=float)
    a = np.ones(n) if a0 is None else _abre(np.clip(((t - a0) / da - atraso) / larg, 0, 1))
    if f0 is not None:                      # fecha ao contrário: os tentáculos puxam devagar, e a máscara bate
        x = np.clip(((t - f0) / df - (.40 - atraso) * .7) / .70, 0, 1)
        a = a * (1 - x ** 2.4 * (1 + .06 * np.sin(np.pi * x)))
    return suavizar(a, .7)


def _em(p, R=None, esc=1., mais=0.):
    """Matriz (n,4,4): gira/escala em torno do ponto p e soma um deslocamento."""
    n = max(len(np.atleast_1d(esc)), 1 if R is None else len(R), len(np.atleast_2d(mais)))
    M = np.tile(np.eye(4), (n, 1, 1))
    M[:, :3, :3] = (np.eye(3) if R is None else R) * np.broadcast_to(esc, n)[:, None, None]
    M[:, :3, 3] = p - M[:, :3, :3] @ p + mais
    return M


def abrir(W, curto):
    """Move a casca. A borda descola primeiro e enrola, a raiz vem atrás; teias seguram as metades até arrebentar; tentáculos saem da fenda."""
    n, W = len(W), W.copy()
    ch = ABRE.get(curto)
    t = np.arange(n) / max(1, n - 1)
    voltas = max(2, round(n / 32))
    pele = {}                                   # matriz de pele de cada osso da casca
    ab = {k: fase(n, ch, v) for k, v in ATRASO.items()} if ch else {}
    for k, (pai, _) in CASCA.items():
        i, j = E.id(k), E.id(pai)
        andar, l, s, borda = k[6], k[7], 1 if k[7] == 'E' else -1, k[8] == '2'
        G = W[:, j] @ (np.linalg.inv(E.bind[j]) @ E.bind[i])
        if ch:
            a = ab[andar, l]
            if not borda:                       # a raiz só cede depois que a borda já enrolou
                a = np.where(a <= 1, np.clip(a, 0, 1) ** 1.8, a)
            u = np.clip(a, 0, 1)
            f = 2 * np.pi * (voltas * t + .23 * (s > 0) + .3 * 'HPB'.index(andar) - .16 * borda)
            tremor = 3. * np.sin(np.arange(n) * 1.9 + 2 * s) * np.exp(-((a - .10) / .07) ** 2) * (a > .01)
            Rz = rot((0, 0, 1), s * (DOBRAS[andar][borda] * a + 5.5 * u * np.sin(f) + tremor))
            Rx = rot((0, 1, 0), s * DOBRAS[andar][2] * a * (not borda)) @ rot((1, 0, 0), 4. * u * np.sin(f * 1 + 1.7))
            esc = 1 - (.30 if borda else .10) * u ** 1.5 * (1 + .10 * np.sin(f + .8))         # a gosma escorre de volta para o corpo
            M = np.tile(np.eye(4), (n, 1, 1))
            M[:, :3, :3] = Rz @ Rx * esc[:, None, None]
            G = G @ M
        W[:, i] = G
        pele[k] = G @ E.inv[i]
    if not ch:                                  # fenda fechada: os ossos dela repousam colados na pétala, prontos para a emenda com um clipe que abre
        for ossos, pet, _ in VEIAS.values():
            for x in ossos:
                W[:, E.id(x)] = pele[pet] @ E.bind[E.id(x)]
        for x in PONTAS.values():
            W[:, E.id(x)] = W[:, E.id('Spine3')] @ E.inv[E.id('Spine3')] @ E.bind[E.id(x)]
        return W
    # teias: as duas pontas ficam juntas no meio, à frente do rosto, até o fio não aguentar
    for (k, l), osso in PONTAS.items():
        a, o = np.minimum(ab[k, 'E'], ab[k, 'D']), 'HP'.index(k)
        c = np.array([0, -.10, 1.97] if k == 'H' else [0, -.09, 1.53])
        corpo = W[:, E.id('Head' if k == 'H' else 'Spine3')] @ E.inv[E.id('Head' if k == 'H' else 'Spine3')]
        junto = corpo @ _em(c, mais=np.outer(np.clip(a, 0, 1), [0, -.075 - .05 * o, -.02]))
        rasga = np.clip((a - .60) / .22, 0, 1)
        rasga = rasga * rasga * (3 - 2 * rasga)
        s = 1 if l == 'E' else -1
        pend = _em(c, rot((1, 0, 0), 9 * np.sin(2 * np.pi * voltas * t + o + s)), 1., np.array([s * .055, -.03, -.05]))         # arrebentado, pende da borda
        solta = pele[f'Casca_{k}{l}2'] @ pend
        p = E.bind[E.id(osso)][:3, 3]
        u, onde = rasga[:, None], lambda M: M[:, :3, :3] @ p + M[:, :3, 3]
        fim = (onde(junto) * (1 - u) + onde(solta) * u)                  # arrebenta em um quadro: muda de lugar, não de orientação, senão os tentáculos filhos voam entre os quadros
        W[:, E.id(osso)] = junto @ E.bind[E.id(osso)]
        W[:, E.id(osso), :3, 3] = fim
    # tentáculos da fenda: brotam na tremida, chicoteiam no estalo, ficam ondulando e puxam a máscara de volta
    for q, (nome, (ossos, pet, c)) in enumerate(VEIAS.items()):
        s, a = (1 if nome[2] == 'E' else -1), np.clip(ab[nome[0], nome[2]], 0, 1)
        cresce = np.clip((a - .03) / .45, 0, 1)
        cresce = .04 + .96 * cresce * cresce * (3 - 2 * cresce)
        chicote = np.gradient(suavizar(a, 1.5)) * 260                       # graus: atraso da ponta quando a pétala corre
        M = pele[pet]
        for j, osso in enumerate(ossos):
            f = 2 * np.pi * ((voltas + q % 2) * t - .19 * j + .37 * q)
            R = rot((0, 0, 1), -s * (np.array([62, 14, -26])[j] * a + (.3 + .5 * j) * chicote) + (9 + 7 * j) * np.sin(f)) @ rot((1, 0, 0), (8 + 8 * j) * np.sin(f + 1.4) + (-6 if nome[1] == 'a' else 8) * a)
            M = M @ _em(c[j], R, cresce if j == 0 else 1.)
            W[:, E.id(osso)] = M @ E.bind[E.id(osso)]
    return W


# Altura do olho por clipe, além do que a boca pede: [(quadro, fração)]. 1 = desenho do repouso
OLHAR = {'death': [(0, 1), (4, 1.35), (18, 1.2), (40, .7), (70, .95), (99, .45), (112, .16), (-1, .12)],     # arregala com o golpe, luta, e apaga
         'recall': [(0, 1), (40, .7), (110, .5), (148, 1.25), (-1, .8)],
         'spinningshuriken': [(0, 1), (30, .6), (-1, .8)], 'idle2': [(0, 1), (30, .55), (60, 1.2), (-1, 1)], 'spell4_leadin': [(0, 1), (12, .4), (-1, 1.2)],
         'channel': [(0, .55), (-1, .55)], 'channel_windup': [(0, 1), (12, .4), (-1, .55)], 'run_fast': [(0, .68), (-1, .68)], 'run_homeguard': [(0, .68), (-1, .68)], 'haste': [(0, .68), (-1, .68)],
         'run': [(0, .85), (-1, .85)]}


def olhar(W, curto, ciclo):
    """O olho atua: aperta na antecipação do bote, arregala quando a boca abre, pisca parado, e um lado se atrasa do outro."""
    n = len(W)
    atua = expressoes.curvas(curto, n, ciclo)
    ab = np.clip(rosto.graus_da_boca(E, W) - 6, 0, 34) / 34
    antes = np.roll(ab, -6) if ciclo else np.r_[ab[6:], np.full(min(6, n), ab[-1])][:n]
    k = {(q if q >= 0 else n - 1): v for q, v in OLHAR.get(curto, [(0, 1), (-1, 1)]) if q < n - 1}
    base = curva(n, sorted(k.items()))
    if curto != 'death':
        base = base + .34 * ab - .55 * np.clip(antes - ab, 0, 1)
    if curto in ABRE:                           # a casca leva o olho consigo: desenho de repouso
        a = np.clip(fase(n, ABRE[curto]) * 6, 0, 1)
        base = base * (1 - a) + a
    h = E.id('Head')
    H = W[:, h] @ E.inv[h]
    for lado, s in (('E', 1), ('D', -1)):
        x = np.roll(base, 1) if ciclo and s < 0 else np.r_[base[:1], base[:-1]] if s < 0 else base
        if atua:                                # atuação escrita: altura e raiva saem da tabela (com a casca aberta, repouso)
            a = np.clip(fase(n, ABRE[curto]) * 6, 0, 1) if curto in ABRE else 0.
            x = atua['olho' + lado] * (1 - a) + a
            graus = atua['raiva' + lado] * (1 - a)
        elif n >= 60 and curto != 'death':      # piscada de réptil: fecha em 2 quadros, volta em 4
            for q in np.arange(38, n - 12, 97):
                x = x * (1 - .85 * np.interp(np.arange(n) - q, [-2, 0, 1, 5], [0, 1, 1, 0]))
        x = np.clip(suavizar(x, .8, ciclo), .10, 1.38)
        if not atua:
            graus = 9 * np.clip(1 - x, -.3, 1)
        b, c = E.id(OLHOS[lado]), CENTRO_OLHO * [s, 1, 1]
        fora = (c - [0, .035, 1.975]) / np.linalg.norm(c - [0, .035, 1.975])
        G = np.tile(np.eye(4), (n, 1, 1))
        G[:, :3, :3] = rot(fora, s * graus)        # apertado, o canto de dentro desce: raiva, não sono
        B = E.bind[b].copy()
        B[:3, 3] -= c
        G[:, :3, 3] = 0
        esc = np.tile(np.eye(4), (n, 1, 1))
        z = B[:3, 2] / np.linalg.norm(B[:3, 2])
        esc[:, :3, :3] += (x - 1)[:, None, None] * np.outer(z, z)
        X = G @ esc @ B
        X[:, :3, 3] += c + fora * (.004 * np.clip(x - 1, 0, 1) + .013 * np.clip(1 - x, 0, 1))[:, None]
        W[:, b] = H @ X
    return expressoes.lingua(E, W, atua) if atua else W


def so_simbionte():
    """Risada, dança, recall, morte e renascimento: a Riot troca o traje pelo Zed; aqui, no lugar, entra a casca que se abre."""
    rel = P.rel('principal', 'bin_anim')
    b = fm.ler_bin(P.orig(rel))
    n = grafo.trocar_submesh(b, {'WeaponD_MAT': None, 'Passive_Mat': None})        # pernas de aço da passiva: os braços das costas fazem esse papel
    grafo.nunca_esconder(b, 'Hands_Mat', 'Weapon0_MAT', 'Shuriken_Mat')          # a lâmina não cobre mais a mão fora do golpe; o shuriken do Q, quem mostra e esconde é a escala do osso
    assert grafo.soltar_efeito(b, 'Spell1', 'Zed_Q_Forma', 'R_Shuriken')         # efeitos nossos (gosma.novos): o Q nasce na mão, a sombra se descola do corpo
    assert all(grafo.soltar_efeito(b, c, 'Zed_W_Forma', 'Buffbone_Glb_Ground_Loc') for c in ('Spell2_Cast_Base', 'Spell2_Cast_Move'))
    grafo.mostrar(P, b, 'idle3.anm', *MOSTRA, ('Head_MAT', 'Body_MAT'), ('Suit_MAT',))
    grafo.mostrar(P, b, 'respawn.anm', None, 93, ('Head_MAT', 'Body_MAT'), ('Suit_MAT',), so_sem=True)
    assert grafo.adiar_mostra(P, b, 'respawn.anm', 114, 93)       # a cabeça vira para cima no 96: o queixo do Zed furava o pescoço já fechado
    assert grafo.adiar_mostra(P, b, 'dance_leadin.anm', 14, 17)  # antes disso o ombro do Zed ainda vem esticado do gesto
    emotes.eventos(b)                             # sem adereços da piada/dança; a piada ganha abertura
    for nome, modelo in (('Spell4_Strike', 'Spell4_Dash'), ('Attack_Spell4', 0x4209f695), ('Recall_Leadout', 'Recall_Winddown'), ('Run_Normal', 'Run_Base'), ('Idle2', 'Idle2_Base')):
        grafo.criar_clipe(b, nome, modelo)        # no lugar da skin padrão o servidor pede estes nomes: apontam para os nossos clipes
    for nome in ('Joke_KG_Win', 'Joke_KG_Loss'):
        grafo.criar_clipe(b, nome, 'Joke')        # a piada da padrão (vitória ou derrota) é a do simbionte, a mesma da 13
    grafo.trilha(P, b, E, [c[:2] for c in FISICA], TRILHA, como=COMO)      # máscaras para 254 ossos e onde a física do jogo liga (a ficha: 04)
    fm.gravar_bin(P.saida(rel), b)
    print(n, 'eventos sem as pernas de aço; idle3 ganhou a abertura')


def misturas(b):
    """Saídas das habilidades e da passiva que a Riot deixava sem tempo (ou em 0 s): as poses novas vão longe e a troca seca salta.
    Onde o grafo tem clipe de transição, ele fica. -> entradas escritas"""
    parado_ = ('Run_Base', 'Run_Fast', 'Run_Haste', 'Idle1_Base', 'Idle1', 'Run')
    acoes = ('Attack1', 'Attack2', 'Spell1', 'Spell2', 'Spell2_Cast', 'Spell3')
    saidas = {'Spell1': acoes, 'Spell2_Cast': (*parado_, *acoes), 'Spell2_Cast_Base': parado_, 'Spell2_Cast_Move': parado_, 'Spell3': acoes,
              'Spell4_Dash': (*parado_, *acoes), 'Attack_Passive': acoes, 'Crit': acoes}
    n = 0
    for e in b.entradas:
        t = fm.valor(e, 'mBlendDataTable')
        if not t:
            continue
        onde = dict(t)
        modelo = next(x for _, x in t if fm.campo(x, 'mTime') is not None)
        for a, zs in saidas.items():
            for z in (*zs, 'attackpass'):
                k = fm.H(a) << 32 | (0x728c3d54 if z == 'attackpass' else fm.H(z))
                if a == z or (a == 'Crit' and z == 'attackpass'):
                    continue
                x = onde.get(k)
                if x is None:
                    x = modelo.copiar()
                    t.append((k, x))
                c = fm.campo(x, 'mTime')
                alvo = .08 if z == 'attackpass' else .12
                if c is not None and (k not in onde or c.dado < alvo):
                    c.dado = alvo
                    n += 1
        x = onde.get(0x3f09f1dc << 32 | 0x3f09f1dc)              # um golpe emendado nele mesmo trocava seco (48 graus em um quadro; 75 % das trocas da Riot ficam abaixo de 41)
        if x is not None and not (fm.valor(x, 'mTime') or 0) and fm.campo(x, 'mTime') is not None:
            fm.campo(x, 'mTime').dado = .06
            n += 1
    return n


def emendar():
    """Clipes novos começam e acabam em outra pose: onde a Riot trocava seco, agora mistura."""
    rel = P.rel('principal', 'bin_anim')
    b, guarda = fm.ler_bin(P.novo(rel)), {}
    ossos = [E.id(x) for x in ('RootUpper', 'Spine2', 'Neck', 'L_Shoulder', 'R_Shoulder', 'L_Elbow', 'R_Elbow', 'L_Hip', 'R_Hip', 'L_KneeLower', 'R_KneeLower')]

    def ponta(p, k):
        if p not in guarda:
            _, R, _, _, _ = fm.ler_anm(P.novo(p), E.sk)
            guarda[p] = [(None, R[0].copy()), (None, R[-1].copy())]
        return guarda[p][k]
    r = grafo.emendas(P, b, lambda a, z: proximidade(E, ponta(a, 1), ponta(z, 0), ossos) if P.novo(a).exists() and P.novo(z).exists() else 0, .12, ('run', 'run_fast', 'run_homeguard', 'haste', 'idle1', 'idle2', 'idle3'))
    print(misturas(b), 'misturas das habilidades escritas')
    c = virada.criar(P, b, E, **VIRADA)
    fm.gravar_bin(P.saida(rel), b)
    print(c, 'curvas no clipe Turn')
    print(len(r), 'emendas suavizadas; a pior era', max(r, key=lambda x: x[2]) if r else '-')


if __name__ == '__main__':
    so_simbionte()
    quais = [P.nome_anim(x) for x in sys.argv[1:]] or list(P.anims())
    for l in paralelo([(um, x) for x in quais], 3):
        print(l)
    emendar()
