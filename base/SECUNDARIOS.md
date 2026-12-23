# Cabelo, pano, cauda, asa e tentáculo

Toda cadeia de três ossos ou mais fora dos membros, em toda animação. As tabelas usam cadeias de quatro ou mais ossos, em parado, corrida, ataque e magia dos campeões jogáveis: 37.056 medições. O tipo vem do nome do osso: **inferido**; "outro" é nome que não diz.

## É física gravada ou animação à mão? Não sabemos

Ajustamos uma mola amortecida a cada parte solta de cada esqueleto e cobramos dela clipes que não entraram no ajuste.

| Tipo | Cadeias | Quanto a melhor mola explica (mediana) | Acima de metade |
|---|---|---|---|
| Pano | 1.026 | −1 % | 0,2 % |
| Cabelo | 848 | −1 % | 0,6 % |
| Cauda | 416 | 0 % | 0 |
| Asa | 366 | −1 % | 0,3 % |
| Tentáculo | 95 | −1 % | 0 |

Zero ou negativo: a mola prevê pior do que dizer "fica na média". **Uma mola simples ajustada não explica o que está gravado.** Isso não prova que foi feito à mão, porque a régua é fraca. A auditoria trocou 48 cadeias por molas **de verdade**, simuladas, e o mesmo ajuste quase não as reconheceu:

| Cadeia | Mediana explicada | Acima de metade |
|---|---|---|
| da Riot | 0,00 | — |
| mola de 1,5 Hz simulada | 0,01 | 0 % |
| mola de 3 Hz simulada | 0,09 | 8 % |

Em caso fácil (uma ponta só, partindo do repouso) ela reconhece: é a prova `mola_reconhecida`. Numa cadeia longa que já começa o clipe em movimento, não.

O que se pode dizer: a parte solta **não segue o corpo por uma regra única e simples** que dê para copiar. Se o artista desenhou, simulou e retocou, ou usou uma ferramenta com vento e gravidade, o arquivo não conta. O que é calculado em tempo real (`ConformToPath`, molas do motor) não está no arquivo e não entra aqui.

## Como cada tipo se move (mediana dos campeões)

| | Cabelo | Pano | Cauda | Asa | Tentáculo |
|---|---|---|---|---|---|
| Campeões (corrida) | 80 | 85 | 64 | 29 | 13 |
| Dobra na corrida | 24° | 24° | 15° | 35° | 23° |
| Atraso por gomo, parado | 94 ms | 75 | 39 | 5 | 0 |
| Atraso por gomo, corrida | 66 ms | 72 | 24 | 0 | 1 |
| Atraso por gomo, ataque | 43 ms | 48 | 8 | 0 | 0 |
| Torção por gomo, corrida | 6° | 9° | 4° | 8° | 7° |
| Segue o corpo (correlação), corrida | 0,62 | 0,64 | 0,77 | 0,64 | 0,61 |
| Segue o corpo, ataque | 0,76 | 0,82 | 0,89 | 0,83 | 0,86 |
| Parte de movimento próprio, corrida | 0,41 | 0,42 | 0,46 | 0,31 | 0,27 |
| Quanto do giro do peito chega à ponta, corrida | 1,8× | 1,3× | 1,2× | 0,9× | 1,0× |

- **Cabelo e pano propagam**: a onda desce pela cadeia com 40 a 90 ms por osso. **Asa e tentáculo mexem em bloco**: na mediana, atraso zero. Quem quiser tentáculo que ondula está saindo do costume da Riot, não o seguindo.
- **Quanto mais rápida a ação, menor o atraso**: parado, depois corrida, depois ataque. No golpe tudo vai junto e só a ponta fica para trás.
- **Quanto mais forte a ação, mais a parte solta obedece ao corpo**: a correlação sobe em todos os tipos.
- **Na mediana, menos da metade do movimento é próprio.** Mesmo no parado, a parte solta costuma dever ao corpo a maior parte do que faz. Não é teto: passa de metade em 6 a 12 % das cadeias no ataque, 8 a 23 % na corrida e 7 a 36 % no parado.
- A ponta amplia o giro do corpo na corrida; no ataque, quase não.
- **Dobra muito, torce pouco.** Cada gomo gira em torno do próprio eixo 4 a 9° na corrida e 6 a 12° no ataque, contra 15 a 35° de dobra. Torção forte em capa ou tentáculo sai do costume.

## Atravessar o corpo

Na mediana, nenhuma cadeia atravessa o corpo mais do que já atravessa em repouso. No 90º campeão, 2 a 4 % da altura e até metade do tempo (tentáculos na magia; asas, um terço). A Riot aceita atravessar quando a câmera não mostra. Conta com cápsulas nos membros: **estimado**.

## O que isto quer dizer para uma skin nossa

1. Escreva a parte solta à mão ou a partir da história do corpo (`tecido.mando_do_corpo`). Uma mola só, igual em todos os clipes, não chega perto do que a Riot grava; serve para brinco e mecha.
2. Dê atraso por gomo, menor no golpe do que na corrida.
3. Deixe menos da metade do movimento por conta própria.
4. Compare com o tipo certo: capa com pano, não com asa.

Numa skin de teste, tentáculos com essas medidas dentro da faixa ainda pareciam "grudados nas costas" (`PERCEPCAO.md`): a faixa da Riot é condição, não garantia.

## Na passagem entre dois clipes

Numa mistura simples a parte solta recebe o mesmo peso do corpo: não atrasa nem continua sozinha. O que ela faz a mais está desenhado nos clipes de passagem (mediana dos campeões, todos os tipos):

| Clipe | Campeões | Ainda se mexe depois que o corpo para | Atraso atrás do corpo | Atraso por gomo |
|---|---|---|---|---|
| Entrar na corrida | 107 | 0 ms | 2 ms | 41 ms |
| **Parar de correr** | 135 | **67 ms** | 5 ms | 47 ms |
| Sair do ataque | 74 | 0 ms | 3 ms | 38 ms |
| Sair da magia | 109 | 0 ms | 2 ms | 35 ms |

**A sobra de movimento mora na parada.** Quem sai do golpe emenda noutra ação, e a parte solta para com o corpo. Sem clipe de parada, a capa congela junto com a mistura.

## Na virada

Em 23 dos 65 campeões com clipe de virada, **só** a parte solta se mexe; o corpo fica quieto. É o lugar mais barato para dar vida a uma skin (ver `VIRADAS.md`).

Para ver os nossos números ao lado dos da Riot: seção "Partes soltas" de `./f base relatorio NOME --contra riot:NOME`, ou `./f base sql "SELECT ch, cadeia, tipo, dobra, propria FROM cadeias WHERE categoria='corre' AND tipo='cabelo' ORDER BY dobra DESC LIMIT 10"`.

## Limites

- O nome do osso erra: "outro" soma 103 campeões e mistura armadura, corrente e arma.
- Tentáculo tem de 13 a 16 campeões; o 10º e o 90º são frágeis.
- O atraso vem de correlação cruzada; em clipe curto ou quase parado ele é impreciso.
