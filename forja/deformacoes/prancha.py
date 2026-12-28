"""A deformação de um trecho em imagem: a mesma câmera, os mesmos quadros e as mesmas cores em todas as colunas. Só numpy, o rasterizador local e Pillow.

`desenhar` grava a prancha da pele e `desenhar_bracos` a dos braços: real, congelado, preso ao peito e outra versão nos mesmos quadros. `legibilidade` separa o que a pele deforma do que a câmera encurta, tapa ou deixa menor que um pixel.
Detalhe: câmera presa à região por ajuste rígido, então o que muda entre as colunas é deformação, não giro. Mostra só a submalha do foco.
Jogo: ortográfica a 56 graus, com todas as submalhas visíveis. Textura crua, sem luz, material nem brilho.
"""
import hashlib
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .. import folhas
from ..esqueleto import deformar, rot, unit
from ..formatos import nu
from ..percepcao import INCLINA, RUMOS

CELA, FAIXA, CABECA = 336, 18, 172       # px: lado de cada vista, título dela e cabeçalho
PX_POR_METRO = 75 / 1.85                 # o Zed em 1080p, zoom de jogo: o mesmo tamanho de `percepcao.pintar`
TETO = 1.                                # log2: as cores saturam em metade e no dobro do repouso, em qualquer prancha
FUNDO, CONTORNO, SEM_MEDIDA, COLAPSO = (30, 34, 32), (0, 255, 255), (120, 120, 120), (255, 0, 255)
RAMPA = np.array([[25, 60, 200], [120, 175, 240], [240, 240, 235], [245, 165, 90], [200, 25, 20]], float)
_A = np.radians(INCLINA)
JOGO = np.array([[1, 0, 0], [0, np.sin(_A), np.cos(_A)], [0, -np.cos(_A), np.sin(_A)]])      # linhas: direita, cima e para a câmera


# ------------------------------------------------------------------ medida
def esticao(med, tipo):
    """log2 da razão que dá nome ao tipo: s1 na extensão, s2 na compressão. 0 = repouso; colapso fica em log2(0,001)."""
    s = np.asarray(med['s1' if tipo == 'extensao' else 's2'], float)
    with np.errstate(invalid='ignore', divide='ignore'):
        return np.log2(np.maximum(s, 1e-3))


def afetadas(sup, med, face, tipo):
    """Faces ligadas à crítica que têm ao menos metade do desvio dela, no mesmo sentido."""
    x = esticao(med, tipo)
    if not np.isfinite(x[face]) or x[face] == 0:
        return np.array([face])
    return sup.conexa(np.flatnonzero(np.isfinite(x) & (x * np.sign(x[face]) >= .5 * abs(x[face]))), face)


# ------------------------------------------------------------------ desenho
def _ver(P, F, base, centro, larg, px):
    """Do fundo para a frente, sem o verso (o jogo não o desenha). -> (face de cada pixel ou -1, pesos do 2º e do 3º canto)"""
    T = (P - centro) @ base.T
    C = T[F]
    frente = np.cross(C[:, 1] - C[:, 0], C[:, 2] - C[:, 0])[:, 2] > 0
    ids = np.flatnonzero(frente & np.isfinite(C).all((1, 2)))
    ids = ids[np.argsort(C[ids][:, :, 2].mean(1), kind='stable')]
    if not len(ids):
        return np.full((px, px), -1), np.zeros((px, px, 2))
    t = C[ids].reshape(-1, 3)
    b = lambda a, tipo: np.ascontiguousarray(a, tipo).tobytes()
    A, dono = nu.rasterizar(b(np.c_[t[:, 0] / larg + .5, .5 - t[:, 1] / larg], '<f4'), b(np.arange(len(t)).reshape(-1, 3), '<i4'),
                            b(np.tile([[0, 0], [1, 0], [0, 1]], (len(ids), 1)), '<f4'), 2, px, 0.)
    dono = np.frombuffer(dono, '<i4').reshape(px, px)
    return np.where(dono >= 0, ids[dono], -1), np.frombuffer(A, '<f4').reshape(px, px, 2)


def _uv(m, F, dono, A):
    f, a = F[dono[dono >= 0]], A[dono >= 0]
    return m.uv[f[:, 0]] * (1 - a.sum(1))[:, None] + m.uv[f[:, 1]] * a[:, :1] + m.uv[f[:, 2]] * a[:, 1:]


