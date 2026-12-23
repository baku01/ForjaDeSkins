"""Pranchas dos efeitos visuais em base/imagens/: um efeito aberto camada por camada, um exemplo de cada papel e as faixas de cor contra o guia da Riot.

Tudo é desenhado das malhas e texturas do jogo instalado pela prévia aproximada (forja/previa_vfx.py): triângulos cheios, câmera do jogo, sem bloom, material nem física. Só a imagem final fica no disco.
"""
import json
import shutil
import tempfile
from contextlib import contextmanager, nullcontext
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from . import BASE, banco
from .efeitos_censo import RESUMO, Texturas, emissor
from .efeitos_resumo import abrir_previa, tipo_da_camada
from .. import formatos as fm
from ..formatos import nu, valor
from ..previa_vfx import OLHO, _giro

SAIDA = BASE / 'imagens'
FUNDO, PAPEL, TEXTO, FRACO, LINHA = (14, 17, 23), (24, 29, 38), (236, 240, 246), (156, 167, 184), (58, 68, 86)
CORES = dict(interface=(57, 135, 229), personagem=(25, 158, 112), vfx=(201, 133, 0), cenario=(144, 133, 233))       # conferidas para daltonismo sobre FUNDO; toda faixa tem nome ao lado
ANATOMIA = ('ahri', 27, 'Ahri_Skin27_E_tar', 460., 'Ahri Florescer Espiritual: o encanto (E) acerta o alvo')


def fonte(n, forte=False):
    for p in (f'/System/Library/Fonts/Supplemental/Arial{" Bold" if forte else ""}.ttf', f'/usr/share/fonts/truetype/dejavu/DejaVuSans{"-Bold" if forte else ""}.ttf', f'C:/Windows/Fonts/arial{"bd" if forte else ""}.ttf'):
        if Path(p).exists():
            return ImageFont.truetype(p, n)
    return ImageFont.load_default(n)


class Folha:
    def __init__(self, w, h):
        self.im = Image.new('RGB', (w, h), FUNDO)
        self.d = ImageDraw.Draw(self.im)

    def txt(self, x, y, s, n=22, cor=TEXTO, forte=False, meio=False, direita=False, cabe=None):
        f = fonte(n, forte)
        while cabe and f.getlength(s) > cabe and n > 17:
            n -= 1
            f = fonte(n, forte)
        self.d.text((x, y), s, cor, f, anchor='ma' if meio else 'ra' if direita else 'la')
        return f.getlength(s)

    def paragrafo(self, x, y, s, larg, n=22, cor=FRACO, passo=1.32):
        f, linha = fonte(n), ''
        for p in s.split():
            if f.getlength(linha + ' ' + p) > larg and linha:
                self.d.text((x, y), linha, cor, f)
                y, linha = y + int(n * passo), p
            else:
                linha = (linha + ' ' + p).strip()
        self.d.text((x, y), linha, cor, f)
        return y + int(n * passo)

    def foto(self, x, y, a):
        a = np.uint8(np.clip(a, 0, 1) * 255) if a.dtype != np.uint8 else a
        self.im.paste(Image.fromarray(a), (int(x), int(y)))

    def salvar(self, nome):
        SAIDA.mkdir(parents=True, exist_ok=True)
        self.im.save(SAIDA / nome, optimize=True)
        print(SAIDA / nome, self.im.size, flush=True)


@contextmanager
def palco(ch, skin):
    d = tempfile.mkdtemp(prefix='vfx_prancha_')
    v, f = abrir_previa(ch, skin, d)
    try:
        yield v, f
    finally:
        f.fecha()
        shutil.rmtree(d, ignore_errors=True)


def _menor(a, k=2):
    h, w = a.shape[0] // k, a.shape[1] // k
    return a[:h * k, :w * k].reshape(h, k, w, k, 3).mean((1, 3))


def num(x, c=2):
    return f'{x:.{c}f}'.replace('.', ',')


def mil(n):
    return f'{n:,}'.replace(',', '.')


