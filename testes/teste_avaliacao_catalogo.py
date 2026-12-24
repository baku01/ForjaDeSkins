"""Provas sem banco nem cliente. Rode python -m testes.teste_avaliacao_catalogo."""
import json
import math
import unittest
from unittest.mock import call, patch

from testes import avaliar_catalogo as a


def _resposta(*candidatos):
    return dict(ms=2.5, candidatos=list(candidatos))


def teste_piloto_historico():
    assert list(a.CONSULTAS) == ['tentaculos', 'tentaculos bracos', 'tentaculos costas', 'tentaculos esqueleto']
    assert [len(v) for v in a.CONSULTAS.values()] == [5, 1, 1, 5]
    x = dict(id='sylas/46', parte='Jaw')
    with patch.object(a, 'buscar', return_value=_resposta(x, x)) as buscar, \
            patch.object(a, 'cobertura', return_value={'registros': 10}):
        r = a.avaliar(enriquecido=False)
    assert buscar.call_args_list == [call(q, top=8, enriquecido=False) for q in a.CONSULTAS]
    assert r['cobertura'] == {'registros': 10} and r['mrr'] == .75
    assert r['itens'][0]['recall'] == .2
    assert r['itens'][1]['recall'] == r['itens'][1]['ndcg'] == 1


def teste_mesmo_mrr_nao_fixa_recall():
    alvos = ['a','b','c','d','e']
    def medir(ids):
        return a._item('q', _resposta(*(dict(id=i) for i in ids)), 8, alvos)
    dois, tres = medir('xyauvwzb'), medir('xyaucwzb')
    assert dois['rr'] == tres['rr'] == 1/3
    assert (dois['recall'], tres['recall']) == (2/5, 3/5)
    assert dois['ndcg'] < tres['ndcg']


def teste_negativo_explicito_sem_acao():
    caso = a.Caso('g', 'cauda', 'esqueleto', {'a/0': 'A'}, acao='run', negativos={'b/0': 'B C'})
    x = dict(id='b/0', parte='B', implementacao='esqueleto')
    assert a._julgar(caso, x) == 'negativo'
    assert a._julgar(caso, dict(x, parte='D')) == 'desconhecido'
    assert a._julgar(caso, dict(x, id='a/0')) == 'desconhecido'


def teste_alvos_repetidos():
    alvos = ['a/0', 'a/0']
    item = a._item('q', _resposta(dict(id='a/0')), 8, alvos)
    assert item['alvos'] == item['acertos'] == 1
    assert item['recall'] == item['ndcg'] == 1
    assert alvos == ['a/0', 'a/0']


def teste_corte_positivo():
    for k in (0, -1, 1.5, True):
        with unittest.TestCase().assertRaises(ValueError):
            a._item('q', _resposta(), k, ['a/0'])


def teste_posicoes_corte_e_desconhecidos():
    caso = a.Caso('grupo', 'asas', 'malha', {'a/0': 'Esq Dir', 'b/0': 'Asa', 'c/0': 'Fim'},
                  negativos={'x/0': 'Chapéu'})
    candidatos = [dict(id=ref, parte=p, implementacao='malha') for ref, p in
                  [('a/0', 'Outra'), ('a/0', 'Dir'), ('x/0', 'Chapéu'),
                   ('a/0', 'Esq'), ('b/0', 'Asa'), ('c/0', 'Fim')]]
    r = _resposta(*candidatos)
    item = a._item('asas', r, 5, caso.positivos, caso)
    assert [j['rotulo'] for j in item['julgamentos']] == [
        'desconhecido', 'positivo', 'negativo', 'positivo', 'positivo']
    assert item['julgamentos'][1]['parte'] == 'Dir'
    assert item['rr'] == .5 and item['recall'] == 2/3 and item['precisao_minima'] == 2/5
    esperado = (1/math.log2(3) + 1/math.log2(6)) / (1 + 1/math.log2(3) + .5)
    assert math.isclose(item['ndcg'], esperado)
    assert item['cobertura'] == 4/5 and item['desconhecidos'] == 1
    assert item['bytes'] == len(json.dumps(r, ensure_ascii=False).encode('utf-8'))
    curto = a._item('asas', _resposta(candidatos[1]), 1, caso.positivos, caso)
    assert curto['ndcg'] == 1 and curto['recall'] == 1/3


