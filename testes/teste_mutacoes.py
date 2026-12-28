"""O gerador e o avaliador das mutações, sem depender do motor. Rode python -B -m testes.teste_mutacoes."""
import copy
import json
import tempfile
from pathlib import Path

import numpy as np

from testes import mutacoes as m


def falso(estado, propriedade=None, quadros=None):
    achados = [] if propriedade is None else [dict(propriedade=propriedade, quadros=quadros, valor=1, unidade='x', limite=0)]
    return lambda nome: (lambda *a, **k: dict(estado=estado, motivo='falso', achados=copy.deepcopy(achados)))


def honesto(nome):
    """Motor de ensaio: aprova lados iguais (ou a defasagem do contrato) e reprova o resto, sem saber qual é o caso."""
    def f(a, b, **k):
        if nome.endswith((':relacionar', ':comparar')) and 'atraso_ms' in (k.get('contrato') or {}):
            igual = a['valores'] == np.roll(b['valores'], -4).tolist() or np.allclose(np.roll(a['valores'], 4), b['valores'])
        else:
            igual = m.assinatura(a) == m.assinatura(b)
        return dict(estado='aprovado' if igual else 'reprovado', motivo='ensaio', achados=[] if igual else [dict(propriedade='outra', quadros=None)])
    return f


def teste_biblioteca_completa():
    casos = m.gabaritos()
    assert len({c['id'] for c in casos}) == len(casos)
    assert not set(m.OBRIGATORIOS) - {c['operador'] for c in casos}
    assert any(c['composto'] for c in casos) and {'calibracao', 'reserva'} <= {c['familia'] for c in casos}
    ruins = [(c['id'], por) for c in casos for ok, por in [m.confirmar(c)] if not ok]
    assert not ruins, ruins
    for c in casos:
        json.dumps(m.canonico([c['args'], c['kw']]), allow_nan=False)


def teste_referencia_do_contrato():
    casos = {c['id']: c for c in m.gabaritos()}
    for nome, (ini, dur) in dict(saudavel=(100, 100), so_atraso=(433.333, 100), so_duracao=(100, 400), atraso_e_duracao=(433.333, 400),
                                 antes_tambem_ruim=(433.333, 400), variacao_aprovada_no_escopo=(100, 100)).items():
        q = m._ativos(casos[f'referencia.{nome}']['args'][0]['valores'])
        assert abs(q[0] * m.MS - ini) < .01 and abs(len(q) * m.MS - dur) < .01, nome
    ruim = casos['referencia.antes_tambem_ruim']
    assert ruim['kw']['base']['valores'] == ruim['args'][0]['valores'] and ruim['esperado'] == 'reprovado'


def teste_controle_abaixo_do_limite_fica_dentro_dele():
    for c in m.gabaritos():
        if c['motor'] != 'forja.temporal:comparar' or c['esperado'] != 'aprovado' or c['id'].startswith('referencia.'):
            continue
        a, b = (np.array(s['valores']) for s in c['args'])
        limite = m.LIMITES[c['args'][1]['unidade']]
        uma_amostra = len(a) == len(b) and (c['operador'] in m.SEMPRE_EM_AMOSTRAS and c['valor'] <= 1)
        assert uma_amostra or np.abs(a - b).max() <= limite + 1e-9, (c['id'], np.abs(a - b).max())


def teste_deterministico_e_semente():
    a, b = (m.avaliar(37, rapido=True, motores=honesto) for _ in range(2))
    for r in (a, b):
        r.pop('resumo'), r.pop('matriz')
        for c in r['casos']:
            c.pop('tempo_ms')
    assert m.assinatura(a) == m.assinatura(b)
    assert m.avaliar(5, rapido=True, motores=honesto)['catalogo']['assinatura'] != a['catalogo']['assinatura']


