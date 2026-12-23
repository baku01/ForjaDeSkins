# Medidas de animação: o que cada uma pergunta

Abra depois de olhar a imagem, para achar a causa. Nenhuma aprova sozinha.

> Números desta página vieram de réguas antigas (`./f ritmo --contra`, `./f estudo`, `./f qualidade`). Servem de pista. O valor atual está em `base/` (índice em `base/README.md`); se discordar, vale a base.

## `./f ritmo`
| Medida | Riot | Se falhar |
|---|---|---|
| batida | quadro 6 a 13, ou ±1 do original | mova a pose do contato; nunca o dano |
| prepara | 3 a 10 quadros | comece já enrolado no quadro 0 |
| golpe | 1 a 4 quadros | aproxime as poses: antes do contato não há meio-termo |
| segura | 5 ou mais | `c.pose(q, True, ...)` alguns quadros depois |
| mudanca | 50° ou mais | as duas poses são parecidas: gire mais o tronco |
| atraso | 1 a 8 | crie uma pose em que o quadril já foi e a mão ainda não |

As faixas vêm do texto da Riot e da medida dos campeões dela; `segura` e `mudanca` foram calibradas nos golpes originais do Zed. Golpe sem corte (canalização) pode ficar fora.
Caso real: a passiva tinha atraso 0 (tudo caía junto). Uma pose a mais no quadro 6, com quadril baixo e braços ainda no alto, levou a 2.

**Parado e corrida** saem numa segunda tabela: sobe e desce do quadril (não menos que 90 % do original), olhar para cima, rosto × câmera
(0° = de frente para ela; acima de ~62° só se vê o crânio) e emenda do ciclo. Caso real: o parado olhava 7° para baixo e a corrida rápida subia 17 cm contra 21 do original.

## Confirmado em mais de uma fonte?
`./f ritmo NOME --contra` mede os campeões da Riot no jogo instalado (nada fica guardado). 33 golpes de 18 campeões, do 10º ao 90º percentil:

| | 10 % | metade | 90 % | texto da Riot |
|---|---|---|---|---|
| batida (quadro) | 7 | 9 | 13 | "cerca de dez quadros": confirma |
| antecipação (quadros antes de estalar; a `antecipa_ms` da base é outra coisa, só o recuo da mão) | 5 | 8 | 10 | 5 segurados na Xayah: confirma |
| corte | 1 | 2 | 4 | "estala": confirma |
| corrida, sobe e desce (% da altura) | 7 | 9 | 15 | "exagerado": confirma |
| olhar na corrida (° para cima) | −19 | −4 | 4 | "levemente para cima": **não literal**. Leia como: não deixe olhar para o chão |

Antecipação evidente e poses fortes também aparecem no texto do Yasuo e da Riven, em *Game Anim* e no postmortem do concurso de 2017. Regra nova: ache duas fontes, e se
o jogo instalado puder responder, meça. Quando o texto e o arquivo discordarem, vale o arquivo.

## Mexer bem: `./f qualidade`
Quantidade não é qualidade: com tentáculos, a soma sempre dá mais que a da Riot. A Riot **não publica número nenhum** de animação, só princípios; a medida põe cada princípio em número e usa os clipes dela
como régua (13 campeões com cauda, asa ou tentáculo; `--regua` refaz, `regua_qualidade.json` só guarda percentis). `--provar` estraga clipes da Riot e confere que a nota cai: tremor 26, aos pulos 53,
corpo parado 57, contra 88 de outra animação boa da própria Riot. **Mude a medida, rode `--provar` de novo**: se a "outra da Riot" cair, você está punindo diferença, não defeito.

| Medida | Pergunta | Conserto que funcionou |
|---|---|---|
| `corpo` | cabeça, mãos e pés andam em relação ao quadril? | mais torção e passo, `exagerar`; girar o boneco inteiro não conta |
| `mando` | quanto do movimento é do corpo e quanto é tentáculo por conta própria? | corte a ondulação própria (`CALMA`): é ruído. Alvo .40 ou mais; Evelynn e Illaoi ficam entre .6 e .8 |
| `segue` | a parte solta responde ao corpo? | sem ondulação própria ela subiu de .15 para .66 na corrida |
| `estalo`, `contraste` | segura, bate e descansa, ou é um platô morno? | `ritmar` leva a preparação para q2, `segurar(2, 4.2)` congela quase tudo, batida no 7 e 8, repouso do 14 em diante |
| `juntos` | tudo mexe e para no mesmo quadro ("duro")? | `Cena(arrasto=3.5)` no parado; atrase cabeça e braço de trás |
| `liso`, `quebra` | tranco e arco quebrado | `fluir` só nas partes soltas: passado no corpo, ele mata o estalo |
| `batida` | acelera no quadro em que a Riot acelera? | pico no quadro do dano |
| `pé` | o apoio varre o chão? | no giro, o pé de apoio fica no EIXO; na saída correndo, as pernas trocam em 5 quadros |

A nota acha onde olhar; não aprova sozinha. Clipe de atuação própria (risada, piada, espera longa) pode ficar em 70 de propósito. Abra sempre a folha `--contra`.

## Quanto é normal: `./f estudo`
Mede os clipes de TODOS os campeões e skins com animação própria no jogo instalado (nada da Riot é guardado, só estatística) e julga o seu contra a categoria certa (17: ataque, sai do ataque, corre, parado, magia, recall...).
```bash
./f estudo medir NOME --saida antes            # retrato antes de mexer
./f estudo medir NOME --saida agora && ./f estudo fora NOME        # clipe a clipe, só o que sai da faixa p10 a p90
./f estudo comparar NOME --md tabela.md        # referência | antes | depois | desvio | avaliação
./f estudo extrair; ./f estudo padroes         # refaz a régua (horas; retoma de onde parou)
```
- O alvo é a FAIXA e as correlações (`conjunto`: Mahalanobis, até 1 é típico) mais a curva de energia no tempo (`curva`: DTW, até 1). Nunca a média de cada medida: a média de cem animações boas não é uma animação.
- Lendária contra a base do mesmo campeão: mais amplitude, quadril que sobe mais, mão mais rápida e **mais** tranco. Melhor não é mais liso.
- **Altura na tela:** compare a cabeça média com a do Zed (ou campeão) padrão e com a skin de base. Pose baixa encolhe o personagem para quem joga.
- Pé que escorrega MENOS que a Riot fica fora da faixa e está certo. Fora da faixa é pergunta, não erro.
