# 6. Trocas entre clipes

**No fim deste capítulo você vai saber** por que dois clipes bons fazem um tranco quando se encontram, e quais são os três consertos, na ordem certa.

Quase todo principiante cuida dos clipes e esquece as emendas. Só que o jogador não vê clipes. Ele vê "corri, parei, bati, corri".

## A regra da mistura

Quando o jogo troca de clipe, ele não corta. Por um tempo curto toca os dois e passa de um para o outro.

![O ângulo de um osso durante a mistura, e a velocidade dele](img/mistura.svg)
*Em cima, a posição: nenhuma quebra. Embaixo, a velocidade: dois degraus. O olho sente a linha de baixo.*

A regra que a comunidade documentou é esta:

```
peso    = tempo desde a troca ÷ duração da mistura       vai de 0 a 1, em linha reta
posição = (1 − peso) × clipe que sai + peso × clipe que entra
giro    = o mesmo, pelo caminho curto
duração = a que estiver na tabela do grafo, ou 0,2 s se o par não estiver lá
```

Não existe curva suave escondida. Em vídeo de jogo real deu para medir uma troca, a da Lux entre parado e corrida, e ela seguiu essa reta *(estimado; um campeão só)*.

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Lux do parado à corrida, em cinco misturas. <!--figura img/r_mistura.png-->
*Olhe a perna que levanta em 50 %. Ninguém desenhou essa pose: é uma conta. Aqui saiu aceitável porque as duas poses eram parecidas.*

O tamanho do degrau de velocidade é uma conta que você faz de cabeça:

> **degrau = distância entre as poses ÷ duração da mistura**

Só há duas saídas: poses mais perto, ou mistura mais longa. A mistura longa atrasa a resposta ao jogador. Por isso, **primeiro aproxime as poses**.

## O que a Riot faz em cada troca

Calculado simulando <!--n geral.trocas-->206.583<!--/n--> trocas com a regra acima. O campeão do meio:

| Troca | Conjuntos com clipe de passagem | Giro médio entre as poses | Giro da mão | Pico de velocidade, contra o normal |
|---|---|---|---|---|
| parado → corre | <!--n troca.parado>corre.passagem-->30<!--/n--> % | <!--n troca.parado>corre.giro-->23<!--/n-->° | <!--n troca.parado>corre.mao-->42<!--/n-->° | <!--n troca.parado>corre.pico-->1,8<!--/n-->× |
| corre → parado | <!--n troca.corre>parado.passagem-->62<!--/n--> % | <!--n troca.corre>parado.giro-->23<!--/n-->° | <!--n troca.corre>parado.mao-->39<!--/n-->° | <!--n troca.corre>parado.pico-->1,9<!--/n-->× |
| parado → ataque | <!--n troca.parado>ataque.passagem-->0<!--/n--> % | <!--n troca.parado>ataque.giro-->20<!--/n-->° | <!--n troca.parado>ataque.mao-->44<!--/n-->° | <!--n troca.parado>ataque.pico-->1,8<!--/n-->× |
| ataque → parado | <!--n troca.ataque>parado.passagem-->32<!--/n--> % | <!--n troca.ataque>parado.giro-->16<!--/n-->° | <!--n troca.ataque>parado.mao-->34<!--/n-->° | <!--n troca.ataque>parado.pico-->3,2<!--/n-->× |
| ataque → corre | <!--n troca.ataque>corre.passagem-->28<!--/n--> % | <!--n troca.ataque>corre.giro-->26<!--/n-->° | <!--n troca.ataque>corre.mao-->50<!--/n-->° | <!--n troca.ataque>corre.pico-->2,2<!--/n-->× |
| magia → corre | <!--n troca.magia>corre.passagem-->45<!--/n--> % | <!--n troca.magia>corre.giro-->27<!--/n-->° | <!--n troca.magia>corre.mao-->55<!--/n-->° | <!--n troca.magia>corre.pico-->2,0<!--/n-->× |

Quatro lições:

