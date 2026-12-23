# Virar em movimento

Pergunta: como cada articulação responde ao ângulo da virada? Existe uma função R_j = f(Δθ, v, ω, φ, t)?
Fonte: clipes ligados a `TurnAngle` e `TotalTurnAngle` em 65 campeões, dos dois lados. Refaz com `./f base direcao`; curvas em `dados/lol.sqlite` (`viradas`) e resumo em `dados/virada_modelo.json`.

## Como o jogo vira um personagem

    Δθ = atan2(ax·by − ay·bx, ax·bx + ay·by)        a = rumo atual, b = rumo novo; + = esquerda

1. O **motor** gira a unidade inteira para o rumo novo. Isso vale para todos e não está em arquivo nenhum.
2. Em 65 dos 173 campeões o grafo **soma** por cima da corrida um clipe curto, escolhido pelo ângulo (trilha `TURN`).
3. Esse clipe não faz o corpo virar. Ele faz partes do corpo **ficarem para trás** e depois alcançarem.

Por isso a resposta aparece com sinal negativo: a parte aponta para o rumo antigo enquanto o resto já virou.

## Quem se mexe

| Campeões | Em alguma skin | Na skin padrão |
|---|---|---|
| Movem o corpo (mais de 5° em algum membro) | 40 | 27 |
| Movem **só** cabelo, capa, cauda ou outra parte solta | 23 | 11 |
| Têm o clipe, mas quase vazio | 2 (Fiora, Karma) | 0 |
| Não encontramos clipe | 108 | 135 |

**A virada gravada é exceção.** Em 135 dos 173 campeões padrão não achamos clipe nenhum, e um terço dos que têm só mexe parte solta. Quem espera inclinação do tronco em todo campeão está esperando algo que o jogo não faz.

## Quanto cada parte responde (pico, campeão do meio entre os que têm a parte)

Esquerda / direita. Negativo = atraso, positivo = adianta. **É o do meio de um grupo que não concorda entre si**: veja os quartis logo abaixo antes de copiar um número.

| Δθ | Cabeça | Pescoço | Peito | Quadril | Mão direita |
|---|---|---|---|---|---|
| 5° | −1 / 0 | −1 / −2 | −1 / −2 | −1 / −1 | −4 / −1 |
| 15° | −4 / −2 | −3 / −6 | −4 / −7 | −2 / −3 | −11 / −4 |
| 30° | −7 / −6 | −6 / −13 | −8 / −14 | −3 / −6 | −20 / −8 |
| 45° | −7 / −8 | −8 / −17 | −10 / −24 | 7 / −10 | −29 / −13 |
| 60° | −9 / −11 | −6 / −19 | −9 / −28 | 12 / −13 | −35 / −13 |
| 90° | −12 / −13 | 15 / −29 | 7 / −29 | −9 / −19 | −50 / −12 |
| 120° | 13 / 11 (10 campeões) | 20 / −43 (8) | 28 / −3 (7) | −42 / −27 (7) | −47 / −11 (14) |
| 135° | 31 / 22 (9) | 53 / −30 (7) | 33 / −2 (6) | −33 / −15 (6) | −26 / −9 (13) |
| 150° | 21 / 22 (9) | 21 / −35 (7) | 25 / −2 (6) | −22 / −17 (6) | −20 / −11 (13) |
| 180° | −43 / −43 (5) | −55 / −65 (4) | — | — | −86 / −13 (7) |

Quanto os campeões discordam, a 90° (25º – 50º – 75º; de 15 a 26 campeões):

| Parte | Virando à esquerda | Virando à direita |
|---|---|---|
| Cabeça | −58 – −12 – +43 | −37 – −13 – +41 |
| Pescoço | −20 – +15 – +86 | −62 – −29 – 0 |
| Peito | −21 – +7 – +102 | −87 – −29 – +3 |
| Quadril | −89 – −9 – +100 | −72 – −19 – +5 |
| Mão direita | −97 – −50 – −5 | −48 – −12 – +95 |

Quase todo intervalo cruza o zero: **não há sentido comum**. Em uns a parte fica para trás, em outros ela se adianta. A tendência é o atraso; a regra, nenhuma.

