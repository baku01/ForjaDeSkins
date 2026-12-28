# Contato: qual ferramenta (`forja/contato.py`)

| Sintoma | Use |
|---|---|
| roça ou entra um pouco | `afastar`: gira as juntas pela normal do corpo |
| **atravessa** (mão no joelho oposto) | `desviar`, depois de `afastar`. As normais dos dois lados se anulam e `afastar` empaca; `desviar` testa 14 eixos em ângulos crescentes e fica com o menor que limpa |
| peça mole sem para onde girar | `encolher`: recolhe pela raiz |

- **Ordem:** o que muda tamanho (guardar lâmina, devolver a mão) vem ANTES do contato. Mão ainda encolhida não conta e o defeito passa.
- **Quem alisa vem antes; o acerto vem por último.** `fluir` e a média dos braços devolvem o membro para dentro do corpo. Repita `desviar` na pose final, só com os ossos em questão e `rampa` 9 a 10 (rampa curta vira tranco). Se o contato é da raiz encostada no ombro, girar só piora: aceite.
- **Como a medida funciona:** um ponto está dentro quando a pele da outra parte se fecha em volta dele, mesmo que ela seja uma malha aberta. O laudo dá os centímetros (média dos 2 pontos mais fundos) e quanto da pele do membro entrou: num corpo magro a mão inteira some no peito com só 7 cm. Braço contra tronco, cabeça, perna e o outro braço, e canela contra cabeça, tronco e a outra perna, saem da anatomia. `[colisao]` acrescenta os pares da skin.
- **Volumes que se sobrepõem** (pescoço dentro do crânio): passe uma lista de partes; `Corpo` mede cada um sozinho e vale o mais fundo.
- **Chapa sem volume** (olho, garganta, dente colado): ponha a faixa de UV em `[colisao] chapa_uv`. A normal dela inverte dentro e fora e cria contato que não existe.
- `desviar(..., melhora=.93)` aceita ganho pequeno: use nas últimas voltas, com ângulos menores. A medida do original fica em cache por clipe.
- **Estalo no quadro em que uma submesh aparece:** é o corpo de baixo no meio do gesto. Mude a hora (`grafo.adiar_mostra`), não a pose.
- **Corpo de baixo furando a casca fechada:** `revisar` não mede uma submesh contra a outra. Fotografe de perto os quadros em que a fenda fecha e esconda o corpo no quadro em que ela acaba de fechar.
- **Entre dois quadros:** o jogo interpola o local de cada osso. Peça que fica parada mas pende de um osso que gira muito está certa em todo quadro e voa no meio deles. Nem foto nem `revisar` mostram; `conferir` avisa ("sai N cm do caminho"). Cura: pai certo (`fm.reparentar`), não mais quadros.
- **Raiz de cadeia** (tentáculo, língua) que se solta do pai em quadro rápido aparece como "estalo": leve a cadeia inteira de volta à distância do bind.
