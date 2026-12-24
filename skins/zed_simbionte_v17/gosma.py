"""O vocabulário dos efeitos do simbionte: malhas, texturas e a coreografia de cada habilidade.

Cada habilidade conta uma ação da criatura, em três tempos: brota (rápido), age, e recolhe para a poça. Nada aqui veste camada da Riot.
  ataque  garras triplas que rasgam o ar; no alvo a gosma MORDE (cinco dedos fecham) e pinga
  Q       a gosma escorre para a palma, gira e endurece (Q_Forma); solto, o shuriken vivo sai pequeno e cresce, com um fio que o liga à mão até romper
  W       a sombra se descola do peito e das costas (W_Forma), corre como poça, sobe em fios e abre no clone; na troca, um desaba e o outro brota
  E       cinco tentáculos varrem em foice; a borda marca o alcance
  R       aranha no alvo, casulo que se fecha enquanto a marca conta, lanças que saem do chão
"""
import numpy as np
from comum import P, aranha
from forja import formas as fo, formatos as fm, vfx
from forja.pintura import degrau, desfocar, hexa, rampa, ruido
from forja.vfx import compor, curva, em_volta, emissor, juntar, tubo

DISCO = 'assets/characters/zed/skins/skin13/particles/simbionte_'
JOGO = 'ASSETS/Characters/Zed/Skins/Skin13/Particles/Simbionte_'
GELO, INDIGO, CARMIM = (.55, .82, 1.), (.30, .36, .95), (1., .12, .18)
SINT = 'Zed_Skin13_'
g = lambda n: f'{JOGO}{n}.tex'
s3 = lambda n: f'{JOGO}{n}.scb'


# ------------------------------------------------------------------ malhas (unidades do jogo; +Z = para fora ou para a frente)

def _perna(raiz, alto, fora, cai, r, sem=None, torce=0.):
    """Tentáculo que sai do chão em `raiz`, sobe até `alto`, dobra em `fora` e a ponta cai `cai`."""
    k = np.array([[0, -12, raiz], [torce * .3, alto * .45, raiz + (fora - raiz) * .10], [torce * .7, alto * .92, raiz + (fora - raiz) * .42],
                  [torce, alto, raiz + (fora - raiz) * .72], [torce * 1.2, alto - cai * .5, fora], [torce * 1.1, alto - cai, fora + (raiz - fora) * .10]])
    return tubo(k, [(0, r * 1.5), (.14, r), (.45, r * .80), (.62, r * .86), (.85, r * .42), (1, .4)], 15, 9)


def _malhas():
    r = {}
    r['coroa'] = em_volta(lambda i, q: _perna(26, q.uniform(150, 215), q.uniform(95, 135), q.uniform(35, 80), q.uniform(20, 27), torce=q.uniform(-40, 40)), 5, 2)
    r['brotos'] = em_volta(lambda i, q: _perna(q.uniform(35, 75), q.uniform(38, 75), q.uniform(70, 105), q.uniform(8, 25), q.uniform(11, 15), torce=q.uniform(-25, 25)), 5, 5)

    # morde: cinco dedos de gosma dão a volta no alvo e as pontas se encontram
    def dedo(i, q):
        a = np.radians(np.linspace(-80, 88, 7))
        R = 74 * np.array([.75, 1, 1.08, 1.08, 1., .92, .55])
        return tubo(np.c_[14 * np.sin(np.linspace(0, 5, 7) + i), R * np.sin(a), R * np.cos(a)], [(0, 12), (.25, 22), (.55, 18), (.75, 17), (.9, 8), (1, .3)], 15, 9)
    r['morde'] = em_volta(dedo, 4, 3, .18)

    # varre: foices rentes ao chão, a ponta chega a 290 (o alcance do E)
    def foice(i, q):
        a = np.linspace(0, 1.9, 8)
        R = np.linspace(48, 288, 8) ** 1.
        return tubo(np.c_[R * np.sin(a), 26 + 34 * np.sin(np.linspace(0, 3, 8)) + q.uniform(-6, 12), R * np.cos(a)], [(0, 30), (.2, 46), (.55, 50), (.78, 38), (.92, 16), (1, .4)], 20, 9, .55)
    r['varre'] = em_volta(foice, 4, 4, .06)
    # borda: cordão irregular na linha do alcance
    a = np.linspace(0, 2 * np.pi, 41)
    n = 1 - .007 * (1 + np.sin(5 * a + 1)) - .005 * (1 + np.sin(11 * a))
    r['borda'] = tubo(np.c_[288 * n * np.sin(a), 16 + 7 * np.sin(4 * a), 288 * n * np.cos(a)], [(0, 21), (.12, 12), (.24, 25), (.37, 13), (.5, 22), (.62, 12), (.76, 26), (.88, 14), (1, 21)], 72, 7, .6)
    V, F, U = r['borda']
    r['borda'] = V, F, U * [1, .5] + [0, .04]              # longe da ponta clara da pele: a volta fecha sem emenda

    # shuriken vivo: quatro garras achatadas que giram deitadas, miolo grosso
    def lamina(i, q):
        a = np.linspace(0, 1.25, 7)
        R = np.array([6, 24, 42, 58, 70, 79, 84.])
        return tubo(np.c_[R * np.sin(a), 5 * np.sin(a * 2), R * np.cos(a)], [(0, 20), (.25, 22), (.5, 21), (.75, 13), (1, .3)], 13, 7, .5)
    r['shuriken'] = em_volta(lamina, 4, 1, 0)

    # elo: o fio que ainda prende o shuriken à mão; 100 de comprido para trás, estica pela escala
    r['elo'] = juntar(*(tubo([[0, 0, 4], [x, y, -22], [-x * .8, -y, -48], [x * .6, y * .5, -76], [0, 0, -100]], [(0, r0), (.2, r0 * .55), (.7, r0 * .3), (.9, r0 * .6), (1, .4)], 18, 5)
                        for x, y, r0 in ((5, 3, 9), (-7, 5, 5.5), (3, -6, 4.5))))
    # enrola: cordões de gosma que correm em espiral de fora para a palma
    def enrola(i, q):
        a = np.linspace(0, 2.1, 8)
        R = np.linspace(84, 5, 8)
        return tubo(np.c_[R * np.sin(a), q.uniform(-34, 34) * np.linspace(1, 0, 8), R * np.cos(a)], [(0, .4), (.2, 7), (.55, 12), (.85, 16), (1, 8)], 16, 7)
    r['enrola'] = em_volta(enrola, 4, 12, .25)

    # descola: a pele que estica do peito e das costas, por cima dos ombros, até a massa que vai embora (+Z)
    def fita(x0, y0, z0, x1, y1, r0):
        return tubo([[x0, y0, z0], [x0 * 1.35, y0 + 10, z0 * .3 + 22], [(x0 + x1) * .55, (y0 + y1) * .5 + 6, 62], [x1, y1, 100], [x1 * .3, y1 * .8, 128]], [(0, r0 * 2.1), (.2, r0 * 1.1), (.55, r0 * .62), (.8, r0 * 1.3), (1, .5)], 16, 8, .75)
    r['descola'] = juntar(*(fita(*x) for x in ((0, 108, 4, 0, 48, 15), (-22, 122, 0, -16, 62, 11), (22, 118, 0, 18, 58, 11), (-46, 140, -34, -30, 72, 10), (44, 138, -34, 34, 66, 10), (-14, 84, 2, -26, 26, 9), (16, 80, 2, 28, 24, 9))))

    # casulo: cordões que sobem enrolados no alvo; a erosão sobe por eles e conta o tempo da marca
    def laco(i, q):
        a = np.linspace(0, 2 * np.pi * 1.35, 12) * (1 if i % 2 else -1)
        h = np.linspace(-26, 178, 12)
        R = np.interp(h, [-26, 10, 110, 178], [78, 64, 56, 18])
        return tubo(np.c_[R * np.sin(a), h, R * np.cos(a)], [(0, .4), (.14, 14), (.5, 12), (.8, 13), (.95, 6), (1, .4)], 34, 8)
    r['casulo'] = em_volta(laco, 3, 6, .15)

    # empala: lanças que nascem longe e atravessam o alvo para cima
    def lanca(i, q):
        z, h = q.uniform(95, 135), q.uniform(230, 320)
        return tubo([[0, -15, z], [0, h * .22, z * .72], [0, h * .55, z * .18], [0, h * .82, -z * .22], [0, h, -z * .46]], [(0, 28), (.2, 24), (.5, 18), (.68, 21), (.9, 8), (1, .3)], 15, 9)
    r['empala'] = em_volta(lanca, 5, 8, .25)

    # chicote: um só tentáculo que passa rente pelo alvo
    r['chicote'] = tubo([[-190, 20, -60], [-120, 85, 10], [-20, 118, 48], [70, 105, 40], [150, 70, -5], [205, 60, -70]], [(0, .5), (.2, 15), (.5, 21), (.75, 14), (1, .3)], 20, 9, .8)

    # girino: a sombra em voo; cabeça baixa e cinco caudas
    def cauda(x, y, c, f):
        t = np.linspace(0, 1, 8)
        return tubo(np.c_[x * (1 + .5 * t) + 13 * np.sin(5 * t + f) * t, y + 9 * np.sin(4 * t + 2 * f) * t, 42 - c * t], [(0, 13), (.12, 17), (.4, 11), (.75, 5), (1, .3)], 16, 6)
    r['girino'] = juntar(*(cauda(x, y, c, f) for x, y, c, f in ((0, 62, 190, 0), (-24, 50, 150, 1), (24, 52, 160, 2.2), (-40, 38, 115, 3.3), (40, 40, 120, 4.4))),
                         *(tubo([[x * .4, 60, 20], [x, 66, 58], [x * .75, 58, 92], [x * .1, 52, 108]], [(0, 12), (.4, 11), (.8, 4), (1, .3)], 9, 6) for x in (-34, 34)))
    return r