def _textura(m, F, sub, dono, A, tex):
    """Cor crua do arquivo de textura. Submalha sem textura legível sai cinza."""
    im, k, uv = _tela(dono), sub[dono[dono >= 0]], _uv(m, F, dono, A)
    c = np.full((len(k), 3), SEM_MEDIDA, float)
    for i in np.unique(k):
        if (t := tex[i]) is not None:
            j, (h, w) = k == i, t.shape[:2]
            c[j] = t[np.floor(uv[j, 1] * h).astype(int) % h, np.floor(uv[j, 0] * w).astype(int) % w, :3]
    im[dono >= 0] = c
    return im


def _xadrez(m, F, dono, A, tamanho, casa):
    """Casas de `casa` texels. Laranja marca U e azul marca V, a cada quatro casas: mostra para onde a textura gira."""
    im, q = _tela(dono), np.floor(_uv(m, F, dono, A) * tamanho / casa).astype(int)
    c = np.where(((q.sum(1)) % 2 == 0)[:, None], 225., 70.) * np.ones(3)
    c = np.where((q[:, :1] % 4 == 0), c * [1, .62, .25], c)
    im[dono >= 0] = np.where((q[:, 1:] % 4 == 0), c * [.35, .62, 1], c)
    return im


def _cores(med, tipo):
    x = np.clip(esticao(med, tipo) / TETO, -1, 1)
    c = np.stack([np.interp(np.nan_to_num(x), np.linspace(-1, 1, len(RAMPA)), RAMPA[:, k]) for k in range(3)], -1)
    c[~np.isfinite(x)] = SEM_MEDIDA
    c[np.asarray(med['colapsado'], bool)] = COLAPSO
    return c


def _calor(dono, cor):
    im = _tela(dono)
    im[dono >= 0] = cor[dono[dono >= 0]]
    return im


def _tela(dono):
    return np.ones((*dono.shape, 3)) * FUNDO


def _contornar(im, mask):
    """Traço por fora da região: não cobre a cor que se quer ler."""
    m = mask
    for _ in range(2):                                              # dois pontos no dobro do tamanho: um pixel cheio na prancha
        g = np.pad(m, 1)
        m = m | g[:-2, 1:-1] | g[2:, 1:-1] | g[1:-1, :-2] | g[1:-1, 2:]
    im[m & ~mask] = CONTORNO
    return im


def _reduz(im):
    h, w = im.shape[0] // 2, im.shape[1] // 2
    return Image.fromarray(im.reshape(h, 2, w, 2, 3).mean((1, 3)).clip(0, 255).astype(np.uint8))


def _rigido(A, B):
    """Rotação que melhor leva os pontos A em B."""
    u, _, v = np.linalg.svd((A - A.mean(0)).T @ (B - B.mean(0)))
    d = np.sign(np.linalg.det(v.T @ u.T)) or 1.
    return v.T @ np.diag([1, 1, d]) @ u.T


def _fonte(n):
    try:
        return ImageFont.load_default(size=n)
    except TypeError:
        return ImageFont.load_default()


def _corpo(P, F):
    """(centro, largura) em que cabe tudo na câmera do jogo."""
    T = P[np.unique(F)] @ JOGO.T
    a, b = T.min(0), T.max(0)
    return (a + b) / 2, float((b - a)[:2].max())


# ------------------------------------------------------------------ legibilidade
def legibilidade(P, repouso, F, vivas, faces, rumos=RUMOS):
    """Quanto da região chega à tela no tamanho do jogo. vivas: máscara das faces visíveis no quadro; faces: a região."""
    fina, dentro, alvo = 4, np.flatnonzero(vivas), np.zeros(len(F), bool)
    alvo[faces] = True
    c, larg = _corpo(P, F[dentro]) if len(dentro) else (np.zeros(3), 1.)
    px = int(np.clip(np.ceil(1.6 * larg * PX_POR_METRO * fina), 32, 1200))
    centro = c @ JOGO
    L = []
    for r in rumos:
        base = JOGO @ rot((0, 0, 1), r)
        todos, so = (_ver(P, F[k], base, centro, px / (PX_POR_METRO * fina), px)[0] for k in (dentro, faces))
        visto = alvo[dentro][todos[todos >= 0]].sum() if len(dentro) else 0
        L.append((float(visto) / fina ** 2, float((so >= 0).sum()) / fina ** 2, r))
    n = lambda X: np.cross(X[F[faces, 1]] - X[F[faces, 0]], X[F[faces, 2]] - X[F[faces, 0]]) / 2
    def encurta(X):
        a = np.linalg.norm(n(X), axis=1).sum()
        return float(np.maximum(n(X) @ JOGO[2], 0).sum() / a) if a > 0 else None
    melhor, frente = max(L), L[0]
    nota = 'escondida em todos os rumos' if melhor[0] == 0 else 'menor que um pixel no jogo' if melhor[0] < 1 else 'poucos pixels no jogo' if melhor[0] < 9 else 'legível no tamanho do jogo'
    return dict(nota=nota, px_visiveis_de_frente=frente[0], px_sem_oclusao_de_frente=frente[1], px_visiveis_no_melhor_rumo=melhor[0], melhor_rumo_graus=melhor[2],
                tapado_no_melhor_rumo=1 - melhor[0] / melhor[1] if melhor[1] else None, voltada_para_a_camera_repouso=encurta(repouso), voltada_para_a_camera_no_quadro=encurta(P),
                px_por_metro=PX_POR_METRO)


