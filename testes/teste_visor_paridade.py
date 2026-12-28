"""Paridade do motor WASM do visor com o render que gera as imagens da cena, e resposta do modo `calor`.

  .venv/bin/python -B -m testes.teste_visor_paridade                                   # só a prova sintética, sem acervo
  FORJA_PARIDADE=1 .venv/bin/python -B -m testes.teste_visor_paridade --saida DIR      # também com o jogo instalado

FORJA_PARIDADE_CENAS='zed/0:Run,jax/0:Attack1' troca as cenas reais; FORJA_PARIDADE_VISTAS='lateral,jogo' as vistas; FORJA_WASM aponta outro .wasm.
`--cameras DIR` faz só a conferência das 15 câmeras (orientação, paridade de um quadro, enquadramento, quase repetidas) e grava a prancha.
Sem porta local disponível, chama `visor.cena` e `visor.modelo` direto.
Saída: 0 passou, 1 reprovou, 2 inconclusivo (falta motor, rota ou registro no catálogo). Nada da Riot fica em disco sem --saida.
Os limites abaixo são critério deste teste, não aprovação visual.
"""
import argparse
import base64
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
JS, NODE_JS = RAIZ / 'forja/visor_web/modelo.js', RAIZ / 'testes/visor_paridade.cjs'
WASM = Path(os.environ.get('FORJA_WASM') or RAIZ / 'forja/visor_web/modelo.wasm')
CENAS = os.environ.get('FORJA_PARIDADE_CENAS', 'zed/0:Run,jax/0:Attack1')
VISTAS = os.environ.get('FORJA_PARIDADE_VISTAS', 'lateral,jogo').split(',')
IOU_MIN, COR_MAX, BORDA_PX, VERTICE_M = .95, 14.0, 3, 1e-3      # silhueta, |ΔRGB| médio de 0 a 255, caixa da silhueta, vértice
FALHAS, INCONCLUSIVOS = [], []


def confere(ok, texto):
    print(('ok     ' if ok else 'FALHOU ') + texto, flush=True)
    if not ok:
        FALHAS.append(texto)
    return ok


def inconclusivo(texto):
    print('INCONCLUSIVO ' + texto, flush=True)
    INCONCLUSIVOS.append(texto)


def b64(a, tipo):
    return base64.b64encode(np.ascontiguousarray(a, tipo).tobytes()).decode()


def vetor(texto, tipo, *forma):
    return np.frombuffer(base64.b64decode(texto, validate=True), tipo).reshape(forma)


def abre(url):
    return np.asarray(Image.open(io.BytesIO(base64.b64decode(url.split(',', 1)[1]))).convert('RGBA'))


def motor(modelo, cena, pedidos, pasta, inspeciona=()):
    """Roda o motor no Node. pedidos = [(nome, i, px, modo[, fracao[, emReproducao]])] -> ({nome: RGBA}, dict do Node). Nome None só cronometra."""
    texturas = {}
    for k, url in enumerate(modelo['texturas']):
        a = abre(url)
        arq = pasta / f't{k}.rgba'
        arq.write_bytes(a.tobytes())
        texturas[url] = dict(w=a.shape[1], h=a.shape[0], arquivo=str(arq))
    L = [dict(i=i, px=px, modo=modo, fracao=r[0] if r else 0, emReproducao=len(r) > 1 and r[1], saida=n and str(pasta / f'{n}.rgba')) for n, i, px, modo, *r in pedidos]
    for x in L:
        if x['modo'] == 'calor' and inspeciona:
            x['inspeciona'] = list(inspeciona)
    trabalho = pasta / 'trabalho.json'
    trabalho.write_text(json.dumps(dict(modelo_js=str(JS), wasm=str(WASM), modelo=modelo, cena=cena, texturas=texturas, pedidos=L)))
    r = subprocess.run(['node', str(NODE_JS), str(trabalho)], capture_output=True, text=True, timeout=180)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:600] or f'node saiu com {r.returncode}')
    return {n: np.frombuffer(Path(p['saida']).read_bytes(), np.uint8).reshape(p['px'], p['px'], 4) for (n, *_), p in zip(pedidos, L) if n}, json.loads(r.stdout.strip().splitlines()[-1])


def iou(a, b):
    a, b = a[..., 3] > 127, b[..., 3] > 127
    return float((a & b).sum() / max((a | b).sum(), 1))


def media(a):
    return a[..., :3][a[..., 3] > 127].astype(float).mean(0)


def caixa(a):
    y, x = np.nonzero(a[..., 3] > 127)
    return np.array([x.min(), y.min(), x.max(), y.max()])


