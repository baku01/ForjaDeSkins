# Investigação e validação de uma edição

Pesquisa isolada de referências continua sem estado. Para editar, leia `./f estado situacao NOME` e registre a fala literal com `./f estado pedido NOME ID "fala" --clipes run`. Retome a mesma queixa com `veredito` e preserve as rejeições. Registre intenções independentes em itens verificáveis. Nunca invente aprovação.

## Catálogo em toda comparação

Regra do dono, válida para pesquisa, comparação e edição. **Toda operação de comparação consulta um catálogo antes**, seja entre campeões, skins, peças, clipes, curvas, efeitos, imagens ou versões de um projeto. Catálogo é um registro local que identifica o item, como o [catálogo de componentes](CATALOGO.md), o [de referências](REFERENCIAS.md) ou a base de medidas.

Para cada lado comparado, anote o que vem abaixo.

| Campo | O que registrar |
|---|---|
| Fonte | catálogo consultado e origem do item, como cliente, base versionada ou projeto |
| Registro | ID campeão/slot, peça, ação, variante e clipe que se aplicam |
| Versão | patch e assinatura das medidas ou versão do pacote |
| Hash | assinatura do conteúdo comparado |
| Compatibilidade | esqueleto, ação e variante, relógio, detector, janela, escala e patch, com o que difere |
| Incertezas | o que é inferido, estimado, sem cobertura ou não inspecionado |

As versões de um projeto, como partida e nova, não são itens do catálogo. Elas se identificam por hash e versão, ligados ao registro do campeão e slot de onde saíram.

**Registro necessário ausente ou incompatível torna o resultado inconclusivo.** Isso vale mesmo que as imagens pareçam suficientes. Inconclusivo não aprova nem reprova, não conta como prova e não libera a entrega. Diga o que falta. Na resposta do crítico, use `nao_da_para_ver`.

A regra não exige indexação completa. Um recorte local com os itens comparados basta, com a cobertura declarada. Não rode lotes durante uma sessão de jogo.

### O que a CLI consulta e recusa

Em projeto, a consulta usa o banco local `base/dados/lol.sqlite`, só para leitura. Ela prova o campeão e slot pelos caminhos de malha e esqueleto do `skin.toml` e pelo conteúdo dos ANM originais no patch do banco, e resolve as referências externas por `personagem/slot`. A resposta traz `estado` (`ok` ou `inconclusivo`), `motivo`, `versao`, `patch`, `banco`, `assinatura` e `registros`.

- `investigar`, `--conclui`, `--exagero` e `validar` param com `COMPARAÇÃO RECUSADA`. O portão refaz a consulta e exige a mesma assinatura.
- Os comandos que põem a skin contra a Riot também recusam, como `revisar`, `ritmo`, `vfx`, `video`, `estrutura`, `conferir`, `empacotar` e `estudo comparar` ou `fora`.
- `folha` e `cena` sem `--contra` e `tela` de uma versão só, sem `--medir`, são prévia e não consultam.
- Sem o banco, rode `./f base restaurar`. Objeto sem par na Riot precisa de `catalogo_comparacao.registrar_construcao(pasta, descricao)`, que só existe em Python.

A consulta prova a origem do projeto. Ela não cobre os seis campos da tabela para cada imagem ou curva, e os arquivos do cliente das referências não são abertos. O que faltar você anota.

## Existir no original não é aceite

Um defeito que o original ou a partida também têm continua sendo defeito. Registre a origem e corrija-o quando for relacionado e autorizado, ou declare-o ao dono. `igual_ao_original` descreve de onde ele vem.

## O fluxo e o que cada passo confere

