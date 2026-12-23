"""O que o censo de efeitos diz: anatomia, tempo, papéis, cor contra o guia da Riot, raridade e ligação com a animação -> base/dados/vfx_resumo.json.

Cada campeão pesa 1: mediana dos sistemas dele, depois comparação pareada entre papéis ou contra a própria base. `ganha` = fração dos campeões em que o primeiro é maior; `efeito` = 2·ganha − 1 (−1 a 1);
p do teste do sinal, corrigido por Benjamini-Hochberg dentro de cada bloco.
"""
import collections
import json
import math
import re
import shutil
import tempfile
import warnings
import numpy as np
from PIL import Image
from . import BASE, banco
from .efeitos_censo import CINZA, FAIXAS, ORDEM, RESUMO, VERSAO, compor, escopo, histo, quantis, sv
from .estatistica import bh

REF = BASE / 'pesquisa/referencias'
FOCO = ('missil', 'impacto')
P = (10, 50, 90)
RARAS = ('mythic', 'legendary', 'ultimate', 'exalted', 'transcendent')


# ------------------------------------------------------------------ o guia, lido nos pixels
def _linhas(a, x, y0, y1, corte):
    """Centros das linhas horizontais que cruzam a coluna x: precisam continuar por 60 px, senão é letra"""
    fundo = a[600, 1200]
    f = lambda c: np.abs(a[y0:y1, c] - fundo).max(1) > corte
    ys = np.flatnonzero(np.all([f(x + k) for k in range(0, 61, 3)], 0)) + y0
    g = np.split(ys, np.flatnonzero(np.diff(ys) > 1) + 1) if len(ys) else []
    return [float(q.mean()) for q in g if len(q) <= 4]


def ler_guia():
    """{valor|saturacao: {disciplina: (de, até) em %}} das páginas 13 e 19, e os três cinzas por disciplina da página 14."""
    r = {}
    for k, arq in (('valor', 'guia_vfx_p13_valor.png'), ('saturacao', 'guia_vfx_p19_saturacao.png')):
        a = np.asarray(Image.open(REF / arq).convert('RGB')).astype(int)
        r[k] = {}
    b = np.asarray(Image.open(REF / 'guia_vfx_p19_saturacao.png').convert('RGB')).astype(int)
    barra = np.flatnonzero(np.abs(b[:1100, 1255] - b[600, 1200]).max(1) > 60)      # a barra do valor escurece até o fundo; a da saturação, no mesmo lugar, mostra onde ela acaba
    topo, base = float(barra.min()), float(barra.max()) + 1
    pc = lambda y: round(float(np.clip(100 * (base - y) / (base - topo), 0, 100)), 1)
    for k, arq in (('valor', 'guia_vfx_p13_valor.png'), ('saturacao', 'guia_vfx_p19_saturacao.png')):
        a = np.asarray(Image.open(REF / arq).convert('RGB')).astype(int)
        L = _linhas(a, 970, 245, 1000, 25)                     # interface e personagem começam mais à esquerda que o cenário
        C = [y for y in _linhas(a, 1060, 245, 1000, 25) if min(abs(y - z) for z in L) > 2]
        V = _linhas(a, 1480, 280, 1000, 25)
        assert len(L) == 4 and len(C) == 2 and len(V) == 2, (k, L, C, V)
        r[k] = dict(interface=(pc(L[1]), pc(L[0])), personagem=(pc(L[3]), pc(L[2])), cenario=(pc(C[1]), pc(C[0])), vfx=(pc(V[1]), pc(V[0])))
    a = np.asarray(Image.open(REF / 'guia_vfx_p14_valor_em_cena.png').convert('RGB')).astype(int)
    r['cinzas_em_cena'] = {n: [round(float(a[1005, x].mean()) / 2.55, 1) for x in xs] for n, xs in dict(cenario=(306, 349, 392), vfx=(661, 705, 748), personagem=(1021, 1064, 1107), interface=(1380, 1423, 1466)).items()}
    r['barra_px'] = [topo, base]
    return r


