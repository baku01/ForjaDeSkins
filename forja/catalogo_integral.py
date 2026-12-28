"""Acervo integral (`./f acervo`): todos os slots da base, seus vínculos e o lote retomável por domínio.

O inventário é consultado direto nas tabelas da base, sem cópia. No índice anexado ficam só o ponto de retomada
(`acervo_estado`) e o que a base não tem: recursos citados pelos BIN e ANM que nenhum grafo toca.
Movimento, forma e efeitos vêm de adaptadores com o mesmo contrato: VERSAO, preparar(db), indexar(db, slot), consultar(db, slot, **opcoes).
Um percentual de fase só tem sentido num relógio: `_relogio` fixa variante, ANM, fps e quadros, e cada domínio recebe esses quadros na unidade dele e é conferido.
"""
import hashlib
import importlib
import json
import os
import re
import shutil
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from . import catalogo, catalogo_disponibilidade, catalogo_recursos, estudo, formatos as fm, projeto
# Nomes históricos do acervo, inclusive as mesmas funções com cache.
from .catalogo_disponibilidade import LEGENDA, PROPRIEDADES, _d, _em_blocos, _mapa, _prova_do_bloco, _provas_da_forma, _provas_do_grafo
from .catalogo_recursos import (ALCANCE, SITUACAO, _ao_redor, _citacoes, _contem, _dicionario, _marca_dos_wads,
                                _orfaos, _raiz, _recurso, _situacao, _universo, _wad, _wad_em_dia)

ADAPTADORES = dict(movimento='acervo_movimento', forma='acervo_forma', vfx='acervo_vfx')
DOMINIOS = ('recursos', *ADAPTADORES)
SOB_PEDIDO = dict(deformacao='acervo_deformacao', linha_vfx='linha_vfx')      # só entram quando --dominios os cita. Sem domínio pedido, tudo segue em DOMINIOS
DEPENDE = dict(linha_vfx='vfx')                        # sai do índice do outro: sem ele não há o que indexar
OPCOES = ('clipe', 'osso', 'lado', 'inicio', 'fim', 'fase', 'componente')
GB = 1 << 30
MAX_RETORNO = 16384                                    # por slot e domínio: 15.329 retornos deste tamanho já seriam 240 MB
SEGUIDAS = 25                                          # falhas seguidas que suspendem um domínio
NAO_FEITO = {'falha', 'indisponivel', 'indisponível', 'sem_wad', 'bin_ausente', 'bin_ilegivel'}      # o adaptador devolveu dados, mas não mediu: fica para --repetir-falhas
# Estado que tira o slot do denominador, só quando a base confirma a ausência.
NAO_SE_APLICA = dict(sem_malha=lambda s: not s['tem_malha'], sem_grafo=lambda s: not s['grafo'], sem_rig=lambda s: not s['skl'], sem_animacao=lambda s: not s['anms'])

TABELAS = '''
create table if not exists idx.acervo_estado(ch text, skin integer, dominio text, versao text, situacao text, estado text,
    contagens text, erro text, segundos real, quando text, primary key(dominio,ch,skin)) without rowid;
create table if not exists idx.acervo_wads(wad text primary key, assinatura text, dados text);
create table if not exists idx.acervo_recursos(n integer primary key, hash text unique, caminho text);
create table if not exists idx.acervo_bins(n integer primary key, wad text, recurso integer, erro text, unique(wad,recurso));
create table if not exists idx.acervo_refs(bin integer, recurso integer, link integer, situacao integer, primary key(bin,recurso)) without rowid;
create index if not exists idx.acervo_refs_recurso on acervo_refs(recurso);
create table if not exists idx.acervo_orfaos(wad text, anm text, ch text, caminho text, bytes integer, conteudo text, primary key(wad,anm)) without rowid;
create index if not exists idx.acervo_orfaos_conteudo on acervo_orfaos(conteudo)
'''


# ------------------------------------------------------------------ sessão
@contextmanager
def _sessao(dominios=()):
    """-> (db, patch, módulos disponíveis, faltas). A base abre só para leitura; `idx` é o índice do catálogo."""
    with closing(catalogo._abrir()) as db:
        db.execute('pragma busy_timeout=60000')
        patch = catalogo._indice(db)
        with db:
            db.execute('begin')
            for t in TABELAS.split(';'):
                db.execute(t)
        modulos, faltas = {}, {}
        for d in dominios:
            try:
                m = RECURSOS if d == 'recursos' else importlib.import_module(f'{__package__}.{(ADAPTADORES | SOB_PEDIDO)[d]}')
                if ausentes := [x for x in ('VERSAO', 'preparar', 'indexar', 'consultar') if not hasattr(m, x)]:
                    raise ValueError('contrato incompleto, falta ' + ', '.join(ausentes))
                with db:
                    db.execute('begin')
                    if d in DEPENDE:                             # as tabelas do outro, mesmo vazias: ausente é 'nao_indexado', não erro de SQL
                        importlib.import_module(f'{__package__}.{ADAPTADORES[DEPENDE[d]]}').preparar(db)
                    m.preparar(db)
                modulos[d] = m
            except (Exception, SystemExit) as e:                 # módulo de outro dono: a falta aparece e o resto continua
                faltas[d] = f'{type(e).__name__}: {e}'[:300]
        yield db, patch, modulos, faltas


def _dominios(texto):
    ds = list(dict.fromkeys(x for x in re.split(r'[,\s]+', texto or '') if x)) or list(DOMINIOS)
    if fora := [d for d in ds if d not in DOMINIOS and d not in SOB_PEDIDO]:
        raise ValueError(f'domínio desconhecido: {", ".join(fora)}. Use {", ".join((*DOMINIOS, *SOB_PEDIDO))}')
    return sorted(ds, key=lambda d: d in SOB_PEDIDO)             # o vfx antes da linha_vfx, na ordem em que vierem


def _q(db, sql, *a):
    return [dict(r) for r in db.execute(sql, a)]


def _um(db, sql, *a):
    r = db.execute(sql, a).fetchone()
    return r[0] if r else None


def _slot(db, ref):
    m = re.fullmatch(r'([^/#:]+)/(\d+)', ref.lower())
    r = m and db.execute('select * from skins where ch=? and skin=?', (m[1], int(m[2]))).fetchone()
    if not r:
        raise ValueError(f'slot ausente da base: {ref}. Use personagem/número, como ahri/0')
    return dict(r)


def _slots(db, ids):
    """`ahri` vale todos os slots do personagem e `ahri/3`, um só. Sem ids, todos os da base. Ordem por WAD, para reaproveitar leituras."""
    r = {}
    for x in ids:
        if '/' in x:
            l = [_slot(db, x)]
        elif not (l := _q(db, 'select * from skins where ch=? order by skin', x.lower())):
            raise ValueError('personagem ausente da base: ' + x)
        r.update({(s['ch'], s['skin']): s for s in l})
    if ids:
        return list(r.values())
    return _q(db, 'select s.* from skins s join campeoes k using(ch) order by k.wad, s.ch<>k.wad, s.ch, s.skin')


def _id(r):
    return f"{r['ch']}/{r['skin']}"


def _corta(itens, limite):
    itens = list(itens)
    return dict(total=len(itens), mostrados=min(len(itens), limite), itens=itens[:limite])


def _procedencia(patch, *tabelas, cliente=False):
    return dict(patch=patch, base='base/dados/lol.sqlite, somente leitura', tabelas=list(tabelas),
                cliente='lido nesta consulta' if cliente else 'não lido nesta consulta')


# ------------------------------------------------------------------ recursos citados pelos BIN (domínio do núcleo)
def _marca(p):
    s = Path(p).stat()
    return f'{RECURSOS.VERSAO}:{s.st_size}:{s.st_mtime_ns}'


def _r_wad(db, wad):
    p = estudo.wad_catalogo(wad)
    return catalogo_recursos.abrir_wad(db, wad, p, _marca(p))


def _r_indexar(db, slot):
    wad = _um(db, 'select wad from campeoes where ch=?', slot['ch'])
    return catalogo_recursos.indexar(db, slot, wad, _r_wad(db, wad))


def _r_consultar(db, slot, limite=40, **_):
    wad = _um(db, 'select wad from campeoes where ch=?', slot['ch'])
    return catalogo_recursos.consultar(db, slot, wad, limite, _corta)


# As tabelas deste domínio nascem com as do núcleo.
RECURSOS = SimpleNamespace(VERSAO='1', preparar=lambda db: None, indexar=_r_indexar, consultar=_r_consultar)


# ------------------------------------------------------------------ inventário
def _denominadores(db):
    """Cada conta tem o seu total. Nenhum serve de denominador para outro."""
    s = dict(db.execute('''select count(*) slots, sum(tem_malha=1) slots_com_malha, sum(tem_malha=0) slots_sem_malha, sum(coalesce(grafo,'')<>'') slots_com_grafo,
        sum(coalesce(grafo,'')='') slots_sem_grafo, sum(chroma=1) cromas, sum(chroma=0) slots_nao_croma, sum(pai is not null) slots_com_pai,
        sum(id is not null) slots_com_id_de_skin, sum(nome is not null) slots_com_nome_no_cliente, sum(modificadores is not null) slots_com_modificador_de_pose,
        sum(grafo<>ch||'/'||skin) slots_com_grafo_de_outro_numero, count(distinct skl) skl, count(distinct skn) skn, count(distinct grafo) grafos_usados from skins''').fetchone())
    s['pares_skl_skn'] = _um(db, 'select count(*) from (select distinct skl,skn from skins where skl is not null and skn is not null)')
    s['trios_skl_skn_grafo'] = _um(db, 'select count(*) from (select distinct skl,skn,grafo from skins where skl is not null and skn is not null and grafo is not null)')
    g = dict(db.execute('select count(*) grafos, sum(definicoes) transicoes_definidas, sum(passagens) transicoes_com_clipe from grafos').fetchone())
    c = dict(db.execute("""select count(*) clipes, sum(tipo='Atomic') clipes_atomicos, sum(tipo<>'Atomic') clipes_compostos, sum(variacao<>'') clipes_com_variacao,
        sum(mascara is not null) clipes_com_mascara, sum(motor is not null) clipes_parametricos, sum(eventos) eventos from clipes""").fetchone())
    a = dict(db.execute('select count(*) anms_em_grafos, count(distinct conteudo) conteudos_de_anm, sum(legivel=0) anms_ausentes_do_wad from anms').fetchone())
    return dict(entidades=_um(db, 'select count(*) from campeoes'), **s, **g, transicoes_guardadas=_um(db, 'select count(*) from misturas'), **c,
                mascaras=_um(db, 'select count(*) from mascaras'), trilhas=_um(db, 'select count(*) from trilhas'), grupos_de_fase=_um(db, 'select count(*) from fases'), **a,
                conteudos_medidos=_um(db, 'select count(*) from medidas'), conteudos_aditivos=_um(db, 'select count(*) from medidas where aditivo=1'),
                clipes_em_trilha_aditiva=_um(db, 'select count(*) from clipes c join trilhas t using(grafo,trilha) where t.modo<>0'),
                slots_com_cor_medida=_um(db, 'select count(*) from cores'), slots_com_vfx_medido=_um(db, 'select count(*) from vfx_skins'),
                slots_com_forma_medida=_um(db, 'select count(*) from (select distinct ch,skin from cores_formas)'), formas_medidas=_um(db, 'select count(*) from cores_formas'))


CH = "substr({0},1,instr({0},'/')-1)"
_ADITIVO = '''from clipes c left join trilhas t on t.grafo=c.grafo and t.trilha=c.trilha left join anms a on a.anm=c.anm left join medidas m on m.conteudo=a.conteudo
    where t.modo<>0 or m.aditivo=1'''
_SEM = 'not exists(select 1 from clipes k where k.grafo={0} and k.clipe={1})'
PARTIDAS = {
    'slot sem grafo': "select ch,ch||'/'||skin origem,null alvo from skins where coalesce(grafo,'')=''",
    'slot sem malha no WAD': "select ch,ch||'/'||skin origem,coalesce(skn,'sem SKN no BIN') alvo from skins where tem_malha=0",
    'pai ausente': "select ch,ch||'/'||skin origem,ch||'/'||pai alvo from skins s where pai is not null and not exists(select 1 from skins p where p.ch=s.ch and p.skin=s.pai)",
    'grafo ausente': "select ch,ch||'/'||skin origem,grafo alvo from skins s where grafo is not null and not exists(select 1 from grafos g where g.grafo=s.grafo)",
    'grafo sem slot': 'select ch,grafo origem,null alvo from grafos g where not exists(select 1 from skins s where s.grafo=g.grafo)',
    'ANM ausente do WAD': f"select {CH.format('c.grafo')} ch,c.grafo||'#'||c.clipe origem,c.anm alvo from clipes c left join anms a on a.anm=c.anm where c.anm is not null and coalesce(a.legivel,0)=0",
    'filho ausente': f"select {CH.format('c.grafo')} ch,c.grafo||'#'||c.clipe origem,j.value alvo from clipes c,json_each(c.filhos) j where c.filhos is not null and {_SEM.format('c.grafo', 'j.value')}",
    **{f'{n} ausente': f"select {CH.format('c.grafo')} ch,c.grafo||'#'||c.clipe origem,c.{n} alvo from clipes c where c.{n} is not null and not exists(select 1 from {t} x where x.grafo=c.grafo and x.{n}=c.{n})"
       for n, t in (('mascara', 'mascaras'), ('trilha', 'trilhas'), ('fase', 'fases'))},
    'transição com ponta fora do grafo': f"select {CH.format('m.grafo')} ch,m.grafo origem,m.de||' > '||m.para alvo from misturas m where {_SEM.format('m.grafo', 'm.de')} or {_SEM.format('m.grafo', 'm.para')}",
    'evento de VFX em clipe fora do grafo': f"select e.ch,e.ch||'/'||e.skin origem,e.sistema||' em '||e.clipe alvo from vfx_eventos e join skins s using(ch,skin) where {_SEM.format('s.grafo', 'e.clipe')}",
    'recurso ausente do cliente': "select null ch,b.wad||':'||coalesce(o.caminho,o.hash) origem,coalesce(q.caminho,q.hash) alvo from idx.acervo_refs r join idx.acervo_bins b on b.n=r.bin join idx.acervo_recursos o on o.n=b.recurso join idx.acervo_recursos q on q.n=r.recurso where r.situacao=3",
}
_ORFAO = '''select o.ch,o.wad,o.anm,o.caminho,o.bytes,o.conteudo,(select min(a.anm) from anms a where a.conteudo=o.conteudo) mesmo_conteudo_de,
    exists(select 1 from idx.acervo_recursos q join idx.acervo_refs r on r.recurso=q.n where q.hash=o.anm) citado_em_bin from idx.acervo_orfaos o'''
LISTAS = {
    'entidades': 'select k.ch,k.wad,k.papel,k.jogavel,k.morfologia,k.ossos,(select count(*) from skins s where s.ch=k.ch) slots,(select count(*) from grafos g where g.ch=k.ch) grafos from campeoes k',
    'slots': 'select ch,skin,id,nome,chroma,pai,grafo,skl,skn,tem_malha from skins',
    'sem-malha': 'select ch,skin,grafo,skl,skn from skins where tem_malha=0',
    'sem-grafo': "select ch,skin,skl,skn,tem_malha from skins where coalesce(grafo,'')=''",
    'cromas': 'select ch,skin,nome,pai,grafo from skins where chroma=1',
    'formas': 'select ch,skin,forma,origem from cores_formas',
    'heranca': "select ch,skin,chroma,pai,grafo from skins where grafo<>ch||'/'||skin",
    'geometrias': "select min(ch) ch,skl,skn,count(*) slots,count(distinct ch) entidades from skins where skl is not null and skn is not null group by skl,skn",
    'grafos': '''select g.ch,g.grafo,g.clipes,g.anms,g.definicoes,(select count(*) from misturas m where m.grafo=g.grafo) guardadas,
        (select count(*) from skins s where s.grafo=g.grafo) slots,g.hash from grafos g''',
    'clipes': f"select {CH.format('grafo')} ch,grafo,clipe,tipo,categoria,variacao,anm,trilha,mascara,fase,motor from clipes",
    'variantes': f"select {CH.format('grafo')} ch,grafo,categoria,count(*) clipes,json_group_array(clipe) nomes from clipes where variacao<>'' group by grafo,categoria",
    'transicoes': f"select {CH.format('grafo')} ch,grafo,de,para,ms,passagem from misturas",
    'mascaras': f"select {CH.format('grafo')} ch,grafo,mascara,ossos,ativos,parciais from mascaras",
    'trilhas': f"select {CH.format('grafo')} ch,grafo,trilha,prioridade,modo,peso from trilhas",
    'aditivos': f"select {CH.format('c.grafo')} ch,c.grafo,c.clipe,c.trilha,t.modo modo_da_trilha,m.aditivo arquivo_aditivo,c.anm " + _ADITIVO,
    'orfaos': _ORFAO,
    'equivalencias': 'select min(ch) ch,conteudo,count(*) anms,count(distinct wad) wads,json_group_array(anm) quais from anms where conteudo is not null group by conteudo having count(*)>1',
    'partidas': ' union all '.join(f"select ch,'{n}' tipo,origem,alvo from ({s})" for n, s in PARTIDAS.items()),
    'falhas': "select ch,skin,dominio,versao,erro,quando from idx.acervo_estado where situacao='falha'",
}


def inventariar(lista=None, ids=(), limite=40, pular=0):
    """Totais do acervo ou, com `lista`, as linhas de um tipo. `ids` filtra por personagem."""
    with _sessao() as (db, patch, _, _):
        if lista:
            if lista not in LISTAS:
                raise ValueError('lista desconhecida. Use ' + ', '.join(LISTAS))
            sql, chs = f'select * from ({LISTAS[lista]})', [x.split('/')[0].lower() for x in ids]
            for ch in chs:
                if not _um(db, 'select 1 from campeoes where ch=?', ch):
                    raise ValueError('personagem ausente da base: ' + ch)
            if chs:
                sql += f" where ch in ({','.join('?' * len(chs))})"
            itens = _q(db, sql + ' limit ? offset ?', *chs, limite, pular)
            for x in itens:
                x.update({k: json.loads(x[k]) for k in ('nomes', 'quais') if k in x})
            r = dict(lista=lista, total=_um(db, f'select count(*) from ({sql})', *chs), pulados=pular, mostrados=len(itens), itens=itens, procedencia=_procedencia(patch))
            if lista in ('orfaos', 'partidas'):
                r['cobertura_de_recursos'] = _cob_wads(db)
            return r
        eq = dict(db.execute('''select count(*) conteudos_repetidos, sum(n) anms_envolvidos, sum(w>1) entre_wads from
            (select count(*) n,count(distinct wad) w from anms where conteudo is not null group by conteudo having count(*)>1)''').fetchone())
        lidos = _cob_wads(db)
        return dict(denominadores=_denominadores(db), papeis=dict(tuple(r) for r in db.execute('select papel,count(*) from campeoes group by 1')),
                    tipos_de_clipe=dict(tuple(r) for r in db.execute('select tipo,count(*) from clipes group by 1')),
                    origem_das_formas=dict(tuple(r) for r in db.execute('select origem,count(*) from cores_formas group by 1')),
                    equivalencias_de_anm=eq, referencias_partidas={n: _um(db, f'select count(*) from ({s})') if lidos['wads_lidos'] or 'idx.' not in s else None for n, s in PARTIDAS.items()},
                    orfaos=dict(db.execute(f'''select count(*) sem_grafo, coalesce(sum(citado_em_bin),0) citados_em_bin,
                        coalesce(sum(mesmo_conteudo_de is not null),0) com_conteudo_de_anm_em_grafo from ({_ORFAO})''').fetchone()) if lidos['wads_lidos'] else None,
                    cobertura_de_recursos=lidos, listas=list(LISTAS), procedencia=_procedencia(patch, 'campeoes', 'skins', 'grafos', 'clipes', 'misturas', 'anms', 'idx.acervo_*'),
                    incertezas=['Slot não equivale a skin comercial.', 'A base só lista ANM citado por grafo. Órfãos e recursos ausentes valem para os WAD já lidos no domínio recursos.',
                                'transicoes_definidas conta as herdadas do grafo 0, que a base não repete.', 'Transição com ponta fora do grafo é definição sem uso conhecido, não defeito provado.',
                                'As formas medidas são as que a medição de cor encontrou. O total de formas do jogo não é conhecido.'])


