"""Contratos temporais de séries escalares. Quadros inclusivos, origens e tempos em ms.

O chamador identifica as séries no catálogo. Aqui só entram as amostras e o contrato.
Um contrato de duração mede tempo abaixo do limiar, sem autorizar amplitude.
Sem esse contrato comparamos os valores, na unidade da série.
"""
import math

import numpy as np

from . import medidas
from .deformacoes import tempo


def _numero(x):
    return isinstance(x, (int, float, np.integer, np.floating)) and not isinstance(x, bool) and math.isfinite(x)


def _resultado(estado, motivo, achados=(), **dados):
    return dict(estado=estado, motivo=motivo, achados=list(achados), detector=tempo.DETECTOR, **dados)


def _achado(s, propriedade, quadros, valor, unidade, limite, **dados):
    return dict(propriedade=propriedade, quadros=quadros, valor=valor, unidade=unidade, limite=limite,
                regiao=s.get('regiao'), lado=s.get('lado'), **dados)


def _par(a, b, relacao=False):
    campos = ('clipe', 'acao', 'variante', 'relogio', 'origem_ms')
    if not relacao:
        campos += ('propriedade', 'regiao', 'lado', 'unidade')
    curvas = []
    for s in (a, b):
        if not isinstance(s, dict) or not _numero(s.get('fps')) or s['fps'] <= 0 or not s.get('unidade') or not _numero(s.get('origem_ms', 0)):
            return _resultado('inconclusivo', 'série sem relógio ou unidade válida')
        try:
            v = np.asarray(s.get('valores'), float)
        except (ValueError, TypeError):
            return _resultado('inconclusivo', 'amostras não numéricas')
        if v.ndim != 1 or not len(v):
            return _resultado('inconclusivo', 'série vazia ou não escalar')
        falta = np.flatnonzero(~np.isfinite(v))
        if len(falta):
            q = int(falta[0])
            return _resultado('inconclusivo', 'lacuna na série', [
                _achado(s, 'cobertura', [q, q], None, s['unidade'], None)])
        curvas.append(v)
    for k in campos:
        if a.get(k) != b.get(k):
            return _resultado('inconclusivo', f'{k} incompatível entre as séries')
    return tuple(curvas)


def _contrato(c, *campos):
    return (isinstance(c, dict) and all(_numero(c.get(k)) for k in ('tolerancia_ms', *campos))
            and c['tolerancia_ms'] >= 0 and all(_numero(c.get(k, 0)) for k in ('origem_ms', 'origem_referencia_ms')))


def _abaixo(s, v, limiar):
    # Máscara para o < estrito. Seu pico é o meio do trecho, não o mínimo físico.
    eventos = tempo.episodios((v < limiar).astype(float), float(s['fps']), regiao=s.get('regiao'),
                               tipo='abaixo_do_limiar', entrada=1., saida=0.)
    for e in eventos:
        i, j = _janela(e)
        e.update(unidade='indicador', limiar=float(limiar), minimo=float(v[i:j + 1].min()), unidade_serie=s['unidade'])
    return eventos


def _janela(e):
    return [e['inicio'], e['fim']]


def _tempos(e, fps, origem=0.):
    # Compare antes do arredondamento do relatório, inclusive no limite de um quadro.
    passo = 1000 / float(fps)
    return dict(inicio_ms=float(e['inicio'] * passo - origem), duracao_ms=(e['fim'] - e['inicio'] + 1) * passo)


def _julgar_tempos(s, e, tempos, alvos, folga, **dados):
    erros = []
    for nome, valor in tempos.items():
        alvo = float(alvos[nome])
        erro = valor - alvo
        if abs(erro) > folga + tempo.EPS:
            erros.append(_achado(s, nome.removesuffix('_ms'), _janela(e), valor, 'ms', float(folga), alvo=alvo, erro_ms=erro))
    dados.update(tempos, incerteza_ms=e['incerteza_ms'])
    if erros:
        return _resultado('reprovado', 'início ou duração fora da tolerância', erros, **dados)
    return _resultado('aprovado', 'início e duração observados dentro da tolerância', **dados)


