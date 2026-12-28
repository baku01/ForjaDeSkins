"""O banco da base (SQLite): um arquivo, várias tabelas, escrita segura entre processos."""
import hashlib
import os
import shutil
import sqlite3
import sys
import urllib.request
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from . import BANCO

VERSAO = 1
# O banco inteiro, como saiu da extração: arquivo único, sem compressão. Vem da versão publicada no repositório porque o GitHub não aceita mais de 100 MB num commit
URL = 'https://github.com/baku01/ForjaDeSkins/releases/download/dados-16.24/lol.sqlite'
BYTES, SHA256 = 454594560, '7a9ab54dfd7b76fec1a7398a0276e30f3d89a2ab02d60d1c997390be5ec9b2da'


def baixar():
    """Traz o banco uma vez (455 MB) e confere byte a byte antes de pôr no lugar"""
    if os.environ.get('FORJA_SEM_REDE'):
        raise SemBanco('falta lol.sqlite e FORJA_SEM_REDE está ligado. Com o jogo instalado, rode ./f base tudo e ./f base curvas')
    BANCO.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(BANCO.parent).free < BYTES + 1.5e9:
        raise SemBanco('sem espaço para o banco: ele tem 455 MB e o disco precisa ficar com 1,5 GB livre')
    print(f'baixando o banco de métricas da Riot (455 MB, uma vez só): {URL}', file=sys.stderr, flush=True)
    tmp, h, n = BANCO.with_name(f'{BANCO.name}.{os.getpid()}.parcial'), hashlib.sha256(), 0
    try:
        with urllib.request.urlopen(urllib.request.Request(URL, headers={'User-Agent': 'forja-de-skins'})) as r, open(tmp, 'wb') as o:
            while b := r.read(1 << 20):
                o.write(b)
                h.update(b)
                n += len(b)
        if h.hexdigest() != SHA256:
            raise SemBanco(f'o banco chegou diferente do publicado ({n} de {BYTES} bytes): rode de novo')
        tmp.rename(BANCO)
    except OSError as e:
        raise SemBanco(f'não deu para baixar o banco ({e}). Com o jogo instalado, rode ./f base tudo e ./f base curvas. ./f base faixa ataque só descreve a categoria')
    finally:
        tmp.unlink(missing_ok=True)


class SemBanco(SystemExit):
    pass


def abrir(escrever=True):
    """Conexão com espera de 60 s: vários processos podem gravar, um de cada vez."""
    if not escrever:
        if not BANCO.exists():
            baixar()
        return sqlite3.connect(f'file:{BANCO}?mode=ro', uri=True, timeout=60)
    BANCO.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(BANCO, timeout=60)
    c.execute('PRAGMA journal_mode=WAL')
    c.execute('PRAGMA synchronous=NORMAL')
    c.execute('CREATE TABLE IF NOT EXISTS meta(chave TEXT PRIMARY KEY, valor TEXT)')
    return c


def gravar(c, tabela, linhas, chave, troca=True):
    """linhas: [dict]. Cria a tabela e colunas que faltarem; `chave` é a chave primária (lista). Rodar de novo troca a linha, não repete."""
    if not linhas:
        return 0
    q = lambda x: '"' + x.replace('"', '') + '"'
    cols = list(dict.fromkeys(k for l in linhas for k in l))
    tipo = lambda k: next(({int: 'INTEGER', bool: 'INTEGER', float: 'REAL'}.get(type(l[k]), 'TEXT') for l in linhas if l.get(k) is not None), 'REAL')
    c.execute(f"CREATE TABLE IF NOT EXISTS {q(tabela)}({', '.join(f'{q(k)} {tipo(k)}' for k in cols)}, PRIMARY KEY({', '.join(map(q, chave))}))")
    tem = {r[1] for r in c.execute(f'PRAGMA table_info({q(tabela)})')}
    for k in cols:
        if k not in tem:
            c.execute(f'ALTER TABLE {q(tabela)} ADD COLUMN {q(k)} {tipo(k)}')
    c.executemany(f"INSERT OR {'REPLACE' if troca else 'IGNORE'} INTO {q(tabela)}({', '.join(map(q, cols))}) VALUES({', '.join('?' * len(cols))})", [[l.get(k) for k in cols] for l in linhas])
    return len(linhas)


def conteudo(arq):
    """Assinatura do que o banco guarda: o `meta`, até que linha vai cada tabela e com que versão. Medir de novo muda a linha ou a versão.

    A data do arquivo não serve: restaurar o banco, ou medir de novo só a cor, dava por velho um acervo que leva 40 minutos. A cor fica de fora: nada do acervo sai dela."""
    s = Path(arq).stat()
    return _conteudo(str(Path(arq).resolve()), s.st_size, s.st_mtime_ns)


@lru_cache(8)
def _conteudo(arq, *_):
    with closing(sqlite3.connect(Path(arq).as_uri() + '?mode=ro', uri=True, timeout=60)) as c:
        r = c.execute("SELECT chave, valor FROM meta WHERE chave NOT LIKE 'cores%' ORDER BY 1").fetchall()
        for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name NOT IN ('meta', 'cores', 'cores_formas') ORDER BY 1").fetchall():
            versoes = any(x[1] == 'versao' for x in c.execute(f'PRAGMA table_info("{t}")'))
            r += [t, *c.execute(f'SELECT max(rowid) FROM "{t}"'), *(c.execute(f'SELECT versao, count(*) FROM "{t}" GROUP BY 1') if versoes else ())]
    return hashlib.sha256(repr(r).encode()).hexdigest()[:20]


def consultar(sql, *a):
    """SELECT -> [dict]"""
    c = abrir(False)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(sql, a)]
    finally:
        c.close()
