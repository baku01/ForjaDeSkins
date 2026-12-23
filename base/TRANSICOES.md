# O que acontece entre uma animação e a outra

206.583 trocas simuladas em 406 conjuntos de animação (os campeões padrão e as skins em foco que têm grafo próprio), com todos os clipes de cada categoria que o grafo permite parear (99,5 %; 71 de 14.566 ficam fora), mais 22.787 partes de corpo medidas em clipes de passagem.
Nas tabelas cada campeão pesa 1: quem tem vinte magias ou dez skins não fala mais alto. Resumo em `dados/trocas_resumo.json`; cada troca, uma linha, em `dados/lol.sqlite` (`trocas`, `passagens`). Refaz com `./f base trocas` (4 min).

**Origem dos números.** Tempo escrito na tabela: *extraído*. Diferença de pose, velocidade e pé que escorrega: *calculados* numa simulação da regra de mistura que a comunidade documentou. A regra em si não veio da Riot, e o jogo não foi instrumentado; em vídeo, a única troca que deu para medir (Lux, parado e corrida) seguiu essa reta, em 185 ± 15 ms (`VIDEO.md`).

## A regra

Dado o tempo `t` desde a troca e a duração `D`:

    w = min(t / D, 1)                      peso em linha reta, sem suavização
    posição, escala = (1 − w)·A + w·B
    giro = caminho curto entre A e B
    D = tempo da tabela, ou 0,2 s se o par não está nela

Um peso só para o corpo todo. Consequência matemática: a velocidade ganha um degrau no começo e outro no fim da mistura, do tamanho de (B − A)/D. **Quanto mais longe as poses e mais curto o D, maior o tranco.** Não há curva que esconda isso: quem quer uma troca macia aproxima as poses ou desenha a passagem.

## Como a Riot resolve cada troca

"Passagem" = o conjunto toca um clipe desenhado para aquela troca; o segundo número é só o das skins padrão. As outras colunas são o campeão do meio na troca **direta**: tempo, giro médio entre as duas poses, giro da mão, e quantas vezes o pico de velocidade passa do movimento normal.

| Troca | Tem passagem (todas · padrão) | Usa os 0,2 s padrão | Tempo | Giro médio | Giro da mão | Pico ÷ normal |
|---|---|---|---|---|---|---|
| parado → corre | 30 · 23 % | 96 % | 200 ms | 23° | 42° | 1,8× |
| corre → parado | **62 · 54 %** | 91 % | 200 ms | 23° | 39° | 1,9× |
| corre → corre rápido | 18 · 9 % | 90 % | 200 ms | 19° | 43° | 1,8× |
| anda → parado (125 conjuntos) | **74 · 74 %** | 88 % | 200 ms | 21° | 51° | 2,4× |
| parado → ataque | 0 % | 59 % | 200 ms | 20° | 44° | 1,8× |
| corre → ataque | 0 % | 60 % | 200 ms | 26° | 51° | 2,0× |
| ataque → parado | 32 · 28 % | 91 % | 200 ms | 16° | 34° | 3,2× |
| ataque → corre | 28 · 23 % | 88 % | 200 ms | 26° | 50° | 2,2× |
| qualquer → magia | 1 a 2 % | 51 % | **138 a 150 ms** | 22–26° | 52–57° | 3,1–3,3× |
| magia → corre | **45 · 38 %** | 85 % | 200 ms | 27° | 55° | 2,0× |
| magia → parado | **53 · 46 %** | 87 % | 200 ms | 20° | 43° | 2,8× |

Leitura:

1. **Entrar no golpe é seco; sair dele é cuidado.** Entre os clipes principais, praticamente ninguém desenha passagem para entrar em ataque ou magia. Para sair, de um quarto a metade desenham. *(Por quê é hipótese nossa: o comando do jogador tem de responder já.)*
2. **Seco não é regra sem exceção.** Olhando todos os pares escritos nas tabelas, de 1 a 2 % dos que entram em ataque têm passagem (Sylas, Tristana, Jinx, Akali, Nunu, Jayce, Jax, Lee Sin, entre outros), e de 8 a 21 % dos que entram em magia, mais quando uma magia segue outra.
3. **Parar merece mais trabalho que arrancar.** 62 % têm clipe de parada, 30 % têm clipe de arranque.
4. **A mão é quem mais viaja.** Ela gira o dobro da média do corpo em quase toda troca: é onde o tranco aparece primeiro.
5. **Para a morte não há mistura.** O tempo escrito é zero em 92 a 97 % dos pares. Para a magia, pouco mais da metade dos pares escritos também é corte seco.

## O que a passagem compra