| Passo | Comando | O que a ferramenta confere | O que continua com quem edita |
|---|---|---|---|
| Registrar | `./f estado pedido`, `./f estado veredito` | guarda a fala literal e conta as rejeições | separar as intenções |
| Investigar | `./f investigar NOME ID`, depois `--conclui F.json` | catálogo, causa, referências, critérios e proteções. Grava o plano e a partida | conferir a lista da ação |
| Construir | `./f construir NOME --desde ETAPA` | carimbo de cada etapa inteira | cópia e reversão |
| Inspecionar | `./f revisar NOME --fotos 12` | nada no portão exige este passo | abrir as imagens e comparar |
| Empacotar e validar | `./f empacotar NOME`, `./f validar NOME` | pedido, qualidade e regressão da ação inteira, estrutura, integridade e pacote | julgar o que não tem número |
| Provar | `./f estado prova NOME ID IMAGEM --vi "..."` | imagem atual e o que se viu | escolher mídias que mostrem tudo |
| Passagem cega | `./f estado cega NOME`, depois `cega NOME CEGA.json` | autoria, independência, rodada e formato | não mostrar a queixa |
| Passagem informada | `./f estado rodada NOME`, depois `critica NOME CRITICA.json` | mesmo revisor, imagem citada, leituras pedidas | importar a resposta sem editar |
| Liberar | `./f estado pode NOME` | refaz o registro pelo disco e cobra as duas passagens | dizer o que falta. Quem aprova é o dono |

Liberar significa que pode mostrar. Não é aprovação artística.

## Três provas independentes

Cada entrega responde às três, com evidência própria. Passar em uma não dispensa as outras.

1. **Pedido e rejeições.** Cada fala literal e cada rejeição anterior tem uma resposta visível, com imagem, intervalo e o critério ligado a ela.
2. **Qualidade do todo, antes e depois.** A ação completa é comparada entre original, partida e nova. Entram os defeitos que já existiam, mesmo sem relação com o pedido. Cada um é corrigido ou declarado.
3. **Regressões e regiões protegidas.** O que estava melhor na partida continua assim e o que o dono aprovou não mudou.

`./f validar` grava `trabalho/integral.json` e conta as três provas em separado, com aprovadas, reprovadas, inconclusivas, não executadas e não aplicáveis. Uma não compensa a outra, e prova sem nenhuma verificação aprovada não passa.

- Tudo o que não é `aprovado` ou `nao_aplicavel` bloqueia, inclusive `inconclusivo` e `nao_executado`.
- O defeito que já vinha da partida bloqueia. Quando o original também passa do limite, a verificação fica inconclusiva e vai para o revisor.
- Itens sem medidor ou sem norma só fecham na passagem informada, em `leituras`.
- O escopo sai dos hashes dos arquivos, não do que o autor diz ter mudado. Ele só cresce.
- A última versão que o dono aprovou é comparada de novo. Sem medida guardada, só uma região em `protege` demonstra que continua valendo.
- Três versões seguidas sem melhorar, com a mesma causa, bloqueiam. Pare e entregue o diagnóstico, ou investigue outra causa com `--refaz`.
- A lista de verificações está na versão 3 (`REGISTRO` em `forja/integral.py`). Plano gravado por outra versão é recusado. Repita a investigação e a validação.

## Limites das séries

Cada medida é comparada série a série (propriedade, região, lado e variante), sem agregar antes.

| Situação | Resultado |
|---|---|
| passa do limite com norma, e o original não passa | reprovado |
| sem norma, afasta-se do original mais de 1,5 folga | inconclusivo até corrigir ou registrar o exagero pedido |
| até 1,5 folga sem norma, ou o original também passa | inconclusivo, vai para o revisor |
| quadro sem número que nada explica, ou número que outra versão tinha e sumiu | inconclusivo. Leitura visual não supre |
| clipe sem par, grandeza inexistente nesta forma, ou nenhuma versão com número e uma lacuna que explica | `nao_aplicavel` |
| sem série e sem lacuna, ou clipe não medido | `nao_executado` |

`nao_aplicavel` não bloqueia e também não aprova nada. Ponta de derivada, perna reta, mão longe e peça que o original apaga na mesma fase não contam como furo. Volume só existe em superfície fechada e orientada.

## Cache de medidas

As séries são guardadas por clipe em `.cache/validacao`, com chave que inclui a ferramenta, o projeto e os bytes da versão. A leitura confere o hash de cada arquivo que a medida abriu, e arquivo ilegível é medido de novo. A gravação usa um temporário e troca de uma vez. Os testes desviam o cache para pastas temporárias. O cache é compartilhado entre processos. Numa conferência desta rodada, 6 de 44 arquivos `in_*.json` tinham modificação posterior à criação, o que não prova escrita simultânea.

## Ação completa e critérios prévios

A unidade de revisão é a ação inteira, com entrada, saída, transições, variantes e o que depende dela, como corpo, apêndices, rosto, armas, efeitos, eventos e regiões vizinhas. Um quadro ou a região da queixa não representam a ação.

