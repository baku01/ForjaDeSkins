"""Pacotes no visor: jogo, base e `.fantome` sintéticos numa pasta temporária. Só a última prova usa o jogo e o pacote reais, e é pulada sem eles.

  .venv/bin/python -B -m testes.teste_visor_pacote
"""
import contextlib
import hashlib
import io
import json
import sqlite3
import struct
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forja import formatos as fm, visor_catalogo, visor_pacote as v                      # noqa: E402
from forja.decisao import exemplo                                               # noqa: E402

H, C = fm.H, fm.nu.Campo
PELE = 'assets/characters/zed/skins/base/pele.tex'


def _bin(entradas, links=()):
    b = object.__new__(fm.Bin)
    b.versao, b.links, b.cauda, b.entradas = 3, list(links), b'', entradas
    return b.bytes()


def _skin(ch, n, tex, escala=1.):
    malha = [C(H('skeleton'), 16, f'assets/{ch}/{n}.skl'), C(H('simpleSkin'), 16, f'assets/{ch}/{n}.skn'), C(H('texture'), 16, tex), C(H('skinScale'), 10, escala)]
    anima = C(H('SkinAnimationProperties'), 131, [C(H('animationGraphData'), 132, 2)], H('skinAnimationProperties'))
    return _bin([fm.Entrada(1, H('SkinCharacterDataProperties'), [C(H('skinMeshProperties'), 131, malha, H('SkinMeshDataProperties')), anima])], [f'data/characters/{ch}/animations/skin0.bin'])


@lru_cache(1)
def _jogo():
    """{personagem: {caminho: bytes}}: zed/0, zed/1 e ahri/0."""
    with tempfile.TemporaryDirectory() as t:
        p = exemplo.criar(Path(t) / 'x') / 'original'
        skl, skn, anm = ((p / x).read_bytes() for x in ('corpo.skl', 'corpo.skn', 'anim/run.anm'))
    r = {}
    for ch, skins in dict(zed=(0, 1), ahri=(0,)).items():
        clipe = C(0, 130, [C(H('mAnimationResourceData'), 131, [C(H('mAnimationFilePath'), 16, f'assets/{ch}/run.anm')], H('AnimationResourceData'))], H('AtomicClipData'))
        r[ch] = {f'assets/{ch}/run.anm': anm, f'data/characters/{ch}/animations/skin0.bin': _bin([fm.Entrada(2, H('animationGraphData'), [C(H('mClipDataMap'), 134, [(H('Run'), clipe)], chave=17, item=130)])])}
        for n in skins:
            tex = PELE if (ch, n) == ('zed', 0) else f'assets/{ch}/pele{n}.tex'
            r[ch] |= {f'data/characters/{ch}/skins/skin{n}.bin': _skin(ch, n, tex), f'assets/{ch}/{n}.skl': skl, f'assets/{ch}/{n}.skn': skn, tex: b'pele do jogo'}
    return r


@contextlib.contextmanager
def mundo():
    """-> a pasta com os WAD instalados. No fim, nada nela pode ter mudado."""
    with tempfile.TemporaryDirectory() as t:
        raiz = Path(t)
        for ch, arq in _jogo().items():
            (raiz / f'{ch}.wad').write_bytes(fm.montar_wad(arq))
        with contextlib.closing(sqlite3.connect(raiz / 'lol.sqlite')) as db, db:
            db.execute('create table meta(chave,valor)')
            db.execute("insert into meta values('patch','ensaio')")
            db.execute('create table campeoes(ch,wad,papel)')
            db.execute('create table skins(ch,skin,id,nome,chroma,grafo,skl,skn,tem_malha)')
            db.execute('create table clipes(grafo,clipe,anm)')
            h = lambda x: f'{fm.hash_caminho(x):016x}'
            for ch, skins in dict(zed=(0, 1), ahri=(0,)).items():
                db.execute("insert into campeoes values(?,?,'campeao')", (ch, ch))
                db.execute('insert into clipes values(?,?,?)', (ch + '/0', 'Run', h(f'assets/{ch}/run.anm')))
                for n in skins:
                    db.execute('insert into skins values(?,?,?,?,0,?,?,?,1)', (ch, n, None, f'{ch.capitalize()} {n}', ch + '/0', h(f'assets/{ch}/{n}.skl'), h(f'assets/{ch}/{n}.skn')))
        marca = lambda: {p.name: (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).digest()) for p in raiz.iterdir()}
        antes = marca()
        v.limpar()
        try:
            with patch.object(v.banco, 'BANCO', raiz / 'lol.sqlite'), patch.object(v.estudo, 'wad_catalogo', lambda w: raiz / f'{w}.wad'), patch.object(v, '_locais', lambda *a: ({}, {}, {}, {})):
                yield raiz
        finally:
            v.limpar()
        assert marca() == antes, 'importar não pode tocar no jogo nem criar arquivo ao lado dele'


