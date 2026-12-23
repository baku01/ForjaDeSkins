# Asas

**Desenho.** Asa genérica = contorno simétrico e gradiente liso. Dê identidade: contorno irregular tirado do tema (pétala, vitral, membrana
rasgada), nervuras que nascem de UM ponto, recorte na borda, dois pares com formas diferentes. Contorno em função do ângulo (raio por
ângulo) facilita checar colisão.

**Volume.** Membrana curva, nunca plano: arqueie para trás com a distância. `malha.lamina` dá espessura.

**Ossos.** Raiz no tronco (Spine3), depois superior, inferior e ponta inferior de cada lado. Suavize a orientação da raiz (σ ≈ 2
quadros): asa que copia cada tremor do peito parece de papel.

**Batida.**
```python
g1 = tc.bater(n, batidas, abre=8, amplitude=15)                 # superior
g2 = tc.bater(n, batidas, abre=6, amplitude=11, atraso=.13)     # inferior
g3 = tc.bater(n, batidas, abre=0, amplitude=11, atraso=.30)     # ponta
```
O atraso entre segmentos é o que dá vida. Batidas: ~1 a cada 50 quadros parado, 16 correndo, 8 na corrida mais rápida, sempre
inteiras por ciclo. Parada: abre 3, amplitude 11. Rápida: abre 24, amplitude 7 (quase planando).

**Virada.** Some −2 a −3° por rad/s de giro do tronco, mais na ponta. Em jogo: `seguir_caminho` do 2º osso em diante (Bel'Veth).

**Cabelo × asa.** Meça quanto o cabelo deformado passa da membrana e abra a asa o suficiente, com janela de ±3 quadros. Não esmague o cabelo.
- **Peças das costas não giram coladas no peito.** Seguem ~35 % da torção e ~45 % da inclinação.
