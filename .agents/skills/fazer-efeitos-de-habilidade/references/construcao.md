# Construir um efeito

Abra ao escrever um sistema novo em `04_efeitos.py`.

## Como a Riot constrói (medido em 24 skins de 15 campeões escuros; 10 % / metade / 90 %)
| | camadas | % em soma | texturas | duração s |
|---|---|---|---|---|
| ataque | 1 / 5 / 9 | 0 / 40 / 80 | 2 / 5 / 12 | .3 / .5 / 1.2 |
| Q | 1 / 5 / 11 | 0 / 33 / 83 | 2 / 6 / 15 | .3 / 1.0 / 5 |
| W | 1 / 5 / 15 | 0 / 40 / 80 | 2 / 6 / 16 | .4 / 1.8 / 5 |
| E | 1 / 4 / 9 | 0 / 25 / 67 | 1 / 4 / 12 | .5 / 1.3 / 9 |
| R | 1 / 4 / 11 | 0 / 33 / 100 | 1 / 5 / 14 | .5 / 1.4 / 6 |

O pico de luz cai nos primeiros 10 % da vida (metade dos casos) e o tamanho final chega por volta de 30 %. Uma skin tem 48 a 92 sistemas, 28 a 91 clipes, 4 a 15 mil vértices, 80 a 155 ossos.

**Anatomia de um impacto:** clarão curto (soma) + corpo com forma (alfa) + anel ou rastro em malha com UV que rola + pingos + mancha escura atrás. A camada some por **erosão**: um mapa cinza comido por uma curva.

Números de referência por papel (camadas, duração, auge, valor claro, mistura) em 413 skins: `base/VFX.md`. O efeito preso a osso herda o **giro** dele: o `C_Buffbone_Glb_Layout_Loc` vem virado 180°. O `./f cena` aplica o giro.

## Do zero: `forja/vfx.py`
```python
V, F, U = vfx.em_volta(lambda i, q: vfx.tubo(pontos, [(0, 14), (.7, 9), (1, .4)], 20, 7), 7)   # malha própria; fm.gravar_scb grava
vfx.emissor('Ergue', 'pele.tex', malha='coroa.scb', vida=1, some=(mapa, [(0, 1.05), (.2, 0), (.6, 0), (1, 1.25)], .2), cresce=..., girar=...)
vfx.compor(b, 'Zed_Skin13_W_tar', [emissores], fica=(...))     # troca os emissores; `fica` guarda os que o jogo precisa
```
- `isSingleParticle` com `rate N` solta N de uma vez. `particleLifetime -1` dura para sempre. Quadro deitado: `plano='chao'`. Sem `tam`: 1 em malha, 100 em quadrado.
- O jogo não ilumina: reflexo é pintado. Mesma forma em duas paletas (fria e perigo) sai melhor que `tinta` por cima: vermelho sobre azul vira marrom.

## Ferramentas
```python
campo = fo.trama(h, w, sem, cordoes)      # broto, fio, coroa, jorro, cortina, gota, lobulos, celulas, quadros
fo.vestir(campo, molde, cores)            # mesmo histograma do original: só camada miúda, senão parece a Riot
fo.vestir(..., liso=True)                 # luz: clara no centro. Sem isso, clarão vira bola escura
fo.dado(campo, molde)                     # erosão e multiplicador: valores idênticos, desenho novo
ef.tingir(b, REGRA, sistema); ef.ganho(b, sistema, k, alfa=); ef.trocar_textura(b, {trecho: novo})
fo.ondular(V); fm.mover_scb(origem, destino, V)   # malha de rastro líquida, só para dentro
```
- Folha de quadros (`texDiv`): colunas × linhas; cada quadro com desenho diferente e margem.

## Fontes
Riot: [bastidores das atualizações de VFX](https://www.leagueoflegends.com/en-us/news/dev/dev-behind-the-scenes-of-vfx-updates/) · [guia de estilo de VFX](https://nexus.leagueoflegends.com/en-us/2017/10/dev-leagues-vfx-style-guide/) ([resumo](https://gdad.wiki/wiki/sources/source-lol-vfx-style-guide)) · [Illaoi: modelagem e textura](https://nexus.leagueoflegends.com/en-au/2018/01/battlecast-illaoi-modeling-and-texturing/).
Fora: [VFX Apprentice, 10 dicas](https://www.vfxapprentice.com/blog/10-league-of-legends-vfx-design-tips) · [soma × alfa](https://realtimevfx.com/t/trying-to-grasp-textures-blend-modes-additive-alpha-blended/20914) · [Runeforge, consertar VFX](https://wiki.runeforge.dev/specific-guide/skin-fixes/fix-breaking-vfx). Números: medidos por `inventario --contra` nos arquivos instalados.
