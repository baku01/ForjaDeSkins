"""Animação à mão, pose a pose, do jeito que animador trabalha.

Você escreve POSES inteiras (quadro, corpo, braços, olhar); a `Cena` cuida do que separa animação de boneco articulado:
  arco       a pose vira rotação de osso e é a ROTAÇÃO que interpola: a mão descreve curva, nunca linha reta
  arrasto    quadril puxa coluna, que puxa ombro, cotovelo, punho e dedos, cada um um pouco depois
  passagem   a curva passa do ponto e volta (spline com velocidade contínua); `segura` marca pose que assenta
  apoio      pé no chão fica no chão; se a perna não alcança, sobe o calcanhar, como gente
  impacto    o corpo afunda e vibra depois da pancada
  vida       pose segurada continua respirando e derivando (nunca congela)
Referencial: o do Animador (metros, frente -Y, esquerda +X, graus). As MÃOS são dadas a partir do próprio ombro e no
referencial do PEITO: x > 0 = para fora, y < 0 = para a frente, z > 0 = para cima. Assim a pose gira junto com o corpo.
"""
import numpy as np
from .animacao import Animador, corpo_padrao
from .esqueleto import em_torno, mover, orto, rot, suavizar, unit
from .transformacoes import quat

PADRAO = dict(quadril=(0, .04, 1.0), giro=(0, 0, 0), coluna=(0, 0, 0), olhar=(0, -1, 0), inclina=0., pescoco=.4, boca=5.,
              clE=(0, 0), clD=(0, 0), mE=(.25, -.15, -.5), mD=(.25, -.15, -.5), cE=(1, .6, -.2), cD=(1, .6, -.2),
              hE=(0, 0, 0), hD=(0, 0, 0), dE=12., dD=12.)
ARRASTO = dict(quadril=0., coluna=.7, clavicula=1.0, pescoco=1.3, cabeca=1.8, braco=(1.0, 1.7, 2.5), dedos=3.2, mandibula=1.)
GIRO = 30., 60.     # graus por quadro que `acertar` pode somar a uma junta: o maior do braço no clipe da Riot, entre estes dois


def _qmul(a, b):
    ax, ay, az, aw = np.moveaxis(a, -1, 0)
    bx, by, bz, bw = np.moveaxis(b, -1, 0)
    return np.stack([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz], -1)


def _exp(v):
    a = np.linalg.norm(v, axis=-1, keepdims=True)
    return np.concatenate([v * np.where(a < 1e-8, .5, np.sin(a / 2) / np.maximum(a, 1e-8)), np.cos(a / 2)], -1)


def _log(q):
    q = np.where(q[..., 3:] < 0, -q, q)
    s = np.linalg.norm(q[..., :3], axis=-1, keepdims=True)
    return q[..., :3] * np.where(s < 1e-8, 2., 2 * np.arctan2(s, q[..., 3:]) / np.maximum(s, 1e-8))


def _vetor(M):
    """Rotações (n,3,3) -> eixo vezes graus (n,3)."""
    return np.degrees(_log(quat(M)))


def _slerp(a, b, u):
    return _qmul(a, _exp(_log(_qmul(a * [-1, -1, -1, 1], b)) * u))


def _tangentes(d, h, segura, solta):
    """Velocidade em cada chave a partir das velocidades dos trechos. `solta` = quanto pode passar do ponto."""
    K = len(d) + 1
    w = np.zeros((K, *d.shape[1:]))
    for k in range(1, K - 1):
        if segura[k]:
            continue
        a, b = d[k - 1], d[k]
        m = (a * h[k] + b * h[k - 1]) / (h[k] + h[k - 1])
        lim = np.minimum(np.linalg.norm(a, axis=-1, keepdims=True), np.linalg.norm(b, axis=-1, keepdims=True)) * solta
        w[k] = m * np.minimum(1, lim / np.maximum(np.linalg.norm(m, axis=-1, keepdims=True), 1e-9))
    return w


def spline_rotacao(x, q, t, segura=None, solta=2., ciclo=False):
    """Quaternions-chave (K, 4) nos quadros x -> rotação em t. Bézier no grupo de rotações: velocidade contínua."""
    q, x = np.array(q, float), np.asarray(x, float)
    segura = np.zeros(len(x), bool) if segura is None else np.asarray(segura)
    if ciclo:
        L = x[-1] - x[0]
        x, q = np.r_[x[:-1] - L, x[:-1], x[:-1] + L, x[-1] + L], np.concatenate([q[:-1]] * 3 + [q[:1]])
        segura = np.r_[segura[:-1], segura[:-1], segura[:-1], segura[:1]]
    for k in range(1, len(q)):
        if q[k] @ q[k - 1] < 0:
            q[k] *= -1
    if len(x) == 1:
        return np.repeat(q, len(t), 0)
    h = np.diff(x)
    d = _log(_qmul(q[:-1] * [-1, -1, -1, 1], q[1:])) / h[:, None]
    w = _tangentes(d, h, segura, solta)
    t = np.clip(t, x[0], x[-1])
    i = np.clip(np.searchsorted(x, t, 'right') - 1, 0, len(x) - 2)
    u, hh = ((t - x[i]) / h[i])[:, None], h[i][:, None]
    p0, p3 = q[i], q[i + 1]
    p1, p2 = _qmul(p0, _exp(w[i] * hh / 3)), _qmul(p3, _exp(-w[i + 1] * hh / 3))
    a, b, c = _slerp(p0, p1, u), _slerp(p1, p2, u), _slerp(p2, p3, u)
    return unit(_slerp(_slerp(a, b, u), _slerp(b, c, u), u))


