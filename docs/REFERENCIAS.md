# Pesquisa visual sem abrir projeto

Comece pela lembrança do usuário. O agente pode escolher busca, imagem, consulta estatística ou exploração local em Python. Quando houver pedido de imagem, desenhe e examine o modelo. Uma pesquisa isolada não precisa de estado, preferências, etapa de edição ou acesso à pasta de projetos.

## Do nome ao PNG

```sh
export FORJA_SEM_REDE=1
./f referencia buscar "Dizimador de Galáxia" --idioma pt_BR --top 2 --miniaturas --json
./f referencia render zed/13 --vistas frente,costas,3q,jogo --fundo contraste --tamanho 440 --json
./f referencia render 238013 --clipe Idle1 --quadros 14 --vistas frente,perfil,costas,3q,jogo --fundo contraste --tamanho 340 --json
./f referencia comparar zed/13 zed/68 --vistas frente,3q --tamanho 330 --json
```

A primeira consulta encontrou **Zed Dizimador de Galáxias**, Galaxy Slayer Zed, ID Riot 238013, personagem e slot zed/13. O nome lembrado omitiu o campeão e o plural. Zed Dizimador de Galáxias Quântico, zed/68, tem um qualificativo adicional. O chroma Rubi é zed/24. A [procedência da tradução e os critérios de busca](NOMES.md) documentam a entrada pt_BR do plugin e o patch 16.24.8469498+branch.releases-16-24.content.release. A pesquisa usa o catálogo local. Sem ele, prepare `./f base catalogo` com o jogo instalado. A medição estatística completa é opcional para desenhar.

No Claude Code, passe o caminho absoluto do campo **imagem** à ferramenta Read. Inspecione o PNG em vez de ler seus bytes como texto. Abra também a miniatura ou vista alternativa quando a pose esconder uma parte. Confira se os arquivos correspondem ao campeão, slot, forma, materiais e clipe pretendidos. Entregue a imagem ou link local e o ID reutilizável. Se só há metadados, informe a dependência que falta. Se a sessão não tem visão, diga que o PNG ficou sem inspeção.

A barra de cor representa a proporção de cada agrupamento OKLab nos pixels visíveis da primeira vista. O fundo e a legenda ficam fora da conta. As vistas usam projeção ortográfica comum e as texturas difusas locais. A câmera do jogo aproxima a inclinação em 56 graus, com escala ampliada para leitura. A prancha de quatro vistas do exemplo usa 171,085 pixels por metro após aplicar skinScale. O enquadramento preserva proporções e centra a silhueta. Não mede o zoom, a perspectiva ou a iluminação efetiva do cliente. Há recorte de alfa aproximado, sem partículas, emissivos dinâmicos e shaders animados. Em Zed não faltou textura de cor. O ouro contorna o elmo e as ombreiras, o azul se concentra no peito e o fundo claro separa as pernas. A pose inclinada oculta parte do tronco. O perfil e a vista traseira ajudam a separar as lâminas.

## Reutilizar as referências

```sh
./f referencia buscar "apêndices dorsais articulados" --top 3 --json
./f referencia comparar rakan/5 janna/67 morgana/80 --vistas 3q,costas,jogo --tamanho 310 --json
./f referencia render janna/67 --foco ombros --vistas frente,costas,3q --tamanho 370 --json
./f referencia render zed/13 --vistas frente --material Suit_MAT --tamanho 390 --json
./f decidir consultar --referencia janna/67 --dominio soltas --clipe Run --cadeia L_BigWings_1 --segmento ponta --json
./f decidir consultar --referencia zed/13 --dominio troca --clipe Idle1 --para Run --json
./f decidir consultar --referencia zed/13 --dominio virada --angulo -90 --json
```

