"""O clipe novo contra o da Riot: cópia, estalo, corpo no golpe, alcance, arma na mão, pé que desliza e golpes gêmeos.
Nada aqui aprova. Os limites saíram da própria Riot; sem calibração a resposta é 'nao_sei'.
Cada parte do corpo é vista da parte-mãe: inclinar a pose não disfarça uma cópia."""
import numpy as np
from . import formatos as fm, grafo
from .anatomia import corpo_amplo
from .atuacao import _log
from .esqueleto import Esqueleto, orto
from .estudo import categoria
from .imagens import Modelo
from .transformacoes import quat

MAE = dict(peito='quadril', cabeca='peito', **{f'{a}_{l}': b if b in ('peito', 'quadril') else f'{b}_{l}' for l in 'lr' for a, b in (
    ('ombro', 'peito'), ('cotovelo', 'ombro'), ('mao', 'cotovelo'), ('coxa', 'quadril'), ('joelho', 'coxa'), ('pe', 'joelho'))})
PARTES = ('quadril', *MAE)
GRUPOS = {g: [i for i, p in enumerate(PARTES) if p.split('_')[0] in q] for g, q in dict(
    tronco=('quadril', 'peito', 'cabeca'), braços=('ombro', 'cotovelo', 'mao'), pernas=('coxa', 'joelho', 'pe')).items()}
JANELA = 36                  # quadros: o golpe e o começo da volta. O resto é pose segurada


def juntas(E, W):
    """W global -> (rotação de cada parte vista da mãe (n,15,3,3), posição (n,15,3) em alturas), ou None se falta parte ou quadro."""
    C = corpo_amplo(E)
    if any(p not in C for p in PARTES) or len(W) < 4:
        return None
    G = {p: orto(W[:, C[p]] @ E.inv[C[p]]) for p in PARTES}
    Q = np.stack([G['quadril']] + [np.swapaxes(G[MAE[p]], 1, 2) @ G[p] for p in PARTES[1:]], 1)
    return Q, W[:, [C[p] for p in PARTES]][:, :, :3, 3] / (1.1 * E.bind[C['cabeca'], 2, 3])


def velocidades(Q):
    """Graus por quadro de cada parte, como vetor nos eixos da mãe (n-1,partes,3)."""
    D = Q[1:] @ np.swapaxes(Q[:-1], -1, -2)
    return np.degrees(_log(quat(D.reshape(-1, 3, 3)))).reshape(*D.shape[:2], 3)


def semelhanca(a, b, folga=3):
    """Correlação de duas `velocidades`, com a melhor defasagem de até `folga` quadros: 1 = o mesmo movimento."""
    n = min(len(a), len(b))
    a, b, r = a[:n], b[:n], -1.
    for d in range(-folga, folga + 1):
        x, y = (a[d:], b[:n - d]) if d >= 0 else (a[:d], b[-d:])
        r = max(r, float((x * y).sum() / max(np.sqrt((x * x).sum() * (y * y).sum()), 1e-9)))
    return r


def distancia(A, B):
    """Graus entre duas poses, em média no tempo e nas partes."""
    n = min(len(A), len(B))
    c = np.clip((np.einsum('nkij,nkij->nk', A[:n], B[:n]) - 1) / 2, -1, 1)
    return float(np.degrees(np.arccos(c)).mean())


def estalo(v):
    """Quanto a velocidade muda por quadro, em fração dela. Baixo = liso demais, mole."""
    return float(np.linalg.norm(np.diff(v, axis=0), axis=-1).mean() / max(np.linalg.norm(v, axis=-1).mean(), .3))


def participacao(Q, P):
    """(torção: graus entre as duas poses mais diferentes do peito visto da bacia, percurso da bacia em % da altura)."""
    X = Q[:, PARTES.index('peito')].reshape(len(Q), 9)
    torce = np.degrees(np.arccos(np.clip((X @ X.T - 1) / 2, -1, 1))).max()
    return float(torce), float(np.linalg.norm(np.diff(P[:, 0], axis=0), axis=1).sum() * 100)


