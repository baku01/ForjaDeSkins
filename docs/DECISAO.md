# Do pedido à cópia medida

Para perguntas por parte, ação e fase, comece pela [consulta de leitura](CONSULTA.md).

> os tentáculos parecem colados nas costas

## Demonstração reproduzível

Na raiz, com o ambiente preparado, use um nome novo. O comando cria uma arraia mecânica original em uma pasta isolada. A demonstração não precisa do cliente em execução. Usa o núcleo real para SKL, SKN, ANM e TEX. Com ffmpeg também gera vídeos.

```sh
FORJA_SEM_REDE=1 FORJA_SKINS="$PWD/.cache/auditoria" ./f decidir demonstrar arraia_nova --json
```

O resultado aponta para `trabalho/demonstracao.json`, os pares de prévias e a cópia combinada. O roteiro registra dois pedidos em `estado.json`, constrói a origem, chama a CLI em processos separados e verifica os hashes depois de reconstruir as duas etapas juntas. Ele simula uma escolha, verifica seu efeito e a invalida. A cópia combinada usa os vencedores técnicos antes da simulação. Nunca instala ou publica.

## Escolha da investigação

Para [pesquisa visual](REFERENCIAS.md), basta a referência. Para [movimento](FASE.md), compare com ou sem projeto. A escolha de consultar, medir, explorar em Python ou combinar hipóteses é do agente. As orientações de edição abaixo só se aplicam a alterações autorizadas no projeto.

## Consulta antes da edição

1. Leia `./f estado situacao NOME`. Registre a fala literal com `./f estado pedido NOME ID "fala"` se ainda não estiver registrada. Identifique o clipe, as regiões protegidas e o que depende de um clique futuro.
2. Para corrida use `./f decidir corrida NOME --clipe Run --json`. Para o diagnóstico geral use o relatório da base contra `riot:NOME`. Para paleta leia [COR](../base/COR.md), rode `./f cor NOME` e `./f estilo NOME --pose idle1:0` no projeto completo. Inspecione os renders antes de pintar.
3. Para ensaios automáticos use o mapeamento abaixo, em uma cópia confiável que já reproduz a versão de partida. As etapas são programas Python. O isolamento por cópia depende de elas respeitarem FORJA_PROJETO e os caminhos do projeto. Não execute etapas que gravem por caminho absoluto ou em serviços externos.
4. Para transições compare o par real, os apoios, os eventos e a duração do grafo. `./f decidir sequencias --json` é um teste controlado de quatro fases, três durações e quatro comandos de direção. A mistura é estimada. A latência do clique permanece indeterminada.

### Mapeamento de decisão

O exemplo gera este formato de `decisao.json` na raiz da skin. Substitua nomes, medidas e limites pelo que foi conferido no projeto. Os números desta demonstração são hipóteses de trabalho.

```json
{
  "altura": 1.1,
  "base": "Spine",
  "cadeia": ["Tentacle1","Tentacle2","Tentacle3","Tentacle4","Tentacle5","Tentacle6"],
  "corpo": {"quadril":"Root","peito":"Spine","cabeca":"Head"},
  "raio_m": 0.12, "limite_graus": 12, "ciclo": false, "eventos": [],
  "textura": "pele.tex", "mascara": "rosto.png", "limite_L": 0.65,
  "arquivos_protegidos": []
}
```

Use pelo menos quatro ossos em ordem e oito quadros. Altura e raio em metros. A máscara tem a resolução da textura, branco editável e preto protegido. O teto de luz limita o P95 de L em OKLab. Declare os quadros dos eventos protegidos e os caminhos internos dos arquivos intocáveis. A ferramenta recupera os IDs aprovados e a última aprovação. Uma frase antiga não determina sozinha um conjunto de pixels ou poses. Se não existir cópia aprovada, informe a lacuna.

### Operações do agente

```sh
./f decidir preferencias NOME --contexto run --usuario local --json
./f decidir diagnosticar NOME --acao run --clipe run --regiao tentaculos --pedido-id ID --json
./f decidir diagnosticar NOME --acao run --regiao rosto --pedido "Quero preto, vermelho e roxo. O rosto desaparece no fundo escuro." --json
./f decidir orientar NOME --diagnostico DIAG --orcamento 7 --json
./f decidir testar NOME --plano PLANO --json
./f decidir validar NOME --diagnostico DIAG --ensaio ENSAIO --json
./f decidir reverter NOME --ensaio ENSAIO --json
```

