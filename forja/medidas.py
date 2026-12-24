"""Contas sobre poses já calculadas: qualidade do movimento, cadeias soltas e esticamento. Domínio puro: matrizes entram, números saem."""
import numpy as np
from .anatomia import achar, partes_com_reserva
from .esqueleto import giro_entre, orto, unit


MEMBROS = dict(braco=('ombro', 'cotovelo'), antebraco=('cotovelo', 'mao'), coxa=('coxa', 'joelho'), canela=('joelho', 'pe'), pe=('pe', 'dedo'))
PONTA = dict(braco='cotovelo', antebraco='mao', coxa='joelho', canela='pe', pe='dedo', mao='mao')


def _qmul(a, b):
    x1, y1, z1, w1 = np.moveaxis(a, -1, 0)
    x2, y2, z2, w2 = np.moveaxis(b, -1, 0)
    return np.stack([w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2], -1)


def _giro(q):
    """(n, k, 4) -> vetor de rotação de um quadro para o outro, em radianos (n-1, k, 3), no referencial do próprio osso"""
    d = _qmul(q[:-1] * [-1, -1, -1, 1], q[1:])
    d *= np.where(d[..., 3:] < 0, -1, 1)
    v = np.linalg.norm(d[..., :3], axis=-1, keepdims=True)
    return d[..., :3] / np.maximum(v, 1e-9) * 2 * np.arctan2(v, d[..., 3:])


def entre(a, b):
    """graus entre duas orientações (quatérnios)"""
    return np.degrees(2 * np.arccos(np.clip(np.abs((np.asarray(a) * np.asarray(b)).sum(-1)), 0, 1)))