Antes de editar, fixe em `--conclui` como cada prova será julgada. Liste também as **lacunas quantitativas**, ou seja, o que não tem número, com a imagem ou sequência que vai julgar. Elas seguem visíveis na entrega. Criado um critério depois de ver o resultado, abra nova investigação com `--refaz`.

Os critérios vêm do pedido, da direção e das referências escolhidas. Não há norma artística universal. Uma faixa estatística ou um exemplo de outra skin informam a decisão sem tomá-la.

## Revisão cega em duas passagens

Quem revisa não editou a versão nem recebe hipóteses, notas, código ou a explicação de quem editou. Quem prepara as mídias entrega junto o registro de catálogo de cada uma, que identifica a mídia sem explicar a edição. Registre antes uma prova atual por pedido aberto com `estado prova`.

**Primeira passagem, cega.** `./f estado cega NOME` imprime `skin`, `rodada`, `acoes`, `direcao` e `midias`, sem a fala do dono. Entregue isso e as mídias de original, partida e nova em velocidade normal, lenta e de vários ângulos, inclusive a câmera do jogo. Só as imagens de prova entram na assinatura. Salve a resposta em `skins/NOME/trabalho/` e registre com `./f estado cega NOME CEGA.json`. Não envie `estado rodada` antes, porque ela contém a fala do dono.

```json
{"skin": "NOME", "rodada": "COPIE_DA_CEGA", "quem": "critico-de-skin", "independente": true,
 "achados": [{"regiao": "quadril", "quadros": "5 a 8", "onde": "quadril e peito viram no mesmo quadro", "gravidade": "bloqueante", "preexistente": true, "imagem": "trabalho/x.png"}]}
```

`achados` é obrigatório e pode ser vazio. Cada achado exige `regiao`, `quadros` com número, `onde` com 15 caracteres ou mais e `gravidade` `bloqueante` ou `observacao`. `independente` é `true` só para quem não editou. O mesmo revisor não registra duas vezes a mesma rodada.

**As duas passagens valem para uma construção.** Refazer o pacote troca os dois selos, mesmo que os bytes saiam iguais, porque a geração registra a hora de cada arquivo. Rode `./f validar NOME`, gere a prova e refaça a cega e depois a informada. Par de gerações diferentes, ou em ordem inversa, não libera. Os achados negativos da versão continuam valendo.

**Segunda passagem, informada.** O mesmo revisor, com o mesmo `quem`, recebe a saída de `./f estado rodada NOME`, as referências e as curvas. Ela traz as falas, os retornos, `leituras_pedidas` e `formato_extra`. A resposta segue o modelo de [perguntas.md](../.agents/skills/criticar-antes-de-mostrar/references/perguntas.md) e entra com `./f estado critica NOME CRITICA.json`.

- `retorno: 1` responde à primeira rejeição e `2` à segunda. A resposta sem `retorno` responde ao pedido atual. Cada uma é separada.
- `leituras` fecha o que não tem número. `verificacao` e `clipes` vêm de `leituras_pedidas`, `resposta` é `ok` ou `defeito`, `quadros` tem número, `onde` tem 30 caracteres ou mais e `imagem` existe em `trabalho/` ou `entrega/`. O arquivo é conferido por hash.
- `achados` usa o formato da primeira passagem. Achado `bloqueante` de qualquer passagem reprova a revisão.

Sem revisor independente nas duas passagens, a revisão fica inconclusiva e não libera. Declare a autorrevisão ao dono.

**Cruzamento.** Quem edita junta os achados das duas, sem atribuir hipóteses ao revisor.

| Achado | Passagem | Região | Intervalo | Hipótese | Teste | Estado |
|---|---|---|---|---|---|---|
| o que se vê | 1 ou 2 | onde | quadros ou tempo | causa suposta | medida ou mídia que decide | corrigido, aberto, preexistente declarado ou não confirmado |

Sem reproduzir o vídeo, o ritmo fica sem julgamento.

## Exagero pedido e defesa

**Exagero** vale só quando o dono pediu. Depois da conclusão, declare a verificação, o clipe, o teto, a referência do catálogo e um trecho literal de um pedido ou veredito, com 12 caracteres ou mais.

