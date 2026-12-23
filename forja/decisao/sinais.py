"""Sinais no tempo: QUANDO, ONDE e PARA QUE LADO cada parte do corpo se move, um valor por quadro.

As médias de `forja/base/medir.py` dizem quanto; dois clipes com a mesma média podem ser opostos. Aqui fica o movimento inteiro, em 28 canais que não dependem do tamanho nem do esqueleto:
  bacia: giros no mundo (graus) e posição (% da altura) | coluna: peito contra bacia | cabeca: cabeça contra peito
  braço: mão contra o ombro, no referencial do peito (1 = um braço esticado) e dobra do cotovelo | perna: tornozelo contra a coxa, no referencial da bacia, e dobra do joelho
Giros: inclina + = para a frente; tomba + = para a esquerda dele; gira + = para a esquerda dele. `fora` + = para longe do corpo, dos dois lados.

Guardados em `base/dados/curvas.sqlite` na taxa do arquivo, sem reamostrar nem arredondar além de float32: `./f base curvas`.
"""
import json
import os
import re
import sqlite3
import time
from functools import lru_cache
import numpy as np
from ..base import BASE, banco, medir
from ..esqueleto import orto

ARQ = BASE / 'dados/curvas.sqlite'
VERSAO = 3
LADOS = (('E', '_l', 1), ('D', '_r', -1))
CANAIS = [f'quadril_{k}' for k in ('inclina', 'tomba', 'gira', 'lado', 'frente', 'alto')] + [f'{p}_{k}' for p in ('coluna', 'cabeca') for k in ('inclina', 'tomba', 'gira')] \
    + [f'braco{l}_{k}' for l in 'ED' for k in ('frente', 'fora', 'alto', 'cotovelo')] + [f'perna{l}_{k}' for l in 'ED' for k in ('frente', 'fora', 'alto', 'joelho')]
IDX = {c: i for i, c in enumerate(CANAIS)}
REGIOES = dict(quadril=CANAIS[:6], coluna=CANAIS[6:9], cabeca=CANAIS[9:12], bracoE=CANAIS[12:16], bracoD=CANAIS[16:20], pernaE=CANAIS[20:24], pernaD=CANAIS[24:28])
REGIOES |= dict(bracos=REGIOES['bracoE'] + REGIOES['bracoD'], pernas=REGIOES['pernaE'] + REGIOES['pernaD'], tronco=REGIOES['quadril'][:3] + REGIOES['coluna'], corpo=CANAIS)
ESPELHO = [IDX[c.replace('E_', '#').replace('D_', 'E_').replace('#', 'D_')] for c in CANAIS]
SINAL = np.array([-1. if c.endswith(('_tomba', '_gira', '_lado')) else 1. for c in CANAIS])
# quanto vale "a mesma diferença" em cada canal: 1 % da altura, 1 grau e 1 % do membro não são a mesma coisa
UNIDADE = {c: '% da altura' if c in CANAIS[3:6] else 'membros' if c.endswith(('_frente', '_fora', '_alto')) else 'graus' for c in CANAIS}


def medir_sinais(E, W, C, alt):
    """W (n, J, 4, 4) global em metros -> (n, 28) float; canal sem osso fica NaN"""
    n = len(W)
    Y = np.full((n, len(CANAIS)), np.nan)
    P = W[..., :3, 3]
    G = {k: orto(W[:, C[k], :3, :3] @ E.bind[C[k], :3, :3].T) for k in ('quadril', 'peito', 'cabeca') if k in C}
    if 'quadril' in G:
        q = P[:, C['quadril']] / alt * 100
        Y[:, :6] = np.c_[medir._angs(G['quadril']), q[:, 0], -q[:, 1], q[:, 2]]
    for a, b, i in (('quadril', 'peito', 6), ('peito', 'cabeca', 9)):
        if a in G and b in G and C[a] != C[b]:
            Y[:, i:i + 3] = medir._angs(np.swapaxes(G[a], -1, -2) @ G[b])
    for (l, s, x), base in zip(LADOS, (0, 4)):
        for (a, b, c), R, i in ((('ombro', 'cotovelo', 'mao'), G.get('peito'), 12), (('coxa', 'joelho', 'pe'), G.get('quadril'), 20)):
            if c + s not in C or R is None:
                continue
            c_, b_ = C[c + s], C.get(b + s)
            a_ = C.get(a + s, int(E.pai[b_]) if b_ is not None and E.pai[b_] >= 0 else None)
            if a_ is None or b_ is None or len({a_, b_, c_}) < 3:
                continue
            comp = np.linalg.norm(E.bind[b_, :3, 3] - E.bind[a_, :3, 3]) + np.linalg.norm(E.bind[c_, :3, 3] - E.bind[b_, :3, 3])
            v = np.einsum('nji,nj->ni', R, P[:, c_] - P[:, a_]) / max(comp, 1e-6)
            u, z = P[:, b_] - P[:, a_], P[:, c_] - P[:, b_]
            d = np.degrees(np.arccos(np.clip((u * z).sum(1) / np.maximum(np.linalg.norm(u, axis=1) * np.linalg.norm(z, axis=1), 1e-9), -1, 1)))
            Y[:, i + base:i + base + 4] = np.c_[-v[:, 1], x * v[:, 0], v[:, 2], d]
    return Y