def spline(x, y, t, segura=None, solta=2., ciclo=False):
    """O mesmo para valores comuns (posição, abertura da boca)."""
    y, x = np.asarray(y, float).reshape(len(x), -1), np.asarray(x, float)
    segura = np.zeros(len(x), bool) if segura is None else np.asarray(segura)
    if ciclo:
        L = x[-1] - x[0]
        x, y = np.r_[x[:-1] - L, x[:-1], x[:-1] + L, x[-1] + L], np.concatenate([y[:-1]] * 3 + [y[:1]])
        segura = np.r_[segura[:-1], segura[:-1], segura[:-1], segura[:1]]
    h = np.diff(x)
    w = _tangentes(np.diff(y, axis=0) / h[:, None], h, segura, solta)
    t = np.clip(t, x[0], x[-1])
    i = np.clip(np.searchsorted(x, t, 'right') - 1, 0, len(x) - 2)
    u, hh = ((t - x[i]) / h[i])[:, None], h[i][:, None]
    return ((1 + 2 * u) * (1 - u) ** 2 * y[i] + u * (1 - u) ** 2 * hh * w[i] + u * u * (3 - 2 * u) * y[i + 1] + u * u * (u - 1) * hh * w[i + 1])


def deriva(n, semente, ciclo=False, periodo=38):
    """Ruído lento em [-1, 1] que dá vida a pose parada. Em ciclo, fecha."""
    g = np.random.default_rng(semente)
    v = max(1, round(n / periodo)) if ciclo else n / periodo
    t = np.arange(n) / max(1, n - 1)
    fs = [v, 2 * v, 3 * v] if ciclo else [v, 1.7 * v, 2.9 * v]
    return sum(a * np.sin(2 * np.pi * (f * t + g.random())) for a, f in zip((.62, .28, .10), fs))


