# Como os efeitos do LoL são construídos

Censo dos efeitos visuais lidos do jogo instalado: **413 skins de 173 campeões** (as 240 do foco mais a skin 0 de todos), **33.516 sistemas** e **212.867 camadas**. As análises usam os sistemas próprios de cada skin e todos os da skin 0: 31.478 sistemas e 206.784 camadas. Cada campeão pesa 1 nas comparações.

Marcas: **E** extraído do arquivo, **C** calculado dele, **S** estimado por prévia, **I** inferido por regra. Números completos em `base/dados/vfx_resumo.json`; linhas em `vfx_sistemas`, `vfx_emissores`, `vfx_eventos`, `vfx_skins` e `vfx_tela` (`base/dados/lol.sqlite`).

## Em dez linhas
1. Um efeito é uma **pilha de camadas curtas**: 60 % têm de 2 a 8. A mediana vai de 3 (golpe) a 8 (míssil).
2. Metade das camadas **soma luz** e 38 % **tapam** o fundo. Os dois juntos aparecem em 78 % dos impactos e 79 % dos mísseis: a matéria dá corpo, a luz dá energia.
3. O impacto é um clarão: auge em 0,09 s, cai à metade em mais 0,10 s, visível por 0,33 s.
4. A camada típica **já nasce quase no pico** e gasta o resto da vida sumindo.
5. O que mais separa o importante do detalhe é o **valor dos pixels claros**, não a saturação.
6. O guia pede para evitar 0 % e 100 %. O jogo não obedece: 42 % das camadas saem do emissor com algum canal no extremo.
7. O valor médio na tela cabe na faixa do guia: 95,5 % dos pixels.
8. No ataque, o efeito sai **4 quadros antes do disparo** e 0,13 s antes do pico de velocidade da mão.
9. Skin cara quase não tem mais efeitos de combate; tem **mais camadas em cada um** e muito mais recall e emote.
10. O efeito preso a um osso herda a posição e o **giro** dele.

## 1. Anatomia
*Prancha gerada no seu computador (`python -m forja.base.efeitos_censo pranchas`): `base/imagens/vfx_anatomia.png`.*

Caminho de um efeito (E): o clipe, o feitiço ou o script cita uma **chave**; o `ResourceResolver` da skin leva a chave ao **sistema** (`VfxSystemDefinitionData`); o sistema tem uma lista de **emissores**. Cada emissor é uma camada: uma forma, uma textura, uma cor, uma vida e uma ordem de desenho (`pass`).

Uma camada é o produto de: textura × cor de nascença × cor ao longo da vida × opacidade × erosão. Por isso a mesma textura cinza serve a muitas cores.

| Tipo de camada (I, pela forma, mistura e vida) | Camadas | Vida mediana | Raio mediano | Papel na pilha |
|---|---|---|---|---|
| marca no chão | 40.879 | 1,00 s | 220 | diz onde |
| forma em malha (anel, lâmina, cone) | 35.361 | 0,70 s | 143 | dá silhueta |
| partículas (4 ou mais vivas) | 35.242 | 0,70 s | 39 | energia e resto |
| brilho (soma, mais de 0,35 s) | 24.080 | 1,00 s | 100 | clima e matiz |
| clarão (soma, até 0,35 s) | 19.570 | 0,20 s | 175 | o instante |
| cartão pintado (alfa) | 17.684 | 0,55 s | 122 | corpo do desenho |
| feixe ou raio | 11.601 | 0,55 s | 284 | liga dois pontos |
| rastro | 10.313 | 0,40 s | 50 | conta o caminho |
| malha no corpo | 8.454 | 1,00 s | 145 | textura sobre o boneco |
| distorção | 3.600 | 0,40 s | 250 | dobra o fundo |

Recursos (E, % das camadas): preso ao osso 59; UV que rola 28; malha 27; segunda textura 23; erosão 22; no chão 21; folha de quadros 19; rampa de cor 12; paleta 3,5; fresnel 3,3; ruído 2,7; distorção 1,7. Sorteio: tamanho 31 %, giro 29 %, cor 8 %. A Riot varia forma, quase nunca a cor.

**Mistura (E):** soma 49,1 %, alfa 38,5 %, campo ausente 10,0 %, as outras juntas 2,3 %.

**O campo ausente (I):** `blendMode` nunca aparece escrito como 0. Quando falta, 74,4 % dos quadrados têm textura opaca de borda preta (n 11.827); nas camadas marcadas como alfa são 0,4 % (n 23.538) e nas de soma, 36,4 % (n 41.790). Tapando o fundo, essa textura mostraria um quadrado preto. Logo o padrão de fábrica se comporta como soma de luz, e assim foi medido. A equação exata não está no arquivo.

