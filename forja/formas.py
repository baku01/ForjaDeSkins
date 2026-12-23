"""Formas de efeito desenhadas por função: fios, brotos, coroas, cortinas, lóbulos, gotas, células.

Tudo é um CAMPO (quanto maior, mais dentro da matéria). `vestir` transforma o campo em textura usando a do jogo como molde:
mesmo tamanho, mesma quantidade de cheio e vazio, mesma borda. Assim muda a forma e não o tempo, o alcance nem a legibilidade.
Coordenadas: y para baixo 0..1, x para a direita 0..largura/altura.
"""
import numpy as np
from .pintura import degrau, desfocar, rampa, ruido


def grade(h, w):
    Y, X = np.mgrid[0:h, 0:w] + .5
    return X / h, Y / h


def casar(campo, molde):
    """Troca o desenho e mantém o histograma: o pixel de posição k no campo recebe o k-ésimo valor do molde."""
    m = np.sort(np.asarray(molde, float).ravel())
    r = np.empty(campo.size)
    r[np.argsort(campo, axis=None, kind='stable')] = np.linspace(0, 1, campo.size)
    return np.interp(r, np.linspace(0, 1, m.size), m).reshape(campo.shape)


def broto(rng, p, ang, comp, raio, enrola=1.5, n=26, gota=True):
    """Tentáculo que afina e se enrola: -> (pontos, raios)."""
    t = np.linspace(0, 1, n)
    a = ang + enrola * t ** 1.6 + .25 * np.sin(2 * np.pi * (t * rng.uniform(.8, 1.4) + rng.random()))
    q = np.asarray(p, float) + np.cumsum(np.c_[np.cos(a), np.sin(a)] * comp / n, 0)
    r = raio * (1 - t) ** .8 * (1 + .22 * np.sin(2 * np.pi * (2.3 * t + rng.random()))) + .10 * raio
    if gota:                                                           # ponta pesada: é líquido, não espinho
        r[-3:] = raio * np.array([.30, .42, .30])
    return q, r


def fio(rng, largura, y, ampl, raio, voltas=(1, 2, 3), n=180):
    """Cordão atravessando a textura, emendado em x, com contas de gosma."""
    t = np.linspace(0, 1, n, endpoint=False)
    s = sum(np.sin(2 * np.pi * (k * t + rng.random())) / k for k in voltas)
    c = sum(np.sin(2 * np.pi * (k * t + rng.random())) for k in (3, 5, 8)) / 3
    return np.c_[t * largura, y + ampl * s / 1.4], raio * (.75 + .75 * np.clip(c, -.6, 1) ** 2 + .25 * c)


def fios(h, w, curvas, emenda=False, liga=.012):
    """Campo da união macia (escorre uma na outra) de cordões. `curvas`: [(pontos (n,2), raios (n,))]."""
    X, Y = grade(h, w)
    P, R = np.concatenate([c[0] for c in curvas]), np.concatenate([c[1] for c in curvas])
    s = np.zeros((h, w))
    for i in range(0, len(P), 32):
        d = np.abs(X[..., None] - P[i:i + 32, 0])
        if emenda:
            d = np.minimum(d, np.abs(w / h - d))
        d = np.hypot(d, Y[..., None] - P[i:i + 32, 1])
        s += np.exp(np.clip((R[i:i + 32] - d) / liga, -60, 60)).sum(-1)
    return liga * np.log(s + 1e-30)


def celulas(h, w, n=22, sem=1, emenda=True, centro=0.):
    """Distâncias F1, F2 à semente mais próxima: película esticada entre bolhas. `centro` amontoa as sementes no meio."""
    rng, L = np.random.default_rng(sem), w / h
    q = rng.random((n, 2))
    q = np.where(rng.random((n, 1)) < centro, .5 + (q - .5) * .35, q) * [L, 1]
    X, Y = grade(h, w)
    tx, ty = 2 * np.pi * X / L, 2 * np.pi * Y                          # torção periódica: parede de bolha é curva, não reta
    f = rng.uniform(0, 6.3, 6)
    X = X + .035 * (np.sin(2 * ty + tx + f[0]) + .6 * np.sin(4 * ty - 2 * tx + f[1]) + .4 * np.sin(7 * ty + f[2]))
    Y = Y + .035 * (np.sin(2 * tx - ty + f[3]) + .6 * np.sin(4 * tx + 2 * ty + f[4]) + .4 * np.sin(7 * tx + f[5]))
    if emenda:
        X, Y = X % L, Y % 1
    D = []
    for a in q:
        dx, dy = np.abs(X - a[0]), np.abs(Y - a[1])
        if emenda:
            dx, dy = np.minimum(dx, L - dx), np.minimum(dy, 1 - dy)
        D.append(np.hypot(dx, dy))
    D = np.partition(np.array(D), 1, 0)
    return D[0], D[1]


