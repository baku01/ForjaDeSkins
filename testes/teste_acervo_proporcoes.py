"""Acervo de proporções com elenco e medidor falsos: nem o cliente nem o banco verdadeiro são lidos."""
import contextlib
import json
import math
import os
import sqlite3
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from forja import acervo_proporcoes as ap, catalogo_integral as ci, projeto

REGIOES = 'cabeca torax braco antebraco mao coxa canela pe'.split()
CAMPOS = {f'{m}_{r}': dict(regiao=r, lado='', unidade='m', descricao=f'{m} de {r}') for r in REGIOES for m in ('comprimento', 'largura')}
CAMPOS |= {k + '_por_altura': dict(c, unidade='razao') for k, c in list(CAMPOS.items())}
CAMPOS |= dict(mao_por_antebraco_e=dict(regiao='mao', lado='e', unidade='razao', descricao='x'), giro_pe=dict(regiao='pe', lado='', unidade='graus', descricao='x'))


def corpo(semente, escala=1., **muda):
    """Um corpo com proporções próprias: 10% de desvio em cada parte, vezes a escala."""
    g = np.random.default_rng(semente)
    m = {k: float(escala * (.1 + .02 * i) * math.exp(g.normal(0, .1))) for i, k in enumerate(k for k, c in CAMPOS.items() if c['unidade'] == 'm')}
    m['giro_pe'] = float(g.normal(20, 4))
    for k, f in muda.items():
        m[k] = m[k] * f if f is not None else None
    m = {k: v for k, v in m.items() if v is not None}
    m |= {k + '_por_altura': v / sum(m.values()) for k, v in list(m.items()) if k != 'giro_pe'}
    if 'comprimento_mao' in m:
        m['mao_por_antebraco_e'] = m['comprimento_mao'] / m['comprimento_antebraco']
    return m


@contextlib.contextmanager
def acervo(n=60, skins=2, morfologia=lambda i: 'bípede', mede=None):
    """Um elenco c00.. em que o SKL e o SKN são só o nome do corpo. `W.corpos[skn]` é o que o medidor devolve."""
    with tempfile.TemporaryDirectory() as t:
        arq, corpos, chamadas = Path(t) / 'lol.sqlite', {}, []
        c = sqlite3.connect(arq)
        c.executescript("""CREATE TABLE meta(chave TEXT PRIMARY KEY, valor TEXT); INSERT INTO meta VALUES('patch','1.1');
            CREATE TABLE campeoes(ch TEXT PRIMARY KEY, wad TEXT, papel TEXT, morfologia TEXT);
            CREATE TABLE skins(ch TEXT, skin INTEGER, skl TEXT, skn TEXT, grafo TEXT, chroma INTEGER, tem_malha INTEGER, PRIMARY KEY(ch,skin));
            CREATE TABLE cadeias(conteudo TEXT, ch TEXT, cadeia TEXT, categoria TEXT); CREATE TABLE medidas(conteudo TEXT, ch TEXT, skin INTEGER, aditivo INTEGER);""")
        for i in range(n):
            c.execute('INSERT INTO campeoes VALUES(?,?,?,?)', (f'c{i:02}', f'c{i:02}', 'campeao', morfologia(i)))
            for s in range(skins):
                skn = i * 100 + s
                corpos[skn] = corpo(skn, 1 + i % 5)
                c.execute('INSERT INTO skins VALUES(?,?,?,?,NULL,0,1)', (f'c{i:02}', s, f'{1:016x}', f'{skn:016x}'))
        c.commit()
        c.close()
        some = {}

        def medir(skl, skn, visiveis=None):
            chamadas.append((int(skn), visiveis))
            if mede:
                mede(int(skn))
            m = corpos[int(skn)]
            return dict(medidas=dict(m), lacunas={k: 'sem osso' for k in CAMPOS if k not in m})
        W = SimpleNamespace(arq=arq, corpos=corpos, chamadas=chamadas, some=some, versao='v1', fonte='f1', medir=medir, partida=False,
                            sql=lambda q, *a: _sql(arq, q, *a))
        with patch.object(ap.catalogo, 'BANCO', arq), patch.object(ap.catalogo, 'RAIZ', Path(t)), patch.object(ap, '_medidor', lambda: SimpleNamespace(CAMPOS=CAMPOS, medir=medir, VERSAO=W.versao)), patch.object(ap, 'assinatura', lambda: W.versao), \
                patch.object(ap.am, '_abrir', lambda nome: (SimpleNamespace(ler=lambda k: str(k).encode()), W.fonte)), patch.object(ap.am, '_escondidas', lambda w, s: (some.get((s['ch'], s['skin']), set()), False)), \
                patch.object(ap, '_visiveis', lambda skn, some: [x for x in ('corpo', 'arma') if x not in some]), patch.object(projeto, 'partida_em_curso', lambda: (W.partida, '')), patch.object(projeto, 'exigir_cliente', lambda p: None):
            yield W


