# Golpe, magia e pose que fica

Abra quando disserem "rápido demais", "não vejo a garra", "demora a sair", "sem força", "pequeno".

**Duas queixas opostas, a mesma conta.** Meça em quantos quadros o original segura a pose E em quantos ele a desfaz. Curta demais: "nem consigo ver". Longa demais: "permanece muito" (uma lâmina ficou 20 quadros; no original, 5).

## Rápido demais ou parado demais
A batida é fixa (o servidor manda), o resto não. Se a mão corre metros em 3 quadros e depois congela 20, o golpe "pisca". `Cena.ritmar((4.2, 2.4), (7.8, 8), (13, 16.5), ...)` leva
o que estava no quadro da esquerda para o da direita (poses, pés e impactos juntos): comece antes, deixe o arco passar da batida e gaste a sobra na volta. Meça a velocidade por quadro contra a Riot.
Na corrida, pé ou pata no chão anda para trás na velocidade do chão (curso = metros por volta x fração de apoio): outro valor patina.

## A pose do golpe FICA
"Tão rápido que nem consigo ver" quase nunca é a varrida (67 a 133 ms; Riot 67). Falta a parada: 67 ms contra 183 da Riot (p75: 483), 400 do Zed e 1000 do Azir afogado da comunidade.
`c.congelar(q, ate)` depois de `ritmar`. E a pose parada precisa ser LEGÍVEL: mão ou garra de perfil vira um toco; dobre o pulso e abra a palma para a câmera, só nos quadros da pose. O efeito do golpe tem de sumir antes da pose.
Quem ataca e já corre leva a pose nas pernas novas: os braços só soltam depois do quadro 9.

## O golpe parece pequeno
Caso real, o E do Zed: a lâmina abria tanto quanto a da Riot, só que nos quadros 4 e 5. Do 0 ao 2 ela cobria o corpo, e o golpe ocupava de 1/6 a 2/3 da tela que o original ocupa. A média do clipe saía igual e nada acusava. Hoje `construir` diz `golpe menor`.
- **Dano no instante do golpe pede abertura no quadro 0.** O grafo mistura de 0,12 a 0,2 s com o clipe anterior e apaga os primeiros quadros: guardar o melhor para o quadro 4 é não mostrar. Segure aberto até passar do meio.
- **Meça a ponta contra o raio da habilidade.** O BIN do campeão no jogo dá `castRadius` em unidades. No modelo são metros: raio ÷ 100 ÷ `skinScale`. Entre 85 e 100 % do raio o desenho diz a verdade de quem é atingido.
- **Arma presa a osso emprestado gira junto com o membro.** Dar só a posição deixa o giro do clipe antigo: ela rodava 200 graus em volta do punho.
- **Golpe que se usa andando sai do chão**, como o da Riot: de pé no chão, o pé arrasta. Suba, gire no ar e caia aberto, com o peito de frente.

## Estude o golpe da Riot antes
**Estude um golpe da Riot antes** (`folha ... --original --vistas jogo` com 15 quadros). Padrão encontrado: o quadro 0 já é a antecipação;
o corpo gira 80 a 120°; a pancada leva 2 a 3 quadros; a pose final é extrema e dura uns 15 a 20; a volta é lenta.
- Golpe de arremesso: a Riot mexe só os braços até soltar e lança o corpo inteiro DEPOIS (8 a 11). Corpo que acelera antes e para na soltura dá `batida` 0,25.
- **Clipe que vira** (Q para trás, giro do E): pose de frente, e gire tudo no fim com `c.depois(...)` e `a.rumo()`.
- **Meça:** `tecido.tranco` do corpo. Parado deve empatar com a Riot; golpe com metade da aceleração dela parece mole.

## Arma que aparece só no golpe
Copie o tempo da Riot: a do Zed abre nos quadros 1 a 5 do braço que bate e fecha no meio da volta. Brota na antecipação, passa ~15 % do tamanho, assenta, as pontas atrasam.
**Cuidado:** a Riot encolhe o osso da MÃO (escala .01) onde a arma a cobre, e esconde a submesh em alguns clipes. Tirou a arma, devolva a mão:
escala 1 em `L_Hand`/`R_Hand` e `grafo.nunca_esconder(b, 'Hands_Mat')`. Sem isso o personagem fica de braço amputado.
