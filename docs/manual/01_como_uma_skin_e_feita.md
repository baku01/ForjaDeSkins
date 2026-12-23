# 1. Como uma skin é feita

**No fim deste capítulo você vai saber** dizer em que arquivo mora cada parte de uma skin, e em qual mexer para mudar o que você quer.

## Uma marionete com pele pintada

Pense numa marionete.

- A **malha** (*mesh*) é a pele: milhares de pontos ligados em triângulos.
- O **esqueleto** (*skeleton*, *rig*) são as varetas por dentro. Ninguém vê os ossos no jogo.
- Os **pesos** (*skin weights*) dizem qual vareta puxa cada ponto da pele.
- A **textura** (*texture*) é a pintura, feita numa folha quadrada e enrolada na malha.
- O **clipe** (*animation clip*) é a partitura: onde cada osso está em cada instante.
- O **grafo de animação** (*animation graph*) é o maestro: decide qual clipe toca e como um passa para o outro.
- O **efeito** (*VFX*, partículas) é tudo que brilha, voa ou suja o chão.
- O **pacote** é a caixa em que tudo isso viaja.

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Quatro painéis: malha, esqueleto, textura e clipe da Irelia. <!--figura img/r_arquivos.png-->
*Compare o segundo painel com o terceiro: cada linha dourada é um osso e cada ponto claro, uma junta. Alguns pontos ficam soltos: são as lâminas, que não se prendem ao corpo.*

## O que cada arquivo guarda

![Diagrama: BIN da skin aponta para malha e textura; BIN de animação aponta para os clipes; tudo dentro do WAD](img/pecas.svg)
*Siga as setas. Os BIN não contêm a malha nem o movimento: contêm o endereço deles e as regras de uso.*

| Arquivo | Nome por extenso | Guarda | Mexa aqui para |
|---|---|---|---|
| `.skn` | malha com pele | pontos, triângulos, normais, UV e até 4 pesos por ponto, em grupos chamados *submeshes* | mudar a forma: chifre, capa, armadura |
| `.skl` | esqueleto | ossos, pai de cada um, pose de repouso | dar osso a uma parte nova |
| `.anm` | animação | posição, giro e escala de cada osso, por quadro | mudar o movimento |
| `.tex` | textura | imagem comprimida, com cópias menores para longe (*mipmaps*) | mudar a pintura |
| `.bin` | propriedades | materiais, efeitos, grafo de animação, física, listas | mudar cor de efeito, tempo de mistura, evento |
| `.wad.client` | pacote do jogo | todos os outros, achados por um código do caminho | nada: a Forja monta outro por cima |

*Extraído.* Três detalhes que evitam horas perdidas:

1. **Submesh é o menor pedaço que o jogo sabe esconder.** A espada que some no recall é uma submesh. Se você quer que uma peça apareça só às vezes, ela precisa ser uma.
2. **O peso não aponta direto para o osso.** Aponta para uma lista de ossos usados pela pele (*influences*), que mora no `.skl`. Trocar a ordem dos ossos quebra a pele inteira. Osso novo entra no fim, e a Forja faz isso por você.
3. **No WAD os nomes viram códigos** (*hash*). O caminho `assets/characters/annie/...` vira um número. Por isso uma letra errada no caminho não dá erro nenhum: o jogo só não acha o arquivo e mostra o antigo.

## Pele presa ao osso

![Dois cotovelos: com peso duro a pele rasga na dobra; com peso repartido fica redonda](img/pesos.svg)
*Olhe a parte de baixo da dobra. Com cada ponto preso a um osso só, abre um buraco. Perto da junta, os pontos precisam obedecer aos dois.*

A conta que o jogo faz se chama *linear blend skinning*: cada osso diz onde o ponto deveria ir, e o resultado é a média pesada. É rápida, e tem um defeito conhecido: torça o antebraço 180 graus e o pulso afina como papel de bala ([a explicação completa, em inglês](https://skinning.org/direct-methods.pdf)). O remédio é repartir a torção por mais de um osso, ou não torcer tanto.

## Pintura enrolada

![O mesmo quadradinho na malha e na folha de textura](img/uv.svg)
*O quadradinho laranja é o mesmo nos dois lados. O endereço dele na folha se chama UV.*

Dois braços podem usar o mesmo pedaço da folha. É comum, economiza espaço e tem um preço: o que você pintar num aparece no outro.

## O que toca quando

O jogo nunca pede "o arquivo annie_attack1.anm". Ele pede "Attack1", e o grafo responde qual arquivo é, com que mistura entra, que efeito solta e em que quadro. Um clipe novo com nome novo **não toca** se ninguém o puser no grafo.

![Uma parte do grafo: Idle1, Run, Attack1 e os clipes de passagem entre eles](img/grafo.svg)
*Um grafo de verdade tem de vinte a mais de cem clipes. As caixas laranja são clipes que ninguém pede pelo nome: o jogo as põe no meio de uma troca. O capítulo 6 trata delas.*

## O pacote

O `.fantome` é um arquivo zip com os arquivos mudados e uma ficha. Um gerenciador de mods o coloca por cima do jogo sem tocar nos arquivos originais. **Nunca** escreva na pasta do jogo.

Skin personalizada aparece só no seu computador. A Riot não autoriza todo uso, e as regras mudam: leia a política atual antes de instalar ou distribuir. Não distribua modelos nem texturas da Riot.

## Exercício

Abra a loja do jogo e escolha uma skin lendária. Escreva, para cada novidade que você vê, em que arquivo ela mora: a asa nova, o cabelo que balança, o brilho da espada, a corrida diferente, o som. Se ficou em dúvida entre dois, provavelmente são os dois. *(Asa nova: malha, esqueleto, textura e todos os clipes.)*
