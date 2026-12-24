"""As atuações do simbionte, escritas à mão, pose a pose (ver forja/atuacao.py).

Regras deste personagem: pesado e predador. O quadril puxa, o braço chega depois. Antecipação já no quadro 0 (o jogo
mistura a entrada), pancada em 2 a 3 quadros entre q7 e q9 (hora do dano), pose extrema segurada até ~q28, volta lenta.
"""
import numpy as np
from forja.animacao import curva, onda
from forja.atuacao import Cena
from forja.esqueleto import em_torno, orto, quat, rot, suavizar
from direcao import VAR, VOLTAS

NOVOS = {}
Cena.ergue = .10          # medido em todos os clipes: o joelho dobrava no mínimo 52 a 60 graus (Riot 7 a 15), ele atuava sentado


def novo(nome, ciclo=False):
    def d(f):
        NOVOS[nome] = (f, ciclo)
        return f
    return d


def espelho(p):
    """A mesma pose do outro lado."""
    r = {}
    for k, v in p.items():
        if k in ('quadril', 'olhar'):
            v = (-v[0], *v[1:])
        elif k in ('giro', 'coluna'):
            v = (v[0], -v[1], -v[2])
        elif k == 'inclina':
            v = -v
        elif k[-1] in 'ED' and len(k) <= 3:
            k = k[:-1] + ('D' if k[-1] == 'E' else 'E')
        r[k] = v
    return r


# pose-mãe: o simbionte parado, pronto para o bote. Baixo e torcido como o Zed da Riot: a garra direita vem à frente, aberta; a esquerda fica
# armada atrás; os pés afastados, um adiante. Cabeça na altura da do Zed padrão (`ferramentas/altura.py`): até a 1.4.0 ficava 18 % abaixo e ele parecia menor. De pé, reto e com os braços pendurados ele parecia um boneco à espera. Peito e aranha à mostra
ESPREITA = dict(quadril=(.03, .06, 0.965), giro=(14, 3, 24), coluna=(17, -5, -9), olhar=(0, -1, .10), inclina=-3, boca=8,
                clE=(14, -10), clD=(10, 20), mE=(.54, .10, -.24), cE=(1, .8, .3), hE=(-6, 0, -10), dE=16,
                mD=(.36, -.52, -.24), cD=(1, .35, .1), hD=(-8, 0, -14), dD=12)
PE_E, PE_D = (.37, -.34), (-.34, .50)
CHAO_E, CHAO_D = {'fora': 18}, {'fora': 44}


def parado(c, t0=0):
    return c.pe('L', (t0, PE_E, CHAO_E)).pe('R', (t0, PE_D, CHAO_D))


@novo('idle1', True)
def idle1(E, base):
    """Respira pelo corpo todo: a caixa sobe, os ombros abrem depois, a cabeça compensa por último."""
    c = Cena(E, base, True, arrasto=3.5, vida=.6)          # a onda da respiração sobe pelo corpo: peito, ombro, mão e cabeça chegam em quadros diferentes
    c.ergue = .04                                          # de pés abertos: mais que isso o pé de trás sai do chão
    n = c.n
    c.pose(0, **ESPREITA)
    c.pose(.20 * n, dE=24, dD=4, hD=(-14, 0, -14), olhar=(.04, -1, .09), quadril=(.040, .07, 0.950))          # os dedos abrem antes do peito encher
    c.pose(.48 * n, quadril=(.004, .04, 1.03), giro=(8, 1, 27), coluna=(6, -2, -12), clE=(26, -20), clD=(23, 6), olhar=(.07, -1, .08), inclina=1, boca=13,
           mE=(.60, .17, -.15), mD=(.44, -.45, -.12), hE=(-16, 0, -10), dE=4, dD=0)
    c.pose(.74 * n, quadril=(.030, .06, 0.986), giro=(13, 3, 24), coluna=(15, -4, -9), clE=(17, -12), clD=(13, 17), olhar=(.02, -1, .10), inclina=-2, boca=10,
           mE=(.55, .11, -.23), mD=(.37, -.51, -.23), hD=(-4, 0, -14), dE=12, dD=18)
    return parado(c)


@novo('idle2', True)
def idle2(E, base):
    """Fareja para um lado, trava em algo, dá o bote com a cabeça e volta desconfiado."""
    c = Cena(E, base, True)
    e = ESPREITA
    c.pose(0, **e)
    c.pose(14, olhar=(.75, -1, .10), inclina=12, coluna=(20, 4, 6), giro=(8, 0, 16), quadril=(.06, .06, .96), clE=(18, 2), boca=4, mD=(.34, -.42, -.06))
    c.pose(30, True, olhar=(.85, -1, .06), inclina=16, coluna=(18, 5, 10), boca=6, quadril=(.07, .06, .965))
    c.pose(44, olhar=(-.55, -1, .02), inclina=-10, coluna=(27, -6, -24), giro=(12, 4, 6), quadril=(-.04, .08, .93), boca=5, mE=(.40, -.44, -.10), mD=(.50, -.22, -.26))
    c.pose(58, True, olhar=(-.60, -1, .06), inclina=-14, coluna=(29, -7, -26), boca=3)
    c.pose(66, olhar=(-.1, -1, .05), inclina=0, coluna=(14, 0, -18), giro=(4, 0, 22), quadril=(.0, .20, .93), boca=22, clE=(22, -12), clD=(20, -10), mE=(.44, -.20, -.18), mD=(.44, -.22, -.14), dE=-4, dD=-4)
    c.pose(71, olhar=(0, -1, -.10), coluna=(48, 0, -8), giro=(28, 0, 14), quadril=(.02, -.06, .82), boca=40, clE=(4, 24), clD=(4, 26), mE=(.42, -.38, -.34), mD=(.42, -.40, -.30), dE=28, dD=28)
    c.pose(74, boca=0, coluna=(50, 0, -8), quadril=(.02, -.07, .81))
    c.pose(84, True, olhar=(.05, -1, -.12), inclina=6, boca=12, coluna=(46, 0, -10), quadril=(.02, -.03, .83))
    return parado(c).impacto(74, .02, 2)


@novo('idle3', True)
def idle3(E, base):
    """O hospedeiro tenta sair: o simbionte se abre, Zed puxa ar, luta com a própria mão, e é engolido de novo com um rugido."""
    c = Cena(E, base, True, vida=1.2)
    e = ESPREITA
    c.pose(0, **e)
    # uma pontada: a cabeça sacode, a mão direita vem ao rosto sozinha
    c.pose(16, olhar=(-.35, -1, -.25), inclina=-14, coluna=(44, -8, -22), giro=(20, 4, 14), quadril=(-.02, .12, .84), mD=(-.02, -.42, .14), cD=(1, .1, -.5), dD=36, boca=16)
    c.pose(26, olhar=(.30, -1, -.45), inclina=12, coluna=(52, 6, -6), quadril=(.03, .10, .80), mE=(.0, -.44, .12), cE=(1, .1, -.5), dE=36, boca=2, clE=(16, 14), clD=(16, 14))
    c.pose(38, True, olhar=(.05, -1, -.60), inclina=0, coluna=(56, 0, -10), quadril=(.01, .12, .77), boca=0)
    # abre: o corpo é puxado para trás e as mãos rasgam para os lados
    c.pose(50, olhar=(0, -1, .28), coluna=(-8, 0, -10), giro=(-2, 0, 14), quadril=(.0, .02, 1.0), mE=(.46, -.30, .05), mD=(.46, -.30, .08), dE=30, dD=30, cE=(1, .6, 0), cD=(1, .6, 0), clE=(12, -16), clD=(12, -16), boca=26)
    c.pose(62, True, olhar=(.05, -1, .22), coluna=(-4, 2, -10), quadril=(.0, .03, .99), boca=16, mE=(.48, -.24, -.04), mD=(.48, -.24, .0))
    # respira, olha as mãos: ainda são dele?
    c.pose(84, olhar=(.30, -1, -.42), inclina=8, coluna=(14, 2, -6), giro=(4, 0, 12), quadril=(.02, .05, .97), mE=(.10, -.52, -.10), cE=(1, .3, -.6), hE=(-40, 0, 50), dE=18, mD=(.34, -.24, -.42), boca=8, clE=(4, 6), clD=(2, 2))
    c.pose(108, True, olhar=(.26, -1, -.46), inclina=10, coluna=(17, 3, -5), dE=34, boca=5)
    # a mão esquerda é tomada e vai ao pescoço dele; a direita segura
    c.pose(118, olhar=(-.10, -1, .12), inclina=-12, coluna=(2, -8, -12), quadril=(-.03, .08, .96), mE=(-.10, -.52, .02), cE=(1, .1, -.6), hE=(0, 0, 0), dE=46, mD=(-.08, -.44, .02), cD=(1, .2, -.6), dD=50, clE=(18, 10), clD=(8, 14), boca=20)
    c.pose(130, olhar=(.16, -1, .26), inclina=10, coluna=(-6, 8, -4), quadril=(.04, .10, .94), mE=(-.06, -.54, -.02), mD=(-.04, -.58, -.10), boca=28)
    c.pose(141, olhar=(-.14, -1, .10), inclina=-12, coluna=(10, -7, -14), quadril=(-.03, .10, .90), mE=(-.10, -.52, .02), boca=18)
    # perde: dobra para a frente e o simbionte fecha
    c.pose(156, olhar=(0, -1, -.75), inclina=0, coluna=(58, 0, -10), giro=(24, 0, 14), quadril=(.02, .14, .74), mE=(.02, -.46, .02), mD=(.02, -.46, .04), boca=0)
    c.pose(166, True, coluna=(62, 0, -10), quadril=(.02, .15, .72))
    # ruge
    c.pose(178, olhar=(0, -1, .55), coluna=(-26, 0, 0), giro=(-6, 3, 12), quadril=(.03, .02, .96), mE=(.58, .06, .10), mD=(.58, .06, .14), cE=(.6, 1, -.6), cD=(.6, 1, -.6), hE=(-20, 0, 0), hD=(-20, 0, 0), clE=(20, -22), clD=(20, -22), dE=-2, dD=-2, boca=44)
    c.pose(192, olhar=(.30, -1, .50), inclina=8, coluna=(-22, 6, 6), boca=40, quadril=(.05, .02, .95))
    c.pose(206, olhar=(-.30, -1, .46), inclina=-8, coluna=(-20, -6, -6), boca=43, quadril=(.0, .03, .94))
    c.pose(216, True, olhar=(0, -1, .30), inclina=0, coluna=(-6, 0, -4), boca=30, quadril=(.0, .05, .98))
    c.pose(236, **{**e, 'boca': 14, 'coluna': (42, -4, -16), 'quadril': (.02, .13, .85)})
    return parado(c).impacto(180, .02, 3, 22)


# ------------------------------------------------------------------ corridas

def corre(c, frente, tras, alto, apoio, largo=.11, chao=.14, cedo=.85):
    """Pernas de corrida: apoio recua em velocidade constante, dedo empurra, joelho lança e o pé busca o chão antes de tocar."""
    n = c.n

    def f(a):
        t = voltas(c) * np.arange(n) / (n - 1)
        for l, s, f0 in (('L', 1, 0.), ('R', -1, .5)):
            u = np.mod(t + f0, 1.)
            v = np.clip((u - apoio) / (1 - apoio), 0, 1)
            e = .5 * v * v * (3 - 2 * v) + .5 * v ** 3 * (v * (6 * v - 15) + 10)                 # o joelho LANÇA: sai devagar, chicoteia no meio e espera o chão
            passa = 1.12 * np.sin(np.pi * np.clip(v, 0, 1)) ** 2 * (v > .5) * .08      # estica além e recolhe para pisar
            y = np.where(u < apoio, frente + (tras - frente) * u / apoio, tras + (frente - tras) * (e + passa))
            z = np.where(u < apoio, 0, alto * np.sin(np.pi * v ** cedo) ** 1.15)
            ps = np.clip(u / apoio, 0, 1)
            # Medido em 20 campeões: a sola toca a -11 graus, assenta, sai do chão a 38 e o calcanhar CHICOTEIA até 106 antes de voltar (giro total 122). O nosso parava em 71: pé de prancha.
            volta = np.clip((v - .30) / .66, 0, 1)
            ponta = np.where(u < apoio, -14 * (1 - np.clip(ps / .25, 0, 1)) + 50 * np.clip((ps - .45) / .55, 0, 1) ** 1.6,
                             50 + 60 * np.sin(np.pi / 2 * np.clip(v / .30, 0, 1)) - 124 * volta * volta * (3 - 2 * volta))
            z = z + .150 * np.sin(np.radians(np.clip(ponta, 0, 80))) * np.where(u < apoio, 1, (1 - v) ** 2)
            a.perna(l, np.stack([s * (largo + .02 * np.sin(np.pi * v)), y, chao + z], -1), (s * .16, -1, .25), (ponta, 6, 0), -np.clip(ponta, 0, 50) * .7 * (u < apoio), macio=(.93, .06))
    return c.depois(f)


def voltas(c):
    """Passadas completas (dois passos) no clipe: 28 a 38 quadros cada uma, na duração da Riot."""
    return max(1, round((c.n - 1) / 34))


def metade(c, q, p):
    """Escreve a pose em todos os passos do clipe: a da passada esquerda e, no passo seguinte, a espelhada."""
    v = voltas(c)
    h = (c.n - 1) / (2 * v)
    for k in range(2 * v):
        c.poses.append((q + k * h, False, {**c.ult, **(espelho(p) if k % 2 else p)}))


