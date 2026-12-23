# Animação e motor do League of Legends: o que está publicado (T04)

Pesquisa feita em 2026-12-23. Fontes em `fontes_riot.json`; as classes do grafo, uma a uma, em `classes_grafo.json`.

**Graus.** **[documentado]** = publicado pela Riot. **[comunidade]** = engenharia reversa (quase tudo do motor vem da
LeagueToolkit, `lol-meta-wiki`: estrutura extraída do cliente, significado escrito por humanos, com um autor principal nos
pull requests lidos). **[suposição]** = dedução nossa ou desconhecido. Nada daqui foi conferido contra o jogo rodando.

## 1. O essencial

1. **A mistura entre clipes é linear**, sem curva de suavização [comunidade]. O arquivo guarda o tempo; o peso cresce em
   linha reta. Toda "suavidade" numa troca tem de estar nas poses.
2. **Par sem entrada na tabela mistura em 0,2 s** [comunidade].
3. **O campeão não vira de imediato** quando o grafo usa updaters de virada: gira uma parte da diferença a cada atualização.
   A fração não está publicada em lugar nenhum [comunidade + suposição].
4. **Grande parte do "movimento vivo" não está no `.anm`**: ConformToPath, molas, travas de orientação e olhar são
   calculados em tempo real [comunidade]. Uma prévia só com os clipes subestima cauda, capa e cabeça.
5. **A Riot anima à mão, a 30 quadros por segundo**, com poucas poses fortes [documentado].

## 2. Como o motor mistura clipes [comunidade, salvo indicação]

### 2.1 Pedido de clipe e tabela
- O nome pedido vira FNV-1a de 32 bits (minúsculas) e é procurado em `mClipDataMap`; nome ausente não toca nada.
- A unidade pede `Run` enquanto anda e `Idle1` parada, a cada atualização; para de pedir enquanto um ataque ou magia toca
  na mesma trilha.
- `mBlendDataTable`: chave `(de << 32) | para`, só par exato, sem curinga. `(A, 0)` é o desaparecimento de A e precisa ser
  `TimeBlendData`. Trilha vazia recebe o clipe já com peso cheio.
- Clipe enfileirado começa "tempo de mistura" antes do fim do anterior. Pedido novo no meio de uma mistura parte da pose
  já misturada.

### 2.2 `TimeBlendData`
Peso linear; posição e escala lineares; rotação pelo caminho curto. `mTime` corre no relógio do clipe que entra, então a
velocidade de reprodução o encurta. `<= 0` corta. Os valores mais comuns nos arquivos são 0, 0,05 e 0,1 s.

### 2.3 `TransitionClipBlendData`
Toca um clipe de passagem e enfileira o destino; cada degrau usa a própria entrada da tabela (ou 0,2). Se origem e destino
são do mesmo `sync group`, o destino começa no tempo que a origem tinha. Só vale quando o clipe é tocado diretamente.

### 2.4 Cascata (`mUseCascadeBlend`, `mCascadeBlendValue`)
Em vez de um peso para o corpo todo, cada junta troca conforme a distância até a raiz (0 a 1): com valor `v`, a junta à
distância `d` muda entre os progressos `d − v` e `d`. Raiz e filhas diretas trocam normal. Uso raríssimo: skins de Aurelion
Sol e Vel'Koz e dois objetos de Summoner's Rift, com 0,15 ou 0,4. O −1 padrão não é utilizável.

### 2.5 `SyncGroupData`
Ao trocar entre clipes do mesmo grupo, o novo herda a posição: `mType` 0 = mesmo tempo em segundos; 1 = mesma fração. A
posição é passada uma única vez (não fica travado). Só `AtomicClipData`; por clipe de transição, passa em segundos.

### 2.6 `TrackData`
- Uma trilha tem um clipe, seu fade e sua fila.
- As trilhas se combinam em **ordem crescente de `mPriority`** com um orçamento de peso 1 por junta: o **número menor
  ganha** e o seguinte fica com o que sobrar. Peso = máscara × fade × `mBlendWeight`.
- `mBlendMode` 0 normal; 1 aditivo (soma translação, multiplica rotação e escala); 2 aditivo múltiplo (sem mistura, sem laço).
- **Com uma única trilha ativa, máscara, peso e modo não são aplicados.** Sem trilha ativa: pose de repouso.
- Clipe sem laço, ao terminar, desaparece mostrando o último quadro; se for a única trilha normal, salta para o repouso.

### 2.7 `MaskData`
Peso por junta, pelo **índice** no esqueleto (a máscara só serve para aquele esqueleto); lista curta vale 1 no resto. As
máscaras também interpolam durante a mistura. `ConformToPath` usa máscaras de outra maneira (seção 4).

### 2.8 `ParallelClipData` e `ParametricClipData`
- Paralelo: cada filho na sua trilha; o principal (o atômico mais longo com `kMain`, senão o primeiro) manda no fim.
  Flags: `kMain` 0x1, `kLoop` 0x2, `kContinue` 0x4, `kPlayOnce` 0x8.