# ------------------------------------------------------------------ do sinal ao resumo temporal
SETE = ('quadril', 'coluna', 'cabeca', 'bracoE', 'bracoD', 'pernaE', 'pernaD')
GRAU = np.array([57.3 if UNIDADE[c] == 'membros' else 1. for c in CANAIS])         # um membro de deslocamento da ponta = um radiano; assim as partes se somam na mesma unidade
_u = 'graus (deslocamento da ponta conta como arco)'
TEMPO = {f'{r}_amp': (_u, f'amplitude de {r}: do extremo ao extremo, somando os canais dele') for r in SETE} \
    | {f'{r}_parte': ('0 a 1', f'parcela do movimento do corpo que é de {r}') for r in SETE} \
    | {f'{r}_atraso_ms': ('ms', f'quanto a velocidade de {r} chega depois da de quadril; + = depois') for r in SETE[1:]} \
    | {f'{r}_concentra': ('0 a 1', f'0 = {r} se move por igual o tempo todo; 1 = tudo num instante') for r in SETE} \
    | {f'{r}_pico': ('fração do clipe', f'quando {r} é mais rápido') for r in SETE} \
    | dict(sincronia=('-1 a 1', 'as partes aceleram e param juntas? correlação média das velocidades sem atraso. Alta demais lê como bloco'), pico_espalha_ms=('ms', 'desvio entre as horas do pico das partes'),
           coluna_contra=('-1 a 1', 'giro da coluna contra o da bacia; negativo = o peito compensa a bacia'), coluna_passo=('0 a 1', 'maior correlação entre o giro da coluna e a passada, em qualquer atraso: perto de 0, o tronco ignora as pernas'),
           braco_passo=('0 a 1', 'maior correlação entre cada braço e a perna do outro lado, média dos dois; perto de 0, os braços ignoram as pernas'), braco_passo_ms=('ms', 'atraso do braço contra a perna do outro lado'),
           bracos_amp=(_u, 'amplitude média dos dois braços'), bracos_desiguais=('0 a 1', '0 = os dois braços mexem igual; 1 = só um mexe'), pernas_amp=(_u, 'amplitude média das duas pernas'))


def _mexe(Y, fps, ciclo):
    """velocidade de cada uma das sete partes (n, 7), em graus por segundo, do sinal alisado por 33 ms"""
    Z = np.where(np.isfinite(Y), Y, 0.) * GRAU
    v = medir.derivadas(Z[..., None], fps, ciclo, 1)[1][..., 0]
    return np.stack([np.linalg.norm(v[:, [IDX[c] for c in REGIOES[r]]], axis=1) for r in SETE], 1)


def _corr(a, b):
    a, b = a - a.mean(), b - b.mean()
    d = np.sqrt((a * a).sum() * (b * b).sum())
    return float((a * b).sum() / d) if d > 1e-9 else None


