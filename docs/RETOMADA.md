# Retomada de pedidos e reúso de animação e VFX

Guarda no projeto o que já se sabe de um pedido, para outra sessão continuar sem a conversa anterior e sem repetir o que foi rejeitado. Só registra e confere. Nada aqui aprova.

## Regra obrigatória

Leia a retomada **no início**, **ao retomar** (outra sessão, troca de agente, operação interrompida ou memória compactada), **antes de editar**, **antes de validar** e **antes de entregar**.

```bash
./f estado retomar NOME --pedido ID --acao E --regiao braco --json
```

Troque `E` e `braco` pela ação e pela região do pedido. Depois:

1. Se `livre` for `false`, resolva `conflitos` e `bloqueios` antes de editar.
2. Respeite `restricoes`, inclusive as de outro pedido e as marcadas fora do filtro.
3. Leia `registros` para não repetir mecanismo com `rejeicao`, e `evidencias` para saber o que ainda vale.
4. Trate `lacunas` como desconhecido, nunca como aprovado.
5. Guarde o número em `revisao`. Ele é exigido para registrar.

## Opções de `retomar`

| Opção | Efeito |
|---|---|
| `--pedido ID` | um pedido. Sem ela, todos os abertos. ID inexistente é recusado |
| `--acao` | `Q`, `W`, `E`, `R`, `P`, `corrida` ou nome do clipe. `E` vira `spell3` |
| `--regiao` | `ombro`, `braco`, `antebraco`, `mao`, `arma`, `tronco`, `quadril`, `perna`, `pe`, `pescoco`, `cabeca`, `rosto`, `soltas`, `corpo`, `pintura`, `emissor`, `malha`, `rig`. Aceita lado, como `"braço esquerdo"`. Regiões ligadas entram junto |
| `--desde`, `--limite` | página de evidências (20 por padrão, até 200). `evidencias.proxima` diz onde continuar |
| `--historico` | traz também os registros substituídos |
| `--json` | objeto para programas |

`retomar` só lê.

Campos principais do JSON: `revisao`, `filtro`, `livre`, `conflitos`, `restricoes`, `bloqueios`, `pedidos`, `registros`, `evidencias` (`total`, `por_estado`, `itens`), `lacunas`, `fora_do_filtro`, `substituidos` e `proximo`. Parâmetros, hipótese e rejeição ficam **dentro de `registros`**, não no topo.

## Registrar

```bash
./f estado registrar NOME --pedido ID --arquivo registro.json --revisao N --json
```

Registre depois de medir, decidir, intervir ou ser rejeitado. Exemplo com os nomes aceitos:

```json
{
  "autor": "agente",
  "escopo": {"acoes": ["E"], "regioes": ["braco esquerdo"]},
  "parametros": [{"nome": "angulo_cotovelo", "valor": 17, "unidade": "graus", "janela": "golpe", "metodo": "medida local", "origem": "original"}],
  "restricoes": [{"texto": "manter a pintura do antebraço", "alcance": "local", "origem": "agente"}],
  "evidencias": [{"nome": "rig", "arquivo": "original/corpo.skl", "diz": "rig lido", "depende": {"rig": ["corpo"]}}],
  "hipotese": "o ombro puxa o cotovelo",
  "pendencias": ["colisão com o tronco"]
}
```

| Chave | Conteúdo |
|---|---|
| `autor` | obrigatório |
| `escopo` | `acoes`, `clipes`, `regioes`, `lados`, `emissores` |
| `parametros` | `nome`, `unidade`, `valor`, `alvo`, `janela`, `metodo`, `detector`, `origem` |
| `restricoes` | `texto`, `origem` e `alcance` (`global` ou `local`) obrigatórios. Opcionais `fala`, `parametro`, `min`, `max`, `unidade` |
| `retira` | `id`, `motivo` e, se a restrição é do dono, a `fala` dele |
| `referencia` | `id`, `snapshot`, `arquivo`, `patch`, `papel` |
| `evidencias` | `nome`, `arquivo` ou `diz`, `amostra`, `confianca`, `metodo`, `patch`, `depende` |
| `hipotese`, `intervencao`, `proximo` | texto |
| `pendencias`, `bloqueios` | lista de textos |
| `rejeicao` | `motivo` |
| `etapa` | `nome` e `provada_por` (nomes de evidências do mesmo registro) |
| `substitui`, `operacao` | IDs de registros superados e a operação que originou este |

