"""O que acontece entre uma animação e a outra (`./f base trocas`).

O motor (lol-meta-wiki, engenharia reversa; nada disto está em documento da Riot): peso LINEAR no tempo, posição e escala em linha reta, rotação pelo caminho curto, um peso só para o corpo todo
(salvo máscara ou cascata), 0,2 s quando o par não está na tabela, clipe do mesmo grupo de fase entra no tempo do anterior. Pedido novo no meio parte da pose já misturada.
Suposição nossa: o clipe que sai continua andando enquanto some.

  trocas       cada linha é uma troca simulada: campeão, tipo, par, tempo, diferença de pose, degrau de velocidade, pé que escorrega
  passagens    clipes de passagem (idle -> run, ataque -> run...): QUANDO cada parte chega à pose nova. É aqui, e não na mistura, que a Riot dá tempo próprio a cada articulação
"""
import collections
import json
import numpy as np
from .. import estudo as es, formatos as fm
from ..esqueleto import orto, quat
from . import BASE, banco, extrair as ex, medir

PADRAO = 200.
PARADO, CORRE = ('Idle1', 'Idle', 'Idle1_Base', 'Idle_Base'), ('Run', 'Run1', 'Run_Base')
QUEM = dict(parado=PARADO, corre=CORRE, anda=('Walk', 'Run_Slow', 'Run_Injured'), corre_rapido=('Run_Haste', 'Run_Fast', 'Run_Homeguard'), ataque=('Attack1', 'Attack2', 'Attack3', 'Attack1_Base'), magia=('Spell1', 'Spell2', 'Spell3', 'Spell4'), virada=('Turn',))
TIPOS = ['parado>anda', 'parado>corre', 'anda>parado', 'corre>parado', 'anda>corre', 'corre>anda', 'corre>corre_rapido', 'corre_rapido>corre', 'parado>ataque', 'ataque>parado', 'corre>ataque', 'ataque>corre', 'ataque>ataque', 'ataque>magia',
         'magia>ataque', 'magia>corre', 'corre>magia', 'parado>magia', 'magia>parado', 'magia>magia']
SOLTO = ('ataque', 'magia', 'critico')                                            # clipe que acaba; os outros são ciclo
PARTES = ('quadril', 'peito', 'cabeca', 'mao', 'cotovelo', 'joelho', 'pe')
CURVAS = dict(reta=lambda u: u, smoothstep=lambda u: u * u * (3 - 2 * u), smootherstep=lambda u: u ** 3 * (u * (6 * u - 15) + 10), sai_suave=lambda u: 1 - (1 - u) ** 2, sai_suave3=lambda u: 1 - (1 - u) ** 3, entra_suave=lambda u: u ** 2, entra_suave3=lambda u: u ** 3)


def slerp(a, b, w):
    """a, b (...,4), w (...) -> quatérnio pelo caminho curto"""
    c = (a * b).sum(-1, keepdims=True)
    b = np.where(c < 0, -b, b)
    c = np.clip(np.abs(c), 0, 1)
    o, w = np.arccos(c), np.asarray(w)[..., None]
    s = np.sin(o)
    q = np.where(s < 1e-4, a + (b - a) * w, (np.sin((1 - w) * o) * a + np.sin(w * o) * b) / np.maximum(s, 1e-9))
    return q / np.linalg.norm(q, axis=-1, keepdims=True)


def nlerp(a, b, w):
    w = np.asarray(w)[..., None]
    q = a * (1 - w) + np.where((a * b).sum(-1, keepdims=True) < 0, -b, b) * w
    return q / np.linalg.norm(q, axis=-1, keepdims=True)


def misturar(A, B, w):
    """A, B = (T,R,S) com o mesmo número de quadros; w (n,) ou (n,J) -> (T,R,S), como o motor"""
    w = np.asarray(w, float)
    w = np.broadcast_to(w[:, None] if w.ndim == 1 else w, A[1].shape[:2])
    v = w[..., None]
    return A[0] * (1 - v) + B[0] * v, slerp(A[1], B[1], w), A[2] * (1 - v) + B[2] * v


def cascata(progresso, fundo, v):
    """Peso por junta quando o grafo usa cascata: a junta à distância `fundo` (0 raiz - 1 ponta) troca entre os progressos fundo-v e fundo. (n,) e (J,) -> (n,J)"""
    return np.clip((np.asarray(progresso)[:, None] - (fundo[None] - v)) / max(v, 1e-6), 0, 1)


def pesos(G, E):
    """Função progresso -> peso por junta, se o grafo tem cascata (só Vel'Koz e Aurelion Sol têm); senão None. A forma exata da cascata é inferida do nome e do valor, não confirmada no jogo."""
    v = G.cascata
    if not v:
        return None
    f = np.zeros(len(E))
    for i in range(len(E)):
        f[i] = f[E.pai[i]] + 1 if E.pai[i] >= 0 else 0
    f = v + (1 - v) * f / max(f.max(), 1)
    return lambda p: cascata(p, f, v)


