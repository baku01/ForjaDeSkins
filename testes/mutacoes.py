"""Mutações da camada sintética: gera o defeito, confirma por conta própria e só então pergunta ao motor.

    .venv/bin/python -B -m testes.mutacoes --json [--id ID] [--semente 37] [--rapido] [--incorporar ARQUIVO]

Tudo é sintético e fica na memória: não abre a base da Riot, não lê o cache e não grava nada. O detector recebe só os dados
(cópias descartáveis), nunca o ID, o operador ou o gabarito. Motor ausente, erro ou controle saudável não aprovado dá
`inconclusiva`, nunca detecção. O contrato de 100 ms é deste ensaio, não uma regra do jogo."""
import argparse
import copy
import hashlib
import importlib
import json
import random
import sys
import time

import numpy as np

VERSAO = 1
N, FPS = 32, 30.
MS = 1000 / FPS
CLIPE = 'principal:run'
CONTRATO = dict(inicio_ms=100., duracao_ms=100., tolerancia_ms=MS, limiar=.875, origem_ms=0., origem_referencia_ms=0.)
INTENSIDADES = ('abaixo', 'entorno', 'acima')
RESULTADOS = ('detectada', 'escapou', 'inconclusiva', 'equivalente', 'invalida', 'causa_errada', 'controle')
CAMADAS = ('sintetica', 'exportacao', 'portao')
CAMPOS_CASO = ('id', 'propriedade', 'verificacao', 'operador', 'dominio', 'camada', 'resultado', 'localizado')

# Limite mínimo por grandeza: o mesmo número vai ao motor como tolerância e define as intensidades.
# `abaixo` fica dentro dele e é controle; `entorno` passa por pouco; `acima` passa com folga.
LIMITES = dict(razao=.02, graus=2., cm=.5, m=.005, fracao=.02, quadros=1, cor=2 / 255, fase_ms=MS)
ESCALA = dict(abaixo=.5, entorno=1.5, acima=8.)
AMOSTRAS = dict(abaixo=1, entorno=2, acima=10)          # deslocamentos no tempo, com tolerância de 1 amostra

OBRIGATORIOS = (
    'atrasar antecipar prolongar encurtar deslocar_pico remover_recuperacao pausa pico_curto tremor inversao oscilacao amortecimento_incorreto retorno_abrupto '
    'deslocar_janela_preservando_histograma trocar_ordem_de_trechos alterar_fase_entre_canais inverter_lado deslocar_pivo trocar_eixo redistribuir_pesos '
    'torcao_localizada proporcao espessura area secao interpenetracao evento_omitir evento_duplicar evento_reordenar evento_deslocar evento_encurtar '
    'evento_persistir trocar_ancora material romper_vinculo variante_errada herdado trocar_canais mascara textura passe uv alfa emissao cor_local '
    'curva_de_ativacao espaco_de_cor perda_de_visibilidade_dois_quadros retirar_canal truncar_clipe esvaziar_regiao_protegida prova_vencida').split()


# ------------------------------------------------------------------ séries
def pulso(a, b, v=.75, n=N):
    r = np.ones(n)
    r[a:b + 1] = v
    return r


def serie(valores, propriedade='tronco_comprimento', regiao='tronco', lado='c', unidade='razao', fps=FPS):
    vs = [None if x is None else float(x) for x in valores]
    return dict(propriedade=propriedade, regiao=regiao, lado=lado, clipe=CLIPE, variante=None, unidade=unidade, valores=vs, fps=fps,
                contexto=dict(clipe=CLIPE, regiao=regiao, lado=lado, variante=None, quadros=len(vs)))


def _familias(semente):
    """`calibracao`: a forma do ensaio de referência. `reserva`: outra forma (rampa), outro lugar e outra profundidade, tirados da semente."""
    rng = random.Random(semente)
    a, v = rng.randint(5, 7), rng.choice((.7, .72, .78))
    r = np.ones(N)
    r[a:a + 7] = 1 - (1 - v) * np.array([.55, .8, 1., 1., .9, .75, .55])
    return dict(calibracao=(pulso(3, 5), 3, 5), reserva=(r, a, a + 6))


def _ativos(v):
    return np.flatnonzero(np.asarray(v, float) < CONTRATO['limiar'])


def _desloca(v, d):
    r = np.ones(len(v))
    q = np.flatnonzero(v != 1)
    r[np.clip(q + d, 0, len(v) - 1)] = v[q]
    return r


# Cada operador temporal: (curva, a, b, amostras, delta, rng) -> curva nova. `a..b` é o trecho ativo da curva saudável.
def atrasar(v, a, b, k, d, rng):
    return _desloca(v, k)


def antecipar(v, a, b, k, d, rng):
    return _desloca(v, -min(k, a))


def prolongar(v, a, b, k, d, rng):
    r = v.copy()
    r[b + 1:b + 1 + k] = v[b]
    return r


def encurtar(v, a, b, k, d, rng):
    r = v.copy()
    r[max(a, b + 1 - k):b + 1] = 1
    return r


def deslocar_pico(v, a, b, k, d, rng):
    """Tira `d` de profundidade do ponto mais fundo e põe dois quadros adiante."""
    r = v.copy()
    q = a + int(v[a:b + 1].argmin())
    para = q + 2 if q + 2 <= b else q - 2
    r[q] += d
    r[para] -= d
    return r


