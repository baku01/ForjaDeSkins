"""Provas sem nenhum arquivo da Riot + idas e voltas em toda skin já extraída. Uso: ./f testar"""
import contextlib
import io
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from forja import formatos as fm, malha as ml, projeto as pj, tecido as tc
from forja.esqueleto import em_torno, giro_entre, mover, quat, rot, trs


def boneco(aneis_ou_curva=None, novos=()):
    """Esqueleto falso: tronco, coxa e joelho esquerdos e direitos + ossos novos."""
    pos = [(0, 0, 1), (.1, 0, .95), (.1, 0, .5), (-.1, 0, .95), (-.1, 0, .5)]
    B = np.array([mover(np.array(p, float)) for p in pos] + [m for _, _, m in novos])
    return SimpleNamespace(bind=B, inv=np.linalg.inv(B), __len__=None)


def saia():
    a = np.arange(12) * np.pi / 6
    return np.stack([np.c_[r * np.sin(a), -r * np.cos(a), np.full(12, z)] for r, z in ((.17, 1.), (.24, .8), (.30, .6))])


def teste_saia_nao_atravessa_a_perna_e_fecha_o_ciclo():
    A = saia()
    novos, ids = tc.criar_aneis(range(5), 0, A, 'Saia')
    E, n = boneco(novos=novos), 41
    W = np.tile(E.bind, (n, 1, 1, 1))
    t = np.linspace(0, 2 * np.pi, n)
    for q, k, s in ((1, 2, 1), (3, 4, -1)):                  # corrida: coxas em oposição, 40 graus
        G = em_torno(rot((1, 0, 0), s * 40 * np.sin(t)), E.bind[q, :3, 3])
        W[:, q], W[:, k] = G @ W[:, q], G @ W[:, k]
    caps = [(1, 2, .11), (3, 4, .11)]
    V = tc.simular_aneis(E, W, ids, A, 0, caps, ciclo=True, pernas=(1, 3, (.34, .46)), ar=(0, 1.7, 0))
    P = V[:, ids][..., :3, 3]
    for a, b, r in caps:
        x, y = W[:, a, :3, 3], W[:, b, :3, 3]
        ab = y - x
        u = np.clip(np.einsum('nakj,nj->nak', P - x[:, None, None], ab) / (ab ** 2).sum(1)[:, None, None], 0, 1)
        d = np.linalg.norm(P - x[:, None, None] - u[..., None] * ab[:, None, None], axis=-1)
        assert d.min() > r - .02, d.min()
    assert np.abs(P[0] - P[-1]).max() < 1e-6
    q = np.linalg.norm(P[:, 1] - P[:, 0], axis=-1)
    assert np.abs(q / np.linalg.norm(A[2] - A[1], axis=-1) - 1).max() < .12
    assert tc.tranco(P.reshape(n, -1, 3)) < .06


def teste_pesos_do_pano():
    A = saia()
    _, ids = tc.criar_aneis(range(5), 0, A, 'Saia')
    p, f, uv, b, w = tc.malha_aneis(A, ids, 0)
    assert np.allclose(w.sum(1), 1) and f.max() < len(p) and (b[uv[:, 1] == 0] == 0)[w[uv[:, 1] == 0] > 0].all()
    assert np.abs(p[0] - A[0, 0]).max() < 1e-9


def teste_cadeia_guarda_comprimento_e_vida_propria_fecha():
    curva = np.array([[0, .1, 1.2], [.1, .3, 1.3], [.3, .4, 1.3], [.5, .4, 1.2], [.6, .3, 1.]])
    novos = tc.criar_cadeia(range(5), 0, curva, 'T')
    E, n = boneco(novos=novos), 61
    W = np.tile(E.bind, (n, 1, 1, 1))
    c = [tc.Cadeia([5, 6, 7, 8], curva[-1], tc.VISCOSO)]
    V = tc.viver(E, W, c, True, 1.)
    L = np.linalg.norm(np.diff(V[:, 5:9, :3, 3], axis=1), axis=-1)
    assert np.abs(L - L[0]).max() < 1e-9 and np.abs(V[0] - V[-1]).max() < 1e-9
    assert np.ptp(V[:, 8, :3, 3], axis=0).max() > .05
    S = tc.simular(E, V, c, 0, ciclo=True)
    assert np.isfinite(S).all() and np.abs(S[0, 5:, :3, 3] - S[-1, 5:, :3, 3]).max() < .01


def teste_tentaculo_e_rotacao():
    p, f, uv, s = ml.tentaculo([[0, 0, 0], [0, .2, .5], [0, .6, .6], [0, 1, 0]], ([0, 1], [.1, .001]), 10, 31, serra=8, dobras=3)
    assert f.max() < len(p) == len(uv) == len(s) and 0 <= s.min() and s.max() <= 1 and uv.min() > -.01 and uv.max() < 1.01
    R = rot(np.random.default_rng(1).normal(size=(50, 3)), np.linspace(-180, 180, 50))
    assert np.abs(trs(np.zeros((50, 3)), quat(R), np.ones((50, 3)))[:, :3, :3] - R).max() < 1e-9
    a, b = np.random.default_rng(2).normal(size=(2, 40, 3))
    v = np.einsum('nij,nj->ni', giro_entre(a, b), a / np.linalg.norm(a, axis=1, keepdims=True))
    assert np.abs(v - b / np.linalg.norm(b, axis=1, keepdims=True)).max() < 1e-9


def teste_wad():
    arqs = {'data/x.bin': b'PROP' + bytes(500), 'assets/a.tex': bytes(range(256)) * 40}
    with tempfile.TemporaryDirectory() as d:
        t = Path(d) / 'a.wad'
        t.write_bytes(fm.montar_wad(arqs))
        w = fm.Wad(t)
        assert len(w.blocos) == 2 and all(w.ler(k) == x for k, x in arqs.items())


def originais_do_jogo():
    """Projetos sintéticos não têm o grafo BIN do jogo e são exercitados em teste_decisao."""
    for pasta in sorted(pj.SKINS.glob('*/original')):
        if not pj.Projeto(pasta.parent).cfg.get('sintetico'):
            yield pasta


def ida_e_volta(proj):
    """Arquivos reais: lê, grava, relê."""
    with tempfile.TemporaryDirectory() as d:
        t = Path(d) / 'x'
        for m in proj.modelos():
            k = fm.ler_skn(proj.orig(proj.rel(m, 'skn')))
            fm.gravar_skn(t, k['subs'], k['idx'], k['v'], k['flags'], k['tipo'], k['cauda'])
            r = fm.ler_skn(t)
            assert r['subs'] == k['subs'] and (r['idx'] == k['idx']).all() and r['v'].tobytes() == k['v'].tobytes()
            sk = fm.ler_skl(proj.orig(proj.rel(m, 'skl')))
            for a in list(proj.anims(m).values())[::12]:
                T, R, S, fps, _ = fm.ler_anm(proj.orig(a), sk)
                fm.gravar_anm(t, T, R, S, sk, fps)
                T2, R2, S2, _, _ = fm.ler_anm(t, sk)
                assert max(np.abs(T - T2).max(), np.abs(S - S2).max(), (1 - np.abs((R * R2).sum(-1))).max()) < 2e-3, a
        for b in proj.original.rglob('*.bin'):
            fm.gravar_bin(t, fm.ler_bin(b))
            assert t.read_bytes() == b.read_bytes(), b


def teste_animacao_por_poses():
    """A spline passa pelas poses escritas, segura onde foi pedido e fecha o ciclo sem salto de velocidade."""
    import numpy as np
    from forja.atuacao import spline, spline_rotacao
    from forja.esqueleto import quat, rot
    x = np.array([0, 5, 8, 20.])
    q = quat(rot((0, 0, 1), np.array([0, 80, -60, 0.])))
    r = spline_rotacao(x, q, x)
    assert np.abs((r * q).sum(1)).min() > 1 - 1e-6
    t = np.arange(0, 20, .1)
    y = spline(x, [0, 1, -1, 0], t, ciclo=True)[:, 0]
    v = np.diff(np.r_[y, y[:2]])
    assert abs(v[-1] - v[-2]) < .02 and abs(v[-2] - v[-3]) < .02
    y = spline([0, 10, 20], [0, 1, 5], np.array([9.99, 10, 10.01]), segura=[0, 1, 0])[:, 0]
    assert np.ptp(y) < 1e-3


def teste_mistura_rigida_nao_achata():
    """Ir de uma pose à oposta passa por rotações de verdade, nunca por escala zero."""
    from forja.esqueleto import misturar
    A = np.tile(np.eye(4), (9, 1, 1))
    B = np.tile(np.block([[rot((0, 0, 1), 179.), np.ones((3, 1))], [np.zeros((1, 3)), np.ones((1, 1))]]), (9, 1, 1))
    M = misturar(A, B, np.linspace(0, 1, 9))
    assert np.abs(np.linalg.det(M[:, :3, :3]) - 1).max() < 1e-6
    assert np.abs(M[0] - A[0]).max() < 1e-6 and np.abs(M[-1] - B[0]).max() < 1e-6


def teste_formas_de_efeito_guardam_o_molde():
    """Desenho novo, mesma quantidade de cheio e vazio; matéria emendada em x; malha nunca cresce."""
    from forja import formas as fo
    y, x = np.mgrid[0:64, 0:64] / 32 - 1
    a = np.clip(1.4 - 2 * np.hypot(x, y), 0, 1) * 255
    molde = np.uint8(np.dstack([a, a, a, a]))
    f = fo.coroa(128, 128)
    t = fo.vestir(f, molde)
    assert t.shape == molde.shape and abs(t[..., 3].mean() - a.mean()) < 6
    assert np.abs(np.corrcoef(t[..., 3].ravel(), a.ravel())[0, 1]) < .95
    d = fo.dado(f, molde)
    assert abs(d.mean() - molde.mean()) < 3
    r = fo.trama(64, 128, 3)
    assert np.abs(r[:, 0] - r[:, -1]).max() < 3 * np.abs(np.diff(r, axis=1)).max()
    V = np.random.default_rng(1).normal(size=(200, 3))
    assert (np.linalg.norm(fo.ondular(V), axis=1) <= np.linalg.norm(V, axis=1) + 1e-9).all()


def teste_curvas_de_efeito():
    """A ficha do inventário lê tempo e lugar do efeito."""
    from forja import inventario as iv
    assert [iv.lugar(x) for x in ('Zed_Skin13_Q_tar', 'Zed_Skin13_BA_cas_1', 'Yone_Base_R_Hit', 'Zed_Skin13_Z_Recall_Spin')] == ['Q', 'ataque', 'R', 'emote']


def teste_simplificar_guarda_forma_borda_e_pesos():
    """Tira vértice de onde é liso; a borda e a dobra ficam, e todo vértice que sobra é um original."""
    n = 41
    y, x = np.mgrid[0:n, 0:n] / (n - 1.)
    p = np.c_[x.ravel(), y.ravel(), .1 * np.maximum(0, x.ravel() - .5)]          # duas placas com um vinco no meio
    i = np.arange(n * n).reshape(n, n)
    a, b, c, d = (v.ravel() for v in (i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]))
    F = np.r_[np.c_[a, b, c], np.c_[a, c, d]]
    m = SimpleNamespace(nomes=['Placa'], F=[F], p=p, uv=p[:, :2] * 0, w=np.ones((n * n, 1)), b=np.zeros((n * n, 1), int),
                        E=SimpleNamespace(bind=np.eye(4)[None]))
    antes, depois = ml.Malha.simplificar(m, 'Placa', .001)
    u = np.unique(m.F[0])
    assert antes == len(F) and depois < antes / 3
    borda = np.unique(np.r_[i[0], i[-1], i[:, 0], i[:, -1]])
    assert np.isin(borda, u).all() and u.max() < n * n
    A = p[m.F[0]]
    N = np.cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0])
    assert (N[:, 2] > 0).all() and abs(N[:, 2].sum() / 2 - 1) < 1e-6              # nada virou do avesso, nada furou
    g = np.abs(A[..., 2] - .1 * np.maximum(0, A[..., 0] - .5)).max()
    assert g < 1e-9