```sh
./f investigar NOME ID --exagero joelho:run --ate 110 --referencia zed/13 --fala "trecho literal do dono"
```

Isso cria nova versão do plano e exige `./f validar` outra vez. Só aquela verificação naquele clipe, até o teto, deixa de reprovar, e aparece como ressalva. Não dispensa o revisor. As verificações são as chaves de `SERIES` em `forja/integral.py`.

**Defesa** é diagnóstico. `./f estado contesta NOME ID PERGUNTA --vi "quadro 6: ..."` exige 60 caracteres ou mais citando quadro. Ela transforma a reprovação daquela pergunta em ressalva. Não vale para `defeito_do_pedido` nem `pior_que_antes`, e não altera as verificações integrais nem os achados bloqueantes.

## Limites da ferramenta

- Os contratos descrevem código em integração, ainda sem revisão aprovada nem ciclo real numa skin.
- `igual_ao_original` só prova uma intenção quando a fala pede para manter ou voltar ao original. Fala que também pede mudança não conta. Esse reconhecimento é feito por padrões de texto e pode errar, então confira a fala.
- Depois de três voltas, uma reprovação de pergunta fora de `defeito_do_pedido` e `pior_que_antes` pode virar ressalva.
- Sem pedido aberto, o portão não cobra as passagens.
- A ferramenta não prova que o revisor abriu a imagem, que ficou bonito nem que o jogo mostra igual.

## Corrigir na mesma rodada

Corrija na mesma rodada os defeitos relacionados que o pedido autoriza. Os demais são declarados ao dono. Toda correção invalida construção, validação, provas e crítica: repita da etapa alterada em diante, incluindo as duas passagens. Preserve as versões aprovadas e experimente alternativas em cópia.

Se uma nova tentativa não fecha nenhum achado, ou apenas troca um por outro, e não resta hipótese distinta a testar, pare. Entregue um diagnóstico com o que foi tentado, a evidência, o que segue aberto e o que falta para decidir. **O diagnóstico não libera a versão.**

## Antes da edição

