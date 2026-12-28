"""Queda e efeitos no MESMO relógio e na mesma câmera: `analisar(proj, 'spell4', mais=['R_Land@12:Buffbone_Glb_Ground_Loc'])`.

Mede no clipe quando o pé toca, a bacia chega ao fundo e assenta, e quando cada efeito começa, tem o pico e some DENTRO da cena, tapado pelo corpo quando for o caso.
Grava uma prancha: sequência de quadros vizinhos, linha do tempo e as poses principais sobre três chãos, sem e com efeito. Sem evidência, a resposta é `inconclusivo`, com o motivo
em `pendencias`; nunca um "passou" por falta de medida. `ok` diz que a medição fechou. Não diz que a queda é boa nem que o jogo mostra igual.

`capturar` é a captura controlada: a mesma cena em passes de fundo, corpo, efeito e composição, com fundo, câmera, resolução, exposição, relógio, sorteio e camadas escolhidos um a um.
`ensaio_vfx` a roda isolada, com duas versões nas mesmas condições.

`fonte` de cada efeito: grafo_original (a Riot dispara igual), grafo_da_skin (evento posto ou mudado pela skin), manual (só existe em `mais`; o disparo real não foi achado).
"""
import contextlib
import copy
from collections import Counter
from functools import cache
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import numpy as np
from PIL import Image, ImageDraw
from . import anatomia, chao, folhas, formatos as fm, funcional, inventario as iv, previa_vfx as pv
from .base import cor
from .formas import grade
from .pintura import ruido
from .previa_vfx import CHAO, OLHO, RASTRO, Palco, Previa, disparos, eventos_de_efeito, sempre_ligados, soltar

nu = fm.nu

FUNDOS = dict(bilgewater=16., rift=25., aram=33.)                      # L* mediano do chão dos mapas, sem luz assada (base/COR.md, "Contra o cenário")
VISTO = .09                                                            # diferença de cor que conta como efeito: a mesma de `investiga.efeito`
RESTO = .1                                                             # começo e fim: acima desta parte do pico
MINIMO = .05                                                           # leitura (% da tela x contraste) abaixo disto = não aparece
RECORTE = 10.                                                          # L* que separa o contorno do chão, como em base/COR.md
TOQUE = 3.                                                             # % da altura: pé a menos disto do chão está apoiado
ASSENTA = 1.                                                           # % da altura: bacia a menos disto da pose final está parada
PARADA = 3.                                                             # % da altura por segundo: acima disto a bacia ainda está a caminho
RUIDO = .1                                                             # % da altura num passo: abaixo disto é tremor do arquivo, não movimento
SEGURA = 200.                                                          # ms: parada final mais curta que isto vale, mas com aviso
IGUAL = 1.                                                             # L*: contorno abaixo disto não se distingue do chão
TETO, SOBRA = 144, 5.                                                  # quadros na prancha; segundos medidos depois do disparo
MEDE, PX, POR_LINHA = 120, 210, 8
PX_ROSTO, ROSTO_MIN = 72, 40                                           # recorte da cabeça, em pixels; menos pixels de rosto que isto = de costas ou tapado
RESPOSTA = 100.                                                        # ms: efeito que começa ou tem o pico a até isto do toque responde a ele. Heurística, não regra da Riot


