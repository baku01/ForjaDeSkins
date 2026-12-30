---
name: criar-ou-continuar-skin
description: "Conduz uma skin de LoL do pedido ao pacote: tema novo para um campeão (faz uma skin de lobisomem, de criatura, de personagem de filme), ou a continuação de um projeto de skins/ de onde parou. Use quando pedirem para fazer uma skin, quando ela ainda for só outra cor, ou no começo de uma sessão sem etapa definida."
---

# Conduzir uma skin

O ciclo está no `AGENTS.md`. Aqui está como decidir dentro dele.

**Continuando?** `./f estado situacao NOME`: o que está aberto, o que o dono aprovou e não se mexe, o que rejeitou e com que frase. Projeto sem esse arquivo: `./f estado iniciar NOME` e registre as falas que ainda valem. O mecanismo já rejeitado não volta com outro número.

**Do zero?** Siga `docs/PASSO_A_PASSO.md`.

**Entenda o pedido.** "Skin da criatura X" quer dizer *só* a criatura, com o esqueleto do campeão por dentro. Não é fusão nem repintura. Teste: cobrindo as armas, alguém reconhece o tema pela silhueta preta? Se não, falta malha, não cor.

**Skin nova: pergunte uma coisa só no começo,** qual skin a pessoa tem na conta. Em projeto que já existe, não pergunte. Se não tiver a do slot, use `tambem_em` (skill `conferir-e-empacotar`).

**Critério bom se vê ou se mede.** "Mais fluido" não serve. "O peito chega 2 quadros depois do quadril" serve. De um corpo de referência, meça larguras em 5 alturas (ombro, peito, cintura, quadril, coxa); olho engana.

**Volta inteira cedo.** Rascunho das etapas 01 a 04, depois refino. Corrigir a cintura com a textura já fina custa em dobro.

**Gaste onde se vê.** Parado, corrida, ataques e magias recebem rascunhos e juiz. Os outros clipes recebem uma olhada sua.

**O que o dono aponta costuma ser sintoma.** "Parece esticado" era densidade de UV. "Parece liso" era falta de relevo na luz. "Estranho" era cintura que não seguia o tronco. Procure a causa e corrija ali.

**Equilíbrio de detalhe.** Se uma peça ficou rica, as vizinhas parecem inacabadas. Diga isso ao dono como sobra, ou suba todas se o pedido for a skin inteira.

**Antes de cada etapa** abra a skill dela na tabela do `AGENTS.md`. Exemplo pequeno que roda do começo ao fim: `modelos/exemplo/README.md`.
