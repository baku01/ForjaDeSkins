"""Medição no referencial do portador, mantendo o relógio do ANM."""
import numpy as np

from .. import formatos as fm
from ..esqueleto import Esqueleto, orto
from ..base import BANCO, medir
from . import referencias as ref
from .ajuste import ajustar


def ler(P, cfg, arquivo):
    E = Esqueleto(P.novo(P.rel('principal','skl')))
    T,R,S,f,_ = fm.ler_anm(arquivo,E.sk)
    c = [E.id(i) for i in cfg['cadeia']]
    b = E.id(cfg['base'])
    if len(c)<4 or len(T)<8 or f<=0 or cfg['altura']<=0:
        raise ValueError('amostra insuficiente para a cadeia')
    C = {k:E.id(v) for k,v in cfg['corpo'].items()}
    return E,(T,R,S),f,c,b,C


def editar(dados, cfg, valores):
    E,a,f,c,b,C = dados
    return ajustar(E,a,f,valores,cfg.get('ciclo',False),C,[(c,b)],cfg['altura'])


def localizar(base, ponta, ancora, fps):
    if len(base)<6 or not np.isfinite([base,ponta,ancora]).all():
        return dict(estado='insuficiente')
    if np.max(ancora) > .001:
        causa, q = 'base móvel', ancora > .001
    elif np.max(base)<1:
        return dict(estado='insuficiente', motivo='portador parado')
    else:
        q = (base > .25*np.max(base)) & (ponta < .01)
        causa = 'cadeia rígida'
    blocos = np.split(np.flatnonzero(q), np.flatnonzero(np.diff(np.flatnonzero(q))>1)+1)
    trechos = [dict(frames=[int(v[0]),int(v[-1])], ms=[round(1000*int(i)/fps) for i in (v[0],v[-1])],
                    duracao_ms=round(len(v)*1000/fps)) for v in blocos if len(v)>=max(2,round(.08*fps))]
    return dict(estado='indício' if trechos else 'sem indício', causa=causa if trechos else None, trechos=trechos)


def medir_anm(dados,cfg):
    E,a,f,c,b,C = dados
    W = E.fk(*a)
    X = W[...,:3,3]
    R = orto(W[:,b])
    D = np.einsum('nji,nkj->nki', R, X[:,c]-X[:,[b]])
    A = np.linalg.norm(D[:,0]-D[0,0],axis=-1)
    V = np.linalg.norm(np.gradient(D[:,-1]-D[:,0],axis=0),axis=-1)*f
    G = np.linalg.norm(np.gradient(R,axis=0),axis=(1,2))*f*180/np.pi/np.sqrt(2)
    alt = cfg['altura']
    L,_ = medir._cadeias(E,W,X*100/alt,C,f,[(c,b)],alt,cfg.get('ciclo',False),[])
    if not L:
        raise ValueError('cadeia ausente ou degenerada')
    _,vel,acel,jerk = medir.derivadas(D[:,-1]-D[:,0],f,cfg.get('ciclo',False),3)
    p95 = lambda x: float(np.percentile(np.linalg.norm(x,axis=-1),95))
    return L[0] | dict(corpo=corpo(E,W,f,cfg.get('ciclo',False)),
                       ponta_p95=dict(m_s=p95(vel),m_s2=p95(acel),m_s3=p95(jerk)),
                       fps=f, n=len(W), ancora_m=A.max(), comprimento_m=np.linalg.norm(np.diff(D,axis=1),axis=-1).sum(1).mean(),
                       penetracao_m=max(0.,cfg['raio_m']-np.linalg.norm(D,axis=-1).min()),
                       localizacao=localizar(G,V,A,f), curvas=dict(portador_graus_s=G.tolist(),ponta_m_s=V.tolist(),
                       ancora_m=A.tolist(),cadeia_m=D.tolist(), mundo_m=X[:,[b,*c]].tolist()))


def referencias(cat,x,excluir):
    r = dict(criterio='ação, função inferida, gomos e comprimento/altura', selecionadas=[], excluido=excluir)
    if not BANCO.exists():
        return r | dict(limite='sem banco de cadeias, sem estimativa individual')
    linhas,_ = ref.soltas(cat,x['tipo'],x['gomos'],x['comp'],sem=(excluir,),k=120)
    vistos,conteudos = set(),set()
    for a in sorted(linhas,key=lambda a:a['tipo']!=x['tipo']):
        if a['ch'] in vistos or a['conteudo'] in conteudos or a['amp_ponta'] is None:
            continue
        if a['tipo']!=x['tipo'] and (len(vistos)>=5 or a['tipo']!='cauda' or x['tipo']!='tentaculo'):
            continue
        vistos.add(a['ch'])
        conteudos.add(a['conteudo'])
        r['selecionadas'].append({k:a[k] for k in ('ch','skin','clipe','conteudo','tipo','cadeia','distancia','amp_ponta','atraso_gomo_ms')})
        if len(vistos)>=12:
            break
    v = np.array([a['amp_ponta'] for a in r['selecionadas']])
    return r | dict(campeoes=len(v),skins=len(v),clipes=len(v),excluidas_na_janela=len(linhas)-len(v),
                    relaxou=sorted({a['tipo'] for a in r['selecionadas']}-{x['tipo']}),
                    amp_ponta=ref.faixa(v,np.ones(len(v)),x['amp_ponta']))


def corpo(E,W,fps,ciclo):
    from .. import arcos, dorso, pernas, ritmo
    r = dict(arcos=arcos.medir(E,W,fps,ciclo))
    if r['arcos']:
        r['pernas'] = medir._curto(pernas.resumo(pernas.curvas(E,W)))
    if None not in ritmo.quadril_e_cabeca(E):
        r['ritmo'] = ritmo.ciclo(W,E)
    try:
        r['dorso'] = {k:v.tolist() for k,v in dorso.curvas(E,W).items()}
    except KeyError:
        r['dorso'] = None
    return r


def malha(P,rel):
    """Em projetos completos a esfera do portador é só a triagem inicial."""
    from pathlib import Path
    from .. import chao, contato, percepcao
    clipe = Path(rel).stem
    m = percepcao._modelo(P,'nova')
    alvo,W,f = percepcao._alvo(P,'nova',clipe,False)
    r = dict(chao_cm={k:float(z.min()) for k,z in chao.medir(m,clipe).items()},
             tela=percepcao.medir(alvo,W,f),fps_grafo=f)
    if P.cfg['colisao']['pares']:
        try:
            r['contatos'] = contato._medir(P.pasta,'principal',clipe,False)
        finally:
            contato._medir.g.pop((P.pasta,'principal',False),None)
    return r
