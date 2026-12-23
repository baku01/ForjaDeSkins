"""O que os números dizem, juntos (`./f base estatistica`): faixas por categoria, o que muda com classe, corpo, altura e raridade, quais medidas são a mesma coisa e quantas bastam.

Regras: cada campeão pesa 1 (mediana dos clipes dele); nada de "bom" ou "ruim" aqui, só o que a Riot faz. Três pesos separados em `pesos.json`, que não se somam:
estatístico (separa clipe da Riot de clipe estragado), perceptual (o que estudos com pessoas e quem usou a ferramenta apoiam) e artístico (preferência declarada).
"""
import collections
import json
import math
import numpy as np
from . import BASE, banco, dicionario

FORA = {'n', 'fps', 'fps_arquivo', 'ritmos', 'modo_trilha', 'juntas', 'altura', 'corpo_ok', 'aditivo', 'ossos_do_clipe', 'denso', 'curva_pesada', 'erro_giro', 'erro_reta', 'strain_onde', 'passos_no_clipe', 'esteira_dir', 'ciclo', 'sem_repetir', 'pes_fecham', 'chaves', 'esconde', 'pe_por', 'raio_giro'}
MEDIDAS = [k for k in dicionario.MEDIDAS if k not in FORA]
PRINCIPAIS = ('corre', 'corre_rapido', 'anda', 'parado', 'parado_variante', 'ataque', 'critico', 'magia', 'emote', 'morte', 'recall', 'entra_na_corrida', 'sai_da_corrida', 'sai_do_ataque', 'sai_da_magia', 'renasce', 'controle')
P = (5, 10, 25, 50, 75, 90, 95)


def tabela(categoria, onde="k.papel='campeao'", extra=''):
    """-> (campeões por linha, matriz clipes x MEDIDAS com NaN, linhas). Só clipe inteiro do corpo: aditivo e pose de menos de 6 quadros ficam fora."""
    r = banco.consultar(f"SELECT m.*, k.classe, k.classe2, k.etiquetas, k.morfologia, k.velocidade, k.apendices, k.subclasse, k.estilo, k.ossos AS k_ossos FROM medidas m JOIN campeoes k ON k.ch=m.ch WHERE m.categoria=? AND m.aditivo=0 AND m.n>=6 AND m.corpo_ok=1 AND {onde} {extra}", categoria)
    X = np.array([[np.nan if l.get(k) is None else float(l[k]) for k in MEDIDAS] for l in r], float).reshape(len(r), len(MEDIDAS))
    return np.array([l['ch'] for l in r]), X, r


def por_campeao(ch, X):
    """mediana dos clipes de cada campeão -> (nomes, matriz)"""
    u = np.unique(ch)
    with np.errstate(all='ignore'):
        return u, np.array([np.nanmedian(X[ch == c], 0) if (ch == c).any() else np.full(X.shape[1], np.nan) for c in u])


def _num(x, c=4):
    return None if x is None or not np.isfinite(x) else float(f'{x:.{c}g}')


def do_campeao(z, ch):
    """Parte da variação entre clipes que vem de QUEM se mexe (0-1): componente entre campeões da análise de variância de efeitos aleatórios. Sem o viés de quem só tem dois clipes."""
    g = [z[ch == c] for c in np.unique(ch)]
    k, N = len(g), len(z)
    if k < 2 or N <= k:
        return None
    dentro = sum(((x - x.mean()) ** 2).sum() for x in g) / (N - k)
    entre = sum(len(x) * (x.mean() - z.mean()) ** 2 for x in g) / (k - 1)
    s = max(0., (entre - dentro) / ((N - sum(len(x) ** 2 for x in g) / N) / (k - 1)))
    return float(s / (s + dentro)) if s + dentro > 0 else None


