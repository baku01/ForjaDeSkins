"""O braço se move por conta própria ou só é levado pelo tronco? Quando, em que junta, em que eixo e com que folga da amostragem. Domínio puro.

`analisar` descreve movimento observável e aponta CANDIDATOS a rigidez. Não aprova nem reprova: guarda, apoio e arma empunhada também param o braço, e isso só quem conhece o golpe sabe (`funcoes`).
Quadros a partir de 0. O passo i vai do quadro i ao i+1, e toda janela dá quadros com as duas pontas incluídas: 3 a 6 são três passos. Distâncias em comprimentos de braço, giros em graus.

Portador: o osso do tronco de onde o braço sai (o primeiro ancestral que também leva cabeça, pernas ou o outro braço). Não depende de nome de peito. Ramo: do primeiro osso do braço até a mão.
Controles: o clipe refeito com o ramo congelado num quadro de referência, dentro do portador. `pose` congela tudo, `rotacao` só os giros, `translacao` só os deslocamentos.
  O desvio até o real é quanto aquele canal contribui: `pose` perto de zero é braço levado.
"""
import weakref

import numpy as np

from .. import anatomia, medidas
from ..esqueleto import orto, quat, unit
from . import superficie, tempo

VERSAO = 'bracos/2'
LADOS = {'esquerdo': 'l', 'direito': 'r'}
CONTROLES = ('pose', 'rotacao', 'translacao')
ANATOMIA = ('flexao', 'abertura', 'axial_ombro', 'torcao_antebraco', 'elevacao_clavicula', 'avanco_clavicula')
JUSTIFICAM = ('pose_sustentada', 'defesa', 'apoio')                     # funções declaradas em que o braço parado é o gesto
PARCIAIS = ('aditivo', 'mascarado')                                     # o tronco que se vê no jogo vem de outra camada
PAUSA_MS = 66.                                                          # e pelo menos dois passos: num balanço, a virada passa por um passo lento
FASES = 8
CONCENTRA, POUCO, ALTA = .8, .25, 10.                                   # 80% do caminho em menos de 25% dos passos visíveis, com 10 graus ou mais
SINCRONIA = .95                                                         # correlação das velocidades
VISIVEL = .3 ** 3                                                       # volume contra o repouso; menor que isto é osso encolhido para esconder
NORMA = lambda v: np.linalg.norm(v, axis=-1)
_CADEIAS = weakref.WeakKeyDictionary()


def amplitude(q):
    """Diâmetro angular em graus, sem matriz quadrática residente."""
    q = unit(np.asarray(q, float))
    if not len(q) or (NORMA(q) < .99).any():
        return None
    menor = min(np.abs(q[i:i + 128] @ q.T).min() for i in range(0, len(q), 128))
    return float(2 * np.degrees(np.arccos(np.clip(menor, 0, 1))))


def _janelas(ativo, fps, minimo=1):
    pontas = np.flatnonzero(np.diff(np.r_[False, ativo, False])).reshape(-1, 2)
    return [dict(inicio=int(i), fim=int(j), duracao_ms=float(1000 * (j - i) / fps), fase=[float(i / len(ativo)), float(j / len(ativo))]) for i, j in pontas if j - i >= minimo]


# ------------------------------------------------------------------ quem é o braço
def _cadeia(E, C, l):
    """-> dict(portador, ramo, ombro, cotovelo, mao, lacunas), ou o motivo (texto) de não haver braço mensurável."""
    o, c, mao = (C.get(f'{k}_{l}') for k in ('ombro', 'cotovelo', 'mao'))
    if mao is None or o is None and c is None:
        return 'braço não reconhecido: falta ' + ' e '.join(k for k, i in (('ombro', o), ('cotovelo', c), ('mão', mao)) if i is None)
    def sobe(i):
        r = []
        while i >= 0:
            r.append(int(i))
            i = E.pai[i]
        return r
    linha, lacunas = sobe(mao), []
    if any(i is not None and i not in linha[1:] for i in (o, c)):
        return 'ombro, cotovelo e mão não estão na mesma cadeia'
    outros = {i for k, x in C.items() if k not in {f'{j}_{l}' for j in ('ombro', 'cotovelo', 'mao')} for i in sobe(x)}
    topo = max(linha.index(i) for i in (o, c) if i is not None)
    portador = next((i for i in linha[1:] if i in outros), None)
    if portador is None or linha.index(portador) <= topo:
        return 'sem osso do tronco acima do braço'
    ramo = linha[:linha.index(portador)][::-1]
    if o is None:
        antes = [i for i in ramo[:ramo.index(c)] if 'clav' not in E.nomes[i].lower()]
        if not antes:
            return 'sem junta de ombro acima do cotovelo'
        o = antes[-1]
        lacunas.append(f'ombro estimado: {E.nomes[o]}')
    if c is None:
        meio = ramo[ramo.index(o) + 1:-1]
        if not meio:
            return 'sem junta entre o ombro e a mão'
        P = E.bind[:, :3, 3]
        c = min(meio, key=lambda i: abs(NORMA(P[i] - P[o]) - NORMA(P[mao] - P[i])))
        lacunas.append(f'cotovelo estimado: {E.nomes[c]}')
    if ramo.index(o) >= ramo.index(c):
        return 'ombro abaixo do cotovelo na hierarquia'
    return dict(portador=portador, ramo=ramo, ombro=int(o), cotovelo=int(c), mao=int(mao), lacunas=lacunas)


