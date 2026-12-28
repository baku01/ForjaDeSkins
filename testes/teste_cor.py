"""Provas das contas de cor (forja/base/cor.py), sem nenhum arquivo da Riot."""
import numpy as np
from forja.base import cor

# Sharma, Wu e Dalal (2005), tabela 1: L1 a1 b1 L2 a2 b2 ΔE00
SHARMA = np.array([float(x) for x in '''
50 2.6772 -79.7751 50 0 -82.7485 2.0425
50 3.1571 -77.2803 50 0 -82.7485 2.8615
50 2.8361 -74.0200 50 0 -82.7485 3.4412
50 -1.3802 -84.2814 50 0 -82.7485 1.0000
50 -1.1848 -84.8006 50 0 -82.7485 1.0000
50 -0.9009 -85.5211 50 0 -82.7485 1.0000
50 0 0 50 -1 2 2.3669
50 -1 2 50 0 0 2.3669
50 2.4900 -0.0010 50 -2.4900 0.0009 7.1792
50 2.4900 -0.0010 50 -2.4900 0.0010 7.1792
50 2.4900 -0.0010 50 -2.4900 0.0011 7.2195
50 2.4900 -0.0010 50 -2.4900 0.0012 7.2195
50 -0.0010 2.4900 50 0.0009 -2.4900 4.8045
50 -0.0010 2.4900 50 0.0010 -2.4900 4.8045
50 -0.0010 2.4900 50 0.0011 -2.4900 4.7461
50 2.5 0 50 0 -2.5 4.3065
50 2.5 0 73 25 -18 27.1492
50 2.5 0 61 -5 29 22.8977
50 2.5 0 56 -27 -3 31.9030
50 2.5 0 58 24 15 19.4535
50 2.5 0 50 3.1736 0.5854 1.0000
50 2.5 0 50 3.2972 0 1.0000
50 2.5 0 50 1.8634 0.5757 1.0000
50 2.5 0 50 3.2592 0.3350 1.0000
60.2574 -34.0099 36.2677 60.4626 -34.1751 39.4387 1.2644
63.0109 -31.0961 -5.8663 62.8187 -29.7946 -4.0864 1.2630
61.2901 3.7196 -5.3901 61.4292 2.2480 -4.9620 1.8731
35.0831 -44.1164 3.7933 35.0232 -40.0716 1.5901 1.8645
22.7233 20.0904 -46.6940 23.0331 14.9730 -42.5619 2.0373
36.4612 47.8580 18.3852 36.2715 50.5065 21.2231 1.4146
90.8027 -2.0831 1.4410 91.1528 -1.6435 0.0447 1.4441
90.9257 -0.5406 -0.9208 88.6381 -0.8985 -0.7239 1.5381
6.7747 -0.2908 -2.4247 5.8714 -0.0985 -2.2286 0.6377
2.0776 0.0795 -1.1350 0.9033 -0.0636 -0.5514 0.9082'''.split()]).reshape(-1, 7)


def teste_ciede2000():
    """Os 34 pares publicados, nos dois sentidos, em vetor."""
    assert len(SHARMA) == 34
    a, b, certo = SHARMA[:, :3], SHARMA[:, 3:6], SHARMA[:, 6]
    assert np.abs(cor.ciede2000(a, b) - certo).max() < 1e-4, np.round(cor.ciede2000(a, b) - certo, 4)
    assert np.abs(cor.ciede2000(b, a) - certo).max() < 1e-4
    assert np.allclose(np.diag(cor.ciede2000(a[:, None], b[None])), certo, atol=1e-4)


def teste_espacos_de_cor():
    v = cor.lab(np.array([1., 0, 0]))
    assert np.abs(v - [53.24, 80.09, 67.20]).max() < .02 and np.abs(cor.lab(np.ones(3)) - [100, 0, 0]).max() < 1e-6
    assert np.abs(cor.oklch(np.array([1., 0, 0])) - [.62796, .25768, 29.234]).max() < 1e-3
    x = np.random.default_rng(1).random((500, 3))
    assert np.abs(cor.de_oklab(cor.oklab(x)) - x).max() < 1e-5 and np.abs(cor.srgb(cor.linear(x)) - x).max() < 1e-9
    assert np.allclose(cor.hsv(np.array([.2, .4, .8])), [220, .75, .8])


