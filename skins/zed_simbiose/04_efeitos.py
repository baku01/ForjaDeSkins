"""Efeitos: cada golpe com a SUA imagem, e gosma que amassa e estica.

Básico = respingo curto (a garra tem de aparecer). E = corte que espirra. Q = a estaca que brota do alvo. R = a mesma, vermelha e maior, dentro da gaiola de tendões.
A hora de nascer é a recebida. O anel do E termina em 291, onde termina a malha da Riot no estouro (o recebido ia a 310).
Para comparar tamanhos: `./f vfx NOME ... --largura 900`. Sem isso cada efeito sai num zoom diferente."""
import numpy as np
from comum import P, BASE
from forja import efeitos as ef, formatos as fm, vfx
from forja.formatos import H, campo, valor
from forja.vfx import F32, V3, V4, val, SINAL, Campo

REL = 'data/characters/zed/zed_multi_skins_skin13_skins_skin24_skins_skin25_skins_skin26_skins_skin27_skins_skin28_skins_skin29.bin'
b = fm.ler_bin(BASE / REL)
feito = []

# (tempo, (largura, altura, fundo)): chega esticado, achata no choque, passa do ponto e assenta
RESPINGO = [(0, (.45, 1.25, 1)), (.14, (1.28, .74, 1)), (.36, (.92, 1.12, 1)), (.6, (1.04, .98, 1)), (1, (1.1, .9, 1))]
VARRE = [(0, (.55, 1.6, .55)), (.16, (.98, .72, .98)), (.3, (1, 1.16, 1)), (.5, (1, .92, 1)), (1, (1, .7, 1))]
ERGUE = [(0, (1.25, .3, 1.25)), (.16, (.86, 1.22, .86)), (.32, (1.08, .92, 1.08)), (.5, (1, 1, 1)), (1, (1, .9, 1))]


def poe(em, novo):
    """Troca (ou acrescenta) um campo do emissor."""
    em.dado[:] = [x for x in em.dado if x.hash != novo.hash] + [novo]


def muda(sistema, camada, vida=None, tam=None, cresce=None):
    """Só nos sistemas que TERMINAM com esse nome e nas camadas desse nome (ou nome_Luz, que anda junto)."""
    n = 0
    for s, em in ef.emissores(b, sistema):
        if not s.lower().endswith(sistema.lower()) or valor(em, 'emitterName') not in (camada, camada + '_Luz'):
            continue
        if vida: poe(em, val('particleLifetime', F32, vida))
        if tam: poe(em, val('birthScale0', V3, tam))
        if cresce:
            poe(em, val('scale0', V3, None, cresce))
            u = campo(em, 'isUniformScale')
            if u is not None: u.dado = 0                   # escala por eixo: sem isto o achatar não aparece
        n += 1
    assert n, (sistema, camada)
    feito.append(f'{sistema}/{camada} {n}')


def tira(sistema, *camadas):
    for s in ef.sistemas(b, sistema):
        if not (valor(s, 'particleName') or '').lower().endswith(sistema.lower()): continue
        L = campo(s, 'complexEmitterDefinitionData')
        antes = len(L.dado)
        L.dado[:] = [e for e in L.dado if valor(e, 'emitterName') not in camadas]
        assert 0 < len(L.dado) < antes, (sistema, camadas)
        feito.append(f'{sistema} -{antes - len(L.dado)}')


def rasgo(sistema, vida, tam, giro=0, espera=0., viva=False, fica='BA_Cas_3'):
    """Três garras abertas no alvo (a malha do ataque 3), centradas nele. Claras e finas: leem bem e não tapam a mão que bate."""
    r = []
    for s, e in ef.emissores(fm.ler_bin(BASE / REL), fica):
        n = valor(e, 'emitterName') or ''
        if not n.startswith('Garras'): continue
        campo(e, 'emitterName').dado = n.replace('Garras', f'Rasgo{giro % 360}')
        if viva: campo(e, 'texture').dado = campo(e, 'texture').dado.replace('Simbionte_pele.tex', 'Simbionte_pele_viva.tex')
        a = np.radians(giro); c = np.array([-21., 122., 102.]) * tam      # o meio da malha, que o giro leva junto
        c = np.array([c[0] * np.cos(a) + c[2] * np.sin(a), c[1], -c[0] * np.sin(a) + c[2] * np.cos(a)])
        for x in (val('particleLifetime', F32, vida), val('birthScale0', V3, (tam,) * 3), val('EmitterPosition', V3, -c), val('birthRotation0', V3, (0, giro, 0))): poe(e, x)
        poe(e, val('scale0', V3, None, [(0, (.8, 1, .7)), (.18, (.86, 1, 1.16)), (.4, (1.1, 1, .95)), (1, (1, 1, 1))]))      # estica no corte, assenta
        if espera: poe(e, Campo(H('timeBeforeFirstEmission'), F32, float(espera)))
        r.append(e)
    assert len(r) == 2
    for s in ef.sistemas(b, sistema):
        if (valor(s, 'particleName') or '').lower().endswith(sistema.lower()):
            campo(s, 'complexEmitterDefinitionData').dado.extend(r); feito.append(f'{sistema} rasgo {giro}')