GOLPES = ('ba_swipe_01', 'ba_swipe_02', 'ba_swipe_03', 'ba_swipe_04', 'r_swipe')


def malhas():
    m = _malhas()
    for n in GOLPES:
        arco = fm.ler_scb(P.orig(DISCO[:-10] + f'zed_skin13_{n}.scb'))
        if n[-1] in '34':                                             # corte de cima para baixo: visto da câmera as três garras empilhavam numa lâmina só
            V, F, U = vfx.garras(*arco, 1, 20)
            x = np.cross(np.linalg.svd(V - V.mean(0), full_matrices=False)[2][0], (0, 1, 0))      # para o lado, rente ao chão
            m['garra_' + n] = vfx.juntar(*((V + x * d + [0, -14 * abs(d) / 46, -30 * abs(d) / 46], F, U) for d in (-46, 0, 46)))
        else:
            m['garra_' + n] = vfx.garras(*arco, 3, 27 if n[:2] == 'ba' else 30, abre=1.15)
    for n, (V, F, U) in m.items():
        fm.gravar_scb(P.saida(DISCO + n + '.scb'), V, F, U)
    print(len(m), 'malhas de gosma:', ', '.join(f'{n} {len(v[0])}' for n, v in m.items()))


# ------------------------------------------------------------------ texturas

def _pele(h, w, sem=3):
    """Massa molhada: u = volta, v = raiz -> ponta. Preto-azulado, UM reflexo largo e mole de cada lado, ponta que acende.

    Até a 1.5.0 eram quatro reflexos de 2 a 3 % da volta mais fibras acesas: em 100 pixels de tela virava rabisco. Medido (`forja/regua_vfx.py`, 118 efeitos de 12 campeões):
    risco .25 contra .06 da Riot, e nenhum dos nossos dez cabia na faixa dela."""
    U, V = (np.mgrid[0:h, 0:w][::-1] + .5) / np.array([w, h])[:, None, None]
    a = 2 * np.pi * U
    p = np.stack([np.cos(a) * .8, np.sin(a) * .8, V * 2.2], -1)
    torto = .16 * (ruido(p, 1.1, 2, sem) - .5)
    volta = lambda c, l: np.exp(-((np.abs((U - c + torto + .5) % 1 - .5)) / l) ** 2)
    grosso = .75 + .5 * ruido(p, 1.6, 2, sem + 7)                      # o reflexo engorda e afina, como em coisa mole
    x = .12 + .07 * V + .05 * ruido(p, 2., 2, sem + 1)
    x = np.maximum(x, .10 + .62 * volta(.25, .085) * grosso)           # de cima
    x = np.maximum(x, .10 + .36 * volta(.72, .11) * grosso)            # contraluz índigo
    return np.clip(np.maximum(x, .80 * degrau(V, .88, 1.)), 0, 1)


# régua da Riot para efeitos: nada em 0 % nem em 100 % (é do cenário e da interface)
PRETA = ['#090c18', '#0f1429', '#1b2657', '#5d92e8', '#c6e4fb', '#edf6fc']
VIVA = ['#0e0710', '#1c0915', '#4e0d20', '#dc2a3d', '#f9b6b0', '#fcefec']
_c = lambda x, cores: rampa(np.clip(x, 0, 1), np.linspace(0, 1, len(cores)), cores)


def _cupula(campo, alto=.10, passo=3.):
    """Luz de um corpo grosso e molhado: a superfície vira cúpula e a luz é UMA, larga, de cima. 0..1"""
    e = np.clip(campo / alto, 0, 1)
    z = desfocar(np.sqrt(np.clip(1 - (1 - e) ** 2, 0, 1)), passo)
    gy, gx = np.gradient(z)
    k = campo.shape[0] * alto * .55
    nx, ny = -gx * k, -gy * k
    n = np.sqrt(nx ** 2 + ny ** 2 + 1)
    luz = np.clip((nx * -.35 + ny * -.62 + .70) / n, 0, 1)             # do alto e um pouco da esquerda
    contra = np.clip((nx * .45 + ny * .75) / n, 0, 1)
    return np.clip(.08 + .16 * luz + .74 * degrau(luz, .86, 1.0) ** 1.5 * degrau(e, .10, .6) + .30 * contra ** 2 + .20 * np.exp(-(e / .22) ** 2), 0, 1)


def _molhada(campo, corte=0., cores=None, borda=.035, preto=1., alto=.10):
    """Forma solta (respingo, poça): alfa duro pela superfície do campo e volume de coisa grossa."""
    a = degrau(campo, corte - borda * .3, corte + borda * .3)
    v = _cupula(campo - corte, alto) ** preto                          # preto > 1: só o reflexo acende
    return np.dstack([_c(v, cores or PRETA), a, _c(v, VIVA)])               # três últimos canais: a mesma forma em carmim