def remover_recuperacao(v, a, b, k, d, rng):
    r = v.copy()
    r[b + 1:] = 1 - d
    return r


def pausa(v, a, b, k, d, rng):
    return np.r_[v[:a + 1], np.full(k, v[a]), v[a + 1:]][:len(v)]


def pico_curto(v, a, b, k, d, rng):
    r = v.copy()
    r[24] = 1 - d
    return r


def tremor(v, a, b, k, d, rng):
    r = v.copy()
    for q in range(16, 28):
        r[q] += d * (1 if q % 2 else -1) * rng.uniform(.8, 1.)
    return r


def inversao(v, a, b, k, d, rng):
    r = v.copy()
    r[a:b + 1] = 2 - v[a:b + 1]
    return r


def oscilacao(v, a, b, k, d, rng):
    r = v.copy()
    q = np.arange(len(v) - b - 1)
    r[b + 1:] += d * np.sin(q * np.pi / 3)
    return r


def amortecimento_incorreto(v, a, b, k, d, rng):
    r = v.copy()
    q = np.arange(len(v) - b - 1)
    r[b + 1:] -= d * np.exp(-q / 6)
    return r


def retorno_abrupto(v, a, b, k, d, rng):
    """A saudável deste operador volta em rampa; a mutada volta de um quadro para o outro."""
    r = rampa_de_volta(v, a, b)
    r[b + 1:b + 7] += (1 - r[b + 1:b + 7]) * min(1., d / (1 - v[a:b + 1].min()))
    return r


def rampa_de_volta(v, a, b):
    r = v.copy()
    r[b + 1:b + 7] = np.linspace(v[b], 1, 8)[1:-1]
    return r


def deslocar_janela_preservando_histograma(v, a, b, k, d, rng):
    return np.roll(v, k)


def trocar_ordem_de_trechos(v, a, b, k, d, rng):
    r = v.copy()
    m = b - a + 1
    r[a:b + 1], r[20:20 + m] = v[20:20 + m].copy(), v[a:b + 1].copy()
    return r


def torcao_localizada(v, a, b, k, d, rng):
    r = v.copy()
    r[18:21] += d
    return r


def truncar_clipe(v, a, b, k, d, rng):
    return v[:len(v) - k]


# operador: (função, unidade do delta, família de causa, o que o achado pode chamar a causa)
_FORMA = ('valor', 'desvio', 'forma', 'tronco_comprimento', 'amplitude')
TEMPORAIS = dict(
    atrasar=(atrasar, 'quadros', ('inicio', 'atraso', 'fase')),
    antecipar=(antecipar, 'quadros', ('inicio', 'atraso', 'adiant', 'fase')),
    prolongar=(prolongar, 'quadros', ('duracao',)),
    encurtar=(encurtar, 'quadros', ('duracao',)),
    deslocar_pico=(deslocar_pico, 'razao', _FORMA + ('pico',)),
    remover_recuperacao=(remover_recuperacao, 'razao', _FORMA + ('recupera', 'retorno', 'duracao')),
    pausa=(pausa, 'quadros', ('duracao', 'pausa')),
    pico_curto=(pico_curto, 'razao', _FORMA + ('pico',)),
    tremor=(tremor, 'razao', _FORMA + ('tremor', 'oscila')),
    inversao=(inversao, 'razao', _FORMA + ('inver', 'sinal', 'inicio')),
    oscilacao=(oscilacao, 'razao', _FORMA + ('oscila',)),
    amortecimento_incorreto=(amortecimento_incorreto, 'razao', _FORMA + ('amortec', 'recupera')),
    retorno_abrupto=(retorno_abrupto, 'razao', _FORMA + ('retorno', 'abrupt')),
    deslocar_janela_preservando_histograma=(deslocar_janela_preservando_histograma, 'quadros', ('inicio', 'atraso', 'fase')),
    trocar_ordem_de_trechos=(trocar_ordem_de_trechos, 'quadros', ('inicio', 'atraso', 'ordem', 'fase')),
    torcao_localizada=(torcao_localizada, 'graus', ('valor', 'desvio', 'torcao', 'forma')),
    truncar_clipe=(truncar_clipe, 'quadros', ('quadros', 'trunc', 'comprimento', 'cobertura', 'duracao')))
SEM_INTENSIDADE = ('inversao', 'trocar_ordem_de_trechos')          # trocas inteiras: não há versão pequena
SEMPRE_EM_AMOSTRAS = ('atrasar', 'antecipar', 'prolongar', 'encurtar', 'pausa', 'deslocar_janela_preservando_histograma', 'trocar_ordem_de_trechos', 'truncar_clipe')


# ------------------------------------------------------------------ campos, material, eventos
def _textura(semente):
    t = np.random.default_rng(semente).uniform(.2, .8, (8, 8, 4))
    t[..., 3] = 1.
    return t


def _material(semente):
    y, x = np.mgrid[0:8, 0:8] / 7
    return dict(vinculos={'Body': 'pele', 'Head': 'rosto'}, shader='Skinned', passe='opaco', textura=_textura(semente), espaco='srgb',
                mascara=np.where(x < .5, 1., 0.), uv=np.stack([x, y], -1).reshape(-1, 2), alfa=[1.] * N, emissao=[0.] * 8 + [.8] * 8 + [0.] * 16,
                cor=[.6] * N, visibilidade=[1.] * N, fps=FPS)


