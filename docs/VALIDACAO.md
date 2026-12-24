# Investigação e validação de uma edição

Pesquisa isolada de referências continua sem estado. Para editar, leia `./f estado situacao NOME` e registre a fala literal com `./f estado pedido NOME ID "fala" --clipes run`. Retome a mesma queixa com `veredito` e preserve as rejeições. Registre intenções independentes em itens verificáveis. Nunca invente aprovação.

## Antes da edição

1. Execute `./f investigar NOME ID`. Pode ser pesado. A primeira execução mede a versão atual e o original. Guarde as imagens iniciais fora das pastas que serão reconstruídas. A fotografia numérica fica em `.investigacao/`. Se a edição já ocorreu, use `--antes OUTRO_PROJETO` com o mesmo campeão e slot e declare a análise retrospectiva. `--refaz` abre nova investigação após rejeição.
2. Leia as diferenças de `./f estrutura NOME` e examine o ciclo com `./f funcional NOME run --regiao pernas --tudo`. Os eixos usados são estimativas de rotação nos clipes amostrados, com limiar de 3°. A topologia solda posições coincidentes. Consulte também o modelo secundário com `--modelo`. A versão recebida aparece quando existe em `trabalho/base`.
3. Abra referências na câmera do jogo e compare a mesma fase, variante, escala e relógio. Identifique campeão/slot, quadro, procedência e limite da estimativa. Consulte [a pesquisa](pesquisa/FORJA_ANIMACAO_E_VFX.pdf) e a base contextual. Uma estatística descreve uma amostra. Fundamente a direção artística no efeito visível.
4. Use o modelo JSON impresso pelo comando. Salve fora das fontes da skin e execute `./f investigar NOME ID --conclui F.json` antes de alterar o código. O comando registra a causa proposta, as hipóteses confrontadas com imagem ou medida, as dependências e os alvos. Corrija o tipo sugerido com `--tipo` ao iniciar a investigação se a frase for ambígua.

| Queixa | O que confrontar na sequência |
|---|---|
| Joelho ou passada | Flexão, eixo, torção, direção do pé, apoios, largura, bacia e passagem para a próxima ação. Examine também o lado oposto. |
| Dorso ou queda | Contra-rotação, compressão, extensão, atraso do peito e das pontas, contato, freada, rebote e recuperação. Compare o efeito no chão ao longo das saídas do golpe. |
| Efeito de habilidade | Consulte o grafo e a âncora. Veja conjuração, marca, cortes e impacto no mesmo relógio, com corpo e fundo. Diferencie evento real de efeito inserido manualmente. |
| Forma, cor ou identidade | Compare silhueta, material, leitura da região focal, pesos e oclusões sob a mesma luz, em fundos e poses pertinentes. |

Para movimento e efeitos, confronte duas hipóteses distintas. Para movimento, use propriedades diferentes, por exemplo `run:pernas.pe_aponta_l` e `run:pernas.joelho_eixo_l`. Registre o que muda nas regiões ligadas e na troca de clipe. Os alvos aceitam um intervalo fechado ou uma tolerância como `riot±8`. Pelo menos um deve detectar o problema inicial. Use `sem_medida` com a limitação concreta quando o critério for exclusivamente visual. Ele aparece como ressalva. Referências visuais usam `imagem` relativa ao projeto ou absoluta e `ensina`. Fontes numéricas usam `fonte` como `docs/pesquisa p.31` ou `base/VFX.md` e `ensina`.

## Depois de editar em cópia

- Reconstrua da etapa alterada em diante. Reabra os arquivos exportados, compare lado a lado e rode `./f revisar NOME --fotos 12`. Abra as imagens. Teste emendas, viradas e variantes pertinentes. Compare regiões protegidas e mantenha os casos locais mais graves visíveis.
- Rode `./f empacotar NOME` e depois `./f validar NOME`. Execute um comando pesado por vez. O relatório em `trabalho/validacao.json` guarda cobertura, critérios, regressões e vínculo com a entrega. Os contatos usam os pares configurados. O inventário de clipes inclui ANM adicionais nas pastas de animação declaradas. Uma variante exclusiva pode ser medida sem par original. As prévias de efeitos usam largura fixa de 650 unidades, até 24 amostras nos primeiros dois segundos. Confira visualmente efeitos longos e recortes. Uma emenda na melhor fase é uma estimativa.
- Se uma regressão for intencional, explique o ganho e a perda com `./f investigar NOME --aceita "run:tronco.torcao" --porque "…"` e repita a validação. Só vale a medida exata daquela construção. A exceção não aprova critério reprovado.
- Abra as comparações finais antes de registrar `./f estado prova NOME ID IMAGEM --vi "quadro 6 …"`. Envie ao crítico independente apenas `./f estado rodada NOME` e as mídias. Importe a resposta original com `./f estado critica NOME RESPOSTA.json`. A assinatura vincula perguntas, falas, rejeições, versão e imagens. Ela não autentica a pessoa nem demonstra que abriu a imagem.
- Execute `./f estado pode NOME`. Se faltar evidência, declare a pendência. Uma contestação do autor ou três rodadas não resolvem uma reprovação central. Entregue as comparações, ressalvas e o que falta testar no cliente. O dono decide.

## Limites operacionais

Se o dono estiver jogando e pedir trabalho leve, adie medições de projeto, construção, render, suíte completa e empacotamento. Não agende execução automática. Restrinja leituras ao escopo autorizado. O lembrete de `estado situacao` e o gancho opcional de parada ajudam na retomada. O portão explícito é a verificação de entrega.
