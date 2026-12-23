"""`./f base ver QUEM CLIPE:0,4,8`: desenha quadros de qualquer clipe da Riot (ou de um projeto) com a malha e a pintura dele, sem criar projeto nem abrir o Blender.

QUEM: campeão, campeão/skin, projeto, riot:projeto ou o hash de uma animação (coluna `conteudo` ou `anm`). A luz do jogo, os materiais animados e as partículas não entram.
"""
import re
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from .. import formatos as fm, projeto as pj
from ..estudo import campeoes, arquivo_do, folhas, nome
from . import BASE, banco, cor

VISTAS = {'jogo': (0, 56), 'frente': (0, 8), 'lado': (90, 8), 'costas': (180, 8), 'diagonal': (35, 20)}      # giro do personagem, inclinação da câmera (graus)
FUNDO = (74, 82, 48)


def achar(h):
    """hash da animação -> [(campeão/skin, clipe, categoria)]: quem toca esse arquivo"""
    r = banco.consultar('SELECT DISTINCT c.grafo, c.clipe, c.categoria FROM anms a JOIN clipes c ON c.anm=a.anm WHERE a.conteudo=? OR a.anm=? ORDER BY LENGTH(c.grafo), c.grafo', h, h)
    return [(x['grafo'], x['clipe'], x['categoria']) for x in r]


def eh_hash(x):
    return re.fullmatch(r'[0-9a-f]{16}', x) is not None


def abrir(quem):
    """-> (fonte de arquivos, ficha da skin)"""
    q = quem.removeprefix('riot:')
    if (pj.SKINS / Path(q).name / 'skin.toml').exists():
        p = pj.Projeto(q)
        m = p.cfg['modelo']['principal']
        f = cor.DoJogo(campeoes()[p.campeao]) if quem != q else cor.DoProjeto(p)
        return f, cor.Ficha(f, p.campeao, int(''.join(c for c in Path(m['bin']).stem if c.isdigit()) or 0))
    ch, _, s = q.lower().partition('/')
    r = banco.consultar('SELECT wad FROM campeoes WHERE ch=?', ch)
    if not r:
        raise SystemExit(f'{q!r}: não é projeto, campeão, campeão/skin nem hash de animação')
    f = cor.DoJogo(campeoes()[r[0]['wad']])
    return f, cor.Ficha(f, ch, int(s or 0))


def _clipe(C, n):
    """nome -> clipe com arquivo (de uma sequência ou sorteio, o primeiro)"""
    for h in (cor.H(n), int(n, 16) if re.fullmatch('[0-9a-f]{8}', n) else None):
        for c in folhas(C, h):
            return c
    raise SystemExit(f'clipe {n!r} não existe. Alguns: ' + ', '.join(sorted(map(str, (nome(k) for k in C)))[:30]))


def _vis(F, c, i, some, mostra):
    """regra do que aparece no quadro i: escondidas do BIN + eventos do clipe"""
    e, m = F.esconde() | some, set(mostra)
    for _, x in fm.valor(c, 'mEventDataMap') or []:
        if x.classe == cor.H('SubmeshVisibilityEventData'):
            fim = fm.valor(x, 'mEndFrame', -1)
            if (fm.valor(x, 'mStartFrame') or 0) <= i <= (fim if fim is not None and fim > 0 else 1e9):
                e |= {cor._h(v) for v in fm.valor(x, 'mHideSubmeshList') or []}
                m |= {cor._h(v) for v in fm.valor(x, 'mShowSubmeshList') or []}
    return lambda h: h in m or h not in e


def folha(quem, pedidos, vistas=('jogo', 'lado'), altura=300, saida=None):
    """pedidos: ['Run:0,4,8', 'Attack1'] (sem quadros: 8 espalhados). Uma linha por clipe e vista, tudo na mesma escala e com o chão no mesmo lugar. -> caminho do png"""
    if eh_hash(quem):
        a = achar(quem)
        if not a:
            raise SystemExit(f'nenhum clipe toca {quem}')
        quem, pedidos = a[0][0], [a[0][1] + (':' + pedidos[0].lstrip(':') if pedidos else '')]
    f, F = abrir(quem)
    try:
        C, L = F.grafo(), []
        a = F.aspecto()
        mostra, some = F.comeco(F.formas(C))
        E = cor.Esqueleto(f.arq(a['skl']))
        for p in pedidos:
            n, _, q = p.partition(':')
            c = _clipe(C, n)
            T, R, S, fps, _ = fm.ler_anm(f.arq(arquivo_do(c)), E.sk)
            fps = 1 / fm.valor(c, 'mTickDuration') if fm.valor(c, 'mTickDuration') else fps
            q = [min(int(x), len(T) - 1) for x in q.split(',')] if q else sorted(set(np.linspace(0, len(T) - 1, 8).round().astype(int).tolist()))
            X = E.fk(T[q], R[q], S[q]) @ E.inv
            for v in vistas:
                g, inc = np.radians(VISTAS[v])
                G = np.eye(4)
                G[:2, :2] = [[np.cos(g), -np.sin(g)], [np.sin(g), np.cos(g)]]
                linha = []
                for i, x in zip(q, X):
                    K = cor.Corpo(f, a, _vis(F, c, i, some, mostra), dict(E=E, X=G @ x, nome=n), 400, inc)
                    linha.append((K.px_por_m, K.origem, cor.desenhar(f, F, a, K)['im'], f'{i}  {1000 * i / fps:.0f} ms'))
                L.append((f'{n} · {v}', linha))
    finally:
        f.fecha()
    cx = [np.array([[o[0], o[1], o[0] + im.shape[1] / k, o[1] + im.shape[0] / k] for k, o, im, _ in l]) for _, l in L]
    x0, x1 = min(c[:, 0].min() for c in cx), max(c[:, 2].max() for c in cx)
    Y = [(min(c[:, 1].min(), 0), max(c[:, 3].max(), 0)) for c in cx]                                                # cada linha só com a altura que usa; a escala é a mesma em todas
    e = altura / max(b - a for a, b in Y)
    larg, topo = int((x1 - x0) * e) + 6, np.cumsum([0] + [int((b - a) * e) + 26 for a, b in Y])
    im = Image.new('RGB', (larg * max(len(l) for _, l in L), int(topo[-1])), FUNDO)
    d = ImageDraw.Draw(im)
    for j, (rot, l) in enumerate(L):
        y = int(topo[j]) + 18 - Y[j][0] * e                                                                         # altura zero do personagem
        d.line([(0, y), (len(l) * larg, y)], fill=(98, 108, 66))
        for i, (k, o, m, t) in enumerate(l):
            z = Image.fromarray(np.uint8(m * 255), 'RGBA')
            z = z.resize((max(1, round(z.width * e / k)), max(1, round(z.height * e / k))), Image.BOX if e < k else Image.BICUBIC)
            im.paste(z, (int(i * larg + (o[0] - x0) * e), int(y + o[1] * e)), z)
            d.text((i * larg + 4, int(topo[j]) + 3), (rot + '   ' if not i else '') + t, fill='white')
    s = Path(saida) if saida else BASE / 'exemplos' / ('ver_' + re.sub(r'\W+', '_', quem + '_' + '_'.join(p.partition(':')[0] for p in pedidos)) + '.png')
    s.parent.mkdir(parents=True, exist_ok=True)
    im.save(s)
    return s
