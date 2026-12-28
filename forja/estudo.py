"""Estudo empírico: como as animações da Riot se comportam, em números (`./f estudo ...`). Fonte: os arquivos do jogo instalado, lidos e jogados fora.

  sistema     o que o MOTOR recebe: tempos de mistura por tipo de troca, clipes de transição, grupos de fase, clipe Turn, física em tempo real
  extrair     cinemática de cada clipe de cada conjunto escolhido (todas as bases + lendárias ou acima com animação própria) -> .cache/estudo
  padroes     junta tudo em `forja/padroes.json`: só percentis, correlações e modelos ajustados, por categoria
  comparar    um projeto contra os padrões, com o "antes" lido de um .fantome antigo
Tudo que sai daqui é MEDIDO nos arquivos. O que o arquivo não diz (curva da mistura, velocidade de giro do modelo) é do motor e fica marcado como inferido.
"""
import collections
from collections.abc import Mapping
import hashlib
from operator import index
import json
import re
import sys
import warnings
from functools import lru_cache
from pathlib import Path
import numpy as np
from . import formatos as fm, nomes
from .projeto import CACHE, curto, hashes, pasta_do_jogo
from .anatomia import APENDICE, tipo_apendice
from .medidas import _cadeias, _carrega, _curva32, _defasa, _giro, _qmul, _so_cadeias, entre, medir_forma_
from .grafo import arquivo_do, folhas, grafo_de

PASTA = CACHE / 'estudo'
VERSAO = 6          # arco completo e exclusões de cinemática
RAROS = ('kLegendary', 'kMythic', 'kUltimate', 'kExalted', 'kTranscendent')
CLASSES = ('hashes.bintypes.txt', 'hashes.binfields.txt', 'hashes.binhashes.txt')


class _NomesBin(Mapping):
    """hash -> nome de classe, campo, clipe ou osso, do dicionário da comunidade. Sem ele, num clone novo ou sem rede, fica vazio: o nome é conforto, e quem mede segue pelo número."""

    def __init__(self):
        self.lidos = {}
        try:
            self.pasta = [hashes(f) for f in CLASSES][0].parent                # baixa o que faltar
        except (SystemExit, OSError):
            self.pasta = None
            print('sem o dicionário de nomes: clipe e osso aparecem como número. ./f extrair NOME o baixa', file=sys.stderr)

    def __iter__(self):
        return iter(()) if self.pasta is None else nomes.chaves(self.pasta, CLASSES)

    def __len__(self):
        return sum(1 for _ in self)

    def __getitem__(self, h):
        try:
            h = index(h)
        except TypeError:
            raise KeyError(h) from None
        if self.pasta is None or not 0 <= h <= 0xffffffff:
            raise KeyError(h)
        if h not in self.lidos:
            self.lidos[h] = next((a[0] for a in map(str.split, nomes.procurar(self.pasta, h, CLASSES)) if len(a) == 1), None)
        if self.lidos[h] is None:
            raise KeyError(h)
        return self.lidos[h]


@lru_cache
def nomes_bin():
    return _NomesBin()


def nome(h):
    return nomes_bin().get(h, f'{h:08x}') if isinstance(h, (int, np.integer)) else h


@lru_cache
def nomes_anm():
    """hash do caminho -> (campeão, pasta da skin, nome do clipe sem prefixo)"""
    t = {}
    with open(hashes(), encoding='utf8') as h:
        for l in h:
            if '/animations/' in l and l.endswith('.anm\n'):
                k, p = l.rstrip().split(' ', 1)
                m = re.match(r'assets/characters/([^/]+)/(?:skins/([^/]+)/)?animations/(.+)\.anm$', p.lower())
                if m:
                    t[int(k, 16)] = (m[1], m[2] or 'base', re.sub(rf'^{m[1]}_|^(skin|base)\d*_', '', re.sub(rf'^{m[1]}_', '', m[3].rsplit('/', 1)[-1])))
    return t


CATEGORIAS = (                                                   # a primeira que casar vale; nomes reais dos arquivos e dos clipes
    ('virada', r'(^|_)turn(_|$|\d|l|r)|turn_?(left|right)|_turn'), ('morte', r'death|die'), ('recall', r'recall|teleport'),
    ('emote', r'dance|joke|taunt|laugh|emote|celebr|toast'), ('renasce', r'respawn|spawn'),
    ('critico', r'crit'),
    ('sai_do_ataque', r'(attack|crit).*(to_?(run|idle|walk|move))'), ('sai_da_magia', r'(spell|ult|cast|^[qwer]_).*to_?(run|idle|walk|move)'),
    ('entra_na_corrida', r'idle.*(to|2)_?run|(run|haste).*(_in$|_into|_start|_intro|_runin$|_trans)|^in_?to_?run|to_run$'), ('sai_da_corrida', r'(run|haste).*(to|2)_?idle|run.*(_out|_stop|_end|idlein$)|idle_?(in|enter|into)|to_?idle$'),
    ('ataque', r'attack|^aa\d|basic'), ('magia', r'spell|^[qwer]\d?(_|$)|ult|cast|dash|channel'),
    ('anda', r'walk|run_?slow|run_?injured|stalk'), ('corre_rapido', r'run_?(fast|haste|sprint|homeguard)|homeguard|haste|sprint'), ('corre', r'run'), ('parado_variante', r'idle_?([2-9]|1[0-9]|var|fidget|b$|c$)'), ('parado', r'idle'))


def categoria(clipe):
    c = clipe.lower()
    return next((k for k, r in CATEGORIAS if re.search(r, c)), 'outro')


@lru_cache
def raridade():
    """(id do campeão * 1000 + skin) -> raridade, do cliente instalado; e apelido -> id"""
    p = pasta_do_jogo().parent / 'Plugins/rcp-be-lol-game-data'
    r = []
    for q in ('skins.json', 'champion-summary.json'):
        for w in sorted(p.glob('default-assets*.wad')):
            try:
                j = json.loads(fm.Wad(w).ler('plugins/rcp-be-lol-game-data/global/default/v1/' + q))
                break
            except KeyError:
                j = {}
        r.append(j)
    return {x['id']: (x['name'], x['rarity']) for x in (r[0].values() if isinstance(r[0], dict) else r[0])}, {x['alias'].lower(): x['id'] for x in r[1]}


def _patch_do_cliente():
    """O patch do jogo instalado agora, o mesmo campo que o catálogo guarda. None se o cliente não disser. Lido a cada medição: o jogo se atualiza no meio de um lote."""
    try:
        return json.loads((pasta_do_jogo() / 'content-metadata.json').read_text())['version'] or None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _patch_se_igual(antes):
    """O patch só vale para o que foi medido se era o mesmo antes e depois da medição."""
    return antes if antes and antes == _patch_do_cliente() else None


def _origem_comum(fontes):
    """[(versão da extração, patch)] de cada fonte -> dict(versao, patch, fontes). Só há patch quando todas o provam, é um só e todas são desta extração.
    Fonte antiga, sem patch, continua desconhecida: nunca herda o de hoje."""
    fontes = [tuple(x) for x in fontes]
    conta = collections.Counter(f'extração {v or "desconhecida"}, patch {p or "desconhecido"}' for v, p in fontes)
    versao, patch = next(iter(set(fontes))) if len(set(fontes)) == 1 else (None, None)
    return dict(versao=versao, patch=patch if versao == VERSAO else None, fontes=dict(sorted(conta.items())))


def campeoes():
    return {p.name[:-11].lower(): p for p in sorted((pasta_do_jogo() / 'DATA/FINAL/Champions').glob('*.wad.client')) if '.' not in p.name[:-11] and p.name != 'TFTChampion.wad.client'}


@lru_cache(2)
def _wads(pasta, _hora):
    return {p.name[:-11].lower(): p for p in sorted(pasta.glob('*.wad.client')) if '.' not in p.name[:-11]}


def wad_catalogo(nome):
    """WAD de qualquer modelo da base, inclusive o auxiliar TFTChampion, que não é campeão. A pasta só é relida quando a lista de arquivos muda."""
    pasta = pasta_do_jogo() / 'DATA/FINAL/Champions'
    return _wads(pasta, pasta.stat().st_mtime_ns)[nome]


def categoria_do(clipes, h, cache):
    """Pelo nome do clipe no grafo; se o nome não é conhecido, pelo nome do arquivo que ele toca."""
    if h not in cache:
        n = nomes_bin().get(h)
        k = categoria(n) if n else 'outro'
        if k == 'outro':
            for c in folhas(clipes, h)[:1]:
                p = arquivo_do(c)
                q = nomes_anm().get(p if isinstance(p, int) else fm.hash_caminho(p.lower()))
                k = categoria(q[2]) if q else k
        cache[h] = k
    return cache[h]


def sistema():
    """Mede o que o grafo entrega ao motor, em todos os campeões. -> dict (também gravado em .cache/estudo/sistema.json)"""
    tempos, tipos, fase, curvas, cascata, meta = collections.defaultdict(list), collections.Counter(), {}, {}, collections.Counter(), {}
    por = collections.defaultdict(lambda: collections.defaultdict(list))
    patch = _patch_do_cliente()
    for ch, p in campeoes().items():
        w = fm.Wad(p)
        g = grafo_de(w, ch)
        if not g:
            continue
        clipes, e = g
        cat = {}
        cascata[round(fm.valor(e, 'mCascadeBlendValue', -1) or 0, 3)] += 1
        for k, x in fm.valor(e, 'mBlendDataTable', []) or []:
            a, z = categoria_do(clipes, k >> 32, cat), categoria_do(clipes, k & 0xffffffff, cat)
            if (k >> 32) not in clipes or (k & 0xffffffff) not in clipes or 'outro' in (a, z):
                continue
            por[f'{a}>{z}'][ch].append(-1. if x.classe == fm.H('TransitionClipBlendData') else float(fm.valor(x, 'mTime', .2) or 0.))
        sg = fm.valor(e, 'mSyncGroupDataMap', []) or []
        if sg:
            onde = collections.defaultdict(list)
            for h, c in clipes.items():
                s = fm.valor(c, 'mSyncGroupDataName')
                if s:
                    onde[nome(s)].append(nome(h))
            fase[ch] = {'grupos': {nome(h): {nome(f.hash): f.dado for f in x.dado} for h, x in sg}, 'clipes': onde}
        for h, c in clipes.items():
            u = fm.campo(c, 'Updater')
            if u is not None and 'Turn' in nome(u.classe):
                pares = []
                for x in fm.valor(c, 'mParametricPairDataList', []) or []:
                    f = folhas(clipes, fm.valor(x, 'mClipName', 0))
                    q = arquivo_do(f[0]) if f else None
                    pares.append((float(fm.valor(x, 'mValue', 0.) or 0.), q))
                t = fm.valor(c, 'mTrackDataName')
                tr = dict(fm.valor(e, 'mTrackDataMap', []) or []).get(t)
                curvas.setdefault(ch, []).append(dict(clipe=nome(h), motor=nome(u.classe), pares=pares, trilha=nome(t) if t else None,
                                                      modo=fm.valor(tr, 'mBlendMode', 0) if tr is not None else None, prioridade=fm.valor(tr, 'mPriority', 0) if tr is not None else None,
                                                      peso=fm.valor(tr, 'mBlendWeight', 1.) if tr is not None else None))
    r = {}
    for k, d in por.items():                                      # cada campeão pesa igual: a mediana dele entra uma vez
        t = [np.median([y for y in v if y >= 0]) for v in d.values() if any(y >= 0 for y in v)]
        clipe = np.mean([any(y < 0 for y in v) for v in d.values()])
        r[k] = dict(campeoes=len(d), pares=sum(map(len, d.values())), com_clipe=round(float(clipe), 3), ms=[round(float(x) * 1000) for x in np.percentile(t, (10, 25, 50, 75, 90))] if t else None,
                    zero=round(float(np.mean([y == 0 for v in d.values() for y in v if y >= 0] or [0])), 3))
    s = dict(misturas=r, fase=fase, viradas=curvas, cascata={str(k): v for k, v in cascata.items()}, versao=VERSAO, patch=_patch_se_igual(patch))
    PASTA.mkdir(parents=True, exist_ok=True)
    (PASTA / 'sistema.json').write_text(json.dumps(s, indent=1))
    return s


