"""A prévia ao vivo sobre jogo, base e projeto sintéticos numa pasta temporária. Só a última prova usa o jogo e um projeto reais, copiado para o temporário, e é pulada sem eles.

  .venv/bin/python -B -m testes.teste_visor_vivo
"""
import contextlib
import hashlib
import io
import json
import os
import shutil
import sqlite3
import struct
import sys
import tempfile
import time
import types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import forja                                                                    # noqa: E402
from forja import formatos as fm, projeto as pj, visor, visor_pacote as vp, visor_vivo as v      # noqa: E402
from testes.catalogo_sintetico import nomes_da_prova                             # noqa: E402
from testes.teste_visor_pacote import PELE, C, H, _bin, _jogo, _skin, mundo      # noqa: E402

SKN, SKL, ANM, BIN, GRAFO = 'assets/zed/0.skn', 'assets/zed/0.skl', 'assets/zed/run.anm', 'data/characters/zed/skins/skin0.bin', 'data/characters/zed/animations/skin0.bin'
FAISCA = 'assets/characters/zed/skins/base/particles/faisca.tex'
TOML = '''titulo="Zed de prova"
campeao="zed"
wad="Zed"
[modelo.principal]
skn="assets/zed/0.skn"
skl="assets/zed/0.skl"
animacoes="assets/zed"
bin="%s"
[modelo.principal.texturas]
"*"="x.tex"
'''


def tex(cor, lado=4):
    return struct.pack('<4sHH4B', b'TEX\0', lado, lado, 0, 20, 0, 0) + bytes((*cor[::-1], 255)) * lado * lado


class Efeitos(types.ModuleType):
    """O lugar de `visor_efeito`: dois efeitos, e conta quantas vezes desenhou."""

    def __init__(self):
        super().__init__('forja.visor_efeito')
        self.feitos, self.ao_desenhar = [], lambda: None

    def listar(self, proj):
        assert proj.pasta.is_absolute()
        return [dict(id='A/segredo', nome='A', arquivos=['assets/a.tex']), dict(id='B', nome='B', arquivos=[FAISCA])]

    def renderizar(self, proj, id):
        self.feitos.append(id)
        self.ao_desenhar()
        return dict(quadros=['data:image/webp;base64,' + id], fps=20, avisos=['aproximado'])


@contextlib.contextmanager
def projeto(espera=0., nome='prova', base=BIN):
    """-> (grava, efeitos, pasta). O módulo não pode mudar nada na pasta de projetos: só `grava`, que é o dono."""
    with mundo(), nomes_da_prova(), tempfile.TemporaryDirectory() as t:
        skins, E = Path(t) / 'skins', Efeitos()
        pasta, relogio = skins / nome, [time.time() - 1000]

        def grava(rel, d, em='trabalho/pacote'):
            p = pasta / em / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if d is None:
                p.unlink()
            else:
                p.write_bytes(d)
                relogio[0] += 1                                         # hora crescente e sem empate, sem dormir
                os.utime(p, (relogio[0], relogio[0]))
            marca[0] = tira()

        def tira():
            return {str(p): (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).digest()) for p in sorted(skins.rglob('*')) if p.is_file()}

        marca = [{}]
        grava('skin.toml', (TOML % base).encode(), '.')
        for rel in (SKN, SKL, ANM, BIN, GRAFO, PELE):
            grava(rel, _jogo()['zed'][rel], 'original')
        v.limpar()
        try:
            with patch.object(pj, 'SKINS', skins), patch.object(v, 'ESPERA', espera), patch.dict(sys.modules, {'forja.visor_efeito': E}), patch.object(forja, 'visor_efeito', E, create=True):
                yield grava, E, pasta
        finally:
            v.limpar()
        assert tira() == marca[0], 'acompanhar um projeto não pode gravar nele'


def sistema(h, nome, *desligados):
    """Um efeito com um emissor para cada `desligados`."""
    return fm.Entrada(h, H('VfxSystemDefinitionData'), [C(H('particleName'), 16, nome), C(H('complexEmitterDefinitionData'), 128, [C(0, 130, [C(H('disabled'), 1, x)], H('VfxEmitterDefinitionData')) for x in desligados], item=130)])


def recusa(trecho, f, *a):
    try:
        f(*a)
    except ValueError as e:
        assert trecho in str(e), (trecho, str(e))
    else:
        raise AssertionError(f'devia recusar: {trecho}')


def pronto(nome='prova'):
    r = v.estado(nome)
    assert r['estado'] == 'pronto', r
    return r


def le(ident, rel):
    f = vp.obter(ident).fonte()
    try:
        return f.bytes(rel)
    finally:
        f.fecha()


# ------------------------------------------------------------------
def teste_lista_de_projetos():
    with projeto() as (grava, _, pasta):
        assert v.projetos() == dict(projetos=[dict(nome='prova', titulo='Zed de prova')], aviso='')
        outro = pasta.parent / 'novo'
        outro.mkdir()
        (outro / 'skin.toml').write_text('isto não é toml')
        (pasta.parent / 'sem_toml').mkdir()
        (pasta.parent / 'atalho').symlink_to(pasta)
        assert [x['nome'] for x in v.projetos()['projetos']] == ['novo', 'prova'], 'o mexido por último primeiro, e o de skin.toml ruim continua na lista'
        assert v.estado('novo')['estado'] == 'erro' and 'skin.toml' in v.estado('novo')['aviso']
        for ruim in (None, '', '..', 'sem_toml', 'atalho', '../prova', str(pasta), 'prova/', '.'):
            recusa('projeto desconhecido', v.estado, ruim)
        shutil.rmtree(outro)
        (pasta.parent / 'atalho').unlink()
        with patch.object(pj, 'SKINS', pasta / 'nao_ha'):
            r = v.projetos()
            assert r['projetos'] == [] and './f iniciar' in r['aviso']


def teste_contrato_do_estado():
    with projeto() as (grava, _, _p):
        r = pronto()
        assert set(r) == {'nome', 'titulo', 'revisao', 'estado', 'aviso', 'skin', 'modelos', 'varredura', 'alterado', 'clipe', 'texturas', 'efeitos', 'mudancas', 'mudancas_total', 'pendentes', 'editando', 'inicial'}
        assert r['varredura'] is None and [(m['modelo'], m['skin']) for m in r['modelos']] == [('principal', r['skin'])] and r['modelos'][0]['arquivos'] == {}, r['modelos']
        assert r['alterado'] is r['clipe'] is None and r['texturas'] == [] and 'nada construído' in r['aviso'] and r['skin']['id'] == f"mod-vivo{r['revisao']}-zed/0" and r['skin']['base'] == 'zed/0'
        grava(PELE, tex((255, 0, 0)))
        n = pronto()
        assert n['revisao'] != r['revisao'] and n['skin']['id'] != r['skin']['id'] and n['alterado'] == 'textura' and n['aviso'] == ''
        assert le(n['skin']['id'], PELE) == tex((255, 0, 0)) and le(r['skin']['id'], PELE) == b'pele do jogo', 'a revisão antiga continua como era'
        assert vp.fichas() == [] and visor._ficha(n['skin']['id']) == n['skin'], 'o visor a acha, e ela não entra nas fichas dos pacotes'
        assert v.estado('prova') == n
        assert not any('/' in str(x) for y in n['texturas'] + n['efeitos'] for x in y.values()), 'nenhum caminho sai para a página'


SOMBRA = """[modelo.sombra]
skn="assets/ahri/0.skn"
skl="assets/ahri/0.skl"
animacoes="assets/ahri"
bin="data/characters/%s/skins/skin0.bin"
"""


