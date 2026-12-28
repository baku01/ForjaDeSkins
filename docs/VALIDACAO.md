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

### Assinaturas são da ferramenta

Ninguém calcula hash à mão. Não rode `shasum` nem repita conferência a cada consulta. O campo Hash recebe a assinatura que a consulta ou a ferramenta devolve. Fonte, procedência, versão e compatibilidade continuam obrigatórias, e o que mudou se revalida.

Passam por `forja/assinaturas.py` leituras de `estado`, `projeto`, `operacao`, `investiga`, `integral`, `integral_medidas`, `material_validacao`, `catalogo_comparacao`, `decisao/retomada` e `deformacoes/projeto`. Nelas a assinatura é reaproveitada enquanto os metadados do arquivo não mudam (dispositivo, inode, tamanho, mtime e ctime), também entre processos. Arquivo mudado é lido de novo sozinho, e no Windows todo arquivo é lido sempre.

A leitura completa é forçada na recuperação de operação interrompida, inclusive ao repetir um `registrar` que parou no meio, em `integral.conferir`, no fecho de `./f validar` e em `./f estado prova`, `pode` e `veredito`. Defeito de disco, relógio do sistema mexido e escrita por `mmap` ainda não descarregada só a leitura completa vê.

Há outros trechos, por exemplo no catálogo, no acervo, no estudo e na procedência da base, que calculam o hash lendo o arquivo ou têm verificação própria. Ela também não pede passo manual, mas o critério pode ser diferente deste.

A regra não exige indexação completa. Um recorte local com os itens comparados basta, com a cobertura declarada. Não rode lotes durante uma sessão de jogo.

### O que a CLI consulta e recusa

Em projeto, a consulta usa o banco local `base/dados/lol.sqlite`, só para leitura. Ela prova o campeão e slot pelos caminhos de malha e esqueleto do `skin.toml` e pelo conteúdo dos ANM originais no patch do banco, e resolve as referências externas por `personagem/slot`. A resposta traz `estado` (`ok` ou `inconclusivo`), `motivo`, `versao`, `patch`, `banco`, `assinatura` e `registros`.