def faixas():
    R, sorteio = {}, np.random.default_rng(3)                                     # ic95: intervalo de confiança da mediana entre campeões (bootstrap)
    for cat in [r['categoria'] for r in banco.consultar('SELECT categoria FROM medidas GROUP BY 1 HAVING COUNT(*)>=20 ORDER BY COUNT(*) DESC')]:
        ch, X, _ = tabela(cat)
        if len(ch) < 20:
            continue
        u, M = por_campeao(ch, X)
        d = {}
        for j, k in enumerate(MEDIDAS):
            v, z = M[:, j], X[:, j]
            v = v[np.isfinite(v)]
            if len(v) < 8:
                continue
            ok = np.isfinite(z)
            d[k] = dict(p=[_num(x) for x in np.percentile(v, P)], media=_num(v.mean()), dp=_num(v.std()), cv=_num(v.std() / abs(v.mean()), 3) if abs(v.mean()) > 1e-9 else None, ic95=[_num(x) for x in np.percentile(np.median(v[sorteio.integers(0, len(v), (300, len(v)))], 1), (2.5, 97.5))], campeoes=len(v), clipes=int(ok.sum()), do_campeao=_num(do_campeao(z[ok], ch[ok]), 2))
        R[cat] = dict(campeoes=len(u), clipes=len(ch), medidas=d)
    return R


def _chi2(h, k):
    """P(X > h), qui-quadrado com k graus (gama incompleta por série ou fração contínua)"""
    a, x = k / 2, h / 2
    if x <= 0:
        return 1.
    g = math.lgamma(a)
    if x < a + 1:
        s = t = 1 / a
        for n in range(1, 500):
            t *= x / (a + n)
            s += t
            if t < s * 1e-12:
                break
        return max(0., 1 - s * math.exp(-x + a * math.log(x) - g))
    b = x + 1 - a
    c, d = 1e300, 1 / b
    f = d
    for n in range(1, 500):
        an = -n * (n - a)
        b += 2
        d = 1 / (an * d + b)
        c = b + an / c
        f *= d * c
        if abs(d * c - 1) < 1e-12:
            break
    return f * math.exp(-x + a * math.log(x) - g)


def posto(v):
    """postos com empates pela média"""
    u, i, n = np.unique(v, return_inverse=True, return_counts=True)
    f = np.cumsum(n)
    return ((f - n + 1 + f) / 2)[i]


def kruskal(grupos):
    """-> (tamanho do efeito epsilon², p)"""
    v = np.concatenate(grupos)
    r, n, k, i, s = posto(v), len(v), len(grupos), 0, 0.
    for g in grupos:
        s += r[i:i + len(g)].sum() ** 2 / len(g)
        i += len(g)
    _, t = np.unique(v, return_counts=True)
    h = (12 / (n * (n + 1)) * s - 3 * (n + 1)) / max(1 - (t ** 3 - t).sum() / (n ** 3 - n), 1e-9)
    return max(0., (h - k + 1) / (n - k)), _chi2(h, k - 1)


def bh(p):
    """Benjamini-Hochberg: p corrigido por testar muitas medidas"""
    p = np.asarray(p, float)
    o = np.argsort(p)
    q = np.minimum.accumulate((p[o] * len(p) / np.arange(1, len(p) + 1))[::-1])[::-1]
    r = np.empty_like(p)
    r[o] = np.minimum(q, 1)
    return r


def _grupos_de(l):
    et = dict(x.split(':', 1) for x in (l['etiquetas'] or '').split(',') if ':' in x)
    return dict(classe=(l['classe'] or '').split(',')[0].strip().lower() or None, genero=et.get('gender'), corpo=l['morfologia'], altura=None, velocidade='rápido (340+)' if (l['velocidade'] or 0) >= 340 else 'normal' if l['velocidade'] else None, solta='com parte solta' if l['apendices'] else 'sem parte solta', subclasse=(l['subclasse'] or '').lower() or None, estilo=(l['estilo'] or '').lower() or None, ossos='até 80 ossos' if (l['k_ossos'] or 999) <= 80 else '81 a 120 ossos' if (l['k_ossos'] or 999) <= 120 else 'mais de 120 ossos' if l['k_ossos'] else None)


