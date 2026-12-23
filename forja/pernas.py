"""As pernas em relação ao CORPO e ao CHÃO, clipe a clipe, contra o mesmo clipe da Riot.

`arcos` compara com a categoria inteira; aqui a régua é o original: quanto a perna abre para a frente e para trás, quanto se afasta do eixo do tronco, quanto estica, quanto o pé sobe, a largura da base,
a altura do quadril, e se o pé apoiado escorrega ou fura o chão. Comprimentos em % da perna esticada de cada um: corpos de tamanhos diferentes se comparam.
"""
import numpy as np
from .arcos import achar

DIZ = dict(passada='perna: frente e trás, graus', abre='perna: abre de lado, graus', corpo='perna contra o tronco, graus', joelho='joelho dobra e estica, graus', reta='joelho mais esticado, graus', alcance='quadril ao pé: varia, % perna',
           sobe='pé sobe, % perna', veloz='pé, % perna por quadro (p95)', base='distância entre os pés (máx.), % perna', baixo='quadril mais baixo, % perna', alto='quadril mais alto, % perna', escorrega='pé apoiado escorrega, % perna por quadro',
           fura='pé abaixo do chão, % perna')
RAZAO = ('passada', 'abre', 'corpo', 'joelho', 'alcance', 'sobe', 'veloz')
FOLGA = dict(passada=12, abre=12, corpo=12, joelho=15, alcance=8, sobe=8, veloz=4)          # diferença que o olho não vê: não acusa


def curvas(E, W):
    """Por quadro: {'l': {passada, abre, corpo, joelho, alcance, sobe, passo}, 'r':…, 'base', 'quadril'}. Passada + = pé à frente do quadril."""
    o = achar(E)
    p = {k: W[:, i, :3, 3] for k, i in o.items() if i is not None}
    B = {k: E.bind[i, :3, 3] for k, i in o.items() if i is not None}
    L = np.mean([np.linalg.norm(B[f'coxa_{l}'] - B[f'joelho_{l}']) + np.linalg.norm(B[f'joelho_{l}'] - B[f'pe_{l}']) for l in 'lr'])
    x = p['coxa_l'] - p['coxa_r']
    x = x * [1, 1, 0]
    x /= np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9)
    f = np.stack([x[:, 1], -x[:, 0], 0 * x[:, 0]], 1)                                    # frente do quadril (esquerda em +x, frente em -y)
    t = p['pescoco'] - p['quadril']
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    r = dict(base=np.linalg.norm((p['pe_l'] - p['pe_r'])[:, :2], axis=1) / L * 100, quadril=p['quadril'][:, 2] / L * 100, perna=L)
    for l, s in (('l', 1), ('r', -1)):
        d = p[f'pe_{l}'] - p[f'coxa_{l}']
        n = np.linalg.norm(d, axis=1)
        a, b = p[f'joelho_{l}'] - p[f'coxa_{l}'], p[f'pe_{l}'] - p[f'joelho_{l}']
        k = f'dedo_{l}' if f'dedo_{l}' in p else f'pe_{l}'
        r[l] = dict(passada=np.degrees(np.arcsin(np.clip((d * f).sum(1) / n, -1, 1))), abre=np.degrees(np.arcsin(np.clip(s * (d * x).sum(1) / n, -1, 1))), corpo=180 - np.degrees(np.arccos(np.clip((d * t).sum(1) / n, -1, 1))),
                    joelho=np.degrees(np.arccos(np.clip((a * b).sum(1) / np.linalg.norm(a, axis=1) / np.linalg.norm(b, axis=1), -1, 1))), alcance=n / L * 100, sobe=(p[k][:, 2] - B[k][2]) / L * 100,
                    passo=np.r_[0, np.linalg.norm(np.diff(p[k], axis=0), axis=1)] / L * 100, plano=np.r_[0, np.linalg.norm(np.diff(p[k][:, :2], axis=0), axis=1)] / L * 100)
    return r


