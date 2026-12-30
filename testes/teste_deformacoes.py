"""Deformação de superfície, episódios no tempo e rotações: testes escritos antes dos módulos, sobre geometria sintética.

A amostra `amostra_deformacoes.json` foi anotada a partir da construção, sem detector nenhum, e está congelada pelo hash.
`teste_amostra_*` e `teste_avaliador_*` conferem o gabarito e a conta de acerto sem os módulos; o resto precisa de `forja.deformacoes`.
Rodar: `.venv/bin/python -B -m testes.teste_deformacoes`.
"""
import hashlib
import io
import json
import sqlite3
import sys
import traceback
from collections import defaultdict
from contextlib import closing, contextmanager, redirect_stdout
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from forja import formatos as fm
from forja.decisao import exemplo
from forja.esqueleto import Esqueleto, base_jogo, em_torno, mover, para_jogo, rot
from forja.malha import Malha

ARQ = Path(__file__).with_name('amostra_deformacoes.json')
SHA = '3b2cfa09625222bf67e10b5c1ea812cd0e7515b209036351fa64fde7c6a2a3f2'
SUPERFICIE = ('extensao', 'compressao')
CAMPOS = ('regiao lado tipo inicio pico fim recuperacao picos inicio_ms pico_ms duracao_ms fase intensidade direcao atraso_ms '
          'face ilha submalha material osso pesos s1 s2 anisotropia area area_m2 p95').split()


def amostra():
    return json.loads(ARQ.read_text(encoding='utf8'))


# ------------------------------------------------------------------------------------------------ geometria sintética

def remendo(x0, w=.2, h=.2, nx=4, nz=4, z0=1.):
    """Grade plana no plano XZ: (vértices, faces)."""
    x, z = np.meshgrid(np.linspace(x0, x0 + w, nx + 1), np.linspace(z0, z0 + h, nz + 1))
    v = np.c_[x.ravel(), np.zeros(x.size), z.ravel()]
    f = []
    for j in range(nz):
        for i in range(nx):
            a = j * (nx + 1) + i
            b, c, d = a + 1, a + nx + 2, a + nx + 1
            f += [(a, b, c), (a, c, d)]
    return v, np.array(f)


def uv_plano(v, du=.2, u0=.05):
    """u cresce com X e v desce com Z, com a mesma densidade nas duas direções."""
    lado = np.ptp(v[:, 2]) or 1.
    return np.c_[u0 + (v[:, 0] - v[:, 0].min()) / lado * du, .05 + (v[:, 2].max() - v[:, 2]) / lado * du]


def cena(pasta, pecas, ossos):
    """`pecas`: [(submalha, vértices, faces, uv, nome do osso por vértice)]; `ossos`: [(nome, origem[, pai])]. -> E, m"""
    p = exemplo.criar(Path(pasta) / 'p')
    skl, skn = p / 'original/corpo.skl', p / 'original/corpo.skn'
    n0, nomes_novos = len(Esqueleto(skl)), [o[0] for o in ossos]
    fm.acrescentar_ossos(skl, skl, [(n, n0 + nomes_novos.index(pai[0]) if pai else 0, base_jogo(mover(np.array(o, float)))) for n, o, *pai in ossos])
    E = Esqueleto(skl)
    modelo = fm.ler_skn(skn)['v']
    subs, idx, V, v0, i0 = [], [], [], 0, 0
    for nome, v, f, uv, osso in pecas:
        nomes = [osso] * len(v) if isinstance(osso, str) else osso
        r = np.zeros(len(v), modelo.dtype)
        r['p'], r['uv'], r['w'][:, 0] = para_jogo(v), uv, 1
        r['b'][:, 0] = [E.id(n) for n in nomes]
        r['n'] = (0, 0, 1)
        subs.append((nome, v0, len(v), i0, f.size))
        idx.append(f[:, ::-1].ravel() + v0)
        V.append(r)
        v0, i0 = v0 + len(v), i0 + f.size
    fm.gravar_skn(skn, subs, np.concatenate(idx).astype(np.uint16), np.concatenate(V))
    return E, Malha(skn, E)


def materiais(m, tamanho=(256, 256), sufixo=''):
    return {n: dict(material=n + '_mat' + sufixo, textura=n + sufixo + '.tex', tamanho=tamanho) for n in m.nomes}


def posar(E, m, W):
    """Skinning independente da Forja de medir: posições (quadros, V, 3)."""
    M = W @ E.inv[None]
    h = np.c_[m.p, np.ones(len(m.p))]
    return sum(m.w[None, :, k, None] * np.einsum('qvij,vj->qvi', M[:, m.b[:, k]], h) for k in range(4))[..., :3]


def areas(P, F):
    return np.linalg.norm(np.cross(P[..., F[:, 1], :] - P[..., F[:, 0], :], P[..., F[:, 2], :] - P[..., F[:, 0], :]), axis=-1) / 2


def parado(E, n):
    return np.tile(E.bind, (n, 1, 1, 1))


def escalar(W, E, osso, q, sx=1., sz=1.):
    b = E.id(osso)
    W[q, b, :3, :3] = np.diag([sx, 1., sz]) @ E.bind[b, :3, :3]


def girar(W, E, osso, q, eixo, graus):
    b = E.id(osso)
    W[q, b] = em_torno(rot(eixo, float(graus)), E.bind[b, :3, 3]) @ E.bind[b]


OSSO = dict(a='L_Shoulder', b='R_Shoulder')


def dois_remendos(pasta):
    pecas = []
    for sub, x0 in (('a', .1), ('b', -.3)):
        v, f = remendo(x0)
        pecas.append((sub, v, f, uv_plano(v, u0=.05 if sub == 'a' else .5), OSSO[sub]))
    return cena(pasta, pecas, [(OSSO['a'], (.2, 0, 1.1)), (OSSO['b'], (-.2, 0, 1.1))])


def pose_do_caso(E, c):
    W = parado(E, c['quadros'])
    for sub, qs in c['fatores'].items():
        for q, f in qs.items():
            escalar(W, E, OSSO[sub], int(q), sx=f)
    for sub, qs in c['giro_x_graus'].items():
        for q, g in qs.items():
            girar(W, E, OSSO[sub], int(q), (1, 0, 0), g)
    return W


# ------------------------------------------------------------------------------------------- correspondência 1:1

def iou(a, b):
    i = min(a['fim'], b['fim']) - max(a['inicio'], b['inicio']) + 1
    return max(0, i) / (a['fim'] - a['inicio'] + 1 + b['fim'] - b['inicio'] + 1 - max(0, i))


