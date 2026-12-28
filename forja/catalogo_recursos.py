"""Recursos citados pelos BIN de um slot, seus WAD e animações órfãs.

A sessão, a transação e a versão do domínio pertencem a catalogo_integral.
"""
import hashlib
import json
import re
import time
from collections import Counter
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import formatos as fm, projeto

SITUACAO = ('no WAD do personagem', 'em outro WAD', 'só com a outra extensão (.dds/.tex)', 'ausente')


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
    return next((r[0] for r in db.execute('select n from idx.acervo_recursos where hash=?', (f'{h:016x}',))), None)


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


def abrir_wad(db, wad, caminho, marca):
    """Abre o WAD e descarta os registros que vieram dele se a fonte mudou."""
    w = _wad(caminho, marca)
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


def indexar(db, slot, wad, w):
    """Segue os BIN ligados a partir da raiz do slot, sem visitar o mesmo BIN duas vezes."""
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


def consultar(db, slot, wad, limite, corta):
    """Separa referências diretas e por link, aplicando o mesmo limite a cada lista."""
    chave = dict(wad=wad, raiz=f'{fm.hash_caminho(_raiz(slot)):016x}')
    linhas = [dict(r) for r in db.execute(ALCANCE + '''select q.hash,q.caminho,min(r.situacao) situacao,max(r.link) link,min(a.fundo) fundo
        from alcance a join idx.acervo_refs r on r.bin=a.bin join idx.acervo_recursos q on q.n=r.recurso group by q.n order by situacao desc,fundo,q.caminho''', chave)]
    if not linhas and not db.execute(ALCANCE + 'select 1 from alcance', chave).fetchone():
        return dict(estado='não indexado')
    for l in linhas:
        l['situacao'], l['por'] = SITUACAO[l['situacao']], 'link' if l.pop('fundo') else 'BIN do slot'
    ext = Counter((l['caminho'] or '.sem nome').rsplit('.', 1)[-1] for l in linhas)
    return dict(estado='indexado', por_situacao=Counter(l['situacao'] for l in linhas), por_extensao=dict(ext.most_common()),
                bins_ligados=corta([l for l in linhas if l['link']], limite), recursos=corta([l for l in linhas if not l['link']], limite),
                limites='Um BIN ligado pode servir a várias skins: a citação por link não prova que este slot usa o recurso. Referência só por hash não permite testar a outra extensão.')
