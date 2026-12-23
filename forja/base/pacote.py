"""Distribuição offline das duas bases derivadas, sem arquivos do cliente."""
from contextlib import closing
import gzip
import hashlib
import json
import os
import sqlite3
import tempfile
from pathlib import Path

from . import BASE

PASTA = BASE / 'metricas'
NOMES = ('lol.sqlite', 'curvas.sqlite')
BLOCO = 40 * 1024**2


def verificar(arquivo):
    with closing(sqlite3.connect(arquivo.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
        if db.execute('pragma quick_check').fetchall() != [('ok',)]:
            raise SystemExit(f'Base inválida: {arquivo}')
        tabelas = [r[0] for r in db.execute("select name from sqlite_master where type='table'")]
        return dict(meta=dict(db.execute('select chave, valor from meta where chave != ?', ("cores_chao",))),
                    linhas={t: db.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for t in tabelas})


def exportar(destino):
    """Crie em pasta vazia e revise antes de versionar."""
    destino = Path(destino).resolve()
    destino.mkdir(parents=True, exist_ok=True)
    if any(destino.iterdir()):
        raise SystemExit('Escolha uma pasta vazia')
    manifesto = {}
    with tempfile.TemporaryDirectory() as temp:
        for nome in NOMES:
            origem = BASE / 'dados' / nome
            copia = Path(temp).resolve() / nome
            with closing(sqlite3.connect(origem.as_uri() + '?mode=ro', uri=True)) as db:
                db.execute('VACUUM INTO ?', (str(copia),))
            info = manifesto[nome] = verificar(copia)
            h = hashlib.sha256()
            with copia.open('rb') as f:
                parte = 0
                while dados := f.read(BLOCO):
                    if any(p in dados for p in (b'/Users/', b'/home/', b'C:\\Users\\')):
                        raise SystemExit(f'Caminho pessoal em {nome}')
                    h.update(dados)
                    parte += 1
                    (destino / f'{nome}.{parte:03}.gz').write_bytes(gzip.compress(dados, compresslevel=5, mtime=0))
            info.update(partes=parte, sha256=h.hexdigest(), bytes=copia.stat().st_size)
    (destino / 'manifesto.json').write_text(json.dumps(manifesto, indent=2, ensure_ascii=False) + '\n', encoding='utf8')


def restaurar(destino=BASE / 'dados', pasta=PASTA):
    manifesto = json.loads((pasta / 'manifesto.json').read_text(encoding='utf8'))
    destino.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destino) as temp:
        novos = []
        for nome in NOMES:
            alvo = destino / nome
            if alvo.exists():
                print(f'Preservado {alvo}')
                continue
            info = manifesto[nome]
            h = hashlib.sha256()
            copia = Path(temp).resolve() / nome
            with copia.open('wb') as f:
                for i in range(1, info['partes'] + 1):
                    with gzip.open(pasta / f'{nome}.{i:03}.gz') as parte:
                        while bloco := parte.read(1024**2):
                            h.update(bloco)
                            f.write(bloco)
            if h.hexdigest() != info['sha256'] or copia.stat().st_size != info['bytes']:
                raise SystemExit(f'Falha de integridade em {nome}')
            verificar(copia)
            novos.append((copia, alvo))
        for copia, alvo in novos:
            os.link(copia, alvo)  # publicação exclusiva, sem sobrescrever uma extração concorrente
            print(f'Restaurado {alvo}')
