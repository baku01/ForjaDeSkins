"""O detalhe do visualizador: formato por quadro, valor de clipe dito como tal, unidade e origem, ausência clara e nada gravado."""
import gc
import json
import re
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from forja import catalogo, estudo, projeto, visor, visor_acervo as v
from forja.base import banco

BASE = banco.BANCO.is_file()
INDICE = Path(__file__).resolve().parent.parent / '.cache/referencias/catalogo'


def _pula(motivo):
    raise unittest.SkipTest(motivo)


def _com_jogo(ident='zed/0', clipe='RAW_Run'):
    """O detalhe. Sem a base, os nomes ou o jogo, a prova é pulada."""
    if not BASE:
        _pula('sem lol.sqlite')
    if not all(projeto.hashes(n, baixar=False).is_file() for n in estudo.CLASSES):
        _pula('sem o dicionário de nomes')
    r = v.detalhe(ident, clipe)
    if 'jogo instalado' not in r['fonte']:
        _pula('sem o jogo instalado')
    return r


def _confere(r):
    json.dumps(r, allow_nan=False)
    M = r['metricas']
    assert len({m['id'] for m in M}) == len(M)
    for m in M:
        assert {'id', 'nome', 'grupo', 'unidade', 'valores', 'origem'} <= m.keys(), m['id']
        assert len(m['valores']) == r['total'] and m['unidade'], m['id']
        assert any(x is not None for x in m['valores']), m['id']
        if m['grupo'] in (v.CLIPE, v.CORPO):
            assert len(set(m['valores'])) == 1 and 'repetido em todos os quadros' in m['descricao'], m['id']
    for e in r['eventos']:
        assert e['nome'] and e['grupo'] and (e['fim'] is None or e['fim'] >= e['inicio']), e
        assert e['grupo'] == 'Marcos' or 0 <= e['inicio'], e


def teste_cotovelos_preservam_id_legado():
    class Rig:
        pai = [-1, -1, 0, 1]
        bind = np.repeat(np.eye(4)[None], 4, axis=0)
        bind[:, 0, 3] = [.2, -.2, .6, -.6]

        def __len__(self):
            return len(self.pai)

    C = dict(ombro_l=0, ombro_r=1, cotovelo_l=2, cotovelo_r=3)
    corpo = v.sinais.corpo_em_numeros(Rig(), C, 2., None, [])
    for fonte in (None, 'arquivos do pacote'):
        L = v._em_metricas(dict(medidas=dict(aditivo=0, n=2), corpos=corpo), 'corre', 2, fonte)
        m = next(x for x in L if x['id'] == 'base:corpos:ombros')
        assert m['valores'] == [.6, .6] and m['unidade'] == 'alturas do corpo'
        assert 'cotovelos' in m['nome'] and 'cotovelos' in m['descricao']
        assert 'ombro' not in m['nome'].lower()


def teste_proporcoes_do_indice_sem_emprestar_numeros():
    from forja import acervo_proporcoes as indice, proporcoes

    r = dict(medidas=dict(altura=1.9, comprimento_mao_l=1e-6, osso_ombros=float('nan')),
             lacunas=dict(largura_ombros='sem superfície'), patch='teste', analise='abc')
    avisos = []
    with patch.object(indice, 'ler', side_effect=[None, r]) as ler:
        L, faltam = v._proporcoes('teste/8', 2, avisos)
        ler.assert_called_once_with('teste/8')
        assert not L and len(faltam) == len(proporcoes.CAMPOS) and 'sem registro' in avisos[-1]
        L, faltam = v._proporcoes('teste/7', 3, avisos)
        ler.assert_called_with('teste/7')
    _confere(dict(total=3, metricas=L, eventos=[]))
    assert len(L) == 2 and len(faltam) == len(proporcoes.CAMPOS) - 2
    assert {m['id']: m['motivo'] for m in faltam}['proporcoes:largura_ombros'] == 'sem superfície'
    m = next(m for m in L if m['id'] == 'proporcoes:comprimento_mao_l')
    assert m['valores'] == [1e-6] * 3 and m['unidade'] == 'm'
    assert (m['regiao'], m['lado']) == ('mao', 'e') and 'esquerda' in m['nome']
    assert 'análise abc' in m['origem'] and proporcoes.VERSAO in m['metodo']