def teste_detector_nao_recebe_gabarito():
    visto = []

    def espiao(nome):
        def f(*a, **k):
            if not nome.endswith(':gerar'):                             # a matriz recebe os resultados; não detecta nada
                visto.append((a, k))
            return dict(estado='aprovado', motivo='', achados=[])
        return f
    r = m.avaliar(motores=espiao)
    texto = json.dumps(m.canonico([[list(a), k] for a, k in visto]))
    for proibido in ('esperado', 'operador', 'gabarito', 'intensidade', *[c['id'] for c in r['casos']]):
        assert f'"{proibido}"' not in texto, proibido


def teste_julgamento():
    t = m.avaliar(motores=falso('aprovado'))['resumo']['total']
    assert t['detectada'] == 0 and t['escapou'] == t['validas'] - t['inconclusiva'] and t['falsos_positivos'] == 0 and t['inconclusiva'] == 1
    t = m.avaliar(motores=falso('reprovado', 'x'))['resumo']['total']
    assert t['detectada'] == 0 and t['escapou'] == 0 and t['falsos_positivos'] == t['controles'] and t['inconclusiva'] == t['validas']
    r = m.avaliar(motores=honesto)
    assert r['resumo']['total']['detectada'] == 0 and r['resumo']['total']['causa_errada'] > 100 and r['resumo']['total']['falsos_positivos'] > 0   # abaixo do limite reprovado
    ausente = m.avaliar(motores=lambda n: m.motor_real('forja.nao_existe:x'))
    assert ausente['resumo']['total']['detectada'] == 0 and ausente['matriz'] is None and any('ModuleNotFoundError' in x for x in ausente['lacunas'])
    assert m.avaliar(id='temporal.atrasar.calibracao.acima', motores=falso('inconclusivo'))['casos'][0]['resultado'] == 'inconclusiva'


def teste_causa_e_lugar():
    c = next(c for c in m.gabaritos() if c['id'] == 'referencia.so_atraso')

    def motor(prop, quadros):
        return lambda nome: (lambda a, b, **k: dict(estado='aprovado', motivo='', achados=[]) if a == b else
                             dict(estado='reprovado', motivo='', achados=[dict(propriedade=prop, quadros=quadros)]))
    certo = m.julgar(c, motor('início', [14, 16]))
    assert (certo['resultado'], certo['localizado'], certo['erro_ms']) == ('detectada', True, 33.333)
    assert m.julgar(c, motor('inicio', [28, 30]))['localizado'] is False
    assert m.julgar(c, motor('duracao', [13, 15]))['resultado'] == 'causa_errada'
    igual = dict(c, args=(c['args'][1], c['args'][1]), confirma=None, operador='atrasar')
    assert m.julgar(igual, falso('reprovado'))['resultado'] == 'equivalente'
    assert m.julgar(dict(c, confirma=('trecho', 3, 5)), falso('reprovado'))['resultado'] == 'invalida'


def teste_incorporar():
    caso = dict(id='x', propriedade='p', verificacao='v', operador='atrasar', dominio='temporal', camada='portao', resultado='escapou', localizado=False)
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / 'c.json'
        f.write_text(json.dumps(dict(casos=[caso])))
        r = m.avaliar(rapido=True, incorporado=f, motores=falso('aprovado'))
        assert r['resumo']['por']['camada']['portao'] | dict(validas=1, escapou=1, sem_custo=1) == r['resumo']['por']['camada']['portao']
        assert m.avaliar(id='x', incorporado=f, motores=falso('aprovado'))['casos'][0]['id'] == 'x'
        for ruim in ([caso], dict(casos=[{'id': 'y'}]), dict(casos=[caso, caso]), dict(casos=[dict(caso, resultado='ok')])):
            f.write_text(json.dumps(ruim))
            try:
                m.incorporar(f)
            except (ValueError, KeyError, TypeError):
                continue
            raise AssertionError(ruim)


if __name__ == '__main__':
    for nome, f in list(globals().items()):
        if nome.startswith('teste_') and callable(f):
            f()
            print('ok', nome)