def corresponder(esperado, previsto, pendentes=(), minimo=.5):
    """Máximo de pares 1:1 (desempate por IoU total) no mesmo (submalha, tipo). Previsão que só cai em pendente sai da conta."""
    mesmo = lambda a, b: (a['submalha'], a['tipo']) == (b['submalha'], b['tipo'])

    @lru_cache(maxsize=None)
    def melhor(i, usados):
        if i == len(esperado):
            return 0, 0., ()
        r = melhor(i + 1, usados)
        for j, p in enumerate(previsto):
            if j in usados or not mesmo(esperado[i], p) or iou(esperado[i], p) < minimo:
                continue
            n, s, pares = melhor(i + 1, usados | {j})
            cand = (n + 1, s + iou(esperado[i], p), ((i, j),) + pares)
            if cand[:2] > r[:2]:
                r = cand
        return r

    pares = melhor(0, frozenset())[2]
    casados = {j for _, j in pares}
    fp = [p for j, p in enumerate(previsto) if j not in casados and not any(mesmo(p, x) and iou(p, x) > 0 for x in pendentes)]
    return dict(vp=len(pares), fp=len(fp), fn=len(esperado) - len(pares), pares=[(esperado[i], previsto[j]) for i, j in pares])


def placar(resultados):
    vp, fp, fn = (sum(r[k] for r in resultados) for k in ('vp', 'fp', 'fn'))
    return dict(vp=vp, fp=fp, fn=fn, precisao=vp / (vp + fp) if vp + fp else None, recall=vp / (vp + fn) if vp + fn else None)


# ----------------------------------------------------------------------------- o que já vale antes dos módulos

def teste_amostra_congelada_e_completa():
    assert hashlib.sha256(ARQ.read_bytes()).hexdigest() == SHA, 'o gabarito mudou: anotação não se ajusta ao detector'
    d = amostra()
    classes = [c['classe'] for c in d['casos']]
    assert set(classes) == {'positivo', 'negativo', 'pendente'}
    for c in d['casos']:
        assert bool(c['ocorrencias']) == (c['classe'] == 'positivo') and bool(c['pendentes']) == (c['classe'] == 'pendente'), c['id']


def teste_amostra_confere_com_a_geometria():
    """A anotação sai da construção: razão de área medida aqui, sem detector."""
    with TemporaryDirectory() as t:
        E, m = dois_remendos(t)
        for c in amostra()['casos']:
            P = posar(E, m, pose_do_caso(E, c))
            for k, sub in enumerate(m.nomes):
                razao = areas(P, m.F[k]) / areas(m.p, m.F[k])
                for q in range(c['quadros']):
                    f = c['fatores'].get(sub, {}).get(str(q), 1)
                    np.testing.assert_allclose(razao[q], f, rtol=1e-4, err_msg=f'{c["id"]} {sub} q{q}')
                for o in c['ocorrencias']:
                    if o['submalha'] != sub:
                        continue
                    desvio = razao[:, 0] - 1 if o['tipo'] == 'extensao' else 1 - razao[:, 0]
                    q = np.arange(o['inicio'], o['fim'] + 1)
                    assert (desvio[q] >= .149).all() and q[desvio[q].argmax()] == o['pico'], (c['id'], o)
                    assert all(desvio[x] < .01 for x in (o['inicio'] - 1, o['fim'] + 1) if 0 <= x < c['quadros']), (c['id'], o)


def teste_avaliador_um_para_um_e_pendentes():
    o = lambda i, f, sub='a', tipo='extensao': dict(submalha=sub, tipo=tipo, inicio=i, pico=i, fim=f)
    r = corresponder([o(0, 4)], [o(0, 4), o(0, 4)])
    assert (r['vp'], r['fp'], r['fn']) == (1, 1, 0), 'duplicata é falso positivo'
    r = corresponder([o(0, 4), o(10, 14)], [o(0, 4, tipo='compressao'), o(10, 14, sub='b')])
    assert (r['vp'], r['fp'], r['fn']) == (0, 2, 2), 'tipo ou região errada não casa'
    r = corresponder([o(0, 9)], [o(8, 17)])
    assert (r['vp'], r['fp'], r['fn']) == (0, 1, 1), 'IoU baixo não casa'
    r = corresponder([], [o(10, 14), o(20, 22)], pendentes=[o(10, 14)])
    assert (r['vp'], r['fp'], r['fn']) == (0, 1, 0), 'o pendente não conta; o resto conta'
    r = corresponder([o(0, 9), o(4, 13)], [o(4, 13), o(0, 9)])
    assert r['vp'] == 2 and all(a == b for a, b in r['pares'])
    assert placar([corresponder([], [])]) == dict(vp=0, fp=0, fn=0, precisao=None, recall=None)


# --------------------------------------------------------------------------------------------------- superfície

def _preparar(E, m, mats=None):
    from forja.deformacoes import superficie
    return superficie.preparar(E, m, mats or materiais(m))


def _faces(a, sub):
    ids = np.concatenate([np.asarray(g['indices']) for g in a.grupos if g['submalha'] == sub])
    assert len(set(ids.tolist())) == len(ids), 'face em dois grupos'
    return ids


def teste_superficie_contrato_e_grupos():
    with TemporaryDirectory() as t:
        E, m = dois_remendos(t)
        a = _preparar(E, m)
        F = np.concatenate(m.F)
        assert np.array_equal(a.F, F)
        np.testing.assert_allclose(a.area, areas(m.p, F), rtol=1e-4)
        assert {g['submalha'] for g in a.grupos} == {'a', 'b'}
        assert np.array_equal(np.sort(np.concatenate([_faces(a, 'a'), _faces(a, 'b')])), np.arange(len(F)))
        for g in a.grupos:
            assert set('indices regiao lado ilha submalha material textura osso confianca'.split()) <= set(g)
            assert g['material'] == g['submalha'] + '_mat' and g['textura'] == g['submalha'] + '.tex'
        json.dumps(a.resumo, allow_nan=False)


def teste_1_rigida_3d_muda_a_projecao_e_nao_deforma():
    with TemporaryDirectory() as t:
        E, m = dois_remendos(t)
        a = _preparar(E, m)
        for eixo in ((1, 0, 0), (0, 0, 1), (.3, .5, .8)):
            W = parado(E, 1)
            girar(W, E, OSSO['a'], 0, eixo, 50)
            P = posar(E, m, W)[0]
            f = _faces(a, 'a')
            projetada = lambda V: areas(V * [1, 0, 1], a.F[f]).sum()
            if eixo != (0, 1, 0):
                assert abs(projetada(P) / projetada(m.p) - 1) > .2 or not np.allclose(P, m.p), 'o ensaio precisa mexer a projeção'
            r = a.medir(P)
            for k in ('s1', 's2', 'area', 'anisotropia'):
                np.testing.assert_allclose(r[k][f], 1, atol=1e-4, err_msg=f'{k} eixo {eixo}')
            np.testing.assert_allclose(r['angulo'][f], 0, atol=.05)
            assert not r['colapsado'][f].any()


