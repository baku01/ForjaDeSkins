# Passo a passo de uma skin

1. **Referência.** Junte 3 a 6 imagens e escreva o que faz o personagem ser reconhecido de longe (num lobisomem: focinho, orelhas,
   juba, garras compridas, costas curvas). Isso é a lista de aceite.
2. **Escolha do slot.** Prefira a skin cuja silhueta e cujas armas já ajudam. `./f iniciar`, `./f extrair`, `./f inspecionar --eventos --uv`.
3. **Malha** (`01_malha.py`). Decida peça por peça: fica, sai, é derretida ou é esculpida. Confira de frente, costas e lado.
4. **Textura** (`02_textura.py`). Antes, `./f estilo`: anote o que destoa do jogo. Relevo pintado, não cor chapada. Olhe em `--vistas jogo`: é a câmera real.
5. **Animação** (`03_animacao.py`). Skill `animar-corpo` antes; `./f ritmo` e `./f revisar --fotos 12` depois. Clipes que mais aparecem primeiro: idle1, run, attack1 a 4, habilidades. Resto: `encarnar`.
   Depois física das peças soltas, `ligar` nas transições e `grafo.emendas`.
6. **Efeitos** (`04_efeitos.py`). `inventario` para saber do que cada um é feito, forma nova em todas as texturas, BIN e textura juntos, materiais neutralizados, `vfx --exigir` para a leitura.
7. **Física nas curvas**: `grafo.seguir_caminho` para tudo que pende.
8. **Outras malhas**: sombra, clone, invocação, forma alternativa. Olhe risada, dança, recall e morte: é onde a skin antiga reaparece.
9. **Revisão** (skill `achar-defeitos-nos-clipes`, depois `criticar-antes-de-mostrar`), medidas e correção. Existir no original não é aceite. O que sobrar, inclusive defeito preexistente, é corrigido ou declarado ao dono, conforme [Validação](VALIDACAO.md#existir-no-original-não-é-aceite).
10. **Arte** (tela de carregamento, capa), `./f empacotar`, teste na ferramenta de treino do jogo.

Ordem importa: malha muda UV, UV muda textura, ossos mudam animação. Mexeu na 01, rode 01 a 03.
