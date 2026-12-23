"""Desenhos conceituais do manual, em SVG: um conceito por figura, papel claro próprio (lê-se em página clara e escura).

    .venv/bin/python docs/manual/figuras.py [nomes]      (da raiz do projeto; sem nomes, faz todos)

Só biblioteca padrão e numpy. As figuras `real_*` leem um clipe da Riot do jogo instalado (só leitura) e fazem a conta na hora.
"""
import math
import sys
from pathlib import Path
import numpy as np

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
IMG = AQUI / 'img'
PAPEL, TINTA, CINZA, GRADE, SOMBRA = '#fbf8f1', '#23262b', '#676b73', '#ddd7c8', '#efe9db'
AZUL, LARANJA, VERDE, ROXO = '#1f6fc4', '#d9621a', '#13876b', '#9a4fc0'
FONTE = "font-family='Helvetica Neue,Helvetica,Arial,sans-serif'"
FIGURAS = {}


def figura(f):
    FIGURAS[f.__name__] = f
    return f


def larg_texto(s, t):
    return sum(.30 if c in "ilj.,:;!'|()[] " else .84 if c in 'mwMW@' else .66 if c.isupper() else .53 for c in s) * t


class F:
    def __init__(s, w, h, titulo):
        s.w, s.h, s.tit, s.p, s.n = w, h, titulo, [], 0

    def add(s, x):
        s.p.append(x)
        return s

    def t(s, x, y, txt, tam=15, cor=TINTA, a='start', b=False, i=False, rot=None):
        larg = larg_texto(str(txt), tam) * (1.06 if b else 1)
        x0 = x - (larg if a == 'end' else larg / 2 if a == 'middle' else 0)
        if rot is None and (x0 < 4 or x0 + larg > s.w - 4 or y > s.h - 3 or y < tam * .8):
            print(f'  AVISO {s.tit[:30]}: texto fora do papel: {txt!r}')
        tr = f" transform='rotate({rot} {x:.1f} {y:.1f})'" if rot is not None else ''
        txt = str(txt).replace('&', '&amp;').replace('<', '&lt;')
        return s.add(f"<text x='{x:.1f}' y='{y:.1f}' font-size='{tam}' fill='{cor}' text-anchor='{a}'{' font-weight=\"700\"' if b else ''}{' font-style=\"italic\"' if i else ''}{tr}>{txt}</text>")

    def ls(s, x, y, linhas, tam=15, cor=TINTA, a='start', passo=None, b=False):
        for k, l in enumerate(linhas):
            s.t(x, y + k * (passo or tam * 1.35), l, tam, cor, a, b)
        return s

    def l(s, x1, y1, x2, y2, cor=TINTA, e=2, tr=None, ponta=False, op=1):
        m = ''
        if ponta:
            d = math.hypot(x2 - x1, y2 - y1) or 1
            u, v, k = (x2 - x1) / d, (y2 - y1) / d, 5 + 2.6 * e
            s.add(f"<path d='M{x2:.1f},{y2:.1f} L{x2 - k * u - k * .5 * v:.1f},{y2 - k * v + k * .5 * u:.1f} L{x2 - k * u + k * .5 * v:.1f},{y2 - k * v - k * .5 * u:.1f} Z' fill='{cor}' opacity='{op}'/>")
            x2, y2 = x2 - k * .7 * u, y2 - k * .7 * v
        return s.add(f"<line x1='{x1:.1f}' y1='{y1:.1f}' x2='{x2:.1f}' y2='{y2:.1f}' stroke='{cor}' stroke-width='{e}' stroke-linecap='round'{f' stroke-dasharray=\"{tr}\"' if tr else ''} opacity='{op}'{m}/>")

    def c(s, x, y, r, cor=TINTA, borda=None, e=2, op=1, tr=None):
        return s.add(f"<circle cx='{x:.1f}' cy='{y:.1f}' r='{r:.1f}' fill='{cor}' opacity='{op}'" + (f" stroke='{borda}' stroke-width='{e}'" if borda else '') + (f" stroke-dasharray='{tr}'" if tr else '') + '/>')

    def r(s, x, y, w, h, cor=SOMBRA, borda=None, e=1.5, rx=6, op=1, tr=None):
        return s.add(f"<rect x='{x:.1f}' y='{y:.1f}' width='{w:.1f}' height='{h:.1f}' rx='{rx}' fill='{cor}' opacity='{op}'" + (f" stroke='{borda}' stroke-width='{e}'" if borda else '') + (f" stroke-dasharray='{tr}'" if tr else '') + '/>')

    def poli(s, P, cor=TINTA, e=2.5, tr=None, fecha=False, enche='none', op=1):
        d = 'M' + ' L'.join(f'{x:.1f},{y:.1f}' for x, y in P) + (' Z' if fecha else '')
        return s.add(f"<path d='{d}' fill='{enche}' stroke='{cor}' stroke-width='{e}' stroke-linejoin='round' stroke-linecap='round'{f' stroke-dasharray=\"{tr}\"' if tr else ''} opacity='{op}'/>")

    def arco(s, x, y, r, a0, a1, cor=TINTA, e=2.5, ponta=True, tr=None):
        """graus, 0 = direita, para cima positivo"""
        A = np.radians(np.linspace(a0, a1, 40))
        P = [(x + r * math.cos(a), y - r * math.sin(a)) for a in A]
        s.poli(P[:-2] if ponta else P, cor, e, tr)
        if ponta:
            s.l(*P[-6], *P[-1], cor, e, ponta=True)
        return s

    def eixos(s, x, y, w, h, tx='tempo', ty='', base=True, nx=0):
        """caixa de gráfico: canto de cima à esquerda (x, y). -> função que leva (0..1, 0..1) ao papel"""
        for k in range(1, nx):
            s.l(x + w * k / nx, y, x + w * k / nx, y + h, GRADE, 1)
        s.l(x, y, x, y + h, CINZA, 1.2)
        if base:
            s.l(x, y + h, x + w, y + h, CINZA, 1.2)
        if tx:
            s.t(x + w, y + h + 17, tx, 13, CINZA, 'end')
        if ty:
            s.t(x, y - 8, ty, 13.5, CINZA)
        return lambda a, b: (x + w * a, y + h * (1 - b))

    def curva(s, m, f, cor=AZUL, e=2.6, tr=None, n=160, a=0., b=1.):
        return s.poli([m(t, f(t)) for t in np.linspace(a, b, n)], cor, e, tr)

    def grava(s, nome):
        IMG.mkdir(exist_ok=True)
        (IMG / f'{nome}.svg').write_text(
            f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {s.w} {s.h}' width='{s.w}' height='{s.h}' role='img' aria-label=\"{s.tit}\" {FONTE}>"
            f"<title>{s.tit}</title><rect width='{s.w}' height='{s.h}' rx='10' fill='{PAPEL}'/>" + ''.join(s.p) + '</svg>', encoding='utf-8')


suave = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1))
entra = lambda t: np.clip(t, 0, 1) ** 2.2                                    # começa devagar
sai = lambda t: 1 - (1 - np.clip(t, 0, 1)) ** 2.2                            # termina devagar


def boneco(f, x, y, k=1., tronco=0., coxaE=(0, 0), coxaD=(0, 0), bracoE=(0, 0), bracoD=(0, 0), cabeca=None, arco=0., cor=TINTA, longe=CINZA, e=6):
    """Boneco de palitos visto de lado, olhando para a direita. (x, y) = bacia. Ângulos em graus: 0 = para baixo (pernas e braços) ou para cima (tronco); positivo = para a frente.
    coxa = (coxa, joelho dobrado); braço = (braço, cotovelo dobrado). -> dict com as juntas."""
    R = math.radians
    baixo = lambda p, a, l: (p[0] + l * k * math.sin(R(a)), p[1] + l * k * math.cos(R(a)))
    cima = lambda p, a, l: (p[0] + l * k * math.sin(R(a)), p[1] - l * k * math.cos(R(a)))
    b = (x, y)
    costas = [b]
    for i in range(6):
        costas.append(cima(costas[-1], tronco + arco * (i / 5 - .5), 62 / 6))
    pescoco = costas[-1]
    omb = costas[-2]
    cab = cima(pescoco, tronco * .5 + arco * .3 if cabeca is None else cabeca, 17)
    J = dict(bacia=b, ombro=omb, cabeca=cab, costas=costas)
    for lado, (cx, jo), (br, co), cr in (('D', coxaD, bracoD, longe), ('E', coxaE, bracoE, cor)):
        joe = baixo(b, cx, 40)
        pe = baixo(joe, cx - jo, 40)
        J['joelho' + lado], J['pe' + lado] = joe, pe
        f.poli([b, joe, pe, (pe[0] + 11 * k, pe[1] + (0 if True else 0))], cr, e * k)
        cot = baixo(omb, br, 28)
        mao = baixo(cot, br + co, 28)
        J['mao' + lado] = mao
        if lado == 'D':
            f.poli([omb, cot, mao], cr, e * k * .85)
        else:
            J['_b'] = [omb, cot, mao]
    f.poli(costas, cor, e * k * 1.35)
    f.c(*cab, 13 * k, cor)
    f.poli(J['_b'], cor, e * k * .85)
    return J


# ------------------------------------------------------------------ 1. a skin
@figura
def pecas():
    f = F(860, 470, 'O que cada arquivo guarda e quem usa quem')
    cx = lambda x, y, w, h, tit, sub, cor: (f.r(x, y, w, h, '#ffffff', cor, 2.2), f.t(x + 14, y + 26, tit, 16.5, cor, b=True), f.ls(x + 14, y + 48, sub, 13.5, TINTA, passo=17.5))
    f.r(16, 16, 828, 438, 'none', CINZA, 1.5, 12, tr='6 6').t(30, 40, 'WAD: a caixa que leva todos os outros, com o endereço de cada um', 14.5, CINZA)
    cx(40, 60, 230, 88, 'SKN · malha', ['a "pele": pontos, triângulos', 'e os pesos de cada ponto'], AZUL)
    cx(40, 172, 230, 88, 'SKL · esqueleto', ['os ossos, quem é pai de quem', 'e a pose de repouso'], AZUL)
    cx(40, 284, 230, 88, 'TEX · textura', ['a pintura, esticada numa', 'folha quadrada'], AZUL)
    cx(315, 172, 230, 88, 'ANM · clipe', ['posição, giro e tamanho de', 'cada osso, quadro a quadro'], LARANJA)
    cx(590, 60, 230, 106, 'BIN da skin', ['junta as peças: qual malha,', 'qual textura, qual material,', 'quais efeitos'], VERDE)
    cx(590, 190, 230, 106, 'BIN de animação', ['o grafo: nome → clipe, tempos', 'de mistura, eventos, trilhas,', 'máscaras'], VERDE)
    cx(590, 320, 230, 106, 'BIN de efeitos', ['cada partícula: emissores,', 'cores, tamanhos, tempos'], VERDE)
    f.l(585, 104, 276, 104, VERDE, 2, ponta=True).l(585, 122, 292, 122, VERDE, 2).l(292, 122, 292, 328, VERDE, 2).l(292, 328, 276, 328, VERDE, 2, ponta=True)
    f.l(585, 222, 551, 222, VERDE, 2, ponta=True).l(310, 216, 276, 216, LARANJA, 2, ponta=True)
    f.l(155, 168, 155, 152, AZUL, 2, ponta=True)
    f.t(315, 404, 'Seta = "aponta para". O BIN não contém', 13.5, CINZA).t(315, 422, 'a malha nem o clipe: guarda o endereço.', 13.5, CINZA)
    f.grava('pecas')


