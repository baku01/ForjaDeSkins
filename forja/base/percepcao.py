"""As medidas enxergam o que as pessoas enxergam? (`./f base percepcao`). Duas provas, nenhuma supõe o que é "bom":

  estrago     clipes da Riot estragados de propósito, um defeito de cada vez: que medida percebe qual defeito? Campeão de teste nunca entrou no ajuste
  estudos     concordância publicada entre métrica e nota humana (base/pesquisa)
"""
import collections
import json
import numpy as np
from .. import estudo as es, formatos as fm
from ..esqueleto import Esqueleto
from . import BASE, banco, estatistica as st, extrair as ex, medir
from .trocas import slerp

CATS = ('corre', 'parado', 'ataque', 'magia')


def _suave(R, s):
    k = np.arange(-int(3 * s), int(3 * s) + 1)
    w = np.exp(-.5 * (k / s) ** 2)
    n = len(R)
    Q = R * np.where(np.cumprod(np.r_[np.ones((1, R.shape[1])), np.where((R[1:] * R[:-1]).sum(-1) < 0, -1., 1.)], axis=0) < 0, -1., 1.)[..., None]
    q = sum(a * Q[np.clip(np.arange(n) + i, 0, n - 1)] for i, a in zip(k, w))
    return q / np.linalg.norm(q, axis=-1, keepdims=True)


def _media(R):
    """orientação média de cada junta"""
    M = np.einsum('nji,njk->jik', R, R)
    return np.linalg.eigh(M)[1][..., -1]