def teste_facetas_na_mesma_peca():
    caso = a.Caso('localizacao', 'cauda', 'esqueleto', {'a/0': 'A'}, acao='run', localizacao='quadril')
    x = dict(id='a/0', parte='A', implementacao='esqueleto', facetas=['quadril', 'run'],
             evidencia=dict(localizacao='quadril', categoria='corre'))
    assert a._julgar(caso, x) == 'positivo'
    assert a._julgar(caso, dict(x, implementacao='malha')) == 'negativo'
    assert a._julgar(caso, dict(x, parte='B')) == 'desconhecido'
    assert a._julgar(caso, dict(x, id='b/0')) == 'desconhecido'
    for ev in [dict(acao='Run', localizacao='quadril'), dict(categoria='corre', localizacao='quadril')]:
        assert a._julgar(caso, dict(x, evidencia=ev)) == 'positivo'
        assert a._julgar(caso, dict(x, evidencia=dict(ev, localizacao='cabeca'))) == 'negativo'
    for ev in [dict(acao='attack1'), dict(categoria='parado'), dict(categoria='corre', acao='idle1')]:
        assert a._julgar(caso, dict(x, evidencia=dict(ev, localizacao='quadril'))) == 'negativo'
    for ev in [{}, dict(acao='run'), dict(localizacao='quadril'), dict(acao='run', localizacao='indeterminada')]:
        assert a._julgar(caso, dict(x, evidencia=ev)) == 'desconhecido'


def teste_categoria_nao_comprova_variante():
    x = dict(id='a/0', parte='A', implementacao='esqueleto')
    def julgar(pedido, **ev):
        caso = a.Caso('g', 'cauda', 'esqueleto', {'a/0': 'A'}, acao=pedido)
        return a._julgar(caso, dict(x, evidencia=ev))

    assert julgar('attack1', categoria='ataque') == 'desconhecido'
    assert julgar('attack1', acao='attack') == 'desconhecido'
    assert julgar('attack1', acao='Attack2') == 'negativo'
    assert julgar('attack1', acao='Attack1') == 'positivo'
    assert julgar('attack', acao='Attack1') == 'positivo'
    assert julgar('spell', acao='Spell3_A') == 'positivo'


def teste_grupos_custo_e_ausencias():
    casos = (a.Caso('g', 'cauda', 'esqueleto', {'a/0': 'A'}, acao='run', localizacao='quadril'),
             a.Caso('g', 'asas', 'malha', {'b/0': 'B'}),
             a.Caso('ausentes', 'fumaca', 'malha', {}, ausente=True),
             a.Caso('ausentes', 'mandibula', 'malha', {}, ausente=True))
    x = dict(id='a/0', parte='A', implementacao='esqueleto', evidencia=dict(acao='run', localizacao='quadril'))
    y = dict(id='outra/0', parte='Y', implementacao='malha')
    with patch.object(a, 'CASOS', casos), patch.object(a, 'buscar', side_effect=[
            _resposta(x), _resposta(), _resposta(), _resposta(y)]) as buscar:
        r = a.avaliar_expandida()
    assert buscar.call_args_list == [
        call('cauda', top=8, enriquecido=True, implementacao='esqueleto', acao='run', localizacao='quadril'),
        *[call(q, top=8, enriquecido=True, implementacao='malha') for q in ('asas', 'fumaca', 'mandibula')]]
    g, aus = r['grupos']['g'], r['grupos']['ausentes']
    assert g['mrr'] == g['recall'] == g['ndcg'] == .5 and g['precisao_minima'] == 1/16
    assert g['ms'] == 5 and g['bytes'] == sum(x['bytes'] for x in r['itens'][:2])
    assert g['cobertura'] == 1 and r['itens'][1]['cobertura'] is None
    assert aus['abstencao'] == .5 and aus['desconhecidos'] == 1 and aus['cobertura'] == 0
    assert all(aus[c] is None for c in ('mrr', 'recall', 'ndcg', 'precisao_minima'))
    assert r['resumo']['mrr'] == .5 and r['resumo']['cobertura'] == .5


def teste_amostra_separada():
    assert {c.acao for c in a.CASOS if c.acao} == {'run', 'idle', 'attack', 'spell', 'attack1', 'spell1'}
    assert {c.implementacao for c in a.CASOS} == {'esqueleto', 'malha', 'vfx'}
    for c in a.CASOS:
        assert c.consulta not in a.CONSULTAS and c.ausente == (not c.positivos)
        for ref, nomes in c.positivos.items():
            assert nomes.split() and not set(nomes.split()).intersection(c.negativos.get(ref, '').split())


if __name__ == '__main__':
    casos = unittest.TestSuite(unittest.FunctionTestCase(f) for nome, f in globals().items() if nome.startswith('teste_'))
    raise SystemExit(not unittest.TextTestRunner().run(casos).wasSuccessful())
