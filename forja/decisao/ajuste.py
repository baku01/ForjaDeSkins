"""Botões contínuos para um clipe PRONTO: cada um mexe numa coisa só e em zero não faz nada.

    from forja.decisao.ajuste import ajustar
    T, R, S = ajustar(E, (T, R, S), fps, {'passo.coluna': 9, 'atraso.bracos': 40})      # última coisa antes de fm.gravar_anm

São a linguagem comum entre a medida e a edição: `./f base orientar` mexe neles, mede o que muda e devolve quais usar. Servem de ajuste fino ou de prova de uma hipótese; ação que não existe no clipe
se escreve à mão em poses (`forja/atuacao.py`; a coluna `na_mao` diz onde). Nada aqui vem de clipe de outro campeão.
Sempre guardados: número de quadros, primeira e última pose (fora de ciclo), quadro da batida, escala dos ossos, e o tornozelo no lugar quando o que muda é o tronco.
"""
import numpy as np
from ..animacao import Animador
from ..atuacao import _exp, _log, _qmul, _slerp
from ..esqueleto import em_torno, mover, orto, rot, suavizar, trs, unit

# nome: (unidade, mínimo, máximo, passo da sondagem, só em 'ciclo' ou 'golpe' ('' = os dois), o que faz, como escrever o mesmo à mão)
PARAMETROS = {
    'amplitude.quadril': ('fração', -.6, 1., .2, '', 'abre (+) ou fecha (−) o giro e o balanço da bacia em volta da pose média', 'Cena.pose(giro=...); Cena.balancar(k)'),
    'amplitude.coluna': ('fração', -.6, 1.5, .25, '', 'abre ou fecha a curva da coluna, repartida entre as vértebras', 'Cena.pose(coluna=...); Cena.dosar(k); Cena.dorsar(...)'),
    'amplitude.cabeca': ('fração', -.8, 1., .25, '', 'abre ou fecha o giro de pescoço e cabeça', 'Cena.pose(olhar=...)'),
    'amplitude.bracos': ('fração', -.6, 1.2, .2, '', 'abre ou fecha o arco de ombro, cotovelo e punho', 'Cena.pose(mE=..., mD=..., clE=..., clD=...); Cena.exagerar(k)'),
    'atraso.coluna': ('ms', -100, 130, 30, '', 'a coluna chega depois (+) ou antes (−) da bacia', "Cena(atraso={'coluna': quadros})"),
    'atraso.bracos': ('ms', -120, 160, 35, '', 'os braços chegam depois do tronco', "Cena(atraso={'bracoE': quadros, 'bracoD': quadros}, arrasto=...)"),
    'atraso.cabeca': ('ms', -130, 130, 35, '', 'a cabeça vira antes (−) ou depois (+) do peito', "Cena(atraso={'cabeca': quadros})"),
    'suave.bracos': ('ms', 0, 70, 20, '', 'alisa só os braços', 'menos chaves no braço; Cena.solta'),
    'suave.corpo': ('ms', 0, 60, 16, '', 'alisa tudo, menos as pernas; mata o estalo do golpe', 'animacao.fluir(...)'),
    'passo.quadril': ('graus', -14, 14, 4, 'ciclo', 'a bacia gira com a passada: a perna que avança leva o lado dela', 'Cena.pose(giro=(.., .., g)) em cada contato'),
    'passo.coluna': ('graus', -24, 24, 6, 'ciclo', 'o peito gira contra a perna da frente, repartido entre as vértebras', 'Cena.pose(coluna=(.., .., g)) em cada contato, sinal contrário ao da bacia'),
    'passo.bracos': ('graus', -30, 40, 9, 'ciclo', 'cada braço balança com a perna do outro lado', 'Cena.pose(mE=(.., y, ..), mD=...) em cada contato'),
    'passo.sobe': ('% da altura', -4, 5, 1.2, 'ciclo', 'a bacia sobe no voo e desce no contato', 'Cena.pose(quadril=(.., .., z))'),
    'passada.comprimento': ('fração', -.3, .4, .1, 'ciclo', 'passada mais longa ou mais curta; muda a velocidade em que o pé não escorrega', 'Cena.pe(...)'),
    'passada.altura': ('fração', -.5, .8, .2, 'ciclo', 'o pé sobe mais ou menos no ar', "Cena.pe(.., {'arco': m})"),
    'tempo.preparo': ('fração', -.5, 1.2, .3, 'golpe', 'segura mais a preparação e chega mais rápido na batida', 'Cena.ritmar(...)'),
    'tempo.segura': ('fração', -.5, 1.4, .3, 'golpe', 'fica mais tempo na pose do golpe antes de voltar', 'Cena.congelar(q, ate); Cena.segurar(q, ate)'),
    'soltas.segue': ('fração', -.8, 1.5, .35, '', 'a parte solta aponta para onde o corpo ESTAVA: arrasto que cresce até a ponta', 'tecido.serpentear(..., corpo=tecido.mando_do_corpo(...))'),
    'soltas.propria': ('fração', -.8, 1., .25, '', 'mais ou menos ondulação por conta própria', 'tecido.serpentear(vontade=...)'),
}
GOMO_MS = 28.                                                                     # atraso por gomo do arrasto (SECUNDARIOS.md: cauda 24, pano 72, cabelo 66 ms na corrida)