O filtro dorsal retornou 339 observações de 23 campeões entre 9.328 registros do catálogo. Verificamos a imagem de costas e a hierarquia do rig das três primeiras referências. A asa longa de Rakan parte de Wing_Base sob Spine2. As peças de Janna partem da clavícula sobre Spine2. O material Glass foi omitido por não ter textura difusa legível. Em Morgana, a cadeia Wisteria chega a Spine1 pelos ossos da asa. O portador aproximado da métrica geral foi Head nesse caso. Use os campos ancestrais, tronco, deriva_raiz_pai_m e ponta_relativa_tronco_m para distinguir parentesco, movimento relativo e estabilidade local. A penetração é estimada por cápsulas. Uma malha pode atravessar outra fora delas. A troca é simulação do grafo, e a virada mede o clipe aditivo de ângulo assinado quando catalogado. A resposta após clique depende do cliente.

A ordem da prancha segue os IDs fornecidos, removendo repetições do mesmo slot. Guarde a associação entre ID e intenção. Por exemplo, escolha rakan/5 para cor e morgana/80 para movimento. Se o rosto estiver aprovado, conserve essa área e valide os pixels protegidos depois da reexportação autorizada. A referência de cor pode ter locomoção incompatível com a do projeto.

A opção --foco aceita ombros, ombro_esquerdo, ombro_direito, braco_esquerdo, braco_direito, cabeca e tronco. É um recorte projetado pelos ossos e pode incluir cabelo, arma ou fundo. Use --material com o nome da submalha em fontes[].materiais para isolá-la. O resultado em fontes[].cor_textura descreve os texels da textura de cor inteira, que pode ser compartilhada. O campo cores descreve os pixels projetados. O contraste é a diferença P90 menos P10 de luminosidade OKLab. Os fundos disponíveis são neutro, contraste e escuro. A pose padrão é um quadro parado escolhido pelo mecanismo de base.cor. --clipe bind mostra o repouso do esqueleto. As opções de --forma são as encontradas no BIN em fontes[].formas. Estados condicionais são aproximações.

## Movimento e estatística sob demanda

```sh
./f referencia render zed/13 --clipe Run --fase apoio_direito --janela 0.35:0.65 --foco braco_esquerdo --vistas frente --tamanho 275 --json
./f decidir consultar --referencia zed/13 --clipe Run --lado esquerdo --fase apoio_direito --janela 0.35:0.65 --curva referencia --json
./f decidir consultar NOME --referencia zed/13 --clipe Run --regiao bracos --lado esquerdo --fase apoio_direito --janela 0.35:0.65 --json
```

Sem NOME, o alvo é a referência. Com NOME, o projeto é o alvo e a referência explícita permanece separada da amostra. O ANM e o rig são conferidos contra a medição antes de desenhar o evento. A janela é relativa a cada ocorrência. Sem janela usa-se toda a ocorrência. Para um trecho independente de contato, use --fase clipe ou --quadros 17,18,19. Para vídeo curto, --video requer ffmpeg e uma sequência consecutiva de uma única referência. A folha temporal usa escala e origem comuns por vista. Em detalhes, fontes[].evento.janelas guarda os índices, tempos, canais e curvas. O resumo distingue a estimativa local de sola do proxy do tornozelo usado nas referências externas. Veja [fase](FASE.md), [estatística](CONSULTA.md) e [controle em cópia](CONTROLE.md).

Em Python, as mesmas funções atendem à CLI.

```python
from forja.referencias import buscar, resolver, renderizar
from forja.decisao import consultar

r = buscar("Dizimador de Galáxia", top=2)
alvo = resolver(r["candidatos"][0]["id"])
png = renderizar(alvo["id"], vistas="frente,costas,3q,jogo")
trecho = consultar(referencia=alvo["id"], clipe="Run", lado="esquerdo",
                   fase="apoio_direito", janela=(.35,.65))
```

Para exploração adicional, use as funções de leitura em base.consulta e base.banco. A busca por imagem não lê a coleção de curvas. A seleção contextual usa sinais.por_id somente para candidatos escolhidos.

