"""Censo dos efeitos visuais (VFX) da Riot: cada sistema de partículas e cada camada dele, lidos dos BIN e das texturas do jogo instalado.

Escopo: a skin 0 dos campeões jogáveis e as skins de base/dados/skins_foco.json com "entra". Chromas e invocações com BIN próprio (Tibbers, sombra do Zed) ficam fora.
  python -m forja.base.efeitos_censo extrair [campeão ...]   tabelas vfx_skins, vfx_sistemas, vfx_emissores e vfx_eventos: 2 processos, campeão a campeão, retoma
  python -m forja.base.efeitos_censo papeis                  refaz só o papel, quando a regra de nome muda
  python -m forja.base.efeitos_censo corpos                  refaz só a cor do corpo
  python -m forja.base.efeitos_censo tela                    amostra desenhada com as camadas somadas (tabela vfx_tela)
  python -m forja.base.efeitos_censo resumir                 base/dados/vfx_resumo.json
  python -m forja.base.efeitos_censo pranchas                base/imagens/vfx_*.png (em efeitos_pranchas.py)
Origem de cada coluna em COLUNAS: E extraído, C calculado, S estimado, I inferido. Nada da Riot fica guardado: lê do WAD, mede e joga fora.
"""
import json
import math
import os
import re
import sys
import time
from functools import lru_cache
import numpy as np
from . import BASE, banco
from .. import formatos as fm
from ..efeitos import SISTEMA
from ..formatos import H, Campo, campo, percorrer, valor

VERSAO = 1                                                    # sobe quando a medida muda: refaz tudo
RESUMO = BASE / 'dados/vfx_resumo.json'
CHAO = np.array([.26, .31, .21])                              # o mesmo chão da prévia (forja/previa_vfx.py)
U = np.linspace(0, 1, 21)                                     # instantes da vida da partícula
FAIXAS = 20                                                   # colunas dos histogramas de 0 a 1
VISTO = .04                                                   # menos que isso de diferença para o chão não se enxerga
PRETO = .06                                                   # abaixo disso a saturação não quer dizer nada
CINZA = np.array([.2126, .7152, .0722])                       # valor em cinza, sobre o sRGB: o que resta ao dessaturar a tela, como na página 14 do guia
# valores escritos nos arquivos: 1 a 8. O 0 nunca aparece porque é o de fábrica, que o jogo não grava: campo ausente = 0
MISTURA = {None: 'fabrica', 0: 'fabrica', 1: 'alfa', 2: 'mult', 3: 'alfa+', 4: 'soma', 5: 'subtrai'}
TAPA, SOMA = ('alfa', 'alfa+'), ('soma', 'fabrica')

COLUNAS = dict(
    vfx_sistemas=dict(
        E='ch skin sistema hash raridade forma som voz buildup escala_teto visivel_ate',
        C='proprio emissores ativos desenham continuos persistente dura_s atraso_s raio malhas texturas soma alfa fabrica outra erosao distorce chao preso filhos filho_de disparo clipes quadros energia_pico_s energia_pico energia_sobe_s energia_meia_s '
          'visivel_s camadas_no_pico v5 v50 v95 g5 g50 g95 s5 s50 s95 ev50 ev95 eg50 eg95 es50 es95 hist_v hist_g hist_s hist_ev hist_eg hist_es area contraste',
        I='papel papel_por papel_nome papel_ref slot'),
    vfx_emissores=dict(
        E='ch skin sistema ordem nome primitiva nasce_em mistura mistura_bruta vida_s vida_varia taxa atraso_s emissor_s continuo unica solta_s tam_x tam_y vel acel arrasto gira_vel passe importancia no_chao recorta_no_chao desligado preso orienta '
          'textura tex_cor tex_mult paleta erosao_mapa malha quadros rola distorce fresnel ruido filhos sorteia_cor sorteia_tam sorteia_giro alpha_ref profundidade material',
        C='proprio total vivas raio cresce cresce_ate cor_nasce cor_pico cor_fim hdr op_pico pico_em sobe segura desce op_fim some_por v5 v50 v95 g5 g50 g95 s5 s50 s95 ev5 ev50 ev95 eg50 es5 es50 es95 area v100 v0 s100 s0 bin_v bin_s bin_s0 bin_v100 bin_s100 tex_alfa borda_preta',
        S='cor', I='papel laco'),
    vfx_eventos=dict(E='ch skin sistema clipe quadro ate osso laco mata persistente', C='proprio anm fps ms clipe_ms golpe_ms delta_ms cast_quadro delta_cast', I='categoria papel'))


# ------------------------------------------------------------------ leitura rápida do BIN
@lru_cache(None)
def h(n):
    return H(n)


class No:
    """Campos de um pedaço do BIN por nome, sem varrer a lista a cada consulta."""
    __slots__ = ('d',)

    def __init__(self, o):
        self.d = {f.hash: f for f in o.dado if isinstance(f, Campo)} if o is not None and isinstance(o.dado, list) else {}

    def v(self, n, padrao=None):
        f = self.d.get(h(n))
        return padrao if f is None else f.dado

    def f(self, n):
        return self.d.get(h(n))

    def no(self, n):
        return No(self.d.get(h(n)))

    def num(self, n, padrao=None):
        v = self.v(n)
        while isinstance(v, list) and v and not isinstance(v[0], Campo):
            v = v[0]
        return float(v) if isinstance(v, (int, float)) else padrao

    def curva(self, n, k):
        """-> Curva de k componentes ou None se o campo não existe"""
        f = self.d.get(h(n))
        return None if f is None else Curva(f, k)


class Curva:
    """ValueX: constante, curva no tempo e tabela de sorteio (multiplica)."""

    def __init__(self, f, k):
        self.c, self.t, self.y, self.sorteio = np.ones(k), None, None, None
        if not isinstance(f.dado, list) or (f.dado and not isinstance(f.dado[0], Campo)):
            self.c = np.resize(np.array(f.dado if f.dado else 1., float), k)
            return
        n = No(f)
        c = n.v('constantValue')
        d = n.no('dynamics')
        t, y = d.v('times'), d.v('values')
        if c is not None:
            self.c = np.resize(np.array(c, float), k)
        if t and y:
            self.t, self.y = np.array(t, float), np.array(y, float).reshape(len(t), -1)
            if self.y.shape[1] != k:
                self.y = np.resize(self.y, (len(t), k))
        elif c is None:
            self.c = np.zeros(k)
        s = []
        for q in d.v('probabilityTables') or []:
            z = No(q) if isinstance(q, Campo) else No(None)
            a, b = z.v('keyTimes'), z.v('keyValues')
            s.append((np.array(a, float), np.array(b, float)) if a and b else None)
        if any(s):
            self.sorteio = s

    def em(self, t):
        """(n,k) nos instantes t"""
        t = np.atleast_1d(t)
        if self.t is None:
            return np.repeat(self.c[None], len(t), 0)
        return np.stack([np.interp(t, self.t, self.y[:, i]) for i in range(self.y.shape[1])], 1)

    def limites(self, i=0):
        """(menor, médio, maior) multiplicador do sorteio da componente i"""
        s = self.sorteio[i] if self.sorteio and i < len(self.sorteio) else None
        if s is None:
            return 1., 1., 1.
        return float(s[1].min()), float(np.interp(np.linspace(0, 1, 21), *s).mean()), float(s[1].max())


