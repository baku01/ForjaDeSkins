"""Render do visor com o jogo instalado e a medição trocada por um dublê. Sem o jogo ou a base, as provas que dependem deles são puladas.

  .venv/bin/python -B -m testes.teste_visor_render
"""
import base64
import contextlib
import functools
import io
import json
import sys
import types
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forja import anatomia, visor_render as v                                             # noqa: E402
from forja.visor_projecao import _na_tela                                         # noqa: E402

CAMPOS = {'id', 'nome', 'clipe', 'fps', 'total', 'vista', 'quadros', 'imagens', 'eixos', 'metricas', 'eventos', 'avisos', 'fonte'}


def sem_o_que():
    """O que falta nesta máquina para desenhar um clipe da Riot, ou None."""
    from forja import estudo, projeto
    from forja.base import banco
    if not banco.BANCO.is_file():
        return 'sem a base local'
    for faz, falta in ((projeto.pasta_do_jogo, 'sem o jogo instalado'), (lambda: all(projeto.hashes(n, baixar=False).is_file() for n in estudo.CLASSES), 'sem o dicionário de nomes')):
        try:
            if not faz():
                return falta
        except (SystemExit, OSError):
            return falta
    return None


def com_jogo(f):
    """Sem o jogo, a base ou os nomes, a prova devolve o motivo do pulo, que é como `teste_base.uma` a mostra."""
    @functools.wraps(f)
    def prova():
        return sem_o_que() or f()
    return prova


@contextlib.contextmanager
def medida(**extra):
    """Dublê de `visor_metricas`. -> lista das chamadas"""
    vistos, m = [], types.ModuleType('forja.visor_metricas')

    def faz(nome):
        def f(*a):
            vistos.append((nome, *a))
            return dict(metricas=[dict(id='tronco', nome='Tronco', grupo='dorso', unidade='graus', valores=[0.] * len(a[3]))], eventos=[], avisos=['do dublê']) | extra
        return f
    m.medir, m.detalhe = faz('medir'), faz('detalhe')
    with patch.dict(sys.modules, {'forja.visor_metricas': m}):
        yield vistos


def abre(url):
    assert url.startswith('data:image/webp;base64,')
    im = Image.open(io.BytesIO(base64.b64decode(url.partition(',')[2])))
    assert im.mode == 'RGBA' and im.size == (v.PX, v.PX), (im.mode, im.size)
    return np.asarray(im)


