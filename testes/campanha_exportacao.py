"""Campanha de mutações temporais em cópias sintéticas, antes e depois de exportar, até `estado pode`.

    .venv/bin/python -B -m testes.campanha_exportacao --json [--id ID] [--semente 37]

`--id` aceita o id inteiro ou um prefixo. O gabarito fica no avaliador: quem é avaliado recebe só as séries, a tolerância e o contrato.
Resultado: detectada, escapou, inconclusiva, equivalente, invalida (a mutação não sobreviveu à exportação), causa_errada ou controle.
Os limites são fixados antes do primeiro candidato. Tudo vive em pasta temporária; nada vem da Riot nem do jogo."""
import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from functools import cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from forja import catalogo_comparacao, estado, formatos as fm, integral, integral_medidas as medidas, investiga as inv
from forja.base import banco
from testes import teste_integral as ti
from testes.catalogo_sintetico import base_sintetica, catalogo_pequeno
from testes.teste_cena_validacao import _bin, _clipe
from testes.teste_protecao import pose

N, FPS, CHAVE, PROP = 32, 30., 'principal:run', 'tronco_comprimento'
AMOSTRA_MS = 1000 / FPS
# Fixados antes de qualquer candidato: a folga de valor é a do registro integral, o tempo é uma amostra.
TOLERANCIA = integral.SERIES['tronco']['folga']
CONTRATO = dict(inicio_ms=100., duracao_ms=100., tolerancia_ms=AMOSTRA_MS, limiar=.875)
SAUDAVEL = (3, 5, .75)


def temporal():
    """O módulo sob teste, ou o motivo de não haver."""
    try:
        from forja import temporal as t
        return t, ''
    except ImportError as e:
        return None, f'forja.temporal ausente: {e}'


def curva(*trechos, n=N):
    v = np.ones(n)
    for a, b, x in trechos:
        v[a:b + 1] = x
    return v


def serie(valores, fps=FPS, unidade='razao', prop=PROP):
    return dict(propriedade=prop, regiao='tronco', lado='c', clipe=CHAVE, variante=None, unidade=unidade, fps=fps, metodo='fixture',
                valores=[None if x is None else float(x) for x in valores])


def ruido(valores, semente):
    """Ruído abaixo da resolução: a semente muda os bytes, nunca o veredito."""
    return np.asarray(valores) + np.random.default_rng(semente).uniform(-.0005, .0005, len(valores))


# ------------------------------------------------------------------ o caso e a classificação
def caso(id_, camada, operador, verificacao, janela, propriedade=PROP, unidade='razao', valor=.75, dominio='tempo', esperado='reprovado', intensidade=None):
    return dict(id=id_, propriedade=propriedade, verificacao=verificacao, operador=operador, dominio=dominio, camada=camada, resultado='inconclusiva', localizado=False,
                intensidade=intensidade, valor=valor, unidade=unidade, janela=janela, regiao='tronco', controle={}, esperado=esperado, erro_ms=None, tempo_s=None, evidencia=None)


def _cruza(q, janela):
    return bool(q and janela) and q[0] <= janela[1] and janela[0] <= q[1]


def _erro_ms(q, janela, fps=FPS):
    return None if not (q and janela) else round(max(abs(q[0] - janela[0]), abs(q[1] - janela[1])) * 1000 / fps, 2)


def julga_temporal(c, r, controles, fps=FPS):
    """Classifica a resposta de `temporal`. `controles`: {nome: resposta} de pares que têm de aprovar."""
    c['controle'] = {k: v['estado'] for k, v in controles.items()}
    achados = [a for a in r['achados'] if a.get('quadros')]
    certo = [a for a in achados if _cruza(a['quadros'], c['janela'])]
    c['evidencia'] = dict(estado=r['estado'], motivo=r['motivo'], achados=r['achados'][:6])
    c['localizado'] = bool(certo)
    if certo:
        c['erro_ms'] = min(_erro_ms(a['quadros'], c['janela'], fps) for a in certo)
    if any(v != 'aprovado' for v in c['controle'].values()):
        c['resultado'] = 'inconclusiva'                                     # controle que não passa não prova nada
    elif c['esperado'] == 'aprovado':
        c['resultado'] = {'aprovado': 'controle' if c['operador'] == 'saudavel' else 'equivalente', 'reprovado': 'causa_errada'}.get(r['estado'], 'inconclusiva')
    elif r['estado'] == 'aprovado':
        c['resultado'] = 'escapou'
    elif r['estado'] == 'reprovado':
        c['resultado'] = 'detectada' if certo else 'causa_errada'
    else:
        c['resultado'] = 'inconclusiva'


