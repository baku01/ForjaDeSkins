"""Animador: poses por quadro-chave com cinemática inversa, gravadas nos ossos da Riot.

Três jeitos de usar, do mais barato ao mais trabalhoso:
  1. sobrepor: abrir o clipe da Riot e girar alguns ossos (`girar`, `mandibula`).
  2. recriar: `neutro()` e desenhar tudo com `quadril`, `coluna`, `mao`, `pe` (clipe novo).
  3. física por cima: `forja.tecido.simular` no resultado.
Convenção: metros, Z cima, frente -Y, esquerda +X. Ângulos em graus.
"""
import re
from functools import cached_property

import numpy as np
from .anatomia import corpo_amplo
from .esqueleto import em_torno, mover, orto, quat, rot, trs, unit, suavizar

CORPO = dict(quadril=['RootUpper', 'Root_lower'], coluna=['Spine1', 'Spine2', 'Spine3'], pescoco='Neck', cabeca='Head', mandibula='Jaw',
             clavicula='{}_Clavicle', braco=['{}_Shoulder', '{}_Elbow', '{}_Hand'], perna=['{}_Hip', '{}_KneeLower', '{}_Foot'], dedao='{}_Toe',
             dedos=r'^{}_(Index|Middle|Ring|Pinky)\d', polegar=r'^{}_Thumb\d')
OPCIONAL = 'mandibula', 'clavicula', 'dedao'         # há esqueleto sem: o corpo se move igual, e fica None


COMO = dict(quadril="['OSSO que leva o corpo todo']", coluna="['OSSO', ...] da bacia ao peito", pescoco="'OSSO'", cabeca="'OSSO'",
            braco="['{}_ombro', '{}_cotovelo', '{}_mão']", perna="['{}_coxa', '{}_joelho', '{}_pé']")


class Corpo(dict):
    """{parte: osso ou ossos}. Parte que falta só dá erro quando alguém precisa dela."""

    def __missing__(self, k):
        outras, E = [x for x in COMO if x not in self and x != k], self.E
        ossos = [E.nomes[i] for i in E.ordem if i in set(map(int, E.pai))][:40]          # os que levam outro: ponta de dedo e de pano não ajuda
        raise ValueError(f'não reconheci {k} neste esqueleto. Passe corpo=dict({k}={COMO.get(k, "...")})' + ', com {} no lugar do L e do R' * ('{}' in COMO.get(k, ''))
                         + (f'. Se for usar, também não achei {", ".join(outras)}' if outras else '') + f'. Ossos daqui: {", ".join(ossos)}')


def corpo_padrao(E, corpo=None):
    """As partes deste esqueleto: o que veio em `corpo`, os nomes de `CORPO` que existem todos, e o resto pela anatomia."""
    N, C = {n.lower() for n in E.nomes}, corpo_amplo(E)

    def sobe(i):
        r = [i]
        while E.pai[r[-1]] >= 0:
            r.append(int(E.pai[r[-1]]))
        return r

    def comum(*partes):
        """Ossos de que todas as partes pendem, do mais baixo à raiz."""
        L = [sobe(C[p]) for p in partes] if set(partes) <= set(C) else [[]]
        return [i for i in L[0] if all(i in x for x in L)]
    par = lambda *partes: [f'{{}}{E.nomes[C[p + "_l"]][1:]}' for p in partes] if all(p + l in C for p in partes for l in ('_l', '_r')) else None
    alto, pernas = comum('cabeca', 'ombro_l', 'ombro_r'), comum('coxa_l', 'coxa_r')
    tudo = [i for i in alto if i in pernas]                    # a bacia que move o corpo é o osso de que tudo pende (`Root`), não o `Pelvis`: dele em geral só saem as pernas
    sem = 'coxa_l' not in C and 'coxa_r' not in C              # cauda, fumaça ou perna de nome próprio: o topo leva tudo, e quem quiser pé passa `perna`
    r = dict(quadril=tudo[:1] or (alto[-1:] + pernas[:1] if alto and pernas else alto[-1:] if sem else None), braco=par('ombro', 'cotovelo', 'mao'), perna=par('coxa', 'joelho', 'pe'))
    r['coluna'] = [i for i in alto if i not in (r['quadril'] or ()) and i not in tudo and i != C.get('pescoco')][2::-1] or None
    r = {k: v and [x if isinstance(x, str) else E.nomes[x] for x in v] for k, v in r.items()}
    r.update({k: E.nomes[C[k]] for k in ('pescoco', 'cabeca') if k in C}, dedao=(par('dedo') or [None])[0])
    r['mandibula'] = next((E.nomes[i] for i in (E.descendentes(C['cabeca']) if 'cabeca' in C else ()) if re.fullmatch(r'(c_)?(lower_?)?jaw', E.nomes[i], re.I)), None)
    cl = int(E.pai[C['ombro_l']]) if 'ombro_l' in C else -1
    r['clavicula'] = f'{{}}{E.nomes[cl][1:]}' if cl >= 0 and cl not in alto and E.nomes[cl][:2].lower() == 'l_' else None
    for k, v in CORPO.items():
        if all(x.format(l).lower() in N for x in ([v] if isinstance(v, str) else v) for l in 'LR') or k in ('dedos', 'polegar'):
            r[k] = v
    r.update(corpo or {})
    r = Corpo({k: v for k, v in r.items() if v or k in OPCIONAL})
    r.E = E
    return r


