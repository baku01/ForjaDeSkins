"""Régua de estilo: a skin parece do jogo? Compara, na câmera e no tamanho do jogo, com campeões da Riot lidos do WAD instalado.

A Riot publica as faixas de cada camada (guia de VFX, p. 13 e 19): personagem tem valor ~3 a 57 % e saturação ~7 a 73 %; cenário,
valor ~7 a 43 % e saturação ~10 a 45 %. O resto da régua vem dos próprios campeões. Nada da Riot fica guardado: lê, mede e apaga.
"""
import shutil
import sys
import tempfile
from pathlib import Path
import numpy as np
from PIL import Image
from . import folhas, formatos as fm
from .esqueleto import para_interno

CHAO = np.array([74, 82, 48]) / 255               # grama e terra do Rift, média
ALTURA = 150                                      # pixels de um campeão na tela em 1080p
MEDIDAS = {'valor p5': 'escuros', 'valor p50': 'meio-tom', 'valor p95': 'claros', 'preto %': 'área abaixo de 4 %', 'branco %': 'área acima de 85 %',
           'saturação p50': 'cor da massa', 'saturação p90': 'cor de destaque', 'ruído': 'detalhe miúdo que vira chiado na câmera',
           'topo/base': 'luz de cima: metade alta / metade baixa', 'foco %': 'quanto do claro cabe num só lugar (1/3 da altura)', 'recorte %': 'contorno que se separa do chão'}


def luz(c):
    return c @ [.2126, .7152, .0722]