def teste_paleta_e_harmonia():
    """Três cores em 70, 25 e 5 %: volta a mesma paleta, com o acento reconhecido; e os moldes de matiz."""
    c = np.array([[.1, .12, .3], [.3, .35, .6], [.95, .6, .1]])
    x = np.repeat(c, [1400, 500, 100], 0) + np.random.default_rng(2).normal(0, .004, (2000, 3))
    P = cor.paleta(x.clip(0, 1), np.ones(2000))
    assert [round(p['pct']) for p in P] == [70, 25, 5] and P[2]['papel'] == 'destaque', P
    assert np.abs([cor.de_hexa(p['hex']) for p in P] - c).max() < .01
    assert cor.distancia(P, P) == 0
    g = lambda *h: cor.harmonia(np.array(h, float), np.full(len(h), .1), np.ones(len(h)))[0]
    assert (g(10, 12, 15), g(10, 190), g(0, 30, 60, 80), g(0, 120, 240)) == ('i', 'I', 'V', 'livre'), (g(10, 12, 15), g(10, 190), g(0, 30, 60, 80), g(0, 120, 240))
    assert cor.harmonia(np.zeros(5), np.zeros(5), np.ones(5))[0] == 'N'


def teste_lista_de_texturas_de_dados_fica_guardada():
    """Ler o dicionário de 235 MB custava 5 s a cada processo que mede cor. Dicionário novo ou arquivo estragado refazem a lista."""
    import tempfile
    from pathlib import Path
    from unittest.mock import patch
    from forja import projeto
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / 'hashes.txt'
        def lista():
            cor.de_dados.cache_clear()
            with patch.object(projeto, 'hashes', lambda baixar=True: p):
                return cor.de_dados()
        assert lista() == frozenset(), 'sem dicionário não há lista, e nada é guardado'
        linha = lambda h, c: f'{h:016x} {c}\n'
        p.write_text(linha(7, 'assets/characters/x/skins/base/x_mask.tex') + linha(8, 'assets/characters/x/skins/base/x_tx_cm.tex') + linha(9, 'assets/characters/x/skins/skin02/x_skin02_mask_tx_cm.tex'))
        assert lista() == {7}, 'a pintura de uma máscara de verdade fica'
        guarda = p.with_name('texturas_de_dados.json')
        hora = guarda.stat().st_mtime_ns
        assert lista() == {7} and guarda.stat().st_mtime_ns == hora, 'a segunda vez não relê'
        p.write_text(linha(2 ** 63 + 5, 'assets/characters/x/skins/base/x_noisescroll.tex'))
        assert lista() == {2 ** 63 + 5}
        guarda.write_text('estragado')
        assert lista() == {2 ** 63 + 5} and [q.name for q in Path(t).iterdir() if q.name.startswith('.')] == []
    cor.de_dados.cache_clear()


