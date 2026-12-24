"""Tela de carregamento e capa do pacote: o próprio modelo posado, com luz e névoa pintadas em volta."""
import numpy as np
from PIL import Image
from comum import P
from forja import formatos as fm
from forja.imagens import retrato
from forja.pintura import desfocar, degrau, hexa, luz, misturar, rampa, ruido

SKIN = 'assets/characters/zed/skins/skin13/'


def cena(r, brilho=(.5, .3), cor='#2b429c', moldura=0.):
    """Compõe o retrato sobre fundo escuro com névoa azul, contraluz na borda e vinheta. -> 0..1"""
    h, w = r.shape[:2]
    c, a = r[..., :3] / 255, r[..., 3] / 255
    V, U = (np.mgrid[0:h, 0:w] + .5) / h
    U0 = w / h
    n = ruido(np.stack([U * 1.0, V * 1.4, 0 * U], -1), 4, 4, 3)
    d = np.hypot(U - brilho[0] * U0, V - brilho[1])
    f = np.clip(1 - d / .75, 0, 1) ** 1.6 * (.35 + .9 * n)
    fundo = rampa(np.clip(f, 0, 1), [0, .35, .75, 1], ['#040509', '#10122a', cor, '#a9cdf5'])
    # contraluz: borda da silhueta que olha para o clarão
    k = max(1., h / 260)
    b = np.clip(a - desfocar(a, 2.2 * k), 0, 1) * a * 2.2
    tom = np.clip(1.25 * c ** .92, 0, 1)
    fig = np.clip(tom + b[..., None] * hexa('#7db4ff') * (.35 + .9 * np.clip(1 - d / .9, 0, 1))[..., None], 0, 1)
    x = misturar(fundo, fig, a)
    nev = degrau(V, .72, 1.05) * (.35 + .8 * ruido(np.stack([U, V * 2, 1 + 0 * U], -1), 5, 3, 8))
    x = misturar(x, hexa('#07060b'), np.clip(nev, 0, .92))
    vin = np.clip(1.12 - .55 * np.hypot((U / U0 - .5) * 1.5, (V - .45) * 1.3) ** 2, 0, 1)
    if moldura:                 # as telas da Riot apagam nas bordas
        e = np.minimum(np.minimum(U, U0 - U), np.minimum(V, 1 - V))
        vin = vin * degrau(e, 0, moldura)
    return np.clip(x * vin[..., None], 0, 1)


def reduz(x, w, h):
    return np.asarray(Image.fromarray(np.uint8(x * 255)).resize((w, h), Image.LANCZOS), float)


if __name__ == '__main__':
    q = P.orig(SKIN + 'zedloadscreen_13.tex')
    h, w = fm.ler_tex(q).shape[:2]
    x = reduz(cena(retrato(P, 'idle1', 0, (-1.0, -5, .1), (w * 3, h * 3), 1.95, desloca=(.05, 0, -.30)), moldura=.05), w, h)
    for n in ('zedloadscreen_13.tex', 'zedloadscreen_13_le.tex'):
        if P.orig(SKIN + n).exists():
            fm.gravar_tex(P.saida(SKIN + n), x, P.orig(SKIN + n))
    P.entrega.mkdir(exist_ok=True)
    Image.fromarray(np.uint8(x)).save(P.trabalho / 'carregamento.png')
    x = cena(retrato(P, 'idle1', 0, (-1.0, -5, .5), (1600, 900), 4.4, desloca=(-.28, 0, -.45)), (.56, .38))
    Image.fromarray(np.uint8(x * 255)).save(P.entrega / 'capa.png')
    print('tela de carregamento e capa prontas')
