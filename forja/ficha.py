"""`./f ficha NOME CLIPE`: os números do clipe da Riot que o movimento novo tem de respeitar. Não mostra pose nem rotação dela.

Tudo sai da pele visível, não do nome do osso; o que não dá para saber fica None, com o motivo em `nao_sei`. Metros, frente em -Y, esquerda
em +X. `bate`: `ponta` é o ponto que bate, no repouso; arma solta traz `mao`, quem a leva, e `peca`, o osso a prender nela."""
import re
from types import SimpleNamespace

import numpy as np

from . import formatos as fm
from .anatomia import corpo_amplo
from .base import banco, catalogo, cor, medir, ver
from .base.cor import H
from .esqueleto import Esqueleto, orto
from .estudo import arquivo_do, folhas, nome
from .projeto import curto

CASA, LONGE = 2.5, 300    # quadros em que o castFrame e o pico se confirmam; alcance (unidades do jogo) em que o ataque básico é disparo
SOLTA, GIRO = .05, 60     # até quanto a peça anda (alturas) e gira (graus) na mão que a leva; na Riot, pé e cabeça começam em .06
_n = lambda x: np.linalg.norm(x, axis=-1)


def melhor_nome(L):
    """[(nome, veio do grafo, é o próprio clipe, toca no estado comum)] de um arquivo -> índice do melhor. Ação conhecida primeiro."""
    cat = [catalogo.categoria(x[0]) for x in L]              # ataque e magia no mesmo arquivo: o ataque tem a hora do dano
    return min(range(len(L)), key=lambda i: (cat[i] == 'outro', *(not x for x in L[i][1:]), cat[i] != 'ataque', len(L[i][0]), L[i][0]))


class Modelo:
    """Um personagem aberto para medir: esqueleto, pele, grafo e feitiços."""

    def __init__(self, f, F):
        self.f, self.F, self.C, a, ch = f, F, F.grafo(), F.aspecto(), F.ch
        self.E, self.skn = Esqueleto(f.arq(a['skl'])), cor.ler_malha(f.arq(a['skn']))
        self.massa, self.parte = medir.Massa(self.E, self.skn), corpo_amplo(self.E)
        self.alt = float(np.ptp(np.percentile(self.massa.P[:, 2], (1, 99))))
        self.longe = any((x['alcance'] or 0) >= LONGE for x in banco.consultar('SELECT alcance FROM campeoes WHERE ch=?', ch))
        self.magias, self.golpes, b = [], set(), f.bin(f'data/characters/{ch}/{ch}.bin')
        for e in b[0].entradas if b else ():
            s = fm.campo(e, 'mSpell') if e.classe == H('SpellObject') else None
            if s is not None and fm.valor(s, 'castFrame'):
                self.magias.append((fm.valor(e, 'mScriptName') or '', fm.valor(s, 'mAnimationName') or '', float(fm.valor(s, 'castFrame'))))
            if e.classe == H('CharacterRecord'):
                self.golpes |= {str(x.dado).lower() for x in fm.percorrer(e) if x.hash == H('mAttackName')}

    def achar(self, rel):
        """Arquivo -> (hash por que o jogo pede o clipe, clipe, nome). O BIN guarda o caminho em texto ou só o hash dele."""
        alvo, partes = (rel.lower(), str(fm.hash_caminho(rel.lower()))), rel.split('/')
        do_arquivo = curto(partes[-1].removesuffix('.anm'), partes[-5] if len(partes) > 5 else '')
        K = [(k, x) for k in self.C for x in folhas(self.C, k) if str(arquivo_do(x)).lower() in alvo]
        L = [(n if (n := str(nome(k))) != f'{k:08x}' else do_arquivo, n != f'{k:08x}', x is self.C[k], x is self.padrao(k)) for k, x in K]
        if not L:
            raise SystemExit(f'o grafo desta skin não toca {rel}')
        return *K[i := melhor_nome(L)], L[i][0]

    def padrao(self, h, fundo=0):
        """O clipe do estado comum: condição falsa ou menor valor. A primeira folha do grafo pode ser a variante."""
        c, v = self.C.get(h), fm.valor
        if c is None or fundo > 8 or arquivo_do(c):
            return c
        pares = sorted(v(c, 'mConditionFloatPairDataList') or v(c, 'mParametricPairDataList') or [], key=lambda x: abs(v(x, 'mValue') or 0))
        for x in [v(c, 'mFalseConditionClipName'), *(v(x, 'mClipName') for x in pares)]:
            if x and (r := self.padrao(x, fundo + 1)) is not None:
                return r
        return next(iter(folhas(self.C, h)), None)

    def abrir(self, c):                                          # -> (matrizes de mundo por quadro, quadros por segundo)
        T, R, S, _, _ = fm.ler_anm(self.f.arq(arquivo_do(c)), self.E.sk)
        return self.E.fk(T, R, S), 1 / (fm.valor(c, 'mTickDuration') or 1 / 30)

    def pontos(self, c, q):
        """Até 6 pontas da pele VISÍVEL no quadro q por osso -> (vértices, osso de cada um)."""
        vis, P, dono, ve = ver._vis(self.F, c, q, set(), set()), self.massa.P, self.massa.dono, np.zeros(len(self.massa.P), bool)
        for s in self.skn['subs']:
            if vis(H(s[0])):
                ve[self.skn['idx'][s[3]:s[3] + s[4]]] = True
        G = [i for j in np.unique(dono[ve]) if len(i := np.flatnonzero(ve & (dono == j))) >= 4]
        v = np.unique([i[g(P[i, e])] for i in G for e in range(3) for g in (np.argmin, np.argmax)]).astype(int)
        return v, dono[v]