def existem(E, C, ciclo, cad):
    """Os botões que fazem algum efeito neste corpo e neste clipe"""
    tem = dict(quadril='quadril' in C, coluna='peito' in C, cabeca='cabeca' in C, bracos=any('mao' + s in C and 'cotovelo' + s in C for s in ('_l', '_r')), corpo=True, sobe='quadril' in C)
    pernas = all(k + s in C for k in ('joelho', 'pe') for s in ('_l', '_r'))
    r = []
    for k, (*_, so, _, _) in PARAMETROS.items():
        g, p = k.split('.')
        if so and (so == 'ciclo') != ciclo or g in ('passo', 'passada') and not pernas or g == 'soltas' and not cad or g in ('amplitude', 'atraso', 'suave', 'passo') and not tem[p]:
            continue
        r.append(k)
    return r


def _ossos(E, C, soltos):
    """{parte: ossos cujo giro local é dela}"""
    sobe = lambda i: [i] if i < 0 or E.pai[i] < 0 else [i, *sobe(int(E.pai[i]))]
    r = dict(quadril=[C['quadril']] if 'quadril' in C else [], coluna=[], cabeca=[], bracos=[])
    if 'peito' in C and 'quadril' in C:
        baixo = set(sobe(C['quadril']))
        r['coluna'] = [i for i in sobe(C['peito']) if i not in baixo and i >= 0][::-1]
    if 'cabeca' in C and 'peito' in C:
        L = sobe(C['cabeca'])
        r['cabeca'] = (L[:L.index(C['peito'])] if C['peito'] in L else L[:2])[::-1]
    for s in ('_l', '_r'):
        if 'mao' + s in C and 'cotovelo' + s in C:
            L = sobe(C['mao' + s])
            fim = next((k for k, i in enumerate(L) if i in r['coluna'] or i == C.get('peito')), 4)
            r['bracos'] += [i for i in L[:fim] if i not in soltos][::-1]
    return r


def _unir(q):
    """Mesmo sinal ao longo do tempo"""
    q = np.array(q, float)
    f = np.cumprod(np.r_[np.ones((1, *q.shape[1:-1])), np.where((q[1:] * q[:-1]).sum(-1) < 0, -1., 1.)], axis=0)
    return q * f[..., None]


def _base(q, ciclo):
    """O movimento 'zero' em volta do qual se abre ou fecha: a pose média no ciclo; fora dele, a passagem direta da primeira à última pose"""
    n = len(q)
    if ciclo:
        return np.broadcast_to(unit(q[:-1].mean(0)), q.shape)
    u = np.linspace(0, 1, n).reshape(-1, *[1] * (q.ndim - 1))
    return _slerp(np.broadcast_to(q[0], q.shape), np.broadcast_to(q[-1], q.shape), np.broadcast_to(u, (*q.shape[:-1], 1)))


