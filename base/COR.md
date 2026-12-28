# Cor das skins da Riot: na textura e na câmera do jogo

**413 de 413 skins medidas, sem falha:** 240 raras do foco (129 lendárias, 91 míticas, 9 ultimate, 6 transcendentes, 5 exaltadas) e a skin padrão dos 173 campeões. Mais 258 formas. Sem chromas, sem épicas. Código em `forja/base/cor.py`; tabelas `cores` e `cores_formas`; faixas em `dados/cor_padroes.json`.

Resposta curta: **a skin rara tem claros mais claros, mais contraste e cor mais viva que a padrão; não troca a receita.** Luz pintada, foco e oclusão não se distinguem dos da padrão. **Cuidado:** a rara é quase sempre mais nova que a padrão; parte da diferença pode ser a Riot ter mudado com os anos. É associação, não efeito da raridade.

```
python -m forja.base.cor extrair [campeão ...]   # mede o que falta; com nome, mede de novo
python -m forja.base.cor agregar                 # refaz cor_padroes.json
python -m forja.base.cor folhas                  # redesenha as folhas de conferência
python -m forja.base.cor comparar skins/NOME     # a nossa contra as faixas
```

## Como se mede

O corpo na pose parada é desenhado na câmera do jogo (56°) com triângulos cheios, profundidade por pixel, alfa recortado e a textura de cada submesh, a 600 px, e reduzido a 150, 75 e 40 px de altura. Submesh escondida pelo BIN fica fora. A paleta da **textura** pesa cada cor pela área visível da malha; a da **tela** sai dos pixels.

L = L\* do CIELAB (0 a 100). C e matiz = OKLCH. ΔE = CIEDE2000 (conferido com os 34 pares de Sharma). S e V = HSV em %.

| Natureza | O quê |
|---|---|
| Extraído | textura e material por submesh, submeshes escondidas, formas, resolução, campos de brilho, cores de nascimento dos emissores |
| Calculado | paleta, contraste, 3 tons, foco por região do corpo, texels por cm, diferença para o chão e para os efeitos |
| **Estimado** | oclusão pintada (exposição por 26 direções), luz pintada (correlação com a normal), cor dos efeitos (nascimento × curva × textura, cada sistema com o mesmo peso), harmonia (moldes de Matsuda com 90 % da cor dentro) |

**Conferência do desenho.** As folhas `imagens/cor_conferencia_*.png` foram abertas antes do lote. Quatro defeitos apareceram e foram corrigidos; o último só foi notado depois do lote, e essas skins foram medidas de novo:

- SKN novos contam o triângulo a partir da submesh (14 skins daqui saíam embaralhadas) e a Janna 67 traz uma paleta de ossos à parte. A correção mora em `formatos.ler_skn` e vale para a ferramenta toda; os 1.220 clipes das 56 malhas atingidas foram medidos de novo.
- Máscaras de canais lidas como pintura (cabelo da Diana 47).
- Shyvana 0 e Skarner 0 em pose de repouso no lugar da parada.
- Seis skins com todas as formas sobrepostas (Tristana 80, Thresh 17, Ashe 17, Senna 56, Morgana 80, Yasuo 54).

Prova automática nas 413: nenhuma toca a borda ou tem furos. Branco puro acima de 1 % em três: Mel 10 (arte) e as fitas de Soraka 15 e 16 (resto técnico: provavelmente o shader as apaga em degradê; ficaram na conta). Nas formas, o preto alto de Miss Fortune 16, Swain e Viego 43 é base escura da própria textura.

## O que vale para quase todas

| Medida na tela | p10 | mediana | p90 |
|---|---|---|---|
| Claridade média (L50) | 18,8 | 30,2 | 50,7 |
| Contraste de L (desvio) | 14,2 | 19,0 | 23,6 |
| Croma média (C50) | 0,023 | 0,047 | 0,083 |
| Croma alta (C90) | 0,064 | 0,111 | 0,159 |
| Tom escuro: L / área | 11,7 / 30 % | 16,6 / 45 % | 25,9 / 58 % |
| Tom médio: L / área | 28,9 / 27 % | 39,1 / 34 % | 50,2 / 42 % |
| Tom claro: L / área | 52,4 / 13 % | 66,3 / 21 % | 76,7 / 33 % |
| Acento (% da área) | 1,5 | 4,7 | 10,1 |
| Área sem cor (neutro, %) | 5 | 27 | 62 |
| Texels por cm | 1,5 | 3,2 | 5,5 |
| Desenho da cabeça (dL dos traços de até 4 cm) | 1,6 | 3,3 | 6,0 |
| Desenho do tronco | 1,3 | 2,9 | 5,6 |
| Desenho do braço | 1,7 | 3,6 | 6,6 |
| Desenho da perna | 1,0 | 2,1 | 4,0 |
| Desenho da arma | 2,1 | 4,9 | 8,8 |
| Luz pintada: L do pé à cabeça | +1,7 | +21,6 | +44,2 |
| ΔE para o chão do Rift | 21,9 | 30,2 | 38,7 |