- `investigar`, `--conclui`, `--exagero` e `validar` param com `COMPARAÇÃO RECUSADA`. O portão refaz a consulta e exige a mesma assinatura.
- Os comandos que põem a skin contra a Riot também recusam, como `revisar`, `ritmo`, `vfx`, `video`, `estrutura`, `conferir`, `empacotar` e `estudo comparar` ou `fora`.
- `construir` termina mesmo sem registro. A [varredura](#varredura) do fim sai como `inconclusiva`, com o motivo.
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
| Construir | `./f construir NOME --desde ETAPA` | carimbo de cada etapa inteira. No fim, roda a [varredura](#varredura) | cópia e reversão. Corrigir o `DEFEITO` antes de seguir |
| Inspecionar | `./f revisar NOME --fotos 12` | a mesma varredura, com a lista inteira e fotos. O portão cobra o resultado dela em `validar`, não este passo | abrir as imagens e comparar |
| Empacotar e validar | `./f empacotar NOME`, `./f validar NOME` | pedido, qualidade e regressão da ação inteira, varredura, estrutura, integridade e pacote | julgar o que não tem número |
| Provar | `./f estado prova NOME ID IMAGEM --vi "..."` | imagem atual e o que se viu | escolher mídias que mostrem tudo |
| Passagem cega | `./f estado cega NOME`, depois `cega NOME CEGA.json` | autoria, independência, rodada e formato | não mostrar a queixa |
| Passagem informada | `./f estado rodada NOME`, depois `critica NOME CRITICA.json` | mesmo revisor, imagem citada, leituras pedidas | importar a resposta sem editar |
| Liberar | `./f estado pode NOME` | refaz o registro pelo disco e cobra as duas passagens | dizer o que falta. Quem aprova é o dono |

Liberar significa que pode mostrar. Não é aprovação artística.

### Varredura

`construir`, `revisar` e `validar` medem todo quadro de todo clipe que o jogo toca, inclusive os arquivos da skin base que o grafo usa. Cada achado sai com o número do original no mesmo clipe e o valor até onde vão 95% dos clipes da Riot. Os centímetros são os de um corpo de 1,9 m. Clipe que não mudou não é medido de novo.

| A linha diz | O que é | Trava a entrega |
|---|---|---|
| `DEFEITO` | sempre além do original no mesmo clipe. **Sem conversão:** animação ainda nas trilhas do esqueleto original, com mais de 3 cm de desvio. **Malha rasgada à vista:** mais de 100 cm², com aresta acima de 15 vezes o repouso. **Corpo inteiro escondido** por mais tempo que no original. **Peça que pisca:** aparece ou some por até 2 quadros. **Corpo que se parte no meio:** emenda aberta mais de 2 cm, puxada pelo lado esquerdo e pelo direito do mesmo osso do corpo. **Membro, ou peça de `[colisao]`, dentro de outra parte** em 5% do clipe ou mais: 8 cm mais fundo que o original, ou com 10 pontos a mais da pele enfiada, e mais do que em 99% dos clipes da Riot. **Junta que sai do caminho num quadro só e volta:** 15 cm além do original e mais do que em 95% dos clipes da Riot. **Língua, cauda, mecha ou pano que entra e sai da peça de onde nasce:** em mais 20% do clipe do que no original e do que em 95% dos clipes da Riot | sim |
| `NÃO VISTO` | clipe, malha ou animação que falta no projeto ou não deu para medir | sim |
| `conferir` | o que fica abaixo desses cortes, e ainda: **golpe menor**, que nos quadros em que o original mais enche a tela enche menos de 65% dele (entre os golpes da Riot, 2 em 100), **peça nova dentro da cabeça**, sem precisar declarar o par, língua, cauda, mecha ou pano que fura a peça de onde nasce, emenda que abre, peça que se afasta, que some ou que aparece, giro, virada de joelho ou cotovelo, salto, chão, troca de clipe que não encosta e ciclo que não fecha | não. Decide quem edita, com o número ao lado |
| `de propósito` | defeito declarado em `[varredura.intencional]` do `skin.toml`, com `ate`, `clipes` e `motivo`. `revisar` escreve a linha pronta e só falta o motivo. Em outro clipe, ou acima do valor escrito, continua defeito | não. O dono ouve a ressalva |
| `nota` | o que não se compara: camada aditiva, clipe sem original, corpo sem braço, perna, cabeça ou tronco reconhecidos | não. Vira ressalva em `validar` |

Antes da varredura, `construir` diz o que a edição mudou: peças da malha, ossos que ganharam peso, clipes e centímetros, a parte do corpo que cada textura repintou, e os furos e as faces do avesso que apareceram. Se a pele mudou, diz também a parte do corpo quase sem pintura, contra as skins da Riot. Nada disso trava a entrega: serve para achar o efeito colateral e a edição que não entrou.

Estar dentro da faixa não aprova. A regra também erra: a animação da skin base em outra malha da própria Riot sai como `DEFEITO` em cerca de 1 de cada 15 clipes, quase sempre saia larga, chapéu ou arma que estica. Abra a imagem antes de corrigir ou de declarar.

Ela não vê o que acontece entre dois quadros, a virada, a mistura do cliente, a textura nem os efeitos. Também não acusa pele por fora da roupa, buraco e peça sem pintura: as skins da própria Riot cruzam camadas do mesmo jeito, e nenhum corte separou os dois casos. Isso só se acha olhando `trabalho/aparencias.png`, que `./f revisar NOME --fotos 12` desenha com cada estado das peças pelos quatro lados do tronco.

## Três provas independentes

Cada entrega responde às três, com evidência própria. Passar em uma não dispensa as outras.

1. **Pedido e rejeições.** Cada fala literal e cada rejeição anterior tem uma resposta visível, com imagem, intervalo e o critério ligado a ela.
2. **Qualidade do todo, antes e depois.** A ação completa é comparada entre original, partida e nova. Entram os defeitos que já existiam, mesmo sem relação com o pedido. Cada um é corrigido ou declarado.
3. **Regressões e regiões protegidas.** O que estava melhor na partida continua assim e o que o dono aprovou não mudou.

`./f validar` grava `trabalho/integral.json` e conta as três provas em separado, com aprovadas, reprovadas, inconclusivas, não executadas e não aplicáveis. Uma não compensa a outra, e prova sem nenhuma verificação aprovada não passa.

**Diferente do original não é defeito.** Numa skin de corpo e golpes novos tudo é diferente. O que trava é o que é ruim em si e o que mudou sem ninguém pedir.

| Quem olha | O quê | O que trava |
|---|---|---|
| [Varredura](#varredura) | todo quadro de todo clipe, mudado ou não | `DEFEITO` e `NÃO VISTO`. O que ela manda conferir vai para o revisor, até ser corrigido ou declarado em `[varredura.intencional]` |
| Medidas da ação | só os clipes dos pedidos: giro de osso solto, tronco esticado, tronco que não volta no fim, mão que solta a arma e efeito que cobre o rosto | passar do limite, piorar contra a partida ou perder o número |
| `regressoes` | o que é ruim em si e cresceu além da partida e do original: torção, bamboleio da junta, pé e joelho virados, osso esticado, salto na troca de clipe, efeito que apagou ou mudou de hora | cada uma, até corrigir ou explicar com `--aceita` |
| `alcance` | arquivo que mudou e nenhum pedido pede, como o ataque que ficou diferente num conserto do E | desfazer, `--aceita "mudou:attack2"`, ou `muda` na conclusão. Skin inteira nova: `mudou:tudo` |
| Revisor | movimento, superfície, pesos e efeitos, com o que mais mudou em cada clipe escrito ao lado | sem a resposta dele, nada passa |

- Tudo o que não é `aprovado` ou `nao_aplicavel` bloqueia, inclusive `inconclusivo` e `nao_executado`.
- O defeito que já vinha da partida bloqueia. Quando o original também passa do limite, a verificação fica inconclusiva e vai para o revisor.
- Itens sem medidor ou sem norma só fecham na passagem informada, em `leituras`.
- A última versão que o dono aprovou é comparada de novo. Sem medida guardada, só uma região em `protege` demonstra que continua valendo.
- Três versões seguidas sem melhorar, com a mesma causa, bloqueiam. Pare e entregue o diagnóstico, ou investigue outra causa com `--refaz`.
- A lista de verificações está na versão 4 (`REGISTRO` em `forja/integral.py`). Plano gravado por outra versão é recusado. Repita a investigação e a validação.

## Proporções por parte

Vale para toda edição que mude comprimento, volume ou posição de uma parte do corpo, pela malha ou pelo esqueleto. Meça **antes e depois**, parte a parte e lado a lado: tronco, pescoço, cabeça, largura de ombros e de quadril, braço, antebraço, **mão**, coxa, canela, **pé** e **envergadura**. Parte que você não mexeu também se mede, porque é ela que mostra a proporção que se perdeu.

**Três lados em cada linha:** a partida, a versão nova e o original, mais a referência do banco de skins quando houver corpo comparável. Anote a fonte de cada número, como manda o [catálogo](#catálogo-em-toda-comparação).

| Fonte do número | O que ela enxerga | O que ela não enxerga |
|---|---|---|
| Esqueleto (SKL, no repouso) | distância entre juntas | volume, garra, lâmina, sola, peça que passa do último osso |
| Malha (SKN, submalhas visíveis) | o que aparece: extensão, largura, volume | onde a junta dobra. Depende da pose, da visibilidade e dos pesos |

Mexer só na malha deixa as medidas do esqueleto **iguais**. Isso não prova que a proporção se manteve. Mão, pé e envergadura precisam da malha. O `skinScale` é registrado à parte, e as comparações dizem se o incluem.

**Cuidado com `ombros`.** O nome tem dois significados no que já existe. Em `proporcoes.ombros` do acervo de forma é a distância entre os **ombros**. Em `corpos.ombros` da base, e em `numeros.ombros` do acervo, é a distância entre os **cotovelos** (`forja/decisao/sinais.py`, legado). Nunca compare um com o outro, nem chame o segundo de largura de ombros.

**Inconclusivo**, e não aprovado, quando falta o osso de referência ou a malha da parte, quando os lados usam fontes, poses, escalas ou visibilidades diferentes, ou quando a referência do banco não tem a mesma estrutura de corpo. Lacuna não vira zero.

**Alerta não é veredito.** Sair da faixa do banco pede imagem na câmera do jogo e uma explicação (exagero pedido, anatomia do tema ou erro). Ficar dentro da faixa também não aprova: o banco mistura anatomias, e quem julga é o dono.

```sh
./f acervo proporcoes avaliar NOME                    # o projeto contra o banco de skins
./f acervo proporcoes avaliar NOME --versao partida   # nova, partida, original ou previa
./f acervo proporcoes avaliar zed/13 --detalhe        # uma skin do jogo; --json para ler por programa
```

Para o antes e depois, rode `partida` e `nova` e compare as duas com o `original`. Cada medida sai `dentro`, `alerta` ou `inconclusivo`, com a faixa (P5, P50, P95), o percentil e os vizinhos usados. O percentil sozinho não é falha, e `ja_na_origem` diz que o desvio já existia, o que não o torna aceito. A comparação se apoia nas outras partes do corpo, então não há uma lista de confirmações a preencher à mão. Para exigir uma medida num plano, use o critério `proporcao:ID` ou `proporcao:MODELO:ID`.

O banco se completa sozinho: na primeira vez, `./f validar` mede todas as skins do jogo, em um minuto e meio, e não repete enquanto o patch e o medidor forem os mesmos. Com partida em curso ou jogo de outro patch ele não mede, diz o motivo, e o resultado fica inconclusivo. Antes de validar, `./f acervo proporcoes indexar [IDs]` faz o mesmo, e `cobertura` diz o que há.

## Limites das séries

Cada medida é comparada série a série (propriedade, região, lado e variante), sem agregar antes.

| Situação | Resultado |
|---|---|
| passa do limite com norma, e o original não passa | reprovado |
| sem norma, afasta-se do original mais de 1,5 folga | inconclusivo até corrigir ou registrar o exagero pedido |
| até 1,5 folga sem norma, ou o original também passa | inconclusivo, vai para o revisor |
| quadro sem número que nada explica, ou número que outra versão tinha e sumiu | inconclusivo. Leitura visual não supre |
| nenhuma versão com número, e uma lacuna que explica | `nao_aplicavel` |
| sem série e sem lacuna, ou clipe não medido | `nao_executado` |

`nao_aplicavel` não bloqueia e também não aprova nada. Arma que saiu de cena não conta como mão solta: quem cobra a peça que some é a varredura.

## Cache de medidas

As medidas são guardadas por clipe em `.cache/validacao`, com chave que inclui a ferramenta, o projeto e os bytes da versão. Arquivo mudado é medido de novo sozinho. Apagar a pasta só custa o tempo de medir outra vez.

## Deformação da pele

`./f acervo deformacao` aponta quadro, face e região em que a pele estica, comprime ou torce, num slot ou na ação de um projeto. Ajuda as três provas a escolher onde olhar e não fecha nenhuma. Os cortes separam sinal de ruído e não são norma,. Campos, unidades e limites em [Deformação da pele](DEFORMACOES.md).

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
./f investigar NOME ID --exagero giro:run --ate 110 --referencia zed/13 --fala "trecho literal do dono"
```

Isso cria nova versão do plano e exige `./f validar` outra vez. Só aquela verificação naquele clipe, até o teto, deixa de reprovar, e aparece como ressalva. Não dispensa o revisor. As verificações são as chaves de `SERIES` em `forja/integral.py`.

**Defesa** é diagnóstico. `./f estado contesta NOME ID PERGUNTA --vi "quadro 6: ..."` exige 60 caracteres ou mais citando quadro. Ela transforma a reprovação daquela pergunta em ressalva. Não vale para `defeito_do_pedido` nem `pior_que_antes`, e não altera as verificações integrais nem os achados bloqueantes.

## Limites da ferramenta

- `igual_ao_original` só prova uma intenção quando a fala pede para manter ou voltar ao original. Fala que também pede mudança não conta. Esse reconhecimento é feito por padrões de texto e pode errar, então confira a fala.
- Depois de três voltas, uma reprovação de pergunta fora de `defeito_do_pedido` e `pior_que_antes` pode virar ressalva.
- Sem pedido aberto, o portão não cobra as passagens.
- A ferramenta não prova que o revisor abriu a imagem, que ficou bonito nem que o jogo mostra igual.

## Corrigir na mesma rodada

Corrija na mesma rodada os defeitos relacionados que o pedido autoriza. Os demais são declarados ao dono. Toda correção invalida construção, validação, provas e crítica: repita da etapa alterada em diante, incluindo as duas passagens. Preserve as versões aprovadas e experimente alternativas em cópia.

Se uma nova tentativa não fecha nenhum achado, ou apenas troca um por outro, e não resta hipótese distinta a testar, pare. Entregue um diagnóstico com o que foi tentado, a evidência, o que segue aberto e o que falta para decidir. **O diagnóstico não libera a versão.**

## Antes da edição

1. Execute `./f investigar NOME ID`. Pode ser pesado. A primeira execução mede a versão atual e o original. A fotografia numérica e as imagens que a conclusão cita ficam em `.investigacao/`: limpar `trabalho/` não apaga a prova. Se a edição já ocorreu, use `--antes OUTRO_PROJETO` com o mesmo campeão e slot e declare a análise retrospectiva. `--refaz` abre nova investigação após rejeição. Atualizou a ferramenta no meio do caminho? `./f investigar NOME --renova` refaz as contas de todos os pedidos abertos, da mesma partida e com a conclusão que já estava escrita.
2. Leia as diferenças de `./f estrutura NOME` e examine o ciclo com `./f funcional NOME run --regiao pernas --tudo`. Os eixos usados são estimativas de rotação nos clipes amostrados, com limiar de 3°. A topologia solda posições coincidentes. Consulte também o modelo secundário com `--modelo`. A versão recebida aparece quando existe em `trabalho/base`.
3. Abra referências na câmera do jogo e compare a mesma fase, variante, escala e relógio. Identifique campeão/slot, quadro, procedência e limite da estimativa. Consulte [a pesquisa](pesquisa/FORJA_ANIMACAO_E_VFX.pdf) e a base contextual. Uma estatística descreve uma amostra. Fundamente a direção artística no efeito visível.
4. Use o modelo JSON impresso pelo comando. Os [campos opcionais](#campos-opcionais-da-conclusão) alimentam o plano. Salve fora das fontes da skin e execute `./f investigar NOME ID --conclui F.json` antes de alterar o código. O comando registra a causa proposta, as hipóteses confrontadas com imagem ou medida, as dependências e os alvos. Corrija o tipo sugerido com `--tipo` ao iniciar a investigação se a frase for ambígua.

| Queixa | O que confrontar na sequência |
|---|---|
| Joelho ou passada | Flexão, eixo, torção, direção do pé, apoios, largura, bacia e passagem para a próxima ação. Examine também o lado oposto. |
| Dorso ou queda | Contra-rotação, compressão, extensão, atraso do peito e das pontas, contato, freada, rebote e recuperação. Compare o efeito no chão ao longo das saídas do golpe. |
| Efeito de habilidade | Consulte o grafo e a âncora. Veja conjuração, marca, cortes e impacto no mesmo relógio, com corpo e fundo. Diferencie evento real de efeito inserido manualmente. |
| Forma, cor ou identidade | Compare silhueta, material, leitura da região focal, pesos e oclusões sob a mesma luz, em fundos e poses pertinentes. |

Para movimento e efeitos, confronte duas hipóteses distintas. Para movimento, use propriedades diferentes, por exemplo `run:pernas.pe_aponta_l` e `run:pernas.joelho_eixo_l`. Registre o que muda nas regiões ligadas e na troca de clipe. Os alvos aceitam um intervalo fechado ou uma tolerância como `riot±8`. Pelo menos um deve detectar o problema inicial. O que a [varredura](#varredura) acusa também serve: `varredura:idle1.apêndice atravessa`, com o nome que ela escreve entre colchetes, sem os ossos. Vale 0 quando ela não diz nada, então o alvo é `[0, 0]`. Medida de corpo usa `proporcao:largura_pe_l`. Use `sem_medida` com a limitação concreta quando o critério for exclusivamente visual. Ele aparece como ressalva. Referências visuais usam `imagem` relativa ao projeto ou absoluta e `ensina`. Fontes numéricas usam `fonte` como `docs/pesquisa p.31` ou `base/VFX.md` e `ensina`.

### Campos opcionais da conclusão

Fragmento a somar ao modelo do comando. `fala` é trecho literal do pedido em `intencoes`. `rejeicoes` tem uma entrada por rejeição do dono, na ordem e com a fala literal. `verifica` aceita `visual`, `criterio:MEDIDA` ou `cena:NOME` que existam na conclusão.

```json
{"direcao": "corrida pesada, com o peito chegando depois do quadril",
 "intencoes": [{"fala": "a corrida está dura", "verifica": ["criterio:run:pernas.pe_aponta_l", "visual"]}],
 "rejeicoes": [{"fala": "continua dura", "verifica": ["visual"]}],
 "muda": ["*.tex"],
 "referencias": [{"id": "zed/13", "ensina": "o peito chega dois quadros depois do quadril"}]}
```

**Skin nova ou peça nova** não tem causa a explicar. Com `"tipo": "criacao"` no topo, a conclusão pede só a direção, os arquivos em `muda`, as referências, a proteção e como se julga. O comando imprime esse modelo ao lado do de conserto. Pedido que o dono já rejeitou não pode ser criação: há um defeito, e ele tem causa.

`direcao` não pode conter a fala do dono, ou fica fora da passagem cega. `muda` lista arquivos além dos do pedido. Cada `id` de referência é resolvido pelo catálogo. A conclusão imprime o plano, os clipes da ação e o que já vinha da partida.

## Depois de editar em cópia

- Reconstrua da etapa alterada em diante. Reabra os arquivos exportados, compare lado a lado e rode `./f revisar NOME --fotos 12`. Abra as imagens. Cubra a [ação completa](#ação-completa-e-critérios-prévios), com emendas, viradas e variantes. Compare regiões protegidas e mantenha os casos locais mais graves visíveis.
- Rode `./f empacotar NOME` e depois `./f validar NOME`. Execute um comando pesado por vez. O relatório em `trabalho/validacao.json` guarda cobertura, critérios, regressões e vínculo com a entrega. O inventário de clipes é o que o grafo toca, inclusive na pasta da skin base, mais os ANM adicionais nas pastas de animação declaradas. Uma variante exclusiva pode ser medida sem par original. As prévias de efeitos usam largura fixa de 650 unidades, até 24 amostras nos primeiros dois segundos. Confira visualmente efeitos longos e recortes. Uma emenda na melhor fase é uma estimativa.
- Se uma regressão for intencional, explique o ganho e a perda com `./f investigar NOME --aceita "run:bracos.cotovelo_eixo_l" --porque "…"` e repita a validação. As que têm o mesmo motivo vão no mesmo comando, uma depois da outra. Só valem as medidas exatas daquela construção. A exceção não aprova critério reprovado.
- Abra as comparações finais antes de registrar `./f estado prova NOME ID IMAGEM --vi "quadro 6 …"`. Conduza a [revisão em duas passagens](#revisão-cega-em-duas-passagens). A assinatura vincula perguntas, falas, rejeições, versão e imagens. Ela não autentica a pessoa nem demonstra que abriu a imagem.
- Execute `./f estado pode NOME`. Se faltar evidência, declare a pendência. Uma contestação do autor ou três rodadas não resolvem uma reprovação central. Entregue as comparações, ressalvas e o que falta testar no cliente. O dono decide.

## Limites operacionais

Se o dono estiver jogando e pedir trabalho leve, adie medições de projeto, construção, render, suíte completa e empacotamento. Não agende execução automática. Restrinja leituras ao escopo autorizado. O lembrete de `estado situacao` e o gancho opcional de parada ajudam na retomada. O portão explícito é a verificação de entrega.

## O que deve permanecer igual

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
- Peso acumulado de seleção ≥ 0,5. Tolerâncias locais de 0,5 mm na forma, 0,002 em UV, 0,02 em pesos e 2 mm no movimento. A cor tolera até 0,5% dos texels com diferença superior a 16/255, ignora a borda de quatro pixels quando há interior e considera a repetição de UV. Marcas pequenas, triângulos de fronteira, submalhas novas que ocluam a região e materiais precisam de inspeção. Textura de outro tamanho é comparada na medida da menor: a nova que encolheu passa se a cor média bate, e a nitidez perdida só se vê olhando.
- Cada variante que toca o ANM usa o tique do grafo ou 30 fps se o campo falta. Inclusão, perda ou troca de ritmo é alteração. Sem grafo declarado vale a taxa do ANM. Com grafo sem variante para o arquivo, só as poses são comparáveis. O controle não simula a seleção de clipes pelo jogo.

## Movimento, queda e leitura com efeito

No clipe e na região do pedido basta uma piora que se nota, e medida que some conta: perna reta não tem eixo, e a queixa sai do número sem sair do corpo. No resto, a piora precisa passar de uma vez e meia o que se nota. Ao mudar `tronco_encolhe`, inclua `CLIPE:tronco.encolhe_que_fica`, o encurtamento que sobra na mediana do último oitavo do clipe. Zero indica que o tronco voltou.

Declare na conclusão um mapa `cenas` por clipe. Uma lista vazia pede os eventos do grafo. Exemplo de simulação quando não há evento no arquivo do clipe:

```json
{"cenas": {"spell3_toidle": ["Zed_Skin13_E_cas@4:Buffbone_Glb_Ground_Loc"]}}
```

Queda, pouso e queixas de contraste ou legibilidade exigem a composição. Se o pedido não envolve efeito e a cena não se aplica, documente o motivo em `sem_cena`. A dispensa fica visível no portão. Um pedido de contraste sem queda usa `queda=False`, mede os picos e o último quadro e admite efeito em laço com aviso. Não estabelece quando o cliente o desliga.

A validação compara o conjunto de eventos original e atual por variante, tique, chave, osso, início, fim marcado, herança e multiplicidade. Evento original ausente ou alterado fica pendente. Disparo manual não repõe evento perdido. Para a queda, pelo menos um efeito sem laço deve estar aceso no contato estimado. Trata-se de condição mínima. Outro efeito coincidente pode mascarar a falta de sincronismo artístico. Examine cada intervalo e sua distância em ms ao toque. Sem fim mensurável ou sem recuperação no clipe, a queda continua inconclusiva.

O diagnóstico registra estimativa de contato da pele do pé, fundo da bacia e recuperação no mesmo relógio dos efeitos. A câmera é fixa e a tira tem passo unitário. O limite usual de 144 quadros é ampliado até o fim do clipe quando falta recuperação. O corpo fica parado depois do último quadro. O envelope usa 10% do pico e separa trechos apagados. Os limites de toque de 3% da altura, retorno superior a 1%, parada de 3%/s, ruído de 0,1% por passo e aviso de pausa menor que 200 ms são heurísticas. Veja a estabilidade local e a tendência média em separado.

A textura é lida sem luz. Materiais são inventariados, sem simulação. A composição compara contorno sem e com efeito e o efeito contra o que havia sob ele, em fundos de L* 16, 25 e 33. Contorno abaixo de 1 L* ou contraste não mensurável de um efeito aceso gera pendência. A queda do contorno através de 10 L* gera aviso. Um resultado `medido` indica que o diagnóstico fechou. A qualidade depende dos critérios e da inspeção. A validação assina as pranchas, inclusive páginas extras. O portão bloqueia imagem ausente ou alterada.