# ------------------------------------------------------------------ sintético: calor mede deformação, não giro
def sintetico(pasta):
    x, z = np.meshgrid(np.linspace(-1, 1, 9), np.linspace(-.3, .3, 4))
    P = np.c_[x.ravel(), np.zeros(x.size), z.ravel()]
    F = [t for j in range(3) for i in range(8) for a in [j * 9 + i] for t in ([a, a + 1, a + 10], [a, a + 10, a + 9])]
    F = np.array(F + [t[::-1] for t in F])                              # os dois lados: não depende do sentido do descarte
    peso = np.clip((P[:, 0] + .25) / .5, 0, 1)
    idx, w = np.zeros((len(P), 4)), np.zeros((len(P), 4))
    idx[:, 1], w[:, 0], w[:, 1] = 1, 1 - peso, peso
    I = np.eye(4)[:3]
    c, s = np.cos(.7), np.sin(.7)
    giro = np.array([[c, 0, -s, .1], [0, 1, 0, 0], [s, 0, c, .1]])
    estica = I.copy()
    estica[0, 3] = .6
    M = np.array([[I, I], [giro, giro], [I, estica]])
    vermelho = io.BytesIO()
    Image.new('RGBA', (4, 4), (180, 60, 60, 255)).save(vermelho, 'PNG')
    url = 'data:image/png;base64,' + base64.b64encode(vermelho.getvalue()).decode()
    modelo = dict(versao=1, id='sint/0', clipe='Teste', folha='Teste', total=3, quadros=[0, 1, 2], vertices=len(P), ossos=2,
                  posicoes=b64(P, '<f4'), uv=b64(np.c_[(P[:, 0] + 1) / 2, .5 - P[:, 2]], '<f4'), indices=b64(idx, '<u2'), pesos=b64(w, '<f4'), matrizes=b64(M, '<f4'),
                  texturas=[url], grupos=[dict(textura=0, faces=b64(F.ravel(), '<u4'))], visibilidade=[[0]] * 3, avisos=[])
    vazio = io.BytesIO()
    Image.new('RGBA', (440, 440)).save(vazio, 'WEBP')
    cena = dict(id='sint/0', clipe='Teste', toca='Teste', vista='lateral', total=3, fps=30, quadros=[0, 1, 2], imagens=['data:image/webp;base64,' + base64.b64encode(vazio.getvalue()).decode()] * 3,
                projecao=dict(tipo='ortografica', giro=0, inclinacao=0, px=440, matriz=[[.3, 0, 0, .45], [0, 0, -.3, .55]], desloca=[[0, 0]] * 3))
    pedidos = [(f'{m}{i}', i, 440, m) for m in ('textura', 'calor') for i in range(3)]
    im, info = motor(modelo, cena, pedidos, pasta, inspeciona=(.45, .55))
    for n, a in im.items():
        if not (a[..., 3] > 127).any():
            return confere(False, f'sintético: {n} saiu vazio')
    confere(iou(im['textura0'], im['textura1']) < .8, f'sintético: o giro rígido mexe a silhueta (IoU {iou(im["textura0"], im["textura1"]):.2f}), então as matrizes são aplicadas')
    d_giro, d_forma = (float(np.linalg.norm(media(im[f'calor{i}']) - media(im['calor0']))) for i in (1, 2))
    confere(d_giro < 6, f'sintético: calor não responde ao giro rígido (ΔRGB médio {d_giro:.1f})')
    confere(d_forma > 20 and d_forma > 4 * d_giro, f'sintético: calor responde à deformação (ΔRGB médio {d_forma:.1f})')
    A = info['achados']                                                 # o ponto do meio nos três quadros: repouso, giro, esticado
    if confere(len(A) == 3 and all(x and x['s1'] is not None for x in A), f'sintético: inspecionar acha a face do meio nos três quadros: {A}'):
        v = np.array([[x['s1'], x['s2']] for x in A])
        confere(np.abs(v[1] - v[0]).max() < .02 and np.abs(v[2] - v[0]).max() > .1, f'sintético: s1 e s2 iguais no giro e diferentes na deformação: {v.round(3).tolist()}')


# ------------------------------------------------------------------ sintético: área, forma, subquadro e reprodução
def plano(P, F, M):
    """(modelo, cena) de uma malha no plano x-z com um osso, vista de frente. M: (quadros, 3, 4)."""
    n, q = len(P), len(M)
    F = np.array(list(F) + [t[::-1] for t in F])                        # os dois lados: não depende do sentido do descarte
    idx, w = np.zeros((n, 4)), np.tile([1, 0, 0, 0], (n, 1))
    cor_, vazio = io.BytesIO(), io.BytesIO()
    Image.new('RGBA', (4, 4), (180, 60, 60, 255)).save(cor_, 'PNG')
    Image.new('RGBA', (440, 440)).save(vazio, 'WEBP')
    modelo = dict(versao=1, id='sint/0', clipe='Teste', folha='Teste', total=q, quadros=list(range(q)), vertices=n, ossos=1, posicoes=b64(P, '<f4'), uv=b64(P[:, [0, 2]] * .4 + .5, '<f4'),
                  indices=b64(idx, '<u2'), pesos=b64(w, '<f4'), matrizes=b64(np.array(M)[:, None], '<f4'), texturas=['data:image/png;base64,' + base64.b64encode(cor_.getvalue()).decode()],
                  grupos=[dict(textura=0, faces=b64(F.ravel(), '<u4'))], visibilidade=[[0]] * q, avisos=[])
    cena = dict(id='sint/0', clipe='Teste', toca='Teste', vista='lateral', total=q, fps=30, quadros=list(range(q)), imagens=['data:image/webp;base64,' + base64.b64encode(vazio.getvalue()).decode()] * q,
                projecao=dict(tipo='ortografica', giro=0, inclinacao=0, px=440, matriz=[[.3, 0, 0, .5], [0, 0, -.3, .5]], desloca=[[0, 0]] * q))
    return modelo, cena


def afim(sx=1., sz=1., giro=0., tx=0., tz=0.):
    c, s = np.cos(giro), np.sin(giro)
    return np.array([[c * sx, 0, -s * sz, tx], [0, 1, 0, 0], [s * sx, 0, c * sz, tz]])


def miolo(a):
    """Cor mediana dos pixels opacos: a chapa de uma face, sem a borda."""
    return np.median(a[..., :3][a[..., 3] == 255], axis=0)


def centro(a):
    y, x = np.nonzero(a[..., 3] > 127)
    return np.array([x.mean(), y.mean()])


