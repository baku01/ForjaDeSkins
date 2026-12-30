"""O lugar das divergências de um efeito (OpenCV) em forja/medidas_vfx.py, sobre formas sintéticas. Sem cliente, sem rede. Rode python -B -m testes.teste_opencv_vfx.

Cada mutação tem um controle ao lado: o controle não acusa nada, e a mutação é achada no lugar onde foi posta.
"""
import json
import sys
from unittest.mock import patch

import numpy as np

from forja import medidas_vfx as m

L = 96
Y, X = np.mgrid[0:L, 0:L]


def disco(x, y, r):
    return (X - x) ** 2 + (Y - y) ** 2 <= r * r


def anel(fora=30, dentro=20, x=48, y=48):
    return disco(x, y, fora) & ~disco(x, y, dentro)


def perto(a, b, folga=1.):
    return np.allclose(a, b, atol=folga)


def contorno(r, tipo):
    x, = [x for x in r['contornos'] if x['tipo'] == tipo]
    return x


# ------------------------------------------------------------------ componentes
def teste_forma_igual_nao_acusa_nada():
    r = m.localizar(anel(), anel())
    json.dumps(r, allow_nan=False)
    assert r['estado'] == 'medido' and all(x['quantos'] == 0 for x in r['divergencias'].values())
    assert [(x['tipo'], x['contornado'], x['desvio_px'], x['falhas']['quantos']) for x in r['contornos']] == [('externo', 1, 0, 0), ('interno', 1, 0, 0)]
    assert r['deslocamento']['conjunto']['valor_px'] == [0, 0]


def teste_falta_e_sobra_saem_cada_uma_no_seu_lugar():
    alvo, furo, extra = disco(48, 48, 30), disco(60, 40, 5), disco(12, 84, 6)
    r = m.localizar(alvo & ~furo | extra, alvo)['divergencias']
    f, = r['falta']['componentes']
    s, = r['sobra']['componentes']
    assert f['area_px'] == furo.sum() and perto(f['centro_px'], (60.5, 40.5), .01) and f['caixa_px'] == [55, 35, 11, 11] and f['firme'], f
    assert s['area_px'] == extra.sum() and perto(s['centro_px'], (12.5, 84.5), .01) and s['firme'], s


def teste_divergencia_so_de_borda_nao_e_firme():
    r = m.localizar(disco(48, 48, 29), disco(48, 48, 30))['divergencias']['falta']
    assert r['quantos'] and not any(x['firme'] for x in r['componentes'])
    assert any(x['firme'] for x in m.localizar(disco(48, 48, 24), disco(48, 48, 30))['divergencias']['falta']['componentes'])


def teste_componente_fora_da_lista_continua_somado():
    pontos = np.logical_or.reduce([disco(8 + 16 * i, 8 + 16 * j, 2) for i in range(5) for j in range(4)])
    r = m.localizar(pontos | disco(80, 80, 9), disco(80, 80, 9))['divergencias']['sobra']
    assert r['quantos'] == 20 and len(r['componentes']) == m.LISTADOS and r['resto']['quantos'] == 20 - m.LISTADOS
    assert sum(x['area_px'] for x in r['componentes']) + r['resto']['area_px'] == r['area_px'] == pontos.sum()


# ------------------------------------------------------------------ contornos de aviso
def teste_anel_preenchido_perde_so_o_contorno_de_dentro():
    r = m.localizar(disco(48, 48, 30), anel())
    assert contorno(r, 'externo')['contornado'] == 1 and contorno(r, 'interno')['contornado'] == 0 and contorno(r, 'interno')['desvio_px'] is None


def teste_anel_fino_nao_confunde_as_duas_bordas():
    fino = anel(30, 28)
    r = m.localizar(fino, fino)
    assert contorno(r, 'externo')['contornado'] == contorno(r, 'interno')['contornado'] == 1
    r = m.localizar(disco(48, 48, 30), fino)
    x = contorno(r, 'interno')                                          # as quatro pontas de um pixel do disco não têm lado certo
    assert contorno(r, 'externo')['contornado'] == 1 and x['contornado'] < .05 and x['desvio_px'] is None, x


