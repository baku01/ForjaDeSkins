"""Um arremesso da Annie, escrito à mão em cinco poses.

A API é só `Cena`:
  c = Cena(E, base, corpo=..., arrasto=.8, vida=.5)     base = (T, R, S) da Riot: dá a duração e os ossos que não se toca
  c.pose(quadro, segura=False, ...)                     o que não for dito continua da pose anterior
      quadril (lado, frente negativa, altura em m)      giro, coluna: três ângulos (inclina, tomba, gira), da bacia e do tronco
      olhar (direção), boca (abertura)                  mD, mE: mão direita e esquerda A PARTIR DO OMBRO, no sistema do peito
      cD, cE: para onde o cotovelo aponta               dD, dE: quanto os dedos fecham
  c.pe('L', (quadro, (x, y), {'arco': .05}), ...)       duas chaves iguais seguidas = pé plantado
  c.impacto(quadro, afunda=.02, treme=2)                a batida afunda o corpo
  c.relogio(base)                                       suas poses, o ritmo da Riot: sem isto o golpe sai mole
  c.acertar(osso, ponta, alvo, quadro)                  só corpo a corpo: a ponta chega ao alcance da ficha. Aqui é disparo e não cabe
  c.depois(f)                                           f(a) mexe no que não é do corpo (arma solta, pano, cabelo)
  c.fazer().saida()                                     -> (T, R, S)

`segura=True` assenta na pose: é o contraste que faz o golpe estalar.
"""
import numpy as np
from comum import P
from forja.animacao import curva
from forja.atuacao import Cena
from forja.esqueleto import Esqueleto

INTENCAO = 'arremessa com o corpo todo, como quem atira uma bola de neve'
CRITERIOS = ['diferente do original: arremessa por trás do corpo, não empurra com a palma', 'no quadro do dano a mão está toda à frente', 'o golpe fica segurado antes de voltar']
MAO = dict(alto=((.22, .18, .20), (.14, -.32, .15)),            # três ideias, não três forças: a mão no preparo e na pose que fica
           lado=((.42, .16, -.04), (-.14, -.34, .08)), baixo=((.18, .34, -.24), (.10, -.22, .42)))
PARAMS = dict(jeito='alto', dano=8.5, segura=23)
RASCUNHOS = [dict(jeito=x) for x in MAO]

E = Esqueleto(P.novo(P.rel('principal', 'skl')))
CORPO = dict(quadril=['Root'])                 # a Annie não tem RootUpper
PE_E, PE_D = (.19, -.13), (-.14, .15)          # os pés dela parados (idle1 da Riot)


def fazer(base, ficha, jeito, dano, segura):
    q = dano if not ficha or ficha.get('dano') is None else ficha['dano'] + .5      # a mão mais rápida cai no quadro do dano
    antes, fica = MAO[jeito]
    c = Cena(E, base, corpo=CORPO, arrasto=.8, vida=.5, atraso={'cabeca': -1.4})   # negativo: a cabeça não se atrasa, fica presa no alvo
    # 1. PREPARO: já no quadro 0, porque o jogo mistura a entrada
    c.pose(0, quadril=(-.03, .02, .60), giro=(-2, -3, -22), coluna=(-4, -4, -20), olhar=(0, -1, .05), boca=2,
           mD=(.20, .10, .02), cD=(1, .6, .2), dD=30, mE=(.16, -.26, -.12), cE=(1, .3, -.4), dE=30)
    # 2. o fundo do preparo: peso no pé de trás, mão atrás do corpo
    c.pose(q - 3.5, quadril=(-.07, .07, .57), giro=(-8, -5, -38), coluna=(-14, -6, -34), olhar=(.05, -1, .10), boca=0,
           mD=antes, dD=45, mE=(.12, -.32, .02))
    # 3. GOLPE
    c.pose(q, quadril=(.05, -.08, .57), giro=(10, 4, 20), coluna=(16, 5, 24), olhar=(0, -1, .02), boca=24,
           mD=fica, dD=-6, mE=(.20, .04, -.28))
    # 4. passa do ponto: o tronco vai um pouco além
    c.pose(q + 3.5, quadril=(.06, -.10, .555), giro=(13, 5, 28), coluna=(20, 7, 30), boca=16, mE=(.22, .08, -.27))
    # 5. ACOMPANHAMENTO: a pose segurada, que o olho lê.
    c.pose(segura, True, quadril=(.05, -.09, .56), giro=(11, 4, 24), coluna=(17, 6, 25), boca=8, mE=(.21, .06, -.28))
    # volta à espera
    c.pose(45, True, quadril=(0, -.03, .62), giro=(2, 0, 0), coluna=(2, 0, 0), olhar=(0, -1, .02), boca=0,
           mD=(.10, .02, -.32), dD=14, mE=(.12, -.06, -.31), dE=24)
    c.pe('L', (5, PE_E), (q, (.18, -.24), {'arco': .05}), (28, (.18, -.24)), (38, PE_E, {'arco': .04}))   # o passo que carrega o golpe
    c.pe('R', (0, PE_D))                                                                                  # chave única = plantado
    c.impacto(q - .5, afunda=.02, treme=2)
    c.relogio(base)
    c.depois(lambda a: urso(a, base))
    c.depois(saia_e_cabelo)
    return c.fazer().saida()


def urso(a, base):
    """O urso não é filho da mão no esqueleto: vai colado como no clipe da Riot."""
    mao, u = E.id('L_Hand'), E.id('R_Teddy')
    riot = E.fk(*base)
    junto = np.linalg.inv(riot[:, mao]) @ riot[:, u]             # onde o urso fica em relação à mão, quadro a quadro
    a._aplicar(u, a.W[:, mao] @ junto @ np.linalg.inv(a.W[:, u]))


def saia_e_cabelo(a):
    """O que é solto chega depois: gira para onde o corpo ESTAVA alguns quadros antes."""
    g, t = a.rumo(), np.arange(a.n)
    atras = lambda q: np.interp(t - q, t, g) - g                 # quanto falta para alcançar o corpo
    coxa = curva(a.n, [(0, 10), (5, 12), (6.5, 74), (12, 74), (28, 66), (41, 8)])   # a coxa da frente sobe no passo: a saia sobe junto, ou a perna fura o pano
    a.girar('L_Skirt_F', (1, 0, 0), -coxa).girar('R_Skirt_F', (1, 0, 0), -.4 * coxa)
    for osso, q in (('L_Skirt_F', 2), ('R_Skirt_F', 2), ('L_Skirt_B', 3), ('R_Skirt_B', 3)):
        a.girar(osso, (0, 0, 1), .6 * atras(q))
    for osso, q in (('Hair', 2), ('L_Hair_Sideburn1', 2), ('R_Hair_Sideburn1', 2), ('L_Hair_Sideburn2', 3), ('R_Hair_Sideburn2', 3), ('Brasa', 4)):
        a.girar(osso, (0, 0, 1), .4 * atras(q))