## 2. Papéis
*Prancha gerada no seu computador (`python -m forja.base.efeitos_censo pranchas`): `base/imagens/vfx_papeis.png`.*

O papel é inferido (I) nesta ordem: referência do feitiço (míssil, acerto), nome dado pela Riot, animação que o chama, pai. Nome e feitiço concordam em 89,8 % dos 2.672 casos em que os dois existem.

| Papel | Sistemas | Camadas | Visível | Auge em | Só luz | Quem dispara mais |
|---|---|---|---|---|---|---|
| impacto | 5.110 | 7 | 0,33 s | 0,09 s | 18 % | script 72 % |
| aura | 4.051 | 4 | 1,53 s* | 0,35 s* | 34 % | script 57 %, persistente 30 % |
| conjuração | 2.831 | 5 | 0,59 s | 0,20 s | 26 % | script 59 %, animação 34 % |
| emote | 2.664 | 4 | 1,14 s | 0,35 s | 32 % | animação 79 % |
| recall | 2.448 | 5 | 1,33 s | 0,40 s | 24 % | animação 81 % |
| míssil | 2.440 | 8 | 1,10 s* | 0,32 s* | 14 % | feitiço 62 % |
| indicador | 1.362 | 5 | 1,58 s* | 0,40 s* | 27 % | script 91 % |
| golpe | 859 | 3 | 0,31 s | 0,09 s | 21 % | animação 66 % |
| área | 822 | 6 | 1,16 s* | 0,31 s* | 18 % | script 76 % |
| morte | 731 | 4 | 1,50 s | 0,40 s | 23 % | animação 71 % |
| rastro | 731 | 3 | 0,50 s | 0,20 s | 28 % | animação 54 % |
| arma | 450 | 4 | 0,88 s* | 0,26 s* | 37 % | script 72 % |

\* Só os que acabam sozinhos. Não acabam: 60 % das auras, 42 % dos de arma, 35 % dos mísseis, 24 % dos indicadores e 22 % das áreas; duram até o jogo mandar parar. Sobram 2.496 sistemas sem papel claro (`outro`), 1.190 só de som e 2.819 vazios (`vazio`: a chave existe, sem camada; provavelmente para apagar um efeito herdado).

Cada papel tem uma receita. **Impacto:** clarão em 72 % dos sistemas, partículas em 72 %, distorção em 15 %. **Golpe:** forma em malha em 77 %, a lâmina desenhada. **Míssil:** brilho 64 %, malha 62 %, rastro 61 %. **Área e indicador:** marca no chão em 67 % e 58 %. **Aura:** brilho em 53 %.

## 3. Tempo
Calculado (C) somando a luz de todas as camadas no relógio do sistema.

- **Impacto** (4.890 sistemas): p10–p90 do auge 0 a 0,51 s, mediana 0,09 s. É desigual de propósito: sobe em 0,08 s, cai à metade em 0,10 s, e a poeira leva o total a 0,81 s.
- **Conjuração** (2.541): auge em 0,20 s, 20 % da duração. Sobe com mais calma porque avisa.
- **Camada** (167.886): sobe em 9 % da vida, segura 29 %, desce em 36 %. Em 41 % o pico é no primeiro instante; em 65 %, nos primeiros 10 % da vida.
- **Como some:** opacidade em 72 %, encolhendo em 18 %, erosão em 17 %, escurecendo em 5 %; 15 % cortam de vez. Combinações contam mais de uma vez.
- 32 % crescem ao longo da vida; 22 % encolhem.

Isso confirma os três atos do guia, mas em camadas defasadas, não em uma curva só: clarão de 0,2 s, forma de 0,7 s, resto de 1 s.

## 4. Cor
*Prancha gerada no seu computador (`python -m forja.base.efeitos_censo pranchas`): `base/imagens/vfx_valor_saturacao.png`.*

Faixas do guia lidas nos pixels das páginas 13 e 19 (E). Valor é o cinza da página dessaturada (luminância em sRGB). Medido = p5 / p50 / p95.