class Graf:
    """O grafo de um conjunto, lido do banco: nome do clipe -> folha, tempo da mistura"""

    def __init__(self, grafo):
        q = banco.consultar
        self.g, self.C = grafo, {r['clipe']: r for r in q('SELECT * FROM clipes WHERE grafo=?', grafo)}
        base = grafo.split('/')[0] + '/0'
        self.M = {(r['de'], r['para']): r for g in dict.fromkeys((base, grafo)) for r in q('SELECT * FROM misturas WHERE grafo=?', g)}
        self.fase = {r['fase']: r['tipo'] for r in q('SELECT * FROM fases WHERE grafo=?', grafo)}
        self.baixo = {k.lower(): k for k in self.C}
        r = q('SELECT cascata FROM grafos WHERE grafo=?', grafo)
        self.cascata = float(r[0]['cascata'] or 0) if r else 0.

    @classmethod
    def do_bin(cls, nome, entradas):
        """O mesmo grafo lido direto de um BIN de animação (projeto ainda não instalado). entradas: [entrada do grafo], a base primeiro"""
        from .catalogo import linha_clipe, linha_mistura
        G = cls.__new__(cls)
        G.g, G.C, G.M, G.fase = nome, {}, {}, {}
        for e in entradas:
            G.cascata = float(fm.valor(e, 'mCascadeBlendValue') or 0)
            clipes = dict(fm.valor(e, 'mClipDataMap', []) or [])
            G.C = {l['clipe']: l for l, _ in (linha_clipe(nome, h, c, clipes, collections.Counter()) for h, c in clipes.items())}
            G.M.update({(r['de'], r['para']): r for r in (linha_mistura(nome, k, x) for k, x in fm.valor(e, 'mBlendDataTable', []) or [])})
            G.fase = {es.nome(h): fm.valor(x, 'mType', 0) for h, x in fm.valor(e, 'mSyncGroupDataMap', []) or []}
        G.baixo = {k.lower(): k for k in G.C}
        return G

    def folha(self, n, fim=False, fundo=0):
        """clipe -> clipe que toca de fato, sem condição: o de valor mais perto de zero, ou o primeiro. Sequência: o primeiro trecho para quem entra nela, o último (o ciclo) para quem sai (`fim`)"""
        c = self.C.get(n)
        if c is None or fundo > 6:
            return None
        if c['anm']:
            return n
        L = [f for _, f in sorted(json.loads(c['pares']), key=lambda x: abs(x[0]))] if c['pares'] else json.loads(c['filhos'] or '[]')
        for f in reversed(L) if fim and c['tipo'] == 'Sequencer' else L:
            if r := self.folha(f, fim, fundo + 1):
                return r
        return None

    def candidatos(self, cat):
        r = [self.baixo[n.lower()] for n in QUEM[cat] if n.lower() in self.baixo]
        if cat == 'virada':
            return r
        r = [n for n in r if (f := self.folha(n, True)) and self.C[f]['categoria'] in (cat, 'outro') or self.C[n]['categoria'] == cat]
        return (r or sorted(n for n, c in self.C.items() if c['categoria'] == cat and self.folha(n)))[:4 if cat in SOLTO else 2]

    def todos(self, cat):
        """Todo clipe da categoria que toca alguma coisa"""
        return sorted(n for n, c in self.C.items() if c['categoria'] == cat and self.folha(n))

    def tempo(self, a, b):
        """(ms, origem, clipe de passagem)"""
        for x, y in dict.fromkeys([(a, b), (self.folha(a, True), b), (a, self.folha(b)), (self.folha(a, True), self.folha(b))]):
            r = self.M.get((x, y))
            if r:
                return (r['ms'] if r['ms'] is not None else 0., 'passagem' if r['passagem'] else 'tabela', r['passagem'])
        return PADRAO, 'padrão', None


def esteira(m, A, fps, cat):
    """Velocidade do chão (x, y em % da altura por segundo) do clipe, lida na sola: zero para quem está parado, a da marcha para quem anda em ciclo, None quando não se sabe (passagem, golpe)."""
    if cat == 'parado':
        return np.zeros(2)
    if cat not in ('corre', 'corre_rapido', 'anda') or not {'pe_l', 'pe_r'} <= set(m['C']):
        return None
    r = medir.marcha(pontos_do_pe(m, m['E'].fk(*A)), fps)
    return None if r is None else r['esteira'] * np.array([np.sin(np.radians(r['esteira_dir'])), np.cos(np.radians(r['esteira_dir']))])


def pontos_do_pe(m, W):
    """(n,2,k,3) em % da altura: quatro pontos da sola de cada pé; sem malha no pé, o tornozelo"""
    pes = [m['C']['pe_l'], m['C']['pe_r']]
    S = [m['massa'].sola(m['E'], p, m['alt']) for p in pes] if m['massa'] else [[], []]
    if not all(S):
        return W[:, pes][:, :, None, :3, 3] / m['alt'] * 100
    return np.stack([np.stack([W[:, o] @ y for o, y in s], 1)[..., :3] for s in S], 1) / m['alt'] * 100


def escorrega(PM, PA, PB, w, eA, eB):
    """Quanto a mistura faz o pé escorregar ALÉM do que cada clipe já escorrega (% da altura, pior pé). P (n,2,k,3): k pontos de cada sola na mistura, só em A e só em B, a 60/s (vale (n,2,3)); e: velocidade do chão.
    O pé está no chão enquanto algum ponto dele está, e escorrega o que escorrega o ponto mais firme. Clipe misturado com ele mesmo dá zero."""
    PM, PA, PB = (P[:, :, None] if P.ndim == 3 else P for P in (PM, PA, PB))
    w = w[1:, None]
    chao = (1 - w)[..., None] * eA + w[..., None] * eB
    firme = lambda P, e: np.linalg.norm(np.diff(P[..., :2], axis=0) * 60 - np.asarray(e).reshape(-1 if np.ndim(e) == 3 else 1, 1, 1, 2), axis=-1).min(2)
    solo = PM[1:, ..., 2].min(2) <= PM[..., 2].min() + (4 if PM.shape[2] == 1 else 3)
    extra = firme(PM, chao) - (1 - w) * firme(PA, eA) - w * firme(PB, eB)
    return float((np.where(solo, np.maximum(extra, 0), 0).sum(0) / 60).max())


