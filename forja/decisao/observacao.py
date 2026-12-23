"""Auditoria de projetos já construídos, sem executar as etapas da skin."""
from functools import lru_cache

import numpy as np

from ..base import relatorio, trocas
from ..esqueleto import orto
from . import corrida, movimento


def relativo(W, cadeia, base, fps):
    """Distância da âncora à posição inicial e velocidade relativa, em metros e segundos."""
    X = W[..., :3, 3]
    R = orto(W[:, base])
    D = np.einsum('nji,nkj->nki', R, X[:, cadeia]-X[:, [base]])
    ancora = np.linalg.norm(D[:, 0]-D[0, 0], axis=1)
    ponta = np.linalg.norm(np.gradient(D[:, -1]-D[:, 0], axis=0), axis=1)*fps
    giro = np.linalg.norm(np.gradient(R, axis=0), axis=(1, 2))*fps*180/np.pi/np.sqrt(2)
    i = int(ancora.argmax())
    return dict(ancora_max_mm=float(ancora[i]*1000), quadro=i, ms=round(1000*i/fps),
                ponta_p95_m_s=float(np.percentile(ponta, 95)),
                localizacao=movimento.localizar(giro, ponta, ancora, fps))


def observar(nome, de='Idle1', para='Run'):
    F = relatorio.Fonte(nome)
    m, G = F.m, F.G
    E = m['E']
    saida = dict(esquema=1, projeto=nome, grafo=G.g, clipes={}, ignorados=[],
                 origem='poses exportadas e simulação a 60 Hz, sem instrumentação do cliente',
                 latencia_clique_ms=None, aprovacao=None)
    passagem = G.tempo(de, para)[2]
    saida['passagem'] = passagem
    for nome_clipe in dict.fromkeys([de, passagem, para]):
        if not nome_clipe:
            continue
        try:
            c = F.clipe(nome_clipe)
            _, cadeias, _ = relatorio.medir_clipe(F, c)
        except (KeyError, ValueError, SystemExit) as erro:
            saida['ignorados'].append(dict(clipe=nome_clipe, motivo=str(erro)))
            continue
        linhas = []
        for ids, base in m['cad']:
            if len(ids)<4:
                continue
            dado = next((x for x in cadeias if x['cadeia']==E.nomes[ids[0]]), None)
            if dado:
                linhas.append(dado | dict(portador=E.nomes[base],
                                          relativo=relativo(c['W'],ids,base,c['fps'])))
        saida['clipes'][nome_clipe] = dict(folha=c['nome'], fps=c['fps'], quadros=len(c['W']),
                                           categoria=c['categoria'], cadeias=linhas)

    @lru_cache(None)
    def ler(n):
        c = F.clipe(n)
        return (c['T'], c['R'], c['S']), c['fps'], c['categoria']

    def carregar(n, tipo=None, modelo=None):
        if not n:
            return None
        dados, fps, cat = ler(n)
        if tipo=='esteira':
            return trocas.esteira(modelo, dados, fps, cat)
        return dados, fps

    if not saida['ignorados']:
        a, b = (saida['clipes'][k]['categoria'] for k in (de,para))
        saida['trocas'] = trocas._uma(m, G, a+'>'+b, de, para, carregar)
        if b in ('corre','corre_rapido'):
            saida['corrida'] = corrida.diagnosticar(nome,para)
    return saida
