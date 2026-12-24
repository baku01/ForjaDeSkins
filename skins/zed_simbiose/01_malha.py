"""Malha. Só os brotos de gosma mudam: eram tronco nodoso com três raminhos (lia como galho seco); saem.
Um gancho liso no lugar foi testado e lia como chifre solto num ombro só.
Esqueleto, submeshes e todo o resto seguem os recebidos."""
import numpy as np
from comum import MODELOS, P, base
from forja import malha as ml
from forja.esqueleto import Esqueleto

for modelo in MODELOS:
    rk, rs = P.rel(modelo, 'skl'), P.rel(modelo, 'skn')
    E = Esqueleto(base(rk)); M = ml.Malha(base(rs), E); d = M.dominante()
    k = M.nomes.index('Skin13_Mat'); F = M.F[k]
    co = ml.componentes(M.p, F)[F[:, 0]]
    go = np.array([n.startswith('Gos_') for n in E.nomes])
    sai = np.isin(co, np.unique(co[go[d[F]].any(1)]))
    M.F[k] = F[~sai]
    # lâmina do E dividia a faixa do tentáculo: o reflexo do dorso cruzava a foice em listras. Agora ela usa só o lado escuro (ventre), do miolo ao gume
    lam = np.isin(d, [E.id(x) for x in ('L_Toe_end_new', 'L_Foot_end_temp', 'R_Toe_end_new', 'R_Foot_end_temp')])
    M.uv[lam, 0] = .8125 + .176 * (.66 + .08 * ((M.uv[lam, 0] - .8125) / .176 - .5))
    n = M.gravar(P.saida(rs), E)
    print(f'{modelo}: {int(sai.sum())} triângulos de galho saem; {n} vértices')
