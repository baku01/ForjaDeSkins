"""Exemplo: só o violeta e o azul da roupa viram brasa, e a mecha da 01 ganha cor no canto dela. Pele, cabelo e urso ficam como a Riot pintou."""
import numpy as np
from comum import CANTO, MODELOS, P
from forja import efeitos as ef, formatos as fm


def brasa(rgb):
    """rgb de 0 a 1 -> rgb. Guarda a claridade pintada (é ela que tem luz e sombra) e troca só a cor."""
    r, g, b = np.moveaxis(rgb, -1, 0)
    frio = np.clip((b - np.maximum(r * .98, g)) / .10, 0, 1)[..., None]        # 1 onde o azul manda; 0 em pele, cabelo e urso
    luz = (rgb @ [.30, .59, .11])[..., None]
    novo = np.clip(luz * [3.4, 1.25, .45] + [.05, 0, .02], 0, 1)               # sombra vinho, luz laranja
    return rgb * (1 - frio) + novo * frio


for modelo in MODELOS:
    for rel in sorted({x.lower() for x in P.cfg['modelo'][modelo]['texturas'].values()}):
        ef.recolorir_tex(P.orig(rel), P.saida(rel), brasa)
        im = fm.ler_tex(P.novo(rel)).copy()                                    # a mecha: v0 é a raiz, escura; v1 é a ponta, quase branca
        (a, b, c, d), (h, l) = CANTO, im.shape[:2]
        y0, y1, x0, x1 = round(b * h) - 2, round(d * h) + 2, max(round(a * l) - 2, 0), round(c * l) + 2       # 2 pixels a mais: a borda da peça não puxa o vizinho
        t = np.linspace(0, 1, y1 - y0)
        im[y0:y1, x0:x1, :3] = np.stack([np.interp(t, [0, .35, .75, 1], k) for k in ([96, 214, 255, 255], [24, 70, 176, 240], [22, 18, 52, 190])], -1)[:, None]
        fm.gravar_tex(P.saida(rel), im, P.orig(rel))
        print('textura', rel.rsplit('/', 1)[-1])