Cada ID vem do resultado anterior. Em Python use `from forja import decisao`, depois `d = decisao.diagnosticar(nome, pedido=fala, regiao="tentaculos")`, `l = decisao.orientar(nome, d["id"])`, `e = decisao.testar(nome, l["id"])` e `decisao.validar(nome, d["id"], e["id"])`. A API retorna os dados completos. A CLI resume e fornece o caminho em `detalhes`. Sem --json, imprime JSON indentado.

Consultas de corrida, sequências e preferências não alteram a skin. Diagnóstico e plano gravam registros privados de esquema 1 em `.decisoes`. A orientação faz quatro exportações temporárias. Testar cria uma cópia por alternativa e reconstrói da etapa afetada em diante. Reserve espaço para as cópias. Reverter recupera os bytes iniciais em arquivo separado e verifica a identidade. A origem continua intacta. Se mudar a entrada, as fontes, o histórico de estado ou o banco, refaça o diagnóstico. Sem SQLite a cor conserva agregados. Para a cadeia sem faixa suficiente, uma meta explícita em graus é necessária.

### Como interpretar o ensaio

- Movimento usa o referencial do portador. Um deslocamento da base acima de 1 mm sugere problema de fixação. A ponta abaixo de 1 cm/s enquanto o portador supera um quarto do pico por cerca de 80 ms sugere rigidez. Esses limiares são experimentais. A esfera do portador só faz triagem. Confira a malha, os pares de contato e as curvas. A terceira derivada em m/s³ difere da segunda diferença por quadro.
- A faixa de seis campeões admite amplitude zero. A fala, os trechos e a ancoragem justificaram testar arrasto. A meta foi o menor entre P75 e 80% do teto declarado. O plano registra diferenças centrais e a resposta positiva em dois passos. Uma amplitude sem sinal pode ter derivada central zero em repouso. Para arrasto usa-se o lado positivo. Respostas instáveis interrompem o plano.
- Cor usa ΔE00 entre paletas ponderadas e até uma skin por campeão. A máscara modifica L em OKLab. A meta padrão eleva a diferença de medianas rosto–corpo em até 0,08, limitada pela margem de luz. As referências contextualizam a paleta. A dose vem da margem e da resposta exportada. Verifique foco e contraste na câmera. A compressão pode alterar pixels vizinhos e causar rejeição.
- O orçamento limita a grade de alternativas, além das quatro sondas. A busca conclui a grade para comparar mecanismos e montar o par cego. Entre alternativas seguras vence a maior redução do erro absoluto. São rejeitados ganhos até 0,1° ou 0,002 de contraste. Sem ganho, mantenha a origem. Use --meta para especificar o alvo e --ignorar para deixar de usar a ordem sugerida pelo histórico.

### Avaliação e aprovação

Apresente somente `previas.cega` durante a escolha. A ordem alterna por contexto. Em `previas.comparacao`, A é a origem e B é a vencedora técnica. Só registre uma escolha humana depois de recebê-la.

```sh
./f decidir avaliar NOME --ensaio ENSAIO --escolha B --motivo "a segunda está melhor" --regressao "o tronco piorou" --json
./f decidir avaliar NOME --ensaio ENSAIO --escolha invalidar --json
./f decidir avaliar NOME --ensaio ENSAIO --escolha esquecer --json
```

A, B, empate e nenhuma são respostas válidas. Repetir o voto corrige a escolha. Invalidar exclui da recuperação e esquecer remove o voto local, preservando o ensaio técnico. O escopo inclui projeto, usuário, ação, região e arquivo. Uma regressão localizada impede reutilização automática. --simulado separa testes de avaliações humanas. O modelo pareado só é avaliado com pelo menos 30 escolhas humanas comparáveis, em reserva temporal de 20%, sem ativação automática. Sem resposta não há aprovação.

Faça revisão independente e rode `./f revisar NOME --fotos 12`, as provas, a crítica e `./f estado pode NOME` na versão final. Somente o dono dá o veredito. Uma comparação técnica de demonstração não satisfaz esse portão.

## Reprodução da auditoria

```sh
./f testar
.venv/bin/python -m testes.puros
cargo test --offline --manifest-path nucleo/Cargo.toml
./f decidir corrida annie --json
./f decidir sequencias --json
FORJA_SEM_REDE=1 .venv/bin/python -m testes.experimento_decisao
```

Consulte [Taskboard](../Taskboard.md), [relatório](audit_relatorio.md), [medidas](audit_medidas.md) e [estado](audit_estado.md). Não misture resumos legados de procedência desconhecida com evidência nova sem indicar a diferença.