def _mexe(campo, f):
    def faz(m, d):
        m[campo] = f(np.array(m[campo], float) if campo not in ('vinculos', 'shader', 'passe', 'espaco') else m[campo], d)
        if campo in ('alfa', 'emissao', 'cor', 'visibilidade'):
            m[campo] = m[campo].tolist()
    return faz


def _em(q, delta):
    def f(v, d):
        v[q] = v[q] + delta * d
        return v
    return f


def _bloco(v, d):
    v[2:4, 2:4, :3] += d
    return v


def _troca_canais(v, d):
    """Mistura R e B num bloco, na proporção que dá o maior desvio pedido."""
    z = v[2:6, 2:6].copy()
    peso = min(1., d / max(float(np.abs(z[..., 0] - z[..., 2]).max()), 1e-9))
    v[2:6, 2:6, 0] += peso * (z[..., 2] - z[..., 0])
    v[2:6, 2:6, 2] += peso * (z[..., 0] - z[..., 2])
    return v


# operador: (campo, mutação(lado, delta), quadros do defeito ou None, região, contínuo?, causa)
MATERIAIS = dict(
    material=('shader', lambda v, d: 'Unlit', None, None, False, ('shader', 'material')),
    romper_vinculo=('vinculos', lambda v, d: {k: x for k, x in v.items() if k != 'Head'}, None, 'Head', False, ('vinculo',)),
    passe=('passe', lambda v, d: 'aditivo', None, None, False, ('passe',)),
    espaco_de_cor=('espaco', lambda v, d: 'linear', None, None, False, ('espaco',)),
    trocar_canais=('textura', _troca_canais, None, None, True, ('textura', 'canal')),
    textura=('textura', _bloco, None, None, True, ('textura',)),
    mascara=('mascara', lambda v, d: np.clip(v - d * (v > 0), 0, 1), None, None, True, ('mascara',)),
    uv=('uv', lambda v, d: v + d, None, None, True, ('uv',)),
    alfa=('alfa', _em(slice(10, 13), -1), (10, 12), None, True, ('alfa',)),
    emissao=('emissao', _em(slice(8, 16), -1), (8, 15), None, True, ('emissao',)),
    cor_local=('cor', _em(slice(20, 23), 1), (20, 22), None, True, ('cor',)),
    curva_de_ativacao=('emissao', lambda v, d: v + d * (np.roll(v, 6) - v) / .8, (8, 21), None, True, ('emissao', 'ativacao')),
    perda_de_visibilidade_dois_quadros=('visibilidade', _em(slice(14, 16), -1), (14, 15), None, False, ('visibilidade',)))

_EVENTOS = [dict(nome='impacto', inicio=6, fim=10), dict(nome='rastro', inicio=14, fim=20)]


def _ev(f):
    def faz(v, k):
        e = copy.deepcopy(v)
        return f(e, k) or e
    return faz


def _set(i, **d):
    def f(e, k):
        for c, s in d.items():
            e[i][c] += s * k
    return _ev(f)


# operador: (campo, saudável, mutação(valor, delta), grandeza ou None se categórico, quadros, causa)
CAMPOS = dict(
    inverter_lado=('lado', 'l', lambda v, d: 'r', None, None),
    deslocar_pivo=('pivo', [0., 0., 1.], lambda v, d: [v[0] + d, v[1], v[2]], 'm', None),
    trocar_eixo=('eixo', [1., 0., 0.], lambda v, d: [0., 1., 0.], None, None),
    redistribuir_pesos=('pesos', [[.7, .3], [.5, .5], [1., 0.]], lambda v, d: [v[0], [v[1][0] + d, v[1][1] - d], v[2]], 'fracao', None),
    proporcao=('proporcao', 1., lambda v, d: v + d, 'razao', None),
    espessura=('espessura', [1., 1., 1., 1.], lambda v, d: [v[0], v[1] - d, v[2], v[3]], 'razao', None),
    area=('area', 1., lambda v, d: v - d, 'razao', None),
    secao=('secao', [1., .9, .8], lambda v, d: [v[0], v[1] + d, v[2]], 'razao', None),
    interpenetracao=('penetracao', 0., lambda v, d: v + d, 'cm', None),
    trocar_ancora=('ancora', 'R_Hand', lambda v, d: 'L_Hand', None, None),
    variante_errada=('variante', '0000000a', lambda v, d: '0000000b', None, None),
    herdado=('herdado', False, lambda v, d: True, None, None),
    evento_omitir=('eventos', _EVENTOS, _ev(lambda e, k: e[:1]), None, (14, 20)),
    evento_duplicar=('eventos', _EVENTOS, _ev(lambda e, k: e + [dict(e[0])]), None, (6, 10)),
    evento_reordenar=('eventos', _EVENTOS, _ev(lambda e, k: [dict(e[0], inicio=14, fim=18), dict(e[1], inicio=6, fim=12)]), None, (6, 20)),
    evento_deslocar=('eventos', _EVENTOS, _set(0, inicio=1, fim=1), 'quadros', (6, 20)),
    evento_encurtar=('eventos', _EVENTOS, _set(1, fim=-1), 'quadros', (14, 20)),
    evento_persistir=('eventos', _EVENTOS, _set(1, fim=1), 'quadros', (14, 30)))


