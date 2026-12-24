"""Regiões que o pedido não pode mexer: a mesma seleção, relida dos arquivos exportados da versão de partida e da nova.

A seleção é por identidade (submesh e osso pelo nome), nunca pela posição na pose: região que se escolhe deformada pode sair vazia, e vazio não prova nada.
Quatro respostas, que não se confundem: `ok`, `mudou`, `ausente` (retirada declarada, com motivo) e `inconclusiva` (não deu para comparar). Só as três primeiras são medida, e só `ok` e `ausente` passam.

  "protege": [{"nome": "rosto", "submeshes": ["Head"], "ossos": "^(Head|Jaw)$", "ancora": "Neck", "clipes": ["run"], "compara": ["forma", "pesos", "cor", "movimento"]}]

`submeshes` ou `ossos` é obrigatório; o resto tem padrão. `ancora`: osso contra o qual o movimento é lido (sem ela, o mundo). `ausente`: motivo de a região sumir de propósito.
O tempo do clipe é o do jogo: um quadro a cada `mTickDuration` da variante no grafo (base/MOTOR.md). Sem o campo, 30.
Variante que passa a tocar o arquivo ou deixa de tocar também é mudança. A taxa escrita no ANM só vale se o projeto não declara `bin_anim`. Se há grafo e nenhuma variante toca
o arquivo nas duas versões, ele não tem relógio no jogo: só as poses são comparadas, e o detalhe avisa.
Região `ausente` só vale se a peça não continua na malha nova, nem movida ou deformada em outra submesh. O resultado traz `pegas`: as armas da partida que estavam inteiras na seleção,
saíram e não têm no lugar superfície nova nem peça solta parecida nos mesmos ossos.
NÃO prova: material, efeito, física ao vivo, visibilidade por evento, nem que a região continua bonita ao lado do que mudou.
"""
import re
import shutil
from collections import Counter
from functools import cached_property
from types import SimpleNamespace
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from . import estado, formatos as fm
from .esqueleto import Esqueleto
from .grafo import arquivo_do
from .malha import Malha

COMPARA = ('forma', 'pesos', 'cor', 'movimento')
CAMPOS = {'nome', 'modelo', 'submeshes', 'ossos', 'ancora', 'clipes', 'compara', 'ausente'}
FORMA, UV, PESO, MOVE = .0005, .002, .02, .002          # metros, fração da textura, peso, metros
VOLTAS = 8                                              # repetições da textura num triângulo; acima disso ele cobre quase tudo e não diz nada
MOVIDA, OCUPA, LUGAR = .2, .5, .015                      # fração dos triângulos que denuncia peça movida; fração do lugar ou do tamanho da arma, e metros, que denunciam outra no lugar
TINTA, AREA = 16, .005                                  # níveis de 255, fração dos texels (recompressão muda poucos texels, pouco)


class Inconclusiva(ValueError):
    pass


def _exige(ok, msg):
    if not ok:
        raise Inconclusiva(msg)