def mostrar_sistema():
    s = sistema()
    print(f'{"troca":36s}{"campeões":>9s}{"pares":>7s}{"com clipe":>10s}{"seca (0 ms)":>12s}   ms: 10% 25% mediana 75% 90%')
    for k, v in sorted(s['misturas'].items(), key=lambda x: -x[1]['campeoes']):
        if v['campeoes'] >= 12:
            print(f"{k:36s}{v['campeoes']:9d}{v['pares']:7d}{v['com_clipe']:10.0%}{v['zero']:12.0%}   {v['ms']}")
    print('valor de cascata do grafo:', s['cascata'])
    print(len(s['fase']), 'campeões com grupo de fase:', {k: {a: len(b) for a, b in v['clipes'].items()} for k, v in list(s['fase'].items())[:40]})
    print(len(s['viradas']), 'campeões com clipe de virada')
    for ch, l in s['viradas'].items():
        for x in l:
            print(f"  {ch:14s}{x['clipe'][:22]:23s}{x['motor'][:34]:35s}{str(x['trilha'])[:14]:15s} modo {x['modo']} peso {x['peso']}  ângulos {[round(a) for a, _ in x['pares']]}")


# ------------------------------------------------------------------------------------------------------------------ cinemática
FREQ, AMORT = np.array([.4, .6, .9, 1.3, 1.8, 2.5, 3.5, 5., 7.]), np.array([.15, .3, .5, .8, 1.2, 1.8])


def _passo(loc, nomes):
    """Quadros de um passo (meia passada), pelo pé"""
    if 'peE' not in nomes:
        return None
    a = loc[:-1, nomes.index('peE'), 1]
    F = np.abs(np.fft.rfft(a - a.mean()))
    return len(a) / (2 * (np.argmax(F[1:9]) + 1)) if len(F) > 9 and np.ptp(a) > 5 else None


def _osc(u, fps, ciclo):
    """Resposta de cada mola-amortecedor da grade ao empurrão u (n, d). -> (grade, n, d)"""
    n = len(u)
    if ciclo:
        x, corte = u, slice(0, n)
    else:
        z = np.zeros((int(2.5 * fps), u.shape[1]))
        x, corte = np.r_[z[:int(.3 * fps)], u, z], slice(int(.3 * fps), int(.3 * fps) + n)
    w = 2 * np.pi * np.fft.rfftfreq(len(x), 1 / fps)
    F = np.fft.rfft(x, axis=0)
    w0, z = (2 * np.pi * FREQ)[:, None, None], AMORT[None, :, None]
    G = 1 / (w0 ** 2 - w ** 2 + 2j * z * w0 * w)                                  # (f, z, w)
    return np.fft.irfft(G.reshape(-1, len(w))[..., None] * F[None], len(x), axis=1)[:, corte]


NAO_E_APENDICE = r'(?i)spine|neck|buff|thumb|index|middle|ring|pinky|finger|toe|grnd|ground|roll|mini|arm|leg_|hip|knee|elbow|hand|foot|clav|shoulder|jaw|eye|brow|lip|mouth|cam|snap|twist|helper|root|weapon|cheek|tongue|_vfx|fx_|locator|_loc|mask|prop'


def correntes(E, maximo=10):
    """Cadeias de apêndice, mesmo quando o esqueleto não as liga (Evelynn: cada osso da cauda é filho solto): mesmo nome com número crescente,
    trechos que se continuam viram um só. -> [([ossos da base à ponta], osso do CORPO que a carrega)]"""
    from .anatomia import partes
    grupos = collections.defaultdict(list)
    for i, n in enumerate(E.nomes):
        m = re.search(r'\d+(?!.*\d)', n)
        if m and (not re.search(NAO_E_APENDICE, n) or re.fullmatch(r'[LRC]_Arm\d+', n)):               # os tentáculos do Vel'Koz chamam-se Arm1 a Arm16
            grupos[n[:m.start()] + '#' + n[m.end():]].append((int(m[0]), i))
        m = re.fullmatch(r'(.+?)(?:_([a-pA-P]))?(_SKN)?', n)                                           # campeões antigos contam em letras: tail, tail_b, tail_c
        if m and not re.search(r'\d', n) and not re.search(NAO_E_APENDICE, m[1] + '_') and not re.search('(?i)grnd|leg|attach|_un', n):
            grupos[m[1].lower() + '_@' + (m[3] or '')].append((ord((m[2] or 'a').lower()) - 97, i))
    r = [[i for _, i in sorted(g)] for g in grupos.values() if len(g) >= 2]
    P = E.bind[:, :3, 3]
    passo = lambda c: np.linalg.norm(np.diff(P[c], axis=0), axis=-1)
    r = [c for c in r if passo(c).min() > 1e-4 and passo(c).max() < 6 * np.median(passo(c))]        # numerados mas espalhados (pedras, adereços) não são cadeia
    junta = True
    while junta:
        junta = False
        for a in r:
            for b in r:
                if a is not b and tipo_apendice(E.nomes[a[0]]) == tipo_apendice(E.nomes[b[0]]) and (E.pai[b[0]] == a[-1] or np.linalg.norm(P[b[0]] - P[a[-1]]) < 1.3 * np.median(passo(a))) and np.linalg.norm(P[b[-1]] - P[a[0]]) > np.linalg.norm(P[a[-1]] - P[a[0]]):
                    r = [c for c in r if c is not a and c is not b] + [a + b]
                    junta = True
                    break
            if junta:
                break
    corpo = {i for k, i in partes(E).items() if i is not None} or {next((i for i, n in enumerate(E.nomes) if re.fullmatch('(?i)(c_)?(root|pelvis)(_skn)?', n)), 0)}
    fim = []
    for c in r:
        reto = np.linalg.norm(P[c[-1]] - P[c[0]]) / max(passo(c).sum(), 1e-6)
        if len(c) < 3 or reto < .25 or re.fullmatch(r'[LRC]_Arm\d+', E.nomes[c[0]]) and len(c) < 8:
            continue
        b = int(E.pai[c[0]])
        while b >= 0 and b not in corpo:
            b = int(E.pai[b])
        if b < 0:                                                 # solta do corpo no esqueleto: quem a carrega é a parte mais perto da raiz dela
            b = min(corpo, key=lambda i: np.linalg.norm(P[i] - P[c[0]]))
        fim.append((c, b))
    return sorted(fim, key=lambda x: (tipo_apendice(E.nomes[x[0][0]]) == 'outro', -passo(x[0]).sum()))[:maximo]


def _arco(q):
    # O menor produto escalar absoluto dá o maior ângulo. Limita a matriz temporária.
    menor = min(np.abs(q[i:i + 128] @ q.T).min() for i in range(0, len(q), 128))
    return round(float(np.degrees(2 * np.arccos(min(1., menor)))), 1)


def _impedimento(E, W, p):
    if len(W) < 2:
        return
    idx = list(p.values()) or list(range(len(E.bind)))
    if np.ptp(E.bind[idx, :3, 3], axis=0).max() > .01 and np.ptp(W[..., :3, 3][:, idx], axis=1).max() < .001:
        return 'ossos coincidentes em todos os quadros, possível aditivo sem pose base'
    if 'quadril' in p:
        raiz = p['quadril']
        while E.pai[raiz] >= 0:
            raiz = E.pai[raiz]
        salto = np.linalg.norm(np.diff(W[:, raiz, :3, 3], axis=0), axis=1).max()
        if salto > max(np.ptp(E.bind[idx, 2, 3]), .3):
            return f'raiz desloca {salto:.3f} m em um quadro, acima de uma altura corporal'


