---
name: animar-corpo
description: "Anima o corpo do campeão: andar, corrida, ataque básico, magia, parado, recall, dança, virada e troca entre clipes. Use quando o movimento parecer duro, travado, amador, rápido demais, parado demais, sem peso, ou o personagem parecer menor que o original, ou o golpe não mostrar a garra ou a arma; quando falarem de lombo, dorso, tronco, quadril, braço, joelho, pé, pose, postura ou suavidade; quando o corpo todo gira junto, vira duro, ou a skin ainda mantém a postura do golpe quando o original já a recolheu; e ANTES de escrever qualquer clipe em 03_animacao.py ou clipes.py. Para tentáculo, capa, asa e cabelo, use a skill de partes soltas."
---

# Animar o corpo

**Toda comparação consulta o catálogo antes** e registra fonte, registro, versão, hash, compatibilidade e incertezas. Sem registro necessário ou compatível, o resultado é inconclusivo. [Regra](../../../docs/VALIDACAO.md#catálogo-em-toda-comparação).

Para observar o clipe sem projeto, use `./f referencia render ID --clipe Run --fase apoio_direito --foco braco_esquerdo --vistas frente --json`. As curvas ficam em detalhes. Confira a sequência com Read. Veja `docs/REFERENCIAS.md`. Os procedimentos de edição abaixo são independentes da pesquisa.

**Investigação** — `./f decidir consultar NOME` com `--json`. Use `--clipe Run --regiao bracos --lado esquerdo --fase apoio_direito --janela 0.35:0.65` se essa for a janela escolhida. Compare a sola com a origem e o tornozelo com o catálogo. Pare na leitura até haver pedido de edição. Aprofunde por ID e reutilize a consulta em cópia conforme `docs/CONSULTA.md`.

**Opções para investigar uma edição** — Investigue apoios, correlação e giros relativos com `./f decidir corrida NOME --clipe Run --json`. Em trocas ou viradas, confira o grafo e o par real. `decidir sequencias` é uma simulação. Fluxo comum em `docs/DECISAO.md`.


O corpo atua; tentáculo, língua e efeito apoiam. Animação é feita à mão. Clipe de outro campeão ensina tempo e pose, nunca se transfere.

## Armadilhas (cada uma já custou uma versão)
- **Medida verde não é aprovação.** Uma versão com 90 % das medidas na faixa foi rejeitada por quem a pediu. Medida acha onde olhar.
- **Compare com o original da MESMA skin**, no mesmo quadro. A faixa de 173 campeões é larga demais: "todo duro" caiu no meio dela (`base/PERCEPCAO.md`).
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
| "todo duro", "nada suave" no andar | `./f tela NOME run --rumos 90`, depois `./f dorso NOME run --quadros` | `references/corrida.md` |
| "mexe no lombo", "arco dorsal" | `./f dorso`, `./f arcos` | `references/quadril-costas-pes.md` |
| "o corpo todo gira", "gira sem transição" | `./f arcos NOME clipe --pes x.png`, `./f trajeto` | `references/quadril-costas-pes.md` |
| "a pose demora a sair" | `./f video NOME clipe --lento 3`: em que quadro o original já desfez? | `references/golpe.md` |
| "rápido demais", "não vejo a garra" | quantos ms a pose do golpe fica, e se ela é legível de cima | `references/golpe.md` |
| "pequeno", "fraco", "não impõe" | quanto da tela ele ocupa por quadro contra o original: `./f folha NOME clipe:0-9 --vistas jogo --contra` | `references/golpe.md` |
| "travada", "amadora", sem variedade | lista de silhuetas; `./f movimento` | `references/poses-e-principios.md` |
| "vira duro", salto ao trocar de clipe | `./f folha NOME run@-90:3,4,6,8,12`, `./f video NOME --emenda ...` | `references/trocas-e-viradas.md` |
| "parece menor" | altura da cabeça contra a skin PADRÃO | `references/medidas.md` |
| membro dentro do corpo, braço que dá a volta, salto | `./f revisar` | `references/cena-e-contato.md` e skill `achar-defeitos-nos-clipes` |
| peça que some | `./f folha NOME clipe --contra`, `./f inspecionar NOME --eventos` | `references/cena-e-contato.md` |

Escolha as referências pertinentes. Clipe novo do zero: `poses-e-principios.md` e `cena-e-contato.md`.

Pele que rasga ou amassa ao mover: `./f acervo deformacao NOME --acao E` (ou `--clipe`) dá quadro, região e o que os braços fazem, contra o original. É medida, abra a sequência. Unidades e limites em [Deformação da pele](../../../docs/DEFORMACOES.md).

**Retomada obrigatória** ([guia](../../../docs/RETOMADA.md)). No início, ao retomar e antes de editar, validar ou entregar, rode `./f estado retomar NOME --pedido ID --acao E --regiao braco --json` com a ação e a região do pedido. Registre parâmetros com unidade e janela, provas com `depende` em `animacao` e `rig`, restrições e, à parte, a hipótese. Antes de criar movimento, veja rejeições e referências a reusar. A Forja confere as assinaturas sozinha, sem hash manual. A/B não aprova.

## Antes de escrever um clipe
1. Diga numa frase o que o jogador precisa entender e o que o personagem sente. 2. Folha do original com 15 quadros. 3. Escreva só as três poses e olhe em `--vistas jogo`.
4. Preencha: arrasto, pés, impacto, vida. 5. `./f video` ao lado do original e sequência de quadros; depois `./f ritmo` e `./f revisar`.

## Três níveis
1. **Clipe novo, à mão,** para o que mais se vê: idle, corridas (inclusive `haste`), ataques, habilidades, provocação, risada.
2. **`Animador.encarnar`** no resto: guarda a ação e a direção da Riot, troca a postura (quadril baixo, costas curvas, base larga). `forca` .4 a .6 com
   adereço na mão, 0 em acrobacia.
3. **Física e vida própria** em todos, novos ou não.

## Sempre
- **Todo clipe que o jogo toca,** inclusive os da pasta da skin base: `P.anims()` já os lista, e `./f construir` traz do jogo os que faltam. Osso que mudou de pai pede regravar todos.
- **Mantenha** número de quadros, quadro do dano e escala dos ossos de arma: jogo e efeitos dependem deles.
- **Silhueta na câmera do jogo.** Golpes em arco largo se leem de cima; estocada precisa do corpo numa linha.
- **Um golpe, um protagonista.** Quatro tentáculos batendo juntos tapavam o corpo. Um par bate depois da garra, os outros recolhem.
- Não copie movimento de outro campeão: aqui a animação é feita à mão.
- Peça das costas, tentáculo, capa: skill `animar-tentaculo-pano-asa-cabelo`. Olho, boca e careta: `animar-rosto-e-semelhanca`.

## Só acaba quando
1. Você abriu a sequência do gesto principal (de 1 em 1 ou 2 em 2 quadros), na câmera do jogo, com o original ao lado.
2. Escreveu, com número de quadro, o que ainda está pior que o original. "Nada" quase nunca é verdade.
3. `./f revisar NOME --fotos 12` rodou sem `DEFEITO` nem `NÃO VISTO`, e a imagem foi aberta.
4. Registrou a prova e passou pela skill `criticar-antes-de-mostrar`.
