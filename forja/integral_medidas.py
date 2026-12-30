"""A ação inteira em curvas, quadro a quadro, também no que ninguém pediu: `medir(proj, ['run', 'sombra:run'], original=False)`.

  {'series': [{propriedade, regiao, lado, clipe, variante, unidade, valores, fps, metodo, resumo, limite, ...}], 'lacunas': [texto], 'dependencias': {...}}

Uma série é única por (propriedade, regiao, lado, clipe, variante). `regiao` é `familia` ou `familia:peça` ('soltas:Tent_AE', 'arma:L_Weapon', 'emenda:Spell3>Run'); a família vem antes
dos dois pontos. `lado`: 'l', 'r' ou 'c'. `valores` tem um número por quadro do arquivo, None onde a medida não existe (velocidade no quadro 0, peça escondida, mão longe da arma, rosto sem efeito aceso).
Propriedade sem nenhum valor fica fora e deixa o motivo em `lacunas`.
As exceções são as emendas: um número por passo da troca simulada, como diz o `metodo`. `variante` é o hash do clipe no grafo, e o tempo é o dela (`mTickDuration`; sem o campo, 30).

`limite` só existe onde há base técnica ou onde a ferramenta já usa um número (`fonte` diz qual). No resto é None: não há simetria, elasticidade nem folga artística que valha para toda
skin. Aí o que se tem é a própria curva: `resumo.pior` (quadro e trecho), `atipicos` (quadros que destoam do resto do MESMO clipe) e a mesma medida com `original=True`.
Nada aqui aprova. O que não deu para medir está em `lacunas`.
"""
import re
from types import SimpleNamespace
import numpy as np
from . import anatomia, contato, formatos as fm, funcional as fu, grafo, inventario, medidas
from .assinaturas import digest
from .deformacoes import superficie
from .esqueleto import orto, quat
from .imagens import Modelo

PINTURA = dict(estica='razao', comprime='razao', anisotropia='razao', eixo_u='razao', eixo_v='razao', cisalha='graus', texel='razao')
LADOS = dict(esquerdo='l', direito='r', centro='c')

VERSAO = 1
UNIDADES = {                                                            # propriedade -> unidade. `<junta>`: as chaves de JUNTAS
    **{f'{j}_{k}': u for j in ('quadril', 'pescoco', 'cabeca', 'ombro', 'cotovelo', 'mao', 'coxa', 'joelho', 'pe', 'dedo') for k, u in dict(
        rotacao_velocidade='graus/s', rotacao_aceleracao='graus/s2', rotacao_descontinuidade='graus', velocidade='cm/s', aceleracao='cm/s2').items()},
    **{f'{j}_intermediario_rotacao_descontinuidade': 'graus' for j in ('pescoco', 'cabeca', 'ombro', 'cotovelo', 'mao', 'coxa', 'joelho', 'pe', 'dedo')},
    **dict.fromkeys(('joelho_dobra', 'joelho_abre', 'joelho_torcao', 'canela_torcao', 'cotovelo_dobra', 'antebraco_torcao', 'tronco_inclinacao', 'tronco_inclinacao_lateral', 'tronco_curvatura',
                     'tronco_torcao', 'boca_abertura', 'cadeia_dobra', 'empunhadura_giro', 'eixo_guinada', 'eixo_arfagem', 'pe_aponta', 'pe_apoio_direcao'), 'graus'),
    **dict.fromkeys(('braco_comprimento', 'antebraco_comprimento', 'coxa_comprimento', 'canela_comprimento', 'pe_comprimento', 'pescoco_comprimento', 'perna_alcance', 'mao_escala', 'cabeca_escala',
                     'escala_local_min', 'escala_local_max', 'tronco_comprimento', 'tronco_corda', 'tronco_corda_por_flexao', 'tronco_espessura_lateral', 'tronco_espessura_profundidade',
                     'tronco_volume', 'tronco_volume_aproximado', 'cadeia_comprimento', 'malha_aresta_p99'), 'razao'),
    **dict.fromkeys(('altura', 'pe_altura', 'pe_abaixo_do_chao', 'corpo_abaixo_do_chao', 'cadeia_descontinuidade', 'interseccao', 'apendice_interseccao', 'malha_estalo', 'empunhadura_distancia',
                     'empunhadura_desliza', 'empunhadura_desliza_no_eixo', 'cadeia_raiz_desloca'), 'cm'),
    **dict.fromkeys(('mao_pega_velocidade', 'arma_pega_velocidade', 'cadeia_raiz_velocidade'), 'cm/s'), 'cadeia_segmento_giro': 'graus/s', 'peca_visivel': '0/1',
    'rosto_muda': 'dE', 'rosto_contraste': 'L*', 'rosto_coberto': '%', 'pe_apoio': '0/1', 'pe_desliza': 'cm/s', 'cadeia_ponta_velocidade': 'cm/s', 'empunhadura_velocidade': 'cm/s', 'passo_de_rotacao': 'graus/quadro', 'coordenacao_progresso': 'fracao',
    'emenda_rotacao': 'graus/quadro', 'emenda_deslocamento': 'cm/quadro',
    **{f'pintura_{m}': u for m, u in PINTURA.items()}, **{f'pintura_{m}_sem_numero': '%' for m in PINTURA}}

# junta: (contra quem gira, família). O giro é o da junta em relação à anterior do corpo, com os ossos do meio já somados
JUNTAS = dict(quadril=(None, 'tronco'), pescoco=('quadril', 'tronco'), cabeca=('pescoco', 'cabeca'), ombro=('pescoco', 'bracos'), cotovelo=('ombro', 'bracos'), mao=('cotovelo', 'bracos'),
              coxa=('quadril', 'pernas'), joelho=('coxa', 'pernas'), pe=('joelho', 'pernas'), dedo=('pe', 'pernas'))
ANDAM_JUNTAS = (('quadril', 'pescoco'), ('pescoco', 'cabeca'), ('pescoco', 'ombro_l'), ('pescoco', 'ombro_r'), ('ombro_l', 'mao_l'), ('ombro_r', 'mao_r'), ('ombro_l', 'ombro_r'),
                ('coxa_l', 'coxa_r'), ('coxa_l', 'joelho_l'), ('coxa_r', 'joelho_r'), ('quadril', 'coxa_l'), ('quadril', 'coxa_r'))
ARMA = r'(?:^|_)armas?(?:_|\d|$)|weapon|sword|blade|(?<!el)bow(?!l)|spear|staff|hammer|shield|dagger|knife|scythe|lance|katana|glaive|halberd|pistol|rifle|cannon|(?:^|_)(?:axe|gun|mace|whip)'
DOBRA = 15.                                                             # graus: abaixo disto o membro está reto e a direção do joelho não existe (o mesmo de `funcional`)
ENCOLHIDO = .3                                                          # escala do osso que a Riot usa para esconder peça (o mesmo de `contato.Pele.visto`)
CHAO, TOCA = 3., .02                                                    # % da altura: pé apoiado (o mesmo de `cena_validacao`); metros: pele da mão encostada na arma
RUIDO = {'graus': .5, 'cm': .5}                                         # por quadro: abaixo disto é a compressão do ANM, e não conta como quadro atípico
MISTURA = .2                                                            # s: troca sem entrada na tabela do grafo, segundo a lol-meta-wiki (não medido no cliente)
SEM_LIMITE = 'sem limite universal: compare com original=True, com o pedido ou com o resto da curva'


def _limite(valor, fonte, tipo='ferramenta', sentido='max'):
    return dict(valor=valor, sentido=sentido, tipo=tipo, fonte=fonte)


def _anda(X):
    """Módulo do passo por quadro; o quadro 0 não tem passo."""
    return np.r_[np.nan, np.linalg.norm(np.diff(X, axis=0), axis=-1)]


def _muda(V):
    """Módulo da mudança do passo V (n-1, 3), no quadro do meio."""
    return np.r_[np.nan, np.linalg.norm(np.diff(V, axis=0), axis=-1), np.nan][:len(V) + 1]


def _fora_do_meio(X):
    """Distância de cada quadro ao meio dos dois vizinhos: movimento rápido e contínuo dá pouco; estalo de um quadro dá o estalo inteiro."""
    r = np.full(len(X), np.nan)
    r[1:-1] = np.linalg.norm(X[1:-1] - (X[:-2] + X[2:]) / 2, axis=-1)
    return r


def _fora_do_meio_q(q):
    r = np.full(len(q), np.nan)
    if len(q) > 2:
        b = q[2:] * np.where((q[:-2] * q[2:]).sum(-1) < 0, -1, 1)[:, None]
        r[1:-1] = medidas.entre(q[1:-1], fu._unit(q[:-2] + b))
    return r


def _resumo(v, fps, ref=None):
    """Extremos, percentis, duração e o trecho em volta do quadro mais longe de `ref` (sem `ref`, a mediana do próprio clipe)."""
    bom = np.isfinite(v)
    r = dict(medidos=int(bom.sum()), duracao_ms=round((len(v) - 1) / fps * 1000, 1))
    if not bom.any():
        return r
    contra = float(np.median(v[bom])) if ref is None else ref
    longe = np.where(bom, np.abs(v - contra), -1.)
    q = a = b = int(longe.argmax())
    while longe[q] > 0 and a and longe[a - 1] >= longe[q] / 2:
        a -= 1
    while longe[q] > 0 and b < len(v) - 1 and longe[b + 1] >= longe[q] / 2:
        b += 1
    p = np.percentile(v[bom], (5, 50, 95))
    return r | dict(min=_n(np.nanmin(v)), quadro_min=int(np.nanargmin(v)), max=_n(np.nanmax(v)), quadro_max=int(np.nanargmax(v)), p5=_n(p[0]), p50=_n(p[1]), p95=_n(p[2]),
                    pior=dict(quadro=q, valor=_n(v[q]), de=a, ate=b, duracao_ms=round((b - a + 1) / fps * 1000, 1), contra=_n(contra), criterio='trecho seguido com ao menos metade do maior afastamento'))


def _n(x):
    return round(float(x), 4) if np.isfinite(x) else None


