# Perguntas do crítico

Este modelo é o da segunda passagem. A primeira é cega, não usa estas perguntas e tem [formato próprio](../../../../docs/VALIDACAO.md#revisão-cega-em-duas-passagens). As perguntas orientam o olhar e não são norma artística. Use as que cabem à ação e à direção pedida. Em `pior`, inclua também o defeito mais visível que já existia antes.

Para cada pedido, responda `defeito_do_pedido` e as perguntas aplicáveis. Copie a rodada recebida.
Toda resposta cita o caminho exato da imagem, quadros numerados e o que é visível. Se a comparação for insuficiente, diga qual vista ou sequência falta.

| Resposta | Quando |
|---|---|
| `sim` | dá para ver que sim |
| `nao` | há quadro em que o nosso difere do original **para pior**; diga qual e em quê |
| `igual_ao_original` | o que a pergunta procura está ausente ou ruim, e o original faz o mesmo. Registra a origem, sem aceitar o defeito: cite-o em `pior`. **Não vale** quando a queixa é justamente ser igual ("parece a skin original", "só pintou"): aí igual é `nao` |
| `nao_da_para_ver` | dúvida, ou a imagem não mostra; diga que imagem falta |

"Original" = a skin da Riot no mesmo clipe e no mesmo quadro.

| id | Pergunta |
|---|---|
| defeito_do_pedido | A queixa do dono, lida ao pé da letra, deixou de ser verdade na imagem? Queixa sem lugar nem gesto ("não gostei") é `nao_da_para_ver` |
| corpo_atua | Tapando tentáculos e efeitos, o corpo sozinho ainda conta a ação? |
| em_partes | Quadril, peito, ombro e mão chegam em quadros DIFERENTES? |
| pose_golpe | A pose do golpe fica o bastante para ser lida, e a garra ou arma aparece de cima? |
| desfaz | A pose se desfaz no mesmo ritmo do original, sem ficar presa? |
| costas | De lado, as costas curvam numa linha só, sem reverência por passo nem prancha? |
| bracos | Os braços balançam em arco, com cotovelo que dobra? |
| pes | O pé de apoio fica no lugar, e o do ar sobe e desce em arco? |
| variedade | Há pelo menos tantas silhuetas diferentes quanto no original? |
| solta_presa | A raiz do tentáculo ou da capa também se move, e a peça sai de pé do corpo? (veja por trás) |
| solta_papel | Cada tentáculo faz algo ligado ao gesto, sem tapar o corpo? |
| rosto | O rosto muda com a ação e antes do corpo? |
| tamanho | A cabeça fica na altura da do original? |
| efeito_proprio | Cobrindo o personagem, o efeito só poderia ser desta skin? (igual ao do original = `nao`) |
| pior_que_antes | Algum quadro está pior que na versão anterior? (`nao` = nada piorou) |

Responda cada rejeição em separado, com `"retorno": 1`, `2` e assim por diante em `defeito_do_pedido`. Dê uma leitura para cada item de `leituras_pedidas`. `achados` é o que viu agora, inclusive fora do pedido.

`pior_que_antes` é a única em que `sim` é ruim. Responda só às perguntas que cabem no clipe.

```json
{"skin": "NOME", "quem": "critico-de-skin", "rodada": "COPIE_DA_RODADA",
 "respostas": [{"item": "ID_DO_PEDIDO", "pergunta": "em_partes", "resposta": "nao", "quadros": "5 a 8", "onde": "quadril e peito viram no mesmo quadro; no original o peito chega 2 depois", "imagem": "trabalho/x.png"}],
 "achados": [{"regiao": "quadril", "quadros": "5 a 8", "onde": "quadril e peito viram no mesmo quadro", "gravidade": "bloqueante", "imagem": "trabalho/x.png"}],
 "leituras": [{"verificacao": "movimento", "clipes": ["run"], "resposta": "defeito", "quadros": "5 a 8", "onde": "o quadril e o peito chegam juntos e a passada perde o peso", "imagem": "trabalho/x.png"}],
 "pior": "o defeito que o dono veria primeiro, em uma frase"}
```