| Troca | Giro médio sem passagem | Entrando na passagem | Saindo da passagem |
|---|---|---|---|
| parado → corre | 23° | 12° | 2,8° |
| corre → parado | 23° | 18° | 1,1° |
| ataque → parado | 16° | 13° | 2,3° |
| ataque → corre | 26° | 19° | 5,3° |
| magia → corre | 27° | 17° | 6,0° |
| magia → parado | 20° | 16° | 2,7° |

O ganho está na **saída**. O clipe de passagem termina na pose de destino (quadril e peito a 0 ou 1°), então a segunda mistura quase não se vê. A entrada continua custando de metade a quatro quintos: ali a pose de partida é imprevisível.

**Regra prática:** o último quadro da passagem tem de ser o primeiro quadro do clipe seguinte. O primeiro quadro da passagem não precisa ser igual a nada, só estar perto da pose mais provável.

## Dentro da passagem: quem chega quando

A mistura dá o mesmo peso a todos os ossos. É no clipe desenhado que cada parte pode ter tempo próprio. "Chegar" pode querer dizer três coisas, e elas não dão a mesma resposta. Campeão do meio, em ms:

- **1ª vez**: a primeira vez em que falta metade do giro ou menos até a pose final.
- **de vez**: a partir daí nunca mais falta mais que metade.
- **no eixo**: metade do giro, contando só o que anda no rumo da pose final. Junta que chega dando a volta pelo outro lado não tem "rumo" e fica fora desta coluna (17 % das medidas).

| Parte | Parar de correr (até 125 campeões) | Sair da magia (108) | Sair do ataque (74) | Começar a correr (97) |
|---|---|---|---|---|
| quadril | 550 · 900 · 283 | 400 · 707 · 267 | 433 · 817 · 283 | 383 · 775 · 233 |
| peito | 550 · 1033 · 323 | 433 · 640 · 267 | 450 · 617 · 325 | 333 · 767 · 233 |
| cabeça | 667 · 1317 · 367 | 367 · 633 · 250 | 467 · 667 · 367 | 389 · 767 · 233 |
| joelho | 600 · 1000 · **183** | 500 · 933 · 233 | 600 · 969 · 267 | 536 · 1033 · 233 |
| pé | 667 · 967 · 233 | 597 · 883 · 300 | 633 · 967 · 333 | 599 · 1000 · 233 |
| cotovelo | 925 · 1067 · 367 | 600 · 750 · 283 | 700 · 867 · 367 | 600 · 817 · 260 |
| mão | 867 · 1150 · 333 | 633 · 783 · 300 | 703 · 865 · 333 | 600 · 733 · 311 |

Uma ordem só vale como achado se aparece nas três definições, comparando partes do **mesmo** campeão (teste do sinal, 5 % dividido pelos 21 pares de cada situação). Sobram oito; com o corte dividido pelos 84 pares das quatro situações, três ficariam fora por pouco, só na coluna "no eixo":

| Quem chega antes | Quanto antes, em ms (1ª vez · de vez · no eixo) | Campeões a favor × contra |
|---|---|---|
| **Parar de correr:** quadril antes da mão | 167 · 167 · 67 | 89×18 · 89×21 · 68×33 |
| joelho antes da cabeça | 108 · 167 · 108 | 75×31 · 90×19 · 79×24 |
| joelho antes do cotovelo | 167 · 133 · 100 | 84×28 · 83×25 · 73×31 |
| joelho antes da mão | 133 · 133 · 100 | 85×27 · 85×27 · 76×30 |
| pé antes do cotovelo | 133 · 100 · 67 | 83×25 · 86×26 · 72×35 |
| pé antes da mão | 133 · 117 · 33 | 93×28 · 92×28 · 69×35 |
| **Sair da magia:** peito antes da mão | 117 · 67 · 33 | 90×6 · 78×21 · 60×26 |
| cabeça antes da mão | 133 · 67 · 33 | 89×10 · 75×20 · 58×26 |

- **Ao parar, o corpo freia por baixo.** Bacia e pernas chegam primeiro. Braços e cabeça chegam de 3 a 5 quadros depois pelas duas primeiras definições, e de 1 a 3 no eixo.
- **Ao sair da magia, o tronco e a cabeça voltam antes da mão.** A mão ainda termina o gesto.
- **Na saída do ataque e no arranque não há ordem comum**: depende do campeão.
- É tendência, não lei: em cada linha, de um em dezesseis a um em três campeões fazem o contrário.
- **A passagem não é um atalho.** Nove décimos do giro só estão feitos entre 0,8 e 1,6 s, em clipes que duram de 1,3 a 2 s.
- **As juntas passeiam.** Cada uma gira, no campeão do meio, de 2,8 a 6,5 vezes o que separa a primeira pose da última. O clipe tem gesto próprio, com ida e volta; não é uma interpolação bonita.
- **Não há curva da casa.** Das formas testadas, a que mais vezes ganha é a de partida lenta (`u³`), mas em menos de metade dos casos.
- Passar do ponto, no rumo da chegada: de 3 a 18 % do giro no campeão do meio, mais na cabeça ao parar.

