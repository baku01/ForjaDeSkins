"""O lugar das divergências de um efeito (OpenCV) em forja/medidas_vfx.py, sobre formas sintéticas. Sem cliente, sem rede. Rode python -B -m testes.teste_opencv_vfx.

Cada mutação tem um controle ao lado: o controle não acusa nada, e a mutação é achada no lugar onde foi posta.
"""
import contextlib
import json
import sys
import tempfile
from functools import cache
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from forja import medidas_vfx as m

L = 96
Y, X = np.mgrid[0:L, 0:L]
T = np.arange(6) * 100.
REGISTRO = dict(fonte='fixture', registro='sintetico', versao='1', hash='x', compatibilidade='compativel')


def disco(x, y, r):
    return (X - x) ** 2 + (Y - y) ** 2 <= r * r


def anel(fora=30, dentro=20, x=48, y=48):
    return disco(x, y, fora) & ~disco(x, y, dentro)


def cena(mascara, cor=(1, .85, .2), corpo=None, vivos=range(1, 5), **contexto):
    """mascara: (h, w), ou uma por quadro em {quadro: máscara}; o resto dos quadros de `vivos` usa a chave None."""
    M = mascara if isinstance(mascara, dict) else {None: mascara}
    S = np.full((L, L, 3), .3)
    I = np.broadcast_to(S, (len(T), L, L, 3)).copy()
    for q in vivos:
        I[q][M.get(q, M[None])] = cor
    return m.Cena(T, I, S, {f'corpo:{k}': x for k, x in (corpo or {}).items()}, contexto=contexto)


def compara(a, b, registro=REGISTRO, variavel='forma', janela=(0, 500)):
    a.contexto[variavel], b.contexto[variavel] = 'a', 'b'
    r = m.comparar(a, b, variavel=variavel, janela_ms=janela, registro=registro)
    json.dumps(r, allow_nan=False)
    return r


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


def teste_o_lugar_soma_o_mesmo_que_a_medida():
    alvo, visto, enfeite = anel(), anel(x=52) | disco(10, 10, 5), disco(10, 10, 5) | disco(48, 20, 4)
    g, r = m.geometria(visto, alvo, enfeite), m.localizar(visto, alvo, enfeite)['divergencias']
    assert abs(r['falta']['area_px'] / alvo.sum() - g['omissao']['valor']) < 1e-9 and abs(r['sobra']['area_px'] / alvo.sum() - g['excedente']['valor']) < 1e-9
    assert not any(perto(x['centro_px'], (10.5, 10.5), 3) for x in r['sobra']['componentes']), 'enfeite declarado não é sobra'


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


# ------------------------------------------------------------------ corpo
def teste_sobreposicao_por_parte():
    braco, perna = (X < 40) & (abs(Y - 48) <= 5), (Y > 85) & (X > 80)
    c = cena(disco(30, 48, 10), corpo=dict(braco=braco, perna=perna))
    r = m.medir(c)
    json.dumps(r, allow_nan=False)
    x, = r['tela']['efeito']['componentes']
    comum = (disco(30, 48, 10) & braco).sum()
    assert set(x['sobre']) == {'braco', 'personagem'} and abs(x['sobre']['braco']['fracao_da_parte'] - comum / braco.sum()) < 1e-9
    assert r['tela']['corpo']['braco']['area_px'] == comum and r['tela']['corpo']['perna']['quantos'] == 0
    assert abs(r['tela']['corpo']['braco']['area_px'] / braco.sum() - r['medidas']['corpo_coberto:braco']['valor']) < 1e-9
    assert '3D' in r['tela']['limite'] and 'não aprova' in r['tela']['limite']


def teste_sem_mascara_ou_sem_area_vira_lacuna():
    r = m.medir(cena(disco(30, 48, 10)))['tela']
    assert any('sem máscara de corpo' in x for x in r['lacunas']) and any('sem área esperada' in x for x in r['lacunas']) and r['geometria'] is None
    r = m.medir(cena(disco(30, 48, 10), corpo=dict(mao=np.zeros((L, L), bool))))['tela']
    assert any('mao: fora da imagem' in x for x in r['lacunas']) and r['corpo']['mao']['estado'] == 'ausente'