def _diferenca(x, y, unidade):
    d = x - y
    return (d + 180) % 360 - 180 if unidade == 'graus' else d


def _desvios(s, delta, tolerancia):
    # Zerar a faixa aceita mantém o limite estrito, inclusive quando a tolerância é zero.
    sinal = np.where(np.abs(delta) > tolerancia + tempo.EPS, delta, 0.)
    eventos = tempo.episodios(sinal, float(s['fps']), regiao=s.get('regiao'), tipo='desvio',
                               entrada=max(float(tolerancia), 2 * tempo.EPS), saida=0.)
    return [e | dict(unidade=s['unidade']) for e in eventos]


def _mesma_forma(a, x, y, tolerancia):
    """Isola mudança de tempo quando a sequência de valores só se deslocou ou repetiu amostras.

    Exige um único episódio cercado pelo mesmo repouso. A resolução é um quadro.
    Não realinha curvas diferentes nem apaga picos novos.
    """
    def marcos(v):
        return np.r_[0, np.flatnonzero(np.diff(v)) + 1]

    i, j = marcos(x), marcos(y)
    if len(i) < 3 or not np.array_equal(x[i], y[j]) or y[0] != y[-1]:
        return None
    eventos = [_desvios(a, _diferenca(v, y[0], a['unidade']), tolerancia) for v in (x, y)]
    if any(len(l) != 1 for l in eventos):
        return None
    e, ref = (l[0] for l in eventos)
    fps = float(a['fps'])
    r = _julgar_tempos(a, e, _tempos(e, fps), _tempos(ref, fps), 1000 / fps, episodios=eventos[0], referencia=eventos[1])
    if r['achados'] or np.max(np.abs(i - j)) <= 1:
        return r
    return None


def _por_contrato(a, b, x, y, c, base):
    if not _contrato(c, 'limiar', 'inicio_ms', 'duracao_ms') or c['duracao_ms'] <= 0:
        return _resultado('inconclusivo', 'contrato de tempo incompleto ou inválido')
    atual, ref = _abaixo(a, x, c['limiar']), _abaixo(b, y, c['limiar'])
    dados = dict(episodios=atual, referencia=ref)
    if base is not None:
        par = _par(base, b)
        if isinstance(par, dict):
            return par
        dados['base'] = _abaixo(base, par[0], c['limiar'])
    if len(ref) != 1 or len(atual) > 1:
        return _resultado('inconclusivo', 'não há correspondência única entre episódios', **dados)
    if not atual:
        if a['fps'] != b['fps'] or c.get('origem_ms', 0) != c.get('origem_referencia_ms', 0):
            return _resultado('inconclusivo', 'sem episódio observável em relógios distintos', **dados)
        return _resultado('reprovado', 'episódio exigido ausente', [
            _achado(a, 'duracao', _janela(ref[0]), 0., 'ms', float(c['tolerancia_ms']), alvo=float(c['duracao_ms']))], **dados)
    dados['tempos_referencia'] = _tempos(ref[0], b['fps'], c.get('origem_referencia_ms', 0))
    tempos = _tempos(atual[0], a['fps'], c.get('origem_ms', 0))
    return _julgar_tempos(a, atual[0], tempos, c, c['tolerancia_ms'], **dados)


