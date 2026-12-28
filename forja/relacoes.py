"""Relações entre canais. Só temporal.relacionar mede e julga a defasagem.

comparar(a, b, contrato=...) recebe duas curvas já escolhidas. Para ensaios avulsos,
o catálogo local só identifica as amostras recebidas, sem atribuí-las ao jogo.
por_clipe(medidas, 'tronco_comprimento', 'rosto_coberto', clipe='principal:run',
           lado='c', variante=..., contrato=..., registro=...) seleciona em
integral_medidas.medir. O segundo canal também pode ser uma medidas_vfx.Cena.
avaliar(atual, referencia) verifica somente a cobertura dos canais da referência.
"""
import hashlib
import json
import math

from . import temporal
from .medidas_vfx import Cena, REGISTRO


def _falta(motivo, **dados):
    return dict(estado='inconclusivo', motivo=motivo, achados=[], **dados)


def _catalogo(registro):
    """Consulta já feita por catalogo_comparacao ou no formato de ensaio_vfx."""
    if not isinstance(registro, dict) or registro.get('estado', 'ok') != 'ok':
        return None
    if 'registros' in registro:
        itens = registro['registros']
        if not isinstance(itens, list) or not itens or not registro.get('versao') or not isinstance(registro.get('lados', {}), dict):
            return None
        lados = list(registro.get('lados', {}).values())
        if any(not x or x != lados[0] for x in lados) or not all(isinstance(x, dict) and x.get('id') and x.get('assinatura') for x in itens):
            return None
        registro = dict(fonte='catalogo_comparacao', registro=[x['id'] for x in itens],
                        versao=registro.get('patch'), hash=registro.get('assinatura'),
                        compatibilidade='compativel', incertezas=[z for x in itens for z in (*x.get('limites', []), *x.get('lacunas', []))])
    if not all(registro.get(k) for k in REGISTRO) or str(registro['compatibilidade']).lower() not in ('compativel', 'compatível', 'sim', 'true'):
        return None
    return {k: registro[k] for k in REGISTRO} | dict(incertezas=registro.get('incertezas', registro.get('limites', [])))


def _sinal(s):
    """O registro da série inclui a grade, os valores e as lacunas, mesmo em ensaio sem projeto."""
    campos = ('clipe', 'acao', 'variante', 'lado', 'regiao', 'propriedade', 'unidade', 'fps', 'metodo', 'relogio', 'origem_ms')
    dados = {k: s[k] for k in campos if k in s}
    corpo = json.dumps([dados, s['valores']], sort_keys=True, allow_nan=False, separators=(',', ':'))
    return dados | dict(hash=hashlib.sha256(corpo.encode()).hexdigest(), quadros=len(s['valores']))


def _numero(x):
    return isinstance(x, (float, int)) and not isinstance(x, bool) and math.isfinite(x)


def _origem(registro, series):
    if registro is not None:
        return _catalogo(registro)
    for s in series:
        if any(k in s for k in ('metodo', 'projeto', 'catalogo', 'registro', 'origem')):
            return None
        if 'clipe' in s:
            c = s.get('contexto')
            if not isinstance(c, dict) or any(k not in c or c[k] != s.get(k) for k in ('clipe', 'variante', 'regiao', 'lado')):
                return None
            if c.get('quadros') != len(s['valores']):
                return None
    return dict(fonte='canais locais', registro=['a', 'b'], versao=1, incertezas=['ensaio avulso, sem prova de origem no jogo'])


def comparar(a, b, contrato=None, *, registro=None):
    """O atraso de b em relação a a. Unidades podem diferir. Sem contrato não há alvo implícito."""
    if not all(isinstance(s, dict) and isinstance(s.get('valores'), (list, tuple)) for s in (a, b)):
        return _falta('canal sem série de amostras')
    if isinstance(contrato, dict) and ('catalogo' in contrato or 'registro' in contrato):
        if registro is not None:
            return _falta('informe o registro do catálogo uma só vez')
        registro = contrato.get('catalogo', contrato.get('registro')) or {}
    catalogo = _origem(registro, (a, b))
    if not catalogo:
        return _falta('falta registro compatível do catálogo')
    try:
        canais = dict(a=_sinal(a), b=_sinal(b))
    except (ValueError, TypeError):
        return _falta('série não finita ou fora do formato de medidas')
    for k in ('clipe', 'acao', 'variante', 'relogio', 'origem_ms', 'fps', 'ms', 'tempo_ms'):
        if a.get(k) != b.get(k):
            return _falta(f'{k} diferente entre os canais')
    if a.get('lado') != b.get('lado') and (registro is not None or not a.get('propriedade') or a.get('propriedade') != b.get('propriedade')):
        return _falta('lado diferente entre os canais')
    if len(a['valores']) != len(b['valores']):
        return _falta('os canais não cobrem os mesmos quadros')
    r = temporal.relacionar(a, b, contrato=contrato)
    return r | dict(catalogo=dict(compatibilidade='mesma grade temporal') | catalogo | dict(canais=canais))


_LADO = dict(esquerdo='l', direito='r', centro='c', l='l', r='r', c='c')


def _canal(dados, nome, clipe, lado, variante, acao):
    """Propriedade ou (propriedade, região) quando há mais de uma medição."""
    prop, regiao = (nome, None) if isinstance(nome, str) else nome
    achados = [s for s in dados['series'] if s['clipe'] == clipe and s['variante'] == variante
               and _LADO.get(s['lado']) == lado and s['propriedade'] == prop
               and (regiao is None or s['regiao'] == regiao) and (acao is None or s.get('acao') == acao)]
    if len(achados) != 1:
        raise ValueError(f'{prop}: {len(achados)} canais para este clipe, variante, ação, lado e região')
    return achados[0]