def _amostra(T, q, ciclo):
    n = len(T[1])
    q = np.asarray(q, float)
    q = q % (n - 1) if ciclo else np.clip(q, 0, n - 1)
    i = np.minimum(np.floor(q).astype(int), max(n - 2, 0))
    u = q - i
    j = np.minimum(i + 1, n - 1)
    return T[0][i] + (T[0][j] - T[0][i]) * u[:, None, None], slerp(T[1][i], T[1][j], np.broadcast_to(u[:, None], (len(q), T[1].shape[1]))), T[2][i] + (T[2][j] - T[2][i]) * u[:, None, None]


def simular(m, A, B, fa, fb, ms, saida, entrada, ca, cb, antes=5, depois=9, w=None):
    """A e B: (T,R,S); fa, fb: quadros por segundo no jogo. -> (W no mundo a 60/s, tempo em ms desde o começo da mistura, peso de B)"""
    dt = 1 / 60
    k = np.arange(-antes, int(np.ceil(ms / 1000 / dt)) + depois + 1)
    t = k * dt
    p = np.clip(t / max(ms / 1000, 1e-9), 0, 1) if ms > 0 else (t >= 0).astype(float)
    if ms <= 0:
        p[t < 0] = 0
    X, Y = _amostra(A, saida + t * fa, ca), _amostra(B, entrada + np.maximum(t, 0) * fb, cb)
    peso = p if w is None else w(p)
    return m['E'].fk(*misturar(X, Y, peso)), t * 1000, peso


def _uma(m, G, tipo, a, b, L, etapa='direta', principal=1):
    """Par que toca um clipe de passagem vira duas misturas: `entra` nele e `sai` dele, cada uma com o seu tempo na tabela."""
    a_, b_ = G.folha(a, True), G.folha(b)
    A, B = L(a_), L(b_)
    if A is None or B is None or A is B and tipo != 'ataque>ataque':
        return []
    ms, origem, passagem = G.tempo(a, b)
    if passagem and etapa == 'direta' and L(G.folha(passagem)):
        return _uma(m, G, tipo, a, passagem, L, 'entra', principal) + _uma(m, G, tipo, passagem, b, L, 'sai', principal)
    if passagem:                                                                  # passagem ilegível, ou dentro de outra
        ms, origem = PADRAO, 'padrão'
    E, C, alt = m['E'], m['C'], m['alt']
    ca, cb = tipo.split('>')[0] not in SOLTO and etapa != 'sai', tipo.split('>')[1] not in SOLTO and etapa != 'entra'
    na, nb = len(A[0][1]), len(B[0][1])
    fase = G.C[a_]['fase'] and G.C[a_]['fase'] == G.C[b_]['fase']
    usa = E.infl
    pontas = [C[k] for k in medir.PONTAS if k in C]
    pes = [C[k] for k in ('pe_l', 'pe_r') if k in C]
    r = []
    for quando, s in ((('1/2', .5),) if ca and not principal else (('0', 0.), ('1/4', .25), ('1/2', .5), ('3/4', .75)) if ca else (('fim', 1.),) if etapa == 'sai' else (('cortado a 50%', .5), ('fim', 1.))):
        saida = s * (na - 1)
        entrada = 0.
        if fase:
            entrada = (saida / A[1] * B[1]) % (nb - 1) if G.fase.get(G.C[a_]['fase'], 0) == 0 else saida / (na - 1) * (nb - 1)
        W, t, peso = simular(m, A[0], B[0], A[1], B[1], ms, saida, entrada, ca, cb, w=pesos(G, E))
        X = W[..., :3, 3] / alt * 100
        RA, RB = _amostra(A[0], [saida], ca), _amostra(B[0], [entrada], cb)
        d = es.entre(RA[1][0], RB[1][0])
        WA, WB = E.fk(*RA)[0, :, :3, 3] / alt * 100, E.fk(*RB)[0, :, :3, 3] / alt * 100
        v = np.diff(X[:, pontas or usa], axis=0) * 60
        n0 = int((t < -1e-6).sum())
        fim = n0 + int(np.ceil(ms / 1000 * 60))
        vn = np.linalg.norm(v, axis=-1).mean(1)
        va, vb = vn[:max(n0 - 1, 1)].mean(), vn[min(fim + 1, len(vn) - 1):].mean()
        deg = np.linalg.norm(np.diff(v, axis=0), axis=-1).max(1)
        q = {f'dif_{k}': float(np.mean([d[C[x]] for x in C if x.startswith(k)])) for k in PARTES if any(x.startswith(k) for x in C)}
        meio = slice(max(n0 - 1, 0), max(fim, n0 + 1))
        w_ = np.linspace(0, 1, 21)[1:-1]
        i = usa[int(d[usa].argmax())]
        ab = [np.repeat(z[1][:1, i], 19, 0) for z in (RA, RB)]
        l = dict(ch=G.g, tipo=tipo, etapa=etapa, de=a, para=b, quando=quando, ms=float(ms), quadros=float(ms * 30 / 1000), origem=origem, passagem=passagem, principal=principal, fase=int(bool(fase)), dif_media=float(d[usa].mean()), dif_p95=float(np.percentile(d[usa], 95)), dif_ponta=float(np.linalg.norm(WA - WB, axis=-1)[pontas or usa].mean()), **q,
                 sobra_a=float(max(0, na - 1 - saida) / A[1] * 1000) if not ca else None, sobreposicao=float(min(ms, (na - 1 - saida) / A[1] * 1000) / ms) if ms > 0 and not ca else (1. if ms > 0 else 0.),
                 vel_antes=float(va), vel_meio=float(vn[meio].mean()), vel_pico=float(vn[meio].max()), vel_depois=float(vb), puxao=float(vn[meio].max() / max(va, vb, 5.)),
                 degrau_entra=float(deg[max(n0 - 1, 0):n0 + 1].max()), degrau_sai=float(deg[max(fim - 2, 0):fim + 1].max()) if len(deg) > fim - 2 >= 0 else None, giro_por_s=float(d[usa].mean() / (ms / 1000)) if ms > 0 else None,
                 nlerp_erro=float(es.entre(slerp(*ab, w_), nlerp(*ab, w_)).max()))
        if len(pes) == 2 and ms > 0 and principal and np.ndim(peso) == 1:
            eA, eB = L(a_, 'esteira', m), L(b_, 'esteira', m)
            if eA is not None and eB is not None:
                so = lambda D, q0, f_, c_: pontos_do_pe(m, E.fk(*_amostra(D, q0 + np.maximum(t[meio], 0 if D is B[0] else -1e9) / 1000 * f_, c_)))
                l['pe_escorrega'] = escorrega(pontos_do_pe(m, W[meio]), so(A[0], saida, A[1], ca), so(B[0], entrada, B[1], cb), np.asarray(peso)[meio], eA, eB)
        r.append(medir._curto(l))
    return r


