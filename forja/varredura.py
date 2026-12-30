"""Varredura: todo quadro de todo clipe que o jogo toca, com cada achado dito pela causa (os ossos que puxam a malha) e situado no que a Riot faz.

Uma conta só para as skins da Riot e para as nossas (`medir`): os mesmos números servem de defeito aqui e de referência lá.
Nada aqui usa média ou percentil do clipe: três faces esticadas num quadro já são a faixa branca que o dono viu.

Face esticada sozinha não é defeito. Metade dos clipes da Riot tem alguma acima de 10 cm e de cinco vezes o repouso, escondida dentro do corpo, e o arco retesado, a cauda que dispara
e o braço de borracha esticam a peça inteira de propósito. O rasgo aparece na câmera do jogo: cruza o ar fora do corpo, ou passa na frente dele com mais de 15 vezes o repouso (`ar`, em cm²).
Os limites foram postos à prova nos dois sentidos. A animação da skin base em outra malha da própria Riot sai como defeito em 1 de cada 15 clipes (a contraprova de `./f base varredura`),
quase sempre saia larga, chapéu ou arma que estica. E o defeito posto de propósito num golpe da Riot é acusado: `testes/avaliar_varredura.py` diz quanto de cada tipo.
"""
import collections
import functools
import json
import math
import re
import sys
import time
import numpy as np
from . import anatomia, contato, estudo, formatos as fm, grafo, integral, portao
from .assinaturas import chave as _sha
from .base.medir import pe_a_cabeca
from .deformacoes.superficie import _componentes
from .esqueleto import Esqueleto, deformar, orto, rot
from .imagens import Modelo
from .percepcao import ALTURA_PX, INCLINA, _raster, tela
from .projeto import RAIZ, Projeto, ProjetoExportado, paralelo

BLOCO = 48                                              # quadros posados por vez: memória constante em clipe longo
ESTICA, CRESCE, ABRE = 5., 10., 1.                       # aresta: vezes o repouso e cm a mais; emenda: cm. Num corpo de 1,9 m
AR, RASGA, FUNDO = 100., 15., 8.                         # defeito: cm² de rasgo à vista em aresta que passa de 15 vezes o repouso; cm dentro do corpo além do original
ESTALO, ENTRA = 15., 10                                  # defeito: cm que a junta sai do lugar num quadro só; % da pele do membro enfiada no corpo em 5% do clipe. Além do original
SALTO, CICLO = 6., 5.                                    # troca de clipe: cm por quadro além do original; ciclo que deixa de fechar: cm
CHEIO, GOLPE = .75, 65                                   # golpe: os quadros em que o original ocupa este tanto do máximo dele na tela, e a % disso que a versão precisa ocupar
FURA = 20                                                # defeito: % do clipe, além do original e de 95% dos clipes da Riot, em que a língua, a cauda ou a mecha entra e sai da peça de onde nasce
PISCA, OUTRA = 2, 15                                     # quadros: trecho em que a peça só pisca; % do clipe a mais, ou a menos, em que ela se vê
INTEIRO = 'corpo inteiro'                                # entre os ossos de `some` e `tem`: o tronco e a cabeça juntos
REGUA = RAIZ / 'base/dados/varredura.json'               # o que a Riot mostra em cada categoria de clipe: ./f base varredura
VISTA = {0: 'frente', 90: 'direita', 180: 'costas', 270: 'lado'}
ESPALHA = .5                                            # m: quanto a malha de um corpo de 1,9 m se afasta do próprio centro
CADEIAS = dict(ombro='cotovelo', cotovelo='mao', coxa='joelho', joelho='pe')
JUNTAS = 'quadril', 'cabeca', 'cotovelo', 'mao', 'joelho', 'pe'
ESCRITO = dict(mao='mão', pe='pé', cabeca='cabeça', braco='braço', peca='peça')
SEM_LADO = re.compile('^[lr]_|_[lr]$')
NORMA = lambda x: np.linalg.norm(x, axis=-1)
linhas = lambda x: np.unique(x, axis=0, return_inverse=True)[1].ravel()


def _direcoes(rumos=(0, 90), n=24):
    """(rumos, n, 3): em cada rumo, `n` direções em volta da tela do jogo, que olha 56 graus para baixo."""
    a, t = np.radians(56.), np.linspace(0, 2 * np.pi, n, endpoint=False)[:, None]
    r = []
    for g in np.radians(rumos):
        x, y = np.array([np.cos(g), -np.sin(g), 0]), np.array([np.sin(a) * np.sin(g), np.sin(a) * np.cos(g), np.cos(a)])
        r.append(np.cos(t) * x + np.sin(t) * y)
    return np.stack(r).astype('f4')


_TELA = _direcoes()
_VOLTA = np.array([(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1) if x or y or z], float)
_VOLTA /= NORMA(_VOLTA)[:, None]


class Superficie:
    """A malha em repouso e quem segura cada aresta. Serve à skin do projeto e às da Riot. `escala`: a do original, para as duas versões falarem dos mesmos centímetros."""

    def __init__(self, E, p, F, sub, nomes, b, w, escala=None):
        self.E, self.p, self.F, self.sub, self.nomes = E, np.asarray(p, float), F, np.asarray(sub), list(nomes)
        self.w, b = np.array(w, float), np.asarray(b)
        for i, j in ((i, j) for i in range(b.shape[1]) for j in range(i)):   # o mesmo osso duas vezes no vértice conta uma vez, com a soma
            k = (b[:, i] == b[:, j]) & (self.w[:, i] > 0)
            self.w[k, j], self.w[k, i] = self.w[k, j] + self.w[k, i], 0
        self.b = np.where(self.w > 0, b, 0)
        self.dom = self.b[np.arange(len(p)), self.w.argmax(1)]
        usado = np.zeros(len(p), bool)
        usado[F] = True
        self.C = anatomia.corpo_amplo(E)
        self.escala = escala or _escala(E, self.C, self.p[F])
        volumes = anatomia.volumes(E)
        corpo = {x for v in volumes.values() for x in v}
        pe = {E.nomes[i] for k in ('pe_l', 'pe_r') if k in self.C for i in E.descendentes(self.C[k]) if E.nomes[i] in corpo}
        quem = np.array(['pé' if x in pe else 'corpo' if x in corpo else 'peça' for x in E.nomes])[self.dom]
        self.grupos = {k: np.flatnonzero((quem == k) & usado) for k in ('pé', 'corpo', 'peça')}
        def sobe(i):
            return {E.nomes[i]} | sobe(E.pai[i]) if i >= 0 else set()
        self.membros = corpo.union(*(sobe(i) for i in self.C.values()))      # mais a clavícula e o que liga cada parte à raiz: emenda entre estes não é capa nem casaco
        self.apendices = self._apendices(np.flatnonzero(usado))
        A = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1)
        U, volta = np.unique(A, axis=0, return_inverse=True)
        da_face = volta.reshape(3, -1).T
        puxa, solta = self._quem(U)
        move = puxa >= 0                                                   # as duas pontas seguem os mesmos ossos: o comprimento não muda
        self.arestas, self.par = U[move], np.stack([puxa, solta], 1)[move]
        novo = np.full(len(U), -1)
        novo[move] = np.arange(move.sum())
        k = novo[da_face]
        f, c = np.nonzero(k >= 0)
        self.faces_da_aresta = k[f, c], f
        self.causa = linhas(np.c_[self.sub[self.arestas[:, 0]], np.sort(self.par, 1)]) if len(self.arestas) else np.zeros(0, int)      # a peça e o par de ossos que puxa
        self.repouso = NORMA(self.p[self.arestas[:, 0]] - self.p[self.arestas[:, 1]])
        # emendas: vértices no mesmo ponto em repouso e com pesos diferentes. Num corpo fechado eles nunca se separam
        v = np.flatnonzero(usado)
        grupo = linhas(np.round(self.p[v] * 1e4).astype(np.int64))
        ordem = np.argsort(grupo, kind='stable')
        g = grupo[ordem]
        junto = np.flatnonzero(g[1:] == g[:-1])
        S = np.stack([v[ordem[junto]], v[ordem[junto + 1]]], 1)
        puxa, solta = self._quem(S)
        self.emendas, self.par_emenda = S[puxa >= 0], np.stack([puxa, solta], 1)[puxa >= 0]
        # peças: ilhas da malha, cada uma presa ao que tem mais perto numa ilha maior
        ilha = _componentes(len(p), np.r_[U[:, 0], S[:, 0]], np.r_[U[:, 1], S[:, 1]])
        self.pecas = self._pecas(ilha, v)
        self.donos = np.unique(np.c_[self.dom[v], self.sub[v]], axis=0)     # (osso, submalha) com pele: juntos dizem se ela aparece
        self.aparece = {E.nomes[i]: self.donos[:, 0] == i for i in np.unique(self.donos[:, 0])}
        if (k := np.isin(self.donos[:, 0], [E.id(x) for y in ('tronco', 'cabeca') for x in volumes.get(y, ())])).any():
            self.aparece[INTEIRO] = k
        nome = lambda *i: '+'.join(sorted(E.nomes[x].lower() for x in i))
        self.tem = dict(emenda=sorted({nome(*x) for x in self.par_emenda}), solta=sorted({nome(self.dom[a[0]], self.dom[b[0]]) for a, b, *_ in self.pecas}),
                        osso=list(self.aparece), apendice=[E.nomes[x[0][0]] for x in self.apendices])

        self.extremos = np.unique(np.concatenate([g[(self.p[g] @ _VOLTA.T).argmax(0)] for i in np.unique(self.dom[v]) for g in (v[self.dom[v] == i],)])) if len(v) else v      # os que podem fazer o contorno: 1 em 8

    def _quem(self, U):
        """(osso que só puxa a 1ª ponta, osso que só puxa a 2ª) de cada par de vértices; -1 se seguem os mesmos ossos."""
        if not len(U):
            return np.zeros(0, int), np.zeros(0, int)
        a, b = U.T
        def sobra(a, b):
            d = self.w[a] - ((self.b[a][:, :, None] == self.b[b][:, None, :]) * self.w[b][:, None, :]).sum(-1)
            k = d.argmax(1)
            return self.b[a][np.arange(len(a)), k], d.max(1)
        (x, dx), (y, dy) = sobra(a, b), sobra(b, a)
        return np.where((dx > .02) | (dy > .02), x, -1), y

    def _apendices(self, v):
        """[(ossos em fila, ponta da pele, submalhas, [(osso, submalha, triângulos que só ele move)])] de língua, cauda, mecha e pano: três ossos soltos ou mais, com pele, e a peça de onde nascem,
        que é a do osso de cima e a do pai dele."""
        E, r = self.E, []
        solto = (np.bincount(self.dom[v], minlength=len(E.nomes)) > 3) & ~np.isin(E.nomes, list(self.membros))
        filhos = {i: [j for j in np.flatnonzero(solto) if E.pai[j] == i] for i in range(len(E.nomes))}
        for i in np.flatnonzero(solto):
            cima = E.pai[i]
            if cima < 0 or solto[cima] and len(filhos[cima]) == 1:
                continue
            fila, casa = [i], []
            while len(filhos[fila[-1]]) == 1:
                fila += filhos[fila[-1]]
            if len(fila) < 3:
                continue
            for b in {int(x) for x in (cima, E.pai[cima]) if x >= 0}:
                k = (np.where(self.b == b, self.w, 0).sum(1) > .95)[self.F].all(1)
                casa += [(b, s, self.p[self.F[k & (self.sub[self.F[:, 0]] == s)]]) for s in np.unique(self.sub[self.F[k, 0]])]
            if casa:
                P = self.p[v[self.dom[v] == fila[-1]]]
                r.append((fila, P[NORMA(P - E.bind[fila[-1], :3, 3]).argmax()], np.unique(self.sub[v[np.isin(self.dom[v], fila)]]), casa))
        return r

    def _pecas(self, ilha, v, amostras=24, perto=.06):
        """[(vértices amostrados, par de cada um numa ilha maior, tamanho, folga em repouso)], só das que nascem encostadas em algo."""
        nomes, quem, tam = np.unique(ilha[v], return_inverse=True, return_counts=True)
        r, ordem = [], np.argsort(-tam, kind='stable')
        for j, i in enumerate(ordem[1:], 1):
            if tam[i] < 4 or j > 400:
                continue
            dela = v[quem == i]
            maior = v[np.isin(quem, ordem[:j])]
            a = dela[np.linspace(0, len(dela) - 1, min(len(dela), amostras)).astype(int)]
            d = ((self.p[a][:, None] - self.p[maior][None]) ** 2).sum(-1)
            k = d.argmin(1)
            d = np.sqrt(d[np.arange(len(a)), k])
            if d.min() < perto * self.escala:
                r.append((a, maior[k], int(tam[i]), float(d.min())))
        return r


