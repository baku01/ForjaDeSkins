# `Cena`, contato e submeshes

Abra ao escrever poses em código (`forja/atuacao.py`) ou tirar um membro de dentro do corpo.

## Clipe novo: escreva POSES, não curvas (`forja/atuacao.py`)
Alvo da mão interpolado em linha reta e tudo trocando de pose no mesmo quadro lê como amador. O que resolve:
```python
c = Cena(E, base, arrasto=.8)
c.pose(0,   quadril=(-.04,.22,1.0), giro=(-2,-4,-46), coluna=(0,-10,-30), mD=(.34,.26,.44), ...)   # já enrolado
c.pose(7.8, quadril=(.04,-.20,.79), giro=(26,4,24),   coluna=(30,8,16),   mD=(.12,-.66,.12))       # contato
c.pose(12.5, ...)                 # passa do ponto
c.pose(27, True, ...)             # True = assenta: pose segurada, deslizando pouco
c.pe('L', (4, (.24,-.14), {'alto':.16}), (7.6, (.34,-.70)), (32, (.34,-.70)), (44, PE_E))           # iguais = plantado
c.impacto(8.4, .05, 3.5); a = c.fazer()
```
Cada `pose` herda a anterior. Mãos partem do ombro, no referencial do PEITO (x fora, -y frente, z cima), então giram com o corpo.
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