def teste_proporcoes_pacote_e_vivo_usam_o_bin_inicial():
    from forja import acervo_proporcoes as indice, proporcoes, visor_render
    arquivos = dict(skl=b'ossos', skn=b'pele', anm=b'pose')
    fonte = SimpleNamespace(bytes=arquivos.__getitem__, fecha=lambda: None)
    pac = SimpleNamespace(fonte=lambda: fonte, base='teste/7', ficha={}, hash='teste')
    ocultas = {v.fm.H('arma')}
    ficha = SimpleNamespace(aspecto=lambda: dict(skl='skl', skn='skn'), esconde=lambda: ocultas)
    cena = SimpleNamespace(E=None, T=[0, 1], campo=None, folha='Run', variantes=[], fps=30,
                           vistas=[{'arma'}, set()])  # nenhum quadro mostra a mão
    v._medir_proporcoes.cache_clear()
    with (patch.object(visor_render, '_abrir', return_value=cena),
          patch.object(v.cor, 'Ficha', return_value=ficha),
          patch.object(v.am, '_pose', return_value=dict(W=cena.T, aditivo=True)),
          patch.object(v.ad, '_ciclo', return_value=False),
          patch.multiple(v, _oficial=lambda *_: None, arquivo_do=lambda *_: 'anm', _fichas=lambda *_: {},
                         Malha=lambda *_: SimpleNamespace(nomes=['mao', 'arma']), _da_malha=lambda *_: ([], []),
                         _efeitos_do_pacote=lambda *_: ([], [])),
          patch.object(v, '_acao_no_pacote', side_effect=ValueError('sem categoria do clipe')),
          patch.object(indice, 'ler') as ler,
          patch.object(proporcoes, 'medir', return_value=dict(medidas=dict(altura=1.2), lacunas={})) as medir):
        for ident in ('mod-abc-teste/7', 'mod-vivo1234-teste/7'):
            r = v._montar_pacote(pac, ident, cena.folha, None, False)
            assert _valores(r, 'proporcoes:') == {'proporcoes:altura': [1.2, 1.2]}
            assert ident in r['metricas'][0]['origem']
            cena.folha, cena.vistas = 'Attack', [{'mao'}, {'arma', 'mao'}]
        medir.assert_called_once_with(b'ossos', b'pele', ('mao',))
        ocultas.clear()
        v._montar_pacote(pac, ident, cena.folha, None, False)
        medir.assert_called_with(b'ossos', b'pele', ('mao', 'arma'))
        arquivos['skn'] = b'outra'
        medir.side_effect = ValueError('malha inválida')
        r = v._montar_pacote(pac, ident, cena.folha, None, False)
        assert not r['metricas'] and 'malha inválida' in r['ausentes'][0]['motivo']
        ler.assert_not_called()
    v._medir_proporcoes.cache_clear()


def teste_corrida_e_magia_do_zed():
    for clipe in ('Run', 'Spell4'):
        r = _com_jogo('zed/0', clipe)
        _confere(r)
        grupos = {m['grupo'] for m in r['metricas']}
        assert {'Superfície', 'Ossos', 'Braços', 'Cadeias', 'Peças', 'Efeitos', v.CLIPE} <= grupos, grupos
        assert not [m['id'] for m in r['metricas'] if m['unidade'] == 'unidade não registrada']
        assert any('nada foi observado no jogo' in a for a in r['avisos'])
        assert not any('não medida' in a or 'não lidos' in a for a in r['avisos']), r['avisos']


