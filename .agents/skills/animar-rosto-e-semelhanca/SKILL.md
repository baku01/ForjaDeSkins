---
name: animar-rosto-e-semelhanca
description: "Cabeça e rosto: expressividade facial, expressão nas interações e emotes, olhos, boca, dentes, língua, máscara e semelhança com pessoa ou personagem. Use quando o rosto não parece com ela ou com a referência, ficar estilizado demais, neutro ou sem expressão, a boca ou os olhos não acompanharem o clipe, ou a cabeça ficar sem forma."
---

# Rosto e cabeça

**Toda comparação consulta o catálogo antes** e registra fonte, registro, versão, hash, compatibilidade e incertezas. Sem registro necessário ou compatível, o resultado é inconclusivo. [Regra](../../../docs/VALIDACAO.md#catálogo-em-toda-comparação).

**Consulta antes da edição** — Compare a cabeça contra o peito e a raiz no relatório do clipe. Sem tempo do comando, deixe a latência indeterminada. Preserve o rosto aprovado. Fluxo comum em `docs/DECISAO.md`.


**Semelhança primeiro, estilo depois.** Rosto que o dono aprovou não se mexe, nem "para ficar mais LoL".

Para parecer com alguém, acerte nesta ordem: proporção (distância entre olhos, altura do nariz, largura do queixo), depois sobrancelha e
formato do olho, depois boca, só então pele e maquiagem. Compare no mesmo ângulo e luz, lado a lado. No jogo a cabeça tem ~40 pixels:
sobrancelha, contorno do olho e boca precisam de contraste exagerado na PINTURA, não na malha.

Fique com a malha e os pesos do rosto da Riot. Mova regiões com queda suave e mantenha as pálpebras e os cantos da boca ligados.

**Cabeça de criatura.** Grade azimute × elevação cujo raio vem de músculos (`escultura.raio`): cúpula, arcada, maçã, focinho, queixo. Vantagem: boca e olhos são
curvas em (az, el), servem à malha, à pintura e aos dentes. Mandíbula é casca à parte, presa ao osso `Jaw`; crie dobra interna e parede
escura. Dentes: 2 fileiras irregulares, alguns maiores.

Erros vistos: esfera lisa (parece bola), focinho longo (vira réptil), olho pequeno (some de longe).

**Expressão** vem da mandíbula (6 a 10° respirando, 35 a 45° no golpe), da direção do olhar e dos **olhos**, em todo clipe, também nos da Riot.
- `./f rosto NOME --fotos 12`: boca por clipe, movimento e queixo enterrado. ABRA `trabalho/rosto.png`.
- Olho sem pálpebra: chapa por cima de uma órbita escura, com osso próprio. Aperta 6 quadros antes do bote, arregala com a boca, pisca, e um lado atrasa. Peso misto na cauda e chapa um pouco afastada, ou afunda.
- Boca aberta mostra o que há atrás: faça céu, assoalho e bochechas de carne, e corte o topo do pescoço dentro do crânio.
- `rosto.levantar_queixo` ergue pescoço e cabeça quando o queixo entra no peito; só depois fecha a boca, no máximo pela metade.

**Atuação por clipe.** Um `expressoes.py` na skin: tabela clipe → quadros → olhos, boca, cabeça. O rosto se adianta 3 a 6 quadros ao corpo, um olho aperta mais que o outro, e a careta segura enquanto a pose segura.
- A expressão tem intenção escrita: raiva (apertado, canto de dentro baixo), surpresa (arregala), deboche (um olho mais fechado), prazer (semicerrado), dor, riso. Pisca nas viradas de cabeça.
- Tem de ler na câmera do jogo: exagere o movimento, sem mudar malha nem desenho do rosto aprovado.

**Só acaba quando** você abriu `trabalho/rosto.png` e a folha de perto em sequência (`./f folha NOME clipe:0,4,8 --vistas frente --foco Head --escala 0.9`).

Fotos de pessoas: só as que o dono forneceu para isso, com a permissão de quem aparece. Nunca versione (`skins/*/referencias/` já é ignorada) nem envie a serviço externo.