def grupos():
    R, testes = {}, []
    alt = {}
    for r in banco.consultar("SELECT o.ch, o.altura, s.escala FROM ossos_feitos o JOIN skins s ON s.ch=o.ch AND s.skin=o.skin JOIN campeoes k ON k.ch=o.ch WHERE o.skin=0 AND k.papel='campeao'"):
        alt[r['ch']] = r['altura'] * (r['escala'] or 1.)                          # o jogo aumenta ou encolhe o modelo: é o tamanho na tela que conta
    corte = np.percentile(list(alt.values()), (33, 67)) if alt else (0, 0)
    for cat in ('corre', 'parado', 'ataque', 'magia', 'emote'):
        ch, X, L = tabela(cat)
        u, M = por_campeao(ch, X)
        de = {}
        for l in L:
            de.setdefault(l['ch'], _grupos_de(l))
        for c in de:
            if c in alt:
                de[c]['altura'] = 'baixo' if alt[c] < corte[0] else 'alto' if alt[c] > corte[1] else 'médio'
        for g in ('classe', 'genero', 'corpo', 'altura', 'velocidade', 'solta', 'subclasse', 'estilo', 'ossos'):
            rot = np.array([str(de[c][g]) for c in u])
            nomes = [n for n, q in collections.Counter(rot).most_common() if q >= 6 and n != 'None']
            if len(nomes) < 2:
                continue
            for j, k in enumerate(MEDIDAS):
                v = [M[(rot == n) & np.isfinite(M[:, j]), j] for n in nomes]
                if min(map(len, v)) < 6 or np.ptp(np.concatenate(v)) == 0:
                    continue
                e, p = kruskal(v)
                testes.append(dict(categoria=cat, grupo=g, medida=k, efeito=_num(e, 3), p=p, medianas={n: _num(np.median(x)) for n, x in zip(nomes, v)}, campeoes=[len(x) for x in v]))
    for t, q in zip(testes, bh([t['p'] for t in testes])):
        t['q'], t['p'] = _num(q, 3), _num(t['p'], 3)
    vale = [t for t in testes if t['q'] < .05]
    R = dict(testes=len(testes), passam=len(vale), nota='Kruskal-Wallis por campeão, efeito epsilon² (0,01 pequeno; 0,08 médio; 0,26 grande), corrigido por Benjamini-Hochberg', achados=sorted(vale, key=lambda t: -t['efeito']), media_do_efeito={g: _num(np.mean([t['efeito'] for t in testes if t['grupo'] == g]), 3) for g in ('classe', 'genero', 'corpo', 'altura', 'velocidade', 'solta', 'subclasse', 'estilo', 'ossos') if any(t['grupo'] == g for t in testes)})
    return R


def marcha():
    """Passada, cadência, apoio e esteira de quem anda com dois pés (`campeoes.locomocao`), cada campeão pesando 1; galope (`catalogo.GALOPES`) e quem não toca o chão (`sola_alta`) ficam fora"""
    cols = ('passada', 'cadencia', 'apoio', 'duplo_apoio', 'voo', 'largura_passo', 'esteira', 'esteira_ms')
    D, vel = collections.defaultdict(lambda: collections.defaultdict(list)), {}
    for r in banco.consultar(f"SELECT m.ch, m.categoria, k.velocidade, {','.join('m.' + c for c in cols)} FROM medidas m JOIN campeoes k ON k.ch=m.ch WHERE k.locomocao='dois pés' AND m.categoria IN ('anda','corre','corre_rapido') AND m.passada IS NOT NULL AND m.galope=0 AND m.corpo_ok=1 AND m.aditivo=0 AND m.n>=6"):
        vel[r['ch']] = r['velocidade']
        for c in cols:
            if r[c] is not None:
                D[r['categoria'], c][r['ch']].append(r[c])
    M = {k: {ch: float(np.median(v)) for ch, v in d.items()} for k, d in D.items()}
    pc = lambda v: [_num(x) for x in np.percentile(v, (10, 25, 50, 75, 90))]
    raz = lambda a, c: [M[a, c][ch] / M['corre', c][ch] for ch in M[a, c] if ch in M['corre', c]]
    e = np.array([v / vel[ch] for ch, v in M['corre', 'esteira_ms'].items() if vel[ch]])
    return dict(campeoes=len({ch for d in M.values() for ch in d}), por_categoria={cat: dict(campeoes=len(M[cat, 'passada']), **{c: pc(list(M[cat, c].values())) for c in cols}) for cat in ('anda', 'corre', 'corre_rapido')},
                rapido_por_corre=dict(campeoes=len(raz('corre_rapido', 'passada')), **{c: pc(raz('corre_rapido', c)) for c in ('esteira', 'cadencia', 'passada')}),
                esteira_por_velocidade=dict(campeoes=len(e), p=pc(e), ate_10=_num((abs(e - 1) < .1).mean(), 2), ate_20=_num((abs(e - 1) < .2).mean(), 2)), duplo_apoio_andando=sorted(ch for ch, v in M['anda', 'duplo_apoio'].items() if v > .05))