def apoios(m, W, fps, marcha):
    """{'E L_Foot': [(de, até)], 'D ...': ...} dos dois pés que o esqueleto nomeia, ou None. Na corrida lê `medir.marcha`."""
    pes = [m.parte[k] for k in ('pe_l', 'pe_r') if k in m.parte]
    solas = [m.massa.sola(m.E, i, m.alt) for i in pes]
    if len(pes) < 2 or not all(solas):
        return None
    X = np.stack([np.stack([W[:, j, :3] @ p for j, p in S], 1) for S in solas], 1) / m.alt * 100                 # (n,2,4,3), % da altura
    if marcha:
        C = {}
        medir.marcha(X, fps, contatos=C)
        pisa = np.stack([*C.values()], 1) if C else np.zeros((1, 2))
        if pisa.sum(0).min() <= .7 * pisa.sum(0).max():                 # um pé que mal pisa é leitura ruim, não é marcha
            return None
    else:
        pisa = ((X[1:, ..., 2] < 4.5) & (_n(np.diff(X, axis=0)[..., :2]) < 1.2)).any(2)
        pisa = np.r_[pisa[:1], pisa]
    nomes = [f'{"E" if m.E.bind[i, 0, 3] > 0 else "D"} {m.E.nomes[i]}' for i in pes]
    return {k: [(int(a), int(b)) for a, b in medir._trechos(pisa[:, i]) if b > a] for i, k in enumerate(nomes)}


def quem_bate(X, alt, q=None):
    """O ponto que mais avança (e desce) e acelera até o dano `q`, se já se sabe. X: (n,k,3) -> (ponto, quadro do pico) ou None."""
    n, s = len(X), np.r_[np.zeros((1, X.shape[1])), _n(np.diff(X, axis=0))]
    a, b = (1, max(2, int(n * .7))) if q is None else (max(1, int(q) - 4), min(n - 1, int(np.ceil(q)) + 2))
    J, d = X[a - 1:b + 1], np.diff(X[a - 1:b + 1], axis=0)
    vale = (np.abs(J - np.median(J, (0, 1))) < 4 * alt).all((0, 2))      # não é peça guardada
    ganho, longe = np.maximum(-d[..., 1], 0).sum(0) + .5 * np.maximum(-d[..., 2], 0).sum(0), -J[1:, :, 1].min(0)
    k = int((vale * ganho * np.maximum(longe - np.median(longe), 0) * s[a:b + 1].max(0)).argmax())
    pico = a + int(s[a:b + 1, k].argmax())
    u = X[pico, k] - X[max(0, pico - 2), k]                  # coice e recuo também são rápidos
    fraco = not vale[k] or ganho[k] < .15 * alt or s[pico, k] < 2 * np.median(s[1:, k]) or max(-u[1], -u[2]) < .3 * _n(u)
    return None if fraco else (k, pico)