| Disciplina | Guia: valor | Medido | Dentro | Guia: saturação | Medido | Dentro |
|---|---|---|---|---|---|---|
| VFX sobre o chão (27.201 sistemas) | 2–94 | 15 / 34 / 84 | 95,5 % | 5–94 | 7 / 33 / 73 | 95,3 % |
| VFX na origem, antes do chão | 2–94 | 2 / 26 / 90 | 90,4 % | 5–94 | 4 / 76 / 99 | 68,8 % |
| Personagem (413 skins, textura) | 5–58 | 4 / 18 / 63 | 86,8 % | 7–73 | 10 / 46 / 87 | 81,2 % |
| Cenário (25 texturas do chão do Rift) | 9–45 | 9 / 22 / 33 | 95,0 % | 10–45 | 16 / 42 / 68 | 53,5 % |
| Interface (6 atlas) | 92–100 | 4 / 30 / 91 | 4,4 % | 93–100 | 0 / 63 / 100 | 24,8 % |

A interface **não confirma nem desmente**: o atlas guarda todas as peças e estados do HUD, não o que se vê. O cenário é mais saturado que o guia, mas falta a luz assada do mapa, que pode baixar isso.

**A cor na origem é muito mais saturada que na tela** (mediana 76 contra 33 %). O chão aparece por baixo das camadas transparentes. Escolha a cor olhando o resultado, não o arquivo.

### A hipótese do guia
"Impacto e míssil têm mais valor e saturação que aura e detalhe." Teste pareado por campeão; efeito de −1 a 1; q corrigido para muitos testes.

| Medida | Impacto × aura (172 campeões) | Míssil × aura (164) |
|---|---|---|
| Valor claro (p95) | 70 × 54 %; ganha em 91 %; efeito +0,81; q < 10⁻²⁷ | 59 × 54 %; 71 %; +0,43; q < 10⁻⁶ |
| Contraste (p95 − p5) | 46 × 29; 92 %; +0,84 | 37 × 29; 80 %; +0,60 |
| Valor mediano | 35 × 34 %; 60 %; +0,21; q 0,02 | sem diferença (q 0,11) |
| Saturação forte (p95) | 60 × 56 %; 72 %; +0,43 | 62 × 56 %; 73 %; +0,46 |
| Saturação na origem, mediana | 76 × 79 %; −0,29 | sem diferença (q 0,18) |

**Confirmada no valor, fraca na saturação.** O importante não é inteiro mais claro: ele tem um **miolo** muito mais claro. O golpe não é mais claro nem mais saturado que a aura (95 campeões), e a área é até mais escura que ela (valor HSV claro, efeito −0,34).

Conferência com as camadas somadas (S): 420 sistemas sorteados e desenhados, 358 com pixel visível. Valor claro mediano: impacto 92, míssil 72, golpe 70, conjuração 63, aura 53, área 53, rastro 50 %. A ordem se mantém; a correlação de postos com o censo é 0,62.

A mediana de saturação desses desenhos não serve para comparar papéis: fica em 31 a 35 % em todos porque o chão da cena tem 32 %.

**0 % e 100 %.** 42,3 % das 191.287 camadas saem do emissor com valor ou saturação no extremo: valor 100 em 23,8 %, saturação 100 em 19,4 %, saturação 0 em 3,7 %, valor 0 em 3,8 %. Contam os casos em que 5 % dos pixels chegam lá. Sobre o chão caem para 16,1 % com valor 100 e 1,8 % com saturação 100. Somadas as camadas, 74 % dos impactos desenhados estouram em branco, contra 23 % das auras. A regra do guia vale para a área grande, não para o miolo.

A cor escrita no BIN é branca (valor 100) em 60 % das camadas: quem pinta é a textura.

## 5. Ligação com a animação
14.022 eventos de partícula nos clipes chamam 8.334 sistemas (E); um terço no quadro 0; 14 % com fim marcado.

| Clipe | Contra o disparo do feitiço (`castFrame`) | Contra o pico de velocidade da mão ou da arma (C) |
|---|---|---|
| ataque | 4 quadros antes (576 eventos, 93 campeões); 89 % antes | 0,13 s antes (1.141 eventos, 109 campeões); 81 % antes |
| crítico | 4,5 antes (84, 42 campeões) | 0,10 s antes (158, 51) |
| magia | 7,5 antes (628, 116); de 20 antes a 3 depois | 0,17 s antes (1.884, 139) |

No ataque, 41 % dos eventos caem a até 0,1 s do pico da mão; ao acaso seriam 14 %. O efeito do golpe é marcado no gesto, com adiantamento: precisa estar aceso quando a mão passa.

Metade dos sistemas não é citada em arquivo de animação nem de feitiço (50,4 % "script"): quem os dispara é o código do jogo. Neles o instante exato **não foi medido**.

**O giro do osso conta (S).** `C_Buffbone_Glb_Layout_Loc` está virado 180° em relação ao corpo nos três campeões olhados (Viego, Garen, Ahri). Sem aplicar o giro, os cortes de Viego, Kayle e Irelia saíam pelas costas; com ele, coincidem com a lâmina.

