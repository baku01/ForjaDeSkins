# Cabeça, olhar e antecipação de direção

Pergunta: quando o personagem muda de alvo ou de rumo, a cabeça vai primeiro? Existe uma sequência fixa de partes?
Fonte: todo clipe que o motor escolhe por ângulo (`olhar`, 62 campeões jogáveis, mais o Mega Gnar e a matilha da Naafiri) e todo clipe em que o corpo termina virado 15° ou mais (5.006 clipes, 152 campeões). Refaz com `./f base direcao`. Resultados completos em `dados/virada_modelo.json` e `dados/sequencia.json`.
Ângulos, tempos e ordem: **calculados** das poses. O nome de cada mecanismo: **comunidade**.

## Resposta curta

1. **Não há sequência fixa.** Dos dez passos propostos (olhos, cabeça, pescoço, ombros, tronco, bacia, pernas, pés, partes soltas, estabilização), só dois pares se confirmam na maioria: cabeça e pescoço saem antes dos ombros.
2. **O "olhar para o alvo" do LoL não é a cabeça virando: é o corpo inteiro.** Nos clipes por ângulo de magia, cabeça, peito, quadril e pés giram o mesmo tanto que o ângulo pedido.
3. **Os olhos não saem antes da cabeça.** 133 campeões têm osso de olho e ele se mexe até na corrida (42 campeões), mas na virada o olhar chega junto com a cabeça em 76 de 94.

## O olhar por ângulo

O grafo tem um clipe para 0°, outro para ±90° e outro para ±180° (alguns têm ±45° e ±135°). O motor escolhe pelo ângulo entre o corpo e o alvo e mistura os dois vizinhos.

Giro no pico, campeão do meio (os dois lados deram igual até 90°):

| Ângulo pedido | Cabeça | Peito | Quadril | Pé |
|---|---|---|---|---|
| 5° | 5 | 5 | 5 | 5 |
| 15° | 15 | 15 | 15 | 15 |
| 30° | 30 | 30 | 30 | 30 |
| 45° | 45 | 45 | 45 | 45 |
| 60° | 60 | 60 | 60 | 60 |
| 90° | 90 | 90 | 90 | 90 |
| 120° | 113–116 | 86–106 | 76–113 | 104–108 |
| 135° | 125–129 | 97–116 | 90–124 | 111 |
| 150° | 134–135 | 95–131 | 120 | 74–146 |
| 180° | 160–163 | 123–156 | 153–170 | 120–175 |

Até 60° quase todo valor vem de misturar o clipe de 0° com o de 90°: não há pose própria gravada para 15° ou 30°. É **interpolação do motor**, não escolha do artista.
De 120° em diante os campeões se separam, e só aí o corpo se torce: a cabeça chega mais perto do alvo que o peito.

### Como o ângulo se desfaz

Na maioria dos campeões, no primeiro quadro o corpo já está virado quase o ângulo **inteiro** (0,95 do pedido no do meio). **Não em todos:** em 41 % dos 2.336 clipes a ±90° o quadril começa em menos da metade, e em um quarto dos campeões começa de frente, em zero, e vira durante o clipe. No caso comum:

| | Começa em | Termina em |
|---|---|---|
| Magia lançada parado | 1,0 | 0,5 a 0,8 do ângulo |
| Volta da magia para a corrida | 1,0 | **0,0** |

Leitura nossa (*inferida*): a unidade já está virada para o rumo do movimento, e o clipe segura o corpo apontado para onde a magia foi, devolvendo aos poucos. Curva do quadril, em fração do ângulo, ao longo do clipe:

    1,00  0,94  0,84  0,83  0,73  0,57  0,51  0,33  0,27  0,27  0,28  0,22  0,18  0,08  0,03  0

Metade em cerca de 40 % do clipe (perto de 0,4 s). Durante a volta aparece a torção que a pergunta procurava: **cabeça e peito chegam a se afastar 28°** no campeão do meio (76° no 90º), e **peito e quadril, 24°** (60° no 90º).

## A sequência proposta, testada

Em cada clipe medimos quando cada parte chega à **metade do próprio giro**. Cada campeão vota uma vez; "junto" é menos de 5 ms.