def quem_leva(E, parte, W, i, alt):
    """(peça, mão) do osso solto `i` nos quadros W, ou Nones. Peça: o osso mais alto que anda na mão, porque a ponta pode deslizar no cabo.
    Um quadro em cada cinco pode fugir. A subida para no corpo; o que desce do braço não sobe, o que desce da mão não é solto."""
    sob = lambda k: {d for n, j in parte.items() if n[:-2] in k for d in E.descendentes(j)}
    peca, p = (None, None), -1 if i in sob(['mao']) else i
    while p >= 0 and not {p, *E.descendentes(p)} & set(parte.values()):
        r = {}
        for j in (parte[k] for k in ('mao_l', 'mao_r') if k in parte):
            M = np.linalg.inv(W[:, j]) @ W[:, p]
            x, R = M[:, :3, 3], orto(M[:, :3, :3])
            giro = np.degrees(np.arccos(np.clip((np.einsum('nab,mab->nm', R, R) - 1) / 2, -1, 1)))
            r[float(np.quantile(_n(x - np.median(x, 0)), .8)) / alt] = j, np.quantile(giro[np.median(giro, 1).argmin()], .8)
        if r and min(r) < SOLTA and r[min(r)][1] < GIRO:
            peca = p, r[min(r)][0]
        p = -1 if i in sob(['ombro', 'cotovelo']) else int(E.pai[p])
    return peca


def fases(x, q, pico, alt):
    """x: caminho (n,3) de quem bate -> {fase: (de, até) ou None}. Segura enquanto fica onde o golpe parou, mesmo tremendo."""
    n, s = len(x), np.r_[0, _n(np.diff(x, axis=0))]
    ini = next((t for t in range(pico - 1, 0, -1) if s[t] < .15 * s[pico]), 0)
    seg = next((t for t in range(min(max(int(round(q)), pico), n - 1) + 1, n) if s[t] < .25 * s[pico]), n)
    rec = next((t for t in range(seg, n) if _n(x[t] - x[seg]) > .1 * alt), n)
    r = dict(armar=(0, ini), bater=(ini, seg - 1), segurar=(seg, rec - 1), recolher=(rec, n - 1))
    return {k: v if v[1] > v[0] or k != 'armar' and v[1] == v[0] else None for k, v in r.items()}


def torcao(Q, P, eixo):
    """Rotações (n,3,3) de quadril e peito desde o repouso -> graus, de um extremo ao outro, que o tronco torce e dobra."""
    R, a = np.swapaxes(Q, 1, 2) @ P, eixo / max(_n(eixo), 1e-9)
    giro = np.stack([R[:, 2, 1] - R[:, 1, 2], R[:, 0, 2] - R[:, 2, 0], R[:, 1, 0] - R[:, 0, 1]], 1) @ a
    d = R @ a
    return dict(torce=float(np.degrees(np.ptp(np.unwrap(2 * np.arctan2(giro, 1 + np.trace(R, axis1=1, axis2=2)))))),
                dobra=float(np.degrees(np.arccos(np.clip(d @ d.T, -1, 1).min()))))


def hora(magias, golpes, nomes, golpe, n):
    """A hora do dano no BIN -> (quadro, fonte) ou (None, motivo). `nomes`: hashes por que o jogo pede este clipe.
    O castFrame conta quadros do clipe, seja qual for o ritmo dele: é assim que cai no pico de quem bate em 60/s e em 40/s."""
    L = []
    for s, a, q in magias:
        basico = s.lower() in golpes or bool(re.search(r'(basic|crit)attack\d*$', s.lower()))
        alvo = a or (('crit' if 'crit' in s.lower() else 'attack' + (re.search(r'\d*$', s)[0] or '1')) if basico else '')
        if alvo and H(alvo) in nomes and q < n and basico >= golpe:
            L.append((round(q, 1), s))
    if not L:
        return None, 'nenhum feitiço do BIN cita este clipe'
    qs, quem = [q for q, _ in L], '/'.join(dict.fromkeys(s for _, s in L))[:46]
    if max(qs) - min(qs) > 2:
        return None, f'feitiços que citam o clipe discordam (q{min(qs)} a q{max(qs)}): {quem}'
    return float(np.median(qs)), f'castFrame de {quem}'


