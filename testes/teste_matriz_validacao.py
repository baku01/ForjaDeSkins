"""`forja.matriz_validacao`: comparação de dados sem tempo e a matriz que conta o que os medidores pegam. Só dados sintéticos.

  .venv/bin/python -B -m testes.teste_matriz_validacao
"""
import argparse
import copy
import io
import json
import sys
import tempfile
import contextlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

ESTADOS = ('aprovado', 'reprovado', 'inconclusivo')
RESULTADOS = ('detectada', 'escapou', 'inconclusiva', 'equivalente', 'invalida', 'causa_errada', 'controle')
CONTRATO = dict(tolerancia=.01, fps=30.)


def api():
    from forja import matriz_validacao                                          # tarde: o módulo nasce em paralelo
    return matriz_validacao


def base():
    return dict(proporcao=1.2, espessura=.08, area=2.5, secao=[.1, .2, .1], penetracao=0., pivo=[0., .1, 1.], eixo=[1., 0., 0.], lado='l',
                pesos=[[.7, .3], [.2, .8]], hierarquia={'Pelvis': None, 'Spine': 'Pelvis', 'Arm': 'Spine'}, ancora='L_Hand', material='pele',
                variante='base', herdado=False, eventos=[dict(nome='golpe', inicio=4, fim=7), dict(nome='som', inicio=10, fim=10)])


DEFEITOS = dict(proporcao=1.5, espessura=.02, area=3.5, secao=[.1, .05, .1], penetracao=.3, pivo=[0., .1, 1.3], eixo=[0., 1., 0.], lado='r',
                pesos=[[.3, .7], [.2, .8]], hierarquia={'Pelvis': None, 'Spine': 'Pelvis', 'Arm': 'Pelvis'}, ancora='R_Hand', material='metal',
                variante='outra', herdado=True, eventos=[dict(nome='golpe', inicio=6, fim=9), dict(nome='som', inicio=10, fim=10)])


def ver(atual, referencia, contrato=CONTRATO):
    r = api().comparar(atual, referencia, contrato=contrato)
    json.dumps(r, allow_nan=False)
    assert r['estado'] in ESTADOS and r['motivo'] and isinstance(r['achados'], list), r
    for x in r['achados']:
        assert {'propriedade', 'quadros', 'valor', 'unidade', 'limite', 'regiao'} <= set(x), x
    return r


def teste_controle_saudavel():
    r = ver(base(), base())
    assert r['estado'] == 'aprovado' and not r['achados'], r
    b = base()
    b['eventos'].reverse()                                                      # a ordem da lista não é o relógio
    b['proporcao'] += .001
    assert ver(b, base())['estado'] == 'aprovado', ver(b, base())


def teste_um_defeito_por_vez_na_propriedade_certa():
    ruins = {}
    for campo, v in DEFEITOS.items():
        r = ver(base() | {campo: copy.deepcopy(v)}, base())
        nomes = [x['propriedade'] for x in r['achados']]
        if r['estado'] != 'reprovado' or not any(campo in n or campo.rstrip('s') in n for n in nomes):
            ruins[campo] = (r['estado'], nomes)
    assert not ruins, ruins


def teste_evento_que_some_ou_dobra():
    for ev in (base()['eventos'][:1], base()['eventos'] + base()['eventos'][:1], []):
        assert ver(base() | dict(eventos=ev), base())['estado'] != 'aprovado', ev


def teste_dado_ausente_ou_invalido_nao_aprova():
    ruins = {}
    for campo in base():
        a = base()
        del a[campo]
        if (e := ver(a, base())['estado']) != 'inconclusivo':
            ruins[campo] = e
    assert not ruins, ruins
    assert ver({}, {})['estado'] == 'inconclusivo'
    for k in (dict(proporcao=float('nan')), dict(pivo=[0., .1]), dict(area=None)):
        assert ver(base() | k, base())['estado'] != 'aprovado', k


# ------------------------------------------------------------------ matriz
def caso(i, resultado, propriedade='visibilidade', localizado=None, camada='sintetica', **k):
    return dict(id=f'c{i}', propriedade=propriedade, verificacao='material_temporal', operador=f'op{i}', dominio='material', camada=camada,
                resultado=resultado, localizado=resultado == 'detectada' if localizado is None else localizado) | k


