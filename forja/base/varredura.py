"""A régua de `forja/varredura.py`: as mesmas contas, com o mesmo código, nas skins da Riot. Sai em base/dados/varredura.json.

De cada campeão entram a skin base e outra de malha diferente, com os clipes que as duas tocam na frente. O par serve de contraprova: a mesma animação em duas malhas prontas diz
quantas vezes `julgar` acusaria a própria Riot."""
import collections
import json
import random
import sqlite3
from types import SimpleNamespace
import numpy as np
from . import banco
from .. import acervo_movimento as am, contato, formatos as fm, varredura as va
from ..assinaturas import trocar
from ..malha import Malha
from ..projeto import paralelo

CLIPES, FAIXA = 12, (50, 75, 95, 99)


def _abrir(db, slot, escala=None):
    """-> (Superficie, Pele, {anm: linha do banco}, função(clipe, n) -> visibilidade) de uma skin instalada. `escala`: a da skin com que ela vai ser comparada."""
    nome = am._wad_de(db, slot)
    w, motivo = am._abrir(nome)
    if w is None:
        raise OSError(motivo)
    E = am._modelo(nome, slot['skl']).E
    d = w.ler(int(slot['skn'], 16))
    m, L, g = Malha(d, E), am._clipes(db, slot), am._ler_grafo(db, w, slot['grafo'])
    F, M = np.concatenate([np.asarray(f, int).reshape(-1, 3) for f in m.F]), np.repeat(np.arange(len(m.F)), [len(f) for f in m.F])
    sub = np.zeros(len(m.p), int)
    sub[F.ravel()] = np.repeat(M, 3)
    b = np.where(m.w > 0, m.b, 0)
    pele = contato.Pele(SimpleNamespace(E=E, pos=m.p, F=F, M=M, ossos=b, w=m.w, dom=b[np.arange(len(b)), m.w.argmax(1)], nomes=list(m.nomes), d=dict(subs=fm.ler_skn(d)['subs']), original=True,
                                        uv=m.uv, proj=SimpleNamespace(cfg=dict(colisao=dict(pares=[], partes={})))))
    pais, (some, _) = am._dos_pais(L, g), am._escondidas(w, slot)
    vis = lambda x, n: np.stack([am._visivel([k], some, am._eventos(g, pais, x['clipe']), n) for k in m.nomes], 1)
    return w, va.Superficie(E, m.p, F, sub, m.nomes, b, m.w, escala), pele, {x['anm']: x for x in L if x['anm'] and x['legivel'] and int(x['anm'], 16) in w.blocos}, vis


def _campeao(ch):
    """[dict(ch, skin, anm, clipe, comum, medida)] de um campeão, e o que ficou de fora com o motivo."""
    db, sorte = banco.abrir(False), random.Random(ch)
    db.row_factory = sqlite3.Row
    T = [dict(x) for x in db.execute('SELECT * FROM skins WHERE tem_malha=1 AND chroma=0 AND grafo IS NOT NULL AND ch=? ORDER BY skin', (ch,))]
    base = next((x for x in T if x['skin'] == 0), None)
    outras = [x for x in T if base and x['skin'] and x['skn'] != base['skn']]
    r, fora, abertas = [], [], {}
    for s in filter(None, (base, outras and sorte.choice(outras))):
        try:
            abertas[s['skin']] = _abrir(db, s, abertas[0][1].escala if 0 in abertas else None)
        except (*va.FALHAS, sqlite3.Error) as e:
            fora.append(f'{ch}/{s["skin"]}: {type(e).__name__}: {str(e)[:80]}')
    comuns, nomes = set.intersection(*(set(x[3]) for x in abertas.values())) if len(abertas) > 1 else set(), collections.defaultdict(set)
    for s in filter(None, (base, *outras)):
        if s['skin'] in abertas:
            for x in am._clipes(db, s):
                nomes[x['anm']].add(x['clipe'])
    for skin, (w, S, pele, C, vis) in abertas.items():
        for quais in (comuns, set(C) - comuns):
            quais, vistas = sorted(quais), collections.Counter()
            random.Random(ch).shuffle(quais)
            for h in quais:
                cat = va.categoria(nomes[h])
                if vistas[cat] == 2 or vistas.total() == CLIPES:          # no máximo dois de cada categoria: o parado pesa tanto quanto a magia
                    continue
                try:
                    T, R, X, _, tem = fm.ler_anm(w.ler(int(h, 16)), S.E.sk)
                    if S.E.aditivo(T, tem):
                        continue
                    vistas[cat] += 1
                    W = S.E.fk(T, R, X)
                    v = vis(C[h], len(W))
                    r.append(dict(ch=ch, skin=skin, anm=h, clipe=C[h]['clipe'], cat=cat, comum=h in comuns, medida=va.medir(S, W, v) | dict(contato=va._contato(S, pele, W, v))))
                except va.FALHAS as e:
                    fora.append(f'{ch}/{skin} {C[h]["clipe"]}: {type(e).__name__}: {str(e)[:80]}')
    return r, fora


