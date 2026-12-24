"""Raio-X comparado: o modelo da Riot contra o nosso, da malha ao grafo. Responde ANTES de animar: o que o original tem para se mexer bem que o nosso não tem?

Ossos e cadeias, malha e topologia, proporções, pesos, graus de liberdade usados nos clipes, mecanismos do jogo (física, máscaras, eventos, misturas).
Tudo é contado nos arquivos; nada é opinião. `riscos` só aponta diferença que muda o movimento, com o número dos dois lados.
"""
import json
from collections import Counter
import numpy as np
from . import arcos, formatos as fm
from .esqueleto import Esqueleto, orto, quat
from .malha import Malha, componentes

EIXO = 3.                # graus: menos que isto o osso não usa o eixo
JUNTAS = dict(joelho=('coxa', 'joelho', 'pe'), cotovelo=('ombro', 'cotovelo', 'mao'), tornozelo=('joelho', 'pe', 'dedo'))


def versoes(proj, modelo='principal'):
    """{rótulo: abre(rel) -> caminho}. `recebida` só existe quando a skin partiu de um pacote pronto (trabalho/base)."""
    base = proj.trabalho / 'base'
    r = {'riot': proj.orig}
    if (base / proj.rel(modelo, 'skn')).exists():
        r['recebida'] = lambda rel: base / rel.lower() if (base / rel.lower()).exists() else proj.orig(rel)
    r['nova'] = proj.novo
    return r


# ------------------------------------------------------------------ ossos
def ossos(E):
    n = len(E)
    filhos = [[j for j in range(n) if E.pai[j] == i] for i in range(n)]
    fundo = np.zeros(n, int)
    for i in E.ordem:
        fundo[i] = fundo[E.pai[i]] + 1 if E.pai[i] >= 0 else 0
    cadeias = []
    for i in range(n):                                                     # começa onde o pai se ramifica (ou na raiz) e segue enquanto há um filho só
        p = E.pai[i]
        if p >= 0 and len(filhos[p]) == 1:
            continue
        c = [i]
        while len(filhos[c[-1]]) == 1:
            c.append(filhos[c[-1]][0])
        if len(c) >= 3:
            cadeias.append([E.nomes[k] for k in c])
    return dict(ossos=n, juntas=int(sum(p >= 0 for p in E.pai)), raizes=int((E.pai < 0).sum()), pontas=sum(not f for f in filhos), ramificacoes=sum(len(f) > 1 for f in filhos),
                profundidade=int(fundo.max()), influencias=len(E.infl), cadeias=len(cadeias), lista_cadeias=cadeias)


def hierarquia(A, B):
    """O que mudou de A para B: ossos a mais, a menos, com outro pai, com repouso em outro lugar ou eixo em outra direção."""
    a, b = {n.lower(): i for i, n in enumerate(A.nomes)}, {n.lower(): i for i, n in enumerate(B.nomes)}
    juntos = [n for n in a if n in b]
    pai = lambda E, i: E.nomes[E.pai[i]].lower() if E.pai[i] >= 0 else None
    ia, ib = [a[n] for n in juntos], [b[n] for n in juntos]
    anda = np.linalg.norm(A.bind[ia, :3, 3] - B.bind[ib, :3, 3], axis=1) * 100
    R = np.swapaxes(orto(A.bind[ia]), 1, 2) @ orto(B.bind[ib])
    gira = np.degrees(np.arccos(np.clip((np.trace(R, axis1=1, axis2=2) - 1) / 2, -1, 1)))
    return dict(a_mais=[B.nomes[b[n]] for n in b if n not in a], a_menos=[A.nomes[a[n]] for n in a if n not in b],
                outro_pai=[B.nomes[b[n]] for n in juntos if pai(A, a[n]) != pai(B, b[n])],
                repouso_mudou={B.nomes[i]: round(float(d), 1) for i, d in zip(ib, anda) if d > .5}, eixo_mudou={B.nomes[i]: round(float(g), 1) for i, g in zip(ib, gira) if g > 2})