# ------------------------------------------------------------------ camada sintética: dados exatos contra `temporal`
def _sinteticos(semente):
    ref = curva(SAUDAVEL)
    def comparar(t, atual, referencia=ref, contrato=CONTRATO, fps=FPS, unidade='razao', tolerancia=TOLERANCIA):
        return t.comparar(serie(atual, fps, unidade), serie(referencia, fps, unidade), tolerancia=tolerancia, contrato=contrato)

    ok = lambda t: {'saudavel': comparar(t, ruido(ref, semente))}
    def numerico(id_, trechos, janela, esperado='reprovado', contrato=CONTRATO, op=None, intensidade=None):
        c = caso(f'sintetica:{id_}', 'sintetica', op or id_, 'temporal.comparar', janela, esperado=esperado, intensidade=intensidade)
        yield c, lambda t: julga_temporal(c, comparar(t, ruido(curva(*trechos), semente), contrato=contrato), ok(t) | {'corrigido': comparar(t, ref, contrato=contrato if contrato.get('origem_ms') is None else CONTRATO)})

    yield from numerico('saudavel', [SAUDAVEL], [3, 5], 'aprovado')
    yield from numerico('atraso', [(13, 15, .75)], [13, 15], intensidade=dict(atraso_ms=333.33))
    yield from numerico('duracao', [(3, 14, .75)], [3, 14], intensidade=dict(duracao_ms=400.))
    yield from numerico('composto', [(13, 24, .75)], [13, 24], intensidade=dict(atraso_ms=333.33, duracao_ms=400.))
    yield from numerico('antecipado', [(0, 2, .75)], [0, 2], intensidade=dict(atraso_ms=-100.))
    yield from numerico('uma_amostra', [(4, 6, .75)], [4, 6], 'aprovado', intensidade=dict(atraso_ms=33.33))
    yield from numerico('duas_amostras', [(5, 7, .75)], [5, 7], intensidade=dict(atraso_ms=66.67))
    escopo = CONTRATO | dict(origem_ms=1000 / 3, origem_referencia_ms=0.)       # a variação aceita: o mesmo evento, contado de outro marco
    yield from numerico('aceito_no_escopo', [(13, 15, .75)], [13, 15], 'aprovado', escopo)
    yield from numerico('fora_do_escopo', [(13, 24, .75)], [13, 24], contrato=escopo, intensidade=dict(duracao_ms=400.))
    yield from numerico('sem_contrato', [(13, 24, .75)], [13, 24], contrato=None, op='composto')

    for fps, a, b in ((15., 2, 3), (30., 4, 7), (60., 8, 15)):                  # a mesma janela física: 133,33 a 266,67 ms
        n = int(N * fps / FPS)
        for nome, desloca, esperado in (('igual', 0, 'aprovado'), ('atrasado', int(fps / 3), 'reprovado')):
            c = caso(f'sintetica:ritmo_{int(fps)}hz:{nome}', 'sintetica', f'ritmo_{nome}', 'temporal.comparar', [a + desloca, b + desloca], esperado=esperado, intensidade=dict(fps=fps))
            def roda(t, c=c, fps=fps, a=a, b=b, n=n):
                r30 = curva((a, b, .75), n=n)
                k = CONTRATO | dict(inicio_ms=400 / 3, duracao_ms=400 / 3)
                julga_temporal(c, comparar(t, curva((c['janela'][0], c['janela'][1], .75), n=n), r30, k, fps), {'saudavel': comparar(t, r30, r30, k, fps)}, fps)
            yield c, roda

    for nome, atual, referencia, esperado, janela in (
            ('volta_179', np.full(N, -181.), np.full(N, 179.), 'aprovado', None),
            ('volta_359', np.full(N, -1.), np.full(N, 359.), 'aprovado', None),
            ('dez_graus', np.where(np.isin(np.arange(N), (13, 14, 15)), 10., 0.), np.zeros(N), 'reprovado', [13, 15])):
        c = caso(f'sintetica:angulo:{nome}', 'sintetica', 'angulo', 'temporal.comparar', janela, 'tronco_inclinacao', 'graus', float(atual[14]), 'angulo', esperado)
        def roda(t, c=c, atual=atual, referencia=referencia):
            f = lambda x, y: t.comparar(serie(x, unidade='graus', prop='tronco_inclinacao'), serie(y, unidade='graus', prop='tronco_inclinacao'), tolerancia=2.)
            julga_temporal(c, f(atual, referencia), {'saudavel': f(referencia, referencia)})
        yield c, roda

    buraco = [None if 3 <= q <= 5 else 1. for q in range(N)]
    for nome, atual, op, janela in (('lacuna', buraco, 'lacuna', [3, 5]), ('dois_eventos', curva(SAUDAVEL, (20, 22, .75)), 'sinal_ambiguo', [20, 22]),
                                    ('sem_evento', np.ones(N), 'sinal_ambiguo', None)):
        c = caso(f'sintetica:{nome}', 'sintetica', op, 'temporal.comparar', janela, dominio='cobertura', esperado='nao_aprovado')
        def roda(t, c=c, atual=atual):
            r = comparar(t, atual)
            julga_temporal(c, r, ok(t))
            if r['estado'] == 'inconclusivo':
                c['resultado'] = 'inconclusiva'                              # o certo para lacuna e ambiguidade: nem detecção, nem escape
        yield c, roda

    def pulso(a):
        return serie(curva((a, a + 2, .75)))
    k = dict(defasagem_ms=100., tolerancia_ms=AMOSTRA_MS, limiar=.875)
    for nome, b, esperado, janela in (('em_ordem', 6, 'aprovado', [6, 8]), ('defasado', 12, 'reprovado', [12, 14]), ('invertido', 0, 'reprovado', [0, 2]), ('sem_evento', None, 'nao_aprovado', None)):
        c = caso(f'sintetica:relacao:{nome}', 'sintetica', 'ordem', 'temporal.relacionar', janela, esperado=esperado, dominio='relacao')
        def roda(t, c=c, b=b):
            r = t.relacionar(pulso(3), pulso(b) if b is not None else serie(np.ones(N)), contrato=k)
            julga_temporal(c, r, {'saudavel': t.relacionar(pulso(3), pulso(6), contrato=k)})
        yield c, roda