def sintetico_modos(pasta):
    P = np.array([[-.6, 0, -.4], [.6, 0, -.4], [0, 0, .6]])
    poses = [afim(), afim(giro=.7, tx=.1, tz=.1), afim(1.25, .8), afim(1.25, 1.25)]         # repouso, giro, s1=1,25 s2=0,8 (área igual), ampliação igual nos dois eixos
    modelo, cena = plano(P, [[0, 1, 2]], poses)
    im, info = motor(modelo, cena, [(f'{m}{i}', i, 440, m) for m in ('calor', 'area', 'forma') for i in range(4)], pasta, inspeciona=(.5, .5))
    if not confere(all((a[..., 3] == 255).any() for a in im.values()), 'modos: calor, area e forma desenham a face'):
        return
    d = {m: [float(np.linalg.norm(miolo(im[f'{m}{i}']) - miolo(im[f'{m}0']))) for i in (1, 2, 3)] for m in ('calor', 'area', 'forma')}
    print('modos: distância de cor ao repouso [giro, 1,25 x 0,8, 1,25 x 1,25] ' + json.dumps({m: [round(x, 1) for x in v] for m, v in d.items()}))
    confere(all(v[0] < 4 for v in d.values()), 'modos: o giro rígido é neutro em calor, area e forma')
    confere(d['area'][1] < 4 and d['area'][2] > 30, "modos: 'area' é neutra em 1,25 x 0,8 (área conservada) e acusa a ampliação")
    confere(d['forma'][1] > 30 and d['forma'][2] < 4, "modos: 'forma' acusa anisotropia 1,5625 e ignora a ampliação igual")
    confere(d['calor'][1] > 30 and d['calor'][2] > 30, "modos: 'calor' acusa as duas deformações")
    A = info['achados']
    if confere(len(A) == 4 and all(x and x['s1'] is not None for x in A), f'modos: inspecionar acha a face nos quatro quadros: {A}'):
        v = np.array([[x['s1'], x['s2']] for x in A])
        confere(np.abs(v - [[1, 1], [1, 1], [1.25, .8], [1.25, 1.25]]).max() < 1e-4, f'modos: inspecionar mede s1 e s2: {v.round(5).tolist()}')
        confere(abs(v[2, 0] * v[2, 1] - 1) < 1e-4 and abs(v[2, 0] / v[2, 1] - 1.5625) < 1e-3, f'modos: área s1*s2 = {v[2, 0] * v[2, 1]:.5f} e anisotropia s1/s2 = {v[2, 0] / v[2, 1]:.5f}')


def sintetico_subquadro(pasta):
    P = np.array([[-.5, 0, -.4], [.5, 0, -.4], [0, 0, .5]])
    modelo, cena = plano(P, [[0, 1, 2]], [afim(tx=-.4), afim(tx=.4)])                      # 0,8 m entre as poses = 105,6 px
    fr = (0, .25, .5, .75)
    pedidos = [(f'f{k}', 0, 440, 'textura', f) for k, f in enumerate(fr)] + [('volta', 0, 440, 'textura'), ('fim', 1, 440, 'textura')] + [(f'r{k}', 0, 440, 'textura', f, True) for k, f in enumerate(fr)]
    im, _ = motor(modelo, cena, pedidos, pasta)
    a, b = centro(im['f0']), centro(im['fim'])
    for nome, rotulo in (('f', 'parado'), ('r', 'em reprodução')):
        erro = [float(np.abs(centro(im[f'{nome}{k}']) - (a + (b - a) * f)).max()) for k, f in enumerate(fr)]
        confere(max(erro) < 1.5, f'subquadro {rotulo}: a silhueta anda em proporção a fracao (erro em px {[round(e, 2) for e in erro]})')
    confere(np.array_equal(im['volta'], im['f0']), 'subquadro: fracao=0 depois de fracao=0,75 repete a imagem do quadro (sem cache velho)')
    sintetico_medida_do_quadro(pasta)


