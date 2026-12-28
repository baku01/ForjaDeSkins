"""Medidas 2D em figuras sintéticas de resposta conhecida: mutação que deve mexer, mutação que não deve, câmera, vazio e tempo.

  .venv/bin/python -B -m testes.teste_visao
"""
import functools
import json
import sys
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forja import visao as v                                                    # noqa: E402

N = 440
RUIDO = np.random.default_rng(7).integers(30, 220, (N // 4 + 40, N // 4 + 40, 3)).repeat(4, 0).repeat(4, 1).astype(np.uint8)


def com_cv(f):
    @functools.wraps(f)
    def prova():
        return v.falta() or f()
    return prova


def figura(dx=0, dy=0, braco=0, fundo=0, pintura=None):
    """Tronco de 120 x 240 e um braço de 40 x 120 que sobe `braco` px. -> (rgba, região). A pintura anda junto com cada peça."""
    x, r = np.full((N, N, 4), fundo, np.uint8), np.full((N, N), 255, np.uint8)
    x[..., 3] = 0
    P = RUIDO if pintura is None else pintura
    for y, c, a, l, regiao, sobe in ((100, 150, 240, 120, 1, 0), (160, 270, 120, 40, 2, braco)):
        s = np.s_[y + dy - sobe:y + dy - sobe + a, c + dx:c + dx + l]
        x[s][..., :3], x[s][..., 3], r[s] = P[y:y + a, c:c + l], 255, regiao
    return x, r


def serie(L, quadros, total, fps=30):
    m, avisos = v.clipe([v.ler(*x) for x in L], quadros, total, fps)
    json.dumps(m, allow_nan=False)
    assert all(len(x['valores']) == total and x['grupo'] == 'Visão 2D' and x['id'].startswith('cv:') and x['unidade'] and x['metodo'] == v.METODO for x in m)
    assert len({x['id'] for x in m}) == len(m)
    return {x['id'][3:]: x['valores'] for x in m}, avisos


@com_cv
def teste_silhueta_conhecida():
    x = np.zeros((N, N, 4), np.uint8)
    x[100:300, 120:220] = 200, 200, 200, 255
    r = v.quadro(x)
    assert r.keys() == v.MEDIDAS.keys() and abs(r['area'] - 100 * 20000 / N**2) < 1e-3 and (r['centro_x'], r['centro_y']) == (round(170 / N, 4), round(200 / N, 4)), r
    assert r['simetria'] > .98 and r['solidez'] == 1 and r['fragmentos'] == 1 and r['fragmentos_area'] == r['contraste'] == r['nitidez'] == r['bordas'] == 0, r
    x[50:70, 300:320] = 200, 200, 200, 255                                                         # um pedaço solto de 400 px
    s = v.quadro(x)
    assert s['fragmentos'] == 2 and abs(s['fragmentos_area'] - 100 * 400 / 20400) < 1e-3 and s['solidez'] < .8 and s['simetria'] < r['simetria'] and s['contorno'] > r['contorno'], s


@com_cv
def teste_pintura_nao_ve_fundo_nem_borda():
    import cv2
    a = v.quadro(figura()[0])
    assert a == v.quadro(figura(fundo=255)[0]), 'a cor escondida sob o alfa zero entrou na conta'
    x, _ = figura()
    borda = v._mascara(x) - cv2.erode(v._mascara(x), np.ones((3, 3), np.uint8))
    x[borda > 0, :3] = 255                                                                         # um risco branco só na borda
    assert v.quadro(x) == a
    b = v.quadro(figura(pintura=cv2.GaussianBlur(RUIDO, (0, 0), 2))[0])
    c = v.quadro(figura(pintura=np.uint8(RUIDO * .5))[0])
    assert b['nitidez'] < .4 * a['nitidez'] and b['bordas'] < a['bordas'], (a, b)
    assert abs(c['contraste'] / a['contraste'] - .5) < .02 and abs(c['luminancia'] / a['luminancia'] - .5) < .02, (a, c)
    assert all(a[k] == b[k] == c[k] for k in ('area', 'simetria', 'solidez', 'contorno')), 'pintura mexeu na silhueta'


@com_cv
def teste_camera_nao_vira_movimento_proprio():
    """A figura inteira anda 8 px por quadro para a direita e 4 para cima; depois só o braço sobe."""
    camera, _ = serie([figura(8 * i, -4 * i) for i in range(4)], range(4), 4)
    t = np.sqrt(120 * 240 + 40 * 120)
    assert camera['fluxo:residual'][0] is None
    assert np.allclose(camera['fluxo:global_x'][1:], 8 * 30 / t, rtol=.05) and np.allclose(camera['fluxo:global_y'][1:], -4 * 30 / t, rtol=.08), camera['fluxo:global_x']
    assert max(camera['fluxo:residual'][1:]) < .06 * 8 * 30 / t and min(camera['fluxo:confianca'][1:]) > 80, camera['fluxo:residual']
    braco, _ = serie([figura(8 * i, -4 * i, braco=6 * i) for i in range(4)], range(4), 4)
    for a, b, c in zip(braco['fluxo:residual:bracos'][1:], braco['fluxo:residual:tronco'][1:], camera['fluxo:residual'][1:]):
        assert abs(a / (6 * 30 / t) - 1) < .25 and a > 5 * b and a > 5 * c, (a, b, c)


@com_cv
def teste_intervalo_real_e_buracos():
    """O mesmo passo em quatro quadros vale um quarto da velocidade, e quadro não desenhado fica sem valor."""
    L = [figura(8 * i) for i in range(3)]
    junto, sem = serie(L, [0, 1, 2], 3)
    salto, com = serie(L, [0, 4, 8], 9)
    assert np.allclose(np.array(salto['fluxo:global_x'])[[4, 8]].astype(float) * 4, junto['fluxo:global_x'][1:], rtol=1e-3)
    assert all([x is None for x in y] == [q % 4 != 0 or (k.startswith('fluxo') and q == 0) for q in range(9)] for k, y in salto.items())
    assert not sem and '3 quadros desenhados de 9' in com[0], com


@com_cv
def teste_vazio():
    nada = np.zeros((N, N, 4), np.uint8), np.full((N, N), 255, np.uint8)
    r = v.quadro(nada[0])
    assert r['area'] == r['fragmentos'] == 0 and all(x is None for k, x in r.items() if k not in ('area', 'fragmentos')) and v.contornos(nada[0]) == []
    m, avisos = serie([nada, nada], [0, 1], 2)
    assert m.keys() == {'area', 'fragmentos'} and 'nenhuma figura' in avisos[0]
    m, _ = serie([figura(), nada, figura()], [0, 1, 2], 3)
    assert not any(k.startswith('fluxo') for k in m) and m['area_relativa'] == [1, 0, 1] and m['solidez'][1] is None
    pouca = nada[0].copy()
    pouca[10:14, 10:14] = 255
    assert v.quadro(pouca)['contraste'] is None and v.quadro(pouca)['area'] > 0
    for ruim in (np.zeros((9, 9, 3), np.uint8), np.zeros((9, 9, 4)), np.zeros((0, 9, 4), np.uint8)):
        try:
            v.quadro(ruim)
        except ValueError:
            continue
        raise AssertionError('aceitou')


@com_cv
def teste_contornos_limitados():
    import cv2
    x, _ = figura()
    C = v.contornos(x)
    assert len(C) == 1 and C[0][0] == C[0][-1] and len(C[0]) < 15
    m = np.zeros((N, N), np.uint8)
    cv2.fillPoly(m, [np.int32(np.round(np.array(C[0]) * N - .5))], 1)
    assert (m != v._mascara(x)).sum() < 20                                                         # refaz a figura
    g = np.random.default_rng(1).random((N, N)) > .5
    x[..., 3] = 255 * cv2.dilate(np.uint8(g), np.ones((2, 2), np.uint8))
    x[::9, :, 3] = 0
    C = v.contornos(x)
    assert 0 < len(C) <= v.LINHAS and sum(map(len, C)) <= v.PONTOS and 0 <= np.min([np.min(c) for c in C]) and np.max([np.max(c) for c in C]) <= 1


def teste_sem_opencv_diz_e_nao_quebra():
    with patch.object(v, 'cv2', None):
        x, r = figura()
        assert v.ler(x, r) is None and v.contornos(x) == [] and set(v.quadro(x).values()) == {None}
        assert v.clipe([None], [0], 1, 30) == ([], ['Visão 2D indisponível: OpenCV não está instalado na .venv'])


@com_cv
def teste_tempo():
    """60 quadros de 440 px, o teto de uma cena, num thread só."""
    F = [figura(i, 0, i) for i in range(60)]
    t = time.process_time()
    L = [v.ler(*x) for x in F]
    a = time.process_time() - t
    v.clipe(L, range(60), 60, 30)
    b = time.process_time() - t - a
    peso = sum(y.nbytes for x in L for y in x.values() if isinstance(y, np.ndarray))
    print(f'          60 quadros: leitura {a:.2f} s, fluxo {b:.2f} s, {peso / 1e6:.1f} MB guardados')
    assert a + b < 8 and peso < 12e6


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from teste_base import uma
    return sum(uma(n[6:], f).startswith('REPROVADO') for n, f in list(globals().items()) if n.startswith('teste_') and callable(f))


if __name__ == '__main__':
    sys.exit(main())
