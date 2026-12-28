# Deformação da pele

Onde e quando a pele estica, comprime e torce, clipe a clipe, em qualquer slot do jogo ou num projeto. É medida. Não diz se a deformação é boa, não diz a causa e não aprova.

Guia de 25/12/2026, 17h40, com provas acrescentadas até 18h35. **Nenhum lote de superfície está completo.** O [relatório final de cobertura](#cobertura-final) tem 4 slots indexados de 15.329, 3 completos e 1 sem malha, e 15.325 por medir. O lote completo está parado por disco.

## Começo rápido

| Quero | Rode |
|---|---|
| ver o que dá para pedir | `./f acervo deformacao --parametro lista --json` |
| saber o que já foi medido | `./f acervo deformacao --mapa --parametro superficie --limite 5 --json` |
| olhar um slot numa ação | `./f acervo deformacao ahri/0 --acao Q --json` |
| um número num slot | `./f acervo deformacao xerath/27 --clipe Run --parametro braco.fracao_ativa --json` |
| a distribuição de um número | `./f acervo deformacao --parametro s1 --json` |
| abrir uma ocorrência | `./f acervo deformacao evento:ID --detalhe --json` |
| ver no slot | `./f acervo deformacao zac/0 --clipe Spell1_Slam --prancha .cache/referencias/zac.png --json` |
| diagnosticar um projeto | `./f acervo deformacao NOME --acao E --prancha .cache/referencias/NOME-E.png --json` |

`ID` vem da resposta de uma consulta. Abra todo PNG com o visualizador antes de concluir. Não rode indexação nem consulta pesada durante uma sessão de jogo.

## Alvos e opções

| Alvo | Opções aceitas |
|---|---|
| nenhum (biblioteca) | `--acao --regiao --lado --osso --inicio --fim --morfologia --funcao --parametro --limite` |
| `personagem/skin` | `--acao --clipe --regiao --lado --osso --fase --inicio --fim --parametro --detalhe --limite --pular` |
| `personagem/skin` com `--prancha` | `--acao --clipe --regiao --lado --osso --inicio --fim` |
| `evento:ID` | `--detalhe --limite --pular` |
| nome de projeto | `--acao` ou `--clipe`, mais `--regiao --detalhe --prancha --comparar --pacote --limite` |
| `--mapa`, sem alvo, personagem ou skin | `--parametro --limite --pular` |

Opção que o alvo não usa é recusada. `--acao` não combina com `--clipe` nem com `--fase` num slot. `--inicio` e `--fim` vão de 0 a 1. `--regiao` aceita sinônimos como `peito` (lido como `tronco`), e a resposta diz como leu. `Q`, `W`, `E` e `R` são `Spell1` a `Spell4` pelo nome. Magia de nome próprio não é achada por essa letra.

```python
from forja.catalogo_integral import deformacao          # mesmas regras da CLI
deformacao('xerath/27', clipe='Run', parametro='s1')

from forja.deformacoes.projeto import diagnosticar
diagnosticar('NOME', 'E', regiao=None, detalhe=False, prancha=None, limite=5, comparar=None, pacote=None)

from forja.deformacoes.medir import medir               # domínio puro, sem ler nem gravar
medir(E, m, W, fps, materiais, vis, ciclo=False, ancora=None, detalhe=False)
```

## Parâmetros

`--parametro lista` traz nome, escopo, unidade, referência e tolerância de cada um. Há os de ocorrência (`intensidade`, `inicio_ms`, `duracao_ms`, `s1`, `area_m2`, `atraso_ms` e outros), os de sinal (`sinal.TIPO.amplitude`, `minimo`, `maximo`) e os de braço (`braco.fracao_ativa`, `braco.punho_fixo`, `braco.arco_mao`, `braco.hipotese`). Um tipo na frente limita o pedido, como em `rotacao.duracao_ms`, e só o tipo é a intensidade dele. `braco.` aceita qualquer caminho da ficha.

Os tipos são `extensao`, `compressao`, `rotacao`, `torcao`, `alongamento`, `escala`, `comprimento`, `soma`, `corda`, `curvatura`, `escala_local`, `espessura`, `residual` e `visibilidade`.

A biblioteca só conhece o que está indexado. Em `padroes.json` eram 2 slots indexados, 1 obsoleto e 15.287 faltando, com 34 usos, 29 análises e 2 famílias. Distribuição tirada disso não representa o jogo. Os números do índice têm 1% de resolução e `--detalhe` traz os cheios.

## Alcance

O domínio vale para **todos os slots**, sem lista de campeões. Um slot sai com estado `sem_malha`, `sem_grafo`, `sem_rig`, `sem_animacao`, `completo`, `parcial`, `falha` ou `indisponivel`. Clipe que não deu para medir fica com o motivo e fora do denominador. Clipe medido sem ocorrência entra nele. Ausência de número não é zero. Alcançar todos os slots é diferente de ter todos medidos.

## Panorama

`--mapa` só lê o acervo. Traz denominadores, cobertura por família e uma página com uma linha por clipe de cada slot, ou uma linha sem clipe, para nenhum sair da conta. `--parametro` escolhe `familia.coluna`, coluna, família ou tema. Valor medido em outro esqueleto ou ritmo vem em `referencia` e não é o número do slot.

Retrato de 25/12/2026, 17h38.

| Família | Verbetes | O que mede |
|---|---|---|
| `deformacao` | 107 | análise nova |
| `superficie` | 4 | pele, por região |
| `medidas` | 155 | ossos do corpo |
| `tempos` | 43 | ossos do corpo |
| `cadeias` | 37 | partes soltas |
| `pecas` | 11 | ossos de cada peça |

**Valor de osso não diz quanto a pele deforma.**

| Cobertura da pele | Linhas | Slots |
|---|---|---|
| analisado | 34 | 2 |
| desatualizado | 92 | 1 |
| pendente | 583.146 | 15.256 |
| sem fonte | 236 | 70 |
| não se aplica | 121.456 | |
| total | 704.964 | 15.329 |

## Forma de uma ocorrência

Uma ocorrência é um trecho em que o desvio passa da entrada e só termina ao voltar à saída. Quadros começam em 0 e o fim entra no trecho. Uma amostra a 30 por segundo cobre 33,3 ms.

| Campo | Unidade e leitura |
|---|---|
| `regiao`, `lado`, `submalha`, `ilha`, `material`, `osso`, `face`, `pesos` | onde. Região vem do nome do osso e dos pesos. Osso dominante não prova causa |
| `tipo` | `extensao`, `compressao`, `alongamento` de cadeia, `escala`, `rotacao`, `torcao` |
| `inicio`, `pico`, `fim`, `recuperacao`, `picos` | quadros. `recuperacao` nula quando o clipe acaba antes ou não se sabe |
| `inicio_ms`, `pico_ms`, `duracao_ms` | ms |
| `fase`, `fase_do_clipe` | 0 a 1, onde o pico cai no trecho e no clipe |
| `intensidade` | desvio com sinal no pico. Razão menos 1 na pele e nas cadeias. Graus em rotação e torção |
| `s1`, `s2` | maior e menor esticamento contra o repouso, razão. 1 é igual ao repouso |
| `area`, `area_m2`, `faces`, `p95` | razão de área do triângulo crítico, m² no repouso do foco ligado, número de faces e percentil 95 pesado por área |
| `anisotropia` | `s1/s2`, razão. Fica vazia em triângulo colapsado |
| `angulo`, `direcao1`, `direcao2`, `u`, `v` | mudança do ângulo entre U e V em graus, eixos em graus de 0 a 180 e razão de comprimento em U e V. Vazios sem área de UV |
| `atraso_ms`, `atraso_osso` | distância ao pico de rotação mais próximo. Coincidência no tempo |
| `candidato`, `motivos` | um quadro só ou pico no nível do ruído. Olhar antes de concluir |

Extensão de 20 quer dizer triângulo 21 vezes maior numa direção. Um foco é um morro do mapa de pior desvio, então um triângulo sozinho basta.

No projeto, a resposta traz também `piores`, `mais_extensas`, `ossos_e_cadeias`, `legibilidade` em pixels na câmera do jogo, `comparacoes`, `materiais`, `catalogo` e `procedencia` com hash de cada arquivo aberto. A biblioteca traz frequência por família de animação, histogramas com modas, exemplos e `pouca_distorcao_com_giro`. Braços saem em `bracos`, com amplitude por junta, `punho_fixo`, `fracao_ativa` e hipótese de movimento observável. Função da mão exige contexto de fora.

Corte guardado no índice, as 8 ocorrências mais fortes por região, lado e tipo de cada análise. O restante entra só nas contagens (`nao_guardadas`).

## Hipóteses e limites

Os cortes separam sinal de ruído e não são padrão da Riot.

| Série | Entrada | Saída |
|---|---|---|
| pele e cadeia | 5% contra o repouso | 2,5% |
| rotação e torção | 8 graus | 4 graus |

- O repouso é a referência. Escala proposital de osso aparece como compressão, e junta que dobra estica pele também no original.
- Peça com osso de escala até 0,3 conta como escondida. Desvanecer por shader não é visto.
- Rotação é o afastamento da mediana do próprio clipe. Pose torta parada não gera rotação. A torção gera.
- Um foco não cruza costura de UV nem região. Dois focos próximos podem sair como um.
- Clipe aditivo ou mascarado é medido sozinho e fica fora da biblioteca.
- Mistura entre clipes, forma por nível, física, material, velocidade do lance e efeito solto por código são do cliente.
- Graus perto de 360 descrevem a mesma orientação do ponto de partida. Confira o sinal do quatérnio e a sequência antes de chamar de volta completa.

Toda comparação consulta o [catálogo](VALIDACAO.md#catálogo-em-toda-comparação) antes. Sem registro provado, o projeto entrega só as próprias medidas e as comparações ficam inconclusivas. Diferença não é defeito, e existir no original não é aceite.

## Uso nas três provas

A medida aponta onde olhar. Ela não fecha nenhuma das [três provas](VALIDACAO.md#três-provas-independentes).

| Prova | O diagnóstico ajuda a | Continua faltando |
|---|---|---|
| pedido e rejeições | localizar quadro, face e região da queixa | ligar à fala literal e mostrar a imagem |
| qualidade do todo | comparar original, última aprovada e outro projeto na ação inteira, com entradas e saídas | julgar o que já existia e o que não tem número |
| regressões e protegidas | listar regiões que aumentaram ou diminuíram | medida própria das regiões que o dono aprovou |

## Lote, retomada e custo

Um recorte é o caminho normal.

```sh
./f acervo indexar PERSONAGEM --dominios deformacao
./f acervo cobertura PERSONAGEM --dominios deformacao --json
```

O lote completo usa piso de 3 GiB livres e teto de 1 GiB por rodada.

```sh
./f acervo indexar --todos --dominios deformacao --piso-gb 3 --teto-gb 1 --json
```

Sem essas opções o piso é 5 GiB e o teto 2 GiB. O domínio só entra quando `--dominios` o cita. O lote grava por bloco (`--bloco`, 25 slots ou 2 s) e para no piso ou no teto. Para retomar, repita o mesmo comando. `--repetir-falhas` tenta as falhas de novo. A saída 1 indica falha, parada ou pendência. Espere várias rodadas e confira o espaço antes de cada uma.

A assinatura inclui o código que mede. Mudar o código deixa o índice desatualizado e obriga a medir de novo.

### Parada atual por disco

`lote-pele.json`, versão `deformacao-1.64cb87873a`, jogo fechado.

| Item | Valor |
|---|---|
| selecionados e pendentes | 15.329 selecionados, 15.325 pendentes, 4 já prontos |
| processados nesta rodada | 0 |
| parada | `disco com 2.2 GiB livres, piso de 3` |
| índice | 905.543.680 bytes, sem acréscimo |

Para retomar, libere espaço acima do piso e repita o comando do lote.

### Amostra atual

`amostra-atual.json`, mesma versão. Dos 4 slots selecionados, 3 já estavam prontos e **1** foi medido. Essa retomada custou 919,7 s e 4.685.824 bytes, com 2,27 GiB livres. A amostra cobre 19 de 19 traços e só 4 de 70 estratos.

**Não multiplique esse slot pelo acervo.** É um caso só, o custo varia com clipes, malha e reúso, e não há estimativa válida para o total.

### Cobertura final

Cobertura registrada no fim das rodadas de 25/12/2026. Os relatórios não acompanham o repositório.

| Completos | Sem malha | Desatualizados | Faltam |
|---|---|---|---|
| 3 | 1 | 0 | 15.325 |

A matriz e o `sob_pedido` concordam. São 126 usos de clipe, todos medidos, e 116 análises únicas. Isto **não** é lote completo e não libera lote nem edição.

### Retomada observada

| Arquivo | O que mostra |
|---|---|
| `retomada.json` | 2 slots medidos, 4,24 s, 8.192 bytes a mais |
| `reuso.json` | 3 selecionados, 2 prontos pulados, 1 medido (`xerath/27`), 71,58 s, 466.944 bytes a mais, 4,16 GiB livres |

Os dois com a versão `deformacao-1.64cb87873a`, sem falha e com o jogo fechado.

### Amostra para custo

`amostra.json`, versão antiga `deformacao-1.8e29760026`. Foram 4 de 4 slots, 19 de 19 traços e 4 de 70 estratos, 338,46 s, 1.794.048 bytes, 126 usos, 116 análises e 8.031 quadros.

As projeções são preliminares e **ficam como histórico**. Não servem para estimar o lote na versão atual.

| Hipótese de reuso | Tempo | Disco a mais |
|---|---|---|
| reuso ideal, 99.682 famílias | 81 a 85 h | 1,44 a 1,51 GiB |
| conservadora, por slot | 360 h | 6,4 GiB |
| sem reuso, por quadro | 491 h | 8,73 GiB |

A amostra é enviesada, com Volibear tomando 87,5% do tempo. O índice e o código mudaram depois, então o custo real vai ser outro.

## Evidências

São registros históricos. Os arquivos citados pelo nome não acompanham o repositório. Valem para o patch `16.24.8469498+branch.releases-16-24.content.release`.

### Sintéticas

A suíte `./f testar` fechou com saída 0, **512 ok e 1 pulado**. Nada foi executado nesta documentação.

O pulado é `vfx guia sem as páginas do guia`, por não haver os PNG neste repositório. Em separado, `teste_guia` passou, com a asserção da linha 94 executada sobre três PNG de fora do repositório carregados só em memória, VFX de 2,3 a 94,4 e cenário de 8,8 a 44,7. Essa execução não tem arquivo e não muda a contagem da suíte.

#### Mutações sintéticas

`mutacoes-r2.json`, semente 37, 203 casos num catálogo sintético.

| Item | Valor |
|---|---|
| detectadas e localizadas | 122 de 129 válidas |
| escapes | 4: prolongar em 2 e em 10 quadros, encurtar em 2 quadros e retorno abrupto de 0,03 de razão |
| inconclusivas | 3: troca de fase entre canais de 200 ms, em `temporal` e em `relacoes`, e prova vencida, sem API sintética |
| falsos positivos | 0 em 74 controles |
| matriz de propriedades | 27 cobertas, 3 parciais, 3 abertas e 60 sem teste |

A prova vencida foi detectada em separado, no portão `estado pode` (`prova-vencida.json`, um caso). Não soma às 122. A camada de exportação não tem caso nessa matriz. Taxa de mutação sintética não mede acerto em arquivo real.

### Validação numérica independente, `xerath/27`

#### Versão atual, `def.1d05628549.909d45f74d`

Registrada em memória. **Não há arquivo** que a guarde, e ela não foi refeita nesta documentação. `Spell5start` e `Run`, referência SVD com 1.800 faces, 84 quadros e 7 componentes, pareamento com IoU de 0,5 ou mais.

| Comparação | VP, FP, FN | Erro médio absoluto de início, pico e duração |
|---|---|---|
| episódios agregados, com q0 excluído antes da união | 8, 0, 0 | 85,35, 131,18 e 85,35 ms |
| controle por face, antes de agregar | 955, 0, 0 | 0, 2,30 e 0 ms |

Nos agregados, precisão e recall são de 100%, o IoU médio é 0,9367 e há início tardio de até 7 quadros. Como o controle por face não tem erro de início, o atraso provavelmente vem da agregação. É hipótese. Não há juízo humano.

#### Versão preliminar, `def.37044036d3`

Registro recebido. **Não foi refeita nesta documentação.** Fica como histórico.

| Item | Valor |
|---|---|
| clipes | `Spell5start`, 23 quadros a 30 Hz, `bf3c8ca60a26`. `Run`, 61 quadros a 31 Hz, `49fc27d45ddf` |
| arquivos | SKN com SHA256 iniciado em `7a77066068a5`, rig `5e5790462a5c4d64` |
| referência | SVD independente em 1.800 faces e 84 quadros. 522 faces por mão, 756 de `HeadArmor`, 7 componentes |
| critério | entrada 5%, saída 2,5%, união no tempo por componente, tipo e lado, pareamento 1 para 1 com IoU de 0,5 ou mais |
| resultado | 8 acertos, 0 falso positivo, 0 falso negativo, precisão e recall de 100% |
| erro médio absoluto | início 0 ms, pico 241,94 ms, duração 0 ms |

O erro de pico vem de um empate entre q0 e q60. Com tolerância de 1e-7 a diferença some.

**Viés.** Os 8 episódios já estavam ativos em q0 e duravam o clipe todo. Acertar início e duração aqui não mostra que o medidor acha um começo no meio do clipe.

Exigir também a mesma face representante, num recorte anterior de seis faces escolhidas por área, deixa 6 de 19 coincidindo e 13 perdidas nessa convenção. Os dois números usam convenções e recortes diferentes e não se somam. Nada disso é validação humana.

### Vínculos de efeito (`linha_vfx`)

`linha-piloto.json`, `linha-lote.json` e `cobertura-linha-final.json`, versão `linha_vfx/1`, jogo fechado. É a linha do tempo dos efeitos e **não** mede a pele.

| Item | Valor |
|---|---|
| piloto | 5 slots, 0,07 s |
| lote | 15.324 slots, 302,76 s, 93.679.616 bytes a mais no índice, 0 falhas, 0 restantes, 2,2 GiB livres ao fim |
| cobertura | 15.329 slots: 15.140 `ok` e 189 `parcial`, vindos da fonte `vfx` |
| usos | 1.026.261, com 281.333 únicos |

| Vínculo | Usos | O que prova |
|---|---|---|
| `confirmado` | 385.634 | o grafo escreve o disparo no clipe ou num pai dele, ou é efeito ocioso da skin |
| `provavel` | 470.259 | o feitiço cita o clipe, o nome diz a tecla ou depende de condição do jogo |
| `sem_uso_provado` | 170.368 | nenhum arquivo lido o dispara. **Não quer dizer sem uso**, porque o código do jogo também dispara |

Lote completo aqui quer dizer todos processados. Os 189 parciais continuam parciais, e o ritmo é o do grafo.

### Consultas por índice, `xerath/27`

`consulta.json`, `braco.json` e `evento.json`, versão `deformacao-1.64cb87873a`.

| Pedido | Resposta |
|---|---|
| `braco.fracao_ativa` em `Run` | 1,0 nos dois braços |
| evento `244e7f60d42982ed6b9e.213` | mão esquerda, `L_Hand2`, face 9738, ilha 76, `s1` 3,545, q0 a q60, aberto nas duas bordas |

### E e Q num projeto

Projeto `zed_simbionte_ensaio`, pacote 1.5.0 com SHA256 `9ce7d42d2115cd74a7ba8faa33d986c082ba96b973e2cdf9a02b203d7aa0de6d`, partida `zed/13` e `zedshadow/13`, catálogo `ok`. O catálogo avisa que a partida é o original do projeto e que malha, esqueleto e BIN são conferidos só pelo caminho.

| Ação | Arquivo | SHA256 | Ocorrências | Pares contra o original |
|---|---|---|---|---|
| E | `diagnostico.json` e `.png` | `a8a37b80519f0908a85b0be927f1b1634efa1c4438447e7a667adc8ad2f1a400` | 21.730 | 299, 147 aumentaram e 150 diminuíram |
| Q | `segunda.json` e `.png` | `a940098d321d3583` (início) | 37.792 | 477, 272 aumentaram e 189 diminuíram |

As pranchas foram inspecionadas fora desta documentação.

O número abaixo é o desvio da razão no pico, e entre parênteses vai o maior valor da mesma região e lado no original.

| Foco | Desvio | Na tela do jogo |
|---|---|---|
| E, sombra, extensão na arma esquerda, q5 | 21,65 (2,05) | poucos pixels |
| E, principal, extensão no braço esquerdo, q14 | 20,68 (8,27) | legível |
| E, sombra, compressão na canela esquerda, q11 | 0,998 | escondida |
| Q, sombra, extensão na arma esquerda, q10 | 14,00 (0,48) | poucos pixels |

Os ANMs de E são `Spell3` `eaee15b7d83503e9`, `ToRun` `d0029dd95d4e4d0c`, `ToIdle` `0e334e85b406c599` e `ToRunFast` `d4b5a122db8df0a3`, hashes de caminho do `zed/13`. A comparação com a última aprovada é inconclusiva porque não há versão aprovada pelo dono.

### ANMs do pacote 1.5.0

Foram reproduzidos no pacote 1.5.0 os 90 ANM v5 (71 com 254 ossos, 19 com 246) e todos os hashes e ângulos abaixo.

| Caso | Conferência desta documentação |
|---|---|
| `3229f92c35b83e2e`, Turn -180 aditivo, `Spine3` 13,525 graus, braços constantes, isolado | arquivo e braços constantes conferem em `turn.json` |
| `459a2f3f1bf50495`, `Laugh`, lado esquerdo 105,861, 73,777 e 0 | num pacote exportado posterior deu ombro 105,856, cotovelo 69,285 e mão 0. O cotovelo difere, e o pacote 1.5.0 não estava disponível aqui |
| `4dd344b67c190167`, `Channel`, punhos locais constantes | mão com amplitude 0 nos dois lados, no original e no exportado posterior |

### Turn composto

`turn.json` e `turn.bracos.png`, projeto 1.5.0, modelo principal. O `3229f92c35b83e2e` é o arquivo de `TURN[-180]`, 21 quadros a 30 Hz, aditivo, sem máscara, peso de trilha 1. A conta é `local = base x diferença` sobre `Run_Base`, de 29 quadros.

**Hipótese de fase e peso.** O Turn começa no quadro 0 de `Run_Base` e soma com peso 1. O motor não promete essa fase e pode misturar curvas vizinhas.

| Medida | Valor |
|---|---|
| amplitude local no arquivo aditivo | 0 graus em clavícula, ombro, cotovelo e mão dos dois lados |
| composta, hipótese de movimento dos braços | `articulado` nos dois lados, mão sem punho fixo, fração ativa 1 |
| efeito do Turn contra `Run_Base`, no mesmo quadro | pose da mão 0,00014 comprimento de braço, movimento 0,00001 |
| amplitude de `Spine3`, sem e com o Turn (composta) | 14,97 e 21,74 graus |
| maior afastamento da mão contra o braço congelado | 0,403 comprimento de braço à esquerda, 0,215 à direita |

Pela tabela, a articulação vista na composta vem de `Run_Base` e o Turn quase não a altera em relação ao tronco. A comparação com o original ficou inconclusiva porque o original não tem esse clipe no grafo, e a sombra não tem a ação. A prancha foi aberta.

### Arquivo real fora do Zed, `zac/0`

`acervo.png`, `Spell1_Slam`, `def.1d05628549.909d45f74d`, análise `7bca10463aa42013a6dd.1210`, a mais forte de 1.181 ocorrências de pele no recorte. A prancha foi aberta.

| Campo | Valor |
|---|---|
| foco | face 553, pico q4 (133 ms), episódio de 1033 ms em 31 quadros a 30 Hz |
| esticamento | `s1` 12,50, `s2` 1,366, área 17,08 vezes o repouso |
| osso e pesos | `R_Clavicle_Skn` 0,46, `R_ArmNoodle1_Skn` 0,31, `Spine3_Skn` 0,21 |
| região | `nao_mapeado`, lado direito, sem região segura |
| na câmera | 5,6 px de frente, 88,9 px no melhor rumo |

**Não é defeito provado.** O corpo inteiro infla no pico, o que pode ser o elástico proposital do personagem (hipótese). A volta ao repouso não foi medida e não há outra versão para comparar.

## Pendente

- Liberar disco, rodar o lote completo e registrar a cobertura final.
- Guardar em arquivo a validação numérica da versão atual, para poder reproduzir, e levá-la a juízo humano.
- Cobrir os 4 escapes, as 3 inconclusivas e as propriedades sem teste das mutações.
- Ver no jogo a mistura, a velocidade do lance, o material, a física, a forma por nível e os efeitos soltos por código.
- Revisão independente.