def teste_2_area_constante_com_anisotropia_localizada_e_dirigida():
    with TemporaryDirectory() as t:
        E, m = dois_remendos(t)
        a = _preparar(E, m)
        W = parado(E, 1)
        escalar(W, E, OSSO['a'], 0, sx=1.25, sz=.8)
        r = a.medir(posar(E, m, W)[0])
        f, g = _faces(a, 'a'), _faces(a, 'b')
        for k, v in dict(s1=1.25, s2=.8, area=1., anisotropia=1.5625).items():
            np.testing.assert_allclose(r[k][f], v, rtol=1e-4, err_msg=k)
            np.testing.assert_allclose(r[k][g], 1, rtol=1e-4, err_msg=k + ' fora do trecho')
        np.testing.assert_allclose(r['u'][f], 1.25, rtol=1e-4)
        np.testing.assert_allclose(r['v'][f], .8, rtol=1e-4)
        eixo = lambda d, alvo: np.abs((d - alvo + 90) % 180 - 90)
        assert (eixo(r['direcao1'][f], 0) < .5).all() and (eixo(r['direcao2'][f], 90) < .5).all()


def teste_3_flexao_sem_encurtar_contra_compressao_por_dentro():
    with TemporaryDirectory() as t:
        v, f = remendo(0, w=.6, h=.2, nx=12, nz=4)
        E, m = cena(t, [('a', v, f, uv_plano(v), OSSO['a'])], [(OSSO['a'], (0, 0, 1.1))])
        a = _preparar(E, m)
        passo, i = .6 / 12, np.rint((m.p[:, 0]) / (.6 / 12)).astype(int)
        giro = np.radians(90 / 11)
        ang = np.arange(12) * giro                                   # dobra só nas linhas de vértices: isometria exata
        xy = np.r_[[[0., 0.]], np.cumsum(passo * np.c_[np.cos(ang), np.sin(ang)], 0)]
        dobrada = np.c_[xy[i, 0], xy[i, 1], m.p[:, 2]]
        r = a.medir(dobrada)
        for k in ('s1', 's2', 'area'):
            np.testing.assert_allclose(r[k], 1, atol=1e-3, err_msg=k)
        curta = dobrada.copy()                                       # mesma dobra, com o trecho do meio encurtado a 75 %
        fator = np.ones(12)
        fator[4:8] = .75
        xy = np.r_[[[0., 0.]], np.cumsum(passo * fator[:, None] * np.c_[np.cos(ang), np.sin(ang)], 0)]
        curta[:, 0], curta[:, 1] = xy[i, 0], xy[i, 1]
        r = a.medir(curta)
        dentro = np.isin(np.floor(m.p[a.F, 0].mean(1) / passo).astype(int), range(4, 8))
        np.testing.assert_allclose(r['s2'][dentro], .75, rtol=1e-3)
        np.testing.assert_allclose(r['area'][dentro], .75, rtol=1e-3)
        np.testing.assert_allclose(r['area'][~dentro], 1, atol=1e-3)


def teste_conexa_so_o_componente_do_critico_e_ilhas_da_costura():
    with TemporaryDirectory() as t:
        v, f = remendo(0, nx=8, nz=1, w=.4, h=.05)
        e, d = remendo(0, nx=4, nz=1, w=.2, h=.05), remendo(.2, nx=4, nz=1, w=.2, h=.05)
        costura = np.r_[e[0], d[0]], np.r_[e[1], d[1] + len(e[0])]
        uv = np.r_[uv_plano(e[0]), uv_plano(d[0], u0=.6)]
        E, m = cena(t, [('a', v + [0, 0, .5], f, uv_plano(v), OSSO['a']), ('b', *costura, uv, OSSO['b'])],
                    [(OSSO['a'], (.2, 0, 1.6)), (OSSO['b'], (.2, 0, 1.1))])
        a = _preparar(E, m)
        ids = _faces(a, 'a')
        x = m.p[a.F[ids], 0].mean(1)
        ponta = ids[(x < .1) | (x > .3)]
        critico = ids[x.argmin()]
        assert sorted(a.conexa(ponta, critico).tolist()) == sorted(ids[x < .1].tolist())
        g = _faces(a, 'b')
        assert len({grupo['ilha'] for grupo in a.grupos if grupo['submalha'] == 'b'}) == 2
        W = parado(E, 1)
        girar(W, E, OSSO['b'], 0, (1, 1, 0), 40)
        r = a.medir(posar(E, m, W)[0])
        np.testing.assert_allclose(r['area'][g], 1, atol=1e-4)


def teste_conexa_separa_costura_de_uv():
    """Mesmo com posição idêntica, são dois desenhos em ilhas distintas."""
    with TemporaryDirectory() as t:
        e, d = remendo(0, nx=4, nz=1, w=.2, h=.05), remendo(.2, nx=4, nz=1, w=.2, h=.05)
        v, f = np.r_[e[0], d[0]], np.r_[e[1], d[1] + len(e[0])]
        E, m = cena(t, [('b', v, f, np.r_[uv_plano(e[0]), uv_plano(d[0], u0=.6)], OSSO['b'])], [(OSSO['b'], (.2, 0, 1.1))])
        a = _preparar(E, m)
        g = _faces(a, 'b')
        junto = a.conexa(g, g[0])
        assert set(junto) == set(g[:len(e[1])])
        assert set(a.conexa(g, g[-1])) == set(g[len(e[1]):])


def teste_5_so_uv_e_material_com_geometria_neutra():
    with TemporaryDirectory() as t:
        v, f = remendo(0)
        E1, m1 = cena(Path(t) / '1', [('a', v, f, uv_plano(v), OSSO['a'])], [(OSSO['a'], (.1, 0, 1.1))])
        E2, m2 = cena(Path(t) / '2', [('a', v, f, uv_plano(v, du=.4), OSSO['a'])], [(OSSO['a'], (.1, 0, 1.1))])
        antes = _preparar(E1, m1)
        depois = _preparar(E2, m2, materiais(m2, (1024, 1024), '_novo'))
        for a, m in ((antes, m1), (depois, m2)):
            r = a.medir(m.p.copy())
            for k in ('s1', 's2', 'area', 'anisotropia', 'u', 'v'):
                np.testing.assert_allclose(r[k], 1, atol=1e-4, err_msg=k)
        np.testing.assert_allclose(antes.area, depois.area, rtol=1e-4)
        assert {g['material'] for g in antes.grupos} == {'a_mat'} and {g['material'] for g in depois.grupos} == {'a_mat_novo'}
        assert {g['textura'] for g in depois.grupos} == {'a_novo.tex'}


