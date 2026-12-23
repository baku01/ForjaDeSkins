# 15. Glossário, fontes e limites

**No fim deste capítulo você vai saber** onde procurar uma palavra, de onde veio cada afirmação e o que ninguém aqui sabe.

## Glossário

| Português | Em inglês | O que é |
|---|---|---|
| aceleração | *acceleration* | quanto a velocidade muda |
| achatar | *squash* | ficar mais curto por causa da força |
| acompanhamento | *follow through* | o que ainda se mexe depois que o corpo parou |
| aditivo | *additive* | clipe ou cor que se soma ao que já está lá |
| alfa | *alpha* | quanto um pixel tapa o fundo |
| antecipação | *anticipation* | o movimento contrário antes do gesto |
| apoio | *support, stance* | pé que está no chão |
| arco | *arc* | caminho curvo de uma parte do corpo |
| batida | *hit frame* | quadro em que o golpe acerta |
| bacia, quadril | *pelvis, hips* | o osso que leva o corpo inteiro |
| cadeia | *chain* | ossos em fila: cabelo, cauda, capa |
| chave | *keyframe* | pose com hora marcada |
| ciclo, laço | *loop* | clipe que repete sem emenda |
| cinemática direta | *forward kinematics, FK* | girar os ossos um a um, do ombro à mão |
| cinemática inversa | *inverse kinematics, IK* | dizer onde a mão fica e deixar a conta achar o cotovelo |
| clipe | *clip* | uma animação: atacar, correr |
| clipe de passagem | *transition clip* | clipe que toca no meio de uma troca |
| contraposição | *contrapposto* | bacia e ombros inclinados ao contrário |
| curva | *curve* | como um valor muda no tempo |
| duplo apoio | *double support* | momento com os dois pés no chão |
| emissor | *emitter* | a torneira que solta partículas |
| erosão | *alpha erosion, dissolve* | sumir rasgando, por um mapa de cinzas |
| esqueleto | *skeleton, rig* | os ossos e quem prende quem |
| fase | *phase* | em que ponto do ciclo se está |
| grafo de animação | *animation graph* | a lista de clipes e as regras de troca |
| hierarquia | *hierarchy* | pai, filho, neto: quem leva quem |
| interpolação | *interpolation* | a conta que preenche entre duas chaves |
| linha de ação | *line of action* | a curva que atravessa a pose |
| malha | *mesh* | os triângulos que formam o corpo |
| máscara | *mask* | que ossos obedecem a um clipe |
| míssil | *missile, projectile* | o que voa até o alvo |
| mistura | *blend* | tocar dois clipes juntos por um tempo |
| mola | *spring* | conta que imita algo que balança e freia |
| osso, junta | *bone, joint* | o ponto que gira e leva a pele |
| passada | *stride* | dois passos: um pé, o outro, o primeiro de novo |
| peso (de pele) | *skin weight* | quanto cada osso puxa um ponto |
| pose de repouso | *bind pose* | a pose em que a pele foi presa aos ossos |
| quadro | *frame* | uma foto da animação; 1/30 s |
| quaternion | *quaternion* | quatro números que descrevem um giro |
| quique | *settle* | o balanço pequeno antes de parar |
| segurar | *hold* | deixar a pose quase parada |
| silhueta | *silhouette* | a sombra do corpo |
| sobreposição | *overlap* | partes que começam e terminam em horas diferentes |
| soma | *additive blend* | modo de cor que só acrescenta luz |
| submesh | *submesh* | pedaço da malha com nome, que pode sumir |
| textura | *texture* | a pintura enrolada na malha |
| tranco | *jerk* | quanto a aceleração muda de repente |
| UV | *UV* | endereço de um ponto da malha na textura |
| valor | *value* | claro e escuro, sem a cor |
| volume | *volume* | o tamanho do corpo, que o livro manda guardar |

## Documentos da Forja

| Quer saber mais sobre | Abra |
|---|---|
| todas as medidas, com origem | `base/README.md` |
| como o motor toca os clipes | `base/MOTOR.md` |
| trocas, fase, interrupção | `base/TRANSICOES.md` |
| o que os números não dizem | `base/PERCEPCAO.md` |
| escrever poses | `.agents/skills/animar-corpo/SKILL.md` |
| efeitos | `.agents/skills/fazer-efeitos-de-habilidade/SKILL.md` e `base/VFX.md` |
| um projeto pequeno e completo | `docs/manual/exemplo/` |

## Fontes

**Da Riot**

