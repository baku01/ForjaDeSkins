# 5. Receitas passo a passo

**No fim deste capítulo você vai saber** montar os clipes que todo campeão precisa, quadro a quadro, e em que ordem trabalhar em cada um.

Todas as receitas seguem a mesma ordem:

1. Diga numa frase o que o jogador precisa entender.
2. Olhe o clipe original em quinze quadros. Copie **o tempo e a leitura**, nunca o movimento.
3. Escreva só as três ou quatro poses principais.
4. Olhe pela câmera do jogo. Só siga quando elas se entendem paradas.
5. Arrume o tempo. Depois pés, partes soltas e detalhes.

Os quadros das receitas são ponto de partida (*ofício*), a 30 por segundo. O original do seu campeão manda mais do que eles.

## Parado (*idle*)

**A frase:** "estou vivo, e é assim que eu sou".

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Miss Fortune parada em quatro quadros, e o corpo pintado por quanto cada ponto anda. <!--figura img/r_parado.png-->
*No último painel, laranja é onde mais anda. Os pés não saem do lugar; as armas são as que mais viajam. O corpo respira e a ponta conta.*

| Quadro | Pose |
|---|---|
| 0 | peso num pé, contraposição, olhar com alvo |
| 30 | peito sobe 1 cm, ombros abrem, bacia vai 1 a 2 cm para o outro lado |
| 60 | ponto mais baixo da respiração; a ponta da arma ou da cauda ainda vem chegando |
| 90 | igual ao 0, na pose **e na velocidade** |

![Três laços: um salta, um dá solavanco, um fecha](img/laco.svg)
*O do meio engana: o último quadro é igual ao primeiro e mesmo assim dá um solavanco, porque o movimento inverte de repente.*

- O clipe do meio da Riot dura <!--n parado.s.meio-->2,9<!--/n--> s, e a bacia sobe e desce <!--n parado.quadril_sobe.meio-->4,0<!--/n--> % da altura. É pouco. Quem começa quase sempre exagera.
- Faça cada parte respirar em tempo diferente, mas todas com um número inteiro de voltas no clipe. Senão não fecha.
- **Teste:** `./f video NOME idle1` repete o clipe. Se você acha a emenda, ela está errada.

## Andar

**A frase:** "tenho tempo".

O livro define andar por um momento com os dois pés no chão. No LoL isso quase não existe: o campeão do meio tem duplo apoio <!--n fixo.duplo_apoio-->zero<!--/n--> *(calculado; o corte do que conta como apoio pesa nesse número)*. O que faz parecer caminhada aqui é passo mais curto, tronco mais em pé e menos sobe e desce.

Use as quatro poses da corrida, abaixo, com três mudanças: joelho mais baixo, pés mais perto do chão e braço que não passa da altura da cintura.

## Correr

**A frase:** "vou para lá", dita por esse personagem e por mais ninguém.

![As quatro poses da corrida e a altura da bacia](img/ciclo_corrida.svg)
*Decore a linha azul, não as pernas. A bacia desce depois do contato e só sobe na passagem. Perna certa com bacia errada é boneco de pau.*

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Garen nas mesmas quatro poses. <!--figura img/r_corrida_garen.png-->
*Garen, Run_Base. O contato do pé esquerdo é no quadro 5; o do direito, no 19: catorze quadros por passo.*

![Altura dos pés e da bacia do Garen no ciclo](img/real_corrida.svg)
*O mesmo clipe em gráfico. O fundo da bacia vem dois quadros depois do contato.*

Ordem de trabalho, para um ciclo de 28 quadros:

| Quadro | Pose | O que decidir |
|---|---|---|
| 0 | **contato** do pé esquerdo | passada, inclinação do tronco |
| 2 | **descida** | a bacia no ponto mais baixo; o joelho dobra e segura o peso |
| 5 | **passagem** | a bacia em cima do pé; o outro joelho passa |
| 9 | **subida** | o pé de trás empurra; a bacia no alto |
| 14 | contato do pé direito | espelhe a perna, **não** o corpo inteiro |
| 28 | igual ao 0 | |

1. **Bacia primeiro.** Sobe e desce, vai para o lado do pé que apoia, gira junto com a perna da frente.
2. **Pés.** No chão, andam para trás na velocidade do chão. No ar, sobem e voltam.