# ------------------------------------------------------------------ anatomia
def anatomia():
    ch, skin, nome, larg, titulo = ANATOMIA
    W, borda = 1920, 40
    with palco(ch, skin) as (v, f):
        T = Texturas(f)
        E = v.S[nome]
        fichas = [emissor(e, T) for e in E]
        ordem = [k for _, k in sorted((L['passe'], k) for k, (L, X) in enumerate(fichas) if X['desenha'] and not L['desligado'])]
        tam = (W - 2 * borda - 10 * (len(ordem) - 1)) // len(ordem)
        q = lambda es, t: _menor(_so(v, nome, es, t, 2 * tam, larg))
        fim = max(X['atraso'] + (X['dura'] or 0) + X['vida'] for _, X in fichas)
        auge = {}
        for k in ordem:                                        # o instante em que a camada sozinha mais muda o chão
            X = fichas[k][1]
            ts = X['atraso'] + np.linspace(.02, .95, 26) * ((X['dura'] or 0) + X['vida'])
            auge[k] = max(ts, key=lambda t: np.abs(_so(v, nome, [E[k]], t, 90, larg) - _so(v, nome, [], 0., 90, larg)).sum())
        todas = max(np.linspace(.02, fim * .9, 30), key=lambda t: np.abs(_so(v, nome, E, t, 90, larg) - _so(v, nome, [], 0., 90, larg)).sum())
        so = [q([E[k]], auge[k]) for k in ordem]
        soma = [q([E[j] for j in ordem[:i + 1]], todas) for i in range(len(ordem))]
        ts = fim * np.linspace(.03, .97, len(ordem)) ** 1.25
        filme = [q(E, t) for t in ts]
    H = 596 + 3 * tam + 46 * len(ordem) + 46
    F = Folha(W, H)
    F.txt(borda, 28, 'Um efeito é uma pilha de camadas curtas', 46, forte=True)
    F.txt(borda, 86, f'{titulo}  ·  {nome}  ·  {len(ordem)} camadas, {num(fim)} s', 24, FRACO)
    pal = [(255, 134, 172), (255, 198, 92), (120, 205, 255), (186, 150, 255), (110, 226, 172), (255, 156, 96), (140, 168, 255), (222, 226, 120), (236, 130, 230), (120, 230, 230)]
    y = 140
    F.txt(borda, y, '1. Cada camada sozinha, no instante em que mais aparece', 28, forte=True)
    y += 44
    for i, k in enumerate(ordem):
        L = fichas[k][0]
        x = borda + i * (tam + 10)
        F.foto(x, y, so[i])
        F.d.rectangle((x, y, x + tam - 1, y + 5), pal[i % 10])
        F.txt(x, y + tam + 8, f'{i + 1}. {tipo_da_camada(L["primitiva"], L["mistura"], L["vida_s"], L["vivas"], L["no_chao"], L["distorce"])}', 21, pal[i % 10], True, cabe=tam)
        F.txt(x, y + tam + 34, f'{ {"fabrica": "soma*", "soma": "soma luz", "alfa": "tapa (alfa)"}.get(L["mistura"], L["mistura"])}, t = {num(auge[k])} s', 19, FRACO, cabe=tam)
    y += tam + 78
    F.txt(borda, y, f'2. Empilhando na ordem em que o jogo desenha (t = {num(todas)} s)', 28, forte=True)
    y += 44
    for i, a in enumerate(soma):
        x = borda + i * (tam + 10)
        F.foto(x, y, a)
        F.txt(x, y + tam + 8, '1' if not i else f'1 a {i + 1}', 21, TEXTO, True)
    y += tam + 52
    F.txt(borda, y, '3. O efeito inteiro no tempo', 28, forte=True)
    y += 44
    for i, a in enumerate(filme):
        x = borda + i * (tam + 10)
        F.foto(x, y, a)
        F.txt(x, y + tam + 8, f'{num(ts[i])} s', 21, TEXTO, True)
    y += tam + 52
    F.txt(borda, y, '4. A linha do tempo de cada emissor: altura = opacidade x luz x o que a erosão deixou', 28, forte=True)
    y += 50
    x0, x1 = borda + 470, W - borda - 30
    px = lambda t: x0 + (x1 - x0) * t / fim
    yb = y + 46 * len(ordem)
    for t in np.arange(0, fim + 1e-6, .1):
        F.d.line((px(t), y - 6, px(t), yb), LINHA)
        F.txt(px(t), yb + 6, num(t, 1), 19, FRACO, meio=True)
    F.txt(x1 + 8, yb + 30, 'segundos', 19, FRACO, direita=True)
    for i, k in enumerate(ordem):
        L, X = fichas[k]
        yy = y + 46 * i
        F.txt(borda, yy + 6, f'{i + 1}. {L["nome"]}', 21, pal[i % 10], True, cabe=210)
        F.txt(borda + 225, yy + 7, f'{L["primitiva"]}, x{max(1, round(L["total"] or 1))}', 19, FRACO, cabe=235)
        op = X['op'] / X['op'].max()
        t0, tv = X['atraso'], X['dura'] or 0                   # emissão contínua: a primeira partícula cheia e o resto em traço
        P = [(px(t0 + u * X['vida']), yy + 38 - 32 * o) for u, o in zip(np.linspace(0, 1, 21), op)]
        F.d.polygon([(P[0][0], yy + 38), *P, (P[-1][0], yy + 38)], fill=tuple(int(c * .55) for c in pal[i % 10]))
        F.d.line(P, pal[i % 10], 3)
        if tv:
            F.d.line((px(t0 + X['vida']), yy + 36, px(min(t0 + tv + X['vida'], fim)), yy + 36), pal[i % 10], 3)
    F.paragrafo(borda, yb + 62, 'Malhas, texturas, cores e curvas lidas do BIN e do WAD instalados; desenho aproximado da Forja (sem bloom nem luz do jogo) sobre um chão liso de valor médio. * mistura não escrita no arquivo: vale o padrão de fábrica, tratado como soma de luz (a prova está em base/VFX.md).', W - 2 * borda, 20)
    F.salvar('vfx_anatomia.png')