def teste_no_plano_do_golpe_o_corpo_nao_entra():
    p, matriz = m.plano(L, 1.), [[L, 0, L / 2], [0, -L, L / 2], [0, 0, 1]]
    r = m.medir(cena(disco(48, 48, 20), corpo=dict(braco=disco(64, 48, 9))), esperado=m.forma('circulo', p, raio=14 / L), matriz=matriz, no_plano=p)['tela']['geometria']
    sobra = r['divergencias']['sobra']['componentes']
    assert sobra and not any('sobre' in x for x in sobra), sobra
    assert r['espaco'] == 'plano do golpe' and any('altura' in x for x in r['lacunas'])
    r = m.localizar(disco(48, 48, 25), disco(48, 48, 20), corpo=dict(braco=disco(70, 48, 3)))
    assert 'braco' in r['divergencias']['sobra']['componentes'][0]['sobre']


# ------------------------------------------------------------------ janela e comparação
def teste_o_lugar_respeita_a_janela():
    c = cena({None: disco(30, 30, 8), 4: disco(70, 70, 20)})
    curta, inteira = m.medir(c, janela_ms=(100, 300))['tela'], m.medir(c)['tela']
    assert perto(curta['efeito']['componentes'][0]['centro_px'], (30.5, 30.5)) and curta['janela_ms'] == [100, 300] and curta['instante_ms'] <= 300
    assert perto(inteira['efeito']['componentes'][0]['centro_px'], (70.5, 70.5)) and inteira['quadro'] == 4
    assert m.medir(c, janela_ms=(0, 50))['tela']['estado'] == 'ausente'


def teste_comparacao_localiza_a_mutacao_e_o_controle_fica_limpo():
    base = anel()
    r = compara(cena(base), cena(base))['tela']
    assert r['estado'] == 'comparavel' and r['trechos_ms'] == [] and all(x['quantos'] == 0 for x in r['divergencias'].values())
    r = compara(cena(base), cena({None: base, 3: base | disco(12, 12, 5)}))['tela']
    x, = r['divergencias']['so_b']['componentes']
    assert r['trechos_ms'] == [[300, 300]] and r['instante_ms'] == 300 and perto(x['centro_px'], (12.5, 12.5)) and x['firme'] and r['divergencias']['so_a']['quantos'] == 0
    fora = compara(cena(base), cena({None: base, 3: base | disco(12, 12, 5)}), janela=(0, 200))['tela']
    assert fora['trechos_ms'] == [] and fora['quadros_pareados'] == 3


def teste_mudar_a_cor_nao_vira_mudanca_de_lugar():
    r = compara(cena(anel()), cena(anel(), cor=(.2, .5, 1)), variavel='cor')['tela']
    assert r['divergencias']['aparencia']['area_px'] == anel().sum() and r['divergencias']['so_a']['quantos'] == r['divergencias']['so_b']['quantos'] == 0
    assert r['deslocamento']['conjunto']['valor_px'] == [0, 0]


def teste_comparacao_desloca_por_componente():
    r = compara(cena(disco(30, 48, 9)), cena(disco(38, 48, 9)), variavel='posicao')
    assert perto(r['tela']['deslocamento']['conjunto']['valor_px'], (8, 0), .01) and r['tela']['divergencias']['so_a']['quantos'] == 1


def teste_sem_registro_localiza_mas_nao_conclui_e_dois_fatores_nao_localizam():
    a, b = cena(anel()), cena(anel(x=52))
    r = compara(a, b, registro=None)
    assert r['estado'] == r['tela']['estado'] == 'inconclusivo' and r['tela']['motivo'] and r['tela']['divergencias']['so_b']['quantos']
    r = compara(cena(anel(), cor_do_mapa=1), cena(anel(x=52), cor_do_mapa=2))
    assert r['estado'] == r['tela']['estado'] == 'invalido' and 'divergencias' not in r['tela']


