# Da lembrança ao ID da referência

A busca funciona na raiz da Forja sem abrir projeto, construir uma skin ou consultar a memória de edição. A API é `from forja.referencias.busca import buscar, resolver`. A CLI usa as mesmas funções.

```sh
export FORJA_SEM_REDE=1
./f referencia buscar "Dizimador de Galáxia" --idioma pt_BR --top 2 --json
./f referencia buscar "Galaxy Slayer Zed" --idioma en_US --top 2 --miniaturas --json
./f referencia buscar "Odisseia" --top 3 --json
./f referencia buscar "238024" --json
./f referencia render zed/13 --vistas frente,costas,3q,jogo --json
```

O ID reutilizável combina personagem e slot. O campo `id_riot` também pode ser usado diretamente se o cliente oferecer esse número. O resolvedor de render aceita apenas IDs válidos. Um nome parcial retorna candidatos ordenados e um motivo. O agente pode comparar as miniaturas e escolher uma referência plausível antes de solicitar esclarecimento.

## Resultado no catálogo instalado

O catálogo do patch `16.24.8469498+branch.releases-16-24.content.release` continha 9.328 registros de campeões, incluindo slots de base e chromas. A busca pelo nome lembrado, sem campeão e com “Galáxia” no singular, apresentou as seguintes opções.

| ID | ID Riot | Nome pt_BR | Nome en_US | Diferença |
|---|---:|---|---|---|
| zed/13 | 238013 | Zed Dizimador de Galáxias | Galaxy Slayer Zed | Correspondência mais curta, plural no catálogo |
| zed/68 | 238068 | Zed Dizimador de Galáxias Quântico | Quantum Galaxy Slayer Zed | Variante com qualificativo adicional |
| zed/24 | 238024 | Zed Dizimador de Galáxias (Rubi) | Galaxy Slayer Zed (Ruby) | Chroma de zed/13 |

A normalização remove acentos, separa pontuação e ignora caixa. O ranking prioriza um nome exato, permite omitir o campeão e compara fragmentos e grafias aproximadas. Para uma busca sem cor, apresenta primeiro as skins distintas. A opção --idioma escolhe o idioma exibido quando disponível. Os nomes nos dois idiomas participam da busca. As linhas temáticas vêm dos identificadores e etiquetas do catálogo e das traduções locais.

## Procedência e limites

O catálogo em SQLite fornece os nomes ingleses a partir do plugin local padrão, via base/catalogo. A tradução usa o pacote `Plugins/rcp-be-lol-game-data/pt_BR-assets.wad`, entradas `plugins/rcp-be-lol-game-data/global/pt_br/v1/skins.json` e `skinlines.json`. A entrada de skins nesta instalação tinha SHA-256 `a3ac3ffadaa1ee466deb9ba32d0709946c76ee2a17413bdaf037117c0c4d25c9`. A versão corresponde ao arquivo de metadados do jogo instalado, pois o JSON de nomes não declara um patch próprio. Sem igualdade com o patch do catálogo ou na ausência do pacote de tradução, a resposta indica a limitação e mantém os dados do catálogo. O cache de nomes é em memória e depende de caminho, tamanho, modificação, idioma e patch. Nenhum arquivo do jogo é publicado.

O modo offline não tenta downloads. Sem catálogo, prepare `./f base catalogo` com o jogo e os dicionários de hashes disponíveis. A busca por nome dispensa a extração de movimento. Dados de catálogo não garantem que o WAD da skin, o material ou a malha estejam acessíveis.

O campo `tipo` distingue campeão, skin, chroma e etapas alternativas indicadas por questSkinInfo. Os aliases de transformação cobrem Shyvana dragão, Nidalee puma, Elise aranha e Mega Gnar quando os personagens correspondentes existem no catálogo. A busca direta por um personagem secundário desconhecido conserva a categoria incerta forma_ou_invocacao. Um estado de material ou forma dentro do modelo deve ser verificado no render.

## Seleção por atributo

```sh
./f referencia buscar "apêndices dorsais articulados" --top 3 --json
./f referencia comparar rakan/5 janna/67 morgana/80 --vistas costas,3q --json
FORJA_SEM_REDE=1 .venv/bin/python -m testes.teste_busca_visual
```

A pré-seleção dorsal exige medidas de cadeias da extração. Busca asas de pelo menos quatro gomos na corrida de corpo inteiro, com giro e amplitude da ponta acima de cinco graus. Exclui a base, os chromas, as cadeias nomeadas como cabelo ou cabeça e as entradas sem malha. A ordenação privilegia mais gomos e mostra um exemplo por campeão. O resultado real encontrou 339 observações elegíveis em 23 campeões. As três primeiras sugestões foram Rakan Guardião Estelar, Janna Congregação das Bruxas e Morgana Florescer Espiritual. A etiqueta de asa é um indício derivado do rig. Abra as imagens para confirmar a posição dorsal, examine a ancoragem e compare os quadros para avaliar a articulação. Apêndices classificados como outros tipos ficam fora desse filtro.

Os quatro testes reproduzíveis usam um catálogo SQLite descartável e simulam o leitor de duas entradas do WAD. Exercitam nomes, formas, chromas, ranking, exclusão de aditivos, seleção por campeão, invalidação de cache, divergência de patch e ausência de base sem rede. A consulta ao WAD real foi executada separadamente.
