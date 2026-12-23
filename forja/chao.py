"""Quanto a malha VISÍVEL passa do chão, por parte e por quadro, contra o original.

`contato.pisar` só olha o pé. Garra que cresce na batida com o tronco deitado passava 46 cm do chão sem nenhuma medida acusar.
"""
import re
import numpy as np

PARTES = (('tentáculo', r'tent|crit'), ('pé', r'foot|toe|knee'), ('mão', r'hand|index|middle|ring|pinky|thumb|elbow|blade|weapon'), ('corpo', ''))


def medir(m, clipe):
    """m: imagens.Modelo -> {parte: altura mínima (cm) por quadro}, só do que aparece."""
    z = m.poses(clipe)[..., 2] * 100
    vis, dono = m.mostra(clipe, range(len(z))), np.array([next(p for p, r in PARTES if re.search(r, n, re.I)) for n in m.E.nomes])[m.dom]
    ver = np.zeros(z.shape, bool)
    for k in range(len(m.nomes)):
        ver[:, np.unique(m.F[m.M == k])] |= vis[:, [k]]
    z = np.where(ver, z, 1e3)
    return {p: z[:, dono == p].min(1) for p, _ in PARTES if (dono == p).any()}


def comando(proj, a):
    """./f chao: clipes em que alguma parte passa do chão mais que `--limite` cm."""
    from .percepcao import _modelo
    M = [(r, _modelo(proj, v)) for r, v in (('Riot', 'riot'), ('nosso', a.versao))]
    todos = [n.split('_', 2)[-1] if a.prefixo is None else n.removeprefix(a.prefixo) for n in proj.anims('principal')]
    limpos = 0
    for c in a.clipes or todos:
        o = {}
        for r, m in M:
            try:
                o[r] = '  '.join(f'{p} {-z.min():.0f} cm (q{z.argmin()}, {(z < -a.limite).sum()} quadros)' for p, z in medir(m, c).items() if z.min() < -a.limite)
            except (KeyError, FileNotFoundError, SystemExit, ValueError):
                break
        if o.get('nosso'):
            print(f'{c:30} nosso: {o["nosso"]}' + (f'   | Riot: {o["Riot"]}' if o['Riot'] else ''))
        else:
            limpos += 'nosso' in o
    print(f'{limpos} clipes limpos')
