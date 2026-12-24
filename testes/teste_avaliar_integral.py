"""Provas sintéticas da avaliação 2x2, sem banco nem índice real. Rode python -B -m testes.teste_avaliar_integral."""
import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from forja import catalogo as c
from forja.catalogo_termos import _nominais, traduzir
from testes import avaliar_integral as ai
from testes import teste_inventario_integral as inv


def _erro(funcao, trecho):
    try:
        funcao()
    except (ValueError, sqlite3.Error) as e:
        assert trecho in str(e), e
    else:
        raise AssertionError('aceitou: esperava ' + trecho)


def teste_pedidos_entendidos_e_reserva_separada():
    lista = ai.pedidos()
    assert len({p.nome for p in lista}) == len(lista)
    calibrados = set(ai.a.CONSULTAS) | {x.consulta for x in ai.a.CASOS}
    reserva = [p for p in lista if p.grupo == 'reserva']
    for p in lista:
        f = p.filtros
        t = traduzir(p.texto, **{k: f[k] for k in ('localizacao', 'implementacao', 'excluir', 'acao', 'modo') if k in f})
        assert not t['nao_resolvidos'], (p.nome, t['nao_resolvidos'])
    assert not calibrados & {p.texto for p in reserva}
    assert {p.tipo for p in reserva} == {'positivo', 'analogia', 'restricao', 'negativo', 'ausente'}
    assert {p.fase for p in reserva} >= {'run', 'attack', 'idle', 'spell'} and any(p.funcao for p in reserva)
    assert len({p.familia for p in reserva}) >= 7


def teste_violacoes_e_desconhecido_nao_e_negativo():
    p = next(p for p in ai.pedidos() if p.nome == 'reserva rabo')
    bom = dict(id='ahri/0', parte='Main_Tail1', implementacao='esqueleto', evidencia=dict(acao='run', localizacao='quadril'))
    ignoto = dict(bom, id='outro/0', parte='X')
    jaqueta = dict(bom, id='zed/31', parte='C_JacketTail1')
    m = ai.medir(p, dict(candidatos=[ignoto, bom, jaqueta], ms=1), 8)
    assert [j['rotulo'] for j in m['julgamentos']] == ['desconhecido', 'positivo', 'negativo']
    assert m['rr'] == .5 and [x['id'] for x in m['violacoes']] == ['zed/31']
    assert m['diversidade_campeao'] == 1
    p = next(p for p in ai.pedidos() if p.nome == 'reserva tentáculos sem vfx')
    r = ai.violacoes(p, [dict(id='a/0', implementacao='vfx', facetas=['vfx', 'tentaculo']), dict(id='b/0', facetas=['tentaculo'])])
    assert r == [dict(id='a/0', parte=None, motivos=['exclusao'])]


def teste_variante_da_acao_e_conferida():
    pedido = ai.Pedido('v', 'reserva', 'cauda', 'cauda', 'attack1', filtros=dict(acao='attack1'))
    c = lambda acao: dict(id='a/0', parte='Tail', evidencia=dict(acao=acao, categoria='ataque'))
    assert ai.violacoes(pedido, [c('Attack1'), c('attack1_to_idle')]) == []
    assert [x['motivos'] for x in ai.violacoes(pedido, [c('Attack2')])] == [['variante']]


def teste_reserva_independente_fora_da_calibracao():
    lista = ai.pedidos()
    fora = [p for p in lista if p.grupo == 'independente']
    calibradas = {'tentaculo', 'capa', 'cabelo', 'cauda', 'asa', 'tecido', 'faixa', 'garra', 'chifre', 'mandibula', 'fumaca'}
    campeoes = {x.split('/')[0] for v in ai.a.CONSULTAS.values() for x in v}
    assert {p.familia for p in fora} == set(ai.INDEPENDENTES) and len(ai.INDEPENDENTES) == 3 and not calibradas & set(ai.INDEPENDENTES)
    assert not {p.texto for p in fora} & ({x.consulta for x in ai.a.CASOS} | set(ai.a.CONSULTAS))
    for p in fora:
        assert p.fase == p.filtros['acao'] and len(p.alvos) >= 2 and not campeoes & {x.split('/')[0] for x in p.alvos}, p
        assert set(p.filtros) == {'implementacao', 'acao'} and '/' not in p.texto + ''.join(p.filtros.values())   # ID só julga
        t = traduzir(p.texto)
        assert not t['nao_resolvidos'], (p.nome, t)
        for ref, partes in p.caso.positivos.items():
            for parte in partes.split():
                nominais = _nominais(parte)
                assert p.familia in nominais and not calibradas & nominais, (parte, nominais)