# ------------------------------------------------------------------ camada exportação: ANM e grafo numa cópia, lidos por fora
def _grafo(P, fps=30., onde='novo'):
    g = _bin([])
    g.entradas = [fm.Entrada(2, fm.H('animationGraphData'), [fm.nu.Campo(fm.H('mClipDataMap'), 134, [(fm.H('Run'), _clipe('anim/run.anm', 1 / fps))], chave=17, item=130)])]
    fm.gravar_bin((P.orig if onde == 'orig' else P.saida)('g.bin'), g)


def _anm(P, E, valores, abre=0., onde='novo'):
    ti.grava(P, E, pose(E, abre=abre, tronco=np.asarray(valores), n=len(valores)), onde)


def _quat_oposto(P, E, semente):
    f = P.saida('anim/run.anm')
    T, R, S, fps = fm.ler_anm(f, E.sk)[:4]
    R = R * np.where(np.random.default_rng(semente).random(R.shape[:2]) < .5, -1., 1.)[..., None]
    fm.gravar_anm(f, T, R, S, E.sk, fps)


def _sem_canal(P, E):
    f = P.saida('anim/run.anm')
    T, R, S, fps = fm.ler_anm(f, E.sk)[:4]
    fica = [i for i, o in enumerate(E.sk.ossos) if o.nome != 'Neck']
    fm.gravar_anm(f, T[:, fica], R[:, fica], S[:, fica], SimpleNamespace(ossos=[E.sk.ossos[i] for i in fica]), fps)