def _ler_em(q, x, ciclo):
    """q (n, k, 4) lido em instantes quebrados x (n,)"""
    n = len(q)
    x = np.mod(x, n - 1) if ciclo else np.clip(x, 0, n - 1)
    i = np.minimum(x.astype(int), n - 2)
    return _slerp(q[i], q[i + 1], np.broadcast_to((x - i)[:, None, None], (n, q.shape[1], 1)))


def _passada(E, W, C, alt):
    """Sinal da passada, de -1 (perna direita à frente) a 1 (esquerda à frente), e quanto o pé mais baixo está longe do chão (0 a 1)"""
    P = W[..., :3, 3]
    d = -(P[:, C['pe_l'], 1] - P[:, C['pe_r'], 1])
    d = d - d[:-1].mean()
    s = suavizar(d, 1.5, True)
    z = suavizar(np.minimum(P[:, C['pe_l'], 2], P[:, C['pe_r'], 2]), 1.5, True)
    return s / max(np.abs(s).max(), 1e-6), (z - z.min()) / max(np.ptp(z), 1e-6)


def batida(E, W, C, fps):
    """Quadro em que a mão mais rápida, vista da bacia, está no pico: a mesma conta de `bate_ms`. É o que o tempo não pode mudar."""
    from ..base import medir
    m = [C[k] for k in ('mao_l', 'mao_r') if k in C]
    if not m or 'quadril' not in C:
        return None
    q = C['quadril']
    pos = W[..., :3, 3]
    X = np.einsum('nji,nkj->nki', orto(W[:, q] @ E.inv[q]), pos[:, m] - pos[:, [q]])
    v = np.linalg.norm(medir.derivadas(X, fps, False, 1)[1], axis=-1)
    return int(v.max(1).argmax())


