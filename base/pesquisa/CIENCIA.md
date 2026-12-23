# Ciência do movimento orgânico: o que sustenta, o que não sustenta e como medir num `.anm`

Tarefa T03. Alvo: jogo de câmera isométrica, resposta rápida, estilo exagerado. Arquivo: posição, rotação e escala por junta, 30 fps (um quadro = 33,3 ms, Nyquist 15 Hz), corrida no lugar.

**Força da evidência:** **A** = texto aberto, experimento com humanos e número; **B** = só resumo, ou experimento em condição distante da nossa; **C** = ofício, engenharia ou inferência minha. Fontes completas, com o campo `aberto`, em `fontes_ciencia.json`.

**Aviso geral.** Quase nenhuma evidência foi obtida com personagem estilizado, visto de cima, pequeno na tela e sob pressão de jogo. Os limiares abaixo servem como régua de sensibilidade, não como lei. A régua principal continua sendo a distribuição dos clipes da Riot.

## 0. Antes de medir: cinemática a partir do arquivo

Posição de mundo por composição: $M_i(t)=M_{pai(i)}(t)\,T_i(t)R_i(t)S_i(t)$. Velocidade por diferença central $v_t=(p_{t+1}-p_{t-1})/2\Delta t$, fechando o laço nos clipes cíclicos. Velocidade angular pelo logaritmo do quaternion relativo: $\omega_t = \frac{2}{\Delta t}\log(q_t^{-1}q_{t+1})$, garantindo $q_t\cdot q_{t+1}\ge0$. Derivadas terceiras a 30 fps amplificam a quantização das chaves: medir antes o ruído de um osso parado.

**Normalizar:** comprimento pela altura do personagem ($H$) ou pela perna ($L$), tempo em ms, massa por segmento. A tabela de de Leva ajusta massas e centros de massa de Zatsiorsky para centros articulares (B; adultos jovens, não um ninja de ombros largos). Centro de massa: $c(t)=\sum_i m_i\,r_i(t)/\sum_i m_i$, com $r_i=p_{prox}+\lambda_i(p_{dist}-p_{prox})$. Ossos de capa, arma e apêndice ficam com massa zero ou em análise separada (C).

## 1. Percepção

### 1.1 Movimento biológico e naturalidade
- Point-lights mostram que a cinemática sozinha carrega identidade e ação. Na marcha, a parte dinâmica informa mais sobre o sexo que a estrutura (Troje, B); no braço, a ativação percebida acompanha a velocidade e a valência vem das fases entre membros (Pollick, B). Johansson 1973 é o trabalho fundador (só confirmei o registro).
- **Uncanny valley:** a ideia de Mori de que o movimento amplifica o efeito é hipótese sem dados (C). Em fMRI, a resposta anômala aparece quando aparência humana e movimento mecânico não combinam (Saygin, B). Faces virtuais mostraram efeito fraco (Kätsyri, li só o resumo; não registrado como fonte). Implicação: um campeão estilizado não precisa de fidelidade humana, precisa de **coerência** entre desenho e movimento (inferência).
- **Velocidade antes de aceleração:** adultos detectam desvio do perfil minimum-jerk numa mão com limiar menor que desvio de gravidade numa bola (Cook, B). Não achei fonte aberta que compare diretamente sensibilidade a velocidade e a aceleração em corpo inteiro. **Isso fica sem resposta.**
- **Naturalidade estatística (Ren 2005, A):** modelos por junta, membro e corpo sobre posição, velocidade e aceleração chegam a área ROC 0,91 (ensemble de HMM) contra 0,97 dos humanos; um Gaussiano misto único fica em 0,78. Lição: **pontuar por parte e pegar o pior**, porque uma junta ruim se dilui na média. Implicação: estender o Mahalanobis do projeto para grupos (perna E, perna D, coluna, cabeça, cada apêndice) e reportar o máximo.

