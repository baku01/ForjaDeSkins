"""Raio-X do modelo original: o que existe antes de mudar qualquer coisa."""
from collections import Counter
import numpy as np
from . import formatos as fm
from .esqueleto import Esqueleto, para_interno

# hashes de BIN mais úteis, para não exigir o dicionário completo
def nomes_bin(*alvos):
    from .projeto import hashes
    alvos, achados = {f'{x:08x}': x for x in alvos if x}, {}
    for arq in ('hashes.binfields.txt', 'hashes.bintypes.txt', 'hashes.binentries.txt', 'hashes.binhashes.txt'):
        p = hashes(arq, baixar=False)
        if p.exists() and alvos:
            with open(p, encoding='utf8') as f:
                for l in f:
                    h, _, n = l.rstrip('\n').partition(' ')
                    if h in alvos:
                        achados.setdefault(alvos[h], n)
    return achados


def textos(o):
    """Strings guardadas em qualquer profundidade."""
    for x in fm.percorrer(o):
        if isinstance(x.dado, str):
            yield x.dado
        elif isinstance(x.dado, list):
            for i in x.dado:
                for y in (i if isinstance(i, tuple) else (i,)):
                    if isinstance(y, str):
                        yield y


def materiais(proj, modelo):
    """skinMeshProperties do BIN: textura padrão, overrides e submeshes escondidos."""
    p = proj.orig(proj.rel(modelo, 'bin'))
    b = fm.ler_bin(p)
    for e in b.entradas:
        smp = fm.campo(e, 'skinMeshProperties')
        if smp is None:
            continue
        r = dict(textura=fm.valor(smp, 'texture'), escala=fm.valor(smp, 'skinScale'),
                 esconder=fm.valor(smp, 'initialSubmeshToHide'), overrides=[])
        for m in fm.valor(smp, 'materialOverride', []) or []:
            r['overrides'].append({k: fm.valor(m, k) for k in ('submesh', 'texture', 'material')})
        return r
    return {}


def inspecionar(proj, a):
    skn = fm.ler_skn(proj.orig(proj.rel(a.modelo, 'skn')))
    E = Esqueleto(proj.orig(proj.rel(a.modelo, 'skl')))
    v = skn['v']
    P = para_interno(v['p'])
    print(f"SKN {len(v)} vértices, {len(skn['idx']) // 3} triângulos, {v.dtype.itemsize} B/vértice; "
          f"caixa {P.min(0).round(2)} a {P.max(0).round(2)} m (x esquerda, y costas, z cima)")
    dom = E.infl[v['b'][np.arange(len(v)), v['w'].argmax(1)]]
    for nome, v0, nv, i0, ni in skn['subs']:
        q, uv = P[v0:v0 + nv], v['uv'][v0:v0 + nv]
        top = ', '.join(f'{E.nomes[k]}:{c}' for k, c in Counter(dom[v0:v0 + nv].tolist()).most_common(6))
        print(f'  {nome:18s} v={nv:5d} t={ni // 3:5d} z {q[:, 2].min():.2f}..{q[:, 2].max():.2f} '
              f'uv {uv.min(0).round(2)}..{uv.max(0).round(2)} | {top}')
    print(f'SKL {len(E)} ossos, {len(E.infl)} influências')
    m = materiais(proj, a.modelo)
    print('BIN', {k: x for k, x in m.items() if k != 'overrides'})
    for o in m.get('overrides', []):
        print('  override', o)
    if a.ossos:
        filhos = {i: [j for j in range(len(E)) if E.pai[j] == i] for i in range(-1, len(E))}
        cont = Counter(dom.tolist())

        def ramo(i, n):
            print(f"{'  ' * n}{i:3d} {E.nomes[i]}  {E.bind[i, :3, 3].round(2).tolist()}" + (f'  [{cont[i]} v]' if cont[i] else ''))
            for j in filhos[i]:
                ramo(j, n + 1)
        for r in filhos[-1]:
            ramo(r, 0)
    print('ANIMAÇÕES')
    for nome, rel in proj.anims(a.modelo).items():
        T, R, S, fps, tem = fm.ler_anm(proj.orig(rel), E.sk)
        fecha = np.abs((R[0] * R[-1]).sum(-1)).min() > .9995
        print(f"  {nome:44s} {len(T):4d} quadros {fps:.0f} fps, {tem.sum():3d} trilhas{'  ciclo' if fecha else ''}")
    if a.eventos:
        eventos(proj, a.modelo)
    if a.uv:
        desenhar_uv(proj, a.modelo, skn)


def eventos(proj, modelo):
    """Lista clipes do grafo de animação e os eventos que dependem do quadro."""
    b = fm.ler_bin(proj.orig(proj.rel(modelo, 'bin_anim')))
    dic = nomes_bin(*{x.hash for e in b.entradas for x in fm.percorrer(e) if getattr(x, 'hash', None)},
                    *{x.classe for e in b.entradas for x in fm.percorrer(e) if getattr(x, 'classe', None)},
                    *{k for e in b.entradas for k in _chaves(e)})
    try:                                                               # a chave do efeito vira o nome do sistema de partículas
        from .previa_vfx import Previa
        filhos = Previa(proj, True).filhos
        efeito = lambda k: s if isinstance(s := filhos.get(filhos.get(k), filhos.get(k)), str) else dic.get(k, k)
    except (KeyError, FileNotFoundError, StopIteration):
        efeito = lambda k: dic.get(k, k)
    for e in b.entradas:
        mapa = fm.campo(e, 'mClipDataMap')
        if mapa is None:
            continue
        for k, clip in sorted(mapa.dado, key=lambda x: str(dic.get(x[0], x[0]))):
            anm = [t for t in textos(clip) if t.lower().endswith('.anm')]
            print(' ', dic.get(k, k), '|', dic.get(clip.classe, clip.classe), '|', *(t.split('/')[-1] for t in anm))
            for ev_k, ev in fm.valor(clip, 'mEventDataMap', []) or []:
                nums = {dic.get(c.hash, c.hash): efeito(c.dado) if c.hash == fm.H('mEffectKey') else c.dado for c in ev.dado or [] if isinstance(c.dado, (int, float, str)) and c.dado != ''}
                print('      ', dic.get(ev.classe, ev.classe), nums)


def _chaves(o):
    for x in fm.percorrer(o):
        if isinstance(x.dado, list):
            for i in x.dado:
                if isinstance(i, tuple) and isinstance(i[0], int):
                    yield i[0]


def desenhar_uv(proj, modelo, skn):
    """Um PNG por submesh com as arestas da UV sobre a textura, para saber o que se pinta."""
    from PIL import Image, ImageDraw
    d = proj.trabalho / 'uv'
    d.mkdir(exist_ok=True)
    tx = proj.cfg['modelo'][modelo]['texturas']
    for nome, v0, nv, i0, ni in skn['subs']:
        im = Image.fromarray(fm.ler_tex(proj.orig(tx.get(nome, tx['*'])))[..., :3]).resize((1536, 1536))
        dr = ImageDraw.Draw(im)
        for t in (skn['v']['uv'][skn['idx'][i0:i0 + ni]] * 1536).reshape(-1, 3, 2):
            dr.line([tuple(p) for p in [*t, t[0]]], fill=(0, 255, 140), width=1)
        im.save(d / f'{modelo}_{nome}.png')
    print('UV desenhada, uma imagem por submesh. Abra:\n' + '\n'.join(f'  {x.resolve()}' for x in sorted(d.glob(f'{modelo}_*.png'))))
