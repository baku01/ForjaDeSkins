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