class _Lado:
    """Uma versão da região: esqueleto, malha, candidatos (submeshes pedidas) e escolhidos (dos candidatos, os que são destes ossos)."""
    def __init__(self, abre, cfg, z):
        self.abre, self.cfg = abre, cfg
        try:
            self.E = E = Esqueleto(abre(cfg['skl'].lower()))
            self.M = M = Malha(abre(cfg['skn'].lower()), E)
        except Exception as x:                          # noqa: BLE001  arquivo ausente ou corrompido: não há o que comparar
            raise Inconclusiva(f'malha ou esqueleto ilegível ({type(x).__name__}: {str(x)[:120]})') from x
        self.nomes = [n.lower() for n in E.nomes]
        subs = [n.lower() for n in M.nomes]
        pedidas = [s.lower() for s in z.get('submeshes') or M.nomes]
        falta = [s for s in pedidas if s not in subs] + [o for o in z.get('ossos') or [] if o.lower() not in self.nomes]
        _exige(not falta, 'o seletor não acha ' + ', '.join(falta))
        self.k = [subs.index(s) for s in pedidas]
        self.F = np.concatenate([M.F[k] for k in self.k])
        self.cand = np.unique(self.F)
        w = M.w[self.cand]
        _exige(np.isfinite(M.p[self.cand]).all() and np.isfinite(M.uv[self.cand]).all() and np.isfinite(w).all() and (abs(w.sum(1) - 1) < .02).all() and np.isfinite(E.bind).all(),
               'número inválido na malha, nos pesos ou no repouso')
        dentro = np.isin(M.b[self.cand], [self.nomes.index(o.lower()) for o in z['ossos']]) if z.get('ossos') else np.ones(w.shape, bool)
        self.parte = np.zeros(len(M.p)); self.parte[self.cand] = (w * dentro).sum(1)
        self.sel = self.cand[self.parte[self.cand] >= .5]

    def influencias(self, minimo=.05):
        b, w = self.M.b[self.sel], self.M.w[self.sel]
        return [self.nomes[i] for i in np.unique(b[w > minimo])]

    def sub(self, i):
        return np.array([n.lower() for n in self.M.nomes])[self.M.sub[i]]

    @cached_property
    def grafo(self):
        """{arquivo (hash): {variante: quadros por segundo no jogo}}; None se o projeto não declara `bin_anim`."""
        if not self.cfg.get('bin_anim'):
            return None
        r = {}
        try:
            for e in fm.ler_bin(self.abre(self.cfg['bin_anim'].lower())).entradas:
                for k, c in fm.valor(e, 'mClipDataMap', []) or []:
                    p, t = arquivo_do(c), fm.valor(c, 'mTickDuration') or 1 / 30
                    if p is not None:
                        _exige(np.isfinite(t) and t > 0, f'mTickDuration inválido na variante {k:08x}')
                        r.setdefault(p if isinstance(p, int) else fm.hash_caminho(p.lower()), {})[f'{k:08x}'] = round(1 / t, 2)
        except Inconclusiva:
            raise
        except Exception as x:                          # noqa: BLE001
            raise Inconclusiva(f'grafo de animação ilegível ({type(x).__name__}: {str(x)[:120]})') from x
        return r

    def relogio(self, rel):
        """{variante: quadros por segundo no jogo} de quem toca o arquivo; vazio se ninguém toca."""
        return (self.grafo or {}).get(fm.hash_caminho(rel.lower()), {})


def _pares(A, B):
    """Para cada vértice escolhido de A, o correspondente entre os candidatos de B, e se é o mesmo vértice com certeza.

    Mesmos triângulos: a mesma posição na lista. Senão, o mais parecido em posição, UV, pesos e submesh, e só é o mesmo se está no mesmo lugar."""
    a, b = A.sel, B.cand
    if np.array_equal(np.searchsorted(A.cand, A.F), np.searchsorted(b, B.F)):
        return b[np.searchsorted(A.cand, a)], np.ones(len(a), bool)
    marca = lambda L, i: np.c_[L.M.p[i], .05 * L.M.uv[i], .05 * np.einsum('nk,nkd->nd', L.M.w[i], L.E.bind[L.M.b[i]][..., :3, 3]),
                               .01 * (L.sub(i)[:, None] == [n.lower() for n in A.M.nomes])]
    x, y = marca(A, a), marca(B, b)
    q = (y * y).sum(1)
    j = b[np.concatenate([(q - 2 * x[i:i + 512] @ y.T).argmin(1) for i in range(0, len(x), 512)])]
    return j, np.linalg.norm(A.M.p[a] - B.M.p[j], axis=1) <= FORMA


def _faces(L, F, mapa=None):
    """Triângulos por posição soldada, começando pelo menor vértice: guarda a orientação e ignora a costura de UV."""
    f = L.solda[F if mapa is None else mapa[F]]
    return np.take_along_axis(f, (f.argmin(1)[:, None] + np.arange(3)) % 3, 1)