def teste_episodio_que_cruza_a_emenda_vira_dois_trechos():
    o = dict(id='x', tipo='extensao', regiao='braco', lado='direito', inicio=28, pico=6, fim=19, intensidade=.4, unidade='razao')
    a, b = v._episodio(o, 31)
    assert (a['inicio'], a['fim'], b['inicio'], b['fim']) == (28, 30, 0, 19)
    assert a['episodio'] == b['episodio'] == 'x' and (a['trecho'], b['trecho']) == (1, 2) and a['pico'] == b['pico'] == 6
    (c,) = v._episodio(o | dict(inicio=3), 31)
    assert (c['inicio'], c['fim']) == (3, 19) and 'trecho' not in c


def teste_todo_episodio_medido_vira_evento():
    """Sem teto e sem tipo escondido: a contagem é a do medidor."""
    _com_jogo()
    visto, antes = [], v.ad._Slot.medir
    v.ad._Slot.medir = lambda s, d: visto.append(antes(s, d)) or visto[-1]
    v._pronto.clear()
    try:
        r = v.detalhe('zed/0', 'RAW_Run')
    finally:
        v.ad._Slot.medir = antes
    O = visto[0]['ocorrencias']
    E = [e for e in r['eventos'] if e['grupo'] == 'Deformação']
    assert {o['id'] for o in O} == {e['episodio'] for e in E} and len(E) == len(O) + sum(o['fim'] < o['inicio'] for o in O) > 1000
    assert {o['tipo'] for o in O} == {e['tipo'] for e in E} and any(e.get('trecho') == 2 for e in E)
    assert all(0 <= e['inicio'] <= e['fim'] <= r['total'] - 1 for e in E)
    assert len({json.dumps(e, sort_keys=True) for e in r['eventos']}) == len(r['eventos'])       # o servidor junta iguais: nenhum pode sumir ali


def teste_giro_do_osso_confere_com_a_pose_do_arquivo():
    """O número que sai é o do ANM: recalculado aqui por outro caminho, com a matriz e não com o quatérnio."""
    from forja import acervo_deformacao as ad, visor_render
    r = _com_jogo()
    z = visor_render._abrir('zed/0', 'RAW_Run')
    assert r['total'] == len(z.T) and abs(r['fps'] - z.fps) < .01
    E, i = z.E, z.E.nomes.index('Head')
    L = lambda W: np.linalg.inv(W[..., E.pai[i], :, :]) @ W[..., i, :, :]
    unitario = lambda A: A[..., :3, :3] / np.linalg.norm(A[..., :3, :3], axis=-2, keepdims=True)
    D = np.swapaxes(unitario(L(np.asarray(E.bind)))[None], -1, -2) @ unitario(L(z.W))
    graus = np.degrees(np.arccos(np.clip((np.trace(D, axis1=1, axis2=2) - 1) / 2, -1, 1)))
    tem = next(m for m in r['metricas'] if m['id'] == 'def:osso:rotacao:Head')
    assert np.allclose(tem['valores'], graus, atol=.1), (tem['valores'][:4], graus[:4])


def teste_posicao_da_mao_em_metros():
    from forja import visor_render
    r = _com_jogo()
    z = visor_render._abrir('zed/0', 'RAW_Run')
    M = {m['id']: m for m in r['metricas']}
    a = np.array([M[f'braco:esquerdo:trajetorias.mao.real.{k}']['valores'] for k in range(3)], float).T
    assert M['braco:esquerdo:trajetorias.mao.real.0']['unidade'] == 'm'
    assert min(np.abs(z.W[:, i, :3, 3] - a).max() for i in range(len(z.E.nomes))) < 1e-3


