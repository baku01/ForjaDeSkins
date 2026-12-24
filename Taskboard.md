# Edição guiada por evidências

Partida c62c81ad006c0a7f5278819b0cec814bf6ba17dc com mudanças locais inclusive decisao/{intencao,referencias,sinais,ajuste}. Cópia local em .cache/auditoria/{inicial,inicial.diff,antes.log,rust.log}. Python 3.14.9, NumPy 2.5.5, Pillow 13, Cargo 1.100.1. ./f testar 81 ok e 3 pulados (dois ANM comprimidos e guia VFX), cargo test --offline --manifest-path nucleo/Cargo.toml 2 ok. ./f diagnostico localizou jogo, Blender, ffmpeg e núcleo. Sem projetos em skins. SQLite 28133 medidas, 144205 cadeias, 413 cores, 206583 trocas e 39992 viradas.

|ID/prioridade|Responsável|Depende|Aceite|Execução e evidência|Estado|
|---|---|---|---|---|---|
|F01 P0|Relatório|estatística|empates sem falso extremo|T, teste_audit_relatorio, 2148 medianas contidas|passou|
|F02 P0|Relatório|núcleo e catálogo|slots 0, 99, 102, 103, 116, ambiguidade|T, teste_audit_relatorio, WAD sintético|passou|
|F03 P0|Estado|fontes e saídas|invalidar provas e manter histórico|T, teste_audit_estado, dependência externa e troca de pacote|passou|
|F04 P0|Medidas|banco e jogo|separação por campeão antes de normalizar|T, teste_audit_medidas, auc.json, 70 campeões|passou, resumos antigos mantidos|
|F05 P0|Relatório|catálogo|explicar omissões e procedência|T, relatorio.json, 2 de 3 clipes, 2 pares|passou, atualização completa pendente|
|F06 P0|Medidas|sinais|indeterminado e atraso conhecido|T, teste_audit_medidas, 30 e 60 Hz|passou|
|F07 P0|Medidas|viradas|comparar ambos os lados fora da amostra|T, audit_medidas.md, ganho só na ponta|passou no recorte ±90°|
|F08 P0|Medidas|cadeia e filtro|resíduo e motivo de parada|T, teste_audit_medidas, 3 m para alvo a 4 m|passou|
|F09 P0|Estado|ambiente|cálculo sem extensão e suíte nativa|T, P, R, logs abaixo|passou com três ausências em T|
|3.1 P1|Codex|F01–09|pedido literal, hipóteses e localização|D, diagnostico.py e movimento.py, teste_decisao|passou em sinais e arraia|
|3.2 P1|Codex|tabelas e resumos|selecionar por propriedade e abster-se|D e C, referencias.py, cores.py, corrida.py|parcial, faltam comparações completas de métodos e recuperação de arquivo aprovado|
|3.3 P1|Codex|clipe e grafo|apoios, fases, comandos consecutivos|C e S, corrida.json e sequencias.py|corrida real, transições e viradas simuladas|
|4.1 P1|Codex|3.1–3.2|medir sensibilidade e reconstruir ANM|D, intervencao.py, ajuste.py, 6 candidatos|passou na arraia|
|4.2 P1|Codex|3.2|preservar pixels e rejeitar regra global|D, cores.py, 4 candidatos TEX e dois fundos|passou na arraia|
|4.3 P1|Codex|4.1–4.2|reabrir, combinar e recuperar bytes|D, validacao.py, demonstracao.py, hashes iguais|passou na arraia|
|4.4 P1|Codex|3.3|editar corrida, transição e virada em projeto|C e S, consultas e simulação|pendente em skin autorizada|
|5.1 P1|Codex|4.3|persistência, escopo, correção, invalidação e esquecimento|D e T, memoria.py, teste_decisao|passou com votos simulados|
|5.2 P2|Codex|30 escolhas humanas no contexto|comparar modelo e último caso na reserva|memoria.comparar_modelo|pendente por ausência de votos|
|6.1 P1|Codex|3–5|contrato CLI, API e orientação prévia|T e D, comandos.py, AGENTS.md, dez skills e manual|integrado, consulta prévia orientada por instruções|
|6.2 P1|Codex|4 e 5|comparar controles e A–D|E, condicoes.json|parcial, regras em duas tarefas|
|6.3 P1|Crítico e dono|prévias da versão|revisão independente e aprovação|D, parecer abaixo|crítica concluída, sem aprovação|
|7 P1|Codex|T a E|conferir artefatos e pendências|este quadro e docs/DECISAO.md|auditado localmente|

