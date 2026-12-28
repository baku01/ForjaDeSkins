"""Cinemática de UM clipe em números (sem ler disco): corpo, centro de massa, marcha, golpe, continuidade, deformação e cadeias.

Unidades: % da altura do personagem (pé -> cabeça, em repouso), graus e segundos. Referencial: frente -Y, esquerda +X, alto +Z.
Toda derivada sai do sinal alisado por uma gaussiana de 33 ms (um quadro a 30 fps): sem isso, a terceira e a quarta derivadas medem o arredondamento do arquivo, não o movimento.
O que cada número quer dizer está em `dicionario.py`; número sem verbete lá não entra no banco (`./f testar`).
"""
import re
import numpy as np
from .. import medidas as es
from ..anatomia import corpo, tipo_apendice
from ..deformacoes import tempo
from ..esqueleto import orto, quat, para_interno
from ..medidas import _liso

SIGMA = 1 / 30                                                                    # s
PONTAS = ('cabeca', 'mao_l', 'mao_r', 'pe_l', 'pe_r', 'cotovelo_l', 'cotovelo_r', 'joelho_l', 'joelho_r')
GOLPES = ('ataque', 'critico', 'magia')
MARCHAS = ('anda', 'corre', 'corre_rapido')


def pe_a_cabeca(E, C):
    """Do pé à cabeça em repouso, em metros; zero se não há osso de cabeça"""
    pes, topo = [C[k] for k in ('pe_l', 'pe_r') if k in C], C.get('cabeca')
    return float(E.bind[topo, 2, 3] - min([E.bind[i, 2, 3] for i in pes] or [0])) if topo is not None else 0.


def ossos(E, C):
    """Comprimento dos ossos do pé à cabeça (m): perna (pé, joelho, coxa) e, de onde as coxas nascem, coluna e pescoço ("bacia" não serve: em esqueleto antigo é a cintura). É o corpo esticado: não depende da pose de repouso. None sem perna ou cabeça, ou se o esqueleto não liga uma à outra."""
    P = E.bind[:, :3, 3]
    d = lambda a, b: float(np.linalg.norm(P[a] - P[b]))
    lados = [l for l in ('_l', '_r') if 'pe' + l in C and 'joelho' + l in C]
    coxa = {l: int(C.get('coxa' + l, E.pai[C['joelho' + l]])) for l in lados}
    if not lados or 'cabeca' not in C or E.pai[coxa[lados[0]]] < 0:
        return None
    L = [d(C['pe' + l], C['joelho' + l]) + d(C['joelho' + l], coxa[l]) for l in lados]
    sobe = lambda i: [i] if E.pai[i] < 0 else [i, *sobe(int(E.pai[i]))]
    a, b = sobe(C['cabeca']), sobe(int(E.pai[coxa[lados[0]]]))
    x = next((i for i in a if i in set(b)), None)                                  # bacia e coluna podem ser irmãs: o caminho passa pelo ancestral comum
    if x is None:
        return None
    return float(np.mean(L)) + sum(d(p, q) for v in (a[:a.index(x) + 1], b[:b.index(x) + 1]) for p, q in zip(v, v[1:]))


def _topo(massa, so=None):
    """Altura abaixo da qual estão 98% da malha; so: só a presa a estes ossos"""
    q = np.arange(len(massa.P)) if so is None else np.flatnonzero(so[massa.dono])
    if not len(q):
        return 0.
    o = q[np.argsort(massa.P[q, 2])]
    c = massa.area[o].cumsum()
    return float(massa.P[o, 2][min(np.searchsorted(c, .98 * c[-1]), len(o) - 1)])


def regua(E, C, massa, bipede):
    """(o que se mede, vezes quanto) para o campeão inteiro, decidido na skin padrão.
    Quem anda com dois pés: o comprimento dos ossos, que é 1,01 vez a altura em pé no campeão do meio e não encolhe em quem descansa agachado (Wukong, Kha'Zix); cabeção (yordle) conta 80% do topo do crânio, se for mais: só a malha presa ao próprio osso da cabeça, porque cabelo, chapéu e arma têm osso deles (o lança-foguetes do Heimerdinger é filho da cabeça). Sem degrau entre um caso e outro.
    Os outros: do pé à cabeça em repouso; cabeça a menos de 55% do topo da malha (bola, serpente), 80% do topo."""
    b = ossos(E, C) if bipede else None
    if b and b > .1:
        return 'ossos', max(1., .8 * _topo(massa, np.arange(len(E.pai)) == C['cabeca']) / b) if massa is not None else 1.
    b = pe_a_cabeca(E, C)
    if b <= .1:
        return None
    m = _topo(massa) if massa is not None else 0
    return 'pe', 1. if b > .55 * m else .8 * m / b


def altura(E, C, massa=None, regua=None):
    """Tamanho do corpo (m), a unidade de tudo o que se mede em %. regua: a do campeão (`extrair.regua`), a mesma em todas as skins: nem chapéu, nem arma, nem pose de repouso mudam a unidade. Sem ela (bicho sem cabeça, modelo solto), vale o repouso desta malha."""
    if regua:
        b = ossos(E, C) if regua[0] == 'ossos' else pe_a_cabeca(E, C)
        if b and b > .1:
            return b * regua[1]
    h = pe_a_cabeca(E, C)
    if massa is None:
        return h if h > .1 else float(max(np.ptp(E.bind[E.infl if len(E.infl) else slice(None), 2, 3]), .1))
    m = _topo(massa)
    return h if h > .55 * m else max(.8 * m, .1)