- **Massa escura, meio, pouco claro:** 45 / 34 / 21 % da área é o esqueleto de valor.
- **A luz vem pintada.** Em 92 % das skins a cabeça é mais clara que o pé; em 99 % o que olha para cima é mais claro; em 94 % o exposto é mais claro que o escondido. A correlação por ponto é fraca (0,20 e 0,23): é tendência, não sombreado fiel.
- **O desenho se mede por parte do corpo.** A média da skin esconde a perna lisa atrás do rosto detalhado. É o número que `construir` usa para avisar "pintura quase sem desenho". Lendária e mítica não desenham mais que a base: a diferença entre elas não passa do acaso em nenhuma parte.
- **O claro mora na cabeça:** é a região mais favorecida em 183 das 413 no corte dos 5 % mais claros, seguida da arma. A cor mais viva se divide entre cabeça e arma.
- **Harmonia:** T (meio círculo de matizes) e V (um leque estreito) somam cerca de dois terços. Umas 60 não cabem em molde nenhum: harmonia não é regra que reprove.

## Da textura para a tela

- A tela é **mais clara em 99 %** das skins (mediana +9 de L) e mais viva em 72 %. A câmera alta vê os topos, que são os lados pintados claros.
- A ordem se mantém: textura e tela têm correlação 0,88 em claridade e 0,91 em croma. A cor muda pouco (ΔE de paleta 4,5).
- **Longe continua legível:** a 40 px sobra 92 % do contraste da textura. Identidade é feita de massa grande, não de detalhe.

## Rara contra a padrão do mesmo campeão

Diferença mediana, um voto por campeão (112 campeões), para que quem tem muitas skins não pese mais:

| Medida | Muda | Sobe em | Acaso (p) |
|---|---|---|---|
| Valor alto (V95) | +11 | 83 % | < 0,001 |
| Claridade média | +4,4 | 69 % | < 0,001 |
| Contraste de L | +1,8 | 69 % | < 0,001 |
| Croma alta (C90) | +0,026 | 74 % | < 0,001 |
| Área sem cor | −11 pontos | 29 % | < 0,001 |
| Contraste entre cores da paleta (ΔE) | +3,7 | 72 % | < 0,001 |
| Contraste miúdo local | +0,9 | 75 % | < 0,001 |
| ΔE para o chão do Rift | +5,0 | 78 % | < 0,001 |
| Texels por cm | +0,4 | 66 % | < 0,001 |
| Croma dos efeitos | +0,021 | 76 % | < 0,001 |
| Luz de cima para baixo, oclusão, foco na cabeça, contraste que resta a 40 px | ≈ 0 | 47 a 57 % | não se distingue |

Por raridade, comparando skin com a sua padrão:

- **Lendária:** L +3,7; V95 +10; C90 +0,031; efeitos 78 % das vezes mais vivos.
- **Mítica:** o salto maior. L +7,7; V95 +13 (em 90 %); área escura −7 pontos; acento +2,5 pontos; mais texels (+1,1 por cm).
- **Ultimate (9), transcendente (6), exaltada (5):** amostra pequena; na cor do corpo quase nada se separa do acaso. A diferença medida está em **forma e efeito**: contra a padrão do campeão, a exaltada tem 2,5 vezes os triângulos e 4 vezes os emissores; a transcendente, 3 e quase 5 vezes. A ultimate tem os mesmos triângulos (várias são antigas) e 1,4 vez os emissores; o que ela traz são as formas.

**Por classe** (só padrões, para não misturar com raridade): suportes são os mais claros e vivos (L 33,5; C 0,054) e assassinos os mais escuros (L 22,5; C 0,035). A diferença **não passa do acaso** (p 0,05 a 0,09 por permutação). Use como inclinação, não como faixa.

## Efeitos

- O efeito é **mais vivo que o corpo em 91 %** das skins e mais saturado em 94 %. Mais claro, só em 60 % (V maior em 75 %): vence pela cor, não pelo branco.
- **Mesma família de matiz:** a até 30° do corpo em 55 %, até 60° em 76 %; oposto em só 4 %. Corpo e efeito seguem juntos também na temperatura (correlação 0,63).
- ΔE típica entre uma cor do efeito e uma do corpo: 31 (p10–p90: 25 a 37). Até a cor mais parecida do corpo: 12,5. O efeito parte da paleta e se afasta em luz e croma.
- Corki 2 não tem emissor próprio com cor e fica sem `vfx_dE`; as outras 412 têm.

