# 12. Do zero ao pacote com a Forja

**No fim deste capítulo você vai saber** levar uma ideia até um arquivo instalável: roupa recolorida, um ataque novo escrito à mão e um efeito, para a Annie.

Escolhemos a Annie porque ela é pequena, tem uma malha só e poucos ossos. Tudo aqui foi rodado. As saídas são as reais.

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Antes, o ataque da Riot; embaixo, o do exemplo. <!--figura img/ex_contra.png-->
*Aonde vamos chegar. Em cima a Riot, embaixo o nosso, nos mesmos quadros: 0, 5, 8, 12, 24 e 38.*

## O caminho

![Iniciar, extrair, construir, conferir, empacotar](img/forja_caminho.svg)
*Os arquivos da Riot entram por um lado e nunca são alterados. O que você escreve são as quatro etapas do meio.*

Todo comando começa com `./f`, rodado na pasta da Forja. Na primeira vez, rode `./f diagnostico`: ele diz se falta algo.

## 1. Criar o projeto

```
./f iniciar minha_annie --campeao annie
./f extrair minha_annie
```

`iniciar` cria `skins/minha_annie/` com um `skin.toml` (a ficha) e quatro etapas em Python. `extrair` copia do jogo o que a ficha pede. Aqui, 237 arquivos.

```
./f inspecionar minha_annie --ossos --eventos
```

Leia a lista de ossos antes de escrever qualquer coisa. Duas descobertas que mudaram este exemplo:

- a Annie não tem o osso `RootUpper`, que a Forja procura por padrão. A bacia dela é o próprio `Root`;
- **o urso não é filho da mão.** Ele é um osso solto. No primeiro teste, a mão andou e o urso ficou parado no ar.

## 2. A malha e a cor

A forma fica como está neste exemplo, mas a etapa 01 precisa rodar uma vez: é ela que põe a malha no pacote.

```
./f construir minha_annie --etapa 01
```

Copie `docs/manual/exemplo/02_textura.py` por cima do que veio no projeto. O código foi explicado no [capítulo 11](11_cor_e_textura.md).

```
./f construir minha_annie --etapa 02
```

`--etapa` roda uma só. Sem ela, rodam as quatro, em ordem. Refez uma? `--desde 02` roda dela em diante.

## 3. Olhar o original

Antes de escrever uma pose:

```
./f folha minha_annie attack1:0,2,4,5,6,7,8,9,10,12,16,24,34,45 --original --vistas jogo,lado
```

O que tiramos dali: o clipe tem 46 quadros, a mão bate no **8**, o preparo já começa no 0 e a pose final dura mais de trinta quadros. Esses quatro números ficam. O movimento, não.

## 4. A frase

> *Ela puxa o braço para trás, como quem segura uma bola de neve, e arremessa com o corpo todo.*

Sem frase, cada pose vira uma decisão solta.

## 5. As poses

A Forja escreve clipes por poses, com a classe `Cena`. Cada `pose` diz o quadro e o que muda. O que você não disser continua da pose anterior.

```python
c = Cena(E, base, corpo=dict(quadril=['Root']), arrasto=.8, vida=.5, atraso={'cabeca': -1.4})

# PREPARO: já no quadro 0, porque o jogo mistura a entrada
c.pose(0, quadril=(-.03, .02, .60), giro=(-2, -3, -22), coluna=(-4, -4, -20), olhar=(0, -1, .05), boca=2,
       mD=(.20, .10, .02), cD=(1, .6, .2), dD=30, mE=(.16, -.26, -.12), cE=(1, .3, -.4), dE=30)
# o fundo do preparo: peso no pé de trás, mão alta
c.pose(5, quadril=(-.07, .07, .57), giro=(-8, -5, -38), coluna=(-14, -6, -34), mD=(.22, .18, .20), ...)
# GOLPE
c.pose(8.5, quadril=(.05, -.08, .57), giro=(10, 4, 20), coluna=(16, 5, 24), mD=(.15, -.33, .18), ...)
# passa do ponto
c.pose(12, ...)
# segura: True quer dizer "assente aqui, deslizando pouco"
c.pose(23, True, ...)
# volta à espera
c.pose(45, True, ...)
```

Como ler:

| Nome | O que é |
|---|---|
| `quadril` | onde a bacia está, em metros: lado, frente (negativo é à frente), altura |
| `giro`, `coluna` | três ângulos: inclina para a frente, tomba para o lado, gira. Um para a bacia, outro para o tronco |
| `olhar` | para onde a cabeça aponta |
| `mD`, `mE` | mão direita e esquerda, medidas **a partir do ombro**, no sistema do **peito** |
| `cD`, `cE` | para que lado o cotovelo aponta |
| `dD`, `dE` | quanto os dedos fecham, em graus |
| `boca` | quanto abre |

![Os eixos da Forja: X para a esquerda do campeão, Z para cima, frente em Y negativo](img/eixos.svg)
*Deixe esta figura aberta enquanto escreve poses.*

> **A armadilha da mão.** `mD` está no sistema do peito. Quando o peito se inclina para a frente, "à frente" passa a apontar para o chão. Na primeira versão a mão da pose final descia até o joelho. Para ela ficar à frente no mundo, foi preciso pedir também para cima.