def _fases(m, G, L, n=8):
    """O MESMO par de clipes de andar trocado de vários jeitos, a partir de n pontos do ciclo: recomeçando do zero, no tempo do anterior (grupo de fase em segundos), na mesma fração do ciclo (grupo em fração), na mesma fração com UM ajuste fixo (as passadas desenhadas juntas) e no ponto que menos escorrega a cada saída (nenhum grupo de fase faz isso: é o piso). Só o que a fase faz: clipes, tempo e campeão são os mesmos."""
    r = []
    if not {'pe_l', 'pe_r'} <= set(m['C']):
        return r
    for x, y in (('corre', 'corre_rapido'), ('corre_rapido', 'corre'), ('corre', 'anda'), ('anda', 'corre')):
        a, b = G.candidatos(x), G.candidatos(y)
        if not a or not b:
            continue
        a_, b_ = G.folha(a[0], True), G.folha(b[0])
        A, B = L(a_), L(b_)
        if A is None or B is None or a_ == b_:
            continue
        eA, eB = L(a_, 'esteira', m), L(b_, 'esteira', m)
        if eA is None or eB is None:
            continue
        na, nb = len(A[0][1]) - 1, len(B[0][1]) - 1
        t = np.arange(0, int(round(PADRAO * .06)) + 1) / 60
        w = t / t[-1]
        pose = lambda D, q0, f: _amostra(D, q0 + t * f, True)
        PB = {}

        def um(f, g):
            X, Y = pose(A[0], f * na, A[1]), pose(B[0], g * nb, B[1])
            if g not in PB:
                PB[g] = pontos_do_pe(m, m['E'].fk(*Y))
            return escorrega(pontos_do_pe(m, m['E'].fk(*misturar(X, Y, w))), pontos_do_pe(m, m['E'].fk(*X)), PB[g], w, eA, eB)
        F = np.arange(n) / n
        todas = np.array([[um(f, g) for g in F] for f in F])
        r.append(dict(ch=G.g, tipo=f'{x}>{y}', de=a[0], para=b[0], zero=float(np.median(todas[:, 0])), tempo=float(np.median([um(f, (f * na / A[1] * B[1] % nb) / nb) for f in F])), fracao=float(np.median(np.diag(todas))), fixo=float(min(np.median(todas[np.arange(n), (np.arange(n) + k) % n]) for k in range(n))), melhor=float(np.median(todas.min(1))), acaso=float(np.median(todas)),
                      na_riot=int(bool(G.C[a_]['fase']) and G.C[a_]['fase'] == G.C[b_]['fase'])))
    return r


def _interrompe(m, G, L):
    """ataque -> corre cortado no meio por outra magia: o pedido novo parte da pose já misturada. Mede o degrau de velocidade e quanto falta para a pose."""
    c = [G.candidatos(k) for k in ('ataque', 'corre', 'magia')]
    if not all(c):
        return []
    c = [x[0] for x in c]
    passa = G.tempo(c[0], c[1])[2]
    passa = passa if passa and L(G.folha(passa)) else None
    if passa:
        c[1] = passa                                                                  # é a passagem que está entrando quando o pedido novo chega
    A, B, D = (L(G.folha(x, not i)) for i, x in enumerate(c))
    if A is None or B is None or D is None:
        return []
    t1, t2 = (PADRAO if x[2] else x[0] for x in (G.tempo(c[0], c[1]), G.tempo(c[1], c[2])))
    s = .5 * (len(A[0][1]) - 1)
    r = []
    for corte in (.25, .5, .75):
        T = t1 / 1000 * corte
        w = corte if t1 > 0 else 1.
        M = misturar(_amostra(A[0], [s + T * A[1]], False), _amostra(B[0], [T * B[1]], not passa), np.array([w]))           # pose congelada da mistura
        k = np.arange(0, int(np.ceil(t2 / 1000 * 60)) + 6)
        p = np.clip(k / 60 / max(t2 / 1000, 1e-9), 0, 1) if t2 > 0 else np.ones(len(k))
        W = m['E'].fk(*misturar([np.repeat(x, len(k), 0) for x in M], _amostra(D[0], k / 60 * D[1], False), p))
        X = W[..., :3, 3] / m['alt'] * 100
        i = [m['C'][x] for x in medir.PONTAS if x in m['C']] or list(m['E'].infl)
        v = np.linalg.norm(np.diff(X[:, i], axis=0), axis=-1).mean(1) * 60
        d = es.entre(M[1][0], _amostra(D[0], [0], False)[1][0])
        r.append(medir._curto(dict(ch=G.g, tipo='interrupção', principal=1, etapa='direta', de=f'{c[0]}>{c[1]}', para=c[2], quando=f'{corte:.0%} da mistura', ms=float(t2), quadros=t2 * .03, origem=G.tempo(c[1], c[2])[1], dif_media=float(d[m['E'].infl].mean()), dif_p95=float(np.percentile(d[m['E'].infl], 95)), vel_pico=float(v.max()), vel_depois=float(v[-3:].mean()))))
    return r


