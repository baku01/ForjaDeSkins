"""Dados sintéticos, sem a base do jogo."""
import unittest
from unittest.mock import patch

from forja.decisao import prova_local as prova


def _dados(n=32):
    return [dict(ch=str(i), skin=s, conteudo=f'{i}/{s}', movimento=f'{i}/{s}', locomocao='dois pés',
                 o_braco=i + s/10, valor=i + s) for i in range(n) for s in (0, 1)]


def teste_treino_e_limite():
    dados = _dados()
    alvo = dict(dados[-1], o_braco=10000, valor=-500)
    externos = [x for x in dados if x['ch'] != alvo['ch']]
    with patch.object(prova.referencias, '_escala', wraps=prova.referencias._escala) as escala:
        vizinhos, _ = prova._vizinhos(externos, alvo)
        assert escala.call_args.args[0] == list(range(31))
    assert prova._vizinhos(externos, dict(alvo, locomocao='voa')) == ([], [])
    assert len(vizinhos) == len({x['ch'] for x in vizinhos}) == 24
    assert prova._prever(dados, alvo, False) == prova._prever(dados, dict(alvo, valor=800), False)
    assert 'campeao' not in prova._prever(dados, alvo, False)
    assert prova._prever(dados, alvo, True)['campeao'] == 31


def teste_duplicatas_e_cobertura():
    dados = _dados(8)
    dados[-1]['movimento'] = dados[-2]['movimento']
    dados.append(dados[0].copy())
    prova1 = prova.avaliar(dados)
    assert prova1 == prova.avaliar(dados[::-1])
    assert prova1['duplicatas'] == 2
    assert prova1['campeao_inedito']['pareados'] == 8
    assert prova1['skin_inedita']['pareados'] == 7
    assert prova1['skin_inedita']['mae']['campeao'] == 1
    assert prova1['skin_inedita']['contextual_contra']['campeao']['piorou'] > 0


def teste_amostra_pequena():
    r = prova.avaliar(_dados(5))['skin_inedita']
    assert r['cobertura']['campeao'] == 5 and r['cobertura']['contextual'] == 0
    assert not r['pareados'] and 'mae' not in r


def teste_minima_e_ausente():
    from testes.teste_recursos import ausente, minima
    with ausente():
        assert prova.executar()['estado'] == 'banco_ausente'
    with minima():
        r = prova.executar()
        assert r['unicos'] == 1 and r['campeao_inedito']['pareados'] == 0


def teste_ab():
    comum = dict(modelo='sintético', versao_inicial='v1', instrucoes='I', orcamento=500,
                 tokens=100, segundos=.25, regressoes=0, tentativas=2, aceita=True)
    par = dict(tarefa='pausa', A=dict(comum, consulta='sem'), B=dict(comum, consulta='com', aceita=False),
               votos=[dict(origem='simulado', escolha=x, cego=True) for x in ('B', 'empate', 'rejeicao')])
    r = prova.comparar_ab([par])
    assert not r['votos']['humano']
    assert r['votos']['simulado'] == dict(com=1, empate=1, rejeicao=1)
    assert r['custos']['sem']['tentativas_ate_aceitacao'] == 2
    assert not r['custos']['com']['aceitas']
    for k in ('modelo', 'orcamento', 'versao_inicial', 'instrucoes'):
        with unittest.TestCase().assertRaises(ValueError):
            prova.comparar_ab([dict(par, A={**par['A'], k: 'outro'})])


if __name__ == '__main__':
    casos = unittest.TestSuite(unittest.FunctionTestCase(f) for nome, f in globals().items() if nome.startswith('teste_'))
    raise SystemExit(not unittest.TextTestRunner().run(casos).wasSuccessful())
