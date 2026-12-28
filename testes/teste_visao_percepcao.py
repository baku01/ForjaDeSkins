"""A visão por região na câmera do jogo (`percepcao.visao`), sobre uma figura de placas em que se sabe o que tapa o quê. Rodar: `.venv/bin/python -B -m testes.teste_visao_percepcao`."""
import contextlib
import io
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from forja import percepcao as p, visao as olho

FPS, N = 30, 24


def placa(cx, cy, cz, lx, ly, lz, passo=.018):
    """Pontos de uma caixa cheia, em metros: x para a esquerda da pessoa, frente em -y, z para cima."""
    e = [np.arange(-l / 2, l / 2 + 1e-9, passo) if l else np.zeros(1) for l in (lx, ly, lz)]
    return np.stack(np.meshgrid(*e, indexing='ij'), -1).reshape(-1, 3) + [cx, cy, cz]


def figura(braco=(0, 0, 0), balanca=0., extra=None, tira=()):
    """Tronco, cabeça, pernas afastadas e dois braços. braco: desvio do braço esquerdo; balanca: metros de vaivém dele; extra: (tipo, pontos)."""
    P = [(p.CORPO, 'tronco', placa(0, 0, 1.15, .36, .2, .6)), (p.CORPO, 'cabeca', placa(0, 0, 1.62, .2, .2, .24)), (p.CORPO, 'pernaE', placa(.13, 0, .42, .12, .12, .84)),
         (p.CORPO, 'pernaD', placa(-.13, 0, .42, .12, .12, .84)), (p.CORPO, 'bracoD', placa(-.45, 0, 1.1, .1, .1, .6)), (p.CORPO, 'bracoE', placa(.45, 0, 1.1, .1, .1, .6) + braco)]
    P = [x for x in P if x[1] not in tira] + ([(extra[0], 'tronco', extra[1])] if extra else [])
    X = np.repeat(np.concatenate([x[2] for x in P])[None], N, 0)
    tipo, membro = (np.concatenate([np.full(len(x[2]), v) for x, v in zip(P, L)]) for L in ([x[0] for x in P], [p.MEMBROS.index(x[1]) for x in P]))
    X[:, (membro == p.MEMBROS.index('bracoE')) & (tipo == p.CORPO), 2] += balanca * np.sin(2 * np.pi * np.arange(N) / 12)[:, None]
    return SimpleNamespace(tipo=tipo, membro=membro, alt=1.8, pontos=lambda W: X.copy())


W = np.zeros((N, 1, 4, 4))
OLHO = np.array([0, -np.cos(np.radians(p.INCLINA)), np.sin(np.radians(p.INCLINA))])       # do personagem para a câmera, no rumo 0
TAMPA = p.APENDICE, placa(.45, 0, 1.1, .3, .05, 1.1) + .35 * OLHO                            # na frente do braço esquerdo só para quem olha do rumo 0


def teste_braco_solto_se_ve():
    r = p.visao(figura(), W, FPS)
    assert tuple(r['rumos']) == p.RUMOS and set(r['regioes']) == set(p.MEMBROS)          # sem apêndice nem arma: a região não aparece, em vez de vir zerada
    for lado in ('bracoE', 'bracoD'):
        q = r['rumos'][0][lado]
        assert q['oculto'] < .05 and q['livre'] > .9 and q['pedacos'] == 1 and .04 < q['grossura'] < .12, q
        assert q['vel'] == 0 and q['muda'] == 0 and q['mov_oculto'] is None and abs(q['varre'] - 1) < .15, q
        assert r['regioes'][lado]['oculto_pior'] > .3 and r['regioes'][lado]['pior_rumo'] in (90, 270), r['regioes'][lado]      # de lado, o tronco tapa o braço de trás
    assert r['regioes']['bracoE']['pior_rumo'] != r['regioes']['bracoD']['pior_rumo']
    assert set(r['unidades']) == set(p.VISAO) and 'inconclusivo' in r['limites'] and not r['avisos'] and r['lacuna'] is None


def teste_braco_tapado_some_no_rumo_certo():
    r = p.visao(figura(balanca=.1, extra=TAMPA), W, FPS)
    frente, costas = r['rumos'][0]['bracoE'], r['rumos'][180]['bracoE']
    assert frente['oculto'] > .97 and frente['mov_oculto'] > .97 and costas['oculto'] < .1 and costas['mov_oculto'] < .1, (frente, costas)
    assert frente['vel'] is frente['livre'] is frente['pedacos'] is frente['grossura'] is None    # sumiu: sem número, não zero
    assert r['regioes']['bracoE']['pior_rumo'] == 0 and r['rumos'][0]['bracoD']['oculto'] < .05
    assert r['regioes']['apendice']['area'] > 50


def teste_faixa_parte_o_braco_em_dois():
    faixa = p.APENDICE, placa(.45, 0, 1.1, .4, .05, .15) + .3 * OLHO
    q = p.visao(figura(extra=faixa), W, FPS, (0,))['rumos'][0]['bracoE']
    assert q['pedacos'] == 2 and .1 < q['oculto'] < .6, q


