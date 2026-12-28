"""Índice local de indícios por componente. O banco da Forja permanece somente leitura."""
import hashlib
import json
import math
import re
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import chain
from contextlib import closing
from pathlib import Path

from . import catalogo_ranking as cr
from .base import BANCO, RAIZ, banco

from .catalogo_termos import ALIAS, GRUPOS, PADROES, campo_de, _nominais, facetas, normal, termos, traduzir

ACOES = dict(run='corre', idle='parado', attack='ataque', spell='magia', walk='anda', death='morte')
CAMPOS = 'gomos comp freq_hz dobra amp_ponta ponta_vel atraso_gomo_ms onda segue_ms propria persiste_ms estica torcao'.split()

def _abrir():
    if not BANCO.is_file():
        raise ValueError('base ausente. Use ./f base restaurar')
    db = sqlite3.connect(BANCO.as_uri() + '?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    return db


def arquivo_idx(db):
    return Path(next(r[2] for r in db.execute('pragma database_list') if r[1] == 'idx') or '.')


def _indice(db):
    # Referências de linha, nunca cópia das medidas: vale enquanto o conteúdo da base for o mesmo.
    patch = db.execute("select valor from meta where chave='patch'").fetchone()[0]
    pasta = RAIZ / '.cache/referencias/catalogo'
    pasta.mkdir(exist_ok=True, parents=True)
    arq = pasta / (banco.conteudo(BANCO) + '.sqlite')
    if not arq.exists():                                              # a base mudou: os índices das anteriores não servem mais, e cada um passa de 60 MB
        for velho in pasta.glob('*.sqlite*'):
            mb = velho.stat().st_size // 10**6 if velho.exists() else 0
            velho.unlink(missing_ok=True)
            if mb > 200:                                              # tinha o acervo medido, não só o que se refaz em segundos
                print(f'a base mudou: o acervo medido com a anterior não vale mais e saiu ({mb} MB). Refaça quando puder: ./f acervo indexar --todos', file=sys.stderr)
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


class _Ampliacao:
    """Lê idx.mov_*, idx.forma_* e idx.acvfx_* no próprio índice, sem abrir o cliente nem gravar. Só entra o que tem a versão do código atual.

    O nome escolhe a peça antes de qualquer descompactação. Falso quando não há tabela compatível: aí nada muda na busca.
    Cada peça rende uma leitura por ação, com o clipe escolhido por ordem fixa. Ter mais clipes não soma pontos."""

    def __init__(self, db, q=(), modo='associada', id=None):
        self.db, self.q, self.modo = db, set(q), modo
        self.id = (id.split('/')[0], int(id.split('/')[1])) if id else None
        self.dominios, self._nomes, self._memoria = {}, {}, {}
        self.mov = self._abrir('movimento',dict(
            mov_pecas='rig versao dados',mov_rigs='wad skl rig',mov_malhas='wad skn rig versao dados',mov_grafos='grafo versao dados',
            mov_medidas='conteudo rig ritmo versao quadros ciclo aditivo dados',mov_slots='estado'))
        self.forma = self._abrir('forma',dict(forma_slots='ch skin versao estado blocos aspecto',forma_blocos='id dados'))
        self.vfx = self._abrir('vfx',dict(acvfx_slot='id ch skin versao estado skl',acvfx_slot_bin='slot ordem bin',acvfx_bin_item='bin h item',
                                                     acvfx_item='id tipo nome emissores dados'))

    def __bool__(self):
        return any((self.mov,self.forma,self.vfx))

    def _abrir(self, nome, tabelas):
        """O módulo do domínio, se as tabelas existem, têm as colunas lidas aqui e guardam algo da versão atual. A resposta diz o estado."""
        try:
            tem = {k:{x[1] for x in self.db.execute(f'pragma idx.table_info({k})')} for k in tabelas}
        except sqlite3.OperationalError:                            # base aberta sem índice
            return None
        if not any(tem.values()):
            return None
        try:                                                        # importar custa 0,2 s: só com tabela para ler
            if nome == 'movimento':
                from . import acervo_movimento as modulo
            elif nome == 'forma':
                from . import acervo_forma as modulo
            else:
                from . import acervo_vfx as modulo
        except Exception as e:                                      # módulo de outro dono: a falta aparece e a busca continua
            self.dominios[nome] = dict(estado='leitor indisponível',motivo=f'{type(e).__name__}: {e}'[:200])
            return None
        fora = [f'{k}.{c}' for k,cs in tabelas.items() for c in cs.split() if c not in tem[k]]
        if fora:
            self.dominios[nome] = dict(estado='esquema incompatível',versao=modulo.VERSAO,faltam=fora)
            return None
        versoes = dict(tuple(x) for x in self.db.execute(f'select versao,count(*) from idx.{next(iter(tabelas))} group by 1'))
        uteis = versoes.pop(modulo.VERSAO,0)
        slots = next(k for k in tabelas if k.split('_')[1].startswith('slot'))
        self.dominios[nome] = dict(estado='em uso' if uteis else 'versão incompatível' if versoes else 'vazio',versao=modulo.VERSAO,registros=uteis,
                                   outras_versoes=sum(versoes.values()),
                                   slots={str(e):n for e,n in self.db.execute(f'select estado,count(*) from idx.{slots} group by 1')})
        return modulo if uteis else None

    def _uma_vez(self, chave, conta):
        if chave not in self._memoria:
            self._memoria[chave] = conta()
        return self._memoria[chave]

    def _pacote(self, sql, *args):
        r = next(iter(self.db.execute(sql,args)),None)
        return r and self.mov._abrir_pacote(r[0])

    def nomeia(self, nome, metodo, gomos=0):
        """O nome responde aos termos? Sem termo nenhum só vale com ID: do contrário a consulta decodificaria o acervo inteiro."""
        if not self.q:
            return self.id is not None
        chave = nome,metodo,gomos
        if chave not in self._nomes:
            m = dict(gomos=gomos) if metodo == 'esqueleto' else {}
            self._nomes[chave] = _indicios(nome,facetas(nome,metodo,m),m,self.q,self.modo) is not None
        return self._nomes[chave]

    # ---------------------------------------------------------- movimento
    def _slots(self):
        sql = '''select s.ch,s.skin,s.grafo,s.skl,s.skn,k.wad,r.rig from skins s join campeoes k on k.ch=s.ch
                 join idx.mov_rigs r on r.wad=k.wad and r.skl=s.skl'''
        r = self.db.execute(sql+' where s.ch=? and s.skin=?',self.id) if self.id else self.db.execute(sql+' order by k.wad,s.grafo,s.ch,s.skin')
        return [dict(x) for x in r]

    def _pecas(self, rig):
        """Só as peças soltas e armas. O corpo é estudado por fase, não por componente."""
        def ler():
            x = self._pacote('select dados from idx.mov_pecas where rig=? and versao=?',rig,self.mov.VERSAO)
            return [(k,p['nome'].split('#')[0],p) for k,p in enumerate(x['pecas']) if p['metodo'] != 'corpo'] if x else []
        return self._uma_vez(('pecas',rig),ler)

    def _submalhas(self, s):
        return self._uma_vez(('subs',s['wad'],s['skn'],s['rig']),lambda: self._pacote(
            'select dados from idx.mov_malhas where wad=? and skn=? and rig=? and versao=?',s['wad'],s['skn'],s['rig'],self.mov.VERSAO))

    def _pedidas(self, s):
        """Peças do slot que respondem ao pedido pelo nome do osso ou de uma submalha presa a ele."""
        subs = None
        for k,nome,p in self._pecas(s['rig']):
            if self.nomeia(nome,'esqueleto',len(p['ossos'])):
                yield k,nome,p
            elif self.q and self.modo != 'exata':
                subs = subs or self._submalhas(s) or {}
                if any(self.q <= self._uma_vez(('nominais',x),lambda x=x: _nominais(x)) for x in subs.get(p['nome'],())):
                    yield k,nome,p

    def _escondidas(self, ch, skin):
        """Submalhas que o BIN esconde ao nascer, em hash. None quando nenhum domínio leu a skin."""
        def ler():
            from .formatos import H
            if self.forma:
                for aspecto, in self.db.execute('select aspecto from idx.forma_slots where ch=? and skin=? and versao=?',(ch,skin,self.forma.VERSAO)):
                    if (x := json.loads(aspecto).get('escondidas')) is not None:
                        return {H(n.split('#')[0]) for n in x}
            if self.vfx and (d := self._entradas(ch,skin)['skin']) is not None:
                return {H(n) for n in d.get('malha',{}).get('esconde',[]) if n}
        return self._uma_vez(('escondidas',ch,skin),ler)

    def _grafo(self, grafo):
        """Clipes da base e eventos do grafo, incluindo os que o clipe pai dispara nos filhos."""
        def ler():
            L = self.mov._clipes(self.db,dict(grafo=grafo))
            g = self._pacote('select dados from idx.mov_grafos where grafo=? and versao=?',grafo,self.mov.VERSAO)
            return L,g,self.mov._dos_pais(L,g) if g else {}
        return self._uma_vez(('grafo',grafo),ler)

    def _da_acao(self, grafo, acao):
        """Clipes que tocam a ação, em ordem fixa: sem variação primeiro, nome curto primeiro. Trilha aditiva fica fora, como na base."""
        def ler():
            L = self._grafo(grafo)[0]
            if acao in ACOES or acao in ACOES.values():
                cat = _categoria(acao)
                r = [(x,x['categoria']) for x in L if x['anm'] and x['categoria'] == cat]
            else:
                por = {x['clipe'].lower():x for x in L}
                x = por.get(acao)
                r = [(y,x['categoria']) for y,_ in self.mov._folhas(por,x)[0]] if x else []
            return sorted(((x,c) for x,c in r if not x['modo']),key=lambda y:(bool(y[0]['variacao']),len(y[0]['clipe']),y[0]['clipe']))
        return self._uma_vez(('acao',grafo,acao),ler)

    def _medida(self, rig, x):
        conteudo,ritmo = self.mov._chave(x)
        def ler():
            for m in self.db.execute('select quadros,ciclo,aditivo,dados from idx.mov_medidas where conteudo=? and rig=? and ritmo=? and versao=?',
                                     (conteudo,rig,ritmo,self.mov.MEDIDA)):     # a conta do ANM tem assinatura própria, as outras tabelas usam VERSAO
                if m['dados']:
                    return dict(quadros=m['quadros'],ciclo=bool(m['ciclo']),aditivo=m['aditivo'],matriz=self.mov._matriz(m))
        return self._uma_vez(('medida',conteudo,rig,ritmo),ler)

    def _visivel(self, s, peca, x, n):
        """No formato de idx.detalhe: fração do clipe e quadros de troca. None quando falta malha, grafo ou o começo do BIN."""
        subs,(_,grafo,pais),some = self._submalhas(s),self._grafo(s['grafo']),self._escondidas(s['ch'],s['skin'])
        if not subs or not subs.get(peca) or grafo is None or some is None or not n:
            return None
        eventos = grafo['eventos'].get(f"{self.mov._hash(x['clipe']):08x}",[]) + pais.get(x['clipe'].lower(),[])
        v = self.mov._visivel(subs[peca],some,eventos,n)
        return dict(fracao=float(v.mean()),trocas=[i for i in range(1,n) if v[i] != v[i-1]])

    def _repouso(self, ch, skin):
        """Local, âncora e forma de repouso das peças do slot, que o acervo de movimento não guarda."""
        return self._uma_vez(('repouso',ch,skin),lambda: {
            d['ossos'][0]:dict({k:v for k,v in d['metricas'].items() if k in cr.ESTATICOS},gomos=len(d['ossos']),
                               **{k:d[k] for k in ('localizacao','ancora','hierarquia','assinatura','submalhas')})
            for dados, in self.db.execute("select dados from idx.detalhe where id=? and acao='' and chave like ?",(f'{ch}/{skin}',_versao()+'%'))
            for d in json.loads(dados)})

    def _estatico(self, s, nome, p):
        m = self._repouso(s['ch'],s['skin']).get(nome)
        # Outro número de ossos é outra peça de mesmo nome: não empresta nada.
        return dict(m) if m and m['gomos'] == len(p['ossos']) else dict(gomos=len(p['ossos']))

    def movimentos(self, acao):
        for s in self._slots() if self.mov else ():
            pedidas = list(self._pedidas(s)) if s['grafo'] else ()
            if not pedidas or not self._da_acao(s['grafo'],acao):
                continue
            some = self._escondidas(s['ch'],s['skin'])
            for k,nome,p in pedidas:
                # Croma repete malha, rig, grafo e submalhas escondidas: a conta é a mesma.
                chave = 'leitura',s['wad'],s['rig'],s['skn'],s['grafo'],some if some is None else frozenset(some),k,acao
                if m := self._uma_vez(chave,lambda: self._leitura(s,k,p,acao)):
                    yield s['ch'],s['skin'],nome,'esqueleto',self._estatico(s,nome,p) | m,'mov_medidas'

    def _leitura(self, s, k, p, acao):
        """Um clipe da ação para a peça: o primeiro da ordem fixa em que ela aparece e se move, ou o primeiro medido."""
        clipes, lidos = self._da_acao(s['grafo'],acao), []
        for x,categoria in clipes:
            m = self._medida(s['rig'],x)
            if m and not m['aditivo']:
                met,vis = self.mov._metricas(m['matriz'][k]),self._visivel(s,p['nome'],x,m['quadros'])
                cena = self._extensao(met) | (dict(visibilidade=vis) if vis else {})
                lidos.append((x,categoria,m,met,cena,cr.presenca(cena)[0]))
        if not lidos:
            return None
        x,categoria,m,met,cena,_ = next((l for l in lidos if l[3]['estado'] == 'medida' and l[5] not in ('oculta','encolhida')),lidos[0])
        return {'acao':x['clipe'],'folha':x['clipe'],'categoria':categoria,'anm':x['anm'],'conteudo':x['conteudo'],'fps':self.mov._ritmo(x),
                'quadros':m['quadros'],'ciclo':m['ciclo'],**cena,'mov':{a:b for a,b in met.items() if b is not None},
                'clipes_da_acao':dict(no_grafo=len(clipes),medidos=len(lidos),com_movimento=sum(l[3]['estado'] == 'medida' for l in lidos),
                                      com_visibilidade=sum('visibilidade' in l[4] for l in lidos),visiveis=sum(l[5] == 'mostrada' for l in lidos))}

    @staticmethod
    def _extensao(met):
        """Comprimento da peça em cena contra o repouso, com os nomes do detalhe. A encolhida não traz número, só o estado."""
        r = dict(extensao_min=met.get('comp_min'),extensao_max=met.get('comp_max')) if met['estado'] != 'encolhida' else dict(extensao_min=0.,extensao_max=0.)
        return {k:v for k,v in r.items() if v is not None}

    def cena_no_anm(self, ch, skin, nome, anm):
        """Visibilidade e extensão de uma cadeia da base no mesmo ANM. Se dois clipes o tocam e discordam, não se sabe."""
        if not self.mov or not anm:
            return {}
        por = self._uma_vez('slots',lambda: {(s['ch'],s['skin']):s for s in self._slots()})
        s = por.get((ch,skin))
        p = next((p for _,n,p in self._pecas(s['rig']) if n == nome),None) if s and s['grafo'] else None
        if not p or not self.nomeia(nome,'esqueleto',len(p['ossos'])):
            return {}
        k = self._pecas_por_nome(s['rig'])[nome]
        cenas = []
        for x in self._grafo(s['grafo'])[0]:
            if x['anm'] == anm and (m := self._medida(s['rig'],x)):
                vis = self._visivel(s,p['nome'],x,m['quadros'])
                cenas.append(self._extensao(self.mov._metricas(m['matriz'][k])) | (dict(visibilidade=vis) if vis else {}))
        return cenas[0] if cenas and all(v == cenas[0] for v in cenas) else {}

    def _pecas_por_nome(self, rig):
        return self._uma_vez(('por_nome',rig),lambda: {n:k for k,n,_ in reversed(self._pecas(rig))})

    def pecas_novas(self, vistas):
        """Peças que nem a base nem o detalhe têm, como armas presas direto ao braço. Só o esqueleto, sem movimento."""
        for s in self._slots() if self.mov else ():
            for _,nome,p in self._pedidas(s):
                if (s['ch'],s['skin'],nome) not in vistas:
                    yield s['ch'],s['skin'],nome,'esqueleto',self._estatico(s,nome,p) | dict(tipo_da_peca=p['tipo']),'mov_pecas'

    # ---------------------------------------------------------- forma, cor e material
    def _ficha(self, ch, skin):
        def ler():
            for l in self.db.execute('select aspecto,blocos from idx.forma_slots where ch=? and skin=? and versao=?',(ch,skin,self.forma.VERSAO)):
                ids = json.loads(l['blocos'])
                pega = lambda i: next((json.loads(d) for d, in self.db.execute('select dados from idx.forma_blocos where id=?',(i,))),{}) if i is not None else {}
                return json.loads(l['aspecto']),pega(ids.get('malha')),pega(ids.get('paleta')),[pega(i) for i in ids.get('materiais') or []]
        return self._uma_vez(('ficha',ch,skin),ler)

    def superficie(self, ch, skin, nome):
        """Medidas de uma submalha. Recurso de material só vale com a chave ligada: textura declarada não prova uso."""
        ficha = self._ficha(ch,skin) if self.forma else None
        if not ficha:
            return {}
        aspecto,malha,paleta,materiais = ficha
        n = next((x for x in aspecto['submalhas'] if x.split('#')[0].lower() == nome.lower()),None)
        if n is None:
            return {}
        _,mat,texels = aspecto['submalhas'][n]
        g,cor = malha.get('submalhas',{}).get(n,{}),paleta.get('submalhas',{}).get(n,{})
        m = dict(hex=cor.get('hex'),pct=cor.get('area_pct'),texels_cm=texels,**{k:g.get(k) for k in ('vertices','triangulos','pecas')})
        if re.fullmatch('#[a-fA-F0-9]{6}',m['hex'] or ''):
            m.update({k:v/255 for k,v in zip('rgb',bytes.fromhex(m['hex'][1:]))})
        if aspecto.get('escondidas') is not None:
            m['escondida_no_inicio'] = n in aspecto['escondidas']
        if mat is not None and mat < len(materiais) and materiais[mat]:
            usos = materiais[mat].get('nao_simulado',{})
            for k,recurso in dict(mat_emissivo='emissivo',mat_fresnel='fresnel',mat_matcap='matcap',mat_animado='rolagem').items():
                if usos.get(recurso) != 'só declarado':
                    m[k] = int(recurso in usos)
        return {k:v for k,v in m.items() if v is not None}

    def superficies(self, vistas):
        if not self.forma or not (self.q or self.id):
            return
        onde,args = (' and ch=? and skin=?',self.id) if self.id else ('',())
        # Primeiro os nomes, já separados pelo SQLite. Os blocos só abrem para quem casa.
        for ch,skin,n in self.db.execute('select s.ch,s.skin,j.key from idx.forma_slots s,json_each(s.aspecto,\'$.submalhas\') j where s.versao=?'
                                         +onde+' order by s.ch,s.skin',(self.forma.VERSAO,*args)).fetchall():
            nome = n.split('#')[0]
            if self.nomeia(nome,'malha') and (ch,skin,nome.lower()) not in vistas:
                vistas.add((ch,skin,nome.lower()))
                yield ch,skin,nome,'malha',dict(self.superficie(ch,skin,nome),nome=nome),'forma_slots'

    # ---------------------------------------------------------- efeitos
    def _entradas(self, ch, skin):
        """Skin, chaves e grafo que o BIN do slot aponta. O primeiro BIN que tem a entrada vence, como no jogo."""
        def ler():
            achado = {}
            for h,tipo,item in self.db.execute('''select x.h,i.tipo,i.id from idx.acvfx_slot o join idx.acvfx_slot_bin s on s.slot=o.id join idx.acvfx_bin_item x on x.bin=s.bin
                    join idx.acvfx_item i on i.id=x.item where o.ch=? and o.skin=? and o.versao=? and i.tipo in ('skin','resolvedor','grafo') order by s.ordem''',(ch,skin,self.vfx.VERSAO)):
                achado.setdefault(h,(tipo,item))
            abre = lambda i: self._uma_vez(('item',i),lambda: next(self.vfx._abre(d) for d, in self.db.execute('select dados from idx.acvfx_item where id=?',(i,))))
            skin_ = next((abre(i) for t,i in achado.values() if t == 'skin'),None)
            pega = lambda k,tipo: abre(achado[h][1]) if (h := (skin_ or {}).get(k)) in achado and achado[h][0] == tipo else None
            mapa = {}
            for k,v in (pega('resolvedor','resolvedor') or {}).get('mapa',[]):
                mapa.setdefault(k,v)
            return dict(skin=skin_,mapa=mapa,grafo=pega('grafo','grafo') or {})
        return self._uma_vez(('entradas',ch,skin),ler)

    def _eventos(self, ch, skin, acao):
        """{sistema: [evento]} dos clipes da ação, na ordem da base: clipe e quadro."""
        def ler():
            e = self._entradas(ch,skin)
            nomes = {}
            for clipe,categoria in self.db.execute('select c.clipe,c.categoria from skins s join clipes c on c.grafo=s.grafo where s.ch=? and s.skin=?',(ch,skin)):
                nomes[self._hash(clipe)] = clipe,categoria
            familia = acao in ACOES or acao in ACOES.values()
            r = defaultdict(list)
            for h,c in e['grafo'].items():
                clipe,categoria = nomes.get(int(h),(f'{int(h):08x}',None))
                if acao and not (categoria == _categoria(acao) if familia else clipe.lower() == acao):
                    continue
                for tipo,q0,_,d in c.get('eventos',[]):
                    chave = d.get('chave')
                    if tipo == 'efeito' and chave:
                        for par in d.get('pares') or [{}]:
                            osso = par.get('osso')
                            r[e['mapa'].get(chave,chave)].append(dict(evento_clipe=clipe,evento_quadro=q0 or 0.,evento_fps=round(1/c['tique'],3) if c.get('tique') else 30.,
                                                                      evento_osso=f'{osso:08x}' if isinstance(osso,int) else osso,categoria=categoria))
            return {k:sorted(v,key=lambda x:(x['evento_clipe'],x['evento_quadro'])) for k,v in r.items()}
        return self._uma_vez(('eventos',ch,skin,acao),ler)

    @staticmethod
    def _hash(clipe):
        from .formatos import H
        return int(clipe,16) if re.fullmatch('[0-9a-f]{8}',clipe) else H(clipe)

    def _sistema(self, item):
        """Contas do arquivo, com os nomes da base. O que ela só sabe desenhando (desenham, visivel_s) fica de fora."""
        def ler():
            L = [e for d, in self.db.execute('select dados from idx.acvfx_item where id=?',(item,)) for e in self.vfx._abre(d).get('emissores',[]) if not e.get('desligado')]
            fins = [f for e in L if (f := self.vfx.fim(e)) is not None]
            return dict(malhas=sum((e.get('forma') or '').startswith('malha') for e in L),distorce=sum(bool(e.get('distorce')) for e in L),
                        erosao=sum(bool(e.get('erosao')) for e in L),**(dict(dura_s=round(max(fins),3)) if fins else {}))
        return self._uma_vez(('sistema',item),ler)

    def efeitos(self, vistas, acao=None):
        """Sistemas pelo nome. Com ação, só os que um clipe dela dispara: os chamados por script não têm clipe no arquivo."""
        if not self.vfx or not (self.q or self.id):
            return
        base = '''select distinct o.ch,o.skin,x.h,i.id,i.nome,i.emissores from idx.acvfx_item i join idx.acvfx_bin_item x on x.item=i.id
                  join idx.acvfx_slot_bin s on s.bin=x.bin join idx.acvfx_slot o on o.id=s.slot where i.tipo='sistema' and o.versao=? '''
        if self.id:
            linhas = self.db.execute(base+'and o.ch=? and o.skin=? and i.nome is not null',(self.vfx.VERSAO,*self.id)).fetchall()
        else:
            ids = [i for i,n in self.db.execute("select id,nome from idx.acvfx_item where tipo='sistema' and nome is not null") if self.nomeia(n,'vfx')]
            linhas = [l for a in range(0,len(ids),500) for l in self.db.execute(base+f"and i.id in ({','.join('?'*len(ids[a:a+500]))})",(self.vfx.VERSAO,*ids[a:a+500]))]
        for ch,skin,h,item,nome,emissores in sorted((tuple(l) for l in linhas),key=lambda l:(l[0],l[1],l[4],l[2])):
            if (ch,skin,nome) in vistas or not self.nomeia(nome,'vfx'):
                continue
            m = dict(hash=f'{h:08x}',emissores=emissores,**self._sistema(item))
            if acao:
                eventos = self._eventos(ch,skin,acao).get(h)
                if not eventos:
                    continue
                m.update(eventos[0],acao=eventos[0]['evento_clipe'],eventos_na_acao=len(eventos))
            vistas.add((ch,skin,nome))
            yield ch,skin,nome,'vfx',m,'acvfx'

    def evento(self, ch, skin, h):
        return next(iter(self._eventos(ch,skin,None).get(int(h,16),())),None) if self.vfx and h else None

    def presos(self, ch, skin, nome, acao):
        """Sistemas que um evento da ação prende a um osso desta peça. Junta a cadeia do acervo de movimento com os nomes do esqueleto."""
        if not (self.vfx and self.mov):
            return {}
        s = self._uma_vez('slots',lambda: {(s['ch'],s['skin']):s for s in self._slots()}).get((ch,skin))
        p = next((p for _,n,p in self._pecas(s['rig']) if n == nome),None) if s else None
        ossos = next((self.vfx._abre(d)['ossos'] for d, in self.db.execute('''select i.dados from idx.acvfx_slot o join idx.acvfx_item i on i.id=o.skl
                                                                              where o.ch=? and o.skin=? and o.versao=?''',(ch,skin,self.vfx.VERSAO))),None) if p else None
        if not ossos or max(p['ossos']) >= len(ossos):
            return {}
        cadeia = {f'{self._hash(ossos[i]):08x}' for i in p['ossos']}
        achados = {h for h,L in self._eventos(ch,skin,acao).items() if any(x['evento_osso'] and f"{self._hash(x['evento_osso']):08x}" in cadeia for x in L)}
        r = {}
        for h in achados:
            for item,n,emissores in self.db.execute('''select i.id,i.nome,i.emissores from idx.acvfx_slot o join idx.acvfx_slot_bin s on s.slot=o.id join idx.acvfx_bin_item x on x.bin=s.bin
                    join idx.acvfx_item i on i.id=x.item where o.ch=? and o.skin=? and o.versao=? and x.h=? and i.tipo='sistema' order by s.ordem limit 1''',(ch,skin,self.vfx.VERSAO,h)):
                r[n or f'{h:08x}'] = dict(emissores=emissores,**self._sistema(item))
        return r


def _itens(db, acao=None, enriquecido=True, ampliacao=None):
    cat = _categoria(acao)
    # A família inclui suas folhas. Um pedido de variante exige identificação exata:
    # a categoria da tabela cadeias sozinha não prova Spell4 nem Attack1.
    familia = acao in ACOES or acao in ACOES.values()
    visibilidade, pecas = {}, set()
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
            if ampliacao:
                pecas.add((ch, int(slot), parte['ossos'][0]))
            yield ch, int(slot), parte['ossos'][0], 'esqueleto', parte['metricas'] | {
                'localizacao': parte['localizacao'], 'ancora': parte['ancora'], 'hierarquia': parte['hierarquia'],
                'assinatura': parte['assinatura'], 'acao': movimento, 'submalhas':parte['submalhas'],
                **{k:parte[k] for k in ('visibilidade','folha','anm','fps','sem_curva','assinatura_animacao')
                   if k in parte}}, 'SKL/SKN'
    if acao and ampliacao:
        yield from ampliacao.movimentos(acao)
        yield from ampliacao.efeitos(set(),acao)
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
        elif ampliacao:
            m.update(ampliacao.cena_no_anm(*r[:3],m['anm']))
        # Bancos antigos publicaram atraso mesmo sem pico confiável (estudo._defasa).
        if (m['segue_corr'] or 0) <= .3:
            m['segue_ms'] = None
        yield r[0], r[1], r[2], 'esqueleto', m, 'cadeias'
    if cat:
        return
    superficies, sistemas = set(), set()
    for ch,skin,forma,origem in db.execute('select ch,skin,forma,origem from cores_formas where forma is not null'):
        yield ch,skin,forma,'forma',dict(origem=origem),'cores_formas'
    for ch, skin, subs, em in db.execute('select ch,skin,submeshes,mat_emissivo from cores'):
        for s in json.loads(subs or '[]'):
            superficies.add((ch,skin,s['nome'].lower()))
            yield ch, skin, s['nome'], 'malha', s, 'cores.submeshes'
        if em:
            yield ch, skin, 'materiais', 'material', dict(mat_emissivo=em), 'cores'
    for r in db.execute('select ch,skin,sistema,distorce,erosao,emissores,malhas,slot from vfx_sistemas'):
        sistemas.add(tuple(r[:3]))
        yield r[0], r[1], r[2], 'vfx', dict(r), 'vfx_sistemas'
    if ampliacao:
        yield from ampliacao.pecas_novas(pecas | vistos)
        yield from ampliacao.superficies(superficies)
        yield from ampliacao.efeitos(sistemas)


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
           modo='associada', top=8, id=None, enriquecido=True, pecas=False, ranking='atual', objetivo=None, ampliacao=True):
    """Resumo por skin. Com pecas=True, preserva o conjunto auditável, inclusive fora do top.

    ranking='novo' exige as condições na mesma peça e ação, separa hipóteses e lacunas e pontua por objetivo.
    Os acervos integrais do mesmo índice entram sozinhos nas duas ordens quando existem e têm a versão do código.
    ampliacao=False ignora esses acervos, para comparar as condições no mesmo índice."""
    if ranking not in ('atual','novo'):
        raise ValueError('ranking deve ser atual ou novo')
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
    if ranking == 'novo':
        return _buscar_novo(filtros, acao, objetivo, modo, top, id, enriquecido, pecas, ampliacao, inicio)
    if objetivo:
        filtros['avisos'].append('objetivo só ordena com ranking novo')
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
        amp = _Ampliacao(db, q, modo, id) if ampliacao else None
        mais = dict(ampliacao=amp) if amp else {}
        itens = () if filtros['nao_resolvidos'] else _itens(db, acao, enriquecido, **mais)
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
                **(dict(pecas_por_id=dict(grupos), recusas=recusas) if pecas else {}), **(dict(ampliacao=amp.dominios) if amp is not None and amp.dominios else {}),
                ms=round((time.perf_counter()-inicio)*1000,1))


