# Descoberta de componentes

O catálogo consulta arquivos locais sem criar projeto, tocar no estado ou editar o cliente. Uma descoberta aponta onde investigar. A presença de uma palavra no arquivo não confirma a aparência em cena.

Para procurar sem saber o nome do campeão, veja o [vocabulário aceito](VOCABULARIO_CATALOGO.md). A conferência de uma edição é outro fluxo, descrito em [Investigação e validação](VALIDACAO.md).

## Descobrir, inspecionar e comparar

```sh
./f catalogo cobertura
./f catalogo buscar "tentáculos" --top 8 --json
./f catalogo buscar "tentáculos" --localizacao costas --excluir vfx
./f catalogo buscar tentaculos --implementacao esqueleto
./f catalogo buscar tentaculos --implementacao vfx --modo exata
./f catalogo buscar apendices --comportamento ondulacao --acao run
./f catalogo buscar "tecido inercia" --miniaturas
./f catalogo buscar transformacao
./f catalogo buscar "squash and stretch queda"
./f catalogo detalhar sylas/46 --componente L_WhipA --acao run --cor
./f catalogo render sylas/46 --vistas todas
./f catalogo render sylas/46 --vistas costas --foco material:Whip_Left --isolar
./f catalogo render sylas/46 --vistas costas --foco L_WhipA --isolar --esqueleto
./f catalogo comparar sylas/46 nami/51 --componente tentaculo --acao run --amostras 4
./f catalogo semelhantes NOME --componente tentaculo --acao run
./f catalogo investigar NOME --componente tentaculo --acoes idle,run,attack,spell --incluir-equivalentes --excluir recall,invocacoes
./f catalogo investigar NOME zed/31 --componente tentaculo --acoes spell4
```

Use o campo `id` (campeão/slot) para abrir uma referência. O identificador de parte acrescenta implementação e nome técnico. O nome do osso seleciona uma série específica. A comparação com `--componente` acrescenta estatísticas, curvas e distâncias à prancha. Use `--sem-imagem` para consultar apenas números. As imagens ficam na cache de referências. Compare as poses de vários ângulos e abra a sequência antes de concluir sobre movimento. O foco de material usa submalha. O isolamento por osso mantém triângulos com peso médio de 50% ou mais no grupo. A sobreposição mostra parentesco real, inclusive ossos irmãos. Pode haver oclusão, distorção por projeção ou corte.

Em Python importe `buscar`, `detalhar`, `semelhantes`, `comparar` e `cobertura` de `forja.catalogo`. Para pranchas use `forja.catalogo_visual.renderizar(['sylas/46'], vistas='costas')`. A API de busca recebe os mesmos filtros nomeados da CLI. O índice é derivado de `base/dados/lol.sqlite`. Recupere a base com `./f base restaurar` se faltar. A extração detalhada exige o cliente correspondente.

## Investigar antes de escolher

`investigar` acompanha a mesma peça em todas as ações pedidas e devolve rankings separados por movimento, tempo, estrutura, forma e cor. Sem IDs, ele descobre candidatos. Com IDs, compara somente os informados.

