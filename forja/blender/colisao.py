"""Roda DENTRO do Blender: conta pares de triângulos que se cruzam entre partes, por quadro."""
import json
import sys
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree

J = json.loads(Path(sys.argv[sys.argv.index('--') + 1]).read_text())
r = {}
for clipe, npz in J['clipes'].items():
    d = np.load(npz)
    P = d['P']
    r[clipe] = {}
    for a, b in J['pares']:
        q = []
        for x in P:
            t = [BVHTree.FromPolygons(x[d['v_' + k]].tolist(), d['f_' + k].tolist(), all_triangles=True) for k in (a, b)]
            q.append(len(t[0].overlap(t[1])))
        r[clipe][f'{a} x {b}'] = q
Path(J['saida']).write_text(json.dumps(r))
