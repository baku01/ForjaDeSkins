"""Partes que `figuras_riot.py` monta em tiras, desenhadas dos arquivos do jogo instalado (só leitura) pelo desenhista da própria Forja.

Saída em .cache/manual/. O fundo é escuro, da cor das figuras. Desenho aproximado: sem luz, bloom nem física do jogo.
"""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from forja import formatos as fm                                             # noqa: E402
from forja import previa_vfx                                                 # noqa: E402
from forja.base import banco, efeitos_pranchas as ep                         # noqa: E402
from forja.formatos import nu, valor, campo                                  # noqa: E402
from forja.previa_vfx import _giro                                           # noqa: E402

IMG = RAIZ / '.cache/manual'
FUNDO = np.array([1, 10, 19]) / 255.
CHAO = np.array([.29, .33, .24]) * .82
OLHO0 = ep.OLHO


def camera(graus):
    """Inclinação da câmera para baixo: 0 = de frente, 56 = a do jogo."""
    a = np.radians(graus)
    o = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]]) if graus != 56 else OLHO0
    ep.OLHO = previa_vfx.OLHO = o


def tela(w, h=None, cor=FUNDO):
    return np.ones((h or w, w, 3)) * cor


def grava(a, nome, corta=False, folga=8):
    a = np.uint8(np.clip(a, 0, 1) * 255 + .5) if a.dtype != np.uint8 else a
    if a.shape[1] > 2.5 * a.shape[0]:  # tira de quadros: tira só o vazio de cima e de baixo
        y = np.flatnonzero((np.abs(a.astype(int) - np.uint8(FUNDO * 255 + .5)).max(-1) > 6).any(1))
        a = a[max(y[0] - folga, 0):y[-1] + folga]
    if corta:
        m = np.abs(a.astype(int) - np.uint8(FUNDO * 255 + .5)).max(-1) > 6
        y, x = np.flatnonzero(m.any(1)), np.flatnonzero(m.any(0))
        a = a[max(y[0] - folga, 0):y[-1] + folga, max(x[0] - folga, 0):x[-1] + folga]
    IMG.mkdir(parents=True, exist_ok=True)
    Image.fromarray(a).save(IMG / f'{nome}.png', optimize=True)
    print(nome, a.shape[1], a.shape[0], flush=True)


def clarear(a, base, k=1.18):
    """O jogo tem luz e aqui não há: sobe um pouco o corpo para ele não sumir no fundo escuro."""
    m = np.abs(a - base).max(-1) > .004
    a[m] = np.clip(a[m] ** .82 * k, 0, 1)
    return a


def corpo(b, q, px, larg, centro=(0, 95, 0), graus=0., cor=FUNDO, clara=True):
    img = tela(2 * px, cor=cor)
    ref = img.copy()
    b.desenhar(img, q, 2 * px, larg, np.array(centro, float), giro=_giro((0, graus, 0)))
    if clara:
        clarear(img, ref)
    return ep._menor(img)


def tira(b, quadros, px, larg, centro=(0, 95, 0), graus=0., faixa=1., cor=FUNDO):
    """Vários quadros lado a lado; faixa = fração da largura de cada quadro que fica."""
    r = []
    for q in quadros:
        a = corpo(b, q, px, larg, centro, graus, cor)
        c = int(px * (1 - faixa) / 2)
        r.append(a[:, c:px - c])
    return np.concatenate(r, 1)


def clipes(ch, skin, como='%'):
    return banco.consultar('SELECT c.clipe, c.categoria, c.anm FROM clipes c JOIN skins s ON s.grafo = c.grafo WHERE s.ch=? AND s.skin=? AND c.clipe LIKE ? AND c.anm IS NOT NULL ORDER BY 1', ch, skin, como)


def fk(b, T, R, S):
    b.W, b.corpos = b.E.fk(T, R, S), {}