def teste_degeneracoes_ausentes_e_colapso():
    with TemporaryDirectory() as t:
        v, f = remendo(0)
        v = np.r_[v, [[0, 0, .7], [.1, 0, .7], [.2, 0, .7]]]        # triângulo colinear já no repouso
        f = np.r_[f, [[len(v) - 3, len(v) - 2, len(v) - 1]]]
        E, m = cena(t, [('a', v, f, uv_plano(v), OSSO['a'])], [(OSSO['a'], (.1, 0, 1.1))])
        a = _preparar(E, m)
        r = a.medir(m.p.copy())
        assert not np.isfinite(r['s1'][-1]) and not np.isfinite(r['area'][-1]), 'sem área no repouso não há razão'
        np.testing.assert_allclose(r['area'][:-1], 1, atol=1e-4)
        W = parado(E, 1)
        escalar(W, E, OSSO['a'], 0, sx=0.)
        assert a.medir(posar(E, m, W)[0])['colapsado'][:-1].all()


# -------------------------------------------------------------------------------------------- episódios no tempo

def _episodios(sinal, fps=30, **kw):
    from forja.deformacoes import tempo
    tipo = kw.pop('tipo', 'extensao')
    r = tempo.episodios(np.asarray(sinal, float), fps, regiao='r', tipo=tipo, **kw)
    json.dumps(r, allow_nan=False)
    for e in r:
        assert e['regiao'] == 'r' and e['tipo'] == tipo and e['direcao'] in (1, -1)
        assert np.sign(e['intensidade']) == e['direcao'] and 0 <= e['fase'] <= 1
    return r


def _sinal(n, trechos):
    s = np.zeros(n)
    for q, v in trechos.items():
        s[q] = v
    return s


def _janelas(r):
    return [(e['inicio'], e['fim']) for e in r]


def teste_6_mesmo_pico_e_fim_distinguem_duracao_fase_contagem_e_ordem():
    curto = _sinal(32, {10: .2, 11: .3})
    longo = _sinal(32, {3: .2, 4: .2, 5: .2, 6: .2, 7: .2, 8: .2, 9: .2, 10: .2, 11: .3})
    dois = _sinal(32, {3: .2, 4: .3, 10: .2, 11: .3})
    a, b, c = map(_episodios, (curto, longo, dois))
    assert _janelas(a) == [(10, 11)] and _janelas(b) == [(3, 11)] and _janelas(c) == [(3, 4), (10, 11)]
    assert b[0]['duracao_ms'] - a[0]['duracao_ms'] > 200
    for r in (a[0], b[0]):
        assert r['pico'] == 11 and abs(r['intensidade'] - .3) < 1e-9
    cedo, tarde = _episodios(_sinal(32, {5: .3, 6: .2, 7: .2}))[0], _episodios(_sinal(32, {5: .2, 6: .2, 7: .3}))[0]
    assert (cedo['pico'], tarde['pico']) == (5, 7) and tarde['fase'] > cedo['fase']
    ida = _episodios(_sinal(32, {4: -.3, 20: .3}), tipo='extensao')
    volta = _episodios(_sinal(32, {4: .3, 20: -.3}), tipo='extensao')
    assert [e['direcao'] for e in ida] == [-1, 1] and [e['direcao'] for e in volta] == [1, -1]


def teste_6_relogios_15_30_60():
    medidos = []
    for fps in (15, 30, 60):
        t = np.arange(fps) / fps
        s = np.where((t >= .2) & (t < .4), .2, 0.)
        s[int(round(.2 * fps)) + 1] = .3
        r = _episodios(s, fps)
        assert len(r) == 1, fps
        medidos.append((fps, r[0]))
    for fps, e in medidos:
        um = 1000 / fps + 1e-6
        assert abs(e['inicio_ms'] - 200) <= um and abs(e['duracao_ms'] - 200) <= um and abs(e['pico_ms'] - (200 + 1000 / fps)) <= um, (fps, e)


def teste_6_plato_multiplos_um_quadro_e_constante():
    plato = _episodios(_sinal(20, {q: .3 for q in range(5, 10)}))
    assert _janelas(plato) == [(5, 9)] and 5 <= plato[0]['pico'] <= 9 and all(5 <= q <= 9 for q in plato[0]['picos'])
    assert _janelas(_episodios(_sinal(30, {2: .2, 9: .2, 20: .2}))) == [(2, 2), (9, 9), (20, 20)]
    um = _episodios(_sinal(16, {7: .2}), 15)
    assert _janelas(um) == [(7, 7)] and um[0]['pico'] == 7 and 0 <= um[0]['duracao_ms'] <= 1000 / 15 + 1e-6
    assert _episodios(np.zeros(16)) == [] and _episodios(np.full(16, .02)) == []
    cheio = _episodios(np.full(16, .2))
    assert _janelas(cheio) == [(0, 15)] and cheio[0]['recuperacao'] is None


def teste_6_histerese_ja_ativo_e_recuperacao_ausente():
    tremido = _sinal(20, {5: .2, 6: .035, 7: .2})
    assert _janelas(_episodios(tremido)) == [(5, 7)], 'entre saída e entrada o episódio continua'
    assert _episodios(_sinal(20, {5: .035, 6: .035})) == []
    ja = _episodios(_sinal(20, {0: .3, 1: .2}))
    assert _janelas(ja) == [(0, 1)] and ja[0]['pico'] == 0 and ja[0]['recuperacao'] >= 1
    aberto = _episodios(_sinal(20, {17: .2, 18: .2, 19: .3}))
    assert _janelas(aberto) == [(17, 19)] and aberto[0]['recuperacao'] is None


def teste_6_lacuna_nao_vira_recuperacao():
    s = _sinal(20, {5: .2, 6: .3, 9: .2, 10: .2})
    s[7:9] = np.nan
    r = _episodios(s)
    assert r and all(np.isfinite(s[e['pico']]) and e['recuperacao'] not in (7, 8) for e in r), r
    for e in r:                                                   # pode atravessar a lacuna, desde que a declare
        if e['inicio'] < 7 <= e['fim']:
            assert e['lacunas'] == [7, 8], e
    assert _episodios(np.full(10, np.nan)) == []


def teste_6_dado_some_no_fim_do_episodio_recuperacao_ausente():
    s = _sinal(20, {5: .2, 6: .3})
    s[7:9] = np.nan                                               # ativo no q6, sem dado, em repouso só no q9
    r = _episodios(s)
    assert len(r) == 1 and r[0]['recuperacao'] is None, f"recuperacao={r[0]['recuperacao']}: não se sabe quando voltou"


