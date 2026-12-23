# Trocas de clipe e viradas

Abra para "vira duro", salto entre clipes, saída de magia. Tempos e proporções da Riot: `base/TRANSICOES.md` e `base/VIRADAS.md`. O que o motor faz sozinho: `base/MOTOR.md`.

## Transições
`X_to_run` começa no meio de X e acaba em `run`. Mudou X ou `run`, mudou a emenda. Ache o quadro comparando poses da RIOT
(`proximidade`) e encoste na pose nova do mesmo quadro (`pose_final`). Depois `grafo.emendas` troca mistura seca (0 s) por .12 s onde ainda há salto,
e garante .20 s entre idle e corridas.

Saída que é ação nova (Q, E e passiva para a corrida): escreva o fim do golpe e deixe `correndo` trazer a corrida por cima, na fase em que a Riot terminava. Os tentáculos encostam junto (`tecido.puxar`), ou a ponta salta 1,4 m.
- Emenda sem perder velocidade: ponha a mesma chave um pouco depois do fim de um clipe (q=29 num de 26 quadros) e um pouco antes do começo do outro (q=-4).

## Virar suave
Quem gira o modelo é o motor, quase de estalo. Sem ajuda, o campeão "vira duro". São três peças:
1. **Clipe `Turn`** (`forja/virada.py`): paramétrico (−180/−90/0/90/180) numa trilha ADITIVA (`mBlendMode` 2). O motor toca sozinho ao virar e interpola os vizinhos: 15° toca 1/6 do de 90°.
   O `.anm` guarda só a diferença (T=0, R=identidade, S=1 em quem não mexe). Valor negativo = curva para a ESQUERDA dele; a soma é `osso @ diferença`.
   `./f estudo viradas NOME` compara a nossa em 15, 30, 45, 60, 90, 135 e 180°. A forma: **os pés já saem no rumo novo**; peito, raiz, meio e ponta do apêndice ficam cada vez mais para trás. O tronco **não** deita para dentro da curva (`base/VIRADAS.md`); quer esse estilo, peça pouco: `inclina=6`;
   o atraso nasce logo e some em cerca de meio segundo; 180° atrasa só um pouco mais que 90°. Os números usados pelo código estão em `virada.MEDIDO` e `virada.FORMA`.
   `virada.criar(P, b, E, raiz='Root', corpo=[('RootUpper', .28), ('Spine1', .22), ...], cabeca=[('Neck', .45), ('Head', .55)], pendentes=[[ossos da raiz à ponta], {'ossos': [...], 'ponta': 75}])`,
   depois das emendas. Sem `corpo`, o corpo inteiro gira como um bloco: é o "vira duro". Ver: `./f folha NOME run@-90:3,4,6,8,12 --vistas jogo` (o modelo vira no quadro 4; `run@45`, `run@180`...).
2. `grafo.seguir_caminho` em tudo que pende (ver `animar-tentaculo-pano-asa-cabelo`). 3. Mistura entre corridas (`grafo.emendas`).

## Troca de clipe: o que é seu e o que é do motor (`./f estudo sistema`, `transicoes`)
O arquivo guarda só o TEMPO da mistura (`mBlendDataTable`); a curva, o peso por quadro e a fase são do motor. Par fora da tabela vale **0,2 s**, não corte seco (`base/MOTOR.md`). A Riot resolve muito com **clipe de passagem**
(quanto, por tipo de troca: `base/TRANSICOES.md`). Como inertialization não existe no arquivo, asse o efeito no clipe: ele começa na pose de onde se sai e a DIFERENÇA some.
- **Passagem acaba no quadro 0 da corrida, na fase certa:** `animacao.entrar_no_ciclo(T, R, S, ciclo, q0, q1, pernas)`. As pernas trocam em 5 quadros, o tronco no resto. Tentáculo junto: `tecido.puxar`.
- **Começa no quadro central do golpe, não no fim:** o jogador sai em qualquer quadro depois da batida; escolha o que dá o menor salto quadrático médio (compare a orientação dos ossos do tronco, braços e pernas entre os quadros) e deixe o golpe
  continuar por baixo ~10 quadros (`animacao.fundir`). O pior salto caiu de 61° para 29° num quadro (mediana da Riot: 31°).
- **Corrida → corrida:** `entre_ciclos(a, b, n)`, as duas passadas andando na mesma fase. **Parar:** freada escrita (crava, o corpo passa por cima do pé, volta além, assenta) sobre a passada que ainda termina.
- **Ver a troca:** `./f video NOME --emenda idle1:0-20 run_in run:0-40 run@90:0-27 idle_enter --vistas jogo` toca um clipe depois do outro com o tempo de mistura do grafo (peso linear: a curva do motor não está em arquivo). `--lento 3` dá câmera lenta.
- Mistura não conserta: vira papa. Só suba o tempo onde a troca é seca e salta.

## Duas matrizes no meio do caminho
Use `esqueleto.misturar`. Somar matrizes passa por escala zero: a peça estala por um quadro e os ossos filhos herdam o erro.