def ler_por_fora(P, E, semente=None):
    """Leitura independente do medidor: comprimento Pelvis-Spine1-Neck direto do ANM, relógio direto do BIN."""
    T, R, S, _, tem = fm.ler_anm(P.saida('anim/run.anm'), E.sk)
    W = E.fk(T, R, S)
    col = [E.id(x) for x in ('Pelvis', 'Spine1', 'Neck')]
    comp = lambda X: np.linalg.norm(np.diff(X, axis=-2), axis=-1).sum(-1)
    g = fm.ler_bin(P.saida('g.bin'))
    ticks = [fm.valor(c, 'mTickDuration') for e in g.entradas for _, c in fm.valor(e, 'mClipDataMap', [])]
    return dict(valores=comp(W[:, col][..., :3, 3]) / comp(E.bind[col, :3, 3]), quadros=len(W), neck=bool(tem[E.id('Neck')]),
                fps=round(1 / ticks[0], 2), sha=hashlib.sha256(P.saida('anim/run.anm').read_bytes()).hexdigest()[:16])


# operador: (mutação, janela, verificações do registro que dão a causa certa, o que a leitura independente tem de ver)
def _troca(c):
    return lambda P, E, s: _anm(P, E, curva(c))


_TRONCO, _RELOGIO = ('tronco', 'tronco_fim'), ('relogio', 'variantes')
EXPORTADOS = {
    'atraso': (_troca((13, 15, .75)), [13, 15], _TRONCO, lambda a, b: a['valores'][14] < .8 < a['valores'][4]),
    'duracao': (_troca((3, 14, .75)), [3, 14], _TRONCO, lambda a, b: a['valores'][12] < .8),
    'composto': (_troca((13, 24, .75)), [13, 24], _TRONCO, lambda a, b: a['valores'][22] < .8 < a['valores'][4]),
    'antecipado': (_troca((0, 2, .75)), [0, 2], _TRONCO, lambda a, b: a['valores'][1] < .8 < a['valores'][4]),
    'relogio_lento': (lambda P, E, s: _grafo(P, 15.), [3, 5], _RELOGIO + _TRONCO, lambda a, b: a['fps'] == 15 and b['fps'] == 30),
    'relogio_rapido': (lambda P, E, s: _grafo(P, 60.), [3, 5], _RELOGIO + _TRONCO, lambda a, b: a['fps'] == 60),
    'truncamento': (lambda P, E, s: _anm(P, E, curva(SAUDAVEL)[:24]), [24, 31], _RELOGIO, lambda a, b: a['quadros'] == 24),
    'canal_retirado': (lambda P, E, s: _sem_canal(P, E), [3, 5], ('membros',) + _TRONCO, lambda a, b: not a['neck'] and b['neck']),
    'uma_amostra': (_troca((4, 6, .75)), [4, 6], _TRONCO, lambda a, b: a['valores'][6] < .8 < a['valores'][3]),
    'quat_oposto': (lambda P, E, s: _quat_oposto(P, E, s), [3, 5], _TRONCO,
                    lambda a, b: a['sha'] != b['sha'] and np.allclose(a['valores'], b['valores'], atol=1e-3)),
}
EQUIVALENTES = {'uma_amostra', 'quat_oposto'}
SEM_EVENTO_TEMPORAL = {'truncamento', 'canal_retirado'}                       # a causa é estrutural: não se cobra de `temporal`


@contextlib.contextmanager
def _boneco_exportado(semente):
    with tempfile.TemporaryDirectory() as t:
        raiz = Path(t) / 'base'
        P, E = ti.boneco(raiz)
        for onde in ('orig', 'novo'):
            _anm(P, E, curva(SAUDAVEL), onde=onde)
            _grafo(P, onde=onde)
        with base_sintetica(P):
            yield Path(t), P, E


