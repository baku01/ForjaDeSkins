"""O modelo da cena para o navegador desenhar: malha em repouso, uma matriz por osso e quadro, texturas e o que aparece em cada quadro.

  modelo('zed/0', 'Run')      serve a todas as vistas: a câmera vem de `projecao` da cena

Nada é animado nem escolhido aqui. O clipe, os quadros, as peças visíveis e as que o clipe manda para longe são os de `visor_render`; a textura de cada peça e o corte por alfa, os de `base.cor.desenhar`.
Os arrays vão em base64, little-endian, linha a linha: Float32, menos `indices` (Uint16) e `faces` (Uint32).
`nomes` e `repouso` dizem onde cada osso fica: `matrizes[quadro][osso] @ (repouso, 1)` é a junta naquele quadro, e a página gira a câmera sem pedir outra prévia.

Para sair igual à imagem da cena, quem desenha faz como `base.cor`:
  posição    soma de pesos[k] * (matrizes[quadro][indices[k]] @ (x, y, z, 1)), em metros, e depois `projecao.matriz` e `desloca`
  avesso     não é desenhado: na tela, com y para baixo, a face de frente tem (b - a) x (c - a) < 0
  textura    bilinear, repete fora de 0 a 1, V = 0 na linha de cima
  alfa       pixel com alfa abaixo de CORTE some e não tapa os outros; os demais são opacos. Peça que o jogo não corta já vai com alfa 255
"""
import base64
import io
import threading
from collections import OrderedDict

import numpy as np
from PIL import Image

from . import visor_render as R
from .base import cor
from .formatos import H
from .visor_projecao import longe_do_corpo

CORTE = .3                                          # o de `cor.desenhar`
LADO_TEXTURA = 2048                                 # maior que isto, reduz pela média: a imagem vai até 1536 px
TETO = 64_000_000                                   # bytes de base64 num modelo
_LE = threading.Lock()                              # ler a malha passa por um arquivo só da fonte. À parte da trava do desenho: o modelo não espera a cena
AMOSTRA_PX = 96                                     # altura do desenho que só serve para `cor.desenhar` escolher as texturas
_PINTURAS, GUARDA, _PINTA = OrderedDict(), 6, threading.Lock()


def _b64(a, tipo):
    return base64.b64encode(np.ascontiguousarray(a, tipo).tobytes()).decode()


