"""Experimentos em graus e metros. Nenhum comando futuro é gravado no clipe."""
import numpy as np
from .. import virada
from ..base import trocas
from ..esqueleto import base_interna, trs


def transicao(m, A, B, fa, fb, fases, tempos, esteira_a, esteira_b, saida=0, origem='hipótese', limite=None):
    """Par cíclico. Fases de entrada em [0,1), tempos em ms e esteiras em % da altura/s.

    Para um par com tempo explícito use o valor e a origem de Graf.tempo.
    Uma passagem intermediária deve ser analisada em dois pares.
    """
    resultados = []
    for fase in fases:
        if not 0 <= fase < 1:
            raise ValueError('fase fora do ciclo')
        entrada = fase * (len(B[0]) - 1)
        for ms in tempos:
            if ms < 0:
                raise ValueError('tempo de mistura negativo')
            W, t, w = trocas.simular(m, A, B, fa, fb, ms, saida, entrada, True, True)
            def pontos(X):
                return trocas.pontos_do_pe(m, m['E'].fk(*X))
            a = pontos(trocas._amostra(A, saida + t * fa / 1000, True))
            b = pontos(trocas._amostra(B, entrada + np.maximum(t, 0) * fb / 1000, True))
            p = trocas.pontos_do_pe(m, W)
            extra = trocas.escorrega(p, a, b, w, np.asarray(esteira_a), np.asarray(esteira_b))
            # A diferença entre velocidades adjacentes localiza uma mudança abrupta.
            v = np.diff(p, axis=0) * 60
            dv = np.linalg.norm(np.diff(v, axis=0), axis=-1)
            i, pe, ponto = np.unravel_index(dv.argmax(), dv.shape)
            saltos = np.argwhere(dv > limite) if limite is not None else []
            primeiro = None
            if len(saltos):
                j, lado, _ = saltos[0]
                primeiro = dict(ms=float(t[j + 1]), pe=('pe_l', 'pe_r')[lado])
            resultados.append(dict(fase=fase, entrada_quadro=entrada, mistura_ms=ms, origem_tempo=origem,
                                   primeiro_salto=primeiro, limite_pct_altura_s=limite,
                                   escorrega_extra_pct_altura=extra, pe=('pe_l', 'pe_r')[pe],
                                   pico_ms=float(t[i + 1]), degrau_pct_altura_s=float(dv[i, pe, ponto]),
                                   passo_max_pct_altura=float(np.linalg.norm(v, axis=-1).max() / 60)))
    return resultados


class _Eixos:
    nomes = ['peito', 'cabeca', 'base', 'ponta']
    bind = np.tile(np.eye(4), (4, 1, 1))
    id = nomes.index

    def __len__(self):
        return len(self.nomes)


def viradas(ordens, tau_ms=43.):
    """Ordens (ms, rumo absoluto em graus, positivo à direita). Hipótese de reinício."""
    if tau_ms <= 0:
        raise ValueError('constante de tempo inválida')
    inicio, alvo, ultimo, anterior = 0., 0., 0., None
    resultados = []
    for ms, destino in ordens:
        dt = ms - ultimo
        if dt < 0:
            raise ValueError('ordens fora de sequência')
        inicio = alvo + (inicio - alvo) * np.exp(-dt / tau_ms)
        delta = (destino - inicio + 180) % 360 - 180
        alvo, ultimo = inicio + delta, ms
        T, R, S = virada.diferenca(_Eixos(), delta, 'peito', [('cabeca', 1.)], [['base', 'ponta']])
        G = base_interna(trs(T, R, S))
        # +Z interno gira para a esquerda. Para comparar ao rumo invertemos o sinal.
        ang = -np.degrees(np.arctan2(G[..., 1, 0], G[..., 0, 0]))
        ponta = ang[:, 2:].sum(axis=1)
        resto = 0. if anterior is None else np.interp(dt, np.arange(len(anterior)) * 1000 / 30, anterior)
        resultados.append(dict(ms=ms, destino_graus=destino, raiz_inicial_graus=float(inicio),
                               raiz_100ms_graus=float(alvo - delta * np.exp(-100 / tau_ms)),
                               peito_rel_raiz_graus=float(ang[0, 0]), cabeca_rel_peito_graus=float(ang[0, 1]),
                               ponta_rel_peito_graus=float(ponta[0]), ponta_anterior_graus=float(resto),
                               salto_reinicio_ponta_graus=float(ponta[0] - resto)))
        anterior = ponta
    return resultados


def demonstrar():
    """Dois tornozelos independentes em metros e quatro eixos aditivos, sem assets."""
    from types import SimpleNamespace
    m = dict(E=SimpleNamespace(fk=trs), C=dict(pe_l=0, pe_r=1), massa=None, alt=2.)
    t = np.linspace(0, 2 * np.pi, 61)
    T = np.zeros((len(t), 2, 3))
    T[:, :, 0] = [.1, -.1]
    R = np.tile([0., 0., 0., 1.], (*T.shape[:2], 1))
    A = T.copy(), R, np.ones_like(T)
    T[:, :, 1] = .28 * np.sin(t[:, None]) * [1, -1]
    T[:, :, 2] = .14 * np.maximum(0, np.cos(t[:, None]) * [-1, 1])
    B = T, R, np.ones_like(T)
    pares = transicao(m, A, B, 60, 60, (0., .25, .5, .75), (0, 100, 250), [0., 0.], [0., 70.], limite=100.)
    validos = [x for x in pares if x['primeiro_salto'] is None]
    return dict(origem='simulação sintética, sem grafo nem teste no cliente', amostragem_hz=60,
                transicoes=pares, criterio='degrau até 100 % da altura/s (hipótese), depois mínimo escorregamento extra',
                melhor=min(validos, key=lambda x: round(x['escorrega_extra_pct_altura'], 6), default=None),
                viradas=viradas([(0, -90), (100, 0), (300, 90), (1000, 0)]),
                hipotese='raiz exponencial de 43 ms e reinício do gesto aditivo a 30 Hz',
                latencia_do_clique_ms=None)