def _cob_wads(db):
    r = [json.loads(x[0])['anm'] for x in db.execute('select dados from idx.acervo_wads')]
    return dict(wads_lidos=len(r), wads=_um(db, 'select count(distinct wad) from campeoes'), sem_medida_de_orfaos=sum(x['estado'] != 'medido' for x in r))


# ------------------------------------------------------------------ validade do que está gravado
def _validade(db, modulos):
    """-> (assina(d, slot), vale(d, slot, versão gravada, quando), há WAD para conferir). A VERSAO sozinha não vê WAD trocado nem mudança no código que mede.

    O ponto dos adaptadores guarda `VERSAO|assinatura` do WAD, das curvas e dos fontes. `recursos` guarda só a VERSAO e confere `acervo_wads`.
    """
    dono = dict(tuple(r) for r in db.execute('select ch,wad from campeoes'))
    lidos = {r[0]: (r[1], r[2]) for r in db.execute('select wad,assinatura,dados from idx.acervo_wads')}
    curvas = catalogo.BANCO.with_name('curvas.sqlite')
    comum = [catalogo._versao(), f'{(e := curvas.stat()).st_size}:{e.st_mtime_ns}' if curvas.is_file() else None]
    codigo = {d: hashlib.sha256(Path(f).read_bytes()).hexdigest() for d, m in modulos.items() if (f := getattr(m, '__file__', None))}
    for d in codigo.keys() & DEPENDE.keys():                     # mudou quem faz o índice de baixo, mudou este
        codigo[d] += hashlib.sha256(Path(importlib.import_module(f'{__package__}.{ADAPTADORES[DEPENDE[d]]}').__file__).read_bytes()).hexdigest()

    @lru_cache(None)
    def marca(wad):
        try:
            return _marca(estudo.wad_catalogo(wad))
        except (KeyError, OSError, SystemExit):
            return None

    @lru_cache(None)
    def wad_em_dia(wad):
        return _wad_em_dia(lidos.get(wad), marca(wad))

    def assina(d, s):
        if d == 'recursos':
            return RECURSOS.VERSAO
        return f'{modulos[d].VERSAO}|' + hashlib.sha256(repr((marca(dono[s['ch']]), comum, codigo.get(d))).encode()).hexdigest()[:12]

    def vale(d, s, gravada, quando=None):
        """True: conferido. False: obsoleto. None: mesma VERSAO, mas sem o WAD para conferir; serve à consulta, não prova equivalência."""
        wad = dono[s['ch']]
        versao, assinada, _ = (gravada or '').partition('|')
        if versao != modulos[d].VERSAO:
            return False
        if marca(wad) is None:
            return None
        if d == 'recursos':
            # Falha ao abrir o WAD não deixa linha em acervo_wads: não é fonte trocada, e só --repetir-falhas tenta de novo.
            return wad not in lidos or wad_em_dia(wad)
        if assinada:                                                      # assinatura escrita e diferente é mudança provada: a data não a desmente
            return gravada == assina(d, s)
        # Linha de antes da assinatura: vale enquanto WAD, curvas e adaptador forem mais antigos que ela.
        arquivos = [Path(f) for f in (curvas, getattr(modulos[d], '__file__', None)) if f and Path(f).is_file()]
        novo = max(int(marca(wad).rsplit(':', 1)[1]) / 1e9, *(f.stat().st_mtime for f in arquivos), 0)
        return bool(quando) and novo <= time.mktime(time.strptime(quando[:19], '%Y-%m-%dT%H:%M:%S')) + 1
    return assina, vale, any(marca(w) for w in set(dono.values()))


# ------------------------------------------------------------------ cobertura
def _celulas(db, slots, modulos, faltas, dominios=DOMINIOS):
    """{(ch, skin): {domínio: célula}}. As de baixo custo vêm da base; as do lote, de `acervo_estado`."""
    v, (_, vale, _) = catalogo._versao(), _validade(db, modulos)
    geo = {r[0] for r in db.execute("select id from idx.detalhe where acao='' and chave>=? and chave<?", (v, v + '\x7f'))}
    cor, vfx = ({tuple(r) for r in db.execute(f'select ch,skin from {t}')} for t in ('cores', 'vfx_skins'))
    mov = {r[0]: r[1] for r in db.execute('''select c.grafo,count(*)=count(m.conteudo) from clipes c join anms a on a.anm=c.anm
        left join medidas m on m.conteudo=a.conteudo group by c.grafo''')}
    est = {(r['dominio'], r['ch'], r['skin']): r for r in db.execute('select ch,skin,dominio,versao,situacao,estado,quando from idx.acervo_estado')}
    saida = {}
    for s in slots:
        k = s['ch'], s['skin']
        tem = lambda sim, alvo=True: 'não se aplica' if not alvo else 'feito' if sim else 'falta'
        l = dict(inventario='feito', grafo=tem(True, s['grafo']), geometria=tem(_id(s) in geo, s['tem_malha']),
                 cinematica_base=tem(mov.get(s['grafo']), s['grafo'] and s['grafo'] in mov), cor_base=tem(k in cor, s['tem_malha']), vfx_base=tem(k in vfx))
        for d in dominios:
            r = est.get((d, *k))
            v = vale(d, s, r['versao'], r['quando']) if r is not None and d in modulos else True
            l[d] = ('indisponível' if d in faltas else 'falta') if r is None else 'desatualizado' if v is False else 'falha' if r['situacao'] == 'falha' else r['estado']
            if (confirma := NAO_SE_APLICA.get(l[d])):
                l[d] = f"não se aplica: {l[d]}" if confirma(s) else f"divergente da base: {l[d]}"
            elif v is None and l[d] != 'falha':
                l[d] = f'sem conferir: {l[d]}'
        saida[k] = l
    return saida


def _linhas_validas(db, slots, modulos, vale):
    return catalogo_disponibilidade.linhas_validas(db, slots, modulos, vale, DOMINIOS)


def _cob_acervo(db, slots, modulos, bons, situ):
    return catalogo_disponibilidade.contagens(db, slots, modulos, bons, situ, DOMINIOS)


def _disponibilidade(db, slots, modulos, bons, situ, patch):
    try:
        projeto.exigir_cliente(patch)
        cliente = None
    except (ValueError, OSError, SystemExit) as e:
        cliente = str(e)
    return catalogo_disponibilidade.disponibilidade(db, slots, modulos, bons, situ, cliente), cliente


def cobertura(ids=(), matriz=False, limite=40, pular=0, dominios=None):
    """Contagem por domínio, cada um com o seu denominador. `matriz` (ou ids) acrescenta uma linha por slot e, em `matriz.disponibilidade`, o que está medido de cada propriedade.

    De `dominios` só importam os de SOB_PEDIDO, que somam uma coluna e a conta própria em `sob_pedido`: os outros entram sempre."""
    a_mais = [d for d in (_dominios(dominios) if dominios else ()) if d in SOB_PEDIDO]
    with _sessao((*DOMINIOS, *a_mais)) as (db, patch, modulos, faltas):
        slots = _slots(db, ids)
        cel = _celulas(db, slots, modulos, faltas, (*DOMINIOS, *a_mais))
        dominios = {}
        for d in next(iter(cel.values())):
            c = Counter(l[d] for l in cel.values())
            alvo = len(cel) - sum(n for x, n in c.items() if x.startswith('não se aplica'))
            fora = sum(n for x, n in c.items() if x in ('falta', 'indisponível', 'falha', 'desatualizado') or x.startswith(('divergente', 'sem conferir')))
            dominios[d] = dict(denominador=alvo, cobertos=alvo - fora, sem_conferir=sum(n for x, n in c.items() if x.startswith('sem conferir')), percentual=round(100 * (alvo - fora) / alvo, 2) if alvo else None, celulas=dict(c))
        r = dict(slots=len(slots), dominios=dominios, indisponiveis=faltas, ha_wad_para_conferir=_validade(db, modulos)[2], versoes={d: m.VERSAO for d, m in modulos.items()},
                 tempo={x[0]: dict(slots=x[1], segundos=round(x[2], 2)) for x in db.execute('select dominio,count(*),sum(segundos) from idx.acervo_estado group by 1')},
                 cobertura_de_recursos=_cob_wads(db), procedencia=_procedencia(patch, 'skins', 'cores', 'vfx_skins', 'medidas', 'idx.detalhe', 'idx.acervo_estado'),
                 significado=dict(inventario='linha em skins', grafo='slot com grafo na base', geometria='repouso lido na versão atual das medidas, entre os slots com malha',
                                  cinematica_base='todos os ANM do grafo têm medida, feita com o esqueleto do primeiro dono do conteúdo', cor_base='amostra da base, entre os slots com malha',
                                  vfx_base='amostra da base', recursos='caminhos citados pelo BIN do slot e pelos BIN ligados', lote='nas demais colunas, a célula é o estado que o adaptador devolveu'))
        bons, situ = _linhas_validas(db, slots, modulos, _validade(db, modulos)[1])
        r['acervo'] = _cob_acervo(db, slots, modulos, bons, situ)
        if a_mais:
            r['sob_pedido'] = {d: (_cob_linha_vfx if d == 'linha_vfx' else modulos[d].cobertura)(db, slots) if d in modulos else dict(estado='indisponível', motivo=faltas[d]) for d in a_mais}
        if not ids:
            r['denominadores'] = _denominadores(db)
        if matriz or ids:
            linhas = list(cel.items())[pular:pular + limite]
            r['matriz'] = dict(total=len(cel), pulados=pular, mostrados=len(linhas), colunas=list(dominios), linhas={f'{k[0]}/{k[1]}': list(l.values()) for k, l in linhas})
            mapa, cliente = _disponibilidade(db, slots, modulos, bons, situ, patch)
            r['matriz']['disponibilidade'] = _mapa(mapa, situ, [k for k, _ in linhas], cliente)
        return r


def _com_vfx(db):
    from . import acervo_vfx
    return {tuple(r) for r in db.execute('select ch,skin from idx.acvfx_slot where versao=?', (acervo_vfx.VERSAO,))}


def _cob_linha_vfx(db, slots):
    """Os usos de efeito já indexados nestes slots. `usos` soma por slot; `unicos` conta cada uso uma vez. Slot sem vfx atual não pode ser indexado: é falta, não zero."""
    from . import linha_vfx
    quais, com, classes, n, soma = {(s['ch'], s['skin']) for s in slots}, _com_vfx(db), Counter(), Counter(), 0
    ids = []
    for r in db.execute('select id,ch,skin,versao,estado,contagens from idx.lvfx_slots'):
        if (r['ch'], r['skin']) in quais:
            atual = r['versao'] == linha_vfx.VERSAO
            n['atuais' if atual else 'desatualizados'] += 1
            if atual:
                x = json.loads(r['contagens'])
                ids.append(r['id'])
                soma += x['usos']
                classes.update(x['por_classe'])
    unicos = len({x[0] for x in _em_blocos(db, 'select distinct uso from idx.lvfx_tem where slot in ({})', ids)})
    return dict(versao=linha_vfx.VERSAO, slots=len(quais), indexados=n['atuais'], desatualizados=n['desatualizados'], faltam=len(quais) - n['atuais'] - n['desatualizados'], sem_vfx_atual=len(quais - com),
                usos=soma if ids else None, unicos=unicos if ids else None, por_classe=dict(classes) if ids else None)


# ------------------------------------------------------------------ lote
def amostra(db, n):
    """Escolha fixa que cobre primeiro cada traço raro (sem malha, sem grafo, croma, herança, aditivo, forma…) e depois os estratos."""
    adit = {r[0] for r in db.execute('select distinct c.grafo ' + _ADITIVO)}
    forma = {tuple(r) for r in db.execute('select distinct ch,skin from cores_formas')}
    vfx = {tuple(r) for r in db.execute('select ch,skin from vfx_skins')}
    papel = dict(tuple(r) for r in db.execute('select ch,papel from campeoes'))
    estratos = defaultdict(list)
    for s in _slots(db, ()):
        g = s['grafo']
        heranca = 'sem grafo' if not g else 'próprio' if g == _id(s) else 'do grafo 0' if g == s['ch'] + '/0' else 'de outro número'
        k = s['ch'], s['skin']
        estratos[papel[s['ch']], f"croma {s['chroma']}", f"malha {s['tem_malha']}", heranca, f"modificador {bool(s['modificadores'])}",
                 f'aditivo {g in adit}', f'forma {k in forma}', f'vfx medido {k in vfx}'].append(s)
    for l in estratos.values():
        l.sort(key=lambda s: hashlib.sha256(_id(s).encode()).digest())
    restam, tracos, r = dict(estratos), set(), []
    while len(r) < n and any(estratos.values()):
        restam = restam or {k: l for k, l in estratos.items() if l}
        k = max(restam, key=lambda k: (len(set(k) - tracos), len(estratos[k]), k))
        restam.pop(k)
        r.append(estratos[k].pop(0))
        tracos.update(k)
    return r, dict(estratos=len(estratos), estratos_cobertos=min(len(r), len(estratos)), tracos=len({t for k in estratos for t in k}), tracos_cobertos=len(tracos))


def _gravar_estado(db, s, d, versao, segundos, retorno=None, erro=None):
    db.execute('insert or replace into idx.acervo_estado values(?,?,?,?,?,?,?,?,?,?)',
               (s['ch'], s['skin'], d, versao, 'falha' if erro else 'feito', None if retorno is None else str(retorno.get('estado', 'sem estado')),
                None if retorno is None else json.dumps({k: v for k, v in retorno.items() if k != 'estado'}, ensure_ascii=False, allow_nan=False, separators=(',', ':')),
                erro, round(segundos, 4), time.strftime('%Y-%m-%dT%H:%M:%S')))


def _um_slot(db, d, m, s, versao, antes=0.):
    """Um domínio de um slot dentro da transação do bloco. Falha desfaz só o que ele gravou. `antes`: segundos já gastos no cálculo fora dela. -> erro ou None"""
    t = time.perf_counter() - antes
    db.execute('savepoint acervo')
    try:
        r = m.indexar(db, dict(s))
        if not db.in_transaction:
            raise RuntimeError(f'o adaptador {d} encerrou a transação do lote')
        if not isinstance(r, dict):
            raise ValueError(f'retorno {type(r).__name__}, esperado dict')
        if (n := len(json.dumps(r, ensure_ascii=False, allow_nan=False).encode())) > MAX_RETORNO:
            raise ValueError(f'retorno de {n} bytes, acima de {MAX_RETORNO}: contagens devem ser compactas')
        erro = None
        if r.get('estado') in NAO_FEITO:
            erro = f"{r['estado']}: {r.get('motivo') or r.get('erro') or r.get('lacunas') or 'sem motivo'}"[:300]
        _gravar_estado(db, s, d, versao, time.perf_counter() - t, r, erro)
    except (Exception, SystemExit) as e:
        if not db.in_transaction or isinstance(e, sqlite3.OperationalError) and re.search('locked|full|disk|readonly', str(e)):
            raise RuntimeError(f'{d} em {_id(s)}: {e}') from e       # não é defeito do slot: para o lote sem marcar falha
        db.execute('rollback to acervo')
        erro = f'{type(e).__name__}: {e}'[:300]
        _gravar_estado(db, s, d, versao, time.perf_counter() - t, erro=erro)
    db.execute('release acervo')
    return erro


def indexar(ids=(), todos=False, limite=None, dominios=None, repetir_falhas=False, bloco=25, piso_gb=5., teto_gb=2., aviso=None):
    """Lote retomável. Sem ids nem `todos`, usa a amostra fixa. Pula o que já está feito com a VERSAO e as fontes atuais do domínio.

    `limite` é o tamanho da amostra ou, com ids e `todos`, quantos slots pendentes entram nesta rodada.
    """
    if limite is not None and limite < 1 or bloco < 1:
        raise ValueError('limite e bloco precisam ser positivos')
    if ids and todos:
        raise ValueError('use IDs ou --todos, não os dois')
    with _sessao(_dominios(dominios)) as (db, patch, modulos, faltas):
        projeto.exigir_cliente(patch)
        for d in [d for d in modulos if hasattr(modulos[d], 'impedimento')]:                  # sem o medidor, é o domínio que falta, não cada slot que falha
            if motivo := modulos[d].impedimento():
                faltas[d] = motivo
                modulos.pop(d)
        extra = {}
        if ids or todos:
            slots = _slots(db, ids)
        elif repetir_falhas:
            slots = [_slot(db, f'{r[0]}/{r[1]}') for r in db.execute("select distinct ch,skin from idx.acervo_estado where situacao='falha' order by ch,skin")]
        else:
            slots, extra['amostra'] = amostra(db, limite or 24)
            limite = None
        estado = {(r[0], r[1], r[2]): (r[3], r[4], r[5]) for r in db.execute('select dominio,ch,skin,versao,situacao,quando from idx.acervo_estado')}
        assina, vale, _ = _validade(db, modulos)
        fila, prontos, puladas, sem_conferir, esperam = [], 0, 0, 0, Counter()
        com_vfx = _com_vfx(db) if 'linha_vfx' in modulos and 'vfx' not in modulos else None
        for s in slots:
            falta = []
            for d, m in modulos.items():
                if d == 'linha_vfx' and com_vfx is not None and (s['ch'], s['skin']) not in com_vfx:      # não é falha do slot: marcada, ela sobreviveria ao vfx chegar
                    esperam[d] += 1
                    continue
                versao, sit, quando = estado.get((d, s['ch'], s['skin']), (None, None, None))
                v = vale(d, s, versao, quando)
                if v is False or sit == 'falha' and repetir_falhas:
                    falta.append(d)
                elif sit == 'falha':
                    puladas += 1
                elif v is None:                                            # sem o WAD, refazer só trocaria o que há por uma falha
                    sem_conferir += 1
                else:
                    prontos += 1
            if falta:
                fila.append((s, falta))
        pendentes, fila = len(fila), fila[:limite]
        arq = catalogo.arquivo_idx(db)
        tamanho = lambda: arq.stat().st_size if arq.is_file() else 0
        antes, t0 = tamanho(), time.perf_counter()
        feitos, falhas, seguidas, suspensos, parada, i, dito = Counter(), {}, Counter(), {}, None, 0, t0
        jogo, prova = None, 'não verificado: nada a fazer'
        while i < len(fila) and len(suspensos) < len(modulos):
            jogo, prova = projeto.partida_em_curso()
            livre = shutil.disk_usage(arq.parent).free
            if jogo is not False:
                parada = f"{'partida aberta' if jogo else 'não deu para saber se há partida'}: {prova}"
            elif livre < piso_gb * GB:
                parada = f'disco com {livre / GB:.1f} GiB livres, piso de {piso_gb:g}'
            elif tamanho() - antes > teto_gb * GB:
                parada = f'o índice cresceu mais de {teto_gb:g} GiB nesta rodada'
            if parada:
                break
            fim, parcial, custo = i, [], {}
            seg, sus = Counter(seguidas), dict(suspensos)
            try:
                for d in [d for d in fila[i][1] if d not in sus and hasattr(modulos[d], 'calcular')]:      # minutos por slot: calcula antes, com o índice livre
                    t = time.perf_counter()
                    modulos[d].calcular(db, dict(fila[i][0]))
                    custo[d] = time.perf_counter() - t
                t = time.perf_counter()
                db.execute('begin immediate')
                # Bloco curto também no tempo: outra sessão do catálogo espera 5 s pela escrita.
                while fim < len(fila) and fim - i < (1 if custo else bloco) and time.perf_counter() - t < 2:
                    s, ds = fila[fim]
                    for d in ds:
                        if d in sus:
                            continue
                        erro = _um_slot(db, d, modulos[d], s, assina(d, s), custo.get(d, 0.))
                        parcial.append((d, _id(s), erro))
                        seg[d] = seg[d] + 1 if erro else 0
                        if seg[d] >= SEGUIDAS:
                            sus[d] = f'{SEGUIDAS} falhas seguidas, a última: {erro}'
                    fim += 1
                db.commit()
            except (KeyboardInterrupt, RuntimeError, sqlite3.Error) as e:
                db.rollback()                                             # o bloco inteiro volta; os anteriores ficam
                parada = 'interrompido' if isinstance(e, KeyboardInterrupt) else str(e)
                break
            i, seguidas, suspensos = fim, seg, sus
            for d, ref, erro in parcial:
                if erro:
                    falhas[f'{ref}:{d}'] = erro
                else:
                    feitos[d] += 1
            if aviso and time.perf_counter() - dito > 10:
                dito = time.perf_counter()
                aviso(f'{i}/{len(fila)} slots, {len(falhas)} falhas, {dito - t0:.0f} s, +{(tamanho() - antes) / 1e6:.1f} MB')
        s, cresceu = time.perf_counter() - t0, tamanho() - antes
        r = dict(selecionados=len(slots), pendentes_antes=pendentes, processados=i, restam=pendentes - i, feitos=dict(feitos), prontos_antes=prontos, sem_conferir=sem_conferir,
                 falhas_puladas=puladas, esperam={d: dict(slots=n, motivo=f'sem {DEPENDE[d]} atual no índice: ./f acervo indexar --dominios {DEPENDE[d]},{d}') for d, n in esperam.items()}, total_de_falhas=len(falhas), falhas=dict(list(falhas.items())[:40]), indisponiveis=faltas, suspensos=suspensos, parada=parada,
                 segundos=round(s, 2), bytes_acrescentados=cresceu, indice_bytes=tamanho(), livre_gib=round(shutil.disk_usage(arq.parent).free / GB, 2),
                 jogo=dict(estado={True: 'aberto', False: 'fechado', None: 'não verificado'}[jogo], prova=prova), versoes={d: m.VERSAO for d, m in modulos.items()}, patch=patch, **extra)
        if i:
            r['projecao_linear_do_que_resta'] = dict(segundos=round(s / i * (pendentes - i)), bytes=int(cresceu / i * (pendentes - i)), aviso='slots que repetem arquivos já lidos custam menos')
        return r