def teste_mede_a_folha_que_o_servidor_mostra():
    """O servidor escolhe a folha de um clipe composto e pede por ela: aqui ela tem de ser medida, e nenhuma outra."""
    if not BASE:
        _pula('sem lol.sqlite')
    from contextlib import closing, ExitStack
    from forja import acervo_movimento as am
    difere, n = [], 0
    with closing(catalogo._abrir()) as db, ExitStack() as pilha:
        slots = {i: v._slot(db, i) for i in ('zed/0', 'ahri/0', 'leesin/0', 'jinx/0', 'aatrox/0')}
        try:
            projeto.pasta_do_jogo()
        except SystemExit:
            # Sem WAD, só a disponibilidade é simulada. A rota resolve a ficha e o grafo da base.
            fichas = {i: dict(id=i, nome=i, grafo=s['grafo'], indisponivel=None) for i, s in slots.items()}
            pilha.enter_context(patch.object(visor, '_skins', return_value=(fichas, 'teste', [])))
        for ident, slot in slots.items():
            L = am._clipes(db, slot)
            clipes = visor.clipes(ident)['clipes']
            assert clipes and clipes == list(visor._clipes(slot['grafo']).values()), ident
            for c in clipes:
                n += 1
                x, folhas, _ = v._escolher(db, L, c['toca'], None)
                if x['clipe'] != c['toca'] or len(folhas) != 1 or v._escolher(db, L, c['nome'], c['toca'])[0]['clipe'] != c['toca']:
                    difere.append((ident, c['nome'], c['toca'], x['clipe']))
        assert v._escolher(db, am._clipes(db, v._slot(db, 'zed/0')), 'Run', None)[0]['clipe'] == 'RAW_Run'
    assert n > 200 and not difere, difere[:8]


def teste_rota_do_servidor_leva_o_detalhe():
    r = _com_jogo()
    d = visor.detalhe('zed/0', 'Run')
    assert not [a for a in d['avisos'] if a.startswith('visor_acervo')], d['avisos']
    assert {m['id'] for m in r['metricas']} <= {m['id'] for m in d['metricas']}
    assert sum(e['grupo'] == 'Deformação' for e in d['eventos']) == sum(e['grupo'] == 'Deformação' for e in r['eventos'])


def teste_pedido_errado_vira_frase():
    if not BASE:
        _pula('sem lol.sqlite')
    for args, trecho in ((('zed', 'Run'), 'personagem/número'), (('zed/999999', 'Run'), 'ausente'), (('zed/0', 'NaoExiste'), 'NaoExiste'), (('zed/0', 'Run', 'Spell4'), 'não é folha')):
        try:
            v.detalhe(*args)
        except ValueError as e:
            assert trecho in str(e), e
        else:
            raise AssertionError(args)


def teste_sem_o_jogo_sobra_a_base_e_o_aviso():
    if not BASE:
        _pula('sem lol.sqlite')
    antes = v.ad._Slot
    v._pronto.clear()
    v.ad._Slot = lambda *a: (_ for _ in ()).throw(OSError('sem o WAD local'))
    try:
        r = v.detalhe('zed/0', 'RAW_Run')
    finally:
        v.ad._Slot = antes
        v._pronto.clear()
    assert any('sem o WAD local' in a for a in r['avisos']) and 'jogo instalado' not in r['fonte']
    assert not [m for m in r['metricas'] if m['id'].startswith(('def:', 'braco:', 'peca:'))] and any(m['grupo'] == v.CLIPE for m in r['metricas'])


def teste_malha_pesada_nao_e_medida_na_hora():
    _com_jogo()
    antes, v.CARGA = v.CARGA, 100_000                                   # abaixo dos 8 mil triângulos x 31 quadros; contar submalhas em vez de triângulos passaria
    v._pronto.clear()
    try:
        r = v.detalhe('zed/0', 'RAW_Run')
    finally:
        v.CARGA = antes
        v._pronto.clear()
    aviso = next(a for a in r['avisos'] if 'pele não medida na hora' in a)
    assert int(re.search(r'(\d+) triângulos', aviso)[1]) > 5000, aviso
    assert not any(m['id'].startswith('def:') for m in r['metricas'])


def teste_medida_de_outro_esqueleto_nao_entra():
    class Banco:
        def execute(self, *_):
            return self

        def fetchone(self):
            return dict(skl='outro', ch='x', skin=1, fps=30.)
    avisos = []
    assert v._da_base(Banco(), dict(skl='este', ch='x'), dict(conteudo='c', tique=None), 5, avisos) == [] and 'omitidas' in avisos[0]