# ------------------------------------------------------------------ atlas
def _atlas(m, F, faces, tex, zoom):
    """A textura da submalha com a borda da região; `zoom` recorta em volta dela."""
    t = np.full((64, 64, 3), SEM_MEDIDA, np.uint8) if tex is None else tex[..., :3]
    h, w = t.shape[:2]
    uv = m.uv[F[faces]]
    uv = uv - np.floor(uv.reshape(-1, 2).mean(0))
    a, b = np.zeros(2), np.ones(2)
    if zoom:
        lo, hi = uv.min((0, 1)) * [w, h], uv.max((0, 1)) * [w, h]
        meio, lado = (lo + hi) / 2, max(1.5 * float((hi - lo).max()), 16.)
        a, b = (meio - lado / 2) / [w, h], (meio + lado / 2) / [w, h]
    g = (np.arange(CELA) + .5) / CELA
    x, y = a[0] + g * (b[0] - a[0]), a[1] + g * (b[1] - a[1])
    im = Image.fromarray(t[np.floor(y * h).astype(int) % h][:, np.floor(x * w).astype(int) % w].astype(np.uint8))
    e = np.sort(F[faces][:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), 1)
    u, quem, n = np.unique(e, axis=0, return_inverse=True, return_counts=True)
    pontas = uv[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2, 2)[n[quem.ravel()] == 1]
    d = ImageDraw.Draw(im)
    for p in (pontas - a) / (b - a) * CELA:
        d.line([tuple(p[0]), tuple(p[1])], fill=CONTORNO, width=2)
    if not zoom and np.ptp((uv - a) / (b - a) * CELA, axis=(0, 1)).max() < 14:                    # região miúda no atlas inteiro: sem o aro ninguém acha
        cx, cy = ((uv.reshape(-1, 2).mean(0) - a) / (b - a) * CELA)
        d.ellipse([cx - 14, cy - 14, cx + 14, cy + 14], outline=CONTORNO, width=2)
    return im


def _casa(m, F, faces, tamanho):
    """Casa do xadrez em texels, potência de 2: cerca de oito casas atravessam a região."""
    t = np.ptp(m.uv[F[faces]].reshape(-1, 2) * tamanho, axis=0).max()
    return float(2 ** np.clip(np.round(np.log2(max(t, 1) / 8)), 0, 9))


def _legenda(tipo):
    im = Image.new('RGB', (CELA, CABECA - 8), (18, 20, 19))
    d, f = ImageDraw.Draw(im), _fonte(12)
    x0, x1 = 14, CELA - 14
    for x in range(x0, x1):
        u = (x - x0) / (x1 - x0 - 1) * (len(RAMPA) - 1)
        i = min(int(u), len(RAMPA) - 2)
        d.line([(x, 24), (x, 42)], fill=tuple(int(c) for c in RAMPA[i] * (1 - u + i) + RAMPA[i + 1] * (u - i)))
    d.text((14, 4), 's1, maior estiramento da face' if tipo == 'extensao' else 's2, menor estiramento da face', fill=(235, 235, 235), font=f)
    for v, txt in ((-1, '<=0,50x'), (-.5, '0,71x'), (0, '1x'), (.5, '1,41x'), (1, '>=2x')):
        x = x0 + (v + 1) / 2 * (x1 - x0)
        d.line([(x, 42), (x, 47)], fill=(235, 235, 235))
        d.text((min(max(x - 14, 2), CELA - 48), 49), txt, fill=(235, 235, 235), font=f)
    for i, (cor, txt) in enumerate(((CONTORNO, 'regiao com ao menos metade do pico'), (COLAPSO, 'face colapsada'), (SEM_MEDIDA, 'sem medida ou sem textura'))):
        d.rectangle([14, 74 + 20 * i, 28, 86 + 20 * i], fill=cor)
        d.text((36, 72 + 20 * i), txt, fill=(235, 235, 235), font=f)
    d.text((14, 136), 'escala fixa em todas as pranchas', fill=(170, 170, 170), font=f)
    return im


