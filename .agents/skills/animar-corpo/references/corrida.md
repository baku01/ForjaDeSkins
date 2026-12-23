# Corrida e andar

Abra para "todo duro", "nada suave", "deslizando", "mãos para trás".

> Números desta página vieram de réguas antigas (`./f ritmo --contra`, `./f estudo`, `./f qualidade`). Servem de pista. O valor atual está em `base/` (índice em `base/README.md`); se discordar, vale a base.

## Corrida com batida e com vontade
- **Batida:** `contraste` em `./f tela --medir` (pico ÷ mediana). Riot 1,5 a 1,8; abaixo de 1,4 a pessoa lê "deslizando". Consiga com a troca rápida, **nunca** segurando a mesma pose: rejeitado ("todo duro").
- **Costas de lado (o que a pessoa chama de "suave"):** `./f tela NOME run --medir` dá inclinação, arco, velocidade e aceleração do tronco. Campeões da altura do Zed variam 1 a 16° por volta (Zed 10) a até ~93°/s. O tronco
  MANTÉM a inclinação e respira: uma curva só, uma vez por passo. `giro[0]` e `coluna[0]` ficam CONSTANTES nas poses da corrida; quem balança é uma função única, aplicada em `c.depois(...)`. Poses + frase + onda somadas deram 59° a 346°/s, uma reverência por passo.
  Antes de mexer, ponha de lado (rumo 90, câmera baixa) com 4 campeões da mesma altura: medidas de amplitude por osso não mostravam o defeito.
- **Braço, perna e pé (`./f arcos NOME [clipes] --versao PASTA`):** quanto cada parte varre, a que velocidade e com que tranco, contra todos os campeões na mesma categoria. Mostra só o que está fora. O que ele achou:
  - joelho que NUNCA estica (52 a 60°; Riot 7 a 15) em todos os clipes: lê como "sentado". Remédio: `perna(macio=(.93, .06))`, `Cena.ergue`;
  - tronco que faz reverência no golpe (97°; Zed 42, Viego 43, Sett 28): `dosar(k, ate)` depois de `exagerar`;
  - braço da corrida é um pêndulo só, pendurado no ombro e descontada a inclinação do tronco: a mão fecha para o centro e sobe à frente, abre e quase estica atrás; vai de −7 a +19 % da altura, em arco de 45 a 91°. Compare com campeões de braço LIVRE (Sett, Sylas, Ryze, Yorick), não com quem segura arma;
  - calcanhar chicoteia até ~106° depois que o pé sai do chão; parar em 70° é pé de prancha.
- **Desenhou uma coisa e saiu outra?** Meça a mão antes e depois de `desencostar`: na corrida a anticolisão jogava a mão 88 cm por causa de 3 cm de contato. Dê espaço no desenho e limite o acerto (`maximo`).
- **Cotovelo:** alvo da mão DENTRO do alcance. O aviso `'R_Hand': '127% ... (48% do tempo)'` na construção quer dizer braço de vareta: dobrava 10°, a Riot 27°. Recolha junto às costelas ao passar, estenda só no fim, `arrasto` 1 a 1,5.
- **Lombo e ombro:** a coluna dobra a partir da BASE e a onda sobe (lombo 34° na Riot; com tudo no peito ele lê duro). Ombro acima de ~70° por passo lê como braço jogado: encolha o arco e alise.
- **Vontade:** escreva o que ele quer em CADA passo. Quatro passos (o clipe original repetido) deixam procurar, procurar, abrir os braços e rosnar, rasgar. Dois passos espelhados são uma esteira.
- **Rejeitado pela pessoa:** mãos para trás ("ninja"), cabeça congelada, rosto neutro na corrida.
- **A câmera olha de cima (56°):** gesto para cima quase some, gesto para os lados e à frente aparece. Escreva a silhueta no plano do chão.
- **Corrida:** contato, queda, passagem, voo, e a mesma coisa espelhada. Quadril baixa logo após o contato e gira contra o peito.
- Corrida regular demais (`contraste` baixo): ponha as chaves em tempos desiguais: cai no apoio em 2 quadros, troca de lado depressa, paira no alto.