# --- ataque básico: o nó de tentáculos tapava a garra e o braço do quadro 9 ao 15
tira('BA_tar', 'Morde', 'Morde_Luz', 'Aura')
rasgo('BA_tar', .25, .64, 28)
muda('BA_tar', 'Respingo', vida=.17, tam=(84, 84, 84), cresce=RESPINGO)      # sai em 5 quadros: a mão reaparece no 11
muda('BA_tar', 'Gotas', vida=.4)
muda('BA_tar', 'Clarao', vida=.13, tam=(165, 165, 165))          # a matéria é escura: quem diz "acertou" é a luz, e cedo
for k in '1234':
    muda(f'BA_cas_{k}', 'Garras', vida=.28)
muda('BA_cas_2', 'Garras', tam=(-1.2, 1.2, 1.2))                  # a Riot espelha este corte; a recebida varria para o lado errado
# --- E: corte deitado que espirra, sem repetir a mordida
tira('E_tar', 'Morde', 'Morde_Luz')
rasgo('E_tar', .38, .95, -66)                                  # um só, largo e deitado, como a varrida
muda('E_tar', 'Respingo', vida=.36, tam=(125, 125, 125), cresce=RESPINGO)
muda('E_tar', 'Clarao', vida=.24, tam=(210, 210, 210))
muda('E_tar', 'Aura', vida=.32)                                 # não sobra luz depois da gosma
muda('E_cas', 'Varre', vida=.42, tam=(.94, 1, .94), cresce=VARRE)
for x in ('Borda', 'Borda_Corpo'):
    muda('E_cas', x, vida=.48, tam=(.94, 1, .94), cresce=[(0, (.86, 1.5, .86)), (.06, (1, .8, 1)), (.16, (1, 1.1, 1)), (1, (1, 1, 1))])   # 310 -> 291, e o raio inteiro
muda('E_cas', 'Aro', tam=(280, 280, 280), cresce=[(0, (.86,) * 3), (.06, (1,) * 3), (1, (1,) * 3)])                              # já no quadro 1: o dano é na hora
ef.ganho(b, 'E_cas', 1.8, texturas=('simbionte_aro', 'simbionte_luz'))
muda('E_cas', 'Poca', vida=.45, tam=(165, 165, 165))
muda('E_cas', 'Clarao', vida=.32, tam=(420, 420, 420))
for s, e in ef.emissores(b, 'E_cas'):                            # o redemoinho é chão: com o brilho do corpo, ele se confundia com os tentáculos
    if valor(e, 'emitterName') == 'Varre': poe(e, val('color', V4, (.16, .17, .24, .7)))
    if valor(e, 'emitterName') == 'Varre_Luz':
        for c in ef.cores(campo(e, 'color')): c[:3] = [x * .22 for x in c[:3]]