Precauções:

- **Parâmetro com unidade, janela, método e origem.** O que faltar volta em `desconhecidos`.
- **Hipótese fica em `hipotese`**, separada de `parametros` (o que se pediu ou mediu) e de `evidencias` (o que se viu). Ela não prova nada.
- **Restrição não some** quando o registro é substituído. Só sai por `retira` com motivo.
- **Fala do dono é literal.** Uma fala que não está em pedido nem veredito é recusada.
- **Evidência diz do que depende.** Tipos em `depende`: `textura`, `rig`, `malha`, `animacao`, `emissor` (`sistema:emissor`), `arquivo`, `metodo`, `projeto`. Sem declarar, qualquer mudança no projeto a vence.
- **Registro é resumo** de até 24.000 bytes. Volume vai em arquivo citado como evidência.
- **Aprovar não é registro.** Etapa com "aprov" no nome é recusada. Aprovação é só `./f estado veredito`, com a fala do dono.

Saída `1` é recusa. Saída `3` é revisão vencida, ou seja, outra sessão gravou. Rode `retomar`, confira o que mudou e registre de novo. Com `--json` o erro vem como `erro`, `texto` e `revisao`. Repetir o mesmo conteúdo devolve o mesmo ID, sem gravar.

## Provas e assinaturas