- [On Animating Xayah, 2017](https://web.archive.org/web/2018id_/https://nexus.leagueoflegends.com/en-us/2017/05/dev-on-animating-xayah/): três poses, preparo segurado, interrupção
- [Animating Order and Chaos, 2017](https://web.archive.org/web/2018id_/https://nexus.leagueoflegends.com/en-us/2017/07/animating-order-and-chaos/): Riven e Yasuo
- [Clarity in League, 2021](https://www.leagueoflegends.com/en-us/news/dev/clarity-in-league/): leitura antes de beleza
- [Guia de estilo de VFX, 2017](https://web.archive.org/web/2019id_/https://nexus.leagueoflegends.com/en-us/2017/10/dev-leagues-vfx-style-guide/) e [bastidores das atualizações de VFX](https://www.leagueoflegends.com/en-gb/news/dev/dev-behind-the-scenes-of-vfx-updates/)
- [Entrevista com Rory Alderton, animador sênior](https://www.animationcareerreview.com/articles/riot-games-senior-animator-rory-alderton-discusses-league-legends-animation-process)
- Aulas em vídeo: [animação](https://www.youtube.com/watch?v=VmNUAX2V8JQ), [efeitos](https://www.youtube.com/watch?v=3QKK2o5rWSQ) e o [curso ArtEd](https://www.riotgames.com/en/artedu/character-animation)
- [Como o movimento é comprimido](https://www.riotgames.com/en/news/compressing-skeletal-animation-data)

**Da comunidade**

- Significado dos campos do grafo: [AnimationGraphData](https://raw.githubusercontent.com/LeagueToolkit/lol-meta-wiki/main/db/docs/AnimationGraphData.yaml), [TimeBlendData](https://raw.githubusercontent.com/LeagueToolkit/lol-meta-wiki/main/db/docs/TimeBlendData.yaml), [SyncGroupData](https://raw.githubusercontent.com/LeagueToolkit/lol-meta-wiki/main/db/docs/SyncGroupData.yaml)
- [Dez dicas de VFX de League, VFX Apprentice](https://www.vfxapprentice.com/blog/10-league-of-legends-vfx-design-tips)

**Animação e ciência**

- [Os 12 princípios no 3D, Lasseter, 1987](https://www.ics.uci.edu/~fowlkes/class/ics162/exercises/lasseter.pdf) e [os 12 princípios em jogos](https://www.gamedeveloper.com/production/the-12-principles-of-animation-in-video-games)
- Quaternion: [Shoemake, 1985](https://doi.org/10.1145/325334.325242)
- Pele presa a ossos: [curso Skinning, métodos diretos](https://skinning.org/direct-methods.pdf)
- Trocas entre movimentos: [quanto deve durar uma mistura, 2004](https://eecs.vuse.vanderbilt.edu/People/bobbyb/pubs/sca2004wb.pdf), [Motion Graphs, 2002](https://graphics.cs.wisc.edu/Papers/2002/KGP02/mograph.pdf), [Inertialization](https://www.gdcvault.com/play/1025331/Inertialization-High-Performance-Animation-Transitions)
- Molas explicadas com código: [Spring-It-On](https://theorangeduck.com/page/spring-roll-call)
- Pé que escorrega: [quando as pessoas percebem, 2011](https://doi.org/10.2312/SCA/SCA11/287-294)
- Esticar sem que se note: [2004](https://doi.org/10.1145/1015706.1015761)
- Quem se mexe primeiro num golpe humano: [1993](https://doi.org/10.1016/0021-9290(93)90084-r)
- O que as medidas de qualidade acertam: [MotionCritic, 2024](https://arxiv.org/pdf/2407.02272) e [Rekik e outros, 2025](https://arxiv.org/pdf/2505.23301)

A lista completa, com o que cada fonte prova e o que não prova, está em `base/pesquisa/`.

## O que este manual não sabe

- **O jogo nunca foi aberto por dentro.** As regras de mistura, relógio e sincronia vêm de quem estudou os arquivos. O vídeo confirmou uma parte pequena.
- **A câmera de 56 graus** é valor de comunidade, compatível com um número achado no mapa. Não está confirmada.
- **As receitas são de ofício.** Elas partem do que é comum na Riot. Comum não é sinônimo de bom.
- **Nada aqui mede apelo.** Mostre a uma pessoa.
- **O exemplo da Annie não foi testado em partida.**
- **O jogo muda.** Os números são do patch 16.24.

## Exercício

Feche o manual. Escreva numa folha, com as suas palavras, os cinco conselhos que você daria a quem vai animar o primeiro ataque hoje. Guarde. Depois do seu quinto clipe, leia de novo e corrija o que estava errado. Provavelmente será a parte em que você tinha mais certeza.
