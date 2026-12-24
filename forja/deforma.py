"""Esticar e achatar de propósito (squash & stretch): quanto cada membro muda de tamanho em cada quadro, contra a pose de repouso.

O olho lê o membro que estica no golpe como velocidade e peso; o que nunca muda de comprimento lê como boneco. Medido em comprimento (de junta a junta) e em grossura (escala do osso).
"""
import json
from pathlib import Path
import numpy as np
from .arcos import achar
from .medidas import MEMBROS, PONTA, esticamento as medir, fator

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
