"""Relações entre canais no tempo (`forja.relacoes`): a mesma curva no momento errado, no lado errado ou sem dado não aprova. Só curvas sintéticas.

  .venv/bin/python -B -m testes.teste_relacoes
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

ESTADOS = ('aprovado', 'reprovado', 'inconclusivo')
FPS, N = 30., 40
CONTRATO = dict(atraso_ms=100., tolerancia_ms=34.)                              # 3 quadros, folga de 1


def api():
    from forja import relacoes                                                  # tarde: o módulo nasce em paralelo
    return relacoes


def pulso(q, n=N):
    """Pulso único, sem período: só um atraso alinha duas cópias."""
    return np.exp(-((np.arange(n) - q) / 3.) ** 2).tolist()


def serie(v, fps=FPS, unidade='graus'):
    return dict(valores=v, fps=fps, unidade=unidade)


def ver(a, b, contrato=CONTRATO):
    r = api().comparar(a, b, contrato=contrato)
    json.dumps(r, allow_nan=False)
    assert r['estado'] in ESTADOS and r['motivo'] and isinstance(r['achados'], list), r
    for x in r['achados']:
        assert {'propriedade', 'quadros', 'valor', 'unidade', 'limite'} <= set(x), x
        assert x['quadros'] is None or len(x['quadros']) == 2 and x['quadros'][0] <= x['quadros'][1], x
    return r


def teste_atraso_certo_aprova():
    r = ver(serie(pulso(12)), serie(pulso(15), unidade='cm'))
    assert r['estado'] == 'aprovado', r


def teste_mesma_curva_com_fase_trocada():
    """Mesmos valores, média, pico e duração; só o momento muda: sem atraso, adiantado e atrasado demais."""
    for q in (12, 9, 22):
        r = ver(serie(pulso(12)), serie(pulso(q)))
        assert r['estado'] == 'reprovado' and r['achados'], (q, r)


def teste_pico_fora_da_janela():
    r = ver(serie(pulso(12)), serie(pulso(90)))
    assert r['estado'] != 'aprovado', r


def teste_oclusao_no_trecho_do_evento():
    b = pulso(15)
    b[9:22] = [None] * 13
    r = ver(serie(pulso(12)), serie(b))
    assert r['estado'] == 'inconclusivo', r


def teste_constante_vazio_e_lacuna():
    for a, b in ((serie([1.] * N), serie(pulso(15))), (serie(pulso(12)), serie([0.] * N)), (serie([None] * N), serie([None] * N)),
                 (serie([]), serie([])), (serie(pulso(12)), serie([float('nan')] * N))):
        r = ver(a, b)
        assert r['estado'] == 'inconclusivo', (a['valores'][:3], b['valores'][:3], r)


def teste_sem_contrato_ou_sem_relogio_nao_aprova():
    a, b = serie(pulso(12)), serie(pulso(15))
    assert ver(a, b, None)['estado'] != 'aprovado'
    assert ver(a, serie(b['valores'], fps=0.))['estado'] == 'inconclusivo'


def main():
    from teste_base import uma
    return sum(uma(n[6:], f).startswith('REPROVADO') for n, f in list(globals().items()) if n.startswith('teste_') and callable(f))


if __name__ == '__main__':
    sys.exit(main())
