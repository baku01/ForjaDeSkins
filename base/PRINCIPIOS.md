# Os 12 princípios, em número

Como cada princípio aparece nos arquivos da Riot, com a medida que o enxerga. 28.133 animações distintas, todas medidas; cada campeão pesa 1 (mediana dos clipes dele).
Os três números são o 10º, o 50º e o 90º entre os campeões. **Não são metas de qualidade**: dizem o que é comum, não o que é bom. Medidas **calculadas** a partir das poses; o nome entre crases é a coluna em `dados/dicionario.json`.
A base científica de cada princípio está em `pesquisa/CIENCIA.md`.

| Princípio | Como se vê no arquivo | Riot | O que descobrimos |
|---|---|---|---|
| **Antecipação** | quanto a mão recua antes do golpe, em % da altura (`antecipa`), e do começo do recuo ao começo do golpe (`antecipa_ms`) | ataque 0 – 14 – 44 %, 0 – 167 – 267 ms; magia 0 – 5 – 22 %, 0 – 100 – 229 ms | cinco quadros de preparo no ataque do meio, até oito. Um em cada dez campeões quase não recua: ataca saindo do parado |
| **Encenação** | tamanho e mudança da silhueta (`abertura`, `abertura_varia`) | no ataque a área da silhueta muda 0,12 – 0,34 – 0,61 altura² | muda seis vezes mais no ataque do que no parado (0,06) |
| **Pose a pose** | chaves mal distribuídas no tempo (`chaves_desigual`) | ataque 0,63 – 0,99 – 1,28; corrida 0,34 – 0,46 – 0,66 | ataque e emote são feitos de poses com intervalos desiguais; a corrida é regular |
| **Acompanhamento** | quanto a mão passa do ponto em que vai parar (`passa`) e quanto o corpo leva para assentar (`assenta_ms`) | ataque 2 – 14 – 40 % da altura; assenta em 217 – 867 – 1770 ms | o golpe dura 167 ms; assentar leva cinco vezes isso |
| **Ação sobreposta** | atraso médio entre as partes (`sobreposicao`) | corrida 66 – 146 – 226 ms; ataque 15 – 35 – 92 | no ataque as partes chegam quase juntas (um quadro); na corrida há de dois a sete quadros de atraso |
| **Entrada e saída suaves** | momento do pico dentro de cada gesto (`entra_suave`; 0,5 = simétrico) e quão pontudo ele é (`forma_vel`) | 0,43 – 0,51 – 0,58; pico ÷ média 1,9 – 2,2 – 3,0 no ataque | gesto humano de ponto a ponto dá 1,88; a Riot faz o ataque mais pontudo, a corrida menos (1,73) |
| **Arcos** | caminho ÷ distância de cada gesto (`arco_corda`; 1 = reta) | parado 1,06 – 1,28 – 1,77; ataque 1,44 – 1,95 – 2,49 | o ataque quase dobra o caminho reto |
| **Ação secundária** | partes soltas com movimento próprio (`cadeias.propria`) | cabelo 0,41, pano 0,42, cauda 0,46 na corrida | ver `SECUNDARIOS.md` |
| **Tempo** | hora da batida (`bate_ms`), duração do golpe (`golpe_ms`) e contraste rápido × parado (`contraste`) | bate em 200 – 300 – 400 ms; dura 126 – 167 – 200 ms; contraste 0,26 – 0,45 – 0,62 no ataque, 0,17 na corrida | o golpe em si são quatro a seis quadros. O contraste é a medida que mais separa ataque de corrida |
| **Exagero** | aceleração, giro do tronco, deformação | no ataque o peito gira 39 – 129 – 198° e a mão chega a 6,8 alturas por segundo | ver `DEFORMACAO.md` |
| **Desenho sólido** | volume do tronco no quadro mais esticado (`tronco_volume`), centro de massa sobre o apoio (`cm_fora_apoio`) | no ataque, 1,00 – 1,03 – 1,20 vez o normal | a Riot **não** preserva volume: o tronco estica sem afinar (`DEFORMACAO.md`) |
| **Apelo** | nada | sem medida | é julgamento. Não inventamos número para isso; ver `PERCEPCAO.md` |

Quase todos num golpe só, Poppy `Attack2` (`./f base ver 900c0163e9f0f9a7 0,3,6,9,11,13,14,16,20`): agacha (100 ms), recua o martelo no alto (300 a 367 ms), bate em 467 ms; no golpe o martelo **estica e cresce**, o corpo desaba e o cabelo chega depois.

Para ver os quadros: `./f base ver poppy Attack2:0,3,9,14,16,20 --vistas jogo,lado`.

## O que contraria a receita de livro

1. **A pausa vem depois do golpe, não antes.** Antes dele (`segura_ms`) é zero na mediana de ataque, crítico e magia; só 18 % dos ataques e 15 % das magias seguram 0,1 s ou mais. Depois dele (`segura_depois_ms`), metade dos campeões fica quase imóvel por 0,1 s ou mais no ataque e um quarto por mais de meio segundo, para então voltar a se mover. Na magia quase não há pausa de nenhum lado. *(A auditoria, com conta própria em 56 campeões, achou 0,3 s: o tamanho depende de como se corta; o lado, não.)*
2. **"Bacia primeiro, depois peito, depois mão" é tendência, não regra.** A ordem média (`ordem`) fica em 0,33 numa escala de −1 a 1, e um campeão em cada dez faz o contrário. No ataque a bacia sai só 2 ms antes do peito, e a mão, 20 ms depois.
3. **Bacia e ombro giram em sentido oposto só na corrida** (−0,51). No ataque giram juntos (0,93): o corpo entra inteiro no golpe, e a torção (75°) vem de o peito girar mais, não de girar ao contrário.
4. **A cabeça não chega antes.** `cabeca_antes_ms` fica em torno de zero em todas as categorias. O teste próprio está em `OLHAR.md`.

## Como usar numa skin nossa

1. Rode `./f base relatorio SKIN --contra riot:SKIN` e procure a medida que está **longe do original**, não a que está fora da faixa geral. Quem joga compara com o campeão que conhece, não com 173.
2. Ataque do meio da Riot, a 30 quadros por segundo: cinco quadros de recuo, golpe de cinco quadros, batida no nono (entre o sexto e o décimo segundo). Aumentar o recuo sem aumentar o tempo deixa o golpe mais forte; aumentar o tempo atrasa a resposta. *("Mais forte" e "atrasa" são regra de ofício, não medida nossa.)*
3. Se "falta fluidez", olhe primeiro a sobreposição na corrida (dois a sete quadros entre as partes) e o acompanhamento depois do golpe. Depois do golpe é onde o clipe de ataque gasta mais tempo.
4. Se "está duro" e os números estão na faixa, os números não resolvem: abra `./f tela` e `./f dorso` e julgue a pose.

## Limites

- "Gesto" é um trecho entre duas paradas de uma ponta do corpo. Um clipe pode não ter nenhum, e fica sem a medida.
- O golpe é o trecho em volta do pico em que a mão anda no rumo dele a mais de 15 % da velocidade máxima. Golpe em dois tempos conta só o mais rápido.
- A antecipação só é medida na mão que manda. Chute, mordida e asa não entram: por isso o 10º campeão dá zero.
- Encenação de verdade depende da câmera e do que há em volta. `abertura` mede só o corpo, de frente.
