# Manual de animação e efeitos para skins de League of Legends

Para quem quer fazer uma skin se mexer bem e nunca animou nada, nem programou.

No fim, você vai conseguir quatro coisas: abrir uma animação da Riot e dizer por que ela funciona, fazer uma sua, fazer um efeito que se lê no mapa, e conferir se ficou bom antes de mostrar a alguém.

> **Figura do jogo**, gerada no seu computador ([como](README.md#refazer-o-manual)): A mesma personagem em quatro arquivos: malha, esqueleto, textura e clipe. <!--figura img/r_arquivos.png-->
*Irelia em quatro arquivos do jogo. Do lado esquerdo, só a forma. Depois os ossos, a pintura e, por último, o movimento.*

## Ordem de leitura

| | Capítulo | O que você aprende a fazer |
|---|---|---|
| 1 | [Como uma skin é feita](01_como_uma_skin_e_feita.md) | dizer em que arquivo mora cada coisa |
| 2 | [Fundamentos, com desenho](02_fundamentos.md) | ler osso, quadro, chave, curva e tranco |
| 3 | [Os 12 princípios](03_doze_principios.md) | reconhecer cada um num clipe da Riot e usar no seu |
| 4 | [Peso, equilíbrio e leitura](04_peso_e_leitura.md) | montar uma pose que não cai e que se entende de longe |
| 5 | [Receitas passo a passo](05_receitas.md) | fazer parado, corrida, ataque, magia, parada, morte e emote |
| 6 | [Trocas entre clipes](06_trocas.md) | tirar o tranco entre uma animação e outra |
| 7 | [Partes soltas](07_partes_soltas.md) | mover cabelo, capa, cauda, asa e tentáculo |
| 8 | [Esticar e achatar](08_esticar_e_achatar.md) | usar o exagero de desenho sem parecer defeito |
| 9 | [Olhar e viradas](09_olhar_e_viradas.md) | dizer para onde o personagem está pensando |
| 10 | [Efeitos](10_efeitos.md) | montar um efeito em camadas, do clarão à fumaça |
| 11 | [Cor, textura e leitura no mapa](11_cor_e_textura.md) | escolher cor que se vê sem mentir sobre o perigo |
| 12 | [Do zero ao pacote com a Forja](12_do_zero_ao_pacote.md) | fazer um ataque novo para a Annie, inteiro |
| 13 | [Como conferir](13_como_conferir.md) | usar as ferramentas e saber o que elas não dizem |
| 14 | [Defeitos comuns](14_defeitos_comuns.md) | ir do sintoma ao conserto |
| 15 | [Glossário, fontes e limites](15_glossario_e_fontes.md) | achar uma palavra ou uma fonte |

**Com pressa?** Capítulos 2, 5, 12 e 14. **Só efeitos?** 1, 10, 11 e 13. **Já anima em outro programa?** 1, 6, 12 e 13.

## Como ler um número aqui

Todo número diz de onde veio:

- **Extraído:** está escrito no arquivo do jogo.
- **Calculado:** conta feita sobre o arquivo.
- **Estimado:** conta com alguma aproximação, ou medida em vídeo.
- **Comunidade:** descoberto por quem estuda o jogo de fora; a Riot não confirmou.
- **Ofício:** opinião de quem anima. Vale como ponto de partida, não como lei.

Quando aparecem três números, como <!--n ataque.bate_ms-->200 – 300 – 400<!--/n--> ms, eles são o 10º, o 50º e o 90º entre cada cem campeões. O do meio é o campeão típico. Os outros dois mostram até onde a Riot vai sem que isso seja raro. **É o que é comum, não o que é bom.**

As medidas vêm de <!--n geral.clipes-->28.133<!--/n--> animações de <!--n geral.campeoes-->173<!--/n--> campeões, lidas do jogo instalado. Cada campeão pesa 1: quem tem sessenta skins não fala mais alto.

## Refazer o manual

```
.venv/bin/python docs/manual/figuras.py          # desenhos (SVG)
.venv/bin/python docs/manual/figuras_riot.py     # figuras com modelos da Riot, do jogo instalado
.venv/bin/python docs/manual/numeros.py          # números medidos; precisa do banco (./f base tudo)
.venv/bin/python docs/manual/gerar.py            # manual.html, num arquivo só, e confere links e imagens
```

As figuras com modelos da Riot e o `manual.html` ficam fora do repositório: são desenhos feitos de arquivos deles.
