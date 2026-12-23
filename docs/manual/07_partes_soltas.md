# 7. Partes soltas: cabelo, capa, cauda, asa e tentáculo

**No fim deste capítulo você vai saber** fazer uma capa que parece presa a alguém, e não colada nem com vida própria demais.

Parte solta é uma **cadeia de ossos**: três ou mais em fila, cada um preso ao anterior. Aqui cada osso se chama **gomo**.

## A ideia inteira em uma figura

![Uma cadeia em cinco instantes e o giro de cada gomo no tempo](img/cadeia.svg)
*Siga os números no topo das curvas da direita. É o mesmo movimento, chegando um pouco depois em cada gomo. Isso é uma onda.*

Três botões controlam quase tudo:

| Botão | Pergunta | Se faltar | Se sobrar |
|---|---|---|---|
| **atraso por gomo** | quanto tempo a onda leva para descer? | vara dura | cobra solta |
| **dobra** | quanto cada gomo gira? | papelão | espaguete |
| **vontade** | quanto se mexe sem o corpo mandar? | roupa colada | bicho com vida própria |

## O corpo manda

![O corpo vira, para, e a capa ainda chega](img/arrasto.svg)
*O corpo já parou no terceiro desenho. A capa passa do ponto e só então assenta. Essa sobra é metade da graça de uma capa.*

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Ahri depois do ataque, com as caudas chegando. <!--figura img/r_caudas.png-->
*Ahri recolhendo o braço. Olhe só as caudas: elas abrem em leque depois que o corpo já decidiu parar.*

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Seraphine correndo, com o cabelo longo. <!--figura img/r_cabelo.png-->
*Seraphine em corrida. O corpo quase não muda entre os quadros; o cabelo muda de forma em todos.*

## O que a Riot faz, por tipo

*Calculado, no campeão do meio, em cadeias de quatro ossos ou mais. O tipo vem do nome do osso.*

| | Cabelo | Pano | Cauda | Asa | Tentáculo |
|---|---|---|---|---|---|
| Atraso por gomo, parado | 94 ms | 75 ms | 39 ms | 5 ms | 0 |
| Atraso por gomo, corrida | 66 ms | 72 ms | 24 ms | 0 | 1 ms |
| Atraso por gomo, ataque | 43 ms | 48 ms | 8 ms | 0 | 0 |
| Dobra na corrida | 24° | 24° | 15° | 35° | 23° |
| Movimento próprio na corrida | 0,41 | 0,42 | 0,46 | 0,31 | 0,27 |

1. **Quanto mais rápida a ação, menor o atraso.** No golpe tudo vai junto e só a ponta fica.
2. **Menos da metade do movimento é próprio.** O resto é resposta ao corpo.
3. **Dobra muito, torce pouco.** Girar cada gomo em torno do próprio eixo sai do costume.
4. **Asa e tentáculo se mexem em bloco.** Tentáculo que ondula é escolha sua. Pode ser boa; só saiba que está saindo do costume.

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Anivia batendo as asas, sete quadros. <!--figura img/r_asas.png-->
*A asa da Anivia não ondula: ela bate. Desce depressa (0 a 5) e sobe com a ponta dobrada. A assimetria entre descer e subir é o que dá peso ao ar.*

## Receita

1. **Anime o corpo primeiro, até o fim.** Parte solta sobre corpo ruim só esconde o problema.
2. Decida a **pose de descanso** da cadeia em cada pose do corpo. Uma capa de quem corre inclinado não descansa como a de quem está parado.
3. Ponha o arrasto: cada gomo gira para onde o corpo **estava** alguns quadros antes.
4. Some uma onda pequena, com um número inteiro de voltas no ciclo.
5. No fim da ação, deixe passar do ponto e assentar.
6. Confira atravessamento por último.

Um exemplo de código real e curto, do ataque do capítulo 12:

```python
g, t = a.rumo(), np.arange(a.n)                       # para onde o corpo aponta, em graus, por quadro
atras = lambda q: np.interp(t - q, t, g) - g          # quanto falta para alcançar o corpo, q quadros depois
for osso, q in (('Hair', 2), ('L_Hair_Sideburn1', 2), ('L_Hair_Sideburn2', 3)):
    a.girar(osso, (0, 0, 1), .4 * atras(q))           # gomo mais longe, mais atraso
```

Só isso já tira a sensação de capacete.

## As ferramentas da Forja

| Função em `forja/tecido.py` | Para | Cuidado |
|---|---|---|
| `simular` | brinco, mecha, pingente, pano curto | uma mola só, igual em tudo, fica com cara de mola |
| `mando_do_corpo` + `serpentear` | tentáculo e cauda longos | a ondulação própria vira ruído depressa: comece com pouca |
| `chicotear` | golpe dado com a ponta | só um protagonista por golpe |
| `bater` | asa | número inteiro de batidas no ciclo |
| `criar_cadeia` | ossos novos ao longo de uma curva | entram no fim do esqueleto |
| `separar` | tentáculos que se cruzam | a última etapa |

O jogo também faz uma parte sozinho: a cadeia pode **seguir o caminho** por onde o personagem passou (`ConformToPath`, usado por 88 campeões, *extraído*). Na Forja é `grafo.seguir_caminho`. O efeito só aparece em jogo, nas curvas: a prévia não o mostra.

É física ou é feito à mão? O arquivo não conta. Uma mola simples não consegue explicar o que está gravado nos clipes da Riot, mas o teste é fraco e não prova que alguém desenhou quadro a quadro.

## A sobra mora na parada

Se não há clipe de parada, a capa congela junto com a mistura: o jogo passa todos os ossos para o parado ao mesmo tempo. Quer a capa assentando depois? Desenhe a passagem ([capítulo 6](06_trocas.md)).

## Atravessar o corpo

A Riot aceita um pouco de atravessamento quando a câmera não mostra. Aceite também, com esta ordem:

1. Mude o caminho: a capa passa por fora da perna.
2. Encolha a dobra naquele quadro.
3. Só então use `./f colisao NOME run` e o acerto automático. Ele conserta 1 a 5 cm. Mais do que isso é pose errada.

## Exercício

Amarre um cachecol numa régua. Mova a régua de um lado para o outro e **pare de repente**. Conte: quantas vezes a ponta passa do ponto antes de assentar? Repita com a régua devagar. A resposta muda, e é por isso que o atraso não pode ser o mesmo em todos os clipes.