def comparar(atual, referencia, *, tolerancia=None, contrato=None, base=None):
    """Compara com a referência. A partida opcional documenta o que já existia, sem substituir o alvo."""
    par = _par(atual, referencia)
    if isinstance(par, dict):
        return par
    x, y = par
    fps = float(atual['fps'])
    if fps == referencia['fps'] and len(x) != len(y):
        n, m = sorted((len(x), len(y)))
        return _resultado('inconclusivo', 'cobertura de quadros diferente', [
            _achado(atual, 'quadros', [n, m - 1], len(x), 'quadros', len(y))])
    if contrato is not None:
        return _por_contrato(atual, referencia, x, y, contrato, base)
    if fps != referencia['fps'] or not _numero(tolerancia) or tolerancia < 0:
        return _resultado('inconclusivo', 'comparação de valores requer mesmo relógio e tolerância válida')
    unidade = atual['unidade']
    delta = _diferenca(x, y, unidade)
    eventos = _desvios(atual, delta, float(tolerancia))
    if eventos and (tempo_medido := _mesma_forma(atual, x, y, float(tolerancia))):
        return tempo_medido
    erros = []
    for e in eventos:
        i, j = _janela(e)
        q = e['pico']
        erros.append(_achado(atual, 'desvio', [i, j], float(delta[q]), unidade, float(tolerancia), pico=q,
                              incerteza_ms=e['incerteza_ms']))
    if erros:
        return _resultado('reprovado', 'desvio acima da tolerância', erros, episodios=eventos)
    return _resultado('aprovado', 'valores dentro da tolerância', episodios=[])


def relacionar(a, b, *, contrato=None):
    """Atraso de b em relação a a. As unidades de amplitude podem diferir."""
    par = _par(a, b, relacao=True)
    if isinstance(par, dict):
        return par
    x, y = par
    c = contrato
    if not _contrato(c) or not _numero(alvo := c.get('atraso_ms', c.get('defasagem_ms'))):
        return _resultado('inconclusivo', 'falta contrato válido de atraso e tolerância')
    fps = float(a['fps'])
    passo = 1000 / fps
    dados = dict(incerteza_ms=max(passo, 1000 / float(b['fps'])))
    if 'limiar' in c:
        if not _numero(c['limiar']) or a['unidade'] != b['unidade']:
            return _resultado('inconclusivo', 'limiar comum exige unidades compatíveis')
        A, B = _abaixo(a, x, c['limiar']), _abaixo(b, y, c['limiar'])
        if len(A) != 1 or len(B) != 1:
            return _resultado('inconclusivo', 'episódio ausente ou ambíguo em um canal')
        atraso = B[0]['inicio'] * 1000 / float(b['fps']) - A[0]['inicio'] * passo
        janela = _janela(B[0])
        dados.update(episodios=[A[0], B[0]])
    else:
        if len(x) != len(y) or fps != b['fps']:
            return _resultado('inconclusivo', 'correlação exige o mesmo relógio e cobertura')
        rel = tempo.relacionar(x, y, fps)
        atraso, corr = rel['defasagem_ms'], rel['correlacao']
        if rel['sentido'] == 'contra':
            # O contrato procura a mesma fase. Uma inversão mais próxima não é esse atraso.
            atraso, corr = medidas._defasa(x, y, fps)
        if atraso is None:
            return _resultado('inconclusivo', 'sem pico único de correlação na mesma direção', **dados)
        # A interpolação parabólica pode deslocar até um alinhamento exato.
        k = round(atraso / passo)
        u, v = x[max(0, -k):len(x) - max(0, k)], y[max(0, k):len(y) + min(0, k)]
        if np.array_equal(u, v):
            atraso = k * passo
        janela = [max(0, k), len(y) - 1 + min(0, k)]
        dados.update(correlacao=corr)
    atraso += c.get('origem_referencia_ms', 0) - c.get('origem_ms', 0)
    dados.update(defasagem_ms=float(atraso))
    erro = atraso - alvo
    if abs(erro) > c['tolerancia_ms'] + tempo.EPS:
        return _resultado('reprovado', 'defasagem fora do contrato', [
            _achado(b, 'defasagem', janela, float(atraso), 'ms', float(c['tolerancia_ms']),
                    alvo=float(alvo), erro_ms=float(erro))], **dados)
    return _resultado('aprovado', 'defasagem dentro da tolerância', **dados)
