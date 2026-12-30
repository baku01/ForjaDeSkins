"""O vídeo original x nova em todas as vistas. Python -B -m testes.teste_video. Sem Blender e sem o jogo."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import patch

import numpy as np

from forja import imagens


def _corpo(espada=1.6, anda=0., n=6):
    """Caixa do tamanho de um corpo com uma peça comprida para a frente e outra só para a esquerda."""
    g = np.stack(np.meshgrid(np.linspace(-.4, .4, 9), np.linspace(-.3, .3, 9), np.linspace(0, 2, 9)), -1).reshape(-1, 3)
    peca = np.c_[np.zeros(60), -np.linspace(.3, espada, 60), np.full(60, 1.2)]
    asa = np.c_[np.linspace(.4, 1.9, 60), np.zeros(60), np.full(60, 1.5)]
    return np.stack([np.concatenate([g, peca, asa]) - [0, anda * t, 0] for t in range(n)])


def _na_tela(vista, P, desloca):
    """Quanto cada ponto fica à direita na imagem e à frente da câmera, pela câmera de `render.py`: olha de `VISTAS[vista]` com Z para cima."""
    frente = -np.array(imagens.VISTAS[vista], float)
    frente /= np.linalg.norm(frente)
    direita = np.cross(frente, [0, 0, 1.])
    return (P + desloca) @ (direita / np.linalg.norm(direita)), (P + desloca) @ frente


def teste_um_nunca_tapa_o_outro_em_nenhuma_vista():
    for espada in (.4, 3.):
        A, N = _corpo(espada), _corpo(espada * .8)
        for v in imagens.VISTAS:
            (a, b), largura = imagens.lado_a_lado(v, [A, N])
            (xa, za), (xb, zb) = _na_tela(v, A, a), _na_tela(v, N, b)
            assert xa.max() < xb.min(), f'{v}: original à esquerda, sem encostar ({xa.max():.2f} e {xb.min():.2f})'
            assert abs(np.dot(np.subtract(b, a), imagens.VISTAS[v])) < 1e-9, f'{v}: um ficou mais longe da câmera que o outro'
            assert max(-xa.min(), xb.max()) <= largura / 2, f'{v}: cortado na borda'


def teste_peca_guardada_longe_nao_encolhe_os_dois():
    A = _corpo()
    longe = A.copy()
    longe[:, :3] = (0, 60, -40)
    assert abs(imagens.lado_a_lado('direita', [A, A])[1] - imagens.lado_a_lado('direita', [longe, A])[1]) < .2


def teste_quem_avanca_continua_no_quadro():
    """A câmera segue o avanço. Sem descontar isso, de lado o quadro abria com o caminho todo e o corpo ficava minúsculo."""
    parado, anda = (imagens.lado_a_lado('direita', [_corpo(anda=a)] * 2)[1] for a in (0., 2.))
    assert abs(parado - anda) < .01, (parado, anda)


class _Parou(Exception):
    pass


def teste_o_video_pede_ao_blender_essa_separacao():
    P, pedidos = _corpo(), []

    class M:
        original = False
        arquivo = staticmethod(lambda c: c)
        poses = staticmethod(lambda c: P)
        mostra = staticmethod(lambda c, q: np.ones((len(q), 1), bool))

        def salvar(self, arq, P, V):
            np.savez(arq, P=P)
            return dict(npz=str(arq), texturas=[])

    def blender(script, trabalho, pasta):
        pedidos.append(trabalho)
        raise _Parou
    with TemporaryDirectory() as d, patch.multiple(imagens, Modelo=lambda *a: M(), rodar_blender=blender, _pasta=lambda *a: Path(d), altura=lambda *a: 2.), \
            patch.object(imagens.grafo, 'ritmo', lambda *a: 30.), patch.object(imagens.shutil, 'which', lambda x: x):
        try:
            imagens.video(NS(trabalho=Path(d)), NS(modelo='principal', ate=None, emenda=False, vistas='direita', clipes=['x'], escala=None, lento=1, saida=None))
        except _Parou:
            pass
    a, b = (np.array(o['desloca']) for o in pedidos[0]['objetos'])
    assert abs((b - a)[1]) > 2.6 and abs((b - a)[0]) < 1, (a, b)


if __name__ == '__main__':
    from testes.teste_base import uma
    raise SystemExit(any([uma(n[6:], f).startswith('REPROVADO') for n, f in list(globals().items()) if n.startswith('teste_')]))