## Comandos e evidências

Os caminhos locais abaixo são relativos a `.cache/auditoria/`. O [manual](docs/DECISAO.md) descreve o contrato, as hipóteses e as restrições. Detalhes das regressões em [relatório](docs/audit_relatorio.md), [medidas](docs/audit_medidas.md) e [estado](docs/audit_estado.md).

- T — `./f testar`, apos_manual.log, 108 aprovados e três pulados pelos mesmos motivos da partida. A referência ausente ao manual foi corrigida antes desta rodada.
- P — `.venv/bin/python -m testes.puros`, verificacao_puros.log, 53 aprovados sem extensão. Há sobreposição com T.
- R — `cargo test --offline --manifest-path nucleo/Cargo.toml`, verificacao_rust.log, dois aprovados.
- D — `FORJA_SEM_REDE=1 FORJA_SKINS="$PWD/.cache/auditoria" ./f decidir demonstrar arraia_3d`. Já executado. Para repetir, use outro nome. Saída em arraia_3d/trabalho/demonstracao.json e 3d.json.
- C — `./f decidir corrida annie --json`, corrida.json. Quatro apoios e até 24 campeões por hipótese. Nenhuma hipótese excedeu o limite investigado. O grupo da origem tem 116 campeões e o mais próximo por sete medianas tem 32. Essa aproximação não reproduz o agrupamento por componentes principais.
- S — `./f decidir sequencias --json`, também no relatório de D. Mistura de 100 ms na simulação. A estratégia real de interrupção do cliente é desconhecida.
- E — `FORJA_SEM_REDE=1 .venv/bin/python -m testes.experimento_decisao`, condicoes.json. A reserva a 60 Hz tem pequenas alterações na postura e textura após calibração. A independência é limitada pela mesma geometria.

## Decisões observadas

O pedido “os tentáculos parecem colados nas costas” levou à comparação de seis cadeias de campeões distintos. O P10 era zero. A ponta imóvel durante giro do tronco nos quadros 31–36, 41–51, 55–64 e 68–80 justificou testar arrasto. A base permaneceu fixa. O ensaio 95ea01dca5b6be61505fe1b5 levou a amplitude de 0° a 9,8° com soltas.segue 0,64615. Previsão de 9,6°, comprimento 0,90 m e atraso estimado de 13,4 ms por gomo. O candidato de 14,7° ultrapassou o teto de 12°. A alteração isolada da coluna não soltou a ponta.

Na paleta, 12 referências por ΔE00, incluindo Garen 44 e Vayne 67. O ensaio aa775495cd59c040e73db3fd aumentou o contraste de 0,09477 para 0,18499 com rosto.L +0,0897. A regra global mudou pixels protegidos. A cópia arraia_3d/.decisoes/combinada reproduziu exatamente o ANM e o TEX individuais. A reversão recuperou os dois originais byte por byte.

## Revisão cega independente

A primeira inspeção só com ossos e UV foi inconclusiva para movimento. A segunda usou a malha, sete quadros e 13 amostras do vídeo de 121 quadros. O crítico preferiu levemente A nos dois pares cegos. No quadro 74 a ponta curva mais, com a base na mesma posição. Nos quadros 82 e 90 as formas quase coincidem. O rosto de A se separa melhor do corpo no fundo escuro, mas parte do contorno externo se perde. O par de cor está em repouso. As letras são locais a cada par.

