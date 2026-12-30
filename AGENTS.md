# Forja de Skins: instruções para qualquer agente

Cria skins de League of Legends por código. Responda no idioma do usuário. **O dono** pediu a skin e a julga, no jogo. Chegue logo a uma versão testável.

Só pergunta ou pesquisa? Não crie projeto nem registre pedido: abra `comparar-com-a-riot`.

## O ciclo
0. **Pedido.** `./f estado situacao NOME` e `./f estado pedido NOME ID "fala literal"`. No arquivo do clipe (em malha, textura e efeito, no topo da etapa) escreva `INTENCAO`, 1 frase, e `CRITERIOS`, até 3 que se veem ou se medem; ao menos um diz o que será DIFERENTE do original. A primeira volta congela os dois.
1. **Ficha.** `./f ficha NOME CLIPE`: tempo, dano, apoios e alcance que o movimento novo respeita.
2. **Rascunho.** Movimento novo: até 3, por parâmetro, numa folha só. Conserto localizado: 1.
3. **`./f ver NOME CLIPE`** gera só o clipe, mede e conta a volta. Abra a imagem. Sem `ver` não há volta. Malha, textura e efeito: `./f ver NOME idle1 --etapa 01`, `02` ou `04`.
4. **Escolha.** Sai o que bloqueia. Em parado, corrida, ataques e magias, o subagente `critico-de-skin` compara em duas consultas (`criticar-antes-de-mostrar`). Nos outros, você abre a imagem e segue.
5. **Até 2 correções**, partindo da escolhida, só no trecho que falhou. Piorou? `./f ver NOME CLIPE --fica N`. Passou nos critérios e nada bloqueia: pare. Se o ver disser que não sabe medir, confira isso na imagem antes de parar.
6. **Fim.** `./f construir NOME` uma vez, uma rodada de conserto só do que bloqueia, `./f empacotar NOME` e `./f video` em velocidade real. Diga o que mudou, até 5 sobras e o que NÃO foi testado no jogo.

Só fala nova do dono abre outras voltas. Defeito fora do pedido é sobra, não volta. Se ele impede o pacote, conserte só o que impede e diga ao dono.

**O pedido decide a origem do movimento.** Movimento novo segue a ficha e é criado aqui. `encarnar` só para manter a ação da Riot.

**Bloqueia:** não abre; clipe falta ou quebra; rasgo à vista; peça some ou sobra; membro ou arma dentro do corpo ou do chão, além do original, no clipe mexido; arma longe da mão ou do alvo, se a ficha sabe. **O resto é nota.**

## Qual skill abrir (`.agents/skills/<nome>/SKILL.md`)
| Pedido | Skill |
|---|---|
| skin nova, continuar projeto | `criar-ou-continuar-skin` |
| corpo: andar, golpe, magia, pose, "duro" | `animar-corpo` |
| tentáculo, cauda, capa, asa, cabelo | `animar-tentaculo-pano-asa-cabelo` |
| rosto, expressão, semelhança | `animar-rosto-e-semelhanca` |
| partícula, míssil, brilho | `fazer-efeitos-de-habilidade` |
| forma, arma, peso que rasga | `modelar-malha-e-pesos` |
| textura, relevo, "esticado" | `pintar-textura-e-uv` |
| paleta, "escuro", "destoa" | `escolher-cores-estilo-lol` |
| atravessa, estalo, peça que some | `achar-defeitos-nos-clipes` |
| escolher versão, "não era isso" | `criticar-antes-de-mostrar` |
| "a Riot faz assim?", referência | `comparar-com-a-riot` |
| osso, BIN, WAD, evento | `entender-arquivos-do-campeao` |
| pacote, instalar | `conferir-e-empacotar` |

## Convenções
- Metros, Z para cima, **frente em −Y**, esquerda do personagem em +X. Só `esqueleto.py` converte.
- Um arquivo por clipe em `skins/NOME/clipes/`. O que as etapas partilham fica em `comum.py`. Leia com `P.orig`/`P.novo` e grave com `P.saida`.
- Osso novo no FIM do SKL. Código e textos em português, diretos.

## Cuidados
- Nunca altere a instalação do jogo. Nunca versione arquivo da Riot, `.fantome`, foto pessoal ou chave.
- O que o dono aprovou não se mexe. Arquivo partilhado com outras skins do campeão pode mudar.
- Um comando pesado por vez. Sem disco a Forja se recusa; só o dono manda forçar.
- Várias sessões: veja a hora do arquivo antes de editar; troque só o trecho.
- Sem serviço pago ou externo.
- Abra uma vez `./f visualizar --ao-vivo NOME`: o dono acompanha, salvo se dispensar.

Comandos: `./f --help` e [COMANDOS](docs/COMANDOS.md). Instalação: `./preparar.sh`. Porquês do ciclo: [FUNDAMENTOS](docs/FUNDAMENTOS.md).