def _medir(P, original=False):
    bruto = medidas.medir(P, ['run'], original=original)
    s = next((s for s in bruto['series'] if s['propriedade'] == PROP), None)
    return integral.normalizar(bruto), s


def _itens(agora, riot, partida):
    bases = [('a partida', partida)]
    L = [f(n, CHAVE, agora, riot, bases) for n in integral.SERIES for f in (integral._qualidade, integral._regressao)] + integral._relogio(CHAVE, agora, bases)
    return {(i['prova'], i['verificacao']): i for i in L}


def _julga_integral(c, itens, saudavel, causas):
    ruim = {k: i for k, i in itens.items() if i['estado'] in ('reprovado', 'inconclusivo') and i['estado'] != saudavel[k]['estado']}
    certos = [i for (_, v), i in ruim.items() if v in causas]
    trechos = [x['quadros'] or [x['quadro']] * 2 for i in certos for x in ((i['evidencia'] or {}).get('trechos') or []) if x['quadro'] is not None]
    c['localizado'] = any(_cruza(q, c['janela']) for q in trechos)
    c['erro_ms'] = min((_erro_ms(q, c['janela']) for q in trechos if _cruza(q, c['janela'])), default=None)
    c['evidencia'] |= dict(mudaram={f'{p}:{v}': dict(estado=i['estado'], motivo=i['motivo'][:200]) for (p, v), i in ruim.items()})
    if c['esperado'] == 'aprovado':
        c['resultado'] = 'causa_errada' if ruim else 'controle' if c['operador'] == 'saudavel' else 'equivalente'
    elif any(i['estado'] == 'reprovado' for i in certos):
        c['resultado'] = 'detectada'
    else:
        c['resultado'] = 'inconclusiva' if certos else 'causa_errada' if ruim else 'escapou'


def _exportados(semente):
    for nome in ('saudavel', *EXPORTADOS):
        for verificacao in ('integral', 'temporal.comparar'):
            if verificacao == 'temporal.comparar' and nome in SEM_EVENTO_TEMPORAL:
                continue
            muda, janela, causas, sobrevive = EXPORTADOS.get(nome, (None, [3, 5], _TRONCO, None))
            c = caso(f'exportacao:{nome}:{"integral" if verificacao == "integral" else "temporal"}', 'exportacao', nome, verificacao, janela,
                     esperado='aprovado' if muda is None or nome in EQUIVALENTES else 'reprovado')

            def roda(t, c=c, nome=nome, muda=muda, causas=causas, sobrevive=sobrevive, verificacao=verificacao):
                with _boneco_exportado(semente) as (raiz, P0, E):
                    copia = raiz / 'copia'
                    shutil.copytree(P0.pasta, copia)
                    P = type(P0)(copia)
                    cat = catalogo_comparacao.consultar(copia)               # antes de qualquer comparação
                    if cat['estado'] != 'ok':
                        c['evidencia'] = dict(catalogo=cat['motivo'])
                        return
                    (partida, s_partida), (riot, s_riot) = _medir(P), _medir(P, True)
                    antes = ler_por_fora(P, E)
                    saudavel = _itens(partida, riot, partida)
                    if muda:
                        muda(P, E, semente)
                    depois = ler_por_fora(P, E)
                    c['evidencia'] = dict(catalogo=cat['assinatura'][:16], anm=depois['sha'], quadros=depois['quadros'], fps=depois['fps'],
                                          comprimidos=np.flatnonzero(depois['valores'] < CONTRATO['limiar']).tolist())
                    if sobrevive and not sobrevive(depois, antes):
                        c['resultado'] = 'invalida'
                        return
                    agora, s_agora = _medir(P)
                    _anm(P, E, curva(SAUDAVEL))                               # o par corrigido volta ao saudável
                    _grafo(P)
                    corrigido, s_corrigido = _medir(P)
                    if verificacao == 'integral':
                        sobra = [f'{p}:{v}' for k, i in _itens(corrigido, riot, partida).items() for p, v in [k] if i['estado'] != saudavel[k]['estado']]
                        _julga_integral(c, _itens(agora, riot, partida), saudavel, causas)
                        c['controle'] = dict(saudavel='aprovado' if not any(i['estado'] == 'reprovado' for i in saudavel.values()) else 'reprovado', corrigido='aprovado' if not sobra else 'mudou: ' + ', '.join(sobra))
                        if any(v != 'aprovado' for v in c['controle'].values()):
                            c['resultado'] = 'inconclusiva'
                        return
                    if t is None:
                        return 'sem_temporal'
                    f = lambda s: t.comparar(s, s_riot, tolerancia=TOLERANCIA, contrato=CONTRATO)
                    evidencia = c['evidencia']
                    julga_temporal(c, f(s_agora), {'saudavel': f(s_partida), 'corrigido': f(s_corrigido)}, s_agora['fps'])
                    c['evidencia'] |= evidencia
            yield c, roda


