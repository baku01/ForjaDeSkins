"""Catálogo integral do jogo instalado (`./f base catalogar`): personagens, skins, chromas, grafos, clipes, trocas, máscaras, trilhas e cada .anm, com quem é dono e quem reaproveita.

Tudo aqui é EXTRAÍDO dos WADs, sem amostra. Refazer é seguro: cada personagem troca as próprias linhas.
"""
import collections
import hashlib
import json
import re
from functools import lru_cache
from .. import formatos as fm
from .. import estudo as es
from ..projeto import CACHE, hashes, pasta_do_jogo
from . import banco

H, valor, campo = fm.H, fm.valor, fm.campo
CATS = (('virada', 'virada (Turn)'), ('gira_no_lugar', 'gira no lugar'), ('entra_na_corrida', 'começa a correr'), ('sai_da_corrida', 'para de correr'), ('entra_no_passo', 'começa a andar'), ('sai_do_passo', 'para de andar'))
_ANTES = (('gira_no_lugar', r'turn_?in_?place|idle.*turn|turn.*idle|pivot'), ('entra_no_passo', r'(idle|to).*(to|2)_?walk$|walk.*(_in$|_into|_start)'), ('sai_do_passo', r'walk.*(_out|_stop|_end|to_?idle)'),
          ('controle', r'stun|knock|airborne|taunted|fear|charm|sleep|snare|suppress'), ('aparicao', r'loadscreen|intro|pregame|champselect|skin_?select'))


def categoria(n):
    c = n.lower()
    return next((k for k, r in _ANTES if re.search(r, c)), None) or es.categoria(n)


def variacao(n):
    """O que distingue a versão dentro da categoria: 'idle2' -> '2', 'attack1_to_run' -> '1'"""
    m = re.search(r'(?i)(?:idle|run|walk|attack|crit|spell|dance|joke|taunt|laugh|recall|death|channel)[_-]?(\d+[a-z]?)', n)
    return m[1] if m else ''


@lru_cache
def _bins():
    """hash -> (personagem, 'skins'|'animations', n)"""
    t = {}
    with open(hashes(), encoding='utf8') as h:
        for l in h:
            if ' data/characters/' in l:
                m = re.match(r'(\S+) data/characters/([^/]+)/(skins|animations)/skin(\d+)\.bin$', l.lower())
                if m:
                    t[int(m[1], 16)] = (m[2], m[3], int(m[4]))
    return t


@lru_cache
def _skins_do_cliente():
    """id -> dict(nome, raridade, chroma, pai, linha) do cliente instalado."""
    p, r = pasta_do_jogo().parent / 'Plugins/rcp-be-lol-game-data', {}
    for w in sorted(p.glob('default-assets*.wad')):
        try:
            j = json.loads(fm.Wad(w).ler('plugins/rcp-be-lol-game-data/global/default/v1/skins.json'))
        except KeyError:
            continue
        for x in j.values() if isinstance(j, dict) else j:
            linha = ','.join(str(y.get('id')) for y in x.get('skinLines') or [])
            r[x['id']] = dict(nome=x['name'], raridade=x.get('rarity'), chroma=0, pai=None, linha=linha)
            for c in x.get('chromas') or []:
                r[c['id']] = dict(nome=c.get('name'), raridade=x.get('rarity'), chroma=1, pai=x['id'], linha=linha)
            for c in (x.get('questSkinInfo') or {}).get('tiers') or []:
                r.setdefault(c['id'], dict(nome=c.get('name'), raridade=x.get('rarity'), chroma=0, pai=x['id'] if c['id'] != x['id'] else None, linha=linha))
        break
    return r


def _h(x):
    return x if isinstance(x, int) or x is None else fm.hash_caminho(x.lower())


def _papel(ch, dono):
    if ch == dono and ch != 'tftchampion':                                       # o boneco do TFT tem WAD próprio, mas não é campeão
        return 'campeao'
    if ch.startswith('jade_'):
        return 'modo_jade'
    return 'forma_ou_invocacao'