def fantome(arquivos, info=None, wad='WAD/Zed.wad.client', modo=zipfile.ZIP_DEFLATED):
    """arquivos: o conteúdo do WAD, ou None para não ter um."""
    s = io.BytesIO()
    with zipfile.ZipFile(s, 'w', modo) as z:
        z.writestr('META/info.json', json.dumps(info or dict(Name='Meu Zed', Version='1.0', Author='eu')))
        if arquivos is not None:
            z.writestr(wad, fm.montar_wad(arquivos))
    return s.getvalue()


def zipado(**extras):
    s = io.BytesIO()
    with zipfile.ZipFile(s, 'w') as z:
        for nome, d in extras.items():
            z.writestr(nome, d)
    return s.getvalue()


NOVA = {'data/characters/zed/skins/skin0.bin': _skin('zed', 0, PELE, 1.2), PELE: b'pele nova'}


def recusa(trecho, *a, **k):
    antes = v.fichas()
    try:
        v.importar(*a, **k)
    except ValueError as e:
        assert trecho in str(e), (trecho, str(e))
    else:
        raise AssertionError(f'devia recusar: {trecho}')
    assert v.fichas() == antes, 'pacote recusado não deixa ficha'


# ------------------------------------------------------------------
def teste_contrato_da_importacao():
    with mundo():
        r = v.importar(fantome(NOVA), 'meu.fantome')
        x, = r['skins']
        assert r['avisos'] == [] and x == dict(id=x['id'], base='zed/0', nome='Meu Zed', campeao='Zed 0', slot=0, croma=False, forma=False, pacote=True, nome_da_base='Zed 0', versao='1.0', autor='eu', trocados=2), r
        s = v.obter(x['id'])
        assert x['id'] == f'mod-{s.hash}-zed/0' and s.base == 'zed/0' and s.ficha == x and v.fichas() == [x]
        assert v.obter('zed/0') is v.obter('mod-0-zed/0') is v.obter(None) is None
        x['nome'] = s.ficha['nome'] = 'outro'
        assert s.ficha['nome'] == v.fichas()[0]['nome'] == 'Meu Zed', 'quem recebe a ficha não muda a do registro'
        v.limpar()
        assert v.fichas() == [] and v.obter(x['id']) is None


def teste_fonte_cobre_o_jogo_e_cai_nele():
    with mundo():
        s = v.obter(v.importar(fantome(NOVA))['skins'][0]['id'])
        f, g = s.fonte(), s.fonte()
        assert f is not g and f.d != g.d, 'cada um fecha o seu'
        g.fecha()
        try:
            assert f.bytes(PELE) == f.bytes(PELE.upper()) == f.bytes(fm.hash_caminho(PELE)) == b'pele nova'
            assert f.bytes('assets/zed/pele1.tex') == b'pele do jogo' and f.tem('assets/zed/0.skn') and f.tem(PELE) and not f.tem('nao/existe.tex')
            assert f.arq(PELE).read_bytes() == b'pele nova'
            F = v.cor.Ficha(f, 'zed', 0)
            assert abs(F.aspecto()['escala'] - 1.2) < 1e-6 and [v.estudo.arquivo_do(c) for c in F.grafo().values()] == ['assets/zed/run.anm']
        finally:
            f.fecha()
        assert not f.d.exists()


def teste_mesmo_conteudo_e_o_mesmo_pacote():
    with mundo():
        a = v.importar(fantome(NOVA), 'a.fantome')
        assert v.importar(fantome(NOVA), 'a.fantome') == a
        b = v.importar(fantome(NOVA, dict(Name='Outro nome'), modo=zipfile.ZIP_STORED), 'b.zip')
        assert b['skins'] == a['skins'] and len(v.fichas()) == 1, 'recomprimido e com outro nome, é o mesmo'
        c = v.importar(fantome(NOVA | {PELE: b'terceira pele'}))
        assert c['skins'][0]['id'] != a['skins'][0]['id'] and len(v.fichas()) == 2


def teste_varias_skins_e_a_intocada_fica_de_fora():
    with mundo():
        r = v.importar(fantome(NOVA | {'data/characters/zed/skins/skin1.bin': _skin('zed', 1, PELE)}))
        assert [x['base'] for x in r['skins']] == ['zed/0', 'zed/1'] and r['skins'][1]['nome'] == 'Meu Zed (Zed 1)', r
        igual = {'data/characters/zed/skins/skin1.bin': _jogo()['zed']['data/characters/zed/skins/skin1.bin']}
        r = v.importar(fantome(NOVA | igual))
        assert [x['base'] for x in r['skins']] == ['zed/0'] and 'zed/1' in r['avisos'][0], r


