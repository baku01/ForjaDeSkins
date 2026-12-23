# 10. Efeitos (VFX)

**No fim deste capítulo você vai saber** desmontar um efeito da Riot em camadas e montar um seu, no tempo certo e visível em qualquer chão.

## Para que serve um efeito

Antes de ser bonito, ele responde a três perguntas de quem está jogando: **onde** dói, **quando** dói e **de quem** é. Tudo que não ajuda nisso é enfeite, e enfeite fica mais escuro, menor e mais curto.

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Oito papéis: conjuração, golpe, míssil, impacto, indicador, área, rastro e aura. <!--figura img/r_papeis.png-->
*Oito trabalhos diferentes, de vários campeões. Antes de desenhar, diga qual deles é o seu. Um impacto feito como aura não avisa nada; uma aura feita como impacto cega.*

## Anatomia

O efeito é um **sistema** (*system*). O sistema tem **emissores** (*emitters*), que são as camadas. Cada emissor solta **partículas** (*particles*).

![Um emissor: a torneira, a partícula e as quatro curvas da vida dela](img/particula.svg)
*Tamanho, opacidade, velocidade e cor mudam ao longo da vida. Quase todo o trabalho de efeitos é mexer nestas quatro curvas.*

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): As oito camadas de um impacto, separadas, e todas juntas. <!--figura img/r_camadas.png-->
*O encanto da Ahri acertando o alvo. Camada 4 e 6: o desenho. Camada 7: o clarão. Camadas 1 e 8: o clima em volta. Camada 3: o que voa. Nenhuma parece grande coisa sozinha.*

Seis em cada dez sistemas da Riot têm de duas a oito camadas *(extraído)*. As mais comuns:

| Camada | Diz | Vida típica |
|---|---|---|
| clarão | o instante | 0,2 s |
| forma (malha: lâmina, anel, cone) | o quê | 0,7 s |
| cartão pintado | o desenho | 0,55 s |
| faíscas e pingos | força e direção | 0,7 s |
| marca no chão | onde | 1 s |
| rastro | por onde veio | 0,4 s |
| distorção | calor, pressão | 0,4 s |

## Tempo

![As camadas de um impacto no tempo](img/vfx_tempo.svg)
*Quase tudo nasce junto. O que muda é quanto cada camada fica.*

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): O mesmo impacto em seis instantes. <!--figura img/r_filme.png-->
*Em 80 ms está no auge. Em 280 ms o branco já foi. Em 700 ms só sobram pedacinhos. Quem piscou viu a cor; quem olhou viu o coração.*

*Calculado em 4.890 impactos:* o auge vem em 0,09 s, cai à metade em mais 0,10 s, e a poeira leva até 0,8 s. É desigual de propósito. Um efeito que sobe devagar e desce devagar parece nuvem.

A conjuração é o contrário: sobe com calma, porque avisa. Auge em 0,20 s.

## Somar ou tapar

Este é o erro número um de quem começa.

![Soma e alfa sobre chão escuro, claro e neve](img/modos.svg)
*Na linha de cima, o mesmo azul vira nada na neve.*

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): O mesmo par de camadas da Riot sobre chão escuro e claro. <!--figura img/r_modos.png-->
*A camada de soma estoura e perde a forma no chão claro. A de alfa continua sendo um desenho.*

- **Soma** (*additive*, `soma=True` na Forja): acrescenta luz. Preto não aparece. Serve para energia.
- **Alfa** (*alpha*, o padrão na Forja): tapa o fundo. Serve para matéria: fumaça, pedra, sangue, sombra.
- **Use os dois.** Quase oito em cada dez impactos da Riot têm os dois tipos. A matéria dá corpo, a luz dá energia.

Tema escuro só com soma é armadilha: preto somado é invisível.

## Valor antes de cor

**Valor** é o claro e o escuro, sem a cor.

![Uma régua de cinza com a faixa do mapa, do corpo e do efeito](img/valor.svg)
*O branco é um orçamento. Gaste no ponto que importa.*

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Faixas de valor e saturação do guia da Riot e do jogo. <!--figura img/r_valor_saturacao.png-->
*Parte de baixo: quanto mais importante o papel, mais claro é o miolo. Impacto 92, míssil 72, aura 53. Na saturação a escada quase some. O que separa o importante do detalhe é o claro, não a cor viva.*