A arraia tem um apêndice livre. Os dois traços no dorso fazem parte da pintura. A crítica não confirma a solução para múltiplos tentáculos nem a fluidez em todos os quadros. O portão da origem permanece fechado por falta de provas e crítica formal da própria versão. A inspeção das alternativas não aprova a origem. Nenhum voto do crítico foi registrado como escolha do dono.

## Experimento com regras

Uma tentativa exportada por condição, com quatro sondas adicionais em C e D. B aplica dois passos fixos após o diagnóstico. O controle de pedido aplica um passo e o de original verifica a meta antes de aplicar o passo. D prioriza a dose menor por uma escolha simulada durante calibração. Os votos foram separados do julgamento artístico.

|Primeira tentativa|Amplitude em graus, meta 9,6|Contraste OKLab, meta 0,175|
|---|---:|---:|
|Pedido|5,3|0,12075|
|Pedido e original|5,3|0,12075|
|B|10,6|0,14490|
|C|9,4|0,18499|
|D|7,1|0,16319|

C teve menor erro nesses exemplos. D recuperou a preferência simulada e aumentou o erro técnico. Na demonstração a 30 Hz, a escolha mudou a primeira dose de 0,64615 para 0,48462 e de 0,08970 para 0,06727. Invalidar restaurou as ordens iniciais. Ataques não recuperaram os votos de corrida.

A partida A só contém resultados da suíte e código congelado. Sem edição comparável anterior, não há resultado A reconstruído. Este experimento não compara sessões do mesmo modelo de IA. Faltam as condições completas em cinco tarefas, avaliação humana, tokens e custo por aprovação. Sem projeto real do usuário ou teste no cliente. Nenhuma API paga acionada.

## Consulta por ação, parte e fase • partida 1379dfd6956344150dc8e3af5709e1498232af32 limpa
|Tarefa|Responsável|Dependência|Teste|Resultado|Pendência|
|---|---|---|---|---|---|
|P0 recursos|Recursos|SQLite e jogo|base recursos, despacho e retomada, cópia limpa|ação antes rejeitada, CLI integrada, 27.482/27.483 compatíveis, 58 testes puros passaram sem bases instaladas|release 404 e patch das curvas locais desconhecido|
|P1 trecho e CLI|Integração|P0, projeto e rig|senos 31 quadros, pausa 30/60 Hz, volta, ausência, aditivo, variante, duplicata, aprovação, troca de base|passou, uma curva na base mínima, percentis suprimidos|contato no cliente e função da mão externa desconhecidos|
|P1 integração ponta a ponta|Integração|P1|fala e argumentos, Run e Idle1, curva por ID, SHA da pasta|passou, Run 4.599 bytes, 23 campeões e outra skin, Idle1 24 campeões, hash preservado|sem artefato aprovado para o caso real|
|P2 controle|Controle e integração final por Integração|P1|testes.fluxo_local, controle_local, falhas injetadas|simulação em cópia, 0 a 4,001 graus, reversão idêntica|sem edição real, trecho real curto e mão sem função confirmada|
|P2 recortes|Integração|catálogo, grafo, perfil|10 cadeias, 2 etapas de mistura, virada −90°, cor sintética por máscara|executado, estimativa de mistura separada do clipe|sem par direto nesse grafo, sem máscaras externas, colisões entre malhas e clique no cliente pendentes|
|P2 prova|Prova|P1|427 candidatos, 343 únicos, campeão e skin inéditos|ganho incerto nos dois grupos, apuração A/B simulada passou|execuções pareadas do modelo, tokens reais e preferências humanas|
|Regressão|Integração|núcleo e dados locais|./f testar|122 aprovações, 0 falhas, 3 pulados|2 ANM comprimidos e páginas do guia VFX ausentes nos projetos desta suíte|

Comandos, números e limites em [consulta](docs/CONSULTA.md), [controle](docs/CONTROLE.md), [recursos](docs/RECURSOS.md) e [prova](docs/PROVA.md). As contagens de testes puros e da suíte completa se sobrepõem.