def _escala(E, C, T):
    """Tamanho do corpo em relação ao de 1,9 m, pela altura do osso da cabeça. T: os triângulos em repouso (f,3,3).

    Em criatura esse osso mente: a cabeça do Rek'Sai fica a 30 cm do chão e o corpo tem 2 m. Quando a malha se espalha muito mais do que ele diz, vale o meio-termo."""
    a = NORMA(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])) + 1e-12
    c = T.mean(1)
    largo = float(np.sqrt((((c - np.average(c, 0, a)) ** 2).sum(1) * a).sum() / a.sum())) / ESPALHA
    alto = pe_a_cabeca(E, C) * 1.1 / 1.9
    return largo if alto <= .16 else alto if largo < 1.6 * alto else float(np.sqrt(alto * largo))


def _juntar(S, achados, arestas, par, causa, faces=None, visto=None):
    """[dict(peca, ossos, cm, vezes, longa, n, quadro, quadros, vertice, vista, ar)], uma por causa: a peça e o par de ossos que puxa. Da pior para a menor.

    cm: o que cresceu a aresta que mais cresceu, e `longa` quantas vezes o repouso ela ficou; vezes: a maior razão da causa, que pode ser de uma aresta curta."""
    t, e, cm, r = (np.concatenate(x) for x in zip(*achados)) if achados else (np.zeros(0, int),) * 4
    saida = []
    for c in np.unique(causa[e]):
        k = np.flatnonzero(causa[e] == c)
        pior, suas = k[cm[k].argmax()], np.unique(e[k])
        x = dict(peca=S.nomes[S.sub[arestas[e[pior], 0]]], ossos=sorted(S.E.nomes[z] for z in par[e[pior]]), cm=round(float(cm[pior]), 1), vezes=round(float(r[k].max()), 1), longa=round(float(r[pior]), 1),
                 n=len(np.unique(faces[1][np.isin(faces[0], suas)])) if faces else len(suas), quadro=int(t[pior]), quadros=len(np.unique(t[k])), vertice=int(arestas[e[pior], 0]))
        saida.append(x | {n: v[int(c)] for n, v in (visto or {}).items() if int(c) in v})
    return sorted(saida, key=lambda x: (-x.get('ar', (0,))[0], -x['cm']))


def medir(S, W, vis=None):
    """Um clipe inteiro. W (n,ossos,4,4) globais; vis (n,submalhas) o que o grafo mostra. Medidas em cm de um corpo de 1,9 m e graus.

    -> dict(quadros, rasgo e emenda: [causa], solta: [peça], tem: os ossos com pele e os pares de todas as emendas e peças, abertas ou não, some: `_some`, camera: o que dos rasgos se vê,
    atravessa: `_atravessa`, chao: {pé, corpo, peça}, giro, tranco, estalo e dobra: {junta: (valor, quadro)}, pontas: {junta: [onde começa, onde acaba, o maior passo nas duas pontas]})"""
    E, n, u = S.E, len(W), 100 / S.escala
    rasgos, emendas, chao, pecas, ocupa = [], [], [], [], []
    M = W @ E.inv
    esc = np.cbrt(np.abs(np.linalg.det(W[:, :, :3, :3])))
    def posar(q):
        """Pontos, os da peça que o clipe mostra, e desses os que não são de osso encolhido."""
        ha = np.ones((len(W[q]), len(S.p)), bool) if vis is None else vis[q][:, S.sub]
        return deformar(S.p, S.b, S.w, M[q]).astype('f4'), ha, ha & (esc[q] > .3)[:, S.dom]
    for i in range(0, n, BLOCO):
        q = slice(i, i + BLOCO)
        P, ha, ver = posar(q)
        for U, par, L0, sai in ((S.arestas, S.par, S.repouso, rasgos), (S.emendas, S.par_emenda, None, emendas)):
            if not len(U):
                continue
            L = NORMA(P[:, U[:, 0]] - P[:, U[:, 1]])
            if L0 is None:
                vezes, cm = np.ones_like(L), L * u
                ruim = (cm > ABRE) & ver[:, U[:, 0]] & ver[:, U[:, 1]]
            else:
                cresce = np.maximum(np.maximum(esc[q][:, par[:, 0]], esc[q][:, par[:, 1]]), 1)      # osso que cresce leva a malha junto
                vezes, cm = L / (np.maximum(L0, .004) * cresce), (L - L0 * cresce) * u
                ruim = (vezes > ESTICA) & (cm > CRESCE) & ha[:, U[:, 0]] & (ver[:, U[:, 0]] | ver[:, U[:, 1]])      # mão encolhida longe do braço vira uma ponta que se vê
            t, e = np.nonzero(ruim)
            sai.append((t + i, e, cm[t, e], vezes[t, e]))
        ocupa += [_ocupa(S, x, y) for x, y in zip(P[:, S.extremos], ver[:, S.extremos])]
        z = np.where(ver, P[..., 2], np.inf)
        chao.append([(z[:, g].min(1), g[z[:, g].argmin(1)]) if len(g) else (np.full(len(z), np.inf), np.zeros(len(z), int)) for g in S.grupos.values()])
        pecas.append([np.where((v := ver[:, a] & ver[:, b]).any(1), np.where(v, NORMA(P[:, a] - P[:, b]), np.inf).min(1), np.nan) for a, b, _, _ in S.pecas])
    def fundo(z, k):
        q = int(z.argmin())
        return dict(cm=round(float(max(0, -z[q] * u)), 1) if np.isfinite(z[q]) else 0., quadro=q, osso=E.nomes[S.dom[k[q]]], quadros=int((z * u < -3).sum()))
    camera, visto = _camera(S, posar, rasgos)
    r = dict(quadros=n, tela=ocupa, atravessa=_atravessa(S, W, esc, vis), rasgo=_juntar(S, rasgos, S.arestas, S.par, S.causa, S.faces_da_aresta, visto), solta=[], tem=S.tem, some=_some(S, esc, vis), camera=camera,
             emenda=_juntar(S, emendas, S.emendas, S.par_emenda, linhas(np.c_[S.sub[S.emendas[:, 0]], np.sort(S.par_emenda, 1)]) if len(S.emendas) else np.zeros(0, int)),
             chao={g: fundo(*(np.concatenate(x) for x in zip(*L))) for g, L in zip(S.grupos, zip(*chao))})
    dele = np.array([x in S.membros for x in E.nomes])
    for (a, b, tam, folga), d in zip(S.pecas, map(np.concatenate, zip(*pecas))):
        d = (d - folga) * u
        if np.isfinite(d).any() and np.nanmax(d) > 5:
            q = int(np.nanargmax(d))
            r['solta'].append(dict(cm=round(float(d[q]), 1), quadro=q, quadros=int((d > 5).sum()), n=tam, peca=S.nomes[S.sub[a[0]]], ossos=[E.nomes[S.dom[a[0]]], E.nomes[S.dom[b[0]]]], vertice=int(a[0]),
                                   corpo=bool(.02 <= (S.w[a] * dele[S.b[a]]).sum(1).mean() < .8)))      # parte do peso num osso do corpo: escama, placa, cabelo. A arma que voa não tem nenhum
    r['solta'].sort(key=lambda x: -x['cm'])
    for x in r['emenda']:
        x.update(corpo=S.membros.issuperset(x['ossos']), meio=S.membros.issuperset(x['ossos']) and len({SEM_LADO.sub('', z.lower()) for z in x['ossos']}) < len(set(x['ossos'])))
    r.update(_juntas(S, W, u))
    aparece = {q: posar(slice(q, q + 1 or None))[2].any() for q in (0, -1)}
    ha = lambda q, i: aparece[q] and max(esc[q, i], esc[q, E.pai[i]]) > .3       # mão escondida que virou lâmina: o braço continua ali, e o salto se vê
    passo = lambda p: round(float(NORMA(np.diff(np.r_[p[:2], p[-2:]], axis=0)[::2]).max()), 1) if n > 1 else 0.
    r['pontas'] = {j: [*((W[q, i, :3, 3] * u).round(1).tolist() if ha(q, i) else None for q in (0, -1)), passo(W[:, i, :3, 3] * u)] for j, i in S.C.items() if j.partition('_')[0] in JUNTAS}
    return r


