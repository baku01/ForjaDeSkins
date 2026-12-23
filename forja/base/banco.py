"""O banco da base (SQLite): um arquivo, várias tabelas, escrita segura entre processos."""
import sqlite3
from . import BANCO

VERSAO = 1


class SemBanco(SystemExit):
    pass


def abrir(escrever=True):
    """Conexão com espera de 60 s: vários processos podem gravar, um de cada vez."""
    if not escrever:
        if not BANCO.exists():
            raise SemBanco('o banco não existe. Ele sai do seu jogo com `./f base tudo` (horas; retoma de onde parou)')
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


def consultar(sql, *a):
    """SELECT -> [dict]"""
    c = abrir(False)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(sql, a)]
    finally:
        c.close()