A Forja calcula e confere as assinaturas. Não rode `shasum` nem confira hash à mão ([Assinaturas](VALIDACAO.md#assinaturas-são-da-ferramenta)). Usam a assinatura automática `projeto`, `estado`, `operacao`, `investiga`, `integral`, `integral_medidas`, `material_validacao`, `catalogo_comparacao`, `decisao/retomada` e `deformacoes/projeto`. Módulo fora desta lista segue a própria verificação.

| Estado da evidência | Significado |
|---|---|
| `valida` | o arquivo citado e as dependências conferem |
| `vencida` | algo mudou, e `mudou` diz o quê. Refaça só ela |
| `inconclusiva` | não há como conferir, por exemplo sem catálogo local |
| `sem_arquivo` | só o texto de quem registrou |

Etapa aparece como `provada`, `vencida`, `declarada` ou `rejeitada`. `provada` quer dizer medida, não aprovada.

**Operação interrompida** (processo morto, queda, Ctrl+C): o próximo `extrair`, `construir`, `investigar`, `validar` ou `empacotar` lê os arquivos de verdade, diz o que mudou e recusa o que leria um resultado pela metade. Nada a conferir à mão. Se ele mandar repetir o comando, repita. Não reaproveite resultado parcial como prova. Se o `registrar` é que foi interrompido e `retomar` mostrar a lacuna `fora_do_indice`, registre o mesmo conteúdo de novo.

**A/B não aprova.** Comparação entre versões é preferência ou medida. Só o veredito do dono aprova, e o portão `./f estado pode` continua obrigatório.

## Reúso de animação e VFX

Antes de criar movimento ou efeito, veja o que já existe, no projeto e no acervo.

1. `retomar` com a ação do pedido. Para efeito, use `--regiao emissor`.
2. Consulte o catálogo (`./f catalogo investigar`, `./f acervo consultar ID "pedido"`, `./f decidir consultar`), conforme [Validação](VALIDACAO.md#catálogo-em-toda-comparação).
3. Anote a escolha em `referencia` (`id`, `snapshot`, `arquivo`, `patch`, `papel`), com o papel de cada referência (tempo, forma, cor).
4. Cite o resultado em `evidencias` com `depende` em `animacao`, `rig` ou `emissor`, para ele vencer quando a base mudar.

Indexação é por slot e domínio, com recorte pequeno. Exemplo: `./f acervo indexar ahri/0 --dominios movimento,vfx --json`. Lote grande não roda durante sessão de jogo. Referência de outro rig é candidata, e só a medida na construção atual diz se serve.

### Recorte de ação

Uma receita diz o que olhar numa ação, e a mesma receita vale para outro slot trocando só o ID. O exemplo é [recorte_acao.json](recorte_acao.json), da corrida (braços, pele e efeitos):

```bash
./f acervo deformacao xerath/27 ahri/0 --recorte docs/recorte_acao.json --json
```

| Campo da receita | Conteúdo |
|---|---|
| `versao` | `1` |
| `nome`, `nota` | texto livre |
| `selecao` | `acao` **ou** `clipe`, e `max_clipes` |
| `janela` | `fase`, `inicio` e `fim`, frações de 0 a 1 |
| `corpo` | `regiao`, `lado`, `osso`. Vale para movimento e pele, não para efeito |
| `movimento`, `pele`, `vfx` | `parametros` e filtros. Ao menos um dos três blocos |
| `guia` | termos do guia de efeitos |
| `limite` | itens por lista |

Campo desconhecido é recusado. Só entram slots, como `ahri/0`, nunca personagem inteiro nem projeto. Com `--recorte` valem `--detalhe` e `--limite`, e os filtros vão escritos na receita. `--recorte ARQUIVO.json --parametro lista` mostra o que ela aceita.

Para só os efeitos de um clipe:

```bash
./f acervo deformacao ahri/0 --vfx --clipe Spell3_East --json
```

Sem `--parametro`, traz `disparo`, `fim_do_evento`, `vida_ms`, `pico_ms`, `visivel_ms` e `papel`. Numa medição de 25/12/2026 desse clipe, o `disparo` de `Ahri_Base_E_cas` é `declarado` no quadro 1, ou 33,33 ms **se o clipe tocar a 30 Hz**, que é o `fps` usado na conta. Cada número traz o relógio e a origem. O relógio do efeito não é somado ao do clipe. Nada disso foi observado no jogo.

### Guia de efeitos

```bash
./f acervo deformacao --guia-vfx --json
./f acervo deformacao --guia-vfx tempo --limite 3 --json
```

Lê `docs/guia_vfx.json` (37 verbetes), sem rede. O termo é um id, um eixo ou palavras. Aceita só `--limite`, `--pular` e `--json`, sem alvo nem outro filtro. `recomendacao` é o princípio, com página e fonte. `proposta_quantitativa` é a conta sugerida, que não é número da fonte, não aprova e não reprova. O guia original é de 2017.

### Medidas de efeito (API)

`forja/medidas_vfx.py` mede arrays, sem ler arquivo nem desenhar: `Cena`, `medir`, `geometria`, `comparar`, `manifesto`.

- Cada item tem `estado` `medido`, `ausente`, `inconclusivo` ou `nao_aplicavel`. Só `medido` tem número.
- `comparar(a, b, variavel=..., janela_ms=..., registro=...)` pede **um** fator trocado. Sem `registro` de catálogo com fonte, registro, versão, hash e compatibilidade, o resultado é `inconclusivo`. Dois fatores dão `invalido`.
- A âncora precisa de `origem`, que não pode ser o próprio efeito.
- Cena de prévia não mostra bloom, materiais nem chão. Não vale como prova do cliente.

## Recuperação conferida numa cópia (histórico)

Em 25/12/2026, numa cópia de um projeto, outra sessão recuperou a revisão 2 de um registro. A consulta de `E` respondeu com 7.411 bytes e 3 evidências `valida`. A de `Q`, com 1.632 bytes e nenhum registro no filtro. Os arquivos não acompanham o repositório, o VFX continuou desconhecido e a recuperação não aprova nada.

## API

| Chamada | Uso |
|---|---|
| `estado.retomar(p, pedido, acao, regiao, desde=, limite=, historico=)` | só lê |
| `estado.registrar(p, pedido, dados, revisao)` | `ValueError` na recusa, `retomada.Conflito` com `.atual` na revisão vencida |
| `estado.antes_de_operar(p, operacao, pedido, acao, regiao, usa, revisao)` | `segue` e `impede` antes de agir. `usa` são os IDs em que a operação se apoia |
| `estado.depois_de_operar(p, contexto, dados)` | o que venceu e se alguém gravou no meio |

O portão `./f estado pode` considera conflitos, bloqueios, registros perdidos e etapas vencidas ou rejeitadas. `./f estado situacao` resume a memória, e `./f estado pedido` mostra as restrições que já valem.

## Comandos ligados à memória

Com pedido aberto, `extrair`, `construir`, `investigar`, `validar` e `empacotar` mostram a memória do pedido e registram a operação. Conflito ou bloqueio para o comando. Em `extrair` e `investigar` só avisa, para que a solução continue possível. Na etapa, `from forja.operacao import parametro` e `parametro(nome, padrao)` leem o valor vigente. Valores diferentes para o mesmo nome param a etapa.

Conferido em projeto temporário: `operar` completo num `construir` simulado e o parâmetro registrado visível. Comandos reais, conflito e interrupção não foram exercitados nesta redação.