def _cruza(a, b, T):
    """Quantos dos triângulos T (f,3,3) cada segmento a->b (s,3) fura."""
    s, f = np.nonzero(((T.min(1) <= np.maximum(a, b)[:, None]) & (T.max(1) >= np.minimum(a, b)[:, None])).all(-1))
    p, d = T[f, 0], b[s] - a[s]
    u, v = T[f, 1] - p, T[f, 2] - p
    h, o = np.cross(d, v), a[s] - p
    det = (u * h).sum(1)
    k = 1 / np.where(np.abs(det) < 1e-14, np.inf, det)
    x, g = k * (o * h).sum(1), np.cross(o, u)
    y, t = k * (d * g).sum(1), k * (v * g).sum(1)
    return np.bincount(s[(k != 0) & (x >= 0) & (y >= 0) & (x + y <= 1) & (t >= 0) & (t <= 1)], minlength=len(a))


def _atravessa(S, W, esc, vis):
    """{osso em que o apêndice nasce: (% do clipe em que ele fura a peça de onde nasce, o pior quadro, o osso dessa peça, % em que entra e sai dela)}. Caso real: a língua furava o queixo em metade dos quadros do parado, e
    contato nenhum via, porque língua e boca são a mesma cabeça. Conta a linha do meio, da segunda junta à ponta, contra a pele que só aquele osso move, além do que ela já cruza em repouso."""
    E, n, r = S.E, len(W), {}
    acesa = lambda s: np.ones(n, bool) if vis is None else vis[:, s].reshape(n, -1).any(1)
    for fila, ponta, subs, casa in S.apendices:
        X = np.concatenate([W[:, fila][..., :3, 3], (W[:, fila[-1]] @ E.inv[fila[-1]] @ np.r_[ponta, 1])[:, None, :3]], 1)
        X0, ve, fura = np.r_[E.bind[fila][:, :3, 3], ponta[None]], (esc[:, fila] > .3).all(1) & acesa(subs), np.zeros((n, len(casa)), int)
        for k, (b, s, T) in enumerate(casa):
            q = np.flatnonzero(ve & (esc[:, b] > .3) & acesa(s))
            for i in range(0, len(q), BLOCO):
                M = E.bind[b] @ np.linalg.inv(W[q[i:i + BLOCO], b])
                Y = X[q[i:i + BLOCO]] @ np.swapaxes(M[:, :3, :3], 1, 2) + M[:, None, :3, 3]
                fura[q[i:i + BLOCO], k] = _cruza(Y[:, 1:-1].reshape(-1, 3), Y[:, 2:].reshape(-1, 3), T).reshape(len(Y), -1).sum(1)
            fura[:, k] -= _cruza(X0[1:-1], X0[2:], T).sum()
        soma = np.maximum(fura, 0).sum(1)
        if (soma > 0).sum() > 1:
            q = int(soma.argmax())
            r[E.nomes[fila[0]]] = round(100 * float((soma > 0).mean())), q, E.nomes[casa[int(fura[q].argmax())][0]], round(100 * float((soma > 1).mean()))
    return r