def ajustar(E, clipe, fps, p, ciclo=None, C=None, cad=None, alt=None):
    """clipe = (T, R, S) locais. p = {parâmetro: valor}. -> (T, R, S)"""
    from .. import estudo as es
    from ..base import medir
    if ruim := set(p) - set(PARAMETROS):
        raise ValueError(f'parâmetro desconhecido: {sorted(ruim)}. Há: {", ".join(PARAMETROS)}')
    p = {k: float(np.clip(v, PARAMETROS[k][1], PARAMETROS[k][2])) for k, v in p.items() if abs(v) > 1e-9}
    if not p:
        return clipe
    T, R, S = (np.array(x, float) for x in clipe)
    n, C = len(T), C or medir.corpo(E)
    cad = es.correntes(E) if cad is None else cad
    R = _unir(R)
    W0 = E.fk(T, R, S)
    if ciclo is None:
        ciclo = medir._fecha(W0[..., :3, 3][:, E.infl] / (alt or 1.8) * 100, es.entre(R[0], R[-1])[E.infl])[0]
    alt = alt or medir.altura(E, C)
    soltos = {i for c, _ in cad for i in c}
    O = _ossos(E, C, soltos)
    q = lambda k: p.get(k, 0.)
    janela = np.ones(n) if ciclo else np.minimum(1, np.minimum(np.arange(n), np.arange(n)[::-1]) / max(2., .12 * n))
    # 1. tempo do golpe: a batida, o começo e o fim ficam onde estão
    if not ciclo and (q('tempo.preparo') or q('tempo.segura')):
        b, x = batida(E, W0, C, fps), np.arange(n, dtype=float)
        if b is None:
            b = n // 3
        u, v = x[:b + 1] / max(b, 1), (x[b:] - b) / max(n - 1 - b, 1)
        x = np.r_[b * u ** (1 + q('tempo.preparo')), (b + (n - 1 - b) * v ** (1 + q('tempo.segura')))[1:]]
        i = np.minimum(x.astype(int), n - 2)
        w = (x - i)[:, None, None]
        T, R, S = T[i] * (1 - w) + T[i + 1] * w, _unir(_ler_em(R, x, False)), S[i] * (1 - w) + S[i + 1] * w
        W0 = E.fk(T, R, S)
    # 2. giros locais: amplitude, atraso, alisamento
    for parte, B in O.items():
        if not B:
            continue
        if k := q(f'amplitude.{parte}'):
            b = _base(R[:, B], ciclo)
            R[:, B] = _qmul(b, _exp(_log(_qmul(b * [-1, -1, -1, 1], R[:, B])) * (1 + k)))
        if parte != 'quadril' and (k := q(f'atraso.{parte}')):
            R[:, B] = _ler_em(_unir(R[:, B]), np.arange(n) - k / 1000 * fps * janela, ciclo)
        if s := max(q('suave.corpo'), q(f'suave.{parte}') if parte == 'bracos' else 0) / 1000 * fps:
            y = unit(suavizar(_unir(R[:, B]), s, ciclo))
            R[:, B] = y if ciclo else _slerp(_unir(R[:, B]), y, np.broadcast_to(janela[:, None, None], (n, len(B), 1)))
    a = Animador(E, (T, R, S))
    # 3. acoplamento com a passada
    if ciclo and any(k.startswith('passo.') for k in p):
        s, voo = _passada(E, W0, C, alt)
        if g := q('passo.quadril'):                                               # perna esquerda à frente leva o lado esquerdo: a bacia gira para a direita
            a.girar(C['quadril'], (0, 0, 1), -g * s)
            for i in O['coluna'][:1]:                                             # o que vem acima não vai junto
                a.girar(i, (0, 0, 1), g * s)
        if z := q('passo.sobe'):
            raiz = [i for i in range(len(E)) if E.pai[i] == E.pai[C['quadril']]] if E.pai[C['quadril']] >= 0 and O['coluna'] and E.pai[O['coluna'][0]] == E.pai[C['quadril']] else [C['quadril']]
            for i in raiz:                                                        # bacia e coluna podem ser irmãs: sobem juntas
                a._aplicar(i, mover(np.c_[np.zeros((n, 2)), z / 100 * alt * (voo - voo.mean())]))
        if (g := q('passo.coluna')) and O['coluna']:
            for i in O['coluna']:
                a.girar(i, (0, 0, 1), g * s / len(O['coluna']))
            if O['cabeca']:
                a.girar(O['cabeca'][0], (0, 0, 1), -.6 * g * s)                   # o rosto fica no caminho
        if g := q('passo.bracos'):
            Rp = orto(a.W[:, C['peito']] @ E.inv[C['peito']]) if 'peito' in C else np.tile(np.eye(3), (n, 1, 1))
            for l, x in (('_l', 1), ('_r', -1)):
                if 'cotovelo' + l in C:
                    o = C.get('ombro' + l, int(E.pai[C['cotovelo' + l]]))
                    a._aplicar(o, em_torno(np.stack([rot(e, d) for e, d in zip(Rp[:, :, 0], x * g * s)]), a.W[:, o, :3, 3]))
    # 4. pernas: o tornozelo volta ao lugar, ou vai para a passada pedida
    lados = [s for s in ('_l', '_r') if 'joelho' + s in C and 'pe' + s in C]
    if lados and any(not k.startswith(('soltas', 'tempo')) and k.split('.')[1] not in ('bracos', 'cabeca') for k in p):
        for l in lados:
            h, j, t = C.get('coxa' + l, int(E.pai[C['joelho' + l]])), C['joelho' + l], C['pe' + l]
            alvo, Rf = W0[:, t, :3, 3].copy(), orto(W0[:, t])
            if ciclo and (q('passada.comprimento') or q('passada.altura')):
                m, chao = alvo[:-1].mean(0), alvo[:, 2].min()
                alvo[:, :2] = m[:2] + (alvo[:, :2] - m[:2]) * [1, 1 + q('passada.comprimento')]
                alvo[:, 2] = chao + (alvo[:, 2] - chao) * (1 + q('passada.altura'))
            _perna(a, E, h, j, t, alvo, Rf)
    # 5. partes soltas, por último: seguem o corpo já ajustado
    if q('soltas.segue') or q('soltas.propria'):
        T1, R1, S1 = a.saida()
        R1 = _unir(R1)
        if k := q('soltas.propria'):
            B = sorted(soltos)
            b = _base(R1[:, B], ciclo)
            R1[:, B] = _qmul(b, _exp(_log(_qmul(b * [-1, -1, -1, 1], R1[:, B])) * (1 + k)))
        a = Animador(E, (T1, R1, S1))
        if k := q('soltas.segue'):
            from ..esqueleto import quat
            for c, base in cad:
                Q = _unir(quat(orto(a.W[:, base] @ E.inv[base]))[:, None])
                for g, i in enumerate(c):
                    antes = _ler_em(Q, np.arange(n) - (g + 1) * GOMO_MS / 1000 * fps * janela, ciclo)
                    v = _log(_qmul(antes, Q * [-1, -1, -1, 1]))[:, 0] * k / len(c) * 2
                    G = trs(np.zeros((n, 3)), _exp(v), np.ones((n, 3)))[:, :3, :3]
                    a._aplicar(i, em_torno(G, a.W[:, i, :3, 3]))
    T1, R1, S1 = a.saida()
    if ciclo:                                                                     # o último quadro repete o primeiro, como no original
        fecha = np.abs((np.asarray(clipe[1])[0] * np.asarray(clipe[1])[-1]).sum(-1)) > .99999
        R1[-1, fecha], T1[-1, fecha] = R1[0, fecha], np.where(np.linalg.norm(clipe[0][0] - clipe[0][-1], axis=-1)[fecha, None] < 1e-2, T1[0, fecha], T1[-1, fecha])
    return T1, unit(R1), S1


