"""Princípios que faltavam, medidos contra o clipe do próprio Zed (trabalho/m/doze.py):
acompanhamento e sobreposição (cada parte assenta no seu tempo), peso (o quadril comprime e volta), antecipação e pose segurada
(relógio do golpe, com o quadro do dano parado) e a base do Zed (quadril e pernas) onde a nossa mexia metade.
Nada aqui muda número de quadros, eventos ou escala dos ossos de arma."""
import re
import numpy as np
from comum import P, base
from forja import formatos as fm
from forja.esqueleto import Esqueleto, giro_entre, orto, rot, unit
from cintura import aplicar, entre, no_tempo, perna, soltar, PERNA

suave = lambda y: (lambda t: t * t * (3 - 2 * t))(np.clip(y, 0, 1))
curto = lambda nome: nome.split('skin13_')[1].replace('_sh', '')

# clipe: quanto do quadril e das pernas do Zed entra (rotação do quadril, pernas, altura)
BASE = [(r'spell1(_0|_90|_-90|_180|_-180)?$', (.7, .75, .75)), (r'spell1_to(idle|run)$', (.7, .75, .75))]
DANO = [(r'attack[1-4]$|attackpass(ive)?\d?$', 8), (r'spell1(_0|_90|_-90|_180|_-180)?$', 8), (r'spell2_cast(_move)?$', 3)]
SEGURA = {'attack4': ((4, 1.7), (12, 2.4), (18, 17)), 'attackpass2': ((4, 2.5), (10, 5), (17, 17))}      # quadros depois do dano: (no jogo, no clipe). No ataque 4 a garra subia e tapava o rosto por 8 quadros
# (atraso em quadros, amortecimento) por parte, da raiz à ponta. Amortecimento < 1 passa do ponto e volta
GOLPE = {'Spine2': (.7, .6), 'Spine3': (.7, .6), 'Neck': (.8, .6), 'Head': (.9, .55)} | {f'{l}_{o}': v for l in 'LR' for o, v in (('Shoulder', (.9, .55)), ('Elbow', (1.1, .5)), ('Hand', (1.3, .5)))}
QUEDA = {'Spine1': (.6, .6), 'Spine2': (.7, .55), 'Spine3': (.8, .5), 'Neck': (.8, .5), 'Head': (.9, .5)} | {f'{l}_{o}': v for l in 'LR' for o, v in (('Shoulder', (1.1, .5)), ('Elbow', (1.2, .5)), ('Hand', (1.2, .5)))}


def achar(lista, nome):
    return next((v for r, v in lista if re.match(r, curto(nome))), None)


def vetor(R):
    """Rotação -> eixo vezes ângulo (radianos)."""
    a = np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1))
    if a < 1e-6: return np.zeros(3)
    return a / (2 * np.sin(min(a, np.pi - 1e-4))) * np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])


def matriz(v):
    a = np.linalg.norm(v)
    return rot(v / a, np.degrees(a)) if a > 1e-9 else np.eye(3)


def mola(alvo, q0, atraso, amort, sub=8):
    """Orientação que persegue `alvo` a partir do quadro q0, já com a velocidade que tinha: se o alvo freia de repente, ela passa e assenta."""
    w = 2 * amort / atraso; k, c = w * w, 2 * amort * w; h = 1 / sub
    X = alvo.copy(); q = alvo[q0].copy(); v = vetor(alvo[q0] @ alvo[max(0, q0 - 1)].T)
    for t in range(q0, len(alvo) - 1):
        passo = vetor(alvo[t + 1] @ alvo[t].T)
        for s in range(sub):
            a = matriz(passo * (s + 1) * h) @ alvo[t]
            v = v + (k * vetor(a @ q.T) - c * v) * h; q = matriz(v * h) @ q
        X[t + 1] = q
    return X


