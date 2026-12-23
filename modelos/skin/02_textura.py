"""Textura: parte da pintura da Riot e troca a paleta guardando luz e sombra pintadas."""
from comum import MODELOS, P, REGRA
from forja import efeitos as ef

for modelo in MODELOS:
    for rel in sorted({x.lower() for x in P.cfg['modelo'][modelo]['texturas'].values()}):
        ef.recolorir_tex(P.orig(rel), P.saida(rel), REGRA)
        print('textura', rel.rsplit('/', 1)[-1])
