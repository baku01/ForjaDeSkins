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