def _complementos(db, objetivo, acao):
    """Medidas da base que a busca comum não traz: cor por submalha, tempo do efeito e campos da cadeia."""
    cores, efeitos, cadeias, eventos, presos = {}, {}, {}, {}, {}
    for ch,skin,subs in db.execute('select ch,skin,submeshes from cores'):
        for s in json.loads(subs or '[]'):
            if re.fullmatch('#[a-fA-F0-9]{6}', s.get('hex') or ''):
                cores[ch,skin,s['nome'].lower()] = {k:v/255 for k,v in zip('rgb',bytes.fromhex(s['hex'][1:]))}
    for ch,skin,sistema,*v in db.execute('select ch,skin,sistema,desenham,emissores,malhas,dura_s,visivel_s from vfx_sistemas'):
        efeitos[ch,skin,sistema] = dict(zip(('desenham','emissores','malhas','dura_s','visivel_s'),v))
    if objetivo in ('interacao','sincronizacao'):
        campos = 'segue_corr base_giro leva_raiz leva_raiz_ms leva_meio_ms leva_ponta_ms'.split()
        for ch,skin,nome,categoria,*v in db.execute('''select e.ch,e.skin,e.cadeia,e.categoria,''' + ','.join('c.'+k for k in campos) +
                                                    ' from idx.elos e join cadeias c on c.rowid=e.linha'):
            cadeias[ch,skin,nome,categoria] = dict(zip(campos,v))
    # O evento da ação pedida, ou o primeiro do sistema. Sistema disparado só por script não aparece aqui.
    cat = _categoria(acao)
    familia = acao in ACOES or acao in ACOES.values()
    por_osso = defaultdict(list)
    for ch,skin,sistema,clipe,quadro,fps,delta,osso,categoria in db.execute('''select ch,skin,sistema,clipe,quadro,fps,delta_ms,osso,categoria
                                                                               from vfx_eventos order by clipe,quadro'''):
        if acao and (categoria != cat or not familia and (clipe or '').lower() != acao):
            continue
        eventos.setdefault((ch,skin,sistema),dict(evento_clipe=clipe,evento_quadro=quadro,evento_fps=fps,evento_delta_ms=delta,evento_osso=osso))
        if osso:
            por_osso[f'{ch}/{skin}'].append((osso.lower(),sistema))
    if objetivo == 'vfx':
        from .formatos import H
        for ref,lista in por_osso.items():
            for dados, in db.execute("select dados from idx.detalhe where id=? and acao='' and chave like ?",(ref,_versao()+'%')):
                for d in json.loads(dados):
                    nomes = {x for o in d['ossos'] for x in (o.lower(),f'{H(o):08x}')}
                    if sistemas := sorted({s for o,s in lista if o in nomes}):
                        presos[ref,d['ossos'][0]] = sistemas
    return cores, efeitos, cadeias, eventos, presos


