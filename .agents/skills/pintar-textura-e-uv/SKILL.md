---
name: pintar-textura-e-uv
description: "Pinta a textura do personagem: relevo, luz pintada, veias, densidade de UV. Use em 02_textura.py e quando a pele ou a roupa parecer lisa, chapada, plástica, borrada, salpicada ou esticada. Para decidir paleta e valor, abra antes escolher-cores-estilo-lol."
---

# Textura

**Toda comparação consulta o catálogo antes** e registra fonte, registro, versão, hash, compatibilidade e incertezas. Sem registro necessário ou compatível, o resultado é inconclusivo. [Regra](../../../docs/VALIDACAO.md#catálogo-em-toda-comparação).

**Consulta antes da edição** — Compare a regra global com a máscara em cópias. Confira a textura reaberta após compressão, o alfa, o foco do rosto e os pixels protegidos em dois fundos. Fluxo comum em `docs/DECISAO.md`.


Paleta, valor e quanto detalhe cabe: `escolher-cores-estilo-lol`, antes desta.

**O jogo quase não ilumina personagem.** A luz está pintada. Textura sem luz pintada parece plástico liso, por melhor que seja a malha.

**Retomada obrigatória** ([guia](../../../docs/RETOMADA.md)). No início, ao retomar e antes de editar, validar ou entregar, rode `./f estado retomar NOME --pedido ID --acao E --regiao braco --json` com a ação e a região do pedido. Use `--regiao pintura`. Registre parâmetros, provas com `depende` em `textura`, restrições e, à parte, a hipótese. A Forja confere as assinaturas sozinha, sem hash manual. A/B não aprova.

## Dois métodos
- **Recolorir a Riot** (`efeitos.bicolor`, ou `pintura.rampa` sobre a luminância): guarda o trabalho do artista. Primeiro a tentar.
- **Pintar por posição 3D**, para peça nova: `rasterizar` dá posição e normal por pixel; pinte com funções de `p`. Não há costura e a UV não importa.

## Profundidade
1. altura h(p): volumes grandes + fibras + rugas; 2. `relevo(h, p, n)` vira normal; 3. luz de cima e da frente; 4. `oclusao` e `sulcos` escurecem vãos;
5. `rampa` com 4 a 6 cores, sombra fria e luz quente, ou o contrário; 6. realce pequeno e raro.
Relevo fino demais vira neve na câmera do jogo. Abaixe a frequência antes de baixar a força.

**Veias** crescem sobre o corpo (`pintura.veias`) saindo de raízes escolhidas. Ruído cortado parece mármore.

**Músculo se pinta por volume, não por contorno.** Na altura, o sulco entra duas vezes: um vale largo (uns 2 cm), que deixa cada massa convexa e com luz própria, e um fio estreito no fundo dele. Só o fio parece placa de armadura.
**Perna e flanco são verticais em repouso.** A luz de cima não os alcança e eles saem quase lisos. Some janelas de luz de frente e de trás, na altura deles. Janela de brilho estreita dá borda viva; larga vira placa branca no trapézio.
**Parte sem desenho.** `construir` avisa e `./f cor NOME` dá o número de cada uma: `desenho_perna`, `desenho_braco`... é o contraste (dL) dos traços de até 4 cm. Na Riot a perna vai de 1,0 a 4,0, com 2,1 no meio. A média da skin inteira esconde a parte lisa.
**Duas pinturas que se encontram** (pé novo e canela, luva e braço): nos últimos centímetros as duas usam a mesma normal e a mesma conta de luz, medida no lugar em que a pele ficou. Textura derivada (sombra, clone): ajuste a conta que leva uma à outra nas duas que você recebeu e passe a nova por ela.

## Textura esticada
São dois problemas diferentes. `./f esticamento` separa:
- **UV:** o mesmo pixel cobre mais numa direção. Corrija a UV: comprimento em metros, `dobras` em peça longa, ilhas em escala igual.
- **Pose:** a pele estica quando a junta dobra. O original tem ~3 % da área, o que serve de referência e não de aceite. Corrija pesos: `suavizar_pesos`.

Para achar o quadro e a face, `./f acervo deformacao NOME --acao E --prancha .cache/referencias/NOME-E.png`. A UV é a do arquivo, sem o shader. Ver [Deformação da pele](../../../docs/DEFORMACOES.md).

Detalhe com a mesma densidade em todas as peças. Compare o mesmo tamanho de tela, não a textura aberta.

## UV de peça nova
1. `malha.desenrolar(p, f)` estende a peça no plano, em metros e sem dobrar. Ela precisa ter uma borda só: tubo e bola pedem um corte, com os vértices de um caminho de arestas repetidos (perna e braço, por trás). Sem o corte a borda amassa e a costura aparece riscada.
2. `pintura.canto_livre(pecas, w, h)` diz onde ela cabe no atlas. Passe TODAS as submalhas que usam a textura, de todos os modelos: a sombra costuma dividir o desenho. Peça que você tirou libera o canto dela.
3. Os dois lados do corpo podem olhar o mesmo desenho, espelhado. Escala de 8 a 11 pontos por centímetro numa textura de 2048.

Grave com `fm.gravar_tex(P.saida(rel), img, P.orig(rel))`: mantém formato e mipmaps.

**Só acaba quando** você abriu a folha em `--vistas jogo` ao lado do original e `./f esticamento NOME` não piorou.
