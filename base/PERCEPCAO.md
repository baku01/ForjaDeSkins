# As medidas enxergam qualidade?

Resposta curta: **enxergam defeito, não enxergam gosto.** Quem usar esta base como nota de qualidade vai errar.
Refaz com `./f base percepcao`; dados em `dados/percepcao.json` e `dados/pesos.json`.

## Teste 1: estragar de propósito

**Revisão de 23/12/2026.** A tabela abaixo preserva o levantamento histórico, cuja normalização usava também os originais dos campeões reservados. A [nova avaliação por campeão](../docs/audit_medidas.md) separa a normalização por dobra e obteve AUC média de 0,784 em 2.649 casos, incluindo os 247 originais. Use os intervalos por defeito dessa avaliação.

Pegamos 247 clipes de 70 campeões e estragamos cada um de onze jeitos, quando o defeito cabia: emenda ruim só em clipe que repete (109), "uma reta" só onde havia atraso para tirar (103), parte solta só em quem tem (214). São 2.649 clipes estragados. Uma régua simples (regressão logística) tentou separar o clipe da Riot do estragado, sempre em **campeões que ela não viu**. O número é a área sob a curva (AUC): sorteados um clipe da Riot e um estragado, em quantos % das vezes a régua põe o estragado do lado certo. 50 % é chute; 100 % é perfeito. **Não é taxa de acerto.**

| Defeito | AUC | Medida que mais denuncia sozinha |
|---|---|---|
| clipe trocado por uma reta entre a primeira e a última pose | 90 % | giro, sobreposição |
| pose congelada | 90 % | `congela` |
| tremido | 87 % | `liso` |
| tronco preso | 79 % | `olhar_alto`, `peito_balanca` |
| aos degraus (poucos quadros) | 80 % | `giro_acel_p95` |
| mole (alisado demais) | 79 % | `giro_acel_p95` |
| emenda ruim | 78 % | `emenda_c0` |
| movimento reduzido | 77 % | `rom_medio` |
| salto num quadro | 75 % | `liso` |
| parte solta presa | 69 % | `cadeia_giro_ponta` |
| movimento exagerado | 64 % | nenhuma boa |

Média: 79 %. O primeiro defeito destrói o clipe inteiro, não só o atraso entre as partes: ele **não** serve para dizer que a sobreposição, sozinha, denuncia. Duas lições:

- **Exagero não se distingue da Riot.** Um clipe 1,5 vez mais aberto ainda parece um clipe de outro campeão.
- **Com o original ao lado, quase tudo aparece** (a melhor medida acerta de 96 a 100 % dos pares; na emenda ruim, 84 %). A comparação certa é contra o original da mesma skin. Por isso o relatório pede `--contra`.

São defeitos sintéticos. Acertar neles não prova acertar em defeito de animador.

## Teste 2: o que uma pessoa rejeitou

Numa skin de teste, com sete versões guardadas, 15 comentários de quem a pediu foram ligados, **antes de medir**, às medidas que os traduziriam ("travada" → sobreposição, contraste, lisura…). Pergunta: as medidas da queixa estavam mais fora da faixa da Riot do que as outras?

| | |
|---|---|
| Pares comentário × categoria × medida | 89 |
| Queixa mais fora da faixa que o resto | 15 % dos casos (por acaso seriam 20 %) |
| Diferença média | −11 pontos (intervalo de −16 a −7) |

**É o contrário do esperado.** O que incomodou estava *mais* dentro da faixa que o resto. Uma corrida "dura" tinha torção de 37° (Riot: 17 – 47 – 96) e peito que balança 12,3° (4,0 – 12,1 – 39): no meio da Riot, e mesmo assim ruim.

### Por que isso acontece

1. **A faixa de 173 campeões é larga demais.** Um campeão ágil que ficou duro ainda é mais solto que um pesado. Quem joga compara com o campeão que conhece.
2. **A qualidade está na combinação e na hora.** Quarenta graus de torção no quadro errado contam igual a quarenta no certo.
3. **A câmera decide.** Quem joga vê de cima, com roupa e textura; a medida vê ossos.

### Quanto confiar neste teste

É uma pessoa e uma skin; os 89 pares não são independentes. O intervalo dá uma ideia, não uma prova. Mas o sentido é claro o bastante para uma decisão: **estar na faixa não serve de aprovação.** Os comentários e as versões não estão no repositório: este teste não se refaz daqui.

## Três pesos que não se somam

| Peso | O que é | De onde vem | Os maiores |
|---|---|---|---|
| Estatístico | quanto a régua do teste 1 perde sem a medida | nossos dados | lisura 0,19; pose congelada 0,10; aceleração do giro 0,09; salto de velocidade 0,06; fração no ar 0,05; emenda 0,04 |
| Perceptual | acordo com julgamento de gente | estudos publicados | contato com o chão 72 %, tranco 65 %, aceleração 64 %; uma rede treinada em 52 mil votos chega a 85 % |
| Artístico | o que o dono da skin pediu | falas dele | não é número |

Os estudos dizem o mesmo que nós por outro caminho: a melhor medida isolada acerta dois terços dos pares de vídeos, e lisura tem correlação de só 0,27 com a nota das pessoas. Eles usaram captura de pessoas, não personagem estilizado visto de cima.

## Regras que saem daqui

1. Medida fora da faixa é **pista** de defeito. Medida dentro da faixa não absolve.
2. Compare com o original da mesma skin antes de comparar com a Riot inteira.
3. Nenhuma versão está pronta sem a folha de quadros e o vídeo na câmera do jogo.
4. Não existe nota final. Quem somar estes números numa só está inventando.
