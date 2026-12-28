# Arquitetura da Forja

Monólito modular em camadas, com interface para agentes por cima. Python orquestra e calcula; Rust (`nucleo/`) lê formatos e faz as contas pesadas. Decidida em 24/12/2026. A migração está em andamento (ver "Ordem da migração").

## Camadas

Cada camada só importa as de baixo.

| Camada | O que fica | O que não pode |
|---|---|---|
| `interface/` | linha de comando, texto e JSON de resposta | calcular |
| `casos/` | construir, investigar, validar, catálogo: um fluxo por módulo | montar texto de tela |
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

Perfil inicial (12 extrações do catálogo, 2,3 s): `_movimento` 49%, `_geometria` 16%, `nomes_bin` 15% (já resolvido), `componentes` 11%.

Construção do `zed_simbiose` (24/12/2026): a etapa de animação é quase todo o tempo (textura 5 s; animação cerca de 115 s com a máquina carregada), e nela o que pesa é a correção de atravessamentos. O desperdício saiu sem mudar o método: a grade de busca do corpo é montada uma vez por corpo (`contato::Grade`), e determinante e pose só são calculados para os ossos usados. Alternando antes e depois na mesma máquina: 118 e 114 s contra 74 e 76 s, com os 180 `.anm` idênticos byte a byte. Falta perfilar `validar` e `revisar`. Próximos candidatos: `pintura.dilatar` (1,6 s dos 5 s da textura) e o que sobrou em `contato.afastar` e `medir`.

## Ordem da migração

1. **Feito:** nomes dos hashes em índice SQLite (`forja/nomes.py`): de 0,2 s para 0,04 s por processo, com a mesma resposta nas 443 mil chaves. As respostas do catálogo foram medidas (4 a 9 KB) e ficaram como estão: cortar mais tiraria evidência.
2. **Feito:** contrato em `testes/teste_arquitetura.py`, sem dependência nova, com as violações atuais em `testes/arquitetura_excecoes.json`. A lista só pode encolher. A camada de cada módulo é declarada no próprio teste enquanto ele não muda de pasta.
3. **Feito:** o ciclo de 13 módulos saiu. As contas puras foram para `forja/anatomia.py` (quem é cada osso) e `forja/medidas.py` (qualidade, cadeias, esticamento), sem mudar fórmula: 565.787 valores iguais em clipes reais de seis campeões. Os nomes antigos continuam válidos.
4. **Falta:** mover para as pastas novas. As etapas de cada skin importam `forja.<módulo>`, então o caminho antigo precisa continuar valendo. Fazer depois de um commit, em passos pequenos.
5. **Começou:** portar os cálculos pesados. Feita a busca de atravessamentos (ver o perfil acima).

O grupo que passava por `cli` e pela decisão também saiu: construir foi para `forja/construcao.py` e as assinaturas de partida para `forja/decisao/procedencia.py`. Depois, os ciclos `esqueleto`–`formatos` e `base.colorimetria`–`base.cor` saíram (ver "Divisão por função"). Restam 5 grupos de importação circular, 9 importações que sobem de camada e 12 ocorrências de efeitos de fora no domínio. Cada repetição ocupa uma linha de exceção. Com lista existente, `--gravar` recusa qualquer acréscimo, mesmo quando outra exceção desaparece.

## Divisão por função (26/12/2026)

O monólito continua um só, sem dependência nova. O que cresceu junto foi separado pela função que cumpre, cada módulo na camada que o contrato confere:

| Módulo | Camada | Função |
|---|---|---|
| `construcao` | casos | rodar as etapas, para a linha de comando e para a decisão |
| `decisao.procedencia` | casos | de que arquivos uma decisão partiu |
| `varredura` | casos | medir todo quadro de todo clipe que o jogo toca e julgar contra o original e a faixa da Riot |
| `impacto` | casos | dizer o que um osso, uma submalha ou um clipe alcança antes da edição, e medir o que a construção mudou |
| `base.varredura` | casos | a mesma conta nas skins da Riot, de onde sai a faixa |
| `catalogo_recursos`, `catalogo_disponibilidade` | casos | recursos citados e órfãos, cobertura do acervo. `catalogo_integral` segue dono da sessão |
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

**Prévia antes de construir.** `acompanhamento` publica um lote por `Projeto.publicar_previa`. `limpar_previa` o retira e `arquivos_previa` o entrega a quem só lê. O lote fica em `trabalho/previa-viva`, aparece por cima do pacote só no visor e não entra em estado, portão nem entrega. Código de etapa roda apenas nesse processo, nunca no servidor. Ele não é isolado do sistema, e a falta de rede é uma convenção (`FORJA_SEM_REDE`), não um bloqueio.