def linha_clipe(G, h, c, clipes, mec):
    """Um clipe do grafo -> (linha da tabela `clipes`, hash do .anm). `mec` conta as classes de mecanismo que aparecem."""
    nome = es.nome
    f = es.arquivo_do(c)
    a = _h(f)
    q = es.nomes_anm().get(a) if a else None
    cn = nome(h)
    k_ = categoria(cn) if not re.fullmatch('[0-9a-f]{8}', cn) else 'outro'
    if k_ == 'outro':
        fl = es.folhas(clipes, h)[:1]
        q2 = es.nomes_anm().get(_h(es.arquivo_do(fl[0]))) if fl else None
        k_ = categoria(q2[2]) if q2 else k_
    u = campo(c, 'Updater')
    filhos = []
    for z in fm.percorrer(c):
        if z.classe:
            mec[nome(z.classe)] += 1
        if z.hash in (H('mClipName'), H('mTrueConditionClipName'), H('mFalseConditionClipName')) and isinstance(z.dado, int):
            filhos.append(z.dado)
    filhos += [x for x in valor(c, 'mClipNameList', []) or [] if isinstance(x, int)]
    pares = [[round(float(valor(x, 'mValue', 0.) or 0.), 3), nome(valor(x, 'mClipName', 0))] for q3 in ('mParametricPairDataList', 'mConditionFloatPairDataList') for x in valor(c, q3, []) or []]
    pares += [[v, nome(x)] for v, x in ((0., valor(c, 'mFalseConditionClipName')), (1., valor(c, 'mTrueConditionClipName'))) if x]      # sim/não: zero = condição falsa, o caso comum
    l = dict(grafo=G, clipe=cn, tipo=nome(c.classe).replace('ClipData', ''), categoria=k_, variacao=variacao(cn if not re.fullmatch('[0-9a-f]{8}', cn) else (q[2] if q else '')), anm=f'{a:016x}' if a else None,
                            trilha=nome(valor(c, 'mTrackDataName')) if valor(c, 'mTrackDataName') else None, mascara=nome(valor(c, 'mMaskDataName')) if valor(c, 'mMaskDataName') else None,
                            fase=nome(valor(c, 'mSyncGroupDataName')) if valor(c, 'mSyncGroupDataName') else None, motor=nome(u.classe) if u is not None else None, no_meio=int(bool(valor(c, 'mChangeAnimationMidPlay'))), sincroniza=int(bool(valor(c, 'SyncFrameOnChangeAnim'))),
                            tique=valor(c, 'mTickDuration'), marcas=valor(c, 'mFlags'), filhos=json.dumps([nome(x) for x in filhos]) if filhos else None, pares=json.dumps(pares) if pares else None, eventos=len(valor(c, 'mEventDataMap', []) or []))
    return l, a


def linha_mistura(G, k, x):
    """Sem o campo vale o padrão do motor, 0,2 s; zero escrito é corte seco."""
    nome = es.nome
    passa = nome(x.classe) == 'TransitionClipBlendData'
    c = valor(x, 'mClipName')
    return dict(grafo=G, de=nome(k >> 32), para=nome(k & 0xffffffff), ms=None if passa else round(float(valor(x, 'mTime', .2) or 0) * 1000, 1), passagem=nome(c) if c else None)