def teste_peca_nova_se_estende_no_atlas_sem_blender():
    """O pé novo do simbionte: com o tubo do tornozelo inteiro, 25 cm de contorno saíam amassados em 17 pontos de textura, e a costura com a canela aparecia riscada."""
    from forja.malha import contornos, desenrolar
    from forja.pintura import canto_livre
    def grade(m, n, fecha):
        i = np.arange((m + 1) * (n + (not fecha))).reshape(m + 1, -1)
        d = np.roll(i, -1, 1) if fecha else i[:, 1:]
        i = i if fecha else i[:, :-1]
        return np.concatenate([np.stack([i[:-1], d[:-1], d[1:]], -1).reshape(-1, 3), np.stack([i[:-1], d[1:], i[1:]], -1).reshape(-1, 3)])
    def tubo(fecha):
        z, g = np.meshgrid(np.linspace(0, .3, 11), np.linspace(0, 2 * np.pi, 25)[:-1] if fecha else np.linspace(0, 2 * np.pi, 25), indexing='ij')
        return np.stack([.05 * np.cos(g), .05 * np.sin(g), z], -1).reshape(-1, 3), grade(10, 24, fecha)
    area = lambda p, f: np.linalg.norm(np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]]), axis=1) / 2
    def estende(p, f):
        u, X = desenrolar(p, f)
        g = np.searchsorted(u, f)
        a = np.linalg.det(X[g][:, 1:] - X[g][:, :1]) / 2
        assert (a > 0).all() or (a < 0).all(), 'triângulo dobrado: dois lugares da peça no mesmo ponto da textura'
        return np.sqrt(np.abs(a) / area(p[u], g))
    p, f = tubo(True)
    assert len(contornos(f)) == 2
    try:
        desenrolar(p, f)
    except ValueError as e:
        assert '2 bordas' in str(e) and 'corte' in str(e)
    else:
        raise AssertionError('tubo fechado não se estende sem amassar')
    k = estende(*tubo(False))
    assert abs(k - 1).max() < .02, ('cortado, o tubo abre no tamanho exato', k.min(), k.max())
    x, y = np.meshgrid(np.linspace(-.1, .1, 21), np.linspace(-.1, .1, 21), indexing='ij')
    k = estende(np.stack([x, y, .09 * np.exp(-(x ** 2 + y ** 2) / .003)], -1).reshape(-1, 3), grade(20, 20, False))
    assert .6 < np.percentile(k, 5) and np.percentile(k, 95) < 1.5, ('um calombo quase do tamanho da peça ainda cabe sem dobrar', np.percentile(k, (5, 95)))

    quadro = np.array([[0, 0], [1, 0], [1, .5], [0, .5]])
    x0, y0, x1, y1 = canto_livre([(quadro + [2, 1], np.array([[0, 1, 2], [0, 2, 3]]))], .4, .3)      # UV repetida conta no lugar dela
    assert y0 > .5 and abs(x1 - x0 - .4) < 1e-9 and abs(y1 - y0 - .3) < 1e-9 and y1 <= 1, (x0, y0, x1, y1)
    assert canto_livre([(quadro, np.array([[0, 1, 2], [0, 2, 3]]))], .4, .6) is None, 'não cabe: melhor dizer do que pintar por cima'


def teste_recolher_leva_a_pele_para_baixo_da_roupa():
    """As pontas do triângulo grande estavam por baixo da casca, e o meio dele cortava por cima do sulco: a pele saía pelas costas do traje."""
    from testes.teste_varredura import bola
    p, casca = bola((0, 0, 0), .16, 80)
    p = p * (1 - .1 * np.maximum(0, np.cos(6 * np.arctan2(p[:, 1], p[:, 0])) * (np.linalg.norm(p[:, :2], axis=1) / .16) ** 2)[:, None])      # sulcos de 1,6 cm de cima a baixo
    q, dentro = bola((0, 0, 0), .152, 14)
    P, dentro = np.r_[p, q], dentro + len(p)

    def por_cima(P):
        """Parte da pele de dentro, dos dois lados de x, que está por fora da casca"""
        x, k = ml.espalhar(P[dentro], 1e-5)
        v, _, t = ml.cruzar(x, ml._face(P[dentro])[0][k], P[casca], .1)
        alto = np.full(len(x), -np.inf)
        np.maximum.at(alto, v, t)
        assert np.isfinite(alto).mean() > .99                                    # a bola é aberta nos polos
        return [(np.isfinite(alto) & (alto < 0))[x[:, 0] * s > .02].mean() for s in (-1, 1)]
    assert min(por_cima(P)) > .05, por_cima(P)
    N = ml.recolher(P, dentro, casca, .01, .03)
    assert max(por_cima(N)) < .005 and np.array_equal(N[:len(p)], P[:len(p)]), por_cima(N)
    assert np.linalg.norm(N[len(p):] - q, axis=1).max() < .025, 'o sulco tem 1,6 cm e a folga 1: entrar mais que isso muda a forma à toa'
    meio = ml.recolher(P, dentro, casca, .01, .03, P[:, 0] > 0)
    a, b = por_cima(meio)
    assert a > .05 and b < .005 and np.array_equal(meio[P[:, 0] <= 0], P[P[:, 0] <= 0]), (a, b)


def teste_profundidade_e_fundo():
    """Quem está dentro da esfera é medido em metros; um vértice solto não vira defeito."""
    from forja import contato as ct
    r = np.random.default_rng(2).normal(size=(3000, 3))
    N = r / np.linalg.norm(r, axis=1, keepdims=True)
    P = np.array([[[.07, 0, 0], [.2, 0, 0]]])
    _, d = ct.profundidade(P, N[None] * .1, N[None])
    assert abs(d[0, 0] - .03) < .008 and d[0, 1] <= 0
    assert ct.fundo(np.r_[.06, np.zeros(50)][None])[0] < .0101


def _braco_e_bola():
    """Boneco mínimo para contato: tronco-esfera (r = 0,10) e um braço de 60 cm. -> pele, ids do braço, ids da bola."""
    from forja import contato as ct
    from forja.esqueleto import Esqueleto
    r = np.random.default_rng(3).normal(size=(2500, 3))
    N = r / np.linalg.norm(r, axis=1, keepdims=True)
    x, a = np.meshgrid(np.linspace(0, .6, 40), np.arange(8) * np.pi / 4)
    braco = np.c_[.3 - x.ravel(), .02 * np.cos(a).ravel(), .02 * np.sin(a).ravel()]
    E = object.__new__(Esqueleto)
    E.nomes, E.pai, E.ordem = ['Spine3', 'Shoulder'], np.array([-1, 0]), [0, 1]
    E.bind = np.array([mover(np.zeros(3)), mover(np.array([.3, 0, 0]))])
    E.inv = np.linalg.inv(E.bind)
    P = object.__new__(ct.Pele)
    nb, nc = len(braco), len(N)
    dom = np.r_[np.ones(nb, int), np.zeros(nc, int)]
    P.E, P.n, P.sub, P.usado = E, np.r_[np.tile([0., 0, 1], (nb, 1)), N], np.zeros(nb + nc, int), np.ones(nb + nc, bool)
    P.area = np.r_[np.zeros(nb), np.full(nc, 4 * np.pi * .01 / nc)]                            # a bola fecha: cada ponto leva a sua parte da área
    P.m = SimpleNamespace(pos=np.r_[braco, .1 * N], dom=dom, ossos=np.stack([dom, 0 * dom, 0 * dom, 0 * dom], 1), w=np.tile([1., 0, 0, 0], (nb + nc, 1)), nomes=['Suit_MAT'], E=E)
    return P, np.arange(nb), np.arange(nb, nb + nc)


def teste_afastar_com_e_sem_voltas():
    from forja import contato
    pele, braco, bola = _braco_e_bola()
    W = np.tile(pele.E.bind, (8, 1, 1, 1))
    W[:, 1, :3, :3] = rot((0, 0, 1), 12)
    membros = [(braco, [(1, 1.)])]
    assert np.array_equal(contato.afastar(pele, W, membros, bola, voltas=0), W)
    corpo = contato.Corpo(pele, W, bola)
    custo = lambda X: np.square(corpo.medir(pele.posar(X, braco))[1]).sum()
    antes = custo(W)
    assert 0 < antes and custo(contato.afastar(pele, W, membros, bola, voltas=3)) < antes


def teste_desviar_tira_braco_que_atravessa():
    """O braço vara a bola de lado a lado por 5 quadros: o desvio limpa, não toca nos quadros longe e não estica o osso."""
    from forja import contato as ct
    P, braco, bola = _braco_e_bola()
    n = 30
    ang = np.interp(np.arange(n), [0, 10, 12, 16, 18, 29], [50, 50, 0, 0, 50, 50])
    W = np.tile(P.E.bind, (n, 1, 1, 1))
    W[:, 1, :3, :3] = rot((0, 0, 1), ang)
    fundo = lambda X: ct.fundo(ct.Corpo(P, X, bola).medir(P.posar(X, braco))[1])
    assert fundo(W).max() > .05
    V = ct.desviar(P, W, [(braco, [1])], bola)
    V = ct.desviar(P, V, [(braco, [1])], bola, graus=(3, 6, 10, 15), melhora=.93)
    assert fundo(V).max() < .015
    assert np.abs(V[:3] - W[:3]).max() < 1e-9 and np.abs(V[-3:] - W[-3:]).max() < 1e-9
    assert np.abs(np.linalg.det(V[:, 1, :3, :3]) - 1).max() < 1e-6 and np.abs(V[:, 1, :3, 3] - W[:, 1, :3, 3]).max() < 1e-9
    volumes = ct.Corpo(P, W, [bola, bola[:200]]).medir(P.posar(W, braco))[1]
    assert (volumes >= ct.Corpo(P, W, bola).medir(P.posar(W, braco))[1] - 1e-6).all()          # vários volumes: vale o mais fundo
    longe = np.r_[P.m.pos[braco], .1 * P.n[bola] + 5]
    P.m.pos, P.m.dom = np.r_[P.m.pos, longe[len(braco):]], np.r_[P.m.dom, np.zeros(len(bola), int)]
    P.m.ossos, P.m.w = (np.r_[x, x[bola]] for x in (P.m.ossos, P.m.w))
    P.n, P.sub, P.area = (np.r_[x, x[bola]] for x in (P.n, P.sub, P.area))
    outra = ct.Corpo(P, W, [np.arange(len(longe), len(P.m.pos)), bola])                        # o volume longe sai do recorte, e a casca dele sai junto
    assert np.allclose(outra.recorte(slice(None), P.posar(W, braco)).medir(P.posar(W, braco))[1], ct.Corpo(P, W, bola).medir(P.posar(W, braco))[1], atol=1e-6)


def teste_chicote_enrola_e_volta():
    """Curvatura não estica o tentáculo, a ponta se move mais que a raiz, e as pontas do clipe ficam intactas."""
    B = np.array([mover(np.array([0, 0, 1 + .2 * i])) @ np.eye(4) for i in range(6)])
    B[:, 1, 3] = -.1 * np.arange(6)
    E = SimpleNamespace(bind=B, inv=np.linalg.inv(B))
    c = tc.Cadeia(list(range(6)), np.array([0, -.6, 2.2]), tc.Material((170, 85), (13, 8), 0., .03, .8, limite=55), (.1, .04))
    W = np.tile(B, (40, 1, 1, 1))
    V = tc.chicotear(E, W, c, 6, 12, 22, 36)
    L = np.linalg.norm(np.diff(V[:, :, :3, 3], axis=1), axis=-1)
    assert np.abs(L - L[0]).max() < 1e-6
    anda = np.linalg.norm(V[:, :, :3, 3] - W[:, :, :3, 3], axis=-1).max(0)
    assert anda[0] < 1e-9 and anda[5] > .15 and (np.diff(anda) > 0).all()
    assert np.abs(V[0] - W[0]).max() < 1e-9 and np.abs(V[-1] - W[-1]).max() < 1e-9


def teste_malha_e_emissor_de_efeito_novos():
    """SCB escrito do zero volta igual; emissor sai com os campos que o jogo lê."""
    from forja import vfx
    V, F, U = vfx.tubo(np.array([[0, 0, 0], [0, 50, 10], [0, 90, 60.]]), [(0, 10), (1, .5)], 12, 6)
    with tempfile.TemporaryDirectory() as t:
        fm.gravar_scb(Path(t) / 'a.scb', V, F, U)
        v, f, u = fm.ler_scb(Path(t) / 'a.scb')
    assert np.abs(v - V).max() < 1e-4 and (f == F).all() and np.abs(u - U).max() < 1e-6
    e = vfx.emissor('Teste', 'a.tex', malha='a.scb', quantos=3, vida=.5, some=('m.tex', [(0, 1), (1, 0)], .2))
    assert fm.valor(e, 'emitterName') == 'Teste' and fm.valor(e, 'isSingleParticle') and fm.campo(e, 'alphaErosionDefinition') is not None
    s = vfx.emissor('Solta', 'a.tex', taxa=10)
    assert not fm.valor(s, 'isSingleParticle')


def teste_entre_quadros_e_novo_pai():
    """Peça que fica parada no mundo presa a um braço que gira: os quadros estão certos e o meio deles não. Com o pai certo, some."""
    from forja.conferir import entre_quadros
    from forja.esqueleto import Esqueleto
    E = object.__new__(Esqueleto)
    E.nomes, E.ordem = ['Tronco', 'Braco', 'Olho'], [0, 1, 2]
    E.bind = np.array([mover(np.zeros(3)), mover(np.array([.2, 0, 1.])), mover(np.array([0, -.1, 2.]))])
    E.inv = np.linalg.inv(E.bind)
    W = np.tile(E.bind, (9, 1, 1, 1))
    W[:, 1, :3, :3] = rot((0, 1, 0), np.linspace(0, 480, 9))
    for pai, bom in ((1, False), (0, True)):
        E.pai = np.array([-1, 0, pai])
        d = entre_quadros(E, *E.para_local(W))
        assert (d[:, 2].max() < 1e-3) == bom
    for k in originais_do_jogo():
        P = pj.Projeto(k.parent.name)
        rel = P.rel('principal', 'skl')
        A = Esqueleto(P.orig(rel))
        i = next(i for i in range(9, len(A)) if A.pai[i] > 3)
        with tempfile.TemporaryDirectory() as t:
            fm.reparentar(P.orig(rel), Path(t) / 'a.skl', {i: 2})
            B = Esqueleto(Path(t) / 'a.skl')
        assert B.pai[i] == 2 and np.abs(A.bind - B.bind).max() < 1e-6 and (np.delete(A.pai, i) == np.delete(B.pai, i)).all()
        L = np.linalg.inv(fm.matriz_do_osso(B.sk.ossos[2])) @ fm.matriz_do_osso(B.sk.ossos[i])
        assert np.abs(np.concatenate(fm.decompor(L))[:3] - np.array(B.sk.ossos[i].local[:3])).max() < 1e-3


