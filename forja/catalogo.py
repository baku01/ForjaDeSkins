"""Índice local de indícios por componente. O banco da Forja permanece somente leitura."""
import hashlib
import json
import math
import re
import sqlite3
import time
import unicodedata
from functools import lru_cache
from contextlib import closing
from pathlib import Path

from .base import BANCO, RAIZ

# Vocabulário controlado. A primeira palavra é a faceta canônica.
GRUPOS = """tentaculo tentaculos tentacle tentacles tendril tentacular
chicote chicotes whip
apendice apendices appendage
corrente correntes chain chains
cauda caudas tail rabo
asa asas wing wings
garra garras claw claws
chifre chifres horn horns
mandibula mandibulas jaw
tecido tecidos pano cloth
capa capas manto mantos cape cloak
faixa faixas ribbon sash
cabelo cabelos hair
armadura armaduras armor armour
costas dorsal dorsais back
bracos braco arms arm
esqueleto ossos articulado articulados bone
vfx particulas particula particle
ondulacao onda propagacao wave
oscilacao oscilacoes
inercia inercial arrasto
torcao twist
elasticidade extensivel extensiveis
independente propria
flutuante flutuantes
cosmico cosmica cosmic
metalico metalica metal
organico organica
cristalino cristal crystal
emissivo emissao
rastro rastros trail
impacto hit
distorcao distorcoes
dissolucao erosao
fogo fire flame
fumaca smoke
eletricidade lightning
fluido liquido fluid"""
ALIAS = {s: l.split()[0] for l in GRUPOS.splitlines() for s in l.split()}
PADROES = dict(tentaculo='tentacl|tenticul|tendril|tentacul|(?:^|_)tent_', chicote='whip|lasher|(?:^|_)lash(?:_|$)', corrente='chain',
               asa='wing|feather', cauda='tail(?!or)', garra='claw', chifre='horn', mandibula='jaw',
               capa='cape|cloak|mantle', faixa='ribbon|sash|scarf', cabelo='hair|braid|pony|bang',
               tecido='cloth|skirt|robe|sleeve|dress|coat|tassel', armadura='armo[u]?r|pauldron',
               membro_extra='extra.*(arm|leg)|limb|appendage', flutuante='float|orbit', suspenso='pendant|dangle',
               costas='dorsal|back(?!ground)|spine', bracos='forearm|elbow|wrist', cabeca='head|skull',
               metalico='metal|steel|gold', cristalino='crystal|gem', organico='flesh|organic|vine',
               biomecanico='biomech', translucido='transluc|transpar', emissivo='emiss|glow',
               espectral='ghost|spectr', energetico='energy', fluido='fluid|water|liquid|slime',
               cosmico='cosmic|galaxy|planet|darkstar', rastro='trail', fumaca='smoke', fogo='fire|flame',
               eletricidade='lightning|electric', impacto='impact|_hit', transformacao='transform|morph',
               materializacao='materialize|spawn', desmaterializacao='vanish|despawn', dissolucao='dissolv',
               espinho='spike|thorn', arma='weapon|sword|blade|scythe')
PADROES = {k: re.compile(v, re.I) for k, v in PADROES.items()}
ACOES = dict(run='corre', idle='parado', attack='ataque', spell='magia', walk='anda', death='morte')
CAMPOS = 'gomos comp freq_hz dobra amp_ponta ponta_vel atraso_gomo_ms onda segue_ms propria persiste_ms estica torcao'.split()


def normal(s):
    return unicodedata.normalize('NFKD', s.lower()).encode('ascii', 'ignore').decode()


def termos(s):
    t = normal(s).replace('follow through', 'follow_through').replace('overlapping action', 'sobreposicao').replace('secondary motion', 'secundario').replace('squash and stretch', 'squash_stretch')
    return {ALIAS.get(x, x) for x in re.findall(r'\w+', t) if x not in 'de do da com nas nos na no por e'.split()}


@lru_cache(50000)
def _nominais(nome):
    return {k for k, padrao in PADROES.items() if padrao.search(nome)}