def teste_movimento_fica_na_regiao_que_se_mexe():
    r = p.visao(figura(balanca=.2), W, FPS)['regioes']
    assert r['bracoE']['vel'] > .2 and r['bracoE']['muda'] > .1 and r['bracoE']['varre'] > 1.3, r['bracoE']
    assert r['bracoD']['vel'] == 0 and r['bracoD']['muda'] < .02 and r['bracoD']['varre'] < 1.15, r['bracoD']


def teste_braco_colado_perde_contorno():
    solto, colado = (p.visao(figura(braco=(d, 0, 0)), W, FPS, (0,))['rumos'][0]['bracoE']['livre'] for d in (0, -.22))
    assert solto - colado > .25, (solto, colado)


def teste_mutacao_na_profundidade_e_na_regiao_sao_pegas():
    """Se `visao` deixar de olhar quem está na frente, ou trocar os braços, os controles têm de cair."""
    def cai(f):
        try:
            f()
        except (AssertionError, TypeError):
            return True
    desenha = p._desenha
    with patch.object(p, '_desenha', lambda x, y, z, L: desenha(x, y, -z, L)):
        assert cai(teste_braco_tapado_some_no_rumo_certo)
    trocados = tuple(dict(bracoE='bracoD', bracoD='bracoE').get(m, m) for m in p.REGIOES)
    with patch.object(p, 'REGIOES', trocados):
        assert cai(teste_movimento_fica_na_regiao_que_se_mexe)
    teste_braco_tapado_some_no_rumo_certo()


def teste_medidas_antigas_nao_mudaram():
    """Valores de `medir` tirados antes de existir `visao`: a calibração da régua da tela depende deles."""
    r = p.medir(figura(balanca=.2, extra=(p.APENDICE, placa(.1, -.4, 1.2, .3, .05, .3))), W, FPS)
    antes = dict(ap_area=.1176, corpo_tapado=.0201, vel_corpo=.0761, vel_ap=0., vel_bracoE=.5805, vel_bracoD=0., solidez=.7728, parte_do_corpo=1., pulso=.5668, muda_sil=.0396, varia_sil=.0683,
                 muda_corpo=.0444, varia_corpo=.0759, passeia_bracoE=.1243, solidez_varia=.1233, vel_braco=.2903, passeia_braco=.0621)
    assert {k: r[k] for k in antes} == antes and len(r) == 27, r


def teste_limites():
    linhas = olho.cv2.getNumThreads()
    assert p.visao(figura(), W[:5], FPS) is None
    fig = figura()
    X = fig.pontos(W)
    fig.pontos = lambda W: X + np.linspace(0, 6, N)[:, None, None] * [1, 0, 0]                 # investida que sai do quadro
    assert 'saem do quadro' in p.visao(fig, W, FPS, (0,))['avisos'][0]
    fig.pontos = lambda W: 1 / 0
    try:
        p.visao(fig, W, FPS)
    except ZeroDivisionError:
        pass
    with patch.object(p, '_desenha', side_effect=RuntimeError):
        try:
            p.visao(figura(), W, FPS)
        except RuntimeError:
            pass
    assert olho.cv2.getNumThreads() == linhas


def teste_sem_opencv_a_tela_mede_o_resto_e_diz_a_lacuna():
    """OpenCV ausente ou fora da faixa: `tela --medir` imprime tudo o que já media, igual, e no lugar da visão por região diz o motivo, sem número."""
    def tela():
        s = io.StringIO()
        with patch.object(p, '_alvo', lambda *a: (alvo, np.tile(np.eye(4), (N, 1, 1, 1)), FPS)), contextlib.redirect_stdout(s):
            p.comando(SimpleNamespace(nome='x'), SimpleNamespace(versoes=['riot', 'nova'], medir=True, clipes=['run']))
        return s.getvalue()
    alvo = figura(balanca=.2)
    alvo.E = SimpleNamespace(ids=lambda _: [])
    inteira = tela()
    antigas = inteira[:inteira.index('  visão por região')]
    assert 'rapidez do braço' in antigas and inteira.count('bracoE') == 2 and 'LACUNA' not in inteira
    for cv2, motivo in ((None, 'não está instalado'), (SimpleNamespace(__version__='4.9.0'), '4.9.0 fora da faixa'), (SimpleNamespace(__version__='6.0.0'), '6.0.0 fora da faixa')):
        with patch.object(olho, 'cv2', cv2):
            r, t = p.visao(alvo, W, FPS), tela()
        assert motivo in r['lacuna'] and motivo in r['avisos'][0] and r['rumos'] == r['regioes'] == {} and r['opencv'] is None and r['quadros'] == [], r
        assert t.startswith(antigas) and t.count('LACUNA') == t.count(motivo) == 2 and 'bracoE' not in t and p.VISAO_LIMITES not in t, t


if __name__ == '__main__':
    for nome, f in list(globals().items()):
        if nome.startswith('teste_'):
            f()
            print('ok', nome)