def teste_calar_efeitos():
    """Tirar partículas de um clipe: só as chaves pedidas, só naquele .anm; o resto dos eventos fica."""
    from forja import grafo
    particula = fm.H('ParticleEventData')
    for k in originais_do_jogo():
        P = pj.Projeto(k.parent.name)
        b = fm.ler_bin(P.orig(P.rel('principal', 'bin_anim')))
        eventos = lambda: [x for e in b.entradas for _, c in fm.valor(e, 'mClipDataMap', []) or [] for _, x in fm.valor(c, 'mEventDataMap', []) or []]
        achados = [(a, fm.valor(x, 'mEffectKey')) for _, c, a in grafo.clipes(P, 'principal', True) if a
                   for _, x in fm.valor(c, 'mEventDataMap', []) or [] if x.classe == particula]
        if not achados:
            continue
        anm, chave = achados[0]
        antes = len(eventos())
        n = grafo.calar_efeitos(P, b, anm, (chave,))
        assert n >= 1 and len(eventos()) == antes - n and grafo.calar_efeitos(P, b, anm, ('nao_existe',)) == 0


def teste_noutro_lugar():
    """A ficha da skin N levada à padrão: nomes trocados, o resto do BIN idêntico, e o jogo acha a ficha e a tabela de efeitos."""
    from forja.empacotar import noutro_lugar
    from testes.teste_cena_validacao import _bin
    H, C = fm.H, fm.nu.Campo
    raiz = 'Characters/Teste/Skins/Skin3'
    ficha = fm.Entrada(H(raiz), H('SkinCharacterDataProperties'), [
        C(H('objectPath'), 17, H(raiz)), C(H('championSkinId'), 7, 1003), C(H('mResourceResolver'), 132, H(raiz + '/Resources'))])
    tabela = fm.Entrada(H(raiz + '/Resources'), H('ResourceResolver'), [C(H('objectPath'), 17, H(raiz + '/Resources'))])
    b = _bin([ficha, tabela, fm.Entrada(123, 456, [])])
    b.links = ['compartilhado.bin']
    assert noutro_lugar(b, 'data/characters/teste/skins/skin3.bin', 0) == 'data/characters/teste/skins/skin0.bin'
    b = fm.Bin(b.bytes())
    ficha, tabela, outra = b.entradas
    assert ficha.hash == H('Characters/Teste/Skins/Skin0') and fm.valor(ficha, 'championSkinId') == 1000
    assert fm.valor(ficha, 'mResourceResolver') == tabela.hash == H('Characters/Teste/Skins/Skin0/Resources')
    assert fm.valor(ficha, 'objectPath') == ficha.hash, 'objectPath da ficha não acompanhou a troca de skin'
    assert fm.valor(tabela, 'objectPath') == tabela.hash, 'objectPath da tabela não acompanhou a troca de skin'
    assert outra.hash == 123 and b.links == ['compartilhado.bin']
    for k in originais_do_jogo():
        P = pj.Projeto(k.parent.name)
        for m in P.modelos():
            rel = P.rel(m, 'bin')
            a, b = fm.ler_bin(P.orig(rel)), fm.ler_bin(P.orig(rel))
            c, z = rel.split('/')[2], int(rel.endswith('/skin0.bin'))                       # quem já é a padrão vai para a 1
            novo = noutro_lugar(b, rel, z)
            assert novo == f'data/characters/{c}/skins/skin{z}.bin'
            raiz, tab = fm.H(f'Characters/{c}/Skins/Skin{z}'), fm.H(f'Characters/{c}/Skins/Skin{z}/Resources')
            b = fm.Bin(b.bytes())
            r = next(e for e in b.entradas if e.hash == raiz)
            assert fm.valor(r, 'mResourceResolver') == tab and any(e.hash == tab for e in b.entradas)
            assert fm.valor(r, 'championSkinId', z) % 1000 == z and b.links == a.links
            assert sum(x.hash != y.hash for x, y in zip(a.entradas, b.entradas)) == 2 and len(a.entradas) == len(b.entradas)


def teste_clipe_sem_arquivo():
    """Grafo que toca .anm ausente do pacote e do jogo tem de ser apontado antes de empacotar."""
    from forja.empacotar import sem_arquivo
    from testes.teste_cena_validacao import _bin, _clipe
    rel, anm = 'data/characters/teste/animations/skin0.bin', 'anim/run.anm'
    mapa = fm.nu.Campo(fm.H('mClipDataMap'), 134, [(fm.H('Run'), _clipe(anm))], chave=17, item=130)
    arqs = {rel: _bin([fm.Entrada(1, fm.H('AnimationGraphData'), [mapa])]).bytes()}
    assert sem_arquivo(arqs, ()) == [(rel, fm.hash_caminho(anm))]
    assert not sem_arquivo(arqs, {fm.hash_caminho(anm)}) and not sem_arquivo(arqs | {anm: b''}, ())
    for k in originais_do_jogo():
        P = pj.Projeto(k.parent.name)
        rel = P.rel('principal', 'bin_anim')
        arqs = {rel: P.orig(rel).read_bytes()}
        falta = sem_arquivo(arqs, ())
        assert falta and not sem_arquivo(arqs, {h for _, h in falta})


def teste_batida_e_pose_do_golpe():
    """Deslizar sempre igual dá contraste 1; correr com batida, mais. Golpe que volta na hora não segura pose; o que congela, segura."""
    from forja import percepcao as p
    t = np.arange(60) / 30
    liso = np.stack([t, 0 * t, 0 * t], -1)[:, None]
    batida = np.stack([t + .12 * np.sin(2 * np.pi * 3 * t), 0 * t, 0 * t], -1)[:, None]
    assert abs(p.contraste(liso, 30) - 1) < .01 and p.contraste(batida, 30) > 1.4

    def mao(volta):
        x = np.interp(np.arange(40), [0, 8, 11, 11 + volta, 14 + volta], [0, 0, 1, 1, 0])
        return np.stack([x, 0 * x, 0 * x], -1)[:, None]
    a, b = (p.pose_do_golpe(mao(k), 30, 1.8) for k in (1, 14))
    assert a['pose'] < 120 and b['pose'] > 400 and a['varrida'] == b['varrida']
    assert p.pose_do_golpe(np.zeros((40, 1, 3)), 30, 1.8) is None


def teste_separar_descruza_os_apendices():
    """Duas cadeias que se atravessam deixam de se atravessar, com o mesmo comprimento e a raiz no lugar."""
    from forja import tecido as tc
    k = 8
    B, C = [np.eye(4)], []
    for l in (-1, 1):
        o = range(len(B), len(B) + k)
        for j in range(k):
            m = np.eye(4)
            m[:3, 3] = l * .15, .1 + .2 * j, 1.
            B.append(m)
        C.append(SimpleNamespace(ossos=list(o), ponta=np.array([l * .15, .1 + .2 * k, 1.]), pai=0))
    B = np.array(B)
    pai = [-1] + [0 if (i - 1) % k == 0 else i - 1 for i in range(1, len(B))]
    E = SimpleNamespace(bind=B, inv=np.linalg.inv(B), pai=np.array(pai), nomes=[f'o{i}' for i in range(len(B))])
    W = np.tile(B, (12, 1, 1, 1))
    for c, l in zip(C, (-1, 1)):                                                     # viradas uma para a outra: cruzam em X
        g = em_torno(rot((0, 0, 1), l * 22)[:3, :3], B[c.ossos[0], :3, 3])
        W[:, c.ossos] = g @ W[:, c.ossos]
    gr = ([0, 1], [.05, .05])
    assert tc.cruzamento(E, W, C, gr).max() > .03
    V = tc.separar(E, W, C, gr)
    assert tc.cruzamento(E, V, C, gr).max() < .015
    comp = lambda X, c: np.linalg.norm(np.diff(X[:, c.ossos][:, :, :3, 3], axis=1), axis=-1)
    for c in C:
        assert np.allclose(comp(V, c), comp(W, c), atol=.004) and np.allclose(V[:, c.ossos[0], :3, 3], W[:, c.ossos[0], :3, 3], atol=1e-3)


def teste_previa_da_tela_sem_buracos():
    """A prévia da câmera do jogo desenha superfície cheia (a de pontos saía granulada) e respeita a peça escondida."""
    from forja import percepcao as p
    V = np.array([[[-.5, 0, .2], [.5, 0, .2], [.5, 0, 1.6], [-.5, 0, 1.6]]], float)
    F, M = np.array([[0, 1, 2], [0, 2, 3]]), np.array([0, 0])
    uv, tex = np.array([[0, 1], [1, 1], [1, 0], [0, 0.]]), [np.full((8, 8, 3), 230, np.uint8)]
    a = p.pintar(V, F, M, uv, tex, 0, px=60)[0].min(-1) > 125
    x, y = np.flatnonzero(a.any(0)), np.flatnonzero(a.any(1))
    assert len(x) > 20 and a[y[1]:y[-1], x[1]:x[-1]].all()
    assert not (p.pintar(V, F, M, uv, tex, 0, px=60, visivel=np.zeros((1, 1), bool))[0].min(-1) > 125).any()


def teste_regua_de_efeito():
    """Bloco cheio sobrevive à erosão; feixe de fios, não."""
    from forja.regua_vfx import _erode
    cheio, fios = np.zeros((60, 60), bool), np.zeros((60, 60), bool)
    cheio[15:45, 15:45] = True
    fios[15:45, 15:45:4] = True
    assert _erode(cheio, 2).sum() / cheio.sum() > .7 and _erode(fios, 2).sum() == 0


def no_jogo():
    """Ida e volta dos arquivos dos projetos que existem nesta máquina."""
    for d in originais_do_jogo():
        ida_e_volta(pj.Projeto(d.parent.name))
        for x in list(d.rglob('*.scb'))[:6]:
            with tempfile.TemporaryDirectory() as t:
                fm.mover_scb(x, Path(t) / 'a.scb', fm.ler_scb(x)[0])
                assert (Path(t) / 'a.scb').read_bytes() == x.read_bytes()
        print('ok   ida e volta dos arquivos de', d.parent.name)


def teste_fisica_do_jogo_fica_na_malha_e_so_liga_onde_marcado():
    from types import SimpleNamespace as NS
    from forja import grafo
    C, H = fm.nu.Campo, fm.H
    skin = NS(entradas=[fm.Entrada(1, H('SkinCharacterDataProperties'), [C(H('skinMeshProperties'), 131, [], H('SkinMeshDataProperties'))])])
    for _ in range(2):                                      # duas vezes não duplica
        assert grafo.seguir_caminho(skin, [('T_2', 'T_3', dict(maximo=30))], so_nas_curvas=True) == 1
    topo = skin.entradas[0].dado
    assert [f.hash for f in topo] == [H('skinMeshProperties')]          # na raiz da ficha o jogo ignora
    m = fm.campo(topo[0], 'rigPoseModifierData').dado[0]
    assert fm.valor(m, 'mDefaultMaskName') == H('forja_parado') and fm.valor(m, 'mMaxBoneAngle') == 30
    nomes = ['Root', 'Peito', 'T_1', 'T_2', 'T_3']
    E = NS(pai=np.array([-1, 0, 1, 2, 3]), id=nomes.index, __len__=lambda: 5)
    E = type('E', (), {'pai': E.pai, 'id': staticmethod(nomes.index), '__len__': lambda s: 5})()
    cima = C(0, 131, [C(H('mWeightList'), 128, [0., 1.], item=10)], H('MaskData'))
    clipe = C(0, 131, [C(H('mAnimationResourceData'), 131, [C(H('mAnimationFilePath'), 16, 'a/x_run.anm')], H('AnimationResourceData'))], H('AtomicClipData'))
    anim = NS(entradas=[fm.Entrada(2, H('animationGraphData'), [C(H('mClipDataMap'), 134, [(H('Run'), clipe)], chave=17, item=130),
                                                               C(H('mMaskDataMap'), 134, [(H('cima'), cima)], chave=17, item=131)])])
    proj = NS(original=None)
    antes, grafo.caminhos = grafo.caminhos, lambda p: {}
    try:
        for _ in range(2):
            assert grafo.trilha(proj, anim, E, [('T_2', 'T_3')], ('run',)) == 1
    finally:
        grafo.caminhos = antes
    mascaras = {k: fm.valor(v, 'mWeightList') for k, v in fm.valor(anim.entradas[0], 'mMaskDataMap')}
    assert mascaras[H('cima')] == [0, 1, 1, 1, 1]                    # o osso novo herda do pai
    assert mascaras[H('forja_parado')] == [0] * 5 and [round(x, 2) for x in mascaras[H('forja_trilha')]] == [0, 0, 0, .2, .6]
    assert len(fm.valor(clipe, 'mEventDataMap')) == 1


