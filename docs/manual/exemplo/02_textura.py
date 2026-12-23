"""Exemplo do manual: só o violeta e o azul da roupa viram brasa. Pele, cabelo e urso ficam como a Riot pintou."""
import numpy as np
from comum import MODELOS, P
from forja import efeitos as ef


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
        print('textura', rel.rsplit('/', 1)[-1])