# ------------------------------------------------------------------ catálogo de casos
def _caso(id, operador, dominio, propriedade, motor, args, *, intensidade='acima', valor=None, unidade=None, janela=None, regiao=None,
          causa=(), esperado='reprovado', familia='calibracao', composto=False, confirma=None, **kw):
    return dict(id=id, operador=operador, dominio=dominio, propriedade=propriedade, motor=motor, args=args, kw=kw, intensidade=intensidade, valor=valor,
                unidade=unidade, janela=None if janela is None else [int(janela[0]), int(janela[1])], regiao=regiao, causa=tuple(causa), esperado=esperado,
                familia=familia, composto=composto, confirma=confirma)


def _temporal(id, operador, ref, atual, **kw):
    contrato = kw.pop('contrato', None)
    base = kw.pop('base', None)
    unidade = kw.pop('unidade_serie', 'razao')
    nome = 'tronco_torcao' if unidade == 'graus' else 'tronco_comprimento'
    kw.setdefault('unidade', unidade)
    s = lambda v: serie(v, propriedade=nome, unidade=unidade)
    extra = dict(tolerancia=LIMITES[unidade], base=None if base is None else s(base))
    if contrato:
        extra['contrato'] = dict(contrato)
    return _caso(id, operador, 'temporal', nome, 'forja.temporal:comparar', (s(atual), s(ref)), regiao='tronco', **kw, **extra)


def _janela(ref, novo):
    m = min(len(ref), len(novo))
    q = np.flatnonzero(~np.isclose(ref[:m], novo[:m], rtol=0, atol=1e-12))
    if len(novo) != len(ref):
        q = np.r_[q, np.arange(m, len(ref))]
    return (q[0], q[-1]) if len(q) else None


