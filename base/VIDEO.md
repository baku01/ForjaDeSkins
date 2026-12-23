# O que o motor faz e não está nos arquivos

Medido em vídeo público de jogo real, sem abrir o jogo. Números em `dados/video.json` (todos com origem *estimado*); código em `forja/base/video.py`.

## Resposta curta

| Pergunta | Medida | Confiança |
|---|---|---|
| (a) Como o corpo vira? | Nem de estalo, nem em velocidade constante: fecha sempre a mesma **fração** do que falta. Constante de tempo do meio **43 ± 4 ms**, ou seja, 90 % do giro em cerca de 0,1 s. São 7 viradas limpas de 4 campeões (Garen 3, Zed 2, Ashe 1, Mundo 1) | média |
| Ângulo pequeno vira mais rápido? | Não se vê diferença: 44 ± 14 ms até 60°, 47 ± 17 ms de 60 a 110°, 43 ± 3 ms acima de 110° | média; pequenos são ruidosos |
| (b) Tronco antes do quadril? | Juntos: −4 ± 15 ms (n 3; Zed e Garen) | média |
| Cabeça? | Não dá para dizer: ± 50 ms | baixa |
| (c) Mistura parado/corrida sem tabela no grafo | **Reta, 182 e 188 ms** (Lux, ida e volta), ± 15 ms. Compatível com o padrão de 200 ms de `MOTOR.md` | média: a forma é clara, mas são duas trocas de um campeão só |
| (d) Cadência da corrida | Na velocidade base, a do arquivo: 0,98 ± 0,04 (8 trechos, 4 campeões). Com o Q do Garen, **1,28 ± 0,05** vezes | média na base; o bônus é um vídeo só |
| (e) Cliques seguidos | Cada ordem recomeça a mesma curva a partir do rumo em que o corpo está, sem fila nem espera | média |

**Quanto confiar nos 43 ms.** O `± 4` é o erro da mediana, não a variação entre viradas: nas 27 aceitas a metade central vai de 35 a 65 ms. A virada só conta como limpa se a exponencial errar menos de 8°, o que favorece a própria exponencial (a Lux a −96°, com 21 ms, sai por isso), e só em três viradas ela se separa com folga das outras formas. Pode haver diferença entre campeões (Ashe 59 ± 16, Lux 55 ± 12, Garen 38): não afirmamos que a constante é única.

Para imitar o giro numa prévia, a cada quadro de `dt` segundos:

    falta = alvo − rumo                     pelo lado mais curto
    rumo += falta · (1 − exp(−dt / 0,043))  a 60 quadros/s fecha 32 % por quadro; a 30, 54 %

Exemplo real, Zed virando 119° a 60 quadros/s. O que ainda falta em cada quadro: 119, 107, 69, 49, 34, 21, 15, 12, 8, 6.

## Método

Análise por síntese. O campeão do arquivo (malha, pintura, `.anm`) é desenhado na câmera do jogo (inclinação de 56°, abertura vertical de 40°), por cima do fundo do próprio vídeo, que é a mediana do trecho. Procura-se a pose que melhor explica cada quadro: lugar no chão, rumo do corpo, clipe e fase. Uma busca grossa com gabaritos acha o campeão e o caminho mais coerente no tempo; um ajuste fino resolve frações de grau. Depois:

- **virada**: o instante da ordem sai do ajuste de 1 a 3 degraus com a mesma constante; a mudança do caminho sai só da posição (duas retas);
- **tronco**: a curva do quadril e a mesma curva deslocada no tempo para o tronco, com um só custo para 17 quadros;
- **mistura**: peso entre os dois clipes em cada quadro;
- **cadência**: inclinação da fase do clipe contra o tempo, em corrida reta.

Vídeos: seis SkinSpotlights a 1080p60 (Zed, Garen, Lux, Ashe, Hecarim, Mundo) e o vídeo oficial do Q do Garen (720p, 30 quadros/s). Endereços e trechos estão no JSON.

