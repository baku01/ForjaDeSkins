---
name: animar-tentaculo-pano-asa-cabelo
description: "Move, prende e dá vida às partes soltas do personagem: tentáculo, cauda, língua, garra das costas, saia, capa, manga, faixa, asa, cabelo, franja e mecha. Use quando os tentáculos estiverem duros, grudados nas costas, alheios ao corpo ou só coexistindo; quando pano, asa ou cabelo não balançar, atravessar perna, costas ou rosto, parecer papelão, borracha ou madeira; e ao acrescentar uma dessas peças. Para o corpo em si, use animar-corpo."
---

# Partes soltas

Confira em `./f inspecionar NOME --ossos` se os ossos da peça são irmãos ou uma cadeia. Quer ver como a Riot fez? Desenhe um campeão que tenha a peça (`docs/REFERENCIAS.md`), de costas e na vista do jogo.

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
- **Junta tem limite** (45 a 80°). Perto de 180° o osso dá a volta pelo outro lado e estala ENTRE os quadros: nenhuma foto mostra; quem acusa é o `./f empacotar`.
- **Ordem:** pose do corpo → movimento da peça → colisão → separar uma da outra por último. Nada alisa depois disso.
- **Primeiro o corpo.** Se o corpo está duro, peça solta por cima só disfarça.
- **Declare o par** da peça em `[colisao]` do `skin.toml`, como `["capa", "perna"]`. Sem ele, a varredura confere só braço, perna, cabeça e tronco, e a peça atravessa sem uma linha.

## Só acaba quando
1. Você viu a peça **por trás e de lado**, além da câmera do jogo: `./f folha NOME run --contra --vistas costas,lado,jogo`. De frente, "grudado" não aparece.
2. Sabe dizer, por clipe, o que cada tentáculo FAZ (finca, bate, reage, descansa).
3. `./f construir` não acusa a peça nos clipes que você mexeu.