# ------------------------------------------------------------------ camada portão: até `estado pode`, correção e provas novas
def _corrida(x, partida_tronco=None, grafo=False):
    """Original: o tronco comprime em q3..5. Partida: o mesmo, com o joelho aberto (o pedido)."""
    bom = curva(SAUDAVEL)
    _anm(x.P, x.E, bom, onde='orig')
    _anm(x.P, x.E, bom if partida_tronco is None else partida_tronco, abre=40)
    if grafo:
        _grafo(x.P, onde='orig')
        _grafo(x.P)
    x.ultimo, x.quadro = N - 1, 12
    x.investiga('o joelho esta aberto na corrida', 'run', ti._conclui_joelho())


def _pode(x):
    try:
        return x.pode()
    except SystemExit as e:
        return False, f'AINDA NÃO PODE MOSTRAR\n  - recusa: {e}'


def _bloqueios(tela):
    return [l.strip() for l in ti._impede(tela).splitlines()[1:] if l.strip()]


def _julga_portao(c, liberou, tela, causa):
    """`causa`: padrões que uma MESMA linha do impedimento tem de casar."""
    linhas = _bloqueios(tela)
    certas = [l for l in linhas if all(re.search(p, l, re.I) for p in causa)]
    c['localizado'] = bool(certas)
    c['evidencia'] = dict(causa_procurada=list(causa), linhas=(certas or linhas)[:5])
    c['resultado'] = 'escapou' if liberou else 'detectada' if certas else 'causa_errada'


def _entrega(c, entregue, causa, partida_tronco=None, grafo=False, antes=None, **prepara):
    """Partida, entrega com defeito, correção e provas novas. O controle é o par corrigido liberar."""
    with ti.ensaios() as novo:
        x = novo('tempo', ti.boneco)
        _corrida(x, partida_tronco, grafo)
        if antes:
            antes(x)
        entregue(x)
        ok, tela = _pode(x)
        _julga_portao(c, ok, tela, causa)
        _anm(x.P, x.E, curva(SAUDAVEL))
        if grafo:
            _grafo(x.P)
        x.ultimo, x.quadro = N - 1, 12
        velha, _ = x.so_pode()
        corrigida, tela2 = _pode(x)
        c['controle'] = dict(prova_velha='bloqueou' if not velha else 'liberou', corrigido='aprovado' if corrigida else 'bloqueado')
        if c['esperado'] == 'aprovado':
            c['resultado'] = 'equivalente' if ok else 'causa_errada'
        if not corrigida or velha:
            c['evidencia']['controle'] = _bloqueios(tela2)[:4]
            c['resultado'] = 'inconclusiva'


def _entregue(*trechos, n=N):
    def f(x):
        _anm(x.P, x.E, curva(*trechos, n=n))
        if n != N:
            x.ultimo, x.quadro = n - 1, 12
    return f