Pés têm chaves próprias. Duas chaves iguais seguidas querem dizer plantado:

```python
c.pe('L', (5, PE_E), (8.5, (.18, -.24), {'arco': .05}), (28, (.18, -.24)), (38, PE_E, {'arco': .04}))
c.pe('R', (0, PE_D))                  # chave única: o pé não sai do lugar
c.impacto(8, afunda=.02, treme=2)     # a batida afunda o corpo um pouco
```

Depois das poses, o que não é corpo: o urso colado à mão como no clipe da Riot, e saia e cabelo chegando atrasados ([capítulo 7](07_partes_soltas.md)).

O arquivo pronto é `docs/manual/exemplo/03_animacao.py`, com umas setenta linhas. Copie, rode e **mude um número por vez**. É assim que se aprende o que cada um faz.

```
./f construir minha_annie --etapa 03
```

```
attack1 novo: 46 quadros; membro além do alcance: {'R_Hand': '104% q2 (17% do tempo)'}
```

Esse aviso diz que pedimos a mão um pouco mais longe do que o braço alcança. 104 % passa. Acima de 115 % por muito tempo, o braço vira vareta: aproxime a mão.

## 6. A primeira tentativa, com os defeitos

Quatro defeitos num clipe que o computador aceitou sem reclamar:

1. A roupa perdeu a cor, e a pele também: a regra pegava a textura inteira.
2. O urso flutua.
3. No quadro 6 o rosto está virado de lado: a cabeça chegava depois do corpo e perdia o alvo.
4. A mão batia no quadro 7. Um quadro antes do dano.

Nenhum deles apareceu em número nenhum da construção. Apareceram na imagem.

## 7. O efeito

Copie `docs/manual/exemplo/04_efeitos.py` e rode a etapa 04. O [capítulo 10](10_efeitos.md) explica cada camada.

```
efeito novo: 5 camadas, solto no quadro 6 de Attack1
```

## 8. Conferir

Cole `docs/manual/exemplo/colisao.toml` no fim do `skin.toml`. Ele diz que partes não podem entrar em quais. Sem ele, `revisar` só procura pé escorregando, estalo e tranco, e avisa que nenhuma colisão foi conferida: "0 defeitos" ali não quer dizer que nada atravessa.

```
./f folha minha_annie attack1:0,5,8,12,24,38 --contra --vistas jogo,lado
./f tela minha_annie attack1 --rumos 90
./f ritmo minha_annie attack1
./f revisar minha_annie attack1 --fotos 12
```

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Os dois ataques na câmera do jogo, de lado. <!--figura img/ex_tela.png-->
*A comparação que vale mais. Em cima a Riot. A nossa abre mais no preparo e termina com o braço mais baixo.*

O que o `ritmo` respondeu, nosso número e depois o do original:

```
          batida   prepara   golpe   segura    mudanca    atraso
attack1    8 / 8    6 / 7    2 / 1   35 / 36   132 / 165   1 / 1
```

E o que o `revisar` achou: a perna entra 5,2 cm na saia no quadro 8; no original são 3,7. Olhamos: a perna **deve** estar debaixo da saia, e sobra um remendo escuro pequeno na frente dela entre os quadros 7 e 10. Fizemos a saia subir com a coxa, o que tirou o pior. O resto ficou, e fica dito.

Com `./f tela minha_annie attack1 --medir`, a diferença grande é outra: nossa pose do golpe dura 733 ms na tela. A da Riot, 67; o meio dos campeões, 183. Seguramos muito mais do que os dois. Aqui escolhemos deixar, para o olho ver o braço estendido. Num campeão de ataque rápido seria erro.

## 9. Empacotar

```
./f conferir minha_annie
./f empacotar minha_annie
```

```
0 erros, 0 avisos
minha_annie_0.1.0.fantome  0.36 MB, 11 arquivos conferidos byte a byte
```

Só vai no pacote o que as etapas gravaram: um clipe, uma textura, a malha, as peças do efeito e dois arquivos de ligação. O resto o jogo continua lendo dele mesmo. Se você rodar antes o `04_efeitos.py` que vem no projeto, as 92 texturas de partícula da Annie também entram, e o pacote passa de cem arquivos.

O arquivo está em `skins/minha_annie/entrega/`. Abra num gerenciador de mods e teste na ferramenta de treino: parado, correndo, atacando para os quatro lados, morrendo.

**Este pacote não foi testado dentro do jogo.** Ele passou em todas as conferências do arquivo e das prévias. As duas coisas não são iguais, e é bom você se acostumar a dizer isso quando entregar um trabalho.

## 10. O que falta para ser uma skin

Um ataque não é uma skin. A ordem que rende mais, do mais visto para o menos: corrida, parado, ataques, habilidades, trocas, morte, retorno, emotes. Os lugares esquecidos são sempre os mesmos: risada, dança, retorno e morte ainda mostram a skin antiga.

## Exercício

Mude **uma** coisa no ataque da Annie e olhe o resultado antes de mudar a segunda:

1. `giro` da pose 5, de −38 para −60. O golpe ficou mais forte ou mais lento?
2. Tire a pose 12 inteira. O que sumiu?
3. Troque o quadro 8.5 por 12. Rode `./f ritmo`. O que o jogador sentiria?
