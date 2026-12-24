# Vocabulário do catálogo

Este repertório ajuda a descobrir referências sem saber o nome do campeão. Vem da tabela `_FRASES` de [`forja/catalogo_termos.py`](../forja/catalogo_termos.py), que reúne 343 termos de uma palavra, 49 expressões de duas ou mais palavras e 81 conceitos normalizados. Os modos de uso estão em [Descoberta de componentes](CATALOGO.md).

Maiúsculas e acentos são ignorados. As formas abaixo aparecem sem acento, como na tabela do código. Um conceito reconhecido não garante que exista peça com ele na amostra consultada.

## Como escrever um pedido

```sh
./f catalogo buscar "tentáculos nas costas durante a corrida" --pecas --json
./f catalogo buscar "apêndices dorsais articulados" --pecas
./f catalogo buscar "tentáculos visíveis durante a habilidade, sem VFX"
./f catalogo buscar "tentáculos" --localizacao costas --acao run --excluir vfx
./f catalogo buscar "apêndices" --comportamento "movimento orgânico"
./f catalogo buscar "asas" --implementacao malha
./f catalogo buscar "tentáculos na habilidade E"
```

A ação precisa vir acompanhada de uma peça, localização, implementação ou comportamento. `buscar "corrida"` sozinho é recusado. A busca aceita uma ação por consulta.

## Negação e ligação

As palavras que negam o que vem depois são `except`, `exceto`, `excluindo`, `excluir`, `menos`, `nao`, `nem`, `not`, `salvo`, `sem`, `tirando`, `without`.

As palavras `e`, `ou`, `nem`, `and` e `or` podem estender a exclusão anterior. Repita `sem` quando quiser excluir depois de uma vírgula e confira `filtros.avisos`. As formas negativas das tabelas já trazem o sentido invertido. Negar uma forma negativa, como em `sem estar escondidos`, volta a pedir o conceito.

Palavras de ligação como `de`, `na`, `durante`, `com`, `peça` e `componente` não viram filtro. `movimento`, `aparência`, `aspecto` e `visual` só servem de apoio quando acompanham um conceito compatível.

## Teclas e variantes de ação

Depois de `habilidade`, `magia`, `spell`, `skill`, `ability` ou outra forma de `spell`, as teclas `Q`, `W`, `E` e `R` indicam `spell1` a `spell4`. Os números de 1 a 4 fazem o mesmo. Uma tecla solta como `no R` não é reconhecida. Para a letra `E`, escreva-a maiúscula ou no fim da frase, para que não seja lida como a conjunção.

Nomes de variante começam por `run`, `idle`, `attack`, `ataque`, `spell`, `habilidade`, `walk` ou `death`, seguidos de número ou sublinhado. São exemplos `attack1`, `spell4_dash` e `run_base`. A família `attack` aceita variantes. `attack1` exige a variante identificada.

## Exclusão de ações e invocações

Em `buscar`, excluir uma ação ou `invocações` deixa a expressão sem resolução e interrompe a consulta estrita. A exclusão de invocações vale apenas em `investigar`.

```sh
./f catalogo investigar NOME --componente tentaculo --acoes idle,run,attack,spell --excluir recall,invocacoes
```

Em `investigar`, `--excluir` e `--componente` não passam pela tradução de frases. Use `invocacoes` no plural e sem acento. Entre as ações, só `recall` é aceito em `--excluir`. Para deixar outra ação de fora, omita-a em `--acoes`.

## Nomes técnicos

Uma palavra da frase que não está na tabela ainda passa pelas regras de nomes dos arquivos. `L_WhipA` é lido como `chicote` e `feather` como `asa`, com aviso. Essas regras não entram na contagem acima. Os padrões completos, em expressão regular, são os seguintes.