def _um(wad, caminho):
    """Tudo de um WAD -> dict de tabelas"""
    w = fm.Wad(caminho)
    T = collections.defaultdict(list)
    nome = es.nome
    anm, vistos = {}, {}
    por = collections.defaultdict(lambda: collections.defaultdict(list))
    for k in w.blocos:
        if k in _bins():
            c, t, n = _bins()[k]
            por[c][t].append((n, k))
    for ch, tt in sorted(por.items(), key=lambda x: x[0] != wad):
        rec, etiquetas = {}, None
        try:
            for e in fm.Bin(w.ler(f'data/characters/{ch}/{ch}.bin')).entradas:
                if nome(e.classe) == 'CharacterRecord' or valor(e, 'mCharacterName'):
                    v = lambda q: (lambda x: valor(x, 'baseValue') if isinstance(x, fm.nu.Campo) else x)(valor(e, q)) if not isinstance(campo(e, q) and campo(e, q).dado, list) else valor(campo(e, q), 'baseValue')
                    td = campo(e, 'CharacterToolData')
                    g = (lambda q: valor(td, q)) if td is not None else (lambda q: None)
                    rec = dict(velocidade=v('baseMoveSpeedModifiable'), alcance=v('attackRangeModifiable'), vel_ataque=v('attackSpeedModifiable'), raio=v('pathfindingCollisionRadius'), altura_selecao=v('selectionHeight'), subclasse=g('roles'),
                               classe=g('searchTags'), classe2=g('searchTagsSecondary'), estilo=g('classification'), campeao_id=g('championId'), dificuldade=g('difficultyRank'))
        except (KeyError, ValueError):
            pass
        grafos = {}
        for n, k in sorted(tt['animations']):
            try:
                b = fm.Bin(w.ler(k))
            except ValueError as x:
                T['falhas'].append(dict(onde=f'{ch}/animations/skin{n}', erro=str(x)[:100]))
                continue
            for e in b.entradas:
                if nome(e.classe) == 'AnimationGraphData' or valor(e, 'mClipDataMap'):
                    grafos[e.hash] = (n, e)
        base = next((dict(valor(e, 'mBlendDataTable', []) or []) for n, e in grafos.values() if n == 0), {})
        chave = lambda x: (nome(x.classe), valor(x, 'mTime', .2), valor(x, 'mClipName'))                     # sem o campo vale o padrão do motor, 0,2 s; zero escrito é corte seco
        base = {k: chave(x) for k, x in base.items()}
        usa = {}
        for gh, (n, e) in grafos.items():
            G, clipes, cat = f'{ch}/{n}', dict(valor(e, 'mClipDataMap', []) or []), {}
            alvos, mec = set(), collections.Counter()
            for h, c in clipes.items():
                l, a = linha_clipe(G, h, c, clipes, mec)
                T['clipes'].append(l)
                if a:
                    alvos.add(a)
                    usa.setdefault(a, (ch, n))
            mist = valor(e, 'mBlendDataTable', []) or []
            nt = 0
            for k, x in mist:
                z = chave(x)
                nt += z[0] == 'TransitionClipBlendData'
                if n and base.get(k) == z:                               # igual à da base: só conta
                    continue
                T['misturas'].append(linha_mistura(G, k, x))
            for h, x in valor(e, 'mTrackDataMap', []) or []:
                T['trilhas'].append(dict(grafo=G, trilha=nome(h), prioridade=valor(x, 'mPriority', 0), modo=valor(x, 'mBlendMode', 0), peso=valor(x, 'mBlendWeight', 1.)))
            for h, x in valor(e, 'mMaskDataMap', []) or []:
                p = [round(float(y), 4) for y in valor(x, 'mWeightList', []) or []]
                T['mascaras'].append(dict(grafo=G, mascara=nome(h), pesos=json.dumps(p), ossos=len(p), ativos=sum(y > 0 for y in p), parciais=sum(0 < y < 1 for y in p)))
            for h, x in valor(e, 'mSyncGroupDataMap', []) or []:
                T['fases'].append(dict(grafo=G, fase=nome(h), tipo=valor(x, 'mType', 0)))
            for k, v in mec.items():
                T['mecanismos'].append(dict(grafo=G, classe=k, n=v))
            T['grafos'].append(dict(grafo=G, ch=ch, n=n, clipes=len(clipes), definicoes=len(mist), passagens=nt, cascata=valor(e, 'mCascadeBlendValue'), anms=len(alvos), hash=f'{gh:08x}'))
            grafos[gh] = (n, alvos)
        do_base = next((a for n, a in grafos.values() if n == 0), set())
        for n, k in sorted(tt['skins']):
            try:
                b = fm.Bin(w.ler(k))
            except ValueError as x:
                T['falhas'].append(dict(onde=f'{ch}/skins/skin{n}', erro=str(x)[:100]))
                continue
            e = next((e for e in b.entradas if nome(e.classe) == 'SkinCharacterDataProperties'), None)
            if e is None:
                continue
            m, a = campo(e, 'skinMeshProperties'), campo(e, 'SkinAnimationProperties')
            gh = valor(a, 'animationGraphData') if a is not None else None
            g = grafos.get(gh)
            tags = valor(e, 'metaDataTags') or ''
            etiquetas = etiquetas or tags
            i = valor(e, 'championSkinId')
            s = _skins_do_cliente().get(i, {}) if ch == wad else {}
            mods = collections.Counter(nome(x.classe) for x in valor(m, 'rigPoseModifierData', []) or []) if m is not None else {}
            skl, skn = (_h(valor(m, q)) if m is not None else None for q in ('skeleton', 'simpleSkin'))
            T['skins'].append(dict(ch=ch, skin=n, id=i, nome=s.get('nome'), raridade=s.get('raridade'), chroma=int(bool(s.get('chroma')) or valor(e, 'skinParent') not in (None, -1, 0) and bool(s.get('chroma', 1)) and valor(e, 'skinParent') != n), pai=valor(e, 'skinParent'), linha=s.get('linha'), etiquetas=tags,
                                   grafo=f'{ch}/{g[0]}' if g else None, skl=f'{skl:016x}' if skl else None, skn=f'{skn:016x}' if skn else None, escala=valor(m, 'skinScale', 1.) if m is not None else None, tem_malha=int(skn in w.blocos), classificacao=valor(e, 'skinClassification'),
                                   modificadores=json.dumps(mods) if mods else None, anms=len(g[1]) if g else 0, anm_da_base=len(g[1] & do_base) if g and n else 0, anm_novos=len(g[1] - do_base) if g and n else 0))
        T['campeoes'].append(dict(ch=ch, wad=wad, jogavel=int(ch == wad and ch != 'tftchampion'), papel=_papel(ch, wad), etiquetas=etiquetas, **rec))
        for a, (c, n) in usa.items():
            q = es.nomes_anm().get(a)
            b_ = w.blocos.get(a)
            T['anms'].append(dict(anm=f'{a:016x}', wad=wad, ch=c, primeiro_grafo=n, pasta=q[1] if q else None, arquivo=q[2] if q else None, bytes=b_[3] if b_ else None, legivel=int(b_ is not None), conteudo=hashlib.blake2b(w.ler(a), digest_size=8).hexdigest() if b_ else None))
    return dict(T)


