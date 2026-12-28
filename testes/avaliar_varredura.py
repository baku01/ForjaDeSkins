"""A varredura acusa o defeito que se põe de propósito? Operação manual, com o jogo instalado, fora da suíte:

    .venv/bin/python -B -m testes.avaliar_varredura --campeoes 60

Em cada campeão da Riot, um golpe recebe um defeito por vez, do tamanho dos que o dono encontrou, e `varredura.julgar` compara com o mesmo golpe intacto.
Só conta o defeito que aconteceu mesmo: a mão entrou no corpo pela conta exata de ângulo sólido, o pé desceu, o joelho saiu do lugar, a faixa aparece na câmera do jogo.
O alarme falso se mede em outro lugar: a contraprova de `./f base varredura`.
"""
import argparse
import collections
import random
import sqlite3
import numpy as np
from forja import anatomia, contato, formatos as fm, varredura as va
from forja.base import banco, varredura as bv
from forja.esqueleto import em_torno, giro_entre, mover, rot_livre
from forja.percepcao import ALTURA_PX, _raster, tela
from forja.projeto import paralelo

norma = lambda x: np.linalg.norm(x, axis=-1)


def voltas_exatas(p, T):
    """p (k,3), triângulos T (f,3,3) -> quantas vezes a casca se fecha em volta de cada ponto."""
    A = T[None] - p[:, None, None]
    n, (a, b, c) = norma(A), np.moveaxis(A, 2, 0)
    baixo = n.prod(-1) + (a * b).sum(-1) * n[..., 2] + (b * c).sum(-1) * n[..., 0] + (c * a).sum(-1) * n[..., 1]
    return np.abs(np.arctan2((a * np.cross(b, c)).sum(-1), baixo).sum(1) / (2 * np.pi))


def pontos_na_tela(P, F, quais, m, lado=400):
    """Quantos pontos da câmera do jogo as faces `quais` pintam no rumo em que mais se veem, com o corpo na frente ou atrás. m: metros por ponto."""
    r = []
    for g in 0, 90, 180, 270:
        x, y, z = tela(P - np.median(P[F].reshape(-1, 3), 0), ALTURA_PX * m, g)
        o = np.argsort(z[F].mean(1))
        dono = _raster(x + lado / 2, y + lado / 2, z, F[o], np.zeros((len(P), 1)), lado)[1]
        r.append((quais[o][dono[dono >= 0]]).sum())
    return max(r)


def gira(E, W, i, q, G):
    """Leva o osso `i` e tudo o que pende dele por G (quadros,4,4), só nos quadros q."""
    ids = E.descendentes(i)
    W[q[:, None], ids] = G[:, None] @ W[q[:, None], ids]


def leva(E, W, juntas, alvo, forca):
    """A ponta de um membro de dois ossos vai a `alvo` (n,3), na medida de `forca` (n,), sem esticar osso."""
    W, q = W.copy(), np.flatnonzero(forca > 0)
    a, b, c = juntas
    onde = lambda i: W[q, i, :3, 3]
    A, B, H = map(onde, juntas)
    T = H + (alvo[q] - H) * forca[q, None]
    u, v = A - B, H - B
    l1, l2 = norma(u), norma(v)
    d = np.clip(norma(T - A), np.abs(l1 - l2) + .01, l1 + l2 - .002)
    angulo = lambda x: np.arccos(np.clip(x, -1, 1))
    eixo = np.cross(u, v)
    eixo = np.where(norma(eixo)[:, None] < 1e-6, [1., 0, 0], eixo)
    gira(E, W, b, q, em_torno(rot_livre(eixo, angulo((l1 ** 2 + l2 ** 2 - d ** 2) / (2 * l1 * l2)) - angulo((u * v).sum(-1) / (l1 * l2))), B))
    gira(E, W, a, q, em_torno(giro_entre(onde(c) - A, T - A), A))
    return W