def gerar(casos=()):
    casos = [dict(x) for x in casos]
    r = api().gerar(casos)
    json.dumps(r, allow_nan=False)
    assert {'matriz', 'lacunas'} <= set(r), sorted(r)
    return r


def celulas(x, propriedade):
    """Todo dicionário do laudo que fala desta propriedade, esteja ela como campo ou como chave: a forma da matriz é livre."""
    if isinstance(x, dict):
        if x.get('propriedade') == propriedade:
            yield x
        for k, v in x.items():
            if k == propriedade and isinstance(v, dict):
                yield v
            yield from celulas(v, propriedade)
    elif isinstance(x, list):
        for v in x:
            yield from celulas(v, propriedade)


def texto(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True)


def teste_sem_resultados_e_so_lacuna():
    r = gerar()
    assert r['lacunas'] and r['matriz'], r
    assert gerar() == r


def teste_propriedade_nova_sem_teste_fica_pendente():
    r = gerar([caso(1, 'detectada', propriedade='propriedade_recem_extraida')])
    assert 'propriedade_recem_extraida' in texto(r['matriz']), 'propriedade informada sumiu da matriz'
    r = gerar([caso(1, 'invalida', propriedade='propriedade_recem_extraida')])
    assert 'propriedade_recem_extraida' in texto(r['lacunas']), r['lacunas']


def teste_so_deteccao_localizada_fecha_lacuna():
    """Escapou, inconclusiva, inválida, causa errada, controle, equivalente e detecção sem lugar não são prova."""
    ruins = []
    for res in [x for x in RESULTADOS if x != 'detectada'] + ['detectada']:
        r = gerar([caso(1, res, propriedade='prop_x', localizado=False)])
        if 'prop_x' not in texto(r['lacunas']):
            ruins.append(res)
    assert not ruins, ruins


def teste_equivalente_nao_muda_contagem():
    um = gerar([caso(1, 'detectada', 'prop_x'), caso(2, 'escapou', 'prop_x')])
    dois = gerar([caso(1, 'detectada', 'prop_x'), caso(2, 'escapou', 'prop_x'), caso(3, 'equivalente', 'prop_x'), caso(4, 'controle', 'prop_x')])
    nums = lambda r: [(k, v) for c in celulas(r, 'prop_x') for k, v in c.items() if type(v) in (int, float) and k in ('detectada', 'detectadas', 'escapou', 'denominador', 'total_defeitos', 'taxa')]
    assert nums(um) and sorted(nums(um)) == sorted(nums(dois)), (nums(um), nums(dois))
    assert 'prop_x' in texto(dois['lacunas']), 'o que escapou continua aberto'


def teste_id_repetido_e_resultado_desconhecido_recusados():
    for casos in ([caso(1, 'detectada'), caso(1, 'detectada')], [caso(1, 'passou_talvez')]):
        try:
            r = gerar(casos)
        except (ValueError, SystemExit):
            continue
        assert r['lacunas'] and 'c1' in texto(r), ('aceito calado', casos, r['lacunas'][:3])


def teste_cli_le_casos_e_nao_grava():
    p = argparse.ArgumentParser()
    s = p.add_subparsers()

    def cmd(nome, f, ajuda, *args, projeto=True):                               # o mesmo `cmd` de `forja.cli.main`
        q = s.add_parser(nome)
        if projeto:
            q.add_argument('projeto')
        for n, k in args:
            q.add_argument(*n.split(), **k)
        q.set_defaults(f=f, comando=nome)

    api().registrar(cmd)
    with tempfile.TemporaryDirectory() as t:
        arq = Path(t) / 'casos.json'
        arq.write_text(json.dumps(dict(casos=[caso(1, 'escapou', 'prop_cli')])))
        a = p.parse_args(['verificacoes', '--json', '--resultados', str(arq)])
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            a.f(a)
        r = json.loads(saida.getvalue())
        assert {'matriz', 'lacunas'} <= set(r) and 'prop_cli' in texto(r['lacunas']), sorted(r)
        assert [x.name for x in Path(t).iterdir()] == ['casos.json']


def main():
    from teste_base import uma
    return sum(uma(n[6:], f).startswith('REPROVADO') for n, f in list(globals().items()) if n.startswith('teste_') and callable(f))


if __name__ == '__main__':
    sys.exit(main())
