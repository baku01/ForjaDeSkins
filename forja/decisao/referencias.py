"""Quais animações da Riot servem de referência para ESTE corpo, ESTA ação e ESTA parte.

Um campeão pode ser ótima referência para os braços e péssima para a coluna: a distância muda com a região. Entram as proporções que mandam naquela parte, o jeito de se deslocar e o que o RESTO do corpo
está fazendo (os braços se comparam com quem tem pernas parecidas). O que está sendo julgado nunca entra na conta: senão a referência seria escolhida por já concordar conosco.
Quanto isso acerta, contra a faixa geral e em campeões que a conta não viu: `provar()` -> `base/dados/referencias_prova.json`.
"""
import json
from functools import lru_cache
import numpy as np
from ..base import BASE, banco

PROVA = BASE / 'dados/referencias_prova.json'
LIVRE = ('ch', 'skin', 'skl', 'clipe', 'conteudo', 'locomocao', 'classe', 'raridade', 'nome')
SOLTOS = ('cabelo', 'pano', 'cauda', 'asa', 'tentaculo', 'outro')
# região: o que se julga nela (`medidas`) | proporções do corpo que mandam (`corpo`) | o que o resto do corpo faz (`contexto`)
REGIOES = {
    'bracos': dict(medidas=('bracos_amp', 'bracos_desiguais', 'braco_passo', 'braco_passo_ms', 'bracoE_amp', 'bracoD_amp', 'bracoE_parte', 'bracoD_parte', 'bracoE_atraso_ms', 'bracoD_atraso_ms', 'bracoE_concentra', 'bracoD_concentra', 'giro_mao', 'atraso_mao', 'cotovelo_min', 'cotovelo_max', 'cotovelo_varia', 'golpe_vel', 'golpe_ms', 'antecipa', 'passa', 'avanca'),
                   corpo=('braco', 'ombros', 'massa_braco', 'massa_arma', 'tronco'), contexto=('s', 'pernas_amp', 'quadril_alto_', 'quadril_amp')),
    'tronco': dict(medidas=('coluna_amp', 'quadril_amp', 'coluna_parte', 'quadril_parte', 'coluna_atraso_ms', 'coluna_contra', 'coluna_passo', 'torce', 'contra', 'quadril_gira', 'quadril_tomba', 'quadril_balanca', 'peito_gira', 'peito_tomba', 'peito_balanca', 'tronco_inclina', 'tronco_varre', 'tronco_lado', 'atraso_peito', 'giro_quadril', 'giro_peito', 'coluna_concentra'),
                   corpo=('tronco', 'quadril_alto', 'curvado', 'massa_tronco', 'pescoco', 'perna'), contexto=('s', 'pernas_amp', 'bracos_amp')),
    'cabeca': dict(medidas=('cabeca_amp', 'cabeca_parte', 'cabeca_atraso_ms', 'cabeca_estavel', 'cabeca_gira', 'cabeca_tomba', 'cabeca_balanca', 'cabeca_inclina', 'olhar_giro', 'olhar_alto', 'atraso_cabeca', 'cabeca_antes_ms', 'giro_cabeca'),
                   corpo=('pescoco', 'massa_cabeca', 'curvado', 'tronco'), contexto=('s', 'pernas_amp', 'quadril_amp', 'coluna_amp')),
    'pernas': dict(medidas=('pernas_amp', 'pernaE_parte', 'pernaD_parte', 'passada', 'cadencia', 'apoio', 'voo', 'esteira', 'largura_passo', 'pe_altura', 'pe_desliza', 'joelho_min', 'joelho_max', 'joelho_varia', 'quadril_sobe', 'simetria_passo', 'giro_pe', 'cm_sobe', 'cm_lado'),
                   corpo=('perna', 'quadril_alto', 'base', 'altura', 'massa_perna'), contexto=('s', 'tronco_inclina')),
    'corpo': dict(medidas=('vel', 'vel_p95', 'contraste', 'estalo', 'sincronia', 'pico_espalha_ms', 'sobreposicao', 'juntos', 'parada_espalha_ms', 'tranco_rms', 'liso', 'giro_acel_p95', 'quebra', 'c1_rel', 'emenda_rel', 'congela', 'parado_vivo', 'gesto_ms', 'gestos_por_s', 'entra_suave', 'forma_vel', 'arco_corda', 'abertura', 'abertura_varia', 'assimetria', 'rom_medio', 'juntas_mexem', 'cm_sobe', 'cm_lado', 'cm_frente', 'cm_acel_p95',
                             'cm_fora_apoio', 'quadril_sobe', 'antecipa', 'antecipa_ms', 'golpe_ms', 'bate_ms', 'golpe_vel', 'passa', 'segura_ms', 'segura_depois_ms', 'assenta_ms', 'pico_dura_ms', 'strain_max', 'strain_min', 'strain_tempo', 'strain_recupera_ms', 'quadril_parte', 'coluna_parte', 'cabeca_parte'),
                  corpo=('perna', 'braco', 'tronco', 'quadril_alto', 'curvado', 'altura', 'massa_arma', 'massa_solto', 'massa_cabeca'), contexto=('s',)),
}
SOLTAS = ('dobra', 'dobra_max', 'curvatura', 'giro_raiz', 'giro_meio', 'giro_ponta', 'amp_raiz', 'amp_ponta', 'atraso_gomo_ms', 'onda', 'forma', 'segue_ms', 'segue_corr', 'propria', 'leva_raiz', 'leva_meio', 'leva_ponta', 'leva_raiz_ms', 'leva_ponta_ms', 'ponta_vel', 'ponta_vel95', 'ponta_tranco', 'freq_hz', 'torcao', 'estica', 'congela', 'penetra')
VIZINHO = {('tentaculo', 'cauda'): .5, ('tentaculo', 'outro'): .8, ('cabelo', 'pano'): .5, ('cauda', 'outro'): .8, ('cabelo', 'cauda'): .8, ('pano', 'cauda'): .8, ('asa', 'pano'): .8}      # função parecida: distância entre tipos (o resto é 1,2)


