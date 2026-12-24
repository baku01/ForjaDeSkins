"""Simbionte é elástico: o que acelera estica e afina, o que para achata e engrossa, e depois treme até o repouso. Volume conservado.
O esticão do próprio Zed (golpe, queda, salto) entra por baixo, membro por membro.
Comprimento = afastar a junta do pai (como a Riot faz); grossura = escala igual nos três eixos, desfeita no filho, para nada ficar torto entre os quadros.
Rosto, mãos, pés e lâminas guardam o tamanho. A força vem do movimento do próprio clipe: parado quase não aparece, no golpe e na queda aparece."""
import re
import numpy as np
from comum import P
from forja import deforma, formatos as fm
from forja.esqueleto import Esqueleto

LADOS = ('AE', 'AD', 'BE', 'BD')
PARADO = r'dance|joke|recall|respawn|death|laugh|spinning'                 # emote e cena: a mão encosta no corpo, o braço não estica


def mola(f, w, am, ciclo, sub=8):
    """Resposta elástica ao pedido `f` por quadro: chega, passa do ponto, assenta."""
    n = len(f); voltas = 3 if ciclo else 1; g = np.concatenate([f[:-1]] * voltas + [f[-1:]]) if ciclo else f
    y, x, v = np.zeros(len(g)), 0., 0.
    for i in range(1, len(g)):
        for s in range(sub):
            a = g[i - 1] + (g[i] - g[i - 1]) * (s + 1) / sub; v += (w * w * (a - x) - 2 * am * w * v) / sub; x += v / sub
        y[i] = x
    return y[-n:]


def pontas(n, ciclo):
    s = lambda y: (lambda t: t * t * (3 - 2 * t))(np.clip(y, 0, 1)); t = np.arange(n)
    return np.ones(n) if ciclo else s(t / 2) * s((n - 1 - t) / 4)


def rapidez(p, ciclo):
    v = np.linalg.norm(np.diff(p, axis=0), axis=1) * 100
    return np.r_[v[-1] if ciclo else v[0], v]


DO_ZED = .85                                                              # quanto do esticão do Zed (tronco 1,58 no golpe; perna 1,34 na queda do E) entra
ENROLADO = r'skin13_(dance|laugh|recall_winddown)(_sh)?$'      # tentáculo enrolado rente ao corpo: esticar só o enfia mais fundo. O tronco continua elástico
PROPRIO = r'idle|channel|dance|joke|recall|respawn|death|laugh|spinning|leadin|strike'      # gesto ou tempo diferente do dele: só o elástico


def do_zed(modelo, nome, n):
    """{membro: fator por quadro} do clipe do Zed. Postura comprida o clipe inteiro não é esticão: desconta a mediana."""
    if re.search(PROPRIO, nome.split('skin13_')[1].replace('spell3_toidle', '').replace('spell1_toidle', '').replace('haste_toidle', '')): return {}
    fonte = 'zed_skin13_spell3_toidle' if 'spell3_to' in nome else nome; dono = modelo if fonte in P.anims(modelo) else 'principal'
    if fonte not in P.anims(dono) or not P.orig(P.anims(dono)[fonte]).exists(): return {}
    Z = Esqueleto(P.orig(P.rel(dono, 'skl'))); k = deforma.medir(Z, Z.fk(*fm.ler_anm(P.orig(P.anims(dono)[fonte]), Z.sk)[:3])) or {}
    r = {}
    for m, x in k.items():
        x = x[np.minimum(np.arange(n), len(x) - 1)]; x = 1 + np.clip((x - np.median(x) if np.median(x) > 1.03 else x - 1), 0, .6) * DO_ZED
        if 'spell3_to' in nome: x[12:] = 1.
        r[m] = x
    return r


