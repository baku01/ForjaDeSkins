"""Visão computacional na régua de estilo e na consulta de referências: contas com imagem inventada, e uma referência real quando há base e jogo. Rode python -B -m testes.teste_visao_estilo."""
import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image

from forja import estilo as E, visao

QUADRADO = np.array([[0, 0], [1, 0], [1, 1], [0, 1.]]), np.array([[0, 1, 2], [0, 2, 3]])


def xadrez(n=256, casa=4, alfa=255):
    y, x = np.mgrid[:n, :n] // casa
    return np.dstack([np.uint8((x + y) % 2 * 160 + 40)] * 3 + [np.full((n, n), alfa, np.uint8)])


def teste_uso_e_sobreposicao_da_uv():
    uv, F = QUADRADO
    m, s = E.uv_no_atlas(uv, F, 128, 64)
    assert m.shape == (128, 64) and m.mean() > .99 and s < 2
    m, s = E.uv_no_atlas(uv / 2, F, 128, 128)
    assert abs(m.mean() - .25) < .02 and not m[70:].any() and not m[:, 70:].any(), 'v cresce para baixo, como na textura'
    _, s = E.uv_no_atlas(uv / 2, np.r_[F, F], 128, 128)
    assert 45 < s <= 50, s
    m, _ = E.uv_no_atlas(uv / 2 + [3, -2], F, 128, 128)
    assert abs(m.mean() - .25) < .02 and m[:60, :60].all(), 'textura repetida volta para o lugar'
    m, s = E.uv_no_atlas(uv, F[:0], 16, 16)
    assert not m.any() and s == 0


def teste_atlas_mede_so_o_que_e_usado():
    uv, F = QUADRADO
    im = xadrez()
    im[128:] = 255                                                                  # lixo branco fora da UV
    r, m = E.pintura_do_atlas(im, uv / 2, F)
    puro, _ = E.pintura_do_atlas(xadrez(), uv / 2, F)
    assert r == puro and (r['largura_px'], r['altura_px']) == (256, 256) and abs(r['uv_usada_pct'] - 25) < 2 and set(E.PINTURA) <= set(r) and r['nitidez'] > 0, r
    im[:64, :128, 3] = 0
    r, _ = E.pintura_do_atlas(im, uv / 2, F)
    assert 48 < r['transparente_na_uv_pct'] < 52 and r['contraste'] is not None
    r, _ = E.pintura_do_atlas(im, uv, F[:0])
    assert r['uv_usada_pct'] == 0 and r['nitidez'] is None and r['transparente_na_uv_pct'] is None


def teste_perda_aponta_o_lugar():
    o = xadrez()
    n = o.copy()
    n[64:96, 128:160, :3] = 120                                                     # casa 4,2 da grade de 8 virou chapada
    n[:32, :32, 3] = 0
    r = E.perda(o, n, np.ones((256, 256), bool))
    casas = {(c['coluna'], c['linha']): c for c in r['casas']}
    assert set(casas) == {(4, 2), (0, 0)} and casas[4, 2]['uv'] == [.5, .25, .625, .375] and casas[4, 2]['detalhe_pct'] < 30, r
    assert abs(r['ficou_transparente_pct'] - 100 / 64) < .1 and r['ficou_opaco_pct'] == 0 and r['detalhe_novo_pct'] < 100
    uso = np.ones((256, 256), bool)
    uso[64:96, 128:160] = uso[:32, :32] = False
    assert E.perda(o, n, uso)['casas'] == [], 'o que nenhum triângulo usa não conta'
    assert E.perda(o, o, uso)['casas'] == [] and E.perda(o, n, uso & False)['detalhe_novo_pct'] is None
    liso = np.full_like(o, 120)
    assert E.perda(liso, liso, uso)['casas'] == [], 'original sem detalhe não tem o que perder'
    assert E.perda(xadrez(512, 8), o, np.ones((256, 256), bool))['comparado_px'] == [256, 256], 'tamanhos diferentes são levados ao menor'


def _modelo(im, nome='Corpo'):
    uv, F = QUADRADO
    return SimpleNamespace(nomes=[nome, 'Escondida'], uv=uv, F=np.r_[F, F], M=np.array([0, 0, 1, 1]), pega=lambda rel: im)


def teste_resumo_do_estilo():
    o = xadrez()
    n = o.copy()
    n[64:96, 128:160, :3] = 120
    with TemporaryDirectory() as d, patch.object(E.fm, 'ler_tex', lambda x: x):
        q = Path(d) / 'a.png'
        x = np.zeros((100, 80, 4), np.uint8)
        x[20:80, 20:60] = xadrez(80)[:60, :40]
        Image.fromarray(x).save(q)
        proj = SimpleNamespace(trabalho=Path(d), cfg=dict(modelo=dict(principal=dict(texturas={'*': 'A/Corpo.tex', 'Escondida': 'b.tex'}))))
        vis = np.array([True, False])
        with contextlib.redirect_stdout(io.StringIO()) as s:
            E._visao(proj, SimpleNamespace(modelo='principal'), 'Run', 3, dict(original=str(q), nova=str(q)), [str(q)], dict(original=(_modelo(o), vis), nova=(_modelo(n), vis)))
        r = json.loads((Path(d) / 'estilo_visao.json').read_text())
    assert (r['clipe'], r['quadro'], r['vista'], r['px']) == ('Run', 3, 'jogo', [480, 480]) and r['opencv'] and any('câmera' in x for x in r['limites'])
    assert set(r['figura']) == {'original', 'nova'} and set(r['figura']['nova']) == set(visao.MEDIDAS) and list(r['referencias']) == ['a']
    a, = r['atlas']
    assert a['textura'] == 'a/corpo.tex' and a['nova']['submeshes'] == ['Corpo'] and not a['igual'] and a['uv_igual'] and [(c['coluna'], c['linha']) for c in a['perda']['casas']] == [(4, 2)], a
    assert '4,2' in s.getvalue() and 'só indício' in s.getvalue() and 'UV mudou' not in s.getvalue()


