"""Nomes dos hashes de BIN: índice SQLite dos dicionários de texto, para não reler 440 mil linhas em cada comando.

Cada processo reutiliza a primeira leitura da pasta. Na abertura conferimos tamanho, mtime, ctime e inode.
Cada linha guarda o arquivo de origem: há hashes com nomes diferentes em arquivos diferentes, e quem consulta escolhe a ordem.
"""
import atexit
import os
import sqlite3
from operator import index
from pathlib import Path

VERSAO = 1
ARQUIVOS = ('hashes.bintypes.txt', 'hashes.binfields.txt', 'hashes.binentries.txt', 'hashes.binhashes.txt')
_abertos = {}


@atexit.register
def fechar(pasta=None):
    """Libera o dicionário de uma pasta ou, na saída, os do processo atual."""
    pasta = None if pasta is None else str(Path(pasta))                # a mesma forma da chave: barra final não conta
    for chave in list(_abertos):
        pid, caminho = chave
        if pid == os.getpid() and (pasta is None or caminho == pasta):
            _abertos.pop(chave).close()


def _com_sinal(h):
    """O inteiro do SQLite vai até 2^63. O hash de arquivo do WAD tem 64 bits: o que passa disso é guardado e procurado como negativo, e os de 32 bits não mudam."""
    return h - (1 << 64) if h >= 1 << 63 else h


def _linhas(p, arq):
    with open(p, encoding='utf8') as f:
        for l in f:
            h, _, n = l.rstrip('\n').partition(' ')
            if len(h) in (8, 16):
                yield _com_sinal(int(h, 16)), arq, n


def _assinatura(pasta):
    partes = [str(VERSAO)]
    for f in ARQUIVOS:
        p = pasta / f
        if p.exists():
            s = p.stat()
            partes.append(f'{f}:{s.st_size}:{s.st_mtime_ns}:{s.st_ctime_ns}:{s.st_ino}')
    return '|'.join(partes)


def _preencher(c, pasta, assinatura):
    c.execute('create table n(h integer, arq integer, v text, primary key(h, arq)) without rowid')
    for i, f in enumerate(ARQUIVOS):
        if (pasta / f).exists():
            c.executemany('insert or ignore into n values(?,?,?)', _linhas(pasta / f, i))
    c.execute('create table meta(assinatura text)')
    c.execute('insert into meta values(?)', (assinatura,))
    c.commit()


def _criar(pasta, destino, assinatura):
    tmp = destino.with_name(f'{destino.name}.{os.getpid()}.parcial')
    tmp.unlink(missing_ok=True)
    c = sqlite3.connect(tmp)
    try:
        _preencher(c, pasta, assinatura)
    finally:
        c.close()
    os.replace(tmp, destino)


def _assinatura_de(p):
    try:
        c = sqlite3.connect(p.resolve().as_uri() + '?mode=ro', uri=True)
        try:
            return c.execute('select assinatura from meta').fetchone()[0]
        finally:
            c.close()
    except (sqlite3.Error, TypeError):
        return None


def _abrir(pasta):
    chave = (os.getpid(), str(pasta))                              # conexão não atravessa fork
    if chave not in _abertos:
        destino, assinatura = pasta / 'nomes.sqlite', _assinatura(pasta)
        try:
            if _assinatura_de(destino) != assinatura:
                _criar(pasta, destino, assinatura)
            c = sqlite3.connect(destino.resolve().as_uri() + '?mode=ro', uri=True, check_same_thread=False)
        except (OSError, sqlite3.OperationalError):
            c = sqlite3.connect(':memory:', check_same_thread=False)
            try:
                _preencher(c, pasta, assinatura)
            except BaseException:
                c.close()
                raise
        _abertos[chave] = c
    return _abertos[chave]


def procurar(pasta, h, ordem):
    """Nomes de `h` nos arquivos pedidos, na ordem de `ordem`."""
    pasta = Path(pasta)
    if not pasta.is_dir():
        return []
    achados = dict(_abrir(pasta).execute('select arq, v from n where h=?', (_com_sinal(index(h)),)))
    return [achados[i] for i in map(ARQUIVOS.index, ordem) if i in achados]


def chaves(pasta, ordem):
    arquivos = set(map(ARQUIVOS.index, ordem))
    anterior = None
    for h, arq, v in _abrir(pasta).execute('select h, arq, v from n order by h, arq'):
        if h != anterior and arq in arquivos and len(v.split()) == 1:
            yield h & (1 << 64) - 1
            anterior = h