def acompanhar(E, W, partes, q0, fim=5):
    """Sobreposição: cada osso, em relação ao pai, chega um pouco depois e assenta. Último quadro igual ao do clipe."""
    W0, W, n = W, W.copy(), len(W); t = np.arange(n); peso = suave((n - 1 - t) / fim) * suave((t - q0 + 1) / 2)
    for x, (atraso, amort) in partes.items():
        i = E.id(x); p = E.pai[i]
        L = np.swapaxes(orto(W0[:, p]), 1, 2) @ orto(W0[:, i])
        N = entre(L, mola(L, q0, atraso, amort), peso)
        aplicar(E, W, i, orto(W[:, p]) @ N @ np.swapaxes(orto(W[:, i]), 1, 2))
    return W


def tentaculos(E, W, q0, ganho=5., teto=26., fim=6):
    """O tranco do peito desce pelo tentáculo: cada junta cede depois da anterior, passa do ponto e volta."""
    W, n = W.copy(), len(W); t = np.arange(n); z = W[:, E.id('Spine3'), 2, 3] * 100
    a = np.r_[0, np.diff(z, 2), 0]; a[:max(1, q0)] = 0
    x = v = 0.; y = np.zeros(n); w, am = .62, .28
    for i in range(1, n):
        for _ in range(8):
            v += (-w * w * x - 2 * am * w * v + ganho * w * a[i] * .1) / 8; x += v / 8
        y[i] = x
    y = teto * np.tanh(y / teto) * suave((n - 1 - t) / fim)
    for s in ('AE', 'AD', 'BE', 'BD'):
        for k, g in ((2, .45), (3, .6), (4, .7), (5, .8)):
            i, j = E.id(f'Tent_{s}_{k}'), E.id(f'Tent_{s}_{k + 1}'); d = unit(W[:, j, :3, 3] - W[:, i, :3, 3])
            eixo = np.cross(d, [0, 0, -1.]); f = np.linalg.norm(eixo, axis=1, keepdims=True)
            ang = np.interp(t - .8 * (k - 2), t, y) * g * np.minimum(1, f[:, 0] / .4)
            aplicar(E, W, i, np.stack([rot(e, b) for e, b in zip(eixo / np.maximum(f, 1e-6), ang)]))
    return W


def comprimir(E, W, dz, solta=0.):
    """Sobe ou desce o corpo com os pés no lugar: o joelho absorve."""
    W = W.copy(); pe = {l: (W[:, E.id(f'{l}_Foot'), :3, 3].copy(), orto(W[:, E.id(f'{l}_Foot')])) for l in 'LR'}
    tudo = sorted(set(E.descendentes(E.id('Root_lower'))) | set(E.descendentes(E.id('RootUpper'))))
    W[:, tudo, 2, 3] += dz[:, None]
    return W, max(perna(E, W, l, *pe[l]) for l in 'LR')


def acima_do_chao(E, W, folga=.02):
    """Tentáculo que o tranco enfiou no chão: levanta da junta 2 à 5 só o que falta, com entrada e saída suaves."""
    W = W.copy(); n = len(W); t = np.arange(n)
    for s in ('AE', 'AD', 'BE', 'BD'):
        for _ in range(4):
            j = [E.id(f'Tent_{s}_{k}') for k in (2, 3, 4, 5, 6)]; p = W[:, j][:, :, :3, 3]; falta = folga - p[:, 2:, 2].min(1)
            if falta.max() <= .005: break
            alcance = np.linalg.norm(p[:, -1, :2] - p[:, 0, :2], axis=1) + .25
            g = np.degrees(np.clip(falta, 0, None) / alcance) * .45
            g = np.max([np.roll(np.pad(g, 4), d)[4:-4] * k for d, k in ((0, 1), (1, .8), (-1, .8), (2, .45), (-2, .45), (3, .15), (-3, .15))], 0)
            for i, prox in zip(j[:-1], j[1:]):
                d = unit(W[:, prox, :3, 3] - W[:, i, :3, 3]); eixo = np.cross(d, [0, 0, 1.]); f = np.linalg.norm(eixo, axis=1, keepdims=True)
                aplicar(E, W, i, np.stack([rot(e, b) for e, b in zip(eixo / np.maximum(f, 1e-6), g * np.minimum(1, f[:, 0] / .4))]))
    return W