def teste_textura_sem_alfa_e_opaca():
    """A textura da Annie original é BC1, que vem com 3 canais: `./f estilo` entregava a tabela e morria com IndexError antes da visão computacional."""
    o = xadrez()
    n = o.copy()
    n[64:96, 128:160, :3] = 120
    proj, vis = SimpleNamespace(cfg=dict(modelo=dict(principal=dict(texturas={'*': 'a/corpo.tex'})))), np.array([True, False])
    with patch.object(E.fm, 'ler_tex', lambda x: x):
        lados = lambda a, b: dict(original=(_modelo(a), vis), nova=(_modelo(b), vis))
        igual, = E._atlas(proj, 'principal', lados(o[..., :3], o))
        com, sem = (E._atlas(proj, 'principal', lados(x, n))[0] for x in (o, o[..., :3]))
    assert igual['igual'] and igual['original']['transparente_na_uv_pct'] == 0, igual
    assert com == sem and [(c['coluna'], c['linha']) for c in sem['perda']['casas']] == [(4, 2)], sem


def teste_pose_padrao_e_o_primeiro_parado():
    """Em repouso a arma aberta entra na conta e o número sai errado. Sem `--pose` vale idle1:0; o repouso, só para quem não tem idle1, e dito."""
    from forja import cli
    from forja.projeto import Projeto
    from testes.teste_protecao import gente
    with TemporaryDirectory() as d:
        p = Path(d) / 'a'
        gente(p)
        pediu = []
        with patch.object(cli, 'exigir_catalogo'), patch.object(E, 'estilo', lambda proj, a: pediu.append(E._pose(proj, a))), contextlib.redirect_stderr(io.StringIO()) as s:
            def roda(*mais):
                with patch('sys.argv', ['f', 'estilo', str(p), *mais]):
                    cli.main()
                return pediu.pop()
            assert roda() == ('bind', 0) and 'idle1' in s.getvalue(), s.getvalue()
            assert roda('--pose', 'run:5') == ('run', 5) and roda('--pose', 'bind') == ('bind', 0)
            (p / 'original/anim/idle1.anm').write_bytes((p / 'original/anim/run.anm').read_bytes())
            dito = len(s.getvalue())
            assert roda() == ('idle1', 0) and len(s.getvalue()) == dito


def teste_regua_continua_a_mesma():
    assert len(E.MEDIDAS) == 11 and not set(E.MEDIDAS) & set(visao.MEDIDAS), 'a visão não entra na contagem que --exigir usa'
    im = np.zeros((300, 200, 4))
    y, x = np.mgrid[:300, :200]
    dentro = ((y - 150) / 130) ** 2 + ((x - 100) / 60) ** 2 < 1
    im[dentro] = xadrez(300)[:, :200][dentro] / 255
    assert set(E.medir(im)) == set(E.MEDIDAS)


def teste_referencia_real_leva_a_visao():
    from forja.base import banco
    from forja.projeto import pasta_do_jogo
    from forja.referencias import render
    if not banco.BANCO.is_file():
        return 'sem lol.sqlite'
    try:
        pasta_do_jogo()
    except SystemExit:
        return 'sem o jogo instalado'
    with TemporaryDirectory() as d, patch.object(render, 'CACHE', Path(d)):
        r = render.renderizar('zed/0', vistas='frente,jogo', clipe='bind')
        assert r['estado'] == 'ok', r
        info = json.loads(Path(r['detalhes']).read_text())
        assert render.renderizar('zed/0', vistas='frente,jogo', clipe='bind')['cache'], 'a segunda consulta vem da cache, com as medidas'
        V = r['referencias'][0]['visao']
        assert [x['vista'] for x in V] == ['frente', 'jogo'] and V == info['fontes'][0]['visao'] and all(set(x['medidas']) == set(visao.MEDIDAS) and x['px_por_m'] > 0 and x['medidas']['nitidez'] > 0 for x in V), V
        assert sum('Visão computacional' in x for x in r['limitacoes']) == 2 and {'imagem', 'cores', 'px_por_m', 'camera'} <= set(r)
        atlas = [m['atlas'] for m in info['fontes'][0]['materiais'].values() if 'atlas' in m]
        assert atlas and all(0 < a['uv_usada_pct'] <= 100 and a['largura_px'] >= 256 for a in atlas), atlas
        with patch.object(visao, 'cv2', None):
            r = render.renderizar('zed/0', vistas='frente', clipe='bind')
            assert r['estado'] == 'ok' and 'visao' not in r['referencias'][0] and any('indisponível' in x for x in r['limitacoes']), 'sem OpenCV a consulta continua'


if __name__ == '__main__':
    for nome, f in list(globals().items()):
        if nome.startswith('teste_'):
            x = f()
            print('pulado: ' + x if isinstance(x, str) else 'ok', nome)
