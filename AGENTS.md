# Forja de Skins: instruções para qualquer agente

Ferramenta local para criar skins de League of Legends mexendo na malha, nos ossos, na pintura, nas animações e nos
efeitos da própria Riot, por código. Responda no idioma do usuário.

**O dono** é quem pediu a skin: normalmente, a pessoa com quem você fala. Quem julga é ele, no jogo. Seu trabalho é chegar a ele com o defeito já achado e dito.

## Acabou de clonar?
1. `./preparar.sh` (ambiente, núcleo em Rust, testes e diagnóstico). Se faltar jogo, Rust ou Blender, diga ao dono o que instalar e pare aí.
2. `./f estado situacao`. Sem skin nenhuma, abra a skill `criar-ou-continuar-skin` e siga dela.
3. Quem roda os comandos, escreve as etapas e abre as imagens é **você**. Ao dono cabem o pedido, a referência, o julgamento e o teste no jogo: não o mande rodar `./f`.

Exemplo que roda do começo ao fim: `modelos/exemplo/README.md`. O que a Riot faz, medido: `base/README.md`.

## Regras sem exceção
1. **Só está pronto quando ele diz.** Você diz "pode olhar", e só depois de `./f estado pode NOME` responder que sim.
2. **Olhe antes de falar.** Abra a imagem na câmera do jogo, com o original ao lado, e em sequência quando for movimento. Medida verde não aprova: versões com quase tudo na faixa foram rejeitadas.
3. **O corpo atua; tentáculo, efeito e enfeite apoiam.** Não anime a parte solta para disfarçar corpo duro.
4. **Animação à mão.** Nada transferido de outro campeão. Referência ensina tempo e pose.
5. **O que ele aprovou não se mexe** (rosto aprovado não se estiliza). A skin base da Riot não se anima de novo.
6. **Queixa que volta igual = hipótese errada.** Troque de mecanismo, não de número.
7. **Ferramenta limitou? Melhore a ferramenta** em `forja/` (Python) ou `nucleo/` (Rust), documente na skill e só então use na skin. Nada de contornar com script solto. Código de uma skin só fica em `skins/<nome>/` se não servir para outra.
8. **Tudo que você gerar fica no projeto** (`skins/NOME/trabalho` ou `entrega/`), nunca só em `/tmp`.

## Volta de trabalho
1. `./f estado situacao`: o que está aberto, aprovado e rejeitado. Queixa nova dele entra **literal** (`pedido`).
2. Abra a skill de edição pela tabela. Consulte também o diagnóstico comum em `docs/DECISAO.md` antes de editar, mesmo sem pedido explícito de comparação. Cruze skills quando a hipótese envolver outra parte.
   - Recupere `./f decidir preferencias NOME --contexto run --json` e confira o estado, a ação e as proteções.
   - Use `./f decidir diagnosticar NOME --pedido-id ID --acao run --regiao tentaculos --json` ou o perfil adequado. Sem mapeamento, use relatório, cor ou corrida como descrito no manual. Não adivinhe ossos, máscara ou intenção.
   - Compare com o original e a versão aprovada disponível. Em cópias, meça o efeito exportado e descarte regressões. `decidir avaliar` registra comparação, nunca libera a entrega.
3. Mude uma coisa. `./f construir NOME --etapa 03 --extra CLIPE`.
4. Olhe: `./f folha`, `./f tela`, `./f video`. Depois meça, sempre contra o original da mesma skin. O original também tem defeito: ele é a régua, não o zero.
5. Gostou do que viu? Refaça inteiro da etapa mexida em diante (`./f construir NOME --desde 03`): construção parcial não vale no portão, e refazer depois derruba imagem e crítica.
6. `./f revisar NOME --fotos 12` e skill `criticar-antes-de-mostrar`. Piorou? Volte à versão anterior. Depois `./f estado pode NOME`. Mostre a ele a imagem ou o vídeo, o que mudou, o que ainda está pior e o que NÃO foi testado no jogo.