def _so(v, nome, es, t, px, larg, **k):
    guarda = v.S[nome]
    v.S[nome] = es
    try:
        return v.quadro(nome, t, px, larg, **k)
    finally:
        v.S[nome] = guarda


# ------------------------------------------------------------------ o boneco
class Boneco:
    """O campeão numa pose do jogo, nas unidades dos efeitos: triângulos cheios com a textura de cor, profundidade e ossos para prender o efeito."""

    def __init__(self, f, ch, skin, clipe=None):
        from . import cor
        from ..estudo import arquivo_do, folhas
        F = cor.Ficha(f, ch, skin)
        a = F.aspecto()
        C = F.grafo()
        base = cor.parado(f, a, C)
        self.E, self.fps, self.W = base['E'], 30., None
        c = next((x for x in folhas(C, fm.H(clipe)) if arquivo_do(x)), None) if clipe else base['clipe']
        if c is not None:
            T, R, S, self.fps, _ = fm.ler_anm(f.arq(arquivo_do(c)), self.E.sk)
            self.W = self.E.fk(T, R, S)
        some = F.esconde()
        self.cor, self.f, self.a, self.F_, self.vis = cor, f, a, F, lambda h: h not in some
        self.k, self.tex = 100. * float(a['escala']), {}
        self.corpos = {}

    def _q(self, q):
        return int(np.clip(round(q), 0, len(self.W) - 1)) if self.W is not None else 0

    def corpo(self, q):
        q = self._q(q)
        if q not in self.corpos:
            X = self.W[q] @ self.E.inv if self.W is not None else None
            self.corpos[q] = self.cor.Corpo(self.f, self.a, self.vis, dict(E=self.E, X=X, nome='pose'), 200)
        return self.corpos[q]

    @staticmethod
    def _jogo(V):
        return np.stack([V[..., 0], V[..., 2], -V[..., 1]], -1)

    def osso(self, nome, q):
        """(giro, posição) do osso, em unidades do jogo; None = o chão embaixo do boneco. Serve também o hash, que é o que o grafo guarda dos ossos sem nome público."""
        i = next((i for i, n in enumerate(self.E.nomes) if nome and nome.lower() in (n.lower(), f'{fm.H(n):08x}')), None)
        if i is None or self.W is None:
            return np.eye(3), np.zeros(3)
        from ..esqueleto import orto
        M = self.W[self._q(q), i]
        J = np.array([[1., 0, 0], [0, 0, 1], [0, -1, 0]])
        return J @ orto(M[None])[0] @ J.T, self._jogo(M[:3, 3]) * self.k

    def textura(self, K, k):
        if k not in self.tex:
            t, _ = self.F_.cor_de(self.a, K.subs[k])
            t = [x for x in t if self.f.tem(x)]
            self.tex[k] = self.f.tex(t[0], 1024)[..., :4] / 255. if t else None
        return self.tex[k]

    def desenhar(self, img, q, px, larg, centro, onde=(0, 0, 0), giro=np.eye(3)):
        """Pinta em img; -> profundidade por pixel"""
        K = self.corpo(q)
        V = self._jogo(K.V) * self.k @ giro.T + onde
        bom = np.array([self.textura(K, k) is not None for k in range(len(K.subs))])
        F, M = K.F[bom[K.M]], K.M[bom[K.M]]
        T = (V - centro) @ OLHO.T
        n = np.cross(T[F[:, 1]] - T[F[:, 0]], T[F[:, 2]] - T[F[:, 0]])
        luz = np.clip(.62 + .42 * np.abs(n @ [.35, .45, .82]) / np.maximum(np.linalg.norm(n, axis=1), 1e-9), 0, 1.1)
        o = np.argsort(T[F][:, :, 2].mean(1))
        F, M, luz = F[o], M[o], luz[o]
        ca = lambda a, t='<f4': np.ascontiguousarray(a, t).tobytes()
        A, dono = nu.rasterizar(ca(np.c_[T[:, 0] / larg + .5, .5 - T[:, 1] / larg]), ca(F, '<i4'), ca(np.c_[K.uv, T[:, 2]]), 3, px, 0.)
        A, dono = np.frombuffer(A, '<f4').reshape(px, px, 3), np.frombuffer(dono, '<i4').reshape(px, px)
        for k in np.unique(M):
            y, x = np.nonzero((dono >= 0) & (M[dono] == k))
            t = self.textura(K, k)
            h, w = t.shape[:2]
            img[y, x] = t[(A[y, x, 1] * h).astype(int) % h, (A[y, x, 0] * w).astype(int) % w, :3] * luz[dono[y, x]][:, None]
        return np.where(dono >= 0, A[..., 2], -1e9)