def armar(E, W, nome, gira=(12., 22.), desce=.08):
    """Antecipação: o corpo enrola ao contrário do golpe e agacha; o quadril solta primeiro, o peito depois, e no quadro do dano tudo está no lugar."""
    q = achar(DANO, nome); n = len(W); t = np.arange(n)
    if q is None or q < 6: return W, 0.
    g = np.degrees(np.unwrap(np.arctan2(*(orto(W[:, E.id('Spine3')] @ E.inv[E.id('Spine3')])[:, k, 0] for k in (1, 0)))))
    s = -np.sign(g[min(q + 2, n - 1)] - g[q - 3]) or 1.
    curva = lambda pico, fim: suave(t / pico) * (1 - suave((t - pico) / (fim - pico)))
    quadril, peito = curva(q - 3.2, q - .8), curva(q - 2.4, q)
    x = np.stack([s * gira[0] * quadril, 0 * t, -4 * quadril, s * gira[1] * peito, 0 * t], 1)
    W, a = soltar(E, W, x); W, b = comprimir(E, W, -desce * quadril)
    return W, max(a, b)


def defasar(E, W, partes):
    """Laço: cada parte repete o mesmo gesto um pouco depois da anterior, em vez de o corpo ir em bloco. `partes`: osso -> quadros."""
    W0, W, n = W, W.copy(), len(W) - 1; t = np.arange(n + 1)
    for x, d in partes.items():
        i, p = E.id(x), E.pai[E.id(x)]; L = np.swapaxes(orto(W0[:, p]), 1, 2) @ orto(W0[:, i])
        f = (t - d) % n; a = f.astype(int); N = entre(L[a], L[(a + 1) % n], f - a)
        aplicar(E, W, i, orto(W[:, p]) @ N @ np.swapaxes(orto(W[:, i]), 1, 2))
    return W


def laco(E, W, nome):
    """Atraso em cadeia dos laços parados, em fração do ciclo."""
    k = {'idle1': .05, 'idle2': .03, 'channel': .05}.get(curto(nome))
    if not k: return None
    d = k * (len(W) - 1)
    return defasar(E, W, {'Spine2': d * .5, 'Spine3': d * .6, 'Neck': d * .7, 'Head': d * .8} | {f'{l}_{o}': d * v * (1. if l == 'L' else 1.35) for l in 'LR' for o, v in (('Shoulder', 1.), ('Elbow', 1.2), ('Hand', 1.3))})


def rebote(n, q0, fundo, volta, meio=7.):
    """Curva do quadril depois do contato: afunda `fundo` em 1,5 quadro, sobe `volta` acima da pose, assenta."""
    t = np.arange(n) - q0
    return np.interp(t, [0, 1.6, meio * .8, meio * 1.45, meio * 2.1], [0, -fundo, volta, -volta * .3, 0]) if n > 4 else np.zeros(n)