def _png(t, corta):
    """-> (data URL, fator da redução)"""
    k = -(-max(t.shape[:2]) // LADO_TEXTURA)
    if k > 1:
        t = np.uint8(cor._reduz(t, k) + .5)
    if not corta:                                                       # aqui o alfa guarda outra coisa, como brilho
        t = np.dstack([t[..., :3], np.full(t.shape[:2], 255, np.uint8)])
    b = io.BytesIO()
    Image.fromarray(t).save(b, 'PNG', compress_level=3)
    return 'data:image/png;base64,' + base64.b64encode(b.getvalue()).decode(), k


def _corpo(z, todas=False):
    """Um corpo só, com toda peça que aparece em algum quadro, ou com todas as da malha."""
    vistas = {H(s) for k in z.corpos for s in k}
    return R._Corpo(z.f, z.a, (lambda h: True) if todas else vistas.__contains__, dict(E=z.E, X=None, nome=''), resolucao=None)


def _faces_por_quadro(z, C, quadros, coluna):
    """(quadros, faces de C): a face está em cena naquele quadro. Sai das peças que o grafo mostra e dos ossos que o clipe manda para longe, sem posar a malha: assim cabe o clipe inteiro.
    A face que encolhe a nada continua aqui: some sozinha no desenho, e cada uma com o seu quadro de sumir daria centenas de grupos."""
    peca = {k: np.isin(C.M, np.unique(K.M)) if K is not None else np.zeros(len(C.F), bool) for k, K in z.corpos.items()}
    r, fora = np.array([peca[z.vistas[q]] for q in quadros]), longe_do_corpo(z, coluna, R.LONGE)[quadros]
    _, ossos, pesos = C.pele
    for b in np.flatnonzero(fora.any(0)):                               # osso a osso: a tabela inteira, de quadro por vértice, passaria de 20 MB
        r[np.ix_(fora[:, b], ((ossos == b) & (pesos > 0)).any(1)[C.F].any(1))] = False
    return r


def _pinturas(z, C):
    """-> ({peça: (data URL, vezes que foi reduzida)}, peças sem textura). É da skin, não do clipe: ler, escolher e comprimir de novo era quase todo o tempo de trocar de clipe. A primeira vez lê todas as peças, inclusive as que este clipe não mostra."""
    dono, nomes = getattr(z, 'marca', None), {C.subs[k] for k in np.unique(C.M)}
    with _PINTA:
        r = _PINTURAS.pop(dono, None)
        if r is None:
            with _LE:
                K = _corpo(z, todas=dono is not None)
            alto = max(float(np.ptp(K.bind[K.usados(), 2])), 1e-6)
            d, urls = cor.desenhar(z.tintas, z.F, z.a, K.desenhado(K.bind, AMOSTRA_PX / alto, 0.)), {}
            for k in d['ks']:
                if (t := d['T'][k]) is not None and (id(t), d['corte'][k]) not in urls:
                    urls[id(t), d['corte'][k]] = _png(t, d['corte'][k])
            r = {K.subs[k]: urls[id(d['T'][k]), d['corte'][k]] for k in d['ks'] if d['T'][k] is not None}, {x.partition(': ')[0]: x for x in d['falta']}
        if dono is not None:                                            # sem saber de quem é, não se guarda
            _PINTURAS[dono] = r
            while len(_PINTURAS) > GUARDA:
                _PINTURAS.popitem(last=False)
    return r[0], sorted(x for n, x in r[1].items() if n in nomes)


def modelo(ident, clipe):
    """O contrato de /api/modelo, com o clipe inteiro. ValueError com o motivo quando não dá."""
    z = R._abrir(ident, clipe)
    quadros, coluna = R._amostrados(len(z.T), R.TODOS), R._coluna(z.E)
    avisos = z.avisos + R._tirados(z, coluna)
    try:
        with _LE:
            C = _corpo(z)
    except ValueError:
        raise ValueError('nenhuma peça visível em quadro algum') from None
    R.aquecer()
    pintadas, faltas = _pinturas(z, C)
    if faltas:
        avisos.append('peças sem textura de cor legível, não desenhadas: ' + '; '.join(faltas))
    cena = _faces_por_quadro(z, C, quadros, coluna) & np.isin(C.M, [k for k in np.unique(C.M) if C.subs[k] in pintadas])
    if not cena.any():
        raise ValueError('nenhuma peça com textura visível em quadro algum')
    if vazios := [q for q, L in zip(quadros, cena) if not L.any()]:
        avisos.append(f'nenhuma peça visível nos quadros {vazios}')
    usadas = np.flatnonzero(cena.any(0))
    # um grupo por peça e por conjunto de quadros em que ela aparece: a peça que perde faces no caminho vira mais de um
    marca = np.vstack([C.M[usadas].astype('>u4').view(np.uint8).reshape(-1, 4).T, np.packbits(cena[:, usadas], axis=0)])      # em bits: um clipe longo ocuparia 60 MB em inteiros
    _, primeira, grupo = np.unique(marca, axis=1, return_index=True, return_inverse=True)
    grupo = np.ravel(grupo)
    us, F = np.unique(C.F[usadas], return_inverse=True)
    F = F.reshape(-1, 3)
    texturas, qual, grupos, tamanho = [], {}, [], 0
    for g, i in enumerate(primeira):
        k = C.M[usadas[i]]
        chave, menor = pintadas[C.subs[k]]
        if chave not in qual:
            qual[chave] = len(texturas)
            texturas.append(url := chave)
            tamanho += len(url)
            if menor > 1:
                avisos.append(f'textura de {C.subs[k]} reduzida {menor} vezes no desenho pelo navegador')
        grupos.append(dict(textura=qual[chave], faces=_b64(F[grupo == g], '<u4')))
    X = (z.W[quadros] @ z.E.inv)[:, :, :3]
    X = np.where(np.isfinite(X).all((2, 3), keepdims=True), X, 0)       # osso inválido só move o que já saiu de cena, e um NaN estragaria a soma dos outros
    pos, ossos, pesos = (a[us] for a in C.pele)
    r = dict(versao=1, id=z.ref['id'], clipe=clipe, folha=z.folha, total=len(z.T), quadros=quadros, vertices=len(us), ossos=len(z.E), posicoes=_b64(pos, '<f4'), uv=_b64(C.uv[us], '<f4'), indices=_b64(ossos, '<u2'), pesos=_b64(pesos, '<f4'),
             matrizes=_b64(X, '<f4'), nomes=list(z.E.nomes), repouso=_b64(np.linalg.inv(np.broadcast_to(z.E.inv, (len(z.E), 4, 4)))[:, :3, 3], '<f4'), texturas=texturas, grupos=grupos, visibilidade=[np.flatnonzero(L[usadas[primeira]]).tolist() for L in cena], avisos=avisos)
    tamanho += sum(len(r[k]) for k in ('posicoes', 'uv', 'indices', 'pesos', 'matrizes')) + sum(len(g['faces']) for g in grupos)
    if tamanho > TETO:
        raise ValueError(f'o modelo tem {tamanho / 1e6:.0f} MB, e o limite é {TETO / 1e6:.0f}')
    return r