def sintetico_medida_do_quadro(pasta):
    """Contrato: cor e `inspecionar` medem o quadro inteiro i; só a posição na tela vai para i+1. Os dois são conferidos à parte."""
    P = np.array([[-.6, 0, -.4], [.6, 0, -.4], [0, 0, .6]])
    poses = [afim(), afim(1.25, .8), afim(1.25, 1.25)]
    modelo, cena = plano(P, [[0, 1, 2]], poses)
    medidas = np.array([[1, 1], [1.25, .8], [1.25, 1.25]])
    casos = [(0, 0), (0, .5), (0, .9), (1, 0), (1, .5), (1, .9), (2, 0)]        # (i, fracao): progride de i a i+1
    for modo in ('calor', 'area', 'forma'):
        nomes = [f'{modo}-{i}-{int(f * 10)}' for i, f in casos]
        for tocando in (False, True):
            onde = f'{modo} {"reproduzindo" if tocando else "parado"}'
            im, info = motor(modelo, cena, [(n, i, 440, modo, f, tocando) for n, (i, f) in zip(nomes, casos)], pasta, inspeciona=(.5, .5))
            im = [im[n] for n in nomes]
            base = {i: im[k] for k, (i, f) in enumerate(casos) if not f}
            # posição: a caixa da silhueta é a da pose interpolada
            erro = []
            for a, (i, f) in zip(im, casos):
                M = poses[i] if not f else poses[i] * (1 - f) + poses[i + 1] * f
                uv = (np.c_[P, np.ones(3)] @ M.T @ np.array(cena['projecao']['matriz'])[:, :3].T + [.5, .5]) * 440
                erro.append(float(np.abs(caixa(a) - np.r_[uv.min(0), uv.max(0) - 1]).max()))
            confere(max(erro) <= 2.5, f'subquadro {onde}: a posição avança de i a i+1 (caixa a até {max(erro):.1f} px da pose interpolada)')
            d = [float(np.linalg.norm(miolo(a) - miolo(base[i]))) for a, (i, _) in zip(im, casos)]
            confere(max(d) < 2, f'subquadro {onde}: a cor é a do quadro inteiro i, sem interpolar (desvio máximo {max(d):.1f})')
            if modo == 'calor':
                A = info['achados']
                ok = len(A) == len(casos) and all(x and x['s1'] is not None for x in A)
                v = np.array([[x['s1'], x['s2']] for x in A]) if ok else None
                confere(ok and np.abs(v - medidas[[i for i, _ in casos]]).max() < 1e-4, f'subquadro {onde}: inspecionar mede o quadro inteiro i: {v.round(4).tolist() if ok else A}')
        # a passagem de quadro, com a expectativa de cada mapa: 0 = repouso, 1 = 1,25 x 0,8 (área igual), 2 = 1,25 x 1,25
        dist = lambda i, j: float(np.linalg.norm(miolo(base[i]) - miolo(base[j])))
        a01, a12 = dist(0, 1), dist(1, 2)
        if modo == 'area':
            confere(a01 < 2, f'subquadro area: de 0 para 1 a área se conserva e a cor continua neutra (distância {a01:.1f})')
            confere(a12 > 30, f'subquadro area: de 1 para 2 a área cresce e a cor muda (distância {a12:.1f})')
        else:
            confere(a01 > 30, f'subquadro {modo}: ao passar de 0 para 1 a cor passa a ser a do novo quadro (distância {a01:.1f})')
            if modo == 'forma':
                confere(a12 > 30 and dist(0, 2) < 2, f'subquadro forma: de 1 para 2 volta ao neutro, a ampliação é igual nos dois eixos (distâncias {a12:.1f} e {dist(0, 2):.1f})')


def reproduz(modelo, cena, pasta, rotulo, px=440):
    """Desenha o clipe em sequência, com dois subquadros por quadro, e informa o tempo. Sem limite: Node não é navegador."""
    passos = [(i, f) for i in range(len(modelo['quadros']) - 1) for f in (0, .5)]
    for modo in ('textura', 'calor'):
        for tocando in (False, True):
            _, info = motor(modelo, cena, [(None, i, px, modo, f, tocando) for i, f in passos], pasta)
            t = np.array(info['tempos_ms'][1:] or info['tempos_ms'])                            # o primeiro desenho monta a memória
            print(f'tempo {rotulo} {modo} {"reproduzindo" if tocando else "parado"} {px}px: {len(t)} desenhos, mediana {np.median(t):.1f} ms, p95 {np.percentile(t, 95):.1f}, máximo {t.max():.1f}')


def sintetico_tempo(pasta):
    x, z = np.meshgrid(np.linspace(-.8, .8, 61), np.linspace(-.8, .8, 61))
    F = [t for j in range(60) for i in range(60) for a in [j * 61 + i] for t in ([a, a + 1, a + 62], [a, a + 62, a + 61])]
    reproduz(*plano(np.c_[x.ravel(), np.zeros(x.size), z.ravel()], F, [afim(1 + .02 * i, 1 - .01 * i, .05 * i) for i in range(8)]), pasta, 'sintético 7200 faces')


# ------------------------------------------------------------------ acervo instalado
def catalogo(ident):
    """O registro do catálogo, como a ferramenta informa, ou None."""
    r = subprocess.run([str(RAIZ / 'f'), 'referencia', 'buscar', ident.split('/')[0], '--top', '10', '--json'], cwd=RAIZ, capture_output=True, text=True, timeout=300)
    try:
        d = json.loads(r.stdout.strip().splitlines()[-1])
        x = next(c for c in d['candidatos'] if c['id'] == ident)
    except (ValueError, KeyError, IndexError, StopIteration):
        return None
    if d.get('estado') != 'ok':
        return None
    return dict(registro=x['id'], nome=x['nome'], wad=x['wad'], patch=d['patch'], fonte=d['fonte_nomes']['entrada'], sha256=d['fonte_nomes']['sha256'])


def recortar(m, quadros):
    """O modelo só com estes quadros: ele traz o clipe inteiro, e a cena tem no máximo 60 imagens."""
    onde = [m['quadros'].index(q) for q in quadros]
    return m | dict(quadros=list(quadros), matrizes=b64(vetor(m['matrizes'], '<f4', len(m['quadros']), m['ossos'], 3, 4)[onde], '<f4'), visibilidade=[m['visibilidade'][i] for i in onde])


def forja_posicoes(ident, toca, quadros, m):
    """Posições em pose pela própria Forja, na ordem dos vértices do modelo: (quadros, N, 3). O modelo leva só os vértices usados,
    então cada um é casado por posição, UV, ossos e pesos de repouso; None se algum não existe na malha aberta pela Forja."""
    from forja import visor_render as vr
    from forja.esqueleto import deformar
    z = vr._abrir(ident, toca)
    X = z.W[quadros] @ z.E.inv
    K = next(k for k in z.corpos.values() if k is not None)
    pos, ossos, w = K.pele
    n = m['vertices']
    junta = lambda *a: [b''.join(np.asarray(x[i], t).tobytes() for x, t in zip(a, ('<f4', '<f4', '<u2', '<f4'))) for i in range(len(a[0]))]
    onde = {k: i for i, k in enumerate(junta(pos, K.uv, ossos, w))}
    meus = junta(vetor(m['posicoes'], '<f4', n, 3), vetor(m['uv'], '<f4', n, 2), vetor(m['indices'], '<u2', n, 4), vetor(m['pesos'], '<f4', n, 4))
    if any(k not in onde for k in meus):
        return None, len(pos), sum(k not in onde for k in meus)
    j = np.array([onde[k] for k in meus])
    return np.array([deformar(pos, ossos, w, x)[j] for x in X]), len(pos), 0