def numeros(m):
    """{nome da régua: valor} de um clipe medido, com os nomes que `varredura.julgar` procura."""
    r = {'ar': m['camera']['ar'][0]} | {f'chao {k}': v['cm'] for k, v in m['chao'].items()} | {f'{k}{" do corpo" * dele}': max((x['cm'] for x in m[k] if x['corpo'] == dele), default=0.) for k in ('emenda', 'solta') for dele in (False, True)}
    for k, seu in m['contato'].items():
        if ' dentro de ' in k:
            r |= {k: max(x[0] for x in seu.values()), f'{k}: pele': max(x[4] for x in seu.values())}
    if m['tem']['apendice']:
        r |= {k: max((x[i] for x in m['atravessa'].values()), default=0) for k, i in (('fura', 0), ('atravessa', 3))}
    for med in ('giro', 'dobra', 'tranco', 'estalo'):
        for j, (v, _) in m[med].items():
            k = f'{med} {j.partition("_")[0]}'
            r[k] = max(r.get(k, 0), v)
    return r


def rodar(processos=4):
    db = banco.abrir(False)
    chs = [x[0] for x in db.execute("SELECT ch FROM campeoes WHERE papel='campeao' ORDER BY ch")]
    patch = dict(db.execute("SELECT chave, valor FROM meta WHERE chave='patch'")).get('patch')
    L, fora = [], []
    for r, f in paralelo([(_campeao, ch) for ch in chs], processos, folego=6):
        L, fora = L + r, fora + f
    return resumir(L, fora, patch)


def resumir(L, fora, patch):
    """Grava a faixa de cada medida por categoria de clipe, e em `todas` a de todos juntos, para a categoria com poucos exemplos."""
    por = collections.defaultdict(lambda: collections.defaultdict(list))
    for x in L:
        if not (x['skin'] and x['comum']):                                # a mesma animação nas duas malhas conta uma vez
            for k, v in numeros(x['medida']).items():
                por[x['cat']][k].append(v)
                por['todas'][k].append(v)
    r = dict(patch=patch, campeoes=len({x['ch'] for x in L}), clipes=len(L), faixa=FAIXA, fora=fora,
             categorias={c: {k: [round(float(z), 1) for z in np.percentile(v, FAIXA)] for k, v in sorted(m.items()) if len(v) >= 20} for c, m in sorted(por.items())})
    trocar(va.REGUA, json.dumps(r, ensure_ascii=False, indent=1))
    va._regua.cache_clear()
    base = {(x['ch'], x['anm']): x for x in L if not x['skin']}
    pares = [(x, base[x['ch'], x['anm']]) for x in L if x['skin'] and x['comum'] and (x['ch'], x['anm']) in base]
    acusa = collections.Counter()
    for x, b in pares:
        A = va.julgar(x['medida'], b['medida'], x['cat'])
        acusa.update({('defeito: ' if z['defeito'] else 'conferir: ') + z['chave'] for z in A} | ({'defeito'} if any(z['defeito'] for z in A) else set()) | ({'conferir'} if any(not z['defeito'] for z in A) else set()))
    r['contraprova'] = dict(pares=len(pares), por_cento={k: round(100 * v / max(1, len(pares)), 1) for k, v in acusa.most_common()})
    trocar(va.REGUA, json.dumps(r, ensure_ascii=False, indent=1))
    print(f'{r["clipes"]} clipes de {r["campeoes"]} campeões, {len(fora)} de fora. Contraprova em {len(pares)} pares: {r["contraprova"]["por_cento"]}')
    return L