def curva(n, chaves, ciclo=False):
    """Interpola [(quadro, valor), ...] em n quadros sem passar do ponto (Hermite monótono).

    Valor escalar ou vetor. Repetir o valor em dois quadros = segurar a pose. Quadros-chave
    próximos = golpe rápido. Em ciclo, o quadro n-1 repete o 0.
    """
    k = sorted((float(q), np.atleast_1d(np.asarray(v, float))) for q, v in chaves)
    x, y = np.array([a for a, _ in k]), np.array([b for _, b in k])
    if ciclo:
        L = n - 1
        m = x < L
        x, y = x[m], y[m]
        x, y = np.r_[x - L, x, x + L], np.concatenate([y] * 3)
    f = np.clip(np.arange(n), x[0], x[-1]).astype(float)
    if len(x) == 1:
        r = np.repeat(y, n, 0)
    else:
        h = np.diff(x)[:, None]
        d = np.diff(y, axis=0) / h
        t = np.zeros_like(y)
        t[1:-1] = np.where(d[:-1] * d[1:] > 0, 2 * d[:-1] * d[1:] / np.where(d[:-1] + d[1:] == 0, 1, d[:-1] + d[1:]), 0)
        i = np.clip(np.searchsorted(x, f, 'right') - 1, 0, len(x) - 2)
        u = ((f - x[i]) / h[i, 0])[:, None]
        r = ((1 + 2 * u) * (1 - u) ** 2 * y[i] + u * (1 - u) ** 2 * h[i] * t[i] + u * u * (3 - 2 * u) * y[i + 1] + u * u * (u - 1) * h[i] * t[i + 1])
    return r[:, 0] if r.shape[1] == 1 else r


def onda(n, voltas=1, fase=0.):
    """Seno que fecha o ciclo: `voltas` inteiras em n quadros."""
    return np.sin(2 * np.pi * (voltas * np.arange(n) / max(1, n - 1) + fase))


