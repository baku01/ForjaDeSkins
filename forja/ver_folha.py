"""A folha do `./f ver`: cada versão vai um instante para o pacote e é desenhada na câmera do jogo, nos mesmos quadros e na mesma escala."""
import contextlib
import copy
import io
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import folhas, projeto as pj
from .esqueleto import deformar, rot
from .imagens import Modelo
from .percepcao import ALTURA_PX, INCLINA, pintar, tela

RUMOS = 0, 90                               # de frente e de lado, na inclinação da câmera do jogo


def gravar(d, arquivos):
    for rel, dado in arquivos.items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_bytes(dado)


@contextlib.contextmanager
def copia(p, arquivos):
    """O projeto apontado para uma cópia do pacote com esta versão dentro: medir e desenhar nunca escrevem no pacote."""
    with pj.temporaria('folha') as t:
        v = copy.copy(p)
        v.pacote = Path(t) / 'pacote'
        if p.pacote.is_dir():
            pj.clonar(p.pacote, v.pacote)
        gravar(v.pacote, arquivos)
        yield v


def quadros(n, dados):
    """Com o dano na ficha: entrada, preparo, dano, logo depois (onde se vê o peso), meio da saída e fim. Senão, espalhados."""
    d = (dados or {}).get('dano')
    if d is None:
        return folhas.espalhados(n, 5)
    b = (dados.get('bate') or {}).get('quadro')                             # sem ele, o quadro inteiro depois do dano
    d = min(max(int(np.ceil(d)) if b is None else b, 0), n - 1)
    depois = min(round(1.5 * d), d + round((n - 1 - d) / 4))
    return sorted({0, d // 2, d, min(max(depois, d + 1), n - 1), (d + n - 1) // 2, n - 1})


def _caixa(poses, g, folga=.06):
    """[x0, x1, y0, y1] na tela, em alturas do corpo, que cobre as figuras de todas as linhas e quadros deste rumo."""
    T = [tela(v[np.unique(m.F[mostra[m.M]])], 1.85, g) for _, m, _, _, V, visivel in poses for v, mostra in zip(V, visivel)]
    x, y = (np.concatenate([t[i] for t in T]) / ALTURA_PX for i in (0, 1))
    return x.min() - folga, x.max() + folga, y.min() - folga, y.max() + folga


def folha(p, modelo, clipe, linhas, saida, dados=None, px=130):
    """`linhas`: [(rótulo, {arquivo do pacote: bytes}, ou None para a Riot)]. Uma tira por rumo, nos mesmos quadros, escala e recorte.
    A imagem cabe em 2000 px no lado maior, com o corpo em até `3 * px`. -> caminho"""
    poses, q = [], None
    for rotulo, arquivos in linhas:
        with contextlib.nullcontext(p) if arquivos is None else copia(p, arquivos) as v:
            with contextlib.redirect_stderr(io.StringIO()):          # skin só de animação tem a malha da Riot, e isso não é aviso
                m = Modelo(v, modelo, original=arquivos is None)
            tex = [np.array(Image.open(t).convert('RGB')) for t in m.tex]
            W = m.matrizes(clipe)
            q = q or quadros(len(W), dados)
            k = [min(x, len(W) - 1) for x in q]
            poses.append((rotulo, m, tex, k, deformar(m.pos, m.ossos, m.w, W[k]), m.mostra(clipe, k)))
    caixas = [_caixa(poses, g) for g in RUMOS]
    larga, altas = max(c[1] - c[0] for c in caixas), [c[3] - c[2] for c in caixas]
    px = int(min(3 * px, 2000 / max(len(q) * larga, len(poses) * sum(altas))))
    tiras = []
    for rotulo, m, tex, k, V, visivel in poses:
        for i, (g, c, alta) in enumerate(zip(RUMOS, caixas, altas)):
            # em vez de abrir o quadro em volta da raiz, leva a figura para o meio dele (`pintar` põe o chão a 60% da altura)
            largura = max(larga, alta / .92)
            dx, dy = -(c[0] + c[1]) / 2, ((c[2] + c[3]) / 2 + .1 * largura * .92) / np.sin(np.radians(INCLINA))
            ims = [Image.fromarray(x) for x in pintar(V + np.array([dx, dy, 0]) * 1.85 @ rot((0, 0, 1), g), m.F, m.M, m.uv, tex, g, px,
                                                      visivel=visivel, largura=largura)]
            w, h = int(larga * px), int(alta * px)
            for j, (im, quadro) in enumerate(zip(ims, q)):
                im = ims[j] = im.crop(((im.width - w) // 2, (im.height - h) // 2, (im.width - w) // 2 + w, (im.height - h) // 2 + h))
                ImageDraw.Draw(im).text((4, 3), folhas.limpo(f'{rotulo}  q{quadro}' if not i + j else f'q{quadro}'), fill=(255, 255, 255))
            tiras.append(folhas.tira(ims))
    folhas.pilha(tiras).save(saida)
    return saida
