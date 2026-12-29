"""Contato: acha o que atravessa o quê, em centímetros, e afasta o membro sem quebrar a animação.

Corpo novo mais largo + animação feita para corpo fino = mão dentro da coxa, lâmina no peito, língua no peitoral.
`afastar` conserta girando as juntas do próprio membro (a peça nunca estica) e suaviza no tempo; `medir` diz o que sobrou, e `varredura` cobra.
"""
import re
import numpy as np
from . import anatomia, formatos as fm
from .esqueleto import deformar, em_torno, para_interno, rot, rot_livre, suavizar

_b = lambda a: np.ascontiguousarray(a, '<f4').tobytes()


class Pele:
    """Vértices de um `imagens.Modelo` posados por matrizes globais, com normal e dono."""

    def __init__(self, m):
        from .malha import normais
        self.m, self.E = m, m.E
        self.n = normais(m.pos, m.F)
        soma = np.zeros((len(m.pos), 3))
        for k in range(3):
            np.add.at(soma, m.F[:, k], np.cross(m.pos[m.F[:, 1]] - m.pos[m.F[:, 0]], m.pos[m.F[:, 2]] - m.pos[m.F[:, 0]]) / 6)
        self.area = np.linalg.norm(soma, axis=1)                       # m² de pele que cada vértice representa em repouso
        self.sub = np.zeros(len(m.pos), int)
        for k, (_, v0, nv, _, _) in enumerate(m.d['subs']):
            self.sub[v0:v0 + nv] = k
        self.arestas = np.unique(np.sort(np.concatenate([m.F[:, [0, 1]], m.F[:, [1, 2]], m.F[:, [2, 0]]]), 1), axis=0)
        self.usado = np.zeros(len(m.pos), bool)
        self.usado[np.unique(m.F)] = True
        self.lado = np.array(anatomia.lados(m.E))
        self.amostras = {}
        cx = m.proj.cfg.get('colisao', {}).get('chapa_uv')             # chapa aberta por cima ou por dentro do volume (olho, garganta): a normal dela mente sobre o que é dentro
        if cx and not m.original:
            self.usado &= ~((m.uv >= cx[:2]) & (m.uv <= cx[2:])).all(1)

    def parte(self, ossos, submesh=None, passo=1):
        """Vértices cujo osso dominante casa com o padrão."""
        k = np.isin(self.m.dom, self.E.ids(ossos)) & self.usado
        if submesh:
            k &= np.isin(self.sub, [i for i, n in enumerate(self.m.nomes) if n in submesh])
        return np.flatnonzero(k)[::passo]

    def amostra(self, ids, quantos=64):
        """Até `quantos` pontos de cada lado, espalhados por igual na pele em repouso: dedo tem muito vértice e pouca área, e sozinho decidia que metade do membro estava dentro."""
        chave = ids.tobytes()
        if chave not in self.amostras:
            r, lado = [], self.lado[self.m.dom[ids]]
            for l in np.unique(lado):
                P = self.m.pos[seus := ids[lado == l]]
                k = [int(np.linalg.norm(P - P.mean(0), axis=1).argmax())]
                d = np.linalg.norm(P - P[k[0]], axis=1)
                while len(k) < min(quantos, len(P)):
                    k.append(int(d.argmax()))
                    d = np.minimum(d, np.linalg.norm(P - P[k[-1]], axis=1))
                r.append(seus[np.unique(k)])
            self.amostras[chave] = np.concatenate(r) if r else ids
        return self.amostras[chave]

    def casca(self, W, ids):
        """Vértices posados e, de cada um, a área vezes a normal (n,k,3): o que `voltas` soma."""
        P, Q = self.posar(W, ids, True, False)
        s = np.linalg.norm(Q, axis=-1, keepdims=True)                  # 1 cm da normal, esticado pelo osso: a área cresce com o quadrado
        return P, Q * s * 1e4 * self.area[ids][:, None]

    def posar(self, W, ids, normal=False, unitaria=True):
        ossos = self.m.ossos[ids]
        if ossos.size:                                                # só os ossos que estes vértices usam: a conta é por osso, o resto era descartado
            j, ossos = np.unique(ossos, return_inverse=True)
            ossos = ossos.reshape(-1, 4)
        else:
            j = slice(None)
        M = W[..., j, :, :] @ self.E.inv[j]
        P = deformar(self.m.pos[ids], ossos, self.m.w[ids], M)
        if not normal:
            return P
        Q = deformar(self.m.pos[ids] + .01 * self.n[ids], ossos, self.m.w[ids], M) - P
        return P, Q / np.maximum(np.linalg.norm(Q, axis=-1, keepdims=True), 1e-9) if unitaria else Q

    def visto(self, W, ids, vis):
        """(quadros, pontos) o ponto aparece? Submesh ligada e osso não encolhido."""
        j, quem = np.unique(self.m.dom[ids], return_inverse=True)
        esc = np.cbrt(np.abs(np.linalg.det(W[:, j, :3, :3])))[:, quem] > .3
        return esc & (True if vis is None else vis[:, self.sub[ids]])


