"""O verbete de cada número da base: unidade, de onde vem e o que quer dizer. `gravar()` escreve base/dados/dicionario.json.

Origem: E extraído do arquivo · C calculado de dados extraídos · S estimado (depende de uma suposição escrita no verbete) · I inferido (modelo ou motor, não está no arquivo).
"%" é % da altura do personagem; "°" é grau.
"""
import json
from . import BASE

ORIGEM = dict(E='extraído', C='calculado', S='estimado', I='inferido')
_T = '''
n|quadros|E|quadros do clipe
fps|1/s|E|quadros por segundo com que o jogo toca o clipe (1/mTickDuration; 30 se o grafo não diz). Toda velocidade da base usa este
fps_arquivo|1/s|E|taxa escrita no .anm: o jogo a ignora (comunidade)
ritmos|n|E|quantos ritmos diferentes os grafos dão a esta animação
modo_trilha|0-2|E|mBlendMode da trilha: 0 normal, 1 aditivo, 2 aditivo múltiplo
s|s|C|duração no jogo
ciclo|0/1|C|o fim emenda no começo: vão entre a última e a primeira pose abaixo de 1% da altura (e 95% dos giros < 3°), ou menor que 0,4 do passo normal entre quadros
sem_repetir|0/1|C|ciclo gravado sem repetir o primeiro quadro no fim (raro); vazio = medido antes da regra, já era ciclo ou claramente aberto
pes_fecham|0/1|C|em marcha: os dois pés voltam ao começo, mesmo que cabelo ou arma não voltem; vazio = igual a `ciclo`
juntas|n|E|ossos que movem a malha
juntas_mexem|n|C|ossos da malha que giram mais de 0,5° no clipe
altura|m|C|tamanho do corpo. Quem anda com dois pés: soma dos ossos do pé à cabeça, que não muda com a pose de repouso, ou 80% do topo da cabeça, se for mais (yordle). Os outros: do pé à cabeça em repouso, ou 80% do topo da malha se a cabeça fica abaixo de 55% dele. A regra é uma por campeão, decidida na skin padrão
corpo_ok|0/1|C|achou bacia e pelo menos 4 pontas (cabeça, mãos, pés, cotovelos, joelhos); 0 = as medidas de corpo usam os 40 primeiros ossos
aditivo|0/1|E|o arquivo guarda só a diferença (translação zero): medido sobre a pose de repouso
ossos_do_clipe|n|E|ossos que o arquivo anima
denso|0/1|E|1 = um valor por quadro; 0 = chaves comprimidas ligadas por Catmull-Rom
curva_pesada|0/1|E|a tangente da curva leva em conta a distância entre as chaves (bit 4 do cabeçalho)
erro_giro|°|E|erro de giro que a compressão aceitou, escrito no cabeçalho
erro_reta|°|C|maior erro de quem liga as chaves por reta em vez de Catmull-Rom
chaves|n|E|chaves guardadas
chaves_por_s|1/s|C|chaves de giro por osso por segundo (média dos ossos): onde a compressão, e antes dela o animador, precisou de pose
chaves_max_s|1/s|C|o mesmo, no osso com mais chaves
chaves_desigual|razão|C|desvio ÷ média do intervalo entre chaves: 0 = chaves a passo igual; alto = juntas em volta dos acentos
giro_medio|°/s|C|velocidade de giro local, média dos ossos da malha
giro_p95|°/s|C|o mesmo, percentil 95
giro_acel_p95|°/s²|C|aceleração angular local, percentil 95
rom_medio|°|C|amplitude de cada junta (maior afastamento entre duas poses), média dos ossos da malha
vel|%/s|C|velocidade das pontas vista da bacia (girar ou levar o boneco inteiro não conta)
vel_p95|%/s|C|o mesmo, percentil 95
vel_mundo|%/s|C|velocidade das pontas e da bacia no mundo
acel_p95|%/s²|C|aceleração das pontas, percentil 95
tranco_rms|%/s³|C|tranco (jerk) das pontas, valor eficaz
tranco_p95|%/s³|C|tranco, percentil 95
snap_p95|%/s⁴|C|estalido (snap), a quarta derivada, percentil 95
snap_rms|%/s⁴|C|estalido, valor eficaz
liso|ln|C|LDLJ: tranco sem dimensão em janelas de 0,5 s (Balasubramanian 2015); perto de zero é mais liso
contraste|0-1|C|Gini da energia: 0 = tudo igual o tempo todo
estalo|razão|C|pico ÷ média da energia
parado_vivo|0-1|C|fração do tempo quase parado, mas não morto (1 a 20% do pico): "moving hold"
congela|0-1|C|fração dos quadros em que nada anda mais que 0,02% da altura
abertura|altura²|C|área do retângulo que as pontas ocupam de frente: tamanho da silhueta
abertura_varia|altura²|C|quanto essa área muda no clipe
c0_salto|%|C|maior passo de uma ponta entre dois quadros: descontinuidade de posição se destoa da velocidade
c1_salto|%/s|C|maior degrau de velocidade entre quadros vizinhos
c2_salto|%/s²|C|maior degrau de aceleração entre quadros vizinhos
c1_rel|razão|C|c1_salto ÷ velocidade p95
emenda_c0|%|C|distância entre a primeira e a última pose (pior osso)
emenda_c1|%/s|C|degrau de velocidade na emenda do ciclo
emenda_rel|razão|C|degrau da emenda ÷ p95 dos degraus de dentro do clipe: acima de 1 a emenda aparece mais que o resto
emenda_giro|°|C|diferença de giro na emenda, percentil 95 dos ossos
freq_dominante|Hz|C|frequência com mais energia no movimento das pontas
freq_95|Hz|C|frequência abaixo da qual estão 95% da energia
entra_suave|0-1|C|em que fração do gesto cai o pico de velocidade: 0,5 = simétrico, menos = arranca rápido e freia devagar
forma_vel|razão|C|pico ÷ média da velocidade do gesto: reta 1,0; smoothstep 1,5; tranco mínimo 1,875; acima, estalo
gesto_ms|ms|C|duração de um gesto (de parada a parada), média pesada pelo pico
gestos_por_s|1/s|C|gestos por ponta por segundo
arco_corda|razão|C|caminho ÷ distância em linha reta do gesto: 1 = trilho reto; 1,57 = meia-volta
quebra|°/quadro|C|quanto a trajetória das pontas vira de um quadro (1/30 s) para o outro, pesado pela rapidez
curvatura|1/%|C|curvatura média das trajetórias, pesada pela rapidez
giro_quadril|°/s|C|velocidade média de giro da bacia
giro_peito|°/s|C|do peito
giro_cabeca|°/s|C|da cabeça
giro_mao|°/s|C|das mãos
giro_pe|°/s|C|dos pés
atraso_peito|ms|C|quanto o peito chega depois da bacia (melhor correlação dos giros)
atraso_cabeca|ms|C|cabeça depois da bacia
atraso_mao|ms|C|mãos depois da bacia
atraso_pe|ms|C|pés depois da bacia
sobreposicao|ms|C|média dos atrasos em módulo: 0 = tudo junto
ordem|-1 a 1|C|1 = a onda sai da bacia e chega à mão; -1 = o contrário
parada_espalha_ms|ms|C|desvio da hora em que cada parte para: 0 = tudo para junto
juntos|-1 a 1|C|correlação média entre a rapidez das pontas
quadril_inclina|°|C|inclinação média da bacia para a frente
quadril_balanca|°|C|quanto ela balança para a frente e para trás
quadril_tomba|°|C|para os lados
quadril_gira|°|C|em volta do eixo vertical
peito_inclina|°|C|inclinação média do peito para a frente
peito_balanca|°|C|balanço do peito
peito_tomba|°|C|tombo lateral do peito
peito_gira|°|C|giro do peito
cabeca_inclina|°|C|inclinação média da cabeça para a frente
cabeca_balanca|°|C|balanço da cabeça
cabeca_tomba|°|C|tombo lateral da cabeça
cabeca_gira|°|C|giro da cabeça
contra|-1 a 1|C|correlação do giro do peito com o da bacia: -1 = contra-rotação de quem corre
torce|°|C|torção máxima entre peito e bacia
cabeca_estavel|razão|C|giro da cabeça ÷ giro do peito: menos de 1 = a cabeça se segura
olhar_giro|°|C|quanto a cabeça gira em relação ao peito
olhar_alto|°|C|quanto ela sobe e desce em relação ao peito
cabeca_antes_ms|ms|C|quanto a cabeça vira antes do peito (só com giro > 8° e correlação > 0,5)
assimetria|%|C|diferença média entre a pose e o espelho dela
tronco_inclina|°|C|linha bacia-pescoço, mediana, + para a frente
tronco_varre|°|C|quanto essa linha varre de perfil
tronco_lado|°|C|e de frente
joelho_min|°|C|joelho mais esticado (0 = reto)
joelho_max|°|C|joelho mais dobrado
joelho_varia|°|C|amplitude do joelho
cotovelo_min|°|C|cotovelo mais esticado
cotovelo_max|°|C|mais dobrado
cotovelo_varia|°|C|amplitude
quadril_sobe|%|C|sobe e desce da bacia
quadril_alto|razão|C|altura média da bacia ÷ altura em repouso: abaixo de 1 = agachado
gira_total|°|C|quanto a bacia girou do começo ao fim
desloca|%|C|maior afastamento da bacia no chão
golpe_ms|ms|C|duração do golpe: a mão anda no rumo dele a mais de 15 % do pico
bate_ms|ms|C|hora do pico de velocidade da mão que manda, desde o começo do clipe
golpe_em|0-1|C|a mesma hora em fração do clipe
golpe_vel|%/s|C|velocidade da mão no pico
antecipa|%|C|quanto a mão recua, na direção contrária ao golpe, antes dele
antecipa_ms|ms|C|do começo do recuo ao começo do golpe
antecipa_rel|0-1|C|recuo ÷ curso do golpe
avanca|%|C|curso do golpe, do recuo ao fim
passa|% alt|C|do ponto mais longe até a primeira parada de 3 quadros; vazio se a mão não para
segura_ms|ms|C|maior trecho quase parado ANTES do golpe (energia abaixo de 15 % do pico)
segura_depois_ms|ms|C|maior trecho quase parado DEPOIS do golpe, seguido de mais movimento
assenta_ms|ms|C|do pico até a energia cair abaixo de 15%
pico_dura_ms|ms|C|tempo acima da metade da velocidade máxima
passada|%|C|comprimento de uma passada inteira (dois passos): velocidade da esteira x período
cadencia|passos/s|C|passos por segundo
esteira|%/s|C|velocidade com que o pé de apoio é levado para trás
esteira_ms|u/s|C|a mesma, em unidades do jogo por segundo (com a escala da skin): a velocidade em que o pé não escorrega
esteira_dir|°|C|direção para onde o chão corre: 0 = para trás
apoio|0-1|S|fração do tempo com o pé no chão. Apoio = pé baixo (35% de baixo da subida) e na velocidade da esteira (até 35% de diferença)
duplo_apoio|0-1|S|os dois pés no chão
voo|0-1|S|nenhum pé no chão
largura_passo|%|C|distância lateral entre as linhas dos dois pés
pe_altura|%|C|quanto o tornozelo sobe
pe_desliza|razão|C|variação da velocidade do pé apoiado ÷ velocidade da esteira: 0 = cravado
simetria_passo|-1 a 1|C|um pé repete o outro meia passada depois
passos_no_clipe|n|C|passos dentro do clipe
cm_alto|%|S|altura média do centro de massa. Massa = área da malha de cada osso (casca, densidade igual)
cm_sobe|%|S|sobe e desce do centro de massa
cm_lado|%|S|vai de lado
cm_frente|%|S|vai para a frente e para trás
cm_vel|%/s|S|velocidade média
cm_acel_p95|%/s²|S|aceleração, percentil 95
cm_fora_apoio|%|S|distância no chão entre o centro de massa e a linha dos pés de apoio, percentil 95: alto = em desequilíbrio, a cair ou a pular
no_ar|0-1|S|fração do tempo com os dois pés mais de 5% acima do chão
volume_varia|razão|S|quanto muda o volume dado pela ESCALA dos ossos (não vê a malha esticada entre juntas)
tronco_comprido|razão|C|comprimento do tronco no quadro mais esticado ÷ mediana do clipe
tronco_volume|razão|S|volume da malha do tronco nesse mesmo quadro ÷ mediana (pela nuvem de vértices deformada)
raio_giro|% alt|S|distância típica da massa ao eixo vertical do corpo: quanto custa girá-lo (inércia = quadrado)
mao_no_chao|0-1|S|em clipe de andar ou correr, fração do tempo em que a palma desce tão fundo quanto o pé (até 8% da altura acima dele): acha CANDIDATO a galope; lâmina arrastada e voo também dão alto (ver `galope`)
galope|0/1|I|1 = campeão de dois pés correndo com mão no chão a cada passo; lista feita olhando a imagem (`catalogo.GALOPES`)
sola_alta|% alt|C|altura do ponto mais baixo da sola no clipe de andar ou correr; 10 ou mais = não toca o chão, e a passada não é calculada
pe_por|0/1|C|1 = marcha medida em quatro pontos da sola; 0 = só no osso do pé
esconde|0-1|S|fração da malha em ossos encolhidos a zero: peça escondida
strain_max|razão|C|maior esticão de um membro (comprimento ÷ repouso - 1)
strain_min|razão|C|maior encolhimento (negativo)
strain_onde|nome|C|qual membro
strain_tempo|0-1|C|fração do tempo com algum membro fora de ±5%
strain_recupera_ms|ms|C|do pico do esticão até voltar a 25% dele
strain_entra_ms|ms|C|de 25% até o pico
strain_vel|-1 a 1|C|correlação do esticão com a velocidade da ponta do membro: alto = o esticão serve ao movimento
strain_vel_pico|cm/s|C|velocidade da ponta no pico do esticão
'''
_CAD = '''
tipo|nome|I|cauda, asa, tentáculo, cabelo, pano ou outro, pelo nome do osso
gomos|n|E|ossos da cadeia
comp|razão|C|comprimento ÷ altura do personagem
freq_hz|Hz|C|frequência com mais energia na ponta, vista da base
freq_95|Hz|C|frequência que contém 95% da energia
curvatura|°/%|C|dobra total ÷ comprimento
dobra|°|C|dobra média por junta
dobra_max|°|C|percentil 95
torcao|°|C|giro médio de cada gomo em torno do próprio eixo, contra o gomo anterior e o repouso
torcao_max|°|C|percentil 95 da torção: o máximo que a Riot usa, não um limite escrito
giro_raiz|°/s|C|giro do primeiro gomo visto da base
giro_meio|°/s|C|do meio
giro_ponta|°/s|C|do último
amp_raiz|°|C|amplitude do primeiro gomo
amp_ponta|°|C|do último
ponta_vel|comprimentos/s|C|velocidade da ponta sem a carona do corpo
ponta_vel95|comprimentos/s|C|percentil 95
ponta_tranco|%/s³|C|tranco da ponta
atraso_gomo_ms|ms|C|quanto cada gomo atrasa do anterior: a onda descendo a cadeia
onda|0-1|C|fração das juntas em que essa onda existe (correlação > 0,4)
forma|%|C|quanto a forma muda, já alinhada
segue_ms|ms|C|atraso da ponta contra o arrasto da base
segue_corr|-1 a 1|C|correlação desse atraso
propria|0-1|C|movimento próprio ÷ (próprio + carona)
persiste_ms|ms|C|quanto a ponta ainda se mexe depois que a base parou
base_giro|°/s|C|giro da parte do corpo que a segura
estica|razão|C|quanto o comprimento varia
congela|0-1|C|fração do tempo em que a ponta não anda, vista da base
leva_raiz|razão|C|quanto do giro do corpo a raiz leva no mundo: 1 = colada
leva_raiz_ms|ms|C|com que atraso
leva_meio|razão|C|o meio
leva_meio_ms|ms|C|atraso
leva_ponta|razão|C|a ponta
leva_ponta_ms|ms|C|atraso
penetra|%|S|quanto entra no corpo. Corpo = cápsulas (eixo do osso, grossura mediana da malha)
penetra_tempo|0-1|S|fração do tempo com mais de 1% para dentro
penetra_repouso|%|S|quanto já entra na pose de repouso
'''


def _le(t):
    return {l.split('|')[0]: dict(unidade=l.split('|')[1], origem=ORIGEM[l.split('|')[2]], e=l.split('|')[3]) for l in t.strip().splitlines()}


MEDIDAS, CADEIAS = _le(_T), _le(_CAD)
CHAVES = {'conteudo', 'anm', 'ch', 'skin', 'skl', 'categoria', 'cadeia'}


def falta(colunas, onde=MEDIDAS):
    return sorted(set(colunas) - set(onde) - CHAVES)


def gravar():
    (BASE / 'dados').mkdir(parents=True, exist_ok=True)
    (BASE / 'dados/dicionario.json').write_text(json.dumps(dict(origens=ORIGEM, medidas=MEDIDAS, cadeias=CADEIAS), ensure_ascii=False, indent=1))
    return len(MEDIDAS), len(CADEIAS)