# ------------------------------------------------------------------ ficha
def _clipes(db, grafo):
    """Clipes do grafo com trilha, conteúdo e medida, mais o caminho inverso (quem toca quem)."""
    r = {x['clipe']: x for x in _q(db, '''select c.*,t.modo modo_da_trilha,t.prioridade,a.arquivo,a.pasta,a.conteudo,a.legivel,m.n quadros,m.fps,m.s segundos,m.ciclo,
        m.aditivo arquivo_aditivo,m.ch||'/'||m.skin medido_em,m.skl skl_da_medida from clipes c left join trilhas t on t.grafo=c.grafo and t.trilha=c.trilha
        left join anms a on a.anm=c.anm left join medidas m on m.conteudo=a.conteudo where c.grafo=? order by c.rowid''', grafo)}
    for x in r.values():
        x.pop('grafo')
        x['filhos'], x['pares'], x['tocado_por'] = json.loads(x['filhos'] or '[]'), json.loads(x['pares'] or '[]'), []
    for n, x in r.items():
        for f in dict.fromkeys(x['filhos']):
            if f in r:
                r[f]['tocado_por'].append(n)
    return r


def _alcanca(clipes, nome, campo):
    """Fecho transitivo por `filhos` ou `tocado_por`, sem repetir em ciclos."""
    vistos, fila = {}, list(clipes[nome][campo])
    while fila:
        x = fila.pop(0)
        if x in clipes and x not in vistos and x != nome:
            vistos[x] = 1
            fila += clipes[x][campo]
    return list(vistos)


def _acha_clipes(clipes, pedido):
    p = pedido.lower()
    for teste in (lambda n, x: n.lower() == p, lambda n, x: (x['arquivo'] or '').lower() == p, lambda n, x: x['categoria'] == (catalogo._categoria(p) or p)):
        if r := [n for n, x in clipes.items() if teste(n, x)]:
            return r
    raise ValueError(f'clipe {pedido!r} ausente do grafo')


def _transicoes(db, grafo):
    """(linhas, certeza). A base omite do grafo N a transição igual à do grafo 0 e só guarda o total."""
    g = db.execute('select * from grafos where grafo=?', (grafo,)).fetchone()
    proprias = [x | dict(origem='própria') for x in _q(db, 'select de,para,ms,passagem from misturas where grafo=?', grafo)]
    faltam = (g['definicoes'] or 0) - len(proprias)
    if not faltam:
        return proprias, 'todas as definições do grafo estão guardadas'
    tem = {(x['de'], x['para']) for x in proprias}
    base = [x for x in _q(db, 'select de,para,ms,passagem from misturas where grafo=?', g['ch'] + '/0') if (x['de'], x['para']) not in tem]
    certo = len(base) == faltam
    return (proprias + [x | dict(origem='igual à do grafo 0' if certo else 'possível, do grafo 0') for x in base],
            f'{faltam} iguais às do grafo 0, identificadas' if certo else f'{faltam} iguais às do grafo 0 entre {len(base)} candidatas: a base não diz quais')


def _estados(db, slot):
    r = {}
    for x in db.execute('select * from idx.acervo_estado where ch=? and skin=?', (slot['ch'], slot['skin'])):
        r[x['dominio']] = {k: x[k] for k in ('versao', 'situacao', 'estado', 'erro', 'quando') if x[k] is not None} | dict(contagens=json.loads(x['contagens'] or '{}'))
    return r


def _relogio(db, slot, clipe, lado=None, fase=None, inicio=None, fim=None, pedido=''):
    """-> (relógio, resposta de fase_visual, lacunas). Um só detector escolhe a variante e os quadros; os domínios recebem estes quadros.

    A fração é da fase: 35% a 65% do apoio, não do clipe. Sem o ANM local, valem as curvas da base, com o detector do tornozelo.
    """
    from .decisao import fase_visual
    faltas, r = [], None
    janela = (0. if inicio is None else float(inicio), 1. if fim is None else float(fim))
    for so_base in (False, True):
        try:
            r = fase_visual.consultar_catalogo(_id(slot), clipe, lado or 'esquerdo', fase or 'clipe', janela, None, None, None, 3, None, pedido, so_base)
            break
        except (Exception, SystemExit) as e:
            faltas.append(f"relógio {'pelas curvas da base' if so_base else 'pelo ANM local'}: {str(e)[:200] or type(e).__name__}")
    if r is None:
        return None, None, faltas
    a = r['atual']
    if a['estado'] != 'ok':
        return None, r, faltas + [f"relógio: {a['estado']} em {a.get('folha') or a['clipe']}"]
    folha = a.get('folha') or a['clipe']
    x = db.execute('select c.anm,a.conteudo,m.n from clipes c left join anms a on a.anm=c.anm left join medidas m on m.conteudo=a.conteudo where c.grafo=? and c.clipe=?', (slot['grafo'], folha)).fetchone()
    if not x or not x['n'] or a.get('conteudo') not in (None, x['conteudo']):
        return None, r, faltas + [f'relógio: a variante {folha} não casa com o grafo do slot na base']
    if len(faltas) == 0:
        try:
            anm = fm.Wad(estudo.wad_catalogo(_um(db, 'select wad from campeoes where ch=?', slot['ch']))).ler(int(x['anm'], 16))
        except (KeyError, OSError, ValueError, SystemExit):
            anm = None
        if anm is not None and hashlib.blake2b(anm, digest_size=8).hexdigest() != x['conteudo']:
            return None, r, [f"relógio: o ANM local de {folha} não é o do catálogo. As medidas da base não valem para ele"]
    quadros = [w['frames'] for w in a['janelas']]
    trechos = []
    for q in quadros:                                                    # a volta ao começo do ciclo parte a janela em dois trechos
        cortes = [0, *(i for i in range(1, len(q)) if q[i] != q[i - 1] + 1), len(q)]
        trechos += [[q[i], q[j - 1]] for i, j in zip(cortes, cortes[1:])]
    return dict(clipe_pedido=clipe, folha=folha, anm=x['anm'], conteudo=x['conteudo'], sha256=a.get('sha256'), fps=a['fps'], quadros_do_clipe=x['n'], fase=fase or 'clipe', janela=list(janela),
                unidade_da_janela='fração da fase' if (fase or 'clipe') != 'clipe' else 'fração do clipe', detector=a['detector'],
                ocorrencias=[dict(evento=w['evento'], quadros=w['frames'], ms=w['ms']) for w in a['janelas']], trechos=trechos,
                fonte='curvas.sqlite' if faltas else 'ANM do cliente'), r, faltas


def _diverge(rel, fps, quadros, n=None):
    r = []
    if fps is None or abs(fps - rel['fps']) > .05:
        r.append(f"fps {fps}, relógio {rel['fps']}")
    if [list(q) for q in quadros] != rel['trechos']:
        r.append(f"quadros {quadros}, relógio {rel['trechos']}")
    if n not in (None, rel['quadros_do_clipe']):
        r.append(f"clipe de {n} quadros, relógio {rel['quadros_do_clipe']}")
    return r


def _partir(a, b, n):
    return [[a, b]] if a <= b else [[a, n - 1], [0, b]]


def _no_relogio(db, d, m, slot, rel, livres):
    """Consulta um domínio no trecho do relógio. -> (resposta, divergências). Fração da fase, fração do clipe e quadro não se confundem."""
    slot, n = dict(slot), rel['quadros_do_clipe']
    if d == 'movimento':
        r = m.consultar(db, slot, clipe=rel['folha'], fase=rel['fase'], inicio=rel['janela'][0], fim=rel['janela'][1], **livres)
        if livres.get('osso') and r.get('estado') != 'osso_ausente' and 'pecas_com_o_osso' not in r:
            return r, ['sem o modelo local, o osso não foi isolado']
        x = next((x for x in r.get('folhas') or (r['variantes'] if isinstance(r.get('variantes'), list) else []) if x['anm'] == rel['anm']), None)
        if x is None:
            return r, [f"o ANM do relógio não foi medido (estado {r.get('estado')})"]
        if x.get('conteudo_confere') is False or x.get('conteudo') not in (None, rel['conteudo']):
            return r, ['o ANM local não é o do catálogo (conteudo_confere)']
        r = {k: v for k, v in r.items() if k not in ('folhas', 'variantes')} | dict(folha=x)
        c = x.get('curva_da_base')
        if x.get('intervalos') is None and not c:
            return r, [f"trecho não medido (estado {x.get('estado')})"]
        pares = [i['quadros'] for i in x['intervalos'] if i['n'] > 1] if x.get('intervalos') is not None else [[w['frames'][0], w['frames'][-1]] for w in c['janelas']]
        # No ciclo fechado o último quadro repete o primeiro: a volta passa de n-2 a 0.
        volta = max((q for w in rel['ocorrencias'] for q, z in zip(w['quadros'], w['quadros'][1:]) if z < q), default=n - 1)
        return r, _diverge(rel, x['fps'] if x.get('intervalos') is not None else c['fps'], [t for a, b in pares for t in _partir(a, b, volta + 1)], x.get('quadros'))
    if d == 'forma':
        r, clipes, div = None, [], []
        for a, b in rel['trechos']:
            z = m.consultar(db, slot, clipe=rel['folha'], inicio=a / (n - 1), fim=b / (n - 1), **livres)
            r, c = r or z, (z.get('detalhe') or {}).get('clipe') or {}
            if c.get('anm') != rel['anm'] or not c.get('janela'):
                return r, [f"o ANM do relógio não foi medido: {c.get('lacuna') or (z.get('lacunas') or {}).get('detalhe') or z.get('estado')}"]
            clipes.append(c)
        div = _diverge(rel, clipes[0]['janela']['fps'], [c['janela']['quadros'] for c in clipes], clipes[0]['janela']['quadros_do_clipe'])
        return r | dict(detalhe=r['detalhe'] | dict(clipe=clipes)), div
    if d == 'vfx':
        zs = [m.consultar(db, slot, clipe=rel['folha'], quadro_inicio=a, quadro_fim=b, **livres) for a, b in rel['trechos']]
        fs = [next((f for f in (z.get('condicoes') or {}).get('folhas') or [] if str(f.get('clipe')).lower() == rel['folha'].lower()), None) for z in zs]
        if None in fs:
            return zs[0], [f"a variante do relógio não foi lida (estado {zs[0].get('estado')})"]
        # O mesmo nome de clipe pode apontar outro ANM no grafo lido pelo índice: nome igual não é prova.
        if outros := sorted({str(f.get('anm')) for f in fs if f.get('anm') != rel['anm']}):
            return zs[0], [f"ANM {', '.join(outros)}, relógio {rel['anm']}"]
        if any((z.get('origem') or {}).get('arquivo_igual_ao_indexado') is False for z in zs):
            return zs[0], ['o WAD mudou depois de indexado: o grafo e os efeitos lidos não são os do ANM medido']
        lidos = [[round(x) for x in t] for f in fs for t in (f.get('janela') or {}).get('trechos') or []]
        r = dict(trechos=[dict(quadros=t, resposta=z) for t, z in zip(rel['trechos'], zs)])
        fps = fs[0].get('fps')
        if fps and abs(fps - rel['fps']) > .05 and fs[0].get('fps_de') != 'grafo':
            r['aviso'] = f"o domínio supôs {fps:g} fps e o ANM tem {rel['fps']:g}: os quadros são os mesmos, mas o fim calculado de efeito sem fim escrito pode errar"
            fps = rel['fps']
        return r, _diverge(rel, fps, lidos, fs[0].get('quadros'))
    if d == 'linha_vfx':
        r = m.consultar(db, slot, clipe=rel['folha'], trechos=rel['trechos'], **livres)
        c = next((c for c in r.get('clipes') or [] if c.get('anm') == rel['anm'] and c['estado'] == 'ok'), None)
        return r, [f"a linha do tempo não foi lida: {r.get('motivo') or r.get('estado')}"] if c is None else _diverge(rel, c['relogio']['fps'], [[round(q) for q in t] for t in c['trechos']], c['relogio']['quadros'])
    if d == 'deformacao':
        r = m.consultar(db, slot, clipe=rel['folha'], trechos=rel['trechos'], **livres)
        c = next((c for c in r.get('clipes') or [] if c.get('conteudo') == rel['conteudo'] and c['estado'] == 'medido'), None)
        return r, [f"o ANM do relógio não foi medido (estado {r.get('estado')})"] if c is None else _diverge(rel, c['fps'], r['trechos'], c['quadros'])
    return m.consultar(db, slot, **livres), []


def _consultas(db, slot, modulos, faltas, opcoes):
    """-> ({domínio: resposta}, relógio). Com fase ou janela, todos no mesmo relógio; o que divergir é descartado, não aproximado."""
    est, vale = _estados(db, slot), _validade(db, modulos)[1]
    r = {d: dict(indice=est.get(d, 'falta'), consulta=dict(estado='indisponível', motivo=m)) for d, m in faltas.items()}
    o, rel, motivo = {k: v for k, v in opcoes.items() if v is not None}, None, None
    recorta = any(k in o for k in ('fase', 'inicio', 'fim'))
    if recorta:
        if 'clipe' not in o:
            raise ValueError('fase, inicio e fim exigem --clipe')
        rel, _, motivo = _relogio(db, slot, *(o.get(k) for k in ('clipe', 'lado', 'fase', 'inicio', 'fim')))
    for d, m in modulos.items():
        extra = {}
        try:
            if not recorta or d == 'recursos':
                x = m.consultar(db, dict(slot), **o)
                if d == 'movimento' and o.get('osso') and x.get('estado') in ('ok', 'sem_modelo') and 'pecas_com_o_osso' not in x:
                    x = dict(estado='descartado', motivo=['sem o modelo local, o osso não foi isolado: a resposta seria do corpo todo'])
            elif rel is None:
                x = dict(estado='sem relógio', motivo=motivo)
            else:
                x, div = _no_relogio(db, d, m, slot, rel, {k: o[k] for k in ('osso', 'lado', 'componente', *(('regiao', 'parametro', 'detalhe', 'limite', 'pular') if d in SOB_PEDIDO else ())) if k in o})
                extra['relogio'] = 'conferido'
                if div:
                    x, extra['relogio'] = dict(estado='descartado', motivo=div), 'divergente'
            json.dumps(x, allow_nan=False)
        except (Exception, SystemExit) as e:
            x = dict(estado='falha', erro=f'{type(e).__name__}: {e}'[:300])
        i = est.get(d)
        r[d] = dict(indice='falta' if not i else i | dict(versao=i['versao'].partition('|')[0], atual=vale(d, slot, i['versao'], i.get('quando'))), consulta=x, **extra)
    return r, rel or (dict(estado='indisponível', motivo=motivo) if recorta else None)


def _pecas(db, slot, componente=None, osso=None):
    v = catalogo._versao()
    l = db.execute("select dados from idx.detalhe where id=? and acao='' and chave>=? and chave<?", (_id(slot), v, v + '\x7f')).fetchone()
    if not l:
        return None
    return [{k: p.get(k) for k in ('ossos', 'ancora', 'localizacao', 'hierarquia', 'submalhas', 'assinatura')} for p in json.loads(l[0])
            if catalogo._combina(p, componente) and (not osso or osso.lower() in [o.lower() for o in p['ossos']])]


def _parentes(db, slot, limite):
    """Os dois sentidos: de quem o slot depende e quem usa os mesmos arquivos."""
    ch, n = slot['ch'], slot['skin']
    mesmos = lambda onde, *a: _corta([_id(r) for r in db.execute(f'select ch,skin from skins where {onde} and not (ch=? and skin=?) order by ch<>?,ch,skin', (*a, ch, n, ch))], limite)
    dono = dict(db.execute('select * from campeoes where ch=?', (ch,)).fetchone())
    r = dict(entidade={k: dono[k] for k in ('ch', 'wad', 'papel', 'jogavel', 'morfologia', 'apendices', 'ossos', 'locomocao')},
             pai=None if slot['pai'] is None else f"{ch}/{slot['pai']}", filhos=mesmos('ch=? and pai=?', ch, n),
             entidades_no_mesmo_wad=[x[0] for x in db.execute('select ch from campeoes where wad=? and ch<>? order by ch', (dono['wad'], ch))],
             formas_medidas=_q(db, 'select forma,origem from cores_formas where ch=? and skin=?', ch, n))
    for k in ('grafo', 'skl', 'skn'):
        r['mesmo_' + k] = mesmos(f'{k}=?', slot[k]) if slot[k] else None
    par = ch[5:] if ch.startswith('jade_') else 'jade_' + ch
    if _um(db, 'select 1 from campeoes where ch=?', par):
        r['correspondente_por_nome'] = dict(ch=par, certeza='hipótese pelo prefixo jade_')
    return r


def _partidas_do(db, slot):
    r = {}
    for n, sql in PARTIDAS.items():
        if n in ('grafo sem slot', 'recurso ausente do cliente'):
            continue
        # A transição pertence ao grafo; as demais origens citam o slot ou grafo#clipe.
        l = db.execute(f"select origem,alvo from ({sql}) where ch=? and (origem in (?,?) or origem like ?)", (slot['ch'], _id(slot), slot['grafo'], (slot['grafo'] or '-') + '#%')).fetchall()
        if n in ('slot sem grafo', 'slot sem malha no WAD', 'pai ausente', 'grafo ausente', 'evento de VFX em clipe fora do grafo'):
            l = [x for x in l if x[0] == _id(slot)]
        elif n == 'transição com ponta fora do grafo':
            l = [x for x in l if x[0] == slot['grafo']]
        if l:
            r[n] = dict(total=len(l), exemplos=[x[1] for x in l[:5]])
    return r


def _aditivo(x):
    return bool(x['modo_da_trilha'] or x['arquivo_aditivo'])


