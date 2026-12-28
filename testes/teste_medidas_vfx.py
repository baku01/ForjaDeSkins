"""Mutações de efeito sobre um controle sintético, medidas por forja/medidas_vfx.py. Sem cliente, sem rede. Rode python -B -m testes.teste_medidas_vfx.

O módulo mede, não aprova: cada caso exige que a medida certa mude além da incerteza, que o confundidor fique igual e que o que não se sabe saia sem número.
"""
import json
import sys

import numpy as np

from forja import medidas_vfx as m

N, L, FPS, Q = 40, 64, 30, 1000 / 30
Y, X = np.mgrid[0:L, 0:L]
T = np.arange(N) * Q
REGISTRO = dict(fonte='fixture', registro='sintetico', versao='1', hash='x', compatibilidade='compativel')


# ------------------------------------------------------------------ cenas
def disco(y, x, r):
    return (Y - y) ** 2 + (X - x) ** 2 <= r * r


def envelope(inicio, pico, fim, n=N):
    """0 fora de [inicio, fim], 1 em `pico`."""
    t = np.arange(n, dtype=float)
    return np.clip(np.where(t <= pico, (t - inicio + 1) / (pico - inicio + 1), (fim + 1 - t) / (fim + 1 - pico)), 0, 1)


def camada(mascara, env):
    return np.broadcast_to(mascara, (len(env), L, L)) * env[:, None, None]


def cena(*camadas, mascaras=None, ancora=None, contexto=None, fundo=None, n=N):
    """camadas: (alfa (n, L, L), cor). Compostas por cima do mesmo passe sem efeito."""
    S = np.full((L, L, 3), .3) if fundo is None else fundo
    I = np.broadcast_to(S, (n, L, L, 3)).copy()
    for alfa, cor in camadas:
        I = I * (1 - alfa[..., None]) + np.array(cor, float) * alfa[..., None]
    return m.Cena(np.arange(n) * Q, I, S, mascaras, ancora, contexto)


AMARELO, BRANCO, FRACO = (1, .85, .2), (1, 1, 1), (.5, .45, .4)


def impacto(pico=9, fim=18, forca=1., n=N, ritmo=1, env=None, **mais):
    e = envelope(3 * ritmo, pico * ritmo, fim * ritmo, n) if env is None else env
    return cena((camada(disco(32, 40, 7), e) * forca, AMARELO), n=n, **mais)


def cauda():
    env = envelope(3, 9, 18)
    env[10:32] = np.linspace(.9, .15, 22)
    return impacto(env=env)


def foco_e_secundario(cor_sec, raio_sec):
    e = envelope(3, 9, 18)
    foco, sec = disco(32, 40, 7), disco(20, 14, raio_sec)
    return cena((camada(foco, e), AMARELO), (camada(sec, e), cor_sec), mascaras=dict(foco=foco, secundario=sec))


def rastro(na_frente=False, denso_na_cabeca=True, deliberado=True, com_mascara=True):
    """A cabeça (círculo) anda para a direita; o rastro fica atrás, salvo mutação."""
    env, a, cabeca, cauda_ = envelope(0, 12, 24), np.zeros((N, L, L)), np.zeros((N, L, L)), np.zeros((N, L, L), bool)
    pos = np.stack([18 + 2 * np.minimum(np.arange(N), 20.), np.full(N, 32.)], 1)          # (x, y)
    for k in range(25):
        x = pos[k, 0]
        d = X - x if na_frente else x - X
        onde = (d >= 3) & (d <= 16) & (abs(Y - 32) <= 2)
        rampa = (17 - d) / 14 if denso_na_cabeca else (d - 2) / 14
        a[k] = np.where(onde, np.clip(rampa, 0, 1), 0) * env[k]
        cabeca[k] = disco(32, x, 2) * env[k]
        cauda_[k] = onde
    return cena((a, AMARELO), (cabeca, BRANCO), mascaras=dict(rastro=cauda_) if com_mascara else None,
                ancora=dict(origem='osso da fixture', trajetoria_px=pos, mao_px=pos, escala_px=32, evento_ms=0),
                contexto=dict(rastro_deliberado=True) if deliberado else None)


def mao_com_brilho(solta=(), cima=16):
    """Brilho preso à mão; nos quadros `solta` ele fica `cima` px acima dela."""
    env = envelope(3, 9, 30)
    mao = np.stack([16 + np.minimum(np.arange(N), 20) * .5, np.full(N, 48.)], 1)           # (x, y)
    a = np.stack([disco(48 - (cima if k in solta else 0), mao[k, 0], 3) for k in range(N)]) * env[:, None, None]
    return cena((a, AMARELO), ancora=dict(origem='osso da mão', mao_px=mao, escala_px=32, evento_ms=3 * Q))


BRACO = (Y >= 44) & (Y < 52) & (X >= 4) & (X < 30)


