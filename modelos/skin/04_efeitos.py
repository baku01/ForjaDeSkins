"""Efeitos: cor no BIN e nas texturas de partícula (as duas se multiplicam; trocar uma só vaza a cor antiga).

Edite cada efeito no arquivo em que ele está, mesmo que outras skins o usem: ao empacotar, o que mudou vai com nome próprio e só esta skin o vê."""
from comum import MODELOS, P, REGRA
from forja import efeitos as ef, formatos as fm, inventario as iv

texturas = set()
for modelo in MODELOS:
    n = cores = 0
    for rel, b in iv.bins(P, True, modelo):
        n, cores, texturas = n + len(ef.sistemas(b)), cores + ef.tingir(b, REGRA), texturas | ef.texturas(b)
        fm.gravar_bin(P.saida(rel), b)
    print(f'{modelo}: {n} efeitos, {cores} cores')
texturas = sorted(t for t in texturas if P.orig(t).exists())
for t in texturas:
    ef.recolorir_tex(P.orig(t), P.saida(t), REGRA)
print(len(texturas), 'texturas de partícula')