def _membrana(h, w, k, bracos=(6, 8), longe=(.27, .45), miolo=.15):
    """O respingo do simbionte: braços grossos que afinam, ligados por MEMBRANA côncava (a pele que estica entre os dedos). É a forma que se reconhece dele."""
    q = np.random.default_rng(300 + k)
    X, Y = fo.grade(h, w)
    x, y = X - w / h / 2, Y - .5
    d = np.hypot(x, y)
    fi = q.uniform(0, 6)
    t = np.arctan2(y, x) + .20 * np.sin(6 * d + fi)
    n = int(q.integers(*bracos))
    A = np.sort(2 * np.pi * (np.arange(n) + q.uniform(-.24, .24, n)) / n)
    L = q.uniform(*longe, n)
    L[q.integers(n)] = longe[1]
    u = np.mod(t - A[0], 2 * np.pi)
    B = np.r_[A - A[0], 2 * np.pi]
    i = np.clip(np.searchsorted(B, u, 'right') - 1, 0, n - 1)
    f = (u - B[i]) / (B[i + 1] - B[i])
    R = np.maximum(miolo, L[i] * (1 - f) ** 2.1 + L[(i + 1) % n] * f ** 2.1)
    campo = np.where(d < R, np.minimum((R - d) * (.50 + .5 * miolo / np.maximum(R, miolo)), .13), (R - d) * .6)
    for a, l in zip(A, L):                                             # a ponta junta uma gota
        b = a - .20 * np.sin(6 * l + fi)
        g_ = q.uniform(.022, .038)
        campo = np.maximum(campo, g_ - np.hypot(x - l * .93 * np.cos(b), y - l * .93 * np.sin(b)))
    return campo


def _maxila(h, w, baixo=False, sem=5):
    """Meia boca do Venom, dentes para o centro: gosma por fora, gengiva, presas longas e tortas. -> rgba"""
    q = np.random.default_rng(sem)
    X, Y = np.meshgrid(np.linspace(-1, 1, w), np.linspace(0, 1, h))
    arco = .36 - .20 * X ** 2 if not baixo else .32 - .17 * X ** 2     # a gengiva desce nos cantos
    arco = arco[...]
    fora = .30 * np.sqrt(np.clip(1 - np.abs(X) ** 2.6, 0, 1))
    corpo_ = np.minimum(np.minimum(arco - (.33 - fora) * .9, arco + .06 - Y), Y - (.34 - fora - .20 * X ** 2 * 0))
    pinga = .02 * np.sin(9 * X + 1) + .015 * np.sin(17 * X)
    goma = np.minimum(corpo_ + .0, .2)
    c = _c(_cupula(np.clip(goma, -1, .12), .10), PRETA)
    a = degrau(goma + pinga * .5, 0, .012)
    gengiva = degrau(Y, arco - .07, arco - .02) * a
    c = c * (1 - gengiva[..., None]) + hexa('#5a1024') * (.8 + .5 * degrau(Y, arco - .05, arco)[..., None]) * gengiva[..., None]
    n = 9 if not baixo else 8
    for i in range(n):
        x0 = (i - (n - 1) / 2) / (n / 2) * .86
        l = (.50 if not baixo else .40) * (.62 + .38 * np.cos(x0 * 1.1)) * q.uniform(.72, 1.08) * (1.25 if i in (2, n - 3) else 1)
        b0 = np.interp(x0, X[0], arco[0]) - .02
        t = np.clip((Y - b0) / l, 0, 1)
        meio = x0 * (1 - .16 * t ** 1.5)
        larg = .082 * (1 - t) ** .75
        dente = degrau(larg - np.abs(X - meio), 0, .016) * (Y >= b0) * (Y <= b0 + l)
        lado = np.clip((X - meio) / np.maximum(larg, 1e-3), -1, 1)
        cor = np.array([.93, .95, .97]) * (.98 - .30 * np.clip(lado, 0, 1) ** 1.5 - .34 * (1 - degrau(t, 0, .35)))[..., None]
        c = c * (1 - dente[..., None]) + cor * dente[..., None]
        a = np.maximum(a, dente)
    r = np.dstack([c, a])
    return r[::-1] if baixo else r


def texturas():
    molde = P.orig(DISCO[:-10] + 'zed_skin13_r_spike.tex')              # formato com alfa
    r = np.random.default_rng(11)

    def grava(nome, img):
        n = 2
        if img.shape[-1] == 7:
            grava(nome + '_viva', np.dstack([img[..., 4:], img[..., 3:4]]))
            img = img[..., :4]
        h, w = img.shape[0] // n, img.shape[1] // n
        a = img[..., 3:]
        c = (img[..., :3] * a).reshape(h, n, w, n, 3).mean((1, 3)) / np.maximum(a.reshape(h, n, w, n, 1).mean((1, 3)), 1e-3)
        a = a.reshape(h, n, w, n, 1).mean((1, 3))
        cheio = np.where(a > .01, c, (c * a).sum((0, 1)) / max(a.sum(), 1e-6))      # cor da borda sangra no vazio: sem contorno sujo
        fm.gravar_tex(P.saida(DISCO + nome + '.tex'), np.concatenate([cheio, a], -1) * 255, molde)
    um = lambda h, w: np.ones((h, w, 1))
    x = _pele(1024, 256)
    grava('pele', np.concatenate([_c(x, PRETA), um(1024, 256)], -1))
    grava('pele_viva', np.concatenate([_c(x, VIVA), um(1024, 256)], -1))
    luz = np.clip((x - .42) / .58, 0, 1) ** 1.2                         # só os reflexos: camada que soma, tingida no BIN
    grava('fio', np.dstack([np.ones((1024, 256, 3)) * luz[..., None], 0 * luz + 1]))

    # erosão que sobe pelo tentáculo, com dedos de gosma na frente (raiz clara some por último)
    U, V = (np.mgrid[0:512, 0:128][::-1] + .5) / np.array([128, 512])[:, None, None]
    q = np.stack([np.cos(2 * np.pi * U), np.sin(2 * np.pi * U), 6 * V], -1)
    grava('sobe', np.concatenate([np.repeat(np.clip(.97 - .86 * V + .22 * (ruido(q, 1.4, 3, 4) - .5), .02, 1)[..., None], 3, -1), um(512, 128)], -1))

    # poça: massa com braços que se espalham. Uma imagem só: o mapa de erosão é radial e não se sabe se o jogo o divide junto com a folha
    def poca(h, w, k):
        X, Y = fo.grade(h, w)
        c = np.array([w / h / 2, .5])
        t, d = np.arctan2(Y - .5, X - c[0]), np.hypot(X - c[0], Y - .5)
        n = ruido(np.stack([np.cos(t), np.sin(t), 0 * t + k], -1), 2.1, 3, 40 + k) - .5
        f = .27 + .30 * n - d
        bracos = fo.coroa(h, w, .20, 10, 60 + k, .055, .23)
        return np.maximum(f, bracos * 1.0)
    grava('poca', _molhada(poca(1024, 1024, 0), preto=1.9, alto=.16))
    X, Y = fo.grade(512, 512)
    d = np.hypot(X - .5, Y - .5)
    z = np.clip(1.02 - 1.75 * d + .30 * (ruido(np.stack([X, Y, 0 * X], -1), 7, 3, 9) - .5), .02, 1)
    grava('espalha', np.concatenate([np.repeat(z[..., None], 3, -1), um(512, 512)], -1))
    f1, f2 = fo.celulas(512, 512, 40, 7)
    z = f2 - f1
    grava('furos', np.concatenate([np.repeat(np.clip(1 - z / np.quantile(z, .98), .02, 1)[..., None], 3, -1), um(512, 512)], -1))        # gosma que arrebenta: abre furos e sobram os fios

    # respingo no ar: braços ligados por membrana, oito desenhos. Ao sumir, `furos` abre buracos nela e sobram os fios
    grava('respingo', fo.quadros(1024, 2048, 2, 4, lambda h, w, k: _molhada(_membrana(h, w, k), alto=.09)))
    grava('maxila', _maxila(512, 1024))
    grava('queixo', _maxila(512, 1024, True))

    # gota em voo: cabeça e cauda; quatro
    def gota(h, w, k):
        L, t = w / h, np.linspace(0, 1, 16)
        q = np.random.default_rng(k)
        return _molhada(fo.fios(h, w, [(np.c_[L * .5 + .03 * np.sin(4 * t + k), .26 + .5 * t], (.13 + .03 * q.random()) * (1 - t) ** 1.3 + .008), (np.array([[L * .5, .87 - .05 * q.random()]]), np.array([.03]))]))
    grava('gota', fo.quadros(256, 1024, 1, 4, gota))

    # teia do chão: cordas que cedem entre raios, com furos; termina em r = .97
    n = 1024
    X, Y = np.meshgrid(*[(np.arange(n) + .5) / n] * 2)
    C, raios = [], 13
    ang = 2 * np.pi * (np.arange(raios) + r.uniform(-.28, .28, raios)) / raios
    for a in ang:
        t = np.linspace(.04, .485, 40)
        b = a + .22 * np.sin(7 * t + a)
        C.append((.5 + t[:, None] * np.c_[np.cos(b), np.sin(b)], .0125 * (1.5 - 2.2 * t) + .004 + .004 * (np.sin(60 * t + 5 * a) > .75)))
    for i, a in enumerate(ang):
        b = ang[(i + 1) % raios] + (2 * np.pi if i == raios - 1 else 0)
        for R in np.array([.12, .20, .29, .38, .46]) * r.uniform(.92, 1.05, 5):
            if r.random() < .85:
                u = np.linspace(0, 1, 26)
                R2 = min(R, .47) * (1 - .24 * np.sin(np.pi * u))
                w = a + (b - a) * u + .22 * np.sin(7 * R2 + a)
                C.append((.5 + R2[:, None] * np.c_[np.cos(w), np.sin(w)], .0032 + .006 * np.abs(2 * u - 1) ** 2.5))
    grava('teia', _molhada(fo.fios(n, n, C, liga=.006), borda=.008))

    # cordão que estica, para os rastros: corre em x
    h, w = 256, 1024
    grava('cordao', _molhada(fo.trama(h, w, 31, 3, .14, .085, 9, .5, .62)))
    f = fo.trama(h, w, 33, 2, .20, .030, 5, .5, .5)
    a = np.clip(np.exp(-np.maximum(-f, 0) / .02), 0, 1)
    grava('fiozinho', np.dstack([np.ones((h, w, 3)), a]))

    # luz: clarão de borda líquida
    X, Y = np.meshgrid(*[(np.arange(512) + .5) / 256 - 1] * 2)
    t, d = np.arctan2(Y, X), np.hypot(X, Y)
    b = np.clip(1 - d * (1 + .5 * (ruido(np.stack([np.cos(t), np.sin(t), 0 * t], -1), 2.4, 3, 5) - .5)), 0, 1)
    grava('luz', np.dstack([np.repeat((b ** 2.2)[..., None], 3, -1), 0 * b + 1]))

    # aro: a linha do alcance acesa no chão; por dentro a luz escorre em línguas, por fora corta seco
    onda = ruido(np.stack([np.cos(t) * 3, np.sin(t) * 3, 0 * t], -1), 2.2, 3, 8)
    dentro = np.clip((.955 - d) / (.05 + .20 * onda), 0, 1)
    b = np.where(d < .955, (1 - dentro) ** 2.2, 1 - degrau(d, .955, .985))
    grava('aro', np.dstack([np.repeat(b[..., None], 3, -1), 0 * b + 1]))

    # a marca: aranha branca que escorre
    X, Y = np.meshgrid(*[(np.arange(512) + .5) / 256 - 1] * 2)
    e = aranha(np.abs(X) * .345 / .80, 1.50 - (Y + .06) * .245 / .80)
    for x, y, l in ((-.60, -.20, .34), (.44, -.20, .52), (.68, -.24, .24)):      # escorre: fio que afina e termina em gota
        k = np.clip((Y - y) / l, 0, 1)
        fio = np.hypot(X - x, Y - (y + k * l)) - (.020 - .013 * k)
        e = np.maximum(e, 1 - degrau(np.minimum(fio, np.hypot(X - x, (Y - y - l) * .7) - .021), -.004, .006))
    halo = np.clip(desfocar(e, 12) * 1.6, 0, 1)
    c = hexa('#7d0716') * (1 - e[..., None]) + np.array([1, .95, .94]) * e[..., None]
    grava('marca', np.dstack([c, np.clip(e + .75 * halo, 0, 1)]))