| Hipótese | Adiantado (meio) | Campeões a favor – contra – junto | Veredito |
|---|---|---|---|
| olhos antes da cabeça | 0 ms | 9 – 9 – 76 | **não se confirma**: andam colados |
| cabeça antes dos ombros | **19 ms** | 92 – 29 – 18 | confirmada |
| pescoço antes dos ombros | 13 ms | 94 – 27 – 22 | confirmada |
| cabeça antes do peito | 8 ms | 79 – 32 – 26 | tendência, menos de um quadro |
| cabeça antes do pescoço | 3 ms | 67 – 34 – 42 | tendência mínima |
| cabeça antes do quadril | 3 ms | 65 – 49 – 24 | **não se confirma** |
| pescoço antes do peito | 0 ms | 13 – 11 – 118 | andam colados |
| ombros antes do peito | −12 ms | 20 – 93 – 26 | **é o contrário** |
| ombros antes do quadril | −17 ms | 29 – 98 – 15 | **é o contrário** |
| peito antes do quadril | −2 ms | 40 – 62 – 38 | não se confirma |
| quadril antes dos pés | 1 ms | 51 – 42 – 40 | não se confirma |

O que a Riot faz, então, se parece com: **bacia, pescoço e peito quase juntos → cabeça um pouco à frente → ombros por último.** O ombro atrasa porque carrega o braço.

Só na locomoção (começar, parar e virar) a cabeça ganha mais vantagem: 59 ms sobre os ombros, 23 ms sobre o peito, 12 ms sobre o quadril. Continua empatada com os pés (5 ms; 44 campeões contra 43).
Nem todo campeão segue o do meio: a faixa de "cabeça contra ombros" vai de −38 a +103 ms.

**Contra a biomecânica.** Em pessoas, olhos e cabeça lideram a virada com folga (`pesquisa/CIENCIA.md`). No LoL a folga é de um quadro ou menos. Hipótese nossa, **inferida**: o jogo gira a unidade em poucos centésimos, e uma cabeça que avisasse antes atrasaria a resposta ao comando.

## Cada conceito pedido, no LoL

| Conceito | Existe no LoL? |
|---|---|
| *Head Tracking*, *Look At* | O corpo inteiro acompanha o alvo por clipes de ângulo; a cabeça sozinha, só nos 5 campeões com "ângulo de interesse". |
| *Aim Offset* | Sim: 0°, ±90°, ±180° misturados pelo motor, em 62 campeões. É o mecanismo dominante. |
| *Look At IK*, *Procedural Head Rotation* | 19 grafos ligam um interruptor de olhar automático; a conta que ele liga não está no arquivo. |
| *Gaze Control*, *Gaze Shifting*, *Anticipatory Gaze* | O olho se move em 133 campeões, mas chega junto com a cabeça em 76 de 94: não antecipa. Para onde ele olha não fica gravado. |
| *Head Leading*, *Head-Body Coordination* | Em todos os giros juntos, 8 ms sobre o peito e 19 ms sobre os ombros: menos de um quadro. Só ao andar (começar, parar, virar) cresce: 59 ms sobre os ombros, quase dois quadros. |
| *Directional Anticipation* | Em parte. No campeão do meio o corpo já começa quase no ângulo final (0,95), e aí não há aviso. Mas em 41 % dos clipes a ±90° o quadril começa em menos da metade e vira durante o clipe. |
| *Predictive Looking*, *Visual Target Acquisition* | O arquivo não traz caminho futuro nem o instante da escolha do alvo. |
| *Spine Twist Distribution* | Cabeça e peito se afastam até 28°, peito e quadril até 24°, no campeão do meio, só na volta da magia. |
| *Head Stabilization* | Sim, na corrida: a cabeça gira 0,54 do que o peito gira. No ataque, 0,65; na magia, 0,88; parado, nenhuma (1,02). |

## Passar do ponto

Quase nada: no meio, 1 a 4 % do giro; no 90º campeão, 32 a 47 %. O corpo do LoL chega e para. Quem passa do ponto e volta é a parte solta e a mão.

## Para as nossas skins

- Cabeça **um quadro** antes dos ombros já é o costume da Riot. Três quadros é estilo próprio, e pode ser bom: diga que é escolha, não regra.
- Para "olhar para o alvo" de verdade é preciso clipes por ângulo no grafo. Com 0° e ±90° o motor resolve o resto.
- Na volta da magia para a corrida, desfaça o ângulo em cerca de 0,4 s e deixe a cabeça largar o alvo por último.

## O que não sabemos

- O que o motor faz com a cabeça em tempo real. Só 5 campeões têm "ângulo de interesse", e o arquivo não diz o alvo.
- A velocidade com que a unidade gira não está nos arquivos; só a estimamos por vídeo (`VIDEO.md`).
- "Junto" depende do quadro de 33 ms: diferenças abaixo dele vêm da curva entre as chaves, não de pose desenhada.
