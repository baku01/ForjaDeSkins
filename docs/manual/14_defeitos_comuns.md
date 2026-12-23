# 14. Defeitos comuns

**No fim deste capítulo você vai saber** ir do "tem algo estranho" ao conserto, sem girar todos os botões.

Ache o sintoma. Teste a causa mais provável primeiro. Mude **uma** coisa e olhe de novo.

## No movimento

| O que se vê | Causa provável | Como ter certeza | Conserto |
|---|---|---|---|
| **Tremor** | chaves demais e perto umas das outras; duas contas brigando pelo mesmo osso | `./f arcos`: tranco alto; vídeo em câmera lenta | apague chaves antes de alisar; ache quem escreve por último |
| **Estalo de um quadro** | giro pelo caminho longo; joelho sem direção com a perna reta | `./f conferir` diz o osso e o quadro | dê direção ao joelho; confira o sinal do quaternion ([capítulo 2](02_fundamentos.md)) |
| **Pé que escorrega** | o pé anda para trás numa velocidade diferente do chão; corpo girado depois de plantar o pé | `./f arcos NOME run --pes pes.png` | duas chaves iguais enquanto apoia; na corrida, curso = velocidade × tempo de apoio |
| **Tronco duro** | tudo dobra no peito; bacia e peito giram juntos na corrida | `./f dorso NOME run --quadros` | comece a dobra na bacia; peito contra bacia |
| **Deslizando, sem peso** | a bacia não desce depois do contato | desenhe a altura da bacia | desça dois quadros depois do contato; suba na passagem |
| **Golpe mole** | preparo pequeno; muitos quadros entre preparo e batida | `./f ritmo`: `golpe` alto, `mudanca` baixa | mais distância, menos quadros |
| **"Rápido demais, nem vi"** | a pose final não fica | `./f ritmo`: `segura` baixo | segure a pose; quase nunca é preciso deixar o golpe lento |
| **Tudo chega junto** | uma chave para todas as partes no mesmo quadro | `sobreposicao` no relatório | atrase cabeça, mão e pontas; use `arrasto` |
| **Braço de vareta** | a mão foi posta fora do alcance | o aviso "membro além do alcance" ao construir | aproxime o alvo da mão |
| **Robô** | poses espelhadas; intervalos iguais | olhe a folha de lado | desencontre braços e tempos |
| **Reverência na corrida** | inclinação escrita em cada pose, somada a uma onda | `./f tela NOME run --medir` | inclinação constante; uma onda só, pequena |

## Nas trocas

| O que se vê | Causa provável | Conserto |
|---|---|---|
| **Tranco ao parar** | poses longe e mistura curta | aproxime as poses; depois, clipe de passagem ([capítulo 6](06_trocas.md)) |
| **Pernas que se fecham no meio da corrida** | passadas fora de fase | mesmo pé no mesmo ponto do ciclo, e mesmo grupo de sincronia |
| **Clipe novo que nunca toca** | o grafo não o conhece | `grafo.criar_clipe` |
| **Voa em pedaços ao virar** | clipe aditivo com a pose inteira dentro | grave só a diferença |
| **Capa que congela ao parar** | não há clipe de parada | desenhe um; a sobra mora lá |

## Na malha e na pintura

| O que se vê | Causa provável | Conserto |
|---|---|---|
| **Pele que rasga na dobra** | pontos presos a um osso só | reparta o peso perto da junta |
| **Pulso de papel de bala** | torção toda numa junta | reparta com o antebraço |
| **Textura puxada em risco** | esticou demais ou por tempo demais | `./f esticamento`; menos quadros |
| **Mão dentro da coxa** | a pose passa por ali | mude o caminho; `./f colisao`; o acerto automático só para 1 a 5 cm |
| **Um buraco preto na roupa** | a parte de baixo atravessa o pano | gire o pano junto com a perna, como na saia do capítulo 12 |
| **Peça parada no ar** | o osso dela não é filho de quem você moveu | `./f inspecionar --ossos`; leve-a junto, como o urso |
| **Personagem de braço cortado** | a Riot encolhe a mão onde a arma a cobre, e a arma saiu | devolva a escala 1 à mão; veja `grafo.nunca_esconder` |
| **A skin antiga reaparece na risada** | um evento troca a malha | `grafo.trocar_submesh` |

## Nos efeitos

| O que se vê | Causa provável | Conserto |
|---|---|---|
| **Quadrado em volta** | a textura não zera antes da beirada, ou perdeu a transparência | multiplique por uma borda; confira o formato |
| **Some na neve** | só camadas de soma | ponha corpo em alfa |
| **Preto invisível** | preto somado é nada | camada escura vai em alfa |
| **Cor antiga vazando** | cor no BIN e na textura | troque as duas |
| **Novelo de arame** | muitas formas finas | menos formas, mais grossas; `./f vfx --medir`, coluna `risco` |
| **Não aparece nada** | sistema criado, mas sem nome no mapa da skin | `vfx.chave` |
| **Corte saindo pelas costas** | o osso do efeito está virado | gire a malha 180 graus ou troque de osso |
| **Tapa o corpo** | camada grande demais por tempo demais | tudo forte acaba em 0,3 s |
| **Surge no meio do nada** | falta a parte que nasce no corpo | um efeito de mão que some enquanto o míssil cresce |

## Quando nada disso explica

1. **Volte ao último que estava bom** e refaça as mudanças uma a uma.
2. **Desenhou uma coisa e saiu outra?** Meça a mão antes e depois de cada etapa. Uma correção automática pode estar jogando a sua pose fora.
3. **Um quadro certo, outro certo, e o meio errado?** O jogo calcula o meio osso por osso. Peça parada no mundo, mas pendurada num osso que gira muito, voa entre dois quadros certos. Conserto: pendure-a no pai certo.
4. **Mudou algo "que não afeta a animação"?** Afeta. Tirar uma arma já revelou uma mão encolhida embaixo dela.

## Exercício

Volte à figura da primeira tentativa, no [capítulo 12](12_do_zero_ao_pacote.md). Para cada um dos quatro defeitos, procure nestas tabelas a linha que teria apontado a causa. Nem todos estão aqui. Escreva as linhas que faltam: sintoma, causa, conserto.
