"""Régua de estilo: a skin parece do jogo? Compara, na câmera e no tamanho do jogo, com campeões da Riot lidos do WAD instalado.

A Riot publica as faixas de cada camada (guia de VFX, p. 13 e 19): personagem tem valor ~3 a 57 % e saturação ~7 a 73 %; cenário,
valor ~7 a 43 % e saturação ~10 a 45 %. O resto da régua vem dos próprios campeões. Nada da Riot fica guardado: lê, mede e apaga.

A visão computacional (OpenCV) soma indícios ao lado da régua, em `trabalho/estilo_visao.json`: a figura de cada lado e o atlas, com o lugar onde a pintura
perdeu detalhe. Ela não entra na contagem de medidas fora da faixa e não aprova nem reprova.
"""
import json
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

PINTURA = ('luminancia', 'contraste', 'nitidez', 'bordas')        # as chaves de `visao.quadro` que valem para um atlas
GRADE, LADO_ATLAS = 8, 1024                       # casas por lado do mapa de perda, e o maior lado em que o atlas é comparado
LIMITES_VISAO = ['Figura: uma pose, só a câmera do jogo, só a textura de cor. Efeito, brilho, luz do jogo e outras vistas ficam de fora.',
                 'Atlas: só o que os triângulos visíveis nessa pose usam. Pintura nova muda o detalhe de propósito: a casa apontada é lugar para olhar, não defeito provado.',
                 'Nenhum número daqui tem faixa da Riot, e nenhum decide se a skin está boa.']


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


def uv_no_atlas(uv, F, alt, larg):
    """uv: (n, 2), F: triângulos. -> (máscara bool dos texels usados, % da área de UV que cai sobre texel já usado por outra parte)

    Repetição da textura (UV fora de 0 a 1) volta para dentro, triângulo a triângulo; o que cruza a emenda é cortado nela. A sobreposição é piso: a borda pintada infla a máscara."""
    import cv2
    m = np.zeros((alt, larg), np.uint8)
    U = uv[F] - np.floor(uv[F].min(1, keepdims=True))
    P = U * [larg, alt]
    e, f = P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]
    area = np.abs(e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]).sum() / 2
    for t in np.round(P * 16).astype(np.int32):                                    # 4 bits de fração: triângulo menor que um texel ainda marca o lugar certo
        cv2.fillConvexPoly(m, t, 1, cv2.LINE_8, 4)
    return m > 0, float(np.clip(1 - m.sum() / area, 0, 1) * 100) if area > 0 else 0.


def pintura_do_atlas(rgba, uv, F):
    """A parte do atlas RGBA uint8 que os triângulos F usam. -> (dict com tamanho, uso da UV, alfa e as medidas de pintura de `visao.quadro`, máscara dos texels usados)"""
    from .visao import quadro
    alt, larg = rgba.shape[:2]
    m, sobre = uv_no_atlas(uv, F, alt, larg)
    r = dict(largura_px=larg, altura_px=alt, uv_usada_pct=round(float(m.mean() * 100), 2), uv_sobreposta_pct=round(sobre, 2), transparente_na_uv_pct=None) | dict.fromkeys(PINTURA)
    if m.any():
        y, x = (np.flatnonzero(m.any(e)) for e in (1, 0))
        s = np.s_[y[0]:y[-1] + 1, x[0]:x[-1] + 1]
        so = np.array(rgba[s])
        r['transparente_na_uv_pct'] = round(float((so[..., 3][m[s]] < 128).mean() * 100), 2)
        so[..., 3] = np.where(m[s] & (so[..., 3] >= 128), 255, 0)
        v = quadro(so)
        r |= {k: v[k] for k in PINTURA}                                             # área, centro e contorno do atlas não dizem nada do personagem
    return r, m


def _detalhe(rgba):
    """Força do detalhe fino por texel: laplaciano da luz, já pesada pelo alfa."""
    import cv2
    c = rgba[..., :3].astype(np.float32) / 255 * (rgba[..., 3:].astype(np.float32) / 255)
    return np.abs(cv2.Laplacian(np.float32(luz(c)), cv2.CV_32F, borderType=cv2.BORDER_REPLICATE))


