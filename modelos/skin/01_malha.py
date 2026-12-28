"""Malha e ossos. Começa idêntica à da Riot: mude por partes, olhando `./f folha` a cada passo."""
from comum import MODELOS, P
from forja import malha as ml
from forja.esqueleto import Esqueleto

for modelo in MODELOS:
    rk, rs = P.rel(modelo, 'skl'), P.rel(modelo, 'skn')
    E = Esqueleto(P.orig(rk))
    M = ml.Malha(P.orig(rs), E)
    # Peça nova inteira, do osso à UV e aos pesos: modelos/exemplo/01_malha.py. Outros exemplos (leia .agents/skills/modelar-malha-e-pesos e animar-tentaculo-pano-asa-cabelo):
    #   novos = tc.criar_cadeia(E, E.id('Spine3'), curva, 'Cauda'); fm.acrescentar_ossos(P.orig(rk), P.saida(rk), ...)
    #   M.acrescentar('Body', ml.Peca(p, f, uv, *ml.pesos_cadeia(s, ids, raiz)))
    n = M.gravar(P.saida(rs), E)
    print(f'{modelo}: {n} vértices, submeshes {M.nomes}')
