# Cor e direção de arte no League of Legends (T05)

Pesquisa feita em 2026-12-23. Fontes em `fontes_cor.json`. **[documentado]** = publicado pela Riot (ou, onde indicado, pela
Valve ou pelo autor do método); **[comunidade]** = relato de terceiros; **[suposição]** = dedução nossa.

## 1. Limite do que existe

A Riot **não publicou um guia numérico de textura de personagem**. O documento com mais substância é o *VFX Style Guide*
(disciplina de VFX, 2017, 37 páginas), que é sobre **efeitos**. Ele compara quatro camadas em faixas **desenhadas**, sem
números escritos. O que segue como número foi lido do desenho por nós.

## 2. Faixas por camada

Fonte: VFX Style Guide, diagramas de valor e de saturação (slides 13 e 19). **Medição nossa** pela posição das linhas na
página renderizada (margem de ±1 a 2 pontos). São orientação visual da Riot, não limite técnico.

| Camada | Valor (claro/escuro) | Saturação |
|---|---|---|
| Interface | ~92–100% | ~93–100% |
| Efeitos (VFX) | ~2–94% | ~4–94% |
| Personagem | ~5–58% | ~6–73% |
| Cenário | ~9–45% | ~10–45% |

Leitura: o cenário é a faixa mais estreita e apagada; o personagem vai além dele nos dois sentidos; o efeito vai mais
claro e mais saturado que o personagem; a interface ocupa o topo, reservado.

O slide 14 mostra amostras de cinza sobre uma cena ilustrativa (três tons por camada, pixels lidos por nós): cenário
39/28/14%, personagem 78/29/16%, efeito 91/69/33%, interface 91/80/61%. **Divergem do diagrama** (o personagem chega a 78%),
portanto servem só como ordem relativa, não como teto.

Regra escrita [documentado]: evitar valor e saturação em 0% e 100%; o efeito tem faixa mais alta e mais larga que o modelo.

## 3. Foco, hierarquia e leitura [documentado]

**Do guia de efeitos**
- Metas: clareza de jogo, pouco ruído, tema do campeão, surpresa e encanto.
- Elemento **primário**: grande faixa de valor, silhueta limpa, forma forte, contraste de valor e saturação, opacidade
  alta, movimento intenso. **Secundário**: valor mais baixo, difuso, forma simples, pequeno, pouca opacidade, sutil.
- Escala de importância, crescendo em tamanho, saturação, opacidade e valor: partícula de idle → ataque básico → defensiva
  → magia de dano → game changer → ultimate.
- Área de efeito e hitbox precisas no nível do chão.
- Cores análogas de preferência; se complementares, uma precisa ser secundária.
- Formas pintadas à mão, misturando macio e duro, sem foto, com borrão de movimento; tempo em antecipação, corpo e
  dissipação; a saída perde valor, saturação e opacidade e não se demora.
- Há paletas por tema (vazio, veneno, cura, gelo, pólvora, arcano, ilhas das sombras, natureza, celeste, vento, hextech,
  água e outras). As cores são imagens (por volta dos slides 22–26): olhar antes de afirmar matizes.

**Do Clarity in League (2021) e Ask Riot**
- **Silhueta** é o que mais faz reconhecer; a característica primária não muda entre skins; secundárias têm folga.
- A silhueta deve mostrar a fonte do poder, o porte e a direção.
- A skin precisa ser ao menos tão legível quanto a base; chromas passam pela mesma régua; conferir em todos os mapas.
- A atenção que um efeito pede é proporcional a dano, controle, chance de desviar e impacto.
- Harmonias citadas: complementar, análoga, triádica, terciária. Sem regra numérica.

**Dos vídeos So You Wanna Make Games**
- Personagem (ep. 3): proxy cedo para proporção e silhueta, visto no jogo; reduzir a poucos elementos icônicos (Garen:
  espada, ombreiras, cachecol); **mais detalhe e contraste só onde o olho deve ir**; pintura à mão ou shader por cima de
  bakes.
- Efeitos (ep. 7): leituras primária, secundária e terciária; cor análoga à do modelo (parede do Yasuo azul-clara, Janna
  rosa); contenção.

**Outros**
- Updates de VFX: primeiro hitbox exata, depois legibilidade, com menos textura de ruído fino.
- Fiddlesticks: vermelho e preto como assinatura, repetidos nos efeitos.

## 4. Material e luz pintada

- [documentado] Cada malha é skinada (1 a 4 ossos por vértice); o contorno escuro é posto pelo motor (Sobel sobre
  profundidade); shaders de personagem fazem fresnel, emissivo e reflexo.
- [comunidade] A textura final é pintada à mão, usando AO e gradientes assados do modelo alto como guia; os modelos têm
  oclusão e gradiente **de cima para baixo**. Implicação: a luz já vem na pintura; cor chapada destoa.
