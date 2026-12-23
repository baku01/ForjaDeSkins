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