1. **Entrar no golpe é seco. Sair dele é cuidado.** O jogador apertou o botão e quer ver já.
2. **Parar merece mais trabalho que arrancar.**
3. **A mão viaja <!--n fixo.mao_vezes-->o dobro<!--/n--> do corpo.** É nela que o tranco aparece primeiro. Olhe para ela.
4. **Para a morte não há mistura.** O tempo escrito é zero em <!--n fixo.morte_seca-->92 a 97<!--/n--> % dos pares *(extraído)*.

## Conserto 1: aproximar as poses

Termine o ataque numa pose que já serve para correr: peso à frente, um pé no ar, mão a meio caminho. Você não muda o golpe, só os últimos cinco quadros. É de graça e resolve metade dos casos *(ofício)*.

## Conserto 2: o clipe de passagem

![Mistura direta contra mistura com clipe de passagem](img/passagem.svg)
*Embaixo, alguém desenhou a freada. O jogo ainda mistura duas vezes, mas cada mistura tem pouco a fazer.*

Um **clipe de passagem** (*transition clip*) é uma animação que ninguém pede pelo nome. A tabela de misturas do grafo a põe no meio da troca.

O ganho está na **saída**. Em corre → parado, a distância média é de <!--n troca.corre>parado.giro-->23<!--/n-->° na troca direta. Com passagem, <!--n troca.corre>parado.entra-->18<!--/n-->° ao entrar nela e só <!--n troca.corre>parado.sai-->1,1<!--/n-->° ao sair. Daí a regra:

> **O último quadro da passagem é igual ao primeiro quadro do clipe seguinte.** O primeiro quadro só precisa estar perto da pose mais provável.

### Quem chega primeiro

Na mistura, todos os ossos têm o mesmo peso e chegam juntos. Na passagem desenhada, cada parte tem hora. Calculado. "Chegar" foi medido de três maneiras: a tabela traz da menor à maior diferença, e a votação da menos favorável. É tendência, não lei:

| Ao fazer | Chega antes | Do que | Quanto antes | Campeões a favor e contra |
|---|---|---|---|---|
| parar de correr | quadril | mão | <!--n ordem.sai_da_corrida.quadril.mao.ms-->67 a 167<!--/n--> ms | <!--n ordem.sai_da_corrida.quadril.mao.votos-->68 contra 33<!--/n--> |
| parar de correr | joelho | cabeça | <!--n ordem.sai_da_corrida.joelho.cabeca.ms-->108 a 167<!--/n--> ms | <!--n ordem.sai_da_corrida.joelho.cabeca.votos-->75 contra 31<!--/n--> |
| parar de correr | pé | mão | <!--n ordem.sai_da_corrida.pe.mao.ms-->33 a 133<!--/n--> ms | <!--n ordem.sai_da_corrida.pe.mao.votos-->69 contra 35<!--/n--> |
| sair da magia | peito | mão | <!--n ordem.sai_da_magia.peito.mao.ms-->33 a 117<!--/n--> ms | <!--n ordem.sai_da_magia.peito.mao.votos-->60 contra 26<!--/n--> |
| sair da magia | cabeça | mão | <!--n ordem.sai_da_magia.cabeca.mao.ms-->33 a 133<!--/n--> ms | <!--n ordem.sai_da_magia.cabeca.mao.votos-->58 contra 26<!--/n--> |

- **Ao parar, o corpo freia por baixo.** Bacia e pernas acham o lugar; braços e cabeça ainda estão chegando.
- **Ao sair da magia, tronco e cabeça já voltaram** e a mão ainda termina o gesto.
- **Ao sair do ataque e ao começar a correr não há ordem comum.** Escolha pelo personagem.
- A passagem não é um atalho. As juntas passeiam: giram de <!--n fixo.passeia-->2,8 a 6,5<!--/n--> vezes o que separa a primeira pose da última. Ela é uma pequena atuação, com ida e volta.

## Conserto 3: a fase da passada

Trocar de uma corrida para outra tem um problema próprio: em que ponto do passo a segunda começa?

![Duas corridas em fase e fora de fase](img/fase.svg)
*Embaixo, um clipe quer o pé esquerdo à frente e o outro quer o direito. No meio da mistura não há passo nenhum.*