def teste_6_emenda_do_ciclo():
    s = _sinal(30, {0: .2, 1: .2, 27: .2, 28: .3, 29: .2})        # q29 repete q0, como nos ciclos da Forja
    assert len(_episodios(s)) == 2
    r = _episodios(s, ciclo=True)
    assert len(r) == 1 and r[0]['pico'] == 28 and abs(r[0]['duracao_ms'] - 4000 / 30) <= 1000 / 30 + 1e-6, r


def teste_6_compressao_isolada_sem_nenhum_estiramento():
    s = _sinal(32, {12: -.2, 13: -.25, 14: -.2})
    assert s.max() == 0, 'uma medida só de estica não vê este sinal'
    r = _episodios(s, tipo='compressao')
    assert _janelas(r) == [(12, 14)] and r[0]['direcao'] == -1 and r[0]['pico'] == 13 and abs(r[0]['intensidade'] + .25) < 1e-9


def teste_6_ancora_desloca_a_medida_sem_mover_o_episodio():
    s = _sinal(32, {12: .2, 13: .3})
    a, b = (_episodios(s, ancora=dict(ms=ms, origem='evento'))[0] for ms in (100, 200))
    assert (a['inicio'], a['pico'], a['fim']) == (b['inicio'], b['pico'], b['fim']) == (12, 13, 13)
    assert any(isinstance(v, float) and abs(v - b[k] - 100) < 1e-5 for k, v in a.items() if k != 'ancora'), 'nada é contado a partir da âncora'


# --------------------------------------------------------------------------------------------------- rotações

def teste_rotacoes_local_global_torcao_e_relogio():
    from forja.deformacoes import tempo
    with TemporaryDirectory() as t:
        v, f = remendo(0)
        ossos = [('L_Shoulder', (0, 0, 1.4)), ('L_Elbow', (.3, 0, 1.4))]
        p = exemplo.criar(Path(t) / 'r')
        skl = p / 'original/corpo.skl'
        n0 = len(Esqueleto(skl))
        fm.acrescentar_ossos(skl, skl, [(ossos[0][0], 0, base_jogo(mover(np.array(ossos[0][1], float)))),
                                        (ossos[1][0], n0, base_jogo(mover(np.array(ossos[1][1], float))))])
        E = Esqueleto(skl)
        i, j = E.id('L_Shoulder'), E.id('L_Elbow')
        for fps in (15, 30, 60):
            for eixo, chave, outra in (((1, 0, 0), 'torcao_graus', 'flexao_graus'), ((0, 0, 1), 'flexao_graus', 'torcao_graus')):
                graus = 60 * np.arange(fps) / fps                   # 60 graus por segundo
                W = parado(E, fps)
                for q, g in enumerate(graus):
                    M = em_torno(rot(eixo, float(g)), E.bind[i, :3, 3])
                    W[q, i], W[q, j] = M @ E.bind[i], M @ E.bind[j]
                r = tempo.rotacoes(E, W, fps, [i, j])
                pai, filho = r['L_Shoulder'], r['L_Elbow']
                assert all(len(pai[k]) == fps for k in 'local_graus global_graus torcao_graus velocidade_graus_s flexao_graus escala'.split())
                np.testing.assert_allclose(np.abs(pai['local_graus']), graus, atol=.1)
                np.testing.assert_allclose(np.abs(filho['local_graus']), 0, atol=.1)
                np.testing.assert_allclose(np.abs(filho['global_graus']), graus, atol=.1)
                np.testing.assert_allclose(np.abs(pai[chave]), graus, atol=.5, err_msg=f'{chave} {fps}')
                np.testing.assert_allclose(np.abs(pai[outra]), 0, atol=.5, err_msg=f'{outra} {fps}')
                np.testing.assert_allclose(np.abs(pai['velocidade_graus_s'])[1:-1], 60, atol=.5)
                np.testing.assert_allclose(pai['escala'], 1, atol=1e-4)


# ------------------------------------------------------------------------------------------------------ pipeline

def _medir(E, m, W, fps, vis=None, **kw):
    from forja.deformacoes import medir
    vis = np.ones((len(W), len(m.nomes)), bool) if vis is None else vis
    r = medir.medir(E, m, W, fps, materiais(m), vis, **kw)
    json.dumps(r, allow_nan=False)
    assert {'ocorrencias', 'cobertura', 'regioes'} <= set(r)
    return r


def _superficie(r):
    return [o for o in r['ocorrencias'] if o['tipo'] in SUPERFICIE]


def teste_7_amostra_independente_pelo_pipeline():
    casos, erros = [], dict(inicio=[], pico=[], duracao_ms=[])
    with TemporaryDirectory() as t:
        E, m = dois_remendos(t)
        F = np.concatenate(m.F)
        for c in amostra()['casos']:
            r = _medir(E, m, pose_do_caso(E, c), c['fps'])
            res = corresponder(c['ocorrencias'], _superficie(r), c['pendentes'])
            casos.append(res)
            if res['fp'] or res['fn']:
                print(f'  {c["id"]}: fp={res["fp"]} fn={res["fn"]}')
            for esperado, o in res['pares']:
                assert set(CAMPOS) <= set(o), sorted(set(CAMPOS) - set(o))
                assert o['direcao'] == (1 if o['tipo'] == 'extensao' else -1) and np.sign(o['intensidade']) == o['direcao']
                assert m.nomes.index(o['submalha']) == m.sub[F[o['face']]][0] and o['material'] == o['submalha'] + '_mat'
                assert o['area_m2'] > 0 and o['p95'] > .1
                largura = o['fim'] - o['inicio']                             # fase: onde o pico cai dentro do episódio
                assert abs(o['fase'] - ((o['pico'] - o['inicio']) / largura if largura else 0)) <= 1e-5
                erros['inicio'].append(abs(o['inicio'] - esperado['inicio']))
                erros['pico'].append(abs(o['pico'] - esperado['pico']))
                ms = (esperado['fim'] - esperado['inicio'] + 1) * 1000 / c['fps']
                erros['duracao_ms'].append(abs(o['duracao_ms'] - ms) * c['fps'] / 1000)      # em quadros
    p = placar(casos)
    print('  amostra:', p, {k: max(v, default=None) for k, v in erros.items()})
    assert p['precisao'] == 1 and p['recall'] == 1, p
    assert max(erros['inicio']) <= 1 and max(erros['pico']) <= 1 and max(erros['duracao_ms']) <= 1 + 1e-6, erros


