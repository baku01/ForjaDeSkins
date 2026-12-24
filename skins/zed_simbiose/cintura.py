"""Cintura solta: o quadril girava metade do original na corrida rápida e nunca cedia para a frente, com o tronco quase sem rolar.
Amplia o balanço que o clipe já tem (mesma fase), bacia e peito em sentidos opostos. Pé fica onde estava; cabeça acompanha pouco."""
import re
import numpy as np
from comum import P, base
from forja import formatos as fm
from forja.esqueleto import Esqueleto, em_torno, giro_entre, orto, quat, rot, suavizar, unit

# clipe: ((ganho do quadril: giro, rola, cede em graus), (ganho do peito: giro, rola))
GANHO = {'run': ((1.5, 1.5, 3.), (1.5, 2.0)), 'run_fast': ((1.8, 1.9, 5.), (1.7, 1.5)), 'haste': ((2.0, 2.2, 5.), (1.7, 1.5)),
         'run_homeguard': ((2.0, 1.9, 5.), (1.7, 1.6)), 'idle2': ((1.8, 1.6, 0.), (1.1, 1.3)),
         'idle3': ((1.5, 1.5, 3.), (1.4, 1.4)),
         'attack1': ((1., 1.8, 0.), (1., 1.)), 'attack2': ((1., 1.8, 0.), (1., 1.)), 'attack3': ((1., 2.6, 0.), (1., 1.))}
# corrida de perna aberta: (pé, joelho) = quanto da distância ao eixo do corpo sobra. Riot: 9 a 19 cm entre os pés; vinha com 24 a 26 (e o pé desta skin é mais largo)
PASSADA = {'run': (.72, .70), 'run_fast': (.30, .50), 'haste': (.30, .50), 'run_homeguard': (.30, .50)}
SOBE = {'run_fast': 1.3, 'haste': 1.5, 'run_homeguard': 1.6}      # sobe e desce do quadril: a nossa corrida rápida deslizava, com metade do peso da do Zed
PARTE = {'RootUpper': .3, 'Spine1': .5, 'Spine2': .75, 'Spine3': 1.}      # quanto cada vértebra já é peito


def angulos(M):
    g = np.degrees(np.unwrap(np.arctan2(M[:, 1, 0], M[:, 0, 0])))
    return g, np.degrees(np.arcsin(np.clip(M[:, 2, 0], -1, 1)))


def extras(E, W, ganho, sobe=1.):
    """-> graus a somar (quadril giro, rola, cede; peito giro, rola) e metros de altura, por quadro."""
    o = lambda n: orto(W[:, E.id(n)] @ E.inv[E.id(n)])
    (hg, hr, hc), (pg, pr) = ganho
    meio = lambda x: x - (x[:-1].mean() if len(x) > 2 else 0)
    q, p = angulos(o('Root_lower')), angulos(o('Spine3'))
    z = W[:, E.id('Root_lower'), 2, 3]; z = meio(z); dz = z * (sobe - 1); z = z / max(1e-6, np.abs(z).max())
    return np.stack([meio(q[0]) * (hg - 1), meio(q[1]) * (hr - 1), -hc * z, meio(p[0]) * (pg - 1), meio(p[1]) * (pr - 1), dz], 1)


def giro(g, r, c=0.):
    return rot((0, 0, 1), g) @ rot((0, 1, 0), -r) @ rot((1, 0, 0), np.broadcast_to(c, np.shape(g)))


def aplicar(E, W, i, R):
    d = E.descendentes(i)
    W[:, d] = em_torno(R, W[:, i, :3, 3])[:, None] @ W[:, d]


def perna(E, W, lado, alvo, Rpe):
    """Leva o pé de volta ao lugar: joelho acerta o comprimento, coxa acerta a direção, pé recupera a sola. O plano do joelho é o do clipe."""
    h, k, f = (E.id(f'{lado}_{x}') for x in ('Hip', 'KneeUpper', 'Foot'))
    H, K, F = (W[:, i, :3, 3].copy() for i in (h, k, f))
    a, b = np.linalg.norm(K - H, axis=1), np.linalg.norm(F - K, axis=1)
    d = np.clip(np.linalg.norm(alvo - H, axis=1), np.abs(a - b) * 1.05, (a + b) * .999)
    u, v = unit(H - K), unit(F - K)
    atual = np.arccos(np.clip((u * v).sum(1), -1, 1)); quer = np.arccos(np.clip((a * a + b * b - d * d) / (2 * a * b), -1, 1))
    eixo = np.cross(u, v)
    aplicar(E, W, k, np.stack([rot(unit(e), np.degrees(q)) for e, q in zip(eixo, quer - atual)]))
    aplicar(E, W, h, giro_entre(W[:, f, :3, 3] - H, alvo - H))
    aplicar(E, W, f, Rpe @ np.swapaxes(orto(W[:, f]), -1, -2))
    return np.linalg.norm(W[:, f, :3, 3] - alvo, axis=1).max()