def teste_funcao_nao_comprovada_nao_e_desconhecido():
    p = next(p for p in ai.pedidos() if p.nome == 'reserva cauda ondulante')
    x = dict(id='ahri/0', parte='Main_Tail1', implementacao='esqueleto', evidencia=dict(acao='run', localizacao='quadril'))
    m = ai.medir(p, dict(candidatos=[x, dict(x, id='outro/0', parte='X'), dict(x, id='zed/31', parte='C_JacketTail1')], ms=1), 8)
    assert [j['rotulo'] for j in m['julgamentos']] == ['funcao_nao_comprovada', 'desconhecido', 'negativo']
    assert m['funcao_nao_comprovada'] == 1 and m['rr'] is None


def _item(nome, grupo, rr, positivos=(), violacoes=(), diversidade=1.):
    return dict(nome=nome, grupo=grupo, rr=rr, ndcg=rr, recall=rr, precisao_minima=rr, positivos=list(positivos),
                violacoes=list(violacoes), diversidade_campeao=diversidade, diversidade_familia=diversidade,
                cobertura=1, ms=1, bytes=1, ids=list(positivos), retornados=1, julgados=1, desconhecidos=0, acertos=1,
                alvos=1, preenchimento=1, abstencao=None, familia='f', fase='', funcao='', tipo='positivo')


def _fora(rr, **troca):
    return [_item('i ' + f, 'independente', troca.get(f, rr), [f + '/0']) | dict(familia=f) for f in ai.INDEPENDENTES]


def teste_criterio_de_promocao():
    antes = [_item('e', 'controle', 1, ['a/0']), _item('r', 'reserva', .5, ['b/0'])]
    melhor = [antes[0], _item('r', 'reserva', 1, ['b/0'])]

    def decidir(depois_b, depois_d=None, fora=None, **troca):
        v = dict(A=antes, B=depois_b, C=antes, D=depois_b if depois_d is None else depois_d) | troca
        fora = _fora(1) if fora is None else fora
        v = {k: x + (fora if k in 'BD' else _fora(.5)) for k, x in v.items()}
        return ai.promover(dict(livre=v, constante=v))

    assert decidir(melhor) == dict(decisao='promover', motivos=[])
    assert decidir(melhor, antes)['decisao'] == 'promover'          # ganho em um par basta
    for depois, motivo in (
            (antes, 'nenhum ganho estrito'),
            ([_item('e', 'controle', 1, []), melhor[1]], 'perdeu positivo'),
            ([antes[0], _item('r', 'reserva', 1, ['b/0'], violacoes=[1])], 'violações'),
            ([antes[0], _item('r', 'reserva', .25, ['b/0'])], 'mrr da reserva caiu'),
            ([antes[0], _item('r', 'reserva', 1, ['b/0'], diversidade=.5)], 'diversidade_campeao caiu'),
            ([antes[0], _item('r', 'reserva', None)], 'inconclusivo')):
        for r in (decidir(depois), decidir(melhor, depois)):
            assert r['decisao'] == 'manter' or motivo == 'nenhum ganho estrito', (motivo, r)
        r = decidir(depois)
        assert r['decisao'] == 'manter' and any(motivo in m for m in r['motivos']), (motivo, r)
    assert ai.promover({})['decisao'] == 'manter'
    for fora, motivo in (
            (_fora(.5), 'ganho estrito de MRR ou nDCG nas famílias independentes'),     # sinônimos melhoram, o resto não
            (_fora(1, espinho=.25), 'mrr da família espinho caiu')):                    # a média independente sobe, uma família cai
        r = decidir(melhor, fora=fora)
        assert r['decisao'] == 'manter' and any(motivo in m for m in r['motivos']), (motivo, r)
    so_duas = {k: (antes if k in 'AC' else melhor) + _fora(.5 if k in 'AC' else 1)[:2] for k in 'ABCD'}
    r = ai.promover(dict(livre=so_duas, constante=so_duas))
    assert r['decisao'] == 'manter' and any('sem as famílias independentes' in m for m in r['motivos']), r
    # Cinco retornos viram um: a cobertura de julgados sobe de 40% a 100%, o resto se perde.
    cinco = _item('r', 'reserva', .5, ['b/0']) | dict(recall=1., retornados=5, julgados=2, desconhecidos=3, preenchimento=5 / 8)
    um = _item('r', 'reserva', 1, ['b/0']) | dict(recall=.5, retornados=1, julgados=1, desconhecidos=0, preenchimento=1 / 8)
    r = decidir([antes[0], um], A=[antes[0], cinco], C=[antes[0], cinco])
    assert r['decisao'] == 'manter', r
    for motivo in ('recall da reserva caiu', 'preenchimento caiu'):
        assert any(motivo in m for m in r['motivos']), (motivo, r)
    q = ai.comparar(antes, melhor)
    assert [x['efeito'] for x in q] == ['igual', 'ganho'] and q[1]['delta']['rr'] == .5