def com_braco(veu=False):
    """Braço neutro, igual nos dois passes. O véu é a mutação."""
    S = np.full((L, L, 3), .3)
    S[BRACO] = .55
    camadas = [(camada(disco(20, 48, 7), envelope(3, 9, 18)), AMARELO)]
    if veu:
        camadas.append((camada((Y >= 40) & (Y < 56) & (X >= 2) & (X < 32), envelope(3, 9, 18)), BRANCO))
    return cena(*camadas, mascaras={'corpo:braco': BRACO}, fundo=S)


# ------------------------------------------------------------------ leitura
def med(c, nome, **kw):
    return m.medir(c, **kw)['medidas'][nome]


def valor(c, nome, **kw):
    x = med(c, nome, **kw)
    assert x['estado'] == 'medido', f'{nome}: {x["estado"]}, {x["motivo"]}'
    return x['valor']


def sem_numero(c, nome, estado, **kw):
    x = med(c, nome, **kw)
    assert x['estado'] == estado and x['valor'] is None and x['motivo'], (nome, x)


def compara(a, b, variavel='tempo', registro=REGISTRO, janela=(0, (N - 1) * Q)):
    a.contexto[variavel], b.contexto[variavel] = 'a', 'b'
    r = m.comparar(a, b, variavel=variavel, janela_ms=janela, registro=registro)
    json.dumps(r, allow_nan=False)
    return r


def mudaram(r):
    return sorted(k for k, x in r['medidas'].items() if x.get('mudou'))


# ------------------------------------------------------------------ geometria: indicador, anel, sem hitbox
def teste_indicador_deslocado_com_area_igual():
    alvo, certo, torto = disco(32, 40, 10), disco(32, 40, 10), disco(32, 52, 10)
    assert certo.sum() == torto.sum()
    a, b = m.geometria(certo, alvo), m.geometria(torto, alvo)
    assert a['desloca']['valor'] == 0 and a['iou']['valor'] == 1
    assert abs(b['desloca']['valor'] - 12 / np.sqrt(alvo.sum() / np.pi)) < .02 and b['desloca']['valor'] > b['desloca']['incerteza']
    assert b['iou']['valor'] < .4 and b['excedente']['valor'] > .5 and b['omissao']['valor'] > .5, {k: b[k]['valor'] for k in ('iou', 'excedente', 'omissao')}


def teste_anel_legitimo_nao_vira_deslocamento_nem_omissao():
    anel = disco(32, 40, 12) & ~disco(32, 40, 9)
    r = m.geometria(anel, anel)
    assert (r['iou']['valor'], r['desloca']['valor'], r['omissao']['valor'], r['vazado_preenchido']['valor']) == (1, 0, 0, 0), r
    cheio = m.geometria(disco(32, 40, 12), anel)
    assert cheio['vazado_preenchido']['valor'] == 1 and cheio['desloca']['valor'] < .05


def teste_sem_hitbox_nao_tem_numero():
    r = m.medir(impacto())['medidas']
    for k in ('iou', 'desloca', 'excedente', 'omissao', 'vazado_preenchido'):
        assert r[k]['estado'] == 'ausente' and r[k]['valor'] is None and r[k]['motivo'], (k, r[k])


# ------------------------------------------------------------------ tempo
def teste_controle_contra_si_mesmo_nao_muda():
    r = compara(impacto(), impacto())
    assert r['estado'] == 'comparavel' and not mudaram(r), (r['estado'], r['motivos'], mudaram(r))


def teste_pico_atrasado_com_duracao_igual():
    fixo = lambda pico: np.where(envelope(3, pico, 18) > 0, .3 + .7 * envelope(3, pico, 18), 0.)      # visível do 3 ao 18, com o pico onde for
    a, b = impacto(env=fixo(9)), impacto(env=fixo(15))
    vivos = lambda c: np.flatnonzero(c.D.max((1, 2)) > m.VISTO)[[0, -1]].tolist()
    assert vivos(a) == vivos(b) == [3, 18], 'a fixture devia ter a mesma duração visível'
    assert abs(valor(a, 'inicio') - valor(b, 'inicio')) <= Q and abs(valor(b, 'pico_ms') - valor(a, 'pico_ms') - 200) <= Q
    r = compara(a, b)
    x = r['medidas']['pico_ms']
    assert x['mudou'] is True and abs(x['diferenca'] - 200) <= Q, x


def teste_cauda_longa_com_pico_igual():
    a, b = impacto(), cauda()
    assert valor(a, 'pico_ms') == valor(b, 'pico_ms')
    da, db = (valor(c, 'queda') + valor(c, 'dissipacao') for c in (a, b))
    assert db - da >= 8 * Q, (da, db)
    r = compara(a, b)
    assert 'pico_ms' not in mudaram(r) and {'queda', 'dissipacao'} & set(mudaram(r)), mudaram(r)


def teste_continuo_nao_tem_pico_nem_cauda():
    c = impacto(env=np.ones(N), contexto=dict(ciclo=True))
    for k in ('inicio', 'pico_ms', 'queda', 'dissipacao', 'cauda'):
        sem_numero(c, k, 'nao_aplicavel')