def joelho_dentro(E, W, lado, alvo_x, Rpe, ciclo):
    """Gira a perna em torno da reta quadril-pé (o pé não sai do lugar) até o joelho chegar perto de alvo_x."""
    h, k, f = (E.id(f'{lado}_{x}') for x in ('Hip', 'KneeUpper', 'Foot'))
    H, F = W[:, h, :3, 3], W[:, f, :3, 3]; ax = unit(F - H); r = W[:, k, :3, 3] - H
    g = np.arange(-50, 51, 2.)
    X = np.stack([H[:, 0] + (rot(ax, np.full(len(W), a)) @ r[..., None])[:, 0, 0] for a in g], 1)
    esc = g[(np.abs(X - alvo_x[:, None]) + .0006 * np.abs(g)).argmin(1)]
    aplicar(E, W, h, rot(ax, suavizar(esc, 1.2, ciclo)))
    aplicar(E, W, f, Rpe @ np.swapaxes(orto(W[:, f]), -1, -2))


def soltar(E, W, x, passada=None, u=None, ciclo=False):
    W = W.copy(); pe = {l: (W[:, E.id(f'{l}_Foot'), :3, 3].copy(), orto(W[:, E.id(f'{l}_Foot')])) for l in 'LR'}
    q, p = x[:, :3], np.c_[x[:, 3:5], np.zeros(len(x))]
    if x.shape[1] > 5: W[:, sorted(set(E.descendentes(E.id('Root_lower'))) | set(E.descendentes(E.id('RootUpper')))), 2, 3] += x[:, 5:]
    aplicar(E, W, E.id('Root_lower'), giro(*q.T))
    antes = np.tile(np.eye(3), (len(W), 1, 1))
    for n, f in PARTE.items():
        D = giro(*(q * (1 - f) * [1, 1, .5] + p * f).T)
        aplicar(E, W, E.id(n), D @ np.swapaxes(antes, -1, -2)); antes = D
    aplicar(E, W, E.id('Neck'), giro(*(p * .15).T) @ np.swapaxes(antes, -1, -2))
    if passada:
        for l in 'LR': pe[l][0][:, 0] *= 1 - (1 - passada[0]) * u
        joelho = {l: W[:, E.id(f'{l}_KneeUpper'), 0, 3] * (1 - (1 - passada[1]) * u) for l in 'LR'}
    erro = max(perna(E, W, l, *pe[l]) for l in 'LR')
    if passada:
        for l in 'LR': joelho_dentro(E, W, l, joelho[l], pe[l][1], ciclo)
    return W, erro


def entre(A, B, k):
    """Da orientação A até k da B, pelo caminho curto."""
    D = np.swapaxes(A, -1, -2) @ B; k = np.broadcast_to(k, len(A))
    q = quat(D); q = q * np.where(q[:, 3:] < 0, -1, 1)
    eixo = q[:, :3] / np.maximum(1e-9, np.linalg.norm(q[:, :3], axis=1, keepdims=True))
    return A @ np.stack([rot(e, a) for e, a in zip(eixo, np.degrees(2 * np.arccos(np.clip(q[:, 3], -1, 1))) * k)])


# E: quanto do Zed original entra em (quadril, pernas, altura e lugar do quadril, torção do peito, cabeça que volta a olhar para a frente)
DO_ZED = (1., 1., 1., .72, .45)
AFASTA = 24.                                                             # graus que o braço erguido abre para não encostar no rosto quando a foice recolhe
PERNA = ('Hip', 'KneeUpper', 'KneeLower', 'Foot', 'Toe')