def _cena(cena, s):
    """A captura de cena_validacao arredonda o ms do quadro a duas casas."""
    x = cena.contexto
    modelo, _, nome = s['clipe'].rpartition(':')
    if x.get('clipe') != nome or x.get('modelo', 'principal') != (modelo or 'principal'):
        raise ValueError('a cena não é do mesmo modelo e clipe')
    if _LADO.get(x.get('lado')) != _LADO[s['lado']] or x.get('variante') != s['variante'] or x.get('acao') != s.get('acao'):
        raise ValueError('a cena não confirma lado, ação e variante')
    if x.get('relogio', 'clipe') != 'clipe' or s.get('relogio', 'clipe') != 'clipe' or x.get('fps', s['fps']) != s['fps']:
        raise ValueError('relógio ou ritmo diferente do clipe')
    if len(cena.t) != len(s['valores']) or any(abs(t - q * 1000 / s['fps']) > .005001 for q, t in enumerate(cena.t)):
        raise ValueError('os tempos da cena não coincidem com os quadros do clipe')
    return {k: s[k] for k in ('clipe', 'variante', 'lado', 'acao', 'fps', 'relogio') if k in s} | dict(
        propriedade='leitura', regiao='vfx', unidade='% da tela × diferença', metodo=cena.origem, valores=cena.leitura().tolist())


def por_clipe(dados, a, b, *, clipe, lado, variante=None, acao=None, contrato=None, registro=None):
    """Dois parâmetros do mesmo clipe. Cena exige lado e variante no contexto e tempo em ms desde q0.

    Sem identificação de ação separada, a chave é o próprio clipe. Nunca deduz uma tecla do nome.
    Um disparo ou pico isolado de recorte_acao não informa uma curva de leitura.
    """
    catalogo = _catalogo(registro)
    if not catalogo:
        return _falta('falta consulta compatível ao catálogo para o clipe')
    try:
        lado = _LADO[lado]
        ficha = dados.get('dependencias', dados)['clipes'][clipe]
        variantes = ficha['variantes']
        if isinstance(variantes, list):
            V = [v for v in variantes if v['variante'] == variante]
            if variantes and (len(V) != 1 or V[0].get('fonte_fps', '').startswith('padrão')):
                return _falta('variante ausente, ambígua ou com ritmo suposto')
            variantes = {v['variante']: v['fps'] for v in V}
        x = _canal(dados, a, clipe, lado, variante, acao)
        if not _numero(x['fps']) or x['fps'] <= 0 or len(x['valores']) != ficha['quadros']:
            return _falta('o canal não cobre o relógio do clipe')
        if (variantes or variante is not None) and variantes.get(variante) != x['fps']:
            return _falta('o ritmo não confere com a variante')
        y = _cena(b, x) if isinstance(b, Cena) else _canal(dados, b, clipe, lado, variante, acao)
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        return _falta(f'canal ausente ou incompatível no clipe {clipe}: {e}')
    return comparar(x, y, contrato=contrato, registro=catalogo)


def _indice(dados):
    indice = {}
    for s in dados['series']:
        chave = tuple(s[k] for k in ('clipe', 'variante', 'regiao', 'lado', 'propriedade'))
        if chave in indice:
            raise ValueError(f'canal ambíguo: {chave}')
        indice[chave] = s
    return indice


def avaliar(atual, referencia, *, registro=None):
    """Um item por canal exigido. Cobertura completa não julga forma, fase nem qualidade.

    Cada posição numérica da referência exige uma amostra no mesmo quadro. Onde
    a referência inteira é desconhecida, não há como atestar a cobertura.
    """
    try:
        A, B = _indice(atual), _indice(referencia)
        catalogo = _origem(registro, [*A.values(), *B.values()])
        if not B or not catalogo:
            return [_falta('sem canais de referência ou sem catálogo compatível')]
        itens = []
        for chave, b in B.items():
            clipe, variante, regiao, lado, prop = chave
            a = A.get(chave)
            canais = dict(a=_sinal(a) if a else None, b=_sinal(b))
            item = dict(propriedade='cobertura.' + prop, regiao=regiao, lado=lado, clipe=clipe, variante=variante,
                        quadros=None, unidade='quadros', catalogo=catalogo | dict(canais=canais))
            n = referencia.get('dependencias', referencia)['clipes'][clipe]['quadros']
            esperados = [q for q, v in enumerate(b['valores']) if _numero(v)]
            if not esperados or len(b['valores']) != n or not _numero(b['fps']) or b['fps'] <= 0 or not b['unidade']:
                itens.append(_falta(f'{prop}: referência sem cobertura ou relógio válido', **item))
            elif a is None:
                itens.append(_falta(f'{prop}: canal ausente no lado {lado}', **item))
            elif atual.get('dependencias', atual)['clipes'][clipe]['quadros'] != n or any(
                    a.get(k) != b.get(k) for k in ('fps', 'unidade', 'acao', 'relogio', 'origem_ms', 'metodo')):
                itens.append(_falta(f'{prop}: relógio, ação, método ou unidade incompatível', **item))
            else:
                v = a['valores']
                falta = [q for q in esperados if q >= len(v) or not _numero(v[q])]
                item.update(valor=len(esperados) - len(falta), limite=len(esperados))
                if falta or len(v) != n:
                    item['quadros'] = [falta[0], falta[-1]] if falta else None
                    itens.append(_falta(f'{prop}: cobertura incompleta em {regiao}', **item))
                else:
                    itens.append(dict(estado='aprovado', motivo=f'{prop}: cobertura dos {len(esperados)} quadros medidos', **item))
        return itens
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        return [_falta(f'cobertura sem registro de séries válido: {e}')]