def proporcoes(E):
    o = arcos.achar(E)
    if o is None:
        return {}
    p = lambda k: E.bind[o[k], :3, 3]
    d = lambda a, b: float(np.linalg.norm(p(a) - p(b)) * 100)
    alt = float(p('cabeca')[2] * 100)
    r = dict(altura_da_cabeca=alt, tronco=d('quadril', 'pescoco'), ombros=d('ombro_l', 'ombro_r'), quadris=d('coxa_l', 'coxa_r'))
    for l in 'lr':
        r.update({f'braco_{l}': d(f'ombro_{l}', f'cotovelo_{l}'), f'antebraco_{l}': d(f'cotovelo_{l}', f'mao_{l}'), f'coxa_{l}': d(f'coxa_{l}', f'joelho_{l}'), f'canela_{l}': d(f'joelho_{l}', f'pe_{l}')})
    r['perna_por_altura'] = (r['coxa_l'] + r['canela_l']) / alt
    r['braco_por_altura'] = (r['braco_l'] + r['antebraco_l']) / alt
    return {k: round(v, 3) for k, v in r.items()}


# ------------------------------------------------------------------ malha
def _arestas(f):
    e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
    return np.unique(e, axis=0, return_counts=True)


def malha(M):
    """Por submesh e no total. Vértice soldado = mesma posição; o arquivo repete o vértice onde a UV ou a normal quebra."""
    def uma(f):
        if not len(f):
            return dict(vertices=0, soldados=0, arestas=0, triangulos=0, pecas=0, borda=0, nao_variedade=0, degenerados=0, euler=0, aresta_mediana_cm=0.)
        us = np.unique(f)
        g = np.full(len(M.p), -1)
        q, inv = np.unique(np.round(M.p[us], 4), axis=0, return_inverse=True)
        g[us] = inv.ravel()
        F = g[f]
        bons = (F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 2] != F[:, 0])
        a, n = _arestas(F[bons])
        rot = componentes(q, F[bons]) if bons.any() else np.zeros(0)
        return dict(vertices=len(us), soldados=len(q), arestas=len(a), triangulos=len(f), pecas=len(np.unique(rot[np.unique(F[bons])])) if bons.any() else 0, borda=int((n == 1).sum()),
                    nao_variedade=int((n > 2).sum()), degenerados=int((~bons).sum()), euler=int(len(q) - len(a) + bons.sum()),
                    aresta_mediana_cm=round(float(np.median(np.linalg.norm(q[a[:, 0]] - q[a[:, 1]], axis=1)) * 100), 2) if len(a) else 0.)
    return dict(total=uma(np.concatenate(M.F)), submeshes={n: uma(f) for n, f in zip(M.nomes, M.F)})


def pesos(M, E, so=None):
    """Distribuição dos pesos. `salto` = quanto o peso muda entre dois vértices ligados: 0 igual, 1 troca total de osso (dobra em degrau ou rasga)."""
    us = np.unique(np.concatenate([f for n, f in zip(M.nomes, M.F) if so is None or n in so]))
    b, w = M.b[us], M.w[us]
    D = np.zeros((len(us), len(E)), np.float32)
    np.add.at(D, (np.repeat(np.arange(len(us)), b.shape[1]), b.ravel()), w.ravel())
    soma = D.sum(1)
    onde = np.full(len(M.p), -1); onde[us] = np.arange(len(us))
    a, _ = _arestas(np.concatenate([onde[f] for n, f in zip(M.nomes, M.F) if so is None or n in so]))
    salto = np.abs(D[a[:, 0]] - D[a[:, 1]]).sum(1) / 2
    n = (D > .01).sum(1)
    o, trans = arcos.achar(E), {}
    if o:
        for j, (_, meio, _) in JUNTAS.items():                             # vértices que dividem peso entre o osso da junta e o de cima: é o que dobra liso
            for l in 'lr':
                i = o.get(f'{meio}_{l}')
                if i is not None:
                    p = E.pai[i]
                    while p >= 0 and not D[:, p].any():                    # pula osso auxiliar sem peso
                        p = E.pai[p]
                    acima = D[:, p]
                    trans[f'{j}_{l}'] = int(((D[:, i] > .1) & (acima > .1)).sum())
    return dict(por_vertice={str(k): int(v) for k, v in sorted(Counter(n.tolist()).items())}, media=round(float(n.mean()), 2), soma_errada=int((abs(soma - 1) > .02).sum()), ossos_com_peso=int((D.sum(0) > 0).sum()),
                ossos_sem_peso=[E.nomes[i] for i in np.flatnonzero(D.sum(0) == 0)], salto_p95=round(float(np.percentile(salto, 95)), 3), saltos_fortes=round(float((salto > .6).mean() * 100), 2), transicao=trans)