def fala(c, *passos):
    """A atuação por cima da passada: um ajuste SOMADO às poses de cada passo (no corpo dele, sem espelhar: E é sempre a esquerda). É o que tira o espelho mecânico.
    passos: dicts (ou (dict cedo, dict tarde), misturados ao longo do passo)."""
    v = voltas(c)
    h = (c.n - 1) / (2 * v)
    r = []
    for q, s_, p in c.poses:
        k = q / h
        a, u = passos[int(k + 1e-6) % len(passos)], (k + 1e-6) % 1
        a, b = a if isinstance(a, tuple) else (a, a)
        p = dict(p)
        for x in {**a, **b}:
            z = np.zeros(np.shape(p[x]))
            p[x] = np.asarray(p[x], float) + (1 - u) * np.asarray(a.get(x, z), float) + u * np.asarray(b.get(x, z), float)
            p[x] = tuple(p[x]) if np.ndim(p[x]) else float(p[x])
        r.append((q, s_, p))
    c.poses = r
    return c


def pendulo(a, c, passo, forca=1.):
    """O braço da corrida: um pêndulo só, pendurado no ombro e descontada a inclinação do tronco. À frente a mão FECHA para o centro e sobe; atrás ABRE e fica quase esticada; no meio passa embaixo.
    Medido em 16 campeões de braço livre (% da altura): de frente a distância mão-tronco varia 12 (6 a 18); de lado a mão vai de -7 a +19, em arco de 55 graus (45 a 91) a 229 graus/s.
    A versão das poses variava 5 de frente (mão num trilho) e girava 103 graus a 483/s de lado: encolhia na costela e esticava de novo. Por isso as poses da corrida não mandam mais na mão."""
    E, n = c.E, c.n
    alt = float(E.bind[E.id('Head'), 2, 3])
    q, p = suavizar(a.W[:, E.id('RootUpper'), :3, 3], 1.5, True), suavizar(a.W[:, E.id('Neck'), :3, 3], 1.5, True)
    inc = np.arctan2(-(p - q)[:, 1], (p - q)[:, 2])
    frente, cima = np.stack([0 * inc, -np.cos(inc), -np.sin(inc)], -1), np.stack([0 * inc, -np.sin(inc), np.cos(inc)], -1)
    for l, s, k in (('L', 1, .96), ('R', -1, 1.04)):                                      # um braço puxa um pouco mais que o outro
        w = passo + (np.pi if s > 0 else 0) - .30                                          # contra a perna do mesmo lado; a mão chega logo depois do pé
        w = w + .22 * np.sin(w)                                                            # demora um pouco nos extremos da frente e solta para trás
        b, tarde = forca * k * np.cos(w), forca * k * np.cos(w - .45)
        O = suavizar(a.W[:, E.id(f'{l}_Shoulder'), :3, 3], 1.5, True)
        M = O + alt * ((.055 + .116 * b)[:, None] * frente + (-.235 + .055 * b + .030 * b * b + .036 * forca * np.sin(w))[:, None] * cima)
        u = np.clip((M - q)[:, 2] / (p - q)[:, 2], 0, 1)
        M[:, 0] = q[:, 0] + (p - q)[:, 0] * u + s * alt * (.284 + .10 * (forca - 1) - .080 * tarde)
        d = M - O
        r = np.linalg.norm(d, axis=1, keepdims=True)
        m = .655                                                                           # 96% do braço: a mão que passa do alcance estica o cotovelo como vareta
        M = O + d / r * np.where(r > .86 * m, m - .14 * m * np.exp(-(r - .86 * m) / (.14 * m)), r)
        a.braco(l, M, np.stack([s * (.95 + .25 * b), .85 + 0 * b, .10 + .10 * b], -1), (s * (6 - 16 * np.cos(w - .9)), 0, 0))       # s: a dobra do punho em `braco` inverte à direita; o punho arrasta atrás da mão


def amacia(c, dorso=1., balanco=1.):
    """A linha das costas da corrida, com UM dono só. Vista de lado, a inclinação do tronco cai com o peso e volta mais devagar, uma vez por passo; cada vértebra segue a de baixo um pouco depois.
    Medido de lado em 14 campeões da altura dele: o tronco varia 1 a 16 graus por volta (Zed 10), a no máximo 93 graus/s (Zed 62). A nossa chegou a 59 graus e 346/s somando poses, frase e onda.
    Por isso as poses da corrida têm giro[0] e coluna[0] CONSTANTES: não ponha inclinação nelas nem na `fala`.
    Braços: ver `pendulo`."""
    def f(a):
        E, n = c.E, c.n
        passo = 2 * np.pi * voltas(c) * np.arange(n) / (n - 1)                                 # uma volta = dois passos
        cai = lambda atras: (lambda w: np.cos(w + .30 * np.sin(w)))(2 * passo - 1.75 - atras)  # desce mais rápido do que sobe
        for o, atras, dobra, lado, torce in (('Spine1', 0., 2.4, 3.2, 2.), ('Spine2', .40, 2.2, 0., 2.), ('Spine3', .80, 1.6, -3., 2.)):
            a.girar_local(o, (1, 0, 0), dorso * dobra * cai(atras))
            a.girar_local(o, (0, 1, 0), dorso * lado * np.cos(passo - .7 - atras))
            a.girar_local(o, (0, 0, 1), dorso * torce * np.cos(passo - 1.1 - atras))
        pendulo(a, c, passo, balanco)
    return c.depois(f)


def corredor(E, base, forte=1., rapido=False):
    """A: o caçador. Quem conta a história são os BRAÇOS: um estica a garra até o fim, à frente, o outro varre para o lado; trocam num estalo, com o corpo no ar.

    Até a 1.5.0 as mãos iam presas atrás, a cabeça congelada e um passo era o espelho do outro ("sem emoção, só colocou as mãos para trás e correu"). Medido: o pico
    de movimento era 1,25 vez o normal, contra 1,7 na Riot e 2,6 no próprio Zed. Agora os extremos SEGURAM (quadros 0 a 4) e a troca é rápida (4 a 10), e quatro passos
    fazem uma frase: procura de um lado, procura do outro, ergue a garra e rosna, rasga o ar."""
    # 1a tentativa: mãos no limite do alcance e pose segurada por 4 quadros. A pessoa viu "todo duro": o cotovelo dobrava 10° (Riot 27) e tudo parava junto. Agora o alvo da mão fica DENTRO do
    # alcance (o cotovelo recolhe ao passar pelas costelas e estende no fim), nenhuma pose se repete e cada parte chega no seu tempo (arrasto).
    # 4a: a inclinação saiu das poses (ver `amacia`); o quadril sobe e desce menos; a frase ficou só no rosto e no olhar. A garra erguida no 3º passo quebrava o balanço.
    c = Cena(E, base, True, vida=.25, arrasto=1.1)
    c.ult.update(cE=(1, .7, .1), cD=(1, .7, .1), pescoco=.45)
    c.ergue = 0.                                                        # a corrida já foi escrita na altura certa
    h, r = (c.n - 1) / (2 * voltas(c)) / 14, 9. * rapido
    d = .08 * rapido                                                    # na disparada o corpo vai mais baixo
    tronco = dict(giro=lambda y, z: (24 + r, y, z), coluna=lambda y, z: (25 + r, y, z))
    G, C = tronco['giro'], tronco['coluna']
    metade(c, 0, dict(quadril=(.036, .05, 1.14 - d), giro=G(5, -13), coluna=C(2, 18), olhar=(0, -1, .08), inclina=-2, boca=9, clE=(6, -20), clD=(10, 22),
                      mD=(.26, -.48, .06), hD=(-20, 0, 0), dD=0, mE=(.40, .14, -.24), cE=(.8, 1, .3), hE=(20, 0, 0), dE=22))                       # toca o chão
    metade(c, 3.6 * h, dict(quadril=(.052, .05, 1.07 - d), giro=G(6, -12), coluna=C(3, 14), inclina=-2, boca=6, clE=(10, -20), clD=(6, 22),
                            mD=(.25, -.44, -.10), hD=(6, 0, 0), dD=14, mE=(.37, .16, -.17), cE=(.7, 1, .4), hE=(26, 0, 0), dE=26))                 # o peso cai
    metade(c, 7.2 * h, dict(quadril=(.018, .04, 1.15 - d), giro=G(1, 0), coluna=C(0, 0), inclina=0, boca=8, clE=(12, 0), clD=(8, 0), cE=(.8, .9, .3), cD=(.8, .9, .3),
                            mD=(.34, -.16, -.31), hD=(20, 0, 0), dD=26, mE=(.33, -.12, -.27), hE=(16, 0, 0), dE=24))                               # passa
    metade(c, 10.6 * h, dict(quadril=(-.030, .04, 1.23 - d), giro=G(-4, 11), coluna=C(-2, -14), inclina=2, boca=11, clE=(12, 18), clD=(8, -16),
                             mD=(.40, .08, -.25), cD=(.8, 1, .3), hD=(20, 0, 0), dD=22, mE=(.26, -.40, .0), hE=(-10, 0, 0), dE=4))                 # no ar
    k = .6 if rapido else 1.
    fala(c, dict(olhar=(.05 * k, 0, 0), boca=0), (dict(olhar=(-.05 * k, 0, 0), boca=4), dict(boca=10)))
    c.poses = [(q, s_, {**p_, 'hE': (0, 0, 0), 'hD': (0, 0, 0)}) for q, s_, p_ in c.poses]          # quem dobra o punho é o pêndulo
    amacia(c, *((.9, 1.12) if rapido else (1., 1.)))
    p = min(forte, 1.12)                                               # passada além da perna vira vareta (era 125% do alcance em 1/3 do tempo)
    return corre(c, -.42 * p, .84 * p, .48 * p, .34, .12, cedo=.70) if rapido else corre(c, -.38, .79, .34, .38, cedo=.62)


def _volta(n, fase, y0, y1, apoio, alto, curva_=.85):
    """Pata de galope: (y, z, u do apoio ou -1). Finca em y0, o chão a leva a y1 em `apoio` da volta, e volta pelo ar."""
    u = np.mod(np.arange(n) / (n - 1) * 2 * max(1, round((n - 1) / 34)) - fase, 1.)
    v = np.clip((u - apoio) / (1 - apoio), 0, 1)
    e = v * v * (3 - 2 * v)
    passa = 1.12 * np.sin(np.pi * v) ** 2 * (v > .5) * .08
    y = np.where(u < apoio, y0 + (y1 - y0) * u / apoio, y1 + (y0 - y1) * (e + passa))
    return y, np.where(u < apoio, 0, alto * np.sin(np.pi * v ** curva_) ** 1.1), np.where(u < apoio, u / apoio, -1.), v


def galope(E, base, veloz=.107):
    """C: galope de quatro. As garras fincam, a espinha dobra e traz as pernas, as pernas explodem e o corpo estica no ar. Dois saltos por volta, a pata que lidera troca.

    veloz: metros por quadro que o chão anda (velocidade do clipe): define quanto cada pata recua enquanto está fincada."""
    c = Cena(E, base, True, vida=.3, arrasto=.5)
    c.ergue = 0.
    c.ult.update(cE=(1, .6, .3), cD=(1, .6, .3), pescoco=.75, mE=(.20, -.40, .30), mD=(.20, -.40, .30))
    h, V = (c.n - 1) / 2 / voltas(c), voltas(c)
    k = min(1.25, veloz / .107)
    # o braço do simbionte alcança .68 m: para a mão chegar ao chão o ombro tem de descer a menos de .75
    metade(c, 0, dict(quadril=(.02, .28, .72), giro=(98, 4, -7), coluna=(6, 0, 10), olhar=(0, -1, .38), inclina=-3, boca=20, clE=(2, 34), clD=(2, 40), dE=-4, dD=-8))                     # fincam as mãos, corpo comprido
    metade(c, .18 * h, dict(quadril=(.03, .24, .79), giro=(110, 5, -7), coluna=(12, 0, 8), boca=10, olhar=(0, -1, .42), clE=(4, 12), clD=(4, 16), dE=4, dD=4))                                   # o peso passa por cima das garras, garupa alta
    metade(c, .38 * h, dict(quadril=(.0, .08, .64), giro=(70, 2, 0), coluna=(52, 0, 0), boca=4, olhar=(0, -1, .32), inclina=0, clE=(2, -14), clD=(2, -14), dE=22, dD=22))                         # bola: a espinha dobra e as pernas passam à frente
    metade(c, .56 * h, dict(quadril=(-.03, .10, .56), giro=(48, -3, 5), coluna=(42, 0, -7), boca=8, clE=(8, 4), clD=(8, 0)))                                                                      # as pernas carregam
    metade(c, .76 * h, dict(quadril=(-.02, .22, .76), giro=(60, -4, 6), coluna=(4, 0, -9), boca=26, olhar=(0, -1, .32), inclina=3, clE=(6, 30), clD=(6, 24), dE=0, dD=0))                          # explode
    metade(c, .90 * h, dict(quadril=(.0, .27, .84), giro=(80, -2, 2), coluna=(-2, 0, -4), boca=26, clE=(4, 40), clD=(4, 34), dE=-8, dD=-6))                                                        # voa esticado
    fala(c, dict(olhar=(.22, 0, 0), inclina=8), dict(olhar=(-.26, 0, 0), inclina=-9), (dict(boca=4), dict(boca=14, olhar=(0, 0, .12), inclina=-5)), (dict(boca=-14, olhar=(0, 0, .06)), dict(inclina=10, boca=6)))     # a cabeça caça a cada salto; no 3º abre a bocarra, no 4º morde
    q = 2 * veloz * 1.0 / (2. / (c.n - 1)) / V                                                                                                                                                          # metros por volta de pata

    def f(a):
        n, t = c.n, np.arange(c.n)
        troca = _suave_troca(n)                                       # 0: o lado esquerdo lidera; 1: o direito
        for l, s in (('L', 1), ('R', -1)):
            lid = troca if s < 0 else 1 - troca
            ap = .34
            y, z, u, v = _volta(n, .02 + .11 * (1 - lid), -.66 * k ** .5, -.66 * k ** .5 + q / 2 * ap, ap, .46)
            x = s * (.30 + .05 * np.sin(np.pi * v))
            dobra = np.where(u >= 0, -62 + 34 * np.clip(u, 0, 1), -28 + 60 * np.sin(np.pi * np.clip(v, 0, 1)) - 34 * v)          # palma chata no chão; no ar o punho recolhe
            a.braco(l, np.stack([x, y, .17 + z], -1), (s * .7, .7, .35), (dobra, 0, 0))
            ap = .40
            y, z, u, v = _volta(n, .44 + .08 * (1 - lid), -.17, -.17 + q / 2 * ap, ap, .30)
            ps = np.clip(u, 0, 1)
            ponta = np.where(u >= 0, 6 + 54 * ps ** 1.6, 60 + 24 * np.sin(np.pi * v) - 54 * v)
            a.perna(l, np.stack([s * (.17 + .04 * np.sin(np.pi * v)), y, .14 + z + .15 * np.sin(np.radians(np.clip(ponta, 0, 80)))], -1), (s * .35, -1, .3), (ponta, 10, 0), -np.clip(ponta, 0, 50) * .7 * (u >= 0))
    return c.depois(f)


