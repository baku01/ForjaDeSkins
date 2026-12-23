# 13. Como conferir

**No fim deste capítulo você vai saber** que imagem abrir primeiro, o que cada medida quer dizer e em que ponto parar de confiar nela.

A regra desta casa: **procure o defeito, não a confirmação.** Três quadros bonitos não provam nada. O defeito mora no quadro que você não abriu.

## A ordem

1. **Olhe parado.** Folha de quadros contra o original.
2. **Olhe na câmera do jogo.** Tela.
3. **Olhe em movimento.** Vídeo, na velocidade normal e em câmera lenta.
4. **Deixe a máquina procurar.** Revisar, ritmo, arcos.
5. **Só então leia os números grandes.** Relatório.
6. **Teste no jogo.**

Quem começa pelo 5 gasta a tarde consertando medida que ninguém vê.

## As imagens

### Folha

```
./f folha NOME attack1:0,4,8,12,20 --contra --vistas jogo,lado
```

A Riot em cima, a sua embaixo, nos mesmos quadros. Procure: a linha do corpo, os braços em alturas diferentes, a altura da bacia, em que quadro bate, em que pé está o peso.

`--vistas todas` mostra de todos os lados. Um lado só esconde membro dentro do corpo. `--foco Head --escala 0.5` aproxima.

### Tela

```
./f tela NOME run --rumos 0,90,180
./f tela NOME attack1 --video --lento 3
```

A câmera e o tamanho do jogo. **Julgue por aqui.** `--px 75` é o tamanho real numa tela de 1080 linhas; se a ação não se entende assim, não se entende.

### Vídeo

```
./f video NOME run --lento 3
./f video NOME --emenda idle1:0-20 run:0-40 attack1 idle1:0-20 --vistas jogo
```

O primeiro põe original e novo lado a lado. O segundo toca em sequência, com o tempo de mistura do grafo: é onde os trancos aparecem. Tremor e pé que escorrega **só** aparecem em vídeo.

Um truque de animador: veja o vídeo no espelho, ou de cabeça para baixo. O olho cansado acorda.

## A caça automática

```
./f revisar NOME --fotos 12          # todos os clipes, todos os quadros; fotografa os piores
```

Compara com o original e só reclama do que ficou **pior** que ele. **Abra `trabalho/revisao.png`.** Rodar sem abrir a imagem não conta.

| Comando | Pergunta |
|---|---|
| `./f conferir NOME` | há arquivo quebrado, osso que gira demais num quadro? |
| `./f colisao NOME run --passo 5` | o que atravessa o quê? |
| `./f chao NOME` | mão ou pé abaixo do chão? |
| `./f pernas NOME run` | joelho, passada e pé no ar parecem com o original? |
| `./f arcos NOME attack1 --pes pes.png` | cada parte varre quanto, com que tranco? E o desenho do caminho dos pés |
| `./f dorso NOME attack1 --quadros` | as costas dobram ou são uma tábua? |
| `./f deforma NOME attack1` | quanto cada membro estica |
| `./f vfx NOME --medir` | o efeito parece matéria ou rabisco? |

## Os golpes: `ritmo`

| Medida | O que conta | Se falhar |
|---|---|---|
| batida | quadro em que a mão é mais rápida | mova a pose do golpe; nunca a hora do dano |
| prepara | quadros de preparo | comece já enrolado no quadro 0 |
| golpe | do fundo do preparo até a batida | aproxime as duas poses |
| segura | quadros com a pose final quase parada | acrescente uma pose segurada |
| mudanca | quantos graus o corpo muda | as duas poses são parecidas: gire mais o tronco |
| atraso | quadros entre o quadril e a mão | crie uma pose em que o quadril já foi |

Cada uma vem com dois números: o seu e o do original. Um asterisco quer dizer fora da faixa **e** longe do original.

## O relatório

```
./f base relatorio NOME --contra riot:NOME
./f base medida segura_depois_ms
```

O primeiro gera uma página com cada medida contra o original e contra os 173 campeões. O segundo explica uma medida.

Como ler `10º · meio · 90º`: em cada cem campeões, dez ficam abaixo do primeiro número e dez acima do último. Entre os dois é **comum**.

- **Fora da faixa** é uma pergunta: foi de propósito?
- **Longe do original, mas dentro da faixa** costuma importar mais. Quem joga compara com o próprio campeão, não com os outros 172.
- **Dentro da faixa** não é aprovação de nada.

## O que os números não dizem

Fizemos dois testes com esta régua *(calculado; ver `base/PERCEPCAO.md`)*.

**Ela vê defeito.** Estragamos clipes da Riot de onze jeitos e pedimos que a régua separasse o bom do estragado. Média: <!--n fixo.auc-->79<!--/n--> de 100, em que 50 é chute. Com o original ao lado, de <!--n fixo.auc_original-->96 a 100<!--/n--> % de acerto (na emenda ruim, 84). O que ela vê melhor é pose congelada e tremor. O que ela **não** vê é exagero.

**Ela não vê gosto.** Pegamos as queixas de quem encomendou uma skin nossa ("esse andar dele, todo duro") e fomos olhar as medidas de que ele falava. Elas estavam **mais** dentro da faixa que as outras: fora em <!--n fixo.queixa-->15<!--/n--> % dos casos, contra <!--n fixo.queixa_acaso-->20<!--/n--> % por acaso. O andar duro estava perto do meio da Riot e continuava duro.

Fora daqui é igual. A melhor medida isolada acerta uns dois terços dos pares quando se pergunta a pessoas qual vídeo é melhor ([MotionCritic](https://arxiv.org/pdf/2407.02272)), e lisura tem relação fraca com a nota das pessoas ([outro estudo](https://arxiv.org/pdf/2505.23301)).

Por isso não existe nota final. Quem somar as medidas numa só está inventando.

## Quando uma pessoa reclama

1. Acredite. Ela viu alguma coisa, mesmo que o nome esteja errado. "Travado" pode ser pouco balanço da bacia.
2. Ponha a imagem que ela viu ao lado da sua prévia. Se não batem, conserte a prévia primeiro.
3. Pergunte **em que momento**, não por quê.
4. Se a queixa voltou igual depois do conserto, a sua explicação estava errada. Não gire o mesmo botão mais um pouco.

## Lista antes de entregar

- [ ] Contei mãos, pés, olhos e armas em cada família de clipe.
- [ ] Vi frente, lado, costas e câmera do jogo.
- [ ] Vi as trocas em vídeo, não só os clipes.
- [ ] Abri a imagem do `revisar` e anotei o que aceitei, e por quê.
- [ ] Risada, dança, retorno e morte não mostram a skin antiga.
- [ ] `./f conferir` deu 0 erros.
- [ ] Escrevi o que **não** testei.

## Exercício

Escolha um clipe da Riot que você acha ruim. Rode:

```
./f base relatorio darius Attack1
```

A medida concorda com você? Se não, quem está certo? (Você. Mas agora diga por quê, com um quadro na mão.)