def _indices(arq):
    return list((arq.parent / '.cache/referencias/catalogo').glob('*.sqlite'))


def _sql(arq, q, *a):
    """No arquivo que tem a tabela: o elenco fica na base, as medidas no índice."""
    c = sqlite3.connect(_indices(arq)[0] if ' prop_' in q else arq)
    with c:
        r = c.execute(q, a).fetchall()
    c.close()
    return r


def recusa(texto, f, *a, **k):
    try:
        f(*a, **k)
    except ValueError as e:
        assert texto in str(e), e
    else:
        raise AssertionError(f'devia recusar: {texto}')


def teste_lote_retoma_e_nao_repete():
    with acervo(50) as W:
        a = ap.indexar(limite=30)
        assert (a['gravados'], a['ok'], a['faltam']) == (30, 30, 70) and len(W.chamadas) == 30
        assert {x[0] for x in W.sql('SELECT ch FROM prop_slots')} == {f'c{i:02}' for i in range(30)}, 'um por campeão primeiro'
        b = ap.indexar()
        assert (b['pulados'], b['gravados'], b['faltam']) == (30, 70, 0) and len(W.chamadas) == 100
        c = ap.indexar()
        assert (c['pulados'], c['gravados']) == (100, 0) and len(W.chamadas) == 100
        W.fonte = 'f2'
        assert ap.indexar()['analises_novas'] == 0 and len(W.chamadas) == 100, 'o WAD mudou e o conteúdo não: só os vínculos se renovam'
        W.versao = 'v2'
        x = ap.cobertura()
        assert (x['indexados'], x['obsoletos'], x['faltam']) == (0, 100, 100)
        assert ap.indexar(limite=10)['analises_novas'] == 10 and ap.cobertura()['indexados'] == 10


def teste_conteudo_igual_se_mede_uma_vez_e_visibilidade_conta():
    with acervo(3, 3) as W:
        W.sql("UPDATE skins SET skn=(SELECT skn FROM skins x WHERE x.ch=skins.ch AND x.skin=0)")
        W.some['c01', 2] = {'arma'}
        r = ap.indexar()
        assert (r['gravados'], r['analises_novas']) == (9, 4) and sorted(W.chamadas)[-2:] == [(100, ['corpo', 'arma']), (200, ['corpo', 'arma'])]
        assert (100, ['corpo']) in W.chamadas and ap.cobertura()['analises'] == 4 and ap.cobertura()['indexados'] == 9


def teste_falha_e_dita_e_so_se_repete_a_pedido():
    quebra = {101}

    def mede(k):
        if k in quebra:
            raise ValueError('pesos sem osso')
    with acervo(3, 2, mede=mede) as W:
        W.sql("UPDATE skins SET tem_malha=0 WHERE ch='c02' AND skin=1")
        r = ap.indexar()
        assert (r['ok'], r['falha'], r['sem_malha']) == (4, 1, 1) and list(r['motivos']) == ['medição: ValueError: pesos sem osso']
        assert ap.cobertura()['motivos'] == {'medição: ValueError: pesos sem osso': 1} and ap.ler('c01/1') is None and ap.ler('c02/1') is None
        n = len(W.chamadas)
        assert ap.indexar()['pulados'] == 6 and len(W.chamadas) == n
        quebra.clear()
        r = ap.indexar(repetir_falhas=True)
        assert (r['pulados'], r['ok']) == (5, 1) and ap.ler('c01/1')['medidas']['comprimento_mao'] == float(f"{W.corpos[101]['comprimento_mao']:.6g}")