def _pontas(m, h, c, W):
    """A pose mais perto de cada ponta, entre parados e ataques, e o clipe que continua este. No empate, o parado."""
    pele, E, S, segue = np.flatnonzero(m.massa.m > .002), [], [], None
    pos = lambda M: M[pele, :3, 3] - M[pele, :3, 3].mean(0) * [1, 1, 0]
    dif = lambda A, B: float(_n(pos(A) - pos(B)).mean())
    for k in m.C:
        nk, x = str(nome(k)), m.padrao(k)
        cat = catalogo.categoria(nk)
        if cat not in ('parado', 'ataque') or re.search(r'_to_|in$', nk, re.I) or x is None or arquivo_do(x) == arquivo_do(c):
            continue
        try:
            w = m.abrir(x)[0]
        except (SystemExit, KeyError, ValueError, OSError):                          # aditivo, ou arquivo de outro WAD
            continue
        fim = cat == 'ataque'
        E.append((dif(W[0], w[-fim]), fim, f'{"fim" if fim else "começo"} de {nk}'))
        S.append((dif(W[-1], w[0]), fim, f'começo de {nk}'))
        if nk.lower().startswith(f'{nome(h)}_'.lower()) and S[-1][0] < .02 * m.alt:
            segue = nk, w
    r = [min(L, key=lambda x: (max(x[0], .01), x[1]), default=None) for L in (E, S)]
    return [x and dict(pose=x[2], distancia=x[0]) for x in r] + [segue]


def medir_clipe(m, rel):
    """A ficha de um clipe de um `Modelo` aberto."""
    h, c, nm = m.achar(rel)
    (W, fps), cat, S = m.abrir(c), catalogo.categoria(nm), {}
    N, golpe, marcha = len(W), cat in ('ataque', 'critico'), cat in ('corre', 'corre_rapido', 'anda')
    r = dict(clipe=nm, categoria=cat, n=N, fps=fps, dano=None, dano_fonte=None, dano_confianca=None, fases=None, bate=None,
             torcao=None, segue=None, nao_sei=S, apoios=apoios(m, W, fps, marcha))
    r['entra'], r['sai'], segue = _pontas(m, h, c, W)
    if golpe or cat == 'magia':
        q, fonte = hora(m.magias, m.golpes, {h} | {k for k in m.C if any(arquivo_do(x) == arquivo_do(c) for x in folhas(m.C, k))}, golpe, N)
        r['segue'] = segue[0] if segue and q is not None and q >= N - 2 else None    # golpe partido em dois arquivos
        v, o = m.pontos(c, int(q if q is not None else min(8, N - 1)))
        V = np.concatenate([W, segue[1][1:]]) if r['segue'] else W
        X = m.massa.pele(m.E, V, v)
        b = None if golpe and m.longe else quem_bate(X, m.alt, q)
        if q is None and golpe and b:
            q, fonte, r['dano_confianca'] = float(b[1]), 'estimado pelo pico de velocidade de quem bate', 'baixa'
        elif q is not None:
            r['dano_confianca'] = 'alta' if golpe and (m.longe or b and abs(b[1] - q) <= CASA) else 'média'
        r['dano'], r['dano_fonte'] = q, fonte if q is not None else None
        S['dano'], S['bate'] = fonte, 'é disparo' if golpe and m.longe else 'nada avança com nitidez'
        if b:
            x, pico = X[:, b[0]], b[1]
            a, z = sorted((pico, pico if q is None else int(q)))
            t = max(0, a - 1) + int(x[max(0, a - 1):z + 3, 1].argmin())                        # onde chega mais longe em volta do dano
            peca, mao = (None if k is None else m.E.nomes[k] for k in quem_leva(m.E, m.parte, V[max(0, z - 4):z + 6], int(o[b[0]]), m.alt))
            r['bate'] = dict(osso=m.E.nomes[o[b[0]]], ponta=m.massa.P[v[b[0]]].round(4).tolist(), mao=mao, peca=peca,
                             alcance=float(-x[t, 1]), altura=float(x[t, 2]), lado=float(x[t, 0]),
                             quadro=t, pico=pico, direcao=((d := x[pico] - x[max(0, pico - 2)]) / max(_n(d), 1e-9)).round(3).tolist())
            r['fases'] = fases(x, pico if q is None else q, pico, m.alt)
    a, b = (m.parte.get(k) for k in ('quadril', 'peito'))
    Q = m.massa.centro(W) if a is None else W[:, a, :3, 3]
    r.update(quadril_percurso=float(_n(np.diff(Q, axis=0)).sum()), quadril_trajeto=(Q - Q[0]).round(4).tolist())
    if a is not None and b is not None and a != b:
        r['torcao'] = torcao(*(orto((W[:, i] @ m.E.inv[i])[:, :3, :3]) for i in (a, b)), m.E.bind[b, :3, 3] - m.E.bind[a, :3, 3])
    return r