**Fluxo óptico: descartado, não esquecido.** Ele mede quanto cada ponto da imagem anda entre dois quadros. Aqui a câmera acompanha o personagem, os efeitos cobrem o corpo e o que interessa é o rumo em graus; o fluxo teria de ser convertido em pose por um modelo do corpo. Usamos o modelo direto: a malha do próprio campeão, desenhada na pose do clipe e encaixada no quadro. É mais preciso (0,3° na mediana, abaixo) e não acumula erro de quadro em quadro. O custo é só funcionar com campeão cujo arquivo temos.

## Erro do medidor

Três vídeos falsos com verdade conhecida, com sombra, ruído e compressão H.264, passaram pelo mesmo caminho:

| O quê | Erro |
|---|---|
| Rumo do corpo | 0,3° na mediana, 1,8° em 90 % dos quadros |
| Lugar | 1,1 cm na mediana, 5,3 cm em 90 % |
| Constante de tempo do giro | 1,4 ms na mediana (verdades de 45 a 100 ms) |
| Tempo de 10 a 90 % do giro | 3 ms na mediana; pior caso 32 ms, num estalo de 45° |
| Mistura reta de 100 ms | lida como 98 e 99 ms, e como reta |
| Mistura suave de 200 ms | lida como 178 ms, e como suave |
| Tronco adiantado 0, +40, −40, +80 ms | lido 1, 41, −25, 31: serve até uns 50 ms |

O medidor separa estalo, reta e exponencial. **Mas a prova é otimista**: o vídeo falso usa o mesmo desenho que o medidor. No vídeo real há luz, efeitos e partes que o desenho não tem, e o espalhamento entre viradas é maior que esse erro. Por isso a incerteza de cada medida junta o erro do medidor com o da mediana entre viradas (reamostragem).

## Resultados e a que se deve cada um

**Giro do corpo: é do motor.** Nenhum arquivo traz essa curva. Nas três viradas com menos ruído (Zed 118°, Garen 158°, Mundo 121°), a exponencial erra 0,9° em média; a velocidade constante, 3,0°; a curva suave, 2,9°. Nas outras, o ruído não separa as formas. A corrida muda de direção no mesmo instante em que o corpo começa a girar (3 ± 26 ms): o personagem já anda para o lado novo enquanto o corpo ainda chega. Numa virada grande, os primeiros 40 ms são de lado ou de costas.

**Com ou sem clipe de virada, o corpo parece girar igual (indício).** São uma virada limpa da Ashe e uma do Mundo. Ashe tem clipe de `Turn` e, na virada limpa de 98°, deu 36 ms; Mundo troca a corrida por clipes próprios de ±90° e deu 43; Zed e Garen não têm clipe de virada e deram 43 nas viradas de mais de 110° menos ruidosas. Nesses dois casos o clipe de virada não faz o giro: ele soma um gesto por cima. Como esses clipes levam de 433 a 633 ms para se desfazer (`forja/virada.py`) e o giro acaba em 100 ms, **quase todo o clipe de virada é visto depois de o corpo já ter chegado**. É ali que cabelo, capa e tentáculo devem trabalhar.

**Tronco e quadril: o motor gira o modelo como um bloco.** Zed −4 ms, Garen 0 e −8 ms. Tronco que se adianta ou atrasa só existe se estiver desenhado num clipe. Isso não foi confirmado em campeão com `Turn`: os ajustes de Ashe, Hecarim e Mundo foram descartados.

**Mistura: reta, como a regra documentada pela comunidade.** Na Lux o peso sobe 0,10, 0,22, 0,27, 0,35, 0,43, 0,52, 0,64, 0,72, 0,84, 0,89, 1,00. O grafo dela não declara tempo para esse par, então é o padrão do motor. O valor saiu 12 a 18 ms abaixo de 200, cerca de um quadro. No Garen oficial a subida também leva seis quadros de 33 ms, mas com ruído; ficou fora da conta.

