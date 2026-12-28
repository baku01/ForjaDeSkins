# Exemplo que roda: Annie, skin 0

Uma peça nova com osso próprio, uma textura, um ataque escrito à mão e um efeito. Use para ver a API funcionando, não como estilo a copiar.

```sh
./f iniciar minha_annie --campeao annie && ./f extrair minha_annie
cp modelos/exemplo/*.py skins/minha_annie/ && cat modelos/exemplo/colisao.toml >> skins/minha_annie/skin.toml
./f construir minha_annie
./f folha minha_annie attack1:0,5,8,12,24,38 --contra --vistas jogo,lado
./f revisar minha_annie attack1 --fotos 12
./f empacotar minha_annie        # 12 arquivos, 0.37 MB
```

## `Cena` em uma tabela
| Chave de `pose(quadro, ...)` | O que é |
|---|---|
| `quadril` | posição da bacia, em metros: lado, frente (negativo é à frente), altura |
| `giro`, `coluna` | três ângulos (inclina, tomba, gira), da bacia e do tronco |
| `olhar`, `boca` | direção da cabeça; abertura |
| `mD`, `mE` | mão direita e esquerda, **a partir do ombro**, no sistema do **peito** |
| `cD`, `cE` · `dD`, `dE` | para onde o cotovelo aponta · quanto os dedos fecham |
| `pose(23, True, ...)` | assenta ali, deslizando pouco |
| `pe('L', (5, P), (8.5, Q, {'arco': .05}))` | duas chaves iguais seguidas = pé plantado |
| `impacto(8, afunda=.02, treme=2)` | a batida afunda o corpo |

O que não é dito numa pose continua da anterior.

## O que deu errado ao fazer este, e nenhum número acusou
- A Annie não tem `RootUpper`: a bacia é `Root`. Leia `./f inspecionar --ossos` antes de escrever pose.
- O urso é osso solto, não filho da mão: a mão andou e ele ficou no ar.
- Peito inclinado leva `mD` "à frente" para o chão: peça também para cima.
- A cabeça atrasada perdia o alvo no quadro do golpe; a mão batia um quadro antes do dano.
- A regra de cor pegava a pele junto com a roupa.

Continua pior que o original: em `./f colisao minha_annie attack1 --passo 4`, a perna cruza a saia em 58 % dos quadros, contra 33 % no da Riot. Não foi testado no jogo.
