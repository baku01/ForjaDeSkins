---
name: achar-defeitos-nos-clipes
description: "Caça defeito pequeno em TODOS os clipes: mão dentro da coxa, língua no peito, membro que atravessa, malha esticada no ar, braço que gira demais, saída cortada, peça sumida ou sobrando, estalo de um quadro, pé abaixo do chão. OBRIGATÓRIA depois de mexer em malha ou animação. Não diz se o movimento é bom: para isso, criticar-antes-de-mostrar."
---

# Procure o defeito, não a confirmação

**Toda comparação consulta o catálogo antes** e registra fonte, registro, versão, hash, compatibilidade e incertezas. Sem registro necessário ou compatível, o resultado é inconclusivo. [Regra](../../../docs/VALIDACAO.md#catálogo-em-toda-comparação).

Para um clipe do catálogo, a sequência e as curvas de `./f referencia render ID --clipe Run --fase apoio_direito --json` permitem conferir cada quadro sem abrir projeto. Veja `docs/REFERENCIAS.md`. Os procedimentos de edição abaixo são independentes da pesquisa.

**Investigação** — `./f decidir consultar NOME` com `--json`. Recupere `--curva atual` e `--curva original`. Confira picos, contato, fechamento e oscilações fora do trecho. Sem contato confiável, fixe `--quadros A:B`. Pare na leitura até haver pedido de edição. Aprofunde por ID e reutilize a consulta em cópia conforme `docs/CONSULTA.md`.

**Opções para investigar uma edição** — Cruze os intervalos do diagnóstico com chão, contatos, continuidade e eventos no arquivo reaberto. Braço, perna, cabeça e tronco são conferidos pela anatomia. Peça que a skin acrescenta só entra com par em `[colisao]`. Fluxo comum em `docs/DECISAO.md`.


O usuário vê o detalhe em um segundo; olhar três quadros bonitos não prova nada. **Parta do princípio de que há defeito** e prove o contrário.

**Retomada obrigatória** ([guia](../../../docs/RETOMADA.md)). No início, ao retomar e antes de editar, validar ou entregar, rode `./f estado retomar NOME --pedido ID --acao E --regiao braco --json` com a ação e a região do pedido. Não repita o que já foi rejeitado. Registre cada achado como evidência com `depende`, e o que faltar em `pendencias`. A Forja confere as assinaturas sozinha, sem hash manual.

## Volta obrigatória
1. `./f revisar NOME --fotos 12` dá a lista inteira da [varredura](../../../docs/VALIDACAO.md#varredura) e fotografa os 12 piores ao lado do original. `./f construir` já termina com o resumo dela.
2. **ABRA `trabalho/revisao.png`** (os achados) e `trabalho/aparencias.png` (cada estado das peças, pelos quatro lados), com as páginas seguintes, se houver. Sem abrir as imagens a volta não conta.
3. Conserte pela origem: a pose do clipe, depois o caminho do tentáculo, por último o resolvedor (`contato.afastar`). Mais voltas do resolvedor não
   salvam pose ruim: de 9 para 15 voltas não mudou nada; mudar o caminho zerou três clipes.
4. Repita até não sobrar `DEFEITO` nem `NÃO VISTO`, que travam a entrega. Do `conferir`, anote o que aceitou e por quê. Defeito que é a intenção vai em `[varredura.intencional]` do `skin.toml`: copie a linha que `revisar` escreve e ponha o motivo. Ela só vale nos clipes e até o valor escritos, e o dono ouve a ressalva.

| Entre colchetes | Onde corrigir |
|---|---|
| `sem conversão` | o esqueleto mudou (osso com outro pai) e o clipe ficou com as trilhas velhas. Na etapa 03, leia com o esqueleto original e regrave com o novo |
| `malha estica A+B` | peso: vértice preso a um osso longe do resto da peça. Os ossos que puxam, as peças e o quadro estão na linha. Skill `modelar-malha-e-pesos` |
| `emenda abre`, `peça se afasta` | duas peças que se encostam no repouso presas a ossos que se separam: iguale os pesos da borda. Quando a linha diz `o corpo se parte no meio`, cada metade segue a sua clavícula: dê aos vértices que coincidem os mesmos pesos. Skill `modelar-malha-e-pesos` |
| `corpo some` | a escala dos ossos ou o evento do grafo. Se é de propósito (a sombra que o servidor cria sozinho), declare |
| `peça pisca`, `peça some`, `peça aparece` | a escala do osso no clipe (até 0,3 a peça some) ou o evento do grafo que liga a submesh. Skill `entender-arquivos-do-campeao` |
| `braco dentro de tronco` e afins | a pose do clipe, depois `references/contato.md` |
| `giro`, `dobra`, `tranco`, `estalo` | a pose entre os quadros citados: ângulo que dá a volta, joelho sem direção, chave que falta ou que sobra. Skill `animar-corpo` |
| `começo de X`, `fim de X`, `ciclo não fecha` | a primeira ou a última pose de X. Só acusa quando o original encosta bem melhor |
| `pé`, `corpo` ou `peça abaixo do chão` | a pose. `contato.pisar` sobe o pé e `contato.levantar_maos`, a garra |

Pele esticada ou amassada num clipe ou ação: `./f acervo deformacao NOME --acao E`. Focos escondidos ou de poucos pixels vêm marcados em `legibilidade`, e diferença contra o original não é defeito por si. Ver [Deformação da pele](../../../docs/DEFORMACOES.md).

## O que os números não veem: passe por esta lista em folha
- [ ] **Falta algo?** Conte mãos, pés, língua, olhos, em cada família: parado, correndo, golpe, habilidade, piada, dança, recall, morte, renascimento.
- [ ] **Sobra algo?** Arma da Riot pendurada, chapa solta nas costas, adereço antigo.
- [ ] **Um quadro só:** a mão que salta no meio de um golpe rápido passa em parte dos casos. Veja o golpe em câmera lenta (`./f video NOME CLIPE --lento 3`).
- [ ] **Língua, cabelo, tentáculo** no peito, no rosto ou na frente dele.
- [ ] **Mão e lâmina** em coxa, tronco, rosto. Boca fechando em cima da língua.
- [ ] **Pés:** abaixo do chão, escorregando, na ponta sem motivo.
- [ ] **Troca de clipe:** golpe → corrida no meio do golpe, parado → corrida, habilidade → parado.
- [ ] **Abre e fecha** (casca, arma): borda começa antes, costura invisível fechada, nada atravessa por dentro.
- [ ] **Costas e lado**, não só a frente. **Sombra ou clone** também.
- [ ] **Câmera do jogo** em 300 px: dá para entender a ação?

## Desconfie
- Clipe diferente com número idêntico: a medida pode não estar olhando a peça certa.
- Peça escondida ou encolhida contando como colisão; e o contrário: peça visível que ficou fora de `[colisao.partes]`.
- Mudou uma coisa "que não afeta animação"? Afeta. Tirar a lâmina revelou que a mão estava encolhida embaixo dela.
- Medida que diz 0 defeito na primeira vez.
- **Da média verde.** Uma versão com 90 % das medidas de osso na faixa foi rejeitada: todo osso pesava igual, à vista ou não. Comece por `./f tela NOME clipe` na câmera do jogo e `--medir`, que contam pixel.
- **Da própria prévia.** Se a pessoa estranhar a imagem, conserte a prévia antes de discutir a skin (a de pontos soltos saía granulada e cortava a garra).
- **Da queixa que volta.** Voltou igual, a hipótese está errada: não ajuste o mesmo botão. Anote o rejeitado no `estado.json` da skin (`veredito`), com a frase dele.

## Aceitável
Roçar abaixo de 1,5 cm; escuro dentro de escuro por um ou dois quadros num golpe rápido. O que o original também faz **não entra aqui**: registre que é preexistente e corrija ou declare ao dono.
Arma que nasce de propósito acusa "estalo". **Não aceite só pelo nome do osso:** meça também a distância dela até a mão, contra o original. Já aceitamos um estalo desses e a arma flutuava a 1,2 m da mão.

Mão ou peça que entra no corpo: `references/contato.md` diz qual ferramenta usa cada caso.

`./f revisar NOME --exigir` devolve erro se sobrar defeito ou clipe não visto: use como portão automático.
