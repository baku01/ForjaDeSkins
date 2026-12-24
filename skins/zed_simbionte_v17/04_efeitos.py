"""Efeitos do simbionte: tudo é gosma. Nenhuma textura do Zed fica com o desenho antigo; tempo, tamanho e alcance ficam.

Cor: gelo é a borda que se lê, índigo é a massa, carmim só na ultimate e na morte (o que machuca de verdade)."""
import re
import numpy as np
from PIL import Image
import gosma
from comum import COMO, FISICA, LINGUA, MODELOS, P, TENT, TRILHA, aranha
from forja import efeitos as ef, formas as fo, formatos as fm, grafo, vfx
from forja.esqueleto import Esqueleto
from forja.pintura import degrau, desfocar, hexa, luz, misturar, rampa, ruido
from forja.projeto import paralelo

CARMIM, GELO, INDIGO = (1., .10, .16), (.46, .74, 1.), (.26, .30, .80)
FRIA, QUENTE = ef.bicolor(GELO, INDIGO), ef.bicolor(CARMIM, INDIGO)
PART = 'assets/characters/zed/skins/skin13/particles/'
PASTA_VFX = 'Characters/Zed/Skins/Skin13/Particles'
PROPRIA = 'ASSETS/Characters/Zed/Skins/Skin13/Particles/Simbionte_'
# arquivos de outras skins ou da base que o efeito usa: viram próprios, sem tocar no original
TROCAS = {'kayn_skin02_assassin_r_lensflare': PROPRIA + 'Clarao.tex', 'leona_skin02_spark_blue': PROPRIA + 'Pingo.tex',
          'kayn_skin02_avatarcolor_slayer_mask': PROPRIA + 'Dissolve.tex', 'zed_shadowwisps': PROPRIA + 'Fiapos.tex',
          'zed_w_groundshadow': PROPRIA + 'Mancha.tex'}
# camadas que eram luz e passam a ser matéria
CORPO = ('exit_smoke', 'nokill_smoke', 'trail_smoke', 'e_erosion_red', 'flames_04', 'q_trail.tex', 'q_missile.tex', 'r_spike', 'w_missile')
TINTA = (1., 1., 1.)
# texturas brancas que servem a várias habilidades: quem dá a cor é o sistema (carmim na ultimate, gelo no resto)
NEUTRAS = ('gold_glow', 'sparks', 'lensflare.tex', 'shrine_spark', 'r_ball_lightning')
# brilho devolvido onde `./f vfx` mostrou que o inimigo leria pior que no original (gosma é escura; a borda compensa)
GANHO = {'ba_tar': 2.2, 'q_tar_double': 2.2, 'passive_proc': 2., 'ba_cas_1': 1.5, 'ba_cas_2': 1.5, 'q_mis_child': 3., 'r_dash': 5., 'recall_spin': 1.5, 'r__child': 1.5,
         'idle_weapons': 1.7, 'w_mis': 1.6, 'r_tar_impact': 1.6, 'cloneswap_buf': 2.}


FEITOS = {}


def quente(nome):
    return bool(re.search(r'_r_|_r__|death|dissolve', nome.lower()))


def pintar(b):
    n = 0
    for s in {fm.valor(x, 'particleName') for x in ef.sistemas(b)}:
        n += ef.tingir(b, QUENTE if quente(s) else FRIA, s)
    for nome, em in ef.emissores(b):
        f = fm.campo(em, 'texture')
        if f is not None and any(x in f.dado.lower() for x in NEUTRAS):
            if not list(ef.cores(em)):                                 # camada sem cor no BIN: a textura leva a cor
                f.dado = PROPRIA + ('Quente_' if quente(nome) else 'Fria_') + f.dado.split('/')[-1]
                continue
            t = np.array((1., .26, .32) if quente(nome) else GELO)
            for c in ef.cores(em):
                if min(c[:3]) > .7 * max(c[:3]) > 0:
                    c[:3] = [float(x) for x in np.array(c[:3]) * t]
    m = ef.encorpar(b, CORPO, TINTA)
    for k, v in GANHO.items():
        ef.ganho(b, k, v)
    ef.ganho(b, 'r_cas', .2, alfa=2.2)
    ef.ganho(b, 'z_joke_goo', 1.9, alfa=1.4)
    ef.ganho(b, 'q_mis', .22, ('q_missile_blur', 'gold_glow'))                         # senão o clarão lava o preto do shuriken
    t = ef.trocar_textura(b, TROCAS)
    novos = gosma.sistemas()                    # habilidades, golpes, clone e portais: emissores e malhas nossos, nada da Riot por baixo
    feitos = {k: r for k, v in novos.items() if (r := gosma.compor(b, k, v)) is not None}
    FEITOS.update(feitos)
    if gosma.SINT + 'W_Mis' in feitos:          # os que a Riot não tem moram ao lado dos irmãos
        for sis, em in gosma.novos().values():
            vfx.criar(b, sis, em, PASTA_VFX)
    return n, m, t, f'{len(feitos)} sistemas compostos do zero'