def gabaritos(semente=37):
    """Todos os casos, deterministas para a semente. Controles primeiro."""
    casos, familias = [], _familias(semente)
    S = familias['calibracao'][0]

    # os pares de referência do contrato
    ref = {'saudavel': ((3, 5, .75), None), 'so_atraso': ((13, 15, .75), ('inicio', 'atraso', 'fase')), 'so_duracao': ((3, 14, .75), ('duracao',)),
           'atraso_e_duracao': ((13, 24, .75), ('inicio', 'atraso', 'duracao', 'fase')), 'antes_tambem_ruim': ((13, 24, .75), ('inicio', 'atraso', 'duracao', 'fase')),
           'variacao_aprovada_no_escopo': ((3, 5, .65), None)}
    for nome, ((a, b, v), causa) in ref.items():
        z = pulso(a, b, v)
        casos.append(_temporal(f'referencia.{nome}', nome, S, z, contrato=CONTRATO, base=z if nome == 'antes_tambem_ruim' else S,
                               intensidade='acima' if causa else 'controle', valor=(b - a + 1) * MS, unidade='ms', janela=(a, b) if causa else None,
                               causa=causa or (), esperado='reprovado' if causa else 'aprovado', composto=nome in ('atraso_e_duracao', 'antes_tambem_ruim'),
                               confirma=('trecho', a, b)))

    for fam, (saud, a, b) in familias.items():
        casos.append(_temporal(f'temporal.saudavel.{fam}', 'saudavel', saud, saud.copy(), intensidade='controle', esperado='aprovado', familia=fam))
        for op, (f, grandeza, causa) in TEMPORAIS.items():
            for nivel in ('acima',) if op in SEM_INTENSIDADE else INTENSIDADES:
                k = AMOSTRAS[nivel]
                if op in ('antecipar', 'encurtar'):
                    k = min(k, a if op == 'antecipar' else b - a + 1)
                d = LIMITES['graus' if grandeza == 'graus' else 'razao'] * ESCALA[nivel]
                base_v, unidade = saud, 'razao'
                if op == 'torcao_localizada':
                    base_v, unidade = (1 - saud) * 40, 'graus'
                if op == 'retorno_abrupto':
                    base_v = rampa_de_volta(saud, a, b)
                novo = f(base_v if op == 'torcao_localizada' else saud, a, b, k, d, random.Random(f'{semente}{fam}{op}{nivel}'))
                em_amostras = op in SEMPRE_EM_AMOSTRAS
                # contagem de quadros não tem folga: clipe truncado é defeito em qualquer intensidade
                dentro = nivel == 'abaixo' and op != 'truncar_clipe'
                contrato = None
                if op in ('atrasar', 'antecipar', 'prolongar', 'encurtar'):
                    q = _ativos(saud)
                    contrato = dict(CONTRATO, inicio_ms=float(q[0] * MS), duracao_ms=float(len(q) * MS))
                casos.append(_temporal(
                    f'temporal.{op}.{fam}.{nivel}', op, base_v, novo, unidade_serie=unidade, contrato=contrato, familia=fam, intensidade=nivel,
                    valor=None if op in SEM_INTENSIDADE else float(k if em_amostras else d), unidade='quadros' if em_amostras else unidade, janela=None if dentro else _janela(base_v, novo),
                    causa=() if dentro else causa, esperado='aprovado' if dentro else 'bloqueio' if op == 'truncar_clipe' else 'reprovado'))
    z = tremor(pulso(13, 15), 13, 15, 0, LIMITES['razao'] * 8, random.Random(semente))
    casos.append(_temporal('temporal.composto.atraso_tremor', 'atrasar+tremor', S, z, causa=('inicio', 'atraso', 'tremor', 'valor', 'desvio', 'forma', 'tronco_comprimento'),
                           janela=_janela(S, z), composto=True, familia='composto', unidade='razao'))

    # fase entre dois canais
    onda = np.sin(2 * np.pi * np.arange(N) / 16)
    canal = lambda v, lado: serie(v, 'joelho_dobra', 'pernas', lado, 'graus')
    for motor, curto in (('forja.temporal:relacionar', 'temporal'), ('forja.relacoes:comparar', 'relacoes')):
        for nivel, k in (('controle', 0), ('abaixo', 1), ('entorno', 2), ('acima', 6)):
            a_, b_ = canal(20 * onda, 'l'), canal(20 * np.roll(onda, 4 + k), 'r')
            dentro = k <= 1
            casos.append(_caso(f'fase.{curto}.{nivel}', 'alterar_fase_entre_canais' if k else 'saudavel', 'relacao', 'joelho_dobra', motor, (a_, b_),
                               intensidade=nivel, valor=k * MS, unidade='ms', janela=None if dentro else (0, N - 1), regiao='pernas',
                               causa=() if dentro else ('atraso', 'fase', 'defasagem'), esperado='aprovado' if dentro else 'reprovado', familia='fase',
                               confirma=('defasagem', 4 + k), contrato=dict(atraso_ms=4 * MS, tolerancia_ms=LIMITES['fase_ms'])))

    # campos não temporais e eventos
    for op, (campo, saud, muta, grandeza, janela) in CAMPOS.items():
        niveis = INTENSIDADES if grandeza else ('acima',)
        tol = LIMITES.get(grandeza, 0)
        casos.append(_caso(f'campo.{op}.saudavel', 'saudavel', 'campo', campo, 'forja.matriz_validacao:comparar', ({campo: copy.deepcopy(saud)}, {campo: copy.deepcopy(saud)}),
                           intensidade='controle', esperado='aprovado', familia=campo, contrato=dict(tolerancia=tol, fps=FPS)))
        for nivel in niveis:
            d = AMOSTRAS[nivel] if grandeza == 'quadros' else tol * ESCALA[nivel] if grandeza else 0
            dentro = bool(grandeza) and nivel == 'abaixo'
            casos.append(_caso(f'campo.{op}.{nivel}', op, 'evento' if campo == 'eventos' else 'campo', campo, 'forja.matriz_validacao:comparar',
                               ({campo: muta(copy.deepcopy(saud), d)}, {campo: copy.deepcopy(saud)}), intensidade=nivel, valor=float(d) if grandeza else None,
                               unidade=grandeza, janela=None if dentro else janela, causa=() if dentro else (campo, 'evento'), familia=campo,
                               esperado='aprovado' if dentro else 'reprovado', contrato=dict(tolerancia=tol, fps=FPS)))
    a_, b_ = dict(proporcao=1.16, espessura=[1., .84, 1., 1.]), dict(proporcao=1., espessura=[1.] * 4)
    casos.append(_caso('campo.composto.proporcao_espessura', 'proporcao+espessura', 'campo', 'proporcao', 'forja.matriz_validacao:comparar', (a_, b_),
                       causa=('proporcao', 'espessura'), familia='composto', composto=True, contrato=dict(tolerancia=LIMITES['razao'], fps=FPS)))

    # material
    M = lambda: _material(semente)
    casos.append(_caso('material.saudavel', 'saudavel', 'material', 'material', 'forja.material_validacao:comparar', (M(), M()), intensidade='controle',
                       esperado='aprovado', familia='material'))
    for op, (campo, muta, janela, regiao, continuo, causa) in MATERIAIS.items():
        for nivel in INTENSIDADES if continuo else ('acima',):
            d = LIMITES['cor'] * {'abaixo': .25, 'entorno': 1.5, 'acima': 40.}[nivel] if continuo else 1.
            z = M()
            _mexe(campo, muta)(z, d)
            dentro = continuo and nivel == 'abaixo'
            casos.append(_caso(f'material.{op}.{nivel}', op, 'material', campo, 'forja.material_validacao:comparar', (z, M()), intensidade=nivel,
                               valor=float(d) if continuo else None, unidade='fracao' if continuo else None, janela=None if dentro else janela, regiao=regiao,
                               causa=() if dentro else causa, esperado='aprovado' if dentro else 'reprovado', familia=campo))
    z = M()
    for op in ('uv', 'alfa'):
        _mexe(MATERIAIS[op][0], MATERIAIS[op][1])(z, .3)
    casos.append(_caso('material.composto.uv_alfa', 'uv+alfa', 'material', 'uv', 'forja.material_validacao:comparar', (z, M()), causa=('uv', 'alfa'),
                       familia='composto', composto=True))

    # o registro inteiro de medidas
    def medida(*series, lacunas=()):
        return dict(series=list(series), lacunas=list(lacunas), dependencias=dict(clipes={CLIPE: dict(quadros=N, variantes=[])}))
    par = lambda: medida(serie(20 * onda, 'joelho_dobra', 'pernas', 'l', 'graus'), serie(20 * onda, 'joelho_dobra', 'pernas', 'r', 'graus'),
                         serie(S, 'tronco_comprimento', 'tronco'))
    casos.append(_caso('registro.saudavel', 'saudavel', 'registro', 'series', 'forja.relacoes:avaliar', (par(), par()), intensidade='controle', esperado='aprovado', familia='registro'))
    sem = par()
    del sem['series'][1]
    vazia = par()
    vazia['series'][2] = serie([None] * N, 'tronco_comprimento', 'tronco')
    casos.append(_caso('registro.retirar_canal', 'retirar_canal', 'registro', 'joelho_dobra', 'forja.relacoes:avaliar', (sem, par()), regiao='pernas',
                       causa=('joelho', 'canal', 'ausen', 'cobertura'), esperado='bloqueio', familia='registro'))
    casos.append(_caso('registro.esvaziar_regiao_protegida', 'esvaziar_regiao_protegida', 'registro', 'tronco_comprimento', 'forja.relacoes:avaliar', (vazia, par()),
                       janela=(0, N - 1), regiao='tronco', causa=('tronco', 'ausen', 'cobertura', 'vazi'), esperado='bloqueio', familia='registro'))
    # prova vencida só existe no portão: fica declarada como lacuna desta camada
    casos.append(_caso('prova.prova_vencida', 'prova_vencida', 'prova', 'assinatura', None, (dict(hash_da_prova='a', hash_atual='b'), dict(hash_da_prova='a', hash_atual='a')),
                       causa=('prova', 'assinatura'), esperado='bloqueio', familia='prova'))
    return casos


