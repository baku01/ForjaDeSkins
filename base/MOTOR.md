# O que o motor faz com as animações

Contagem nos arquivos do jogo instalado (`mecanismos`, `trilhas`, `mascaras`, `fases`, `misturas` em `dados/lol.sqlite`). O **significado** de cada classe vem da comunidade (LeagueToolkit, `pesquisa/RIOT_ANIMACAO.md`), não da Riot.
Contagens: **extraídas**. Significados: **comunidade**. O que eu deduzi está marcado **inferido**.

## Em uma frase

O `.anm` é só a matéria-prima. O que se vê no jogo é: clipe escolhido por condição ou ângulo, tocado num relógio próprio, misturado em linha reta com o anterior, somado a outras trilhas e corrigido em tempo real por cadeias que seguem o caminho.

## O relógio

- O jogo anda **um quadro a cada `mTickDuration`**; sem o campo, 1/30 s. A taxa escrita no `.anm` é ignorada.
- 13 % dos clipes escrevem o campo, mas boa parte escreve o próprio 1/30. **7,4 % (10.544) têm relógio diferente**: 31, 25, 60, 35, 40 e 20 quadros por segundo são os mais comuns. É o jeito barato de acelerar ou frear uma animação sem refazê-la.
- **Consequência para nós:** velocidade medida pela taxa do arquivo sai errada nesses clipes. A base inteira usa o relógio do jogo e guarda a outra taxa em `fps_arquivo`.

## Como um clipe é escolhido (173 campeões, em qualquer skin)

| Mecanismo | Campeões | Para quê |
|---|---|---|
| Sequência (`Sequencer`) | 169 | entra e depois fica em ciclo: `Idle1` costuma ser "chega + respira" |
| Sorteio (`Selector`) | 140 | variações do parado |
| Condição sim/não | 113 | em casa? andando? com um poder ativo? |
| Condição por número | 111 | quase sempre velocidade: anda, corre, corre rápido |
| Paramétrico (mistura dois vizinhos) | 105 | ângulo de virada, ângulo do alvo, velocidade |
| Paralelo (várias trilhas juntas) | 91 | braços fazem uma coisa, pernas outra |

O valor que decide, por número de campeões (entre parênteses, só na skin padrão): velocidade 103 (86), "está em casa" 100 (52), "está andando" 70 (56), **ângulo do alvo da magia 62 (52), ângulo da virada 62 (35)**, estado do kit 48 (21), velocidade de ataque 12 (8), distância do alvo 10, rumo contra movimento 7, virada total 5, ponto de interesse 5.

**Achado:** 62 dos 173 têm clipe de virada por ângulo em alguma skin (65 somando os de virada total, a conta de `VIRADAS.md`); só na skin padrão são 35 e 38. 62 têm magia por ângulo (mais o Mega Gnar e a matilha da Naafiri). Nos outros **não encontramos** clipe de virada; isso não prova que o motor não faça nada.

## Trilhas e máscaras: parte do corpo

- 7.467 trilhas em 3.054 grafos. Modo normal 6.491, soma 460, soma múltipla 516. A trilha `TURN` existe em 531 grafos: a virada é **somada** por cima da corrida.
- O modo escrito não basta para saber se um clipe é aditivo: em alguns campeões o modo 1 guarda giros próximos de zero e soma. A base decide pelo conteúdo.
- 5.597 máscaras; ligam em média 21 % dos ossos. **77 % são liga-desliga; 23 % têm pesos parciais** nas juntas da fronteira (cintura, coluna): é ali que a Riot suaviza a costura entre as partes.
- Máscara, peso e modo **só valem quando há duas trilhas tocando**. Clipe sozinho sempre manda no corpo inteiro.

## Mistura entre clipes

- 2.590.953 pares definidos nas tabelas; 194.575 (7,5 %) mandam tocar um **clipe de passagem** em vez de só misturar.
- Peso em linha reta, posição e escala em linha reta, giro pelo caminho curto. Não existe curva de suavização no arquivo nem no motor conhecido.
- Par fora da tabela mistura em **0,2 s**. Conferência nossa: 0,2 s quase nunca aparece escrito, enquanto 0,1, 0,15, 0,25 e 0,3 aparecem; quem monta o grafo não escreve o que já é padrão. *(inferido, coerente com a comunidade)* Em vídeo de jogo real, a Lux troca parado e corrida em linha reta, em 185 ± 15 ms (`VIDEO.md`; um campeão, duas trocas).
- Cascata (cada osso troca na sua hora, da raiz para as pontas) existe no motor, mas só **dois** campeões ligam: Vel'Koz (0,15) e Aurelion Sol (0,4). Nos outros 171 todos os ossos têm o mesmo peso.
- Grupo de fase: 1.195. Clipe do mesmo grupo entra no tempo do anterior (923 em segundos, 272 em fração), para a passada não recomeçar.

Os tempos de cada troca e o que acontece com cada parte do corpo estão em `TRANSICOES.md`.

## O que é calculado em tempo real (não está no .anm)

| Mecanismo | Campeões | O que faz |
|---|---|---|
| `ConformToPath` | 88 | cadeia segue o caminho por onde o personagem passou: caudas, capas, montarias |
| `SpringPhysics` | 28 | mola numa junta: brinco, mecha, pingente |
| `JointSnap` | 131 | junta pula para outra: arma troca de mão |
| `FaceTarget` | 173 | gira a unidade inteira para o alvo |
| `LockRootOrientation` | 12 | segura uma junta no rumo do mundo enquanto o corpo gira |
| Controle do olhar por evento | 2 | liga e desliga o olhar durante o clipe |

Nas skins dos 173 campeões, chromas incluídos, `ConformToPath` aparece 10.928 vezes e a mola, 354. Sem chromas, 2.142 contra 67; com invocações e formas, 13.004 contra 381. **A técnica de tempo real da Riot é "seguir o caminho", não "molas".**

## Técnica real contra técnica parecida

| O que parece | O que é de fato |
|---|---|
| IK no pé que não escorrega | pose escrita: não há classe de IK no grafo. O pé parado já vem no clipe |
| Suavização na troca | clipe de passagem desenhado, ou poses próximas; o peso é reta |
| Inertialization, motion matching, warping | nenhuma classe correspondente nos 3.054 grafos |
| Cabelo com física | o movimento já vem gravado no clipe; se foi à mão ou simulado antes, não se sabe (ver `SECUNDARIOS.md`) |
| Olhar para o cursor | cinco campeões têm ângulo de "interesse"; nos demais a cabeça só segue o que o clipe manda |

"Nenhuma classe" quer dizer que não está nos arquivos de animação. Se o executável fizer algo sozinho, este método não vê.

## O que não sabemos

- A curva do giro do personagem ao receber uma ordem não está publicada nem no arquivo. Só temos a estimativa por vídeo, abaixo.
- A câmera atual: o mapa instalado traz um número 55,0 no ajuste padrão da câmera, num campo sem nome conhecido. É compatível com os 56° que a ferramenta usa, mas não confirma que seja a inclinação.
- Seis classes do censo só têm hash; são de um a cinco campeões cada.
- O jogo não foi instrumentado: nenhum valor daqui foi lido com ele rodando. Por vídeo sabemos três coisas que o arquivo não diz (`VIDEO.md`, *estimado*): o corpo vira fechando sempre a mesma fração do que falta (constante perto de 43 ms, 90 % em 0,1 s; 7 viradas limpas); vira inteiro, como um bloco (3 viradas); e a corrida toca na velocidade do arquivo quando o campeão está na velocidade base.