def teste_nao_grava_na_base_nem_no_indice():
    if not BASE:
        _pula('sem lol.sqlite')
    foto = lambda: {str(f): (f.stat().st_size, f.stat().st_mtime_ns) for f in [*banco.BANCO.parent.glob('*'), *INDICE.glob('*')] if f.suffix != '.sqlite-shm'}      # a trava do SQLite muda até em leitura, se outro processo tem a base aberta
    v._pronto.clear()
    antes = foto()
    v.detalhe('zed/0', 'Spell4')
    assert foto() == antes


# ------------------------------------------------------------------ skin de um .fantome
def _pacote(base='zed/0', trocas=None, ident='mod-teste-zed/0', hash_='0123456789abcdef'):
    """Um pacote no contrato de `visor_pacote`: o WAD instalado com `trocas` ({hash: bytes}) por cima. Conta quantas fontes ficaram abertas."""
    from forja import formatos as fm
    from forja.base import cor
    from forja.estudo import campeoes
    from forja.referencias.busca import resolver
    trocas, abertas = trocas or {}, []

    class Fonte(cor.DoJogo):
        def bytes(self, x):
            h = x if isinstance(x, int) else fm.hash_caminho(x.lower())
            return trocas[h] if h in trocas else super().bytes(x)

        def tem(self, x):
            return (x if isinstance(x, int) else fm.hash_caminho(x.lower())) in trocas or super().tem(x)

        def fecha(self):
            abertas.remove(self)
            super().fecha()

    def fonte():
        abertas.append(Fonte(campeoes()[resolver(base)['wad']]))
        return abertas[-1]
    return SimpleNamespace(base=base, hash=hash_, ficha=dict(id=ident, base=base, nome='Skin de teste'), fonte=fonte, abertas=abertas, ident=ident)


@contextmanager
def _importado(pac):
    """`visor_pacote` com só este pacote aberto: `visor_render._abrir` e `detalhe` o acham por ele."""
    import forja
    modulo = ModuleType('forja.visor_pacote')
    modulo.obter = lambda i: pac if pac and i == pac.ident else None
    with patch.dict(sys.modules, {'forja.visor_pacote': modulo}), patch.object(forja, 'visor_pacote', modulo, create=True):
        yield


def _detalhe_do_pacote(pac, clipe='RAW_Run'):
    v._pronto.clear()
    with _importado(pac):
        r = v.detalhe(pac.ident, clipe)
    v._pronto.clear()
    from forja import visor_render
    visor_render._aberto_do_pacote.cache_clear()                        # a cena guardada segura a fonte dela; a do detalhe já tem de estar fechada
    gc.collect()
    assert not pac.abertas, 'fonte do pacote ficou aberta'
    _confere(r)
    return r


def _valores(r, *prefixos):
    return {m['id']: m['valores'] for m in r['metricas'] if m['id'].startswith(prefixos)}


def teste_pacote_sem_mudanca_mede_igual_a_oficial_e_diz_isso():
    """O caminho do pacote é outro, a conta é a mesma: sem trocar nada, os números têm de ser os da skin oficial."""
    oficial = _com_jogo()
    r = _detalhe_do_pacote(_pacote())
    a, b = (_valores(x, 'def:', 'braco:', 'peca:') for x in (oficial, r))
    difere = [k for k in a if k not in b or not np.allclose(np.array(a[k], float), np.array(b[k], float), rtol=1e-4, atol=2e-3, equal_nan=True)]      # o acervo arredonda o ritmo do grafo a 0,001 quadro/s
    assert a.keys() == b.keys() and len(a) > 500 and not difere, (len(a), len(b), difere[:5])
    assert _valores(oficial, 'vfx:') .keys() >= {'vfx:vivos'} and _valores(r, 'vfx:vivos') == _valores(oficial, 'vfx:vivos')
    assert (r['id'], r['base'], r['pacote']) == ('mod-teste-zed/0', 'zed/0', True)
    assert all('Malha: igual ao jogo; esqueleto: igual ao jogo; animação: igual ao jogo' in m['origem'] for m in r['metricas'] if m['id'].startswith('def:'))


