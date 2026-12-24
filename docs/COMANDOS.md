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
| `./preparar.sh` | depois de clonar: ambiente, núcleo Rust, testes |
| `./f diagnostico` | jogo, Blender, disco |
| `./f iniciar NOME --campeao annie --skin 0` | cria o projeto |
| `./f extrair NOME` | copia do jogo (nunca altera o jogo) e completa o `skin.toml` |
| `./f inspecionar NOME [--ossos --eventos --uv]` | o que existe |
| `./f estrutura NOME` | comparar topologia, pesos, ossos, movimento observado e grafo |
| `./f funcional NOME run --regiao pernas --tudo` | examinar a cadeia e as regiões ligadas nos dois lados |
| `./f investigar NOME ID` | [guardar o ponto de partida e definir critérios antes da edição](VALIDACAO.md) |
| `./f validar NOME` | conferir cobertura, regressões, critérios, integridade e pacote |
| `./f investigar NOME ID --exagero joelho:run --ate 110 --referencia zed/13 --fala "..."` | [exagero que o dono pediu, com teto e referência](VALIDACAO.md#exagero-pedido-e-defesa) |
| `./f estado cega NOME [CEGA.json]` | 1ª passagem, sem a queixa. Sem arquivo imprime o material, com arquivo registra |
| `./f estado rodada NOME` | 2ª passagem, com as falas, provas e leituras pedidas, para o mesmo revisor |
| `./f estado critica NOME CRITICA.json` | registrar a resposta informada |
| `./f construir NOME [--etapa 03] [--desde 03] [--rascunho]` | roda as etapas: todas, só uma, ou de uma em diante |
| `./f folha NOME run:0,8 --vistas frente,jogo [--foco Head]` | imagem com quadros; `--contra --vistas todas` põe a Riot em cima, em todos os ângulos; `run@-90` prova a virada |
| `./f video NOME idle1 run` | original e novo lado a lado; `--lento 3` câmera lenta; `--emenda idle1:0-20 run_in run:0-40 run@90:0-27` toca em sequência, com a mistura do grafo |
| `./f revisar NOME --fotos 12` | caça pequenos defeitos em todos os clipes e fotografa os piores: ABRA a imagem. Sem `pares` em `[colisao]` no `skin.toml` ele avisa: colisão não foi vista |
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
| `./f empacotar NOME` | `.fantome` conferido byte a byte. Consulta o catálogo antes |
