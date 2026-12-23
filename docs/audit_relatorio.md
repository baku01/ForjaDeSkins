# Relatório de animação e corrida

Partida em `c62c81ad006c0a7f5278819b0cec814bf6ba17dc` com alterações locais. Regressões em `testes/teste_audit_relatorio.py`. Antes de editar, as três provas iniciais falharam. Depois, as sete provas passaram. Registros locais em `.cache/auditoria/relatorio_{antes,depois}.log`. Execute pelo conjunto `./f testar`.

## F01 — empates

Nos 2.148 pares categoria e medida de `estatistica.json`, 67 medianas recebiam um posto diferente de 50. Em 21 pares a faixa inteira era constante. Agora 2.148 intervalos contêm 50 quando se reaplica a mediana, sem alerta de extremo. Em 55 empates assimétricos o centro aproximado difere de 50, pois o intervalo considera os percentis reais 5, 10, 25, 50, 75, 90 e 95. Por exemplo, três cortes iniciais iguais dão [5,25] e centro 15. A CLI só destaca quando todo o intervalo está fora de P10–P90. Faixas constantes ficam identificadas na tabela HTML e fora dos destaques. No JSON, consulte `posicao.intervalo`, `posicao.centro` e `posicao.discrimina` em cada medida.

## F02 — pacotes

O leitor verifica todos os WADs e os hashes dos BINs de skin e animação, usando o catálogo SQLite local e `skins_foco.json`. Sem correspondência ou com ambiguidade ele pede seleção explícita. Por exemplo, `./f base relatorio exemplo.fantome Run --slot akali/105`. Em um pacote de comparação use `--slot-contra`. O slot explícito pode identificar um pacote só de textura. Ainda é preciso o WAD original instalado, e grafos herdados de outras skins podem exigir o catálogo local.

Testes com WADs sintéticos montados pelo núcleo real cobrem 0, 99, 102, 103, 116, múltiplos WADs, ausência de BIN e dois candidatos. Uma leitura adicional de pacote sintético sem grafo, com slot explícito Akali 105, encontrou 153 entradas com o grafo compartilhado 103 do jogo instalado. Nenhum pacote do usuário foi editado.

## F05 — cobertura e procedência

```sh
./f base relatorio annie Run Idle1 NaoExiste --contra annie --saida .cache/auditoria/relatorio.html
```

No jogo instalado, a execução mediu dois dos três clipes, duas comparações e dois pares de transição. O relatório e o JSON registram a ausência de NaoExiste. A chave `cobertura` separa solicitados, processados e ignorados com motivo. A chave `conjuntos` indica patch do catálogo na geração, SHA-256 do resumo, versão dos módulos de cálculo por hash, data UTC e compatibilidade. Resumos legados sem ficha recebem aviso e patch desconhecido. As fichas ficam em `.cache/base/procedencia`. Compatibilidade indica que a ficha coincide com o arquivo, os módulos e o catálogo local. Não certifica atualização do jogo ou de cada linha reaproveitada de extrações anteriores.

`./f base tudo` mantém o ciclo anterior. `./f base tudo --completa` acrescenta `cor` e `vfx`, também disponíveis separadamente. Requer o jogo, dicionários locais, núcleo, ambiente preparado e espaço para banco e caches. Pode levar horas. A extração é incremental segundo as versões de cada extrator. A rodada completa não foi executada nesta auditoria para preservar a base de partida. O teste de procedência usa uma pasta temporária e verifica inclusive mudança de patch e substituição do arquivo.

## Nível 3 — “a corrida está rígida”

```sh
.venv/bin/python -c 'import json; from forja.decisao.corrida import diagnosticar; print(json.dumps(diagnosticar("annie"), ensure_ascii=False, allow_nan=False))'
```

Em projeto, substitua `annie` pelo nome do projeto. A função aceita o segundo argumento `clipe`. Com projeto construído, compara também com o original por nome de clipe. Sem as tabelas de morfologia e sinais, recorre às faixas agregadas disponíveis. Abrir um campeão pelo nome requer o catálogo. Uma métrica sem faixa ou com faixa constante fica indeterminada.

A execução local está em `.cache/auditoria/corrida.json`. Cada hipótese usou até 24 clipes de campeões distintos, excluindo a própria campeã. A distância usa proporções corporais, locomoção e contexto da ação. A função estima apoio com a esteira de `medir.marcha` e conserva os quadros e milissegundos de cada pé com giros globais Z de pelve, peito e ombros. No primeiro apoio esquerdo, quadros 7–10 a 30 fps, o peito passou de −21,636° a −8,920° e a pelve de −0,660° a 3,246°.

A amplitude dos braços foi 90,052 graus equivalentes, acima de P10 de 27,116. A correlação das velocidades das pontas foi 0,511 contra P90 de 0,554. A correlação peito–pelve foi 0,502 contra P90 de 0,825. Nenhuma dessas três observações justificou intensificar o movimento automaticamente. O diagnóstico orienta inspeção por fase. Não houve aprovação artística, teste no cliente ou projeto de corrida disponível para medir uma intervenção real.
