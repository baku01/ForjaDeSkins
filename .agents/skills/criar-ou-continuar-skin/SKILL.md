---
name: criar-ou-continuar-skin
description: "Conduz uma skin de LoL do pedido ao pacote: tema novo para um campeão (faz uma skin de lobisomem, de criatura, de personagem de filme), ou a continuação de um projeto de skins/ de onde parou. Use quando pedirem para fazer uma skin, quando ela ainda for só outra cor, ou no começo de uma sessão sem etapa definida."
---

# Conduzir uma skin

**Toda comparação consulta o catálogo antes** e registra fonte, registro, versão, hash, compatibilidade e incertezas. Sem registro necessário ou compatível, o resultado é inconclusivo. [Regra](../../../docs/VALIDACAO.md#catálogo-em-toda-comparação).

Se a intenção for somente pesquisa de imagem, use `./f referencia buscar` e `./f referencia render`, abra o PNG com Read e entregue a referência sem iniciar projeto. Veja `docs/REFERENCIAS.md`. Os procedimentos de edição abaixo são independentes da pesquisa.

**Continuando?** Leia primeiro `skins/NOME/estado.json` (`./f estado situacao NOME`): o que está aberto, o que ele já aprovou e não se mexe, o que ele rejeitou e com que frase.
Sem o arquivo: `./f estado iniciar NOME`, e registre com `pedido` as falas que ainda valem.

**Do zero?** Siga `docs/PASSO_A_PASSO.md`. Aqui está como decidir.

**Entenda o pedido.** "Skin da criatura X" quer dizer *só* a criatura, com o esqueleto do campeão por dentro. Não é fusão nem repintura.
Teste: cobrindo as armas, alguém reconhece o tema pela silhueta preta? Se não, falta malha, não cor.

**Escreva o aceite antes de começar**, a partir das referências, um item por linha no `estado.json` (`pedido`), e confira contra ele a cada folha. Ao comparar corpo, meça larguras
em 5 alturas (ombro, peito, cintura, quadril, coxa) na referência e na sua folha; olho engana.

**Pergunte uma coisa só no começo:** qual skin a pessoa tem na conta. Se não tiver a do slot, use `tambem_em` (skill `conferir-e-empacotar`).

**Trabalhe em volta completa.** Rascunho das etapas 01 a 04 cedo, depois refine. Corrigir a cintura com a textura já fina custa em dobro.

**O que o usuário aponta costuma ser sintoma.** "Parece esticado" era densidade de UV. "Parece liso" era falta de relevo na luz.
"Estranho" era cintura que não seguia o tronco. Procure a causa, meça, corrija na ferramenta.

**Equilíbrio de detalhe.** Se uma peça ficou rica, as vizinhas parecem inacabadas. Suba todas ao mesmo nível.

**Recursos de edição e validação.** Antes de pintar: `escolher-cores-estilo-lol` (analise, escreva o que destoa, depois mude). Antes de animar: `animar-corpo`. Depois de QUALQUER mudança de
malha ou animação: `achar-defeitos-nos-clipes`, com a imagem aberta. Antes de mostrar ao dono: `criticar-antes-de-mostrar`. Quem diz se pode mostrar é `./f estado pode NOME`. O portão não cobre tudo: a entrega segue as três provas de `docs/VALIDACAO.md`.

**Lugares esquecidos:** risada, dança, provocação, recall, morte, renascimento; a sombra ou o clone; armas que só aparecem em um
golpe; adereços da piada; a tela de carregamento.

Exemplo pequeno que roda do começo ao fim, com a API de poses numa tabela: `modelos/exemplo/README.md`.
