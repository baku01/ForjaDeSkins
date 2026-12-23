# 2. Fundamentos, com desenho

**No fim deste capítulo você vai saber** ler um gráfico de movimento, explicar por que girar o ombro move a mão, e reconhecer um tranco antes de vê-lo na tela.

## Osso e hierarquia

Um osso tem um **pai**. Quando o pai se move, o filho vai junto, com tudo o que estiver pendurado nele.

![O ombro gira 40 graus e o cotovelo e a mão vão juntos](img/hierarquia.svg)
*Do lado direito só um número mudou. A mão foi parar em outro lugar sem receber ordem nenhuma.*

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Lux em repouso, com o ombro girado e com a coluna girada. <!--figura img/r_ossos.png-->
*Lux de verdade. Em dourado, os ossos que foram junto. No meio giramos só o ombro; à direita, só a coluna, e foram os dois braços, a cabeça e o cajado.*

Isso muda o jeito de trabalhar: **comece pela raiz**. Primeiro a bacia, depois a coluna, a cabeça e por último as mãos. Quem começa pelas mãos refaz tudo quando a bacia se mexe.

Existe o caminho contrário: você diz onde a mão deve estar e a conta descobre o ombro e o cotovelo. Chama-se **cinemática inversa** (*IK*). O nome do caminho normal é cinemática direta (*FK*). Pé no chão se faz com IK; braço que balança, com FK. O arquivo final só guarda giros: o jogo não refaz a IK.

## Espaço local e espaço do mundo

![A mão vista a partir do chão e a partir do cotovelo](img/espaco.svg)
*A mesma mão. "Mundo" mede a partir do chão. "Local" mede a partir do osso pai.*

O `.anm` grava tudo em espaço local. Por isso "a mão está parada no arquivo" não quer dizer que ela está parada na tela: o ombro pode estar girando.

Na dúvida, pergunte: *isto precisa ficar parado em relação ao chão ou em relação ao corpo?* Pé que apoia: ao chão. Mão no quadril: ao corpo.

## Eixos e unidades

![Eixos da Forja: Z para cima, menos Y para a frente, X para a esquerda do campeão](img/eixos.svg)
*Decore o lado direito da figura. Metade dos erros de quem começa é sinal trocado.*

"Esquerda" é sempre a do campeão, não a sua. Se ele olha para você, a esquerda dele está à sua direita.

## Pose de repouso

![A malha em T e a mesma malha numa pose](img/pose_repouso.svg)
*O artista modela o corpo de braços abertos, porque assim dá para pintar e pesar cada parte. Essa é a pose de repouso (bind pose).*

A pose de repouso é a régua. Todo osso é gravado na malha em relação a ela. Se você move um osso *na pose de repouso* sem refazer a malha, a skin inteira entorta em todos os clipes.

## Quadro, tempo e chave

![Linha do tempo com cinco chaves e vinte e cinco quadros](img/tempo.svg)
*Losango: pose que alguém decidiu. Bolinha: pose que a curva calculou entre duas decisões.*

Animação é uma sequência de fotos. O jogo usa **30 quadros por segundo**: um quadro dura 33 milésimos. Decore três conversões:

| Quadros | Tempo | Serve para |
|---|---|---|
| 3 | 0,1 s | o menor gesto que se percebe como gesto |
| 9 | 0,3 s | do começo de um ataque típico até a batida |
| 30 | 1 s | uma respiração curta, dois passos de corrida |

Uma **chave** (*keyframe*) é uma pose com hora marcada. Você escreve cinco ou seis e o resto é conta. Mais chaves não é melhor: cada uma é uma chance a mais de errar o ritmo.

O arquivo também diz a quantos quadros por segundo foi feito. A comunidade documentou que o motor não usa esse campo: ele avança um quadro a cada `mTickDuration`, que vale 1/30 s se ninguém disser outra coisa. Quer um clipe mais lento? Faça mais quadros.

## Ligar as chaves: interpolação

![As mesmas chaves ligadas por degraus, por retas e por curva](img/interpolacao.svg)
*O nome é interpolação (interpolation). Repare nas quinas do meio: em cada chave o movimento muda de rumo de uma vez.*

A Forja liga as poses com curva. O arquivo comprimido do jogo também: usa uma curva chamada Catmull-Rom, que passa por todas as chaves *([código de quem leu o formato](https://raw.githubusercontent.com/LeagueToolkit/league-toolkit/main/crates/ltk_anim/src/asset/compressed/evaluate.rs), comunidade)*.

## Ler uma curva

![Quatro curvas: reta, começa devagar, termina devagar, passa e volta](img/curvas.svg)
*Cubra o gráfico e olhe só os pontos laranja. Você já consegue dizer qual parece máquina e qual parece vivo.*

O que mais importa não é onde o movimento vai: é o **espaço entre os quadros**. Dois animadores com as mesmas poses e espaços diferentes fazem duas animações diferentes.

## Velocidade, aceleração e tranco

![Posição, velocidade, aceleração e tranco de dois movimentos](img/derivadas.svg)
*As duas colunas vão do mesmo lugar ao mesmo lugar no mesmo tempo. A da esquerda parece quebrada, e a linha de cima quase não conta por quê.*

- **Posição** é onde está.
- **Velocidade** é quanto a posição muda por segundo.
- **Aceleração** é quanto a velocidade muda. É ela que dá sensação de peso e força.
- **Tranco** (*jerk*) é quanto a aceleração muda. Pico de tranco é susto.

Nem todo tranco é defeito. Na batida de um martelo ele é o que você quer. No meio de uma corrida, é tremor. Julgue pela hora em que aparece.

## Quaternion, sem susto

Giro parece fácil de guardar em três ângulos (para a frente, para o lado, em torno). O problema é que três ângulos travam em certas posições e dão caminhos estranhos no meio. Por isso o arquivo usa **quaternion**: quatro números que descrevem *um eixo e quanto se gira em torno dele*.

![Um giro é um eixo e um ângulo; entre duas poses há um caminho curto e um longo](img/quaternion.svg)
*Você nunca vai escrever um quaternion à mão. Só precisa saber do lado direito: existem dois caminhos entre duas poses.*

O único defeito que você vai ver é este: o braço dá uma volta inteira por trás em um quadro. É o caminho longo. As funções da Forja escolhem o curto; se você juntar dados de fontes diferentes, confira. A conta de andar por esse caminho em velocidade constante se chama *slerp* e vem de [Shoemake, 1985](https://doi.org/10.1145/325334.325242).

## Exercício

Abra uma animação e desenhe o gráfico da mão num papel, só no olho:

```
./f base ver darius Attack1:0,2,4,5,6,7,8,10,12,15 --vistas jogo,lado --saida darius.png
```

Marque onde a mão quase para e onde ela é mais rápida. Compare com a figura abaixo, calculada do arquivo.

![Velocidade da mão de Darius no ataque, quadro a quadro](img/real_golpe.svg)
*Entre os quadros 5 e 6 a mão quase para. Dois quadros depois está no máximo. É daí que vem a força do golpe.*