def _reunir(linhas, q, modo, id, equivalente, acao, contagem):
    """Junta por peça (skin, implementação e nome) o que cada fonte mediu. Só linhas da ação pedida viram leitura dela."""
    pecas, espera = {}, {}
    for da_acao, (ch,skin,nome,metodo,m,fonte) in linhas:
        ref = f'{ch}/{skin}'
        if id and id != ref:
            if ref != equivalente or fonte != 'cadeias':
                continue
            m['origem_equivalente'] = ref
            ref = id
        contagem['examinadas'] += 1
        contagem['na_acao'] += bool(acao and da_acao)
        contagem['fontes'][fonte] += 1
        chave = ref,metodo,nome
        p = pecas.get(chave)
        if p is None:
            motivos = _indicios(nome,_tags(nome,metodo,m,fonte),m,q,modo)
            if motivos is None and metodo == 'esqueleto' and modo != 'exata' and m.get('submalhas'):
                # O osso não diz, a submalha presa a ele diz. Outra peça pode usar a mesma submalha.
                subs = [s for s in m['submalhas'] if q <= _nominais(s)] if q else []
                if subs:
                    motivos = dict(nominais=[],diretos=[],fragmentos=[],
                                   analogia=f"nome só na submalha {', '.join(subs)}, conferir se é a peça")
            if motivos is None:
                contagem['exclusoes']['termos'] += 1
                if acao and da_acao:
                    espera.setdefault(chave,[]).append((m,fonte))
                continue
            p = pecas[chave] = dict(id=ref,campeao=ref.split('/')[0],metodo=metodo,parte=nome,motivos=motivos,base={},leituras=[],
                                    fontes=[],outras=set())
            for antes,origem in espera.pop(chave,()):
                _somar(p,antes,origem,True)
        _somar(p,m,fonte,da_acao)
    return pecas.values()


