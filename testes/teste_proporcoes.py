"""SKL e SKN sintéticos com medidas conhecidas. .venv/bin/python -B -m testes.teste_proporcoes"""
import json
import struct
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from forja import formatos as fm, proporcoes as pr
from forja.esqueleto import base_jogo, mover, para_jogo
from forja.malha import tubo


@lru_cache(16)
def corpo(escala=1., dobrado=False, mao=.2, raio=.05, extra=False, solto=False, dedos=True):
    """Repouso em T. Cada tubo tem peso em um único osso, salvo os dedos."""
    ossos, vertices, faces, subs = [], [], [], []
    def osso(nome, pai, p):
        ossos.append((nome, pai, base_jogo(mover(np.array(p) * escala))))
        return len(ossos)

    def parte(nome, i, a, b, r, dedo=None):
        p, f, uv, t = tubo(np.linspace(a, b, 13), r, 12)
        v = np.zeros(len(p), fm.VERTICE[52])
        v['p'], v['uv'], v['b'][:, 0], v['w'][:, 0] = para_jogo(p * escala), uv, i, 1.
        if dedo:
            v['b'][t >= .5, 0] = dedo
        n = sum(map(len, vertices))
        subs.append((nome, n, len(v), sum(x.size for x in faces), f.size))
        vertices.append(v)
        faces.append(f[:, ::-1].ravel() + n)

    bacia = osso('Pelvis', 0, (0, 0, .9))
    peito = osso('Spine3', bacia, (0, 0, 1.4))
    pescoco = osso('Neck', peito, (0, 0, 1.48))
    cabeca = osso('Head', pescoco, (0, 0, 1.6))
    parte('torso', bacia, (0, 0, .80), (0, 0, 1.47), .16)
    parte('neck', pescoco, (0, 0, 1.48), (0, 0, 1.6), .045)
    parte('head', cabeca, (0, 0, 1.60), (0, 0, 1.8), .095)
    for nome, s in [('L_', 1), ('R_', -1)]:
        a, b = np.array([s * .2, 0, 1.4]), np.array([s * .5, 0, 1.4])
        eixo = np.array([0, -1, 0] if dobrado else [s, 0, 0])
        c = b + .25 * eixo
        ombro = osso(nome + 'Shoulder', peito, a)
        cotovelo = osso(nome + 'Elbow', 0 if solto and s == 1 else ombro, b)
        pulso = osso(nome + 'Hand', cotovelo, c)
        indice = None
        if dedos:
            indice = osso(nome + 'Index1', pulso, c + .10 * eixo)
            osso(nome + 'Index2', indice, c + .16 * eixo)
        parte(nome + 'arm', ombro, a, b, raio if s == 1 else .05)
        parte(nome + 'forearm', cotovelo, b, c, .04)
        parte(nome + 'hand', pulso, c, c + (mao if s == 1 else .2) * eixo, .032, indice)
        x = s * .10
        coxa = osso(nome + 'Hip', bacia, (x, 0, .9))
        joelho = osso(nome + 'Knee', coxa, (x, 0, .47))
        pe = osso(nome + 'Foot', joelho, (x, 0, .05))
        dedo = osso(nome + 'Toe', pe, (x, -.13, .05))
        parte(nome + 'thigh', coxa, (x, 0, .9), (x, 0, .47), .075)
        parte(nome + 'shin', joelho, (x, 0, .47), (x, 0, .05), .06)
        parte(nome + 'foot', pe, (x, .06, .05), (x, -.18, .05), .05, dedo)
        if s == 1 and extra:
            parte('Sword', pulso, c, c + 4 * eixo, .005)
            parte('Claws', pulso, c, c + 2 * eixo, .006)
            parte('detalhe', pulso, c + .4 * eixo, c + 3 * eixo, .08)
            parte('extra', osso('L_Weapon', pulso, c), c, c + 5 * eixo, .004)
            parte('Hat', cabeca, (0, 0, 1.8), (0, 0, 4.), .10)
    with TemporaryDirectory() as d:
        skl, skn = Path(d) / 'x.skl', Path(d) / 'x.skn'
        h, i = fm.nu.elf('Root'), [0., 0., 0., 1., 1., 1., 0., 0., 0., 1.]
        raiz = struct.pack('<IIIHH7I', 181, 0x22FD4FC3, 0, 0, 1, 1, 64, 164, 172, 176, 176, 176)
        skl.write_bytes(raiz.ljust(64, b'\0') + struct.pack('<HhhHIf20fI', 0, 0, -1, 0, h, 1., *i, *i, 16)
                        + struct.pack('<IIHxx', 0, h, 0) + b'Root\0')
        fm.acrescentar_ossos(skl, skl, ossos)
        fm.gravar_skn(skn, subs, np.concatenate(faces), np.concatenate(vertices))
        return skl.read_bytes(), skn.read_bytes()