def teste_medidor_quebrado_nao_marca_a_base():
    def mede(k):
        raise AttributeError('sem medir')
    with acervo(60, mede=mede) as W:
        r = ap.indexar()
        assert 'nada foi gravado' in r['parou'] and r['gravados'] == 0 and W.sql('SELECT count(*) FROM prop_slots') == [(0,)]
        W.partida = True
        recusa('partida em curso', ap.indexar)


def teste_grava_so_no_indice_e_nao_invalida_o_resto():
    with acervo(45, 1) as W:
        db = ap._abrir()
        db.close()
        idx, = _indices(W.arq)
        c = sqlite3.connect(idx)
        c.executescript("CREATE TABLE mov_slots(ch TEXT, assinatura TEXT); INSERT INTO mov_slots VALUES('c01','a1')")
        c.close()
        base = W.arq.read_bytes(), W.arq.stat().st_mtime_ns
        assert ap.indexar()['ok'] == 45
        assert (W.arq.read_bytes(), W.arq.stat().st_mtime_ns) == base and _indices(W.arq) == [idx], 'a base do jogo assina os outros acervos: não muda, e o índice continua o mesmo'
        assert sqlite3.connect(idx).execute('SELECT * FROM mov_slots').fetchall() == [('c01', 'a1')] and not W.sql("SELECT name FROM sqlite_master WHERE name LIKE 'prop%'")
        antes = idx.read_bytes()
        ap.cobertura(), ap.ler('c01/0'), ap.comparar('c01/0', W.corpos[100])
        assert idx.read_bytes() == antes, 'consulta só lê'
        db = ap._abrir()
        try:
            db.execute("DELETE FROM idx.prop_slots")
        except sqlite3.OperationalError as e:
            assert 'readonly' in str(e)
        else:
            raise AssertionError('a conexão de consulta não pode gravar')
        finally:
            db.close()


def teste_indice_da_base_antiga_some():
    """Cada mudança na base abre um índice novo de até 66 MB, e o de antes ficava no disco para sempre."""
    with acervo(4) as W:
        ap.indexar()
        velho, = _indices(W.arq)
        W.sql("INSERT INTO meta VALUES('nova', ?)", 'x' * 9000)
        ap.cobertura()
        novo, = _indices(W.arq)
        assert novo != velho


def teste_indice_vale_enquanto_o_conteudo_da_base_for_o_mesmo():
    """Restaurar a base ou medir de novo só a cor trocava a data do arquivo, e o acervo inteiro ia embora calado: 805 MB, 40 minutos de conta."""
    with acervo(4) as W:
        W.sql("CREATE TABLE cores(ch TEXT, skin INTEGER, versao INTEGER)")
        ap.indexar()
        idx, = _indices(W.arq)
        medidos = W.sql('SELECT count(*) FROM prop_slots')
        for q in ("INSERT INTO cores VALUES('c00', 0, 2)", "INSERT INTO meta VALUES('cores_chao', 'x')"):
            W.sql(q)
            assert ap.cobertura() and _indices(W.arq) == [idx], q
        os.utime(W.arq, (1, 1))
        assert ap.cobertura() and _indices(W.arq) == [idx] and W.sql('SELECT count(*) FROM prop_slots') == medidos != [(0,)]
        W.sql("INSERT INTO cadeias VALUES('k', 'c00', 'cauda', 'corre')")
        ap.cobertura()
        assert _indices(W.arq) != [idx], 'uma medida nova na base pede índice novo'


def teste_para_antes_de_encher_o_disco():
    with acervo(60) as W, patch.object(ap.shutil, 'disk_usage', side_effect=[SimpleNamespace(free=2e9), SimpleNamespace(free=1e9)]):
        r = ap.indexar()
        assert 'disco' in r['parou'] and r['gravados'] == ap.BLOCO and r['faltam'] == 120 - ap.BLOCO and W.sql('SELECT count(*) FROM prop_slots') == [(ap.BLOCO,)]