def teste_quadro_sem_par_e_lacuna():
    a, b = cena(anel()), cena(anel())
    b.t = b.t + np.array([0, 0, 0, 0, 40, 40])
    r = compara(a, b)['tela']
    assert r['quadros_sem_par'] == dict(a=2, b=1) and any('sem par' in x for x in r['lacunas']), r


# ------------------------------------------------------------------ contrato
def teste_sem_opencv_as_medidas_sao_as_mesmas():
    a, b = cena(anel(), corpo=dict(braco=disco(20, 48, 8))), cena(anel(x=52), corpo=dict(braco=disco(20, 48, 8)))
    com, par = m.medir(a, esperado=anel()), compara(a, b)
    with patch.dict(sys.modules, cv2=None):
        sem, par_sem = m.medir(a, esperado=anel()), compara(a, b)
        assert m.localizar(anel(), anel())['estado'] == 'inconclusivo'
    assert com['medidas'] == sem['medidas'] and par['medidas'] == par_sem['medidas'] and par['estado'] == par_sem['estado'] == 'comparavel'
    for x in (sem['tela'], par_sem['tela']):
        assert x['estado'] == 'inconclusivo' and 'OpenCV' in x['motivo'] and x['metodo'] is None and 'divergencias' not in x
    assert com['tela']['metodo'].startswith('OpenCV ') and com['tela']['origem'] and com['tela']['geometria']['quadro'] == com['medidas']['iou']['quadro']


def teste_nao_ha_medida_nova_nem_veredito():
    r = m.medir(cena(anel()), esperado=anel())
    assert {n.split(':')[0] for n in r['medidas']} <= set(m.MEDIDAS) and 'tela' not in m.FAMILIAS
    assert not {'aprovado', 'passou', 'ok'} & set(json.dumps(r['tela']).replace('"', ' ').split())


# ------------------------------------------------------------------ o ensaio guarda o lugar, por semente
def ensaio(b=True, registro=REGISTRO, modulo=None, **mais):
    """`ensaiar` inteiro sobre uma captura sintética: em `b`, a semente s ganha uma mancha em x = 12 + 20 s no terceiro quadro. -> (retorno, JSON gravado, tamanho)"""
    from forja import ensaio_vfx
    e = modulo or ensaio_vfx
    lado = lambda nome: dict(projeto='sintetico', clipe='spell1', **(dict(desligadas=['x']) if nome == 'b' else {}))

    @contextlib.contextmanager
    def abrir(x):
        muta = bool(x['desligadas'])
        yield SimpleNamespace(P=SimpleNamespace(fps=10., muta=muta), v=None, toca=[dict(efeito='e', osso='o', quadro=0, voo=None, fonte='grafo')], fora=[], lado=x, camadas=[])

    def capturar(P, v, toca, quadros, cameras, fundos, px=(L,), sementes=(0,), **_):
        for q in quadros:
            for s in sementes:
                for f, cor in fundos.items():
                    n = px[0]
                    y, x = np.mgrid[0:n, 0:n] * L / n
                    corpo = np.broadcast_to(np.asarray(cor, float), (n, n, 3)).copy()
                    onde = (x - 48) ** 2 + (y - 48) ** 2 <= 20 ** 2
                    if P.muta and q == 12:
                        onde = onde | ((x - 12 - 20 * s) ** 2 + (y - 12) ** 2 <= 25)
                    com = corpo.copy()
                    com[onde] = (1, .85, .2)
                    yield dict(condicao=dict(fundo=f, semente=s), passes=dict(composicao=com, corpo=corpo), mascaras=dict(corpo=x < 48), relogio=dict(ms=q * 100.), confere=dict(mascara_refaz_o_corpo=True, profundidade_igual_nos_fundos=True))

    trocas = [patch.object(e, 'abrir', abrir), patch.object(e, '_registro', lambda _: registro), patch.object(e, 'ProjetoExportado', lambda *_, **__: SimpleNamespace(pasta=Path('sintetico'))), patch.object(e, '_marca', lambda _: {}),
              patch.object(e, 'ancora', lambda *_: dict(origem='osso da fixture', centro_px=(48, 48))), patch.object(e, '_linha', lambda *_: None), patch.object(e.folhas, 'gravar', lambda *_: []),
              patch.object(e.cv, 'capturar', capturar), patch.object(e.cv, '_camera', lambda *_: (100., (0, 0, 0))), patch.object(e.cv, 'medir_passes', lambda _: dict(x=1.))]
    with contextlib.ExitStack() as p, tempfile.TemporaryDirectory() as t:
        for x in trocas:
            p.enter_context(x)
        r = e.ensaiar(lado('a'), lado('b') if b else None, px=L, quadros=[10., 11., 12., 13.], fundos=dict(escuro=(.1, .1, .1), medio=(.4, .4, .4)), saida=Path(t) / 'x.png', **mais)
        texto = (Path(t) / 'x.json').read_text(encoding='utf8')
    return r, json.loads(texto), len(texto)