def _malha(A, B, compara):
    """-> (o que há em A e não está igual em B, quantos vértices saíram da seleção). Roda nos dois sentidos: buraco e peça acrescentada aparecem."""
    (j, mesmo), r = _pares(A, B), []
    trocados = int((mesmo & ((B.parte[j] < .5 - PESO) | (A.sub(A.sel) != B.sub(j)))).sum())
    if 'forma' in compara:
        d = np.linalg.norm(A.M.p[A.sel] - B.M.p[j], axis=1)
        if d.max() > FORMA:
            r.append(f'forma: até {d.max() * 100:.2f} cm em {(d > FORMA).sum()} de {len(d)} vértices')
        for L in (A, B):
            L.solda = np.unique(L.M.p, axis=0, return_inverse=True)[1].ravel()
        mapa = np.full(len(A.M.p), -1); mapa[A.sel] = j
        f = _faces(B, A.F[(mapa[A.F] >= 0).all(1)], mapa)
        n = len({*map(tuple, f.tolist())} - {*map(tuple, _faces(B, B.F).tolist())})
        if n:
            r.append(f'forma: {n} triângulos sem par')
    if 'forma' in compara or 'cor' in compara:           # a cor é lida nos texels da versão de partida: com outra UV, seriam os errados
        u = np.abs(A.M.uv[A.sel] - B.M.uv[j]).max(1)
        if u.max() > UV:
            r.append(f'UV: até {u.max():.3f} em {(u > UV).sum()} vértices')
    if 'pesos' in compara:
        ordem = {n: i for i, n in enumerate(dict.fromkeys([*A.nomes, *B.nomes]))}
        def denso(L, i):
            D, col = np.zeros((len(i), len(ordem))), np.array([ordem[n] for n in L.nomes])
            np.add.at(D, (np.arange(len(i))[:, None], col[L.M.b[i]]), L.M.w[i])
            return D
        d = np.abs(denso(A, A.sel) - denso(B, j)).max(1)
        if d.max() > PESO:
            r.append(f'pesos: até {d.max():.2f} em {(d > PESO).sum()} vértices')
    _exige(r or mesmo.any(), 'nenhum vértice correspondente na outra versão')
    return r, trocados


def _cor(A, B):
    """Os texels que a região usa na versão de partida, sem a borda de 4 px: o bloco comprimido do vizinho vaza até ali. Supõe textura que repete."""
    r, sel = [], np.isin(np.arange(len(A.M.p)), A.sel)
    for k in A.k:
        f = A.M.F[k][sel[A.M.F[k]].all(1)]
        if not (sel & (A.M.sub == k)).any():
            continue
        _exige(len(f), f'{A.M.nomes[k]}: nenhum triângulo inteiro na seleção, a cor não foi medida. Ajuste `ossos` ou `submeshes`')
        tx = A.cfg['texturas']
        rel = tx.get(A.M.nomes[k], tx['*']).lower()
        try:
            x, y = (fm.ler_tex(L.abre(rel)).astype(int) for L in (A, B))
        except Exception as e:                          # noqa: BLE001
            raise Inconclusiva(f'textura ilegível: {rel} ({type(e).__name__})') from e
        _exige(x.shape == y.shape, f'{rel}: tamanho ou canais da textura mudaram, {x.shape} e {y.shape}')
        h, l = x.shape[:2]
        m = Image.new('L', (l, h)); d = ImageDraw.Draw(m)
        uv = A.M.uv[f]
        de = np.floor(uv.min(1)).astype(int)
        ate = np.maximum(de + 1, np.ceil(uv.max(1)).astype(int))
        _exige((ate - de).max() <= VOLTAS, f'{A.M.nomes[k]}: um triângulo repete a textura mais de {VOLTAS} vezes, a cor não foi medida')
        for t, (x0, y0), (x1, y1) in zip(uv, de, ate):   # o que passa do limite volta pelo outro lado: desenha uma vez por volta
            for i in range(x0, x1):
                for j in range(y0, y1):
                    d.polygon([tuple(p) for p in (t - [i, j]) * [l, h]], 255)
        dentro = np.asarray(m.filter(ImageFilter.MinFilter(9))) > 0
        if not dentro.any():
            dentro = np.asarray(m) > 0
        _exige(dentro.any(), f'{A.M.nomes[k]}: a região não cobre nenhum texel de {rel}')
        n = (np.abs(x - y).max(-1) > TINTA)[dentro].mean()
        if n > AREA:
            r.append(f'cor: {n * 100:.1f}% da área em {A.M.nomes[k]}')
    return r


