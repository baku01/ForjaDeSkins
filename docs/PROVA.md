# Quanto ajuda consultar os vizinhos do braço?

A vizinhança contextual não demonstrou ganho sobre a mediana geral neste recorte. Na prova com skin inédita, outra skin do mesmo campeão teve erro médio menor do que a vizinhança. Uma diferença observada pode ser intencional. A previsão de amplitude não avalia a beleza da animação nem autoriza editar.

## Reprodução

```sh
FORJA_SEM_REDE=1 .venv/bin/python -m testes.teste_prova_local
FORJA_SEM_REDE=1 .venv/bin/python -m forja.decisao.prova_local
```

O primeiro comando inclui uma base mínima descartável. Com um clipe medido e nenhum par, não há erro estimável. O segundo exige os recursos de `./f base recursos`. Ele imprime JSON com cobertura por estratégia, intervalos, custos e os dois maiores aumentos de erro por comparação, com IDs.

## Protocolo

- Alvo de `local.medir` em Run e Run_Base cíclicos de corpo inteiro, sem aditivos. A janela explícita abrange 35% a 65% de cada apoio direito estimado pela altura relativa do tornozelo. A amplitude é a norma das excursões da mão esquerda nos três eixos em relação ao ombro, em comprimentos do braço. Usa-se a mediana entre ocorrências. O contato é uma aproximação e pode falhar em locomoções atípicas.
- Após ordenar por campeão, skin e conteúdo, elimina-se conteúdo repetido ou sinal idêntico nos 28 canais em float32 e mesmo FPS. Movimentos quase iguais ou reamostrados ainda podem contar separadamente.
- Para campeão inédito, avalia-se o primeiro clipe elegível e exclui-se o campeão inteiro do treino. Para skin inédita, avalia-se o último clipe da última skin elegível por ID quando há outra skin. Só a estratégia do próprio campeão acessa a primeira skin distinta. Nenhum método vê o alvo no treino. A ordem por ID não implica cronologia.
- Cada campeão externo fornece no máximo um exemplo. As medianas geral e de mesma locomoção usam o primeiro elegível por campeão. A vizinhança exige a mesma locomoção quando conhecida, seleciona o mais próximo de cada campeão e retém até 24. Exigem-se cinco campeões para as faixas externas. A comparação individual com outra skin é descritiva.
- A cada exclusão, reestima-se a escala P16–P84 em um representante por campeão externo de treino. A distância usa os eixos de corpo e contexto de `referencias.eixos('bracos')`, incluindo duração e movimento das pernas. Exclui-se a amplitude investigada. Os parâmetros do método robusto existente foram fixados antes da prova, sem busca no teste. A largura do peso gaussiano é a mediana das distâncias aos vizinhos de treino. A mediana ponderada vem de `referencias.faixa`.
- Comparam-se erros absolutos médios apenas na interseção com todas as previsões. O ganho é o erro da alternativa menos o contextual. O intervalo percentil de 95% reamostra 2.000 vezes os pares de campeões, um alvo por campeão, semente 1379. É uma estimativa descritiva condicional às previsões, com treinos sobrepostos.

## Execução local

Catálogo 16.24.8469498+branch.releases-16-24.content.release, canais v3. A base de curvas local não registrava o patch. Os IDs, rigs, FPS, categorias, ciclos e versões passaram pelas verificações de leitura. A origem exata das curvas permanece incerta.

Dos 427 candidatos, 11 não eram cíclicos, 48 ficaram sem contato confiável, 5 sem amostras suficientes e 16 sem osso correspondente. Restaram 343 após 4 duplicatas. Uma execução levou 0,541 s para consultar e medir e 0,123 s para a prova.

| Reserva | Pares / elegíveis | Geral | Locomoção | Próprio campeão | Contextual |
|---|---:|---:|---:|---:|---:|
| Campeão inédito | 105/111 | 0,060125 | 0,060191 | inaplicável | 0,059263 |
| Skin inédita | 76/79 | 0,071763 | 0,071478 | 0,057467 | 0,072287 |

A mediana por locomoção e o contexto ficaram sem cobertura nos mesmos casos. Todos os intervalos de ganho incluem zero.

| Reserva | Alternativa | Ganho contextual | IC 95% | Piorou |
|---|---|---:|---|---:|
| Campeão | Geral | 0,000861 | −0,002568 a 0,004359 | 51/105 |
| Campeão | Locomoção | 0,000927 | −0,001740 a 0,003538 | 49/105 |
| Skin | Geral | −0,000524 | −0,004352 a 0,003477 | 41/76 |
| Skin | Locomoção | −0,000809 | −0,004052 a 0,002442 | 39/76 |
| Skin | Próprio campeão | −0,014820 | −0,030261 a 0,000328 | 48/76 |

Em janna/0 (`b5ba03051eb5ad9b`), o erro aumentou de 0,0264 na geral para 0,0801 na contextual. Em kennen/25 (`ad28f49902fb9f89`), outra skin errou por 0,0012 e o contexto por 0,2535.

## Mesmo modelo com e sem consulta

**Pendente** a execução com modelo e avaliação humana. A prova de amplitude acima mede previsões numéricas. O teste automatizado de apuração usa apenas registros sintéticos e votos simulados.

Por tarefa, congele versão inicial, instruções, modelo e orçamento. Execute duas vezes em contextos independentes, habilitando a consulta em apenas uma condição. Conte também os tokens e o tempo da consulta. Registre tentativas até a primeira aceitação ou esgotamento, regressões e aceitação. Sorteie a ordem das saídas e mostre apenas A e B nas mesmas condições visuais. Feche os votos antes de revelar qual condição corresponde a cada letra.

`python -m forja.decisao.prova_local pares.json` apura uma lista de objetos com `tarefa` única, objetos `A` e `B` e lista `votos`. Em cada condição informe `modelo`, `versao_inicial` (hash), `instrucoes` (hash), `orcamento`, `consulta` (com ou sem), `tokens`, `segundos`, `regressoes`, `tentativas` e `aceita` (booleano). Em cada voto informe `origem` (humano ou simulado), `cego` (verdadeiro) e `escolha` (A, B, empate ou rejeicao). Os custos são totais por condição. Tentativas até aceitação contam só as tarefas aceitas. A apuração valida a declaração de cegamento, que depende de quem conduziu a sessão.