def _suave_troca(n):
    """Quem lidera: um lado no 1º salto, o outro no 2º, trocando com as patas no ar."""
    t = np.arange(n) / (n - 1) * max(1, round((n - 1) / 34))
    return np.clip(.5 - 3 * np.cos(2 * np.pi * (t + .10)) * -1, 0, 1)


def aranha(E, base, forte=1.):
    """B: quem anda são os quatro das costas, em diagonal (papeis.py); o corpo vai pendurado, sobe quando um par empurra e balança para o lado que recebe o peso. As pernas arrastam atrás."""
    c = Cena(E, base, True, vida=.4, arrasto=1.6, atraso={'bracoE': 1., 'bracoD': 1.})
    c.ergue = 0.
    c.ult.update(cE=(1, .6, .3), cD=(1, .6, .3), pescoco=.5)
    h, r = (c.n - 1) / 2 / voltas(c), 12 * (forte - 1) / .35 if forte > 1 else 0
    metade(c, 0, dict(quadril=(-.05, .16, 1.24), giro=(34 + r, -8, -9), coluna=(12, -5, 12), olhar=(0, -1, .06), inclina=4, boca=10, clE=(14, 8), clD=(6, -4), mE=(.52, -.30, -.10), mD=(.56, -.06, -.26), hE=(-14, 0, 0), hD=(6, 0, 0), dE=2, dD=20))
    metade(c, .26 * h, dict(quadril=(.02, .20, 1.12), giro=(42 + r, -3, -4), coluna=(20, -2, 6), boca=5, inclina=2, clE=(6, 12), clD=(4, 4), mE=(.50, -.36, -.16), mD=(.56, -.14, -.28), dE=10, dD=22))          # o par recebe o peso: o corpo afunda entre os braços
    metade(c, .62 * h, dict(quadril=(.07, .08, 1.36), giro=(26 + r, 7, 7), coluna=(4, 4, -8), olhar=(0, -1, .10), inclina=-3, boca=18, clE=(12, -2), clD=(16, 10), mE=(.58, -.12, -.20), mD=(.54, -.26, -.06), dE=14, dD=0))     # empurra: é lançado para cima e para a frente

    fala(c, dict(olhar=(.30, 0, -.06), inclina=9), dict(olhar=(-.36, 0, -.04), inclina=-10), (dict(boca=4), dict(boca=20, mD=(0, -.20, .50), mE=(0, -.10, .16), coluna=(-8, 0, 0), dD=-16)),
         (dict(boca=16, mD=(-.10, -.46, .34), coluna=(-4, 0, 6)), dict(coluna=(10, 0, 8), mD=(-.12, -.20, -.05), boca=4)))                            # pendurado, ele procura; depois ergue a garra e rasga

    def f(a):
        n, t = c.n, voltas(c) * np.arange(c.n) / (c.n - 1)
        q = a.pos(a.c['perna'][0], 'L') * .5 + a.pos(a.c['perna'][0], 'R') * .5
        for l, s in (('L', 1), ('R', -1)):
            b = 2 * np.pi * (2 * t - .30) + (.7 if s > 0 else 0)
            lado = 2 * np.pi * (t - .22)
            x = q[:, 0] * .4 + s * .15 - .10 * np.sin(lado)
            y = q[:, 1] + .50 + .12 * np.sin(b) + (.10 if s > 0 else -.12)
            z = q[:, 2] - .76 + .08 * np.sin(b + 1.) + (.0 if s > 0 else .16)                 # uma perna esticada, a outra recolhida
            a.perna(l, np.stack([x, y, np.maximum(z, .22)], -1), (s * .35, -1, .15), (62 + 14 * np.sin(b), 8, 0), 0.)
    return c.depois(f)


@novo('run', True)
def run(E, base):
    return dict(A=lambda: corredor(E, base), B=lambda: aranha(E, base), C=lambda: galope(E, base))[VAR]()


def disparada(E, base, forte=1.):
    veloz = 1.42 * forte / (.34 * (len(base[0]) - 1) / max(1, round((len(base[0]) - 1) / 34)))
    return dict(A=lambda: corredor(E, base, forte, True), B=lambda: aranha(E, base, forte), C=lambda: galope(E, base, veloz))[VAR]()


@novo('run_fast', True)
def run_fast(E, base):
    return disparada(E, base)


@novo('haste', True)
def haste(E, base):
    return disparada(E, base, 1.35)


@novo('run_homeguard', True)
def run_homeguard(E, base):
    return disparada(E, base, 1.35)


def freia(E, base, forte=1.):
    """Parar de correr (toca em toda parada): a perna da frente trava, o corpo ainda VAI e dobra por cima dela, volta passando do ponto e só então baixa para a espreita.
    A do jogo só trocava de pose: o quadril subia e descia 8 % da altura (Riot nas paradas: 10 a 90, mediana 34)."""
    c = Cena(E, base, arrasto=1.3, vida=.6, atraso={'cabeca': .8, 'bracoE': .8})
    k = forte
    c.pose(0, quadril=(.0, .02, 0.99), giro=(18, 0, 0), coluna=(21, 0, 0), olhar=(0, -1, .08), boca=10, mE=(.41, -.18, -.45), mD=(.41, -.18, -.45), cE=(1, .7, .1), cD=(1, .7, .1), dE=22, dD=22)
    c.pose(3.6, quadril=(.03, .16, 0.87), giro=(4, 3, 18), coluna=(12, 2, 4), olhar=(0, -1, .10), boca=6, mE=(.46, .12, -.30), mD=(.40, -.10, -.42), clE=(12, -14), clD=(12, -6))          # crava e senta para trás
    c.pose(8.6, quadril=(.05, -.24 * k, 0.75), giro=(38 * k, 4, 28), coluna=(42 * k, 3, 6), olhar=(.02, -1, .16), inclina=-6, boca=30, mE=(.40, -.56, -.18), mD=(.30, -.60, -.10), clE=(4, 26), clD=(6, 30), hE=(-18, 0, 0), hD=(-18, 0, 0), dE=4, dD=2)      # o peso passa por cima do pé
    c.pose(16.5, quadril=(.01, .12, 1.07), giro=(10, 1, 20), coluna=(8, -7, -14), olhar=(.05, -1, .10), inclina=4, boca=16, mE=(.60, .20, -.16), mD=(.46, -.30, -.10), clE=(22, -20), clD=(22, 2), hE=(-10, 0, -10), hD=(-10, 0, -12), dE=2, dD=0)           # volta e passa do ponto
    c.pose(25, **{**ESPREITA, 'quadril': (.032, .05, .905), 'coluna': (23, -5, -8), 'boca': 6, 'dE': 22, 'dD': 20})
    c.pe('L', (0, (.18, -.10), {'alto': .16}), (3.4, (.35, -.58), {'fora': 14}), (17, (.35, -.58), {'fora': 14}), (22, PE_E, {**CHAO_E, 'arco': .07}))
    c.pe('R', (0, (-.18, .44), {'ponta': 46, 'alto': .06}), (4, (-.18, .44), {'ponta': 40}), (9.5, (-.18, .44), {'ponta': 52}), (14.5, PE_D, {**CHAO_D, 'arco': .10}))
    return assenta(c.dosar(.62, 17)).impacto(3.8, .02, 1.5, 5)


@novo('idle_enter')
def idle_enter(E, base):
    return freia(E, base)


@novo('idle_enter_fast')
def idle_enter_fast(E, base):
    return freia(E, base, 1.2)


# ------------------------------------------------------------------ ataques

def assenta(c, q=None):
    """Fim de golpe: volta à espreita com folga, sem parar seco."""
    n = c.n
    q = q or n - 1
    c.pose(q, True, **ESPREITA)
    return c


# O olho lê o golpe pela diferença entre parado e rápido. A Riot segura a preparação quase imóvel do 1 ao 5, estala em 2 a 3 quadros (o corpo faz de 27 a 47 no
# pico) e descansa a partir do 14. "Rápidos demais" tinha virado um platô morno do 3 ao 8 (pico 14): nem rápido, nem forte. Preparo cedo, segura, estala, acompanha.
GOLPE = ((0, 0), (4.2, 1.7), (4.6, 1.9), (6.2, 6.5), (7.8, 8), (9.4, 10), (13, 14.5), (20, 23), (30, 32), (44, 44))


def congela(c, q, ate):
    """A pose do golpe FICA: segura a de `q` até `ate` e tira as que passariam por cima dela. Chame depois de `ritmar`.

    Três versões seguidas foram "rápidas demais para ver a animação" e a varrida nunca foi o problema: a garra leva 67 a 133 ms, a Riot 67. Faltava a parada: a mão ficava
    67 ms na pose do golpe, contra 183 da Riot (41 campeões), 400 do próprio Zed e 1000 do Azir afogado da comunidade."""
    x = max(k for k, _, _ in c.poses if k <= q + .01)
    c.poses = [p for p in c.poses if not x + .01 < p[0] <= ate + 1.5]
    return c.segurar(x, ate, 1.03)


# Medido no Zed (`./f trajeto`, `.cache/lab/marca.py`): em todo ataque ele TROCA de pé, em dois quadros e rente ao chão; o de trás pousa 1,1 m à frente, o da frente vai para trás, e ele fica assim até o fim.
# 1 e 3 acabam com o esquerdo à frente, 2 e 4 com o direito: um começa na base em que o outro acabou. O quadril avança de 60 a 100 cm no golpe e VOLTA para cima dos pés; o nosso avançava e ficava lá.
ATRAS_E, FRENTE_E, FRENTE_D, ATRAS_D = (.27, .53), (.46, -.54), (-.44, -.42), (-.39, .58)


# A curva das costas, (quadro, bacia, peito) em graus: a régua é `./f dorso --quadros`. O que o Zed faz e o nosso não fazia: a bacia avança com o peito ainda para TRÁS (o arco abre ao contrário) e, em um ou
# dois quadros, o peito despenca por cima dela. Olhado só como uma linha do quadril ao pescoço o tronco parecia igual.
ARCO = {
    'attack1': [(0, 1, 20), (4, 7, 29), (6, 7, 34), (8, 7, 50), (9, 16, 48), (12, 31, 60), (17, 24, 56), (30, 22, 55), (42, 22, 56), (54, 20, 62)],
    'attack2': [(0, 1, 20), (4, 7, 30), (7, 6, 37), (8, 2, 46), (9, 9, 48), (11, 29, 52), (15, 24, 57), (30, 22, 57), (42, 22, 57), (56, 18, 62)],
    'attack3': [(0, 0, 17), (3, -6, 7), (4, -8, 1), (5, -7, -11), (6, 0, -24), (7, 10, -33), (8, 15, -30), (9, 16, 41), (12, 12, 33), (21, 10, 31), (25, 4, 26), (28, 16, 34), (32, 14, 22), (40, 10, 30), (50, 8, 52)],
    'attack4': [(0, -2, 14), (3, -6, 3), (4, -5, -8), (5, -1, -24), (6, 4, -37), (7, 12, -33), (8, 16, 40), (12, 11, 32), (20, 8, 29), (24, 2, 24), (27, 16, 34), (29, 16, 29), (32, 14, 33), (40, 10, 33), (50, 8, 52)],
    'empala': [(0, -11, -20), (2, -7, -31), (3, -3, -46), (4, 4, -54), (5, 14, -37), (6, 28, -5), (7, 51, 84), (8, 49, 98), (10, 46, 92), (13, 46, 83), (18, 42, 76), (23, 36, 71), (28, 34, 68), (32, 43, 74), (34, 43, 76), (36, 32, 72), (39, 11, 56)],
    'empala2': [(0, -2, 14), (3, -8, 2), (4, -7, -9), (5, 0, -21), (6, 9, -31), (7, 15, -33), (8, 17, 11), (9, 16, 44), (10, 13, 47), (12, 12, 37), (17, 11, 39), (22, 10, 42), (26, 9, 44), (29, 3, 52), (32, 1, 64), (36, 1, 57), (44, 1, 57)],
    'lanca': [(0, 21, 82), (3, 24, 85), (5, 30, 89), (7, 44, 85), (8, 56, 84), (9, -14, -30), (10, -21, -44), (12, -22, -44), (14, -21, -33), (16, -20, -24), (20, -19, -16), (24, -16, -12), (25, -9, -7)],
    'rasga': [(0, -1, -15), (2, -1, 9), (3, -11, -14), (4, -20, -45), (5, -12, -47), (7, -11, -37), (12, -10, -32), (14, -8, -26), (16, -2, -6), (18, 5, 3), (20, 17, 11), (22, 2, 38), (25, 2, 39)],
    'q_parado': [(0, -1, -1), (1, 2, 4), (2, 34, 41), (4, 44, 82), (6, 47, 96), (9, 40, 89), (13, 33, 78), (15, 22, 56), (16, 12, 36), (18, 5, 24), (20, 4, 32), (22, 2, 41), (27, 2, 39)],
    'q_correndo': [(0, 2, -9), (2, 13, 0), (4, 3, 30), (6, 17, 43), (8, 35, 48), (12, 44, 55), (18, 34, 49), (25, 44, 56)],
    'arranca': [(0, 31, 45), (2, 36, 72), (4, 30, 68), (7, 22, 53), (10, 19, 36), (13, 17, 30)],
    'queda': [(0, -3, -12), (3, 0, -10), (5, 7, -4), (6, 12, 4), (7, 8, 28), (8, 3, 54), (10, 3, 47), (12, 7, 48), (15, 14, 56), (18, 12, 48), (21, 5, 29), (24, 3, 14), (26, 2, 7), (28, 2, 20), (30, 2, 41), (35, 2, 39)],
}


