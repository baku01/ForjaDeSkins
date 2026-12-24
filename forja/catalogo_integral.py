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
import subprocess
import sys
import time
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from . import catalogo, estudo, formatos as fm, projeto

ADAPTADORES = dict(movimento='acervo_movimento', forma='acervo_forma', vfx='acervo_vfx')
DOMINIOS = ('recursos', *ADAPTADORES)
OPCOES = ('clipe', 'osso', 'lado', 'inicio', 'fim', 'fase', 'componente')
GB = 1 << 30
MAX_RETORNO = 16384                                    # por slot e domínio: 15.329 retornos deste tamanho já seriam 240 MB
SEGUIDAS = 25                                          # falhas seguidas que suspendem um domínio
NAO_FEITO = {'falha', 'indisponivel', 'indisponível', 'sem_wad', 'bin_ausente', 'bin_ilegivel'}      # o adaptador devolveu dados, mas não mediu: fica para --repetir-falhas
# Estado que tira o slot do denominador, só quando a base confirma a ausência.
NAO_SE_APLICA = dict(sem_malha=lambda s: not s['tem_malha'], sem_grafo=lambda s: not s['grafo'], sem_rig=lambda s: not s['skl'], sem_animacao=lambda s: not s['anms'])
SITUACAO = ('no WAD do personagem', 'em outro WAD', 'só com a outra extensão (.dds/.tex)', 'ausente')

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
                m = RECURSOS if d == 'recursos' else importlib.import_module(f'{__package__}.{ADAPTADORES[d]}')
                if ausentes := [x for x in ('VERSAO', 'preparar', 'indexar', 'consultar') if not hasattr(m, x)]:
                    raise ValueError('contrato incompleto, falta ' + ', '.join(ausentes))
                with db:
                    db.execute('begin')
                    m.preparar(db)
                modulos[d] = m
            except (Exception, SystemExit) as e:                 # módulo de outro dono: a falta aparece e o resto continua
                faltas[d] = f'{type(e).__name__}: {e}'[:300]
        yield db, patch, modulos, faltas


def _dominios(texto):
    ds = list(dict.fromkeys(x for x in re.split(r'[,\s]+', texto or '') if x)) or list(DOMINIOS)
    if fora := [d for d in ds if d not in DOMINIOS]:
        raise ValueError(f'domínio desconhecido: {", ".join(fora)}. Use {", ".join(DOMINIOS)}')
    return ds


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


@lru_cache(1)
def _wad(caminho, marca):
    return fm.Wad(caminho)


@lru_cache(2)
def _marca_dos_wads(pasta, _meio_minuto):
    r = [(p.name, (e := p.stat()).st_size, e.st_mtime_ns) for p in sorted((Path(pasta) / 'DATA/FINAL').rglob('*.wad.client'))]
    return hashlib.sha256(repr(r).encode()).hexdigest()[:16]


