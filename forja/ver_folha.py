"""A folha do `./f ver`: cada versão vai um instante para o pacote e é desenhada na câmera do jogo, nos mesmos quadros e na mesma escala."""
import contextlib
import copy
import io
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import folhas, projeto as pj
from .esqueleto import deformar
from .imagens import Modelo
from .percepcao import ALTURA_PX, INCLINA, pintar, tela

RUMOS = 0, 90                               # de frente e de lado, na inclinação da câmera do jogo
PECA = (('jogo, frente', 0, INCLINA, .6), ('jogo, lado', 90, INCLINA, .6),    # folha da peça: nome, rumo, inclinação, escala
        ('frente', 0, 0, 1.), ('lado', 90, 0, 1.), ('costas', 180, 0, 1.), ('3/4', 45, 0, 1.))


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


def _caixa(poses, g, inclina=INCLINA, folga=.06):
    """[x0, x1, y0, y1] na tela, em alturas do corpo, que cobre as figuras de todas as linhas e quadros deste rumo."""
    T = [tela(v[np.unique(m.F[mostra[m.M]])], 1.85, g, inclina) for _, m, _, _, V, visivel in poses for v, mostra in zip(V, visivel)]
    x, y = (np.concatenate([t[i] for t in T]) / ALTURA_PX for i in (0, 1))
    return x.min() - folga, x.max() + folga, y.min() - folga, y.max() + folga


def _recortes(m, tex, V, visivel, g, c, s, inclina=INCLINA, fundo=None):
    """Os quadros de `V` como `pintar` os vê, recortados na caixa `c`, em alturas do corpo de `s` pixels."""
    largura = max(2 * max(-c[0], c[1]), max(-c[2] / .6, c[3] / .4) / .92)          # `pintar` põe o chão a 60% da altura
    ims = [Image.fromarray(x) for x in pintar(V, m.F, m.M, m.uv, tex, g, s, visivel=visivel, largura=largura, inclina=inclina, fundo=fundo)]
    x, y = int(ims[0].width / 2 + c[0] * s), int(.6 * ims[0].height + c[2] * s)
    return [im.crop((x, y, x + int((c[1] - c[0]) * s), y + int((c[3] - c[2]) * s))) for im in ims]


def folha(p, modelo, clipe, linhas, saida, dados=None, px=130, peca=False):
    """`linhas`: [(rótulo, {arquivo do pacote: bytes}, ou None para a Riot)]. Uma tira por rumo, nos mesmos quadros, escala e recorte.
    A imagem cabe em 2000 px no lado maior, com o corpo em até `3 * px`. `peca`: um quadro só, de vários lados. -> caminho"""
    poses, q = [], None
    for rotulo, arquivos in linhas:
        with contextlib.nullcontext(p) if arquivos is None else copia(p, arquivos) as v:
            with contextlib.redirect_stderr(io.StringIO()):          # skin só de animação tem a malha da Riot, e isso não é aviso
                m = Modelo(v, modelo, original=arquivos is None)
            tex = [np.array(Image.open(t).convert('RGB')) for t in m.tex]
            W = m.matrizes(clipe)
            q = q or ([0] if peca else quadros(len(W), dados))
            k = [min(x, len(W) - 1) for x in q]
            poses.append((rotulo, m, tex, k, deformar(m.pos, m.ossos, m.w, W[k]), m.mostra(clipe, k)))
    tiras, liso = [], (96, 104, 96) if peca else (0, 0, 0)
    if peca:          # uma linha por versão: a câmera do jogo e, maiores e de nível, quatro lados; mesma escala por coluna
        caixas = [_caixa(poses, g, i) for _, g, i, _ in PECA]
        largas, alta = [(c[1] - c[0]) * e for c, (*_, e) in zip(caixas, PECA)], max((c[3] - c[2]) * e for c, (*_, e) in zip(caixas, PECA))
        px = min(3 * px, 2000 / max(sum(largas), len(poses) * alta))
        for rotulo, m, tex, _, V, visivel in poses:
            ims = []
            for (vista, g, inclina, e), c in zip(PECA, caixas):
                im = _recortes(m, tex, V, visivel, g, c, int(px * e), inclina, None if inclina else liso)[0]
                ImageDraw.Draw(im).text((4, 3), folhas.limpo(vista if ims else f'{rotulo}  {vista}'), fill='white')
                ims.append(im)
            tiras.append(folhas.tira(ims, liso))
    else:
        caixas = [_caixa(poses, g) for g in RUMOS]
        larga = max(c[1] - c[0] for c in caixas)                                       # as colunas têm a mesma largura nos dois rumos
        caixas = [((c[0] + c[1] - larga) / 2, (c[0] + c[1] + larga) / 2, c[2], c[3]) for c in caixas]
        px = int(min(3 * px, 2000 / max(len(q) * larga, len(poses) * sum(c[3] - c[2] for c in caixas))))
        for rotulo, m, tex, k, V, visivel in poses:
            for i, (g, c) in enumerate(zip(RUMOS, caixas)):
                ims = _recortes(m, tex, V, visivel, g, c, px)
                for j, (im, quadro) in enumerate(zip(ims, q)):
                    ImageDraw.Draw(im).text((4, 3), folhas.limpo(f'{rotulo}  q{quadro}' if not i + j else f'q{quadro}'), fill='white')
                tiras.append(folhas.tira(ims))
    folhas.pilha(tiras, liso).save(saida)
    return saida