# 87 campeões da Riot, 325 pares de ataques e 702 de magias do mesmo campeão; corrida e parado contra os de outro campeão, na mesma fase.
# Cópia disfarçada: o mesmo clipe com cada junta inclinada 20 graus, o tempo mexido 1,5 quadro e a amplitude de 0,7 a 1,2.
# Nota com 2 dos 3 grupos acima do corte (ou todos os que mexem): um só estoura por acaso. Perde / acusa à toa, na mesma amostra:
# golpe 0,0 / 9,2 %; magia 1,1 / 5,5 %; corre 0,7 / 2,6 %; parado 0,8 / 1,0 %. Com 1 grupo só, golpe acusava 18,2 % à toa.
COPIA = dict(golpe=(.58, .43, .43), magia=(.40, .31, .37), corre=(.60, .34, .49), parado=(.59, .46, .58))
IGUAL = 5., .9               # graus e semelhança: aí não é parecido, é o mesmo movimento, em qualquer ação
ESTALO = .70                 # do original: 5 % dos pares de ataques ficam abaixo; clipe refeito com nove poses e spline, 78 %
CORPO = .50                  # do original, torção e percurso da bacia juntos: 5 % dos pares de ataques da Riot ficam abaixo
GEMEOS = .8, 15.             # semelhança e graus do tronco: 5 % dos pares de ataques da Riot
ALCANCE = .50, .70           # do original: bloqueia, nota. 307 pares de ataques de perto, 39 campeões: 2 % e 10 % ficam abaixo
DESLIZA = 11., 1.5           # pior apoio, % da altura: passam 5 % de 637 clipes da Riot, 74 campeões; e quantas vezes o original
ARMA = .33, .15              # alturas da cabeça até a mão: bloqueia, nota. 158 pares, 19 campeões: perde 0 e 0 %, acusa à toa 0,6 e 7,6 %
QUIETO = .15                 # graus por quadro: abaixo disso a velocidade é ruído, e só a pose compara
_TIPO = dict(ataque='golpe', critico='golpe', magia='magia', corre='corre', corre_rapido='corre', anda='corre',
             parado='parado', parado_variante='parado')
_tipo = lambda clipe: _TIPO.get(categoria(clipe))


def _diz(nome, estado, texto, valor=None, original=None, limite=None):
    return dict(nome=nome, valor=valor, original=original, limite=limite, estado=estado, texto=texto)


def grupos_iguais(a, b, tipo):
    """a, b: rotações das `juntas`. -> {grupo: (semelhança ou None se quieto, graus, 'igual' | 'copia' | 'novo' | None: não sei)}"""
    va, vb, r = velocidades(a), velocidades(b), {}
    for (g, i), lim in zip(GRUPOS.items(), COPIA.get(tipo, (None,) * 3)):
        d = distancia(a[:, i], b[:, i])
        s = semelhanca(va[:, i], vb[:, i]) if min(np.linalg.norm(v[:, i], axis=-1).mean() for v in (va, vb)) > QUIETO else None
        igual = d < IGUAL[0] and (s is None or s > IGUAL[1])
        r[g] = s, d, 'igual' if igual else 'novo' if s is None else None if lim is None else 'copia' if s > lim else 'novo'
    return r


def _abrir(proj, modelo, original):
    return Esqueleto((proj.orig if original else proj.novo)(proj.rel(modelo, 'skl')))


def _mundo(proj, E, rel, original):
    return E.fk(*fm.ler_anm((proj.orig if original else proj.novo)(rel), E.sk)[:3])


def medir(proj, clipe, ficha=None, modelo='principal'):
    """-> [dict(nome, valor, original, limite, estado, texto)], pior primeiro. estado: 'bloqueia', 'nota', 'nao_sei' ou 'ok'."""
    clipe = proj.nome_anim(clipe, modelo)
    rel, tipo, r = proj.anims(modelo)[clipe], _tipo(clipe), []
    O, N = (juntas(E, _mundo(proj, E, rel, o)) for o in (True, False) for E in [_abrir(proj, modelo, o)])
    diz = lambda *a: r.append(_diz(*a))
    if O is None or N is None:
        diz('corpo', 'nao_sei', 'esqueleto sem as 15 partes do corpo ou clipe de poucos quadros: não sei medir')
    else:
        G, lim = grupos_iguais(N[0], O[0], tipo), dict(zip(GRUPOS, COPIA.get(tipo, (None,) * 3)))
        copia, mexe = [g for g, x in G.items() if x[2] in ('igual', 'copia')], sum(x[0] is not None for x in G.values())
        if copia and (len(copia) >= min(2, mexe) or any(G[g][2] == 'igual' for g in copia)):
            pior = max(copia, key=lambda g: G[g][0] or 2.)
            quais = ', '.join(g + (' (igual)' if G[g][2] == 'igual' else f' ({G[g][0]:.2f})') for g in copia)
            diz('copia', 'nota', f'copia a Riot em {quais}', G[pior][0], 1., lim[pior])
        else:
            diz('copia', *(('ok', 'movimento novo') if lim['tronco'] else ('nao_sei', 'não é igual ao da Riot; parecido demais, não sei')))
        if tipo == 'golpe':
            _golpe(diz, *([y[:JANELA] for y in x] for x in (N, O)))
        else:
            diz('estalo', 'nao_sei', 'estalo e participação do corpo só foram calibrados em ataque e crítico')
    r += (_alcance(proj, clipe, rel, ficha, modelo) if tipo == 'golpe' else []) + _desliza(proj, rel, ficha, modelo)
    return sorted(r, key=lambda x: ('bloqueia', 'nota', 'nao_sei', 'ok').index(x['estado']))