def base_do_zed(E, modelo, nome, W, k):
    """Quadril, pernas e altura do Zed por baixo do tronco da skin. O peito guarda para onde aponta; o pé pisa na altura do pé dele."""
    dono = modelo if nome in P.anims(modelo) else 'principal'
    Z = Esqueleto(P.orig(P.rel(dono, 'skl'))); A = Z.fk(*fm.ler_anm(P.orig(P.anims(dono)[nome]), Z.sk)[:3]); n = len(W)
    A = A[np.round(np.linspace(0, len(A) - 1, n)).astype(int)] if len(A) != n else A
    W = W.copy(); zed = lambda x: orto(A[:, Z.id(x)] @ Z.inv[Z.id(x)]); nos = lambda x: orto(W[:, E.id(x)] @ E.inv[E.id(x)])
    fica = np.ones(n)                                                    # as saídas do Q caem do salto como ele e terminam na pose da skin
    if curto(nome) == 'spell1_toidle': fica = 1 - suave((np.arange(n) - n + 13) / 12)
    if curto(nome) == 'spell1_torun': fica = 1 - suave((np.arange(n) - 5) / 9)
    kq, kp, kz = (x * fica for x in k); On, Oz = nos('Root_lower'), zed('Root_lower'); rumo = lambda M: np.degrees(np.arctan2(M[:, 1, 0], M[:, 0, 0]))
    Oz = rot((0, 0, 1), .8 * ((rumo(On) - rumo(Oz) + 180) % 360 - 180)) @ Oz                      # o rumo fica quase o da skin: com o dele a cintura torcia 126°
    peito = {x: nos(x) for x in ('RootUpper', 'Spine1', 'Spine2', 'Spine3')}
    rel = {(l, o): (np.swapaxes(On, 1, 2) @ nos(f'{l}_{o}'), np.swapaxes(Oz, 1, 2) @ zed(f'{l}_{o}')) for l in 'LR' for o in PERNA if f'{l}_{o}' in E.nomes and f'{l}_{o}' in Z.nomes}
    pe = [f'{l}_{o}' for l in 'LR' for o in ('Foot', 'Toe')]; sola = lambda X, S: np.min([X[:, S.id(x), 2, 3] for x in pe], 0)
    chao = sola(W, E) * (1 - kp) + sola(A, Z) * kp
    lado = (A[:, Z.id('Root_lower'), :2, 3] - W[:, E.id('Root_lower'), :2, 3]) * kz[:, None]
    tudo = sorted(set(E.descendentes(E.id('Root_lower'))) | set(E.descendentes(E.id('RootUpper'))))
    Q = entre(On, Oz, kq); aplicar(E, W, E.id('Root_lower'), Q @ np.swapaxes(On, 1, 2))
    for (l, o), (skin, dele) in rel.items(): aplicar(E, W, E.id(f'{l}_{o}'), Q @ entre(skin, dele, kp) @ np.swapaxes(nos(f'{l}_{o}'), 1, 2))
    for x, c in (('RootUpper', .5), ('Spine1', .75), ('Spine2', .9), ('Spine3', 1.)): aplicar(E, W, E.id(x), entre(nos(x), peito[x], c) @ np.swapaxes(nos(x), 1, 2))
    W[:, tudo, 2, 3] += (chao - sola(W, E))[:, None]
    for j in (0, 1): W[:, tudo, j, 3] += lado[:, j, None]
    return W


def relogio(E, W, nome):
    """Golpe: segura a armação, estala, e deixa a pose do golpe ser lida antes de recolher. Quadro do dano, início e fim no lugar."""
    n = len(W); t = np.arange(n, dtype=float); q = achar(DANO, nome)
    if q is None or n < q + 12 or q < 6: return t
    v = np.max([np.r_[0, np.linalg.norm(np.diff(W[:, E.id(x), :3, 3], axis=0), axis=1)] for x in ('L_Hand', 'R_Hand')], 0)
    a = 2 + int(v[2:q - 1].argmin())
    depois = SEGURA.get(curto(nome), ((5, 2.8), (18, 18)))
    return np.interp(t, [0, a, min(a + 1.8, q - 1.6), q] + [q + x for x, _ in depois] + [n - 1], [0, a, a + 1.1, q] + [q + y for _, y in depois] + [n - 1])


def queda(E, W, nome):
    """Pisou: joelho comprime, o peito desce depois do quadril, a cabeça depois do peito, os braços e os tentáculos por último; tudo volta e assenta."""
    idle = 'toidle' in nome; n = len(W); t = np.arange(n)
    Z = Esqueleto(P.orig(P.rel('principal', 'skl'))); A = Z.fk(*fm.ler_anm(P.orig(P.anims('principal')['zed_skin13_spell3_' + ('toidle' if idle else 'torun')]), Z.sk)[:3])
    dele = A[np.minimum(t, len(A) - 1), Z.id('Root_lower'), 2, 3]; ate = 25 if idle else 21
    baixo = np.clip(.6 * (dele - W[:, E.id('Root_lower'), 2, 3]), -.24, 0) * suave((t - 6) / 3) * suave((min(ate, n - 1) - t) / 8)      # o Zed sai de baixo; o nosso já estava em pé no quadro 11
    W, erro = comprimir(E, W, rebote(n, 5, .07, .035, 7. if idle else 5.) + baixo)
    W = acompanhar(E, W, QUEDA, 3)
    return acima_do_chao(E, tentaculos(E, W, 4)), erro