def _cadeias(E):
    """Os dois braços e as coxas. Guardado por esqueleto: reconhecer pelos nomes custa mais que medir um clipe curto."""
    try:
        if E in _CADEIAS:
            return _CADEIAS[E]
    except TypeError:                                                   # objeto sem hash: só não guarda
        pass
    C = anatomia.corpo_amplo(E)
    r = {lado: _cadeia(E, C, l) for lado, l in LADOS.items()} | dict(coxas={l: C.get('coxa_' + l) for l in 'lr'})
    try:
        _CADEIAS[E] = r
    except TypeError:
        pass
    return r


# ------------------------------------------------------------------ controles
def _tamanho(E, W, ossos):
    return np.abs(np.linalg.det(W[:, ossos][..., :3, :3])) / np.maximum(np.abs(np.linalg.det(E.bind[ossos][:, :3, :3])), 1e-12)


def _relativo(A, B):
    ok = np.abs(np.linalg.det(A[..., :3, :3])) > 1e-9
    return np.linalg.inv(np.where(ok[..., None, None], A, np.eye(4))) @ B


def controles(W, portador, ramo, quadros, ref):
    """{controle: (len(quadros), len(ramo), 4, 4)}: em cada item de `quadros`, o ramo congelado como estava no quadro `ref` correspondente, levado pelo portador do quadro."""
    loc = _relativo(W[:, [portador, *ramo[:-1]]], W[:, ramo])
    R, saida = orto(loc), {}
    for nome in CONTROLES:
        L = loc[ref if nome == 'pose' else quadros]
        if nome == 'rotacao':
            L[..., :3, :3] = R[ref] @ (R[quadros].swapaxes(-1, -2) @ L[..., :3, :3])
        elif nome == 'translacao':
            L[..., :3, 3] = loc[ref, :, :3, 3]
        M, pai = np.empty_like(L), W[quadros, portador]
        for j in range(len(ramo)):
            M[:, j] = pai = pai @ L[:, j]
        saida[nome] = M
    return saida


def congelar(E, W, lado):
    """W com o braço inteiro (dedos, arma e acessórios abaixo dele) parado dentro do tronco, na pose do primeiro quadro em que ele existe. Para a prancha. Sem braço reconhecido, devolve W."""
    b = _cadeias(E)[lado]
    if isinstance(b, str) or not len(W):
        return W
    ids, p = E.descendentes(b['ramo'][0]), b['portador']
    ha = (_tamanho(E, W, [p, *b['ramo'][:-1]]) > VISIVEL).all(1)
    q, r = int(ha.argmax()), W.copy()
    r[:, ids] = W[:, p, None] @ _relativo(W[q, p], W[q, ids])
    return r


# ------------------------------------------------------------------ arma
def _armas(E, W, b, dono, m, vis, mao_no_tronco, L, vivo):
    """Uma por lugar em que ela se prende neste braço, a de ponta mais distante da mão primeiro.

    preso_a      mao (gira com o punho), antebraco ou braco (o punho não a move)
    vinculo      hierarquia: o osso está abaixo do braço; movimento: osso de fora, em relação ao qual a mão fica parada enquanto anda pelo tronco (arma solta no rig, ou a do outro braço, segura com as duas mãos)"""
    P, ramo, mao, r = E.bind[:, :3, 3], b['ramo'], b['mao'], []
    if m is None:
        ossos = {int(i) for i in getattr(E, 'infl', ()) if superficie.ARMA.search(E.nomes[i])}
    else:                                                               # pelo osso ou pela submalha: há arma pesada direto na mão
        nome = np.isin(dono, [i for i, x in enumerate(E.nomes) if superficie.ARMA.search(x)]) | np.isin(m.sub, [k for k, x in enumerate(m.nomes) if superficie.ARMA.search(x)])
        pele = np.flatnonzero(nome & vis.any(0)[m.sub])
        ossos = set(dono[pele].tolist())
    dentro, na_mao, no_cotovelo = (set(E.descendentes(i)) for i in (ramo[0], mao, b['cotovelo']))
    grupos = {}
    for i in sorted(ossos & dentro):
        grupos.setdefault('mao' if i in na_mao else 'antebraco' if i in no_cotovelo else 'braco', []).append(i)
    itens = [(k, 'hierarquia', ids) for k, ids in grupos.items()]
    if 'mao' not in grupos and vivo.sum() >= 6 and NORMA(np.ptp(mao_no_tronco[vivo], axis=0)) > .2 * L:      # mão que não anda pelo tronco fica parada em relação a tudo o que ele leva
        for i in sorted(i for i in ossos - dentro if E.pai[i] not in ossos):
            q = _relativo(W[:, i], W[:, mao])[:, :3, 3][vivo]
            if (_tamanho(E, W, [i])[vivo, 0] > VISIVEL).all() and NORMA(np.ptp(q, axis=0)) < .05 * L:
                itens.append(('mao', 'movimento', [i]))
    for onde, vinculo, ids in itens:
        if m is None:
            i = max(ids, key=lambda i: NORMA(P[i] - P[mao]))
            v, ponta, aparece, longe = None, W[:, i, :3, 3], np.ones(len(W), bool), NORMA(P[i] - P[mao])
        else:
            vs = pele[np.isin(dono[pele], ids)]
            d = NORMA(m.p[vs] - P[mao])
            v, longe = int(vs[d.argmax()]), d.max()
            i, aparece = int(dono[v]), vis[:, m.sub[v]]
            M = W[:, m.b[v]] @ E.inv[m.b[v]]                            # o ponto já pesado, para a arma dividida entre ossos
            ponta = ((M @ np.r_[m.p[v], 1.])[..., :3] * m.w[v][None, :, None]).sum(1)
        aparece = aparece & (_tamanho(E, W, [i])[:, 0] > VISIVEL)
        if not aparece.any():
            continue
        ancora = mao if vinculo == 'movimento' else next(j for j in ramo[::-1] if i in E.descendentes(j))
        q = tempo.continuo(quat(orto(_relativo(W[:, ancora], W[:, i]))))
        r.append(dict(osso=E.nomes[i], vertice=v, preso_a=onde, vinculo=vinculo, ancora=E.nomes[ancora], alcance=float(longe / L), quadros_visivel=int(aparece.sum()), gira_na_ancora=amplitude(q[aparece]),
                      _ponta=ponta, _aparece=aparece, _ancora=ramo.index(ancora), _gira=NORMA(medidas._giro(q[:, None])[:, 0]) * (180 / np.pi)))
    return sorted(r, key=lambda a: -a['alcance'])


