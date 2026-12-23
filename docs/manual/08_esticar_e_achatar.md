# 8. Esticar e achatar em jogo

**No fim deste capítulo você vai saber** esticar um braço sem que ninguém perceba o truque, e quanto é demais.

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Jax no ataque: o braço e a arma se alongam entre os quadros 8 e 10. <!--figura img/r_estica.png-->
*Compare o quadro 7 com o 9. A arma vai muito mais longe do que o braço alcança. No 12 já voltou ao normal. No jogo isso dura três quadros e ninguém vê um braço comprido: vê um golpe forte.*

## Por que funciona

Câmera de cinema borra o que é rápido. O jogo desenha cada quadro nítido, então um golpe veloz vira uma coleção de braços parados em lugares distantes. Esticar liga um lugar ao outro. É o borrão feito com malha.

## Quanto a Riot estica

*Calculado no membro que mais estica de cada clipe. 10º, 50º e 90º campeão:*

| | Parado | Corrida | Ataque |
|---|---|---|---|
| Maior esticada | <!--n parado.strain_max%-->0 – 7 – 23<!--/n--> % | <!--n corre.strain_max%-->3 – 15 – 44<!--/n--> % | <!--n ataque.strain_max%-->3 – 36 – 93<!--/n--> % |

- **Quem estica mais é o tronco**, depois os braços. A cabeça, quase nunca.
- **Entra em 67 ms e sai em 100 ms** no ataque. Dois quadros para ir, três para voltar.
- **Na corrida, algo sempre encolhe um pouco:** cerca de 10 % no membro que mais encolhe, e só 3 % no tronco. Não segue o apoio do pé. Achatar o corpo quando o pé bate dá peso, e é regra de livro; na Riot não é costume.

## Volume

![Um membro em repouso, esticado e achatado, com a conta do volume](img/volume.svg)
*A regra de livro: se fica mais comprido, fica mais fino. A conta é uma raiz quadrada.*

**A Riot não segue essa regra.** Ela afasta os ossos e não afina nada. Com o tronco de 20 a 40 % mais comprido, o volume dele também cresce, uns 27 % no caso do meio *(estimado pela malha)*. Funciona porque dura três quadros.

Para você: comece sem afinar. Se ficar inchado na câmera do jogo, estique menos.

## Como fazer

O truque é mover a junta filha para longe do pai. Nada de escala: escala passa para os filhos e deforma a mão.

```python
from forja import deforma

T = deforma.esticar(E, T, {'braco_r': [(6, 1.0), (8, 1.3), (10, 1.0)]})
```

Os nomes aceitos são `braco_r`, `antebraco_l`, `perna_r`, `tronco` e os do outro lado. O número é quantas vezes o comprimento normal.

Regras, em ordem de importância:

1. **Um membro só**, o que bate.
2. **20 a 35 %**, no quadro mais rápido. Comece por 20.
3. **De um a três quadros.** Segurado, vira defeito.
4. **Última coisa antes de gravar.** Qualquer alisamento depois apaga.
5. **Nunca numa perna que está no chão:** o pé sai do lugar.

## Conferir

```
./f deforma NOME attack1          # quanto cada membro estica, contra o original
./f esticamento NOME              # onde a pele e a textura foram puxadas demais
./f folha NOME attack1:7,8,9 --contra --vistas jogo,lado
```

A pele denuncia antes do osso: olhe a textura no ombro no quadro do pico. Se o desenho virou risco, diminua.

**Uma queixa que engana:** "o braço parece elástico" quase sempre é duração, não tamanho. Antes de baixar de 1,3 para 1,2, tente tirar um quadro.

## Exercício

Procure o esticão num golpe sem olhar o resto:

```
./f base ver jax Attack1:5,7,8,9,10,12 --vistas jogo,lado --saida jax.png
```

Meça na tela, com uma régua, do ombro à mão nos quadros 5 e 9. Qual é a razão? Ela passa de 1,35?