def teste_metodo_e_o_mesmo_na_oficial_e_no_pacote():
    """A comparação casa os dois lados pelo método. A procedência fica só na origem, que continua inteira."""
    oficial = _com_jogo()
    r = _detalhe_do_pacote(_pacote())
    a, b = ({m['id']: m for m in x['metricas'] if m['id'].startswith(('def:', 'braco:', 'peca:'))} for x in (oficial, r))
    assert a.keys() == b.keys() and len(a) > 500
    for k in a:
        assert a[k]['metodo'] == b[k]['metodo'] == a[k]['origem'], k
        assert b[k]['origem'].startswith(b[k]['metodo'] + '. ') and 'Malha: ' in b[k]['origem'] and 'Malha: ' not in b[k]['metodo'], k
    assert {m['metodo'] for m in a.values()} == {'medido do ANM e da malha (deformacoes.medir)', 'medido do ANM (deformacoes.bracos)', 'BIN da skin e eventos do grafo'}


def teste_medidas_de_clipe_do_pacote_seguem_a_conta_da_base():
    """Sem trocar nada, refazer a conta tem de dar o que a extração gravou: é a prova de que o número do pacote se compara com o das oficiais."""
    _com_jogo()
    for clipe in ('RAW_Run', 'Spell4'):
        v._pronto.clear()
        oficial = v.detalhe('zed/0', clipe)
        assert any(m['origem'].startswith('base: medidas') for m in oficial['metricas'])
        r = _detalhe_do_pacote(_pacote(), clipe)
        a, b = (_valores(x, 'base:') for x in (oficial, r))
        falta = {k for k in a.keys() - b.keys()} - {'base:medidas:galope', 'base:medidas:ritmos'}
        difere = [(k, a[k][0], b[k][0]) for k in a.keys() & b.keys() if not np.isclose(a[k][0], b[k][0], rtol=2e-3, atol=2e-3)]
        assert len(a) > 150 and not falta and not difere, (len(a), sorted(falta)[:8], difere[:8])
        assert {k.split(':')[1] for k in b} == {'medidas', 'tempos', 'cadeias', 'corpos'}
        assert {'base:medidas:galope', 'base:medidas:ritmos'} <= {x['id'] for x in r['ausentes']} and not {x['id'] for x in r['ausentes']} & b.keys()
        assert {m['id']: m['unidade'] for m in oficial['metricas'] if m['id'] in b} == {m['id']: m['unidade'] for m in r['metricas'] if m['id'] in a}
    assert any(e['nome'] == 'Batida' and 'próprio pacote' in e['descricao'] for e in r['eventos'])


def teste_posto_e_o_de_parecidos():
    """Mesmas medidas e mesmos postos que `./f base parecidos` usa; nas outras tabelas não há posto."""
    _com_jogo()
    from forja.base import consulta
    linha = consulta._linhas('zed/0', 'RAW_Run')[0]
    usa = {k for K in consulta.TEMAS.values() for k in K if isinstance(linha.get(k), (int, float)) and k in consulta._faixas()['corre']['medidas']}
    for r in (v.detalhe('zed/0', 'RAW_Run'), _detalhe_do_pacote(_pacote())):
        M = {m['id'].split(':')[2]: m for m in r['metricas'] if m['id'].startswith('base:medidas:')}
        assert all({'posto', 'tema', 'categoria'} <= m.keys() and m['categoria'] == 'corre' for m in M.values())
        assert {k for k, m in M.items() if m['tema'] and m['posto'] is not None} == usa and len(usa) == 46, len(usa)
        for k in usa:
            assert abs(M[k]['posto'] - consulta._p('corre', k, linha[k])[3]) < .5 and M[k]['tema'] in consulta.TEMAS, k
        assert all(m['posto'] is None or 0 <= m['posto'] <= 100 for m in M.values()) and M['juntas']['posto'] is None and M['juntas']['tema'] == ''
        assert not [m['id'] for m in r['metricas'] if 'posto' in m and not m['id'].startswith('base:medidas:')]