# ------------------------------------------------------------------ coreografia

def nasce(t0, fica, some=1., vmax=1.25):
    """Curva da erosão: brota até t0, fica inteiro até `fica`, recolhe da ponta para a raiz até `some`."""
    return [(0, 1.05), (t0 * .55, .35), (t0, 0), (fica, 0), (some, vmax)]


SOBE = lambda c, l=.10: (g('sobe'), c, l)
ESPALHA = lambda c, l=.14: (g('espalha'), c, l)
FIM = [(0, (1, 1, 1, 1)), (.8, (1, 1, 1, 1)), (1, (1, 1, 1, 0))]


def corpo(nome, malha, vida, c, viva=False, ordem=2, brilho=1., **k):
    """O tentáculo e a luz dele: a mesma malha duas vezes, matéria que tapa + fios que somam."""
    q = CARMIM if viva else GELO
    b = [(0, (*(np.array(q) * 1.6 * brilho), 1)), (.25, (*(np.array(q) * .55 * brilho), 1)), (.6, (*(np.array(q) * .18 * brilho), 1)), (1, (0, 0, 0, 1))]
    return [emissor(nome, g('pele_viva' if viva else 'pele'), s3(malha), vida=vida, some=SOBE(c), ordem=ordem, **k),
            emissor(nome + '_Luz', g('fio'), s3(malha), vida=vida, some=SOBE(c), ordem=ordem + 1, soma=True, cor=b, **k)]


def poca(tam, vida, ordem=-40, viva=False, abre=.16, fica=.62, **k):
    return emissor('Poca', g('poca_viva' if viva else 'poca'), plano='chao', vida=vida, tam=tam, some=ESPALHA([(0, 1.0), (abre * .5, .45), (abre, .12), (fica, .12), (1, 1.15)]), ordem=ordem, chao=True,
                   tinta=(.66, .66, .70, .84), cresce=[(0, .5), (abre, 1), (1, 1.06)], pos=k.pop('pos', (0, 4, 0)), **k)


def respingo(tam, vida, ordem=1, viva=False, quantos=1, **k):
    return emissor('Respingo', g('respingo_viva' if viva else 'respingo'), folha=(4, 2), quantos=quantos, vida=vida, tam=tam, ordem=ordem, giro=(1, 0, 0), sorte={'giro': [(0, 360), None, None]},
                   cresce=[(0, .25), (.12, .85), (.35, 1.05), (1, 1.18)], some=(g('furos'), [(0, 0), (.22, 0), (.85, 1.15)], .22), **k)


def gotas(quantos, vel, vida=.7, tam=16, ordem=7, viva=False, raio=18, sobe=260, peso=950, **k):
    """Pingos que saem para todo lado, sobem e caem com peso."""
    return emissor('Gotas', g('gota_viva' if viva else 'gota'), folha=(4, 1), quantos=quantos, vida=vida, tam=(tam * .55, tam, 1), raio=raio, vel=(vel, sobe, vel), peso=peso, freio=(1.2,), risco=.0022, ordem=ordem,
                   cor=FIM,
                   sorte={'vel': [(-1, 1), (.35, 1.2), (-1, 1)], 'tam': [(.5, 1.3), (.7, 1.3), None], 'vida': [(.6, 1.15)]}, cresce=[(0, .6), (.15, 1), (1, .55)], **k)


def clarao(tam, vida=.16, viva=False, forca=1.5, ordem=20, **k):
    q = np.array(CARMIM if viva else GELO) * forca
    return emissor('Clarao', g('luz'), vida=vida, tam=tam, soma=True, ordem=ordem, cor=[(0, (*q, 1)), (.35, (*(q * .6), 1)), (1, (0, 0, 0, 1))], cresce=[(0, .55), (.3, 1), (1, 1.15)], **k)