def _movimento(A, B, z):
    """Matriz de pele dos ossos que seguram a região, aplicada aos mesmos pontos de repouso. -> (diferenças, clipes em que ela aparece)"""
    nomes, r, vistos = A.influencias(), [], 0
    for L, O, diz in ((B, A, 'passou a ser levada por'), (A, B, 'deixou de ser levada por')):
        if outros := set(L.influencias(.05 + PESO)) - set(O.influencias()):
            r.append(f'movimento: a região {diz} {", ".join(sorted(outros))}')
    anc = (z.get('ancora') or '').lower()
    falta = [n for n in [*nomes, *[anc] * bool(anc)] if n not in B.nomes]
    _exige(not falta, 'a versão nova não tem ' + ', '.join(falta))
    ia, ib = ([L.nomes.index(n) for n in nomes] for L in (A, B))
    pontos = A.E.bind[ia] @ np.array([[0, 0, 0, 1], [.1, 0, 0, 1], [0, .1, 0, 1], [0, 0, .1, 1]]).T         # a junta e 10 cm em cada eixo dela
    for c, rel in z['clipes'].items():
        P, vivo, tempo = [], [], []
        for L, i in ((A, ia), (B, ib)):
            try:
                T, R, S, fps = fm.ler_anm(L.abre(rel), L.E.sk)[:4]
                D = L.E.fk(T, R, S) @ L.E.inv
            except Exception as x:                      # noqa: BLE001
                raise Inconclusiva(f'{c}: clipe ausente ou ilegível ({type(x).__name__})') from x
            _exige(len(D) and np.isfinite(D).all(), f'{c}: clipe vazio ou com número inválido')
            vivo.append(np.linalg.norm(D[:, i, :3, :3], axis=-2).min(-1) > .3)                             # osso encolhido esconde a peça
            if anc:
                a = D[:, L.nomes.index(anc)]
                _exige((np.abs(np.linalg.det(a[:, :3, :3])) > 1e-3).all(), f'{c}: a âncora {anc} está encolhida')
                D = np.linalg.inv(a)[:, None] @ D
            P.append((D[:, i] @ pontos)[..., :3, :]); tempo.append((len(D), round(float(fps), 2)))
        x, y = A.relogio(rel), B.relogio(rel)
        fala = lambda v: f'a {v:g} quadros por segundo' if v else 'nada deste arquivo'
        r += [f'movimento em {c}: a variante {k} tocava {fala(x.get(k))} e passou a tocar {fala(y.get(k))}' for k in sorted(x.keys() | y.keys()) if x.get(k) != y.get(k)]
        if A.grafo is None and tempo[0][1] != tempo[1][1]:
            r.append(f'movimento em {c}: a taxa do arquivo foi de {tempo[0][1]:g} para {tempo[1][1]:g}, e o projeto não declara o grafo')
        if tempo[0][0] != tempo[1][0]:
            r.append(f'movimento em {c}: {tempo[0][0]} quadros viraram {tempo[1][0]}')
            continue
        visto = vivo[0] | vivo[1]
        vistos += bool(vivo[0].any())
        d = np.linalg.norm(P[0] - P[1], axis=-2).max(-1) * visto
        if d.max() > MOVE:
            q, o = np.unravel_index(d.argmax(), d.shape)
            r.append(f'movimento em {c}: {nomes[o]} sai {d.max() * 100:.1f} cm no quadro {q}')
    return r, vistos


def _armas(L):
    """{'arma:OSSO': vértices} da malha inteira, com o agrupamento e os nomes de `integral_medidas._empunhadura`."""
    from .integral_medidas import ARMA, _corpo
    E, M, corpo = L.E, L.M, set(_corpo(L.E).values())
    sub, osso = (np.array([bool(re.search(ARMA, n, re.I)) for n in x.nomes]) for x in (M, E))
    dom = M.b[np.arange(len(M.p)), M.w.argmax(1)]
    v = np.unique(np.concatenate(M.F))
    v = v[(sub[M.sub[v]] | osso[dom[v]]) & (sub[M.sub[v]] | ~np.isin(dom[v], list(corpo)))]
    r = {}
    for b in np.unique(dom[v]):
        k = int(b)
        while k not in corpo and E.pai[k] >= 0 and E.pai[k] not in corpo and (osso[E.pai[k]] or not osso[k]):
            k = int(E.pai[k])
        r.setdefault(f'arma:{E.nomes[k]}', []).extend(v[dom[v] == b].tolist())
    return r