def cena(v, b, itens, q, px, larg, centro=(0, 90, 0), onde=(0, 0, 0), graus=0., visto=True):
    """O boneco b no quadro q e, por cima, os efeitos: itens = [(sistema, osso ou None, instante em s, deslocamento, voa)]. O osso é seguido quadro a quadro: é dele que a fita tira o caminho."""
    centro, onde, G = np.array(centro, float), np.array(onde, float), _giro((0, graus, 0))
    img = _so(v, itens[0][0], [], 0., px, larg, voa=False, centro=centro)
    v.fundura = b.desenhar(img, q, px, larg, centro, onde, G) if b and visto else None
    for s, osso, t, desl, voa in itens:
        desl = np.array(desl or (0, 0, 0), float)
        if voa:
            v.quadro(s, t, px, larg, centro=centro, img=img, onde=desl, voa=True)
            continue

        def lugar(idade, preso, osso=osso, desl=desl):
            R, p = b.osso(osso, q if preso else q - idade * b.fps) if b else (np.eye(3), np.zeros(3))
            return G @ R, G @ p + onde + desl                  # o efeito herda o giro do osso: o c_buffbone_glb_layout_loc vem virado 180 graus, e sem isso o corte do Viego sai pelas costas
        v.quadro(s, t, px, larg, centro=centro, img=img, voa=False, lugar=lugar)
    v.fundura = None
    return img


