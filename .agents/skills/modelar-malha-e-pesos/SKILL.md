---
name: modelar-malha-e-pesos
description: "Esculpe, troca, corta ou acrescenta peças da malha: corpo novo, músculo, ombro, espinho, garra, dente, arma, armadura que se abre; e acerta pesos dos ossos. Use em 01_malha.py, quando a skin for só o campeão pintado de outra cor, ou quando algo rasgar, ficar fino, em degrau, sem forma ou pesado demais em vértices."
---

# Malha

**Toda comparação consulta o catálogo antes** e registra fonte, registro, versão, hash, compatibilidade e incertezas. Sem registro necessário ou compatível, o resultado é inconclusivo. [Regra](../../../docs/VALIDACAO.md#catálogo-em-toda-comparação).

**Consulta antes da edição** — Se mudar UV ou pesos, refaça o diagnóstico das regiões afetadas, a visibilidade, as colisões e a leitura da paleta na câmera. Fluxo comum em `docs/DECISAO.md`.


Quatro caminhos, do mais seguro ao mais livre:

| Quando | Use |
|---|---|
| a forma da Riot serve | mexa em `M.p` por região; UV e pesos ficam |
| mesma peça, outro volume | `escultura.vestir`: empurra a malha existente até o volume |
| arma ou ombreira deve virar orgânica | `malha.derreter`: mesma silhueta, ossos e eventos, superfície nova |
| corpo novo | `escultura.esculpir`: `Musculo`s em volta dos ossos → pele → UV → pesos |

**Por que o esculpido funciona:** cada `Musculo` é preso às posições do bind. O corpo nasce já no lugar das juntas. Faça só a metade
x ≥ 0 e `espelhar`.

**Pesos.** Regra: perto de pele da Riot, copie dela (`pesos_vizinhos`); longe, use proximidade ao músculo (`pesos`); por fim
`suavizar_pesos` (~10 voltas). Coxas: `costura` acima de zero só acima da virilha, ou nasce uma membrana entre as pernas.
Todo vértice precisa somar 1 e usar osso da lista de influências.

**Submesh é interruptor.** O jogo liga e desliga peças pelo nome da submesh. Ponha a peça nova na submesh que aparece junto com ela, e
corte o corpo nas mesmas emendas da Riot (`tampar` fecha o buraco).

**Erros já vistos:** cabeça lisa parece bola (dê arcada, maçã do rosto e mandíbula); cintura precisa ser um V contínuo do peito ao
quadril; silhueta cresce ~40 % antes de parecer "imponente" de cima; espinhos sempre deitados para a ponta.

## Casca que se abre (mostrar quem está por baixo)
Muitas skins trocam o traje pelo hospedeiro por evento (risada, dança, recall, morte). Em vez da troca seca:
1. Copie tronco e cabeça já em metades separadas e passe por `malha.casca`: pesos nas pétalas e face de dentro (o jogo não desenha verso).
2. Ponha a cópia na submesh do HOSPEDEIRO: os eventos da Riot já a mostram na hora certa. Fechada, é igual ao traje: a troca não aparece.
3. Ossos por metade: duas dobras em série (uma só esmaga a dobra) e um conjunto por andar (cabeça, peito, barriga), filhos do osso daquele andar.
4. `malha.fios` liga a borda ao corpo e estica sozinho. Anime em cascata (cabeça, peito, barriga), passe do ponto, e feche junto.
   **Não abra como porta.** Gosma descola pela borda, enrola, e fios seguram as metades até arrebentar. A borda anda antes da raiz; o rosto rasga
   primeiro e o corte desce; `fios(..., meia=True)` são teias presas a um osso no meio, que estala; `farpas` dão borda rasgada (enterre ~3 cm, senão a costura fechada fica pontilhada);
   tentáculos finos brotam da fenda e puxam a máscara de volta.
5. Língua e o que não deve sobrar: escala do osso a .01. O que fica nos dois estados (braços das costas) vai numa submesh sempre visível.

**Limite de ossos:** 255 no total. Peça pequena vive com 2 ossos. Sem vaga, use um osso da Riot que nenhuma peça visível usa, mas veja antes: (1) o pai: `fm.reparentar(skl, skl, {osso: pai})`, com pai de índice menor; (2) quem mais usa os mesmos clipes (sombra, clone); (3) a escala que a Riot lhe dá em cada clipe.

## Peso da malha (quantidade de vértices)
Medido em 24 skins da Riot: 4,4 mil / 8 mil / 14,5 mil vértices (10 % / metade / 90 %). Superfície derretida ou esculpida nasce muito acima disso.
- `M.simplificar(submesh, erro)` antes de `M.gravar`. `erro` = metros que a superfície pode mudar: .002 é cauteloso; .0035 a .0045 para casca e arma.
- Só junta um vértice a outro que já existe, então UV e pesos continuam exatos. Borda e costura não se mexem: peça com muita costura emagrece pouco.
- `peso` e `uv` são o preço de mudar de osso ou de textura. Junta que dobra feio depois: aumente `peso`.
- Depois: `./f folha`, `./f esticamento` e `./f revisar`. Menos vértices na junta muda a dobra em movimento.

## Peças com dois donos
- **Duas metades que encostam:** se cada uma é rígida a um osso (uma por mão), separe pelo osso dominante ANTES de `derreter`. Juntas, viram uma peça só que estica de uma mão à outra.
- **Peso em osso de adereço:** o pulso da Riot pode seguir um suporte de arma preso ao tronco. Se o braço ganha pose nova, a mão rasga. Passe esse peso para o cotovelo.

**Só acaba quando** você abriu `./f folha NOME idle1:0 --contra --vistas todas` e rodou de novo as etapas que dependem da malha (01 a 03).