def ficha(ref, dominios=None, limite=40, **opcoes):
    """Tudo o que se sabe de um slot. opcoes: clipe, osso, lado, inicio, fim, fase, componente, repassadas aos adaptadores."""
    with _sessao(_dominios(dominios)) as (db, patch, modulos, faltas):
        slot = _slot(db, ref)
        g = slot['grafo']
        inc = ['A cinemática da base foi medida com o esqueleto do primeiro dono de cada ANM.']
        r = dict(id=_id(slot), slot=slot, vinculos=_parentes(db, slot, limite), referencias_partidas=_partidas_do(db, slot))
        if g:
            clipes = _clipes(db, g)
            cat = defaultdict(list)
            for n, x in clipes.items():
                cat[x['categoria']].append(n)
            trans, certeza = _transicoes(db, g)
            r['grafo'] = dict(db.execute('select * from grafos where grafo=?', (g,)).fetchone()) | dict(
                origem='próprio' if g == _id(slot) else 'de outro número', tipos=Counter(x['tipo'] for x in clipes.values()), por_categoria=dict(cat),
                aditivos=[n for n, x in clipes.items() if _aditivo(x)], transicoes=dict(guardadas=sum(x['origem'] == 'própria' for x in trans), certeza=certeza),
                mascaras=_q(db, 'select mascara,ossos,ativos,parciais from mascaras where grafo=?', g), trilhas=_q(db, 'select trilha,prioridade,modo,peso from trilhas where grafo=?', g),
                grupos_de_fase=[x[0] for x in db.execute('select fase from fases where grafo=?', (g,))])
            div = [n for n, x in clipes.items() if x['anm'] and bool(x['modo_da_trilha']) != bool(x['arquivo_aditivo'])]
            if div:
                inc.append(f'Trilha e arquivo discordam sobre ser aditivo em {len(div)} clipes: ' + ', '.join(div[:5]))
            if 'possível' in {x['origem'].split(',')[0] for x in trans}:
                inc.append('Transições: ' + certeza + '.')
            if opcoes.get('clipe'):
                r['clipes'] = {}
                for n in _acha_clipes(clipes, opcoes['clipe'])[:limite]:
                    x = dict(clipes[n], folhas=[f for f in _alcanca(clipes, n, 'filhos') if clipes[f]['anm']], aditivo=_aditivo(clipes[n]), acima=_alcanca(clipes, n, 'tocado_por'))
                    if x['conteudo']:
                        x['medida_no_mesmo_esqueleto'] = x['skl_da_medida'] == slot['skl']
                        x['mesmo_conteudo'] = _corta([y[0] for y in db.execute('select anm from anms where conteudo=? and anm<>?', (x['conteudo'], x['anm']))], limite)
                    x['entra_de'] = _corta([t for t in trans if t['para'] == n], limite)
                    x['sai_para'] = _corta([t for t in trans if t['de'] == n], limite)
                    x['vfx'] = _q(db, 'select sistema,quadro,ate,osso,laco,papel from vfx_eventos where ch=? and skin=? and clipe=?', slot['ch'], slot['skin'], n)
                    r['clipes'][n] = x
        elif opcoes.get('clipe'):
            raise ValueError(f'{_id(slot)} não tem grafo, logo não tem clipes')
        pecas = _pecas(db, slot, opcoes.get('componente'), opcoes.get('osso'))
        if pecas is None:
            inc.append('Peças do repouso não indexadas na versão atual das medidas.' if slot['tem_malha'] else 'Slot sem malha: não há peças a medir.')
        else:
            if opcoes.get('componente') or opcoes.get('osso'):
                nomes = {o.lower() for p in pecas for o in p['ossos']}
                nomes |= {f'{fm.H(o):08x}' for o in nomes}
                r['vfx_presos_a_peca'] = [x for x in _q(db, 'select sistema,clipe,quadro,osso from vfx_eventos where ch=? and skin=?', slot['ch'], slot['skin']) if x['osso'] in nomes]
            r['pecas'] = _corta(pecas, limite)
        medido = _um(db, 'select 1 from vfx_skins where ch=? and skin=?', slot['ch'], slot['skin'])
        r['vfx_base'] = dict(estado='medido' if medido else 'fora da amostra da base', sistemas=_um(db, 'select count(*) from vfx_sistemas where ch=? and skin=?', slot['ch'], slot['skin']),
                             eventos=_um(db, 'select count(*) from vfx_eventos where ch=? and skin=?', slot['ch'], slot['skin']))
        r['dominios'], r['relogio'] = _consultas(db, slot, modulos, faltas, opcoes)
        r['dependencias'] = {k: slot[k] for k in ('skl', 'skn', 'grafo') if slot[k]} | dict(pai=r['vinculos']['pai'], bin=_raiz(slot))
        if not medido:
            inc.append('A ausência de eventos de VFX aqui não prova que a skin não os tenha: ela está fora da amostra da base.')
        r.update(incertezas=inc, opcoes={k: v for k, v in opcoes.items() if v is not None},
                 procedencia=_procedencia(patch, 'skins', 'campeoes', 'grafos', 'clipes', 'misturas', 'anms', 'medidas', 'vfx_eventos', 'idx.detalhe', 'idx.acervo_*'))
        return r


# ------------------------------------------------------------------ comparação
MEDIDAS = dict(s='segundos', vel='velocidade', giro_medio='giro médio', contraste='contraste')


def _no_catalogo(db, slots, clipes):
    """Situa os dois lados entre os outros campeões. Um valor por campeão (mediana), para quem tem mais skins não pesar mais."""
    chs, r, faltas, grupos = {s['ch'] for s in slots}, [], [], {}
    pct = lambda v, x: None if x is None or len(v) < 5 else round(100 * float((np.array(v) < x).mean()), 1)
    for nome, conteudos in clipes:
        l = dict(clipe=nome, lados=[])
        for c in conteudos:
            m = c and db.execute(f"select categoria,aditivo,corpo_ok,{','.join(MEDIDAS)} from medidas where conteudo=?", (c,)).fetchone()
            if not m or m['aditivo'] or not m['corpo_ok']:
                l['lados'].append(None)
                continue
            if (cat := m['categoria']) not in grupos:
                por = defaultdict(list)
                for x in db.execute(f"select m.ch,{','.join('m.' + k for k in MEDIDAS)} from medidas m join campeoes k on k.ch=m.ch where k.papel='campeao' and m.categoria=? and m.aditivo=0 and m.corpo_ok=1", (cat,)):
                    por[x[0]].append([np.nan if y is None else y for y in x[1:]])
                with np.errstate(all='ignore'):
                    M = np.array([np.nanmedian(v, 0) if np.isfinite(v).any(0).all() else np.full(len(MEDIDAS), np.nan) for ch, v in sorted(por.items()) if ch not in chs]).reshape(-1, len(MEDIDAS))
                grupos[cat] = {k: M[np.isfinite(M[:, i]), i] for i, k in enumerate(MEDIDAS)}
            g = grupos[cat]
            l['lados'].append(dict(categoria=cat, valores={n: m[k] for k, n in MEDIDAS.items()}, percentis={n: pct(g[k], m[k]) for k, n in MEDIDAS.items()}, campeoes=len(g['s'])))
        if None in l['lados']:
            faltas.append(f'{nome}: sem medida de corpo inteiro na base em um dos lados')
        r.append(l)
    corpos = db.execute("""select c.skl,c.ch,min(c.skin),c.braco/(c.perna+c.tronco+c.pescoco) b,c.perna/(c.perna+c.tronco+c.pescoco) p from corpos c join campeoes k on k.ch=c.ch
        where k.papel='campeao' group by c.ch""").fetchall()
    corpo = []
    for s in slots:
        x = db.execute('select braco/(perna+tronco+pescoco) b,perna/(perna+tronco+pescoco) p from corpos where skl=? limit 1', (s['skl'],)).fetchone()
        if not x or x['b'] is None:
            faltas.append(f'{_id(s)}: esqueleto fora da tabela de corpos')
            corpo.append(None)
            continue
        corpo.append(dict(id=_id(s), razoes=dict(braco=round(x['b'], 4), perna=round(x['p'], 4)),
                          percentis={n: pct([c[k] for c in corpos if c['ch'] not in chs and c[k] is not None], x[k]) for n, k in (('braco', 'b'), ('perna', 'p'))}))
    return dict(consultado=True, clipes=r, corpo=corpo, denominador_do_corpo='perna + tronco + pescoço', lacunas=faltas,
                nota='Percentil entre os outros campeões, na mesma categoria de clipe. Situa, não aprova.')


def comparar(a, b, dominios=None, limite=40, **opcoes):
    """Diferenças de vínculo e de conteúdo entre dois slots. Caminhos diferentes com bytes iguais contam como iguais."""
    with _sessao(_dominios(dominios)) as (db, patch, modulos, faltas):
        A, B = _slot(db, a), _slot(db, b)
        alvos = []
        r = dict(ids=[_id(A), _id(B)], arquivos={k: dict(iguais=A[k] == B[k] and A[k] is not None, valores=[A[k], B[k]]) for k in ('skl', 'skn', 'grafo')},
                 campos={k: [A[k], B[k]] for k in A if k not in ('skin', 'ch', 'skl', 'skn', 'grafo') and A[k] != B[k]})
        if A['grafo'] and B['grafo']:
            ca, cb = _clipes(db, A['grafo']), _clipes(db, B['grafo'])
            if opcoes.get('clipe'):
                alvo = set()
                for c in (ca, cb):
                    try:
                        alvo.update(_acha_clipes(c, opcoes['clipe']))
                    except ValueError:
                        pass
                if not alvo:
                    raise ValueError(f"clipe {opcoes['clipe']!r} ausente dos dois grafos")
                ca, cb = ({n: x for n, x in c.items() if n in alvo} for c in (ca, cb))
            comuns = [n for n in ca if n in cb]
            campos = ('tipo', 'categoria', 'trilha', 'mascara', 'fase', 'motor', 'filhos', 'pares', 'modo_da_trilha', 'eventos')
            muda = {n: d for n in comuns if (d := {k: [ca[n][k], cb[n][k]] for k in campos if ca[n][k] != cb[n][k]})}
            tocam = [n for n in comuns if ca[n]['conteudo'] or cb[n]['conteudo']]
            (la, za), (lb, zb) = (_transicoes(db, s['grafo']) for s in (A, B))
            ta, tb = ({(t['de'], t['para']): (t['ms'], t['passagem']) for t in l if t['origem'] != 'possível, do grafo 0'} for l in (la, lb))
            talvez = {(t['de'], t['para']) for t in la + lb if t['origem'] == 'possível, do grafo 0'}      # presença incerta num dos lados
            ta, tb = ({k: v for k, v in x.items() if k not in talvez} for x in (ta, tb))
            outros = [n for n in tocam if ca[n]['conteudo'] != cb[n]['conteudo']]
            alvos = [(n, (ca[n]['conteudo'], cb[n]['conteudo'])) for n in (tocam if opcoes.get('clipe') else outros or [n for n in tocam if ca[n]['categoria'] in ('corre', 'parado')])[:min(limite, 12)]]
            sa, sb = ({x['conteudo'] for x in c.values() if x['conteudo']} for c in (ca, cb))
            r['grafo'] = dict(clipes=[len(ca), len(cb)], so_no_primeiro=_corta([n for n in ca if n not in cb], limite), so_no_segundo=_corta([n for n in cb if n not in ca], limite),
                              mesmo_conteudo=sum(ca[n]['conteudo'] == cb[n]['conteudo'] for n in tocam),
                              outro_conteudo=_corta([dict(clipe=n, anm=[ca[n]['anm'], cb[n]['anm']], segundos=[ca[n]['segundos'], cb[n]['segundos']]) for n in outros], limite),
                              estrutura_diferente=dict(total=len(muda), itens=dict(list(muda.items())[:limite])), conteudos=dict(comuns=len(sa & sb), so_no_primeiro=len(sa - sb), so_no_segundo=len(sb - sa)),
                              transicoes=dict(iguais=sum(tb.get(k) == v for k, v in ta.items()), diferentes=sum(k in tb and tb[k] != v for k, v in ta.items()),
                                              so_no_primeiro=len(ta.keys() - tb), so_no_segundo=len(tb.keys() - ta), indefinidas=len(talvez), certeza=[za, zb]))
        pa, pb = (_pecas(db, s, opcoes.get('componente'), opcoes.get('osso')) for s in (A, B))
        if pa is not None and pb is not None:
            na, nb = ({p['assinatura']: p for p in x} for x in (pa, pb))
            nome = lambda p: p['ossos'][0]
            r['pecas'] = dict(iguais=[nome(p) for k, p in na.items() if k in nb], so_no_primeiro=[nome(p) for k, p in na.items() if k not in nb], so_no_segundo=[nome(p) for k, p in nb.items() if k not in na],
                              metodo='assinatura da peça no repouso')
        r['catalogo'] = _no_catalogo(db, (A, B), alvos)
        r['dominios'], r['relogios'] = map(list, zip(*(_consultas(db, s, modulos, faltas, opcoes) for s in (A, B))))
        r.update(incertezas=['Transições indefinidas: a base não diz se um dos grafos as tem, por isso ficam fora das outras contagens.', 'SKL, SKN e grafo são comparados pelo caminho. Caminhos diferentes podem guardar bytes iguais.',
                             'Contagem igual não prova aparência igual.'], opcoes={k: v for k, v in opcoes.items() if v is not None},
                 procedencia=_procedencia(patch, 'skins', 'clipes', 'misturas', 'anms', 'medidas', 'idx.detalhe', 'idx.acervo_*'))
        return r


# ------------------------------------------------------------------ consulta por intenção
TEMAS = dict(proporcoes=r'propor[çc]|semelhant|parecid|compriment|tamanho', pesos=r'\bpesos?\b|influ[êe]ncia|skinning', movimento=r'moviment|anima[çc]|\bgesto|velocidade|\bfase\b|\bapoio',
             arma=r'\barmas?\b|empunh|espada|lâmina|lamina|machado|escudo|cajado|\barco\b', efeito=r'efeito|\bvfx\b|part[íi]cula|rastro')
JUNTAS = dict(ombro=r'ombros?', cotovelo=r'cotovelos?', mao=r'm[ãa]os?|punhos?|pulsos?', coxa=r'coxas?', joelho=r'joelhos?', pe=r'p[ée]s?|tornozelos?')
PARTES = dict(braco=r'bra[çc]os?|antebra[çc]os?|cotovelos?|ombros?|m[ãa]os?|punhos?', perna=r'pernas?|coxas?|joelhos?|canelas?|p[ée]s?')
MUDANCAS = (('comprimento', 1, r'mais (?:long|compri)|along|estic'), ('comprimento', -1, r'mais curt|menos (?:long|compri)|encurt'), ('grossura', 1, r'mais (?:gross|fort|larg)|engross'), ('grossura', -1, r'mais fin|afin'))


def _acha(tabela, texto):
    """A primeira chave citada no texto, pela ordem da frase."""
    r = [(m.start(), k) for k, x in tabela.items() if (m := re.search(rf'\b(?:{x})\b', texto))]
    return min(r)[1] if r else None


def interpretar(texto, ch, **opcoes):
    """Texto -> parâmetros, cada um com a origem (texto, opção ou suposição). Regras de palavra, não um intérprete: o que não foi reconhecido fica dito."""
    from .decisao import local
    fala, de, faltas = texto.lower(), {}, []
    o = {k: v for k, v in opcoes.items() if v is not None}
    x = re.search(r'(\d+(?:[.,]\d+)?)\s*%?\s*(?:a|até|ate|e|-|–)\s*(\d+(?:[.,]\d+)?)\s*%', fala)
    janela = tuple(float(v.replace(',', '.')) / 100 for v in x.groups()) if x else None
    if 'inicio' in o or 'fim' in o:
        janela, de['janela'] = (o.get('inicio', 0.), o.get('fim', 1.)), 'opção'
    elif janela:
        de['janela'] = 'texto'
    elif '%' in fala:
        faltas.append('há um percentual sem faixa: use “35% a 65%” ou --inicio e --fim')
    if janela and not 0 <= janela[0] < janela[1] <= 1:
        raise ValueError('a janela vai de 0 a 100 %, em ordem crescente')
    # O lado do pé de apoio não é o lado do braço: a frase da fase sai antes de procurar parte e junta.
    corpo = re.sub(r'apoio.{0,20}?p[ée] (?:direito|esquerdo)', ' ', fala)
    parte = _acha(PARTES, corpo)
    e = local._escopo(SimpleNamespace(nome=None, cfg={}, campeao=ch), texto, None, o.get('clipe'), None, o.get('lado'), o.get('fase'), janela, None, None)
    if parte and not o.get('lado'):
        l = set(re.findall(rf'(?:{PARTES[parte]}) (esquerd|direit)[ao]', corpo))
        e['lado'] = l.pop() + 'o' if len(l) == 1 else None
    if not janela and tuple(e['janela']) != (0, 1):
        de['janela'] = 'convenção do “meio”'
    m = next(((k, s, z[0]) for k, s, r in MUDANCAS if (z := re.search(r, corpo))), None)
    temas = [k for k, r in TEMAS.items() if re.search(r, fala)]
    for k, sim in (('proporcoes', m), ('movimento', e['clipe'])):
        if sim and k not in temas:
            temas.append(k)
    if not temas:
        raise ValueError('não reconheci o que mostrar. Cite proporções, pesos, movimento, arma ou efeito')
    perto = re.search(r'pesos?\W+(?:d[oae]s?\W+)?(\w+)', corpo)
    junta = (perto and _acha(JUNTAS, perto[1])) or None
    de['junta'] = 'texto' if junta else 'suposição: a dobra do meio do membro'
    junta = junta or ('joelho' if parte == 'perna' else 'cotovelo')
    if not parte:
        parte, de['parte'] = 'braco', 'suposição'
        faltas.append('nenhuma parte do corpo reconhecida: braço por suposição')
    for k in ('clipe', 'lado', 'fase'):
        de[k] = 'opção' if k in o else 'suposição: ' + '; '.join(e['interpretacoes']) if k == 'clipe' and e['interpretacoes'] else 'texto' if e[k] and (k != 'fase' or e[k] != 'clipe') else 'não informado'
    if not e['lado']:
        faltas.append('lado do membro não informado ou ambíguo')
    if {'movimento', 'efeito'} & set(temas) and not e['clipe'] and not e['acao']:
        faltas.append('trecho pedido sem ação nem clipe: informe, por exemplo, corrida ou --clipe Run')
    return dict(temas=temas, parte=parte, lado=e['lado'], junta=junta, mudanca=m and dict(eixo=m[0], sentido='mais' if m[1] > 0 else 'menos', trecho=m[2]), acao=e['acao'], clipe=e['clipe'], fase=e['fase'],
                janela=list(e['janela']), unidade_da_janela='fração da fase' if e['fase'] != 'clipe' else 'fração do clipe', componente=o.get('componente'), osso=o.get('osso'), origem=de), faltas