- **De 5° a 30° quase nada é pose gravada.** Dos 65 campeões, 26 gravam só ±90° e 6, só ±90° e ±180°; em 48 o menor ângulo gravado passa de 45°. Abaixo dele, o que se vê é o mesmo clipe com peso menor: uma reta, por construção do motor. As exceções existem: Lissandra grava 8°, Bard 10°, Xayah 20°, Jax 30°.
- **Acima de 90° a tabela é de poucos campeões** e os números mudam de sinal. Não use como padrão.
- **Os lados não são espelho.** A menor resposta é 60 % da maior no campeão do meio, e só um terço deles é simétrico de verdade (acima de 80 %). Arma de um lado só e pose assimétrica explicam parte: **inferido**.
- O quadril do campeão do meio fica na altura em que estava. No 10º ele desce 22 % da altura, mas isso vem de quem troca a corrida por um clipe inteiro (Sona, Teemo, Pyke), não do clipe somado.

## No tempo

Onde há atraso no corpo, ele começa **inteiro** no primeiro quadro e se desfaz. Curva do meio (24 campeões), fração do pico ao longo do clipe:

    1,00  0,93  0,95  0,90  0,83  0,74  0,65  0,56  0,47  0,38  0,28  0,20  0,12  0,06  0,02  0

É quase exatamente meia onda de cosseno:

    R(t) = R₀ · (1 + cos(π·t / T)) / 2        T ≈ 0,67 s (de 0,4 a 1,0 s)

Pico entre 0 e 67 ms; praticamente zerado em 0,5 s. O clipe não anima "entrar na curva": o motor já entrou.

## O giro no mundo, visto em vídeo

O clipe não traz o giro do personagem no mapa. Medido em jogo real (`VIDEO.md`, *estimado*, 27 viradas, 6 campeões):

- O corpo fecha a cada instante a mesma **fração** do que falta: `falta(t) = Δθ · exp(−t / 43 ms)`. 90 % do giro em 0,1 s. Os 43 ms vêm de 7 viradas limpas de 4 campeões; nas 27, a metade central vai de 35 a 65. Em ângulo pequeno o ruído é grande (44 ± 14 ms): não vimos diferença, o que não prova que não haja.
- A velocidade do giro é `ω(t) = falta(t) ÷ 43 ms`: quanto maior o ângulo, mais rápido começa. Uma virada de 120° começa perto de 2.800°/s.
- O caminho dobra em quina no mesmo instante: não há raio de curva que se veja.
- Ordem nova no meio: a mesma curva recomeça do rumo em que o corpo está.
- Ter ou não clipe de virada parece não mudar esse giro: é indício, de uma virada da Ashe e uma do Mundo.

**Consequência:** o corpo chega em 0,1 s e o clipe de virada leva de 0,4 a 0,6 s para se desfazer. Quase tudo que se anima numa virada é visto *depois* de o corpo já ter virado: é gesto de chegada, não de curva.

## Inclinar, conduzir e contragirar

| Técnica | O que achamos |
|---|---|
| **Conduzir a curva** (*steering*) | O caminho dobra em quina e o corpo gira junto (3 ± 26 ms, vídeo). Não vimos o personagem descrever arco. O que o clipe faz é mexer partes por cima desse giro. |
| **Inclinar para dentro** (*banking*) | Quase não existe. Nos campeões que mexem o corpo a 90°, a inclinação lateral do meio é de −1° na cabeça, −2° no peito e −13° no quadril: quando há, é para **fora** da curva. São de 9 a 14 campeões, e os quartis cruzam o zero. |
| **Contragirar** | Peito contra quadril: 0 de 5. Cabeça contra peito: 1 de 9 (Teemo, que dá a volta inteira). As partes atrasam ou adiantam **juntas**; não torcem uma contra a outra. |
| **Transferir o peso** | O centro de massa vai 1,7 % da altura para dentro da curva no campeão do meio (46 com clipe), e 6 % no 90º. Não desce. *(Estimado pela área da malha.)* |
| **Aceleração do gesto** | No meio dos campeões, 1.000 a 1.500 °/s² em cabeça, peito e quadril; velocidade de 135 a 210 °/s. É dez vezes mais lento que o giro do motor. |

