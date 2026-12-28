---
name: animar-tentaculo-pano-asa-cabelo
description: "Move, prende e dá vida às partes soltas do personagem: tentáculo, cauda, língua, garra das costas, saia, capa, manga, faixa, asa, cabelo, franja e mecha. Use quando os tentáculos estiverem duros, grudados nas costas, alheios ao corpo ou só coexistindo; quando pano, asa ou cabelo não balançar, atravessar perna, costas ou rosto, parecer papelão, borracha ou madeira; e ao acrescentar uma dessas peças. Para o corpo em si, use animar-corpo."
---

# Partes soltas

**Toda comparação consulta o catálogo antes** e registra fonte, registro, versão, hash, compatibilidade e incertezas. Sem registro necessário ou compatível, o resultado é inconclusivo. [Regra](../../../docs/VALIDACAO.md#catálogo-em-toda-comparação).

Comece por `./f catalogo buscar "apêndices" --comportamento ondulacao` e `./f catalogo semelhantes NOME --componente tentaculo` se houver projeto. Consulte `docs/CATALOGO.md`. Teste outra categoria com comportamento semelhante. Confira se os ossos são irmãos ou uma cadeia serial. Abra as vistas de costas e de jogo e compare a sequência no referencial do portador.

**Investigação** — `./f decidir consultar NOME` com `--json`. Use `--dominio soltas --clipe Run --cadeia NOME_DO_OSSO --segmento ponta`. Confira todas as âncoras e cápsulas. Penetração entre malhas exige outra prova. Pare na leitura até haver pedido de edição. Aprofunde por ID e reutilize a consulta em cópia conforme `docs/CONSULTA.md`.

**Opções para investigar uma edição** — Use `./f decidir diagnosticar NOME --pedido-id ID --acao run --regiao tentaculos --json`. Separe a fixação da base da resposta da ponta no referencial do tronco. Teste corpo e cadeia isolados e juntos. Fluxo comum em `docs/DECISAO.md`.


**Retomada obrigatória** ([guia](../../../docs/RETOMADA.md)). No início, ao retomar e antes de editar, validar ou entregar, rode `./f estado retomar NOME --pedido ID --acao E --regiao braco --json` com a ação e a região do pedido. Use `--regiao soltas`. Registre parâmetros, provas com `depende` em `animacao` e `rig`, restrições e, à parte, a hipótese. Reuse movimento e referência já registrados. A Forja confere as assinaturas sozinha, sem hash manual. A/B não aprova.

## Referências por peça
| Peça | Leia |
|---|---|
| tentáculo, cauda, língua, garra ou braço extra | `references/tentaculos.md` |
| saia, capa, manga, barra, faixa, laço | `references/pano.md` |
| asa | `references/asas.md` |
| cabelo, franja, mecha | `references/cabelo.md` (e a tabela de diagnóstico de `pano.md`) |

## Vale para todas
- **O jogo toca ossos gravados no ANM.** Peça solta = ossos ao longo dela + pesos + movimento calculado fora do jogo. Ao vivo, só a física da virada (`grafo.seguir_caminho`), que a prévia não mostra.
- **O corpo manda; a peça responde atrasada**, da raiz para a ponta. Onda própria é pequena: grande, vira ruído que disputa com o corpo.
- **A raiz também se move.** Só a ponta mexendo lê como "duro, grudado nas costas".
- **Nunca congela, nunca para tudo junto.** Fases diferentes entre peças vizinhas; volta inteira em clipe que repete.
- **Junta tem limite** (45 a 80°). Perto de 180° o osso dá a volta pelo outro lado e estala ENTRE os quadros: só `./f conferir` vê.
- **Ordem:** pose do corpo → movimento da peça → colisão → separar uma da outra por último. Nada alisa depois disso.
- **Primeiro o corpo.** Se o corpo está duro, peça solta por cima só disfarça.
- **Declare o par** da peça em `[colisao]` do `skin.toml`, como `["capa", "perna"]`. Sem ele, `./f revisar` confere só braço, perna, cabeça e tronco, e a peça atravessa sem uma linha.

## Só acaba quando
1. Você viu a peça **por trás e de lado**, além da câmera do jogo: `./f tela NOME run --rumos 180,100`. De frente, "grudado" não aparece.
2. Sabe dizer, por clipe, o que cada tentáculo FAZ (finca, bate, reage, descansa).
3. `./f colisao NOME run idle1 attack1 --passo 5` e `./f revisar NOME --fotos 12` rodaram, um de cada vez, e a imagem foi aberta.
4. Registrou a prova e passou pela skill `criticar-antes-de-mostrar`.