@figura
def pesos():
    f = F(860, 300, 'Pesos: cada ponto da pele segue um ou mais ossos')
    for k, (x, tit, sub) in enumerate(((20, 'Peso duro: cada ponto segue um osso só', 'a dobra vinca e a pele rasga'), (440, 'Peso repartido perto da junta', 'a dobra fica redonda'))):
        f.t(x + 12, 32, tit, 16, b=True).t(x + 12, 54, sub, 14, CINZA)
        ox, oy = x + 190, 185
        A, B = (x + 40, oy), (ox + 118, oy - 98)
        f.l(*A, ox, oy, CINZA, 5).l(ox, oy, *B, CINZA, 5)
        for p in (A, (ox, oy), B):
            f.c(*p, 6, PAPEL, CINZA, 3)
        d = np.radians(40)
        R = np.array([[math.cos(d), math.sin(d)], [-math.sin(d), math.cos(d)]])
        for lado in (-1, 1):
            P = []
            for u in np.linspace(-140, 150, 24):
                p = np.array([u, 34. * lado])
                w = (0. if u < 0 else 1.) if k == 0 else float(suave((u + 45) / 90))
                q = p * (1 - w) + (R @ p) * w
                P.append((ox + q[0], oy + q[1], w))
            f.poli([(a, b) for a, b, _ in P], TINTA, 1.4)
            for a, b, w in P:
                m = tuple(int(round(int(AZUL[i:i + 2], 16) * (1 - w) + int(LARANJA[i:i + 2], 16) * w)) for i in (1, 3, 5))
                f.c(a, b, 5, '#%02x%02x%02x' % m)
    f.c(300, 282, 5, AZUL).t(311, 287, 'segue o braço', 13.5, CINZA).c(440, 282, 5, LARANJA).t(451, 287, 'segue o antebraço', 13.5, CINZA)
    f.grava('pesos')


@figura
def uv():
    f = F(860, 300, 'UV: o endereço de cada ponto da malha dentro da folha de pintura')
    ox, oy = 150, 150
    n = 6
    P = {}
    for i in range(n + 1):
        for j in range(4):
            a = math.pi * (i / n)
            P[i, j] = (ox - 80 * math.cos(a), oy - 85 + j * 56 + 16 * math.sin(a))
    Q = {(i, j): (520 + i * 45, 60 + j * 56) for i in range(n + 1) for j in range(4)}
    for D, x in ((P, 0), (Q, 0)):
        for i in range(n):
            for j in range(3):
                cel = [D[i, j], D[i + 1, j], D[i + 1, j + 1], D[i, j + 1]]
                cor = LARANJA if (i, j) == (4, 1) else '#ffffff'
                f.poli(cel, AZUL, 1.6, fecha=True, enche=cor)
    f.r(490, 40, 330, 215, 'none', CINZA, 1.5, 4, tr='5 5')
    f.t(150, 282, 'malha no espaço (x, y, z)', 14.5, CINZA, 'middle').t(655, 282, 'folha da textura (u, v de 0 a 1)', 14.5, CINZA, 'middle')
    f.arco(360, 330, 210, 125, 58, LARANJA, 2.5).ls(365, 170, ['o mesmo quadradinho', 'nos dois lugares'], 14, CINZA, 'middle')
    f.grava('uv')


@figura
def forja_caminho():
    f = F(860, 250, 'O caminho de um projeto na Forja')
    E = (('iniciar', 'cria a pasta'), ('extrair', 'copia do jogo'), ('construir', 'suas etapas'), ('folha · tela', 'você olha'), ('conferir', 'arquivo válido?'), ('empacotar', '.fantome'))
    for i, (a, b) in enumerate(E):
        x = 18 + i * 140
        cor = LARANJA if i == 2 else AZUL if i != 3 else VERDE
        f.r(x, 60, 124, 74, '#ffffff', cor, 2.2).t(x + 62, 92, a, 16, cor, 'middle', True).t(x + 62, 115, b, 13.5, CINZA, 'middle')
        if i < 5:
            f.l(x + 125, 97, x + 139, 97, CINZA, 2, ponta=True)
    f.arco(430, 97, 76, -35, -145, VERDE, 2.5)
    f.t(430, 200, 'olhou, não gostou: muda a pose no código e constrói de novo', 14.5, VERDE, 'middle')
    f.t(430, 34, 'O laço do meio se repete dezenas de vezes. As pontas, uma vez.', 15, TINTA, 'middle')
    f.t(430, 232, 'A cópia do jogo fica em original/ e nunca é mudada; o que você faz sai em trabalho/', 13.5, CINZA, 'middle')
    f.grava('forja_caminho')


# ------------------------------------------------------------------ 2. fundamentos
@figura
def hierarquia():
    f = F(860, 330, 'Girar um osso leva todos os filhos junto')
    def braco(x, y, a, b, c, op=1, cor=TINTA):
        P = [(x, y)]
        ang = 0
        for g, l in ((a, 110), (b, 95), (c, 45)):
            ang += g
            P.append((P[-1][0] + l * math.cos(math.radians(ang)), P[-1][1] - l * math.sin(math.radians(ang))))
        cores = (AZUL, LARANJA, VERDE)
        for i in range(3):
            f.l(*P[i], *P[i + 1], cores[i], 11, op=op)
        for p in P[:3]:
            f.c(*p, 7, PAPEL, TINTA, 2.5, op=op)
        return P
    braco(60, 200, 0, 0, 0)
    f.t(60, 236, 'ombro', 14, CINZA, 'middle').t(170, 236, 'cotovelo', 14, CINZA, 'middle').t(265, 236, 'mão', 14, CINZA, 'middle')
    f.t(30, 40, 'Repouso', 16, b=True)
    braco(480, 220, 0, 0, 0, .18)
    braco(480, 220, 40, 0, 0)
    f.arco(480, 220, 66, 4, 37, AZUL, 2.5)
    f.t(450, 40, 'Um número mudou: o ombro girou 40°', 16, b=True)
    f.ls(640, 250, ['o cotovelo e a mão não', 'receberam nenhuma ordem', 'e foram junto'], 14.5, CINZA)
    f.ls(30, 290, ['pai → filho:  ombro → cotovelo → mão'], 15, TINTA)
    f.grava('hierarquia')


@figura
def espaco():
    f = F(860, 330, 'Espaço local e espaço do mundo')
    def cruz(x, y, a, cor, n1, n2, l=46):
        for g, n in ((a, n1), (a + 90, n2)):
            q = (x + l * math.cos(math.radians(g)), y - l * math.sin(math.radians(g)))
            f.l(x, y, *q, cor, 2.5, ponta=True)
            f.t(q[0] + 13 * math.cos(math.radians(g)), q[1] - 13 * math.sin(math.radians(g)) + 5, n, 14, cor, 'middle', i=True)
    f.t(24, 36, 'A mesma mão, duas respostas para "onde ela está?"', 16, b=True)
    cruz(60, 280, 0, CINZA, 'x', 'z')
    f.t(120, 300, 'mundo: a origem é o chão, embaixo do campeão', 14, CINZA)
    om, a = (330, 150), 35
    co = (om[0] + 120 * math.cos(math.radians(a)), om[1] + 40)
    f.l(*om, 420, 210, AZUL, 11).l(420, 210, 520, 150, LARANJA, 11)
    f.c(*om, 7, PAPEL, TINTA, 2.5).c(420, 210, 7, PAPEL, TINTA, 2.5).c(520, 150, 7, VERDE, TINTA, 2.5)
    cruz(420, 210, 31, TINTA, "x'", "z'", 62)
    f.l(60, 280, 512, 156, CINZA, 1.8, '6 6')
    f.ls(560, 110, ['Mundo: "1,10 m para o lado,', '0,85 m de altura."', 'Serve para pé no chão e alvo.'], 14.5, CINZA)
    f.ls(560, 200, ['Local: "25 cm à frente do', 'cotovelo, sem giro."', 'É o que o clipe grava.'], 14.5, LARANJA)
    f.grava('espaco')


@figura
def quaternion():
    f = F(860, 340, 'Quaternion: um eixo e um ângulo; o caminho curto entre duas poses')
    f.t(24, 34, '1. Todo giro é um eixo e um tanto', 16, b=True)
    x, y, r = 175, 185, 92
    f.c(x, y, r, '#ffffff', CINZA, 1.5)
    f.add(f"<ellipse cx='{x}' cy='{y}' rx='{r}' ry='26' fill='none' stroke='{GRADE}' stroke-width='1.5'/>")
    f.l(x - 36, y + 104, x + 46, y - 128, LARANJA, 3, ponta=True).t(x + 56, y - 114, 'eixo', 15, LARANJA)
    f.poli([(x + 62 * math.cos(t) - 6, y + 22 * math.sin(t) + 8 + 18 * math.cos(t)) for t in np.linspace(-.6, 3.6, 40)], AZUL, 3)
    f.l(x - 58, y - 16, x - 62, y - 26, AZUL, 3, ponta=True).t(x + 100, y + 44, 'ângulo', 15, AZUL)
    f.t(x, 312, 'q = (eixo × sen(θ/2), cos(θ/2))', 15, TINTA, 'middle').t(x, 331, 'quatro números que o arquivo guarda por você', 13.5, CINZA, 'middle')
    f.t(440, 34, '2. Entre duas poses há dois caminhos', 16, b=True)
    x, y, r = 580, 185, 88
    f.c(x, y, r, 'none', GRADE, 1.5)
    p = lambda a, k=r: (x + k * math.cos(math.radians(a)), y - k * math.sin(math.radians(a)))
    f.l(x, y, *p(20), TINTA, 6).l(x, y, *p(100), TINTA, 6).t(*p(14, r + 16), 'A', 16, b=True).t(p(100, r + 14)[0], p(100, r + 14)[1], 'B', 16, a='middle', b=True)
    f.arco(x, y, 60, 24, 95, VERDE, 3.5).arco(x, y, 40, 14, -254, LARANJA, 2.5, tr='6 5')
    f.ls(700, 130, ['80°: o curto,', 'o que se quer'], 14.5, VERDE).ls(700, 220, ['280°: o longo,', 'se o sinal do', 'quaternion', 'estiver trocado'], 14.5, LARANJA)
    f.t(440, 312, 'q e −q são a mesma pose. Antes de misturar, troque', 14, CINZA).t(440, 331, 'o sinal de um deles se o caminho for o longo.', 14, CINZA)
    f.grava('quaternion')


@figura
def tempo():
    f = F(860, 270, 'Quadros, chaves e o relógio')
    x0, w = 40, 780
    f.t(x0, 34, 'O clipe grava uma pose por quadro. Você só escreve algumas: as chaves.', 16, b=True)
    n = 24
    chaves = {0: 'preparo', 5: 'fundo', 8: 'batida', 12: 'passa', 23: 'assentou'}
    for i in range(n + 1):
        x = x0 + w * i / n
        f.l(x, 118, x, 130, CINZA, 1.5)
        if i % 4 == 0 or i in (5, 23):
            if i not in (4, 24): f.t(x, 150, str(i), 13.5, CINZA, 'middle')
        f.c(x, 100, 5, '#ffffff', AZUL, 1.8)
        if i in chaves:
            f.poli([(x, 86), (x + 10, 100), (x, 114), (x - 10, 100)], LARANJA, 2, fecha=True, enche=LARANJA)
            f.t(x, 74, chaves[i], 14.5, LARANJA, 'middle', True)
    f.l(x0, 124, x0 + w, 124, CINZA, 1.5)
    f.t(x0, 172, 'quadro', 13.5, CINZA)
    for s, r in ((0, '0'), (.2, '0,2 s'), (.4, '0,4 s'), (.6, '0,6 s'), (.8, '0,8 s')):
        x = x0 + w * s * 30 / n
        f.l(x, 186, x, 196, CINZA, 1.5).t(x, 214, r, 13.5, CINZA, 'middle')
    f.l(x0, 191, x0 + w, 191, CINZA, 1.5)
    f.poli([(x0 + 10, 240), (x0 + 20, 248), (x0 + 10, 256), (x0, 248)], LARANJA, 2, fecha=True, enche=LARANJA).t(x0 + 28, 253, 'chave: pose que você decidiu', 14)
    f.c(x0 + 290, 248, 5, '#ffffff', AZUL, 1.8).t(x0 + 304, 253, 'quadro: pose que a curva calculou', 14).t(x0 + 590, 253, '1 quadro = 1/30 s = 33 ms', 14, TINTA)
    f.grava('tempo')


