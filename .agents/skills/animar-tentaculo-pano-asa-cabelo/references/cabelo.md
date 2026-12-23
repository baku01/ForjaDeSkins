# Cabelo

Cabelo é tecido em cadeias, com três diferenças: tem forma própria (penteado), quase não tem peso e nunca pode entrar no rosto.

- **Guarde a pose da Riot como alvo** e simule em volta dela. Zerar e simular do repouso perde o desenho do penteado.
- `CABELO`: mola (95, 17), freio (13, 4.8), peso 0 (a pose já tem gravidade).
- 3 a 5 ossos por mecha. Mechas vizinhas com fases diferentes; iguais parecem uma tábua.
- Franja, topo e tiara: rígidos no osso da cabeça. Só o comprimento balança.
- Raiz: se a mecha nasce dentro das costas, empurre a RAIZ para fora no referencial do tronco e espalhe a correção
  pela mecha (1, .85, .5, .2, .1). Empurrar só a ponta dobra o cabelo.
- Colisão: superfície das costas em função da altura (y mínimo por osso), mais cápsulas nos braços. Limite também para fora, ou a
  mecha voa na horizontal na corrida.
- Giro: acompanhe 95 % na raiz e ~78 % na ponta.
- Teto de volume: mais que o cabelo original em jogo vira mancha. Confira em `--vistas jogo`.
- Física ao virar: `seguir_caminho`, maximo 90 (Seraphine, Zoe).

O que foi preso NO cabelo (asa, laço grande) treme com ele. Prenda no tronco e só aproxime do cabelo.