def _defasa(a, b, fps, volta=None):
    """Quanto b chega depois de a em -200 a +400 ms, limitado a meio passo.
    (None, correlação) para pico fraco ou ambíguo. Sem sinal, (None, 0)."""
    n = min(len(a), len(b))
    a, b = np.asarray(a, float)[:n], np.asarray(b, float)[:n]
    if n < 6 or not np.isfinite(fps) or fps <= 0 or not np.isfinite([a, b]).all() or min(np.ptp(a), np.ptp(b)) == 0:
        return None, 0.
    m = max(0, min(max(2, int(round(.4 * fps))), n - 6))                            # clipe curto: atraso maior que ele não existe
    ini, r = -(m // 2), []
    if volta:
        m = min(m, max(2, int(volta // 2)))
        ini = max(ini, -m)
    for l in range(ini, m + 1):
        x, y = a[max(0, -l):n - max(0, l)], b[max(0, l):n - max(0, -l)]
        if len(x) < 6:
            r.append(-1.)
            continue
        x, y = x - x.mean(), y - y.mean()
        r.append(float((x * y).sum() / max(np.sqrt((x * x).sum() * (y * y).sum()), 1e-9)))
    i = int(np.argmax(r))
    # Picos distintos com correlações iguais na precisão publicada, inclusive nos limites.
    if r[i] <= .3 or any(j != i and round(v, 3) == round(r[i], 3)
                         and (j == 0 or v >= r[j - 1]) and (j == len(r) - 1 or v >= r[j + 1])
                         for j, v in enumerate(r)):
        return None, round(r[i], 3)
    f = 0.
    if 0 < i < len(r) - 1 and (d := r[i - 1] - 2 * r[i] + r[i + 1]) < 0:
        f = float(np.clip(.5 * (r[i - 1] - r[i + 1]) / d, -.5, .5))
    return round((i + ini + f) * 1000 / fps, 1), round(r[i], 3)


def _curva32(x, k=32):
    x = np.interp(np.linspace(0, 1, k), np.linspace(0, 1, len(x)), x)
    return [round(float(y), 3) for y in x / max(x.mean(), 1e-6)]


def _carrega(Rb, dirs, fps, volta):
    """Quanto do giro da base cada trecho da cadeia leva no MUNDO, e com que atraso: 1 = colado, 0 = fica parado no espaço, >1 = amplia. -> [[parte, ms, correlação] raiz, meio, ponta]"""
    n, k = len(Rb), dirs.shape[1]
    from .esqueleto import giro_entre, orto, unit
    M = orto(Rb.mean(0)[None])[0]
    S = np.einsum('nij,kj->nik', Rb, M)                                           # giro desde a média
    fi = np.stack([S[:, 2, 1] - S[:, 1, 2], S[:, 0, 2] - S[:, 2, 0], S[:, 1, 0] - S[:, 0, 1]], -1) / 2
    fi = fi - fi.mean(0)
    r = []
    m = max(2, int(round(.4 * fps)))
    m = min(m, max(2, int(volta))) if volta else m
    m = max(0, min(m, n - 6))                                                     # clipe curto
    for q in (0, (k - 1) // 2, k - 1):
        y = dirs[:, q] - dirs[:, q].mean(0)
        x = np.cross(fi, dirs[:, q].mean(0))
        if np.abs(x).max() < .01 or np.abs(y).max() < .01:
            r.append(None)
            continue
        melhor = (0, 0, 0)
        for l in range(-2, m + 1):
            a, b = (np.roll(x[:-1], l, 0), y[:-1]) if volta else (x[max(0, -l):n - max(0, l)], y[max(0, l):n - max(0, -l)])
            if len(a) < 6:
                continue
            a, b = a - a.mean(0), b - b.mean(0)
            xy, xx, yy = (a * b).sum(), (a * a).sum(), (b * b).sum()
            c = xy / max(np.sqrt(xx * yy), 1e-9)
            if c > melhor[2]:
                melhor = (xy / max(xx, 1e-9), l * 1000 / fps, c)
        r.append([round(float(z), 3) for z in melhor])
    return r


def medir_forma(X, raiz=None, max_atraso=15, quadros=60):
    """Régua de corpo mole (tentáculo, cauda, língua): quanto a FORMA muda, não quanto a peça se desloca.

    X: (n quadros, k+1 pontos raiz->ponta). raiz: (n, 3, 3) giro do corpo que segura a cadeia, para não contar o giro dele.
    A dobra de cada junta interna é um vetor (2 eixos) num referencial transportado ao longo da própria cadeia: não muda
    se a peça girar ou andar inteira. Devolve:
      dobra      graus médios de dobra por junta (a curvatura)
      amplitude  quanto a dobra de cada junta varia (2x o p95 do desvio da média, graus)
      troca      graus por quadro que a dobra muda (p50)
      atraso     quadros entre uma junta e a seguinte (>0 = a onda vai da raiz à ponta) e a correlação desse ajuste
      forma      % do comprimento: distância média entre a forma de cada quadro e a mais diferente dela, já alinhadas
    """
    X = np.asarray(X, float)
    n, k = len(X), X.shape[1] - 1
    if raiz is not None:
        X = np.einsum('nji,nkj->nki', raiz, X - X[:, :1])
    d = unit(np.diff(X, axis=1))
    ref = np.tile([1., 0, 0], (n, 1)) if abs(d[:, 0, 0].mean()) < .9 else np.tile([0, 1., 0], (n, 1))
    ref = unit(ref - d[:, 0] * (ref * d[:, 0]).sum(-1, keepdims=True))
    K = np.zeros((n, k - 1, 2))
    for j in range(1, k):
        a, b = d[:, j - 1], d[:, j]
        v, c = np.cross(a, b), (a * b).sum(-1, keepdims=True)
        ang = np.arccos(np.clip(c, -1, 1))
        eixo = v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)
        K[:, j - 1] = np.degrees(ang) * np.c_[(eixo * ref).sum(-1), (eixo * np.cross(a, ref)).sum(-1)]
        G = giro_entre(a, b)                                    # o referencial segue a cadeia sem torcer
        ref = np.einsum('nij,nj->ni', G, ref)
    D = K - K.mean(0)
    amp = 2 * np.percentile(np.linalg.norm(D, axis=-1), 95, axis=0)
    troca = np.percentile(np.linalg.norm(np.diff(K, axis=0), axis=-1), 50, axis=0) if n > 1 else 0 * amp
    atraso, corr = [], []
    m = min(max_atraso, n // 3)
    lags = []
    for q in range(-m, m + 1):                                  # todas as juntas de uma vez
        a, b = D[max(0, -q):n - max(0, q), :-1], D[max(0, q):n - max(0, -q), 1:]
        lags.append((a * b).sum((0, 2)) / np.maximum(1e-9, np.sqrt((a * a).sum((0, 2)) * (b * b).sum((0, 2)))))
    for j in range(k - 2):
        r = [x[j] for x in lags]
        i = int(np.argmax(r))
        fino = 0.
        if 0 < i < len(r) - 1 and (den := r[i - 1] - 2 * r[i] + r[i + 1]) < 0:
            fino = .5 * (r[i - 1] - r[i + 1]) / den
        atraso.append(i - m + fino)
        corr.append(r[i])
    # forma no referencial de cada quadro: melhor rotação (Kabsch) entre pares de quadros
    Y = X - X.mean(1, keepdims=True)
    q = np.unique(np.linspace(0, n - 1, min(n, quadros)).astype(int)) if quadros < 60 else np.arange(0, n, max(1, n // 60))
    u, _, v = np.linalg.svd(np.einsum('aki,bkj->abij', Y[q], Y[q]))
    u[..., :, 2] *= np.sign(np.linalg.det(u @ v))[..., None]
    dif = np.linalg.norm(np.einsum('aki,abij->abkj', Y[q], u @ v) - Y[q][None], axis=-1).mean(-1)
    comp = np.linalg.norm(np.diff(X, axis=1), axis=-1).sum(1).mean()
    return dict(dobra=np.linalg.norm(K, axis=-1).mean(0), amplitude=amp, troca=np.asarray(troca), atraso=np.array(atraso), corr=np.array(corr),
                forma=float(100 * dif.max(1).mean() / comp), comprimento=float(comp))


def medir_forma_(X):
    return medir_forma(X, quadros=20)                                             # a forma mais diferente entre 20 quadros: 9x mais rápido que entre 60


def _cadeias(E, W, fps, cadeias, alt, fecha, volta, blocos=None):
    from .esqueleto import giro_entre, orto, unit, quat, unit
    q95 = lambda x: float(np.percentile(x, 95))
    n, r, sinais, mexe = len(W), [], [], []
    for c, base in cadeias:
        Rb = orto(W[:, base, :3, :3] @ E.bind[base, :3, :3].T)
        P = W[:, c][..., :3, 3]
        comp = float(np.linalg.norm(np.diff(E.bind[c, :3, 3], axis=0), axis=-1).sum())
        if comp < .03 or not np.isfinite(P).all() or np.linalg.norm(np.diff(P, axis=1), axis=-1).min() < 1e-5:         # encolhida a zero: escondida neste clipe
            sinais.append(None)
            continue
        D = np.einsum('nji,nkj->nki', Rb, P - P[:, :1])                          # no referencial da base
        y = D[:, [len(c) // 2, -1]] / np.maximum(np.linalg.norm(D[:, [len(c) // 2, -1]], axis=-1, keepdims=True), 1e-6)
        ponta = np.linalg.norm(np.diff(D[:, -1], axis=0), axis=-1) / comp * fps    # comprimentos por segundo, sem a carona
        qb = quat(Rb)
        wb = _giro(qb[:, None])[:, 0] * fps
        ab = np.gradient(np.einsum('nji,nj->ni', Rb, np.gradient(P[:, 0], axis=0) * fps), axis=0) * fps / comp
        alfa = np.gradient(np.r_[wb, wb[-1:]], axis=0) * fps
        dirs = unit(np.diff(np.einsum('nji,nkj->nki', Rb, P), axis=1))
        g = np.degrees(np.arccos(np.clip((dirs[1:] * dirs[:-1]).sum(-1), -1, 1))) * fps          # graus/s de cada gomo, visto da base
        k = np.linspace(0, dirs.shape[1] - 1, 5)
        prende = lambda x: [round(float(np.interp(i, np.arange(len(x)), x)), 1) for i in k]
        d = dict(gomos=len(c), comp=round(comp / alt, 3), giro=prende(g.mean(0)), giro95=prende(np.percentile(g, 95, axis=0)), ponta=round(float(ponta.mean()), 3), ponta95=round(q95(ponta), 3))
        d['amp'] = prende(np.degrees(np.arccos(np.clip((dirs * unit(dirs.mean(0))).sum(-1), -1, 1))).std(0) * 1.0 + np.degrees(np.arccos(np.clip((dirs * unit(dirs.mean(0))).sum(-1), -1, 1))).mean(0))
        if len(c) >= 4:
            f = medir_forma_(np.einsum('nji,nkj->nki', Rb, P))
            bom = f['corr'] > .4
            d.update(dobra=prende(f['dobra']), varia=prende(f['amplitude']), atraso=round(float(np.median(f['atraso'][bom]) * 1000 / fps), 1) if bom.any() else None, onda=round(float(bom.mean()), 2), forma=round(f['forma'], 1))
        eb = np.linalg.norm(wb, axis=-1) * comp + np.linalg.norm(np.diff(P[:, 0], axis=0), axis=-1) * fps               # quanto a base arrasta a cadeia
        d['segue'] = _defasa(eb, ponta, fps, volta)
        d['base'] = round(float(np.degrees(np.linalg.norm(wb, axis=-1)).mean()), 1)
        d['propria'] = round(float(ponta.mean() * comp / max(ponta.mean() * comp + eb.mean(), 1e-6)), 3)                 # movimento próprio / (próprio + carona)
        if not fecha:
            alto = [np.flatnonzero(x > .25 * x.max()) for x in (eb, ponta)]
            d['persiste'] = round((alto[1][-1] - alto[0][-1]) * 1000 / fps) if min(map(len, alto)) else None
            if blocos is not None and d['persiste'] is not None:
                ultimos = {}
                for nome, indices in zip(('base', 'ponta'), alto):
                    lacunas = np.flatnonzero(np.diff(indices) > 1)
                    inicio = int(indices[lacunas[-1]+1] if len(lacunas) else indices[0])
                    fim = int(indices[-1])
                    ultimos[nome] = dict(inicio=inicio, fim=fim, isolado=inicio == fim)
                blocos[E.nomes[c[0]]] = ultimos
        gira = lambda M: np.einsum('nji,nj->ni', M, P[:, -1] - P[:, 0]) / comp
        d['rumo'] = [round(float(x), 3) for x in gira(np.tile(np.eye(3), (n, 1, 1))).mean(0)]
        d['curva'] = _curva32(ponta)
        d['carrega'] = _carrega(Rb, unit(np.diff(P, axis=1)), fps, volta)
        r.append({'nome': E.nomes[c[0]], **d})
        s = np.r_[wb, wb[-1:]]
        sinais.append((np.c_[alfa, ab], y, bool(fecha)))
        mexe.append(y[:, 1] - y[:, 1].mean(0))
    if len(mexe) > 1:
        c = [abs(np.corrcoef(a @ np.linalg.svd(a, full_matrices=False)[2][0], b @ np.linalg.svd(b, full_matrices=False)[2][0])[0, 1]) for i, a in enumerate(mexe) for b in mexe[:i] if a.std() > 1e-3 and b.std() > 1e-3]
        return r, sinais, round(float(np.nanmean(c)), 3) if c else None
    return r, sinais, None


def _so_cadeias(E, W, fps, cadeias):
    """Quem não tem corpo de gente (Vel'Koz, Zac): só os apêndices"""
    n = len(W)
    if n < 8 or not cadeias:
        return None
    fecha = np.linalg.norm(W[0, :, :3, 3] - W[-1, :, :3, 3], axis=-1).max() < .03 * max(np.ptp(E.bind[:, 2, 3]), .3)
    r = dict(n=n, fps=round(fps, 2), s=round((n - 1) / fps, 3), ciclo=bool(fecha))
    r['cadeias'], sinais, r['entre_cadeias'] = _cadeias(E, W, fps, cadeias, max(np.ptp(E.bind[:, 2, 3]), .3), fecha, None)
    return r, sinais


def _corr(a, b):
    a, b = a - a.mean(), b - b.mean()
    return float((a * b).sum() / max(np.sqrt((a * a).sum() * (b * b).sum()), 1e-9))


def _liso(P, fps):
    """P (n,k,3) -> LDLJ médio das pontas em janelas de meio segundo, pesado pela rapidez."""
    v = np.diff(P, axis=0) * fps
    j = np.diff(v, 2, axis=0) * fps ** 2
    L = max(6, min(len(v), int(round(fps / 2))))
    s, soma, peso = np.linalg.norm(v, axis=-1), 0., 0.
    for i in range(0, max(1, len(v) - L + 1), max(1, L // 3)):
        pico = s[i:i + L].max(0)
        T = min(L, len(v) - i) / fps
        J = (j[i:i + L - 2] ** 2).sum(-1).sum(0) / fps * T ** 3 / np.maximum(pico, 1e-6) ** 2
        w = pico * (pico > 5)                                   # quase parado não tem forma para medir
        soma, peso = soma - (np.log(np.maximum(J, 1e-3)) * w).sum(), peso + w.sum()
    return soma / peso if peso else np.nan


def qualidade(E, W, fps, cadeias, contra=None):
    """W (n,J,4,4) em metros. -> ({medida: valor}, energia do corpo por quadro). contra: energia do mesmo clipe da Riot."""
    p = partes_com_reserva(E)
    q = p.get('quadril')
    if q is None or len(p) < 7 or len(W) < 8:
        return None
    z = E.bind[list(p.values()), 2, 3]
    X = W[..., :3, 3] / max(np.ptp(z), .3) * 100                # % da altura do pé à cabeça
    B = orto(W[:, q, :3, :3])
    pontas = [i for k, i in p.items() if k != 'quadril']
    r = {}
    dentro = np.einsum('nji,nkj->nki', B, X[:, pontas] - X[:, [q]])
    atua = np.linalg.norm(np.diff(dentro, axis=0), axis=-1)
    r['corpo'] = atua.mean() * fps
    mundo = np.linalg.norm(np.diff(X[:, [q] + pontas], axis=0), axis=-1)
    energia = mundo.mean(1)
    if cadeias:
        s = []
        for c in cadeias:
            base = int(E.pai[c[0]])
            b = orto(W[:, base, :3, :3])
            ponta = X[:, c[len(c) // 2:]]
            visto = np.linalg.norm(np.diff(np.einsum('nji,nkj->nki', b, ponta - X[:, [base]]), axis=0), axis=-1)
            s.append(np.minimum(visto, np.linalg.norm(np.diff(ponta, axis=0), axis=-1)).mean(1))         # de carona no corpo ou cravada no chão, não está agindo
        s = np.mean(s, 0)
        r['mando'] = atua.mean() / max(atua.mean() + s.mean(), 1e-6)
        c = [_corr(energia[:len(energia) - l], s[l:]) for l in range(0, min(9, len(s) - 5))]
        r['segue'], r['atraso'] = max(c), int(np.argmax(c))
    ext = [p[k] for k in ('cabeca', 'maoE', 'maoD', 'peE', 'peD') if k in p]
    r['liso'] = _liso(X[:, ext], fps)
    v = np.diff(X[:, ext], axis=0)
    s = np.linalg.norm(v, axis=-1)
    w = np.minimum(s[1:], s[:-1])
    ang = np.degrees(np.arccos(np.clip((v[1:] * v[:-1]).sum(-1) / np.maximum(s[1:] * s[:-1], 1e-9), -1, 1)))
    r['quebra'] = float((ang * w).sum() / max(w.sum(), 1e-9))
    o = np.sort(energia)
    n = len(o)
    r['contraste'] = float((2 * np.arange(1, n + 1) - n - 1) @ o / max(n * o.sum(), 1e-9))
    r['estalo'] = float(energia.max() / max(energia.mean(), 1e-6))
    g = [atua[:, [pontas.index(p[k]) for k in ks if k in p]].mean(1) for ks in (('peito',), ('cabeca',), ('maoE',), ('maoD',), ('peE',), ('peD',)) if any(k in p for k in ks)]
    r['juntos'] = float(np.mean([_corr(a, b) for i, a in enumerate(g) for b in g[:i]]))
    pes = [p[k] for k in ('peE', 'peD') if k in p]
    if pes:
        f = X[:, pes]
        apoio = (f[1:, :, 2] < f[..., 2].min(0) + 3) & (f[:-1, :, 2] < f[..., 2].min(0) + 3)
        d = np.diff(f[..., :2], axis=0)
        e = []
        for k in range(len(pes)):                               # pé de apoio só tem dois estados certos: parado, ou levado pelo chão que corre (velocidade constante)
            x = d[apoio[:, k], k]
            r_ = np.linalg.norm(x, axis=-1)
            leva = np.median(x[r_ > .5 * r_.max()], 0) if len(x) and r_.max() > 0 else 0.
            e.append(np.minimum(r_, np.linalg.norm(x - leva, axis=-1)))
        e = np.concatenate(e)
        r['pé'] = float(e.mean()) if len(e) else np.nan
    if contra is not None:
        t = np.linspace(0, 1, 40)
        a, b = (np.interp(t, np.linspace(0, 1, len(x)), x) for x in (energia, contra))
        r['batida'] = max(_corr(a[max(0, k):40 + min(0, k)], b[max(0, -k):40 - max(0, k)]) for k in range(-2, 3))
    return {k: float(x) for k, x in r.items()}, energia


def esticamento(E, W):
    """{membro: comprimento/repouso por quadro (n,)}: 'braco_l', ..., 'tronco', 'pescoco', e 'mao_l'/'cabeca' = tamanho (média das escalas do osso)."""
    o, r = achar(E), {}
    if o is None:
        return None
    d = lambda a, b: np.linalg.norm(W[:, o[a], :3, 3] - W[:, o[b], :3, 3], axis=1) / max(1e-6, np.linalg.norm(E.bind[o[a], :3, 3] - E.bind[o[b], :3, 3]))
    esc = lambda i: np.linalg.norm(W[:, i, :3, :3], axis=1).mean(1) / np.linalg.norm(E.bind[i, :3, :3], axis=0).mean()
    for k, (a, b) in MEMBROS.items():
        for l in 'lr':
            if f'{b}_{l}' in o and o[f'{b}_{l}'] is not None:
                r[f'{k}_{l}'] = d(f'{a}_{l}', f'{b}_{l}')
    c, i = [], o['pescoco']                                                       # a coluna é medida pela soma dos gomos: dobrar não encurta
    while i >= 0 and i != o['quadril']:
        c.append(i); i = E.pai[i]
    c.append(o['quadril'])
    f = lambda M: sum(np.linalg.norm(M[..., a, :3, 3] - M[..., b, :3, 3], axis=-1) for a, b in zip(c, c[1:]))
    r['tronco'] = f(W) / f(E.bind)
    for l in 'lr':
        r[f'mao_{l}'] = esc(o[f'mao_{l}'])
    r['cabeca'] = esc(o['cabeca'])
    return r


def fator(E, W, k, nome):
    """O fator de distorção de um membro: {estica, q, achata, qa, dura, vel, junto}.

    estica/achata: maior e menor tamanho (1 = repouso) e o quadro; dura: quadros acima da metade do pico; vel: cm por quadro da ponta do membro, no quadro do pico e nos dois vizinhos;
    junto: correlação entre tamanho e velocidade da ponta (o esticão que serve ao movimento anda junto com ela; o que não anda é defeito)."""
    o, (m, _, l) = achar(E), nome.rpartition('_')
    i = o.get(f'{PONTA[m]}_{l}') if m in PONTA else o['pescoco']
    x = W[:, i, :3, 3]
    v = np.r_[0, np.linalg.norm(np.diff(x, axis=0), axis=1)] * 100
    q, d = int(k.argmax()), k - 1
    return dict(estica=float(k.max()), q=q, achata=float(k.min()), qa=int(k.argmin()), dura=int((d > d.max() / 2).sum()) if d.max() > .03 else 0, vel=float(v[max(0, q - 1):q + 2].max()),
                junto=float(np.corrcoef(d, v)[0, 1]) if np.ptp(d) > .01 and np.ptp(v) > 1 else 0.)