def _derivar(it, E, slot):
    """Contas sobre as evidências do próprio slot e as razões dos corpos parecidos. Cada uma diz de onde veio. Nada foi construído nem testado."""
    por = defaultdict(list)
    for e in E:
        por[e['tema'], e['papel']].append(e)
    um = lambda *k: next(iter(por[k]), None)
    prop, muda, r = um('proporcoes', 'alvo'), it['mudanca'], []
    if not muda or muda['eixo'] != 'comprimento' or it['parte'] != 'braco' or not prop:
        return r, ['sem derivação de parâmetros: só o comprimento do braço tem conta pronta, e ela pede as proporções do slot'] if muda else []
    alcance, corpos = prop['dados'].get('alcance'), [e for e in por['proporcoes', 'referência de proporção'] if (e['dados'].get('diferenca_do_braco_pct') or 0) > -100 and e['dados'].get('diferenca_do_braco_pct') is not None]
    fatores = {e['id']: 1 / (1 + e['dados']['diferenca_do_braco_pct'] / 100) for e in corpos}
    sentido = 1 if muda['sentido'] == 'mais' else -1
    uteis = {k: f for k, f in fatores.items() if (f - 1) * sentido > .005}
    fontes = [prop['n'], *(e['n'] for e in corpos if e['id'] in uteis)]
    if not uteis or not alcance:
        return r, [f"nenhum corpo parecido tem o braço {muda['sentido']} {'longo' if sentido > 0 else 'curto'}: não há faixa observada para derivar o fator" if alcance else 'comprimento do braço ausente nas evidências']
    lim = sorted(uteis.values())
    r.append(dict(parametro='fator de comprimento do braço', faixa=[round(lim[0], 4), round(lim[-1], 4)], por_corpo={k: round(f, 4) for k, f in uteis.items()}, de=fontes,
                  conta='razão do braço no corpo parecido ÷ razão do braço no slot, ambas sobre perna + tronco + pescoço', tipo='observado',
                  limite=('Um só corpo parecido: é um exemplo, não uma faixa. ' if len(uteis) == 1 else f'Observado em {len(uteis)} corpos parecidos, não é limite do que fica bom. ') + 'A tabela de corpos usa a média dos dois braços.'))
    seg = {k: prop['dados'].get(k) for k in ('braco', 'antebraco')}
    if all(seg.values()):
        r.append(dict(parametro='comprimento de cada segmento, em cm do repouso', faixa={k: [round(v * f, 2) for f in (lim[0], lim[-1])] for k, v in seg.items()}, atual={k: round(v, 2) for k, v in seg.items()}, de=[prop['n']],
                      tipo='cálculo', conta='segmento atual × fator, mantendo a razão antebraço/braço do próprio slot'))
    r.append(dict(parametro='avanço da mão com o braço esticado, em cm', faixa=[round(alcance * (f - 1), 2) for f in (lim[0], lim[-1])], de=[prop['n']], tipo='cálculo', conta='alcance × (fator − 1). Com o cotovelo dobrado, o avanço é menor'))
    mov = next((e for e in por['movimento', 'alvo'] if e['dominio'] == 'decidir'), None)
    if mov and mov['dados'].get('amplitude'):
        a = mov['dados']['amplitude'] * alcance
        r.append(dict(parametro='excursão da mão no trecho, em cm', atual=round(a, 2), faixa=[round(a * f, 2) for f in (lim[0], lim[-1])], de=[mov['n'], prop['n']], tipo='hipótese',
                      conta='amplitude em comprimentos do braço × alcance × fator', limite='Diagonal da caixa percorrida pela mão, vista do peito, só neste trecho. Supõe as mesmas rotações e os dois segmentos no mesmo fator.'))
    peso = um('pesos', 'alvo')
    faixa = peso and it['junta'] == 'cotovelo' and (peso['dados'].get('passagem') or {}).get('faixa_misturada_cm')
    if faixa:
        r.append(dict(parametro='faixa de mistura do cotovelo ao longo do osso, em cm', atual=faixa, faixa=[[round(x * f, 2) for x in faixa] for f in (lim[0], lim[-1])], de=[peso['n'], prop['n']],
                      tipo='hipótese', conta='faixa atual × fator: é o que acontece se a malha esticar junto com o osso', limite='Estreitar a faixa de volta ao tamanho atual é a alternativa. Qual dobra melhor pede teste no clipe.'))
    # `forma` também traz armas, mas mede o suporte mais estável, não a mão pedida.
    for e in por['arma', 'alvo']:
        for x in (e['dados'].get('armas') or []) if e['dominio'] == 'movimento' else []:
            if x.get('acompanha_a_mao') is None or x.get('osso') in e.get('discordam', ()):
                continue
            r.append(dict(parametro=f"arma em {x['osso']}", tipo='medido no trecho', de=[e['n']], conta='deslize e giro no referencial da mão',
                          valor='acompanha a mão e desce dela no esqueleto' if x['acompanha_a_mao'] and x.get('desce_desta_mao') else 'acompanha a mão sem descer dela: se o braço mudar, regrave a arma junto' if x['acompanha_a_mao'] else 'não é rígida com esta mão',
                          limite='Vale só para este trecho desta variante. A empunhadura no cliente não foi confirmada.'))
    return r, []


DO_TRECHO = ('visivel_no_intervalo', 'contra_perna_oposta')


def _resumo_da_peca(p):
    """O trecho pedido à frente; o que o adaptador mede no clipe inteiro vai à parte, com esse nome."""
    fora = ('series', 'canais', 'vinculos_mao', 'peca', 'ossos', 'base', 'submalhas', 'comprimento_repouso_m', *DO_TRECHO)
    return dict({k: p.get(k) for k in ('peca', 'ossos', 'base', 'submalhas', 'comprimento_repouso_m')}, no_trecho=dict({k: p[k] for k in DO_TRECHO if p.get(k) is not None}, janelas=[{k: z[k] for k in ('quadros', 'ms', 'resumo') if k in z} for z in p.get('series') or []]),
                clipe_inteiro={k: v for k, v in p.items() if k not in fora})


def _na_janela(a, b, trecho, laco=False):
    """Evento de `a` a `b` contra um trecho. Sem fim escrito, o que começou antes é None: não se sabe se ainda dura."""
    y, z = trecho
    if y <= a <= z:
        return 'comeca'
    if a > z:
        return None if laco else False                                       # o que se repete pode vir da volta anterior
    return None if b is None else 'continua' if b >= y else False


def _resumo_do_vfx(z, trecho, lado, limite):
    """Os vínculos por prova: no trecho, sempre ligados, condicionais e incertos, com o motivo. O adaptador diz a situação; aqui se confere o quadro."""
    emissores = {x.get('nome'): {k: (x.get('emissores') or {}).get(k) for k in ('total', 'ativos', 'presos')} for x in z.get('sistemas') or []}
    braco = z.get('braco') or {}
    if lado:
        grupos = [(None, braco.get('itens')), ('condicionais', braco.get('condicionais')), ('incertos', braco.get('incertos'))]
    else:
        grupos = [(None, [v for x in z.get('sistemas') or [] for v in (x.get('disparos') or {}).get('itens') or []]), ('incertos', (z.get('incertos') or {}).get('itens'))]
    r, com = dict(no_trecho=[], sempre=[], condicionais=[], incertos=[]), set()
    for grupo, itens in grupos:
        for v in itens or []:
            com.add(v.get('sistema'))
            como, q, onde = v.get('na_janela'), v.get('quadro'), grupo
            if onde is None and (como == 'condicional' or v.get('situacao') == 'condicional'):
                onde = 'condicionais'
            elif onde is None and como == 'sempre':
                onde = 'sempre'
            elif onde is None:
                dentro = q is not None and (trecho[0] <= q <= trecho[1] if como == 'comeca' else como == 'continua' and q <= trecho[1])
                # `quando` são os quadros em que o osso está neste braço: um encaixe pode levá-lo só depois.
                no_braco = not v.get('quando') or any((x.get('de') is None or x['de'] <= trecho[1]) and (x.get('ate') is None or x['ate'] >= trecho[0]) for x in v['quando'])
                onde = 'no_trecho' if dentro and no_braco and v.get('situacao') != 'incerto' else 'incertos'
            tempo = v.get('tempo') or {}
            y = {k: v[k] for k in ('sistema', 'origem', 'clipe', 'feitico', 'quadro', 'ate', 'osso', 'alvo', 'trecho', 'lado', 'efeito', 'na_janela', 'situacao', 'quando') if v.get(k) is not None}
            if motivo := v.get('motivo') or tempo.get('motivo'):
                y['motivo'] = motivo
            y['emissores'] = v.get('emissores') or emissores.get(v.get('sistema'))
            r[onde].append(y)
    filhos = [x.get('nome') for x in z.get('sistemas') or [] if x.get('pais') and x.get('nome') not in com]
    # As listas do adaptador já vêm cortadas: o total é o dele.
    return {k: _corta(v, limite) for k, v in r.items()} | dict(total_por_situacao=braco.get('por_situacao') if lado else ((z.get('denominadores') or {}).get('vinculos') or {}).get('na_janela'),
                                                               filhos_de_outro_sistema=filhos[:limite], estado=z.get('estado'), avisos=z.get('avisos'))


def consultar(ref, texto, dominios=None, limite=12, **opcoes):
    """Pedido em português sobre um slot -> evidências numeradas, cada uma com ID, variante e fonte, contas derivadas e lacunas. As opções têm precedência sobre o texto.

    O movimento, a arma e o efeito são só do slot pedido. Outros corpos entram apenas como referência de proporção, e outros clipes como amostra do catálogo.
    """
    with _sessao(_dominios(dominios)) as (db, patch, modulos, faltas):
        slot = _slot(db, ref)
        it, lacunas = interpretar(texto, slot['ch'], **opcoes)
        lado, sufixo, E = it['lado'], {'esquerdo': '_l', 'direito': '_r'}.get(it['lado']), []
        vale, est = _validade(db, modulos)[1], _estados(db, slot)
        lacunas += [f'{d}: domínio indisponível, {m}' for d, m in faltas.items()]

        def evidencia(tema, dominio, dados, fonte, papel='alvo', id=None, **k):
            if not isinstance(dados, dict):                              # contrato: `dados` é sempre dicionário; o que tem vários trechos vem em `trechos`
                raise TypeError(f'evidência de {tema} por {dominio} não é dicionário')
            E.append(dict(n=f'E{len(E) + 1}', tema=tema, papel=papel, id=id or _id(slot), dominio=dominio, versao=getattr(modulos.get(dominio), 'VERSAO', None), fonte=fonte, **k, dados=dados))

        def pergunta(d, f):
            """Resposta do domínio ou None com a lacuna dita."""
            if d not in modulos:
                if d not in faltas:
                    lacunas.append(f'{d}: fora de --dominios')
                return None
            i = est.get(d)
            v = vale(d, slot, i['versao'], i.get('quando')) if i else True
            if v is None:
                lacunas.append(f'{d}: índice usado sem conferir as fontes, porque o WAD não está acessível')
            if v is False:
                lacunas.append(f'{d}: índice desatualizado para este slot. Rode ./f acervo indexar {_id(slot)} --dominios {d}')
            try:
                r = f(modulos[d])
                json.dumps(r, allow_nan=False)
                return r
            except (Exception, SystemExit) as e:
                lacunas.append(f'{d}: {type(e).__name__}: {str(e)[:200]}')

        livres = {k: v for k, v in dict(lado=lado, osso=it['osso']).items() if v}
        malha = dict(skl=slot['skl'], skn=slot['skn'])
        rel = resposta = None
        if it['acao'] and not it['clipe'] and slot['grafo']:
            n = [r[0] for r in db.execute('select distinct c.clipe from clipes c join anms a on a.anm=c.anm join medidas m on m.conteudo=a.conteudo where c.grafo=? and m.categoria=? order by 1', (slot['grafo'], it['acao']))]
            lacunas.append(f"“{it['acao']}” não aponta um clipe só. Escolha com --clipe: {', '.join(n[:12]) or 'nenhum desta categoria no grafo'}")
        if {'movimento', 'arma', 'efeito'} & set(it['temas']) and it['clipe']:
            if slot['grafo']:
                rel, resposta, l = _relogio(db, slot, it['clipe'], lado, it['fase'], *it['janela'], pedido=texto)
                lacunas += l
            else:
                lacunas.append('o slot não tem grafo de animação')
            if rel:
                clipes = _clipes(db, slot['grafo'])
                pedido = next((n for n in clipes if n.lower() == it['clipe'].lower()), None)
                outras = [n for n in (_alcanca(clipes, pedido, 'filhos') if pedido else []) if clipes[n]['anm'] and n != rel['folha']]
                rel['outras_variantes'] = outras
                if outras:
                    lacunas.append(f"{it['clipe']} também toca {', '.join(outras[:8])}. Só {rel['folha']} foi medido aqui: repita com --clipe para as outras")
        variante = rel and {k: rel[k] for k in ('folha', 'anm', 'conteudo')}

        # forma: proporções, pesos e vínculo da arma no repouso
        if {'proporcoes', 'pesos', 'arma'} & set(it['temas']):
            pedidos = list(dict.fromkeys(([it['componente'] or it['junta']] if 'pesos' in it['temas'] else []) + (['cotovelo'] if it['parte'] == 'braco' and {'proporcoes', 'arma'} & set(it['temas']) else ['semelhantes'] if 'proporcoes' in it['temas'] else [])))
            det, orig = {}, None
            for c in pedidos:
                r = pergunta('forma', lambda m: m.consultar(db, dict(slot), componente=c, **livres))
                if r:
                    orig = r.get('origem') or r.get('estado')
                    det = (r.get('detalhe') or {}) | det if det else dict(r.get('detalhe') or {})
                    lacunas += [f'forma.{k}: {v}' for k, v in (r.get('lacunas') or {}).items() if re.search(r'detalhe|marco|pedido|tudo|opcao', k) or sufixo and k.endswith(sufixo) and it['parte'] in k]
            falta = lambda k, c: [] if det.get(k) else [c]
            for c in [*(falta('semelhantes', 'semelhantes') + (falta('proporcoes_do_braco', 'rig') if it['parte'] == 'braco' else []) if 'proporcoes' in it['temas'] else []), *(falta('pesos', 'pesos') if 'pesos' in it['temas'] else [])]:
                r = pergunta('forma', lambda m: m.consultar(db, dict(slot), componente=c))
                x = ((r or {}).get('detalhe') or {}).get(c)
                if not x:
                    continue
                orig = r.get('origem') or orig
                lados_ = [sufixo] if sufixo else ['_l', '_r']
                if c == 'semelhantes':
                    det[c] = x
                elif c == 'rig':
                    q = x.get('proporcoes') or {}
                    det['proporcoes_do_braco'] = {l[1]: {k: q[k + l] for k in ('braco', 'antebraco', 'alcance', 'antebraco_por_braco') if q.get(k + l) is not None} for l in lados_}
                else:
                    regiao = dict(ombro='braco', cotovelo='antebraco', mao='mao', coxa='coxa', joelho='canela', pe='pe')[it['junta']]
                    det['pesos'] = {it['junta'] + l: dict(regiao=(x.get('regioes') or {}).get(regiao + l), junta=(x.get('juntas') or {}).get(it['junta'] + l), aviso='por região do corpo, do índice: a malha não foi aberta para ler o osso') for l in lados_
                                    if (x.get('regioes') or {}).get(regiao + l) or (x.get('juntas') or {}).get(it['junta'] + l)}
            fonte = f'SKL e SKN do slot, no repouso ({orig})'
            if 'proporcoes' in it['temas']:
                for l, v in (det.get('proporcoes_do_braco') or {}).items():
                    if l in 'lr' and v:
                        evidencia('proporcoes', 'forma', v, fonte, variante=malha | dict(lado='esquerdo' if l == 'l' else 'direito'), unidade='cm no repouso, sem skinScale')
                s = det.get('semelhantes') or {}
                for c in (s.get('corpos') or [])[:limite]:
                    x = db.execute('select skl,skn from skins where ch=? and skin=?', c['id'].split('/')).fetchone()
                    evidencia('proporcoes', 'forma', {k: v for k, v in c.items() if k != 'id'}, 'tabela corpos da base, um corpo por campeão', papel='referência de proporção', id=c['id'], variante=dict(x) if x else None)
                if s.get('corpos'):
                    evidencia('proporcoes', 'forma', {k: v for k, v in s.items() if k != 'corpos'}, 'tabela corpos da base', papel='distribuição do catálogo', id='catálogo')
                else:
                    lacunas.append('corpos semelhantes: ' + str(s.get('lacuna') or 'não respondido pelo domínio forma'))
                if it['parte'] != 'braco':
                    lacunas.append('os semelhantes são escolhidos pelo corpo inteiro, mas a diferença publicada é só do braço')
            if 'pesos' in it['temas']:
                achou = {k: v for k, v in (det.get('pesos') or {}).items() if v}
                for k, v in achou.items():
                    evidencia('pesos', 'forma', v, fonte, variante=malha | dict(junta=k))
                if not achou:
                    lacunas.append(f"pesos de {it['componente'] or it['junta']}: sem resposta para este modelo")
            if 'arma' in it['temas']:
                for l, v in ((det.get('arma') or {}).get('lados') or {}).items():
                    evidencia('arma', 'forma', dict(repouso=v, armas_do_modelo=det['arma'].get('armas')), fonte, variante=malha | dict(lado='esquerdo' if l == 'l' else 'direito'))

        # movimento: a consulta por fase dá o relógio e a amostra do catálogo; o adaptador dá a peça e o que está preso à mão
        catalogo_ = dict(consultado=resposta is not None or any(e['papel'] != 'alvo' for e in E))
        if resposta:
            catalogo_.update(amostra=resposta.get('amostra'), exemplos=[{k: x.get(k) for k in ('id', 'ch', 'skin', 'clipe', 'motivo', 'amplitude', 'fps', 'trechos')} for x in (resposta.get('exemplos') or [])[:limite]],
                             nota='Cada exemplo tem o seu próprio relógio e o detector do tornozelo. Serve de contexto, não entra nas medidas do slot.')
            lacunas += ['catálogo: ' + x for x in resposta.get('limitacoes') or []]
        if rel:
            if it['parte'] == 'braco' and 'movimento' in it['temas']:
                a = resposta['atual']
                evidencia('movimento', 'decidir', {k: a.get(k) for k in ('amplitude', 'amplitude_proxy', 'janelas', 'empunhadura', 'vinculo', 'ossos_com_peso') if a.get(k) is not None}, f"fase_visual.consultar_catalogo, {rel['fonte']}", variante=variante | dict(sha256=rel['sha256']), relogio='origem', unidade=resposta.get('unidade'))
            peca = it['componente'] or it['parte']
            z = pergunta('movimento', lambda m: _no_relogio(db, 'movimento', m, slot, rel, dict(componente=peca, **livres)))
            maos = set()
            if z and z[1]:
                lacunas.append('movimento descartado, relógio divergente: ' + '; '.join(z[1]))
            elif z:
                for p in z[0]['folha'].get('pecas') or []:
                    if 'movimento' in it['temas']:
                        evidencia('movimento', 'movimento', _resumo_da_peca(p), f"ANM {rel['anm']} ({z[0]['folha'].get('medida_por')})", variante=variante | dict(peca=p['peca']), relogio='conferido', unidade=z[0].get('unidades'))
                    if v := p.get('vinculos_mao'):
                        v = v | dict(encaixes=[x for x in v.get('encaixes') or [] if x.get('no_intervalo')])
                        maos |= {o.lower() for o in [(v.get('ossos') or {}).get('mao'), *(v.get('abaixo_da_mao') or [])] if o}
                        if 'arma' in it['temas']:
                            evidencia('arma', 'movimento', v, f"ANM {rel['anm']}, só no trecho", variante=variante | dict(peca=p['peca']), relogio='conferido')
                if not z[0]['folha'].get('pecas'):
                    lacunas.append('movimento: só a curva da base respondeu. Arma e série por osso pedem o ANM local')
            if 'arma' in it['temas']:
                presas = {x['osso']: x['acompanha_a_mao'] for e in E if e['tema'] == 'arma' and e['dominio'] == 'movimento' for x in e['dados'].get('armas') or [] if x.get('acompanha_a_mao') is not None}
                z = pergunta('forma', lambda m: _no_relogio(db, 'forma', m, slot, rel, livres))
                if z and z[1]:
                    lacunas.append('arma no clipe (forma) descartada: ' + '; '.join(z[1]))
                elif z:
                    evidencia('arma', 'forma', dict(trechos=[{k: c.get(k) for k in ('janela', 'armas', 'submalhas_de_arma', 'lados', 'mascara')} for c in z[0]['detalhe']['clipe']]), f"ANM {rel['anm']}, pose por quadro", variante=variante, relogio='conferido')
                    for x in [x for c in z[0]['detalhe']['clipe'] for x in c.get('armas') or []]:
                        # As contas são diferentes: só há conflito quando uma nega o que a outra afirma da mesma mão.
                        a, b = presas.get(x.get('osso')), x.get('acompanha')
                        if a is not None and b is not None and (a and not b or b and not a and (x.get('suporte_mais_estavel') or '').lower() in maos):
                            lacunas.append(f"arma em {x['osso']}: movimento e forma discordam se ela acompanha a mão. Não determinado")
                            presas[x['osso']] = 'discordam'
                for e in E:
                    if e['tema'] == 'arma' and e['dominio'] == 'movimento':
                        e['discordam'] = [k for k, v in presas.items() if v == 'discordam']
            if 'efeito' in it['temas']:
                z = pergunta('vfx', lambda m: _no_relogio(db, 'vfx', m, slot, rel, livres))
                if z and z[1]:
                    lacunas.append('efeito descartado: ' + '; '.join(z[1]) + (f'. Rode ./f acervo indexar {_id(slot)} --dominios vfx' if z[0].get('estado') in ('nao_indexado', 'desatualizado') else ''))
                elif z:
                    evidencia('efeito', 'vfx', dict(trechos=[dict(quadros=x['quadros'], **_resumo_do_vfx(x['resposta'], x['quadros'], lado, limite)) for x in z[0]['trechos']]), 'BIN da skin e grafo, pelo índice', variante=variante, relogio='conferido')
                    lacunas += ['efeito: ' + z[0]['aviso']] if z[0].get('aviso') else []
                medido = _um(db, 'select 1 from vfx_skins where ch=? and skin=?', slot['ch'], slot['skin'])
                ev = dict(no_trecho=[], nao_determinado=[])
                for x in _q(db, 'select sistema,quadro,ate,osso,laco,papel,fps from vfx_eventos where ch=? and skin=? and clipe=?', slot['ch'], slot['skin'], rel['folha']) if medido else []:
                    # O evento conta quadros no fps dele: passa ao relógio pelo tempo.
                    k = rel['fps'] / (x['fps'] or rel['fps'])
                    a, b = x['quadro'] * k, None if x['ate'] is None else x['ate'] * k
                    como = [_na_janela(a, b, q, bool(x['laco'])) for q in rel['trechos']]
                    if any(como):
                        ev['no_trecho'].append(x)
                    elif None in como:
                        ev['nao_determinado'].append(x)
                    else:
                        continue
                    x.update(na_janela=next((c for c in como if c), None), na_mao=None if not maos or not x['osso'] else bool(set(x['osso'].lower().split(',')) & maos))
                if medido:
                    evidencia('efeito', 'base', {k: _corta(v, limite) for k, v in ev.items()}, 'vfx_eventos da base', variante=variante, relogio='convertido pelo tempo do evento')
                else:
                    lacunas.append('efeito: slot fora da amostra de VFX da base. Ausência ali não prova ausência no jogo')
        elif {'movimento', 'arma', 'efeito'} & set(it['temas']):
            lacunas.append('sem relógio, nada foi medido no trecho: nenhum domínio usou outro clipe nem o clipe inteiro no lugar')
        for tema in it['temas']:
            if not any(e['tema'] == tema and e['papel'] == 'alvo' for e in E):
                lacunas.append(f'{tema}: sem evidência do próprio slot')
        contas, l = _derivar(it, E, slot)
        lacunas += l + ['Empunhadura, física e mistura de trilhas do cliente não são observadas por nenhum domínio.']
        if not catalogo_['consultado']:
            lacunas.append('catálogo consultado sem amostra comparável')
        return dict(id=_id(slot), nome=slot['nome'], pedido=texto, interpretacao=it, relogio=rel, evidencias=E, derivados=contas, catalogo=catalogo_ | dict(patch=patch), lacunas=list(dict.fromkeys(lacunas)),
                    procedencia=_procedencia(patch, 'skins', 'clipes', 'anms', 'medidas', 'corpos', 'vfx_eventos', 'idx.*') | dict(cliente='aberto para leitura pelos domínios que medem ANM, malha e BIN' if rel and rel['fonte'] == 'ANM do cliente' else 'não confirmado'))