# --- Q
muda('Q_tar', 'Aura', vida=.4)
muda('Q_tar', 'Clarao', vida=.24, tam=(230, 230, 230))
# --- W: o casulo brota achatado e passa do ponto
muda('W_tar', 'Ergue', tam=(.8, .8, .8), cresce=ERGUE)            # a chegada da sombra lia 3x mais que a da Riot
muda('W_tar', 'Clarao', vida=.15, tam=(130,) * 3)
muda('W_tar', 'Aura', vida=.4, tam=(150,) * 3)
muda('W_tar', 'Poca', vida=.5, tam=(120,) * 3)
muda('W_tar', 'Respingo', vida=.35, tam=(110,) * 3)
# --- a bocarra saiu de tudo: dois maxilares chapados soltos no ar liam como dentadura ("essa boca de ult tá muito estranha")
tira('Q_Tar_Double', 'Maxila', 'Queixo')
muda('Q_Tar_Double', 'Clarao', vida=.24, tam=(165, 165, 165))
# --- passiva: a execução. Um rasgo vermelho, maior que o do ataque
tira('passive_proc_tar', 'Morde', 'Morde_Luz', 'Maxila', 'Queixo')
rasgo('passive_proc_tar', .4, 1.0, 34, viva=True)
muda('passive_proc_tar', 'Poca', vida=.5)
muda('passive_proc_tar', 'Clarao', vida=.17, tam=(190, 190, 190))
# --- R: cada corte era uma mancha escura. Vira a varrida de garras, em vermelho, no lugar do corte da Riot
garra = [e for s, e in ef.emissores(fm.ler_bin(BASE / REL), 'BA_cas_1') if (valor(e, 'emitterName') or '').startswith('Garras')]
for s in ef.sistemas(b, 'R__Child_Slashes'):
    for e in garra:
        t = campo(e, 'texture')
        t.dado = t.dado.replace('Simbionte_pele.tex', 'Simbionte_pele_viva.tex')
        for x in (val('particleLifetime', F32, .4), val('birthScale0', V3, (1.3, 1, 1)), val('EmitterPosition', V3, (0, 0, -150))): poe(e, x)
    campo(s, 'complexEmitterDefinitionData').dado.extend(garra)
    feito.append(f'R__Child_Slashes +{len(garra)}')
muda('R__Child_Slashes', 'Respingo', vida=.3, tam=(52, 52, 52), cresce=RESPINGO)
# --- estouro do R: a mesma construção da Dizimador, camada por camada e nos mesmos tempos, em matéria de simbionte:
#   lâmina vertical de miolo branco -> estaca trançada que brota do chão   |  dois anéis cruzados a 30 graus -> dois tendões no mesmo raio
#   esfera -> coroa líquida que abre   |  respingo espinhado, disco escuro e clarão no auge (0,1 s)
# Sem rasgo de garra: a ultimate não pode parecer o ataque básico (guia de VFX da Riot).
PASTA = 'assets/characters/zed/skins/skin13/particles/'
JOGO = 'ASSETS/Characters/Zed/Skins/Skin13/Particles/'


def estaca():
    """Três tendões trançados: agulha no alto, bojo a um terço, ponta no chão; e quatro farpas curvas no bojo (a silhueta da lâmina da Riot)."""
    def tendao(k):
        q = np.linspace(0, 1, 34); y = -12 + 600 * q ** 1.12
        r = 30 * np.interp(q, [0, .22, .5, 1], [.25, 1, .62, .02]); a = 2 * np.pi * (k / 3 + 1.35 * q)
        return vfx.tubo(np.stack([r * np.cos(a), y, r * np.sin(a)], 1), [(0, 8), (.2, 36), (.45, 25), (.8, 9), (1, .5)], 34, 9)

    def farpa(k):
        q = np.linspace(0, 1, 16); a = 2 * np.pi * (k + .5) / 4 + .5 * q
        r = 14 + 112 * np.sin(q * np.pi * .62) ; y = 46 + 70 * q + 175 * q ** 2.6
        return vfx.tubo(np.stack([r * np.cos(a), y, r * np.sin(a)], 1), [(0, 17), (.35, 19), (.7, 11), (1, .4)], 18, 8)
    return vfx.juntar(*[tendao(k) for k in range(3)], *[farpa(k) for k in range(4)])


def laco():
    """Um tendão que dá volta e meia e morre em ponta: o lugar do anel de luz da Riot, com grossura."""
    q = np.linspace(0, 1, 60); a = 2 * np.pi * 1.32 * q; r = 104 + 13 * np.sin(3 * a) * .5 - 16 * (q - .5)
    return vfx.tubo(np.stack([r * np.cos(a), 22 * (q - .5) + 5 * np.sin(2.3 * a), r * np.sin(a)], 1), [(0, .4), (.2, 6), (.5, 10.5), (.8, 6), (1, .4)], 64, 8)


fm.gravar_scb(P.saida(PASTA + 'simbionte_estaca.scb'), *estaca())
fm.gravar_scb(P.saida(PASTA + 'simbionte_laco.scb'), *laco())


def crescente():
    """Garra em foice: sai do centro, sobe, varre 75 graus e morre em agulha (a forma dos cortes da Riot, com volume)."""
    q = np.linspace(0, 1, 34); a = np.radians(78) * q ** 1.25; r = 12 + 205 * q ** .85
    return vfx.tubo(np.stack([r * np.sin(a), 62 * np.sin(np.pi * q * .9), r * np.cos(a)], 1), [(0, .5), (.18, 11), (.45, 25), (.72, 15), (1, .3)], 36, 8, .55)


