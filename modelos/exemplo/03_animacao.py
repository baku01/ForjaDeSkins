"""Exemplo: um ataque novo da Annie, escrito à mão em cinco poses.

Ideia do clipe, numa frase: ela puxa o braço para trás como quem segura uma bola de neve e arremessa com o corpo todo.
"""
import numpy as np
from comum import P
from forja import formatos as fm
from forja.animacao import curva
from forja.atuacao import Cena
from forja.esqueleto import Esqueleto

E = Esqueleto(P.novo(P.rel('principal', 'skl')))
CORPO = dict(quadril=['Root'])                 # a Annie não tem RootUpper: a bacia dela é o próprio Root
PE_E, PE_D = (.19, -.13), (-.14, .15)          # onde os pés dela ficam parados (lido do idle1 da Riot)


def ataque(base):
    c = Cena(E, base, corpo=CORPO, arrasto=.8, vida=.5, atraso={'cabeca': -1.4})   # negativo: a cabeça não se atrasa, fica presa no alvo
    # 1. PREPARO: já no quadro 0, porque o jogo mistura a entrada
    c.pose(0, quadril=(-.03, .02, .60), giro=(-2, -3, -22), coluna=(-4, -4, -20), olhar=(0, -1, .05), boca=2,
           mD=(.20, .10, .02), cD=(1, .6, .2), dD=30, mE=(.16, -.26, -.12), cE=(1, .3, -.4), dE=30)
    # 2. o fundo do preparo: peso no pé de trás, mão alta e atrás da cabeça
    c.pose(5, quadril=(-.07, .07, .57), giro=(-8, -5, -38), coluna=(-14, -6, -34), olhar=(.05, -1, .10), boca=0,
           mD=(.22, .18, .20), dD=45, mE=(.12, -.32, .02))
    # 3. GOLPE: a mão mais rápida fica no quadro 8, o mesmo do original
    c.pose(8.5, quadril=(.05, -.08, .57), giro=(10, 4, 20), coluna=(16, 5, 24), olhar=(0, -1, .02), boca=24,
           mD=(.15, -.33, .18), dD=-6, mE=(.20, .04, -.28))
    # 4. passa do ponto: a mão cruza e desce um pouco
    c.pose(12, quadril=(.06, -.10, .555), giro=(13, 5, 28), coluna=(20, 7, 30), boca=16,
           mD=(.13, -.34, .12), mE=(.22, .08, -.27))
    # 5. ACOMPANHAMENTO: a pose segurada, que o olho lê. Mão à frente: o peito está inclinado, então "à frente" pede z para cima
    c.pose(23, True, quadril=(.05, -.09, .56), giro=(11, 4, 24), coluna=(17, 6, 25), boca=8, mD=(.14, -.31, .15), mE=(.21, .06, -.28))
    # volta à espera
    c.pose(45, True, quadril=(0, -.03, .62), giro=(2, 0, 0), coluna=(2, 0, 0), olhar=(0, -1, .02), boca=0,
           mD=(.10, .02, -.32), dD=14, mE=(.12, -.06, -.31), dE=24)
    c.pe('L', (5, PE_E), (8.5, (.18, -.24), {'arco': .05}), (28, (.18, -.24)), (38, PE_E, {'arco': .04}))   # o passo que carrega o golpe
    c.pe('R', (0, PE_D))                                                                                  # chave única = plantado
    c.impacto(8, afunda=.02, treme=2)
    c.depois(lambda a: urso(a, base))
    c.depois(saia_e_cabelo)
    return c


def urso(a, base):
    """O urso não é filho da mão no esqueleto: sem isto ele ficaria parado no ar. Vai colado como no clipe da Riot."""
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


rel = P.anims()[P.nome_anim('attack1')]
T, R, S, fps, _ = fm.ler_anm(P.orig(rel), E.sk)                  # do original vêm a duração, a escala e os ossos que não tocamos
a = ataque((T, R, S)).fazer()
fm.gravar_anm(P.saida(rel), *a.saida(), E.sk, fps)
print('attack1 novo:', a.n, 'quadros; membro além do alcance:', a.fora or 'nenhum')