def teste_desenho_de_cada_parte():
    """A perna quase lisa do simbionte passava: na média da skin, o emblema e os dentes punham o detalhe no percentil 87. O desenho se mede em cm na pele: textura grande e borrada não passa por nítida."""
    from types import SimpleNamespace
    n, uv = 4000, np.random.default_rng(1).random((4000, 2))
    K = SimpleNamespace(M=np.zeros(2, int), t=np.repeat([0, 1], n // 2), puv=uv)
    y, x = np.mgrid[:512, :512]
    def mede(passo, forca, texel):
        """Listras de `passo` texels, numa pele com `texel` pontos por cm."""
        g = np.uint8(np.clip(128 + forca * np.sign(np.sin(2 * np.pi * x / passo)), 0, 255))
        t = np.dstack([g] * 3)
        fino = np.stack([cor._em_mapa(m, uv) for m in cor._faixas(t)], 1)
        return float(np.median(cor.desenho_local(K, {0: t}, {0: texel}, fino, np.ones(n))))
    assert mede(16, 0, 10) < .01 < mede(16, 20, 10) < mede(16, 60, 10), 'cor chapada não tem desenho, e mais contraste é mais desenho'
    fino, largo = mede(16, 40, 10), mede(256, 40, 10)
    assert largo < .5 * fino, ('faixa de 13 cm é massa, não desenho', fino, largo)
    assert abs(mede(16, 40, 10) - mede(32, 40, 20)) < .15 * fino, 'o mesmo traço em cm, com o dobro de textura, dá o mesmo número'


def teste_regua():
    z = dict(p10=10., p90=30., cortes=[float(x) for x in range(0, 41, 2)])
    r = cor._na_regua(20., z)
    assert r['percentil'] == 50 and r['desvio'] == 0, r
    assert cor._na_regua(40., z)['desvio'] == .5 and cor._na_regua(0., z)['desvio'] == -.5
    assert cor._na_regua(99., z)['percentil'] == 100
    assert abs(cor._p_sinal(9, 1) - 22 / 1024) < 1e-12 and cor._p_sinal(5, 5) == 1


def teste_regua_mora_no_dominio_sem_ciclo():
    """`regua_cor` conta sem ler nem imprimir, `colorimetria` mostra sem carregar `cor`, e os nomes antigos seguem nos dois módulos: são os mesmos objetos."""
    import subprocess
    import sys
    from forja.base import colorimetria as co, regua_cor
    for nome in ('CORTES', '_faixa', '_na_regua', '_p_sinal'):
        assert getattr(cor, nome) is getattr(co, nome) is getattr(regua_cor, nome), nome
    assert co.GRUPOS is regua_cor.GRUPOS and co.paleta is regua_cor.paleta
    conta = ("import sys; from forja.base import colorimetria as co; z = dict(p10=10., p50=20., p90=30., cortes=[float(x) for x in range(0, 41, 2)]); "
             "assert co.tabela(dict(jogo_L50=40.), dict(medidas=dict(jogo_L50=dict(todas=z)))) == 1; assert 'forja.base.cor' not in sys.modules")
    r = subprocess.run([sys.executable, '-B', '-c', conta], cwd=cor.BASE.parent, capture_output=True, text=True, encoding='utf8')
    assert r.returncode == 0 and 'jogo_L50 | 40.0 | 10.0 | 20.0 | 30.0 | 100 | ' in r.stdout and '>> ACIMA' in r.stdout, r.stdout + r.stderr


def teste_tabela_montada_sai_igual_a_impressa():
    """Os blocos não imprimem nada, e a tabela é eles em ordem. Grupo sem percentis guardados falha no mesmo ponto: depois do cabeçalho."""
    import contextlib
    import io
    from forja.base import colorimetria as co, regua_cor
    z = dict(p10=10., p50=20., p90=30., cortes=[float(x) for x in range(0, 41, 2)])
    Z = dict(medidas=dict(jogo_L50=dict(todas=z), jogo_L5=dict(todas=z), jogo_C50=dict(todas=z), jogo_C90=dict(todas={k: v for k, v in z.items() if k != 'cortes'})))

    def mostra(f):
        s = io.StringIO()
        with contextlib.redirect_stdout(s):
            r = f()
        return r, s.getvalue()
    v = dict(jogo_L50=40., jogo_L5=20., jogo_C50=1.)
    for k in (dict(), dict(outra=('padrão', dict(jogo_L50=3))), dict(so_fora=True)):
        blocos, nada = mostra(lambda: list(regua_cor.linhas(v, Z, **k)))
        assert nada == '' and mostra(lambda: co.tabela(v, Z, **k)) == (2, ''.join(t + '\n' for t, _ in blocos))
    assert mostra(lambda: co.tabela({}, Z))[0] == 0
    s = io.StringIO()
    with contextlib.redirect_stdout(s):
        try:
            co.tabela(v | dict(jogo_C90=1.), Z)
        except KeyError as e:
            assert e.args == ('cortes',)
        else:
            raise AssertionError('devia falhar')
    assert s.getvalue().startswith('medida | valor') and '-- Valor' in s.getvalue() and '-- Croma' not in s.getvalue()