def no_ar(E, W):
    """E depois do giro: 7 quadros com a pose parada no ar. O braço passa do ponto e assenta, e uma onda desce por cada tentáculo, em fases diferentes. O último quadro é o mesmo: a queda emenda."""
    n = len(W); t = np.arange(n); W = acompanhar(E, W, {k: v for k, v in GOLPE.items() if not re.search('Elbow|Hand', k)}, 5, 4).copy(); w = suave((t - 5) / 3) * suave((n - 1 - t) / 4)
    for f, s in enumerate(('AE', 'AD', 'BE', 'BD')):
        for k in (2, 3, 4, 5):
            i = E.id(f'Tent_{s}_{k}'); d = unit(W[:, E.id(f'Tent_{s}_{k + 1}'), :3, 3] - W[:, i, :3, 3])
            eixo = np.cross(d, [0, 0, 1.]); eixo = np.where(np.linalg.norm(eixo, axis=1, keepdims=True) < .2, np.cross(d, [1., 0, 0]), eixo)
            g = (6 + 3.5 * k) * np.sin(2 * np.pi * (t - 5) / 9.5 - .85 * (k - 2) + 1.4 * f) * w * (1 if s[0] == 'A' else .7)
            aplicar(E, W, i, np.stack([rot(e, a) for e, a in zip(unit(eixo), g)]))
    return acima_do_chao(E, W)


def queda_do_Q(E, W):
    """O Q cai do salto: a mesma cadeia da queda do E, mais leve."""
    return acima_do_chao(E, tentaculos(E, acompanhar(E, W, QUEDA, 0), 1, 3.5, 16.))


def arranque(E, modelo, nome, W, altura=.45, torce=.4):
    """Do golpe para a corrida o Zed agacha, empurra o chão e estoura; o nosso saía reto. Traz parte da curva de altura e da torção dele; pontas do clipe intactas."""
    if not re.search(r'attack\w*_to_run(fast)?$|homeguard_trans_to_run(_fast)?$', curto(nome)): return None
    dono = modelo if nome in P.anims(modelo) else 'principal'; n = len(W); t = np.arange(n)
    Z = Esqueleto(P.orig(P.rel(dono, 'skl'))); A = Z.fk(*fm.ler_anm(P.orig(P.anims(dono)[nome]), Z.sk)[:3]); A = A[np.minimum(t, len(A) - 1)]
    w = suave(t / 3) * suave((min(18, n - 1) - t) / 6)
    def curva(X, S):
        g = lambda x: (lambda M: np.arctan2(M[:, 1, 0], M[:, 0, 0]))(orto(X[:, S.id(x)] @ S.inv[S.id(x)]))
        z = X[:, S.id('Root_lower'), 2, 3]; r = np.degrees(np.unwrap(g('Spine3') - g('Root_lower')))
        return z - np.median(z[-8:]), r - np.median(r[-8:])
    (za, ra), (zn, rn) = curva(A, Z), curva(W, E)
    dz, dr = np.clip(altura * (za - zn), -.16, .09) * w, np.clip(torce * (ra - rn), -28, 28) * w
    W, a = soltar(E, W, np.stack([-.35 * dr, 0 * t, 0 * t, .65 * dr, 0 * t], 1)); W, b = comprimir(E, W, dz)
    return W, max(a, b), dz, dr


def golpe(E, W, nome):
    q = achar(DANO, nome); W, erro = armar(E, W, nome)
    partes = {o: v for o, v in GOLPE.items() if not re.search('attack[23]$', nome) or o[2:] not in ('Elbow', 'Hand')}      # nos ataques 2 e 3 o atraso do punho deixava a garra para trás (q9): de perfil, junto do pé
    return tentaculos(E, acompanhar(E, W, partes, q), q, 3.5, 16.), erro