# ------------------------------------------------------------------ confirmação independente e julgamento
def canonico(x):
    if isinstance(x, np.ndarray):
        return [list(x.shape), np.round(x, 12).tolist()]
    if isinstance(x, dict):
        return {str(k): canonico(v) for k, v in sorted(x.items())}
    if isinstance(x, (list, tuple)):
        return [canonico(v) for v in x]
    return x.item() if isinstance(x, np.generic) else x


def assinatura(x):
    return hashlib.sha256(json.dumps(canonico(x), sort_keys=True, allow_nan=False).encode()).hexdigest()[:16]


def confirmar(c):
    """Sem usar o motor: (True, texto) se o par é o que o gabarito diz; senão (False, 'equivalente'|'invalida')."""
    atual, ref = c['args'][:2]
    igual = assinatura(atual) == assinatura(ref)
    if c['confirma']:
        if c['confirma'][0] == 'trecho':
            _, a, b = c['confirma']
            q = _ativos(atual['valores'])
            ok = list(q) == list(range(a, b + 1)) and list(_ativos(ref['valores'])) == [3, 4, 5]
            return ok, f'trecho comprimido q{q[0]}..{q[-1]}' if ok else 'invalida'
        x, y = (np.array(s['valores']) for s in (atual, ref))
        k = int(np.argmin([np.abs(np.roll(x, d) - y).sum() for d in range(16)]))
        return k == c['confirma'][1], f'defasagem medida de {k} quadros' if k == c['confirma'][1] else 'invalida'
    if c['operador'] == 'saudavel':
        return igual, 'lados idênticos' if igual else 'invalida'
    if igual:
        return False, 'equivalente'
    if c['operador'] == 'deslocar_janela_preservando_histograma' and sorted(atual['valores']) != sorted(ref['valores']):
        return False, 'invalida'
    return True, f'dados diferem ({assinatura(ref)} -> {assinatura(atual)})'


def par_saudavel(c):
    """A referência contra ela mesma. Na relação entre canais, o segundo canal com a defasagem do contrato."""
    if c['motor'] in ('forja.temporal:relacionar', 'forja.relacoes:comparar'):
        x = c['args'][0]
        return x, dict(c['args'][1], valores=np.roll(x['valores'], 4).tolist())
    return c['args'][1], c['args'][1]


def motor_real(nome):
    modulo, funcao = nome.split(':')
    return getattr(importlib.import_module(modulo), funcao)


def _veredito(bruto):
    """(estado, achados, motivo) de um dict do contrato ou da lista de `relacoes.avaliar`."""
    if isinstance(bruto, list):
        ruins = [x for x in bruto if x['estado'] == 'reprovado']
        duvida = [x for x in bruto if x['estado'] == 'inconclusivo' and x.get('obrigatoria', True)]
        estado = 'reprovado' if ruins else 'inconclusivo' if duvida or not any(x['estado'] == 'aprovado' for x in bruto) else 'aprovado'
        achados = ruins or duvida
        return estado, achados, '; '.join(str(x.get('motivo')) for x in achados[:3])
    if bruto['estado'] not in ('aprovado', 'reprovado', 'inconclusivo'):
        raise ValueError(f'estado fora do contrato: {bruto["estado"]!r}')
    return bruto['estado'], list(bruto['achados']), str(bruto.get('motivo'))


def _chamar(c, motores, lados=None):
    args, kw = copy.deepcopy((lados or c['args'], c['kw']))
    f = motores(c['motor'])
    bruto = f(*args, **kw)
    json.dumps(bruto, allow_nan=False)
    return _veredito(bruto)


def _simplifica(t):
    return str(t).lower().translate(str.maketrans('áàâãéêíóôõúç', 'aaaaeeiooouc'))