def teste_4_regiao_menor_que_1pc_por_dois_quadros():
    with TemporaryDirectory() as t:
        v, f = remendo(0, w=.4, h=.4, nx=20, nz=20)
        centro = 10 * 21 + 10
        ossos = ['L_Shoulder'] * len(v)
        ossos[centro] = 'R_Shoulder'
        E, m = cena(t, [('a', v, f, uv_plano(v), ossos)], [('L_Shoulder', (.2, 0, 1.2)), ('R_Shoulder', (.2, 0, 1.2))])
        W = parado(E, 30)
        for q in (10, 11):
            W[q, E.id('R_Shoulder'), 0, 3] += .008                   # 40 % da célula
        F = np.concatenate(m.F)
        tocadas = (m.b[F, 0] == E.id('R_Shoulder')).any(1)
        assert tocadas.sum() == 6 and tocadas.mean() < .01
        P = posar(E, m, W)
        desvio = np.abs(areas(P, F) / areas(m.p, F) - 1)
        assert desvio[10].max() > .3 and np.percentile(desvio, 99, axis=1).max() < 1e-4, 'o p99 do todo não vê'
        r = _medir(E, m, W, 30)
        o = _superficie(r)
        assert {x['tipo'] for x in o} == set(SUPERFICIE), o
        for x in o:
            assert (x['inicio'], x['fim']) == (10, 11) and tocadas[x['face']], x
            assert 0 < x['area_m2'] < .02 * areas(m.p, F).sum()


def teste_pipeline_rigida_oculta_e_troca_de_visibilidade():
    with TemporaryDirectory() as t:
        E, m = dois_remendos(t)
        W = parado(E, 30)
        for q in range(30):
            girar(W, E, OSSO['a'], q, (.3, .5, .8), 4 * q)
        assert _superficie(_medir(E, m, W, 30)) == []
        vis = np.ones((30, 2), bool)                                 # troca de peça no meio, geometria neutra
        vis[:15, 1], vis[15:, 0] = False, False
        assert _superficie(_medir(E, m, parado(E, 30), 30, vis)) == []
        W = parado(E, 30)
        for q in (5, 6):
            escalar(W, E, OSSO['a'], q, sx=1.3)
            escalar(W, E, OSSO['b'], q, sx=1.3)
        vis = np.ones((30, 2), bool)
        vis[:, 0] = False
        assert {o['submalha'] for o in _superficie(_medir(E, m, W, 30, vis))} == {'b'}, 'peça oculta não é ocorrência'


def teste_pipeline_regioes_e_curvas():
    with TemporaryDirectory() as t:
        E, m = dois_remendos(t)
        W = parado(E, 30)
        escalar(W, E, OSSO['a'], 8, sx=1.3)
        escalar(W, E, OSSO['b'], 9, sx=.7)
        r = _medir(E, m, W, 30, detalhe=True)
        assert r['cobertura'] and 'curvas' in r
        chaves = set('regiao lado extensao compressao torcao_graus pico_rotacao'.split())
        assert all(chaves <= set(x) and x['extensao'] >= 0 and x['compressao'] >= 0 for x in r['regioes']), r['regioes']
        assert abs(max(x['extensao'] for x in r['regioes']) - .3) < .02 and abs(max(x['compressao'] for x in r['regioes']) - .3) < .02


# ----------------------------------------------------------------------------------- controle dos braços

LADO = dict(esquerdo='L', direito='R')


def humano(pasta):
    """Humanoide com braços pendentes, rotações de repouso identidade e uma peça de pele por braço, mão e tronco."""
    ossos = [('Pelvis', (0, 0, 1.)), ('Spine1', (0, 0, 1.2), 'Pelvis'), ('Spine2', (0, 0, 1.35), 'Spine1'), ('Neck', (0, 0, 1.55), 'Spine2')]
    pecas = [('tronco', (-.1, 1.15), 'Spine2')]
    for l, x in (('L', .2), ('R', -.2)):
        ossos += [(f'{l}_Clavicle', (x / 4, 0, 1.45), 'Spine2'), (f'{l}_Shoulder', (x, 0, 1.45), f'{l}_Clavicle'), (f'{l}_Elbow', (x, 0, 1.2), f'{l}_Shoulder'),
                  (f'{l}_Hand', (x, 0, .95), f'{l}_Elbow'), (f'{l}_Hip', (x / 2, 0, 1.), 'Pelvis'), (f'{l}_Knee', (x / 2, 0, .5), f'{l}_Hip'),
                  (f'{l}_Foot', (x / 2, 0, .05), f'{l}_Knee')]
        pecas += [(f'braco_{l}', (x - .03, 1.25), f'{l}_Shoulder'), (f'mao_{l}', (x - .03, .85), f'{l}_Hand')]
    malhas = []
    for nome, (x0, z0), osso in pecas:
        v, f = remendo(x0, w=.06, h=.1, nx=1, nz=1, z0=z0)
        malhas.append((nome, v, f, uv_plano(v), osso))
    return cena(pasta, malhas, ossos)


def animar(E, n, giros):
    """`giros`: {osso: (eixo, graus por quadro)} sobre a hierarquia do repouso. -> globais (n, J, 4, 4)"""
    W = parado(E, n)
    for i in E.ordem:
        pai = E.pai[i]
        if pai < 0:
            continue
        L = np.tile(np.linalg.inv(E.bind[pai]) @ E.bind[i], (n, 1, 1))
        if E.nomes[i] in giros:
            eixo, graus = giros[E.nomes[i]]
            R = np.tile(np.eye(4), (n, 1, 1))
            R[:, :3, :3] = rot(eixo, np.asarray(graus, float))
            L = L @ R
        W[:, i] = W[:, pai] @ L
    return W


def rampa(n, inicio, fim, graus):
    """0 até `inicio`, linear até `graus` em `fim`, parado depois."""
    return np.interp(np.arange(n), [inicio, fim], [0, graus])


def _bracos(E, W, fps=30, **kw):
    from forja.deformacoes import bracos
    r = bracos.analisar(E, W, fps, **kw)
    assert set(r) == {'esquerdo', 'direito'}
    if not kw.get('detalhe'):
        json.dumps(r, allow_nan=False)
    return r


def _janela(j):
    return (j['inicio'], j['fim'])


def _pausas(r, lado, junta):
    return [_janela(j) for j in r[lado]['juntas'][f'{LADO[lado]}_{junta}']['pausas']]