CHAVES = dict(campeoes=['ch'], skins=['ch', 'skin'], grafos=['grafo'], clipes=['grafo', 'clipe'], misturas=['grafo', 'de', 'para'], trilhas=['grafo', 'trilha'], mascaras=['grafo', 'mascara'], fases=['grafo', 'fase'], mecanismos=['grafo', 'classe'], anms=['anm'], falhas=['onde'])

INDICES = ('clipes(anm)', 'skins(grafo)', 'anms(conteudo)', 'clipes(categoria)')


def catalogar():
    from ..projeto import paralelo
    L = [(_um, ch, str(p)) for ch, p in es.campeoes().items()]
    junto = collections.defaultdict(list)
    for T in paralelo(L, 5):
        for t, l in T.items():
            junto[t] += l
    c = banco.abrir()
    c.execute('BEGIN IMMEDIATE')                                       # troca de uma vez: quem lê ao mesmo tempo vê o catálogo antigo inteiro ou o novo inteiro
    for t, k, cols in (('skins', ('ch', 'skin'), ('anm_distintos', 'anm_exclusivos', 'anm_diferentes_da_base')), ('campeoes', ('ch',), ('morfologia', 'apendices', 'ossos'))):
        if {*cols} <= {r[1] for r in c.execute(f'PRAGMA table_info({t})')}:              # o que `completar` refaz fica com o valor antigo até lá
            velho = {r[:len(k)]: dict(zip(cols, r[len(k):])) for r in c.execute(f"SELECT {','.join(k + cols)} FROM {t}")}
            for l in junto[t]:
                l.update(velho.get(tuple(l[x] for x in k), {}))
    for t in CHAVES:
        c.execute(f'DROP TABLE IF EXISTS "{t}"')
    for t, l in junto.items():
        banco.gravar(c, t, l, CHAVES[t], troca=t != 'anms')            # .anm achado em mais de um WAD fica com o primeiro
    for i in INDICES:
        c.execute(f'CREATE INDEX IF NOT EXISTS "{i}" ON {i}')
    versao = json.loads((pasta_do_jogo() / 'content-metadata.json').read_text())['version']
    c.executemany('INSERT OR REPLACE INTO meta VALUES(?,?)', [('patch', versao), ('versao_do_banco', str(banco.VERSAO))])
    c.commit()
    c.close()
    completar()
    c = banco.abrir()
    n = {t: c.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in junto}
    c.close()
    print(versao, n)
    return n


# Como cada um anda na skin padrão, dito olhando a corrida de lado dos 173 (`base/imagens/andar_*.png`): o esqueleto não separa cavaleiro de cavalo. Quem não está aqui anda com dois pés.
LOCOMOCAO = {'quatro patas ou mais': 'chogath hecarim kogmaw lillia naafiri reksai skarner urgot', 'montado ou veículo': 'corki kled nunu rell rumble sejuani',
             'voa, desliza ou rasteja': 'anivia aurelionsol belveth cassiopeia janna karthus kassadin kayle lissandra malzahar morgana nami nocturne seraphine smolder sona syndra velkoz vex xerath yuumi zilean'}