def _serie(m, G, L, cada=100., quantas=4):
    """Ordens em sequência: parado, corre, magia, corre, magia... uma a cada `cada` ms, cada mistura partindo da pose já misturada. Mede se o corpo acumula atraso ou salta."""
    c = [G.candidatos(k) for k in ('parado', 'corre', 'magia')]
    if not all(c):
        return []
    seq = [c[0][0], c[1][0], c[2][0], c[1][0], c[2][0]][:quantas + 1]
    D = [L(G.folha(x, not i)) for i, x in enumerate(seq)]
    if any(x is None for x in D):
        return []
    dt, r = 1 / 60, []
    k = int(round(cada / 1000 / dt))
    pose = lambda i, n, ini=0: _amostra(D[i][0], np.arange(ini, ini + n) * dt * D[i][1], i < 2 or i == 3)
    quadros, atual = [[y for y in pose(0, 6)]], [y[-1:] for y in pose(0, 6)]
    for i in range(1, len(seq)):
        ms = G.tempo(seq[i - 1], seq[i])
        T = (PADRAO if ms[2] else ms[0]) / 1000
        n = k if i < len(seq) - 1 else int(np.ceil(T / dt)) + 6
        p = np.clip(np.arange(1, n + 1) * dt / max(T, 1e-9), 0, 1) if T > 0 else np.ones(n)
        q = misturar([np.repeat(y, n, 0) for y in atual], pose(i, n), p)
        quadros.append(q)
        atual = [y[-1:] for y in q]
    W = m['E'].fk(*[np.concatenate([q[j] for q in quadros]) for j in range(3)])
    X = W[..., :3, 3] / m['alt'] * 100
    i = [m['C'][x] for x in medir.PONTAS if x in m['C']] or list(m['E'].infl)
    v = np.linalg.norm(np.diff(X[:, i], axis=0), axis=-1).mean(1) * 60
    return [medir._curto(dict(ch=G.g, tipo='interrupções seguidas', etapa='direta', de=seq[0], para='>'.join(seq[1:]), quando=f'a cada {cada:.0f} ms', ms=float(cada), quadros=cada * .03, origem='simulada', principal=1, vel_pico=float(v.max()), vel_meio=float(v[5:-6].mean()), vel_depois=float(v[-3:].mean())))]


def progresso(R, tolera=6.):
    """R (n,J,4): giro local de um clipe de passagem -> (falta, eixo), dois (J,n) de 0 a 1. NaN em junta que quase não muda.
    falta: 1 − ângulo até a pose final ÷ giro total. Vai abaixo de zero em quem se afasta do destino: desvio não é chegada.
    eixo: quanto já girou em torno do eixo que liga a primeira à última pose. Não vê o desvio para os lados; passa de 1 em quem vai além. Quem chega dando a volta pelo outro lado não termina em 1: aí esta conta não vale."""
    q0, q1 = R[0], R[-1]
    inv = q0 * [-1, -1, -1, 1]
    tot = es.entre(q0, q1)
    vezes = lambda a, b: np.concatenate([a[..., 3:] * b[..., :3] + b[..., 3:] * a[..., :3] + np.cross(a[..., :3], b[..., :3]), a[..., 3:] * b[..., 3:] - (a[..., :3] * b[..., :3]).sum(-1, keepdims=True)], -1)
    d, D = vezes(np.broadcast_to(inv, R.shape), R), vezes(inv, q1)
    D = np.where(D[..., 3:] < 0, -D, D)
    e = D[..., :3] / np.maximum(np.linalg.norm(D[..., :3], axis=-1, keepdims=True), 1e-9)
    giro = np.degrees(np.unwrap(2 * np.arctan2((d[..., :3] * e).sum(-1), d[..., 3]), axis=0))
    giro -= 360 * np.round(giro[:1] / 360)
    p = np.stack([1 - es.entre(R, q1[None]) / np.maximum(tot, 1e-6), giro / np.maximum(tot, 1e-6)])
    p[:, :, tot < tolera] = np.nan
    return p[0].T, p[1].T