def cena(v, b, itens, q, px, larg, centro=(0, 90, 0), onde=(0, 0, 0), graus=0., cor=FUNDO, visto=True):
    """Como efeitos_pranchas.cena, mas sobre a cor do slide. itens = [(sistema, osso, instante em s, deslocamento, voa)]"""
    centro, onde, G = np.array(centro, float), np.array(onde, float), _giro((0, graus, 0))
    img = tela(2 * px, cor=cor)
    ref = img.copy()
    v.fundura = b.desenhar(img, q, 2 * px, larg, centro, onde, G) if b and visto else None
    clarear(img, ref)
    for s, osso, t, desl, voa in itens:
        if t < 0:
            continue
        desl = np.array(desl or (0, 0, 0), float)
        if voa:
            v.quadro(s, t, 2 * px, larg, centro=centro, img=img, onde=desl, voa=True)
            continue

        def lugar(idade, preso, osso=osso, desl=desl):
            R, p = b.osso(osso, q if preso else q - idade * b.fps) if b else (np.eye(3), np.zeros(3))
            return G @ R, G @ p + onde + desl
        v.quadro(s, t, 2 * px, larg, centro=centro, img=img, voa=False, lugar=lugar)
    v.fundura = None
    return ep._menor(img)


def arquivos():
    """O mesmo corpo em quatro arquivos: malha, ossos, clipe, pintura."""
    camera(8)
    px, larg, c = 620, 262, (0, 98, 0)
    G = _giro((0, 28, 0))
    with ep.palco('irelia', 0) as (v, f):
        b = ep.Boneco(f, 'irelia', 0)
        pintura = corpo(b, 0, px, larg, c, 28)
        K = b.corpo(0)
        V = ((b._jogo(K.V) * b.k) @ G.T - np.array(c)) @ ep.OLHO.T
        P = np.c_[V[:, 0] / larg + .5, .5 - V[:, 1] / larg]
        # malha: arestas da frente, na mesma pose
        ref = tela(2 * px)
        z = b.desenhar(ref, 0, 2 * px, larg, np.array(c, float), giro=G)
        im = Image.new('RGB', (2 * px, 2 * px), tuple(int(x * 255 + .5) for x in FUNDO))
        d = ImageDraw.Draw(im)
        T = V[K.F]
        n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        for t in np.flatnonzero(n[:, 2] > 0):
            q = P[K.F[t]] * 2 * px
            m = q.mean(0).astype(int)
            if not (0 <= m[0] < 2 * px and 0 <= m[1] < 2 * px) or V[K.F[t], 2].mean() < z[m[1], m[0]] - 5:
                continue
            k = n[t, 2] / max(np.linalg.norm(n[t]), 1e-9)
            d.polygon([tuple(x) for x in q], fill=(int(6 + 14 * k), int(26 + 46 * k), int(36 + 58 * k)), outline=(10, 150, 150))
        malha = np.asarray(im.resize((px, px), Image.LANCZOS))
        # ossos
        im = Image.fromarray(np.uint8(ep._menor(ref * .22 + FUNDO * .78) * 255)).resize((2 * px, 2 * px))
        d = ImageDraw.Draw(im)
        J = ((b._jogo(b.W[0][:, :3, 3]) * b.k) @ G.T - np.array(c)) @ ep.OLHO.T
        J = np.c_[J[:, 0] / larg + .5, .5 - J[:, 1] / larg] * 2 * px
        usa = set(np.unique(b.E.infl).tolist())
        for i in range(len(b.E)):
            p = int(b.E.pai[i])
            while p >= 0 and p not in usa:                                         # osso sem malha no meio (quadril e perna): liga ao antepassado que tem
                p = int(b.E.pai[p])
            if p < 0 or i not in usa or np.hypot(*(J[i] - J[p])) > 330:                 # mais longe que uma canela: lâmina solta no ar
                continue
            d.line([tuple(J[p]), tuple(J[i])], fill=(200, 155, 60), width=5)
        for i in usa:
            x, y = J[i]
            d.ellipse((x - 6, y - 6, x + 6, y + 6), fill=(240, 230, 210))
        ossos = np.asarray(im.resize((px, px), Image.LANCZOS))
    # clipe: a mesma corrida em vários instantes, um por cima do outro
    with ep.palco('irelia', 0) as (v, f):
        b = ep.Boneco(f, 'irelia', 0, 'Run_Base')
        img = tela(px)
        for q, dx, k in ((0, -92, .28), (4, -46, .42), (8, 0, .62), (12, 50, 1.)):
            a = corpo(b, q, px, 420, (-dx, 98, 0), 70)
            m = np.abs(a - FUNDO).max(-1) > .01
            img[m] = img[m] * (1 - k) + a[m] * k
    for a, n in ((malha, 'arq_malha'), (ossos, 'arq_ossos'), (img, 'arq_clipe'), (pintura, 'arq_pintura')):
        grava(a[:, 90:530] if n != 'arq_clipe' else a, n)