*(Esta seção já errou duas vezes. Primeiro a conta tratava qualquer desvio como avanço, mesmo para o lado errado, e dizia que as pernas chegavam antes nas quatro situações. Corrigida, passou a dar tempo zero a quem chega dando a volta, e escondeu seis das oito ordens. As duas revisões acharam os erros; a prova `progresso_para_o_lado_errado` cobre os dois casos.)*

## Trocas interrompidas

Simulamos ataque → corre cortado por uma magia a 25, 50 e 75 % da mistura. O pedido novo parte da pose já misturada, então **não há salto de posição**. O que aparece é velocidade: pico de 685 % da altura por segundo no campeão do meio, contra 306 depois de assentar.

E se o jogador não parar de clicar? Cinco pedidos seguidos, um a cada 100 ms: o pico sobe para **1.275 %**, quatro vezes o normal, ainda sem salto de posição. O corpo nunca chega a pose nenhuma no meio do caminho. *(Simulação da regra da comunidade; não filmamos isso no jogo.)*

## Fase da passada

1.195 grupos de fase. Clipe do mesmo grupo entra no tempo do anterior, em vez de recomeçar do zero.

Simulamos a **mesma** troca, no **mesmo** campeão, com entradas diferentes. O número é quanto o pé apoiado escorrega **a mais** do que os dois clipes já deixariam, lido na sola, em % da altura (campeão do meio):

| Troca (campeões) | Recomeça do zero | Mesmo tempo | Mesma fração do ciclo | Fração + passadas alinhadas | Melhor quadro possível | Ao acaso |
|---|---|---|---|---|---|---|
| todas (111) | 10,8 | 6,9 | 7,2 | **2,9** | 0,7 | 9,6 |
| corre → corre rápido (107) | 8,4 | 5,9 | 6,9 | 2,5 | 0,4 | 8,4 |
| corre rápido → corre (110) | 12,1 | 8,3 | 7,8 | 3,9 | 1,0 | 10,6 |
| corre → anda (14) | 13,2 | 3,4 | 4,1 | 1,8 | 0,7 | 10,6 |
| anda → corre (14) | 14,3 | 4,4 | 3,8 | 2,4 | 0,7 | 10,6 |

"Passadas alinhadas" = um acerto **fixo** entre os dois clipes, que é o que se consegue desenhando. "Melhor quadro possível" escolheria a entrada a cada troca: nenhum grupo de fase faz isso, e está aqui só como piso.

- **Ligar a fase ajuda, mas pouco:** corta perto de um terço. Melhora em 71 campeões e piora em 39 (pelo mesmo tempo); 78 contra 33 (pela mesma fração).
- **Fase mais passadas alinhadas corta quase três quartos** (de 10,8 para 2,9). Dois clipes cujas passadas não começam juntas escorregam mesmo no mesmo grupo.
- **Recomeçar do zero não é melhor que o acaso.**

**Para nós:** corre, corre rápido e anda no mesmo grupo de fase, **e** as passadas desenhadas com o mesmo pé no chão no mesmo ponto do ciclo. Só a primeira metade não resolve; e nem as duas juntas zeram o escorregão.

## Cascata

O motor sabe trocar osso por osso, da raiz para as pontas. Só Vel'Koz e Aurelion Sol usam. É uma ferramenta disponível e quase esquecida, não um padrão da casa.

## Para as nossas skins

1. Rode `./f base relatorio SKIN --contra riot:SKIN` e veja a seção de trocas: tempo, tranco e pé.
2. Tranco alto numa troca direta: primeiro aproxime as poses; só depois aumente o tempo. Tempo maior atrasa a resposta ao comando.
3. Vale desenhar passagem para corre → parado e na saída da magia antes de qualquer outra: é onde a Riot mais desenha.
4. Nome novo de clipe só toca se o grafo apontar para ele. A troca precisa existir na tabela de misturas.

## O que não sabemos

- Se o clipe que sai continua andando enquanto some ou congela. Assumimos que continua.
- Quais trocas acontecem mais numa partida. Cada tipo de troca pesa igual aqui.
- Por que a Riot desenha umas passagens e outras não. Contamos o que existe; a intenção é palpite.
- As trocas com ossos teletransportados (arma escondida) inflam o pico; por isso usamos o campeão do meio, nunca a média.
