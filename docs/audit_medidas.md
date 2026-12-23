# Medidas e sequências

Execução local de 23/12/2026 no patch 16.24.8469498. Regressões em `testes/teste_audit_medidas.py`, executadas antes e depois com o Python da Forja. Para repetir, use `./f testar`. Nenhuma destas provas mede aprovação humana.

## F04 — validação por campeão

Em `forja/base/percepcao.py`, cada uma das cinco dobras mantém o campeão inteiro fora, com seus originais e todas as degradações. Disponibilidade mínima de dez originais, mediana e intervalo interquartil por categoria vêm do treino. A permutação usa os pesos do treino da própria dobra e só permuta a parte reservada. O ranking individual em `por_defeito` é exploratório, pois destaca as melhores direções observadas. Não entra no ajuste conjunto.

Reprodução com banco, cliente instalado e extensão, sem substituir os resumos versionados:

```sh
FORJA_SEM_REDE=1 .venv/bin/python -c 'from forja.base.percepcao import estrago; import json; r,_=estrago(processos=2); del r["por_defeito"]; print(json.dumps(r,indent=2))'
```

Rodada local em 70 campeões, 247 originais, 2.649 casos incluindo originais. A versão global foi recalculada nas mesmas medidas só para comparação. A média das AUC passou de 0,790 para 0,784. Os intervalos percentis reamostram campeões 500 vezes, mantendo as previsões reservadas fixas. Não estimam a variação de refazer o treino. Os resumos legados sem `metodo=treino_por_campeao_v2` não atestam isolamento. A versão anterior da documentação arredondava os valores e usava outra revisão da defasagem.

|Defeito|Global|Treino|IC 95%|
|---|---:|---:|---:|
|tremido|0,872|0,870|0,845–0,898|
|pouco|0,774|0,772|0,744–0,805|
|demais|0,637|0,619|0,594–0,651|
|mole|0,793|0,797|0,765–0,830|
|aos_degraus|0,799|0,796|0,764–0,828|
|tronco_preso|0,793|0,791|0,758–0,826|
|solta_presa|0,694|0,683|0,655–0,714|
|pose_segurada|0,898|0,894|0,870–0,916|
|emenda_ruim|0,777|0,763|0,724–0,802|
|salto|0,750|0,741|0,710–0,771|
|sem_atraso|0,898|0,895|0,863–0,929|

## F06 — atraso

`estudo._defasa` devolvia −200 ms para duas constantes a 30 Hz. Agora o primeiro item é `None` sem variação, com menos de seis amostras úteis, correlação até 0,3 ou picos empatados na precisão publicada. O segundo preserva a correlação de pico, ou zero sem sinal. Os consumidores em `estudo.tracos`, `base.medir._coordena` e `decisao.sinais` preservam a ausência. Os testes incluem 100 ms a 30 e 60 Hz, ruído independente e ciclo com vários máximos. A relação cabeça–peito não fornece latência de clique.

## F07 — viradas

`virada.PROVENIENCIA` identifica o recorte histórico de 104 clipes e 33 campeões, com amplitudes em graus para 90° e curvas a 30 Hz. A comparação histórica de `estudo` aceita 60° a 120° em módulo. Os 65 de `base/VIRADAS.md` vieram de outro recorte por motor do grafo. No banco local, TurnAngle e TotalTurnAngle somam 77 campeões distintos, 64 com aditivo e 20 com não aditivo, com interseção. Não há manifesto dos dois levantamentos antigos para atribuir toda a diferença a um patch.

```sh
.venv/bin/python -c 'from forja.virada import referencia; print([referencia(p,l) for p in ("peito","raiz","ponta") for l in (-90,90)])'
```

O teste compara apenas forma, sem inferir duração, amplitude ou direção artística. Usa aditivos de ±90° separados por lado, pico absoluto acima de 3°, 16 pontos por fase, sinal ajustado pelo pico e uma mediana de curvas distintas por campeão. Em cada rodada o campeão avaliado fica fora da mediana contextual. As constantes históricas podem ter incluído alguns desses campeões. O erro absoluto médio em fração de pico orienta a escolha exploratória. A constante continua disponível e vence empates ou menos de cinco campeões.

|Parte|Ângulo|Campeões|Constante|Contexto|Escolha|
|---|---:|---:|---:|---:|---|
|Peito|−90|9|0,228|0,246|constante|
|Peito|90|9|0,200|0,211|constante|
|Raiz da cadeia|−90|43|0,246|0,252|constante|
|Raiz da cadeia|90|44|0,260|0,271|constante|
|Ponta|−90|46|0,265|0,234|contexto|
|Ponta|90|46|0,252|0,219|contexto|

## F08 — buscas limitadas

Passe `diagnostico={}` a `animacao.fluir` para registrar meta, medida e excesso do p95 de passo e segunda diferença em cm/quadro e cm/quadro². A rampa de 1 m por quadro esgota os filtros com excesso de 98 cm/quadro. A segunda diferença não é jerk. Passe `diagnostico=[]` a `tecido.serpentear` para registrar por cadeia a ponta final depois dos limites, alvo, peso, alcance, erro em metros e parada. O contato só é exigido em peso 1. Na prova de 3 m com alvo a 4 m, o erro nunca fica abaixo de 1 m. Os retornos anteriores continuam válidos.

## Transições e comandos consecutivos

```sh
.venv/bin/python -c 'import json; from forja.decisao.sequencias import demonstrar; print(json.dumps(demonstrar(),indent=2))'
```

A simulação em `decisao.sequencias` usa `trocas.simular` e `escorrega` para dois tornozelos independentes. Corrigimos a inversão dos eixos tempo/pé em `pontos_do_pe` sem malha. Das 12 combinações em quatro fases, o corte seco na fase 0 dá degrau de 431 % da altura/s. O limite experimental de 100 elimina esse corte. A mistura de 100 ms na fase 0 empata com a fase 0,5, com degrau de 99,13 e deslizamento adicional de 3,57 % da altura. Não se inferiu tempo de grafo. A API aceita a duração explícita de `Graf.tempo` para pares diretos.

As quatro ordens usam `virada.diferenca` para os dois lados. Com giro exponencial estimado de 43 ms, ao inverter depois de 100 ms a raiz já chegou a −81,2° e a ponta ainda tem 52° de resposta relativa. Reiniciar o gesto causaria salto de −98,7° na ponta. A estratégia de interrupção do cliente continua desconhecida. Nenhuma dessas simulações altera um projeto ou comprova o efeito no jogo.