def teste_bracos_so_carregados_pelo_tronco():
    with TemporaryDirectory() as t:
        E, _ = humano(t)
        W = animar(E, 40, {'Spine2': ((0, 0, 1), rampa(40, 10, 25, 60))})
        r = _bracos(E, W, detalhe=True)
        for lado, x in r.items():
            assert (x['estado'], x['hipotese'], x['punho_fixo']) == ('medido', 'herdado_do_peito', True), (lado, x['hipotese'])
            assert _janela(x['janela']) == (10, 25) and abs(x['janela']['duracao_ms'] - 500) < 1e-6, x['janela']
            assert x['fracao_ativa'] == 0 and x['maximos']['mao']['pose'] < 1e-5, 'no contrafactual congelado nada muda'
            mao = x['curvas']['trajetorias']['mao']
            assert np.linalg.norm(np.ptp(mao['real'], axis=0)) > .1, 'a mão anda no mundo'
            np.testing.assert_allclose(np.ptp(mao['peito'], axis=0), 0, atol=1e-6, err_msg='e não anda contra o peito')


def teste_bracos_movimento_unilateral_identifica_lado_e_janela():
    with TemporaryDirectory() as t:
        E, _ = humano(t)
        for ativo, outro in (('esquerdo', 'direito'), ('direito', 'esquerdo')):
            l = LADO[ativo]
            W = animar(E, 41, {f'{l}_Shoulder': ((1, 0, 0), rampa(41, 5, 25, 50)), f'{l}_Elbow': ((1, 0, 0), rampa(41, 5, 25, 70)),
                               f'{l}_Hand': ((0, 0, 1), rampa(41, 5, 25, 30))})
            r = _bracos(E, W)
            assert (r[ativo]['hipotese'], r[ativo]['punho_fixo']) == ('articulado', False), r[ativo]['hipotese']
            assert (r[outro]['hipotese'], r[outro]['punho_fixo'], r[outro]['fracao_ativa']) == ('pose_estavel', True, 0), r[outro]['hipotese']
            assert _pausas(r, ativo, 'Elbow') == [(0, 5), (25, 40)] and _pausas(r, outro, 'Elbow') == [(0, 40)]
            assert r[ativo]['maximos']['mao']['pose'] > .2 and r[outro]['maximos']['mao']['pose'] < 1e-5
            W = animar(E, 41, {f'{l}_Elbow': ((1, 0, 0), rampa(41, 5, 25, 70)), 'Spine2': ((0, 0, 1), rampa(41, 0, 40, 60))})
            r = _bracos(E, W)
            assert (r[ativo]['hipotese'], r[outro]['hipotese']) == ('articulado', 'herdado_do_peito')


def teste_bracos_em_bloco():
    with TemporaryDirectory() as t:
        E, _ = humano(t)
        W = animar(E, 31, {f'{l}_Shoulder': ((1, 0, 0), rampa(31, 0, 30, 80)) for l in 'LR'})
        for lado, x in _bracos(E, W).items():
            assert (x['hipotese'], x['punho_fixo'], x['fracao_ativa']) == ('em_bloco', True, 1), (lado, x['hipotese'])
            assert _pausas({lado: x}, lado, 'Elbow') == [(0, 30)] and _pausas({lado: x}, lado, 'Shoulder') == []
            assert x['maximos']['mao']['pose'] > .5


def teste_bracos_punho_fixo_de_proposito_nao_vira_defeito():
    with TemporaryDirectory() as t:
        E, _ = humano(t)
        W = animar(E, 31, {'L_Shoulder': ((1, 0, 0), rampa(31, 0, 30, 40)), 'L_Elbow': ((1, 0, 0), rampa(31, 0, 30, 60))})
        x = _bracos(E, W)['esquerdo']
        assert (x['hipotese'], x['punho_fixo']) == ('articulado', True), x['hipotese']
        W = animar(E, 31, {'Spine2': ((0, 0, 1), rampa(31, 0, 30, 45))})       # o mesmo movimento: só o contexto muda
        r = _bracos(E, W, funcoes=dict(esquerdo='apoio'))
        assert (r['esquerdo']['hipotese'], r['esquerdo']['funcao'], r['esquerdo']['punho_fixo']) == ('sustentado', 'apoio', True)
        assert (r['direito']['hipotese'], r['direito']['funcao']) == ('herdado_do_peito', 'desconhecida'), 'função de um lado não vale no outro'
        assert _janela(r['esquerdo']['janela']) == (0, 30)


def teste_bracos_amplitude_alta_concentrada_em_poucos_quadros():
    with TemporaryDirectory() as t:
        E, _ = humano(t)
        for fps in (15, 30, 60):
            W = animar(E, 61, {'R_Elbow': ((1, 0, 0), rampa(61, 40, 43, 90)), 'Spine2': ((0, 0, 1), rampa(61, 0, 60, 120))})
            r = _bracos(E, W, fps)
            x = r['direito']
            cotovelo = x['juntas']['R_Elbow']
            assert x['hipotese'] == 'atividade_concentrada' and abs(x['fracao_ativa'] - 3 / 60) < 1e-6, (x['hipotese'], x['fracao_ativa'])
            assert abs(cotovelo['amplitude'] - 90) < .1 and abs(cotovelo['caminho_graus'] - 90) < .1 and 41 <= cotovelo['pico_velocidade'] <= 43, cotovelo
            assert _pausas(r, 'direito', 'Elbow') == [(0, 40), (43, 60)]
            assert _janela(x['janela']) == (0, 40) and abs(x['janela']['duracao_ms'] - 40000 / fps) < 1e-6
            assert r['esquerdo']['hipotese'] == 'herdado_do_peito'


def teste_bracos_base_animada_sob_camada_aditiva():
    """A camada aditiva só gira o tronco; o braço vem inteiro da base. Quem lê só a camada chamaria o braço de parado."""
    from forja.virada import _vezes
    with TemporaryDirectory() as t:
        E, _ = humano(t)
        n = 41
        base = animar(E, n, {f'{l}_{j}': ((1, 0, 0), rampa(n, 5, 35, g)) for l in 'LR' for j, g in (('Shoulder', 40), ('Elbow', 60), ('Hand', 25))})
        T, R, S = E.para_local(base)
        camada = np.zeros_like(R)
        camada[..., 3] = 1
        ang = np.radians(rampa(n, 0, 40, 50)) / 2
        camada[:, E.id('Spine2'), :] = np.c_[np.zeros(n), np.sin(ang), np.zeros(n), np.cos(ang)]      # Y do jogo é o vertical
        so_camada = _bracos(E, E.fk(T[:1].repeat(n, 0), _vezes(R[:1].repeat(n, 0), camada), S))
        composto = E.fk(T, _vezes(R, camada), S)
        r, sem = _bracos(E, composto), _bracos(E, E.fk(T, R, S))
        assert np.ptp(composto[:, E.id('Spine2'), :3, :3], axis=0).max() > .5, 'a camada precisa mexer o tronco'
        for lado in LADO:
            assert so_camada[lado]['hipotese'] == 'herdado_do_peito'
            assert r[lado]['hipotese'] == 'articulado' and r[lado]['punho_fixo'] is False and r[lado]['fracao_ativa'] == sem[lado]['fracao_ativa']
            for junta, x in r[lado]['juntas'].items():
                if junta != 'Spine2':
                    assert abs(x['caminho_graus'] - sem[lado]['juntas'][junta]['caminho_graus']) < .1, junta
            assert abs(r[lado]['maximos']['mao']['pose'] - sem[lado]['maximos']['mao']['pose']) < .3
            assert _pausas(r, lado, 'Elbow') == [(0, 5), (35, 40)]