@figura
def interpolacao():
    f = F(860, 300, 'As mesmas quatro chaves, três jeitos de ligar')
    K = np.array([(0, .15), (.35, .2), (.6, .9), (1, .55)])
    from numpy import interp
    # Catmull-Rom em função do tempo
    d = np.gradient(K[:, 1], K[:, 0])
    d[0] = d[-1] = 0
    d[1] = (K[2, 1] - K[0, 1]) / (K[2, 0] - K[0, 0])
    d[2] = (K[3, 1] - K[1, 1]) / (K[3, 0] - K[1, 0])

    def cat(t):
        i = min(int(np.searchsorted(K[:, 0], t, 'right')) - 1, 2)
        h = K[i + 1, 0] - K[i, 0]
        u = (t - K[i, 0]) / h
        return (2 * u**3 - 3 * u**2 + 1) * K[i, 1] + (u**3 - 2 * u**2 + u) * h * d[i] + (-2 * u**3 + 3 * u**2) * K[i + 1, 1] + (u**3 - u**2) * h * d[i + 1]
    for i, (n, g, s) in enumerate((('Degrau', lambda t: K[max(int(np.searchsorted(K[:, 0], t, 'right')) - 1, 0), 1], ['a pose salta de uma', 'chave para outra']),
                                    ('Reta', lambda t: float(interp(t, K[:, 0], K[:, 1])), ['anda sempre igual e', 'quebra em cada chave']),
                                    ('Curva', cat, ['passa pelas chaves', 'sem quebrar o ritmo']))):
        x = 40 + i * 280
        f.t(x, 34, n, 16.5, b=True)
        m = f.eixos(x, 60, 225, 140)
        f.curva(m, g, AZUL, n=400)
        for a, b in K:
            f.c(*m(a, b), 6.5, LARANJA, PAPEL, 2)
        f.ls(x, 244, s, 14.5, CINZA)
    f.grava('interpolacao')


@figura
def curvas():
    f = F(860, 380, 'Curvas de entrada e saída, e o espaço entre os quadros')
    over = lambda t: 1 - np.exp(-6.2 * t) * np.cos(8.2 * t)
    for i, (n, g, s) in enumerate((('Reta', lambda t: t, ['máquina, esteira,', 'fundo que gira']), ('Começa devagar', entra, ['peso saindo do lugar,', 'golpe acelerando']),
                                    ('Termina devagar', sai, ['chegada: a mão pousa,', 'o corpo assenta']), ('Passa e volta', over, ['mola: antena, cabelo,', 'ombro depois da batida']))):
        x = 28 + i * 210
        f.t(x, 32, n, 16, b=True)
        m = f.eixos(x, 58, 172, 140, ty='', tx='tempo')
        f.l(x, m(0, .8)[1], x + 172, m(0, .8)[1], GRADE, 1.3, '4 4')
        f.curva(m, lambda t: .8 * g(t), AZUL, 3)
        y = 262
        f.l(x, y, x + 172, y, GRADE, 1.5)
        for t in np.linspace(0, 1, 10):
            f.c(x + 6 + 135 * float(g(t)), y, 5.5, LARANJA, PAPEL, 1.5)
        f.ls(x, 300, s, 14, CINZA)
    f.t(28, 362, 'Cada ponto laranja é um quadro. Pontos longe um do outro = rápido. Pontos juntos = devagar.', 14.5)
    f.grava('curvas')


@figura
def derivadas():
    f = F(860, 520, 'Posição, velocidade, aceleração e tranco de dois movimentos')
    n = 400
    t = np.linspace(0, 1, n)
    quina = np.clip((t - .25) / .5, 0, 1)
    k = np.hanning(17)
    quina = np.convolve(np.pad(quina, 8, 'edge'), k / k.sum(), 'valid')
    u = np.clip((t - .1) / .8, 0, 1)
    macio = u**3 * (10 - 15 * u + 6 * u * u)
    # escala comum às duas colunas, para poder comparar
    D = {}
    for nome, p in (('a', quina), ('b', macio)):
        L = [p]
        for _ in range(3):
            L.append(np.gradient(L[-1], t))
        D[nome] = L
    nomes = (('posição', 'onde está'), ('velocidade', 'quão rápido muda'), ('aceleração', 'a força que o olho sente'), ('tranco (jerk)', 'a força que muda de repente'))
    f.t(200, 30, 'Reta com quinas', 16, b=True).t(540, 30, 'Curva macia, mesmo caminho', 16, b=True)
    for r in range(4):
        y = 50 + r * 112
        f.t(20, y + 40, nomes[r][0], 15.5, b=True)
        for j, l in enumerate({0: ['onde está'], 1: ['quão depressa', 'muda'], 2: ['a força', 'envolvida'], 3: ['a força mudando', 'de repente']}[r]):
            f.t(20, y + 60 + j * 17, l, 13.5, CINZA)
        esc = max(np.abs(D['a'][r]).max(), np.abs(D['b'][r]).max())
        for j, (nome, cor) in enumerate((('a', LARANJA), ('b', AZUL))):
            x = 200 + j * 340
            f.r(x, y, 300, 96, '#ffffff', GRADE, 1, 3)
            z = y + 88 if r < 2 else y + 48
            f.l(x, z, x + 300, z, CINZA, 1)
            h = 78 if r < 2 else 42
            f.poli([(x + 300 * a, z - h * b / esc) for a, b in zip(t, D[nome][r])], cor, 2.4)
    f.t(20, 510, 'As duas colunas usam a mesma escala em cada linha. O caminho é o mesmo; o susto está nas quinas.', 14, CINZA)
    f.grava('derivadas')


@figura
def eixos():
    f = F(860, 330, 'Os eixos da Forja e os do jogo')
    def tri(x, y, rot, cor=TINTA):
        L = dict(z=(0, -105), x=(100, 32), y=(-72, 50))
        for e, (dx, dy) in L.items():
            n = rot.get(e)
            if n:
                f.l(x, y, x + dx, y + dy, {'z': AZUL, 'x': LARANJA, 'y': VERDE}[e], 3.5, ponta=True)
                f.ls(x + dx + (12 if e == 'z' else 0), y + dy + (10 if e == 'z' else 22), n, 14, {'z': AZUL, 'x': LARANJA, 'y': VERDE}[e], 'start' if e == 'z' else 'middle', 16)
    f.t(24, 34, 'Na Forja (e no Blender)', 16.5, b=True)
    tri(190, 175, dict(z=['+Z cima'], x=['+X esquerda', 'do campeão'], y=['−Y frente'])  )
    f.t(24, 312, 'metros · origem no chão, embaixo do campeão', 14, CINZA)
    f.t(450, 34, 'Sinais que se decoram uma vez', 16.5, b=True)
    T = (('inclina > 0', 'para a frente (saudação)'), ('gira ou giro > 0', 'para a esquerda do campeão'), ('altura', 'sempre z, em metros'), ('espelhar um lado', 'troque o sinal de x, e o do giro'))
    for i, (a, b) in enumerate(T):
        y = 72 + i * 40
        f.r(450, y - 20, 386, 32, '#ffffff', GRADE, 1).t(462, y + 1, a, 14.5, b=True).t(616, y + 1, b, 14.5, CINZA)
    f.ls(450, 250, ['No jogo a unidade é o centímetro e quem aponta para', 'cima é o Y. A Forja converte na leitura e na gravação:', 'você nunca escreve no eixo do jogo.'], 14.5, TINTA)
    f.grava('eixos')


@figura
def pose_repouso():
    f = F(860, 320, 'A malha é feita na pose de repouso; o clipe move os ossos a partir dela')
    f.t(24, 34, 'Repouso (bind): a pose do molde', 16, b=True).t(330, 34, 'Clipe: a pose de um instante', 16, b=True)
    def corpo(x, y, aE, aD, pE, pD, tr):
        J = {}
        R = math.radians
        pt = lambda p, a, l: (p[0] + l * math.sin(R(a)), p[1] + l * math.cos(R(a)))
        b = (x, y)
        o = (x + 74 * math.sin(R(tr)), y - 74 * math.cos(R(tr)))
        for s, a, p in ((1, aE, pE), (-1, aD, pD)):
            om, qu = (o[0] + 20 * s, o[1]), (b[0] + 12 * s, b[1])
            co = pt(om, a[0], 38)
            jo = pt(qu, p[0], 46)
            for q in ([om, co, pt(co, a[1], 36)], [qu, jo, pt(jo, p[1], 46)]):
                f.poli(q, '#d9d2c2', 26)
                f.poli(q, AZUL, 4)
                for z in q:
                    f.c(*z, 4.5, PAPEL, AZUL, 2)
        f.l(*b, *o, '#d9d2c2', 40).l(*b, *o, AZUL, 4).c(o[0] + 28 * math.sin(R(tr)), o[1] - 32, 20, '#d9d2c2').c(*b, 5, PAPEL, LARANJA, 3).c(*o, 4.5, PAPEL, AZUL, 2)
    corpo(150, 190, (62, 62), (-62, -62), (6, 6), (-6, -6), 0)
    corpo(440, 194, (120, 150), (-40, 20), (34, -8), (-30, -44), 12)
    f.ls(600, 90, ['ponto na tela =', 'osso agora ×', 'inverso do osso em repouso ×', 'ponto na malha'], 15.5, TINTA)
    f.ls(600, 200, ['Por isso não se move um ponto', 'da pele quadro a quadro: move-se', 'o osso, e a pele vem atrás.'], 14.5, CINZA)
    f.grava('pose_repouso')