def teste_o_nome_do_wad_nao_decide_a_skin():
    with mundo():
        r = v.importar(fantome({'data/characters/ahri/skins/skin0.bin': _skin('ahri', 0, PELE), PELE: b'x'}, wad='WAD/Zed.wad.client'))
        assert [x['base'] for x in r['skins']] == ['ahri/0'], r


def teste_pacote_parcial_pede_base_que_corresponda():
    so_pele, so_malha = fantome({PELE: b'pele nova'}), fantome({'assets/zed/1.skn': _jogo()['zed']['assets/zed/1.skn'] + b''})
    with mundo():
        recusa('diga a base', so_pele)
        recusa('zed/1', so_malha)                                        # o catálogo sabe de quem é a malha
        recusa('nenhum arquivo que ahri/0 use', so_pele, base='ahri/0')
        recusa('nenhum arquivo que zed/1 use', so_pele, base='zed/1')
        for ruim in ('zed/99', '../zed/0', 'zed', 'mod-1-zed/0'):
            recusa('base desconhecida', so_pele, base=ruim)
        r = v.importar(so_pele, base='zed/0')
        assert [x['base'] for x in r['skins']] == ['zed/0'] and r['skins'][0]['trocados'] == 1, r
        r = v.importar(fantome({'assets/zed/run.anm': _jogo()['ahri']['assets/ahri/run.anm']}), base='zed/1')
        assert r['skins'][0]['base'] == 'zed/1' and 'iguais aos do jogo' in r['avisos'][0], 'a animação vem pelo grafo'


def teste_wad_puro_e_arquivos_soltos():
    with mundo():
        a = v.importar(fm.montar_wad(NOVA), r'C:\mods\Zed.wad.client')['skins'][0]
        assert a['nome'] == 'Zed' and a['base'] == 'zed/0', a
        for prefixo in ('RAW/', 'WAD/Zed.wad.client/'):
            r = v.importar(zipado(**{prefixo + k: d for k, d in NOVA.items()}))
            assert r['skins'][0]['id'] == a['id'], 'o mesmo conteúdo, em qualquer embalagem'


def teste_recusa_o_que_nao_e_seguro():
    with mundo():
        for d in (b'', None, 'texto'):
            recusa('vazio', d)
        recusa('não é um .fantome', b'qualquer coisa')
        recusa('não tem WAD', fantome(None))
        for ruim in ('../fora.txt', '/etc/passwd', 'C:/x.txt', 'WAD\\..\\..\\x'):
            recusa('inseguro', zipado(**{ruim: b'x', 'RAW/' + PELE: b'x'}))
        recusa('repetido', zipado(**{'RAW/a.tex': b'x', 'raw/A.tex': b'y'}))
        with patch.object(v, 'MAX_ENVIO', 10):
            recusa('passa de', fantome(NOVA))
        with patch.object(v, 'MAX_ITENS', 1):
            recusa('demais', fantome(NOVA))
        with patch.object(v, 'MAX_GUARDADO', 10):
            recusa('reinicie', fantome(NOVA))
        cheio = fantome({'data/characters/zed/skins/skin0.bin': NOVA['data/characters/zed/skins/skin0.bin'], PELE: bytes(1 << 20)})
        with patch.object(v, 'MAX_ABERTO', 1 << 19):
            recusa('passa de', cheio)