def _sinal(a, b):
    from .direcao import _sinal as f
    return f(a, b)


def raridade():
    """Clipe próprio das skins lendárias para cima contra o MESMO tipo de clipe da skin padrão do mesmo campeão: o par tira o efeito do campeão."""
    foco = json.loads((BASE / 'dados/skins_foco.json').read_text())
    foco = {(x['ch'], x['skin']): x['raridade'] for x in (foco['skins'] if isinstance(foco, dict) else foco) if x['entra']}
    T = []
    for cat in ('corre', 'parado', 'ataque', 'magia', 'emote', 'recall', 'morte'):
        ch, X, L = tabela(cat)
        sk = np.array([l['skin'] for l in L])
        R = np.array([str(foco.get((c, int(s)), '')) for c, s in zip(ch, sk)])
        for nome in sorted(set(R) - {''}) + ['todas']:
            par = []
            for c in np.unique(ch[(R != '') if nome == 'todas' else (R == nome)]):
                a, b = X[(ch == c) & ((R != '') if nome == 'todas' else (R == nome))], X[(ch == c) & (sk == 0)]
                if len(a) and len(b):
                    with np.errstate(all='ignore'):
                        par.append((np.nanmedian(a, 0), np.nanmedian(b, 0)))
            if len(par) < 5:
                continue
            A, B = (np.array([p[i] for p in par]) for i in (0, 1))
            for j, k in enumerate(MEDIDAS):
                ok = np.isfinite(A[:, j]) & np.isfinite(B[:, j])
                d = A[ok, j] - B[ok, j]
                if len(d) < 5 or not np.any(d):
                    continue
                T.append(dict(categoria=cat, raridade=nome, medida=k, campeoes=int(ok.sum()), skin=_num(np.median(A[ok, j])), base=_num(np.median(B[ok, j])), diferenca=_num(np.median(d)), sobe=int((d > 0).sum()), desce=int((d < 0).sum()), p=_sinal(int((d > 0).sum()), int((d < 0).sum())),
                              em_dp=_num(np.median(d) / max(np.std(B[ok, j]), 1e-9), 3)))
    for t, q in zip(T, bh([t['p'] for t in T])):
        t['q'], t['p'] = _num(q, 3), _num(t['p'], 3)
    return dict(testes=len(T), passam=sum(t['q'] < .05 for t in T), pares=sorted(T, key=lambda t: (t['q'], -abs(t['em_dp'] or 0)))[:160], nota='teste do sinal por campeão, corrigido por Benjamini-Hochberg')


def _postos(M):
    """colunas -> postos padronizados, buraco vira a média"""
    Z = np.zeros_like(M)
    for j in range(M.shape[1]):
        ok = np.isfinite(M[:, j])
        if ok.sum() > 3 and np.ptp(M[ok, j]) > 0:
            r = posto(M[ok, j])
            Z[ok, j] = (r - r.mean()) / r.std()
    return Z


