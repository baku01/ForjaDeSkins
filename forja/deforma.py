"""Esticar e achatar de propósito (squash & stretch): quanto cada membro muda de tamanho em cada quadro, contra a pose de repouso.

O olho lê o membro que estica no golpe como velocidade e peso; o que nunca muda de comprimento lê como boneco. Medido em comprimento (de junta a junta) e em grossura (escala do osso).
"""
import json
from pathlib import Path
import numpy as np
from .arcos import achar

MEMBROS = dict(braco=('ombro', 'cotovelo'), antebraco=('cotovelo', 'mao'), coxa=('coxa', 'joelho'), canela=('joelho', 'pe'), pe=('pe', 'dedo'))


def medir(E, W):
    """{membro: comprimento/repouso por quadro (n,)}: 'braco_l', ..., 'tronco', 'pescoco', e 'mao_l'/'cabeca' = tamanho (média das escalas do osso)."""
    o, r = achar(E), {}
    if o is None:
        return None
    d = lambda a, b: np.linalg.norm(W[:, o[a], :3, 3] - W[:, o[b], :3, 3], axis=1) / max(1e-6, np.linalg.norm(E.bind[o[a], :3, 3] - E.bind[o[b], :3, 3]))
    esc = lambda i: np.linalg.norm(W[:, i, :3, :3], axis=1).mean(1) / np.linalg.norm(E.bind[i, :3, :3], axis=0).mean()
    for k, (a, b) in MEMBROS.items():
        for l in 'lr':
            if f'{b}_{l}' in o and o[f'{b}_{l}'] is not None:
                r[f'{k}_{l}'] = d(f'{a}_{l}', f'{b}_{l}')
    c, i = [], o['pescoco']                                                       # a coluna é medida pela soma dos gomos: dobrar não encurta
    while i >= 0 and i != o['quadril']:
        c.append(i); i = E.pai[i]
    c.append(o['quadril'])
    f = lambda M: sum(np.linalg.norm(M[..., a, :3, 3] - M[..., b, :3, 3], axis=-1) for a, b in zip(c, c[1:]))
    r['tronco'] = f(W) / f(E.bind)
    for l in 'lr':
        r[f'mao_{l}'] = esc(o[f'mao_{l}'])
    r['cabeca'] = esc(o['cabeca'])
    return r


PONTA = dict(braco='cotovelo', antebraco='mao', coxa='joelho', canela='pe', pe='dedo', mao='mao')


def fator(E, W, k, nome):
    """O fator de distorção de um membro: {estica, q, achata, qa, dura, vel, junto}.

    estica/achata: maior e menor tamanho (1 = repouso) e o quadro; dura: quadros acima da metade do pico; vel: cm por quadro da ponta do membro, no quadro do pico e nos dois vizinhos;
    junto: correlação entre tamanho e velocidade da ponta (o esticão que serve ao movimento anda junto com ela; o que não anda é defeito)."""
    o, (m, _, l) = achar(E), nome.rpartition('_')
    i = o.get(f'{PONTA[m]}_{l}') if m in PONTA else o['pescoco']
    x = W[:, i, :3, 3]
    v = np.r_[0, np.linalg.norm(np.diff(x, axis=0), axis=1)] * 100
    q, d = int(k.argmax()), k - 1
    return dict(estica=float(k.max()), q=q, achata=float(k.min()), qa=int(k.argmin()), dura=int((d > d.max() / 2).sum()) if d.max() > .03 else 0, vel=float(v[max(0, q - 1):q + 2].max()),
                junto=float(np.corrcoef(d, v)[0, 1]) if np.ptp(d) > .01 and np.ptp(v) > 1 else 0.)


def comando(proj, a):
    """./f deforma: fator de distorção por clipe e membro, Riot e nosso lado a lado. Só mostra membro que passa de --minimo em um dos dois."""
    from .percepcao import _modelo
    N, R = _modelo(proj, a.versao), _modelo(proj, 'riot')
    todos = [n.split('_', 2)[-1] for n in proj.anims('principal')]
    cab = 'estica(q)  achata(q)  dura cm/q junto'
    print(f'{"clipe":26}{"membro":12}{"Riot: " + cab:48}{"nosso: " + cab}')
    for c in a.clipes or todos:
        try:
            U = [m.matrizes(c) @ m.E.bind for m in (R, N)]
            x, y = (medir(m.E, W) for m, W in zip((R, N), U))
        except (KeyError, FileNotFoundError, SystemExit):
            continue
        for k in x:
            if max(np.ptp(x[k]), np.ptp(y[k]), abs(x[k].max() - 1), abs(1 - x[k].min())) * 100 < a.minimo:
                continue
            t = lambda E, W, v: '{estica:5.2f} (q{q:<3}) {achata:5.2f} (q{qa:<3}) {dura:3} {vel:5.0f} {junto:6.2f}'.format(**fator(E, W, v, k))
            print(f'{c:26}{k:12}{t(R.E, U[0], x[k]):48}{t(N.E, U[1], y[k])}')
            if a.quadros:
                for v in (x[k], y[k]):
                    print(' ' * 30, ' '.join(f'{q * 100:.0f}' for q in v[:40]))


def esticar(E, T, chaves, coluna=('Spine1', 'Spine2', 'Spine3', 'Neck')):
    """Aplica o esticão no fim de tudo, como a Riot faz: afasta a junta do pai (a escala do osso fica em 1). T local (n, ossos, 3) -> nova T.

    chaves: {'braco_r': [(quadro, 1.5), ...], 'antebraco_l', 'perna_r' (coxa e canela juntas), 'tronco'}. Fora das chaves vale 1. Pico na batida, 1 a 3 quadros: segurado, vira defeito.
    Não use em perna que está no chão: o pé sai do lugar."""
    from .animacao import curva
    o, n, T = achar(E), len(T), T.copy()
    for nome, ch in chaves.items():
        ch = [(q, k) for q, k in ch if q <= n - 1]
        k = curva(n, ([(0, ch[0][1])] if ch[0][0] > 0 else []) + ch + ([(n - 1, ch[-1][1])] if ch[-1][0] < n - 1 else []))
        m, _, l = nome.rpartition('_') if nome != 'tronco' else (nome, '', '')
        if m == 'tronco':
            i = [E.id(x) for x in coluna]
            comp = np.linalg.norm(E.bind[i, :3, 3] - E.bind[E.pai[i], :3, 3], axis=1)
            f = 1 + (k - 1) * comp.sum() / comp[:-1].sum()                       # o pescoço não estica: quem abre são as vértebras
            for x in i[:-1]:
                T[:, x] *= f[:, None]
            continue
        for a in {'braco': ('ombro',), 'antebraco': ('cotovelo',), 'membro': ('ombro', 'cotovelo'), 'perna': ('coxa', 'joelho')}[m]:
            fim, x = o[f"{dict(ombro='cotovelo', cotovelo='mao', coxa='joelho', joelho='pe')[a]}_{l}"], None
            j = fim
            while j != o[f'{a}_{l}']:                                             # cadeia com osso no meio (KneeUpper): todos os gomos
                T[:, j] *= k[:, None]
                j = E.pai[j]
    return T