![O pé que apoia anda para trás com o chão](img/pe_no_chao.svg)
*O clipe é gravado sem sair do lugar. Se o pé anda para trás mais devagar que o chão, ele desliza; mais depressa, patina.*

3. **Peito contra a bacia.** Um para um lado, outro para o outro. É a única hora em que a Riot faz isso com força.
4. **Cabeça estável.** Gira menos que o peito. O olhar fica no caminho, não no chão.
5. **Braços por último.** Fecham na frente, abrem atrás.

Números da corrida *(calculados; esteira e apoio, estimados)*: cada pé fica no chão <!--n marcha.corre.apoio%-->16 – 29 – 42<!--/n--> % do ciclo, são <!--n marcha.corre.cadencia-->1,70 – 2,00 – 2,53<!--/n--> passos por segundo e a bacia sobe e desce <!--n corre.quadril_sobe-->9 – 18 – 43<!--/n--> % da altura.

**Personalidade mora aqui.** A corrida é o clipe que mais se vê no jogo.

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Illaoi, Teemo e Nautilus correndo. <!--figura img/r_corridas.png-->
*Mesma ação, três pessoas. Illaoi anda como dona do lugar, tronco em pé. Teemo pula inclinado, com a cabeça à frente. Nautilus mal tira os pés do chão.*

## Correr rápido

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Ekko correndo e correndo com velocidade extra. <!--figura img/r_rapida.png-->
*Em cima, a corrida normal. Embaixo, a rápida: mais inclinado, passada mais longa, espada para a frente. A pose muda, não só a velocidade.*

No arquivo da Riot, a corrida rápida do campeão do meio não anda mais depressa: a cadência é <!--n rapido.cadencia-->0,8<!--/n--> da normal e a passada, <!--n rapido.passada-->1,4<!--/n--> vez. Quem acelera o clipe em jogo é o motor. Não aperte o mesmo ciclo em menos quadros. Desenhe outro, com mais tempo no ar.

Alinhe os contatos com os da corrida normal: o pé esquerdo toca na mesma fração do ciclo. O capítulo 6 explica por quê.

## Ataque

**A frase:** "eu bati **nisso**".

![As fases do ataque e a velocidade da mão](img/tempo_ataque.svg)
*Cinco fases. A curva azul importa mais que os nomes: sobe um pouco, quase para, dispara, morre depressa.*

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Darius atacando em sete quadros. <!--figura img/r_ataque_darius.png-->
*Quadro 4: abre os braços. Quadro 6: a mão já quase parou, machado no alto. Quadro 8: a batida. Quadro 15: a pose que o olho leva para casa.*

| Fase | Quadros | O que acontece | Erro que se vê |
|---|---|---|---|
| **preparo** | 0 a 5 | peso no pé de trás, peito vira para longe, mão no ponto mais distante | começar da pose parada e gastar três quadros saindo dela |
| **golpe** | 5 a 8 | bacia empurra, peito segue, a mão cruza | mão que chega antes do corpo |
| **batida** | 8 | mão mais rápida; é a hora do dano | batida fora da hora do original |
| **passa** | 9 a 13 | a arma leva o corpo além do ponto | parar seco no alvo |
| **segura** | 13 a 24 | quase imóvel, na pose mais legível | pose bonita por 2 quadros: ninguém vê |
| **volta** | 24 ao fim | devolve à espera | voltar em linha reta, tudo junto |