def _ligado(a, b, fps, ciclo, volta=None):
    """Maior correlação entre a e b e o atraso de b em ms. Em ciclo procura dentro de meia passada (`volta`, em quadros) para cada lado; fora dele, até 300 ms."""
    n = len(a) - 1 if ciclo else len(a)
    if n < 8 or np.ptp(a) < 1e-6 or np.ptp(b) < 1e-6:
        return None, None
    a, b = a[:n], b[:n]
    m = min(int(volta or n) // 2 if ciclo else int(.3 * fps), n - 6)
    r = [(_corr(a, np.roll(b, -k)) if ciclo else _corr(a[max(0, -k):n - max(0, k)], b[max(0, k):n - max(0, -k)])) or 0. for k in range(-m, m + 1)]
    i = int(np.argmax(r))
    return r[i], (i - m) * 1000 / fps


def resumo(Y, fps, ciclo):
    """{medida de TEMPO: valor} de um clipe"""
    from ..estudo import _defasa
    r, n = {}, len(Y)
    tem = [np.isfinite(Y[:, [IDX[c] for c in REGIOES[k]]]).all() for k in SETE]
    v = _mexe(Y, fps, ciclo)
    soma = v[:, tem].mean(0).sum()
    faixa = (np.percentile(Y, 98, 0) - np.percentile(Y, 2, 0)) * GRAU
    for i, k in enumerate(SETE):
        if not tem[i]:
            continue
        r[f'{k}_amp'] = float(np.linalg.norm(faixa[[IDX[c] for c in REGIOES[k]]]))
        r[f'{k}_parte'] = float(v[:, i].mean() / max(soma, 1e-6))
        s = np.sort(v[:, i])
        r[f'{k}_concentra'] = float((2 * np.arange(1, n + 1) - n - 1) @ s / max(n * s.sum(), 1e-9))
        r[f'{k}_pico'] = float(v[:, i].argmax() / (n - 1))
        if i and n >= 8 and tem[0] and v[:, i].max() > 10 and v[:, 0].max() > 5:
            ms, c = _defasa(v[:, 0], v[:, i], fps)
            r[f'{k}_atraso_ms'] = ms if c > .3 else None
    viva = [i for i in range(7) if tem[i] and v[:, i].max() > 10]
    c = [_corr(v[:, i], v[:, j]) for i in viva for j in viva if i < j]
    if len(viva) >= 3:
        r['sincronia'] = float(np.mean([x for x in c if x is not None] or [np.nan]))
        r['pico_espalha_ms'] = float(np.std([v[:, i].argmax() for i in viva]) * 1000 / fps)
    g = lambda c: Y[:, IDX[c]]
    if tem[0] and tem[1] and min(np.ptp(g('quadril_gira')), np.ptp(g('coluna_gira'))) > 1:
        r['coluna_contra'] = _corr(g('quadril_gira'), g('coluna_gira'))
    if tem[5] and tem[6]:
        r['pernas_amp'] = (r['pernaE_amp'] + r['pernaD_amp']) / 2
        passo = g('pernaE_frente') - g('pernaD_frente')
        F = np.abs(np.fft.rfft(passo[:-1] - passo[:-1].mean())) if ciclo and n > 8 else [0, 1]
        volta = (n - 1) / (1 + int(np.argmax(F[1:])))
        if tem[1] and ciclo and np.ptp(g('coluna_gira')) > 1:
            r['coluna_passo'] = _ligado(passo, g('coluna_gira'), fps, ciclo, volta)[0]
        if tem[3] and tem[4] and ciclo:
            x = [_ligado(g(p), g(b), fps, ciclo, volta) for p, b in (('pernaD_frente', 'bracoE_frente'), ('pernaE_frente', 'bracoD_frente'))]
            x = [z for z in x if z[0] is not None]
            if x:
                r['braco_passo'], r['braco_passo_ms'] = float(np.mean([z[0] for z in x])), float(np.mean([z[1] for z in x]))
    if tem[3] and tem[4]:
        a, b = r['bracoE_amp'], r['bracoD_amp']
        r['bracos_amp'], r['bracos_desiguais'] = (a + b) / 2, abs(a - b) / max(a + b, 1e-6)
    return medir._curto(r)


def corpo_em_numeros(E, C, alt, massa, cad):
    """Proporções do esqueleto em repouso, em fração da altura: é com isto que se diz que dois corpos se parecem"""
    from ..estudo import tipo_apendice
    P = E.bind[:, :3, 3]
    d = lambda a, b: float(np.linalg.norm(P[a] - P[b])) / alt if a is not None and b is not None else None
    g = C.get
    pai = lambda i: int(E.pai[i]) if i is not None and E.pai[i] >= 0 else None
    media = lambda *x: (lambda y: float(np.mean(y)) if y else None)([v for v in x if v is not None])
    r = dict(ossos=len(E), altura=float(alt))
    r['perna'] = media(*((d(g('coxa' + s, pai(g('joelho' + s))), g('joelho' + s)) or 0) + (d(g('joelho' + s), g('pe' + s)) or 0) or None for s in ('_l', '_r')))
    r['braco'] = media(*((d(g('ombro' + s, pai(g('cotovelo' + s))), g('cotovelo' + s)) or 0) + (d(g('cotovelo' + s), g('mao' + s)) or 0) or None for s in ('_l', '_r')))
    r['tronco'], r['pescoco'] = d(g('quadril'), g('peito')), d(g('peito'), g('cabeca'))
    r['ombros'] = d(g('cotovelo_l'), g('cotovelo_r'))
    r['quadril_alto'] = float(P[g('quadril'), 2]) / alt if 'quadril' in C else None
    r['base'] = d(g('pe_l'), g('pe_r'))
    if 'quadril' in C and 'peito' in C:
        v = P[C['peito']] - P[C['quadril']]
        r['curvado'] = float(np.degrees(np.arctan2(-v[1], v[2])))
    tipos = [tipo_apendice(E.nomes[c[0]]) for c, _ in cad]
    r.update({f'n_{t}': tipos.count(t) for t in ('cabelo', 'pano', 'cauda', 'asa', 'tentaculo', 'outro')})
    if massa is not None and massa.vale.any():
        # onde está o peso visível: a casca que cada parte carrega
        dono = np.full(len(E), 'tronco', object)
        marca = {i: k for k, i in (('cabeca', g('cabeca')), *((n + s, g(o + s)) for s in ('_l', '_r') for n, o in (('braco', 'ombro'), ('braco', 'cotovelo'), ('braco', 'mao'), ('perna', 'coxa'), ('perna', 'joelho'), ('perna', 'pe')))) if i is not None}
        solto = {i for c, _ in cad for i in c}
        for i in E.ordem:
            p = int(E.pai[i])
            dono[i] = 'solto' if i in solto or p >= 0 and dono[p] == 'solto' else marca[i][:-2] if i in marca and marca[i][-2:] in ('_l', '_r') else marca.get(i, dono[p] if p >= 0 else 'tronco')
        for k in ('tronco', 'cabeca', 'braco', 'perna', 'solto'):
            r[f'massa_{k}'] = float(massa.m[dono == k].sum())
        # braço que carrega arma não balança como braço livre: a malha dos ossos de arma, contra a do braço
        arma = [i for i, n in enumerate(E.nomes) if re.search(r'(?i)weapon|sword|blade|axe|gun|staff|shield|bow|spear|hammer|scythe|lance|dagger', n)]
        r['massa_arma'] = float(massa.m[arma].sum())
    return r


# ------------------------------------------------------------------ extração de todo o elenco
def _abrir(escrever=False):
    if not escrever:
        if not ARQ.exists():
            banco.baixar('curvas')
        return sqlite3.connect(f'file:{ARQ}?mode=ro', uri=True, timeout=60)
    c = sqlite3.connect(ARQ, timeout=60)
    c.execute('CREATE TABLE IF NOT EXISTS curvas(conteudo TEXT PRIMARY KEY, categoria TEXT, ch TEXT, skin INTEGER, skl TEXT, n INTEGER, fps REAL, ciclo INTEGER, versao INTEGER, dados BLOB)')
    c.execute('CREATE TABLE IF NOT EXISTS meta(chave TEXT PRIMARY KEY, valor TEXT)')
    c.execute('CREATE INDEX IF NOT EXISTS por_categoria ON curvas(categoria)')
    c.executemany('INSERT OR REPLACE INTO meta VALUES(?,?)', [('canais', json.dumps(CANAIS)), ('unidades', json.dumps(UNIDADE, ensure_ascii=False)), ('formato', 'dados: float32 little-endian, linhas = quadros, colunas = canais; NaN = o esqueleto não tem o osso')])
    return c


def _grupo(wad, ch, skin, skl, skn, itens):
    np.seterr(all='ignore')
    from .. import estudo as es, formatos as fm
    from ..base import extrair as ex
    w = fm.Wad(str(es.campeoes()[wad]))
    m = ex.abrir_modelo(w, ch, skin, skl, skn)
    r, S, ruins = [], [], []
    for k, anm, cat, fps, ciclo in itens:
        try:
            W = ex.ler(w, anm, m['E'])[0]
            Y = medir_sinais(m['E'], W, m['C'], m['alt'])
            r.append((k, cat, ch, skin, skl, len(W), fps, ciclo, VERSAO, Y.astype('<f4').tobytes()))
            if len(Y) >= 6:
                S.append(dict(conteudo=k, **resumo(Y, fps, bool(ciclo))))
        except (KeyError, ValueError, IndexError) as e:
            ruins.append(f'{k} {type(e).__name__}')
    return r, S, dict(skl=skl, ch=ch, skin=skin, **corpo_em_numeros(m['E'], m['C'], m['alt'], m['massa'], m['cad'])), ruins


def extrair(processos=4):
    """Lê do jogo instalado os sinais de toda animação medida. Interrompeu? Rode de novo: faz só o que falta."""
    from concurrent.futures import ProcessPoolExecutor, as_completed
    from ..projeto import _baixar
    c = _abrir(True)
    feito = {x[0] for x in c.execute('SELECT conteudo FROM curvas WHERE versao=?', (VERSAO,))}
    G = {}
    for r in banco.consultar('SELECT m.conteudo, m.anm, m.categoria, m.fps, m.ciclo, m.ch, m.skin, m.skl, s.skn, k.wad FROM medidas m JOIN skins s ON s.ch=m.ch AND s.skin=m.skin JOIN campeoes k ON k.ch=m.ch WHERE m.aditivo=0'):
        if r['conteudo'] not in feito:
            G.setdefault((r['wad'], r['ch'], r['skin'], r['skl'], r['skn']), []).append((r['conteudo'], r['anm'], r['categoria'], r['fps'], r['ciclo']))
    tot, n, t0, marca, ruins = sum(map(len, G.values())), 0, time.time(), time.time(), []
    print(f'{tot} animações por ler, {len(G)} esqueletos', flush=True)
    os.environ['RAYON_NUM_THREADS'] = os.environ['OPENBLAS_NUM_THREADS'] = os.environ['VECLIB_MAXIMUM_THREADS'] = '1'
    if G:
        with ProcessPoolExecutor(processos, initializer=_baixar) as ex_:
            F = {ex_.submit(_grupo, *k, v): k for k, v in sorted(G.items(), key=lambda x: -len(x[1]))}
            for f in as_completed(F):
                try:
                    L, S, corpo, r = f.result()
                except Exception as e:                                             # um esqueleto com defeito não cala os outros
                    ruins.append(f'{F[f][1]}/{F[f][2]}: {type(e).__name__} {str(e)[:120]}')
                    continue
                with c:
                    c.executemany('INSERT OR REPLACE INTO curvas VALUES(?,?,?,?,?,?,?,?,?,?)', L)
                b = banco.abrir()
                with b:
                    banco.gravar(b, 'corpos', [corpo], ['skl', 'ch', 'skin'])
                    banco.gravar(b, 'tempos', S, ['conteudo'])
                b.close()
                n += len(L)
                ruins += r
                if time.time() - marca > 30:
                    marca = time.time()
                    print(f'{n}/{tot}  {marca - t0:.0f} s', flush=True)
    print(f'feito: {n} animações, {len(ruins)} falhas, {time.time() - t0:.0f} s' + ('; ' + '; '.join(ruins[:8]) if ruins else ''))
    c.close()
    return n


# ------------------------------------------------------------------ leitura
@lru_cache(8)
def da_categoria(cat):
    """{conteudo: (ciclo, fps, sinais (n, 28))} de uma categoria inteira"""
    c = _abrir()
    try:
        return {k: (bool(ci), f, np.frombuffer(d, '<f4').reshape(n, len(CANAIS)).astype(float)) for k, n, f, ci, d in c.execute('SELECT conteudo, n, fps, ciclo, dados FROM curvas WHERE categoria=? AND n>=6', (cat,))}
    finally:
        c.close()