def medir(im):
    """im: RGBA (0..1) do campeão sozinho, em qualquer tamanho. -> {medida: valor}"""
    ys, xs = np.nonzero(im[..., 3] > .5)
    im = im[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    k = ALTURA / im.shape[0]
    p = im.copy()
    p[..., :3] *= p[..., 3:]                                                       # reduz com a cor já pesada pelo alfa: sem halo
    p = np.stack([np.asarray(Image.fromarray(np.float32(p[..., i])).resize((max(8, round(im.shape[1] * k)), ALTURA), Image.BOX)) for i in range(4)], -1).astype(float)
    a = p[..., 3]
    c = np.clip(p[..., :3] / np.maximum(a, 1e-3)[..., None], 0, 1)
    m = a > .9
    l, mx, mn = luz(c), c.max(-1), c.min(-1)
    s = (mx - mn) / np.maximum(mx, 1e-3)
    d = np.zeros_like(m)
    n = np.zeros_like(l)
    dentro = m.copy()
    for e, x in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        n += np.roll(l, x, e) / 4
        dentro &= np.roll(m, x, e)
        d |= ~np.roll(a > .5, x, e)
    borda = m & d if (m & d).any() else (a > .5) & d
    y = np.arange(ALTURA)[:, None] / ALTURA * np.ones_like(l)
    claro = m & (l >= np.percentile(l[m], 95))
    v, r = l[m], ALTURA // 3
    q = np.pad(claro, r).astype(float).cumsum(0).cumsum(1)
    janela = q[r:, r:] - q[:-r, r:] - q[r:, :-r] + q[:-r, :-r]
    return {'valor p5': np.percentile(v, 5) * 100, 'valor p50': np.percentile(v, 50) * 100, 'valor p95': np.percentile(v, 95) * 100,
            'preto %': (v < .04).mean() * 100, 'branco %': (v > .85).mean() * 100,
            'saturação p50': np.percentile(s[m & (mx > .06)], 50) * 100, 'saturação p90': np.percentile(s[m & (mx > .06)], 90) * 100,
            'ruído': np.abs(l - n)[dentro].mean() / max(.02, v.mean()) * 100, 'topo/base': l[m & (y < .5)].mean() / max(.01, l[m & (y >= .5)].mean()),
            'foco %': janela.max() / claro.sum() * 100, 'recorte %': (np.abs(l[borda] - luz(CHAO)) > .08).mean() * 100}


def _ref(chave, saida):
    """Campeão da Riot em pose de repouso, direto do WAD. -> caminho do PNG ou o motivo de não dar."""
    from .imagens import VISTAS, rodar_blender
    from .projeto import pasta_do_jogo
    nome, n = chave.split('/')
    d = Path(tempfile.mkdtemp(prefix='estilo_'))
    try:
        wads = {p.name.split('.')[0].lower(): p for p in (pasta_do_jogo() / 'DATA/FINAL/Champions').glob('*.wad.client') if p.name.count('.') == 2}
        w = fm.Wad(wads[nome])

        def pega(rel, arq):
            (d / arq).write_bytes(w.ler(rel if isinstance(rel, int) else rel.lower()))
            return d / arq
        b = fm.ler_bin(pega(f'data/characters/{nome}/skins/skin{n}.bin', 'a.bin'))
        p = next(f for e in b.entradas for f in fm.percorrer(e) if f.hash == fm.H('skinMeshProperties'))
        skn = fm.ler_skn(pega(fm.valor(p, 'simpleSkin'), 'a.skn'))
        esconde = {x.lower() for x in (fm.valor(p, 'initialSubmeshToHide') or '').replace(',', ' ').split()}
        tex = {}
        for o in fm.valor(p, 'materialOverride') or []:
            sub, t = fm.valor(o, 'submesh'), fm.valor(o, 'texture')
            tex[sub.lower()] = t                        # None: só tem material; a peça sai da conta
        base, T, F, M = fm.valor(p, 'texture'), [], [], []
        so_material = not any(tex.get(s[0].lower(), base) and s[0].lower() not in esconde for s in skn['subs'])      # nenhuma peça diz a textura (Evelynn, Mel): vale a da malha
        for k, (s, v0, nv, i0, ni) in enumerate(skn['subs']):
            t = tex.get(s.lower(), base) or (base if so_material else None)
            q = d / f'{k}.png'
            if t is None or s.lower() in esconde:
                Image.new('RGB', (4, 4)).save(q)
            else:
                Image.fromarray(fm.ler_tex(pega(t, 'a.tex'))[..., :3]).save(q)
                F.append(skn['idx'][i0:i0 + ni].reshape(-1, 3)[:, [0, 2, 1]].astype(int))
                M.append(np.full(ni // 3, k))
            T.append(str(q))
        F, M = np.concatenate(F), np.concatenate(M)
        P = para_interno(skn['v']['p'])
        us = np.unique(F)
        P = P[us]
        np.savez(d / 'a.npz', P=P[None], tris=np.searchsorted(us, F), uv=skn['v']['uv'].astype(float)[us], mat=M)
        alt = np.ptp(P[:, 2]) + np.ptp(P[:, 1])
        rodar_blender('render.py', dict(objetos=[dict(npz=str(d / 'a.npz'), texturas=T)], vistas={'jogo': VISTAS['jogo']}, px=[480, 480], escala=float(max(alt, np.ptp(P[:, 0])) * 1.05),
                                        alvos=[((P.min(0) + P.max(0)) / 2).tolist()], saida=str(d / 's'), transparente=True), d)
        q = Path(saida) / f'{nome}_{n}.png'
        shutil.copy(d / 's/0000.png', q)
        return str(q)
    except (KeyError, StopIteration, SystemExit, ValueError, AttributeError, TypeError) as e:
        return f'! {chave}: {type(e).__name__} {str(e)[-160:]}'
    finally:
        shutil.rmtree(d, True)


def _padrao(nome):
    """Medidas da skin padrão de um campeão, para a régua"""
    with tempfile.TemporaryDirectory(prefix='estilo_') as d:
        q = _ref(nome + '/0', d)
        return q if q.startswith('!') else {k: round(float(v), 4) for k, v in medir(np.asarray(Image.open(q).convert('RGBA'), float) / 255).items()}


def estilo(proj, a):
    from .imagens import Modelo, VISTAS, _pasta, rodar_blender, rotulo
    from .projeto import paralelo
    from . import regua
    if a.regua:
        regua.refazer('estilo', _padrao)
    TODOS = regua.ler('estilo')
    R = list(TODOS.values())
    d = _pasta(proj, 'estilo')
    ler = lambda p: np.asarray(Image.open(p).convert('RGBA'), float) / 255
    nossas = {}
    clipe, _, q = a.pose.partition(':')
    for lado, orig in (('original', True), ('nova', False)):
        m = Modelo(proj, a.modelo, orig)
        q_ = [int(q or 0)]
        P = m.poses(clipe, q_)
        o = m.salvar(d / f'{lado}.npz', P, m.mostra(clipe, q_))
        X = np.load(o['npz'])['P'][0]
        rodar_blender('render.py', dict(objetos=[o], vistas={'jogo': VISTAS['jogo']}, px=[480, 480], escala=float(max(np.ptp(X[:, 2]) + np.ptp(X[:, 1]), np.ptp(X[:, 0])) * 1.05),
                                        alvos=[((X.min(0) + X.max(0)) / 2).tolist()], saida=str(d / lado), transparente=True), d)
        nossas[lado] = str(d / lado / '0000.png')
    O, N = medir(ler(nossas['original'])), medir(ler(nossas['nova']))
    print(f'{len(R)} campeões da Riot, câmera do jogo, {ALTURA} px de altura\n{"medida":15s}{"Riot: 10 % a 90 %":>20s}{"original":>10s}{"nova":>8s}')
    fora = 0
    for k, txt in MEDIDAS.items():
        lo, hi = np.percentile([r[k] for r in R], [10, 90])
        x = N[k]
        lado = '' if lo <= x <= hi else ('ABAIXO' if x < lo else 'ACIMA')
        fora += bool(lado)
        print(f'{k:15s}{lo:11.1f} a {hi:5.1f}{O[k]:10.1f}{x:8.1f}  {lado:7s}{txt}')
    print(f'{fora} de {len(MEDIDAS)} medidas fora da faixa')
    # para a prancha: as skins pedidas ou os campeões mais parecidos em cor, que são a comparação mais dura
    folga = {k: np.ptp(np.percentile([r[k] for r in R], [10, 90])) or 1 for k in MEDIDAS}
    perto = sorted(TODOS, key=lambda c: sum(abs(TODOS[c][k] - N[k]) / folga[k] for k in MEDIDAS))[:9]
    print('mais parecidos em cor e valor: ' + ', '.join(perto) + ('' if a.contra else ' (na prancha, ao lado da sua)'))
    fotos = paralelo([(_ref, x if '/' in x else x + '/0', str(d)) for x in a.contra or perto], 4)
    for x in fotos:
        if x.startswith('!'):
            print(x, file=sys.stderr)
    fotos = [x for x in fotos if not x.startswith('!')]
    # prancha: todos no tamanho do jogo sobre a cor do Rift, em cor e em cinza
    col, lado_ = min(10, len(fotos) + 1), 170
    itens = [('NOVA', nossas['nova']), ('original', nossas['original'])] + [(Path(x).stem, x) for x in fotos]
    lin = -(-len(itens) // col)
    s = Image.new('RGB', (col * lado_, lin * lado_ * 2), tuple(int(x * 255) for x in CHAO))
    for i, (n, x) in enumerate(itens):
        im = Image.open(x)
        im = im.crop(im.getbbox())
        im.thumbnail((lado_ - 8, ALTURA), Image.BOX)
        c = Image.new('RGB', (lado_, lado_), tuple(int(v * 255) for v in CHAO))
        c.paste(im, ((lado_ - im.width) // 2, lado_ - im.height - 3), im)
        y = i // col * 2 * lado_
        s.paste(rotulo(c.convert('L').convert('RGB'), ''), (i % col * lado_, y + lado_))
        s.paste(rotulo(c, n), (i % col * lado_, y))
    folhas.gravar(proj.trabalho / 'estilo.png', [s])
    if a.exigir and fora:
        sys.exit(1)