def _indice(pasta, nome, skins, versao):
    p = Path(pasta) / nome
    with closing(sqlite3.connect(p)) as db, db:
        db.execute('create table detalhe(id text, acao text, chave text, dados text)')
        db.execute('create table elos(ch,skin,cadeia,categoria,linha)')
        db.executemany('insert into detalhe values(?,?,?,?)', [(s, '', versao + 'x', '[]') for s in skins])
    return p


def _banco(pasta):
    p = Path(pasta) / 'banco.sqlite'
    with closing(sqlite3.connect(p)) as db, db:
        db.execute('create table meta(chave,valor)')
        db.execute("insert into meta values('patch','p1')")
    return lambda: sqlite3.connect(p.as_uri() + '?mode=ro', uri=True)


def teste_ganho_so_de_recall_na_reserva_nao_promove():
    antes = [_item('e', 'controle', 1, ['a/0']), _item('r', 'reserva', .5, ['b/0'])]

    def decidir(**ganho):
        depois = [antes[0], antes[1] | ganho]
        v = {k: (antes + _fora(.5)) if k in 'AC' else (depois + _fora(1)) for k in 'ABCD'}      # fora da reserva há ganho
        return ai.promover(dict(livre=v, constante=v))

    r = decidir(recall=1.)
    assert r == dict(decisao='manter', motivos=['inconclusivo: nenhum ganho estrito de MRR ou nDCG na reserva']), r
    for metrica in ('rr', 'ndcg'):                                                              # controle: um dos dois basta
        r = decidir(**{metrica: 1.})
        assert r == dict(decisao='promover', motivos=[]), (metrica, r)


def teste_troca_de_indice_so_leitura_universo_e_restauracao():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d).resolve()
        origem = _indice(d, 'um.sqlite', ['a/0', 'b/1'], 'v1:')
        antes = origem.read_bytes()
        copia = d / 'copia.sqlite'
        assert ai.congelar(origem, copia) and origem.read_bytes() == antes
        _erro(lambda: ai.congelar(origem, d / 'z.sqlite', '0' * 64), 'mudou')
        _erro(lambda: ai.congelar(d / 'nao.sqlite', d / 'z.sqlite'), 'ausente')
        info = ai.descrever(copia)
        assert info['versao'] == 'v1:' and info['skins'] == {('a', 0), ('b', 1)}
        originais = c._indice, c._versao, c._itens
        falsos = lambda *args: iter([('a', 0, 'x'), ('b', 1, 'y'), ('z', 2, 'w')])
        abrir = _banco(d)
        with patch.object(c, '_itens', falsos):
            with ai.abrir_com(copia, 'v1:', {('b', 1)}), closing(abrir()) as db:
                assert c._indice(db) == 'p1' and c._versao() == 'v1:'
                assert db.execute('select count(*) from idx.detalhe').fetchone()[0] == 2
                assert [x[0] for x in c._itens(db)] == ['b']
                _erro(lambda: db.execute('delete from idx.detalhe'), 'readonly')
            assert c._itens is falsos
        assert (c._indice, c._versao, c._itens) == originais