def _conta(M, F):
    """Triângulos pela posição dos três vértices, em décimos de milímetro."""
    return [tuple(sorted(map(tuple, x))) for x in (np.round(M.p[F], 4) + 0.).tolist()]


def _lados(M, F):
    """Triângulos pelo comprimento dos lados: não muda quando a peça anda ou gira."""
    p = M.p[F]
    return [tuple(x) for x in np.round(np.sort(np.linalg.norm(p - np.roll(p, 1, 1), axis=2), 1), 4).tolist()]


def _na_textura(M, F):
    """Triângulos pelo lugar na textura: não muda quando a peça é deformada. None: sem área na textura, não identifica nada."""
    u = M.uv[F]
    a, b = u[:, 1] - u[:, 0], u[:, 2] - u[:, 0]
    area = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])
    return [tuple(sorted(map(tuple, x))) if s > 1e-8 else None for x, s in zip((np.round(u, 4) + 0.).tolist(), area)]


def _tira(F, chaves, usados):
    """As linhas de F cujo triângulo não está em `usados`, um por um."""
    livre, k = Counter(usados), []
    for x in chaves:
        k.append(livre[x] <= 0)
        livre[x] -= 1
    return F[np.array(k, bool)] if len(F) else F


def _retirada(A, B):
    """O que saiu e o que é novo na malha: (triângulos da seleção, triângulos novos em B, motivo por que a seleção NÃO saiu ou '')."""
    dentro = np.zeros(len(A.M.p), bool); dentro[A.sel] = True
    T, U = np.concatenate(A.M.F), np.concatenate(B.M.F)
    k = dentro[T].all(1)
    saiu, resto = T[k], T[~k]
    novos, perdidos = _tira(U, _conta(B.M, U), _conta(A.M, resto)), _tira(resto, _conta(A.M, resto), _conta(B.M, U))
    if n := sum((Counter(_conta(A.M, saiu)) & Counter(_conta(B.M, novos))).values()):
        return saiu, novos, f'{n} triângulos dela continuam na malha, fora da seleção'
    for como, chave in (('com os mesmos lados', _lados), ('no mesmo lugar da textura', _na_textura)):       # a mesma peça, movida ou deformada
        tinha, ha = Counter(chave(A.M, saiu)), Counter(chave(B.M, novos))
        ha.subtract(chave(A.M, perdidos))                                       # o par espelhado que também foi mexido não é ela
        n = sum(min(q, max(0, ha[x])) for x, q in tinha.items() if x is not None)
        if n >= max(1, MOVIDA * len(saiu)):
            return saiu, novos, f'{n} de {len(saiu)} triângulos {como} reaparecem em outro lugar da malha: a peça foi movida, não retirada'
    return saiu, novos, ''


