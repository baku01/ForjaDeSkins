# Passo a passo de uma skin nova

Os comandos estão na ordem. `NOME` é a pasta em `skins/` e `ID`, um nome curto para o pedido. Um comando pesado por vez.
Sempre que olhar uma versão, abra primeiro a `tela`, no tamanho real do jogo: o que some ali não existe para quem joga. Só depois a `folha`, que é de perto.

**Para testar no jogo bastam os passos 1 a 9 e o 12, com a última construção sem `DEFEITO`.** Depois da primeira vez, trocar uma etapa e empacotar de novo leva cerca de um minuto. Entregue cedo a versão de teste, dizendo
o que falta, e ouça quem pediu. Os passos 10 a 16 são da entrega: uma vez, quando a skin já está como a pessoa quer. Investigar e validar um pedido leva um a dois minutos de máquina.

## Antes de mexer
1. **Referência.** Junte 3 a 6 imagens e escreva o que faz o personagem ser reconhecido de longe (num lobisomem: focinho, orelhas, juba, garras compridas, costas curvas). Isso é a lista de aceite.
2. **Slot.** Prefira a skin cuja silhueta e cujas armas já ajudam. `./f iniciar NOME --campeao X --skin N`, `./f estado pedido NOME ID "a fala do dono"`, `./f extrair NOME` e `./f inspecionar NOME --ossos --eventos --uv`.
3. **Partida.** `./f tela NOME idle1:0 run:0,6 attack1:0,8 --versoes riot`, `./f folha NOME idle1:0 --vistas todas` e `./f estilo NOME`. Copie as imagens para `skins/NOME/referencias/`, que nenhuma construção apaga.
4. **Investigação.** `./f investigar NOME ID` guarda a versão de partida e imprime dois modelos de JSON. Skin nova usa o de criação. Salve-o em `skins/NOME/trabalho/` e rode `./f investigar NOME ID --conclui F.json`.
   Isso congela o plano e só vale antes da primeira edição. Cena com efeito pede o clipe já em `./f investigar NOME ID --clipes spell1`.

## Uma etapa de cada vez
Escreva a etapa, rode `./f construir NOME --etapa 01` e olhe. Toda construção termina na [varredura](VALIDACAO.md#varredura): corrija o `DEFEITO` e o `NÃO VISTO` na hora, antes da etapa seguinte, porque os dois travam a entrega.
A ordem importa: malha muda UV, UV muda textura, ossos mudam animação. Mexeu na 01, rode `--desde 01`.

5. **Malha** (`01_malha.py`). Decida peça por peça: fica, sai, é derretida ou é esculpida. Peça nova com osso, UV e pesos: parta de [`modelos/exemplo/01_malha.py`](../modelos/exemplo/README.md). Confira de frente, costas e lado, e declare a peça solta em `[colisao]`.
6. **Textura** (`02_textura.py`). Comece pelo que `./f estilo` disse que destoa do jogo. Relevo pintado, não cor chapada.
7. **Animação** (`03_animacao.py`). Skill `animar-corpo` antes; `./f ritmo NOME` e `./f revisar NOME --fotos 12` depois. Primeiro os clipes que mais aparecem: idle1, run, attack1 a 4, habilidades. Resto: `encarnar`.
   Depois a física das peças soltas, com `grafo.seguir_caminho` nas curvas para tudo que pende, `ligar` nas transições e `grafo.emendas`.
8. **Efeitos** (`04_efeitos.py`). `./f inventario NOME` diz do que cada um é feito. Forma nova em todas as texturas, BIN e textura juntos, materiais neutralizados, e `./f vfx NOME Q_cas Q_mis --exigir` para a leitura.
9. **Outras malhas**: sombra, clone, invocação, forma alternativa. Olhe risada, dança, recall e morte: é onde a skin antiga reaparece.

## Entregar
10. **Refaça tudo**: `./f construir NOME`. Construção parcial não vale no portão, e refazer depois derruba imagem e crítica.
11. **Meça e corrija** (skill `achar-defeitos-nos-clipes`): `./f revisar NOME --fotos 12`, `./f conferir NOME` e, com par declarado em `[colisao]`, `./f colisao NOME run idle1 attack1 --passo 5`. Existir no original não é aceite.
    O que sobrar, inclusive defeito preexistente, é corrigido ou declarado ao dono, conforme [Validação](VALIDACAO.md#existir-no-original-não-é-aceite).
12. **Arte** (tela de carregamento, capa) e `./f empacotar NOME`.
13. `./f validar NOME`: critérios, regiões protegidas, regressões e a ação inteira. Cada linha que falha diz onde, quanto e o que fazer.
14. **Prova**, uma por pedido: `./f tela NOME CLIPE:0,4,8 --versoes riot nova`, abra a imagem e `./f estado prova NOME ID skins/NOME/trabalho/tela.png --vi "quadro 8: ..."`, com o que você viu.
15. **Crítica** (skill `criticar-antes-de-mostrar`), de quem não fez a skin. Primeiro `./f estado cega NOME`, com a resposta em `./f estado cega NOME CEGA.json`.
    Depois, o mesmo revisor recebe `./f estado rodada NOME`, que já traz o modelo a preencher, e responde em `./f estado critica NOME CRITICA.json`.
16. `./f estado pode NOME`. Recusou, cada linha diz o que falta. Liberou, mostre ao dono com as ressalvas e o que não foi testado, e peça o teste na ferramenta de treino do jogo.