def real(servidor, ident, clipe, pasta, saida):
    reg = catalogo(ident)
    if reg is None:
        return inconclusivo(f'{ident}: o catálogo não devolveu o registro')
    print(f'catálogo {json.dumps(reg, ensure_ascii=False)}')
    if servidor:
        base = f'http://127.0.0.1:{servidor.server_port}/api/'
        pede = lambda rota, **q: json.load(urllib.request.urlopen(base + rota + '?' + urllib.parse.urlencode(q), timeout=300))
    else:
        from forja import visor
        pede = lambda rota, **q: json.loads(json.dumps(getattr(visor, rota)(*(q[k] for k in ('id', 'clipe', 'vista') if k in q))))
    cena = pede('cena', id=ident, clipe=clipe, vista=VISTAS[0])
    inteiro = pede('modelo', id=ident, clipe=clipe)                      # é este que o navegador recebe; as contas daqui seguem as imagens da cena
    m = recortar(inteiro, cena['quadros'])
    n, b, q = m['vertices'], m['ossos'], len(m['quadros'])
    print(f'{ident} {clipe}: toca {cena.get("toca")}, folha {m["folha"]}, {n} vértices, {b} ossos, {q} quadros, {len(m["texturas"])} texturas, {len(m["grupos"])} grupos, {len(json.dumps(m)) / 1e6:.1f} MB')
    confere(m['versao'] == 1 and m['id'] == ident and m['clipe'] == cena['clipe'] and inteiro['quadros'] == list(range(cena['total'])) and m['total'] == cena['total'], f'{ident}: modelo e cena têm o mesmo id e clipe, e o modelo traz os {cena["total"]} quadros')
    P, w = vetor(m['posicoes'], '<f4', n, 3), vetor(m['pesos'], '<f4', n, 4)
    idx, M = vetor(m['indices'], '<u2', n, 4), vetor(m['matrizes'], '<f4', q, b, 3, 4)
    vetor(m['uv'], '<f4', n, 2)
    faces = [vetor(g['faces'], '<u4', -1, 3) for g in m['grupos']]
    confere(len(m['visibilidade']) == q and idx.max() < b and all(f.max() < n for f in faces) and all(g['textura'] is None or 0 <= g['textura'] < len(m['texturas']) for g in m['grupos']) and all(0 <= k < len(faces) for v in m['visibilidade'] for k in v),
            f'{ident}: índices de ossos, faces, texturas e visibilidade dentro dos limites')
    H = np.c_[P, np.ones(n)]
    pose = lambda i: np.einsum('nk,nkab,nb->na', w, M[i][idx], H, optimize=True)
    visiveis = lambda i: np.unique(np.concatenate([faces[k].ravel() for k in m['visibilidade'][i]]))
    u0, V0 = visiveis(0), pose(0)
    anda = [float(np.abs((pose(i)[u0] - pose(i)[u0].mean(0)) - (V0[u0] - V0[u0].mean(0))).mean()) for i in range(q)]
    avancado = int(np.argmax(anda))
    confere(avancado > 0 and anda[avancado] > .005, f'{ident}: há quadro com pose bem diferente do primeiro (índice {avancado}, {anda[avancado]:.3f} m)')
    escolhidos = [0, avancado]

    ref, na_malha, sem_par = forja_posicoes(ident, cena['toca'], [m['quadros'][i] for i in escolhidos], m)
    if confere(ref is not None, f'{ident}: os {n} vértices do modelo existem na malha da Forja ({na_malha}), sem par: {sem_par}'):
        for k, i in enumerate(escolhidos):
            d = np.linalg.norm(pose(i)[visiveis(i)] - ref[k][visiveis(i)], axis=1)
            confere(float(d.max()) < VERTICE_M, f'{ident} quadro {m["quadros"][i]}: vértices do modelo iguais aos da Forja (máximo {d.max() * 1000:.4f} mm em {len(d)})')

    pedidos = [(f't{i}', i, 440, 'textura') for i in escolhidos] + [('volta', 0, 440, 'textura')] + [(x, avancado, 440, x) for x in ('malha', 'grade', 'calor', 'area', 'forma')] + [('px160', 0, 160, 'textura'), ('px1536', 0, 1536, 'textura')]
    im, info = motor(inteiro, cena, pedidos, pasta)
    print(f'{ident}: tempos de desenho no Node (ms) {dict(zip((p[0] for p in pedidos), info["tempos_ms"]))}; chamadas de traço no canvas {info["desenho_por_caminho"]}')
    confere(np.array_equal(im['t0'], im['volta']), f'{ident}: voltar ao primeiro quadro repete a mesma imagem')
    confere(all((im[x][..., 3] > 0).any() for x in ('malha', 'grade', 'calor', 'area', 'forma', 'px160', 'px1536')), f'{ident}: malha, grade, calor, area, forma, 160 px e 1536 px desenham algo')
    reproduz(m, cena, pasta, ident)
    compara(ident, clipe, VISTAS[0], cena, m, im, escolhidos, pose, visiveis, saida)
    for vista in VISTAS[1:]:                                            # o mesmo modelo tem de casar com a cena de outra câmera
        outra = pede('cena', id=ident, clipe=clipe, vista=vista)
        confere(outra['quadros'] == m['quadros'], f'{ident} {vista}: mesmos quadros do modelo')
        with tempfile.TemporaryDirectory(prefix='paridade_') as d:
            im2, _ = motor(inteiro, outra, [(f't{i}', i, 440, 'textura') for i in escolhidos], Path(d))
        compara(ident, clipe, vista, outra, m, im2, escolhidos, pose, visiveis, saida)