def facetas(nome, metodo, m):
    t = _nominais(nome) | {metodo}
    if 'tail' in nome.lower() and re.search('ponytail|jacket|coat|hair', nome, re.I):
        t.discard('cauda')
        t.add('cabelo' if re.search('pony|hair', nome, re.I) else 'tecido')
    if re.search('fur|hair|mask|spark|glow',nome,re.I):
        t.discard('chicote')
    if m.get('freada') is not None:
        t.add('queda')
    if m.get('minimo',1)<.95 and m.get('maximo',1)>1.05:
        t.add('squash_stretch')
    if t & {'capa', 'faixa'}:
        t.add('tecido')
    if (metodo == 'esqueleto' and m.get('gomos',0)>1) or t & {'chicote', 'tentaculo', 'cauda', 'asa', 'membro_extra', 'corrente'}:
        t.add('apendice')
    def v(k):
        return m.get(k) or 0
    for k, ok in dict(segmentado=v('gomos') >= 3, ondulacao=v('onda') >= .6 and v('atraso_gomo_ms') > 0,
                      oscilacao=v('freq_hz') > .2 and v('amp_ponta') > 8, inercia=v('segue_ms') > 100,
                      torcao=v('torcao') > 10, elasticidade=v('estica') > .12, independente=v('propria') > .5,
                      follow_through=v('persiste_ms') > 50, sobreposicao=v('atraso_gomo_ms') > 15,
                      secundario=v('amp_ponta') > 5, distorcao=v('distorce') > 0, dissolucao=v('erosao') > 0,
                      emissivo=v('mat_emissivo') > 0).items():
        if ok:
            t.add(k)
    return t