O grafo tem o **grupo de sincronia** (*sync group*): os clipes do mesmo grupo entram no tempo do anterior em vez de recomeçar. Mas só isso resolve pouco. O pé que apoia escorrega **a mais**, em % da altura:

| Como a segunda corrida entra | Escorrega a mais |
|---|---|
| recomeça do zero | <!--n fase.todas.zero-->10,8<!--/n--> |
| ao acaso | <!--n fase.todas.acaso-->9,6<!--/n--> |
| no mesmo tempo do clipe anterior | <!--n fase.todas.tempo-->6,9<!--/n--> |
| na mesma fração do ciclo | <!--n fase.todas.fracao-->7,2<!--/n--> |
| na mesma fração **e com as passadas alinhadas no desenho** | **<!--n fase.todas.fixo-->2,9<!--/n-->** |

Leia assim: ligar a sincronia corta cerca de um terço, e em <!--n fase.todas.tempo_piora_em-->39<!--/n--> campeões até piora (melhora em <!--n fase.todas.tempo_melhora_em-->71<!--/n-->). O corte grande vem quando o **mesmo pé toca o chão no mesmo ponto do ciclo** nos dois clipes. Isso ninguém liga: desenha-se.

Então, para corrida, corrida rápida e caminhada:

1. Contato do pé esquerdo no quadro 0 de todas.
2. Contato do pé direito na mesma fração, por exemplo em metade.
3. As três no mesmo grupo de sincronia.

## Quando o jogador interrompe

Ordem nova no meio de uma mistura não dá salto de posição: o pedido novo parte da pose já misturada. O que dispara é a velocidade: numa magia que corta a saída do ataque, o pico foi de <!--n fixo.pico_cortado-->685<!--/n--> % da altura por segundo, contra <!--n fixo.pico_assentado-->306<!--/n--> depois de assentar *(simulação)*.

Você não impede a interrupção. Prepare-se para ela:

- a pose do golpe se lê já no primeiro terço do clipe;
- nenhum quadro do meio é "feio de passagem": qualquer um pode ser a última coisa vista;
- a mão não fica muito longe do corpo por muito tempo sem motivo.

## O corpo em trilhas

O jogo pode tocar dois clipes juntos, um em cada parte do corpo.

![Trilha de cima atira, trilha de baixo corre](img/trilhas.svg)
*A máscara diz quanto cada osso obedece a cada trilha. Na Riot ela costuma ser liga e desliga; em 23 % das vezes tem valores do meio na fronteira.*

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Lux pintada pela máscara de uma trilha. <!--figura img/r_mascara.png-->
*Uma máscara de verdade, da Lux. Laranja obedece à trilha de cima; azul, à de baixo. A cintura tem as duas cores misturadas, e é por isso que ela não parece cortada ao meio.*

## Na Forja

```python
from forja import grafo, animacao

# encostar o fim de um clipe na pose de chegada, em 8 quadros
T, R, S = animacao.pose_final(E, T, R, S, alvo, 8)

# trocas secas entre poses que não se encostam ganham 0,12 s; entre corridas, 0,20 s
grafo.emendas(P, b, salto, tempo=.12, ciclos=('Run', 'Run_Haste'), tempo_ciclo=.2)

# clipe com nome novo: sem isto ele nunca toca
grafo.criar_clipe(b, 'Run_To_Idle', 'Idle1', anm='assets/.../annie_run_to_idle.anm')
```

`salto` é uma função sua: recebe os arquivos de dois clipes e devolve quantos graus separam o fim de um do começo do outro. A conta já existe: `animacao.proximidade`.

Para ver a troca, e não imaginar:

```
./f video NOME --emenda run:0-20 run_to_idle idle1:0-30 --vistas jogo --lento 3
```

## Exercício

Escolha um campeão que tenha clipe de parada e compare o último quadro dele com o primeiro do parado:

```
./f base ver ezreal Run_To_Idle:0,5,10,15,45,60,118 --vistas jogo,lado --saida parada.png
./f base ver ezreal Idle1:0 --vistas jogo,lado --saida parado.png
```

São iguais? Agora ache o quadro em que a bacia já parou e a mão ainda não.