# ------------------------------------------------------------------ 3. princípios
@figura
def doze():
    f = F(860, 640, 'Os doze princípios num relance')
    N = ('Esticar e achatar', 'Antecipação', 'Encenação', 'Direto ou pose a pose', 'Continuar e sobrepor', 'Entrada e saída suaves', 'Arcos', 'Ação secundária', 'Tempo', 'Exagero', 'Desenho sólido', 'Apelo')
    for i, n in enumerate(N):
        x, y = 16 + (i % 4) * 210, 16 + (i // 4) * 206
        f.r(x, y, 198, 192, '#ffffff', GRADE, 1.2, 8).t(x + 12, y + 180, f'{i + 1}. {n}', 13.6, b=True)
        X, Y = x + 99, y + 82
        if i == 0:
            for dx, rx, ry, dy in ((-62, 22, 22, -30), (-14, 16, 32, 6), (48, 34, 14, 42)):
                f.add(f"<ellipse cx='{X + dx}' cy='{Y + dy}' rx='{rx}' ry='{ry}' fill='{AZUL}' opacity='.85'/>")
            f.l(x + 14, Y + 58, x + 184, Y + 58, CINZA, 2)
        elif i == 1:
            boneco(f, X - 48, Y + 6, .62, 26, (52, 95), (10, 60), (-60, 20), (-50, 20))
            boneco(f, X + 48, Y - 2, .56, -2, (-12, 10), (-22, 22), (165, 10), (150, 10), cor=AZUL)
            f.l(X - 14, Y - 2, X + 18, Y - 20, LARANJA, 3, ponta=True)
        elif i == 2:
            f.r(x + 14, y + 16, 80, 122, '#e9e3d4', None, rx=4).r(x + 104, y + 16, 80, 122, '#e9e3d4', None, rx=4)
            boneco(f, x + 52, Y + 6, .62, 4, (4, 4), (-2, 2), (12, 20), (8, 10), longe=TINTA)
            boneco(f, x + 136, Y + 6, .62, 10, (28, 10), (-26, 14), (92, 0), (-62, 0), longe=TINTA)
            f.t(x + 54, y + 154, 'confuso', 12.5, CINZA, 'middle').t(x + 144, y + 154, 'claro', 12.5, CINZA, 'middle')
        elif i == 3:
            P = [(x + 20 + k * 20, Y - 14 + 9 * math.sin(k * 1.9) - k) for k in range(9)]
            f.poli(P, CINZA, 1.5)
            for k, p in enumerate(P):
                f.c(*p, 5, AZUL)
            for k in range(9):
                f.c(x + 20 + k * 20, Y + 42, 5, LARANJA if k in (0, 4, 8) else '#ffffff', LARANJA, 1.6)
            f.t(x + 14, y + 34, 'um quadro atrás do outro', 12.5, CINZA).t(x + 14, Y + 24, 'poses primeiro, meio depois', 12.5, CINZA)
        elif i == 4:
            for k in range(3):
                a = [58, 28, -4][k]
                P = [(x + [78, 104, 148][k], y + 26)]
                for j in range(5):
                    ang = math.radians(a - j * [16, 9, -9][k])
                    P.append((P[-1][0] - 18 * math.sin(ang), P[-1][1] + 20 * math.cos(ang)))
                f.poli(P, AZUL, 5).c(*P[0], 6, LARANJA)
        elif i == 5:
            for t in np.linspace(0, 1, 11):
                a = math.radians(200 + 140 * float(suave(t)))
                f.l(X, Y - 46, X + 95 * math.cos(a) * .85, Y - 46 - 95 * math.sin(a), AZUL, 2, op=.45).c(X + 95 * math.cos(a) * .85, Y - 46 - 95 * math.sin(a), 5, LARANJA)
        elif i == 6:
            f.arco(X - 10, Y + 40, 78, 150, 15, VERDE, 3.5).l(X - 78, Y + 6, X + 64, Y + 26, LARANJA, 2, '5 5')
            f.c(X - 78, Y + 4, 6, TINTA).c(X + 66, Y + 22, 6, TINTA)
        elif i == 7:
            boneco(f, X, Y + 8, .74, 4, (18, 14), (-16, 12), (40, 60), (-30, 40))
            f.poli([(X - 2, Y - 34), (X - 26, Y - 22), (X - 44, Y + 4), (X - 58, Y + 14)], LARANJA, 6)
            f.t(x + 184, y + 30, 'a capa', 12.5, LARANJA, 'end').t(x + 184, y + 46, 'comenta', 12.5, LARANJA, 'end')
        elif i == 8:
            for k, (n2, c2) in enumerate(((4, LARANJA), (12, AZUL))):
                yy = Y - 26 + k * 52
                f.l(x + 20, yy, x + 178, yy, GRADE, 1.5)
                for t in np.linspace(0, 1, n2):
                    f.c(x + 20 + 158 * t, yy, 5.5, c2)
                f.t(x + 20, yy - 14, ('tapa: 4 quadros', 'carinho: 12 quadros')[k], 13, CINZA)
        elif i == 9:
            boneco(f, X - 46, Y + 8, .62, 8, (14, 8), (-14, 8), (60, 10), (-20, 10))
            boneco(f, X + 38, Y + 14, .62, 26, (44, 20), (-46, 8), (105, 0), (-80, 0), cor=LARANJA)
        elif i == 10:
            for dx, op in ((0, 1),):
                a, b, c = 40, 40, 40
                P = lambda u, v, w: (X - 8 + (u - v) * .8, Y + 16 + (u + v) * .38 - w)
                Q = [P(0, 0, 0)]
                cubo = [[P(0, 60, 0), P(60, 60, 0), P(60, 60, 62), P(0, 60, 62)], [P(60, 0, 0), P(60, 60, 0), P(60, 60, 62), P(60, 0, 62)], [P(0, 0, 62), P(60, 0, 62), P(60, 60, 62), P(0, 60, 62)]]
                for face, cr in zip(cubo, ('#7fa9d6', '#4f86c0', '#b9d0ea')):
                    f.poli(face, TINTA, 1.6, fecha=True, enche=cr)
            f.t(X, y + 154, 'volume e peso em todo lado', 12.5, CINZA, 'middle')
        else:
            f.c(X, Y - 14, 36, AZUL).c(X - 13, Y - 20, 5, PAPEL).c(X + 13, Y - 20, 5, PAPEL).arco(X, Y - 12, 18, 200, 340, PAPEL, 4, False)
            f.poli([(X - 34, Y - 34), (X - 30, Y - 64), (X - 10, Y - 48)], AZUL, 2, fecha=True, enche=AZUL).poli([(X + 34, Y - 34), (X + 30, Y - 64), (X + 10, Y - 48)], AZUL, 2, fecha=True, enche=AZUL)
            f.t(X, y + 154, 'dá vontade de olhar', 12.5, CINZA, 'middle')
    f.grava('doze')


@figura
def arcos():
    f = F(860, 320, 'O caminho da mão: em arco ou em reta')
    for k, (x, tit, sub, cor) in enumerate(((20, 'Mistura em reta: a mão corta caminho', 'o braço parece encolher no meio', LARANJA), (440, 'O braço gira no ombro: a mão faz um arco', 'o comprimento do braço não muda', VERDE))):
        f.t(x + 10, 34, tit, 15.5, b=True).t(x + 10, 55, sub, 14, CINZA)
        o, L = (x + 130, 230), 150
        a0, a1 = 100, 8
        p = lambda a: (o[0] + L * math.cos(math.radians(a)), o[1] - L * math.sin(math.radians(a)))
        A, B = p(a0), p(a1)
        for i, u in enumerate(np.linspace(0, 1, 7)):
            q = (A[0] + (B[0] - A[0]) * u, A[1] + (B[1] - A[1]) * u) if k == 0 else p(a0 + (a1 - a0) * u)
            f.l(*o, *q, CINZA, 5, op=.28 if 0 < i < 6 else 1).c(*q, 7, cor, PAPEL, 1.5)
        if k == 0:
            f.l(*A, *B, cor, 2, '5 5')
        else:
            f.arco(*o, L, a0, a1, cor, 2, False, '5 5')
        f.c(*o, 9, TINTA)
    f.t(24, 302, 'O arco sai de graça quando se gira o osso. Ele se perde quando se liga a posição da mão em linha reta com poucas chaves.', 13.8, CINZA)
    f.grava('arcos')


@figura
def sobreposicao():
    f = F(860, 330, 'Tudo junto, ou cada parte na sua hora')
    partes = ('quadril', 'peito', 'ombro', 'cotovelo', 'mão')
    for k, (x, tit) in enumerate(((92, 'Tudo começa e para junto: boneco de lata'), (524, 'Cada parte na sua hora: corpo'))):
        f.t(x - 80, 34, tit, 15.5, b=True)
        for i, n in enumerate(partes):
            y = 66 + i * 46
            at = 0 if k == 0 else i * .075
            f.t(x - 12, y + 24, n, 14, CINZA, 'end').l(x, y + 34, x + 308, y + 34, GRADE, 1)
            g = lambda t: float(suave((t - .15 - at) / .34))
            m = lambda a, b: (x + 308 * a, y + 34 - 28 * b)
            f.curva(m, g, (LARANJA, AZUL)[k], 2.8)
            f.l(*m(.15 + at, 0), *m(.15 + at, 1.1), CINZA, 1, '3 3')
    f.t(24, 318, 'Esquema para ensinar: a ordem e o tamanho do atraso mudam com o golpe. Meça o clipe que você está estudando.', 13.5, CINZA)
    f.grava('sobreposicao')


# ------------------------------------------------------------------ 4. peso
@figura
def apoio():
    f = F(860, 330, 'Centro de massa e base de apoio')
    chao = 270
    def cena(x, tit, sub, cor, **k):
        f.t(x, 34, tit, 16, cor, 'middle', True).t(x, 55, sub, 13.8, CINZA, 'middle')
        J = boneco(f, x + k.pop('dx', 0), k.pop('y'), 1.12, **k)
        cm = (J['bacia'][0] * .6 + J['ombro'][0] * .4, J['bacia'][1] * .6 + J['ombro'][1] * .4)
        pes = [J['peE'], J['peD']]
        no = [p for p in pes if p[1] > chao - 14]
        a, b = min(p[0] for p in no) - 6, max(p[0] for p in no) + 20
        f.r(a, chao + 6, b - a, 9, VERDE, rx=3)
        f.l(cm[0], cm[1], cm[0], chao + 4, cor, 2, '5 5').c(*cm, 9, PAPEL, cor, 3.5)
        f.l(cm[0], chao + 34, cm[0], chao + 20, cor, 2.5, ponta=True)
    f.l(20, chao + 5, 840, chao + 5, CINZA, 1.5)
    cena(145, 'Parado', 'cai no meio da base', VERDE, y=182, tronco=0, coxaE=(12, 4), coxaD=(-12, 4), bracoE=(10, 15), bracoD=(-8, 10))
    cena(425, 'Num pé só', 'cai em cima do pé que apoia', VERDE, y=182, dx=0, tronco=-6, coxaE=(48, 62), coxaD=(-5, 0), bracoE=(-20, 30), bracoD=(35, 30))
    cena(700, 'Caindo ou correndo', 'cai fora: pede um passo', LARANJA, y=184, dx=-30, tronco=34, coxaE=(6, 10), coxaD=(-6, 4), bracoE=(40, 30), bracoD=(-10, 40))
    f.t(425, 322, 'barra verde = base de apoio · círculo = centro de massa (posição aproximada)', 13.5, CINZA, 'middle')
    f.grava('apoio')


@figura
def contraposto():
    f = F(860, 350, 'Bacia e ombros em sentidos opostos, vistos de frente')
    def corpo(x, q, o, dx, tit, sub):
        f.t(x, 34, tit, 16, a='middle', b=True).t(x, 55, sub, 13.8, CINZA, 'middle')
        R = math.radians
        b, p = (x + dx, 200), (x + dx * .4, 126)
        qe = [(b[0] + s * 26 * math.cos(R(q)), b[1] - s * 26 * math.sin(R(q))) for s in (-1, 1)]
        oe = [(p[0] + s * 40 * math.cos(R(o)), p[1] - s * 40 * math.sin(R(o))) for s in (-1, 1)]
        pe = [(x - 30 + dx * .2, 306), (x + 34 + dx * 1., 306)]
        for s in (0, 1):
            jo = ((qe[s][0] + pe[s][0]) / 2 + (0 if q == 0 or s else -10), (qe[s][1] + pe[s][1]) / 2)
            f.poli([qe[s], jo, pe[s], (pe[s][0] + (14 if s else -14), 308)], TINTA, 7)
            co = (oe[s][0] + (22 if s else -22), oe[s][1] + 44)
            f.poli([oe[s], co, (co[0] + (-10 if s else 10), co[1] + 42)], TINTA, 6)
        f.poli([b, ((b[0] + p[0]) / 2 + dx * .5, 163), p, (p[0], 110)], TINTA, 8).c(p[0] - dx * .1, 96, 16, TINTA)
        f.l(qe[0][0] - 22 * math.cos(R(q)), qe[0][1] + 22 * math.sin(R(q)), qe[1][0] + 22 * math.cos(R(q)), qe[1][1] - 22 * math.sin(R(q)), LARANJA, 4)
        f.l(oe[0][0] - 14 * math.cos(R(o)), oe[0][1] + 14 * math.sin(R(o)), oe[1][0] + 14 * math.cos(R(o)), oe[1][1] - 14 * math.sin(R(o)), AZUL, 4)
    f.l(30, 312, 560, 312, CINZA, 1.5)
    corpo(150, 0, 0, 0, 'Duro', 'as duas linhas paralelas')
    corpo(430, 15, -12, 18, 'Contraposição', 'peso num quadril, ombro compensa')
    f.l(600, 120, 632, 120, AZUL, 4).t(642, 125, 'linha dos ombros', 14.5).l(600, 150, 632, 150, LARANJA, 4).t(642, 155, 'linha da bacia', 14.5)
    f.ls(600, 195, ['Vale também de cima: na', 'corrida, a bacia gira para um', 'lado e o peito para o outro.', 'É o que dá torção sem mexer', 'o campeão do lugar.'], 14.5, CINZA)
    f.grava('contraposto')


@figura
def linha_acao():
    f = F(860, 320, 'A linha de ação: do pé à cabeça numa curva só')
    D = (('Reta', 'nada acontece', dict(tronco=0, coxaE=(3, 2), coxaD=(-3, 2), bracoE=(6, 6), bracoD=(-4, 6)), CINZA, None),
         ('C fechado', 'preparo: a mola encolhe', dict(tronco=22, arco=70, coxaE=(58, 80), coxaD=(20, 70), bracoE=(-50, -20), bracoD=(-30, -20)), LARANJA, 1),
         ('C aberto', 'golpe: a mola solta', dict(tronco=-4, arco=-46, coxaE=(20, 6), coxaD=(-32, 6), bracoE=(150, 10), bracoD=(120, 20)), AZUL, 1),
         ('S', 'andar, dançar, pose de espera', dict(tronco=6, arco=-40, coxaE=(24, 34), coxaD=(-14, 8), bracoE=(-24, 40), bracoD=(30, 40), cabeca=12), VERDE, 1))
    for i, (t, s, k, cor, on) in enumerate(D):
        x = 112 + i * 212
        y = {1: 205, 0: 183, 2: 183, 3: 184}[i]
        J = boneco(f, x, y, 1.18, cor='#8d9097', longe='#c4c2bb', **k)
        pe = J['peD'] if i != 1 else J['peE']
        P = [pe, ((J['joelhoD'][0] + J['bacia'][0]) / 2, (J['joelhoD'][1] + J['bacia'][1]) / 2), *J['costas'][1::2], J['cabeca']]
        if i == 1:
            P = P[1:]
        P = np.array(P, float)
        # curva lisa pelos pontos
        u = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        g = np.polyfit(u, P, 3)
        v = np.linspace(0, u[-1], 40)
        f.poli([tuple(sum(g[j] * a ** (3 - j) for j in range(4))) for a in v], cor, 5)
        f.t(x, 34, t, 16, cor if i else TINTA, 'middle', True).t(x, 306, s, 13.8, CINZA, 'middle')
        f.l(x - 74, 281, x + 74, 281, GRADE, 2)
    f.grava('linha_acao')


@figura
def camera():
    f = F(860, 340, 'O que a câmera do jogo encolhe')
    c = 56
    ch = 270
    f.t(24, 34, 'A câmera olha de cima, a uns 56° do chão', 16, b=True)
    ox, oy = 330, 90
    f.l(24, ch, 400, ch, CINZA, 2)
    J = boneco(f, 120, 190, 1., 0, (6, 4), (-6, 4), (12, 12), (-8, 8))
    f.r(ox - 26, oy - 16, 52, 32, TINTA, rx=5).poli([(ox - 22, oy + 14), (ox - 44, oy + 34), (ox - 20, oy + 38)], TINTA, 2, fecha=True, enche=TINTA)
    al = (ox - 180 / math.tan(math.radians(c)) - 88, ch)
    f.l(ox - 34, oy + 28, al[0] + 6, al[1] - 4, LARANJA, 2, '6 5', True)
    f.arco(al[0], ch, 48, 0, 46, LARANJA, 2, False).t(al[0] + 56, ch - 14, '56°', 15, LARANJA)
    f.t(24, 304, 'regra da comunidade, não conferida no arquivo do jogo', 13.5, CINZA)
    f.t(450, 34, 'Um movimento de 100 cm aparece como', 16, b=True)
    for i, (n, v, s) in enumerate((('para o lado', 100, 'inteiro'), ('para a frente', 100 * math.sin(math.radians(c)), 'quase inteiro'), ('para cima', 100 * math.cos(math.radians(c)), 'pouco mais da metade'))):
        y = 66 + i * 66
        f.t(450, y + 18, n, 15).r(566, y, 2.3 * v, 28, (AZUL, AZUL, LARANJA)[i], rx=4).t(566 + 2.3 * v - 10, y + 20, f'{v:.0f}', 15, '#ffffff', 'end', True)
        f.t(566, y + 46, s, 13.5, CINZA)
    f.ls(450, 284, ['Levante o braço e pouco muda na tela. Abra o braço', 'para o lado, ou leve o corpo à frente, e todos veem.'], 14.5, TINTA)
    f.grava('camera')


# ------------------------------------------------------------------ 5. receitas
@figura
def ciclo_corrida():
    f = F(860, 400, 'As quatro poses da corrida e a altura da bacia')
    ch = 240
    P = (('CONTATO', 'o pé da frente toca', dict(tronco=14, coxaE=(38, 12), coxaD=(-30, 44), bracoE=(-52, 70), bracoD=(38, 80)), 0),
         ('DESCIDA', 'o corpo cai e amortece', dict(tronco=18, coxaE=(34, 58), coxaD=(-6, 92), bracoE=(-30, 70), bracoD=(20, 80)), 15),
         ('PASSAGEM', 'uma perna cruza a outra', dict(tronco=13, coxaE=(6, 16), coxaD=(28, 96), bracoE=(-6, 74), bracoD=(-6, 80)), 0),
         ('SUBIDA', 'empurra o chão e voa', dict(tronco=12, coxaE=(-26, 10), coxaD=(56, 78), bracoE=(34, 80), bracoD=(-54, 70)), -15))
    for i, (n, s, k, dy) in enumerate(P):
        x = 112 + i * 212
        f.t(x, 32, n, 16, LARANJA if i in (0, 3) else AZUL, 'middle', True).t(x, 52, s, 13.8, CINZA, 'middle')
        T = F(9, 9, '')
        q = boneco(T, x, 0, 1., **k)
        base = max(q['peE'][1], q['peD'][1])                                 # o pé mais baixo encosta no chão; na subida, voa
        J = boneco(f, x - 6, ch - 4 - base - (15 if i == 3 else 0), 1., **k)
        f.l(x - 86, ch, x + 86, ch, CINZA, 1.5)
        f.c(*J['bacia'], 7, PAPEL, LARANJA, 3)
    m = f.eixos(40, 282, 780, 74, tx='', ty='altura da bacia')
    # bacia: mais baixa na descida, mais alta depois da subida
    xs = np.array([-.03, 0, .092, .363, .635, .907, 1.0])
    ys = np.array([.8, .78, .52, .06, .5, .93, .8])
    fina = np.linspace(0, 1, 200)
    g = np.interp(fina, xs, ys)
    k = np.hanning(41)
    g = np.convolve(np.pad(g, 20, 'edge'), k / k.sum(), 'valid')
    f.poli([m(a, b) for a, b in zip(fina, g)], AZUL, 3)
    for i in range(4):
        a = (112 + i * 212 - 40) / 780
        f.c(*m(a, float(np.interp(a, fina, g))), 7, LARANJA, PAPEL, 2)
    f.t(430, 386, 'Depois da subida o ciclo se repete com a outra perna. Um clipe de corrida tem os dois passos.', 14, CINZA, 'middle')
    f.grava('ciclo_corrida')


@figura
def tempo_ataque():
    f = F(860, 360, 'As fases de um ataque e a velocidade da mão')
    x, w = 40, 780
    X = lambda q: x + w * q / 36
    fases = ((0, 5, 'PREPARO', '#cfe0f3'), (5, 9, 'GOLPE', '#f6d3bd'), (9, 14, 'PASSA', '#f3e6bd'), (14, 24, 'SEGURA', '#cfe8dd'), (24, 36, 'VOLTA', '#e6e1d4'))
    for a, b, n, c in fases:
        f.r(X(a), 50, X(b) - X(a) - 3, 34, c, rx=4).t((X(a) + X(b)) / 2, 73, n, 14.5, TINTA, 'middle', True)
    f.t(x, 34, 'Um ataque típico, em quadros de 1/30 s (modelo para começar, não regra)', 15.5, b=True)
    m = f.eixos(x, 112, w, 170, tx='', ty='')
    f.t(x + 8, 126, 'velocidade da mão', 13.5, CINZA)
    v = lambda t: .30 * math.exp(-((t * 36 - 2) / 1.7)**2) + .95 * math.exp(-((t * 36 - 8) / 1.35)**2) + .16 * math.exp(-((t * 36 - 11.5) / 1.6)**2) + .13 * math.exp(-((t * 36 - 29.5) / 3.4)**2)
    f.curva(m, v, AZUL, 3, n=400)
    f.c(*m(8 / 36, v(8 / 36)), 8, LARANJA, PAPEL, 2).l(X(8), 104, X(8), 282, LARANJA, 1.5, '5 5')
    f.t(X(8) + 16, 140, 'batida: a mão mais rápida. O dano sai aqui.', 14.5, LARANJA, b=True)
    f.t(X(5), 206, 'quase para', 13.5, CINZA, 'middle').l(X(5), 212, X(5), 266, CINZA, 1.2, '3 3').t(X(19), 268, 'pose que o olho lê', 13.5, CINZA, 'middle')
    for q in range(0, 37, 4):
        f.t(X(q), 299, str(q) if q else 'quadro 0', 13, CINZA, 'middle')
    f.ls(x, 330, ['Entre o preparo e o golpe a mão desacelera. É esse "quase parar" que faz o golpe parecer rápido.'], 14.5, TINTA)
    f.grava('tempo_ataque')


@figura
def laco():
    f = F(860, 300, 'Fechar um laço: mesma pose e mesma velocidade')
    onda = lambda t: .5 + .3 * math.sin(2 * math.pi * t)
    ruim = lambda t: .5 + .3 * math.sin(2 * math.pi * t * .82)
    quina = lambda t: .32 + .42 * abs(math.sin(math.pi * t))
    for i, (n, g, s, c) in enumerate((('Não fecha', ruim, ['o último quadro não é igual', 'ao primeiro: salto'], LARANJA), ('Fecha a pose, não o ritmo', quina, ['mesma pose, velocidade que', 'troca de sinal: solavanco'], LARANJA), ('Fecha os dois', onda, ['ninguém acha a emenda'], VERDE))):
        x = 30 + i * 280
        f.t(x, 34, n, 16, c, b=True)
        f.r(x, 56, 125, 140, '#ffffff', GRADE, 1, 2).r(x + 125, 56, 125, 140, '#f3eee1', GRADE, 1, 2)
        m1, m2 = (lambda a, b, x=x: (x + 125 * a, 196 - 140 * b)), (lambda a, b, x=x: (x + 125 + 125 * a, 196 - 140 * b))
        f.curva(m1, g, AZUL, 3).curva(m2, g, AZUL, 3)
        f.c(*m1(1, g(1)), 5.5, c).c(*m2(0, g(0)), 5.5, c)
        f.t(x + 62, 214, '1ª volta', 13, CINZA, 'middle').t(x + 188, 214, '2ª volta', 13, CINZA, 'middle')
        f.ls(x, 246, s, 14.5, CINZA)
    f.grava('laco')


@figura
def pe_no_chao():
    f = F(860, 310, 'Pé que apoia anda para trás na mesma velocidade do chão')
    f.t(24, 34, 'O campeão corre parado no lugar: quem anda é o chão', 16, b=True)
    ch = 200
    f.l(24, ch, 520, ch, CINZA, 2)
    for i in range(12):
        f.l(40 + i * 42, ch + 4, 28 + i * 42, ch + 16, CINZA, 1.5)
    f.l(300, ch + 34, 190, ch + 34, CINZA, 3, ponta=True).t(312, ch + 39, 'chão', 14, CINZA)
    for i, x in enumerate((390, 330, 270, 210, 150)):
        f.poli([(x - 26, ch - 8), (x + 12, ch - 8), (x + 26, ch - 3), (x - 26, ch - 3)], AZUL, 2, fecha=True, enche=AZUL, op=.35 + .16 * i)
    f.l(390, ch - 34, 150, ch - 34, AZUL, 3, ponta=True).t(270, ch - 46, 'pé, no apoio', 14.5, AZUL, 'middle')
    f.poli([(150, 158), (110, 120), (180, 84), (320, 88), (420, 130), (396, 160)], LARANJA, 2, '5 5').t(270, 74, 'pé, no ar: volta para a frente', 14.5, LARANJA, 'middle')
    f.r(560, 60, 276, 168, '#ffffff', GRADE)
    f.t(576, 88, 'A conta', 15.5, b=True)
    f.ls(576, 114, ['passo por quadro =', 'velocidade do campeão ÷ 30'], 14.5)
    f.ls(576, 160, ['340 unidades/s ÷ 30 = 11,3', '→ cerca de 11 cm por quadro', '    enquanto o pé apoia'], 14.5, CINZA)
    f.ls(24, 272, ['Pé mais lento que o chão: desliza para a frente, como no gelo. Mais rápido: patina. O certo parece colado.'], 14.5)
    f.grava('pe_no_chao')


# ------------------------------------------------------------------ 6. trocas
@figura
def mistura():
    f = F(860, 420, 'A mistura em reta e o degrau de velocidade')
    A = lambda t: .28 + .05 * math.sin(6 * t)
    B = lambda t: .62 + .25 * math.sin(9 * t - 1.2)
    a, b = .3, .62
    w = lambda t: min(max((t - a) / (b - a), 0), 1)
    M = lambda t: A(t) * (1 - w(t)) + B(t) * w(t)
    f.r(40 + 780 * a, 44, 780 * (b - a), 326, '#f3eadb', rx=0)
    f.t(40 + 780 * (a + b) / 2, 34, 'a mistura: o peso vai de 0 a 1 em linha reta', 14.5, TINTA, 'middle')
    m = f.eixos(40, 60, 780, 150, tx='', ty='')
    f.curva(m, A, CINZA, 2, '6 5').curva(m, B, CINZA, 2, '2 5')
    f.curva(m, M, AZUL, 3.4, n=300)
    f.t(48, 76, 'ângulo de um osso', 14, CINZA).t(812, m(1, A(1))[1] + 20, 'clipe que sai', 13.5, CINZA, 'end').t(300, m(.33, B(.33))[1] - 10, 'clipe que entra', 13.5, CINZA, 'end')
    v = lambda t: (M(t + 1e-3) - M(t - 1e-3)) / 2e-3
    m2 = lambda s, y: (40 + 780 * s, 320 - 24 * y)
    f.l(40, 320, 820, 320, CINZA, 1.2).t(48, 250, 'velocidade do osso', 14, CINZA)
    for i, j in ((0, a - .002), (a + .002, b - .002), (b + .002, 1)):
        f.curva(m2, v, LARANJA, 3, a=i, b=j)
    for q in (a, b):
        f.l(*m2(q, v(q - .003)), *m2(q, v(q + .003)), LARANJA, 3, '3 4').c(*m2(q, v(q - .003)), 5, PAPEL, LARANJA, 2.5).c(*m2(q, v(q + .003)), 5, LARANJA)
    f.t(40, 404, 'A posição não salta. A velocidade salta duas vezes: no começo e no fim. É esse degrau que se sente como tranco.', 14.3)
    f.grava('mistura')


@figura
def passagem():
    f = F(860, 330, 'Mistura direta e clipe de passagem')
    for k, (y, tit, cor) in enumerate(((66, 'Direto: o motor atravessa no meio das duas poses', LARANJA), (200, 'Com clipe de passagem: alguém desenhou o caminho', VERDE))):
        f.t(24, y - 26, tit, 15.5, cor, b=True)
        if k == 0:
            f.r(24, y, 300, 40, '#cfe0f3', rx=4).t(170, y + 26, 'corrida', 15, a='middle').r(372, y, 440, 40, '#cfe8dd', rx=4).t(600, y + 26, 'parado', 15, a='middle')
            f.poli([(324, y), (372, y + 40), (324, y + 40)], '#cfe0f3', 1, fecha=True, enche='#cfe0f3').poli([(324, y), (372, y), (372, y + 40)], '#cfe8dd', 1, fecha=True, enche='#cfe8dd')
            f.l(324, y, 372, y + 40, TINTA, 2).t(348, y + 62, 'mistura', 13.5, CINZA, 'middle')
        else:
            f.r(24, y, 288, 40, '#cfe0f3', rx=4).t(170, y + 26, 'corrida', 15, a='middle').r(330, y, 230, 40, '#f6d3bd', rx=4).t(445, y + 26, 'freada (clipe próprio)', 15, a='middle').r(578, y, 234, 40, '#cfe8dd', rx=4).t(695, y + 26, 'parado', 15, a='middle')
            for x in (312, 560):
                f.poli([(x, y), (x + 18, y + 40)], TINTA, 2)
            f.t(321, y + 62, 'mistura curta', 13.5, CINZA, 'middle').t(569, y + 62, 'mistura curta', 13.5, CINZA, 'middle')
    f.t(24, 304, 'A passagem é onde mora a freada, o último passo. Começa perto da pose de saída e termina na pose exata da chegada.', 13.8, CINZA)
    f.grava('passagem')


@figura
def fase():
    f = F(860, 330, 'Fase da passada: os dois clipes no mesmo pé, ou em pés trocados')
    for k, (y, tit, d, cor) in enumerate(((60, 'Mesma fase: os dois clipes pedem o pé esquerdo à frente', .0, VERDE), (200, 'Fase trocada: um pede o esquerdo, o outro o direito', .5, LARANJA))):
        f.t(24, y - 20, tit, 15.5, cor, b=True)
        m = lambda t, v, y=y: (24 + 560 * t, y + 45 - 38 * v)
        f.l(24, y + 45, 584, y + 45, GRADE, 1.2)
        A = lambda t: math.sin(2 * math.pi * 2 * t)
        B = lambda t: math.sin(2 * math.pi * (2 * t + d))
        w = lambda t: min(max((t - .35) / .3, 0), 1)
        f.curva(m, A, CINZA, 2, '6 5').curva(m, B, CINZA, 2, '2 5').curva(m, lambda t: A(t) * (1 - w(t)) + B(t) * w(t), cor, 3.4)
        f.ls(612, y + 20, (['o meio da mistura ainda', 'é um passo'] if k == 0 else ['no meio os pés se cancelam:', 'as pernas quase fecham', 'e o campeão "flutua"']), 14.5, TINTA)
    f.t(24, 318, 'tracejado = clipe que sai · pontilhado = clipe que entra · linha cheia = o que aparece (pé à frente ↑, pé atrás ↓)', 13.8, CINZA)
    f.grava('fase')


@figura
def grafo():
    f = F(860, 370, 'Um pedaço do grafo de animação')
    N = dict(parado=(130, 100), corre=(430, 60), para=(280, 190), ataque=(130, 290), rapida=(730, 100), volta=(430, 300))
    T = dict(parado='Idle1', corre='Run', para='Run_To_Idle', ataque='Attack1', rapida='Run_Haste', volta='Attack1_To_Run')
    def seta(a, b, txt, cor=CINZA, desv=0, dx=0, dy=0):
        (x1, y1), (x2, y2) = N[a], N[b]
        d = math.hypot(x2 - x1, y2 - y1)
        u, v = (x2 - x1) / d, (y2 - y1) / d
        ox, oy = -v * desv, u * desv
        k1 = min(66 / max(abs(u), 1e-6), 23 / max(abs(v), 1e-6))
        f.l(x1 + u * k1 + ox, y1 + v * k1 + oy, x2 - u * (k1 + 4) + ox, y2 - v * (k1 + 4) + oy, cor, 2.4, ponta=True)
        if txt:
            f.t((x1 + x2) / 2 + ox + dx, (y1 + y2) / 2 + oy + dy, txt, 13.5, cor, 'middle')
    seta('parado', 'corre', '0,2 s: o padrão', CINZA, 0, -20, -12)
    seta('corre', 'para', 'passagem', LARANJA, 0, -42, 2)
    seta('para', 'parado', '', LARANJA)
    seta('corre', 'rapida', 'mesma fase (grupo de sincronia)', VERDE, 0, 62, -30)
    seta('parado', 'ataque', 'mistura curta', CINZA, 0, -56, 5)
    seta('ataque', 'volta', 'passagem', LARANJA, 0, 0, -10)
    seta('volta', 'corre', '', LARANJA)
    for k, (x, y) in N.items():
        c = LARANJA if k in ('para', 'volta') else AZUL
        f.r(x - 66, y - 21, 132, 42, '#ffffff', c, 2.4, 20).t(x, y + 5, T[k], 14.5, c, 'middle', True)
    f.ls(560, 220, ['Caixa azul: clipe que o jogo pede.', 'Caixa laranja: clipe de passagem,', 'posto no meio pela tabela de misturas.', 'Par sem linha na tabela: vale o padrão.'], 14.5, TINTA)
    f.grava('grafo')


@figura
def trilhas():
    f = F(860, 300, 'Trilhas e máscaras: duas animações ao mesmo tempo')
    J = boneco(f, 130, 175, 1.35, 6, (34, 40), (-30, 50), (90, 0), (60, 50), cor=AZUL, longe='#8db4de')
    f.poli([J['bacia'], J['joelhoE'], J['peE'], (J['peE'][0] + 15, J['peE'][1])], LARANJA, 8).poli([J['joelhoD'], J['peD'], (J['peD'][0] + 15, J['peD'][1])], '#eeb48f', 8).poli([J['bacia'], J['joelhoD']], '#eeb48f', 8)
    f.c(*J['bacia'], 9, PAPEL, TINTA, 3)
    f.t(300, 40, 'Trilha de cima: atirar', 16, AZUL, b=True).r(300, 54, 220, 34, '#cfe0f3', rx=4).t(410, 76, 'Attack1 · peso 1', 14, a='middle').r(526, 54, 300, 34, SOMBRA, rx=4).t(676, 76, 'nada: a trilha de baixo aparece', 13.5, CINZA, 'middle')
    f.t(300, 124, 'Trilha de baixo: correr', 16, LARANJA, b=True).r(300, 138, 526, 34, '#f6d3bd', rx=4).t(563, 160, 'Run, sem parar', 14, a='middle')
    f.ls(300, 210, ['A máscara é uma lista de ossos com peso de 0 a 1: onde vale 1 manda', 'a trilha de cima, onde vale 0 manda a de baixo. Na cintura usam-se', 'valores do meio, para o tronco não parecer cortado do quadril.'], 14.5, TINTA)
    f.grava('trilhas')


# ------------------------------------------------------------------ 7. partes soltas
@figura
def cadeia():
    f = F(860, 360, 'A onda numa cadeia: cada gomo faz o que o anterior fez, um pouco depois')
    T = 1.
    cores = ['#0f3f73', '#1f6fc4', '#5a9be0', '#9cc4ee']
    at = .11
    ang = lambda i, t: 34 * math.sin(2 * math.pi * (t - at * i))
    f.t(24, 34, 'A cadeia em cinco instantes', 16, b=True)
    for k in range(5):
        x, y, t = 78 + k * 92, 64, k / 5
        P, tot = [(x, y)], 0
        for i in range(4):
            tot += ang(i, t) * .42
            a = math.radians(tot)
            P.append((P[-1][0] + 38 * math.sin(a), P[-1][1] + 42 * math.cos(a)))
        for i in range(4):
            f.l(*P[i], *P[i + 1], cores[i], 11 - 2 * i)
        f.c(*P[0], 7, LARANJA)
        f.t(x, 270, f'{k * 20}%', 13.5, CINZA, 'middle')
    f.t(24, 294, 'do ciclo', 13, CINZA)
    f.t(530, 34, 'O giro de cada gomo no tempo', 16, b=True)
    m = f.eixos(530, 60, 290, 190, tx='tempo', ty='')
    f.l(530, 155, 820, 155, GRADE, 1)
    for i in range(4):
        f.curva(lambda a, b: m(a, .5 + b / 90), lambda t, i=i: ang(i, t * 1.2 - .1), cores[i], 3)
        a = (.25 + at * i + .1) / 1.2
        f.c(*m(a, .5 + 34 / 90), 5, cores[i], PAPEL, 1.5).t(m(a, 0)[0], 76, str(i + 1), 14, cores[i] if i < 2 else CINZA, 'middle', True)
    f.t(530, 294, 'Mesmo movimento, atraso igual de gomo a gomo.', 13.8, CINZA)
    f.t(24, 336, 'Atraso zero = vara dura. Atraso grande demais = cobra solta do corpo. Comece com 2 a 3 quadros por gomo e olhe.', 14.5)
    f.grava('cadeia')


@figura
def arrasto():
    f = F(860, 300, 'Arrasto: o que é solto mira onde o corpo estava')
    f.t(24, 34, 'O corpo vira e para. A capa ainda está chegando.', 16, b=True)
    for k, (c, p, t) in enumerate(((0, 0, 'antes'), (60, 12, 'virando'), (90, 48, 'parou'), (90, 104, 'passou do ponto'), (90, 90, 'assentou'))):
        x, y = 92 + k * 168, 150
        a, b = math.radians(-90 + c), math.radians(-90 + p)
        f.l(x, y, x - 58 * math.cos(b), y - 58 * math.sin(b), '#e8b998', 26).l(x, y, x - 58 * math.cos(b), y - 58 * math.sin(b), LARANJA, 4)
        f.c(x, y, 21, AZUL).l(x, y, x + 44 * math.cos(a), y + 44 * math.sin(a), AZUL, 4, ponta=True)
        f.t(x, 250, t, 14.5, TINTA, 'middle')
    f.t(24, 284, 'visto de cima · azul = corpo, com a seta para a frente · laranja = capa', 13.8, CINZA)
    f.grava('arrasto')


# ------------------------------------------------------------------ 8. volume
@figura
def volume():
    f = F(860, 290, 'Esticar sem inflar: o volume fica igual')
    f.t(24, 34, 'O mesmo membro, três tamanhos', 16, b=True)
    for i, (s, n) in enumerate(((1, 'repouso'), (1.4, 'estica 40 %'), (.7, 'achata 30 %'))):
        g = 1 / math.sqrt(s)
        x, y = 40, 60 + i * 68
        f.t(x, y + 28, n, 15)
        f.r(x + 120, y + 23 - 23 * g, 170 * s, 46 * g, (CINZA, LARANJA, AZUL)[i], rx=16, op=.85)
        f.t(x + 132 + 170 * s, y + 28, f'comprimento ×{s:.2f} · grossura ×{g:.2f}'.replace('.', ','), 14, CINZA)
    f.r(668, 50, 176, 172, '#ffffff', GRADE).t(682, 78, 'A regra de livro', 15.5, b=True).ls(682, 104, ['grossura =', '1 ÷ √comprimento', '', 'comprimento ×', 'largura × fundura', 'não muda'], 14)
    f.t(24, 278, 'Nos arquivos, a Riot em geral estica sem afinar, por poucos quadros. Afinar é escolha sua: veja o texto.', 13.8, CINZA)
    f.grava('volume')


# ------------------------------------------------------------------ 9. olhar e viradas
@figura
def virada():
    f = F(860, 330, 'Duas camadas da virada: o corpo e o gesto')
    m = f.eixos(60, 60, 440, 200, tx='', ty='graus que faltam para o rumo novo')
    f.curva(m, lambda t: math.exp(-t * 700 / 43), AZUL, 3.4)
    f.curva(m, lambda t: .42 * (1 + math.cos(math.pi * min(t * 700 / 670, 1))) / 2, LARANJA, 3, '7 5')
    for t in (0, 100, 200, 300, 400, 500, 600, 700):
        f.t(*m(t / 700, -.075), str(t), 13, CINZA, 'middle')
    f.t(500, 300, 'tempo (ms)', 13, CINZA, 'end')
    f.l(*m(1 / 7, 0), *m(1 / 7, .1), AZUL, 2).c(*m(1 / 7, .098), 6, AZUL, PAPEL, 2)
    f.l(*m(.19, .69), *m(1 / 7 + .012, .13), AZUL, 1.2).t(m(.2, 0)[0], m(0, .7)[1], 'em 100 ms já girou 90 %', 14, AZUL)
    f.t(m(.4, 0)[0], m(0, .4)[1], 'gesto (clipe Turn): fica para trás e alcança', 14, LARANJA)
    f.ls(540, 80, ['Azul: quem gira o corpo é o motor.', 'Não dá para mudar pelo clipe.'], 14.5, AZUL)
    f.ls(540, 140, ['Laranja: o que você desenha.', 'Começa no atraso máximo e se', 'desfaz até zero, somado por cima', 'da corrida.'], 14.5, LARANJA)
    f.ls(540, 240, ['Azul: estimado por vídeo, em 43 ms.', 'Laranja: forma e tempo calculados', 'dos clipes; a altura é ilustrativa.'], 13.8, CINZA)
    f.grava('virada')


@figura
def olhar():
    f = F(860, 330, 'Repartir uma virada de 90 graus entre as partes')
    for k, (x, tit, cor, q) in enumerate(((150, 'Só a cabeça', LARANJA, (0, 0, 90)), (430, 'Repartido', VERDE, (15, 35, 40)), (710, 'Tudo no quadril', LARANJA, (90, 0, 0)))):
        y = 160
        f.t(x, 34, tit, 16, cor, 'middle', True)
        tot = 0
        for (r, c, n), a in zip(((62, '#cdd9e8', 'bacia'), (46, '#8fb4dd', 'peito'), (25, AZUL, 'cabeça')), q):
            tot += a
            t = math.radians(-90 + tot)
            f.add(f"<ellipse cx='{x}' cy='{y}' rx='{r}' ry='{r * .62:.1f}' fill='{c}' stroke='{PAPEL}' stroke-width='2' transform='rotate({tot} {x} {y})'/>")
        s = 0
        for (r, c, n), a in zip(((92, '#6f87a5', ''), (76, '#3d7cc0', ''), (62, '#0f3f73', '')), q):
            s += a
            t = math.radians(-90 + s)
            f.l(x + 20 * math.cos(t), y + 20 * math.sin(t), x + r * math.cos(t), y + r * math.sin(t), c, 3.4, ponta=True)
        f.ls(x, 268, [['o pescoço quebra e o', 'corpo parece não saber'], ['bacia 15 + peito 35 +', 'cabeça 40 = 90 graus'], ['gira como porta: ninguém', 'viu nada antes de virar']][k], 14.5, CINZA, 'middle')
    f.t(430, 318, 'visto de cima · seta curta = cabeça, média = peito, longa = bacia', 13.5, CINZA, 'middle')
    f.grava('olhar')


# ------------------------------------------------------------------ 10. efeitos
@figura
def vfx_tempo():
    f = F(860, 370, 'As camadas de um impacto no tempo')
    L = (('clarão', 0, .10, LARANJA, 'diz ONDE e QUANDO'), ('forma do golpe', .01, .22, LARANJA, 'diz O QUÊ: corte, soco, fogo'), ('onda no chão', .03, .32, AZUL, 'diz o TAMANHO'), ('faíscas', .02, .45, AZUL, 'dá direção e força'),
         ('fumaça', .08, .75, CINZA, 'dá peso'), ('resto no chão', .06, 1.0, CINZA, 'lembra que aconteceu'))
    x, w = 170, 440
    f.t(24, 34, 'Muita coisa aparece junto; o que muda é quanto cada uma fica', 16, b=True)
    for i, (n, a, b, c, s) in enumerate(L):
        y = 62 + i * 42
        f.t(x - 14, y + 20, n, 15, a='end')
        X = lambda t: x + w * t
        f.poli([(X(a), y + 28), (X(a) + 5, y + 4), (X(a + (b - a) * .35), y + 6), (X(b), y + 28)], c, 1.5, fecha=True, enche=c, op=.85)
        f.l(x, y + 28, x + w, y + 28, GRADE, 1).t(632, y + 20, s, 14, CINZA)
    for t, r in ((0, '0'), (.09, ''), (.25, '0,25 s'), (.5, '0,5 s'), (1, '1 s')):
        f.l(x + w * t, 314, x + w * t, 322, CINZA, 1.5)
        if r: f.t(x + w * t, 339, r, 13.5, CINZA, 'middle')
    f.l(x, 314, x + w, 314, CINZA, 1.5).l(x + w * .09, 54, x + w * .09, 314, LARANJA, 1.4, '5 5').t(x + w * .09 + 8, 60, 'pico em 0,09 s (mediana da Riot)', 13, LARANJA)
    f.t(24, 361, 'A altura de cada forma é a opacidade. Os tempos são um modelo de partida; o pico em 0,09 s é calculado dos arquivos.', 13.5, CINZA)
    f.grava('vfx_tempo')


@figura
def particula():
    f = F(860, 330, 'A vida de uma partícula: tamanho, opacidade e cor')
    f.t(24, 34, 'Emissor (emitter): a torneira', 16, b=True)
    rng = np.random.default_rng(4)
    ox, oy = 110, 250
    f.r(ox - 26, oy, 52, 18, TINTA, rx=4)
    for i in range(34):
        t = .04 + .96 * (i / 33) ** 1.5
        a = math.radians(90 + rng.uniform(-26, 26))
        d = 180 * float(sai(t))
        f.c(ox + d * math.cos(a), oy - d * math.sin(a), 4 + 12 * t, LARANJA if t < .5 else CINZA, op=.9 * (1 - t) + .08)
    f.ls(24, 296, ['nasce, sobe freando,', 'cresce e some'], 14, CINZA)
    for i, (n, g, c) in enumerate((('tamanho', lambda t: .25 + .65 * float(sai(t)), AZUL), ('opacidade', lambda t: min(t / .1, 1) * (1 - max(t - .25, 0) / .75) * .9, VERDE), ('velocidade', lambda t: .9 * (1 - t) ** 2, ROXO))):
        y = 62 + i * 74
        f.t(262, y + 34, n, 15)
        m = f.eixos(352, y, 200, 52, tx='', ty='')
        f.curva(m, g, c, 3)
    f.add(f"<defs><linearGradient id='g1'><stop offset='0' stop-color='#fff6d8'/><stop offset='.25' stop-color='#ffb14a'/><stop offset='.6' stop-color='#b8381b'/><stop offset='1' stop-color='#3b2a2a'/></linearGradient></defs>")
    f.t(262, 292, 'cor', 15).r(352, 276, 200, 24, 'url(#g1)', rx=3).t(352, 318, 'nasce', 13, CINZA).t(552, 318, 'morre', 13, CINZA, 'end')
    f.ls(590, 80, ['Cada curva vai de 0 (nasceu) a', '1 (morreu). O tempo real sai da', 'vida da partícula (lifetime).'], 14.5)
    f.ls(590, 160, ['Sistema: vários emissores que', 'nascem juntos.', 'Emissor: a torneira e suas regras.', 'Partícula: uma gota dela.'], 14.5, CINZA)
    f.grava('particula')


@figura
def modos():
    f = F(860, 320, 'Somar luz ou cobrir: os dois modos de mistura mais usados')
    for i, (y, n, s) in enumerate(((60, 'Soma (add)', 'resultado = fundo + efeito'), (180, 'Alfa (alpha)', 'resultado = fundo × (1 − a) + efeito × a'))):
        f.t(24, y + 34, n, 16, b=True).t(24, y + 56, s, 13, CINZA)
        for j, (fn, fundo) in enumerate((('chão escuro', (38, 52, 46)), ('chão claro', (214, 206, 180)), ('neve', (240, 243, 246)))):
            x = 330 + j * 172
            f.r(x, y, 156, 92, '#%02x%02x%02x' % fundo, rx=4)
            e = np.array([60, 140, 235])
            for r, a in ((36, .35), (27, .6), (17, .95)):
                c = np.minimum(np.array(fundo) + e * a, 255) if i == 0 else np.array(fundo) * (1 - a) + e * a
                f.c(x + 78, y + 46, r, '#%02x%02x%02x' % tuple(int(v) for v in c))
            if i == 0:
                f.t(x + 78, 46, fn, 14, CINZA, 'middle')
    f.t(24, 300, 'A soma brilha no escuro e some no claro. O alfa aparece em qualquer chão. Efeito que precisa ser lido leva os dois.', 14.5)
    f.grava('modos')


@figura
def erosao():
    f = F(860, 320, 'Erosão: a forma se come pelas bordas em vez de ficar transparente')
    rng = np.random.default_rng(11)
    n = 30
    g = np.zeros((n, n))
    for o, p in ((4, .55), (8, .3), (15, .15)):
        z = rng.random((o + 1, o + 1))
        k = np.linspace(0, o - 1e-6, n)
        i = k.astype(int)
        q = suave(k - i)
        l = z[i][:, i] * (1 - q) + z[i][:, i + 1] * q
        h = z[i + 1][:, i] * (1 - q) + z[i + 1][:, i + 1] * q
        g += p * (l * (1 - q[:, None]) + h * q[:, None])
    Y, X = np.mgrid[:n, :n] / (n - 1) * 2 - 1
    d = np.hypot(X, Y)
    g = (g - g.min()) / (g.max() - g.min())
    g = np.clip(.45 * g + .75 * (1 - d), 0, 1)
    cel = 5
    for c, corte in enumerate((None, .22, .42, .58, .72)):
        x0, y0 = 24 + c * 166, 66
        for i in range(n):
            j = 0
            while j < n:                                                       # junta quadradinhos iguais numa barra só
                if corte is None:
                    v = int(g[i, j] * 9)
                    k = j
                    while k < n and int(g[i, k] * 9) == v:
                        k += 1
                    cor = '#%02x%02x%02x' % ((int(20 + v * 24),) * 3)
                else:
                    f_ = lambda a: 0 if a < corte or d[i, j] > 1.4 else 1 if a < corte + .07 else 2
                    v = f_(g[i, j])
                    k = j
                    while k < n and f_(g[i, k]) == v:
                        k += 1
                    cor = (None, '#ffd98a', '#d9621a')[v]
                if cor:
                    f.r(x0 + j * cel, y0 + i * cel, (k - j) * cel + .4, cel + .4, cor, rx=0)
                j = k
        f.t(x0 + 75, 52, 'mapa de cinzas' if corte is None else f'corte em {corte:.2f}'.replace('.', ','), 14.5, TINTA, 'middle', corte is None)
    f.l(180, 141, 188, 141, CINZA, 2, ponta=True)
    f.ls(24, 250, ['O material só desenha onde o cinza é maior que o corte. Suba o corte com o tempo e a chama se desfaz em ilhas.', 'A faixa clara é a borda: um segundo corte, um pouco acima, pintado de outra cor.', 'A Riot usa isto em 17 % das camadas. A maioria só apaga; a erosão dá matéria a quem some por último.'], 14)
    f.grava('erosao')


@figura
def valor():
    f = F(860, 300, 'Reservar o claro mais claro para o que importa')
    f.t(24, 34, 'Régua de valor: do preto ao branco', 16, b=True)
    x, w = 60, 740
    for i in range(20):
        c = int(255 * i / 19)
        f.r(x + w * i / 20, 56, w / 20 + .5, 40, '#%02x%02x%02x' % (c, c, c), rx=0)
    f.r(x, 56, w, 40, 'none', CINZA, 1, 0)
    for i, (n, a, b, c) in enumerate((('mapa', .15, .5, CINZA), ('corpo do campeão', .2, .72, AZUL), ('efeito: corpo e fumaça', .3, .8, VERDE), ('efeito: clarão e fio', .85, 1., LARANJA))):
        y = 122 + i * 34
        f.r(x + w * a, y, w * (b - a), 20, c, rx=4)
        f.t(x + w * b + 10, y + 16, n, 14.5) if b < .75 else f.t(x + w * a - 10, y + 16, n, 14.5, a='end')
    f.t(24, 284, 'Faixas de exemplo, para mostrar a ideia: se tudo chega ao branco, nada é o ponto principal.', 14, CINZA)
    f.grava('valor')


@figura
def missil():
    f = F(860, 300, 'Anatomia de um míssil')
    y = 130
    f.add("<defs><linearGradient id='gm'><stop offset='0' stop-color='#1f6fc4' stop-opacity='0'/><stop offset='1' stop-color='#1f6fc4'/></linearGradient></defs>")
    f.add(f"<path d='M120,{y} L470,{y - 30} Q500,{y} 470,{y + 30} Z' fill='url(#gm)'/>")
    f.c(480, y, 34, AZUL, op=.35).c(484, y, 22, '#8fc0f5').c(488, y, 12, '#ffffff', AZUL, 1.5)
    rng = np.random.default_rng(3)
    for i in range(16):
        f.c(150 + 300 * rng.random(), y + 30 * rng.uniform(-1, 1), 1.5 + 3 * rng.random(), LARANJA)
    f.l(540, y, 620, y, TINTA, 2.5, ponta=True)
    for a in range(0, 360, 30):
        r = 44 if a % 60 else 62
        f.l(730 + 18 * math.cos(math.radians(a)), y + 18 * math.sin(math.radians(a)), 730 + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a)), LARANJA, 4)
    f.c(730, y, 18, '#fff2cf', LARANJA, 3)
    f.r(462, 212, 52, 8, VERDE, rx=2).l(462, 212, 462, 172, VERDE, 1, '3 3').l(514, 212, 514, 150, VERDE, 1, '3 3')
    f.t(484, 50, 'cabeça', 16, a='middle', b=True).t(484, 70, 'clara, é o que acerta', 13.5, CINZA, 'middle')
    f.t(250, 50, 'rastro', 16, a='middle', b=True).t(250, 70, 'diz de onde veio e quão rápido', 13.5, CINZA, 'middle')
    f.t(730, 36, 'impacto', 16, a='middle', b=True).t(730, 222, 'outra partícula, outro arquivo', 13.5, CINZA, 'middle')
    f.t(488, 242, 'largura real do acerto', 14, VERDE, 'middle')
    f.t(24, 284, 'Regra de leitura: a parte clara nunca é maior que a largura que machuca. Quem joga desvia do que vê.', 14.5)
    f.grava('missil')