# ------------------------------------------------------------------ prancha
def desenhar(saida, *, m, sup, tex, tamanhos, estados, face, tipo, linhas, contra=None):
    """Grava o PNG e devolve {caminho, sha256, largura, altura, faces_no_contorno, casa_do_xadrez_texels, limites}.

    m: Malha. sup: a análise de `superficie.preparar`. tex e tamanhos: por submalha, na ordem de m.nomes, None onde falta.
    estados: quatro dict(rotulo, P (V,3), vis (submalhas), med (de sup.medir)), na ordem repouso, início, pico, recuperação.
    contra: outra versão no quadro do pico, dict(rotulo, m, P, vis, tex), ou texto que diz por que ela falta.
    """
    if len(estados) != 4:
        raise ValueError('a prancha pede repouso, início, pico e recuperação')
    F, sub = sup.F, np.repeat(np.arange(len(m.F)), [len(f) for f in m.F])
    pico, k = estados[2], int(sub[face])
    faces = afetadas(sup, pico['med'], face, tipo)
    alvo = np.zeros(len(F), bool)
    alvo[faces] = True
    pele = np.flatnonzero(sub == k)
    tamanho = np.array(tamanhos[k] or (1024, 1024), float)
    casa = _casa(m, F, faces, tamanho)

    # câmera do detalhe: de frente para a região no repouso, e depois acompanha o giro rígido dela
    v = np.unique(F[faces])
    X0 = m.p[v]
    normal = np.cross(m.p[F[faces, 1]] - m.p[F[faces, 0]], m.p[F[faces, 2]] - m.p[F[faces, 0]]).sum(0)
    z = unit(normal) if np.linalg.norm(normal) > 1e-12 else np.array([0., -1, 0])
    cima = np.array([0., 0, 1]) if abs(z[2]) < .95 else np.array([0., -1, 0])
    x = unit(np.cross(cima, z))
    base0 = np.stack([x, np.cross(z, x), z])
    larg = max(.05, 2.4 * max(float(np.linalg.norm(e['P'][v] - e['P'][v].mean(0), axis=1).max()) for e in estados))

    colunas, px = [[] for _ in range(5)], 2 * CELA
    nomes = [[] for _ in range(5)]
    corpos = [_corpo(e['P'], F[np.asarray(e['vis'], bool)[sub]]) for e in estados if np.asarray(e['vis'], bool)[sub].any()]
    if contra is not None and not isinstance(contra, str):
        Fc = np.concatenate(contra['m'].F)
        subc = np.repeat(np.arange(len(contra['m'].F)), [len(f) for f in contra['m'].F])
        vivac = np.flatnonzero(np.asarray(contra['vis'], bool)[subc])
        corpos += [_corpo(contra['P'], Fc[vivac])] if len(vivac) else []
    larg_jogo = 1.12 * max([w for _, w in corpos] or [1.])

    def jogo(P, malha, faces_, sub_, vivas, tx, cor=None, marca=None, px=px, larg=larg_jogo):
        c, _ = _corpo(P, faces_[vivas])
        dono, A = _ver(P, faces_[vivas], JOGO, c @ JOGO, larg, px)
        dono = np.where(dono >= 0, vivas[dono], -1)
        im = _textura(malha, faces_, sub_, dono, A, tx) if cor is None else _calor(dono, cor)
        if marca is None:
            return im
        im = _contornar(im, (dono >= 0) & marca[dono])
        q = (P[np.unique(faces_[marca])].mean(0) - c @ JOGO) @ JOGO.T                              # aro: a região pode ter menos de um pixel ou estar tapada
        cx, cy, Y, X = (q[0] / larg + .5) * px, (.5 - q[1] / larg) * px, *np.mgrid[0:px, 0:px]
        im[np.abs(np.hypot(X - cx, Y - cy) - 44) < 1.6] = CONTORNO
        return im

    for i, e in enumerate(estados):
        P, vis = np.asarray(e['P'], float), np.asarray(e['vis'], bool)
        R = _rigido(X0, P[v])
        base, centro = base0 @ R.T, P[v].mean(0)
        fundo = ((P[F[pele]].mean(1) - centro) @ base[2])
        perto = pele[fundo < max(float(((P[v] - centro) @ base[2]).max()), 0) + .25 * larg]        # o que passa na frente sai: oclusão é assunto da linha do jogo
        dono, A = _ver(P, F[perto], base, centro, larg, px)
        dono = np.where(dono >= 0, perto[dono], -1)
        marca = (dono >= 0) & alvo[dono]
        colunas[i] += [_reduz(_contornar(im, marca)) for im in (_calor(dono, _cores(e['med'], tipo)), _textura(m, F, sub, dono, A, tex), _xadrez(m, F, dono, A, tamanho, casa))]
        nomes[i] += [f'{e["rotulo"]}: calor', f'{e["rotulo"]}: textura', f'{e["rotulo"]}: xadrez']
        vivas = np.flatnonzero(vis[sub])
        colunas[i].append(_reduz(jogo(P, m, F, sub, vivas, tex, marca=alvo)) if len(vivas) else Image.new('RGB', (CELA, CELA), FUNDO))
        nomes[i].append(f'{e["rotulo"]}: jogo, ampliado' + ('' if vis[k] else ' (submalha APAGADA)'))

    vivas = np.flatnonzero(np.asarray(pico['vis'], bool)[sub])
    calor, mini = Image.new('RGB', (CELA, CELA), FUNDO), None
    if len(vivas):
        calor = _reduz(jogo(pico['P'], m, F, sub, vivas, tex, cor=_cores(pico['med'], tipo), marca=alvo))
        real = int(np.ceil(larg_jogo * PX_POR_METRO))
        mini = _reduz(jogo(pico['P'], m, F, sub, vivas, tex, px=2 * real))
        ys, xs = np.nonzero((np.asarray(mini) != FUNDO).any(2))
        mini = mini.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)) if len(xs) else None
    if contra is None or isinstance(contra, str) or not len(vivac):
        outro = Image.new('RGB', (CELA, CELA), FUNDO)
        ImageDraw.Draw(outro).multiline_text((10, 140), '\n'.join(_quebrar(folhas.limpo(contra if isinstance(contra, str) else 'sem outra versao para mostrar'), 44)), fill=(235, 235, 235), font=_fonte(13))
        rotulo = 'outra versao: ausente'
    else:
        outro, rotulo = _reduz(jogo(contra['P'], contra['m'], Fc, subc, vivac, contra['tex'])), contra['rotulo']
    colunas[4] = [calor, outro, _atlas(m, F, faces, tex[k], False), _atlas(m, F, faces, tex[k], True)]
    nomes[4] = ['pico: calor no jogo, ampliado', rotulo, f'atlas UV de {m.nomes[k]}', 'atlas: recorte da regiao']

    topo = max(CABECA, mini.height + 28 if mini else 0)
    im = Image.new('RGB', (5 * CELA + 4 * 4, topo + 4 * (CELA + FAIXA)), (0, 0, 0))
    d, f = ImageDraw.Draw(im), _fonte(12)
    for c in range(5):
        for l in range(4):
            x0, y0 = c * (CELA + 4), topo + l * (CELA + FAIXA)
            d.text((x0 + 4, y0 + 1), folhas.limpo(nomes[c][l])[:54], fill=(255, 210, 120) if 'NAO' in folhas.limpo(nomes[c][l]) else (225, 225, 225), font=f)
            im.paste(colunas[c][l], (x0, y0 + FAIXA))
    y = 6
    for i, t in enumerate([*linhas, f'xadrez: casa de {casa:g} texels, laranja = U, azul = V | detalhe: {larg * 100:.1f} cm de largura | jogo: {larg_jogo:.2f} m de largura']):
        for parte in _quebrar(folhas.limpo(t), 100 if i == 0 else 145):
            if y < topo - 14:
                d.text((8, y), parte, fill=(255, 255, 255) if i == 0 else (205, 205, 205), font=_fonte(16 if i == 0 else 12))
                y += 21 if i == 0 else 15
    im.paste(_legenda(tipo), (4 * (CELA + 4), 4))
    if mini is not None:                                            # nunca reduzida: é o tamanho em que o jogador vê
        im.paste(mini, (4 * (CELA + 4) - mini.width - 10, 20))
        d.text((4 * (CELA + 4) - 150, 3), 'pico em tamanho real', fill=(225, 225, 225), font=f)

    return dict(_gravar(im, saida), faces_no_contorno=len(faces), casa_do_xadrez_texels=casa,
                limites=['textura sem luz, material, brilho nem rolagem de UV', 'o detalhe mostra só a submalha do foco e corta o que passa na frente dela',
                         'faces são ordenadas pela profundidade média: malhas que se cruzam podem trocar de ordem', *([] if tamanhos[k] else ['tamanho da textura ausente: o xadrez supõe 1024 x 1024'])])