def _somar(p, m, fonte, da_acao):
    if fonte not in p['fontes']:
        p['fontes'].append(fonte)
    if fonte == 'SKL/SKN':
        p['base'].update((k,v) for k,v in m.items() if k in cr.ESTATICOS and v is not None)
    clipe = m.get('acao') or m.get('categoria')
    if da_acao and (clipe or p['metodo'] != 'esqueleto' or fonte != 'SKL/SKN' or m.get('visibilidade') or m.get('amp_ponta') is not None):
        p['leituras'].append((m,fonte))
    elif clipe:
        p['outras'].add(clipe)


def _tags(nome, metodo, m, fonte=''):
    tags = facetas(nome,metodo,m)
    if fonte == 'cores_formas':
        tags.add('transformacao')
    if m.get('localizacao'):
        tags.difference_update(('costas','bracos','cabeca'))
        tags.add(m['localizacao'])
    if cr.presenca(m)[0] == 'mostrada':
        tags.add('visivel')
    if {'ondulacao','secundario'} <= tags:
        tags.add('movimento_organico')
    return tags


def _avaliar(p, pedido, acao, objetivo, quer_vfx, extras, amp=None):
    """Escolhe uma leitura só. Localização de um clipe nunca soma com visibilidade ou movimento de outro."""
    cores,efeitos,cadeias,eventos,presos = extras
    ch,skin = p['id'].split('/')
    skin = int(skin)
    q = pedido['q']
    base = dict(p['base'])
    for s in base.get('submalhas') or ([p['parte']] if p['metodo'] == 'malha' else []):
        if 'r' not in base and (c := cores.get((ch,skin,s.lower()))):
            base.update(c,origem_cor=f'cores.submeshes/{s}')
        if amp and (p['metodo'] == 'malha' or objetivo in ('cor','material')) and (m := amp.superficie(ch,skin,s)):
            # Do osso, só cor e material: vértices da submalha não são os da peça.
            campos = [k for k in m if k not in base and (p['metodo'] == 'malha' or k in 'rgb' or k.startswith('mat_'))]
            base.update({k:m[k] for k in campos},**({'origem_forma':f'forma_slots/{s}'} if campos else {}))
    leituras = list(p['leituras'])
    if p['metodo'] == 'vfx':
        base.update(efeitos.get((ch,skin,p['parte']),{}))
        base.update(eventos.get((ch,skin,p['parte']),{}))
    elif objetivo == 'vfx' and p['metodo'] == 'esqueleto' and (
            sistemas := {s:efeitos.get((ch,skin,s),{}) for s in presos.get((p['id'],p['parte']),())} or (amp.presos(ch,skin,p['parte'],acao) if amp else {})):
        # Efeitos presos por evento a um osso desta cadeia. Somados, não descrevem um sistema só.
        base['vfx_presos'] = sorted(sistemas)
        for k in cr.OBJETIVOS['vfx']:
            v = [x for s in sistemas.values() if (x := s.get(k)) is not None]
            if v:
                base[k] = max(v) if k in ('dura_s','visivel_s') else sum(v)
    notas = []
    if base.get('gomos'):
        # Mesmo nome de raiz com outro número de ossos é outra cadeia. Não empresta movimento.
        outras = [m for m,f in leituras if f == 'cadeias' and m.get('gomos') and m['gomos'] != base['gomos']]
        if outras:
            leituras = [(m,f) for m,f in leituras if not any(m is x for x in outras)]
            notas.append(f"cadeia da base com {outras[0]['gomos']} ossos descartada, a peça tem {base['gomos']}")
    cenas = {m['anm']:{k:m[k] for k in cr.CENA if m.get(k) is not None} for m,f in leituras if f != 'cadeias' and m.get('anm')}
    leituras = [(cenas.get(m.get('anm'),{}) | {k:v for k,v in m.items() if v is not None} if f == 'cadeias' else m,f) for m,f in leituras]
    # Sem ação pedida, a peça existe na malha. Só não está confirmada se as medidas dizem o contrário e nenhuma a mostra.
    duvida = cr.sem_cena([m for m,_ in leituras]) if p['metodo'] == 'esqueleto' and not acao else None
    melhores = []
    for i,(m,fonte) in enumerate(leituras or [({},None)]):
        junta = {k:v for k,v in m.items() if v is not None}
        origem = junta.get('origem_equivalente',p['id']).split('/')
        for k,v in cadeias.get((ch,int(origem[1]),p['parte'],m.get('categoria')) if fonte == 'cadeias' else None,{}).items():
            if v is not None:
                junta.setdefault(k,v)
        junta.update(base)
        tags = _tags(p['parte'],p['metodo'],junta,fonte)
        na_acao = bool(fonte) if p['metodo'] != 'vfx' else 'evento_clipe' in junta
        restricoes = cr.restringir(p['metodo'],junta,tags,acao=acao,na_acao=na_acao,**{k:pedido[k] for k in ('local','impl','comp','fora')})
        if duvida:
            restricoes['presenca'] = dict(estado='falta',detalhe=duvida)
        motivos = p['motivos']
        if not motivos['analogia']:
            motivos = _indicios(p['parte'],tags,junta,q,pedido['modo']) or motivos
        pontos,parcelas = cr.pontuar(p['parte'],p['metodo'],junta,motivos,q,restricoes,objetivo,
                                      bool(acao) or 'visivel' in pedido['comp'])
        estados = Counter(x['estado'] for x in restricoes.values())
        melhores.append(((estados['viola'],estados['falta'],cr.presenca(junta)[0] != 'mostrada',-pontos,i),junta,tags,restricoes,motivos,pontos,parcelas,fonte))
    _,junta,tags,restricoes,motivos,pontos,parcelas,fonte = min(melhores,key=lambda x:x[0])
    return p | dict(evidencia=junta,tags=tags,restricoes=restricoes,motivos=motivos,pontos=pontos,contribuicoes=parcelas,notas=notas,
                    fonte=' + '.join(x for x in sorted(p['fontes']) if x == fonte or x == 'SKL/SKN' or not fonte),
                    grupo=cr.classe(p['metodo'],motivos,restricoes,quer_vfx))