def _volta(v, ref=1.):
    """Quanto do maior afastamento do repouso ainda existe no fim (mediana do último oitavo, como `funcional.encolhe_que_fica`). Só números: quem diz se devia voltar é a ação."""
    fim = v[-max(2, len(v) // 8):]
    if not np.isfinite(v).any() or not np.isfinite(fim).all():
        return None
    q = int(np.nanargmax(np.abs(v - ref)))
    d, f = float(v[q] - ref), float(np.median(fim) - ref)
    return dict(referencia=ref, fonte='repouso do SKL', quadro_do_pior=q, desvio_no_pior=_n(d), desvio_no_fim=_n(f), fracao_recuperada=_n(1 - f / d) if abs(d) > .01 else None)


class _Coleta:
    """Séries de um arquivo, ainda por quadro. `ordem` = quantas vezes a unidade divide por segundo: cada variante multiplica pelo seu ritmo."""

    def __init__(self, n, lacunas, onde, so=None):
        self.n, self.itens, self.lacunas, self.onde, self.so = n, [], lacunas, onde, so

    def __call__(self, prop, regiao, lado, v, metodo, ordem=0, ref=None, limite=None, atraso=None, ruido=None, **mais):
        v = np.asarray(v, float)
        if mais.pop('por_quadro', True) and len(v) != self.n:
            raise ValueError(f'{prop}: {len(v)} valores para {self.n} quadros')
        UNIDADES[prop]                                                  # nome fora do contrato para aqui
        if self.so is not None and prop not in self.so:
            return
        if np.isfinite(v).any():
            self.itens.append(dict(prop=prop, regiao=regiao, lado=lado, v=v, metodo=metodo, ordem=ordem, ref=ref, limite=limite, atraso=atraso, ruido=ruido, mais=mais))
        else:
            self.falta(f'{prop} ({regiao}, {lado}): nenhum quadro mensurável')

    def falta(self, txt):
        if (t := f'{self.onde}: {txt}') not in self.lacunas:
            self.lacunas.append(t)

    def tenta(self, nome, faz, *a, serve=()):
        """Uma medida que falha vira lacuna com o motivo; as outras seguem. `serve`: as propriedades que ela dá. Se ninguém pediu nenhuma, nem roda."""
        if self.so is not None and serve and not self.so & set(serve):
            return
        try:
            faz(self, *a)
        except Exception as x:                                          # noqa: BLE001  o erro aparece em `lacunas`
            self.falta(f'{nome} não medido: {type(x).__name__}: {str(x)[:160]}')

    def series(self, clipe, variante, fps):
        for i in self.itens:
            v, r = i['v'] * fps ** i['ordem'], dict(i['mais'])
            if i['ruido']:
                x = np.where(np.isfinite(i['v']), i['v'], 0.)
                med = np.median(x)
                r['atipicos'] = [int(q) for q in np.flatnonzero(x > max(i['ruido'], 2 * med, med + 6 * 1.4826 * np.median(np.abs(x - med))))]
            if i['atraso']:
                ms, c = medidas._defasa(*i['atraso'], fps)
                r.update(atraso_ms=ms, correlacao=c)
            yield dict(propriedade=i['prop'], regiao=i['regiao'], lado=i['lado'], clipe=clipe, variante=variante, unidade=UNIDADES[i['prop']], valores=[_n(x) for x in v], fps=fps,
                       metodo=i['metodo'], resumo=_resumo(v, fps, i['ref']), limite=i['limite'], **({} if i['limite'] else dict(sem_limite=SEM_LIMITE)), **r)


# ------------------------------------------------------------------ ossos
def _corpo(E):
    """{parte: osso}, também em criatura que `anatomia.achar` recusa por faltar braço ou perna."""
    return {k: int(i) for k, i in (anatomia.achar(E) or anatomia.corpo_amplo(E)).items() if i is not None}


def _caminho(E, de, ate):
    """Ossos de `ate` subindo até `de`, na ordem do corpo; None se um não descende do outro."""
    r = [ate]
    while r[-1] != de:
        if E.pai[r[-1]] < 0:
            return None
        r.append(int(E.pai[r[-1]]))
    return r[::-1]


def _lado(k):
    return (k[:-2], k[-1]) if k[-2:] in ('_l', '_r') else (k, 'c')


def _cinematica(c, E, W, o):
    c.R = {k: orto(W[:, i]) for k, i in o.items()}
    c.giro = {}
    for k, i in o.items():
        j, l = _lado(k)
        if j not in JUNTAS:
            continue
        pai, fam = JUNTAS[j]
        base = pai and next((x for x in (f'{pai}_{l}', pai) if x in o), None)
        if pai and base is None:
            c.falta(f'{k}: sem a junta {pai} no esqueleto, o giro é o do mundo')
        L = np.swapaxes(c.R[base], 1, 2) @ c.R[k] if base else c.R[k]
        q, contra = quat(L), f'contra {E.nomes[o[base]]}' if base else 'no mundo'
        passo = np.degrees(medidas._giro(q[:, None])[:, 0])
        c.giro[k] = np.r_[0., np.linalg.norm(passo, axis=1)]
        c(f'{j}_rotacao_velocidade', fam, l, np.r_[np.nan, c.giro[k][1:]], f'giro de {E.nomes[i]} {contra}, do quadro anterior a este', 1, 0., ruido=RUIDO['graus'])
        c(f'{j}_rotacao_descontinuidade', fam, l, _fora_do_meio_q(q), f'graus entre {E.nomes[i]} {contra} e o meio dos quadros vizinhos', 0, 0., ruido=RUIDO['graus'])
        X = W[:, i, :3, 3] * 100
        c(f'{j}_velocidade', fam, l, _anda(X), f'junta {E.nomes[i]} no espaço do modelo, sem o deslocamento do campeão no mapa', 1, 0., ruido=RUIDO['cm'])
        if c.n > 2:
            c(f'{j}_rotacao_aceleracao', fam, l, _muda(passo), 'mudança do vetor de giro entre dois passos', 2, 0.)
            c(f'{j}_aceleracao', fam, l, _muda(np.diff(X, axis=0)), 'mudança do vetor de velocidade entre dois passos', 2, 0.)
        meio = (_caminho(E, o[base], i) or [])[1:-1] if base else []
        if meio and c.n > 2:                                            # a soma pode ficar lisa com dois ossos do meio brigando entre si
            D = np.stack([_fora_do_meio_q(quat(np.swapaxes(orto(W[:, E.pai[x]]), 1, 2) @ orto(W[:, x]))) for x in meio], 1)
            c(f'{j}_intermediario_rotacao_descontinuidade', fam, l, D.max(1), 'o pior entre os ossos do meio: ' + ', '.join(E.nomes[x] for x in meio), 0, 0., ruido=RUIDO['graus'])
    for k, onde in (('quadril', 'tronco:bacia'), ('pescoco', 'tronco:pescoco'), ('cabeca', 'cabeca')):     # só o eixo do corpo: a mão desce quando quer, e não diz a fase de uma queda
        if k in o:
            c('altura', onde, 'c', W[:, o[k], 2, 3] * 100, f'junta {E.nomes[o[k]]} acima do chão do arquivo')
    if c.n < 3:
        c.falta(f'{c.n} quadros: sem aceleração nem descontinuidade')


def _direcoes(W, o):
    """Esquerda e frente do corpo no chão, pela linha das coxas (as de `funcional.medir`)."""
    q = W[:, o['coxa_l'], :3, 3] - W[:, o['coxa_r'], :3, 3]
    lado = fu._unit(q * [1, 1, 0])
    return q, lado, np.stack([lado[:, 1], -lado[:, 0], 0 * lado[:, 0]], 1)


def _membros(c, E, W, o):
    p = {k: W[:, i, :3, 3] for k, i in o.items()}
    eixos = _direcoes(W, o) if {'coxa_l', 'coxa_r'} <= o.keys() else None
    for l, s in (('l', 1), ('r', -1)):
        if all(f'{k}_{l}' in p for k in ('coxa', 'joelho', 'pe')):
            a, m, b = (p[f'{k}_{l}'] for k in ('coxa', 'joelho', 'pe'))
            dobra = fu._ang(m - a, b - m)
            c('joelho_dobra', 'pernas', l, dobra, 'ângulo entre coxa e canela (0 = reta)')
            if eixos and (dobra > DOBRA).any():
                _, lado, frente = eixos
                polo = m - (a + b) / 2
                polo = polo - fu._unit(b - a) * (polo * fu._unit(b - a)).sum(1, keepdims=True)
                g = np.degrees(np.arctan2(s * (polo * lado).sum(1), (polo * frente).sum(1)))
                c('joelho_abre', 'pernas', l, np.where(dobra > DOBRA, g, np.nan), f'para onde o joelho aponta (0 = frente, + = fora); sem valor com a perna reta (menos de {DOBRA:g} graus)')
            c('joelho_torcao', 'pernas', l, fu._torce(c.R[f'coxa_{l}'], c.R[f'joelho_{l}'], fu._unit(b - m)), 'giro da canela em volta dela mesma contra a coxa, a partir do quadro 0; existe também com a perna reta')
            c('canela_torcao', 'pernas', l, fu._torce(c.R[f'joelho_{l}'], c.R[f'pe_{l}'], fu._unit(b - m)), 'giro do pé contra a canela em volta dela, a partir do quadro 0')
            rep = sum(np.linalg.norm(E.bind[o[f'{x}_{l}'], :3, 3] - E.bind[o[f'{y}_{l}'], :3, 3]) for x, y in (('coxa', 'joelho'), ('joelho', 'pe')))
            c('perna_alcance', 'pernas', l, np.linalg.norm(b - a, axis=1) / rep, 'quadril ao pé, contra a perna esticada no repouso', ref=1.)
        else:
            c.falta(f'perna {l}: juntas não reconhecidas')
        if all(f'{k}_{l}' in p for k in ('ombro', 'cotovelo', 'mao')):
            a, m, b = (p[f'{k}_{l}'] for k in ('ombro', 'cotovelo', 'mao'))
            c('cotovelo_dobra', 'bracos', l, fu._ang(m - a, b - m), 'ângulo entre braço e antebraço (0 = reto)')
            c('antebraco_torcao', 'bracos', l, fu._torce(c.R[f'cotovelo_{l}'], c.R[f'mao_{l}'], fu._unit(b - m)), 'giro da mão contra o antebraço em volta dele, a partir do quadro 0')
        else:
            c.falta(f'braço {l}: juntas não reconhecidas')
    for k, v in (medidas.esticamento(E, W) or {}).items():
        j, l = _lado(k)
        if j == 'tronco':                                               # vai em _tronco, separado da flexão
            continue
        prop = f'{j}_escala' if j in ('mao', 'cabeca') else f'{j}_comprimento'
        c(prop, 'pernas' if j in ('coxa', 'canela', 'pe') else 'cabeca' if j == 'cabeca' else 'bracos', l, v, 'tamanho do osso contra o repouso' if prop.endswith('escala') else 'junta a junta, contra o repouso', ref=1.)
    D = W @ E.inv
    for fam, pontas in (('tronco', (('quadril', 'pescoco', 'c'),)), ('pernas', (('coxa_l', 'pe_l', 'l'), ('coxa_r', 'pe_r', 'r'))), ('bracos', (('ombro_l', 'mao_l', 'l'), ('ombro_r', 'mao_r', 'r')))):
        for de, ate, l in pontas:
            ossos = _caminho(E, o[de], o[ate]) if {de, ate} <= o.keys() else None
            if not ossos:
                continue
            s = np.linalg.svd(D[:, ossos, :3, :3], compute_uv=False)
            pior = lambda k: [E.nomes[ossos[i]] for i in k]
            c('escala_local_min', fam, l, s[..., -1].min(1), 'menor esticão de um eixo entre os ossos do trecho, contra o repouso (valor singular); não depende do comprimento', ref=1., osso=pior(s[..., -1].argmin(1)))
            c('escala_local_max', fam, l, s[..., 0].max(1), 'maior esticão de um eixo entre os ossos do trecho, contra o repouso (valor singular)', ref=1., osso=pior(s[..., 0].argmax(1)))
    if 'cabeca' in o and any(n.lower() == 'jaw' for n in E.nomes):
        from .rosto import graus_da_boca
        c('boca_abertura', 'cabeca', 'c', graus_da_boca(E, W, cabeca=E.nomes[o['cabeca']]), 'mandíbula contra a cabeça, a partir do repouso')


def _eixos(c, E, W, o):
    """Para onde bacia, peito e cabeça estão virados, com sinal: é o que separa girar junto de contra-girar. `coordenacao_progresso` só vê o módulo do giro."""
    col = _caminho(E, o['quadril'], o['pescoco']) if {'quadril', 'pescoco'} <= o.keys() else None
    for nome, i in (('quadril', o.get('quadril')), ('peito', col[-2] if col and len(col) > 2 else None), ('cabeca', o.get('cabeca'))):
        if i is None:
            c.falta(f'eixo do {nome}: osso não reconhecido')
            continue
        f = (orto(W[:, i]) @ orto(E.bind[i][None])[0].T) @ [0., -1., 0.]
        chao = np.hypot(f[:, 0], f[:, 1])
        g, ve = np.full(c.n, np.nan), chao > .3                         # frente quase na vertical: a guinada não existe
        g[ve] = np.degrees(np.unwrap(np.arctan2(f[ve, 0], -f[ve, 1])))
        c('eixo_guinada', 'eixo:' + nome, 'c', g, f'para onde {E.nomes[i]} está virado visto de cima, no espaço do modelo (0 = pose de repouso, + = para a esquerda). Sem valor com a frente quase na vertical', ref=0.)
        c('eixo_arfagem', 'eixo:' + nome, 'c', np.degrees(np.arctan2(f[:, 2], chao)), f'quanto {E.nomes[i]} está inclinado, no espaço do modelo (0 = pose de repouso, + = olha para cima)', ref=0.)


def _coordenacao(c):
    for a, b in ANDAM_JUNTAS:
        x, y = c.giro.get(a), c.giro.get(b)
        if x is None or y is None or min(x.sum(), y.sum()) < 5:         # quem quase não gira não tem progresso
            continue
        c('coordenacao_progresso', f'coordenacao:{a}>{b}', 'c', x.cumsum() / x.sum() - y.cumsum() / y.sum(), f'parte do giro total já feita por {a} menos a de {b}: + = {a} vai na frente. '
          'atraso_ms e correlacao: defasagem das duas velocidades', ref=0., atraso=(x[1:], y[1:]))


# ------------------------------------------------------------------ tronco: dobrar, encurtar, encolher e afinar são coisas diferentes
def _tronco(c, E, W, o, s, vis):
    if not {'quadril', 'pescoco'} <= o.keys() or not (col := _caminho(E, o['quadril'], o['pescoco'])) or len(col) < 2:
        return c.falta('tronco: sem coluna ligando bacia e pescoço')
    X, X0 = W[:, col][..., :3, 3], E.bind[col, :3, 3]          # índice em lista e inteiro no mesmo colchete trocaria os eixos
    comp = lambda P: np.linalg.norm(np.diff(P, axis=-2), axis=-1).sum(-1)
    corda = lambda P: np.linalg.norm(P[..., -1, :] - P[..., 0, :], axis=-1)
    t = comp(X) / comp(X0)
    c('tronco_comprimento', 'tronco', 'c', t, 'soma dos gomos da bacia ao pescoço, contra o repouso. Dobrar não muda este número', ref=1., recuperacao=_volta(t))
    k = corda(X) / corda(X0)
    c('tronco_corda', 'tronco', 'c', k, 'linha reta da bacia ao pescoço, contra o repouso: cai por flexão E por encurtamento', ref=1., recuperacao=_volta(k))
    c('tronco_corda_por_flexao', 'tronco', 'c', k / np.maximum(t, 1e-6), 'corda dividida pelo comprimento: a parte da corda que é só flexão', ref=1., recuperacao=_volta(k / np.maximum(t, 1e-6)))
    dobra = lambda P: fu._ang(np.diff(P, axis=-2)[..., :-1, :], np.diff(P, axis=-2)[..., 1:, :]).sum(-1)
    if len(col) > 2:
        c('tronco_curvatura', 'tronco', 'c', dobra(X) - dobra(X0), 'soma das dobras entre gomos, menos a do repouso', ref=0.)
    if {'coxa_l', 'coxa_r'} <= o.keys():
        q, lado, frente = _direcoes(W, o)
        v = X[:, -1] - X[:, 0]
        c('tronco_inclinacao', 'tronco', 'c', fu._abre((v * frente).sum(1), v[:, 2]), 'bacia ao pescoço contra a vertical (+ = para a frente)')
        c('tronco_inclinacao_lateral', 'tronco', 'c', np.degrees(np.arctan2((v * lado).sum(1), v[:, 2])), 'bacia ao pescoço contra a vertical (+ = para a esquerda)')
        if {'ombro_l', 'ombro_r'} <= o.keys():
            om = W[:, o['ombro_l'], :3, 3] - W[:, o['ombro_r'], :3, 3]
            c('tronco_torcao', 'tronco', 'c', fu._abre(om[:, 1], om[:, 0]) - fu._abre(q[:, 1], q[:, 0]), 'linha dos ombros contra a das coxas, vistas de cima')
    c.tenta('superfície do tronco', _pele_do_tronco, E, W, col, s, vis, t, serve=('tronco_espessura_lateral', 'tronco_espessura_profundidade', 'tronco_volume', 'tronco_volume_aproximado'))


def _pele_do_tronco(c, E, W, col, s, vis, comprimento):
    m, dentro = s.m, np.isin(s.m.ossos, col)
    ids = np.flatnonzero(((m.w * dentro).sum(1) >= .5) & s.usado)
    ids = ids[np.median(vis[:, s.sub[ids]], 0) > .5] if len(ids) else ids
    if len(ids) < 40:
        return c.falta(f'superfície do tronco: só {len(ids)} vértices visíveis presos à coluna')
    some = ~vis[:, np.unique(s.sub[ids])].all(1)                        # peça do tronco apagada neste quadro: a forma não é a mesma, não se compara
    P0, X0 = m.pos[ids], E.bind[col, :3, 3]
    ab = np.diff(X0, axis=0)
    u = np.einsum('vsk,sk->vs', P0[:, None] - X0[:-1], ab) / np.maximum((ab ** 2).sum(1), 1e-9)
    perto = np.linalg.norm(P0[:, None] - X0[:-1] - u.clip(0, 1)[..., None] * ab, axis=-1)
    gomo = np.where(((u >= 0) & (u <= 1)).any(1), np.where((u >= 0) & (u <= 1), perto, np.inf).argmin(1), -1)       # acima do pescoço e abaixo da bacia não é fatia
    P = s.posar(W, ids)
    G = W[:, col, :3, :3] @ np.linalg.inv(E.bind[col, :3, :3])
    grossura, usados = [], []
    for i in range(len(ab)):
        k = np.flatnonzero(gomo == i)
        if len(k) < 20:
            continue
        def mede(Q, A, B, giro):
            e = fu._unit(B - A)
            r = []
            for d in ((1., 0, 0), (0, 1., 0)):
                x = giro @ np.array(d)
                x = fu._unit(x - e * (x * e).sum(-1, keepdims=True))
                h = np.einsum('nvk,nk->nv', Q - A[:, None], x)
                r.append(np.subtract(*np.percentile(h, (95, 5), axis=1)))
            return np.array(r)
        rep = mede(P0[None, k], X0[None, i], X0[None, i + 1], np.eye(3)[None])
        if rep.min() < .01:
            continue
        x = mede(P[:, k], W[:, col[i], :3, 3], W[:, col[i + 1], :3, 3], orto(G[:, i])) / rep
        x[:, some] = np.nan
        grossura.append(x), usados.append(i)
        for prop, v in zip(('tronco_espessura_lateral', 'tronco_espessura_profundidade'), x):
            c(prop, f'tronco:{E.nomes[col[i]]}', 'c', v, f'pele já deformada: largura (p5 a p95 de {len(k)} vértices) atravessada ao gomo {E.nomes[col[i]]}, contra o repouso. Vê o achatado que osso nenhum mostra', ref=1., recuperacao=_volta(v))
    if not usados:
        c.falta('espessura do tronco: nenhum gomo com 20 vértices em volta')
    # volume: só existe numa superfície fechada e orientada. A pele do tronco costuma ser aberta (pescoço, braços, pernas), e aí a lacuna diz isso
    _, solda = np.unique(np.round(P0 / 1e-4).astype(int), axis=0, return_inverse=True)
    solda = solda.ravel()
    rep = np.full(solda.max() + 1, 0); rep[solda] = np.arange(len(ids))
    onde = np.full(len(m.pos), -1); onde[ids] = np.arange(len(ids))
    F = onde[m.F]
    F = rep[solda[F[(F >= 0).all(1)]]]
    F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 2] != F[:, 0])]
    if len(F) < 20:
        return c.falta('volume do tronco: triângulos de menos')
    aberta = _porque_aberta(F)
    if not aberta:
        v0, v = _volume(P0[None], F)[0], _volume(P, F)
        if abs(v0) < 1e-5:
            return c.falta(f'volume do tronco: superfície fechada, mas sem volume no repouso ({v0 * 1e6:.1f} cm3)')
        abriu = np.linalg.norm(P - P[:, rep[solda]], axis=-1).max(1) > 1e-3         # vértices soldados no repouso que a pose separou: deixou de ser fechada
        if abriu.any():
            c.falta(f'volume do tronco: a pose separa a costura em {abriu.sum()} de {len(P)} quadros, sem volume neles')
        r = np.where(some | abriu, np.nan, v / v0)
        return c('tronco_volume', 'tronco', 'c', r, f'volume da pele do tronco, superfície fechada e orientada ({len(F)} triângulos, toda aresta entre duas faces de sentido oposto), contra o repouso '
                 f'({abs(v0) * 1e6:.0f} cm3). Autointerseção não é conferida', ref=1., recuperacao=_volta(r))
    c.falta(f'volume do tronco: sem volume medido, {aberta}. Leia tronco_espessura_*')
    x = _volume_aproximado(P0, P, F)
    if x is None or not usados:                                         # sem a espessura não há segunda conta que limite a dúvida
        return
    r, inc = x
    tubo = np.average([y[0] * y[1] for y in grossura], axis=0, weights=np.linalg.norm(ab[usados], axis=1)) * comprimento
    r, inc = np.where(some, np.nan, r), np.where(some, np.nan, np.maximum(inc, np.abs(r - tubo)))
    c('tronco_volume_aproximado', 'tronco', 'c', r, f'NÃO é volume medido: {aberta}, e cada buraco foi tampado com um leque que não existe na malha, contra o repouso. `incerteza`, por quadro: o maior entre as tampas '
      'não planas e a distância à conta espessura x espessura x comprimento. Não sustenta aprovação nem reprovação', ref=1., recuperacao=_volta(r), incerteza=[_n(y) for y in inc])


