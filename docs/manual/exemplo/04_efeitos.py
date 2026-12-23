"""Exemplo do manual: um estouro de brasa na mão, em cinco camadas, escrito do zero e ligado ao ataque.

Verbo do efeito: ESTALAR. Uma bola de fogo que se rompe na palma no instante em que a mão chega ao fim.
"""
import numpy as np
from comum import P
from forja import formatos as fm, grafo, vfx
from forja.pintura import degrau, desfocar, ruido

DISCO = 'assets/characters/annie/skins/base/particles/brasa_'         # onde a etapa grava
JOGO = 'ASSETS/Characters/Annie/Skins/Base/Particles/brasa_'          # como o BIN chama
MOLDE = P.orig('assets/characters/annie/skins/base/particles/annie_base_shockwave.tex')    # daqui vem só o formato do arquivo
N = 128
Y, X = (np.mgrid[0:N, 0:N] + .5) / N - .5                             # centro em 0
RAIO, ANG = np.hypot(X, Y) * 2, np.arctan2(Y, X)                      # RAIO: 0 no meio, 1 na borda
R = ruido(np.stack([X * 3, Y * 3, X * 0], -1), 1.6, 4, 3)             # manchas, de 0 a 1


def grava(nome, cinza, alfa):
    """Textura cinza: quem dá a cor é o emissor. Assim a mesma textura serve a várias camadas."""
    c, a = np.clip(cinza, 0, 1), np.clip(alfa, 0, 1)
    fm.gravar_tex(P.saida(f'{DISCO}{nome}.tex'), np.dstack([c, c, c, a]) * 255, MOLDE)
    return f'{JOGO}{nome}.tex'


borda = degrau(RAIO, .98, .80)                                        # tudo morre antes da beirada do quadrado
clarao = np.clip(1 - RAIO, 0, 1) ** 2.2 * (1 + .7 * np.cos(ANG * 4) ** 8) * borda
CLARAO = grava('clarao', clarao, clarao)                              # para SOMA o fundo tem de ser preto
lingua = .60 + .13 * np.sin(ANG * 3 + .6) + .10 * np.sin(ANG * 5 + 2) + .16 * (R - .5)          # contorno irregular, poucas línguas grossas
massa = degrau(RAIO, lingua + .05, lingua - .05)
CHAMA = grava('chama', .42 + .58 * degrau(RAIO, .70, .05) - .30 * (R - .5), massa)
MAPA = grava('mapa', np.clip(.95 - .75 * RAIO + .7 * (R - .5), .02, .98), np.ones_like(R))       # erosão: o miolo claro some por último
anel = np.exp(-((RAIO - .74) / .07) ** 2) * (.65 + .35 * np.sin(ANG * 2)) * borda
ANEL = grava('anel', anel, anel)
fumo = desfocar(degrau(RAIO, .55 + .5 * (R - .5) + .12, .20)[..., None], 2)[..., 0] * borda
FUMO = grava('fumo', .75 + .5 * (R - .5), fumo)
pingo = np.exp(-(RAIO / .30) ** 2) * borda
PINGO = grava('pingo', pingo, pingo)

E = vfx.emissor
some = lambda rgb, a=1.: [(0, (*rgb, a)), (.55, (*rgb, a * .8)), (1, (*rgb, 0))]                 # segura e depois apaga
camadas = [
    # nome      textura  o que faz
    E('Fumaca', FUMO, vida=.85, espera=.08, quantos=3, raio=14, tam=26, cresce=[(0, .5), (.3, 1), (1, 1.5)], vel=(0, 45, 0), freio=(2, 2, 2),
      cor=[(0, (.20, .09, .10, 0)), (.15, (.20, .09, .10, .55)), (1, (.10, .06, .08, 0))], sorte={'giro': [(0, 360), None, None]}, ordem=1),
    E('Chama', CHAMA, vida=.30, tam=36, cresce=[(0, .35), (.18, 1), (1, 1.12)], cor=[(0, (1, .80, .36, 1)), (.3, (1, .50, .14, 1)), (1, (.60, .12, .08, 1))],
      some=(MAPA, [(0, 0.), (.25, .15), (1, 1.05)], .10), ordem=2),
    E('Anel', ANEL, soma=True, vida=.28, espera=.02, tam=62, cresce=[(0, .25), (.4, .85), (1, 1)], cor=some((1, .45, .15), .8), ordem=3),
    E('Clarao', CLARAO, soma=True, vida=.14, tam=66, cresce=[(0, .7), (.2, 1), (1, .8)], cor=some((1, .82, .55)), ordem=4),
    E('Faiscas', PINGO, soma=True, vida=.42, quantos=9, raio=8, tam=8, vel=(300, 170, 300), freio=(4, 3, 4), peso=420, risco=.012, cor=some((1, .66, .25)),
      sorte={'vel': [(-1, 1), (.2, 1), (-1, 1)], 'vida': [(.5, 1.)]}, ordem=5),        # sorteio de -1 a 1: cada uma vai para um lado
]

PASTA = 'Characters/Annie/Skins/Skin0/Particles'
rel = P.rel('principal', 'bin')
b = fm.ler_bin(P.novo(rel))
c = vfx.criar(b, 'Annie_Base_Brasa_Estouro', camadas, PASTA)          # o sistema
assert vfx.chave(b, 'Annie_Brasa_Estouro', c), 'a ficha não tem ResourceResolver'          # o nome pelo qual a animação o chama
fm.gravar_bin(P.saida(rel), b)

rel = P.rel('principal', 'bin_anim')
b = fm.ler_bin(P.novo(rel))
assert grafo.soltar_efeito(b, 'Attack1', 'Annie_Brasa_Estouro', 'R_Hand', inicio=6)        # dois quadros antes da batida (8): aceso quando a mão chega
fm.gravar_bin(P.saida(rel), b)
print('efeito novo:', len(camadas), 'camadas, solto no quadro 6 de Attack1')
