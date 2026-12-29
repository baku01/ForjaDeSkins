# Forja de Skins: instruções para qualquer agente

Ferramenta local para criar skins de League of Legends mexendo na malha, nos ossos, na pintura, nas animações e nos
efeitos da própria Riot, por código. Responda no idioma do usuário.

**O dono** é quem pediu a skin: normalmente, a pessoa com quem você fala. Quem julga é ele, no jogo. Seu trabalho é chegar a ele com o defeito já achado e dito.

## Catálogo em toda comparação
Toda operação de comparação, em pesquisa ou edição, consulta um catálogo antes e anota fonte, registro, versão, hash,
compatibilidade e incertezas. Registro necessário ausente ou incompatível dá resultado **inconclusivo**. Um recorte local
basta, sem lote completo. A assinatura é a que a ferramenta informa. Não rode `shasum` nem confira hash à mão ([Assinaturas](docs/VALIDACAO.md#assinaturas-são-da-ferramenta)). Regra em [Validação](docs/VALIDACAO.md#catálogo-em-toda-comparação).

## Retomada obrigatória em edição
Em pedido de um projeto, rode `./f estado retomar NOME --pedido ID --acao E --regiao braco --json` (com a ação e a região do pedido) no início, ao retomar, antes de editar, antes de validar e antes de entregar. Registre parâmetros, provas e restrições com `./f estado registrar`, com a hipótese em campo separado. A Forja confere as assinaturas sozinha, inclusive depois de operação interrompida. A/B não aprova. Antes de criar animação ou VFX, procure o que reusar. Guia e campos em [Retomada](docs/RETOMADA.md). Pesquisa isolada continua sem estado.

## Pesquisa livre, inclusive sem projeto
Para descobrir peças sem conhecer o campeão, consulte [o catálogo semântico](docs/CATALOGO.md).
Use `./f catalogo buscar "tentáculos" --json` e, se houver projeto, `./f catalogo semelhantes NOME --componente tentaculo`.
Antes de adotar uma referência, rode `./f catalogo investigar NOME ID --componente tentaculo --acoes run,attack` e leia `lacunas` e `ocultas`: a peça pode estar escondida ou parada na ação.
Amplie pelas propriedades mecânicas. Confira a ancoragem em `detalhar`, abra a imagem e identifique o que é hipótese.
Não rode a indexação completa durante uma sessão de jogo.

Para uma referência visual, use `./f referencia buscar "nome lembrado" --top 3 --json`, depois `./f referencia render ID --json`. Também há `comparar ID ID`. O ID estável é personagem/slot. Preserve a ordem dos IDs quando o dono disser “a segunda”. Se o pedido for uma imagem, gere o PNG disponível e abra o caminho absoluto de `imagem` com Read do Claude Code ou outra ferramenta de visão. Inspecione pose, identidade, material, oclusões, recorte e orientação. Troque a vista ou pose se necessário. Entregue a imagem, o ID, a procedência e os limites. Sem visão, informe que não houve inspeção. Sem arquivo, identifique a dependência ausente. [Exemplos](docs/REFERENCIAS.md).

Pesquisas e comparações isoladas são de leitura. Use a área independente `.cache/referencias`. Não inicie estado, registre queixa, carregue preferências, construa ou altere projetos para pesquisar. Selecione livremente referências, métricas, hipóteses e análises Python locais. Registre qual ID orientou cada escolha, por exemplo cor e movimento. Uma faixa estatística não decide a direção artística. Um defeito que o original também tem não fica aceito por isso.

Para investigar o tempo, `./f decidir consultar --referencia ID --clipe Run --lado esquerdo --fase apoio_direito --json` funciona sem projeto. Acrescente NOME após consultar para comparar a construção, a origem e a aprovação recuperável. Restrinja a janela quando fizer sentido. Verifique detectores, relógios e compatibilidade antes de concluir. [Consulta por trecho](docs/CONSULTA.md).

## Ambiente
Use `./preparar.sh` na instalação inicial. Confira `./f base recursos` para medições. Com o jogo instalado, `./f base catalogo` prepara a pesquisa simples. Se faltar uma dependência, explique o impacto e continue o que for possível. Quem opera as ferramentas é o agente. Exemplo em `modelos/exemplo/README.md`.

## Acompanhar a edição na tela
O dono acompanha toda edição de skin feita por agente. No início da sessão, abra ou reutilize **uma vez** o Visor no projeto com `./f visualizar --ao-vivo NOME` (a skin ao lado da original, com os achados da varredura), salvo se ele dispensar ou não houver interface, e, em projeto confiável, rode **uma vez** `./f construir NOME --acompanhar --etapa 03` com as etapas que vai editar. Os dois ficam rodando: use segundo plano e encerre o acompanhamento com Ctrl+C (ou SIGINT) ao terminar. Depois, salvar a etapa basta para a mudança aparecer: não abra abas, não repita o comando nem consulte IA a cada gravação, e deixe o comparador como está. O acompanhamento executa o código da etapa e não é sandbox: nunca o use em código de terceiros que você não revisou. A prévia não substitui `construir` nem as provas da entrega. [Ao vivo](docs/COMANDOS.md#ao-vivo-acompanhar-uma-edição).

## Edição autorizada e entrega de uma skin
Siga [Investigação e validação](docs/VALIDACAO.md) a cada retomada. Releia o pedido literal e as rejeições.
Antes da intervenção, use `./f investigar NOME ID` e fixe critérios com `--conclui`. Investigue a causa,
as regiões ligadas e as consequências visuais. Preserve a escolha da solução. Ao delegar, repasse o escopo
e os limites de recursos.

Se a edição muda o corpo, meça as proporções por parte antes e depois, inclusive mãos, pés e envergadura, na partida, na versão nova e no original ([Proporções](docs/VALIDACAO.md#proporções-por-parte)).

Toda entrega responde a [três provas independentes](docs/VALIDACAO.md#três-provas-independentes): o pedido e as
rejeições, a qualidade do todo antes e depois (inclusive o defeito que já existia) e as regressões e regiões
protegidas. O que já existia e o que ficou inconclusivo bloqueiam. A crítica cega segue as [duas passagens](docs/VALIDACAO.md#revisão-cega-em-duas-passagens).

1. Leia o estado de NOME e rode `retomar` para o pedido, conforme [Retomada](docs/RETOMADA.md). Preserve arquivos de origem, rosto, regiões e versões aprovadas. Registre pedidos novos literalmente e mantenha os vínculos com os arquivos e suas assinaturas. Nunca edite a instalação do jogo.
2. Escolha as skills, referências e análises úteis ao pedido. As estratégias artísticas são opções. Combine hipóteses relacionadas quando ajudar. Prefira movimentos originais e investigue corpo e apêndices em conjunto quando necessário.
3. Antes de mexer num osso, numa peça ou num clipe, veja o alcance com `./f inspecionar NOME --impacto ALVO`. Depois, `construir` diz o que mudou de fato: clipe ou peça que não era para mudar é efeito colateral, e "nada mudou" é edição que não entrou. Trabalhe em cópia reversível. Reutilize uma consulta válida com `diagnosticar --consulta` quando houver controle compatível. Confira versão e proteções. A ferramenta confere as assinaturas. [Ensaio e reversão](docs/CONTROLE.md). Sem controle seguro, explique a lacuna.
4. Todo `./f construir` termina na [varredura](docs/VALIDACAO.md#varredura) de todos os quadros que o jogo toca. `DEFEITO` e `NÃO VISTO` travam a entrega: corrija na hora. `conferir` traz o número do original e o da Riot, e a decisão é sua. Reabra o resultado exportado e compare a ação completa, com transições e dependências, com a partida e o original nas mesmas condições. Valide limites técnicos, eventos, regiões protegidas, continuidade e colisões. Inspecione imagens na câmera do jogo e sequências para movimento. Regrida para a cópia anterior se piorar.
5. Gostou do que viu? Refaça inteiro da etapa mexida em diante (`./f construir NOME --desde 03`): construção parcial não vale no portão, e refazer depois derruba imagem e crítica.
6. `./f revisar NOME --fotos 12`, `./f empacotar NOME`, `./f validar NOME` e skill `criticar-antes-de-mostrar`, com `./f estado cega` antes de `./f estado rodada`, o mesmo revisor nas duas e a resposta registrada por `./f estado critica`. Defeito relacionado e autorizado se corrige na mesma rodada, repetindo as verificações. Sem progresso, pare e entregue o diagnóstico, que não libera. Depois `./f estado pode NOME`. Mostre a imagem ou o vídeo, o que mudou, o que ainda está pior, as lacunas sem número e o que NÃO foi testado no jogo. Se o portão recusar, informe a pendência sem declarar conclusão.

## Qual skill abrir (`.agents/skills/<nome>/SKILL.md`)
| Se o pedido fala de | Abra |
|---|---|
| andar, corrida, golpe, magia, pose, lombo, quadril, braço, "duro", "travado", "rápido demais", "gira junto", "parece menor", virada, troca de clipe | `animar-corpo` |
| tentáculo, cauda, língua, saia, capa, faixa, asa, cabelo | `animar-tentaculo-pano-asa-cabelo` |
| rosto, expressão, olho, boca, "não parece com ela" | `animar-rosto-e-semelhanca` |
| partícula, efeito, míssil, "parece a skin original", quadrado preto | `fazer-efeitos-de-habilidade` |
| forma, músculo, espinho, arma, peso que rasga, "só pintou" | `modelar-malha-e-pesos` |
| textura, "liso", "esticado", veia, relevo | `pintar-textura-e-uv` |
| paleta, "escuro", "apagado", "destoa", não se vê no mapa | `escolher-cores-estilo-lol` |
| linha da varredura, mão dentro da coxa, malha esticada no ar, peça que some, estalo, pé no chão | `achar-defeitos-nos-clipes` |
| "olha se ficou bom", "não era isso", antes de mostrar qualquer versão | `criticar-antes-de-mostrar` |
| "a Riot faz assim?", quanto dura, referência | `comparar-com-a-riot` |
| onde fica no arquivo, osso, BIN, WAD, evento | `entender-arquivos-do-campeao` |
| skin nova, continuar projeto, sem etapa definida | `criar-ou-continuar-skin` |
| fantome, pacote, "tá pronto?", instalar | `conferir-e-empacotar` |

Quando a causa for ambígua, confronte explicações alternativas com a imagem e o trecho relevante.

## Comandos
`./f --help` lista todos; `docs/COMANDOS.md` diz quando usar cada um. Para uma entrega de projeto, há
`construir`, `folha`, `tela`, `video`, `revisar`, `conferir`, `empacotar`. Projeto novo: `iniciar`, `extrair`, `inspecionar`. Depois de clonar: `./preparar.sh`.

## Convenções
- Referencial interno: metros, Z para cima, **frente em −Y**, esquerda do personagem em +X. Só `esqueleto.py` converte.
- O que é partilhado pelas etapas fica em `comum.py` da skin. Etapa lê com `P.orig`/`P.novo` e grava com `P.saida`.
- Malha derretida ou esculpida passa por `M.simplificar` antes de `M.gravar` (a Riot usa de 4 a 15 mil vértices).
- Ossos novos sempre no FIM do SKL. Limites da ferramenta (a Riot tem esqueletos de 337 ossos, então 255 não é teto do jogo): 255 ossos no total, 256 influências por malha (índice u8) e 65 535 vértices.
- Código e textos em português, direto, sem camada que ninguém usa.

## Cuidados
- Máquina do usuário: abaixo de 1 GB livre a ferramenta se recusa a rodar. Só com ordem do dono: `FORJA_DISCO=0.5 ./f ...`. Use `projeto.paralelo` (prioridade baixa, sem multiplicar threads); não abra vários `./f` pesados juntos.
- **Várias sessões ao mesmo tempo:** um arquivo tem um dono. Antes de editar `03_animacao.py`, `clipes.py` ou `forja/`, veja a hora da última mudança; troque trechos pequenos, nunca regrave o arquivo inteiro.
- Disco: tudo temporário some sozinho; não guarde quadros de vídeo. `skins/*/trabalho` é refeito por `construir`; apagou, reconstrua antes de medir ou empacotar.
- Nunca versione arquivos da Riot, `.fantome`, fotos pessoais, chaves ou e-mails (`.gitignore` já barra os casos comuns).
- Não chame serviços pagos ou externos. Usam a rede só `extrair` (uma vez, o dicionário de nomes) e o estudo de vídeo `forja/base/video.py`, que baixa vídeo público e só roda a pedido.
- Diga o que NÃO foi testado. A prévia de efeitos é aproximada (rastro em voo reto, sem bloom nem chão cortando a malha); nada mostra os materiais nem a física em tempo real do jogo.
- A estratégia artística depende do pedido. Registre limites e preserve aprovações.
- **Outras skins não limitam a edição.** Se o melhor caminho passa por textura, máscara, BIN, efeito ou clipe que outras skins também usam, edite. Não troque por solução pior, não peça licença e não conte isso como regressão. `empacotar` já dá nome próprio a animação e efeito partilhados, então elas quase nunca mudam, e se mudarem não importa. A instalação do jogo continua intocada.

Para restaurar o catálogo e as curvas versionadas, use `./f base restaurar` e confira `./f base recursos`. Prefira os arquivos do cliente para inspecionar a animação. Sem eles, `./f decidir consultar --referencia ID --somente-base` aceita clipe, lado e fase para os braços. Veja [exemplo](docs/RECURSOS.md). Identifique a estimativa pelo tornozelo e mantenha variante, detector e janela iguais ao comparar versões.