def teste_quatro_bracos_com_motor_falso():
    pedido = ai.Pedido('r', 'reserva', 'rabo', 'cauda', alvos=('a/0',))
    fora = [ai.Pedido('i ' + f, 'independente', f, f, alvos=('a/0',)) for f in ai.INDEPENDENTES]
    chamadas, lidos = [], []

    def buscar(texto, *, ranking='atual', objetivo='movimento', top=8, enriquecido=True, **filtros):
        assert not filtros, filtros
        with closing(c._abrir()) as db:
            c._indice(db)
            lidos.append(ai._sha(next(r[2] for r in db.execute('pragma database_list') if r[1] == 'idx')))
            ids = sorted(r[0] for r in db.execute('select id from idx.detalhe where chave like ?', (c._versao() + '%',)))
        chamadas.append((ranking, c._versao(), objetivo))
        ids.sort(key=lambda i: i != 'a/0' if ranking == 'novo' else i == 'a/0')
        return dict(ms=1, candidatos=[dict(id=i, parte='p', implementacao='esqueleto') for i in ids])

    with tempfile.TemporaryDirectory() as d:
        d = Path(d).resolve()
        (d / 'antes').mkdir()
        atual = _indice(d / 'antes', 'indice.sqlite', ['a/0', 'b/0'], 'v1:')
        (d / 'antes/manifesto.sha256').write_text(f'{ai._sha(atual)}  antes/indice.sqlite\n')
        ampliado = _indice(d, 'dois.sqlite', ['a/0', 'b/0', 'n/0'], 'v2:')
        with patch.object(c, '_abrir', _banco(d)), patch.object(c, 'cobertura', return_value={}), patch.object(ai, 'ANTES', d / 'antes'):
            with patch.object(c, 'buscar', buscar):
                r = ai.avaliar(ampliado, atual, d / 'saida', repeticoes=1, lista=[pedido, *fora])
                assert chamadas[0] == ('atual', 'v1:', 'movimento') and lidos[0] == ai._sha(atual)    # A: ranking antigo, índice congelado
                solto = ai.avaliar(ampliado, ampliado, d / 'solto', lista=[pedido, *fora])             # A fora do manifesto não decide
                assert solto['decisao']['decisao'] == 'manter' and 'congelado' in solto['decisao']['motivos'][-1]
                del chamadas[24:]
            with patch.object(c, 'buscar', lambda texto, top=8: None):     # motor sem o contrato: para antes de medir
                _erro(lambda: ai.avaliar(ampliado, atual, d / 'x', lista=[pedido]), 'ranking')
            assert not (d / 'x').exists()
        diag = json.loads((d / 'saida/diagnostico.json').read_text())
    assert json.dumps(diag['criterio']) == json.dumps(ai.CRITERIO) and diag['atual_congelado']
    assert set(r['bracos']['livre']['A']['independente_por_familia']) == set(ai.INDEPENDENTES)
    assert set(r['contraste_cobertura']['constante']) == {'C-A', 'D-B'} and 'independente arma' in r['contraste_cobertura']['livre']['D-B']
    assert set(chamadas) == {('atual', 'v1:', 'movimento'), ('novo', 'v1:', 'movimento'),
                             ('atual', 'v2:', 'movimento'), ('novo', 'v2:', 'movimento')}
    assert diag['universo'] == dict(constante=2, acoes_constantes=0, so_atual=[], so_ampliado=['n/0'])
    assert diag['itens']['livre']['C'][0]['ids'] == ['b/0', 'n/0', 'a/0']
    assert diag['itens']['constante']['C'][0]['ids'] == ['b/0', 'a/0']
    assert diag['itens']['livre']['B'][0]['rr'] == 1 and r['decisao']['decisao'] == 'promover'
    # o índice atual cabe no universo comum: A e B não repetem. O ampliado tem skin a mais: C e D rodam duas vezes.
    assert diag['constante_reaproveitada'] == ['A', 'B'] and len(chamadas) == 24 and diag['repeticoes'] == 1, (diag['constante_reaproveitada'], chamadas)
    assert diag['itens']['constante']['B'] == diag['itens']['livre']['B']
    assert r['efeitos']['livre']['B-A']['ganho'] == ['r', *(p.nome for p in fora)]