def teste_corrompido_nao_entra():
    with mundo():
        inteiro = fantome(NOVA)
        recusa('', inteiro[:len(inteiro) // 2])
        w = fm.montar_wad(NOVA)
        recusa('corrompido', w[:-5])
        recusa('corrompido', w[:300])
        recusa('corrompido', w[:-20] + bytes(20))
        recusa('corrompido', w[:268] + b'\xff' * 4 + w[272:])                 # diz ter 4 bilhões de arquivos
        i = w.index(struct.pack('<Q', fm.hash_caminho(PELE)))
        recusa('declarado', w[:i + 16] + struct.pack('<I', 3) + w[i + 20:])   # abre para mais do que declara
        recusa('zed/0', fantome({**NOVA, 'data/characters/zed/skins/skin0.bin': b'PROP lixo'}))
        recusa('zed/0', fantome({**NOVA, 'assets/zed/0.skn': b'malha lixo'}))


def teste_bomba_para_no_tamanho_declarado():
    # O teste do leitor em Rust conta os bytes. Aqui a bomba entra pelo WAD dentro do zip.
    w = fm.montar_wad({PELE: bytes(1 << 20)})
    (_, pos, n, tamanho, tipo), = fm.nu.wad_indice(w)
    assert tipo == 3 and tamanho == 1 << 20
    bomba = w[pos:pos + n] * 64
    assert len(bomba) < 10_000
    cab = bytearray(w[:pos])
    struct.pack_into('<II', cab, 272 + 12, len(bomba), 1000)
    with mundo():
        recusa('declarado', zipado(**{'WAD/Zed.wad.client': cab + bomba}), base='zed/0')


def teste_blocos_com_e_sem_compressao():
    import gzip
    w = fm.montar_wad({PELE: b'pele'})
    (_, pos, n, _, _), = fm.nu.wad_indice(w)
    z = w[pos:pos + n]
    for tipo, bloco in ((0, b'pele'), (1, gzip.compress(b'pele')), (3, z), (4, b'pe' + z + z)):
        esperado = b'pepelepele' if tipo == 4 else b'pele'
        tamanho = len(esperado)
        assert v._descomprimir(tipo, bloco, tamanho) == esperado
        for d, t in ((bloco, tamanho - 1), (bloco, tamanho + 1), (bloco[:-1], tamanho)):
            try:
                v._descomprimir(tipo, d, t)
            except ValueError:
                continue
            raise AssertionError((tipo, len(d), t))


def teste_tamanho_declarado_so_e_obrigatorio_na_importacao():
    import gzip
    w = fm.montar_wad({PELE: b'pele'})
    (_, pos, n, _, _), = fm.nu.wad_indice(w)
    z = w[pos:pos + n]
    with mundo(), tempfile.TemporaryDirectory() as t:
        p = Path(t) / 'pele.wad.client'
        for tipo, bloco in ((0, b'pele'), (1, gzip.compress(b'pele')), (3, z), (4, z)):
            for tamanho in (3, 5):
                cab = bytearray(w[:pos])
                struct.pack_into('<IIB', cab, 272 + 12, len(bloco), tamanho, tipo)
                dados = bytes(cab) + bloco
                p.write_bytes(dados)
                assert fm.Wad(p).ler(PELE) == b'pele', (tipo, tamanho)
                recusa('tamanho diferente do declarado', dados, base='zed/0')


def teste_nome_de_fora_sai_limpo():
    with mundo():
        x = v.importar(fantome(NOVA, dict(Name='  Zed\n\u202e\x00<b>' + 'a' * 500, Version=['x'], Author=None)))['skins'][0]
        assert x['nome'].startswith('Zed <b>a') and len(x['nome']) == 120 and x['autor'] == '', x
        ruim = zipado(**{'META/info.json': b'{', **{'RAW/' + k: d for k, d in (NOVA | {PELE: b'z'}).items()}})
        r = v.importar(ruim, 'pasta/bonito.fantome')
        assert r['skins'][0]['nome'] == 'bonito' and 'info.json' in r['avisos'][0], r


def teste_varias_threads():
    with mundo():
        pacotes = [fantome(NOVA | {PELE: b'pele %d' % (i % 3)}) for i in range(12)]
        with ThreadPoolExecutor(6) as ex:
            L = list(ex.map(v.importar, pacotes))
        assert len(v.fichas()) == 3 and all(L[i] == L[i % 3] for i in range(12))

        def le(i):
            f = v.obter(L[i]['skins'][0]['id']).fonte()
            try:
                return f.bytes(PELE)
            finally:
                f.fecha()
        with ThreadPoolExecutor(6) as ex:
            assert list(ex.map(le, range(12))) == [b'pele %d' % (i % 3) for i in range(12)]


def teste_formas_iguais_as_do_visor():
    assert v.FORMAS == visor_catalogo.FORMAS


def teste_pacote_real():
    """O .fantome da raiz sobre o jogo instalado: só leitura."""
    raiz = Path(v.__file__).parents[1]
    achados = sorted(raiz.glob('*.fantome'))
    try:
        v.estudo.wad_catalogo('zed')
    except (SystemExit, KeyError, OSError):
        achados = []
    if not achados or not v.banco.BANCO.is_file():
        return 'sem .fantome na raiz, sem o jogo ou sem a base'
    v.limpar()
    try:
        r = v.importar(achados[0].read_bytes(), achados[0].name)
        assert r['skins'] and all(x['trocados'] for x in r['skins']), r
        for x in r['skins']:
            f = v.obter(x['id']).fonte()
            try:
                ch, n = x['base'].split('/')
                F = v.cor.Ficha(f, ch, int(n))
                a = F.aspecto()
                assert len(fm.ler_skn(f.bytes(a['skn']))['v']) and F.grafo() and f.tem(a['tex']) and f.tex(a['tex']).shape[2] == 4
            finally:
                f.fecha()
    finally:
        v.limpar()


if __name__ == '__main__':
    falhas = 0
    for n, f in list(globals().items()):
        if n.startswith('teste_'):
            try:
                f()
                print('ok      ', n)
            except (Exception, SystemExit) as x:
                falhas += 1
                print('FALHOU  ', n, '|', f'{type(x).__name__}: {x}'[:400])
    raise SystemExit(bool(falhas))