## Pesquisa visual independente
Partida 1379dfd com a consulta local ainda no diretório de trabalho. Congelamento anterior à edição em .cache/visual/inicial.diff e novos.tgz.

|Frente|Responsável|Depende|Aceite|Evidência|Situação|
|---|---|---|---|---|---|
|Catálogo e tradução|Nomes|WAD do plugin e catálogo|pt, en, aproximada, chroma, forma, tema e dorsal|[Nomes](docs/NOMES.md), 9.328 registros, zed/13 e zed/68, 339 cadeias em 23 campeões|passou offline|
|Render e cache|Integração|catálogo, cor e ver|PNG sem projeto, foco, câmera, material, invalidação|[Pesquisa](docs/REFERENCIAS.md), quatro ângulos, variantes, Rubi, armadura, asas e ombros abertos e inspecionados|passou, Glass de Janna ausente, câmera aproximada|
|Fase e referência explícita|Fase e integração|sinais e consulta|mesmo evento, rig, ANM, índices e FPS|[Fase](docs/FASE.md), 17–21 a 30 Hz, 24 campeões sem projeto, 23 com projeto, 10/10, 0/20, 20/0 e pausas a 30 e 60 Hz|passou, empunhadura não confirmada|
|Cadeias, mistura e virada|Integração|grafo e esqueleto|verificar ancestralidade, propagação e tipo de evidência|três cadeias de 10, 9 e 9 gomos, referência estimada de Morgana diverge da ascendência real, Idle1 passa por Run_In, filtro assinado −90°|exercitado, colisão entre malhas e clique no cliente pendentes|
|Recursos|Integração|contratos já presentes no estado inicial|retomar curvas e executar sem base|testes.recursos_jogo extraiu 31 × 28 de Vayne a 30 Hz em base descartável, 27.482 pares locais compatíveis|passou, patch de curvas legado desconhecido|
|Piloto|Piloto|snapshot anterior|quatro condições e cinco tarefas, lista C igual a D|[Piloto](docs/PILOTO.md), 20 sessões sintéticas, 95 chamadas, 35 PNGs abertos, 30 duelos simulados|3 testes passaram, faltam isolamento de processo para modelo real, orçamento e votos humanos|
|Instruções e ponta a ponta|Integração|todas|pesquisa sem pasta de projeto e comparação de leitura|testes.referencias_jogo, FORJA_SKINS vazio permaneceu vazio. SHA-256 antes e depois do projeto real 29833989ee2b61cfa56c916e363cc681858f09d867f3002895ea24d3938d0f46. MP4 testado com geometria sintética|passou, sem sessão real de Claude Code|

Arquivos de evidência locais em `.cache/visual/entrega`. A prévia antiga `base ver` funcionou sem projeto. Os comandos folha, tela e video preservam o contrato de projeto. A pesquisa usa a mesma leitura e rasterização de base ver. Os testes da suíte e das provas puras têm sobreposição.

Rodada final de regressão visual. `./f testar` com 132 aprovações, zero falhas e três pulados por ausência dos dois exemplos ANM comprimidos e das páginas do guia VFX. `testes.puros` com 58 aprovações. Uma rodada intermediária detectou o manual ainda ausente, corrigido e conferido na repetição. `git diff --check` passou.

### Ângulos e pranchas por animação
|Frente|Responsável|Dependência|Critério|Evidência|Situação|
|---|---|---|---|---|---|
|Câmera livre|Integração|projeção de base.cor|oito rumos, câmera acima e abaixo e inclinação manual|volta.png e alturas.png abertas, mesma pose em cada prancha|passou|
|Seleção por clipe|Integração|grafo local|listar variantes e produzir um PNG por animação|85 entradas em zed/13, Run_Base priorizado sobre Run_Homeguard, Attack1 e Spell3, cinco quadros por clipe inspecionados|passou, folhas isoladas sem efeitos do cliente|