def misturas():
    """Parado -> corrida da Lux: a regra do motor (reta) em cinco instantes."""
    camera(12)
    from forja.base.relatorio import Fonte                                   # noqa: F401  (a regra está lá; aqui só o desenho)
    with ep.palco('lux', 0) as (v, f):
        A, B = ep.Boneco(f, 'lux', 0, 'Idle1'), ep.Boneco(f, 'lux', 0, 'Run')
        from forja.estudo import arquivo_do, folhas
        C = A.F_.grafo()
        le = lambda n: fm.ler_anm(f.arq(arquivo_do(folhas(C, fm.H(n))[0])), A.E.sk)
        (Ta, Ra, Sa, *_), (Tb, Rb, Sb, *_) = le('Idle1'), le('Run')
        r = []
        for w in (0, .25, .5, .75, 1):
            i = int(w * 6)
            a, z = Ra[i], Rb[i]
            z = np.where((a * z).sum(-1, keepdims=True) < 0, -z, z)
            R = a * (1 - w) + z * w
            R /= np.linalg.norm(R, axis=-1, keepdims=True)
            fk(A, (Ta[i] * (1 - w) + Tb[i] * w)[None], R[None], (Sa[i] * (1 - w) + Sb[i] * w)[None])
            r.append(corpo(A, 0, 520, 240, (0, 92, 0), 60)[:, 80:440])
    grava(np.concatenate(r, 1), 'mistura')


def mascara():
    """Máscara da Lux: o peso de cada osso na trilha de cima, pintado no corpo."""
    import json
    camera(8)
    m = banco.consultar("SELECT m.pesos FROM mascaras m JOIN skins s USING(grafo) WHERE s.ch='lux' AND s.skin=15 AND m.mascara='UpperBody'")[0]
    w = np.array(json.loads(m['pesos']), float)
    with ep.palco('lux', 15) as (v, f):
        b = ep.Boneco(f, 'lux', 15, 'Run')
        K = b.corpo(4)
        d = b.cor.ler_malha(f.arq(b.a['skn']))
        ossos = np.where(d['v']['w'] > 0, b.E.infl[np.minimum(d['b'], len(b.E.infl) - 1)], 0)
        w = np.r_[w, np.zeros(max(0, len(b.E) - len(w)))]
        peso = (w[ossos] * d['v']['w']).sum(1)
        print('ossos', len(b.E), 'pesos', len(w), 'parciais', [(b.E.nomes[i], round(float(x), 2)) for i, x in enumerate(w) if .01 < x < .99])
        px, larg, c = 620, 250, np.array((0, 92, 0.))
        G = _giro((0, 55, 0))
        V = (b._jogo(K.V) * b.k) @ G.T
        T = (V - c) @ ep.OLHO.T
        n = np.cross(T[K.F[:, 1]] - T[K.F[:, 0]], T[K.F[:, 2]] - T[K.F[:, 0]])
        luz = .45 + .6 * np.abs(n @ [.35, .45, .82]) / np.maximum(np.linalg.norm(n, axis=1), 1e-9)
        ca = lambda a, t='<f4': np.ascontiguousarray(a, t).tobytes()
        o = np.argsort(T[K.F][:, :, 2].mean(1))
        F = K.F[o]
        A, dono = nu.rasterizar(ca(np.c_[T[:, 0] / larg + .5, .5 - T[:, 1] / larg]), ca(F, '<i4'), ca(np.c_[K.uv, peso]), 3, 2 * px, 0.)
        A, dono = np.frombuffer(A, '<f4').reshape(2 * px, 2 * px, 3), np.frombuffer(dono, '<i4').reshape(2 * px, 2 * px)
        img = tela(2 * px)
        cima, baixo = np.array([.80, .58, .25]), np.array([.04, .47, .55])
        k = np.clip(A[..., 2:3], 0, 1)
        cor = baixo * (1 - k) + cima * k
        s = dono >= 0
        img[s] = np.clip(cor[s] * luz[o][dono[s]][:, None], 0, 1)
    grava(ep._menor(img), 'mascara', True)


