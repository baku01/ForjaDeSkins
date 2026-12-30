# Referências da Riot em imagem

Desenha qualquer skin do jogo instalado, sem criar projeto. Busque pelo nome, desenhe pelo ID e abra o PNG do campo `imagem` com Read.

```sh
./f referencia buscar "Dizimador de Galáxia" --top 2 --json                    # nome -> ID; aceita nome incompleto
./f referencia render zed/13 --vistas frente,costas,3q,jogo --json             # uma skin
./f referencia comparar zed/13 zed/68 --vistas frente,3q --json                # várias, na mesma escala e na ordem dos IDs
./f referencia animacoes zed/13 --json                                         # que clipes ela tem
./f referencia render zed/13 --clipes Run,Attack1 --amostras 5 --vistas 3q --json    # um PNG por clipe
```

Não sabe o nome? Por peça, a busca só acha `asas`. Para o resto, pense em campeões que têm a peça, ache o ID e compare as imagens.

## Escolher o que aparece
| Opção | Para quê |
|---|---|
| `--vistas` | `frente`, `perfil`, `costas`, `3q`, `jogo` (inclinação da câmera do jogo), `topo`, `baixo`; `volta` dá oito direções, e `jogo360` as mesmas, de cima; `135:56` é giro e inclinação em graus |
| `--clipe Idle1 --quadros 0,4,8` | os quadros pedidos; `--amostras N` espalha N pelo clipe |
| `--foco` | `ombros`, `ombro_esquerdo`, `braco_direito`, `cabeca`, `tronco` |
| `--material Suit_MAT` | só essa submalha |
| `--fundo` | `neutro`, `contraste`, `escuro` |
| `--video` | uma skin, quadros seguidos; pede ffmpeg |

## Ao usar
- Confira se campeão, slot, forma e clipe são os pretendidos. Pose que esconde uma parte pede outra vista.
- Guarde o ID e o que cada um ensina: um serve pela cor, outro pelo movimento.
- A imagem não tem partículas, brilho animado nem a luz do jogo. A barra de cor mede só a primeira vista.
- Clipe da Riot ensina tempo e pose; não se copia para a skin.
- Os PNGs ficam em `.cache/referencias` e são do jogo: não distribua.
- Falta o banco de nomes? `./f base restaurar`.