**Caminho dos dados de proporção.** Hoje há duas fontes, as duas tiradas do esqueleto. O índice de forma (`acervo_forma`) guarda, por skin, as distâncias entre marcos em cm no repouso, sem `skinScale`, com lacunas. A tabela `corpos` da base, escrita por `decisao.sinais`, guarda um corpo por campeão em fração da altura. Nela `ombros` é a distância entre cotovelos. O acervo também lê a caixa e a silhueta da malha visível, mas não mede mão, pé nem envergadura. A validação universal por parte fica em três módulos: `proporcoes` mede SKL e SKN em bytes, `acervo_proporcoes` indexa as skins e compara, e `validacao_proporcoes` leva o projeto a essa comparação. As análises e o vínculo com cada skin ficam em `idx.prop_analises` e `idx.prop_slots`, no SQLite de índice que o acervo já usa. `lol.sqlite` continua somente leitura, não há um banco separado, e as consultas só leem. A regra está em [Validação](VALIDACAO.md#proporções-por-parte).

**Referências de arquitetura consultadas.** São inspiração de organização. Nenhum código nem dependência delas entrou.

| Referência | Ideia | O que entrou aqui |
|---|---|---|
| [LTK Forge](https://github.com/LeagueToolkit/ltk-forge) | separar por função de edição | os módulos acima, um por função |
| [glTF Sample Renderer](https://github.com/KhronosGroup/glTF-Sample-Renderer) | motor isolado, reutilizado por visor e testes | `modelo.js` e `modelo.wasm` servem à página, à página exportada com `--com-malha` e aos testes em Node |
| [editor do three.js](https://github.com/mrdoob/three.js/blob/dev/editor/index.html) | viewport, player e sinais | palco e reprodução seguem em `app.js`. Não há barramento de sinais: as partes são chamadas direto |

**Falta.**

- `visor.py` e `app.js` ainda concentram as rotas e a ligação das partes.
- Os ciclos: os três relatórios `base.efeitos_*`, `catalogo`–`catalogo_investigacao`, a decisão com `referencias`, `estado`–`portao` e `inspecao`–`previa_vfx`–`regua_vfx`.
- As subidas de camada, a maior parte de `decisao.sinais`, `decisao.sequencias` e `decisao.ajuste`.
- A leitura de arquivo e a impressão no domínio: `decisao.sinais`, `decisao.intencao`, `escultura` e `base.dicionario`.

## Compatibilidade

- Na divisão de 26/12, fontes de cálculo mudaram de arquivo (`transformacoes`, `base.regua_cor`, `visor_projecao` e os demais). Revalide os derivados locais que dependem delas antes de usá-los como prova. Não há garantia de que uma cache ou um registro anterior continue valendo.

- `estudo.nomes_bin()` oferece um `Mapping` somente para leitura. A consulta por chave é indexada. Iterar ou contar percorre as linhas. Sem permissão de escrita e sem índice válido, a tabela fica em memória.
- Um comando mantém a primeira leitura dos dicionários até o processo terminar. Depois de trocar arquivos, abra outro processo. Na abertura, a assinatura verifica tamanho, data de modificação, data de mudança de metadados e inode. Isso detecta substituições locais mesmo com tamanho e data de modificação preservados. Evitamos reler todos os textos a cada comando. Sistemas que preservem todos esses atributos podem exigir a remoção do índice.
- `estudo.folhas` e `estudo.arquivo_do` continuam disponíveis por importação. Para substituir o leitor dentro de `folhas` em testes, aplique o patch em `forja.grafo.arquivo_do`, onde a função procura o nome.
- A cinemática usa o mesmo reconhecimento de ossos de `medidas.qualidade`. A versão 5 passou a medir os oito clipes de Vel’Koz do gabarito. A versão 6 calcula o arco também a partir de 260 quadros e registra em `nao_medidos` as trilhas aditivas sem base, as poses com ossos coincidentes e os deslocamentos da raiz acima de uma altura corporal por quadro. O corte é uma heurística para evitar que teletransportes entrem nas medidas. Padrões novos guardam a versão e a contagem de extrações por versão. Dados antigos continuam legíveis com aviso.
- O corpo reserva até 32 MiB para os buffers de vértices, normais e células em cache, divididos pelos volumes. Quadros que excedem a cota usam uma grade temporária por consulta. Ler ou substituir `Corpo.g` desativa o cache desse corpo porque a lista e seus arrays podem mudar.
