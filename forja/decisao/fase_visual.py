"""Trechos de uma referência escolhida, medidos no ANM do catálogo sem abrir projeto."""
import re
import sqlite3

import numpy as np

from ..base import banco, relatorio
from . import local, sinais


def vinculo(m, lado):
    """O peso de um osso de arma indica geometria, não prova empunhadura no cliente."""
    sufixo = '_l' if lado == 'esquerdo' else '_r'
    E, C, massa = m['E'], m['C'], m['massa']
    for parte in ('mao', 'cotovelo'):
        if parte+sufixo not in C:
            continue
        nomes = [E.nomes[i] for i in E.descendentes(C[parte+sufixo])
                 if sinais.ARMA.search(E.nomes[i].lower().replace('elbow',''))
                 and massa is not None and massa.m[i] > 0]
        if nomes:
            return dict(empunhadura='não confirmada', vinculo=parte, ossos_com_peso=nomes[:3])
    return dict(empunhadura='desconhecida')


def contexto(trecho, serie, lado):
    """Contexto só nos mesmos instantes. Não substitui o membro ausente pelo contralateral."""
    Y = serie[2]
    i = sinais.IDX['bracoD_frente' if lado == 'esquerdo' else 'bracoE_frente']
    for w in trecho['janelas']:
        f = w['frames']
        outra = Y[f,i:i+3]
        giro = Y[f,sinais.IDX['coluna_gira']]
        w['amplitude_oposta'] = round(float(np.linalg.norm(np.ptp(outra,axis=0))),6) if np.isfinite(outra).all() else None
        w['excursao_peito_graus'] = round(float(np.ptp(np.unwrap(giro,period=360))),3) if np.isfinite(giro).all() else None


def _medir(quem, e, detalhe, perfil=None):
    if not re.fullmatch(r'[a-z0-9_]+/[0-9]+',quem):
        raise ValueError('informe uma referência do catálogo no formato campeao/skin')
    if not banco.BANCO.is_file():
        raise ValueError('catálogo ausente, confira ./f base recursos')
    F = relatorio.Fonte(quem,catalogo=True)
    if F.w.sobre or f'{F.ch}/{F.skin}' != quem:
        raise ValueError('a origem do clipe não é a referência do catálogo')
    d,serie,fases,alvo = local._do_grafo(F,e)
    if perfil is not None:
        perfil.update(alvo)
    if e['fase'].startswith('apoio_') and not fases:
        # O proxy de curvas do catálogo serve à estatística, não confirma o quadro para render.
        fases = dict(apoios=[],origem='apoio não confirmado')
    trecho = local._trecho(e,serie,fases,detalhe=detalhe)
    contexto(trecho,serie,e['lado'])
    return d | trecho | dict(id=quem,ch=F.ch,lado=e['lado'],fase=e['fase'],janela=e['janela']), serie


def eventos(quem, clipe, fase, janela=(0,1), lado='esquerdo', detalhe=False):
    """ID canônico, folha e relógio do grafo. Use anm e sha256 para conferir o render."""
    if fase not in ('clipe','apoio_direito','apoio_esquerdo'):
        raise ValueError('fase desconhecida')
    e = dict(clipe=clipe,acao=None,fase=fase,janela=local.intervalo(janela),intervalo=None,
             lado=lado,referencia=quem)
    return _medir(quem,e,detalhe)[0]


def _limites(e, atual, ref):
    if atual['estado']!='ok' or ref['estado']!='ok':
        return ['evento ou braço indisponível na comparação']
    if atual['acao']!=ref['acao'] or atual['detector']!=ref['detector']:
        return ['ação ou detector incompatível']
    if e['fase']=='quadros' and not np.isclose(atual['fps'],ref['fps']):
        return ['taxas diferentes, compare por evento ou por tempo']
    if e['fase'].startswith('apoio_') and e['campeao']!=ref['ch']:
        linhas = banco.consultar('SELECT ch,locomocao FROM campeoes WHERE ch IN (?,?)',e['campeao'],ref['ch'])
        modos = {x['ch']:x['locomocao'] for x in linhas}
        if not modos.get(ref['ch']) or modos.get(e['campeao'])!=modos[ref['ch']]:
            return ['locomoção desconhecida ou distinta, referência apenas estética']
    return []


def anexar(r, vistos, curva):
    """Mantém a origem escolhida separada da amostra de vizinhos independentes."""
    from ..referencias.busca import resolver
    e = r['escopo']
    pedido = e['referencia']
    try:
        ficha = resolver(pedido)
        e['referencia'] = ficha['id']
        ref,serie = _medir(ficha['id'],e,curva=='referencia')
        ref.update({k:ficha[k] for k in ('nome','id_riot','patch','tipo') if k in ficha})
        limites = _limites(e,r['atual'],ref)
    except (ValueError, KeyError, OSError, SystemExit, sqlite3.Error) as erro:
        r['referencia'] = dict(id=pedido,estado='indisponível',motivo=str(erro),comparavel=False)
        r['limitacoes'].append('a referência solicitada não pôde ser medida')
        return
    ref['comparavel'] = not limites
    r['limitacoes'].extend(limites)
    ref['mesmo_arquivo_e_rig'] = [k for k in ('atual','original') if r[k] and
        all(ref[c]==r[k][c] for c in ('sha256','rig_sha256'))]
    vistos.add(local._assinatura(serie))
    if curva=='referencia':
        r['curva'] = dict(id=ref['id'],fps=ref['fps'],janelas=ref['janelas'])
        ref['janelas'] = [{k:v for k,v in w.items() if k not in ('curva','canais')} for w in ref['janelas']]
    r['referencia'] = ref