# ------------------------------------------------------------------ papéis
# papel, o que faz, (campeão, skin, sistema), clipe, quadro em que o efeito começa, osso, instante em s, largura da vista, centro, legenda; extras: onde (boneco), graus, desl (efeito), voa, alvo (outro campeão)
PAPEIS = (
    ('conjuracao', 'avisa que o golpe vem', ('yasuo', 9, 'Yasuo_Skin09_R_Charge_01'), 'Spell4', 10, '25b67396', .30, 600, (0, 265, 0), 'Nightbringer Yasuo, R', {}),
    ('golpe', 'desenha o caminho da lâmina', ('irelia', 37, 'Irelia_Skin37_BA_Crit_swipe'), 'Crit_Base', 4, 'buffbone_glb_ground_loc', .27, 670, (10, 40, 0), 'Mythmaker Irelia, ataque crítico', {}),
    ('missil', 'leva o golpe até o alvo', ('ahri', 27, 'Ahri_Skin27_Q_mis'), 'Spell1', 9, None, .17, 690, (0, 60, 0), 'Spirit Blossom Ahri, Q', dict(voa=True, onde=(-190, 0, 0), graus=90, desl=(130, 0, 0))),
    ('impacto', 'confirma que acertou', ('kayle', 0, 'Kayle_Base_Q_hit'), None, 0, None, .10, 860, (0, 10, 0), 'Kayle, Q acerta o Garen', dict(alvo=('garen', 0), desl=(0, 190, 0))),
    ('area', 'marca o chão perigoso', ('singed', 0, 'Singed_Base_W_green_pool'), None, 0, None, .75, 860, (20, 50, 0), 'Singed, W', dict(onde=(-215, 0, 60), graus=60, desl=(290, 0, -60))),
    ('indicador', 'mostra onde ainda vai cair', ('aatrox', 31, 'Aatrox_Skin31_Q_Indicator_03'), None, 0, None, .9, 860, (0, 40, 0), 'Prestige DRX Aatrox, terceiro Q', dict(onde=(0, 0, -190))),
    ('rastro', 'segue o que se mexe', ('sett', 76, 'Sett_Skin76_Z_TrailBall'), 'Recall', 213, 'f80fbeb5', .42, 470, (0, 260, 0), 'Prestige HEARTSTEEL Sett, bola no recall', {}),
    ('arma', 'fica presa à arma', ('darius', 14, 'Darius_Skin14_R_Thruster_axe'), 'Spell4', 0, 'buffbone_cstm_weapon_6', 1.05, 470, (0, 120, 0), 'Dreadnova Darius, machado a jato no R', {}),
    ('aura', 'diz em que estado o corpo está', ('kaisa', 0, 'Kaisa_Base_R_Shield_Buf'), None, 0, None, .9, 480, (0, 100, 0), "Kai'Sa, escudo do R", dict(desl=(0, 90, 0))),
    ('recall', 'encena a volta à base', ('darius', 65, 'Darius_Skin65_Recall_weapon_Particle'), 'Recall', 56, 'buffbone_glb_ground_loc', .13, 620, (0, 80, 0), 'Prestige Triumphant General Darius', {}),
    ('morte', 'encerra a cena', ('viego', 43, 'Viego_Skin43_Emote_Death'), 'death', 0, 'buffbone_glb_ground_loc', .75, 560, (0, 70, 0), 'Revenant Reign Viego', {}),
    ('emote', 'faz graça, fora da luta', ('kayn', 20, 'Kayn_Skin20_Emote_Dance_Stage'), 'Dance_Loop', 0, 'c_buffbone_glb_layout_loc', .09, 430, (0, 80, 0), 'HEARTSTEEL Kayn, dança', {}),
)
NOMES = dict(conjuracao='Conjuração', golpe='Golpe', missil='Míssil', impacto='Impacto', area='Área', indicador='Indicador', rastro='Rastro', arma='Arma', aura='Aura', recall='Recall', morte='Morte', emote='Emote', corrida='Corrida', renasce='Renasce', outro='Outro')


def _papel(p, px):
    _, _, (ch, skin, s), clipe, q0, osso, t, larg, centro, _, k = p
    alvo = k.get('alvo')
    with palco(ch, skin) as (v, f), (palco(*alvo) if alvo else nullcontext((None, None))) as (_, g):
        b = Boneco(g or f, *(alvo or (ch, skin)), clipe)
        return _menor(cena(v, b, [(s, osso, t, k.get('desl'), k.get('voa', False))], q0 + t * b.fps, 2 * px, larg, centro, k.get('onde', (0, 0, 0)), k.get('graus', 0)))