# ------------------------------------------------------------------ papel pelo nome que a Riot dá
CONTEXTO = (('morte', r'death|die|dead'), ('recall', r'recall|winddown'), ('renasce', r'respawn'), ('emote', r'emotes?|joke|taunt\w*|dance|laugh|celebration'), ('corrida', r'homeguard|run'))
PAPEIS = CONTEXTO + (
    ('indicador', r'indicator\d*|range|warning|telegraph|timer|counter|tell|reticle|marker|targeting'),
    ('missil', r'mis\d*|missile\d*|proj\w*|bullet|shot'),
    ('rastro', r'\w*trails?\d*|ribbon|streak'),
    ('golpe', r'swipe\d*|slash\d*|stab|swing|sweep|cleave'),
    ('impacto', r'tar\d*|hits?\d*|imp|impact|explo\w*|burst|detonate|pop|nova|shockwave|kills?|land|proc|execute|splash|victim'),
    ('conjuracao', r'cas\d*|cast\w*|charge|windup|start|strt|activate|launch|muzzle|swap|ready|channel|dash|jump|flash|transform\w*|spawn|teleport|blink'),
    ('area', r'\w*ground\w*|aoe|zone|area|field|circle|\w*rings?|wall|water|trap|mine|mist|pool|floor|portal'),
    ('arma', r'\w*weapon\w*|\w*sword\w*|blade\w*|\w*gun|bow|axe|daggers?|spear|staff|scythe|lantern|mace|dag\d'),
    ('aura', r'buff?s?\d*|debuff|idle\d*|aura|p|passive|shield|\w*glow|loop|stack\d*|mark|heal\w*|stun|slow|root|empowered|stealth|eyes?\w*|hands?|body|head|hair|\w*wings?|arm|leg|foot|chest|shoulder|cape|tail'))
PAPEIS += (('golpe', r'(ba|aa|attack|crit|atk)\d*'),)               # só o nome do ataque, sem mais pista: é o golpe
ORDEM = list(dict.fromkeys(p for p, _ in PAPEIS)) + ['outro', 'som']
_RE = [(p, re.compile(r'(?:^|_)(?:%s)(?=_|$)' % r)) for p, r in PAPEIS]


def limpo(nome):
    """Ahri_Skin27_Q_MisChild02 -> q_mis_child02"""
    n = re.sub(r'(?i)^[a-z]+_(base_)?(skin\d+_)?', '', nome)
    return re.sub(r'\W+', '_', re.sub(r'(?<=[a-zA-Z0-9])(?=[A-Z][a-z])|(?<=[a-z])(?=[A-Z])', '_', n).strip('_').lower())


def papel_do_nome(nome):
    n = limpo(nome)
    return next((p for p, r in _RE if r.search(n)), 'outro')


def atribuir(S, V):
    """Papel de cada sistema de uma skin: o que o feitiço ou a skin dizem dele > o nome > o clipe que o solta > o papel do pai. Muda S no lugar; V: eventos."""
    cats, por = {}, {x['sistema']: x for x in S}
    for v in V:
        cats.setdefault(v['sistema'], set()).add(v.get('categoria'))
    for x in S:
        if not x['ativos'] or not x['desenham'] and not x['distorce'] and not x['filhos']:
            x['papel'], x['papel_por'] = ('som' if x['som'] or x['voz'] or re.search(r'(^|_)(sounds?|sfx|audio|vo)(\d|_|$)', limpo(x['sistema'])) else 'vazio'), 'conteúdo'
        elif x['papel_ref']:
            x['papel'], x['papel_por'] = x['papel_ref'], 'referência'
        else:
            x['papel'], x['papel_por'] = x['papel_nome'], 'nome'
            if x['papel'] == 'outro' and (p := next((p for c, p in DO_CLIPE if c in cats.get(x['sistema'], ())), None)):
                x['papel'], x['papel_por'] = p, 'animação'
    for x in S:
        y = por.get(x.get('filho_de'))
        if x['papel'] == 'outro' and y and y['papel'] not in ('outro', 'vazio', 'som'):
            x['papel'], x['papel_por'] = y['papel'], 'pai'


DO_CLIPE = (('morte', 'morte'), ('recall', 'recall'), ('emote', 'emote'), ('ataque', 'golpe'), ('critico', 'golpe'), ('magia', 'conjuracao'), ('parado', 'aura'))


def slot(nome):
    """Habilidade a que o efeito pertence, pelo nome: Q W E R, ataque, passiva ou None"""
    n = limpo(nome)
    m = re.match(r'(?:z_)?(q|w|e|r)\d*(?=_|$)', n)
    return m[1].upper() if m else 'ataque' if re.match(r'(ba|aa|crit|attack|basic)', n) else 'passiva' if re.match(r'(p|passive)\d*(?=_|$)', n) else None


# ------------------------------------------------------------------ cor
def sv(c):
    """(saturação HSV, valor HSV, valor em cinza) de cores 0..1"""
    c = np.clip(c, 0, 1)
    M, m = c.max(-1), c.min(-1)
    return np.where(M > PRETO, (M - m) / np.maximum(M, 1e-9), np.nan), M, c @ CINZA


def quantis(x, w, q=(5, 50, 95)):
    g = np.isfinite(x) & (w > 0)
    if not g.any():
        return [None] * len(q)
    x, w = x[g], w[g]
    o = np.argsort(x)
    c = np.cumsum(w[o])
    return [float(v) for v in np.interp(np.asarray(q) / 100 * c[-1], c - w[o] / 2, x[o])]


def histo(x, w):
    g = np.isfinite(x)
    return np.bincount(np.minimum((x[g] * FAIXAS).astype(int), FAIXAS - 1), w[g], FAIXAS)


