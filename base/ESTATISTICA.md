# O que os números dizem, juntos

28.133 animações distintas, 173 campeões. Refaz com `./f base estatistica` (cerca de um minuto); tudo em `dados/estatistica.json`. Significado de cada medida: `./f base medida NOME`.

## Regras da conta

- **Cada campeão pesa 1.** Usamos a mediana dos clipes dele; sem isso, quem tem 60 skins mandaria no resultado.
- Só clipe de corpo inteiro com seis quadros ou mais. Aditivo e pose ficam fora (continuam no banco).
- Nenhuma amostragem: entrou tudo o que é legível, e tudo é legível.
- Testes com correção para muitas comparações (Benjamini-Hochberg, 5 %). **Significativo não é importante**: olhe o tamanho do efeito.
- Nada aqui diz "bom". Diz "comum". Ver `PERCEPCAO.md`.

## Quanto é do campeão, quanto é do clipe

Se a medida fosse assinatura do personagem, os clipes dele seriam parecidos entre si. Conta sem viés de quem tem poucos clipes (componentes de variância):

| Categoria | Parte da variação que é do campeão (medida do meio) |
|---|---|
| corrida | 41 % |
| ataque | 41 % |
| parado | 30 % |
| magia | 17 % |

Corrida e ataque têm **alguma assinatura**: conhecendo o campeão, perto de dois quintos do clipe está previsto. A magia é outra coisa a cada tecla.
As medidas mais "do campeão" na corrida são quanto o centro de massa sai de cima do pé, a largura do passo, a silhueta, a altura do quadril e o tempo no ar (77 a 85 %).

Cuidado: skins do mesmo campeão às vezes têm clipes quase iguais, e isso empurra a parcela para cima. Outro estimador, na auditoria, deu 48 a 50 % nas três primeiras; a ordem com a magia no fim é firme, o número exato não.

## Marcha

Só os **137 campeões que andam com dois pés**, separados à mão, olhando a imagem de cada um (`campeoes.locomocao`). O rótulo é o da corrida padrão: Volibear e Warwick, por exemplo, galopam em quatro patas num clipe próprio. Por isso ficam fora desta tabela 11 clipes de galope, listados à mão olhando a imagem (Volibear, Warwick, Alistar, Gnar, Twitch, Renekton, Neeko e Trundle; coluna `galope`), e todo clipe em que a sola nunca chega a menos de 10 % da altura do chão (`sola_alta`): é voo ou prancha, não passada. O corte não é perfeito: Sion 5 voa e Zeri 19 desliza um pouco abaixo dele e ainda contam; sem os dois, a passada do meio não muda 1 %. Os outros: 8 com quatro patas ou mais, 6 montados ou em veículo, 22 que voam, deslizam ou rastejam. Contato lido em quatro pontos da **sola** (ponta, calcanhar e lados). 10º – 50º – 90º campeão:

| | Anda (41) | Corre (132) | "Corre rápido" (100) |
|---|---|---|---|
| Passada (% da altura) | 87 – 154 – 211 | 142 – 197 – 268 | 184 – 267 – 394 |
| Passos por segundo | 1,7 – 2,0 – 2,5 | 1,7 – 2,0 – 2,5 | 1,0 – 1,6 – 2,0 |
| Tempo de cada pé no chão | 7 – 35 – 49 % | 16 – 29 – 42 % | 15 – 23 – 33 % |
| Tempo com os dois no ar | 3 – 29 – 85 % | 17 – 42 – 70 % | 35 – 53 – 71 % |
| Velocidade da esteira (unidades/s) | 142 – 285 – 367 | 260 – **336** – 422 | 262 – 352 – 456 |

- **A esteira da corrida é a velocidade do campeão.** No do meio ela é 0,99 da velocidade base; em 58 % deles a diferença fica abaixo de 10 %, e em 73 %, abaixo de 20 %. O pé não desliza, na velocidade para a qual o clipe foi feito. *(Estimado: o arquivo não marca o chão.)*
- **"Corre rápido" não é mais rápido no arquivo.** Nos 97 campeões com os dois clipes, a esteira é quase a mesma (1,04 vez); a cadência cai para 0,81 e a passada cresce 1,35 vez. É outro **jeito** de correr, mais longo e mais solto. O que o deixa rápido em jogo é o motor, que toca o clipe mais depressa conforme a velocidade.
- **Quase nenhuma caminhada do LoL tem os dois pés no chão.** Em gente, andar tem sempre esse momento (20 a 25 % do ciclo). Aqui ele é zero no campeão do meio e 6 % no 90º; só sete passam de 5 % (Akali, Akshan, Braum, Jax, Jhin, Shen e Soraka).
- **O corte pesa.** O tempo no ar depende de quão perto do chão conta como apoio: a revisão, com corte mais estrito, achou 61 % onde nós achamos 43 %. E duplo apoio abaixo de uns 10 % do ciclo pode sair como zero. A conta reconhece caminhada humana: é a prova `marcha_de_gente`.

## O que muda com o personagem