def compara(ident, clipe, vista, cena, m, im, escolhidos, pose, visiveis, saida):
    A = np.array(cena['projecao']['matriz'])
    for i in escolhidos:
        velho, novo, quadro = abre(cena['imagens'][i]), im[f't{i}'], m['quadros'][i]
        v = iou(velho, novo)
        confere(v >= IOU_MIN, f'{ident} {vista} quadro {quadro}: IoU de silhueta {v:.4f} (mínimo {IOU_MIN})')
        ambos = (velho[..., 3] > 250) & (novo[..., 3] > 250)
        dif = np.abs(velho[..., :3][ambos].astype(float) - novo[..., :3][ambos]).mean(1)
        confere(float(dif.mean()) <= COR_MAX, f'{ident} {vista} quadro {quadro}: desvio de cor médio {dif.mean():.2f}, mediana {np.median(dif):.2f}, p95 {np.percentile(dif, 95):.1f} em {ambos.sum()} px (máximo da média {COR_MAX})')
        borda = int(np.abs(caixa(velho) - caixa(novo)).max())
        confere(borda <= BORDA_PX, f'{ident} {vista} quadro {quadro}: caixa da silhueta difere {borda} px (máximo {BORDA_PX})')
        uv = (pose(i)[visiveis(i)] @ A[:, :3].T + A[:, 3] + cena['projecao']['desloca'][i]) * 440
        c = caixa(novo)
        fora = float(max((c[:2] - uv.min(0)).max(), (uv.max(0) - c[2:] - 1).max(), 0))
        topo = uv[uv[:, 1].argmin()]
        print(f'{ident} {vista} quadro {quadro}: vértice mais alto projetado em ({topo[0]:.1f}, {topo[1]:.1f}) px; topo da silhueta WASM {c[1]}, antiga {caixa(velho)[1]}; vértices passam a caixa em {fora:.1f} px')
        if saida:
            junto = Image.new('RGBA', (1320, 440), (40, 40, 40, 255))
            d = np.zeros((440, 440, 4), np.uint8)
            d[..., 3] = 255
            d[..., 0], d[..., 1] = (velho[..., 3] > 127) * 255, (novo[..., 3] > 127) * 255          # vermelho só no antigo, verde só no novo
            for k, a in enumerate((velho, novo, d)):
                junto.alpha_composite(Image.fromarray(np.array(a)), (440 * k, 0))
            junto.save(saida / f'{ident.replace("/", "-")}-{clipe}-{vista}-q{quadro}.png')


# ------------------------------------------------------------------ as 15 câmeras
INSPECAO = dict(lateral=(-90, 0), frente=(0, 8), costas=(180, 8), jogo=(0, 56), lado=(-90, 8), topo=(None, 90), **{'3q': (-35, 20)})      # (azimute, elevação): 0 = de frente, +90 = lado esquerdo do personagem


def angulos(matriz):
    """Da matriz 2x4: direção do centro para a câmera, e (azimute, elevação) em graus."""
    r, baixo = (np.array(l[:3]) / np.linalg.norm(l[:3]) for l in matriz)
    d = np.cross(baixo, r)
    return d, float(np.degrees(np.arctan2(d[0], -d[1]))), float(np.degrees(np.arcsin(np.clip(d[2], -1, 1))))


def antigo(z, e, i, vista, px=440):
    """Um quadro pelo desenho antigo, como `visor_render._desenhar` o compõe, sem montar a cena inteira."""
    from forja import visor_render as vr
    from forja.base import cor
    giro, inc = vr.VISTAS[vista]
    g = np.radians(giro)
    G = np.array([[np.cos(g), -np.sin(g), 0], [np.sin(g), np.cos(g), 0], [0, 0, 1.]])
    grande = px * vr.FINO
    escala = grande / e.lado
    K = e.corpos[i].desenhado(e.V[i] @ G.T, escala, np.radians(inc))
    tela = Image.new('RGBA', (grande, grande))
    onde = tuple(((np.array(K.origem) + e.desloca[i] - e.canto) * escala).round().astype(int).tolist())
    tela.paste(Image.fromarray(np.uint8(np.clip(cor.desenhar(z.f, z.F, z.a, K)['im'], 0, 1) * 255 + .5)), onde)
    return np.asarray(tela.resize((px, px), Image.BOX))