1. Escolha **um** matiz dominante e vizinhos dele. A cor oposta entra pequena, só no perigo.
2. Guarde o branco para o miolo do impacto e a ponta do míssil.
3. Olhe a cor **sobre o chão**, não na textura. A mesma cor chega à tela com menos da metade da saturação, porque o chão aparece por baixo.
4. Teste em cinza. Se sem cor o efeito some, ele já estava mal.

## Forma

- **Poucas formas, grossas.** Quatro línguas de fogo, não doze. Detalhe fino vira chiado a 100 pixels.
- **Uma direção.** Todo impacto tem um lado de onde veio.
- **Borda dura e borda mole juntas.** Só dura parece recorte; só mole parece névoa.
- Uma imagem que só esse campeão teria, no que é forte. Repetida em tudo, vira carimbo.

## Sumir por erosão

![Um mapa de cinzas comido por um corte que sobe](img/erosao.svg)
*O nome é erosão (alpha erosion). É assim que uma chama se rasga em vez de ficar transparente por inteiro.*

A maior parte das camadas da Riot some só apagando. A erosão aparece mais onde há matéria, e mais nas skins caras.

## Malha

Um corte de espada raramente é um retângulo com desenho. É uma **malha**: uma fita curva com a textura correndo por ela. Ela gira com o golpe, tem volume visto de cima e uma ponta de verdade.

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Hecarim atacando, com o arco do corte em volta dele. <!--figura img/r_golpe_efeito.png-->
*Hecarim. O arco nasce no quadro 8, quatro antes do dano, que sai no 12. A arma ainda está subindo e o corte já está inteiro na tela. No 16 é só resto.*

Se a malha fica presa a um osso, ela herda a posição **e o giro** dele. Vários ossos de efeito vêm virados 180 graus. Se o corte saiu pelas costas, é isso.

## Marca no chão

![Quatro fases de uma área: aviso, enchendo, acerto, resto](img/area.svg)
*A borda fica no raio verdadeiro. O miolo quase vazio deixa ver quem está dentro.*

A marca é um quadrado deitado (`plano='chao'`) desenhado junto do chão. Três regras: borda exata, miolo discreto, some assim que deixa de doer.

## Míssil

![Um míssil: rastro, cabeça clara e impacto](img/missil.svg)
*A cabeça é o mais claro. Se o rastro for mais claro que ela, o jogador desvia do lugar errado.*

Na Forja e no jogo, o míssil nasce num osso rente ao chão, à frente do campeão, e não na mão. Por isso o efeito que sai da mão é outro, e os dois se encontram: o da mão some enquanto o míssil cresce. **Nada aparece pronto no ar.** Todo efeito vem de algum lugar do corpo e vai para algum lugar.

## Junto com a animação

*Calculado:* no ataque, o efeito é solto uns 4 quadros antes do dano e 0,13 s antes de a mão chegar à velocidade máxima. Ele precisa já estar aceso quando a mão passa. Então:

1. Ache a batida: `./f ritmo NOME attack1`.
2. Solte o efeito de 2 a 4 quadros antes.
3. Faça tudo que é forte acabar em 0,3 s, para a **pose** do corpo ficar limpa. Efeito que tapa o braço joga fora a animação.

## Um efeito do zero

O código inteiro está em `docs/manual/exemplo/04_efeitos.py` e roda no projeto do capítulo 12. É um estouro de brasa na mão da Annie.

**1. O verbo.** *Estalar.* Uma bola de fogo que se rompe na palma.

**2. As texturas, em cinza.** Quem dá a cor é o emissor; assim a mesma textura serve a várias camadas. São desenhadas com contas simples de distância ao centro:

```python
clarao = np.clip(1 - RAIO, 0, 1) ** 2.2 * (1 + .7 * np.cos(ANG * 4) ** 8) * borda     # estrela mole
lingua = .60 + .13 * np.sin(ANG * 3 + .6) + .10 * np.sin(ANG * 5 + 2) + .16 * (R - .5)  # contorno irregular
```

`borda` zera tudo antes da beirada. Sem ela aparece o quadrado.

**3. As camadas, uma por linha:**

