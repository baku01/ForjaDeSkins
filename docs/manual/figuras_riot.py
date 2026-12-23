"""Figuras do manual com modelos da Riot, desenhadas do jogo instalado (só leitura) pelo desenhista da Forja.

    .venv/bin/python docs/manual/figuras_riot.py [nomes]               (da raiz do projeto; sem nomes, faz todas)
    .venv/bin/python docs/manual/figuras_riot.py exemplo PASTA         (as do capítulo 12, de um projeto montado como o capítulo ensina)

Saída em docs/manual/img/, que não vai para repositório: são modelos da Riot. O desenho não tem a luz, o brilho nem a física do jogo.
"""
import shutil
import subprocess
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(RAIZ))
import cenas_riot as I                                                       # noqa: E402  (câmera, corpo, tira)
from forja.base import efeitos_pranchas as ep                                # noqa: E402
from forja.previa_vfx import _giro                                           # noqa: E402

IMG = AQUI / 'img'
CLARO, OURO, CIANO, VERDE = (236, 230, 214), (232, 178, 74), (90, 190, 235), (110, 220, 150)


def letra(t):
    """Fonte com acento: a que vem no pillow não tem ã, ç nem é."""
    for f in ('/System/Library/Fonts/Helvetica.ttc', 'C:/Windows/Fonts/arial.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
        if Path(f).exists():
            return ImageFont.truetype(f, t)
    return ImageFont.load_default(t)


def im(a):
    return Image.fromarray(np.uint8(np.clip(a, 0, 1) * 255 + .5)) if a.dtype != np.uint8 else Image.fromarray(a)


def aparar(quadros, folga=10):
    """Corta o vazio de cima e de baixo, igual em todos."""
    m = np.zeros(quadros[0].shape[0], bool)
    for a in quadros:
        m |= (np.abs(a - I.FUNDO).max(-1) > .025).any(1)
    y = np.flatnonzero(m)
    return [a[max(y[0] - folga, 0):y[-1] + folga] for a in quadros]


def faixa(quadros, rotulos=None, t=17):
    """Quadros lado a lado, com um rótulo embaixo de cada um (linhas separadas por |)."""
    W, h = sum(a.shape[1] for a in quadros), quadros[0].shape[0]
    n = max((r.count('|') + 1 for r in rotulos), default=0) if rotulos else 0
    out = Image.new('RGB', (W, h + n * (t + 6) + (12 if n else 0)), tuple(int(x * 255 + .5) for x in I.FUNDO))
    d, x = ImageDraw.Draw(out), 0
    for k, a in enumerate(quadros):
        out.paste(im(a), (x, 0))
        if rotulos:
            for j, l in enumerate(rotulos[k].split('|')):
                d.text((x + a.shape[1] / 2, h + 4 + j * (t + 6)), l, fill=OURO if j == 0 else CLARO, font=letra(t), anchor='ma')
        x += a.shape[1]
    return out


def pilha(ims, folga=10):
    W = max(i.width for i in ims)
    out = Image.new('RGB', (W, sum(i.height for i in ims) + folga * (len(ims) - 1)), tuple(int(x * 255 + .5) for x in I.FUNDO))
    y = 0
    for i in ims:
        out.paste(i, ((W - i.width) // 2, y))
        y += i.height + folga
    return out


def grava(i, nome):
    IMG.mkdir(exist_ok=True)
    i.save(IMG / f'{nome}.png', optimize=True)
    print(nome, i.width, i.height, flush=True)


def quadros(ch, clipe, qs, larg, graus=60, cam=12, px=260, meio=1., alto=.38, dx=0., skin=0):
    I.camera(cam)
    with ep.palco(ch, skin) as (v, f):
        b = ep.Boneco(f, ch, skin, clipe)
        r = []
        for q in qs:
            a = I.corpo(b, q, px, larg, (dx, larg * alto, 0), graus)
            c = int(px * (1 - meio) / 2)
            r.append(a[:, c:px - c])
        return r


def linha(nome, ch, clipe, itens, larg, **k):
    grava(faixa(aparar(quadros(ch, clipe, [q for q, _ in itens], larg, **k)), [f'quadro {q}|{r}' if r else f'quadro {q}' for q, r in itens]), nome)


def projeta(b, V, larg, centro, graus, px):
    """ponto(s) do mundo da Forja -> pixel do quadro"""
    T = ((b._jogo(np.asarray(V, float)) * b.k) @ _giro((0, graus, 0)).T - np.array(centro, float)) @ ep.OLHO.T
    return np.stack([T[..., 0] / larg + .5, .5 - T[..., 1] / larg], -1) * px


# ------------------------------------------------------------------ figuras
def pose_a_pose():
    linha('r_ataque_darius', 'darius', 'Attack1', ((0, 'preparo'), (4, 'abre tudo'), (6, 'quase para'), (8, 'batida'), (12, 'passa'), (15, 'segura'), (27, 'volta')), 420, px=250, meio=.92, dx=8)


def pesado_e_leve():
    a = quadros('nautilus', 'Attack1', (0, 5, 10, 15, 18, 20, 34), 820, px=250, alto=.3, dx=70)
    b = quadros('fizz', 'Attack1', (0, 3, 6, 8, 10, 13, 20), 400, px=250, alto=.22, dx=20)
    grava(pilha([faixa(aparar(a), [f'quadro {q}' for q in (0, 5, 10, 15, 18, 20, 34)]), faixa(aparar(b), [f'quadro {q}' for q in (0, 3, 6, 8, 10, 13, 20)])]), 'r_peso')


def corrida_quatro():
    linha('r_corrida_garen', 'garen', 'Run_Base', ((5, 'contato'), (7, 'descida'), (10, 'passagem'), (13, 'subida'), (19, 'contato, outro pé')), 440, graus=90, px=330, meio=.84, cam=8, alto=.27, dx=30)


def corridas():
    L = []
    for ch, cl, qs, larg, alto in (('illaoi', 'Run_Base', (0, 4, 8, 11, 15, 19, 23, 27), 380, .36), ('teemo', 'Run_Base', (0, 2, 5, 7, 10, 12, 15, 17), 240, .3), ('nautilus', 'Run', (0, 4, 7, 11, 14, 18, 21, 25), 600, .42)):
        L.append(faixa(aparar(quadros(ch, cl, qs, larg, graus=90, px=200, alto=alto))))
    grava(pilha(L, 16), 'r_corridas')


def corrida_rapida():
    L = []
    for cl, qs in (('Run_Base', (0, 4, 8, 12, 16, 20)), ('Run_Haste', (0, 4, 8, 12, 16, 20))):
        L.append(faixa(aparar(quadros('ekko', cl, qs, 330, graus=90, px=260, alto=.36, dx=5)), [f'{cl}, quadro {q}' for q in qs], 15))
    grava(pilha(L, 12), 'r_rapida')


def anda_parado():
    linha('r_parada', 'ezreal', 'Run_To_Idle', ((0, 'no ar, correndo'), (5, 'pé trava'), (10, 'bacia desce'), (15, 'mais fundo'), (45, 'levanta'), (60, 'arruma o cabelo'), (118, 'parado')), 260, px=250, meio=.75, alto=.38)


def magia():
    linha('r_magia', 'ezreal', 'Spell1', ((0, 'encolhe'), (1, 'vira o ombro'), (2, 'dispara'), (4, 'passa'), (8, 'segura'), (10, 'recolhe'), (12, 'gira')), 300, px=250, meio=.85, alto=.33)


def caudas():
    linha('r_caudas', 'ahri', 'Attack1_ToIdle', ((0, ''), (3, ''), (6, ''), (9, ''), (13, ''), (18, ''), (26, '')), 380, px=250, alto=.3, dx=-20)


def asas():
    linha('r_asas', 'anivia', 'Run', ((0, ''), (3, ''), (5, ''), (8, ''), (11, ''), (14, ''), (17, '')), 520, graus=20, px=250, alto=.36)


def tranca():
    linha('r_tranca', 'leesin', 'Spell4', ((0, 'encara'), (1, 'gira'), (3, 'sobe'), (5, 'encolhe'), (7, 'abre'), (9, 'chute')), 440, px=290, alto=.36, dx=20)


def morte():
    linha('r_morte', 'garen', 'death', ((0, 'leva o golpe'), (5, 'larga a espada'), (20, 'bambeia'), (34, 'o joelho cede'), (39, 'cai'), (50, 'chão'), (120, 'quieto')), 400, px=250, meio=.92, alto=.3, dx=10)


def emote():
    linha('r_emote', 'fizz', 'Dance', ((0, ''), (8, ''), (15, ''), (24, ''), (29, ''), (34, ''), (39, '')), 290, graus=30, px=250, alto=.3)


def pinta(b, q, valor, px, larg, centro, graus, baixo=(.10, .16, .22), alto=(1., .62, .2)):
    """O corpo no quadro q pintado por um valor de 0 a 1 em cada vértice."""
    K = b.corpo(b._q(q))
    T = ((b._jogo(K.V) * b.k) @ _giro((0, graus, 0)).T - np.array(centro, float)) @ ep.OLHO.T
    n = np.cross(T[K.F[:, 1]] - T[K.F[:, 0]], T[K.F[:, 2]] - T[K.F[:, 0]])
    luz = .55 + .5 * np.abs(n @ [.35, .45, .82]) / np.maximum(np.linalg.norm(n, axis=1), 1e-9)
    ca = lambda a, t='<f4': np.ascontiguousarray(a, t).tobytes()
    o = np.argsort(T[K.F][:, :, 2].mean(1))
    A, dono = I.nu.rasterizar(ca(np.c_[T[:, 0] / larg + .5, .5 - T[:, 1] / larg]), ca(K.F[o], '<i4'), ca(np.c_[K.uv, valor]), 3, 2 * px, 0.)
    A, dono = np.frombuffer(A, '<f4').reshape(2 * px, 2 * px, 3), np.frombuffer(dono, '<i4').reshape(2 * px, 2 * px)
    img, s, k = I.tela(2 * px), dono >= 0, np.clip(A[..., 2:3], 0, 1)
    cor = np.array(baixo) * (1 - k) + np.array(alto) * k
    img[s] = np.clip(cor[s] * luz[o][dono[s]][:, None], 0, 1)
    return ep._menor(img)


def parado():
    """Miss Fortune parada: quatro instantes e, ao lado, quanto cada ponto da pele anda no ciclo."""
    q, larg, px, g = (0, 10, 20, 30), 250, 360, 40
    r = quadros('missfortune', 'Idle1_Base', q, larg, graus=g, px=px, meio=.7, alto=.38)
    I.camera(12)
    with ep.palco('missfortune', 0) as (v, f):
        b = ep.Boneco(f, 'missfortune', 0, 'Idle1_Base')
        V = np.stack([b.corpo(k).V for k in range(0, len(b.W), 4)]) * b.k
        d = np.linalg.norm(V - V.mean(0), axis=-1).max(0) * 2
        m = pinta(b, 0, np.clip(d / np.percentile(d, 98), 0, 1), px, larg, (0, larg * .38, 0), g)
        print('  anda no ciclo, cm: metade dos pontos até', round(float(np.median(d)), 1), '; 98 % até', round(float(np.percentile(d, 98)), 1))
    c = int(px * .15)
    grava(faixa(aparar(r + [m[:, c:px - c]]), [f'quadro {x}' for x in q] + ['quanto cada ponto anda']), 'r_parado')


def cameras():
    r = []
    for cam in (5, 30, 56):
        r += quadros('darius', 'Attack1', (8,), 430, graus=60, cam=cam, px=420, alto=.27 if cam < 50 else .16, dx=20)
    grava(faixa(aparar(r), ['de lado: assim se desenha|5 graus', 'meio do caminho|30 graus', 'no jogo: assim se joga|56 graus']), 'r_camera')


def silhueta():
    """A mesma ideia só com a sombra: pose que se lê e pose que se fecha."""
    P = (('darius', 'Attack1', 4, 420, 0, .16), ('darius', 'Attack1', 0, 420, 0, .16), ('ezreal', 'Spell1', 4, 300, 60, .16), ('ezreal', 'Spell1', 0, 300, 60, .16))
    r = []
    for ch, cl, q, larg, g, alto in P:
        a = quadros(ch, cl, (q,), larg, graus=g, cam=56, px=300, alto=alto)[0]
        m = np.abs(a - I.FUNDO).max(-1, keepdims=True) > .025
        r.append(np.where(m, np.array([.03, .04, .05]), np.array([.80, .77, .68])))
    n = [np.pad(x[:, 4:-4], ((0, 0), (4, 4), (0, 0)), constant_values=.02) for x in r]
    grava(faixa(n, ['lê-se: braço e machado|separados do corpo', 'não se lê: tudo dentro|do mesmo borrão', 'lê-se: direção do tiro', 'não se lê: encolhido|(serve para o preparo)'], 15), 'r_silhueta')


def ossos():
    """Lux em repouso; o ombro gira e o braço vai junto; a coluna gira e vai tudo de cima."""
    I.camera(8)
    px, larg, c, g = 420, 270, (0, 92, 0), 200
    with ep.palco('lux', 0) as (v, f):
        b = ep.Boneco(f, 'lux', 0)
        E = b.E
        W0 = np.linalg.inv(E.inv)
        n = [x.lower() for x in E.nomes]
        filhos = lambda i: [j for j in range(len(E)) if j == i or _desce(E, j, i)]

        def gira(osso, eixo, graus):
            W = W0.copy()
            i = n.index(osso)
            R = np.eye(4)
            a = np.radians(graus)
            k = np.array(eixo, float)
            K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
            R[:3, :3] = np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K
            p = W0[i, :3, 3]
            R[:3, 3] = p - R[:3, :3] @ p
            for j in filhos(i):
                W[j] = R @ W0[j]
            return W, i
        r = []
        braco = next(x for x in ('l_uparm', 'l_shoulder') if x in n)
        tronco = next(x for x in ('spine2', 'spine1', 'spine') if x in n)
        usa = set(np.unique(E.infl).tolist())
        for osso, eixo, gr in ((None, None, 0), (braco, (0, 1, 0), 55), (tronco, (0, 1, 0), 28)):
            W, i = gira(osso, eixo, gr) if osso else (W0, -1)
            b.W, b.corpos = W[None], {}
            a = im(I.corpo(b, 0, px, larg, c, g)).resize((2 * px, 2 * px), Image.LANCZOS)
            d = ImageDraw.Draw(a)
            J = projeta(b, W[:, :3, 3], larg, c, g, 2 * px)
            mexe = set(filhos(i)) if i >= 0 else set()
            for j in usa:
                p = int(E.pai[j])
                if p in usa and np.hypot(*(J[j] - J[p])) < 220:
                    d.line([tuple(J[p]), tuple(J[j])], fill=OURO if j in mexe and p in mexe else CIANO, width=4)
            if i >= 0:
                x, y = J[i]
                d.ellipse((x - 13, y - 13, x + 13, y + 13), outline=(255, 90, 60), width=6)
            r.append(np.asarray(a.resize((px, px), Image.LANCZOS)) / 255.)
    grava(faixa(aparar(r), ['repouso', 'giramos só o ombro', 'giramos só a coluna']), 'r_ossos')


def _desce(E, j, i):
    while j >= 0:
        j = int(E.pai[j])
        if j == i:
            return True
    return False


def massa():
    """Centro de massa (média dos triângulos, pesada pela área: aproximação) e a linha até o chão."""
    r = []
    for ch, cl, q, larg, g, alto, rot in (('garen', 'Idle1_Base', 0, 330, 20, .3, 'parado'), ('ezreal', 'Spell1', 5, 260, 60, .33, 'magia'), ('garen', 'Run_Base', 7, 430, 90, .28, 'corrida')):
        I.camera(8)
        px = 380
        with ep.palco(ch, 0) as (v, f):
            b = ep.Boneco(f, ch, 0, cl)
            a = im(I.corpo(b, q, px, larg, (0, larg * alto, 0), g)).resize((2 * px, 2 * px), Image.LANCZOS)
            K = b.corpo(b._q(q))
            T = K.V[K.F]
            ar = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
            cm = (T.mean(1) * ar[:, None]).sum(0) / ar.sum()
            z0 = K.V[:, 2].min()
            P = projeta(b, np.array([cm, [cm[0], cm[1], z0]]), larg, (0, larg * alto, 0), g, 2 * px)
            d = ImageDraw.Draw(a)
            (x, y), (x1, y1) = P
            for k in range(0, int(y1 - y), 18):
                d.line((x, y + k, x, min(y + k + 10, y1)), fill=OURO, width=5)
            d.ellipse((x - 14, y - 14, x + 14, y + 14), fill=(1, 10, 19), outline=OURO, width=7)
            d.line((x1 - 26, y1, x1 + 26, y1), fill=OURO, width=6)
            r.append(np.asarray(a.resize((px, px), Image.LANCZOS)) / 255.)
    grava(faixa(aparar(r), ['Garen parado', 'Ezreal na magia Q', 'Garen correndo, um pé só']), 'r_massa')


def costas():
    """A linha das costas por cima do corpo."""
    r = []
    for ch, cl, q, larg, g, alto in (('ezreal', 'Spell1', 0, 260, 60, .33), ('ezreal', 'Spell1', 4, 260, 60, .33), ('ezreal', 'Run_To_Idle', 0, 260, 60, .38), ('ezreal', 'Run_To_Idle', 12, 260, 60, .38)):
        I.camera(8)
        px = 320
        with ep.palco(ch, 0) as (v, f):
            b = ep.Boneco(f, ch, 0, cl)
            n = [x.lower() for x in b.E.nomes]
            a = im(I.corpo(b, q, px, larg, (0, larg * alto, 0), g)).resize((2 * px, 2 * px), Image.LANCZOS)
            nomes = [x for x in ('pelvis', 'root', 'hip', 'spine1', 'spine2', 'spine3', 'spine4', 'neck', 'head') if x in n]
            J = projeta(b, b.W[b._q(q)][[n.index(x) for x in nomes], :3, 3], larg, (0, larg * alto, 0), g, 2 * px)
            d = ImageDraw.Draw(a)
            d.line([tuple(p) for p in J], fill=OURO, width=9, joint='curve')
            for p in J:
                d.ellipse((p[0] - 8, p[1] - 8, p[0] + 8, p[1] + 8), fill=(1, 10, 19), outline=OURO, width=4)
            r.append(np.asarray(a.resize((px, px), Image.LANCZOS)) / 255.)
    grava(faixa(aparar(r), ['magia, preparo', 'magia, solta', 'freada, começo', 'freada, fundo']), 'r_costas')



def juntas():
    """Partes de cenas_riot.py montadas em tiras."""
    L = lambda n: Image.open(I.parte(n)).convert('RGB')
    F0 = tuple(int(x * 255 + .5) for x in I.FUNDO)

    def grade(nomes, rot, col, w, t=17, larg=None):
        ims = [L(n) for n in nomes]
        h = max(int(i.height * w / i.width) for i in ims)
        n = max(r.count('|') + 1 for r in rot)
        cel = h + n * (t + 5) + 14
        out = Image.new('RGB', (w * col, cel * -(-len(ims) // col)), F0)
        d = ImageDraw.Draw(out)
        for k, i in enumerate(ims):
            x, y = k % col * w, k // col * cel
            j = i.resize((w, int(i.height * w / i.width)), Image.LANCZOS)
            out.paste(j, (x, y + (h - j.height) // 2))
            for m, l in enumerate(rot[k].split('|')):
                d.text((x + w / 2, y + h + 4 + m * (t + 5)), l, fill=OURO if m == 0 else CLARO, font=letra(t), anchor='ma')
        return out
    grava(grade([f'camada_{i}' for i in range(1, 9)] + ['camada_soma'], [f'camada {i}' for i in range(1, 9)] + ['todas juntas'], 5, 230), 'r_camadas')
    grava(grade(('papel_conjuracao', 'papel_golpe', 'papel_missil', 'papel_impacto', 'papel_indicador', 'papel_area', 'papel_rastro', 'papel_aura'),
                ('conjuração|avisa que vem', 'golpe|mostra o arco', 'míssil|leva o acerto', 'impacto|acertou', 'indicador|onde vai doer', 'área|onde dói agora', 'rastro|por onde passou', 'aura|estado que dura'), 4, 300), 'r_papeis')
    grava(grade(('soma_escuro', 'soma_claro', 'alfa_escuro', 'alfa_claro'), ('soma|chão escuro', 'soma|chão claro', 'alfa|chão escuro', 'alfa|chão claro'), 4, 280), 'r_modos')
    for n, m, rot in (('filme', 'r_filme', '10 ms,80 ms,180 ms,280 ms,450 ms,700 ms'), ('golpe_efeito', 'r_golpe_efeito', 'quadro 4,quadro 8,quadro 9,quadro 10,quadro 12,quadro 16'),
                      ('mistura', 'r_mistura', 'parado,25 %,50 %,75 %,corrida'), ('poppy', 'r_poppy', 'quadro 0,quadro 3,quadro 9,quadro 14,quadro 16,quadro 20')):
        a, rot = L(n), rot.split(',')
        w = min(a.width // len(rot), 300)
        a = np.asarray(a.resize((w * len(rot), int(a.height * w * len(rot) / a.width)), Image.LANCZOS)) / 255.
        grava(faixa([a[:, k * w:(k + 1) * w] for k in range(len(rot))], rot), m)
    shutil.copyfile(I.parte('mascara'), IMG / 'r_mascara.png')
    valor = RAIZ / 'base/imagens/vfx_valor_saturacao.png'
    if valor.exists():
        shutil.copyfile(valor, IMG / 'r_valor_saturacao.png')
    else:
        print('falta r_valor_saturacao: rode antes  .venv/bin/python -m forja.base.efeitos_censo pranchas')


def arquivos():
    """O mesmo corpo em quatro arquivos. O esqueleto liga cada osso ao pai mais próximo que move pele."""
    L = lambda n: np.asarray(Image.open(I.parte(n)).convert('RGB')) / 255.
    I.camera(8)
    px, larg, c, g = 620, 370, (12, 104, 0), 28
    with ep.palco('irelia', 0) as (v, f):
        b = ep.Boneco(f, 'irelia', 0)
        a = I.corpo(b, 0, px, larg, c, g)
        i = im(a * .22 + I.FUNDO * .78).resize((2 * px, 2 * px), Image.LANCZOS)
        d, J, usa = ImageDraw.Draw(i), projeta(b, b.W[0][:, :3, 3], larg, c, g, 2 * px), set(np.unique(b.E.infl).tolist())
        for j in usa:
            p = int(b.E.pai[j])
            while p >= 0 and p not in usa:
                p = int(b.E.pai[p])
            if p >= 0:
                d.line([tuple(J[p]), tuple(J[j])], fill=(200, 155, 60), width=5)
        for j in usa:
            x, y = J[j]
            d.ellipse((x - 6, y - 6, x + 6, y + 6), fill=(240, 230, 210))
        ossos = np.asarray(i.resize((px, px), Image.LANCZOS)) / 255.
        G, K = I._giro((0, g, 0)), b.corpo(0)                         # malha: só os triângulos virados para nós e não tapados
        V = ((b._jogo(K.V) * b.k) @ G.T - np.array(c, float)) @ ep.OLHO.T
        z = b.desenhar(I.tela(2 * px), 0, 2 * px, larg, np.array(c, float), giro=G)
        i, T = Image.new('RGB', (2 * px, 2 * px), tuple(int(x * 255 + .5) for x in I.FUNDO)), V[K.F]
        d, n, P = ImageDraw.Draw(i), np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), np.c_[V[:, 0] / larg + .5, .5 - V[:, 1] / larg] * 2 * px
        for t in np.flatnonzero(n[:, 2] > 0):
            q = P[K.F[t]]
            m = np.clip(q.mean(0).astype(int), 0, 2 * px - 1)
            if T[t, :, 2].mean() >= z[m[1], m[0]] - 5:
                f = n[t, 2] / max(np.linalg.norm(n[t]), 1e-9)
                d.polygon([tuple(x) for x in q], fill=(int(6 + 14 * f), int(26 + 46 * f), int(36 + 58 * f)), outline=(10, 150, 150))
        malha = np.asarray(i.resize((px, px), Image.LANCZOS)) / 255.
    k = L('arq_clipe')
    k = np.asarray(im(k).resize((500, 500), Image.LANCZOS)) / 255.
    k = np.pad(k, ((60, 60), (0, 0), (0, 0)), 'edge')
    grava(faixa(aparar([malha[:, 20:600], ossos[:, 20:600], a[:, 20:600], k]), ['malha (.skn)', 'esqueleto (.skl)', 'com a textura (.tex)', 'clipe (.anm)'], 26), 'r_arquivos')


def cabelo():
    linha('r_cabelo', 'seraphine', None, ((0, ''), (22, ''), (44, ''), (66, ''), (88, '')), 300, graus=-35, cam=20, px=330, meio=.95, alto=.27, dx=20)


def estica():
    linha('r_estica', 'jax', 'Attack1', ((5, 'preparo'), (7, 'sai'), (8, 'estica'), (9, 'estica'), (10, 'estica'), (12, 'já voltou')), 560, graus=50, px=300, alto=.2, dx=-30)


def giro():
    I.camera(56)
    ms = (0, 17, 33, 50, 67, 100)
    with ep.palco('garen', 0) as (v, f):
        b = ep.Boneco(f, 'garen', 0, 'Run_Base')
        r = [I.corpo(b, 4 + m / 1000 * b.fps, 280, 520, (0, 85, 0), graus=-120 * np.exp(-m / 43)) for m in ms]
    grava(faixa(aparar(r), [f'{m} ms|faltam {120 * np.exp(-m / 43):.0f} graus' for m in ms], 16), 'r_giro')


def mirar():
    """Garen, E por ângulo do alvo: 0, 90 e 180 graus, no mesmo quadro."""
    I.camera(56)
    with ep.palco('garen', 0) as (v, f):
        r = [I.corpo(ep.Boneco(f, 'garen', 0, f'Spell3_{n}'), 1, 340, 620, (0, 90, 0)) for n in ('0', '90', '180')]
    grava(faixa(aparar(r), ['alvo à frente', 'alvo a 90 graus', 'alvo atrás']), 'r_olhar')


def exemplo(pasta):
    """As figuras dos capítulos 10 e 12: precisa do projeto pronto (iniciar, extrair, arquivos de docs/manual/exemplo, construir)."""
    f = lambda *a: subprocess.run([sys.executable, '-m', 'forja', *map(str, a)], cwd=RAIZ, check=True)
    f('folha', pasta, 'attack1:0,5,8,12,24,38', '--contra', '--vistas', 'jogo', '--px', 260, '--escala', 1.75, '--saida', IMG / 'ex_contra.png')
    f('tela', pasta, 'attack1:0,5,8,12,24,38', '--rumos', '90', '--px', 150, '--largura', 1.7, '--saida', IMG / 'ex_tela.png')
    f('cena', pasta, 'attack1:5,7,8,9,10,12,16,22', '--largura', 260, '--px', 330, '--colunas', 4, '--saida', IMG / 'ex_cena.png')
    f('vfx', pasta, 'Brasa', '--quadros', 8, '--px', 260, '--largura', 170, '--saida', IMG / 'ex_efeito.png')
    a = Image.open(IMG / 'ex_efeito.png')
    a.crop((0, a.height // 2 + 14, a.width, a.height)).save(IMG / 'ex_efeito.png')        # a linha do original é chão vazio: o efeito não existia


TODAS = (juntas, arquivos, cabelo, estica, giro, pose_a_pose, pesado_e_leve, corrida_quatro, corridas, corrida_rapida, anda_parado, magia, caudas, asas, tranca, morte, emote, parado, cameras, silhueta, ossos, massa, costas, mirar)
if __name__ == '__main__':
    quer = sys.argv[1:]
    if quer[:1] == ['exemplo']:
        exemplo(Path(quer[1]).resolve())
    else:
        for g in TODAS:
            if not quer or g.__name__ in quer:
                g()