def _aceite(x):
    """O dono aceita o tronco mais curto na corrida: exagero com alcance e teto, e a piora aceita por escrito."""
    catalogo_pequeno(banco.BANCO, x.P, extra=['minimo'])
    x.isolar()
    inv.investigar(x.P, x.arg(exagero='tronco:run', ate=.36, referencia='minimo/0', fala='o joelho esta aberto na corrida'))
    inv.investigar(x.P, x.arg(aceita='run:tronco.tronco_encolhe', porque='o dono quer o tronco mais curto nesta corrida, visto no quadro 4'))


def _protecao_vazia(c):
    c['controle'] = {}
    with ti.ensaios() as novo:
        x = novo('vazia', ti.boneco)
        bom = curva(SAUDAVEL)
        _anm(x.P, x.E, bom, onde='orig')
        _anm(x.P, x.E, bom, abre=40)
        x.ultimo, x.quadro = N - 1, 12
        try:
            x.investiga('o joelho esta aberto na corrida', 'run', {k: v for k, v in ti._conclui_joelho().items() if k != 'sem_protecao'} | dict(protege=[]))
        except AssertionError as e:
            c['localizado'] = 'lista vazia' in str(e)
            c['resultado'] = 'detectada' if c['localizado'] else 'causa_errada'
            c['evidencia'] = str(e)[-300:]
        else:
            c['resultado'] = 'escapou'


def _prova_vencida(c):
    with ti.ensaios() as novo:
        x = novo('vencida', ti.boneco)
        _corrida(x)
        _anm(x.P, x.E, curva(SAUDAVEL))
        ok, tela = _pode(x)
        c['controle'] = dict(corrigido='aprovado' if ok else 'bloqueado')
        if not ok:
            c['evidencia'] = _bloqueios(tela)[:4]
            return
        _anm(x.P, x.E, curva(SAUDAVEL), abre=2)                              # exportou de novo, com a prova antiga na mão
        liberou, tela = x.so_pode()
        _julga_portao(c, liberou, tela, ('a prova é de antes|desatualizad',))


def _secundario(c, nome):
    """Um dos nove defeitos que já existiam em `teste_integral`, com o motivo que lá é exigido."""
    (monta, fases), motivos = ti.CASOS[nome]
    with ti.ensaios() as novo:
        x = novo(nome, monta)
        fases(x, 'partida')
        fases(x, 'entregue')
        ok, tela = _pode(x)
        impede = ti._impede(tela)
        c['localizado'] = not ok and all(m in impede for m in motivos)
        c['resultado'] = 'escapou' if ok else 'detectada' if c['localizado'] else 'causa_errada'
        c['evidencia'] = dict(motivos_exigidos=motivos, faltam=[m for m in motivos if m not in impede])
        fases(x, 'corrigida')
        corrigida, _ = _pode(x)
        c['controle'] = dict(corrigido='aprovado' if corrigida else 'bloqueado')
        if not corrigida:
            c['resultado'] = 'inconclusiva'