- O quadro 0 já é preparo. O jogo mistura a entrada com o que estava tocando.
- O jogador pode cortar o clipe com outra ordem logo depois da batida. O que é essencial vem antes ou no máximo até ali.
- Um texto da Riot sobre a Xayah descreve ataques a 30 quadros por segundo, com interrupção liberada por volta do quadro 10 ([On Animating Xayah, 2017](https://web.archive.org/web/2018id_/https://nexus.leagueoflegends.com/en-us/2017/05/dev-on-animating-xayah/)).
- **Segundo ataque:** comece onde o primeiro terminou e venha pelo outro lado. Dois ataques iguais em sequência viram máquina de costura.

O capítulo 12 faz um ataque inteiro, com código.

## Magia

**A frase:** depende do verbo. Atirar, puxar, marcar, explodir, proteger. Escreva o verbo antes da pose.

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Ezreal disparando o Q. <!--figura img/r_magia.png-->
*A magia do Ezreal tem 13 quadros e o disparo sai no 2. Repare no que vem depois: o corpo recolhe e gira, e o fim já serve para continuar correndo.*

- Magia que dispara rápido não tem espaço para preparo. Comece **na** pose de preparo e gaste os quadros no depois.
- A mão mais rápida, o efeito e o dano contam a mesma história. O efeito acende um pouco antes da mão chegar ([capítulo 10](10_efeitos.md)).
- Magia que fica (canalizada) são três clipes: entrar, laço e sair.
- Pode ser lançada andando? Então as pernas talvez venham de outra trilha. Olhe o grafo antes de desenhar pernas que ninguém vai ver.

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Lee Sin no chute, com a trança seguindo. <!--figura img/r_tranca.png-->
*Lee Sin faz tudo em dez quadros. Cada quadro é uma silhueta diferente, e nenhuma se confunde com a vizinha. A trança conta de onde o corpo veio.*

## Virada

**A frase:** "ah, é para lá".

O motor gira o corpo por você em cerca de um décimo de segundo. O que você desenha é o gesto por cima. Receita no [capítulo 9](09_olhar_e_viradas.md).

## Parada (*run to idle*)

**A frase:** "cheguei".

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Ezreal freando em sete quadros. <!--figura img/r_parada.png-->
*Começa no ar, no meio de um passo. O pé da frente trava, a bacia continua e desce, e só então ele se levanta e arruma o cabelo.*

| Quadro | Pose |
|---|---|
| 0 | perto de um quadro qualquer da corrida, de preferência um contato |
| 4 | o pé da frente trava **à frente** do corpo; a bacia ainda anda |
| 10 | bacia no fundo, tronco passa por cima do pé |
| 18 | volta e passa um pouco para trás |
| 30 ao fim | assenta; cabeça, cabelo e capa terminam depois |

O último quadro tem de ser **igual** ao primeiro do parado. Na Riot, quem chega antes ao parar é o quadril e as pernas; braços e cabeça vêm <!--n fixo.freia_quadros-->de 1 a 5<!--/n--> quadros depois *(calculado; o tanto depende de como se define "chegar"; é tendência: de <!--n fixo.freia_contra-->um em dezesseis a um em três<!--/n--> campeões fazem o contrário, conforme o par de partes)*.

## Morte

**A frase:** "acabou", dita com o peso desse corpo.

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Garen morrendo em sete quadros. <!--figura img/r_morte.png-->
*A espada cai primeiro. Ele ainda resiste, bambeia, o joelho cede, e a queda mesmo leva cinco quadros. Depois, nada se mexe.*

1. Reação ao golpe, forte, no primeiro quadro. Para a morte a Riot quase nunca usa mistura: entra seco.
2. Uma tentativa de ficar de pé. É ela que dá pena.
3. O apoio falha: **um** joelho, não os dois.
4. Queda rápida. A gravidade não tem entrada suave longa.
5. Um quique pequeno e o silêncio. Mão ou capa terminam por último.

Fique dentro do espaço que o original ocupava. Corpo que cai para longe parece ter sido jogado.

## Emote

**A frase:** é a única hora em que o personagem fala com o jogador.

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Fizz dançando em sete quadros. <!--figura img/r_emote.png-->
*O tronco mal sai do lugar; quem dança são as orelhas e o quadril.*

- É o lugar do capricho: dura <!--n emote.s-->2,6 – 4,4 – 6,2<!--/n--> s e quase não tem limite de jogo.
- Escolha uma piada só. Escreva começo, virada e fim.
- Laço de dança: marque a batida da música em quadros. A 120 batidas por minuto são 15 quadros por batida.
- Pés que pisam valem mais que tronco que balança.

## Retorno à base (*recall*)

**A frase:** "uma historinha de oito segundos".

O tempo do retorno é do jogo, não seu; a skin não o muda. Divida em quatro partes: chama a peça, brinca com ela, algo dá errado ou certo, vai embora no ponto alto. A pose final precisa funcionar congelada, porque o efeito de saída a cobre. Interrupção acontece a toda hora: a historinha precisa aguentar ser cortada em qualquer ponto.

## Exercício

Anime só a **bacia** de uma corrida: uma bolinha que sobe, desce e vai de um lado ao outro, 28 quadros, fechando o laço. Se a bolinha já parece correr, o resto vai ser fácil. Se não parece, perna nenhuma resolve.
