# Esticar e achatar

Medido nos 23.564 clipes de corpo inteiro com membros reconhecidos, membro por membro, contra o tamanho do mesmo membro em repouso. `strain` = (tamanho − repouso) ÷ repouso: 0,10 é 10 % mais comprido. **Calculado** das poses.

## A Riot estica, e muito

Os números são do membro que **mais** estica em cada clipe, não do corpo todo.

| | |
|---|---|
| Clipes em que algum membro estica ou encolhe mais de 2 % | 90 % |
| Mais de 10 % | 76 % |
| Mais de 30 % | 46 % |

| Entre os campeões (10º – 50º – 90º) | Parado | Corrida | Ataque | Magia | Morte |
|---|---|---|---|---|---|
| Maior esticada | 0 – 7 – 23 % | 3 – 15 – 44 % | 3 – **36** – 93 % | 1 – 28 – 79 % | 2 – 32 – 111 % |
| Maior achatada | 0 – 2 – 11 % | 1 – **10** – 26 % | 0 – 4 – 19 % | 0 – 3 – 15 % | 1 – 7 – 31 % |
| Tempo com algo deformado | 37 % | 81 % | 61 % | 74 % | 59 % |

- **Quem estica é o tronco** (4.112 clipes acima de 10 %), depois os braços (cerca de 2.000 cada), coxas e antebraços. A cabeça quase nunca (86).
- **Entra em 67 ms e sai em 100 ms** no ataque; na corrida, 133 e 122. São dois ou três quadros: no jogo não se vê o membro comprido, sente-se a força.
- **Esticar acompanha a velocidade no ataque** (correlação 0,39 na mediana, até 0,66) **e não na corrida** (0,0). No ataque é o rastro do golpe; na corrida não achamos um gatilho.
- No quadro mais esticado do ataque o membro anda a cerca de 1.100 cm/s.

## Volume: cresce junto

**A Riot estica sem compensar.** Ela afasta os ossos e não afina o membro, então o corpo ganha volume enquanto estica. É o contrário da regra de livro ("estica e afina"). Medido na malha do tronco, deformada quadro a quadro (*estimado* pela nuvem de vértices), nos clipes de seis quadros ou mais dos 173 campeões jogáveis:

| Tronco esticado | Clipes | Volume do tronco nesse quadro (25º – 50º – 75º) |
|---|---|---|
| 5 a 10 % | 3.434 | +3 – +7 – +10 % |
| 10 a 20 % | 3.397 | +8 – +13 – +19 % |
| 20 a 40 % | 2.892 | +18 – **+27** – +36 % |
| 40 a 100 % | 1.982 | +40 – +54 – +74 % |

Comprimento e volume andam juntos (correlação 0,88). No ataque do campeão do meio isso é pouco: tronco 5 % mais comprido, volume 3 % maior. No 90º campeão, 25 % e 20 %.

A **escala** dos ossos quase não é usada para isso: fica parada no campeão do meio e muda mais de 5 % em 17 % dos clipes, quase sempre em quem troca de forma ou esconde peça.

A diferença importa para nós: mover o osso é barato, funciona no jogo e não exige escala. Escalar é para efeito de forma.

## Como fazer numa skin nossa

- Estique **movendo o osso filho** para longe do pai, no quadro do golpe e no seguinte. Em seis quadros o membro já voltou.
- Escolha **um** membro para esticar: 20 a 35 % no quadro mais rápido do ataque fica no meio da Riot. No tronco inteiro (da bacia ao pescoço) o meio é só 5 %, e um campeão em cada dez passa de 25 %.
- Esticou o tronco, ele engrossa na mesma conta. Se ficar inchado em `./f tela`, estique menos ou afine à mão; a Riot em geral não afina.
- Na corrida, o membro que mais **encolhe** chega a 10 % no campeão do meio. Em 47 de 141 campeões padrão ele é o tronco; o tronco sozinho encolhe só 3 % no do meio e passa de 10 % em 37. Isso **não** acompanha o apoio do pé: a ligação com a altura do quadril é fraca (0,35 no meio; em um quarto, nula ou ao contrário). *(Um clipe de corrida por campeão.)* Comprimir no apoio para dar peso é escolha sua, não costume da Riot.
- Confira a pele em `./f esticamento`: a textura puxada aparece antes de o olho notar o osso.
- Tentáculo e corpo de criatura podem passar da faixa de propósito. É estilo declarado, e vai anotado como tal.

## O que isto não separa

- **Osso que se desloca não é sempre membro que estica.** Ombro que sobe conta como tronco mais comprido. Por isso há valores altos em campeão que não parece elástico.
- Peça escondida (escala perto de zero) sai da conta de volume quando some por inteiro, mas o quadro em que ela encolhe ainda entra.
- Não dá para saber pelo arquivo se a esticada foi decisão do artista ou sobra do controle de rig. O padrão (curta, no golpe, ligada à velocidade) sugere intenção: **inferido**.

- A conta usa o comprimento entre a junta e a filha. Membro com um osso só (algumas armas e caudas) não entra.

Ver um projeto nosso: `./f deforma NOME` ou a seção "Forma" de `./f base relatorio NOME`.
