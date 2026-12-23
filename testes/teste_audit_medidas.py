"""Regressões F04, F06, F07 e F08, em sinais de resposta conhecida."""
from types import SimpleNamespace
import numpy as np


def teste_normalizador_so_ve_originais_do_treino():
    from forja.base.percepcao import _normalizar
    X = np.arange(60.).reshape(-1, 2)
    cat = np.repeat('corre', len(X))
    orig = np.arange(len(X)) % 2 == 0
    treino = np.arange(len(X)) < 24
    Z = _normalizar(X, cat, orig, treino)
    X[~treino] *= -10000
    X[~orig] += 100
    assert np.array_equal(Z[treino & orig], _normalizar(X, cat, orig, treino)[treino & orig])
    assert np.isclose(Z[0, 0], -1.35)


def teste_defasa_constante_fraca_periodica_e_conhecida():
    from forja.estudo import _defasa
    g = np.random.default_rng(7)
    for fps in (30, 60):
        x = g.normal(size=600)
        assert _defasa(x, np.ones_like(x), fps) == (None, 0.)
        assert _defasa(x, g.normal(size=len(x)), fps)[0] is None
        ciclo = np.tile([1., 2., 3., 4.], 40)
        assert _defasa(ciclo, ciclo, fps)[0] is None
        ms, c = _defasa(x, np.roll(x, fps // 10), fps)
        assert abs(ms - 100) < 1 and c > .99


def teste_virada_exclui_campeao_e_mantem_constante_no_empate():
    from forja.virada import comparar_forma, FORMA
    y = np.array(FORMA['peito'])
    y = np.interp(np.linspace(0, 1, 16), np.linspace(0, 1, len(y)), y / y.max())
    for curva, escolha in ((y, 'constante'), (np.linspace(1, 0, 16), 'contexto')):
        linhas = [dict(ch=str(i), curva=curva.tolist()) for i in range(6)]
        r = comparar_forma(linhas + [linhas[0]], 'peito')
        assert r['campeoes'] == 6 and r['escolha'] == escolha
    assert comparar_forma(linhas[:2], 'peito')['escolha'] == 'constante'


def teste_fluir_esgotado():
    from forja.animacao import fluir
    def fk(T, R, S):
        W = np.tile(np.eye(4), (*T.shape[:2], 1, 1))
        W[:, :, :3, 3] = T
        return W
    E = SimpleNamespace(fk=fk)
    T = np.zeros((20, 1, 3))
    T[:, 0, 0] = np.arange(20)
    R = np.tile([0., 0., 0., 1.], (20, 1, 1))
    S, d = np.ones_like(T), {}
    a, b, sigma = fluir(E, T, R, S, (T * 0, R, S), [1], ossos=[0], diagnostico=d)
    assert sigma == 1.3 and d['parada'] == 'esgotado' and d['residuo'][0] > 97
    fluir(E, T, R, S, (T, R, S), [1], ossos=[0], diagnostico=d)
    assert d['parada'] == 'meta' and d['residuo'] == [0, 0]


def teste_serpentear_3m_alvo_4m():
    from forja import tecido
    B = np.tile(np.eye(4), (6, 1, 1))
    B[:, :3, 3] = [[0, 0, 1 + .5 * i] if i < 3 else [0, .5 * (i - 2), 2] for i in range(6)]
    E = SimpleNamespace(bind=B, inv=np.linalg.inv(B))
    c = tecido.Cadeia(list(range(6)), np.array([0, 2., 2.]))
    W = np.tile(B, (30, 1, 1, 1))
    T = np.tile([0., 4., 1.], (30, 1))
    d = []
    V = tecido.serpentear(E, W, [c], [(T, np.ones(30))], diagnostico=d)
    ponta = (V[:, -1] @ E.inv[-1] @ np.r_[c.ponta, 1])[:, :3]
    assert d[0]['parada'] == 'fora_do_alcance' and d[0]['alcance_m'] == 3
    assert np.allclose(d[0]['residuo_m'], np.linalg.norm(ponta - T, axis=1))
    assert min(d[0]['residuo_m']) >= .9999


def teste_tornozelos_sem_malha_preservam_eixo_do_tempo():
    from forja.base.trocas import pontos_do_pe
    W = np.tile(np.eye(4), (11, 2, 1, 1))
    W[:, 1, 0, 3] = np.arange(11) * .01
    p = pontos_do_pe(dict(C=dict(pe_l=0, pe_r=1), massa=None, alt=1.), W)
    assert p.shape == (11, 2, 1, 3) and np.allclose(p[:, 1, 0, 0], np.arange(11))


def teste_sequencias_viradas_e_fases():
    import json
    from forja.decisao.sequencias import demonstrar
    r = demonstrar()
    json.dumps(r, allow_nan=False)
    a, b, c, d = r['viradas']
    assert a['raiz_100ms_graus'] == b['raiz_inicial_graus']
    assert a['peito_rel_raiz_graus'] > 0 > b['peito_rel_raiz_graus']
    assert np.isclose(a['cabeca_rel_peito_graus'], -a['peito_rel_raiz_graus'])
    assert abs(b['ponta_anterior_graus']) > 10 and abs(d['ponta_anterior_graus']) < 1e-5
    assert len(r['transicoes']) == 12
    assert r['melhor']['mistura_ms'] == 100 and r['melhor']['primeiro_salto'] is None
    assert all(x['primeiro_salto'] for x in r['transicoes'] if not x['mistura_ms'])
    assert r['melhor']['escorrega_extra_pct_altura'] < max(x['escorrega_extra_pct_altura'] for x in r['transicoes'])