@contextlib.contextmanager
def ahri_como_sombra():
    """A base diz que ela não é campeã, como diz da sombra do Zed."""
    with tempfile.TemporaryDirectory() as t:
        novo = Path(t) / 'lol.sqlite'
        shutil.copy(vp.banco.BANCO, novo)
        with contextlib.closing(sqlite3.connect(novo)) as db, db:
            db.execute("update campeoes set papel='outro' where ch='ahri'")
        with patch.object(vp.banco, 'BANCO', novo):
            yield


def teste_sombra_e_a_mesma_revisao():
    """O jogo carrega a sombra com o corpo, e a varredura acha defeito nela: ela abre no visor como outra skin da mesma revisão."""
    with projeto() as (grava, _, pasta), ahri_como_sombra():
        toml = (pasta / 'skin.toml').read_text()
        grava('skin.toml', (toml + SOMBRA % 'ahri').encode(), '.')
        r = pronto()
        corpo, sombra = r['modelos']
        assert corpo['skin'] == r['skin'] and (sombra['modelo'], sombra['skin']['id'], sombra['skin']['base'], sombra['skin']['nome']) == ('sombra', f"mod-vivo{r['revisao']}-ahri/0", 'ahri/0', 'Zed de prova, sombra'), r['modelos']
        assert visor._ficha(sombra['skin']['id']) == sombra['skin'] and le(sombra['skin']['id'], 'assets/ahri/0.skn') == _jogo()['ahri']['assets/ahri/0.skn'], 'as rotas de sempre a acham'
        assert visor.vivo('projeto=prova')['modelos'] == r['modelos']
        antiga = sombra['skin']['id']
        for k in range(v.REVISOES + 1):
            grava(PELE, tex((k, 0, 0)))
            pronto()
        assert vp.obter(antiga) is None, 'revisão velha leva a sombra junto'
        grava('skin.toml', (toml + SOMBRA % 'ninguem').encode(), '.')
        s = pronto()
        assert [m['modelo'] for m in s['modelos']] == ['principal'] and 'sombra: ninguem/0' in s['aviso'], 'a sombra que não abre é dita, e o corpo continua'


def teste_varredura_chega_com_o_clipe_do_visor():
    """O laudo da construção fala em nome de arquivo; a página, em clipe do grafo. Laudo pela metade não apaga o anterior, e pacote mais novo que ele é dito."""
    x = lambda **k: dict(chave='c', diz='mão dentro da coxa', valor=4.25, un='cm', quadro=7, original=0, riot=1.5, defeito=True, excesso=3, clipe='attack1', clipes=['attack1', 'idle1'], aceito=None, mudou='novo') | k
    nomes = dict(principal=dict(attack1=['4209f695', 'Attack_Spell4'], run=['RAW_Run', 'Run']), sombra=dict(a40d16b62c2484b8=['98ffa803']))
    a = v._achado(x(vista='lado'), nomes)
    assert (a['modelo'], a['clipe'], a['acao'], a['arquivo'], a['quadro'], a['vista'], a['mais'], a['motivo']) == ('principal', '4209f695', 'ataque', 'attack1', 7, 'foto-lado', ['idle1'], None), a
    assert v._achado(x(clipe='run', vista='direita'), nomes)['clipe'] == 'Run' and v._achado(x(clipe='run', vista='direita'), nomes)['vista'] == 'direita', 'entre vários clipes do mesmo arquivo, o de mesmo nome'
    b = v._achado(x(clipe='sombra:a40d16b62c2484b8', aceito='é assim', original=None, riot=None), nomes)
    assert (b['modelo'], b['clipe'], b['motivo'], b['original'], b['vista']) == ('sombra', '98ffa803', 'é assim', None, None), b
    assert v._achado(x(clipe='sumiu'), nomes)['clipe'] is None, 'arquivo que nenhum clipe toca fica na lista, sem para onde ir'
    laudo = lambda *L: json.dumps(dict(achados=list(L), lacunas=['dance: não lida'])).encode()
    with projeto() as (grava, _, _p):
        grava(PELE, tex((1, 0, 0)))
        grava('varredura.json', laudo(x()), 'trabalho')
        r = pronto()['varredura']
        assert r['velha'] is False and r['lacunas'] == ['dance: não lida'] and [y['arquivo'] for y in r['achados']] == ['attack1'] and visor.vivo('projeto=prova')['varredura'] == r, r
        grava('varredura.json', b'{"achados": [', 'trabalho')
        assert pronto()['varredura'] == r, 'meio gravada: fica a anterior'
        grava(PELE, tex((2, 0, 0)))
        assert pronto()['varredura']['velha'] is True
        grava('varredura.json', laudo(), 'trabalho')
        assert pronto()['varredura'] == dict(r, velha=False, achados=[], quando=pronto()['varredura']['quando'])


def teste_copia_de_ensaio_nao_e_codigo():
    """`controle/` guarda cópias inteiras do pacote: ler centenas de MB a cada abertura era metade da espera."""
    with projeto() as (grava, _, _p):
        grava('01_malha.py', b'a', '.')
        pronto()
        lidos, digest = [], v.vm.digest
        with patch.object(v.vm, 'digest', lambda d: lidos.append(d) or digest(d)):
            v.limpar()
            grava('copia/pacote/enorme.bin', b'copia', 'controle')
            pronto()
            assert b'a' in lidos and b'copia' not in lidos
        grava('01_malha.py', b'b', '.')
        assert [m['nome'] for m in pronto()['mudancas'] if m['tipo'] == 'fonte'] == ['01_malha.py']


def teste_desfazer_volta_a_revisao():
    with projeto() as (grava, _, _p):
        grava(PELE, tex((255, 0, 0)))
        a = pronto()
        grava(PELE, tex((0, 255, 0)))
        b = pronto()
        grava(PELE, tex((255, 0, 0)))
        c = pronto()
        assert a['revisao'] == c['revisao'] != b['revisao'] and c['skin'] == a['skin'] and vp.obter(b['skin']['id'])
        grava(PELE, tex((255, 0, 0)))                                   # regravado igual: nada novo a mostrar
        assert pronto()['revisao'] == a['revisao']
        grava(PELE, None)
        assert pronto()['alterado'] == 'textura' and pronto()['texturas'] == []


def teste_o_que_mudou_e_o_clipe():
    with projeto() as (grava, _, _p):
        pronto()
        j = _jogo()
        grava(ANM, _anm(24))
        r = pronto()
        assert (r['alterado'], r['clipe']) == ('animacao', 'Run'), r
        grava('assets/zed/solta.anm', _anm(20))
        r = pronto()
        assert (r['alterado'], r['clipe']) == ('animacao', None) and 'nenhum clipe' in r['aviso'], r
        grava(SKN, j['zed'][SKN] + b'\0\0')
        r = pronto()
        assert (r['alterado'], r['clipe']) == ('modelo', None) and 'nenhum clipe' not in r['aviso'], r
        grava(BIN, _skin('zed', 0, PELE, 1.3))
        assert pronto()['alterado'] == 'modelo'
        sistema = fm.Entrada(77, H('VfxSystemDefinitionData'), [C(H('particleName'), 16, 'x')])
        b = fm.Bin(_skin('zed', 0, PELE, 1.3))
        grava(BIN, _bin([*b.entradas, sistema], b.links))
        assert pronto()['alterado'] == 'efeito', 'no BIN da skin decide a parte que mudou'
        grava(FAISCA, tex((9, 9, 9)))
        assert pronto()['alterado'] == 'efeito'
        grava(PELE, tex((1, 2, 3)))
        r = pronto()
        assert r['alterado'] == 'textura' and [x['nome'] for x in r['texturas']] == ['pele.tex', 'faisca.tex'], 'a última primeiro'


