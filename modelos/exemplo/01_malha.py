"""Exemplo: uma peça nova e pequena, do osso à gravação. Uma mecha de brasa no alto da cabeça, com osso próprio para balançar.

A ordem é sempre esta: a forma, o osso no FIM do SKL, a malha relida com o esqueleto novo, a peça com UV e pesos, gravar.
"""
import numpy as np
from comum import CANTO, P
from forja import formatos as fm, malha as ml
from forja.esqueleto import Esqueleto, base_jogo, mover

rk, rs = P.rel('principal', 'skl'), P.rel('principal', 'skn')
E = Esqueleto(P.orig(rk))
M = ml.Malha(P.orig(rs), E)
cabeca = E.id('Head')

# 1. A FORMA, em metros: x para a esquerda dela, y para as costas, z para cima. Sai de onde a pele está, não de número decorado
pele = M.p[M.dominante() == cabeca]
meio = pele[np.abs(pele[:, 0]) < .05]                                  # o alto da cabeça no eixo, sem o laço nem as pontas do cabelo
topo = meio[meio[:, 2].argmax()]
linha = ml.reamostrar(topo + np.array([(0, 0, -.03), (0, .02, .05), (.02, .07, .10), (-.02, .13, .13)]), 8)      # nasce 3 cm DENTRO do cabelo: raiz à flor da pele abre fresta
grossura = np.interp(np.linspace(0, 1, 8), [0, .3, 1], [.020, .034, .002])                                   # fina na raiz, cheia no meio, ponta fechada

# 2. O OSSO, filho da cabeça e no fim da lista: ninguém muda de número, e os clipes da Riot continuam valendo
fm.acrescentar_ossos(P.orig(rk), P.saida(rk), [('Brasa', cabeca, base_jogo(mover(linha[2])))])

# 3. A MALHA de novo, agora com o esqueleto que tem o osso
E = Esqueleto(P.novo(rk))
M = ml.Malha(P.orig(rs), E)

# 4. A PEÇA: superfície, UV no canto livre e peso que passa da cabeça para o osso novo ao longo da mecha
p, f, uv, s = ml.tubo(linha, grossura, 6, .7, CANTO)
M.acrescentar(M.nomes[0], ml.Peca(p, f, uv, *ml.pesos_cadeia(s, [E.id('Brasa')], raiz=E.id('Head'))))

n = M.gravar(P.saida(rs), E)
print(f'mecha de brasa: {len(p)} vértices novos de {n}, osso Brasa é o {E.id("Brasa")} de {len(E)}')