def teste_efeito_novo_solto_por_clipe_e_evento_do_pai():
    """Sistema novo + chave + evento no clipe-pai: o filho herda; rodar de novo troca, não repete. Ossos de efeito ficam onde a Riot pôs."""
    from forja import efeitos as ef, grafo, vfx
    from forja.animacao import Animador
    C, H, NS = fm.nu.Campo, fm.H, SimpleNamespace
    mapa = C(H('resourceMap'), 134, [(H('Outro'), 7)], chave=17, item=132)
    skin = NS(entradas=[fm.Entrada(1, H('ResourceResolver'), [mapa])])
    for _ in range(2):
        caminho = vfx.criar(skin, 'X_Forma', [vfx.emissor('A', 'a.tex')], 'Characters/X/Particles')
        assert vfx.chave(skin, 'Forma', caminho) == 1
    assert [fm.valor(x, 'particleName') for x in ef.sistemas(skin)] == ['X_Forma']
    assert dict(mapa.dado) == {H('Outro'): 7, H('Forma'): H('characters/x/particles/x_forma')} and ef.sistemas(skin)[0].hash == H('characters/x/particles/x_forma')
    filho = C(0, 130, [], H('AtomicClipData'))
    pai = C(0, 130, [C(H('mClipNameList'), 128, [H('Filho')], item=17)], H('ParallelClipData'))
    anim = NS(entradas=[fm.Entrada(2, H('animationGraphData'), [C(H('mClipDataMap'), 134, [(H('Pai'), pai), (H('Filho'), filho)], chave=17, item=130)])])
    for _ in range(2):
        assert grafo.soltar_efeito(anim, 'Pai', 'Forma', 'Mao', 3) == 1
    ler, fm.ler_bin = fm.ler_bin, lambda p: anim
    try:
        pais = grafo.eventos_dos_pais(NS(rel=lambda *a: '', orig=str, novo=str))
    finally:
        fm.ler_bin = ler
    assert list(pais) == [H('Filho')] and [(fm.valor(e, 'mEffectKey'), fm.valor(e, 'mStartFrame')) for _, e in pais[H('Filho')]] == [(H('Forma'), 3.)]
    B = np.array([mover(np.array(p, float)) for p in ((0, 0, 1), (0, -1, 0))])
    E = NS(bind=B, inv=np.linalg.inv(B), nomes=['Quadril', 'Buffbone_Glb_Ground_Loc'], pai=np.array([-1, -1]), id=lambda x: x, descendentes=lambda i: [i], fk=lambda *b: np.tile(B, (4, 1, 1, 1)))
    a = Animador(E, (np.zeros((4, 2, 3)),) * 3).corpo_todo(graus=90., efeitos=False)
    assert np.allclose(a.W[:, 1], B[1]) and not np.allclose(a.W[:, 0], B[0])


def teste_coluna_de_duas_vertebras_gira_tudo():
    """Campeão antigo tem duas vértebras: o giro pedido é o que chega ao peito, com duas ou com três"""
    from forja.animacao import Animador
    for k in (2, 3):
        B = np.array([mover(np.array([0, 0, 1 + .2 * i])) for i in range(k)])
        E = SimpleNamespace(bind=B, inv=np.linalg.inv(B), nomes=[str(i) for i in range(k)], pai=np.arange(k) - 1, id=lambda x: x, descendentes=lambda i, k=k: list(range(i, k)), fk=lambda *b, B=B, k=k: np.tile(B, (2, 1, 1, 1)))
        a = Animador(E, (np.zeros((2, k, 3)),) * 3, dict(coluna=list(range(k)), quadril=[0, 0]))
        a._frente = lambda: np.tile(np.eye(3), (2, 1, 1))
        a.coluna(gira=30.)
        assert np.allclose(np.degrees(np.arctan2(a.W[:, -1, 1, 0], a.W[:, -1, 0, 0])), 30.)


def teste_portao_antes_de_mostrar():
    """`./f estado`: cada jeito conhecido de passar sem merecer fica barrado, e o caminho certo passa"""
    import contextlib, io, json, os, tempfile
    from forja import estado
    antes = estado.SKINS
    from PIL import Image

    def png(n):
        b = io.BytesIO()
        Image.new('RGB', (4, 4), (n, 0, 90)).save(b, 'PNG')
        return b.getvalue()

    def roda(*a):
        s = io.StringIO()
        with contextlib.redirect_stdout(s):
            try:
                estado.main(list(a))
            except SystemExit as e:
                return (e.code or 0) if not isinstance(e.code, str) else 1, s.getvalue() + str(e.code)
        return 0, s.getvalue()

    @contextlib.contextmanager
    def skin(fala='todo duro'):
        """Skin de duas etapas, construída, com pedido `andar` e prova registrada. -> (pasta, critica(...), constroi(...), põe(...))"""
        from unittest.mock import patch
        # Isola a votação. O cruzamento com o laudo técnico tem testes em teste_validacao.
        with tempfile.TemporaryDirectory() as t, patch('forja.portao.portao', return_value=([], [])):
            estado.SKINS = Path(t)
            p = Path(t) / 'x'; (p / 'trabalho/pacote').mkdir(parents=True)
            (p / 'skin.toml').write_text('etapas = ["01.py", "03.py"]'); (p / '01.py').write_text('import comum'); (p / '03.py').write_text('import clipes'); (p / 'clipes.py').write_text(''); (p / 'comum.py').write_text('')
            hora = [(p / 'comum.py').stat().st_mtime]

            def poe(f, dado=None):
                hora[0] += 1; f.write_bytes(png(0) if dado is None else dado); os.utime(f, (hora[0], hora[0]))

            def constroi(*etapas, inteira=True):
                poe(p / 'trabalho/pacote/a.anm')
                for e in etapas or ('01.py', '03.py'):
                    estado.construiu(p, e, estado.comeca(p, e), inteira)
                hora[0] += 1; os.utime(p / 'trabalho/pacote/a.anm', (hora[0] - 60, hora[0] - 60))      # a crítica é de agora: o pacote tem de ser mais velho

            def critica(*r, item='andar', cru=None):
                dados = json.loads(roda('rodada', 'x')[1])
                if not any(q == 'defeito_do_pedido' for q, _, _ in r) and any(x != 'nao_da_para_ver' for _, x, _ in r):
                    r = (*r, ('defeito_do_pedido', 'sim', 'visível'))
                dados.update(quem='teste', respostas=[dict(item=item, pergunta=q, resposta=x, quadros='6', onde=o, imagem='trabalho/i.png') for q, x, o in r])
                (p / 'trabalho/c.json').write_text(cru or '```json\n' + json.dumps(dados) + '\n```')
                k = roda('critica', 'x', str(p / 'trabalho/c.json')); (p / 'trabalho/c.json').unlink(); return k
            constroi(); roda('iniciar', 'x'); roda('pedido', 'x', 'andar', fala)
            poe(p / 'trabalho/i.png'); assert not roda('prova', 'x', 'andar', str(p / 'trabalho/i.png'), '--vi', vi)[0]
            yield p, critica, constroi, poe
    vi = 'quadro 6: o quadril já virou e o peito ficou para trás; quadro 10: a mão chega por último'
    pode = lambda: roda('pode', 'x')
    sim, nao = ('em_partes', 'sim', 'a'), ('em_partes', 'nao', 'b')
    try:
        with skin() as (p, critica, constroi, poe):
            assert 'sem crítica' in pode()[1]
            assert not critica(sim)[0] and not pode()[0], pode()
            assert 'já foi registrada' in critica(sim)[1]                                   # a mesma crítica não conta de novo
            assert not critica(nao)[0] and pode()[0]                                        # um contra um: trava
            assert roda('contesta', 'x', 'andar', 'em_partes', '--vi', 'está bom')[0] and roda('contesta', 'x', 'andar', 'rosto', '--vi', vi)[0]
            critica(('em_partes', 'sim', 'c')); assert not pode()[0] and 'discordam' in pode()[1]
            critica(('em_partes', 'nao', 'd')); assert pode()[0] and not roda('contesta', 'x', 'andar', 'em_partes', '--vi', vi)[0] and not pode()[0] and 'quem fez discorda' in pode()[1]
            assert not roda('veredito', 'x', 'andar', 'rejeitado', 'continua duro')[0] and 'sem prova' in pode()[1] and 'continua duro' in roda('situacao', 'x')[1]
            for f, txt in (('v.png', 'ficou bom'), ('texto.png', vi)):
                poe(p / 'trabalho' / f, b'oi' if f == 'texto.png' else png(1)); assert roda('prova', 'x', 'andar', str(p / 'trabalho' / f), '--vi', txt)[0]
        with skin() as (p, critica, constroi, poe):
            critica(('em_partes', 'nao_da_para_ver', 'escuro')); assert 'não conseguiu julgar' in pode()[1] and pode()[0]
            assert 'desconhecida' in critica(('pior_que_anterior', 'sim', ''))[1] and critica(cru='[1]')[0] and critica(cru='{"respostas": ["x"]}')[0]
            assert not critica(('pior_que_antes', 'sim', 'piorou'))[0] and 'pior_que_antes' in pode()[1]
        with skin() as (p, critica, constroi, poe):
            critica(('bracos', 'igual_ao_original', '')); assert not pode()[0] and 'o original faz igual' in pode()[1]
            poe(p / 'trabalho/i.png', png(2)); assert 'trocada' in pode()[1]
        with skin('os efeitos parecem a skin original') as (p, critica, constroi, poe):
            critica(('defeito_do_pedido', 'igual_ao_original', '')); assert pode()[0]        # aqui ser igual é o defeito
        with skin() as (p, critica, constroi, poe):
            critica(sim); (p / 'trabalho/pacote/.DS_Store').write_text(''); assert not pode()[0]
            (p / 'NOTAS.md').write_text('anotação'); assert not pode()[0]                        # anotação não é código
            (p / 'comum.py').write_text('a=1'); constroi('03.py'); s = pode()[1]
            assert 'antes da última mudança' in s and '--desde 01.py' in s, s                    # `comum` é da 01
            constroi('01.py', inteira=False); assert '--desde 01.py' in pode()[1]
            constroi('01.py'); assert '--desde 03.py' in pode()[1]                               # a 03 usa o que a 01 gravou
            constroi('03.py'); assert 'pacote não é' not in pode()[1]
            m = estado.comeca(p, '03.py'); assert '--desde 03.py' in pode()[1]                   # quebrou no meio: sem carimbo
            (p / 'clipes.py').write_text('c=1'); estado.construiu(p, '03.py', m); assert '--desde 03.py' in pode()[1]      # código mudou enquanto rodava
            constroi('03.py'); (p / 'trabalho/pacote/a.anm').unlink(); assert 'pacote não é' in pode()[1]
            constroi(); (p / 'dados').mkdir(); (p / 'dados/x.json').write_text('1'); assert 'pacote não é' in pode()[1]
            (p / '01.py').write_text('def ('); assert 'sintaxe' in pode()[1]
        with skin() as (p, critica, constroi, poe):                                             # um crítico, um voto: vale a pior resposta dele
            critica(nao, ('em_partes', 'sim', 'c'), ('em_partes', 'sim', 'd')); assert pode()[0]
            assert 'reprovou' in roda('contesta', 'x', 'andar', 'rosto', '--vi', vi)[1]
            assert not roda('contesta', 'x', 'andar', 'em_partes', '--vi', vi)[0] and not pode()[0]
            critica(('rosto', 'nao', 'e')); assert 'mesmo texto' in roda('contesta', 'x', 'andar', 'rosto', '--vi', vi)[1]
            for k in range(13):
                critica(('pes', 'sim', str(k)))
            assert 'rosto' in pode()[1] and pode()[0]                                            # o `nao` não some com críticas novas
            assert critica(cru='{"respostas": [{"item": "andar", "pergunta": ["pes"], "resposta": "sim", "quadros": "1"}]}')[0]
        with skin() as (p, critica, constroi, poe):
            roda('veredito', 'x', 'andar', 'aprovado', 'gostei')
            assert pode()[0] and 'aprovado sem laudo' in pode()[1], pode()                      # o voto do dono não supre a validação guardada
            (p / 'clipes.py').write_text('b=1'); constroi(); assert 'depois da aprovação' in pode()[1]
        with skin() as (p, critica, constroi, poe):
            for k in range(3):                                                              # três versões não liberam a queixa central
                (p / 'clipes.py').write_text(f'k={k}'); constroi(); poe(p / 'trabalho/i.png', png(3 + k))
                assert not roda('prova', 'x', 'andar', str(p / 'trabalho/i.png'), '--vi', vi)[0] and not critica(nao)[0]
                assert bool(pode()[0]) == (k < 2), (k, pode())
            assert not critica(('defeito_do_pedido', 'nao', 'persiste'))[0]
            roda('contesta', 'x', 'andar', 'defeito_do_pedido', '--vi', vi)
            assert pode()[0] and 'defeito_do_pedido' in pode()[1]
        with tempfile.TemporaryDirectory() as t:
            estado.SKINS = Path(t); assert 'Nenhuma skin' in roda('situacao')[1]
        assert all(map(estado.diz_pronto, ('Pronto! A skin já pode ser instalada', 'A skin está pronta.', 'Terminei a corrida.')))
        assert not any(map(estado.diz_pronto, ('A skin não está pronta', 'A corrida da skin ainda não está pronta.', 'Nenhum clipe está pronto.', 'já dá para ver, mas falta a corrida')))
        assert all(map(estado.SER_IGUAL.search, ('os efeitos parecem a skin original', 'parece o Zed original', 'ainda são os da Riot', 'só pintou')))
        assert not any(map(estado.SER_IGUAL.search, ('o rosto não está igual à foto', 'todo duro')))
    finally:
        estado.SKINS = antes


