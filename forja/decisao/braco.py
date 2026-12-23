"""Ensaio localizado de flexão. A aprovação continua sendo uma decisão humana."""
from pathlib import Path

import numpy as np

from .. import formatos as fm
from ..atuacao import _qmul
from ..esqueleto import Esqueleto, quat, rot
from . import memoria, sinais


def ler(P, cfg, rel):
    E = Esqueleto(P.novo(P.rel('principal','skl')))
    T,R,S,f,_ = fm.ler_anm(P.novo(rel),E.sk)
    C = {k:E.id(v) for k,v in cfg.get('corpo',{}).items()}
    return E,(T,R,S),f,C


def medir(dados, cfg, alvo):
    from . import local
    E,trs,f,C = dados
    Y = sinais.medir_sinais(E,E.fk(*trs),C,cfg['altura'])
    lado = 'esquerdo' if alvo['sufixo']=='_l' else 'direito'
    r = local.medir(Y,f,lado,janela=(0,1),grupos=alvo['janelas'])
    if len(r['janelas'])!=len(alvo['janelas']):
        raise ValueError('canal ausente no braço')
    amplitudes = []
    for w in r['janelas']:
        if w['cotovelo_graus'] is None:
            raise ValueError('falta flexão do cotovelo')
        amplitudes.append(np.ptp(w['cotovelo_graus']))
    r['flexao_graus'] = float(np.median(amplitudes))
    return r


def diagnosticar(P, cfg, consulta, pedido, usuario):
    from .diagnostico import versao
    from .intervencao import sha
    a = consulta.get('atual') or {}
    e = consulta['escopo']
    rel = e.get('arquivo') or a.get('arquivo')
    if e.get('projeto') != P.nome or e.get('regiao')!='bracos':
        raise ValueError('projeto ou região incompatível')
    if rel and (not rel.lower().endswith('.anm') or Path(rel).is_absolute() or '..' in Path(rel).parts):
        raise ValueError('arquivo de animação inválido')
    rig = P.novo(P.rel('principal','skl'))
    recuperavel = rel and P.novo(rel).is_file() and rig.is_file()
    if recuperavel and (a.get('sha256')!=sha(P.novo(rel)) or a.get('rig_sha256')!=sha(rig)):
        raise ValueError('consulta obsoleta, confira clipe e rig')
    s = {'esquerdo':'_l','direito':'_r'}.get(e.get('lado'))
    janelas = [j['frames'] for j in a.get('janelas',[])]
    alvo = dict(sufixo=s,janelas=janelas)
    atual = {}
    limite = None
    try:
        if a.get('detector','').startswith('tornozelo'):
            raise ValueError('apoio de baixa confiança, confirme por quadros ou tempo')
        if not s or not janelas:
            raise ValueError('faltam lado ou janela confiável')
        if not recuperavel:
            raise ValueError('faltam ANM e rig recuperáveis no projeto, confira a origem no grafo')
        if not Path(rel).is_relative_to(P.rel('principal','animacoes')):
            raise ValueError('arquivo fora da pasta de animações do projeto')
        if Path(rel).stem.casefold()!=e['clipe'].casefold():
            raise ValueError('clipe lógico diferente do arquivo, confira o grafo antes de editar')
        if not cfg.get('corpo') or cfg.get('altura',0)<=0:
            raise ValueError('faltam mapeamento do corpo ou altura em decisao.json')
        if sum('03' in etapa for etapa in P.cfg['etapas'])!=1:
            raise ValueError('falta uma etapa de animação 03 inequívoca')
        dados = ler(P,cfg,rel)
        E,trs,_,C = dados
        n = len(trs[0])
        usados = set()
        for q in janelas:
            if (len(q)<7 or any(type(i)!=int or not 0<=i<n for i in q)
                    or any(j!=i+1 for i,j in zip(q,q[1:])) or usados.intersection(q)):
                raise ValueError('ensaio exige ao menos sete quadros consecutivos sem sobreposição ou volta')
            usados.update(q)
        atual = medir(dados,cfg,alvo)
        if a.get('amplitude') is None or not np.isclose(a['amplitude'],atual['amplitude'],atol=1e-5):
            raise ValueError('a consulta e o perfil medem movimentos diferentes')
        if a.get('fps') is not None and not np.isclose(a['fps'],atual['fps'],atol=.001):
            raise ValueError('cadência da consulta difere do ANM local')
        if cfg.get('mao'+s)!='livre':
            raise ValueError('mão armada, restrita ou sem função confirmada')
        eixo = np.asarray(cfg.get('eixo_cotovelo'+s,[]),float)
        if eixo.shape!=(3,) or not np.isclose(np.linalg.norm(eixo),1):
            raise ValueError('confirme um eixo unitário de flexão no espaço local do cotovelo')
        c,m = C['cotovelo'+s],C['mao'+s]
        if c==m or E.pai[c]!=C['ombro'+s] or set(E.descendentes(c))!={c,m}:
            raise ValueError('cadeia complexa ou possível objeto na mão')
        if not {'pe_l','pe_r','coxa_l','coxa_r','joelho_l','joelho_r','quadril'}<=C.keys():
            raise ValueError('faltam pés para conferir contatos')
        if rel in cfg.get('arquivos_protegidos',[]) or usados.intersection(i%n for i in cfg.get('eventos',[])):
            raise ValueError('arquivo ou evento protegido')
    except (KeyError,ValueError,TypeError) as erro:
        limite = str(erro)
    return memoria.salvar(P.pasta,'diagnostico',versao=versao(P,rel),arquivo=rel,contexto=e,usuario=usuario,
        pedido=pedido,atual=atual,braco=alvo,evidencia=consulta,limite=limite,
        hipoteses=['Uma flexão local pode aumentar a excursão. A pausa pode ser intencional.'])