def papeis():
    R = json.loads(RESUMO.read_text())
    W, borda, vao, col = 1920, 40, 16, 4
    tam = (W - 2 * borda - vao * (col - 1)) // col
    alto, topo = tam + 134, 172
    F = Folha(W, topo + 3 * alto + 70)
    F.txt(borda, 28, 'Cada efeito tem um trabalho', 46, forte=True)
    F.txt(borda, 90, f'Os doze papéis, com um exemplo real de cada, na câmera do jogo. Números: {mil(R["escopo"]["sistemas_analisados"])} sistemas de {R["escopo"]["skins_medidas"]} skins; valores da mediana.', 24, FRACO)
    from ..projeto import paralelo
    fotos = dict(zip([p[0] for p in PAPEIS], paralelo([(_papel, p, tam) for p in PAPEIS], 2)))
    for i, p in enumerate(PAPEIS):
        x, y = borda + i % col * (tam + vao), topo + i // col * alto
        F.foto(x, y, fotos[p[0]])
        F.txt(x + tam, y + tam + 12, f'{mil(R["papeis"]["por_papel"][p[0]]["sistemas"])} sistemas', 20, FRACO, direita=True)
        F.txt(x, y + tam + 8, NOMES[p[0]], 27, forte=True)
        F.txt(x, y + tam + 42, p[1], 22, TEXTO, cabe=tam)
        a, t = R['anatomia']['por_papel'][p[0]], R['tempo']['por_papel'][p[0]]
        F.txt(x, y + tam + 70, f'{num(a["camadas"][1], 0)} camadas  ·  visível por {num(t["visivel_s"][1])} s  ·  auge em {num(t["pico_s"][1])} s', 19, FRACO, cabe=tam)
        F.txt(x, y + tam + 94, p[9], 19, FRACO, cabe=tam)
    F.txt(borda, topo + 3 * alto + 14, 'Malhas, texturas, ossos e clipes do jogo instalado; desenho aproximado da Forja, sem bloom nem luz. O tempo exclui efeitos sem fim marcado (auras em laço).', 20, FRACO)
    F.salvar('vfx_papeis.png')


