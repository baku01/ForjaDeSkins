# Comandos do `./f`: quando usar cada um

`./f --help` lista as opções. Aqui está para que servem. Um pesado por vez.

Comandos que comparam com a Riot [consultam o catálogo](VALIDACAO.md#o-que-a-cli-consulta-e-recusa) antes e recusam sem registro.

| Comando | Para quê |
|---|---|
| `./f catalogo buscar "apêndices" --comportamento ondulacao` | [descobrir peças, métodos e limites](CATALOGO.md) |
| `./f catalogo buscar apendices --ranking novo --objetivo proporcao --json` | [ranking opt-in por perspectiva](CATALOGO.md#perspectiva-de-busca-e-ranking). Sem `--ranking novo` a ordem é a atual |
| `./f acervo inventariar --json` | [inventário integral e lacunas](CATALOGO.md#usar-o-acervo). [Rodada real](CATALOGO.md#rodada-real-de-24122026) |
| `./f acervo cobertura zed/13 --json` | situação de cada domínio por slot. Coberto não quer dizer propriedade completa |
| `./f acervo cobertura --todos --matriz --json` | matriz completa com a disponibilidade por propriedade |
| `./f acervo indexar --todos --repetir-falhas --bloco 24 --piso-gb 4 --teto-gb 3 --json` | retomar o lote e repetir o que falhou. Fora de sessão de jogo |
| `./f acervo indexar zed/13 --dominios forma,vfx` | medir slots no índice da cache. Retoma o que faltou |
| `./f acervo ficha zed/13 --json` | o que o acervo sabe de um slot |
| `./f acervo comparar zed/13 sylas/0 --json` | comparar dois slots, sempre situados no catálogo |
| `./f acervo impacto sylas/0 --json` | o que mais usa o mesmo alvo |
| `./f acervo consultar zed/13 "braço esquerdo mais longo na corrida" --json` | [pedido em português com evidências e lacunas](CATALOGO.md#consulta-de-um-braço) |
| `./f catalogo detalhar sylas/46 --componente L_WhipA --acao run` | abrir hierarquia, pesos e movimento |
| `./f catalogo semelhantes NOME --componente tentaculo` | pesquisar pela estrutura, movimento ou cor de uma peça do projeto |
| `./f catalogo investigar NOME --componente tentaculo --acoes idle,run,attack` | comparar a mesma peça por ação e ver onde cada referência está oculta ou imóvel |
| `./f referencia buscar "Dizimador de Galáxia" --json` | [Catálogo, tradução e render sem projeto](REFERENCIAS.md) |
| `./f referencia render zed/13 --vistas frente,costas,perfil,3q,jogo --json` | abra o PNG com Read e confira em que pose e material foi desenhado |
| `./f referencia comparar rakan/5 janna/67 morgana/80 --vistas costas,jogo --json` | prancha de escala comum |
| `./f decidir consultar --referencia zed/13 --clipe Run --lado esquerdo --fase apoio_direito --json` | compare a referência com vizinhos, ou acrescente NOME após consultar para incluir o projeto |
| `./f base recursos` | [Cobertura local e extração de curvas](RECURSOS.md) |
| `./f decidir --help` | [Diagnóstico, edição em cópias e preferências](DECISAO.md) |
| `./preparar.sh` | depois de clonar: ambiente, núcleo Rust, provas rápidas |
| `./f diagnostico` | jogo, Blender, disco |
| `./f iniciar NOME --campeao annie --skin 0` | cria o projeto e o `estado.json` dele. Registre em seguida a fala do dono com `./f estado pedido NOME ID "fala"` |
| `./f extrair NOME` | copia do jogo (nunca altera o jogo) tudo o que esta skin usa, inclusive as animações de outra pasta e os efeitos dos BINs ligados, com as texturas deles, e completa o `skin.toml` |
| `./f inspecionar NOME [--ossos --eventos --uv]` | o que existe |
| `./f inspecionar NOME --impacto ALVO` | antes de editar um osso, uma submalha ou um clipe: o que ele puxa, onde a malha estica ou abre, em que clipes e efeitos aparece, que corpo tem o mesmo, onde o projeto já mexe nele e que arquivos mudam. Aceita vários |
| `./f estrutura NOME` | comparar topologia, pesos, ossos, movimento observado e grafo |
| `./f funcional NOME run --regiao pernas --tudo` | examinar a cadeia e as regiões ligadas nos dois lados |
| `./f investigar NOME ID` | [guardar o ponto de partida e definir critérios antes da edição](VALIDACAO.md) |
| `./f validar NOME` | conferir cobertura, regressões, critérios, integridade e pacote |
| `./f investigar NOME --renova` | [refazer as contas de todos os pedidos quando a ferramenta muda](VALIDACAO.md#antes-da-edição), sem reescrever nenhuma conclusão |
| `./f investigar NOME --aceita "run:bracos.cotovelo_eixo_l" --porque "..."` | [explicar uma piora ou um arquivo que mudou de propósito](VALIDACAO.md#três-provas-independentes), várias com o mesmo motivo no mesmo comando |
| `./f investigar NOME ID --exagero giro:run --ate 110 --referencia zed/13 --fala "..."` | [exagero que o dono pediu, com teto e referência](VALIDACAO.md#exagero-pedido-e-defesa) |
| `./f estado cega NOME [CEGA.json]` | 1ª passagem, sem a queixa. Sem arquivo imprime o material, com arquivo registra |
| `./f estado rodada NOME` | 2ª passagem, com as falas, provas e leituras pedidas, para o mesmo revisor |
| `./f estado critica NOME CRITICA.json` | registrar a resposta informada |
| `./f construir NOME [--etapa 03] [--desde 03] [--rascunho]` | roda as etapas: todas, só uma, ou de uma em diante. Antes, traz do jogo a animação que a skin toca e o projeto não tem. Depois, diz que peças e clipes mudaram, em que osso e quanto, e os defeitos da [varredura](VALIDACAO.md#varredura), com o que surgiu ou piorou. Com `--rascunho`, nada disso |
| `./f folha NOME run:0,8 --vistas frente,jogo [--foco Head]` | imagem com quadros; `--contra --vistas todas` põe a Riot em cima, em todos os ângulos; `run@-90` prova a virada |
| `./f video NOME idle1 run` | original e novo lado a lado; `--lento 3` câmera lenta; `--emenda idle1:0-20 run_in run:0-40 run@90:0-27` toca em sequência, com a mistura do grafo |
| `./f revisar NOME --fotos 12` | a [varredura](VALIDACAO.md#varredura) com a lista inteira, e foto dos piores ao lado do original (`revisao.png`). Sem nome de clipe, também cada estado das peças pelos quatro lados do tronco (`aparencias.png`). ABRA as duas. Com nomes de clipe, só o que aparece neles. `--exigir` falha se sobrar defeito ou clipe não visto |
| `./f rosto NOME --fotos 12` | boca, olhos e queixo em todos os clipes |
| `./f movimento NOME [clipes]` | quanto se mexe e quantas poses distintas, contra a Riot: silhueta parada aparece aqui |
| `./f qualidade NOME [clipes]` | o movimento é BOM? corpo x tentáculos, estalo, suavidade, arcos, sobreposição, pé: nota contra a Riot (`--provar` testa a própria nota) |
| `./f estudo medir\|fora\|comparar NOME` | o clipe contra TODAS as animações da Riot da mesma categoria: faixa, conjunto, curva no tempo e trocas (`transicoes`) |
| `./f tela NOME run:0,4,8 --versoes 1.5=PASTA nova` | o que se VÊ na câmera do jogo, com quadro e tempo em cada foto; a versão pode ser um `.fantome`; `--video --lento 3` sincroniza versões; `--medir` contra 170 campeões. **Julgue por aqui primeiro** |
| `./f arcos NOME [clipes]` | tronco, mãos, coxas, joelhos, pés e quadril: arco, velocidade e tranco contra a Riot, por categoria: "está suave?"; `--pes x.png` desenha o caminho, a altura e a sola de cada pé |
| `./f dorso NOME [clipes] --quadros` | a curva das costas por quadro: bacia, peito e o ARCO entre eles, contra a Riot. "Tronco duro" aparece aqui, não na linha quadril–pescoço |
| `./f trajeto NOME [clipes]` | onde quadril, cabeça, mãos, joelhos e pés começam, passam e acabam, em cm, contra a Riot |
| `./f pernas NOME [clipes]` | joelho, altura do quadril, passada e pés no ar, contra a Riot |
| `./f chao NOME [clipes]` | mão, pé ou tentáculo que passa do chão |
| `./f deforma NOME [clipes]` | esticar e achatar de propósito: tamanho de cada membro por quadro, contra o repouso e a Riot |
| `./f ritmo NOME` | antecipação, batida, pose segurada, corrida e olhar, contra o original e a Riot |
| `./f inventario NOME [--contra]` | como a skin e cada efeito são construídos, camada por camada; o que ainda é da Riot; régua de 24 skins |
| `./f vfx NOME Q_tar E_cas` | prévia de efeitos: original em cima, novo embaixo, e quem ficou menos legível; `--medir`: parece matéria ou novelo de arame? |
| `./f cena NOME spell1_0:0,3,6,8 --contra` | corpo + efeitos do clipe + míssil (`--mais`) na câmera do jogo: de onde o efeito nasce |
| `./f estado situacao\|pedido\|prova\|cega\|rodada\|critica\|contesta\|pode\|veredito NOME` | o que o dono pediu, aprovou e rejeitou, e se já pode mostrar a ele |
| `./f estilo NOME --pose idle1:0` | valor, saturação, ruído e foco contra campeões da Riot |
| `./f conferir`, `colisao`, `esticamento`, `testar` | medidas e provas. `conferir` e `colisao` consultam o catálogo antes |
| `./f base relatorio NOME --contra riot:NOME` | relatório em HTML: cada medida contra o original e contra 173 campeões, trocas, viradas, curvas. **Estar na faixa não quer dizer bom** (`base/PERCEPCAO.md`) |
| `./f base [estado\|tudo\|medida\|ver\|quadros\|sql]` | base de conhecimento: 28 mil animações da Riot medidas; `ver garen Run:0,4,8` mostra os quadros; índice em `base/README.md` |
| `./f blender --script x.py --foto y.png` | Blender sem interface e sem MCP |
| `./f empacotar NOME` | `.fantome` conferido byte a byte. Animação e efeito que outras skins também usam vão com nome próprio, para não mudá-las. Consulta o catálogo antes |

## Recorte de ação, efeitos e retomada

Campos, precauções e limites em [Retomada](RETOMADA.md).

| Comando | Para quê |
|---|---|
| `./f acervo deformacao xerath/27 ahri/0 --recorte docs/recorte_acao.json --limite 3 --json` | a mesma [receita](recorte_acao.json) de movimento, pele e efeito em dois slots. Os filtros vão escritos na receita |
| `./f acervo deformacao ahri/0 --vfx --clipe Spell3_East --limite 3 --json` | só os efeitos de um clipe, com relógio e origem de cada número. Não é observação do jogo |
| `./f acervo deformacao --guia-vfx tempo --limite 5 --json` | verbetes do guia de efeitos, sem rede. Orienta, não aprova |
| `./f acervo indexar ahri/0 --dominios linha_vfx --piso-gb 3 --teto-gb 1 --json` | linha do tempo dos efeitos de um slot no índice. Para com menos de 3 GiB livres |
| `./f estado retomar NOME --pedido ID --acao E --regiao braco --json` | o que o projeto já sabe do pedido `ID`. Só lê |

Exemplo de retomada por ID, sobre a cópia guardada em cache, que pode ser apagada:

```bash
FORJA_SKINS=.cache/referencias/fases/real ./f estado retomar zed_simbionte_ensaio --pedido melhorar_1_6_0_a --acao E --json
```

Sem a variável, o comando lê o projeto de mesmo nome em `skins/`, que é outro e tem a própria memória.

## Visualizador

**Para abrir: dois cliques em `Abrir Visor.command`, na raiz.** A janela do Terminal fica aberta e Ctrl+C encerra o servidor que ela iniciou. Num clone novo, rode antes `./preparar.sh`. O visor só lê e só atende esta máquina.

O que o atalho faz:

- Usa a porta 8765 e abre o navegador (Brave se houver, senão o padrão) depois que o visor responde.
- Se o visor atual já estiver rodando, reutiliza o servidor e abre a tela. **Não envia nenhum arquivo a ele**: use `Importar`, ou encerre o visor e abra de novo.
- Um visor com tela diferente, ou iniciado antes da última mudança no código, não é reutilizado: sobe outro na próxima porta livre, até 8774, e o endereço certo aparece no Terminal. Encerre o antigo.
- Só ao iniciar um servidor novo: se houver um único `.fantome` na raiz, importa. Com mais de um, não escolhe: use `Importar`. Se o pacote falhar, avisa no Terminal e o catálogo continua disponível.
- Se o sistema barrar a rede local (`Operation not permitted`), abre `.cache/visor/Visor.html`, quando existir: a mesma tela, só com as cenas guardadas, sem importação.

**Conexão recusada** em `127.0.0.1` quer dizer que o visor não está rodando.

### O projeto e a original, lado a lado

Com projeto em `skins/`, a página abre nele: a skin em A e a original da Riot em B, no mesmo clipe e no mesmo quadro. Abre o da última visita ou, na primeira, o mexido por último; troque na lista da faixa de cima. `×` fecha o projeto e fica só o comparador, inclusive na próxima vez.

- **Mesma câmera.** Um metro, o centro e o chão ficam no mesmo lugar nos dois. A linha do chão é a do jogo (z = 0); em câmera inclinada ela vira a grade do chão. Pé acima ou abaixo dela está mesmo no ar ou enterrado.
- **`Corpo` e `Sombra`.** O que o jogo carrega junto e está no `skin.toml` abre pelo botão da faixa, ao lado da original dele.
- **Girar, aproximar, mover.** Arrastar gira os dois, de qualquer ângulo. A roda aproxima no que está sob o ponteiro, e a tela passa a **seguir aquela junta** (`Seguindo R_Toe`): os dois lados mostram o mesmo pé ou a mesma mão, nítidos, em qualquer quadro, clipe e câmera. Voltar a 100% solta. `Shift` ou o botão direito move.
- **Todos os quadros.** A malha leva o clipe inteiro, até 600 quadros. Digite o número em `Quadro` para ir a um.
- **`Achados`**, na parte de baixo: o que a varredura da última construção achou. Um clique leva à parte, ao clipe, ao quadro e à câmera, e a régua marca os do clipe aberto. O que foi declarado de propósito no `skin.toml` fica recolhido à parte. A lista avisa se o pacote mudou depois da varredura, e diz o que ela não conseguiu ver.
- **`Copiar quadro`** (ou `Ctrl+C`, `⌘C`): skin, parte, clipe, quadro e câmera em uma linha, e embaixo o `./f folha` que mostra o mesmo, com `--foco` no que o zoom segue. É o que mandar a quem edita. O clipe e o quadro também ficam escritos no alto de cada palco, então uma captura já diz qual é.

### Suas skins (`.fantome`)

Use `Importar` (tecla `I`) ou arraste o arquivo para a janela. Cada skin reconhecida entra na lista como `Minha`. Para comparar, ponha num painel a sua e noutro a original ou qualquer outra.

A skin é detectada pelo BIN de cada slot, não pelo nome do arquivo. Pacote sem BIN de skin precisa que você diga a skin de origem na importação. O pacote fica na memória do servidor até ele encerrar. Limites: 128 MiB por arquivo, 1 GiB depois de aberto e 512 MiB entre todos. Ver aqui não testa o pacote no cliente.

### A tela

Uma tela só, em tema escuro e compacta, com o palco no centro. À esquerda, `Skins` (`T`), `Movimento` (`Y`), `Importar` (`I`), `Ajustes` e `Atalhos` (`?`) abrem um painel ao lado do palco, sem sair dele (`Esc` recolhe). No topo ficam a câmera, o enquadramento, `Ver`, `Nitidez`, `Ao vivo`, o vínculo, `Métricas` (`M`) e `Comparar métricas` (`X`); à esquerda, `Pontos`, `Ligações` e `Trajetória` (com `Fixo` ou `Gradual`).

`Skins` busca e filtra por `Tudo`, `Só as originais`, `Skins, sem cromas`, `Só cromas`, `Minhas skins`, `Outros personagens` e `Indisponíveis`. Em `Ajustes` ficam a quantidade de personagens (1, 2, 4 ou 8), o alinhamento por `Ciclo` ou `Tempo real`, `Modelo e tamanho` e as outras camadas.

### Movimento de cada personagem

No alto de cada personagem há o seletor `Movimento`, agrupado por ação, e setas para o anterior e o próximo, que dão a volta na lista.

Com dois ou mais na tela, o botão de vínculo (`S`) alterna:

- **`Movimentos vinculados`:** trocar um movimento troca o equivalente nos outros. Vale o mesmo nome na mesma ação, depois a mesma ação com o mesmo número, depois o primeiro dela. Nunca outra ação. Quem não tem equivalente fica como estava, com aviso.
- **`Vinculados, ações diferentes`:** o vínculo está ligado, mas há personagens em ações distintas.
- **`Movimentos soltos`:** cada um tem o seu.

Equivalente é o par escolhido pelo nome e pela ação. Não garante que os dois movimentos sejam iguais nem da mesma duração.

### Pontos, ligações e trajetória

| Controle | Tecla | Padrão | Mostra |
|---|---|---|---|
| `Pontos` | `P` | desligado | as articulações que as curvas medem |
| `Ligações` | `J` | desligado | linhas entre elas, seguindo pai e filho do esqueleto, com a métrica em destaque realçada |
| `Trajetória` | `U` | desligado | o rastro no ciclo da métrica em destaque, ou das mãos e pés |
| `Esqueleto` | `O` | desligado | todos os ossos que a cena trouxe |

- **São linhas projetadas** nesta câmera, por cima da imagem. Ficam visíveis mesmo com o osso atrás do corpo, e o comprimento na tela não é o comprimento do osso.
- **As ligações não são o esqueleto completo:** unem só as articulações medidas, passando pelos ossos do meio. Osso sem posição no quadro interrompe a linha.
- **O rastro tem dois modos.** O botão ao lado de `Trajetória` mostra o modo atual, e um clique alterna. Se a trajetória estiver desligada, o clique também a liga.
  - **`Fixo`** (padrão): o percurso do clipe inteiro fica na tela, também ao pausar. O trecho percorrido é mais grosso e o que falta é mais fino.
  - **`Gradual`:** só os últimos 0,45 s do clipe, apagando com a idade. Pausado, o rastro congela como está. O tempo é o do clipe, então a câmera lenta não encurta o percurso mostrado.
- Nos dois modos há um marcador na posição atual, o fim do clipe não se liga ao começo e quadro sem posição abre uma falha. São retas entre as amostras da cena. A escolha vale também para o `Rastro da coluna` (`R`).
- Cena sem posição das articulações deixa os três botões desativados.

### Malha no navegador (WebAssembly)

A página pede a malha em repouso, os ossos, os pesos e as texturas ao servidor local e desenha cada quadro aqui, com `modelo.wasm`. Falhou ou não há suporte, ela pede as imagens prontas, até 60 por clipe. O selo do personagem só aparece quando há o que dizer: `Seguindo` a junta do zoom, `Nitidez` reduzida, `Preparando a malha` ou `Imagens`, com o motivo ao apontar. As skins de `.fantome` importadas seguem o mesmo caminho, inclusive a volta às imagens.

**Câmera lenta.** Tocando, a malha passa por poses intermediárias (subquadros) entre uma amostra e a seguinte, e o movimento fica contínuo. São poses calculadas para exibição, não quadros do jogo. **As medidas continuam sendo só as das amostras:** curvas, tabela e mapas não são medidos no meio do caminho. Ao pausar ou andar quadro a quadro, o corpo volta à pose de uma amostra. Sem WebAssembly, as imagens trocam de amostra em amostra.

`Ver` (`Z` passa ao seguinte):

| Modo | Mostra |
|---|---|
| `Textura` | a textura de cor, sem luz nem material do jogo. É o único que as imagens também mostram |
| `Malha` | a malha em triângulos |
| `Grade UV` | uma grade sobre as coordenadas de textura, para ver onde a pintura estica ou aperta |
| `Alongamento`, `Área`, `Forma` | os três mapas de `Deformação`, contra o repouso |

Em cada triângulo, `s1` e `s2` são os dois alongamentos principais (`s1` ≥ `s2`, 1 é o repouso):

| Mapa | A pergunta | Conta | Escala de cor |
|---|---|---|---|
| `Alongamento` (desvio principal) | qual dos dois mais mudou? | o de `s1` ou `s2` mais longe de 1 | −25% a +25% |
| `Área` | o triângulo cresceu ou encolheu? | `s1 × s2 − 1` | −25% a +25% |
| `Forma` | esticou mais para um lado que para o outro? | `s1 / s2 − 1` (anisotropia) | 0 a +50% |

**Exemplo:** com `s1` = 1,25 e `s2` = 0,8, a `Área` não muda (1,25 × 0,8 = 1), mas a anisotropia é 1,25 / 0,8 = 1,5625, ou seja, a forma entortou bastante. No `Alongamento` aparece +25%. Por isso olhe os três: área igual não quer dizer triângulo sem deformação.

Além da ponta a cor não muda mais. Cinza é sem medida (triângulo sem área no repouso e, na `Forma`, colapsado na pose).

- **Apontar:** mostra o valor do mapa, os dois alongamentos, a área, a anisotropia, o quadro, a peça e a face. No toque, a leitura fica até tocar em outro lugar.
- **Clicar ou tocar numa face:** fixa uma face por personagem e a acompanha no tempo, com as curvas de `S1` e `S2`, um cursor no quadro atual, área e anisotropia do quadro e o pico do mapa escolhido. A curva tem só as amostras. Lacuna é face escondida ou sem medida, e não diz se outra peça a cobre. `×` fecha. Trocar de skin ou de movimento também limpa.

Em `Ajustes`, `Modelo e tamanho`:

- **`Desenhar a malha com WebAssembly`:** desligado, usa só as imagens.
- **`Mesma escala física para todos`** (ligado): a mesma câmera em todos os personagens. Um metro ocupa os mesmos pixels, com barra no palco, e o chão fica na mesma altura. Desligado, cada um segue o próprio enquadramento e os tamanhos não se comparam. Fica indisponível se algum personagem não trouxer a escala.

**Geometria e OpenCV são coisas separadas.** Os mapas, `s1` e `s2` vêm dos vértices em 3D. Contornos e Visão 2D são lidos das imagens da cena, com a pintura original, mesmo que `Ver` mostre outro modo.

**Limites.** Não há luz, shader, partículas nem física do jogo. A malha leva todos os quadros do clipe, até 600. Os mapas medem contra o repouso, não contra o campeão original: um valor alto não é defeito por si, e nenhum número aprova. Durante a reprodução as bordas ficam menos suaves e, em `Nitidez` `Equilibrada`, a resolução pode cair. Textura com lado maior que 2048 px é reduzida, e um modelo grande demais (acima de 64 MB no envio) fica só nas imagens. Página de `--exportar` sem `--com-malha` mostra só as imagens.

**Proporções por parte.** `./f acervo proporcoes avaliar NOME [--versao nova|partida|original|previa] [--detalhe] [--json]` compara um projeto, ou um slot como `zed/13`, com o banco de skins. `cobertura` diz o que foi medido e `indexar` mede o que falta. Uso e leitura do resultado em [Validação](VALIDACAO.md#proporções-por-parte).

**Testes.** Sem navegador, e nenhum deles prova a aparência na tela. Os de Node:

```sh
node testes/visor_web.cjs                    # a página inteira num DOM de mentira, com o relógio e o canvas
node testes/visor_modulos.cjs                # relogio.js e cenas.js sozinhos
node testes/visor_enquadramento.cjs          # contas do enquadramento
node testes/visor_ligacoes.cjs --sintetico   # linhas entre articulações
node testes/visor_distorcao.cjs              # mapas e curva da face
node testes/visor_wasm.cjs                   # modelo.js e modelo.wasm de verdade
node testes/visor_vivo.cjs                   # Ao vivo com DOM, relógio e servidor isolados
```

Os de Python são mais pesados e entram no `./f testar`, que leva uns 6 minutos. Para rodar só alguns, diga o módulo e, se quiser, um trecho do nome: `./f testar visor_acervo visor_vivo:previa`. O `teste_visor_paridade` (WASM contra o render) fica fora dele e roda só pelo comando direto.

O `modelo.wasm` vai pronto. Só quem mexe em `forja/visor_wasm/modelo.c` precisa do clang com alvo wasm32 e do `wasm-ld`: `forja/visor_wasm/construir.sh` recompila, e com `--conferir` apenas compara com o gravado.

O catálogo vem da base local mais os pacotes da sessão. Estar na lista não garante que a skin desenhe: as que a Forja já sabe que não tocam aparecem com o motivo, e outras podem falhar só ao abrir.

#### Câmeras

No topo, o nome da câmera abre a lista (`C`), e as setas, ou vírgula e ponto, passam à anterior e à próxima. A nova só entra quando está pronta em todos os personagens, sem perder o instante nem a pausa.

| Grupo | Na tela (chave do `--vistas`) |
|---|---|
| No jogo | `Câmera do jogo` (`jogo`), `Jogo, girada` (`foto-jogo`) |
| De lado | `Lado direito, reto` (`lateral`), `do alto` (`lado`), `girado` (`direita`), `Lado esquerdo, girado` (`foto-lado`) |
| De frente | `Frente, reta` (`reta`), `do alto` (`frente`), `girada` (`foto-frente`), `Três quartos` (`3q`) |
| De costas | `Costas, quase retas` (`verso`), `do alto` (`costas`), `giradas` (`foto-costas`) |
| De cima | `De cima, reto` (`topo`), `inclinado` (`cima`) |

`foto-*`, `reta`, `verso`, `direita` e `cima` usam a direção de câmera das imagens que a Forja renderiza (`folha` e afins). Só a orientação é a mesma: o desenho do visor é local e simplificado, então luz, material, enquadramento e perspectiva podem diferir do Blender.

Arrastar sobre o palco gira a partir da câmera escolhida, e o nome passa a dizer o ângulo (`Girada 34°, 20° do alto`). Escolher uma câmera da lista desfaz.

**Enquadramento.** Cada painel decide pelo próprio clipe e tamanho.

| Opção | O que faz |
|---|---|
| `Auto` (`0`, padrão) | `Inteiro`, ou `Corpo` quando `Inteiro` deixaria o corpo com menos de 80% do tamanho que teria em `Corpo` (arma ou efeito distante) |
| `Inteiro` (`H`) | tudo, com armas e capa |
| `Corpo` (`W`) | o corpo e as trajetórias dele. Armas, capa e efeitos **podem ficar cortados** |

A escolha não muda de um quadro para outro nem com o zoom. Sem saber onde está o corpo, vale `Inteiro`. `−`, `+` e a roda sobre o palco fazem zoom, até 2.000%, e o percentual volta a 100%. A malha é redesenhada só no pedaço à vista, então a nitidez não cai. `Shift` e arrastar, ou o botão direito, move. `Recentralizar` (a mira) volta o zoom a 100% e a imagem ao centro, na mesma câmera e pose. No teclado, `+` e `−` são a velocidade. Em tela estreita, a roda só aproxima com `Ctrl`.

**Nitidez ao tocar** (`Q`). `Equilibrada` reduz a resolução o preciso para manter a fluidez. `Fixa` mantém a resolução cheia, mesmo que perca quadros. Vale para a malha em WebAssembly.

Para mudar a altura das curvas, arraste a barra acima delas. Com ela em foco, as setas para cima e para baixo também ajustam, e dois cliques voltam ao padrão.

### Ao vivo: acompanhar uma edição

Com um projeto aberto, a página mostra **o que se vê** mudar em `skins/NOME` (modelo, movimento, pintura e efeito) sem recarregar, e só o lado dele troca. Se você o fechou, `Ao vivo`, no topo, abre de novo.

#### Ver a edição antes de construir o pacote

Na sessão de edição, o agente roda uma vez, em segundo plano:

```sh
./f construir NOME --acompanhar --etapa 03        # ou --etapa 03 04
```

Ele executa as etapas pedidas ao iniciar e a cada vez que você salva, numa cópia temporária do projeto, e publica na prévia os arquivos visuais que mudaram. O pacote, o estado e a entrega não são alterados. `Ctrl+C` encerra e retira a prévia.

- **Só em projeto confiável.** A cópia protege os dados de trabalho, mas **não é uma sandbox**: o código da etapa roda com as suas permissões. O navegador nunca executa nada.
- Só pela linha de comando, um por projeto. Pede `--etapa` e não vale com `--desde` nem `--extra`.
- Roda em rascunho (etapas pesadas em meia resolução), com até 120 s por salvamento, sem IA.
- Cada tentativa parte do pacote construído, não da prévia anterior. **Etapa que não foi pedida não roda**: se outra depende da mudança, peça as duas.
- Dispara ao salvar `skin.toml`, a etapa ou um `.py` local importado por ela. **Mudar só um dado ou uma imagem de entrada não dispara**: salve a etapa de novo.
- Falha aparece no terminal (`Prévia não publicada: …`) e não troca a prévia. Saída que apaga arquivo do pacote não é representada.
- A prévia vence em 30 minutos sem nova publicação, e uma gravação de verdade no pacote passa a valer. Se o processo morrer sem `Ctrl+C`, ela pode ficar até vencer.
- Não substitui `./f construir`: a prévia não conta para revisão, portão nem pacote.



#### Abrir já num projeto

```sh
./f visualizar --ao-vivo NOME              # abre o navegador em /?vivo=NOME
./f visualizar --ao-vivo NOME --sem-abrir  # não abre o navegador: imprime o endereço
```

É a mesma tela, já neste projeto. Para ter duas comparações, abra o endereço em outra janela: uma não mexe na outra.

**O comando e a porta.** A porta padrão é a 8765 (`--porta N` troca).

- Se já houver ali um visor desta versão que conheça o projeto, o comando usa esse servidor, imprime o endereço e termina.
- Se a porta estiver livre, **inicia o servidor e fica servindo** até o Ctrl+C, com `--sem-abrir` ou sem. Deixe o processo aberto.
- Se a porta estiver com outro serviço, ou com um visor antigo ou de outra cópia, ele encerra com o motivo e sugere a porta seguinte.
- `--ao-vivo` não vale junto de `--exportar`, `--fantome`, `--base` nem das opções de exportação.

- **Um visor só.** Havendo um aberto, reutilize-o: não suba outro servidor a cada rodada.
- **Uma aba só.** A tela acompanha as mudanças sozinha. Não rode o comando de novo nem reabra a cada alteração.
- Na edição de uma skin por um agente, abra ou reutilize a tela **uma vez, no início**, salvo se o dono dispensar ou não houver interface. Os outros comandos não abrem navegador.

- **A página só lê.** Não roda etapa, não grava no projeto e não toca na instalação do jogo.
- **Sem IA e sem rede externa.** A página consulta o visor local. Nenhum modelo é chamado por gravação ou por quadro.
- **Cada arquivo entra quando está pronto.** O lote do `--acompanhar` entra inteiro. Gravação direta no pacote entra arquivo por arquivo, depois de 0,6 s quieto. O que não abre ou não combina mantém a última versão boa.
- **Só o visual aparece.** Código, etapas, som e dados sem imagem não entram na lista. `Foco` fixa uma mudança, `Seguir edições` volta a acompanhar e `Mais` mostra outras da mesma leva.
- **`Seguir a edição`** vai para o 3D em modelo e movimento e abre pintura ou efeito na faixa. `Só o 3D`, `Ver uma pintura` e `Ver um efeito` seguram a vista, e escolher um arquivo também. Os nomes são os dos arquivos, sem o campeão e o slot: `Q Mis`, `E cas`.
- Pintura: `Ajustar` ou 100% a 800%. Efeito: `Tocar efeito` ou `Pausar efeito`. `Ampliar` aumenta a prévia.
- `Pausar` para de consultar e `Seguir` retoma. `×` fecha.
- `Atualizando` e `Erro` mantêm a última imagem boa.

**Limites.** Ficam na memória as 6 revisões mais recentes de até 3 projetos. Arquivo acima de 256 MiB, projeto com mais de 512 MiB diferentes do jogo ou mais de 20 mil arquivos não abre. A prévia de efeitos é a mesma aproximação do `./f vfx`, e um efeito pesado demais pede o `./f vfx` direto. Ela não mostra material, física nem brilho do jogo, e não substitui a construção, o `revisar` nem o teste no cliente. Sem projeto em `skins/`, o painel diz como criar um. Página de `--exportar` não tem `Ao vivo`.

### Atalhos

| Tecla | Faz |
|---|---|
| `Espaço`, setas, `Home`, `End` | tocar ou pausar, um quadro (com `Shift`, dez), primeiro e último |
| `+` `−`, `L` | velocidade, repetir |
| vírgula, ponto, `C` | câmera anterior e próxima, escolher |
| `T`, `Y`, `A`, `1` a `8` | skin, movimento, adicionar personagem, mudar o ativo |
| `X`, `M`, `/` | comparar métricas, escolher métricas, buscar métrica |
| `S` | vincular ou soltar os movimentos |
| `P` `J` `U`, `O` | pontos, ligações, trajetória, esqueleto completo |
| `E` `V` `R` `N` `G` `K`, `D` `F` | outras camadas, contornos e Visão 2D |
| `Z` | próximo modo de `Ver` |
| `0`, `H`, `W`, `Q` | enquadramento automático, inteiro, corpo, alternar a nitidez |
| rolar | zoom no que está sob o ponteiro, seguindo aquela junta |
| arrastar | girar; com `Shift` ou o botão direito, mover |
| `Ctrl+C`, `⌘C` | copiar qual quadro é este |
| `B`, `I` | fundo do palco, importar |

### Comparar métricas

O botão `Comparar métricas` (tecla `X`) abre um painel na própria tela, com o palco à vista, e confronta o personagem ativo com a referência, escolhida em `Ajustes`, `Comparar o ativo com`.

- **Famílias** na lateral, busca por métrica, osso, lado ou fonte, filtro de disponibilidade, ordenação e páginas de 32 linhas.
- **Gráficos** mostram curvas para valores que mudam e barras para valores fixos. Em `Ciclo` cada quadro é casado pela fração do clipe e em `Tempo real` pelo tempo. Para medidas escalares, `Δ` é ativo menos referência. Sem amostras em comum, cada sinal aparece em seu próprio gráfico, sem Δ.
- **Rotações em quatérnios** ocupam uma linha por junta e referencial quando há pelo menos um eixo em comum. Se A trouxer apenas Z e W e B apenas X e Y, aparecem duas linhas, uma por lado, sem Δ. Busque pelo nome ou ID de qualquer eixo. As colunas mostram X, Y, Z e W brutos nessa ordem. Painel, tabela e curvas exigem compatibilidade dos quatro componentes para calcular o Δ. O gráfico do par, o Δ e o pico usam o menor ângulo entre as orientações, de 0° a 180°. Inverter os quatro sinais dá 0°.
- **Com lacunas** verifica cada clipe inteiro, mesmo sem referência ou com métodos incompatíveis. Conta como lacuna um eixo ausente, uma amostra inválida ou uma norma até `1e-6`. Nesses quadros não há ângulo. A curva e a miniatura mostram cada componente bruto disponível como ponto isolado. O diagrama de fase mantém o marcador se os dois eixos escolhidos tiverem valor, sem interpolar pela lacuna. Os números e o CSV preservam os sinais originais.
- **Primeira passagem do ativo** é o trecho usado pelo gráfico do par, pico, ordenação e filtros de diferença. Entram os pares válidos no início de cada quadro de A. Sem nenhum par válido nesse trecho, a linha fica sem pico e fora dos filtros de igualdade e diferença. O ângulo atual segue os cursores mesmo se o primeiro par válido só surgir na segunda volta de A em `Tempo real`. Diferenças angulares de até cerca de `2e-13` grau contam como empate no cálculo do pico e no gráfico.
- **Maior diferença** usa um índice de 0 a 1. Para rotações, divide o pico por 180°. Para escalares, divide o maior |Δ| por duas vezes o maior valor absoluto dos dois sinais nos pares válidos. Dois sinais sempre nulos dão índice zero. Uma mudança de sinal perto de zero pode levar até uma diferença pequena em milissegundos ao topo.
- **Sem par, sem Δ:** unidade, origem, alvo, ação ou ritmo incompatíveis aparecem com o motivo.
- **Base · Parecidos:** usa os postos (0 a 100, por categoria de ação) das medidas da base que `./f base parecidos` compara. A distância é a média de |Δ de posto|, só quando há mais de 70% dos postos da referência em comum. Senão diz `Cobertura insuficiente`. Menor é mais próximo. Não é nota de qualidade.

Os postos dependem de haver medida e faixa na base para aquele clipe. As medidas completas só são calculadas com `Métricas` ou `Comparar métricas` aberto, e levam alguns segundos.

### Visão 2D (OpenCV)

Em `Ajustes`, `Visão 2D (OpenCV)`: `Mostrar contornos` (tecla `D`) desenha a silhueta simplificada e `Ver medidas` (tecla `F`) filtra as medidas lidas da imagem. Há silhueta (área, caixa, centro, simetria, solidez, pedaços, recorte do contorno), pintura (luminância, contraste, nitidez, bordas) e movimento aparente por fluxo óptico. No `Comparar métricas`, o filtro é `Visão 2D · OpenCV`.

Só é lida quando você pede, porque desenha até 60 imagens no servidor: de segundos a meio minuto de conta e centenas de MB. Roda nesta máquina, sem serviço externo. O OpenCV (4.10 a 5) vem do `requirements.txt`, instalado pelo `./preparar.sh`. Sem ele, essas medidas ficam indisponíveis e um aviso diz o motivo.

- **Amostragem:** lê só os quadros desenhados, até 60 por clipe, em imagens de 440 px. Os outros ficam sem valor. O fluxo usa uma cópia de 220 px e compara cada quadro desenhado com o anterior, e fica sem valor quando poucos pixels se confirmam na ida e volta.
- **O que se compara:** Visão 2D só com Visão 2D, na mesma câmera, com a mesma resolução, o mesmo método e a mesma ação. Senão aparece o motivo e não há `Δ`.
- **O que não diz:** é a projeção, não a malha. Não há profundidade, luz, material nem efeito do jogo. Enquadramento muda área e nitidez, e uma diferença não prova deformação nem defeito.

### Curvas e CSV

A aba `Métricas` busca, filtra por grupo, região, lado e osso em `Filtros`, e tem conjuntos prontos, `Selecionar todas`, `Limpar` e `Só selecionadas`. As marcadas aparecem em `Curvas` ou `Tabela`, a aba `Fase` cruza duas e as abas `Eventos` e `Sobre` mostram eventos, fonte e avisos. `Salvar curvas em CSV`, em `Ajustes`, baixa `forja-metricas.csv` com as métricas marcadas dos personagens na tela, uma linha por quadro. Valor vazio é quadro sem medida.

**O que há para medir.** Cada métrica tem grupo e unidade, e algumas têm região, lado ou osso. Há dorso, articulações, marcha e resumo do clipe. O detalhe acrescenta, quando há dados, pele, ossos, cadeias, membros, braços, peças à vista, efeitos e o que a base mediu do clipe. Ele é calculado na hora e pode demorar.

**Requisitos.** `./preparar.sh` feito e os dicionários de nomes (se o comando pedir, rode uma vez `./f referencia render zed/0`, que baixa cerca de 30 MB). A base `lol.sqlite` dá o catálogo (sem ela, com o jogo instalado, rode `./f base catalogo`). Imagens, pele e peças vêm dos arquivos do jogo instalado.

**Limites.**

- O desenho, em imagem ou em malha, não tem luz, partículas nem shader do jogo. Nada foi observado no cliente.
- As imagens prontas são no máximo 60 por clipe, tiradas ao longo dele. A malha no navegador e as métricas seguem os quadros originais.
- Clipe composto mostra e mede uma única animação dele, e um aviso diz qual.
- Valor vazio é quadro sem medida, não é zero. Valor do clipe inteiro aparece repetido em todos os quadros.
- A pele não é medida na hora quando triângulos vezes quadros passam de 12 milhões.
- Efeitos são calculados dos arquivos. O apoio dos pés é estimado pelo tornozelo.
- Os números não aprovam uma skin.

### Snapshot técnico (`--exportar`)

Não é outra forma de usar o visor. Serve para guardar cenas escolhidas numa página que abre sem servidor.

```sh
./f visualizar --exportar ARQUIVO.html --amostra zed/0:Run --vista jogo --vistas jogo,lateral
```

Só traz as cenas pedidas, não importa pacotes e precisa do jogo instalado na hora de exportar e de 1 GB livre. Sem `--vistas`, leva as 15 câmeras. Se uma cena falhar, nada é gravado. O arquivo carrega imagens do jogo, então não o versione.

Com `--com-malha`, a página leva também o motor, a geometria e as texturas, e desenha a malha sem servidor, com os modos de `Ver`. Fica maior e **não é para distribuir**. Sem essa opção, a página mostra só as imagens. Se faltar o `modelo.wasm`, nada é gravado.

A visualização se inspirou no [walk_fit](https://github.com/syrma0001-ui/walk_fit). A curva de caminhada dele é manual, e nenhum número dele foi adotado como critério.

## OpenCV fora do visor

Usa o mesmo OpenCV da `.venv`, nesta máquina. São indícios para abrir a imagem: **nenhum número aprova ou reprova, e nenhum destes tem faixa da Riot.**

| Onde | Comando | O que acrescenta | Limites |
|---|---|---|---|
| Percepção | `./f tela NOME run --medir` | por região e rumo: quanto fica escondido, contorno contra o fundo, pedaços, grossura, movimento do que se vê e área varrida | até 16 quadros, pontos da malha em baixa resolução, sem textura, luz ou efeito. Clipe com menos de 6 quadros fica sem medida |
| Referências | `./f referencia render zed/0 --json` | campo `visao` com as medidas de cada vista e quadro pedidos, e a pintura do atlas em `materiais` | mede o recorte, então compare na mesma vista e perto do mesmo `px_por_m`. Atlas só com os texels usados |
| Estilo | `./f estilo NOME --pose idle1:0` | figura original e nova e o lugar do atlas que perdeu detalhe, também em `trabalho/estilo_visao.json` | uma pose, câmera do jogo, só textura de cor. Pintura nova muda o detalhe de propósito |
| Efeitos | API `forja/medidas_vfx.py`: `localizar(visto, esperado)` | onde a área vista e a esperada divergem, por componente e contorno | precisa das máscaras prontas. Cena de prévia não mostra bloom, material nem chão. Não observa o cliente |

Sem OpenCV, o `estilo` avisa e segue com a régua, o `referencia render` diz que a visão computacional está indisponível e, nas medidas de efeito, a localização sai `inconclusivo`. O `tela --medir` mantém as outras medidas e, no lugar da visão por região, diz a lacuna e o motivo, sem número.