def orientar(P,d,identificador,meta,orcamento):
    y = d['atual']['flexao_graus']
    if meta is None or not np.isfinite(meta) or not 0<meta-y<=6:
        raise ValueError('informe meta de excursão em graus, aumento positivo até 6°')
    doses = [dict(braco=d['braco'],graus=(meta-y)*k) for k in (1.,.5,.75)]
    return memoria.salvar(P.pasta,'plano',diagnostico=identificador,versao=d['versao'],arquivo=d['arquivo'],
        entrada=d['evidencia']['atual']['sha256'],controle='graus',unidade='graus locais do cotovelo',
        metrica='flexao_graus',inicial=y,meta=meta,limites=[0,6],candidatos=doses[:orcamento],etapa='03',
        preservar='duas poses de cada borda, pés, mão ocupada, cadência e demais cadeias',
        reversao='recuperar ANM anterior',efeito_colateral='deslocamento da mão e alteração de fase')


def aplicar(P,cfg,rel,valores):
    E,(T,R,S),f,C = ler(P,cfg,rel)
    alvo = valores['braco']
    s = alvo['sufixo']
    c = C['cotovelo'+s]
    for q in alvo['janelas']:
        u = np.linspace(0,np.pi,len(q)-2)[1:-1]
        delta = quat(rot(cfg['eixo_cotovelo'+s],valores['graus']*np.sin(u)**2))
        R[q[2:-2],c] = _qmul(R[q[2:-2],c],delta)
    fm.gravar_anm(P.saida(rel),T,R,S,E.sk,f)


def comparar(P,Q,cfg,rel,d):
    from .intervencao import sha
    if sha(Q.novo(Q.rel('principal','skl'))) != d['evidencia']['atual']['rig_sha256']:
        raise ValueError('rig alterado na cópia')
    E,x,f,C = ler(P,cfg,rel)
    dados = ler(Q,cfg,rel)
    _,y,g,_ = dados
    if len(x[0])!=len(y[0]) or abs(f-g)>.001:
        raise ValueError('duração ou cadência alterada')
    u,v = E.fk(*x),E.fk(*y)
    alvo = d['braco']
    z = medir(dados,cfg,alvo)
    c,m = (C[k+alvo['sufixo']] for k in ('cotovelo','mao'))
    externos = sorted(set(range(len(E)))-{c,m})
    falhas = []
    if not np.allclose(u[:,externos],v[:,externos],rtol=0,atol=.0002):
        falhas.append('região protegida ou contato dos pés alterado')
    bordas = np.ones(len(u),bool)
    for q in alvo['janelas']:
        bordas[q[2:-2]]=False
    if not np.allclose(u[bordas],v[bordas],rtol=0,atol=.0002):
        falhas.append('pose ou velocidade nas bordas alterada')
    if not np.allclose(np.abs(np.sum(x[1][:,m]*y[1][:,m],axis=1)),1,atol=1e-6):
        falhas.append('rotação local da mão mudou')
    if not all(np.allclose(x[i],y[i],rtol=0,atol=.0002) for i in (0,2)):
        falhas.append('translação ou escala alterada')
    # Ângulo entre orientações locais, independente do sinal escolhido para o quaternion.
    produto = np.sum(x[1][:,c]*y[1][:,c],axis=1)
    norma = np.linalg.norm(x[1][:,c],axis=1)*np.linalg.norm(y[1][:,c],axis=1)
    z['dose_max_graus'] = np.degrees(2*np.arccos(np.clip(abs(produto)/norma,0,1))).max()
    if not z['dose_max_graus']<=6.05:
        falhas.append('dose angular acima do limite')
    if not np.allclose(u[:,c,:3,3],v[:,c,:3,3],rtol=0,atol=.0002):
        falhas.append('âncora do cotovelo mudou')
    for a,b in zip(d['atual']['janelas'],z['janelas']):
        i,j = a['pico_frame'],b['pico_frame']
        if a['perna_pico_frame']!=b['perna_pico_frame']:
            falhas.append('pico da perna oposta mudou')
        if i is not None and (j is None or abs(i-j)>1):
            falhas.append('pico da mão deslocado mais de um quadro em relação à passada')
        if b['velocidade_max']>a['velocidade_max']+1:
            falhas.append('aumento acima de um comprimento de braço por segundo')
    return z,falhas