def segurar(nome, n):
    """Relógio da aterrissagem: o Zed fica agachado até uns 600 ms, o nosso já estava em pé em 467. Segura o agachamento e recupera depois; início, fim e duração iguais."""
    t = np.arange(n, dtype=float)
    return np.interp(t, [0, 8, 14, 23, n - 1], [0, 8, 10.5, 17, n - 1]) if nome.endswith('spell3_toidle') and n > 30 else t


def no_tempo(X, tau, quat_=False):
    i = np.minimum(tau.astype(int), len(X) - 2); f = (tau - i)[:, None, None]; a, b = X[i], X[i + 1]
    if quat_: b = b * np.where((a * b).sum(-1, keepdims=True) < 0, -1, 1)
    r = a * (1 - f) + b * f
    return r / np.linalg.norm(r, axis=-1, keepdims=True) if quat_ else r


def giro_do_E(E, modelo, nome, W):
    """No E o Zed cruza as pernas, torce o peito à frente do quadril e cai de pernas esticadas, juntas, para só depois agachar.
    O nosso girava em bloco, de pernas abertas, e caía já sentado. Traz isso do clipe original; braço, foice e tentáculo seguem o peito."""
    W0, W, n = W, W.copy(), len(W); sai = 'spell3_to' in nome
    fonte = 'zed_skin13_spell3_toidle' if sai else nome                  # as três saídas começam na mesma queda
    dono = modelo if fonte in P.anims(modelo) else 'principal'

    Z = Esqueleto(P.orig(P.rel(dono, 'skl'))); A = Z.fk(*fm.ler_anm(P.orig(P.anims(dono)[fonte]), Z.sk)[:3])
    A = A[np.minimum(np.arange(n), len(A) - 1)]
    zed = lambda x: orto(A[:, Z.id(x)] @ Z.inv[Z.id(x)]); nos = lambda x: orto(W[:, E.id(x)] @ E.inv[E.id(x)])
    t = np.arange(n); s = lambda y: (lambda y: y * y * (3 - 2 * y))(np.clip(y, 0, 1))
    relogio = segurar(nome, n)
    a, b = (8, 17) if 'toidle' in nome else (6, 13)
    u = 1 - s((relogio - a) / (b - a)) if sai else np.ones(n)                  # pisou e amorteceu: volta à pose da skin
    kq, kp, kz, kt = (k * u for k in DO_ZED[:4])

    Oz, On = zed('Root_lower'), nos('Root_lower')
    torcao = lambda q, p: (lambda g: (g + 180) % 360 - 180)(np.degrees(np.arctan2(p[:, 1, 0], p[:, 0, 0]) - np.arctan2(q[:, 1, 0], q[:, 0, 0])))
    gira = torcao(Oz, zed('Spine3')) - torcao(On, nos('Spine3'))
    nosso = np.ones(n) if sai else s((t - 8) / 7)                       # rumo e lugar no chão: do Zed no giro, da skin nas saídas; o fim do giro já chega na skin e a emenda não abre
    d = np.degrees(np.arctan2(On[:, 1, 0], On[:, 0, 0]) - np.arctan2(Oz[:, 1, 0], Oz[:, 0, 0])); Oz = rot((0, 0, 1), ((d + 180) % 360 - 180) * nosso) @ Oz
    rel = {(l, o): (np.swapaxes(On, 1, 2) @ nos(f'{l}_{o}'), np.swapaxes(zed('Root_lower'), 1, 2) @ zed(f'{l}_{o}')) for l in 'LR' for o in PERNA if f'{l}_{o}' in E.nomes and f'{l}_{o}' in Z.nomes}
    pe = [f'{l}_{o}' for l in 'LR' for o in ('Foot', 'Toe')]
    sola = lambda X, S: np.min([X[:, S.id(x), 2, 3] for x in pe], 0)
    chao = sola(W, E) * (1 - u) + sola(A, Z) * u + (0 if sai else .05 * (1 - s((t - 3) / 3)))      # garra do pé é maior que a bota: no apoio do giro afundava

    muda = (A[:, Z.id('Root_lower'), :3, 3] - W[:, E.id('Root_lower'), :3, 3]) * kz[:, None]
    muda[:, :2] *= 1 - nosso[:, None]
    tudo = sorted(set(E.descendentes(E.id('Root_lower'))) | set(E.descendentes(E.id('RootUpper'))))
    Q = entre(On, Oz, kq)
    aplicar(E, W, E.id('Root_lower'), Q @ np.swapaxes(On, 1, 2))
    for (l, o), (skin, dele) in rel.items():
        aplicar(E, W, E.id(f'{l}_{o}'), Q @ entre(skin, dele, kp) @ np.swapaxes(nos(f'{l}_{o}'), 1, 2))
    falta = chao - sola(W, E) - muda[:, 2]                              # a perna do Zed estica no ar, a nossa não: o quadril cai como o dele e o pé só manda quando encosta
    muda[:, 2] += np.where((falta > 0) | ((chao < .05) & (falta > -.12)), falta, 0)
    for k in range(3): W[:, tudo, k, 3] += muda[:, k, None]
    antes = np.zeros(n); g = gira * kt; erro = 0.
    for x, f in PARTE.items():
        aplicar(E, W, E.id(x), rot((0, 0, 1), g * f - antes)); antes = g * f
    for x, f in (('Neck', .5), ('Head', .5)): aplicar(E, W, E.id(x), rot((0, 0, 1), -g * DO_ZED[4] * f))
    ab = 1 - s((t - 1) / 3) if sai else s((t - 4) / 3)
    o, c, h = (W[:, E.id(x), :3, 3] for x in ('L_Shoulder', 'L_Elbow', 'Head'))
    fora = (c - h) * [1, 1, 0]
    aplicar(E, W, E.id('L_Shoulder'), giro_entre(unit(c - o), unit(unit(c - o) + np.tan(np.radians(AFASTA * ab))[:, None] * unit(fora))))
    if sai:                                                             # caiu no quadro 5: o pé fica plantado e sai com passo, um de cada vez, até a pose da skin
        for l, (a, b) in (dict(R=(9, 13), L=(13, 17)) if 'toidle' in nome else dict(R=(7, 11), L=(8, 12))).items():
            f = E.id(f'{l}_Foot'); w = s((relogio - a) / (b - a)); R0, R1 = orto(W[:, f]), orto(W0[:, f])
            c, fim = W[5, f, :3, 3], W0[:, f, :3, 3]; longe = np.linalg.norm(fim - c, axis=1)
            alvo = c + (fim - c) * w[:, None]; alvo[:, 2] += 4 * w * (1 - w) * np.minimum(.12, .35 * longe)
            R = entre(np.repeat(R0[5:6], n, 0), R1, w); alvo[:5], R[:5] = W[:5, f, :3, 3], R0[:5]
            d = E.id(f'{l}_Toe'); dedo = lambda X: np.swapaxes(orto(X[:, f]), 1, 2) @ orto(X[:, d]); D0, D1 = dedo(W), dedo(W0)
            D = entre(np.repeat(D0[8:9], n, 0), D1, w); D[:9] = np.where((w[:9] > 0)[:, None, None], D[:9], D0[:9])      # os dedos também ficam: giravam com o pé parado e a garra entrava 9 cm no chão
            erro = max(erro, perna(E, W, l, alvo, R))
            aplicar(E, W, d, orto(W[:, f]) @ D @ np.swapaxes(orto(W[:, d]), 1, 2))
    return W, erro