def tubo_do_apendice(pele, W, nome, m=28):
    """Linha central (n,m,3) e raio (n,m) de um apêndice, medidos na malha. `profundidade` mente em tubo fino: a 16 cm de um braço de 5 cm de raio ela dizia "9 cm para dentro"."""
    E = pele.E
    o = [i for i in E.ids(f'^{nome}_') if (pele.m.dom == i).any()]
    P = E.bind[o, :3, 3]
    v = pele.m.pos[pele.m.dom == o[-1]]
    P = np.vstack([P, v[((v - P[-1]) @ (P[-1] - P[-2])).argmax()]])                       # a ponta da pele
    M = W[:, o] @ E.inv[o]
    J = np.concatenate([W[:, o][:, :, :3, 3], (M[:, -1] @ np.r_[P[-1], 1])[:, None, :3]], 1)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    u = np.linspace(.12, .97, m) * s[-1]                                                  # as raízes nascem juntas: não contam
    ids = np.flatnonzero(np.isin(pele.m.dom, o))
    fino = np.stack([np.interp(np.linspace(0, s[-1], 200), s, P[:, k]) for k in range(3)], -1)
    d = np.linalg.norm(pele.m.pos[ids][:, None] - fino[None], axis=-1)
    onde, raio = np.linspace(0, s[-1], 200)[d.argmin(1)], d.min(1)
    r = np.array([np.median(raio[k]) if (k := np.abs(onde - x) < .06 * s[-1]).any() else 0. for x in u])
    esc = np.cbrt(np.abs(np.linalg.det(M[:, 0, :3, :3])))[:, None]
    X = np.stack([[np.interp(u, s, J[f, :, k]) for k in range(3)] for f in range(len(W))]).transpose(0, 2, 1)
    return X, r[None] * esc


def sem_escondido(C, ver):
    """Ponto de peça escondida vira cópia de um visível do mesmo quadro: some da conta sem mudar o tamanho da matriz."""
    if ver.all():
        return C, None
    k = np.where(ver, np.arange(C.shape[1]), ver.argmax(1)[:, None])
    return np.take_along_axis(C, k[..., None], 1), k


def voltas(p, C, A):
    """Quantas vezes a casca se fecha em volta de cada ponto: 1 dentro, 0 fora. p (k,3) contra os vértices C e a área de cada um vezes a normal, A (m,3). -> (voltas, metros até a pele)

    É a soma dos ângulos sólidos, e não depende de furo pequeno nem do que há por dentro. O vértice mais próximo sozinho mente: o tronco é um tubo aberto nos ombros e no pescoço, e ponto do
    lado de fora do furo saía como 15 cm para dentro; dente e forro no meio da cabeça punham para fora a mão enterrada nela. Conferido contra a conta exata em 40 campeões: de cada 100
    leituras acima de 15 cm, 98 eram de ponto fora do corpo."""
    o = C.mean(0)
    p, C, A = (x.astype('f4') for x in (p - o, C - o, A))
    a = np.linalg.norm(A, axis=1)
    d = np.maximum((p * p).sum(1)[:, None] + (C * C).sum(1) - 2 * p @ C.T, 0)
    i = d.argmin(1)
    d += .05 * a + 1e-9                                                # vértice encostado vale um disco, não um ponto
    return ((((C * A).sum(1) - p @ A.T) / (d * np.sqrt(d))).sum(1) / (4 * np.pi), np.abs(((p - C[i]) * A[i]).sum(1)) / np.maximum(a[i], 1e-12))