@com_jogo
def teste_zed_run_em_todas_as_vistas():
    with medida() as vistos:
        for vista in v.VISTAS:
            r = v.cena('zed/0', 'Run', vista, maximo=v.MAX_QUADROS if vista == 'lateral' else 3)
            json.dumps(r, allow_nan=False)
            assert CAMPOS <= r.keys() and (r['id'], r['clipe'], r['vista'], r['folha']) == ('zed/0', 'Run', vista, 'RAW_Run'), r['folha']
            assert len(r['imagens']) == len(r['eixos']) == len(r['quadros']) <= v.MAX_QUADROS
            assert r['quadros'][0] == 0 and r['quadros'][-1] == r['total'] - 1 and len(r['metricas'][0]['valores']) == r['total']
            assert 'do dublê' in r['avisos']
            for url in (r['imagens'][0], r['imagens'][len(r['imagens']) // 2]):
                a = abre(url)[..., 3]
                assert not a[0].any() and not a[-1].any() and not a[:, 0].any() and not a[:, -1].any(), 'figura cortada ou fundo opaco'
                assert .02 < (a > 128).mean() < .6
            assert np.array(r['eixos']).min() > 0 and np.array(r['eixos']).max() < 1
    assert all(x[:3] == ('medir', 'zed/0', 'RAW_Run') and x[7].shape == (len(x[4]), len(x[3]), 4, 4) for x in vistos)


def teste_vistas_sao_as_da_forja():
    from forja import imagens, visor
    from forja.base import ver
    assert list(v.VISTAS) == ['lateral', 'frente', 'costas', '3q', 'jogo', 'lado', 'topo', 'foto-frente', 'foto-costas', 'foto-lado', 'foto-jogo', 'reta', 'verso', 'direita', 'cima'] == list(visor.VISTAS)
    assert [v.VISTAS[x] for x in ('lateral', 'frente', 'costas', '3q', 'jogo')] == [(90, 0), (0, 8), (180, 8), (35, 20), (0, 56)] and v.VISTAS['lado'] == ver.VISTAS['lado']
    eixos = lambda vista: _na_tela(np.eye(3), *v.VISTAS[vista]).T                                # direita e baixo da tela, no espaço do personagem
    for n, d in imagens.VISTAS.items():                                                            # a conta do Blender: olhar para o alvo com Z para cima
        d = np.array(d) / np.linalg.norm(d)
        direita, baixo = eixos(f'foto-{n}' if f'foto-{n}' in v.VISTAS else n)
        certa = np.cross(-d, [0, 0, 1])
        assert np.allclose(direita, certa / np.linalg.norm(certa)) and np.allclose(np.cross(direita, -baixo), d), n
    esquerda, frente = np.array([1, 0, 0]), np.array([0, -1, 0])                                   # a convenção da Forja
    x = lambda vista, p: eixos(vista)[0] @ p
    assert x('foto-frente', esquerda) > .9 and x('foto-costas', esquerda) < -.9
    assert x('foto-lado', frente) < -.9 and x('direita', frente) > .9 and x('lado', frente) > .9   # câmera do lado esquerdo: ele olha para a esquerda da tela
    assert np.allclose(eixos('topo'), [[1, 0, 0], [0, -1, 0]])                                     # de cima: a esquerda dele à direita, a frente para baixo, a altura some


def teste_juntas_so_somem_com_prova():
    nomes = ['raiz', 'braco', 'arma', 'longe', 'zero', 'braco', 'solto']
    W = np.tile(np.eye(4), (3, 7, 1, 1))
    W[:, :, 0, 3] = [.1, .2, .3, 5, .4, .9, .5]
    W[:, 4, :3, :3] = 0
    W[1, 1, 0, 3] = np.nan
    corpo = lambda ossos: types.SimpleNamespace(F=np.array([[0, 1, 2]]), usados=lambda: np.arange(3), pele=(None, np.array(ossos)[:, None], np.ones((3, 1))))
    inteiro, sem_arma = corpo([0, 1, 2]), corpo([0, 1, 1])
    z = types.SimpleNamespace(W=W, corpos={1: inteiro, 2: sem_arma}, E=types.SimpleNamespace(nomes=nomes, pai=np.array([-1, 0, 1, 0, 0, 0, 2]), inv=np.eye(4)))
    faz = lambda: v._juntas(z, [0, 1, 2], [inteiro, sem_arma, None], lambda P: P[..., :2])
    J, pais, avisos = faz()
    assert J == dict(raiz=[[.1, 0], [.1, 0], None], braco=[[.2, 0], None, None], arma=[[.3, 0], None, None], longe=[None] * 3, zero=[None] * 3, solto=[[.5, 0], [.5, 0], None]), J
    assert pais == dict(raiz=None, braco='raiz', arma='braco', longe='raiz', zero='raiz', solto='arma') and 'repetido' in avisos[0]
    with patch.object(v, 'MAX_JUNTAS', 3):
        J, pais, avisos = faz()
    assert list(J) == list(pais) == ['raiz', 'braco', 'arma'] and '3 ossos ficaram' in avisos[1], avisos


@com_jogo
def teste_juntas_caem_no_lugar_do_osso():
    """As juntas batem com `projecao`, com o eixo do dorso e com o lado do corpo; as lâminas escondidas do Spell1 ficam sem ponto."""
    with medida():
        for vista in ('foto-frente', 'foto-lado', 'topo'):
            r, z = v.cena('zed/0', 'RAW_Run', vista, maximo=3), v._abrir('zed/0', 'RAW_Run')
            M, J = np.array(r['projecao']['matriz']), r['juntas']
            assert list(J) == list(r['pais']) == z.E.nomes and all(len(x) == 3 for x in J.values())
            for n, L in J.items():
                for q, p in zip(r['quadros'], L):
                    assert p is None or np.abs(M[:, :3] @ z.W[q, z.E.id(n), :3, 3] + M[:, 3] - p).max() < 1e-4, (vista, n)
            for k, n in enumerate(r['eixo_ossos']):
                assert np.allclose([e[k] for e in r['eixos']], J[n], atol=1e-4)
            if vista != 'foto-lado':
                assert all(a[0] > b[0] for a, b in zip(J['L_Clavicle'], J['R_Clavicle'])), vista
            assert all(J[n][i] for n in ('L_Hand', 'R_Hand', 'L_Foot', 'R_Foot') for i in range(3))
            assert all(p is None or p in J for p in r['pais'].values()) and r['pais'][z.E.nomes[z.E.ordem[0]]] is None
        s = v.cena('zed/0', '2d8938d7', maximo=4)
    assert [p is None for p in s['juntas']['L_Shuriken']] == [8 <= q <= 41 for q in s['quadros']], s['quadros']


@com_jogo
def teste_cada_vista_desenha_o_lado_que_a_camera_ve():
    """No Zed em repouso, só entram faces voltadas para a câmera, e os ossos L_ caem do lado do +X."""
    z = v._abrir('zed/0', 'RAW_Run')
    K = next(k for k in z.corpos.values() if k)
    a, b, c = (K.bind[K.F[:, i]] for i in range(3))
    N = np.cross(b - a, c - a)
    for vista, (giro, inc) in v.VISTAS.items():
        g = np.radians(giro)
        G = np.array([[np.cos(g), -np.sin(g), 0], [np.sin(g), np.cos(g), 0], [0, 0, 1]])
        D = K.desenhado(K.bind @ G.T, 100, np.radians(inc))
        direita, baixo = _na_tela(np.eye(3), giro, inc).T
        assert (N[np.unique(D.ft)] @ np.cross(direita, -baixo) > 0).all(), vista
    P = z.E.inv
    lado = lambda n: np.linalg.inv(P[z.E.id(n)])[0, 3]
    assert lado('L_Clavicle') > 0 > lado('R_Clavicle')


@com_jogo
def teste_projecao_e_a_mesma_do_desenho():
    """A silhueta, refeita só com `projecao` e o skinning, cai sobre a imagem; e o eixo é o dos ossos do FK."""
    with medida():
        for vista in ('lateral', '3q', 'jogo', 'topo', 'foto-lado', 'direita', 'cima'):
            r, z = v.cena('zed/0', 'Run', vista, maximo=4), v._abrir('zed/0', 'Run')
            M = np.array(r['projecao']['matriz'])
            leva = lambda P: P @ M[:, :3].T + M[:, 3]
            i = len(r['quadros']) // 3
            q = r['quadros'][i]
            ossos = [z.E.id(n) for n in r['eixo_ossos']]
            assert np.allclose(leva(z.W[q][ossos][:, :3, 3]), r['eixos'][i], atol=2e-5)
            K = z.corpos[z.vistas[q]]
            P = leva(v.deformar(*K.pele, z.W[q] @ z.E.inv)[np.unique(K.F)]) * v.PX
            y, x = np.nonzero(abre(r['imagens'][i])[..., 3] > 100)
            assert np.abs(np.r_[P.min(0), P.max(0)] - [x.min(), y.min(), x.max() + 1, y.max() + 1]).max() < 2.5, (vista, P.min(0), P.max(0))


@com_jogo
def teste_lateral_guarda_o_angulo_do_dorso():
    with medida():
        r, z = v.cena('zed/0', 'Run', 'lateral'), v._abrir('zed/0', 'Run')
    a, b = (z.E.id(r['eixo_ossos'][i]) for i in (0, -1))
    d = z.W[r['quadros']][:, b, :3, 3] - z.W[r['quadros']][:, a, :3, 3]
    e = np.array(r['eixos'])[:, -1] - np.array(r['eixos'])[:, 0]
    assert np.allclose(np.arctan2(-d[:, 1], d[:, 2]), np.arctan2(e[:, 0], -e[:, 1]), atol=2e-3)       # frente (-Y) para a direita, alto para cima


@com_jogo
def teste_limite_de_quadros_e_guardado():
    with medida():
        r = v.cena('zed/0', 'Run', 'frente', maximo=5)
        assert len(r['imagens']) == 5 and r['quadros'][-1] == r['total'] - 1
        with patch.object(v, '_desenhar', side_effect=AssertionError('desenhou de novo')):
            assert v.cena('zed/0', 'Run', 'frente', maximo=5)['imagens'] == r['imagens']


@com_jogo
def teste_previa_traz_o_clipe_inteiro_na_camera_da_imagem():
    """A prévia leva todos os quadros, e a câmera e as juntas dela são as da cena, que desenha no máximo MAX_QUADROS."""
    p, z = v.previa('zed/0', 'Recall', 'jogo'), v._abrir('zed/0', 'Recall')
    assert p['total'] > v.MAX_QUADROS and p['quadros'] == list(range(p['total'])), (p['total'], len(p['quadros']))
    poucos = v._amostrados(p['total'])
    c = v._enquadrar(z, poucos, 'jogo', v.PX)
    assert len(poucos) == v.MAX_QUADROS and p['projecao']['matriz'] == c.geometria['projecao']['matriz'] and p['caixa'] == c.caixa and p['foco'] == c.foco
    assert [p['eixos'][q] for q in poucos] == c.geometria['eixos']
    assert [p['projecao']['desloca'][q] for q in poucos] == c.geometria['projecao']['desloca']
    assert all([L[q] for q in poucos] == c.geometria['juntas'][o] for o, L in p['juntas'].items())


@com_jogo
def teste_detalhe_nao_desenha():
    with medida() as vistos, patch.object(v, '_desenhar', side_effect=AssertionError('desenhou')):
        r = v.detalhe('zed/0', 'Run')
    assert r.keys() == {'metricas', 'eventos', 'avisos', 'total', 'folha'} and vistos[0][0] == 'detalhe', r.keys()
    assert r['folha'] == 'RAW_Run' and r['total'] == len(vistos[0][4]) == len(r['metricas'][0]['valores'])


def teste_nome_pedido_so_substitui_hash_sem_acao():
    for folha, pedido, certo in (('be835351', 'Recall', 'Recall'), ('RAW_Run', 'Run', 'RAW_Run'), ('Run_Haste', 'Idle1', 'Run_Haste'), ('be835351', '8ea9425a', 'be835351'), ('be835351', 'be835351', 'be835351')):
        assert v._nome_da_medida(folha, pedido) == certo, (folha, pedido)


@com_jogo
def teste_pedido_da_nome_a_folha_hash():
    with medida() as vistos:
        a, b = v.detalhe('zed/0', 'be835351', 'Recall'), v.cena('zed/0', 'be835351', pedido='Recall', maximo=2)
        v.detalhe('zed/0', 'be835351')                                          # a cache do clipe aberto não guarda o pedido de antes
        v.detalhe('zed/0', 'RAW_Run', 'Run')
    assert [x[2] for x in vistos] == ['Recall', 'Recall', 'be835351', 'RAW_Run'], [x[2] for x in vistos]
    assert a['folha'] == b['folha'] == b['clipe'] == 'be835351' and a['total'] == b['total']


@com_jogo
def teste_peca_mandada_para_longe_sai_sem_encolher_o_corpo():
    """No Spell1 do Zed a Riot some com as lâminas levando os ossos a 50 km, dos quadros 8 a 41."""
    with medida() as vistos:
        r = v.cena('zed/0', '2d8938d7', pedido='Spell1')
        z = v._abrir('zed/0', '2d8938d7')
    assert len(r['imagens']) == r['total'] == 47 and vistos[0][7] is z.W and np.abs(z.W[20, :, :3, 3]).max() > 1e4        # a medida recebe a pose do arquivo, intacta
    lado = [max(np.ptp(x) for x in np.nonzero(abre(r['imagens'][q])[..., 3] > 100)) / v.PX for q in (0, 7, 8, 25, 41, 42, 46)]      # no 8 ele mergulha: baixo e comprido
    assert min(lado) > .4, lado
    assert any('L_Shuriken' in a and '8 e 41' in a for a in r['avisos']), r['avisos']
    assert r['composicao']['suportada'] and '2 camadas' in r['avisos'][0], r['composicao']


def teste_corpo_perto():
    K = types.SimpleNamespace(F=np.array([[0, 1, 2], [1, 2, 3]]), M=np.array([0, 1]), reg=np.array([5, 6]), bind=np.array([[0, 0, 0], [0, 0, 2.], [1, 0, 0], [0, 1, 0]]), usados=lambda: np.arange(4), arestas=lambda: np.ones(2))
    perto = lambda V: v._Corpo.perto(K, V, np.zeros(3))
    V = K.bind.copy()
    assert perto(V) is K
    V[3] = 0, 0, 5e4
    r = perto(V)
    assert r.F.tolist() == [[0, 1, 2]] and r.M.tolist() == [0] and r.reg.tolist() == [5] and len(K.F) == 2
    assert perto(V + 5e4) is None


def teste_face_encolhida_a_nada_sai():
    """A arma que o clipe recolhe a 1% e guarda debaixo do chão sai; a que só foi para lá, ou só diminuiu, fica."""
    lamina = np.array([[0, 0, 0], [0, 0, 1.], [1, 0, 0]])
    K = types.SimpleNamespace(F=np.array([[0, 1, 2], [3, 4, 5], [3, 3, 3]]), M=np.arange(3), reg=np.arange(3), bind=np.r_[lamina * 2, lamina], usados=lambda: np.arange(6))
    K.arestas = lambda: v._maior_aresta(K.bind, K.F)
    for escala, sobra in ((1, 3), (.1, 3), (.01, 1), (0, 1)):
        r = v._Corpo.perto(K, np.r_[lamina * 2, lamina * escala - [0, 0, 4]], np.zeros(3))
        assert len(r.F) == sobra and (sobra < 3 or r is K), (escala, r.F)
    assert v._Corpo.perto(K, K.bind * .01, np.zeros(3)) is None


def _clipe_com_adaga():
    """Dois triângulos. A adaga sai do foco, é recolhida e depois a bacia viaja."""
    K = v._Corpo.__new__(v._Corpo)
    K.bind = np.array([[0, -.5, 0], [0, .5, 0], [0, 0, 2], [0, -.1, 0], [0, .1, 0], [0, 0, .3]])
    K.F, K.M, K.reg = np.arange(6).reshape(2, 3), np.arange(2), np.arange(2)
    ossos = np.repeat([0, 2], 3)[:, None] * [1, 0, 0, 0]
    K.pele = K.bind, ossos, np.tile([1., 0, 0, 0], (6, 1))
    nomes = ['Pelvis', 'Spine1', 'Dagger']
    E = types.SimpleNamespace(nomes=nomes, id=nomes.index, pai=np.array([-1, 0, 0]), inv=np.eye(4))
    W = np.tile(np.eye(4), (3, 3, 1, 1))
    W[:, 1, 2, 3] = 1
    W[0, 2, :3, 3] = [0, 4, 1]
    W[1:, 2, :3, :3] *= .01
    W[1:, 2, 2, 3] = -4
    W[2, :, 1, 3] += 20
    return types.SimpleNamespace(E=E, W=W, corpos={0: K, 1: None}, vistas=[0, 0, 0], a={'escala': 2.})


def teste_projecao_com_adaga_e_viagem():
    z = _clipe_com_adaga()
    with patch.object(anatomia, 'partes', return_value=dict(quadril=0, cabeca=1)):
        e = v._enquadrar(z, [0, 1, 2], 'lateral', v.PX)
        with patch.object(v, 'MAX_JUNTAS', 2):
            curto = v._enquadrar(z, [0, 1, 2], 'lateral', v.PX)
    # A coluna sem peso sai antes da adaga, que move a malha.
    assert list(curto.geometria['juntas']) == ['Pelvis', 'Dagger'] and 'limite é 2' in curto.depois[0]
    p, juntas = e.geometria['projecao'], e.geometria['juntas']
    assert p['chao_y'] is None and p['px_por_m'] == v.PX / e.lado / 2
    assert juntas['Pelvis'][0] == juntas['Pelvis'][2] and e.geometria['eixos'][0] == e.geometria['eixos'][2]
    assert e.caixa[0] <= juntas['Dagger'][0][0] < e.foco[0] and juntas['Dagger'][1:] == [None, None]
    assert [len(K.F) for K in e.corpos] == [2, 1, 1] and len(z.corpos[0].F) == 2
    for i, desloca in enumerate(p['desloca']):
        xy = z.W[i, :2, :, 3] @ np.array(p['matriz']).T + desloca
        assert np.allclose(xy, e.geometria['eixos'][i], atol=1e-5)
    z.vistas = [1, 1, 1]
    try:
        v._enquadrar(z, [0, 1, 2], 'lateral', v.PX)
    except ValueError as erro:
        assert str(erro) == 'nenhuma peça visível em quadro algum'
    else:
        raise AssertionError('enquadrou um clipe sem peça visível')


@com_jogo
def teste_arma_recolhida_nao_afasta_a_camera():
    """Akali, Spell3: do quadro 8 em diante a adaga está a 1%, até 4 m abaixo do chão, e não conta. No 7 está inteira, longe da mão: aparece, e a caixa a inclui."""
    c = v.previa('akali/102', 'Spell3', 'frente')
    assert c['juntas']['Dagger'][7] and not any(c['juntas']['Dagger'][8:]), 'some só depois de encolher'
    assert c['foco'][3] - c['foco'][1] > .6, c['foco']
    c = v.previa('akali/102', 'Spell3', 'foto-lado')
    (x, _), a, f = c['juntas']['Dagger'][7], c['caixa'], c['foco']
    assert a[0] <= x <= a[2] and not f[0] <= x <= f[2], 'a caixa não corta a adaga, e o foco é só do corpo'
    assert f[2] - f[0] < .55 * (a[2] - a[0]), (a, f)


@com_jogo
def teste_medida_que_falha_nao_apaga_a_animacao():
    with medida():
        sys.modules['forja.visor_metricas'].medir = lambda *a: 1 / 0
        r = v.cena('zed/0', 'Run', 'frente', maximo=5)
    assert len(r['imagens']) == 5 and all(m['id'].startswith('cv:') for m in r['metricas']) and any('ZeroDivisionError' in x for x in r['avisos'])


@com_jogo
def teste_visao_entra_na_cena_e_nao_a_derruba():
    from forja import visao
    with medida():
        r = v.cena('zed/0', 'RAW_Run', 'reta', maximo=4)
        M = {m['id']: m for m in r['metricas']}
        if not visao.falta():
            assert r['metricas'][0]['id'] == 'tronco' and [q for q, x in enumerate(M['cv:area']['valores']) if x is not None] == r['quadros'] and 'visao' not in r
            y, x = np.nonzero(abre(r['imagens'][1])[..., 3] >= visao.ALFA)
            assert abs(M['cv:centro_x']['valores'][r['quadros'][1]] - (x.mean() + .5) / v.PX) < 2e-3
            P = np.concatenate([np.array(c) for c in r['contornos'][1]]) * v.PX
            assert len(r['contornos']) == 4 and np.abs(np.r_[P.min(0), P.max(0)] - np.r_[x.min(), y.min(), x.max(), y.max()] - .5).max() < 3
        assert v.cena('zed/0', 'RAW_Run', 'reta', maximo=4)['metricas'] == r['metricas'], 'a cena guardada perdeu as medidas'
        for quebra in ('ler', 'clipe'):
            with patch.object(visao, quebra, lambda *a: 1 / 0):
                r = v.cena('zed/0', 'RAW_Run', 'verso', maximo=2 if quebra == 'ler' else 3)
            assert len(r['imagens']) == len(r['contornos']) and len(r['metricas']) == 1 and any('Visão 2D indisponível: ZeroDivisionError' in a for a in r['avisos']), r['avisos']


@com_jogo
def teste_pedido_ruim_diz_o_motivo():
    with medida():
        for a, trecho in ((('zed/0', 'Run', 'torta'), 'torta'), (('zed/0', 'NaoExiste'), 'NaoExiste'), (('zed/99999', 'Run'), '99999')):
            try:
                v.cena(*a)
            except ValueError as e:
                assert trecho in str(e), e
            else:
                raise AssertionError(a)


def teste_rig_sem_coluna_nao_inventa_eixo():
    E = types.SimpleNamespace(nomes=['Raiz', 'Roda'], pai=np.array([-1, 0]), bind=np.eye(4)[None].repeat(2, 0))
    with patch.object(anatomia, 'partes', side_effect=KeyError('quadril')):
        assert v._coluna(E) == []


class _Trocada(v.cor.DoJogo):
    """O jogo com alguns arquivos trocados em memória, como a fonte de um pacote."""

    def __init__(self, wad, trocas):
        super().__init__(wad)
        self.trocas = trocas

    def bytes(self, x):
        k = x if isinstance(x, int) else v.fm.hash_caminho(x.lower())
        return self.trocas[k] if k in self.trocas else super().bytes(x)

    def tem(self, x):
        return (x if isinstance(x, int) else v.fm.hash_caminho(x.lower())) in self.trocas or super().tem(x)


@contextlib.contextmanager
def pacote(trocas, ident='mod-abc123-zed/0'):
    """Dublê de `visor_pacote` com um pacote só. -> id"""
    import forja
    m = types.ModuleType('forja.visor_pacote')
    P = types.SimpleNamespace(base='zed/0', hash='abc123', ficha=dict(id=ident, base='zed/0', nome='Meu Zed'), fonte=lambda: _Trocada(v._oficial('zed/0')[1], trocas))
    m.obter = lambda x: P if x == ident else None
    limpa = lambda: (v._aberto_do_pacote.cache_clear(), v._clipes_do_pacote.cache_clear())
    with patch.dict(sys.modules, {'forja.visor_pacote': m}), patch.object(forja, 'visor_pacote', m, create=True):
        limpa()
        try:
            yield ident
        finally:
            limpa()


@com_jogo
def teste_pacote_desenha_o_que_e_dele():
    """A corrida trocada pela do Run_Haste: o pacote toca outra animação com o mesmo nome, e a oficial não muda."""
    z = v._abrir('zed/0', 'RAW_Run')
    corrida, rapida = v.arquivo_do(z.campo), v.arquivo_do(z.C[v.cor.H('Run_Haste')])
    with medida() as vistos:
        antes = v.cena('zed/0', 'RAW_Run', maximo=3)
        with pacote({corrida: z.f.bytes(rapida)}) as ident:
            r, zp = v.cena(ident, 'RAW_Run', maximo=3), v._abrir(ident, 'RAW_Run')
            assert v.clipes_pacote(ident)['Run'] == dict(nome='Run', acao='corrida', toca='RAW_Run', arquivo='run')
        assert v.cena('zed/0', 'RAW_Run', maximo=3)['imagens'] == antes['imagens']
    json.dumps(r, allow_nan=False)
    assert (r['id'], r['nome'], r['base'], r['pacote']) == ('mod-abc123-zed/0', 'Meu Zed', 'zed/0', 'abc123')
    assert r['origem'] == dict(malha='jogo', esqueleto='jogo', animacao='pacote', texturas='jogo') and 'animacao' in r['fonte'], r['origem']
    assert r['imagens'] != antes['imagens'] and 'origem' not in antes and vistos[1][1] == ident
    assert np.array_equal(zp.R, v._abrir('zed/0', 'Run_Haste').R) and zp.f.arq(zp.a['skn']).is_file()       # a fonte continua aberta para quem mede depois


@com_jogo
def teste_pacote_sem_nada_diferente_e_pacote_fechado():
    with medida(), pacote({}) as ident:
        r = v.cena(ident, 'RAW_Run', maximo=2)
        assert set(r['origem'].values()) == {'jogo'} and any('nada do que' in a for a in r['avisos'])
        for faz in (lambda: v.cena('mod-outro-zed/0', 'Run'), lambda: v.clipes_pacote('mod-outro-zed/0'), lambda: v.clipes_pacote('zed/0')):
            try:
                faz()
            except ValueError as e:
                assert 'pacote' in str(e), e
            else:
                raise AssertionError('aceitou')


@com_jogo
def teste_lista_do_pacote_segue_a_do_visor():
    from forja import visor, visor_catalogo
    assert v.ACOES == visor_catalogo.ACOES
    for ident in ('zed/0', 'viego/0'):
        ref, wad = v._oficial(ident)
        f = v.cor.DoJogo(wad)
        try:
            meus = v._clipes_do_grafo(f, v.cor.Ficha(f, ref['ch'], int(ref['skin'])).grafo())
        finally:
            f.fecha()
        dele = visor._clipes(visor._ficha(ident)['grafo'])
        assert list(meus.items()) == list(dele.items()), [(k, meus.get(k), dele.get(k)) for k in {*meus, *dele} if meus.get(k) != dele.get(k)][:5]


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from teste_base import uma
    return sum(uma(n[6:], f).startswith('REPROVADO') for n, f in list(globals().items()) if n.startswith('teste_') and callable(f))


if __name__ == '__main__':
    sys.exit(main())