@lru_cache(12)
def quadro(cat):
    """Todos os clipes de corpo inteiro de uma categoria, de todos os campeões e skins. -> (linhas, {medida: vetor})"""
    L = banco.consultar('''SELECT m.*, t.*, m.conteudo conteudo, k.locomocao, k.classe, s.raridade, s.nome, (SELECT c.clipe FROM clipes c WHERE c.anm=m.anm AND c.grafo=s.grafo LIMIT 1) clipe, o.perna o_perna, o.braco o_braco, o.tronco o_tronco, o.pescoco o_pescoco, o.ombros o_ombros,
        o.quadril_alto o_quadril_alto, o.base o_base, o.curvado o_curvado, o.altura*COALESCE(s.escala,1) o_altura, o.massa_tronco o_massa_tronco, o.massa_cabeca o_massa_cabeca, o.massa_braco o_massa_braco, o.massa_perna o_massa_perna, o.massa_solto o_massa_solto, o.massa_arma o_massa_arma
        FROM medidas m JOIN tempos t ON t.conteudo=m.conteudo JOIN campeoes k ON k.ch=m.ch JOIN skins s ON s.ch=m.ch AND s.skin=m.skin JOIN corpos o ON o.skl=m.skl AND o.ch=m.ch AND o.skin=m.skin
        WHERE m.categoria=? AND k.papel='campeao' AND m.corpo_ok=1 AND m.aditivo=0 AND m.n>=6''', cat)
    if not L:
        return [], {}
    M = {k: np.array([np.nan if x[k] is None else x[k] for x in L], float) for k in L[0] if not any(isinstance(x[k], str) for x in L)}
    return [{k: x[k] for k in LIVRE} for x in L], M


def eixos(regiao):
    """As colunas que decidem a semelhança: (nome, no quadro, grupo)"""
    R = REGIOES[regiao]
    return [(k, 'o_' + k, 'corpo') for k in R['corpo']] + [(k, k.rstrip('_'), 'contexto') for k in R['contexto']]


def _escala(v):
    """mediana e espalhamento robusto (de P16 a P84, como um desvio)"""
    a, m, b = np.nanpercentile(v, [16, 50, 84])
    return m, max((b - a) / 2, 1e-6)


@lru_cache(4096)
def _regua(cat, col):
    return _escala(quadro(cat)[1][col])