```text
tentaculo          tent[ai]c(?:l|ul)\w*|tendril\w*|tent(?= (?:[a-z]{1,2}|\d+)\b)
chicote            whips?|lash|lashers?
corrente           chain(?:s|ed)?
asa                [lrm]?wings?|winghair|(?<!head )(?<!hat )feathers?
cauda              [lrm]?tails?|tailspin
garra              [lrm]?claws?
chifre             [lrm]?horns?
mandibula          jaws?
capa               [lrm]?cape(?:s|fog|armor)?|cloaks?|mantles?
faixa              ribb?ons?|sash(?:es)?|(?:head)?scar(?:f|fs|ves)
cabelo             (?:[lrm]|back|head|wing|side|front)?hair\w*|braids?|pony|ponytails?|bangs?(?! hit)
tecido             (?:loin)?cloth(?:s|es|ing)?|colth|skirt\w*|robes?|sleeves?|dress(?:es)?|coats?|coattails?|jackets?|jackettails?|tassels?|tassles?
armadura           (?:cape)?armou?r(?:s|ed)?|pauld(?:rons?)?
membro_extra       extra\b.*\b(?:arm|leg)s?|limbs?|appendages?
flutuante          float\w*|orbit(?:s|al|ing)?
suspenso           pendants?|dangl\w*
costas             dorsal|back|spines?|back(?:hair|pack|board|legs|mis|tar)|bagback
bracos             arms?|forearms?|elbows?|wrists?|wristbow
cabeca             (?:fore|ulti|initial|buff)?heads?|head(?:gear|band|dress|scarf|scarves|phones|hair|f)|skulls?
metalico           metals?|metallic|steel|gold(?:en)?
cristalino         crystal\w*|gems?|gemstones?
organico           flesh\w*|organic|vines?
biomecanico        biomech\w*
translucido        transluc\w*|transpar\w*
emissivo           glow|emiss\w*
espectral          ghost\w*|spectr\w*
energetico         energy\w*
fluido             fluids?|water\w*|underwater|liquids?|slim(?:e|es|y)
cosmico            cosmic\w*|galax\w*|planets?|darkstar
rastro             trails?
fumaca             smok\w*
fogo               fire(?!fly)\w*|(?:wild|fox)fire|flam(?:e|es|ing)|flamethrower
eletricidade       lightnings?|electric\w*
impacto            impacts?|(?:on|global|direct|ground)?hits?|hitsound
transformacao      (?:un)?transform\w*|morph\w*
materializacao     materializ\w*|(?:re)?spawn(?:s|ed|er|ing)?
desmaterializacao  vanish\w*|despawn\w*|dematerializ\w*
dissolucao         dissol\w*
espinho            (?:hate)?spikes?|spikedshell|thorn(?:s|y)?
arma               weapons?|wepon|(?:deamon)?swords?|(?:gun)?blades?|scythes?
```

`--modo parcial` procura dentro dos nomes os fragmentos com mais de dois caracteres que continuem sem leitura. É uma escolha explícita e produz mais falsos positivos.

## Lista completa

### Peças e componentes

| Conceito | Formas aceitas | Formas negativas |
|---|---|---|
| `tentaculo` | `tendril`, `tendrils`, `tentacle`, `tentacles`, `tentacular`, `tentaculares`, `tentaculo`, `tentaculos` | — |
| `chicote` | `chicote`, `chicotes`, `whip`, `whips` | — |
| `apendice` | `apendice`, `apendices`, `appendage`, `appendages` | — |
| `corrente` | `chain`, `chains`, `corrente`, `correntes` | — |
| `cauda` | `cauda`, `caudas`, `rabo`, `rabos`, `tail`, `tails` | — |
| `asa` | `asa`, `asas`, `wing`, `wings` | — |
| `garra` | `claw`, `claws`, `garra`, `garras` | — |
| `chifre` | `chifre`, `chifres`, `horn`, `horns` | — |
| `mandibula` | `jaw`, `jaws`, `mandibula`, `mandibulas` | — |
| `espinho` | `espinho`, `espinhos`, `spike`, `spikes`, `thorn`, `thorns` | — |
| `arma` | `arma`, `armas`, `weapon`, `weapons` | — |
| `tecido` | `cloth`, `pano`, `panos`, `tecido`, `tecidos` | — |
| `capa` | `capa`, `capas`, `cape`, `capes`, `cloak`, `cloaks`, `manto`, `mantos` | — |
| `faixa` | `faixa`, `faixas`, `ribbon`, `ribbons`, `sash` | — |
| `cabelo` | `cabelo`, `cabelos`, `hair` | — |
| `armadura` | `armadura`, `armaduras`, `armor`, `armour` | — |
| `membro_extra` | `braco extra`, `bracos extras`, `extra limb`, `extra limbs`, `membro extra`, `membro_extra`, `membros extras` | — |
| `suspenso` | `suspenso` | — |