# ------------------------------------------------------------------ valor e saturação
def valor_saturacao():
    R = json.loads(RESUMO.read_text())
    G, D = R['guia'], R['conferencia_na_tela']['por_papel']
    W, borda, vao, nome = 1920, 40, 70, 170
    larg = (W - 2 * borda - nome - vao) // 2 - 8
    F = Folha(W, 1590)
    F.txt(borda, 28, 'O guia da Riot contra o que está no jogo', 46, forte=True)
    F.txt(borda, 88, 'Contorno claro: a faixa que o guia de VFX dá. Cor cheia: onde os pixels do jogo caem (cada campeão pesa 1). Barra grossa: 90 % deles; traço branco: a mediana.', 24, FRACO)
    ordem = (('interface', 'Interface', '6 atlas do HUD', 'só indicativo'), ('personagem', 'Personagem', f'{G["personagem"]["n"]["skins"]} skins', 'textura, sem luz'), ('vfx', 'VFX', f'{mil(G["vfx"]["n"]["sistemas"])} sistemas', 'sobre o chão'), ('cenario', 'Cenário', f'{G["cenario"]["n"]["texturas"]} texturas', 'chão do Rift'))
    alto, y0 = 190, 190
    X = [borda + nome, borda + nome + larg + vao]
    for x0, k, t in zip(X, ('valor', 'saturacao'), ('Valor (cinza: 0 preto, 100 branco)', 'Saturação (0 cinza, 100 cor pura)')):
        px = lambda v, x0=x0: x0 + larg * v / 100
        F.txt(x0, y0 - 46, t, 28, forte=True)
        for v in range(0, 101, 20):
            F.d.line((px(v), y0, px(v), y0 + 4 * alto - 18), LINHA)
            F.txt(px(v), y0 + 4 * alto - 12, f'{v} %', 19, FRACO, meio=True)
        for i, (q, *_) in enumerate(ordem):
            y, g, m, c = y0 + i * alto, G[q]['guia'][k], G[q]['medido'][k], CORES[q]
            h = np.array(m['hist'], float)
            base = y + 118
            passo = larg / len(h)
            for j, z in enumerate(h / h.max() * 84):
                F.d.rectangle((x0 + j * passo + 1, base - z, x0 + (j + 1) * passo - 1, base), fill=tuple(int(.45 * a + .55 * b) for a, b in zip(c, FUNDO)))
            a, md, b = m['p5_p50_p95']
            F.d.rounded_rectangle((px(a), base + 7, px(b), base + 21), 4, fill=c)
            F.d.rectangle((px(md) - 2, base + 2, px(md) + 2, base + 26), fill=TEXTO)
            F.d.rounded_rectangle((px(g[0]) - 1, y + 28, px(g[1]) + 1, base + 27), 5, outline=(205, 212, 222), width=2)
            r = f'guia {num(g[0], 0)} a {num(g[1], 0)}   ·   medido {num(a, 0)} a {num(b, 0)}, meio {num(md, 0)}   ·   {num(m["dentro_do_guia_pct"], 0)} % dentro'
            F.txt(x0 + larg, y + 1, r, 20, TEXTO, direita=True)
    for i, (q, n, a, b) in enumerate(ordem):
        y = y0 + i * alto
        F.d.rounded_rectangle((borda, y + 56, borda + 14, y + 70), 3, fill=CORES[q])
        F.txt(borda + 22, y + 48, n, 25, forte=True, cabe=nome - 24)
        F.txt(borda, y + 82, a, 19, FRACO, cabe=nome - 8)
        F.txt(borda, y + 106, b, 19, FRACO, cabe=nome - 8)
    # quem é mais claro
    y = y0 + 4 * alto + 58
    F.txt(borda, y, 'A importância aparece no brilho; na saturação, bem menos', 34, forte=True)
    F.txt(borda, y + 46, f'{R["conferencia_na_tela"]["com_pixel"]} efeitos sorteados (até 60 por papel, um por campeão), desenhados inteiros sobre o chão no instante de mais luz. Mediana de cada papel.', 22, FRACO)
    y += 128
    P = sorted(D, key=lambda p: -D[p]['g95'])
    for x0, k, t in zip(X, ('g95', 's95'), ('Valor que só 5 % dos pixels passam', 'Saturação que só 5 % dos pixels passam')):
        px = lambda v, x0=x0: x0 + larg * v / 100
        F.txt(x0, y - 38, t, 25, forte=True)
        for v in range(0, 101, 20):
            F.d.line((px(v), y, px(v), y + 46 * len(P)), LINHA)
            F.txt(px(v), y + 46 * len(P) + 8, f'{v} %', 19, FRACO, meio=True)
        for i, p in enumerate(P):
            yy, v = y + 46 * i + 23, D[p][k]
            F.d.rounded_rectangle((x0 - 4, yy - 11, px(v), yy + 11), 4, fill=CORES['vfx'])
            F.d.rectangle((x0 - 5, yy - 11, x0 - 1, yy + 11), fill=FUNDO)
            F.txt(px(v) + 10, yy - 12, num(v, 0), 21, forte=True)
    for i, p in enumerate(P):
        F.txt(borda, y + 46 * i + 11, NOMES[p], 21, cabe=108)
        F.txt(borda + nome - 18, y + 46 * i + 13, f'n {D[p]["n"]}', 18, FRACO, direita=True)
    F.im = F.im.crop((0, 0, W, y + 46 * len(P) + 128))
    F.d = ImageDraw.Draw(F.im)
    F.paragrafo(borda, y + 46 * len(P) + 48, 'Guia: "Visual Effects Style Guide" da Riot, faixas lidas nos pixels das páginas 13 (valor) e 19 (saturação). O pico do VFX em 30 a 35 % é o chão da cena por baixo das camadas transparentes. A interface não confirma nem desmente: o atlas guarda todas as peças e estados do HUD, não a tela. Desenho aproximado, sem bloom.', W - 2 * borda, 20)
    F.salvar('vfx_valor_saturacao.png')


def todas(nomes=()):
    for n in nomes or ('anatomia', 'papeis', 'valor_saturacao'):
        globals()[n]()