def _dirigidas(F):
    """Arestas de cada face, no sentido em que ela as percorre."""
    return np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])


def _pecas(e, n):
    """Rótulo por vértice: quem se liga por uma aresta é da mesma peça."""
    dono = np.arange(n)
    while len(e):
        novo = dono.copy()
        np.minimum.at(novo, e[:, 0], dono[e[:, 1]]); np.minimum.at(novo, e[:, 1], dono[e[:, 0]])
        if (novo == dono).all():
            break
        dono = novo
    return dono


def _porque_aberta(F):
    """'' quando a superfície é uma só peça fechada e orientada: cada aresta é percorrida uma vez em cada sentido. Senão, o motivo."""
    e, n = _dirigidas(F), int(F.max()) + 1
    k, vezes = np.unique(e[:, 0] * n + e[:, 1], return_counts=True)
    r = []
    if x := int((~np.isin(k, e[:, 1] * n + e[:, 0])).sum()):
        r.append(f'{x} arestas sem a face vizinha')
    if x := int((vezes > 1).sum()):
        r.append(f'{x} arestas percorridas duas vezes no mesmo sentido')
    if r:
        return 'superfície aberta ou mal orientada (' + ', '.join(r) + ')'
    x = len(np.unique(_pecas(e, n)[F[:, 0]]))
    return f'{x} peças fechadas que podem se sobrepor' if x > 1 else ''


