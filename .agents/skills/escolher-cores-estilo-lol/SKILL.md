---
name: escolher-cores-estilo-lol
description: "Define paleta, valor, saturação, contraste e foco para a skin parecer do League of Legends e se ler na câmera do jogo. Use ANTES de pintar e quando estiver escura demais, clara demais, apagada, ruidosa, realista demais, difícil de ver no mapa ou destoar do jogo."
---

# Parecer do League

**Toda comparação consulta o catálogo antes** e registra fonte, registro, versão, hash, compatibilidade e incertezas. Sem registro necessário ou compatível, o resultado é inconclusivo. [Regra](../../../docs/VALIDACAO.md#catálogo-em-toda-comparação).

Para uma referência independente, use `./f referencia render ID --foco ombros --vistas frente,costas,3q --json`. Abra a imagem com Read. A paleta vem de pixels visíveis na primeira vista. Para textura, use --material com o nome da submalha. Proteja o rosto e as máscaras aprovadas. Veja `docs/REFERENCIAS.md`. Os procedimentos de edição abaixo são independentes da pesquisa.

**Investigação** — `./f decidir consultar NOME` com `--json`. Use `--dominio cor --material MATERIAL --mascara caminho.png`. Compare a mesma máscara em UV. Paleta global não mede a região. Pare na leitura até haver pedido de edição. Aprofunde por ID e reutilize a consulta em cópia conforme `docs/CONSULTA.md`.

**Opções para investigar uma edição** — Consulte `./f cor NOME` e `./f decidir diagnosticar NOME --regiao rosto --pedido-id ID --json` com máscara mapeada. Compare área de destaque, fundos e materiais. Preserve a intenção e os pixels protegidos. Fluxo comum em `docs/DECISAO.md`.


**Analise antes de mudar.** Rode `./f estilo NOME --pose idle1:0`, abra `trabalho/estilo.png` e escreva o que destoa. Só então pinte.

## O que a Riot ensina
- **Ordem de leitura:** cenário < personagem < efeitos < interface. Faixas lidas dos gráficos do guia de VFX (aproximadas):

| | valor | saturação |
|---|---|---|
| cenário | 7 a 43 % | 10 a 45 % |
| **personagem** | **3 a 57 %** | **7 a 73 %** |
| efeitos | 0 a 94 % | conforme o elemento |

  Fuja de 0 % e 100 %. Branco puro e preto puro pertencem aos efeitos e à interface.
- **Silhueta primeiro.** É o que mais identifica o campeão. A característica principal não muda, e a silhueta deve apontar de onde vem o poder.
- **Acento nas pontas da silhueta.** Kayn, Bel'Veth e Nocturne repetem o tom claro na extremidade da arma ou da asa. Massa toda no mesmo tom concentra o claro num ponto só (foco alto) e a silhueta some.
- **O traço principal da silhueta não muda** entre skins; secundário e terciário podem. Matiz dominante com vizinhos, complementar pequeno.
- **Um foco.** Contraste alto só onde o olho deve parar (rosto, símbolo, arma). O resto fica um degrau abaixo.
- **Marca clara vira brilho.** Na Illaoi Battlecast, as pinturas brancas foram retiradas porque liam como reflexo e confundiam. Veias
  brancas pelo corpo todo leem como ruído.
- **Luz pintada de cima**, degradê do topo para a base, bordas pintadas. Nada de textura "crocante" e realista, nem ruído branco.
- **Receita da Riot para textura:** oclusão assada → cor chapada por material → luz com pincel grande → degradê vertical → pintura à mão. Poucos materiais.

## `./f estilo`: como ler e o que fazer
Mede a skin na câmera do jogo, a 150 px, contra campeões da própria Riot lidos do jogo instalado (nada fica guardado). Escolha pares: `--contra khazix/0 zed/11`.
Faixa = do 10º ao 90º percentil deles.

| Fora da faixa | Mude |
|---|---|
| preto % alto, p5 baixo | escuro com COR (índigo, vinho, petróleo) no lugar do preto |
| p50 baixo | suba o meio-tom das massas; não acrescente brilho |
| p95 baixo | luz nítida em poucos lugares: topo da cabeça, ombro, fio da lâmina |
| saturação p90 alta | tire cor do realce, não da sombra |
| ruído alto | menos elementos e maiores; tire veia, fibra e espinho antes de baixar a força |
| topo/base < 1 | escureça pernas e pés, clareie cabeça e ombros |
| foco baixo | apague o segundo ponto mais claro |
| recorte baixo | borda clara nas formas do contorno, ou massa mais clara que o chão |

Uma medida 10 % fora da faixa não é defeito. Três medidas longe são. **Os números não substituem o olho:** abra a prancha ao lado dos campeões.

## Receita que funcionou (criatura escura)
Rampa de 7 cores do índigo quase preto ao azul-gelo; janelas de brilho com borda dura, desenhadas pela normal; cordões musculares grandes (46 no lugar de centenas); veias
azuis só no tronco alto; pernas violeta-escuras; tentáculos com 72 % do tom do corpo e pontas claras; branco só nos olhos, num sinal do peito e nas garras.
Medidas fora da faixa: de 7 para 2 em 11. Ruído de 15,0 para 6,6 (a Riot fica entre 2,6 e 5,7).

## Fontes
- [Clarity in League](https://www.leagueoflegends.com/en-us/news/dev/clarity-in-league/)
- [Guia de estilo de VFX](https://nexus.leagueoflegends.com/en-us/2017/10/dev-leagues-vfx-style-guide/) e [Battlecast Illaoi: modelagem e textura](https://nexus.leagueoflegends.com/en-us/2018/01/battlecast-illaoi-modeling-and-texturing/) (o site Nexus saiu do ar: abra pelo web.archive.org)
- [Defining the Rift's Visual Style](https://www.mobafire.com/league-of-legends/forum/news/dev-blog-defining-the-rifts-visual-style-32415)
- [High Noon Senna](https://sketchfab.com/blogs/community/art-spotlight-high-noon-senna), [Riot ArtEd](https://www.riotgames.com/en/artedu/about)

## Contra 413 skins da Riot
`.venv/bin/python -m forja.base.cor comparar skins/NOME` põe paleta, valor, saturação, contraste, foco, leitura a 40 px e distância entre corpo e efeito nas faixas da Riot. O que elas querem dizer está em `base/COR.md`. A prévia não tem o shader nem a luz do jogo.
(Este comando ainda não está no `./f`. É a única exceção conhecida: a capacidade deve entrar na CLI.)