def _portao(semente):
    T = r'tronco'
    casos = [
        ('atraso', [13, 15], dict(entregue=_entregue((13, 15, .75)), causa=(T, r'\b1[3-5]\b'))),
        ('duracao', [3, 14], dict(entregue=_entregue((3, 14, .75)), causa=(T, r'\b(6|1[0-4])\b'))),
        ('composto', [13, 24], dict(entregue=_entregue((13, 24, .75)), causa=(T, r'\b(1[3-9]|2[0-4])\b'))),
        ('antes_tambem_ruim', [13, 24], dict(entregue=_entregue((13, 24, .75)), causa=(T, r'\b(1[3-9]|2[0-4])\b'), partida_tronco=curva((13, 24, .75)))),
        ('relogio_lento', [3, 5], dict(entregue=lambda x: _grafo(x.P, 15.), causa=(r'relogio|variantes|temporal|duraç',), grafo=True)),
        ('truncamento', [24, 31], dict(entregue=_entregue(SAUDAVEL, n=24), causa=(r'relogio|variantes|quadros|duraç',))),
        ('canal_retirado', [3, 5], dict(entregue=lambda x: _sem_canal(x.P, x.E), causa=(r'neck|canal|trilha|tronco',))),
        ('aceito_no_escopo', [3, 5], dict(entregue=_entregue((3, 5, .65)), causa=(T,), antes=_aceite)),
        ('aceito_fora_do_escopo', [13, 24], dict(entregue=_entregue((13, 24, .65)), causa=(T, r'\b(1[3-9]|2[0-4])\b'), antes=_aceite)),
    ]
    for nome, janela, k in casos:
        c = caso(f'portao:{nome}', 'portao', nome, 'estado pode', janela, esperado='aprovado' if nome == 'aceito_no_escopo' else 'reprovado')
        yield c, lambda t, c=c, k=k: _entrega(c, **k)
    for nome, faz, op in (('protecao_vazia', _protecao_vazia, 'protecao_vazia'), ('prova_vencida', _prova_vencida, 'prova_vencida')):
        c = caso(f'portao:{nome}', 'portao', op, 'estado pode', None, None, None, None, 'evidencia')
        yield c, lambda t, c=c, faz=faz: faz(c)
    for nome in ti.CASOS:
        c = caso(f'portao:secundario:{nome}', 'portao', nome, 'estado pode', None, None, None, None, 'secundario')
        yield c, lambda t, c=c, nome=nome: _secundario(c, nome)


# ------------------------------------------------------------------ relatório
def calibrar(semente):
    """Antes de qualquer candidato: quanto o par saudável exportado se afasta do exato. Acima da folga, a campanha não vale."""
    with _boneco_exportado(semente) as (_, P, E):
        lido = ler_por_fora(P, E)['valores']
    erro = float(np.abs(lido - curva(SAUDAVEL)).max())
    return dict(tolerancia=TOLERANCIA, contrato=CONTRATO, ruido_anm=round(erro, 6), valida=erro * 3 < TOLERANCIA, fonte='folga de integral.SERIES["tronco"]; uma amostra a 30 Hz')


@cache
def _versao():
    git = lambda *a: subprocess.run(['git', *a], cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True).stdout.strip()
    t, motivo = temporal()
    return dict(head=git('rev-parse', 'HEAD'), forja_mudada=git('status', '--porcelain', '--', 'forja').splitlines(), temporal=None if t else motivo)


def rodar(ids=None, semente=37):
    """-> dict(casos=[...], semente, versao, calibracao, resumo)"""
    os.environ.setdefault('FORJA_SEM_REDE', '1')
    t, motivo = temporal()
    cal, casos = calibrar(semente), []
    for c, faz in (x for camada in (_sinteticos, _exportados, _portao) for x in camada(semente)):
        if ids and not any(c['id'].startswith(i) for i in ids):
            continue
        inicio = time.monotonic()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:
                if not cal['valida']:
                    c['evidencia'] = 'calibração inválida'
                elif (t is None and c['camada'] == 'sintetica') or faz(t) == 'sem_temporal':
                    c['evidencia'] = dict(c['evidencia'] or {}, falta=motivo)
            except (Exception, SystemExit) as e:                              # noqa: BLE001  erro do caso fica no caso
                c['resultado'], c['evidencia'] = 'inconclusiva', f'{type(e).__name__}: {str(e)[:400]}'
        casos.append(c | dict(semente=semente, versao=_versao()['head'][:12], tempo_s=round(time.monotonic() - inicio, 3)))
    resumo = {}
    for c in casos:
        r = resumo.setdefault(c['camada'], {})
        r[c['resultado']] = r.get(c['resultado'], 0) + 1
    return dict(casos=casos, semente=semente, versao=_versao(), calibracao=cal, resumo=resumo)


if __name__ == '__main__':
    a = argparse.ArgumentParser()
    a.add_argument('--json', action='store_true')
    a.add_argument('--id', action='append')
    a.add_argument('--semente', type=int, default=37)
    a = a.parse_args()
    r = rodar(a.id, a.semente)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1, allow_nan=False, default=lambda x: x.item()))
    else:
        for c in r['casos']:
            print(f'{c["resultado"]:13} {c["id"]}')
        print(r['resumo'])