def teste_universo_de_acoes_constante_quando_o_indice_ganha_acao():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d).resolve()

        def indice(nome, acoes):
            p = _indice(d, nome, ['a/0'], 'v1:')
            with closing(sqlite3.connect(p)) as db, db:
                db.executemany('insert into detalhe values(?,?,?,?)', [('a/0', x, 'v1:' + x, '[]') for x in acoes])
            return p

        atual, maior = indice('um.sqlite', ['run']), indice('dois.sqlite', ['run', 'attack1'])
        comuns = ai.descrever(atual)['acoes'] & ai.descrever(maior)['acoes']
        assert comuns == {('a', 0, 'corre')}
        leituras = [('a', 0, 'p', 'esqueleto', dict(acao=x), 'SKL/SKN') for x in ('run', 'attack1')] + \
                   [('a', 0, 'm', 'malha', {}, 'cores.submeshes')]
        with patch.object(c, '_itens', lambda *args: iter(leituras)):
            fora = set()
            with ai.abrir_com(maior, 'v1:', observar=({('a', 0)}, fora, comuns)):
                assert len(list(c._itens(None))) == 3
            assert fora == {('a', 0, 'ataque')}
            with ai.abrir_com(maior, 'v1:', {('a', 0)}, acoes=comuns):
                assert [x[2:5:2] for x in c._itens(None)] == [('p', dict(acao='run')), ('m', {})]


def teste_motor_real_quatro_bracos_copias_hash_e_disco():
    """`buscar` de verdade, nos dois rankings, sobre índices pequenos em pasta temporária. O banco é sintético."""
    pedido = ai.Pedido('r', 'reserva', 'tentaculo', 'tentaculo', alvos=('a/0',))
    with inv.mundo() as raiz:
        def indice(nome, refs):
            p = raiz / nome
            with closing(sqlite3.connect(p)) as db, db:
                db.execute('create table detalhe(id text, acao text, chave text, dados text)')
                db.execute('create table elos(ch,skin,cadeia,categoria,linha)')
                db.execute('create table equivalentes(ch,skin,origem)')
                db.execute('create table meta(chave,valor)')
                db.executemany('insert into detalhe values(?,?,?,?)', [(x, '', 'v1:' + x, json.dumps([inv.peca('Tentacle_A', gomos=6, amp_ponta=20.)])) for x in refs])
            return p

        atual, igual = indice('um.sqlite', ['a/0', 'b/0']), indice('dois.sqlite', ['a/0', 'b/0'])
        # sem acervos no índice, `atual` devolve o mesmo com a ampliação ligada ou desligada: é o ranking de antes
        with ai.abrir_com(atual, 'v1:'):
            assert not ai.descrever(atual)['acervos']
            ids = [[(x['id'], x['parte']) for x in c.buscar('tentaculo', ranking='atual', ampliacao=v)['candidatos']] for v in (True, False)]
        assert ids[0] and ids[0] == ids[1], ids
        maior = indice('tres.sqlite', ['a/0', 'b/0', 'c/0'])
        antes = {p: p.read_bytes() for p in (atual, igual, maior)}
        copias, congelar = [], ai.congelar

        def anotar(origem, destino, esperado=None):
            h = congelar(origem, destino, esperado)
            copias.append((Path(destino), h))
            return h

        with patch.object(c, 'cobertura', return_value={}), patch.object(ai, 'congelar', anotar):
            ai.avaliar(igual, atual, raiz / 'iguais', lista=[pedido])
            ai.avaliar(maior, atual, raiz / 'maior', lista=[pedido])
            with patch.object(ai.shutil, 'disk_usage', return_value=SimpleNamespace(free=0)):
                _erro(lambda: ai.avaliar(maior, atual, raiz / 'cheio', lista=[pedido]), 'sem espaço')
        assert not (raiz / 'cheio').exists()
        assert antes == {p: p.read_bytes() for p in antes} and not any(p.exists() for p, _ in copias)
        x, y = (json.loads((raiz / n / 'diagnostico.json').read_text()) for n in ('iguais', 'maior'))
    assert x['constante_reaproveitada'] == list('ABCD') and y['constante_reaproveitada'] == ['A', 'B'], (x['constante_reaproveitada'], y['constante_reaproveitada'])
    assert [x['sha256']['atual'], x['sha256']['ampliado']] == [h for _, h in copias[:2]] and len(copias) == 4
    for d in (x, y):
        assert set(d['itens']['livre']) == set('ABCD') and all(v[0]['ids'] for v in d['itens']['livre'].values()), d['itens']['livre']
    assert 'c/0' in y['itens']['livre']['C'][0]['ids'] and 'c/0' not in y['itens']['constante']['C'][0]['ids']
    assert 'c/0' in y['itens']['livre']['D'][0]['ids'] and 'c/0' not in y['itens']['constante']['D'][0]['ids']


if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('teste_'):
            f()
            print('ok  ', n[6:].replace('_', ' '))