completo = cache(ensaio)                                                # dois testes leem o mesmo ensaio, e nenhum o altera


def teste_ensaio_guarda_o_lugar_por_semente():
    r, gravado, _ = completo()
    json.dumps(r['tela'], allow_nan=False)
    assert gravado['tela'] == json.loads(json.dumps(r['tela']))
    tela = gravado['tela']
    assert set(tela['pares']) == set(tela['lados']) == {'escuro', 'medio'} and tela['procedencia']['registro'] == REGISTRO and 'não é o jogo' in tela['procedencia']['simulado']
    for f in tela['pares']:
        assert [x['semente'] for x in tela['pares'][f]] == [x['semente'] for x in tela['lados'][f]['a']] == [x['semente'] for x in tela['lados'][f]['b']] == [0, 1, 2]
        for s, x in enumerate(tela['pares'][f]):
            so_b, = x['divergencias']['so_b']['componentes']
            assert perto(so_b['centro_px'], (12.5 + 20 * s, 12.5), .1), 'o lugar de cada sorteio é o dele, sem média'
            assert x['fundo'] == f and x['variavel'] == 'desligadas' and x['estado'] == 'comparavel' and x['quadro'] == dict(a=2, b=2) and x['quadro_do_clipe'] == dict(a=12., b=12.) and x['instante_ms'] == 1200
            assert x['metodo'].startswith('OpenCV ') and x['origem'] and x['janela_ms'] == [1000, 1300] and '3D' in x['limite']
        assert all(x['lado'] == k and x['efeito']['quantos'] == 1 + (k == 'b') for k in 'ab' for x in tela['lados'][f][k])


def teste_ensaio_nao_muda_a_dispersao_nem_guarda_pixels():
    r, gravado, tamanho = completo()
    for f in r['sequencia']:
        assert all('tela' not in x for y in r['sequencia'][f].values() for x in (y, *y.values())) and set(r['comparacao'][f]) == {'estado', 'motivos', 'mudou_fora', 'medidas'}
        assert {n.split(':')[0] for y in r['sequencia'][f].values() for n in y} <= set(m.MEDIDAS)

    def maior(x):
        filhos = list(x.values()) if isinstance(x, dict) else x if isinstance(x, list) else []
        return max([len(x) if isinstance(x, list) else 0, *map(maior, filhos)])
    assert maior(gravado['tela']) <= m.LISTADOS and tamanho < 400_000, (maior(gravado['tela']), tamanho)


def teste_ensaio_de_um_lado_e_sem_conclusao():
    r, gravado, _ = ensaio(b=False, sementes=(0,))
    assert 'comparacao' not in r and gravado['tela']['pares'] == dict(escuro=[], medio=[]) and list(gravado['tela']['lados']['escuro']) == ['a'] and gravado['tela']['procedencia']['registro'] is None
    x = ensaio(registro={}, sementes=(1,))[1]
    assert x['comparacao']['escuro']['estado'] == x['tela']['pares']['escuro'][0]['estado'] == 'inconclusivo' and x['tela']['pares']['escuro'][0]['semente'] == 1
    with patch.dict(sys.modules, cv2=None):
        x, = ensaio(sementes=(0,))[1]['tela']['pares']['escuro']
    assert x['estado'] == 'inconclusivo' and 'OpenCV' in x['motivo'] and x['quadro_do_clipe'] is None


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
