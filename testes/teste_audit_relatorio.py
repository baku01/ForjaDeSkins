"""Regressões do relatório. WADs de prova só contêm bytes inventados."""
import json
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

from forja.base import comandos, relatorio as r


def teste_empates():
    assert r._posto(0, [0] * 7) == 50
    assert r._posicao(0, [0] * 7)['discrimina'] is False
    p = [0, 0, 0, 1, 2, 2, 3]
    assert r._posto(0, p) == 15 and r._posto(2, p) == 82.5
    assert r._posicao(0, p)['intervalo'] == [5, 25]
    assert r._posto(None, p) is r._posto(0, None) is r._posto(float('nan'), p) is None
    v = [r._posto(x / 10, p) for x in range(-50, 60)]
    assert sorted(v) == v and v[0] < 5 and v[-1] > 95
    for cat in json.loads((r.BASE / 'dados/estatistica.json').read_text())['categorias'].values():
        for m in cat['medidas'].values():
            p = m['p']
            a, b = r._posicao(p[3], p)['intervalo']
            assert a <= 50 <= b


def teste_slots_pacote():
    def pacote(*ids):
        with zipfile.ZipFile(p, 'w') as z:
            z.writestr('WAD/Lux.wad.client', r.fm.montar_wad({'a.txt': b'x'}))
            z.writestr('WAD/Akali.wad.client', r.fm.montar_wad({
                f'data/characters/akali/skins/skin{i}.bin': b'sem grafo' for i in ids} or {'b.txt': b'y'}))

    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / 'prova.fantome'
        with patch.object(r, '_catalogo_slots', return_value={('akali', 'akali', i) for i in (0, 99, 102, 103, 116)}):
            for i in (0, 99, 102, 103, 116):
                pacote(i)
                assert r._pacote(p)[:3] == ('akali', 'akali', i)
            for ids in ((), (102, 103)):
                pacote(*ids)
                try:
                    r._pacote(p)
                except SystemExit as e:
                    assert '--slot' in str(e)
                else:
                    raise AssertionError('slot implícito sem evidência única')
            assert r._pacote(p, 'akali/103')[2] == 103


def teste_cobertura_relatorio():
    from types import SimpleNamespace
    from forja.decisao import exemplo
    from forja.projeto import Projeto
    from testes.catalogo_sintetico import base_sintetica
    fonte = object.__new__(r.Fonte)
    fonte.m, fonte.ch, fonte.skin, fonte.G = dict(alt=1, E=[]), 'prova', 0, SimpleNamespace(C={})
    fonte.w = SimpleNamespace(lidos={})
    clipe = dict(nome='Run', categoria='corre', soma=False, R=range(7))
    with patch.object(r, 'Fonte', return_value=fonte), patch.object(r, 'medir_clipe', return_value=({}, [], [])), \
            patch.object(r, '_curvas', return_value={'calor': {'ossos': []}}), \
            patch.object(fonte, 'clipe', side_effect=[clipe, SystemExit('ausente'), KeyError('original'), KeyError('original')]), \
            patch.object(r, 'misturas', side_effect=SystemExit('sem par')):
        pede = lambda: r.dados('prova', ['Run', 'Outro'], 'original', [('Run', 'Outro')])
        try:
            pede()                                                                          # sem procedência não há comparação
        except SystemExit as x:
            assert 'catálogo' in str(x), x
        else:
            raise AssertionError('comparou sem procedência')
        with tempfile.TemporaryDirectory() as t:
            p = exemplo.criar(Path(t) / 'x')
            fonte.origem = dict(tipo='projeto', projeto=str(p))
            fonte.clipe.side_effect = [clipe, SystemExit('ausente'), KeyError('original'), KeyError('original')]
            with base_sintetica(Projeto(p)):
                d = pede()
        assert d['catalogo']['estado'] == 'ok' and d['catalogo']['assinatura']
    c = d['cobertura']
    assert c['clipes']['solicitados'] == ['Run', 'Outro'] and c['clipes']['processados'] == ['Run']
    for k, msg in zip(('clipes', 'comparacoes', 'pares'), ('ausente', 'original', 'sem par')):
        assert msg in c[k]['ignorados'][0]['motivo']
    assert 'patch' in d['conjuntos']['estatistica']
    assert {'cor', 'vfx'} <= set(comandos.COMPLETA)