# ------------------------------------------------------------------ anatomia
def _angulo(a, b):
    return np.where(NORMA(a) * NORMA(b) > 1e-8, np.degrees(np.arctan2(NORMA(np.cross(a, b)), (a * b).sum(-1))), np.nan)


def _torcao(E, G, i, pai, filho, sinal):
    """Giro de `i` contra `pai` em torno do eixo do osso até `filho`. `sinal` faz o mesmo gesto espelhado ter o mesmo sinal nos dois lados."""
    eixo = E.bind[filho, :3, 3] - E.bind[i, :3, 3]
    if NORMA(eixo) < 1e-5:
        return None
    b = orto(E.bind[[i, pai]])
    q = tempo.continuo(quat((b[1].T @ b[0]).T @ (G[pai].swapaxes(-1, -2) @ G[i])))
    a, w, r = q[:, :3] @ (b[0].T @ unit(eixo)), q[:, 3], np.full(len(q), np.nan)
    ha = np.hypot(a, w) > 1e-3
    r[ha] = sinal * np.degrees(2 * np.unwrap(np.arctan2(a[ha], w[ha])))
    return r


def _anatomia(E, G, b, pos, L, sinal):
    """Curvas no referencial do tronco em repouso. O que o rig não tem fica None."""
    ramo, o, c, mao = b['ramo'], b['ombro'], b['cotovelo'], b['mao']
    a, d = pos(c) - pos(o), pos(mao) - pos(c)
    normal = np.cross(unit(a), unit(d))
    entre = ramo[ramo.index(c) + 1:-1]
    gemeo = [int(i) for i in np.flatnonzero(np.asarray(E.pai) == c) if i != ramo[ramo.index(c) + 1] and any(k in E.nomes[i].lower() for k in ('forearm', 'twist', 'roll'))]
    ante = (entre or gemeo or [None])[0]
    if ante is not None and ante not in G:
        ante = None
    cl = next((i for i in ramo[:ramo.index(o)] if 'clav' in E.nomes[i].lower()), None)
    r = dict(flexao=_angulo(a, d), plano_cotovelo=np.where((NORMA(normal) > .01)[:, None], unit(normal), np.nan), abertura=_angulo(a, np.array([0, 0, -1.])),
             axial_ombro=_torcao(E, G, o, ramo[ramo.index(o) - 1] if ramo.index(o) else b['portador'], c, sinal),
             torcao_antebraco=None if ante is None else _torcao(E, G, ante, c, mao, sinal), elevacao_clavicula=None, avanco_clavicula=None)
    if cl is not None:
        x = pos(o) - pos(cl)
        r.update(elevacao_clavicula=x[:, 2] / L, avanco_clavicula=-x[:, 1] / L)
    return r