def _abrir():
    if not BANCO.is_file():
        raise ValueError('base ausente. Use ./f base restaurar')
    db = sqlite3.connect(BANCO.as_uri() + '?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    return db


def _indice(db):
    # Referências de linha, nunca cópia das medidas. Invalida inclusive após restauração.
    patch = db.execute("select valor from meta where chave='patch'").fetchone()[0]
    carimbo = (patch, BANCO.stat().st_mtime_ns, BANCO.stat().st_size, 2)
    pasta = RAIZ / '.cache/referencias/catalogo'
    pasta.mkdir(exist_ok=True, parents=True)
    arq = pasta / (hashlib.sha256(str(carimbo).encode()).hexdigest()[:20] + '.sqlite')
    db.execute('attach database ? as idx', (str(arq),))
    with db:
        db.execute('begin')
        db.execute('create table if not exists idx.detalhe (id text, acao text, chave text, dados text, primary key(id,acao))')
        db.execute('create index if not exists idx.por_chave on detalhe(chave,acao)')
        db.execute('''create table if not exists idx.elos as
          select m.ch,m.skin,c.cadeia,c.categoria,min(c.rowid) as linha
          from cadeias c join medidas m on m.conteudo=c.conteudo and m.ch=c.ch
          where m.aditivo=0 group by m.ch,m.skin,c.cadeia,c.categoria''')
        db.execute('create index if not exists idx.acao on elos(categoria,ch,skin)')
        db.execute('''create table if not exists idx.equivalentes as
            with fontes as (select distinct ch,skin from idx.elos)
            select s.ch,s.skin,min(o.skin) origem from skins s join skins o using(ch,skl,skn,grafo)
            join fontes f on f.ch=o.ch and f.skin=o.skin
            where s.skl<>'' and s.skn<>'' and s.grafo<>'' group by s.ch,s.skin''')
        db.execute('create index if not exists idx.por_skin on equivalentes(ch,skin)')
    return patch


def _categoria(acao):
    # O banco guarda categorias; attack1 e spell3_a são clipes delas.
    return acao and ACOES.get(acao, ACOES.get(re.match('[a-z]*', acao.lower())[0], acao))


def _itens(db, acao=None, enriquecido=True):
    cat = _categoria(acao)
    detalhes = db.execute('select id,dados,acao from idx.detalhe where (? is null or acao=?) and chave like ? order by acao', (acao,acao,_versao()+'%')) if enriquecido else ()
    for ref, dados, movimento in detalhes:
        ch, slot = ref.split('/')
        for parte in json.loads(dados):
            yield ch, int(slot), parte['ossos'][0], 'esqueleto', parte['metricas'] | {
                'localizacao': parte['localizacao'], 'ancora': parte['ancora'], 'hierarquia': parte['hierarquia'],
                'assinatura': parte['assinatura'], 'acao': movimento, 'submalhas':parte['submalhas']}, 'SKL/SKN'
    sql = '''select e.ch,e.skin,e.cadeia,e.categoria,c.conteudo,c.segue_corr,''' + ','.join('c.'+k for k in CAMPOS) + '''
             from idx.elos e join cadeias c on c.rowid=e.linha'''
    if cat:
        sql += ' where e.categoria=?'
    else:
        sql += " order by e.categoria='corre' desc,e.categoria='parado' desc,e.linha"
    vistos = set()
    for r in db.execute(sql, (cat,) if cat else ()):
        if tuple(r[:3]) in vistos:
            continue
        vistos.add(tuple(r[:3]))
        m = dict(r)
        # Bancos antigos publicaram atraso mesmo sem pico confiável (estudo._defasa).
        if (m['segue_corr'] or 0) <= .3:
            m['segue_ms'] = None
        yield r[0], r[1], r[2], 'esqueleto', m, 'cadeias'
    if cat:
        return
    for ch,skin,forma,origem in db.execute('select ch,skin,forma,origem from cores_formas where forma is not null'):
        yield ch,skin,forma,'forma',dict(origem=origem),'cores_formas'
    for ch, skin, subs, em in db.execute('select ch,skin,submeshes,mat_emissivo from cores'):
        for s in json.loads(subs or '[]'):
            yield ch, skin, s['nome'], 'malha', s, 'cores.submeshes'
        if em:
            yield ch, skin, 'materiais', 'material', dict(mat_emissivo=em), 'cores'
    for r in db.execute('select ch,skin,sistema,distorce,erosao,emissores,malhas,slot from vfx_sistemas'):
        yield r[0], r[1], r[2], 'vfx', dict(r), 'vfx_sistemas'


def _skin(db, ch, skin):
    return dict(db.execute('select nome,raridade,pai,skl,skn,grafo from skins where ch=? and skin=?', (ch,skin)).fetchone() or {})


def _observacao(assinatura, patch):
    # Parecer posterior à classificação. Jamais participa do ranking.
    if assinatura:
        dados = json.loads(Path(__file__).with_name('catalogo_observacoes.json').read_text(encoding='utf8'))
        return dados.get(patch, {}).get(assinatura)


def buscar(texto, *, localizacao='', implementacao='', comportamento='', excluir='', acao=None,
           modo='associada', top=8, id=None, enriquecido=True):
    inicio = time.perf_counter()
    q = termos(texto)
    obrig = termos(' '.join([localizacao, implementacao, comportamento]))
    impl = termos(implementacao)
    fora = termos(excluir)
    if not q or not 1 <= top <= 100:
        raise ValueError('informe termos e top de 1 a 100')
    hits = {}
    with closing(_abrir()) as db:
        patch = _indice(db)
        equivalente = None
        if id:
            ch, slot = id.split('/')
            outra = db.execute('select origem from idx.equivalentes where ch=? and skin=?',(ch,int(slot))).fetchone()
            if outra:
                equivalente = f'{ch}/{outra[0]}'
        for ch, skin, nome, metodo, m, fonte in _itens(db, acao, enriquecido):
            ref = f'{ch}/{skin}'
            if id and id != ref:
                if ref != equivalente or fonte != 'cadeias':
                    continue
                m['origem_equivalente'] = ref
                ref = id
            if impl and metodo not in impl:
                continue
            tags = facetas(nome, metodo, m)
            if fonte=='cores_formas':
                tags.add('transformacao')
            if m.get('localizacao'):
                tags.discard('costas')
                tags.add(m['localizacao'])
            if not obrig <= tags or fora & tags:
                continue
            direto = q & tags
            rel = set()
            if modo != 'exata' and 'tentaculo' in q and 'chicote' in tags:
                rel.add('tentaculo')
            if modo != 'exata' and 'tentaculo' in q and re.fullmatch('[LRC]_Arm[0-9]+',nome,re.I) and m.get('gomos',0)>=6:
                rel.add('tentaculo')
            if modo == 'parcial':
                rel |= {x for x in q if x in normal(nome) or any(x in k for k in tags)}
            if q - direto - rel:
                continue
            # Associação de forma é uma hipótese. Nome de partícula não prova geometria.
            nivel = 3 if q <= direto else 2
            if metodo == 'vfx' and not obrig:
                nivel -= 1
            chave = (-nivel, 'origem_equivalente' in m, -int(metodo == 'esqueleto'),
                     nome.lower().startswith('vfx'), -int(m.get('gomos') or 0), nome)
            confianca = 'hipótese por analogia' if rel - direto else 'indício por nome ou medida'
            # Duas skins irmãs podem compartilhar só uma das cadeias candidatas.
            grupo = ref, metodo, confianca, nome, m.get('conteudo')
            if grupo in hits and hits[grupo][0] <= chave:
                continue
            hits[grupo] = (chave, dict(id=ref, componente=f'{ref}#{metodo}/{nome}', parte=nome,
                        implementacao=metodo, facetas=sorted(tags), fonte=fonte, classe='inferida',
                        confianca=confianca,
                        evidencia={k:v for k,v in m.items() if k not in ('ch','skin','cadeia','sistema') and v is not None}))
        saida, unicos = [], set()
        ordem = sorted(hits.values(), key=lambda par:(par[0],par[1]['id']))
        # Diversificar o topo por mecanismo e por evidência indireta, sem escolher campeões.
        grupos = set()
        exibidas = set()
        for destaque, (_, x) in ((d, par) for d in (True, False) for par in ordem):
            grupo = x['implementacao'], x['confianca']
            if x['id'] in exibidas or (destaque and grupo in grupos):
                continue
            ch, slot = x['id'].split('/')
            ficha = _skin(db, ch, slot)
            chave = (ch, ficha.get('skl'), ficha.get('skn'), ficha.get('grafo'), x['parte'], x['evidencia'].get('conteudo')) if x['implementacao']=='esqueleto' else x['id']
            if chave in unicos:
                continue
            unicos.add(chave)
            grupos.add(grupo)
            exibidas.add(x['id'])
            x.update(nome=ficha.get('nome'), raridade=ficha.get('raridade'), pai=ficha.get('pai'))
            if x['fonte']=='cadeias':
                a = db.execute('select anm from medidas where conteudo=?', (x['evidencia']['conteudo'],)).fetchone()
                x['anm'] = a[0] if a else None
            observacao = _observacao(x['evidencia'].get('assinatura'), patch)
            if observacao:
                x['verificacao_visual'] = observacao
            saida.append(x)
            if len(saida) >= top:
                break
    return dict(patch=patch, candidatos=saida, skins_candidatas=len({k[0] for k in hits}), ms=round((time.perf_counter()-inicio)*1000,1))


def _combina(parte, pedido):
    nome = parte['ossos'][0]
    tags = facetas(nome + ' ' + ' '.join(parte['submalhas']), 'esqueleto', parte['metricas'])
    if 'chicote' in tags:
        tags.add('tentaculo')
    if re.fullmatch('[LRC]_Arm[0-9]+',nome,re.I) and len(parte['ossos']) >= 6:
        tags.add('tentaculo')
    return not pedido or normal(pedido) == normal(nome) or termos(pedido) <= tags | {parte['localizacao']}


def _selecionar(partes):
    def prioridade(p):
        m = p['metricas']
        return ((m.get('amp_ponta') or 0) > 1, not p['ossos'][0].lower().startswith('vfx'), m.get('comp',0))
    return max(partes,key=prioridade)


@lru_cache(1)
def _versao():
    # Tudo o que entra numa medida guardada. Mudou um, a medida é refeita.
    p = Path(__file__).parent
    fontes = ['catalogo_partes','estrutura','funcional','estudo','grafo','nomes','anatomia','medidas','arcos','deforma',
              'qualidade','esqueleto','malha','formatos','base/medir','base/cor','base/ver','referencias/animacoes']
    arquivos = [p/f'{x}.py' for x in fontes] + sorted(p.glob('forja_nucleo.*'))
    return hashlib.sha256(b''.join(x.read_bytes() for x in arquivos)).hexdigest()[:16] + ':'


def detalhar(ref, componente=None, acao=None, cor=False):
    from . import catalogo_partes as cp, estudo
    with closing(_abrir()) as db:
        patch = _indice(db)
        from .projeto import pasta_do_jogo
        meta = pasta_do_jogo() / 'content-metadata.json'
        if not meta.is_file() or json.loads(meta.read_text()).get('version') != patch:
            raise ValueError('patch do cliente diferente ou desconhecido. A busca offline continua disponível')
        ch, slot = ref.split('/')
        ficha = _skin(db, ch, int(slot))
        if not ficha:
            raise ValueError('referência ausente: ' + ref)
        wad = db.execute('select wad from campeoes where ch=?', (ch,)).fetchone()[0]
        stat = Path(estudo.campeoes()[wad]).stat()
        chave = _versao() + str((wad,stat.st_mtime_ns,stat.st_size,ficha['skl'],ficha['skn']))
        if acao or cor:
            chave += ':' + ref
        linha = db.execute('select dados,id from idx.detalhe where acao=? and chave=? order by id=? desc limit 1', (acao or '',chave,ref)).fetchone()
        dados = json.loads(linha[0]) if linha else None
        recalcular = dados is None or (cor and not any('r' in d['metricas'] for d in dados))
        if recalcular:
            dados = cp.extrair(ref, acao, cor)
        if recalcular or linha[1] != ref:
            with db:
                db.execute('insert or replace into idx.detalhe values(?,?,?,?)',
                           (ref,acao or '',chave,json.dumps(dados,allow_nan=False)))
        for d in dados:
            d['id'] = ref + '#esqueleto/' + d['ossos'][0]
            obs = _observacao(d['assinatura'],patch)
            if obs:
                d['verificacao_visual'] = obs
        return dict(id=ref, patch_base=patch, skin=ficha, partes=[d for d in dados if _combina(d,componente)])


# (P95-P5)/3,29 de cadeias em corre, patch 16.24. Demais heurísticas em docs/CATALOGO.md.
ESCALAS = dict(estrutura=dict(gomos=1.82,comp=.454,espessura=.1,razao_corda=1,fracao_vertices=.1),
               forma=dict(diametro_base=.1,diametro_meio=.1,diametro_ponta=.1,afilamento=1,
                          curvatura_graus=180,crescimento_z=1,espacamento_cv=1),
               movimento=dict(freq_hz=.684,amp_ponta=21.43,ponta_vel=1.64,atraso_gomo_ms=185.71,onda=.304,propria=.178,torcao=9.38,
                              persiste_ms=151.98,segue_ms=156.85,estica=.121,oposicao_giro=1),
               visual=dict(r=1,g=1,b=1))


CALIBRADOS = ('gomos','comp',*(k for k in ESCALAS['movimento'] if k!='oposicao_giro'))


@lru_cache(32)
def _calibrar(categoria, carimbo):
    import numpy as np
    with closing(_abrir()) as db:
        _indice(db)
        campos = ','.join('c.'+k for k in CALIBRADOS)
        linhas = db.execute(f'''select {campos},c.segue_corr from idx.elos e
                               join cadeias c on c.rowid=e.linha where e.categoria=?''',(categoria,)).fetchall()
    if len(linhas)<100:
        return {}
    matriz = np.asarray(linhas,float)
    matriz[~(matriz[:,-1]>.3),CALIBRADOS.index('segue_ms')] = np.nan
    escalas = {}
    for k,coluna in zip(CALIBRADOS,matriz.T):
        v = coluna[np.isfinite(coluna)]
        if len(v)>=100:
            p5,p95 = np.percentile(v,[5,95])
            if p95>p5:
                escalas[k] = float((p95-p5)/3.29)
    return escalas


def _escala(dimensao, acao):
    padrao = ESCALAS[dimensao]
    categoria = _categoria(acao)
    if dimensao not in ('estrutura','movimento') or categoria=='corre':
        return padrao, []
    medidas = _calibrar(categoria,BANCO.stat().st_mtime_ns) if categoria and BANCO.is_file() else {}
    return ({k:medidas.get(k,v) for k,v in padrao.items()},
            [k for k in padrao if k in CALIBRADOS and k not in medidas])


def distancia(a,b,dimensao,acao='run'):
    escala,recuo = _escala(dimensao,acao)
    presentes = [{k for k in escala if isinstance(d.get(k),(int,float)) and math.isfinite(d[k])} for d in (a,b)]
    comuns = [k for k in escala if k in presentes[0] and k in presentes[1]]
    if len(comuns) < (3 if dimensao != 'estrutura' else 2):
        return None
    cobertura = len(comuns)/len(presentes[0] | presentes[1])
    erro = sum(((a[k]-b[k])/escala[k])**2 for k in comuns)/len(comuns)
    return dict(distancia=round(math.sqrt(erro + (1 - cobertura)),5), campos=comuns,
                erro_rms=round(math.sqrt(erro),5), recuo_corrida=[k for k in recuo if k in comuns],
                cobertura=round(cobertura,5), ausentes=[sorted(escala.keys()-p) for p in presentes])


def semelhantes(origem, componente, acao='run', top=5):
    from .catalogo_partes import projeto
    if not componente:
        raise ValueError('use --componente NOME')
    ref = re.fullmatch(r'[\w]+/\d+', origem)
    partes = (detalhar(origem,componente,acao,True)['partes'] if ref else
              [p for p in projeto(origem,acao,True) if _combina(p,componente)])
    if not partes:
        raise ValueError('nenhum grupo correspondente. Confira o nome do osso')
    alvo = _selecionar(partes)
    grupos = {k:{} for k in ESCALAS}
    with closing(_abrir()) as db:
        patch = _indice(db)
        def incluir(id,nome,m,dimensoes):
            if id == origem:
                return
            for dim in dimensoes:
                d = distancia(alvo['metricas'],m,dim,acao)
                if d and d['distancia'] < grupos[dim].get(id,{}).get('distancia', math.inf):
                    grupos[dim][id] = dict(id=id,parte=nome,**d)
        for ch,slot,nome,_,m,_ in _itens(db,acao):
            incluir(f'{ch}/{slot}',nome,m,ESCALAS)
        for ch,slot,subs in db.execute('select ch,skin,submeshes from cores'):
            for s in json.loads(subs or '[]'):
                h = s.get('hex') or ''
                if re.fullmatch('#[a-fA-F0-9]{6}',h):
                    incluir(f'{ch}/{slot}',s['nome'],dict(zip('rgb',[x/255 for x in bytes.fromhex(h[1:])])),['visual'])
    return dict(patch=patch, origem=origem, alvo=alvo, acao=acao, grupos={k:sorted(v.values(),key=lambda x:(x['distancia'],x['id']))[:top] for k,v in grupos.items()},
                limites='Visual usa RGB difuso. Movimento compara uma ocorrência da categoria. Distância menor indica maior proximidade nos campos comuns.')


def comparar(ids, componente, acao):
    partes = []
    for ref in ids:
        itens = detalhar(ref,componente,acao,True)['partes']
        if not itens:
            raise ValueError(f'{ref}: componente ausente')
        p = _selecionar(itens)
        partes.append(dict(id=ref,osso=p['ossos'][0],metricas=p['metricas'],curva=p.get('curva'),arquivos=p['arquivos'],
                           **{k:p[k] for k in ('origem_fase','curva_linear') if k in p}))
    for p in partes[1:]:
        p['contra_primeira'] = {k:distancia(partes[0]['metricas'],p['metricas'],k,acao) for k in ESCALAS}
        a,b = (item.get('curva_linear',item['curva']) for item in (partes[0],p))
        if 'origem_fase' in partes[0] and 'origem_fase' in p:
            from .catalogo_investigacao import _tempo
            if tempo := _tempo(partes[0],p):
                p.update(erro_rms_curva=tempo['rms'], deslocamento_fase=tempo['deslocamento_fase'])
        elif a and b and max(a)>0 and max(b)>0:
            p['erro_rms_curva'] = round(math.sqrt(sum((x-y)**2 for x,y in zip(a,b))/len(a)),5)
    return partes


def cobertura(enriquecido=True):
    with closing(_abrir()) as db:
        patch = _indice(db)
        total = db.execute('select count(*) from skins').fetchone()[0]
        fontes = {}
        filtro = _versao()+'%' if enriquecido else None
        for t in ('idx.elos','cores','cores_formas','vfx_sistemas','idx.detalhe','idx.equivalentes'):
            if t=='idx.detalhe':
                n = db.execute('select count(distinct id) from idx.detalhe where chave like ?',(filtro,)).fetchone()[0]
            else:
                n = db.execute(f'select count(*) from (select distinct ch,skin from {t})').fetchone()[0]
            fontes[t]=dict(skins=n, percentual=round(n*100/total,2))
        uniao = db.execute("""select count(*) from (select ch||'/'||skin from idx.elos union select ch||'/'||skin from cores
            union select ch||'/'||skin from cores_formas union select ch||'/'||skin from vfx_sistemas
            union select id from idx.detalhe where chave like ?)""",(filtro,)).fetchone()[0]
        return dict(patch=patch,registros=total,com_fonte=uniao,fontes=fontes)


def registrar(cmd):
    cmd('catalogo', executar, 'descobrir componentes, comparar medidas e abrir referências',
        ('operacao',dict(choices=['buscar','detalhar','indexar','semelhantes','investigar','render','comparar','cobertura'])),
        ('--acoes',dict()), ('--incluir-equivalentes',dict(action='store_true')),
        ('--objetivo',dict(choices=[*ESCALAS,'tempo'],default='movimento')),
        ('termos',dict(nargs='*')), ('--top',dict(type=int,default=8)),
        ('--modo',dict(choices=['exata','associada','parcial'],default='associada')),
        *[('--'+x,dict(default='')) for x in ('localizacao','implementacao','comportamento','excluir')],
        *[('--'+x,dict()) for x in ('acao','componente','foco','id')],
        *[('--'+x,dict(action='store_true')) for x in ('json','isolar','esqueleto','miniaturas','cor','sem-imagem','todos')],
        ('--vistas',dict(default='3q,jogo')), ('--amostras',dict(type=int,default=3)),projeto=False)


def executar(a):
    ids = a.termos
    op = a.operacao
    try:
        if op == 'cobertura':
            r = cobertura()
        elif op == 'buscar':
            r = buscar(' '.join(ids), **{k:getattr(a,k) for k in ('id','localizacao','implementacao','comportamento','excluir','modo','top','acao')})
            if a.miniaturas and r['candidatos']:
                from .referencias.render import renderizar
                r['miniaturas'] = renderizar(*(x['id'] for x in r['candidatos'][:8]),vistas='3q',tamanho=200)
        elif op == 'indexar':
            if a.todos:
                with closing(_abrir()) as db:
                    ids = [f'{x[0]}/{x[1]}' for x in db.execute('select ch,skin from skins where tem_malha=1 order by ch,skin')]
            if not ids:
                raise ValueError('informe IDs ou --todos')
            r = dict(analisadas=0, falhas={})
            for ref in ids:
                try:
                    detalhar(ref,acao=a.acao,cor=a.cor)
                    r['analisadas'] += 1
                except (KeyError, ValueError, OSError, RuntimeError, SystemExit) as exc:
                    r['falhas'][ref]=str(exc)
        elif not ids:
            raise ValueError('informe um ID ou projeto')
        elif op == 'investigar':
            from .catalogo_investigacao import investigar
            r = investigar(ids[0],a.componente,referencias=ids[1:],localizacao=a.localizacao,
                           objetivo=a.objetivo,acoes=a.acoes or a.acao or 'idle,run,attack,spell',
                           incluir_equivalentes=a.incluir_equivalentes,excluir=a.excluir,top=a.top)
        elif op == 'semelhantes':
            r = semelhantes(ids[0],a.componente,a.acao or 'run',a.top)
        elif op == 'detalhar':
            r = detalhar(ids[0],a.componente,a.acao,a.cor)
        else:
            from .catalogo_visual import renderizar
            r = {} if a.sem_imagem else renderizar(ids,a.vistas,a.acao,a.foco,a.amostras,a.isolar,a.esqueleto)
            if op == 'comparar' and a.componente:
                r['comparacao'] = comparar(ids,a.componente,a.acao)
        print(json.dumps(r,ensure_ascii=False,allow_nan=False,indent=None if a.json else 2))
        if r.get('estado')=='indisponível' or r.get('falhas'):
            raise SystemExit(1)
    except (KeyError,ValueError,OSError,sqlite3.Error) as exc:
        raise SystemExit(str(exc)) from None