```python
E = vfx.emissor
E('Chama', CHAMA, vida=.30, tam=36,
  cresce=[(0, .35), (.18, 1), (1, 1.12)],                                   # estoura em 18 % da vida e quase para
  cor=[(0, (1, .80, .36, 1)), (.3, (1, .50, .14, 1)), (1, (.60, .12, .08, 1))],   # amarelo, laranja, vinho
  some=(MAPA, [(0, 0.), (.25, .15), (1, 1.05)], .10), ordem=2)               # rasga em vez de apagar
E('Clarao', CLARAO, soma=True, vida=.14, tam=66, ...)                        # 4 quadros e pronto
E('Faiscas', PINGO, soma=True, vida=.42, quantos=9, vel=(300, 170, 300),
  sorte={'vel': [(-1, 1), (.2, 1), (-1, 1)]}, ...)                           # sorteio de −1 a 1: cada uma vai para um lado
```

Medidas em unidades do jogo: 100 são cerca de um metro. Aqui Y aponta para cima.

**4. Ligar ao clipe.** São três passos, e esquecer o do meio é o motivo mais comum de "não aparece nada":

```python
c = vfx.criar(b, 'Annie_Base_Brasa_Estouro', camadas, PASTA)     # o sistema passa a existir
vfx.chave(b, 'Annie_Brasa_Estouro', c)                           # ganha um nome que a animação sabe chamar
grafo.soltar_efeito(b_anim, 'Attack1', 'Annie_Brasa_Estouro', 'R_Hand', inicio=6)
```

**5. Olhar.**

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): O estouro de brasa em oito instantes, de 0,01 a 0,75 s. <!--figura img/ex_efeito.png-->
*Clarão, chama com anel, faíscas, fumaça. O auge está no segundo desenho; do quinto em diante só sobra resto escuro.*

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): Annie atacando com o efeito na mão, na câmera do jogo. <!--figura img/ex_cena.png-->
*Quadros 5, 7, 8, 9, 10, 12, 16 e 22. O efeito acende com a mão no alto e viaja com ela. No 16 a pose do braço já está limpa.*

**O que saiu errado na primeira vez.** As faíscas só iam para cima. Vistas da câmera do jogo, ficaram todas em cima da chama e não se via nenhuma. Espalhar para os lados resolveu. A chama durava 0,40 s e tapava a perna e o braço; com 0,30 s a pose aparece.

**6. Medir.** `./f vfx NOME Brasa --medir` compara com 118 impactos da Riot. O nosso ficou dentro em tudo menos na área, um pouco pequena: 0,02 contra 0,03 do 10º. É um ataque básico de uma menina de um metro; deixamos assim.

## Trocar um efeito que já existe

Mais comum que criar é trocar o que a skin tem:

```
./f inventario NOME                      # que efeitos existem e do que cada um é feito
./f vfx NOME Q_tar                       # original em cima, o seu embaixo
./f vfx NOME Prefixo_ --exigir           # falha se algo ficou menos legível que o original
```

`vfx.compor(b, 'Nome_do_sistema', [emissores], fica=('Nome_antigo',))` troca as camadas e guarda as que você listar. Não mude alcance, largura nem duração: o jogador confia neles.

**A cor mora em dois lugares que se multiplicam:** no BIN e na textura. Trocou só um e a cor antiga vazou? É isso.

## O que a prévia não mostra

Brilho de tela, luz do mapa, chão cortando a malha, material especial do corpo. **O teste final é no jogo.** O exemplo da Annie passou nas conferências do arquivo e foi olhado na prévia; ninguém o abriu dentro do jogo ainda.

Para ir além: [bastidores dos efeitos, Riot](https://www.leagueoflegends.com/en-gb/news/dev/dev-behind-the-scenes-of-vfx-updates/), [guia de estilo de VFX de 2017](https://web.archive.org/web/2019id_/https://nexus.leagueoflegends.com/en-us/2017/10/dev-leagues-vfx-style-guide/) e [a aula em vídeo da Riot](https://www.youtube.com/watch?v=3QKK2o5rWSQ).

## Exercício

Tire a cor da figura das oito camadas (qualquer visualizador faz isso). Numere as camadas da mais clara para a mais escura. A ordem é a mesma da importância de cada uma?