# ------------------------------------------------------------------ tempo
def _picos(vel, passos, forte):
    """{junta: passo do pico}, na ordem da cadeia. Movimento repetido tem vários picos do mesmo porte: vale o mais perto do da junta anterior, senão a ordem compararia balanços diferentes."""
    r, antes, repetidos = {}, None, 0
    for j in range(vel.shape[1]):
        v = np.where(passos, vel[:, j], 0.).round(2)
        if v.max(initial=0) <= forte or np.ptp(v[passos]) <= .05 * v.max():        # parado, ou girando sempre igual: não há pico
            continue
        x = np.r_[-1, v, -1]
        c = np.flatnonzero((x[1:-1] >= x[:-2]) & (x[1:-1] >= x[2:]) & (v >= .8 * v.max()))
        repetidos = max(repetidos, 1 + int((np.diff(c) > 1).sum()))
        antes = r[j] = int(v.argmax()) if antes is None else int(c[np.abs(c - antes).argmin()])
    return r, repetidos


def _ordem(picos):
    """{posição na cadeia: passo} -> ([grupos de posições], sequência). Um passo de diferença é empate: a amostragem não separa."""
    grupos = []
    for j, q in sorted(picos.items(), key=lambda x: (x[1], x[0])):
        if grupos and q - picos[grupos[-1][0]] <= 1:
            grupos[-1].append(j)
        else:
            grupos.append([j])
    if len(picos) < 2:
        return grupos, None
    pares = list(zip(grupos, grupos[1:]))
    return grupos, 'simultanea' if not pares else 'proximal_distal' if all(max(a) < min(b) for a, b in pares) else 'distal_proximal' if all(min(a) > max(b) for a, b in pares) else 'mista'


def _rajada(caminho, visiveis, fps):
    """A menor janela com 80% do caminho em graus. `concentrada`: muito giro em poucos quadros."""
    total = float(caminho.sum())
    if total <= 0:
        return None
    s = np.r_[0, np.cumsum(caminho)]
    fim = np.searchsorted(s, s + CONCENTRA * total - 1e-9)
    ha = np.flatnonzero(fim < len(s))
    i = int(ha[(fim[ha] - ha).argmin()])
    j = max(int(fim[i]), i + 1)
    return dict(inicio=i, fim=j, duracao_ms=float(1000 * (j - i) / fps), caminho_graus=float(s[j] - s[i]), total_graus=total, fracao_dos_passos=(j - i) / visiveis,
                concentrada=bool(total >= ALTA and j - i < POUCO * visiveis))


def _reversoes(arco, passos, minimo):
    """Quadros em que a mão inverte o rumo contra o tronco, comparando só passos que saem do ruído e sem buraco entre eles."""
    k, buraco = np.flatnonzero(passos & (NORMA(arco) > minimo)), np.cumsum(~passos)
    return [int(b) for a, b in zip(k, k[1:]) if buraco[a] == buraco[b] and arco[a] @ arco[b] < 0]


def _perna(E, G, b, coxa, vivo, fps, fraco):
    """O balanço do ombro contra o da coxa do outro lado, cada um descontado o osso que o leva, em torno do eixo comum aos dois. 'junto' é o contrabalanço da marcha."""
    r = dict(osso=None, sentido=None, defasagem_ms=None, correlacao=None, oposto=None, inversoes_a=[], inversoes_b=[], unidade='ms', motivo='coxa oposta não reconhecida')
    if coxa is None or E.pai[coxa] < 0:
        return r
    r['osso'] = E.nomes[coxa]
    i, j = max(np.flatnonzero(np.diff(np.r_[False, vivo, False])).reshape(-1, 2), key=lambda x: x[1] - x[0])      # o maior trecho visível
    if j - i < 6:
        return r | dict(motivo='menos de 6 quadros visíveis seguidos')
    ids = (b['ombro'], int(E.pai[b['ombro']]), coxa, int(E.pai[coxa]))
    R = np.stack([G[k][i:j] for k in ids], 1)
    w = np.einsum('nkij,nkj->nki', R[:-1], medidas._giro(quat(R))) * (180 / np.pi) * fps
    a, z = w[:, 0] - w[:, 1], w[:, 2] - w[:, 3]
    for x, nome in ((a, 'ombro parado'), (z, 'coxa parada')):
        if NORMA(x).max() <= fraco:
            return r | dict(motivo=nome)
    e = np.linalg.eigh(a.T @ a / (a * a).sum() + z.T @ z / (z * z).sum())[1][:, -1]
    e = e * (1. if e[np.abs(e).argmax()] > 0 else -1.)
    x = tempo.relacionar(tempo._no_quadro(a @ e, j - i), tempo._no_quadro(z @ e, j - i), fps)
    return r | x | dict(inversoes_a=[int(i + q) for q in x['inversoes_a']], inversoes_b=[int(i + q) for q in x['inversoes_b']])


# ------------------------------------------------------------------ um lado
def _vazio(estado, motivo, funcao, composicao):
    """O que sai de um braço não medido: sem número nem hipótese, para ausência nunca parecer zero."""
    return dict(estado=estado, motivo=motivo, metodo=VERSAO, funcao=funcao, composicao=composicao, lacunas=[])


def _trs(A, q):
    return dict(t=A[..., :3, 3], q=q, s=np.linalg.norm(A[..., :3, :3], axis=-2))