def teste_rosto_imprime_nomes_curtos_e_emenda():
    """O primeiro clipe tem prefixo de skin e os outros não. A transição conserva o nome e encontra o ciclo."""
    from forja import rosto
    from forja.decisao import exemplo
    from forja.esqueleto import Esqueleto, base_jogo
    with tempfile.TemporaryDirectory() as t:
        p = pj.Projeto(exemplo.criar(Path(t) / 'teste'))
        skl = p.orig('corpo.skl')
        cabeca = Esqueleto(skl).id('Head')
        sk = fm.acrescentar_ossos(skl, skl, [('Jaw', cabeca, base_jogo(mover([0, -.3, 1.])))])
        T, R, S = (np.tile(x, (3, 1, 1)) for x in sk.locais())
        for nome, fim in [('arraia_skin13_attack1_to_run', 15.), ('idle1_to_run', 0.), ('run', 0.)]:
            R[:, -1] = quat(rot((1, 0, 0), np.linspace(0, fim, 3)))
            fm.gravar_anm(p.orig(f'anim/{nome}.anm'), T, R, S, sk)
        a = SimpleNamespace(modelo='principal', clipes=['attack1_to_run', 'idle1_to_run', 'run'], fotos=0, exigir=False)
        with contextlib.redirect_stdout(io.StringIO()) as tela:
            rosto.rosto(p, a)
        linhas = tela.getvalue().splitlines()
        assert [x[:34].strip() for x in linhas[1:-1]] == a.clipes, linhas
        assert 'emenda a 15° do ciclo' in linhas[1] and linhas[-1] == '3 clipes, 1 com aviso', linhas


def teste_ritmo_do_jogo():
    """O tempo vem do mTickDuration do grafo, não do arquivo nem de 30 fixo; vídeo a 30 dobra ou pula quadro conforme o ritmo"""
    from forja import grafo
    assert grafo.em_trinta(5, 30.) == [0, 1, 2, 3, 4] and grafo.em_trinta(3, 15.) == [0, 0, 1, 2, 2] and grafo.em_trinta(11, 50.)[-1] == 10 and len(grafo.em_trinta(11, 50.)) == 7


def teste_sem_pares_de_colisao_nao_aprova():
    """Projeto sem `pares`: a tabela vazia não pode passar por aprovação. Em `revisar` os pares do corpo vêm da anatomia (teste_varredura)."""
    from forja import imagens
    try:
        imagens.colisao(SimpleNamespace(cfg={'colisao': {'pares': [], 'partes': {}}}), SimpleNamespace(clipes=[], modelo='x'))
        raise AssertionError('passou')
    except SystemExit as e:
        assert e.code == imagens.SEM_PARES


def teste_colisao_com_as_partes_prontas_do_corpo():
    """`./f colisao` só conhecia a parte declarada: o par ["capa", "perna"], do exemplo do próprio skin.toml, caía em KeyError. Braço, perna, canela, cabeça e tronco vêm da anatomia, como na varredura."""
    import contextlib
    import io
    import json
    import shutil
    from unittest.mock import patch
    from forja import imagens
    from forja.esqueleto import base_jogo, para_jogo
    from testes.teste_cena_validacao import _caixa
    from testes.teste_integral import boneco as pessoa, grava, joelho
    linhas = (pj.RAIZ / 'modelos/skin/skin.toml').read_text(encoding='utf8').splitlines()
    k = linhas.index('# [colisao]')
    exemplo = '\n'.join(l[2:] for l in linhas[k:k + 4])                                   # como o dono faria: tirar o "# "
    assert 'pares = [["capa", "perna"]]' in exemplo and 'ossos = "cape"' in exemplo

    def blender(script, trabalho, pasta, cena=None):
        r = {}
        for c, npz in trabalho['clipes'].items():
            with np.load(npz) as d:
                r[c] = {f'{a} x {b}': [len(d['f_' + a]) + len(d['f_' + b])] * len(d['P']) for a, b in trabalho['pares']}
        Path(trabalho['saida']).write_text(json.dumps(r))

    def tabela(p, toml):
        (p / 'skin.toml').write_text(base + toml)
        with patch.object(imagens, 'rodar_blender', blender), contextlib.redirect_stdout(io.StringIO()) as s, contextlib.redirect_stderr(io.StringIO()) as e:
            imagens.colisao(pj.Projeto(p), SimpleNamespace(clipes=['run'], modelo='principal', passo=20))
        for d in (p / 'trabalho').glob('colisao_*'):                                       # é uma por processo, e aqui o comando roda mais de uma vez
            shutil.rmtree(d)
        return s.getvalue() + e.getvalue()

    with tempfile.TemporaryDirectory() as t:
        P, E = pessoa(Path(t) / 'a')
        p, base = P.pasta, (P.pasta / 'skin.toml').read_text() + '\n'
        grava(P, E, joelho()(E), 'orig')
        fm.acrescentar_ossos(P.orig('corpo.skl'), P.saida('corpo.skl'), [('Cape_01', E.id('Neck'), base_jogo(mover(np.array([0, .2, 1.2]))))])
        d = fm.ler_skn(P.orig('corpo.skn'))
        x, f = _caixa(np.array([0, .2, 1.]), (.2, .02, .3))
        w = np.zeros(8, d['v'].dtype)
        w['p'], w['b'][:, 0], w['w'][:, 0] = para_jogo(x), len(E.nomes), 1
        fm.gravar_skn(P.saida('corpo.skn'), [*d['subs'], ('capa', len(d['v']), 8, len(d['idx']), 36)], np.r_[d['idx'], (f[:, ::-1].ravel() + len(d['v'])).astype(d['idx'].dtype)], np.r_[d['v'], w])
        linha = next(l for l in tabela(p, exemplo).splitlines() if 'capa x perna' in l)
        assert linha.split()[-3:] == ['-', '100%', '36.0'], linha                          # 12 faces da capa, 24 dos pés; o original não tem capa
        assert '100%' in next(l for l in tabela(p, '[colisao]\npares = [["braco", "perna"]]').splitlines() if 'braco x perna' in l)
        assert 'capa: nenhuma face' in tabela(p, exemplo.replace('"cape"', '"manto"')), 'padrão que não acha osso nenhum não pode sair como "sem colisão"'
        try:
            tabela(p, '[colisao]\npares = [["saia", "perna"]]')
            raise AssertionError('passou')
        except SystemExit as e:
            assert all(x in str(e) for x in ('saia', '[colisao.partes.saia]', 'braco', 'cabeca', 'canela', 'perna')), e


def teste_exemplo_de_malha_roda():
    """`modelos/exemplo/01_malha.py` é o que se copia para pôr a primeira peça nova: roda inteiro num esqueleto sintético, e o que era da Riot não muda."""
    import shutil
    import subprocess
    import sys
    from forja.esqueleto import Esqueleto, para_jogo
    from testes.teste_cena_validacao import _caixa
    from testes.teste_integral import boneco as pessoa
    with tempfile.TemporaryDirectory() as t:
        P, E = pessoa(Path(t) / 'a')
        d = fm.ler_skn(P.orig('corpo.skn'))
        x, f = _caixa(np.array([0, 0, 1.75]), (.04, .1, .1))
        w = np.zeros(8, d['v'].dtype)
        w['p'], w['b'][:, 0], w['w'][:, 0], w['uv'] = para_jogo(x), E.id('Head'), 1, .5          # a cabeça da pessoa sintética está pendurada no pescoço: o exemplo pede pele em `Head`
        fm.gravar_skn(P.orig('corpo.skn'), [*d['subs'], ('cabeca', len(d['v']), 8, len(d['idx']), 36)], np.r_[d['idx'], (f[:, ::-1].ravel() + len(d['v'])).astype(d['idx'].dtype)], np.r_[d['v'], w])
        for nome in ('comum.py', '01_malha.py'):
            shutil.copy(pj.RAIZ / 'modelos/exemplo' / nome, P.pasta)
        r = subprocess.run([sys.executable, '-B', str(P.pasta / '01_malha.py')], capture_output=True, text=True, cwd=pj.RAIZ, env=os.environ | dict(FORJA_PROJETO=str(P.pasta), PYTHONPATH=str(pj.RAIZ)))
        assert r.returncode == 0 and 'mecha de brasa' in r.stdout, r.stderr[-600:]
        E1 = Esqueleto(P.novo('corpo.skl'))
        assert E1.nomes == [*E.nomes, 'Brasa'] and E1.pai[-1] == E.id('Head') and np.allclose(E1.bind[:-1], E.bind, atol=1e-4), 'osso novo no fim, os outros no lugar'
        a, b = ml.Malha(P.orig('corpo.skn'), E), ml.Malha(P.novo('corpo.skn'), E1)
        nova = (b.b == E1.id('Brasa')) & (b.w > 0)
        nova = nova.any(1)
        assert 40 < nova.sum() == len(b.p) - len(a.p) and np.allclose(b.w.sum(1), 1, atol=.02)
        assert np.array_equal(np.unique(np.round(b.p[~nova], 4), axis=0), np.unique(np.round(a.p, 4), axis=0)), 'a malha da Riot fica como estava'
        u0, v0, u1, v1 = .004, .096, .031, .150
        assert (b.uv[nova] >= [u0 - 1e-3, v0 - 1e-3]).all() and (b.uv[nova] <= [u1 + 1e-3, v1 + 1e-3]).all(), 'a peça inteira pinta no canto livre'


def teste_serpentear_acerta_o_alvo_sem_esticar():
    E = type('E', (), {})()
    E.bind = np.tile(np.eye(4), (6, 1, 1))
    E.bind[:, :3, 3] = [[0, 0, 1 + .5 * i] if i < 3 else [0, .5 * (i - 2), 2] for i in range(6)]
    E.inv = np.linalg.inv(E.bind)
    n, c = 30, tc.Cadeia(list(range(6)), np.array([0, 2., 2.]))
    W, T = np.tile(E.bind, (n, 1, 1, 1)), np.tile([.4, -1.5, .8], (n, 1))
    V = tc.serpentear(E, W, [c], [(T, np.clip(np.arange(n) / 5, 0, 1))], ciclo=False, chao=None)
    ponta = (V[:, 5] @ E.inv[5] @ np.r_[c.ponta, 1])[:, :3]
    X = np.concatenate([V[:, :, :3, 3], ponta[:, None]], 1)
    assert np.abs(ponta[10:20] - T[0]).max() < .02
    assert np.allclose(np.linalg.norm(np.diff(X, axis=1), axis=-1), .5) and np.allclose(X[:, 0], [0, 0, 1])
    assert tc.medir_forma(X)['forma'] > 2


