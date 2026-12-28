---
name: fazer-efeitos-de-habilidade
description: "Cria e corrige efeitos visuais: partículas de Q, W, E, R, ataque, passiva, míssil, rastro, clone, recall, emote e morte, e o material brilhante do personagem. Use em 04_efeitos.py e quando os efeitos parecerem a skin original, fracos, apagados, ilegíveis ou fora do tema, surgirem do nada, ou sobrar mancha ou quadrado preto."
---

# Efeitos

**Toda comparação consulta o catálogo antes** e registra fonte, registro, versão, hash, compatibilidade e incertezas. Sem registro necessário ou compatível, o resultado é inconclusivo. [Regra](../../../docs/VALIDACAO.md#catálogo-em-toda-comparação).

**Consulta antes da edição** — Se mudar cor, compare paleta do corpo e VFX em `./f cor NOME` e na cena do clipe. Verifique o momento de impacto e não confunda cor de emissor com iluminação renderizada. Fluxo comum em `docs/DECISAO.md`.


Recolorir não é efeito novo. Vestir as camadas da Riot com forma nova (`fo.vestir`, mesma massa e mesmo histograma) **ainda parece a Riot**. Habilidade, ataque, passiva, clone e morte se escrevem **do zero** (`references/construcao.md`).
`vestir` fica só para camada miúda de apoio (clarão, faísca, erosão). **Toda** textura de efeito ganha desenho da skin: habilidade, ataque, passiva, clone, morte, chamado, emotes.

**Retomada obrigatória** ([guia](../../../docs/RETOMADA.md)). No início, ao retomar e antes de editar, validar ou entregar, rode `./f estado retomar NOME --pedido ID --acao E --regiao braco --json` com a ação e a região do pedido. Use `--regiao emissor`. Antes de criar efeito, veja rejeições, restrições e referências a reusar, e consulte `./f acervo deformacao --guia-vfx TERMO --json` (orienta, não aprova). Registre parâmetros, provas com `depende` em `emissor`, `textura` e `rig`, restrições e, à parte, a hipótese. A Forja confere as assinaturas sozinha, sem hash manual. A/B não aprova. As medidas de `forja/medidas_vfx.py` só comparam com um fator trocado e registro de catálogo.

## Ordem de trabalho
1. `./f inventario NOME` -> `trabalho/inventario.md`: skin e efeitos **camada por camada** (ordem, mistura, tempo, taxa, tamanho, pico, recursos, do que é feita). Leia antes de desenhar.
2. `./f inventario NOME --contra` mede 24 skins da Riot: é a régua de construção (tabela em `references/construcao.md`).
3. Agrupe as texturas por **família** (raio, faísca, fumaça, clarão, rastro, erosão) e dê a cada uma o equivalente na matéria da skin.
4. Desenhe em `04_efeitos.py` com `forja/formas.py`; troque cor e mistura no BIN com `forja/efeitos.py`.
5. `./f vfx NOME Q_tar E_cas`: original em cima, novo embaixo. ABRA a imagem. `./f vfx NOME Prefixo_ --exigir` falha se algo ficou menos legível.
6. `./f inventario NOME --exigir` falha se sobrou textura sem forma nova. Alfa em textura sem alfa (quadrado preto) falha sempre.

## Nada aparece pronto
Todo efeito tem de **vir de algum lugar do corpo e ir para algum lugar**. Defeito real: o shuriken do Q "surgia no meio do boneco", porque a Riot cobria esse nascimento com um clarão que nós tiramos.

Míssil, âncora, sistema novo, evento no clipe: `references/nascer-e-morrer.md`.

- **Confira na cena**, corpo e efeitos juntos: `./f cena NOME spell1_0:0,3,6,7,8,9 --mais Q_Mis@7.5:Buffbone_Glb_Ground_Loc:1700:100 --contra` (`efeito@quadro:osso:rapidez:altura[:à frente]`).
- **O que nunca apaga** não mora em clipe: está em `idleParticlesEffects`, na ficha da skin (`effectKey` e `boneName`). Entra em toda `cena`, dito como `sempre ligado em OSSO`. Peça que saiu do corpo leva o efeito junto: mude o osso ou ele fica no ar.
- **O corpo volta a aparecer logo.** Poça e respingo nos pés duram até ~0,45 s e a trilha do míssil começa com `espera`: com 0,9 s a mancha tapou as pernas durante quase todo o W.
- Pense no **verbo** da habilidade antes da forma: brota, morde, amarra, varre, empala. Exemplo pequeno e completo: `modelos/exemplo/04_efeitos.py`.
- **Brota e recolhe** por erosão: mapa claro na raiz e escuro na ponta. Quem some tem de sumir para algum lugar.
- Compare a "leitura" com a importância: sistema permanente ou de troca muito acima do original rouba atenção. Diminua, escureça, encurte.

## Matéria, não fio: `./f vfx NOME --medir`
Efeitos de gosma que passavam nas contas de construção e de leitura pareciam novelo de arame. A régua de 118 impactos de 12 campeões mostrou: `risco` (detalhe miúdo por área) da Riot
0,06, até 0,15; aqueles, de 0,18 a 0,42.
- **Poucas formas, grossas.** Quatro dedos, não doze. Reflexo largo e mole; fio claro com 2 % da volta vira rabisco em 100 pixels.
- **Gosma se liga por membrana:** massas unidas por curva côncava, gotas gordas na ponta. Estrela de braços retos lê como faísca.
- **Uma imagem que só essa personagem teria:** a bocarra que fecha no alvo, só no que é forte. Repetida em tudo, vira carimbo.
- **Some cedo** (`cai`): o golpe básico em 0,3 s, para a pose do corpo ficar limpa. Efeito maior que o braço que bate esconde a animação que custou caro: veja em `./f cena ... --mais`.
- Corte visto de cima: três garras no plano vertical empilham numa lâmina só. Separe-as rente ao chão.

## Regras de conteúdo
- **Prioridade:** alcance e comunicação da habilidade > leitura > tema. Tamanho, duração e raio não mudam; malha que mostra o alcance (anel) também não.
- **Principal × secundário:** principal é claro, opaco, silhueta nítida; secundário tem valor baixo, borda mole, movimento sutil. Ataque < habilidade < ultimate.
- **Limite:** toda habilidade ao menos tão clara quanto na skin base, e o chamativo proporcional a dano, controle e chance de desviar. Projétil: a ponta é o mais claro. Não sobra partícula depois que o efeito deixou de valer.
- **Cor:** um matiz dominante e vizinhos; o complementar entra pequeno. Evite 0 % e 100 %. Acento forte só onde há perigo (ultimate, morte).
- **Tempo em 3 atos:** antecipação, estouro com valor e saturação no máximo já no começo, dissipação mais escura e transparente. Nada linear.
- **Pintado, não ruído:** mistura de borda dura e mole. Detalhe fininho vira chiado. Borda da frente mais clara mostra a direção.

## Mistura: a armadilha das skins escuras
| `blendMode` | faz | textura |
|---|---|---|
| 4 | soma luz: **preto não aparece**, some em fundo claro | fundo preto |
| 1 | tapa o fundo: serve para matéria escura | precisa de alfa |
| 3, 5 | variação de alfa; subtrai | |

Sem o campo vale o de fábrica (0), que nunca aparece escrito e **se comporta como soma de luz**: 74 % dessas camadas usam textura opaca de borda preta, contra 0,4 % das `blendMode` 1 (`base/VFX.md`). O guia da comunidade diz que é 1; os arquivos desmentem. Falta ver no jogo: na dúvida, mantenha o tipo de fundo do original.

`ef.encorpar(b, texturas)` leva a camada de soma para alfa e passa o apagar da cor para a opacidade. Só o corpo: a borda que se lê continua somando, senão o efeito some (`./f vfx` mostrou o anel do E apagado).

- **A cor mora em dois lugares multiplicados:** BIN (constantes, curvas, fresnel) e textura. Textura usada por várias habilidades fica branca e o BIN tinge; camada sem cor no BIN recebe cópia colorida.
- **Rampa `color-*`, `flicker`, gradiente** é curva de tempo, não desenho: não redesenhe.
- **Textura de outra skin, da base ou partilhada:** se fica numa pasta `particles`, grave no mesmo caminho que o pacote a separa só para esta skin. Fora dali, aponte para arquivo próprio: sobrescrever mudaria outro campeão.

**Onde estão.** Quase todos em BIN ligado ao da skin, que serve a várias: na mediana das skins base, só 7 % moram no BIN dela. `extrair` traz todos e `inventario.bins(P)` os percorre. Edite cada um no arquivo em que está: ao empacotar, o que mudou vai com nome próprio, e as outras skins não mudam.

**Material do personagem** também é BIN e não aparece na prévia: camadas que rolam, brilho, bloom. Com UV nova viram manchas; neutralize com `ef.material(...)`. **Física** (`rigPoseModifierData`) fica no mesmo BIN: `grafo.seguir_caminho`.

## O que a prévia não mostra
Ela já aproxima rastro (voo reto), malha presa ao personagem (idle), filhos e distorção. Não mostra bloom, material, chão cortando a malha nem a câmera em movimento. O comando lista as camadas de fora. O teste final é no jogo.

## Só acaba quando
1. Você abriu `./f vfx` (original em cima) e `./f cena ... --contra` das habilidades mudadas.
2. `./f inventario NOME --exigir` e `./f vfx NOME Prefixo_ --exigir` passaram.
3. Respondeu: cobrindo o personagem, este efeito só poderia ser desta skin? Alcance e tempo são os do original?
4. Registrou a prova e passou pela skill `criticar-antes-de-mostrar`.
