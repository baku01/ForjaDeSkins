# Números de um golpe e de um corpo

Pistas para achar a causa depois de olhar a imagem. O clipe manda: se a `ficha` dele discordar, vale ela. Nenhum número aprova sozinho.

## Golpe
33 golpes de 18 campeões, do 10º ao 90º percentil:

| | 10 % | metade | 90 % | Se falhar |
|---|---|---|---|---|
| batida (quadro) | 7 | 9 | 13 | mova a pose do contato, nunca o dano |
| antecipação (quadros antes de estalar) | 5 | 8 | 10 | comece já enrolado no quadro 0 |
| corte (quadros) | 1 | 2 | 4 | aproxime as poses: antes do contato não há meio-termo |

Também ajudam, calibrados nos golpes de um campeão só: segurar a pose 5 quadros ou mais (`c.pose(q, True, ...)`), mudar 50° ou mais entre preparo e golpe, e 1 a 8 quadros de atraso entre quadril e mão. Atraso 0 lê como tudo caindo junto: crie uma pose em que o quadril já foi e a mão ainda não. Canalização pode ficar fora.

## Parado e corrida
- O quadril sobe e desce na corrida 7, 9 e 15 % da altura (10 %, metade, 90 %).
- Olhar na corrida: −19, −4 e 4° para cima. Não deixe olhar para o chão. Rosto a mais de ~62° da câmera só mostra o crânio.
- **Altura na tela:** compare a cabeça média com a da skin padrão. Pose baixa encolhe o personagem para quem joga.

## O que consertou cada defeito
| Defeito | Conserto que funcionou |
|---|---|
| cabeça, mãos e pés não andam em relação ao quadril | mais torção e passo, `exagerar`. Girar o boneco inteiro não conta |
| tentáculo se mexe por conta própria | corte a ondulação própria: é ruído |
| platô morno no golpe | `ritmar` leva o preparo para o começo; segure a pose depois da batida |
| tudo mexe e para no mesmo quadro | `Cena(arrasto=3.5)` no parado; atrase cabeça e braço de trás |
| tranco e arco quebrado | `fluir` só nas partes soltas: no corpo, mata o estalo |
| apoio varre o chão | no giro, o pé de apoio fica no EIXO; na saída correndo, as pernas trocam em 5 quadros |

Lendária contra a base do mesmo campeão: mais amplitude, quadril que sobe mais, mão mais rápida e **mais** tranco. Melhor não é mais liso.
