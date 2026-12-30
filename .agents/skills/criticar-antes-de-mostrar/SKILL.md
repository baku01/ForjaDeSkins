---
name: criticar-antes-de-mostrar
description: "Escolhe entre versões de um clipe com olhos de quem não o fez, comparando em pares contra a intenção e os critérios do pedido. Use depois de `./f ver` em parado, corrida, ataques e magias, quando pedirem para olhar com calma se ficou bom, e quando o dono disser que não era isso, que não corresponde às expectativas ou que piorou sem dizer onde."
---

# Escolher a versão

Quem fez acha bom. Por isso a escolha é de um agente novo, que não viu o trabalho nem a sua explicação.

## A escolha, em duas consultas por clipe
1. Tire antes o que **bloqueia** (lista no `AGENTS.md`). Sobrou uma versão só? Não há o que comparar: siga.
2. `./f ver NOME CLIPE --juiz` imprime a intenção e os critérios congelados e grava duas folhas, em ordens opostas, com as versões numeradas. A última linha diz qual é qual: é só para você.
3. Chame dois juízes **novos**, um por ordem. **Claude Code e Cursor:** subagente `critico-de-skin`. **Codex:** agente `critico_de_skin`. Cada um recebe a intenção, os critérios e a folha dele, sem a linha da chave. Não diga qual é a nova, o que mudou nem qual você prefere.
4. Traduza os números pela chave. Os dois escolheram a mesma versão: fica ela. Discordaram ou empataram: **fica a anterior**. Se são rascunhos e não há anterior, fica o que cumpre mais critérios medidos (aposta, `docs/FUNDAMENTOS.md`).
5. `./f ver NOME CLIPE --fica N` repõe a versão escolhida (`1B` é o rascunho B da volta 1; ponha em `PARAMS` os valores que ele imprime). A correção seguinte parte dela e muda só o trecho que falhou.

Nos outros clipes, abra a imagem você mesmo e siga. Sem subagente, escolha pelas medidas e pelos critérios e diga ao dono que não houve juiz independente.

## O que o juiz não decide
- **Semelhança com a Riot não é pergunta.** Perguntado sobre ela, ele premia a cópia. Por isso a folha dele nem traz o original.
- **Sem nota de 0 a 10.** Comparar em pares concorda mais com gente do que nota solta (`docs/FUNDAMENTOS.md`).
- **"Duro", "rápido" e "sem fluidez" ele julga mal** em quadros parados. Use as medidas do `ver` e o vídeo.
- **Contato, tempo e colisão** são da ferramenta.
- **Ele não aprova.** Quem julga é o dono, no jogo.

## Quando o dono disser "não era isso" sem dizer onde
Não adivinhe. Compare com a última versão de que ele gostou, ache **duas ou três diferenças concretas**, mostre em imagem e pergunte qual é. A resposta é fala nova: registre com `./f estado pedido`.