def lacre(tam, vida, viva=False, forca=.35, taxa=None, ordem=-20, **k):
    """Luz mansa e contínua atrás da forma escura: é o que a separa do chão."""
    q = np.array(CARMIM if viva else INDIGO) * forca
    return emissor('Aura', g('luz'), vida=vida, taxa=taxa, tam=tam, soma=True, ordem=ordem, cor=[(0, (0, 0, 0, 1)), (.3, (*q, 1)), (.7, (*q, 1)), (1, (0, 0, 0, 1))], **k)


def rastro(nome, tex, larg, ladrilho, vida, dura, pos, cor, soma=False, ordem=-6, espera=0.):
    return emissor(nome, g(tex), trilha=ladrilho, taxa=90, dura=dura, vida=vida, pos=pos, tam=(larg, 0, 0), soma=soma, ordem=ordem, mundo=False, preso=False, cor=cor, espera=espera,
                   cresce=[(0, (.35, 1, 1)), (.12, (1, 1, 1)), (.55, (.62, 1, 1)), (1, (.05, 1, 1))])


def bocarra(tam=1., vida=.62, espera=0., pos=(0, 70, 0), forte=1.):
    """A boca do simbionte fecha no alvo: as duas metades vêm de longe, batem em 0,12 s, seguram e derretem. Só no que é forte (Q duplo, execução, ultimate)."""
    x, y, z = pos
    m = lambda n, tex, lado: emissor(n, g(tex), vida=vida, espera=espera, tam=(92 * tam, 46 * tam, 1), pos=(x, y + lado * 118 * tam, z), vel=(0, -lado * 1180 * tam, 0), freio=(14, 14, 14), ordem=14 if lado > 0 else 13,
                                     some=(g('furos'), [(0, 0), (.52, 0), (1, 1.15)], .22), cresce=[(0, .55), (.12, 1.12), (.24, 1), (1, 1.06)])
    return [m('Maxila', 'maxila', 1), m('Queixo', 'queixo', -1), clarao(120 * tam, .12, True, 1.1 * forte, 12, espera=espera + .09, pos=pos)]


def mordida(tam=1., vida=.62, viva=False, forte=1.):
    return [*corpo('Morde', 'morde', vida, nasce(.16, .30, .78), viva, tam=(tam,) * 3, giro=(18, 1, 0), sorte={'giro': [(-1, 1), (0, 360), None]}, girar=(0, 140, 0),
                   cresce=[(0, 1.5), (.2, 1.08), (.34, .74), (.5, .82), (1, .7)], brilho=forte),
            lacre(125 * tam, vida, viva, .55), respingo(118 * tam, .5, ordem=5, viva=viva), gotas(int(8 * tam + 2), 330, viva=viva), clarao(105 * tam, viva=viva, forca=1.5 * forte)]


def erupcao(tam=1., vida=1., viva=False, malha='coroa', raio=165, alto=1.):
    return [poca(raio * tam * .9, vida * 1.08, viva=viva), *corpo('Ergue', malha, vida, nasce(.16, .40, .85), viva, tam=(tam, tam * alto, tam), giro=(0, 1, 0), sorte={'giro': [None, (0, 360), None]}, girar=(0, 42, 0),
            cresce=[(0, (.55, .35, .55)), (.16, (.92, 1.12, .92)), (.30, (1.06, .97, 1.06)), (.7, (1.1, 1, 1.1)), (1, (.8, .5, .8))]),
            lacre(210 * tam, vida, viva, .45, pos=(0, 70, 0)), respingo(135 * tam, .6, viva=viva, pos=(0, 45, 0)), gotas(int(22 * tam), 420, .9, 18, viva=viva, sobe=520, pos=(0, 15, 0)), clarao(200 * tam, .2, viva, pos=(0, 60, 0))]


def golpe(n, viva=False, tam=(1.2, 1.4, 1.4), espera=0., pos=(0, 0, 0)):
    """Três garras no arco do golpe da Riot: nascem na ponta que entra e se desfazem na mesma ordem."""
    c = [(0, 1.05), (.30, 0), (.46, .05), (1, 1.2)]
    return [*corpo('Garras', 'garra_' + n, .34, c, viva, tam=tam, mundo=False, preso=True, espera=espera, pos=pos, brilho=.22),
            gotas(7, 300, .45, 15, espera=espera + .10, raio=70, sobe=120, pos=(pos[0], pos[1] + 90, pos[2] + 70), viva=viva)]


def anel(vida=1., taxa=None, viva=False, tam=.32):
    return corpo('Anel', 'borda', vida, [(0, 1.05), (.3, 0), (.6, 0), (1, 1.1)], viva, tam=(tam, 1, tam), taxa=taxa, girar=(0, 90, 0), giro=(0, 1, 0), sorte={'giro': [None, (0, 360), None]}, pos=(0, 60, 0))


def portal(chega):
    """Nascer e morrer: a poça abre, os tentáculos trazem (ou levam) o corpo, tudo escorre de volta."""
    return [poca(235, 3.1, abre=.10, fica=.72), *corpo('Ergue', 'coroa', 2.5, nasce(.14, .74), tam=(1.25, 1.05, 1.25), espera=.25, girar=(0, 24 if chega else -24, 0),
                                                      cresce=[(0, (.5, .3, .5)), (.12, (1, 1.1, 1)), (.5, (1.15, 1, 1.15)), (.72, (.85, 1.1, .85)), (1, (.5, .3, .5))]),
            *corpo('Brotos', 'brotos', 2.7, nasce(.12, .78), tam=(1.7, 1.5, 1.7), espera=.15, girar=(0, -18, 0)), lacre(300, 3., forca=.5, pos=(0, 40, 0)),
            emissor('Sobe', g('gota'), folha=(4, 1), taxa=26, dura=2.4, espera=.3, vida=.9, tam=(7, 15, 1), raio=170, vel=(0, 300 if chega else 190, 0), freio=(1.5,), risco=.002, ordem=8, cor=FIM,
                    sorte={'vel': [None, (.4, 1.2), None], 'tam': [(.6, 1.3), (.7, 1.3), None]}), respingo(170, .6, espera=.25, pos=(0, 40, 0)), clarao(260, .25, espera=.25, pos=(0, 50, 0)),
            respingo(190, .6, espera=2.65, pos=(0, 50, 0)), gotas(24, 420, .8, 18, sobe=480, espera=2.65)]