def virar_suave(m, b):
    """Braços das costas e língua se atrasam quando ele vira (física do jogo), só na corrida e na espera: o resto é o gravado."""
    E = Esqueleto(P.novo(P.rel(m, 'skl')))
    k = grafo.seguir_caminho(b, FISICA, amortece=5, arrasto=0, so_nas_curvas=True, distancia=100, mistura=300, angulo=5)
    anim = fm.ler_bin(P.novo(P.rel(m, 'bin_anim')))
    n = grafo.trilha(P, anim, E, [c[:2] for c in FISICA], TRILHA, como=COMO, modelo=m)
    fm.gravar_bin(P.saida(P.rel(m, 'bin_anim')), anim)
    print(f'{m}: {k} cadeias com física nas curvas, ligada em {n} clipes')


def bins():
    for m in MODELOS:
        rel = P.rel(m, 'bin')
        b = fm.ler_bin(P.orig(rel))
        # camada de galáxia que rola sobre o corpo e brilho dourado: usavam a UV antiga, virariam manchas
        r = ef.material(b, AdditiveStrength_G=(0, 0, 0, 0), Bloom_Color=(.55, .62, .78, 0), Bloom_color=(.55, .62, .78, 0),
                        Additive_Intensity=(0, 0, 0, 0), Addative_Color=(.10, .12, .16, 0), AdditiveScroll_ColorTint_G=(.5, .55, .65, 0),
                        Bloom_Intensity=(.10, 0, 0, 0), Dark_Color=(.02, .025, .035, .78), Light_Color=(.30, .34, .42, .62))
        n = pintar(b)
        for c, (sis, _) in gosma.novos().items():
            assert vfx.chave(b, c, f'{PASTA_VFX}/{sis}'), f'{m}: sem ResourceResolver para {c}'
        virar_suave(m, b)
        fm.gravar_bin(P.saida(rel), b)
        print(f'{m}: {n} (cores, luz->matéria, texturas próprias), materiais {r}')
    for l in fm.ler_bin(P.orig(P.rel('principal', 'bin'))).links:
        if any(re.search(x, l, re.I) for x in P.cfg['ligados']):
            b = fm.ler_bin(P.orig(l.lower()))
            n = pintar(b)
            fm.gravar_bin(P.saida(l.lower()), b)
            print(f'{len(ef.sistemas(b))} efeitos em BIN ligado: {n} (cores, luz->matéria, texturas próprias)')


def disco(n):
    Y, X = (np.mgrid[0:n, 0:n] + .5) / n * 2 - 1
    return X, Y, np.hypot(X, Y), np.arctan2(Y, X)


def borrifo(n, dentro=.60, fora=.92, sem=3):
    """Anel de gosma: borda rasgada com respingos soltos."""
    X, Y, r, a = disco(n)
    p = np.stack([np.cos(a), np.sin(a), 0 * a], -1)
    fio = ruido(p, 3.2, 4, sem, True)
    m = degrau(r, dentro - .10 * fio, dentro + .03) * (1 - degrau(r, dentro + .10 + .5 * (fora - dentro) * fio ** 2, dentro + .15 + .6 * (fora - dentro) * fio ** 2))
    gota = ruido(np.stack([X, Y, 0 * X], -1), 9, 2, sem + 5)
    return np.clip(m + degrau(gota, .72, .77) * degrau(r, dentro, dentro + .1) * (1 - degrau(r, fora - .1, fora)), 0, 1)