def _da_base(ficha, e, detalhe, perfil):
    """Apenas conteúdo medido no mesmo slot, sem inferir um rig compartilhado."""
    if sinais.disponibilidade()['estado'] != 'ok':
        raise ValueError('Confira ./f base recursos e restaure as bases ausentes com ./f base restaurar')
    linhas = banco.consultar("""SELECT DISTINCT m.categoria, m.conteudo, m.skl, c.clipe
        FROM skins s JOIN clipes c ON c.grafo=s.grafo
        JOIN medidas m ON m.anm=c.anm AND m.ch=s.ch AND m.skin=s.skin
        WHERE s.ch=? AND s.skin=? AND m.aditivo=0 AND m.corpo_ok=1""", ficha['ch'], ficha['skin'])
    candidatas = [x for x in linhas if local.chave(x['clipe']) == local.chave(e['clipe'])]
    exatas = [x for x in candidatas if x['clipe'].lower() == e['clipe'].lower()]
    candidatas = exatas or candidatas
    if not candidatas:
        raise ValueError('Sem curva de corpo inteiro para o clipe e slot. Consulte pelos arquivos do cliente.')
    if len(candidatas) > 1:
        raise ValueError('Variante ambígua: ' + ', '.join(x['clipe'] for x in candidatas))
    x = candidatas[0]
    cat = x.pop('categoria')
    local.validar_fase(e, cat)
    serie = sinais.por_id(x['conteudo'])
    if serie is None:
        raise ValueError('Curva ausente ou incompatível. Confira ./f base recursos')
    local.ref.quadro.cache_clear()
    linhas, matriz = local.ref.quadro(cat)
    for i, linha in enumerate(linhas):
        if linha['conteudo'] == x['conteudo']:
            perfil.update({k:v[i] for k,v in matriz.items()})
            break
    else:
        raise ValueError('Perfil corporal indisponível para este clipe')
    trecho = local._trecho(e, serie, detalhe=detalhe)
    contexto(trecho, serie, e['lado'])
    return x | trecho | dict(acao=cat, id=ficha['id'], ch=ficha['ch'], skin=ficha['skin'],
                              origem='curvas.sqlite', empunhadura='desconhecida'), serie


def consultar_catalogo(ident,clipe,lado,fase,janela,quadros,ms,acao,top,curva,pedido,somente_base=False):
    """A skin do catálogo é o alvo independente. Não há projeto nem versão aprovada."""
    from ..referencias.busca import resolver
    from types import SimpleNamespace
    if top<0:
        raise ValueError('top negativo')
    ficha = resolver(ident)
    c = local._catalogo(None,ficha['id'])
    sujeito = SimpleNamespace(nome=None,cfg={},campeao=ficha['ch'])
    e = local._escopo(sujeito,pedido,acao,clipe,'bracos',lado,fase,janela,quadros,ms)
    if not e['clipe'] or not e['lado']:
        raise ValueError('informe clipe e lado anatômico')
    e.update(referencia=ficha['id'],versao=ficha['patch'])
    perfil = {}
    detalhe = curva in ('referencia','atual')
    if somente_base:
        a,serie = _da_base(ficha,e,detalhe,perfil)
    else:
        a,serie = _medir(ficha['id'],e,detalhe,perfil)
    e.update(acao=a['acao'],clipe=a['clipe'])
    a['nome'] = ficha['nome']
    r = dict(escopo=e,estado=a['estado'],atual=a,disponibilidade=sinais.disponibilidade(),
             unidade='amplitude em comprimentos do braço, velocidade em braços/s, flexão em graus',
             exemplos=[],limitacoes=[],decisao='somente investigação')
    if somente_base:
        r['limitacoes'].append('Curvas offline sem inspeção visual. Apoio estimado pelo tornozelo quando solicitado.')
    if e['fase'].startswith('apoio_'):
        a['amplitude_proxy'] = local._trecho(e,serie)['amplitude']
        r['limitacoes'].append('compare a faixa com amplitude_proxy pelo tornozelo, sem sola no catálogo')
    if r['disponibilidade']['estado']!='ok':
        r['limitacoes'].append('somente medição local, sem faixa contextual')
    elif c['estado']=='ok':
        local._comparar(r,perfil,{local._assinatura(serie)},top,curva)
    return local._com_catalogo(r,c)
