# Carimbos e testes sem a extensão

## F03

Em c62c81a, com as mudanças locais de partida, falharam as regressões para importação externa e troca de bytes do pacote. Uma terceira prova reproduziu a atribuição de um veredito atrasado à versão errada. Agora as cinco funções de `testes/teste_audit_estado.py` passam, além de `teste_portao_antes_de_mostrar`. Os projetos dessas provas são temporários e sintéticos.

- `estado.da_etapa` segue imports locais transitivos por AST, inclusive pacotes, sem executar a etapa. Inclui o binário do núcleo ao usar formatos, Python, ambiente FORJA, fontes de dados, configuração e a árvore original. A leitura é conservadora e pode invalidar etapas por uma entrada original não usada ou um import condicional. Documentação Markdown da skin fica fora.
- Declare arquivos externos de leitura dinâmica por etapa em `skin.toml`, com caminhos relativos à pasta da skin. A resolução estática não rastreia importações dinâmicas, bibliotecas instaladas ou arquivos arbitrários abertos por subprocessos.
- `estado.desatualizadas` compara o conteúdo do pacote com o gravado na construção. Uma alteração externa invalida a sequência. A primeira construção após migrar carimbos antigos deve ser inteira.
- `estado.marca_diagnostico(pasta, [caminho_do_resumo, caminho_do_banco])` recebe os arquivos efetivamente consultados, junto com os módulos de medição. Atualizar uma estatística dispensa reconstrução se nenhuma etapa a usar. A assinatura de um banco usa seu arquivo em disco. Calcule depois de concluir as gravações e consolidar o WAL.
- `estado.marca_previa` inclui renderização e versão construída. Mudar o renderizador invalida provas, críticas e contestações dessa prévia. A aprovação artística acompanha fontes, construção e bytes do pacote. Um veredito posterior continua associado à prova que o motivou. O histórico persiste em `estado.json`.

Exemplo de declaração de um arquivo compartilhado lido pela etapa de movimento

```toml
[dependencias]
"03_animacao.py" = ["../../base/dados/virada_modelo.json"]
```

## F09

Antes, importar `forja.base.medir` com o núcleo bloqueado encerrava o processo. A carga agora é tardia em `formatos` e na tabela de hashes de `qualidade`. A operação de BIN continua exigindo o núcleo real. Nenhum cálculo nativo tem substituto.

Na raiz, com Python 3.11 ou superior, NumPy e Pillow instalados, execute `.venv/bin/python -m testes.puros`. A suíte bloqueia a importação nativa mesmo quando instalada. Resultado local de 53 casos numéricos, todos executados com sucesso. Inclui marcha, derivadas, cor, percentis, atraso, validação por grupo, viradas, alcance e suavização. Um motivo de pulo reprova esta suíte.

Para integração use `./f testar` e `cargo test --offline --manifest-path nucleo/Cargo.toml`, com a extensão compilada, cache de dependências Rust, banco e projetos locais autorizados. Sem clipes reais extraídos, os testes de ANM comprimido continuam pendentes. Nem os testes puros nem os projetos temporários validam o cliente.

## Comparação visual

`forja.decisao.previas.gerar` lê dois arquivos exportados na ordem fornecida. Reserve um diretório por par. O TEX aparece em UV sobre dois fundos. O ANM aparece em dois planos ortográficos sincronizados, com o portador branco, a cadeia ciano, a ponta dourada e 200 ms de rastro. O painel conserva o quadro de maior diferença geométrica de cada terço. Sem ffmpeg permanece o painel e o resultado declara a limitação. Com a arraia sintética e o mesmo clipe em ambos os lados, ffprobe confirmou 121 quadros a 30 fps em 960 × 544. São esquemas e texturas, sem malha renderizada, iluminação ou física do cliente.