1. Execute `./f investigar NOME ID`. Pode ser pesado. A primeira execução mede a versão atual e o original. Guarde as imagens iniciais fora das pastas que serão reconstruídas. A fotografia numérica fica em `.investigacao/`. Se a edição já ocorreu, use `--antes OUTRO_PROJETO` com o mesmo campeão e slot e declare a análise retrospectiva. `--refaz` abre nova investigação após rejeição.
2. Leia as diferenças de `./f estrutura NOME` e examine o ciclo com `./f funcional NOME run --regiao pernas --tudo`. Os eixos usados são estimativas de rotação nos clipes amostrados, com limiar de 3°. A topologia solda posições coincidentes. Consulte também o modelo secundário com `--modelo`. A versão recebida aparece quando existe em `trabalho/base`.
3. Abra referências na câmera do jogo e compare a mesma fase, variante, escala e relógio. Identifique campeão/slot, quadro, procedência e limite da estimativa. Consulte [a pesquisa](pesquisa/FORJA_ANIMACAO_E_VFX.pdf) e a base contextual. Uma estatística descreve uma amostra. Fundamente a direção artística no efeito visível.
4. Use o modelo JSON impresso pelo comando. Os [campos opcionais](#campos-opcionais-da-conclusão) alimentam o plano. Salve fora das fontes da skin e execute `./f investigar NOME ID --conclui F.json` antes de alterar o código. O comando registra a causa proposta, as hipóteses confrontadas com imagem ou medida, as dependências e os alvos. Corrija o tipo sugerido com `--tipo` ao iniciar a investigação se a frase for ambígua.

| Queixa | O que confrontar na sequência |
|---|---|
| Joelho ou passada | Flexão, eixo, torção, direção do pé, apoios, largura, bacia e passagem para a próxima ação. Examine também o lado oposto. |
| Dorso ou queda | Contra-rotação, compressão, extensão, atraso do peito e das pontas, contato, freada, rebote e recuperação. Compare o efeito no chão ao longo das saídas do golpe. |
| Efeito de habilidade | Consulte o grafo e a âncora. Veja conjuração, marca, cortes e impacto no mesmo relógio, com corpo e fundo. Diferencie evento real de efeito inserido manualmente. |
| Forma, cor ou identidade | Compare silhueta, material, leitura da região focal, pesos e oclusões sob a mesma luz, em fundos e poses pertinentes. |

Para movimento e efeitos, confronte duas hipóteses distintas. Para movimento, use propriedades diferentes, por exemplo `run:pernas.pe_aponta_l` e `run:pernas.joelho_eixo_l`. Registre o que muda nas regiões ligadas e na troca de clipe. Os alvos aceitam um intervalo fechado ou uma tolerância como `riot±8`. Pelo menos um deve detectar o problema inicial. Use `sem_medida` com a limitação concreta quando o critério for exclusivamente visual. Ele aparece como ressalva. Referências visuais usam `imagem` relativa ao projeto ou absoluta e `ensina`. Fontes numéricas usam `fonte` como `docs/pesquisa p.31` ou `base/VFX.md` e `ensina`.

### Campos opcionais da conclusão

Fragmento a somar ao modelo do comando. `fala` é trecho literal do pedido em `intencoes`. `rejeicoes` tem uma entrada por rejeição do dono, na ordem e com a fala literal. `verifica` aceita `visual`, `criterio:MEDIDA` ou `cena:NOME` que existam na conclusão.

```json
{"direcao": "corrida pesada, com o peito chegando depois do quadril",
 "intencoes": [{"fala": "a corrida está dura", "verifica": ["criterio:run:pernas.pe_aponta_l", "visual"]}],
 "rejeicoes": [{"fala": "continua dura", "verifica": ["visual"]}],
 "muda": ["*.tex"],
 "referencias": [{"id": "zed/13", "ensina": "o peito chega dois quadros depois do quadril"}]}
```

`direcao` não pode conter a fala do dono, ou fica fora da passagem cega. `muda` lista arquivos além dos do pedido. Cada `id` de referência é resolvido pelo catálogo. A conclusão imprime o plano, os clipes da ação e o que já vinha da partida.

## Depois de editar em cópia

- Reconstrua da etapa alterada em diante. Reabra os arquivos exportados, compare lado a lado e rode `./f revisar NOME --fotos 12`. Abra as imagens. Cubra a [ação completa](#ação-completa-e-critérios-prévios), com emendas, viradas e variantes. Compare regiões protegidas e mantenha os casos locais mais graves visíveis.
- Rode `./f empacotar NOME` e depois `./f validar NOME`. Execute um comando pesado por vez. O relatório em `trabalho/validacao.json` guarda cobertura, critérios, regressões e vínculo com a entrega. Os contatos usam os pares configurados. O inventário de clipes inclui ANM adicionais nas pastas de animação declaradas. Uma variante exclusiva pode ser medida sem par original. As prévias de efeitos usam largura fixa de 650 unidades, até 24 amostras nos primeiros dois segundos. Confira visualmente efeitos longos e recortes. Uma emenda na melhor fase é uma estimativa.
- Se uma regressão for intencional, explique o ganho e a perda com `./f investigar NOME --aceita "run:tronco.torcao" --porque "…"` e repita a validação. Só vale a medida exata daquela construção. A exceção não aprova critério reprovado.
- Abra as comparações finais antes de registrar `./f estado prova NOME ID IMAGEM --vi "quadro 6 …"`. Conduza a [revisão em duas passagens](#revisão-cega-em-duas-passagens). A assinatura vincula perguntas, falas, rejeições, versão e imagens. Ela não autentica a pessoa nem demonstra que abriu a imagem.
- Execute `./f estado pode NOME`. Se faltar evidência, declare a pendência. Uma contestação do autor ou três rodadas não resolvem uma reprovação central. Entregue as comparações, ressalvas e o que falta testar no cliente. O dono decide.

## Limites operacionais

Se o dono estiver jogando e pedir trabalho leve, adie medições de projeto, construção, render, suíte completa e empacotamento. Não agende execução automática. Restrinja leituras ao escopo autorizado. O lembrete de `estado situacao` e o gancho opcional de parada ajudam na retomada. O portão explícito é a verificação de entrega.

## Controles de edição revisados em 24/12/2026 sobre 0c65f55

As regras abaixo só entram na investigação de edição. Consultas, comparação de referências e análise por fase continuam independentes. A assinatura da ferramenta mudou. Para uma investigação desatualizada use `--refaz` com a versão de partida correta, preservando a fala e as rejeições.

### AUD-10 — o que deve permanecer igual

Trecho da conclusão para uma região que pode ser definida pelo esqueleto do modelo principal.

```json
{
  "protege": [
    {
      "nome": "cabeça",
      "ossos": "^Head$",
      "clipes": ["run", "spell3_toidle"],
      "compara": ["forma", "pesos", "movimento"]
    }
  ]
}
```

Use `submeshes` com nomes e/ou `ossos` com expressão regular, `modelo` e `ancora` opcionais. Por padrão compara forma, pesos, cor e, se houver clipes, movimento. A âncora define o referencial do movimento, que sem ela é o mundo. A conclusão resolve nomes na partida e compara a região consigo mesma antes de congelar os arquivos e hashes em `.investigacao/protecao_ID`. A validação relê a cópia e a exportação. O portão confere o conjunto de regiões e as assinaturas.

- `ok` exige evidência mensurável. `mudou` e `inconclusiva` bloqueiam. Lista vazia, seletor inválido, região sem correspondência ou sem área de cor mensurável não passam como preservação.
- Para retirada planejada, inclua `ausente` na região com motivo de ao menos 30 caracteres. O seletor ainda deve resolver e retornar zero vértices na nova versão. Sem proteção intencional use `sem_protecao` com motivo de ao menos 40 caracteres, em vez de `protege`. Omissão gera ressalva e é recusada na conclusão se houver pedido aprovado.
- Peso acumulado de seleção ≥ 0,5. Tolerâncias locais de 0,5 mm na forma, 0,002 em UV, 0,02 em pesos e 2 mm no movimento. A cor tolera até 0,5% dos texels com diferença superior a 16/255, ignora a borda de quatro pixels quando há interior e considera a repetição de UV. Marcas pequenas, triângulos de fronteira, submalhas novas que ocluam a região e materiais precisam de inspeção.
- Cada variante que toca o ANM usa o tique do grafo ou 30 fps se o campo falta. Inclusão, perda ou troca de ritmo é alteração. Sem grafo declarado vale a taxa do ANM. Com grafo sem variante para o arquivo, só as poses são comparáveis. O controle não simula a seleção de clipes pelo jogo.

### Movimento, queda e leitura com efeito

No foco do pedido, uma piora superior a uma unidade perceptível ou uma medida perdida pode barrar a entrega mesmo que outra melhore. Fora dele mantém-se também o limiar de distância de 1,5 unidade. Giro e abertura do joelho são eixos separados. Para esticar ou comprimir exija hipótese confirmada na família e no clipe. Ao mudar `tronco_encolhe`, inclua `CLIPE:tronco.encolhe_que_fica`. É o encurtamento residual positivo em relação ao repouso pela mediana do último oitavo, com ao menos dois quadros. Zero indica retorno nessa dimensão. Razões usam unidade de 0,05. Uma medida não finita não demonstra recuperação.

Para AUD-08, 15, 18, 19 e 21, declare na conclusão um mapa `cenas` por clipe. Uma lista vazia pede os eventos do grafo. Exemplo de simulação quando não há evento no arquivo do clipe:

```json
{"cenas": {"spell3_toidle": ["Zed_Skin13_E_cas@4:Buffbone_Glb_Ground_Loc"]}}
```

Queda, pouso e queixas de contraste ou legibilidade exigem a composição. Se o pedido não envolve efeito e a cena não se aplica, documente o motivo em `sem_cena`. A dispensa fica visível no portão. Um pedido de contraste sem queda usa `queda=False`, mede os picos e o último quadro e admite efeito em laço com aviso. Não estabelece quando o cliente o desliga.

A validação compara o conjunto de eventos original e atual por variante, tique, chave, osso, início, fim marcado, herança e multiplicidade. Evento original ausente ou alterado fica pendente. Disparo manual não repõe evento perdido. Para a queda, pelo menos um efeito sem laço deve estar aceso no contato estimado. Trata-se de condição mínima. Outro efeito coincidente pode mascarar a falta de sincronismo artístico. Examine cada intervalo e sua distância em ms ao toque. Sem fim mensurável ou sem recuperação no clipe, a queda continua inconclusiva.

O diagnóstico registra estimativa de contato da pele do pé, fundo da bacia e recuperação no mesmo relógio dos efeitos. A câmera é fixa e a tira tem passo unitário. O limite usual de 144 quadros é ampliado até o fim do clipe quando falta recuperação. O corpo fica parado depois do último quadro. O envelope usa 10% do pico e separa trechos apagados. Os limites de toque de 3% da altura, retorno superior a 1%, parada de 3%/s, ruído de 0,1% por passo e aviso de pausa menor que 200 ms são heurísticas. Veja a estabilidade local e a tendência média em separado.

A textura é lida sem luz. Materiais são inventariados, sem simulação. A composição compara contorno sem e com efeito e o efeito contra o que havia sob ele, em fundos de L* 16, 25 e 33. Contorno abaixo de 1 L* ou contraste não mensurável de um efeito aceso gera pendência. A queda do contorno através de 10 L* gera aviso. Um resultado `medido` indica que o diagnóstico fechou. A qualidade depende dos critérios e da inspeção. A validação assina as pranchas, inclusive páginas extras. O portão bloqueia imagem ausente ou alterada.

Para repetir o controle local sem construir, modificar ou aprovar uma skin, use o projeto existente com exportação disponível.

```sh
FORJA_SEM_REDE=1 .venv/bin/python - <<'PY'
from pathlib import Path
from forja.cena_validacao import analisar
from forja.investiga import ProjetoExportado
p = ProjetoExportado("zed_simbiose", leitura=True)
d = Path(".cache/referencias/revisao")
d.mkdir(parents=True, exist_ok=True)
for clipe in ("spell3_toidle", "spell3_torun", "spell3_torunfast"):
    for manual in (False, True):
        mais = ["Zed_Skin13_E_cas@4:Buffbone_Glb_Ground_Loc"] if manual else []
        nome = clipe + ("-manual" if manual else "")
        r = analisar(p, clipe, mais=mais, saida=d / (nome + ".png"))
        print(nome, r["corpo"], r["efeitos"], r["pendencias"], r["imagens"])
PY
```

Na exportação local de zed_simbiose, os três clipes a 30 fps têm contato q4 e fundo q6. Nenhum traz disparo de efeito mensurável no grafo. A inserção manual tem início q4, pico q7 e último quadro acima do limiar q20. As seis medições ficaram inconclusivas pela recuperação parcial até q35, q28 e q25, respectivamente. Em spell3_toidle o aro ainda é tênue em q21 na prancha, após o limiar numérico. No pico em Rift o contorno medido mudou de 12,6 para 33,6 L*. Conferimos visualmente as duas páginas dessa simulação. Os outros clipes têm medição local. Verificar no cliente o disparo efetivo, a transição seguinte, o terreno, o deslocamento, oclusão, iluminação, bloom, física e materiais.

## Provas reais parciais

Arquivos locais em `.cache/referencias/integral`, fora do versionamento. Mostram o que as ferramentas devolvem. Não são suíte, lote, teste no jogo nem aprovação.

**Queda (`spell3_toidle`, `zed/13`).** As três simulações saíram `inconclusivo`. O relógio é 30 fps por padrão, porque o grafo não diz. Contato no quadro 4 e compressão no 6 são estimados pela malha e pela bacia. No quadro 35, o último, a bacia ainda se move.

| Arquivo | Efeito | Leitura |
|---|---|---|
| `sem.json` | nenhum disparado | efeito e contraste do efeito não medidos |
| `q4.json` | `Zed_Skin13_E_cas` posto à mão no quadro 4 | aceso de 4 a 20, responde ao contato |
| `q16.json` | o mesmo, no quadro 16 | começa 400 ms depois do contato, sem impacto nele |

Não se observou gatilho para esse efeito no clipe. Os dois disparos foram postos à mão, no contato e 400 ms depois, e não dizem quem o solta no jogo nem quando. A coordenação inspecionou as seis páginas, `sem`, `q4`, `q16` e as `p2`. Viu um halo fraco no quadro 21 com o disparo no contato e no quadro 33 com o atrasado, depois dos fins medidos em 20 e 32, e a recuperação parcial no quadro 35. O fim é 10% do pico da própria leitura, e por isso um resíduo fraco pode ficar fora do número. Partículas sem bloom, luz do mapa nem terreno.

**Séries (`zed-original.json` e `zed-exportado.json`).** Seis clipes, com 1.353 séries e 57 lacunas no original e 1.986 séries e 45 lacunas no exportado. As lacunas incluem volume do tronco sem superfície fechada, arma sem contato suficiente para medir empunhadura, cadeias escondidas, rosto sem efeito e a emenda com `Spell2` sem arquivo extraído. Medir não é julgar.

**Consultas do acervo.**

- `braco3.json`, braço esquerdo mais longo na corrida. Só `Run_Base` foi medido, e `Run_Fast`, `Run_Haste` e `Run_Homeguard` ficaram de fora. A faixa do catálogo compara por tornozelo, sem sola. O fator de comprimento vem de um só corpo parecido, então é exemplo. Empunhadura, física e mistura do cliente não são observadas. Nenhum efeito preso à mão apareceu no trecho, o que não prova ausência no jogo.
- `impacto3.json`, o que depende do alvo. Sete slots compartilham malha e esqueleto e só são atingidos se o arquivo compartilhado mudar. O toque entre superfícies não é medido, 47 sistemas são chamados pelo código do jogo e há ossos de arma e ossos abaixo do cotovelo fora do recorte.
- `yi3.json` e `yasuo3.json`, `masteryi/116` e `yasuo/45`. O movimento está completo, a forma tem lacunas de material e, conforme o caso, de textura, visibilidade ou proporções, e o efeito responde `clipe_ausente` para `Spell1`. Sem relógio comum. Em `yasuo/45` falta um recurso citado e a base não amostra os eventos de efeito, o que não prova que não existam. As transições iguais às do grafo 0 não são distinguidas pela base.

**Defeitos plantados (`bloqueios-final.json`).** Nove casos sintéticos, de tronco, joelho, mão, efeito e rosto. Nenhum passou na entrega defeituosa, os nove foram apontados, sem falso bloqueio registrado, e as nove versões corrigidas passaram. Vêm dos testes de `testes/teste_integral.py`. Não são uma skin real nem o jogo.

**Portão num projeto Zed local (`pode-zed-final.log`).** `./f estado pode NOME` recusou. O pacote era anterior ao código, 14 pedidos tinham prova antiga e não tinham investigação, faltavam medidas e crítica. As séries finais do original e do exportado repetem as contagens acima.

**Suíte.** `./f testar` sobre `main` em `e5dde95` com as alterações locais, em 24/12/2026 das 17:11:09 às 17:12:41, terminou com 308 ok, 0 reprovados e 1 pulado (`vfx guia sem as páginas do guia`, por faltar `guia_vfx_p13_valor.png`). O relatório é `regressao-final.log`. Os 67 arquivos de `entrada2.sha256` conferiam com o disco depois dela. O resultado vale para esse conteúdo, não para mudanças posteriores, e não é prova no jogo.

**Suíte após o critério de promoção.** Em 24/12/2026, das 17:39:13 às 17:40:39, `./f testar` terminou com 309 ok, 1 pulado (o guia de VFX) e 0 falhas. Os 67 arquivos de `entrada3.sha256` ficaram estáveis durante a suíte. O relatório é `regressao-criterio.log`. A contagem de 308 acima é da rodada anterior.

**Geração do pacote.** Depois de uma regressão anterior, o revisor reproduziu dois bloqueios, e o selo passou a incluir a geração. Na validação independente, gerações misturadas e ordem inversa foram recusadas, uma diferença de 1 ns mudou os selos e dois pares completos passaram. O caso está em `teste_pacote_refeito_igual_exige_par_cego_e_informado_novo`. `bloqueios-geracao.json` repete os 9 casos sintéticos com o mesmo resultado, e `pode-zed-geracao.log` mostra o portão ainda recusando o projeto Zed local.

**Consulta com catálogo inconclusivo.** `./f decidir consultar` entrega só as medidas locais, sem diferenças nem leitura favorável ou contrária. O controle com catálogo válido mostra a diferença. O caso é `teste_catalogo_vem_antes_de_comparar_e_inconclusivo_nao_julga`, em `testes/teste_local.py`.

## Exclusividade de arquivos

Os manifestos `auditoria-arquivos-1.sha256` a `3` listam 56 arquivos cada e são idênticos. O quarto lista 59 e difere, e o código continuou mudando depois dele. Manifesto igual mostra conteúdo igual nos instantes lidos. Não prova quem escreveu nem que nada mudou e voltou entre eles.
