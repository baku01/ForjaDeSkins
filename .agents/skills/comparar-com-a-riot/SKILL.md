---
name: comparar-com-a-riot
description: "Responde com número e imagem se a Riot faz assim: quanto dura um golpe ou uma troca, como outro campeão corre, vira ou ataca, quais campeões foram medidos, qual referência olhar. Use para dúvida sobre a Riot, para achar um clipe de referência no banco de 28 mil animações ou para situar um clipe nosso. Não serve para aprovar uma skin."
---

# Comparar com a Riot

**Consulta antes da edição** — Recupere referências por propriedade antes da edição. Confira amostra, exclusões, patch, empates e cobertura. Verifique se o grupo de origem descreve o movimento atual. Fluxo comum em `docs/DECISAO.md`.


Tudo está em `base/`. Comece por `base/README.md`: ele diz qual documento responde qual pergunta.

O banco (`base/dados/lol.sqlite`) não vem no repositório: sem ele, só os resumos e documentos respondem. `./f base tudo` lê o jogo instalado e o cria; leva horas e pode ser interrompido.

## Antes de usar um número
1. **Dentro da faixa da Riot não quer dizer bom.** Testamos numa skin: as queixas de quem a pediu caíram em medidas que estavam *mais* dentro da faixa que as outras (`base/PERCEPCAO.md`). Use a base para achar o que está estranho; julgue olhando a imagem (`./f tela`, `./f video`).
2. **Compare com a categoria e com o corpo certos.** Quadrúpede, flutuante e serpente têm marcha diferente ou nenhuma. Os campeões se juntam pelo jeito de se deslocar (comum, saltador, deslizante), não pela classe do jogo: grupos em `base/dados/estatistica.json`, `natural`. No relatório, "Comparar com: quem se move do mesmo jeito" usa a faixa do grupo.
3. **Leia a origem da medida** em `./f base medida NOME`: extraída, calculada, estimada ou inferida.

## Comandos
| Quero | Rode |
|---|---|
| relatório do meu projeto contra a Riot | `./f base relatorio NOME --contra riot:NOME` |
| relatório de uma skin do jogo ou de um pacote | `./f base relatorio ahri/86` ou `./f base relatorio CAMINHO.fantome` |
| ver um clipe da Riot | `./f base ver garen Run:0,3,6,9` ou `./f base ver HASH` |
| cada quadro e cada osso em CSV | `./f base quadros NOME Run_Base` |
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
