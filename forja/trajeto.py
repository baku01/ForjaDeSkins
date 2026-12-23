"""Rastreia cada elemento do corpo quadro a quadro e compara o TRAJETO com o do original: onde começa, onde termina, o caminho e quando corre mais.

Amplitude parecida não basta: um clipe que varre o mesmo tanto mas acaba em pé onde o original acaba voando não é o mesmo movimento. Tudo em cm, no mundo (o jogo e os efeitos contam com a posição).
"""
import numpy as np
from .arcos import achar

ELEMENTOS = dict(quadril='quadril', cabeca='cabeca', mao_e='mao_l', mao_d='mao_r', joelho_e='joelho_l', joelho_d='joelho_r', pe_e='pe_l', pe_d='pe_r')


def pontos(proj, m, c, extra=None):
    """{elemento: (n,3) em cm}. extra: {nome: expressão regular} da skin (skin.toml [trajeto]): o vértice mais longe do peito entre os que o osso manda (ponta de garra, de tentáculo)."""
    from .esqueleto import deformar
    import re
    o, T = achar(m.E), m.matrizes(c)
    W = T @ m.E.bind
    r = {k: W[:, o[v], :3, 3] * 100 for k, v in ELEMENTOS.items() if o.get(v) is not None}
    if extra:
        dom = m.ossos[np.arange(len(m.w)), m.w.argmax(1)]
        B = m.E.bind[o['pescoco'], :3, 3]
        for k, er in extra.items():
            I = np.flatnonzero(np.isin(dom, [i for i, x in enumerate(m.E.nomes) if re.fullmatch(er, x)]))
            if len(I):
                V = deformar(m.pos[I], m.ossos[I], m.w[I], T) * 100
                s = r['quadril'][:, None]
                r[k] = V[:, np.linalg.norm(V - s, axis=2).max(0).argmax()]
    return r


def comparar(a, b):
    """Dois trajetos (n,3) -> dict. ini/fim/meio: distância entre os dois no primeiro, no último e na média dos quadros; razao: caminho nosso / dele; pico: quadro da maior velocidade de cada um; rumo: cosseno
    entre o deslocamento total (começo ao fim) dos dois, só quando ambos saem do lugar."""
    n = min(len(a), len(b))
    a, b = a[:n], b[:n]
    d, va, vb = np.linalg.norm(a - b, axis=1), np.linalg.norm(np.diff(a, axis=0), axis=1), np.linalg.norm(np.diff(b, axis=0), axis=1)
    ta, tb = a[-1] - a[0], b[-1] - b[0]
    na, nb = np.linalg.norm(ta), np.linalg.norm(tb)
    return dict(ini=d[0], fim=d[-1], meio=d.mean(), pior=d.max(), qpior=int(d.argmax()), caminho=(va.sum(), vb.sum()), razao=vb.sum() / max(va.sum(), 1), pico=(int(va.argmax()) + 1, int(vb.argmax()) + 1), vel=(va.max(), vb.max()),
                vai=(na, nb), rumo=float(ta @ tb / (na * nb)) if min(na, nb) > 15 else np.nan)


def comando(proj, a):
    """./f trajeto: por clipe e elemento, a distância até o original no começo, no fim e na média, e o caminho de cada um. --quadros: as posições."""
    from .percepcao import _modelo
    R, N = _modelo(proj, 'riot'), _modelo(proj, a.versao)
    ex = proj.cfg.get('trajeto', {}) if hasattr(proj, 'cfg') else {}
    todos = [n.split('_', 2)[-1] if a.prefixo is None else n.removeprefix(a.prefixo) for n in proj.anims('principal')]
    print(f'{"clipe":26}{"elemento":12}{"começo":>7}{"fim":>6}{"média":>7}{"pior(q)":>11}{"caminho":>13}{"pico cm/q":>12}{"no quadro":>10}{"vai":>11}{"rumo":>6}')
    G = {}
    for c in a.clipes or todos:
        try:
            x, y = pontos(proj, R, c, ex.get('original')), pontos(proj, N, c, ex.get('novo'))
        except (KeyError, FileNotFoundError, SystemExit):
            continue
        for k in x:
            if k not in y:
                continue
            r = comparar(x[k], y[k])
            G.setdefault(c, []).append((r['ini'], r['fim'], r['meio']))
            if a.clipes:
                print(f'{c:26}{k:12}{r["ini"]:7.0f}{r["fim"]:6.0f}{r["meio"]:7.0f}{r["pior"]:7.0f} q{r["qpior"]:<3}{r["caminho"][0]:7.0f}>{r["caminho"][1]:<5.0f}{r["vel"][0]:6.0f}>{r["vel"][1]:<5.0f}{r["pico"][0]:5}>{r["pico"][1]:<4}{r["vai"][0]:6.0f}>{r["vai"][1]:<4.0f}{r["rumo"]:6.2f}')
                if a.quadros:
                    for z, l in enumerate('xyz'):
                        print(' ' * 28, l, 'Riot ', ' '.join(f'{v:4.0f}' for v in x[k][:32, z])); print(' ' * 28, l, 'nosso', ' '.join(f'{v:4.0f}' for v in y[k][:32, z]))
    print(f'\n{"média dos elementos, cm":28}{"começo":>8}{"fim":>8}{"média":>8}')
    for c, v in sorted(G.items(), key=lambda t: -np.mean([u[1] for u in t[1]])):
        print(f'{c:28}' + ''.join(f'{z:8.0f}' for z in np.mean(v, 0)))
