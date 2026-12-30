# Varredura, registro e proporções

O que as medidas da Forja olham, o que consertar e até onde confiar.

## Varredura

`construir` e `revisar` medem todo quadro de todo clipe que o jogo toca, inclusive os arquivos da skin base que o grafo usa. Cada achado sai com o número do original no mesmo clipe e o valor até onde vão 95% dos clipes da Riot. Os centímetros são os de um corpo de 1,9 m. Clipe que não mudou não é medido de novo.

| A linha diz | O que é | Conserta |
|---|---|---|
| `DEFEITO` | sempre além do original no mesmo clipe. **Sem conversão:** animação ainda nas trilhas do esqueleto original, com mais de 3 cm de desvio. **Malha rasgada à vista:** mais de 100 cm², com aresta acima de 15 vezes o repouso. **Corpo inteiro escondido** por mais tempo que no original. **Peça que pisca:** aparece ou some por até 2 quadros. **Corpo que se parte no meio:** emenda aberta mais de 2 cm, puxada pelo lado esquerdo e pelo direito do mesmo osso do corpo. **Membro, ou peça de `[colisao]`, dentro de outra parte** em 5% do clipe ou mais: 8 cm mais fundo que o original, ou com 10 pontos a mais da pele enfiada, e mais do que em 99% dos clipes da Riot. **Junta que sai do caminho num quadro só e volta:** 15 cm além do original e mais do que em 95% dos clipes da Riot. **Língua, cauda, mecha ou pano que entra e sai da peça de onde nasce:** em mais 20% do clipe do que no original e do que em 95% dos clipes da Riot | sim, no clipe que você mexeu |
| `NÃO VISTO` | clipe, malha ou animação que falta no projeto ou não deu para medir | sim, no clipe que você mexeu |
| `conferir` | o que fica abaixo desses cortes, e ainda: **golpe menor**, que nos quadros em que o original mais enche a tela enche menos de 65% dele (entre os golpes da Riot, 2 em 100), **peça nova dentro da cabeça**, sem precisar declarar o par, língua, cauda, mecha ou pano que fura a peça de onde nasce, emenda que abre, peça que se afasta, que some ou que aparece, giro, virada de joelho ou cotovelo, salto, chão, troca de clipe que não encosta e ciclo que não fecha | não. Decide quem edita, com o número ao lado |
| `de propósito` | defeito declarado em `[varredura.intencional]` do `skin.toml`, com `ate`, `clipes` e `motivo`. `revisar` escreve a linha pronta e só falta o motivo. Em outro clipe, ou acima do valor escrito, continua defeito | não. Diga nas sobras |
| `nota` | o que não se compara: camada aditiva, clipe sem original, corpo sem braço, perna, cabeça ou tronco reconhecidos | não |

Antes da varredura, `construir` diz o que a edição mudou: peças da malha, ossos que ganharam peso, clipes e centímetros, a parte do corpo que cada textura repintou, e os furos e as faces do avesso que apareceram. Se a pele mudou, diz também a parte do corpo quase sem pintura, contra as skins da Riot. Serve para achar o efeito colateral e a edição que não entrou.

Estar dentro da faixa não aprova. A regra também erra: a animação da skin base em outra malha da própria Riot sai como `DEFEITO` em cerca de 1 de cada 15 clipes, quase sempre saia larga, chapéu ou arma que estica. Abra a imagem antes de corrigir ou de declarar.

Ela não vê o que acontece entre dois quadros, a virada, a mistura do cliente, a textura nem os efeitos. Também não acusa pele por fora da roupa, buraco e peça sem pintura: as skins da própria Riot cruzam camadas do mesmo jeito, e nenhum corte separou os dois casos. Isso só se acha olhando `trabalho/aparencias.png`, que `./f revisar NOME --fotos 12` desenha com cada estado das peças pelos quatro lados do tronco.

## Registro de quem é comparado

Comando que põe a skin contra a Riot (`revisar`, `vfx`, `video`, `empacotar`) confere antes, no banco local, de que campeão e slot o projeto saiu. Sem registro ele para com `COMPARAÇÃO RECUSADA`; `construir` termina, com a varredura `inconclusiva`. Falta o banco? `./f base restaurar`. Prévia de uma versão só (`folha` e `cena` sem `--contra`) não consulta.

Ao responder "a Riot faz assim?", cite campeão/slot, clipe, patch e de onde saiu o número. Sem isso a resposta é "inconclusivo".

## Proporções por parte

`./f inspecionar NOME --proporcoes` compara a versão nova com o original da skin em mão, pé, braço, perna, cabeça, ombro e envergadura. Use quando a edição muda comprimento, volume ou posição de uma parte, ou quando o dono disser "mão grande", "braço curto", "parece menor".

- Mexer só na malha não muda a distância entre juntas. Mão, pé e envergadura se julgam pela malha visível, não pelo osso.
- Diferença não é defeito: pode ser o pedido. Confira na câmera do jogo, com `./f folha NOME idle1:0 --contra --vistas jogo`.
- Parte sem medida é "não sei", não zero.
