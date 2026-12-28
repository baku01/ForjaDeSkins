"""Base sintética local no lugar da base da Riot. A consulta é a de produção; só o arquivo SQLite é do ensaio."""
import collections
import contextlib
import hashlib
import io
import sqlite3
import tempfile
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from forja import catalogo, formatos as fm, investiga as inv
from forja.base import banco


NOMES = 'Run Run_Base Dance Idle1 Attack1 Spell1 Spell2 Spell3 Queda AtomicClipData animationGraphData SkinCharacterDataProperties VfxSystemDefinitionData ResourceResolver'.split()


def nomes_da_prova():
    """Os nomes que as provas escrevem nos grafos. O dicionário da comunidade só chega no primeiro `./f extrair`: num clone novo, dez provas viam número onde esperavam `Run`."""
    from forja import estudo
    real, dela = estudo.nomes_bin(), {fm.H(n): n for n in NOMES}
    return patch.object(estudo, 'nomes_bin', lambda: collections.ChainMap(dela, real))


def catalogo_pequeno(arq, P=None, extra=()):
    """Banco mínimo no lugar da base da Riot: o slot 0 do campeão do projeto `P`, com os ANMs originais dele, e `extra` slots de referência.
    Sem lote e sem índice anexado."""
    arq = Path(arq)
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.unlink(missing_ok=True)
    h = lambda rel: f'{fm.hash_caminho(rel.lower()):016x}'
    with contextlib.closing(sqlite3.connect(arq)) as db, db:
        # cadeias e medidas ficam vazias: a base não oferece movimento de referência a ninguém
        for t in ('meta(chave,valor)', 'campeoes(ch,papel)', 'skins(ch,skin,chroma,nome,grafo,skn,skl)', 'clipes(grafo,anm,clipe)', 'anms(anm,ch,conteudo)',
                  'cadeias(ch,conteudo,categoria,gomos)', 'medidas(ch,skin,anm,conteudo,aditivo)', 'corpos(ch,skl)', 'tempos(ch)',
                  'cores(ch,skin,tex_paleta,tex_L50,tex_S50,foco_claro_cabeca,vfx_paleta)'):
            db.execute('create table ' + t)
        db.execute("insert into meta values('patch','ensaio')")
        if P is None:
            return arq
        db.execute('insert into campeoes(ch) values(?)', (P.campeao,))
        db.execute("insert into skins values(?,0,0,'ensaio','g',?,?)", (P.campeao, h(P.rel('principal', 'skn')), h(P.rel('principal', 'skl'))))
        d = P.rel('principal', 'animacoes')
        for f in sorted(P.orig(d).glob('*.anm')):
            db.execute("insert into clipes(grafo,anm) values('g',?)", (h(f'{d}/{f.name}'),))
            db.execute("insert into anms values(?,?,?)", (h(f'{d}/{f.name}'), P.campeao, hashlib.blake2b(f.read_bytes(), digest_size=8).hexdigest()))
        for ch in extra:
            db.execute('insert into campeoes(ch) values(?)', (ch,))
            db.execute("insert into skins values(?,0,0,'referencia',?,?,?)", (ch, 'g_' + ch, 'skn_' + ch, 'skl_' + ch))
    return arq


def png(n=0):
    """PNG verdadeiro e minúsculo; `n` muda o conteúdo."""
    b = io.BytesIO()
    Image.new('RGB', (4, 4), (n % 256, n // 256 % 256, 90)).save(b, 'PNG')
    return b.getvalue()


@contextlib.contextmanager
def cache_proprio():
    """Cache de medidas só deste ensaio: nenhum ensaio lê nem regrava o de outro, nem o do repositório.
    Em série no mesmo processo, para nenhum filho voltar ao destino padrão."""
    with tempfile.TemporaryDirectory() as t, patch.object(inv, 'GUARDA', Path(t) / 'validacao'), \
            patch.object(inv, 'paralelo', lambda tarefas, n: [f(*a) for f, *a in tarefas]):
        yield


@contextlib.contextmanager
def base_sintetica(P):
    """Catálogo temporário com o slot do projeto `P`, visto por quem consulta. A base real não é aberta."""
    with tempfile.TemporaryDirectory() as t, cache_proprio():
        arq = catalogo_pequeno(Path(t) / 'lol.sqlite', P)
        with patch.object(banco, 'BANCO', arq), patch.object(catalogo, 'BANCO', arq), patch.object(catalogo, 'RAIZ', Path(t)):
            yield arq
