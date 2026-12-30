# Arquitetura da Forja

Monólito modular em camadas, com interface para agentes por cima. Python orquestra e calcula; Rust (`nucleo/`) lê formatos e faz as contas pesadas. Decidida em 24/12/2026.

## Camadas

Cada camada só importa as de baixo.

| Camada | O que fica | O que não pode |
|---|---|---|
| `interface/` | linha de comando, texto e JSON de resposta | calcular |
| `casos/` | ver, construir, varrer, visor: um fluxo por módulo | montar texto de tela |
| `adaptadores/` | cliente do jogo, SQLite, cache, Blender, `.fantome` | decidir o que medir |
| `dominio/` | pose, movimento, malha, cor, estatística | ler arquivo, abrir banco, `print`, `sys.exit` |
| `nucleo/` | formatos binários e laços pesados | conhecer projeto ou pedido |

## Regras

- O domínio recebe dados e devolve dados. Falha é exceção, e só a interface encerra o processo.
- Toda medida tem um teste com resposta conhecida.
- Cache é identificado pelo conteúdo das entradas e do código que calcula.
- Resposta de comando: resumo curto, avisos, próximo passo e caminho do resultado completo.
- Leitores dos formatos são nossos. Biblioteca externa só em teste, para conferência.

## Passagem para Rust

1. Só depois de a fórmula em Python estar corrigida e conferida.
2. Escolha pelo perfil de tempo, não por impressão.
3. Portar sem mudar o algoritmo. Melhoria de método é outra mudança, com seus testes.
4. A versão Python vira gabarito: mesmas peças reais, mesma resposta dentro de tolerância declarada, mesmos rankings.
5. Sem ganho medido no comando inteiro, a mudança não entra.

A busca de atravessamentos já passou: a grade do corpo é montada uma vez (`contato::Grade`), e a etapa de animação de uma skin caiu de 116 para 75 s com os `.anm` idênticos byte a byte (24/12/2026).

As violações que restam estão em `testes/arquitetura_excecoes.json`, e a lista só encolhe: `--gravar` recusa acréscimo. As etapas das skins importam `forja.<módulo>`, então mudar um módulo de lugar pede manter o caminho antigo.

## Módulos por função

Os principais. A camada de todos está em `testes/teste_arquitetura.py`, que confere o contrato:

| Módulo | Camada | Função |
|---|---|---|
| `ficha` | casos | os números do clipe original que um movimento novo respeita |
| `ver`, `ver_folha` | casos | uma volta do ciclo: gerar um clipe, desenhar, guardar |
| `medida_clipe` | casos | medir o clipe novo contra o original: cópia, estalo, corpo, alcance, arma, pé |
| `construcao` | casos | rodar as etapas |
| `varredura` | casos | medir todo quadro de todo clipe que o jogo toca e julgar contra o original e a faixa da Riot |
| `impacto` | casos | dizer o que um osso, uma submalha ou um clipe alcança antes da edição, e medir o que a construção mudou |
| `base.varredura` | casos | a mesma conta nas skins da Riot, de onde sai a faixa |
| `visor_modelo`, `visor_vivo`, `visor_efeito` | casos | malha para o navegador, prévia do projeto em edição, prévia de efeito |
| `acompanhamento` | casos | rodar etapas confiáveis numa cópia e publicar a prévia. Só a linha de comando o inicia |
| `visor_mudancas` | casos | o que mudou num projeto entre duas consultas. `visor_vivo` segue dono da revisão e da trava |
| `visor_projecao` | casos | câmera ortográfica da prévia e do desenho, que saiu de `visor_render` |
| `visor_catalogo` | casos | ficha de cada skin, o que ela toca e o clipe de cada nome |
| `visor_http` | interface | transporte: só esta máquina, cabeçalhos e erro. As rotas ficam em `visor` |
| `visor_exportacao` | interface | montar a página que abre sem servidor |
| `visor_cache` | adaptadores | respostas em memória, filas e JSON, sem saber de HTTP |
| `transformacoes` | nucleo | translação, rotação e escala em matriz e quaternion, só com `numpy`. Fica em Python, abaixo de `formatos` e `esqueleto` |
| `base.regua_cor` | domínio | a conta da régua de cor, usada por `base.cor` e pela tabela |
| `base.colorimetria` | adaptadores | lê a faixa gravada e imprime a tabela. Os nomes antigos continuam válidos |