def estragar(m, T, R, S, como, g):
    """-> (T,R,S) com UM defeito. m: modelo; g: gerador"""
    n, J = R.shape[:2]
    C, E = m['C'], m['E']
    corpo = [i for i in E.infl]
    if como == 'tremido':                                                         # ruído de 1,5° por junta: digitalização ruim
        e = g.normal(0, np.radians(1.5) / 2, (n, J, 3))
        return T, es._qmul(R, np.concatenate([e, np.ones((n, J, 1))], -1) / np.sqrt(1 + (e ** 2).sum(-1, keepdims=True))), S
    if como == 'pouco':                                                           # metade da amplitude: medo de mexer
        return T, slerp(np.repeat(_media(R)[None], n, 0), R, np.full((n, J), .5)), S
    if como == 'demais':
        a = np.repeat(_media(R)[None], n, 0)
        return T, slerp(a, R, np.full((n, J), 1.5)), S
    if como == 'mole':                                                            # liso demais: sem batida
        return T, _suave(R, 3.), S
    if como == 'aos_degraus':                                                     # uma pose a cada 6 quadros, ligada por reta: chave de menos
        q = np.arange(n) / 6
        i = np.minimum(np.floor(q).astype(int) * 6, n - 1)
        j = np.minimum(i + 6, n - 1)
        return T, slerp(R[i], R[j], np.repeat((q % 1)[:, None], J, 1)), S
    if como == 'tronco_preso':                                                    # bacia e ombros num bloco só
        R = R.copy()
        i = [C[k] for k in ('peito', 'pescoco', 'cabeca') if k in C]
        q = C.get('quadril')
        while i and i[0] != q and E.pai[i[0]] >= 0 and E.pai[i[0]] != q and len(i) < 12:
            i.insert(0, int(E.pai[i[0]]))
        R[:, i] = _media(R[:, i])[None]
        return T, R, S
    if como == 'solta_presa':                                                     # cauda, cabelo, pano: congelados
        i = [x for c, _ in m['cad'] for x in c]
        if not i:
            return None
        R = R.copy()
        R[:, i] = _media(R[:, i])[None]
        return T, R, S
    if como == 'pose_segurada':                                                   # congela um quinto do clipe no meio
        k = np.arange(n)
        a, b = int(n * .45), int(n * .65)
        k[a:b] = a
        return T[k], R[k], S[k]
    if como == 'emenda_ruim':
        k = np.arange(max(6, int(n * .85)))
        return T[k], R[k], S[k]
    if como == 'salto':                                                           # um quadro fora do lugar
        k = np.arange(n)
        k[n // 2] = min(n - 1, n // 2 + max(3, n // 6))
        return T[k], R[k], S[k]
    if como == 'sem_atraso':                                                      # tudo no mesmo tempo: as juntas passam a ter a mesma curva de velocidade
        v = np.linalg.norm(es._giro(R), axis=-1)[:, corpo].mean(1)
        u = np.r_[0, np.cumsum(v)] / max(v.sum(), 1e-9)
        return T, np.stack([slerp(R[0], R[-1], np.full(J, x)) * 1. for x in u]) if es.entre(R[0], R[-1])[corpo].mean() > 8 else None, S
    raise ValueError(como)


DEFEITOS = ('tremido', 'pouco', 'demais', 'mole', 'aos_degraus', 'tronco_preso', 'solta_presa', 'pose_segurada', 'emenda_ruim', 'salto', 'sem_atraso')


def _campeao(ch, wad, skl, skn, itens):
    w = fm.Wad(str(es.campeoes()[wad]))
    m = ex.abrir_modelo(w, ch, 0, skl, skn)
    r = []
    for k, anm, cat, fps in itens:
        try:
            T, R, S, *_ = fm.ler_anm(w.ler(int(anm, 16)), m['E'].sk)
        except (KeyError, ValueError):
            continue
        g = np.random.default_rng(int(k[:8], 16))
        for como in ('nada', *DEFEITOS):
            if como == 'emenda_ruim' and cat not in ('corre', 'parado'):
                continue
            x = (T, R, S) if como == 'nada' else estragar(m, T, R, S, como, g)
            if x is None or x[1] is None:
                continue
            try:
                a, cad, _, _ = medir.clipe(m['E'], m['E'].fk(*x), x[1], fps, cat, m['C'], m['alt'], m['massa'], m['cad'], m['caps'], 100 * m['escala'])
            except (ValueError, IndexError):
                continue
            if cad:
                a.update({f'cadeia_{q}': float(np.median([c[q] for c in cad if c.get(q) is not None] or [np.nan])) for q in ('ponta_vel', 'giro_ponta', 'propria', 'onda', 'forma', 'congela')})
            r.append(dict(ch=ch, conteudo=k, categoria=cat, defeito=como, **a))
    return r


def auc(bom, ruim):
    """chance de um estragado ter nota maior que um inteiro (0,5 = não enxerga)"""
    v = st.posto(np.r_[bom, ruim])
    return float((v[len(bom):].sum() - len(ruim) * (len(ruim) + 1) / 2) / max(len(bom) * len(ruim), 1))


def _logistica(X, y, l2=3., voltas=60):
    """Newton com L2. -> pesos (o último é o viés)"""
    Z = np.c_[X, np.ones(len(X))]
    w, peso = np.zeros(Z.shape[1]), np.where(y > 0, .5 / max(y.mean(), 1e-6), .5 / max(1 - y.mean(), 1e-6))
    D = np.diag(np.r_[np.full(X.shape[1], l2), 1e-6])
    for _ in range(voltas):
        p = 1 / (1 + np.exp(-np.clip(Z @ w, -30, 30)))
        d = np.linalg.solve((Z * (peso * p * (1 - p))[:, None]).T @ Z + D, Z.T @ (peso * (p - y)) + D @ w)
        w -= d
        if np.abs(d).max() < 1e-7:
            break
    return w


def _normalizar(X, cat, orig, treino):
    """Estima centro, escala e disponibilidade só nos originais de treino."""
    Z = np.zeros_like(X, dtype=float)
    for c in CATS:
        i = cat == c
        ref = X[i & orig & treino]
        for j in range(X.shape[1]):
            v = ref[np.isfinite(ref[:, j]), j]
            if len(v) >= 10:
                esc = max(np.subtract(*np.percentile(v, (75, 25))) / 1.35, 1e-9)
                Z[i, j] = np.where(np.isfinite(X[i, j]), np.clip((X[i, j] - np.median(v)) / esc, -8, 8), 0)
    return Z


def _intervalos(nota, ch, dfe, defeitos, repeticoes=500):
    """Bootstrap por campeão das notas já reservadas. Cada sorteio leva todos os seus clipes."""
    g = np.random.default_rng(14)
    blocos = [np.flatnonzero(ch == c) for c in np.unique(ch)]
    valores = {d: [] for d in defeitos}
    for _ in range(repeticoes):
        i = np.concatenate([blocos[j] for j in g.integers(len(blocos), size=len(blocos))])
        bom = nota[i[dfe[i] == 'nada']]
        for d in defeitos:
            ruim = nota[i[dfe[i] == d]]
            if len(bom) and len(ruim):
                valores[d].append(auc(bom, ruim))
    return {d: np.percentile(v, (2.5, 97.5)).round(3).tolist() for d, v in valores.items() if v}


def _avaliar(X, cat, dfe, ch, med):
    grupos = np.array([hash_estavel(c) % 5 for c in ch])
    orig = dfe == 'nada'
    Z, nota, anterior = np.zeros_like(X), np.zeros(len(X)), np.zeros(len(X))
    # Só para medir a diferença frente ao procedimento antigo. Nunca alimenta a decisão.
    global_ = _normalizar(X, cat, orig, np.ones(len(X), bool))
    F0 = np.c_[np.abs(global_), global_] / 3
    dobras = []
    for k in np.unique(grupos):
        t = grupos != k
        if not t.any() or len(np.unique(orig[t])) != 2:
            raise ValueError('treino insuficiente para reservar campeões')
        z = _normalizar(X, cat, orig, t)
        Z[~t] = z[~t]
        F = np.c_[np.abs(z), z] / 3
        y = (~orig[t]).astype(float)
        w = _logistica(F[t], y)
        nota[~t] = F[~t] @ w[:-1] + w[-1]
        dobras.append((~t, F[~t], w))
        w0 = _logistica(F0[t], y)
        anterior[~t] = F0[~t] @ w0[:-1] + w0[-1]

    defeitos = [d for d in DEFEITOS if (dfe == d).sum() >= 20]
    if not defeitos:
        raise ValueError('nenhum defeito com 20 exemplos')
    def acertos(n):
        return {d: auc(n[orig], n[dfe == d]) for d in defeitos}

    conj = acertos(nota)
    base = float(np.mean(list(conj.values())))
    g, cai = np.random.default_rng(1), {}
    # Permuta em cada validação separadamente. As colunas escolhidas só dependem do treino local.
    permutadas = np.tile(nota, (len(med), 1))
    for i, F, w in dobras:
        peso = np.abs(w[:len(med)]) + np.abs(w[len(med):-1])
        for j in np.argsort(-peso)[:60]:
            col = [j, j + len(med)]
            efeito = F[:, col] @ w[col]
            permutadas[j, i] += g.permutation(efeito) - efeito
    for j, n in enumerate(permutadas):
        cai[med[j]] = base - np.mean(list(acertos(n).values()))
    tot = sum(max(v, 0) for v in cai.values()) or 1
    peso = {k: round(float(v / tot), 4) for k, v in sorted(cai.items(), key=lambda x: -x[1]) if v > 0}
    auditoria = dict(metodo='treino_por_campeao_v2', dobras=len(dobras),
                     ic95_por_campeao=_intervalos(nota, ch, dfe, defeitos),
                     anterior_com_vazamento={d: round(v, 3) for d, v in acertos(anterior).items()},
                     acerto_por_defeito={d: round(v, 3) for d, v in conj.items()}, acerto_medio=round(base, 3))
    return Z, auditoria, peso


def estrago(n_campeoes=70, processos=4):
    from ..projeto import paralelo
    q = banco.consultar(f"""SELECT x.conteudo, x.anm, x.categoria, x.fps, x.ch, x.skl, k.wad, s.skn, x.n FROM medidas x JOIN campeoes k ON k.ch=x.ch JOIN skins s ON s.ch=x.ch AND s.skin=0 AND s.skl=x.skl
                            WHERE k.papel='campeao' AND x.skin=0 AND x.aditivo=0 AND x.corpo_ok=1 AND x.n BETWEEN 12 AND 120 AND x.categoria IN ({','.join('?' * len(CATS))}) ORDER BY x.conteudo""", *CATS)
    por = collections.defaultdict(dict)
    for r in q:
        por[r['ch'], r['wad'], r['skl'], r['skn']].setdefault(r['categoria'], (r['conteudo'], r['anm'], r['categoria'], r['fps']))
    quais = sorted(por, key=lambda k: hash_estavel(k[0]))[:n_campeoes]
    L = [y for x in paralelo([(_campeao, *k, list(por[k].values())) for k in quais], processos) for y in x]
    med = [m for m in st.MEDIDAS + [f'cadeia_{q}' for q in ('ponta_vel', 'giro_ponta', 'propria', 'onda', 'forma', 'congela')]]
    X = np.array([[np.nan if l.get(k) is None else float(l[k]) for k in med] for l in L], float)
    cat, dfe, ch = (np.array([l[k] for l in L]) for k in ('categoria', 'defeito', 'ch'))
    Z, auditoria, peso = _avaliar(X, cat, dfe, ch, med)
    sozinha = {}
    pares = {(l['ch'], l['conteudo'], l['defeito']): i for i, l in enumerate(L)}
    for d in DEFEITOS:
        i = dfe == d
        if i.sum() < 20:
            continue
        s = [(max(auc(Z[dfe == 'nada', j], Z[i, j]), auc(-Z[dfe == 'nada', j], -Z[i, j])), j) for j in range(len(med))]
        P = [(k, pares[l['ch'], l['conteudo'], 'nada']) for k, l in enumerate(L) if l['defeito'] == d and (l['ch'], l['conteudo'], 'nada') in pares]
        par = [(np.mean([np.sign(Z[a, j] - Z[b, j]) for a, b in P]), j) for j in range(len(med))]
        sozinha[d] = dict(clipes=int(i.sum()), sem_referencia=[[med[j], round(v, 3)] for v, j in sorted(s, reverse=True)[:6]], contra_o_proprio_original=[[med[j], round(abs(v), 3), 'sobe' if v > 0 else 'desce'] for v, j in sorted(par, key=lambda x: -abs(x[0]))[:6]])
    return dict(campeoes=len(set(ch)), clipes=int((dfe == 'nada').sum()), casos=len(L),
                por_defeito=sozinha, **auditoria), peso


def hash_estavel(s):
    import hashlib
    return int(hashlib.md5(s.encode()).hexdigest()[:8], 16)


ESTUDOS = [dict(metrica='tranco (jerk)', acerto_em_pares=.6548, fonte='MotionCritic, arXiv 2407.02272, tabela conferida'), dict(metrica='contato com o chão', acerto_em_pares=.7178, fonte='MotionCritic'), dict(metrica='aceleração', acerto_em_pares=.6426, fonte='MotionCritic'),
           dict(metrica='rede treinada em 52 mil julgamentos', acerto_em_pares=.8507, fonte='MotionCritic'), dict(metrica='LDLJ', spearman=.267, fonte='arXiv 2505.23301, tabela conferida'), dict(metrica='contato do pé', spearman=.14, fonte='arXiv 2505.23301')]


def rodar():
    e, peso = estrago()
    r = dict(testes=dict(estrago=e, estudos=ESTUDOS), nota='estrago prova que a medida VÊ um defeito, não que um clipe sem defeito é bom; estudos usaram corpos humanos, de perto.')
    (BASE / 'dados/percepcao.json').write_text(json.dumps(r, ensure_ascii=False, indent=1))
    (BASE / 'dados/pesos.json').write_text(json.dumps(dict(
        nota='Duas coisas diferentes; não some. estatistico: parte do acerto que se perde ao embaralhar a medida, em separar clipe da Riot de clipe estragado (campeões de fora). perceptual: evidência com gente.',
        estatistico=peso, perceptual=dict(estudos=ESTUDOS)), ensure_ascii=False, indent=1))
    return r