# ------------------------------------------------------------------ impacto
ALVOS = 'personagem, personagem/slot, grafo:ahri/0, clipe:ahri/0#Run, mascara:, trilha: e fase: no mesmo formato, anm:hash ou nome, conteudo:hash, skl:hash, skn:hash, osso:nome, submalha:nome, sistema:nome, recurso:caminho'


def _usam_grafos(db, grafos, limite):
    grafos = sorted(set(grafos))
    return _corta([_id(x) for g in grafos for x in db.execute('select ch,skin from skins where grafo=? order by ch,skin', (g,))], limite)


def _slots_dos_bins(db, bins):
    """Sobe dos BIN aos slots: o próprio BIN da skin ou os que o ligam, sempre no mesmo WAD."""
    vistos, fila = set(bins), list(bins)
    while fila:
        b = fila.pop()
        for x in db.execute('''select r.bin from idx.acervo_bins b join idx.acervo_refs r on r.recurso=b.recurso and r.link=1
            join idx.acervo_bins o on o.n=r.bin and o.wad=b.wad where b.n=?''', (b,)):
            if x[0] not in vistos:
                vistos.add(x[0])
                fila.append(x[0])
    r = set()
    for b in vistos:
        m = re.fullmatch(r'data/characters/([^/]+)/skins/skin(\d+)\.bin', _um(db, 'select q.caminho from idx.acervo_bins b join idx.acervo_recursos q on q.n=b.recurso where b.n=?', b) or '')
        if m:
            r.add((m[1], int(m[2])))
    return [f'{c}/{n}' for c, n in sorted(r)]


def _i_grafo(db, alvo, limite):
    g = db.execute('select * from grafos where grafo=?', (alvo,)).fetchone()
    if not g:
        raise ValueError('grafo ausente: ' + alvo)
    herdam = [] if g['n'] else [x[0] for x in db.execute('''select g.grafo from grafos g where g.ch=? and g.n<>0
        and g.definicoes>(select count(*) from misturas m where m.grafo=g.grafo) order by g.n''', (g['ch'],))]
    return dict(depende_de=dict(anms=_corta([x[0] for x in db.execute('select distinct anm from clipes where grafo=? and anm is not null', (alvo,))], limite)),
                atinge=dict(slots=_usam_grafos(db, [alvo], limite), grafos_com_transicoes_iguais=_corta(herdam, limite)),
                incertezas=['Transição igual à do grafo 0 é coincidência de valor medida na extração. Cada grafo tem a sua cópia no BIN.'])


def _i_anm(db, tipo, alvo, limite):
    coluna = 'conteudo' if tipo == 'conteudo' else 'anm' if re.fullmatch('[0-9a-f]{16}', alvo) else 'arquivo'
    anms = _q(db, f'select anm,wad,ch,pasta,arquivo,conteudo from anms where {coluna}=?', alvo)
    orfaos = _q(db, f"select * from ({_ORFAO}) where {'conteudo=?' if tipo == 'conteudo' else 'anm=? or caminho like ?'}", *([alvo] if tipo == 'conteudo' else [alvo, f'%/{alvo}.anm']))
    if not anms and not orfaos:
        raise ValueError(f'{tipo} ausente da base e dos WAD já lidos: {alvo}')
    clipes = [dict(x) for a in anms for x in db.execute('select grafo,clipe,categoria from clipes where anm=?', (a['anm'],))]
    iguais = {x[0] for a in anms for x in db.execute('select anm from anms where conteudo=?', (a['conteudo'],))} - {a['anm'] for a in anms}
    acima = {f'{g}#{p}' for g in {c['grafo'] for c in clipes} for k in [_clipes(db, g)] for c in clipes if c['grafo'] == g for p in _alcanca(k, c['clipe'], 'tocado_por')}
    return dict(alvos=_corta(anms, limite), sem_grafo=_corta(orfaos, limite), depende_de=dict(wads=sorted({a['wad'] for a in anms})),
                atinge=dict(clipes=_corta(clipes, limite), clipes_que_os_tocam=_corta(sorted(acima), limite), slots=_usam_grafos(db, [c['grafo'] for c in clipes], limite)),
                mesmo_conteudo_em_outro_caminho=_corta(sorted(iguais), limite), incertezas=['Trocar um caminho não muda as cópias de mesmo conteúdo.'] + (['O nome casa com mais de um ANM.'] if coluna == 'arquivo' and len(anms) > 1 else []))


def _i_no_grafo(db, tipo, alvo, limite):
    g, _, nome = alvo.partition('#')
    if not nome or not _um(db, 'select 1 from grafos where grafo=?', g.lower()):
        raise ValueError(f'use {tipo}:personagem/número#Nome, com um grafo da base')
    g = g.lower()
    clipes = _clipes(db, g)
    if tipo != 'clipe':
        real = _um(db, f"select {tipo} from {tipo}s where grafo=? and lower({tipo})=lower(?)", g, nome)
        if real is None:
            raise ValueError(f'{tipo} ausente do grafo: {nome}')
        usam = [n for n, x in clipes.items() if x[tipo] == real]
        return dict(atinge=dict(clipes=_corta(usam, limite), clipes_que_os_tocam=_corta(sorted({p for n in usam for p in _alcanca(clipes, n, 'tocado_por')}), limite), slots=_usam_grafos(db, [g], limite)),
                    depende_de=_q(db, f"select * from {tipo}s where grafo=? and {tipo}=?", g, real), incertezas=['Os pesos da máscara seguem a ordem dos ossos do SKL: a base não guarda os nomes.'] if tipo == 'mascara' else [])
    n = _acha_clipes(clipes, nome)
    if len(n) > 1:
        raise ValueError(f'{nome} casa com vários clipes: {", ".join(n[:12])}')
    n, x = n[0], clipes[n[0]]
    trans, certeza = _transicoes(db, g)
    return dict(clipe=n, depende_de={k: x[k] for k in ('anm', 'conteudo', 'trilha', 'mascara', 'fase', 'motor')} | dict(clipes=_alcanca(clipes, n, 'filhos')),
                atinge=dict(clipes=_alcanca(clipes, n, 'tocado_por'), transicoes=_corta([t for t in trans if n in (t['de'], t['para'], t['passagem'])], limite), slots=_usam_grafos(db, [g], limite),
                            vfx=_corta(_q(db, 'select e.ch,e.skin,e.sistema,e.quadro,e.osso from vfx_eventos e join skins s using(ch,skin) where s.grafo=? and e.clipe=?', g, n), limite)),
                incertezas=['Transições: ' + certeza + '.', 'VFX só das skins na amostra da base.'])


def _i_peca(db, tipo, alvo, limite):
    v, campo = catalogo._versao(), 'ossos' if tipo == 'osso' else 'submalhas'
    achados = defaultdict(list)
    for ref, dados in db.execute("select id,dados from idx.detalhe where acao='' and chave>=? and chave<? and dados like ?", (v, v + '\x7f', f'%"{alvo}"%')):
        if any(alvo.lower() == x.lower() for p in json.loads(dados) for x in p[campo] or []):
            s = _slot(db, ref)
            achados[s['skl'] if tipo == 'osso' else s['skn']].append(_id(s))
    if not achados:
        raise ValueError(f'{tipo} {alvo!r} não aparece nas peças indexadas do repouso')
    r = dict(atinge=dict(slots=_corta([x for l in achados.values() for x in l], limite), arquivos=_corta([dict(arquivo=k, slots=len(l)) for k, l in achados.items()], limite)),
             depende_de={}, incertezas=['Só peças ponderadas do repouso, na versão atual das medidas. Osso do corpo sem peça solta não entra.'])
    if tipo == 'osso':
        r['atinge']['vfx'] = _corta(_q(db, 'select ch,skin,sistema,clipe,quadro from vfx_eventos where osso in (?,?)', alvo.lower(), f'{fm.H(alvo.lower()):08x}'), limite)
    return r


def _rig(db, vfx, slot):
    """-> (esqueleto completo do índice, slot de onde ele veio) ou (None, None). O mesmo SKL no mesmo personagem é o mesmo arquivo."""
    l = db.execute("""select i.dados,v.ch,v.skin from idx.acvfx_slot v join skins s on s.ch=v.ch and s.skin=v.skin join idx.acvfx_item i on i.id=v.skl
        where v.ch=? and s.skl=? and v.versao=? order by v.skin<>? limit 1""", (slot['ch'], slot['skl'], vfx.VERSAO, slot['skin'])).fetchone() if vfx and slot['skl'] else None
    return (vfx._abre(l['dados']), _id(l)) if l else (None, None)


def _alvos_no_rig(rig, osso, componente, lado):
    """Nome exato ou parte do membro -> índices no esqueleto. Antebraço é o que começa no cotovelo."""
    if osso:
        r = [i for i, n in enumerate(rig['ossos']) if n.lower() == osso.lower()]
        if not r:
            import difflib
            raise ValueError(f"osso {osso!r} ausente do esqueleto. Parecidos: {', '.join(difflib.get_close_matches(osso, rig['ossos'], 6, .5)) or 'nenhum'}")
        return r
    k = next((j for j, x in (('cotovelo', r'antebra[çc]o|cotovelo'), ('mao', r'm[ãa]os?|punho'), ('ombro', r'bra[çc]o|ombro')) if re.search(rf'\b(?:{x})', componente.lower())), None)
    return [rig['juntas'][k + l] for l in ('_l', '_r') if k and k + l in rig['juntas'] and (not lado or l == {'esquerdo': '_l', 'direito': '_r'}[lado])]


def _i_osso_no_slot(db, modulos, faltas, slot, rig, de, i, limite):
    """Tudo o que depende de um osso neste slot, separado em certo, provável e não determinado. Cada domínio responde pelo que sabe."""
    nomes, pais = rig['ossos'], rig['pais']
    filhos, sobe, abaixo = defaultdict(list), [], []
    for j, p in enumerate(pais):
        filhos[p].append(j)
    j = pais[i]
    while j >= 0 and j not in sobe:
        sobe.append(j)
        j = pais[j]
    fila = list(filhos[i])
    while fila:
        abaixo.append(j := fila.pop(0))
        fila += filhos[j]
    marca = {v: k for k, v in rig['juntas'].items()}
    junta = next((marca[j] for j in (i, *sobe) if j in marca), None)
    lado = {'l': 'esquerdo', 'r': 'direito'}.get((junta or '')[-1:])
    embaixo = {nomes[j].lower() for j in (i, *abaixo)}
    hashes = {f'{fm.H(n):08x}' for n in embaixo}
    e_dele = lambda n: bool(n) and str(n).lower() in embaixo | hashes
    fontes, faltou = {}, []

    def pergunta(d, **o):
        try:
            if d not in modulos:
                raise ValueError(faltas.get(d, 'fora de --dominios'))
            return modulos[d].consultar(db, dict(slot), **o)
        except (Exception, SystemExit) as e:
            faltou.append(f'{d}: {str(e)[:200]}')
            return {}
    r = dict(osso=nomes[i], junta=marca.get(i), trecho_do_braco=junta, cadeia=dict(ate_a_raiz=[nomes[j] for j in sobe], filhos=[nomes[j] for j in filhos[i]], abaixo=_corta([nomes[j] for j in abaixo], limite), evidencia='certo: hierarquia do SKL'))
    fontes['cadeia'] = f'SKL {slot["skl"]}, lido de {de} pelo domínio vfx'

    # pesos: regiões pelo índice, ossos pela malha
    z = pergunta('forma', componente='pesos')
    pesos = ((z.get('detalhe') or {}).get('pesos') or {})
    regioes = [k + '_' + junta[-1] for k in ('braco', 'antebraco', 'mao')[('ombro', 'cotovelo', 'mao').index(junta[:-2]):]] if junta else []
    r['pesos'] = dict(certo=dict(regioes={k: v for k, v in (pesos.get('regioes') or {}).items() if k in regioes}, junta=(pesos.get('juntas') or {}).get(marca.get(i)), ossos={}), nao_determinado=[])
    t0, ordem = time.perf_counter(), [i, *([pais[i]] if pais[i] >= 0 else []), *abaixo][:10]
    for n, j in enumerate(ordem):
        x = pergunta('forma', osso=nomes[j])
        w = ((x.get('detalhe') or {}).get('pesos') or {}).get(nomes[j])
        if w:
            r['pesos']['certo']['ossos'][nomes[j]] = {k: w.get(k) for k in (('com_peso', 'dominantes', 'area_pct', 'por_submalha', 'divide_com', 'passagem') if j == i else ('com_peso', 'dominantes', 'area_pct', 'por_submalha')) if w.get(k) is not None} | ({'lacuna': w['lacuna']} if w.get('lacuna') else {})
        elif not n:                                                       # sem o primeiro, a malha não abriu: os outros também não viriam
            r['pesos']['nao_determinado'].append(f"peso por osso: {(x.get('lacunas') or {}).get('detalhe') or 'sem resposta'}")
            break
        if time.perf_counter() - t0 > 8 and n + 1 < len(ordem):
            r['pesos']['nao_determinado'].append(f'peso de {len(ordem) - n - 1} ossos não lido: limite de 8 s')
            break
    if len(abaixo) + 2 > len(ordem):
        r['pesos']['nao_determinado'].append(f'{len(abaixo) + 1 + (pais[i] >= 0) - len(ordem)} ossos abaixo ficaram fora: peça cada um com --osso')
    fontes['pesos'] = f"SKN {slot['skn']} ({z.get('origem') or z.get('estado')})"

    # encaixes do grafo: valem para arma e contato
    clipes = _clipes(db, slot['grafo']) if slot['grafo'] else {}
    chave = {fm.H(n.lower()): n for n in clipes}
    nome = lambda h: chave.get(int(h, 16), h)
    encaixes, l = [], None
    mov = modulos.get('movimento')
    if mov and slot['grafo']:
        l = db.execute('select dados,versao from idx.mov_grafos where grafo=?', (slot['grafo'],)).fetchone()
        for k, ev in (mov._abrir_pacote(l['dados'])['eventos'] if l and l['versao'] == mov.VERSAO else {}).items():
            for e in ev:
                a, b = e.get('mJointNameToOverride'), e.get('mJointNameToSnapTo')
                if e.get('tipo') == 'JointSnap' and (e_dele(a) or e_dele(b)):
                    encaixes.append(dict(clipe=nome(k), osso=a, encaixa_em=b, inicio=e.get('inicio'), fim=e.get('fim'), sentido='outro osso vem para este ramo' if e_dele(b) and not e_dele(a) else 'este ramo vai para outro osso' if not e_dele(b) else 'dentro do ramo'))
    sem_encaixe = None if l and l['versao'] == mov.VERSAO else 'eventos do grafo fora do índice de movimento'

    # arma
    z = pergunta('forma', componente='rig')
    armas = ((z.get('detalhe') or {}).get('rig') or {}).get('armas')
    if armas is not None and (padrao := getattr(modulos.get('forma'), 'ARMA', None)):  # o adaptador lista só as primeiras; o esqueleto tem todas
        ja = {a['osso'] for a in armas}
        armas = armas + [dict(osso=n, pai=nomes[pais[j]] if pais[j] >= 0 else None, influencia=None) for j, n in enumerate(nomes) if n not in ja and j not in marca and padrao.search(n)]
    acima_de = lambda n: next((j for j, x in enumerate(nomes) if x == n), -1)
    def no_ramo_encaixado(n):
        j, vistos = acima_de(n), set()
        while j >= 0 and j not in vistos:
            vistos.add(j)
            if q := [e for e in encaixes if str(e['osso']).lower() == nomes[j].lower() and e['sentido'].startswith('outro')]:
                return sorted({e['clipe'] for e in q})
            j = pais[j]
    certas = [a for a in armas or [] if e_dele(a['osso'])]
    provaveis = [dict(osso=a['osso'], nos_clipes=q, motivo='encaixada neste ramo por evento do grafo, só nesses clipes') for a in armas or [] if not e_dele(a['osso']) and (q := no_ramo_encaixado(a['osso']))]
    resto = [a['osso'] for a in armas or [] if not e_dele(a['osso']) and a['osso'] not in {x['osso'] for x in provaveis}]
    r['arma'] = dict(certo=_corta(certas, limite), provavel=_corta(provaveis, limite), nao_determinado=[] if armas is not None else ['ossos de arma: o domínio forma não respondeu'], nota='O osso de arma é reconhecido pelo nome. Descer do osso é certo; empunhar, não.')
    if resto:
        r['arma']['nao_determinado'].append(f"{len(resto)} ossos de arma não descem daqui nem se encaixam ({', '.join(resto[:6])}). Podem imitar a mão por animação própria: confira com ./f acervo consultar {_id(slot)} \"arma na corrida\"")
    fontes['arma'] = 'rig do domínio forma e JointSnap do grafo'

    # contatos
    r['contatos'] = dict(certo=dict(encaixes=_corta(encaixes, limite) if sem_encaixe is None else None), provavel=[],
                         nao_determinado=[*([sem_encaixe] if sem_encaixe else []), 'Toque da malha do braço no corpo, na arma ou no chão: nenhum domínio do acervo mede superfície com superfície.'])
    fontes['contatos'] = f"eventos do grafo {slot['grafo']}"

    # clipes
    tocam = {n for n, c in clipes.items() if c['anm']}
    mascaras = {}
    for m in db.execute('select mascara,pesos,ossos from mascaras where grafo=?', (slot['grafo'],)):
        w = json.loads(m['pesos'])
        mascaras[m['mascara']] = w[i] if len(w) == len(nomes) else None        # a máscara segue a ordem dos ossos do SKL
    fora = sorted(n for n in tocam if mascaras.get(clipes[n]['mascara']) == 0)
    linhas, medida = [], None
    if junta:
        medida = pergunta('movimento', componente='mao' if junta.startswith('mao') else 'braco', lado=lado)
    else:
        z = pergunta('movimento', osso=nomes[i])
        if z.get('pecas_com_o_osso'):
            medida = pergunta('movimento', componente=z['pecas_com_o_osso'][0])
        else:
            faltou.append('movimento: o osso não está no braço e, sem o modelo local, não dá para saber de que peça ele é')
    if medida and medida.get('colunas') and medida.get('linhas'):
        c = medida['colunas']
        linhas = [x for x in (dict(zip(c, v)) for v in medida['linhas']) if x['clipe'] not in fora]
    mexem = sorted((x for x in linhas if (x.get('giro') or 0) >= 1), key=lambda x: -(x.get('amplitude') or 0))
    r['clipes'] = dict(certo=dict(mascara_exclui=_corta(fora, limite), mascaras={k: v for k, v in mascaras.items()}, com_anm=len(tocam)),
                       provavel=dict(total=len({x['clipe'] for x in mexem}), criterio='a peça do osso gira 1 grau ou mais no clipe. O giro é o maior entre os ossos da peça, não só o deste',
                                     mais_amplos=_corta([{k: x.get(k) for k in ('clipe', 'peca', 'categoria', 'amplitude', 'giro')} for x in mexem], limite)),
                       nao_determinado=dict(sem_medida=_corta(sorted(tocam - set(fora) - {x['clipe'] for x in linhas}), limite)))
    fontes['clipes'] = f"grafo {slot['grafo']}, máscaras da base e medidas do domínio movimento ({(medida or {}).get('estado')})"

    # emissores
    z = pergunta('vfx', osso=nomes[i], top=limite)
    r['emissores'] = dict(certo=[], provavel=[], nao_determinado=[])
    if 'sistemas' in z:
        for x in z['sistemas']:
            d = [{k: v.get(k) for k in ('origem', 'clipe', 'feitico', 'quadro', 'ate', 'osso', 'alvo') if v.get(k) is not None} for v in (x.get('disparos') or {}).get('itens') or []]
            e = {k: (x.get('emissores') or {}).get(k) for k in ('total', 'ativos', 'presos')}
            y = dict(id=x.get('id'), emissores=e, disparos=d)
            if d and all(v.get('origem') == 'condicao' for v in d):
                r['emissores']['provavel'].append(y | dict(motivo='preso a este ramo, mas só aparece se a condição da skin valer'))
            elif d:
                r['emissores']['certo'].append(y)
            else:
                r['emissores']['provavel'].append(y | dict(motivo=f"nasce de {', '.join(x.get('pais') or ['outro sistema'])}, que está neste ramo"))
        casaram = ((z.get('denominadores') or {}).get('sistemas') or {}).get('casaram')
        r['emissores']['total'] = casaram
        mudos = ((z.get('contagens') or {}).get('sistemas') or {}).get('sem_disparo_conhecido')
        if mudos:
            r['emissores']['nao_determinado'].append(f'{mudos} sistemas do slot são chamados pelo código do jogo: o osso não está nos arquivos')
        r['emissores']['nao_determinado'] += [f"{v.get('sistema') or 'vínculo'}: {v.get('estado')}" for v in (z.get('vinculos') or [])[:limite]]
        duvida = {(v.get('sistema'), v.get('quadro')): v for v in [*((z.get('incertos') or {}).get('itens') or []), *((z.get('braco') or {}).get('incertos') or [])]}
        r['emissores']['nao_determinado'] += [f"{v.get('sistema') or 'vínculo'}: {v.get('motivo') or (v.get('tempo') or {}).get('motivo') or 'incerto'}" for v in list(duvida.values())[:limite]]
    else:
        r['emissores']['nao_determinado'].append(f"efeitos: {z.get('estado') or 'sem resposta'}. Rode ./f acervo indexar {_id(slot)} --dominios vfx")
    fontes['emissores'] = 'BIN da skin e do grafo, pelo domínio vfx. Emissor preso ao osso ou a um descendente'
    return r | dict(fontes=fontes, lacunas=list(dict.fromkeys(faltou)))