def marcos(z, pes, fps):
    """z: altura da bacia; pes: ponto mais baixo dos pés (nan = escondido), ambos em % da altura do campeão. -> ({marco: quadro}, medidas, pendências)"""
    m, falta = {}, []
    queda = funcional._queda(z, fps) if len(z) > 2 else {}
    if not queda:
        return m, {}, ['queda não detectada: a bacia não cai 12% da altura a mais de 60%/s neste clipe']
    v = np.gradient(z) * fps
    q = int(v.argmin())
    b = q + int(z[q:].argmin())
    ar = np.flatnonzero(pes[:b + 1] > TOQUE) if pes is not None else []
    if not len(ar):
        falta.append('contato indefinido: ' + ('sem pele de pé reconhecida' if pes is None else 'o pé nunca sai do chão antes do fundo da queda (o salto pode vir do jogo, não do clipe)'))
    elif ar[-1] >= b or np.isnan(pes[ar[-1] + 1]):
        falta.append('contato indefinido: o pé ainda está no ar, ou escondido, quando a bacia chega ao ponto mais baixo')
    elif ar[-1] + 1 <= int(z[:q + 1].argmax()):
        falta.append('contato indefinido: o último toque do pé é anterior ao começo da queda')
    else:
        m['contato'] = int(ar[-1]) + 1
    subiu, passos = float(z[-1] - z[b]), np.diff(z[b:])
    anda = np.flatnonzero(np.abs(passos) > max(PARADA / fps, RUIDO))
    desde = b + int(anda[-1]) + 1 if len(anda) else b                      # daqui ao fim nenhum passo se nota
    segura = len(z) - 1 - desde
    deriva = float(z[-1] - z[desde])                                       # passos pequenos que somados ainda são subida
    parada = segura >= 2 and not (abs(deriva) > RUIDO and abs(deriva) / segura * fps > PARADA)
    k = min(max(2, len(z) // 8, round(.2 * fps)), len(passos))
    media = float(z[-1] - z[-1 - k]) / k * fps if k else 0.
    ultimo = float(passos[-1]) * fps if k else 0.
    estado = 'sem_retorno' if subiu <= ASSENTA else 'estabilizada' if parada else 'parcial'
    if max(subiu, queda['compressao']) <= ASSENTA:                         # no limite, o fundo já conta como assentado
        falta.append('sem compressão medível: a bacia não afunda abaixo da pose final. A recuperação pode estar no clipe seguinte')
    else:
        m['compressao'] = b
        if estado == 'estabilizada':
            m['recuperacao'] = b + int(np.flatnonzero(np.abs(z[b:] - z[-1]) > ASSENTA)[-1]) + 1
        else:
            falta.append(f'recuperação não termina no clipe: no último quadro (q{len(z) - 1}) a bacia está {subiu:.1f}% da altura acima do fundo'
                         + (f' e ainda se move (último passo {ultimo:+.1f}%/s, média final {media:+.1f}%/s)' if not parada else ', parada no nível do fundo') + '. Confira a emenda')
    retorno = dict(estado=estado, quadro_fundo=b, altura_fundo_pct=round(float(z[b]), 2), ultimo_quadro=len(z) - 1, altura_final_pct=round(float(z[-1]), 2), subiu_pct=round(subiu, 2),
                   estabilidade_local=dict(parada=bool(parada), desde_quadro=desde, duracao_ms=round(segura / fps * 1000, 1), ultimo_passo_pct_s=round(ultimo, 2)),
                   tendencia_media=dict(pct_s=round(media, 2), quadros=k))
    return m, {k: round(float(x), 2) for k, x in queda.items()} | dict(pico_da_queda=q, retorno=retorno), falta


def _bacia_parada(proj, P, i, alt, original):
    """Altura da bacia no começo do idle1 da mesma versão, em % da altura: para onde a volta deveria levar. None sem idle1."""
    try:
        T, R, S = fm.ler_anm((proj.orig if original else proj.novo)(proj.anims()[proj.nome_anim('idle1')]), P.m.E.sk)[:3]
    except (SystemExit, FileNotFoundError):
        return None
    return float(P.m.E.fk(T[:1], R[:1], S[:1])[0, i, 2, 3] / alt * 100)


def envelope(F, q0, aberto):
    """Leitura por quadro -> (início, pico, fim, trechos acesos [[de, até]]). fim None = ainda aparece no último quadro medido, ou não tem fim (laço)."""
    vivo = np.flatnonzero(F > RESTO * F.max())
    trechos = [[q0 + int(x[0]), q0 + int(x[-1])] for x in np.split(vivo, np.flatnonzero(np.diff(vivo) > 1) + 1)]      # efeito que pisca apaga no meio
    return trechos[0][0], q0 + int(F.argmax()), None if aberto or vivo[-1] == len(F) - 1 else trechos[-1][1], trechos


def _vida(v, x, n, fps):
    """-> (laço?, primeiro e último quadro em que o disparo pode aparecer)"""
    fichas = [iv.emissor(e) for e in _emissores(v, x['efeito'])]
    laco, q0 = any(f['laco'] for f in fichas), max(0, int(np.ceil(x['quadro'])))
    return laco, q0, max(n - 1, q0 + 2) if laco else q0 + 3 + int(np.ceil(min(max([f['fim'] for f in fichas] or [0.]), SOBRA) * fps))


def _pele_do_rosto(m):
    """Vértices do rosto e da cabeça inteira, sem cabelo, chifre nem outra peça solta. Submesh chamado rosto ou face vale por si; sem ele, é a metade da frente da cabeça no repouso."""
    i = anatomia.partes_com_reserva(m.E).get('cabeca')
    if i is None:
        return None
    ossos, fila = set(), [i]
    while fila:
        k = fila.pop()
        ossos.add(k)
        fila += [j for j in range(len(m.E)) if m.E.pai[j] == k and anatomia.tipo_apendice(m.E.nomes[j]) == 'outro']
    dito = np.zeros(len(m.pos), bool)
    for nome, v0, nv, *_ in m.d['subs']:
        dito[v0:v0 + nv] |= bool(re.search(r'(^|_)(rosto|face)(_|\d|$)', nome.lower()))
    cabeca = dito | np.isin(m.dom, list(ossos))
    if not cabeca.any():
        return None
    y = m.pos[:, 1]
    return i, dito if dito.any() else cabeca & (y <= (y[cabeca].min() + y[cabeca].max()) / 2), cabeca


def rosto(P, v, toca, quadros):
    """O rosto continua legível com os efeitos por cima? Recorte da cabeça, sem e com efeito, em cada quadro com disparo vivo.

    `modo` detalhe: quanto do claro e escuro do próprio rosto (P90 - P10 de L*) sobra debaixo do efeito, descontado o que o efeito apaga, achata ou embaralha.
    `modo` contorno, para rosto sem desenho: a borda da cabeça contra o que está em volta, no pior dos três chãos. Só perde onde o efeito passa por cima; clarão atrás não conta.
    -> dict(modo, motivo, quadros=[dict(quadro, sem, com, muda, cobre_pct)]); `muda`: P90 da diferença de cor (CIEDE2000) nos pixels do rosto; sem e com em L*. Quadro sem rosto à vista fica de fora"""
    r = dict(modo=None, motivo='', quadros=[])
    if not (pele := _pele_do_rosto(P.m)):
        return r | dict(motivo='sem cabeça reconhecida, ou sem pele nela')
    i, frente, cabeca = pele
    B, tudo = P.m.pos[cabeca], (PX_ROSTO, PX_ROSTO)
    larg, meio = 2.2 * float(np.ptp(B, axis=0).max()) * P.k, np.r_[(B.min(0) + B.max(0)) / 2, 1.]
    ca = lambda a, t='<f4': np.ascontiguousarray(a, t).tobytes()
    vivos = [(x, *_vida(v, x, len(P.W), P.fps)[1:]) for x in toca]

    def ver(q, chao):
        """-> (sem, com, pixels do rosto, pixels da cabeça); None se o rosto não está à vista"""
        centro = P._jogo((P.W[min(q, len(P.W) - 1), i] @ P.m.E.inv[i] @ meio)[:3]) * P.k
        sem, v.fundura = P.desenhar(q, PX_ROSTO, larg, centro, fundo=_tom(FUNDOS[chao]))
        V, F, _ = P.pele
        T = (V - centro) @ OLHO.T

        def visto(quem):
            G = F[quem[F].all(1)]
            if not len(G):
                return np.zeros(tudo, bool)
            A, dono = nu.rasterizar(ca(np.c_[T[:, 0] / larg + .5, .5 - T[:, 1] / larg]), ca(G, '<i4'), ca(T[:, 2:]), 1, PX_ROSTO, 0.)
            return (np.frombuffer(dono, '<i4').reshape(tudo) >= 0) & (np.abs(np.frombuffer(A, '<f4').reshape(tudo) - v.fundura) < .05)
        m = visto(frente)
        if m.sum() < ROSTO_MIN:
            return None
        com = sem.copy()
        for x, a, b in vivos:
            if a <= q <= b:
                soltar(P, v, x, q, com, PX_ROSTO, larg, centro)
        return sem, com, m, visto(cabeca)

    def detalhe(sem, com, m, _):
        a, b = cor.lab(sem[m])[:, 0], cor.lab(com[m])[:, 0]
        faixa, var, liga = float(np.ptp(np.percentile(a, (10, 90)))), float(a.var()), float(((a - a.mean()) * (b - b.mean())).mean())
        return faixa, float(faixa * min(1., max(0., liga / var)) * min(1., max(0., liga / max(np.sqrt(var * b.var()), 1e-9)))) if var > 1e-9 else 0.

    def borda(sem, com, _, toda):
        onde, a = _borda(sem, toda)
        muda = np.abs(com - sem).max(-1)[onde] > VISTO
        return tuple(float(np.median(x)) if len(x) else 0. for x in (a, np.where(muda, _borda(com, toda)[1], a)))

    if not vivos:
        return r | dict(motivo='não medido: nenhum disparo deste clipe pôde ser desenhado')
    L = {q: x for q in quadros if any(a <= q <= b for _, a, b in vivos) and (x := ver(q, 'rift'))}
    if not L:
        return r | dict(motivo='não aparece em nenhum quadro com efeito: de costas, tapado ou escondido')
    D = {q: detalhe(*x) for q, x in L.items()}
    r['modo'] = 'detalhe' if np.median([a for a, _ in D.values()]) >= RECORTE else 'contorno'
    if r['modo'] == 'contorno':                                        # por dentro do rosto o chão não aparece; na borda, sim
        D = {q: min((borda(*x), *(borda(*ver(q, f)) for f in FUNDOS if f != 'rift')), key=lambda y: y[1]) for q, x in L.items()}
    muda = lambda sem, com, m, _: round(float(np.percentile(cor.ciede2000(cor.lab(com[m]), cor.lab(sem[m])), 90)), 2)
    r['quadros'] = [dict(quadro=q, sem=round(a, 2), com=round(b, 2), muda=muda(*L[q]), cobre_pct=round(100 * float((np.abs(L[q][1] - L[q][0]).max(-1)[L[q][2]] > VISTO).mean()), 1)) for q, (a, b) in D.items()]
    return r


def rosto_por_variante(proj, clipe, *, original=False, modelo='principal'):
    """`rosto` em cada variante do grafo que solta efeito, no ritmo dela. -> ({hash da variante: medida}, o que não dá para desenhar). Nada fica gravado no projeto."""
    rel = proj.anims(modelo)[proj.nome_anim(clipe, modelo)]
    sempre = re.search(r'(^|:)(idle1?|run)$', clipe) and sempre_ligados(proj, modelo, original)      # o que nunca apaga se vê no parado e na corrida
    V = [x for x in eventos_de_efeito(proj, rel, modelo, original) if x['eventos'] or sempre]
    if not V:
        return {}, []
    with tempfile.TemporaryDirectory() as t:
        p = copy.copy(proj)
        p.trabalho = Path(t)                                           # a textura convertida para PNG iria para trabalho/previa
        p.anims = cache(proj.anims)                                    # senão a pasta é relida várias vezes por quadro
        P, v = Palco(p, clipe, original, modelo), Previa(p, original, modelo)
        toca, fora = disparos(p, P, v, (), modelo, original)
        r, feito = {}, {}
        for x in V:
            P.fps = 1 / x['tick'] if x['tick'] else 30.
            dela = [y for y in toca if x['clipe'] in y['variantes'] or y['fonte'] == 'sempre']
            chave = round(P.fps, 4), tuple((y['efeito'], y['osso'], y['quadro']) for y in dela)
            if chave not in feito:
                feito[chave] = rosto(P, v, dela, range(len(P.W)))
            r[x['clipe']] = feito[chave]
    return r, fora


def _tom(L):
    """O chão da prévia com outra claridade L*."""
    c = cor.linear(np.array(CHAO))
    return cor.srgb(c * ((L + 16) / 116) ** 3 / (c @ [.2126, .7152, .0722]))


def _vizinhos(m, r):
    """Soma num quadrado de lado 2r+1 em volta de cada pixel."""
    c = np.pad(np.pad(m.astype(float), r).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    k = 2 * r + 1
    return c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]


def _borda(img, corpo):
    """-> (borda de dentro, diferença de L* de cada pixel dela contra os vizinhos de fora)"""
    L, r = cor.lab(img)[..., 0], max(2, len(img) // 60)
    fora = _vizinhos(~corpo, r)
    borda = corpo & (_vizinhos(~corpo, 1) > .5)
    return borda, np.abs(L[borda] - _vizinhos(np.where(corpo, 0, L), r)[borda] / np.maximum(fora[borda], 1))


def contorno(img, corpo):
    """O corpo se separa do que está em volta? Diferença de L* mediana na borda e % dela acima de RECORTE. None sem borda."""
    borda, d = _borda(img, corpo)
    if not borda.any():
        return None
    return dict(dL=round(float(np.median(d)), 1), recorte_pct=round(100 * float((d > RECORTE).mean()), 1))


def contraste(sem, com, corpo):
    """Uma pose num chão, sem e com os efeitos. `efeito`: quanto muda o que está por baixo, e que parte do corpo ele cobre."""
    m = np.abs(com - sem).max(-1) > VISTO
    r = dict(corpo_sem_efeito=contorno(sem, corpo), corpo_com_efeito=contorno(com, corpo), efeito=None)
    if m.any():
        a, b = cor.lab(com[m]), cor.lab(sem[m])
        r['efeito'] = dict(area_pct=round(100 * float(m.mean()), 2), dL=round(float(np.median(a[:, 0] - b[:, 0])), 1), dE=round(float(np.median(cor.ciede2000(a, b))), 1),
                           cobre_corpo_pct=round(100 * float(m[corpo].mean()), 1) if corpo.any() else None)
    return r


def _textura(P, q):
    """Claridade só da textura no que aparece, pesada pela área dos triângulos: sem luz, chão nem efeito."""
    m = P.m
    vis = m.mostra(P.clipe, [q])[0][m.M]
    F, M, V = m.F[vis], m.M[vis], m.poses(P.clipe, [q])[0]
    w, uv, c = np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1), m.uv[F].mean(1), np.zeros((len(F), 3))
    for k in np.unique(M):
        t, i = P.tex[k], M == k
        c[i] = t[(uv[i, 1] * t.shape[0]).astype(int) % t.shape[0], (uv[i, 0] * t.shape[1]).astype(int) % t.shape[1]]
    L = cor.lab(c)[:, 0] if len(F) else np.zeros(0)
    o = np.argsort(L)
    s = w[o].cumsum()
    return {f'L{p}': round(float(L[o][min(np.searchsorted(s, p / 100 * s[-1]), len(o) - 1)]), 1) for p in (10, 50, 90)} if len(F) and s[-1] > 0 else None


def _materiais(proj, original):
    from .inspecao import materiais
    abre = proj.orig if original else proj.novo
    x = materiais(SimpleNamespace(orig=abre, rel=proj.rel), 'principal').get('overrides', [])
    return dict(simulado=False, trocas=[{k: f'{v:08x}' if isinstance(v, int) else v for k, v in o.items()} for o in x], limite='brilho, reflexo e camadas do shader só existem no jogo')


def _emissores(v, s):
    """Emissores ligados de um sistema e dos filhos que ele solta."""
    return [e for n in dict.fromkeys([s, *(f for e in v.S[s] for f in v._filhos(e))]) for e in v.S[n] if not fm.valor(e, 'disabled')]


def _camera(P, toca, v, ate):
    """Largura e centro fixos em que cabem o corpo do clipe inteiro e os efeitos presos a osso."""
    pts = []
    for q in sorted({int(x) for x in np.linspace(0, len(P.W) - 1, min(len(P.W), 24))}):
        P.desenhar(q, 8, 620., (0, 0, 0))
        V, F, _ = P.pele
        if len(F):
            T = V[np.unique(F)] @ OLHO.T
            pts += [T.min(0), T.max(0)]
    for x in toca if pts else ():
        if not x['voo']:
            r = min(max([f['tamanho'] for f in map(iv.emissor, _emissores(v, x['efeito'])) if not f['malha']] or [0]), 400.)
            for q in (x['quadro'], ate):
                c = OLHO @ P.osso(x['osso'], q)[1]
                pts += [c - r, c + r]
    a, b = (np.min(pts, 0), np.max(pts, 0)) if pts else (np.zeros(3), np.zeros(3))
    return max(420., 1.12 * float((b - a)[:2].max())), tuple(float(x) for x in np.r_[(a + b)[:2] / 2, 0] @ OLHO)


def _bloco(im, txt, marca=False):
    s = Image.new('RGB', (im.shape[1], im.shape[0] + 26), (92, 62, 12) if marca else (0, 0, 0))
    s.paste(Image.fromarray(np.uint8(np.clip(im, 0, 1) * 255)), (0, 26))
    for i, t in enumerate(txt[:2]):
        ImageDraw.Draw(s).text((3, 1 + 12 * i), folhas.limpo(t)[:34], fill='white')
    return s


def _linha_do_tempo(m, efeitos, ini, fim, n, fps):
    """Corpo e efeitos na mesma régua de quadros: traço = aparece, risco branco = pico."""
    larg, nome = PX * POR_LINHA, 330
    im = Image.new('RGB', (larg, 40 + 18 * len(efeitos)), (18, 20, 26))
    d, x = ImageDraw.Draw(im), lambda q: nome + (q - ini) / max(1, fim - ini) * (larg - nome - 90)
    dentro = lambda q: ini <= q <= fim
    passo = max(1, round((fim - ini) / 12))
    for q in range(ini, fim + 1, passo):
        d.text((x(q), 2), f'q{q}', fill=(150, 156, 168))
    d.text((4, 20), 'corpo', fill='white')
    d.line((x(ini), 27, x(min(fim, n - 1)), 27), fill=(110, 116, 130), width=2)
    for k, q in m.items() if n - 1 in m.values() or not dentro(n - 1) else [*m.items(), ('fim do clipe', n - 1)]:
        if not dentro(q):
            continue
        d.line((x(q), 18, x(q), im.height), fill=(200, 140, 40))
        d.text((x(q) + 3, 14), k, fill=(255, 190, 80))
    j = 0
    for i, e in enumerate(efeitos):
        y = 38 + 18 * i
        j += e['inicio'] is not None
        d.text((4, y), folhas.limpo(f"{f'e{j}' if e['inicio'] is not None else 'nao aparece'}: {e['efeito'][-28:]} ({e['fonte']})"), fill='white')
        if e['inicio'] is not None:
            for a, f in e['aceso']:
                a, f = max(ini, a), min(fim, f)
                if a > f:                                                  # trecho fora da janela cortada
                    continue
                d.rectangle((x(a), y + 3, x(f) + 2, y + 10), fill=(60, 140, 220) if e['fim'] is not None else (120, 90, 190))
            if dentro(e['pico']):
                d.rectangle((x(e['pico']) - 1, y, x(e['pico']) + 1, y + 13), fill='white')
    return im


def _eventos(variantes):
    """Compara inclusive a multiplicidade, o pai e o relógio de cada variante."""
    return Counter((x['clipe'], round(1 / (x['tick'] or (1/30)), 4), *e)
                   for x in variantes for e in x['eventos'])


def analisar(proj, clipe, *, mais=(), saida=None, original=False, queda=True):
    """-> dict pronto para JSON: ok, situacao, pendencias, imagem, cliente e as medidas. `queda=False`: só o contraste com os efeitos, nas poses de pico e no quadro final; o corpo não é medido. `mais`: como em `./f cena`, efeito@quadro:osso[:rapidez[:altura[:frente]]]."""
    r = dict(ok=False, situacao='inconclusivo', clipe=clipe, original=bool(original), queda=bool(queda), pendencias=[], avisos=[], imagem='', imagens=[], cliente=[], relogio={}, camera={}, corpo={}, efeitos=[], contraste=[],
             parametros=dict(visto=VISTO, resto=RESTO, minimo=MINIMO, recorte_dL=RECORTE, toque_pct=TOQUE, assenta_pct=ASSENTA, parada_pct_s=PARADA, ruido_pct=RUIDO, segura_ms=SEGURA, igual_dL=IGUAL, resposta_ms=RESPOSTA, px_rosto=PX_ROSTO, teto_quadros=TETO, sobra_s=SOBRA, px_medida=MEDE, fundos_L=FUNDOS),
             estimativas=[*(['contato, compressão e recuperação saem da malha e da bacia no .anm, sem chão nem deslocamento do jogo'] if queda else []),
                          f'começo e fim do efeito = {RESTO:.0%} da leitura do próprio pico, cada efeito medido sozinho na cena, no chão da prévia'],
             simulacoes=['partículas da prévia: sem bloom, luz do mapa, névoa nem colisão com o terreno; sorteio fixo', 'luz do corpo aproximada; chão liso na claridade dos mapas'])
    falta, avisa, cliente = r['pendencias'], r['avisos'], r['cliente']
    cliente.append('ver a queda no jogo: instante do toque, deslocamento, interrupções, bloom e material' if queda else 'ver o contraste no jogo: bloom, luz do mapa e material')
    try:
        P, v = Palco(proj, clipe, original), Previa(proj, original)
    except (SystemExit, FileNotFoundError, KeyError, ValueError, StopIteration) as x:
        falta.append(f'a cena não pôde ser lida: {type(x).__name__}: {x}')
        return r
    n, fps = len(P.W), P.fps
    ms = lambda q: None if q is None else round(q / fps * 1000, 1)

    # relógio e variantes
    nomes = {}
    V = eventos_de_efeito(proj, P.rel, original=original)
    with contextlib.suppress(OSError, SystemExit):                     # dicionário não baixado: fica o hash
        from .inspecao import nomes_bin
        nomes = nomes_bin(*{x['clipe'] for x in V})
    nome = lambda k: nomes.get(k, f'{k:08x}')
    base = V if original else eventos_de_efeito(proj, P.rel, original=True)
    riot = {e[:3] for x in base for e in x['eventos']}
    antes, agora = _eventos(base), _eventos(V)
    def listar(contador):
        return [dict(variante=nome(k), fps=hz, chave=h, osso=osso, quadro=q, fim=fim, herdado=pai)
                for k,hz,h,osso,q,fim,pai in contador.elements()]
    r['eventos'] = dict(originais=listar(antes), atuais=listar(agora), ausentes=listar(antes - agora))
    for e in r['eventos']['ausentes']:
        falta.append(f"{e['variante']}: evento original ausente ou alterado em q{e['quadro']:g}, chave {e['chave']}, osso {e['osso']}")
    ritmos = sorted({round(1 / x['tick'], 2) if x['tick'] else 30. for x in V})
    r['relogio'] = dict(fps=fps, quadros=n, resolucao_ms=round(1000 / fps, 1), fonte='mTickDuration do grafo' if any(x['tick'] and round(1 / x['tick'], 2) == fps for x in V) else 'padrão de 30, o grafo não diz',
                        variantes=[dict(clipe=nome(x['clipe']), fps=round(1 / x['tick'], 2) if x['tick'] else 30., eventos_de_efeito=len(x['eventos'])) for x in V])
    if len(ritmos) > 1:
        falta.append(f'variantes do grafo tocam este .anm em ritmos diferentes ({", ".join(f"{x:g}" for x in ritmos)}). Medido só a {fps:g}')
    if not V:
        avisa.append('nenhum clipe do grafo toca este .anm: ritmo e eventos são suposição')

    # corpo: sem pedido de queda, nada é medido nem suposto
    i = anatomia.partes_com_reserva(P.m.E).get('quadril')
    c = anatomia.partes_com_reserva(P.m.E).get('cabeca')
    alt = float(P.m.E.bind[c, 2, 3]) if c is not None else 0.
    if not queda:
        m, med, f = {}, {}, []
    elif i is None or alt <= 0:
        m, med, f = {}, {}, ['queda sem medida: esqueleto sem bacia ou cabeça reconhecida']
    else:
        partes = {k: np.where(z > 900, np.nan, z / alt) for k, z in chao.medir(P.m, P.clipe).items()}     # cm / m = % da altura; peça escondida vem como 1000
        pes = partes.get('pé')
        m, med, f = marcos(P.W[:, i, 2, 3] / alt * 100, pes if pes is not None and np.isfinite(pes).any() else None, fps)
        if volta := med.get('retorno'):
            if volta['estado'] == 'estabilizada' and volta['estabilidade_local']['duracao_ms'] < SEGURA:
                avisa.append(f"a bacia só fica parada nos últimos {volta['estabilidade_local']['duracao_ms']:.0f} ms do clipe: confira se é repouso ou pausa antes da emenda")
            parada = _bacia_parada(proj, P, i, alt, original)
            volta['altura_idle1_pct'], volta['residual_para_idle1_pct'] = (None, None) if parada is None else (round(parada, 2), round(parada - volta['altura_final_pct'], 2))
            if parada is not None and volta['estado'] == 'estabilizada' and abs(volta['residual_para_idle1_pct']) > TOQUE:
                avisa.append(f"a bacia para no clipe a {volta['residual_para_idle1_pct']:+.1f}% da altura do idle1: estável, mas o resto da volta fica para a emenda")
        med['primeiro_toque_por_parte'] = {k: int(q[0]) if len(q := np.flatnonzero(z <= TOQUE)) else None for k, z in partes.items()}
    falta += f
    r['corpo'] = dict(marcos={k: dict(quadro=q, ms=ms(q)) for k, q in m.items()}, **med)

    # efeitos: cada um sozinho na cena, na mesma câmera
    toca, fora = disparos(proj, P, v, mais, original=original)
    falta += fora
    if not toca:
        falta.append('nenhum efeito para medir: nem o grafo nem `mais` disparam um. Se quem solta é o código do jogo, informe em `mais`')
    larg, centro = _camera(P, toca, v, n - 1)
    r['camera'] = dict(largura=round(larg, 1), centro=[round(x, 1) for x in centro], fixa=True)
    guarda = {}

    def corpo(q, px, fundo=CHAO, chave=''):
        k = min(max(int(q), 0), n - 1), px, chave
        if k not in guarda:
            if len(guarda) >= 96:                                    # cada quadro da prancha ocupa cerca de 1 MB
                guarda.clear()
            guarda[k] = *P.desenhar(q, px, larg, centro, fundo=fundo), P.pele
        img, v.fundura, P.pele = guarda[k]
        return img

    def cena(q, px, quais, *fundo):
        img = corpo(q, px, *fundo).copy()
        for x in quais:
            soltar(P, v, x, q, img, px, larg, centro)
        return img

    for x in toca:
        laco, q0, ate = _vida(v, x, n, fps)
        D = [np.abs(cena(q, MEDE, [x]) - corpo(q, MEDE)).max(-1) for q in range(q0, ate + 1)]
        F = np.array([np.where(d > VISTO, d, 0).sum() for d in D]) / MEDE ** 2 * 100
        e = dict(efeito=x['efeito'], fonte=x['fonte'] if x['fonte'] in ('manual', 'sempre') else 'grafo_original' if original or (x['chave'], fm.H(x['osso']), x['quadro']) in riot else 'grafo_da_skin',
                 sistema_no_original=x['efeito'] in v.O, ancora=x['osso'], disparo=dict(quadro=x['quadro'], ms=ms(x['quadro'])), laco=laco, inicio=None, pico=None, fim=None, leitura=round(float(F.max()), 3))
        r['efeitos'].append(e)
        if x['quadro'] > n - 1:
            falta.append(f"{x['efeito']}: disparo no quadro {x['quadro']:g}, depois do fim do clipe ({n - 1})")
        if x['fonte'] == 'manual':
            cliente.append(f"{x['efeito']}: disparo posto à mão no quadro {x['quadro']:g}. Confirmar no jogo quem o solta e quando")
            if len(x['candidatos']) > 1:
                falta.append(f"{x['efeito']}: o nome pedido serve para {len(x['candidatos'])} efeitos ({', '.join(x['candidatos'][:4])}). Escreva o nome inteiro")
            if g := [y for y in toca if y['fonte'] == 'grafo' and y['efeito'] == x['efeito']]:
                falta.append(f"{x['efeito']}: pedido à mão no quadro {x['quadro']:g}, mas o grafo já o solta no {', '.join(format(y['quadro'], 'g') for y in g)}. Aparece duas vezes; escolha um relógio")
        elif x['fonte'] == 'grafo':
            e['variantes'] = [dict(clipe=nome(k), herdado_do_pai=h) for k, h in x['variantes'].items()]
            e['fora_das_variantes'] = [nome(y['clipe']) for y in V if y['clipe'] not in x['variantes']]
            if e['fora_das_variantes']:
                cliente.append(f"{x['efeito']}: só {len(x['variantes'])} de {len(V)} variantes do clipe o soltam. Conferir qual delas o jogo toca")
            if x['fim_marcado'] is not None and x['fim_marcado'] >= 0:
                e['fim_marcado'] = float(x['fim_marcado'])
                cliente.append(f"{x['efeito']}: o evento marca fim no quadro {x['fim_marcado']:g}, que a prévia não corta")
        camadas = sorted({b for a, b in v.fora if a == x['efeito'] and b})
        if camadas:
            e['camadas_fora'] = camadas
            avisa.append(f"{x['efeito']}: {len(camadas)} camadas sem textura ou malha lida ficaram fora da prévia")
        if any(v._classe(y) in RASTRO for y in _emissores(v, x['efeito'])):
            e['rastro'] = 'segue o osso do clipe; no jogo segue também o deslocamento'
        if F.max() < MINIMO:                                            # o que está sempre ligado não é deste clipe: o golpe pode escondê-lo sem defeito
            (avisa if x['fonte'] == 'sempre' else falta).append(f"{x['efeito']}: não aparece na cena (leitura {F.max():.3f}). Pode estar tapado, fora do quadro, sem textura lida ou apagado")
            continue
        e['inicio'], e['pico'], e['fim'], e['aceso'] = envelope(F, q0, laco)
        e['ms'] = dict(inicio=ms(e['inicio']), pico=ms(e['pico']), fim=ms(e['fim']))
        if 'contato' in m:
            e['contra_contato_ms'] = {k: ms(e[k] - m['contato']) if e[k] is not None else None for k in ('inicio', 'pico', 'fim')}
        borda = np.zeros((MEDE, MEDE), bool)
        borda[[0, -1]] = borda[:, [0, -1]] = True
        if any((d[borda] > VISTO).any() for d in D):
            e['cortado'] = True
            avisa.append(f"{x['efeito']}: passa da borda da câmera fixa; a leitura é só do que cabe")
        if laco:
            if x['fonte'] != 'sempre':                                    # o que a ficha da skin deixa ligado não tem fim a medir
                cliente.append(f"{x['efeito']}: laço sem fim próprio. Quem o apaga é o jogo")
                (falta if queda else avisa).append(f"{x['efeito']}: laço, fim não medido. A prévia não sabe quando o jogo o apaga")
        elif e['fim'] is None:
            falta.append(f"{x['efeito']}: ainda aparece {(ate - q0) / fps:.1f} s depois do disparo. Fim não medido")

    # sequência
    vistos = [e for e in r['efeitos'] if e['inicio'] is not None]
    if 'contato' in m and vistos:
        r['impactos_no_contato'] = [e['efeito'] for e in vistos if not e['laco']
                                    and any(a <= m['contato'] <= b for a,b in e['aceso'])]
        dele = [e for e in vistos if not e['laco']]
        r['sincronia'] = dict(contato=m['contato'], janela_ms=RESPOSTA, resolucao_ms=round(1000 / fps, 1), respondem=[e['efeito'] for e in dele if e['efeito'] in r['impactos_no_contato']
                              and any(abs(e['contra_contato_ms'][k]) <= RESPOSTA for k in ('inicio', 'pico'))])
        if not r['impactos_no_contato']:
            perto = min((e['contra_contato_ms']['inicio'] for e in dele), key=abs, default=None)
            falta.append(f"nenhum efeito de impacto aceso no contato estimado em q{m['contato']}" + ('' if perto is None else f'; o mais próximo começa {abs(perto):g} ms {"depois" if perto > 0 else "antes"}'))
        elif not r['sincronia']['respondem']:
            falta.append(f"há efeito aceso no contato (q{m['contato']}), mas nenhum começa nem tem o pico a até {RESPOSTA:g} ms dele: "
                         + ', '.join(f"{e['efeito']} começa {e['contra_contato_ms']['inicio']:+g} ms, pico {e['contra_contato_ms']['pico']:+g} ms" for e in dele if e['efeito'] in r['impactos_no_contato']))
    if m:
        ini = max(0, min([*m.values(), med['pico_da_queda'], *(e['inicio'] for e in vistos)]) - round(.2 * fps))
        fim = max([*m.values(), *(e['fim'] if e['fim'] is not None else e['pico'] for e in vistos)]) + 2
    elif vistos and not queda:
        ini = max(0, min(e['inicio'] for e in vistos) - round(.2 * fps))
        fim = max(e['fim'] if e['fim'] is not None else e['pico'] for e in vistos) + 2
    else:
        ini, fim = 0, max([n - 1, *(e['fim'] if e['fim'] is not None else e['pico'] for e in vistos)])
    ultimo = ini + TETO - 1
    if queda and 'recuperacao' not in m:                                   # a volta não terminou: mostra o clipe até o fim, mesmo além do teto
        fim, ultimo = max(fim, n - 1), max(ultimo, n - 1)
    if fim > ultimo:
        (falta if queda else avisa).append(f'sequência cortada: vai do {ini} ao {ultimo} e precisava chegar ao {fim}')
        fim = ultimo
    r['sequencia'] = dict(de=ini, ate=fim, passo=1, mostra_fim_do_clipe=ini <= n - 1 <= fim)
    if fim >= n:
        r['estimativas'].append(f'depois do quadro {n - 1} o corpo fica parado na última pose; no jogo já entrou o clipe seguinte')
    marca = {}
    for k, q in m.items():
        marca.setdefault(q, []).append(k)
    volta = r['corpo'].get('retorno')
    marca.setdefault(n - 1, []).append('fim do clipe' + (f" {volta['estado']} {volta['subiu_pct']:+.1f}%" if volta else ''))
    for j, e in enumerate(vistos, 1):
        for k in ('inicio', 'pico', 'fim'):
            if e[k] is not None:
                marca.setdefault(e[k], []).append(f'{k} e{j}')
    quadros = [_bloco(cena(q, PX, toca), (f'q{q}  {ms(q):.0f} ms' + ('  (depois do clipe)' if q >= n else ''), ', '.join(marca.get(q, []))), q in marca) for q in range(ini, fim + 1)]
    linhas = [_linha_do_tempo(m, r['efeitos'], ini, fim, n, fps)] + [folhas.tira(x) for x in folhas.fatias(quadros, POR_LINHA)]

    # contraste: textura, corpo no chão e efeito medidos cada um por si
    poses = {}
    for k, q in [*m.items(), *((f'pico e{j}', e['pico']) for j, e in enumerate(vistos, 1))]:
        poses.setdefault(q, []).append(k)
    if not queda or 'recuperacao' not in m and poses:                                    # sem pose assentada, vale a última que o clipe tem
        poses.setdefault(n - 1, []).append('ultimo quadro')
    r['textura'] = {}
    prancha = {f: [] for f in FUNDOS}
    for q, k in sorted(poses.items()):
        r['textura'][str(q)] = _textura(P, min(q, n - 1))
        aceso, sem_borda, sem_efeito = any(a <= q <= b for e in vistos for a, b in e['aceso']), [], []
        for f, L in FUNDOS.items():
            sem = corpo(q, PX, _tom(L), f)
            mascara, com = v.fundura > -1e8, cena(q, PX, toca, _tom(L), f)
            x = dict(quadro=q, pose=k, fundo=f, **contraste(sem, com, mascara))
            r['contraste'].append(x)
            a, b = x['corpo_sem_efeito'], x['corpo_com_efeito']
            prancha[f] += [_bloco(sem, (f'q{q} {", ".join(k)}', f'{f} sem efeito dL {a["dL"] if a else "?"}')), _bloco(com, (f'q{q}', f'{f} com efeito dL {b["dL"] if b else "?"}'))]
            if any(y is None or y['dL'] < IGUAL for y in (a, b)):
                sem_borda.append(f)
            if aceso and not x['efeito']:
                sem_efeito.append(f)
            if a and b and b['dL'] < RECORTE <= a['dL']:
                avisa.append(f'q{q} em {f}: com o efeito o contorno do corpo cai de {a["dL"]} para {b["dL"]} L*')
        if sem_borda:
            falta.append(f'q{q} ({", ".join(k)}): contorno do corpo sem contraste medível em {", ".join(sem_borda)}. Corpo escondido, fora do quadro ou da cor do chão')
        if sem_efeito:
            falta.append(f'q{q} ({", ".join(k)}): há efeito aceso, mas sem contraste medível em {", ".join(sem_efeito)}')
    # rosto: o corpo inteiro pode se ler e o rosto não
    if vistos:
        x = r['rosto'] = rosto(P, v, toca, range(max(n, fim + 1)))
        if x['motivo']:
            avisa.append('rosto não medido: ' + x['motivo'])
        q = np.array([y['quadro'] for y in x['quadros'] if y['com'] < RECORTE <= y['sem']], int)
        valor = {y['quadro']: y for y in x['quadros']}
        x['ilegivel'] = []
        for t in np.split(q, np.flatnonzero(np.diff(q) > 1) + 1) if len(q) else ():
            pior = min(t.tolist(), key=lambda k: valor[k]['com'])
            sem = corpo(pior, PX, _tom(FUNDOS['rift']), 'rift')
            c = contorno(cena(pior, PX, toca, _tom(FUNDOS['rift']), 'rift'), v.fundura > -1e8)
            x['ilegivel'].append(dict(de=int(t[0]), ate=int(t[-1]), duracao_ms=ms(len(t)), pior=valor[pior], corpo_dL=c and c['dL'], corpo_legivel=bool(c and c['dL'] >= RECORTE)))
            falta.append(f"rosto ilegível com o efeito por cima do q{t[0]} ao q{t[-1]} ({ms(len(t)):g} ms): no q{pior} o {x['modo']} cai de {valor[pior]['sem']} para {valor[pior]['com']} L*, {valor[pior]['cobre_pct']:g}% do rosto coberto"
                         + (f", e o corpo continua legível ({c['dL']} L*)" if c and c['dL'] >= RECORTE else ''))
        if x['quadros'] and not len(q) and (fraco := [y['quadro'] for y in x['quadros'] if y['sem'] < RECORTE]):
            avisa.append(f'rosto com menos de {RECORTE:g} L* de {x["modo"]} já sem efeito em {len(fraco)} quadros, a partir do q{fraco[0]}')
    r['material'] = _materiais(proj, original)
    if not r['contraste']:
        falta.append('contraste não medido: sem marco do corpo nem efeito visível para escolher as poses')
    elif not any(x['efeito'] for x in r['contraste']):
        falta.append('contraste do efeito não medido: nenhum aparece nas poses escolhidas')
    for grupo in zip(*(folhas.fatias(x, POR_LINHA) for x in prancha.values())):
        linhas.append(folhas.pilha([folhas.tira(x) for x in grupo]))
    destino = saida or proj.trabalho / 'previas' / f"cena_validacao_{clipe.replace('/', '_')}{'_original' if original else ''}.png"
    with contextlib.redirect_stdout(sys.stderr):                       # quem chama pode estar imprimindo o JSON
        r['imagens'] = [str(x) for x in folhas.gravar(destino, linhas)]
    r['imagem'] = r['imagens'][0]
    r['ok'] = not falta
    r['situacao'] = 'medido' if r['ok'] else 'inconclusivo'
    return r


# ------------------------------------------------------------------ captura controlada
# A mesma cena em quatro passes, pelo código que a Forja já usa para desenhar: `Palco.desenhar` e `soltar`. Aqui só mudam fundo, câmera, sorteio e o que está ligado, sempre um por vez.
PASSES = ('fundo', 'corpo', 'efeito', 'composicao')
CHAOS = dict(escuro=8.6, claro=49.2)                                   # L*: P5 do chão do Rift e P95 do de ARAM, medidos nas texturas dos mapas (base/dados/cor_padroes.json)
TELA = 75 / 185                                                        # pixels por unidade do jogo em 1080p, no zoom de jogo: o mesmo tamanho de `percepcao`
LONGE = 1e6, 0., 0.                                                    # corpo fora do quadro: sobra o chão que a prévia desenha
DEGRAU = 1 / 64                                                        # diferença entre as bases lisas de `mistura`
SALTO = 1_000_003                                                      # separa os sorteios: maior que qualquer índice de emissor
REGIAO_MIN = 12                                                        # pixels: região menor que isto não dá fração que preste
NOTAVEL = 1.5 / 255                                                    # diferença de cor que já não é arredondamento de tela
SOMA, COBRE, TIRA = 'soma', 'cobre', 'subtrai'
LIMITES_DA_CAPTURA = [
    'RGB: valores de tela em sRGB, de 0 a 1, cortados a cada partícula. Não é radiância: energia acima do branco se perde, e nenhuma medida daqui a recupera',
    'exposição: ganho em luz linear sobre a imagem já cortada, igual nos quatro passes. Compara leitura em tela mais clara ou escura, não é a exposição do jogo',
    'iluminação: o corpo clareia só pela inclinação para a câmera. O efeito não ilumina corpo nem chão, e não há luz do mapa, sombra, névoa nem bloom',
    'mistura: soma, alfa e subtração direto em sRGB, na ordem do campo `pass`. O modo do arquivo que a prévia não conhece vira soma',
    'oclusão: só o corpo tapa o efeito, com folga de 6 unidades. Partícula não tapa partícula pela distância, e chão, parede e tropa não cortam nada',
    'relógio: a pose do corpo anda em quadros inteiros e o osso que solta o efeito é interpolado. Fora do quadro inteiro o corpo atrasa ou adianta até meio quadro',
    'material: brilho, reflexo e camadas do shader do corpo não são desenhados']


@contextlib.contextmanager
def girar(graus):
    """A câmera dá a volta no personagem, como quando ele olha para outro lado no jogo. Vale para tudo o que a prévia desenhar enquanto durar, só neste processo."""
    global OLHO
    antes, a = OLHO, np.radians(graus)
    pv.OLHO = OLHO = antes @ np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    try:
        yield
    finally:
        pv.OLHO = OLHO = antes


def camadas(v, toca):
    """Cada emissor ligado que estes disparos soltam, na ordem do arquivo: [dict(camada='Sistema/2:emissor', sistema, emissor, mistura, passe)]. `camada` é o nome que `desligadas` aceita."""
    r = []
    sistemas = [x['efeito'] for x in toca]
    for s in dict.fromkeys(n for s in sistemas for n in (s, *(f for e in v.S[s] for f in v._filhos(e)))):
        for k, e in enumerate(v.S[s]):
            if not fm.valor(e, 'disabled'):
                nome, modo = fm.valor(e, 'emitterName') or '', fm.valor(e, 'blendMode')
                r.append(dict(camada=f'{s}/{k}:{nome}', sistema=s, emissor=nome, passe=fm.valor(e, 'pass') or 0,
                              mistura='distorce' if fm.campo(e, 'distortionDefinition') is not None else COBRE if modo in (1, 3) else TIRA if modo == 5 else SOMA))
    return r


@contextlib.contextmanager
def controlar(v, semente=0, desligadas=()):
    """Sorteio e camadas da prévia `v`, só enquanto durar. semente 0 é o sorteio de sempre da Forja; cada outra troca o de todos os emissores.
    desligadas: 'Sistema', 'Sistema/emissor' ou 'Sistema/2:emissor'. A camada some com os efeitos que ela solta, e as outras guardam o próprio sorteio."""
    pedidas, achadas, fora = {x.lower() for x in desligadas}, set(), set()
    for s, L in v.S.items():
        for k, e in enumerate(L):
            nome = fm.valor(e, 'emitterName') or ''
            if casou := pedidas & {s.lower(), f'{s}/{nome}'.lower(), f'{s}/{k}:{nome}'.lower()}:
                achadas |= casou
                fora.add(id(e))
    if pedidas - achadas:
        raise ValueError(f'camada não encontrada: {", ".join(sorted(pedidas - achadas))}. `camadas` lista as que existem')
    antes = {k: v.__dict__[k] for k in ('particulas', '_filhos') if k in v.__dict__}
    nasce, filhos = v.particulas, v._filhos
    v.particulas = lambda k, e, t: iter(()) if id(e) in fora else nasce(k + SALTO * semente, e, t)
    v._filhos = lambda e: iter(()) if id(e) in fora else filhos(e)
    try:
        yield
    finally:
        del v.particulas, v._filhos
        v.__dict__.update(antes)


def _regioes_na_tela(P, fundura, px, larg, centro):
    """Máscaras do corpo que `P.desenhar` acabou de pintar, pelo osso que manda em cada face. -> ({nome: pixels}, a profundidade refeita é a mesma?). Sem pesos à mão, só o corpo inteiro."""
    from .deformacoes.superficie import _regioes as regioes_do_corpo    # só aqui: `analisar`, que o portão usa, não depende dela
    r, (V, F, _), dom = dict(corpo=fundura > -1e8), P.pele, getattr(P.m, 'dom', None)
    if dom is None or not len(F):
        return r, None
    T = (V - centro) @ OLHO.T
    F = F[np.argsort(T[F][:, :, 2].mean(1))]                           # a ordem de `P.desenhar`: a última face pintada é a que se vê
    ca = lambda a, t='<f4': np.ascontiguousarray(a, t).tobytes()
    A, dono = nu.rasterizar(ca(np.c_[T[:, 0] / larg + .5, .5 - T[:, 1] / larg]), ca(F, '<i4'), ca(T[:, 2:]), 1, px, 0.)
    A, dono = np.frombuffer(A, '<f4').reshape(px, px), np.frombuffer(dono, '<i4').reshape(px, px)
    tipos, cod = np.unique([nome if lado == 'centro' else f'{nome}_{lado}' for nome, lado in regioes_do_corpo(P.m.E)[0]], return_inverse=True)
    c = cod[dom[F]]
    c = np.where(c[:, 1] == c[:, 2], c[:, 1], c[:, 0])                 # dois cantos iguais decidem a face
    for k in np.unique(c):
        r[str(tipos[k])] = (dono >= 0) & (c[dono] == k)
    if pele := _pele_do_rosto(P.m):
        r['rosto'] = (dono >= 0) & pele[1][F].all(1)[dono]
    return r, bool(np.array_equal(np.where(dono >= 0, A, np.float32(-1e9)), np.asarray(fundura, 'f4')))


def _base(fundo, px):
    """Uma cor lisa, ou duas em manchas grandes que não mudam com a resolução nem com a semente. A prévia ainda põe o ruído dela por cima."""
    c = np.asarray(fundo, float)
    if c.shape == (3,):
        return c
    Y = grade(px, px)
    return c[0] + (c[1] - c[0]) * np.clip((ruido(np.stack([*Y, 0 * Y[0]], -1), 6, 3, 17) - .5) / .08 + .5, 0, 1)[..., None]


def fundos_de_prova(corpo=None, composicao=None):
    """{nome: cor ou par de cores}: escuro e claro e, com um quadro do efeito, o concorrente: manchas da cor com que ele aparece sobre o chão do Rift. É prova dura de leitura, não um lugar do mapa."""
    r = {k: tuple(_tom(L)) for k, L in CHAOS.items()}
    if corpo is not None and (m := np.abs(composicao - corpo).max(-1) > VISTO).any():
        r['concorrente'] = tuple(_tom(FUNDOS['rift'])), tuple(np.median(composicao[m], 0))
    return r


def expor(img, ev):
    return img if not ev else np.clip(cor.srgb(cor.linear(img) * 2. ** ev), 0, 1)


def _aparece(no_preto, no_branco):
    return (no_preto.max(-1) > VISTO) | ((1 - no_branco).max(-1) > VISTO)


def mistura(pinta, px):
    """O efeito como conta sobre o que está atrás: saída = T x base + E. pinta(base) desenha sobre uma base lisa. -> (E, T, onde ele aparece no preto ou no branco). E e T por canal, nan onde nenhuma base escapa do corte em 0 e 1.
    T = 1 é soma pura, T < 1 cobre, E < 0 subtrai. Vale por pixel; a distorção, que troca pixels de lugar, não cabe aqui e aparece no resíduo."""
    p, e, h, w = (pinta(np.full((px, px, 3), x)) for x in (0., DEGRAU, 1 - DEGRAU, 1.))
    baixo, alto = (e - p) / DEGRAU, (w - h) / DEGRAU
    quais = [(p == 0) & (e == DEGRAU) & (h == 1 - DEGRAU) & (w == 1), p >= 1, w <= 0, (p > 0) & (e < 1), (w < 1) & (h > 0)]
    return np.select(quais, [0., 1., 0., p, w - alto], np.nan), np.select(quais, [1., 0., 0., baixo, alto], np.nan), _aparece(p, w)


def _relogio(P, toca, q):
    pose, ms = int(np.clip(round(q), 0, len(P.W) - 1)), 1000 / P.fps
    return dict(quadro=q, ms=round(q * ms, 2), fps=P.fps, quadro_da_pose=pose, pose_adiantada_ms=round((pose - q) * ms, 2), depois_do_clipe=q > len(P.W) - 1,
                desde_o_disparo_ms={f"{x['efeito']}@{x['quadro']:g}:{x['osso']}": round((q - x['quadro']) * ms, 2) for x in toca})


def _capturar_quadro(P, v, toca, q, camera, px, fundos, sementes, evs, desligadas, contas):
    larg, centro = float(camera['larg']), camera['centro']
    centro = np.array(centro(q) if callable(centro) else centro, float)
    antes, r, chao, corpo, Z = v.fundura, [], {}, {}, []
    with girar(camera.get('rumo', 0)):
        for f, c in fundos.items():
            c = _base(c, px)
            chao[f] = P.desenhar(q, px, larg, centro, onde=LONGE, fundo=c)[0]
            corpo[f], z = P.desenhar(q, px, larg, centro, fundo=c)      # por último: `P.pele` fica com o corpo no lugar
            Z.append(z)
        M, exata = _regioes_na_tela(P, Z[0], px, larg, centro)
        for s in sementes:
            with controlar(v, s, desligadas):
                def pinta(img, tapa=True):
                    v.fundura = Z[0] if tapa else None
                    for x in toca:
                        soltar(P, v, x, q, img, px, larg, centro)
                    return img
                lisa = lambda x, tapa=True: pinta(np.full((px, px, 3), float(x)), tapa)
                efeito, conta, visto = lisa(0), None, None
                if contas:
                    E, T, com = mistura(pinta, px)
                    conta, visto = dict(E=E, T=T), dict(com_corpo=com, sem_corpo=_aparece(lisa(0, False), lisa(1, False)))
                junto = {f: pinta(b.copy()) for f, b in corpo.items()}
            for f in fundos:
                imagens = dict(zip(PASSES, (chao[f], corpo[f], efeito, junto[f])))
                resto = None if conta is None else np.abs(np.clip(conta['T'] * corpo[f] + conta['E'], 0, 1) - junto[f]).max(-1)
                for ev in evs:
                    r.append(dict(chave=(camera['nome'], px, float(q), f, float(ev), s), relogio=_relogio(P, toca, q), passes={k: expor(x, ev) for k, x in imagens.items()}, mascaras=M, visto=visto, mistura=conta, residuo=resto,
                                  condicao=dict(camera=camera['nome'], rumo=camera.get('rumo', 0), largura=larg, centro=centro.tolist(), px=px, quadro=float(q), fundo=f, ev=float(ev), semente=s, desligadas=list(desligadas)),
                                  confere=dict(profundidade_igual_nos_fundos=all(np.array_equal(Z[0], z) for z in Z), mascara_refaz_o_corpo=exata)))
    v.fundura = antes
    return r


def capturar(P, v, toca, quadros, cameras, fundos, *, px=(240,), sementes=(0,), evs=(0.,), desligadas=(), contas=True):
    """Gera uma captura por condição, com os quatro passes no mesmo quadro, pose, câmera, profundidade e sorteio. Serve a qualquer `Palco` e `Previa`, de projeto ou de WAD.

    toca: os disparos, como em `disparos`. quadros: do clipe, inteiros ou não. cameras: [dict(nome, larg, centro, rumo)], centro fixo ou função do quadro. fundos: {nome: cor ou par}.
    Passe `efeito`: o que o efeito põe sobre preto, já tapado pelo corpo. Efeito escuro quase não aparece nele; para esse, `mistura` (E e T por canal) diz quanto do fundo sobra.
    `mascaras`: pixels do corpo, do rosto e de cada região. `visto`: onde o efeito aparece, com e sem o corpo na frente. `residuo`: o que a conta T x corpo + E não explica (distorção ou corte entre partículas). `contas=False` deixa `visto`, `mistura` e `residuo` em None e gasta um terço: serve para sequência longa.
    A chave (câmera, px, quadro, fundo, ev, semente) emparelha duas versões. Mesma semente é o mesmo sorteio se os emissores têm a mesma ordem nas duas: confira com `camadas`."""
    for camera in cameras:
        for n in px:
            for q in quadros:
                yield from _capturar_quadro(P, v, toca, q, camera, n, fundos, sementes, evs, desligadas, contas)


def medir_passes(c):
    """As medidas básicas de uma captura -> dict de números, None onde não há o que medir. É também o contrato de quem mede de fora: recebe a captura inteira e devolve dict."""
    corpo, junto, M = c['passes']['corpo'], c['passes']['composicao'], c['mascaras']
    muda = np.abs(junto - corpo).max(-1) > VISTO
    pct = lambda m, de: round(100 * float(m[de].mean()), 2) if de.any() else None
    r = dict(area_pct=round(100 * float(muda.mean()), 3), **contraste(corpo, junto, M['corpo']), estoura_pct=pct((junto >= 1).any(-1), muda), some_no_preto_pct=pct((junto <= 0).all(-1), muda))
    r['regioes'] = {}
    for nome, m in M.items():
        if m.sum() >= REGIAO_MIN:
            d = cor.ciede2000(cor.lab(junto[m]), cor.lab(corpo[m]))
            r['regioes'][nome] = dict(px=int(m.sum()), cobre_pct=pct(muda, m), dE_mediano=round(float(np.median(d)), 2), dE_p90=round(float(np.percentile(d, 90)), 2))
    if c['mistura'] is not None:
        com, sem = (int(c['visto'][k].sum()) for k in ('com_corpo', 'sem_corpo'))
        r['tapado_pelo_corpo_pct'] = round(100 * max(0., 1 - com / sem), 2) if sem else None
        E, T = (c['mistura'][k] for k in 'ET')
        onde = c['visto']['com_corpo']
        mede = lambda x: round(float(np.median(x)), 4) if len(x := x[np.isfinite(x)]) else None
        r['mistura'] = dict(fundo_que_sobra=mede(T[onde]), posto=mede(E[onde]), sem_conta_pct=pct(~np.isfinite(T).all(-1), onde), fora_da_conta_pct=pct(~(c['residuo'] <= NOTAVEL), muda))
    return r


def _folhas_do(x, nome=''):
    if isinstance(x, dict):
        return {k: z for n, y in x.items() for k, z in _folhas_do(y, f'{nome}.{n}' if nome else str(n)).items()}
    return {nome: float(x)} if isinstance(x, (int, float, np.number)) and not isinstance(x, bool) else {}


def dispersao(L):
    """[medidas de uma semente] -> {medida: dict(n, media, desvio, min, max)}. `n` menor que o de sementes: nas outras não houve o que medir."""
    L = [_folhas_do(x) for x in L]
    r = {}
    for k in dict.fromkeys(k for x in L for k in x):
        y = np.array([x[k] for x in L if np.isfinite(x.get(k, np.nan))])
        if len(y):
            r[k] = dict(n=len(y), media=float(y.mean()), desvio=float(y.std(ddof=1)) if len(y) > 1 else None, min=float(y.min()), max=float(y.max()))
    return r


def parear(A, B):
    """B menos A, semente a semente, na mesma ordem. `mesmo_lado`: todas as sementes concordam no sentido da mudança. Com poucas sementes isso é indício, não prova."""
    A, B = ([_folhas_do(x) for x in y] for y in (A, B))
    D = dispersao([{k: b[k] - a[k] for k in a.keys() & b.keys()} for a, b in zip(A, B, strict=True)])
    return {k: D[k] | dict(mesmo_lado=D[k]['min'] > 0 or D[k]['max'] < 0) for k in sorted(D)}
