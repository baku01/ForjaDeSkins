---
name: criticar-antes-de-mostrar
description: "Julga se o resultado está bom com olhos de quem não o fez, comparando com o original na câmera do jogo. Use antes de mostrar qualquer versão ao dono, quando pedirem para olhar com calma se ficou bom, e quando ele disser que não era isso, que não corresponde às expectativas ou que piorou sem dizer onde."
---

# Criticar antes de mostrar

**Toda comparação consulta o catálogo antes** e registra fonte, registro, versão, hash, compatibilidade e incertezas. Sem registro necessário ou compatível, o resultado é inconclusivo. [Regra](../../../docs/VALIDACAO.md#catálogo-em-toda-comparação).

A crítica de entrega se aplica à edição da skin. Para uma referência independente, abra o PNG por Read e confira identidade, pose, material e enquadramento. Veja `docs/REFERENCIAS.md`. Os procedimentos de edição abaixo são independentes da pesquisa.

**Investigação** — `./f decidir consultar NOME` com `--json`. Separe movimento observado no clipe, simulação do grafo com `--dominio troca --clipe Idle1 --para Run` e resposta ao clique no cliente. A curva de virada usa `--dominio virada --angulo -90`. Pare na leitura até haver pedido de edição. Aprofunde por ID e reutilize a consulta em cópia conforme `docs/CONSULTA.md`.

**Opções para investigar uma edição** — Para alternativas cegas, inspecione os arquivos de `previas.cega` antes das medidas. Registre o parecer do crítico separado do voto humano e mantenha o portão de estado. Fluxo comum em `docs/DECISAO.md`.


Quem fez acha bom. Por isso o julgamento é de outro: um agente que **não viu o trabalho nem a sua explicação**.

**Retomada obrigatória** ([guia](../../../docs/RETOMADA.md)). No início, ao retomar e antes de editar, validar ou entregar, rode `./f estado retomar NOME --pedido ID --acao E --regiao braco --json` com a ação e a região do pedido. Confira restrições, rejeições e provas vencidas antes de pedir a crítica. Comparação A/B é preferência e não aprova. A aprovação é só o veredito do dono.

## Prepare (quem fez)
1. Refaça inteiro, da etapa mexida em diante: `./f construir NOME --desde 03`. Refazer depois derruba a imagem e a crítica.
2. Para cada item aberto no `estado.json`, gere a comparação do clipe inteiro ou do gesto principal, original em cima:
   `./f tela NOME CLIPE:0,2,4,6,8,10,12,14 --versoes riot ANTERIOR=ARQUIVO.fantome nova` ou `./f folha NOME CLIPE:... --contra --vistas jogo,lado`. Grave em `skins/NOME/trabalho/`.
3. Registre: `./f estado prova NOME ID ARQUIVO --vi "quadro 6: o quadril já foi e o peito ficou; quadro 10: ..."`. Escreva o que VIU, com quadro. Não o que fez.

## Peça a crítica
As [três provas, as duas passagens e o cruzamento](../../../docs/VALIDACAO.md#revisão-cega-em-duas-passagens) estão em `docs/VALIDACAO.md`.
- **Claude Code e Cursor:** subagente `critico-de-skin`. **Codex:** agente `critico_de_skin`. Sem subagente, abra uma sessão nova, sem este histórico. Se nada disso for possível, declare autorrevisão.
- **Primeira passagem, cega:** depois de `./f validar NOME` e das provas, envie a saída de `./f estado cega NOME` e as mídias, sem a queixa. Junte `trabalho/aparencias.png`, que mostra cada estado das peças pelos quatro lados. Gere também câmera lenta e outros ângulos (`./f video NOME CLIPE --lento 3`, `./f folha NOME CLIPE:... --contra --vistas todas`). Salve o JSON e rode `./f estado cega NOME CEGA.json`.
- **Segunda passagem, informada:** no mesmo revisor e com o mesmo `quem`, envie a saída de `./f estado rodada NOME`, as mídias, as referências e as curvas. Omita a solução e as suas notas.
- Ele responde às perguntas de `references/perguntas.md` e às `leituras_pedidas` em JSON. Salve como veio em `skins/NOME/trabalho/` e registre: `./f estado critica NOME CRITICA.json`.
- Autorrevisão registra `independente: false` e não libera.

## Use a resposta
- **`igual_ao_original`** só prova o pedido quando a fala manda manter ou voltar ao original. Nos outros pedidos, e quando a pergunta exige efeito próprio, impede a entrega.
- **"Duro", "rápido" e "sem fluidez" ele não julga bem** em fotos: use `./f tela --video` (no ritmo do jogo), `./f arcos` e `./f qualidade` (estes dois na taxa do arquivo: clipe com ritmo próprio no grafo sai com outro tempo). Ele aponta bem o que tapa o corpo.
- **Ele aponta, não decide:** reprovou até uma skin oficial da Riot, o que não torna o defeito aceitável nem prova que o crítico errou. Discorda? `./f estado contesta NOME ID PERGUNTA --vi "quadro 6: ..."`; o dono ouve os dois lados. A [defesa](../../../docs/VALIDACAO.md#exagero-pedido-e-defesa) não solta a queixa central, o que piorou nem as verificações integrais.
- **"nao" com quadro** é pista forte: abra a imagem nele. Se for defeito, conserte. Confira se o conserto **entrou na imagem**; nem sempre entra.
- **Piorou em relação à versão anterior?** Volte a ela. A última nem sempre é a melhor.
- A queixa central precisa de resposta conclusiva. Contestação e número de voltas não anulam uma reprovação em `defeito_do_pedido` ou `pior_que_antes`. Se faltar evidência, informe o bloqueio.
- **O crítico não aprova nada.** Modelo que enxerga erra defeito de movimento e tende a dizer "sim". "Sem defeito visto" quer dizer só isso.

## Quando o dono disser "não era isso" sem dizer onde
Não adivinhe. Rode a crítica contra o original e contra a última versão de que ele gostou. Leve **duas ou três diferenças concretas**, com imagem, e pergunte qual é.

## Calibre
Mudou as perguntas? Ponha o crítico à prova: uma versão que o dono rejeitou e **outra skin oficial do mesmo campeão** no lugar da nossa, com a mesma fala nos dois (`./f tela NOME CLIPES --versoes riot nossa=ARQUIVO.fantome`).
Olhe se os defeitos são OUTROS, não quantos: no nosso teste, o número de "nao" empatou. Cada veredito novo do dono vira uma pergunta ou corrige uma.