def _perna(a, E, h, j, t, alvo, Rf):
    """Duas juntas, sem trocar o plano da perna: o joelho dobra o que falta e a coxa mira o alvo. Ossos entre as três juntas vão junto."""
    H, J, P = (a.W[:, i, :3, 3].copy() for i in (h, j, t))
    l1, l2 = np.linalg.norm(J - H, axis=1), np.linalg.norm(P - J, axis=1)
    d0, d = np.linalg.norm(P - H, axis=1), np.linalg.norm(alvo - H, axis=1)
    teto = np.maximum(.999 * (l1 + l2), d0)                                       # quem já esticava além do osso (a Riot faz) pode ficar como estava
    d = np.clip(d, np.abs(l1 - l2) * 1.02 + 1e-6, teto)
    dobra = lambda x: np.arccos(np.clip((l1 ** 2 + l2 ** 2 - x ** 2) / np.maximum(2 * l1 * l2, 1e-9), -1, 1))
    eixo = np.cross(H - J, P - J)
    c = np.linalg.norm(eixo, axis=1, keepdims=True)
    lado = orto(a.W[:, h] @ E.inv[h]) @ np.array([1., 0, 0])                      # perna reta não tem plano: dobra para a frente
    eixo = np.where(c > 1e-3 * (l1 * l2)[:, None], eixo / np.maximum(c, 1e-12), lado)
    g = np.degrees(dobra(d) - dobra(d0))
    a._aplicar(j, em_torno(np.stack([rot(e, x) for e, x in zip(eixo, g)]), J))
    from ..esqueleto import giro_entre
    P = a.W[:, t, :3, 3]
    a._aplicar(h, em_torno(giro_entre(P - H, alvo - H), H))
    a._aplicar(t, em_torno(Rf @ np.swapaxes(orto(a.W[:, t]), -1, -2), a.W[:, t, :3, 3]))