def poppy():
    """Poppy, Attack2, de lado. Cada quadro é centrado na horizontal pelo que aparece (o martelo é maior que ela); a altura do chão é a mesma."""
    camera(0)
    px, larg, cela = 1000, 620, 330
    with ep.palco('poppy', 0) as (v, f):
        b, r = ep.Boneco(f, 'poppy', 0, 'Attack2'), []
        for q in (0, 3, 9, 14, 16, 20):
            a = corpo(b, q, px, larg, (0, 150, 0), 90)
            x = np.flatnonzero((np.abs(a - FUNDO).max(-1) > .03).any(0))
            m, w = (x[0] + x[-1]) // 2, px * cela // larg // 2
            r.append(np.pad(a, ((0, 0), (w, w), (0, 0)), 'edge')[:, m:m + 2 * w])
    grava(np.concatenate(r, 1), 'poppy')


def golpe_efeito():
    """Hecarim 7, Attack1: o arco nasce no quadro 8 e o feitiço dispara no 12, exatamente a mediana (4 quadros)."""
    camera(56)
    with ep.palco('hecarim', 7) as (v, f):
        b = ep.Boneco(f, 'hecarim', 7, 'Attack1')
        r = [cena(v, b, [('Hecarim_Skin07_BA1', 'c_buffbone_glb_layout_loc', (q - 8) / b.fps, None, False)], q, 420, 760, (0, 60, 0), graus=20) for q in (4, 8, 9, 10, 12, 16)]
    grava(np.concatenate(r, 1), 'golpe_efeito')


def efeito():
    """Um impacto aberto em camadas, sobre a cor do slide: cada camada sozinha, a pilha e o filme."""
    camera(56)
    ch, skin, nome, larg, _ = ep.ANATOMIA
    with ep.palco(ch, skin) as (v, f):
        E = v.S[nome]
        T = ep.Texturas(f)
        fi = [ep.emissor(e, T) for e in E]
        ordem = [k for _, k in sorted((L['passe'], k) for k, (L, X) in enumerate(fi) if X['desenha'] and not L['desligado'])]
        faz = lambda es, t, px=300: _so(v, nome, es, t, px, larg * .82)
        ts = [.06, .30, .20, .14, .08, .10, .04, .08]
        for i, k in enumerate(ordem):
            grava(faz([E[k]], ts[i]), f'camada_{i + 1}')
        grava(faz(E, .05, 560), 'camada_soma')
        grava(np.concatenate([faz(E, t, 330) for t in (.01, .08, .18, .28, .45, .7)], 1), 'filme')
        # soma contra alfa: a mesma pétala e o mesmo clarão, em chão escuro e em chão claro
        for n, cor in (('escuro', np.array([.05, .09, .13])), ('claro', np.array([.82, .80, .72]))):
            for m, k in (('soma', ordem[6]), ('alfa', ordem[3])):
                grava(_so(v, nome, [E[k]], .06 if m == 'soma' else .14, 330, larg * .7, cor), f'{m}_{n}')


def _so(v, nome, es, t, px, larg, cor=FUNDO):
    guarda = v.S[nome]
    v.S[nome] = es
    try:
        return ep._menor(v.quadro(nome, t, 2 * px, larg, img=tela(2 * px, cor=cor), voa=False))
    finally:
        v.S[nome] = guarda


def papeis():
    """Oito dos doze exemplos de efeitos_pranchas, sem o chão."""
    camera(56)
    for p in ep.PAPEIS:
        nome, _, (ch, skin, s), clipe, q0, osso, t, larg, centro, _, k = p
        if nome not in ('conjuracao', 'golpe', 'missil', 'impacto', 'area', 'indicador', 'rastro', 'aura'):
            continue
        alvo = k.get('alvo')
        with ep.palco(ch, skin) as (v, f), (ep.palco(*alvo) if alvo else ep.nullcontext((None, None))) as (_, g):
            b = ep.Boneco(g or f, *(alvo or (ch, skin)), clipe)
            a = cena(v, b, [(s, osso, t, k.get('desl'), k.get('voa', False))], q0 + t * b.fps, 420, larg, centro, k.get('onde', (0, 0, 0)), k.get('graus', 0))
        grava(a, f'papel_{nome}')


TODAS = (arquivos, misturas, mascara, poppy, golpe_efeito, efeito, papeis)


def parte(nome):
    """Caminho da parte, desenhando todas se ela ainda não existe"""
    if not (IMG / f'{nome}.png').exists():
        for f in TODAS:
            f()
    return IMG / f'{nome}.png'