def troca_de_pe(c, vai, q0, q1):
    """vai: 'L' ou 'R', o pé que vai à frente; q0, q1: quadros (os das poses, antes de `ritmar`) em que os dois saem e pousam."""
    a, b = {'L': (ATRAS_E, FRENTE_E), 'R': (tuple(np.multiply(ATRAS_E, (-1.4, 1.15))), tuple(np.multiply(FRENTE_E, (-1, 1))))}[vai]
    x, y = {'L': (FRENTE_D, ATRAS_D), 'R': ((.40, -.40), (.41, .67))}[vai]
    v = 'R' if vai == 'L' else 'L'
    c.pe(vai, (0, a, {'fora': 34, 'ponta': 8}), (q0 - 1.2, a, {'fora': 34, 'ponta': 16}), (q0, a, {'fora': 28, 'ponta': 40}), (q1, b, {'fora': 14, 'arco': .05}), (90, b, {'fora': 14}))
    c.pe(v, (0, x, {'fora': 16}), (q0, x, {'fora': 16, 'ponta': 10}), (q1, y, {'fora': 40, 'ponta': 24, 'arco': .05}), (q1 + 4, y, {'fora': 40, 'ponta': 14}), (90, y, {'fora': 40, 'ponta': 12}))
    return c


@novo('attack1')
def attack1(E, base):
    """Cutelada direita: enrola o corpo todo para a direita, avança e desce em diagonal até o lado oposto."""
    c = Cena(E, base, arrasto=.8)
    c.ergue = .04                                          # medido no Zed: quadril a 88 % da perna no preparo, 66 na batida, 72 segurando, e os dois pés no CHÃO (o nosso subia 28 %)
    c.pose(0, quadril=(-.04, .22, .95), giro=(-2, -4, -46), coluna=(0, -10, -30), olhar=(0, -1, .34), inclina=-6, boca=14, clE=(8, 24), clD=(26, -26),
           mE=(.02, -.54, .16), cE=(1, .3, -.4), dE=6, mD=(.50, .12, .40), cD=(1, .2, .5), hD=(-24, 0, 0), dD=28)
    c.pose(4.2, olhar=(0, -1, .34), quadril=(-.06, .28, .94), giro=(-10, -6, -52), coluna=(-10, -14, -30), boca=4, mD=(.54, .20, .48), hD=(-34, 0, 0), clD=(32, -34), mE=(-.04, -.58, .22))
    c.pose(6.2, quadril=(-.01, .02, .90), giro=(10, 0, -12), coluna=(-2, -6, -22), boca=30, mD=(.70, -.16, .34), mE=(.18, -.42, .06), clD=(30, -10))
    c.pose(7.8, quadril=(.04, -.20, .78), giro=(24, 4, 18), coluna=(28, 8, 12), boca=38, clD=(10, 30), mD=(.42, -.54, .30), cD=(1, .2, .3), hD=(0, 0, 0), dD=4, mE=(.42, -.02, -.10), clE=(4, -10), olhar=(0, -1, .22))
    c.pose(9.4, quadril=(.07, -.27, .72), giro=(30, 6, 30), coluna=(40, 12, 22), boca=34, mD=(.38, -.54, .38), hD=(6, 0, 0), mE=(.50, .30, .02), clE=(6, -26), cE=(1, .6, .2), dE=24, olhar=(0, -1, .22))
    c.pose(13, quadril=(.08, -.30, .73), giro=(34, 7, 42), coluna=(36, 13, 28), boca=16, mD=(.34, -.70, -.14), hD=(30, 0, 0), mE=(.48, .38, .08), clE=(8, -30), olhar=(0, -1, .34))
    c.pose(20, quadril=(.07, -.28, .73), giro=(36, 7, 47), coluna=(38, 13, 32), boca=32, mD=(.26, -.70, -.02), mE=(.50, .36, .12), olhar=(0, -1, .34))
    c.pose(30, quadril=(.07, -.22, .75), giro=(30, 6, 32), coluna=(42, 9, 20), boca=12, mD=(.40, -.62, -.20), mE=(.46, .24, -.04), olhar=(0, -1, .22))
    c.pose(43, quadril=(.04, -.02, .80), giro=(24, 4, 20), coluna=(42, 2, -4), boca=8, mD=(.34, -.54, -.16), hD=(20, 0, 6), mE=(.36, -.16, -.32), clE=(8, -4), clD=(6, 16), dE=18, dD=18, inclina=0)
    troca_de_pe(c, 'L', 7.8, 9.4)
    c.guiar((0, -.03, .38, .95), (4, .01, .35, .93), (6, .02, .02, .90), (7, .01, -.27, .87), (8, .0, -.17, .79), (9, .0, -.02, .74), (10, .05, .09, .72), (12, .02, .16, .73), (15, .04, .08, .76), (26, .04, .03, .77), (42, .03, .03, .78), (54, .02, .07, .84), (65, .03, .10, .98))
    c.dorsar(*ARCO['attack1'], solta=(43, 60))
    return congela(assenta(c).impacto(8.4, .05, 3.5).exagerar(1.25, 32).dosar(.55, 32).ritmar(*GOLPE).segurar(2, 4.2), 10, 25)


@novo('attack2')
def attack2(E, base):
    """Revés da garra esquerda: cruza o braço no peito, gira para fora e termina de peito aberto."""
    c = Cena(E, base, arrasto=.8)
    c.ergue = .04
    c.pose(0, quadril=(.05, .18, .84), giro=(20, 4, -38), coluna=(34, 6, -36), olhar=(0, -1, -.05), inclina=6, boca=6, clE=(10, 34), clD=(6, -8),
           mE=(-.44, -.44, .02), cE=(.6, -.3, .6), hE=(30, 0, 0), dE=34, mD=(.40, .10, -.34), cD=(1, .7, .1), dD=26)
    c.pose(4.2, quadril=(.07, .24, .80), giro=(24, 6, -50), coluna=(42, 8, -44), boca=0, mE=(-.50, -.38, -.06), mD=(.46, .22, -.22), clE=(8, 38))
    c.pose(6.2, quadril=(.02, .04, .80), giro=(20, 2, -4), coluna=(32, 4, -30), boca=18, mE=(-.46, -.46, .02), mD=(.40, .02, -.30))
    c.pose(7.8, quadril=(-.02, -.16, .84), giro=(12, -3, 24), coluna=(16, -4, 8), boca=36, mE=(.30, -.64, .11), cE=(1, .1, .3), hE=(-10, 0, 0), dE=2, clE=(12, 10), mD=(.24, -.40, -.32))
    c.pose(9.4, quadril=(-.05, -.22, .80), giro=(6, -5, 40), coluna=(0, -8, 28), boca=46, mE=(.62, -.40, .13), hE=(-30, 0, 0), clE=(16, -20), mD=(.12, -.56, -.20))
    c.pose(13, quadril=(-.06, -.23, .76), giro=(4, -6, 52), coluna=(-6, -8, 38), boca=28, inclina=-8, mE=(.74, -.02, .34), hE=(-36, 0, 0), clE=(20, -20), mD=(.06, -.60, -.12), clD=(6, 22))
    c.pose(20, quadril=(-.06, -.21, .75), giro=(6, -5, 47), coluna=(-2, -8, 33), boca=12, mE=(.70, -.24, .12), mD=(.08, -.60, -.14))
    c.pose(30, quadril=(-.04, -.18, .77), giro=(8, -5, 44), coluna=(6, -8, 30), boca=34, mE=(.68, -.20, .02), mD=(.12, -.58, -.16))
    c.pose(44, quadril=(-.01, .0, .85), giro=(18, 0, 30), coluna=(32, -3, 2), boca=8, inclina=0, mE=(.46, -.34, -.24), hE=(6, 0, 6), dE=14, clE=(12, 0), mD=(.20, -.54, -.14), clD=(5, 18), dD=20)
    troca_de_pe(c, 'R', 7.8, 9.4)
    c.guiar((0, .03, .38, .94), (4, -.02, .35, .92), (6, -.02, .29, .90), (7, .0, .12, .87), (8, .03, -.37, .77), (9, .05, -.20, .74), (10, .05, .0, .73), (12, .03, .15, .74), (15, .04, .09, .77), (26, .04, .04, .77), (42, .03, .03, .78), (54, .02, .07, .84), (66, .03, .10, .98))
    c.dorsar(*ARCO['attack2'], solta=(43, 60))
    return congela(assenta(c).impacto(8.4, .03, 3).exagerar(1.35, 32).ritmar(*GOLPE).segurar(2, 4.2), 10, 25)


@novo('attack3')
def attack3(E, base):
    """Estocada: puxa o cotovelo esquerdo para trás e atravessa com o corpo inteiro numa linha."""
    c = Cena(E, base, arrasto=.7)
    c.pose(0, quadril=(-.02, .28, .86), giro=(6, 0, 44), coluna=(16, 6, 30), olhar=(0, -1, .34), inclina=4, boca=8, clE=(12, -30), clD=(8, 26),
           mE=(.30, .30, -.22), cE=(.5, 1, .3), hE=(0, 0, 0), dE=-2, mD=(.04, -.60, .12), cD=(1, .2, -.4), dD=0)
    c.pose(4.4, olhar=(0, -1, .34), quadril=(-.03, .36, .80), giro=(2, 0, 56), coluna=(12, 8, 40), boca=0, mE=(.26, .36, -.14), clE=(14, -38), mD=(.0, -.62, .18))
    c.pose(6.3, quadril=(.0, .02, .78), giro=(22, 0, 4), coluna=(20, 2, 26), boca=28, mE=(.24, .02, -.08), cE=(1, .7, .2), mD=(.20, -.46, .02))
    c.pose(7.9, quadril=(.02, -.38, .70), giro=(38, -2, -32), coluna=(24, -4, -26), boca=38, clE=(10, 40), mE=(.04, -.70, .20), mD=(.44, .14, -.12), clD=(8, -20), cD=(1, .7, .2), dD=18, olhar=(0, -1, .22))
    c.pose(11, quadril=(.02, -.46, .69), giro=(42, -3, -40), coluna=(26, -5, -32), boca=38, mE=(.06, -.70, .24), mD=(.44, .36, .04), clD=(10, -32), olhar=(0, -1, .22))
    c.pose(18, quadril=(.02, -.45, .70), giro=(43, -3, -45), coluna=(28, -5, -36), boca=42, mE=(.22, -.66, .26), mD=(.45, .34, .02), olhar=(0, -1, .22))
    c.pose(27, quadril=(.02, -.38, .69), giro=(38, -2, -28), coluna=(28, -3, -24), boca=30, mE=(.20, -.66, .04), mD=(.45, .26, -.06), olhar=(0, -1, .22))
    c.pose(38, quadril=(.02, -.12, .78), giro=(28, 0, 0), coluna=(36, -2, -14), boca=8, mE=(.16, -.54, -.06), clE=(8, 14), dE=14, mD=(.34, -.26, -.30), clD=(4, 10), cE=(1, .5, .2))
    troca_de_pe(c, 'L', 6.7, 8.7)
    c.guiar((0, -.03, .28, .95), (3, -.03, .33, .93), (5, -.03, .18, .87), (6, -.03, .04, .81), (7, -.02, -.29, .75), (8, -.03, -.66, .72), (9, -.03, -.36, .71), (10, -.03, -.24, .71), (12, -.02, -.10, .74), (16, -.02, -.05, .76), (26, .0, -.12, .77), (32, .06, -.06, .86), (46, .02, .05, .85), (61, .02, .10, .98))
    c.dorsar(*ARCO['attack3'], solta=(40, 58))
    return congela(assenta(c).impacto(8.6, .035, 2.5).exagerar(1.25, 32).dosar(.85, 32).ritmar(*GOLPE).segurar(2, 4.2), 12.5, 26)