def ficha(proj, clipe, modelo='principal'):
    """A ficha do clipe ORIGINAL do projeto. `clipe`: o que `proj.nome_anim` aceita. Precisa do jogo instalado."""
    b = proj.rel(modelo, 'bin')
    f = cor.DoProjeto(SimpleNamespace(wad=proj.wad, original=proj.original, pacote=proj.original))
    F = cor.Ficha(f, b.split('/')[2], int(re.sub(r'\D', '', b.rsplit('/', 1)[-1]) or 0), b)
    return medir_clipe(Modelo(f, F), proj.anims(modelo)[proj.nome_anim(clipe, modelo)])


def dizer(r):
    """Até 15 linhas para quem vai animar."""
    N, f, S, cm = r['n'], r['fps'], r['nao_sei'], lambda x: f'{abs(x) * 100:.0f} cm'
    L, magia = [f'{r["clipe"]} ({r["categoria"]}): {N} quadros a {f:.0f}/s, {(N - 1) / f:.2f} s'], r['categoria'] == 'magia'
    if magia or r['categoria'] in ('ataque', 'critico'):
        que = 'conjuração (não prova a hora do dano)' if magia else 'dano'
        L.append(f'{que}: não sei, {S["dano"]}' if r['dano'] is None else
                 f'{que}: q{r["dano"]:.1f} ({r["dano"] / f:.2f} s), confiança {r["dano_confianca"]}, {r["dano_fonte"]}')
        if r['segue']:
            L.append(f'a batida sai em {r["segue"]}, que começa nesta pose: anime os dois juntos; o que passa do q{N - 1} é dele')
        if b := r['bate']:
            nomes = ('direita', 'esquerda'), ('frente', 'trás'), ('baixo', 'cima')
            rumo = ' e '.join(n[int(v > 0)] for v, n in zip(b['direcao'], nomes) if abs(v) > .4)
            L.append(f'{"quem mais avança, sem prova de que bate" if magia else "quem bate"}: {b["osso"]}, pico no q{b["pico"]}, {rumo}'
                     + (f'; {b["peca"]} é peça solta, quem a leva é {b["mao"]}' if b['mao'] else ''))
            L.append(f'chega a {b["alcance"]:.2f} m à frente, {b["altura"]:.2f} de altura, {abs(b["lado"]):.2f} para a '
                     f'{"esquerda" if b["lado"] > 0 else "direita"} (q{b["quadro"]})')
            L.append('fases: ' + ', '.join(f'{k} q{v[0]}-{v[1]}' if v else f'{k} não há' for k, v in r['fases'].items()))
        else:
            L.append(f'quem bate e fases: não sei, {S["bate"]}')
    diz = lambda T: ' '.join(f'q{a}-{b}' for a, b in T[:6]) + (f' e mais {len(T) - 6}' if len(T) > 6 else '') if T else 'não apoia'
    L.append('apoio: ' + ('; '.join(f'{k} {diz(T)}' for k, T in r['apoios'].items()) if r['apoios'] else 'não sei'))
    Q, t = np.array(r['quadril_trajeto']), r['torcao']
    L.append(f'quadril: anda {cm(r["quadril_percurso"])} ao todo; até {cm(Q[:, 1].min())} à frente (q{Q[:, 1].argmin()}), '
             f'{cm(Q[:, 1].max())} atrás, {cm(Q[:, 2].min())} abaixo e {cm(Q[:, 2].max())} acima de onde começa')
    L.append('tronco: ' + (f'torce {t["torce"]:.0f}° e dobra {t["dobra"]:.0f}° contra o quadril, no clipe todo' if t else 'não sei'))
    return L + [f'{k} a {cm(r[k]["distancia"])} por osso do {r[k]["pose"]}' for k in ('entra', 'sai') if r[k]]


def comando(proj, a):
    """./f ficha NOME CLIPE [CLIPE ...]"""
    print('\n\n'.join('\n'.join(dizer(ficha(proj, c, a.modelo))) for c in a.clipes))
