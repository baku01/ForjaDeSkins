# Formatos, no que interessa a quem edita

| Arquivo | O que guarda | Armadilhas |
|---|---|---|
| WAD v3 | todos os arquivos, por hash xxh64 do caminho em minúsculas | só vai no pacote o que mudou |
| SKN 4.1 | vértices, triângulos, submeshes, 4 pesos por vértice | índice do peso aponta para a LISTA de influências do SKL, não para o osso |
| SKL | ossos, pais, pose de repouso, influências | acrescente no fim; mudar ordem quebra todos os ANM |
| ANM v5 | T, R, S por osso e quadro | osso sem trilha fica no repouso; ossos novos precisam estar em TODOS os clipes |
| TEX | DXT1/DXT5/BGRA + mipmaps | grave no mesmo formato do original (`gravar_tex(..., modelo)`) |
| BIN (PROP) | materiais, partículas, grafo de animação, física | `ler_bin` só aceita se regravar idêntico; nomes são fnv1a em minúsculas |

No BIN da skin: `skinMeshProperties` (malha, textura, `initialSubmeshToHide`), `rigPoseModifierData` (física em tempo real).
No BIN de animação: `mClipDataMap` (clipes e eventos), `mBlendDataTable` (tempo de mistura; chave = de<<32 | para).
`SubmeshVisibilityEventData` mostra e esconde submeshes por clipe: é por ele que o rosto antigo volta na risada.

Referencial do jogo: centímetros, Y para cima. O nosso: metros, Z para cima, frente −Y.