@novo('attack4')
def attack4(E, base):
    """Gancho: afunda, e a perna de trás EMPURRA até esticar enquanto a direita dá o passo à frente; a garra sobe com ele, na ponta dos pés, e desce mordendo. Sem salto: no Zed os pés não saem do chão."""
    c = Cena(E, base, arrasto=.8)
    c.ergue = .02
    c.pose(0, quadril=(-.05, .16, .74), giro=(30, -6, -34), coluna=(38, -10, -28), olhar=(0, -1, .02), inclina=-8, boca=4, clE=(8, 26), clD=(-4, -8),
           mE=(.06, -.54, .10), cE=(1, .3, -.3), dE=10, mD=(.36, .14, -.50), cD=(1, .8, .2), hD=(20, 0, 0), dD=24)
    c.pose(4.6, quadril=(-.07, .20, .64), giro=(38, -8, -46), coluna=(46, -14, -34), boca=0, mD=(.34, .26, -.48), mE=(.04, -.58, .16))
    c.pose(6.4, quadril=(-.01, .0, .84), giro=(18, 0, -4), coluna=(24, -4, -20), boca=12, mD=(.34, -.22, -.56), mE=(.24, -.40, .06))
    c.pose(8, quadril=(.04, -.34, .86), giro=(4, 6, 28), coluna=(-8, 8, 16), olhar=(0, -1, .10), boca=30, mD=(.34, -.62, .14), cD=(1, .1, -.5), hD=(-30, 0, 0), dD=-2, clD=(20, 22), mE=(.44, .02, -.20), clE=(4, -12))
    c.pose(10.5, quadril=(.05, -.42, .88), giro=(-14, 10, 40), coluna=(-22, 14, 22), olhar=(0, -1, .30), inclina=8, boca=46, mD=(.42, -.30, .56), hD=(-40, 0, 0), clD=(34, 8), mE=(.52, .30, -.10), clE=(6, -28))
    c.pose(14, quadril=(.05, -.42, .87), giro=(-15, 11, 46), coluna=(-23, 14, 28), olhar=(0, -1, .28), boca=40, mD=(.56, -.08, .52), clD=(32, -10))
    c.pose(17.5, quadril=(.05, -.40, .85), giro=(-8, 8, 46), coluna=(-12, 10, 24), boca=46, mD=(.66, -.16, .34), olhar=(0, -1, .18))
    c.pose(21, quadril=(.03, -.34, .76), giro=(34, 0, 18), coluna=(44, 2, 6), olhar=(0, -1, -.24), inclina=0, boca=26, mD=(.40, -.34, -.24), cD=(1, .6, .2), hD=(10, 0, 0), dD=26, clD=(6, 18), mE=(.42, -.32, -.22), clE=(6, 14), dE=26, cE=(1, .6, .2))
    c.pose(23.5, quadril=(.03, -.34, .74), giro=(37, 0, 16), coluna=(48, 1, 4), boca=-2)
    c.pose(33, True, quadril=(.03, -.26, .77), giro=(30, 0, 16), coluna=(44, 0, 0), olhar=(0, -1, -.16), boca=22, mD=(.36, -.38, -.22))
    troca_de_pe(c, 'R', 6.2, 8)
    c.guiar((0, .03, .37, .92), (2, .03, .30, .88), (4, .03, .08, .82), (6, .03, -.27, .74), (7, .04, -.60, .73), (8, .05, -.36, .76), (9, .05, -.24, .79), (12, .05, -.08, .81), (18, .06, .0, .80), (22, .05, -.08, .74), (27, .02, -.15, .78), (32, -.02, -.05, .84), (46, .01, .06, .85), (60, .02, .10, .98))
    c.dorsar(*ARCO['attack4'], solta=(40, 58))
    return assenta(c).impacto(21.1, .05, 3).exagerar(1.1, 32).dosar(.68, 34).ritmar((0, 0), (4.6, 1.9), (6.4, 6.5), (8, 8), (10.5, 10.5), (14, 14.5), (17.5, 18.5), (21, 24), (23.5, 27), (33, 36), (54, 54)).segurar(2, 4.2)


def empala(lado):
    """Passiva: ergue-se nas pontas dos pés, despenca em cima do alvo, torce cravando duas vezes, arranca para cima e sacode."""
    def f(E, base):
        c = Cena(E, base, arrasto=.8)
        v, fim = lado, c.n - 1
        c.pose(0, quadril=(0, .20, .96), giro=(-4, 0, 24 * v), coluna=(-4, 0, 20 * v), olhar=(0, -1, .05), boca=14, clE=(18, -20), clD=(18, -20),
               mE=(.46, -.12, -.18), mD=(.46, -.12, -.18), cE=(1, .7, -.1), cD=(1, .7, -.1), dE=0, dD=0)
        c.ergue = 0.
        c.pose(3.8, quadril=(-.06 * v, .10, 1.06), giro=(-18, -6 * v, 36 * v), coluna=(-30, -6 * v, 30 * v), olhar=(0, -1, .20), boca=34,
               mE=(.58, .06, .40), mD=(.58, .06, .40), clE=(22, -30), clD=(22, -30), hE=(-24, 0, 0), hD=(-24, 0, 0))
        c.pose(5.1, quadril=(-.03 * v, -.26, 1.0), giro=(-10, -3 * v, 24 * v), coluna=(-26, -3 * v, 24 * v), boca=40)          # já cai para a frente com as garras ainda no alto: a perna de trás estica inteira
        c.pose(5.9, quadril=(0, -.46, .93), giro=(12, 0, 8 * v), coluna=(-8, 0, 14 * v), boca=42, mE=(.60, -.10, .36), mD=(.60, -.10, .36))
        c.pose(7.9, quadril=(.02 * v, -.34, .70), giro=(42, 0, -18 * v), coluna=(48, 0, -18 * v), olhar=(0, -1, .25), boca=46,
               mE=(.40, -.30, .46), mD=(.40, -.30, .46), clE=(4, 22), clD=(4, 22), hE=(-14, 0, 0), hD=(-14, 0, 0), dE=20, dD=20)          # peito a 97 graus: o +z dele aponta para a FRENTE, o -y para o chão
        c.pose(10.5, quadril=(.04 * v, -.36, .62), giro=(52, 5 * v, -26 * v), coluna=(54, 5 * v, -26 * v), olhar=(0, -1, .3), mE=(.46, -.34, .34), mD=(.46, -.34, .34), boca=34)
        c.pose(15, quadril=(-.05 * v, -.32, .70), giro=(48, -5, -10 * v), coluna=(48, -6, -10 * v), olhar=(.15 * v, -1, .20), boca=18)          # cravado: só o peso trabalha a ferida
        c.pose(20, quadril=(.07 * v, -.30, .74), giro=(50, 5, -16 * v), coluna=(54, 6, -18 * v), olhar=(-.10 * v, -1, .22), boca=40,
               dE=30, dD=30)
        c.pose(26, quadril=(-.07 * v, -.08, 1.00), giro=(0, -8 * v, 24 * v), coluna=(-20, -10 * v, 28 * v), olhar=(0, -1, .22), boca=46,
               mE=(.64, .04, .22), mD=(.56, .22, .02), cE=(.5, 1, -.5), cD=(.5, 1, -.5), clE=(18, -30), clD=(18, -30), dE=-6, dD=-6)
        c.pose(31.5, quadril=(.09 * v, -.04, .88), giro=(16, 7 * v, -8 * v), coluna=(12, 9 * v, -14 * v), olhar=(-.35 * v, -1, .12), inclina=-9 * v, boca=20,
               mE=(.56, -.06, -.14), mD=(.50, -.16, -.08), cE=(1, .7, .1), cD=(1, .7, .1), clE=(8, 0), clD=(12, 6), dE=18, dD=10)
        c.pose(37, quadril=(-.05 * v, .04, .96), giro=(8, -4 * v, 18 * v), coluna=(22, -5 * v, -2 * v), olhar=(.25 * v, -1, .10), inclina=7 * v, boca=30,
               mE=(.50, -.14, -.30), mD=(.46, -.30, -.16), dE=8, dD=24)
        if fim > 48:
            c.pose(43, quadril=(.11, .0, .83), giro=(20, 9, -12), coluna=(32, 9, -20), olhar=(-.5, -1, .0), inclina=-12, boca=6, mE=(.58, -.24, -.16), mD=(.40, -.40, -.06), clE=(2, 8), clD=(16, 4))
            c.pose(49, quadril=(-.07, .12, 1.03), giro=(0, -5, 24), coluna=(2, -6, 0), olhar=(.32, -1, .22), inclina=9, boca=26, mE=(.50, -.02, -.20), mD=(.52, -.10, -.26), clE=(22, -8), clD=(20, -6))
        if v:                                                                         # na 2 e na 3 ele troca de pé (q6 a q9), cada uma para um lado; na 1 fica afundado na base em que está
            troca_de_pe(c, 'L' if v > 0 else 'R', 5.9, 8.6)
            c.guiar((0, .03, .38, .94), (2, .03, .30, .93), (4, .03, .07, .87), (6, .04, -.29, .77), (7, .05, -.62, .74), (8, .04, -.46, .75), (9, .02, -.26, .77), (10, .0, -.17, .78), (12, -.02 * v, -.07, .80), (18, .0, -.02, .82), (24, .0, .0, .84),
                    (30, .0, .04, .88), (36, .02, .10, .86), (fim, .03, .10, .96))
        else:
            c.pe('L', (0, (.27, -.42), {'ponta': 0}), (30, (.32, -.46), {'fora': 24}), (fim - 14, (.34, -.42), {'fora': 24}), (fim - 5, PE_E, CHAO_E))
            c.pe('R', (0, (-.28, .46), {'fora': 38}), (3.8, (-.28, .46), {'fora': 38, 'ponta': 16}), (5.6, (-.28, .46), {'fora': 34, 'ponta': 34}), (7.6, (-.30, .46), {'fora': 40, 'desliza': True}), (30, (-.30, .46), {'fora': 40}), (fim - 3, PE_D, CHAO_D))
            c.guiar((0, .0, .22, 1.06), (1, .0, .19, 1.06), (2, .0, .07, 1.04), (3, .0, -.18, 1.01), (4, .0, -.40, .96), (5, .0, -.52, .91), (6, .0, -.43, .84), (7, .01, -.24, .73), (8, .02, -.13, .67), (10, .02, -.03, .69), (14, -.02, .04, .74), (20, .03, .06, .81),
                    (26, -.03, .06, .83), (32, .03, .05, .84), (37, .0, .03, .78), (43, .04, .02, .88), (fim, .03, .06, 1.0))
        c.dorsar(*ARCO['empala2' if v else 'empala'], solta=(fim - 16, fim - 2))
        return assenta(c.dosar(.62)).impacto(8.4, .05, 3.5).impacto(20.5, .025, 2.5, 7).ritmar((0, 0), (3.8, 2.2), (5.1, 4.4), (5.9, 6), (7.9, 8), (10.5, 11), (15, 17.5), (20, 22.5), (26, 28), (31.5, 33), (37, 40), (fim, fim))
    return f


novo('attackpass')(empala(0))
novo('attackpass2')(empala(1))
novo('attackpass3')(empala(-1))


# ------------------------------------------------------------------ habilidades

def virado(a, original):
    """Gira tudo para a direção que o clipe da Riot tinha (Q para trás, giro do E) e termina de frente."""
    n = a.n
    fim = np.round(original[-1] / 360) * 360
    a.corpo_todo(graus=original + (fim - original) * curva(n, [(0, 0), (n * .55, 0), (n - 1, 1)]), efeitos=False)


def rumo(E, base):
    from forja.animacao import Animador
    return Animador(E, base).rumo()


# Q: a emenda com a corrida e o parado, no meio do passo de volta. As chaves -4 e +4 (iguais dos dois lados do corte) mantêm a velocidade na emenda
Q_BOTE = dict(quadril=(.05, -.62, 0.8), giro=(31, 6, 34), coluna=(22.5, 8, 22), olhar=(.04, -1, .16), inclina=-4, boca=22, clE=(10, -26), clD=(2, 40),
              mD=(-.26, -.44, -.30), cD=(.8, .2, .4), hD=(14, 0, 0), dD=10, mE=(.50, .30, .10), cE=(1, .6, .2), dE=0)
Q_FIM = dict(quadril=(.0, -.30, 0.94), giro=(18, 0, 20), coluna=(13.5, 2, 8), olhar=(-.02, -1, .12), inclina=0, boca=14, clE=(12, -14), clD=(8, 24),
             mD=(.08, -.56, -.14), cD=(1, .3, .2), hD=(6, 0, 0), dD=4, mE=(.56, .10, -.04), cE=(1, .7, .2), dE=4)
Q_CAI = dict(quadril=(-.06, .16, 0.76), giro=(25.5, -5, 10), coluna=(26, -7, -8), olhar=(-.12, -1, .14), inclina=5, boca=24, clE=(8, 10), clD=(14, 4),
             mD=(.46, -.34, -.34), cD=(1, .5, .2), hD=(-14, 0, 0), dD=22, mE=(.50, -.26, -.30), cE=(1, .6, .1), dE=20)
Q_E, Q_D = (.30, .06), (-.13, -1.02)                 # os apoios do bote: a perna de trás passou à frente