# ------------------------------------------------------------------ cenário e interface, dos arquivos instalados
def _pontos(w, nomes, lado=512):
    from .cor import _abrir_tex
    from .. import formatos as fm
    C, W, n = [], [], 0
    for x in nomes:
        try:
            t = _abrir_tex(w.ler(fm.hash_caminho(x)), lado).reshape(-1, 4) / 255.
        except (KeyError, ValueError):
            continue
        t = t[::max(1, len(t) // 20000)]
        n += 1
        C.append(t[:, :3])
        W.append(t[:, 3] / max(t[:, 3].sum(), 1e-9))
    return np.concatenate(C), np.concatenate(W), n


def cenario_e_interface():
    from .cor import CHAO
    from .. import formatos as fm
    from ..projeto import hashes, pasta_do_jogo
    J = pasta_do_jogo() / 'DATA/FINAL'
    mapa, chao = CHAO['rift']
    tela = r'assets/ux/(lol/clarity_(hud|ability|resource)atlas\w*|floatinghealthbars/(healthbaricons|spotlighthealthbaratlas))\.tex'
    A, B = [], []
    with open(hashes(), encoding='utf8') as f:
        for l in f:
            n = l.rstrip('\n').partition(' ')[2]
            if n.startswith('assets/maps/kitpieces/srs') and re.fullmatch(chao, n):
                A.append(n)
            elif n.startswith('assets/ux/') and re.fullmatch(tela, n):
                B.append(n)
    r = {}
    for k, w, n in (('cenario', J / f'Maps/Shipping/{mapa}.wad.client', A), ('interface', J / 'UI.wad.client', B)):
        c, p, q = _pontos(fm.Wad(w), n)
        ok = c.max(1) > .03                                    # preto puro é sobra da textura
        S, V, G = sv(c[ok])
        r[k] = dict(texturas=q, v=quantis(V, p[ok]), g=quantis(G, p[ok]), s=quantis(S, p[ok]), hist={a: histo(x, p[ok]) for a, x in (('v', V), ('g', G), ('s', S))})
    return r


# ------------------------------------------------------------------ contas
def tabela(sql, *a):
    """SELECT -> {coluna: array}; número vira float com NaN no lugar de vazio, texto fica texto"""
    c = banco.abrir(False)
    try:
        q = c.execute(sql, a)
        nomes = [d[0] for d in q.description]
        L = q.fetchall()
    finally:
        c.close()
    r = {}
    for n, col in zip(nomes, zip(*L) if L else [()] * len(nomes)):
        texto = any(isinstance(x, str) for x in col)
        r[n] = np.array(col, object) if texto else np.array([np.nan if x is None else x for x in col], float)
    return r


def n2(x, c=3):
    if isinstance(x, (list, tuple, np.ndarray)):
        return [n2(y, c) for y in x]
    return None if x is None or not np.isfinite(x) else float(f'{x:.{c}g}')


def pct(v, p=P):
    v = np.asarray(v, float)
    v = v[np.isfinite(v)]
    return n2(np.percentile(v, p)) if len(v) else None


def por_campeao(ch, v, f=np.median):
    """{campeão: mediana}"""
    g = np.isfinite(v)
    d = collections.defaultdict(list)
    for c, x in zip(ch[g], v[g]):
        d[c].append(x)
    return {c: float(f(x)) for c, x in d.items()}


def sinal(a, b):
    """Teste pareado por campeão. -> dict(a, b, dif, n, ganha, efeito, p)"""
    k = sorted(a.keys() & b.keys())
    if len(k) < 5:
        return dict(n=len(k))
    x, y = np.array([a[c] for c in k]), np.array([b[c] for c in k])
    m, z = int((x > y).sum()), int((x < y).sum())
    n = m + z
    s = sum(math.comb(n, i) for i in range(min(m, z) + 1)) / 2 ** n if n else .5
    return dict(a=n2(np.median(x)), b=n2(np.median(y)), dif=n2(np.median(x - y)), n=len(k), ganha=n2(m / max(n, 1)), efeito=n2((m - z) / max(n, 1)), p=min(1., 2 * s))


def corrige(R):
    """BH em todos os testes de um bloco (dict aninhado): acrescenta q"""
    T = []

    def anda(x):
        if isinstance(x, dict):
            if 'p' in x and 'efeito' in x:
                T.append(x)
            else:
                [anda(y) for y in x.values()]
    anda(R)
    for t, q in zip(T, bh([t['p'] for t in T]) if T else []):
        t['p'], t['q'] = float(f'{t["p"]:.2g}'), float(f'{q:.2g}')
    return R


def _hist_medio(ch, H):
    """Histograma em que cada campeão pesa 1. -> (média, {campeão: hist})"""
    d = collections.defaultdict(list)
    for c, x in zip(ch, H):
        if isinstance(x, str):
            d[c].append(np.array(json.loads(x), float))
    D = {c: (m := np.mean(v, 0)) / max(m.sum(), 1e-9) for c, v in d.items()}
    return np.mean(list(D.values()), 0), D


def _q_hist(z, q=(5, 50, 95)):
    c = np.r_[0, np.cumsum(z / z.sum())]
    return [100 * float(np.interp(y / 100, c + np.arange(FAIXAS + 1) * 1e-9, np.linspace(0, 1, FAIXAS + 1))) for y in q]


def _dentro(z, a, b):
    """% do histograma entre a e b (em %), repartindo a coluna cortada"""
    e = np.linspace(0, 100, FAIXAS + 1)
    f = np.clip((np.minimum(b, e[1:]) - np.maximum(a, e[:-1])) / np.diff(e), 0, 1)
    return float((z * f).sum() / z.sum() * 100)


def _faixa(ch, H, guia=None):
    """p5, p50, p95 com intervalo de 95 % reamostrando campeões"""
    m, D = _hist_medio(ch, H)
    A = np.array(list(D.values()))
    r = np.random.default_rng(1)
    B = np.array([_q_hist(A[r.integers(len(A), size=len(A))].mean(0)) for _ in range(300)])
    s = dict(p5_p50_p95=n2(_q_hist(m)), ic95=[n2(np.percentile(B[:, i], (2.5, 97.5))) for i in range(3)], campeoes=len(D), hist=n2(m, 3))
    if guia:
        s['dentro_do_guia_pct'] = n2(_dentro(m, *guia))
    return s


# ------------------------------------------------------------------ blocos
SIS = ("SELECT ch, skin, sistema, raridade, papel, papel_por, papel_nome, papel_ref, slot, proprio, disparo, emissores, ativos, desenham, persistente, dura_s, atraso_s, raio, malhas, texturas, soma, alfa, fabrica, outra, erosao, distorce, chao, preso, filhos, energia_pico_s, "
       "energia_pico, energia_sobe_s, energia_meia_s, visivel_s, camadas_no_pico, v5, v50, v95, g5, g50, g95, s5, s50, s95, ev50, ev95, eg50, eg95, es50, es95, area, contraste FROM vfx_sistemas WHERE proprio = 1 OR skin = 0")
TIPOS = {'distorção': 'dobra o que está atrás, sem cor', 'malha no corpo': 'textura sobre o próprio boneco', 'rastro': 'fita atrás do que anda', 'feixe ou raio': 'liga dois pontos', 'forma em malha': 'anel, lâmina, cone, casca', 'marca no chão': 'quadro ou malha na camada do chão',
         'partículas': '4 ou mais quadros vivos: faísca, caco, fumaça', 'clarão': 'poucos quadros em soma, até 0,35 s', 'brilho': 'poucos quadros em soma, mais longos', 'cartão pintado': 'poucos quadros em alfa: o desenho principal ou fumaça', 'fora': ''}


def tipo_da_camada(prim, mis, vida, vivas, chao, distorce):
    """I: o que a camada faz, pela construção dela"""
    if distorce:
        return 'distorção'
    if prim == 'malha no corpo':
        return 'malha no corpo'
    if prim.startswith('rastro'):
        return 'rastro'
    if prim in ('feixe', 'raio'):
        return 'feixe ou raio'
    if chao:
        return 'marca no chão'
    if prim == 'malha':
        return 'forma em malha'
    if vivas >= 4:
        return 'partículas'
    if mis in ('soma', 'fabrica'):
        return 'clarão' if 0 <= vida <= .35 else 'brilho'
    return 'cartão pintado'


def papeis(S):
    r = {}
    for p in ORDEM + ['vazio']:
        m = S['papel'] == p
        if m.any():
            r[p] = dict(sistemas=int(m.sum()), campeoes=len(set(S['ch'][m])), persistentes_pct=n2(100 * np.nanmean(S['persistente'][m])), por={k: int(n) for k, n in collections.Counter(S['papel_por'][m]).most_common()},
                        disparo={k: n2(100 * n / m.sum()) for k, n in collections.Counter(S['disparo'][m]).most_common()})
    m = np.array([isinstance(x, str) and x in FOCO for x in S['papel_ref']])
    c = collections.Counter((a, b) for a, b in zip(S['papel_ref'][m], S['papel_nome'][m]))
    ok = sum(n for (a, b), n in c.items() if a == b or a == 'missil' and b == 'rastro')
    return dict(por_papel=r, conferencia_nome_x_feitico=dict(n=int(m.sum()), concorda_pct=n2(100 * ok / max(m.sum(), 1)), pares={f'{a} -> {b}': n for (a, b), n in c.most_common(14)}))


def anatomia(S, E):
    r = {}
    tipo = np.array([tipo_da_camada(p, m, v, k, g, d) for p, m, v, k, g, d in zip(E['primitiva'], E['mistura'], E['vida_s'], E['vivas'], E['no_chao'], E['distorce'])], object)
    chave = np.array([f'{c}/{int(s)}/{n}' for c, s, n in zip(E['ch'], E['skin'], E['sistema'])], object)
    for p in ORDEM[:-1]:
        m = (S['papel'] == p) & (S['desenham'] > 0)
        if m.sum() < 20:
            continue
        e = E['papel'] == p
        ns = len(set(chave[e]))
        a = np.maximum(S['ativos'][m], 1)
        r[p] = dict(sistemas=int(m.sum()), camadas=pct(S['ativos'][m]), texturas=pct(S['texturas'][m]), raio_u=pct(S['raio'][m]), camadas_no_pico=pct(S['camadas_no_pico'][m]),
                    mistura_pct={k: n2(100 * np.mean(S[k][m] / a)) for k in ('soma', 'fabrica', 'alfa', 'outra')},
                    sistemas_com_pct={k: n2(100 * np.mean(S[k][m] > 0)) for k in ('malhas', 'erosao', 'distorce', 'chao', 'preso', 'filhos')} | {'soma_e_alfa': n2(100 * np.mean((S['soma'][m] + S['fabrica'][m] > 0) & (S['alfa'][m] > 0)))},
                    primitiva_pct={k: n2(100 * n / e.sum()) for k, n in collections.Counter(E['primitiva'][e]).most_common(8)}, tipo_pct={k: n2(100 * n / e.sum()) for k, n in collections.Counter(tipo[e]).most_common()},
                    sistemas_com_tipo_pct={k: n2(100 * len(set(chave[e & (tipo == k)])) / ns) for k in TIPOS if k != 'fora'})
    ordem = {k: dict(n=int((g := (tipo == k)).sum()), passe=pct(E['passe'][g]), nasce_s=pct(E['atraso_s'][g & (E['laco'] == 0)]), vida_s=pct(E['vida_s'][g & (E['laco'] == 0)]), raio=pct(E['raio'][g]), soma_pct=n2(100 * np.mean(np.isin(E['mistura'][g].astype(str), ('soma', 'fabrica'))))) for k in TIPOS if k != 'fora'}
    usa = lambda k: n2(100 * np.mean(E[k] > 0))
    te = lambda k: n2(100 * np.mean([isinstance(x, str) for x in E[k]]))
    return dict(por_papel=r, tipos_de_camada={k: dict(o_que=TIPOS[k], **v) for k, v in ordem.items()}, camadas=len(tipo), recursos_pct=dict(malha=n2(100 * np.mean([str(x).startswith('malha') for x in E['primitiva']])), erosao=te('erosao_mapa'), segunda_textura=te('tex_mult'), rampa_de_cor=te('tex_cor'), paleta=te('paleta'),
                rola_uv=usa('rola'), folha_de_quadros=n2(100 * np.mean(E['quadros'] > 1)), distorcao=usa('distorce'), no_chao=usa('no_chao'), preso_ao_osso=usa('preso'), fresnel=usa('fresnel'), ruido=usa('ruido'), filhos=usa('filhos'), desligada=n2(100 * np.mean(E['desligado']))),
                mistura_pct={k: n2(100 * n / len(tipo)) for k, n in collections.Counter(E['mistura']).most_common()}, nasce_em_pct={k: n2(100 * n / len(tipo)) for k, n in collections.Counter(E['nasce_em']).most_common()},
                blend_ausente={b: dict(n=int((g := np.isfinite(E['tex_alfa']) & (E['mistura'] == b) & (E['primitiva'] == 'quad de frente')).sum()), textura_opaca_de_borda_preta_pct=n2(100 * np.mean((E['tex_alfa'][g] == 0) & (E['borda_preta'][g] == 1)))) for b in ('fabrica', 'alfa', 'soma')},
                sorteio_pct={k: usa('sorteia_' + k) for k in ('cor', 'tam', 'giro')}), tipo


def tempos(S, E, tipo):
    r = {}
    for p in ORDEM[:-1]:
        m = (S['papel'] == p) & (S['persistente'] == 0) & np.isfinite(S['energia_pico_s'])
        if m.sum() < 20:
            continue
        e = (E['papel'] == p) & (E['laco'] == 0) & np.isfinite(E['pico_em'])
        r[p] = dict(sistemas=int(m.sum()), campeoes=len(set(S['ch'][m])), dura_s=pct(S['dura_s'][m]), visivel_s=pct(S['visivel_s'][m]), pico_s=pct(S['energia_pico_s'][m]), pico_fracao=pct(S['energia_pico'][m]), sobe_s=pct(S['energia_sobe_s'][m]), cai_a_metade_s=pct(S['energia_meia_s'][m]),
                    camada=dict(n=int(e.sum()), vida_s=pct(E['vida_s'][e]), sobe=pct(E['sobe'][e]), segura=pct(E['segura'][e]), desce=pct(E['desce'][e]), cresce_ate=pct(E['cresce_ate'][e])))
    e = (E['laco'] == 0) & np.isfinite(E['pico_em'])
    some = collections.Counter(x for x, g in zip(E['some_por'], e) if g)
    cada = collections.Counter(y for x, n in some.items() for y in str(x).split('+') for _ in range(n))
    c = e & np.isfinite(E['cresce'])
    return dict(por_papel=r, camadas=dict(n=int(e.sum()), sobe=pct(E['sobe'][e]), segura=pct(E['segura'][e]), desce=pct(E['desce'][e]), pico_em=pct(E['pico_em'][e]), ja_nasce_no_pico_pct=n2(100 * np.mean(E['sobe'][e] <= .025)), pico_ate_10pct_da_vida_pct=n2(100 * np.mean(E['sobe'][e] <= .1)),
                some_por_pct={k: n2(100 * n / e.sum()) for k, n in some.most_common(10)}, usa_para_sumir_pct={k: n2(100 * n / e.sum()) for k, n in cada.most_common()}, cresce_pct=n2(100 * np.mean(E['cresce'][c] > 1.05)), encolhe_pct=n2(100 * np.mean(E['cresce'][c] < .95)),
                por_tipo={k: dict(n=int((g := e & (tipo == k)).sum()), vida_s=pct(E['vida_s'][g]), sobe=pct(E['sobe'][g]), desce=pct(E['desce'][g])) for k in TIPOS if (e & (tipo == k)).sum() > 50}))


def guia_x_medido(S):
    G = ler_guia()
    H = tabela('SELECT ch, hist_v, hist_g, hist_s, hist_ev, hist_eg, hist_es FROM vfx_sistemas WHERE (proprio = 1 OR skin = 0) AND hist_v IS NOT NULL')
    K = tabela('SELECT ch, skin, corpo_hist_v, corpo_hist_g, corpo_hist_s FROM vfx_skins WHERE corpo_hist_v IS NOT NULL')
    o = cenario_e_interface()
    R = {}
    for d in ('vfx', 'personagem', 'cenario', 'interface'):
        gv, gs = G['valor'][d], G['saturacao'][d]
        x = dict(guia=dict(valor=gv, saturacao=gs, cinzas_da_cena=G['cinzas_em_cena'][d]))
        if d == 'vfx':
            f = lambda k, g=None: _faixa(H['ch'], H['hist_' + k], g)
            x.update(n=dict(sistemas=len(H['ch']), campeoes=len(set(H['ch']))), medido=dict(valor=f('g', gv), valor_hsv=f('v', gv), saturacao=f('s', gs)), medido_na_origem=dict(valor=f('eg', gv), valor_hsv=f('ev', gv), saturacao=f('es', gs)),
                     o_que='medido = cor composta sobre o chão médio (26/31/21 %), uma camada por vez, no auge; na_origem = cor que o emissor manda (BIN x textura x alfa), antes do chão')
        elif d == 'personagem':
            f = lambda k, g: _faixa(K['ch'], K['corpo_hist_' + k], g)
            x.update(n=dict(skins=len(K['ch']), campeoes=len(set(K['ch']))), medido=dict(valor=f('g', gv), valor_hsv=f('v', gv), saturacao=f('s', gs)), o_que='textura de cor pela área da malha, sem a luz do jogo')
        else:
            y = o[d]
            x.update(n=dict(texturas=y['texturas']), medido={a: dict(p5_p50_p95=n2([100 * q for q in y[b]]), hist=n2(y['hist'][b] / y['hist'][b].sum()), dentro_do_guia_pct=n2(_dentro(y['hist'][b], *g))) for a, b, g in (('valor', 'g', gv), ('valor_hsv', 'v', gv), ('saturacao', 's', gs))},
                     o_que='texturas do chão do Rift, sem a luz assada do mapa nem parede, água e mato' if d == 'cenario' else 'atlas do HUD e da barra de vida: todos os estados e peças, sem saber o que aparece na tela; indicativo')
        R[d] = x
    return R, G


def hipotese(S, E):
    """O guia manda valor e saturação maiores em quem deve puxar o foco. Os arquivos fazem isso?"""
    R = {}
    vis = S['desenham'] > 0
    med = {k: {} for k in ('g50', 'g95', 'v95', 's50', 's95', 'contraste', 'eg50', 'eg95', 'es50', 'es95', 'ev50', 'ev95')}
    for p in ORDEM[:-1]:
        m = vis & (S['papel'] == p)
        for k in med:
            med[k][p] = por_campeao(S['ch'][m], S[k][m])
    for a in ('impacto', 'missil', 'golpe', 'conjuracao', 'area'):
        for k in med:
            R.setdefault(f'{a} > aura', {})[k] = sinal(med[k][a], med[k]['aura'])
    for k in med:
        R.setdefault('impacto > conjuracao', {})[k] = sinal(med[k]['impacto'], med[k]['conjuracao'])
    tem = np.array([isinstance(x, str) for x in S['slot']])
    for k in med:
        f = lambda s: por_campeao(S['ch'][vis & tem & (S['slot'] == s)], S[k][vis & tem & (S['slot'] == s)])
        R.setdefault('ultimate > ataque', {})[k] = sinal(f('R'), f('ataque'))
    d = np.isfinite(E['ev50'])
    imp = E['importancia']
    alto, baixo = d & (imp == 1), d & (imp == 3)
    campos = dict(ev95='valor', es50='saturação', eg50='cinza', op_pico='opacidade', raio='raio')
    R['importancia do BIN: 1 > 3'] = {k: sinal(por_campeao(E['ch'][alto], E[k][alto]), por_campeao(E['ch'][baixo], E[k][baixo])) for k in campos}
    corrige(R)
    q = lambda k, c=.05, m=d: n2(100 * np.mean(E[k][m] >= c))
    ex = {}
    for nome, m in (('todas', d), *((p, d & (E['papel'] == p)) for p in ('impacto', 'missil', 'golpe', 'conjuracao', 'area', 'aura')), *((x, d & (E['mistura'] == x)) for x in ('soma', 'fabrica', 'alfa'))):
        ex[nome] = dict(camadas=int(m.sum()), valor_100=q('v100', m=m), valor_0=q('v0', m=m), sat_100=q('s100', m=m), sat_0=q('s0', m=m), algum=n2(100 * np.mean((E['v100'][m] >= .05) | (E['s100'][m] >= .05) | (E['s0'][m] >= .05) | (E['v0'][m] >= .05))),
                        no_bin=dict(valor_100=n2(100 * np.mean(E['bin_v100'][m])), sat_100=n2(100 * np.mean(E['bin_s100'][m])), sat_0=n2(100 * np.mean(E['bin_s0'][m])), acima_de_1=n2(100 * np.mean(E['hdr'][m] > 1.01))))
    n = tabela('SELECT v95, v5, s95, s5 FROM vfx_emissores WHERE v50 IS NOT NULL AND (proprio = 1 OR skin = 0)')
    ex['na_tela'] = dict(camadas=len(n['v95']), o_que='% das camadas em que 5 % dos pixels visíveis, sobre o chão, chegam a 99 % ou caem a 1 %', valor_100=n2(100 * np.mean(n['v95'] >= .99)), valor_0=n2(100 * np.mean(n['v5'] <= .01)), sat_100=n2(100 * np.nanmean(n['s95'] >= .99)), sat_0=n2(100 * np.nanmean(n['s5'] <= .01)))
    return dict(testes=R, medianas={p: {k: n2(np.median(list(med[k][p].values()))) for k in med if med[k][p]} for p in ORDEM[:-1] if med['g50'][p]}, extremos=ex,
                criterio='extremo = 5 % ou mais do peso da camada (alfa x luz) com valor >= 99 %, valor <= 1 %, saturação >= 99 % ou <= 1 %')


def raridade(S, E):
    """Cada skin contra a skin 0 do mesmo campeão; várias skins da mesma raridade viram a mediana do campeão."""
    x = collections.defaultdict(dict)
    chave = lambda D: np.array([f'{c}/{int(s)}' for c, s in zip(D['ch'], D['skin'])], object)
    ks, ke = chave(S), chave(E)
    rar = dict(zip(ks, S['raridade']))
    vis = S['desenham'] > 0
    os_, oe = np.argsort(ks, kind='stable'), np.argsort(ke, kind='stable')

    def fat(k, o):
        b = np.r_[0, np.flatnonzero(k[o][1:] != k[o][:-1]) + 1, len(o)]
        return {k[o[i]]: o[i:j] for i, j in zip(b[:-1], b[1:])}
    IE = fat(ke, oe)
    for k, i in fat(ks, os_).items():
        i = i[vis[i]]
        j = IE.get(k, [])
        ata = np.isin(S['papel'][i].astype(str), ('impacto', 'missil', 'golpe', 'rastro', 'conjuracao', 'area'))
        c = k.split('/')[0]
        d = x[rar[k], c].setdefault(k, {})
        d.update(sistemas=len(i), camadas=float(S['ativos'][i].sum()), camadas_por_sistema=np.median(S['ativos'][i]), combate=int(ata.sum()), camadas_no_combate=np.median(S['ativos'][i][ata]) if ata.any() else np.nan, malha_pct=100 * np.mean([str(p).startswith('malha') for p in E['primitiva'][j]]),
                 erosao_pct=100 * np.mean([isinstance(p, str) for p in E['erosao_mapa'][j]]), alfa_pct=100 * np.mean(E['mistura'][j] == 'alfa'), distorcao_pct=100 * np.mean(E['distorce'][j]), dura_combate_s=np.nanmedian(S['dura_s'][i][ata]) if ata.any() else np.nan, raio_combate=np.nanmedian(S['raio'][i][ata]) if ata.any() else np.nan,
                 emote_e_recall=int(np.isin(S['papel'][i].astype(str), ('emote', 'recall')).sum()), auras=int((S['papel'][i] == 'aura').sum()), valor_g50=np.nanmedian(S['g50'][i]), valor_g95=np.nanmedian(S['g95'][i]), saturacao_s50=np.nanmedian(S['s50'][i]), saturacao_origem=np.nanmedian(S['es50'][i]), contraste=np.nanmedian(S['contraste'][i]))
    R = {}
    for r in RARAS:
        A = {c: d for (q, c), d in x.items() if q == r}
        R[r] = dict(skins=sum(map(len, A.values())), campeoes=len(A), contra_a_base={})
        for m in next(iter(x[next(iter(x))].values())):
            a = {c: float(np.nanmedian([y[m] for y in d.values()])) for c, d in A.items()}
            b = {c: float(d[f'{c}/0'][m]) for (q, c), d in x.items() if q == 'base' and f'{c}/0' in d}
            ok = lambda z: {c: v for c, v in z.items() if np.isfinite(v)}
            R[r]['contra_a_base'][m] = sinal(ok(a), ok(b))
    return corrige(R)


def ligacao(S):
    V = tabela('SELECT * FROM vfx_eventos WHERE proprio = 1 OR skin = 0')
    r = dict(eventos=len(V['ch']), sistemas_disparados_pela_animacao=len({(a, b, c) for a, b, c in zip(V['ch'], V['skin'], V['sistema'])}), quadro_zero_pct=n2(100 * np.mean(V['quadro'] == 0)), com_fim_marcado_pct=n2(100 * np.mean(np.isfinite(V['ate']))))
    m = S['desenham'] > 0
    r['quem_dispara_pct'] = {k: n2(100 * n / m.sum()) for k, n in collections.Counter(S['disparo'][m]).most_common()}
    r['ossos_pct'] = {str(k): n2(100 * n / len(V['ch'])) for k, n in collections.Counter(str(x).split(',')[0] for x in V['osso']).most_common(14)}
    chao = [isinstance(x, str) and 'ground' in x for x in V['osso']]
    r['no_osso_do_chao_pct'] = n2(100 * np.mean(chao))
    D = {}
    for cat in ('ataque', 'critico', 'magia'):
        for alvo, col in (('golpe', 'delta_ms'), ('disparo', 'delta_cast')):
            g = (V['categoria'] == cat) & np.isfinite(V[col])
            if g.sum() < 20:
                continue
            c = por_campeao(V['ch'][g], V[col][g])
            x = dict(eventos=int(g.sum()), campeoes=len(c), p10_p50_p90=pct(V[col][g]), por_campeao=pct(list(c.values()), (25, 50, 75)), antes_pct=n2(100 * np.mean(V[col][g] < 0)), unidade='ms em relação ao pico de velocidade da mão ou da arma' if alvo == 'golpe' else 'quadros em relação ao castFrame do feitiço')
            if alvo == 'golpe':
                x['ate_100ms_pct'] = n2(100 * np.mean(np.abs(V[col][g]) <= 100))
                x['por_papel'] = {p: dict(n=int((h := g & (V['papel'] == p)).sum()), p25_p50_p75=pct(V[col][h], (25, 50, 75))) for p in ORDEM if (g & (V['papel'] == p)).sum() >= 20}
                rr = np.random.default_rng(5)                  # acaso: o mesmo efeito solto num instante qualquer do clipe
                a = rr.random(int(g.sum())) * V['clipe_ms'][g]
                x['ate_100ms_ao_acaso_pct'] = n2(100 * np.mean(np.abs(a - V['golpe_ms'][g]) <= 100))
            D.setdefault(cat, {})[alvo] = x
    r['tempo'] = D
    return r


def resumir():
    warnings.filterwarnings('ignore', 'All-NaN|Mean of empty', RuntimeWarning)      # campeão sem efeito de um papel: fica fora da conta, de propósito
    S = tabela(SIS)
    E = tabela('SELECT ch, skin, sistema, papel, primitiva, nasce_em, mistura, vida_s, vivas, atraso_s, no_chao, distorce, passe, raio, laco, erosao_mapa, tex_mult, tex_cor, paleta, rola, quadros, preso, fresnel, ruido, filhos, desligado, sorteia_cor, sorteia_tam, sorteia_giro, tex_alfa, borda_preta, '
               'pico_em, sobe, segura, desce, cresce, cresce_ate, some_por, ev50, ev95, eg50, es50, op_pico, hdr, importancia, v100, v0, s100, s0, bin_v100, bin_s100, bin_s0 FROM vfx_emissores WHERE proprio = 1 OR skin = 0')
    K = tabela('SELECT ch, skin, raridade, sistemas, proprios, emissores, sem_dado, corpo_g50 FROM vfx_skins WHERE versao = ?', VERSAO)
    alvo = sum(map(len, escopo().values()))
    R = dict(versao=VERSAO, escopo=dict(skins_previstas=alvo, skins_medidas=len(K['ch']), campeoes=len(set(K['ch'])), por_raridade={k: int(n) for k, n in collections.Counter(K['raridade']).items()}, sistemas_lidos=int(K['sistemas'].sum()), camadas_lidas=int(K['emissores'].sum()),
             sistemas_analisados=len(S['ch']), camadas_analisadas=len(E['ch']), chaves_sem_sistema_no_wad=int(K['sem_dado'].sum()), skins_sem_cor_do_corpo=int((~np.isfinite(K['corpo_g50'])).sum()), regra='análises usam os sistemas próprios de cada skin (os que a skin 0 não usa) e todos os da skin 0'))
    R['papeis'] = papeis(S)
    R['anatomia'], tipo = anatomia(S, E)
    R['tempo'] = tempos(S, E, tipo)
    R['guia'], R['guia_lido'] = guia_x_medido(S)
    R['hipotese_do_guia'] = hipotese(S, E)
    R['raridade'] = raridade(S, E)
    R['ligacao_animacao'] = ligacao(S)
    try:
        R['conferencia_na_tela'] = conferir_tela()
    except Exception as e:                                     # noqa: BLE001 - a amostra desenhada é opcional
        R['conferencia_na_tela'] = dict(faltou=str(e))
    RESUMO.write_text(json.dumps(R, ensure_ascii=False, indent=1))
    print(RESUMO, f'{RESUMO.stat().st_size / 1e3:.0f} kB')
    return R


# ------------------------------------------------------------------ amostra desenhada, com as camadas somadas
TELA = ('impacto', 'missil', 'golpe', 'rastro', 'conjuracao', 'area', 'aura')


def abrir_previa(ch, skin, pasta):
    """Prévia aproximada (forja/previa_vfx.py) lendo do WAD instalado, com os sistemas que a skin usa. -> (prévia, wad a fechar)"""
    from ..estudo import campeoes
    from ..regua_vfx import DoWad
    from .cor import DoJogo, Ficha
    f = DoJogo(campeoes()[ch])
    F = Ficha(f, ch, skin)
    return DoWad(f.w, [F.b, *(b[0] for l in F.links if (b := f.bin(l)))], pasta), f


def _desenha(ch, L):
    r = []
    for s in sorted({x['skin'] for x in L}):
        d = tempfile.mkdtemp(prefix='vfx_tela_')
        v, f = abrir_previa(ch, s, d)
        try:
            for x in (x for x in L if x['skin'] == s):
                n = x['sistema'].rstrip('~')
                larg = float(np.clip(2.6 * (x['raio'] or 200), 250, 1300))
                voa = v.voa(n)
                a, b = v.quadro(n, -1., 160, larg, voa=False), v.quadro(n, x['t'], 160, larg, voa=voa)
                m = np.abs(a - b).max(-1) > .04
                if m.mean() < .003:
                    r.append(dict(ch=ch, skin=s, sistema=x['sistema'], papel=x['papel'], t=x['t'], cobre=float(m.mean())))
                    continue
                S, V, G = sv(b[m])
                u = np.ones(int(m.sum()))
                r.append(dict(ch=ch, skin=s, sistema=x['sistema'], papel=x['papel'], t=x['t'], cobre=float(m.mean()), **{f'{k}{q}': y for k, z in (('v', V), ('g', G), ('s', S)) for q, y in zip((5, 50, 95), quantis(z, u))}, v100=float((V >= .99).mean()), s0=float((S <= .01).mean()), s100=float((S >= .99).mean())))
        except Exception as e:                                 # noqa: BLE001 - a prévia não cobre tudo; fica contado
            r.append(dict(ch=ch, skin=s, sistema=x['sistema'], papel=x['papel'], t=x['t'], falhou=f'{type(e).__name__} {str(e)[:80]}'))
        finally:
            f.fecha()
            shutil.rmtree(d, ignore_errors=True)
    return r


def tela(por_papel=60):
    """Desenha uma amostra sorteada (semente fixa): `por_papel` sistemas de cada papel, no máximo um por campeão, no instante de mais luz."""
    from ..projeto import paralelo
    r, G = np.random.default_rng(11), collections.defaultdict(list)
    for p in TELA:
        L = banco.consultar('SELECT ch, skin, sistema, papel, raio, COALESCE(energia_pico_s, .6) AS t FROM vfx_sistemas WHERE papel = ? AND desenham > 0 AND forma IS NULL AND (proprio = 1 OR skin = 0) ORDER BY ch, skin, sistema', p)
        vistos = set()
        for i in r.permutation(len(L)):
            x = L[i]
            if x['ch'] not in vistos and len(vistos) < por_papel:
                vistos.add(x['ch'])
                G[x['ch']].append(x)
    R = [y for x in paralelo([(_desenha, c, L) for c, L in G.items()], 2) for y in x]
    c = banco.abrir()
    c.execute('DROP TABLE IF EXISTS vfx_tela')
    banco.gravar(c, 'vfx_tela', R, ['ch', 'skin', 'sistema'])
    c.commit()
    c.close()
    print(len(R), 'desenhados,', sum('v50' in x for x in R), 'com pixel visível,', sum('falhou' in x for x in R), 'falhas')


def conferir_tela():
    T = tabela('SELECT t.*, s.g50 AS cg50, s.g95 AS cg95, s.s50 AS cs50, s.v95 AS cv95 FROM vfx_tela t JOIN vfx_sistemas s USING(ch, skin, sistema)')
    g = np.isfinite(T['g50'])
    from .estatistica import posto
    rho = lambda a, b: n2(np.corrcoef(posto(T[a][ok]), posto(T[b][ok]))[0, 1]) if (ok := g & np.isfinite(T[a]) & np.isfinite(T[b])).sum() > 9 else None
    return dict(desenhados=len(g), com_pixel=int(g.sum()), o_que='sistema inteiro somado sobre o chão pela prévia aproximada, no instante de mais luz; pixels que mudam mais de 4 %. As medianas puxam para o chão da cena (valor 29 %, saturação 32 %); para comparar papéis valem os extremos (g95, s95)',
                faixa=dict(valor=n2([100 * np.nanmedian(T[k]) for k in ('g5', 'g50', 'g95')]), valor_hsv=n2([100 * np.nanmedian(T[k]) for k in ('v5', 'v50', 'v95')]), saturacao=n2([100 * np.nanmedian(T[k]) for k in ('s5', 's50', 's95')])),
                por_papel={p: dict(n=int((m := g & (T['papel'] == p)).sum()), g50=n2(100 * np.median(T['g50'][m])), g95=n2(100 * np.median(T['g95'][m])), s50=n2(100 * np.nanmedian(T['s50'][m])), s95=n2(100 * np.nanmedian(T['s95'][m])), estoura_em_100_pct=n2(100 * np.mean(T['v100'][m] >= .05))) for p in TELA if (g & (T['papel'] == p)).any()},
                concorda_com_o_censo=dict(rho_valor=rho('g50', 'cg50'), rho_valor_claro=rho('g95', 'cg95'), rho_saturacao=rho('s50', 'cs50')))