def cinematica(E, W, fps, cadeias, *, motivos=None):
    """W (n,J,4,4) em metros -> medidas de um clipe, sem escala (% da altura), em graus e segundos; e os sinais das cadeias para ajustar a lei."""
    from .esqueleto import orto, quat, unit
    from .anatomia import partes_com_reserva
    from .medidas import qualidade as medir
    p = partes_com_reserva(E)
    if motivo := _impedimento(E, W, p):
        if motivos is not None:
            motivos.append(motivo)
        return None
    m = medir(E, W, fps, [])
    if m is None:
        return _so_cadeias(E, W, fps, cadeias)
    r, energia = {k: round(v, 4) for k, v in m[0].items()}, m[1]
    nomes, idx = list(p), list(p.values())
    alt = max(np.ptp(E.bind[idx, 2, 3]), .3)
    X = W[:, idx][..., :3, 3] / alt * 100
    Rm = orto(W[:, idx][..., :3, :3] @ np.swapaxes(E.bind[idx, :3, :3], -1, -2))        # giro desde o repouso, nos eixos do personagem
    q = quat(Rm)
    w = np.degrees(_giro(q)) * fps                                                # velocidade angular, graus/s
    wn = np.linalg.norm(w, axis=-1)
    iq = nomes.index('quadril')
    B = Rm[:, iq]
    loc = np.einsum('nji,nkj->nki', B, X - X[:, [iq]])
    v = np.linalg.norm(np.diff(loc, axis=0), axis=-1) * fps
    n = len(W)
    fecha = entre(q[0], q[-1]).max() < 4 and np.linalg.norm(X[0] - X[-1], axis=-1).max() < 3
    r.update(n=n, fps=round(fps, 2), s=round((n - 1) / fps, 3), ciclo=bool(fecha))
    q95 = lambda x: float(np.percentile(x, 95))
    r['partes'] = {k: dict(vel=round(float(v[:, i].mean()), 1), vel95=round(q95(v[:, i]), 1), giro=round(float(wn[:, i].mean()), 1), giro95=round(q95(wn[:, i]), 1),
                           acel95=round(q95(np.linalg.norm(np.diff(w[:, i], axis=0), axis=-1) * fps), 0), amp=round(float(np.linalg.norm(np.ptp(loc[:, i], axis=0))), 1),
                           arco=_arco(q[:, i])) for i, k in enumerate(nomes)}
    volta = _passo(loc, nomes) if fecha else None
    vq = np.linalg.norm(np.diff(X[:, iq], axis=0), axis=-1) * fps
    r['quadril_vel'], r['quadril_sobe'] = round(float(vq.mean()), 1), round(float(np.ptp(X[:, iq, 2])), 2)
    r['tranco'] = round(float(np.linalg.norm(np.diff(X[:, [iq]], 3, axis=0), axis=-1).max() * fps ** 3 / 1000), 1) if n > 4 else 0.
    ang = lambda R: np.degrees(np.stack([np.arcsin(np.clip(-R[:, 1, 2], -1, 1)), np.arcsin(np.clip(R[:, 0, 2], -1, 1)), np.unwrap(np.arctan2(R[:, 1, 0], R[:, 0, 0]))], -1))
    eixos = {k: ang(Rm[:, nomes.index(k)]) for k in ('quadril', 'peito', 'cabeca') if k in p}                       # frente (+ = para a frente: -Y), lado, giro
    r['eixos'] = {k: [[round(float(x), 1) for x in a.mean(0)], [round(float(x), 1) for x in np.ptp(a, axis=0)]] for k, a in eixos.items()}
    r['defasa'] = {f'{a}>{b}': _defasa(wn[:, nomes.index(a)], wn[:, nomes.index(b)], fps, volta) for a, b in (('quadril', 'peito'), ('peito', 'cabeca'), ('peito', 'maoE'), ('peito', 'maoD'), ('cotE', 'maoE'), ('cotD', 'maoD')) if a in p and b in p}
    if 'peito' in p:
        a, b = eixos['quadril'][:, 2], eixos['peito'][:, 2]
        r['contra'] = round(float(np.corrcoef(a, b)[0, 1]) if np.ptp(a) > .5 and np.ptp(b) > .5 else 0., 3)      # -1: ombro gira contra a bacia, como em quem corre
    if 'peE' in p and 'peD' in p:
        a, b = (loc[:, nomes.index(k), 1] for k in ('peE', 'peD'))
        F = np.abs(np.fft.rfft(a[:-1] - a[:-1].mean()))
        r['voltas'] = int(np.argmax(F[1:9]) + 1) if len(F) > 9 else 1
        if fecha:
            h = len(a[:-1]) // (2 * r['voltas'])
            r['simetria'] = round(float(np.corrcoef(a[:-1], np.roll(b[:-1], h))[0, 1]), 3) if np.ptp(a) > 1 and np.ptp(b) > 1 else None
            r['fase0'] = round(float(-np.angle(np.fft.rfft(a[:-1] - a[:-1].mean())[r['voltas']]) / (2 * np.pi) % 1), 3)
    if 'maoE' in p and 'maoD' in p:                                               # golpe: a mão que manda
        i = max((nomes.index('maoE'), nomes.index('maoD')), key=lambda i: v[:, i].max())
        t = int(v[:, i].argmax())
        lado = unit(np.gradient(loc[:, i], axis=0)[min(t + 0, n - 1)])
        a = (loc[:, i] - loc[0, i]) @ lado
        alto = np.flatnonzero(energia > .25 * energia.max())
        r['golpe'] = dict(pico_ms=round(t * 1000 / fps), pico=round(t / max(n - 1, 1), 3), recuo=round(float(-min(0, a[:t + 1].min())), 1), passa=round(float(a[t:].max() - a[-1]), 1),
                          avanca=round(float(a[t:].max() - a[:t + 1].min()), 1), solta_ms=round((alto[-1] - t) * 1000 / fps) if len(alto) else 0, em_ms=round((v[:, i] > .5 * v[:, i].max()).sum() * 1000 / fps))
    r['energia'] = _curva32(energia)
    rel = quat(np.swapaxes(B, -1, -2)[:, None] @ Rm)
    rel[:, iq] = q[:, iq]
    r['partes_ordem'] = nomes
    fs = np.unique(np.linspace(0, n - 1, 13 if fecha else 2).astype(int))
    r['poses'] = [] if n > 400 else [[[round(float(x), 4) for x in a] for a in rel[f]] for f in fs]
    r['pontas_giro'] = [round(float(wn[:2].mean()), 1), round(float(wn[-2:].mean()), 1)]
    r['cadeias'], sinais, r['entre_cadeias'] = _cadeias(E, W, fps, cadeias, alt, fecha, volta)
    return r, sinais


