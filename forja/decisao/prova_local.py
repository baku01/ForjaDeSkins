"""Previsão fora da amostra para Run. Execute com python -m forja.decisao.prova_local."""
from collections import Counter, defaultdict
import json
from time import perf_counter

import numpy as np

from ..base import banco
from . import referencias, sinais


def _unicos(linhas, campo):
    vistos = set()
    for x in linhas:
        if x[campo] not in vistos:
            vistos.add(x[campo])
            yield x


def _vizinhos(treino, alvo):
    """Régua robusta ajustada em um representante externo por campeão, sem o braço medido."""
    if alvo['locomocao']:
        treino = [r for r in treino if r['locomocao'] == alvo['locomocao']]
    representantes = list(_unicos(treino, 'ch'))
    dist = np.zeros(len(treino))
    n = 0
    for _, eixo, _ in referencias.eixos('bracos'):
        x = alvo.get(eixo)
        valores = [r[eixo] for r in representantes if r.get(eixo) is not None]
        if x is None or not valores:
            continue
        _, escala = referencias._escala(valores)
        v = np.array([r.get(eixo) for r in treino], float)
        dist += np.where(np.isfinite(v), np.clip((v - x) / escala, -4, 4), 1.5) ** 2
        n += 1
    if not n:
        return [], []
    dist = np.sqrt(dist / n)
    indices = {}
    for i in np.argsort(dist, kind='stable'):
        indices.setdefault(treino[i]['ch'], i)
        if len(indices) == 24:
            break
    d = dist[list(indices.values())]
    h = max(float(np.median(d)), 1e-6)
    return [treino[i] for i in indices.values()], np.exp(-.5 * (d / h) ** 2)


def _prever(linhas, alvo, conhecida):
    externos = [r for r in linhas if r['ch'] != alvo['ch']]
    geral = list(_unicos(externos, 'ch'))
    mesma = [r for r in geral if r['locomocao'] and r['locomocao'] == alvo['locomocao']]
    vizinhos, pesos = _vizinhos(externos, alvo)
    previsoes = {}
    for nome, grupo, w in [('geral', geral, np.ones(len(geral))),
                           ('locomocao', mesma, np.ones(len(mesma))),
                           ('contextual', vizinhos, pesos)]:
        if len(grupo) >= 5:
            previsoes[nome] = referencias.faixa(np.array([r['valor'] for r in grupo]), w)['mediana']
    if conhecida:
        propria = next((r for r in linhas if r['ch'] == alvo['ch'] and r['skin'] != alvo['skin']), None)
        if propria:
            previsoes['campeao'] = propria['valor']
    return previsoes


def _provar(linhas, conhecida):
    por_ch = defaultdict(list)
    for r in linhas:
        por_ch[r['ch']].append(r)
    nomes = ['geral', 'locomocao', 'contextual'] + (['campeao'] if conhecida else [])
    cobertura = Counter(dict.fromkeys(nomes, 0))
    casos = []
    for grupo in por_ch.values():
        alvo = grupo[-1] if conhecida else grupo[0]
        if conhecida and alvo['skin'] == grupo[0]['skin']:
            continue
        pred = _prever(linhas, alvo, conhecida)
        cobertura.update(pred.keys())
        if pred.keys() == set(nomes):
            erros = {k: abs(pred[k] - alvo['valor']) for k in nomes}
            casos.append(dict(ch=alvo['ch'], skin=alvo['skin'], conteudo=alvo['conteudo'], erros=erros))
    resultado = dict(elegiveis=sum(1 for g in por_ch.values() if not conhecida or g[0]['skin'] != g[-1]['skin']),
                     cobertura=cobertura, pareados=len(casos))
    if not casos:
        return resultado
    erros = {k: np.array([r['erros'][k] for r in casos]) for k in nomes}
    resultado['mae'] = {k: round(float(v.mean()), 6) for k, v in erros.items()}
    rng = np.random.default_rng(1379)
    amostras = rng.integers(len(casos), size=(2000, len(casos)))
    comparacoes = {}
    for k in nomes:
        if k == 'contextual':
            continue
        ganho = erros[k] - erros['contextual']
        ic = np.percentile(ganho[amostras].mean(axis=1), [2.5, 97.5]) if len(casos) >= 5 else None
        comparacoes[k] = dict(ganho=round(float(ganho.mean()), 6),
                              ic95=None if ic is None else ic.round(6).tolist(),
                              piorou=int((ganho < 0).sum()),
                              piores=[casos[i] for i in np.argsort(ganho)[:2] if ganho[i] < 0])
    resultado['contextual_contra'] = comparacoes
    return resultado


