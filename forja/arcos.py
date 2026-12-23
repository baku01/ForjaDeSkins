"""O arco de cada parte do corpo, lado a lado com campeões da Riot: tronco, mãos, coxas, joelhos e pés.

Responde "está suave?" do jeito que a pessoa olha: de perfil e de frente, quanto a parte VARRE, a que velocidade e com que tranco. Nasceu de quatro corridas rejeitadas que passavam nas medidas por osso:
o tronco varria 59 graus por passo (Riot: 1 a 16), a mão corria num trilho e o joelho nunca esticava. Só ossos, sem malha: a Riot inteira cabe em um minuto.
"""
import collections, json, re, tempfile
from pathlib import Path
import numpy as np
from . import folhas, formatos as fm
from .esqueleto import Esqueleto, suavizar
from .projeto import CACHE

REGUA = CACHE / 'arcos.json'
NOMES = dict(quadril=('pelvis', 'c_pelvis', 'hips?', 'c_hips?', 'rootupper', 'c_root', 'root'), pescoco=('neck1?', 'c_neck1?', 'head', 'c_head'), cabeca=('head', 'c_head'),
             ombro=('{}_shoulder', '{}_upperarm', '{}_uparm', '{}_arm'), cotovelo=('{}_elbow', '{}_forearm', '{}_lowerarm'), mao=('{}_hand', '{}_wrist'),
             coxa=('{}_hip', '{}_thigh', '{}_upleg', '{}_upperleg', '{}_leg', '{}_kneeupper'), joelho=('{}_kneelower', '{}_knee', '{}_calf', '{}_lowerleg', '{}_shin'), pe=('{}_foot', '{}_ankle'),
             dedo=('{}_toe[s1]?', '{}_ball', '{}_toebase', '{}_toe_1'))
PARTES = ('tronco', 'mao', 'coxa', 'joelho', 'pe', 'quadril')
DIZ = dict(arco='varre, graus', vel='velocidade, graus/s', acel='tranco, graus/s2', frente='abre e fecha, % da altura', caminho='caminho por s, % da altura', lado='vai de lado, % da altura', sobe='sobe e desce, % da altura',
           gira='gira, graus', torce='torce contra os ombros, graus', bamboleia='bamboleia, graus', torcevel='torção, graus/s')


def achar(E):
    """{parte: índice} pelos nomes que a Riot usa; as de par vêm como 'mao_l'. None se faltar tronco, braço ou perna."""
    N = [n.lower() for n in E.nomes]
    um = lambda ps: next((i for p in ps for i, n in enumerate(N) if re.fullmatch(p, n)), None)
    r = {}
    for k, ps in NOMES.items():
        if '{}' in ps[0]:
            r.update({f'{k}_{l}': um([p.format(l) for p in ps]) for l in 'lr'})
        else:
            r[k] = um(ps)
    return r if all(v is not None for k, v in r.items() if not k.startswith('dedo')) else None