class Animador:
    def __init__(self, E, base, corpo=None):
        """base = (T, R, S) do clipe da Riot: dá a duração, a escala das armas e os ossos não tocados."""
        self.E, self.base, self.n = E, base, len(base[0])
        self.corpo = corpo
        self.W = E.fk(*base)
        self.mexidos = set()
        self._desc, self.presos = {}, {}

    @cached_property
    def c(self):
        """As partes do corpo. Só se procuram quando alguém as pede."""
        return corpo_padrao(self.E, self.corpo)

    # ---------------------------------------------------------------- básico
    def id(self, x, lado=None):
        return x if isinstance(x, (int, np.integer)) else self.E.id(x.format(lado) if lado else x)

    def desc(self, i):
        if i not in self._desc:
            d = set(self.E.descendentes(i))
            for osso, mao in self.presos.items():               # a peça presa anda com a mão, e não com o pai dela
                s = set(self.E.descendentes(osso))
                d = d if i in s else d | s if mao in d else d - s
            self._desc[i] = sorted(d)
        return self._desc[i]

    def prender(self, osso, mao, junto):
        """Daqui em diante `osso` e o que pende dele andam com `mao`. junto: matrizes (4,4) de cada um deles vistas da mão, na ordem de `E.descendentes`."""
        i, j = self.id(osso), self.id(mao)
        self.W[:, self.E.descendentes(i)] = self.W[:, j][:, None] @ junto
        self.mexidos |= set(self.E.descendentes(i))
        self.presos[i], self._desc = j, {}
        return self

    def _aplicar(self, i, G):
        """Multiplica o osso i e tudo que pende dele por G (n,4,4)."""
        d = self.desc(i)
        self.W[:, d] = G[:, None] @ self.W[:, d]
        self.mexidos.add(i)

    def pos(self, osso, lado=None):
        return self.W[:, self.id(osso, lado), :3, 3].copy()

    def neutro(self, manter=r'Weapon|Shuriken|Blob|Crit|blade|Buffbone|_World'):
        """Zera o corpo para o repouso, guardando escala e os ossos que casam com `manter`."""
        T, R, S = (np.array(x, float) for x in self.base)
        t, r, _ = self.E.sk.locais()
        m = [i for i, n in enumerate(self.E.nomes) if not re.search(manter, n, re.I)]
        T[:, m], R[:, m] = t[m], r[m]
        self.W = self.E.fk(T, R, S)
        self.mexidos |= set(m)
        return self

    def girar(self, osso, eixo, graus, lado=None):
        """Gira o osso (e filhos) em torno de si, com eixo no referencial do PERSONAGEM."""
        i = self.id(osso, lado)
        g = np.broadcast_to(graus, self.n)
        self._aplicar(i, em_torno(rot(eixo, g), self.W[:, i, :3, 3]))
        return self

    def girar_local(self, osso, eixo_bind, graus, lado=None):
        """Como `girar`, mas o eixo acompanha o osso (dado no repouso). Bom para dedo e mandíbula."""
        i = self.id(osso, lado)
        ax = np.einsum('nij,j->ni', orto(self.W[:, i] @ self.E.inv[i]), np.asarray(eixo_bind, float))
        R = np.stack([rot(a, g) for a, g in zip(ax, np.broadcast_to(graus, self.n))])
        self._aplicar(i, em_torno(R, self.W[:, i, :3, 3]))
        return self

    # ---------------------------------------------------------------- corpo
    def corpo_todo(self, desloca=(0, 0, 0), eixo=(0, 0, 1), graus=0., pivo=(0, 0, 0), efeitos=True):
        """Translada/gira o personagem inteiro (salto, giro). Use antes dos pés.

        efeitos=False deixa quietos os ossos-raiz de efeito (Buffbone_*, C_Buffbone_*): num clipe da Riot refeito eles JÁ estão na
        direção do original, e girá-los de novo põe o míssil e o clarão atrás do personagem.
        """
        G = mover(np.broadcast_to(desloca, (self.n, 3))) @ em_torno(rot(eixo, np.broadcast_to(graus, self.n)), np.asarray(pivo, float))
        for i in np.flatnonzero(self.E.pai < 0):
            if efeitos or 'buffbone' not in self.E.nomes[i].lower():
                self._aplicar(i, G)
        return self

    def quadril(self, pos, inclina=0., rola=0., gira=0.):
        """Posição absoluta do quadril. inclina > 0 = para a frente; gira > 0 = para a esquerda dele."""
        ids = [self.id(x) for x in self.c['quadril']]
        p = self.W[:, ids[0], :3, 3].copy()
        R = rot((0, 0, 1), np.broadcast_to(gira, self.n)) @ rot((1, 0, 0), np.broadcast_to(inclina, self.n)) @ rot((0, 1, 0), np.broadcast_to(rola, self.n))
        G = mover(np.broadcast_to(pos, (self.n, 3)) - p) @ em_torno(R, p)
        for i in ids:
            self._aplicar(i, G)
        self._Rq = R
        return self

    def _frente(self):
        """Eixos do tronco no quadro: lado, frente e cima do quadril."""
        R = getattr(self, '_Rq', np.tile(np.eye(3), (self.n, 1, 1)))
        return R

    def coluna(self, inclina=0., rola=0., gira=0., pesos=(.25, .35, .40)):
        """Reparte a curva entre as vértebras: nunca dobra tudo num osso só. Coluna com menos vértebras que pesos (campeão antigo tem duas): os que sobram dividem o giro inteiro."""
        R, k = self._frente(), len(self.c['coluna'])
        if k < len(pesos):
            pesos = [w * sum(pesos) / sum(pesos[:k]) for w in pesos[:k]]
        for o, w in zip(self.c['coluna'], pesos):
            i = self.id(o)
            for e, g in (((1, 0, 0), inclina), ((0, 1, 0), rola), ((0, 0, 1), gira)):
                ax = R @ np.array(e, float)
                M = np.stack([rot(a, x) for a, x in zip(ax, np.broadcast_to(np.asarray(g, float) * w, self.n))])
                self._aplicar(i, em_torno(M, self.W[:, i, :3, 3]))
        return self

    def cabeca(self, olhar=(0, -1, 0), rola=0., pescoco=.4):
        """Aponta o rosto para uma direção do mundo, dividindo com o pescoço."""
        h, k = self.id(self.c['cabeca']), self.id(self.c['pescoco'])
        o = unit(np.broadcast_to(np.asarray(olhar, float), (self.n, 3)))
        for i, w in ((k, pescoco), (h, 1.)):
            R = orto(self.W[:, h] @ self.E.inv[h])
            y = -o
            x = unit(np.cross(y, [0, 0, 1.]))
            alvo = np.stack([x, y, np.cross(x, y)], -1)
            alvo = np.stack([rot(a, r) for a, r in zip(o, np.broadcast_to(rola, self.n))]) @ alvo
            D = alvo @ np.swapaxes(R, -1, -2)
            self._aplicar(i, em_torno(_parcial(D, w), self.W[:, i, :3, 3]))
        return self

    def mandibula(self, graus):
        """> 0 abre a boca."""
        return self.girar_local(self.c['mandibula'], (1, 0, 0), graus) if self.c['mandibula'] else self

    def clavicula(self, lado, sobe=0., avanca=0.):
        s = 1 if lado == 'L' else -1
        if not self.c['clavicula']:
            return self
        self.girar(self.c['clavicula'], (0, -1, 0), np.asarray(sobe) * s, lado)
        return self.girar(self.c['clavicula'], (0, 0, -1), np.asarray(avanca) * s, lado)

    # ---------------------------------------------------------------- membros
    def _ik(self, nomes, lado, alvo, polo, plano, macio=(.84, .13)):
        """macio = (onde o freio começa, quanto ainda anda), em fração do alcance. (.84, .13) nunca deixa a dobra abaixo de ~28 graus: bom para braço, mas a perna que empurra a corrida precisa de (.93, .06)."""
        a, b, c = (self.id(x, lado) for x in nomes)
        E = self.E
        A = self.W[:, a, :3, 3]
        l1, l2 = np.linalg.norm(E.bind[b, :3, 3] - E.bind[a, :3, 3]), np.linalg.norm(E.bind[c, :3, 3] - E.bind[b, :3, 3])
        v = np.broadcast_to(alvo, (self.n, 3)) - A
        L = np.linalg.norm(v, axis=1)
        x = L / (l1 + l2)               # alvo além do alcance = membro esticado e mão/pé fora do lugar
        self.esticado = max(getattr(self, 'esticado', 0.), float(x.max()))
        self.fora = getattr(self, 'fora', {})
        if x.max() > 1.02:
            self.fora[f'{nomes[2].format(lado)}'] = f'{x.max() * 100:.0f}% q{x.argmax()} ({(x > 1.02).mean() * 100:.0f}% do tempo)'
        m0, m1 = macio
        x = np.where(x < m0, x, m0 + m1 * (1 - np.exp(-(x - m0) / m1)))       # alcance macio: nunca trava esticado
        d = np.maximum(x * (l1 + l2), abs(l1 - l2) * 1.05)
        u = v / np.maximum(L, 1e-6)[:, None]
        polo = np.broadcast_to(np.asarray(polo, float), (self.n, 3))
        q = unit(polo - u * (polo * u).sum(1, keepdims=True))
        ca = np.clip((l1 ** 2 + d ** 2 - l2 ** 2) / (2 * l1 * d), -1, 1)
        J = A + u * (ca * l1)[:, None] + q * (np.sqrt(1 - ca ** 2) * l1)[:, None]
        C = A + u * d[:, None]
        # referencial (direção, normal do plano) no repouso e no alvo: controla a torção
        nb = unit(np.asarray(plano, float))

        def fr(x, n):
            x = unit(x)
            n = unit(n - x * (n * x).sum(-1, keepdims=True))
            return np.stack([x, n, np.cross(x, n)], -1)
        N = np.cross(u, q)
        for i, p0, p1, x0, x1 in ((a, E.bind[a, :3, 3], E.bind[b, :3, 3], A, J), (b, E.bind[b, :3, 3], E.bind[c, :3, 3], J, C)):
            R = fr(x1 - x0, N) @ fr(p1 - p0, nb).T
            esc = np.linalg.norm(self.W[:, i, :3, :3], axis=1)
            M = np.tile(np.eye(4), (self.n, 1, 1))
            M[:, :3, :3] = (R @ orto(E.bind[i])) * esc[:, None]
            M[:, :3, 3] = x0
            self._aplicar(i, M @ np.linalg.inv(self.W[:, i]))
        self.W[:, self.desc(c)] = mover(C - self.W[:, c, :3, 3])[:, None] @ self.W[:, self.desc(c)]
        self.mexidos.add(c)
        return R

    def braco(self, lado, alvo, polo=None, mao=(0, 0, 0)):
        """Leva o punho ao alvo. polo = para onde aponta o cotovelo. mao = (dobra, abre, torce).
        ATENÇÃO: a dobra vai ao contrário no lado direito (o eixo já nasce espelhado e ainda leva o sinal). Poses prontas foram acertadas a olho com isso; em conta espelhada, multiplique a dobra por +1/-1."""
        E, s = self.E, 1 if lado == 'L' else -1
        a, b, c = (E.bind[self.id(x, lado), :3, 3] for x in self.c['braco'])
        u = unit(c - a)
        pb = unit((b - a) - u * ((b - a) @ u))          # o cotovelo do repouso já dobra um pouco
        polo = (s * .5, .8, -.3) if polo is None else polo
        self._ik(self.c['braco'], lado, alvo, polo, np.cross(u, pb))
        i = self.c['braco'][2]
        eixo = unit(c - b)
        lat = unit(np.cross(eixo, (0, -1, 0)))
        for ax, g in ((lat, mao[0]), (np.cross(eixo, lat), mao[1]), (eixo, mao[2])):
            if np.any(g):
                self.girar_local(i, ax, np.asarray(g) * s, lado)
        return self

    def perna(self, lado, tornozelo, polo=(0, -1, .1), pe=(0, 0, 0), dedao=0., macio=(.93, .06)):
        """Leva o tornozelo ao alvo e orienta o pé no MUNDO. pe = (ponta p/ baixo, gira p/ fora, rola)."""
        s = 1 if lado == 'L' else -1
        self._ik(self.c['perna'], lado, tornozelo, polo, (-1, 0, 0), macio)
        i = self.id(self.c['perna'][2], lado)
        R = rot((0, 0, 1), np.broadcast_to(np.asarray(pe[1], float) * s, self.n)) @ rot((1, 0, 0), np.broadcast_to(pe[0], self.n)) @ rot((0, 1, 0), np.broadcast_to(np.asarray(pe[2], float) * s, self.n))
        M = np.tile(np.eye(4), (self.n, 1, 1))
        M[:, :3, :3] = R @ orto(self.E.bind[i])
        M[:, :3, 3] = self.W[:, i, :3, 3]
        self._aplicar(i, M @ np.linalg.inv(self.W[:, i]))
        if np.any(dedao) and self.c['dedao']:
            self.girar_local(self.c['dedao'], (1, 0, 0), dedao, lado)
        return self

    def dedos(self, lado, fecha=0., polegar=None, abre=0.):
        """Fecha a mão: positivo dobra para a palma, em todas as falanges."""
        s = 1 if lado == 'L' else -1
        E = self.E
        h = self.id(self.c['braco'][2], lado)
        for pad, g in ((self.c['dedos'], fecha), (self.c['polegar'], fecha if polegar is None else polegar)):
            for i in E.ids(pad.format(lado)):
                f = [j for j in range(len(E)) if E.pai[j] == i]
                d = unit(E.bind[f[0] if f else i, :3, 3] - E.bind[i if f else E.pai[i], :3, 3])
                palma = unit(np.array([-s, .0, -.25]))
                self.girar_local(i, unit(np.cross(d, palma)), g)
        return self

    # ---------------------------------------------------------------- outra criatura no clipe da Riot
    def rumo(self):
        """Giro do quadril em graus ao longo do clipe (contínuo): para refazer um clipe guardando a direção dele."""
        i = self.id(self.c['quadril'][-1])
        R = orto(self.W[:, i] @ self.E.inv[i])
        return np.degrees(np.unwrap(np.arctan2(R[:, 1, 0] - R[:, 0, 1], R[:, 0, 0] + R[:, 1, 1])))

    def encarnar(self, baixa=.08, curva=18., base=1.25, joelho=.35, garra=12., forca=1.):
        """Troca a postura mantendo a ação: desce o quadril, curva as costas, alarga a base e abre os joelhos.

        O olhar e a orientação dos pés continuam os da Riot, e o tornozelo volta ao mesmo apoio. Deitado ou de
        ponta-cabeça o efeito some sozinho. Valores negativos servem para o contrário: criatura leve e ereta.
        """
        ids, hd = [self.id(x) for x in self.c['quadril']], self.id(self.c['cabeca'])
        q = orto(self.W[:, ids[-1]] @ self.E.inv[ids[-1]])
        t = np.clip((q[:, 2, 2] - .25) / .45, 0, 1)
        w = forca * t * t * (3 - 2 * t)
        rosto = orto(self.W[:, hd] @ self.E.inv[hd])
        pes = {}
        for l in 'LR':
            a, b, c = (self.id(x, l) for x in self.c['perna'])
            H, K, P = (self.W[:, i, :3, 3].copy() for i in (a, b, c))
            fora = q[:, :, 0] * (1 if l == 'L' else -1) * [1, 1, 0]
            # perna quase reta não diz para onde o joelho aponta: a ponta do pé desempata, senão ele vira de um quadro a outro
            bico = orto(self.W[:, c] @ self.E.inv[c]) @ np.array([0, -1., 0])
            polo = suavizar(np.clip((K - .5 * (H + P)) / .10, -2, 2) + .5 * bico + (joelho * w)[:, None] * fora, 1.2)
            lat = np.einsum('ni,ni->n', P - self.W[:, ids[-1], :3, 3], fora)
            pes[l] = P + (np.clip(lat, 0, .5) * (base - 1) * w)[:, None] * fora, polo, orto(self.W[:, c])
        for i in ids:
            self._aplicar(i, mover(np.outer(w, [0, 0, -baixa])))
        self._Rq = q
        self.coluna(curva * w)
        for l in 'LR':
            self.clavicula(l, 5 * w, 10 * w)
            alvo, polo, R = pes[l]
            self._ik(self.c['perna'], l, alvo, polo, (-1, 0, 0))
            c = self.id(self.c['perna'][2], l)
            self._aplicar(c, em_torno(R @ np.swapaxes(orto(self.W[:, c]), -1, -2), self.W[:, c, :3, 3]))
            self.dedos(l, garra * w)
        for i, f in ((self.id(self.c['pescoco']), .4), (hd, 1.)):       # rosto inteiro (com a inclinação) onde a Riot pôs
            D = rosto @ np.swapaxes(orto(self.W[:, hd] @ self.E.inv[hd]), -1, -2)
            self._aplicar(i, em_torno(_parcial(D, f), self.W[:, i, :3, 3]))
        return self

    # ---------------------------------------------------------------- saída
    def misturar(self, outra, peso):
        """Mistura com outra pose global (n,J,4,4): peso 0 = esta, 1 = outra. Interpola no espaço local."""
        a, b = self.E.para_local(self.W, self.base, range(len(self.E))), self.E.para_local(outra, self.base, range(len(self.E)))
        w = np.broadcast_to(peso, self.n)[:, None, None]
        qa, qb = a[1], np.where((a[1] * b[1]).sum(-1, keepdims=True) < 0, -b[1], b[1])
        self.W = self.E.fk(a[0] * (1 - w) + b[0] * w, unit(qa * (1 - w) + qb * w), a[2] * (1 - w) + b[2] * w)
        self.mexidos |= set(range(len(self.E)))
        return self

    def saida(self):
        """(T, R, S) prontos para `gravar_anm`. Só recalcula o que mudou."""
        return self.E.para_local(self.W, self.base, sorted(self.mexidos))


