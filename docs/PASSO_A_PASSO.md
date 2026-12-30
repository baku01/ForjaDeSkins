# Passo a passo de uma skin nova

`NOME` é a pasta em `skins/` e `ID`, um nome curto para o pedido. Um comando pesado por vez. Olhe sempre no tamanho do jogo primeiro: o que some ali não existe para quem joga.

## Começar
1. **Referência.** Junte 3 a 6 imagens e escreva o que faz o personagem ser reconhecido de longe. Isso vira a intenção e os critérios.
2. **Slot.** Prefira a skin cuja silhueta e cujas armas já ajudam. `./f iniciar NOME --campeao X --skin N`, `./f estado pedido NOME ID "a fala do dono"`, `./f extrair NOME` e `./f inspecionar NOME --ossos --eventos --uv`.
3. **Partida.** `./f folha NOME idle1:0 run:0,6 attack1:0,8 --original --vistas jogo`, `./f folha NOME idle1:0 --original --vistas todas` e `./f estilo NOME`. Copie para `skins/NOME/referencias/`, que nenhuma construção apaga.

## Rascunho das quatro etapas, depois o refino
Faça as quatro simples antes de caprichar em uma. A ordem importa: malha muda UV, UV muda textura, ossos mudam animação. Mexeu na 01, refaça dali em diante.

Malha, textura e efeito seguem o mesmo ciclo dos clipes: `INTENCAO` e `CRITERIOS` no topo da etapa, `./f ver NOME CLIPE --etapa 01` (`02`, `04`) e até 3 voltas por fala do dono.

4. **Malha** (`01_malha.py`). Decida peça por peça: fica, sai, é derretida ou é esculpida. Peça nova com osso, UV e pesos: parta de [`modelos/exemplo/01_malha.py`](../modelos/exemplo/README.md). Declare a peça solta em `[colisao]` do `skin.toml`.
5. **Textura** (`02_textura.py`). Comece pelo que `estilo` disse que destoa. Relevo pintado, não cor chapada.
6. **Animação**, um arquivo por clipe em `clipes/CLIPE.py`. Primeiro o que mais aparece: parado, corrida, ataques, magias. Para cada um:
   - `./f ficha NOME CLIPE` dá os números a respeitar;
   - escreva `INTENCAO`, `CRITERIOS`, `PARAMS`, até 3 `RASCUNHOS` e `fazer(base, ficha, **params)`;
   - `./f ver NOME CLIPE --rascunhos`, escolha pela skill `criticar-antes-de-mostrar`, até 2 correções com `./f ver NOME CLIPE`.
7. **Efeitos** (`04_efeitos.py`). `./f inventario NOME` diz do que cada um é feito. Forma nova, BIN e textura juntos, e `./f vfx NOME Q_cas Q_mis --exigir` para a leitura.
8. **Lugares esquecidos:** sombra, clone, invocação, risada, dança, recall e morte. É onde a skin antiga reaparece.

## Fechar
9. `./f construir NOME`, inteiro, uma vez. Conserte só o que [bloqueia](../AGENTS.md) e está no que você mexeu. O resto vira sobra, até 5 linhas.
10. `./f empacotar NOME` e `./f video NOME CLIPE`, em velocidade real. Entregue dizendo o que mudou, as sobras, qual skin equipar e o que não foi testado no jogo.
11. Peça o teste na ferramenta de treino. A fala dele abre outras voltas; sem fala nova, acabou.