class Massa:
    """Quanto pesa cada osso: a área da malha que ele carrega (o personagem é uma casca; sem densidade, área é a melhor pista) e onde fica o centro dela."""

    def __init__(self, E, skn, esconde=()):
        v, x = skn['v'], skn['idx'].reshape(-1, 3)
        some = {n.lower() for n in esconde}
        x = np.concatenate([skn['idx'][i0:i0 + ni].reshape(-1, 3) for n, _, _, i0, ni in skn['subs'] if n.lower() not in some] or [x])
        P = para_interno(v['p'])
        area = np.linalg.norm(np.cross(P[x[:, 1]] - P[x[:, 0]], P[x[:, 2]] - P[x[:, 0]]), axis=1) / 2
        a = np.zeros(len(v))
        for k in range(3):
            np.add.at(a, x[:, k], area / 3)
        O = E.infl[np.minimum(v['b'].astype(int), len(E.infl) - 1)]
        w = v['w'] * a[:, None]
        J = len(E)
        m = np.bincount(O.ravel(), w.ravel(), J)
        c = np.stack([np.bincount(O.ravel(), (w * P[:, [k]]).ravel(), J) for k in range(3)], 1) / np.maximum(m, 1e-12)[:, None]
        self.m, self.vale = m / max(m.sum(), 1e-12), m > 1e-5 * m.sum()
        self.local = np.einsum('jab,jb->ja', E.inv, np.c_[c, np.ones(J)])
        self.P, self.dono, self.area = P, O[np.arange(len(v)), v['w'].argmax(1)], a
        self.O, self.w = O, v['w'] / np.maximum(v['w'].sum(1, keepdims=True), 1e-9)
        self._guarda = {}

    def pele(self, E, W, q):
        """Vértices q em cada quadro (n,q,3)"""
        M = W[:, self.O[q]] @ E.inv[self.O[q]]                                    # (n,q,4,4,4)
        return np.einsum('qk,nqkab,qb->nqa', self.w[q], M, np.c_[self.P[q], np.ones(len(q))])[..., :3]

    def sola(self, E, pe, alt):
        """[(osso, ponto no espaço do osso)]: ponta, calcanhar e os dois lados da sola em repouso. Vazio se o pé não tem malha embaixo."""
        if pe not in self._guarda:
            meu = np.zeros(len(E), bool)
            for i in range(len(E)):
                p = i
                while p >= 0 and p != pe:
                    p = int(E.pai[p])
                meu[i] = p == pe
            q = np.flatnonzero(meu[self.dono] & (self.area > 0))
            if len(q) >= 6:
                q = q[self.P[q, 2] < self.P[q, 2].min() + .03 * alt]
                q = [q[f(self.P[q, e])] for e in (0, 1) for f in (np.argmin, np.argmax)]
            self._guarda[pe] = [(int(self.dono[i]), E.inv[self.dono[i]] @ np.r_[self.P[i], 1.]) for i in q] if len(q) == 4 else []
        return self._guarda[pe]

    def palma(self, mao):
        """Até 40 vértices presos ao próprio osso da mão (dedo e arma têm osso deles)"""
        if ('palma', mao) not in self._guarda:
            q = np.flatnonzero((self.dono == mao) & (self.area > 0))
            self._guarda['palma', mao] = q[np.linspace(0, len(q) - 1, min(len(q), 40)).astype(int)] if len(q) >= 6 else q[:0]
        return self._guarda['palma', mao]

    def tronco(self, E, C):
        """Até 400 vértices presos aos ossos que ligam a bacia ao pescoço"""
        if 'tronco' not in self._guarda:
            acima, i = set(), C.get('quadril', -1)
            while i >= 0:
                acima.add(int(i))
                i = int(E.pai[i])
            o, p = [], int(C.get('pescoco', C.get('peito', -1)))
            while p >= 0 and p not in acima:                                       # bacia e coluna podem ser irmãs: sobe até o ancestral comum
                o.append(p)
                p = int(E.pai[p])
            q = np.flatnonzero(np.isin(self.dono, [*o[1:], C['quadril']]) & (self.area > 0)) if p >= 0 and len(o) > 1 else np.zeros(0, int)
            self._guarda['tronco'] = q[np.linspace(0, len(q) - 1, min(len(q), 400)).astype(int)] if len(q) >= 30 else q[:0]
        return self._guarda['tronco']

    def centro(self, W):
        """(n,3). Osso encolhido a zero (peça escondida) não pesa."""
        X = np.einsum('njab,jb->nja', W[:, self.vale], self.local[self.vale])[..., :3]
        m = self.m[self.vale] * (np.abs(np.linalg.det(W[:, self.vale][..., :3, :3])) > 1e-3)
        return np.einsum('nj,nja->na', m, X) / np.maximum(m.sum(1), 1e-9)[:, None]

    def raio(self, E, a, b):
        """Grossura do membro entre as juntas a e b: mediana da distância dos vértices de a até o eixo."""
        q = self.P[(self.dono == a) & (self.area > 0)]
        if len(q) < 6:
            return 0.
        p, d = E.bind[a, :3, 3], E.bind[b, :3, 3] - E.bind[a, :3, 3]
        t = np.clip((q - p) @ d / max(d @ d, 1e-9), 0, 1)
        return float(np.median(np.linalg.norm(q - p - t[:, None] * d, axis=1)))