def _golpe(diz, novo, riot):
    en, eo = (estalo(velocidades(x[0])) for x in (novo, riot))
    mole = en < ESTALO * eo
    texto = f'estalo {en / eo:.0%} do original' + ': mole, faltam contraste e pausa (`Cena.relogio`)' * mole
    diz('estalo', 'nota' if mole else 'ok', texto, en, eo, ESTALO * eo)
    (tn, bn), (to, bo) = participacao(*novo), participacao(*riot)
    k = float(np.sqrt(min((tn + 5) / (to + 5), 1) * min((bn + 5) / (bo + 5), 1)))      # a folga: há golpe em que a Riot quase não mexe
    texto = f'corpo no golpe: tronco torce {tn:.0f} graus (Riot {to:.0f}), bacia anda {bn:.0f} % da altura (Riot {bo:.0f})'
    diz('corpo', 'nota' if k < CORPO else 'ok', texto + (': só o braço bate' if k < CORPO else ''), k, 1., CORPO)


def _desliza(proj, rel, ficha, modelo):
    """Quanto o pior pé anda no chão enquanto a Riot o apoia. Pé no ar é passo novo. Na corrida o chão anda como no original."""
    ap, chao, r = ficha and ficha['apoios'], np.zeros(2), []
    if not ap or not any(ap.values()):
        return [_diz('pe', 'nao_sei', 'pé que desliza: não sei')]
    for original in (True, False):
        E, D = _abrir(proj, modelo, original), []
        W, alt = _mundo(proj, E, rel, original), 1.1 * E.bind[corpo_amplo(E)['cabeca'], 2, 3]
        for pe, vezes in ap.items():
            X = W[:, E.descendentes(E.id(pe[2:]))][:, :, :3, 3]
            baixo = X[..., 2].min(1) < X[..., 2].min() + .015 * alt
            D += [np.diff(X, axis=0)[a:b, :, :2][(baixo[1:] & baixo[:-1])[a:b]] for a, b in vezes]
        if original and _tipo(ficha['clipe']) == 'corre':
            chao = np.median(np.concatenate([d.reshape(-1, 2) for d in D]), 0)
        r.append(max(float(np.linalg.norm(d - chao, axis=-1).min(1).sum()) for d in D) / alt * 100)      # girar na ponta não é deslizar
    lim = max(DESLIZA[0], DESLIZA[1] * r[0])
    estado, como = ('nota', 'desliza') if r[1] > lim else ('ok', 'firme:')
    return [_diz('pe', estado, f'pé {como} {r[1]:.0f} % da altura no pior apoio (Riot {r[0]:.0f})', r[1], r[0], lim)]


