# 11. Cor, textura e leitura no mapa

**No fim deste capítulo você vai saber** escolher uma paleta que se vê de longe, pintar luz onde o jogo não tem e reconhecer uma textura que vai virar borrão.

## A luz é pintada

O jogo ilumina pouco. A maior parte da luz que você vê num campeão está **desenhada na textura**: topo claro, baixo escuro, sombra nas dobras.

*Calculado em 413 skins, sem o sombreado do jogo:* em 92 % a cabeça é mais clara que o pé, e em 99 % o que olha para cima é mais claro do que o que olha para baixo. A cabeça costuma ser a parte mais clara do corpo; depois, a arma.

Por quê? A câmera é alta. Ela vê topos: cabelo, ombros, dorso das mãos. Clarear os topos separa o corpo do chão e puxa o olho para o rosto.

## Três tons

Aperte os olhos e olhe qualquer campeão. Sobram três manchas:

| Tom | Parte da área, no caso do meio | Onde costuma ir |
|---|---|---|
| escuro | 45 % | baixo, dobras, costas |
| médio | 34 % | massa do corpo |
| claro | 21 % | cabeça, ombros, arma |

E um **acento**: a cor mais viva, em menos de 5 % da área. Se o acento ocupa um terço do corpo, ele virou a cor do corpo.

## Conferir em cinza

Tire a cor. Ainda dá para separar cabeça, tronco e arma? Se não dá, nenhuma cor vai salvar: o olho lê claro e escuro antes de matiz.

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Faixas de valor de personagem, efeito e chão. <!--figura img/r_valor_saturacao.png-->
*Compare a linha verde (personagem) com a roxa (chão). O chão do mapa é escuro e meio saturado. Personagem escuro e apagado some nele; o contorno precisa de um tom diferente do chão.*

O chão não é um só: o do Rift é escuro, o do ARAM é claro. Uma skin preta que brilha no Rift vira silhueta no ARAM. Teste nos dois.

## Trocar cor sem estragar a pintura

A luz pintada mora na **claridade**. Se você pinta por cima com cor chapada, joga fora o trabalho do artista e o corpo vira plástico. Guarde a claridade, troque a cor:

```python
def brasa(rgb):
    r, g, b = np.moveaxis(rgb, -1, 0)
    frio = np.clip((b - np.maximum(r * .98, g)) / .10, 0, 1)[..., None]    # 1 onde o azul manda
    luz = (rgb @ [.30, .59, .11])[..., None]                               # a claridade pintada
    novo = np.clip(luz * [3.4, 1.25, .45] + [.05, 0, .02], 0, 1)           # sombra vinho, luz laranja
    return rgb * (1 - frio) + novo * frio
```

Repare na segunda linha. Ela escolhe **onde** mexer: só onde o azul ganha do vermelho e do verde. Pele, cabelo e urso ficam como a Riot pintou. A primeira versão deste exemplo não tinha essa linha, e a Annie saiu cinza por inteiro (a figura está no [capítulo 12](12_do_zero_ao_pacote.md)).

Outra coisa que dá riqueza: **a sombra não é a mesma cor mais escura.** Ela muda de matiz. Luz laranja, sombra vinho. Luz amarela, sombra verde-azulada.

## Tamanho do detalhe

**Texel** é um pixel da textura. O que importa é quantos cabem em cada centímetro do corpo. Na Riot, 3 por centímetro no caso do meio.

- Cicatriz fina, costura e trama de tecido somem na câmera do jogo. Aparecem na loja.
- Mancha grande, faixa e gola aparecem sempre.
- Rosto merece mais espaço na folha que a sola do pé. O capítulo 1 mostrou o [endereço UV](01_como_uma_skin_e_feita.md).
- Ruído fino em tudo é o jeito mais rápido de parecer amador: de longe vira chiado.

A 40 pixels de altura, ainda sobram 92 % do contraste da textura da Riot. Identidade é massa grande.

## Corpo e efeito

*Calculado:* em 91 % das skins o efeito é mais vivo que o corpo, e em 76 % fica na mesma família de cor (até 60 graus de matiz). A receita comum é: pegue a cor do corpo, suba a saturação e a claridade.

Se o efeito for igual demais ao corpo, os dois viram uma mancha só no meio da luta.

## Conferir

```
./f estilo NOME                               # paleta e contraste contra os campeões da Riot
./f folha NOME idle1:0 --vistas jogo          # a câmera que importa
./f esticamento NOME                          # onde a animação puxa a textura
.venv/bin/python -m forja.base.cor comparar skins/NOME
```

`estilo` compara com 16 campeões da Riot: estar fora da faixa é pergunta, não erro. A Annie original já sai dela na saturação.

Estar dentro da faixa diz que a Riot faz assim. Não diz que ficou bom.

Quem quiser a teoria por trás: [Oklab, um jeito de medir cor que combina com o olho](https://bottosson.github.io/posts/oklab/), [como a Valve pensou leitura em Team Fortress 2](https://cdn.akamai.steamstatic.com/apps/valve/2007/NPAR07_IllustrativeRenderingInTeamFortress2.pdf) e [densidade de texels](https://www.beyondextent.com/deep-dives/deepdive-texeldensity).

## Exercício

Escolha duas skins do mesmo campeão. Faça de cada uma um desenho com só três cores: um quadradinho para o escuro, um para o médio, um para o claro, com o tamanho proporcional à área. Mostre a alguém que joga. A pessoa acerta qual skin é qual? As que ela acerta têm paleta; as outras têm detalhe.