def _equivalente(A, B, v, novos):
    """'' ou o motivo: superfície nova que ocupa o lugar da arma `v`, ou peça solta nova, nos mesmos ossos e de tamanho parecido."""
    from .integral_medidas import _pontos
    if not len(novos):
        return ''
    F = np.concatenate(A.M.F)
    F = F[np.isin(F, v).all(1)]
    if not len(F):
        return 'arma sem triângulo inteiro na partida'
    def pontos(M, F, teto):
        i, w = _pontos(SimpleNamespace(pos=M.p), F, teto)
        return np.einsum('pik,pi->pk', M.p[i], w)
    a, b = pontos(A.M, F, 1500), pontos(B.M, novos, 8000)
    perto = np.concatenate([np.sqrt(((x[:, None] - b[None]) ** 2).sum(-1).min(1)) for x in np.array_split(a, max(1, len(a) // 128))]) <= LUGAR
    if perto.mean() >= OCUPA:
        return f'superfície nova em {perto.mean():.0%} do lugar dela'
    dono = lambda L, i: np.array(L.nomes)[L.M.b[i, L.M.w[i].argmax(1)]]
    ossos, vao = set(dono(A, np.asarray(v)).tolist()), lambda p: float(np.linalg.norm(np.ptp(p, axis=0)))
    U = np.concatenate(B.M.F)
    solda = np.unique(np.round(B.M.p, 4), axis=0, return_inverse=True)[1].ravel()
    peca = np.arange(solda.max() + 1)
    while True:                                                                 # cada peça ligada fica com o menor vértice dela
        menor, antes = peca[solda[U]].min(1), peca.copy()
        for c in range(3):
            np.minimum.at(peca, solda[U[:, c]], menor)
        peca = peca[peca]
        if (peca == antes).all():
            break
    velhas = set(peca[solda[_tira(U, _conta(B.M, U), _conta(B.M, novos))[:, 0]]].tolist())
    for q in set(peca[solda[novos[:, 0]]].tolist()) - velhas:
        i = np.unique(U[peca[solda[U[:, 0]]] == q])
        if np.isin(dono(B, i), list(ossos)).mean() > .5 and vao(B.M.p[i]) >= OCUPA * vao(A.M.p[v]):
            return f'peça solta nova presa a {", ".join(sorted(ossos))}, em {", ".join(sorted(set(B.sub(i).tolist())))}'
    return ''


def comparar(antes, agora, cfg, z):
    """-> dict(nome, estado, detalhe). `antes` e `agora` abrem o arquivo exportado de cada versão pelo caminho interno."""
    diz = lambda e, t: dict(nome=z['nome'], estado=e, detalhe=t)
    try:
        A = _Lado(antes, cfg, z)
        _exige(len(A.sel), 'seleção vazia na versão de partida')
        B = _Lado(agora, cfg, z)
        if z.get('ausente'):
            if len(B.sel):
                return diz('mudou', f'devia ter saído e ainda tem {len(B.sel)} vértices')
            saiu, novos, ficou = _retirada(A, B)
            if ficou:
                return diz('mudou', f'devia ter saído: {ficou}')
            _exige(len(saiu), 'nenhum triângulo inteiro na seleção de partida: não há como provar que saiu')
            tem, sel = _armas(B), set(A.sel.tolist())
            inteiras = {g: v for g, v in _armas(A).items() if g not in tem and sel.issuperset(v)}
            outra = {g: x for g, v in inteiras.items() if (x := _equivalente(A, B, v, novos))}
            return diz('ausente', z['ausente'] + ''.join(f'. {g} não foi dispensada: {x}' for g, x in outra.items())) | dict(
                modelo=z.get('modelo', 'principal'), pegas={g: len(v) for g, v in inteiras.items() if g not in outra}, prova=dict(triangulos_retirados=len(saiu), triangulos_novos=len(novos), equivalentes=outra))
        _exige(len(B.sel), 'seleção vazia na versão nova. Se saiu de propósito, declare `ausente` com o motivo antes de editar')
        (ida, n), (volta, m) = _malha(A, B, z['compara']), _malha(B, A, z['compara'])
        r = list(dict.fromkeys(ida + volta))
        _exige(r or not n + m, f'a seleção não é a mesma: {n} vértices saíram dela e {m} entraram, no mesmo lugar da malha')
        if 'cor' in z['compara']:
            r += _cor(A, B)
        if 'movimento' in z['compara']:
            m, vistos = _movimento(A, B, z)
            _exige(vistos or m, 'a região está encolhida em todos os clipes comparados: movimento sem evidência')
            r += m
    except Inconclusiva as x:
        return diz('inconclusiva', str(x))
    if r:
        return diz('mudou', '; '.join(r))
    clipes = z['clipes'] if 'movimento' in z['compara'] else {}
    soltos = [c for c, rel in clipes.items() if A.grafo is not None and not A.relogio(rel)]
    return diz('ok', f'{len(A.sel)} e {len(B.sel)} vértices, {", ".join(z["compara"])}, {len(clipes)} clipes' + (f'; nenhuma variante do grafo toca {", ".join(soltos)}: tempo não comparado' if soltos else ''))


# ------------------------------------------------------------------ antes de editar e depois
def preparar(proj, abre, L, clipes):
    """Confere e fecha as seleções na versão de partida: os nomes achados agora são os que valem depois. -> (lista resolvida, erros)"""
    if not isinstance(L, list) or not all(isinstance(z, dict) for z in L):
        return [], ['protege: use uma lista de regiões']
    r, erros = [], []
    for z in L:
        nome = str(z.get('nome') or '?')
        try:
            _exige(nome != '?' and nome not in {x['nome'] for x in r}, 'dê um nome único')
            _exige(set(z) <= CAMPOS, 'campo desconhecido: ' + ', '.join(sorted(set(z) - CAMPOS)))
            _exige(z.get('submeshes') or z.get('ossos'), 'diga `submeshes` ou `ossos`')
            _exige('ausente' not in z or len(str(z['ausente'] or '')) >= 30, '`ausente` pede o motivo (30 letras ou mais)')
            m = z.get('modelo', 'principal')
            _exige(m in proj.modelos(), f'modelo {m!r} não existe')
            cfg, z = proj.modelos()[m], dict(z, modelo=m)
            if z.get('ossos'):
                E = Esqueleto(abre(cfg['skl'].lower()))
                z['ossos'] = [E.nomes[i] for i in E.ids(z['ossos'])]
                _exige(z['ossos'], 'nenhum osso com esse nome')
            pedidos = z.get('clipes', clipes)
            z['clipes'] = {n: proj.anims(m)[n] for n in (proj.nome_anim(c, m) for c in pedidos)}
            z['compara'] = list(z.get('compara') or [c for c in COMPARA if c != 'movimento' or z['clipes']])
            _exige(set(z['compara']) <= set(COMPARA), 'compara: use ' + ', '.join(COMPARA))
            _exige('movimento' not in z['compara'] or z['clipes'], 'movimento sem clipe para comparar')
            A = _Lado(abre, cfg, z)
            _exige(len(A.sel), 'seleção vazia')
            if z.get('ancora'):
                _exige(z['ancora'].lower() in A.nomes, f'âncora {z["ancora"]!r} não existe')
                _exige(set(A.influencias()) - {z['ancora'].lower()}, 'a âncora é o único osso da região: ela nunca se move contra si mesma')
            x = comparar(abre, abre, cfg, {k: v for k, v in z.items() if k != 'ausente'})                  # controle: a versão contra ela mesma
            _exige(x['estado'] == 'ok', x['detalhe'])
            if 'movimento' in z['compara']:             # registro de partida; a comparação relê o grafo copiado
                z['relogio'] = {n: A.relogio(rel) for n, rel in z['clipes'].items()}
            r.append(z)
        except (ValueError, SystemExit, re.error, OSError, TypeError, AttributeError) as x:
            erros.append(f'protege {nome!r}: {x}')
    return r, erros


def congelar(proj, abre, L, pasta):
    """Copia da versão de partida só o que a comparação vai reler. -> {caminho interno: assinatura}. A pasta é a de investigação, fora do Git."""
    rels = set()
    for z in L:
        cfg = proj.modelos()[z['modelo']]
        rels.update([cfg['skl'].lower(), cfg['skn'].lower()])
        if 'cor' in z['compara']:
            rels.update(t.lower() for t in cfg['texturas'].values())
        if 'movimento' in z['compara']:
            rels.update(z['clipes'].values())
            if cfg.get('bin_anim'):
                rels.add(cfg['bin_anim'].lower())
    shutil.rmtree(pasta, ignore_errors=True)
    r = {}
    for rel in sorted(rels):
        if abre(rel).is_file():                         # textura de outra submesh pode não existir; a que faz falta já foi lida no controle
            f = pasta / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(abre(rel), f)
            r[rel] = estado.sha(f)
    return r


def conferir(proj, L, pasta):
    """A versão congelada contra a exportada agora: [dict(nome, estado, detalhe)]"""
    return [comparar(lambda rel: pasta / rel, proj.novo, proj.modelos()[z['modelo']], z) for z in L]