417 de 5.027 comparações passam. A maioria é efeito pequeno ou médio (0,05 a 0,20, numa escala em que 0,26 já é grande).

| Grupo | Onde aparece | Diferença |
|---|---|---|
| **Tamanho do esqueleto** | juntas que se mexem no ataque | até 80 ossos: 37; de 81 a 120: 54; mais de 120: 75. É o maior efeito de todos (0,5), e em parte é óbvio: quem tem mais ossos mexe mais ossos |
| | membro que mais estica, no ataque | 10 % – 27 % – **63 %** |
| | torção do tronco na magia | 18° – 29° – 53° |
| **Gênero** | largura do passo na corrida | homens 16 %, mulheres 6 % da altura (0,36) |
| | velocidade da mão no ataque | 742 contra 539 % da altura/s |
| | juntas que se mexem no parado | 40 contra 54 |
| | silhueta | mulheres ocupam de 15 a 21 % menos área |
| **Altura** (com a escala do jogo) | tempo no ar na corrida | baixos 57 %, médios 42 %, altos 39 % |
| | giro da cabeça na corrida ÷ giro do peito | baixos 0,87; médios 0,45; altos 0,46 |
| | quanto o quadril sobe e desce na corrida | baixos 25 %, médios 16 %, altos 16 % da altura |
| **Classe** | recuo antes do ataque | tanque 31 %, suporte 23 %, mago 15 %, lutador 15 %, assassino 7 %, atirador 7 % |
| | tronco inclinado na magia | assassino 17°, tanque 15°, lutador 9°, os demais perto de 0° |
| **Subclasse** | largura do passo | tanque 22 %, brigão 15 %, mago 10 %; atirador e suporte 8 % |
| | tronco que tomba no ataque | lutador e tanque 43 a 45°, atirador 22° |
| **Estilo de combate** (rótulo do jogo) | cabeça firme na corrida (giro da cabeça ÷ giro do peito) | mortal 0,41; arcano 0,61; forte 0,83 |
| **Parte solta** | juntas que se mexem | 55 contra 35 na magia |

**Quem destoa é o baixinho.** Médio e alto correm quase igual; os baixos pulam mais, sobem e descem mais o quadril e balançam mais a cabeça.

Classe, gênero, altura e esqueleto andam juntos: tanque costuma ser homem e grande, e campeão novo tem mais ossos. Não separamos um do outro: **associação, não causa**. O "estilo" falta em 76 campeões nos dados do jogo.

## O que muda com o preço da skin

Comparamos cada skin com o **mesmo campeão** no padrão. 220 de 3.646 passam.

| | Lendária (até 77 campeões) | Mítica (até 47) |
|---|---|---|
| Juntas que se mexem | mais em todas as categorias: corrida 62 contra 46, ataque 70 contra 53, morte 81 contra 56, retorno 92 contra 67 | não passa |
| Quanto cada junta gira | não passa | **menos** em quatro: emote 42 contra 58°, morte 55 contra 74°, magia 34 contra 45°, corrida 28 contra 35° |
| Emote | acelera mais, muda mais de direção, menos liso; o golpe dele é mais curto (167 contra 200 ms), com menos recuo (275 contra 442 ms) | — |
| Retorno à base | anda mais (58 contra 26 % da altura) | cabeça tomba o dobro (82° contra 42°), corpo também |
| Fim do ataque | termina mais longe da pose inicial | não passa |

**Cuidado:** lendária e mítica são em geral mais novas que o campeão padrão. Parte da diferença é a Riot ter melhorado com os anos. Não separamos raridade de idade.

"Mais juntas" quer dizer mais roupa, cabelo e arma vivos. **É aí que a Riot gasta o orçamento de uma lendária.** No ataque e na magia, nem a hora da batida nem a duração do golpe mudam de forma que se distinga do acaso.

## Os campeões se juntam sozinhos em tipos?

Aqui as classes do jogo ficam de fora: só as medidas. Componentes principais que guardam 70 % da variação, k-means de 2 a 7 grupos, e três provas: os grupos precisam ser mais separados que os de uma nuvem **sem grupo nenhum** com a mesma forma, ter silhueta acima de 0,25 e voltar iguais quando se tira 20 % dos campeões.

| Categoria | Grupos | Separação (silhueta) | Nuvem sem grupos | Volta igual | Há tipos? |
|---|---|---|---|---|---|
| corrida | 3 | 0,34 | 0,18 | 0,86 | sim, de fronteira borrada |
| parado | 4 | 0,36 | 0,21 | 0,92 | sim, mas frágil: ver abaixo |
| ataque | 5 | 0,18 | 0,12 | 0,72 | não |
| magia | 7 | 0,12 | 0,10 | 0,50 | não |

**Corrida**

- **Comum** (116): a massa do meio, sem marca forte. A maioria anda com os dois pés, mas não todos: Cassiopeia, Hecarim e Urgot caem aqui.
- **Saltadora** (32): quadril sobe e desce muito, trancos maiores. Amumu, Fizz, Gnar, Poppy, Rammus, Teemo, Tristana, Ziggs; mas também Alistar, Ornn e Gwen.
- **Deslizante** (19): joelho quase não muda, movimento muito liso. Anivia, Aurelion Sol, Janna, Karthus, Kassadin, Lissandra, Nami, Nocturne, Syndra, Xerath.