def _lado(E, W, fps, lado, marcos, m, dono, vis, funcao, composicao, detalhe):
    b, r = marcos[lado], _vazio('inconclusivo', '', funcao, composicao)
    if isinstance(b, str):
        return r | dict(motivo=b)
    p, ramo, o, c, mao = (b[k] for k in ('portador', 'ramo', 'ombro', 'cotovelo', 'mao'))
    n, P, io, ic = len(W), E.bind[:, :3, 3], ramo.index(o), ramo.index(c)
    r['lacunas'] = list(b['lacunas'])
    L = float(NORMA(P[c] - P[o]) + NORMA(P[mao] - P[c]))
    if L < 1e-5:
        return r | dict(motivo='braço sem comprimento em repouso')

    # o que se vê
    ha = _tamanho(E, W, [p, *ramo]) > VISIVEL
    vivo, mao_viva = ha[:, :-1].all(1), ha[:, -1]
    if m is not None:
        baixo = E.descendentes(ramo[0])
        arma = np.isin(m.sub, [k for k, x in enumerate(m.nomes) if superficie.ARMA.search(x)])         # arma à vista não é braço à vista
        pele = np.isin(dono, ramo) & ~arma
        subs = np.unique(m.sub[pele if pele.any() else np.isin(dono, baixo) & ~arma])
        if not len(subs):
            return r | dict(motivo='nenhuma pele presa ao braço')
        vivo = vivo & vis[:, subs].any(1)
        mao_viva = mao_viva & vis[:, np.unique(m.sub[np.isin(dono, E.descendentes(mao)) & ~arma])].any(1)
    if not vivo.any():
        return r | dict(estado='oculto', motivo='braço escondido no clipe inteiro')
    mao_viva &= vivo
    passos, passos_mao = vivo[1:] & vivo[:-1], mao_viva[1:] & mao_viva[:-1]
    ref = int(vivo.argmax())
    if not passos.any():
        return r | dict(motivo='menos de dois quadros visíveis seguidos')
    minimo = max(2, int(np.ceil(PAUSA_MS * fps / 1000 - 1e-6)))
    fraco = max(2., .025 * fps)                                         # graus/s: piso pela resolução angular entre amostras

    # giros: uma ortonormalização para todos os ossos e referenciais
    coxa = marcos['coxas']['r' if lado == 'esquerdo' else 'l']
    filhos = [int(i) for i in np.flatnonzero(np.asarray(E.pai) == c)]
    ids = [p, *ramo]
    usa = sorted({i for i in [*ids, *(int(E.pai[i]) for i in ids), *filhos, *([coxa, int(E.pai[coxa])] if coxa is not None else [])] if i >= 0})
    R = orto(W[:, usa])
    G = {i: R[:, k] for k, i in enumerate(usa)}
    glob = np.stack([G[i] for i in ids], 1)
    pais = np.stack([G[int(E.pai[i])] if E.pai[i] >= 0 else np.broadcast_to(np.eye(3), (n, 3, 3)) for i in ids], 1)
    vistas = {'pai': pais.swapaxes(-1, -2) @ glob, 'peito': G[p][:, None].swapaxes(-1, -2) @ glob, 'global': glob}
    B = orto(E.bind[ids])
    repouso = {'pai': np.stack([orto(E.bind[[E.pai[i]]])[0] if E.pai[i] >= 0 else np.eye(3) for i in ids]), 'peito': np.broadcast_to(B[0], B.shape), 'global': np.broadcast_to(np.eye(3), B.shape)}
    Q = {k: tempo.continuo(quat(x)) for k, x in vistas.items()}
    giro = {k: medidas._giro(q) * (180 / np.pi) for k, q in Q.items()}
    vel = NORMA(giro['pai']) * fps                                      # (n-1, portador + ramo)
    leva = NORMA(giro['global'][:, 0]) * fps
    na_base = E.bind[p] @ _relativo(W[:, p, None], W[:, ramo])
    pos = lambda i: na_base[:, ramo.index(i), :3, 3]
    arco, anda = np.diff(pos(mao), axis=0) / L, np.diff(W[:, mao, :3, 3], axis=0) / L
    v_mao, v_mundo, desloca = NORMA(arco) * fps, NORMA(anda) * fps, NORMA(np.diff(W[:, p, :3, 3], axis=0)) * fps / L
    proprio = vel[:, 1:-1].max(1)

    def ler(f):
        """O que muda com o limiar. O piso de deslocamento é o que esse giro faz na ponta de um braço."""
        fl = np.radians(f)
        levado = (leva > 3 * f) | (desloca > 3 * fl)
        parado = (proprio <= f) & (v_mao <= fl) & passos
        firme = levado & passos_mao & (v_mundo <= fl)
        for i, j in np.flatnonzero(np.diff(np.r_[False, ~levado, False])).reshape(-1, 2):
            if 0 < i and j < n - 1 and j - i <= minimo:                 # o tronco invertendo o balanço não parte a pausa do braço
                levado[i:j] = True
        return dict(ativo=(proprio > f) & passos, parado=parado, levado=levado & passos, firme=firme, janelas=_janelas(levado & parado, fps, minimo))
    x = ler(fraco)
    ativo, janelas = x['ativo'], x['janelas']
    fracao = float(ativo.sum() / passos.sum())
    punho = bool((vel[passos_mao, -1] <= fraco).all()) if passos_mao.any() else None

    armas = _armas(E, W, b, dono, m, vis, pos(mao), L, vivo)
    for j in janelas:
        s = slice(j['inicio'], j['fim'])
        j.update(portador_graus=float(leva[s].sum() / fps), mao_levada=float(NORMA(anda[s]).sum()), punho_ativo=bool((passos_mao[s] & (vel[s, -1] > fraco)).any()),
                 arma_ativa=bool(any((a['_gira'][s] * fps > fraco)[a['_aparece'][1:][s] & a['_aparece'][:-1][s]].any() for a in armas)),
                 inicio_aberto=bool(j['inicio'] == 0 or not passos[j['inicio'] - 1]), fim_aberto=bool(j['fim'] == n - 1 or not passos[j['fim']]))
    janelas.sort(key=lambda j: (-j['duracao_ms'], -j['mao_levada'], j['inicio']))
    janela = janelas[0] if janelas else None
    emenda = None
    if len(janelas) > 1 and {0, n - 1} <= {j['inicio'] for j in janelas} | {j['fim'] for j in janelas}:
        fecha = NORMA(pos(mao)[0] - pos(mao)[-1]) < .01 * L and np.abs((Q['pai'][0] * Q['pai'][-1]).sum(-1)).min() > np.cos(np.radians(.5))
        emenda = float(sum(j['duracao_ms'] for j in janelas if j['inicio'] == 0 or j['fim'] == n - 1)) if fecha else None

    # como as juntas se combinam
    funcionais = [(k, 1 + ramo.index(i)) for k, i in (('ombro', o), ('cotovelo', c), ('mao', mao)) if k != 'mao' or passos_mao.any()]
    distal = (vel[:, 2 + io:-1] > fraco).any(1) | (passos_mao & (vel[:, -1] > fraco))
    cima = (vel[:, 1:2 + io] > fraco).any(1) & passos
    bloco = bool((cima & ~distal).sum() >= .9 * cima.sum()) if cima.any() else False
    ve = lambda k: passos_mao if k == 'mao' else passos
    todos, repetidos = _picos(np.where(np.r_[[passos] * len(ramo), [passos_mao]].T, vel, 0.), passos, fraco)
    picos = {k: todos[j] for k, j in funcionais if j in todos}
    grupos, sequencia = _ordem({k: q for k, q in enumerate(picos.values())})
    nomes = list(picos)
    junto = None
    if len(picos) > 1:
        V = np.stack([vel[:, j] for k, j in funcionais if k in picos], 1)[np.logical_and.reduce([ve(k) for k in picos])]
        if len(V) >= 6 and (V.std(0) > .05 * V.mean(0)).all():         # velocidade constante não diz se estão no mesmo tempo
            junto = bool(sequencia == 'simultanea' and np.corrcoef(V.T).min() >= SINCRONIA)
    rajada = _rajada(np.where(passos, proprio, 0) / fps, int(passos.sum()), fps) if ativo.any() else None
    apoiada = bool(x['firme'].sum() >= max(3, .8 * (x['levado'] & passos_mao).sum()) and NORMA(arco[x['firme']]).sum() > .05)

    def supor(x):
        a, js = x['ativo'], x['janelas']
        if composicao in PARCIAIS:
            return 'camada_parcial'
        if funcao in JUSTIFICAM and js:
            return 'sustentado'
        if not a.any() and x['parado'][passos].all():
            return 'herdado_do_peito' if js else 'pose_estavel'
        return 'atividade_concentrada' if rajada and rajada['concentrada'] else 'em_bloco' if bloco else 'articulado'
    hipotese, folga = supor(x), [ler(fraco * k) for k in (.5, 2.)]
    outras = [supor(y) for y in folga]
    margem = dict(passo_ms=1000 / fps, limiares=[fraco * .5, fraco * 2], fracao_ativa=[float(y['ativo'].sum() / passos.sum()) for y in folga], maior_pausa_ms=[max((j['duracao_ms'] for j in y['janelas']), default=0.) for y in folga],
                  hipoteses=outras, estavel=bool(outras == [hipotese] * 2 and all(bool(y['janelas']) == bool(janelas) for y in folga)))
    no_repouso = bool((NORMA(medidas._giro(np.stack([quat(repouso['pai'].swapaxes(-1, -2) @ B), Q['pai'][0]]))[0]) < np.radians(.5)).all())
    ressalvas = [k for k, ha in (('composicao_' + str(composicao), composicao in PARCIAIS), ('funcao_declarada', funcao in JUSTIFICAM), ('mao_apoiada', apoiada), ('punho_mexe_na_pausa', bool(janela and janela['punho_ativo'])),
                                 ('arma_mexe_na_pausa', bool(janela and janela['arma_ativa'])), ('segura_arma_com_outro_vinculo', any(a['vinculo'] == 'movimento' for a in armas)), ('mao_oculta', not passos_mao.any()),
                                 ('juntas_estimadas', bool(b['lacunas'])), ('sensivel_ao_limiar', not margem['estavel']), ('comeca_no_repouso', no_repouso)) if ha]

    # juntas, nos três referenciais
    juntas, atraso = {}, min(todos.values(), default=0)
    for j, i in enumerate(ids):
        z, q = (passos_mao, mao_viva) if i == mao else (passos, vivo)
        eixos = {}
        for k in vistas:
            w = giro[k][z, j]
            e = dict(amplitude=amplitude(Q[k][q, j]) if q.any() else None, eixo=None, pureza=None)
            if len(w) and NORMA(w).max() * fps > fraco:                 # o eixo sai no referencial de fora do osso, na orientação de repouso dele
                w = np.einsum('ij,njk,nk->ni', repouso[k][j], vistas[k][:-1][z, j], w)
                l, u = np.linalg.eigh(w.T @ w)
                e.update(eixo=(u[:, -1] * (1. if u[np.abs(u[:, -1]).argmax(), -1] > 0 else -1.)).tolist(), pureza=float(l[-1] / l.sum()))
            eixos[k] = e
        juntas[E.nomes[i]] = dict(amplitude=eixos['pai']['amplitude'], caminho_graus=float(vel[z, j].sum() / fps), velocidade_max=float(vel[z, j].max(initial=0)), pico_velocidade=todos[j] + 1 if j in todos else None,
                                  pausas=_janelas((vel[:, j] <= fraco) & z, fps, minimo), eixos=eixos)

    # controles: o clipe inteiro e cada fase, numa conta só
    corte = np.unique(np.round(np.linspace(0, n - 1, min(FASES, max(1, (n - 1) // 2)) + 1)).astype(int))
    quadros, refs, faixas = [np.arange(n)], [np.full(n, ref)], []
    for i, j in zip(corte, corte[1:]):
        k = np.arange(i, j + 1)
        inicio = sum(map(len, quadros))
        faixas.append((int(i), int(j), slice(inicio, inicio + len(k))))
        quadros.append(k)
        refs.append(np.full(len(k), i + int(vivo[i:j + 1].argmax())))
    quadros, refs = np.concatenate(quadros), np.concatenate(refs)
    M = controles(W, p, ramo, quadros, refs)
    alvos = {k: dict(real=W[:, i, :3, 3], ve=z, **{q: A[:, ramo.index(i), :3, 3] for q, A in M.items()}) for k, i, z in (('cotovelo', c, vivo), ('mao', mao, mao_viva))}
    if armas:
        a = armas[0]
        no_osso = _relativo(W[:, ramo[a['_ancora']]], np.eye(4)) @ np.c_[a['_ponta'], np.ones(n)][..., None]
        alvos['arma'] = dict(real=a['_ponta'], ve=vivo & a['_aparece'], **{q: (A[:, a['_ancora']] @ no_osso[quadros])[:, :3, 0] for q, A in M.items()})
    desvios = {k: {q: np.where(d['ve'][quadros], NORMA(d['real'][quadros] - d[q]) / L, np.nan) for q in CONTROLES} for k, d in alvos.items()}
    pior = lambda s: {k: {q: float(np.nanmax(desvios[k][q][s])) if k in desvios and np.isfinite(desvios[k][q][s]).any() else None for q in CONTROLES} for k in ('cotovelo', 'mao', 'arma')}
    fases = []
    for i, j, s in faixas:
        z = passos[i:j]
        fases.append(dict(inicio=i, fim=j, fase=[i / (n - 1), j / (n - 1)], passos_visiveis=int(z.sum()), fracao_ativa=float(ativo[i:j].sum() / z.sum()) if z.any() else None, portador_graus=float(leva[i:j][z].sum() / fps),
                          braco_graus=float(proprio[i:j][z].sum() / fps), arco_mao=float(NORMA(arco[i:j][passos_mao[i:j]]).sum()), maximos=pior(s)))

    curvas = _anatomia(E, G, b, pos, L, 1 if lado == 'esquerdo' else -1)
    resumo = {k: float(np.ptp(v[vivo][np.isfinite(v[vivo])])) if v is not None and np.isfinite(v[vivo]).any() else None for k in ANATOMIA for v in [curvas[k]]}
    if curvas['torcao_antebraco'] is None:
        r['lacunas'].append('sem osso próprio de antebraço: a pronação não é medida')
    if not armas:
        r['lacunas'].append('nenhuma arma reconhecida pelo nome do osso ou da submalha neste braço')
    lugares = {'mao' if a['preso_a'] == 'mao' else 'braco' for a in armas}
    limpa = [{k: v for k, v in a.items() if k[0] != '_'} for a in armas]
    r.update(portador=E.nomes[p], papeis=dict(ombro=E.nomes[o], cotovelo=E.nomes[c], mao=E.nomes[mao]), quadro_referencia=ref, quadros_mao_visivel=int(mao_viva.sum()), passos_visiveis=int(passos.sum()))
    r.update(estado='medido', motivo=None, hipotese=hipotese, candidata=None if composicao in PARCIAIS else bool(janela) and funcao not in JUSTIFICAM, ressalvas=ressalvas, janela=janela, janelas=janelas, emenda=emenda,
             fracao_ativa=fracao, rajada=rajada, em_bloco=bloco, sincronizado=junto, punho_fixo=punho, mao_apoiada=apoiada, arco_mao=float(NORMA(arco[passos_mao]).sum()) if passos_mao.any() else None,
             reversoes=_reversoes(arco, passos_mao, np.radians(fraco) / fps), juntas=juntas, ordem_picos=[[nomes[k] for k in g] for g in grupos], sequencia=sequencia, picos_repetidos=repetidos,
             atraso_desde_primeiro_ms={E.nomes[ids[j]]: float((q - atraso) * 1000 / fps) for j, q in todos.items()}, perna_oposta=_perna(E, G, b, coxa, vivo, fps, fraco), anatomia=resumo,
             arma=limpa[0] if limpa else None, armas=limpa, uso_da_arma='mao_e_braco' if len(lugares) > 1 else next(iter(lugares), None), maximos=pior(slice(0, n)), fases=fases, limiar_graus_s=fraco, margem=margem)
    if detalhe:
        A = {'pai': np.stack([_relativo(W[:, E.pai[i]], W[:, i]) if E.pai[i] >= 0 else W[:, i] for i in ids], 1), 'peito': _relativo(W[:, p, None], W[:, ids]), 'global': W[:, ids]}
        g_s = np.concatenate([np.zeros((1, len(ids))), vel])
        trajetorias = {k: dict(real=d['real'], congelado=d['pose'][:n], visivel=d['ve']) | ({} if k == 'arma' else dict(peito=pos(c if k == 'cotovelo' else mao))) for k, d in alvos.items()}
        r['curvas'] = dict(juntas={E.nomes[i]: dict(pai=_trs(A['pai'][:, j], Q['pai'][:, j]), peito=_trs(A['peito'][:, j], Q['peito'][:, j]), global_=_trs(A['global'][:, j], Q['global'][:, j]), graus_s=g_s[:, j],
                                                    graus_s2=np.r_[0, np.diff(g_s[:, j]) * fps]) for j, i in enumerate(ids)},
                           anatomia=curvas, visivel=vivo, mao_visivel=mao_viva, trajetorias=trajetorias, desvios={k: {q: z[:n] for q, z in d.items()} for k, d in desvios.items()}, fase=np.linspace(0, 1, n), ms=np.arange(n) * 1000 / fps)
    return r


def analisar(E, W, fps, *, m=None, vis=None, funcoes=None, detalhe=False):
    """{'esquerdo': {...}, 'direito': {...}}, `estado`: medido, sempre com as mesmas chaves, ou oculto e inconclusivo, só com o `motivo` e a identificação.

    E, W: esqueleto e globais internas (quadros, ossos, 4, 4). m, vis: malha e (quadros, submalhas) booleana, para saber o que aparece; sem `vis`, tudo aparece.
    funcoes: {'esquerdo': função, 'direito': função, 'composicao': 'aditivo' | 'mascarado'}, só o que quem chama SABE do golpe. `JUSTIFICAM` tira a candidatura, e camada parcial a deixa em None: o tronco final é outro.
    detalhe: acrescenta `curvas` (juntas, anatomia, trajetorias, desvios, por quadro).

    `hipotese`: camada_parcial, sustentado, herdado_do_peito, pose_estavel (ninguém se move), atividade_concentrada, em_bloco, articulado. O punho não entra nela: veja `punho_fixo`, e também `sincronizado` e `mao_apoiada` (parada no mundo).
    `candidata`: há pelo menos uma pausa do braço com o tronco em movimento. `ressalvas` diz o que olhar antes de chamar de defeito; `janela` é a maior pausa, `janelas` todas."""
    W, funcoes = np.asarray(W, float), dict(funcoes or {})
    if estranhas := set(funcoes) - {*LADOS, 'composicao'}:
        raise ValueError(f'funcoes: chave desconhecida {sorted(estranhas)}')
    if W.ndim != 4 or W.shape[1:] != (len(E.nomes), 4, 4) or not np.isfinite(W).all():
        raise ValueError(f'W precisa ser (quadros, {len(E.nomes)}, 4, 4) e finita, veio {W.shape}')
    if not np.isfinite(fps) or fps <= 0:
        raise ValueError(f'fps inválido: {fps}')
    composicao = funcoes.get('composicao')
    if not len(W):
        return {lado: _vazio('inconclusivo', 'clipe sem quadros', funcoes.get(lado, 'desconhecida'), composicao) for lado in LADOS}
    if m is not None:
        vis = np.ones((len(W), len(m.nomes)), bool) if vis is None else np.asarray(vis, bool)
        if vis.shape != (len(W), len(m.nomes)):
            raise ValueError(f'vis precisa ser ({len(W)}, {len(m.nomes)}), veio {vis.shape}')
    marcos, dono = _cadeias(E), None if m is None else m.dominante()
    return {lado: _lado(E, W, fps, lado, marcos, m, dono, vis, funcoes.get(lado, 'desconhecida'), composicao, detalhe) for lado in LADOS}