- Paramétrico: **linear entre os dois filhos vizinhos** do valor, presos aos extremos; os dois amostrados na mesma fração
  da duração, que também é interpolada. Rotações esféricas para updaters de ângulo e direção. Do filho vêm só animação,
  máscara e eventos; `SyncGroup` do filho é ignorado.

### 2.9 Relógio
`AtomicClipData`: quadro = tempo / `mTickDuration` + `startFrame`. O padrão de `mTickDuration` é 1/30 s **qualquer que seja
a taxa do arquivo**. Condicionais (`ConditionFloat/Bool`) escolhem um filho no começo e só trocam no meio com
`mChangeAnimationMidPlay`; o novo entra por padrão na mesma fração.

## 3. Updaters [comunidade]

`UpdaterData` lê um número do jogo, passa por processadores (`LinearTransform`: `v × mMultiplier + mIncrement`; 0,004 ×
velocidade dá 1,0 a 250) e entrega: `mOutputType` 0 = valor do paramétrico, 1 = velocidade de reprodução (0 congela).

| Updater | Valor | Detalhe que importa |
|---|---|---|
| TurnAngle | graus já girados | + virando para +X de quem olha +Z; limitado pelo que falta |
| TotalTurnAngle | tamanho total da virada | só muda nos primeiros 0,25 s; pode passar de 180° |
| IsTurning | 0/1 | verdadeiro enquanto faltam mais de 5° |
| Facing | 0 a 360° | rumo do rosto no mapa |
| FacingAndMovementAngle | −180 a 180° | strafe e ré; **sinal oposto** ao da virada |
| MovementDirection | rumo no mapa | 0 = +X, 90 = +Z |
| LookAtSpellTarget Angle/Distance/HeightOffset | alvo da magia | uma direção de olhar por unidade |
| LookAtInterest Angle/Distance | alvo, ponto ou inimigo | reprocura a cada 0,4 s; até 80°/s |
| SlopeAngle | −90 a 90° | chão 1 un. à frente, 1/10 do caminho por atualização |
| Displacement | velocidade real | inclui dash; salto ≥ 100 un. = teleporte |
| MoveSpeed | atributo | o float mais usado; limiares 300/350/400 |
| AttackSpeed | atributo | unidade (ataques/s ou multiplicador) não identificada |

## 4. Eventos e modificadores de rig [comunidade]

- **FaceTarget**: gira a unidade inteira (câmera, base, outro) mais `YRotationDegrees`; imediato se `BlendOutTime` = 0.
- **EnableLookAt**: normal, congelado ou desligado durante o evento.
- **LockRootOrientation**: a junta mantém a orientação de mundo enquanto a unidade gira; solta linearmente.
- **JointSnap**: junta vai para o lugar de outra ou de um socket, sem mistura.
- **JointOrientation**: liga o modificador que vira juntas para um vetor (Viktor: limite de 12° no braço de trás, Spell3).
- **ConformToPath**: cadeia segue a trilha do personagem (até 300 pontos, um a cada > 1 un.), girando **só no eixo
  vertical**. `k = 36 f²`; velocidade = `k / (1 + 9 f d dt + k dt²) × desvio × dt + vel_unidade × (1 − j/n) × mVelMultiplier`.
  Não oscila além do repouso. Pode valer só em viradas. A Ahri base tem 11.
- **SpringPhysics**: mola de uma junta, `−(k/m)x − (c/m)v`, alimentada pelo movimento da unidade, não pela animação.
  `BlendOutTime` > 0 se comporta mal.
- **SyncedAnimation**: alinha tempo e posição de duas unidades a até 250 un. (Xayah e Rakan).
- **Eventos disparam qualquer que seja o peso do clipe.**
- Em público [documentado]: a Riot cita "Jiggle" (simulação de secundários) e, no Fiddlesticks, "Dragon Turn Tech" num
  braço para ele seguir o corpo; no ASU da Ahri, simulação ao vivo nas caudas. Que o "Dragon Turn Tech" seja o
  ConformToPath é [suposição].

## 5. Giro ao receber ordem

- **A Riot não publica velocidade de giro**; a League Wiki não tem página de turn rate (404). É o resultado da
  nossa busca, não prova de que não exista.
- Com updater de virada no grafo [comunidade]: o rosto **não salta**; gira uma fração da diferença a cada atualização de
  movimento. Se faltam mais de 10° e a última virada foi há mais de 0,25 s, toca o clipe `Turn` (em geral na trilha `TURN`,
  de `mPriority` menor), repetindo a cada 0,25 s.
- Sem updater de virada: `Turn` não toca; o comportamento do rosto **não está descrito**. Que gire na hora é [suposição].
- Palestra GDC 2025 [documentado]: o personagem começa a andar no instante do clique; a animação se resolve com tempo de
  mistura e clipes de mistura.
- Medido nos arquivos (`../VIRADAS.md`): o `Turn` dos campeões é assado em −180, −90, 0, 90, 180.

## 6. Câmera do jogo