def _passa(d, fps, ciclo):
    """Direção (n,3) -> arco (o maior afastamento entre dois quadros), velocidade e aceleração angulares, p95. Vetor, não ângulo: a mão acima da cabeça não faz a conta girar."""
    d = d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
    e = d[::max(1, len(d) // 60)]
    arco = np.degrees(np.arccos(np.clip((e @ e.T).min(), -1, 1)))
    f = lambda x: (np.gradient(np.r_[x[-3:-1], x, x[1:3]], axis=0)[2:-2] if ciclo else np.gradient(x, axis=0)) * fps
    v = f(d)
    return dict(arco=float(arco), vel=float(np.degrees(np.percentile(np.linalg.norm(v, axis=1), 95))), acel=float(np.degrees(np.percentile(np.linalg.norm(f(v), axis=1), 95))))


def medir(E, W, fps, ciclo=None):
    """{parte: {arco, vel, acel...}}, a média dos dois lados. Mão medida em volta do ombro e no referencial do tronco; coxa e pé no mundo, sem o giro do corpo."""
    o = achar(E)
    if o is None or len(W) < 6:
        return None
    if ciclo is None:
        ciclo = bool(np.abs(W[0, :, :3, 3] - W[-1, :, :3, 3]).max() < .02)
    alt = float(E.bind[o['cabeca'], 2, 3])
    p = {k: np.stack([suavizar(W[:, i, j, 3], .7, ciclo) for j in range(3)], 1) for k, i in o.items() if i is not None}
    q = p['coxa_l'] - p['coxa_r']                                                       # tira o giro do corpo: a frente é sempre a do quadril
    a = suavizar(np.unwrap(np.arctan2(q[:, 1], q[:, 0])), 2, ciclo)
    c, s = np.cos(-a), np.sin(-a)
    p = {k: np.stack([c * (x - p['quadril'])[:, 0] - s * (x - p['quadril'])[:, 1], s * (x - p['quadril'])[:, 0] + c * (x - p['quadril'])[:, 1], x[:, 2]], 1) for k, x in p.items()}
    t = p['pescoco'] - p['quadril']
    r = {'tronco': _passa(t, fps, ciclo)}
    i = np.arctan2(-t[:, 1], t[:, 2])
    r['tronco'].update(inclina=float(np.degrees(np.median(i))))
    r['quadril'] = _quadril({k: np.stack([suavizar(W[:, i, j, 3], .7, ciclo) for j in range(3)], 1) for k, i in o.items() if k[:-2] in ('coxa', 'ombro') or k == 'quadril'}, alt, fps)
    for k in PARTES[1:5]:
        L = []
        for l, sg in (('l', 1), ('r', -1)):
            if k == 'mao':
                d = p[f'mao_{l}'] - p[f'ombro_{l}']
                d = np.stack([d[:, 0], np.cos(i) * d[:, 1] + np.sin(i) * d[:, 2], -np.sin(i) * d[:, 1] + np.cos(i) * d[:, 2]], 1)      # deita o mundo junto com o tronco
                x = _passa(d, fps, ciclo)
                u = np.clip(p[f'mao_{l}'][:, 2] / np.where(np.abs(t[:, 2]) < .05, .05, t[:, 2]), 0, 1)
                x.update(frente=float(np.ptp(sg * (p[f'mao_{l}'][:, 0] - t[:, 0] * u)) / alt * 100), caminho=float(np.linalg.norm(np.diff(d, axis=0), axis=1).sum() / alt * 100 / ((len(d) - 1) / fps)))
            elif k == 'coxa':
                x = _passa(p[f'joelho_{l}'] - p[f'coxa_{l}'], fps, ciclo)
            elif k == 'joelho':
                a1, a2 = p[f'joelho_{l}'] - p[f'coxa_{l}'], p[f'pe_{l}'] - p[f'joelho_{l}']
                b = np.arccos(np.clip((a1 * a2).sum(1) / np.maximum(np.linalg.norm(a1, axis=1) * np.linalg.norm(a2, axis=1), 1e-9), -1, 1))
                x = _passa(np.stack([np.cos(b), np.sin(b), 0 * b], 1), fps, ciclo)
                x['estica'] = float(np.degrees(b.min()))
            else:
                if f'dedo_{l}' not in p:
                    continue
                x = _passa(p[f'dedo_{l}'] - p[f'pe_{l}'], fps, ciclo)
            L.append(x)
        if L:
            r[k] = {m: float(np.mean([x[m] for x in L])) for m in L[0]}
    return r


def _quadril(p, alt, fps):
    """O balanço que nasce no quadril: quanto ele viaja, gira, bamboleia (um lado sobe) e torce contra os ombros. Dança com isto parado é tronco dobrando em cima de um poste."""
    q, h, s = p['quadril'] / alt * 100, p['coxa_l'] - p['coxa_r'], p['ombro_l'] - p['ombro_r']
    yh, ys = (np.degrees(np.unwrap(np.arctan2(x[:, 1], x[:, 0]))) for x in (h, s))
    rola = np.degrees(np.arctan2(h[:, 2], np.linalg.norm(h[:, :2], axis=1)))
    d = ys - yh
    d = d - 360 * np.round(np.median(d) / 360)
    return dict(lado=float(np.ptp(q[:, 0])), sobe=float(np.ptp(q[:, 2])), caminho=float(np.linalg.norm(np.diff(q, axis=0), axis=1).sum() / ((len(q) - 1) / fps)), gira=float(min(np.ptp(yh), 360)),
                bamboleia=float(np.ptp(rola)), torce=float(min(np.ptp(d), 360)), torcevel=float(np.percentile(np.abs(np.gradient(d)), 95) * fps))


def _riot(ch):
    from . import estudo as e
    r = []
    try:
        with tempfile.TemporaryDirectory(prefix='arcos_') as d:
            w = fm.Wad(e.campeoes()[ch])
            b = fm.Bin(w.ler(f'data/characters/{ch}/skins/skin0.bin'))
            sk = next(fm.valor(f, 'skeleton') for x in b.entradas for f in fm.percorrer(x) if f.hash == fm.H('skinMeshProperties'))
            a = Path(d) / 'a'

            def pega(rel):
                a.write_bytes(w.ler(rel if isinstance(rel, int) else rel.lower()))
                return a
            E = Esqueleto(pega(sk))
            if achar(E) is None:
                return []
            cl, _ = e.grafo_de(w, ch, 0)
            cat, feito = {}, set()
            for h in cl:
                f = next((e.arquivo_do(c) for c in e.folhas(cl, h)[:1]), None)
                if f is None or f in feito:
                    continue
                feito.add(f)
                try:
                    T, R, S, fps, _ = fm.ler_anm(pega(f), E.sk)
                    x = medir(E, E.fk(T, R, S), fps) if 8 <= len(T) <= 500 else None
                except (KeyError, ValueError, IndexError):
                    continue
                if x:
                    r.append(dict(ch=ch, clipe=e.nome(h), cat=e.categoria_do(cl, h, cat), **x))
    except (KeyError, StopIteration, ValueError, AttributeError, TypeError, IndexError):
        pass
    return r


def regua(refaz=False):
    """Todos os clipes da skin padrão de todos os campeões bípedes. Feita uma vez."""
    from . import estudo as e
    from .projeto import paralelo
    if refaz or not REGUA.exists():
        REGUA.parent.mkdir(exist_ok=True)
        REGUA.write_text(json.dumps([x for l in paralelo([(_riot, c) for c in e.campeoes()], 3) for x in l]))
    return json.loads(REGUA.read_text())


def faixa(R, cat):
    """{(parte, medida): (p10, p50, p90)}, um valor por campeão (a mediana dos clipes dele)."""
    por = collections.defaultdict(lambda: collections.defaultdict(list))
    for x in R:
        if x['cat'] == cat:
            for k in PARTES:
                for m, v in x.get(k, {}).items():
                    por[k, m][x['ch']].append(v)
    return {k: tuple(np.percentile([np.median(v) for v in d.values()], [10, 50, 90])) for k, d in por.items() if len(d) > 9}


def comando(proj, a):
    """./f arcos: cada clipe contra a faixa da Riot na mesma categoria. Só mostra o que está fora, do pior para o melhor (--tudo: tudo)."""
    from . import estudo as e
    from .percepcao import _modelo
    if a.pes:
        return folha_dos_pes(proj, a.clipes, ['Riot=riot', f'nosso={a.versao}'], a.pes)
    R = regua(a.refazer)
    m = _modelo(proj, a.versao)
    n0 = _modelo(proj, 'riot') if a.original else None
    todos = [n.split('_', 2)[-1] if a.prefixo is None else n.removeprefix(a.prefixo) for n in proj.anims('principal')]
    fora = []
    for c in a.clipes or todos:
        cat = e.categoria(c)
        F = faixa(R, cat)
        try:
            x = medir(m.E, m.matrizes(c) @ m.E.bind, 30.)
            o = medir(n0.E, n0.matrizes(c) @ n0.E.bind, 30.) if n0 else None
        except (KeyError, FileNotFoundError, SystemExit):
            continue
        for (k, q), (lo, md, hi) in F.items():
            if x and k in x and q in x[k]:
                v = x[k][q]
                z = np.log2(max(v, 1e-3) / max(hi, 1e-3)) if v > hi else (-np.log2(max(v, 1e-3) / max(lo, 1e-3)) if v < lo else 0.)
                if q in ('inclina', 'estica'):
                    z = max(0, v - hi, lo - v) / 25.
                fora.append((z, c, cat, k, q, v, lo, md, hi, o[k][q] if o and k in o else np.nan))
    fora.sort(key=lambda x: -x[0])
    nota = collections.defaultdict(list)
    for z, c, *_ in fora:
        nota[c].append(z)
    print(f'{"clipe":28}{"categoria":18}{"parte":8}{"medida":28}{"nosso":>8}{"p10":>8}{"p50":>8}{"p90":>8}{"original":>10}')
    for z, c, cat, k, q, v, lo, md, hi, o in fora[:None if a.tudo else a.mostrar]:
        if z > 0 or a.tudo:
            print(f'{c:28}{cat:18}{k:8}{DIZ.get(q, q):28}{v:8.0f}{lo:8.0f}{md:8.0f}{hi:8.0f}{o:10.0f}' + ('' if z == 0 else f'   {"ACIMA" if v > hi else "abaixo"} x{2 ** z:.1f}' if q not in ('inclina', 'estica') else '   fora'))
    print('dentro da faixa:', f'{np.mean([z <= 0 for z, *_ in fora]) * 100:.0f}% de {len(fora)} medidas;', 'piores clipes:', ', '.join(f'{c} {np.mean(np.array(z) > 0) * 100:.0f}%' for c, z in sorted(nota.items(), key=lambda x: -np.sum(x[1]))[:10]))


def pes(E, W):
    """O caminho de cada pé no mundo, por quadro. {'l': {cima (n,2), alto, sola, rumo, passo}} em cm e graus.
    alto: do dedão (é ele que toca o chão); sola: 0 = chapada, + = ponta para baixo; rumo: para onde a ponta aponta vista de cima (0 = frente do clipe, + = esquerda); passo: cm por quadro."""
    o, r = achar(E), {}
    for l in 'lr':
        p, d = W[:, o[f'pe_{l}'], :3, 3], W[:, o[f'dedo_{l}'], :3, 3]
        v0 = (E.bind[o[f'dedo_{l}'], :3, 3] - E.bind[o[f'pe_{l}'], :3, 3]) * [1, 1, 0]
        R = W[:, o[f'pe_{l}'], :3, :3] @ np.linalg.inv(E.bind[o[f'pe_{l}'], :3, :3])          # pela rotação do osso: pela direção do dedo, o pé que gira rápido e o que passa da vertical se confundem
        f, z = R @ (v0 / np.linalg.norm(v0)), R[:, :, 2]
        t = np.unwrap(np.arctan2(-f[:, 2], z[:, 2]))
        u = f[:, :2] * np.cos(t)[:, None] + z[:, :2] * np.sin(t)[:, None]
        t, rumo = np.degrees(t), np.degrees(np.unwrap(np.arctan2(u[:, 0], -u[:, 1])))
        r[l] = dict(cima=p[:, :2] * 100, alto=(d[:, 2] - E.bind[o[f'dedo_{l}'], 2, 3]) * 100, sola=t, rumo=rumo, passo=np.r_[0, np.linalg.norm(np.diff(p, axis=0), axis=1)] * 100)
    return r


def folha_dos_pes(proj, clipes, versoes, saida):
    """./f arcos --pes: tabela por quadro e o desenho: em cima o caminho visto de cima, embaixo altura e ângulo da sola. Uma coluna por pé; cada versão com uma cor."""
    from PIL import Image, ImageDraw, ImageFont
    from .percepcao import _modelo
    COR, L, H, FT = ((255, 196, 70), (90, 190, 255), (255, 120, 200)), 620, (560, 230, 230), lambda k: ImageFont.load_default(size=k)
    D = []
    for v in versoes:
        rot, _, pasta = v.rpartition('=')
        m = _modelo(proj, pasta)
        W = np.concatenate([(m.matrizes(c) @ m.E.bind) for c in clipes])
        D.append((rot or pasta, pes(m.E, W)))
    im = Image.new('RGB', (2 * L, sum(H) + 46), (26, 30, 34))
    d = ImageDraw.Draw(im)
    escreve = lambda onde, txt, **k: d.text(onde, folhas.limpo(txt), **k)
    for k, (rot, _) in enumerate(D):
        escreve((14 + 260 * k, 10), rot, fill=COR[k], font=FT(22))
    for c, l in enumerate('lr'):
        x0 = c * L
        escreve((x0 + 14, 50), f'pé {"esquerdo" if l == "l" else "direito"}: visto de cima (cm, número = quadro)', fill=(220, 225, 230), font=FT(16))
        A = np.concatenate([x[l]['cima'] for _, x in D] + [[[0, 0]]])
        cx, esc = (A.max(0) + A.min(0)) / 2, min((L - 90) / max(1, np.ptp(A[:, 0])), (H[0] - 110) / max(1, np.ptp(A[:, 1])))
        px = lambda q: (x0 + L / 2 + (q[0] - cx[0]) * esc, 46 + 24 + H[0] / 2 + (q[1] - cx[1]) * esc)
        z = px((0, 0))
        d.line((z[0] - 9, z[1], z[0] + 9, z[1]), fill=(120, 126, 132)); d.line((z[0], z[1] - 9, z[0], z[1] + 9), fill=(120, 126, 132))
        for k, (_, x) in enumerate(D):
            P = [px(q) for q in x[l]['cima']]
            d.line(P, fill=COR[k], width=2)
            for i, (a, b) in enumerate(P):
                g, chao = np.radians(x[l]['rumo'][i]), x[l]['alto'][i] < 4
                d.line((a, b, a + 24 * np.sin(g), b - 24 * np.cos(g)), fill=COR[k], width=1)          # y do mundo cresce para baixo na imagem: a frente (-y) fica em cima
                d.ellipse((a - 5, b - 5, a + 5, b + 5), fill=COR[k] if chao else (26, 30, 34), outline=COR[k], width=2)
                if i < 9 or i % 4 == 0:
                    d.text((a + 6, b + 2), str(i), fill=COR[k], font=FT(13))
        for j, (campo, dz) in enumerate((('alto', 'altura do dedão, cm'), ('sola', 'ângulo da sola, graus (+ = ponta para baixo)'))):
            y0 = 46 + H[0] + j * H[1]
            V = np.concatenate([x[l][campo] for _, x in D] + [[0]])
            f = lambda i, v, n: (x0 + 46 + i * (L - 70) / max(1, n - 1), y0 + H[1] - 14 - (v - V.min()) / max(1e-6, np.ptp(V)) * (H[1] - 48))
            escreve((x0 + 14, y0 + 4), dz, fill=(220, 225, 230), font=FT(16))
            for t in (V.min(), 0, V.max()):
                y = f(0, t, 2)[1]
                d.line((x0 + 46, y, x0 + L - 24, y), fill=(60, 66, 72)); d.text((x0 + 8, y - 8), f'{t:.0f}', fill=(150, 156, 162), font=FT(13))
            for k, (_, x) in enumerate(D):
                n = len(x[l][campo])
                d.line([f(i, v, n) for i, v in enumerate(x[l][campo])], fill=COR[k], width=3)
    for rot, x in D:
        for l in 'lr':
            y = x[l]
            print(f'{rot:10} pé {"esq" if l == "l" else "dir"}  caminho {y["passo"].sum():4.0f} cm  pico {y["passo"].max():3.0f} cm/quadro (q{y["passo"].argmax()})  sobe {np.ptp(y["alto"]):3.0f} cm  sola {y["sola"].min():4.0f} a {y["sola"].max():3.0f}  gira {np.ptp(y["rumo"]):4.0f}')
            for k in ('alto', 'sola', 'rumo', 'passo'):
                print(f'    {k:6}', ' '.join(f'{v:4.0f}' for v in y[k][:24]))
    folhas.gravar(saida, [im])