def _anm(n):
    """O clipe do jogo com `n` quadros."""
    with tempfile.TemporaryDirectory() as t:
        skl = fm.ler_skl(_jogo()['zed'][SKL])
        T, R, S, fps, _ = fm.ler_anm(_jogo()['zed'][ANM], skl)
        fm.gravar_anm(Path(t) / 'x.anm', T[:n], R[:n], S[:n], skl, fps)
        return (Path(t) / 'x.anm').read_bytes()


def teste_escrita_parcial_preserva_a_anterior():
    with projeto() as (grava, _, _p):
        grava(PELE, tex((255, 0, 0)))
        bom = pronto()
        inteiros = {PELE: tex((0, 0, 255), 64), SKN: _jogo()['zed'][SKN], SKL: _jogo()['zed'][SKL], ANM: _anm(24), BIN: _skin('zed', 0, PELE, 1.4)}
        for rel, d in inteiros.items():
            antes = (_p / 'trabalho/pacote' / rel).read_bytes() if (_p / 'trabalho/pacote' / rel).exists() else None
            grava(rel, d[:len(d) // 2])
            r = v.estado('prova')
            assert r['estado'] == 'erro' and Path(rel).name in r['aviso'] and {k: r[k] for k in ('revisao', 'skin', 'texturas', 'efeitos', 'alterado')} == {k: bom[k] for k in ('revisao', 'skin', 'texturas', 'efeitos', 'alterado')}, (rel, r)
            assert le(r['skin']['id'], PELE) == tex((255, 0, 0)) and v.textura('prova', r['revisao'], r['texturas'][0]['id'])
            grava(rel, antes)
            assert pronto()['revisao'] == bom['revisao']
        grava(PELE, inteiros[PELE])
        assert pronto()['revisao'] != bom['revisao']


def teste_malha_e_esqueleto_de_momentos_diferentes():
    with projeto() as (grava, _, _p):
        bom = pronto()
        d = bytearray(_jogo()['zed'][SKN])
        s = fm.ler_skn(bytes(d))
        i = bytes(d).index(s['v'][0].tobytes())
        d[i + 12] = 200                                                 # influência que o esqueleto não tem
        assert s['v'][0]['w'][0] > 0
        grava(SKN, bytes(d))
        r = v.estado('prova')
        assert r['estado'] == 'erro' and 'influência 200' in r['aviso'] and r['revisao'] == bom['revisao'], r


def teste_espera_a_gravacao_acabar():
    agora = 0.
    relogio = types.SimpleNamespace(time=time.time, monotonic=lambda: agora)
    with projeto(espera=.25) as (grava, _, _p), patch.object(v, 'time', relogio):
        a = pronto()                                                    # aberto pela primeira vez e parado há tempo: não espera
        grava(PELE, tex((255, 0, 0)))
        r = v.estado('prova')
        assert r['estado'] == 'gravando' and r['revisao'] == a['revisao'] and r['skin'] == a['skin']
        agora = .125
        grava(PELE, tex((0, 255, 0)))
        assert v.estado('prova')['estado'] == 'gravando'
        agora = .25                                                     # só a primeira gravação teria assentado
        r = v.estado('prova')
        assert r['estado'] == 'gravando' and r['revisao'] == a['revisao'], 'cada gravação recomeça a espera'
        agora = .375                                                    # agora a segunda também completou a espera
        assert le(pronto()['skin']['id'], PELE) == tex((0, 255, 0))


def teste_mudanca_durante_a_leitura_nao_vira_revisao():
    with projeto() as (grava, _, _p):
        a, conferir = pronto(), v._conferir_modelo
        grava(PELE, tex((255, 0, 0)))

        def no_meio(*x):
            conferir(*x)
            grava(PELE, tex((0, 255, 0)))
        with patch.object(v, '_conferir_modelo', no_meio):
            r = v.estado('prova')
        assert r['estado'] == 'gravando' and r['revisao'] == a['revisao'], r
        assert le(pronto()['skin']['id'], PELE) == tex((0, 255, 0))


def teste_textura_e_png_da_revisao_pedida():
    with projeto() as (grava, _, _p):
        grava(PELE, tex((255, 0, 0)))
        a = pronto()
        grava(PELE, tex((0, 0, 255)))
        b, ident = pronto(), a['texturas'][0]['id']
        assert b['texturas'][0]['id'] == ident, 'o id é o mesmo de revisão em revisão'
        for r, cor in ((a, (255, 0, 0)), (b, (0, 0, 255)), (a, (255, 0, 0))):
            d = v.textura('prova', r['revisao'], ident)
            im = Image.open(io.BytesIO(d))
            assert d[:4] == b'\x89PNG' and im.size == (4, 4) and im.convert('RGB').getpixel((0, 0)) == cor
        for ruim in (PELE, 'pele.tex', '../x', None, '', b['efeitos'][0]['id']):
            recusa('id desconhecido', v.textura, 'prova', b['revisao'], ruim)
        for ruim in ('', None, 'x', '../..'):
            recusa('não está mais na memória', v.textura, 'prova', ruim, ident)
        recusa('não está mais na memória', v.textura, 'outro', b['revisao'], ident)


def teste_efeito_da_revisao_e_cache():
    with projeto() as (grava, E, _p):
        a = pronto()
        assert [x['nome'] for x in a['efeitos']] == ['A', 'B'] and 'segredo' not in str(a['efeitos'])
        grava(FAISCA, tex((9, 9, 9)))
        b = pronto()
        assert [x['nome'] for x in b['efeitos']] == ['B', 'A'], 'o que usa o arquivo mexido vem primeiro'
        x = b['efeitos'][0]['id']
        r = v.efeito('prova', b['revisao'], x)
        assert r == dict(quadros=['data:image/webp;base64,B'], fps=20., avisos=['aproximado']) and E.feitos == ['B']
        r['quadros'].clear()
        assert v.efeito('prova', b['revisao'], x)['quadros'] and E.feitos == ['B'], 'pedido de novo sai da memória, e quem recebe não o altera'
        grava(FAISCA, tex((8, 8, 8)))
        c = pronto()
        assert v.efeito('prova', b['revisao'], x)['quadros'], 'o já desenhado continua valendo para a revisão dele'
        assert E.feitos == ['B'] and v.efeito('prova', c['revisao'], x) and E.feitos == ['B', 'B'], 'revisão nova desenha de novo'
        E.ao_desenhar = lambda: grava(FAISCA, tex((7, 7, 7)))
        assert v.efeito('prova', c['revisao'], c['efeitos'][1]['id'])['quadros'], 'gravar durante o desenho não o atrapalha: ele lê a cópia da revisão'
        E.ao_desenhar = lambda: None
        recusa('id desconhecido', v.efeito, 'prova', c['revisao'], 'B')


def teste_desfazer_efeito_mostra_o_restaurado():
    """`visor_efeito` põe o BIN só em `arquivos` de quem difere do original nele; as texturas usadas, sempre."""
    mexidos, criados = set(), set()

    def listar(proj):
        return [dict(id=n, nome=n, arquivos=[BIN] * (n in mexidos) + usa) for n, usa in (('A', []), ('B', []), ('C', [FAISCA]), ('D', [FAISCA]), *((n, []) for n in sorted(criados)))]

    def bin_(n):
        b = fm.Bin(_skin('zed', 0, PELE))
        return _bin([*b.entradas, fm.Entrada(77, H('VfxSystemDefinitionData'), [C(H('particleName'), 16, f'x{n}')])], b.links)

    def vai(rel, d, *quem, novos=()):
        mexidos.clear(), mexidos.update(quem), criados.clear(), criados.update(novos)
        grava(rel, d)
        r = pronto()
        return r['alterado'], r['efeitos'][0]['nome']
    with projeto() as (grava, E, _p):
        E.listar = listar
        pronto()
        assert vai(BIN, bin_(1), 'B') == ('efeito', 'B')
        assert vai(BIN, None) == ('efeito', 'B'), 'desfeito, continua no mesmo efeito, agora o original'
        grava('skin.toml', (TOML % BIN).encode() + b'#', '.')
        assert (pronto()['alterado'], pronto()['efeitos'][0]['nome']) == ('efeito', 'B'), 'gravação que não muda nada não perde o vínculo'
        assert vai(BIN, bin_(2), 'B') == ('efeito', 'B') and vai(BIN, _jogo()['zed'][BIN]) == ('efeito', 'B'), 'regravado igual ao original também é desfazer'
        assert vai(FAISCA, tex((9, 9, 9))) == ('efeito', 'C') and vai(FAISCA, None) == ('efeito', 'C')
        assert vai(BIN, bin_(3), 'A', 'D') == ('efeito', 'A') and vai(BIN, bin_(4), 'A') == ('efeito', 'D'), 'desfeito só um dos dois do mesmo BIN'
        assert vai(BIN, bin_(5), 'A', 'B') == ('efeito', 'A') and vai(BIN, bin_(6), 'B', 'C') == ('efeito', 'B'), 'na gravação que desfaz um e mexe em outro, vale o mexido'
        vai(BIN, None)
        assert vai(BIN, bin_(7), 'Z', novos='Z') == ('efeito', 'Z')
        assert vai(BIN, None)[0] == 'modelo', 'o efeito criado não existe mais e nada resta alterado'
        assert vai(FAISCA, tex((8, 8, 8))) == ('efeito', 'C') and vai(BIN, bin_(8), 'Z', novos='Z') == ('efeito', 'Z')
        assert vai(BIN, None) == ('efeito', 'C'), 'sem o criado, resta um efeito alterado de verdade'
        assert vai(PELE, tex((1, 2, 3))) == ('textura', 'C') and vai(PELE, None)[0] == 'textura', 'desfazer textura continua como era'


def resumo(r, vez=None):
    """[(tipo, nome, acao, vista, clipe)] da última gravação."""
    vez = vez or max((x['vez'] for x in r['mudancas']), default=0)
    return [(x['tipo'], x['nome'], x['acao'], x['vista'], x['clipe']) for x in r['mudancas'] if x['vez'] == vez]


def teste_mudancas_juntas_aparecem_todas():
    with projeto() as (grava, _, _p):
        assert pronto()['mudancas'] == [] and pronto()['mudancas_total'] == 0 and pronto()['pendentes'] is None
        grava('assets/sfx/so.wpk', b'som')
        assert 'nada construído' not in pronto()['aviso'], 'só som também é construção'
        for rel, d in ((SKN, _jogo()['zed'][SKN] + b'\0\0'), (ANM, _anm(24)), ('assets/zed/solta.anm', _anm(20)), ('assets/zed/sombra.skn', _jogo()['zed'][SKN]), (FAISCA, tex((9, 9, 9))), ('assets/sfx/zed.bnk', b'som'), ('notas.xyz', b'?'), (PELE, tex((1, 2, 3)))):
            grava(rel, d)
        r = pronto()
        assert resumo(r) == [('textura', 'pele.tex', 'alterado', 'textura', None), ('efeito', 'faisca.tex', 'criado', 'efeito', None), ('modelo', 'sombra.skn', 'criado', None, None), ('animacao', 'solta.anm', 'criado', None, None),
                             ('animacao', 'run.anm', 'alterado', 'modelo', 'Run'), ('modelo', '0.skn', 'alterado', 'modelo', None), ('outro', 'notas.xyz', 'criado', None, None), ('som', 'zed.bnk', 'criado', None, None)], resumo(r)
        assert r['mudancas_total'] == 8 and all(bool(x['aviso']) == (x['vista'] is None) and x['revisao'] == r['revisao'] for x in r['mudancas'][:8]), 'o que não dá para ver diz por quê'
        alvo = {x['nome']: x['alvo'] for x in r['mudancas']}
        assert alvo['pele.tex'] == r['texturas'][0]['id'] and alvo['faisca.tex'] == r['efeitos'][0]['id'] and not any('/' in x['nome'] for x in r['mudancas'])
        assert pronto() == r, 'consultar de novo não inventa mudança'
        grava('assets/sfx/zed.bnk', b'outro som')
        n = pronto()
        assert (n['revisao'], n['alterado']) == (r['revisao'], r['alterado']) and resumo(n) == [('som', 'zed.bnk', 'alterado', None, None)] and n['mudancas'][1:] == r['mudancas'] and len(n['mudancas']) == 10, 'som não recarrega o modelo nem apaga as anteriores'
        grava(PELE, None)
        r = pronto()
        assert resumo(r) == [('textura', 'pele.tex', 'restaurado', 'modelo', None)]
        velha = next(x for x in r['mudancas'][1:] if x['nome'] == 'pele.tex')
        assert velha['vista'] is velha['alvo'] is None and 'desfez' in velha['aviso'], 'alvo que não existe mais não é oferecido'
        grava('notas.xyz', None)
        assert resumo(pronto()) == [('outro', 'notas.xyz', 'removido', None, None)]


def teste_um_bin_diz_cada_parte():
    clipe = lambda arq: C(0, 130, [C(H('mAnimationResourceData'), 131, [C(H('mAnimationFilePath'), 16, arq)], H('AnimationResourceData'))], H('AtomicClipData'))
    grafo = lambda h, clipes, *mais: fm.Entrada(h, H('animationGraphData'), [C(H('mClipDataMap'), 134, [(H(n), clipe(a)) for n, a in clipes.items()], chave=17, item=130), *mais])
    run = 'assets/zed/run.anm'
    with projeto() as (grava, E, _p):
        pronto()
        b = fm.Bin(_skin('zed', 0, PELE, 1.3))
        grava(BIN, _bin([*b.entradas, sistema(70, 'B', False), sistema(71, 'Mudo', True), fm.Entrada(72, 0x1234, [C(1, 16, 'x')])], b.links))
        r = pronto()
        assert r['alterado'] == 'efeito' and r['mudancas'][0]['tipo'] == 'efeito', 'o que decide `alterado` vem na frente'
        assert sorted(resumo(r), key=str) == [('dados', '00001234 (skin0.bin)', 'criado', None, None), ('efeito', 'B', 'criado', 'efeito', None), ('efeito', 'Mudo', 'criado', None, None), ('modelo', 'Dados da skin (skin0.bin)', 'alterado', 'modelo', None)], resumo(r)
        grava(GRAFO, _bin([grafo(2, dict(Run=run, Idle1=run))]))
        assert resumo(pronto()) == [('animacao', 'Idle1', 'criado', 'modelo', 'Idle1')], resumo(pronto())
        grava(GRAFO, _bin([grafo(2, dict(Idle1=run), C(5, 10, 1.))]))
        assert resumo(pronto()) == [('animacao', 'Run', 'removido', None, None)]
        grava(GRAFO, _bin([grafo(2, dict(Idle1=run), C(5, 10, 2.)), grafo(9, dict(Run=run))]))
        assert sorted(resumo(pronto())) == [('animacao', 'Grafo de animação (skin0.bin)', 'alterado', None, None), ('animacao', 'Run', 'criado', None, None)], 'troca entre clipes e grafo que a skin não usa'
        grava(GRAFO, _bin([grafo(2, dict(Idle1=run), C(5, 10, 2.)), grafo(9, dict(Run=run)), fm.Entrada(8, H('StaticMaterialDef'), [C(1, 16, 'x')])]))
        assert resumo(pronto()) == [('modelo', 'Material (skin0.bin)', 'criado', 'modelo', None)], 'material de BIN ligado aparece no modelo'
        grava('data/characters/zed/skins/skin1.bin', _skin('zed', 1, PELE, 2.))
        r = pronto()
        assert resumo(r) == [('modelo', 'Dados da skin (skin1.bin)', 'alterado', None, None)] and 'outra skin' in r['mudancas'][0]['aviso']


def teste_efeito_sem_emissor_ligado_nao_e_oferecido():
    """Caso real: Annie_Base_Q_tar vinha com vista de efeito e abrir dava 422."""
    def bin_(*sistemas):
        b = fm.Bin(_skin('zed', 0, PELE))
        return _bin([*b.entradas, *sistemas], b.links)
    with projeto() as (grava, E, _p):
        mexidos = {'B'}
        E.listar = lambda proj: [dict(id=n, nome=n, arquivos=[BIN] * (n in mexidos)) for n in ('A', 'B')]
        grava(BIN, bin_(sistema(5, 'B', True, False)))
        r = pronto()
        assert r['alterado'] == 'efeito' and r['efeitos'][0]['nome'] == 'B' and resumo(r) == [('efeito', 'B', 'criado', 'efeito', None)], 'um emissor ligado basta'
        for nenhum in ((True, True), ()):
            grava(BIN, bin_(sistema(5, 'B', *nenhum)))
            r = pronto()
            assert resumo(r) == [('efeito', 'B', 'alterado', None, None)] and 'desligados' in r['mudancas'][0]['aviso'] and r['mudancas'][0]['alvo'] is None, r['mudancas'][0]
            assert r['alterado'] == 'modelo' and [x['nome'] for x in r['efeitos']] == ['A'], 'o automático não abre um efeito vazio nem um alheio'
        mexidos.clear()
        grava(BIN, None)
        r = pronto()
        assert r['alterado'] == 'efeito' and r['efeitos'][0]['nome'] == 'B', 'desfeito, volta a ter imagem e continua sendo ele'
        grava('assets/zed/particles/solta.tex', tex((1, 1, 1)))
        r = pronto()
        assert r['alterado'] == 'textura' and resumo(r) == [('textura', 'solta.tex', 'criado', 'textura', None)], 'partícula que nenhum efeito usa se vê como textura'


def teste_arquivo_da_sombra_com_o_mesmo_nome():
    """Caso real: Zed e a sombra têm cada um o seu zed_skin13_run.anm, gravados na mesma construção."""
    sombra, malha = 'assets/characters/zedshadow/run.anm', 'assets/characters/zedshadow/0.skn'
    with projeto() as (grava, _, _p):
        pronto()
        grava(ANM, _anm(24))
        grava(sombra, _anm(24))
        grava(malha, _jogo()['zed'][SKN])
        r = pronto()
        assert (r['alterado'], r['clipe'], r['aviso']) == ('animacao', 'Run', ''), 'a sombra gravada depois não tira o foco do que se vê'
        assert resumo(r) == [('animacao', 'run.anm', 'alterado', 'modelo', 'Run'), ('modelo', '0.skn', 'criado', None, None), ('animacao', 'run.anm', 'criado', None, None)], resumo(r)
        assert all('é de zedshadow' in x['aviso'] for x in r['mudancas'][1:]), 'e continua na lista, dita de quem é'
        grava(sombra, _anm(20))
        r = pronto()
        assert (r['alterado'], r['clipe']) == ('animacao', None) and r['aviso'] == 'zedshadow: run.anm mudou, mas nenhum clipe do grafo desta skin o toca' and resumo(r) == [('animacao', 'run.anm', 'alterado', None, None)]
        clipe = C(0, 130, [C(H('mAnimationResourceData'), 131, [C(H('mAnimationFilePath'), 16, 'ASSETS/Zed/Run.anm')], H('AnimationResourceData'))], H('AtomicClipData'))
        so = C(0, 130, [C(H('mTrueConditionClipName'), 17, H('Run_Base'))], H('ConditionBoolClipData'))
        grava(GRAFO, _bin([fm.Entrada(2, H('animationGraphData'), [C(H('mClipDataMap'), 134, [(H('Run'), so), (H('Run_Base'), clipe)], chave=17, item=130)])]))
        pronto()
        with patch.object(v.cor.Ficha, 'aspecto', lambda F, _de=v.cor.Ficha.aspecto: _de(F) | dict(skn=fm.hash_caminho(SKN))):
            F = vp.obter(pronto()['skin']['id']).fonte()
            try:
                assert v.vm._corpo(v.cor.Ficha(F, 'zed', 0)) == {fm.hash_caminho(SKN), fm.hash_caminho(SKL)}, 'malha citada por hash'
            finally:
                F.fecha()
        grava(ANM, _anm(22))
        assert pronto()['clipe'] == 'Run_Base', 'caixa do caminho e clipe que só escolhe outro não atrapalham'


def teste_textura_do_corpo_que_efeitos_tambem_usam():
    """Caso real: três efeitos do Zed 13 usam a textura do corpo, e editá-la abria um deles."""
    with projeto() as (grava, E, _p):
        usa = dict(A=[], B=[PELE], C=[PELE, FAISCA])
        E.listar = lambda proj: [dict(id=n, nome=n, arquivos=a) for n, a in usa.items()]
        pronto()
        grava(PELE, tex((1, 2, 3)))
        r = pronto()
        assert r['alterado'] == 'textura' and r['texturas'][0]['nome'] == 'pele.tex'
        assert resumo(r) == [('textura', 'pele.tex', 'alterado', 'textura', None), ('efeito', 'B', 'alterado', 'efeito', None), ('efeito', 'C', 'alterado', 'efeito', None)], resumo(r)
        ids = {x['nome']: x['id'] for x in r['texturas'] + r['efeitos']}
        assert all(x['alvo'] == ids[x['nome']] and x['aviso'] == '' for x in r['mudancas']) and v.efeito('prova', r['revisao'], ids['C'])['quadros'], 'cada vínculo abre o efeito dele'
        grava(FAISCA, tex((9, 9, 9)))
        r = pronto()
        assert r['alterado'] == 'efeito' and r['efeitos'][0]['nome'] == 'C' and resumo(r) == [('efeito', 'faisca.tex', 'criado', 'efeito', None)], 'a que só o efeito usa continua abrindo nele'
        grava(PELE, None)
        r = pronto()
        assert r['alterado'] == 'textura' and resumo(r) == [('textura', 'pele.tex', 'restaurado', 'modelo', None), ('efeito', 'C', 'restaurado', 'efeito', None), ('efeito', 'B', 'restaurado', 'efeito', None)], 'C ainda tem a faísca mexida, então vem antes'
        por_hash = lambda F, _de=v.cor.Ficha.aspecto: _de(F) | dict(tex=None, ov={'corpo': (fm.hash_caminho(PELE), None)})
        with patch.object(v.cor.Ficha, 'aspecto', por_hash):
            grava(PELE, tex((3, 2, 1)))
            assert pronto()['alterado'] == 'textura', 'textura de uma parte da malha, citada por hash'


def teste_gravacao_grande_nao_perde_nada():
    with projeto() as (grava, _, _p):
        pronto()
        for i in range(v.MOSTRA + 5):
            grava(f'assets/zed/t{i:03}.tex', tex((i, 0, 0)))
        r = pronto()
        assert len(r['mudancas']) == v.MOSTRA and r['mudancas_total'] == v.MOSTRA + 5
        vez = r['mudancas'][0]['vez']
        m = v.mudancas('prova', str(vez))
        assert m['total'] == len(m['mudancas']) == v.MOSTRA + 5 and m['mudancas'][:v.MOSTRA] == r['mudancas'] and len({x['nome'] for x in m['mudancas']}) == v.MOSTRA + 5
        with patch.object(v, 'GUARDA', 3):
            for i in range(5):
                grava(PELE, tex((0, i, 9)))
                r = pronto()
            assert len(r['mudancas']) == 3
            for i in range(5):
                grava(f'assets/zed/t{i:03}.tex', tex((i, 7, 7)))
            assert pronto()['mudancas_total'] == 5, 'a última gravação fica inteira, mesmo acima do que se guarda'
        for ruim in ('0', '', None, '999', vez):
            recusa('não está mais na memória', v.mudancas, 'prova', ruim)
        recusa('não está mais na memória', v.mudancas, 'outro', '1')


def teste_codigo_e_etapa_sem_resultado():
    import json
    vezes = iter(range(1, 99))

    def carimba(grava, *etapas):
        """O que `./f construir` deixa ao fim de cada etapa inteira."""
        d.update({e: dict(marca='m', vez=next(vezes)) for e in etapas})
        grava('construido.json', json.dumps(dict(etapas=d)).encode(), 'trabalho')
    with projeto() as (grava, _, pasta):
        d = {}
        grava('skin.toml', ('etapas = ["01.py", "02.py"]\n' + TOML % BIN).encode(), '.')
        grava('01.py', b'raise SystemExit("nunca roda aqui")', '.')
        grava('comum.py', b'a = 1', '.')
        assert pronto()['mudancas'] == [], 'nada construído: o aviso de sempre já diz'
        carimba(grava, '01.py')
        r = pronto()
        assert resumo(r) == [('etapa', '01.py', 'construida', None, None)] and 'não mudou nenhum arquivo' in r['mudancas'][0]['aviso']
        grava('01.py', b'raise SystemExit("ainda nao")', '.')
        r = pronto()
        assert resumo(r) == [('fonte', '01.py', 'alterado', None, None)] and r['mudancas'][0]['aviso'].endswith('./f construir prova --desde 01.py') and 'nada construído' in r['aviso']
        grava('comum.py', b'a = 1', '.')
        assert pronto()['mudancas'] == r['mudancas'], 'regravado igual não é edição'
        grava(PELE, b'TEX\0')                                           # nem pacote quebrado esconde edição de código
        grava('comum.py', b'a = 2', '.')
        r = v.estado('prova')
        assert r['estado'] == 'erro' and resumo(r) == [('fonte', 'comum.py', 'alterado', None, None)] and r['pendentes'] == dict(total=1, nomes=['pele.tex'])
        grava(PELE, tex((1, 1, 1)))
        pronto()
        carimba(grava, '01.py')
        r = pronto()
        assert resumo(r)[0][0] == 'textura' and 'já foi construído' in next(x for x in r['mudancas'] if x['nome'] == 'comum.py')['aviso'], 'etapa com resultado aparece pelos arquivos dela'
        d.pop('01.py')
        carimba(grava)
        r = pronto()
        assert resumo(r) == [('etapa', '01.py', 'alterado', None, None)] and 'ainda não terminou' in r['mudancas'][0]['aviso']
        grava(PELE, tex((2, 2, 2)))
        pronto()
        carimba(grava, '01.py')
        assert resumo(pronto())[0][0] == 'textura', 'o que ela gravou antes de carimbar conta como resultado'
        d.pop('01.py')
        carimba(grava)
        grava(PELE, tex((3, 3, 3)))
        pronto()                                                        # uma consulta só vê a etapa começada e o que ela já gravou
        carimba(grava, '01.py')
        assert not any(x['acao'] == 'construida' and x['vez'] > 1 for x in pronto()['mudancas']), 'etapa com resultado não pode ser dita sem efeito'
        carimba(grava)                                                   # rascunho: o arquivo é regravado sem carimbo novo
        assert resumo(pronto()) == [('etapa', 'Construção', 'alterado', None, None)]
        grava('construido.json', b'{"eta', 'trabalho')
        assert pronto()['mudancas'][0]['nome'] == 'Construção'
        grava('01.py', None, '.')
        assert resumo(pronto()) == [('fonte', '01.py', 'removido', None, None)]
    with projeto() as (grava, _, pasta):
        d = {}
        carimba(grava, '01.py')
        grava('comum.py', b'a = 3', '.')
        assert resumo(pronto()) == [('fonte', 'comum.py', 'alterado', None, None)], 'ao abrir, o editado depois da última construção já aparece'


def teste_pendentes_durante_a_gravacao():
    with projeto(espera=.2) as (grava, _, _p):
        pronto()
        grava(PELE, tex((1, 0, 0)))
        grava('assets/sfx/zed.bnk', b'som')
        r = v.estado('prova')
        assert r['estado'] == 'gravando' and r['pendentes'] == dict(total=2, nomes=['zed.bnk', 'pele.tex']) and r['mudancas'] == []
        time.sleep(.25)
        r = pronto()
        assert r['pendentes'] is None and r['mudancas_total'] == 2


def teste_rota_leva_o_contrato_novo():
    with projeto() as (grava, _, _p):
        pronto()
        grava(PELE, tex((1, 0, 0)))
        r = visor.vivo('projeto=prova')
        assert r == v.estado('prova') and r['mudancas_total'] == 1
        assert visor.vivo(f"projeto=prova&vez={r['mudancas'][0]['vez']}") == dict(vez=1, total=1, mudancas=r['mudancas'])
        for ruim in ('vez=1', 'projeto=prova&vez=', 'projeto=prova&vez=1&vez=2', 'projeto=prova&vez=../x', 'projeto=prova&vez=99'):
            try:
                visor.vivo(ruim)
            except (visor.Erro, ValueError):                             # o servidor responde 400 e 422
                pass
            else:
                raise AssertionError(ruim)


@contextlib.contextmanager
def previa(pasta):
    """`Projeto.arquivos_previa` com o que `publica(rel, bytes ou None)` puser: cada publicação é um arquivo novo, inteiro."""
    with tempfile.TemporaryDirectory() as t:
        ha, n = {}, iter(range(9999))

        def publica(rel, d):
            ha.pop(rel, None)
            if d is not None:
                ha[rel] = Path(t) / f'{next(n)}'
                ha[rel].write_bytes(d)
        with patch.object(pj.Projeto, 'arquivos_previa', lambda P, pacote=None: dict(ha)):
            yield publica


def teste_previa_entra_na_hora_e_volta_ao_oficial():
    with projeto(espera=60) as (grava, _, pasta), previa(pasta) as publica:
        a = pronto()
        assert a['inicial'] and not a['editando']
        publica(PELE, tex((255, 0, 0)))
        b = pronto()
        assert le(b['skin']['id'], PELE) == tex((255, 0, 0)) and b['revisao'] != a['revisao'] and b['editando'] and not b['inicial'] and b['pendentes'] is None
        assert b['alterado'] == 'textura' and v.textura('prova', b['revisao'], b['texturas'][0]['id']) and resumo(b) == [('textura', 'pele.tex', 'alterado', 'textura', None)]
        publica(PELE, tex((0, 255, 0)))
        publica(ANM, _anm(24))
        c = pronto()
        assert le(c['skin']['id'], PELE) == tex((0, 255, 0)) and {x[1] for x in resumo(c)} == {'pele.tex', 'run.anm'}, 'o lote entra junto'
        publica(PELE, None)
        publica(ANM, None)
        d = pronto()
        assert d['revisao'] == a['revisao'] and le(d['skin']['id'], PELE) == b'pele do jogo' and not d['editando'], 'retirada ou vencida, volta ao que era'


def teste_a_previa_fica_ate_o_oficial_assentar():
    with projeto(espera=.2) as (grava, _, pasta), previa(pasta) as publica:
        pronto()
        publica(PELE, tex((255, 0, 0)))
        a = pronto()
        grava(PELE, tex((0, 0, 255)))                                    # o pacote ficou mais novo: `Projeto` deixa de oferecer a prévia
        publica(PELE, None)
        r = v.estado('prova')
        assert r['estado'] == 'gravando' and r['revisao'] == a['revisao'] and r['editando'] and r['pendentes']['total'] == 1, 'não pisca a versão velha no meio'
        time.sleep(.25)
        r = pronto()
        assert le(r['skin']['id'], PELE) == tex((0, 0, 255)) and not r['editando'] and r['pendentes'] is None
        publica(PELE, tex((9, 9, 9)))
        b = pronto()
        grava(PELE, b'TEX\0')
        publica(PELE, None)
        time.sleep(.25)
        v.estado('prova')
        time.sleep(.25)
        r = v.estado('prova')
        assert r['estado'] == 'erro' and r['revisao'] == b['revisao'] and 'pele.tex' in r['aviso'], 'oficial quebrado também não derruba a prévia boa'


def teste_construir_depois_da_previa_nao_pisca_o_velho():
    """Com o `Projeto` de verdade, que retira o lote inteiro na primeira gravação oficial."""
    with projeto() as (grava, _, pasta), patch.object(v, 'GRUDA', .3):
        P, bruto = pj.Projeto(str(pasta), leitura=True), lambda rel, d: ((P.pacote / rel).parent.mkdir(parents=True, exist_ok=True), (P.pacote / rel).write_bytes(d))
        a = pronto()
        try:
            P.publicar_previa({PELE: tex((255, 0, 0)), ANM: _anm(24)})
            b = pronto()
            assert le(b['skin']['id'], PELE) == tex((255, 0, 0)) and b['editando'] and len(resumo(b)) == 2
            bruto(FAISCA, tex((7, 7, 7)))
            r = pronto()
            assert P.arquivos_previa() == {} and le(r['skin']['id'], PELE) == tex((255, 0, 0)) and le(r['skin']['id'], ANM) == _anm(24) and le(r['skin']['id'], FAISCA) == tex((7, 7, 7)) and r['editando']
            bruto(PELE, tex((250, 0, 0)))
            r = pronto()
            assert le(r['skin']['id'], PELE) == tex((250, 0, 0)) and le(r['skin']['id'], ANM) == _anm(24), 'o oficial entra assim que existe'
            time.sleep(.35)
            r = pronto()
            assert le(r['skin']['id'], ANM) == _jogo()['zed'][ANM] and not r['editando'], 'a construção parou sem refazer o clipe: vale o oficial'
            P.publicar_previa({ANM: _anm(24)})
            assert pronto()['editando']
            P.limpar_previa()
            r = pronto()
            assert le(r['skin']['id'], ANM) == _jogo()['zed'][ANM] and not r['editando'], 'retirada de propósito sai na hora'
            with patch.object(v, 'GRUDA', 60):
                P.publicar_previa({ANM: _anm(24)})
                pronto()
                bruto(FAISCA, tex((8, 8, 8)))
                r = pronto()
                assert le(r['skin']['id'], ANM) == _anm(24) and r['editando']
                P.limpar_previa()
                r = pronto()
                assert le(r['skin']['id'], ANM) == _jogo()['zed'][ANM] and not r['editando'], 'também quando já houve gravação oficial depois dela'
        finally:
            shutil.rmtree(P.trabalho)


def teste_escrita_longa_mostra_os_que_terminaram():
    with projeto(espera=.2) as (grava, E, pasta):
        E.listar = lambda proj: [dict(id='B', nome='B', arquivos=[FAISCA])]
        lidos = []
        E.renderizar = lambda proj, id: lidos.append((proj.pacote / FAISCA).read_bytes()) or dict(quadros=['data:image/webp;base64,AA=='], fps=20, avisos=[])
        a = pronto()
        grava(PELE, tex((255, 0, 0)))
        grava(FAISCA, tex((5, 5, 5)))
        vistas, fim = [], time.monotonic() + .9
        i = 0
        while time.monotonic() < fim:
            i += 1
            grava(ANM, _anm(20 + i % 4)[:-7])                             # nunca fica quieto nem inteiro
            vistas.append(v.estado('prova'))
            time.sleep(.02)
        assert {x['estado'] for x in vistas} == {'gravando', 'pronto'}, {x['estado'] for x in vistas}
        r = vistas[-1]
        assert r['revisao'] != a['revisao'] and le(r['skin']['id'], PELE) == tex((255, 0, 0)) and le(r['skin']['id'], ANM) == _jogo()['zed'][ANM]
        assert r['editando'] and r['pendentes'] == dict(total=1, nomes=['run.anm']) and sum(x['estado'] == 'pronto' for x in vistas) == 1, 'entra uma vez, e as consultas seguintes seguem com a revisão boa'
        grava(FAISCA, b'lixo')
        assert v.efeito('prova', r['revisao'], r['efeitos'][0]['id']) and lidos == [tex((5, 5, 5))], 'o efeito é o da revisão, não o do disco'
        grava(FAISCA, tex((5, 5, 5)))
        grava(ANM, _anm(24))
        v.estado('prova')
        time.sleep(.25)
        r = pronto()
        assert r['clipe'] == 'Run' and not r['editando'] and r['pendentes'] is None


def teste_invalido_segura_so_a_si_mesmo():
    ruim = bytearray(_jogo()['zed'][SKN])
    ruim[bytes(ruim).index(fm.ler_skn(bytes(ruim))['v'][0].tobytes()) + 12] = 200      # influência que o esqueleto não tem
    with projeto() as (grava, _, pasta), previa(pasta) as publica:
        pronto()
        publica(PELE, tex((1, 1, 1)))
        pronto()
        publica(PELE, tex((2, 2, 2))[:-9])
        publica(SKN, bytes(ruim))
        publica(FAISCA, tex((3, 3, 3)))
        r = pronto()
        assert le(r['skin']['id'], PELE) == tex((1, 1, 1)) and le(r['skin']['id'], SKN) == _jogo()['zed'][SKN] and le(r['skin']['id'], FAISCA) == tex((3, 3, 3))
        assert 'pele.tex não abre' in r['aviso'] and 'influência 200' in r['aviso'] and r['pendentes'] == dict(total=2, nomes=r['pendentes']['nomes']) and set(r['pendentes']['nomes']) == {'pele.tex', '0.skn'}
        n = v.estado('prova')
        assert n['estado'] == 'erro' and n['revisao'] == r['revisao'] and n['mudancas'] == r['mudancas']
        with patch.object(v, '_retratar', side_effect=AssertionError('não relê o que já se sabe ruim')):
            v.estado('prova')
        publica(PELE, tex((4, 4, 4)))
        publica(SKN, _jogo()['zed'][SKN] + b'\0\0')
        r = pronto()
        assert le(r['skin']['id'], PELE) == tex((4, 4, 4)) and le(r['skin']['id'], SKN) == _jogo()['zed'][SKN] + b'\0\0' and r['aviso'] == '' and r['pendentes'] is None
        publica(PELE, tex((5, 5, 5))[:-9])
        v.limpar()
        r = pronto()
        assert le(r['skin']['id'], PELE) == b'pele do jogo' and 'pele.tex não abre' in r['aviso'], 'sem versão boa anterior, vale a camada de baixo'


def teste_malha_ruim_entra_quando_o_esqueleto_chega():
    with projeto() as (grava, _, pasta), previa(pasta) as publica:
        a, conferir, bom = pronto(), v._conferir_modelo, _jogo()['zed'][SKL] + b'\0'

        def exige(P, F, base):
            """A malha nova só combina com o esqueleto novo."""
            if F.bytes(SKN) == _jogo()['zed'][SKN] + b'\0\0' and F.bytes(SKL) != bom:
                raise ValueError('falta o esqueleto')
            conferir(P, F, base)
        with patch.object(v, '_conferir_modelo', exige):
            publica(SKN, _jogo()['zed'][SKN] + b'\0\0')
            r = v.estado('prova')
            assert r['estado'] == 'erro' and r['aviso'].startswith('falta o esqueleto') and r['revisao'] == a['revisao']
            publica(SKL, bom)
            r = pronto()
            assert le(r['skin']['id'], SKN) == _jogo()['zed'][SKN] + b'\0\0' and le(r['skin']['id'], SKL) == bom


def teste_copia_da_revisao_some_com_ela():
    with projeto() as (grava, _, _p):
        grava(FAISCA, tex((1, 1, 1)))
        pronto()
        grava(PELE, tex((2, 2, 2)))
        r = pronto()
        a, b = (Path(R.espelho.name) for R in v._ESTADOS['prova'].revisoes.values())
        assert (a / FAISCA).samefile(b / FAISCA) and (b / PELE).read_bytes() == tex((2, 2, 2)) and not (b / SKN).exists(), 'só o que difere do jogo, e o repetido uma vez no disco'
        v.limpar()
        import gc
        gc.collect()
        assert not a.exists() and not b.exists() and r


def teste_efeito_que_falha_nao_esconde_o_modelo():
    with projeto() as (_, E, _p):
        E.listar = lambda proj: 1 / 0
        r = pronto()
        assert r['efeitos'] == [] and 'efeitos não listados' in r['aviso'] and r['skin']
        v.limpar()
        del E.listar
        r, x = pronto(), pronto()['efeitos'][0]['id']
        for ruim in (dict(quadros=['http://fora'], fps=20), dict(quadros=['data:image/png;base64,'], fps=0), dict(quadros=None, fps=1)):
            E.renderizar = lambda proj, id, ruim=ruim: ruim
            recusa('formato esperado', v.efeito, 'prova', r['revisao'], x)
        E.renderizar = lambda proj, id: (_ for _ in ()).throw(SystemExit('sem jogo'))
        recusa('sem jogo', v.efeito, 'prova', r['revisao'], x)
    with projeto(), patch.dict(sys.modules, {'forja.visor_efeito': None}):
        with patch.object(forja, 'visor_efeito', None, create=True):
            del forja.visor_efeito
            assert 'não está disponível' in pronto()['aviso']


def teste_memoria_tem_teto():
    with projeto() as (grava, E, _p):
        L = []
        for i in range(v.REVISOES + 2):
            grava(PELE, tex((i, 0, 0)))
            L.append(pronto())
            v.efeito('prova', L[-1]['revisao'], L[-1]['efeitos'][0]['id'])
        vivas = [x for x in L if vp.obter(x['skin']['id'])]
        assert vivas == L[-v.REVISOES:] and len(vp._VIVAS) == v.REVISOES
        recusa('não está mais na memória', v.textura, 'prova', L[0]['revisao'], L[0]['texturas'][0]['id'])
        grava(SKN, _jogo()['zed'][SKN] + b'\0\0')
        a = pronto()
        grava(SKN, _jogo()['zed'][SKN] + b'\0\0')                          # regravado igual, como faz uma etapa inteira refeita
        grava(PELE, tex((200, 0, 0)))
        b = pronto()
        de = lambda r: v._ESTADOS['prova'].revisoes[r['revisao']].arquivos[SKN].guardado
        assert de(a) is de(b), 'arquivo que não mudou é o mesmo nas duas revisões'
        with patch.object(v, 'PRONTOS', 2):
            for x in b['texturas'] + b['efeitos']:
                (v.textura if x in b['texturas'] else v.efeito)('prova', b['revisao'], x['id'])
            assert len(v._PRONTOS) <= 2
        with patch.object(v, 'MAX_GUARDADO', v._peso()):
            grava(PELE, tex((201, 0, 0), 8))
            c = pronto()
            assert vp.obter(c['skin']['id']) and v._peso() <= v.MAX_GUARDADO, 'sai a mais velha, nunca a atual'
        with patch.object(v, 'MAX_GUARDADO', 10):
            grava(PELE, tex((202, 0, 0)))
            r = v.estado('prova')
            assert r['estado'] == 'erro' and 'MiB' in r['aviso'] and r['revisao'] == c['revisao']


def teste_projeto_sem_skin_no_catalogo():
    with projeto(base='data/characters/zed/skins/skin77.bin'):
        r = v.estado('prova')
        assert r['estado'] == 'erro' and r['skin'] is None and r['revisao'] == '' and 'zed/77' in r['aviso']
    with projeto(base='../../x.bin'):
        assert 'não se sabe que skin' in v.estado('prova')['aviso']


def teste_consultas_ao_mesmo_tempo():
    with projeto() as (grava, _, _p):
        pronto()
        grava(PELE, tex((255, 0, 0)))
        with ThreadPoolExecutor(8) as ex:
            L = list(ex.map(lambda _: v.estado('prova'), range(24)))
        assert {x['estado'] for x in L} <= {'pronto', 'gravando'} and all(vp.obter(x['skin']['id']) for x in L)
        assert le(pronto()['skin']['id'], PELE) == tex((255, 0, 0))


def teste_projeto_real():
    """Cópia temporária do primeiro projeto de skins/ sobre o jogo instalado: o original não é tocado."""
    achados = sorted(v._pastas().items())
    try:
        P = pj.Projeto(str(achados[0][1]), leitura=True)
        v.estudo.wad_catalogo(P.wad.lower())
    except (IndexError, SystemExit, KeyError, OSError):
        return 'sem projeto em skins/ ou sem o jogo'
    from forja import visor_render
    v.limpar()
    with tempfile.TemporaryDirectory() as t:
        shutil.copytree(P.original, Path(t) / 'p/original', ignore=shutil.ignore_patterns('*.png'))
        shutil.copy(P.pasta / 'skin.toml', Path(t) / 'p')
        with patch.object(pj, 'SKINS', Path(t)), patch.object(v, 'ESPERA', 0):
            a = pronto('p')
            L = visor_render.clipes_pacote(a['skin']['id'])
            Q = pj.Projeto(str(Path(t) / 'p'), leitura=True)
            rel = Q.anims()[Q.nome_anim('run')]
            skl = fm.ler_skl(Q.orig(Q.rel('principal', 'skl')))
            T, R, S, fps, _ = fm.ler_anm(Q.orig(rel), skl)
            fm.gravar_anm(Q.pacote / rel, T[:-2], R[:-2], S[:-2], skl, fps)
            b = pronto('p')
            assert b['alterado'] == 'animacao' and b['clipe'] in L and b['skin']['id'] != a['skin']['id'], b
            x, y = (visor_render._abrir(r['skin']['id'], b['clipe']) for r in (a, b))
            assert len(y.T) == len(x.T) - 2 and y.origem['animacao'] == 'pacote' and y.origem['malha'] == 'jogo', (len(x.T), len(y.T), y.origem)
            cor = Q.rel('principal', 'texturas') if isinstance(Q.modelos()['principal']['texturas'], str) else Q.modelos()['principal']['texturas']['*'].lower()
            im = fm.ler_tex(Q.orig(cor))
            fm.gravar_tex(Q.pacote / cor, 255 - im[..., :3], Q.orig(cor))
            c = pronto('p')
            assert c['alterado'] == 'textura' and Image.open(io.BytesIO(v.textura('p', c['revisao'], c['texturas'][0]['id']))).size == im.shape[1::-1]
    v.limpar()


if __name__ == '__main__':
    falhas = 0
    for n, f in list(globals().items()):
        if n.startswith('teste_'):
            try:
                f()
                print('ok      ', n)
            except (Exception, SystemExit) as x:                        # um erro não esconde os outros testes
                falhas += 1
                print('FALHOU  ', n, type(x).__name__, str(x)[:600])
    sys.exit(bool(falhas))