def _momento(db, x, ficha, amp):
    """Clipe e quadro para abrir a peça. `comprovado`: o grafo a mostra neste quadro e ela tem comprimento de cena. Oclusão só o desenho diz."""
    ev, limites = x['evidencia'], []

    def sem(motivo, *mais):
        return dict(clipe=None,quadro=None,quadros=[],direto=False,comprovado=False,limitacoes=[motivo,*mais])
    if x['implementacao'] == 'vfx':
        if not ev.get('evento_clipe') and amp:
            ch,slot = x['id'].split('/')
            ev = ev | (amp.evento(ch,int(slot),ev.get('hash')) or {})
        if not ev.get('evento_clipe'):
            return sem('Efeito sem evento de clipe registrado. A prancha não desenha partículas.')
        q,fps = round(ev['evento_quadro'] or 0),ev.get('evento_fps')
        return dict(clipe=ev['evento_clipe'],quadro=q,quadros=[q],ms=round(1000*q/fps,1) if fps else None,criterio='início do evento do efeito',direto=False,comprovado=False,
                    limitacoes=['A prancha mostra o corpo no evento. Partículas não são desenhadas.'])
    clipe, quadro, criterio, fps = ev.get('folha'), None, None, ev.get('fps')
    n = int(ev.get('quadros') or 0)
    if x['implementacao'] == 'esqueleto' and ev.get('anm') and not clipe:
        clipe = next((c for c, in db.execute('select clipe from clipes where grafo=? and anm=? order by length(clipe),clipe limit 1',
                                             (ficha.get('grafo'),ev['anm']))),None)
    if not clipe:
        return sem('Sem clipe medido para a peça. A miniatura usa a pose parada da skin.')
    estado,detalhe = cr.presenca(ev)
    if estado in ('oculta','encolhida'):
        return sem(f'Peça {detalhe} em {clipe}. Nenhum quadro medido a mostra.')
    if not n:
        n,fps = next((tuple(r) for r in db.execute('select n,fps from medidas where ch=? and anm=? limit 1',(x['id'].split('/')[0],ev.get('anm')))),(0,fps))
    aparece = cr.visiveis(n,ev.get('visibilidade'))
    livres = aparece if aparece else list(range(n))
    for dados, in db.execute('select dados from idx.detalhe where id=? and acao=? and chave like ?',(x['id'],ev.get('acao') or '',_versao()+'%')):
        d = next((d for d in json.loads(dados) if d['ossos'][0] == x['parte']),{})
        if d.get('curva') and d.get('anm') == ev.get('anm'):
            quadro,criterio = cr.instante(d.get('curva_linear',d['curva']),n,aparece),'maior afastamento da ponta'
    if quadro is None and livres and (pico := ev.get('mov',{}).get('pico')) is not None:
        alvo = round(pico*(n-1))
        quadro,criterio = min(livres,key=lambda i:abs(i-alvo)),'maior velocidade da ponta'
    if quadro is None:
        for golpe, in db.execute('select golpe_ms from medidas where ch=? and conteudo=? and golpe_ms is not null limit 1',
                                 (ev.get('origem_equivalente',x['id']).split('/')[0],ev.get('conteudo'))):
            if livres and fps:
                alvo = round(golpe*fps/1000)
                quadro,criterio = min(livres,key=lambda i:abs(i-alvo)),'golpe medido do clipe'
        if quadro is None:
            quadro,criterio = (livres[len(livres)//2],'meio do trecho') if livres else (0,'primeiro quadro')
        limites.append('O instante vem do clipe, sem curva desta peça.')
    if estado != 'mostrada':
        limites.append(f'Quadro não comprovado: {detalhe}.')
    elif aparece is None:
        limites.append('Quadro não comprovado: não se sabe em quais quadros a peça liga e desliga.')
    # Reserva para o desenho tentar se a peça sair tapada ou recolhida no primeiro.
    outros = [livres[round(i*(len(livres)-1)/4)] for i in range(5)] if livres else []
    return dict(clipe=clipe,quadro=quadro,quadros=list(dict.fromkeys([quadro,*outros])),ms=round(1000*quadro/fps,1) if fps else None,criterio=criterio,
                direto=criterio.startswith('maior'),comprovado=estado == 'mostrada' and aparece is not None,limitacoes=limites)


def _buscar_novo(filtros, acao, objetivo, modo, top, id, enriquecido, pecas, ampliacao, inicio):
    """Geração, restrições, pontos e diversidade em passos separados. Nada some: o que sai do topo fica em expansao ou em pecas_por_id."""
    pedido = {k:set(filtros[c]) for k,c in dict(q='termos',local='localizacao',impl='implementacao',comp='comportamento',fora='excluir').items()}
    pedido['modo'] = modo
    alvo = cr.objetivo_de(objetivo,acao,pedido['comp'],pedido['impl'],pedido['q'])
    quer_vfx = 'vfx' in pedido['impl'] | pedido['q']
    contagem = dict(examinadas=0,na_acao=0,fontes=Counter(),exclusoes=Counter())
    with closing(_abrir()) as db:
        patch = _indice(db)
        amp = _Ampliacao(db,pedido['q'],modo,id) if ampliacao else None
        mais = dict(ampliacao=amp) if amp else {}
        equivalente = None
        if id:
            ch,slot = id.split('/')
            equivalente = next((f'{ch}/{o}' for o, in db.execute('select origem from idx.equivalentes where ch=? and skin=?',(ch,int(slot)))),None)
        linhas = () if filtros['nao_resolvidos'] else chain(
            ((True,x) for x in _itens(db,acao,enriquecido,**mais)) if acao else (),
            ((not acao,x) for x in _itens(db,None,enriquecido,**mais)))
        reunidas = _reunir(linhas,pedido['q'],modo,id,equivalente,acao,contagem)
        extras = _complementos(db,alvo['usado'],acao) if reunidas else ({},)*5
        personagens = {ch:(wad,papel) for ch,wad,papel in db.execute('select ch,wad,papel from campeoes')}
        fichas, achadas, recusas = {}, [], []
        for p in reunidas:
            x = _avaliar(p,pedido,acao,alvo['usado'],quer_vfx,extras,amp)
            if x['grupo'] == 'recusa':
                motivos = [f"{k}: {v['detalhe']}" for k,v in x['restricoes'].items() if v['estado'] == 'viola']
                contagem['exclusoes'][motivos[0]] += 1
                if pecas:
                    recusas.append(dict(id=x['id'],parte=x['parte'],implementacao=x['metodo'],fonte=x['fonte'],
                                        acao=x['evidencia'].get('acao',x['evidencia'].get('categoria')),motivo=motivos[0],motivos=motivos))
                continue
            ch,slot = x['id'].split('/')
            ficha = fichas.get(x['id'])
            if ficha is None:
                ficha = fichas[x['id']] = _skin(db,ch,slot)
            familia,papel = personagens.get(ch,(ch,None))
            # Invocação com os arquivos do dono continua sendo outra peça. Croma só difere na textura, e aí cor e material contam.
            arquivos = ((ficha['skl'],ficha['skn']) if ficha.get('skl') and ficha.get('skn') and
                        alvo['usado'] not in ('cor','material') else (x['id'],))
            modelo = (papel == 'forma_ou_invocacao',*arquivos)
            x.update(familia=familia,papel=papel,modelo=modelo,cromo=ficha.get('pai') is not None,
                     mesma_peca=(*modelo,ficha.get('grafo'),x['metodo'],x['parte']),funcao=cr.funcao(x['metodo'],x['evidencia'],papel))
            achadas.append(x)
        unicas = cr.variantes(achadas)
        for x in achadas:
            if dono := x.get('igual_a'):
                dono.setdefault('iguais',[]).append(x['id'])
                x['ranking'] = dict(grupo=x['grupo'],posicao=None,motivo='mesmos arquivos de '+dono['id'])
        listas = {}
        for g in cr.GRUPOS:
            xs = sorted((x for x in unicas if x['grupo'] == g),key=cr.ordem_bruta)
            listas[g] = cr.diversificar(xs)
            for n,x in enumerate(xs,1):
                x['ranking'] = dict(grupo=g,bruto=n,sem_diversidade=None,posicao=None)
                if dona := x.get('irma_de'):
                    x['ranking']['motivo'] = f"outra peça do modelo de {dona['id']} {dona['parte']}"
                    dona.setdefault('irmas',[]).append(dict(id=x['id'],parte=x['parte'],pontos=x['pontos'],
                                                            localizacao=x['evidencia'].get('localizacao')))
            for n,x in enumerate((x for x in xs if 'irma_de' not in x),1):
                x['ranking']['sem_diversidade'] = n
            for n,x in enumerate(listas[g],1):
                x['ranking'].update(posicao=n,valor_diverso=x['valor_diverso'],motivo='no topo' if n <= top else 'abaixo do corte')

        def mostrar(x, inteiro):
            ev, ficha = x['evidencia'], fichas[x['id']]
            fragil = x['motivos']['analogia'] or x['motivos']['fragmentos']
            r = dict(id=x['id'],componente=f"{x['id']}#{x['metodo']}/{x['parte']}",parte=x['parte'],pontuacao=x['pontos'],
                     implementacao=x['metodo'],facetas=sorted(x['tags']),fonte=x['fonte'],classe='inferida',
                     confianca='hipótese por analogia' if x['motivos']['analogia'] else 'fragmento' if fragil else 'indício por nome ou medida',
                     motivos=x['motivos'],grupo=x['grupo'],restricoes=x['restricoes'],
                     faltam=[f"{k}: {v['detalhe']}" for k,v in x['restricoes'].items() if v['estado'] == 'falta'],
                     contribuicoes=x['contribuicoes'],funcao=x['funcao'],familia=x['familia'],papel=x['papel'],
                     evidencia={k:v for k,v in ev.items() if k not in ('ch','skin','cadeia','sistema')},ranking=x['ranking'],
                     expansao=dict(mesmos_arquivos=x.get('iguais',[]),outras_pecas=x.get('irmas',[])),
                     nome=ficha.get('nome'),raridade=ficha.get('raridade'),pai=ficha.get('pai'))
            if x['outras']:
                r['outras_acoes_medidas'] = sorted(x['outras'])
            if x['notas']:
                r['notas'] = x['notas']
            if ev.get('anm'):
                r['anm'] = ev['anm']
            if obs := _observacao(ev,patch,r['componente']):
                r['verificacao_visual'] = obs
            if inteiro:
                r['momento'] = _momento(db,r,ficha,amp)
            return r

        saida = {g:[mostrar(x,True) for x in listas[g][:top]] for g in cr.GRUPOS}
        totais = {g:dict(pecas=sum(x['grupo'] == g for x in achadas),pecas_distintas=sum(x['grupo'] == g for x in unicas),modelos=len(listas[g]),
                         skins=len({x['id'] for x in achadas if x['grupo'] == g}),mostrados=len(saida[g])) for g in cr.GRUPOS}
        por_id = defaultdict(list)
        if pecas:
            for x in sorted(achadas,key=lambda x:(cr.GRUPOS.index(x['grupo']),cr.ordem_bruta(x))):
                por_id[x['id']].append(mostrar(x,False))
    estado = ('expressao_desconhecida' if filtros['nao_resolvidos'] else 'ok' if saida['candidatos'] else
              'acao_sem_cobertura' if acao and not contagem['na_acao'] else 'sem_confirmacao' if achadas else 'sem_correspondencia')
    return dict(patch=patch,ranking='novo',objetivo=alvo,**saida,totais=totais,skins_candidatas=len({x['id'] for x in achadas}),
                estado=estado,filtros=filtros,exclusoes=dict(contagem['exclusoes']),examinadas=contagem['examinadas'],
                fontes=dict(contagem['fontes']),**(dict(pecas_por_id=dict(por_id),recusas=recusas) if pecas else {}),
                **(dict(ampliacao=amp.dominios) if amp is not None and amp.dominios else {}),
                limites='Pontos ordenam referências, não medem qualidade nem probabilidade. Pesos iguais, sem calibração. '
                        'Visibilidade é a estimada pelo grafo, sem oclusão.',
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


# Assinatura completa de agora -> a que gravou medidas idênticas. Vale para este conteúdo exato dos 18 fontes e do núcleo: outro byte
# em qualquer um dá outra assinatura e a medida é refeita. Só entra par provado, nunca por prefixo, data ou nome de arquivo.
# Desde e5dde95 mudaram só dois fontes, fora do que catalogo_partes.extrair alcança na árvore sintática (124 símbolos, todos iguais):
#   estudo.py    8127fc06c1f4324adbecdf2a3bab187185536a76cf16abd9e539b80d988a8233 -> 5b8acd2cf008036978332ff9e09c7ad87edd733e087d703256766c519a1ab471
#                comparações, retratos, réguas e a procedência das extrações. No primeiro par abaixo ainda era aeec2614f2d4cab53b7f54d40f693efc5c805af53ac4791cd2441391d125a9db.
#   base/cor.py  aab074b9b596af351cee495a8c43cc3cf8ca030065921e39a62c1f9408c134a4 -> 0647f434dc18c6c1866c76bd6dcc273765a7a2d246099af09223304732efa3a8
#                comparar, mostrar, comando e _no_catalogo.
EQUIVALENTES = {
    '9d99977e9730685c5ffa414bfdfb987c92a777c6af738e38a9be374b61fa610c': '0c50a9d82a830cd8f7cdb392eb45b767c28d1e59e3b3c080401a852313cf4730',
    'c6eb62505765f7b0a9c6d770d47a8e50fb8c0d9ae6b4e578531c463c697b4919': '0c50a9d82a830cd8f7cdb392eb45b767c28d1e59e3b3c080401a852313cf4730',
}


@lru_cache(1)
def _versao():
    # Tudo o que entra numa medida guardada. Mudou um, a medida é refeita.
    p = Path(__file__).parent
    fontes = ['catalogo_partes','estrutura','funcional','estudo','grafo','nomes','anatomia','medidas','arcos','deforma',
              'qualidade','esqueleto','transformacoes','malha','formatos','base/medir','base/cor','base/ver','referencias/animacoes']
    arquivos = [p/f'{x}.py' for x in fontes] + sorted(p.glob('forja_nucleo.*'))
    v = hashlib.sha256(b''.join(x.read_bytes() for x in arquivos)).hexdigest()
    return EQUIVALENTES.get(v,v)[:16] + ':'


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
    # Objetivos da busca que não são dimensão histórica usam a escala do ranking. A corrida continua a referência deles.
    padrao = ESCALAS.get(dimensao) or cr.OBJETIVOS[dimensao]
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
    if len(comuns) < (2 if dimensao in ('estrutura','sincronizacao','interacao','vfx') else 3):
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
        amp = _Ampliacao(db)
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
        return dict(patch=patch,registros=total,com_fonte=uniao,fontes=fontes,**(dict(ampliacao=amp.dominios) if amp.dominios else {}))


def registrar(cmd):
    cmd('catalogo', executar, 'descobrir componentes, comparar medidas e abrir referências',
        ('operacao',dict(choices=['buscar','detalhar','indexar','semelhantes','investigar','render','comparar','cobertura'])),
        ('--acoes',dict()), ('--incluir-equivalentes',dict(action='store_true')),
        ('--pecas',dict(action='store_true',help='incluir peças por ID, recusas e posições antes e depois da diversidade')),
        ('--ranking',dict(choices=['atual','novo'],default='atual',help='ordem da busca. novo separa confirmados, aproximações, incertos e só VFX')),
        ('--objetivo',dict(choices=list(dict.fromkeys(['geral',*cr.OBJETIVOS,*cr.APELIDOS])),
                           help='o que pontua na busca nova e o que guia a investigação. Sem ele, a busca infere dos filtros e a investigação usa movimento')),
        ('--sem-ampliacao',dict(action='store_true',help='ignorar os acervos integrais na busca, para comparar com o índice anterior')),
        ('--quadros',dict(help='quadros exatos do clipe em render, separados por vírgula')),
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
            r = buscar(' '.join(ids), pecas=a.pecas, ampliacao=not a.sem_ampliacao, **{k:getattr(a,k) for k in ('ranking','objetivo','id','localizacao','implementacao','comportamento','excluir','modo','top','acao')})
            # A busca nova leva a peça e o quadro. Sem confirmado, mostra as aproximações, já marcadas como tal.
            if a.miniaturas and a.ranking == 'novo':
                if itens := (r['candidatos'] or r['aproximacoes'])[:8]:
                    from .catalogo_visual import miniaturas
                    r['miniaturas'] = miniaturas(itens)
            elif a.miniaturas and r['candidatos']:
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
                           objetivo=a.objetivo or 'movimento',acoes=a.acoes or a.acao or 'idle,run,attack,spell',
                           incluir_equivalentes=a.incluir_equivalentes,excluir=a.excluir,top=a.top)
        elif op == 'semelhantes':
            r = semelhantes(ids[0],a.componente,a.acao or 'run',a.top)
        elif op == 'detalhar':
            r = detalhar(ids[0],a.componente,a.acao,a.cor)
        else:
            from .catalogo_visual import renderizar
            r = {} if a.sem_imagem else renderizar(ids,a.vistas,a.acao,a.foco,a.amostras,a.isolar,a.esqueleto,a.quadros)
            if op == 'comparar' and a.componente:
                r['comparacao'] = comparar(ids,a.componente,a.acao)
        print(json.dumps(r,ensure_ascii=False,allow_nan=False,indent=None if a.json else 2))
        if r.get('estado')=='indisponível' or r.get('falhas'):
            raise SystemExit(1)
    except (KeyError,ValueError,OSError,sqlite3.Error) as exc:
        raise SystemExit(str(exc)) from None