def teste_queda_no_meio_nao_deixa_metade():
    with acervo(50) as W:
        with patch.object(ap, '_medir_slot', side_effect=lambda s, *a, _de=ap._medir_slot: _de(s, *a) if s['ch'] != 'c45' else (_ for _ in ()).throw(KeyboardInterrupt())):
            try:
                ap.indexar()
            except KeyboardInterrupt:
                pass
        assert W.sql('SELECT count(*) FROM prop_slots') == [(ap.BLOCO,)] and W.sql('SELECT count(*) FROM prop_slots p WHERE NOT EXISTS(SELECT 1 FROM prop_analises WHERE chave=p.analise)') == [(0,)]
        assert ap.indexar()['pulados'] == ap.BLOCO


def teste_a_parte_mexida_e_a_que_se_acusa():
    with acervo() as W:
        ap.indexar()
        igual = ap.comparar('c07/0', W.corpos[700])
        assert igual['base'] == dict(patch='1.1', versao='v1', morfologia='bípede', slots=120, familias=59, familias_do_jogo=59, analises=118, impedimento=None)
        assert not [k for k in igual['medidas'] if k.endswith('_por_altura')] and igual['destaques'] == [] and all(abs(x['mudou_pct']) < 1e-2 for x in igual['medidas'].values() if x['mudou_pct'] is not None)
        r = ap.comparar('c07/0', corpo(700, 1 + 7 % 5, comprimento_mao=2., largura_mao=2.))
        x = r['medidas']['comprimento_mao']
        assert x['estado'] == 'alerta' and x['percentil'] == 100 and abs(x['mudou_pct'] - 100) < .01 and not x['ja_na_origem'] and x['lado_da_faixa'] == 'acima' and x['original'] < x['faixa'][2] < x['valor']
        assert {k for k in r['destaques']} >= {'comprimento_mao', 'largura_mao'} and r['partes']['mao']['estado'] == 'alerta'
        for k, y in r['medidas'].items():
            if y['regiao'] != 'mao':
                assert y['estado'] == igual['medidas'][k]['estado'] and abs(y['percentil'] - igual['medidas'][k]['percentil']) < 25 and k not in r['destaques'], f'{k}: a mão grande não pode mudar o laudo das outras partes'
        dobro = ap.comparar('c07/0', corpo(700, 2 * (1 + 7 % 5)))
        assert {k: y['estado'] for k, y in dobro['medidas'].items()} == {k: y['estado'] for k, y in igual['medidas'].items()}, 'o corpo inteiro maior tem as mesmas proporções'


def teste_a_mudanca_se_mede_contra_o_que_a_riot_muda_no_mesmo_campeao():
    """O pé do simbionte: 48 % mais largo que o do original e "em ordem", porque entre todos os campeões há pé de fada e de gigante."""
    with acervo() as W:
        for i in range(60):                                                 # de um campeão para outro o pé varia muito; entre as skins dele, quase nada
            for s in range(2):
                W.corpos[i * 100 + s] = corpo(i * 100, 1 + i % 5, largura_pe=math.exp(.35 * ((i * 7 % 13) / 6 - 1)) * (1 + s * .03 * (i % 7 / 3 - 1)))
        ap.indexar()
        fino = math.exp(.35 * (1 / 6 - 1))                                  # c02 tem um dos pés mais finos do elenco: 48 % a mais ainda é pé comum
        seu = lambda pe, escala=1: ap.comparar('c02/0', corpo(200, escala * 3, largura_pe=fino * pe))['medidas']
        x = seu(1.48)['largura_pe']
        assert x['estado'] == 'dentro' and x['troca']['fora'] and abs(x['troca']['mudou'] - 48) < 1 and x['troca']['faixa'][1] < 5 and x['troca']['campeoes'] == 59, x
        assert not seu(1.02)['largura_pe']['troca']['fora']
        assert abs(seu(1, 2)['largura_pe']['troca']['mudou']) < 1 and seu(1)['giro_pe']['troca'] is None, 'o corpo inteiro maior não mudou de proporção, e ângulo não entra nesta conta'


