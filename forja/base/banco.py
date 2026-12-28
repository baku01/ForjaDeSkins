"""O banco da base (SQLite): um arquivo, várias tabelas, escrita segura entre processos."""
import hashlib
import sqlite3
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from . import BANCO

VERSAO = 1


class SemBanco(SystemExit):
    pass


def abrir(escrever=True):
    """Conexão com espera de 60 s: vários processos podem gravar, um de cada vez."""
    if not escrever:
        if not BANCO.exists():
            raise SemBanco('falta a base de medidas da Riot, base/dados/lol.sqlite. Rode ./f base restaurar: é local e leva segundos')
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