def julgar(c, motores=motor_real, controle=None):
    """Um caso. `controle`: memória do veredito do motor no par saudável (referência contra ela mesma)."""
    fps = FPS
    fora = dict(id=c['id'], propriedade=c['propriedade'], verificacao=c['motor'] or 'portao (sem API sintética)', operador=c['operador'], dominio=c['dominio'],
                camada='sintetica', resultado='inconclusiva', localizado=False, semente=None, versao=VERSAO, intensidade=c['intensidade'], valor=c['valor'],
                unidade=c['unidade'], janela=c['janela'], regiao=c['regiao'], familia=c['familia'], composto=c['composto'], controle=None, esperado=c['esperado'],
                erro_ms=None, tempo_ms=0., confirmada=False, bloqueio_errado=False,
                catalogo=dict(fonte='testes.mutacoes (sintético)', registro=c['id'], versao=VERSAO, hash_referencia=assinatura(par_saudavel(c)[1]), hash_atual=assinatura(c['args'][0]),
                              compatibilidade=f'mesmo clipe, variante, unidade e relógio de {fps:g} Hz', incertezas='nada vem da Riot nem do jogo'))
    ok, por_que = confirmar(c)
    fora['evidencia'] = dict(confirmacao=por_que)
    if not ok:
        return fora | dict(resultado=por_que)
    fora['confirmada'] = True
    eh_controle = c['esperado'] == 'aprovado'
    if c['motor'] is None:
        fora['evidencia']['motivo'] = 'sem verificador sintético no contrato; depende da camada portao (--incorporar)'
        return fora
    t0 = time.perf_counter()
    try:
        estado, achados, motivo = _chamar(c, motores)
        if not eh_controle:
            chave = c['id'] if controle is None else assinatura([c['motor'], c['args'][1], c['kw']])
            memo = {} if controle is None else controle
            if chave not in memo:
                memo[chave] = _chamar(c, motores, par_saudavel(c))[0]
            fora['controle'] = memo[chave]
    except Exception as x:                                              # noqa: BLE001  motor ausente ou quebrado é lacuna visível
        fora['tempo_ms'] = round((time.perf_counter() - t0) * 1000, 3)
        fora['evidencia']['erro'] = f'{type(x).__name__}: {str(x)[:200]}'
        return fora
    fora['tempo_ms'] = round((time.perf_counter() - t0) * 1000, 3)
    fora['evidencia'] |= dict(estado=estado, motivo=motivo, achados=achados)
    if eh_controle:
        return fora | dict(resultado='controle', controle=estado, bloqueio_errado=estado != 'aprovado')
    if fora['controle'] != 'aprovado':
        fora['evidencia']['bloqueio'] = 'o motor não aprova o controle saudável: o veredito do defeito não discrimina'
        return fora
    if estado == 'aprovado':
        return fora | dict(resultado='escapou')
    certos = [a for a in achados if any(k in _simplifica(a.get('propriedade')) for k in c['causa'])]
    if estado == 'inconclusivo' and not (c['esperado'] == 'bloqueio' and (certos or any(k in _simplifica(motivo) for k in c['causa']))):
        return fora
    if estado == 'reprovado' and not certos:
        return fora | dict(resultado='causa_errada')

    def no_lugar(a):
        q = a.get('quadros')
        if c['regiao'] and a.get('regiao') not in (None, c['regiao']) and not str(a.get('regiao')).startswith(c['regiao'] + ':'):
            return False
        if c['janela'] is None:
            return q is None and (c['regiao'] is None or a.get('regiao') == c['regiao'])
        return q is not None and q[0] <= c['janela'][1] + 1 and q[1] >= c['janela'][0] - 1
    lugar = [a for a in certos if no_lugar(a)]
    if lugar and c['janela'] is not None:
        fora['erro_ms'] = round(min(abs(a['quadros'][0] - c['janela'][0]) for a in lugar) * 1000 / fps, 3)
    return fora | dict(resultado='detectada', localizado=bool(lugar))


# ------------------------------------------------------------------ relatório
def resumir(casos):
    def conta(xs):
        bom = [x for x in xs if x.get('confirmada', True)]
        controles = [x for x in bom if x.get('esperado') == 'aprovado' or x['resultado'] == 'controle']
        validas = [x for x in bom if x['resultado'] in ('detectada', 'escapou', 'causa_errada', 'inconclusiva') and x not in controles]
        n = len(validas)
        por = {r: sum(x['resultado'] == r for x in validas) for r in ('detectada', 'escapou', 'causa_errada', 'inconclusiva')}
        julgados = [x for x in controles if x['resultado'] == 'controle' and x.get('controle') in (None, 'aprovado', 'reprovado')]
        falsos = sum(x.get('controle') == 'reprovado' or (x.get('controle') is None and bool(x.get('bloqueio_errado'))) for x in julgados)
        return dict(validas=n, **por, localizadas=sum(x['resultado'] == 'detectada' and x['localizado'] for x in validas),
                    taxa_deteccao=round(por['detectada'] / n, 4) if n else None, taxa_escape=round(por['escapou'] / n, 4) if n else None,
                    controles=len(controles), falsos_positivos=falsos, taxa_falsos_positivos=round(falsos / len(julgados), 4) if julgados else None,
                    controles_inconclusivos=sum(x['resultado'] == 'inconclusiva' or x.get('controle') == 'inconclusivo' for x in controles),
                    equivalentes=sum(x['resultado'] == 'equivalente' for x in xs), invalidas=sum(x['resultado'] == 'invalida' for x in xs),
                    custo_ms=round(sum(x.get('tempo_ms') or 0 for x in xs), 3), sem_custo=sum(x.get('tempo_ms') is None for x in xs))
    grupos = {}
    for eixo in ('dominio', 'camada', 'operador', 'propriedade', 'intensidade', 'familia'):
        chaves = sorted({str(x.get(eixo)) for x in casos})
        grupos[eixo] = {k: conta([x for x in casos if str(x.get(eixo)) == k]) for k in chaves}
    return dict(total=conta(casos), por=grupos)