### Aparência e matéria

| Conceito | Formas aceitas | Formas negativas |
|---|---|---|
| `cosmico` | `cosmic`, `cosmica`, `cosmicas`, `cosmico`, `cosmicos` | — |
| `metalico` | `metal`, `metalica`, `metalicas`, `metalico`, `metalicos` | — |
| `organico` | `aparencia organica`, `aspecto organico`, `forma organica`, `formas organicas`, `organic`, `organic look`, `organica`, `organicas`, `organico`, `organicos`, `textura organica`, `visual organico` | — |
| `cristalino` | `cristais`, `cristal`, `cristalina`, `cristalinas`, `cristalino`, `cristalinos`, `crystal` | — |
| `translucido` | `translucida`, `translucidas`, `translucido`, `translucidos`, `transparente`, `transparentes` | — |
| `espectral` | `espectrais`, `espectral` | — |
| `energetico` | `energetica`, `energeticas`, `energetico`, `energeticos`, `energia` | — |
| `emissivo` | `brilhante`, `brilhantes`, `brilho`, `brilhos`, `emissao`, `emissiva`, `emissivas`, `emissivo`, `emissivos` | — |
| `biomecanico` | `biomecanico` | — |
| `rastro` | `rastro`, `rastros`, `trail` | — |
| `impacto` | `hit`, `impacto`, `impactos` | — |
| `fogo` | `fire`, `flame`, `fogo` | — |
| `fumaca` | `fumaca`, `smoke` | — |
| `eletricidade` | `eletricidade`, `lightning` | — |
| `fluido` | `agua`, `fluid`, `fluida`, `fluidas`, `fluido`, `fluidos`, `liquida`, `liquidas`, `liquido`, `liquidos` | — |

### Localização

| Conceito | Formas aceitas | Formas negativas |
|---|---|---|
| `costas` | `back`, `costas`, `dorsais`, `dorsal` | — |
| `bracos` | `antebraco`, `antebracos`, `arm`, `arms`, `braco`, `bracos`, `mao`, `maos` | — |
| `cabeca` | `cabeca`, `cabecas`, `head`, `pescoco` | — |
| `ombros` | `ombro`, `ombros`, `shoulder`, `shoulders` | — |
| `quadril` | `cintura`, `hip`, `pelvis`, `quadril` | — |
| `pernas` | `coxa`, `coxas`, `joelho`, `joelhos`, `leg`, `legs`, `pe`, `perna`, `pernas`, `pes` | — |
| `tronco` | `peito`, `torso`, `tronco` | — |
| `indeterminada` | `indeterminada` | — |

### Implementação

| Conceito | Formas aceitas | Formas negativas |
|---|---|---|
| `esqueleto` | `articulada`, `articuladas`, `articulado`, `articulados`, `bone`, `bones`, `esqueleto`, `osso`, `ossos` | — |
| `malha` | `malha`, `malhas`, `mesh`, `submalha`, `submalhas` | — |
| `material` | `materiais`, `material` | — |
| `vfx` | `efeito`, `efeito visual`, `efeitos`, `efeitos visuais`, `particle`, `particles`, `particula`, `particulas`, `sistema de particulas`, `sistemas de particulas`, `vfx` | — |
| `forma` | `forma` | — |

### Comportamento