def distancias(cat, regiao, alvo, peso_contexto=1., modo='robusta', peso_locomocao=2., treino=None):
    """alvo: {coluna: valor, 'locomocao': ...} -> (distância de cada clipe, {eixo: diferença em desvios})"""
    L, M = quadro(cat)
    D, P = {}, {}
    for nome, col, g in eixos(regiao):
        x = alvo.get(col)
        if x is None or col not in M or not np.isfinite(x):
            continue
        if treino is None:
            m, s = _regua(cat, col)
        else:
            v = M[col][treino]
            if not np.isfinite(v).any():
                continue
            m, s = _escala(v)
        D[nome] = (M[col] - x) / s
        P[nome] = 1. if g == 'corpo' else peso_contexto
    if not D:
        return np.full(len(L), 1.), {}
    X, w = np.stack(list(D.values()), 1), np.array(list(P.values()))
    X = np.where(np.isfinite(X), np.clip(X, -4, 4), 1.5)                           # eixo que falta: nem perto nem longe
    if modo == 'mahalanobis':
        Z = X - X.mean(0)
        S = Z.T @ Z / len(Z)
        S = .7 * S + .3 * np.diag(np.diag(S)) + 1e-3 * np.eye(len(S))
        d2 = np.einsum('na,ab,nb->n', X, np.linalg.inv(S), X) / len(w)
    else:
        d2 = (X ** 2 * w).sum(1) / w.sum()
    fora = np.array([x['locomocao'] != alvo.get('locomocao') for x in L]) if alvo.get('locomocao') else np.zeros(len(L), bool)
    return np.sqrt(d2 + peso_locomocao * fora), {k: X[:, i] for i, k in enumerate(D)}


def escolher(cat, regiao, alvo, k=24, por_campeao=2, sem=(), aceitar=None, **q):
    """Os k clipes mais próximos, no máximo `por_campeao` de cada campeão. -> [(índice, distância, peso)], diferenças"""
    L, _ = quadro(cat)
    d, D = distancias(cat, regiao, alvo, **q)
    conta, r = {}, []
    for i in np.argsort(d, kind='stable'):
        ch = L[i]['ch']
        if (aceitar and not aceitar(L[i])) or ch in sem or conta.get(ch, 0) >= por_campeao:
            continue
        conta[ch] = conta.get(ch, 0) + 1
        r.append(int(i))
        if len(r) >= k:
            break
    h = max(float(np.median(d[r])), 1e-6) if r else 1.
    return [(i, float(d[i]), float(np.exp(-.5 * (d[i] / h) ** 2))) for i in r], D


def quantil(v, w, ps):
    """Percentis com peso"""
    o = np.isfinite(v)
    v, w = v[o], w[o]
    if not len(v):
        return [None] * len(ps)
    i = np.argsort(v)
    c = np.cumsum(w[i]) - .5 * w[i]
    return [float(x) for x in np.interp(np.array(ps) / 100, c / w.sum(), v[i])]


def faixa(v, w, valor=None):
    """Descrição de uma medida nas referências: percentis, espalhamento e, se houver valor nosso, a posição dele"""
    ok = np.isfinite(v)
    if ok.sum() < 5:
        return None
    p = quantil(v, w, (10, 25, 50, 75, 90))
    m = float(np.average(v[ok], weights=w[ok]))
    r = dict(n=int(ok.sum()), p10=p[0], p25=p[1], mediana=p[2], p75=p[3], p90=p[4], media=m, desvio=float(np.sqrt(np.average((v[ok] - m) ** 2, weights=w[ok]))))
    if valor is not None and np.isfinite(valor):
        i = np.argsort(v[ok])
        c = np.cumsum(w[ok][i]) / w[ok].sum()
        a, b = np.searchsorted(v[ok][i], valor, 'left'), np.searchsorted(v[ok][i], valor, 'right')
        r['percentil'] = round(100 * float(((c[a - 1] if a else 0) + (c[b - 1] if b else 0)) / 2))
        r['desvios'] = round((valor - p[2]) / max((p[4] - p[0]) / 2.56, 1e-9), 2)
    return r


def soltas(cat, tipo, gomos, comp, sem=(), k=30):
    """Cadeias da Riot que cumprem a mesma função: tipo parecido, número de gomos e comprimento. -> (linhas, pesos)"""
    L = _cadeias(cat)
    v = np.array([(0. if x['tipo'] == tipo else VIZINHO.get((x['tipo'], tipo), VIZINHO.get((tipo, x['tipo']), 1.2))) for x in L])
    d = np.sqrt(v ** 2 + (np.log2(np.array([x['gomos'] for x in L]) / gomos)) ** 2 + (np.log2(np.maximum(np.array([x['comp'] or .01 for x in L], float), .01) / max(comp, .01)) / 1.5) ** 2)
    conta, r = {}, []
    for i in np.argsort(d, kind='stable'):
        ch = L[i]['ch']
        if ch in sem or conta.get(ch, 0) >= 3:
            continue
        conta[ch] = conta.get(ch, 0) + 1
        r.append(i)
        if len(r) >= k:
            break
    h = max(float(np.median(d[r])), .1) if len(r) else 1.
    return [L[i] | dict(distancia=round(float(d[i]), 2)) for i in r], np.exp(-.5 * (d[r] / h) ** 2)