def _passagem(m, k, anm, cat, w, fps):
    W, R, _, _, _, _, soma = ex.ler(w, anm, m['E'])
    n = len(R)
    if soma or n < 6 or n > 200:
        return []
    G = quat(orto(W[..., :3, :3]))
    (P, Q), r = progresso(G), []
    anda = es.entre(G[1:], G[:-1]).sum(0) / np.maximum(es.entre(G[0], G[-1]), 1e-6)
    t = np.arange(n) / (n - 1)
    for parte in PARTES:
        J = [j for x, j in m['C'].items() if x.startswith(parte) and np.isfinite(P[j]).all()]
        if not J:
            continue
        p, e = P[J].mean(0), Q[J].mean(0)
        volta = bool((np.abs(Q[J, -1] - 1) > .1).any())                          # chegou pelo outro lado: "metade do giro no eixo" não existe
        em = lambda v, y=p: float(t[np.argmax(y >= v - 1e-9)])                    # a primeira vez que chega lá
        fica = lambda v: float(t[min(np.flatnonzero(p < v - 1e-9)[-1] + 1, n - 1)]) if (p < v - 1e-9).any() else 0.      # e a partir de quando não sai mais
        erro = {c: float(np.sqrt(((f(t) - p) ** 2).mean())) for c, f in CURVAS.items()}
        melhor = min(erro, key=erro.get)
        r.append(medir._curto(dict(conteudo=k, categoria=cat, parte=parte, s=(n - 1) / fps, t10=em(.1), t50=em(.5), t90=em(.9), fica50=fica(.5), fica90=fica(.9), eixo50=None if volta else em(.5, e), passeia=float(np.mean(anda[J])), alem=None if volta else float(max(e.max() - 1, 0)), volta=float(-min(p.min(), 0)), curva=melhor, erro=erro[melhor], erro_reta=erro['reta'], graus=float(np.mean(es.entre(G[0, J], G[-1, J]))),
                                   forma=json.dumps([round(float(x), 3) for x in np.interp(np.linspace(0, 1, 11), t, p)]))))
    return r


PASSAGENS = ('entra_na_corrida', 'sai_da_corrida', 'sai_do_ataque', 'sai_da_magia', 'entra_no_passo', 'sai_do_passo')


def _campeao(ch, skin):
    q = banco.consultar
    s = q('SELECT s.*, k.wad FROM skins s JOIN campeoes k ON k.ch=s.ch WHERE s.ch=? AND s.skin=?', ch, skin)
    if not s or not s[0]['grafo'] or not s[0]['skl']:
        return 0, 0
    s = s[0]
    w = fm.Wad(str(es.campeoes()[s['wad']]))
    try:
        m = ex.abrir_modelo(w, ch, skin, s['skl'], s['skn'])
    except (KeyError, ValueError, AssertionError):
        return 0, 0
    G, cache = Graf(s['grafo']), {}

    def L(n, que=None, mod=None):
        if que:                                                                    # velocidade do chão, uma vez por clipe
            if (n, que) not in cache:
                cache[n, que] = esteira(mod, *L(n), G.C[n]['categoria'])
            return cache[n, que]
        if n not in cache:
            try:
                c = G.C[n]
                T, R, S, _, tem = fm.ler_anm(w.ler(int(c['anm'], 16)), m['E'].sk)
                cache[n] = ((T, R, S), 1 / c['tique'] if c['tique'] else 30.) if 3 <= len(T) <= 1500 else None
            except (KeyError, ValueError, TypeError):
                cache[n] = None
        return cache[n]
    r = []
    for t in TIPOS:
        a, b = t.split('>')
        feito = set()                                                              # o par pedido, não as linhas: quem tem passagem grava (a, passagem) e (passagem, b)
        for x in G.candidatos(a):
            for y in G.candidatos(b)[:3]:
                if x != y:
                    feito.add((x, y))
                    r += _uma(m, G, t, x, y, L)
        nas_principais = {(l['tipo'], l['etapa'], l['de'], l['para']) for l in r}  # e todo clipe da categoria pelo menos uma vez, contra o principal do outro lado: nenhum fica de fora
        pa, pb = G.candidatos(a), G.candidatos(b)
        for x, y in ([(x, pb[0]) for x in G.todos(a)] if pb else []) + ([(pa[0], y) for y in G.todos(b)] if pa else []):
            if x != y and (x, y) not in feito:
                feito.add((x, y))
                r += [l for l in _uma(m, G, t, x, y, L, principal=0) if (l['tipo'], l['etapa'], l['de'], l['para']) not in nas_principais]
    r += _interrompe(m, G, L) + _serie(m, G, L)
    p = []
    vistos = set()
    for c in q(f"SELECT c.anm, c.categoria, c.tique, a.conteudo, a.ch dono, a.pasta FROM clipes c JOIN anms a ON a.anm=c.anm WHERE c.grafo=? AND c.categoria IN ({','.join('?' * len(PASSAGENS))})", s['grafo'], *PASSAGENS):
        if c['conteudo'] in vistos:
            continue
        vistos.add(c['conteudo'])
        try:
            p += _passagem(m, c['conteudo'], c['anm'], c['categoria'], w, 1 / c['tique'] if c['tique'] else 30.)
        except (KeyError, ValueError, IndexError):
            continue
    c = banco.abrir()
    with c:
        banco.gravar(c, 'trocas', r, ['ch', 'tipo', 'etapa', 'de', 'para', 'quando'])
        banco.gravar(c, 'fases_simuladas', _fases(m, G, L), ['ch', 'tipo'])
        banco.gravar(c, 'passagens', [dict(ch=ch, skin=skin, **x) for x in p], ['conteudo', 'parte'])
        banco.gravar(c, 'trocas_feitas', [dict(ch=ch, skin=skin, trocas=len(r), passagens=len(p))], ['ch', 'skin'])
    c.close()
    return len(r), len(p)