@figura
def area():
    f = F(860, 300, 'Marca no chão: a borda diz onde dói')
    def el(x, y, r, enche, borda=None, e=2, op=1, tr=''):
        f.add(f"<ellipse cx='{x}' cy='{y}' rx='{r}' ry='{r * .83:.1f}' fill='{enche}' opacity='{op}'" + (f" stroke='{borda}' stroke-width='{e}'" if borda else '') + (f" stroke-dasharray='{tr}'" if tr else '') + '/>')
    for i, (t, s) in enumerate((('aviso', ['fio fino na borda,', 'miolo quase vazio']), ('enchendo', ['algo cresce até a borda:', 'dá para contar o tempo']), ('acerto', ['o miolo acende', 'por um instante']), ('resto', ['borda some, sobra a', 'marca escura e fria']))):
        x, y = 112 + i * 212, 130
        el(x, y, 78, '#2e3a33')
        if i == 0:
            el(x, y, 74, LARANJA, op=.12); el(x, y, 74, 'none', LARANJA, 3)
        elif i == 1:
            el(x, y, 74, LARANJA, op=.12); el(x, y, 50, LARANJA, op=.45); el(x, y, 74, 'none', LARANJA, 3.5)
        elif i == 2:
            el(x, y, 74, LARANJA); el(x, y, 56, '#ffd98a'); el(x, y, 30, '#ffffff')
        else:
            el(x, y, 66, '#171d19'); el(x, y, 30, '#0e1210')
        f.t(x, 36, t, 16, a='middle', b=True).ls(x, 222, s, 14, CINZA, 'middle')
    f.t(24, 284, 'A borda fica no raio verdadeiro da habilidade. Efeito bonito com raio errado é defeito de jogo, não de arte.', 14.5)
    f.grava('area')