Na página, `app.js` junta as partes, cada uma no seu arquivo:

| Arquivo | Função |
|---|---|
| `relogio.js` | onde o tempo está e o único `requestAnimationFrame`, sem DOM |
| `cenas.js` | pedir, conferir, guardar e completar as cenas, sem conhecer painéis |
| `palco.js` | pintar o palco em canvas 2D, só com o que recebe |
| `metricas.js` | texto dos valores, séries comparáveis, régua, curvas e diagrama de fase, no canvas que recebe |
| `enquadramento.js` | contas de enquadramento, sem DOM |
| `modelo.js`, `modelo.wasm` | desenhar a malha |
| `ligacoes.js`, `distorcao.js`, `comparar.js`, `vivo.js` | ligações, distorção, comparação e `Ao vivo` |

**Prévia antes de construir.** `acompanhamento` publica um lote por `Projeto.publicar_previa`. `limpar_previa` o retira e `arquivos_previa` o entrega a quem só lê. O lote fica em `trabalho/previa-viva`, aparece por cima do pacote só no visor e não entra em estado nem entrega. Código de etapa roda apenas nesse processo, nunca no servidor. Ele não é isolado do sistema, e a falta de rede é uma convenção (`FORJA_SEM_REDE`), não um bloqueio.

**Referências de arquitetura consultadas.** São inspiração de organização. Nenhum código nem dependência delas entrou.

| Referência | Ideia | O que entrou aqui |
|---|---|---|
| [LTK Forge](https://github.com/LeagueToolkit/ltk-forge) | separar por função de edição | os módulos acima, um por função |
| [glTF Sample Renderer](https://github.com/KhronosGroup/glTF-Sample-Renderer) | motor isolado, reutilizado por visor e testes | `modelo.js` e `modelo.wasm` servem à página, à página exportada com `--com-malha` e aos testes em Node |
| [editor do three.js](https://github.com/mrdoob/three.js/blob/dev/editor/index.html) | viewport, player e sinais | palco e reprodução seguem em `app.js`. Não há barramento de sinais: as partes são chamadas direto |

**Falta.**

- `visor.py` e `app.js` ainda concentram as rotas e a ligação das partes.
- Os 3 ciclos de importação: os `base.efeitos_*`; `decisao.fase_visual` e `decisao.local` com `referencias`; `inspecao`–`previa_vfx`–`regua_vfx`.
- As 6 subidas de camada: 4 de `decisao.sinais`, 1 de `escultura`, 1 de `referencias.prancha`.
- As 12 leituras de arquivo, impressões e saídas no domínio: `decisao.sinais`, `decisao.intencao`, `escultura` e `base.dicionario`.

## Compatibilidade

- `estudo.nomes_bin()` oferece um `Mapping` somente para leitura. A consulta por chave é indexada. Iterar ou contar percorre as linhas. Sem permissão de escrita e sem índice válido, a tabela fica em memória.
- Um comando mantém a primeira leitura dos dicionários até o processo terminar. Depois de trocar arquivos, abra outro processo. Na abertura, a assinatura verifica tamanho, data de modificação, data de mudança de metadados e inode. Isso detecta substituições locais mesmo com tamanho e data de modificação preservados. Evitamos reler todos os textos a cada comando. Sistemas que preservem todos esses atributos podem exigir a remoção do índice.
- `estudo.folhas` e `estudo.arquivo_do` continuam disponíveis por importação. Para substituir o leitor dentro de `folhas` em testes, aplique o patch em `forja.grafo.arquivo_do`, onde a função procura o nome.
- O corpo reserva até 32 MiB para os buffers de vértices, normais e células em cache, divididos pelos volumes. Quadros que excedem a cota usam uma grade temporária por consulta. Ler ou substituir `Corpo.g` desativa o cache desse corpo porque a lista e seus arrays podem mudar.
