---
name: pintar-textura-e-uv
description: "Pinta a textura do personagem: relevo, luz pintada, veias, densidade de UV. Use em 02_textura.py e quando a pele ou a roupa parecer lisa, chapada, plástica, borrada, salpicada ou esticada. Para decidir paleta e valor, abra antes escolher-cores-estilo-lol."
---

# Textura

**Toda comparação consulta o catálogo antes** e registra fonte, registro, versão, hash, compatibilidade e incertezas. Sem registro necessário ou compatível, o resultado é inconclusivo. [Regra](../../../docs/VALIDACAO.md#catálogo-em-toda-comparação).

**Consulta antes da edição** — Compare a regra global com a máscara em cópias. Confira a textura reaberta após compressão, o alfa, o foco do rosto e os pixels protegidos em dois fundos. Fluxo comum em `docs/DECISAO.md`.


Paleta, valor e quanto detalhe cabe: `escolher-cores-estilo-lol`, antes desta.

**O jogo quase não ilumina personagem.** A luz está pintada. Textura sem luz pintada parece plástico liso, por melhor que seja a malha.

## Dois métodos
- **Recolorir a Riot** (`efeitos.bicolor`, ou `pintura.rampa` sobre a luminância): guarda o trabalho do artista. Primeiro a tentar.
- **Pintar por posição 3D**, para peça nova: `rasterizar` dá posição e normal por pixel; pinte com funções de `p`. Não há costura e a UV não importa.

## Profundidade
1. altura h(p): volumes grandes + fibras + rugas; 2. `relevo(h, p, n)` vira normal; 3. luz de cima e da frente; 4. `oclusao` e `sulcos` escurecem vãos;
5. `rampa` com 4 a 6 cores, sombra fria e luz quente, ou o contrário; 6. realce pequeno e raro.
Relevo fino demais vira neve na câmera do jogo. Abaixe a frequência antes de baixar a força.

**Veias** crescem sobre o corpo (`pintura.veias`) saindo de raízes escolhidas. Ruído cortado parece mármore.

## Textura esticada
São dois problemas diferentes. `./f esticamento` separa:
- **UV:** o mesmo pixel cobre mais numa direção. Corrija a UV: comprimento em metros, `dobras` em peça longa, ilhas em escala igual.
- **Pose:** a pele estica quando a junta dobra. O original tem ~3 % da área, o que serve de referência e não de aceite. Corrija pesos: `suavizar_pesos`.

Detalhe com a mesma densidade em todas as peças. Compare o mesmo tamanho de tela, não a textura aberta.

Grave com `fm.gravar_tex(P.saida(rel), img, P.orig(rel))`: mantém formato e mipmaps.

**Só acaba quando** você abriu a folha em `--vistas jogo` ao lado do original e `./f esticamento NOME` não piorou.