## Contra o cenário

Chão medido nas texturas dos mapas, sem a luz assada: Rift L 25, ARAM L 33, Bilgewater L 16.

- 71 % das skins são mais claras que o chão do Rift, mas 36 % ficam a menos de 5 de L dele. A separação vem do **contorno**: 65 % da borda difere mais de 10 de L do chão, e a rara melhora isso.
- No ARAM só 39 % são mais claras que o chão: a leitura lá é de figura escura em chão claro.

## O que muda entre as formas

258 formas em 132 skins; 48 são iguais ao corpo inicial na cor (o que muda é brilho, peça mínima ou efeito). Entre as que mudam:

| Raridade | Formas que mudam | ΔE da paleta | Mudança de L | Giro de matiz |
|---|---|---|---|---|
| padrão | 37 | 5,0 | 3,5 | 11° |
| lendária | 80 | 5,2 | 3,7 | 11° |
| mítica | 46 | 4,8 | 4,6 | 14° |
| **ultimate** | 26 | **9,5** | **14** | **63°** |
| exaltada | 15 | 7,4 | 4,2 | 11° |
| transcendente | 6 | 3,4 | 3,2 | 1° |

- **Ultimate troca de identidade cromática.** Lux 7 vai de L 72 a 13 (`nivel6`, vermelho quase preto) e gira 172° (`nivel5`, azul de gelo); Udyr 3 gira 168° no tigre desperto; DJ Sona perde 19 de L no segundo gênero.
- **Exaltada troca a peça, guarda a pessoa:** nas espadas do Viego 43 a paleta muda ΔE 8 a 12, com o corpo igual.
- **Transcendente evolui dentro da paleta:** Ahri 86 escurece 5 e 8 de L sem mudar de matiz; Kai'Sa 71 fica em ΔE 2.
- **Padrão que se transforma também muda valor:** Gnar grande −19 de L, puma da Nidalee +14, dragão da Shyvana −7.

## Contra o que foi publicado

`pesquisa/COR_E_ARTE.md` leu, em diagramas da Riot, personagem com valor de 5 a 58 % e saturação de 6 a 73 %.

- **Serve para a massa, não para o pico.** O V mediano fica até 58 % em 85 % das skins e a saturação mediana até 73 % em 99 %. Já os 5 % mais claros passam de 58 % em **94 %** das skins (mediana 82 %). O alerta certo é "área grande acima da faixa", não "algum pixel".
- **Confirma:** efeito mais saturado que personagem; efeito análogo ao modelo; acento pequeno; gradiente de cima para baixo, que era relato da comunidade.
- **Confirma em parte:** "efeito mais claro que o personagem" vale em 60 %, não sempre.

## Usar na nossa skin

`comparar(proj)` devolve por medida `valor`, `percentil`, `faixa` (p10–p90), `desvio` (0 dentro; fora, quantas larguras da faixa passou) e `contra_base`. Exemplo de leitura, numa skin escura de teste: 118 de 165 medidas na faixa; fora dela, textura densa demais (9,5 texels por cm), paleta quase só fria (96 %) e **efeitos próximos demais da cor do corpo** (ΔE 22, percentil 3). As duas primeiras podem ser escolha de tema; a terceira merece olhar.

Estar na faixa não quer dizer bom (`PERCEPCAO.md`): ela diz se a Riot faz assim.

## Limites

- **Não há luz nem shader do jogo.** 225 das 413 têm material com fresnel, emissivo, rolagem, matcap ou animação, e nenhuma dessas camadas foi simulada. São 43 das 173 padrões e 182 das 240 raras: **a rara aparece no jogo mais viva do que aqui**, e a diferença para a padrão está subestimada. O `selfIllumination` foi só registrado.
- Em 39 skins alguma peça tira a cor só do shader. A área sai da conta e fica em `sem_textura`; passa de 10 % em 13 (Jax 42, 24 %, é a maior).
- Uma pose só, um quadro só. Anivia 5 usa a de repouso, porque o clipe parado estica a malha além do aceitável.
- As formas `condicaoN` são estados que o BIN prevê; não conferimos em partida quando cada um aparece.
- O chão é a textura, sem a luz do mapa. A cor dos efeitos não considera quanto cada um dura nem quanto ocupa a tela.
- São muitas medidas testadas juntas: confie nas de p < 0,001 e trate o resto como indício.