def do_clipe(E, modelo, nome, W, u, laco):
    """Graus extras do clipe: próprios, ou os do laço em que a transição entra, na fase do encontro."""
    c = nome.split('skin13_')[1].replace('_sh', '')
    if c in GANHO:
        x = extras(E, W, GANHO[c], SOBE.get(c, 1.))
        if np.abs(W[0] - W[-1]).max() > 1e-3:                           # golpe: entra e sai na pose de antes, para a troca de clipe continuar igual
            n = len(W); s = lambda y: (lambda t: t * t * (3 - 2 * t))(np.clip(y, 0, 1))
            x = x * (s(np.arange(n) / 4) * s((n - 1 - np.arange(n)) / 14))[:, None]
        return x
    if u is None or laco not in GANHO: return None
    A = E.fk(*fm.ler_anm(base(P.anims(modelo)[f'zed_skin13_{laco}']), E.sk)[:3])
    j = [E.id(n) for n in ('L_Foot', 'R_Foot', 'L_Hand', 'R_Hand', 'Spine3', 'L_KneeUpper', 'R_KneeUpper')]
    q = int(np.linalg.norm(A[:, j][..., :3, 3] - W[-1 if u[-1] > .5 else 0][j][:, :3, 3], axis=-1).mean(1).argmin())
    return extras(E, A, GANHO[laco], SOBE.get(laco, 1.))[q] * u[:, None]
