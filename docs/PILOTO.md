# Piloto de referências e influência das instruções

**Executado somente com um adaptador sintético.** Os três testes passaram. As 20 sessões de teste produziram 95 chamadas permitidas, 35 aberturas de PNGs de teste pelo Pillow e 30 duelos com respostas simuladas. Imagens uniformes de 8 × 8 pixels servem para testar o transporte e a separação dos registros. Os tokens, as tentativas e os votos da fixture são inventados. Não houve chamada de modelo, consumo de API paga ou julgamento humano. Não há vencedor.

```sh
FORJA_SEM_REDE=1 .venv/bin/python -m unittest testes.piloto_visual_teste
FORJA_SEM_REDE=1 .venv/bin/python -m testes.piloto_visual_teste
```

## Versão de partida

O HEAD foi 1379dfd6956344150dc8e3af5709e1498232af32 com a investigação localizada ainda sem commit. Antes da pesquisa visual foram guardados os arquivos abaixo em cache local, fora do Git.

|Arquivo em .cache/visual|SHA-256|
|---|---|
|inicial.diff|2cad1b0d8aca063c4638c55184fb4bec913578c9a53b5b723678b38df80b97e4|
|novos.tgz|1119190c38e2ea43ed9cb29b4c9d2d9569819e4651692345694ef71fea02cce0|

Para reconstruir o código completo dessa partida em uma pasta vazia, confira os dois hashes, extraia `git archive 1379dfd6956344150dc8e3af5709e1498232af32` nela, aplique `git apply --no-index` com o caminho absoluto do delta dentro da pasta temporária e extraia novos.tgz na mesma pasta. Os arquivos ignorados, como WAD, SQLite e binários locais, ficam fora do congelamento. Guarde o cache privado se precisar reproduzir toda a versão sem commit.

O grupo D pode ser reconstruído mesmo sem esse cache. `testes/piloto_visual.py` recupera do Git os arquivos CLAUDE.md, AGENTS.md, docs/DECISAO.md e todas as skills da revisão inicial, depois aplica apenas `testes/piloto/instrucoes.patch`, conferido por SHA-256. São 32 arquivos de instruções. O hash do mapa de caminhos e assinaturas em JSON ordenado é `18c5a6137e34955209f27a2b9334f2529a4f930b1d82fc6c5665ada760650751`. A implementação de ferramentas é a atual em todos os grupos. Referências das instruções a outros arquivos privados não dão acesso ao repositório do coordenador.

## Desenho

|Condição|Ferramentas permitidas|Instruções|
|---|---|---|
|A|Ler, editar em cópia, ver o próprio projeto, abrir, validar, reverter|Proteções comuns|
|B|A mais buscar, renderizar e comparar referências externas|Proteções comuns|
|C|B mais consulta localizada e curva por ID|Proteções comuns|
|D|Mesma lista de C|Proteções comuns mais instruções congeladas|

Cinco pedidos fixos cobrem corrida, apêndices, transição, virada e cor. Use a mesma versão inicial nas quatro condições. O contraste B–A mede a disponibilidade de referências, C–B a consulta estatística, C–D o conjunto prescritivo anterior, incluindo o custo de carregar seu texto. Proximidade de uma mediana não é julgamento artístico.

## Execução com modelo real ainda pendente

1. Com orçamento autorizado e um adaptador da versão escolhida, use `preparar(destino, arquivos, config)`. Veja o exemplo completo de integração em `testes/piloto_visual_teste.py`. Forneça um mapa explícito de caminhos relativos para bytes das entradas mínimas do projeto. Revise-o para excluir nomes de condições, mensagens, preferências e resultados anteriores. Separe as regiões aprovadas em uma máscara ou relação de proteções comum. A função rejeita caminhos externos, estado, arquivos ocultos e pastas de saída. O diretório de destino deve ser novo e privado. Informe modelo com versão, configurações, limites de tokens, segundos, custo e tentativas, câmera e identificação do ambiente, incluindo versão das ferramentas e hashes de dados e renderizador.
2. O coordenador guarda em privado.json os grupos, a semente e a ordem aleatória, as entradas por sessão e seus hashes. Para cada ID em ordem, use `executar(destino, sid, modelo, ferramentas, simulado=False)`. A função confere a cópia inicial e entrega ao adaptador somente um mapa de bytes dessa sessão e um despacho de ferramentas. O grupo não é enviado. C e D compartilham a mesma lista. O adaptador deve iniciar uma sessão nova sem histórico ou memória, aplicar as instruções recebidas e oferecer só os métodos declarados. Isole o processo, HOME, configurações, caches, resultados, nomes de arquivos e contexto de ferramentas. Não monte o repositório, o coordenador nem pastas irmãs no ambiente do modelo. Não exponha shell ou rede irrestritos. Não reutilize o chat atual. Este código separa entradas e chamadas em Python e depende do adaptador para a fronteira de sistema operacional.
3. Registre no provedor o limite efetivo de custos, tempo, tokens e tentativas. A apuração registra excessos após o término. Trate sessões interrompidas e violações como falhas de cobertura. O adaptador deve devolver contadores observados de tokens, custo, tentativas e regressões, decisão com justificativa, influência declarada e ID da imagem final. As funções de ferramenta recebem a pasta da cópia e parâmetros validados pelo coordenador. Restrinja caminhos e volumes ao escopo de cada método. Renderizadores devolvem PNG em bytes. A abertura aceita somente IDs gerados na sessão. O método abrir recebe bytes e só deve retornar True quando o adaptador tiver confirmado a entrega à visão do modelo. Salvar uma imagem não é evidência de inspeção. Confira a justificativa contra as imagens e chamadas registradas.
4. Gere saídas com a mesma câmera, escala, iluminação e sequência temporal, sem textos ou marcas de origem. Para movimento, use pranchas com os mesmos instantes. A função `cegar(destino)` verifica dimensões e cria os seis pares por tarefa com ordem sorteada e sem metadados de imagem. Entregue apenas a pasta cego, mantendo chave.json e resultados fora dela. Colete votos antes de revelar a chave. Use 1 ou 2 como texto, empate ou rejeicao. Registre pseudônimo distinto por avaliador e origem humano ou simulado.
5. Use `apurar(destino, votos)` com uma lista de objetos contendo origem, avaliador e cedula preenchida. A função recusa voto repetido por par e separa as duas origens. Relate cobertura, chamadas, PNGs abertos, tokens, tempo, regressões e preferências, inclusive empates e rejeições. Para B–A e C–B, o subconjunto com ferramenta usada e influência declarada compara as preferências de quem julgou às decisões relatadas. Esse subconjunto pode sofrer viés de seleção. Mantenha o resultado de todas as tarefas como análise principal. Repetições com projetos e avaliadores independentes são necessárias para estimar incerteza antes de generalizar.