def perda(original, nova, usado):
    """Atlas RGBA uint8 do mesmo lugar nos dois lados, e os texels que os dois usam. -> dict com as casas da grade em que a nova ficou com menos da metade do detalhe, e o alfa que mudou

    Só olha casa em que o original tinha ao menos metade do detalhe mediano dele e pelo menos 5 % dos texels em uso."""
    import cv2
    alt, larg = (max(GRADE, round(min(a, b, LADO_ATLAS))) for a, b in zip(original.shape[:2], nova.shape[:2]))
    O, N = (cv2.resize(x, (larg, alt), interpolation=cv2.INTER_AREA) for x in (original, nova))
    u = cv2.resize(usado.astype(np.uint8), (larg, alt), interpolation=cv2.INTER_NEAREST) > 0
    r = dict(comparado_px=[larg, alt], usado_pct=round(float(u.mean() * 100), 2), casas=[], detalhe_novo_pct=None, ficou_transparente_pct=None, ficou_opaco_pct=None)
    if not u.any():
        return r
    a, b = _detalhe(O), _detalhe(N)
    C = []
    for j in range(GRADE):
        for i in range(GRADE):
            s = np.s_[j * alt // GRADE:(j + 1) * alt // GRADE, i * larg // GRADE:(i + 1) * larg // GRADE]
            if u[s].mean() >= .05:
                C.append((i, j, float(a[s][u[s]].mean()), float(b[s][u[s]].mean())))
    piso = max(float(np.median([c[2] for c in C])) / 2, 1e-3) if C else 0
    r['casas'] = [dict(coluna=i, linha=j, uv=[i / GRADE, j / GRADE, (i + 1) / GRADE, (j + 1) / GRADE], detalhe_pct=round(y / x * 100, 1)) for i, j, x, y in sorted(C, key=lambda c: c[3] / max(c[2], 1e-9)) if x >= piso and y < x / 2]
    r['detalhe_novo_pct'] = round(float(b[u].mean() / a[u].mean() * 100), 1) if a[u].mean() > 1e-4 else None
    x, y = O[..., 3][u] >= 128, N[..., 3][u] >= 128
    r['ficou_transparente_pct'], r['ficou_opaco_pct'] = round(float((x & ~y).mean() * 100), 2), round(float((~x & y).mean() * 100), 2)
    return r


def _atlas(proj, modelo, lados):
    """[{textura, submeshes, original, nova, igual, uv_igual, perda}] de cada textura que a pose mostra. lados: {'original': (Modelo, submeshes à vista), 'nova': ...}"""
    import cv2
    usa = {}
    tx = proj.cfg['modelo'][modelo]['texturas']
    for lado, (m, vis) in lados.items():
        for k, n in enumerate(m.nomes):
            if vis[k]:
                usa.setdefault(tx.get(n, tx['*']).lower(), {}).setdefault(lado, []).append(k)
    r = []
    for rel, quem in usa.items():
        x, im, mascara, uvs = dict(textura=rel), {}, {}, {}
        for lado, ks in quem.items():
            m = lados[lado][0]
            c = fm.ler_tex(m.pega(rel))
            im[lado] = np.ascontiguousarray(c if c.shape[-1] == 4 else np.dstack([c, np.full(c.shape[:2], 255, np.uint8)]))       # BC1 vem sem alfa: é opaca
            uvs[lado] = m.uv[m.F[np.isin(m.M, ks)]]
            medida, mascara[lado] = pintura_do_atlas(im[lado], m.uv, m.F[np.isin(m.M, ks)])
            x[lado] = dict(submeshes=[m.nomes[k] for k in ks]) | medida
        if len(im) == 2:
            o, n = im['original'], im['nova']
            x['igual'] = o.shape == n.shape and bool((o == n).all())
            x['uv_igual'] = uvs['original'].shape == uvs['nova'].shape and bool(np.allclose(uvs['original'], uvs['nova'], atol=1e-4))
            mo = cv2.resize(mascara['original'].astype(np.uint8), n.shape[1::-1], interpolation=cv2.INTER_NEAREST) > 0
            x['perda'] = None if x['igual'] else perda(o, n, mo & mascara['nova'])
        r.append(x)
    return r


def _mostrar_visao(v):
    from .visao import MEDIDAS as NOMES
    O, N = v['figura']['original'], v['figura']['nova']
    print(f'visão computacional, só indício (uma pose, câmera do jogo)\n{"medida":28s}{"original":>12s}{"nova":>12s}')
    fala = lambda x: 'sem medida' if x is None else f'{x:.4g}'
    for k, (nome, unidade, _) in NOMES.items():
        print(f'{nome:28s}{fala(O[k]):>12s}{fala(N[k]):>12s}  {unidade}')
    for x in v['atlas']:
        p = x.get('perda')
        if p and p['casas']:
            print(f'{Path(x["textura"]).name}: {len(p["casas"])} casas do atlas ({GRADE}x{GRADE}) com menos da metade do detalhe do original; coluna,linha: ' + ' '.join(f'{c["coluna"]},{c["linha"]} ({c["detalhe_pct"]:.0f} %)' for c in p['casas'][:8]) + (' ...' if len(p['casas']) > 8 else '')
                  + ('' if x['uv_igual'] else '. A UV mudou: a mesma casa pode ser outra parte do corpo'))
        if p and (p['ficou_transparente_pct'] or 0) >= 1:
            print(f'{Path(x["textura"]).name}: {p["ficou_transparente_pct"]:.1f} % da área usada era opaca e ficou transparente')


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


def _pose(proj, a):
    """(clipe, quadro) pedido em --pose. Sem ele, o primeiro parado: em repouso a arma aberta entra na conta e o número sai errado."""
    if a.pose:
        clipe, _, q = a.pose.partition(':')
        return clipe, int(q or 0)
    try:
        proj.nome_anim('idle1', a.modelo)
    except SystemExit:
        print('AVISO: este modelo não tem idle1, medido em repouso (bind): peça guardada aparece aberta. Escolha outra pose com --pose CLIPE:QUADRO', file=sys.stderr)
        return 'bind', 0
    return 'idle1', 0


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
    nossas, lados = {}, {}
    clipe, q = _pose(proj, a)
    for lado, orig in (('original', True), ('nova', False)):
        m = Modelo(proj, a.modelo, orig)
        P = m.poses(clipe, [q])
        vis = m.mostra(clipe, [q])
        lados[lado] = m, vis[0]
        o = m.salvar(d / f'{lado}.npz', P, vis)
        X = np.load(o['npz'])['P'][0]
        rodar_blender('render.py', dict(objetos=[o], vistas={'jogo': VISTAS['jogo']}, px=[480, 480], escala=float(max(np.ptp(X[:, 2]) + np.ptp(X[:, 1]), np.ptp(X[:, 0])) * 1.05),
                                        alvos=[((X.min(0) + X.max(0)) / 2).tolist()], saida=str(d / lado), transparente=True), d)
        nossas[lado] = str(d / lado / '0000.png')
    O, N = medir(ler(nossas['original'])), medir(ler(nossas['nova']))
    print(f'{len(R)} campeões da Riot em repouso, câmera do jogo, {ALTURA} px de altura. A sua: {clipe}, quadro {q}\n{"medida":15s}{"Riot: 10 % a 90 %":>20s}{"original":>10s}{"nova":>8s}')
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
    from . import visao as olho
    if motivo := olho.falta():
        print(f'visão computacional indisponível: {motivo}')
    else:
        _visao(proj, a, clipe, q, nossas, fotos, lados)
    if a.exigir and fora:
        sys.exit(1)


def _visao(proj, a, clipe, q, nossas, fotos, lados):
    import cv2
    from .visao import METODO, quadro
    ver = lambda q: quadro(np.array(Image.open(q).convert('RGBA')))
    visao = dict(opencv=cv2.__version__, metodo=METODO, modelo=a.modelo, clipe=clipe, quadro=q, vista='jogo', px=[480, 480], figura={k: ver(x) for k, x in nossas.items()}, referencias={Path(x).stem: ver(x) for x in fotos},
                 atlas=_atlas(proj, a.modelo, lados), limites=LIMITES_VISAO)
    (proj.trabalho / 'estilo_visao.json').write_text(json.dumps(visao, ensure_ascii=False, allow_nan=False, indent=1))
    _mostrar_visao(visao)