Exemplos locais em `.cache/visual/entrega`. Reprodução em [ângulos e animações](docs/REFERENCIAS.md#mais-ângulos-e-uma-prancha-por-animação).

### Distribuição das métricas e consultas sem cliente

|Frente|Responsável|Dependência|Aceite|Resultado|Pendência|
|---|---|---|---|---|---|
|Bancos versionados|Integração|SQLite, Python, núcleo local para a CLI|Restaurar offline em cópia limpa e repetir sem substituir|Passou com SHA-256 e quick_check, 27.746 curvas v3 e 27.482 pares compatíveis|Patch das curvas legadas desconhecido|
|Braço esquerdo em zed/13|Integração|Run, apoio direito 35–65%|Comparar cliente e modo offline, impedir rede e abertura do cliente no teste offline|Cliente Run, sola estimada, quadros 17–21, amplitude 0,06361. Offline Run_Base, tornozelo, quadros 21–22, amplitude 0,008183. 24 campeões externos. testes.curvas_offline passou|Confirmar contato visualmente. Manter variante e detector constantes entre versões|
|Regressão|Integração|FORJA_SEM_REDE=1 ./f testar|Sem falhas|133 passaram, zero falhas|3 pulados por falta de ANM comprimido e guia VFX|

## Auditoria da edição do Zed e controles da Forja

23/12/2026. Os 25 itens abaixo registram a causa observada e o alcance da correção. **Local** significa verificação em dados pequenos, sem validar a skin. **Parcial** indica o limite que permanece. **Pendente** exige trabalho adicional. O protocolo está em [VALIDACAO.md](docs/VALIDACAO.md).

As evidências T são funções em [teste_validacao.py](testes/teste_validacao.py). V é [teste_portao_antes_de_mostrar](testes/teste_forja.py). O relatório completo da conversa permanece local em `skins/zed_simbiose/trabalho/auditoria/`. As falas privadas ficam fora do Git.

| ID | Deficiência e causa | Intervenção | Evidência e limite |
|---|---|---|---|
| AUD-01 | Entrega antiga após reconstrução | Comparar o índice numérico do WAD e os bytes, vincular o arquivo final ao laudo | Local · T pacote_com_indice_numerico e investigacao_ate_portao. Falta pacote real |
| AUD-02 | Autor dispensou reprovações por texto | Contestação e voltas não liberam queixa central ou piora visual | Local · V |
| AUD-03 | Retornos dispersos e escopo reduzido | Preservar clipes declarados, fala e rejeições na rodada. Reabrir após rejeição | Parcial · T rodada_nao_reutiliza_prova. Associação entre IDs ainda manual |
| AUD-04 | Observação escrita junto com geração | Separar abertura, observação e prova. Conferir imagem citada e conteúdo | Parcial · V. Abertura efetiva não é demonstrada pelo hash |
| AUD-05 | Crítica antiga recebia a marca atual | Exigir rodada com perguntas, provas e versão, autoria declarada e imagem por item | Local · T rodada_nao_reutiliza_prova e V. Identidade não autenticada |
| AUD-06 | Enumeração só pelo cliente omitia ANM extras | Unir pastas declaradas do original e do pacote por modelo durante validação | Local · T variantes_exportadas. Contagem por nome encontrou 71 principais e 19 da sombra. Falta medir |
| AUD-07 | Contato confundido com absorção | Medir freada, compressão e rebote da bacia | Local · T geometria_e_queda. Confirmar contato real por imagem |
| AUD-08 | Queda sem VFX nas saídas | Incluir dependência de efeito e páginas da pesquisa na investigação de queda | Parcial · investigar. Falta sequência contínua nas saídas |
| AUD-09 | Inventário sem comparação funcional | Relatório estrutural, pesos, eixos observados e grafo antes de editar | Parcial · T geometria_e_queda. Falta confronto completo dos modelos reais |
| AUD-10 | Controle vazio depois de deformar | Reabrir exportação e comparar regiões protegidas | Pendente · ainda falta automatizar controle não vazio por etapa |
| AUD-11 | Totais ocultavam picos locais | Relatar pioras por par, clipe e quadro com limites de contato | Parcial · pioras em investiga.py. Falta conferir pares reais |
| AUD-12 | Erro por clipe saía como sucesso | Falhas de leitura bloqueiam cobertura. Separar clipes sem medida | Parcial · validar. Não comprova os doze princípios |
| AUD-13 | Ajuste de largura sem orientação | Examinar joelho, eixo, torção e pé. Cobrar propriedades distintas | Local · T medidas_e_regressoes e investigacao_ate_portao. Falta olhar apoios |
| AUD-14 | Comprimento do osso confundido com silhueta | Medir tronco, compressão e contra-giro. Exigir sequência visual | Parcial · funcional.py. Ponta visível e volume dependem de inspeção |
| AUD-15 | Efeito omitido ou zoom variável | Escala fixa, detecção de desaparecimento, leitura e tempo | Parcial · T medidas_e_regressoes. Falta avaliar efeitos sem leitura |
| AUD-16 | Portão ignorava laudo técnico | Integrar validar, cobertura, regressões, integridade e entrega a estado pode | Local · T investigacao_ate_portao. Falta execução de ponta a ponta no projeto |
| AUD-17 | Melhor fase tratada como mistura real | Mostrar distância entre poses e distinguir simulação de resposta do cliente | Parcial · funcional.trocas. Interrupções e viradas reais pendentes |
| AUD-18 | Marca e estouro em relógios separados | Comparar início, pico e fim e pedir sequência conjunta | Parcial · investiga.efeito. Falta sincronizar a cena completa |
| AUD-19 | Disparo manual confundido com evento | Documentar fonte, âncora e relógio de cada variante | Pendente · conciliação automática por evento e teste no jogo |
| AUD-20 | Movimento herdado confundido com ação própria | Medir cadeia no espaço do pai e inventariar física | Parcial · funcional.medir. Mediana não isola toda cadeia nem simula física |
| AUD-21 | Contraste do corpo sem fundo ou efeito | Pedir imagem composta em fundos e poses relevantes | Pendente · validação visual e quantitativa em cena |
| AUD-22 | Estatística descrita como regra oficial | Vincular fonte, página e interpretação. Publicar links locais no README | Local · T instrucoes_portateis. Pertinência segue sob julgamento |
| AUD-23 | Gancho textual opcional | Lembrete em situacao, regra compartilhada e teste dos prompts | Parcial · T instrucoes_portateis. Nenhum gancho global instalado |
| AUD-24 | Pesados concorrentes e escopo ampliado | Instrução de limites na retomada e execução sequencial de comandos | Parcial · docs/VALIDACAO.md. Sem bloqueio entre sessões |
| AUD-25 | Crítica sem resposta à intenção | Cobrar defeito_do_pedido por item e rejeitar parecer inconclusivo | Local · V. Apelo e intenção dependem do crítico e do dono |

### Resultado da checagem leve

Passaram 12 testes em dados locais pequenos. Foram os sete de `teste_validacao.py`, quatro de `teste_audit_estado.py` (exceto `teste_calculo_sem_extensao`) e `teste_portao_antes_de_mostrar`. A sintaxe dos nove arquivos Python e do TOML do crítico passou, assim como `git diff --check` e a ajuda de `investigar`, `validar` e `estado rodada`. O teste de integração simula medições e conferência de pacote. O teste do WAD usa índice numérico simulado.

### Verificação adiada enquanto o dono joga

- Rodar a suíte completa e conferir o conjunto de ANM por modelo a partir do pacote reaberto.
- Conferir o ciclo em cópia reversível com as referências originais, cobertura, contatos, eventos, trocas, cor e efeitos. Registrar os casos sem par e os sem medida.
- Só após reconstrução, empacotamento, validação, provas e crítica atual voltar a avaliar entrega. Não instalar, publicar ou fazer push.

## Catálogo semântico de componentes · patch 16.24.8469498

Registro histórico das rodadas anteriores. Posições, tempos, distâncias e cobertura abaixo dependiam da cache e das fórmulas da época. Para os critérios atuais, veja [Catálogo](docs/CATALOGO.md).

| Componente ou frente | Fonte e método | Cobertura observada | Evidência e pendência | Estado |
|---|---|---|---|---|
| Universo de referência | SQLite, ch/slot incluindo formas e invocações | 15.329 registros, 1.814 com alguma fonte direta | catalogo cobertura. Registros não equivalem a skins comerciais distintas | Medido |
| Cadeias e equivalência | medidas, cadeias, SKL/SKN/grafo | 1.775 slots diretos, 9.056 incluindo vínculos estruturais | 59,08% com vínculo. Não transfere cor nem VFX | Parcial |
| Materiais, formas e efeitos | cores, cores_formas, vfx_sistemas | 413 com cor, 132 com formas e 413 com sistemas | Evidência nominal e numérica. Falta verificar cada fase de habilidade | Parcial |
| Topologia e hierarquia | SKL/SKN do cliente | 11 IDs detalhados | sylas/46, nami/51, zed/31, evelynn/24, evelynn/0, illaoi/0, velkoz/0, mordekaiser/13, shaco/23, yasuo/45, renekton/26. Lote integral adiado | Parcial |
| Chicote do Sylas | Idle1 q0, costas e 3/4, Whip_Left e L_WhipA isolados | 1 skin inspecionada visualmente | 3 grupos por cotovelo, seis irmãos por grupo. L_WhipA com 222 vértices e 390 triângulos. Recuperado em 5º sem enriquecimento e 3º com ele | Conferido localmente |
| Similaridade | Run de Sylas e Nami, consulta reversa Tent_AE_1 do Zed local | 2 referências comparadas, 1 projeto lido | RMS 0,32482 em 32 fases. Achados diferentes por estrutura, movimento e cor. Falta conferir sequências visuais | Parcial |
| Qualidade | testes/avaliar_catalogo.py e testes/teste_catalogo.py | 4 consultas, 4 testes pequenos | MRR 1,0 na amostra. Busca genérica 4 dos 5 alvos no top 8, nDCG 0,747, precisão mínima 0,5. 378–1.250 ms. Sem estimativa global de erros | Piloto |
| Investigação por ação | `catalogo investigar`, zed_simbiose contra referências reais | 9 IDs informados e 2 buscas sem nomes, 36 IDs na cache | Corrigidos: homônima oculta escolhida no lugar da visível, peça imóvel comparada como movimento, recall excluído pelo nome, régua de repouso de ossos irmãos, `anm` apontando para BIN e spell1 direcional do projeto. 4,6–6,4 s e até 238 MB nas consultas cronometradas | Funcional |
| Zed Galante no R | Spell4, 4 quadros, costas e 3/4 | 1 prancha inspecionada | 5 tentáculos visíveis no R, ocultos em idle, run, attack1 e spell1. Partículas não renderizadas | Conferido localmente |
| Qualidade após retirar prioridade por inspeção | 4 pedidos, k=8, patch 16.24 | Base com MRR 0,208 e 3/5 na genérica. Enriquecida com 19 IDs, MRR 0,583 e 2/5 | Recall de braços e costas de 0 na base e 1 com detalhes. A cobertura da cache varia. MRR anterior de 0,875 incluía prioridade por fonte | Piloto |
| Cálculo e comparação | 15 provas de catálogo e validação aprovadas | Torção até ±190°, escalas de 3.475 linhas, cobertura por par, portador corporal e descarte por gomo degenerado | Vayne Run com DTW zero nos 31 inícios. Mesmo top 8 de movimento em duas consultas do Zed local, 7,84 s e 1,71 s com reaproveitamento. Sem validação no jogo | Local |
| Próxima validação | executar indexação completa com a máquina livre, separar avaliação cega e repetir medições | adiada | Sem teste pesado, suíte completa, instalação, serviços de IA ou jogo. Ver docs/CATALOGO.md | Pendente |