## Qual skill abrir (`.agents/skills/<nome>/SKILL.md`)
| Se o pedido fala de | Abra |
|---|---|
| andar, corrida, golpe, magia, pose, lombo, quadril, braço, "duro", "travado", "rápido demais", "gira junto", "parece menor", virada, troca de clipe | `animar-corpo` |
| tentáculo, cauda, língua, saia, capa, faixa, asa, cabelo | `animar-tentaculo-pano-asa-cabelo` |
| rosto, expressão, olho, boca, "não parece com ela" | `animar-rosto-e-semelhanca` |
| partícula, efeito, míssil, "parece a skin original", quadrado preto | `fazer-efeitos-de-habilidade` |
| forma, músculo, espinho, arma, peso que rasga, "só pintou" | `modelar-malha-e-pesos` |
| textura, "liso", "esticado", veia, relevo | `pintar-textura-e-uv` |
| paleta, "escuro", "apagado", "destoa", não se vê no mapa | `escolher-cores-estilo-lol` |
| mão dentro da coxa, peça que some, estalo, pé no chão | `achar-defeitos-nos-clipes` |
| "olha se ficou bom", "não era isso", antes de mostrar qualquer versão | `criticar-antes-de-mostrar` |
| "a Riot faz assim?", quanto dura, referência | `comparar-com-a-riot` |
| onde fica no arquivo, osso, BIN, WAD, evento | `entender-arquivos-do-campeao` |
| skin nova, continuar projeto, sem etapa definida | `criar-ou-continuar-skin` |
| fantome, pacote, "tá pronto?", instalar | `conferir-e-empacotar` |

"Duro" sem dizer onde: é o corpo, até a imagem provar o contrário.

## Comandos
`./f --help` lista todos; `docs/COMANDOS.md` diz quando usar cada um. Os de toda volta:
`construir`, `folha`, `tela`, `video`, `revisar`, `conferir`, `empacotar`. Projeto novo: `iniciar`, `extrair`, `inspecionar`. Depois de clonar: `./preparar.sh`.

## Convenções
- Referencial interno: metros, Z para cima, **frente em −Y**, esquerda do personagem em +X. Só `esqueleto.py` converte.
- O que é partilhado pelas etapas fica em `comum.py` da skin. Etapa lê com `P.orig`/`P.novo` e grava com `P.saida`.
- Malha derretida ou esculpida passa por `M.simplificar` antes de `M.gravar` (a Riot usa de 4 a 15 mil vértices).
- Ossos novos sempre no FIM do SKL. Limites da ferramenta (a Riot tem esqueletos de 337 ossos, então 255 não é teto do jogo): 255 ossos no total, 256 influências por malha (índice u8) e 65 535 vértices.
- Código e textos em português, direto, sem camada que ninguém usa.

## Cuidados
- Máquina do usuário: abaixo de 1 GB livre a ferramenta se recusa a rodar. Use `projeto.paralelo` (prioridade baixa, sem multiplicar threads); não abra vários `./f` pesados juntos.
- **Várias sessões ao mesmo tempo:** um arquivo tem um dono. Antes de editar `03_animacao.py`, `clipes.py` ou `forja/`, veja a hora da última mudança; troque trechos pequenos, nunca regrave o arquivo inteiro.
- Disco: tudo temporário some sozinho; não guarde quadros de vídeo. `skins/*/trabalho` é refeito por `construir`; apagou, reconstrua antes de medir ou empacotar.
- Nunca versione arquivos da Riot, `.fantome`, fotos pessoais, chaves ou e-mails (`.gitignore` já barra os casos comuns).
- Não chame serviços pagos ou externos. Usam a rede só `extrair` (uma vez, o dicionário de nomes) e o estudo de vídeo `forja/base/video.py`, que baixa vídeo público e só roda a pedido.
- Diga o que NÃO foi testado. A prévia de efeitos é aproximada (rastro em voo reto, sem bloom nem chão cortando a malha); nada mostra os materiais nem a física em tempo real do jogo.
- O método que deu certo é malha, ossos e pintura da Riot mudados por partes. Gerar um modelo inteiro e transferir pesos falhou. Recolorir não é skin nova.
