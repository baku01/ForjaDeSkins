---
name: comparar-com-a-riot
description: "Responde com número e imagem se a Riot faz assim: quanto dura um golpe ou uma troca, como outro campeão corre, vira ou ataca, quais campeões foram medidos, qual referência olhar. Use para dúvida sobre a Riot, para achar um clipe de referência no banco de 28 mil animações ou para situar um clipe nosso. Não serve para aprovar uma skin."
---

# Comparar com a Riot

Busque a lembrança com `./f referencia buscar "nome" --json`. Renderize o ID e abra `imagem` via Read. Para várias referências, use `comparar` na ordem pedida. Guarde os IDs e a função de cada escolha. Veja `docs/REFERENCIAS.md`.

**Comparação cita a procedência:** campeão/slot, clipe, versão do jogo e de onde saiu o número. Sem registro no catálogo, a resposta é "inconclusivo", não um palpite. [Como o registro funciona](../../../docs/VARREDURA.md#registro-de-quem-é-comparado).

Tudo está em `base/`. Comece por `base/README.md`: ele diz qual documento responde qual pergunta.

O banco (`base/dados/lol.sqlite`) não vem no repositório: sem ele, só os resumos e documentos respondem. `./f base tudo` lê o jogo instalado e o cria; leva horas e pode ser interrompido.

## Antes de usar um número
Saber que a Riot faz assim não torna o resultado aceitável.

1. **Dentro da faixa da Riot não quer dizer bom.** Testamos numa skin: as queixas de quem a pediu caíram em medidas que estavam *mais* dentro da faixa que as outras (`base/PERCEPCAO.md`). Use a base para achar o que está estranho; julgue olhando a imagem (`./f folha`, `./f video`).
2. **Compare com a categoria e com o corpo certos.** Quadrúpede, flutuante e serpente têm marcha diferente ou nenhuma. Os campeões se juntam pelo jeito de se deslocar (comum, saltador, deslizante), não pela classe do jogo: grupos em `base/dados/estatistica.json`, `natural`. No relatório, "Comparar com: quem se move do mesmo jeito" usa a faixa do grupo.
3. **Leia a origem da medida** em `./f base medida NOME`: extraída, calculada, estimada ou inferida.

Proporção de corpo: confira se o número vem do esqueleto ou da malha. Na base, `corpos.ombros` é a distância entre **cotovelos**. Faixa do banco é alerta, não veredito (`docs/VARREDURA.md`, "Proporções por parte").

## Comandos
| Quero | Rode |
|---|---|
| ver um clipe da Riot | `./f base ver garen Run:0,3,6,9` ou `./f base ver HASH` |
| o que uma medida quer dizer | `./f base medida arco_corda` |
| perguntar ao banco | `./f base sql "SELECT ch, skin, anm, esteira FROM medidas WHERE categoria='corre' ORDER BY esteira DESC LIMIT 10"` |
| o que já foi medido | `./f base estado` |

## Atualizar depois de um patch
`./f base tudo` lê o jogo, mede só o conteúdo novo e refaz os resumos. Pode ser interrompido e chamado de novo: continua de onde parou. Nunca escreve na pasta do jogo.

## Perguntas ao banco
Prontas, com filtros já testados: `references/consultas.md`. **Diga sempre a cobertura:** "todos" exige `./f base estado` antes (já faltaram 18 campeões sem ninguém notar).

O desenho tem a pintura, sem luz, partículas nem material animado. A regra do projeto é animar à mão: referência ensina tempo e pose, não se transfere.

## Mexer na base
Conta nova: `forja/base/medir.py`, uma linha em `dicionario.py` e uma prova com sinal de resposta conhecida em `testes/teste_base.py`. Se a conta muda só alguns clipes, `extrair.reabrir("condição SQL")` marca só eles.

Para examinar por animação, liste `./f referencia animacoes ID --json`. Use `./f referencia render ID --clipes Run,Attack1 --amostras 5 --vistas 3q --json`. Abra cada PNG com Read. Para inspecionar a mesma pose em oito direções, fixe --clipe e --quadros e use --vistas volta ou jogo360. Para ângulos livres, use giro:inclinação em graus. Confira a folha selecionada antes de concluir.