def sistemas():
    """{sistema: emissores novos}. O que não está aqui (emotes de brincadeira, troca de traje) segue com a matéria nova em `04_efeitos.py`."""
    s = {}
    # ataques
    s['BA_cas_1'], s['BA_cas_2'] = golpe('ba_swipe_01'), golpe('ba_swipe_02')
    s['BA_Cas_3'], s['BA_Cas_4'] = golpe('ba_swipe_03', tam=(1.2,) * 3, pos=(25, 0, 0)), golpe('ba_swipe_04', tam=(1.2,) * 3)
    s['Z_Recall_Slash_01'], s['Z_Recall_Slash_02'] = golpe('ba_swipe_01', tam=(1.6, 1.6, 1.6)), golpe('ba_swipe_01', tam=(1.6, 1.6, 1.6), espera=.1)
    s['BA_tar'] = mordida(.82, .58)
    s['passive_proc_tar'] = mordida(1.0, .6, viva=True, forte=1.2) + bocarra(1.05, .7) + [poca(105, 1.0, viva=True, pos=(0, -90, 0))]       # a passiva executa quem está fraco: carmim
    s['Q_tar'] = mordida(1.05, .62) + [respingo(165, .55, ordem=0)]
    s['Q_Tar_Double'] = mordida(1.05, .55, forte=1.3) + bocarra(.95, .62) + [respingo(180, .55, ordem=0), clarao(170, .2)]
    s['E_tar'] = mordida(.72, .5)
    # Q: duas metades girando em sentidos opostos dão o movimento de serra
    gira = dict(vida=.6, girar=(0, 1040, 0), mundo=False, pos=(0, 0, 70))
    # o míssil nasce no chão do campeão, por regra do jogo: nos primeiros 0,03 s é um caroço escondido sob o da mão (Q_Forma), que entra na linha dele e some no quadro 9, quando este já está inteiro
    cedo, luz = [(0, .04), (.045, .08), (.078, .90), (.11, 1.03), (.2, 1), (1, 1)], np.array(GELO)
    s['Q_Mis'] = [emissor('Shuriken', g('pele'), s3('shuriken'), ordem=4, tam=(.92,) * 3, cresce=cedo, **gira),
                  emissor('Shuriken_Luz', g('fio'), s3('shuriken'), ordem=5, soma=True, tam=(.94,) * 3, cresce=cedo, cor=[(0, (*(luz * 2), 1)), (.2, (*(luz * .75), 1)), (1, (*(luz * .75), 1))], **gira),
                  emissor('Aura', g('luz'), vida=.6, tam=105, soma=True, ordem=-2, cor=[(0, (0, 0, 0, 1)), (.05, (0, 0, 0, 1)), (.14, (*(np.array(INDIGO) * 1.5), 1)), (1, (*(np.array(INDIGO) * 1.5), 1))], mundo=False, pos=(0, 0, 70)),
                  *corpo('Elo', 'elo', .22, [(0, 0), (.55, 0), (.72, .45), (1, 1.2)], ordem=2, brilho=1.6, mundo=False, pos=(0, 0, 62), cresce=[(0, (.2, .2, .05)), (.22, (1.1, 1.1, .55)), (.6, (.75, .75, 2.1)), (.72, (.9, .9, 1.7)), (1, (1.2, 1.2, .5))]),
                  rastro('Cordao', 'cordao', 62, 420, .34, .55, (0, 0, 40), FIM, espera=.05), respingo(80, .24, ordem=-3, pos=(0, 0, 90), espera=.045, preso=False)]
    s['Q_Mis_Child_Trail'] = [emissor('Pinga', g('gota'), folha=(4, 1), taxa=44, dura=.65, espera=.06, vida=.55, tam=(12, 23, 1), raio=34, vel=(90, 60, 90), peso=700, risco=.002, ordem=2, preso=False, cor=FIM,
                                      sorte={'vel': [(-1, 1), (-.3, 1), (-1, 1)], 'tam': [(.5, 1.3), (.7, 1.3), None]}),
                              emissor('Poca', g('poca'), plano='chao', taxa=20, dura=.65, espera=.06, vida=.8, tam=44, pos=(0, -62, 0), some=ESPALHA([(0, .8), (.15, .1), (.5, .1), (1, 1.1)]), ordem=-30, preso=False, chao=True,
                                      sorte={'tam': [(.5, 1.25), None, None], 'giro': [None, (0, 360), None]})]
    # W: a poça corre, chega e ergue a coroa. Sai do corpo rasa e fina e engorda no caminho
    engorda = [(0, (.04, .04, .04)), (.035, (.14, .16, .16)), (.08, (.55, .55, .70)), (.14, (.98, .98, 1.12)), (.3, (1, 1, 1.05)), (1, (1, 1, 1.1))]
    s['W_Mis'] = [emissor('Girino', g('pele'), s3('girino'), vida=1., mundo=False, ordem=3, cresce=engorda),
                  emissor('Girino_Luz', g('fio'), s3('girino'), vida=1., mundo=False, soma=True, ordem=4, tinta=(*(np.array(GELO) * 1.7), 1), cresce=engorda),
                  rastro('Massa', 'cordao', 44, 520, .24, .6, (0, 26, -30), FIM, ordem=-8, espera=.05), rastro('Cordao_E', 'cordao', 15, 330, .17, .6, (46, 40, 0), FIM, espera=.06), rastro('Cordao_D', 'cordao', 15, 330, .20, .6, (-46, 40, 0), FIM, espera=.06),
                  emissor('Poca', g('poca'), plano='chao', taxa=24, dura=2., espera=.075, vida=.42, tam=60, pos=(0, 5, 0), some=ESPALHA([(0, .8), (.12, .1), (.5, .1), (1, 1.1)]), ordem=-30, preso=False, chao=True, sorte={'tam': [(.6, 1.2), None, None], 'giro': [None, (0, 360), None]}),
                  emissor('Pinga', g('gota'), folha=(4, 1), taxa=60, dura=2., vida=.55, tam=(9, 18, 1), raio=45, pos=(0, 55, 0), vel=(130, 170, 130), peso=850, risco=.002, ordem=5, preso=False, cor=FIM, sorte={'vel': [(-1, 1), (0, 1), (-1, 1)], 'tam': [(.5, 1.3), (.7, 1.3), None]})]
    # os fios sobem em volta do clone enquanto ele sai da poça (06: ergue) e abrem quando ele está de pé
    veu = lambda vida, espera, alto: corpo('Veu', 'casulo', vida, nasce(.26, .42), espera=espera, brilho=.9, giro=(0, 1, 0), sorte={'giro': [None, (0, 360), None]}, girar=(0, 130, 0),
                                           cresce=[(0, (1.1, .10, 1.1)), (.30, (.85, alto, .85)), (.5, (.95, alto, .95)), (1, (1.9, alto * .35, 1.9))])
    s['W_tar'] = erupcao(1., .72) + veu(.40, .0, .9)
    # troca: o mesmo efeito toca nos dois lugares. Quem estava desaba para dentro da poça (0 a 0,2 s) e quem chega brota dela (depois)
    s['CloneSwap'] = [*corpo('Desaba', 'coroa', .34, [(0, 0), (.45, 0), (1, 1.2)], brilho=1.4, giro=(0, 1, 0), sorte={'giro': [None, (0, 360), None]}, girar=(0, -260, 0), cresce=[(0, (.95, 1.25, .95)), (.4, (.55, .95, .55)), (1, (.22, .12, .22))]),
                      *(x for x in erupcao(.78, .8)), *veu(.40, .08, .9)]
    s['CloneDeath'] = erupcao(.58, .7, malha='brotos', alto=1.5)
    s['Clone_idle'] = [emissor('Poca', g('poca'), plano='chao', taxa=1, vida=2.4, tam=92, tinta=(.6, .6, .65, .8), pos=(0, 4, 0), some=ESPALHA([(0, .9), (.25, .12), (.7, .12), (1, 1.1)]), ordem=-40, chao=True, cresce=[(0, .75), (.3, 1), (1, 1.08)]),
                       *corpo('Brotos', 'brotos', 2.2, nasce(.3, .6), taxa=.8, giro=(0, 1, 0), sorte={'giro': [None, (0, 360), None]}, girar=(0, 22, 0), brilho=.6, tam=(.8, .8, .8)), lacre(110, 2., taxa=1, forca=.2, pos=(0, 60, 0)),
                       emissor('Sobe', g('gota'), folha=(4, 1), taxa=9, vida=1.1, tam=(5, 11, 1), raio=65, vel=(0, 130, 0), risco=.002, cor=FIM, sorte={'vel': [None, (.5, 1.2), None], 'tam': [(.6, 1.3), (.7, 1.3), None]})]
    s['W_cloneswap_buf'], s['R_cloneswap_buf'] = anel(1.2, 1.4), anel(1.2, 1.4, True)
    # E: a foice cobre exatamente o alcance; a borda clara é a informação
    foice = dict(girar=(0, -330, 0), giro=(0, 1, 0), sorte={'giro': [None, (0, 360), None]}, cresce=[(0, (.55, 1, .55)), (.16, (.97, 1.1, .97)), (.3, (1, 1, 1)), (1, (1, .7, 1))])
    s['E_cas'] = [*corpo('Varre', 'varre', .62, nasce(.20, .36, .80), brilho=.6, **foice),
                  emissor('Borda', g('fio'), s3('borda'), vida=.66, soma=True, ordem=9, cor=[(0, (*(np.array(GELO) * 2.6), 1)), (.22, (*(np.array(GELO) * .9), 1)), (.6, (*(np.array(INDIGO) * .8), 1)), (1, (0, 0, 0, 1))], cresce=[(0, (.6, 1, .6)), (.14, (1, 1, 1)), (1, (1, 1, 1))]),
                  emissor('Aro', g('aro'), plano='chao', vida=.6, tam=298, pos=(0, 7, 0), soma=True, ordem=-20, chao=True, cor=[(0, (0, 0, 0, 1)), (.12, (*(np.array(GELO) * 1.5), 1)), (.5, (*(np.array(INDIGO) * 1.1), 1)), (1, (0, 0, 0, 1))], cresce=[(0, .6), (.14, 1), (1, 1)]),
                  emissor('Borda_Corpo', g('pele'), s3('borda'), vida=.75, ordem=8, some=(g('furos'), [(0, 0), (.38, 0), (.85, 1.2)], .2), cresce=[(0, (.6, 1, .6)), (.12, (1, 1, 1)), (1, (1, .8, 1))]),
                  poca(215, .75, ordem=-44, abre=.14, fica=.40), gotas(16, 720, .55, 17, raio=60, sobe=210, pos=(0, 40, 0)), clarao(230, .18, pos=(0, 50, 0), forca=.9)]
    s['Z_Recall_Spin_03'] = [*corpo('Varre', 'varre', .8, nasce(.22, .55), tam=(.8, 1, .8), **{**foice, 'cresce': None}), poca(150, 1.1), gotas(18, 520, .6)]
    # R
    s['R_cas'] = erupcao(.95, .85, viva=True)
    s['R_Dash'] = [rastro('Massa', 'cordao', 58, 520, .55, .6, (0, 95, 0), FIM, ordem=-8), rastro('Cordao_E', 'cordao', 30, 340, .5, .6, (45, 120, 0), FIM), rastro('Cordao_D', 'cordao', 30, 340, .5, .6, (-45, 70, 0), FIM),
                   rastro('Fio_E', 'fiozinho', 26, 300, .42, .6, (30, 145, 0), [(0, (*CARMIM, 1)), (1, (*(np.array(CARMIM) * .3), 0))], True, 3), rastro('Fio_D', 'fiozinho', 26, 300, .42, .6, (-30, 45, 0), [(0, (*CARMIM, 1)), (1, (*(np.array(CARMIM) * .3), 0))], True, 3),
                   emissor('Pinga', g('gota_viva'), folha=(4, 1), taxa=55, dura=.6, vida=.6, tam=(9, 18, 1), raio=(35, 120), pos=(0, 40, 0), vel=(140, 90, 140), peso=850, risco=.002, ordem=5, preso=False, cor=FIM, sorte={'vel': [(-1, 1), (-.4, 1), (-1, 1)], 'tam': [(.5, 1.3), (.7, 1.3), None]}),
                   emissor('Poca', g('poca'), plano='chao', taxa=26, dura=.6, vida=1., tam=58, pos=(0, 5, 0), some=ESPALHA([(0, .8), (.12, .1), (.5, .1), (1, 1.1)]), ordem=-30, preso=False, chao=True, sorte={'tam': [(.6, 1.2), None, None], 'giro': [None, (0, 360), None]})]
    s['R_tar_Impact'] = [emissor('Chicote', g('pele_viva'), s3('chicote'), taxa=15, dura=.5, vida=.42, some=SOBE([(0, 1.05), (.3, 0), (.5, .05), (1, 1.2)]), giro=(0, 1, 0), ordem=4, preso=True, sorte={'giro': [None, (0, 360), None], 'tam': [(.8, 1.1), (.6, 1.35), (.8, 1.1)]}, tam=(1, 1, 1)),
                         emissor('Chicote_Luz', g('fio'), s3('chicote'), taxa=15, dura=.5, vida=.42, soma=True, some=SOBE([(0, 1.05), (.3, 0), (.5, .05), (1, 1.2)]), giro=(0, 1, 0), ordem=5, preso=True, tinta=(*(np.array(CARMIM) * 3.), 1), sorte={'giro': [None, (0, 360), None], 'tam': [(.8, 1.1), (.6, 1.35), (.8, 1.1)]}, tam=(1, 1, 1)),
                         poca(165, 1.1, viva=True), respingo(180, .6, viva=True, pos=(0, 95, 0)), lacre(190, .6, True, .8, pos=(0, 95, 0)), gotas(34, 420, .8, 18, viva=True, pos=(0, 95, 0)), clarao(220, .22, True, pos=(0, 95, 0))]
    s['R__Child_Slashes'] = [respingo(70, .4, viva=True, pos=(0, 95, 0))]
    s['R_Child_Glow'] = [clarao(140, .12, True)]
    s['R_tar_TargetMarker'] = [emissor('Marca', g('marca'), vida=1.1, tam=105, pos=(0, 80, 0), ordem=30, cresce=[(0, 2.1), (.13, .92), (.22, 1.), (1, 1.05)], cor=[(0, (1, 1, 1, 0)), (.08, (1.6, 1.4, 1.4, 1)), (.25, (1, 1, 1, .95)), (.6, (1, 1, 1, .8)), (1, (1, .5, .5, 0))]),
                               emissor('Teia', g('teia_viva'), plano='chao', vida=2., tam=190, pos=(0, 5, 0), some=ESPALHA([(0, .9), (.2, 0), (.7, 0), (1, 1.1)]), ordem=-45, chao=True),
                               *corpo('Brotos', 'brotos', 1.7, nasce(.2, .66), True, tam=(1.5, 1.6, 1.5), espera=.1, girar=(0, 30, 0)), clarao(200, .2, True, pos=(0, 40, 0))]
    prende = dict(preso=True, giro=(0, 1, 0), girar=(0, 16, 0), cresce=[(0, (1.25, 1, 1.25)), (.5, (1.08, 1, 1.08)), (.86, (.92, 1, .92)), (1, (.80, 1.04, .80))])
    s['R_tar_DelayedDamage'] = [*corpo('Casulo', 'casulo', 3.3, [(0, 1.05), (.10, .72), (.84, 0), (1, 0)], True, brilho=.9, **prende),
                                emissor('Poca', g('poca_viva'), plano='chao', taxa=1, vida=1.5, tam=95, pos=(0, 4, 0), some=ESPALHA([(0, .9), (.25, .12), (.7, .12), (1, 1.1)]), ordem=-40, chao=True),
                                lacre(140, 1., True, .5, taxa=2, pos=(0, 90, 0)), emissor('Pinga', g('gota_viva'), folha=(4, 1), taxa=14, vida=.6, tam=(6, 13, 1), raio=(58, 130), pos=(0, 60, 0), vel=(0, 10, 0), peso=600, risco=.002, ordem=6, cor=FIM, sorte={'tam': [(.6, 1.3), (.7, 1.3), None]})]
    lanca = lambda tam, vida: corpo('Empala', 'empala', vida, nasce(.13, .55), True, tam=tam, giro=(0, 1, 0), sorte={'giro': [None, (0, 360), None]}, brilho=1.3, cresce=[(0, (1, .3, 1)), (.10, (1, 1.14, 1)), (.2, (1, 1, 1)), (.6, (1, 1, 1)), (1, (.9, .7, .9))])
    s['R_Tar_pop_noKill'] = [*lanca((.85, .85, .85), .8), poca(140, 1.2, viva=True), lacre(210, .8, True, .6, pos=(0, 90, 0)), respingo(135, .6, viva=True, pos=(0, 100, 0)), gotas(24, 430, .8, 18, viva=True, pos=(0, 100, 0)), clarao(230, .2, True, pos=(0, 100, 0))]
    s['R_Tar_pop_Kill'] = [*lanca((1.1, 1.15, 1.1), 1.05), poca(200, 1.6, viva=True), *bocarra(1.7, .85, .10, (0, 110, 0), 1.3),
                           lacre(300, 1., True, .8, pos=(0, 100, 0)), respingo(210, .75, viva=True, pos=(0, 110, 0)), respingo(150, .6, ordem=0, viva=True, espera=.08, pos=(0, 130, 0)), gotas(44, 560, .95, 22, viva=True, sobe=520, pos=(0, 100, 0)), clarao(340, .28, True, 2., pos=(0, 100, 0))]
    # marca no alto: a aranha, com gosma que pinga dela. A que avisa a execução pulsa mais forte
    def alto(vida, taxa, forte, dura=None):
        k = dict(vida=vida, mundo=False, pos=(0, 0, 0))
        return [emissor('Marca', g('marca'), tam=62 * forte, ordem=3, dura=dura, **k), lacre(110 * forte, 1., True, .8 * forte, taxa=taxa, ordem=-10, dura=dura),
                emissor('Fundo', g('respingo_viva'), folha=(4, 2), tam=84 * forte, ordem=-3, taxa=1.2, dura=dura, vida=1.6, giro=(1, 0, 0), girar=(14, 0, 0), sorte={'giro': [(0, 360), None, None]}, cor=[(0, (.8, .8, .8, 0)), (.3, (.8, .8, .8, .9)), (.7, (.8, .8, .8, .9)), (1, (.8, .8, .8, 0))]),
                emissor('Pinga', g('gota_viva'), folha=(4, 1), taxa=6, dura=dura, vida=.6, tam=(5, 11, 1), raio=28, pos=(0, -22, 0), vel=(0, 5, 0), peso=420, risco=.002, ordem=5, cor=FIM)]
    s['R_target_tell'] = alto(-1, 1.5, 1.)
    s['R_buf_tell'] = alto(3.5, 2.5, 1.18, 3.5)
    # portais
    s['Z_Spawn_Portal'], s['Z_Death_Portal'] = portal(True), portal(False)
    s['Idle_Weapons_Hands'] = [emissor('Pinga', g('gota'), folha=(4, 1), taxa=3, vida=.7, tam=(4, 9, 1), raio=9, vel=(0, -10, 0), peso=420, risco=.002, cor=FIM, sorte={'tam': [(.6, 1.3), (.7, 1.3), None]}), lacre(38, 1., taxa=1.5, forca=.35)]
    return {SINT + k: v for k, v in s.items()}