def emblema(n, escala=.62, y0=0.):
    X, Y, _, _ = disco(n)
    return aranha(np.abs(X) * .345 / escala, 1.50 - (Y - y0) * .245 / escala)


def sprites():
    def grava(nome, cor, alfa):
        fm.gravar_tex(P.saida(PART + nome), np.dstack([cor, alfa]) * 255, P.orig(PART + nome))
    # marca da ult: símbolo branco com halo carmim, borda de gosma
    n = 256
    e = emblema(n, .74)
    h = np.clip(desfocar(e, 7) * 1.7, 0, 1)
    grava('zed_skin13_r_mark_overhead.tex', misturar(np.broadcast_to(hexa('#c1101f'), (n, n, 3)), hexa('#ffffff'), e), np.clip(e + .8 * h, 0, 1))
    n = 512
    e, b = emblema(n, .40), borrifo(n)
    h = np.clip(desfocar(np.maximum(e, b), 8) * 1.5, 0, 1)
    grava('zed_skin13_r_indicator.tex', misturar(np.broadcast_to(hexa('#a30c1a'), (n, n, 3)), hexa('#fff4f2'), np.maximum(e, .85 * b)), np.clip(np.maximum(e, b) + .6 * h, 0, 1))
    # shuriken do Q: três garras de gosma com fio branco
    a = fm.ler_tex(P.orig(PART + 'zed_skin13_q_missile.tex')).astype(float) / 255
    n = len(a)
    X, Y, r, t = disco(n)
    g = np.zeros((n, n))
    for k in range(3):
        d = (t - 2 * np.pi * k / 3 - 1.15 * r + np.pi) % (2 * np.pi) - np.pi
        larg = .62 * np.clip(1 - r / .97, 0, 1) ** .75 + .02
        g = np.maximum(g, 1 - degrau(np.abs(d) * np.maximum(r, .12) / np.maximum(larg * (.35 + .5 * r), 1e-3), .75, 1.05))
    g = np.maximum(g, 1 - degrau(r + .06 * ruido(np.stack([X, Y, 0 * X], -1), 5, 2, 4), .27, .31)) * (r < .97)
    miolo = np.clip(desfocar(g, 2.2) * 1.5 - .75, 0, 1)
    p = np.stack([X, Y, 0 * X], -1)
    c = rampa(np.clip(1.05 - 1.15 * miolo + .30 * ruido(p, 9, 3, 2, True) * miolo, 0, 1), [0, .3, .6, 1], ['#040507', '#1b212c', '#8f9cb2', '#ffffff'])
    grava('zed_skin13_q_missile.tex', c, g)
    # rastro borrado do shuriken: a mesma garra, sem borda dura e girada para trás
    q = PART + 'zed_skin13_q_missile_blur.tex'
    m = fm.ler_tex(P.orig(q))
    x = np.mean([ np.asarray(Image.fromarray(np.uint8(g * 255)).rotate(-5 * i)) for i in range(7)], 0) / 255
    fm.gravar_tex(P.saida(q), fo.vestir(desfocar(x, 3) + 1e-4 * -r, m, ACESA, liso=True), P.orig(q))
    # glifo aditivo do chão: símbolo só em contorno
    e = emblema(256, .52)
    x = np.clip(desfocar(e, 2.5) - .6 * e, 0, 1) * 1.8 + .35 * borrifo(256, .72, .97, 9)
    q = P.orig(PART + 'zed_skin13_r_glyph.tex')
    k = fm.ler_tex(q).shape[0]
    x = np.repeat(np.repeat(x, k // 256, 0), k // 256, 1) if k >= 256 else x[::256 // k, ::256 // k]
    fm.gravar_tex(P.saida(PART + 'zed_skin13_r_glyph.tex'), np.clip(x, 0, 1)[..., None] * hexa('#ff2a38') * 255, q)


ESCURA = ['#07060d', '#0f0d1c', '#191a38', '#4468c4', '#b4d8ff', '#ffffff']         # matéria: tapa o fundo
ACESA = ['#1a2f86', '#2f5cc8', '#62a0f5', '#b4dcff', '#ffffff']                       # luz: soma
BRASA = ['#5a0a1c', '#a81430', '#ff3346', '#ffb0a8', '#ffffff']
OSSO = ['#3a3f58', '#8e9cc0', '#d8e6fa', '#ffffff', '#ffffff']                       # presa
SANGUE = ['#0c0408', '#2a0714', '#7a0c20', '#ff3346', '#ffd9d2']
B = 2                                                                                 # desenha com o dobro e reduz


def _cel(h, w, n, sem, centro=0., teia=True):
    a, b = fo.celulas(h, w, n, sem, True, centro)
    X, Y = fo.grade(h, w)
    return -(b - a) if teia else -a


def receitas():
    """nome (sem prefixo) -> (campo(h, w), cores). Cores None = branca, o BIN tinge."""
    f = fo
    raio = lambda s: lambda h, w: f.trama(h, w, s, 1, .15, .06)
    r = {
        # raios viram cordões que esticam
        'e_ball_lightning': (raio(11), ACESA), 'q_ball_lightning': (raio(12), None), 'r_ball_lightning': (raio(13), None),
        'w_lightning_disc': (lambda h, w: f.trama(h, w, 14, 2, .06, .030, 5, .5, .14), None),
        'q_trail02': (lambda h, w: f.trama(h, w, 21, 2, .13, .10, 5), None), 'r_trail02': (lambda h, w: f.trama(h, w, 22, 2, .13, .10, 5), None),
        'z_trail02': (lambda h, w: f.trama(h, w, 23, 2, .13, .10, 5), None),
        'q_ribbon_03soft': (lambda h, w: f.trama(h, w, 24, 5, .10, .07, 14, .5, .8), ESCURA), 'r_ribbon_03soft': (lambda h, w: f.trama(h, w, 25, 5, .10, .07, 14, .5, .8), ESCURA),
        'kayne_skin13_q_trail': (lambda h, w: f.trama(h, w, 26, 4, .16, .08, 9, .5, .7), ESCURA),
        'trail': (lambda h, w: f.trama(h, w, 27, 5, .10, .020, 26, .5, .8), None), 'slayer_w_cone_dark': (lambda h, w: f.trama(h, w, 28, 5, .12, .020, 26, .5, .8), None),
        'slashult': (lambda h, w: f.trama(h, w, 29, 3, .06, .05, 6, .5, .4), None),
        'z_sphereerode': (lambda h, w: f.trama(h, w, 30, 7, .04, .018, 20, .5, .95), None),
        'r_beam_mult': (lambda h, w: f.trama(h, w, 31, 5, .05, .07, 9, .5, .6), SANGUE),
        # clarões pontudos e fogo viram respingo, jorro e cortina
        'q_flares_03': (lambda h, w: f.coroa(h, w, .25, 14, 2), None), 'r_flares_03': (lambda h, w: f.coroa(h, w, .25, 12, 8, .06), None),
        'slauer_r_mark_target': (lambda h, w: f.coroa(h, w, .27, 11, 5), None),
        'primary_e_tar_exit_smoke': (lambda h, w: f.jorro(h, w, 3), ESCURA), 'primary_r_tar_pop_nokill_smoke': (lambda h, w: f.jorro(h, w, 9, 9), ESCURA),
        'primary_e_trail_smoke': (lambda h, w: f.cortina(h, w, 4), ESCURA), 'trail_smoke_02': (lambda h, w: f.cortina(h, w, 6), ESCURA),
        'e_erosion_red': (lambda h, w: f.cortina(h, w, 7), ESCURA), 'w_up_cylinder': (lambda h, w: f.cortina(h, w, 8, 1.05, .80, 15, 0, .030), ACESA),
        'taunt_v01': (lambda h, w: f.cortina(h, w, 9, .95, .34, 22, 4, .045), None),
        # fumaça vira bolha
        'primary_r_cas_poof': (lambda h, w: f.lobulos(h, w, .24, 18, 7), None),
        'z_smokeclouds_02': (lambda h, w: f.quadros(h, w, 2, 2, lambda a, b, k: f.lobulos(a, b, .26, 16, 40 + k)), None),
        'r_erosion_clouds': (lambda h, w: _cel(h, w, 26, 41, teia=False), None),
        'q_mult': (lambda h, w: _cel(h, w, 14, 42, teia=False), None), 'r_mult': (lambda h, w: _cel(h, w, 14, 43, teia=False), None),
        'einstein_04_mult': (lambda h, w: _cel(h, w, 16, 44), None), 'q_thresh_skin05_q_einstein_01_mult': (lambda h, w: _cel(h, w, 12, 45), None),
        # discos e brilhos: borda de líquido
        'e_poptext01': (lambda h, w: f.lobulos(h, w, .22, 26, 50), None), 'r_energycircle02': (lambda h, w: f.lobulos(h, w, .24, 40, 51), None),
        'q_dash_sub': (lambda h, w: brilho(h, w, 52, .10), None), 'r_dash_sub': (lambda h, w: brilho(h, w, 53, .10), None),
        # faíscas viram pingos
        'q_sparks': (lambda h, w: f.gota(h, w, .055, .13, 60), None), 'sparks': (lambda h, w: f.gota(h, w, .055, .13, 61), None),
        'r_sparks': (lambda h, w: f.gota(h, w, .055, .13, 62), SANGUE), 'sparks_blue': (lambda h, w: f.gota(h, w, .05, .10, 63), None),
        'z_z_shrine_spark': (lambda h, w: f.gota(h, w, .05, .10, 64), None), 'q_tar': (lambda h, w: f.coroa(h, w, .05, 9, 65, .05, .20), ACESA),
        # folhas de quadros
        'splirt_4x2': (lambda h, w: f.quadros(h, w, 2, 4, lambda a, b, k: fiapo(a, b, 70 + k)), ESCURA),
        'z_flames_04': (lambda h, w: f.quadros(h, w, 2, 4, lambda a, b, k: fiapo(a, b, 80 + k, 3)), ESCURA),
        'z_rock_debris': (lambda h, w: f.quadros(h, w, 2, 2, lambda a, b, k: f.lobulos(a, b, .22, 9, 90 + k)), ESCURA),
        # ossos do símbolo: garras
        'r_spike': (lambda h, w: garras(h, w, 1), SANGUE), 'w_missile': (lambda h, w: garras(h, w, 2), OSSO),
    }
    for i, n in enumerate(('aura_self', 'common_aura_self', 'glow-soft', 'kayne_skin13_e_gold_glow', 'kayne_skin13_r_slayer_glow', 'hit_mult', 'idle_glow', 'w_add_glow')):
        r[n] = (lambda h, w, i=i: brilho(h, w, 100 + i, .22), {4: SANGUE}.get(i))
    for i, n in enumerate(('assassin_z_lensflare', 'lensflare', 'primary_r_lensflare')):
        r[n] = (lambda h, w, i=i: reflexo(h, w, 110 + i), SANGUE if i == 2 else None)
    return r


def brilho(h, w, sem, quebra):
    """Clarão redondo com contorno de líquido: o centro continua legível, a borda deixa de ser círculo."""
    X, Y = fo.grade(h, w)
    x, y = X - w / h / 2, Y - .5
    a = np.arctan2(y, x)
    k = ruido(np.stack([np.cos(a), np.sin(a), 0 * a], -1), 1.6, 3, sem) - .5
    return -np.hypot(x, y) * (1 + quebra * 2 * k * degrau(np.hypot(x, y), .03, .22))


def reflexo(h, w, sem):
    """Brilho deitado de superfície molhada: um risco com três quebras."""
    X, Y = np.mgrid[0:h, 0:w][::-1]
    x, y = (X + .5) / w * 2 - 1, (Y + .5) / h * 2 - 1
    n = ruido(np.stack([x * 1.5, 0 * x, 0 * x + sem], -1), 3, 3, sem) - .5
    return -np.hypot(x * .9, (y - .25 * n) * (1.5 + 3 * np.abs(x)))


def garras(h, w, quantas):
    """Garra(s) de gosma curvada(s), ponta para baixo."""
    L, r, C = w / h, np.random.default_rng(3), []
    for i in range(quantas):
        s = -1 if quantas == 2 and i else 1
        c = L * (.5 if quantas == 1 else .5 - s * .33)
        t = np.linspace(0, 1, 30)
        C.append((np.c_[c + s * (.10 * np.sin(np.pi * t * 1.05) - .03), .10 + .80 * t], .075 * np.sin(np.pi * np.clip(t * .82 + .18, 0, 1)) ** .8 + .004))
        for y0, l in ((.24, .16), (.40, .13)):
            C.append(fo.broto(r, (c + s * .05, y0), np.pi / 2 - s * (.2 if y0 < .3 else 2.6), l, .030, s * .9))
    return fo.fios(h, w, C)


def fiapo(h, w, sem, n=1):
    """Fiapos soltos que se enrolam (`n` saindo do mesmo pé), com uma gota ao lado."""
    r, L = np.random.default_rng(sem), w / h
    C = []
    for i in range(n):
        q, a = fo.broto(r, (L * .5, .84), -np.pi / 2 + r.uniform(-.3, .3), .74 * (1 - .28 * i), .085 * min(L, 1) ** .5, r.uniform(-1.5, 1.5))
        q[:, 0] = np.clip(q[:, 0], .15 * L, .85 * L)
        C.append((q, a))
    return fo.fios(h, w, [*C, (np.array([[L * r.uniform(.25, .75), r.uniform(.15, .5)]]), np.array([.035]))])


def dados():
    """Texturas-dado: por onde o efeito some. Teia e bolha no lugar de fumaça, raio e grade; a quantidade é a mesma."""
    raio = lambda s: lambda h, w: fo.trama(h, w, s, 1, .15, .06)
    return {'ball_lightning_erode': raio(11), 'e_ball_lightning_erode': raio(11), 'q_ball_lightning_erode': raio(12), 'r_ball_lightning_erode': raio(13),
            **{n: (lambda h, w, i=i, k=k, t=t: _cel(h, w, k, 200 + i, .5, t)) for i, (n, k, t) in enumerate((
                ('e_erosion_02', 18, False), ('e_wall_erosion', 24, False), ('q_wall_erosion', 24, False), ('r_wall_erosion', 30, False), ('r_spike_erode', 18, False),
                ('r_erosion', 34, True), ('erode_03', 9, False), ('texture_mult2', 9, False), ('w_trail_mult', 14, True), ('z_trail_mult', 14, True),
                ('q_smokeerosiont', 20, True), ('r_smokeerosiont', 20, True), ('r_energyerosiont', 12, True)))}}


LUZ = ('aura_self', 'common_aura_self', 'glow-soft', 'kayne_skin13_e_gold_glow', 'kayne_skin13_r_slayer_glow', 'hit_mult', 'idle_glow', 'w_add_glow', 'assassin_z_lensflare',
       'lensflare', 'primary_r_lensflare', 'q_dash_sub', 'r_dash_sub', 'q_sparks', 'r_sparks', 'sparks', 'sparks_blue', 'z_z_shrine_spark', 'q_tar', 'r_beam_mult')


def malhas():
    # anel de energia = alcance da habilidade: o tamanho é informação de jogo, fica o da Riot
    q = [x for x in sorted((P.original / PART).glob('*.scb')) if 'energyring' not in x.name]
    for x in P.saida(PART + 'x').parent.glob('*energyring.scb'):
        x.unlink()
    for i, x in enumerate(q):
        fm.mover_scb(x, P.saida(PART + x.name), fo.ondular(fm.ler_scb(x)[0], .10, i))
    print(len(q), 'malhas de efeito onduladas')


def variantes():
    """Versões já coloridas das neutras que o BIN passou a pedir."""
    r = set()
    for q in P.pacote.rglob('*.bin'):
        for _, em in ef.emissores(fm.ler_bin(q)):
            t = (fm.valor(em, 'texture') or '').lower()
            if 'simbionte_fria_' in t or 'simbionte_quente_' in t:
                r.add(t)
    for t in sorted(r):
        tom, nome = t.split('simbionte_')[1][:-4].split('_', 1)
        q = P.orig(PART + nome + '.tex')
        m, nome = fm.ler_tex(q), nome.replace('zed_skin13_', '')
        fm.gravar_tex(P.saida(t), fo.vestir(receitas()[nome][0](m.shape[0] * B, m.shape[1] * B), m, ACESA if tom == 'fria' else BRASA, liso=nome in LUZ), q)
    print('coloridas:', ', '.join(x.split('_', 4)[-1] for x in sorted(r)))


def fazer(nome):
    rel = PART + ('' if (P.original / PART / f'{nome}.tex').exists() else 'zed_skin13_') + nome + '.tex'
    m, formato = fm.ler_tex(P.orig(rel)), P.orig(rel)
    if m.shape[-1] == 3 and any(c in rel for c in CORPO):              # matéria precisa de alfa: sem ele apareceria um quadrado preto
        m, formato = np.dstack([m, np.minimum(255, 2. * m.max(-1))]), P.orig(PART + 'zed_skin13_r_spike.tex')
    if 'w_up_cylinder' in rel:                                         # o que aparece é cor × alfa: a coluna é tênue
        m = np.dstack([m[..., :3], m[..., :3].max(-1) / 255. * m[..., 3]])
    h, w = (B * x for x in m.shape[:2])
    d = dados().get(nome)
    if d:
        x = fo.dado(d(h, w), m)
    else:
        campo, cores = receitas()[nome]
        x = fo.vestir(campo(h, w), m, cores, liso=nome in LUZ)
    fm.gravar_tex(P.saida(rel), x, formato)
    return nome


def proprias():
    """Os arquivos que eram de outra skin ou da base."""
    def m(n):
        q = P.orig(PART + n + '.tex')
        return fm.ler_tex(q), q

    def g(nome, x, q):
        fm.gravar_tex(P.saida((PROPRIA + nome).lower() + '.tex'), x, q)
    a, q = m('zed_skin13_primary_r_lensflare')
    g('clarao', fo.vestir(reflexo(a.shape[0] * B, a.shape[1] * B, 120), a, SANGUE, liso=True), q)
    a, q = m('zed_skin13_sparks_blue')
    g('pingo', fo.vestir(fo.gota(a.shape[0] * B, a.shape[1] * B, .05, .12), a, ACESA, liso=True), q)
    a, q = m('zed_skin13_w_trail_mult')
    g('dissolve', fo.dado(_cel(a.shape[0] * B, a.shape[1] * B, 16, 121), a), q)
    a, q = m('zed_skin13_primary_e_tar_exit_smoke')
    a = np.tile(a, (4, 4, 1))
    g('fiapos', fo.vestir(fo.quadros(1024, 1024, 4, 4, lambda h, w, k: fiapo(h, w, 130 + k)), a, ESCURA), q)
    a, q = m('aura_self')
    a = np.tile(a, (2, 1, 1))
    g('mancha', fo.vestir(fo.quadros(512, 256, 2, 1, lambda h, w, k: fo.coroa(h, w, .16, 11, 150 + k, .15, .12)), a, ESCURA), q)


def paleta():
    """Faixas de cor (uma por linha): cada faixa vai do índigo ao gelo; as três de baixo, da morte, vão ao carmim."""
    q = P.orig(PART + 'zed_skin13_flame_trail_gradient.tex')
    a = fm.ler_tex(q).astype(float) / 255
    L, k = luz(a), np.arange(len(a)) / len(a)
    c = np.where((k > .75)[:, None, None], rampa(L, np.linspace(0, 1, 6), SANGUE[:1] + SANGUE), rampa(L, np.linspace(0, 1, 6), ESCURA))
    fm.gravar_tex(P.saida(PART + 'zed_skin13_flame_trail_gradient.tex'), c * 255, q)


def distorcoes():
    """Onda de choque: o anel empurra a imagem com borda de respingo, não de círculo perfeito."""
    for i, n in enumerate(('common_distort-shockwave', 'orianna_base_e_distort-wave')):
        q = P.orig(PART + n + '.tex')
        a = fm.ler_tex(q)
        fm.gravar_tex(P.saida(PART + n + '.tex'), fo.onda(degrau(brilho(*a.shape[:2], 160 + i, .30), -.47, -.36), a), q)


if __name__ == '__main__':
    gosma.malhas()
    gosma.texturas()
    bins()
    falta = set(gosma.sistemas()) - set(FEITOS)
    if falta:
        raise SystemExit(f'sistemas que não existem no BIN: {falta}')
    sprites()
    proprias()
    variantes()
    paleta()
    distorcoes()
    malhas()
    print(len(list(paralelo([(fazer, n) for n in (*receitas(), *dados())], 3))), 'texturas de efeito redesenhadas')
    fria = [x.lower() for x in P.cfg['modelo']['principal']['texturas'].values() if 'joke' in x or 'dance' in x]
    for x in fria:
        ef.recolorir_tex(P.orig(x), P.saida(x), FRIA)