def _alcance(proj, clipe, rel, ficha, modelo):
    """A pele visível que chega mais longe perto do dano, contra a ficha. Vale o corpo todo: a arma nova pode estar em outro osso."""
    b = ficha and ficha['bate']
    if not b or b['alcance'] <= 0 or b['quadro'] >= ficha['n']:                        # ou a batida cai no clipe seguinte
        return [_diz('alcance', 'nao_sei', 'alcance: não sei')]
    m = Modelo(proj, modelo, textura=False)
    M = m.matrizes(clipe)
    a, z = b['alcance'], min(b['quadro'], len(M) - 1)
    q = np.arange(max(0, z - 2), min(len(M), z + 3))
    P, vis = m.poses(clipe, q), m.mostra(clipe, q)
    F = [np.unique(m.F[x[m.M]]) for x in vis]                                          # os vértices que aparecem em cada quadro
    v = max(float(-x[f, 1].min()) if len(f) else 0. for x, f in zip(P, F))
    estado, fim = ('bloqueia', ': não alcança') if v / a < ALCANCE[0] else ('nota', ': curto') if v / a < ALCANCE[1] else ('ok', '')
    r = [_diz('alcance', estado, f'chega a {v:.2f} m à frente no golpe (Riot {a:.2f}){fim}', v, a, ALCANCE[0] * a)]
    if not b['mao']:                                                                    # desce do corpo, ou ninguém sabe quem a leva
        solta = not any(m.E.id(b['osso']) in m.E.descendentes(i) for p, i in corpo_amplo(m.E).items() if p in PARTES[2:])
        return r + [_diz('arma', 'nao_sei', f'{b["osso"]} não está preso a nenhuma mão: confira a arma na imagem')] * solta
    arma = m.E.descendentes(m.E.id(b['peca']))
    if np.isin(m.dom[F[0]], arma).any():                                               # a skin pode ter escondido a arma
        O = _abrir(proj, modelo, True)
        na_mao = lambda E, W: (np.linalg.inv(W[:, E.id(b['mao'])]) @ W[:, E.id(b['peca'])])[max(0, z - 4):z + 6, :3, 3]
        longe = np.quantile(np.linalg.norm(na_mao(m.E, M @ m.E.bind) - np.median(na_mao(O, _mundo(proj, O, rel, True)), 0), axis=1), .8)
        longe /= O.bind[corpo_amplo(O)['cabeca'], 2, 3]
        texto = f'arma {b["peca"]} ' + (f'a {longe:.2f} da altura da mão no golpe: use `Cena.prender`' if longe > ARMA[1] else 'na mão')
        r.append(_diz('arma', 'bloqueia' if longe > ARMA[0] else 'nota' if longe > ARMA[1] else 'ok', texto, float(longe), 0., ARMA[0]))
    return r


def gemeos(proj, clipes, modelo='principal'):
    """Golpes que são o mesmo com outro nome. Par que na Riot já é parecido (o rápido e o lento) não conta."""
    A = proj.anims(modelo)
    quais = [c for c in dict.fromkeys(proj.nome_anim(c, modelo) for c in clipes) if _tipo(c) == 'golpe']
    E = {o: _abrir(proj, modelo, o) for o in (True, False)}
    J = {(c, o): x[0][:JANELA] for c in quais for o in E if (x := juntas(E[o], _mundo(proj, E[o], A[c], o)))}
    par, r = lambda a, b, o: grupos_iguais(J[a, o], J[b, o], None)['tronco'], []
    for i, a in enumerate(quais):
        for b in quais[:i]:
            if all((c, o) in J for c in (a, b) for o in E):
                x, y = (par(b, a, o) for o in (False, True))
                if (x[0] or 0) > GEMEOS[0] and x[1] < GEMEOS[1] and y[1] > 2 * GEMEOS[1]:
                    texto = f'{b} e {a} são o mesmo golpe: o tronco difere {x[1]:.0f} graus (Riot {y[1]:.0f})'
                    r.append(_diz('gemeos', 'nota', texto, x[0], y[0], GEMEOS[0]))
    return r


def resumo(proj, modelo='principal'):
    """Uma linha para o `construir`: em quantos dos clipes que o jogo toca tronco e pernas são os da Riot."""
    toca = {c.lower() for c in grafo.tocados(proj, modelo, True)}
    O, N, r = _abrir(proj, modelo, True), _abrir(proj, modelo, False), []
    for rel in (x for x in proj.anims(modelo).values() if not toca or x.lower() in toca):
        try:
            a, b = juntas(N, _mundo(proj, N, rel, False)), juntas(O, _mundo(proj, O, rel, True))
        except (KeyError, ValueError, IndexError, OSError):
            continue
        if a and b:
            G = grupos_iguais(a[0], b[0], None)
            r.append(all(G[g][2] == 'igual' for g in ('tronco', 'pernas')))
    return f'{sum(r)} de {len(r)} clipes com o corpo igual ao da Riot' if r else 'corpo igual ao da Riot: não sei'