| Conceito | Formas aceitas | Formas negativas |
|---|---|---|
| `ondulacao` | `onda`, `ondas`, `ondulacao`, `ondulacoes`, `ondulam`, `ondulando`, `ondulante`, `ondulantes`, `propagacao`, `wave` | — |
| `oscilacao` | `oscilacao`, `oscilacoes`, `oscilam`, `oscilando`, `oscilante`, `oscilantes` | — |
| `inercia` | `arrasto`, `inercia`, `inercial` | — |
| `torcao` | `torcao`, `torcoes`, `twist` | — |
| `elasticidade` | `elastica`, `elasticas`, `elasticidade`, `elastico`, `elasticos`, `extensiveis`, `extensivel` | — |
| `independente` | `independente`, `independentes`, `propria` | — |
| `segmentado` | `segmentada`, `segmentadas`, `segmentado`, `segmentados` | — |
| `flutuante` | `flutuam`, `flutuando`, `flutuante`, `flutuantes` | — |
| `queda` | `queda`, `quedas` | — |
| `transformacao` | `transformacao`, `transformacoes` | — |
| `visivel` | `a mostra`, `aparece`, `aparecem`, `aparecendo`, `visible`, `visiveis`, `visivel` | `escondida`, `escondidas`, `escondido`, `escondidos`, `hidden`, `invisiveis`, `invisivel`, `oculta`, `ocultas`, `oculto`, `ocultos` |
| `distorcao` | `distorcao`, `distorcoes` | — |
| `dissolucao` | `dissolucao`, `erosao` | — |
| `squash_stretch` | `compressao e extensao`, `squash and stretch`, `squash_stretch` | — |
| `sobreposicao` | `acao sobreposta`, `overlapping action`, `sobreposicao` | — |
| `follow_through` | `follow through`, `follow_through` | — |
| `desmaterializacao` | `desmaterializacao` | — |
| `materializacao` | `materializacao` | — |
| `movimento_organico` | `animacao organica`, `jeito organico`, `maneira organica`, `modo organico`, `move de forma organica`, `movem de forma organica`, `movendo de forma organica`, `mover de forma organica`, `movimentacao organica`, `movimento fluido`, `movimento natural`, `movimento organico`, `movimento_organico`, `movimentos fluidos`, `movimentos organicos`, `organic motion`, `organic movement`, `organicamente` | `movimento nao organico`, `movimentos nao organicos` |
| `secundario` | `movimento secundario`, `movimentos secundarios`, `secondary motion`, `secundario` | — |

### Ações

| Conceito | Formas aceitas | Formas negativas |
|---|---|---|
| `emote` | `emote`, `emotes` | — |
| `critico` | `ataque critico`, `ataques criticos`, `critical`, `critico` | — |
| `renasce` | `renasce`, `renascendo`, `renascimento` | — |
| `walk` | `anda`, `andam`, `andando`, `andar`, `caminhada`, `caminhando`, `walk`, `walking` | — |
| `run` | `corre`, `correm`, `correndo`, `correr`, `corrida`, `run`, `running` | — |
| `attack` | `ataca`, `atacam`, `atacando`, `atacar`, `ataque`, `ataque basico`, `ataques`, `ataques basicos`, `attack`, `golpe`, `golpes` | — |
| `death` | `death`, `morre`, `morrendo`, `morrer`, `morte` | — |
| `spell` | `ability`, `conjurando`, `habilidade`, `habilidades`, `magia`, `magias`, `skill`, `spell`, `spells` | — |
| `spell3` | `spell3` | — |
| `recall` | `recall`, `retorno a base` | — |
| `spell4` | `spell4`, `suprema`, `ult`, `ultimate` | — |
| `idle` | `idle`, `parada`, `paradas`, `parado`, `parados`, `repouso` | — |
| `spell2` | `spell2` | — |
| `spell1` | `spell1` | — |

### Somente exclusão

| Conceito | Formas aceitas | Formas negativas |
|---|---|---|
| `invocacoes` | `invocacao`, `invocacoes` | — |

## Limites e respostas vazias

| Situação | Sinal na resposta | O que significa | O que fazer |
|---|---|---|---|
| Expressão não resolvida | `estado: expressao_desconhecida` e `filtros.nao_resolvidos` | A frase não foi entendida por inteiro e a busca não examinou peças | Reformule com as formas acima |
| Ação sem cobertura | `estado: acao_sem_cobertura` | Nenhuma entrada da ação foi examinada no recorte | Indexe IDs específicos para a ação ou consulte sem ela |
| Ausência na amostra | `estado: sem_correspondencia` | Houve entradas examinadas e nenhuma atendeu aos filtros | Confira `exclusoes` e `recusas` e amplie a consulta |

Nenhuma das três situações prova que a peça não existe no jogo. A tradução cobre português e algumas formas em inglês, não qualquer frase. A aparência vem do nome e o comportamento vem de estimativas sobre as medidas. Confirme as referências por imagem e sequência.
