"""Índice local de indícios por componente. O banco da Forja permanece somente leitura."""
import hashlib
import json
import math
import re
import sqlite3
import time
from collections import Counter, defaultdict
from functools import lru_cache
from contextlib import closing
from pathlib import Path

from .base import BANCO, RAIZ

from .catalogo_termos import ALIAS, GRUPOS, PADROES, campo_de, _nominais, facetas, normal, termos, traduzir

ACOES = dict(run='corre', idle='parado', attack='ataque', spell='magia', walk='anda', death='morte')
CAMPOS = 'gomos comp freq_hz dobra amp_ponta ponta_vel atraso_gomo_ms onda segue_ms propria persiste_ms estica torcao'.split()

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
    # A família inclui suas folhas. Um pedido de variante exige identificação exata:
    # a categoria da tabela cadeias sozinha não prova Spell4 nem Attack1.
    familia = acao in ACOES or acao in ACOES.values()
    visibilidade = {}
    detalhes = db.execute('''select id,dados,acao from idx.detalhe where chave like ?
                             and (? is null or lower(acao)=? or lower(acao) like ?) order by acao,id''',
                          (_versao()+'%',acao,acao,('%' if familia else None))) if enriquecido else ()
    for ref, dados, movimento in detalhes:
        if acao and acao != movimento.lower() and not (familia and _categoria(movimento) == cat):
            continue
        ch, slot = ref.split('/')
        for parte in json.loads(dados):
            if parte.get('anm') and parte.get('visibilidade'):
                visibilidade[ch, int(slot), parte['ossos'][0], parte['anm']] = parte['visibilidade']
            yield ch, int(slot), parte['ossos'][0], 'esqueleto', parte['metricas'] | {
                'localizacao': parte['localizacao'], 'ancora': parte['ancora'], 'hierarquia': parte['hierarquia'],
                'assinatura': parte['assinatura'], 'acao': movimento, 'submalhas':parte['submalhas'],
                **{k:parte[k] for k in ('visibilidade','folha','anm','fps','sem_curva','assinatura_animacao')
                   if k in parte}}, 'SKL/SKN'
    if acao and not familia and re.search(r'\d|_', acao):
        return
    sql = '''select e.ch,e.skin,e.cadeia,e.categoria,c.conteudo,c.segue_corr,m.anm,''' + ','.join('c.'+k for k in CAMPOS) + '''
             from idx.elos e join cadeias c on c.rowid=e.linha join medidas m on m.conteudo=c.conteudo'''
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
        # Uma cadeia na base não pode recolocar a mesma peça oculta no mesmo ANM.
        if vis := visibilidade.get((*r[:3],m['anm'])):
            m['visibilidade'] = vis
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


def _observacao(parte, patch, componente):
    # Parecer posterior à classificação. Jamais participa do ranking.
    if assinatura := parte.get('assinatura'):
        dados = json.loads(Path(__file__).with_name('catalogo_observacoes.json').read_text(encoding='utf8'))
        registro = dados.get(patch, {}).get(assinatura, {})
        if anm := parte.get('anm'):
            obs = registro.get('sequencias', {}).get(anm)
            if obs and obs['id'] == componente and obs['folha'] == parte.get('folha'):
                return dict(obs, anm=anm)
        elif 'pose' in registro:
            return {k:v for k,v in registro.items() if k != 'sequencias'}


def _ordenar(ordem, diversificar=True, por_skin=True):
    """Devolve os índices dos representantes e a razão das supressões."""
    exibidas, unicos, grupos = set(), set(), set()
    posicoes, suprimidos = {}, {}
    for destaque in ([True, False] if diversificar else [False]):
        for i, x in enumerate(ordem):
            grupo = x['implementacao'], x['confianca']
            if i in posicoes or destaque and grupo in grupos:
                continue
            if por_skin and x['id'] in exibidas:
                suprimidos[i] = 'outra peça da skin'
            elif x['_chave'] in unicos:
                suprimidos[i] = 'conteúdo equivalente'
            else:
                exibidas.add(x['id'])
                unicos.add(x['_chave'])
                grupos.add(grupo)
                posicoes[i] = len(posicoes) + 1
    return posicoes, suprimidos