class Lei:
    """Uma lei só para a cadeia em TODOS os clipes: mola-amortecedor empurrada pela aceleração da base. R² validado em clipes que não entraram no ajuste."""

    def __init__(self):
        self.a = [[np.zeros((len(FREQ) * len(AMORT), 6, 6)), np.zeros((len(FREQ) * len(AMORT), 6, 6)), np.zeros(6), 0] for _ in range(2)]

    def soma(self, u, y, ciclo, fps, k):
        Z = _osc(u, fps, ciclo)
        Z = Z - Z.mean(1, keepdims=True)
        Y = (y - y.mean(0)).reshape(len(y), 6)
        a = self.a[k % 2]
        a[0] += np.einsum('gni,gnj->gij', Z, Z)
        a[1] += np.einsum('gni,nj->gij', Z, Y)
        a[2] += (Y * Y).sum(0)
        a[3] += len(y)

    def ajuste(self):
        r = []
        if min(a[3] for a in self.a) < 30:
            return None
        for i, fora in ((slice(0, 3), 'meio'), (slice(3, 6), 'ponta')):
            nota, B = np.zeros(len(FREQ) * len(AMORT)), None
            for k in (0, 1):
                T, V = self.a[k], self.a[1 - k]
                reg = np.eye(6) * 1e-3 * np.trace(T[0], axis1=1, axis2=2)[:, None, None] / 6 + np.eye(6) * 1e-12
                b = np.linalg.solve(T[0] + reg, T[1][..., i])
                sobra = V[2][i].sum() - 2 * np.einsum('gij,gij->g', b, V[1][..., i]) + np.einsum('gij,gik,gkj->g', b, V[0], b)
                nota += (1 - sobra / max(V[2][i].sum(), 1e-9)) / 2
            g = int(np.argmax(nota))
            A = self.a[0][0][g] + self.a[1][0][g]
            b = np.linalg.solve(A + np.eye(6) * (1e-3 * np.trace(A) / 6 + 1e-12), (self.a[0][1] + self.a[1][1])[g][:, i])
            r.append(dict(onde=fora, explica=round(float(nota[g]), 3), hz=float(FREQ[g // len(AMORT)]), amort=float(AMORT[g % len(AMORT)]), ganho=[[round(float(x), 3) for x in l] for l in b]))
        return r


def _arquivos_aditivos(clipes, entrada):
    # A trilha pode pertencer ao seletor. Há grafos com trilha Additive e modo 1.
    trilhas = {h for h, t in fm.valor(entrada, 'mTrackDataMap', []) or [] if fm.valor(t, 'mBlendMode', 0) == 2}
    trilhas.add(fm.H('Additive'))
    arquivos = (arquivo_do(f) for h, c in clipes.items() if fm.valor(c, 'mTrackDataName') in trilhas for f in folhas(clipes, h))
    return {f if isinstance(f, int) else fm.hash_caminho(f.lower()) for f in arquivos}


def _conjunto(nome_):
    """'evelynn' ou 'zed/13' -> mede todos os clipes atômicos do grafo que são deste conjunto; grava .cache/estudo/medidas/NOME.json (só números)"""
    import tempfile
    from pathlib import Path
    from .esqueleto import Esqueleto
    ch, _, sk = nome_.partition('/')
    sk = int(sk or 0)
    alvo = PASTA / 'medidas' / f'{ch}_{sk}.json'
    if _feito(nome_):
        return nome_, -1
    alvo.parent.mkdir(parents=True, exist_ok=True)
    r = dict(conjunto=nome_, clipes={}, leis={}, tentado=VERSAO, nao_medidos={})
    patch = _patch_do_cliente()
    try:
        w = fm.Wad(campeoes()[ch])
        b = fm.Bin(w.ler(f'data/characters/{ch}/skins/skin{sk}.bin'))
        esq = next(fm.valor(f, 'skeleton') for e in b.entradas for f in fm.percorrer(e) if f.hash == fm.H('skinMeshProperties'))
        g = grafo_de(w, ch, sk) or grafo_de(w, ch, 0)
        clipes, entrada = g
        aditivos = _arquivos_aditivos(clipes, entrada)
        with tempfile.TemporaryDirectory(prefix='estudo_') as d:
            a = Path(d) / 'a'
            a.write_bytes(w.ler(esq if isinstance(esq, int) else esq.lower()))
            E = Esqueleto(a)
            cad = correntes(E)
            leis, vistos, cat, i = [Lei() for _ in cad], set(), {}, 0
            r['cadeias'] = [[E.nomes[c[0]], len(c), tipo_apendice(E.nomes[c[0]]), E.nomes[b]] for c, b in cad]
            for h, c in clipes.items():
                f = arquivo_do(c)
                if f is None:
                    continue
                f = f if isinstance(f, int) else fm.hash_caminho(f.lower())
                dono = nomes_anm().get(f)
                if f in vistos or (sk and dono and dono[1] not in (f'skin{sk}', f'skin{sk:02d}', f'skin{sk:03d}')):
                    continue
                vistos.add(f)
                if f in aditivos:
                    r['nao_medidos'][nome(h)] = 'trilha aditiva sem pose base'
                    continue
                try:
                    a.write_bytes(w.ler(f))
                    T, R, S, fps, _ = fm.ler_anm(a, E.sk)
                    if not 8 <= len(T) <= 900:
                        continue
                    motivos = []
                    x = cinematica(E, E.fk(T, R, S), fps, cad, motivos=motivos)
                    if motivos:
                        r['nao_medidos'][nome(h)] = motivos[0]
                except (KeyError, ValueError, IndexError, np.linalg.LinAlgError):
                    continue
                if x is None:
                    continue
                m, s = x
                t = fm.valor(c, 'mTrackDataName')
                m.update(cat=categoria_do(clipes, h, cat), arquivo=dono[2] if dono else None, trilha=nome(t) if t else None)
                r['clipes'][nome(h)] = m
                for l, q in zip(leis, s):
                    if q is not None and q[1].std(0).max() > .005:
                        l.soma(*q, fps, i)
                i += 1
            r['leis'] = {E.nomes[c[0]]: l.ajuste() for (c, _), l in zip(cad, leis)}
    except (KeyError, StopIteration, ValueError, AttributeError, TypeError, IndexError) as e:
        r['erro'] = f'{type(e).__name__} {str(e)[:90]}'
    r['patch'] = _patch_se_igual(patch)
    alvo.write_text(json.dumps(r))
    return nome_, len(r['clipes'])


def conjuntos():
    """Todas as bases e TODA skin com animação própria no jogo, de qualquer raridade."""
    r = list(campeoes())
    tem = collections.Counter()
    for ch, p in campeoes().items():
        w = fm.Wad(p)
        for k, (c, s, _) in nomes_anm().items():
            if c == ch and (m := re.fullmatch(r'skin0*(\d+)', s)) and k in w.blocos:
                tem[ch, int(m[1])] += 1
    return r + [f'{c}/{s}' for (c, s), n in sorted(tem.items()) if s]


def _feito(x):
    f = PASTA / 'medidas' / f"{x.partition('/')[0]}_{x.partition('/')[2] or 0}.json"
    return f.exists() and json.loads(f.read_text()).get('tentado') == VERSAO


def extrair(alvos=(), limite=0):
    from .projeto import paralelo
    lista = PASTA / 'conjuntos.json'
    if not lista.exists():
        lista.write_text(json.dumps(conjuntos()))
    quais = [x for x in alvos or json.loads(lista.read_text()) if not _feito(x)]
    total = len(quais)
    for x in paralelo([(_conjunto, x) for x in quais[:limite or None]], 3) if quais else ():
        print(*x, end='; ')
    print(f'\n{total - min(total, limite or total)} conjuntos por fazer')


# ------------------------------------------------------------------------------------------------------------------ viradas
def _sobre_o_repouso(E, R):
    """Um .anm aditivo (só diferenças) somado à pose de repouso: base @ diferença."""
    from .esqueleto import orto, quat
    n, M = len(R), np.array([fm.matriz_do_osso(o) for o in E.sk.ossos])
    P = np.array([np.linalg.inv(M[E.pai[i]]) @ M[i] if E.pai[i] >= 0 else M[i] for i in range(len(E))])
    q0 = np.tile(quat(orto(P[:, :3, :3])), (n, 1, 1))
    return E.fk(np.tile(P[:, :3, 3], (n, 1, 1)), _qmul(q0, np.where(np.linalg.norm(R, axis=-1, keepdims=True) < 1e-6, [0, 0, 0, 1.], R)), np.ones((n, len(E), 3)))


def _perfil_da_virada(E, W, W0, cad):
    """Quanto cada parte gira, tomba e desce em relação ao que seria sem a curva, quadro a quadro."""
    from .esqueleto import orto
    from .anatomia import partes
    D = orto(W[..., :3, :3] @ np.swapaxes(W0[..., :3, :3], -1, -2))
    yaw = lambda i: np.degrees(np.unwrap(np.arctan2(D[:, i, 1, 0] - D[:, i, 0, 1], D[:, i, 0, 0] + D[:, i, 1, 1])))
    lado = lambda i: np.degrees(np.arctan2(D[:, i, 0, 2], D[:, i, 2, 2]))       # + = topo vai para +X (esquerda dele)
    frente = lambda i: np.degrees(np.arctan2(-D[:, i, 1, 2], D[:, i, 2, 2]))    # + = topo vai para a frente
    p = {k: i for k, i in partes(E).items() if i is not None}
    um = lambda f, i: [round(float(y), 1) for y in f(i)]
    return dict(yaw={k: um(yaw, i) for k, i in p.items()}, lado={k: um(lado, i) for k, i in p.items() if k in ('quadril', 'peito', 'cabeca')},
                frente={k: um(frente, i) for k, i in p.items() if k in ('quadril', 'peito', 'cabeca')},
                desce=[round(float(y), 2) for y in (W[:, p['quadril'], 2, 3] - (W0 + 0 * W)[:, p['quadril'], 2, 3]) / max(np.ptp(E.bind[list(p.values()), 2, 3]), .3) * 100] if 'quadril' in p else [],
                cadeias={E.nomes[c[0]]: [um(yaw, c[0]), um(yaw, c[len(c) // 2]), um(yaw, c[-1])] for c, _ in cad})


def _resumo_da_virada(x):
    """Uma curva -> {medida: valor}, no mesmo sinal para esquerda e direita. Só curvas em que alguma coisa reage."""
    s, ms = np.sign(x['valor']), 1000 / x['fps']
    pico = lambda v: float(max(np.array(v) * s, key=abs))
    d = {}
    for k in ('quadril', 'peito', 'cabeca', 'peE'):
        if k in x['yaw']:
            d[f'{k}: atraso (°)'] = pico(x['yaw'][k])
    if 'peito' in x['lado']:
        d['peito: tombo (°)'] = abs(pico(x['lado']['peito']))
    c = [v for v in x['cadeias'].values() if np.abs(np.array(v)).max() > 3]
    if c:
        for j, k in enumerate(('raiz', 'meio', 'ponta')):
            d[f'apêndice, {k}: atraso (°)'] = float(np.median([pico(v[j]) for v in c]))
    viva = np.abs(np.array([*x['yaw'].values(), *(w for v in c for w in v)])).max(0)
    if viva.max() < 3:
        return {}
    d['pico (ms)'], d['some em (ms)'], d['duração (ms)'] = float(viva.argmax() * ms), float((np.nonzero(viva > .1 * viva.max())[0].max() + 1) * ms), (x['n'] - 1) * ms
    return d


def comparar_viradas(nome_, antes=None):
    """A nossa curva de 90° (e a razão 180/90) contra a Riot. Zero não entra: 24 de 33 campeões nem mexem bacia ou peito; a faixa é de quem mexe."""
    from . import virada
    from .esqueleto import Esqueleto
    from .projeto import Projeto
    P = Projeto(nome_)
    cat, fonte = _catalogo(P)
    L = json.loads((PASTA / 'viradas.json').read_text())
    regua = _da_regua(_origem_comum((x.get('versao'), x.get('patch')) for x in L), 'viradas.json', cat)
    print('\n'.join((fonte, regua['linha'])) + '\n')
    L = [x for x in L if 60 <= abs(x['valor']) <= 120]
    ref = collections.defaultdict(lambda: collections.defaultdict(list))
    for x in L:
        for k, v in _resumo_da_virada(x).items():
            if abs(v) > 2 or '(ms)' in k:
                ref[k][x['ch']].append(v)
    E = Esqueleto(P.novo(P.rel('principal', 'skl')))
    velhas = set(Esqueleto(P.orig(P.rel('principal', 'skl'))).nomes)
    cad = [c for c in correntes(E, 20) if E.nomes[c[0][0]] not in velhas and E.nomes[c[0][0]].startswith('Tent')]
    nos = {}
    for v in (-180, -90, 90, 180):
        f = P.novo(virada.arquivo(v))
        if f.exists():
            _, R, _, fps, _ = fm.ler_anm(f, E.sk)
            nos[v] = _resumo_da_virada(dict(valor=v, n=len(R), fps=fps, **_perfil_da_virada(E, _sobre_o_repouso(E, R), E.bind[None], cad)))
    print(f'| Virada de 90° | Riot: campeões que mexem | p10 – mediana – p90 | nosso (−90 / +90) | 180° ÷ 90° | avaliação |\n|---|---|---|---|---|---|')
    for k, c in ref.items():
        v = [float(np.median(x)) for x in c.values()]
        p = np.percentile(v, (10, 50, 90))
        a, b, d = nos[-90].get(k, 0), nos[90].get(k, 0), nos[180].get(k, 0)
        print(f'| {k} | {len(v)} | {p[0]:.0f} – {p[1]:.0f} – {p[2]:.0f} | {a:.0f} / {b:.0f} | {f"{d / b:.2f}" if abs(b) > 2 else "—"} | {regua["diz"]("dentro" if len(v) < 4 or p[0] <= (a + b) / 2 <= p[2] else "não mexe" if abs(a) + abs(b) < 4 else "fora")} |')
    mostrar_angulos(nos)
    return _saiu(cat, regua)


ANGULOS = (15, 30, 45, 60, 90, 135, 180)


def _por_angulo(clipes):
    """{valor: medidas} -> {ângulo: medidas}: o motor mistura os dois clipes vizinhos, em linha reta, e o de 0° não mexe. Ângulo além do último clipe fica de fora."""
    r = {}
    for a in ANGULOS:
        L = []
        for lado in (-1, 1):
            c = {0: {}, **{abs(v): m for v, m in clipes.items() if v * lado > 0}}
            v = sorted(c)
            if len(v) > 1 and a <= v[-1]:
                i = max(1, int(np.searchsorted(v, a)))
                p = (a - v[i - 1]) / (v[i] - v[i - 1])
                L.append({k: (1 - p) * c[v[i - 1]].get(k, 0) + p * c[v[i]].get(k, 0) for k in {*c[v[i]], *c[v[i - 1]]} if '(°)' in k})
        r[a] = {k: float(np.mean([x[k] for x in L if k in x])) for k in {k for x in L for k in x}}
    return r


def mostrar_angulos(nossos):
    """Cada ângulo de curva: mediana dos campeões da Riot que reagem naquela parte / a nossa curva. ESTIMADO: a mistura linear entre clipes é hipótese sobre o motor."""
    T = collections.defaultdict(dict)
    for x in json.loads((PASTA / 'viradas.json').read_text()):
        if m := _resumo_da_virada(x):
            T[x['ch'], x['clipe']][x['valor']] = m
    riot = [_por_angulo(c) for c in T.values()]
    nos = _por_angulo(nossos)
    print('\n| Curva | ' + ' | '.join(f'{a}°' for a in ANGULOS) + ' |\n|---' * 1 + '|---' * len(ANGULOS) + '|')
    for k in ('peito: atraso (°)', 'peito: tombo (°)', 'apêndice, raiz: atraso (°)', 'apêndice, ponta: atraso (°)'):
        quem = [r for r in riot if max(abs(m.get(k, 0)) for m in r.values()) > 2]
        cel = []
        for a in ANGULOS:
            v = [r[a][k] for r in quem if k in r[a]]
            cel.append(f'{np.median(v):.0f} ({len(v)}) / {nos[a].get(k, 0):.0f}' if v else f'— / {nos[a].get(k, 0):.0f}')
        print(f'| {k} | ' + ' | '.join(cel) + ' |')


def _virada(ch):
    """Os clipes que o motor escolhe pelo ângulo da curva, de um campeão: quanto cada parte gira CONTRA a curva, quadro a quadro.
    Aditivo (mBlendMode 2): o .anm é a diferença. Senão: diferença para o clipe do ângulo mais perto de zero ou, sem ele, para o último quadro."""
    import tempfile
    from pathlib import Path
    from .esqueleto import Esqueleto, orto
    from .anatomia import partes
    s = json.loads((PASTA / 'sistema.json').read_text())['viradas'][ch]
    w = fm.Wad(campeoes()[ch])
    b = fm.Bin(w.ler(f'data/characters/{ch}/skins/skin0.bin'))
    esq = next(fm.valor(f, 'skeleton') for e in b.entradas for f in fm.percorrer(e) if f.hash == fm.H('skinMeshProperties'))
    r = []
    with tempfile.TemporaryDirectory(prefix='estudo_') as d:
        a = Path(d) / 'a'
        a.write_bytes(w.ler(esq if isinstance(esq, int) else esq.lower()))
        E = Esqueleto(a)
        cad = correntes(E)
        idle = None
        for x in s:
            if not x['pares'] or any(f is None for _, f in x['pares']) or not re.search('^Turn|^IsTurn', x['motor']):
                continue
            L = {}
            for v, f in x['pares']:
                try:
                    a.write_bytes(w.ler(f if isinstance(f, int) else f.lower()))
                    T, R, S, fps, tem = fm.ler_anm(a, E.sk)
                except (KeyError, ValueError):
                    continue
                L[v] = (T, R, S, fps, tem)
            soma = x['modo'] == 2
            zero = min(L, key=abs) if L else None
            for v, (T, R, S, fps, tem) in L.items():
                if abs(v) < 12 or len(T) < 4:
                    continue
                n = len(T)
                if soma:                                             # base @ diferença, sobre o repouso
                    W = _sobre_o_repouso(E, R)
                    W0 = E.bind[None]
                else:
                    W = E.fk(T, R, S)
                    if zero is not None and abs(zero) < 12 and zero != v:
                        z = L[zero]
                        i = np.minimum(np.arange(n), len(z[0]) - 1)
                        W0 = E.fk(*(k[i] for k in z[:3]))
                    else:
                        W0 = W[-1:]
                r.append(dict(ch=ch, clipe=x['clipe'], modo=x['modo'], valor=v, n=n, fps=round(fps, 1), **_perfil_da_virada(E, W, W0, cad)))
    return r


def viradas():
    r = []
    sis = json.loads((PASTA / 'sistema.json').read_text())             # diz quais clipes medir: também é fonte
    for ch in sis['viradas']:
        patch = _patch_do_cliente()
        try:
            L = _virada(ch)
            origem = _origem_comum([(sis.get('versao'), sis.get('patch')), (VERSAO, _patch_se_igual(patch))])
            r += [dict(x, versao=VERSAO, patch=origem['patch']) for x in L]
        except (KeyError, StopIteration, ValueError, TypeError, IndexError) as e:
            print('!', ch, type(e).__name__, str(e)[:80])
    (PASTA / 'viradas.json').write_text(json.dumps(r))
    return r


def mostrar_viradas():
    r = viradas()
    print(len(r), 'curvas de', len({x['ch'] for x in r}), 'campeões')
    for x in r:
        print(f"{x['ch']:12s}{x['clipe'][:12]:13s}modo {x['modo']} valor {x['valor']:6.0f} n {x['n']:3d} fps {x['fps']:.0f}")
        q = np.linspace(0, x['n'] - 1, 9).astype(int)
        for k in ('quadril', 'peito', 'cabeca', 'peE'):
            if k in x['yaw']:
                print(f"     giro {k:8s}", [round(x['yaw'][k][i]) for i in q])
        for k in ('quadril', 'peito'):
            if k in x['lado']:
                print(f"     lado {k:8s}", [round(x['lado'][k][i]) for i in q], ' frente', [round(x['frente'][k][i]) for i in q])
        for k, (a, b, c) in list(x['cadeias'].items())[:3]:
            print(f"     {k[:14]:14s} raiz", [round(a[i]) for i in q], ' ponta', [round(c[i]) for i in q])


# ------------------------------------------------------------------------------------------------------------------ o nosso contra os padrões
def _medir_um(raiz, nome_, rel, clipe, so_nossas):
    from .esqueleto import Esqueleto
    from .projeto import Projeto
    P = Projeto(nome_)
    f = P.novo if so_nossas else P.orig
    E = Esqueleto(f(P.rel('principal', 'skl')))
    cad = correntes(E, 20)
    if so_nossas:
        velhas = set(Esqueleto(P.orig(P.rel('principal', 'skl'))).nomes)
        cad = [c for c in cad if E.nomes[c[0][0]] not in velhas]
    T, R, S, fps, _ = fm.ler_anm(f(rel), E.sk)
    motivos = []
    x = cinematica(E, E.fk(T, R, S), fps, cad, motivos=motivos) if 8 <= len(T) <= 400 else None
    if x:
        x[0]['cat'] = categoria(clipe)
    return clipe, x and x[0], [[E.nomes[c[0]], len(c), tipo_apendice(E.nomes[c[0]]), E.nomes[b]] for c, b in cad], motivos


def medir_projeto(P, original=False, so=()):
    """Mede os clipes do projeto do mesmo jeito que os da Riot. Só as cadeias que são nossas (as do modelo antigo ficam escondidas)."""
    from .projeto import paralelo
    r = dict(conjunto=P.nome, clipes={}, nao_medidos={}, tentado=VERSAO)
    aditivos = set()
    if 'bin_anim' in P.cfg['modelo']['principal']:
        caminho = P.rel('principal', 'bin_anim')
        for entrada in fm.ler_bin(P.orig(caminho) if original else P.novo(caminho)).entradas:
            clipes = dict(fm.valor(entrada, 'mClipDataMap', []) or [])
            aditivos.update(_arquivos_aditivos(clipes, entrada))
    tarefas = []
    for c, rel in P.anims('principal').items():
        if so and c not in so:
            continue
        if fm.hash_caminho(rel.lower()) in aditivos:
            r['nao_medidos'][c] = 'trilha aditiva sem pose base'
        else:
            tarefas.append((_medir_um, None, str(P.pasta), rel, c, not original))      # pela pasta: o nome acharia outro projeto em skins/
    for c, x, cad, motivos in paralelo(tarefas, 3):
        r['cadeias'] = cad
        if motivos:
            r['nao_medidos'][c] = motivos[0]
        if x:
            r['clipes'][c] = x
    return r


# ------------------------------------------------------------------------------------------------------------------ padrões
PADROES = Path(__file__).with_name('padroes.json')                # só estatística: nenhum dado da Riot
# medida -> (propriedade da tabela, unidade). Tudo sem escala: % da altura da pessoa, graus, segundos
MEDIDAS = {
    'corpo': ('Deslocamento', '% alt/s, relativo ao quadril'), 'mao vel95': ('Velocidade linear', '% alt/s, p95'), 'peito giro95': ('Velocidade angular', '°/s, p95'), 'mao giro95': ('Velocidade angular (mão)', '°/s, p95'),
    'peito acel95': ('Aceleração angular', '°/s², p95'), 'liso': ('Jerk (LDLJ)', 'log, 0 = liso'), 'tranco': ('Jerk do quadril', '% alt/s³ ÷1000'), 'quebra': ('Continuidade (arco)', '° por quadro'),
    'peito giro amp': ('Amplitude: giro do ombro', '°'), 'peito lado amp': ('Amplitude: tombo lateral', '°'), 'peito frente amp': ('Amplitude: flexão do tronco', '°'), 'inclinado': ('Postura: tronco à frente', '°'),
    'cabeca giro amp': ('Amplitude: giro da cabeça', '°'), 'mao amp': ('Amplitude da mão', '% alt'), 'pe amp': ('Amplitude do pé', '% alt'), 'quadril sobe': ('Sobe e desce do quadril', '% alt'), 'passos': ('Frequência', 'passos/s'),
    'ms peito>mao': ('Defasagem peito → mão', 'ms'), 'ms quadril>peito': ('Defasagem quadril → peito', 'ms'), 'juntos': ('Sobreposição (1 = tudo junto)', 'corr.'), 'contra': ('Ombro contra bacia', 'corr.'), 'simetria': ('Simetria da passada', 'corr.'),
    'contraste': ('Distribuição (Gini)', '0–1'), 'estalo': ('Distribuição (pico ÷ média)', 'razão'), 'pe': ('Pé de apoio escorrega', '% alt/quadro'),
    'recuo': ('Antecipação (recuo da mão)', '% alt'), 'pico ms': ('Hora do golpe', 'ms'), 'passa': ('Follow through (passa do ponto)', '% alt'), 'solta ms': ('Follow through (duração)', 'ms'),
    'ap ponta/base': ('Apêndice: ponta ÷ base', 'razão'), 'ap atraso': ('Apêndice: atraso por gomo', 'ms'), 'ap segue': ('Apêndice: responde ao corpo', 'corr.'), 'ap leva': ('Apêndice: raiz segue o peito', 'corr.'), 'ap forma': ('Apêndice: muda de forma', '% compr.'),
    'ap ponta varia': ('Apêndice: dobra da ponta', '°'), 'ap persiste': ('Apêndice: inércia após parar', 'ms'), 'ap propria': ('Apêndice: movimento próprio', 'fração'), 'ap entre': ('Apêndices em uníssono', 'corr.')}
GOLPES_ = ('ataque', 'critico', 'magia')
SO_CICLO = ('corre', 'corre_rapido', 'anda', 'parado')
LONGO = lambda c: c['gomos'] >= 4 and c['comp'] > .35 and c.get('forma', 0) > 0


def tracos(x, tipos=None):
    """Um clipe medido -> {medida: valor}. tipos: {nome da cadeia: tipo}; sem ele, todas as cadeias longas contam."""
    d = {}
    if 'partes' in x:
        p, e = x['partes'], x['eixos']
        d.update({k: x.get(k) for k in ('corpo', 'liso', 'tranco', 'quebra', 'contraste', 'estalo', 'juntos', 'contra')}, pe=x.get('pé'))
        m = [p[k] for k in ('maoE', 'maoD') if k in p]
        if m:
            d['mao vel95'], d['mao giro95'], d['mao amp'] = (max(y[k] for y in m) for k in ('vel95', 'giro95', 'amp'))
        if 'peE' in p:
            d['pe amp'] = np.mean([p[k]['amp'] for k in ('peE', 'peD') if k in p])
        if 'peito' in e:
            d['peito giro95'], d['peito acel95'], d['inclinado'] = p['peito']['giro95'], p['peito']['acel95'], e['peito'][0][0]
            d['peito frente amp'], d['peito lado amp'], d['peito giro amp'] = e['peito'][1]
        if 'cabeca' in e:
            d['cabeca giro amp'] = e['cabeca'][1][2]
        d['quadril sobe'] = x['quadril_sobe']
        v = [x['defasa'][k] for k in ('peito>maoE', 'peito>maoD') if k in x['defasa'] and x['defasa'][k][0] is not None and x['defasa'][k][1] > .4]
        d['ms peito>mao'] = np.mean([y[0] for y in v]) if v else None
        v = x['defasa'].get('quadril>peito')
        d['ms quadril>peito'] = v[0] if v and v[1] > .4 else None
        if x['cat'] in ('corre', 'corre_rapido', 'anda'):
            d['passos'], d['simetria'] = 2 * x.get('voltas', 1) / x['s'], x.get('simetria')
        if x['cat'] in GOLPES_ and 'golpe' in x:
            g = x['golpe']
            d.update({'recuo': g['recuo'], 'pico ms': g['pico_ms'], 'passa': g['passa'], 'solta ms': g['solta_ms']})
    c = [c for c in x['cadeias'] if LONGO(c) and (tipos is None or tipos.get(c['nome']) in ('cauda', 'asa', 'tentaculo', 'cabelo'))]
    c = [q for q in c if q['forma'] > .15 or q['base'] > 2]                                   # presa e imóvel com o corpo imóvel: nada a dizer
    if c:
        f = lambda k: [k(q) for q in c]
        med = lambda v: float(np.median([y for y in v if y is not None])) if any(y is not None for y in v) else None
        d.update({'ap ponta/base': med(f(lambda q: q['ponta'] / max(np.radians(q['base']), .05))), 'ap atraso': med(f(lambda q: q.get('atraso'))), 'ap segue': med(f(lambda q: q['segue'][1])),
                  'ap leva': med(f(lambda q: q['carrega'][0] and q['carrega'][0][2] if q.get('carrega') else None)), 'ap forma': med(f(lambda q: q['forma'])), 'ap ponta varia': med(f(lambda q: q['varia'][4])),
                  'ap persiste': med(f(lambda q: q.get('persiste'))), 'ap propria': med(f(lambda q: q['propria']))})
        if len(c) > 1:
            d['ap entre'] = x.get('entre_cadeias')
    return {k: float(v) for k, v in d.items() if v is not None and np.isfinite(v)}


def percentis(v, w, q=(10, 25, 50, 75, 90)):
    o = np.argsort(v)
    v, c = np.asarray(v, float)[o], np.cumsum(np.asarray(w, float)[o])
    return [float(np.interp(x / 100 * c[-1], c - np.asarray(w)[o] / 2, v)) for x in q]


def dtw(a, b, janela=6):
    """Distância entre duas curvas de energia, deixando o tempo escorregar até `janela` de 32 passos (DTW com faixa de Sakoe-Chiba), por passo."""
    n, m = len(a), len(b)
    D = np.full((n + 1, m + 1), np.inf)
    D[0, 0] = 0
    c = np.abs(np.asarray(a)[:, None] - np.asarray(b)[None])
    for i in range(1, n + 1):
        for j in range(max(1, i - janela), min(m, i + janela) + 1):
            D[i, j] = c[i - 1, j - 1] + min(D[i - 1, j], D[i, j - 1], D[i - 1, j - 1])
    return float(D[n, m] / (n + m) * 2)


def _grupos(Z, w, ks=(2, 3, 4, 5), sorte=0):
    """k-médias pesado; fica com o k de melhor silhueta. -> (rótulos, centros, silhueta)"""
    g, melhor = np.random.default_rng(sorte), None
    A = Z if len(Z) <= 700 else Z[g.choice(len(Z), 700, False)]
    for k in ks:
        fim = None
        for _ in range(6):
            C = Z[g.choice(len(Z), k, False, w / w.sum())]
            for _ in range(40):
                r = ((Z[:, None] - C[None]) ** 2).sum(-1).argmin(1)
                C = np.array([np.average(Z[r == j], 0, w[r == j]) if (r == j).any() else C[j] for j in range(k)])
            e = (w * ((Z - C[r]) ** 2).sum(-1)).sum()
            if fim is None or e < fim[0]:
                fim = e, r, C
        _, r, C = fim
        ra = ((A[:, None] - C[None]) ** 2).sum(-1).argmin(1)
        d = np.linalg.norm(A[:, None] - A[None], axis=-1)
        m = np.array([[d[i, ra == j].mean() if (ra == j).any() else np.inf for j in range(k)] for i in range(len(A))])
        a = m[np.arange(len(A)), ra]
        m[np.arange(len(A)), ra] = np.inf
        s = float(np.mean((m.min(1) - a) / np.maximum(m.min(1), a)))
        if melhor is None or s > melhor[2]:
            melhor = r, C, s
    return melhor


def _avisar_versoes(origem, versoes):
    if any(str(v) != str(VERSAO) for v in versoes):
        resumo = ', '.join(f'{v} ({n})' for v, n in versoes.items())
        warnings.warn(f'{origem}: versões de extração {resumo}, atual {VERSAO}. '
                      'Medidas antigas podem incluir arcos zerados, aditivos ou saltos da raiz.', stacklevel=2)


def _ler_padroes():
    dados = json.loads(PADROES.read_text())
    _avisar_versoes('Padrões', dados.get('versoes_extracao') or {'desconhecida': 1})
    if dados.get('versao') != VERSAO:
        warnings.warn(f"Padrões de versão {dados.get('versao', 'desconhecida')}, atual {VERSAO}.", stacklevel=2)
    return dados


def _da_riot(versoes=None, fontes=None):
    """{categoria: [(conjunto, clipe, traços, energia)]}"""
    r = collections.defaultdict(list)
    if versoes is None:
        versoes = collections.Counter()
    for f in sorted((PASTA / 'medidas').glob('*.json')):
        j = json.loads(f.read_text())
        versoes[str(j.get('tentado', 'desconhecida'))] += 1
        if fontes is not None:
            fontes.append((j.get('tentado'), j.get('patch')))
        t = {c[0]: c[2] for c in j.get('cadeias', [])}
        for k, x in j['clipes'].items():
            if x['cat'] in SO_CICLO and not x['ciclo']:
                continue
            r[x['cat']].append((j['conjunto'], k, tracos(x, t), x.get('energia')))
    _avisar_versoes('Medidas', versoes)
    return r


def padroes():
    """Um retrato estatístico por categoria, gravado em forja/padroes.json. Cada conjunto (campeão ou skin) pesa 1, tenha 1 ou 20 clipes na categoria."""
    from .projeto import paralelo
    versoes, fontes = collections.Counter(), []
    tudo = _da_riot(versoes, fontes)
    saida = {}
    for cat, r, linha in paralelo([(_padrao, cat, l) for cat, l in sorted(tudo.items(), key=lambda x: -len(x[1])) if len(l) >= 60 and cat != 'outro'], 3):
        saida[cat] = r
        print(linha)
    sis = json.loads((PASTA / 'sistema.json').read_text())
    origem = _origem_comum([*fontes, (sis.get('versao'), sis.get('patch'))])
    PADROES.write_text(json.dumps(dict(versao=VERSAO, versoes_extracao=versoes, patch=origem['patch'], fontes=origem['fontes'], categorias=saida, misturas=sis['misturas'],
                                       conjuntos=len({c for l in tudo.values() for c, *_ in l}), clipes=sum(map(len, tudo.values()))), ensure_ascii=False))


def _padrao(cat, l):
    conta = collections.Counter(c for c, *_ in l)
    w = np.array([1 / conta[c] for c, *_ in l])
    P = {}
    for m in MEDIDAS:
        i = [j for j, x in enumerate(l) if m in x[2]]
        if len(i) >= 25 and len({l[j][0] for j in i}) >= 12:
            v = np.array([l[j][2][m] for j in i])
            P[m] = dict(n=len(i), conjuntos=len({l[j][0] for j in i}), p=[round(x, 4) for x in percentis(v, w[i])], media=round(float(np.average(v, weights=w[i])), 4),
                        dp=round(float(np.sqrt(np.average((v - np.average(v, weights=w[i])) ** 2, weights=w[i]))), 4))
    # corpo inteiro ao mesmo tempo: só clipes com todas as medidas do corpo; cada medida vira posto normal (as distribuições têm cauda longa)
    ks = [m for m in P if not m.startswith(('ap ', 'ms ')) and P[m]['n'] > .9 * sum('corpo' in x[2] for x in l)]
    i = [j for j, x in enumerate(l) if all(m in x[2] for m in ks)]
    X = np.array([[l[j][2][m] for m in ks] for j in i])
    wi = w[i]
    grade = np.linspace(1, 99, 50)
    Q = np.array([percentis(X[:, k], wi, grade) for k in range(len(ks))])
    U = np.stack([_normal(np.interp(X[:, k], *_cresce(Q[k], grade))) for k in range(len(ks))], 1)
    C = np.cov(U.T, aweights=wi) + np.eye(len(ks)) * .02
    val, vec = np.linalg.eigh(C)
    val, vec = val[::-1], vec[:, ::-1]
    nc = int(np.searchsorted(np.cumsum(val) / val.sum(), .8) + 1)
    Z = (U @ vec[:, :nc]) / np.sqrt(val[:nc])
    r, cen, sil = _grupos(Z, wi)
    raro = np.sqrt((((U @ vec) ** 2) / val).mean(1))                               # distância de Mahalanobis: respeita as correlações
    reps, livres = [], list(range(len(ks)))
    while livres and len(reps) < nc:                                                # menor conjunto: a medida que mais explica o que sobrou das outras
        S = C - (C[:, reps] @ np.linalg.solve(C[np.ix_(reps, reps)], C[reps]) if reps else 0)
        k = max(livres, key=lambda k: (S[:, k] ** 2).sum() / max(S[k, k], 1e-6))
        reps.append(k)
        livres.remove(k)
    S = C - C[:, reps] @ np.linalg.solve(C[np.ix_(reps, reps)], C[reps])
    curvas = [(j, l[j][3]) for j in i if l[j][3]]
    g = np.random.default_rng(1)
    am = [curvas[a] for a in g.choice(len(curvas), min(160, len(curvas)), False, w[[c for c, _ in curvas]] / w[[c for c, _ in curvas]].sum())]
    D = np.array([[dtw(a[1], b[1]) if x < y else 0. for y, b in enumerate(am)] for x, a in enumerate(am)])
    D = D + D.T + np.diag([np.inf] * len(D))
    med = [int(np.where(np.isfinite(D), D, 0).sum(1).argmin())]                       # curvas-tipo: as que cobrem as outras com a menor distância
    while len(med) < 5:
        perto = np.minimum.reduce([np.where(np.isfinite(D[m]), D[m], 0) for m in med])
        med.append(int(np.argmin([np.minimum(perto, np.where(np.isfinite(D[k]), D[k], 0)).sum() for k in range(len(D))])))
    perto = np.minimum.reduce([D[m] for m in med])
    perto = perto[~np.isin(np.arange(len(D)), med)]
    R = np.corrcoef(U.T)
    pares = sorted(((abs(R[a, b]), ks[a], ks[b], round(float(R[a, b]), 2)) for a in range(len(ks)) for b in range(a)), reverse=True)[:12]
    r_ = dict(clipes=len(l), conjuntos=len(conta), medidas=P,
                      conjunto=dict(ks=ks, grade=[[round(float(y), 4) for y in q] for q in Q], val=np.round(val, 4).tolist(), vec=np.round(vec, 4).tolist(), raro=[round(x, 3) for x in percentis(raro, wi)],
                                    componentes_80=nc, minimo=[ks[k] for k in reps], minimo_explica=round(float(1 - np.trace(S) / np.trace(C)), 3)),
                      correlacoes=[[a, b, c] for _, a, b, c in pares],
                      grupos=dict(silhueta=round(sil, 3), tipos=[dict(parte=round(float(wi[r == k].sum() / wi.sum()), 2), centro=[round(float(y), 3) for y in cen[k]],
                                                                     marca={ks[m]: round(float(np.average(U[r == k][:, m], weights=wi[r == k])), 1) for m in np.argsort(-np.abs(np.average(U[r == k], 0, wi[r == k])))[:4]}) for k in range(len(cen))]),
                      curvas=dict(tipos=[am[m][1] for m in med], dtw=[round(float(x), 3) for x in np.percentile(perto, (10, 25, 50, 75, 90))]))
    return cat, r_, (f"{cat:18s}{len(l):6d} clipes {len(conta):4d} conjuntos | {len(ks)} medidas, {nc} eixos explicam 80 % | mínimo ({1 - np.trace(S) / np.trace(C):.0%}): {', '.join(ks[k] for k in reps)} | {len(cen)} tipos (silhueta {sil:.2f})")


def _cresce(x, y):
    """np.interp quer x estritamente crescente"""
    x = np.asarray(x, float)
    return x + np.arange(len(x)) * 1e-9 * max(1., np.abs(x).max()), y


def _normal(p):
    """percentil (0 a 100) -> desvio-padrão da normal (aproximação de Winitzki)"""
    x = np.clip(np.asarray(p, float) / 50 - 1, -.98, .98)
    a, L = .147, np.log(1 - x * x)
    k = 2 / (np.pi * a) + L / 2
    return np.sign(x) * np.sqrt(np.sqrt(k * k - L / a) - k) * np.sqrt(2)


def julgar(x, ref):
    """Um clipe medido contra a categoria. -> {medida: (valor, posto 0-100)}, raro (Mahalanobis ÷ p90 da Riot: até 1 é típico), dtw ÷ p90"""
    t, r = tracos(x), {}
    for m, v in t.items():
        if m in ref['medidas']:
            r[m] = v, float(np.interp(v, *_cresce(ref['medidas'][m]['p'], (10, 25, 50, 75, 90)), left=0 if v < ref['medidas'][m]['p'][0] else 10, right=100))
    c = ref['conjunto']
    raro = None
    if all(m in t for m in c['ks']):
        U = np.array([_normal(np.interp(t[m], *_cresce(q, np.linspace(1, 99, 50)))) for m, q in zip(c['ks'], c['grade'])])
        raro = float(np.sqrt(((U @ np.array(c['vec'])) ** 2 / np.array(c['val'])).mean()) / c['raro'][4])
    d = min(dtw(x['energia'], y) for y in ref['curvas']['tipos']) / ref['curvas']['dtw'][4] if x.get('energia') else None
    return r, raro, d


def _nota(v, p):
    return 'dentro' if p[0] <= v <= p[4] else ('abaixo' if v < p[0] else 'acima')


def _catalogo(P):
    """Quem compara consulta antes: devolve o registro da partida do projeto ou recusa."""
    from .catalogo_comparacao import consultar, exigir, resumo
    r = exigir(consultar(P.pasta))
    return r, resumo(r)


def _arquivos_do_retrato(P, original, clipes):
    """Os arquivos de que as medidas dependem, com o sha256 de cada um."""
    f, cfg = P.orig if original else P.novo, P.modelos()['principal']
    onde = P.anims('principal')
    sha = lambda a: hashlib.sha256(a.read_bytes()).hexdigest() if a.is_file() else None
    r = {k: sha(f(k)) for k in sorted({*(P.rel('principal', x) for x in ('skl', 'bin_anim') if x in cfg), *(onde[c] for c in clipes if c in onde)})}
    return r | {'original:' + P.rel('principal', 'skl'): sha(P.orig(P.rel('principal', 'skl')))}


def _selo(d):
    return hashlib.sha256(json.dumps({k: v for k, v in d.items() if k != 'selo'}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def guardar_retrato(P, nome_='agora', original=False, so=()):
    """Mede e grava `projeto_<nome>.json` com a procedência: de qual pasta, de quais arquivos, do original ou da skin, e em qual registro do catálogo. -> (medidas, caminho)"""
    from .catalogo_comparacao import consultar
    clipes = [c for c in P.anims('principal') if not so or c in so]
    antes = _arquivos_do_retrato(P, original, clipes)
    r = medir_projeto(P, original, so)
    if _arquivos_do_retrato(P, original, clipes) != antes:
        raise SystemExit(f'{P.nome} mudou durante a medição: o retrato não foi gravado. Meça de novo')
    cat = consultar(P.pasta)
    d = json.loads(json.dumps(dict(r, projeto=P.nome, procedencia=dict(pasta=str(P.pasta), original=bool(original), arquivos=antes, catalogo=dict(
        estado=cat['estado'], motivo=cat['motivo'], patch=cat['patch'], assinatura=cat['assinatura'], ids=[x['id'] for x in cat['registros']])))))
    alvo = PASTA / f'projeto_{nome_}.json'
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.write_text(json.dumps(dict(d, selo=_selo(d))))
    return r, alvo


def _retrato(q, P, cat, original=None, falta_vale=False):
    """Um retrato que se provou deste projeto. -> (clipes, linha que o identifica). `original`: exige que seja (ou que não seja) o da Riot.
    `falta_vale`: arquivo ausente não entra na conta e a linha diz isso. Arquivo presente que não se prova sempre recusa."""
    arq = PASTA / f'projeto_{q}.json'
    refaz = ('Rode' if original or q == 'agora' else 'Com aquela versão construída, rode') + f' ./f estudo medir {P.nome}' + (' --original' if original else '') + ('' if q == 'agora' else f' --saida {q}')
    if not arq.exists():
        if falta_vale:
            return {}, f'retrato {q!r}: ausente, coluna vazia'
        raise SystemExit(f'falta o retrato {q!r} do projeto. {refaz}')

    def recusa(porque):
        raise SystemExit(f'COMPARAÇÃO RECUSADA, retrato {q!r} {porque} ({arq}). {refaz}, ou apague o arquivo')
    try:
        d = json.loads(arq.read_text())
        x = d['procedencia']
        pasta, eh_original, arquivos, c, clipes, selo = x['pasta'], x['original'], x['arquivos'], x['catalogo'], d['clipes'], d['selo']
    except (ValueError, KeyError, TypeError):
        recusa('sem procedência: não se sabe de qual projeto nem de quais arquivos veio')
    if selo != _selo(d):
        recusa('alterado depois de medido')
    if pasta != str(P.pasta):
        recusa(f'é de outro projeto, {d["projeto"]} em {pasta}')
    if d.get('tentado') != VERSAO:
        recusa(f'medido com a versão {d.get("tentado")}, a atual é {VERSAO}')
    if original is not None and eh_original != original:
        recusa('é da skin, não do original da Riot' if original else 'é do original da Riot, não da skin')
    if c['estado'] != 'ok':
        recusa(f'medido sem registro no catálogo ({c["motivo"]})')
    if (c['patch'], c['ids']) != (cat['patch'], [y['id'] for y in cat['registros']]):
        recusa(f'medido contra outro registro do catálogo, {", ".join(c["ids"])} no patch {c["patch"]}')
    if c['assinatura'] != cat['assinatura']:
        recusa(f'medido com o registro {str(c["assinatura"])[:16]} do catálogo, o de agora é {cat["assinatura"][:16]}: o banco mudou')
    if sumiu := sorted(set(clipes) - set(P.anims('principal'))):
        recusa(f'tem {len(sumiu)} clipes que o projeto não tem mais, como {sumiu[0]}')
    partida = 'original:' + P.rel('principal', 'skl')
    atuais = _arquivos_do_retrato(P, eh_original, [Path(k).stem for k in arquivos if k.endswith('.anm')])
    if arquivos.get(partida) != atuais[partida]:
        recusa('partiu de outro esqueleto original')
    if (eh_original or q == 'agora') and (mudou := sorted(k for k in arquivos.keys() | atuais.keys() if arquivos.get(k) != atuais.get(k))):      # versão guardada com outro nome não tem mais os arquivos: vale pelo selo
        recusa(f'velho: {len(mudou)} arquivos mudaram desde a medição, como {mudou[0]}')
    return clipes, f'retrato {q!r}: {P.nome}, {"original da Riot" if eh_original else "skin"}, {len(clipes)} clipes, selo {selo[:16]}'


def _da_regua(d, nome_, cat):
    """A régua só avalia se for desta extração e do patch do catálogo. -> dict(estado, motivo, linha, diz), e `diz` marca cada avaliação que ela não sustenta."""
    provada = d.get('versao') == VERSAO and bool(d.get('patch')) and d['patch'] == cat['patch']
    fontes = d.get('fontes') or {}
    de = 'mistura de fontes: ' + '; '.join(f'{k} ({n})' for k, n in fontes.items()) if len(fontes) > 1 else f'extração {d.get("versao") or "desconhecida"}, patch {d.get("patch") or "desconhecido"}'
    linha = f'régua {nome_}: {de}, catálogo no patch {cat["patch"]}'
    motivo = '' if provada else linha + '. INCONCLUSIVO: a faixa orienta, não aprova'
    return dict(estado='ok' if provada else 'inconclusivo', motivo=motivo, linha=motivo or linha, diz=(lambda x: x) if provada else (lambda x: f'inconclusivo ({x})'))


def _saiu(cat, regua):
    """O que uma comparação do estudo devolve a quem a chama por código: a tabela é só impressa."""
    return dict(estado=regua['estado'], motivo=regua['motivo'], catalogo=cat)


def comparar(nome_, antes='antes', depois='agora', clipes=(), md=None):
    """Tabela por categoria: referência (p10–mediana–p90), original da Riot, antes, depois, desvio residual (em faixas p10–p90 fora dela) e avaliação."""
    from .projeto import Projeto
    P = Projeto(nome_, leitura=True)
    cat, fonte = _catalogo(P)
    (D, d_), (A, a_), (Z, z_) = _retrato(depois, P, cat, False), _retrato(antes, P, cat, None, True), _retrato('riot', P, cat, True, True)
    G = _ler_padroes()
    regua = _da_regua(G, 'padroes.json', cat)
    saiu = _saiu(cat, regua)
    linhas, resumo = [], {}
    por = collections.defaultdict(list)
    for k in D:
        c = categoria(k)
        if c in G['categorias'] and (not clipes or any(q == k or k.endswith('_' + q) for q in clipes)):
            por[c].append(k)
    f = lambda v: '—' if v is None else f'{v:.2f}' if abs(v) < 2 else f'{v:.1f}' if abs(v) < 100 else f'{v:.0f}'
    for cat, ks in por.items():
        ref = G['categorias'][cat]
        T = {q: [tracos(x[k]) for k in ks if k in x] for q, x in (('a', A), ('d', D), ('z', Z))}
        med = lambda q, m: (lambda v: float(np.median(v)) if v else None)([t[m] for t in T[q] if m in t])
        linhas += ['', f"### {cat} — {len(ks)} clipes nossos, {ref['clipes']} da Riot ({ref['conjuntos']} conjuntos)", '',
                   '| Métrica | Referência (p10 – mediana – p90) | original da Riot | Antes | Depois | Desvio residual | Avaliação |', '|---|---|---|---|---|---|---|']
        ok = [0, 0, 0]
        for m, (rotulo, un) in MEDIDAS.items():
            if m not in ref['medidas'] or med('d', m) is None:
                continue
            p, d, a = ref['medidas'][m]['p'], med('d', m), med('a', m)
            larg = max(p[4] - p[0], 1e-6)
            fora = lambda v: 0. if v is None else max(p[0] - v, v - p[4], 0) / larg
            if a is not None or not T['a']:                                         # o resumo só compara o que foi medido nas duas versões
                ok[0] += a is not None and fora(a) == 0
                ok[1] += fora(d) == 0
                ok[2] += 1
            n = _nota(d, p)
            linhas.append(f"| {rotulo} ({un}) | {f(p[0])} – {f(p[2])} – {f(p[4])} | {f(None if m.startswith('ap ') else med('z', m))} | {f(a)} | {f(d)} | {fora(d):.2f} | {regua['diz'](n + ('' if a is None or n == 'dentro' and fora(a) == 0 else ' (era ' + _nota(a, p) + ')'))} |")
        j = {q: [julgar(x[k], ref)[1:] for k in ks if k in x] for q, x in (('a', A), ('d', D), ('z', Z))}
        g = lambda q, i: (lambda v: f(float(np.median(v))) if v else '—')([y[i] for y in j[q] if y[i] is not None])
        linhas += [f"| Conjunto das medidas (Mahalanobis ÷ p90) | até 1 | {g('z', 0)} | {g('a', 0)} | {g('d', 0)} | | |", f"| Curva de energia (DTW ÷ p90) | até 1 | {g('z', 1)} | {g('a', 1)} | {g('d', 1)} | | |"]
        resumo[cat] = ok
    topo = [f"| Categoria | {regua['diz']('Medidas dentro da faixa')}: antes | depois | de |", '|---|---|---|---|'] + [f'| {k} | {a} | {b} | {c} |' for k, (a, b, c) in resumo.items()]
    txt = '\n'.join([f'- {x}' for x in (fonte, d_, a_, z_, regua['linha'])] + [''] + topo + linhas)
    if md:
        Path(md).write_text(txt + '\n')
    print(txt)
    return saiu


def fora_da_faixa(nome_, depois='agora', clipes=()):
    """Clipe a clipe, só o que está fora de p10–p90 da categoria: a lista de trabalho."""
    from .projeto import Projeto
    P = Projeto(nome_, leitura=True)
    cat, fonte = _catalogo(P)
    D, d_ = _retrato(depois, P, cat, False)
    G = _ler_padroes()
    regua = _da_regua(G, 'padroes.json', cat)
    print('\n'.join((fonte, d_, regua['linha'])))
    for k, x in D.items():
        c = categoria(k)
        if c not in G['categorias'] or clipes and not any(k.endswith('_' + q) for q in clipes):
            continue
        r, raro, d = julgar(x, G['categorias'][c])
        M = G['categorias'][c]['medidas']
        ruim = [f"{m} {v:.3g} [{M[m]['p'][0]:.3g}..{M[m]['p'][4]:.3g}]" for m, (v, q) in r.items() if _nota(v, M[m]['p']) != 'dentro']
        print(f"{curto(k):28s}{c:17s}{regua['diz'](f'{len(r) - len(ruim):3d}/{len(r)} dentro')}  conjunto {raro or 0:.2f}  curva {d or 0:.2f}  " + '; '.join(ruim))
    return _saiu(cat, regua)


# ------------------------------------------------------------------------------------------------------------------ transições
TROCAS = {'parado → corrida': ('parado', 'corre'), 'corrida → parado': ('corre', 'parado'), 'corrida → rápida': ('corre', 'corre_rapido'), 'rápida → corrida': ('corre_rapido', 'corre'), 'rápida → parado': ('corre_rapido', 'parado'),
          'parado → ataque': ('parado', 'ataque'), 'corrida → ataque': ('corre', 'ataque'), 'ataque → parado': ('ataque', 'parado'), 'ataque → corrida': ('ataque', 'corre'), 'ataque → ataque': ('ataque', 'ataque'),
          'parado → magia': ('parado', 'magia'), 'corrida → magia': ('corre', 'magia'), 'magia → parado': ('magia', 'parado'), 'magia → corrida': ('magia', 'corre'), 'magia → ataque': ('magia', 'ataque')}
JUNTAS = ('RootUpper', 'Pelvis', 'Spine1', 'Spine2', 'Spine3', 'Neck', 'Head', 'L_Shoulder', 'R_Shoulder', 'L_Elbow', 'R_Elbow', 'L_Hip', 'R_Hip', 'L_KneeLower', 'R_KneeLower', 'L_Knee', 'R_Knee')


def _trocas(E, clipes, tabela, abre, por_troca=12, soltas_=()):
    """Cada troca do grafo que interessa: quanto a pose tem de andar e em quanto tempo. abre(caminho do anm) -> (R, fps) ou None.
    -> [(troca, 'mistura' ou 'clipe', ms, graus de salto, graus por quadro, ms do clipe de passagem, graus dos apêndices)]"""
    J = [i for i, n in enumerate(E.nomes) if n in JUNTAS]
    cat, conta, r, guarda = {}, collections.Counter(), [], {}

    def pega(h):
        if h not in guarda:
            f = folhas(clipes, h)
            guarda[h] = abre(arquivo_do(f[0])) if f else None
        return guarda[h]

    def salto(a, b, quadros, onde):
        """graus médios entre a pose de onde sai (vários quadros possíveis) e o começo do destino"""
        g = [entre(a[0][min(q, len(a[0]) - 1)][onde], b[0][0][onde]).mean() for q in quadros]
        return float(np.mean(g))
    inverso = {v: k for k, v in TROCAS.items()}
    for k, x in tabela:
        a, z = k >> 32, k & 0xffffffff
        if a not in clipes or z not in clipes:
            continue
        par = inverso.get((categoria_do(clipes, a, cat), categoria_do(clipes, z, cat)))
        if par is None or conta[par] >= por_troca:
            continue
        A, Z = pega(a), pega(z)
        if A is None or Z is None or not J:
            continue
        n = len(A[0])
        ciclo = par.split(' →')[0] in ('parado', 'corrida', 'rápida')
        sai = [0, n // 4, n // 2, 3 * n // 4] if ciclo else [n - 1]                 # do ciclo sai em qualquer quadro; a ação acaba no fim
        if x.classe == fm.H('TransitionClipBlendData'):
            q = next((f.dado for f in x.dado if isinstance(f.dado, int) and f.dado in clipes), None)
            M = pega(q) if q else None
            if M is None:
                continue
            s1, s2 = salto(A, M, sai, J), salto(M, Z, [len(M[0]) - 1], J)
            ap = salto(M, Z, [len(M[0]) - 1], list(soltas_)) if len(soltas_) else None
            r.append((par, 'clipe', 0., max(s1, s2), max(s1, s2), len(M[0]) * 1000 / M[1], ap, a, z))
        else:
            ms = float(fm.valor(x, 'mTime', .2) or 0.) * 1000
            g = salto(A, Z, sai, J)
            r.append((par, 'mistura', ms, g, g / max(1., ms * .03), 0., salto(A, Z, sai, list(soltas_)) if len(soltas_) else None, a, z))
        conta[par] += 1
    return r


def _trocas_de(ch):
    import tempfile
    from .esqueleto import Esqueleto
    try:
        w = fm.Wad(campeoes()[ch])
        b = fm.Bin(w.ler(f'data/characters/{ch}/skins/skin0.bin'))
        esq = next(fm.valor(f, 'skeleton') for e in b.entradas for f in fm.percorrer(e) if f.hash == fm.H('skinMeshProperties'))
        clipes, e = grafo_de(w, ch)
        with tempfile.TemporaryDirectory(prefix='estudo_') as d:
            a = Path(d) / 'a'
            a.write_bytes(w.ler(esq if isinstance(esq, int) else esq.lower()))
            E = Esqueleto(a)

            def abre(f):
                try:
                    a.write_bytes(w.ler(f if isinstance(f, int) else f.lower()))
                    _, R, _, fps, _ = fm.ler_anm(a, E.sk)
                    return R, fps
                except (KeyError, ValueError, IndexError):
                    return None
            return ch, [x[:7] for x in _trocas(E, clipes, fm.valor(e, 'mBlendDataTable', []) or [], abre, 6)]
    except (KeyError, StopIteration, ValueError, TypeError, AttributeError, IndexError):
        return ch, []


def transicoes(nome_=None, limite=0):
    """Sem nome: mede as trocas de todos os campeões (retoma). Com nome: põe as do projeto (original e nosso) ao lado."""
    from .projeto import paralelo
    arq = PASTA / 'transicoes.json'
    T = json.loads(arq.read_text()) if arq.exists() else {}
    origens = T.pop('_origens', {})                                 # {campeão: [versão, patch]}. Campeão medido antes disto fica sem
    if nome_ is None:
        falta = [c for c in campeoes() if c not in T]
        patch, novos = _patch_do_cliente(), []
        for c, l in paralelo([(_trocas_de, c) for c in falta[:limite or None]], 3) if falta else ():
            T[c] = l
            novos.append(c)
        patch = _patch_se_igual(patch) if novos else None
        origens.update({c: [VERSAO, patch] for c in novos})
        arq.write_text(json.dumps(dict(T, _origens=origens)))
        return print(len(T), 'campeões;', max(0, len(falta) - (limite or len(falta))), 'por fazer')
    from .esqueleto import Esqueleto
    from .projeto import Projeto
    P = Projeto(nome_)
    cat, fonte = _catalogo(P)
    regua = _da_regua(_origem_comum(origens.get(c, (None, None)) for c in T), 'transicoes.json', cat)
    print('\n'.join((fonte, regua['linha'])) + '\n')
    lados = {}
    for quem, f in (('Riot', P.orig), ('nosso', P.novo)):
        E = Esqueleto(f(P.rel('principal', 'skl')))
        b = fm.ler_bin(f(P.rel('principal', 'bin_anim')))
        e, clipes = next((e, dict(fm.valor(e, 'mClipDataMap'))) for e in b.entradas if fm.valor(e, 'mClipDataMap'))
        onde = {fm.hash_caminho(x.lower()): x for x in P.anims('principal').values()}

        def abre(a):
            x = a if isinstance(a, str) else onde.get(a)
            if x is None or not f(x).exists():
                return None
            _, R, _, fps, _ = fm.ler_anm(f(x), E.sk)
            return R, fps
        lados[quem] = _trocas(E, clipes, fm.valor(e, 'mBlendDataTable', []) or [], abre, 999, [] if quem == 'Riot' else [i for i, n in enumerate(E.nomes) if n.startswith('Tent_')])
    print(f'{"troca":20s}{"Riot: campeões":>15s}{"com clipe":>10s}{"ms do clipe":>12s}{"ms mistura 25/50/75":>21s}{"°/quadro 25/50/75/90":>24s} |{"orig. °/q":>9s}{"nosso: pares":>13s}{"clipe":>6s}{"ms":>9s}{"°/q med":>8s}{"pior":>6s}{"tent °":>8s}')
    piores = []
    for par in TROCAS:
        l = [(c, x) for c, v in T.items() for x in v if x[0] == par]
        n = [x for x in lados['nosso'] if x[0] == par]
        z = [x[4] for x in lados['Riot'] if x[0] == par]
        if not l or not n:
            continue
        pc = lambda v, q: '/'.join(f'{y:.0f}' for y in np.percentile(v, q)) if len(v) else '-'
        g = [x[4] for _, x in l]
        print(f"{par:20s}{len({c for c, _ in l}):15d}{np.mean([x[1] == 'clipe' for _, x in l]):10.0%}{pc([x[5] for _, x in l if x[1] == 'clipe'], (25, 50, 75)):>12s}{pc([x[2] for _, x in l if x[1] != 'clipe'], (25, 50, 75)):>21s}{pc(g, (25, 50, 75, 90)):>24s} |"
              f"{np.median(z) if z else 0:9.0f}{len(n):13d}{np.mean([x[1] == 'clipe' for x in n]):6.0%}{pc([x[2] for x in n if x[1] != 'clipe'], (10, 50)):>9s}{np.median([x[4] for x in n]):8.1f}{max(x[4] for x in n):6.0f}{np.median([x[6] for x in n if x[6] is not None] or [0]):8.0f}")
        lim = np.percentile(g, 75)
        piores += [(x[4] / max(lim, 1), x) for x in n if x[4] > lim]
    print('\n' + regua['diz']('fora do p75 da Riot') + ':')
    for k, x in sorted(piores, key=lambda x: -x[0])[:40]:
        print(f'  {x[0]:18s}{x[1]:8s} {nome(x[7])} → {nome(x[8])}: {x[3]:.0f}° em {x[2]:.0f} ms = {x[4]:.0f} °/quadro ({k:.1f}x o p75 da Riot)')
    return _saiu(cat, regua)


def estudo(a):
    if a.parte == 'sistema':
        return mostrar_sistema()
    if a.parte == 'extrair':
        return extrair(a.alvo, a.limite)
    if a.parte == 'medir':                                       # guarda o retrato do projeto como está agora: serve de "antes"
        from .projeto import Projeto
        P = Projeto(a.alvo[0])
        r, alvo = guardar_retrato(P, a.saida or 'agora', a.original, [P.nome_anim(c) for c in a.alvo[1:]])
        return print(len(r['clipes']), 'clipes medidos ->', alvo)
    if a.parte == 'viradas':
        return comparar_viradas(a.alvo[0]) if a.alvo else mostrar_viradas()
    if a.parte == 'transicoes':
        return transicoes(a.alvo[0] if a.alvo else None, a.limite)
    if a.parte == 'padroes':
        return padroes()
    if a.parte in ('comparar', 'fora'):
        d = a.saida or 'agora'
        return comparar(a.alvo[0], 'antes', d, a.alvo[1:], a.md) if a.parte == 'comparar' else fora_da_faixa(a.alvo[0], d, a.alvo[1:])
    raise SystemExit('parte desconhecida')
