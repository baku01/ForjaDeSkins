<div align="center">

<img src="docs/img/icone.svg" alt="Ícone da Forja de Skins: um F dourado diante de um anel azul" width="128" height="128">

# Forja de Skins

**O framework que um modelo de IA usa para criar skins de League of Legends.**<br>
Você pede. Ele lê os arquivos do jogo, muda malha, textura, animação e efeitos, e entrega o `.fantome`.

![Plataforma](https://img.shields.io/badge/plataforma-macOS-555)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776ab?logo=python&logoColor=white)
![Rust](https://img.shields.io/badge/Rust-n%C3%BAcleo-b7410e?logo=rust)
![Claude Code](https://img.shields.io/badge/Claude%20Code-skills-d97757)
![Codex](https://img.shields.io/badge/Codex-AGENTS.md-444)

[Instalação](#instalação) · [Uso](#uso) · [Como funciona](#como-funciona) · [O que o modelo recebe](#o-que-o-modelo-recebe) · [Configuração](#configuração) · [Desenvolvimento](#desenvolvimento)

<br>

<img src="docs/img/capa.png" alt="Os quatro comandos que levam uma skin da Annie do jogo ao pacote, a etapa de animação em código e a pasta do projeto" width="900">

<sub>Trechos da saída real dos comandos que o modelo roda, com o <a href="modelos/exemplo/README.md">exemplo da Annie</a>.</sub>

</div>

## Visão geral

Um modelo de IA sabe programar, mas não sabe ler um arquivo da Riot, não vê o que animou e tende a dizer
"pronto" cedo demais. A Forja resolve essas três coisas e deixa a criação com ele.

| Quem | Faz o quê |
|---|---|
| **Você** | pede a skin, manda referências, julga o resultado e testa no jogo |
| **O modelo** | escreve as quatro etapas em Python, roda os comandos, abre as imagens e corrige |
| **A Forja** | lê e grava os formatos do jogo, desenha a prévia ao lado do original, mede defeitos e barra o "pronto" sem prova |

- **Instruções prontas:** `AGENTS.md` e 13 skills, uma para cada tipo de pedido ou queixa.
- **Olhos:** folhas de quadros, vídeos e efeitos na câmera do jogo, sempre contra o original.
- **Varredura:** todo quadro de todo clipe que o jogo toca é medido, sem amostra. O defeito sai com nome, quadro e número.
- **Portão:** o modelo só pode mostrar uma versão depois de comparar, criticar e reconstruir.
- **Base de conhecimento:** 28.133 animações e 33.516 efeitos da Riot medidos, para ele consultar em vez de adivinhar.
- **Parte da skin da Riot:** malha, ossos, pintura e clipes mudados por partes, sem gerar um personagem do zero.

**O que ela não faz:** não garante bom gosto. Conte com algumas voltas até a skin ficar do seu jeito.

### Quanto tempo leva

Tempo de máquina, medido com uma skin do Zed de 86 clipes num Mac de 8 núcleos:

| Passo | Tempo |
|---|---|
| construir tudo, com a varredura de 7.517 quadros | 1 a 2 min |
| refazer só a etapa que mudou | cerca de 30 s |
| empacotar o `.fantome` | 8 s |
| investigar e validar um pedido | 1 a 2 min |
| medir o jogo inteiro para o [acervo](#base-de-conhecimento), opcional e uma vez só | cerca de 1 h |

Para testar no jogo bastam construir e empacotar. Investigar, validar e a crítica são da entrega: uma vez, quando a skin já está como você quer.

## Capturas

O que o modelo vê enquanto trabalha. Saída real, com a skin de exemplo. Na do meio, o golpe foi estragado de propósito.

| Ler o campeão | Conferir contra o original | O portão antes de mostrar |
|---|---|---|
| <img src="docs/img/ossos.png" alt="A árvore de ossos da Annie no terminal" width="290"> | <img src="docs/img/conferir.png" alt="A construção diz que clipe mudou, onde e quanto, e a varredura acusa o braço dentro do tronco: 11 cm, contra 0 no original" width="290"> | <img src="docs/img/portao.png" alt="O portão recusa a versão e diz o que falta" width="290"> |

### O que ele consulta

A base, medida nos arquivos do jogo e explicada em [`base/`](base/README.md). Clique para ampliar.

| **O que há dentro de um campeão** | **A troca entre dois clipes** |
|---|---|
| <a href="docs/img/base/arquivos.png"><img src="docs/img/base/arquivos.png" alt="Malha, esqueleto, textura e clipe da Irelia, e o .bin que liga todos" width="440"></a> | <a href="docs/img/base/troca.png"><img src="docs/img/base/troca.png" alt="Lux passando de parada a correndo em uma reta de 0,2 segundo" width="440"></a> |
| **O tempo de um golpe** | **Os princípios num golpe só** |
| <a href="docs/img/base/golpe.png"><img src="docs/img/base/golpe.png" alt="Sete instantes do ataque da Lux e a duração de cada fase" width="440"></a> | <a href="docs/img/base/principios.png"><img src="docs/img/base/principios.png" alt="O martelo da Poppy: preparo, exagero, peso e acompanhamento" width="440"></a> |
| **A Riot estica o membro no golpe** | **Um efeito é uma pilha de camadas** |
| <a href="docs/img/base/estica.png"><img src="docs/img/base/estica.png" alt="O braço do Jax cresce 46 % no quadro 9" width="440"></a> | <a href="docs/img/base/camadas.png"><img src="docs/img/base/camadas.png" alt="Oito camadas de um impacto da Ahri e o resultado delas juntas" width="440"></a> |
| **Cada papel tem a sua receita** | **Uma skin Ultimate por dentro** |
| <a href="docs/img/base/papeis.png"><img src="docs/img/base/papeis.png" alt="Conjuração, golpe, míssil, impacto, área, indicador, rastro e aura" width="440"></a> | <a href="docs/img/base/ultimate.png"><img src="docs/img/base/ultimate.png" alt="As dez formas da Lux Elementalista e o quanto cada raridade muda de cor" width="440"></a> |

## Instalação

```sh
git clone https://github.com/baku01/ForjaDeSkins.git
cd ForjaDeSkins
./preparar.sh        # ambiente, dependências, núcleo em Rust, provas rápidas e diagnóstico
```

A primeira vez leva de 1 a 3 minutos, fora o download das dependências. Pode repetir sem medo. Num clone novo, aparecem
como "pulado" as provas que precisam do dicionário de nomes, que chega no primeiro `extrair`, ou de uma skin pronta.

### Requisitos

| Precisa | Para quê |
|---|---|
| macOS | os caminhos de Windows e Linux existem, mas ninguém os testou |
| Python 3.11 ou mais novo | se ele vier sem `pip`, instale também o [uv](https://docs.astral.sh/uv) |
| [Rust](https://rustup.rs) | compila o núcleo |
| League of Legends instalado | é de onde saem os arquivos |
| [Blender](https://www.blender.org) | desenha folhas e vídeos, sem abrir janela |
| ffmpeg (opcional) | vídeos |
| 5 GB livres no disco | o clone baixa 340 MB, o primeiro `extrair` mais 300 MB de nomes, e tudo junto ocupa uns 2 GB. Com menos de 1 GB livre a Forja se recusa a rodar, e o próprio macOS cria arquivos de memória de 1 GB |

Para jogar com a skin, você também precisa de um gerenciador de mods, como o
[cslol-manager](https://github.com/LeagueToolkit/cslol-manager) ou o
[LTK Manager](https://github.com/LeagueToolkit/ltk-manager).

## Uso

Você não precisa decorar comando nenhum: quem roda é o modelo. Abra a pasta no Claude Code, no Codex ou em outro agente que
leia o `AGENTS.md`, com permissão para rodar comandos e abrir imagens, e peça com as suas palavras:

```text
Faz uma skin de cavaleiro congelado para o Garen, em cima da skin padrão.
Quero armadura de gelo rachado, a espada soltando neve e um ataque mais pesado.
```

Ele cria o projeto em `skins/`, copia do jogo instalado o que precisa e trabalha por etapas.
Depois, responda ao que ele mostrar do jeito que você falaria com uma pessoa: "a corrida está dura",
"não dá para ver a espada", "gostei do rosto, não mexe mais". Ele registra a frase, procura a causa e
volta com a comparação.

Se você tem fotos de referência, ponha em `skins/NOME/referencias/`. Quando ele disser "pode olhar",
instale o `.fantome` de `skins/NOME/entrega/` e teste na ferramenta de treino: parado, correndo, cada
habilidade, morte e emotes.

Para começar à mão, troque o nome, o campeão e o número da skin:

```sh
./f iniciar minha_skin --campeao annie --skin 0
./f extrair minha_skin     # copia do jogo instalado o que o projeto pede
```

O [passo a passo](docs/PASSO_A_PASSO.md) vai dali até o pacote, e o [exemplo da Annie](modelos/exemplo/README.md) já roda inteiro.
Para continuar um pedido em outra sessão, veja [Retomada](docs/RETOMADA.md).

## Visualizador

Mostra a sua skin ao lado da original, no mesmo clipe, no mesmo quadro e com a mesma câmera.

<img src="docs/img/visor.jpg" alt="O visualizador com a skin de exemplo à esquerda e a Annie original à direita, no quadro 21 do ataque. Embaixo, a lista de achados aponta o braço dentro do tronco" width="900">

<sub>O exemplo da Annie com o golpe estragado de propósito. Um clique no achado levou os dois lados ao quadro 21.</sub>

| Chegar perto do defeito | Escolher entre todas as skins do jogo |
|---|---|
| <a href="docs/img/visor_perto.jpg"><img src="docs/img/visor_perto.jpg" alt="Os dois lados aproximados no tronco: à esquerda a mão some dentro do corpo, à direita ela está estendida" width="440"></a> | <a href="docs/img/visor_skins.jpg"><img src="docs/img/visor_skins.jpg" alt="A lista de personagens aberta, com a skin em edição no topo, e as juntas desenhadas sobre os dois corpos" width="440"></a> |

- **Para abrir:** dois cliques em `Abrir Visor.command`, na raiz. Já editando um projeto, `./f visualizar --ao-vivo NOME`. Rode `./preparar.sh` uma vez antes.
- **Chegar perto:** arrastar gira os dois lados; a roda aproxima no que está sob o ponteiro, e a tela passa a seguir aquela junta em qualquer quadro.
- **`Achados`:** a lista da varredura. Um clique leva à parte, ao clipe, ao quadro e à câmera do defeito.
- **`Copiar quadro`:** põe em uma linha a skin, o clipe, o quadro e a câmera. É o que mandar a quem edita.
- **Ao vivo:** o que o modelo grava aparece sem recarregar a página.
- **`.fantome`:** use `Importar` ou arraste o arquivo para comparar um pacote pronto.

Pontos, ligações, trajetória, métricas, atalhos e limites em [Comandos](docs/COMANDOS.md#visualizador).

## Como funciona

```mermaid
flowchart LR
    JOGO["Jogo instalado<br>(só leitura)"] -->|"./f extrair"| ORIG["original/"]
    subgraph Etapas["O que o modelo escreve"]
        direction TB
        E1["01_malha.py"] --> E2["02_textura.py"] --> E3["03_animacao.py"] --> E4["04_efeitos.py"]
    end
    ORIG --> E1
    E4 -->|"./f construir"| PAC["trabalho/pacote"]
    PAC --> VER["folha · tela · video<br>revisar · ritmo · conferir"]
    VER -->|"ainda não"| E1
    VER -->|"./f empacotar"| FAN["entrega/*.fantome"]
```

1. **`extrair`** copia do jogo só o que a ficha pede e o que a skin usa de outras pastas: animações, efeitos e as texturas deles. O jogo nunca é alterado.
2. **`construir`** roda as etapas em ordem. Cada uma lê o original, muda e grava em `trabalho/pacote`.
   Uma etapa refeita envelhece as seguintes: use `--desde 03` para refazer dali em diante. No fim, diz o que a
   edição mudou de fato e faz a [varredura](#a-varredura).
3. **`folha`, `tela` e `video`** desenham a versão nova e a da Riot, nos mesmos quadros e na câmera do jogo.
4. **`revisar`, `ritmo` e `conferir`** procuram defeito. Elas não dão nota: estar na faixa da Riot não
   quer dizer que ficou bom.
5. **`empacotar`** põe no `.fantome` só o que mudou, reabre o arquivo e compara byte a byte.

## O que o modelo recebe

Ele começa pelo [`AGENTS.md`](AGENTS.md) e abre uma skill por vez. Esta seção é um mapa, não um roteiro.

Todo comando explica as próprias opções com `./f COMANDO --help`. A lista completa está em
[COMANDOS.md](docs/COMANDOS.md).

### Olhar

| Quero ver | Comando |
|---|---|
| a versão nova e a original, em todos os ângulos | `./f folha NOME run:0,8 --contra --vistas todas` |
| o que aparece na câmera do jogo | `./f tela NOME run:0,4,8` |
| vídeo lado a lado, em câmera lenta | `./f video NOME run --lento 3` |
| a troca entre dois clipes | `./f video NOME --emenda idle1:0-20 run:0-40` |
| um efeito, original em cima e novo embaixo | `./f vfx NOME Q_tar` (os das habilidades pedem `ligados` no `skin.toml`) |
| corpo e efeito juntos | `./f cena NOME attack1:0,4,8 --contra` |

### Conferir

| Quero saber | Comando |
|---|---|
| defeito em qualquer quadro (malha rasgada, mão dentro do corpo, língua que fura o queixo, giro, salto), com fotos | `./f revisar NOME --fotos 12` |
| o que uma peça ou um osso arrasta, antes de mexer nele | `./f inspecionar NOME --impacto ALVO` |
| se o golpe prepara, bate e segura | `./f ritmo NOME` |
| se o movimento é suave | `./f arcos NOME run` |
| se alguma peça atravessa outra, ou a textura estica | `./f colisao NOME` · `./f esticamento NOME` |
| onde a pele estica ou torce, quadro a quadro | `./f acervo deformacao NOME --acao Q` ([guia](docs/DEFORMACOES.md)) |
| se a cor se lê no mapa | `./f estilo NOME --pose idle1:0` |
| do que cada efeito é feito | `./f inventario NOME` |

### A varredura

`construir`, `revisar` e `validar` medem todo quadro de todo clipe que o jogo toca, inclusive os que a skin pega emprestados da skin base. Cada achado traz o número do original e até
onde vão os clipes da Riot, numa amostra de 4.771 clipes de 173 campeões.

| A linha diz | Quer dizer |
|---|---|
| `DEFEITO` | demonstrado e além do original. Trava a entrega |
| `NÃO VISTO` | faltou arquivo ou não deu para medir. Trava também |
| `conferir` | fora do comum. Decide quem edita, com o número ao lado |

<img src="docs/img/varredura.png" alt="A Annie em dois ângulos com o braço dentro do tronco, e a original nos mesmos dois ângulos com o braço estendido" width="900">

<sub>A imagem que sai junto com o achado: a edição em dois ângulos, com o braço enfiado no corpo de propósito, e a original nos mesmos ângulos e quadro.</sub>

**Quanto confiar.** Pusemos de propósito 1.353 defeitos em ataques de 158 campeões, e ela acusou cerca de 97%. O ponto fraco é a mão que salta num quadro só no meio do golpe: metade passa.
No outro sentido, a animação da skin base em outra malha da própria Riot sai como `DEFEITO` em 1 de cada 15 clipes, quase sempre por saia larga, chapéu ou arma que estica. Abra a imagem antes
de corrigir. Ela não vê textura, efeito, nem o que acontece entre dois quadros. [Regras e limites](docs/VALIDACAO.md#varredura).

### Skills

Ficam em `.agents/skills/`.

| Tarefa | Skill |
|---|---|
| começar ou continuar uma skin | `criar-ou-continuar-skin` |
| ler malha, ossos, clipes e efeitos | `entender-arquivos-do-campeao` |
| esculpir, cortar, acertar pesos | `modelar-malha-e-pesos` |
| pintar | `pintar-textura-e-uv` · `escolher-cores-estilo-lol` |
| animar | `animar-corpo` · `animar-rosto-e-semelhanca` · `animar-tentaculo-pano-asa-cabelo` |
| criar efeitos | `fazer-efeitos-de-habilidade` |
| julgar | `achar-defeitos-nos-clipes` · `criticar-antes-de-mostrar` · `comparar-com-a-riot` |
| entregar | `conferir-e-empacotar` |

O [fluxo de validação](docs/VALIDACAO.md) liga cada pedido à versão inicial, aos critérios de comparação,
à crítica das imagens e ao pacote conferido. O comando `./f estado pode NOME` aponta o que ainda falta.
Passar por tudo não prova que a animação ficou boa: isso se julga olhando, e no jogo.

A validação separa três provas, do pedido, da qualidade do todo e das regressões. A crítica tem uma passagem cega,
sem a sua queixa, e outra informada, pelo mesmo revisor. Toda comparação consulta antes o catálogo local e é
recusada sem registro. Uma queixa vira critério com número sempre que a varredura ou as proporções a medem. Nas provas
automáticas o caminho vai até o fim; o julgamento dentro do jogo é seu. O [manual de decisão](docs/DECISAO.md) mostra como
ensaiar uma mudança em cópia antes de aceitá-la.

### Base de conhecimento

O [catálogo de componentes](docs/CATALOGO.md) encontra referências sem exigir nome de campeão. Comece pela peça
e acrescente onde ela fica, a ação ou o comportamento.

```sh
./f catalogo buscar "tentáculos"
./f catalogo buscar "tentáculos nas costas durante a corrida" --pecas --json
./f catalogo semelhantes NOME --componente tentaculo
```

`--pecas` mostra também as alternativas de cada ID, as recusas e as posições no ranking. A
[lista completa de termos](docs/VOCABULARIO_CATALOGO.md) traz as formas aceitas, as negações e os limites. Uma
busca sem resultado não prova que a peça não exista no jogo.

`./f acervo` inventaria os slots e responde pedidos como um braço mais longo, com evidências e lacunas. Num clone novo, as
medidas do jogo inteiro ainda não existem. São opcionais: `./f catalogo indexar --todos` e `./f acervo indexar --todos` as fazem uma vez, num núcleo só e com
5 GB livres. O segundo para se você abrir uma partida, e os dois retomam com o mesmo comando.

A busca do catálogo tem um ranking por perspectiva, ligado com `--ranking novo`. O lote local de 24/12 alcançou 392
entidades e 15.329 slots, mas várias propriedades seguem incompletas ou sem suporte, como efeitos, materiais, contato entre
superfícies e inspeção no cliente. [Resultados e limites](docs/CATALOGO.md#rodada-real-de-24122026).

A busca serve para descobrir referências e não valida nenhuma edição. Para conferir uma skin alterada, siga a
[investigação e validação](docs/VALIDACAO.md).

**Como a Riot anima e faz efeitos** · [Ler o PDF](docs/pesquisa/FORJA_ANIMACAO_E_VFX.pdf) · [Abrir os slides](docs/pesquisa/FORJA_ANIMACAO_E_VFX.pptx)

O estudo reúne observações de animação, cor e efeitos. Compare as medidas com o clipe e a variante em questão.
As faixas descrevem as amostras estudadas e não estabelecem regras oficiais da Riot.

`base/` guarda o que foi medido nos arquivos do jogo (patch 16.24), com a origem de cada número.

| Dúvida | Onde |
|---|---|
| visão geral e índice | [base/README.md](base/README.md) |
| o que o motor faz com um clipe | [MOTOR.md](base/MOTOR.md) · [TRANSICOES.md](base/TRANSICOES.md) |
| como o corpo se move | [PRINCIPIOS.md](base/PRINCIPIOS.md) · [VIRADAS.md](base/VIRADAS.md) · [DEFORMACAO.md](base/DEFORMACAO.md) |
| cabelo, capa, cauda e asa | [SECUNDARIOS.md](base/SECUNDARIOS.md) |
| como um efeito é montado | [VFX.md](base/VFX.md) |
| cor e contraste com o mapa | [COR.md](base/COR.md) |
| quanto confiar nos números | [PERCEPCAO.md](base/PERCEPCAO.md) |

O catálogo, as medidas e as curvas por quadro vêm compactados em [base/metricas](base/metricas).
O preparo restaura os dois bancos ausentes. Para fazer isso separadamente, use
`./f base restaurar` e confira com `./f base recursos`. Reserve 1 GB livre.
As [consultas](docs/CONSULTA.md) funcionam offline com os dados disponíveis.
Renderizar modelos ainda requer os arquivos locais do jogo. Veja a [procedência](docs/RECURSOS.md).

### Exemplo

[`modelos/exemplo/`](modelos/exemplo/README.md) tem uma peça nova com osso próprio, uma textura, um ataque e um efeito da
Annie que rodam do começo ao fim, e o que deu errado ao fazê-los.

## Segurança e privacidade

- **O jogo nunca é alterado.** A Forja só lê a pasta dele. Não toca no processo, na memória nem no anticheat.
- **Nenhum arquivo do jogo está aqui.** Cada pessoa extrai do próprio. As imagens de campeões e efeitos
  neste README são desenhos feitos pela Forja, para estudo; os personagens são da Riot Games. O `.gitignore` barra malhas,
  texturas, animações, os bancos de trabalho e os pacotes prontos.
- **A Forja roda na sua máquina.** A rede só é usada para instalar as dependências, para baixar o
  dicionário de nomes do [CommunityDragon](https://raw.communitydragon.org/data/hashes/lol/) e, se você
  pedir, no estudo de vídeos públicos (`forja/base/video.py`).
- **Fotos de referência** ficam em `skins/NOME/referencias/`, que o git ignora. O que o
  modelo abrir, porém, vai para o serviço dele.

## Configuração

Cada skin tem o seu `skin.toml`:

| Campo | O que define |
|---|---|
| `titulo`, `versao`, `autor`, `descricao` | o que aparece no gerenciador de mods |
| `campeao`, `wad` | de onde extrair |
| `extrair` | quais arquivos copiar. O que a skin usa de outras pastas (animações e efeitos) vem sozinho |
| `etapas` | a ordem de `./f construir` |
| `[modelo.*]` | malha, esqueleto, clipes e texturas de cada corpo (campeão, sombra, invocação) |
| `[colisao]` | o que as peças novas (capa, saia, língua) não podem atravessar. Braço, perna, cabeça e tronco já são conferidos |
| `[varredura.intencional]` | defeito apontado que é a intenção: até que valor, em quais clipes e por quê |
| `tambem_em` | leva a mesma skin a outro slot, para quem não tem a original |

Variáveis de ambiente:

| Variável | Para quê |
|---|---|
| `LOL_GAME` | pasta `Game` do League of Legends, se não for achada sozinha |
| `BLENDER` | executável do Blender, se não for achado sozinho |
| `FORJA_HASHES` | pasta do dicionário de nomes, se você já o tem (o que faltar é baixado para lá) |
| `PYTHON` | qual Python o `preparar.sh` usa |
| `FORJA_DISCO` | aceita rodar com menos disco livre, em GB (`FORJA_DISCO=0.5`). Por sua conta |
| `FORJA_SKINS` | outra pasta para os seus projetos, no lugar de `skins/` |
| `FORJA_SEM_REDE` | com `1`, não baixa o dicionário de nomes: usa só o que já está na máquina |

## Desenvolvimento

```sh
./f testar                 # todas as provas, uns 6 minutos
./f testar varredura       # só um módulo; varredura:mao, só as que têm o trecho no nome
./construir_nucleo.sh      # recompila o núcleo em Rust
./f diagnostico            # jogo, Blender, ffmpeg e disco
```

| Pasta | Conteúdo |
|---|---|
| `nucleo/` | Rust: formatos do jogo (WAD, SKN, SKL, ANM, TEX, BIN), física de cadeias, desenho |
| `forja/` | Python: malha, pintura, animação, efeitos, medidas, imagens; `forja/base/` mede o jogo inteiro |
| `modelos/skin/` | o ponto de partida que `./f iniciar` copia |
| `modelos/exemplo/` | etapas prontas da Annie, que rodam |
| `skins/` | as skins feitas aqui |
| `base/` | documentos, resumos em JSON e pesquisa |
| `docs/` | passo a passo, comandos e formatos |
| `.agents/skills/` | instruções por tarefa; `.claude/skills` é um atalho para cá |
| `.claude/agents/`, `.codex/agents/` | o crítico |
| `testes/` | as provas |

Em cada projeto, `original/`, `trabalho/` e `entrega/` são gerados e ficam fora do git, assim como `controle/`, as
imagens e o que guarda as suas falas palavra por palavra, como o `estado.json`. O que vai para o git são o `skin.toml` e os `.py`.

### Limites conhecidos

- **A prévia não é o jogo.** Faltam a luz do mapa, o bloom, os materiais especiais e a física em tempo
  real de capas e caudas.
- **As medidas não julgam qualidade.** Elas acham defeito.
- `arcos`, `qualidade`, `ritmo` e `movimento` usam a velocidade gravada no arquivo. Em clipe com ritmo
  próprio no grafo, o tempo que mostram é outro; `tela` e `video` seguem o ritmo do jogo.
- 255 ossos no total, 256 influências e 65.535 vértices por malha.
- Um patch do jogo pode quebrar uma skin: extraia e construa de novo.
- O pacote de exemplo não foi testado dentro do jogo.

## Licença e aviso

Este repositório é público, mas **não tem licença**: dá para ler e usar o botão de fork do GitHub, e os
demais direitos sobre o código ficam reservados.

Projeto de fã, sem vínculo com a Riot Games nem aprovação dela. League of Legends e seus personagens
pertencem à Riot Games. Skin personalizada só aparece para quem a instala, e o uso é por sua conta e risco.
