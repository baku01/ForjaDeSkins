# `Cena`, contato e submeshes

Abra ao escrever poses (`forja/atuacao.py`) ou tirar um membro de dentro do corpo.

## Golpe novo: o caminho padrão
Rodado sem mudar uma letra com arma presa à mão e com arma solta; a ponta chega e o pano balança. Troque só as poses.
```python
from comum import P
from forja.atuacao import Cena
from forja.esqueleto import Esqueleto
from forja.qualidade import soltas
from forja.tecido import balancar

INTENCAO = 'a lâmina chega ao alvo com o corpo inteiro atrás dela'
CRITERIOS = ['no dano a ponta está à frente', 'diferente do original: a lâmina para no alvo, não passa para o lado']
ARMAR = dict(fora=dict(giro=(2, -4, -48), coluna=(-6, -4, -42), mD=(.40, .28, .10)),
             alto=dict(giro=(-4, 0, -14), coluna=(-16, 0, -14), mD=(.12, .10, .62)),
             recuo=dict(giro=(6, 0, -60), coluna=(8, 0, -34), mD=(.30, .42, -.25)))
PARAMS = dict(armar='fora')
RASCUNHOS = [dict(armar=x) for x in ARMAR]                   # três ideias, não três forças
E = Esqueleto(P.novo(P.rel('principal', 'skl')))


def fazer(base, ficha, armar):
    q, bate = (ficha or {}).get('dano'), (ficha or {}).get('bate')
    q = 10 if q is None else q                              # a ficha não sabe? ache o quadro no original e troque o 10
    espera = dict(quadril=(0, .04, 1.17), giro=(4, 0, -20), coluna=(4, 0, -14), mD=(.40, -.05, -.30), mE=(.15, -.32, -.20), dD=70, dE=60)
    c = Cena(E, base, arrasto=.8, vida=.4)
    c.pose(0, **espera)
    c.pose(q - 2.5, True, quadril=(-.10, .16, 1.05), mE=(.10, -.42, -.05), **ARMAR[armar])
    c.pose(q, quadril=(.08, -.58, 1.03), giro=(16, 4, 24), coluna=(16, 4, 30), mD=(-.02, -.56, .02), mE=(.30, .10, -.30))   # bate
    c.pose(q + 3, True, quadril=(.10, -.61, 1.0), giro=(20, 5, 38), coluna=(18, 5, 38), mD=(-.22, -.46, -.14))   # passa do ponto
    c.pose(q + 15, True, giro=(17, 4, 34), coluna=(15, 4, 34))   # fica
    c.pose(q + 27, True, **espera)
    c.pe('L', (0, (.18, -.15)), (q - 5, (.18, -.15)), (q, (.18, -.72), {'arco': .08}), (q + 15, (.18, -.72)), (q + 25, (.18, -.15), {'arco': .06}))
    c.pe('R', (0, (-.21, .22)))                             # iguais ou única = plantado
    c.impacto(q, afunda=.03, treme=2.5)
    c.relogio(base, q, q)                                   # suas poses, o ritmo da Riot
    if bate and bate['mao']:                                # arma solta: vai para a mão
        c.prender(bate['peca'], bate['mao'], bate['quadro'])
    if bate:                                                # sem isto, confira o alcance na imagem
        c.acertar(bate['osso'], bate['ponta'], (bate['lado'], -bate['alcance'], bate['altura']), q, ate=q + 15)   # `ate`: enquanto a pose fica
    return balancar(E, c.fazer().saida(), base, soltas(E))  # pano, cabelo, cauda: a forma da Riot, o balanço do SEU corpo
```
- `acertar` serve ao que sai do braço. Disparo, chute e cabeçada: só poses e `relogio`. Quem bate é a mão esquerda? Espelhe as poses. O erro de osso que falta diz o `corpo=` a passar.
- Pano que atravessa a perna: `capsulas`, em `pano.md`. Corrente de 1 ou 2 ossos fica de fora.
- Cada `pose` herda a anterior. Mãos partem do ombro, no referencial do PEITO (x fora, -y frente, z cima), então giram com o corpo.
- `Cena(..., atraso={'cabeca': 1, 'bracoD': 2, 'bracoE': 0, 'coluna': 0})`: quadros a mais por parte, contra o "tudo mexe e para junto". Cabeça com mais de ~1,5 num golpe rápido some da câmera do jogo.

A `Cena` dá arco (interpola rotação), arrasto (quadril, coluna, ombro, cotovelo, punho, dedos), calcanhar que sobe sozinho, impacto e vida.

## Comparar com a Riot
`./f folha NOME attack1:0,4,8,12,20 --contra --vistas todas`: por vista, a Riot em cima e a nossa embaixo, nos mesmos quadros (frente, costas, lado, direita, cima, jogo).
Procure: linha de ação, assimetria dos braços, altura do quadril, quadro da batida, peso no pé certo. Uma vista só esconde membro dentro do corpo.

## Submeshes por evento
Risada, dança, recall e morte podem trocar o corpo por outro. `grafo.trocar_submesh(b, {'Body_MAT': 'Suit_MAT'})`; `None` some com a peça.
`grafo.mostrar` cria o evento num clipe que não tem. Armadura que se abre: skill `modelar-malha-e-pesos`, `casca`.

## Contato: tirar um membro de dentro do corpo (`forja/contato.py`)
`afastar` gira as juntas do próprio membro e suaviza no tempo; `encolher` recolhe peça mole (língua) onde girar não basta; `pisar` sobe o pé que passou do chão, com o joelho cedendo, e deixa a perna como veio enquanto o corpo inteiro está embaixo dele (nascer, sumir no R).
Ao misturar um golpe com o parado, o quadril desce e leva junto o pé que já estava no chão: guarde a altura do calcanhar e da ponta de antes e não deixe nenhum dos dois descer mais.
Peça que cresce (espinho, lâmina, garra) sai de dentro do corpo: com a escala perto de zero o osso fica no eixo do membro e vai para o lugar enquanto ela aumenta. Crescendo já no lugar, ela aparece solta no ar.
Ordem: pés → braços → língua → tentáculos → fios. Serve para o resto de 1 a 5 cm; mais que isso, mude a pose.

## Conferir
`conferir` acusa osso que gira demais num quadro. Causas: joelho sem direção (perna reta), olhar vertical, cadeia sem `limite`. Golpe rápido também acusa: olhe os quadros vizinhos.
