"""`./f inspecionar NOME --proporcoes`: o tamanho de cada parte do corpo em repouso, a versão nova contra a original da mesma skin.

Medido na pele visível e pesado pela área: retopologia não muda o número. Braço, perna e tronco vão de junta a junta no comprimento, porque
a pele dobra ali sem marca; a envergadura soma ombros, braços e mãos. Arma, tentáculo e adereço com osso próprio não contam. A razão usa
a altura da sola à junta da cabeça: chapéu e crista mudam a altura total, não o resto. O asterisco é nota, nunca bloqueio."""
import re

import numpy as np

from .anatomia import corpo_amplo, volumes
from .imagens import Modelo

NOTA = 10            # % de desvio a partir do qual a linha ganha a marca de nota
REGUA = 'altura', '', 'até a cabeça'
LINHAS = 12          # do cabeçalho ao "não sei"
PELE = 12            # vértices que uma parte precisa ter para ser medida
PONTAS = dict(mao='thumb|index|middle|ring|pink|finger|palm', pe='toe|ball|foot|heel', cabeca='jaw|chin|face|cheek|brow|lip|eye|nose')
INICIO = r'(?:(?<![A-Za-z])|(?=[A-Z]))'         # começo de palavra: Kama_String não é o anelar (ring)
PARTES = dict(mao='mão', pe='pé', braco='braço', perna='perna', cabeca='cabeça', ombros='ombros', tronco='tronco',
              envergadura='envergadura', altura='altura')
MEDIDAS = {k: ('comprimento', 'largura') for k in PARTES} | dict(ombros=('largura',), envergadura=('total',), altura=('total',),
                                                                 tronco=('comprimento', 'largura', 'fundo'))
JUNTAS = dict(braco=('ombro', 'cotovelo', 'mao'), perna=('coxa', 'joelho', 'pe'))


def _faixa(x, a):
    """Extensão de x entre 2 e 98 % da área: um vértice solto não estica a parte."""
    o = np.argsort(x)
    c = (np.cumsum(a[o]) - a[o] / 2) / a.sum()
    return float(np.interp(.98, c, x[o]) - np.interp(.02, c, x[o]))


def _eixos(x, a):
    """Direções da pele, da mais comprida à mais curta."""
    return np.linalg.svd((x - np.average(x, axis=0, weights=a)) * np.sqrt(a)[:, None], full_matrices=False)[2]


def regioes(E):
    """{'mao_l', 'braco_l', 'tronco'...: ossos}: da junta até a seguinte. O que pende dela e não é dedo nem rosto fica fora."""
    C, r = corpo_amplo(E), {}
    for l in ('_l', '_r'):
        for k, (a, meio, b) in JUNTAS.items():
            if not all(j + l in C for j in (a, meio, b)):
                continue
            L = [int(E.pai[C[b + l]])]
            while L[-1] >= 0 and L[-1] != C[a + l]:
                L.append(int(E.pai[L[-1]]))
            if L[-1] >= 0 and C[meio + l] in L:
                r[k + l] = L
    for k in ('mao_l', 'mao_r', 'pe_l', 'pe_r', 'cabeca'):
        if k in C:
            r[k] = [C[k], *(i for i in E.descendentes(C[k]) if re.search(INICIO + f"(?i:{PONTAS[k.split('_')[0]]})", E.nomes[i]))]
    if t := volumes(E).get('tronco'):
        r['tronco'] = [E.id(n) for n in t]
    return r