def novos():
    """{chave do evento: (sistema, emissores)}: efeitos que a Riot não tem, soltos pelos clipes (03 e 06) nos ossos de lá."""
    s = {}
    # Q na mão, preso ao R_Shuriken (que anda com a palma, 03). A mão solta no quadro 7.5 = 0,25 s
    gira, luz = dict(vida=.315, girar=(0, 1080, 0), mundo=False), np.array(GELO)        # 1080: em 0,25 s a cruz cai na mesma posição em que o míssil nasce
    # caroço alto e estreito que achata e abre as garras
    endurece = [(0, (.05, .3, .05)), (.18, (.24, 2.6, .24)), (.36, (.48, 1.9, .48)), (.50, (.86, .9, .86)), (.58, (.78, 1.1, .78)), (.78, (.82, 1, .82)), (.95, (.92, 1, .92)), (1, (.3, .3, .3))]
    s['Zed_Q_Forma'] = SINT + 'Q_Forma', [
        *corpo('Enrola', 'enrola', .19, [(0, .9), (.25, 0), (.75, .1), (1, 1.1)], brilho=1.5, mundo=False, girar=(0, 620, 0), cresce=[(0, 1.15), (.45, .85), (.8, .38), (1, .15)]),
        *corpo('Enrola_2', 'enrola', .13, [(0, .9), (.3, 0), (.75, .1), (1, 1.1)], brilho=1.5, mundo=False, espera=.07, giro=(0, 35, 0), girar=(0, 760, 0), cresce=[(0, .95), (.45, .7), (1, .15)]),
        emissor('Shuriken', g('pele'), s3('shuriken'), ordem=4, tam=(1.,) * 3, cresce=endurece, **gira),
        emissor('Shuriken_Luz', g('fio'), s3('shuriken'), ordem=5, soma=True, tam=(1.02,) * 3, cresce=endurece, cor=[(0, (*(luz * .6), 1)), (.4, (*(luz * 1.4), 1)), (.51, (*(luz * 6), 1)), (.64, (*(luz * 3), 1)), (1, (*(luz * 3.4), 1))], **gira),
        lacre(95, .33, forca=1.1, ordem=-2), clarao(80, .10, espera=.145, forca=1.2),
        rastro('Cordao', 'cordao', 20, 300, .10, .12, (0, 0, 0), FIM, espera=.14), rastro('Fio', 'fiozinho', 26, 300, .09, .12, (0, 6, 0), [(0, (*luz, 1)), (1, (*INDIGO, 0))], True, 3, espera=.14),
        emissor('Pinga', g('gota'), folha=(4, 1), taxa=48, dura=.24, vida=.4, tam=(7, 15, 1), raio=26, vel=(60, 30, 60), peso=800, risco=.002, ordem=6, preso=False, cor=FIM, sorte={'vel': [(-1, 1), (-1, 1), (-1, 1)], 'tam': [(.5, 1.3), (.7, 1.3), None]}),
        respingo(52, .13, espera=.245, preso=False), gotas(9, 300, .45, 14, espera=.245, preso=False, sobe=120)]
    # W no corpo, preso ao osso do chão (virado para onde ele olha): a pele estica, fura e volta
    s['Zed_W_Forma'] = SINT + 'W_Forma', [
        *corpo('Descola', 'descola', .34, [(0, .9), (.14, .1), (.30, 0), (.48, .35), (.75, .75), (1, 1.2)], brilho=1.0, mundo=False, cresce=[(0, (.45, .9, .08)), (.16, (.85, 1.0, .40)), (.40, (.75, .92, 1.6)), (.55, (.60, .85, 2.0)), (1, (.40, .8, .8))]),
        poca(88, .46, ordem=-42, pos=(0, 4, 60)), respingo(88, .28, pos=(0, 100, 45), espera=.05, preso=False), respingo(70, .3, ordem=0, pos=(0, 125, -30), espera=.10, preso=False),
        lacre(150, .4, forca=.8, pos=(0, 95, 20)), clarao(130, .14, pos=(0, 100, 25), espera=.06, forca=.9),
        gotas(18, 330, .7, 17, espera=.08, pos=(0, 95, 20), preso=False), emissor('Escorre', g('gota'), folha=(4, 1), taxa=40, dura=.45, vida=.55, tam=(6, 13, 1), raio=34, pos=(0, 95, 5), vel=(20, -20, 20), peso=700, risco=.002, ordem=6, preso=False, cor=FIM,
                                                                                               sorte={'vel': [(-1, 1), (0, 1), (-1, 1)], 'tam': [(.5, 1.3), (.7, 1.3), None]})]
    return s