def compor(cor, a, mistura, chao=CHAO):
    """O que aparece por cima do chão. cor (n,3) pode passar de 1; a (n,)"""
    a = a[:, None]
    if mistura in TAPA:
        r = chao * (1 - a) + cor * a
    elif mistura == 'mult':
        r = chao * (1 - a + cor * a)
    elif mistura == 'subtrai':
        r = chao - cor * a
    else:
        r = chao + cor * a
    return np.clip(r, 0, 1)


def hexa(c):
    return '#%02x%02x%02x' % tuple(int(round(float(x) * 255)) for x in np.clip(c, 0, 1))


class Texturas:
    """256 pontos de cada textura (sempre os mesmos), do mipmap de 128: ler a imagem inteira de 17 mil arquivos não muda os percentis e custa 60 vezes mais."""
    N = 256

    def __init__(self, f):
        self.f, self.p, self.m = f, {}, {}

    def pontos(self, rel, i=0):
        """-> (256,4) em 0..1, ou None se não há arquivo. i: outro sorteio, para camada que multiplica não ficar casada ponto a ponto"""
        if not rel:
            return None
        k = str(rel).lower(), i
        if k not in self.p:
            try:
                t = self.f.tex(rel, 128)
                self.f.t.clear()                               # quem guarda é esta classe, já reduzido
                y, x = t.shape[:2]
                r = np.random.default_rng(7 + i)
                g = np.arange(self.N)
                q = t[((g // 16 + r.random(self.N)) / 16 * y).astype(int) % y, ((g % 16 + r.random(self.N)) / 16 * x).astype(int) % x] / 255.
                b = np.concatenate([t[0], t[-1], t[:, 0], t[:, -1]]) / 255.
                self.p[k] = q, bool(t[..., 3].min() < 250), bool(np.median(b[:, :3].max(1)) < .05 and np.median(b[:, 3]) > .95)
            except (KeyError, ValueError, IndexError):
                self.p[k] = None
        return self.p[k]

    def faixa(self, rel, eixo=1):
        """Linha do meio de uma rampa -> (n,4)"""
        k = str(rel).lower(), 'faixa', eixo
        if k not in self.p:
            try:
                t = self.f.tex(rel, 128) / 255.
                self.f.t.clear()
                self.p[k] = t[t.shape[0] // 2] if eixo else t[:, t.shape[1] // 2]
            except (KeyError, ValueError, IndexError):
                self.p[k] = None
        return self.p[k]

    def malha(self, rel):
        """Meio tamanho da malha de efeito em cada eixo, em unidades do jogo, ou None"""
        k = str(rel).lower()
        if k not in self.m:
            try:
                d = self.f.bytes(rel)
                if d[:8] == b'r3d2Mesh':
                    p, _, nv, _ = fm._scb(d)
                    V = np.frombuffer(d, '<f4', nv * 3, p).reshape(-1, 3)
                elif d[:4] == b'\x33\x22\x11\x00':
                    V = fm.ler_skn(d)['v']['p']
                else:
                    V = None
                self.m[k] = None if V is None or not len(V) else (V.max(0) - V.min(0)).astype(float) / 2
            except (KeyError, ValueError, IndexError):
                self.m[k] = None
        return self.m[k]


# ------------------------------------------------------------------ um emissor
def _marcos(op):
    """Envelope em U -> (pico, sobe até 90 %, segura acima de 90 %, desce do fim da segura até 10 %) em frações da vida"""
    m = op.max()
    if m < 1e-4:
        return None
    t = np.linspace(0, 1, 201)
    y = np.interp(t, U, op) / m
    alto = np.flatnonzero(y >= .9)
    a, b = t[alto[0]], t[alto[-1]]
    baixo = np.flatnonzero((t > b) & (y <= .1))
    return float(t[y.argmax()]), float(a), float(b - a), float((t[baixo[0]] if len(baixo) else 1.) - b)


NAO_DESENHA = re.compile(r'distort|normal|_nm\b')
RESTO_ZERO = dict(alfa=.1, erosao=.1, escala=.15, cor=.1)


def emissor(e, T):
    """Ficha completa de um emissor. T: Texturas. -> (linha, interno: curva de luz no tempo e pontos de cor)"""
    n = No(e)
    pr = n.f('primitive')
    prim = PRIMITIVAS.get(pr.classe, f'{pr.classe:08x}') if pr is not None else 'quad de frente'
    forma = n.f('SpawnShape')
    b = n.v('blendMode')
    mis = MISTURA.get(b, str(b))
    vida, taxa = n.curva('particleLifetime', 1), n.curva('rate', 1)
    v0 = float(vida.em(0)[0, 0]) if vida else 1.
    lo, me, hi = vida.limites() if vida else (1, 1, 1)
    unica = bool(n.v('isSingleParticle'))
    dura = n.num('lifetime')
    dura = None if dura is None or dura < 0 else dura
    r0 = float(taxa.em(U).max()) if taxa else 1.
    laco = v0 < 0 or (not unica and dura is None)
    longa = v0 < 0 or v0 > 30
    vm = (v0 * me) if v0 >= 0 else 0.
    total = r0 if unica else None if dura is None else r0 * dura
    vivas = max(1., r0 if unica else r0 * min(vm, dura if dura is not None else 1e9)) if not longa else max(1., r0 if unica else 1.)
    es, sc = n.curva('birthScale0', 3), n.curva('scale0', 3)
    tam = np.abs(es.em(0)[0] * [es.limites(i)[1] for i in range(3)]) if es else np.ones(3) if prim == 'malha' else None
    if tam is not None and (n.v('isUniformScale') or prim == 'malha' and not tam[1:].any()):
        tam = np.full(3, tam[0])
    cur = np.abs(sc.em(U)) if sc else np.ones((21, 3))
    cur = cur[:, :1].repeat(3, 1) if n.v('isUniformScale') else cur
    esc = cur[:, :2].max(1)
    malha = next((q.dado for q in percorrer(pr) if isinstance(q.dado, str) and re.search(r'\.(scb|sco|skn)$', q.dado, re.I)), None) if pr is not None and prim.startswith('malha') else None
    m0 = T.malha(malha) if malha else None
    if prim.startswith('malha'):
        raio = float((tam * cur.max(0) * m0).max()) if m0 is not None and tam is not None else None
    else:
        raio = float((tam * cur.max(0))[:2].max()) if tam is not None else None
    pt = lambda x: x.lower() if isinstance(x, str) else f'{x:016x}' if x else None
    tex, rt, tm = n.v('texture'), n.v('particleColorTexture'), n.no('textureMult').v('textureMult')
    ero, pal, dis = n.no('alphaErosionDefinition'), n.no('paletteDefinition'), n.f('distortionDefinition')
    fl, ref = n.f('fieldCollectionDefinition'), n.no('reflectionDefinition')
    vel, ac, ar, gv = n.curva('birthVelocity', 3), n.curva('worldAcceleration', 3), n.curva('birthDrag', 3), n.curva('birthRotationalVelocity0', 3)
    bc, cc = n.curva('birthColor', 4), n.curva('Color', 4)
    bw = n.curva('bindWeight', 1)
    mod = lambda c: None if c is None else float(np.linalg.norm(c.em(0)[0] * [c.limites(i)[1] for i in range(3)]))
    filhos = [q.dado for q in percorrer(n.f('childParticleSetDefinition')) if q.hash == h('effectKey')] if n.f('childParticleSetDefinition') is not None else []
    rola = any(n.f(x) is not None for x in ('birthUvScrollRate', 'particleUVScrollRate', 'emitterUvScrollRate')) or n.no('textureMult').f('birthUvScrollRateMult') is not None
    L = dict(nome=n.v('emitterName') or '?', primitiva=prim, nasce_em=FORMAS.get(forma.classe, 'outra') if forma is not None else 'ponto', mistura=mis, mistura_bruta=b, vida_s=v0, vida_varia=hi / lo if lo > 0 else None, taxa=r0,
             atraso_s=n.num('timeBeforeFirstEmission', 0.), emissor_s=dura, continuo=int(not unica and dura is None), unica=int(unica), solta_s=n.num('particleLinger'), tam_x=None if tam is None else float(tam[0]), tam_y=None if tam is None else float(tam[1]),
             vel=mod(vel), acel=mod(ac), arrasto=mod(ar), gira_vel=mod(gv), passe=int(n.v('pass') or 0), importancia=n.v('importance'), no_chao=int(bool(n.v('isGroundLayer'))), recorta_no_chao=int(bool(n.v('useNavmeshMask'))),
             desligado=int(bool(n.v('disabled'))), preso=float(bw.em(0)[0, 0]) if bw else 0., orienta=int(bool(n.v('isDirectionOriented'))), textura=pt(tex), tex_cor=pt(rt), tex_mult=pt(tm), paleta=pt(pal.v('paletteTexture')), erosao_mapa=pt(ero.v('erosionMapName')),
             malha=pt(malha), quadros=int(n.v('numFrames') or 1), rola=int(rola), distorce=int(dis is not None), fresnel=int(ref.f('fresnelColor') is not None or ref.f('fresnel') is not None), ruido=int(fl is not None), filhos=len(filhos),
             sorteia_cor=int(bool(bc and bc.sorteio)), sorteia_tam=int(bool(es and es.sorteio)), sorteia_giro=int(bool((q := n.curva('birthRotation0', 3)) and q.sorteio)), alpha_ref=n.v('alphaRef'), profundidade=int(n.f('depthBiasFactors') is not None),
             material=int(n.f('materialOverrideDefinitions') is not None or n.f('CustomMaterial') is not None), total=total, vivas=vivas, raio=raio, cresce=float(esc[-1] / esc[0]) if esc[0] > 1e-3 else None, laco=int(laco))
    X = dict(filhos=filhos, laco=laco, atraso=L['atraso_s'], dura=0. if unica else dura, vida=vm, taxa=r0, unica=unica, raio=raio, desenha=False)
    if sc is not None and sc.t is not None and esc.max() > 1e-6:
        L['cresce_ate'] = float(np.interp(.9, np.maximum.accumulate(esc / esc.max()) + np.arange(21) * 1e-9, U)) if esc.argmax() else 0.
    if L['desligado'] or dis is not None or tex and NAO_DESENHA.search(L['textura']) or prim == 'sem desenho':
        return L, X
    # cor: nascimento x curva da vida x rampa x textura x textura que multiplica; alfa pela mesma conta, menos o que a erosão come
    nas = bc.em(.3)[0] * [bc.limites(i)[1] for i in range(4)] if bc else np.ones(4)
    viv = cc.em(U) if cc else np.ones((21, 4))
    q = T.faixa(rt) if rt and not re.search('default|white', L['tex_cor']) else None
    if q is not None:
        viv = viv * q[np.minimum((U * len(q)).astype(int), len(q) - 1)]
    a = T.pontos(tex)
    P = a[0] if a else np.ones((Texturas.N, 4))
    if a:
        L['tex_alfa'], L['borda_preta'] = int(a[1]), int(a[2])
    z = T.faixa(pal.v('paletteTexture')) if L['paleta'] else None
    if z is not None:                                          # a textura vira índice de uma rampa de cores
        P = np.c_[z[np.minimum((P[:, 0] * len(z)).astype(int), len(z) - 1), :3], P[:, 3]]
    if tm and (a2 := T.pontos(tm, 1)):
        P = P * a2[0]
    resta = np.ones(21)
    if L['erosao_mapa'] and (em := T.pontos(ero.v('erosionMapName'))) and (dc := ero.curva('erosionDriveCurve', 1)):
        corte = dc.em(U)[:, 0]
        largura = max(float(ero.v('erosionSliceWidth') or .1), .05)
        ZR = np.clip((em[0][:, 0][None] - corte[:, None]) / largura + .5, 0, 1)
        resta = np.where(corte > .02, ZR.mean(1), 1.)
        ZR = np.where(corte[:, None] > .02, ZR, 1.)
    else:
        ZR = None
    A = np.clip(viv[:, 3] * nas[3], 0, None)
    B = np.maximum(viv[:, :3] * nas[:3], 0)
    cob = np.clip(P[:, 3], 0, 1)
    luz = P[:, :3].max(1)
    if mis in SOMA:                                            # somando, a luz é o que aparece: preto não desenha
        op = np.minimum(A, 1) * B.max(1) * resta
        peso = cob * luz
    else:
        op = np.minimum(A, 1) * resta
        peso = cob
    if op.max() * peso.max() < 5e-3:
        L['some_por'] = 'invisível'
        return L, X
    mk = _marcos(op)
    k = int(op.argmax())
    L.update(op_pico=float(np.minimum(A, 1)[k] * resta[k]), op_fim=float(op[-1] / op.max()), pico_em=mk[0], sobe=mk[1], segura=mk[2], desce=mk[3], hdr=float(B.max()))
    fim = dict(alfa=np.minimum(A, 1)[-1] / max(np.minimum(A, 1).max(), 1e-6), erosao=resta[-1] / resta.max(), escala=esc[-1] / max(esc.max(), 1e-6), cor=B[-1].max() / max(B.max(), 1e-6) if mis in SOMA else 1.)
    L['some_por'] = '+'.join(x for x, y in fim.items() if y <= RESTO_ZERO[x]) or 'corta'
    media = lambda i: (np.clip(P[:, :3] * B[i], 0, 1) * peso[:, None]).sum(0) / peso.sum()
    L['cor_nasce'], L['cor_pico'], L['cor_fim'] = (hexa(media(i)) for i in (0, k, 20))
    C = P[:, :3] * B[k]
    al = np.clip(cob * min(A[k], 1.), 0, 1) * (ZR[k] if ZR is not None else 1)
    w = al * (np.clip(C.max(1), 0, 1) if mis in SOMA else 1.)
    S, V, G = sv(C)
    if w.sum() < 1e-3:
        return L, X
    L['ev5'], L['ev50'], L['ev95'] = quantis(V, w)
    L['eg50'] = quantis(G, w, (50,))[0]
    L['es5'], L['es50'], L['es95'] = quantis(S, w)
    W = w.sum()
    fr = lambda m: float(w[m].sum() / W)
    L['v100'], L['v0'], L['s100'], L['s0'] = fr(V >= .99), fr(V <= .01), fr(S >= .99), fr(S <= .01)
    # a cor escolhida no BIN no auge, sem a textura
    bs, bv, _ = sv(B[k][None])
    bb = B[k].max()
    L['bin_v'], L['bin_s'] = float(min(bb, 1)), None if not np.isfinite(bs[0]) else float(bs[0])
    L['bin_v100'], L['bin_s100'], L['bin_s0'] = int(bb >= .99), int(L['bin_s'] is not None and bs[0] >= .99), int(L['bin_s'] is not None and bs[0] <= .01)
    tela = compor(C, al, mis)
    vis = np.abs(tela - CHAO).max(1) > VISTO
    area = float(vis.mean())
    R2 = min(raio if raio else 30., 600.) ** 2
    L['area'] = area * R2
    if vis.any():
        Z = sv(tela[vis])
        um = np.ones(int(vis.sum()))
        for p, x in zip('svg', Z):
            L[p + '5'], L[p + '50'], L[p + '95'] = quantis(x, um)
        X['tela'] = [histo(x, um * area * R2 / vis.sum()) for x in (Z[1], Z[2], Z[0])]
    X['emite'] = [histo(x, w / W * area * R2) for x in (V, G, S)]
    X.update(desenha=True, op=op * esc ** 2 * R2 * float(peso.mean()))
    return L, X


PRIMITIVAS = {H('VfxPrimitive' + k): v for k, v in dict(ArbitraryQuad='quad solto', Mesh='malha', AttachedMesh='malha no corpo', CameraTrail='rastro de frente', ArbitraryTrail='rastro solto', Ray='raio', Beam='feixe', PlanarProjection='projecao',
                                                             CameraUnitQuad='quad de frente', CameraSegmentBeam='feixe', ArbitrarySegmentBeam='feixe', CameraQuad='quad de frente', CubeProjection='projecao', NonRenderable='sem desenho').items()}
FORMAS = {H('VfxShape' + k): v for k, v in dict(Legacy='sorteio', Box='caixa', Sphere='esfera', Cylinder='cilindro').items()}
FORMAS[H('VfxShape')], FORMAS[0xee39916f] = 'ponto', 'ponto deslocado'          # a segunda não tem nome público: só traz emitOffset fixo


# ------------------------------------------------------------------ um sistema
def tempo(X):
    """Luz somada de todas as camadas ao longo do relógio. -> dict (segundos) ou {}. Só faz sentido em sistema que acaba."""
    X = [x for x in X if x['desenha'] and not x['laco']]
    if not X:
        return {}
    fim = min(max(x['atraso'] + (x['dura'] or 0) + x['vida'] for x in X), 12.)
    if fim <= 0:
        return {}
    t = np.linspace(0, fim, 241)
    E, por = np.zeros(241), []
    for x in X:
        v = max(x['vida'], 1e-3)
        if x['unica'] or not x['dura']:
            y = x['taxa'] * np.interp((t - x['atraso']) / v, U, x['op'], 0, 0)
        else:
            g = np.r_[0, np.cumsum((x['op'][1:] + x['op'][:-1]) / 2) / 20] * v
            G = lambda s: np.interp(s / v, U, g)
            y = x['taxa'] * (G(np.clip(t - x['atraso'], 0, None)) - G(np.clip(t - x['atraso'] - x['dura'], 0, None)))
        por.append(y)
        E += y
    m = E.max()
    if m <= 0:
        return {}
    k = int(E.argmax())
    y = E / m
    cai = np.flatnonzero((np.arange(241) > k) & (y <= .5))
    viv = np.flatnonzero(y >= .1)
    return dict(energia_pico_s=float(t[k]), energia_pico=float(t[k] / fim), energia_sobe_s=float(t[k] - t[np.flatnonzero(y >= .1)[0]]), energia_meia_s=float((t[cai[0]] if len(cai) else fim) - t[k]), visivel_s=float(t[viv[-1]] - t[viv[0]]),
                camadas_no_pico=int(sum(p[k] > .05 * p.max() for p in por)))


def sistema(s, T):
    """-> (linha do sistema, [linhas dos emissores], filhos)"""
    n = No(s)
    L, X = [], []
    for k in ('complexEmitterDefinitionData', 'simpleEmitterDefinitionData'):
        for e in n.v(k) or []:
            a, x = emissor(e, T)
            L.append(dict(ordem=len(L), **a))
            X.append(x)
    at = [l for l in L if not l['desligado']]
    de = [(l, x) for l, x in zip(L, X) if x['desenha']]
    fim = [x['atraso'] + (x['dura'] or 0) + x['vida'] for l, x in zip(L, X) if not l['desligado'] and not x['laco'] and x['vida'] <= 30]
    r = dict(som=n.v('soundOnCreateDefault') or n.v('soundPersistentDefault') or None, voz=n.v('voiceOverOnCreateDefault') or n.v('voiceOverPersistentDefault') or None, buildup=n.v('buildUpTime'), escala_teto=n.v('overrideScaleCap'), visivel_ate=n.v('visibilityRadius'),
             emissores=len(L), ativos=len(at), desenham=len(de), continuos=sum(l['laco'] for l in at), persistente=int(any(l['laco'] for l, _ in de)), dura_s=max(fim) if fim else None, atraso_s=min((l['atraso_s'] for l in at), default=None),
             raio=max((l['raio'] for l, _ in de if l['raio']), default=None), malhas=sum(l['primitiva'].startswith('malha') for l in at), texturas=len({l[k] for l in at for k in ('textura', 'tex_mult', 'paleta', 'erosao_mapa') if l[k]}),
             erosao=sum(bool(l['erosao_mapa']) for l in at), distorce=sum(l['distorce'] for l in at), chao=sum(l['no_chao'] for l in at), preso=sum(l['preso'] > 0 for l in at), filhos=sum(l['filhos'] for l in at))
    c = [l['mistura'] for l in at]
    r.update(soma=c.count('soma'), alfa=c.count('alfa'), fabrica=c.count('fabrica'), outra=len(c) - c.count('soma') - c.count('alfa') - c.count('fabrica'))
    r.update(tempo(X) if not r['persistente'] else {})
    for nome, cha, q in (('tela', ('v', 'g', 's'), ('5', '50', '95')), ('emite', ('ev', 'eg', 'es'), ('50', '95'))):
        Hs = [x[nome] for _, x in de if nome in x]
        if Hs:
            for i, p in enumerate(cha):
                z = np.sum([y[i] for y in Hs], 0)
                if z.sum() > 0:
                    z = z / z.sum()
                    c = np.r_[0, np.cumsum(z)]
                    for y in q:
                        r[p + y] = float(np.interp(int(y) / 100, c + np.arange(FAIXAS + 1) * 1e-9, np.linspace(0, 1, FAIXAS + 1)))
                    r['hist_' + p] = [round(1000 * float(y)) for y in z]
    if 'v95' in r:
        r['contraste'] = r['g95'] - r['g5']
    r['area'] = float(sum(l.get('area') or 0 for l, _ in de)) or None
    return r, L, [f for x in X for f in x['filhos']]


# ------------------------------------------------------------------ uma skin
def _recursos(F):
    """({chave: sistema} do ResourceResolver da skin, {sistema: forma} do que só existe numa forma/nível (GearSkinUpgrade), {sistema: [chaves]} de tudo)"""
    R, G = F.resolver(), {}
    K = {}
    for k, v in R.items():
        K.setdefault(v, []).append(k)
    da_skin = set(R.values())
    i = 0
    for e in F.b.entradas:
        if e.classe == H('GearSkinUpgrade'):
            i += 1
            for x in percorrer(e):
                if x.hash == H('resourceMap') and isinstance(x.dado, list):
                    for k, v in x.dado:
                        if v and v not in da_skin:             # a mesma chave aponta para outro sistema em cada nível: nenhum pode sumir
                            G.setdefault(v, f'nivel{i}')
                            R.setdefault(k, v)
                            K.setdefault(v, []).append(k)
    return R, G, K


def _feiticos(f, F, ch):
    """({chave de efeito: papel que o feitiço dá}, {hash do clipe: quadro do disparo})"""
    ref, cast = {}, {}
    for l in F.links:
        if re.fullmatch(rf'data/characters/{ch}/{ch}\.bin', l) and (b := f.bin(l)):
            for e in b[0].entradas:
                if e.classe != H('SpellObject') or campo(e, 'mSpell') is None:
                    continue
                n = No(campo(e, 'mSpell'))
                for k, p in (('mMissileEffectKey', 'missil'), ('mHitEffectKey', 'impacto')):
                    if n.v(k):
                        ref[n.v(k)] = p if ref.get(n.v(k), p) == p else 'ambos'
                q, a = n.num('castFrame'), n.v('mAnimationName')
                s = (valor(e, 'mScriptName') or '').lower()
                if not a and re.search(r'(basic|crit)attack\d*$', s):
                    a = 'Crit' if 'crit' in s else 'Attack' + (re.search(r'\d*$', s)[0] or '1')
                if q and a:
                    cast.setdefault(H(a), q)
    return {k: p for k, p in ref.items() if p != 'ambos'}, cast


def corpo(f, F):
    """Cor da pele do campeão: 3 mil pontos por peça, espalhados pela área da malha visível, na textura de cor. -> dict com histogramas ou {}"""
    from .cor import de_dados, ler_malha
    a = F.aspecto()
    skn = ler_malha(f.arq(a['skn']))
    some, C, W = F.esconde(), [], []
    r = np.random.default_rng(3)
    for sub, _, _, i0, ni in skn['subs']:
        ts = [] if H(sub) in some or ni < 3 else [x for x in F.cor_de(a, sub)[0] if f.tem(x) and (x if isinstance(x, int) else fm.hash_caminho(x.lower())) not in de_dados()]
        if not ts:
            continue
        T = skn['idx'][i0:i0 + ni // 3 * 3].reshape(-1, 3)
        V, uv = skn['v']['p'].astype(float), skn['v']['uv'].astype(float)
        ar = np.linalg.norm(np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]), axis=1)
        if not (np.isfinite(ar).all() and ar.sum() > 0):
            continue
        n = 3000
        t = T[r.choice(len(T), n, p=ar / ar.sum())]
        b = r.dirichlet((1, 1, 1), n)
        q = (uv[t] * b[..., None]).sum(1)
        x = f.tex(ts[0], 512)
        f.t.clear()
        y, z = x.shape[:2]
        p = x[(q[:, 1] * y).astype(int) % y, (q[:, 0] * z).astype(int) % z]
        if np.ptp(p[:, :3], 0).max() < 4:                      # lisa: a cor vem do shader, não é pintura
            continue
        C.append(p[:, :3] / 255.)
        W.append(np.full(n, ar.sum() / n))
    return _cores('corpo', np.concatenate(C), np.concatenate(W)) if C else {}


def _corpos(ch, skins):
    from ..estudo import campeoes
    from .cor import DoJogo, Ficha
    f, r = DoJogo(campeoes()[ch]), []
    try:
        for s in skins:
            try:
                r.append((s, _limpo(corpo(f, Ficha(f, ch, s)))))
            except (KeyError, ValueError, IndexError, StopIteration) as e:
                r.append((s, {}))
                print(f'  sem cor do corpo: {ch}/{s} {type(e).__name__} {e}', flush=True)
    finally:
        f.fecha()
    return ch, r


def corpos():
    """Refaz só a cor do corpo (colunas corpo_* de vfx_skins)."""
    from ..projeto import paralelo
    d = {}
    for ch, s in sorted(feitas()):
        d.setdefault(ch, []).append(s)
    R = paralelo([(_corpos, ch, L) for ch, L in d.items()], 2)
    c = banco.abrir()
    cols = [x[1] for x in c.execute('PRAGMA table_info(vfx_skins)') if x[1].startswith('corpo_')]
    c.executemany(f"UPDATE vfx_skins SET {', '.join(f'{k} = ?' for k in cols)} WHERE ch = ? AND skin = ?", [(*[x.get(k) for k in cols], ch, s) for ch, L in R for s, x in L])
    c.commit()
    c.close()


def _cores(pre, C, W):
    S, V, G = sv(C)
    r = {}
    for p, x in (('v', V), ('g', G), ('s', S)):
        for q, y in zip((5, 50, 95), quantis(x, W)):
            r[f'{pre}_{p}{q}'] = y
        z = histo(x, W)
        r[f'{pre}_hist_{p}'] = [round(1000 * float(y)) for y in z / max(z.sum(), 1e-9)]
    return r


def _golpes(ch, skin):
    """{arquivo .anm: (fps, duração ms, instante do golpe ms, categoria)} do que a cinemática já mediu"""
    return {x['anm']: x for x in banco.consultar('SELECT a.anm, m.fps, m.s * 1000 AS ms, m.bate_ms AS golpe_ms, m.categoria FROM anms a JOIN medidas m ON m.conteudo = a.conteudo WHERE a.wad = ? OR a.ch = ?', ch, ch)}


def medir_skin(f, T, ch, skin, raridade, base, feitos, ref_cache):
    """-> (linha da skin, sistemas, emissores, eventos). feitos: {hash: medida} para o que várias skins do campeão partilham."""
    from . import cor
    from ..estudo import arquivo_do, folhas, nome as nome_clipe
    F = cor.Ficha(f, ch, skin)
    R, G, alvo = _recursos(F)
    alvo = {v: k for v, k in alvo.items() if v}
    if not ref_cache:
        ref_cache.append(_feiticos(f, F, ch))
        ref_cache.append(_golpes(ch, skin))
    (ref, cast), golpes = ref_cache
    falta = 0
    parados = {x.dado for k in ('idleParticlesEffects', 'PersistentEffectConditions') for x in (percorrer(campo(F.e, k)) if campo(F.e, k) is not None else ()) if x.hash == h('effectKey')}
    # quem dispara: eventos do grafo de animação
    C = F.grafo()
    ev, vistos = {}, set()
    for hc, c in C.items():
        for _, e in valor(c, 'mEventDataMap') or []:
            if e.classe != H('ParticleEventData'):
                continue
            n = No(e)
            s = R.get(n.v('mEffectKey'))
            if not s:
                continue
            q0 = n.num('mStartFrame', 0.)
            pares = [No(p).v('mBoneName') for p in n.v('mParticleEventDataPairList') or []]
            if (s, hc, q0) not in vistos:
                vistos.add((s, hc, q0))
                ev.setdefault(s, []).append((hc, q0, n.num('mEndFrame'), pares, n.v('mIsLoop'), n.v('mIsKillEvent')))
    S, E, V, pai, nomes = [], [], [], {}, {}
    for hs in alvo:
        if hs not in feitos:
            x = F.acha(hs)
            feitos[hs] = None if x is None or x.classe != SISTEMA else (valor(x, 'particleName') or f'{hs:08x}', *sistema(x, T))
        if feitos[hs] is None:
            falta += 1
            continue
        for k in feitos[hs][3]:
            if R.get(k):
                pai.setdefault(R[k], []).append(hs)
    usados = set()
    for hs, ks in alvo.items():
        if feitos[hs] is None:
            continue
        n, s, em, _ = feitos[hs]
        while n in usados:                                     # dois sistemas com o mesmo nome: a chave da tabela não pode engolir um
            n += '~'
        usados.add(n)
        nomes[hs] = n
        rs = {ref[k] for k in ks if k in ref}
        pr = rs.pop() if len(rs) == 1 else 'aura' if parados & set(ks) else None
        S.append(dict(ch=ch, skin=skin, sistema=n, raridade=raridade, forma=G.get(hs), papel=None, papel_por=None, papel_nome=papel_do_nome(n), papel_ref=pr, slot=slot(n), proprio=int(hs not in base), hash=f'{hs:08x}',
                      disparo='animação' if hs in ev else 'feitiço' if any(k in ref for k in ks) else 'persistente' if parados & set(ks) else 'filho' if hs in pai else 'script', filho_de=None, clipes=len({x[0] for x in ev.get(hs, [])}) or None, _h=hs, **s))
    por_h = {x['_h']: x for x in S}
    for x in S:
        if x['_h'] in pai:
            x['filho_de'] = nomes.get(pai[x['_h']][0])
    for hs, L in ev.items():
        if hs not in por_h:
            continue
        vs = []
        for hc, q0, q1, ossos, laco, mata in L:
            g = next((golpes[y] for c in folhas(C, hc) if (a := arquivo_do(c)) and (y := a if isinstance(a, str) and len(a) == 16 else f'{a if isinstance(a, int) else fm.hash_caminho(a.lower()):016x}') in golpes), None)
            v = dict(ch=ch, skin=skin, sistema=nomes[hs], clipe=nome_clipe(hc), quadro=q0, ate=q1, osso=','.join(_osso(o) for o in ossos if o) or None, laco=None if laco is None else int(bool(laco)), mata=None if mata is None else int(bool(mata)), proprio=por_h[hs]['proprio'], persistente=por_h[hs]['persistente'])
            if g and g['fps']:
                v.update(anm=g['anm'], fps=g['fps'], ms=q0 / g['fps'] * 1000, clipe_ms=g['ms'], golpe_ms=g['golpe_ms'], categoria=g['categoria'])
                if g['golpe_ms'] is not None and q0 / g['fps'] * 1000 <= g['ms'] + 1:
                    v['delta_ms'] = v['ms'] - g['golpe_ms']
            if hc in cast:
                v.update(cast_quadro=cast[hc], delta_cast=q0 - cast[hc])
            vs.append(v)
        por_h[hs]['quadros'] = [[v['clipe'], v['quadro']] for v in vs[:12]]
        V += vs
    atribuir(S, V)
    pap = {x['sistema']: x['papel'] for x in S}
    for v in V:
        v['papel'] = pap[v['sistema']]
    for x in S:
        E += [dict(ch=ch, skin=skin, sistema=x['sistema'], papel=x['papel'], proprio=x['proprio'], **l) for l in feitos[x['_h']][2]]
        del x['_h']
    try:
        k = corpo(f, F)
    except (KeyError, ValueError, IndexError, StopIteration):
        k = {}
    return dict(ch=ch, skin=skin, raridade=raridade, sistemas=len(S), proprios=sum(x['proprio'] for x in S), emissores=sum(x['emissores'] for x in S), chaves=len(R), sem_dado=falta, de_forma=len(G), versao=VERSAO, **k), S, E, V


@lru_cache(None)
def _ossos():
    from ..projeto import hashes
    r = {}
    with open(hashes('hashes.binhashes.txt'), encoding='utf8', errors='ignore') as f:
        for l in f:
            if re.search(r'(?i) (.*buffbone.*|[lrc]_\w+|root|spine\d?|head|weapon\w*|pelvis|hip)$', l):
                a, _, b = l.rstrip().partition(' ')
                r[int(a, 16)] = b
    return r


def _osso(o):
    return o.lower() if isinstance(o, str) else _ossos().get(o, f'{o:08x}').lower()


def _limpo(r):
    s = {}
    for k, v in r.items():
        if isinstance(v, (list, dict)):
            v = json.dumps(v, ensure_ascii=False, separators=(',', ':'))
        elif isinstance(v, (float, np.floating)):
            v = float(f'{v:.5g}') if math.isfinite(v) else None
        elif isinstance(v, (np.integer, bool)):
            v = int(v)
        s[k] = v
    return s


# ------------------------------------------------------------------ todas
def escopo():
    """{campeão: {skin: raridade}}: a skin 0 dos jogáveis e as skins do foco"""
    from .cor import escopo as e
    return e()


def _campeao(ch, skins):
    """Mede as skins de um campeão. -> (ch, [(skin, linhas...)], falhas). Não toca no banco."""
    from ..estudo import campeoes
    from .cor import DoJogo, Ficha
    os.environ.setdefault('RAYON_NUM_THREADS', '2')
    f, r, falhas, feitos, ref = DoJogo(campeoes()[ch]), [], [], {}, []
    try:
        T = Texturas(f)
        base = {x for x in _recursos(Ficha(f, ch, 0))[2] if x}
        for s, rar in skins.items():
            try:
                L, S, E, V = medir_skin(f, T, ch, s, rar, base if s else set(), feitos, ref)
                r.append((s, _limpo(L), [_limpo(x) for x in S], [_limpo(x) for x in E], [_limpo(x) for x in V]))
            except Exception as e:                             # noqa: BLE001 - uma skin fora do padrão não para as outras: vai para a lista de falhas
                falhas.append((s, f'{type(e).__name__} {str(e)[:200]}'))
    finally:
        f.fecha()
    return ch, r, falhas


def feitas():
    try:
        return {(x['ch'], x['skin']) for x in banco.consultar('SELECT ch, skin FROM vfx_skins WHERE versao = ?', VERSAO)}
    except Exception:                                          # noqa: BLE001 - a tabela ainda não existe
        return set()


def extrair(alvos=(), processos=2):
    from concurrent.futures import ProcessPoolExecutor, as_completed
    from ..projeto import _baixar
    os.environ['RAYON_NUM_THREADS'] = '2'
    pronto, fila = feitas(), []
    for ch, S in escopo().items():
        if (not alvos or ch in alvos) and (f := {s: r for s, r in S.items() if (ch, s) not in pronto}):
            fila.append((ch, f))
    fila.sort(key=lambda x: -len(x[1]))
    print(f'{len(pronto)} skins prontas, {sum(len(f) for _, f in fila)} na fila', flush=True)
    t0 = time.time()
    con = banco.abrir()
    with ProcessPoolExecutor(min(processos, 2), initializer=_baixar) as ex:
        for i, r in enumerate(as_completed([ex.submit(_campeao, c, f) for c, f in fila])):
            ch, L, falhas = r.result()
            for s, l, S, E, V in L:                            # uma transação curta por skin: o banco é partilhado
                con.execute('BEGIN IMMEDIATE')
                for t in ('vfx_sistemas', 'vfx_emissores', 'vfx_eventos'):
                    if con.execute('SELECT 1 FROM sqlite_master WHERE name = ?', (t,)).fetchone():
                        con.execute(f'DELETE FROM {t} WHERE ch = ? AND skin = ?', (ch, s))
                banco.gravar(con, 'vfx_sistemas', S, ['ch', 'skin', 'sistema'])
                banco.gravar(con, 'vfx_emissores', E, ['ch', 'skin', 'sistema', 'ordem'])
                banco.gravar(con, 'vfx_eventos', V, ['ch', 'skin', 'sistema', 'clipe', 'quadro'])
                banco.gravar(con, 'vfx_skins', [l], ['ch', 'skin'])
                con.commit()
            for s, m in falhas:
                print(f'  FALHA {ch}/{s}: {m}', flush=True)
            if falhas or i % 10 == 0:
                print(f'{i + 1}/{len(fila)} {ch} {time.time() - t0:.0f}s', flush=True)
    con.close()


def repapel():
    """Refaz só o papel (nome, slot e consequência) no banco, sem medir de novo: serve quando a regra de nome muda."""
    c = banco.abrir()
    for k in sorted(feitas()):
        S = banco.consultar('SELECT ch, skin, sistema, ativos, desenham, distorce, filhos, som, voz, papel_ref, filho_de FROM vfx_sistemas WHERE ch = ? AND skin = ?', *k)
        V = banco.consultar('SELECT sistema, categoria FROM vfx_eventos WHERE ch = ? AND skin = ?', *k)
        for x in S:
            x['papel_nome'], x['slot'] = papel_do_nome(x['sistema']), slot(x['sistema'])
        atribuir(S, V)
        c.execute('BEGIN IMMEDIATE')
        c.executemany('UPDATE vfx_sistemas SET papel = ?, papel_por = ?, papel_nome = ?, slot = ? WHERE ch = ? AND skin = ? AND sistema = ?', [(x['papel'], x['papel_por'], x['papel_nome'], x['slot'], *k, x['sistema']) for x in S])
        for t in ('vfx_emissores', 'vfx_eventos'):
            c.executemany(f'UPDATE {t} SET papel = ? WHERE ch = ? AND skin = ? AND sistema = ?', [(x['papel'], *k, x['sistema']) for x in S])
        c.commit()
    c.close()


if __name__ == '__main__':
    o, *a = sys.argv[1:] or ['']
    if o == 'extrair':
        extrair(a)
    elif o == 'papeis':
        repapel()
    elif o == 'corpos':
        corpos()
    elif o in ('tela', 'resumir'):
        from . import efeitos_resumo
        getattr(efeitos_resumo, o)()
    elif o == 'pranchas':
        from . import efeitos_pranchas
        efeitos_pranchas.todas(a)
    else:
        raise SystemExit(__doc__)