### 1.2 Erros de física (Reitsma & Pollard, A via tese)
Em saltos: acelerar é mais visível que frear; erro horizontal mais que vertical; gravidade menor mais que maior. Limiares de exemplo (d' ≤ 0,25, janela de 0,1 s):

| Erro | Faixa tolerada |
|---|---|
| velocidade horizontal | −0,13 a +0,10 m/s |
| velocidade vertical | −0,32 a +0,22 m/s |
| gravidade | −12,7 a −9,0 m/s² |

Para medir: nos saltos e avanços, ajustar $z(t)=z_0+v_0t-\tfrac12 g t^2$ ao centro de massa na fase aérea e olhar $g$ e o resíduo. Na corrida exagerada, $g$ aparente fora da faixa é escolha de arte; o que importa é não haver **quinas** no voo (C).

### 1.3 Foot sliding
Pražák et al. (B, só resumo): escorregamento abaixo de 21 mm é percebido na maioria das condições; 21 mm é cerca de 1,2 % de um corpo de 1,75 m (conta minha). Na tela isométrica o mesmo erro ocupa menos pixels, logo o limiar provavelmente é maior; **medir em pixels** com `./f tela` (hipótese).

Corrida no lugar, frente em −Y: o chão "anda" para +Y com a velocidade do jogo $v_g$. No contato,
$$s=\frac1{N_c}\sum_{t\in C}\left\|\,v^{xy}_{pe}(t)-(0,\;v_g)\right\|\Delta t \quad [\text{cm/quadro}]$$
Contato: $z_{pe}<z_{chao}+\epsilon_z$ e $|v_z|<\epsilon_v$. Se $v_g$ for desconhecida, usar a mediana da velocidade do pé em contato e reportar o desvio. Cuidado: o motor possivelmente escala a taxa de reprodução pela velocidade de movimento (não verificado; T13/T17).

### 1.4 Transições
- Wang & Bodenheimer 2004 (A): a duração ótima de blend linear variou de 5 a 35 quadros (0,17 a 1,17 s) conforme o par; usuários preferiram a calculada à fixa de 0,33 s e diferenciam durações que mudam em cerca de 8 quadros (0,27 s).
- O pôster de 2005 (A), com 2AFC lado a lado, acha discriminação de +2/−3 quadros. Os dois valores medem coisas diferentes; o primeiro é mais próximo do uso.
- Custo de transição (Motion Graphs, A): $D(i,j)=\min_{\theta,x_0,z_0}\sum_k w_k\|p_{i,k}-T_{\theta,x_0,z_0}\,p_{j,k}\|^2$, numa janela, o que inclui velocidade.
- No LoL a mediana das misturas é curta (ver `../TRANSICOES.md`) e a resposta ao clique vale mais que os 0,3 s "ótimos" de mocap (C). Medir: salto de pose (°), salto de velocidade $\|\omega_{fim}-\omega_{ini}\|$ e diferença de fase dos pés em cada par de clipes.

## 2. Suavidade

**Minimum jerk** (Flash & Hogan, B): $\min\int_0^T\|\dddot p\|^2dt$, solução ponto a ponto $s(u)=10u^3-15u^4+6u^5$, pico de velocidade 1,875 vez a média.

**LDLJ** (sobre a velocidade escalar $v$):
$$\text{LDLJ}=-\ln\left(\frac{(t_2-t_1)^3}{v_{pico}^2}\int_{t_1}^{t_2}\left|\frac{d^2v}{dt^2}\right|^2dt\right)$$
Uso o expoente 3, que torna a razão adimensional; a extração de texto de Balasubramanian 2015 mostra 5, que não é adimensional. Conferir na implementação. Aqui, **maior = mais liso**; o projeto usa a convenção "0 = liso" em escala própria.

**SPARC:** menos o comprimento de arco do espectro de magnitude normalizado, $-\int_0^{\omega_c}\sqrt{(1/\omega_c)^2+(d\hat V/d\omega)^2}\,d\omega$, com $\hat V=V/V(0)$ e corte adaptativo $\omega_c$ por limiar de magnitude, limitado a um máximo. Os valores usuais (10 Hz e 0,05) não foram conferidos no texto extraído.

O que as fontes dizem (A): SPARC é recomendado sobre LDLJ por ser menos sensível a ruído; ambos só são válidos sobre **velocidade** (Melendez-Calderon 2021); em rotação, SPARC se aplica direto a $\omega$; movimento rítmico deve ser cortado em ciclos. O que **não** dizem: que mais liso é melhor. Impacto, apoio e golpe precisam de pico. Usar LDLJ/SPARC por fase e por parte, comparando com a faixa da Riot, nos dois lados (liso demais = flutuando).

**Lei de potência 2/3:** $A=K\kappa^{2/3}$, ou $v=K\kappa^{-1/3}$. Um ponto parece uniforme quando obedece à lei, mesmo com velocidade variando mais de 200 % (Viviani & Stucchi, B), e o corpo a segue ao andar em elipses (Vieilledent, B). Para osso: ajustar $\log v=\log K-\beta\log\kappa$ na trajetória de mão, pé e ponta; reportar $\beta$ e R². Em trechos retos $\kappa\to0$, mascarar. Não há evidência para exigir $\beta=1/3$ em golpe de personagem (C).

## 3. Marcha, centro de massa e coordenação

- Ciclo humano andando: ~60 % apoio, ~40 % balanço (didático). **Duty factor** $\beta=T_{apoio}/T_{ciclo}$ por pé; com dois pés alternados e $\beta<0{,}5$ há fase aérea (por definição). Medir: passada, passos/s, $\beta$, fração no ar, assimetria $|\beta_E-\beta_D|$, defasagem E–D (0,5 = alternado).
- **Froude** $Fr=v^2/(gL)$: animais em Froude igual têm marcha parecida (Alexander & Jayes, B, quadrúpedes), mas na corrida humana Froude sozinho não basta (Delattre, B). Transição humana andar–correr em 2,06 m/s (Hreljac, B). Velocidades de jogo ficam fora disso; usar Froude só para descrever.
- **Centro de massa:** corrida tem $c_z$ com período de meio ciclo, mínimo perto do meio do apoio e máximo no voo (biomecânica clássica, não reaberta aqui: C). Medir amplitude (% H), fase do mínimo em relação ao contato e oscilação lateral (período de um ciclo).
- **Contrarrotação pelve–tórax:** na caminhada, a relação passa de em fase para fora de fase quando a velocidade sobe de 2 a 5,2 km/h; pelve e tórax somam menos de 10 % do momento angular vertical, pernas e braços cerca de 90 % (Bruijn, B). Medir: fase relativa $\phi=\arg$ do primeiro harmônico de $\psi_{torax}-\arg\psi_{pelve}$, ou correlação (o projeto já tem "ombro contra bacia"). Não transferir o valor de caminhada para sprint exagerado.
- **Proximal para distal** (Putnam, B): em golpes, cada segmento tem o pico de $\omega$ depois do anterior. Medir ordem e intervalo dos picos quadril → tronco → ombro → cotovelo → mão.

## 4. Giro: olhos, cabeça, tronco, pelve, pés

| Achado | Valor | Condição | Força |
|---|---|---|---|
| Cabeça antecipa a direção | ~200 ms | círculo, velocidade constante | B |
| Cabeça e olhos antes da esquina | ~1 s | esquina de 90°, mesmo no escuro | B |
| Cabeça começa a virar | a ~1,1 m antes (distância, não tempo) | 45–135° | B |
| Guinada da cabeça adiante da trajetória | até 25°; tronco não antecipa | curvas andando | B |
| Cabeça × pelve no pico (virada parada) | cabeça ~54°/s mais rápida (25°/s sem alvo) | 20 adultos | B |
| Ordem na passada de virada | centro de massa (pé/tronco) → cabeça → resto | caminhada com aviso | B |
| Olhar → cabeça → tronco, pés, trajetória | ordem | trajetórias | A |
| Contribuição da cabeça ao desvio do olhar | nula < 20°; linear de 25 a 90°; olho satura ~35° | macacos | B |
| Corpo entra no desvio | ≥ 40°; cabeça no tronco satura ~60° | macacos | B |
| Faixa só-olhos humana | 35,8° ± 31,9°, depois inclinação 0,77 | sentado | B |

Leituras: a antecipação é de **caminhada planejada**; num MOBA a ordem chega por clique e o modelo gira pelo motor, então não há como antecipar antes do comando. O que se pode reproduzir é a **ordem relativa dentro do clipe Turn**: cabeça (0 de atraso) → tronco → apêndices, com pés já no rumo (coerente com o medido na Riot). Cuidado: a ordem "centro de massa e pés primeiro" de Patla vale para o controle da translação; a cabeça lidera a reorientação. Sem olhos animados, a cabeça faz o papel do olhar: para um alvo a $\Delta\theta$, $\theta_{cabeça}\approx$ 0 abaixo de ~20° e cresce linearmente depois (transferência de macaco e de sentado: C).

Medir: $\psi_k(t)$ de cabeça, tórax, pelve e pés em espaço de mundo; latência $t_k$ = primeiro quadro com $|\psi_k-\psi_k(0)|>0{,}1\,\Delta\psi$; ângulo líder $\psi_{cabeça}-\psi_{rumo}$. Com 33 ms por quadro, diferenças menores que um quadro exigem interpolação.

**Estabilidade da cabeça:** na marcha reta a cabeça aponta para o rumo apesar da guinada do corpo (Imai, B). Medir a razão $\text{amp}(\psi_{cabeça})/\text{amp}(\psi_{pelve})<1$.

## 5. Princípios clássicos

Lasseter 1987 (A) descreve os princípios como ofício, sem experimento. Só alguns foram testados: comprimento variável (Harrison), squash and stretch estilizado (Kwon & Lee: parecido com cartoon e mais engraçado, pesquisa subjetiva), exagero por filtro (Wang et al. 2006; fórmula **não** conferida). Não achei estudo que meça os 12 juntos. Ficha de cada um em `principios.json`; "apelo" e "straight ahead/pose to pose" não são quantificáveis a partir do arquivo.

**Volume:** $V=s_xs_ys_z\approx1$; alongando um eixo por $s$, os outros por $1/\sqrt s$. **Stretch contra strobing** (Lasseter, C): se o deslocamento por quadro de uma parte excede o seu próprio tamanho na direção do movimento, há lacuna visível; índice $S=\|p_{t+1}-p_t\|/\ell$, alertar para $S>1$.

**Comprimento de membro:** 3 % é visível com atenção total e mais de 20 % passa despercebido sem atenção (Harrison, B). Em golpes rápidos há margem para esticar; em parado, quase nenhuma (inferência).

## 6. Secundário e física

Mola: $\ddot x=\omega_n^2(g-x)-2\zeta\omega_n\dot x$. Meia-vida (amortecedor de 1ª ordem): $x\leftarrow g+(x-g)\,2^{-\Delta t/h}$; mola crítica de Holden com damping $=4\ln2/h$. Verlet: $x_{t+1}=2x_t-x_{t-1}+a\Delta t^2$. PBD projeta restrições nas posições.

Para saber se um apêndice é "física" ou atuado: ajustar $(\omega_n,\zeta)$ por mínimos quadrados à resposta do elo ao pai e guardar R². O projeto já mediu que uma lei única explica 1 a 2 % das caudas da Riot: tratar a mola como **hipótese a rejeitar**, não como modelo. Alternativas descritivas: atraso por elo, ganho ponta/raiz, coerência por frequência $C(f)$ entre elo e peito.

## 7. Transição, mistura e warping

- Peso de blend: LERP; smoothstep $3u^2-2u^3$; smootherstep $6u^5-15u^4+10u^3$ (zera 1ª e 2ª derivadas; Perlin, A, em ruído).
- Inertialization (Bollo 2018; só o resumo da palestra): troca imediata mais deslocamento decaindo. Dead blending (Holden, A): extrapola a origem. Ambos são do motor.
- Alinhar por **fase** antes de misturar (registration curves, A): sem isso, blend de corridas em fases opostas encurta a passada e escorrega o pé.
- IK, warping e retargeting não deixam marca identificável num clipe cozido; só a consequência (pé travado, passada ajustada). Ver `tecnicas.json`.

## 8. Métricas automáticas e concordância com humanos

| Métrica | Concordância com humanos | Fonte |
|---|---|---|
| jerk | 65,5 % de acerto em pares | MotionCritic |
| contato com o chão | 71,8 % | MotionCritic |
| penetração pé–chão | 53,6 % | MotionCritic |
| rede treinada em julgamentos | ~85 % | MotionCritic |
| MSE | 48,75 % (39/80) | NPSS |
| NPSS | 81,25 % (65/80) | NPSS |
| MPJPE | Spearman 0,44 | Rekik et al. |
| LDLJ | 0,27 | Rekik et al. |
| contato de pé | 0,14 | Rekik et al. |
| 7 métricas em regressão | PLCC 0,96 (só 10 vídeos de teste) | Rekik et al. |

FID é de distribuição, não julga um clipe, e os autores do MotionCritic citam correlação fraca com usuários. NPSS compara espectros de potência dos ângulos com uma referência: $p_{j,f}=|X_{j,f}|^2/\sum_f|X_{j,f}|^2$, distância de transporte entre as distribuições acumuladas, ponderada pela potência de cada canal. Serve para "o ritmo está como o da Riot?", tolera defasagem.

**Conclusão prática:** nenhuma métrica isolada aprova uma animação. Usá-las como **detectores de defeito** e calibrar com poucas comparações em pares de quem julga a skin: registrar escolhas A/B, ver quais medidas concordam com elas.

## 9. Câmera isométrica e legibilidade

A Riot afirma que a silhueta é o principal para reconhecer um campeão e que em alguns ela é carregada pela animação (A, sem números). Não achei estudo de percepção de movimento para vista isométrica. Proposta (C): medir tudo também **projetado** na câmera do jogo, em pixels: amplitude na tela por junta, $1-\text{IoU}$ entre silhuetas de poses-chave, e fração do movimento em profundidade (invisível). Movimento vertical e para a frente/trás encurtam por perspectiva; guinada e abertura lateral aparecem mais.

## 10. Sem fonte ou fraco

- Sensibilidade a velocidade × aceleração em corpo inteiro; limiares para personagem estilizado, pequeno e de cima.
- Limiar de exagero; quantificação de apelo, encenação e ação secundária.
- Latência humana olhos→cabeça→tronco→pelve→pés em ms numa mesma fonte aberta (tenho ordens e valores parciais).
- Fórmula da inertialization de Bollo e do cartoon filter: não verificadas.
- Comportamento do motor do LoL (mistura, taxa de reprodução, física): fora do escopo, ver T04, T13, T17.

## Variáveis candidatas

| Variável | Fórmula | Unidade | Por que importa | Evidência | Fonte |
|---|---|---|---|---|---|
| Escorregamento no contato | média de $\lVert v^{xy}_{pe}-(0,v_g)\rVert\Delta t$ | cm/quadro, px | artefato mais notado | B | Pražák |
| Penetração no chão | $\max(0,z_{chao}-z_{pe})$ | cm | plausibilidade | A (fraca sozinha) | MotionCritic |
| Duty factor | $T_{apoio}/T_{ciclo}$ | fração | peso, corrida × marcha | C | livro de marcha |
| Passos por segundo e passada | $2/T$; $v_gT$ | Hz; % H | ritmo | C | idem |
| Oscilação do centro de massa | amp$(c_z)$, fase vs. contato | % H; % ciclo | peso | B (massas) | de Leva |
| g aparente no voo | ajuste parabólico de $c_z$ | m/s² | física percebida | A (saltos) | Reitsma |
| Salto de pose e de velocidade na troca | $\angle$, $\lVert\Delta\omega\rVert$ | °, °/s | transição dura | A | Wang; Kovar |
| Duração da mistura | do `.bin` | ms | suavidade × resposta | A | Wang |
| LDLJ-V por parte e fase | ver §2 | adim. | intermitência | A (método), fraco p/ qualidade | Balasubramanian; Rekik |
| SPARC de $\omega$ | ver §2 | adim. | idem, robusto a ruído | A (método) | Melendez-Calderon |
| Expoente de potência | $v=K\kappa^{-\beta}$ | adim. | arco "biológico" | B | Viviani; Vieilledent |
| Posição do pico de velocidade, pico/média | $t_{pico}/T$, $v_{max}/\bar v$ | fração | slow in/out, impacto | B | Flash & Hogan |
| Ordem proximal–distal | $t(\max\omega_i)-t(\max\omega_{pai})$ | ms | golpe com chicote | B | Putnam |
| Atraso e ganho por elo | xcorr com o pai; amp ponta/raiz | ms; razão | overlap | C | Lasseter; estudo do projeto |
| R² de mola | ajuste $(\omega_n,\zeta)$ | adim. | física × atuação | C | Holden |
| Razão de alongamento | $\ell(t)/\ell_0$ | % | squash/stretch visível | B | Harrison |
| Conservação de volume | $s_xs_ys_z$ | razão | volume | C | Lasseter |
| Lacuna entre quadros | $\lVert\Delta p\rVert/\ell$ | razão | strobing | C | Lasseter |
| Antecipação | recuo máximo e duração | % H; ms | leitura × latência | C | Lasseter |
| Latência por segmento na virada | 1º quadro > 10 % da mudança | ms | cabeça lidera | B | Grasso; Solomon; Authié |
| Ângulo líder da cabeça | $\psi_{cab}-\psi_{rumo}$ | ° | intenção | B | Imai |
| Estabilidade da cabeça | amp$\psi_{cab}$/amp$\psi_{pelve}$ | razão | organicidade | B | Imai |
| Contrarrotação | fase ou correlação tórax–pelve | °, adim. | torção do tronco | B (caminhada) | Bruijn |
| Espectro (NPSS) contra a Riot | ver §8 | adim. | ritmo de ângulos | A (estudo pequeno) | Gopalakrishnan |
| Naturalidade por parte | pior Mahalanobis entre grupos | adim. | defeito localizado | A | Ren |
| Mudança de silhueta | $1-\text{IoU}$ na câmera do jogo | fração | leitura | C | Riot (qualitativo) |
| Movimento visível | amplitude projetada / amplitude 3D | razão | o que a câmera esconde | C | inferência |