def coroa(h, w, raio=.27, pontas=13, sem=2, corpo=.05, comp=.17):
    """Respingo visto de cima: anel de gosma com línguas para fora e gotas soltas."""
    rng, c = np.random.default_rng(sem), np.array([w / h / 2, .5])
    a = np.linspace(0, 2 * np.pi, 80, endpoint=False)
    k = 1 + .10 * sum(np.sin(i * a + rng.uniform(0, 6.3)) for i in (2, 3, 5)) / 1.5
    C = [(c + raio * k[:, None] * np.c_[np.cos(a), np.sin(a)], corpo * (1 + .45 * np.sin(4 * a + 1) * np.sin(7 * a)))]
    for i in range(pontas):
        b = 2 * np.pi * (i + rng.uniform(-.3, .3)) / pontas
        l = comp * rng.uniform(.45, 1.15)
        d = np.array([np.cos(b), np.sin(b)])
        C.append(broto(rng, c + raio * d, b, min(l, .455 - raio), corpo * rng.uniform(.6, 1.05), rng.uniform(-.7, .7)))
        if i % 3 == 0:
            C.append((c + d[None] * min(raio + l * 1.35, .455), np.array([corpo * rng.uniform(.25, .5)])))
    return fios(h, w, C)


def jorro(h, w, sem=3, brotos=7, altura=.86):
    """Gosma que sobe do chão: um tentáculo alto no meio e outros abrindo para os lados."""
    rng, L = np.random.default_rng(sem), w / h
    C = [broto(rng, (L * .5, .90), -np.pi / 2 - .10, altura * .95, .085, .35)]
    for i in range(brotos):
        s = 1 if i % 2 else -1
        k = (i // 2 + 1) / (brotos / 2 + .5)
        C.append(broto(rng, (L * .5 + s * .05 * k, .90 - .02 * k), -np.pi / 2 + s * (.25 + .75 * k), altura * (.72 - .38 * k), .062, s * rng.uniform(.5, 1.6)))
    C.append((np.c_[np.linspace(.30, .70, 20) * L, .90 + 0 * np.arange(20)], .055 * np.sin(np.linspace(.35, 2.8, 20))))
    return fios(h, w, C)


def cortina(h, w, sem=4, base=1., topo=.45, brotos=9, buracos=5, raio=.05):
    """Onda de gosma emendada em x: massa embaixo, brotos em cima, furos por onde se vê através."""
    rng, L = np.random.default_rng(sem), w / h
    X, Y = grade(h, w)
    t = 2 * np.pi * X / L
    y0 = topo + .06 * np.sin(t + rng.uniform(0, 6)) + .04 * np.sin(3 * t + rng.uniform(0, 6))
    C = [broto(rng, (L * (i + rng.uniform(-.25, .25)) / brotos, topo + .08), -np.pi / 2 + rng.uniform(-.3, .3), topo * rng.uniform(.45, .9), raio * rng.uniform(.7, 1.3), rng.uniform(-1.1, 1.1))
         for i in range(brotos)]
    f = np.logaddexp((Y - y0) / .03, fios(h, w, C, True) / .03) * .03
    for _ in range(buracos):
        dx = np.abs(X - rng.random() * L)
        f = np.minimum(f, np.hypot(np.minimum(dx, L - dx) * .7, Y - rng.uniform(topo + .15, .95)) - rng.uniform(.05, .13))
    return np.minimum(f, (base - Y) * .8 + .05)


def trama(h, w, sem=5, cordoes=4, ampl=.13, raio=.05, pontes=8, meio=.5, abre=.5):
    """Cordões trançados com fiapos esticados entre eles: rastro de gosma."""
    rng, L = np.random.default_rng(sem), w / h
    C = [fio(rng, L, meio + abre * ((i + .5) / cordoes - .5), ampl, raio * rng.uniform(.6, 1.2)) for i in range(cordoes)]
    for _ in range(pontes if cordoes > 1 else 0):
        a, b = rng.choice(cordoes, 2, False)
        i = rng.integers(180)
        p, q = C[a][0][i], C[b][0][(i + rng.integers(-14, 15)) % 180]
        if abs(p[0] - q[0]) > L / 2:
            continue
        t = np.linspace(0, 1, 16)[:, None]
        C.append((p + (q - p) * t, raio * (.16 + .5 * np.abs(t[:, 0] - .5) ** 1.5 * 2)))
    return fios(h, w, C, True)


def gota(h, w, raio=.10, cauda=0., sem=6):
    """Pingo: miolo redondo e, se `cauda`, pescoço para cima."""
    c, t = np.array([w / h / 2, .5]), np.linspace(0, 1, 14)
    return fios(h, w, [(c + np.c_[0 * t, -cauda * t], raio * (1 - t) ** 1.4 + .004)])


def lobulos(h, w, raio=.30, n=16, sem=7):
    """Bolha viscosa: massa de bolhas fundidas."""
    rng, c = np.random.default_rng(sem), np.array([w / h / 2, .5])
    a, r = rng.uniform(0, 2 * np.pi, n), raio * np.sqrt(rng.random(n))
    return fios(h, w, [(c + r[:, None] * np.c_[np.cos(a), np.sin(a)], raio * rng.uniform(.25, .50, n))], liga=.02)


def quadros(h, w, linhas, colunas, f):
    """Folha de quadros: f(altura, largura, k) por célula."""
    return np.concatenate([np.concatenate([f(h // linhas, w // colunas, l * colunas + c) for c in range(colunas)], 1) for l in range(linhas)], 0)


def molhar(campo, passo=1., nucleo=.34, fio=.16):
    """Luz de coisa molhada, 0..1: miolo escuro, fio claro na borda de cima e brilho duro. É o que separa gosma de fumaça."""
    e = np.clip(campo / max(np.percentile(campo, 99.5), 1e-4), 0, 1)
    gy, gx = np.gradient(desfocar(np.sqrt(e), 2.2 * passo))
    g = np.hypot(gx, gy) + 1e-6
    borda = np.exp(-(e / fio) ** 2)
    lado = .5 + .5 * (gy * .8 + gx * .6) / g
    brilho = degrau(lado, .86, .97) * degrau(e, .22, .34) * (1 - degrau(e, .55, .75))
    return np.clip(nucleo + (.92 - nucleo) * borda * (.45 + .55 * lado) + .75 * desfocar(brilho, .9 * passo), 0, 1)


def vestir(campo, molde, cores=None, nucleo=None, liso=False):
    """Campo -> textura no formato do `molde` (uint8 do jogo). `campo` pode vir com 2× o tamanho (borda lisa).

    cores: rampa '#rrggbb' do miolo ao brilho; sem ela sai branca, para o BIN tingir. liso: é LUZ (clarão, reflexo): clara no centro, sem relevo molhado."""
    h, w = molde.shape[:2]
    m = molde.astype(float) / 255
    alfa0 = m[..., 3] if m.shape[-1] == 4 else m[..., :3].mean(-1)
    a = casar(campo, alfa0)
    n = campo.shape[0] // h
    corte = np.quantile(campo, np.clip((alfa0 < .25).mean(), 0, .995))  # superfície = onde o molde passa a ser visível
    v = (a - a.min()) / max(np.ptp(a), 1e-4) if liso else molhar(campo - corte, n, nucleo or (.5 if cores is None else .17), .22 if cores is None else .30)
    c = np.ones((*v.shape, 3)) if cores is None and liso else np.repeat(v[..., None], 3, -1) if cores is None else rampa(v, np.linspace(0, 1, len(cores)), cores)

    def reduz(x):
        return x.reshape(h, n, w, n, *x.shape[2:]).mean((1, 3))
    c, a = reduz(c * a[..., None]) / np.maximum(reduz(a), 1e-4)[..., None], reduz(a)
    c = np.where(a[..., None] < 1e-3, 0, c)
    if m.shape[-1] == 3:                                               # sem alfa: fundo preto somado
        return np.clip(c * a[..., None], 0, 1) * 255
    vazio = alfa0 < .03
    if vazio.any() and m[..., :3].max(-1)[vazio].mean() < .25:
        c = c * degrau(a, 0, .5)[..., None]
    elif vazio.any():
        c = np.where(a[..., None] < .02, c[a > .02].mean(0) if (a > .02).any() else 1, c)
    return np.clip(np.dstack([c, a]), 0, 1) * 255


def dado(campo, molde):
    """Textura-dado (erosão, multiplicador): desenho novo, valores idênticos canal a canal."""
    m = molde.astype(float)
    h, w = m.shape[:2]
    n = campo.shape[0] // h
    f = campo.reshape(h, n, w, n).mean((1, 3))
    return np.stack([casar(f, m[..., k]) if np.ptp(m[..., k]) > 0 else m[..., k] for k in range(m.shape[-1])], -1)


def onda(campo, molde, forca=1.):
    """Normal de distorção a partir de um campo; alfa casado com o molde."""
    h, w = molde.shape[:2]
    gy, gx = np.gradient(desfocar(campo, 2.) * h * .35 * forca)
    g = np.maximum(np.hypot(gx, gy) / .85, 1)
    x, y = gx / g, gy / g
    n = np.stack([x, y, np.sqrt(np.maximum(1 - x * x - y * y, 0))], -1) * .5 + .5
    return np.dstack([n, molde[..., 3] / 255 if molde.shape[-1] == 4 else 0 * x])[..., :molde.shape[-1]] * 255


def ondular(V, forca=.10, sem=1):
    """Malha de rastro ou anel vira superfície líquida: ondas largas SÓ para dentro, o alcance desenhado nunca cresce."""
    m = np.abs(V).max()
    n = ruido(V / m, 2.6, 2, sem)
    n = np.clip((n - n.min()) / max(np.ptp(n), 1e-6), 0, 1)
    return V * (1 - forca * n[:, None])