def derivadas(X, fps, ciclo, ordem=4):
    """[x alisado, v, a, tranco, estalido (snap)] por diferença central. Ciclo emenda; clipe solto continua reto para fora das pontas."""
    s = SIGMA * fps
    k = max(1, int(np.ceil(3 * s)))
    p = k + ordem
    X = np.asarray(X, float)
    n = len(X)
    if ciclo and n > 3:
        Z = X[np.arange(-p, n + p) % (n - 1)]
    else:
        i = np.arange(1, p + 1)
        lim = np.minimum(i, n - 1)
        Z = np.concatenate([(2 * X[0] - X[lim])[::-1], X, 2 * X[-1] - X[n - 1 - lim]])
    g = np.exp(-.5 * (np.arange(-k, k + 1) / s) ** 2)
    g /= g.sum()
    x = sum(w * Z[i:len(Z) - 2 * k + i] for i, w in enumerate(g))
    r = [x]
    for _ in range(ordem):
        r.append((r[-1][2:] - r[-1][:-2]) * fps / 2)
    return [y[(len(y) - n) // 2:(len(y) - n) // 2 + n] for y in r]


def _p95(x):
    return float(np.percentile(x, 95)) if np.size(x) else None


def _norma(x):
    return np.linalg.norm(x, axis=-1)


def _seg(v, fps, piso):
    """Trechos entre paradas de uma curva de velocidade (n,) -> [(início, pico, fim)] em quadros. Cada trecho é um gesto."""
    r, n, i = [], len(v), 0
    minimos = [0] + [k for k in range(1, n - 1) if v[k] <= v[k - 1] and v[k] < v[k + 1]] + [n - 1]
    a = minimos[0]
    for b in minimos[1:]:
        p = a + int(np.argmax(v[a:b + 1]))
        if v[p] > piso and v[p] > 2 * max(v[a], v[b]) and b - a >= 3:
            r.append((a, p, b))
            a = b
        elif v[b] < .5 * v[p] or v[b] < v[a]:
            a = b if v[b] < v[a] or v[p] <= piso else a
    return r


def marcha(pes, fps, unidade=1., *, contatos=None):
    """pes: (n,2,3) ou (n,2,k,3): k pontos da sola de cada pé (ponta, calcanhar...), alturas e posições em % da altura -> dict da marcha na esteira (o clipe corre parado: o pé de apoio é levado para trás na velocidade do chão). None se não há esteira.
    O pé está no chão enquanto ALGUM ponto dele está: só com o tornozelo, que sobe muito antes de a ponta sair, até caminhada de gente parecia corrida."""
    pes = pes[:, :, None] if pes.ndim == 3 else pes
    x, v = derivadas(pes, fps, True, 1)
    n = len(pes) - 1                                                             # o último quadro repete o primeiro
    x, v = x[:n], v[:n]
    k = x.shape[2]
    m = x.mean(2)                                                                # o pé como um ponto só: para passada, largura e altura
    z0, sobe = x[..., 2].min((0, 2)), np.ptp(m[..., 2], axis=0)
    if sobe.max() < .5 or n < 6:
        return None
    baixo = x[..., 2] < (z0 + np.maximum((.35 if k == 1 else .15) * sobe, 1.))[:, None]
    vh = v[..., :2]
    q = vh[x[..., 2] < (z0 + np.maximum((.15 if k == 1 else .06) * sobe, .3))[:, None]]   # no fundo da subida o pé está no chão: é ele que diz a velocidade da esteira
    if len(q) < 3:
        return None
    esteira = np.median(q, 0)
    perto = q[_norma(q - esteira) < .5 * _norma(esteira)]
    esteira = np.median(perto, 0) if len(perto) >= 3 else esteira
    V = float(_norma(esteira))
    if V < 15:                                                                    # %/s: menos que isso não sai do lugar
        return None
    ponto = baixo & (_norma(vh - esteira) < .35 * V)
    apoio = ponto.any(2)
    if contatos is not None:
        contatos.update(esquerdo=apoio[:, 0], direito=apoio[:, 1])
    F = np.abs(np.fft.rfft((m[..., 1] - m[..., 1].mean(0)), axis=0)).sum(1)
    voltas = int(np.argmax(F[1:max(3, n // 6)]) + 1)
    T = n / fps / voltas
    lado = np.array([-esteira[1], esteira[0]]) / V
    px = m[..., :2] @ lado
    ok = apoio.any(0).all()
    fora = np.where(ponto, _norma(vh - esteira), np.inf).min(2)[apoio]
    return dict(passada=V * T, cadencia=2 / T, esteira=V, esteira_ms=V * unidade, apoio=float(apoio.mean()), duplo_apoio=float(apoio.all(1).mean()), voo=float((~apoio).all(1).mean()),
                largura_passo=float(abs(px[apoio[:, 0], 0].mean() - px[apoio[:, 1], 1].mean())) if ok else None, pe_altura=float(sobe.mean()), pe_desliza=float(np.median(fora) / V) if len(fora) else None,
                simetria_passo=float(np.corrcoef(m[:, 0, 1], np.roll(m[:, 1, 1], int(round(T * fps / 2))))[0, 1]) if np.ptp(m[:, 1, 1]) > 1 and np.ptp(m[:, 0, 1]) > 1 else None, passos_no_clipe=2 * voltas,
                esteira_dir=float(np.degrees(np.arctan2(esteira[0], esteira[1]))))


def _espectro(X, fps, ciclo):
    """Energia por frequência do que se mexe: (Hz dominante, Hz que contém 95%)"""
    x = X[:-1] if ciclo else X
    n = len(x)
    x = x - x.mean(0) if ciclo else (x - np.linspace(0, 1, n).reshape(-1, *[1] * (x.ndim - 1)) * (x[-1] - x[0]) - x[0])
    x = x - x.mean(0)
    P = (np.abs(np.fft.rfft(x.reshape(n, -1), axis=0)) ** 2).sum(1)
    P[0] = 0
    if P.sum() < 1e-6:
        return None, None
    f = np.fft.rfftfreq(n, 1 / fps)
    return float(f[P.argmax()]), float(f[min(np.searchsorted(P.cumsum(), .95 * P.sum()), len(f) - 1)])


def _trechos(m):
    """máscara -> [(primeiro, último)] de cada trecho verdadeiro seguido"""
    d = np.diff(np.r_[0, np.asarray(m, int), 0])
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1) - 1))


def _golpe(x, v, energia, fps):
    """Preparação, golpe e assentamento da mão que manda. x (n,3) e v (n,3) no referencial do quadril.
    bate = pico de velocidade. golpe = trecho em volta dele em que a mão anda no rumo do golpe a mais de 15 % do pico. recuo = do começo do afastamento ao começo do golpe.
    passa = do ponto mais longe até a primeira parada de 3 quadros ou mais; sem parada, vazio (voltar ao descanso não é passar do ponto)."""
    s = _norma(v)
    n, t = len(s), int(s.argmax())
    if s[t] < 40 or n < 8:
        return {}
    u = v[t] / s[t]
    a, w = (x - x[0]) @ u, v @ u
    fora = np.flatnonzero(w < .15 * s[t])
    ini = int(fora[fora < t][-1] + 1) if (fora < t).any() else 0
    fim = int(fora[fora > t][0] - 1) if (fora > t).any() else n - 1
    i = int(a[:t + 1].argmin())
    f = t + int(np.argmax(a[t:]))
    recuo = float(-min(0, a[i]))
    comeca = int(np.flatnonzero(a[:i + 1] >= -.1 * recuo)[-1]) if recuo > 1 else ini
    e = energia / max(energia.max(), 1e-9)
    te = int(e.argmax())
    maior = lambda T: float(max([q - p + 1 for p, q in T] or [0]) * 1000 / fps)
    vivo = np.flatnonzero(e[te:] > .15)
    para = [(p, q) for p, q in _trechos(s < .1 * s[t]) if q >= f and q - max(p, f) >= 2]
    return dict(bate_ms=t * 1000 / fps, golpe_em=t / (n - 1), golpe_ms=(fim - ini + 1) * 1000 / fps, antecipa=recuo, antecipa_ms=max(0, ini - comeca) * 1000 / fps, antecipa_rel=float(recuo / max(a[f] - a[i], 1e-6)), avanca=float(a[f] - a[i]),
                passa=float(max(0, a[f] - np.median(a[max(para[0][0], f):para[0][1] + 1]))) if para else None, segura_ms=maior(_trechos(e[:te + 1] < .15)), segura_depois_ms=maior([(p, q) for p, q in _trechos(e[te:] < .15) if te + q < n - 1]),
                assenta_ms=float((vivo[-1] if len(vivo) else 0) * 1000 / fps), pico_dura_ms=float((s > .5 * s[t]).sum() * 1000 / fps), golpe_vel=float(s[t]))


def _curto(r):
    """Arredonda para 5 algarismos e troca o que não é número por vazio."""
    return {k: (None if isinstance(v, (float, np.floating)) and not np.isfinite(v) else float(f'{v:.5g}') if isinstance(v, (float, np.floating)) else int(v) if isinstance(v, (np.integer, np.bool_, bool)) else v) for k, v in r.items()}


def _fecha(X, g0):
    """X (n,j,3) das juntas que mexem na pele, g0: giro entre a última e a primeira pose -> (é ciclo?, foi gravado sem repetir o primeiro quadro?).
    Fecha quando o vão é desprezível (1 % da altura e 3°) ou bem menor (0,4) que o passo normal entre quadros. Sem repetição: o vão é UM passo, no rumo em que o corpo já ia."""
    n = len(X)
    if n < 6:
        return False, False
    vao = X[0] - X[-1]
    v, p = _norma(vao).mean(), _norma(np.diff(X, axis=0)).mean()
    if v < 1. and np.percentile(g0, 95) < 3 or v < .4 * p:
        return True, False
    d = (X[1] - X[0] + X[-1] - X[-2]) / 2
    passo = _norma(d).mean()
    if passo > .3 and .5 * passo < v < 1.6 * passo and _norma(vao - d).mean() < .5 * passo:
        return True, True
    return False, False


def clipe(E, W, R, fps, cat, C, alt, massa=None, cad=(), raios=None, unidade=100., bruto=None):
    """W (n,J,4,4) global em metros; R (n,J,4) local do arquivo. -> (medidas, [cadeias], por osso (J,K), sinais das cadeias para ajustar a lei da mola). cat: categoria (decide golpe e marcha).
    bruto: dict que recebe o que não cabe numa coluna do banco, hoje as chaves `ESTICA` de `_estica`."""
    n, J = W.shape[:2]
    X = W[..., :3, 3] / alt * 100
    usa = np.zeros(J, bool)
    usa[E.infl] = True
    vivo = usa & (_norma(np.diff(X, axis=0)).max(0) < 1e4 if n > 1 else True)
    fecha0 = float(_norma(X[0] - X[-1])[usa].max()) if n > 1 else 0.
    g0 = es.entre(R[0], R[-1])[usa]
    ciclo, sem_repetir = _fecha(X[:, usa], g0)
    if sem_repetir:                                                               # ciclo gravado sem repetir o primeiro quadro no fim: aqui ele volta
        W, R, X = (np.concatenate([y, y[:1]]) for y in (W, R, X))
        n += 1
    r = dict(n=n, fps=fps, s=(n - 1) / fps, ciclo=ciclo, sem_repetir=int(sem_repetir), emenda_c0=fecha0, juntas=int(usa.sum()), altura=alt)
    if n < 3:
        return _curto(r), [], None, []
    x, v, a, j, s4 = derivadas(X, fps, ciclo)
    # por osso --------------------------------------------------------------------------------------------------------------
    R = R * np.where(np.cumprod(np.r_[np.ones((1, J)), np.where((R[1:] * R[:-1]).sum(-1) < 0, -1., 1.)], axis=0) < 0, -1., 1.)[..., None]
    wl = np.degrees(es._giro(R)) * fps                                            # giro local, graus/s
    wn = _norma(wl)
    f = np.unique(np.linspace(0, n - 1, min(n, 40)).astype(int))
    rom = np.degrees(2 * np.arccos(np.clip(np.abs(np.einsum('aji,bji->abj', R[f], R[f])).min((0, 1)), 0, 1)))
    esc = np.cbrt(np.abs(np.linalg.det(W[..., :3, :3] @ E.inv[:, :3, :3])))
    comp0 = _norma(E.bind[:, :3, 3] - E.bind[E.pai, :3, 3]) * (E.pai >= 0)
    comp = _norma(W[..., :3, 3] - W[..., :3, 3][:, E.pai]) * (E.pai >= 0)
    est = np.where(comp0 > .02 * alt, comp / np.maximum(comp0, 1e-6), 1.)
    al = np.degrees(derivadas(np.radians(wl), fps, ciclo, 1)[1]) if len(wl) > 3 else wl * 0
    ossos = np.stack([_norma(v).mean(0), np.percentile(_norma(v), 95, 0), np.percentile(_norma(a), 95, 0), np.sqrt((_norma(j) ** 2).mean(0)), np.sqrt((_norma(s4) ** 2).mean(0)), wn.mean(0), np.percentile(wn, 95, 0), np.percentile(_norma(al), 95, 0), rom,
                      est.min(0), est.max(0), esc.min(0), esc.max(0), np.ptp(X[..., 2], axis=0)], 1)
    mexe = usa & (rom > .5)
    r.update(juntas_mexem=int(mexe.sum()), giro_medio=float(wn[:, usa].mean()), giro_p95=_p95(wn[:, usa]), giro_acel_p95=_p95(_norma(al)[:, usa]), rom_medio=float(rom[usa].mean()))
    # corpo -----------------------------------------------------------------------------------------------------------------
    q = C.get('quadril')
    ext = [C[k] for k in PONTAS if k in C]
    corpo_ok = q is not None and len(ext) >= 4
    r['corpo_ok'] = int(corpo_ok)
    if not corpo_ok:
        ext, q = [i for i in np.flatnonzero(usa)][:40], int(np.flatnonzero(usa)[0]) if q is None else q
    G = orto(W[:, q, :3, :3] @ E.bind[q, :3, :3].T)
    L = np.einsum('nji,nkj->nki', G, X[:, ext] - X[:, [q]])
    lx, lv, la, lj, ls = derivadas(L, fps, ciclo)
    sv = _norma(lv)
    mundo = _norma(v[:, ext + [q]]).mean(1)
    energia = sv.mean(1)
    pico = max(float(np.percentile(energia, 95)), 1e-6)
    r.update(vel=float(energia.mean()), vel_p95=_p95(sv), vel_mundo=float(mundo.mean()), acel_p95=_p95(_norma(la)), tranco_rms=float(np.sqrt((lj ** 2).sum(-1).mean())), tranco_p95=_p95(_norma(lj)), snap_p95=_p95(_norma(ls)), snap_rms=float(np.sqrt((ls ** 2).sum(-1).mean())),
             contraste=float((2 * np.arange(1, n + 1) - n - 1) @ np.sort(energia) / max(n * energia.sum(), 1e-9)), estalo=float(energia.max() / max(energia.mean(), 1e-6)), parado_vivo=float(((energia < .2 * pico) & (energia > .01 * pico)).mean()),
             congela=float((_norma(np.diff(X[:, usa], axis=0)).max(1) < .02).mean()), abertura=float((np.ptp(X[:, ext, 0], axis=1) * np.ptp(X[:, ext, 2], axis=1)).mean() / 1e4), abertura_varia=float(np.ptp(np.ptp(X[:, ext, 0], axis=1) * np.ptp(X[:, ext, 2], axis=1)) / 1e4))
    r['liso'] = float(_liso(X[:, ext], fps)) if n >= 8 else None
    # continuidade: o maior degrau entre quadros vizinhos, sem alisar (é o arquivo que se julga)
    d1 = np.diff(X[:, ext], axis=0) * fps
    if ciclo:
        d1 = np.r_[d1, d1[:1]]
    d2 = np.diff(d1, axis=0) * fps
    d3 = np.diff(d2, axis=0)
    base = max(float(np.percentile(_norma(d1), 95)), 1e-6)
    r.update(c0_salto=float(_norma(d1).max() / fps), c1_salto=float(_norma(d2).max() / fps), c2_salto=float(_norma(d3).max()) if len(d3) else None, c1_rel=float(_norma(d2).max() / fps / base) if base > 3 else None)
    if ciclo:
        e1 = d1[-1] - d1[-2]
        r.update(emenda_c1=float(_norma(e1).max()), emenda_rel=float(_norma(e1).max() / max(np.percentile(_norma(np.diff(d1, axis=0)), 95), 1e-6)) if base > 3 else None, emenda_giro=float(np.percentile(g0, 95)))
    r['freq_dominante'], r['freq_95'] = _espectro(L, fps, ciclo)
    # formas de velocidade: cada gesto de cada ponta, entre duas paradas
    S = [(sv[a_:c_ + 1, k], (p_ - a_) / (c_ - a_), (c_ - a_) / fps, L[a_:c_ + 1, k]) for k in range(len(ext)) for a_, p_, c_ in _seg(sv[:, k], fps, max(20., .25 * float(sv.max())))]
    if S:
        w = np.array([y.max() for y, *_ in S])
        me = lambda z: float((np.array(z) * w).sum() / w.sum())
        corda = lambda P: (_norma(np.diff(P, axis=0)).sum() / max(_norma(P[-1] - P[0]), 1e-6))
        r.update(entra_suave=me([p_ for _, p_, _, _ in S]), forma_vel=me([y.max() / max(y.mean(), 1e-6) for y, *_ in S]), gesto_ms=me([t * 1000 for _, _, t, _ in S]), gestos_por_s=len(S) / len(ext) / r['s'], arco_corda=me([min(corda(P), 5.) for *_, P in S]))
    sk = np.minimum(sv[1:], sv[:-1])
    dv = lv[1:] * lv[:-1]
    r['quebra'] = float((np.degrees(np.arccos(np.clip(dv.sum(-1) / np.maximum(sv[1:] * sv[:-1], 1e-9), -1, 1))) * sk).sum() / max(sk.sum(), 1e-9)) * fps / 30
    r['curvatura'] = float(np.average(_norma(np.cross(lv, la)) / np.maximum(sv, 5) ** 3, weights=np.maximum(sv, 1e-9)))
    if corpo_ok:
        r.update(_coordena(E, W, X, C, fps, ciclo, n))
        r['juntos'] = float(np.nanmean([_c(sv[:, i], sv[:, k]) for i in range(len(ext)) for k in range(i)]))
        esp = {k: X[:, C[k]] - X[:, q] for k in PONTAS if k in C and k[-2:] in ('_l', '_r')}
        G0 = np.einsum('nji,nj->ni', G, X[:, q] * 0)
        pares = [k[:-2] for k in esp if k.endswith('_l') and k[:-2] + '_r' in esp]
        loc = {k: np.einsum('nji,nj->ni', G, y) for k, y in esp.items()}
        r['assimetria'] = float(np.mean([_norma(loc[k + '_l'] * [-1, 1, 1] - loc[k + '_r']).mean() for k in pares])) if pares else None
        r.update(_pose(E, W, X, C, q))
        m = [C[k] for k in ('mao_l', 'mao_r') if k in C]
        if m and cat in GOLPES or cat in ('sai_do_ataque', 'emote', 'controle') and m:
            k = max((ext.index(i) for i in m), key=lambda k: sv[:, k].max())
            r.update(_golpe(lx[:, k], lv[:, k], energia, fps))
        if cat in MARCHAS and 'pe_l' in C and 'pe_r' in C:
            sola = [massa.sola(E, C[k], alt) for k in ('pe_l', 'pe_r')] if massa is not None else [[]]
            r['pe_por'] = int(all(sola))                                           # 1 = pontos da sola; 0 = só o osso do pé (apoio sai curto)
            pes = np.stack([np.stack([W[:, o] @ y for o, y in k], 1)[..., :3] for k in sola], 1) / alt * 100 if all(sola) else X[:, [C['pe_l'], C['pe_r']]]     # cabelo ou arma que não volta ao começo não desfaz o passo: basta os pés fecharem
            maos = [massa.palma(C[k]) for k in ('mao_l', 'mao_r') if k in C] if massa is not None else []
            if maos and all(map(len, maos)):                                        # galope: a mão desce tão fundo quanto o pé
                r['mao_no_chao'] = float(np.mean([massa.pele(E, W, q)[..., 2].min(1) / alt * 100 < pes[..., 2].min() + 8 for q in maos]))
            r['pes_fecham'] = bool(ciclo or n > 5 and _norma(pes[0] - pes[-1]).max() < max(1., .6 * _norma(np.diff(pes, axis=0)).mean()))
            solo = 0. if r['pe_por'] else E.bind[[C['pe_l'], C['pe_r']], 2, 3] / alt * 100     # sem pontos de sola, o osso do pé é o tornozelo: desconta a altura dele em repouso
            r['sola_alta'] = float((pes[..., 2] - solo).min())
            if r['pes_fecham'] and r['sola_alta'] < 10:                            # quem voa, desliza no ar ou vai em cima de algo não dá passada
                r.update(marcha(pes, fps, alt / 100 * unidade) or {})
    # centro de massa ---------------------------------------------------------------------------------------------------------
    if massa is not None and massa.vale.any():
        cm = massa.centro(W) / alt * 100
        c_, cv, ca, *_ = derivadas(cm, fps, ciclo)
        r.update(cm_alto=float(cm[:, 2].mean()), cm_sobe=float(np.ptp(cm[:, 2])), cm_lado=float(np.ptp(cm[:, 0])), cm_frente=float(np.ptp(cm[:, 1])), cm_vel=float(_norma(cv).mean()), cm_acel_p95=_p95(_norma(ca)))
        pes = [C[k] for k in ('pe_l', 'pe_r') if k in C]
        if len(pes) == 2:
            p = X[:, pes]
            chao = p[..., 2] < np.minimum(p[..., 2].min(), E.bind[pes, 2, 3].min() / alt * 100 + 2) + 5
            A = np.where(chao[..., None], p, p[:, ::-1])[..., :2]                  # pé no ar não apoia: vale o outro
            d = A[:, 1] - A[:, 0]
            t = np.clip(((cm[:, :2] - A[:, 0]) * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-9), 0, 1)
            fora = _norma(cm[:, :2] - A[:, 0] - t[:, None] * d)[chao.any(1)]
            r['cm_fora_apoio'] = _p95(fora)
            r['no_ar'] = float((~chao.any(1)).mean())
        P_ = np.einsum('njab,jb->nja', W[:, massa.vale], massa.local[massa.vale])[..., :3] / alt * 100
        r['raio_giro'] = float(np.sqrt(np.median((massa.m[massa.vale] * ((P_[..., :2] - cm[:, None, :2]) ** 2).sum(-1)).sum(1))))
        tq = massa.tronco(E, C)
        if len(tq):
            Q = massa.pele(E, W, tq)
            Q = Q - Q.mean(1, keepdims=True)
            V = np.sqrt(np.maximum(np.linalg.det(np.einsum('nqa,nqb->nab', Q, Q) / len(tq)), 0))
            c_t = _norma(W[:, C['pescoco' if 'pescoco' in C else 'peito'], :3, 3] - W[:, C['quadril'], :3, 3])
            t_ = int(c_t.argmax())
            r.update(tronco_comprido=float(c_t[t_] / max(np.median(c_t), 1e-6)), tronco_volume=float(V[t_] / max(np.median(V), 1e-12)))
        vol = esc[:, massa.vale] ** 3
        ok = vol.min(0) > .05                                                      # encolhido = escondido, não achatado
        if ok.any():
            y = vol[:, ok] @ massa.m[massa.vale][ok] / massa.m[massa.vale][ok].sum()
            r['volume_varia'] = float(np.ptp(y) / np.median(y))
        r['esconde'] = float(massa.m[massa.vale][~ok].sum())
    estica = _estica(E, W, fps, x, ciclo, bruto is not None)
    if bruto is not None:
        bruto.update({k: estica.pop(k) for k in ESTICA if k in estica})
    r.update(estica)
    ch, sinais = _cadeias(E, W, X, C, fps, cad, alt, ciclo, raios)
    return _curto(r), ch, np.clip(ossos, -65504, 65504).astype('<f2'), sinais


def _c(a, b):
    a, b = a - a.mean(), b - b.mean()
    d = np.sqrt((a * a).sum() * (b * b).sum())
    return float((a * b).sum() / d) if d > 1e-9 else np.nan


def _angs(G):
    """frente (+ = tomba para a frente), lado (+ = para a esquerda dele), giro (+ = para a esquerda dele), em graus"""
    return np.degrees(np.stack([np.arcsin(np.clip(-G[:, 1, 2], -1, 1)), np.arcsin(np.clip(G[:, 0, 2], -1, 1)), np.unwrap(np.arctan2(G[:, 1, 0], G[:, 0, 0]))], -1))


def _coordena(E, W, X, C, fps, ciclo, n):
    """Quem se mexe antes de quem: atraso de cada parte contra a bacia, espalhamento das paradas, contra-rotação."""
    Gs = {k: orto(W[:, C[k], :3, :3] @ E.bind[C[k], :3, :3].T) for k in ('quadril', 'peito', 'cabeca', 'cotovelo_l', 'cotovelo_r', 'mao_l', 'mao_r', 'pe_l', 'pe_r') if k in C}
    w = {k: _norma(np.degrees(es._giro(quat(g)[:, None])))[:, 0] * fps for k, g in Gs.items()}
    r = {f'giro_{k}': float(np.mean([w[x].mean() for x in w if x.startswith(k)])) for k in ('quadril', 'peito', 'cabeca', 'mao', 'pe') if any(x.startswith(k) for x in w)}
    lag = {}
    if n >= 8:
        for k, z in w.items():
            if k != 'quadril' and w['quadril'].max() > 5 and z.max() > 5:
                ms, c = es._defasa(w['quadril'], z, fps)
                if ms is not None and c > .3:
                    lag[k] = (ms, c)
    for k in ('peito', 'cabeca', 'mao', 'pe'):
        y = [v for x, v in lag.items() if x.startswith(k)]
        if y:
            r[f'atraso_{k}'] = float(np.average([a for a, _ in y], weights=[b for _, b in y]))
    if len(lag) >= 3:
        r['sobreposicao'] = float(np.average([abs(a) for a, _ in lag.values()], weights=[b for _, b in lag.values()]))
        o = [v for v in (r.get('atraso_peito'), r.get('atraso_cabeca'), r.get('atraso_mao')) if v is not None]
        r['ordem'] = float(np.mean(np.sign(np.diff([0] + o)))) if len(o) >= 2 else None
    if not ciclo and n >= 8:
        para = [np.flatnonzero(z > .15 * z.max())[-1] for z in w.values() if z.max() > 20]
        r['parada_espalha_ms'] = float(np.std(para) * 1000 / fps) if len(para) >= 3 else None
    A = {k: _angs(Gs[k]) for k in ('quadril', 'peito', 'cabeca') if k in Gs}
    for k, y in A.items():
        r.update({f'{k}_inclina': float(y[:, 0].mean()), f'{k}_balanca': float(np.ptp(y[:, 0])), f'{k}_tomba': float(np.ptp(y[:, 1])), f'{k}_gira': float(np.ptp(y[:, 2]))})
    if 'peito' in A:
        r['contra'] = _c(A['quadril'][:, 2], A['peito'][:, 2]) if min(np.ptp(A['quadril'][:, 2]), np.ptp(A['peito'][:, 2])) > 1 else None
        r['torce'] = float(np.ptp(A['peito'][:, 2] - A['quadril'][:, 2]))
    if 'cabeca' in A and 'peito' in A:
        r['cabeca_estavel'] = float(w['cabeca'].mean() / max(w['peito'].mean(), 1e-6)) if w['peito'].mean() > 3 else None
        D = np.swapaxes(Gs['peito'], -1, -2) @ Gs['cabeca']
        y = _angs(D)
        r.update(olhar_giro=float(np.ptp(y[:, 2])), olhar_alto=float(np.ptp(y[:, 0])))
        a, b = np.abs(np.gradient(A['cabeca'][:, 2])), np.abs(np.gradient(A['peito'][:, 2]))
        if n >= 8 and min(np.ptp(A['cabeca'][:, 2]), np.ptp(A['peito'][:, 2])) > 8:
            ms, c = es._defasa(b, a, fps)
            r['cabeca_antes_ms'] = -ms if ms is not None and c > .5 else None      # + = a cabeça vira antes do peito
    return r


def _pose(E, W, X, C, q):
    r = {}
    if 'pescoco' in C:
        t = X[:, C['pescoco']] - X[:, q]
        i = np.degrees(np.arctan2(-t[:, 1], t[:, 2]))
        r.update(tronco_inclina=float(np.median(i)), tronco_varre=float(np.ptp(i)), tronco_lado=float(np.ptp(np.degrees(np.arctan2(t[:, 0], t[:, 2])))))
    dobra = lambda a, b, c: np.degrees(np.arccos(np.clip((lambda u, z: (u * z).sum(-1) / np.maximum(_norma(u) * _norma(z), 1e-9))(X[:, C[b]] - X[:, C[a]], X[:, C[c]] - X[:, C[b]]), -1, 1)))
    for k, (a, b, c) in dict(joelho=('coxa', 'joelho', 'pe'), cotovelo=('ombro', 'cotovelo', 'mao')).items():
        y = [dobra(f'{a}_{l}', f'{b}_{l}', f'{c}_{l}') for l in 'lr' if all(f'{z}_{l}' in C for z in (a, b, c))]
        if y:
            r.update({f'{k}_min': float(np.min(y)), f'{k}_max': float(np.max(y)), f'{k}_varia': float(np.mean([np.ptp(z) for z in y]))})
    r['quadril_sobe'], r['quadril_alto'] = float(np.ptp(X[:, q, 2])), float(X[:, q, 2].mean() / max(E.bind[q, 2, 3], 1e-6) * W[0, q, 2, 3] / max(X[0, q, 2], 1e-6)) if X[0, q, 2] > 1 else None
    y = np.unwrap(np.arctan2(*(W[:, q, :3, :3] @ E.bind[q, :3, :3].T)[:, [1, 0], 0].T))
    r['gira_total'] = float(np.degrees(y[-1] - y[0]))
    r['desloca'] = float(_norma(X[:, q, :2] - X[0, q, :2]).max())
    return r


ESTICA = ('strain_episodios', 'strain_ligacoes', 'strain_bruto')                  # listas e curvas: fora do banco, que só guarda números


def _estica(E, W, fps, x, ciclo=False, detalhe=True):
    """Os campos do banco descrevem só o maior esticão. `detalhe` acrescenta as chaves `ESTICA`: todo episódio de cada membro, para mais e para menos, as ligações entre eles, e a curva e o `fator` de cada um."""
    m = es.esticamento(E, W)
    if not m:
        return {}
    alto, baixo = max(m, key=lambda k: m[k].max()), min(m, key=lambda k: m[k].min())
    r = dict(strain_max=float(m[alto].max() - 1), strain_min=float(m[baixo].min() - 1), strain_onde=alto, strain_tempo=float(np.mean(np.max([np.abs(k - 1) for k in m.values()], 0) > .05)))
    k = m[alto] - 1
    if k.max() > .05:
        t = int(k.argmax())
        volta = np.flatnonzero(k[t:] < .25 * k[t])
        r['strain_recupera_ms'] = float(volta[0] * 1000 / fps) if len(volta) else None
        i = np.flatnonzero(k[:t + 1] < .25 * k[t])
        r['strain_entra_ms'] = float((t - i[-1]) * 1000 / fps) if len(i) else None
        o = es.fator(E, W, m[alto], alto)
        r['strain_vel'] = float(o['junto'])
        r['strain_vel_pico'] = float(o['vel'] * fps)
    if detalhe:
        tipo = lambda k: 'escala' if k == 'cabeca' or k.startswith('mao_') else 'comprimento'
        L = [e for k, v in m.items() for e in tempo.episodios(v - 1, fps, regiao=k, tipo=tipo(k), ciclo=ciclo)]
        r.update(strain_episodios=L, strain_ligacoes=tempo.ligar(L), strain_bruto={k: dict(tipo=tipo(k), valores=[float(z) if np.isfinite(z) else None for z in v], fator=es.fator(E, W, v, k)) for k, v in m.items()})
    return r


CAPSULAS = [('quadril', 'pescoco'), ('pescoco', 'cabeca')] + [(a + l, b + l) for l in ('_l', '_r') for a, b in (('coxa', 'joelho'), ('joelho', 'pe'), ('ombro', 'cotovelo'), ('cotovelo', 'mao'))]


def raios(E, C, massa):
    return [(C[a], C[b], massa.raio(E, C[a], C[b])) for a, b in CAPSULAS if a in C and b in C and C[a] != C[b]]


def _fundo(P, A, B, raio):
    """Quanto o ponto P (...,3) entra na cápsula AB"""
    d = B - A
    t = np.clip(((P - A) * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-9), 0, 1)
    return raio - _norma(P - A - t[..., None] * d)


def _cadeias(E, W, X, C, fps, cad, alt, ciclo, caps, blocos=None):
    if not cad or len(W) < 8:
        return [], []
    r = []
    L, sinais, _ = es._cadeias(E, W, fps, cad, alt, ciclo, None, blocos=blocos)
    for x in L:
        c, b = next((c, b) for c, b in cad if E.nomes[c[0]] == x['nome'])
        P = X[:, c]
        Rb = orto(W[:, b, :3, :3] @ E.bind[b, :3, :3].T)
        D = np.einsum('nji,nkj->nki', Rb, P - P[:, :1])
        comp = _norma(np.diff(P, axis=1)).sum(1)
        f, f95 = _espectro(D[:, -1:], fps, ciclo)
        d1 = np.diff(P, axis=1)
        u = d1 / np.maximum(_norma(d1), 1e-9)[..., None]
        dob = np.degrees(np.arccos(np.clip((u[:, 1:] * u[:, :-1]).sum(-1), -1, 1)))
        _, dv, da, dj, _ = derivadas(D[:, -1], fps, ciclo)
        Gc = orto(W[:, [b, *c], :3, :3] @ np.swapaxes(E.bind[[b, *c], :3, :3], -1, -2))
        z_ = quat(np.swapaxes(Gc[:, :-2], -1, -2) @ Gc[:, 1:-1])                    # giro de cada gomo contra o anterior; a parte em torno do próprio eixo é torção, o resto é dobra
        ex_ = E.bind[c[1:], :3, 3] - E.bind[c[:-1], :3, 3]
        ex_ = ex_ / np.maximum(_norma(ex_), 1e-9)[:, None]
        tor = np.abs(np.degrees(2 * np.arctan((z_[..., :3] * ex_).sum(-1) / np.where(np.abs(z_[..., 3]) < 1e-9, 1e-9, z_[..., 3]))))
        l = dict(torcao=float(tor.mean()), torcao_max=float(np.percentile(tor, 95)), cadeia=x['nome'], tipo=tipo_apendice(x['nome']), gomos=x['gomos'], comp=x['comp'], freq_hz=f, freq_95=f95, curvatura=float((dob.sum(1) / np.maximum(comp, 1e-6)).mean()), dobra=float(dob.mean()), dobra_max=float(np.percentile(dob, 95)),
                 giro_raiz=x['giro'][0], giro_meio=x['giro'][2], giro_ponta=x['giro'][4], amp_raiz=x['amp'][0], amp_ponta=x['amp'][4], ponta_vel=x['ponta'], ponta_vel95=x['ponta95'], ponta_tranco=float(np.sqrt((dj ** 2).sum(-1).mean())), atraso_gomo_ms=x.get('atraso'), onda=x.get('onda'),
                 forma=x.get('forma'), segue_ms=x['segue'][0], segue_corr=x['segue'][1], propria=x['propria'], persiste_ms=x.get('persiste'), base_giro=x['base'], estica=float(comp.max() / max(comp.min(), 1e-6) - 1), congela=float((_norma(np.diff(D[:, -1], axis=0)) < .02).mean()))
        for k, z in zip(('raiz', 'meio', 'ponta'), x['carrega']):
            if z:
                l.update({f'leva_{k}': z[0], f'leva_{k}_ms': z[1]})
        if caps:
            k = [i for i in c[max(2, len(c) // 3):]]
            y, y0, Y = [], [], W[..., :3, 3]
            for a, z, raio in caps:
                if a in c or z in c or raio <= 0:
                    continue
                y.append(_fundo(Y[:, k], Y[:, [a]], Y[:, [z]], raio))
                y0.append(_fundo(E.bind[k, :3, 3], E.bind[a, :3, 3], E.bind[z, :3, 3], raio))
            if y:
                y = np.max(y, 0) / alt * 100
                l.update(penetra=float(max(0, y.max())), penetra_tempo=float((y.max(1) > 1).mean()), penetra_repouso=float(max(0, np.max(y0) / alt * 100)))
        r.append(_curto(l))
    return r, sinais
