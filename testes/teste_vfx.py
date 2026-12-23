"""Provas do censo de efeitos (forja/base/efeitos_*.py): contas contra casos de resposta conhecida. As que leem o banco ou o guia só rodam onde eles existem."""
import json
import struct
import sys
import tempfile
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forja import formatos as fm                                                  # noqa: E402
from forja.base import banco, efeitos_censo as c, efeitos_resumo as r             # noqa: E402

perto = lambda a, b, tol=1e-6: np.allclose(a, b, atol=tol)


def teste_cor():
    s, v, g = c.sv(np.array([[1, 0, 0], [1, 1, 1], [.5, .25, .25], [0, 0, 0.]]))
    assert perto(s[:3], [1, 0, .5]) and np.isnan(s[3])                    # preto não tem saturação
    assert perto(v, [1, 1, .5, 0]) and perto(g[:2], [.2126, 1])


def teste_mistura():
    chao, cor, a = np.array([.2, .4, .6]), np.array([[.5, .5, .5]]), np.array([.5])
    assert perto(c.compor(cor, a, 'alfa', chao), [[.35, .45, .55]])
    assert perto(c.compor(cor, a, 'soma', chao), [[.45, .65, .85]])
    assert perto(c.compor(cor, a, 'fabrica', chao), c.compor(cor, a, 'soma', chao))
    assert perto(c.compor(cor, a, 'mult', chao), chao * .75)
    assert perto(c.compor(cor, a, 'subtrai', chao), [[0, .15, .35]])
    assert perto(c.compor(np.array([[9., 9, 9]]), np.ones(1), 'soma', chao), 1)      # estoura em branco, não passa


def teste_quantis():
    x = np.arange(100) / 100.
    assert perto(c.quantis(x, np.ones(100), (50,)), .495, .01)
    assert perto(c.quantis(np.array([.1, .9]), np.array([99., 1]), (50,)), .1, .02)  # o peso manda
    assert c.quantis(np.array([np.nan]), np.ones(1)) == [None] * 3
    h = c.histo(np.array([0, .999, 1., np.nan]), np.ones(4))
    assert h[0] == 1 and h[-1] == 2 and h.sum() == 3


def teste_nomes():
    assert c.limpo('Ahri_Skin27_Q_MisChild02') == 'q_mis_child02'
    for n, p in (('Ahri_Base_Q_mis', 'missil'), ('Ahri_Skin27_E_tar', 'impacto'), ('Lux_Base_Death', 'morte'), ('Kayle_Base_BA_Swipe', 'golpe'), ('Zed_Skin68_Z_Recall_Spin_03', 'recall'),
                 ('Aatrox_Skin31_Q_Indicator_03', 'indicador'), ('Jinx_Base_Q_Rocket_GroundAOE', 'area'), ('Garen_Base_Xyz', 'outro')):
        assert c.papel_do_nome(n) == p, (n, c.papel_do_nome(n))
    assert [c.slot(n) for n in ('Ahri_Base_Q_mis', 'Ahri_Base_BA_tar', 'Ahri_Base_P_buf', 'Ahri_Base_Death')] == ['Q', 'ataque', 'passiva', None]


def teste_envelope():
    y = np.interp(c.U, [0, .2, .6, 1], [0, 1, 1, 0])                      # trapézio: 90 % em 0,18 e 0,64; 10 % em 0,96
    pico, sobe, segura, desce = c._marcos(y)
    assert perto([sobe, segura, desce], [.18, .46, .32], .03) and .2 <= pico <= .6
    assert c._marcos(np.zeros_like(c.U)) is None


def _camada(**k):
    return dict(desenha=True, laco=False, atraso=0., dura=0., vida=1., unica=True, taxa=1., op=np.interp(c.U, [0, .5, 1], [0, 1, 0])) | k


def teste_relogio():
    t = c.tempo([_camada()])                                               # triângulo de 1 s: pico no meio, metade 0,25 s depois, acima de 10 % por 0,9 s
    assert perto([t['energia_pico_s'], t['energia_meia_s'], t['visivel_s']], [.5, .25, .9], .012), t
    t = c.tempo([_camada(), _camada(atraso=1., taxa=3.)])                  # a segunda, mais forte, manda no pico
    assert perto(t['energia_pico_s'], 1.5, .02) and t['camadas_no_pico'] == 1
    assert c.tempo([_camada(laco=True)]) == {}                             # sem fim não tem duração


def teste_sinal():
    a, b = {str(i): i + 1. for i in range(10)}, {str(i): float(i) for i in range(10)}
    t = r.sinal(a, b)
    assert t['n'] == 10 and t['ganha'] == 1 and t['efeito'] == 1 and perto(t['p'], 2 / 1024)
    assert r.sinal(b, a)['efeito'] == -1 and 'p' not in r.sinal({'x': 1}, {'x': 2})
    assert r.sinal(a, a)['efeito'] == 0                                    # tudo empatado


def teste_malha_do_efeito():
    """As três formas de .scb que a Riot usa dão a mesma malha: 3.2, 3.2 com cor por face no fim e 2.2 (sem o campo a mais)."""
    V, F = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1.]]), np.array([[0, 1, 2], [0, 2, 3]])
    UV = np.arange(12).reshape(2, 3, 2) / 12
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / 'a.scb'
        fm.gravar_scb(p, V, F, UV)
        b = p.read_bytes()
        cor_v = b[:176] + struct.pack('<I', 1) + b[180:180 + 48] + b'\xff' * 16 + b[180 + 48:]
        for caso in (b, b + b'\x7f' * 18, b[:8] + struct.pack('<HH', 2, 2) + b[12:176] + b[180:], cor_v):
            p.write_bytes(caso)
            v, f, uv = fm.ler_scb(p)
            assert perto(v, V) and (f == F).all() and perto(uv, UV)


def teste_guia():
    if not (r.REF / 'guia_vfx_p13_valor.png').exists():
        return 'sem as páginas do guia'
    v = r.ler_guia()['valor']
    assert v['vfx'][0] < 5 < 90 < v['vfx'][1] and v['interface'][0] > 85 and v['cenario'][1] < 50, v


def teste_banco():
    """O que está gravado fecha: camadas somam, todo emissor tem sistema, colunas rotuladas."""
    try:
        n = banco.consultar('SELECT count(*) AS n, sum(emissores) AS e FROM vfx_sistemas')[0]
    except Exception:                                                      # noqa: BLE001 - banco ainda não gerado
        return 'sem banco'
    e = banco.consultar('SELECT count(*) AS n FROM vfx_emissores')[0]['n']
    assert n['n'] >= 5000 and e >= 30000 and n['e'] == e, (n, e)
    assert banco.consultar('SELECT count(DISTINCT ch) AS n FROM vfx_skins WHERE skin = 0')[0]['n'] >= 170
    for t in ('vfx_sistemas', 'vfx_emissores'):
        tem = {x['name'] for x in banco.consultar(f"SELECT name FROM pragma_table_info('{t}')")}
        falta = tem - set(' '.join(c.COLUNAS[t].values()).split())
        assert not falta, f'{t}: colunas sem rótulo {falta}'


if __name__ == '__main__':
    for n, f in [x for x in globals().items() if x[0].startswith('teste_')]:
        f()
        print('ok', n)
