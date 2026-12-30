# Fundamentos do ciclo

De onde veio cada regra do [AGENTS](../AGENTS.md). **Aposta** quer dizer que não há estudo que a sustente e que ela muda se o uso mostrar outra coisa.

Não achamos estudo sobre animação de personagem de jogo feita por código, com voltas contadas e juiz humano. Os números vêm de páginas web, CAD, cenas 3D, materiais, programação e texto; aplicá-los aqui é inferência.

## O ciclo
| Regra | Base |
|---|---|
| Guardar a melhor volta e partir dela | Forte. Em material 3D, sem poder voltar, o resultado caiu de 27,1 para 25,8 em 4 passos; podendo voltar, subiu de 27,8 para 28,2 [1]. Uma cabeça 3D chegou a 0,280 e foi entregue com 0,086 [2] |
| Outro agente escolhe, nunca o autor | Forte. Modelos elogiam o próprio trabalho [3] e preferem o próprio texto [4]. Com o contexto partilhado, a nota do juiz subiu e a humana caiu [5] |
| Comparar em pares, sem nota solta | Moderada. Concordância com gente: de 57,0 para 61,5% em vídeo e de 58,3 para 83,7% em edição de imagem [6] |
| Duas ordens; discordou, fica a anterior | Moderada. O GPT-4 manteve o veredito em 65% dos casos ao trocar a ordem [7]. Desempatar pela anterior é aposta. Sem anterior, ficar com o rascunho que cumpre mais critérios medidos também é aposta |
| Medir contato, tempo e colisão, além de olhar | Moderada. Em 1.377 de 2.582 execuções comentadas de cenas no Blender, o agente disse que o render estava certo, e essas erraram tanto quanto as outras [8] |
| Poucos rascunhos e poucas correções, misturados | Moderada. Em material 3D, só profundidade ou só largura perderam para a mistura [1]. Com gente, protótipos em paralelo renderam 445 contra 398 cliques por milhão, n = 33 [9]. O número 3 é aposta |
| Até 2 correções | Moderada. Em web, a 2ª já soma perto de 90% do ganho de 3 [10]. Contra: em design de páginas, um caso só deu o salto na 10ª volta [3] |
| Parar quando passou, com critério fechado antes | Moderada. É a ideia de satisfação suficiente de Simon [11]. Otimizar demais uma medida a descola do objetivo [12] |
| No máximo 3 critérios; um deles sobre a diferença | Aposta. O segundo existe porque o defeito mais comum foi a cópia |
| Perguntar por intenção, nunca por semelhança | Aposta, pelo mesmo motivo. A folha do juiz nem traz o original |
| Falha técnica não gasta volta | Moderada. Até 2 tentativas após erro levaram a execução de 70,2 para 97,4% [13]; é conserto de outra natureza |
| Varredura completa só no fim | Fraca. Relato: a Anthropic trocou a avaliação por etapa por uma no fim [3] |
| Só o dono abre outras voltas; juiz só no que mais se vê | Aposta, para gastar tempo onde ele olha |

## O movimento
| Regra | Base |
|---|---|
| Movimento novo segue números, não a pose da Riot | Decisão do dono. `encarnar` copia por definição |
| "Duro" costuma ser liso demais | Medido aqui: clipes da Riot refeitos com 9 poses e curva suave perderam 38% da aspereza |
| Cópia, estalo, corpo e golpes gêmeos são nota | Decisão: há pedido em que manter o clipe da Riot é o certo. Cópia só leva nota quando 2 dos 3 grupos (tronco, braços, pernas) passam do limite, ou quando sai igual. Medido em clipes da Riot (`forja/medida_clipe.py`): deixa passar 0 a 1% das cópias disfarçadas e acusa à toa 1 a 9% (o pior: ataques). Cópia de um grupo só passa sem aviso. Limites escolhidos e medidos na mesma amostra: na prática podem errar mais |
| Arma longe da mão bloqueia | Medido aqui, em 158 pares da Riot: acima de 0,33 da altura da cabeça não escapa nenhuma solta e 0,6% são acusadas à toa |
| Alvo de contato no mundo, não só ângulo de junta | `Cena.acertar`. Mesma ideia de manter relações de contato do OmniRetarget [14], em versão simples |
| Poses suas, tempo de outro clipe | `Cena.relogio`. Deformação de tempo de Witkin e Popović, 1995 [15]; a energia por grupo do corpo é conta da casa. Medido aqui em 3 golpes: o estalo foi de 50 a 61% do original para 77 a 85% |
| Equilíbrio físico (ZMP) não é portão | Medido aqui: nos ataques da Riot ele sai da base em metade dos quadros (mediana). Cobrá-lo reprovaria a Riot |

## Fontes
1. BlenderAlchemy: <https://arxiv.org/abs/2404.17672>
2. BlenderFaceBench: <https://arxiv.org/abs/2611.36353>
3. Anthropic, harness para apps longos: <https://www.anthropic.com/engineering/harness-design-long-running-apps>
4. Panickssery e outros: <https://arxiv.org/abs/2404.13076>
5. Pan e outros: <https://arxiv.org/abs/2407.04549>
6. GenArena: <https://arxiv.org/abs/2602.06013>
7. Zheng e outros: <https://arxiv.org/abs/2306.05685>
8. VibePrevisBench: <https://arxiv.org/abs/2611.15789>
9. Dow e outros, 2010: <https://hci.stanford.edu/publications/2010/parallel-prototyping/ParallelPrototyping2010-final.pdf>
10. Vision-Guided Refinement: <https://arxiv.org/abs/2604.05839>
11. Simon 1955, lido por uma revisão: <https://pure.mpg.de/rest/items/item_3262700/component/file_3457640/content>
12. Manheim e Garrabrant: <https://arxiv.org/abs/1803.04585>
13. 3DCodeBench: <https://arxiv.org/abs/2606.01057>
14. OmniRetarget: <https://arxiv.org/abs/2509.26633>
15. Motion Warping: <https://www.cs.cmu.edu/~aw/pdf/motion_warping.pdf>