def fuso(meio, raio, curva=0., onda=0.):
    """Garra dupla que passa pelo centro e morre em agulha nas duas pontas."""
    q = np.linspace(-1, 1, 41)
    return vfx.tubo(np.stack([curva * np.sin(np.pi * q * .8) * abs(q), onda * (1 - q * q), meio * q], 1), [(0, .3), (.2, raio * .5), (.42, raio), (.58, raio), (.8, raio * .5), (1, .3)], 44, 8, .7)


fm.gravar_scb(P.saida(PASTA + 'simbionte_cruz.scb'), *fuso(135, 27, 0, 14))
fm.gravar_scb(P.saida(PASTA + 'simbionte_corte.scb'), *crescente())


def miolo(sistema, de, nome, vida, cores, tam=None, espera=None):
    """Camada curta de luz clara sobre a malha `de`: o miolo branco que diz ao olho onde é o golpe."""
    for s in ef.sistemas(b, sistema):
        L = campo(s, 'complexEmitterDefinitionData').dado
        for e in ef.emissores(fm.ler_bin(BASE / REL), de[0]):
            e = e[1]
            if valor(e, 'emitterName') != de[1]: continue
            campo(e, 'emitterName').dado = nome
            poe(e, val('color', V4, None, cores)); poe(e, val('particleLifetime', F32, vida))
            if tam: poe(e, val('birthScale0', V3, tam))
            if espera: poe(e, Campo(H('timeBeforeFirstEmission'), F32, float(espera)))
            L.append(e); break
    feito.append(f'{sistema} {nome}')


def malha(de, sistema, nome, arquivo, vida, tam, cresce, pos=(0, 0, 0), giro=(0, 0, 0), luz=1., espera=0.):
    """Um par corpo + brilho com malha própria, a partir do par `de` de outro sistema."""
    for s, e in list(ef.emissores(fm.ler_bin(BASE / REL), de[0])):
        n = valor(e, 'emitterName') or ''
        if n not in (de[1], de[1] + '_Luz'): continue
        campo(e, 'emitterName').dado = n.replace(de[1], nome)
        for x in fm.percorrer(e):
            if x.hash == H('mSimpleMeshName'): x.dado = JOGO + arquivo
        if n == de[1]: campo(e, 'texture').dado = JOGO + 'Simbionte_pele.tex'          # a matéria é a do corpo; o vermelho da ultimate fica só na luz
        for x in (val('birthScale0', V3, tam), val('scale0', V3, None, cresce), val('particleLifetime', F32, vida), val('EmitterPosition', V3, pos), val('birthRotation0', V3, giro)): poe(e, x)
        if espera: poe(e, Campo(H('timeBeforeFirstEmission'), F32, float(espera)))
        u = campo(e, 'isUniformScale')
        if u is not None: u.dado = 0
        if n == de[1] and isinstance(luz, tuple):                 # escurece o brilho azul pintado: senão azul + vermelho dá rosa de vidro
            poe(e, val('color', V4, (.62, .42, .56, 1)))
        if n != de[1]:
            for c in ef.cores(campo(e, 'color')): c[:3] = [min(2., x * l) for x, l in zip(c[:3], luz if isinstance(luz, tuple) else (luz,) * 3)]
        for s2 in ef.sistemas(b, sistema): campo(s2, 'complexEmitterDefinitionData').dado.append(e)
        feito.append(f'{sistema} {n.replace(de[1], nome)}')