def _i_osso(db, modulos, faltas, alvo, limite):
    """Um osso em todos os esqueletos já indexados. O que falta indexar é dito: não achar aqui não prova ausência no jogo."""
    vfx, achados, sem_dono, nomes = modulos.get('vfx'), [], [], set()
    por_skl = defaultdict(list)
    for s in db.execute('select ch,skin,skl,grafo from skins where skl is not null order by ch,skin'):
        por_skl[s['ch'], s['skl']].append(s)
    lidos = {}
    for v in db.execute('select v.ch,v.skin,v.skl item,s.skl from idx.acvfx_slot v join skins s on s.ch=v.ch and s.skin=v.skin where v.skl is not null and v.versao=? order by v.ch,v.skin', (vfx.VERSAO,)) if vfx else []:
        lidos.setdefault((v['ch'], v['skl']), v['item'])
    abertos = {}
    for (ch, skl), item in lidos.items():
        if item not in abertos:
            abertos[item] = vfx._abre(db.execute('select dados from idx.acvfx_item where id=?', (item,)).fetchone()[0])
        g = abertos[item]
        i = next((j for j, n in enumerate(g['ossos']) if n.lower() == alvo.lower()), None)
        if i is None:
            nomes.update(g['ossos'])
            continue
        achados.append(dict(ch=ch, skl=skl, osso=g['ossos'][i], pai=g['ossos'][g['pais'][i]] if g['pais'][i] >= 0 else None, filhos=[n for n, p in zip(g['ossos'], g['pais']) if p == i][:12],
                            junta=next((k for k, j in g['juntas'].items() if j == i), None), slots=[_id(s) for s in por_skl[ch, skl]]))
    slots = [x for a in achados for x in a['slots']]
    try:
        pecas = _i_peca(db, 'osso', alvo, limite)['atinge']['slots']
    except ValueError:
        pecas = None                                                      # as peças do repouso não guardam osso do corpo
    total, n = sum(map(len, por_skl.values())), sum(len(por_skl[k]) for k in lidos)
    r = dict(estado='encontrado' if achados or pecas else 'não encontrado no que está indexado',
             atinge=dict(esqueletos=_corta(achados, limite), slots=_corta(slots, limite), como_peca_solta=pecas,
                         vfx_na_base=_corta(_q(db, 'select ch,skin,sistema,clipe,quadro from vfx_eventos where osso in (?,?)', alvo.lower(), f'{fm.H(alvo.lower()):08x}'), limite)),
             depende_de=dict(pais=dict(Counter(a['pai'] for a in achados).most_common(8))),
             cobertura=dict(esqueletos_indexados=len(lidos), esqueletos_na_base=len(por_skl), slots_com_esqueleto_indexado=n, slots_com_esqueleto=total, percentual_de_slots=round(100 * n / max(total, 1), 2),
                            aviso='Slot não indexado com o mesmo SKL do mesmo personagem entra como coberto: é o mesmo arquivo.'),
             incertezas=['O mesmo nome não garante a mesma função em outro esqueleto. `junta` diz onde o papel foi reconhecido.', 'Para pesos, arma, clipes e efeitos, use ./f acervo impacto personagem/slot --osso NOME.'])
    if n < total:
        r['incertezas'].insert(0, f'{total - n} slots com esqueleto ainda não indexado podem ter este osso. Rode ./f acervo indexar ID --dominios vfx')
    if faltas:
        r['incertezas'].append('domínios indisponíveis: ' + ', '.join(faltas))
    if not achados:
        import difflib
        r['parecidos'] = difflib.get_close_matches(alvo, sorted(nomes), 8, .6)
    return r


def _i_recurso(db, alvo, limite):
    p = alvo.lower()
    h = p if re.fullmatch('[0-9a-f]{16}', p) else f'{fm.hash_caminho(p):016x}'
    q = db.execute('select n,caminho from idx.acervo_recursos where hash=?', (h,)).fetchone()
    caminho = (q and q[1]) or p
    emissores = _q(db, 'select ch,skin,sistema,nome from vfx_emissores where ? in (textura,tex_cor,tex_mult,malha)', caminho)
    bins = [tuple(x) for x in db.execute('select r.bin,r.situacao from idx.acervo_refs r where r.recurso=?', (q[0],))] if q else []
    if not bins and not emissores:
        raise ValueError(f'recurso sem citação nos BIN já lidos nem na amostra de VFX: {alvo}')
    return dict(caminho=caminho, hash=h, situacao=[SITUACAO[s] for s in sorted({s for _, s in bins})], depende_de={},
                atinge=dict(bins=len(bins), slots=_corta(_slots_dos_bins(db, [b for b, _ in bins]), limite), emissores=_corta(emissores, limite)), cobertura_de_recursos=_cob_wads(db),
                incertezas=['Vale para os WAD já lidos no domínio recursos.', 'Slot que chega ao recurso por BIN ligado pode não usá-lo.'])


def _i_sistema(db, alvo, limite):
    s = _q(db, 'select ch,skin,sistema,papel,slot,hash,disparo,emissores from vfx_sistemas where lower(sistema)=lower(?) or hash=?', alvo, alvo.lower())
    if not s:
        raise ValueError('sistema ausente da amostra de VFX da base: ' + alvo)
    onde = [(x['ch'], x['skin'], x['sistema']) for x in s]
    rec = {c for k in onde for x in db.execute('select textura,tex_cor,tex_mult,malha from vfx_emissores where ch=? and skin=? and sistema=?', k) for c in x if isinstance(c, str)}
    ev = [dict(x) for k in onde for x in db.execute('select ch,skin,clipe,quadro,osso from vfx_eventos where ch=? and skin=? and sistema=?', k)]
    return dict(depende_de=dict(recursos=_corta(sorted(rec), limite)), atinge=dict(sistemas=_corta(s, limite), clipes=_corta(ev, limite)),
                incertezas=['A base mede VFX em uma amostra de slots. Outras skins podem usar o mesmo sistema.'])


def impacto(alvo, limite=40, **opcoes):
    """Quem é atingido se o alvo mudar e do que ele depende. Formatos em ALVOS."""
    tipo, dois, valor = alvo.partition(':')
    por_osso = tipo == 'osso' or '/' in alvo and not dois and (opcoes.get('osso') or opcoes.get('componente'))
    with _sessao(('movimento', 'forma', 'vfx') if por_osso else ()) as (db, patch, modulos, faltas):
        if not dois:
            valor = alvo.lower()
            if '/' in alvo:
                s = _slot(db, alvo)
                tipo, v = 'slot', _parentes(db, s, limite)
                r = dict(depende_de={k: s[k] for k in ('skl', 'skn', 'grafo')} | dict(pai=v['pai'], bin=_raiz(s)),
                         atinge=dict(filhos=v['filhos'], **{k: v[k] for k in ('mesmo_grafo', 'mesmo_skl', 'mesmo_skn')}),
                         incertezas=['Quem compartilha SKL, SKN ou grafo só é atingido se o arquivo compartilhado mudar.'])
                if por_osso:
                    osso, comp, lado = (opcoes.get(k) for k in ('osso', 'componente', 'lado'))
                    rig, de = _rig(db, modulos.get('vfx'), s)
                    alvos = _alvos_no_rig(rig, osso, comp, lado) if rig else []
                    p = _pecas(db, s, comp, osso)
                    if not p and not alvos:
                        raise ValueError('peça ausente do repouso indexado deste slot e ' + ('sem osso correspondente no esqueleto' if rig else f'esqueleto fora do índice: rode ./f acervo indexar {_id(s)} --dominios vfx,forma,movimento'))
                    r['atinge'] = dict(mesma_malha=v['mesmo_skn'], mesmo_esqueleto=v['mesmo_skl'])
                    if p:
                        r['pecas'] = _corta(p, limite)
                    if alvos:
                        r['ossos'] = [_i_osso_no_slot(db, modulos, faltas, s, rig, de, i, limite) for i in alvos]
                        r['classes'] = dict(certo='escrito no arquivo ou calculado direto dele', provavel='depende de uma regra, dita ao lado', nao_determinado='nenhum domínio respondeu. Não é zero')
                    elif not rig:
                        r['incertezas'].append(f'Esqueleto completo fora do índice: sem a cadeia do osso. Rode ./f acervo indexar {_id(s)} --dominios vfx')
            else:
                if not _um(db, 'select 1 from campeoes where ch=?', valor):
                    raise ValueError(f'alvo desconhecido: {alvo}. Use {ALVOS}')
                tipo = 'personagem'
                fora = _q(db, '''select distinct o.ch,o.skin from skins s join skins o on o.ch<>s.ch and (o.skl=s.skl or o.skn=s.skn) where s.ch=? order by 1,2''', valor)
                anm = _q(db, f'''select distinct {CH.format('c.grafo')} ch from anms a join clipes c on c.anm=a.anm where a.ch=? and {CH.format('c.grafo')}<>a.ch order by 1''', valor)
                r = dict(depende_de=dict(wad=_um(db, 'select wad from campeoes where ch=?', valor)), atinge=dict(slots=_um(db, 'select count(*) from skins where ch=?', valor),
                         grafos=_um(db, 'select count(*) from grafos where ch=?', valor), slots_de_outros_com_a_mesma_geometria=_corta([_id(x) for x in fora], limite), outros_que_tocam_seus_anm=[x['ch'] for x in anm]),
                         incertezas=['O dono de um ANM na base é o primeiro personagem que o cita.'])
        elif tipo == 'grafo':
            r = _i_grafo(db, valor.lower(), limite)
        elif tipo in ('anm', 'conteudo'):
            r = _i_anm(db, tipo, valor.lower(), limite)
        elif tipo in ('clipe', 'mascara', 'trilha', 'fase'):
            r = _i_no_grafo(db, tipo, valor, limite)
        elif tipo in ('skl', 'skn'):
            outro = 'skn' if tipo == 'skl' else 'skl'
            s = _q(db, f'select ch,skin,{outro} o,grafo from skins where {tipo}=? order by ch,skin', valor.lower())
            if not s:
                raise ValueError(f'{tipo} ausente da base: {valor}')
            r = dict(depende_de={}, atinge=dict(slots=_corta([_id(x) for x in s], limite), **{outro: sorted({x['o'] for x in s if x['o']})}, grafos=sorted({x['grafo'] for x in s if x['grafo']})), incertezas=[])
            if tipo == 'skl':
                r['atinge']['anms_medidos_nele'] = _um(db, 'select count(*) from medidas where skl=?', valor.lower())
                r['incertezas'].append('Mudar a ordem ou o número de ossos também atinge as máscaras dos grafos listados.')
        elif tipo == 'osso':
            r = _i_osso(db, modulos, faltas, valor, limite)
        elif tipo == 'submalha':
            r = _i_peca(db, tipo, valor, limite)
        elif tipo == 'recurso':
            r = _i_recurso(db, valor, limite)
        elif tipo == 'sistema':
            r = _i_sistema(db, valor, limite)
        else:
            raise ValueError(f'tipo desconhecido: {tipo}. Use {ALVOS}')
        return dict(alvo=alvo, tipo=tipo, **r, procedencia=_procedencia(patch))


# ------------------------------------------------------------------ deformação da pele
def deformacao(alvo=None, *, acao=None, clipe=None, regiao=None, lado=None, osso=None, fase=None, inicio=None, fim=None, morfologia=None, funcao=None, parametro=None, detalhe=False, mapa=False, prancha=None, comparar=None, pacote=None,
               limite=None, pular=0):
    """Onde e quando a pele deforma. Sem alvo, os padrões da biblioteca. `ahri/0`: um slot. `evento:ID`: uma ocorrência ou análise. Outro nome é um projeto de skins/, medido na hora por `deformacoes.projeto`.

    parametro='lista' diz o que este domínio mede; outro nome troca as ocorrências pelos valores e pela estatística dele.
    mapa: o panorama de `deformacoes.mapa` para o alvo (`ahri`, `ahri/0`) ou para todos os slots. Os parâmetros de lá são os históricos do acervo inteiro, com nomes próprios: vão sem conferir contra a lista daqui.
    prancha: PNG do projeto ou do slot. No slot quem mede e desenha é `deformacoes.prancha_acervo`.
    Opção que o alvo não usa é recusada: ignorada em silêncio, a resposta pareceria filtrada."""
    dadas = {k: v for k, v in dict(acao=acao, clipe=clipe, regiao=regiao, lado=lado, osso=osso, fase=fase, inicio=inicio, fim=fim, morfologia=morfologia, funcao=funcao, parametro=parametro, detalhe=detalhe or None, prancha=prancha,
                                   comparar=comparar, pacote=pacote, pular=pular or None).items() if v is not None}
    lista = not mapa and str(parametro or '').strip().lower() in ('lista', 'listar')
    tipo = 'mapa' if mapa else 'lista de parâmetros' if lista else 'biblioteca' if not alvo else 'evento' if alvo.startswith('evento:') else 'slot' if '/' in alvo else 'projeto'
    usa = {'mapa': ('parametro', 'pular'), 'lista de parâmetros': ('parametro',), 'biblioteca': ('acao', 'regiao', 'lado', 'osso', 'inicio', 'fim', 'morfologia', 'funcao', 'parametro'), 'evento': ('detalhe', 'pular'),
           'slot': ('acao', 'clipe', 'regiao', 'lado', 'osso', 'inicio', 'fim') + (('prancha',) if prancha is not None else ('fase', 'parametro', 'detalhe', 'pular')), 'projeto': ('acao', 'clipe', 'regiao', 'detalhe', 'prancha', 'comparar', 'pacote')}[tipo]
    if fora := [k for k in dadas if k not in usa]:
        raise ValueError(f"--{', --'.join(fora)} não vale para {tipo}. Aqui valem --{', --'.join(usa)}")
    if tipo == 'projeto':
        if ('acao' in dadas) == ('clipe' in dadas):
            raise ValueError('diga a ação do projeto: --acao E, --acao Q ou --clipe NOME')
        return _da_deformacao('projeto', 'diagnóstico de projeto').diagnosticar(alvo, acao or clipe, regiao=regiao, detalhe=detalhe, prancha=prancha, limite=limite or 5, comparar=comparar, pacote=pacote)
    if tipo == 'slot' and 'acao' in dadas and dadas.keys() & {'clipe', 'fase'}:
        raise ValueError('--acao não combina com --clipe, e --fase vale para um clipe: troque --acao por --clipe')
    if tipo == 'slot' and prancha is not None:
        if Path(prancha).suffix.lower() != '.png':
            raise ValueError('a prancha é um PNG')
    with _sessao(('deformacao',)) as (db, patch, modulos, faltas):
        if faltas:
            raise ValueError('deformação indisponível: ' + faltas['deformacao'])
        m, tabelas = modulos['deformacao'], ('skins', 'clipes', 'medidas', 'idx.def_*')
        if tipo == 'slot' and parametro is not None:
            m._parametro(parametro)                                             # recusa antes: dentro de `_consultas` o erro viraria só um estado
        if tipo == 'mapa':
            r, tabelas = _da_deformacao('mapa', 'panorama').mapa(db, _slots(db, [alvo] if alvo else ()), parametro=parametro, limite=limite or 10, pular=pular), ()      # a procedência dos números é a que o panorama declarar
        elif lista:
            r = m.parametros()
        elif tipo == 'biblioteca':
            r = m.padroes(db, limite=limite or 5, **dadas)
        elif tipo == 'evento':
            r = m.evento(db, alvo.partition(':')[2], detalhe, limite or 12, pular)
        elif prancha is not None:                                               # a rotina mede o recorte e desenha: aqui não se mede de novo
            r = _da_deformacao('prancha_acervo', 'prancha do acervo').gerar(db, _slot(db, alvo), acao=acao, clipe=clipe, regiao=regiao, lado=lado, osso=osso, inicio=inicio, fim=fim, saida=prancha)
        else:
            slot = _slot(db, alvo)
            if clipe is None and (inicio is not None or fim is not None):       # vários clipes não têm um relógio só: a janela é a fração de cada um
                x, relogio = dict(consulta=m.consultar(db, slot, limite=limite or 5, **dadas)), 'fração de cada clipe'
            else:
                x, relogio = _consultas(db, slot, modulos, faltas, dadas | dict(limite=limite or 5))
                x = x['deformacao']
                if x['consulta'].get('estado') == 'falha':                      # é o único domínio pedido: falha não pode sair como resposta
                    raise ValueError('consulta de deformação falhou: ' + x['consulta']['erro'])
            r = x | dict(id=_id(slot), quadros_do_relogio=relogio)
        return r | dict(alvo=alvo, tipo=tipo, procedencia=_procedencia(patch, *tabelas))


def _da_deformacao(modulo, nome):
    try:
        return importlib.import_module(f'{__package__}.deformacoes.{modulo}')
    except ImportError as e:
        raise ValueError(f'{nome} indisponível: {e}') from None


GUIA_VFX = projeto.RAIZ / 'docs/guia_vfx.json'
CAMPOS_GUIA = ('id', 'eixo', 'paginas', 'principio', 'contexto', 'metricas', 'limites', 'fonte', 'url', 'revisao')