# ------------------------------------------------------------------ medidas em clipes de verdade
def _clipe(ch, clipe, skin=0):
    sys.path.insert(0, str(RAIZ))
    from forja.base import efeitos_pranchas as ep
    with ep.palco(ch, skin) as (v, f):
        b = ep.Boneco(f, ch, skin, clipe)
        n = [x.lower() for x in b.E.nomes]
        k = b.k / 100
        return b.W[..., :3, 3] * k, {x: i for i, x in enumerate(n)}, b.fps


@figura
def real_corrida():
    P, n, fps = _clipe('garen', 'Run_Base')
    f = F(860, 420, 'Garen correndo: altura dos pés e da bacia, quadro a quadro')
    t = np.arange(len(P))
    X = lambda q: 60 + 640 * q / (len(P) - 1)
    f.t(24, 32, 'Garen, Run_Base (calculado do arquivo do jogo)', 16, b=True)
    def grafico(y, h, lo, hi, tit, series):
        f.t(700, y - 8, tit, 13.8, CINZA, 'end')
        Y = lambda v: y + h * (1 - (v - lo) / (hi - lo))
        for v in np.linspace(lo, hi, 3):
            f.l(60, Y(v), 700, Y(v), GRADE, 1).t(52, Y(v) + 5, f'{v:.0f}', 13, CINZA, 'end')
        for nome, v, c, dy in series:
            f.poli([(X(q), Y(a)) for q, a in zip(t, v)], c, 2.8)
            f.t(708, Y(v[-1]) + dy, nome, 14, TINTA).c(X(t[-1]), Y(v[-1]), 4, c)
        return Y
    e, d, b = (P[:, n[x], 2] * 100 for x in ('l_foot', 'r_foot', 'root'))
    for q, r in ((5, 'contato'), (7, 'descida'), (9.5, 'passagem'), (13.5, 'subida')):
        f.l(X(q), 62, X(q), 366, LARANJA, 1.2, '4 4').t(X(q), 54 if q != 7 else 54, r, 13, LARANJA, 'middle' if q != 5 else 'end')
    grafico(86, 120, 0, 80, 'altura do tornozelo (cm)', (('pé esquerdo', e, AZUL, 16), ('pé direito', d, VERDE, -2)))
    grafico(246, 120, 100, 140, 'altura da bacia (cm)', (('bacia', b, AZUL, 5),))
    for q in range(0, len(P), 4):
        f.t(X(q), 386, str(q), 13, CINZA, 'middle')
    f.t(700, 404, 'quadro', 13, CINZA, 'end')
    f.t(24, 412, 'O pé raso junto ao fundo = apoio. A bacia desce logo depois do contato.', 13.8, CINZA)
    f.grava('real_corrida')