BROTA = [(0, (1.35, .12, 1.35)), (.13, (.8, 1.3, .8)), (.25, (1.14, .9, 1.14)), (.4, (.98, 1.04, .98)), (1, (.8, .96, .8))]
ANEL = [(0, (.05, 1, .05)), (.1, (1, 1, 1)), (.3, (1.08, .8, 1.08)), (1, (1.3, .2, 1.3))]          # a curva do anel da Riot
ABRE = [(0, (.45, .3, .45)), (.18, (1.1, 1.15, 1.1)), (.4, (1.3, .8, 1.3)), (1, (1.45, .5, 1.45))]
tira('R_Tar_pop_Kill', 'Empala', 'Empala_Luz', 'Maxila', 'Queixo')
tira('R_Tar_pop_noKill', 'Empala', 'Empala_Luz')
BRASA = (5., .55, .6)                                          # fio de luz da ultimate; o corpo do tendão continua azul-escuro
QUENTE = [(0, (4, 3.7, 3.5, 1)), (.4, (3.6, 2.8, 2.6, 1)), (.7, (2, .5, .4, .8)), (1, (.4, .02, .04, 0))]
for x, k, luz in (('R_Tar_pop_noKill', .78, 260), ('R_Tar_pop_Kill', 1.05, 340)):
    malha(('R_cas', 'Ergue'), x, 'Estaca', 'Simbionte_estaca.scb', .72, (k, k, k), BROTA, luz=BRASA)
    malha(('R_cas', 'Ergue'), x, 'Coroa', 'Simbionte_coroa.scb', .5, (.8 * k,) * 3, ABRE, luz=BRASA)
    for i, g in enumerate((-30, 30)):
        malha(('R_cas', 'Ergue'), x, f'Tendao{i}', 'Simbionte_laco.scb', .55, (1.45 * k,) * 3, ANEL, (0, 100, 0), (g, -90, -21), BRASA)
    muda(x, 'Clarao', vida=.3, tam=(luz * .42, luz * 1.15, 1), cresce=[(0, (.5, .3, 1)), (.3, (1, 1.15, 1)), (1, (.7, 1.25, 1))])       # miolo vertical, como a lâmina
    miolo(x, ('R_cas', 'Clarao'), 'Miolo', .34, QUENTE, ((74 if 'no' in x else 112) * k, 430 * k, 1))
    muda(x, 'Miolo', cresce=[(0, (.6, .2, 1)), (.3, (1, 1, 1)), (1, (.12, 1.3, 1))])
    muda(x, 'Poca', vida=.5 if 'no' in x else .56)              # a poça sobrava no chão depois do estouro; a da Riot já sumiu em 0,6 s
    muda(x, 'Aura', vida=.4 if 'no' in x else .5)
    muda(x, 'Gotas', vida=.42)                                   # lasca preta no chão depois do golpe lia como sujeira
# Q: a Riot usa no Q a mesma lâmina do R, menor e sem a esfera. Aqui, a mesma estaca, azul, sem a gaiola. As quatro pétalas liam como flor
FRIO = [(0, (3, 3.8, 4.2, 1)), (.4, (2.2, 3, 3.6, 1)), (.7, (.4, 1, 2, .8)), (1, (.02, .08, .4, 0))]
for x, k in (('Q_tar', .66), ('Q_Tar_Double', .56)):
    tira(x, 'Morde', 'Morde_Luz')
    malha(('W_tar', 'Ergue'), x, 'Estaca', 'Simbionte_estaca.scb', .46, (k, k, k), BROTA, luz=1.6)
    miolo(x, ('W_tar', 'Clarao'), 'Miolo', .4, FRIO, (84 * k, 410 * k, 1))
    muda(x, 'Miolo', cresce=[(0, (.6, .2, 1)), (.3, (1, 1, 1)), (1, (.12, 1.3, 1))])
    muda(x, 'Clarao', vida=.16)
    muda(x, 'Gotas', vida=.4)
# o segundo acerto tem de se distinguir do primeiro (na Riot, ouro x ciano): ganha um laço em volta
malha(('W_tar', 'Ergue'), 'Q_Tar_Double', 'Volta', 'Simbionte_laco.scb', .42, (.8,) * 3, ANEL, (0, 70, 0), (0, 0, 0), 3.)
# conjuração: a da Riot é quase invisível (três anéis que abrem no pé). A coroa vermelha competia com o golpe
tira('R_cas', 'Ergue', 'Ergue_Luz', 'Gotas', 'Aura')
for i, (g, k) in enumerate(((0, .8), (140, .58))):
    malha(('R_cas', 'Ergue'), 'R_cas', f'Volta{i}', 'Simbionte_laco.scb', .5, (k,) * 3, [(0, (.3, 1, .3)), (.3, (1.05, 1.2, 1.05)), (1, (1.3, .4, 1.3))], (0, 14 + 34 * i, 0), (0, g, 0), .5)