def teste_sem_faixa_nao_ha_posto():
    if not BASE:
        _pula('sem lol.sqlite')
    m = dict(aditivo=0, n=31, vel=50.)
    assert v._posicoes(m, 'corre')['vel']['posto'] is not None
    for x, cat in ((m, 'acao_que_nao_existe'), (m | dict(aditivo=1), 'corre'), (m | dict(n=5), 'corre')):
        assert v._posicoes(x, cat)['vel'] == dict(posto=None, tema='Ritmo', categoria=cat)
    with patch.object(v.consulta, '_faixas', side_effect=FileNotFoundError):
        assert v._posicoes(m, 'corre')['vel']['posto'] is None


def teste_oficial_medida_em_outro_esqueleto_e_refeita_no_dela():
    """A base guarda cada ANM uma vez, num esqueleto só. Nas outras skins a conta é feita na hora, e diz isso."""
    _com_jogo()
    from contextlib import closing
    with closing(catalogo._abrir()) as db:
        x = db.execute("""select s.ch, s.skin, c.clipe from skins s join clipes c on c.grafo=s.grafo join anms a on a.anm=c.anm join medidas m on m.conteudo=a.conteudo
                          where s.ch='zed' and s.chroma=0 and s.skn is not null and m.skl<>s.skl and c.categoria='corre' and m.aditivo=0 order by s.skin, c.clipe limit 1""").fetchone()
    r = v.detalhe(f"{x['ch']}/{x['skin']}", x['clipe'], superficie=False)
    _confere(r)
    M = [m for m in r['metricas'] if m['id'].startswith('base:')]
    assert len(M) > 150 and all(m['origem'].startswith('medido agora nos arquivos desta skin') for m in M), r['avisos']


def teste_grafo_herdado_vem_do_bin_da_skin():
    """DJ Sona toca o grafo da SonaDJGenre01: a base não diz, o BIN diz. Tem de ser o mesmo que o servidor mostra, e a pose e as medidas são as da DJ Sona."""
    _com_jogo()
    from contextlib import closing
    servidor = visor._skins()[0]
    with closing(catalogo._abrir()) as db:
        vazias = [f"{x['ch']}/{x['skin']}" for x in db.execute('select ch,skin from skins where grafo is null and tem_malha=1')]
        dela = {i: v._slot(db, i) for i in vazias[::5] + ['sona/6', 'zed/0']}
        sem_prova = dict(db.execute("select * from skins where ch='sona' and skin=6").fetchone(), skin=999)
        assert v._grafo_herdado(db, sem_prova) is None
    assert dela['sona/6']['grafo'] == 'sonadjgenre01/6' and 'grafo_herdado' not in dela['zed/0']
    assert not [i for i, x in dela.items() if i in servidor and servidor[i]['grafo'] != x['grafo']]
    toca = next(c['toca'] for c in visor.clipes('sona/6')['clipes'] if c['nome'] == 'Run')
    r = v.detalhe('sona/6', toca, superficie=False)
    _confere(r)
    assert any('grafo de sonadjgenre01/6' in a for a in r['avisos'])
    M = [m for m in r['metricas'] if m['id'].startswith('base:')]
    assert len(M) > 150 and all(m['origem'].startswith('medido agora nos arquivos desta skin') for m in M)


def teste_clone_com_o_mesmo_esqueleto_nao_recebe_a_medida_do_dono():
    _com_jogo()
    toca = next(c['toca'] for c in visor.clipes('monkeykingclone/0')['clipes'] if c['nome'] == 'Run')
    r = v.detalhe('monkeykingclone/0', toca, superficie=False)
    assert not [m['id'] for m in r['metricas'] if m['origem'].startswith('base:')] and any(m['id'].startswith('base:cadeias:') for m in r['metricas']), r['avisos']