def teste_bracos_ausentes_em_rig_nao_humano():
    with TemporaryDirectory() as t:
        E = Esqueleto(exemplo.criar(Path(t) / 'arraia') / 'original/corpo.skl')
        W = parado(E, 20)
        for q in range(20):
            girar(W, E, 'Tentacle1', q, (0, 0, 1), 4 * q)
        for x in _bracos(E, W).values():
            assert x['estado'] == 'inconclusivo' and x['motivo'] and 'hipotese' not in x and 'punho_fixo' not in x, x


def teste_bracos_ocultos():
    with TemporaryDirectory() as t:
        E, m = humano(t)
        n = 41
        W = animar(E, n, {'Spine2': ((0, 0, 1), rampa(n, 0, 40, 60)), 'L_Elbow': ((1, 0, 0), rampa(n, 10, 20, 80))})
        vis = np.ones((n, len(m.nomes)), bool)
        assert _bracos(E, W, m=m, vis=vis)['esquerdo']['hipotese'] != 'herdado_do_peito', 'à vista, o cotovelo conta'
        escondido = vis.copy()
        escondido[10:21, [m.nomes.index('braco_L'), m.nomes.index('mao_L')]] = False
        r = _bracos(E, W, m=m, vis=escondido)
        x = r['esquerdo']
        assert (x['hipotese'], x['fracao_ativa'], x['quadros_mao_visivel']) == ('herdado_do_peito', 0, 30), (x['hipotese'], x['fracao_ativa'])
        assert x['janela']['fim'] <= 10 or x['janela']['inicio'] >= 20, ('a janela não atravessa o trecho oculto', x['janela'])
        assert r['direito']['quadros_mao_visivel'] == n and r['direito']['passos_visiveis'] == n - 1
        escondido[:, [m.nomes.index('braco_L'), m.nomes.index('mao_L')]] = False
        r = _bracos(E, W, m=m, vis=escondido)
        assert r['esquerdo']['estado'] == 'oculto' and 'hipotese' not in r['esquerdo'] and r['direito']['estado'] == 'medido'
        some = W.copy()                                                    # escondido por escala, como a Riot faz, sem malha
        some[:, E.id('R_Shoulder'), :3, :3] *= .001
        r = _bracos(E, some)
        assert r['direito']['estado'] == 'oculto' and r['esquerdo']['estado'] == 'medido'


# ------------------------------------------------------------------ limites de pintura

def _serie(valores, sem=None, run='principal:run'):
    base = dict(regiao='pintura:braco@5', lado='l', clipe=run, variante='', fps=30., metodo='ensaio')
    S = [base | dict(propriedade='pintura_estica', unidade='razao', valores=valores), base | dict(propriedade='pintura_estica_sem_numero', unidade='%', valores=[0.] * len(valores) if sem is None else sem)]
    return dict(series=S, lacunas=[], clipes={run: {}})


LIMITE = dict(clipe='principal:run', regiao='braco', lado='esquerdo', medida='estica', max=1.5, area_pct=5., porque='faixa fixada pelo dono no pedido')


def teste_medida_de_pintura_desconta_so_a_area_tolerada():
    """Seis triângulos de 800 (0,75 %) esticados 40 %: sem tolerância aparecem, com 1 % somem."""
    from forja import integral_medidas
    from forja.deformacoes import superficie
    with TemporaryDirectory() as t:
        v, f = remendo(0, w=.4, h=.4, nx=20, nz=20)
        ossos = ['L_Shoulder'] * len(v)
        ossos[10 * 21 + 10] = 'R_Shoulder'
        E, m = cena(t, [('a', v, f, uv_plano(v), ossos)], [('L_Shoulder', (.2, 0, 1.2)), ('R_Shoulder', (.2, 0, 1.2))])
        W = parado(E, 2)
        W[1, E.id('R_Shoulder'), 0, 3] += .008
        a = superficie.preparar(E, m, materiais(m))
        regiao, lado = a.origem['regiao'][0], a.origem['lado'][0]
        nome = next(k for k, v_ in integral_medidas.LADOS.items() if v_ == integral_medidas.LADOS[lado]) if lado in integral_medidas.LADOS else lado

        class Coletor:
            n, curvas, faltas = 2, {}, []

            def __call__(self, prop, regiao, lado, valores, metodo, ref=None):
                self.curvas[prop, regiao.split('@')[1]] = np.array(valores)

            def falta(self, msg):
                self.faltas.append(msg)

        s = SimpleNamespace(m=SimpleNamespace(pos=m.p, ossos=m.b, nomes=m.nomes), posar=lambda w, i: posar(E, m, w)[:, i], visto=lambda w, i, vis: np.ones((len(w), len(i)), bool))
        c = Coletor()
        integral_medidas._pintura(c, W, s, np.ones((2, 1), bool), lambda: a, [(regiao, nome, 'estica', tol) for tol in (0., 1.)])
        assert not c.faltas, c.faltas
        F = np.concatenate(m.F)
        P = posar(E, m, W)
        arestas = lambda V: np.stack([V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]], -1)[:, [0, 2]]      # tudo no plano XZ
        maior = np.linalg.svd(arestas(P[1]) @ np.linalg.inv(arestas(m.p)), compute_uv=False)[:, 0].max()
        assert 1.45 < maior < 1.55
        np.testing.assert_allclose(c.curvas['pintura_estica', '0'], [1, maior], rtol=1e-3)
        np.testing.assert_allclose(c.curvas['pintura_estica', '1'], [1, 1], rtol=1e-3)
        np.testing.assert_allclose(c.curvas['pintura_estica_sem_numero', '0'], [0, 0])


def rodar():
    nomes = [n for n in globals() if n.startswith('teste_')]
    falhas = []
    for n in nomes:
        try:
            globals()[n]()
            print('ok', n)
        except Exception as exc:
            falhas.append(n)
            onde = traceback.extract_tb(exc.__traceback__)[-1]
            print('FALHOU', n, f'{type(exc).__name__}: {str(exc)[:160]}', f'(linha {onde.lineno})')
    print(f'{len(nomes) - len(falhas)}/{len(nomes)} passaram')
    return not falhas


if __name__ == '__main__':
    sys.exit(0 if rodar() else 1)