def teste_normalizar_pela_duracao_nao_esconde_atraso():
    a, b = impacto(n=40), impacto(n=80, ritmo=2)                       # mesma forma e cena, tudo no dobro do tempo
    assert abs(valor(a, 'pico') - valor(b, 'pico')) < .05, 'a fixture devia ter o mesmo pico relativo'
    r = compara(a, b)
    x = r['medidas']['pico_ms']
    assert x['mudou'] is True and abs(x['diferenca'] - 300) <= 2 * Q, x


def teste_normalizar_pelo_pico_nao_esconde_atraso():
    a, b = impacto(), impacto(pico=15, forca=.6)
    x = compara(a, b)['medidas']['pico_ms']
    assert x['mudou'] is True and abs(x['diferenca'] - 200) <= Q, x


# ------------------------------------------------------------------ foco, corpo
def teste_secundario_passa_a_chamar_mais_que_o_foco():
    a, b = foco_e_secundario(FRACO, 3), foco_e_secundario(BRANCO, 9)
    assert valor(a, 'foco_sobre_secundario') > 0 > valor(b, 'foco_sobre_secundario')
    assert abs(valor(a, 'foco_dL') - valor(b, 'foco_dL')) < 1e-6, 'o foco não mudou'


def teste_braco_oculto_com_malha_neutra_e_janela():
    a, b = com_braco(), com_braco(True)
    assert np.array_equal(a.S, b.S)
    assert valor(a, 'corpo_coberto:braco') == 0 and valor(b, 'corpo_coberto:braco') > .9
    x = med(b, 'corpo_coberto:braco')
    (de, ate), = x['trechos_ms']
    assert 100 - 1 <= de <= 200 and 400 <= ate <= 600 + 1 and de <= x['pior_ms'] <= ate, x
    fora = med(b, 'corpo_coberto:braco', janela_ms=(667, 1200))
    assert not fora['valor'] and not fora.get('trechos_ms'), fora


# ------------------------------------------------------------------ origem e rastro
def teste_origem_solta_e_localizada_na_janela():
    a, b = mao_com_brilho(), mao_com_brilho(solta=range(12, 19))
    assert valor(a, 'origem_distancia') < .05
    for janela, solta in (((3 * Q, 11 * Q), False), ((12 * Q, 18 * Q), True), ((19 * Q, 30 * Q), False)):
        d = valor(b, 'origem_distancia', janela_ms=janela)
        assert abs(d - (.5 if solta else 0)) < .05, (janela, d)


def teste_origem_solta_no_meio_aparece_sem_escolher_a_janela():
    a, b = mao_com_brilho(), mao_com_brilho(solta=range(12, 19))
    a.contexto['posicao'], b.contexto['posicao'] = 'a', 'b'
    r = m.comparar(a, b, variavel='posicao', janela_ms=(0, 39 * Q), registro=REGISTRO)
    assert {k for k in mudaram(r) if k.startswith(('origem', 'radialidade', 'expansao'))}, f'na cena inteira nada de origem ou espaço mudou: {mudaram(r)}'


def teste_rastro_na_frente_de_quem_solta():
    a, b = rastro(), rastro(na_frente=True)
    assert valor(a, 'rastro_atras') > .1 and valor(b, 'rastro_atras') < -.1


def teste_rastro_com_densidade_invertida_muda_alguma_medida():
    a, b = rastro(), rastro(denso_na_cabeca=False)
    assert np.allclose(np.sort(a.D.reshape(N, -1)), np.sort(b.D.reshape(N, -1))), 'a mutação devia guardar área e energia'
    r = compara(a, b, variavel='forma')
    assert r['estado'] == 'comparavel' and mudaram(r), f'rastro invertido (denso na ponta) não muda nenhuma medida: {r["estado"]} {r["motivos"]}'


def teste_rastro_deliberado_longo_nao_vira_origem_solta():
    c = rastro()
    assert valor(c, 'rastro_atras') > .1 and valor(c, 'origem_distancia') < .1
    sem = rastro(com_mascara=False)
    sem_numero(sem, 'origem_distancia', 'inconclusivo')
    sem_numero(sem, 'rastro_atras', 'ausente')


# ------------------------------------------------------------------ comparação honesta
def teste_sem_registro_do_catalogo_e_inconclusiva():
    for registro in (None, REGISTRO | dict(compatibilidade='incompativel'), REGISTRO | dict(hash='')):
        r = compara(impacto(), impacto(pico=15), registro=registro)
        assert r['estado'] == 'inconclusivo' and r['motivos'] and not mudaram(r), (registro, r['estado'], mudaram(r))


def teste_dois_fatores_trocados_invalidam():
    a, b = impacto(), impacto(pico=15, fundo=np.full((L, L, 3), .5))
    r = compara(a, b)
    assert r['estado'] == 'invalido' and not mudaram(r), (r['estado'], r['motivos'])


if __name__ == '__main__':
    testes = [(n, f) for n, f in list(globals().items()) if n.startswith('teste_') and callable(f)]
    passaram = 0
    for nome, f in testes:
        try:
            f()
            passaram += 1
            print('ok', nome)
        except Exception as e:
            print('FALHOU', nome, type(e).__name__, str(e)[:250])
    print(f'{passaram}/{len(testes)} passaram')
    sys.exit(passaram != len(testes))
