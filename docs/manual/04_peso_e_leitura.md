# 4. Peso, equilíbrio e leitura

**No fim deste capítulo você vai saber** montar uma pose que não parece prestes a cair, dar peso a ela e testar se ela se entende na câmera do jogo.

## Centro de massa e apoio

O **centro de massa** é o ponto em que o corpo se equilibraria na ponta de um dedo. Em pé, fica perto do umbigo. A **base de apoio** é a área entre os pés que tocam o chão.

![Parado: o centro cai no meio da base. Num pé só: em cima do pé. Correndo: fora](img/apoio.svg)
*A regra inteira: desça uma linha do centro de massa ao chão. Caiu dentro da base, está em equilíbrio. Caiu fora, o corpo está caindo e precisa dar um passo.*

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Garen parado, Ezreal na magia e Garen correndo, com a linha do centro de massa. <!--figura img/r_massa.png-->
*Estimado pela área da malha. O Ezreal dispara com o corpo quase todo em cima do pé da frente. É por isso que o tiro parece empurrado pelo corpo e não só pelo braço.*

Cair não é erro. Correr é cair e se salvar a cada passo. Erro é cair **sem querer**: um personagem parado cuja linha passa fora dos pés parece colado na parede.

**Como se faz.** Quando tirar um pé do chão, leve a bacia para cima do outro *antes*. Um quadro ou dois já bastam. Quase ninguém que começa faz isso, e é a diferença entre andar e deslizar.

## Contraposição

![Bacia e ombros paralelos à esquerda, em sentidos opostos à direita](img/contraposto.svg)
*O peso num quadril só faz a bacia inclinar. O ombro do mesmo lado desce para compensar. As duas linhas passam a formar um V deitado.*

O nome de escola é *contrapposto*. Serve para tirar qualquer pose do estado de boneco de vitrine. Se a sua pose parada está sem graça, faça só isto: peso num pé, bacia inclinada 5 graus, ombros 4 graus ao contrário, cabeça de volta ao prumo.

## A curva das costas

![Quatro poses: reta, C fechado, C aberto e S](img/linha_acao.svg)
*A linha de ação (line of action) atravessa o corpo do pé à cabeça. Um golpe é a passagem de um C fechado para um C aberto.*

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): A linha da coluna do Ezreal em quatro momentos. <!--figura img/r_costas.png-->
*A mesma linha nos ossos do Ezreal. No preparo ela fecha; no disparo abre e aponta para o alvo.*

As costas têm **curva**, não só inclinação. A dobra começa na bacia e sobe: bacia primeiro, peito depois. Quem dobra só no peito faz um corcunda; quem dobra só na bacia faz uma tábua com dobradiça.

Meça com `./f dorso NOME attack1 --quadros`. Ele mostra a inclinação da bacia e a do peito em colunas separadas, contra o original.

## Dar peso

Peso não é velocidade baixa. É **quanto o corpo trabalha para mudar de velocidade**.

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Nautilus e Fizz atacando, cada um em sete quadros. <!--figura img/r_peso.png-->
*Em cima, o Nautilus leva a âncora por trás da cabeça, o corpo inteiro desce com ela e fica preso ao chão. Embaixo, o Fizz só estica o tridente e volta: o corpo quase não paga o golpe.*

| Quer que pareça | Faça |
|---|---|
| pesado | a bacia começa antes da arma, desce mais, demora a sair do chão; depois da batida o corpo fica |
| leve | a ponta começa quase junto, a bacia mal desce, a volta é rápida |
| forte | grande diferença entre o quadro mais lento e o mais rápido |
| cansado | tudo chega depois; a cabeça fica por último e mais baixa |

*(Tabela de ofício.)*

A arma tem peso também. Uma espada grande **puxa** o braço no fim do golpe. Se a mão para e a espada para junto no mesmo quadro, a espada é de isopor.

## A câmera do jogo

![A câmera a 56 graus e quanto cada direção encolhe](img/camera.svg)
*Conta simples com 56 graus. Repare que levantar o braço rende pouco mais da metade de abri-lo para o lado.*

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Darius no mesmo quadro visto de lado, do meio e de cima. <!--figura img/r_camera.png-->
*O mesmo quadro três vezes. De lado o machado está atrás e no alto. Do jogo, ele aparece ao lado do corpo. Quem compõe só na primeira vista tem surpresas na terceira.*

O jogador vê o personagem pequeno: uns 75 pixels de altura numa tela de 1080 linhas *(estimado)*. A base testa as skins com 150, 75 e 40 pixels de altura. Sobrancelha não existe. Dedo quase não existe. Existem **massa, direção e contraste**.

## Teste da sombra

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Quatro sombras: duas se leem, duas não. <!--figura img/r_silhueta.png-->
*Primeira e terceira: dá para dizer onde está a arma e para onde vai o golpe. Segunda e quarta: um borrão. O preparo pode ser um borrão, porque é curto e serve de contraste. A pose que fica na tela, não.*

A Riot diz o mesmo com outras palavras: a silhueta é o principal jeito de reconhecer um campeão, e a animação ajuda a dizer o que ele está fazendo ([Clarity in League, 2021](https://www.leagueoflegends.com/en-us/news/dev/clarity-in-league/)).

**Como se faz.** Rode `./f folha` ou `./f tela`, abra a imagem e aperte os olhos até o detalhe sumir. Se a ação sumiu junto, a pose está errada, por mais bonita que seja de perto.

## Exercício

Levante. Fique num pé só e repare para que lado a bacia foi *antes* de o outro pé sair do chão. Agora procure isso aqui:

```
./f base ver garen Run_Base:3,4,5,6,7,8 --vistas frente,lado --saida garen.png
```

Em que quadro a bacia começa a ir para o lado do pé que vai apoiar?