def costura_do_meio(S):
    """(vértices da metade esquerda, os da direita): os pares que ocupam o mesmo lugar na linha do meio do tronco, um de cada lado da costura."""
    v = np.flatnonzero((np.abs(S.p[:, 0]) < .02 * S.escala) & np.isin(S.dom, [S.E.id(x) for x in anatomia.volumes(S.E).get('tronco', ())]) & np.isin(np.arange(len(S.p)), S.F))
    if len(v) < 2:
        return v[:0], v[:0]
    lado = np.zeros(len(S.p))
    np.add.at(lado, S.F.ravel(), np.repeat(S.p[S.F].mean(1)[:, 0], 3))
    g = va.linhas(np.round(S.p[v] * 1e4).astype(np.int64))
    a, b = ({k: x for k, x in zip(g, v) if s * lado[x] > 0} for s in (1, -1))
    return tuple(np.array([x[k] for k in a.keys() & b.keys()], int) for x in (a, b))


def partido(S, M):
    """A mesma pele com cada lado da costura `M` 60% preso à clavícula do seu lado. None se o corpo não tem costura no meio, ou se os dois braços saem do mesmo osso."""
    dono = {l: S.E.pai[S.C[f'ombro_{l}']] for l in 'lr' if f'ombro_{l}' in S.C}
    if len(dono) < 2 or dono['l'] == dono['r'] or not len(M[0]):
        return None
    b, w = S.b.copy(), S.w.copy()
    for v, l in zip(M, 'lr'):
        b[v], w[v] = np.c_[S.dom[v], np.full(len(v), dono[l]), 0 * v, 0 * v], [.4, .6, 0, 0]
    return va.Superficie(S.E, S.p, S.F, S.sub, S.nomes, b, w, S.escala)


def abre(S, W, vis, a, b):
    """Quanto os pares de vértices (a, b) se separam, em metros, nos quadros em que se vê: a pele posta vértice a vértice, sem as contas da varredura."""
    pos = lambda v: np.einsum('vk,qvkij,vj->qvi', S.w[v], (W @ S.E.inv)[:, S.b[v]], np.c_[S.p[v], np.ones(len(v))])[..., :3]
    return float((norma(pos(a) - pos(b)) * (vis[:, S.sub[a]] & vis[:, S.sub[b]])).max())