- `clipes` lista as ações válidas de cada lado, com quadros, fps e duração. Só ações válidas nos dois lados entram em movimento e tempo. `lacunas` explica exclusões por visibilidade, movimento, retração, ausência ou falha de medição. O mesmo nome de ação não garante o mesmo evento.
- `persiste_ms` subtrai o último intervalo ativo da base do último da ponta e converte a diferença em ms. Cada sinal deve passar de 25% do próprio pico. `ultimos_blocos` mostra início e fim inclusivos, contando de zero (intervalo i liga os quadros i e i+1). Um intervalo sozinho recebe `isolado`. Em `zed_simbiose`, falta Spell4 e Spell4_Dash tem 28 quadros a 15 fps (1.800 ms). Na Tent_AE_1 a base termina em 16 e a ponta volta só em 25. Uma rodada anterior registrou em `zed/31`, para R_BotTentacle1, um clipe de 28 quadros a cerca de 31 fps (871 ms), com fins em 2 e 3. Esses números são históricos e não descrevem Spell4, que na [inspeção de 24/12/2026](#inspeção-da-geometria-do-patch-16248469498) tem 46 quadros a 30 fps. Os 600 e 32 ms descrevem os últimos cruzamentos de limiar. Não há confirmação de resposta ao mesmo impulso.
- `ocultas` lista peças homônimas escondidas e `aparece_em` mostra em quais clipes e a partir de que quadro surgem. Total 0 significa que nenhum evento do grafo as mostra. Forma, equipamento ou efeito ainda podem mostrá-las.
- Com `--incluir-equivalentes`, uma analogia (cabelo, capa, cauda) aparece ao lado da peça pedida quando esta não tem clipe comparável, e sai marcada como `analogia a verificar`.
- `--excluir recall` usa os eventos, não o nome. Descarta só o que aparece apenas no recall.
- Na estrutura, `comp` usa a mediana dos comprimentos em cena nas mesmas ações válidas em ambos os lados. Sem ação comum, há aviso e ambos usam repouso. Os chicotes de `sylas/46` em Run medem de 16% a 41% mais que no repouso. Para a escala estrutural usa-se Run quando comum, depois a primeira ação comum em ordem alfabética.

Casos reais no patch 16.24, também usados em `testes/teste_catalogo.py`:

| Referência | O que o nome sugeria | O que os arquivos mostram |
|---|---|---|
| `sylas/46` | 12 chicotes | 6 no corpo. Os 6 `VFX_*_Whip` ficam ocultos e surgem em W, R, recall e retorno |
| `nami/51` | 11 tentáculos | 3 na cauda. Os 8 `Tentacle_Prop` surgem em riso, dança, provocação e corrida da base |
| `zed/31` | peça só de recall (`RecallTorso`) | Oculta em corrida e ataque. Visível também no R e no riso |
| `illaoi/0` | referência de corrida | Em Run os gomos de C_Tentacle1 têm comprimento zero, mesmo com a submalha visível. Verifique `Spell3_A` e recall separadamente |
| `yasuo/45`, `shaco/23` | tentáculos do corpo | Só aparecem no recall |

## Evidência e expansão

- Os registros `cadeias` apontam para uma ocorrência não aditiva medida por conteúdo. Na ausência de ação, a consulta prefere corrida, depois repouso. Uma ocorrência por categoria não representa todas as variantes. Para conferir o grafo, use `./f referencia animacoes ID --json`.
- `cores.submeshes` fornece nomes e cor representante. `cores_formas` inclui formas de personagem, condições e equipamentos. Uma forma alternativa não demonstra transformação durante uma magia. `vfx_sistemas` informa emissores, malhas, erosão e distorção. O nome de um sistema não garante partículas visíveis.
- `SKL/SKN` combina pais, hierarquia e pesos. A localização é estimada pela ancestralidade e pelo deslocamento em relação ao tronco em repouso. `costas` exige projeção dorsal acima de 3% da altura para raízes no tronco. Ossos auxiliares podem estar recolhidos ou desligados. Um braço solto e uma corrente articulada podem ser mecanicamente semelhantes.
- A busca exata exige as facetas normalizadas no mesmo componente. A associada também considera chicotes e braços longos segmentados como hipóteses tentaculares. A parcial aceita fragmentos. `--excluir` remove facetas da peça. `--id` restringe o slot e permite consultar medidas de outro slot do mesmo campeão com os mesmos identificadores de SKL, SKN e grafo. Confira `origem_equivalente`. Não herde textura ou partículas por esse vínculo.
- `GRUPOS` contém sinônimos e `PADROES` expressões sobre nomes técnicos. Acrescente um positivo e um contraexemplo aos testes ao ampliar a taxonomia. `facetas` reúne as regras calculadas. Ondulação exige indicador de onda ≥ 0,6 e atraso positivo. Arrasto acima de 100 ms é uma hipótese de inércia. Compressão e extensão exigem razões abaixo de 0,95 e acima de 1,05 da distância quadril–peito. Em queda detectada a janela vai de 200 ms antes a 350 ms depois do pico de descida. Esses limites são heurísticas locais.
- As classificações são inferidas. A verificação visual fica separada em `catalogo_observacoes.json`, por patch e assinatura do grupo, e só é anexada depois da ordenação. Registre pose, observação e assinatura da imagem inspecionada. Não distribua a imagem do cliente.
- A busca reversa aceita projeto ou ID. Entre vários candidatos, prioriza grupo ativo, sem prefixo VFX e mais longo. Passe um osso para controlar a seleção. A cor compara RGB difuso amostrado. O shader final pode mudar a aparência.

## Como comparar as medidas

Para cada campo comum, divida a diferença pela escala. A distância é a raiz de **média dos quadrados + (1 − cobertura)**. A cobertura divide a interseção pela união dos campos finitos. Assim uma falta unilateral custa uma unidade quadrática ponderada pela fração ausente, sem diluir o erro observado. Campos que faltam aos dois não penalizam. `ausentes` traz duas listas na ordem alvo e candidato, incluindo faltas comuns. Exigem-se ao menos dois campos comuns em estrutura e três nas demais dimensões. Essa penalidade é uma heurística.

`erro_rms` mostra a raiz da média dos quadrados antes da penalidade. `cobertura` mostra a fração observada. Mantivemos o coeficiente 1 da penalidade por falta de julgamentos independentes.

As escalas de movimento, exceto `oposicao_giro`, e as de `gomos` e `comp` usam (P95 − P5) / 3,29 por categoria. É a largura central de 90% em unidades de desvio padrão de uma normal. Exigimos 100 valores finitos por campo (cerca de cinco em cada cauda) e largura positiva. Com menos dados ou sem categoria, `recuo_corrida` lista os campos comparados pela escala fixa de corrida. Os demais valores em `ESCALAS` são heurísticos. No patch abaixo, a escala de persistência em repouso é 703,05 ms e a de esticamento em ataque é 0,31411.

Para reproduzir, abra `catalogo._abrir()`, execute `catalogo._indice(db)` e use `numpy.percentile` linear nos valores presentes de cada coluna desta consulta do patch 16.24.8469498, sem detalhes da cache.

```sql
SELECT c.* FROM idx.elos e JOIN cadeias c ON c.rowid=e.linha WHERE e.categoria='corre'
```

Em corrida são 3.475 linhas, 1.913 com atraso por gomo e 312 com persistência. Para `segue_ms`, use apenas as 3.031 com `segue_corr > 0.3`. Troque `corre` pela categoria desejada e mantenha o mesmo corte. A correlação arredondada não permite reconstituir empates entre picos. O detalhe recalcula com o sinal completo.

A âncora é o pai direto. O portador das séries segue `estudo.correntes`, pelo ancestral corporal ou, na falta deste, pelo osso corporal mais próximo em repouso. O comprimento em cena soma os gomos dentro de cada quadro. `sem_curva` distingue repouso abaixo de 3 cm, posição não finita e gomo abaixo de 0,00001 m em qualquer quadro. Uma cadeia pode se mover e ainda assim falhar nesse corte, como M_HairB1 de sylas/46 em Idle1.

A curva mede deslocamento da ponta no referencial do portador em comprimentos medianos da peça, com 32 amostras. No tronco usa a razão de comprimento atual e repouso. Em ciclos detectados por `medir._fecha`, exclui o fechamento e começa na pose mais distante da média, com desempate pelas coordenadas da ponta. `origem_fase` registra essa posição no clipe. Para dois ciclos, testa as 32 rotações pelo menor RMS e calcula DTW uma vez, com banda de 1/8. `deslocamento_fase` soma a diferença das origens e o ajuste circular em voltas de −0,5 até menos de 0,5. Positivo indica avanço da leitura do candidato. `atraso_fase` é o atraso residual por correlação. Se algum clipe for aberto, usa as curvas desde o primeiro quadro (`curva_linear` nos ciclos), sem rotação. A fase estimada não garante coincidência de eventos ou apoios.

Quando a mesma pose extrema reaparece, as poses seguintes em ordem circular desempatam pelas coordenadas. O tronco preserva a razão absoluta quadril–peito desde o primeiro quadro e a janela da queda. Sua curva é linear, sem alinhamento circular.

## Cobertura e custo

A busca reserva um destaque por combinação de implementação e tipo de evidência. Assim, no topo de oito, as três implementações com evidência direta e por analogia podem ocupar até seis lugares. Os demais seguem a pontuação geral. Uma segunda analogia da mesma categoria pode ficar bem abaixo no ranking. Para explorar uma implementação só, use `--implementacao`.

A busca guarda alternativas por nome e conteúdo até eliminar repetições. Se duas skins usam os mesmos recursos e compartilham uma cadeia, a segunda ainda pode aparecer por outra cadeia. Só uma peça exibida ocupa a vaga da skin e o destaque da categoria.

`./f catalogo indexar sylas/46 nami/51 --acao run --cor` enriquece IDs específicos. Rode `./f catalogo indexar --todos` somente com a máquina disponível. O lote percorre em série os registros com malha declarada. Para incluir uma ação ou cor, acrescente as opções correspondentes. A cache fica em `.cache/referencias/catalogo`, identificada por patch e arquivo da base. A inspeção confere o WAD por data e tamanho. Grupos sem cor nem ação reutilizam resultados para os mesmos recursos no mesmo WAD. Após troca do cliente atualize a base antes de reutilizar resultados. A cache de render verifica conteúdo. Resultados mudam conforme a cobertura local. Zero resultados pode indicar falta de medições. Nenhum modelo remoto é invocado.

## Metodologia e avaliação

A [recuperação parcial de formas 3D](https://jcst.ict.ac.cn/article/doi/10.1007/s11390-013-1382-9) motivou descritores por peça. A [indexação de movimento por características geométricas](https://www.audiolabs-erlangen.de/content/05_fau/professor/00_mueller/03_publications/2005_MuellerRoederClausen_EfficentMocapRetrieval_CBMI.pdf) orientou a comparação relativa ao portador. Da [busca facetada em grafos](https://www.sciencedirect.com/science/article/abs/pii/S1570826815001432) vieram o vocabulário e os vínculos entre entidades, implementados com relações SQLite. Para [recuperação multimodal composta](https://link.springer.com/article/10.1007/s44267-025-00086-x), a consulta combina texto, medidas e inspeção visual separável. Uma ontologia externa, banco vetorial e embeddings ficam sem justificativa enquanto faltar um teste independente que demonstre ganho.

Execute `.venv/bin/python -m testes.avaliar_catalogo` para comparar a base (`buscar(..., enriquecido=False)`) e a busca enriquecida padrão. A inspeção pode revelar outras peças e facetas, como localização. A fonte, a existência de pesos e a localização fora da consulta não dão prioridade. Os alvos ficam no avaliador. A lista de positivos é incompleta e inclui referências estruturais. MRR, nDCG e recall medem apenas a recuperação desses alvos. O tamanho é medido em bytes UTF-8. Uma avaliação de falsos positivos e negativos e de tokens exatos requer julgamentos independentes e o tokenizador do modelo. Veja [o Taskboard](../Taskboard.md).

## Revisão de 24/12/2026 sobre 0c65f55

Patch `16.24.8469498+branch.releases-16-24.content.release`. A busca funciona sem projeto, investigação de edição ou aprovação. Comece sem indicar o campeão. Guarde o JSON se quiser abrir outras peças do mesmo resultado.

```sh
./f catalogo buscar "tentáculos" --pecas --json > /tmp/forja-pecas.json
./f catalogo buscar "tentáculos nas costas durante a corrida" --pecas --json
./f catalogo buscar "tentáculos" --localizacao costas --acao run --pecas --json
.venv/bin/python -m testes.piloto_catalogo
```

`candidatos` é o resumo por skin. Em Python, `r = buscar("tentáculos", pecas=True)` e `r["pecas_por_id"][r["candidatos"][0]["id"]]` recuperam as alternativas sem buscar de novo. Também estão disponíveis IDs abaixo do corte. `ranking` registra ordem bruta, posição, posições sem diversidade ou sem limite por skin e motivo de supressão. Posição nula indica supressão. `pontuacao` é a chave de ordenação lexicográfica, sem significado de probabilidade. `recusas` detalha os descartes depois de casar os termos. `exclusoes` conta também as entradas sem os termos e repetições.

`filtros` explicita termos, ação, localização, implementação, comportamento, exclusões, avisos e palavras não resolvidas. `expressao_desconhecida` interrompe a busca estrita. `acao_sem_cobertura` indica zero entradas examinadas para a ação no recorte. `sem_correspondencia` indica que houve dados, mas nenhuma peça satisfez os filtros. Uma família como `attack` aceita variantes. `attack1` exige a variante identificada. Confira avisos em caso de duas ações ou negação composta. Em `buscar`, excluir uma ação ou invocações interrompe a consulta. Em `catalogo investigar`, `--excluir` aceita `invocacoes` e, entre as ações, somente `recall`. Para deixar outra ação de fora, omita-a em `--acoes`. Fragmentos literais são opção explícita de `--modo parcial`.

| Pedido | Termos e filtros estruturados | Resultado no piloto de 19 IDs |
|---|---|---|
| tentáculos nas costas durante a corrida | tentaculo, costas, run | 0. Entre os 82 indícios, 43 em outro local, 37 sem localização e 2 ocultos no grafo |
| tentáculos nos braços | tentaculo, bracos | 2. arm_tentacle_1 de tryndamere/4 e L_WhipA de sylas/46 |
| apêndices dorsais articulados | apendice, costas, esqueleto | 3. Ult_Bot_Cape_01, C_JacketTail1 e L_Spike_Lasher01. A consulta não exige ação |
| apêndices com movimento orgânico | apendice, movimento_organico | 1.005 IDs incluindo cadeias da base. O primeiro é Recall_Chain_1 de nautilus/36 |
| tentáculos visíveis durante a habilidade, sem VFX | tentaculo, spell, visivel, excluir vfx | 5. Outras 26 entradas ocultas e 50 sem informação de visibilidade |

Os cinco pares têm filtros, candidatos, estado, exclusões e contagem iguais, sem termos não resolvidos. `motivos.nominais` usa os tokens técnicos de `segmentar`, inclusive compostos. `evidencia` traz origem e medições disponíveis. Um chicote pode servir pela curvatura e por como é preso, sem demonstrar que é um tentáculo. `organico` descreve aparência inferida pelo nome. `movimento_organico` é uma aproximação por onda ≥ 0,6, atraso por gomo positivo e amplitude da ponta > 5°. Movimento amplo também pode vir de uma corrente. A estimativa positiva do grafo não demonstra área visível, ausência de oclusão nem movimento útil. A ocultação conhecida de uma peça no mesmo ANM vale também para sua linha em `cadeias`.

### Ensaio repetível

O módulo `testes.piloto_catalogo` fixa IDs e ações fora da consulta. Usa o índice derivado habitual em uma pasta temporária, com a base de origem somente para leitura. A segunda passagem exige os mesmos pares, multiplicidades, falhas e hashes de conteúdo. O manifesto de 19 slots foi reconstruído a partir de entradas antigas da versão `df989cec343a91f3`. Não há manifesto do piloto histórico que permita garantir a identidade daquela execução.

Em `.cache/referencias/revisao/`, `indice.json` (o do piloto `ccd4f5516666d916` está agora em `piloto-ccd4f551/`) registra patch, versão das medidas, IDs, ações, linhas, hashes, falhas e custos. `base-ranking.json` e `enriquecida-ranking.json` guardam todas as peças concorrentes nas quatro consultas originais. Compare por consulta, componente, ação e fonte. `avaliacao.json` traz as posições e os julgamentos das 20 consultas. `pedidos.json` guarda os cinco pares equivalentes. Cada execução atualiza esses relatórios locais.

| Conjunto e modo | MRR@8 | Recall@8 | nDCG@8 | Precisão mínima@8 | Julgados/retornados | ms totais | bytes UTF-8 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Piloto por ID, base | 0,208 | 0,200 | 0,159 | 0,125 | 4/16 | 2.300 | 15.395 |
| Piloto por ID, enriquecido | 0,583 | 0,700 | 0,567 | 0,188 | 6/19 | 1.847 | 20.838 |
| Avaliação por peça, base | 0,249 | 0,196 | 0,194 | 0,107 | 12/64 | 2.858 | 57.352 |
| Avaliação por peça, enriquecida | 0,475 | 0,423 | 0,394 | 0,170 | 19/86 | 3.219 | 107.817 |

Piloto de calibração com quatro consultas e 12 pares consulta-ID. Avaliação separada com 55 alvos em 14 consultas positivas e dois controles de ausência nominal nas submalhas, ambos sem resultados nos dois modos. Os controles não entram nas médias de ranking. O ganho é binário por ID único com uma peça compatível, na localização, implementação e ação pedidas. Os desconhecidos ocupam posição sem ganho. Recall e nDCG usam apenas os positivos conhecidos. Precisão mínima divide os acertos por oito mesmo com vagas vazias. Cobertura é a fração julgada. Sobram 67 desconhecidos em 86 retornos enriquecidos. Os custos são de uma passagem local, com possível cache do sistema operacional.

Na consulta genérica, velkoz/0 ficou em 3º, illaoi/0 em 8º, nami/51 em 15º e zed/31 em 19º nos dois modos. A fonte dos quatro representantes mudou de cadeias para SKL/SKN. sylas/46 passou de Whip_Left em 43º a L_WhipA em 37º. Não houve saída de alvo do top 8. Sem o limite por skin o top 8 permaneceu idêntico. Sem diversidade ele se restringiu a slots de illaoiminion e illaoi, com 1/5 e velkoz/0 em 26º. Nenhum peso específico por campeão. O histórico de 3/5 para 2/5 segue sem reprodução. Braços e costas passaram de nenhum alvo para 1/1 cada. A consulta por esqueleto manteve os mesmos oito IDs e 2/5.

Na avaliação separada, os acertos em cauda Attack1 passaram de 0 a 1 e em cabelo Spell1 de 0 a 2. Em Run com localização, cauda no quadril, cabelo na cabeça e capa dorsal passaram de 0 a 1, 2 e 1. Cabelo Idle, tecido Spell e capa Run ampla seguem sem positivo conhecido no corte. Cauda Run e asas Attack mantiveram um acerto cada. Nas malhas, asas, chifres e garras mantiveram 1, 5 e 3. Fumaça em VFX manteve 1.

### Cobertura e retomada

15.329 slots, 15.325 com malha declarada e 3.597 pares distintos de referências SKL/SKN. Um par de caminhos não prova igualdade de texturas, grafo ou ações. A versão de medidas `ccd4f5516666d916` levou 9,19 s e acrescentou 2.203.648 bytes após criar o índice vazio. Foram 19 slots, 19 geometrias, 19 repousos com cor e 74/76 pares de ação, com 753 curvas nas 1.213 ocorrências de peças incluindo repouso. Faltou Spell1 exato de masteryi/116 e yasuo/45. O índice atingiu 5.668.864 bytes. Retomada de 93 linhas em 0,33 s, sem crescimento ou divergência de conteúdo.

Para ampliar, comece por lotes de IDs com geometria distinta em repouso. Depois meça cor e cada ação por slot usando `./f catalogo indexar ID1 ID2 --acao run`. Registre falhas, tempo e espaço a cada lote antes de prosseguir. Retome os mesmos IDs para reutilizar os sucessos e reexaminar as lacunas. Confira a versão e a cobertura antes de misturar amostras. Não extrapole o custo das 19 geometrias para todos os slots. Os números desta seção são do piloto datado e o lote integral não fazia parte dele. A ampliação em repouso feita depois está em [Ampliação em repouso](#ampliação-em-repouso).

### Inspeção da geometria do patch 16.24.8469498

A busca inicial foi ampla, sem os alvos. Reabrimos IDs da lista, com câmera de costas e de jogo, e isolamos três componentes. As 14 pranchas cobrem 11 pares de slot e ação em 7 slots. As assinaturas das imagens inspecionadas por peça estão em `forja/catalogo_observacoes.json`. A observação da sequência só acompanha a mesma peça, patch, assinatura, folha e ANM.

| ID e peça | Folha e ANM, 30 fps | Quadros inspecionados | Evidência e limite |
|---|---|---|---|
| sylas/46 L_WhipA | RunBase dd72bb3278d62519 | 0, 22, 45, 68, 90 | Faixa roxa muda de lado entre 22 e 68. Correntes se sobrepõem. Seis irmãos em L_Elbow pelo esqueleto. Serve para analogia no braço |
| nami/51 M_Tentacle1 | Run_Base d46f837eff7aa3a0 | 0, 30, 60 | Prolongamento central de Tail1. Pouca variação de curvatura nas amostras |
| zed/31 R_BotTentacle1 | Spell4 e04ce0561776cb70 | 0, 11, 22, 34, 45 | Chest, tronco, RecallTorso. Grafo 1, curva escura isolada. No corpo a contagem de pontas é incerta |
| mesma peça de zed/31 | Idle_Ready f8992cad4717f1b4, Run_Base febb019d6286fb17 | 0 e 40, 0 e 30 | Grafo 0 e peça indistinguível nos extremos |
| mesma peça de zed/31 | Attack1 330e58835e65d1a3, Spell1 77d0a65bd2ef617f | 0 e 9, 0 e 11 | Grafo 0 e peça indistinguível nos extremos |

O registro histórico de 28 quadros a cerca de 31 fps, em [Investigar antes de escolher](#investigar-antes-de-escolher), não corresponde ao Spell4 identificado nesta rodada, com 46 quadros a 30 fps. Não transfira aqueles tempos para esta sequência. Controles de contexto sem isolamento foram illaoiminion/0 Attack1_BASE q0/40/80, amumu/23 Run q0/8/17, velkoz/0 Run q0/120/240 e evelynn/24 Run_Base q0/60/120. Os prolongamentos vermelhos visíveis de Evelynn não identificam os dois ossos dorsais ocultos pelo grafo. As pranchas de referência não reproduzem partículas, material final nem física do cliente.

```sh
./f catalogo render sylas/46 --acao run --vistas costas,jogo --amostras 5 --foco L_WhipA --isolar --esqueleto --json
./f catalogo render zed/31 --acao spell4 --vistas costas,jogo --amostras 5 --foco R_BotTentacle1 --isolar --esqueleto --json
./f catalogo render nami/51 --acao run --vistas costas,jogo --amostras 3 --foco M_Tentacle1 --isolar --esqueleto --json
```

Retire `--foco NOME --isolar --esqueleto` para verificar a composição inteira. Para os demais estados de Zed, use a ação correspondente, `--vistas costas --amostras 2`.

## Ampliação em repouso

Registro de 24/12/2026 no patch `16.24.8469498+branch.releases-16-24.content.release`. A cobertura integral vale **somente para o repouso**, sem estender ações ou cor. Cada assinatura de medidas exige a sua própria passagem, e a validação final ainda será feita.

| Etapa | Assinatura | Slots lidos | Falhas | Geometrias | Tempo | Crescimento do índice |
|---|---|---:|---:|---:|---:|---:|
| Amostra com geometrias distintas | `1e0409c766627cb0` | 100/100 | 0 | 100 | 2,094 s | 544.768 bytes |
| Passagem 1 | `1e0409c766627cb0` | 15.296/15.325 | 29 | 3.583 | 79,996 s | 91.009.024 bytes |
| Passagem 2 | `874877d4a00ddd42` | 15.325/15.325 | 0 | 3.597 | 84,933 s | 221.184 bytes |

São 15.325 slots com malha declarada entre 15.329, com 3.597 pares SKL/SKN. O crescimento da passagem 2 é o acréscimo sobre o índice já existente, que chegou a 100.007.936 bytes, e não o custo de um índice novo. Entre as passagens, o núcleo passou a ler SKN 0.1 e 1.1 e `estudo.wad_catalogo` passou a alcançar o arquivo auxiliar TFTChampion. Essa leitura para o catálogo não o torna jogável.

A retomada com `./f catalogo indexar --todos --json` levou 15,052 s. `retomada.json` registra 15.325 analisadas sem falhas, e o tempo foi informado por quem executou, pois o arquivo não o guarda. Os demais números estão em `repouso-amostra.json`, `repouso-antes.json` e `primeira-passagem/repouso.json`, na pasta local `.cache/referencias/revisao/`. Os arquivos da assinatura final estão descritos no [Registro final](#registro-final-sobre-0c65f55).

### O que a ampliação mudou na busca por tentáculos

A consulta genérica em `ampla-repouso.json` retornou 263 IDs. Dos cinco alvos do piloto, só `velkoz/0` ficou entre os oito primeiros, 1/5 contra 2/5 no piloto de 19 IDs. As ações seguem cobertas apenas onde foram medidas localmente, e essa cache difere da usada no piloto.

| Alvo | Posição na ampliação | Observação |
|---|---:|---|
| velkoz/0 | 3 | mesma posição do piloto |
| illaoi/0 | 13 | era 8 |
| nami/51 | 20 | fora do topo |
| zed/31 | 35 | fora do topo |
| sylas/46 | 95 | fora do topo |

Sete variantes de `illaoiminion` precedem `illaoi/0`, contra duas no piloto. Elas têm 13 gomos, contra 12, e assinaturas distintas. Sem o limite por skin, `illaoi/0` vai para a posição 15. Sem diversidade fica em 8, mas `velkoz/0` cai para 71. Nos dois contrafactuais o resultado é 1/5. Os cinco alvos continuam em `pecas_por_id`. A pontuação não foi ajustada para recuperar o resultado do piloto.

O que se observa são posições e concorrentes. Os oito primeiros são `illaoiminion/0`, `amumu/23`, `velkoz/0`, `evelynn/24`, `fiddlesticks/0`, `ambessa/0`, `illaoiminion/1` e `illaoiminion/10`. Entre as posições 9 e 12 vêm `illaoiminion/18`, `/2`, `/27` e `/37`. Como o universo de slots e a cobertura de ações mudaram juntos, este ensaio não separa o efeito de cada um no 1/5. A mudança histórica de 3/5 para 2/5 é outro fato e continua sem reprodução.

### Retornos reais para o vocabulário

Consultas sobre o índice ampliado, a partir dos arquivos `ex-*.json`. A frase ao lado reproduz os mesmos filtros. São retornos da busca, sem inspeção visual.

| Frase equivalente | Estado | IDs | Primeiro retorno |
|---|---|---:|---|
| apêndices com movimento orgânico | ok | 1.002 | nautilus/36 `Recall_Chain_1` |
| caudas com ondulação | ok | 250 | aurelionsol/38 `Tail0` |
| asas no ataque | ok | 79 | seraphine/43 `L_winghair1` |
| tentáculos nos braços | ok | 9 | jade_tryndamere/4 `arm_tentacle_1` |
| rastro de fogo | ok | 2 | sejuani/15, VFX `FirecrackerTrail` |
| tentáculos nas costas durante a corrida | sem_correspondencia | 0 | — |
| capa nas costas durante a corrida | sem_correspondencia | 0 | — |

Nas duas consultas sem correspondência houve entradas examinadas. Parte foi descartada por falta de localização medida, o que não prova ausência da peça.

## Registro final sobre 0c65f55

Registro de 24/12/2026 com alterações locais sobre `0c65f55`, patch `16.24.8469498+branch.releases-16-24.content.release` e assinatura de medidas `0c50a9d82a830cd8`. O núcleo foi recompilado depois de passar a recusar bytes sobrando em SKN 0.1 e 1.1. `nomes.py` passou a fechar a conexão quando o preenchimento falha e a aceitar a pasta com barra final. Este registro não aprova a integração e nada foi testado no jogo.

### Repouso integral

| Medida | Resultado |
|---|---|
| Slots com malha lidos | 15.325 de 15.325, entre 15.329 slots |
| Geometrias | 3.597 |
| Falhas | 0 |
| Tempo da passagem | 85,969 s |
| Índice | 100.048.896 bytes, acréscimo de 40.960 bytes |
| Retomada integral | 14,502 s, 15.325 analisadas sem falhas |

A cobertura integral é **somente do repouso**. Ela não inclui todas as animações nem cor. O acréscimo é sobre um índice já existente. O tempo da retomada foi informado por quem executou, pois `retomada.json` não o guarda. Os relatórios são `repouso.json` e `retomada.json`. A passagem `874877d4a00ddd42` está em `primeira-passagem/`.

### Piloto com ações

O piloto usa 19 slots e não tem a cobertura do repouso. `indice.json` traz 93 linhas, sendo 19 de repouso e 74 de 76 pares de slot e ação, com 1.213 ocorrências de peças e 753 curvas. Faltou Spell1 exato em `masteryi/116` e `yasuo/45`. A passagem levou 10,126 s e acrescentou 2.203.648 bytes, com índice de 5.668.864 bytes. A retomada levou 0,131 s sem crescimento. Os hashes das 93 linhas são iguais aos do piloto anterior, guardado em `piloto-ccd4f551/`.

| Conjunto e modo | MRR@8 | Recall@8 | nDCG@8 | Precisão mínima@8 | Julgados/retornados | ms totais | bytes UTF-8 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Piloto por ID, base | 0,208 | 0,200 | 0,159 | 0,125 | 4/16 | 2.479 | 15.395 |
| Piloto por ID, enriquecido | 0,583 | 0,700 | 0,567 | 0,188 | 6/19 | 2.053 | 20.838 |
| Avaliação por peça, base | 0,249 | 0,196 | 0,194 | 0,107 | 12/64 | 2.835 | 57.352 |
| Avaliação por peça, enriquecida | 0,475 | 0,423 | 0,394 | 0,170 | 19/86 | 3.156 | 107.817 |

`avaliacao.json` difere do anterior apenas em tempo e tamanho. Os limites de julgamento descritos no [ensaio repetível](#ensaio-repetível) continuam valendo.

### Busca ampliada

`ampla-final.json` é idêntico a `ampla-repouso.json` salvo o campo `ms`. Seguem os 263 IDs, o 1/5 no top 8 e as posições da [tabela da ampliação](#o-que-a-ampliação-mudou-na-busca-por-tentáculos), com a mesma restrição sobre a causa.

### Limites que permanecem

- O fechamento automático do dicionário de nomes só foi testado na saída normal do interpretador. Um `os.fork` manual faz o processo filho herdar a conexão aberta. A separação por PID não a fecha no filho.
- `teste_instrucoes_portateis` exige os arquivos de `docs/pesquisa/`, que já existiam na máquina e não serão versionados. Numa cópia sem eles o teste falha e os links para o estudo ficam quebrados.
- A suíte completa terminou com saída 0, com 245 linhas `ok`, 1 teste pulado pela falta das páginas locais do guia VFX e nenhum `ResourceWarning`, conforme `regressao.log`. Antes dela, a integração `testes.referencias_jogo` terminou com saída 0, com registro em `referencias-final.log`. Os dois ficam em `.cache/referencias/revisao/`.
