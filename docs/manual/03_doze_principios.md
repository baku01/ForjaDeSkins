# 3. Os 12 princípios

**No fim deste capítulo você vai saber** dar nome ao que faz um clipe funcionar, achar cada princípio num clipe da Riot e saber o que medir quando ele falta.

![Os doze princípios, cada um num desenho pequeno](img/doze.svg)
*Vieram dos animadores da Disney nos anos 1930 e foram levados para o 3D por [John Lasseter, da Pixar, em 1987](https://www.ics.uci.edu/~fowlkes/class/ics162/exercises/lasseter.pdf).*

Eles não são regras de qualidade. São respostas a uma pergunta: *como faço alguém acreditar que este desenho pensa, pesa e decide?*

Vários aparecem juntos neste golpe da Poppy:

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Poppy: agacha, ergue o martelo, bate; o martelo cresce no golpe. <!--figura img/r_poppy.png-->
*Quadro 3: ela agacha (antecipação). Quadro 14: corpo todo numa linha (exagero). Quadro 16: o martelo fica maior e mais comprido (esticar) e o corpo desaba. O cabelo chega por último (continuação).*

Em cada princípio abaixo: **o que é**, **como se faz**, **na Riot**, **erro comum** e **como medir**. Os números são calculados, no formato explicado no [índice](README.md).

## 1. Esticar e achatar (*squash and stretch*)

- **O que é.** O corpo muda de forma com a força: comprime no choque, alonga na velocidade.
- **Como se faz.** Afaste o osso filho do pai por um ou dois quadros, no momento mais rápido.
- **Na Riot.** O membro que mais estica chega a <!--n ataque.strain_max%-->3 – 36 – 93<!--/n--> % a mais no ataque. O capítulo 8 é só disso.
- **Erro comum.** Segurar a pose esticada. Quem vê o membro comprido vê um defeito.
- **Como medir.** `./f deforma NOME attack1`.

## 2. Antecipação (*anticipation*)

- **O que é.** Ir um pouco para trás antes de ir para a frente. Avisa o olho e carrega a força.
- **Como se faz.** Bacia e peito viram para longe do alvo; o peso vai para o pé de trás. Em jogo ela é curta, porque quem clicou quer resposta.
- **Na Riot.** A mão recua <!--n ataque.antecipa-->0 – 14 – 44<!--/n--> % da altura, durante <!--n ataque.antecipa_ms-->0 – 167 – 267<!--/n--> ms. O 10º campeão quase não recua: ataca saindo do parado.
- **Erro comum.** Aumentar o *tempo* do preparo para dar força. Aumente a *distância* no mesmo tempo.
- **Como medir.** `prepara` em `./f ritmo`; `antecipa` em `./f base relatorio`.

## 3. Encenação (*staging*)

- **O que é.** A pose diz uma coisa só, e dá para entender só pela sombra.
- **Como se faz.** Afaste do tronco o que importa. Escolha a pose olhando pela câmera do jogo.
- **Na Riot.** A área da silhueta muda <!--n fixo.silhueta_vezes-->seis<!--/n--> vezes mais no ataque do que no parado.
- **Erro comum.** Compor de frente, no programa 3D, e descobrir depois que de cima a mão fica na frente do peito.
- **Como medir.** `./f tela NOME attack1 --medir`, linha "silhueta que muda em 0,1 s".

## 4. Direto ou pose a pose (*straight ahead, pose to pose*)

- **O que é.** Dois jeitos de trabalhar: desenhar um quadro atrás do outro, ou decidir as poses importantes e preencher o meio.
- **Como se faz.** Para o corpo, pose a pose. Para cabelo, capa e fumaça, direto: o quadro seguinte depende do anterior.
- **Na Riot.** Quem trabalha lá descreve três poses claras por ataque: preparo, golpe e continuação ([Riven e Yasuo, 2017](https://web.archive.org/web/2018id_/https://nexus.leagueoflegends.com/en-us/2017/07/animating-order-and-chaos/)). O arquivo confirma: no ataque as chaves têm intervalos bem desiguais; na corrida, regulares.
- **Erro comum.** Uma chave a cada cinco quadros, por igual. Vira metrônomo.
- **Como medir.** `chaves_desigual` no relatório.

## 5. Continuação e sobreposição (*follow through, overlapping action*)

- **O que é.** Duas coisas parecidas. *Continuação*: o corpo não para no ponto, passa e volta. *Sobreposição*: as partes não chegam todas juntas.
- **Como se faz.** Uma pose depois da batida, mais longe, e só então a pose que assenta. Nas partes soltas, atraso.

![Curvas das partes do corpo: todas juntas à esquerda, escalonadas à direita](img/sobreposicao.svg)
*À esquerda, um boneco de lata. À direita, um corpo. Mas não exagere no ataque.*

- **Na Riot.** A mão passa do ponto <!--n ataque.passa-->2 – 14 – 40<!--/n--> % da altura, e o corpo leva <!--n ataque.assenta_ms-->217 – 867 – 1.767<!--/n--> ms para assentar. Já o atraso médio entre as partes é de <!--n ataque.sobreposicao-->15 – 35 – 92<!--/n--> ms no ataque e <!--n corre.sobreposicao-->66 – 146 – 226<!--/n--> ms na corrida. **No golpe tudo chega quase junto; é na corrida que as partes se soltam.**
- **Erro comum.** Atrasar tudo no ataque porque o livro mandou. O golpe fica mole.
- **Como medir.** `sobreposicao`, `passa`, `assenta_ms`.

## 6. Entrada e saída suaves (*slow in, slow out*)

- **O que é.** Nada pesado começa ou para de repente.
- **Como se faz.** Quadros juntos perto das poses, separados no meio (figura das curvas, [capítulo 2](02_fundamentos.md)).
- **Na Riot.** O gesto do meio é simétrico, com o pico na metade. O que muda é quão pontudo ele é: mais no ataque, menos na corrida.
- **Erro comum.** Suavizar também a batida. Bater é justamente não desacelerar antes.
- **Como medir.** `entra_suave` e `forma_vel`.

## 7. Arcos (*arcs*)

- **O que é.** Braço preso no ombro só sabe andar em curva.

![A mão em linha reta e a mão em arco](img/arcos.svg)
*No desenho da esquerda o braço encolhe no meio do caminho. Isso aparece no jogo como "tem alguma coisa estranha".*

- **Como se faz.** Gire ossos em vez de arrastar mãos. Se usou alvo de mão, acrescente uma chave no meio, fora da reta.
- **Na Riot.** No ataque a mão percorre <!--n ataque.arco_corda-->1,45 – 1,95 – 2,49<!--/n--> vezes a distância em linha reta.
- **Erro comum.** Alisar o arco até tirar a quina da batida.
- **Como medir.** `arco_corda`; `./f arcos NOME attack1`.

## 8. Ação secundária (*secondary action*)

- **O que é.** Um gesto menor que comenta o principal: a outra mão que se fecha, a capa que assenta.
- **Como se faz.** Pergunte o que o personagem sente enquanto faz a ação. Ponha isso na mão livre, na boca ou na cauda.
- **Na Riot.** Cabelo e pano devem ao corpo mais da metade do que fazem. O próprio é tempero.
- **Erro comum.** A capa roubar a cena. Se a pessoa lembra da capa e não do golpe, diminua a capa.
- **Como medir.** `./f qualidade`, medida `mando`: quanto do movimento é do corpo.

## 9. Tempo (*timing*)

- **O que é.** Quantos quadros cada coisa leva. O mesmo desenho em 4 quadros é um tapa; em 12, um carinho.
- **Como se faz.** Marque primeiro a batida, porque ela tem hora certa: é quando o dano sai. Distribua o resto em volta.
- **Na Riot.** A batida vem em <!--n ataque.bate_ms-->200 – 300 – 400<!--/n--> ms; o golpe em si dura <!--n ataque.golpe_ms-->126 – 167 – 200<!--/n--> ms.
- **Erro comum.** Mudar a hora da batida. O jogo solta o dano na hora dele e o soco chega atrasado.
- **Como medir.** `./f ritmo NOME attack1`.

## 10. Exagero (*exaggeration*)

- **O que é.** Ir além do real para parecer real. Um golpe filmado de gente parece fraco num boneco.
- **Como se faz.** Ache a ideia da pose e leve só ela mais longe.
- **Na Riot.** No ataque o peito gira <!--n ataque.peito_gira-->39 – 129 – 198<!--/n--> graus. Uma pessoa não faria os maiores.
- **Erro comum.** Exagerar tudo por igual. Vira barulho.
- **Como medir.** Compare com o original em `./f folha NOME attack1 --contra`. Os números não separam exagero bom de ruim.

## 11. Desenho sólido (*solid drawing*)

- **O que é.** O corpo tem volume e peso de qualquer lado que se olhe.
- **Como se faz.** Evite "gêmeos": os dois braços na mesma altura, os dois joelhos com a mesma dobra. Torça bacia contra peito.
- **Na Riot.** Quase nenhuma pose de golpe é simétrica.
- **Erro comum.** Pose linda de frente que de lado é uma tábua.
- **Como medir.** Olhe a folha com `--vistas jogo,lado,frente`.

## 12. Apelo (*appeal*)

- **O que é.** Vontade de continuar olhando. Vale para o vilão também.
- **Como se faz.** Uma ideia clara por clipe e uma atitude que só esse personagem teria.
- **Como medir.** **Não se mede.** Quem disser que mede está medindo outra coisa.

## Onde a Riot contraria o livro

*Calculado, nas medianas dos campeões.*

1. **A pausa vem depois do golpe, não antes.** Só <!--n fixo.segura_antes-->18<!--/n--> % dos ataques congelam 0,1 s ou mais no preparo. Metade fica quase imóvel por <!--n ataque.segura_depois_ms.meio-->100<!--/n--> ms ou mais depois de bater. Um texto da própria Riot conta que o preparo da Xayah é segurado por cinco quadros: existe, mas não é o costume.
2. **"Bacia, depois peito, depois mão" é tendência.** No ataque a bacia sai uns <!--n fixo.bacia_peito_ms-->2<!--/n--> ms antes do peito e a mão uns <!--n fixo.peito_mao_ms-->20<!--/n--> ms depois, menos de um quadro. Conte com <!--n fixo.ordem_contra-->um em cada dez<!--/n--> campeões fazendo o contrário.
3. **Bacia e ombro só giram em sentidos opostos na corrida.** No ataque giram juntos; a torção vem de o peito girar mais.
4. **Quase ninguém afina o que estica.** Ver o [capítulo 8](08_esticar_e_achatar.md).

## Exercício

Escolha um princípio. Abra três ataques de campeões diferentes e ache o quadro em que ele aparece mais forte:

```
./f base ver braum Attack1:0,3,5,7,9,12,16,24 --saida braum.png
./f base ver missfortune Attack1:0,3,5,7,9,12,16,24 --saida mf.png
./f base ver nautilus Attack1:0,5,10,14,16,18,24,34 --saida nautilus.png
```

Anote o quadro e a parte do corpo. Se os três quadros forem no mesmo ponto do clipe, você achou uma regra de tempo. Se não forem, achou personalidade.
