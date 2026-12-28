"""Ensaios em memória, sem jogo ou banco."""
import json
from types import SimpleNamespace
import numpy as np
from forja import visor_metricas as vm
from forja.esqueleto import Esqueleto


def _pose(angulos, fps=30., nomes=('Pelvis', 'Spine1', 'Neck')):
    E = Esqueleto.__new__(Esqueleto)
    E.nomes = list(nomes)
    n, m = len(angulos), len(nomes)
    E.ordem = list(range(m))
    E.pai, E.infl = np.arange(m) - 1, np.arange(m)
    E.bind = np.tile(np.eye(4), (m, 1, 1))
    E.bind[:, 2, 3] = np.linspace(0., 1., m)
    E.inv = np.linalg.inv(E.bind)
    E.sk = SimpleNamespace(ossos=[SimpleNamespace(inversa=np.array([0., -50.*i, 0., 1., 1., 1., 0., 0., 0., 1.])) for i in range(m)])
    W = np.tile(E.bind, (n, 1, 1, 1))
    a = np.radians(angulos)[:, None]
    W[..., 1, 3] = -np.sin(a) * E.bind[:, 2, 3]
    W[..., 2, 3] = np.cos(a) * E.bind[:, 2, 3]
    T = np.zeros((n, m, 3))
    R = np.tile([0., 0., 0., 1.], (n, m, 1))
    return 'sintetico/0', 'Spell1', E, T, R, np.ones_like(T), W, fps


def _ler(f, args):
    r = f(*args)
    json.dumps(r, allow_nan=False)
    m = {x['id']: x['valores'] for x in r['metricas']}
    assert len(m) == len(r['metricas']) and all(len(v) == len(args[-2]) for v in m.values())
    return m


def teste_perfil_velocidade_e_sinal():
    m = _ler(vm.medir, _pose([10., -10.], 20.))
    assert list(m)[:4] == ['tronco', 'arco', 'agora', 'maximo']
    for k, v in zip(m, ([10, -10], 20, -400, 400)):
        np.testing.assert_allclose(m[k], v)
    m = _ler(vm.medir, _pose([179., -179.], 60.))
    np.testing.assert_allclose(m['agora'], 120.)


def teste_ausencia_e_quadro_unico():
    a = _pose([5.])
    m = _ler(vm.medir, a)
    assert m['agora'] == m['maximo'] == [None]
    assert _ler(vm.detalhe, a)['osso:0:vel'] == [None]
    b = _pose([0., 0., 0.], nomes=('A', 'B', 'C'))
    assert _ler(vm.medir, b)['tronco'] == [None]*3
    assert vm.medir(*b)['avisos']


def teste_unidades_e_quaternion():
    args = _pose([0., 0., 0.], 10.)
    args[-2][:, 0, 0, 3] = [0, .1, .3]
    args[4][1, 0] *= -1
    args[4][2, 0] = [0., 0., 1., 0.]
    m = _ler(vm.detalhe, args)
    assert m['osso:0:giro'][0] is None
    np.testing.assert_allclose(m['osso:0:giro'][1:], [0., 1800.])
    np.testing.assert_allclose(m['osso:0:vel'][1:], [1., 2.])


def teste_ciclo_sem_quadro_extra():
    args = _pose(10*np.sin(np.arange(32)*np.pi/16))
    m = _ler(vm.medir, args)
    assert m['resumo:sem_repetir'][0] == 1 and m['resumo:n'][0] == 32
    assert m['agora'][0] > 0 and m['agora'][16] < 0
    assert not (m.keys() & _ler(vm.detalhe, args).keys())


def teste_extensao_compressao_e_lacuna():
    args = _pose([0.]*9)
    W = args[-2]
    W[:, 2, 2, 3] = [1, 1.1, 1.04, 1.01, 1, .9, .97, .99, 1.2]
    r = vm.medir(*args)
    eventos = [(e['nome'].split()[0], e['inicio'], e['fim']) for e in r['eventos']]
    assert eventos == [('Extensão', 1, 2), ('Compressão', 5, 6), ('Extensão', 8, 8)], eventos
    W[3, 2, 2, 3] = np.nan
    m = _ler(vm.medir, args)
    assert m['tronco'][3] is None and all(v is None for v in m['arco'])


def teste_apoio_por_tornozelo():
    args = _pose([0.]*31, nomes=('Pelvis', 'L_Foot', 'R_Foot'))
    W = args[-2]
    t = np.arange(31) * (2*np.pi/30)
    for i, sinal in ((1, 1), (2, -1)):
        W[:, i, 1, 3] = .2*sinal*np.sin(t)
        W[:, i, 2, 3] = .1*(1-sinal*np.cos(t))
    p = vm._Painel(W, 30.)
    vm._apoio(p, args[2], W[..., :3, 3], dict(pe_l=1, pe_r=2), 1., dict(apoio=True, sem_repetir=False))
    assert len(p.eventos) == 3
    for m in p.metricas:
        ativo = np.zeros(31)
        for e in p.eventos:
            if e['osso'] == m['osso']:
                ativo[e['inicio']:e['fim']+1] = 1
        np.testing.assert_equal(ativo, m['valores'])


def teste_cotovelo_esquerdo():
    args = _pose([0., 0.], nomes=('Pelvis', 'Spine1', 'Neck', 'L_Shoulder', 'L_Elbow', 'L_Hand'))
    W = args[-2]
    W[1, 5, :3, 3] = [.2, 0., .8]
    m = _ler(vm.medir, args)
    np.testing.assert_allclose(m['junta:bracos:l:cotovelo_dobra'], [0., 90.])
    assert 'junta:bracos:r:cotovelo_dobra' not in m


def teste_perfil_estimado_e_hierarquia():
    for ponta in ('Neck', 'Chest'):
        args = _pose([23., 24.], nomes=('Pelvis', 'Aux', ponta))
        r = vm.medir(*args)
        assert all('estimativa' in m['origem'] and m['osso'] == 'Pelvis → ' + ponta for m in r['metricas'][:4])
        assert any('eixos anatômicos equivalentes' in a for a in r['avisos'])
        np.testing.assert_allclose(r['metricas'][0]['valores'], [23., 24.])
        args[2].pai[2] = -1
        r = vm.medir(*args)
        assert all(m['valores'] == [None, None] for m in r['metricas'][:4])
        assert any('Sem eixo correspondente' in a for a in r['avisos'])
    r = vm.medir(*_pose([23., 24.]))
    assert all('estimativa' not in m['origem'] for m in r['metricas'][:4])