def _ao_redor():
    """O que muda a leitura de um WAD sem mudar o próprio WAD: os outros WAD (recurso compartilhado) e o dicionário de nomes (órfãos)."""
    d = projeto.hashes(baixar=False)
    return dict(universo=_marca_dos_wads(str(projeto.pasta_do_jogo()), int(time.time() // 30)),
                dicionario=f'{(e := d.stat()).st_size}:{e.st_mtime_ns}' if d.is_file() else 'ausente')


def _wad_em_dia(linha, marca):
    """linha: (assinatura, dados) de acervo_wads. Linha gravada antes de a vizinhança ser registrada vale pelo próprio WAD."""
    if not linha or linha[0] != marca:
        return False
    dados = json.loads(linha[1])
    return all(dados.get(k, v) == v for k, v in _ao_redor().items())


@lru_cache(1)
def _universo(pasta, _marca):
    """Hashes de todos os WAD do cliente, só pelos cabeçalhos: distingue recurso compartilhado de recurso ausente."""
    r = [np.fromiter(fm.Wad(p).blocos, np.uint64) for p in sorted((Path(pasta) / 'DATA/FINAL').rglob('*.wad.client'))]
    return np.unique(np.concatenate(r)) if r else np.empty(0, np.uint64)


@lru_cache(1)
def _dicionario(_marca):
    """-> (hashes com nome conhecido, {hash: caminho} dos .anm) ou None sem o arquivo local. Nunca baixa."""
    p = projeto.hashes(baixar=False)
    if not p.is_file():
        return None
    todos, anm = [], {}
    with open(p, encoding='utf8') as f:
        for l in f:
            h, _, n = l.rstrip('\n').partition(' ')
            if len(h) == 16:
                todos.append(int(h, 16))
                if n.endswith('.anm'):
                    anm[todos[-1]] = n.lower()
    return np.unique(np.array(todos, np.uint64)), anm


def _contem(ordenados, h):
    i = int(np.searchsorted(ordenados, np.uint64(h)))
    return i < len(ordenados) and int(ordenados[i]) == h


def _citacoes(b):
    """{hash: (caminho ou None, é link)} de um BIN: links do cabeçalho, textos com caminho e referências diretas a arquivo do WAD."""
    r = {}
    for e in b.entradas:
        for c in fm.percorrer(e):
            tipos = {getattr(c, 'tipo', None)}
            item = getattr(c, 'item', None)
            tipos.update(item if isinstance(item, (tuple, list)) else (item,))
            if not tipos & {16, 18}:
                continue
            for x in c.dado if isinstance(c.dado, list) else (c.dado,):
                for y in x if isinstance(x, tuple) else (x,):
                    if isinstance(y, str) and re.match(r'(?i)(assets|data)/.+\.\w+$', y):
                        r[fm.hash_caminho(y.lower())] = (y.lower(), 0)
                    elif isinstance(y, int) and 18 in tipos and y > 0xffffffff:
                        r.setdefault(y, (None, 0))
    r.update({fm.hash_caminho(l.lower()): (l.lower(), 1) for l in b.links})
    return r


def _situacao(w, todos, h, caminho):
    if h in w.blocos:
        return 0
    if _contem(todos, h):
        return 1
    if caminho and caminho[-4:] in ('.dds', '.tex'):
        o = fm.hash_caminho(caminho[:-4] + ('.tex' if caminho.endswith('.dds') else '.dds'))
        if o in w.blocos or _contem(todos, o):
            return 2
    return 3


def _recurso(db, h, caminho):
    db.execute('insert into idx.acervo_recursos(hash,caminho) values(?,?) on conflict(hash) do update set caminho=coalesce(caminho,excluded.caminho)',
               (f'{h:016x}', caminho))
    return _um(db, 'select n from idx.acervo_recursos where hash=?', f'{h:016x}')


def _orfaos(db, wad, w):
    """ANM do WAD que nenhum grafo da base toca. Nome vem do dicionário; sem nome, só a assinatura do arquivo diz que é ANM."""
    dic = _dicionario(_ao_redor()['dicionario'])
    if dic is None:
        return dict(estado='não medido', motivo='dicionário local hashes.game.txt ausente')
    nomeados, anm = dic
    sem_nome = [h for h in w.blocos if h not in anm and not _contem(nomeados, h)]
    usados = {r[0] for r in db.execute('select anm from anms')}
    linhas, ilegiveis = [], 0
    for h in [h for h in w.blocos if h in anm] + sem_nome:
        if f'{h:016x}' in usados:
            continue
        try:
            d = w.ler(h)
        except (ValueError, OSError):
            ilegiveis += 1
            continue
        if h not in anm and d[:8] not in (b'r3d2anmd', b'r3d2canm'):
            continue
        n = anm.get(h)
        m = re.match(r'assets/characters/([^/]+)/', n or '')
        linhas.append((wad, f'{h:016x}', m[1] if m else None, n, len(d), hashlib.blake2b(d, digest_size=8).hexdigest()))
    db.executemany('insert into idx.acervo_orfaos values(?,?,?,?,?,?)', linhas)
    return dict(estado='medido', orfaos=len(linhas), entradas_sem_nome=len(sem_nome), ilegiveis=ilegiveis)


def _r_wad(db, wad):
    """Abre o WAD; se ele mudou desde a última leitura, descarta o que veio dele."""
    p = estudo.wad_catalogo(wad)
    marca = _marca(p)
    w = _wad(p, marca)
    if not _wad_em_dia(db.execute('select assinatura,dados from idx.acervo_wads where wad=?', (wad,)).fetchone(), marca):
        db.execute('delete from idx.acervo_refs where bin in (select n from idx.acervo_bins where wad=?)', (wad,))
        db.execute('delete from idx.acervo_bins where wad=?', (wad,))
        db.execute('delete from idx.acervo_orfaos where wad=?', (wad,))
        db.execute("delete from idx.acervo_estado where dominio='recursos' and ch in (select ch from campeoes where wad=?)", (wad,))
        dados = dict(entradas=len(w.blocos), anm=_orfaos(db, wad, w), **_ao_redor())
        db.execute('insert or replace into idx.acervo_wads values(?,?,?)', (wad, marca, json.dumps(dados, ensure_ascii=False)))
    return w


def _raiz(slot):
    return f"data/characters/{slot['ch']}/skins/skin{slot['skin']}.bin"


def _r_indexar(db, slot):
    wad = _um(db, 'select wad from campeoes where ch=?', slot['ch'])
    w = _r_wad(db, wad)
    todos = _universo(str(projeto.pasta_do_jogo()), _ao_redor()['universo'])
    fila, vistos, citados, erros = [fm.hash_caminho(_raiz(slot))], set(), {}, 0
    if fila[0] not in w.blocos:
        raise ValueError('BIN do slot ausente do WAD: ' + _raiz(slot))
    diretos = 0
    while fila:
        h = fila.pop()
        if h in vistos:
            continue
        vistos.add(h)
        r = _recurso(db, h, _raiz(slot) if len(vistos) == 1 else None)
        b = db.execute('select n,erro from idx.acervo_bins where wad=? and recurso=?', (wad, r)).fetchone()
        if b is None:
            erro, refs = None, {}
            try:
                refs = _citacoes(fm.Bin(w.ler(h)))
            except ValueError as e:
                erro = str(e)[:200]
            n = db.execute('insert into idx.acervo_bins(wad,recurso,erro) values(?,?,?)', (wad, r, erro)).lastrowid
            db.executemany('insert or replace into idx.acervo_refs values(?,?,?,?)',
                           [(n, _recurso(db, k, c), link, _situacao(w, todos, k, c)) for k, (c, link) in refs.items()])
        else:
            n, erro = b
        erros += erro is not None
        for q in db.execute('select r.recurso,r.link,r.situacao,q.hash from idx.acervo_refs r join idx.acervo_recursos q on q.n=r.recurso where r.bin=?', (n,)):
            citados[q[0]] = q[2]
            if q[1] and q[2] == 0:
                fila.append(int(q[3], 16))
        diretos = diretos or len(citados)
    c = Counter(citados.values())
    if len(vistos) == 1 and erros:
        raise ValueError('BIN do slot ilegível')
    return dict(estado='parcial' if erros else 'com_ausencias' if c[3] else 'completo', bins=len(vistos), bins_ilegiveis=erros,
                citados=len(citados), diretos=diretos, no_wad=c[0], outro_wad=c[1], outra_extensao=c[2], ausentes=c[3])


ALCANCE = '''with recursive alcance(bin,fundo) as (
    select b.n,0 from idx.acervo_bins b join idx.acervo_recursos q on q.n=b.recurso where b.wad=:wad and q.hash=:raiz
    union select b.n,1 from alcance a join idx.acervo_refs r on r.bin=a.bin and r.link=1 join idx.acervo_bins b on b.recurso=r.recurso and b.wad=:wad)
'''


def _r_consultar(db, slot, limite=40, **_):
    chave = dict(wad=_um(db, 'select wad from campeoes where ch=?', slot['ch']), raiz=f'{fm.hash_caminho(_raiz(slot)):016x}')
    linhas = [dict(r) for r in db.execute(ALCANCE + '''select q.hash,q.caminho,min(r.situacao) situacao,max(r.link) link,min(a.fundo) fundo
        from alcance a join idx.acervo_refs r on r.bin=a.bin join idx.acervo_recursos q on q.n=r.recurso group by q.n order by situacao desc,fundo,q.caminho''', chave)]
    if not linhas and not db.execute(ALCANCE + 'select 1 from alcance', chave).fetchone():
        return dict(estado='não indexado')
    for l in linhas:
        l['situacao'], l['por'] = SITUACAO[l['situacao']], 'link' if l.pop('fundo') else 'BIN do slot'
    ext = Counter((l['caminho'] or '.sem nome').rsplit('.', 1)[-1] for l in linhas)
    return dict(estado='indexado', por_situacao=Counter(l['situacao'] for l in linhas), por_extensao=dict(ext.most_common()),
                bins_ligados=_corta([l for l in linhas if l['link']], limite), recursos=_corta([l for l in linhas if not l['link']], limite),
                limites='Um BIN ligado pode servir a várias skins: a citação por link não prova que este slot usa o recurso. Referência só por hash não permite testar a outra extensão.')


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
def _celulas(db, slots, modulos, faltas):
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
        for d in DOMINIOS:
            r = est.get((d, *k))
            v = vale(d, s, r['versao'], r['quando']) if r is not None and d in modulos else True
            l[d] = ('indisponível' if d in faltas else 'falta') if r is None else 'desatualizado' if v is False else 'falha' if r['situacao'] == 'falha' else r['estado']
            if (confirma := NAO_SE_APLICA.get(l[d])):
                l[d] = f"não se aplica: {l[d]}" if confirma(s) else f"divergente da base: {l[d]}"
            elif v is None and l[d] != 'falha':
                l[d] = f'sem conferir: {l[d]}'
        saida[k] = l
    return saida


def _em_blocos(db, sql, chaves, n=500):
    chaves = list(chaves)
    for i in range(0, len(chaves), n):
        yield from db.execute(sql.format(','.join('?' * len(chaves[i:i + n]))), chaves[i:i + n])


def _linhas_validas(db, slots, modulos, vale):
    """-> ({domínio: {(ch, skin): contagens}} só das linhas que servem, {domínio: {(ch, skin): situação}} de todas)"""
    est = {(r['dominio'], r['ch'], r['skin']): r for r in db.execute('select * from idx.acervo_estado')}
    bons, situ = {d: {} for d in DOMINIOS}, {d: {} for d in DOMINIOS}
    for s in slots:
        k = s['ch'], s['skin']
        for d in DOMINIOS:
            e = est.get((d, *k))
            v = vale(d, s, e['versao'], e['quando']) if e is not None and d in modulos else None
            x = 'nao_indexado' if e is None else 'sem_adaptador' if d not in modulos else 'obsoleto' if v is False else 'falha' if e['situacao'] == 'falha' else 'sem_conferir' if v is None else 'atual'
            situ[d][k] = x
            if x in ('atual', 'sem_conferir'):
                bons[d][k] = json.loads(e['contagens'] or '{}')
    return bons, situ


def _cob_acervo(db, slots, modulos, bons, situ):
    """O que os lotes já mediram, sem linha obsoleta nem em falha. `usos` soma por slot; `unicos` conta conteúdo distinto. None é desconhecido, nunca zero."""
    por = {(s['ch'], s['skin']): s for s in slots}
    linhas = {d: dict(conferidas=n['atual'], sem_conferir=n['sem_conferir'], obsoletas=n['obsoleto'], falhas=n['falha']) for d in DOMINIOS if (n := Counter(situ[d].values()))}

    def soma(d, *caminho, so=None):
        """Soma um campo das contagens. -> (total ou None, slots que não o informam)"""
        v = []
        for k, x in bons[d].items():
            if so is None or k in so:
                for c in caminho:
                    x = x.get(c) if isinstance(x, dict) else None
                v.append(sum(y for y in x.values() if isinstance(y, (int, float))) if isinstance(x, dict) else x)
        sabidos = [y for y in v if y is not None]
        return (sum(sabidos) if sabidos else None), len(v) - len(sabidos)

    def tipos(d, *caminho, so=None):
        c = Counter()
        for k, x in bons[d].items():
            if so is None or k in so:
                for p in caminho:
                    x = x.get(p) if isinstance(x, dict) else None
                c.update({a: b for a, b in (x or {}).items() if isinstance(b, (int, float))})
        return dict(c.most_common())
    r = dict(linhas=linhas)

    # movimento: a medida é por conteúdo, esqueleto e ritmo; o mesmo ANM em vários slots é uso, não medida nova
    mov = {k: x for k, x in bons['movimento'].items() if x.get('rig') and por[k]['grafo']}
    if bons['movimento']:
        ligados, pecas = defaultdict(set), {}
        for k, x in mov.items():
            ligados[por[k]['grafo']].add(x['rig'])
            pecas[x['rig']] = (x.get('pecas') or {}).get('total')
        citados = {(c, g) for q, c in db.execute('select distinct c.grafo,a.conteudo from clipes c join anms a on a.anm=c.anm') for g in ligados.get(q, ())}
        medidas = [(c, g) for c, g in db.execute('select conteudo,rig from idx.mov_medidas where versao=?', (getattr(modulos['movimento'], 'MEDIDA', modulos['movimento'].VERSAO),)) if (c, g) in citados]
        usos = soma('movimento', 'animacoes', 'medidas')[0]
        r['medidas'] = dict(usos=usos, unicas=len(medidas), por_equivalencia=None if usos is None else usos - len(medidas), conteudos=len({c for c, _ in medidas}), criterio='conteúdo × esqueleto × ritmo')
        r['pares_peca_acao'] = dict(usos=soma('movimento', 'pares', 'total')[0], unicos=sum(pecas[g] or 0 for _, g in medidas), estados_dos_usos={k: v for k, v in tipos('movimento', 'pares').items() if k != 'total'})
        um = set({por[k]['grafo']: k for k in bons['movimento'] if por[k]['grafo']}.values())     # um slot por grafo
        r['transicoes'] = dict(usos=soma('movimento', 'transicoes')[0], unicas=soma('movimento', 'transicoes', so=um)[0], criterio='uma vez por grafo')
        r['eventos'] = dict(usos=soma('movimento', 'eventos')[0], unicos=soma('movimento', 'eventos', so=um)[0], tipos_unicos=tipos('movimento', 'eventos', so=um), criterio='uma vez por grafo')

    # forma: cada bloco é um conteúdo
    tem_bloco = defaultdict(set)
    if bons['forma']:
        usos, unicos = Counter(), defaultdict(set)
        for l in db.execute('select ch,skin,blocos from idx.forma_slots where versao=?', (modulos['forma'].VERSAO,)):
            k = l['ch'], l['skin']
            if k in bons['forma']:
                for n, v in json.loads(l['blocos'] or '{}').items():
                    v = [x for x in (v if isinstance(v, list) else [v]) if x is not None]
                    usos[n] += len(v)
                    unicos[n].update(v)
                    if v:
                        tem_bloco[n].add(k)
        for nome, n in dict(rig='rig', geometria='malha', pesos='corpo', texturas='texturas', materiais='materiais').items():
            r[nome] = dict(usos=usos[n], unicos=len(unicos[n]))

    # efeitos: a entrada é única pelo conteúdo, mesmo em BIN diferentes
    if bons['vfx']:
        ids = [l[0] for l in db.execute('select id,ch,skin from idx.acvfx_slot where versao=?', (modulos['vfx'].VERSAO,)) if (l[1], l[2]) in bons['vfx']]
        bins = {x[0] for x in _em_blocos(db, 'select distinct bin from idx.acvfx_slot_bin where slot in ({})', ids)}
        itens = {x[0]: x[1] or 0 for x in _em_blocos(db, "select distinct i.id,i.emissores from idx.acvfx_bin_item b join idx.acvfx_item i on i.id=b.item where i.tipo='sistema' and b.bin in ({})", bins)}
        r['sistemas'] = dict(usos=soma('vfx', 'contagens', 'sistemas', 'total')[0], unicos=len(itens), com_disparo=soma('vfx', 'contagens', 'sistemas', 'com_disparo')[0], disparo_desconhecido=soma('vfx', 'contagens', 'sistemas', 'sem_disparo_conhecido')[0])
        r['emissores'] = dict(usos=soma('vfx', 'contagens', 'emissores', 'total')[0], unicos=sum(itens.values()))
    r['interacoes'] = dict(encaixes_unicos=(r.get('eventos') or {}).get('tipos_unicos', {}).get('JointSnap', 0) if 'eventos' in r else None, vinculos_de_efeito=soma('vfx', 'contagens', 'vinculos', 'total')[0],
                           vinculos_no_braco=tipos('vfx', 'contagens', 'vinculos', 'no_braco') if bons['vfx'] else None, contato_entre_superficies=None)
    feitas, sem = soma('vfx', 'previas', 'sistemas_desenhados')
    r['previas'] = dict(sistemas_desenhados=feitas, slots_desconhecidos=sem + len(slots) - len(bons['vfx']))
    r['inspecoes'] = dict(feitas=None, motivo='nenhuma tabela registra que alguém olhou a imagem: prévia desenhada não é inspeção')

    # pendências: cada propriedade no seu denominador
    def dado(d, *caminho):
        com = set()
        for k, x in bons[d].items():
            for c in caminho:
                x = x.get(c) if isinstance(x, dict) else None
            if x is not None:
                com.add(k)
        return com
    malha, grafo = (lambda s: s['tem_malha']), (lambda s: s['grafo'])
    pend = {}
    for nome, d, cabe, com in (('pares_peca_acao', 'movimento', grafo, dado('movimento', 'pares')), ('transicoes', 'movimento', grafo, dado('movimento', 'transicoes')), ('eventos', 'movimento', grafo, dado('movimento', 'eventos')),
                               ('rig', 'forma', malha, tem_bloco['rig']), ('geometria', 'forma', malha, tem_bloco['malha']), ('pesos', 'forma', malha, tem_bloco['corpo']), ('texturas', 'forma', malha, tem_bloco['texturas']),
                               ('materiais', 'forma', malha, tem_bloco['materiais']), ('sistemas', 'vfx', lambda s: True, dado('vfx', 'contagens', 'sistemas')), ('previas', 'vfx', lambda s: True, dado('vfx', 'previas', 'sistemas_desenhados'))):
        alvo = [k for k, s in por.items() if cabe(s)]
        c = Counter('com_dado' if k in com else 'atual_sem_dado' if situ[d][k] in ('atual', 'sem_conferir') else situ[d][k] for k in alvo)
        pend[nome] = dict(slots=len(alvo), com_dado=c.pop('com_dado', 0), sem_conferir=sum(k in com and situ[d][k] == 'sem_conferir' for k in alvo), pendentes=sum(c.values()), por_motivo=dict(c))
    lac = Counter(f'{d}: {l}' for d in ('movimento', 'forma', 'vfx') for x in bons[d].values() for l in x.get('lacunas') or ())
    return r | dict(pendencias=pend, lacunas_em_slots=dict(lac.most_common(8)), nota='Só linhas atuais; as de `sem_conferir` entram sem prova de que a fonte é a mesma. Usos somam por slot e repetem conteúdo; únicos são os observados até aqui, não o total do jogo.')


LEGENDA = {'I': 'indexada: medida guardada e completa pelo critério da propriedade', 'i': 'indexada, incompleta: há medida guardada, mas falta parte dela',
           'D': 'sob demanda: sem medida válida guardada; a consulta calcula na hora, com o cliente no patch da base', 'X': 'indisponível: a medição falhou ou a fonte não deu valor',
           'S': 'sem suporte: nenhuma ferramenta do acervo mede ou registra isto', '?': 'desconhecida: sem linha válida e sem como calcular agora, ou linha sem este dado',
           '-': 'não aplicável: o slot não tem a parte, ou a fonte lida confirma que não há nada a medir'}
PROPRIEDADES = dict(
    proporcoes='marcos e razões do esqueleto; completa sem nenhuma razão faltando', geometria='triângulos da malha toda, sem posição inválida, mais caixa e silhueta do que aparece',
    pesos='pesos por região e por junta do que aparece', uv='densidade de UV em todas as submalhas', cores='paleta com cor em toda submalha visível e nenhuma textura faltando',
    materiais='todos os materiais ligados às submalhas lidos', encaixes='JointSnap do grafo: osso preso a outro, declarado pelo clipe', contato_entre_superficies='pele contra pele, chão ou arma',
    clipes='clipes do grafo na base; completa com todos os ANM legíveis', variantes='clipes numerados e seletores da base; incompleta se há clipe sem nome',
    transicoes='pares do grafo com tempo na base, os próprios e os herdados do grafo 0', movimento='toda animação do slot medida neste esqueleto e neste ritmo',
    efeitos='sistemas do slot; completa só com todo disparo conhecido e nenhum arquivo faltando', previa='sistemas de efeito desenhados pelo censo, entre os medidos por ele; sob demanda, ./f referencia render',
    inspecao_no_cliente='alguém olhou no jogo')


def _d(x, *caminho):
    for c in caminho:
        x = x.get(c) if isinstance(x, dict) else None
    return x


def _prova_do_bloco(tipo, x):
    """Um bloco da forma -> {propriedade: (código, motivo)}. O bloco existir não prova que a propriedade foi medida."""
    if tipo == 'rig':
        prop = {k: v for k, v in (_d(x, 'proporcoes') or {}).items() if v is not None}
        falta = any(k.startswith('proporcoes.') for k in _d(x, 'lacunas') or ())
        return dict(proporcoes=('X', 'nenhuma proporção entre marcos') if not prop or not _d(x, 'marcos') else ('i', 'faltam marcos ou razões') if falta or not any('_por_' in k for k in prop) else ('I', None))
    if tipo == 'malha':
        subs = [_d(y, 'uv', 'uv_por_metro') for y in (_d(x, 'submalhas') or {}).values()]
        com = sum(y is not None for y in subs)
        return dict(geometria=('X', 'malha sem triângulo') if not _d(x, 'total', 'triangulos') else ('i', 'posições inválidas') if _d(x, 'integridade', 'nao_finitos') else ('I', None),
                    uv=('X', 'nenhuma submalha com área de UV') if not com else ('i', 'submalha sem área de UV') if com < len(subs) else ('I', None))
    if tipo == 'corpo':
        r, j = _d(x, 'pesos', 'regioes'), _d(x, 'pesos', 'juntas')
        return dict(pesos=('X', 'nenhum osso com peso') if not _d(x, 'pesos', 'ossos_com_peso') else ('I', None) if r and j else ('i', 'sem junta reconhecida'),
                    silhueta=('I', None) if _d(x, 'caixa') and _d(x, 'silhueta') else ('i', 'sem caixa ou silhueta'))
    por = _d(x, 'submalhas') or {}
    return dict(cores=('X', 'sem cor amostrada') if not _d(x, 'cores') else ('I', None) if por and all(_d(y, 'hex') for y in por.values()) else ('i', 'submalha visível sem cor'))


def _provas_da_forma(db, modulos, bons):
    """{(ch, skin): {propriedade: (código, motivo)}} lido do conteúdo dos blocos, nas linhas que servem."""
    if not bons['forma']:
        return {}
    linhas, ids = {}, set()
    for l in db.execute('select ch,skin,blocos,lacunas from idx.forma_slots where versao=?', (modulos['forma'].VERSAO,)):
        if (k := (l['ch'], l['skin'])) in bons['forma']:
            linhas[k] = b, _ = json.loads(l['blocos'] or '{}'), json.loads(l['lacunas'] or '{}')
            ids.update(b[t] for t in ('rig', 'malha', 'corpo', 'paleta') if b.get(t) is not None)
    provas = {i: _prova_do_bloco(t, json.loads(d)) for i, t, d in _em_blocos(db, 'select id,tipo,dados from idx.forma_blocos where id in ({})', ids)}
    saida = {}
    for k, (b, falta) in linhas.items():
        r = {}
        for t, nomes in dict(rig=('proporcoes',), malha=('geometria', 'uv'), corpo=('pesos', 'silhueta'), paleta=('cores',)).items():
            r.update({n: ('X', f'{t}: não medido') for n in nomes} if b.get(t) is None else provas.get(b[t]) or {n: ('?', 'bloco ausente do índice') for n in nomes})
        silhueta = r.pop('silhueta')
        if r['geometria'][0] == 'I' and silhueta[0] != 'I':
            r['geometria'] = 'i', 'sem caixa ou silhueta do que aparece'
        falhou = lambda nome: any(x == nome or x.startswith(nome + '.') for x in falta)
        if r['cores'][0] == 'I' and falhou('textura'):
            r['cores'] = 'i', 'textura ilegível ou ausente'
        m = b.get('materiais')
        lidos = [x for x in m or () if x is not None]
        r['materiais'] = (('X', 'material não lido') if m is None or not lidos and (m or falhou('material')) else ('-', 'nenhum material ligado às submalhas') if not m
                          else ('i', 'material ilegível ou shader sem nome') if len(lidos) < len(m) or falhou('material') else ('I', None))
        saida[k] = r
    return saida


def _provas_do_grafo(db):
    """{grafo: {propriedade: (código, motivo)}} do que a base já guarda por grafo."""
    hexa = '[0-9a-f]' * 8
    r = defaultdict(dict)
    for g, atomicos, sem_anm, variantes, sem_nome in db.execute(f"""select c.grafo,sum(c.tipo='Atomic'),sum(c.tipo='Atomic' and coalesce(a.legivel,0)=0),
            sum(coalesce(c.variacao,'')<>'' or c.tipo in ('Selector','ConditionBool','ConditionFloat','SwitchInt')),sum(c.clipe glob '{hexa}') from clipes c left join anms a on a.anm=c.anm group by 1"""):
        r[g]['clipes'] = ('X', 'nenhum ANM legível') if sem_anm == atomicos else ('i', 'ANM ausente ou ilegível') if sem_anm else ('I', None)
        r[g]['variantes'] = ('i' if variantes else '?', 'clipe sem nome conhecido') if sem_nome else ('I', None) if variantes else ('-', 'nenhuma variante no grafo')
    guardadas = dict(tuple(x) for x in db.execute('select grafo,count(*) from misturas group by 1'))
    for g, ch, n, total in db.execute('select grafo,ch,n,definicoes from grafos'):
        # O grafo derivado só guarda o que difere do grafo 0: o resto dos pares está lá.
        proprias = guardadas.get(g, 0)
        ha = proprias + (guardadas.get(f'{ch}/0', 0) if n else 0)
        r[g]['transicoes'] = ('?', 'total de definições desconhecido') if total is None else ('-', 'nenhuma transição definida') if not total else ('I', None) if ha >= total else ('i', 'par sem tempo na base') if ha else ('X', 'nenhum par na base')
    return r


def _disponibilidade(db, slots, modulos, bons, situ, patch):
    """Por slot, um código por propriedade: o que está medido de verdade, não o que tem linha ou bloco. -> ({(ch, skin): [(código, motivo, domínio)]}, por que o cliente não serve ou None)"""
    try:
        _exigir_cliente(patch)
        cliente = None
    except (ValueError, OSError, SystemExit) as e:
        cliente = str(e)
    dono = dict(tuple(r) for r in db.execute('select ch,wad from campeoes'))

    @lru_cache(None)
    def tem_wad(ch):
        try:
            return cliente is None and Path(estudo.wad_catalogo(dono[ch])).is_file()
        except (KeyError, OSError, SystemExit):
            return False
    forma, grafos = _provas_da_forma(db, modulos, bons), _provas_do_grafo(db)

    def do_lote(d, k, na_hora, prova):
        """prova(contagens) só roda em linha que serve; sem ela, a situação da linha decide."""
        x = situ[d][k]
        if k in bons[d]:
            return *(prova(bons[d][k]) or ('?', 'linha sem este dado')), d
        if x in ('falha', 'sem_adaptador'):
            return 'X', x, d
        return ('D' if na_hora and tem_wad(k[0]) else '?'), x, d

    def movimento(x):
        a = _d(x, 'animacoes')
        if not isinstance(a, dict) or None in (a.get('chaves_anm'), a.get('por_ritmo'), a.get('medidas')):
            return None
        if not a['chaves_anm']:
            return '-', 'o grafo não toca animação'
        if not a['medidas']:
            return 'X', 'nenhuma animação medida'
        return ('I', None) if a['medidas'] >= a['por_ritmo'] and a.get('acessiveis') == a['chaves_anm'] and not _d(x, 'pares', 'nao_finita') else ('i', 'animação fora do WAD ou sem medida')

    def encaixes(x):
        e = _d(x, 'eventos')
        return None if not isinstance(e, dict) else ('I', None) if any('JointSnap' in n for n in e) else ('-', 'nenhum JointSnap no grafo')

    def efeitos(x):
        s = _d(x, 'contagens', 'sistemas')
        if _d(s, 'total') is None:
            return None
        if s.get('ausentes') or _d(x, 'lacunas'):
            return ('i' if s['total'] else 'X'), 'arquivo ou sistema citado ausente'
        return ('-', 'nenhum sistema no slot') if not s['total'] else ('i', 'disparo feito pelo código do jogo') if s.get('sem_disparo_conhecido') is None or s['sem_disparo_conhecido'] else ('I', None)

    def previa(s, k):
        feitos, medidos = (_d(bons['vfx'].get(k), 'previas', c) for c in ('sistemas_desenhados', 'sistemas_medidos'))
        if feitos:
            return ('I', None, 'vfx') if medidos and feitos >= medidos else ('i', 'só parte dos sistemas desenhada', 'vfx')
        return ('D' if s['tem_malha'] and tem_wad(k[0]) else '?'), 'nenhum desenho guardado', None
    saida = {}
    for s in slots:
        k = s['ch'], s['skin']
        g, malha, grafo = grafos.get(s['grafo'], {}), bool(s['tem_malha']), bool(s['grafo'])
        r = {n: do_lote('forma', k, True, lambda _, n=n: forma.get(k, {}).get(n)) if (s['skl'] if n == 'proporcoes' else malha) else ('-', 'sem esqueleto' if n == 'proporcoes' else 'sem malha', None)
             for n in ('proporcoes', 'geometria', 'pesos', 'uv', 'cores', 'materiais')}
        for n in ('clipes', 'variantes', 'transicoes'):
            r[n] = (*g.get(n, ('X', 'grafo ausente da base ou sem clipes')), None) if grafo else ('-', 'sem grafo', None)
        r['encaixes'] = do_lote('movimento', k, True, encaixes) if grafo else ('-', 'sem grafo', None)
        r['movimento'] = do_lote('movimento', k, True, movimento) if grafo and s['skl'] else ('-', 'sem grafo ou esqueleto', None)
        for n in ('encaixes', 'movimento'):
            if r[n][0] == 'D' and 'clipes' not in g:                                      # sem clipe na base não há o que calcular
                r[n] = 'X', 'grafo ausente da base ou sem clipes', 'movimento'
        r['contato_entre_superficies'] = ('S', 'não medido', None) if malha else ('-', 'sem malha', None)
        r['efeitos'] = do_lote('vfx', k, False, efeitos)                                  # sem linha, o adaptador não responde: é preciso indexar
        r['previa'], r['inspecao_no_cliente'] = previa(s, k), ('S', 'nenhum registro', None)
        saida[k] = [r[n] for n in PROPRIEDADES]
    return saida, cliente


def _mapa(mapa, situ, mostrar, cliente):
    """O mapa compacto da matriz. As linhas seguem a página; as contas são de todos os slots pedidos."""
    por, campeoes = {}, defaultdict(lambda: [[0, 0, 0] for _ in PROPRIEDADES])
    for i, n in enumerate(PROPRIEDADES):
        c, motivos, sem = Counter(), Counter(), 0
        for k, l in mapa.items():
            x, motivo, d = l[i]
            c[x] += 1
            if motivo and x != '-':
                motivos[f'{x} {motivo}'] += 1
            sem += x in 'Ii' and d is not None and situ[d][k] == 'sem_conferir'
            conta = campeoes[k[0]][i]
            conta[0] += x == 'I'
            conta[1] += x == 'i'
            conta[2] += x != '-'
        alvo = len(mapa) - c['-']
        por[n] = dict(denominador=alvo, **{x: c[x] for x in LEGENDA}, sem_conferir=sem, percentual=round(100 * c['I'] / alvo, 2) if alvo else None, motivos=dict(motivos.most_common(4)))
    usados = dict.fromkeys(k[0] for k in mostrar)
    return dict(legenda=LEGENDA, colunas=list(PROPRIEDADES), criterios=PROPRIEDADES, linhas={f'{k[0]}/{k[1]}': ''.join(x[0] for x in mapa[k]) for k in mostrar}, por_propriedade=por,
                por_campeao=dict(total=len(campeoes), mostrados=len(usados), formato='por coluna: [I, i, denominador], em todos os slots pedidos do personagem', linhas={ch: campeoes[ch] for ch in usados}),
                cliente=cliente or 'no patch da base',
                nota='`percentual` conta só I. O denominador tira os não aplicáveis. `sem_conferir` são medidas guardadas sem WAD para provar que a fonte é a mesma. Sob demanda não foi testada slot a slot.')


def cobertura(ids=(), matriz=False, limite=40, pular=0):
    """Contagem por domínio, cada um com o seu denominador. `matriz` (ou ids) acrescenta uma linha por slot e, em `matriz.disponibilidade`, o que está medido de cada propriedade."""
    with _sessao(DOMINIOS) as (db, patch, modulos, faltas):
        slots = _slots(db, ids)
        cel = _celulas(db, slots, modulos, faltas)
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
        if not ids:
            r['denominadores'] = _denominadores(db)
        if matriz or ids:
            linhas = list(cel.items())[pular:pular + limite]
            r['matriz'] = dict(total=len(cel), pulados=pular, mostrados=len(linhas), colunas=list(dominios), linhas={f'{k[0]}/{k[1]}': list(l.values()) for k, l in linhas})
            mapa, cliente = _disponibilidade(db, slots, modulos, bons, situ, patch)
            r['matriz']['disponibilidade'] = _mapa(mapa, situ, [k for k, _ in linhas], cliente)
        return r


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


def _partida():
    """-> (True, False ou None, prova). O sandbox do macOS pode negar `ps`; aí valem os logs da partida, e nunca o silêncio deles.

    O r3dlog passa mais de 20 minutos sem escrever numa partida normal e termina com `Close() exit`. O lockfile só diz que o cliente está aberto.
    """
    try:
        cmd = ['tasklist'] if os.name == 'nt' else ['ps', 'axo', 'pid=,command=']
        saida = subprocess.run(cmd, capture_output=True, text=True, timeout=10, check=True).stdout
        if re.search(r'/Game/LeagueofLegends|League of Legends\.exe', saida):
            return True, 'processo do jogo'
        if os.name == 'nt' or re.search(r'(?m)^\s*1\s', saida):              # sem o processo 1, a lista veio cortada
            return False, 'lista de processos'
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        lol = projeto.pasta_do_jogo().parent
        cliente = 'cliente aberto' if (lol / 'lockfile').exists() else 'cliente fechado'
        pastas = sorted((p for p in (lol / 'Logs/GameLogs').iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime)
        if not pastas:
            return None, f'ps negado e nenhum log de partida, {cliente}'
        logs = sorted(pastas[-1].glob('*r3dlog.txt'))
        fonte = logs[-1] if logs else pastas[-1]
        minutos = (time.time() - fonte.stat().st_mtime) / 60
        fim = b''
        if logs:
            with open(fonte, 'rb') as f:
                f.seek(max(0, fonte.stat().st_size - 4096))
                fim = f.read()
        if b'r3dRenderLayer::Close() exit' in fim:
            return False, f'ps negado, a última partida registrou o fim, {cliente}'
        return minutos < 45, f'ps negado, último log sem registro de fim há {minutos:.0f} min, {cliente}'
    except (OSError, SystemExit) as e:
        return None, f'ps negado e logs inacessíveis: {e}'


def _exigir_cliente(patch):
    meta = projeto.pasta_do_jogo() / 'content-metadata.json'
    tem = json.loads(meta.read_text()).get('version') if meta.is_file() else None
    if tem != patch:
        raise ValueError(f'o cliente está em {tem or "patch desconhecido"} e a base em {patch}. O lote misturaria versões')


def _arquivo_idx(db):
    return Path(next(r[2] for r in db.execute('pragma database_list') if r[1] == 'idx') or '.')


def _gravar_estado(db, s, d, versao, segundos, retorno=None, erro=None):
    db.execute('insert or replace into idx.acervo_estado values(?,?,?,?,?,?,?,?,?,?)',
               (s['ch'], s['skin'], d, versao, 'falha' if erro else 'feito', None if retorno is None else str(retorno.get('estado', 'sem estado')),
                None if retorno is None else json.dumps({k: v for k, v in retorno.items() if k != 'estado'}, ensure_ascii=False, allow_nan=False, separators=(',', ':')),
                erro, round(segundos, 4), time.strftime('%Y-%m-%dT%H:%M:%S')))


def _um_slot(db, d, m, s, versao):
    """Um domínio de um slot dentro da transação do bloco. Falha desfaz só o que ele gravou. -> erro ou None"""
    t = time.perf_counter()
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
        _exigir_cliente(patch)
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
        fila, prontos, puladas, sem_conferir = [], 0, 0, 0
        for s in slots:
            falta = []
            for d, m in modulos.items():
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
        arq = _arquivo_idx(db)
        tamanho = lambda: arq.stat().st_size if arq.is_file() else 0
        antes, t0 = tamanho(), time.perf_counter()
        feitos, falhas, seguidas, suspensos, parada, i, dito = Counter(), {}, Counter(), {}, None, 0, t0
        jogo, prova = None, 'não verificado: nada a fazer'
        while i < len(fila) and len(suspensos) < len(modulos):
            jogo, prova = _partida()
            livre = shutil.disk_usage(arq.parent).free
            if jogo is not False:
                parada = f"{'partida aberta' if jogo else 'não deu para saber se há partida'}: {prova}"
            elif livre < piso_gb * GB:
                parada = f'disco com {livre / GB:.1f} GiB livres, piso de {piso_gb:g}'
            elif tamanho() - antes > teto_gb * GB:
                parada = f'o índice cresceu mais de {teto_gb:g} GiB nesta rodada'
            if parada:
                break
            t, fim, parcial = time.perf_counter(), i, []
            seg, sus = Counter(seguidas), dict(suspensos)
            try:
                db.execute('begin immediate')
                # Bloco curto também no tempo: outra sessão do catálogo espera 5 s pela escrita.
                while fim < len(fila) and fim - i < bloco and time.perf_counter() - t < 2:
                    s, ds = fila[fim]
                    for d in ds:
                        if d in sus:
                            continue
                        erro = _um_slot(db, d, modulos[d], s, assina(d, s))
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
                 falhas_puladas=puladas, total_de_falhas=len(falhas), falhas=dict(list(falhas.items())[:40]), indisponiveis=faltas, suspensos=suspensos, parada=parada,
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
                x, div = _no_relogio(db, d, m, slot, rel, {k: o[k] for k in ('osso', 'lado', 'componente') if k in o})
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


# ------------------------------------------------------------------ linha de comando
def registrar(cmd):
    cmd('acervo', executar, 'inventário integral do jogo: todos os slots, vínculos, lacunas e lote retomável por domínio. inventariar (totais ou --lista), '
        'indexar (amostra fixa, IDs ou --todos), cobertura (matriz por skin e domínio), ficha ID, comparar ID ID (sempre situa os dois no catálogo), impacto ALVO, consultar ID "pedido em português"',
        ('operacao', dict(choices=['inventariar', 'indexar', 'cobertura', 'ficha', 'comparar', 'impacto', 'consultar'])),
        ('alvos', dict(nargs='*', help='ahri (todos os slots) ou ahri/0. Em consultar: o ID e o pedido entre aspas. Em impacto: ' + ALVOS)),
        ('--lista', dict(choices=list(LISTAS), help='inventariar: mostra as linhas deste tipo em vez dos totais')),
        ('--limite', dict(type=int, help='indexar: tamanho da amostra (24) ou máximo de slots pendentes nesta rodada; nas consultas: itens por lista (40)')),
        ('--pular', dict(type=int, default=0, help='inventariar e cobertura: começa depois de N linhas')),
        ('--dominios', dict(help='separados por vírgula: ' + ', '.join(DOMINIOS) + '. Sem isto, todos')),
        ('--todos', dict(action='store_true', help='indexar: os 15.329 slots, inclusive sem malha; cobertura: matriz completa')),
        ('--matriz', dict(action='store_true', help='cobertura: uma linha por slot, paginada por --limite e --pular')),
        ('--repetir-falhas', dict(action='store_true', help='indexar: tenta de novo o que falhou; sem IDs nem --todos, só isso')),
        ('--bloco', dict(type=int, default=25, help='indexar: slots por transação, encerrada também a cada 2 s')),
        ('--piso-gb', dict(type=float, default=5., help='indexar: para com menos GiB livres que isto')),
        ('--teto-gb', dict(type=float, default=2., help='indexar: para se o índice crescer mais GiB que isto na rodada')),
        ('--clipe', dict(help='ficha, comparar e consultar: nome do clipe, do arquivo ou a categoria')), ('--osso', dict(help='osso exato')),
        ('--lado', dict(choices=['esquerdo', 'direito'])), ('--inicio', dict(type=float, help='começo da janela, de 0 a 1: fração da fase, ou do clipe sem --fase. Os domínios medem os mesmos quadros')),
        ('--fim', dict(type=float, help='fim da janela, na mesma unidade')), ('--fase', dict(choices=['clipe', 'apoio_direito', 'apoio_esquerdo'], help='a que se refere a janela')),
        ('--componente', dict(help='peça: tentaculo, cauda, L_WhipA')), ('--json', dict(action='store_true', help='uma linha, para programas')), projeto=False)


def executar(a):
    op, n = a.operacao, a.limite if a.limite is not None else 40
    opcoes = {k: getattr(a, k) for k in OPCOES}
    try:
        if n < 1 or a.pular < 0:
            raise ValueError('--limite precisa ser positivo e --pular não pode ser negativo')
        if (q := dict(ficha=1, comparar=2, impacto=1, consultar=2).get(op)) and len(a.alvos) != q:
            raise ValueError('consultar pede um ID e o texto entre aspas' if op == 'consultar' else f'{op} pede {q} alvo{"s" if q > 1 else ""}')
        if op == 'inventariar':
            r = inventariar(a.lista, a.alvos, n, a.pular)
        elif op == 'indexar':
            if hasattr(os, 'nice'):
                projeto._baixar()
            r = indexar(a.alvos, a.todos, a.limite, a.dominios, a.repetir_falhas, a.bloco, a.piso_gb, a.teto_gb, aviso=lambda t: print(t, file=sys.stderr, flush=True))
        elif op == 'cobertura':
            r = cobertura(a.alvos, a.matriz or a.todos, 1 << 30 if a.todos else n, a.pular)
        elif op == 'ficha':
            r = ficha(a.alvos[0], a.dominios, n, **opcoes)
        elif op == 'comparar':
            r = comparar(*a.alvos, a.dominios, n, **opcoes)
        elif op == 'consultar':
            r = consultar(*a.alvos, a.dominios, a.limite or 12, **opcoes)
        else:
            r = impacto(a.alvos[0], n, **opcoes)
        print(json.dumps(r, ensure_ascii=False, allow_nan=False, indent=None if a.json else 2))
    except (KeyError, ValueError, OSError, sqlite3.Error) as e:
        raise SystemExit(str(e)) from None
    if op == 'indexar' and (r['total_de_falhas'] or r['parada'] or r['suspensos'] or r['indisponiveis']):
        raise SystemExit(1)