## 6. Raridade
Contra a skin 0 do mesmo campeão, só sistemas próprios. q corrigido.

| Medida (mediana) | Mítica × base (69 campeões) | Lendária × base (83) |
|---|---|---|
| Sistemas de combate | 27 × 25; q 0,054 | 28 × 27; q 0,13 |
| Camadas por sistema de combate | **7,5 × 5**; ganha em 91 %; +0,82 | **6,75 × 5**; 76 %; +0,53 |
| Sistemas de emote e recall | **10 × 1**; 99 %; +0,97 | **16 × 2**; 96 %; +0,92 |
| Camadas com erosão | 23 × 12 %; 75 % | 21 × 12 %; 72 % |
| Camadas em malha | 26 × 23 %; 67 % | 28 × 22 %; 78 % |
| Duração, raio, valor e contraste | sem diferença | sem diferença |

A skin cara **não é mais clara, maior nem mais longa** no combate: é mais trabalhada. Coerente com a regra de não dar vantagem de leitura. Míticas são um pouco menos saturadas na tela (31 × 33 %, q 0,03).

Suprema (9 skins, 7 campeões), exaltada (5 e 5) e transcendente (6 e 3) têm amostra pequena: nenhum teste passa de q 0,05. As supremas têm 110 sistemas contra 47 e as exaltadas 221 contra 58, sempre para mais; isso vem em parte das formas e níveis.

## 7. Exceções
- 13 % dos sistemas têm uma camada só; 5 % passam de 20. O maior é a R da Cassiopeia skin 38, com 125.
- 1.261 sistemas só aparecem em um nível ou forma da skin (`GearSkinUpgrade`).
- Distorção é rara (1,7 % das camadas), mas aparece em 19 % das áreas, 15 % dos impactos e 15 % das conjurações.
- Só 0,03 % das camadas usam cor acima de 1: o brilho forte vem de somar camadas, não de cor "HDR".
- Raio de milhares de unidades existe (arena do Mordekaiser): por isso as contas usam mediana.
- `importance` está ausente em 73 % das camadas. Entre as que têm, a 1 é menos saturada e menor que a 3: não serve como régua de "o que é importante para quem joga".

## 8. Como usar numa skin
1. Decida o papel e copie a receita dele: tipos de camada, duração, auge.
2. Ponha corpo em alfa e energia em soma. Só soma some em fundo claro.
3. Reserve o branco para o miolo do impacto e a ponta do projétil. Aura fica perto de 54 % no p95.
4. Dispare o efeito do ataque uns 4 quadros antes do `castFrame` (o comum vai de 8 a 1,5).
5. Quer parecer skin cara? Some 2 ou 3 camadas por habilidade e uma erosão, não mais brilho nem mais área.
6. Meça com `./f vfx --medir` e `./f inventario --contra`.

## 9. Limites
**Ficou fora:** chromas; skins que não estão no foco; invocações com BIN próprio (Tibbers, sombra do Zed); efeitos comuns do jogo e de mapa, itens e feitiços de invocador; clipes do grafo próprio de formas; 119 chaves que apontam para sistemas ausentes do WAD.

**Não entra na conta:** bloom, luz, névoa e profundidade do jogo; fresnel e reflexo; textura de material especial (`material`); emissão pulsada por `period`/`timeActive`; erosão por outro canal que não o do mapa.

**Aproximado:** textura lida em 256 pontos do mipmap de 128; cor medida no auge de cada camada; o chão é um só valor médio (26, 31, 21 %), então a mancha de 30 a 35 % no gráfico é ele; no censo as camadas entram lado a lado, não empilhadas; o desenho sorteado é que empilha. Personagem é a textura sem luz: concorda com a tabela `cores`, feita à parte (valor r 0,99, saturação r 0,99, 413 skins).

**Inferido:** papel, laço sem fim (vida do emissor ausente) e mistura ausente. **Nada foi conferido dentro do jogo aberto.** O teste do sinal diz com que frequência um lado ganha, não o porquê.

## 10. Refazer
```
.venv/bin/python -m forja.base.efeitos_censo extrair     # retoma por skin; 2 processos
.venv/bin/python -m forja.base.efeitos_censo tela        # a amostra desenhada
.venv/bin/python -m forja.base.efeitos_censo resumir     # base/dados/vfx_resumo.json
.venv/bin/python -m forja.base.efeitos_censo pranchas    # base/imagens/vfx_*.png
.venv/bin/python testes/teste_vfx.py
```
As pranchas mostram malhas e texturas da Riot: não vão para o repositório público.
