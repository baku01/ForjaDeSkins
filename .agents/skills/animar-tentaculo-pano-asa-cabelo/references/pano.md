# Pano: saia, capa, manga, faixa

## O que você precisa saber antes
**O jogo não simula pano.** Ele toca ossos gravados no ANM. Então fazer tecido é: criar ossos ao longo do pano, calcular o movimento
fora do jogo e gravar. A única física ao vivo é a das curvas (última seção).

**Pano é ossos + pesos.** Malha bonita com um osso só é papelão. Pesos bilineares entre colunas e alturas são o que faz curva.

## Como pano de verdade age, e o número que faz isso
| Comportamento | Por quê | Onde |
|---|---|---|
| não estica na queda | trama resiste | comprimento preso entre .96 e 1.03 |
| abre e fecha na volta | sobra de pano vira prega | volta livre entre .72 e 1.22 |
| a barra chega depois | inércia cresce para a ponta | `mola` cai da raiz à ponta: (70, 24) |
| para depois de poucas idas | ar freia | `freio` (7, 3.6); menor = mais balanço |
| cai quando o corpo inclina | gravidade | `peso` 5.5, só a DIFERENÇA da pose; 9.8 pesa em dobro |
| abre na corrida | ar | `ar=(0, 1.7, 0)` correndo, `.35` parado |
| nunca fica morto | ar em volta | `ondas` .65 parado, 1.5 correndo |

Materiais prontos: `SEDA`, `COURO`, `ARMADURA`. Couro = mola e freio altos. Seda = mola baixa, vento.

## Saia, capa, manga: receita
```python
aneis = np.stack([...])                       # (A, N, 3): linha 0 costurada na cintura; 12 colunas x 3 linhas basta
novos, ids = tc.criar_aneis(E, pelve, aneis, 'Saia')
fm.acrescentar_ossos(orig_skl, saida_skl, [(n, p, base_jogo(m)) for n, p, m in novos])
p, f, uv, b, w = tc.malha_aneis(aneis, ids, pelve)
# em cada clipe:
W = tc.simular_aneis(E, W, ids, aneis, pelve, capsulas, ciclo=ciclo, pernas=(coxaE, coxaD, (.34, .46)), ar=(0, 1.7, 0), chao=.05)
T, R, S = E.para_local(W, (T, R, S), ids.ravel())
```
Capa ou faixa aberta: `fecha=False`. Uma faixa estreita ou fita: `Cadeia` + `simular`, que é mais barato.

**Para acrescentar outra parte à roupa** (babado, sobressaia, laço): se ela encosta na primeira, reuse os MESMOS ossos com raio 1 a 2 cm
maior; assim nunca se atravessam. Só crie ossos novos se ela deve se mover separada. Laço e fivela: um osso rígido, o do anel.

**Verso e espessura.** O jogo esconde o verso. `malha.lamina` dá frente, verso e borda.

## Colisão
- Cápsulas `(osso_a, osso_b, raio)` nas coxas e canelas, raio 1 a 2 cm maior que a perna. +2 cm na corrida mais rápida.
- Colida também o MEIO das arestas, ou o joelho passa entre duas colunas. `simular_aneis` já faz.
- A pose-alvo deve seguir a perna (`pernas`). Sem isso o pano só reage depois da batida, e treme.
- Personagem que flutua ou sobe em plataforma: limite por `chao`.

## Tempo
- **Ciclo tem que fechar.** Simule 3 voltas e guarde a última; toda onda usa número inteiro de voltas.
- Clipe comum: 45 quadros parado antes, para o pano assentar na primeira pose.
- Giro rápido do corpo: em clipe comum o pano acompanha 80 a 95 % do giro; sem isso ele varre o rosto. Em ciclo, não.
- Limite a velocidade (5 m/s; 2.6 em golpes) e alise com σ ≈ .8 quadro. Isso tira o tremor sem matar o balanço.

## Diagnóstico
| Vejo | Causa | Mexa em |
|---|---|---|
| atravessa a perna | sem ponto do meio, raio curto | cápsulas, `pernas` |
| treme | mola alta com freio baixo, colisões brigando | freio, σ, raio |
| parece borracha | elasticidade | `.02` a `.03` |
| parece gelatina | tudo com a mesma mola | ponta 1/3 da raiz |
| parece chumbo | freio alto ou peso 9.8 | freio, peso |
| pisca num quadro | osso girou perto de 180° | `limite` 45 a 80 |
| salta entre clipes | poses não se encostam | skill `animar-corpo`, emendas |

Meça com `tecido.tranco` contra o original; o atravessamento sai na varredura do `./f construir`.

## Virar em jogo
O ANM não sabe que o campeão girou. `grafo.seguir_caminho(bin, [('Capa_2', 'Capa_5', dict(maximo=60))])` liga a física do motor: a Riot usa
60 no casaco do Sett e 90 no cabelo da Seraphine. A prévia não mostra; teste no jogo.
