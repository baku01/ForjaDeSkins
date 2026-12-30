---
name: animar-corpo
description: "Anima o corpo do campeão: andar, corrida, ataque básico, magia, parado, recall, dança, virada e troca entre clipes. Use quando o movimento parecer duro, travado, amador, rápido demais, parado demais, sem peso, ou o personagem parecer menor que o original, ou o golpe não mostrar a garra ou a arma; quando falarem de lombo, dorso, tronco, quadril, braço, joelho, pé, pose, postura ou suavidade; quando o corpo todo gira junto, vira duro, ou a skin ainda mantém a postura do golpe quando o original já a recolheu; e ANTES de escrever qualquer clipe em clipes/. Para tentáculo, capa, asa e cabelo, use a skill de partes soltas."
---

# Animar o corpo

O corpo atua; tentáculo, língua e efeito apoiam. Animação é feita à mão. Clipe de outro campeão ensina tempo e pose, nunca se transfere.

## Armadilhas (cada uma já custou uma versão)
- **Medida verde não é aprovação.** Uma versão com 90 % das medidas na faixa foi rejeitada por quem a pediu. Medida acha onde olhar.
- **Para achar defeito, compare com o original da MESMA skin**, no mesmo quadro. A faixa de 173 campeões é larga demais: "todo duro" caiu no meio dela (`base/PERCEPCAO.md`).
- **Não some amplitude para curar "duro".** Quatro rodadas de lombo (22°, 44°, 59°) pioraram. Olhe de perfil antes: o defeito era excesso.
- **"Rápido demais" costuma ser falta de pose parada**, não varrida curta.
- **Tudo girando junto parece estátua num prato.** O quadril puxa com o pé cravado; o peito chega depois.
- **Queixa que volta igual = hipótese errada.** Não gire o mesmo botão. Procure nos arquivos da Riot o mecanismo que falta (foi assim com o clipe `Turn`).
- **Efeito colateral.** `./f inspecionar NOME --impacto OSSO CLIPE` diz antes o que o osso leva e a que clipes o movimento dá lugar. No fim, `construir` lista os clipes que mudaram, o osso e os centímetros: confira se são só os que você queria.
- **Aviso no log da construção** (`'R_Hand': '127% ...'`) é defeito, não ruído.
- **Folha bonita quadro a quadro não prova movimento.** Abra a sequência e o vídeo.

## Pela queixa, vá direto
| Ele diz | Olhe primeiro | Leia |
|---|---|---|
| "todo duro", "nada suave" no andar | a imagem do `ver`, de lado; notas de estalo e de corpo | `references/corrida.md` |
| "mexe no lombo", "arco dorsal" | de lado: a curva das costas é uma só, ou soma várias? | `references/quadril-costas-pes.md` |
| "o corpo todo gira", "gira sem transição" | o quadril sai antes do peito? os apoios da `ficha` estão no lugar? | `references/quadril-costas-pes.md` |
| "a pose demora a sair" | fases da `ficha`: em que quadro o original já desfez? | `references/golpe.md` |
| "rápido demais", "não vejo a garra" | quantos ms a pose do golpe fica, e se ela é legível de cima | `references/golpe.md` |
| "pequeno", "fraco", "não impõe" | quanto da tela ele ocupa ao lado do original, na imagem do `ver` | `references/golpe.md` |
| "travada", "amadora", sem variedade | lista de silhuetas, na folha dos rascunhos | `references/poses-e-principios.md` |
| "vira duro", salto ao trocar de clipe | `./f folha NOME run@-90:3,4,6,8,12`, `./f video NOME --emenda ...` | `references/trocas-e-viradas.md` |
| "parece menor" | altura da cabeça contra a skin PADRÃO | `references/medidas.md` |
| membro dentro do corpo, braço que dá a volta, salto | os achados do `ver` e do `construir` | `references/cena-e-contato.md` e skill `achar-defeitos-nos-clipes` |
| pele que rasga ao mover | `malha estica` nos achados | skill `modelar-malha-e-pesos` |
| peça que some | `./f folha NOME clipe --contra`, `./f inspecionar NOME --eventos` | `references/cena-e-contato.md` |

Escolha as referências pertinentes. Clipe novo do zero: `poses-e-principios.md` e `cena-e-contato.md`.

## Escrever um clipe
**O pedido decide a origem do movimento.** Movimento novo segue a ficha e é criado aqui. `Animador.encarnar` guarda a pose da Riot e troca a postura: só para manter a ação da Riot.

1. `./f ficha NOME CLIPE`: quadros, dano, fases, apoios, alcance e altura do que bate, torção, percurso do quadril. São números a respeitar, não pose a seguir. "Não sei": olhe o original no `ver`.
2. Em `clipes/CLIPE.py`, escreva `INTENCAO` (o que o jogador precisa entender), `CRITERIOS`, `PARAMS`, até 3 `RASCUNHOS` que difiram em ideia e não em 5°, e `fazer(base, ficha, **params)`. Modelo: `modelos/exemplo/README.md`.
   **Projeto antigo, sem `clipes/`:** passe só o clipe em que vai mexer, senão cada volta roda a etapa 03 inteira. Ponha o código de `modelos/skin/03_animacao.py` no topo da `03` e, logo abaixo, `if so: raise SystemExit`. Mude o código do clipe para `fazer` e tire-o da parte antiga, que o regravaria no `construir`.
3. Escreva as poses principais e `./f ver NOME CLIPE --rascunhos`. Quem escolhe são os juízes (`criticar-antes-de-mostrar`); em clipe que pouco se vê, você.
4. Reponha o escolhido com `--fica 1B`, ponha os valores dele em `PARAMS` e corrija só o trecho que falhou, com `./f ver NOME CLIPE`. Impacto entra aqui.

**Golpe novo, sempre nesta ordem:** ficha → poses suas, com bacia e tronco → `c.relogio` no dano da ficha → `c.prender`, se a arma é solta → `c.acertar` no alcance dela → pano, cabelo e cauda seguindo o corpo. O exemplo que roda está em `references/cena-e-contato.md`: copie e troque só as poses. Dois ataques em sequência não são o mesmo gesto espelhado.
**Notas do `ver`** (cópia, estalo, corpo, gêmeos) apontam onde olhar e não bloqueiam.

## Sempre
- **Todo clipe que o jogo toca,** inclusive os da pasta da skin base: `P.anims()` já os lista, e `./f construir` traz do jogo os que faltam. Osso que mudou de pai pede regravar todos.
- **Mantenha** número de quadros, quadro do dano e escala dos ossos de arma: jogo e efeitos dependem deles.
- **Silhueta na câmera do jogo.** Golpes em arco largo se leem de cima; estocada precisa do corpo numa linha.
- **Um golpe, um protagonista.** Quatro tentáculos batendo juntos tapavam o corpo. Um par bate depois da garra, os outros recolhem.
- Peça das costas, tentáculo, capa: skill `animar-tentaculo-pano-asa-cabelo`. Olho, boca e careta: `animar-rosto-e-semelhanca`.

## Só acaba quando
1. Você abriu a imagem do último `./f ver` e os critérios passaram, ou o teto de voltas acabou e a melhor ficou com `--fica`.
2. Parado, corrida, ataque ou magia: passou pelos dois juízes (`criticar-antes-de-mostrar`).
3. O que ainda está pior que o original foi escrito nas sobras, com número de quadro.