def _indicios(nome, tags, m, q, modo):
    diretos = q & tags
    analogia = None
    if 'tentaculo' in q - diretos and modo != 'exata':
        if 'chicote' in tags:
            analogia = 'chicote, conferir curvatura e ancoragem'
        elif re.fullmatch('[LRC]_Arm[0-9]+', nome, re.I) and m.get('gomos',0) >= 6:
            analogia = 'braço de seis ou mais gomos, conferir função'
    faltam = q - diretos - ({'tentaculo'} if analogia else set())
    if faltam and (modo != 'parcial' or not all(x in normal(nome) or any(x in k for k in tags) for x in faltam)):
        return None
    return dict(nominais=sorted(_nominais(nome) & tags), diretos=sorted(diretos),
                analogia=analogia, fragmentos=sorted(faltam))


def buscar(texto, *, localizacao='', implementacao='', comportamento='', excluir='', acao=None,
           modo='associada', top=8, id=None, enriquecido=True, pecas=False):
    """Resumo por skin. Com pecas=True, preserva o conjunto auditável, inclusive fora do top."""
    inicio = time.perf_counter()
    filtros = traduzir(texto, localizacao=localizacao, implementacao=implementacao, comportamento=comportamento,
                       excluir=excluir, acao=acao, modo=modo)
    q, local, impl, comp, fora = (set(filtros[k]) for k in
                                 ('termos','localizacao','implementacao','comportamento','excluir'))
    acao = (filtros['acao'] or '').lower() or None
    for k in sorted(fora):
        if campo_de(k) in ('acao','excluir'):
            filtros['nao_resolvidos'].append(k)
            filtros['avisos'].append('Use catalogo investigar para excluir ações ou invocações.')
    if 'movimento_organico' in comp:
        filtros['avisos'].append('Aproximação de movimento orgânico: onda ≥ 0,6, atraso positivo e amplitude da ponta > 5°. Não mede aparência.')
    if not (q or local or impl or comp or filtros['nao_resolvidos']) or not 1 <= top <= 100:
        raise ValueError('informe termos e top de 1 a 100')
    hits, exclusoes, recusas = {}, Counter(), []
    examinadas = 0
    fontes = Counter()
    with closing(_abrir()) as db:
        patch = _indice(db)
        equivalente = None
        if id:
            ch, slot = id.split('/')
            outra = db.execute('select origem from idx.equivalentes where ch=? and skin=?',(ch,int(slot))).fetchone()
            if outra:
                equivalente = f'{ch}/{outra[0]}'
        itens = () if filtros['nao_resolvidos'] else _itens(db, acao, enriquecido)
        for ch, skin, nome, metodo, m, fonte in itens:
            ref = f'{ch}/{skin}'
            if id and id != ref:
                if ref != equivalente or fonte != 'cadeias':
                    continue
                m['origem_equivalente'] = ref
                ref = id
            examinadas += 1
            fontes[fonte] += 1
            tags = facetas(nome, metodo, m)
            if fonte == 'cores_formas':
                tags.add('transformacao')
            if m.get('localizacao'):
                tags.difference_update(('costas','bracos','cabeca'))
                tags.add(m['localizacao'])
            motivos = _indicios(nome, tags, m, q, modo)
            if motivos is None:
                exclusoes['termos'] += 1
                continue
            vis = m.get('visibilidade', {}).get('fracao')
            if vis:
                tags.add('visivel')
            if {'ondulacao','secundario'} <= tags:
                tags.add('movimento_organico')
            motivo = None
            if impl and impl != {metodo}:
                motivo = 'implementação'
            elif local and not local <= {m.get('localizacao')}:
                motivo = 'localização incompatível' if m.get('localizacao') else 'sem localização medida'
            elif fora & tags:
                motivo = 'exclusão: ' + ', '.join(sorted(fora & tags))
            elif 'visivel' in comp | fora and vis is None:
                motivo = 'sem visibilidade medida'
            elif vis == 0 and (acao or comp) and 'visivel' not in fora:
                motivo = 'oculta pelo grafo'
            elif comp - tags:
                motivo = 'sem evidência: ' + ', '.join(sorted(comp - tags))
            if motivo:
                exclusoes[motivo] += 1
                if pecas:
                    recusas.append(dict(id=ref,parte=nome,implementacao=metodo,fonte=fonte,
                                       acao=m.get('acao',m.get('categoria')),motivo=motivo))
                continue
            nivel = 2 if motivos['analogia'] or motivos['fragmentos'] else 3
            if metodo == 'vfx' and not (local or impl or comp):
                nivel -= 1
            chave = (-nivel, 'origem_equivalente' in m, -int(metodo == 'esqueleto'),
                     nome.lower().startswith('vfx'), -int(m.get('gomos') or 0), nome)
            confianca = ('hipótese por analogia' if motivos['analogia'] else
                         'fragmento' if motivos['fragmentos'] else 'indício por nome ou medida')
            grupo = ref, metodo, confianca, nome, m.get('conteudo'), m.get('acao')
            if grupo in hits:
                exclusoes['repetição'] += 1
                if hits[grupo]['pontuacao'] <= chave:
                    continue
            hits[grupo] = dict(id=ref, componente=f'{ref}#{metodo}/{nome}', parte=nome, pontuacao=chave,
                        implementacao=metodo, facetas=sorted(tags), fonte=fonte, classe='inferida',
                        confianca=confianca, motivos=motivos,
                        evidencia={k:v for k,v in m.items() if k not in ('ch','skin','cadeia','sistema') and v is not None})
        ordem = sorted(hits.values(), key=lambda x:(x['pontuacao'],x['id']))
        fichas = {}
        for x in ordem:
            ref = x['id']
            ch, slot = ref.split('/')
            if ref not in fichas:
                fichas[ref] = _skin(db, ch, slot)
            ficha = fichas[ref]
            x['_chave'] = ((ch, ficha.get('skl'), ficha.get('skn'), ficha.get('grafo'),
                            x['parte'], x['evidencia'].get('conteudo')) if x['implementacao']=='esqueleto'
                           else (ref, x['implementacao'], x['parte']))
        pos, suprimidos = _ordenar(ordem)
        saida = [ordem[i] for i in list(pos)[:top]]
        grupos = defaultdict(list)
        if pecas:
            puro, _ = _ordenar(ordem, diversificar=False)
            livre, _ = _ordenar(ordem, por_skin=False)
            for i,x in enumerate(ordem):
                x['ranking'] = dict(bruto=i+1, posicao=pos.get(i), sem_diversidade=puro.get(i),
                                    sem_limite_skin=livre.get(i), motivo=suprimidos.get(i) or
                                    ('no topo' if pos[i] <= top else 'abaixo do corte'))
                grupos[x['id']].append(x)
        for x in ordem if pecas else saida:
            del x['_chave']
            ficha = fichas[x['id']]
            x.update(nome=ficha.get('nome'), raridade=ficha.get('raridade'), pai=ficha.get('pai'))
            if x['fonte']=='cadeias':
                x['anm'] = x['evidencia'].get('anm')
            observacao = _observacao(x['evidencia'], patch, x['componente'])
            if observacao:
                x['verificacao_visual'] = observacao
    estado = ('expressao_desconhecida' if filtros['nao_resolvidos'] else 'ok' if saida else
              'acao_sem_cobertura' if acao and not examinadas else 'sem_correspondencia')
    return dict(patch=patch, candidatos=saida, skins_candidatas=len(fichas), estado=estado,
                filtros=filtros, exclusoes=dict(exclusoes), examinadas=examinadas, fontes=dict(fontes),
                **(dict(pecas_por_id=dict(grupos), recusas=recusas) if pecas else {}),
                ms=round((time.perf_counter()-inicio)*1000,1))


def _combina(parte, pedido):
    nome = parte['ossos'][0]
    tags = facetas(nome + ' ' + ' '.join(parte['submalhas']), 'esqueleto', parte['metricas'])
    tags.difference_update(('costas', 'bracos', 'cabeca'))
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
        stat = estudo.wad_catalogo(wad).stat()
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
            obs = _observacao(d, patch, d['id'])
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
        ('--pecas',dict(action='store_true',help='incluir peças por ID, recusas e posições antes e depois da diversidade')),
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
            r = buscar(' '.join(ids), pecas=a.pecas, **{k:getattr(a,k) for k in ('id','localizacao','implementacao','comportamento','excluir','modo','top','acao')})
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