def redundancia(corte=.8):
    """Quais medidas dizem o mesmo (|rho| de Spearman >= corte em clipes, na média das categorias) e quantas bastam para reconstruir as outras."""
    C, N, quais = np.zeros((len(MEDIDAS),) * 2), np.zeros((len(MEDIDAS),) * 2), []
    Zs = []
    for cat in ('corre', 'parado', 'ataque', 'magia', 'emote'):
        ch, X, _ = tabela(cat)
        u, M = por_campeao(ch, X)
        Z = _postos(M)
        vivo = (Z.std(0) > 0) & (np.isfinite(M).mean(0) > .6)
        c = np.where(vivo[:, None] & vivo[None], Z.T @ Z / len(Z), 0)
        C += c
        N += vivo[:, None] & vivo[None]
        Zs.append((cat, Z, vivo))
    C = np.where(N > 0, C / np.maximum(N, 1), 0)
    livres = [j for j in range(len(MEDIDAS)) if N[j, j] > 0]
    grupos_, resta = [], set(livres)
    while resta:                                                                  # o medoide que cobre mais gente vira nome do grupo
        j = max(resta, key=lambda j: (sum(abs(C[j, i]) >= corte for i in resta), -j))
        g = sorted((i for i in resta if abs(C[j, i]) >= corte or i == j), key=lambda i: -abs(C[j, i]))
        grupos_.append((j, g))
        resta -= set(g)
    # mínimo: vai somando a medida que mais explica TODAS as outras (regressão nos postos), com metade dos campeões para ajustar e metade para conferir
    minimo = {}
    for cat, Z, vivo in Zs:
        j_ = np.flatnonzero(vivo)
        Y = Z[:, j_]
        a, b = Y[::2], Y[1::2]
        esc, hist = [], []
        for _ in range(24):
            melhor = None
            for i in range(len(j_)):
                if i in esc:
                    continue
                S = a[:, esc + [i]]
                k = np.linalg.solve(S.T @ S + .1 * len(a) * np.eye(S.shape[1]) * .1, S.T @ a)
                e = 1 - ((b - b[:, esc + [i]] @ k) ** 2).sum() / (b ** 2).sum()
                if melhor is None or e > melhor[0]:
                    melhor = e, i
            if esc and melhor[0] < hist[-1] + .002:
                break
            esc.append(melhor[1])
            hist.append(melhor[0])
        S = np.linalg.svd(Y, compute_uv=False) ** 2
        minimo[cat] = dict(medidas=[MEDIDAS[j_[i]] for i in esc], explica=[_num(x, 3) for x in hist], componentes_90=int(np.searchsorted(np.cumsum(S) / S.sum(), .9) + 1), de=len(j_))
    vota = collections.Counter()
    for d in minimo.values():
        for i, m in enumerate(d['medidas']):
            vota[m] += 1 / (1 + i / 6)
    return dict(grupos=[dict(nome=MEDIDAS[j], iguais={MEDIDAS[i]: _num(C[j, i], 2) for i in g if i != j}) for j, g in grupos_], por_categoria=minimo, minimo=[m for m, _ in vota.most_common(16)])


def _kmeans(X, k, g, voltas=12):
    melhor = None
    for _ in range(voltas):
        c = X[[int(g.integers(len(X)))]]
        while len(c) < k:                                                         # k-means++: centro novo longe dos que já há
            d = ((X[:, None] - c[None]) ** 2).sum(-1).min(1)
            c = np.r_[c, X[[int(g.choice(len(X), p=d / d.sum()))]]]
        for _ in range(60):
            r = ((X[:, None] - c[None]) ** 2).sum(-1).argmin(1)
            n = np.stack([X[r == i].mean(0) if (r == i).any() else c[i] for i in range(k)])
            if np.allclose(n, c):
                break
            c = n
        e = ((X - c[r]) ** 2).sum()
        if melhor is None or e < melhor[0]:
            melhor = e, r
    return melhor[1]


def silhueta(X, r):
    """-1 a 1: quanto cada ponto está mais perto do próprio grupo que do vizinho. Abaixo de 0,25 não há grupo de verdade."""
    D = np.sqrt(np.maximum(((X[:, None] - X[None]) ** 2).sum(-1), 0))
    k = np.unique(r)
    M = np.stack([D[:, r == i].sum(1) / np.maximum((r == i).sum() - (r == i), 1) for i in k], 1)
    dele = np.searchsorted(k, r)
    a = M[np.arange(len(X)), dele]
    M[np.arange(len(X)), dele] = np.inf
    b = M.min(1)
    return float(np.mean((b - a) / np.maximum(np.maximum(a, b), 1e-9)))


def rand_ajustado(a, b):
    """1 = as duas divisões são a mesma; 0 = combinam como o acaso"""
    n = np.zeros((len(np.unique(a)), len(np.unique(b))))
    np.add.at(n, (np.unique(a, return_inverse=True)[1], np.unique(b, return_inverse=True)[1]), 1)
    c = lambda x: (x * (x - 1) / 2).sum()
    i, x, y, t = c(n), c(n.sum(1)), c(n.sum(0)), len(a) * (len(a) - 1) / 2
    e = x * y / t
    return float((i - e) / max((x + y) / 2 - e, 1e-9))


def _faixa_curta(M):
    """percentis P de cada medida dentro de um tipo de movimento, com 8 campeões ou mais"""
    v = {k: M[np.isfinite(M[:, j]), j] for j, k in enumerate(MEDIDAS)}
    return {k: [_num(x) for x in np.percentile(x, P)] for k, x in v.items() if len(x) >= 8}