def guia_vfx(termo=None, limite=None, pular=0):
    """O guia de efeitos guardado em docs/guia_vfx.json, sem rede e sem banco. termo: id exato, eixo ou palavras, que têm de aparecer todas.

    Cada verbete sai em duas partes que não se confundem: `recomendacao` é o princípio, com página e fonte; `proposta_quantitativa` é a conta sugerida para medi-lo, que orienta a investigação e não aprova nem reprova."""
    onde = GUIA_VFX.relative_to(projeto.RAIZ)
    try:
        bruto = GUIA_VFX.read_bytes()
        L = json.loads(bruto)
    except FileNotFoundError:
        raise ValueError(f'guia de VFX ausente: falta {onde}') from None
    except ValueError as e:
        raise ValueError(f'{onde} não é JSON válido: {e}') from None
    if not isinstance(L, list) or not all(isinstance(x, dict) for x in L):
        raise ValueError(f'{onde} precisa ser uma lista de objetos')
    if ruins := [f"{x.get('id') or 'item ' + str(i)} sem {', '.join(f)}" for i, x in enumerate(L) if (f := [k for k in CAMPOS_GUIA if k not in x])]:
        raise ValueError(f'{onde} fora do contrato: ' + '; '.join(ruins[:5]))
    if dobro := [k for k, n in Counter(str(x['id']) for x in L).items() if n > 1]:
        raise ValueError(f'{onde} repete o id ' + ', '.join(dobro[:5]))
    alvo = _sem_acento(termo or '').strip()
    achados = [x for x in L if _sem_acento(x['id']) == alvo]
    if not achados:
        textos = [(x, _sem_acento(f"{x['id']} {x['eixo']}"), _sem_acento(json.dumps([x[k] for k in ('principio', 'contexto', 'metricas', 'limites')], ensure_ascii=False))) for x in L]
        palavras = alvo.split()
        achados = [x for x, nome, texto in sorted(textos, key=lambda y: -sum(p in y[1] for p in palavras)) if all(p in nome or p in texto for p in palavras)]
    itens = [dict(id=x['id'], eixo=x['eixo'], recomendacao=dict(principio=x['principio'], contexto=x['contexto'], paginas=x['paginas'], fonte=x['fonte'], url=x['url'], revisao=x['revisao']),
                  proposta_quantitativa=dict(metricas=x['metricas']) if x['metricas'] else None, limites=x['limites']) for x in achados]
    n = limite or 40
    return dict(estado='ok' if itens else 'sem_resultado', tipo='guia de VFX', termo=termo or None, total=len(itens), pular=pular, itens=itens[pular:pular + n], eixos=dict(Counter(str(x['eixo']) for x in L)),
                como_ler=dict(recomendacao='princípio da fonte citada, na página dada. É orientação artística, não regra do jogo', proposta_quantitativa='medida sugerida para investigar o princípio. Não é número da fonte, salvo se o próprio texto disser, e não aprova nem reprova; null é sem proposta'),
                procedencia=dict(arquivo=str(onde), sha256=hashlib.sha256(bruto).hexdigest(), verbetes=len(L)))


def _sem_acento(s):
    from .catalogo_termos import normal
    return normal(str(s))


# ------------------------------------------------------------------ recorte de ação: uma receita, qualquer skin
PADRAO_VFX = ('disparo', 'fim_do_evento', 'vida_ms', 'pico_ms', 'visivel_ms', 'papel')


def recorte_acao(ids, receita, *, detalhe=False, limite=None):
    """Aplica uma receita de `recorte_acao` a um ID ou a uma lista deles. receita: dict ou caminho do JSON. A mesma receita serve a qualquer slot: nada nela diz de que campeão é."""
    from . import recorte_acao as ra
    ids, arquivo = [ids] if isinstance(ids, str) else list(ids), None
    if not isinstance(receita, dict):
        arquivo = str(receita)
        try:
            receita = json.loads(Path(receita).read_text(encoding='utf-8'))
        except ValueError as e:
            raise ValueError(f'{arquivo} não é JSON válido: {e}') from None
    receita = ra.conferir(receita | (dict(limite=limite) if limite and isinstance(receita, dict) else {}))
    if not ids:
        raise ValueError('diga em que skins aplicar a receita: ahri/0, ou vários IDs')
    if soltos := [i for i in ids if '/' not in i]:
        raise ValueError(f"{', '.join(soltos)}: a receita se aplica a slots, um a um, como ahri/0. Personagem inteiro ou projeto não entra aqui")
    guia = {t: [dict(id=x['id'], principio=x['recomendacao']['principio'], paginas=x['recomendacao']['paginas'], proposta_quantitativa=x['proposta_quantitativa']) for x in guia_vfx(t)['itens']] for t in receita['guia']}
    usa = dict.fromkeys(['movimento', *(ra.MODULO[d] for d in ra.BLOCOS if d in receita)])
    with _sessao(tuple(usa)) as (db, patch, modulos, faltas):
        slots = list({_id(s): s for s in (_slot(db, i) for i in ids)}.values())
        r = ra.aplicar(db, slots, receita, modulos, _no_relogio, detalhe)
        return r | dict(guia=guia or None, arquivo=arquivo, indisponiveis=faltas, procedencia=_procedencia(patch, 'skins', 'clipes', 'anms', 'idx.mov_*', *(['idx.def_*'] if 'deformacao' in usa else []), *(['idx.acvfx_*', 'vfx_sistemas'] if 'vfx' in usa else []), cliente=True))


def vfx(ids, *, acao=None, clipe=None, parametro=None, fase=None, inicio=None, fim=None, lado=None, osso=None, componente=None, detalhe=False, limite=None):
    """Os efeitos de uma ação, no relógio do clipe e no do próprio efeito: a receita que só tem o bloco vfx. parametro: nomes separados por vírgula, ou 'lista'."""
    from . import recorte_acao as ra
    nomes = [x for x in re.split(r'[,\s]+', parametro or '') if x]
    if [x.lower() for x in nomes] in (['lista'], ['listar']):
        return ra.parametros_vfx()
    janela = {k: v for k, v in dict(fase=fase, inicio=inicio, fim=fim).items() if v is not None}
    bloco = {k: v for k, v in dict(parametros=nomes or list(PADRAO_VFX), lado=lado, osso=osso, componente=componente).items() if v is not None}
    return recorte_acao(ids, dict(versao=ra.VERSAO, selecao=dict(acao=acao, clipe=clipe), janela=janela, vfx=bloco), detalhe=detalhe, limite=limite)


# ------------------------------------------------------------------ linha de comando
def registrar(cmd):
    cmd('acervo', executar, 'inventário integral do jogo: todos os slots, vínculos, lacunas e lote retomável por domínio. inventariar (totais ou --lista), '
        'indexar (amostra fixa, IDs ou --todos), cobertura (matriz por skin e domínio), ficha ID, comparar ID ID (sempre situa os dois no catálogo), impacto ALVO, consultar ID "pedido em português", deformacao [PROJETO, ID ou evento:ID], '
        'proporcoes avaliar PROJETO ou ID, proporcoes indexar [IDs] e proporcoes cobertura',
        ('operacao', dict(choices=['inventariar', 'indexar', 'cobertura', 'ficha', 'comparar', 'impacto', 'consultar', 'deformacao', 'proporcoes'])),
        ('alvos', dict(nargs='*', help='ahri (todos os slots) ou ahri/0. Em consultar: o ID e o pedido entre aspas. Em impacto: ' + ALVOS + '. Em deformacao: nome do projeto, ahri/0 (vários com --recorte ou --vfx), evento:ID ou nada, para os padrões da biblioteca')),
        ('--lista', dict(choices=list(LISTAS), help='inventariar: mostra as linhas deste tipo em vez dos totais')),
        ('--limite', dict(type=int, help='indexar: tamanho da amostra (24) ou máximo de slots pendentes nesta rodada; nas consultas: itens por lista (40)')),
        ('--pular', dict(type=int, default=0, help='inventariar, cobertura e deformacao (mapa, slot, evento e guia): começa depois de N linhas')),
        ('--dominios', dict(help='separados por vírgula: ' + ', '.join(DOMINIOS) + '. Sem isto, esses todos. Só quando citados: ' + ', '.join(SOB_PEDIDO) + ' (linha_vfx precisa do vfx indexado)')),
        ('--todos', dict(action='store_true', help='indexar: os 15.329 slots, inclusive sem malha; cobertura: matriz completa')),
        ('--matriz', dict(action='store_true', help='cobertura: uma linha por slot, paginada por --limite e --pular')),
        ('--repetir-falhas', dict(action='store_true', help='indexar: tenta de novo o que falhou; sem IDs nem --todos, só isso')),
        ('--bloco', dict(type=int, default=25, help='indexar: slots por transação, encerrada também a cada 2 s')),
        ('--piso-gb', dict(type=float, default=5., help='indexar: para com menos GiB livres que isto')),
        ('--teto-gb', dict(type=float, default=2., help='indexar: para se o índice crescer mais GiB que isto na rodada')),
        ('--clipe', dict(help='ficha, comparar e consultar: nome do clipe, do arquivo ou a categoria')), ('--osso', dict(help='osso exato')),
        ('--lado', dict(choices=['esquerdo', 'direito'])), ('--inicio', dict(type=float, help='começo da janela, de 0 a 1: fração da fase, ou do clipe sem --fase. Os domínios medem os mesmos quadros')),
        ('--fim', dict(type=float, help='fim da janela, na mesma unidade')), ('--fase', dict(choices=['clipe', 'apoio_direito', 'apoio_esquerdo'], help='a que se refere a janela')),
        ('--componente', dict(help='peça: tentaculo, cauda, L_WhipA')), ('--acao', dict(help='deformacao: Q, W, E, R, run, attack… ou nome do clipe')),
        ('--regiao', dict(help='deformacao: peito, antebraco, coxa…')), ('--detalhe', dict(action='store_true', help='deformacao: refaz a conta e traz as curvas')),
        ('--prancha', dict(help='deformacao de projeto ou de slot (ahri/0): caminho do PNG')), ('--comparar', dict(help='deformacao de projeto: outro projeto, além do original e da última aprovação')),
        ('--pacote', dict(help='deformacao de projeto: .fantome a medir no lugar da construção')),
        ('--parametro', dict(help='deformacao: "lista" mostra os parâmetros novos, com unidade, referência e tolerância; um nome (s1, area, braco.fracao_ativa) traz valores e estatística. Com --mapa, o parâmetro histórico do panorama')),
        ('--mapa', dict(action='store_true', help='deformacao: panorama de todos os slots, ou de um personagem ou skin, com os parâmetros históricos do acervo e o que falta medir')),
        ('--recorte', dict(metavar='ARQUIVO.json', help='deformacao de um ou mais slots: aplica uma receita de movimento, pele e efeito no mesmo relógio. Exemplo em docs/recorte_acao.json. Com --parametro lista, o que a receita aceita')),
        ('--vfx', dict(action='store_true', help='deformacao de slot: os efeitos da ação, com --acao ou --clipe. --parametro lista mostra os parâmetros deles; vários vão separados por vírgula')),
        ('--guia-vfx', dict(nargs='?', const='', metavar='TERMO', help='deformacao: guia de efeitos guardado no projeto, sem rede. Um id, um eixo ou palavras; sem termo, tudo. Separa a recomendação da fonte da proposta de medida')),
        ('--versao', dict(choices=['nova', 'partida', 'original', 'previa'], help='proporcoes avaliar PROJETO: qual versão. Sem isto, a nova; previa é a que está ao vivo e não vale como prova')),
        ('--morfologia', dict(help='deformacao sem alvo: bípede, quadrúpede…')), ('--funcao', dict(help='deformacao sem alvo: fighter, mage, campeao…')), ('--json', dict(action='store_true', help='uma linha, para programas')), projeto=False)


DA_DEFORMACAO = ('acao', 'clipe', 'regiao', 'lado', 'osso', 'fase', 'inicio', 'fim', 'morfologia', 'funcao', 'parametro', 'detalhe', 'mapa', 'prancha', 'comparar', 'pacote', 'limite', 'pular')


def _postas(a, menos=()):
    """As opções de deformacao que vieram na linha e não estão em `menos`"""
    return ['--' + k for k in DA_DEFORMACAO if k not in menos and (v := getattr(a, k)) is not None and v is not False and not (k == 'pular' and v == 0)]


def _recorte_da_linha(a):
    if a.recorte is not None and a.vfx or a.guia_vfx is not None:
        raise ValueError('--recorte, --vfx e --guia-vfx são pedidos diferentes: use um por vez. A receita já tem os blocos vfx e guia')
    lista = str(a.parametro or '').strip().lower() in ('lista', 'listar')
    vale = ('parametro',) if lista else ('detalhe', 'limite') if a.recorte is not None else ('acao', 'clipe', 'lado', 'osso', 'fase', 'inicio', 'fim', 'parametro', 'detalhe', 'limite')
    if fora := _postas(a, vale) + (['--componente'] if a.componente and (lista or a.recorte is not None) else []):
        raise ValueError(f"{', '.join(fora)} não vale aqui" + ('. O que filtrar vai escrito na receita' if a.recorte is not None else ''))
    if a.recorte is None:
        return vfx(a.alvos, componente=a.componente, **{k: getattr(a, k) for k in ('acao', 'clipe', 'lado', 'osso', 'fase', 'inicio', 'fim', 'parametro', 'detalhe', 'limite')})
    if lista:
        from . import recorte_acao as ra
        return ra.parametros()
    return recorte_acao(a.alvos, a.recorte, detalhe=a.detalhe, limite=a.limite)


def _do_projeto(alvo, versao):
    """As proporções de uma versão de projeto contra a partida que a investigação mediu, o original e o acervo. Só lê."""
    from . import estado, integral, validacao_proporcoes as vp
    P = projeto.Projeto(alvo, leitura=True)
    base = integral.consultar(P.pasta)
    if base['estado'] != 'ok':
        raise ValueError(f'COMPARAÇÃO RECUSADA, catálogo inconclusivo: {base["motivo"]}')
    mapa = integral.modelos(P.cfg)
    partida = None
    for x in reversed([x for x in estado.ler(P.pasta)['pedidos'] if x['situacao'] == 'aberto'] if (P.pasta / 'estado.json').is_file() else []):
        inv = integral.ler(P.pasta / '.investigacao' / f"{x['id']}.json") or {}
        L = integral.arquivos_do_plano(P.pasta, inv)
        if len(L) == 2 and all(f.is_file() and integral.sha(f) == s for f, s in L) and (partida := integral.ler(L[1][0]).get('proporcoes')):
            break
    previa = P.arquivos_previa() if versao == 'previa' else {}
    if versao == 'previa' and not previa:
        raise ValueError('nenhuma prévia ao vivo agora. Sem --versao, avalia a versão construída')
    if versao == 'partida' and not partida:
        raise ValueError('nenhum pedido aberto tem a partida medida. Ela é medida ao concluir a investigação, antes da edição')
    original = vp.medir(mapa, P.orig)
    medidos = original if versao == 'original' else partida if versao == 'partida' else vp.medir(mapa, lambda rel: previa.get(rel) or P.novo(rel))
    return vp.leitura(P.nome, versao, medidos, None if versao in ('partida', 'original') else partida, None if versao == 'original' else original,
                      vp.situar(vp.origens(base['registros']), medidos), vp.campos(), versao == 'previa') | dict(catalogo={k: base[k] for k in ('versao', 'patch', 'assinatura')})


def proporcoes(op=None, *alvos, versao=None, limite=None, repetir_falhas=False, piso_gb=None, aviso=None):
    """indexar e cobertura são de `acervo_proporcoes`. avaliar recebe um projeto ou um slot do jogo, como zed/13."""
    ap = importlib.import_module(f'{__package__}.acervo_proporcoes')
    if op == 'indexar':
        return ap.indexar(alvos, limite, repetir_falhas, aviso=aviso, **({} if piso_gb is None else dict(piso_gb=piso_gb)))
    if op == 'cobertura' and not alvos:
        return ap.cobertura()
    if op != 'avaliar' or len(alvos) != 1:
        raise ValueError('use proporcoes avaliar PROJETO ou ID, proporcoes indexar [IDs] ou proporcoes cobertura')
    if not re.fullmatch(r'[a-z0-9_]+/\d+', alvos[0]) or (Path(alvos[0]) / 'skin.toml').is_file():
        return _do_projeto(alvos[0], versao or 'nova')
    if versao:
        raise ValueError('--versao vale para projeto. Um slot do jogo só tem a versão da Riot')
    from . import validacao_proporcoes as vp
    x = ap.ler(alvos[0])
    if x is None:
        raise ValueError(f'{alvos[0]} não está no acervo de proporções. Rode ./f acervo proporcoes indexar {alvos[0]}')
    medidos = dict(principal=dict(arquivos={}, visiveis=x['visiveis'], medidas=x['medidas'], lacunas=x['lacunas'], versao=x['versao'], erro=None))
    return vp.leitura(alvos[0], 'original', medidos, None, None, vp.situar(dict(principal=alvos[0]), medidos), vp.campos())


def executar(a):
    op, n = a.operacao, a.limite if a.limite is not None else 40
    opcoes = {k: getattr(a, k) for k in OPCOES}
    try:
        if n < 1 or a.pular < 0:
            raise ValueError('--limite precisa ser positivo e --pular não pode ser negativo')
        if op != 'proporcoes' and a.versao is not None:
            raise ValueError('--versao vale em proporcoes avaliar')
        if op != 'deformacao' and (a.guia_vfx is not None or a.recorte is not None or a.vfx):
            raise ValueError('--guia-vfx, --recorte e --vfx valem em deformacao')
        if (q := dict(ficha=1, comparar=2, impacto=1, consultar=2).get(op)) and len(a.alvos) != q:
            raise ValueError('consultar pede um ID e o texto entre aspas' if op == 'consultar' else f'{op} pede {q} alvo{"s" if q > 1 else ""}')
        if op == 'proporcoes':
            if hasattr(os, 'nice'):
                projeto._baixar()
            r = proporcoes(*a.alvos, versao=a.versao, limite=a.limite, repetir_falhas=a.repetir_falhas, piso_gb=a.piso_gb if a.piso_gb != 5. else None, aviso=lambda t: print(t, file=sys.stderr, flush=True))
            if a.alvos[0] == 'avaliar' and not a.json:
                from .validacao_proporcoes import escrever
                return print(escrever(r, a.detalhe))
        elif op == 'inventariar':
            r = inventariar(a.lista, a.alvos, n, a.pular)
        elif op == 'indexar':
            if hasattr(os, 'nice'):
                projeto._baixar()
            r = indexar(a.alvos, a.todos, a.limite, a.dominios, a.repetir_falhas, a.bloco, a.piso_gb, a.teto_gb, aviso=lambda t: print(t, file=sys.stderr, flush=True))
        elif op == 'cobertura':
            r = cobertura(a.alvos, a.matriz or a.todos, 1 << 30 if a.todos else n, a.pular, a.dominios)
        elif op == 'ficha':
            r = ficha(a.alvos[0], a.dominios, n, **opcoes)
        elif op == 'comparar':
            r = comparar(*a.alvos, a.dominios, n, **opcoes)
        elif op == 'consultar':
            r = consultar(*a.alvos, a.dominios, a.limite or 12, **opcoes)
        elif op == 'deformacao':
            if a.recorte is not None or a.vfx:
                r = _recorte_da_linha(a)
            elif len(a.alvos) > 1 or a.componente:
                raise ValueError('deformacao pede no máximo um alvo, e a peça vai em --regiao')
            elif a.guia_vfx is None:
                r = deformacao(*a.alvos, **{k: getattr(a, k) for k in DA_DEFORMACAO})
            elif fora := [*a.alvos, *_postas(a, ('limite', 'pular'))]:
                raise ValueError(f"{', '.join(fora)} não vale com --guia-vfx. O termo vai logo depois dele, entre aspas se tiver mais de uma palavra; aqui valem --limite e --pular")
            else:
                r = guia_vfx(a.guia_vfx, a.limite, a.pular)
        else:
            r = impacto(a.alvos[0], n, **opcoes)
        print(json.dumps(r, ensure_ascii=False, allow_nan=False, indent=None if a.json else 2))
    except (KeyError, ValueError, OSError, sqlite3.Error) as e:
        raise SystemExit(str(e)) from None
    if op == 'indexar' and (r['total_de_falhas'] or r['parada'] or r['suspensos'] or r['indisponiveis'] or r['esperam']):
        raise SystemExit(1)