def teste_familia_pesa_um_e_a_origem_fica_fora():
    with acervo(41, 1) as W:
        for s in range(1, 60):                                           # um campeão com 60 skins de mão enorme
            W.corpos[300 + s] = corpo(300 + s, 1, comprimento_mao=3.)
            W.sql('INSERT INTO skins VALUES(?,?,?,?,NULL,0,1)', 'c03', s, f'{1:016x}', f'{300 + s:016x}')
        ap.indexar()
        x = ap.comparar('c07/0', W.corpos[700])['medidas']['comprimento_mao']
        assert x['n_familias'] == 40 and 20 <= x['n_efetivo'] <= 40.01 and x['faixa'][1] < .3 * (1 + 7 % 5), 'sem o peso por família a mediana seria a do campeão de mão enorme'
        y = ap.comparar('c03/0', W.corpos[300])
        assert y['base']['analises'] == 40 and 'c03' not in y['medidas']['comprimento_mao']['vizinhos']


def teste_sem_base_e_inconclusivo_e_nao_zero():
    with acervo(60, 1) as W:
        r = ap.comparar('c07/0', W.corpos[700])
        assert r['estado'] == 'inconclusivo' and 'ainda não foi indexada' in r['base']['impedimento'] and {x['estado'] for x in r['medidas'].values()} == {'inconclusivo'}
        assert ap.ler('c07/0') is None and ap.cobertura()['faltam'] == 60
        ap.indexar(limite=40)
        assert 'base parcial: 39 de 59' in ap.comparar('c07/0', W.corpos[700])['base']['impedimento']
        ap.indexar()
        assert ap.comparar('c07/0', W.corpos[700])['base']['impedimento'] is None
        W.versao = 'v2'
        r = ap.comparar('c07/0', W.corpos[700])
        assert 'outra versão' in r['base']['impedimento'] and r['avisos']
        W.versao = 'v1'
        W.sql("UPDATE meta SET valor='1.2'")
        assert 'ainda não foi indexada' in ap.comparar('c07/0', W.corpos[700])['base']['impedimento'], 'cada patch tem o seu índice: o do anterior não responde por este'
        recusa('não tem o slot', ap.comparar, 'c99/0', {})
        recusa('campeão/skin', ap.comparar, 'c07', {})


def teste_morfologia_rara_nao_inventa_faixa():
    with acervo(60, 1, morfologia=lambda i: 'quadrúpede' if i < 8 else 'bípede') as W:
        ap.indexar()
        r = ap.comparar('c07/0', W.corpos[700])
        assert r['base']['familias'] == 7 and r['estado'] == 'inconclusivo' and 'só 7 famílias efetivas' in r['medidas']['comprimento_mao']['motivo'] and r['medidas']['comprimento_mao']['faixa'] is None


def teste_medida_que_falta():
    with acervo(60, 1) as W:
        for i in range(60):
            W.corpos[i * 100].pop('largura_pe')
        ap.indexar()
        r = ap.comparar('c07/0', corpo(700, 3, comprimento_mao=None, largura_pe=None), dict(comprimento_mao='sem dedos'))
        x = r['medidas']['comprimento_mao']
        assert x['estado'] == 'inconclusivo' and x['motivo'] == 'a origem tem esta medida e a sua malha não: sem dedos' and x['valor'] is None
        assert r['medidas']['largura_pe']['estado'] == 'ausente' and r['partes']['mao']['inconclusivas'] == ['comprimento_mao'] and r['partes']['pe']['ausentes'] == ['largura_pe'] and r['partes']['pe']['estado'] != 'inconclusivo'
        r = ap.comparar('c07/0', {k: v for k, v in W.corpos[700].items() if k in ('comprimento_mao', 'largura_mao', 'comprimento_pe')})
        assert 'sem régua' in r['medidas']['comprimento_mao']['motivo'], 'duas regiões não dizem o tamanho do corpo'


def teste_numero_ruim_vira_lacuna():
    m, l = ap._limpo(dict(medidas=dict(a=1.23456789, b=float('nan'), c=None, d=np.float64(2)), lacunas=dict(c='sem osso')))
    assert m == dict(a=1.23457, d=2.) and l == dict(b='sem valor finito', c='sem osso')


def teste_retorno_vai_em_json():
    with acervo(45, 1) as W:
        ap.indexar()
        r = ap.avaliar('c07/0', b'1', b'700', ['corpo'])
        assert json.loads(json.dumps(r, allow_nan=False)) == r and W.chamadas[-1] == (700, ['corpo'])