def profundidade(P, C, N, alcance=.17):
    """P (n,k,3) contra corpo C, N (n,m,3) -> normal (n,k,3) e metros para dentro (n,k) do vértice mais próximo. Diz para onde sair; se está mesmo dentro, quem diz é `voltas`."""
    # Limita também os buffers de conversão Python/Rust na consulta sem cache.
    passo = max(1, (4 << 20) // max(1, C.shape[1] * 24))
    if len(C) <= passo:
        return _lido(fm.nu.penetrar(_b(P), _b(C), _b(N), P.shape[1], C.shape[1], alcance), P)
    nor, d = np.empty(P.shape), np.empty(P.shape[:2])
    for i in range(0, len(C), passo):
        q = slice(i, i + passo)
        nor[q], d[q] = profundidade(P[q], C[q], N[q], alcance)
    return nor, d


def _lido(bruto, P):
    r = np.frombuffer(bruto, '<f4').reshape(*P.shape[:2], 4)
    return r[..., :3].astype(float), r[..., 3].astype(float)


class Corpo:
    """O que não se mexe, posado uma vez. `partes`: ids, ou lista de ids quando há volumes que se SOBREPÕEM.

    O pescoço esculpido sobe por dentro do crânio: medidos juntos, a mão enterrada no rosto tem um vértice do pescoço como vizinho mais
    próximo e conta como "fora". Cada volume é medido sozinho e vale o mais fundo.
    """

    LIMITE = 32 << 20  # bytes para cópias do núcleo e células de todos os volumes

    def __init__(self, pele, W, partes, vis=None, sempre=()):
        self._volumes, self._grades, self._cascas = [], {}, []
        for ids in partes if isinstance(partes, (list, tuple)) else [partes]:
            C, A = pele.casca(W, ids)
            ver = pele.visto(W, ids, vis) | np.isin(pele.sub[ids], [i for i, x in enumerate(pele.m.nomes) if x in sempre])
            self._cascas.append((C, np.where(ver[..., None], A, 0)))
            C, k = sem_escondido(C, ver)
            N = A / np.maximum(np.linalg.norm(A, axis=-1, keepdims=True), 1e-12)
            self._volumes.append((C, N if k is None else np.take_along_axis(N, k[..., None], 1)))

    def recorte(self, Q, P=None, folga=.22):
        """Só os quadros Q e, com P, só o que passa perto desses pontos."""
        r = object.__new__(Corpo)
        r._grades = {}
        if isinstance(Q, slice) and self._volumes:
            Q = np.arange(len(self._volumes[0][0]))[Q]                 # cópia, e não janela para os mesmos números
        r._volumes = [(C[Q], N[Q]) for C, N in self._volumes]
        r._cascas = [(C[Q], A[Q]) for C, A in self._cascas]            # inteiras: casca recortada não fecha
        if P is not None:
            perto = [((C > P.min(1, keepdims=True) - folga) & (C < P.max(1, keepdims=True) + folga)).all(-1).any(0) for C, _ in r._volumes]
            r._volumes = [(C[:, k], N[:, k]) for (C, N), k in zip(r._volumes, perto) if k.any()]
            r._cascas = [x for x, k in zip(r._cascas, perto) if k.any()]
        return r

    def medir(self, P):
        """-> normal (n,k,3), metros para dentro (n,k), índice do volume que manda (n,k)."""
        nor, d, qual = np.zeros(P.shape), np.zeros(P.shape[:2]), np.zeros(P.shape[:2], int)
        limite = self.LIMITE // max(1, len(self._volumes))
        for i, (C, N) in enumerate(self._volumes):
            livre = limite - (C.size + N.size) * 4
            if livre < limite // 2:
                n2, d2 = profundidade(P, C, N)
            else:
                if i not in self._grades:
                    self._grades[i] = fm.nu.Grade(_b(C), _b(N), len(C), C.shape[1], .17, livre)
                n2, d2 = _lido(self._grades[i].penetrar(_b(P), P.shape[1]), P)
            d2 = self._so_dentro(i, P, d2)
            m = d2 > d
            nor, d, qual = np.where(m[..., None], n2, nor), np.where(m, d2, d), np.where(m, i, qual)
        return nor, d, qual

    def _so_dentro(self, i, P, d):
        """Zera o ponto que a casca do volume `i` não envolve: afastar o que não encosta em nada estraga a pose."""
        d, (C, A) = d.copy(), self._cascas[i]
        for q in np.flatnonzero((d > .003).any(1)):
            k = np.flatnonzero(d[q] > 0)
            d[q, k[voltas(P[q, k], C[q], A[q])[0] < .5]] = 0
        return d


def _visiveis(pele, W, ids, vis):
    """(ids, visto) só com os pontos que aparecem em algum quadro: lâmina guardada não pesa na conta nem no tempo."""
    ver = pele.visto(W, ids, vis)
    k = ver.any(0)
    return (ids[k], ver[:, k]) if k.sum() >= 6 else (ids, ver)


def afastar(pele, W, membros, corpo, vis=None, ciclo=False, folga=.006, voltas=14, suave=1.6, maximo=55., sempre=('Suit_MAT',)):
    """Tira os membros de dentro do corpo. -> W novo.

    membros: [(ids dos vértices, [(osso, parcela)])], juntas da raiz para a ponta. Cada junta gira o quanto resolve a sua
    parcela da invasão; `parcela` alta na junta que deve ceder mais (cotovelo mais que ombro; lâmina mais que os dois).
    corpo: ids dos vértices que não se mexem (ou lista deles: ver `Corpo`). `vis` (quadros, submeshes): peça escondida não conta; as de `sempre` contam
    no corpo mesmo escondidas (o tronco que virou casca continua ocupando o lugar).
    """
    E, n = pele.E, len(W)
    alvo = Corpo(pele, W, corpo, vis, sempre)
    W = W.copy()
    for ids, juntas in membros:
        ids, ver = _visiveis(pele, W, ids, vis)
        desc = [E.descendentes(j) for j, _ in juntas]
        so = [np.isin(pele.m.dom[ids], d) for d in desc]
        W0, giro = W.copy(), np.zeros((len(juntas), n, 3))
        Q = np.arange(n)                                               # só os quadros com contato (e os vizinhos) entram nas voltas
        perto = alvo
        bom = np.inf, W                                                # custo e pose deste membro antes da primeira tentativa
        for v in range(voltas):
            P = pele.posar(W[Q], ids)
            nor, d, qual = perto.medir(P)
            d = np.where((d > 0) & ver[Q], d + folga, 0)
            custo = (d ** 2).sum()                                     # as voltas oscilam entre dois contatos: vale a melhor, não a última
            if custo < bom[0]:
                bom = custo, W
            if d.max() < folga + .003:
                break
            if v == 0:
                h = int(3 * suave) + 1
                t = d.max(1) > 0
                t = np.convolve(np.pad(t, h, mode='wrap' if ciclo else 'constant'), np.ones(2 * h + 1), 'valid') > 0
                Q, P, nor, d, qual = Q[t], P[t], nor[t], d[t], qual[t]
                perto = alvo.recorte(Q)
            # membro atravessado tem normais opostas que se anulam: uma saída comum, do miolo daquela parte do corpo para o contato
            onde = (P * d[..., None] ** 2).sum(1) / np.maximum((d ** 2).sum(1), 1e-9)[:, None]
            peso = np.stack([((d ** 2) * (qual == i)).sum(1) for i in range(len(perto._volumes))], 1)
            fora = np.zeros((len(Q), 3))
            for i, (C, _) in enumerate(perto._volumes):                # miolo do volume mais invadido
                w = np.exp(-((C - onde[:, None]) ** 2).sum(-1) / .02)
                fora += (peso.argmax(1) == i)[:, None] * (onde - (C * w[..., None]).sum(1) / np.maximum(w.sum(1), 1e-9)[:, None])
            fora /= np.maximum(np.linalg.norm(fora, axis=1, keepdims=True), .02)
            nor = nor + .8 * fora[:, None]
            nor /= np.maximum(np.linalg.norm(nor, axis=-1, keepdims=True), 1e-6)
            for i, (j, parcela) in enumerate(juntas):
                r = P - W[Q, j, :3, 3][:, None]
                p = d ** 2 * so[i]                                     # o ponto mais fundo manda
                braco = r - nor * (r * nor).sum(-1, keepdims=True)
                g = (p[..., None] * np.cross(r, nor * d[..., None])).sum(1) / np.maximum((p * (braco ** 2).sum(-1)).sum(1), 1e-9)[:, None]
                giro[i, Q] += 1.3 * .93 ** v * parcela * g
                t = np.linalg.norm(giro[i], axis=1, keepdims=True)
                giro[i] *= np.minimum(1, np.radians(maximo) / np.maximum(t, 1e-9))
            W = W0.copy()
            for i, (j, _) in enumerate(juntas):
                g = suavizar(envelope(giro[i], 2, ciclo), suave, ciclo)
                a = np.linalg.norm(g, axis=1)
                G = em_torno(rot_livre(np.where(a[:, None] > 1e-7, g, [0, 0, 1.]), a), W[:, j, :3, 3])
                W[:, desc[i]] = G[:, None] @ W[:, desc[i]]
        else:
            P = pele.posar(W, ids)
            d = alvo.medir(P)[1] * ver
            W = W if (np.where(d > 0, d + folga, 0) ** 2).sum() < bom[0] else bom[1]
            continue
        W = bom[1]
    return W


def fundo(d, pontos=6):
    """Profundidade por quadro: média dos pontos mais fundos (um vértice solto não é defeito)."""
    return np.sort(d, 1)[:, -pontos:].mean(1)


def _do_lado(d, ver, raso, nomes):
    """Um lado do membro: (cm no pior quadro, quadro, % do clipe em contato, osso, % da pele dele que fica lá dentro em 5% do clipe ou mais). d, ver (n,k).

    Os centímetros sozinhos não dizem que a mão sumiu: num corpo magro o meio do peito está a 7 cm da pele."""
    f = fundo(d, 2)
    q = int(f.argmax())
    pele = np.sort((d > raso).sum(1) / np.maximum(ver.sum(1), 1))[-max(1, int(np.ceil(.05 * len(d))))]
    return float(f[q] * 100), q, float((f > raso).mean() * 100), nomes[int(d[q].argmax())], float(pele * 100)


def _direcoes():
    """14 eixos espalhados: faces e cantos do cubo."""
    a = np.array([(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1) if abs(x) + abs(y) + abs(z) in (1, 3)], float)
    return a / np.linalg.norm(a, axis=1, keepdims=True)


def desviar(pele, W, membros, corpo, vis=None, ciclo=False, limite=.012, rampa=5, tronco='Spine3', graus=(4, 7, 11, 16, 22, 30, 40), eventos=8, sempre=('Suit_MAT',), melhora=.75):
    """O que `afastar` não resolve: membro que ATRAVESSA (as normais dos dois lados se anulam). -> W novo.

    Para cada contato que sobrou, experimenta 14 eixos (no referencial do tronco) em ângulos crescentes e fica com o menor desvio
    que limpa; se nenhum limpa, com o que mais melhora. O desvio entra e sai em `rampa` quadros, então o gesto continua o mesmo.
    membros: [(ids, [ossos que podem girar])]. melhora: só aceita desvio que deixe o erro abaixo desta fração (perto de 1 = aceita pouco).
    Repita com outros ângulos: cada volta parte da pose que a anterior deixou.
    """
    E, n, W = pele.E, len(W), W.copy()
    alvo = Corpo(pele, W, corpo, vis, sempre)
    X, sp = _direcoes(), E.id(tronco)
    for ids, juntas in membros:
        ids, ver = _visiveis(pele, W, ids, vis)
        feitos = np.zeros(n, bool)
        for _ in range(max(eventos, n // 12)):                         # clipe longo tem mais contatos
            f = fundo(alvo.medir(pele.posar(W, ids))[1] * ver)
            f[feitos] = 0
            q = int(f.argmax())
            if f[q] < limite:
                break
            t = np.arange(-n, 2 * n) if ciclo else np.arange(n)        # estende o contato até limpar, com folga para juntar vizinhos
            ruim = np.flatnonzero(f[t % n] > limite * .6)
            c = q + (n if ciclo else 0)
            a = b = c
            for x in ruim[ruim > c]:
                b = x if x - b <= 4 else b
            for x in ruim[ruim < c][::-1]:
                a = x if a - x <= 4 else a
            if b - a >= n - 1:
                peso = np.ones(n)
            else:
                dist = np.maximum(np.maximum(a - t, t - b), 0)
                peso = np.zeros(n)
                np.maximum.at(peso, t % n, .5 + .5 * np.cos(np.pi * np.minimum(dist / (rampa + 1), 1)))
            Q = np.flatnonzero(peso > 0)
            B = np.linalg.norm(W[Q, sp, :3, :3], axis=1, keepdims=True)
            R = W[Q, sp, :3, :3] / np.maximum(B, 1e-9) @ (E.inv[sp][:3, :3] / np.linalg.norm(E.inv[sp][:3, :3], axis=0))
            P = pele.posar(W[Q], ids)
            perto = alvo.recorte(Q, P)                                 # o corpo longe do membro não entra na busca
            antes = np.maximum(fundo(perto.medir(P)[1] * ver[Q]) - limite, 0)
            bom = ((antes ** 2).sum() * melhora, None)
            poucos = np.unique(np.linspace(0, len(ids) - 1, 110).astype(int))       # triagem: só quem melhora em 110 pontos é medido com todos (5x mais rápido)
            por_alto = lambda V: (np.maximum(fundo(perto.medir(pele.posar(V, ids[poucos]))[1] * ver[Q][:, poucos]) - limite * .5, 0) ** 2).sum()
            corte = por_alto(W[Q])
            for g in graus:
                for j in juntas:
                    desc = E.descendentes(j)
                    for x in X:
                        V = W[Q].copy()
                        G = em_torno(rot_livre(np.einsum('nij,j->ni', R, x), np.radians(g) * peso[Q]), V[:, j, :3, 3])
                        V[:, desc] = G[:, None] @ V[:, desc]
                        alto = por_alto(V)
                        if alto > corte * 1.08 + 1e-7:
                            continue
                        resto = np.maximum(fundo(perto.medir(pele.posar(V, ids))[1] * ver[Q]) - limite, 0)
                        custo = (resto ** 2).sum() + 1e-7 * g * g
                        if custo < bom[0]:
                            bom, corte = (custo, V, resto.max()), alto
                if bom[1] is not None and bom[2] <= 0:
                    break
            if bom[1] is not None:
                W[Q] = bom[1]
            feitos[Q[peso[Q] > .9]] |= bom[1] is None or bom[2] > 0     # não insiste no mesmo contato
    return W


def envelope(g, h, ciclo=False):
    """Cada quadro pega o maior giro da vizinhança (±h): um toque de um quadro só não some na suavização."""
    n, L = len(g), np.linalg.norm(g, axis=1)
    k = np.arange(n)[:, None] + np.arange(-h, h + 1)
    k = k % n if ciclo else np.clip(k, 0, n - 1)
    return g[k[np.arange(n), L[k].argmax(1)]]


def encolher(pele, W, ids, osso, corpo, vis=None, ciclo=False, minimo=.25, limite=.012):
    """Onde girar não bastou (queixo no peito), a peça mole recolhe pela raiz só o necessário. -> W, escala por quadro."""
    alvo = Corpo(pele, W, corpo)
    ver, desc, esc = pele.visto(W, ids, vis), pele.E.descendentes(osso), np.ones(len(W))

    def com(k):
        k = 1 - suavizar(envelope((1 - k)[:, None], 2, ciclo), 1.2, ciclo)[:, 0]
        G = np.tile(np.eye(4), (len(W), 1, 1)) * np.where(np.arange(4) < 3, k[:, None], 1.)[:, None]
        G[:, :3, 3] = W[:, osso, :3, 3] * (1 - k)[:, None]
        V = W.copy()
        V[:, desc] = G[:, None] @ W[:, desc]
        return V, k
    for _ in range(12):
        V, k = com(esc)
        ruim = (alvo.medir(pele.posar(V, ids))[1] * ver).max(1) > limite
        if not ruim.any():
            break
        esc[ruim] = np.maximum(minimo, esc[ruim] - .15)
    return com(esc)


def levantar_maos(pele, W, membros, piso=.0, vis=None, maximo=60., voltas=5):
    """Mão que passa do chão sobe girando o braço no ombro, com rampa de um quadro para cada lado. -> W novo.

    membros: [(ids dos vértices da mão, osso do ombro)]. Serve ao golpe em que o tronco despenca: a mão é escrita no referencial do peito, e com o peito a 97 graus o "para baixo" dela muda."""
    W, E, n = W.copy(), pele.E, len(W)
    for ids, ombro in membros:
        ids, visto = _visiveis(pele, W, ids, vis)
        if not len(ids):
            continue
        d, total = E.descendentes(ombro), np.zeros(n)
        for _ in range(voltas):
            P = np.where(visto[..., None], pele.posar(W, ids), 9.)
            k = P[..., 2].argmin(1)
            b = P[np.arange(n), k] - W[:, ombro, :3, 3]
            falta = piso - P[np.arange(n), k, 2]
            if falta.max() < .004:
                break
            h = b[:, :2] + [0, -.10]                                          # braço a prumo: abre para a frente
            r = np.linalg.norm(h, axis=1)
            g = np.degrees(np.clip(falta, 0, None) / np.maximum(r, .25))
            g = np.maximum(g, .5 * np.maximum(np.r_[g[1:], 0], np.r_[0, g[:-1]]))
            g = np.minimum(g, maximo - total)
            total += g
            eixo = np.c_[h[:, 1], -h[:, 0], np.zeros(n)] / np.maximum(r, 1e-6)[:, None]
            R = np.stack([rot(e, x) for e, x in zip(eixo, g)])
            W[:, d] = em_torno(R, W[:, ombro, :3, 3])[:, None] @ W[:, d]
    return W


def pisar(a, pele, folga=0., suave=1.2, ciclo=False):
    """Pé abaixo do chão sobe até encostar, com o joelho cedendo; a orientação do pé fica. a: Animador.

    Enquanto o corpo inteiro está embaixo do chão (nascer, sumir no fim do R) a perna fica como veio, e o pé chega ao chão aos poucos: preso nele, ia parar em cima das costas."""
    from .esqueleto import orto, unit
    for l in 'LR':
        nomes = a.c['perna']
        h, j, p = (a.id(x, l) for x in nomes)
        ids = np.flatnonzero(np.isin(pele.m.dom, a.desc(p)) & pele.usado)
        sobe = np.maximum(0, folga - pele.posar(a.W, ids)[..., 2].min(1))
        if sobe.max() < .004:
            continue
        perna = np.linalg.norm(np.diff([a.E.bind[i, :3, 3] for i in (h, j, p)], axis=0), axis=1).sum()
        if (q := np.flatnonzero((a.W[:, h, 2, 3] < 0) | (sobe > perna / 2))).size:
            longe = np.clip(np.abs(np.arange(a.n)[:, None] - q).min(1) / 8, 0, 1)
            sobe *= longe * longe * (3 - 2 * longe)
        s = suavizar(sobe, suave, ciclo)
        sobe = np.maximum(s, sobe)
        H, J, P = (a.W[:, i, :3, 3].copy() for i in (h, j, p))
        R = orto(a.W[:, p])
        u = unit(P - H)
        reto = (J - H) - u * ((J - H) * u).sum(1, keepdims=True)
        polo = unit(reto + .02 * (orto(a.W[:, p] @ a.E.inv[p]) @ np.array([0, -1., 0])))
        a._ik(nomes, l, P + np.outer(sobe, [0, 0, 1.]), polo, (-1, 0, 0), (1 - .03 * np.minimum(1, sobe / .01), .025))          # freio só onde o pé sobe: nos outros quadros ele dobraria à toa a perna esticada
        a._aplicar(p, em_torno(R @ np.swapaxes(orto(a.W[:, p]), -1, -2), a.W[:, p, :3, 3]))
    return a


# ------------------------------------------------------------------ revisão: a caça aos detalhes

BLOCO = 48                       # quadros posados por vez
NOVA = 'peca nova'
OUTRO = {'outra perna': 'perna', 'outro braco': 'braco'}         # o mesmo membro, só o do lado contrário
PARES = ('braco', 'tronco'), ('braco', 'cabeca'), ('braco', 'perna'), ('canela', 'cabeca'), ('canela', 'tronco'), ('canela', 'outra perna'), ('braco', 'outro braco')


def pares(m):
    """(pares, partes) de um modelo: os do skin.toml, os do corpo que ele não declarou e a peça nova contra a cabeça.

    Caso real: o projeto só declarava braço e língua, e o pé 14 cm dentro da cabeça, em 44% de um clipe do R, passava sem uma linha."""
    c = m.proj.cfg.get('colisao', {})
    ditos = [tuple(x) for x in c.get('pares', [])]
    partes = {k: dict(ossos='^(' + '|'.join(map(re.escape, v)) + ')$') for k, v in anatomia.volumes(m.E).items()} | c.get('partes', {})
    partes |= {k: partes[v] for k, v in OUTRO.items() if v in partes}
    if 'cabeca' in partes and len(v := _peca_nova(m, [partes[a]['ossos'] for a, b in ditos if b == 'cabeca' and a in partes])):
        partes[NOVA], ditos = dict(ossos='^(' + '|'.join(re.escape(m.E.nomes[i]) for i in np.unique(m.dom[v])) + ')$', vertices=v), ditos + [(NOVA, 'cabeca')]
    return ditos + [p for p in PARES if p not in ditos and all(k in partes for k in p)], partes


def _peca_nova(m, ja=()):
    """Vértices do que a skin pôs na malha e nenhum par do corpo confere: ilha que o original não tem, sem pele de membro nem de cabeça. `ja`: os ossos que o skin.toml já confere contra a cabeça.

    Caso real: a pedra do ombro de uma Annie atravessava o rosto em 13 quadros do ataque e a varredura dizia 0. Presa à clavícula, ela contava como tronco."""
    if m.original or not hasattr(m, 'modelo') or not (f := m.proj.orig(m.proj.rel(m.modelo, 'skn'))).is_file():
        return np.zeros(0, int)
    if not hasattr(m, 'ilhas_novas'):
        from .malha import componentes
        era = para_interno(fm.ler_skn(f)['v']['p'])
        lugar = np.unique(np.round(np.r_[era, m.pos], 4), axis=0, return_inverse=True)[1].ravel()
        nova, ilha = ~np.isin(lugar[len(era):], lugar[:len(era)]), np.unique(componentes(m.pos, m.F), return_inverse=True)[1].ravel()
        usado, conta = np.isin(np.arange(len(m.pos)), m.F), lambda k: np.bincount(ilha, k, ilha.max() + 1)
        V = anatomia.volumes(m.E)
        corpo = [m.E.id(o) for k in ('braco', 'perna', 'cabeca') for o in V.get(k, ())]
        corpo += [i for o in V.get('cabeca', ()) for i in m.E.descendentes(m.E.id(o))]                # cabelo, dente e língua moram na cabeça
        fica = (conta(nova & usado) > .5 * conta(usado)) & (conta(usado) >= 6) & (conta(usado & np.isin(m.dom, corpo)) == 0)
        m.ilhas_novas = np.flatnonzero(usado & fica[ilha])
    return m.ilhas_novas[~np.isin(m.dom[m.ilhas_novas], [i for o in ja for i in m.E.ids(o)])]


def _medir(pasta, modelo, clipe, original):
    from .imagens import Modelo
    from .projeto import Projeto
    proj = pasta if isinstance(pasta, Projeto) else Projeto(pasta)
    chave = (type(proj), str(proj.pasta), modelo, original)
    if chave not in _medir.g:
        _medir.g[chave] = Pele(Modelo(proj, modelo, original, textura=False))
    s = _medir.g[chave]
    W = s.m.matrizes(clipe) @ s.m.E.bind
    return medir(s, W, s.m.mostra(clipe, range(len(W))))


def invasoes(s, W, vis):
    """De cada par de `pares`: (a, b, pontos de a, onde estão (n,k,3), quais se veem (n,k), metros para dentro de b (n,k)); só (a, b) quando falta uma das partes nesta malha."""
    m, (dupla, partes), n = s.m, pares(s.m), len(W)
    sempre = [i for i, x in enumerate(m.nomes) if x in m.proj.cfg['colisao'].get('sempre', [])]
    ids = {k: v if (v := partes[k].get('vertices')) is not None else s.parte(partes[k]['ossos'], partes[k].get('submesh')) for k in {k for p in dupla for k in p}}
    A = {a: s.amostra(ids[a]) for a, _ in dupla if len(ids[a])}
    P, ver = {a: s.posar(W, k) for a, k in A.items()}, {a: s.visto(W, k, vis) for a, k in A.items()}
    D = {(a, b): np.zeros((n, len(A[a]))) for a, b in dupla if a in A and len(ids[b])}
    outro = lambda x: np.array([dict(l='r', r='l').get(l, '?') for l in s.lado[m.dom[x]]])
    for i in range(0, n, BLOCO):
        w, cascas = W[i:i + BLOCO], {}
        for a, b in D:
            if b not in cascas:
                cascas[b] = *s.casca(w, ids[b]), s.visto(w, ids[b], None if vis is None else vis[i:i + BLOCO]) | np.isin(s.sub[ids[b]], sempre)
            C, S, ha = cascas[b]
            for l in ('l', 'r') if b in OUTRO else ('',):
                meus, seus = (np.flatnonzero(x == l) if l else np.arange(len(x)) for x in (s.lado[m.dom[A[a]]], outro(ids[b])))
                for q in range(len(w)):
                    v = seus[ha[q, seus]]
                    if len(v) < 8 or not len(meus):
                        continue
                    c, p = C[q, v], P[a][i + q, meus]
                    k = np.flatnonzero(ver[a][i + q, meus] & (p > c.min(0)).all(1) & (p < c.max(0)).all(1))
                    if len(k):
                        volta, fundo_ = voltas(p[k], c, S[q, v])
                        D[a, b][i + q, meus[k]] = np.where(volta > .5, fundo_, 0)
    if (x := (NOVA, 'cabeca')) in D and D[x].any():                    # gola e capuz já nascem encostados na cabeça: só conta o que entra além do repouso
        p, (c, S) = s.posar(s.m.E.bind[None], A[NOVA])[0], (z[0] for z in s.casca(s.m.E.bind[None], ids['cabeca']))
        volta, fundo_ = voltas(p, c, S)
        D[x] = np.maximum(D[x] - np.where(volta > .5, fundo_, 0), 0)
    for a, b in dupla:
        yield (a, b, A[a], P[a], ver[a], D[a, b]) if (a, b) in D else (a, b)


def medir(s, W, vis, escala=1.):
    """{'braco dentro de tronco': (cm, quadro, % do clipe, onde, osso, {lado: `_do_lado`}), ..., 'estalo da malha', 'pé abaixo do chão', 'tranco'} de um clipe posado.
    `s`: a Pele; `vis` (n,submalhas); `escala`: tamanho em relação a um corpo de 1,9 m."""
    m, cfg, n, r = s.m, s.m.proj.cfg, len(W), {}
    for a, b, *x in invasoes(s, W, vis):
        if not x:
            continue
        ids, P, ver, d = x
        f = fundo(d, 2)                                                # a amostra tem um ponto a cada 3 cm: dois já são uma ponta de dedo
        q = int(f.argmax())
        k = d[q] > .5 * d[q].max()
        dono, seu = m.dom[ids], {}
        for l in np.unique(s.lado[dono]):
            j = np.flatnonzero(s.lado[dono] == l)
            seu[str(l)] = _do_lado(d[:, j], ver[:, j], .015 * escala, [m.E.nomes[z] for z in dono[j]])
        r[f'{a} dentro de {b}'] = (f.max() * 100, q, float((f > .015 * escala).mean() * 100), P[q, k].mean(0).tolist() if d.max() > 0 else None, m.E.nomes[dono[d[q].argmax()]], seu)
    solto = sorted({x.rsplit('_', 1)[0] for x in m.E.nomes if re.match(cfg['colisao'].get('apendices', r'^$'), x)})
    if len(solto) > 1:                                                 # um apêndice atravessando o outro
        L, pior = [tubo_do_apendice(s, W, g) for g in solto], (0., 0, 0., None, '')
        total = np.zeros(n)
        for a in range(len(L)):
            for b in range(a + 1, len(L)):
                d = L[a][1][:, :, None] + L[b][1][:, None] - np.linalg.norm(L[a][0][:, :, None] - L[b][0][:, None], axis=-1)
                f = d.max((1, 2))
                total = np.maximum(total, f)
                if f.max() * 100 > pior[0]:
                    q = int(f.argmax())
                    pior = (f.max() * 100, q, 0., L[a][0][q, d[q].max(1).argmax()].tolist(), solto[a] + ' em ' + solto[b])
        r['apendice dentro de apendice'] = (pior[0], pior[1], float((total > .01).mean() * 100), pior[3], pior[4])
    if n >= 5:                                                         # aresta que espicha e volta em 4 quadros: osso com escala ou posição maluca
        A = s.arestas
        P = s.posar(W, np.arange(len(m.pos))).astype('f4')
        L = np.linalg.norm(P[:, A[:, 0]] - P[:, A[:, 1]], axis=-1)
        V = s.visto(W, A[:, 0], vis) & s.visto(W, A[:, 1], vis)
        V = V[2:-2] & V[:-4] & V[4:]                                   # escondida numa das três poses não tem comprimento: não é 0, fica fora
        if V.any():                                                    # sem aresta para comparar, a medida não existe
            e = np.where(V, np.maximum(L[2:-2] - np.maximum(L[:-4], L[4:]), 0), -1)          # -1: nunca ganha de uma visível
            q, k = np.unravel_index(e.argmax(), e.shape)
            r['estalo da malha'] = (e[q, k] * 100, int(q) + 2, float((e.max(1) > .08).mean() * 100), P[q + 2, A[k]].mean(0).tolist(), m.E.nomes[m.dom[A[k, 0]]])
    pe = s.parte('Foot$|Toe$')
    if len(pe):                                                        # criatura sem pé ou sem mão com esses nomes: a medida não existe, e as outras continuam
        P = s.posar(W, pe)
        z = P[..., 2]
        r['pé abaixo do chão'] = (max(0, -z.min() * 100), int(z.min(1).argmin()), float((z.min(1) < -.03).mean() * 100), P[z.min(1).argmin()].mean(0).tolist())
    nomes = [x.lower() for x in m.E.nomes]
    oss = [nomes.index(x.lower()) for x in cfg['colisao'].get('tremor', ['Head', 'L_Hand', 'R_Hand', 'L_Foot', 'R_Foot']) if x.lower() in nomes]
    if n > 3 and oss:
        J = W[:, oss][..., :3, 3]
        a = np.linalg.norm(np.diff(J, 3, axis=0), axis=-1) * 100       # tranco: muda de aceleração de um quadro para outro
        q = int(a.max(1).argmax())
        r['tranco'] = (a.max(), q + 1, float((a.max(1) > 12).mean() * 100), J[q + 1, a[q].argmax()].tolist())
    return r


_medir.g = {}
LIMITE = {'apendice dentro de apendice': 3., 'estalo da malha': 8., 'pé abaixo do chão': 3., 'tranco': 45.}          # o resto: 1.5 cm