def teste_procedencia_relatorio():
    from forja.base import procedencia as pr
    with tempfile.TemporaryDirectory() as d, patch.object(pr, 'LOCAL', Path(d)), patch.object(pr, 'BASE', Path(d)), \
            patch.object(pr, '_patch', return_value='p1') as patch_atual:
        arquivo = Path(d) / 'dados' / 'estatistica.json'
        arquivo.parent.mkdir()
        arquivo.write_text('{}')
        def info():
            return pr.conjuntos()[0]['estatistica']
        assert info()['patch'] is None
        pr.registrar('estatistica')
        assert info()['patch'] == 'p1' and info()['estado'].startswith('compatível')
        patch_atual.return_value = 'p2'
        assert 'diferente' in info()['estado']
        arquivo.write_text('{"novo":1}')
        assert info()['estado'] == 'arquivo alterado' and info()['patch'] is None


def teste_pacote_sem_catalogo_local():
    with tempfile.TemporaryDirectory() as d, patch.object(r.banco, 'BANCO', Path(d) / 'ausente.sqlite'):
        p = Path(d) / 'teste.fantome'
        for ch, slot in [('akali', 102), ('akali', 103), ('masteryi', 116)]:
            with zipfile.ZipFile(p, 'w') as z:
                z.writestr(f'{ch}.wad.client', r.fm.montar_wad({f'data/characters/{ch}/animations/skin{slot}.bin': b'grafo'}))
            assert r._pacote(p)[:3] == (ch, ch, slot)
        with zipfile.ZipFile(p, 'w') as z:
            z.writestr('akali.wad.client', r.fm.montar_wad({'sem.bin': b'outro'}))
        assert r._pacote(p, 'akali/0')[:3] == ('akali', 'akali', 0)


def teste_hipoteses_corrida():
    from forja.decisao.corrida import _hipotese
    faixa = dict(p10=10, p90=20)
    assert _hipotese('bracos', 5, 15, faixa)['delta_original'] == -10
    assert _hipotese('bracos', 5, 15, faixa)['evidencia'] == 'favorável'
    assert _hipotese('bracos', 16, 15, faixa)['evidencia'] == 'contrária'
    assert _hipotese('tronco', None, 15, faixa)['evidencia'] == 'insuficiente'
    assert _hipotese('corpo', .8, None, dict(p10=.1, p90=.6))['evidencia'] == 'favorável'


def teste_corrida_catalogo():
    from forja.decisao.corrida import diagnosticar
    from forja.projeto import pasta_do_jogo
    try:
        pasta_do_jogo()
    except SystemExit:
        return 'sem jogo'
    if not r.banco.BANCO.exists() or not r.banco.consultar("SELECT 1 FROM sqlite_master WHERE name='tempos'"):
        return 'sem banco temporal'
    from forja.projeto import hashes
    if not hashes(baixar=False).is_file():
        return 'sem dicionário hashes.game.txt'
    d = diagnosticar('annie')
    assert d['acao'] == 'corre' and len(d['hipoteses']) == 3
    for grupo in d['referencias'].values():
        nomes = [x['ch'] for x in grupo['selecionadas']]
        assert len(nomes) == len(set(nomes)) >= 5 and 'annie' not in nomes
    for apoio in d['fase']['apoios']:
        assert len(apoio['frames']) == len(apoio['ms']) == len(apoio['giro_z_graus']['quadril'])
    json.dumps(d, allow_nan=False)