# Clipes de campeão de dois pés que correm com mão no chão a cada passo, ditos olhando a imagem dos candidatos (`mao_no_chao` acima de 0,04): nenhum corte separa sozinho,
# porque lâmina arrastada e mão de quem voa também ficam baixas. Conteúdo do clipe.
GALOPES = set("""96e3e9524c12b8bf 1c276bd896c4be48 f6d3a874d7f476a8 4b8f717ec0673e92 43a03e24c0a422fd d664307fa6e82046 966698d32dfca7e3 86d0f3961655b312 e7440b1f47d3a988 04c01fbd6b85f21a 142cc4b1155965cb""".split())


def locomocao(c):
    """Grava a coluna `campeoes.locomocao` (só campeões jogáveis)"""
    if 'locomocao' not in {r[1] for r in c.execute('PRAGMA table_info(campeoes)')}:
        c.execute('ALTER TABLE campeoes ADD COLUMN locomocao')
    c.execute("UPDATE campeoes SET locomocao='dois pés' WHERE papel='campeao'")
    for k, v in LOCOMOCAO.items():
        c.executemany('UPDATE campeoes SET locomocao=? WHERE ch=?', [(k, x) for x in v.split()])


def _forma(wad, ch, skl):
    """Plano do corpo pelos nomes dos ossos do modelo base. INFERIDO do esqueleto: nome diz a função na maioria, não em todos."""
    from ..esqueleto import Esqueleto
    from . import medir
    try:
        E = Esqueleto(fm.Wad(str(es.campeoes()[wad])).ler(int(skl, 16)))
    except (KeyError, ValueError, TypeError, AssertionError):
        return ch, None, None, None
    n = [x.lower() for x in E.nomes]
    C = medir.corpo(E)
    tem = lambda r: sum(bool(re.search(r, x)) for x in n)
    pes, maos = sum(k in C for k in ('pe_l', 'pe_r')), sum(k in C for k in ('mao_l', 'mao_r'))
    quatro = tem(r'hoof|(front|fore|back|hind|rear).*(leg|foot|paw|knee|hip)|(leg|foot|paw).*(front|fore|back|hind|rear)|^[lr]_(f|b)_?(leg|foot|hip)') >= 4
    f = 'quadrúpede ou montado' if quatro else 'bípede com braços' if pes == 2 and maos == 2 else 'bípede sem mãos' if pes == 2 else 'com braços, sem pés' if maos == 2 else 'outro (sem mãos nem pés)'
    ap = sorted({t for t in (es.tipo_apendice(E.nomes[c[0]]) for c, _ in es.correntes(E, 30)) if t != 'outro'})
    return ch, f, ','.join(ap), len(E)


def completar():
    """O que depende do catálogo inteiro: animações exclusivas de cada skin e plano do corpo de cada personagem."""
    from ..projeto import paralelo
    q = banco.consultar
    usa, dono = collections.defaultdict(set), collections.defaultdict(set)
    for r in q('SELECT s.ch, s.skin, a.conteudo FROM skins s JOIN clipes c ON c.grafo=s.grafo JOIN anms a ON a.anm=c.anm WHERE s.chroma=0 OR s.skin=0'):
        usa[r['ch'], r['skin']].add(r['conteudo'])
        dono[r['ch'], r['conteudo']].add(r['skin'])
    base = {ch: x for (ch, s), x in usa.items() if s == 0}
    L = [(len(x), sum(len(dono[ch, k]) == 1 for k in x), len(x - base.get(ch, set())) if s else None, ch, s) for (ch, s), x in usa.items()]
    corpos = paralelo([(_forma, r['wad'], r['ch'], r['skl']) for r in q('SELECT s.ch, s.skl, k.wad FROM skins s JOIN campeoes k ON k.ch=s.ch WHERE s.skin=0')], 4)
    c = banco.abrir()
    with c:
        for t, cols in (('skins', ('anm_distintos', 'anm_exclusivos', 'anm_diferentes_da_base')), ('campeoes', ('morfologia', 'apendices', 'ossos'))):
            tem = {r[1] for r in c.execute(f'PRAGMA table_info({t})')}
            for x in cols:
                if x not in tem:
                    c.execute(f'ALTER TABLE {t} ADD COLUMN {x}')
        c.executemany('UPDATE skins SET anm_distintos=?, anm_exclusivos=?, anm_diferentes_da_base=? WHERE ch=? AND skin=?', L)
        c.executemany('UPDATE campeoes SET morfologia=?, apendices=?, ossos=? WHERE ch=?', [(f, a, n, ch) for ch, f, a, n in corpos])
        locomocao(c)
    c.close()