def teste_qualidade_do_movimento():
    """Golpe que segura e estala tem mais `estalo`; tremor piora suavidade e arco; tentáculo agitado tira o mando do corpo; ponta cravada não conta."""
    from forja import qualidade as Q
    nomes = ['RootUpper', 'Spine3', 'Head', 'L_Elbow', 'L_Hand', 'R_Elbow', 'R_Hand', 'L_KneeLower', 'R_KneeLower', 'L_Foot', 'R_Foot', 'Cauda_1', 'Cauda_2', 'Cauda_3']
    p0 = np.array([(0, 0, 1), (0, 0, 1.4), (0, 0, 1.8), (.3, 0, 1.2), (.4, 0, 1), (-.3, 0, 1.2), (-.4, 0, 1), (.1, 0, .5), (-.1, 0, .5), (.1, 0, 0), (-.1, 0, 0), (0, .3, 1.4), (0, .6, 1.4), (0, .9, 1.4)], float)

    class E:
        pai, bind = [-1, 0, 1, 1, 3, 1, 5, 0, 0, 7, 8, 1, 11, 12], np.tile(np.eye(4), (14, 1, 1))
        __len__ = lambda s: 14
    E.nomes, E.bind[:, :3, 3] = nomes, p0
    e, n = E(), 40
    assert Q.soltas(e) == [[11, 12, 13]]

    def clipe(curva, cauda=0., ruido=0.):
        W = np.tile(np.eye(4), (n, 14, 1, 1))
        W[..., :3, 3] = p0
        for o, k in ((2, .3), (4, 1.), (6, .7), (3, .5)):
            a = np.pi * curva
            W[:, o, :3, 3] += k * np.stack([.3 * np.sin(a), -np.sin(a / 2), .3 * np.cos(a)], -1)
        W[:, 11:, 2, 3] += cauda * np.sin(np.arange(n))[:, None]
        W[:, :7, :3, 3] += np.random.default_rng(1).normal(0, ruido, (n, 7, 3))
        return Q.medir(e, W, 30, [[11, 12, 13]])[0]
    t = np.arange(n, dtype=float)
    s = lambda a, b: (lambda u: u * u * (3 - 2 * u))(np.clip((t - a) / (b - a), 0, 1))
    estala, morno = clipe(s(8, 14)), clipe(s(0, 39))
    assert estala['estalo'] > 2 * morno['estalo'] and estala['contraste'] > morno['contraste']
    treme = clipe(s(8, 14), ruido=.02)
    assert treme['liso'] < estala['liso'] - .5 and treme['quebra'] > estala['quebra'] + 15
    assert clipe(s(8, 14), cauda=.3)['mando'] < .4 < estala['mando']
    faixa = {'golpe': {k: (.4 * abs(v), v, 1.5 * abs(v)) for k, v in estala.items()}}
    assert Q.nota(estala, estala, 'golpe', faixa)[0] > 95 > 80 > Q.nota(treme, estala, 'golpe', faixa)[0]


def teste_virar_com_peso():
    """O clipe Turn: contraria o giro no começo, some no fim, a cabeça sai quase no destino, e entra no grafo como trilha aditiva."""
    from types import SimpleNamespace as NS
    from forja import virada
    from forja.esqueleto import base_interna, rot, trs
    C, H = fm.nu.Campo, fm.H

    class E:
        bind, nomes = np.tile(rot((1, 0, 0), 30), (4, 1, 1)), ['Raiz', 'Cabeca', 'Cauda_1', 'Cauda_2']
        id = nomes.index
        __len__ = lambda s: 4
    E.bind = np.tile(np.eye(4), (4, 1, 1)); E.bind[:, :3, :3] = rot((1, 0, 0), 30)
    guina = lambda R: np.degrees(np.arctan2(R[1, 0] - R[0, 1], R[0, 0] + R[1, 1]))
    for v in (-90, 90):
        Tr, q, S = virada.diferenca(E(), v, 'Raiz', [('Cabeca', 1.)], [['Cauda_1', 'Cauda_2']])
        B = E.bind[0, :3, :3]
        G = B @ base_interna(trs(Tr, q, S))[..., :3, :3] @ B.T
        fica = virada.MEDIDO['peito'] * virada.FORMA['peito'][0] * np.sign(v)                    # valor negativo = curva para a esquerda (+X): o corpo fica em -Z
        assert abs(guina(G[0, 0]) - fica) < .5 and abs(guina(G[0, 0] @ G[0, 1])) < .5
        assert abs(guina(G[1, 0] @ G[1, 2] @ G[1, 3])) > abs(guina(G[1, 0])) + 30                # a ponta do que pende atrasa mais que o corpo
        assert np.allclose(G[-1], np.eye(3), atol=1e-6) and np.sign(guina(G[4, 3])) == np.sign(v) and not Tr.any()
        assert np.allclose(G[:, 0, 2, 2], 1)                                                      # não deita sem pedir...
        G = B @ base_interna(trs(*virada.diferenca(E(), v, 'Raiz', inclina=16.)))[..., :3, :3] @ B.T
        assert abs(np.degrees(np.arccos(G[:, 0, 2, 2].min())) - 16) < .5 and G[3, 0, 0, 2] * v < 0      # ...e, pedindo, deita para DENTRO da curva
    _, q, _ = virada.diferenca(E(), 0, 'Raiz', [('Cabeca', 1.)], [['Cauda_1', 'Cauda_2']])
    assert np.allclose(q, [0, 0, 0, 1])
    arq = C(H('mAnimationResourceData'), 131, [C(H('mAnimationFilePath'), 18, 1)], 1)
    par = C(0, 130, [C(H('mTrackDataName'), 17, 5), arq], H('AtomicClipData'))
    b = NS(entradas=[fm.Entrada(2, H('animationGraphData'), [C(H('mClipDataMap'), 134, [(H('Parado'), par)], chave=17, item=130),
                                                             C(H('mTrackDataMap'), 134, [], chave=17, item=131)])])
    assert virada.por_no_grafo(b, {v: virada.arquivo(v) for v in (-90, 0, 90)}, 'Parado') == 3
    m, t = (dict(fm.valor(b.entradas[0], k)) for k in ('mClipDataMap', 'mTrackDataMap'))
    assert fm.valor(t[H('Turn')], 'mBlendMode') == 2 and [fm.valor(p, 'mValue') for p in fm.valor(m[H('Turn')], 'mParametricPairDataList')] == [-90, None, 90]
    assert virada.separar('run@-90') == ('run', -90) and virada.separar('spell1_-90') == ('spell1_-90', 0)      # o Q tem clipe com ângulo no nome


def teste_passagens_na_fase():
    """Entrar num ciclo e trocar de ciclo: acaba no quadro 0 do destino, sem tranco, com a passada contínua."""
    from forja.animacao import entrar_no_ciclo, entre_ciclos
    from forja.esqueleto import quat, rot

    def ciclo(n, amp, k=3):
        a = amp * np.sin(2 * np.pi * np.arange(n) / (n - 1))
        R = quat(np.stack([rot((1, 0, 0), a * (j + 1) / k) for j in range(k)], 1)[..., :3, :3])
        return np.zeros((n, k, 3)), R, np.ones((n, k, 3))
    ang = lambda R: np.degrees(2 * np.arctan2(R[..., 0], R[..., 3]))
    A, B = ciclo(29, 30), ciclo(21, 45)
    x, fim = ang(entre_ciclos(A, B, 35)[1])[:, 2], ang(B[1])[:, 2]
    assert abs(x[-1] - fim[0]) < .01 and abs((x[-1] - x[-2]) - (fim[-1] - fim[-2])) < .6            # chega no quadro 0 e já na velocidade dele
    assert np.abs(np.diff(x)).max() < 1.1 * np.abs(np.diff(fim)).max()                              # nenhum quadro pula mais que a própria corrida
    parado = np.zeros((20, 3, 3)), np.tile([0, 0, 0, 1.], (20, 3, 1)), np.ones((20, 3, 3))
    _, R, _ = entrar_no_ciclo(*parado, B, 4, 14, [0])
    assert np.allclose(R[:4], [0, 0, 0, 1]) and np.allclose(ang(R)[-6:, 2], fim[-6:], atol=.01) and np.allclose(ang(R)[-6:, 0], ang(B[1])[-6:, 0], atol=.01)


def teste_mando_do_corpo():
    """O apêndice obedece ao peito: gira o que o peito gira, a raiz antes da ponta; peito parado, só a vontade própria."""
    from forja import tecido as tc
    from forja.esqueleto import rot
    n = 61
    g = 20 * np.sin(2 * np.pi * np.arange(n) / (n - 1))
    R, p = rot((0, 0, 1), g)[:, :3, :3], np.zeros((n, 3))
    m = tc.mando_do_corpo(R, p, [1, -1], ciclo=True, carrega=(1., 1.5), chega=(33, 200), vontade=0.)
    assert np.allclose(np.degrees(m['giro'][:, 2]), g, atol=1.) and np.allclose(m['chega'], (1, 6), atol=.1)
    assert np.corrcoef(m['vivo'][0][:, 1], m['vivo'][1][:, 1])[0, 1] < 0                             # lados opostos se espelham
    quieto = tc.mando_do_corpo(np.tile(np.eye(3), (n, 1, 1)), p, [1], ciclo=True, vontade=0.)
    assert np.abs(quieto['giro']).max() < 1e-6 and np.abs(quieto['vivo'][0]).max() < 1e-6


def teste_estudo():
    """As contas do estudo: percentil com peso, tempo que escorrega, categoria pelo nome e cadeia contada em letras."""
    from forja import estudo as e
    assert abs(e.percentis([1, 2, 3, 100], [1, 1, 1, 0.001], (50,))[0] - 2) < .1
    a = np.sin(np.linspace(0, 6, 32)) + 1
    assert e.dtw(a, a) == 0 and e.dtw(a, np.roll(a, 2)) < np.abs(a - np.roll(a, 2)).mean() and e.dtw(a, a[::-1]) > .05
    assert [e.categoria(x) for x in ('Run_Haste_In', 'Attack1_To_Run', 'idle3', 'run_homeguard_idlein', 'Spell3', 'Turn')] == ['entra_na_corrida', 'sai_do_ataque', 'parado_variante', 'sai_da_corrida', 'magia', 'virada']

    k = 'peito: atraso (°)'
    r = e._por_angulo({-90: {k: 40.}, 90: {k: 40.}, 180: {k: 54.}})                   # entre dois clipes o motor mistura em linha reta; sem clipe de 180 para um lado, vale o outro
    assert abs(r[45][k] - 20) < 1e-6 and abs(r[135][k] - 47) < 1e-6 and abs(r[180][k] - 54) < 1e-6

    class E:
        nomes, pai = ['Root', 'pelvis', 'tail', 'tail_b', 'tail_c', 'tail_d'], [-1, 0, 1, 2, 3, 4]
        bind = np.tile(np.eye(4), (6, 1, 1))
        __len__ = lambda s: 6
    E.bind[:, 1, 3] = np.arange(6) * .2
    assert e.correntes(E()) == [([2, 3, 4, 5], 1)]


def teste_dorso_de_lado():
    """Inclinação das costas vista de lado: ângulo, arco e velocidade de um balanço conhecido (30 +- 5 graus, 2 por segundo)."""
    from forja import percepcao as p
    f = 2 * np.pi * np.arange(61) / 30
    a = np.radians(30 + 5 * np.sin(2 * f / 2))
    r = p.dorso(np.zeros((61, 3)), np.stack([0 * a, -np.sin(a), np.cos(a)], -1), 30.)
    assert abs(r['media'] - 30) < .3 and abs(r['arco'] - 10) < .5 and abs(r['vel'] - 5 * 2 * np.pi) < 2


def teste_esticar():
    """O membro estica o que foi pedido no quadro pedido, volta a 100% e não mexe nos outros."""
    from forja import deforma as df
    nomes = ['Root', 'RootUpper', 'Spine1', 'Spine2', 'Spine3', 'Neck', 'Head'] + [f'{l}_{x}' for l in 'LR' for x in ('Shoulder', 'Elbow', 'Hand', 'Hip', 'KneeLower', 'Foot', 'Toe')]
    pai = [-1, 0, 1, 2, 3, 4, 5] + [4, 7, 8, 1, 10, 11, 12] + [4, 14, 15, 1, 17, 18, 19]
    n, loc = 12, np.random.default_rng(1).uniform(.1, .3, (len(nomes), 3))

    class E:
        bind = np.tile(np.eye(4), (len(nomes), 1, 1))
        id = staticmethod(nomes.index)
    E.nomes, E.pai = nomes, np.array(pai)

    def mundo(T):
        W = np.tile(np.eye(4), (len(T), len(nomes), 1, 1))
        for i, p in enumerate(pai):
            W[:, i, :3, 3] = T[:, i] + (W[:, p, :3, 3] if p >= 0 else 0)
        return W
    E.bind = mundo(loc[None])[0]
    T = np.repeat(loc[None], n, 0)
    m = df.medir(E, mundo(df.esticar(E, T, {'braco_r': [(3, 1.), (5, 1.5), (7, 1.)], 'perna_l': [(1, 1.), (4, 1.3), (6, 1.)], 'tronco': [(2, 1.), (5, 1.2), (8, 1.)]})))
    assert abs(m['braco_r'][5] - 1.5) < 1e-6 and abs(m['braco_r'][8] - 1) < 1e-6 and abs(m['antebraco_r'] - 1).max() < 1e-6 and abs(m['braco_l'] - 1).max() < 1e-6
    assert abs(m['coxa_l'][4] - 1.3) < 1e-6 and abs(m['canela_l'][4] - 1.3) < 1e-6 and abs(m['tronco'][5] - 1.2) < 1e-6


def teste_dorso_por_quadro():
    """Bacia a 20 e peito a -30 graus: o arco dá -50, e o sinal é + para a frente."""
    from forja import dorso
    from forja.esqueleto import rot
    nomes = ['RootUpper', 'Spine1', 'Spine2', 'Spine3', 'Neck']

    class E:
        id = staticmethod(nomes.index)
        inv = bind = np.tile(np.eye(4), (5, 1, 1))
    E.nomes = nomes
    E.bind = E.bind.copy()
    E.bind[:, 2, 3] = np.arange(5) * .1
    E.inv = np.linalg.inv(E.bind)
    W = np.repeat(E.bind[None], 4, 0)
    W[:, 0, :3, :3], W[:, 3, :3, :3] = rot((1, 0, 0), np.full(4, 20.)), rot((1, 0, 0), np.full(4, -30.))
    r = dorso.curvas(E, W)
    assert abs(r['bacia'] - 20).max() < 1e-6 and abs(r['arco'] + 50).max() < 1e-6 and abs(r['comprimento'] - 100).max() < 1e-6
    E.nomes = ['Root', 'Spine1', 'Spine2', 'Neck']                              # Annie: sem RootUpper nem Spine3
    assert dorso.costas(E) == (['Root', 'Spine1', 'Spine2', 'Neck'], 'Spine2')
    assert (-r['peito'] > 0).all() and (rot((1, 0, 0), np.array([20.]))[0] @ [0, 0, 1])[1] < 0