def teste_anel_aberto_diz_onde_esta_a_falha():
    corte = (X > 48) & (abs(Y - 48) <= 6)                               # à direita: 0 graus
    r = m.localizar(anel() & ~corte, anel())
    for tipo in ('externo', 'interno'):
        x = contorno(r, tipo)
        f, = x['falhas']['componentes']
        assert min(f['angulo'], 360 - f['angulo']) < 3 and 0 < f['fracao_do_contorno'] < .2 and .8 < x['contornado'] < 1, x
    cima = m.localizar(anel() & ~((Y < 48) & (abs(X - 48) <= 6)), anel())
    assert abs(contorno(cima, 'externo')['falhas']['componentes'][0]['angulo'] - 90) < 3


def teste_aviso_maior_ou_menor_que_o_golpe_tem_sinal():
    maior, menor = (contorno(m.localizar(disco(48, 48, r), disco(48, 48, 25)), 'externo')['desvio_px'] for r in (29, 21))
    assert abs(maior - 4) <= 1 and abs(menor + 4) <= 1, (maior, menor)
    buraco = contorno(m.localizar(anel(30, 16), anel(30, 20)), 'interno')['desvio_px']
    assert abs(buraco - 4) <= 1, 'buraco menor: a borda vista está para fora da área do golpe, dentro do vazado'


def teste_contorno_fora_da_imagem_nao_vira_falha():
    alvo, ve = disco(48, 48, 30), X < 48
    r = m.localizar(alvo & ve, alvo, visivel=ve)
    x = contorno(r, 'externo')
    assert x['contornado'] == 1 and .4 < x['fora_da_imagem'] < .6 and 'não medido' in x['motivo'] and any('fora da imagem' in z for z in r['lacunas'])
    assert r['divergencias']['falta']['quantos'] == 0
    assert m.localizar(alvo, alvo, visivel=np.zeros((L, L), bool))['estado'] == 'ausente'


# ------------------------------------------------------------------ deslocamento
def teste_deslocamento_tem_vetor_e_mudanca_de_forma_nao():
    d = m.deslocamentos(disco(40, 40, 10), disco(47, 36, 10))['conjunto']
    assert d['estado'] == 'medido' and perto(d['valor_px'], (7, -4), .01) and d['iou_alinhado'] == 1 > d['iou']
    d = m.deslocamentos(disco(40, 40, 10), (abs(Y - 40) <= 2) & (abs(X - 60) <= 30))['conjunto']
    assert d['estado'] == 'inconclusivo' and d['valor_px'] is None and 'forma mudou' in d['motivo']
    assert 'moldura' in m.deslocamentos(disco(40, 40, 10), disco(2, 40, 10))['conjunto']['motivo']
    assert m.deslocamentos(disco(40, 40, 10), np.zeros((L, L), bool))['conjunto']['estado'] == 'ausente'


def teste_so_um_componente_andou():
    a, b = disco(20, 20, 8) | disco(70, 70, 12), disco(20, 20, 8) | disco(76, 70, 12)
    r = m.deslocamentos(a, b)
    v = {tuple(np.round(x['de_px'])): x['valor_px'] for x in r['pares']}
    assert len(v) == 2 and sorted(round(x[0]) for x in v.values()) == [0, 6] and r['sem_par'] == dict(a=0, b=0), r
    r = m.deslocamentos(a, disco(20, 20, 8))
    assert r['quantos'] == dict(a=2, b=1) and r['sem_par'] == dict(a=1, b=0), r


# ------------------------------------------------------------------ contrato
def teste_corpo_sob_a_sobra():
    r = m.localizar(disco(48, 48, 25), disco(48, 48, 20), corpo=dict(braco=disco(70, 48, 3)))
    assert 'braco' in r['divergencias']['sobra']['componentes'][0]['sobre']


def teste_sem_opencv_sai_inconclusivo():
    with patch.dict(sys.modules, cv2=None):
        assert m.localizar(anel(), anel())['estado'] == 'inconclusivo'


if __name__ == '__main__':
    ruins, testes = 0, [(n, f) for n, f in list(globals().items()) if n.startswith('teste_')]
    for n, f in testes:
        try:
            f()
            print('ok', n)
        except Exception as x:                                          # um erro não esconde os outros testes
            ruins += 1
            print('FALHOU', n, type(x).__name__, str(x)[:500])
    print(f'{len(testes) - ruins}/{len(testes)} passaram')
    sys.exit(ruins > 0)