def lanca(E, base):
    """Q: arremesso de corpo inteiro. Armado e baixo, peso na perna de trás (0 a 3); o peito desenrola e o braço estala por cima (4 a 7,5: solta); e o tiro
    LEVA o corpo junto: o quadril voa, a perna de trás passa à frente e ele pousa em bote (8 a 11). Descansa ali, e no fim já está voltando (22 a 25)."""
    c = Cena(E, base, arrasto=.45, vida=.6, atraso={'cabeca': .4, 'bracoE': .9})
    g = rumo(E, base)
    vira = g + (np.round(g[-1] / 360) * 360 - g) * curva(c.n, [(0, 0), (c.n * .55, 0), (c.n - 1, 1)])       # a mesma conta da 03 (tentáculos)
    perto = -.20 if np.ptp(vira) > 120 else -.65              # para dar meia-volta ele traz o quadril para cima dos pés: longe do eixo, girar varria o corpo pelo chão
    c.pose(0, quadril=(-.09, .29, 0.70), giro=(1.5, -8, -44), coluna=(-8, -11, -28), olhar=(-.22, -1, .06), inclina=-6, boca=10, clE=(8, 28), clD=(30, -38), mE=(.02, -.62, .14), cE=(1, .2, -.4), dE=-2,
           mD=(.28, .12, .50), cD=(1, .3, .2), hD=(-34, 0, 0), dD=24)
    c.pose(3.4, quadril=(-.10, .33, 0.66), giro=(0, -10, -50), coluna=(-12, -13, -32), boca=18, mD=(.26, .16, .50), hD=(-40, 0, 0))
    c.pose(5.6, quadril=(-.05, .20, 0.72), giro=(10.5, -4, -22), coluna=(-4, -6, -16), inclina=0, boca=32, olhar=(-.08, -1, .08), mD=(.26, .04, .64), mE=(.30, -.44, .10), clE=(8, 4))
    c.pose(7.6, quadril=(.0, -.04, 0.8), giro=(24, 2, 8), coluna=(13.5, 3, 6), olhar=(.0, -1, .14), boca=44, clD=(10, 44), mD=(.10, -.52, .42), cD=(1, .1, .1), hD=(16, 0, 0), dD=-8,
           mE=(.52, .02, -.02), clE=(8, -14), cE=(1, .6, .2))
    c.pose(9.6, quadril=(.05, -.44 if perto < -.5 else -.32, 0.94), giro=(37, 8, 34), coluna=(24, 8, 22), boca=40, mD=(-.18, -.54, -.04), mE=(.46, .36, .16), clE=(12, -28))
    c.pose(11.6, **{**Q_BOTE, 'quadril': (.06, -.70 if perto < -.5 else -.38, 0.72 if perto < -.5 else 0.78), 'giro': (39, 7, 40) if perto < -.5 else (32, 6, 36), 'coluna': (28, 9, 26) if perto < -.5 else (24, 8, 22), 'boca': 30})
    if perto > -.5:
        c.pose(16.5, **{**Q_BOTE, 'quadril': (.02, -.18, 0.9), 'giro': (15, 3, 24), 'coluna': (13.5, 5, 12), 'boca': 16, 'mE': (.34, .14, -.34)})
        c.pose(21, **{**Q_BOTE, 'quadril': (.01, -.16, 0.92), 'giro': (13.5, 2, 22), 'coluna': (12, 4, 10), 'boca': 14, 'mE': (.36, .12, -.32)})
    else:
        c.pose(14.5, **{**Q_BOTE, 'quadril': (.05, -.62, 0.8)})
        c.pose(21, **{**Q_BOTE, 'quadril': (.05, -.65, 0.78), 'boca': 14, 'giro': (33, 6, 32)})
    c.pose(25, **Q_FIM)
    c.pose(29, **Q_CAI)
    # medido no Zed: agacha de pés JUNTOS lá na frente, o quadril vai buscá-los, e no 9 ele salta; passa o clipe inteiro no ar (quadril a 1,45 m) e só pousa no fim
    c.pe('L', (0, (.10, -.52), {'fora': 8, 'ponta': 24}), (7, (.10, -.52), {'fora': 8, 'ponta': 26}), (9, (.10, -.50), {'fora': 8, 'ponta': 58}), (10, (.08, -.34), {'alto': .34, 'ponta': 66}), (12, (.09, -.14), {'alto': .88, 'ponta': 58}),
         (15, (.09, -.07), {'alto': .92, 'ponta': 48}), (20, (.09, .0), {'alto': .92, 'ponta': 44}), (25, (.18, -.20), {'alto': .16, 'ponta': 30, 'fora': 16}), (26, (.20, -.28), {'alto': .06, 'fora': 18}))
    c.pe('R', (0, (-.10, -.47), {'fora': 8, 'ponta': 24}), (7, (-.10, -.47), {'fora': 8, 'ponta': 28}), (9, (-.10, -.47), {'fora': 8, 'ponta': 40}), (10, (-.07, -.57), {'alto': .02, 'ponta': 44}), (12, (-.07, -.63), {'alto': .22, 'ponta': 40}),
         (15, (-.07, -.50), {'alto': .54, 'ponta': 46}), (20, (-.08, -.42), {'alto': .66, 'ponta': 50}), (25, (-.18, .34), {'alto': .04, 'ponta': 36, 'fora': 20}), (26, (-.24, .46), {'alto': .02, 'ponta': 24, 'fora': 34}))
    c.guiar((0, 0, -.40, .60), (2, 0, -.46, .65), (4, 0, -.57, .70), (6, 0, -.68, .71), (7, 0, -.75, .71), (8, -.03, -.84, .66), (9, 0, -.90, 1.14), (10, 0, -.58, 1.36), (12, 0, -.05, 1.44), (15, 0, .08, 1.44), (20, 0, .12, 1.43), (22, .01, .16, 1.33), (25, .0, .20, 1.02))
    c.dorsar(*ARCO['lanca'], bracos=.85)
    if np.ptp(vira) < 40:
        return c.depois(lambda a: virado(a, g))
    return c.virar(vira, L=((9, 25),), R=((10, 25),))               # a meia-volta é no ar: os pés giram com o corpo


for _d in ('-180', '-90', '0', '90', '180'):
    novo('spell1_' + _d)(lanca)


@novo('spell1_toidle')
def q_parado(E, base):
    """Fim do Q parado: o passo para trás pousa e o corpo cai baixo com o peso (0 a 4), espera, levanta com a perna esquerda vindo à frente (11 a 17) e as garras se acomodam depois."""
    c = Cena(E, base, arrasto=.8, vida=.6, atraso={'cabeca': 1., 'bracoE': 1.5})
    c.pose(-4, **{**Q_BOTE, 'quadril': (.05, -.65, 0.78), 'boca': 14, 'giro': (33, 6, 32)})
    c.pose(0, **Q_FIM)
    c.pose(4, **Q_CAI)
    c.pose(10.5, **{**Q_CAI, 'quadril': (-.07, .15, 0.79), 'boca': 12, 'dD': 14, 'olhar': (-.18, -1, .12)})
    c.pose(16, quadril=(.05, .02, .92), giro=(14, 5, 34), coluna=(16, -2, -4), olhar=(.08, -1, .12), inclina=-6, boca=10, clE=(20, -20), clD=(18, 10), mE=(.58, .16, -.10), mD=(.44, -.44, .02), hD=(-24, 0, -10), hE=(-16, 0, 0), dD=-4, dE=0)
    c.pe('L', (0, (.22, -.32), {'fora': 20}), (16, (.23, -.33), {'fora': 20, 'desliza': True}), (20, PE_E, CHAO_E))
    c.pe('R', (0, (-.44, .56), {'fora': 44, 'ponta': 20}), (1, (-.50, .58), {'fora': 44, 'ponta': 24, 'desliza': True}), (15.4, (-.50, .58), {'fora': 44, 'ponta': 24}), (20, PE_D, CHAO_D))
    c.guiar((0, -.05, .22, 1.0), (1, -.09, .20, .72), (2, -.09, .17, .52), (4, -.06, .15, .46), (6, -.06, .19, .44), (8, -.06, .22, .47), (10, -.06, .24, .54), (12, -.05, .23, .61), (15, -.03, .17, .86), (17, .0, .11, .95), (20, .03, .06, 1.0), (27, .03, .05, .99))
    c.dorsar(*ARCO['q_parado'], solta=(17, 25))
    return assenta(c, 21.5)


@novo('spell1_torun')
def q_correndo(E, base):
    """Fim do Q em movimento: sai do arremesso empurrando com a perna de trás; a corrida entra por cima (CORRE)."""
    c = Cena(E, base, arrasto=.8)
    c.pose(-4, **{**Q_BOTE, 'quadril': (.05, -.65, 0.75), 'boca': 14, 'giro': (33, 6, 32)})
    c.pose(0, **Q_FIM)
    c.pose(4, quadril=(.03, -.20, 0.71), giro=(33, 5, 30), coluna=(32, 5, 18), olhar=(0, -1, .16), boca=8, clD=(4, 32), mD=(.02, -.58, -.30), mE=(.52, .26, .02), clE=(14, -24), dD=26)          # junta: o peso todo na perna da frente
    c.pose(9.5, quadril=(-.02, -.12, 1.11), giro=(7.5, -6, -14), coluna=(3, -6, -18), olhar=(0, -1, .10), boca=30, clE=(6, 26), clD=(20, -24), mE=(.20, -.62, .04), cE=(1, .3, 0), mD=(.56, .22, .04), cD=(1, .8, .1), hD=(-20, 0, 0), dD=2, dE=4)      # salta: os braços trocam de lado no ar
    c.pose(15, quadril=(.0, .04, .82), giro=(30, 4, -8), coluna=(32, 2, 12), boca=12, mD=(.40, -.24, -.38), mE=(.42, -.16, -.44), hD=(0, 0, 0), clE=(4, 0), clD=(4, 8), dD=20, dE=22)
    c.pe('L', (0, (.08, -.17), {'alto': .72, 'ponta': 30}), (2, (.12, -.35), {'alto': .38, 'ponta': 10}), (4, (.16, -.48)), (6, (.16, -.27), {'desliza': True}), (8, (.14, .08), {'desliza': True, 'ponta': 20}), (10, (.13, .31), {'alto': .02, 'ponta': 50}), (12, (.13, .47), {'alto': .06, 'ponta': 60}), (15, (.11, .61), {'alto': .16, 'ponta': 60}))
    c.pe('R', (0, (-.13, -.56), {'alto': .26}), (2, (-.14, -.22)), (4, (-.14, .19), {'desliza': True, 'ponta': 20}), (7, (-.17, .44), {'alto': .08, 'ponta': 50}), (9, (-.16, .49), {'alto': .22, 'ponta': 60}), (10, (-.14, .42), {'alto': .30, 'ponta': 60}), (12, (-.14, .20), {'alto': .46, 'ponta': 40}), (15, (-.12, -.09), {'alto': .48, 'ponta': 20}))
    c.guiar((0, -.04, .0, 1.30), (2, -.05, .0, 1.02), (4, -.06, .0, .77), (6, -.06, -.04, .72), (7, -.06, -.06, .78), (8, -.05, -.08, .91), (9, -.04, -.09, 1.03), (10, -.04, -.10, 1.14), (12, -.03, -.10, 1.23), (15, -.03, -.07, 1.24))
    c.dorsar(*ARCO['q_correndo'], solta=(12, 20))
    return c


def rasga(E, base, solta=0.):
    """W: a sombra sai do corpo já no começo (2500 por segundo, regra do jogo). UM gesto só, como a Riot: de bola a aberto, num bote para onde a sombra vai
    (0 a 4); a pele rasga e vai com ela. Depois ele SEGURA o peito aberto, e só no fim fecha devagar para a espreita."""
    c = Cena(E, base, arrasto=.5, vida=.6, atraso={'cabeca': .6 + .3 * solta, 'bracoD': 1. + 1.3 * solta, 'bracoE': .3 * solta})
    c.pose(0, quadril=(0, .16, .66), giro=(36, 0, -16), coluna=(54, 0, -14), olhar=(0, -1, -.10), boca=4, clE=(0, 24), clD=(0, 24),
           mE=(.0, -.52, .02), mD=(.0, -.56, -.04), cE=(1, 0, -.3), cD=(1, 0, -.3), dE=36, dD=36)
    c.pose(4.1, quadril=(.02, -.22, .98), giro=(-6, 0, 6), coluna=(-24, 0, 4), olhar=(0, -1, .26), boca=44, clE=(18, -32), clD=(18, -32),
           mE=(.60, .0, .16), mD=(.60, .02, .22), cE=(.6, 1, -.4), cD=(.6, 1, -.4), hE=(-28, 0, 0), hD=(-28, 0, 0), dE=-8, dD=-8)
    c.pose(12.5, quadril=(.03, -.27, .94), giro=(-1, 2, 2), coluna=(-17, 2, 0), olhar=(.04, -1, .22), boca=26, mE=(.60, -.06, .10), mD=(.58, -.08, .16), dE=0, dD=0, clE=(16, -26), clD=(16, -26))
    c.pose(17.5, quadril=(-.04, -.22, .78), giro=(24, -4, 8), coluna=(26, -6, 4), olhar=(-.10, -1, .12), inclina=4, boca=16, mE=(.42, -.46, -.10), mD=(.44, -.44, -.04), cE=(1, .6, 0), cD=(1, .6, 0), hE=(0, 0, 0), hD=(0, 0, 0), dE=26, dD=24, clE=(8, 8), clD=(8, 8))
    c.pe('L', (0, (.10, -.30), {'fora': 14, 'alto': .22, 'ponta': 40}), (2, (.35, -.62), {'fora': 18, 'alto': .06, 'ponta': 10}), (3.4, (.39, -.64), {'fora': 20, 'desliza': True}), (13, (.39, -.64), {'fora': 20}), (17, (.24, -.38), {'fora': 20, 'arco': .05}), (24, PE_E, CHAO_E))
    c.pe('R', (0, (-.10, .0), {'fora': 20, 'alto': .22, 'ponta': 40}), (2, (-.29, .43), {'fora': 36, 'alto': .02, 'ponta': 20}), (3.4, (-.34, .47), {'fora': 40, 'desliza': True, 'ponta': 14}), (14, (-.34, .47), {'fora': 40, 'ponta': 14}), (18.5, (-.18, .55), {'fora': 40, 'ponta': 20, 'arco': .04}), (24, PE_D, CHAO_D))
    c.guiar((0, -.03, -.28, 1.50), (1, -.03, -.27, 1.36), (2, -.03, -.23, 1.18), (3, -.02, -.15, 1.0), (4, .0, -.09, .94), (6, .0, -.06, 1.0), (12, .0, -.06, 1.04), (15, .0, -.06, 1.17), (18, .0, -.04, 1.20), (20, .01, -.03, 1.17), (23, .02, .02, 1.02), (25, .03, .04, .98))
    c.dorsar(*ARCO['rasga'], solta=(18, 25))
    return assenta(c.dosar(.65)).impacto(4, .02, 1.5, 6)


novo('spell2_cast')(rasga)
novo('spell2_cast_move')(lambda E, base: rasga(E, base, 1.4))           # correndo as partes se soltam mais: a cabeça e o braço direito chegam depois


# E: no alto o corpo é uma linha: braço esquerdo no céu, direito para baixo, joelho recolhido. As três saídas começam nela
E_ALTO = dict(quadril=(.02, .02, 1.74), giro=(-8, 8, 4), coluna=(-18, 10, -44), olhar=(-.30, -1, .30), inclina=6, boca=36, clE=(36, -10), clD=(-10, -20),
              mE=(.16, .02, .73), mD=(.28, .16, -.62), cE=(.5, 1, .2), cD=(.5, 1, .2), dE=-4, dD=-4)
E_FIM = {**E_ALTO, 'quadril': (.0, -.02, 1.78), 'giro': (4, 5, 2), 'coluna': (2, 5, -24), 'olhar': (-.10, -1, .02), 'inclina': 2, 'boca': 22, 'clE': (22, -6), 'clD': (12, -4),
         'mE': (.44, -.22, .20), 'mD': (.46, -.20, .02), 'cE': (.8, .8, .1), 'cD': (.8, .8, .1), 'dE': 14, 'dD': 14}           # já de mãos inteiras, recolhido: daqui arma o martelo
E_PES = (((.09, -.24), {'alto': 1.25, 'ponta': 56}), ((-.07, -.03), {'alto': .64, 'ponta': 50}))