**Parado:** quatro desta vez: discreto (107), vira a cabeça e gesticula (26; Ashe, Braum, Ekko, Jhin, Rakan, Sett, Yasuo), solta trancos de corpo inteiro (19; Vi, Shyvana, Teemo, Poppy) e o que não fecha o ciclo na mesma pose (17; Camille, Samira, Swain, Kai'Sa). **Não se apoie nisto:** com a régua de altura anterior saíam dois, calmo e agitado. Um resultado que muda de dois para quatro por um ajuste de escala não descreve um tipo de verdade.

**A classe do jogo não explica os tipos** (concordância de 0,02 na corrida e zero no parado, numa escala em que 1 é igual e 0 é acaso). O jeito de correr vem de *como o corpo se desloca*, não de ser assassino ou tanque. Por isso compare uma skin com quem se move do mesmo jeito, não com a mesma classe.

**Fora da curva:** só Naafiri nas magias passa do corte de 3,5 desvios robustos (3,6; é uma matilha). Os seguintes: Smolder no ataque (3,1), Neeko nas magias (2,7), Vex e Xayah nas magias (2,2), Ivern e Swain parados (2,1). A lista e o motivo de cada um estão em `natural.*.mais_distantes`.

No relatório, "Comparar com: quem se move do mesmo jeito" troca a faixa geral pela do tipo do campeão.

## Quanto confiar em cada faixa

Cada medida em `estatistica.json` traz também `cv` (desvio ÷ média: acima de 1, a Riot varia tanto que a faixa quase não orienta) e `ic95` (entre quais valores a mediana ficaria se os campeões fossem outros, por reamostragem). Onde o `ic95` é largo, não discuta diferenças pequenas.

## É ritmo ou é pose?

O relatório alinha o nosso clipe com o original no tempo (DTW): se esticar e encolher o tempo elimina a diferença, ela é de ritmo; o que sobra é pose. Numa skin de teste, com clipes refeitos, sobra quase tudo: no máximo 23 % da diferença é ritmo (corrida acelerada 23 %, emote 9 %, ataque 8 %, corrida 4 %). É um teto, porque alinhar sempre reduz um pouco a distância.

## Quais medidas dizem a mesma coisa

Dez grupos de medidas são quase a mesma (correlação de 0,8 ou mais). O maior junta velocidade, aceleração, tranco e snap: **oito nomes para uma coisa só**. Também: contraste e estalo; voo e apoio (ao contrário); recuo absoluto e relativo.

Ou seja: relatar tranco e snap como duas descobertas é contar duas vezes.

## Existe um modelo mínimo?

Procuramos o menor conjunto de medidas que reconstrói as outras.

| Categoria | 8 medidas explicam | 16 | 24 | Dimensões para 90 % |
|---|---|---|---|---|
| corrida | 36 % | 43 % | 49 % | 42 de 114 |
| parado | 47 % | 55 % | 61 % | 32 de 100 |
| ataque | 41 % | 51 % | 56 % | 37 de 113 |
| magia | 44 % | 52 % | 56 % | 40 de 116 |
| emote | 40 % | 47 % | 51 % | 41 de 116 |

As 16 mais úteis: tranco, estalo, sobe-e-desce do centro de massa, inclinação do peito, contraste, duração, velocidade no mundo, giro do peito, área da silhueta, atraso do peito, juntas que se mexem, emenda, tombo do tronco para o lado, degrau de posição, snap e gestos por segundo.

**Resposta honesta: não existe.** Vinte e quatro medidas deixam de fora de 39 a 51 %. Animação não cabe em meia dúzia de números, e um modelo com 16 serve para **triagem**, não para descrever nem para gerar.

## Limites

- A categoria vem do nome do clipe e do lugar no grafo. "Outro" soma 108 campeões que não soubemos classificar.
- Gênero, classe e velocidade vêm dos dados do jogo; altura (vezes a escala do jogo) é a soma dos ossos do pé à cabeça em 132 dos 137 bípedes, ou 80 % do topo do crânio nos cabeções, sem cabelo, chapéu nem arma. Bard, Gnar, Volibear e Yasuo têm esqueleto sem ligação entre as partes e, como quem não é bípede, usam a altura em repouso; Zac não tem régua. É dividida em três faixas nossas.
- A altura que serve de régua às medidas em "%" é decidida uma vez por campeão, na skin padrão. Skin com esqueleto próprio usa a mesma regra sobre o próprio corpo. Em Malphite e no Renekton 26 isso ainda varia 15 e 18 % entre skins: a coluna nova tem mais juntas e segue a corcunda.
- `emenda_*` em ataque e magia não é defeito: só diz que o clipe não volta ao começo.
- 10º e 90º em grupos pequenos (virada 8, aparição 42) são frágeis.