# ------------------------------------------------------------------ graus de liberdade
def _log(q):
    """Quaternion xyzw -> vetor de rotação em graus, no menor sentido."""
    q = q * np.where(q[..., 3:] < 0, -1, 1)
    s = np.linalg.norm(q[..., :3], axis=-1, keepdims=True)
    return np.degrees(q[..., :3] / np.maximum(s, 1e-9) * 2 * np.arctan2(s, q[..., 3:]))


def _vezes_inversa(a, b):
    """a^-1 * b para quaternions xyzw."""
    v, w, u, z = -a[..., :3], a[..., 3:], b[..., :3], b[..., 3:]
    return np.concatenate([w * u + z * v + np.cross(v, u), w * z - (v * u).sum(-1, keepdims=True)], -1)


def liberdade(E, anims, maximo=60):
    """Quantos eixos cada osso USA de verdade, somando os clipes dados: {osso: {gira: [3 graus], eixos, desloca_cm, escala}}.

    Rotação local, em volta da pose do meio de cada clipe; os três eixos são os principais do próprio osso (dobradiça = 1, bola = 3)."""
    X, T_, S_ = [], [], []
    for arq in anims:
        T, R, S = fm.ler_anm(arq, E.sk)[:3]
        k = np.unique(np.linspace(0, len(T) - 1, min(len(T), maximo)).astype(int))
        T, R, S = T[k], np.asarray(R, float)[k], S[k]
        X.append(_log(_vezes_inversa(np.broadcast_to(R[len(R) // 2], R.shape), R)))
        T_.append(np.ptp(T, axis=0)); S_.append(np.ptp(S, axis=0))
    if not X:
        return {}
    X = np.concatenate(X)
    r = {}
    for i, n in enumerate(E.nomes):
        x = X[:, i] - X[:, i].mean(0)
        _, _, V = np.linalg.svd(x[:: max(1, len(x) // 1500)], full_matrices=False)
        g = np.percentile(x @ V.T, 98, axis=0) - np.percentile(x @ V.T, 2, axis=0)
        r[n] = dict(gira=[round(float(v), 1) for v in g], eixos=int((g > EIXO).sum()), desloca_cm=round(float(np.percentile([np.linalg.norm(t[i]) for t in T_], 90)), 1),
                    escala=round(float(np.percentile([s[i].max() for s in S_], 90)), 3))
    return r


# ------------------------------------------------------------------ mecanismos do jogo
def mecanismos(proj, abre, modelo):
    from .inspecao import nomes_bin
    r = {}
    bs, ba = fm.ler_bin(abre(proj.rel(modelo, 'bin'))), fm.ler_bin(abre(proj.rel(modelo, 'bin_anim')))
    mods = [x for e in bs.entradas for f in fm.percorrer(e) if f.hash == fm.H('rigPoseModifierData') for x in f.dado or []]
    clipes, eventos = [], []
    for e in ba.entradas:
        for _, c in fm.valor(e, 'mClipDataMap', []) or []:
            clipes.append(c)
            eventos += [ev for _, ev in fm.valor(c, 'mEventDataMap', []) or []]
    dic = nomes_bin(*{x.classe for x in [*mods, *clipes, *eventos]})
    conta = lambda L: {str(dic.get(k, f'{k:08x}')): v for k, v in Counter(x.classe for x in L).most_common()}
    tam = lambda nome: sum(len(fm.valor(e, nome, []) or []) for e in ba.entradas)
    r['fisica_do_osso'], r['clipes'], r['eventos'] = conta(mods), conta(clipes), conta(eventos)
    r['mascaras'], r['trilhas'], r['misturas'], r['grupos_de_sincronia'] = tam('mMaskDataMap'), tam('mTrackDataMap'), tam('mBlendDataTable'), tam('mSyncGroupDataMap')
    return r


# ------------------------------------------------------------------ tudo
def medir(proj, modelo='principal', clipes=None):
    A = proj.anims(modelo)
    rel = [A[proj.nome_anim(c, modelo)] for c in clipes] if clipes else list(A.values())
    r = {'modelo': modelo, 'clipes': len(rel), 'versoes': {}}
    Es = {}
    for v, abre in versoes(proj, modelo).items():
        E = Es[v] = Esqueleto(abre(proj.rel(modelo, 'skl')))
        M = Malha(abre(proj.rel(modelo, 'skn')), E)
        fora = set(proj.modelos()[modelo].get('ocultar', []))
        r['versoes'][v] = dict(esqueleto=ossos(E), proporcoes=proporcoes(E), malha=malha(M), pesos=pesos(M, E, [n for n in M.nomes if n not in fora] or None),
                               liberdade=liberdade(E, [abre(x) for x in rel]), mecanismos=mecanismos(proj, abre, modelo))
    r['mudou'] = {v: hierarquia(Es['riot'], E) for v, E in Es.items() if v != 'riot'}
    r['riscos'] = riscos(r)
    return r


def riscos(r, de='riot', para='nova'):
    """Só o que muda o movimento. Cada um: o que é, os dois números e o que se vê no jogo."""
    a, b, h, L = r['versoes'][de], r['versoes'][para], r['mudou'][para], []
    def risco(id, titulo, orig, nosso, efeito, grave=False):
        L.append(dict(id=id, titulo=titulo, original=orig, nosso=nosso, efeito=efeito, grave=grave))
    if h['a_menos']:
        risco('osso_sumiu', 'ossos do original que não existem', 0, h['a_menos'], 'clipe, evento ou efeito preso a eles perde o lugar', True)
    if h['outro_pai']:
        risco('outro_pai', 'ossos pendurados em outro pai', 0, h['outro_pai'], 'o movimento herdado muda em todos os clipes', True)
    if h['eixo_mudou']:
        risco('eixo', 'eixo de repouso girado (graus)', 0, h['eixo_mudou'], 'o mesmo clipe da Riot dobra a junta para outro lado')
    for k, x in a['proporcoes'].items():
        y = b['proporcoes'].get(k)
        if y and x and abs(y / x - 1) > .08:
            risco(f'proporcao_{k}', f'{k.replace("_", " ")} mudou {100 * (y / x - 1):+.0f}%', x, y, 'passada, alcance e apoio do pé não casam com o clipe original')
    for k, x in a['pesos']['transicao'].items():
        y, dens = b['pesos']['transicao'].get(k, 0), b['malha']['total']['vertices'] / max(1, a['malha']['total']['vertices'])
        if x and y < x * min(1, dens) * .6:
            risco(f'dobra_{k}', f'poucos vértices dobram no {k.replace("_", " ")}', x, y, 'a junta dobra em quina ou murcha por dentro')
    for k, t, lim, efeito in (('saltos_fortes', 'arestas em que o peso troca de osso de uma vez (%)', 1.5, 'degrau ou rasgo quando a junta gira'), ('soma_errada', 'vértices cujo peso não soma 1', 0, 'vértice que foge da malha')):
        if b['pesos'][k] > max(lim, a['pesos'][k] * 1.5):
            risco(k, t, a['pesos'][k], b['pesos'][k], efeito, k == 'soma_errada')
    if b['malha']['total']['nao_variedade'] > a['malha']['total']['nao_variedade'] * 1.5 + 20:
        risco('nao_variedade', 'arestas com mais de dois triângulos', a['malha']['total']['nao_variedade'], b['malha']['total']['nao_variedade'], 'sombra e contorno piscam; simplificar e soldar falham')
    fa, fb = a['liberdade'], {k.lower(): v for k, v in b['liberdade'].items()}
    perdeu, tremeu = {}, {}
    for n, x in fa.items():
        y = fb.get(n.lower())
        if y and x['eixos'] > y['eixos'] and sum(x['gira']) > 15 and sum(y['gira']) < .6 * sum(x['gira']):
            perdeu[n] = [x['gira'], y['gira']]
        if y and x['escala'] > .05 and y['escala'] < .3 * x['escala']:
            tremeu[n] = [x['escala'], y['escala']]
    if perdeu:
        risco('eixos_parados', 'ossos que usam menos eixos que no original (graus por eixo: original, nosso)', len(perdeu), dict(sorted(perdeu.items(), key=lambda k: sum(k[1][1]) - sum(k[1][0]))[:20]), 'a junta só vai e volta: falta rolagem, torção ou contra-giro')
    if tremeu:
        risco('sem_escala', 'ossos que esticam e achatam no original e aqui não', len(tremeu), dict(list(tremeu.items())[:20]), 'falta squash and stretch onde a Riot usa')
    ma, mb = a['mecanismos'], b['mecanismos']
    for g, efeito in (('fisica_do_osso', 'sem movimento secundário ao vivo nas viradas'), ('eventos', 'efeito, som, trava de junta ou máscara que o clipe original dispara e o nosso não'), ('clipes', 'troca ou mistura de clipes do original que não acontece')):
        falta = {k: [v, mb[g].get(k, 0)] for k, v in ma[g].items() if mb[g].get(k, 0) < v}
        if falta:
            risco(f'sem_{g}', f'{g.replace("_", " ")} a menos que no original', {k: v[0] for k, v in falta.items()}, {k: v[1] for k, v in falta.items()}, efeito)
    return sorted(L, key=lambda x: not x['grave'])


def plano(d, pre=''):
    """Números do raio-X num dicionário raso, para tabela e para os critérios do portão."""
    r = {}
    for k, v in d.items():
        if isinstance(v, dict):
            r.update(plano(v, f'{pre}{k}.'))
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            r[pre + k] = v
    return r


def escrever(r):
    V = r['versoes']; nomes = list(V)
    linha = lambda t, f: f'| {t} | ' + ' | '.join(str(f(V[v])) for v in nomes) + ' |'
    s = [f'# Raio-X: {r["modelo"]}, {r["clipes"]} clipes', '', '| | ' + ' | '.join(nomes) + ' |', '|---' * (len(nomes) + 1) + '|']
    for k in ('ossos', 'juntas', 'cadeias', 'pontas', 'ramificacoes', 'profundidade', 'influencias'):
        s.append(linha(k, lambda x: x['esqueleto'][k]))
    for k in ('vertices', 'soldados', 'arestas', 'triangulos', 'pecas', 'borda', 'nao_variedade', 'degenerados', 'euler', 'aresta_mediana_cm'):
        s.append(linha(k.replace('_', ' '), lambda x: x['malha']['total'][k]))
    for k in ('media', 'ossos_com_peso', 'soma_errada', 'salto_p95', 'saltos_fortes'):
        s.append(linha('pesos: ' + k.replace('_', ' '), lambda x: x['pesos'][k]))
    for k in V['riot']['pesos']['transicao']:
        s.append(linha('vértices que dobram: ' + k.replace('_', ' '), lambda x: x['pesos']['transicao'].get(k, '')))
    s.append(linha('eixos de rotação em uso', lambda x: sum(o['eixos'] for o in x['liberdade'].values())))
    s.append(linha('ossos que se deslocam (> 1 cm)', lambda x: sum(o['desloca_cm'] > 1 for o in x['liberdade'].values())))
    s.append(linha('ossos que mudam de tamanho (> 5%)', lambda x: sum(o['escala'] > .05 for o in x['liberdade'].values())))
    for k in V['riot']['proporcoes']:
        s.append(linha(k.replace('_', ' '), lambda x: x['proporcoes'].get(k, '')))
    for g in ('mascaras', 'trilhas', 'misturas', 'grupos_de_sincronia'):
        s.append(linha(g.replace('_', ' '), lambda x: x['mecanismos'][g]))
    for g in ('fisica_do_osso', 'clipes', 'eventos'):
        for k in sorted({k for v in nomes for k in V[v]['mecanismos'][g]}):
            s.append(linha(f'{g.replace("_", " ")}: {k}', lambda x: x['mecanismos'][g].get(k, 0)))
    s += ['', '## Hierarquia, contra o original']
    for v, h in r['mudou'].items():
        s += [f'- **{v}**: {len(h["a_mais"])} ossos a mais, {len(h["a_menos"])} a menos, {len(h["outro_pai"])} com outro pai, {len(h["repouso_mudou"])} com repouso deslocado, {len(h["eixo_mudou"])} com eixo girado']
    s += ['', '## Diferenças que podem estragar o movimento']
    s += [f'- {"**GRAVE** " if x["grave"] else ""}`{x["id"]}` {x["titulo"]}: original {json.dumps(x["original"], ensure_ascii=False)}, nosso {json.dumps(x["nosso"], ensure_ascii=False)}. {x["efeito"]}.' for x in r['riscos']] or ['- nenhuma']
    return '\n'.join(s) + '\n'


def comando(proj, a):
    """./f estrutura NOME: grava trabalho/estrutura/<modelo>.{json,md} e imprime a tabela."""
    from . import estado
    r = medir(proj, a.modelo, a.clipes or None)
    r['marca'] = estado._pacote(proj.pasta)
    d = proj.trabalho / 'estrutura'; d.mkdir(parents=True, exist_ok=True)
    (d / f'{a.modelo}.json').write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding='utf8')
    t = escrever(r)
    (d / f'{a.modelo}.md').write_text(t, encoding='utf8')
    print(t + f'\ngravado em {d / a.modelo}.md e .json')
    if a.exigir and any(x['grave'] for x in r['riscos']):
        raise SystemExit('há diferença GRAVE na estrutura')