def _volume(Q, F):
    Q = Q - Q.mean(1, keepdims=True)
    return np.einsum('nfk,nfk->n', Q[:, F[:, 0]], np.cross(Q[:, F[:, 1]], Q[:, F[:, 2]])) / 6


def _volume_aproximado(P0, P, F):
    """Tampa cada buraco com um leque. -> (razão contra o repouso, dúvida das tampas) ou None quando a dúvida passa do próprio número."""
    n, e = len(P0), _dirigidas(F)
    chave, vezes = np.unique(np.r_[e[:, 0] * n + e[:, 1], e[:, 1] * n + e[:, 0]], return_inverse=True)
    saldo = np.bincount(vezes.ravel(), np.r_[np.ones(len(e)), -np.ones(len(e))])
    borda, peso = np.c_[chave // n, chave % n][saldo > 0], saldo[saldo > 0]
    laco = _pecas(borda, n)[borda[:, 0]]

    def conta(Q):
        Q = Q - Q.mean(1, keepdims=True)
        v, duvida = _volume(Q, F), np.zeros(len(Q))
        for x in np.unique(laco):
            k = laco == x
            a, b, w = Q[:, borda[k, 0]], Q[:, borda[k, 1]], peso[k]
            meio = (a + b).mean(1, keepdims=True) / 2
            v += np.einsum('nfk,nfk,f->n', np.broadcast_to(meio, b.shape), np.cross(b, a), w) / 6
            A = (np.cross(b - meio, a - meio) * w[:, None]).sum(1) / 2
            duvida += np.linalg.norm(A, axis=1) * np.sqrt((((a - meio) * fu._unit(A)[:, None]).sum(-1) ** 2).mean(1))       # tampa que não é plana: não se sabe por onde passaria
        return v, duvida
    (v0, d0), (v, d) = conta(P0[None]), conta(P)
    if abs(v0[0]) < 1e-5 or d0[0] > abs(v0[0]):
        return None
    return v / v0[0], (d + d0) / abs(v0[0])


# ------------------------------------------------------------------ pele: chão, arma, cruzamentos, malha
def _chao(c, E, W, o, s, vis):
    m, alt = s.m, float(E.bind[o['cabeca'], 2, 3]) * 100 if 'cabeca' in o else 0.
    piso = _limite(contato.LIMITE['pé abaixo do chão'], 'contato.LIMITE')
    anda = np.abs(W[0, list(o.values()), :3, 3] - W[-1, list(o.values()), :3, 3]).max() < .02
    for l in 'lr':
        ids = np.flatnonzero(np.isin(m.dom, E.descendentes(o[f'pe_{l}'])) & s.usado) if f'pe_{l}' in o else []
        ver = s.visto(W, ids, vis) if len(ids) else np.zeros((c.n, 0), bool)
        if not ver.any():
            c.falta(f'pé {l}: sem pele visível para medir contato com o chão')
            continue
        P = s.posar(W, ids) * 100
        z = np.where(ver, P[..., 2], np.inf).min(1)
        z[~np.isfinite(z)] = np.nan
        c('pe_altura', 'pernas', l, z, 'ponto mais baixo da pele do pé; chão em z = 0 do arquivo', ref=0.)
        c('pe_abaixo_do_chao', 'pernas', l, np.maximum(0, -z), 'quanto a pele do pé passa do chão do arquivo', ref=0., limite=piso)
        if alt <= 0:
            c.falta('apoio do pé: sem cabeça reconhecida não há altura para a folga')
            continue
        apoia = z <= CHAO / 100 * alt
        c('pe_apoio', 'pernas', l, np.where(np.isfinite(z), apoia, np.nan), f'1 = a menos de {CHAO:g}% da altura do campeão do chão (heurística de `cena_validacao`)', ref=0.)
        sola = m.pos[ids, 2] <= np.percentile(m.pos[ids, 2], 25)
        d = np.diff(P[:, sola].mean(1)[:, :2], axis=0)
        k = apoia[1:] & apoia[:-1]
        if {'coxa_l', 'coxa_r'} <= o.keys():
            _, lado, frente = _direcoes(W, o)
            i, s2 = o[f'pe_{l}'], 1 if l == 'l' else -1
            f = (orto(W[:, i]) @ orto(E.bind[i][None])[0].T) @ [0., -1., 0.]
            deitado = np.hypot(f[:, 0], f[:, 1]) > .3
            c('pe_aponta', 'pernas', l, np.where(deitado, np.degrees(np.arctan2(s2 * (f * lado).sum(1), (f * frente).sum(1))), np.nan), 'para onde o pé aponta contra a frente do corpo (0 = pose de repouso, + = para fora)')
            anda_sola = k & (np.linalg.norm(d, axis=1) > RUIDO['cm'])
            if anda_sola.any():
                x = np.c_[d, 0 * d[:, 0]]
                g = np.degrees(np.arctan2(s2 * (x * lado[1:]).sum(1), (x * frente[1:]).sum(1)))
                c('pe_apoio_direcao', 'pernas', l, np.r_[np.nan, np.where(anda_sola, g, np.nan)], f'para onde a sola anda enquanto apoia, contra a frente do corpo (0 = frente, 180 = trás, + = para fora), sem descontar nada. '
                  f'Sem valor abaixo de {RUIDO["cm"]:g} cm por quadro')
        if k.any():
            r = np.linalg.norm(d, axis=1)
            leva = np.median(d[k & (r > .5 * r[k].max())], 0) if anda and r[k].max() > 0 else np.zeros(2)
            v = np.where(k, np.minimum(r, np.linalg.norm(d - leva, axis=1)), np.nan)
            c('pe_desliza', 'pernas', l, np.r_[np.nan, v], 'sola no plano do chão enquanto apoia. ' + ('Clipe que fecha em ciclo: descontada a velocidade mediana do apoio, a do chão que corre' if anda else
              'Não desconta deslocamento que o jogo faça'), 1, 0.)
    fundo = np.full(c.n, 0.)
    for k in range(len(m.nomes)):
        if vis[:, k].any() and len(ids := np.flatnonzero((s.sub == k) & s.usado)):
            fundo = np.maximum(fundo, np.where(s.visto(W, ids, vis), -s.posar(W, ids)[..., 2], 0).max(1) * 100)
    c('corpo_abaixo_do_chao', 'malha', 'c', fundo, 'vértice visível mais fundo de qualquer parte', ref=0., limite=piso)


def _pontos(m, F, teto, passo=.02):
    """Pontos espalhados pela superfície (cabo é triângulo comprido: só pelos vértices, a mão no meio dele pareceria longe). -> vértices do triângulo e pesos"""
    a, b, d = (m.pos[F[:, i]] for i in range(3))
    lado = np.maximum.reduce([np.linalg.norm(x, axis=1) for x in (b - a, d - b, a - d)])
    k = np.clip(np.ceil(lado / passo).astype(int), 1, 24)
    T, B = [], []
    for j in np.unique(k):
        g = np.array([(x, y, j - x - y) for x in range(j + 1) for y in range(j + 1 - x)], float) / j
        f = np.flatnonzero(k == j)
        T.append(np.repeat(f, len(g))); B.append(np.tile(g, (len(f), 1)))
    T, B = np.concatenate(T), np.concatenate(B)
    i = np.linspace(0, len(T) - 1, min(len(T), teto)).astype(int)
    return F[T[i]], B[i]


def _posar_pontos(s, W, tri, pesos):
    usa, volta = np.unique(tri, return_inverse=True)
    return np.einsum('npik,pi->npk', s.posar(W, usa)[:, volta.reshape(-1, 3)], pesos)


def _empunhadura(c, E, W, o, s, vis):
    """A mão no referencial da ARMA: na câmera as duas andam juntas e o escorregão se perde no movimento do braço."""
    m = s.m
    nome_sub = np.array([bool(re.search(ARMA, n, re.I)) for n in m.nomes])
    nome_osso = np.array([bool(re.search(ARMA, n, re.I)) for n in E.nomes])
    corpo = set(o.values())
    v = np.flatnonzero(s.usado & (nome_sub[s.sub] | nome_osso[m.dom]) & (nome_sub[s.sub] | ~np.isin(m.dom, list(corpo))))
    grupos = {}
    for b in np.unique(m.dom[v]):
        r = int(b)
        while r not in corpo and E.pai[r] >= 0 and E.pai[r] not in corpo and (nome_osso[E.pai[r]] or not nome_osso[r]):
            r = int(E.pai[r])
        grupos.setdefault(r, []).append(b)
    achou = False
    for raiz, ossos in grupos.items():
        ids = v[np.isin(m.dom[v], ossos)]
        F = m.F[np.isin(m.F, ids).all(1)]
        ver = s.visto(W, ids, vis).mean(1) > .5
        if not len(F) or not ver.any():
            continue
        achou = True
        tri, pesos = _pontos(m, F, 1500)
        A = _posar_pontos(s, W, tri, pesos)
        preso = next((k for x in (raiz, E.pai[raiz]) if x >= 0 for k, i in o.items() if i == x), E.nomes[E.pai[raiz]] if E.pai[raiz] >= 0 else 'solta')      # o próprio osso antes do pai: arma com peso na mão é da mão, não do cotovelo
        acima = [raiz]
        while E.pai[acima[-1]] >= 0:
            acima.append(int(E.pai[acima[-1]]))
        dono = next((k for i in acima for k, j in o.items() if i == j), '')
        if dono and not dono.startswith('mao_'):                         # a primeira junta do corpo acima dela: peça do peito ou lâmina do antebraço não se segura
            c.falta(f'arma {E.nomes[raiz]}: presa ao corpo ({dono}), não à mão: não há pega para perder')
            continue
        for l in 'lr':
            pele = np.flatnonzero(np.isin(m.dom, E.descendentes(o[f'mao_{l}'])) & s.usado & ~np.isin(np.arange(len(m.pos)), ids)) if f'mao_{l}' in o else []
            FM = m.F[np.isin(m.F, pele).all(1)]
            if not len(FM):
                c.falta(f'arma {E.nomes[raiz]}: sem pele da mão {l}')
                continue
            tm, pm = _pontos(m, FM, 300)
            M, visto = _posar_pontos(s, W, tm, pm), s.visto(W, tm[:, 0], vis)
            D = np.stack([np.sqrt(np.maximum(((a ** 2).sum(1)[None] + (x ** 2).sum(1)[:, None] - 2 * x @ a.T), 0)).min(1) for x, a in zip(M, A)])
            D = np.where(visto & ver[:, None], D, np.inf)
            dist = np.where(np.isfinite(D.min(1)), D.min(1), np.nan)
            reg = f'arma:{E.nomes[raiz]}'
            if not np.isfinite(dist).any() or np.nanmin(dist) > .15:
                if np.isfinite(dist).any():
                    c.falta(f'arma {E.nomes[raiz]}: a mão {l} fica a mais de 15 cm dela o clipe inteiro')
                continue
            mais = dict(presa_a=preso, identificacao='nome de osso ou submesh')
            c('empunhadura_distancia', reg, l, dist * 100, f'menor distância entre a pele da mão e a superfície de {E.nomes[raiz]}', ref=0., **mais)
            toca = np.nan_to_num(dist, nan=np.inf) <= TOCA
            if toca.sum() < 3:
                c.falta(f'arma {E.nomes[raiz]}, mão {l}: encosta em {int(toca.sum())} quadros (folga de {TOCA * 100:g} cm); sem empunhadura para medir. Se devia segurar, compare empunhadura_distancia com o original')
                continue
            quadros = np.flatnonzero(toca)
            pega = np.argsort(np.median(D[quadros], 0))[:30]             # os pontos da pele que seguram
            q0 = quadros[len(quadros) // 2]
            cabo = tri[np.linalg.norm(A[q0] - M[q0, pega].mean(0), axis=1).argmin()]
            b = int(np.bincount(m.dom[cabo]).argmax())
            R = orto(W[:, b])
            x = np.einsum('nji,nj->ni', R, M[:, pega].mean(1) - W[:, b, :3, 3]) * 100
            ref = np.median(x[toca], 0)
            dentro = lambda y: np.where(toca, y, np.nan)
            mais.update(osso_da_arma=E.nomes[b], quadros_em_contato=int(toca.sum()))
            fala = f'pele que segura, no referencial de {E.nomes[b]}, contra a posição mediana dos quadros em contato (até {TOCA * 100:g} cm, heurística)'
            c('empunhadura_desliza', reg, l, dentro(np.linalg.norm(x - ref, axis=1)), fala + '. Trocar a pega de propósito também aparece', ref=0., **mais)
            eixo = np.linalg.svd(m.pos[ids] - m.pos[ids].mean(0), full_matrices=False)[2][0] @ orto(E.bind[b][None])[0]
            c('empunhadura_desliza_no_eixo', reg, l, dentro((x - ref) @ eixo), fala + ', só ao longo do comprimento da arma', ref=0., **mais)
            arma_visivel = lambda y: np.where(ver, y, np.nan)
            cabo_mundo = np.einsum('nij,j->ni', R, ref / 100) + W[:, b, :3, 3]
            c('mao_pega_velocidade', reg, l, arma_visivel(_anda(M[:, pega].mean(1) * 100)), 'pele da mão que segura, no espaço do modelo', 1, 0., **mais)
            c('arma_pega_velocidade', reg, l, arma_visivel(_anda(cabo_mundo * 100)), f'o ponto da pega preso a {E.nomes[b]}, no espaço do modelo: numa pega firme é a mesma curva de mao_pega_velocidade', 1, 0., **mais)
            passo = np.where(np.r_[False, toca[1:] & toca[:-1]], _anda(x), np.nan)
            if np.isfinite(passo).any():
                c('empunhadura_velocidade', reg, l, passo, fala.split(', contra')[0] + ', entre quadros em contato', 1, 0., ruido=RUIDO['cm'], **mais)
            g = quat(np.swapaxes(R, 1, 2) @ c.R[f'mao_{l}'])
            c('empunhadura_giro', reg, l, dentro(medidas.entre(g, g[q0][None])), f'giro da mão no referencial de {E.nomes[b]}, contra o quadro {q0}', ref=0., **mais)
    if not achou:
        c.falta('empunhadura: nenhuma arma visível reconhecida pelo nome do osso ou da submesh')
    elif not any(i['prop'] == 'empunhadura_desliza' for i in c.itens):
        c.falta('empunhadura: há peça com nome de arma, mas mão nenhuma encosta nela por 3 quadros')


def _cruzamentos(c, W, s, vis):
    """Os pares do corpo e os de `[colisao]`, com a conta de `contato.medir`, que só devolve o pior quadro."""
    m, cfg = s.m, s.m.proj.cfg['colisao']
    if not contato.pares(m)[0]:
        c.falta('interseções: o skin.toml não tem `pares` em [colisao]')
    for a, b, *x in contato.invasoes(s, W, vis):
        if not x:
            c.falta(f'interseção {a} dentro de {b}: parte sem vértices nesta versão')
            continue
        A, _, ver, d = x
        c('interseccao', f'contato:{a}>{b}', 'c', np.where(ver.any(1), contato.fundo(d, 2) * 100, np.nan), f'{a} dentro de {b}: média dos 2 pontos mais fundos', ref=0., limite=_limite(1.5, 'contato.LIMITE'),
          osso=[m.E.nomes[m.dom[A[i]]] for i in d.argmax(1)])
    solto = sorted({x.rsplit('_', 1)[0] for x in m.E.nomes if re.match(cfg.get('apendices', r'^$'), x)})
    if len(solto) > 1:
        L, par, pior = [contato.tubo_do_apendice(s, W, g) for g in solto], [''] * c.n, np.zeros(c.n)
        for a in range(len(L)):
            for b in range(a + 1, len(L)):
                f = (L[a][1][:, :, None] + L[b][1][:, None] - np.linalg.norm(L[a][0][:, :, None] - L[b][0][:, None], axis=-1)).max((1, 2)) * 100
                for q in np.flatnonzero(f > pior):
                    pior[q], par[q] = f[q], f'{solto[a]} em {solto[b]}'
        c('apendice_interseccao', 'contato:apendices', 'c', pior, 'um apêndice dentro do outro, pelo eixo e pelo raio de cada um; o pior par', ref=0., limite=_limite(contato.LIMITE['apendice dentro de apendice'], 'contato.LIMITE'), par=par)


def _malha(c, E, W, s, vis):
    m, A = s.m, s.arestas
    A = A[vis[:, s.sub[A[:, 0]]].any(0)]
    L0 = np.linalg.norm(m.pos[A[:, 0]] - m.pos[A[:, 1]], axis=1)
    A, L0 = A[L0 > .005], L0[L0 > .005]                                  # aresta de menos de 5 mm: a razão é só arredondamento
    if not len(A):
        return c.falta('malha: nenhuma aresta visível')
    ids, k = np.unique(A, return_inverse=True)
    k = k.reshape(-1, 2)
    L, V = np.empty((c.n, len(A)), 'f4'), np.empty((c.n, len(A)), bool)
    for i in range(0, c.n, 32):
        w = W[i:i + 32]
        P, ver = s.posar(w, ids).astype('f4'), s.visto(w, ids, vis[i:i + 32])
        L[i:i + 32], V[i:i + 32] = np.linalg.norm(P[:, k[:, 0]] - P[:, k[:, 1]], axis=-1), ver[:, k[:, 0]] & ver[:, k[:, 1]]
    c('malha_aresta_p99', 'malha', 'c', [np.percentile(l[v] / L0[v], 99) if v.any() else np.nan for l, v in zip(L, V)], 'aresta visível contra o repouso, percentil 99: pele que espicha sem olhar qual região', ref=1.)
    if c.n < 5:
        c.falta(f'malha_estalo (malha, c): sem medida, o clipe tem {c.n} quadros e a conta compara cada quadro com os de 2 antes e 2 depois, então pede ao menos 5')
    else:
        junto = V[2:-2] & V[:-4] & V[4:]                                 # escondida em algum dos três não tem comprimento: não é 0, fica fora
        e = np.where(junto, L[2:-2] - np.maximum(L[:-4], L[4:]), -np.inf)
        ha = junto.any(1)
        c('malha_estalo', 'malha', 'c', np.r_[np.nan, np.nan, np.where(ha, np.maximum(e.max(1), 0) * 100, np.nan), np.nan, np.nan],
          'aresta que cresce e volta em 4 quadros, só as visíveis nos três quadros comparados', ref=0., limite=_limite(contato.LIMITE['estalo da malha'], 'contato.LIMITE'),
          osso=[None, None, *(E.nomes[m.dom[A[i, 0]]] if h else None for i, h in zip(e.argmax(1), ha)), None, None])


def _giros(c, E, W, s, vis):
    m = s.m
    usa = np.unique(m.ossos[m.w > 0])
    q = quat(np.swapaxes(orto(W[:, np.maximum(E.pai[usa], 0)]), -1, -2) @ orto(W[:, usa]))
    vivo = np.cbrt(np.abs(np.linalg.det(W[:, usa, :3, :3]))) > ENCOLHIDO
    aparece = np.stack([vis[:, np.unique(s.sub[(m.ossos == b).any(1) & s.usado])].any(1) for b in usa], 1) & vivo
    if c.n > 1:
        p = medidas.entre(q[1:], q[:-1]) * (aparece[1:] & aparece[:-1])
        c('passo_de_rotacao', 'malha', 'c', np.r_[np.nan, p.max(1)], 'maior giro local de um osso visível entre quadros vizinhos', ref=0., ruido=RUIDO['graus'], osso=[None, *(E.nomes[usa[i]] for i in p.argmax(1))],
          limite=_limite(90., 'amostragem: acima de 90 graus por quadro o caminho interpolado entre as duas chaves já não representa o movimento, e perto de 180 o lado do giro é indefinido', 'tecnico'))


def _texel(u, v, g):
    """Lado maior sobre o menor de um texel posto na superfície, dos dois eixos (m/texel) e do ângulo entre eles."""
    s1, s2, *_ = superficie._principais(np.stack([u, 0 * u, 0 * u], 1), np.stack([v * np.cos(g), v * np.sin(g), 0 * v], 1))
    return s1 / s2


_DISTORCE = dict(                                                       # (medida do quadro, repouso) de `superficie` -> um número por triângulo
    estica=lambda r, o: r['s1'], comprime=lambda r, o: 1 / r['s2'], anisotropia=lambda r, o: r['anisotropia'], eixo_u=lambda r, o: np.maximum(r['u'], 1 / r['u']), eixo_v=lambda r, o: np.maximum(r['v'], 1 / r['v']),
    cisalha=lambda r, o: np.abs(r['angulo']), texel=lambda r, o: _texel(r['u'] * o['u'], r['v'] * o['v'], np.radians(r['angulo'] + o['angulo'])))
_ACHATADO = dict(razao=1 / superficie.COLAPSO, graus=180.)              # o triângulo virou linha: a distorção não tem fim, e o número para aqui
_PRECISO = .05                                                          # incerteza do repouso acima do que já se nota (`funcional.NOTA`): o triângulo não tem número


def _pintura(c, W, s, vis, tela, pedidos):
    """Os limites que alguém fixou. Por quadro, o maior valor que sobra depois de descontar a área tolerada dos piores triângulos: ficar abaixo do máximo é o mesmo que passar dele em área menor que a tolerada.

    Triângulo visível sem número gasta a tolerância; se não couber nela, a série `_sem_numero` diz quanto é."""
    a = tela()
    o, area, L = a.origem, np.nan_to_num(a.area), []
    for regiao, lado, medida, tolera in pedidos:
        ids = np.flatnonzero((o['regiao'] == regiao) & (o['lado'] == lado))
        onde = f'pintura:{regiao}@{tolera:g}', LADOS[lado]
        if not len(ids):
            c.falta(f'pintura_{medida} ({onde[0]}, {onde[1]}): região sem pele neste modelo. Há ' + ', '.join(sorted({f'{x} {y}' for x, y in zip(o['regiao'], o['lado'])})))
            continue
        with np.errstate(all='ignore'):
            existe = np.isfinite(_DISTORCE[medida](a.medir(s.m.pos), o)) & (o['incerteza'] <= _PRECISO)
        L.append((ids, medida, tolera, onde, existe[ids], np.full(c.n, np.nan), np.full(c.n, np.nan)))
    todos = np.arange(a.V)
    for i in range(0, c.n if L else 0, 32):
        w = W[i:i + 32]
        for q, (P, ver) in enumerate(zip(s.posar(w, todos), s.visto(w, todos, vis[i:i + 32])[:, a.F].all(-1)), i):
            with np.errstate(all='ignore'):
                r = a.medir(P)
                for ids, medida, tolera, _, existe, v, sem in L:
                    if not (total := area[ids[ver[ids]]].sum()) > 0:
                        continue
                    x = _DISTORCE[medida](r, o)[ids]
                    x = np.minimum(np.where(np.isnan(x) & r['colapsado'][ids], np.inf, x), _ACHATADO[PINTURA[medida]])
                    bom = ver[ids] & existe & np.isfinite(x)
                    sem[q] = round(100 * area[ids[ver[ids] & ~bom]].sum() / total, 4)
                    if bom.any():
                        k = np.argsort(-x[bom], kind='stable')
                        sobra = total * (tolera - sem[q] if sem[q] <= tolera else tolera) / 100
                        v[q] = x[bom][k][min(np.searchsorted(np.cumsum(area[ids[bom]][k]), sobra, 'right'), len(k) - 1)]
    for _, medida, tolera, onde, _, v, sem in L:
        c(f'pintura_{medida}', *onde, v, f'{medida} de cada triângulo visível, o maior depois de descontar {tolera:g}% da área', ref=0. if PINTURA[medida] == 'graus' else 1.)
        c(f'pintura_{medida}_sem_numero', *onde, sem, 'área visível da região em que a medida não existe', ref=0.)


def _soltas(c, E, W, o):
    if anatomia.achar(E) is None:
        return c.falta('peças soltas: esqueleto sem as juntas de gente, `funcional.cadeias_soltas` não separa corpo e apêndice')
    sumidas = 0
    for k in fu.cadeias_soltas(E, o):
        X = W[:, k][..., :3, 3] * 100
        L, rep = np.linalg.norm(np.diff(X, axis=1), axis=2).sum(1), np.linalg.norm(np.diff(E.bind[k, :3, 3], axis=0), axis=1).sum() * 100
        if L.max() < 5 or rep < 5:                                      # encolhida: escondida neste clipe
            sumidas += 1
            continue
        n = E.nomes[k[0]]
        reg, l = 'soltas:' + n, {'l': 'l', 'r': 'r'}.get(n[:2].lower().rstrip('_'), 'c')
        c('cadeia_comprimento', reg, l, L / rep, f'soma dos {len(k)} gomos, contra o repouso', ref=1.)
        c('cadeia_dobra', reg, l, fu._ang(X[:, 1] - X[:, 0], X[:, -1] - X[:, -2]), 'ângulo entre o primeiro e o último gomo')
        ponta, base = _anda(X[:, -1]), _anda(X[:, 0])
        c('cadeia_ponta_velocidade', reg, l, ponta, 'ponta no espaço do modelo. atraso_ms: contra a raiz', 1, 0., ruido=RUIDO['cm'], atraso=(base[1:], ponta[1:]))
        c('cadeia_raiz_velocidade', reg, l, base, f'raiz {n} no espaço do modelo', 1, 0.)
        pai = int(E.pai[k[0]])
        if pai >= 0:
            v = np.einsum('nji,nj->ni', orto(W[:, pai]), X[:, 0] - W[:, pai, :3, 3] * 100) - orto(E.bind[pai][None])[0].T @ (E.bind[k[0], :3, 3] - E.bind[pai, :3, 3]) * 100
            c('cadeia_raiz_desloca', reg, l, np.linalg.norm(v, axis=1), f'quanto a raiz {n} sai do lugar dela em {E.nomes[pai]}, contra o repouso', ref=0., presa_a=E.nomes[pai])
        for i in range(len(k) - 1):
            u = X[:, i + 1] - X[:, i]
            if np.linalg.norm(u, axis=1).min() > .1:                    # gomo recolhido num ponto não tem direção
                c('cadeia_segmento_giro', f'{reg}:{E.nomes[k[i]]}', l, np.r_[np.nan, fu._ang(u[:-1], u[1:])], f'giro do gomo {i + 1} de {len(k) - 1}, no espaço do modelo', 1, 0., gomo=i + 1, gomos=len(k) - 1)
        c('cadeia_descontinuidade', reg, l, _fora_do_meio(X[:, -1]), 'distância da ponta ao meio dos quadros vizinhos', ref=0., ruido=RUIDO['cm'])
    if sumidas:
        c.falta(f'{sumidas} cadeias soltas escondidas (encolhidas) neste clipe, não medidas')


def _pecas_visiveis(c, m, vis):
    """Submesh que acende ou apaga por evento, ou que o clipe mantém fora do estado de repouso: é a troca de material que o arquivo da animação comanda."""
    base = [bool(m.visivel[m.M == k].any()) for k in range(len(m.nomes))]
    for k, nome in enumerate(m.nomes):
        if vis[:, k].any() != vis[:, k].all() or bool(vis[0, k]) != base[k]:
            c('peca_visivel', 'material:' + nome, 'c', vis[:, k].astype(float), 'submesh visível segundo os eventos do grafo. Troca por código, desvanecer e parâmetro de shader não aparecem aqui', ref=float(base[k]), repouso=float(base[k]))


# ------------------------------------------------------------------ grafo: variantes e emendas
def _grafo(proj, abre, modelo):
    """Mapa de clipes, tabela de misturas e {hash do arquivo: caminho}. None se o projeto não declara o grafo."""
    if not proj.modelos()[modelo].get('bin_anim'):
        return None
    for e in fm.ler_bin(abre(proj.rel(modelo, 'bin_anim'))).entradas:
        if mapa := fm.valor(e, 'mClipDataMap'):
            onde = {k: v.lower() for k, v in grafo.caminhos(proj).items() if v.lower().endswith('.anm')}
            onde.update((fm.hash_caminho(r.lower()), r) for r in proj.anims(modelo).values())
            return SimpleNamespace(mapa=dict(mapa), mistura=fm.valor(e, 'mBlendDataTable') or [], onde=onde)
    return None


def _ritmo(k):
    t = fm.valor(k, 'mTickDuration')
    return round(1 / t, 2) if t else 30.


def _toca(k):
    """Hash do .anm que o clipe toca; None em seletor, sequência ou paramétrico."""
    p = grafo.arquivo_do(k)
    return p if p is None or isinstance(p, int) else fm.hash_caminho(p.lower())


def _trocas(g, k):
    """[(de, para, segundos, fonte)] em que o clipe k entra ou sai, já com o clipe de passagem no meio."""
    H = fm.H
    tempo = {q: float(fm.valor(x, 'mTime') or 0.) for q, x in g.mistura if x.classe != H('TransitionClipBlendData')}
    r = {}
    for q, x in g.mistura:
        a, b = q >> 32, q & 0xffffffff
        if x.classe == H('TransitionClipBlendData'):
            m = fm.valor(x, 'mClipName')
            pares = [(a, m), (m, b)]
        else:
            pares = [(a, b)]
        for p in pares:
            if k in p and p not in r:
                t = tempo.get(p[0] << 32 | p[1])
                r[p] = (*p, MISTURA if t is None else t, 'padrão do motor segundo a lol-meta-wiki, a tabela não diz' if t is None else 'mBlendDataTable')
    return list(r.values())


def _simular(E, A, fa, B, fb, seg, fps, ossos):
    """Último quadro de A segurado enquanto B entra com peso linear, como `imagens.emendar`. -> maior giro local (graus) e maior passo (cm) por quadro, e o osso de cada."""
    n = max(0, int(round(seg * fps)))
    ia = [max(0, len(A[0]) - 1 - round(fa / fps)), len(A[0]) - 1]
    ib = np.minimum(np.round(np.arange(n + 2) * fb / fps).astype(int), len(B[0]) - 1)
    w = np.r_[(np.arange(n) + 1.) / (n + 1), 1., 1.][:, None, None]
    (Ta, Ra, Sa), (Tb, Rb, Sb) = (x[-1:] for x in A), (x[ib] for x in B)
    Rb = Rb * np.where((Rb * Ra).sum(-1, keepdims=True) < 0, -1, 1)
    T, R, S = (np.concatenate([x[ia], a * (1 - w) + b * w]) for x, a, b in ((A[0], Ta, Tb), (A[1], Ra, Rb), (A[2], Sa, Sb)))
    R = R / np.maximum(np.linalg.norm(R, axis=-1, keepdims=True), 1e-9)
    g = medidas.entre(R[1:, ossos], R[:-1, ossos])
    d = np.linalg.norm(np.diff(E.fk(T, R, S)[:, ossos][..., :3, 3], axis=0), axis=-1) * 100
    return g.max(1), d.max(1), [E.nomes[ossos[i]] for i in g.argmax(1)], [E.nomes[ossos[i]] for i in d.argmax(1)]


def _emendas(c, proj, abre, E, g, k, fps, rel, anm, o, nome):
    """As trocas que o grafo escreve para a variante k. -> resumo para `dependencias`"""
    corpo = sorted({i for a in o.values() for i in (_caminho(E, o['quadril'], a) or [a]) if 'quadril' in o} | set(o.values()))
    lido, r, sem = {rel: anm}, [], set()
    trilha = lambda x: fm.valor(g.mapa[x], 'mTrackDataName') if x in g.mapa else None
    grupos = {}
    for de, para, seg, fonte in _trocas(g, k):
        if de == para:
            continue
        for f in grafo.folhas(g.mapa, para if de == k else de):
            outro = g.onde.get(_toca(f))
            if outro is None or not abre(outro).exists():
                sem.add(nome(para if de == k else de))
                continue
            grupos.setdefault((de == k, outro, _ritmo(f), round(seg, 4), fonte), []).append(para if de == k else de)
    passo = lambda x: float(medidas.entre(x[1][1:, corpo], x[1][:-1, corpo]).max()) if len(x[1]) > 1 else 0.
    for (sai, outro, fo, seg, fonte), quem in grupos.items():
        if outro not in lido:
            lido[outro] = fm.ler_anm(abre(outro), E.sk)[:3]
        A, B = (anm, lido[outro]) if sai else (lido[outro], anm)
        gira, anda, og, od = _simular(E, A, fps if sai else fo, B, fo if sai else fps, seg, fps, corpo)
        nomes = sorted({nome(x) for x in quem})
        reg = 'emenda:' + (f'{nome(k)}>{nomes[0]}' if sai else f'{nomes[0]}>{nome(k)}')
        if len({(outro, seg) for (s2, outro, _, seg, _), q2 in grupos.items() if s2 == sai and sorted({nome(x) for x in q2})[0] == nomes[0]}) > 1:
            reg += f'#{outro.rsplit("/", 1)[-1].removesuffix(".anm")}@{seg:g}'
        mais = dict(por_quadro=False, tempo_ms=round(seg * 1000, 1), fonte_tempo=fonte, vizinhos=nomes, arquivo_vizinho=outro, trilhas_diferentes=trilha(k) != trilha(quem[0]),
                    referencia=dict(valor=_n(max(passo(A), passo(B))), unidade='graus/quadro', fonte='maior giro por quadro dentro dos dois clipes, no ritmo de cada um'))
        fala = f'{"este clipe do último quadro para o vizinho" if sai else "o último quadro do vizinho para este clipe"}, {seg * 1000:.0f} ms de mistura linear SIMULADA; um valor por passo: antes, {max(0, int(round(seg * fps)))} misturados, depois'
        c('emenda_rotacao', reg, 'c', gira, 'maior giro local de uma junta do corpo por quadro. ' + fala, ref=0., osso=og, **mais)
        c('emenda_deslocamento', reg, 'c', anda, 'maior passo de uma junta do corpo por quadro. ' + fala, ref=0., osso=od, **mais)
        r.append(dict(sai=sai, vizinhos=nomes, arquivo=outro, segundos=seg, fonte=fonte))
    if sem:
        c.falta(f'{len(sem)} emendas da variante {nome(k)} sem arquivo extraído para medir: {", ".join(sorted(sem)[:6])}{"…" if len(sem) > 6 else ""}')
    if not r:
        c.falta(f'variante {nome(k)}: nenhuma emenda medida')
    return r, lido.keys()


def _fecha(W, o):
    """O arquivo termina na pose em que começa?"""
    ossos = sorted(set(o.values()))
    return bool(len(W) >= 4 and ossos and np.abs(W[0, ossos, :3, 3] - W[-1, ossos, :3, 3]).max() < .02)


def _ciclo(c, E, W, o, anm):
    """O arquivo que termina onde começa volta ao quadro 0: o passo da volta contra os vizinhos."""
    ossos = sorted(set(o.values()))
    if not _fecha(W, o):
        return
    k = [c.n - 3, c.n - 2, c.n - 1, 1, 2]                                # o último quadro repete o primeiro
    g = medidas.entre(anm[1][k[1:]][:, ossos], anm[1][[k[0], k[1], 0, 1]][:, ossos])
    c('emenda_rotacao', 'emenda:ciclo', 'c', g.max(1), 'maior giro local por quadro ao fechar o ciclo: dois passos antes da volta, dois depois', ref=0., por_quadro=False, osso=[E.nomes[ossos[i]] for i in g.argmax(1)])


# ------------------------------------------------------------------ contrato
GERAIS = ('o deslocamento, a rotação e a física em tempo real do campeão são do jogo: aqui só existe o arquivo',
          'a interpolação entre quadros no cliente não foi observada: as curvas valem nos quadros do arquivo',
          'emendas saem do último quadro do clipe; interrupção no meio não foi simulada, nem máscara ou camada de animação',
          'do efeito só se mede o que ele faz com o rosto nos disparos do grafo, na prévia sem bloom, luz do mapa nem material. Disparo por código, queda e contato são de cena_validacao')


def _rosto(c, r):
    if r['motivo']:
        return c.falta('rosto: ' + r['motivo'])
    def curva(campo):
        v = np.full(c.n, np.nan)
        for x in r['quadros']:
            v[x['quadro']] = x[campo]
        return v
    como = dict(detalhe='claro e escuro do próprio rosto que sobra debaixo do efeito', contorno='rosto sem desenho: a borda da cabeça contra o que está em volta, onde o efeito passa por cima, no pior de três chãos')[r['modo']]
    c('rosto_muda', 'cabeca:rosto', 'c', curva('muda'), 'quanto o efeito muda a cor do rosto visível: percentil 90 dos pixels, CIEDE2000. Só nos quadros com efeito vivo', ref=0.)
    c('rosto_contraste', 'cabeca:rosto', 'c', curva('com'), como, limite=_limite(10., 'cena_validacao.RECORTE (base/COR.md)', sentido='min'), modo=r['modo'], sem_efeito=[_n(x) for x in curva('sem')])
    c('rosto_coberto', 'cabeca:rosto', 'c', curva('cobre_pct'), 'parte do rosto visível que o efeito muda', ref=0.)


def medir(proj, clipes, *, original=False, pintura=(), so=None, abertos=None):
    """Todas as curvas dos clipes pedidos ('run' ou 'modelo:run'). Leia com `ProjetoExportado`: o `Projeto` comum não enxerga variante criada pela skin. Não grava nada.

    `pintura`: [(regiao, lado, medida, area_pct)] de `integral.PINTURA`, para estes clipes. Sem pedido, a distorção da pintura não é calculada.
    `so`: as propriedades que interessam. O registro usa 5 das 120, e as outras custavam metade do tempo. `abertos`: dict de quem chama várias vezes, para a malha abrir uma vez só."""
    series, lacunas, arquivos, por_clipe, modelos, abertos = [], [], {}, {}, {}, {} if abertos is None else abertos
    abre = proj.orig if original else proj.novo
    def le(rel):
        f = abre(rel)
        if rel not in arquivos:
            arquivos[rel] = dict(sha256=digest(f).hex(), origem='original' if f.is_relative_to(proj.original) else 'exportado')
        return f
    telas = {}
    def tela(modelo):
        if modelo not in telas:
            m, tx = modelos[modelo][0], proj.modelos()[modelo]['texturas']
            rel = {x: tx.get(x, tx['*']).lower() for x in m.nomes}
            lado = {r: fm.ler_tex(le(r)).shape[1::-1] for r in set(rel.values())} if any(p[2] == 'texel' for p in pintura) else {}      # só `texel` depende do tamanho
            telas[modelo] = superficie.preparar(m.E, SimpleNamespace(p=m.pos, uv=m.uv, b=m.ossos, w=m.w, nomes=m.nomes, F=[m.F[m.M == k] for k in range(len(m.nomes))]),
                                                {x: dict(textura=r, tamanho=lado.get(r)) for x, r in rel.items()})
        return telas[modelo]
    for pedido in dict.fromkeys(clipes):
        modelo, _, curto = pedido.rpartition(':')
        modelo = modelo or 'principal'
        try:
            if modelo not in modelos:
                campos = [k for k in ('skl', 'skn', 'bin_anim') if k in proj.modelos()[modelo]]
                chave = original, modelo, str(proj.pasta), str((proj.cfg['colisao'], proj.modelos())), *((str(x), x.stat().st_mtime_ns) for k in campos if (x := abre(proj.rel(modelo, k))).is_file())
                if chave not in abertos:
                    m = Modelo(proj, modelo, original, textura=False)        # medir não grava nada no projeto
                    abertos[chave] = m, contato.Pele(m), _grafo(proj, abre, modelo)
                modelos[modelo] = abertos[chave]
                for campo in ('skl', 'skn', *(['bin_anim'] if modelos[modelo][2] else [])):
                    le(proj.rel(modelo, campo))
            m, s, g = modelos[modelo]
            rel = proj.anims(modelo)[proj.nome_anim(curto, modelo)]
            anm = fm.ler_anm(le(rel), m.E.sk)
            W = m.E.fk(*anm[:3])
            if not len(W) or not np.isfinite(W).all():
                raise ValueError('clipe vazio ou com número inválido')
        except (SystemExit, OSError, KeyError, ValueError, StopIteration) as x:
            lacunas.append(f'{pedido}: clipe não medido: {type(x).__name__}: {str(x)[:200]}')
            continue
        E, n = m.E, len(W)
        o, vis = _corpo(E), m.mostra(curto, range(n))
        c = _Coleta(n, lacunas, pedido, so)
        if anatomia.achar(E) is None:
            c.falta('esqueleto sem todas as juntas de gente: só as reconhecidas foram medidas (' + ', '.join(sorted(o)) + ')')
        c.tenta('cinemática', _cinematica, E, W, o)
        c.tenta('membros', _membros, E, W, o, serve=[p for p in UNIDADES if p.endswith(('_comprimento', '_escala')) and p != 'tronco_comprimento' or p.startswith(('joelho_', 'canela_', 'cotovelo_dobra', 'antebraco_', 'perna_', 'escala_', 'boca_'))])
        c.tenta('coordenação', _coordenacao, serve=('coordenacao_progresso',))
        c.tenta('eixos do corpo', _eixos, E, W, o, serve=('eixo_guinada', 'eixo_arfagem'))
        c.tenta('tronco', _tronco, E, W, o, s, vis)
        c.tenta('chão', _chao, E, W, o, s, vis, serve=[p for p in UNIDADES if p.startswith('pe_') and not p.endswith(('velocidade', 'aceleracao', 'descontinuidade', 'comprimento')) or p == 'corpo_abaixo_do_chao'])
        c.tenta('empunhadura', _empunhadura, E, W, o, s, vis)
        c.tenta('interseções', _cruzamentos, W, s, vis, serve=('interseccao', 'apendice_interseccao'))
        c.tenta('malha', _malha, E, W, s, vis, serve=('malha_aresta_p99', 'malha_estalo'))
        c.tenta('giros', _giros, E, W, s, vis, serve=('passo_de_rotacao',))
        if pintura:
            c.tenta('pintura', _pintura, W, s, vis, lambda: tela(modelo), pintura)
        c.tenta('peças soltas', _soltas, E, W, o, serve=[p for p in UNIDADES if p.startswith('cadeia_')])
        c.tenta('peças visíveis', _pecas_visiveis, m, vis, serve=('peca_visivel',))
        c.tenta('ciclo', _ciclo, E, W, o, anm, serve=('emenda_rotacao',))

        alvo = fm.hash_caminho(rel.lower())
        variantes = [(k, x) for k, x in g.mapa.items() if _toca(x) == alvo] if g else []
        nomes = {}
        if g:
            from .inspecao import nomes_bin
            try:
                nomes = nomes_bin(*g.mapa)
            except OSError as x:
                c.falta(f'nomes do grafo ilegíveis, ficam os hashes: {x}')
        nome = lambda k: nomes.get(k, f'{k:08x}')
        ficha = por_clipe[pedido] = dict(modelo=modelo, arquivo=rel, quadros=n, fps_do_arquivo=round(float(anm[3]), 3), variantes=[], submeshes=list(m.nomes), ciclo=_fecha(W, o))
        if not variantes:
            c.falta('nenhum clipe do grafo toca este arquivo: ritmo de 30 suposto, sem emendas' if g else 'projeto sem grafo de animação: ritmo do arquivo, sem variantes nem emendas')
            c.falta('rosto: ' + ('nenhum efeito do grafo toca com este arquivo' if g else 'sem grafo, nenhum disparo de efeito é conhecido'))
            series += c.series(pedido, None, 30. if g else float(anm[3]))
            continue
        if len(variantes) > 1:
            c.falta('peças visíveis lidas da primeira variante do grafo que toca o arquivo (`grafo.visibilidade`)')
        rostos, efeitos = {}, {}
        def solta(c):
            from .previa_vfx import eventos_de_efeito
            ossos = {fm.H(x): x for x in E.nomes}
            for x in eventos_de_efeito(proj, rel, modelo, original):
                efeitos[x['clipe']] = [dict(chave=f'{chave or 0:08x}', osso=ossos.get(osso, f'{osso or 0:08x}'), quadro=q0, fim=fim, herdado=pai) for chave, osso, q0, fim, pai in x['eventos']]
        c.tenta('disparos do grafo', solta)
        def ve(c):
            from .cena_validacao import rosto_por_variante
            r, fora = rosto_por_variante(proj, curto, original=original, modelo=modelo)
            rostos.update(r)
            if r:
                for b, _ in inventario.bins(proj, original, modelo):
                    le(b)
                for x in proj.modelos()[modelo]['texturas'].values():
                    le(x.lower())
            for x in fora:
                c.falta('rosto: não entrou na conta: ' + x)
            if not r:
                c.falta('rosto: nenhum efeito do grafo neste clipe')
        c.tenta('rosto:', ve)
        for k, x in variantes:
            fps = _ritmo(x)
            v = dict(variante=f'{k:08x}', nome=nome(k), fps=fps, fonte_fps='mTickDuration' if fm.valor(x, 'mTickDuration') else 'padrão de 30, o grafo não diz', efeitos=efeitos.get(k))
            if (q := fm.valor(x, 'mMaskDataName')) is not None:
                v['mascara'] = nome(q)
                c.falta(f'variante {nome(k)} toca com a máscara {nome(q)}: parte dos ossos vem de outro clipe, aqui o arquivo foi medido inteiro')
            if fm.campo(x, 'Updater') is not None:
                v['updater'] = True
                c.falta(f'variante {nome(k)} tem Updater: o jogo pode mudar o ritmo ao vivo (velocidade de ataque ou de corrida)')
            series += c.series(pedido, v['variante'], fps)
            e = _Coleta(n, lacunas, pedido, so)
            if k in rostos:
                e.tenta('rosto:', _rosto, rostos[k])
            def faz(e):
                v['emendas'], usados = _emendas(e, proj, abre, E, g, k, fps, rel, tuple(anm[:3]), o, nome)
                for r in usados:
                    le(r)
            e.tenta(f'emendas de {nome(k)}', faz, serve=('emenda_rotacao', 'emenda_deslocamento'))
            series += e.series(pedido, v['variante'], fps)
            ficha['variantes'].append(v)
    if not original and (herdados := sorted(r for r, x in arquivos.items() if x['origem'] == 'original')):
        lacunas.append(f'{len(herdados)} arquivos sem exportação própria, medidos no original: {", ".join(x.rsplit("/", 1)[-1] for x in herdados[:6])}{"…" if len(herdados) > 6 else ""}')
    lacunas += GERAIS
    return dict(series=series, lacunas=lacunas, dependencias=dict(
        versao=VERSAO, projeto=proj.nome, original=bool(original), arquivos=arquivos, clipes=por_clipe, regioes_ligadas={k: list(v) for k, v in fu.LIGADAS.items()}, propriedades=dict(UNIDADES),
        parametros=dict(dobra_minima_graus=DOBRA, osso_encolhido=ENCOLHIDO, apoio_pct_altura=CHAO, arma_encosta_cm=TOCA * 100, ruido_por_quadro=RUIDO, mistura_padrao_s=MISTURA,
                        atipico='acima de 2 medianas, da mediana + 6 desvios robustos e do ruído do arquivo, no mesmo clipe', colisao=proj.cfg['colisao']['pares'])))