def _parcial(R, w):
    """Fração w de uma rotação (n,3,3)."""
    if np.all(np.asarray(w) == 1.):
        return R
    q = quat(R)
    q = np.where(q[:, 3:] < 0, -q, q)
    a = 2 * np.arccos(np.clip(q[:, 3], -1, 1)) * w
    ax = unit(q[:, :3] + 1e-12)
    return trs(np.zeros((len(q), 3)), np.c_[ax * np.sin(a / 2)[:, None], np.cos(a / 2)], np.ones((len(q), 3)))[:, :3, :3]


def pose_final(E, T, R, S, alvo, quadros, no_fim=True, ossos=None):
    """Corrige o começo ou o fim de um clipe para encostar numa pose (T,R,S de 1 quadro).

    Transições da Riot terminam na pose da Riot; se o ciclo de destino mudou, sem isto dá tranco.
    """
    n = len(T)
    q = min(quadros, n - 1)
    w = np.zeros(n)
    u = np.linspace(0, 1, q + 1)
    u = u * u * (3 - 2 * u)
    if no_fim:
        w[n - q - 1:] = u
    else:
        w[:q + 1] = u[::-1]
    o = slice(None) if ossos is None else ossos
    k = -1 if no_fim else 0
    T, R, S = T.copy(), R.copy(), S.copy()
    T[:, o] += (alvo[0][o] - T[k, o]) * w[:, None, None]
    qa = R[:, o]
    for i in range(1, n):                        # um caminho só para a emenda inteira: escolher o sinal quadro a quadro fazia a perna dar a volta pelo outro lado em um deles
        qa[i] *= np.where((qa[i] * qa[i - 1]).sum(-1, keepdims=True) < 0, -1, 1)
    qb = np.where((qa[k] * alvo[1][o]).sum(-1, keepdims=True) < 0, -alvo[1][o], alvo[1][o])
    R[:, o] = unit(qa * (1 - w[:, None, None]) + qb * w[:, None, None])
    S[:, o] += (alvo[2][o] - S[k, o]) * w[:, None, None]
    return T, R, S


