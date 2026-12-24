# Descoberta de componentes

O catálogo consulta arquivos locais sem criar projeto, tocar no estado ou editar o cliente. Uma descoberta aponta onde investigar. A presença de uma palavra no arquivo não confirma a aparência em cena.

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
- `persiste_ms` subtrai o último intervalo ativo da base do último da ponta e converte a diferença em ms. Cada sinal deve passar de 25% do próprio pico. `ultimos_blocos` mostra início e fim inclusivos, contando de zero (intervalo i liga os quadros i e i+1). Um intervalo sozinho recebe `isolado`. Em `zed_simbiose`, falta Spell4 e Spell4_Dash tem 28 quadros a 15 fps (1.800 ms). Na Tent_AE_1 a base termina em 16 e a ponta volta só em 25. Em `zed/31`, R_BotTentacle1 tem 28 quadros a cerca de 31 fps (871 ms), com fins em 2 e 3. Os 600 e 32 ms descrevem os últimos cruzamentos de limiar. Não há confirmação de resposta ao mesmo impulso.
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