def resumo(c, ciclo_anda=False):
    m = {k: float(np.mean([np.ptp(c[l][k]) for l in 'lr'])) for k in ('passada', 'abre', 'corpo', 'joelho', 'alcance', 'sobe')}
    pl = [c[l]['plano'][1:][(c[l]['sobe'][1:] < 3) & (c[l]['sobe'][:-1] < 3)] for l in 'lr']
    pl = np.concatenate(pl)
    m.update(reta=float(np.mean([c[l]['joelho'].min() for l in 'lr'])), veloz=float(np.mean([np.percentile(c[l]['passo'][1:], 95) for l in 'lr'])), base=float(c['base'].max()), baixo=float(c['quadril'].min()), alto=float(c['quadril'].max()),
             escorrega=float('nan') if ciclo_anda or not len(pl) else float(np.percentile(pl, 90)), fura=float(max(0, -min(c[l]['sobe'].min() for l in 'lr'))))
    return m


def comparar(proj, clipes, versao):
    from .percepcao import _modelo
    a, b, r = _modelo(proj, 'riot'), _modelo(proj, versao), {}
    for c in clipes:
        try:
            x, y = (curvas(m.E, m.matrizes(c) @ m.E.bind) for m in (a, b))
        except (KeyError, FileNotFoundError, SystemExit, ValueError):
            continue
        anda = any(k in c for k in ('run', 'haste'))
        r[c] = (resumo(x, anda), resumo(y, anda), x, y)
    return r


def fora(o, n):
    """O que destoa do original: [(quanto, medida)]."""
    r = [(float(np.log2(max(n[k], 1) / max(o[k], 1))), k) for k in RAZAO if abs(n[k] - o[k]) > FOLGA[k] and not .7 < max(n[k], 1) / max(o[k], 1) < 1.43]
    if n['reta'] > o['reta'] + 15:
        r.append((-1., 'reta'))
    if n['fura'] > max(4, o['fura'] + 3):
        r.append((1., 'fura'))
    if n['escorrega'] > max(3, 1.5 * np.nan_to_num(o['escorrega'])):
        r.append((1., 'escorrega'))
    return sorted(r, key=lambda x: -abs(x[0]))


def comando(proj, a):
    """./f pernas: cada clipe contra o original. Mostra Riot>nosso e marca o que destoa. --quadros: as curvas por quadro."""
    todos = [n.split('_', 2)[-1] if a.prefixo is None else n.removeprefix(a.prefixo) for n in proj.anims('principal')]
    R = comparar(proj, a.clipes or todos, a.versao)
    col = ('passada', 'abre', 'corpo', 'joelho', 'reta', 'alcance', 'sobe', 'veloz', 'base', 'baixo', 'alto', 'escorrega', 'fura')
    print('\n'.join(f'{k:10}{DIZ[k]}' for k in col), '\n')
    print(f'{"clipe":28}' + ''.join(f'{k:>10}' for k in col) + '   destoa')
    ruins = 0
    for c, (o, n, x, y) in sorted(R.items(), key=lambda t: -sum(abs(z) for z, _ in fora(t[1][0], t[1][1]))):
        f = fora(o, n)
        ruins += bool(f)
        v = lambda t: '-' if np.isnan(t) else f'{t:.0f}'
        print(f'{c:28}' + ''.join(f'{v(o[k]) + ">" + v(n[k]):>10}' for k in col) + '   ' + ', '.join(k + ('+' if z > 0 else '-') for z, k in f))
        if a.quadros:
            for l in 'lr':
                for k in ('passada', 'abre', 'corpo', 'joelho', 'sobe'):
                    for rot, z in (('Riot', x), ('nosso', y)):
                        print(f'   {l} {k:8}{rot:6}', ' '.join(f'{u:4.0f}' for u in z[l][k][:40]))
            for rot, z in (('Riot', x), ('nosso', y)):
                print(f'   quadril   {rot:6}', ' '.join(f'{u:4.0f}' for u in z['quadril'][:40]))
    print(f'destoam: {ruins} de {len(R)} clipes')