def alvos():
    """Skin 0 dos campeões jogáveis e as skins do foco que têm grafo próprio."""
    q = banco.consultar
    foco = json.loads((BASE / 'dados/skins_foco.json').read_text())
    foco = {(x['ch'], x['skin']) for x in (foco['skins'] if isinstance(foco, dict) else foco) if x['entra']}
    prop = {(r['ch'], r['skin']) for r in q("SELECT ch, skin FROM skins WHERE grafo=ch||'/'||skin")}
    return [(r['ch'], 0) for r in q("SELECT ch FROM campeoes WHERE jogavel=1 ORDER BY ch")] + sorted(foco & prop - {(c, 0) for c, _ in foco})


def rodar(so=None, processos=4):
    from ..projeto import paralelo
    tem = {(r['ch'], r['skin']) for r in banco.consultar('SELECT ch, skin FROM trocas_feitas')} if banco.consultar("SELECT 1 FROM sqlite_master WHERE name='trocas_feitas'") else set()
    L = [x for x in alvos() if (not so or x[0] in so) and x not in tem]
    print(len(L), 'conjuntos por simular', flush=True)
    r = paralelo([(_campeao, *x) for x in L], processos) if L else []
    print(sum(a for a, _ in r), 'trocas,', sum(b for _, b in r), 'partes de clipes de passagem')
    return resumir()


def _pc(v, p=(10, 25, 50, 75, 90)):
    v = [x for x in v if x is not None and np.isfinite(x)]
    return [round(float(x), 3) for x in np.percentile(v, p)] if v else None


def definidas():
    """Todas as entradas das tabelas de mistura dos grafos-base (sem amostra), por tipo de troca; cada campeão pesa 1."""
    q = banco.consultar
    cat = {}
    for r in q("SELECT c.grafo, c.clipe, c.categoria FROM clipes c JOIN campeoes k ON c.grafo=k.ch||'/0' WHERE k.jogavel=1"):
        cat.setdefault(r['grafo'], {})[r['clipe']] = r['categoria']
    por = collections.defaultdict(lambda: collections.defaultdict(list))
    usa = {g: collections.Counter(c.values()) for g, c in cat.items()}
    for r in q("SELECT m.* FROM misturas m JOIN campeoes k ON m.grafo=k.ch||'/0' WHERE k.jogavel=1"):
        c = cat.get(r['grafo'], {})
        a, b = c.get(r['de']), c.get(r['para'])
        if a and b:
            por[f'{a}>{b}'][r['grafo']].append(-1. if r['passagem'] else r['ms'] or 0.)
    R = {}
    for t, d in por.items():
        a, b = t.split('>')
        tot = {g: u[a] * u[b] for g, u in usa.items() if u[a] and u[b]}
        cel = {g: [x for x in v if x >= 0] for g, v in d.items()}
        R[t] = dict(campeoes=len(d), campeoes_possiveis=len(tot), pares=sum(map(len, d.values())), pares_possiveis=sum(tot.values()), fora_da_tabela=round(1 - float(np.mean([min(len(d.get(g, ())) / n, 1) for g, n in tot.items()])), 3), ms=_pc([np.median(v) for v in cel.values() if v]), seco=round(float(np.mean([np.mean([x == 0 for x in v]) for v in cel.values() if v] or [0])), 3),
                    com_passagem=round(float(np.mean([any(x < 0 for x in v) for v in d.values()])), 3))
    return R


def _dono(ch):
    return ch.split('/')[0]


def _sinal(v):
    """teste do sinal, dos dois lados: chance de um desequilíbrio destes se fosse cara ou coroa"""
    from math import comb
    a, b = int(sum(x < 0 for x in v)), int(sum(x > 0 for x in v))                 # inteiro do Python: o do numpy estoura em 2 ** 64
    return min(1., 2 * sum(comb(a + b, i) for i in range(min(a, b) + 1)) / 2 ** (a + b)) if a + b else 1.


def _resumo_fases():
    """`_fases` com cada campeão pesando 1: escorregão do meio em cada jeito de entrar, e em quantos campeões a fase ajuda ou atrapalha"""
    R = {}
    F = banco.consultar('SELECT * FROM fases_simuladas')
    for t in sorted({r['tipo'] for r in F} | {'todas'}):
        C = collections.defaultdict(list)
        for r in F:
            if t in (r['tipo'], 'todas'):
                C[_dono(r['ch'])].append(r)
        J = ('zero', 'tempo', 'fracao', 'fixo', 'melhor', 'acaso')
        M = np.array([[np.median([x[j] for x in v]) for j in J] for v in C.values()])
        R[t] = dict(campeoes=len(M), **{j: _pc(M[:, i]) for i, j in enumerate(J)}, **{f'{j}_melhora_em': int((M[:, i] < M[:, 0]).sum()) for i, j in enumerate(J) if j in ('tempo', 'fracao')}, **{f'{j}_piora_em': int((M[:, i] > M[:, 0]).sum()) for i, j in enumerate(J) if j in ('tempo', 'fracao')},
                    **{f'p_{j}': _sinal(M[:, i] - M[:, 0]) for i, j in enumerate(J) if j in ('tempo', 'fracao')})
    return R