class Cena:
    """Uma atuação. `pose(q, ...)` herda da anterior o que não for dito. `pe(lado, ...)` marca apoios no chão."""

    avisos = []         # de todas as cenas: quem roda os clipes mostra e esvazia

    ergue = 0.          # metros somados ao quadril das poses EM PÉ (some até .55 m): personagem que nunca estica o joelho lê como sentado (Riot: dobra mínima 7 a 15 graus por clipe)

    estende = .998      # quanto da perna pode ser usado antes de o calcanhar subir. Era .955, que é um joelho sempre dobrado 35 graus; a perna da Riot estica (0 a 15) em quase todo clipe

    def __init__(self, E, base, ciclo=False, corpo=None, arrasto=1., solta=2., vida=1., atraso=None, **inicial):
        """atraso: quadros a mais por parte, {'cabeca': 1.5, 'bracoE': 2, 'bracoD': 0, 'coluna': .5}: quem puxa sai antes, o resto segue. Tudo junto parece duro."""
        self.E, self.base, self.n, self.ciclo, self.corpo = E, base, len(base[0]), ciclo, corpo_padrao(E, corpo)
        self.arrasto, self.solta, self.vida = arrasto, solta, vida
        self.poses, self.pes, self.pancadas, self.extras = [], {}, [], []
        self.atraso, self.virada, self.fincado = atraso or {}, None, {}
        self.ult = {**PADRAO, **inicial}
        self.guia = self.dorso = self.doador = self.golpe = None
        self.presos = {}

    def pose(self, q, segura=False, **p):
        ruim = set(p) - set(PADRAO)
        if ruim:
            raise ValueError(f'pose desconhecida: {ruim}; existem {sorted(PADRAO)}')
        self.ult = {**self.ult, **p}
        self.poses.append((float(q), segura, dict(self.ult)))
        return self

    def repete(self, q, de, segura=False, **p):
        """Volta a uma pose já escrita (pelo quadro dela), com ajustes."""
        self.ult = dict(next(x for a, _, x in self.poses if a == de))
        return self.pose(q, segura, **p)

    def pe(self, lado, *chaves):
        """[(quadro, (x, y), {alto, ponta, fora, joelho})]. Duas chaves iguais = plantado; diferentes = passo em arco.

        alto: altura do pé acima do chão; ponta > 0 = ponta para baixo; fora = graus virados para fora.
        """
        self.pes[lado] = [(float(q), np.array(p, float), {'alto': 0., 'ponta': 0., 'fora': 14., 'arco': None, 'joelho': None, **(o[0] if o else {})}) for q, p, *o in chaves]
        return self

    def ritmar(self, *pares):
        """Muda o TEMPO sem mudar as poses: ritmar((4, 2.5), (8, 8), (13, 17)) leva o que estava em 4 para 2.5... Poses, pés e pancadas juntos."""
        de, para = np.array(pares, float).T
        f = lambda q: float(np.interp(q, de, para)) if de[0] <= q <= de[-1] else float(q)
        self.poses = [(f(q), s, p) for q, s, p in self.poses]
        self.pes = {l: [(f(q), p, o) for q, p, o in v] for l, v in self.pes.items()}
        self.pancadas = [(f(q), *r) for q, *r in self.pancadas]
        return self

    def relogio(self, doador, dano=None, dano_doador=None):
        """Poses suas, TEMPO de outro clipe: entre duas chaves, tronco e cada braço andam como a energia daquele grupo no doador (T, R, S deste esqueleto; quase sempre o clipe da Riot).
        Tira só o ritmo, nenhuma pose. É o remédio do golpe mole: a spline sozinha perde um terço do pico de velocidade. dano: quadro do golpe aqui; dano_doador: o mesmo nele.

        Deformação de tempo: Witkin e Popović, "Motion Warping", SIGGRAPH 1995. A energia por grupo é conta da casa."""
        if (dano is None) != (dano_doador is None):
            raise ValueError('diga os dois quadros do dano, o daqui e o do doador')
        self.doador = np.asarray(doador[1], float), dano, dano_doador
        return self

    def _relogios(self, x):
        """{grupo: função(quadros) -> quadros lidos na spline}. x: quadros das chaves, que ficam onde estão."""
        R, dano, la = self.doador
        E, n, m, c, r = self.E, self.n, len(R), self.corpo, {}
        v = np.linalg.norm(_log(_qmul(R[:-1] * [-1, -1, -1, 1], R[1:])), axis=-1)
        de, para = ((0, n - 1), (0, m - 1)) if dano is None else ((0, dano, n - 1), (0, la, m - 1))
        fino = np.arange(0, n - 1 + .05, .1)
        partes = dict(tronco=(*c['quadril'], *c['coluna'], c['pescoco'], c['cabeca']), **{f'braco{m_}': [i.format(l) for i in (c['clavicula'], *c['braco']) if i] for l, m_ in zip('LR', 'ED')})
        for g, nomes in partes.items():
            e = v[:, [E.id(i) for i in nomes]].mean(1)
            F = np.interp(np.interp(fino, de, para), np.arange(m), np.r_[0, np.cumsum(e + .1 * e.mean() + 1e-6)])       # o piso impede que a pose inteira passe num quadro só
            Fx = np.interp(x, fino, F)

            def le(t, F=F, Fx=Fx):
                t = np.asarray(t, float)
                i = np.clip(np.searchsorted(x, t, 'right') - 1, 0, len(x) - 2)
                u = (np.interp(t, fino, F) - Fx[i]) / (Fx[i + 1] - Fx[i])
                return np.where((t < x[0]) | (t > x[-1]), t, x[i] + u * (x[i + 1] - x[i]))
            r[g] = le
        return r

    def prender(self, osso, mao, quadro):
        """Arma que é osso solto passa a andar com a mão, pega como a Riot a pega em `quadro`: `prender(bate['peca'], bate['mao'], bate['quadro'])`, quando a ficha traz `mao`."""
        E, i, j = self.E, self.E.id(osso), self.E.id(mao)
        if i in E.descendentes(j) or j in E.descendentes(i):
            raise ValueError(f'{osso} e {mao} já andam juntos no esqueleto: não há o que prender')
        W = E.fk(*(np.asarray(x)[[min(int(quadro), self.n - 1)]] for x in self.base))[0]
        if abs(np.linalg.det(W[j, :3, :3])) < 1e-9 or abs(np.linalg.det(W[i, :3, :3])) < 1e-9:
            raise ValueError(f'no quadro {quadro} a Riot esconde {osso} ou {mao}: diga outro quadro, em que a arma está na mão')
        self.presos[i] = j, np.linalg.inv(W[j]) @ W[E.descendentes(i)]
        return self

    def acertar(self, osso, ponto, alvo, q, ate=None, bacia=.12):
        """A ponta que bate fica no alvo de `q` até `ate`: o punho mira, a bacia avança e o braço completa; os pés ficam.
        A correção entra nos 4 quadros anteriores, ou em mais, se girar rápido demais. O que faltar para o alvo fica em `Cena.avisos`, que a etapa mostra.
        osso: do braço para baixo (mão, garra, lâmina), ou o que `prender` pôs na mão; ponto: a ponta dela no repouso, `bate['ponta']`; alvo: (x, y, z) no mundo, da ficha: (lado, -alcance, altura).
        bacia: quanto ela pode andar, em alturas da cabeça."""
        i, E = self.E.id(osso), self.E
        solta = next((s for s in self.presos if i in E.descendentes(s)), None)
        de = i if solta is None else self.presos[solta][0]
        lado, eixo = next(((l, j) for l in 'LR' for x in self.corpo['braco'][::-1] if de in E.descendentes(j := E.id(x.format(l)))), (None, None))
        if lado is None:
            raise ValueError(f'{osso} não sai de nenhum braço. Arma solta: antes, prender(osso, mão, quadro). Pé: leve com pe(lado, (q, (x, y), {{"alto": z}})). Cabeça ou corpo: avance quadril e coluna na pose')
        self.golpe = i, lado, eixo, np.r_[np.asarray(ponto, float), 1.], np.asarray(alvo, float), q, q + 3 if ate is None else ate, bacia
        return self

    def _acertar(self, a):
        """Resolve o golpe só na janela dele. Antes e depois, cada junta leva a correção da ponta da janela, que entra acelerando, para no golpe e sai macia:
        mirar quadro a quadro na entrada, com a arma vindo de outro lado, virava a mão até 180 graus num quadro."""
        i, l, punho, ponto, alvo, q, ate, teto = self.golpe          # punho: a junta que mira. Lâmina do antebraço mira pelo cotovelo
        E, t, alt = self.E, np.arange(self.n), self.E.bind[self.E.id(a.c['cabeca']), 2, 3]
        q, ate = (int(np.clip(np.ceil(x), 0, self.n - 1)) for x in (q, ate))
        ate = max(q, ate)
        k, W0, fora = np.clip(t, q, ate), a.W.copy(), dict(getattr(a, 'fora', {}))
        juntas = [a.id(x, l) for x in a.c['braco']]
        local = lambda W, j: np.swapaxes(orto(W[:, E.pai[j]]), 1, 2) @ orto(W[:, j])
        riot = E.fk(*self.base)
        passo = np.clip(max(np.linalg.norm(_vetor(np.swapaxes(L[:-1], 1, 2) @ L[1:]), axis=1).max() for L in (local(riot, j) for j in juntas)), *GIRO)
        falta = lambda: np.linalg.norm((a.W[:, i] @ E.inv[i] @ ponto)[:, :3] - alvo, axis=1)[q:ate + 1]
        livre = None
        for limite in (180., passo, 1.5 * passo, 2.2 * passo, 180.):         # o alvo vem primeiro: a mão só vira mais devagar enquanto a ponta chega aonde chegaria sem limite
            a.W = W0.copy()
            andou = self._mirar(a, W0, juntas, punho, i, ponto, alvo, (q, ate), teto * alt, limite)
            livre = falta() if livre is None else livre
            if limite < 180 and (falta() < livre + .01 * alt).all():
                break
        muda = [_vetor(np.swapaxes(local(W0, j), 1, 2) @ local(a.W, j))[k] for j in juntas]
        a.W, a.fora = W0, fora
        cabe = lambda x, menor, pico: max(menor, pico * max(np.linalg.norm(m[x]) for m in muda) / passo)      # pico: a maior velocidade da rampa
        entra = np.clip((t - q) / max(min(cabe(q, 4, 2), q), 1) + 1, 0, 1)
        sai = np.clip((ate - t) / cabe(ate, 7, 1.5) + 1, 0, 1)
        w = (entra ** 2 * sai * sai * (3 - 2 * sai))[:, None]
        onde = lambda j: a.W[:, j, :3, 3].copy()
        for j in a.c['quadril']:
            a._aplicar(E.id(j), mover(w * andou[k]))
        for j, m in zip(juntas, muda):
            R = orto(a.W[:, j])
            a._aplicar(j, em_torno(R @ rot(m + 1e-9, np.linalg.norm(m, axis=1) * w[:, 0]) @ np.swapaxes(R, 1, 2), onde(j)))
        x = falta()
        if x.max() > .05 * alt:
            a.fora['acertar'] = f'faltaram {x.max():.2f} m ({x.max() / alt:.0%} da altura) para {E.nomes[i]} chegar ao alvo, no quadro {q + int(x.argmax())}'
            self.avisos.append(f'acertar: {a.fora["acertar"]}. Avance o quadril e o passo na pose, ou aumente `bacia`')

    def _mirar(self, a, W0, juntas, punho, i, ponto, alvo, janela, teto, limite):
        """O punho mira, a bacia avança e o braço completa, em todos os quadros. A mão não vira mais que `limite` graus por quadro na janela. -> quanto a bacia andou."""
        E, (q, ate), (ombro, cotovelo, mao) = self.E, janela, juntas
        l = self.golpe[1]
        ponta, onde = lambda: (a.W[:, i] @ E.inv[i] @ ponto)[:, :3], lambda j: a.W[:, j, :3, 3].copy()
        vai, quer = unit(ponta() - onde(punho)), unit(alvo - onde(punho))
        eixo = np.cross(vai, quer)
        graus = np.degrees(np.arctan2(np.linalg.norm(eixo, axis=1), (vai * quer).sum(1)))
        if np.linalg.norm(ponta() - onde(punho), axis=1).mean() > .15 * E.bind[E.id(a.c['cabeca']), 2, 3]:       # punho e garra não têm o que mirar
            a._aplicar(punho, em_torno(rot(eixo + 1e-9, graus), onde(punho)))
        L0, L = (orto(W0[:, j]) for j in (E.pai[mao], mao))
        L0, andou = np.swapaxes(L0, 1, 2) @ L, np.zeros((self.n, 3))
        r = E.bind[juntas, :3, 3]
        plano = np.cross(r[2] - r[0], r[1] - r[0])
        for _ in range(6):                              # bacia e braço dividem o que falta
            b = andou + (alvo - ponta()) * [.5, .5, .25]
            b *= np.minimum(1, teto / np.maximum(np.linalg.norm(b, axis=1, keepdims=True), 1e-9))
            for j in a.c['quadril']:
                a._aplicar(E.id(j), mover(b - andou))
            andou = b
            O, C, M, R = onde(ombro), onde(cotovelo), onde(mao), orto(a.W[:, mao])
            u = unit(M - O)
            polo, falta, W, G = C - O - u * ((C - O) * u).sum(1, keepdims=True), alvo - ponta(), a.W, []
            for onde_vai in (M, M + falta):             # o IK impõe a torção dele: vale só a diferença entre ficar e ir, e quadro sem falta não muda nada
                a.W = W.copy()
                a._ik(a.c['braco'], l, onde_vai, polo, plano, (.95, .045))
                G.append([a.W[:, j].copy() for j in (ombro, cotovelo)])
            um, dois = (orto(vai @ np.linalg.inv(fica)) for fica, vai in zip(*G))
            a.W = W
            a._aplicar(ombro, em_torno(um, O))          # só o giro: o osso não estica para alcançar
            a._aplicar(cotovelo, em_torno(dois @ np.swapaxes(um, 1, 2), onde(cotovelo)))
            L = orto(a.W[:, E.pai[mao]])
            C = np.swapaxes(L @ L0, 1, 2) @ R           # quanto a mão já virou da pose; o que passar do limite fica para o braço
            for z in range(q + 1, ate + 1) if limite < 180 else ():
                v = _vetor((C[z - 1].T @ C[z])[None])
                C[z] = C[z - 1] @ rot(v[0] + 1e-9, np.minimum(np.linalg.norm(v, axis=1), limite))[0]
            a._aplicar(mao, em_torno(L @ L0 @ C @ np.swapaxes(orto(a.W[:, mao]), 1, 2), onde(mao)))
        return andou

    def congelar(self, q, ate):
        """A pose do golpe FICA: segura a de `q` até `ate` e tira as que passariam por cima dela. Chame depois de `ritmar`."""
        x = max(k for k, _, _ in self.poses if k <= q + .01)
        self.poses = [p for p in self.poses if not x + .01 < p[0] <= ate + 1.5]
        return self.segurar(x, ate, 1.03)

    def segurar(self, q, ate, deriva=1.04):
        """Segura a pose do quadro `q` até `ate`, quase parada (afunda `deriva` na própria direção): é o contraste que faz o golpe estalar. Chame depois de `ritmar`."""
        i = max((i for i, (x, _, _) in enumerate(self.poses) if x <= q + .01), key=lambda i: self.poses[i][0])
        x, _, p = self.poses[i]
        self.poses[i] = (x, True, p)
        self.poses.append((float(ate), True, {**p, **{k: tuple(deriva * np.asarray(p[k], float)) for k in ('giro', 'coluna')}}))
        self.poses.sort(key=lambda a: a[0])
        return self

    def exagerar(self, k, ate=1e9, baixo=.42):
        """Afasta cada pose da pose média do clipe: k = 1.25 dá 25% mais contraste, sem mudar tempo, mãos nem pés. ate: não mexe nas poses depois desse quadro (a volta ao parado)."""
        m = {c: np.mean([p[c] for q, _, p in self.poses if q <= ate], 0) for c in ('quadril', 'giro', 'coluna', 'clE', 'clD', 'inclina')}

        def f(p):
            r = {**p, **{c: tuple(v + k * (np.asarray(p[c], float) - v)) if np.ndim(v) else float(v + k * (p[c] - v)) for c, v in m.items()}}
            r['quadril'] = (*r['quadril'][:2], max(baixo, r['quadril'][2]))
            return r
        self.poses = [(q, s, f(p) if q <= ate else p) for q, s, p in self.poses]
        return self

    def dosar(self, k, ate=1e9):
        """Encolhe só a inclinação do tronco (giro[0] e coluna[0]) em volta da média do clipe: k = .8 tira 20% do vaivém. É o remédio quando `./f arcos` diz que o tronco varre ou corre demais.
        ate: poses depois desse quadro ficam como estão (a que casa com o clipe seguinte)."""
        m = {c: np.mean([p[c][0] for _, _, p in self.poses]) for c in ('giro', 'coluna')}
        self.poses = [(q, s, {**p, **{c: (m[c] + k * (p[c][0] - m[c]), *p[c][1:]) for c in m}} if q <= ate else p) for q, s, p in self.poses]
        return self

    def guiar(self, *chaves):
        """O caminho do quadril em quadros FINAIS (não passa por `ritmar`): (quadro, x, y, z)... Manda sobre o `quadril` das poses. É o remédio quando `./f trajeto` diz que ele parte ou acaba longe do original."""
        self.guia = np.array(chaves, float)
        return self

    def dorsar(self, *chaves, solta=None, rosto=.85, bracos=0.):
        """A curva das costas em quadros FINAIS: (quadro, bacia, peito) em graus, + = para a frente, medidos como em `./f dorso`. A coluna reparte a diferença e o pescoço devolve `rosto` dela, para o olhar
        continuar no alvo. solta=(a, b): do quadro a ao b volta ao que as poses dizem (é ali que o clipe casa com o seguinte). Manda sobre `giro[0]` e `coluna[0]`, inclusive depois de `dosar` e `exagerar`.
        bracos: quanto os ombros devolvem; 1 = a mão fica onde as poses a puseram no mundo. Use quando o peito vira mais de 90 graus num quadro: presa a ele, a mão era arremessada 1,8 m."""
        self.dorso = np.array(chaves, float), solta, rosto, bracos
        return self

    def _dorsar(self, a):
        (ch, solta, rosto, bracos), c, t = self.dorso, a.c, np.arange(self.n, dtype=float)
        peso = np.ones(self.n) if solta is None else 1 - np.clip((t - solta[0]) / (solta[1] - solta[0]), 0, 1)
        peso = peso * peso * (3 - 2 * peso)

        def falta(osso, j):
            i = self.E.id(osso)
            z = orto(a.W[:, i] @ self.E.inv[i])[:, :, 2]
            d = np.interp(t, ch[:, 0], ch[:, j]) - np.degrees(np.arctan2(-z[:, 1], z[:, 2]))
            return peso * ((d + 180) % 360 - 180)
        antes = falta(c['coluna'][-1], 2)
        b = falta(c['quadril'][0], 1)
        G = em_torno(rot((1, 0, 0), b), a.pos(c['quadril'][0]))
        for i in c['quadril']:
            a._aplicar(self.E.id(i), G)
        d = falta(c['coluna'][-1], 2)
        for i, w in zip(c['coluna'], (.25, .35, .40)):
            a.girar(i, (1, 0, 0), w * d)
        for l in 'LR' if bracos else '':
            a.girar(c['braco'][0], (1, 0, 0), -bracos * antes, l)
        for i in ('pescoco', 'cabeca'):
            a.girar(c[i], (1, 0, 0), -.5 * 60 * np.tanh(rosto * np.where(antes < 0, .25, 1.) * antes / 60))              # mais de 60 graus o pescoço não dá; peito para trás: só um quarto, senão o queixo entra nele

    def balancar(self, k, rola=60., ate=1e9):
        """O peso de um lado a outro: k vezes o vaivém lateral do quadril já escrito, a bacia inclina `rola` graus por metro para o lado do apoio e a coluna compensa. É o remédio de cena em que o tronco
        atua em cima de pernas mortas (`./f arcos`: quadril 'vai de lado' e 'bamboleia' abaixo da faixa). ate: poses depois desse quadro ficam como estão."""
        m = float(np.mean([p['quadril'][0] for _, _, p in self.poses]))

        def f(p):
            d = k * (p['quadril'][0] - m)
            return {**p, 'quadril': (m + d, *p['quadril'][1:]), 'giro': (p['giro'][0], p['giro'][1] - rola * d, p['giro'][2]), 'coluna': (p['coluna'][0], p['coluna'][1] + 1.2 * rola * d, p['coluna'][2])}
        self.poses = [(q, s, f(p) if q <= ate else p) for q, s, p in self.poses]
        return self

    def impacto(self, q, afunda=.05, treme=2.5, dura=9.):
        """Pancada no quadro q: quadril afunda e o tronco vibra, amortecendo."""
        self.pancadas.append((q, afunda, treme, dura))
        return self

    def virar(self, graus, L=(), R=()):
        """Gira o corpo inteiro (graus por quadro) SEM patinar: cada pé fica cravado onde está e só acompanha o giro nos passos dados, L=((13, 16), (20, 23)).

        Os ossos de efeito da raiz ficam na direção do original."""
        self.virada = np.asarray(graus, float), {'L': L, 'R': R}
        return self

    def fincar(self, rumo, **ate):
        """Giro no próprio eixo em que o QUADRIL puxa: rumo = graus que `corpo_todo` vai girar; L=(q, solta, alcança): o pé fica virado para onde o corpo está no quadro q, solta e alcança o corpo no ar.
        Sem isto pés, quadril e ombros giram juntos e o personagem parece uma estátua num prato (medido no E do Zed: o quadril gira 95 graus com os pés parados)."""
        t = np.arange(self.n, dtype=float)
        for l, (q, solta, chega) in ate.items():
            u = np.clip((t - solta) / (chega - solta), 0, 1)
            self.fincado[l] = (np.interp(q, t, rumo) - rumo) * (1 - u * u * (3 - 2 * u))
        return self

    def _giro_do_pe(self, l):
        """-> (graus do apoio em cada quadro, subida do passo)."""
        g, passos = self.virada[0], self.virada[1][l]
        t = np.arange(self.n, dtype=float)
        em = lambda q: float(np.interp(q, t, g))
        y, alto = np.full(self.n, g[0]), np.zeros(self.n)
        for k, (a, b) in enumerate(passos):                  # pousa já virado para o meio do tempo em que vai ficar no chão
            prox = passos[k + 1][0] if k + 1 < len(passos) else None
            alvo = em((b + prox) / 2) if prox is not None else g[-1]
            u = np.clip((t - a) / (b - a), 0, 1)
            y = y + (alvo - y) * u * u * (3 - 2 * u)
            alto += np.sin(np.pi * u) * min(.16, .03 + .0016 * abs(alvo - y[max(0, int(a))]))
        return y, alto

    def depois(self, f):
        """f(animador) roda no fim, antes dos pés (ex.: girar tudo para a direção do clipe)."""
        self.extras.append(f)
        return self

    # ------------------------------------------------------------------
    def _chaves(self):
        """Resolve cada pose uma vez com o Animador: 1 'quadro' por chave. -> (R local, posição do quadril)."""
        K = len(self.poses)
        X = {k: np.array([np.asarray(p[k], float) for _, _, p in self.poses]) for k in PADRAO}
        a = Animador(self.E, tuple(np.repeat(x[:1], K, 0) for x in self.base), self.corpo)
        a.neutro()
        a.quadril(X['quadril'], X['giro'][:, 0], X['giro'][:, 1], X['giro'][:, 2])
        a.coluna(*X['coluna'].T)
        peito = self.E.id(a.c['coluna'][-1])
        for l, s, cl, m, c, h, d in (('L', 1, 'clE', 'mE', 'cE', 'hE', 'dE'), ('R', -1, 'clD', 'mD', 'cD', 'hD', 'dD')):
            a.clavicula(l, X[cl][:, 0], X[cl][:, 1])
            R = orto(a.W[:, peito] @ self.E.inv[peito])
            omb = a.pos(a.c['braco'][0], l)
            alvo = omb + np.einsum('nij,nj->ni', R, X[m] * [s, 1, 1])
            a.braco(l, alvo, np.einsum('nij,nj->ni', R, X[c] * [s, 1, 1]), tuple(X[h].T))
            a.dedos(l, X[d])
        a.cabeca(X['olhar'], X['inclina'], self.ult['pescoco'])
        a.mandibula(X['boca'])
        self.fora = a.fora if hasattr(a, 'fora') else {}
        return a.saida(), X, a

    def fazer(self):
        """-> Animador com o clipe pronto (acrescente o que quiser e chame `saida`)."""
        self.poses.sort(key=lambda x: x[0])
        if self.ciclo and self.poses[-1][0] < self.n - 1:
            self.poses.append((self.n - 1., self.poses[0][1], self.poses[0][2]))
        x, seg = np.array([p[0] for p in self.poses]), np.array([p[1] for p in self.poses])
        if self.ergue:
            u = lambda z: float(np.clip((z - .55) / .35, 0, 1))
            self.poses = [(q, s_, {**p, 'quadril': (*p['quadril'][:2], p['quadril'][2] + self.ergue * u(p['quadril'][2]) ** 2 * (3 - 2 * u(p['quadril'][2])))}) for q, s_, p in self.poses]
        (T, R, S), X, k = self._chaves()
        a, n, t = Animador(self.E, self.base, self.corpo), self.n, np.arange(self.n, dtype=float)
        a.neutro()
        T0, R0, S0 = self.E.para_local(a.W, self.base, sorted(a.mexidos))
        E, c = self.E, a.c
        atraso = {}
        for i in c['quadril']:
            atraso[E.id(i)] = 0.
        for j, i in enumerate(c['coluna']):
            atraso[E.id(i)] = ARRASTO['coluna'] * j
        atraso.update({E.id(c[z]): ARRASTO[z] for z in ('pescoco', 'cabeca', 'mandibula') if c[z]})
        for l in 'LR':
            if c['clavicula']:
                atraso[E.id(c['clavicula'].format(l))] = ARRASTO['clavicula']
            for i, v in zip(c['braco'], ARRASTO['braco']):
                atraso[E.id(i.format(l))] = v
            for pad in (c['dedos'], c['polegar']):
                for i in E.ids(pad.format(l)):
                    atraso[i] = ARRASTO['dedos']
        mais = {}                           # o atraso pedido passa de pai para filho dentro da parte
        for parte, quais in (('coluna', c['coluna']), ('cabeca', [x for x in (c['pescoco'], c['cabeca'], c['mandibula']) if x]), *((f'braco{m}', [x.format(l) for x in (c['clavicula'], *c['braco']) if x]) for l, m in zip('LR', 'ED'))):
            for i in quais:
                mais[E.id(i)] = self.atraso.get(parte, 0.)
        for l, m in zip('LR', 'ED'):
            for pad in (c['dedos'], c['polegar']):
                mais.update({i: self.atraso.get(f'braco{m}', 0.) for i in E.ids(pad.format(l))})
        tempo = self._relogios(x) if self.doador and len(x) > 1 else None
        bracos = {i: f'braco{m}' for l, m in zip('LR', 'ED') for i in E.descendentes(E.id((c['clavicula'] or c['braco'][0]).format(l)))}
        grupo = {i: bracos.get(i, 'tronco') for i in atraso}
        for i, d in atraso.items():
            tt = (tempo[grupo[i]](t) if tempo else t) - d * self.arrasto - mais.get(i, 0.)     # o atraso vem depois do relógio: a pose do quadro do dano não muda
            if self.ciclo:
                tt = np.mod(tt, n - 1)
            R0[:, i] = spline_rotacao(x, R[:, i], tt, seg, self.solta, self.ciclo)
        a = Animador(E, (T0, R0, S0), self.corpo)
        for i, (j, junto) in self.presos.items():
            a.prender(i, j, junto)
        q = spline(x, X['quadril'], tempo['tronco'](t) if tempo else t, seg, self.solta, self.ciclo)
        if self.guia is not None:
            q = suavizar(np.stack([np.interp(t, self.guia[:, 0], self.guia[:, j]) for j in (1, 2, 3)], 1), .5, self.ciclo)
        treme = np.zeros(n)
        for q0, af, tr, dura in self.pancadas:
            u = np.clip(t - q0, 0, None)
            e = np.exp(-u / dura) * (u > 0)
            q[:, 2] -= af * e * np.sin(np.pi * np.clip(u / (dura * .9), 0, 4)) * 1.4
            treme += tr * e * np.sin(2 * np.pi * u / 5.)
        v = self.vida
        q += v * np.stack([.006 * deriva(n, 1, self.ciclo), .005 * deriva(n, 2, self.ciclo), .007 * deriva(n, 3, self.ciclo, 30)], -1)
        ids = [E.id(i) for i in c['quadril']]
        D = q - a.W[:, ids[0], :3, 3]
        for i in ids:
            a._aplicar(i, em_torno(np.tile(np.eye(3), (n, 1, 1)), np.zeros(3)) + _tr(D))
        for j, i in enumerate(c['coluna']):
            a.girar(i, (1, 0, 0), treme * (.5 - .3 * j) + v * 1.0 * deriva(n, 10 + j, self.ciclo, 30)).girar(i, (0, 0, 1), v * .8 * deriva(n, 20 + j, self.ciclo, 52))
        for s, l in ((1, 'L'), (2, 'R')):
            if c['clavicula']:
                a.girar(c['clavicula'], (0, 1, 0), v * 1.6 * deriva(n, 30 + s, self.ciclo, 30), l)
            a.girar(c['braco'][0], (1, .3, 0), v * 1.8 * deriva(n, 40 + s, self.ciclo, 44) + .7 * treme, l)
            a.girar(c['braco'][1], (1, 0, .4), v * 2.2 * deriva(n, 50 + s, self.ciclo, 36) - .7 * treme, l)
        a.girar(c['cabeca'], (0, 0, 1), v * 1.6 * deriva(n, 60, self.ciclo, 46)).girar(c['cabeca'], (1, 0, 0), v * 1.2 * deriva(n, 61, self.ciclo, 40) - .5 * treme)
        if self.dorso is not None:
            self._dorsar(a)
        a._Rq = orto(a.W[:, ids[-1]] @ E.inv[ids[-1]])
        if self.virada:
            a.corpo_todo(graus=self.virada[0], efeitos=False)
            a._Rq = orto(a.W[:, ids[-1]] @ E.inv[ids[-1]])
        if self.golpe:
            self._acertar(a)
        self._pernas(a)
        a.fora = {**self.fora, **getattr(a, 'fora', {})}
        for f in self.extras:
            f(a)
        return a

    def _trilha(self, l):
        """Tornozelo, ponta e giro do pé em cada quadro."""
        n, ch = self.n, self.pes[l]
        t = np.arange(n, dtype=float)
        if self.ciclo:                      # repete as chaves uma volta antes e depois
            L = n - 1
            ch = [(q - L, p, o) for q, p, o in ch] + ch + [(q + L, p, o) for q, p, o in ch]
        P, al, po, fo = np.zeros((n, 2)), np.zeros(n), np.zeros(n), np.zeros(n)
        for f in range(n):
            i = max([k for k, c in enumerate(ch) if c[0] <= t[f]], default=0)
            q0, p0, o0 = ch[i]
            q1, p1, o1 = ch[min(i + 1, len(ch) - 1)]
            u = np.clip((t[f] - q0) / max(1e-6, q1 - q0), 0, 1)
            d = np.linalg.norm(p1 - p0)
            e = u * u * (3 - 2 * u)
            passo = d > .015 and max(o0['alto'], o1['alto']) < .02 and not o1.get('desliza')
            P[f] = p0 + (p1 - p0) * (e if passo or d > .015 else u)
            al[f] = o0['alto'] + (o1['alto'] - o0['alto']) * e
            po[f] = o0['ponta'] + (o1['ponta'] - o0['ponta']) * e
            fo[f] = o0['fora'] + (o1['fora'] - o0['fora']) * e
            if passo:                       # solta o calcanhar, voa em arco, aterrissa de calcanhar
                arco = o1['arco'] if o1['arco'] is not None else .05 + .10 * min(d, .8)
                al[f] += arco * np.sin(np.pi * u ** .8)
                po[f] += 34 * np.sin(np.pi * np.clip(u * 1.5, 0, 1)) - 12 * np.sin(np.pi * np.clip(u * 2 - 1, 0, 1))
        return P, al, po, fo

    def _pernas(self, a):
        E, n = self.E, self.n
        qd = a._Rq
        for l, s in (('L', 1), ('R', -1)):
            if l not in self.pes:
                continue
            P, al, po, fo = self._trilha(l)
            if self.virada:
                y, sobe = self._giro_do_pe(l)
                P, al, fo = np.einsum('nij,nj->ni', rot((0, 0, 1), y)[:, :2, :2], P), al + sobe, fo + y * s
            if l in self.fincado:
                y = self.fincado[l]
                P, fo = np.einsum('nij,nj->ni', rot((0, 0, 1), y)[:, :2, :2], P), fo + y * s
            h, j, p = (E.bind[E.id(x.format(l)), :3, 3] for x in a.c['perna'])
            d = E.bind[E.id(a.c['dedao'].format(l)), :3, 3] if a.c['dedao'] else p * [1, 1, .3] - [0, p[2], 0]          # sem dedo: a bola do pé fica à frente do tornozelo, tanto quanto ele é alto
            comp = np.linalg.norm(j - h) + np.linalg.norm(p - j)
            quad = a.pos(a.c['perna'][0], l)
            yaw = rot((0, 0, 1), fo * s)

            def tornozelo(pt):              # gira em torno da bola do pé: calcanhar sobe, dedo fica
                R = yaw @ rot((1, 0, 0), pt)
                bola = np.c_[P, al + d[2]] + np.einsum('nij,j->ni', yaw, (d - p) * [1, 1, 0])
                return bola + np.einsum('nij,j->ni', R, p - d)
            extra = np.zeros(n)
            for g in np.arange(0, 58, 3.):  # menor subida de calcanhar que alcança
                falta = np.linalg.norm(tornozelo(np.maximum(po, 0) + extra) - quad, axis=1) > comp * self.estende
                extra = np.where(falta, g, extra)
            extra = suavizar(np.maximum(extra, suavizar(extra, 1., self.ciclo)), 1., self.ciclo)
            pt = po + extra
            frente = qd @ np.array([0, -1., 0])
            polo = frente * .7 + np.einsum('nij,j->ni', yaw, np.array([0, -1., 0])) + qd[:, :, 0] * s * .30
            a.perna(l, tornozelo(pt), polo * [1, 1, .3] + [0, 0, .1], (pt, fo, 0), -np.clip(pt, 0, 55) * .75 * (al < .05), macio=(self.estende - .014, .012))


def _tr(D):
    M = np.zeros((len(D), 4, 4))
    M[:, :3, 3] = D
    return M