def teste_arcos():
    """Direção que balança 20 graus: o arco e a velocidade saem certos, e parado dá zero."""
    from forja import arcos as ar
    t = np.arange(61) / 30
    a = np.radians(10 * np.sin(2 * np.pi * t))
    r = ar._passa(np.stack([0 * a, np.sin(a), np.cos(a)], -1), 30., True)
    assert abs(r['arco'] - 20) < 1 and abs(r['vel'] - 10 * 2 * np.pi) < 4
    assert ar._passa(np.tile([0., 0, 1], (20, 1)), 30., False)['arco'] < 1e-3


def teste_nomes_ordem_e_indice_refeito():
    """Hash com dois nomes: vale a ordem pedida. Dicionário trocado: o índice é refeito."""
    from forja import nomes
    with tempfile.TemporaryDirectory() as d:
        t = Path(d)
        (t / 'hashes.bintypes.txt').write_text('0000000a Tipo\n0000000a Segundo\n', encoding='utf8')
        (t / 'hashes.binfields.txt').write_text('0000000a Campo\n0000000b Seed \n', encoding='utf8')
        ordem = ('hashes.binfields.txt', 'hashes.bintypes.txt')
        assert nomes.procurar(t, 10, ordem) == ['Campo', 'Tipo'] and nomes.procurar(t, 10, ordem[::-1]) == ['Tipo', 'Campo']
        assert nomes.procurar(t, 11, ordem) == ['Seed '] and nomes.procurar(t, 12, ordem) == []
        (t / 'hashes.binfields.txt').write_text('0000000c Novo\n', encoding='utf8')
        nomes.fechar(t)                                                        # processo novo
        assert nomes.procurar(t, 12, ordem) == ['Novo'] and nomes.procurar(t, 10, ordem) == ['Tipo']
        nomes.fechar(t)
        assert (os.getpid(), str(t)) not in nomes._abertos


def teste_nomes_hash_acima_de_2_63():
    """O hash de arquivo do WAD tem 64 bits e o inteiro do SQLite tem sinal: o do grafo da Annie derrubava `./f inspecionar --eventos`. Procurar um deles não refaz a base que já está no disco."""
    from forja import nomes
    grande, beirada = 16871496946633208006, (1 << 63) - 1
    with tempfile.TemporaryDirectory() as d:
        pasta = Path(d)
        procura = lambda h: nomes.procurar(pasta, h, nomes.ARQUIVOS)
        dic, base = pasta / nomes.ARQUIVOS[3], pasta / 'nomes.sqlite'
        dic.write_text('ffffffff Curto\n', encoding='utf8')
        assert procura(0xffffffff) == ['Curto']
        nomes.fechar(pasta)
        antes = base.read_bytes(), base.stat().st_mtime_ns
        assert procura(grande) == [] and (base.read_bytes(), base.stat().st_mtime_ns) == antes
        nomes.fechar(pasta)
        dic.write_text(f'{grande:016x} Arquivo\n{beirada:016x} Beirada\nffffffff Curto\n', encoding='utf8')
        assert [procura(h) for h in (grande, np.uint64(grande), beirada, 0xffffffff, grande - 1, -5)] == [['Arquivo'], ['Arquivo'], ['Beirada'], ['Curto'], [], []]
        assert sorted(nomes.chaves(pasta, nomes.ARQUIVOS)) == [0xffffffff, beirada, grande]
        nomes.fechar(pasta)


def teste_nomes_fecha_ao_sair():
    """O encerramento normal do interpretador também libera o índice persistente."""
    import subprocess
    import sys
    with tempfile.TemporaryDirectory() as d:
        codigo = ('import sys; from forja import nomes; '
                  'nomes.procurar(sys.argv[1], 10, nomes.ARQUIVOS)')
        r = subprocess.run([sys.executable, '-B', '-Walways::ResourceWarning', '-c', codigo, d],
                           cwd=pj.RAIZ, capture_output=True, text=True, check=True)
        assert 'ResourceWarning' not in r.stderr and 'Exception ignored' not in r.stderr, r.stderr


def teste_nomes_numpy_mapeamento_e_pasta_somente_leitura():
    from collections.abc import Mapping
    from unittest.mock import patch
    from forja import estudo, nomes
    with tempfile.TemporaryDirectory() as d:
        pasta = Path(d)
        h = np.uint32(3829795124)
        (pasta / estudo.CLASSES[1]).write_text(f'{h:08x} AFKDetection2\n00000001 dois nomes\n')
        with patch.object(estudo, 'hashes', lambda f: pasta/f), patch.object(nomes, '_criar', side_effect=PermissionError):
            tabela = estudo._NomesBin()
            assert tabela.get(h) == tabela[int(h)] == 'AFKDetection2'
            assert isinstance(tabela, Mapping) and len(tabela) == 1 and list(tabela) == [int(h)]
            assert h in tabela and 1 not in tabela and tabela.get(1, 'ausente') == 'ausente'
            assert not (pasta/'nomes.sqlite').exists()
            nomes.fechar(pasta)


def teste_nomes_mesmo_tamanho_e_horario():
    from forja import nomes
    with tempfile.TemporaryDirectory() as d:
        pasta = Path(d)
        p = pasta / nomes.ARQUIVOS[0]
        p.write_text('00000001 Antes\n')
        s = p.stat()
        assert nomes.procurar(pasta, 1, nomes.ARQUIVOS) == ['Antes']
        outro = pasta / 'outro'
        outro.write_text('00000001 Agora\n')
        os.utime(outro, ns=(s.st_atime_ns, s.st_mtime_ns))
        outro.replace(p)
        assert nomes.procurar(pasta, 1, nomes.ARQUIVOS) == ['Antes']
        nomes.fechar(pasta)
        assert nomes.procurar(pasta, 1, nomes.ARQUIVOS) == ['Agora']
        nomes.fechar(pasta)


def teste_cinematica_nomes_proprios():
    from forja import estudo
    nomes = ['Root', 'Torso_A', 'Eyeball', 'L_Arm15', 'R_Arm15', 'L_Arm8', 'R_Arm8']
    bind = np.tile(np.eye(4), (7, 1, 1))
    bind[2, 2, 3] = 1
    e = SimpleNamespace(nomes=nomes, bind=bind, pai=np.arange(7)-1)
    w = np.tile(bind, (12, 1, 1, 1))
    w[:, 3, 0, 3] = np.arange(12) * .01
    r, sinais = estudo.cinematica(e, w, 10, [])
    assert r['partes']['maoE']['vel'] == 10 and r['partes']['maoD']['vel'] == 0
    assert r['quadril_vel'] == 0 and r['s'] == 1.1 and sinais == []
    longo = np.tile(bind, (261, 1, 1, 1))
    longo[:, 0, :3, :3] = rot((0, 0, 1), np.linspace(0, 180, 261))[:, :3, :3]
    partes = estudo.cinematica(e, longo, 30, [])[0]['partes']
    assert partes['quadril']['arco'] == 180 and partes['maoD']['arco'] == 0
    motivos = []
    w[-1, 0, 0, 3] = 11
    assert estudo.cinematica(e, w, 10, [], motivos=motivos) is None and '11.000 m' in motivos[-1]
    w[:, :, :3, 3] = 0
    assert estudo.cinematica(e, w, 10, [], motivos=motivos) is None and 'aditivo' in motivos[-1]


def teste_trilha_aditiva_no_seletor_e_na_folha():
    from forja import estudo
    C, H = fm.nu.Campo, fm.H
    def folha(arq, trilha):
        recurso = C(H('mAnimationResourceData'), 131, [C(H('mAnimationFilePath'), 16, arq)], 1)
        return C(0, 131, [recurso, C(H('mTrackDataName'), 17, trilha)], 1)
    trilha = C(0, 131, [C(H('mBlendMode'), 3, 2)], 1)
    entrada = SimpleNamespace(dado=[SimpleNamespace(hash=H('mTrackDataMap'), dado=[(99, trilha)])])
    seletor = C(0, 131, [C(H('mTrackDataName'), 17, 99), C(H('mClipName'), 17, 2)], 1)
    clipes = {1: seletor, 2: folha('a', 0), 3: folha('b', H('Additive')), 4: folha('c', 0)}
    assert estudo._arquivos_aditivos(clipes, entrada) == {fm.hash_caminho('a'), fm.hash_caminho('b')}


def teste_versoes_das_medidas_e_dos_padroes():
    import json
    import warnings
    from unittest.mock import patch
    from forja import estudo
    with tempfile.TemporaryDirectory() as d, patch.object(estudo, 'PASTA', Path(d)), patch.object(estudo, 'PADROES', Path(d)/'p.json'):
        pasta = Path(d)/'medidas'
        pasta.mkdir()
        for v in (4, 5, estudo.VERSAO):
            (pasta/f'{v}.json').write_text(json.dumps(dict(tentado=v, conjunto=str(v), clipes={'a': dict(cat='magia', cadeias=[])})))
        (Path(d)/'sistema.json').write_text('{"misturas": {}}')
        with warnings.catch_warnings(record=True) as avisos, patch('forja.projeto.paralelo', return_value=[]):
            warnings.simplefilter('always')
            estudo.padroes()
            assert '4 (1)' in str(avisos[-1].message) and '5 (1)' in str(avisos[-1].message)
            avisos.clear()
            dados = estudo._ler_padroes()
            assert dados['versao'] == estudo.VERSAO and dados['clipes'] == 3 and len(avisos) == 1
            estudo.PADROES.write_text('{}')
            estudo._ler_padroes()
            assert 'desconhecida' in str(avisos[-1].message)
            avisos.clear()
            estudo.PADROES.write_text(json.dumps(dict(versao=estudo.VERSAO, versoes_extracao={estudo.VERSAO: 1})))
            estudo._ler_padroes()
            assert not avisos


def teste_contato_reusa_a_grade():
    from forja import contato
    C = np.zeros((1, 1, 3))
    N = np.array([[[1., 0, 0]]])
    P = np.array([[[-.125, 0, 0]]])
    pele = SimpleNamespace(casca=lambda *_: (C.copy(), N.copy()), visto=lambda *_: np.ones((1, 1), bool),
                           sub=np.zeros(1, int), m=SimpleNamespace(nomes=[]))
    corpo = contato.Corpo(pele, None, np.arange(1))
    assert corpo.medir(P)[1].item() == .125
    grade = corpo._grades[0]
    assert corpo.medir(P)[1].item() == .125 and corpo._grades[0] is grade
    recorte = corpo.recorte(slice(None))
    recorte._volumes[0][0][:] += 1                                                             # cópia: mexer nela não muda o dono
    assert corpo.medir(P)[1].item() == .125 and recorte.medir(P)[1].item() == 0
    sem_cache = contato.Corpo(pele, None, np.arange(1))
    sem_cache.LIMITE = 1
    assert sem_cache.medir(P)[1].item() == .125 and not sem_cache._grades
    # Mais de 4 MiB de entradas, inclusive o último lote incompleto.
    p = np.tile(P, (180, 1, 1))
    nor, d = contato.profundidade(p, np.tile(C, (180, 1000, 1)), np.tile(N, (180, 1000, 1)))
    assert (d == .125).all() and (nor == N).all()


def teste_contato_so_os_ossos_usados_da_o_mesmo():
    """`posar` e `visto` calculam só os ossos dos pontos pedidos: a resposta é a da conta com todos."""
    from forja import contato
    from forja.esqueleto import deformar
    g = np.random.default_rng(7)
    J, V = 30, 40
    pele = object.__new__(contato.Pele)
    pele.E = SimpleNamespace(inv=np.eye(4)[None].repeat(J, 0) + g.normal(0, .01, (J, 4, 4)))
    ossos = g.integers(3, 9, (V, 4))
    w = g.random((V, 4)); w /= w.sum(1, keepdims=True)
    pele.m = SimpleNamespace(pos=g.random((V, 3)), ossos=ossos, w=w, dom=ossos[:, 0])
    pele.n, pele.sub = np.tile([0., 0, 1], (V, 1)), np.zeros(V, int)
    W = np.eye(4)[None, None].repeat(5, 0).repeat(J, 1) + g.normal(0, .05, (5, J, 4, 4))
    W[2, ossos[0, 0], :3, :3] *= .01                                           # osso encolhido num quadro: o ponto some
    ids = np.arange(0, V, 3)
    for X in (W, W[0]):
        assert np.array_equal(pele.posar(X, ids), deformar(pele.m.pos[ids], ossos[ids], w[ids], X @ pele.E.inv))
        for s in (slice(None, None, 3), slice(0, 0)):
            assert np.array_equal(pele.posar(X, s), deformar(pele.m.pos[s], ossos[s], w[s], X @ pele.E.inv))
    assert pele.posar(W, ids[:0]).shape == (5, 0, 3)
    todos = np.cbrt(np.abs(np.linalg.det(W[:, :, :3, :3])))[:, pele.m.dom[ids]] > .3
    assert np.array_equal(pele.visto(W, ids, None), todos) and not todos[2, 0] and todos[0, 0]