def incorporar(arquivo, existentes=()):
    """Casos de outras camadas, já julgados lá. Nada é reinterpretado; o que faltar no contrato derruba o arquivo."""
    with open(arquivo, encoding='utf8') as f:
        dados = json.load(f)
    casos = dados['casos'] if isinstance(dados, dict) else None
    if not isinstance(casos, list):
        raise ValueError('esperado um JSON com a chave casos (lista)')
    vistos = set(existentes)
    for i, c in enumerate(casos):
        if not isinstance(c, dict) or (falta := [k for k in CAMPOS_CASO if k not in c]):
            raise ValueError(f'caso {i}: ' + ('não é um objeto' if not isinstance(c, dict) else 'faltam ' + ', '.join(falta)))
        if c['resultado'] not in RESULTADOS or c['camada'] not in CAMADAS or not isinstance(c['localizado'], bool):
            raise ValueError(f'caso {c["id"]}: resultado, camada ou localizado fora do contrato')
        if c['id'] in vistos:
            raise ValueError(f'ID repetido: {c["id"]}')
        vistos.add(c['id'])
    json.dumps(casos, allow_nan=False)
    return [dict(tempo_ms=None) | c for c in casos]


def avaliar(semente=37, rapido=False, id=None, incorporado=None, motores=motor_real):
    todos = gabaritos(semente)
    catalogo = dict(tipo='sintético', versao=VERSAO, casos=len(todos), assinatura=assinatura([[c['id'], c['args'], c['kw']] for c in todos]))
    if rapido:
        todos = [c for c in todos if c['intensidade'] in ('acima', 'controle') and c['familia'] != 'reserva']
    if id is not None:
        todos = [c for c in todos if c['id'] == id]
    memo = {}
    casos = [julgar(c, motores, memo) | dict(semente=semente, particao='reserva' if c['familia'] == 'reserva' else 'calibracao') for c in todos]
    if incorporado:
        casos += incorporar(incorporado, [c['id'] for c in casos])
    if id is not None:
        casos = [c for c in casos if c['id'] == id]
        if not casos:
            raise ValueError(f'ID desconhecido: {id}')
    lacunas = []
    for c in casos:
        if c['resultado'] == 'inconclusiva' and c['camada'] == 'sintetica':
            ev = c['evidencia']
            txt = f'{c["verificacao"]}: {ev.get("erro") or ev.get("bloqueio") or ev.get("motivo")}'
            if txt not in lacunas:
                lacunas.append(txt)
    lacunas += [f'operador sem caso nesta execução: {o}' for o in OBRIGATORIOS if not any(o == c['operador'] for c in casos)] if not id else []
    lacunas += [f'camada sem casos: {k}' for k in CAMADAS if not any(c['camada'] == k for c in casos)]
    lacunas += ['material: o limite de 2/255 das intensidades não é passado ao motor (o contrato não define o campo)',
                'material: o contrato não devolve a região de texels; a localização espacial dentro da textura não é verificada',
                'a reserva troca forma, posição e profundidade do pulso temporal; não é amostra independente dos outros domínios',
                'nomes de causa aceitos são apelidos deste avaliador (tabela em testes/mutacoes.py); causa_errada pede conferência',
                'camada sintética: não exporta, não abre portão, não roda no cliente']
    try:
        matriz = motores('forja.matriz_validacao:gerar')(copy.deepcopy(casos))
        json.dumps(matriz, allow_nan=False)
    except Exception as x:                                              # noqa: BLE001
        matriz = None
        lacunas.append(f'matriz não gerada: {type(x).__name__}: {str(x)[:200]}')
    return dict(esquema=1, versao=VERSAO, semente=semente, rapido=rapido, contrato=CONTRATO, limites=LIMITES, catalogo=catalogo,
                casos=casos, resumo=resumir(casos), matriz=matriz, lacunas=lacunas)


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m testes.mutacoes', description=__doc__.splitlines()[0])
    p.add_argument('--json', action='store_true')
    p.add_argument('--id')
    p.add_argument('--semente', type=int, default=37)
    p.add_argument('--rapido', action='store_true')
    p.add_argument('--incorporar', metavar='ARQUIVO')
    a = p.parse_args(argv)
    try:
        r = avaliar(a.semente, a.rapido, a.id, a.incorporar)
    except (ValueError, OSError, KeyError) as x:
        print(f'mutacoes: {x}', file=sys.stderr)
        raise SystemExit(2) from x
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1, allow_nan=False))
        return
    for k, v in r['resumo']['total'].items():
        print(f'{k}: {v}')
    print('lacunas:', *r['lacunas'], sep='\n  ')


if __name__ == '__main__':
    main()