def cameras(saida, ident='zed/0', clipe='Run'):
    from PIL import ImageDraw, ImageFont
    reg = catalogo(ident)
    if reg is None:
        return inconclusivo(f'{ident}: o catálogo não devolveu o registro')
    print(f'catálogo {json.dumps(reg, ensure_ascii=False)}')
    from forja import imagens, visor
    from forja import visor_render as vr
    nomes = list(vr.VISTAS)
    confere(len(nomes) == 15 and set(nomes) == set(visor.VISTAS), f'há 15 câmeras, as mesmas na rota e no desenho: {len(nomes)}')
    def plano_json(x):
        return json.loads(json.dumps(x))
    previas = [plano_json(visor.previa(ident, clipe, v)) for v in nomes]
    m = plano_json(visor.modelo(ident, clipe))
    z = vr._abrir(ident, visor._clipe(ident, clipe)['toca'])
    q = len(m['quadros'])
    print(f'{ident} {clipe}: folha {m["folha"]}, {q} quadros, {m["vertices"]} vértices')
    confere(all(p['quadros'] == m['quadros'] and p['folha'] == m['folha'] for p in previas), 'as 15 prévias e o modelo são do mesmo clipe e dos mesmos quadros')
    foto = lambda x, y, zz: (float(np.degrees(np.arctan2(x, -y))), float(np.degrees(np.arctan2(zz, np.hypot(x, y)))))
    esperado = INSPECAO | {f'foto-{n}' if n in INSPECAO else n: foto(*v) for n, v in imagens.VISTAS.items()}
    with tempfile.TemporaryDirectory(prefix='cameras_') as d:
        pasta = Path(d)
        pedidos = []
        for k in range(15):
            pedidos += [dict(cena=k, i=0, px=440, modo=modo, saida=str(pasta / f'{k}-{modo}.rgba')) for modo in ('textura', 'grade')]
            pedidos += [dict(cena=k, i=i, px=440, modo='textura', caixa=True) for i in range(q)]
        texturas = {}
        trabalho = pasta / 'trabalho.json'
        trabalho.write_text(json.dumps(dict(modelo_js=str(JS), wasm=str(WASM), modelo=m, cenas=previas, texturas=texturas, pedidos=pedidos)))
        r = subprocess.run(['node', str(NODE_JS), str(trabalho)], capture_output=True, text=True, timeout=300)
        if r.returncode:
            return confere(False, 'motor: ' + r.stderr.strip()[:300])
        caixas = np.array(json.loads(r.stdout.strip().splitlines()[-1])['caixas']).reshape(15, q, 4)
        ler = lambda k, modo: np.frombuffer((pasta / f'{k}-{modo}.rgba').read_bytes(), np.uint8).reshape(440, 440, 4)
        tex, grade = [ler(k, 'textura') for k in range(15)], [ler(k, 'grade') for k in range(15)]

    linhas = []
    for k, v in enumerate(nomes):
        P = previas[k]['projecao']
        d, az, el = angulos(P['matriz'])
        a0, e0 = esperado[v]
        erro_az = 0 if a0 is None or abs(el) > 89.9 else abs((az - a0 + 180) % 360 - 180)
        confere(erro_az < .1 and abs(el - e0) < .1 and P['matriz'][1][2] <= 1e-9 and abs(P['matriz'][0][2]) < 1e-9, f'{v}: orientação az {az:.1f} el {el:.1f} (esperado az {a0 if a0 is None else round(a0, 1)} el {e0:.1f}), horizonte nivelado')
        e = vr._enquadrar(z, m['quadros'], v, 440)
        confere(np.allclose(e.geometria['projecao']['matriz'], P['matriz']), f'{v}: a prévia usa a mesma câmera do desenho antigo')
        velho = antigo(z, e, 0, v)
        sobre, ambos = iou(velho, tex[k]), (velho[..., 3] > 250) & (tex[k][..., 3] > 250)
        cor_d = float(np.abs(velho[..., :3][ambos].astype(float) - tex[k][..., :3][ambos]).mean())
        borda = int(np.abs(caixa(velho) - caixa(tex[k])).max())
        confere(sobre >= IOU_MIN and cor_d <= COR_MAX and borda <= BORDA_PX, f'{v}: paridade q0 com o desenho antigo, IoU {sobre:.4f}, ΔRGB {cor_d:.2f}, caixa {borda} px')
        g = iou(tex[k], grade[k])
        confere(g >= .97 and len(np.unique(grade[k][grade[k][..., 3] == 255][:, :3], axis=0)) > 3, f'{v}: grade UV ocupa a mesma silhueta da textura (IoU {g:.4f}) e não é chapada')
        c = caixas[k]
        uniao = np.r_[c[:, :2].min(0), c[:, 2:].max(0)]
        prometida = np.array(P and previas[k]['caixa']) * 440
        fora = float(max((prometida[:2] - uniao[:2]).max(), (uniao[2:] - prometida[2:]).max(), 0))
        confere(fora <= 2 and uniao[:2].min() > 0 and uniao[2:].max() < 440, f'{v}: os {q} quadros cabem na imagem e na `caixa` da prévia (sobra {fora:.1f} px)')
        lw, lh = uniao[2] - uniao[0], uniao[3] - uniao[1]
        linhas.append(dict(vista=v, az=round(az, 1), el=round(el, 1), iou=round(sobre, 4), drgb=round(cor_d, 2), caixa_px=borda, maior_lado_pct=round(100 * max(lw, lh) / 440, 1), area_q0_pct=round(100 * float((tex[k][..., 3] > 127).mean()), 1),
                           margens_esq_topo_dir_base=[int(uniao[0]), int(uniao[1]), int(440 - uniao[2]), int(440 - uniao[3])], direcao=d))
    print('vista        | az      el   | maior lado % | área q0 % | margens esq/topo/dir/base')
    for x in linhas:
        print(f'{x["vista"]:12} | {x["az"]:6} {x["el"]:5} | {x["maior_lado_pct"]:5} | {x["area_q0_pct"]:5} | {x["margens_esq_topo_dir_base"]}')
    perto = []
    for a in range(15):
        for b in range(a + 1, 15):
            ang = float(np.degrees(np.arccos(np.clip(linhas[a]['direcao'] @ linhas[b]['direcao'], -1, 1))))
            igual = np.array_equal(tex[a], tex[b])
            if ang < 15 or igual:
                perto.append(dict(par=[nomes[a], nomes[b]], graus=round(ang, 1), iou=round(iou(tex[a], tex[b]), 3), identicas=igual))
    print('quase repetidas (menos de 15° entre si):')
    for x in sorted(perto, key=lambda x: x['graus']):
        print(f'  {x["par"][0]} ~ {x["par"][1]}: {x["graus"]}°, IoU {x["iou"]}{", IDÊNTICAS" if x["identicas"] else ""}')
    confere(not any(x['identicas'] for x in perto), 'nenhum par de câmeras gera imagem idêntica')

    lado_px, titulo = 330, 40
    letra = Path('/System/Library/Fonts/Helvetica.ttc')                  # a fonte padrão do Pillow não tem os acentos
    fonte, miuda = (ImageFont.truetype(str(letra), n) if letra.is_file() else ImageFont.load_default(size=n) for n in (17, 13))
    folha = Image.new('RGBA', (3 * (2 * lado_px + 12), 56 + 5 * (lado_px + titulo)), (20, 24, 30, 255))
    lapis = ImageDraw.Draw(folha)
    lapis.text((10, 8), f'{reg["nome"]} {ident} · {clipe} ({m["folha"]}) · quadro {m["quadros"][0]} · esquerda textura, direita grade UV · retângulo = caixa da prévia (todos os quadros)', font=fonte, fill=(255, 246, 224, 255))
    lapis.text((10, 32), f'patch {reg["patch"]} · modelo.wasm {WASM.stat().st_size} B', font=miuda, fill=(170, 175, 180, 255))
    for k, (v, x) in enumerate(zip(nomes, linhas)):
        ox, oy = (k % 3) * (2 * lado_px + 12), 56 + (k // 3) * (lado_px + titulo)
        lapis.text((ox + 8, oy + 3), f'{v}   az {x["az"]}  el {x["el"]}', font=fonte, fill=(10, 200, 185, 255))
        lapis.text((ox + 8, oy + 23), f'maior lado {x["maior_lado_pct"]}% · área {x["area_q0_pct"]}% · margens {x["margens_esq_topo_dir_base"]} · IoU {x["iou"]}', font=miuda, fill=(200, 200, 200, 255))
        for j, a in enumerate((tex[k], grade[k])):
            cel = Image.new('RGBA', (440, 440), (44, 52, 64, 255))
            cel.alpha_composite(Image.fromarray(a.copy()))
            ImageDraw.Draw(cel).rectangle([int(c * 440) for c in previas[k]['caixa']], outline=(200, 170, 110, 255))
            folha.paste(cel.resize((lado_px, lado_px), Image.LANCZOS), (ox + j * lado_px, oy + titulo))
    saida.mkdir(parents=True, exist_ok=True)
    folha.save(saida / 'paridade-15-cameras.png')
    for x in linhas:
        del x['direcao']
    (saida / 'paridade-15-cameras.json').write_text(json.dumps(dict(catalogo=reg, clipe=clipe, vistas=linhas, quase_repetidas=perto, falhas=FALHAS), ensure_ascii=False, indent=1))
    print(f'prancha {saida / "paridade-15-cameras.png"}')


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--saida', type=Path, help='guarda os PNG antigo, novo e diferença, e o resultado')
    p.add_argument('--cameras', type=Path, help='confere só as 15 câmeras e grava a prancha nesta pasta')
    a = p.parse_args()
    if a.cameras:
        cameras(a.cameras)
        print(f'{len(FALHAS)} falhas, {len(INCONCLUSIVOS)} inconclusivos')
        return 1 if FALHAS else 2 if INCONCLUSIVOS else 0
    if a.saida:
        a.saida.mkdir(parents=True, exist_ok=True)
    if falta := [str(x) for x in (JS, WASM) if not x.is_file()] + ([] if shutil.which('node') else ['node']):
        inconclusivo('falta ' + ', '.join(falta))
        return 2
    with tempfile.TemporaryDirectory(prefix='paridade_') as d:
        for prova in (sintetico, sintetico_modos, sintetico_subquadro, sintetico_tempo):      # uma que quebra não esconde as outras
            try:
                prova(Path(d))
            except Exception as e:                                      # noqa: BLE001
                confere(False, f'{prova.__name__}: {type(e).__name__}: {str(e).splitlines()[0][:200]}')
    if os.environ.get('FORJA_PARIDADE') != '1':
        print('pulado: cenas reais só com FORJA_PARIDADE=1')
    else:
        from forja import visor
        try:
            s = visor.Servidor(0)
            threading.Thread(target=s.serve_forever, daemon=True).start()
        except OSError as e:
            s = None
            print(f'porta local indisponível ({e}): usando as funções do visor')
        try:
            for par in CENAS.split(','):                                # uma de cada vez
                ident, clipe = par.split(':')
                with tempfile.TemporaryDirectory(prefix='paridade_') as d:
                    try:
                        real(s, ident, clipe, Path(d), a.saida)
                    except urllib.error.HTTPError as e:
                        inconclusivo(f'{ident} {clipe}: HTTP {e.code} {e.read()[:200].decode(errors="replace")}')
                    except Exception as e:                              # noqa: BLE001
                        confere(False, f'{ident} {clipe}: {type(e).__name__}: {e}')
        finally:
            if s:
                s.shutdown()
                s.server_close()
    codigo = 1 if FALHAS else 2 if INCONCLUSIVOS else 0
    if a.saida:
        (a.saida / 'resultado.json').write_text(json.dumps(dict(codigo=codigo, falhas=FALHAS, inconclusivos=INCONCLUSIVOS), ensure_ascii=False, indent=1))
    print(f'{len(FALHAS)} falhas, {len(INCONCLUSIVOS)} inconclusivos')
    return codigo


if __name__ == '__main__':
    sys.exit(main())