def _ordem(P):
    """Quem chega antes à metade, parte contra parte, no mesmo clipe: só vale como achado o que aparece nas TRÊS definições (falta menos da metade; e não volta mais; metade do giro no eixo), com 5 % de erro corrigido pelo número de pares."""
    R = {}
    for c, x in P.items():
        ps = [p for p in PARTES if p in x]
        pares = [(a, b) for i, a in enumerate(ps) for b in ps[i + 1:]]
        R[c] = []
        for a, b in pares:
            v = {}
            for k in ('t50_ms', 'fica50_ms', 'eixo50_ms'):
                d = []
                for ch in set(x[a]) & set(x[b]):
                    A, B = ({r['conteudo']: r[k] for r in x[z][ch] if r[k] is not None} for z in (a, b))
                    if q := [A[i] - B[i] for i in set(A) & set(B)]:
                        d.append(float(np.median(q)))
                v[k] = (round(float(np.median(d)), 1), _sinal(d), sum(z < 0 for z in d), sum(z > 0 for z in d)) if len(d) >= 20 else None
            if all(v.values()) and max(z[1] for z in v.values()) < .05 / len(pares) and len({z[2] > z[3] for z in v.values()}) == 1:
                R[c].append(dict(antes=a if v['t50_ms'][2] > v['t50_ms'][3] else b, depois=b if v['t50_ms'][2] > v['t50_ms'][3] else a, **{k: dict(ms=abs(z[0]), a_favor=max(z[2:]), contra=min(z[2:])) for k, z in v.items()}))
    return {c: v for c, v in R.items()}


def resumir():
    """Cada campeão pesa 1: mediana (ou fração) do conjunto, depois a mediana entre os conjuntos do campeão, e só então os percentis. Só os pares principais (o clipe que o jogo toca primeiro em cada categoria); os outros entram em `todos_os_clipes`."""
    q = banco.consultar
    por = collections.defaultdict(lambda: collections.defaultdict(list))
    T = q('SELECT * FROM trocas')
    for r in T:
        por[r['tipo']][r['ch']].append(r)

    def med(k, d):
        C = collections.defaultdict(list)
        for g, v in d.items():
            x = [y[k] for y in v if y.get(k) is not None]
            if x:
                C[_dono(g)].append(np.median(x))
        return _pc([np.median(x) for x in C.values()])

    def fracao(f, d):
        C = collections.defaultdict(list)
        for g, v in d.items():
            x = f(v)
            if x is not None:
                C[_dono(g)].append(x)
        return round(float(np.mean([np.mean(x) for x in C.values()])), 3) if C else None
    tipos = {}
    cols = ('ms', 'dif_media', 'dif_p95', 'dif_ponta', 'dif_quadril', 'dif_peito', 'dif_cabeca', 'dif_mao', 'dif_pe', 'puxao', 'vel_antes', 'vel_pico', 'vel_depois', 'degrau_entra', 'degrau_sai', 'pe_escorrega', 'giro_por_s', 'nlerp_erro', 'sobreposicao')
    par = lambda v: {(y['de'], y['para']) for y in v}
    for t, d in por.items():
        p = {g: x for g, v in d.items() if (x := [y for y in v if y['principal']])}
        E_ = {e: {g: x for g, v in p.items() if (x := [y for y in v if y['etapa'] == e])} for e in ('direta', 'entra', 'sai')}
        todos = {g: x for g, v in d.items() if (x := [y for y in v if y['etapa'] == 'direta'])}
        tipos[t] = dict(conjuntos=len(d), campeoes=len({_dono(g) for g in d}), simuladas=sum(map(len, d.values())), com_passagem=fracao(lambda v: float(any(y['etapa'] == 'entra' for y in v)), p), com_passagem_na_padrao=fracao(lambda v: float(any(y['etapa'] == 'entra' for y in v)), {g: v for g, v in p.items() if g.endswith('/0')}),
                        padrao_na_direta=fracao(lambda v: float(np.mean([y['origem'] == 'padrão' for y in v if y['etapa'] == 'direta'])) if any(y['etapa'] == 'direta' for y in v) else None, p),
                        **{e: dict(campeoes=len({_dono(g) for g in x}), **{k: med(k, x) for k in cols}) for e, x in E_.items() if x}, todos_os_clipes=dict(clipes=len({(g, z) for g, v in d.items() for ab in par(v) for z in ab}), **{k: med(k, todos) for k in ('ms', 'dif_media', 'dif_mao', 'puxao')}))
    P = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(list)))
    for r in q('SELECT * FROM passagens'):
        for k in ('t10', 't50', 't90', 'fica50', 'fica90', 'eixo50'):                                            # guardado como fração do clipe; aqui vira ms, clipe a clipe
            r[k + '_ms'] = None if r[k] is None else r[k] * r['s'] * 1000
        P[r['categoria']][r['parte']][_dono(r['ch'])].append(r)
    pas = {c: {p: dict(campeoes=len(d), clipes=sum(map(len, d.values())), **{k: _pc([np.median(y) for v in d.values() if (y := [x[k] for x in v if x[k] is not None])]) for k in ('s', 't10_ms', 't50_ms', 't90_ms', 'fica50_ms', 'fica90_ms', 'eixo50_ms', 'passeia', 'alem', 'graus')}, curva=dict(collections.Counter(x['curva'] for v in d.values() for x in v).most_common(4)),
                       forma=[round(float(x), 3) for x in np.median([np.median([json.loads(x['forma']) for x in v], 0) for v in d.values()], 0)]) for p, d in x.items()} for c, x in P.items()}
    r = dict(tipos=tipos, definidas=definidas(), passagens=pas, fases=_resumo_fases(), ordem=(O := _ordem(P)), ordens=sum(map(len, O.values())), simuladas=len(T), padrao_ms=PADRAO)
    (BASE / 'dados/trocas_resumo.json').write_text(json.dumps(r, ensure_ascii=False, indent=1))
    return r