def aplicar(E, modelo, nome, T, R, S, W, laminas, ciclo):
    """-> T, S novos e o resumo. W = pose final antes do elástico."""
    T, S0, S, n = T.copy(), S.copy(), S.copy(), len(T); w = pontas(n, ciclo); p = lambda x: W[:, E.id(x), :3, 3]; nota = {}
    grossura = np.ones((n, len(E)))

    def gomo(i, fator, grossa=True):
        """Osso i mais longe do pai em `fator`; o pai afina na raiz quadrada."""
        T[:, i] *= fator[:, None]
        if grossa: grossura[:, E.pai[i]] = 1 / np.sqrt(fator)

    E3 = 'spell3' in nome; dele = do_zed(modelo, nome, n); nosso = deforma.medir(E, W); um = np.ones(n)
    falta = lambda m: np.maximum(1, dele.get(m, um) / np.maximum(1, nosso[m]))
    for t in LADOS:
        r = p(f'Tent_{t}_6') - p('Spine3'); alvo = (.24 if E3 else .34) * np.tanh(rapidez(r, ciclo) / 55)
        e = np.clip(mola(alvo, 1.05, .32, ciclo), -.16, .36) * w * (0 if re.search(ENROLADO, nome) else 1)
        for tenta in range(5):                                             # esticar para baixo não pode furar o chão
            y = [1 + np.interp(np.arange(n) - .35 * (k - 2), np.arange(n), e) * g for k, g in ((2, .35), (3, .7), (4, .95), (5, 1.05), (6, 1.))]
            q = p(f'Tent_{t}_1').copy(); fundo = np.full(n, 9.)
            for k, f in zip((2, 3, 4, 5, 6), y): q = q + (p(f'Tent_{t}_{k}') - p(f'Tent_{t}_{k - 1}')) * f[:, None]; fundo = np.minimum(fundo, q[:, 2])
            ruim = (fundo < .01) & (fundo < np.min([p(f'Tent_{t}_{k}')[:, 2] for k in (3, 4, 5, 6)], 0) - .005)
            if not ruim.any(): break
            m = np.convolve(np.pad(ruim.astype(float), 3, mode='wrap' if ciclo else 'edge'), np.ones(5) / 3, 'same')[3:-3]; e = e * (1 - .45 * np.clip(m, 0, 1))
        for k, f in zip((2, 3, 4, 5, 6), y): gomo(E.id(f'Tent_{t}_{k}'), f)
        grossura[:, E.id(f'Tent_{t}_6')] = 1 / np.sqrt(y[-1]); nota[t] = (min(f.min() for f in y), max(f.max() for f in y))
    if not re.search(PARADO, nome):
        for l in 'LR':
            r = p(f'{l}_Hand') - p(f'{l}_Shoulder'); alvo = (.1 if E3 else .24) * np.tanh(rapidez(r, ciclo) / 55) ** 1.4
            e = 1 + np.clip(mola(alvo, 1.25, .4, ciclo), -.07, .24) * w
            j = E.id(f'{l}_Hand')
            e = np.maximum(e, np.maximum(falta(f'braco_{l.lower()}'), falta(f'antebraco_{l.lower()}')))
            while j != E.id(f'{l}_Shoulder'): gomo(j, e); j = E.pai[j]
            nota['braço ' + l] = (e.min(), e.max())
        q = p('Root_lower'); v = np.diff(q, axis=0) * 100; v = np.r_[v[-1:] if ciclo else v[:1], v]
        a = np.r_[np.diff(v[:, 2]), (v[1, 2] - v[-1, 2]) if ciclo else 0.]
        g = 2.2 if ciclo else 1.
        alvo = g * (.17 * np.tanh((np.abs(v[:, 2]) + .35 * np.linalg.norm(v[:, :2], axis=1)) / 38) - .27 * np.tanh(np.clip(np.r_[0, a[:-1]], 0, None) / 24))
        if ciclo: alvo = alvo - alvo[:-1].mean()
        x = 1 + np.clip(mola(alvo, 1.15, .38, ciclo), -.15, .13) * w
        tr = falta('tronco'); x = x + tr - 1                              # vértebras abrem, o pescoço não
        c = [np.linalg.norm(E.bind[E.id(o), :3, 3] - E.bind[E.pai[E.id(o)], :3, 3]) for o in ('Spine1', 'Spine2', 'Spine3', 'Neck')]
        y = 1 + (x - 1) * sum(c) / sum(c[:3])
        for o in ('Spine1', 'Spine2', 'Spine3'): gomo(E.id(o), y, False)
        gordo = np.maximum(.84, 1 / np.sqrt(x))
        for o in ('Spine1', 'Spine2'): grossura[:, E.id(o)] = gordo
        grossura[:, E.id('Spine3')] = gordo
        for l in 'LR':
            pe, dedo, h = (p(f'{l}_{o}')[:, 2] for o in ('Foot', 'Toe', 'Hip'))      # a perna estica até o chão, nunca através dele
            q = np.minimum(falta(f'coxa_{l.lower()}'), 1 + np.clip(np.minimum(pe - .16, dedo - .03), 0, None) / np.maximum(.2, h - pe))
            j = E.id(f'{l}_Foot')
            while j != E.id(f'{l}_Hip'): gomo(j, q, False); j = E.pai[j]
            for o in ('Hip', 'KneeUpper'): grossura[:, E.id(f'{l}_{o}')] = (1 + (gordo - 1) * .6) / np.sqrt(q)
            if q.max() > 1.02: nota['perna ' + l] = (1., q.max())
        nota['tronco'] = (x.min(), x.max())
    preso = {E.id(o) for o in ('L_Clavicle', 'R_Clavicle')} | {E.id(f'Tent_{t}_1') for t in LADOS}      # ombro e raiz do tentáculo ficam na pele: seguem a grossura do peito
    for i in range(len(E)):
        q = E.pai[i]
        if q < 0: continue
        S[:, i] *= (grossura[:, i] / grossura[:, q])[:, None]
        if i not in preso: T[:, i] /= grossura[:, q, None]
    X = E.fk(T, R, S)
    for t, l in laminas.items():                                          # a lâmina mora na raiz: acompanha a ponta que esticou
        X[:, E.id(l), :3, 3] += X[:, E.id(f'Tent_{t}_5'), :3, 3] - W[:, E.id(f'Tent_{t}_5'), :3, 3]
    ids = [E.id(l) for l in laminas.values()]; T2 = E.para_local(X, base=(T, R, S), ossos=ids)[0]; T[:, ids] = T2[:, ids]
    lo, hi = min(nota.values())[0], max(v[1] for v in nota.values())
    return T, S, f'elástico {lo:.2f} a {hi:.2f}' + ''.join(f', {k} {nota[k][0]:.2f}-{nota[k][1]:.2f}' for k in ('tronco', 'braço L', 'braço R', 'perna L', 'perna R') if k in nota)
