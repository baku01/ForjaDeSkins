"""A curva das costas quadro a quadro, contra o original: inclinação da bacia, do peito e o ARCO entre eles.

Medir o tronco como uma linha do quadril ao pescoço esconde a curva: o peito que arqueia para trás enquanto a bacia avança dá a mesma linha de um tronco reto. É o arco que o olho lê como "invergadura".
"""
import numpy as np
from .esqueleto import orto


def costas(E):
    """Ossos das costas, da bacia ao pescoço, com os nomes que o campeão usa. KeyError se não há bacia ou coluna."""
    todos = {n.lower() for n in E.nomes}
    tem = lambda *q: [n for n in q if n.lower() in todos]
    b, s, p = tem('RootUpper', 'Pelvis', 'C_Pelvis', 'Hip', 'Root'), tem('Spine1', 'Spine2', 'Spine3') or tem('C_Spine1', 'C_Spine2', 'C_Spine3') or tem('Spine', 'C_Spine'), tem('Neck', 'C_Neck', 'Neck1')
    if not b or not s:
        raise KeyError('bacia ou coluna')
    return [b[0], *s, *p[:1]], s[-1]


def curvas(E, W):
    """Graus por quadro. bacia/peito: + = inclina para a frente; arco = peito - bacia: + curva para a frente (corcunda), - arqueia para trás; lado: + = para a esquerda dele; torce: peito contra bacia;
    comprimento: tamanho da coluna / repouso (o fator de distorção do dorso)."""
    coluna, peito = costas(E)
    bacia = coluna[0]
    R = {k: orto(W[:, E.id(k)] @ E.inv[E.id(k)]) for k in (bacia, peito)}
    p = {k: np.degrees(np.unwrap(np.arctan2(-R[k][:, 1, 2], R[k][:, 2, 2]))) for k in R}
    yaw = {k: np.degrees(np.unwrap(np.arctan2(R[k][:, 1, 0] - R[k][:, 0, 1], R[k][:, 0, 0] + R[k][:, 1, 1]))) for k in R}
    i = [E.id(k) for k in coluna]
    f = lambda M: np.linalg.norm(np.diff(M[..., i, :, :][..., :3, 3], axis=-2), axis=-1).sum(-1)
    t = yaw[peito] - yaw[bacia]
    return dict(bacia=p[bacia], peito=p[peito], arco=p[peito] - p[bacia], lado=np.degrees(np.arcsin(np.clip(R[peito][:, 0, 2], -1, 1))), torce=t - 360 * np.round(np.median(t) / 360), comprimento=100 * f(W) / f(E.bind))


def comando(proj, a):
    """./f dorso: por clipe, quanto a bacia, o peito e o arco variam (menor a maior, no quadro) e a diferença média; --quadros mostra as curvas."""
    from .percepcao import _modelo
    M = [(r, _modelo(proj, v)) for r, v in (('Riot', 'riot'), ('nosso', a.versao))]
    todos = [n.split('_', 2)[-1] if a.prefixo is None else n.removeprefix(a.prefixo) for n in proj.anims('principal')]
    try:
        costas(M[0][1].E)
    except KeyError as x:
        raise SystemExit(f'esqueleto sem {x.args[0]} com nome conhecido: este comando não serve para ele')
    L = []
    for c in a.clipes or todos:
        try:
            x, y = (curvas(m.E, m.matrizes(c) @ m.E.bind) for _, m in M)
        except (KeyError, FileNotFoundError, SystemExit, ValueError):
            print(f'{c}: não deu para ler; fica de fora')
            continue
        n = min(len(x['arco']), len(y['arco']))
        L.append((np.ptp(y['arco']) / max(np.ptp(x['arco']), 5), np.abs(x['arco'] - y['arco'][:n]).mean() + np.abs(x['peito'] - y['peito'][:n]).mean(), c, x, y))
    print(f'{"clipe":28}{"arco Riot":>20}{"arco nosso":>20}{"varia":>8}{"dif.média":>10}{"peito Riot":>20}{"peito nosso":>20}')
    t = lambda v: f'{v.min():.0f} (q{v.argmin()}) a {v.max():.0f} (q{v.argmax()})'
    for r, d, c, x, y in sorted(L, key=lambda z: -z[1]):
        print(f'{c:28}{t(x["arco"]):>20}{t(y["arco"]):>20}{r:7.1f}x{d / 2:10.0f}{t(x["peito"]):>20}{t(y["peito"]):>20}')
        if a.quadros:
            for k in x:
                for rot, z in (('Riot', x), ('nosso', y)):
                    print(f'   {k:12}{rot:6}', ' '.join(f'{v:4.0f}' for v in z[k][:40]))