@figura
def real_golpe():
    P, n, fps = _clipe('darius', 'Attack1')
    f = F(860, 330, 'Darius, Attack1: velocidade da mão direita, quadro a quadro')
    p = P[:, n['r_hand']]
    v = np.linalg.norm(np.diff(p, axis=0), axis=1) * fps
    f.t(24, 32, 'Darius, Attack1: velocidade da mão que leva o machado (calculado do arquivo)', 15.5, b=True)
    top = math.ceil(v.max() / 5) * 5
    X, Y = lambda q: 60 + 740 * q / len(v), lambda a: 280 - 220 * a / top
    for a in np.linspace(0, top, 4):
        f.l(60, Y(a), 800, Y(a), GRADE, 1).t(52, Y(a) + 5, f'{a:.0f}', 13, CINZA, 'end')
    f.t(66, 54, 'metros por segundo', 13.5, CINZA)
    f.poli([(X(q + .5), Y(a)) for q, a in enumerate(v)], AZUL, 3)
    q = int(v.argmax())
    f.c(X(q + .5), Y(v[q]), 7, LARANJA, PAPEL, 2).t(X(q + .5) + 14, Y(v[q]) + 6, f'batida, entre os quadros {q} e {q + 1}', 14.5, LARANJA, b=True)
    m = max(1, int(np.argmin(v[1:q]) + 1))
    f.c(X(m + .5), Y(v[m]), 6, VERDE, PAPEL, 2).t(X(m + .5) + 2, Y(v[m]) + 19, 'quase para', 13, VERDE, 'middle')
    for a in range(0, len(v) + 1, 5):
        f.t(X(a), 300, str(a), 13, CINZA, 'middle')
    f.t(800, 318, 'quadro', 13, CINZA, 'end')
    print('  darius: pico', round(float(v[q]), 1), 'm/s em', q, '; mínimo antes', round(float(v[m]), 1), 'em', m, '; v', v.round(1).tolist())
    f.grava('real_golpe')


if __name__ == '__main__':
    quer = sys.argv[1:]
    for k, g in FIGURAS.items():
        if not quer or k in quer:
            g()
    print(len(quer or FIGURAS), 'figuras em', IMG)