- [documentado, Valve, **outro jogo**] Team Fortress 2: pés mais escuros e peito mais claro, maior contraste no peito,
  sombra que puxa para o frio sem cair no preto, saturação que sobe na passagem luz–sombra, luz de contorno.
- [documentado, Valve] O guia de Dota 2 trata de silhueta, gradiente e padrão de valor, cor e saturação, áreas de descanso
  e direção. Só lemos o índice num artigo; o guia não abriu.

## 5. Método para medir

- **OKLab / OKLCH** (Ottosson, 2020; no CSS Color 4): sRGB linear → matriz M1 → raiz cúbica → matriz M2. `L` = claridade,
  `C` = croma, `h` = matiz. Melhor que HSV para comparar claridade entre matizes.
- **CIEDE2000** (Sharma, Wu, Dalal): diferença perceptual entre duas cores; o artigo traz armadilhas de implementação,
  descontinuidades e tabela de teste que deve ser usada como prova.
- **Contraste WCAG** `(L1 + 0,05) / (L2 + 0,05)`: 3:1 é o mínimo de acessibilidade para gráficos vizinhos. **Não é regra de
  jogo**; serve como indicador de separação do fundo.
- **Texel density**: resolução ÷ tamanho no mundo; manter consistente; câmera alta e distante pede menos. A Riot não
  publica o alvo.
- Atenção: o "valor" e a "saturação" dos diagramas da Riot não dizem o espaço de cor. Tratá-los como HSV/HSB é
  [suposição]; reportar os dois (HSV e OKLab) evita conclusão falsa.

## 6. O que medir nos arquivos (implicações)

Todas as metas abaixo são [suposição] até calibradas contra campeões da Riot; a régua é o original, não o guia.

1. **Valor na câmera do jogo**: percentis 2, 50 e 98 do personagem renderizado, sem fundo. Alerta se grande área passa de
   ~60% ou desce abaixo de ~5%, comparando com a base e outros campeões.
2. **Saturação**: idem, alerta se grande área passa de ~75%.
3. **Separação do cenário**: diferença de `L` e ΔE2000 entre a silhueta e o anel de chão ao redor, em cada mapa disponível.
4. **Gradiente vertical**: `L` médio por altura (pés → cabeça); deve subir ou ao menos não inverter em relação à base.
5. **Foco**: contraste local e densidade de borda em cabeça, peito e arma contra pernas e costas.
6. **Ruído**: energia de alta frequência na textura reduzida ao tamanho visto em jogo; área de descanso deve existir.
7. **Paleta**: matizes dominantes em OKLCH; número de famílias; acento pequeno e mais cromático; efeito análogo ao modelo.
8. **Hierarquia dos efeitos**: valor, croma, área e opacidade de idle < ataque básico < magias < ultimate; nenhum idle
   acima do básico. Área visível do efeito de chão igual à hitbox.
9. **Silhueta**: comparar máscara da skin com a da base nas poses de idle e corrida; o elemento primário precisa continuar.
10. **Contra 170 campeões** (`./f tela --medir`, `./f estilo`): reportar a posição da skin na distribuição em vez de um sim
    ou não.

## 7. Ordem de revisão sugerida

[suposição] Uma ordem que segue a hierarquia das fontes, para não ajustar matiz antes de resolver leitura:

1. **Silhueta** na câmera do jogo, preenchida de preto: reconhece o campeão e para onde olha? (Clarity)
2. **Valor** em cinza: as grandes massas se separam entre si e do chão? Há um foco só? (guia de VFX, TF2)
3. **Saturação**: o ponto mais cromático está no foco, e sobra área de descanso? (Dota 2, pelo índice)
4. **Matiz**: uma família dominante, uma de apoio e um acento; efeitos análogos ao modelo. (guia de VFX, ep. 7)
5. **Detalhe**: o que some na escala do jogo pode ser simplificado sem perda. (ep. 3, updates de VFX)
6. **Movimento e efeito juntos**: conferir com os efeitos ligados, porque eles cobrem o personagem.

Cada passo tem medida na seção 6; a imagem continua mandando, porque nenhuma dessas medidas vê desenho ruim.

## 8. Não publicado ou não aberto

- Sem publicação encontrada: faixas numéricas escritas; guia de textura de personagem; texel density da Riot; regras de
  harmonia além de análoga e complementar; valores por mapa.
- Não abertos (`aberto: false`): PDF no endereço original da Riot (hoje redireciona; usamos cópia idêntica em dois
  hospedeiros); guia de personagem do Dota 2.
- A cópia do guia não vem do site da Riot; o post oficial que a anunciou foi lido pelo Internet Archive.