def medir(P, F, ossos, w, E):
    """Vértices em repouso, faces à vista, ossos e pesos -> {(parte, lado, medida): metros}. O que não dá para medir não aparece."""
    area = np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=1)
    peso = np.bincount(F.ravel(), np.repeat(area / 3, 3), len(P))
    C, J, r, V = corpo_amplo(E), E.bind[:, :3, 3], {}, {}
    for k, i in regioes(E).items():
        v = np.flatnonzero(((w * np.isin(ossos, i)).sum(1) > .5) & (peso > 0))
        if len(v) >= PELE:
            V[k] = P[v], peso[v]
    alto = []                                                          # pele do alto dos braços: é ela que dá a largura dos ombros
    for l in ('_l', '_r'):
        for k, juntas in JUNTAS.items():
            if k + l not in V:
                continue
            (x, a), q, grossura = V[k + l], J[[C[j + l] for j in juntas]], []
            r[k, l, 'comprimento'] = float(np.linalg.norm(np.diff(q, axis=0), axis=1).sum())
            for p, u in zip(q, np.diff(q, axis=0)):
                t = (x - p) @ u / (u @ u)
                m = (t > .15) & (t < .85)                              # longe das juntas, onde a pele dos dois lados se mistura
                grossura.append(2 * np.average(np.linalg.norm(x - p - t[:, None] * u, axis=1), weights=a * m) if m.any() else np.nan)
            if np.isfinite(grossura).all():
                r[k, l, 'largura'] = float(np.mean(grossura))
            if k == 'braco':
                m = (x - q[0]) @ (q[1] - q[0]) < .35 * ((q[1] - q[0]) ** 2).sum()
                alto.append((x[m], a[m]))
        if 'mao' + l in V:
            x, a = V['mao' + l][0] - J[C['mao' + l]], V['mao' + l][1]
            d = np.average(x, axis=0, weights=a)
            d /= np.linalg.norm(d)
            r['mao', l, 'comprimento'] = _faixa(np.r_[0, x @ d], np.r_[a.sum() * .05, a])      # a mão começa no pulso, mesmo sem pele nele
            y = x - (x @ d)[:, None] * d
            r['mao', l, 'largura'] = _faixa(y @ _eixos(y, a)[0], a)
        if 'pe' + l in V:
            x, a = V['pe' + l]
            for m, d in zip(('comprimento', 'largura'), _eixos(x[:, :2], a)):                  # visto de cima
                r['pe', l, m] = _faixa(x[:, :2] @ d, a)
    if 'cabeca' in V:
        x, a = V['cabeca']
        r['cabeca', '', 'comprimento'], r['cabeca', '', 'largura'] = _faixa(x[:, 2], a), _faixa(x[:, 0], a)
        if pes := [V[k][0][:, 2].min() for k in ('pe_l', 'pe_r') if k in V]:
            r['altura', '', 'total'], r[REGUA] = float(x[:, 2].max() - min(pes)), float(J[C['cabeca'], 2] - min(pes))
    if not all(j + l in C for j in ('ombro', 'coxa') for l in ('_l', '_r')):
        return r
    ombro, coxa = J[[C['ombro_l'], C['ombro_r']]], J[[C['coxa_l'], C['coxa_r']]]
    lado, sobe = ombro[0] - ombro[1], ombro.mean(0) - coxa.mean(0)
    vao, lado = np.linalg.norm(lado), lado / np.linalg.norm(lado)
    if len(alto) == 2 and all(len(a) for _, a in alto):
        r['ombros', '', 'largura'] = _faixa(np.concatenate([x for x, _ in alto]) @ lado, np.concatenate([a for _, a in alto]))
    if 'tronco' in V:
        x, a = V['tronco']
        t = (x - coxa.mean(0)) @ sobe / (sobe @ sobe)
        m = (t > 0) & (t < 1)                                          # gola e saia não são tronco
        r['tronco', '', 'comprimento'] = float(np.linalg.norm(sobe))
        if m.sum() >= PELE:
            fundo = np.cross(lado, sobe / np.linalg.norm(sobe))
            r['tronco', '', 'largura'], r['tronco', '', 'fundo'] = _faixa(x[m] @ lado, a[m]), _faixa(x[m] @ fundo, a[m])
    if len(soma := [r[k, l, 'comprimento'] for k in ('braco', 'mao') for l in ('_l', '_r') if (k, l, 'comprimento') in r]) == 4:
        r['envergadura', '', 'total'] = float(vao + sum(soma))
    return r


def comparar(novo, orig):
    """([(desvio %, parte, lado, medida, novo, original)], o maior primeiro, [o que não se mediu]). O desvio é o da razão para a altura."""
    escala, L, falta = novo[REGUA] / orig[REGUA] if REGUA in novo and REGUA in orig else 1., [], []
    for k, m in ((k, m) for k, medidas in MEDIDAS.items() for m in medidas):
        ha = [c for c in ((k, l, m) for l in ('', '_l', '_r')) if c in novo and c in orig]
        D = [(100 * (novo[c] / orig[c] / escala - 1), *c, novo[c], orig[c]) for c in ha]
        if not D:
            falta.append(f'{PARTES[k]} ({m})')
        elif len(D) == 2 and abs(D[0][0] - D[1][0]) < 5:               # os dois lados mudaram igual: uma linha só, a do que mais mudou
            d = max(D, key=lambda d: abs(d[0]))
            D = [(*d[:2], '', *d[3:])]
        L += D
    return sorted(L, key=lambda d: -abs(d[0])), falta


def linhas(novo, orig):
    """O texto do comando, até LINHAS linhas."""
    L, falta = comparar(novo, orig)
    tem = REGUA in novo and REGUA in orig
    fim = ['  não sei (o esqueleto ou a pele não deixa): ' + ', '.join(falta)] if falta else []
    s = ['PROPORÇÕES em repouso, nova contra original; ' + ('altura = da sola à junta da cabeça' if tem else 'sem altura, só o tamanho')]
    for d, k, l, m, a, b in [x for x in L if abs(x[0]) >= 1][:LINHAS - 1 - len(fim)]:
        lado = {'': '', '_l': ' esquerd', '_r': ' direit'}[l] + ('' if not l else 'o' if k in ('pe', 'braco') else 'a')
        razao = f'; da altura {100 * b / orig[REGUA]:.1f} -> {100 * a / novo[REGUA]:.1f} %' if tem else ''
        s.append(f'  {"*" if abs(d) >= NOTA else " "} {PARTES[k] + lado + ", " + m:26s} {d:+4.0f} %  | '
                 f'{100 * b:.1f} -> {100 * a:.1f} cm ({100 * (a / b - 1):+.0f} %){razao}')
    return s + (['  nenhuma parte medida mudou 1 % ou mais'] if L and len(s) == 1 else []) + fim


def mostrar(proj, modelo='principal'):
    novo, orig = (Modelo(proj, modelo, original=o, textura=False) for o in (False, True))
    print('\n'.join(linhas(*(medir(M.pos, M.F[M.visivel], M.ossos, M.w, M.E) for M in (novo, orig)))))