def defeitos(S, pele, W, vis):
    """{nome: (o que a linha deve dizer, Superficie, W)} dos que dá para pôr neste corpo."""
    E, J, n, r = S.E, S.C, len(W), {}
    p = lambda j: W[:, J[j], :3, 3]
    x = np.arange(n) / (n - 1)
    meio = np.clip(np.minimum(x - .3, .7 - x) * n / 3 + 1, 0, 1)             # 30 a 70% do clipe, com três quadros de entrada e de saída
    partes = contato.pares(pele.m)[1]
    if all(k in J for k in ('ombro_l', 'cotovelo_l', 'mao_l', 'ombro_r', 'quadril')):
        braco, ombros = [J[k] for k in ('ombro_l', 'cotovelo_l', 'mao_l')], (p('ombro_l') + p('ombro_r')) / 2
        alvos = {'tronco': ombros + .3 * (p('quadril') - ombros)}
        if {'coxa_l', 'joelho_l'} <= J.keys():
            alvos['perna'] = (p('coxa_l') + p('joelho_l')) / 2
        if 'cabeca' in partes and len(v := pele.parte(partes['cabeca']['ossos'])):
            alvos['cabeca'] = pele.posar(W, v).mean(1)
        mao, q = np.flatnonzero(np.isin(S.dom, E.descendentes(J['mao_l'])) & pele.usado), n // 2
        for b, alvo in alvos.items():
            if b not in partes or not len(mao):
                continue
            V = leva(E, W, braco, alvo, meio)
            F = S.F[np.isin(S.F, pele.parte(partes[b]['ossos'])).sum(1) >= 2]
            P = pele.posar(V[q:q + 1], np.arange(len(S.p)))[0]
            if len(F := F[vis[q][S.sub[F[:, 0]]]]) and (voltas_exatas(P[mao[::max(1, len(mao) // 80)]], P[F]) > .5).mean() >= .3:
                r[f'mão dentro de {b}'] = f'braco dentro de {b}', S, V
        V, q = W.copy(), np.arange(n)
        eixo = p('mao_l') - p('cotovelo_l')
        gira(E, V, J['cotovelo_l'], q, em_torno(rot_livre(eixo, np.radians(309) * x), p('cotovelo_l')))
        r['antebraço que dá a volta'] = 'giro cotovelo', S, V
        V, q = W.copy(), n // 2
        gira(E, V, J['mao_l'], np.array([q]), mover(np.array([[0, -.3, .15]]) * S.escala))
        solta = norma(np.diff(p('mao_l')[q - 1:q + 2], axis=0)).max() > .1 * S.escala
        r[f'mão que salta um quadro, {"no meio do golpe" if solta else "quase parada"}'] = ('estalo mao', 'tranco mao'), S, V
        # a faixa branca do W: três vértices do peito presos ao osso da mão
        frente = pele.parte(partes['tronco']['ossos']) if 'tronco' in partes else []
        if len(frente):
            v = frente[pele.n[frente][:, 1].argmin()]
            f = S.F[(S.F == v).any(1)][0]
            b, w = S.b.copy(), S.w.copy()
            b[f], w[f] = J['mao_l'], [1, 0, 0, 0]
            T, P = va.Superficie(E, S.p, S.F, S.sub, S.nomes, b, w, S.escala), pele.posar(W[q:q + 1], np.arange(len(S.p)))[0].copy()
            P[f] = (W[q, J['mao_l']] @ E.inv[J['mao_l']] @ np.c_[S.p[f], np.ones(3)].T).T[:, :3]
            F = S.F[vis[q][S.sub[S.F[:, 0]]]]
            if pontos_na_tela(P, F, np.isin(F, f).any(1), .0133 * S.escala) >= 15:
                r['três vértices presos ao osso errado'] = 'malha estica', T, W
    # o peito da sombra: cada metade presa à clavícula do seu lado, e a costura do meio abre quando os braços se afastam
    if (T := partido(S, M := costura_do_meio(S))) and (d := abre(T, W, vis, *M)) > .025 * S.escala:
        r[f'corpo partido no meio, {"mais" if d > .05 * S.escala else "menos"} de 5 cm'] = 'emenda abre', T, W
    if {'coxa_l', 'joelho_l', 'pe_l'} <= J.keys():
        perna = [J[k] for k in ('coxa_l', 'joelho_l', 'pe_l')]
        if len(sola := np.intersect1d(S.grupos['pé'], np.flatnonzero(np.isin(S.dom, E.descendentes(J['pe_l']))))):
            alvo = p('pe_l').copy()
            alvo[:, 2] -= pele.posar(W, sola)[..., 2].min(1) + .12 * S.escala
            V = leva(E, W, perna, alvo, meio)
            if pele.posar(V, sola)[..., 2].min() < -.1 * S.escala:
                r['pé 12 cm enterrado'] = 'pé abaixo do chão', S, V
        V, q = W.copy(), np.arange(n // 2, n // 2 + 6)
        gira(E, V, J['coxa_l'], q, em_torno(rot_livre(p('pe_l')[q] - p('coxa_l')[q], np.full(len(q), np.radians(150))), p('coxa_l')[q]))
        if norma(V[q, J['joelho_l'], :3, 3] - p('joelho_l')[q]).max() > .1 * S.escala:
            r['joelho que vira'] = 'dobra joelho', S, V
    inteiro = np.cbrt(np.abs(np.linalg.det(W[:, :, :3, :3]))).min(0) > .5
    for fila, ponta, subs, casa in S.apendices:                               # a língua que furava o queixo: a cadeia fica na pose de repouso, virada para dentro da peça de onde nasce
        if not inteiro[fila].all() or not vis[:, subs].any(1).all():
            continue
        b, T, cima = casa[0][0], np.concatenate([x[2] for x in casa if x[0] == casa[0][0]]), E.pai[fila[0]]
        P = np.r_[E.bind[fila][:, :3, 3], ponta[None]]
        for alvo in T.mean(1)[::max(1, len(T) // 40)]:
            G = em_torno(giro_entre(P[-1] - P[1], alvo - P[1]), P[1])
            X = (np.r_[P[1:-1], P[-1:]] @ G[:3, :3].T + G[:3, 3])
            x = voltas_exatas(np.concatenate([X[:-1] + (X[1:] - X[:-1]) * t for t in (.25, .5, .75)] + [X[-1:]]), T) > .5
            if x[:-1].any() and not x[-1] and b == cima:                      # entra e sai, pela conta exata
                V, ids = W.copy(), E.descendentes(fila[1])
                q = np.flatnonzero(meio == 1)
                V[q[:, None], ids] = (W[q, cima] @ E.inv[cima] @ G)[:, None] @ E.bind[ids]
                r['apêndice que fura a peça de onde nasce'] = 'apêndice atravessa', S, V
                break
        if 'apêndice que fura a peça de onde nasce' in r:
            break
    solto = next((i for i in np.unique(S.dom[S.grupos['peça']]) if inteiro[i] and vis[:, np.unique(S.sub[S.dom == i])].any(1).all()), None)
    if solto is not None:
        for nome, q, diz in ('peça que pisca', slice(n // 2, n // 2 + 1), 'peça pisca'), ('peça que some', slice(0, n), 'peça some'):
            V = W.copy()
            V[q, solto, :3, :3] *= .01
            r[nome] = diz, S, V
    return r


def um(ch):
    """[(campeão, clipe, defeito, 'DEFEITO' | 'conferir' | 'nada')]"""
    db = banco.abrir(False)
    db.row_factory = sqlite3.Row
    slot = db.execute('SELECT * FROM skins WHERE tem_malha=1 AND chroma=0 AND grafo IS NOT NULL AND skin=0 AND ch=?', (ch,)).fetchone()
    try:
        w, S, pele, clipes, visivel = bv._abrir(db, dict(slot))
    except (*va.FALHAS, TypeError):
        return []
    for h in random.Random(ch).sample(sorted(clipes), len(clipes)):
        if va.categoria([clipes[h]['clipe']]) != 'ataque':
            continue
        T, R, X, _, tem = fm.ler_anm(w.ler(int(h, 16)), S.E.sk)
        if len(T) < 15 or S.E.aditivo(T, tem):
            continue
        W = S.E.fk(T, R, X)
        vis = visivel(clipes[h], len(W))
        mede = lambda S, W: va.medir(S, W, vis) | dict(contato=va._contato(S, pele, W, vis))
        antes, r = mede(S, W), []
        for nome, (diz, T, V) in defeitos(S, pele, W, vis).items():
            seus = [x['defeito'] for x in va.julgar(mede(T, V), antes, 'ataque') if x['chave'] in np.atleast_1d(diz)]
            r.append((ch, clipes[h]['clipe'], nome, 'DEFEITO' if any(seus) else 'conferir' if seus else 'nada'))
        return r
    return []


if __name__ == '__main__':
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('--campeoes', type=int, default=60)
    a.add_argument('--tudo', action='store_true', help='lista também cada caso que passou em branco')
    a = a.parse_args()
    chs = sorted(x['ch'] for x in banco.consultar("SELECT ch FROM campeoes WHERE papel='campeao'"))
    random.Random(11).shuffle(chs)
    L = [x for r in paralelo([(um, ch) for ch in chs[:a.campeoes]], 4, folego=6) for x in r]
    por = collections.defaultdict(collections.Counter)
    for *_, nome, foi in L:
        por[nome][foi] += 1
    print(f'{len({x[0] for x in L})} campeões. Defeito posto de propósito e o que a varredura disse dele:')
    for nome, c in por.items():
        print(f'  {nome:38s} {c.total():3d} casos: ' + ', '.join(f'{100 * c[k] / c.total():.0f}% {k}' for k in ('DEFEITO', 'conferir', 'nada')))
    if a.tudo:
        print(*(x for x in L if x[3] == 'nada'), sep='\n')