def teste_pacote_nunca_traz_medida_da_base():
    _com_jogo()
    r = _detalhe_do_pacote(_pacote())
    assert not [m['id'] for m in r['metricas'] if 'base:' in m['origem'] or m['id'].startswith('base:') and 'arquivos do pacote' not in m['origem']]
    assert not [e for e in r['eventos'] if 'base' in (e.get('descricao') or '')] and any('não vale para esta' in a for a in r['avisos'])
    antes = v.banco.consultar

    def so_o_campeao(q, *a):
        assert 'medidas' not in q and 'tempos' not in q and 'cadeias' not in q and 'corpos' not in q, q
        return antes(q, *a)
    from forja import catalogo as c
    from forja import linha_vfx
    with patch.object(c, '_abrir', side_effect=AssertionError('o pacote abriu a base')), patch.object(linha_vfx, '_emprestar', side_effect=AssertionError('completou com o índice da Riot')), patch.object(v.banco, 'consultar', so_o_campeao):
        _detalhe_do_pacote(_pacote())


def teste_pacote_mede_a_animacao_dele():
    """Troca o ANM da corrida pelo de outro clipe: o número muda, e a origem diz que o arquivo é do pacote."""
    oficial = _com_jogo()
    from forja import visor_render
    p = _pacote()
    with _importado(p):
        corre, magia = (visor_render._abrir(p.ident, c) for c in ('RAW_Run', 'Spell4'))
    f = p.fonte()
    outro = f.bytes(visor_render.arquivo_do(magia.campo))
    f.fecha()
    x = visor_render.arquivo_do(corre.campo)
    from forja import formatos as fm
    r = _detalhe_do_pacote(_pacote(hash_='outro', trocas={x if isinstance(x, int) else fm.hash_caminho(x.lower()): outro}))
    assert r['total'] == len(magia.T) != oficial['total']
    assert _valores(r, 'base:medidas:vel')['base:medidas:vel'][0] != _valores(oficial, 'base:medidas:vel')['base:medidas:vel'][0]
    assert all('animação: do pacote' in m['origem'] and 'Malha: igual ao jogo' in m['origem'] for m in r['metricas'] if m['id'].startswith('def:'))


def teste_pacote_descartado_ou_desconhecido_e_erro():
    v._pronto['mod-x-zed/0', 'run', None, True] = dict(velho=True)
    try:
        with _importado(None):
            v.detalhe('mod-x-zed/0', 'Run')
    except ValueError as e:
        assert 'não importado' in str(e)
    else:
        raise AssertionError('respondeu por um pacote que não existe')
    finally:
        v._pronto.clear()


def teste_fantome_real_do_dono():
    """O pacote da raiz, se estiver aqui, pelo `visor_pacote` e pelo `visor_render` de verdade. Lê em memória e não grava nada."""
    from forja import visor_pacote
    achados = sorted(Path(__file__).resolve().parent.parent.glob('*.fantome'))
    if not achados:
        _pula('sem .fantome na raiz')
    _com_jogo()
    try:
        skins = visor_pacote.importar(achados[0].read_bytes(), achados[0].name)['skins']
        assert skins
        for x in skins:
            v._pronto.clear()
            r = v.detalhe(x['id'], 'Spell3')
            _confere(r)
            assert r['id'] == x['id'] and r['base'] == x['base'] and not [m for m in r['metricas'] if 'base:' in m['origem']]
            oficial = v.detalhe(x['base'], 'Spell3', folha=None)
            a, b = _valores(r, 'def:superficie'), _valores(oficial, 'def:superficie')
            assert a and a != b, r['avisos']
            assert all('Malha: do pacote' in m['origem'] for m in r['metricas'] if m['id'].startswith('def:')), r['avisos']
            print('  ', x['id'], r['folha'], r['total'], len(r['metricas']), len(r['eventos']), *(a[:230] for a in r['avisos']), sep='\n   ')
    finally:
        visor_pacote.limpar()
        v._pronto.clear()


if __name__ == '__main__':
    import teste_base
    sys.exit(sum(teste_base.uma(n[6:], f).startswith('REPROVADO') for n, f in list(globals().items()) if n.startswith('teste_')))
