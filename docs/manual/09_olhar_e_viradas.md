# 9. Olhar e viradas

**No fim deste capítulo você vai saber** o que o motor já faz por você quando o personagem muda de rumo, e o que sobra para desenhar.

## Olhar é pensar

Antes de um gesto, a pessoa olha. Em gente, a ordem ao virar é clara: olhos, cabeça, tronco ([estudo com pessoas andando, 2015](https://www.frontiersin.org/articles/10.3389/fnhum.2015.00312/full)). Isso você usa em todo clipe que tem tempo: parado, emote, retorno, provocação.

![Três maneiras de virar 90 graus, vistas de cima](img/olhar.svg)
*Desenhos de ofício. A do meio reparte o giro: cada parte faz um pouco, e o pescoço não quebra.*

No calor da luta, o LoL é diferente. *Calculado em clipes que giram o corpo:*

- **A cabeça e o pescoço saem antes dos ombros**, mas por menos de um quadro. É tendência clara e curtíssima.
- **Os olhos não se adiantam** à cabeça.
- **Não existe uma sequência fixa** de partes.

*(Palpite nosso: uma cabeça que avisasse antes atrasaria a resposta ao clique.)*

### Mirar é virar o corpo inteiro

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Garen girando com o alvo à frente, ao lado e atrás. <!--figura img/r_olhar.png-->
*O mesmo instante da mesma ação, com o alvo em três lugares, visto do alto. Não é a cabeça que acompanha: é tudo, com arma e pés.*

Nos campeões que miram por ângulo, a Riot grava um clipe para 0°, um para 90° de cada lado e um para 180°. O motor mistura os dois vizinhos. Ninguém desenhou 30°: é um terço do caminho até 90°.

## Quando o jogador manda virar

![Quanto falta para o rumo novo, e o gesto somado por cima](img/virada.svg)
*Azul é do motor. Laranja é seu. Quando o gesto ainda está na metade, o corpo já chegou faz tempo.*

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Garen virando 120 graus em 100 ms, visto do jogo. <!--figura img/r_giro.png-->
*A mesma virada em seis instantes. Nos primeiros 17 ms já foi um terço do caminho.*

O corpo fecha a cada instante a mesma fração do que falta. Escrito como conta:

```
falta(t) = ângulo da virada × e^(−t ÷ <!--n fixo.vira_tau-->43<!--/n--> ms)
```

*(Estimado em vídeo, em seis campeões.)* Em 0,1 s, 90 % está feito. Você não muda isso pelo clipe.

O que você desenha é um gesto **somado** por cima da corrida (clipe aditivo, *additive*): partes que ficam para trás e depois alcançam. Só <!--n fixo.vira_tem-->65<!--/n--> dos 173 campeões têm um em alguma skin. Em <!--n fixo.vira_solta-->23<!--/n--> deles **só a parte solta se mexe**.

## Receita da virada

1. **Comece pela parte solta.** É o que mais se vê de cima.
2. Grave **−90° e +90° separados**, com poses próprias. Também 180°, se quiser caprichar.
3. O primeiro quadro é o **atraso máximo**. Dali ele se desfaz em meia onda, em <!--n fixo.vira_t_faixa-->0,4 a 1,0<!--/n--> s.
4. Tronco e cabeça: <!--n fixo.vira_atraso-->12 a 30<!--/n--> graus de atraso numa virada de 90° é um bom começo. Os campeões não concordam entre si nem no lado; escolha pelo personagem.
5. Quem clica depressa nunca vê o fim do gesto. Com uma ordem a cada 0,3 s, a seguinte chega com <!--n fixo.vira_resta_300-->58<!--/n--> % dele ainda na tela. A primeira pose precisa ser boa sozinha e aguentar repetição.

Inclinar para dentro da curva, como moto, quase não existe no LoL. O caminho dobra em quina. Se quiser, é estilo seu: `inclina=6` em `virada.criar`, e use pouco.

### Na Forja

```python
from forja import virada

virada.criar(P, b, E, raiz='Root',
             corpo=[('Spine1', .3), ('Spine2', .3)],         # quanto do atraso fica em cada osso
             cabeca=[('Neck', .45), ('Head', .55)],
             pendentes=[['Capa1', 'Capa2', 'Capa3']])        # da raiz à ponta
```

Os nomes dos ossos são os do seu campeão: `./f inspecionar NOME --ossos`. Para ver, `./f folha NOME run@-90:3,4,6,8,12 --vistas jogo`: o modelo vira no quadro 4.

**A armadilha:** o clipe de virada guarda só a *diferença*. Gravar a corrida inteira nele soma duas corridas, e o boneco voa em pedaços.

## Exercício

Filme a tela do jogo no modo de treino, com o celular em câmera lenta, clicando de um lado para o outro. Conte em quantos quadros o corpo termina de virar. Depois escolha só a capa ou o cabelo e conte de novo. A diferença entre os dois números é o espaço que você tem para animar.
