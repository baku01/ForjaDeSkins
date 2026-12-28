# Tentáculos, cauda e língua

**Vida própria é curvatura, não deslocamento.** Somar um seno à posição parece bandeira. `tecido.viver` dobra cada vértebra um pouco, a dobra
caminha até a ponta, a ponta enrola e reabre, e o comprimento se conserva. Cada peça com fase e sentido próprios.

**Qual ferramenta.** Tentáculo grande: `tecido.serpentear`. Fio, língua e peça fina: pose → `viver` → `simular` (inércia e colisão) → gravar.

Mola em volta de um arco fixo lê como madeira, mesmo com as medidas verdes. `serpentear` muda a forma: onda que caminha, arco que abre e fecha, ponta
que enrola, giro do corpo que chega atrasado, alvo sem esticar. `dobra_max` e `passo_max` impedem a junta de dar a volta por 180° ENTRE dois quadros (`conferir`: "sai N cm do caminho"). Meça com `tecido.medir_forma`.

**Curva repartida é arco; toda num osso só é quina.** Peça grossa (a língua do simbionte tem 3 cm de raio) fecha a pele sobre si mesma quando uma junta passa de uns 60 graus. Limite cada junta e passe o que sobra
às vizinhas. Nenhuma medida acusa, porque a Riot dobra corda e fio assim em 1 clipe de cada 10. Olhe de perto, `--foco` na ponta.

**A peça sai pelo vão, não pela pele.** Língua, cauda e mecha nascem dentro de outra peça, e o clipe as gira contra ela. Trabalhe no repouso do osso de onde ela nasce, onde dentes e gola não se mexem: a base passa pelo vão
quase parada, e só da saída em diante vale o movimento do clipe. Para recolher, encurte pelo mesmo caminho: dobrada, a ponta fura o lábio ao entrar e ao sair. A varredura diz `apêndice atravessa` e em que % do clipe.

**Presos ao corpo no TEMPO, não a pontos do mundo.** É a queixa "alheios ao corpo". Nas caudas, asas e tentáculos da Riot a raiz acompanha o peito quase na hora, a ponta gira mais e chega depois,
e a dobra desce gomo a gomo: depressa no golpe, devagar no parado (números: `base/SECUNDARIOS.md` e `./f estudo`). `corpo = tecido.mando_do_corpo(R_do_peito, posição, lados, ...)` e `serpentear(..., corpo=corpo)`: a história recente do corpo
fica escrita ao longo da cadeia, no lugar do seno. `vontade` é a parte própria (.4; na corrida .22, senão um puxa para cada lado). Contato (alvo em osso ou chão) continua cravado; alvo no AR é levado pelo peito.
Mola ou Verlet não vai no gesto principal: aqui leu como madeira. (Se a Riot simula ou desenha as dela, os arquivos não dizem: `base/SECUNDARIOS.md`.) `simular` fica para fio e língua.

**A raiz também dobra.** Erro que durou três versões: "quem muda é a ponta". Medido na Riot, a dobra é quase igual da raiz à ponta; raiz que muda 0 % lê como "duro, grudado nas costas".
A pele em volta da raiz também cede: na Riot a raiz do apêndice desliza de 2,6 a 5,3 % do comprimento na corrida. Desloque os primeiros gomos alguns centímetros, atrasados em relação ao peito.

**A base sai DE PÉ do corpo.** Deitar a peça para trás, para ela não tapar o corpo, faz a base correr encostada no lombo: a pessoa viu "grudado nas costas" mesmo com a raiz girando 30°. Use `serpentear(..., nasce=)`:
a base aponta para fora das costas e para o lado, a força some até a ponta, e só a ponta é do vento. Confira sempre por trás e de lado (`./f tela NOME run --rumos 180,100`): de frente o defeito não aparece.

**Nenhum atravessa outro.** `tecido.cruzamento` mede e `tecido.separar` resolve, por último, com o lado de saída fixo pela raiz (o "lado mais perto" troca de quadro em quadro e a peça estala).
Ligue no `skin.toml`: `[colisao] apendices = '^Tent_'`; o `revisar` passa a acusar apêndice dentro de apêndice, medindo o tubo (a profundidade por normal mente em tubo fino).

**Recolher é parte da atuação.** Quatro tentáculos inteiros o tempo todo ocupavam 74 % da silhueta e tapavam o corpo; na Riot o apêndice ocupa 12 a 55 % (metade: 29 %). Curtos e recolhidos parado e correndo,
inteiros só no golpe forte: aí crescem e contam. Confira com `./f tela NOME run --medir`.

**Papel em cada cena.** Escreva por clipe quem finca, quem bate, quem reage e quem descansa, numa tabela só da skin. Alvo pode ser ponto no ar, no chão, preso à mão ou à cabeça, ou acompanhar um pé.
Na garra que bate, os do mesmo lado saem do caminho. Referências para o conceito, sem copiar: Illaoi, Viktor, Vel'Koz.

**Nunca congelar.** Língua e tentáculo se mexem em todo clipe, mas pouco por conta própria: quem manda é o corpo. `sempre=True` usa voltas inteiras sem amortecer as pontas: todo clipe começa e acaba na
mesma fase, e a troca de clipe não salta. Use mesma força e semente em todos.

**Intenção.** Vida própria sozinha é fundo de aquário. Diga o que cada um faz por clipe com alvos da ponta: arma (recua e sobe), bate no quadro
do dano (7 a 9 nos ataques do Zed), segura 6 quadros, solta. Quem bate fica duro (mola 620/420) só naquele clipe, senão chega atrasado. Dê o alvo no MUNDO: sobe, crava, segura, solta. Os outros recuam ~30° e deixam o corpo aparecer. No recall, os quatro fincam no chão e erguem o personagem. Na corrida, alcançam o chão em diagonal.

**Chicote.** `tecido.chicotear(E, W, cadeia, arma, bate, solta, volta)` antes de `simular`: a ponta enrola na antecipação, desenrola da raiz para a ponta, passa do ponto e assenta. Só levar a ponta
ao alvo lê como braço mecânico. O alvo diz onde bate; o chicote diz como.

**Entrou no braço?** Primeiro o caminho: dê a quem não bate um alvo afastado do gesto . Raiz sempre presa e segmento com esticão limitado (já dentro de `simular`).

**Imponência.** Joelho acima da cabeça, desce como lança; antebraço mais grosso que a raiz; serra só no lado de fora;
maior que o corpo **no golpe forte**, recolhido parado e correndo. Fino e curto lê como enfeite.
```python
ml.tentaculo(curva, ([0,.07,.22,.42,.50,.66,.84,.95,1], [.135,.108,.088,.080,.100,.122,.078,.030,.001]), 12, 34, 3, 2, ramo=.10, serra=15, dobras=3)
```
`dobras` percorre a textura ida e volta: peça de 2,7 m com uma volta só sai esticada. Raízes afastadas da coluna, ou cobrem o símbolo das costas.

**Material.** Pesado: mola (170, 85), freio (13, 8), limite 55. Língua: (240, 105), (16, 10), limite 50, mais uma folga à frente para não lamber o peito.
Sem `limite` o osso gira 180° e pisca.

**Ao virar.** `grafo.seguir_caminho(b, [('Tent_2','Tent_6',dict(maximo=32))], amortece=.2, so_nas_curvas=True, distancia=100, mistura=300, angulo=5)`.
O dado só vale dentro de `skinMeshProperties`; `grafo.trilha` põe a máscara que desliga a física parado. Valores da Bel'Veth, com teto perto do da Evelynn. Não aparece na prévia.
