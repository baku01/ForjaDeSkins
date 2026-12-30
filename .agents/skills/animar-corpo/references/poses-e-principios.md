# Poses e princípios

Abra antes de criar um clipe, ou quando disserem "travada", "amadora", "sem variedade".

## O que a Riot escreveu
- **Dois objetivos, nesta ordem:** comunicar a jogada; depois, a personalidade (Xayah).
- **30 quadros por segundo.** O golpe pode ser interrompido por volta do quadro 10: antecipação e batida cabem em 0,33 s, e cada quadro é uma decisão.
- **Três poses:** antecipação → golpe → acompanhamento. Na Xayah a antecipação é grande e fica **5 quadros segurada**; depois estala, sem meio do caminho.
  Riven e Yasuo lendários seguem o mesmo: preparo evidente, corte rápido, pose final. É isso que deixa o jogador encaixar o próximo ataque.
- **Empurre a pose** além do natural: o Yasuo Nightbringer se estica e arqueia em cada corte.
- **O movimento tem o caráter do desenho.** Forma afiada, gesto seco. Criatura: pesada, o corpo puxa e o braço chega depois.
- **Skin lendária continua sendo o mesmo campeão.** Animação "melhor" que muda o tempo parece errada para quem joga com ele. O quadro do dano é do original.
- **Uma animação é tão boa quanto suas poses** (Riot ArtEd). Cada pose-chave precisa funcionar parada, em silhueta, na câmera do jogo.
- **A câmera é de cima (Alderton, animador sênior):** o sobe e desce é exagerado, sobretudo na corrida, para dar peso; a cabeça fica **levemente
  para cima**, senão o jogador só vê o topo do crânio. A corrida da Rek'Sai levou três semanas: ciclo é o clipe mais visto, gaste nele.
- **A animação nunca passa do tempo de conjuração** (0,25 a 1 s na maioria). Pose larga e exagerada no instante do impacto.
- **Comece pelas poses que ficam mais tempo na tela** (Yasuo, R): três poses no ar, depois as de ligação que desenham os arcos, depois a suavização,
  depois a física, e por fim o quadro borrado (esticar corpo e arma em UM quadro). A primeira ideia dele foi recusada porque o efeito tapava o corpo.
- **Mistura demais vira papa** (Braum, E): os golpes misturados ficaram moles, e fizeram nove golpes próprios com quase nenhuma mistura. Já as corridas
  que se misturam precisam da mesma duração e dos pés tocando o chão nos mesmos quadros.

## Os 12 princípios, na versão de jogo (Jonathan Cooper, *Game Anim*)
- **Antecipação** custa resposta. Golpe do jogador: curta e já no quadro 0. Se não couber, o corpo antecipa enquanto a ação já começou.
- **Acompanhamento e arrasto:** erro comum de iniciante é tudo chegar no mesmo quadro. Quadril → peito → ombro → cotovelo → mão → ponta.
- **Aceleração:** nem tudo entra e sai devagar. O golpe estala; a volta é lenta.
- **Arcos:** mão em linha reta denuncia amadorismo; arco perfeito em tudo flutua.
- **Tempo é peso:** mais quadros para a mesma distância, mais pesado.

## Quanto mexer
Um giro lia "certo" quadro a quadro e era uma pose só, de braços abertos: 3 silhuetas na saída contra 8. Regras que resolveram:
- Escreva a lista de SILHUETAS antes dos números: encolhido, em roda, torcido, esticado numa linha, arqueado, esmagado. Vizinhas têm de contrastar (alto/baixo, aberto/fechado, reto/curvo).
- Braço assimétrico (um em cima, outro embaixo) vale mais que os dois abertos. Perna também: joelho recolhido de um lado, perna esticada do outro.
- `c.exagerar(1.3, ate=32)` afasta cada pose da média do clipe sem mexer no tempo. Função que força direção (lâmina, mira) pode anular a pose: dê a ela chaves próprias.
- Parado no fim só quando o clipe já voltou à espera.

## Fontes
- [On Animating Xayah](https://nexus.leagueoflegends.com/en-us/2017/05/dev-on-animating-xayah/) e [Animating Order and Chaos](https://nexus.leagueoflegends.com/en-us/2017/07/animating-order-and-chaos/) (abra pelo web.archive.org)
- [Dev Blog: Champion Animation](https://www.surrenderat20.net/2014/09/red-post-collection-champion-animation.html) (Yasuo e Braum, texto republicado) e [entrevista com Rory Alderton](https://www.animationcareerreview.com/articles/riot-games-senior-animator-rory-alderton-discusses-league-legends-animation-process)
- [Riot ArtEd: Character Animation](https://www.riotgames.com/en/artedu/character-animation) (vídeo; daqui usamos só o resumo da página)
- [Os 12 princípios em jogos, capítulo de *Game Anim*](https://www.gamedeveloper.com/production/the-12-principles-of-animation-in-video-games)