muda('R_cas', 'Poca', vida=.28, tam=(110,) * 3)
muda('R_cas', 'Respingo', vida=.3, tam=(95,) * 3)
muda('R_cas', 'Clarao', vida=.15, tam=(110,) * 3)
# cortes da sombra no alvo: os da Riot saem do centro e abrem o dobro; e o chão ficava com um disco preto no fim
# Oito foices que varrem para o mesmo lado, uma depois da outra, cada uma com o seu brilho (no recebido corpo e brilho sorteavam giros
# diferentes e viravam fios soltos). As garras-filhas da sombra continuam saindo de duas delas.
filhas = next(campo(e, 'childParticleSetDefinition') for s, e in ef.emissores(b, 'R_tar_Impact') if valor(e, 'emitterName') == 'Chicote')
assert filhas is not None
tira('R_tar_Impact', 'Chicote', 'Chicote_Luz')
for i in range(8):
    malha(('R_cas', 'Ergue'), 'R_tar_Impact', f'Corte{i}', 'Simbionte_corte.scb', .4, ((.82, 1.08, .94)[i % 3],) * 3, [(0, (.55, .6, .55)), (.2, (1.1, 1.1, 1.1)), (1, (1.02, .7, 1.02))],
          (0, 55 + 14 * (i % 3), 0), (0, 40 + 137.5 * i, 0), (6., 1.1, 1.), .01 + .052 * i)
for s, e in ef.emissores(b, 'R_tar_Impact'):
    if valor(e, 'emitterName') in ('Corte1', 'Corte4'): poe(e, filhas)
muda('R_tar_Impact', 'Poca', vida=.5)
muda('R_tar_Impact', 'Gotas', vida=.45)
# a marca é o relógio da ultimate. Na Riot: aro -> carga -> X que acende até o estouro. O emblema ficava parado, chapado, 1,1 s.
# Agora um laço se fecha em volta e duas garras em volume cruzam o alvo e acendem.
tira('R_tar_TargetMarker', 'Marca')                              # o emblema branco era a imagem chapada; ele continua no peito do personagem
muda('R_tar_TargetMarker', 'Teia', tam=(135,) * 3)
muda('R_tar_TargetMarker', 'Brotos', tam=(1.1, 1.3, 1.1))
malha(('R_cas', 'Ergue'), 'R_tar_TargetMarker', 'Cerco', 'Simbionte_laco.scb', 1.75, (1, 1, 1), [(0, (.4, 1, .4)), (.08, (1.3, 1.2, 1.3)), (.2, (1.15, 1, 1.15)), (.85, (.72, 1.2, .72)), (1, (.3, 1, .3))], (0, 60, 0), (0, 0, 0), BRASA)
for i, g in enumerate((-45, 45)):
    malha(('R_cas', 'Ergue'), 'R_tar_TargetMarker', f'Cruz{i}', 'Simbionte_cruz.scb', 1.75, (1.25, 1.1, 1.05), [(0, (.5, 1, .1)), (.1, (1.25, 1.2, 1.15)), (.2, (.95, 1, .96)), (.8, (1.1, 1.1, 1.06)), (.9, (1.4, 1.3, 1.12)), (1, (.4, .6, 1.2))], (0, 110, 0), (0, g, 0), (9., 3.2, 2.6), .42 + .06 * i)
for s, e in ef.emissores(b, 'R_tar_TargetMarker'):               # o X da Riot fica parado: a coroa de onde a camada veio gira sozinha
    if (valor(e, 'emitterName') or '').startswith('Cruz'):
        e.dado[:] = [x for x in e.dado if x.hash not in (H('rotation0'), H('birthRotationalVelocity0'))]
        if not valor(e, 'emitterName').endswith('_Luz'): poe(e, val('color', V4, (1.5, .75, .85, 1)))
miolo('R_tar_TargetMarker', ('R_cas', 'Clarao'), 'Carga', 1.3, [(0, (.3, .02, .03, 0)), (.25, (2, .25, .22, 1)), (.75, (4, 2.2, 1.9, 1)), (1, (1, .05, .06, 0))], (185, 185, 1), .45)
muda('R_tar_TargetMarker', 'Carga', cresce=[(0, (.5, .5, 1)), (.4, (.8, .8, 1)), (.8, (1.15, 1.15, 1)), (1, (.4, .4, 1))])
for s, e in ef.emissores(b, 'BA_tar'):                          # o rasgo é luz, a garra é matéria: mais claro, para não se confundirem
    if valor(e, 'emitterName') == 'Rasgo28_Luz':
        for c in ef.cores(campo(e, 'color')): c[:3] = [min(1.6, x * 2.6) for x in c[:3]]
# --- troca de lugar com a sombra: anel permanente no raio da Riot (68), fino e discreto
for x in ('W_cloneswap_buf', 'R_cloneswap_buf'):
    muda(x, 'Anel', tam=(.22, .5, .22))
    ef.ganho(b, x, .7, alfa=.5)

fm.gravar_bin(P.saida(REL), b)
print('efeitos:', '; '.join(feito))