@lru_cache(8)
def _cadeias(cat):
    return banco.consultar("SELECT c.*, m.skin, m.anm, (SELECT x.clipe FROM clipes x WHERE x.anm=m.anm LIMIT 1) clipe FROM cadeias c JOIN medidas m ON m.conteudo=c.conteudo JOIN campeoes k ON k.ch=c.ch WHERE c.categoria=? AND k.papel='campeao' AND m.aditivo=0 AND c.gomos>=3", cat)


# ------------------------------------------------------------------ prova: a escolha prevê melhor que a faixa geral?
def _provar(cat, k):
    L, M = quadro(cat)
    ch = np.array([x['ch'] for x in L])
    nomes, quem, conta = np.unique(ch, return_inverse=True, return_counts=True)
    rep, peso, loc, r = [int(np.flatnonzero(quem == c)[0]) for c in range(len(nomes))], 1 / conta[quem], np.array([x['locomocao'] for x in L]), {}      # um clipe por campeão: quem tem 60 skins não manda no resultado
    modos = dict(so_corpo=dict(peso_contexto=0.), corpo_e_contexto=dict(peso_contexto=1.), sem_locomocao=dict(peso_locomocao=0.), mahalanobis=dict(modo='mahalanobis'))
    for regiao, R in REGIOES.items():
        K = [m for m in R['medidas'] if m in M and np.isfinite(M[m]).mean() > .6]
        E = {q: [] for q in ('geral', 'mesma_locomocao', *modos)}
        for i in rep:
            alvo = {c: M[c][i] for _, c, _ in eixos(regiao) if c in M} | dict(locomocao=L[i]['locomocao'])
            grupos = dict(geral=np.flatnonzero(ch != ch[i]))
            grupos['mesma_locomocao'] = grupos['geral'][loc[grupos['geral']] == loc[i]]
            G = {q: (g, peso[g]) for q, g in grupos.items() if len(g) > 5}
            for q, z in modos.items():
                x = escolher(cat, regiao, alvo, k, sem=(ch[i],), **z)[0]
                G[q] = np.array([j for j, *_ in x]), np.array([w for *_, w in x])
            for m in K:
                y = M[m][i]
                P = {q: quantil(M[m][g], w, (50,))[0] for q, (g, w) in G.items()} if np.isfinite(y) else {}
                if len(P) == len(E) and all(v is not None for v in P.values()):
                    for q, v in P.items():
                        E[q].append(min(abs(v - y) / _regua(cat, m)[1], 5))
        # quanto vale o próprio campeão: prever o clipe de OUTRA skin dele pela mediana dos demais clipes dele
        proprio, geral = [], []
        for c in range(len(nomes)):
            q = np.flatnonzero(quem == c)
            if len({L[j]['skin'] for j in q}) < 2:
                continue
            i, resto = int(q[-1]), [j for j in q if L[j]['skin'] != L[q[-1]]['skin']]
            for m in K:
                a, b = quantil(M[m][resto], np.ones(len(resto)), (50,))[0], quantil(M[m][ch != ch[i]], peso[ch != ch[i]], (50,))[0]
                if np.isfinite(M[m][i]) and a is not None:
                    proprio.append(min(abs(a - M[m][i]) / _regua(cat, m)[1], 5))
                    geral.append(min(abs(b - M[m][i]) / _regua(cat, m)[1], 5))
        g = np.mean(E['geral'])
        r[f'{cat}/{regiao}'] = dict(campeoes=len(rep), medidas=len(K), erro_geral=round(float(g), 3), ganho_pct={q: round(100 * float(1 - np.mean(v) / g), 1) for q, v in E.items() if q != 'geral'} | dict(outra_skin_do_campeao=round(100 * float(1 - np.mean(proprio) / np.mean(geral)), 1)))
    return r


def provar(cats=('corre', 'parado', 'ataque', 'magia', 'recall', 'emote'), k=24):
    """Esconde um campeão por vez e tenta prever as medidas dele pela mediana das referências. Erro em desvios, contra a mediana da categoria inteira: ganho > 0 = a escolha ajuda."""
    from ..projeto import paralelo
    r = {}
    for x in paralelo([(_provar, c, k) for c in cats], 4):
        r.update(x)
    PROVA.write_text(json.dumps(dict(nota='Um campeão escondido por vez. Erro absoluto médio ao prever as medidas da região pela mediana das referências, em desvios robustos. ganho_pct: quanto menor que prever pela mediana da categoria inteira.', k=k, resultado=r), ensure_ascii=False, indent=1))
    return r


@lru_cache(1)
def prova():
    return json.loads(PROVA.read_text())['resultado'] if PROVA.exists() else {}