def _skn(maior, subs=(), idx=(0, 1, 2, 2, 1, 3), nv=4):
    """SKN sintético 0.1 (sem lista de submalhas) ou 1.1 (nomes e faixas, sem flags), vértices de 52 B."""
    import struct
    v = np.zeros(nv, fm.VERTICE[52])
    k = np.arange(nv, dtype=float)[:, None]
    v['p'], v['n'], v['uv'] = k + [.25, .5, .75], [0, 1, 0], k / 8 + [0, .5]
    v['b'], v['w'] = [1, 2, 3, 4], [.5, .25, .125, .125]
    d = struct.pack('<IHH', 0x112233, maior, 1)
    if maior:
        d += struct.pack('<I', len(subs)) + b''.join(struct.pack('<64s4I', n.encode(), *f) for n, *f in subs)
    return d + struct.pack('<II', len(idx), nv) + np.asarray(idx, '<u2').tobytes() + v.tobytes(), v


_SUBS = (('corpo', 0, 3, 0, 3), ('arma', 1, 3, 3, 3))


def _recusa(d, caso):
    try:
        fm.ler_skn(d)
    except ValueError:
        return
    raise AssertionError('aceitou ' + caso)


def _confere_skn(r, v, subs):
    assert [tuple(s) for s in r['subs']] == list(subs), r['subs']
    assert r['idx'].dtype == np.dtype('<u2') and r['idx'].tolist() == [0, 1, 2, 2, 1, 3]
    assert r['v'].dtype.itemsize == 52 and r['v'].tobytes() == v.tobytes()
    assert r['v']['p'][3].tolist() == [3.25, 3.5, 3.75] and r['v']['uv'][3].tolist() == [.375, .875]
    assert r['flags'] == 0 and r['cauda'] == b''


def teste_skn_01_vira_uma_faixa_sem_nome():
    d, v = _skn(0)
    _confere_skn(fm.ler_skn(d), v, [('', 0, 4, 0, 6)])
    with tempfile.TemporaryDirectory() as t:                  # também por caminho, não só bytes
        (Path(t) / 'a.skn').write_bytes(d)
        _confere_skn(fm.ler_skn(Path(t) / 'a.skn'), v, [('', 0, 4, 0, 6)])


def teste_skn_11_le_nomes_e_faixas():
    d, v = _skn(1, _SUBS)
    _confere_skn(fm.ler_skn(d), v, _SUBS)


def teste_skn_antigo_truncado_recusa():
    for maior, subs in ((0, ()), (1, _SUBS)):
        d = _skn(maior, subs)[0]
        fm.ler_skn(d)                                         # controle: inteiro, lê
        for n in range(len(d)):
            _recusa(d[:n], f'SKN {maior}.1 cortado em {n} de {len(d)} bytes')


def teste_skn_antigo_versao_invalida_recusa():
    for maior, subs in ((0, ()), (1, _SUBS)):
        d = _skn(maior, subs)[0]
        fm.ler_skn(d)
        for ruim in (3, 5, 0xffff):
            _recusa(d[:4] + ruim.to_bytes(2, 'little') + d[6:], f'versão {ruim}.1')


def teste_skn_antigo_indice_fora_recusa():
    for maior, subs in ((0, ()), (1, _SUBS)):
        fm.ler_skn(_skn(maior, subs)[0])
        for ruim in (4, 65535):                               # 4 vértices: 4 já está fora
            for i in (0, 5):
                idx = [0, 1, 2, 2, 1, 3]
                idx[i] = ruim
                _recusa(_skn(maior, subs, idx)[0], f'SKN {maior}.1 com índice {ruim} na posição {i}')


def teste_skn_11_faixa_fora_da_malha_recusa():
    fm.ler_skn(_skn(1, _SUBS)[0])
    for faixa in ((0, 5, 0, 6), (4, 1, 0, 6), (0, 4, 0, 9), (0, 4, 6, 3), (0xffffffff, 2, 0, 6), (0, 4, 0xffffffff, 4)):
        _recusa(_skn(1, [('x', *faixa)])[0], f'faixa (v0, nv, i0, ni) {faixa} em 4 vértices e 6 índices')


def teste_skn_antigo_total_de_indices_fora_de_triplas_recusa():
    for maior, subs in ((0, ()), (1, (('x', 0, 4, 0, 3),))):   # no 1.1 a faixa é boa: só o total sobra
        fm.ler_skn(_skn(maior, subs)[0])
        for n in (4, 5, 7):
            _recusa(_skn(maior, subs, [0, 1, 2, 2, 1, 3, 0][:n])[0], f'SKN {maior}.1 com {n} índices')
    for n in (1, 2):                                          # no 0.1 a faixa sintética é a malha inteira
        _recusa(_skn(0, idx=[0, 1][:n])[0], f'SKN 0.1 com {n} índices')


def teste_skn_11_faixa_de_indices_fora_de_triplas_recusa():
    fm.ler_skn(_skn(1, (('x', 0, 4, 3, 3),))[0])              # controle: total 6, faixa de um triângulo
    for i0, ni in ((0, 1), (0, 2), (0, 4), (0, 5), (3, 2)):  # total continua 6 e a faixa cabe nele
        _recusa(_skn(1, (('x', 0, 4, i0, ni),))[0], f'faixa de índices ({i0}, {ni})')
    _recusa(_skn(1, (_SUBS[0], ('arma', 1, 3, 3, 2)))[0], 'segunda faixa com 2 índices')


def teste_skn_antigo_menor_invalido_recusa():
    for maior, subs in ((0, ()), (1, _SUBS)):
        d = _skn(maior, subs)[0]
        fm.ler_skn(d)
        assert d[6:8] == (1).to_bytes(2, 'little')
        _recusa(d[:6] + (2).to_bytes(2, 'little') + d[8:], f'versão {maior}.2')


def teste_skn_antigo_contagem_de_indices_menor_recusa():
    """Contagem 3 abaixo do gravado: os 6 bytes que sobram deslocariam os vértices."""
    for maior, subs, o in ((0, (), 8), (1, (('x', 0, 4, 0, 3),), 92)):     # o = onde está a contagem de índices
        d = _skn(maior, subs)[0]
        fm.ler_skn(d)                                         # controle
        assert int.from_bytes(d[o:o + 4], 'little') == 6
        _recusa(d[:o] + (3).to_bytes(4, 'little') + d[o + 4:], f'SKN {maior}.1 com 3 índices declarados e 6 gravados')


def teste_nomes_falha_ao_preencher_em_memoria_fecha_e_repassa():
    import sqlite3
    from unittest.mock import patch
    from forja import nomes
    conectar = sqlite3.connect
    for erro in (RuntimeError('falha forçada'), sqlite3.OperationalError('falha forçada')):
        em_memoria = []

        def espiar(alvo, *a, **kw):
            c = conectar(alvo, *a, **kw)
            if alvo == ':memory:':
                em_memoria.append(c)
            return c

        with tempfile.TemporaryDirectory() as d:
            pasta = Path(d)
            (pasta / nomes.ARQUIVOS[0]).write_text('00000001 Nome\n', encoding='utf8')
            antes = set(nomes._abertos)
            try:
                with patch.object(nomes, '_criar', side_effect=PermissionError), \
                        patch.object(nomes, '_preencher', side_effect=erro), patch.object(sqlite3, 'connect', espiar):
                    try:
                        nomes.procurar(pasta, 1, nomes.ARQUIVOS)
                    except type(erro) as e:
                        assert e is erro, e
                    else:
                        raise AssertionError('o erro de _preencher sumiu')
                assert len(em_memoria) == 1 and set(nomes._abertos) == antes
                try:
                    em_memoria[0].execute('select 1')
                except sqlite3.ProgrammingError:
                    pass
                else:
                    raise AssertionError('conexão em memória ficou aberta depois de ' + type(erro).__name__)
                assert nomes.procurar(pasta, 1, nomes.ARQUIVOS) == ['Nome']      # nada quebrado ficou guardado
            finally:
                for c in em_memoria:
                    c.close()
                nomes.fechar(pasta)


def teste_nomes_fecha_por_texto_com_barra_final():
    import sqlite3
    from forja import nomes
    with tempfile.TemporaryDirectory() as d:
        pasta = Path(d)
        (pasta / nomes.ARQUIVOS[0]).write_text('00000001 Nome\n', encoding='utf8')
        antes = set(nomes._abertos)
        try:
            assert nomes.procurar(pasta, 1, nomes.ARQUIVOS) == ['Nome']
            novas = [c for k, c in nomes._abertos.items() if k not in antes]
            assert len(novas) == 1
            nomes.fechar(str(pasta / 'outra') + '/')                              # controle: outra pasta não fecha esta
            novas[0].execute('select 1')
            nomes.fechar(str(pasta) + '/')
            assert set(nomes._abertos) == antes
            try:
                novas[0].execute('select 1')
            except sqlite3.ProgrammingError:
                pass
            else:
                raise AssertionError('a barra final impediu o fechamento')
        finally:
            nomes.fechar(pasta)


def teste_paralelo_troca_os_processos_sem_travar():
    """Com `folego` o processo sai depois de umas tarefas e leva embora o que tinha na memória. A troca do próprio Python (`max_tasks_per_child`) travava na 2ª leva: sobrava só quem espera."""
    import subprocess
    import sys
    conta = 'import os\nfrom forja.projeto import paralelo\nif __name__ == "__main__":\n    r = paralelo([(os.getpid,)] * 20, 2, folego=2)\n    print(len(r), len(set(r)))'
    r = subprocess.run([sys.executable, '-B', '-c', conta], cwd=pj.RAIZ, capture_output=True, text=True, timeout=90)
    n, processos = map(int, r.stdout.split())
    assert n == 20 and 5 <= processos <= 10, (r.stdout, r.stderr[-300:])


def teste_clonar_separa_os_dois_lados():
    """A cópia que não ocupa disco divide os blocos com o original até alguém mudar. Mudou um lado, o outro fica como estava."""
    with tempfile.TemporaryDirectory() as t:
        a, b = Path(t) / 'a', Path(t) / 'b'
        (a / 'sub').mkdir(parents=True)
        (a / 'sub/x.bin').write_bytes(b'antes')
        pj.clonar(a, b)
        pj.clonar(a / 'sub/x.bin', a / 'sub/y.bin')
        (a / 'sub/x.bin').write_bytes(b'depois')
        assert (b / 'sub/x.bin').read_bytes() == (a / 'sub/y.bin').read_bytes() == b'antes' and not (b / 'sub/y.bin').exists()


def teste_pasta_temporaria_de_processo_morto_sai_sozinha():
    """O Visor fechado à força deixava 44 MB para trás a cada vez: num dia foram 22 cópias."""
    import subprocess
    import sys
    from unittest.mock import patch
    if os.name != 'posix':
        return 'só onde dá para perguntar se o processo existe'
    morto = subprocess.run([sys.executable, '-c', 'import os; print(os.getpid())'], capture_output=True, text=True).stdout.strip()
    with tempfile.TemporaryDirectory() as t, patch.object(tempfile, 'tempdir', t):
        orfa, minha, alheia = (Path(t) / n for n in (f'forja_{morto}_vivo_x', f'forja_{os.getpid()}_vivo_y', 'forja_efeito_z'))
        for d in orfa, minha, alheia:
            d.mkdir()
        with pj.temporaria('vivo') as nova:
            assert not orfa.exists() and minha.exists() and alheia.exists() and Path(nova).name.startswith(f'forja_{os.getpid()}_vivo_')
        assert not Path(nova).exists()


def teste_conferir_so_avisa_do_osso_que_move_pele():
    """O osso do tentáculo que saiu da malha gira e ninguém vê: cinco dos oito avisos de uma skin real eram dele."""
    from forja import conferir
    from testes.teste_cena_validacao import CHAO_OSSO, projeto
    with tempfile.TemporaryDirectory() as t:
        P = projeto(Path(t) / 'x')
        sk = fm.ler_skl(P.orig('c.skl'))
        nomes = [o.nome for o in sk.ossos]
        def gira(osso):
            T, R, S, fps = fm.ler_anm(P.orig('anim/t_base_queda.anm'), sk)[:4]
            R[1::2, nomes.index(osso)] = [1., 0., 0., 0.]
            fm.gravar_anm(P.saida('anim/t_base_queda.anm'), T, R, S, sk, fps)
            tela = io.StringIO()
            with contextlib.redirect_stdout(tela), contextlib.suppress(SystemExit):
                conferir.conferir(P)
            return tela.getvalue()
        assert 'Head gira' in gira('Head') and 'gira' not in gira(CHAO_OSSO), gira(CHAO_OSSO)