@novo('spell3')
def moinho(E, base):
    """E: o QUADRIL puxa. Pés cravados, a bacia gira por cima deles e arrasta o peito, que vem atrasado (0 a 3); as pernas, torcidas, desenrolam de uma vez e o lançam (3,5 a 6); lá em cima a
    bacia já parou e os ombros passam do ponto (6 a 11). A perna de apoio estica inteira, a outra enrola no peito. Medido no Zed, que faz assim; até aqui o nosso girava inteiro, como estátua num prato."""
    r = rumo(E, base)
    c = Cena(E, base, arrasto=.5, vida=0)
    c.pose(0, quadril=(-.02, -.02, .90), giro=(22, -12, -14), coluna=(24, -8, 34), olhar=(.20, -1, .0), boca=8, clE=(4, 26), clD=(10, -20),
           mE=(.56, -.34, -.10), mD=(.58, .10, .14), dE=6, dD=6, cE=(.6, 1, .1), cD=(.6, 1, .1))
    c.pose(1.6, quadril=(-.10, -.03, .92), giro=(24, -18, -20), coluna=(24, 6, 44), olhar=(.40, -1, .0), mE=(.62, -.30, -.12), mD=(.62, .06, .18))          # a bacia sai na frente e cai para um lado; a cabeça fica no alvo
    c.pose(3.6, quadril=(.10, .04, 1.04), giro=(8, 14, -10), coluna=(4, 12, 24), olhar=(.25, -1, .10), boca=42, inclina=8, mE=(.68, -.20, .16), mD=(.66, -.16, -.10), cE=(.5, 1, .2), cD=(.5, 1, .2),
           dE=-4, dD=-4, clE=(18, -16), clD=(4, -8))
    c.pose(6, quadril=(.07, .02, 1.50), giro=(-6, 16, 6), coluna=(-14, 14, -20), olhar=(-.10, -1, .25), inclina=10, boca=42, mE=(.26, -.02, .68), mD=(.38, .10, -.58), clE=(34, -14), clD=(-6, -14))
    c.pose(8, **E_ALTO)
    c.pose(11.5, quadril=(.01, .0, 1.88), giro=(-3, 7, 3), coluna=(-9, 8, -36), olhar=(-.20, -1, .16), inclina=4, boca=28, mE=(.32, -.10, .52), mD=(.40, -.02, -.32), clE=(28, -8), clD=(2, -12), dE=4, dD=4)
    c.pose(15, **E_FIM)                     # do 8 ao 15 um movimento só: os braços descem e recolhem enquanto as lâminas murcham (o Zed faz igual). Segurar a pose do 8 parecia congelado
    # o direito é o eixo: fica no chão até o corpo sair; o esquerdo varre para dentro e enrola
    no_chao = lambda x, y: tuple(rot((0, 0, 1), -r[0])[:2, :2] @ (x, y))                 # enquanto fincado, o pé é escrito no MUNDO
    # trajetória medida no Zed: o direito fica cravado até o 4 e gira sobre o dedo, a sola sobe de chapada a ponta sem voltar; o esquerdo cruza rente ao eixo, quase em linha reta.
    # No ar os dois sobem até o 11,5 e já caem: parados na mesma altura do 8 ao 15, o corpo parecia pendurado num fio
    c.pe('R', (0, no_chao(-.18, .18), {'fora': 4, 'ponta': 10}), (2, no_chao(-.18, .18), {'fora': 4, 'ponta': 12}), (4.2, no_chao(-.17, .17), {'fora': 62, 'ponta': 32, 'alto': .015, 'desliza': True}), (5.2, (-.02, .02), {'alto': .23, 'ponta': 44, 'fora': 40}),
         (6.4, (.02, .04), {'alto': .48, 'ponta': 50}), (8, (-.02, .04), {'alto': .63, 'ponta': 53}), (11.5, (-.05, .0), {'alto': .80, 'ponta': 55}), (15, *E_PES[1]))
    c.pe('L', (0, no_chao(.62, -.36), {'alto': .06, 'fora': 20, 'ponta': 72}), (1, no_chao(.55, -.34), {'alto': .06, 'fora': 20, 'ponta': 62}), (2, no_chao(.40, -.27), {'alto': .10, 'fora': 20, 'ponta': 56}),
         (3, no_chao(.05, -.03), {'alto': .16, 'fora': 16, 'ponta': 60}), (4.2, no_chao(-.18, .20), {'alto': .34, 'ponta': 62}), (5.2, (-.04, .06), {'alto': .78, 'ponta': 62}),
         (6.4, (.06, -.06), {'alto': 1.18, 'ponta': 61}), (8, (.08, -.18), {'alto': 1.38, 'ponta': 61}), (11.5, (.09, -.22), {'alto': 1.60, 'ponta': 61}), (15, *E_PES[0]))
    c.fincar(r, R=(0, 4.2, 6.8), L=(0, 4.0, 6.4))
    return c.depois(lambda a: a.corpo_todo(graus=r))


def rumo_da_queda(r):
    """O clipe da Riot para a corrida rápida começa 18° mais virado que o fim do E: aqui sai do mesmo rumo e chega ao dela antes da corrida entrar."""
    falta = -20. - r[0]
    return r + (falta - 360 * np.round(falta / 360)) * np.interp(np.arange(len(r)), [0, 1, 4, 5], [1, .95, .05, 0])


def no_mundo(r, *chaves):
    """Caminho do quadril escrito no MUNDO para um clipe que ainda vai girar r[quadro] graus com `corpo_todo`."""
    k, t = np.array(chaves, float), np.arange(len(r))
    p = np.stack([np.interp(t, k[:, 0], k[:, j]) for j in (1, 2, 3)], 1)
    return [(q, *v) for q, v in zip(t, np.einsum('nij,nj->ni', rot((0, 0, 1), -r), p))]


def pes_da_queda(c, r, E, D):
    """Pés escritos no mundo: enquanto o corpo gira por cima deles, eles não giram junto. No Zed os dois caem JUNTOS e ele se agacha em cima, na ponta dos pés; o nosso caía de base aberta."""
    v = rot((0, 0, 1), -r[0])[:2, :2]
    p = lambda s, ks: [(q, tuple(v @ x), {**o, 'fora': o.get('fora', 14) - s * r[0]}) for q, x, o in ks]
    c.pe('L', (0, *E_PES[0]), *p(1, E)).pe('R', (0, *E_PES[1]), *p(-1, D))
    return c.fincar(r, L=(0, 98, 99), R=(0, 98, 99))


def queda(c):
    """Saída do E: da linha no ar arma o martelo atrás da cabeça (2,5), despenca acelerando e esmaga o chão (5,5)."""
    c.pose(0, **E_FIM)
    c.pose(2.9, quadril=(.0, -.04, 1.60), giro=(-5, -3, 3), coluna=(-14, -3, 0), olhar=(0, -1, -.30), inclina=0, boca=46, mE=(.32, .18, .60), mD=(.34, .18, .58), cE=(1, .2, .2), cD=(1, .2, .2),
           dE=0, dD=0, clE=(32, -32), clD=(32, -32))
    c.pose(5.1, quadril=(.04, -.26, 1.14), giro=(16, 0, -3), coluna=(8, 0, -6), olhar=(0, -1, -.15), mE=(.40, -.34, .46), mD=(.40, -.34, .46), clE=(16, 0), clD=(16, 0))
    c.pose(7.2, quadril=(.04, -.36, .54), giro=(37, 4, -10), coluna=(41, 4, -12), olhar=(0, -1, .0), boca=44, mE=(.46, -.22, .22), mD=(.40, -.40, .20), hE=(-26, 0, 0), hD=(-26, 0, 0),          # peito a 100°: o chão fica no −y dele
           cE=(1, .7, .1), cD=(1, .7, .1), clE=(4, 24), clD=(4, 24), dE=22, dD=22)
    return c


@novo('spell3_toidle')
def e_parado(E, base):
    """Cai do giro, esmaga o chão, sacode o peso de um lado a outro e levanta."""
    r = rumo(E, base)
    c = queda(Cena(E, base, arrasto=.6))
    # o peso assenta no chão; ergue-se arqueado num urro; volta à espreita. Três movimentos largos e lentos, não um chacoalhão
    c.pose(9.5, quadril=(-.02, -.34, .58), giro=(36, -4, -16), coluna=(38, -4, -18), olhar=(-.20, -1, .10), boca=20)
    c.pose(15, quadril=(.02, -.10, .98), giro=(0, 3, 16), coluna=(-14, 4, 10), olhar=(.10, -1, .32), inclina=-5, boca=42, mE=(.56, .12, -.30), mD=(.54, .02, -.22), cE=(1, .7, .2), cD=(1, .7, .2),
           hE=(-16, 0, 0), hD=(-16, 0, 0), clE=(22, -28), clD=(22, -22), dE=0, dD=0)
    g = {'ponta': 26, 'desliza': True}
    pes_da_queda(c, r, [(2, (.13, -.26), {'alto': .80, 'ponta': 62}), (4, (.18, -.35), {'alto': .30, 'ponta': 30}), (6, (.25, -.38), g), (10, (.25, -.40), g), (15, (.28, -.33), {'desliza': True}), (22, PE_E, {'fora': CHAO_E.get('fora', 14), 'desliza': True})],
                 [(2, (.07, -.17), {'alto': .44, 'ponta': 34}), (4, (.09, -.28), {'alto': .28, 'ponta': 30}), (6, (.10, -.29), g), (10, (.10, -.31), g), (20, (.11, -.24), {'ponta': 24, 'desliza': True}), (25.5, (-.10, .04), {'ponta': 30, 'fora': 24, 'arco': .02}), (30, PE_D, {'fora': CHAO_D.get('fora', 40), 'arco': .03})])
    c.guiar(*no_mundo(r, (0, .0, -.02, 1.80), (2, .06, -.13, 1.74), (4, .14, -.21, 1.50), (5, .18, -.30, .98), (6, .22, -.36, .50), (7, .21, -.36, .48), (9, .20, -.35, .53), (12, .18, -.33, .59), (15, .23, -.35, .62), (17, .29, -.43, .70), (20, .34, -.50, .87), (23, .29, -.40, 1.08), (26, .21, -.25, 1.14), (28, .11, -.10, 1.02), (30, .05, .02, .94), (35, .03, .05, .98)))
    c.dorsar(*ARCO['queda'], solta=(26, 34))
    return assenta(assenta(c, 22)).impacto(7.2, .03, 3, 6).depois(lambda a: a.corpo_todo(graus=r))


def e_correndo(E, base):
    """Cai do giro já jogando o corpo para a frente; a corrida entra por cima (CORRE)."""
    r = rumo_da_queda(rumo(E, base))
    c = queda(Cena(E, base, arrasto=.5))
    c.pose(8.8, quadril=(.0, -.26, .68), giro=(35, -2, 4), coluna=(36, -3, 8), mE=(.56, -.16, -.20), mD=(.34, -.54, .06), boca=20, hE=(0, 0, 0))
    c.pose(13, quadril=(.0, .0, .84), giro=(30, 0, -8), coluna=(36, 0, 8), mE=(.40, -.30, -.30), mD=(.40, -.30, -.30), olhar=(0, -1, .08), hD=(0, 0, 0))
    g = {'ponta': 26, 'desliza': True}
    pes_da_queda(c, r, [(2, (.13, -.29), {'alto': .80, 'ponta': 62}), (4, (.18, -.40), {'alto': .30, 'ponta': 30}), (6, (.14, -.38), g), (10, (.13, -.25), g), (12, (.14, -.11), g), (15, (.14, .06), {'alto': .06, 'ponta': 40}), (20, (.14, .0), {'alto': .12, 'ponta': 20})],
                 [(2, (.07, -.22), {'alto': .44, 'ponta': 34}), (4, (.06, -.37), {'alto': .28, 'ponta': 30}), (6, (-.06, -.29), g), (10, (-.06, -.16), g), (12, (-.06, -.04), g), (15, (-.08, .11), g), (20, (-.10, .43), {'ponta': 40, 'alto': .02})])
    c.guiar(*no_mundo(r, (0, .0, -.02, 1.80), (2, .04, -.14, 1.74), (4, .06, -.21, 1.50), (5, .07, -.30, .98), (6, .07, -.36, .54), (7, .07, -.33, .48), (8, .07, -.29, .47), (9, .07, -.24, .48), (10, .06, -.19, .50), (12, .05, -.09, .59), (15, .02, -.04, .84), (20, -.02, .02, 1.15)))
    c.dorsar(*ARCO['queda'][:8], (11, 5, 47), (14, 11, 49), (17, 15, 45), (22, 16, 50), solta=(13, 20))
    return c.impacto(7.2, .03, 3, 5).depois(lambda a: a.corpo_todo(graus=r))


novo('spell3_torun')(e_correndo)
novo('spell3_torunfast')(e_correndo)