| Valor | Origem | Grau |
|---|---|---|
| Inclinação 56° | `cam_BillAngle` padrão no antigo `Constants.var` (post de fórum, cliente velho) | comunidade |
| FOV 53 (chamado "zoom máximo", recomendado 53–75) | mesmo post, `cam_GameFOV` | comunidade |
| 56° e FOV vertical 30° | afirmação em PR de outro jogo, sem origem | suposição |

Os valores **atuais** ficam nos BIN de mapa (`MapCameraTemplate`: braço mínimo e máximo, pitch, yaw, roll, FOV, cortes; e
`DynamicCameraConfig`), e qual deles manda "ainda não foi identificado" [comunidade]. A ferramenta usa 56°
(`forja/percepcao.py`, `forja/ritmo.py`), coerente, mas não verificado no cliente instalado.

## 7. Interpolação de chaves

- [documentado] A Riot comprime curvas com **Catmull-Rom**: quaternion em 48 bits (três componentes de 15 bits + 2),
  vetor em 16 bits por eixo, tempo em 16 bits; insere chaves no pior ponto até caber na margem; quatérnios alinhados
  antes; margem menor em juntas com muitos descendentes (pai /2, /3) e "joint pinning" contra pé deslizando. No exemplo do
  artigo, 661 quadros viraram 90; ganho extra de 25 a 70%.
- [comunidade] `ltk_anim`: cúbica de 4 quadros; tangente uniforme (0,5/0,5) ou pesada pelo espaço
  (`(t2−t1)/(t2−t0)` e `(t2−t1)/(t3−t1)`), escolhida pela flag `USE_KEYFRAME_PARAMETRIZATION`. `nucleo/src/anm.rs` já faz isso.

## 8. O que animadores da Riot dizem [documentado]

- **Xayah** (Warren Goff, 2017): 30 qps; cancelável após cerca de 10 quadros (0,33 s); quadros 1–6 antecipação (o texto
  diz pose segurada por 5), 7–8 golpe, 10+ acompanhamento; misturas zeradas nela, o que "normalmente se evita"; asa com 39
  ossos, penas com começo e parada escalonados.
- **Riven e Yasuo** (2017): três poses claras (preparo, golpe, fim) para o ataque poder ser cortado; corrida diferente no
  ultimate.
- **Rory Alderton** (entrevista): pela câmera alta, exagerar o sobe e desce, sobretudo na corrida, e erguer a cabeça;
  conjurações de 0,25 a 1,0 s; várias passadas; a corrida da Rek'Sai levou cerca de 3 semanas.
- **GDC 2025**: tudo à mão, sem mocap; ataques com 2–3 quadros ainda pesam pela antecipação e recuperação; trocas de 1–2
  quadros e recuperação de 1 a 1,5 s; antecipação de 12 ou de 18–20 quadros é decisão de jogo; conferir de todos os
  ângulos; efeito às vezes substitui animação (ult do Aurelion Sol = estalar de dedos).
- **So You Wanna Make Games, ep. 6**: ação clara, física crível, personalidade; linha de ação, centro de gravidade, easing,
  squash and stretch; máquina de estados e mistura paramétrica.
- **Clarity**: silhueta primeiro; a animação é diferenciador secundário e a silhueta mostra para onde o campeão olha.

## 9. O que medir nos arquivos (implicações)

1. **Prévia (`--emenda`)**: peso linear e 0,2 s quando não houver entrada. Conferir se a nossa mistura faz isso.
2. **Tempo de clipe**: usar `mTickDuration`, não o FPS do `.anm`. Listar clipes em que os dois discordam.
3. **Tabela**: quantas trocas frequentes (idle↔run, ataque→run, magia→run) caem no padrão 0,2 s; comparar com a Riot.
4. **Transições**: enumerar pares `TransitionClipBlendData`; são os "blend clips" citados na GDC.
5. **Trilhas**: `Turn` numa trilha de `mPriority` menor; máscara só faz efeito com outra trilha ativa.
6. **Sync group**: corrida e variantes com `kProgress` para o pé não saltar; medir a fase do pé na troca.
7. **Paramétricos**: avaliar também os valores intermediários (ex.: 45° de virada), não só os filhos.
8. **Curva**: como o motor não suaviza, medir a velocidade angular nas bordas das trocas (tranco).
9. **Secundários**: para cada campeão, listar ConformToPath, Spring e LockRoot antes de julgar cauda, capa ou cabelo; a
   prévia sem eles não prova nada sobre essas partes.
10. **Câmera**: ler `MapCameraTemplate` do mapa 11 instalado e trocar o 56° suposto pelo valor lido (não foi feito).
11. **Eventos**: clipe com peso quase zero ainda dispara som e efeito; vale revisar paramétricos e paralelos.

## 10. Não publicado ou não aberto

- Sem publicação encontrada: velocidade de giro e fração por atualização; curva de mistura vinda da Riot; câmera atual em
  números; documentação oficial de qualquer classe do grafo; frequência de atualização da animação.
- Não abertos (`aberto: false`): texto da Kotaku e entrevista com Alex Lehmann (HTTP 403); vídeo de corridas sem fala.