def _ocupa(S, P, ver):
    """m² que o contorno do que aparece ocupa na câmera do jogo, num corpo de 1,9 m, na média de dois rumos. P (pontos,3), só dos `extremos`."""
    if not ver.any():
        return 0.
    P = P[ver] - np.median(P[ver], 0)
    P = P[np.abs(P).max(1) < 6 * S.escala]                             # a peça que a Riot guarda longe não é tamanho
    if not len(P):
        return 0.
    i, r = (P @ _TELA.reshape(-1, 3).T).argmax(0).reshape(len(_TELA), -1), 0.
    for k, D in enumerate(_TELA):
        X, Y = P[i[k]] @ D[0], P[i[k]] @ D[len(D) // 4]
        r += abs(float((X * np.roll(Y, -1) - Y * np.roll(X, -1)).sum())) / 2 / len(_TELA)
    return round(r / S.escala ** 2, 2)


def _some(S, esc, vis):
    """{osso: [% do clipe em que a pele dele está escondida, o quadro no meio do maior trecho escondido, quantas vezes pisca, o quadro da primeira]}, só dos que se escondem.
    Pisca: aparece ou some por até `PISCA` quadros, e volta."""
    v, r = esc[:, S.donos[:, 0]] > .3, {}
    if vis is not None:
        v &= vis[:, S.donos[:, 1]]
    for nome, dela in S.aparece.items():
        x = v[:, dela].any(1)
        if x.all():
            continue
        t = np.r_[0, np.flatnonzero(x[1:] != x[:-1]) + 1, len(x)]            # onde muda: os trechos vão de t[k] a t[k+1]
        dura = np.diff(t)
        k, curto = np.where(x[t[:-1]], 0, dura).argmax(), 1 + np.flatnonzero(dura[1:-1] <= PISCA)
        r[nome] = [round(100 * float((~x).mean())), int(t[k] + dura[k] // 2), len(curto), int(t[curto[0]]) if len(curto) else 0]
    return r


def _camera(S, posar, rasgos, rumos=(0, 90, 180, 270), px=1.33, fotos=12):
    """O que do rasgo se vê na câmera do jogo, no pior rumo: `vista`, cm² de face esticada na frente; `ar`, os que não têm corpo atrás, a faixa que cruza o vazio, e os de aresta com mais
    de `RASGA` vezes o repouso, que nenhuma pele estica assim, mesmo na frente do corpo.
    -> ({medida: (cm², quadro, rumo)} e as causas `sem_foto`, {medida: {causa: (cm², quadro, rumo)}})

    Cada causa é vista num quadro em que estica quase o máximo. A janela cobre a malha toda, com `px` cm por ponto, e o centro é a mediana: uma peça guardada longe não a arrasta."""
    r, por = {k: (0., -1, 0) for k in ('vista', 'ar')}, dict(vista={}, ar={})
    t, e, cm, vezes = (np.concatenate(x) for x in zip(*rasgos)) if rasgos else (np.zeros(0, int),) * 4
    longa, o = np.zeros(len(S.arestas) + 1), np.argsort(cm, kind='stable')          # por causa, as vezes da aresta que mais cresceu; a última casa é a de quem não estica
    longa[S.causa[e[o]]] = vezes[o]
    K, onde = np.unique(np.stack([S.causa[e], t]), axis=1, return_inverse=True)
    soma = np.bincount(onde.ravel(), cm, len(K[0])) if len(t) else np.zeros(0)
    falta = {int(c): set(K[1, (K[0] == c) & (soma >= .8 * soma[K[0] == c].max())].tolist()) for c in np.unique(K[0])}
    quais = []
    while falta and len(quais) < fotos:
        quais.append(collections.Counter(q for v in falta.values() for q in sorted(v)).most_common(1)[0][0])
        falta = {c: v for c, v in falta.items() if quais[-1] not in v}
    m = px / 100 * S.escala
    for q in sorted(quais):
        P, ha, ver = (x[0] for x in posar(slice(q, q + 1)))
        dona = np.full(len(S.F), -1)                                        # a causa que estica cada face neste quadro
        k = np.isin(S.faces_da_aresta[0], e[t == q])
        dona[S.faces_da_aresta[1][k]] = S.causa[S.faces_da_aresta[0][k]]
        ficam = ha[S.F[:, 0]] & ver[S.F].any(1)
        F, dona, P = S.F[ficam], dona[ficam], P - np.median(P[S.F[ficam]].reshape(-1, 3), 0)
        raio = np.percentile(np.abs(P[F]).max(-1), 99) if len(F) else 0
        L = int(np.clip(2.1 * max(raio, 1.6 * S.escala) / m, 1, 1000)) // 2 * 2
        for g in rumos:
            x, y, z = tela(P, ALTURA_PX * m, g)
            o = np.argsort(z[F].mean(1))
            G, d = F[o], dona[o]
            pinta = lambda G: _raster(x + L / 2, y + L / 2, z, G, np.zeros((len(P), 1)), L)[1]
            dono = pinta(G)
            frente = (dono >= 0) & (d >= 0)[dono]
            if frente.any():
                for k, v in (('vista', frente), ('ar', frente & ((pinta(G[d < 0]) < 0) | (longa > RASGA)[d[dono]]))):
                    r[k] = max(r[k], (round(v.sum() * px ** 2), q, g))
                    for c, n in zip(*np.unique(d[dono[v]], return_counts=True)):
                        por[k][int(c)] = max(por[k].get(int(c), (0, -1, 0)), (round(n * px ** 2), q, g))
    return r | dict(sem_foto=len(falta)), por


def _juntas(S, W, u):
    """Giro de cada membro em torno do próprio eixo, `_tranco` e estalo de cada junta e do corpo todo, e virada do joelho e do cotovelo."""
    E, C, n = S.E, S.C, len(W)
    giro, tranco, estalo, dobra = {}, {}, {}, {}
    if n < 3:
        return dict(giro=giro, tranco=tranco, estalo=estalo, dobra=dobra)
    pos = lambda i: W[:, i, :3, 3]
    for j, f in CADEIAS.items():
        for l in '_l', '_r':
            i, k = C.get(j + l), C.get(f + l)
            if i is None or k is None or i == k:
                continue
            eixo = orto(E.bind[i]).T @ (E.bind[k, :3, 3] - E.bind[i, :3, 3])
            if np.linalg.norm(eixo) < 1e-4:
                continue
            eixo /= np.linalg.norm(eixo)
            R = orto(W[:, i]) if E.pai[i] < 0 else orto(W[:, E.pai[i]]).swapaxes(-1, -2) @ orto(W[:, i])
            passo = vetor_do_giro(R[:-1].swapaxes(-1, -2) @ R[1:]) @ eixo
            soma = np.r_[0, np.degrees(np.cumsum(passo))]
            giro[j + l] = float(np.ptp(soma)), int(np.abs(np.diff(soma)).argmax())
    b = pos(C['quadril']) if 'quadril' in C else np.zeros((n, 3))
    for j, p in [('corpo', b), *((j, pos(i) - b) for j, i in C.items() if j.partition('_')[0] in ('mao', 'cotovelo', 'joelho', 'pe', 'cabeca'))]:
        passo = np.diff(p, axis=0) * u
        if n > 6:
            tranco[j] = _tranco(p * u)
        if n > 3:                                                        # sai do caminho num quadro só e volta: o desvio passa do que a junta andava, e os passos vizinhos seguem o caminho
            desvio, anda = NORMA(passo[:-1] - passo[1:]) / 2, (passo[:-1] + passo[1:]) / 2
            viz = np.maximum(NORMA(np.r_[anda[:1], passo[:-2]] - anda), NORMA(np.r_[passo[2:], anda[-1:]] - anda))
            so = np.where((desvio > 1.2 * NORMA(anda)) & (desvio > 2 * viz), desvio, 0)
            estalo[j] = float(so.max()), int(so.argmax()) + 1
    for a, m, f in (('coxa', 'joelho', 'pe'), ('ombro', 'cotovelo', 'mao')):
        for l in '_l', '_r':
            if all(x + l in C for x in (a, m, f)):
                A, J, Z = (pos(C[x + l]) for x in (a, m, f))
                d = Z - A
                d /= np.maximum(NORMA(d), 1e-9)[:, None]
                v = (J - A) - d * ((J - A) * d).sum(-1, keepdims=True)
                L = NORMA(v)
                x = np.degrees(np.arccos(np.clip((v[1:] * v[:-1]).sum(-1) / np.maximum(L[1:] * L[:-1], 1e-12), -1, 1)))
                x = np.where(np.minimum(L[1:], L[:-1]) * u > 4, x, 0)            # membro quase reto não tem para onde apontar
                dobra[m + l] = float(x.max()), int(x.argmax())
    return dict(giro=giro, tranco=tranco, estalo=estalo, dobra=dobra)


def _tranco(p):
    """(cm, quadro) do maior desvio em relação ao caminho que os dois quadros de cada lado dão, entre os que somem quando se conserta aquele quadro: o salto seco e o estalo no meio de um
    golpe, onde a mão já andava depressa. Golpe rápido também tem o seu: só diz algo ao lado do original."""
    foge = lambda p: p[2:-2] - (4 * (p[1:-3] + p[3:-1]) - p[:-4] - p[4:]) / 6
    d, r = foge(p), (0., 0)
    e = NORMA(d)
    for q in np.argsort(-e)[:4]:
        a = max(0, q - 3)
        P = p[a:q + 8].copy()
        P[q + 2 - a] -= d[q]
        if e[q] > r[0] and NORMA(foge(P)).max() < e[q] / 2:
            r = float(e[q]), int(q) + 2
    return r


def vetor_do_giro(R):
    """(...,3,3) -> eixo vezes ângulo, em radianos."""
    v = np.stack([R[..., 2, 1] - R[..., 1, 2], R[..., 0, 2] - R[..., 2, 0], R[..., 1, 0] - R[..., 0, 1]], -1)
    s = NORMA(v)
    return v * (np.arctan2(s, np.trace(R, axis1=-2, axis2=-1) - 1) / np.maximum(s, 1e-9))[..., None]


# ------------------------------------------------------------------ uma versão do projeto, medida contra o original
_ABERTO = {}                                             # por processo: abrir malha, esqueleto e grafo custa mais que medir um clipe
FALHAS = SystemExit, OSError, KeyError, ValueError, IndexError, StopIteration


def _abrir(proj, modelo, original):
    abre = proj.orig if original else proj.novo
    f = [abre(proj.rel(modelo, k)) for k in ('skn', 'skl', 'bin_anim') if k in proj.modelos()[modelo]]
    chave = modelo, original, *((str(x), x.stat().st_mtime_ns) for x in f)
    if chave not in _ABERTO:
        if original and isinstance(proj, ProjetoExportado):               # fica aberto para todos: com a lista de clipes da versão, o que só o original toca "não existia"
            proj = Projeto(proj.pasta, leitura=True)
        m = Modelo(proj, modelo, original, textura=False)
        s = contato.Pele(m)
        _ABERTO[chave] = m, Superficie(m.E, m.pos, m.F, s.sub, m.nomes, m.ossos, m.w, None if original else _abrir(proj, modelo, True)[1].escala), s
    return _ABERTO[chave]


def _contato(S, s, W, vis):
    """{o que atravessa o quê: {lado: [cm num corpo de 1,9 m, quadro, % do clipe, osso, % da pele do membro lá dentro]}}. Medida sem lado fica em ''."""
    r = {}
    for k, (cm, q, pct, _, *resto) in contato.medir(s, W, vis, S.escala).items():
        seu = resto[1] if len(resto) > 1 else {'': (cm, q, pct, resto[0] if resto else '', 0)}
        r[k] = {l: [round(x[0] / S.escala, 1), x[1], round(x[2]), x[3], round(x[4])] for l, x in seu.items()}
    return r


def _clipe(proj, modelo, nome, original):
    """Um clipe de uma versão, em cada aparência que o grafo lhe dá. O que não der para medir volta dito em `erro`: vira lacuna, nunca some."""
    try:
        m, S, s = _abrir(proj, modelo, original)
        f = m.pega(proj.anims(modelo)[nome])
        T, R, X, _, tem = fm.ler_anm(f, m.E.sk)
        if m.E.aditivo(T, tem):
            return dict(aditivo=True)
        W = m.E.fk(T, R, X)
        if not len(W) or not np.isfinite(W).all():
            raise ValueError('clipe vazio ou com número inválido')
        r = {}
        for vis in m.aparencias(nome, range(len(W))):
            x = medir(S, W, vis) | dict(contato=_contato(S, s, W, vis))
            r = _pior(r, x) if r else x
        if not original:
            r['trilhas'] = _trilhas_velhas(proj, modelo, m, S, f, W)
        return r
    except FALHAS as e:
        return dict(erro=f'{type(e).__name__}: {str(e)[:160]}')


def _pior(r, x):
    """O mesmo clipe em duas aparências: de cada medida fica a pior, e a mesma causa conta uma vez."""
    for k in ('rasgo', 'emenda', 'solta'):
        r[k] = list({(z['peca'], *z['ossos']): z for z in sorted(r[k] + x[k], key=lambda z: (z.get('ar', (0,))[0], z['cm']))}.values())
    r['camera'] = {k: max(v, x['camera'][k]) for k, v in r['camera'].items()}
    for med in 'some', 'atravessa':
        r[med] = {b: max(r[med].get(b, [0]), x[med].get(b, [0])) for b in r[med].keys() | x[med].keys()}
    r['chao'] = {k: max(v, x['chao'][k], key=lambda z: z['cm']) for k, v in r['chao'].items()}
    for k, seu in x['contato'].items():
        era = r['contato'].setdefault(k, seu)
        r['contato'][k] = era | {l: v for l, v in seu.items() if v[0] > era.get(l, (-1,))[0]}
    return r


def _trilhas_velhas(proj, modelo, m, S, f, W):
    """O .anm ainda é o do jogo e o esqueleto mudou: (cm que a pele vai para o lugar errado, quadro, osso). None quando não é o caso.

    Caso real: a placa do olho mudou de pai (da mão para a cabeça) e o arquivo do W ficou de fora da conversão. Uma faixa branca de 35 cm cruzava o ar."""
    skl, rel = proj.rel(modelo, 'skl'), f.relative_to(proj.pacote if f.is_relative_to(proj.pacote) else proj.original)
    if not proj.orig(rel).is_file() or proj.novo(skl).read_bytes() == proj.orig(skl).read_bytes() or f.read_bytes() != proj.orig(rel).read_bytes():
        return None
    A = Esqueleto(proj.orig(skl))
    antes = {n: i for i, n in enumerate(A.nomes)}
    B = [(i, antes[n], v[np.linalg.norm(S.p[v] - m.E.bind[i, :3, 3], axis=1).argmax()]) for i, n in enumerate(m.E.nomes) if n in antes and len(v := np.flatnonzero(S.dom == i))]
    if not B:
        return None
    i, j, v = map(list, zip(*B))
    p = np.c_[S.p[v], np.ones(len(v))]
    d = NORMA(np.einsum('qbij,bj->qbi', W[:, i] @ m.E.inv[i] - A.fk(*fm.ler_anm(f, A.sk)[:3])[:, j] @ A.inv[j], p)[..., :3]) * 100 / S.escala
    q, k = np.unravel_index(d.argmax(), d.shape)
    return round(float(d[q, k]), 1), int(q), m.E.nomes[i[k]]


def varrer(proj):
    """Mede o que o jogo toca na versão de agora e no original, e julga. Clipe que não mudou não é medido de novo. -> o laudo, também em trabalho/varredura.json"""
    guarda, novo, juiz = proj.trabalho / 'varredura.json', ProjetoExportado(proj.pasta, leitura=True), _sha(portao.ferramenta(), REGUA)
    velho = json.loads(guarda.read_text(encoding='utf8')) if guarda.is_file() else {}
    tenho, usa, tarefas, pares, trocas, lacunas, notas = velho.get('medidas', {}), {}, {}, [], [], [], []
    for modelo in proj.modelos():
        chave = {}
        for original, P in ((False, novo), (True, proj)):
            abre = P.orig if original else P.novo
            if not all(abre(P.rel(modelo, k)).is_file() for k in ('skn', 'skl')):
                lacunas.append(f'{modelo}: sem malha ou esqueleto {"do original" if original else "da versão"}')
                break
            com_grafo = 'bin_anim' in P.modelos()[modelo]
            toca = grafo.tocados(P, modelo, original) if com_grafo else {}
            pecas = {}
            for anm, _, ev in grafo.trocas_de_peca(P, modelo, original) if com_grafo else ():
                pecas.setdefault(anm, []).append(ev)
            base = _sha(portao.ferramenta(), *(x(P.rel(modelo, k)) for x in (abre, P.orig) for k in ('skn', 'skl')), json.dumps([P.cfg['colisao'], P.modelos()[modelo]], sort_keys=True, default=str))
            for nome, rel in P.anims(modelo).items():
                if com_grafo and rel.lower() not in toca:
                    continue                                              # o jogo não toca: não há o que ver nele
                chave[original, rel.lower()] = _sha(base, original, abre(rel), repr(pecas.get(rel.lower()))), (P, modelo, nome, original)
            if not original:
                lacunas += [f'{modelo}: {x.rsplit("/", 1)[-1]} não está no projeto; rode ./f construir' for x in sorted(toca) if (False, x) not in chave]
                if com_grafo and not toca:
                    lacunas.append(f'{modelo}: o grafo de animação não aponta nenhum clipe que dê para ler; nada foi medido')
        else:
            toca, seu = grafo.tocados(novo, modelo) if com_grafo else {}, {}
            for nome, rel in novo.curtos(modelo).items():
                rel = rel.lower()
                if (False, rel) not in chave:
                    continue
                par = grafo.no_original(novo, rel, modelo)
                par = par if (True, par) in chave else None
                pares.append((modelo, nome, chave[False, rel], par and chave[True, par], categoria([x for k in toca.get(rel, ()) if (x := estudo.nomes_bin().get(k))], nome)))
                seu[rel] = nome, par
            if com_grafo:
                trocas.append((modelo, seu, chave, grafo.trocas_de_clipe(novo, modelo), grafo.trocas_de_clipe(proj, modelo, True)))
    for *_, a, b, _ in pares:
        for x in filter(None, (a, b)):
            usa[x[0]] = tenho.get(x[0])
            if usa[x[0]] is None:
                tarefas[x[0]] = _clipe, *x[1]
    t = time.time()
    if len(tarefas) > 12:
        print(f'varredura: {len(tarefas)} medidas a fazer, {len(usa) - len(tarefas)} guardadas (cada clipe tem duas: a sua e a do original)', flush=True)
    usa.update(zip(tarefas, paralelo(list(tarefas.values()), 4) if len(tarefas) > 3 else [f(*x) for f, *x in tarefas.values()]))
    achados, vistos = [], []
    inteiro = lambda x: x if x and 'erro' not in x and not x.get('aditivo') else None
    for modelo, nome, a, b, cat in pares:
        n, o = usa[a[0]], b and usa[b[0]]
        onde = nome if modelo == 'principal' else f'{modelo}:{nome}'
        for x, de in ((n, 'da versão'), (o or {}, 'do original')):
            if 'erro' in x:
                lacunas.append(f'{onde}: não medido na skin {de}: {x["erro"]}')
        if inteiro(n):
            par = b and b[1][2]
            vistos.append((modelo, onde, n))
            achados += [x | dict(clipe=onde, par=par) | (dict(depois=(nome, par, x['quadro'] + 1)) if 'junta' in x else {}) for x in julgar(n, inteiro(o), cat)]
    for modelo, seu, chave, T, T0 in trocas:
        L, dito = _trocas({r: (n, p, p and chave[True, p][1][2], usa[chave[False, r][0]].get('pontas'), usa[chave[False, r][0]].get('quadros')) for r, (n, p) in seu.items()},
                          {p: usa[chave[True, p][0]].get('pontas') for _, p in seu.values() if p}, T, T0, '' if modelo == 'principal' else modelo + ':')
        achados, notas = achados + L, notas + [f'{modelo}: {x}' for x in dito]
    for m in proj.modelos():
        seus = [x for y, _, x in vistos if y == m]
        if falta := [k for k in (f'{a} dentro de {b}' for a, b in contato.PARES) if seus and not any(k in x['contato'] for x in seus)]:
            notas.append(f'{m}: contato entre partes do corpo não conferido em {", ".join(falta)}: não achei esses ossos na malha')
        if n := sum(usa[a[0]].get('aditivo', False) for x, _, a, *_ in pares if x == m):
            notas.append(f'{m}: {n} arquivos guardam só a diferença para a pose de baixo e não foram medidos sozinhos')
    if n := [f'{onde} ({k})' for _, onde, x in vistos if (k := x['camera'].get('sem_foto'))]:
        notas.append(f'malha esticada em mais lugares do que a câmera confere por clipe: {", ".join(n[:6])}')
    if so := [m + ':' + n for m, n, _, b, _ in pares if not b]:
        notas.append(f'sem original para comparar, só com a faixa da Riot: {", ".join(so[:6])}{f" e mais {len(so) - 6}" if len(so) > 6 else ""}')
    dito = proj.cfg.get('varredura', {}).get('intencional', {})
    notas += [f'skin.toml: [varredura.intencional] "{k}" não vale sem `ate`, `clipes` e `motivo`' for k, v in dito.items() if not (isinstance(v, dict) and {'ate', 'clipes', 'motivo'} <= set(v))]
    r = dict(clipes=len(vistos), quadros=sum(x['quadros'] for *_, x in vistos), medidos=len(tarefas), segundos=round(time.time() - t, 1), lacunas=lacunas, notas=notas, achados=agrupar(achados, dito))
    igual = velho.get('juiz') == juiz                                   # regra nova acha outras coisas: a diferença não seria da skin
    r['corrigidos'] = _comparar(r['achados'], velho['achados'] if igual else None, {x for _, x, _ in vistos})
    integral.trocar(guarda, json.dumps(r | dict(medidas=usa, juiz=juiz), ensure_ascii=False, default=float))
    return r


def _comparar(L, velho, medidos):
    """Diz em cada achado o que mudou desde a varredura passada (`mudou`) e devolve o que sumiu dos clipes medidos agora.

    Compara clipe a clipe e pelo osso, não pela chave: ela muda de nome quando um osso entra ou sai da conta, e isso não é defeito novo nem corrigido."""
    lugares = lambda x: {(x['tipo'], c, r) for c in x['casos'] for r in x['raizes'] or ('',)}
    era, grave, agora = {}, set(), {k for x in L for k in lugares(x)}
    for z in velho or ():
        grave |= lugares(z) if z['defeito'] else set()
        for k in lugares(z):
            era[k] = max(z['casos'][k[1]], era.get(k, 0))
    for x in L:
        x['mudou'] = ''
        if velho is None:                                              # sem varredura anterior com as mesmas regras não há o que comparar
            continue
        seus, modelo = lugares(x), next(iter(x['casos'])).rpartition(':')[0]
        d = {c: v / max(max(y), 1e-9) for c, v in x['casos'].items() if (y := [era[k] for k in seus if k[1] == c and k in era])}
        saiu = any(k not in agora and k[0] == x['tipo'] and k[1] in medidos and k[1].rpartition(':')[0] == modelo and k[2] in (x['raizes'] or ('',)) for k in era)
        x['mudou'] = ('novo' if not d else 'piorou' if len(d) < len(x['casos']) or max(d.values()) > 1.2 or x['defeito'] and not grave & seus else 'melhorou' if min(d.values()) < .8 or saiu else '')
    return [dict(chave=z['chave'], diz=z['diz'], defeito=z['defeito'], clipes=foi) for z in velho or () if not agora & lugares(z) and (foi := [c for c in z['casos'] if c in medidos])]


def _trocas(A, B, T, T0, prefixo):
    """([achado], [nota]) das trocas em que uma junta salta e no original não, e dos ciclos que deixaram de fechar. A: {arquivo: (nome, arquivo do original, nome dele, pontas, quadros)};
    B: {arquivo: pontas}; T e T0: `grafo.trocas_de_clipe` da versão e do original.

    Só o original diz se a troca foi feita para emendar: a maioria das que o grafo escreve corta de uma pose para outra, na Riot inclusive."""
    longe = lambda fim, comeco: {j: float(NORMA(np.subtract(fim[j][1], comeco[j][0]))) for j in fim or () if j in (comeco or ()) and fim[j][1] and comeco[j][0]}
    def salto(fim, comeco, seg):
        return max(((v / max(1, round(seg * 30)), j) for j, v in longe(fim, comeco).items()), default=None)
    def achado(chave, texto, v, un, era, clipe, par, quadro, depois):
        return dict(chave=chave, diz=texto, valor=round(v, 1), un=un, quadro=quadro, original=round(era, 1), riot=None, categoria='troca', defeito=False, excesso=v / max(era, SALTO),
                    clipe=prefixo + clipe, par=par, depois=depois)
    r, ruins, so_nossas = [], {}, []
    for (a, b), seg in T.items():
        if a not in A or b not in A or not A[a][3] or not A[b][3]:         # não medido (já dito) ou camada aditiva
            continue
        pa, pb = A[a][1], A[b][1]
        if (pa, pb) not in T0:
            so_nossas.append(f'{A[a][0]} para {A[b][0]}')
            continue
        v, era = salto(A[a][3], A[b][3], seg), salto(B.get(pa), B.get(pb), T0[pa, pb])
        if v and era and v[0] > max(3 * era[0], era[0] + SALTO):
            ruins[a, b] = *v, era[0], seg
    while ruins:                                                       # a ponta que explica mais trocas é a causa delas
        (fim, anm), _ = collections.Counter(x for a, b in ruins for x in ((True, a), (False, b))).most_common(1)[0]
        seus = sorted(((ruins.pop(p), p) for p in list(ruins) if p[not fim] == anm), reverse=True)
        (v, j, era, seg), p = seus[0]
        viz = A[p[fim]]
        nome, _, par, _, n = A[anm]
        outros = list(dict.fromkeys(A[p[fim]][0] for _, p in seus))
        r.append(achado(f'{"fim" if fim else "começo"} de {nome}', f'{"o fim" if fim else "o começo"} não encosta {"no começo" if fim else "no fim"} de {", ".join(outros[:4])}{f" e mais {len(outros) - 4}" if len(outros) > 4 else ""}: '
                        f'{_junta(j)} salta na troca de {seg * 1000:.0f} ms', v, 'cm por quadro', era, nome, par, n - 1 if fim else 0, (viz[0], viz[2], 0 if fim else viz[4] - 1)))
    for nome, rel, par, pontas, n in A.values():
        # na corrida o fim fica a um passo do começo: o que passa do passo do original é que não fecha
        era, v = longe(B.get(rel), B.get(rel)), longe(pontas, pontas)
        sobra = {j: v[j] - 1.5 * B[rel][j][2] for j in v if j in era}
        if sobra and max(era[j] - 1.5 * B[rel][j][2] for j in era) < 2 and max(sobra.values()) > CICLO:
            j = max(sobra, key=sobra.get)
            r.append(achado('ciclo não fecha', f'{_junta(j)} acaba longe de onde começa', v[j], 'cm', era[j], nome, par, n - 1, (nome, par, 0)))
    return r, [f'{len(so_nossas)} trocas de clipe que o original não tem ficaram sem comparação: {", ".join(so_nossas[:4])}{" e outras" if len(so_nossas) > 4 else ""}'] if so_nossas else []


def _junta(j):
    """'mao_l' -> 'mão esquerda'"""
    parte, _, lado = j.partition('_')
    return ESCRITO.get(parte, parte) + (dict(l=' esquerd', r=' direit')[lado] + ('a' if parte in ('mao', 'coxa') else 'o') if lado else '')


# ------------------------------------------------------------------ o juízo: o que passa do original e do que a Riot costuma mostrar
@functools.cache
def _regua():
    return json.loads(REGUA.read_text(encoding='utf8'))['categorias'] if REGUA.is_file() else {}


def _faixa(cat, k):
    """(50%, 75%, 95%, 99%) dos clipes da Riot nessa medida: os da categoria ou, se foram poucos, os de todas. None sem referência."""
    R = _regua()
    return R.get(cat, {}).get(k) or R.get('todas', {}).get(k)


def _raiz(osso):
    """'L_Hand_blade2' -> 'hand'; 'Casca_PE2' -> 'casca'. Para quem corrige, os dois lados e as peças numeradas são a mesma causa."""
    return re.split(r'[_\d]', re.sub(r'^[lrc]_', '', osso.lower()))[0]


def _causa(x):
    """Os dois ossos que puxam, pelo nome inteiro: rasgo novo de um lado não se esconde atrás do que o original já mostra do outro."""
    return tuple(sorted(z.lower() for z in x['ossos']))


def _no_ar(L, vezes=0):
    """{causa: cm² de rasgo à vista}. O nome da peça fica de fora: ele muda de uma skin para outra, os ossos não."""
    r = collections.Counter()
    for x in L:
        if x['vezes'] > vezes and 'ar' in x:
            r[_causa(x)] += x['ar'][0]
    return r


def _juntos(L, chaves):
    """[[itens]]: ficam juntos os que dividem alguma chave, direto ou por meio de outro."""
    grupos = []
    for x in L:
        s, X, resto = set(chaves(x)), [x], []
        for t, Y in grupos:
            if s & t:
                s, X = s | t, Y + X
            else:
                resto.append((t, Y))
        grupos = resto + [(s, X)]
    return [X for _, X in grupos]


def categoria(clipes, arquivo=''):
    """O que o clipe é, pelo nome dele no grafo; o do arquivo só serve quando nenhum nome diz. A régua da Riot pergunta aqui também: as duas pontas falam da mesma categoria."""
    return next((c for x in (*sorted(clipes, reverse=True), arquivo) if (c := estudo.categoria(x)) != 'outro'), 'outro')


def julgar(n, o, cat):
    """[achado] de um clipe. `n` e `o`: a medida da versão e a do original no mesmo clipe (None sem original).

    `defeito` é só o que se demonstra, sempre além do original: arquivo sem conversão, malha rasgada à vista, corpo inteiro que some, peça que pisca, membro dentro do corpo (pela fundura ou por quanto dele entrou,
    mais do que em 99% dos clipes da Riot), corpo que se parte no meio e junta que sai do caminho num quadro só e volta (mais do que em 95%). O resto é para conferir, com o número do original e a faixa da Riot ao
    lado: giro, salto e chão podem ser a intenção de quem anima, e quem decide é quem edita."""
    L, velho = [], o or {}

    def diz(chave, texto, valor, un, quadro, era, piso, defeito=False, **mais):
        faixa = _faixa(cat, mais.pop('regua', ''))
        L.append(dict(chave=chave, diz=texto, valor=valor, un=un, quadro=quadro, original=era if o else None, riot=faixa and faixa[2], categoria=cat, defeito=bool(defeito),
                      excesso=float(valor / max(era or 0, piso, faixa[2] if faixa else 0))) | mais)
    if n.get('trilhas') and n['trilhas'][0] > 3:
        cm, q, osso = n['trilhas']
        diz('sem conversão', f'o arquivo tem as trilhas do esqueleto original e o esqueleto mudou: {osso} sai do lugar', cm, 'cm', q, 0., 1., True, osso=osso)
        return L                                                       # o resto do que se mede neste clipe é consequência
    lista = lambda s, k: ', '.join(s[:k]) + (' e outros' if len(s) > k else '')
    era, visto = _no_ar(velho.get('rasgo', [])), n['camera']['ar'][0]
    alem, rasga = ({c: v for c, v in _no_ar(n['rasgo'], vezes).items() if v > 1.5 * era[c] + 5} for vezes in (0, RASGA))
    for X in _juntos([x for x in n['rasgo'] if 'ar' in x and _causa(x) in alem], lambda x: [(z[:2].lower() in ('l_', 'r_') and z[0].lower(), _raiz(z)) for z in x['ossos']]):      # um achado por lugar
        causas, pior = {_causa(x) for x in X}, max(X, key=lambda x: x['ar'][0])
        ar, ossos, pecas = min(visto, sum(alem[c] for c in causas)), list(dict.fromkeys(z for x in X for z in x['ossos'])), sorted({x['peca'] for x in X})
        if ar > AR / 4:
            diz('malha estica', f'a malha estica à vista entre {lista(ossos, 4)} ({", ".join(pecas)}, {sum(x["n"] for x in X)} faces, até {max(x["cm"] for x in X):.0f} cm e {max(x["vezes"] for x in X):.0f} vezes '
                'o repouso)', ar, 'cm² à vista', pior['ar'][1], sum(era[c] for c in causas), AR / 4, min(visto, sum(rasga.get(c, 0) for c in causas)) > AR, regua='ar', vista=VISTA[pior['ar'][2]],
                vertice=pior['vertice'], ossos=ossos)
    for med, chave, texto, sobra in (('emenda', 'emenda abre', 'a emenda abre', 2.), ('solta', 'peça se afasta', 'a peça se afasta de onde encosta', 8.)):
        era = dict.fromkeys(velho.get('tem', {}).get(med, ()), 0.)     # o original tem e mantém fechada: abrir é da nossa versão. O que ele não tem se mede pela Riot
        for x in velho.get(med, []):
            era[k] = max(era.get(k := '+'.join(_causa(x)), 0.), x['cm'])
        for x in n[med]:
            meio, regua = x.get('meio', False), med + ' do corpo' * x.get('corpo', False)
            z = era.get('+'.join(_causa(x)), 0. if meio else None)     # o lado esquerdo e o direito do mesmo osso do corpo: em 346 skins da Riot, uma se parte aí
            if x['cm'] > (sobra + (1.5 * z if z is not None else (_faixa(cat, regua) or (0, 0, 0, 0))[2])):
                diz(chave, ('o corpo se parte no meio, ' if meio else '') + f'{texto} entre {" e ".join(x["ossos"])} ({x["peca"]})', x['cm'], 'cm', x['quadro'], z, sobra, meio, regua=regua,
                    vertice=x['vertice'], ossos=x['ossos'])
    for raiz, (v, q, casa, sai) in n.get('atravessa', {}).items():
        z, _, _, saia = velho.get('atravessa', {}).get(raiz, (0, 0, '', 0))
        limite, passa = ((_faixa(cat, k) or (0, 0, 0))[2] for k in ('fura', 'atravessa'))
        if v > max(z + 5, limite) or sai > max(saia + 5, passa):
            diz('apêndice atravessa', f'{raiz} fura {casa}, de onde nasce' + f', e em {sai}% do clipe entra e sai' * (sai > 0), v, '% do clipe', q, z, 5., sai > max(saia, passa) + FURA, regua='fura', ossos=[raiz, casa])
    tinha, muda = {b: velho['some'].get(b, (0, 0, 0, 0)) for b in o['tem']['osso']} if o else {}, collections.defaultdict(list)
    (tudo, meio), era = n['some'].get(INTEIRO, (0, 0))[:2], tinha.get(INTEIRO, (100,))[0]
    foi = tudo > era + OUTRA                                           # o que mais se esconde neste clipe é consequência
    if foi:
        diz('corpo some', 'o corpo inteiro fica escondido', tudo, '% do clipe', meio, era, OUTRA, True)
    for b in () if foi else [b for b in n['tem']['osso'] if b != INTEIRO]:
        (v, q, vezes, quando), (z, zq, vezes0, _) = n['some'].get(b, (0, 0, 0, 0)), tinha.get(b, (None, 0, 0, 0))
        if vezes > vezes0:
            muda['peça pisca', vezes, vezes0, quando, z is not None].append(b)
        elif z is not None and abs(v - z) > OUTRA:
            muda[('peça some', v, z, q, False) if v > z else ('peça aparece', 100 - v, 100 - z, min(zq, n['quadros'] - 1), False)].append(b)
    fala = {'peça pisca': (f'aparece ou some por até {PISCA} quadros e volta', 'vezes', 1.), 'peça some': ('fica escondida', '% do clipe', OUTRA), 'peça aparece': ('fica à vista', '% do clipe', OUTRA)}
    for (chave, v, z, q, defeito), B in muda.items():
        texto, un, piso = fala[chave]
        diz(chave, f'a pele de {lista(B, 4)} {texto}', v, un, q, z, piso, defeito, ossos=B)
    for k, seu in n['contato'].items():
        faixa, deles = _faixa(cat, k) or (0, 0, 0, 0), velho.get('contato', {}).get(k, {})
        for l, (cm, q, pct, osso, pele) in seu.items():                # cada lado contra o mesmo lado do original
            z, _, pct0, _, pele0 = deles.get(l, (0, 0, 0, '', 0))
            enfia = pele > max(pele0 + ENTRA, (_faixa(cat, f'{k}: pele') or (0, 0, 0, 0))[3])
            if ' dentro de ' in k and (enfia or cm > max(3., faixa[1]) and (cm > z + 3 or pct > 2 * pct0 + 20 or pele > pele0 + ENTRA / 2)):
                diz(k, ' '.join(ESCRITO.get(p, p) for p in k.split()) + f' ({osso}), {pct}% do clipe contra {pct0}%' + (f', até {pele}% da pele lá dentro contra {pele0}%' if pele > pele0 else ''),
                    cm, 'cm', q, z, 3., _faixa(cat, k) and pct >= 5 and (cm > max(z + FUNDO, faixa[3]) or enfia), regua=k, osso=osso)
            elif k == 'estalo da malha' and cm > max(contato.LIMITE[k], z * 1.5):
                diz(k, f'a malha espicha e volta em quatro quadros perto de {osso}', cm, 'cm', q, z, contato.LIMITE[k], osso=osso)
    if o and cat in ('ataque', 'magia') and n.get('tela') and max(o.get('tela') or [0]) > .05:      # dano sai no começo e a mistura do grafo come quadros: abrir tarde é abrir pouco, e a média do clipe não vê
        era = np.interp(np.linspace(0, 1, len(n['tela'])), np.linspace(0, 1, len(o['tela'])), o['tela'])
        k, tem = np.flatnonzero(era >= CHEIO * era.max()), np.array(n['tela'])
        a, b = float(tem[k].mean()), float(era[k].mean())
        if 100 * a < GOLPE * b:
            diz('golpe menor', f'o golpe enche {a:.1f} m² da tela nos {len(k)} quadros em que o original enche {b:.1f}', round(100 - 100 * a / b), '% a menos', int(k[(tem[k] / era[k]).argmin()]), 0, 100 - GOLPE, so_isto=True)
    foi = set()
    for med, texto, sobra in (('giro', 'gira no próprio eixo', 45), ('dobra', 'aponta para outro lado de um quadro para o outro', 8), ('estalo', 'sai do caminho num quadro só e volta', 5),
                              ('tranco', 'salta num quadro só', 10)):
        for j, (v, q) in n[med].items():
            parte = j.partition('_')[0]
            z, faixa = velho.get(med, {}).get(j, (0,))[0], _faixa(cat, f'{med} {parte}')
            if v > max(1.5 * z + sobra, faixa[1 if o else 2] if faixa else 0) and (o or faixa) and (med != 'tranco' or (j, q) not in foi):       # sem original e sem faixa não há comparação
                foi.add((j, q))
                diz(f'{med} {parte}', f'{_junta(j)} {texto}', round(v), '°' if med in ('giro', 'dobra') else 'cm', q, round(z), sobra, med == 'estalo' and faixa and v > max(z + ESTALO, faixa[2]),
                    regua=f'{med} {parte}', junta=j)
    for g, sobra in ('pé', 3.), ('corpo', 8.), ('peça', 15.):
        c, z, faixa = n['chao'][g], velho.get('chao', {}).get(g, dict(cm=0))['cm'], _faixa(cat, f'chao {g}') or (0, 0, 0, 0)
        if c['cm'] > max(z + sobra, faixa[1 if o else 2]):
            diz(f'{g} abaixo do chão', f'{c["osso"]} abaixo do chão em {c["quadros"]} quadros', c['cm'], 'cm', c['quadro'], z, sobra, regua=f'chao {g}', osso=c['osso'])
    return L


def agrupar(L, dito=None):
    """Um achado por causa, com os clipes em que ela aparece, do pior para o menor. `dito`: o que o skin.toml declara de propósito, que só vale nos clipes e até o valor escritos lá: o resto,
    com o mesmo nome, continua defeito."""
    saida, modelo = [], lambda x: x['clipe'].rpartition(':')[0]
    for X in _juntos(L, lambda x: [(modelo(x), x['chave'], _raiz(z)) for z in x.get('ossos', ('',))]):      # rasgos que dividem osso são a mesma causa, em qualquer clipe
        raizes = sorted({_raiz(z) for x in X for z in x.get('ossos', ())})
        chave = (f'{modelo(X[0])}: ' if modelo(X[0]) else '') + X[0]['chave'] + (' ' + '+'.join(raizes) if raizes else '')
        vale = d if isinstance(d := (dito or {}).get(chave), dict) else {}
        aceita = lambda x: bool(vale.get('motivo')) and x['clipe'] in vale.get('clipes', ()) and x['valor'] <= vale.get('ate', 0)
        for aceito in False, True:
            if Y := sorted((x for x in X if aceita(x) == aceito), key=lambda x: (-x['defeito'], -x['excesso'])):
                casos = {}
                for x in Y:
                    casos[x['clipe']] = max(casos.get(x['clipe'], 0), x['valor'])
                saida.append(Y[0] | dict(chave=chave, tipo=Y[0]['chave'], raizes=raizes, clipes=list(casos), casos=casos, defeito=any(x['defeito'] for x in Y), aceito=vale['motivo'] if aceito else None))
    return sorted(saida, key=lambda x: (bool(x['aceito']), -x['defeito'], -x['excesso']))


def pendentes(r):
    """Os defeitos demonstrados que ninguém declarou intencionais: são eles que travam a entrega."""
    return [x for x in r['achados'] if x['defeito'] and not x['aceito']]


# ------------------------------------------------------------------ o que se diz
def _linha(x):
    n = lambda v: f'{v:.0f}' if v >= 10 else f'{v:.1f}'
    ref = [f'original {n(x["original"])}' if x['original'] is not None else 'sem original'] + ([f'95% da Riot até {n(x["riot"])}'] if x['riot'] is not None else [])
    ref = '' if x.get('so_isto') else f' ({"; ".join(ref)})'
    resto = f'; mais {len(x["clipes"]) - 1}: {", ".join(x["clipes"][1:5])}{"..." if len(x["clipes"]) > 5 else ""}' if len(x['clipes']) > 1 else ''
    return f'{x["clipe"]}:{x["quadro"]}  {x["diz"]}: {n(x["valor"])} {x["un"]}{ref}{resto}  [{x["chave"]}]'


def dizer(r, nome, tudo=False, mexidos=None):
    """As linhas do laudo. Depois de construir: todo defeito, o que mudou e quantos sobram. Em `revisar`, tudo.
    `mexidos`: só narra o achado desses clipes, ou o que piorou; o resto vira contagem."""
    vivos = [x for x in r['achados'] if not x['aceito']]
    fora = [] if tudo or mexidos is None else [x for x in vivos if x['mudou'] != 'piorou' and not mexidos.intersection(x['clipes'])]
    vivos = [x for x in vivos if x not in fora]
    D, C = [x for x in vivos if x['defeito']], [x for x in vivos if not x['defeito']]
    mostra = C if tudo else [x for x in C if x['mudou'] in ('novo', 'piorou')][:5]
    L = [f'varredura: {r["clipes"]} clipes e {r["quadros"]} quadros contra o original: {len(D)} {"defeito" if len(D) == 1 else "defeitos"}, {len(C)} a conferir ({r["segundos"]:.0f} s, {r["medidos"]} clipes medidos agora)']
    L += [f'  NÃO VISTO {x}' for x in r['lacunas'][:None if tudo else 4]]
    if not tudo and len(r['lacunas']) > 4:
        L.append(f'  NÃO VISTO e mais {len(r["lacunas"]) - 4}')
    L += [f'  DEFEITO {x["mudou"] + " " if x["mudou"] else ""}{_linha(x)}' for x in (D if tudo else D[:8])]
    L += [f'  conferir {x["mudou"] + " " if x["mudou"] else ""}{_linha(x)}' for x in mostra]
    L += [f'  corrigido {x["chave"]} em {", ".join(x["clipes"][:4])}{"..." if len(x["clipes"]) > 4 else ""}' for x in r['corrigidos'][:None if tudo else 6]]
    L += [f'  de propósito, segundo o skin.toml: {_linha(x)}. {x["aceito"]}' for x in r['achados'] if x['aceito'] and (tudo or x['mudou'])]
    if tudo:
        L += [f'  nota: {x}' for x in r['notas']]
    if fora:
        L.append(f'  mais {len(fora)} achados em clipes que você não mexeu: ./f revisar {nome}')
    if D:
        x = D[0]
        modelo, _, clipe = x['clipe'].rpartition(':')
        L.append(f'  ver: ./f folha {nome} {clipe}:{x["quadro"]} --contra --vistas {x.get("vista", "frente,lado")}{f" --modelo {modelo}" if modelo else ""}   todos com foto: ./f revisar {nome} --fotos 12')
        if tudo:
            L.append(f'  se este é de propósito, no skin.toml, em [varredura.intencional]: "{x["chave"]}" = {{ ate = {math.ceil(max(x["casos"].values()))}, clipes = {json.dumps(x["clipes"], ensure_ascii=False)}, motivo = "..." }}')
    elif len(C) > len(mostra) and not fora:
        L.append(f'  a lista toda, com foto: ./f revisar {nome} --fotos 12')
    return L


def comando(proj, a):
    """./f revisar: a varredura inteira, com foto dos piores."""
    r = varrer(proj)
    if a.clipes:
        novo = ProjetoExportado(proj.pasta, leitura=True)
        quais = {novo.nome_curto(c) if ':' not in c else c for c in a.clipes}
        r['achados'] = [x for x in r['achados'] if quais & set(x['clipes'])]
    print(*dizer(r, proj.nome, True), sep='\n')
    if a.fotos:
        _fotos(proj, r['achados'][:a.fotos], not a.clipes)
    if a.exigir and (pendentes(r) or r['lacunas']):
        sys.exit(1)


def _lados(novo):
    """[(modelo, [(lado do tronco, clipe, quadro, rumo)], submalhas à mostra)]: cada estado das peças, dos que mais duram para os que menos, no quadro e no rumo em que a câmera vê melhor cada lado do
    tronco. Toda peça aparece em algum estado e some em outro: é quando ela some que se vê o que há por baixo. Estado que não mostra nada já é achado da varredura."""
    saida, lados = [], np.array([(0, -1, 0), (0, 1, 0), (1, 0, 0), (-1, 0, 0)])
    olho = np.stack([np.array([0, -np.cos(np.radians(INCLINA)), np.sin(np.radians(INCLINA))]) @ rot((0, 0, 1), g) for g in VISTA])      # de onde a câmera olha, em cada rumo
    for modelo in novo.modelos():
        if 'bin_anim' not in novo.modelos()[modelo]:
            continue
        m, toca, dura = Modelo(novo, modelo, textura=False), grafo.tocados(novo, modelo), {}
        C = anatomia.corpo_amplo(m.E)
        i = next((C[k] for k in ('peito', 'tronco', 'quadril') if k in C), 0)
        for nome, rel in novo.curtos(modelo).items():
            if rel.lower() not in toca:
                continue
            T, R, X, _, tem = fm.ler_anm(m.pega(rel), m.E.sk)
            if m.E.aditivo(T, tem):
                continue
            ve = np.einsum('qab,sb,ga->qsg', orto(m.E.fk(T, R, X)[:, i] @ m.E.inv[i]), lados, olho)
            for vis in m.aparencias(nome, range(len(T))):
                for x in np.unique(vis, axis=0):
                    q = np.flatnonzero((vis == x).all(1))
                    n, L = dura.setdefault(tuple(x.tolist()), (0, []))
                    for s in range(4):
                        k, g = np.unravel_index(ve[q, s].argmax(), ve[q, s].shape)
                        L.append((s, float(ve[q[k], s, g]), nome, int(q[k]), list(VISTA)[g]))
                    dura[tuple(x.tolist())] = n + len(q), L
        visto = set()
        for x, (n, L) in sorted(dura.items(), key=lambda y: (-y[1][0], y[0])):
            if any(x) and not visto >= set(enumerate(x)):
                visto |= set(enumerate(x))
                saida.append((modelo, [(dizer, *max((y for y in L if y[0] == s), key=lambda y: y[1])[2:]) for s, dizer in enumerate(('peito', 'costas', 'esquerda', 'direita'))], x))
    return saida


def _fotos(proj, L, estados=True, px=250, lado=390):
    """revisao.png: uma linha por achado, na câmera do jogo, a nossa e o original, no quadro pior. Defeito de pose sai em dois rumos; salto e troca de clipe, no quadro e no seguinte.
    aparencias.png: cada estado das peças, dos quatro lados do tronco. Pele por fora da roupa, buraco e peça sem pintura não têm número que os separe do que a Riot faz: só se acham olhando."""
    from PIL import Image
    from . import folhas
    from .imagens import rotulo
    from .percepcao import pintar
    abertos, novo = {}, ProjetoExportado(proj.pasta, leitura=True)

    def abre(modelo, original=False):
        if (modelo, original) not in abertos:
            m = Modelo(proj if original else novo, modelo, original)
            abertos[modelo, original] = m, [np.array(Image.open(t).convert('RGB')) for t in m.tex]
        m, tex = abertos[modelo, original]
        return m, tex, abertos.setdefault(modelo, float(np.ptp(m.pos[np.unique(m.F[m.visivel])][:, 2])))

    def foto(modelo, original, clipe, q, g, dizer, ver=None):
        m, tex, alt = abre(modelo, original)
        q = min(q, len(m.matrizes(clipe)) - 1)
        P, ver = m.poses(clipe, [q])[0], m.mostra(clipe, [q]) if ver is None else np.array([ver])
        if (quais := np.unique(m.F[ver[0][m.M]])).size:
            P = P - [*(P[quais].min(0) + P[quais].max(0))[:2] / 2, 0]
        im = Image.fromarray(pintar(P[None], m.F, m.M, m.uv, tex, g, px, alt, visivel=ver, largura=3)[0])
        y = tela(P[quais], alt, g)[1] * px / ALTURA_PX + im.height * .6 if quais.size else np.array([im.height / 2])
        y = int(np.clip((y.min() + y.max() - lado) / 2, 0, im.height - lado))
        return rotulo(im.crop(((im.width - lado) // 2, y, (im.width + lado) // 2, y + lado)), f'{"original" if original else dizer} {clipe[-20:]} q{q}')

    linhas = []
    for x in L:
        modelo, _, nome = x['clipe'].rpartition(':')
        modelo, rumo, depois = modelo or 'principal', next((k for k, v in VISTA.items() if v == x.get('vista')), 0), x.get('depois')
        # clipe novo (None): não há original para pôr ao lado
        linhas.append(folhas.tira([foto(modelo, original, clipe, q, g, x['tipo']) for original in (False, True) for clipe, q, g in (
            (x['par'] if original else nome, x['quadro'], rumo), (depois[original], depois[2], rumo) if depois else (x['par'] if original else nome, x['quadro'], (rumo + 90) % 360)) if clipe is not None]))
    if linhas:
        folhas.gravar(proj.trabalho / 'revisao.png', linhas)
    linhas = [folhas.tira([foto(modelo, False, clipe, q, g, f'{dizer}:', ver) for dizer, clipe, q, g in L]) for modelo, L, ver in (_lados(novo) if estados else ())]
    if linhas:
        print(f'cada estado das peças ({len(linhas)}), no quadro em que a câmera vê melhor cada lado do corpo. Procure pele por fora da roupa, buraco e peça sem pintura:')
        folhas.gravar(proj.trabalho / 'aparencias.png', linhas)