# ------------------------------------------------------------------ braços
FRENTE = np.array([[1., 0, 0], [0, 0, 1], [0, -1, 0]])                   # de frente e na altura do peito
LADO = dict(esquerdo=(70, 200, 255), direito=(255, 170, 50))
EIXOS = ((235, 70, 70), (90, 220, 90), (90, 130, 255))


def _quadros(n, marcas, k=5):
    """Até k quadros: começo, fim, os marcados e o meio dos maiores vãos."""
    q = sorted({0, n - 1, *marcas})
    while len(q) < min(k, n):
        i = int(np.argmax(np.diff(q)))
        q.insert(i + 1, (q[i] + q[i + 1]) // 2)
    return q


def _grafico(series, n, fps, marcas, titulo, larg, alto):
    """series: [(rótulo, cor, valores)] numa unidade só. marcas: os quadros das colunas."""
    im = Image.new('RGB', (larg, alto), (18, 20, 19))
    d, f = ImageDraw.Draw(im), _fonte(12)
    teto = max([float(np.nanmax(y)) for _, _, y in series if np.isfinite(y).any()] or [0]) or 1.
    x0, y0, x1, y1 = 52, 24, larg - 12, alto - 22
    px = lambda i: x0 + (x1 - x0) * i / max(n - 1, 1)
    py = lambda v: y1 - (y1 - y0) * v / teto
    for v in (0, teto / 2, teto):
        d.line([(x0, py(v)), (x1, py(v))], fill=(55, 60, 58))
        d.text((4, py(v) - 7), f'{v:.3g}', fill=(170, 170, 170), font=f)
    for q in marcas:
        d.line([(px(q), y0), (px(q), y1)], fill=(95, 100, 98))
        d.text((min(px(q) + 2, larg - 30), y1 + 4), f'q{q}', fill=(200, 200, 200), font=f)
    d.text((x0, 4), folhas.limpo(titulo), fill=(235, 235, 235), font=f)
    x = larg - 12
    for rotulo, cor, y in series:
        for i in range(n - 1):
            if np.isfinite(y[i:i + 2]).all():
                d.line([(px(i), py(y[i])), (px(i + 1), py(y[i + 1]))], fill=cor, width=2)
        x -= 8 + d.textlength(rotulo, font=f)
        d.text((x, 4), rotulo, fill=cor, font=f)
    return im


def desenhar_bracos(saida, *, E, m, W, vis, tex, fps, lados, linhas, contra=None, rotulo='esta versão'):
    """Quatro fileiras nos mesmos quadros: a versão, ela com os dois braços congelados, ela presa ao peito e a outra versão. Embaixo, as curvas dos dois lados.

    lados: `bracos.analisar(..., detalhe=True)`. contra: dict(rotulo, E, m, W, vis, tex, lados), ou texto que diz por que falta.
    """
    from . import bracos
    juntas = lambda e, L: {l: [e.id(n) for n in (b['portador'], b['papeis']['ombro'], b['papeis']['cotovelo'], b['papeis']['mao'])] for l, b in L.items() if b['estado'] == 'medido'}
    J, n = juntas(E, lados), len(W)
    if not J:
        raise ValueError('nenhum braço medido')
    curva = lambda b, k: np.asarray(b['curvas']['desvios']['mao'][k], float)
    picos = {l: int(np.nanargmax(y)) for l in J if np.isfinite(y := curva(lados[l], 'pose')).any()}
    Q = _quadros(n, picos.values())
    congelado = W
    for l in J:
        congelado = bracos.congelar(E, congelado, l)
    X = E.bind[:, :3, 3]
    braco = max(float(np.linalg.norm(X[j[2]] - X[j[1]]) + np.linalg.norm(X[j[3]] - X[j[2]])) for j in J.values())

    def quadro(e, malha, w, visivel, tx, L, peito, q, base, centro, larg, modo):
        """modo: 'real', 'congelado' (só o caminho do controle em cheio) ou 'peito' (no referencial do peito)."""
        F, sub = np.concatenate(malha.F), np.repeat(np.arange(len(malha.F)), [len(f) for f in malha.F])
        P = deformar(malha.p, malha.b, malha.w, (w[q] @ e.inv)[None])[0].astype(float)
        G = np.eye(4)
        if modo == 'peito':
            G = e.bind[peito] @ np.linalg.inv(w[q, peito])
            P = P @ G[:3, :3].T + G[:3, 3]
        vivas = np.flatnonzero(np.asarray(visivel[q], bool)[sub])
        dono, A = _ver(P, F[vivas], base, centro, larg, 2 * CELA)
        im = _reduz(_textura(malha, F, sub, np.where(dono >= 0, vivas[dono], -1) if len(vivas) else dono, A, tx))
        d = ImageDraw.Draw(im)
        ponto = lambda x: ((((np.asarray(x) - centro) @ base.T)[..., :2] * (1, -1) / larg + .5) * CELA)
        def trilho(x, cor, ok, largura, passo=1):
            u = ponto(x)
            for i in range(0, len(u) - 1, passo):
                if ok[i] and ok[i + 1] and np.isfinite(u[i:i + 2]).all():
                    d.line([tuple(u[i]), tuple(u[i + 1])], fill=cor, width=largura)
        for l, j in juntas(e, L).items():
            z = L[l]['curvas']
            t, ok, cor = z['trajetorias'], np.asarray(z['mao_visivel']) & np.asarray(z['visivel']), LADO[l]
            fraca = tuple(c // 2 for c in cor)
            if modo == 'peito':
                trilho(t['mao']['peito'], cor, ok, 2)
                agora, parado = t['mao']['peito'][q], t['mao']['peito'][L[l]['quadro_referencia']]
            else:
                trilho(t['mao']['real'], cor if modo == 'real' else fraca, ok, 2)
                trilho(t['mao']['congelado'], fraca if modo == 'real' else cor, ok, 1 if modo == 'real' else 2, 2)       # tracejado: um trecho sim, outro não
                if 'arma' in t and modo == 'real':
                    trilho(t['arma']['real'], fraca, np.asarray(t['arma']['visivel']), 1)
                agora, parado = (t['mao']['real'][q], t['mao']['congelado'][q]) if modo == 'real' else (t['mao']['congelado'][q], t['mao']['real'][q])
            for x, r, cheio in ((parado, 4, False), (agora, 4, True)):
                u, v = ponto(x)
                d.ellipse([u - r, v - r, u + r, v + r], fill=cor if cheio else None, outline=(255, 255, 255) if cheio else cor)
            for i in j[1:]:
                M = G @ w[q, i]
                R = M[:3, :3] / np.maximum(np.linalg.norm(M[:3, :3], axis=0), 1e-9)
                for k in range(3):
                    d.line([tuple(ponto(M[:3, 3])), tuple(ponto(M[:3, 3] + .22 * braco * R[:, k]))], fill=EIXOS[k], width=2)
        return im

    def camera(w, L, p, base, onde):
        """Centro parado e meia largura que cobre peito, mãos e controle no clipe todo."""
        c = (w[:, p, :3, 3].mean(0) if onde != 'peito' else X[p])
        x = [np.where(np.asarray(b['curvas']['trajetorias']['mao']['visivel'])[:, None], np.asarray(b['curvas']['trajetorias']['mao'][k]), c) for b in L.values() if b['estado'] == 'medido' for k in (('peito',) if onde == 'peito' else ('real', 'congelado'))]
        return c, float(np.nanmax(np.abs((np.concatenate(x) - c) @ base.T)[:, :2])) if x else braco

    tem = contra is not None and not isinstance(contra, str) and bool(juntas(contra['E'], contra['lados']))
    p1 = next(iter(J.values()))[0]
    c1, a1 = camera(W, lados, p1, JOGO, 'mundo')
    c3, a3 = camera(W, lados, p1, FRENTE, 'peito')
    if tem:
        p4 = next(iter(juntas(contra['E'], contra['lados']).values()))[0]
        c4, a4 = camera(contra['W'], contra['lados'], p4, JOGO, 'mundo')
        a1 = max(a1, a4)
    l1, l3 = (2 * (a + .35 * braco) for a in (a1, a3))
    fileiras = [[], [], [], []]
    for q in Q:
        ms = f'q{q} {q / fps * 1000:.0f} ms' + ''.join(f', pico {l}' for l, y in picos.items() if y == q)
        fileiras[0].append((f'{rotulo}: {ms}', quadro(E, m, W, vis, tex, lados, p1, q, JOGO, c1, l1, 'real')))
        fileiras[1].append((f'bracos congelados: q{q}', quadro(E, m, congelado, vis, tex, lados, p1, q, JOGO, c1, l1, 'congelado')))
        fileiras[2].append((f'preso ao peito, de frente: q{q}', quadro(E, m, W, vis, tex, lados, p1, q, FRENTE, c3, l3, 'peito')))
        if tem:
            y = q if len(contra['W']) == n else round(q * (len(contra['W']) - 1) / max(n - 1, 1))
            fileiras[3].append((f'{contra["rotulo"]}: q{y}' + ('' if len(contra['W']) == n else ' (mesma fase)'), quadro(contra['E'], contra['m'], contra['W'], contra['vis'], contra['tex'], contra['lados'], p4, y, JOGO, c4, l1, 'real')))
    if not tem:
        fileiras.pop()

    largura, grafico = 5 * CELA + 4 * 4, 150
    topo = CABECA
    im = Image.new('RGB', (largura, topo + len(fileiras) * (CELA + FAIXA) + FAIXA + grafico), (0, 0, 0))
    d, f = ImageDraw.Draw(im), _fonte(12)
    y = 6
    for i, t in enumerate([*linhas, *([] if tem else ['outra versão: ' + (contra if isinstance(contra, str) else 'sem braço medido')]), f'jogo: {l1:.2f} m de largura | preso ao peito: {l3:.2f} m']):
        for parte in _quebrar(folhas.limpo(t), 100 if i == 0 else 190):
            if y < topo - 12:
                d.text((8, y), parte, fill=(255, 255, 255) if i == 0 else (205, 205, 205), font=_fonte(16 if i == 0 else 12))
                y += 21 if i == 0 else 15
    x = 4 * (CELA + 4) + 8
    for i, (cor, t) in enumerate((*((LADO[l], f'braco {l}: caminho da mao') for l in LADO), ((200, 200, 200), 'tracejado: mao do braco congelado'), ((200, 200, 200), 'ponto cheio: agora; vazio: controle'),
                                  *zip(EIXOS, (f'eixo local {k}: ombro, cotovelo, mao' for k in 'XYZ')))):
        d.rectangle([x, 10 + 20 * i, x + 14, 20 + 20 * i], fill=cor)
        d.text((x + 22, 7 + 20 * i), t, fill=(235, 235, 235), font=f)
    for l, L in enumerate(fileiras):
        for c, (t, q) in enumerate(L):
            x0, y0 = c * (CELA + 4), topo + l * (CELA + FAIXA)
            d.text((x0 + 4, y0 + 1), folhas.limpo(t)[:54], fill=(225, 225, 225), font=f)
            im.paste(q, (x0, y0 + FAIXA))
    y0, meia = topo + len(fileiras) * (CELA + FAIXA) + FAIXA // 2, (largura - 4) // 2
    giro = lambda b: np.r_[np.nan, np.max([np.asarray(z['graus_s'], float)[1:] for z in list(b['curvas']['juntas'].values())[1:]], axis=0)]      # sem o tronco; o quadro 0 não tem passo antes
    im.paste(_grafico([(l, LADO[l], curva(lados[l], 'pose')) for l in J], n, fps, Q, 'mao longe do braco congelado, em comprimentos de braco', meia, grafico), (0, y0))
    im.paste(_grafico([(l, LADO[l], giro(lados[l])) for l in J], n, fps, Q, 'giro proprio da junta mais rapida do ramo, graus por segundo', meia, grafico), (meia + 4, y0))
    return dict(_gravar(im, saida), quadros=Q, outra=contra['rotulo'] if tem else None, controle='os dois braços presos ao tronco na pose do quadro de referência de cada um',
                limites=['textura sem luz, material nem brilho', 'câmera parada no peito médio: arma ou peça comprida pode sair do quadro', 'faces ordenadas pela profundidade média', 'caminhos e eixos são desenhados por cima da malha, mesmo quando ela os tapa'])


def _gravar(im, saida):
    """Grava num temporário ao lado e troca de uma vez."""
    saida = Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    tmp = saida.with_name(f'.{saida.name}.{os.getpid()}.png')
    try:
        im.save(tmp, 'PNG')
        tmp.replace(saida)
    finally:
        tmp.unlink(missing_ok=True)
    return dict(caminho=str(saida.resolve()), sha256=hashlib.sha256(saida.read_bytes()).hexdigest()[:16], largura=im.width, altura=im.height)


def _quebrar(t, n):
    r, linha = [], ''
    for p in t.split():
        if linha and len(linha) + len(p) >= n:
            r.append(linha)
            linha = ''
        linha += (' ' if linha else '') + p
    return r + [linha] if linha else r