def passiva_correndo(lado):
    """Sai da cravada arrancando as patas e já empurrando; a corrida entra por cima (CORRE)."""
    def f(E, base):
        c = Cena(E, base, arrasto=.8)
        v = lado
        c.pose(0, quadril=(.04 * v, -.34, .68), giro=(50, 5 * v, -24 * v), coluna=(56, 5 * v, -24 * v), olhar=(0, -1, -.05), boca=34, clE=(4, 22), clD=(4, 22),
               mE=(.60, -.32, -.40), mD=(.60, -.32, -.40), cE=(1, .7, -.1), cD=(1, .7, -.1), dE=20, dD=20)
        c.pose(7, quadril=(-.04 * v, -.18, .86), giro=(12, -4, 16), coluna=(6, -4, 16), olhar=(0, -1, .22), boca=40, mE=(.58, .0, -.10), mD=(.62, .10, -.18), clE=(16, -14), clD=(14, -20))
        c.pose(12, quadril=(.0, .0, .86), giro=(30, 0, -8), coluna=(36, 0, 6), olhar=(0, -1, .08), boca=14, mE=(.66, -.30, -.18), mD=(.66, -.30, -.18))
        c.pe('L', (0, (.46, -.55), {'fora': 24}), (2, (.36, -.27), {'fora': 20, 'desliza': True}), (4, (.21, .08), {'desliza': True, 'ponta': 16}), (6, (.14, .28), {'alto': .02, 'ponta': 44}), (9, (.13, .57), {'alto': .10, 'ponta': 60}), (12, (.12, .59), {'alto': .20, 'ponta': 60}), (15, (.12, .50), {'alto': .24, 'ponta': 50}))
        c.pe('R', (0, (-.38, .56), {'fora': 36, 'ponta': 16}), (2, (-.38, .78), {'fora': 26, 'ponta': 24, 'desliza': True}), (4, (-.32, .92), {'alto': .10, 'ponta': 60}), (6, (-.25, .60), {'alto': .36, 'ponta': 64}), (8, (-.19, .26), {'alto': .44, 'ponta': 40}), (10, (-.14, .0), {'alto': .46, 'ponta': 20}), (12, (-.12, -.15), {'alto': .32}), (15, (-.12, -.18)))
        c.guiar((0, -.02, .01, .76), (2, -.02, -.06, .69), (4, -.02, -.09, .89), (6, -.01, -.11, 1.14), (8, -.01, -.10, 1.24), (12, -.01, -.07, 1.26), (15, -.02, -.04, 1.22))
        c.dorsar(*ARCO['arranca'], solta=(6, 13))
        return c
    return f


for _n, _v in (('attackpassive', 0), ('attackpassive2', 1), ('attackpassive3', -1)):
    novo(_n + '_to_run')(passiva_correndo(_v))
    novo(_n + '_to_runfast')(passiva_correndo(_v))


# saídas que terminam correndo: (ciclo, quadro em que a corrida começa a entrar, quadro em que manda sozinha)
CORRE = {'spell1_torun': ('run', 11, 21), 'spell3_torun': ('run', 11, 19), 'spell3_torunfast': ('run_fast', 10, 17),
         **{f'attackpassive{i}_to_{c}': (c2, 5, 14) for i in ('', '2', '3') for c, c2 in (('run', 'run'), ('runfast', 'run_fast'))}}


# ------------------------------------------------------------------ R: a trajetória do quadril é a da Riot (o jogo e os efeitos contam com ela)

def trilha(E, base):
    from forja.animacao import Animador
    return Animador(E, base).pos('RootUpper')


@novo('spell4_leadin')
def mergulho(E, base):
    """R, ida: abre o corpo como quem vai dar o bote, junta as garras sobre a cabeça e é engolido pelo chão, torcendo."""
    p = trilha(E, base)
    c = Cena(E, base, arrasto=.5, vida=0)
    c.pose(0, quadril=(0, 0, 1.0), giro=(30, 0, -20), coluna=(44, 0, -24), olhar=(0, -1, -.1), boca=6, clE=(4, 26), clD=(4, 26), mE=(-.20, -.50, -.04), mD=(-.20, -.54, -.10), dE=30, dD=30)
    c.pose(3, giro=(12, 0, -4), coluna=(8, 0, -6), mE=(.36, -.36, .02), mD=(.36, -.38, .0))
    c.pose(7, giro=(-12, 0, 10), coluna=(-26, 0, 12), olhar=(0, -1, .3), boca=40, mE=(.62, .10, .24), mD=(.62, .10, .24), clE=(22, -30), clD=(22, -30), dE=-6, dD=-6)
    c.pose(14, giro=(4, 8, 36), coluna=(-14, 8, 30), olhar=(.2, -1, .4), boca=30, mE=(.30, -.02, .62), mD=(.34, .10, .58))
    c.pose(24, giro=(22, -6, -20), coluna=(22, -8, -30), olhar=(-.2, -1, .1), boca=18, mE=(.14, -.10, .66), mD=(.14, -.06, .66), dE=20, dD=20)
    c.pose(35, giro=(40, 0, 30), coluna=(40, 0, 34), olhar=(0, -1, -.2), boca=34, mE=(.10, -.22, .64), mD=(.10, -.22, .64))
    for l, s in (('L', 1), ('R', -1)):
        c.pe(l, (0, (s * .30, -.10 * s), {'fora': 26}), (7, (s * .30, -.10 * s), {'fora': 26}), (14, (s * .18, .05), {'alto': .18, 'ponta': 40}), (35, (s * .08, .04), {'alto': .10, 'ponta': 65}))
    return c.depois(lambda a: a.corpo_todo(p - (0, 0, 1.0)))


@novo('spell4_dash')
def cravada(E, base):
    """R, volta: irrompe encolhido e VOA deitado, uma garra à frente, a perna direita reta atrás e a esquerda recolhida, os tentáculos como cauda. O Zed faz o clipe inteiro no ar, com o quadril a
    1,2 m; o nosso cravava no chão no quadro 8, com o corpo em pé e tudo aberto em volta: o contrário. Até o ÚLTIMO quadro: pousar no fim, para casar com o parado, foi rejeitado; quem costura é a mistura do grafo."""
    p = trilha(E, base)
    c = Cena(E, base, arrasto=.35, vida=.8)
    z = lambda q: float(np.interp(q, np.arange(len(p)), p[:, 2]))
    c.ergue = 0.
    c.pose(0, quadril=(0, 0, z(0)), giro=(48, 0, -20), coluna=(44, 0, -24), olhar=(0, -1, -.1), boca=4, clE=(6, 24), clD=(6, 24), mE=(-.16, -.50, -.10), mD=(-.16, -.54, -.14), dE=36, dD=36)
    c.pose(1, quadril=(0, 0, z(1)), giro=(48, 0, -18), coluna=(26, 0, -22), mE=(.24, -.20, -.30), mD=(.10, -.44, .20), dE=16, dD=16)
    c.pose(2.2, quadril=(0, 0, z(2.2)), giro=(54, 0, -12), coluna=(8, 0, -16), olhar=(0, -1, .02), boca=34, clD=(24, 26), clE=(8, -24), mD=(.10, -.40, .52), mE=(.38, .12, -.46), cE=(.6, 1, .1), cD=(.8, .3, -.4), hD=(-10, 0, 0), dE=6, dD=-8)
    c.pose(4, quadril=(0, 0, z(4)), giro=(64, 4, -8), coluna=(2, 2, -18), olhar=(0, -1, .02), boca=46, clD=(30, 30), mD=(.06, -.42, .56), mE=(.42, .20, -.46), hE=(-20, 0, 0))
    c.pose(9, quadril=(0, 0, z(9)), giro=(56, -4, -14), coluna=(6, -3, -10), olhar=(0, -1, .04), boca=30, mD=(.12, -.44, .52), mE=(.46, .10, -.42))
    c.pose(15, quadril=(0, 0, z(15)), giro=(54, 3, -8), coluna=(8, 2, -14), boca=40, mD=(.16, -.46, .48), mE=(.48, .06, -.40))
    c.pose(21, quadril=(0, 0, z(21)), giro=(56, -3, -12), coluna=(6, -2, -12), olhar=(0, -1, .02), boca=30, mD=(.12, -.43, .52), mE=(.45, .12, -.43))
    c.pose(27, quadril=(0, 0, z(27)), giro=(55, 2, -10), coluna=(7, 1, -13), olhar=(0, -1, .02), boca=38, mD=(.14, -.45, .50), mE=(.46, .09, -.41))
    R = lambda q, y, d, g=112: (q, (-.12, y), {'alto': max(0, z(q) - d), 'ponta': g})
    c.pe('R', (0, (-.14, .10), {'alto': z(0) - .34, 'ponta': 60}), (1, (-.14, .34), {'alto': z(1) - .56, 'ponta': 80}), R(2.2, .84, 1.0, 100), R(4, 1.16, .74), R(9, 1.10, .82), R(15, 1.06, .88), R(21, 1.09, .84), R(27, 1.07, .86))
    L = lambda q, y, d, g=104: (q, (.15, y), {'alto': max(0, z(q) - d), 'ponta': g})
    c.pe('L', (0, (.14, .02), {'alto': z(0) - .34, 'ponta': 60}), (1, (.15, .20), {'alto': z(1) - .46, 'ponta': 76}), L(2.2, .40, .86, 90), L(4, .46, .60), L(9, .50, .56), L(15, .46, .62), L(21, .49, .57), L(27, .47, .60))
    return c.depois(lambda a: a.corpo_todo(np.c_[p[:, :2], np.zeros(c.n)]))


# ------------------------------------------------------------------ esticar de propósito (squash & stretch)
# Fator de distorção por membro e por clipe (1 = repouso). A régua é o Zed da Riot (`./f deforma --quadros`), que faz sempre igual: sobe em UM quadro, no da batida, volta em 1 a 3, e o tronco comprime
# a .96 quatro quadros depois. Subindo em rampa (como o nosso até aqui) o esticão vira inchaço. Só o braço estica no ataque; o antebraço fica (a garra já cresce na batida).
# Perna que estica no chão: a pose tem de pedir (quadril longe do pé), senão o pé fura o chão. Confira com `./f pernas` (fura).
def _pico(q, k, sobe=2., desce=2.5):
    return [(q - sobe, 1.), (q, k), (q + desce * .45, 1 + .42 * (k - 1)), (q + desce, 1.)]


_estala = lambda q, *k: [(q - 1, 1.), *((q + i, v) for i, v in enumerate(k)), (q + len(k), 1.)]                      # sobe num quadro, desce pelos valores dados
_TRONCO = [(7, 1.), (8, 1.50), (9, 1.24), (10, 1.), (12, .95), (14, 1.)]
_QUEDA = dict(perna_r=[(0, 1.05), (1.5, 1.18), (3, 1.34), (4.2, 1.26), (5.4, 1.), (6, 1.)], perna_l=[(2, 1.), (3, 1.12), (4.2, 1.26), (5.4, 1.), (6, 1.)], tronco=[(4, 1.), (5, 1.15), (6, 1.31), (7, 1.12), (8, 1.), (9.5, .95), (12, 1.)], membro_l=_estala(6, 1.16, 1.06), membro_r=_estala(6, 1.16, 1.06))
ESTICA = {
    'attack1': dict(braco_r=_estala(8, 1.55, 1.24), tronco=_TRONCO),
    'attack2': dict(braco_l=_estala(8, 1.55, 1.34, 1.15, 1.03), tronco=_TRONCO),
    'attack3': dict(membro_r=_estala(7, 1.20, 1.10), tronco=[(4, 1.), (5, 1.04), (6, 1.14), (7, 1.22), (8, 1.14), (9, 1.23), (10, 1.17), (11, 1.10), (13, 1.03), (15, 1.)]),
    'attack4': dict(membro_r=_estala(8, 1.18, 1.08), perna_l=[(4, 1.), (7, 1.04), (8, 1.09), (9, 1.)], tronco=[(3, 1.), (4, 1.04), (5, 1.14), (6, 1.20), (7, 1.12), (8, 1.20), (9, 1.13), (10, 1.07), (11, 1.)]),
    **{f'attackpass{i}': dict(antebraco_l=[(3, 1.), (4, 1.05), (5, 1.12), (6, 1.28), (7, 1.)], antebraco_r=[(3, 1.), (4, 1.07), (5, 1.18), (6, 1.36), (7, 1.)], perna_r=[(3, 1.), (4, 1.03), (5, 1.08), (6, 1.06), (7, 1.)],
                              tronco=[(0, 1.), (3, 1.06), (5, 1.14), (6, 1.39), (7, 1.16), (8, 1.09), (10, 1.), (12, .96), (14, 1.)]) for i in ('', '2', '3')},
    **{f'spell1_{d}': dict(membro_r=_estala(8, 1.24, 1.12), membro_l=_estala(9, 1.20, 1.10), tronco=[(4, 1.), (5, 1.03), (6, 1.09), (7, 1.13), (8, 1.)], perna_r=[(9, 1.), (10, 1.04), (11, 1.15), (12, 1.)]) for d in (-180, -90, 0, 90, 180)},
    **{c: dict(membro_l=_estala(3, 1.24, 1.14, 1.05), membro_r=_estala(3, 1.24, 1.16, 1.06), tronco=[(12, 1.), (17, 1.04), (24, 1.03)]) for c in ('spell2_cast', 'spell2_cast_move')},
    'spell3': dict(perna_r=[(4.4, 1.), (6.4, 1.10), (8, 1.16), (11, 1.04), (15, 1.05)], tronco=[(3, 1.), (5.4, 1.15), (8, 1.)]),
    'spell3_toidle': _QUEDA, 'spell3_torun': _QUEDA, 'spell3_torunfast': _QUEDA,
    'spell4_dash': dict(perna_r=[(1, 1.), (2, 1.05), (3, 1.33), (4, 1.37), (5, 1.32), (6, 1.22), (7, 1.12), (8, 1.03), (9, 1.)], tronco=[(0, 1.), (1, 1.06), (2, 1.19), (3, 1.26), (4, 1.25), (5, 1.21), (7, 1.10), (9, 1.)], membro_r=[(2, 1.), (3, 1.16), (4, 1.14), (6, 1.04), (8, 1.)]),
    'taunt': dict(membro_l=[(4, 1.), (12, 1.14), (16.5, 1.16), (18, 1.38), (19.3, 1.10), (21.5, 1.)], membro_r=[(4, 1.), (12, 1.14), (16.5, 1.16), (18, 1.38), (19.3, 1.10), (21.5, 1.)], tronco=_pico(17.4, 1.20, 4.)),
    'joke': dict(membro_r=_pico(248, 1.24, 3., 3.), tronco=_pico(248.5, 1.10, 3., 3.)),
    'laugh': dict(membro_r=_pico(78, 1.16, 2.5, 3.), tronco=_pico(17, 1.10, 4., 6.)),
    'dance': dict(tronco=[(84, 1.), (91, 1.14), (97, 1.), (108, 1.), (111.5, 1.08), (115, 1.)], perna_l=[(89, 1.), (93.5, 1.14), (96.3, 1.)], membro_r=_pico(112, 1.24, 3., 4.)),
}