def natural(categorias=('corre', 'parado', 'ataque', 'magia')):
    """Os campeões se juntam sozinhos em tipos de movimento? k-means nos componentes principais, contra uma nuvem sem grupos com a mesma forma (gaussiana de mesma covariância); e quem foge da nuvem."""
    R, g = {}, np.random.default_rng(7)
    for cat in categorias:
        ch, X, linhas = tabela(cat)
        u, M = por_campeao(ch, X)
        M_, M = M, M[:, np.isfinite(M).mean(0) > .9]
        q = np.nanpercentile(M, [25, 50, 75], 0)
        fica = q[2] - q[0] > 1e-9
        B = np.nan_to_num((M[:, fica] - q[1][fica]) / (q[2] - q[0])[fica] * 1.35)     # em desvios robustos, sem corte: serve para achar quem foge
        Z = np.clip(B, -4, 4)                                                     # com corte: um só campeão estranho não vira um grupo
        Z = Z - Z.mean(0)
        U, S, V = np.linalg.svd(Z, full_matrices=False)
        k = int(np.searchsorted(np.cumsum(S ** 2) / (S ** 2).sum(), .7) + 1)
        P = U[:, :k] * S[:k]
        T = []
        for n in range(2, 8):
            r = _kmeans(P, n, g)
            nulo = [silhueta(y, _kmeans(y, n, g, 3)) for y in (g.normal(size=P.shape) * P.std(0) for _ in range(12))]
            firme = []
            for _ in range(8):
                i = g.permutation(len(P))[:int(.8 * len(P))]
                firme.append(rand_ajustado(r[i], _kmeans(P[i], n, g, 3)))
            T.append((n, silhueta(P, r), float(np.max(nulo)), float(np.mean(firme)), r))
        n, s, z, f, r = max(T, key=lambda t: t[1] - t[2])
        L = {l['ch']: l for l in linhas}
        rot = lambda c, k_: str(L[c].get(k_) or '')
        # atípicos: o tamanho típico do desvio do campeão (média quadrática, medida a medida até 10), contra o dos outros, com corte de 3,5
        d = np.log(np.sqrt((np.clip(B, -10, 10) ** 2).mean(1)) + 1e-6)
        w = (d - np.median(d)) / max(1.4826 * np.median(np.abs(d - np.median(d))), 1e-9)
        nomes = [m for m, ok in zip([MEDIDAS[j] for j in np.flatnonzero(np.isfinite(por_campeao(ch, X)[1]).mean(0) > .9)], fica) if ok]
        fora = [dict(ch=str(u[i]), desvios=_num(float(w[i]), 3), por=[(nomes[j], _num(float(B[i, j]), 2)) for j in np.argsort(-np.abs(B[i]))[:4]]) for i in np.argsort(-w)[:8]]
        R[cat] = dict(campeoes=len(u), componentes=k, por_k=[dict(k=a, silhueta=_num(b, 3), sem_grupos=_num(c, 3), estavel=_num(e, 3)) for a, b, c, e, _ in T], melhor_k=n, silhueta=_num(s, 3), sem_grupos=_num(z, 3), estavel=_num(f, 3), existe=bool(s > .25 and s > z and f > .6),
                      parecido_com={x: _num(rand_ajustado(r, np.array([rot(c, x) for c in u])), 2) for x in ('classe', 'morfologia')}, grupos=[dict(campeoes=[str(c) for c in u[r == i]], marca=[(nomes[j], _num(float(np.median(B[r == i, j])), 2)) for j in np.argsort(-np.abs(np.median(B[r == i], 0)))[:5]], medidas=_faixa_curta(M_[r == i])) for i in range(n)], mais_distantes=fora, atipicos=[x['ch'] for x in fora if x['desvios'] > 3.5])
    return R


def rodar():
    r = dict(categorias=faixas(), grupos=grupos(), raridade=raridade(), natural=natural(), marcha=marcha())
    r.update({k: v for k, v in (lambda x: dict(redundancia=x['grupos'], por_categoria=x['por_categoria'], minimo=x['minimo']))(redundancia()).items()})
    (BASE / 'dados/estatistica.json').write_text(json.dumps(r, ensure_ascii=False, indent=0))
    print({k: v['campeoes'] for k, v in r['categorias'].items()}, '\ngrupos:', r['grupos']['passam'], 'de', r['grupos']['testes'], ' raridade:', r['raridade']['passam'], 'de', r['raridade']['testes'], '\nmínimo:', r['minimo'])
    return r