def fundir(a, b, w):
    """Duas atuações (T,R,S) quadro a quadro, w (n, ossos) de 0 (a) a 1 (b)."""
    w = np.asarray(w, float)[..., None]
    Rb = np.where((a[1] * b[1]).sum(-1, keepdims=True) < 0, -b[1], b[1])
    return a[0] * (1 - w) + b[0] * w, unit(a[1] * (1 - w) + Rb * w), a[2] * (1 - w) + b[2] * w


def _macio(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def no_ciclo(ciclo, fase):
    """(T,R,S) de um ciclo (último quadro = primeiro) lido em fases quaisquer: 0 = começo, 1 = uma volta."""
    T, R, S = ciclo
    volta = len(T) - 1
    x = np.mod(np.asarray(fase, float), 1.) * volta
    i = np.minimum(x.astype(int), volta - 1)
    u = np.repeat((x - i)[:, None], T.shape[1], 1)
    return fundir((T[i], R[i], S[i]), (T[i + 1], R[i + 1], S[i + 1]), u)


def entrar_no_ciclo(T, R, S, ciclo, q0, q1, pernas=(), passo=5, quando=None):
    """O ciclo de destino entra por cima do clipe entre q0 e q1 e manda até o fim, JÁ na passada certa: o último quadro é o quadro 0 dele, que é de onde o motor o toca.

    Medido (`./f estudo transicoes`): as passagens da Riot para a corrida acabam a 0-17 graus do quadro 0 dela. pernas: ossos que trocam num passo curto
    (`passo` quadros em volta de `quando`; sem ele, no meio do trecho): meio plantado e meio correndo, o pé patina."""
    n, t = len(T), np.arange(len(T))
    w = np.repeat(_macio((t - q0) / max(1, q1 - q0))[:, None], T.shape[1], 1)
    if len(pernas):
        w[:, list(pernas)] = _macio((t - ((q0 + q1) / 2 if quando is None else quando) + passo / 2) / passo)[:, None]
    return fundir((T, R, S), no_ciclo(ciclo, (t - (n - 1)) / (len(ciclo[0]) - 1)), w)


def entre_ciclos(a, b, n, q0=0, q1=14):
    """Passagem de um ciclo para outro sem perder a passada: os dois tocam na MESMA fase, o ritmo muda junto com o peso, e acaba no quadro 0 de b."""
    t = np.arange(n)
    w = _macio((t - q0) / max(1, q1 - q0))
    ritmo = (1 - w) / (len(a[0]) - 1) + w / (len(b[0]) - 1)
    fase = np.r_[0, np.cumsum((ritmo[1:] + ritmo[:-1]) / 2)]
    fase = fase - fase[-1]
    return fundir(no_ciclo(a, fase), no_ciclo(b, fase), np.repeat(w[:, None], a[0].shape[1], 1))


def proximidade(E, a, b, ossos):
    """Ângulo médio (graus) entre duas poses locais: diz a qual ciclo uma transição se liga."""
    d = np.abs((a[1][ossos] * b[1][ossos]).sum(-1))
    return float(np.degrees(2 * np.arccos(np.clip(d, 0, 1))).mean())


def passo_por_quadro(E, T, R, S, peso):
    """(cm por quadro, mudança de velocidade por quadro) dos ossos, pesados por quanta pele cada um leva."""
    X = E.fk(T, R, S)[:, :, :3, 3] * 100
    v = np.diff(X, axis=0)
    return (np.linalg.norm(v, axis=-1) @ peso), (np.linalg.norm(np.diff(v, axis=0), axis=-1) @ peso)


def fluir(E, T, R, S, regua, peso, ciclo=False, folga=1.2, sigmas=(.5, .7, .9, 1.1, 1.3), ossos=None, *, diagnostico=None):
    """Alisa o clipe no tempo só até o pico e o tranco por quadro ficarem perto dos da `regua` (T, R, S do clipe da Riot). Os quadros das pontas não mudam.
    -> (T, R, sigma usado). diagnostico={} recebe p95 do passo e da segunda diferença, nessa ordem."""
    peso = np.asarray(peso, float) / np.sum(peso)
    p95 = lambda x: np.percentile(x, 95)
    pico0, tranco0 = (p95(x) for x in passo_por_quadro(E, *regua, peso))
    n, q = len(T), np.array(R, float)
    for i in range(1, n):
        q[i] *= np.where((q[i] * q[i - 1]).sum(-1, keepdims=True) < 0, -1, 1)
    ossos = list(range(len(E))) if ossos is None else list(ossos)

    def liso(a, s):
        m = int(np.ceil(3 * s))
        k = np.exp(-.5 * (np.arange(-m, m + 1) / s) ** 2)
        i = np.arange(-m, n + m)
        if ciclo:
            x = a[i % (n - 1)]
        else:                                    # reflete em volta da ponta: ela fica onde está e a velocidade continua
            j = np.clip(np.where(i < 0, -i, np.where(i > n - 1, 2 * (n - 1) - i, i)), 0, n - 1)
            fora = ((i < 0) | (i > n - 1)).reshape(-1, *[1] * (a.ndim - 1))
            x = np.where(fora, 2 * a[np.where(i < 0, 0, n - 1)] - a[j], a[j])
        return sum(w * x[d:d + n] for d, w in enumerate(k / k.sum()))
    usado, T1, R1 = 0., T, R
    limites = (0., *sigmas)
    meta = [float(folga * pico0 + 2), float(folga * tranco0 + 1.5)]
    for tentativa, s in enumerate(limites, 1):
        if s:
            T1, R1 = np.array(T, float), np.array(R, float)
            T1[:, ossos] = liso(np.asarray(T, float)[:, ossos], s)
            y = liso(q[:, ossos], s)
            R1[:, ossos] = y / np.linalg.norm(y, axis=-1, keepdims=True)
            usado = s
        pico, tranco = (p95(x) for x in passo_por_quadro(E, T1, R1, S, peso))
        if pico <= meta[0] and tranco <= meta[1]:
            break
    if diagnostico is not None:
        final = [float(pico), float(tranco)]
        residuo = [max(v - m, 0.) for v, m in zip(final, meta)]
        diagnostico.update(meta=meta, final=final, residuo=residuo, unidades=['cm/quadro', 'cm/quadro²'],
                           sigmas=list(limites), usado=usado, tentativas=tentativa,
                           parada='meta' if all(v <= m for v, m in zip(final, meta)) else 'esgotado')
    return T1, R1, usado