**Cadência: arquivo mais motor.** Lux 1,00 e 0,98; Zed 1,02 e 0,94; Mundo 0,98 e 0,97; Garen 0,94. Com o Q, o Garen vai de cerca de 3,7 para 4,1 a 4,3 m/s e o clipe próprio do Q toca 1,27 e 1,29 vezes mais rápido que o arquivo. A lei exata entre velocidade e cadência **não** foi determinada.

**Fase da corrida na virada.** No Garen o clipe segue de onde estava: saltos de −2,3 e −1,1 quadros em 28. No Zed, uma virada de 141° recomeçou o clipe de entrada na corrida, que no grafo dele é o primeiro de uma sequência. Quem decide isso é o grafo de cada campeão, não uma regra única.

**Cliques seguidos.** Zed: 41° e, 152 ms depois, mais 22°. Garen: 16°, 20° e 20°, a cada 170 a 190 ms. Ashe: 73° e, 105 ms depois, mais 48°. O corpo começa a segunda curva sem terminar a primeira. No Hecarim com o E as mudanças pequenas se emendam, e a constante sai solta (39 ± 36 ms).

## O que mudou com o conserto do desenho

O primeiro boneco era feito de pontos, com furos e texturas trocadas (Zed preto, colar branco na Lux). Só uma medida tinha saído dele: a distância da câmera, 15,0 m na varredura. Com triângulos e materiais certos ela passou a 14,5 a 14,7 m, cerca de 3 % menor, e as velocidades em m/s caíram na mesma proporção. **Nenhum tempo publicado aqui veio do desenho antigo**: giro, mistura, tronco e cadência foram medidos já com o novo. Folha conferida: `imagens/video_bonecos.png`.

## Limites

- **Quadros por segundo.** A 60 quadros/s, um quadro são 17 ms. As constantes abaixo disso vêm do ajuste da curva inteira, não de um quadro.
- **Vídeo oficial discorda.** A única virada dele (175°, a 30 quadros/s, seguida de parada) deu 20 ms, com o rumo pulando ± 10°. Está na lista dos casos e puxa a mediana do Garen para baixo.
- **Casos ruins.** Das 27 viradas aceitas, metade fica entre cerca de 35 e 65 ms; as de 70 a 106 ms parecem ordens emendadas ou caminho curvo, não outro giro. Lux e Hecarim são os mais ruidosos: corpo fino num caso, quatro patas no outro.
- **Resolução.** Num vídeo de 1080 linhas, um metro do personagem ocupa cerca de 100 pixels (menos de 70 no oficial, de 720), e a imagem já vem comprimida. Giro de corpo inteiro se lê; mão, dedo, rosto e torção pequena, não. Nenhuma medida daqui fala deles.
- **Câmera e 3D.** Uma vista só: giro do corpo e torção do tronco se confundem quando a torção passa de 50 ms. Efeitos e habilidades cobrem o corpo, e esses quadros saem pelo custo.
- **Clique.** O vídeo não mostra o mouse: não se sabe o atraso entre a ordem e o começo do giro.
- **Não medido:** física de tempo real (capas e caudas), K'Sante, Kayle, Gwen e Irelia. As tentativas que falharam e o motivo estão em `tentativas_sem_sucesso`.
- Os vídeos foram publicados em épocas diferentes; mudança entre versões do jogo não foi testada.

## Refazer

    python -m forja.base.video --ajuda      (no ambiente separado; ver o topo do arquivo)

`tudo VIDEO` baixa o trecho e refaz cada passo como na tabela RECEITA; `medir` junta os números. Testado do endereço ao fim no vídeo oficial: 140 quadros idênticos. Os vídeos foram apagados; as trilhas em números ficaram em `.cache/base/video/trilhas`, e `medir` funciona só com elas.