def avaliar(linhas):
    ordenadas = sorted(linhas, key=lambda r: (r['ch'], r['skin'], r['conteudo']))
    dados = list(_unicos(_unicos(ordenadas, 'conteudo'), 'movimento'))
    return dict(unicos=len(dados), duplicatas=len(linhas)-len(dados),
                campeao_inedito=_provar(dados, False), skin_inedita=_provar(dados, True))


def _runs():
    return banco.consultar("""SELECT m.ch, m.skin, m.conteudo, k.locomocao, m.s, t.pernas_amp,
        m.quadril_alto, t.quadril_amp, o.braco o_braco, o.ombros o_ombros, o.massa_braco o_massa_braco,
        o.massa_arma o_massa_arma, o.tronco o_tronco
        FROM medidas m JOIN tempos t USING(conteudo) JOIN campeoes k ON k.ch=m.ch
        JOIN skins s ON s.ch=m.ch AND s.skin=m.skin
        JOIN corpos o ON o.skl=m.skl AND o.ch=m.ch AND o.skin=m.skin
        WHERE m.categoria='corre' AND k.papel='campeao' AND m.corpo_ok=1 AND m.aditivo=0 AND m.n>=6
        AND EXISTS (SELECT 1 FROM clipes c WHERE c.anm=m.anm AND c.grafo=s.grafo AND lower(c.clipe) IN ('run','run_base'))""")


def executar():
    from hashlib import sha256
    from .local import medir

    inicio = perf_counter()
    recursos = sinais.disponibilidade()
    if recursos['estado'] != 'ok':
        return recursos
    candidatos = _runs()
    dados, excluidos = [], Counter()
    for r in candidatos:
        curva = sinais.por_id(r['conteudo'])
        if curva is None:
            excluidos['sem curva'] += 1
            continue
        ciclo, fps, y = curva
        if not ciclo:
            excluidos['sem ciclo'] += 1
            continue
        resultado = medir(y, fps, lado='esquerdo', fase='apoio_direito', janela=(.35, .65), ciclo=ciclo)
        valor = resultado.get('amplitude')
        if valor is None or not np.isfinite(valor):
            excluidos[resultado.get('estado', 'sem amplitude')] += 1
            continue
        movimento = (fps, sha256(y.astype('<f4').tobytes()).hexdigest())
        dados.append(dict(r, movimento=movimento, valor=float(valor)))
    leitura = perf_counter() - inicio
    prova = avaliar(dados)
    return dict(patch=recursos['patch'], avisos=recursos['avisos'],
                canais=sinais.VERSAO, candidatos=len(candidatos), excluidos=excluidos,
                leitura_s=round(leitura, 3), prova_s=round(perf_counter()-inicio-leitura, 3), **prova)


def comparar_ab(pares):
    """Duas saídas anônimas A/B por tarefa. Só decodificar depois do voto."""
    votos = {'humano': Counter(), 'simulado': Counter()}
    custos = {k: Counter() for k in ('com', 'sem')}
    tarefas = set()
    for par in pares:
        a, b = par['A'], par['B']
        if not par['tarefa'] or par['tarefa'] in tarefas:
            raise ValueError('tarefa ausente ou repetida')
        tarefas.add(par['tarefa'])
        for k in ('modelo', 'versao_inicial', 'instrucoes', 'orcamento'):
            if not a[k] or a[k] != b[k]:
                raise ValueError(f'condições incompatíveis em {k}')
        if {a['consulta'], b['consulta']} != {'com', 'sem'}:
            raise ValueError('é preciso comparar com e sem consulta')
        for x in (a, b):
            c = custos[x['consulta']]
            for k in ('tokens', 'segundos', 'regressoes', 'tentativas'):
                if type(x[k]) not in ((float, int) if k == 'segundos' else (int,)) or not np.isfinite(x[k]) or x[k] < 0:
                    raise ValueError(f'custo inválido em {k}')
                c[k] += x[k]
            if type(x['aceita']) is not bool or x['tentativas'] < 1:
                raise ValueError('tentativas ou aceitação inválidas')
            if x['aceita']:
                c['aceitas'] += 1
                c['tentativas_ate_aceitacao'] += x['tentativas']
        for voto in par['votos']:
            escolha = voto['escolha']
            if voto['cego'] is not True or escolha not in ('A', 'B', 'empate', 'rejeicao'):
                raise ValueError('exige voto cego A, B, empate ou rejeicao')
            votos[voto['origem']][par[escolha]['consulta'] if escolha in ('A', 'B') else escolha] += 1
    return dict(pares=len(tarefas), custos=custos, votos=votos)


if __name__ == '__main__':
    import sys
    if sys.argv[1:]:
        with open(sys.argv[1], encoding='utf8') as f:
            saida = comparar_ab(json.load(f))
    else:
        saida = executar()
    print(json.dumps(saida, ensure_ascii=False, indent=2, allow_nan=False))