**Momento angular (*estimado*, em unidade relativa).** O raio de giração do corpo correndo é 27 % da altura no campeão do meio (18 a 46 %; Skarner e Aurelion Sol passam de 100 %). Numa virada de 90° o giro começa a 37 rad/s, o que dá 2,7 alturas²/s por unidade de massa, e some em 0,1 s. Um corpo de verdade precisaria do atrito do pé para isso. Aqui nada compensa: nem inclinação, nem contrarrotação, nem passo. **A Riot troca a física por resposta imediata** *(leitura nossa)*. Só a rotação em bloco entra na conta; pernas e braços, não.

## Ordens em sequência

Conta com a curva do vídeo e um clipe de virada de 0,67 s:

| Uma ordem a cada | Falta do giro quando a próxima chega | Quanto do gesto ainda está na tela |
|---|---|---|
| 100 ms | 10 % | 95 % |
| 200 ms | 1 % | 79 % |
| 300 ms | 0 % | 58 % |
| 500 ms | 0 % | 15 % |

O corpo dá conta de cinco ordens por segundo; o gesto, não. Clicando depressa, o clipe de virada nunca termina. Se ele recomeça, troca pela mistura ou continua, o arquivo não diz e o vídeo não mostrou. **Para nós:** o gesto precisa ficar bom também cortado no começo, e a primeira pose tem de poder repetir sem parecer tique.

## A função R_j, testada

Ajustamos quatro formas e cobramos cada uma em campeões que ficaram fora do ajuste. A amplitude é a do próprio campeão; só a **forma** é julgada.

| Parte | Campeões | Melhor forma | Explica |
|---|---|---|---|
| cabeça | 15 | proporcional | 42 % |
| peito | 10 | degrau | 50 % |
| quadril | 10 | degrau | 31 % |
| pé | 12 | satura | 31 % |
| ponta solta | 30 | proporcional | 15 % |
| raiz solta | 28 | degrau | 10 % |

**Conclusão: não existe uma função universal.** Entre "proporcional", "satura" e "degrau" a diferença é de poucos pontos. Com dois ou três ângulos gravados por campeão, o dado não permite escolher. O que se pode escrever com honestidade é:

    R_j(Δθ, t) = A_j · m(Δθ) · (1 + cos(π·t/T)) / 2

com `m` = mistura linear entre os ângulos gravados (regra do motor) e `A_j` escolhido por campeão, por lado e por parte. **A_j é decisão do artista**, não consequência do ângulo.

Das outras variáveis pedidas:

| Variável | O que o arquivo mostra |
|---|---|
| velocidade `v` | o clipe de virada não muda com ela; a corrida por baixo, sim |
| velocidade de giro `ω` | não entra em nenhum clipe |
| fase da passada `φ` | não entra: a virada é somada em qualquer ponto do passo |

## Quem grava a virada inteira

Dezessete campeões, em alguma skin, trocam a corrida por um clipe não aditivo ao virar (Dr. Mundo, Rell, Senna, Lee Sin, Teemo, Pyke, K'Sante, Lillia, entre outros). Ali o corpo participa: no Dr. Mundo o peito passa de 90° para trás no `Run_Passive`. É mais caro, e é onde vale procurar referência.

Sete têm clipes por rumo contra movimento (Akshan, Aphelios, Aurelion Sol, Mel, Pantheon, Renata, Skarner): andam olhando para outro lado.

## Para as nossas skins

1. Comece pela parte solta. É o que a maioria faz e é o que mais se vê de cima.
2. Grave −90° e +90° **separados**, com pose própria. Espelhar é possível, mas não é o costume.
3. Comece no atraso máximo e solte em meia onda de cosseno, em 0,5 a 0,7 s.
4. Para tronco e cabeça, 12° a 30° de atraso numa virada de 90° é o meio da Riot, mas os campeões vão para lados opostos. Escolha pelo personagem e olhe no vídeo.
5. A trilha precisa ser aditiva: gravar a corrida inteira nela soma duas corridas.

## O que não sabemos

- Se o ângulo é lido no início ou atualizado durante a virada.
- O giro da unidade só foi medido por vídeo, em 6 campeões.
- Osso inclinado mais de 90° torna o "giro para o lado" ambíguo; Kled e Pyke dão 180° por isso. A mediana entre campeões protege a tabela, um caso isolado não.