def medir(*args, **opcoes):
    r = pr.medir(*args, **opcoes)
    json.dumps(r, allow_nan=False)
    m, f = r['medidas'], r['lacunas']
    assert set(m).isdisjoint(f) and m.keys() | f.keys() == pr.CAMPOS.keys()
    assert all(v > 0 for v in m.values()) and all(f.values())
    assert r['confianca'].keys() == m.keys() and r['versao'] == pr.VERSAO
    return r


def teste_metros():
    r = medir(*corpo())
    v = r['medidas']
    assert not r['lacunas'], r['lacunas']
    for k, esperado in dict(altura=1.8, osso_braco_l=.3, osso_antebraco_r=.25, osso_pescoco=.12, osso_dedos_l=.06,
                            comprimento_mao_l=.2, comprimento_dedos_r=.1, comprimento_pe_l=.24, comprimento_dedos_pe_l=.05,
                            largura_torax=.32, profundidade_quadril=.32, espessura_braco_l=.10, envergadura=1.90).items():
        assert abs(v[k] - esperado) < .012, (k, v[k], esperado)
    assert pr.CAMPOS['comprimento_mao_l']['lado'] == 'e' and pr.CAMPOS['osso_pe_r']['lado'] == 'd'


def teste_ossos_fixos_malha_muda():
    skl, skn = corpo()
    novo, deformada = corpo(mao=.32, raio=.08)
    assert novo == skl
    a, b = [medir(skl, m)['medidas'] for m in (skn, deformada)]
    for k in ('osso_braco_l', 'osso_palma_l', 'osso_dedos_l', 'comprimento_mao_r', 'altura'):
        assert a[k] == b[k]
    for k in ('comprimento_mao_l', 'espessura_braco_l', 'mao_por_antebraco_l'):
        assert b[k] > 1.45 * a[k]
    assert .10 < b['envergadura'] - a['envergadura'] < .13


def teste_envergadura_e_postura():
    a, b = [medir(*corpo(dobrado=d))['medidas'] for d in (False, True)]
    assert abs(a['envergadura'] - b['envergadura']) < .001
    assert b['envergadura_repouso'] < a['envergadura_repouso'] - .8


def teste_aderecos_visibilidade_e_falhas_locais():
    a = medir(*corpo())['medidas']
    b = medir(*corpo(extra=True))['medidas']
    assert a == b, {k: (a[k], b.get(k)) for k in a if a[k] != b.get(k)}
    r = medir(*corpo(), visiveis=['R_hand'])
    assert 'comprimento_mao_l' in r['lacunas'] and 'comprimento_mao_r' in r['medidas']
    r = medir(*corpo(), visiveis=[])
    assert 'osso_braco_l' in r['medidas'] and 'altura' in r['lacunas'] and 'envergadura' in r['lacunas']
    r = medir(*corpo(solto=True))
    assert 'osso_braco_l' in r['lacunas'] and 'envergadura' in r['lacunas']
    r = medir(*corpo(dedos=False))
    assert 'comprimento_dedos_l' in r['lacunas'] and 'comprimento_mao_l' in r['medidas']


def teste_escala():
    a, b = [medir(*corpo(escala=s))['medidas'] for s in (1., 2.)]
    for k, x in a.items():
        np.testing.assert_allclose(b[k], x * (2 if pr.CAMPOS[k]['unidade'] == 'm' else 1), rtol=.001)


def teste_criatura_e_bytes_invalidos():
    from forja.decisao.exemplo import criar
    with TemporaryDirectory() as d:
        p = criar(Path(d) / 'arraia') / 'original'
        r = medir((p / 'corpo.skl').read_bytes(), (p / 'corpo.skn').read_bytes())
        assert 'altura' in r['lacunas'] and 'envergadura' in r['lacunas'] and 'osso_tronco' in r['medidas']
    skl, skn = corpo()
    for a, b in [(b'?', skn), (skl, b'?'), (skl, skn[:15]), (None, skn)]:
        try:
            pr.medir(a, b)
        except ValueError:
            continue
        raise AssertionError('aceitou entrada inválida')


if __name__ == '__main__':
    for nome, teste in list(globals().items()):
        if nome.startswith('teste_'):
            teste()
            print('ok', nome)
