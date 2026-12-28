# Base de conhecimento: como a Riot anima, colore e faz efeitos

Lida direto dos arquivos do jogo instalado (patch 16.24), sem alterar nada. Para usar numa skin, abra antes a skill `comparar-com-a-riot`.

## O que há dentro

| | |
|---|---|
| Corpos | 392: 173 campeões jogáveis, 102 formas e invocações, 117 versões de outro modo de jogo |
| Skins no catálogo | 15.329 (com chromas), 3.054 grafos de animação |
| Animações | 35.761 arquivos, **28.133 de conteúdo distinto, todos medidos, sem falha** |
| Clipes ligados a grafos | 141.895 |
| Cadeias soltas medidas (cabelo, pano, cauda…) | 144.205 |
| Trocas entre animações simuladas | 206.583, em 406 conjuntos |
| Efeitos | 33.516 sistemas, 212.867 emissores |

Foco de skins: Lendárias, Ultimate, Exaltadas, Transcendentes e Variantes Míticas (240), mais o padrão dos 173 campeões. As medidas de animação cobrem **todas** as skins; as trocas e a cor cobrem o foco.

## Qual documento responde

| Pergunta | Documento |
|---|---|
| O que o motor faz por conta própria? | [MOTOR.md](MOTOR.md) |
| Quanto dura uma troca, e quando desenhar uma passagem? | [TRANSICOES.md](TRANSICOES.md) |
| A cabeça vai primeiro? | [OLHAR.md](OLHAR.md) |
| Como o corpo reage a uma virada? | [VIRADAS.md](VIRADAS.md) |
| Os 12 princípios existem nos dados? | [PRINCIPIOS.md](PRINCIPIOS.md) |
| A Riot estica o corpo? | [DEFORMACAO.md](DEFORMACAO.md) |
| Cabelo e capa são física? | [SECUNDARIOS.md](SECUNDARIOS.md) |
| O que muda com classe, corpo e raridade? | [ESTATISTICA.md](ESTATISTICA.md) |
| As medidas dizem se está bom? | [PERCEPCAO.md](PERCEPCAO.md) |
| O que o jogo mostra que o arquivo não tem? | [VIDEO.md](VIDEO.md) |
| Cores, valor e leitura | [COR.md](COR.md) |
| Como um efeito é montado | [VFX.md](VFX.md) |
| Ciência e fontes | [pesquisa/](pesquisa) |

## Dez achados

1. **A mistura do motor é uma reta de 0,2 s** *(regra da comunidade)*, e o vídeo do jogo concorda no único caso medido (185 ± 15 ms). Quem quer troca macia desenha um clipe de passagem.
2. **Entrar no golpe é seco, sair é cuidado.** Quase ninguém desenha passagem para atacar; 45 % desenham da magia para a corrida e 62 % para parar de correr.
3. **O balanço de cabelo e capa já vem gravado no clipe.** Uma mola simples não o reproduz. Se foi feito à mão ou simulado antes e gravado, o arquivo não diz.
4. **O corpo vira em 0,1 s; o clipe de virada é o gesto que vem depois.** *(O tempo é estimado em vídeo.)* Só 40 dos 173 campeões mexem o corpo com um clipe de virada, 27 deles já na skin padrão.
5. **O olhar para o alvo é o corpo inteiro**, não a cabeça.
6. **A Riot estica muito e por pouco tempo:** 36 % no golpe, por dois ou três quadros. E o corpo **cresce** quando estica: o volume não é conservado.
7. **Antes do golpe quase ninguém segura a pose; depois, sim.** Um quarto dos campeões fica mais de meio segundo quase parado depois da batida.
8. **Lendária gasta em juntas vivas**, não em golpe mais rápido. Mítica, em geral, gira **menos** cada junta que o padrão.
9. **Vinte e quatro medidas explicam de 49 a 61 % do movimento.** Não há fórmula.
10. **Estar dentro da faixa da Riot não quer dizer bom.** Numa skin de teste, o que foi rejeitado tinha medidas "normais".

## Como confiar num número

Cada medida diz de onde veio: **E** extraída do arquivo, **C** calculada, **S** estimada, **I** inferida. O dicionário (`dados/dicionario.json`) tem unidade, fórmula em palavras e origem. As contas têm provas com sinal de resposta conhecida em `testes/teste_base.py`.

O que não foi feito: o jogo **não** foi instrumentado, e nada foi lido da memória dele. A regra de mistura é da comunidade. O que depende do servidor, da câmera ou da placa de vídeo só foi visto em vídeo.

## Refazer

    ./f base tudo                 lê o jogo, mede o que falta, refaz os resumos
    ./f base estado               quanto já foi medido
    ./f base varredura            só a régua dos defeitos (`dados/varredura.json`), depois de um patch
    ./f base cor                  só a régua das cores (`dados/cor_padroes.json`)
    .venv/bin/python testes/teste_base.py

Interrompeu no meio? Rode de novo: cada esqueleto é gravado inteiro ou não é. Depois de um patch, só o conteúdo novo é medido. O banco (`dados/lol.sqlite`, cerca de 470 MB) é derivado dos arquivos da Riot e **não deve ser publicado**.