## Arquivos, cache e reprodução

O caminho da CLI passa por referencias/comandos, busca, render e prancha. O render recupera os BINs e vínculos do WAD, usa Ficha, Corpo e desenhar de base.cor, os eventos de visibilidade de base.ver, SKN, SKL, ANM e texturas. A abertura de base ver já funcionava sem projeto. Os comandos folha, tela e video continuam disponíveis para o próprio projeto. Não crie um projeto fictício para pesquisar o catálogo.

O diretório ignorado .cache/referencias guarda PNG, manifesto dados.json e vídeo opcional. O índice considera arquivos do renderizador, núcleo, parâmetros, câmera, caminho dos pacotes, catálogo e patch. Ao retomar, confere SHA-256 das entradas usadas, recursos faltantes e saídas. Uma mudança gera novo conteúdo. Os arquivos do jogo permanecem locais.

```sh
FORJA_SEM_REDE=1 .venv/bin/python -m testes.referencias_jogo
FORJA_SEM_REDE=1 .venv/bin/python -m testes.recursos_jogo
FORJA_SEM_REDE=1 .venv/bin/python -m testes.teste_render_visual
FORJA_SEM_REDE=1 .venv/bin/python -m testes.puros
./f testar
```

A primeira integração usa o jogo e a base preparada com FORJA_SKINS em uma pasta vazia. Abre os PNGs para verificar integridade, testa IDs equivalentes, cache, chroma, material ausente, fase, hierarquia das asas e deixa exemplos em .cache/visual/entrega. A inspeção visual do agente é separada dessa verificação automatizada. A segunda extrai um Run local em bases descartáveis. A terceira testa inclusive MP4 com uma figura geométrica sintética. A [prova A–D](PILOTO.md) não inclui resultados de modelo ou votos humanos reais.

## Mais ângulos e uma prancha por animação

```sh
./f referencia animacoes zed/13 --json
./f referencia render zed/13 --animacao Run --quadros 17 --vistas volta --tamanho 310 --fundo contraste --json
./f referencia render zed/13 --clipe Idle1 --quadros 14 --vistas topo,baixo,135:56,225:56 --tamanho 315 --json
./f referencia render zed/13 --clipes Run,Attack1,Spell3 --amostras 5 --vistas 3q --tamanho 265 --fundo contraste --json
```

A lista vem do grafo do WAD. Cada seletor pode apontar para várias folhas. Veja `variantes` e `padrao`. Para um seletor, a Forja prefere a folha de mesmo nome com sufixo _Base, depois _0 e, na ausência das duas, a primeira do grafo. Para fixar a variante, passe o nome ou hash de oito caracteres listado. A escolha reproduz uma folha isolada, sem simular sorteios, condições ou transições do cliente. O JSON informa o clipe solicitado, a folha, os quadros e os FPS.

Use `--clipe` ou `--animacao` com um nome. `--clipes` aceita uma lista e gera um PNG independente por animação, com cinco instantes por padrão. `--amostras N` distribui até N quadros do primeiro ao último, sem duplicar índices. Para escolher quadros específicos, use `--quadros 0,4,8` no lugar de amostras. As três opções de tempo são alternativas entre si, incluindo a seleção por fase. Em Python, importe `animacoes`, `por_animacao` e `renderizar` de `forja.referencias`.

A vista `volta` percorre oito direções a cada 45° com inclinação de 8°. `jogo360` mantém os mesmos rumos com inclinação aproximada de 56°. Outras opções incluem `perfil_oposto`, `3q_oposto`, `costas_3q`, `costas_3q_oposto`, `topo` e `baixo`. Para ajustar livremente, passe `giro:inclinação` em graus. A inclinação aceita de −90° a 90°. O giro positivo gira o personagem em torno de Z. Zero é a frente. Use a sintaxe `--vistas=-45:12` quando começar com sinal negativo.
