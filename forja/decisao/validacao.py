"""Restrições obrigatórias antes de classificar por ganho."""
import shutil
import numpy as np
from pathlib import Path

from ..catalogo_comparacao import consultar as catalogar
from ..projeto import Projeto
from . import cores, movimento, memoria
from .diagnostico import medir, perfil, conferir
from .intervencao import sha


def comparar(P,Q,cfg,rel,a,b):
    falhas = []
    if rel.endswith('.tex'):
        x,m = cores.ler(P.pasta,cfg,P.novo(rel))
        y,_ = cores.ler(Q.pasta,cfg,Q.novo(rel))
        if not np.array_equal(x[~m],y[~m]) or not np.array_equal(x[...,3:],y[...,3:]):
            falhas.append('região protegida ou alfa mudou')
        if b['L95']>cfg['limite_L']:
            falhas.append('luz acima do teto')
    else:
        E,x,f,c,_,_ = movimento.ler(P,cfg,P.novo(rel))
        _,y,g,*_ = movimento.ler(Q,cfg,Q.novo(rel))
        if len(x[0])!=len(y[0]) or abs(f-g)>.001:
            return ['duração ou fps mudou']
        u,v = E.fk(*x),E.fk(*y)
        outros = sorted(set(range(len(E)))-set(c))
        if not np.allclose(u[:,outros],v[:,outros],atol=.0001):
            falhas.append('movimento fora da cadeia')
        q = cfg.get('eventos',[]) + ([] if cfg.get('ciclo') else [0,-1])
        if q and not np.allclose(u[q],v[q],atol=.0001):
            falhas.append('pose protegida mudou')
        if b['ancora_m']>.001 or abs(a['comprimento_m']-b['comprimento_m'])>.001 or b['estica']>a['estica']+.001:
            falhas.append('ancoragem ou comprimento')
        if b['penetracao_m']>a['penetracao_m']+.001:
            falhas.append('penetração na esfera do portador')
        if 'malha' in a:
            for parte,z in a['malha']['chao_cm'].items():
                if b['malha']['chao_cm'].get(parte,-np.inf)<min(0,z)-.1:
                    falhas.append('chão: '+parte)
            for k,item in a['malha'].get('contatos',{}).items():
                if b['malha']['contatos'].get(k,[np.inf])[0]>item[0]+.1:
                    falhas.append('regressão: '+k)
        if b['amp_ponta']>cfg['limite_graus']:
            falhas.append('amplitude acima do teto')
    return falhas


def validar(nome,antes,depois):
    P = Projeto(nome)
    p = P.pasta
    d = memoria.ler(p,antes,'diagnostico')
    e = memoria.ler(p,depois,'ensaio')
    if e['diagnostico']!=antes or not e['melhor']:
        raise ValueError('par incompatível ou sem alternativa válida')
    conferir(P,d)
    a = next(t for t in e['tentativas'] if t['arquivo']==e['melhor'])
    rel = d['arquivo']
    Q = Projeto(Path(a['arquivo']).parents[len(Path(rel).parts)+1])
    if sha(Q.novo(rel))!=a['sha'] or sha(Path(e['antes']))!=e['entrada']:
        raise ValueError('saída ou cópia inicial alterada')
    cfg = perfil(P)
    catalogo = catalogar(p)
    sem_registro = [] if catalogo['estado']=='ok' else ['catálogo inconclusivo: '+catalogo['motivo']]
    if 'braco' in d:
        from . import braco
        z,falhas = braco.comparar(P,Q,cfg,rel,d)
        return dict(esquema=1,antes=antes,depois=depois,sha=a['sha'],rejeicoes=falhas+sem_registro,catalogo=catalogo,
                    inicial=d['atual'],medidas=z,observado=z['flexao_graus'],arquivo=e['melhor'],aprovacao=None)
    z = medir(Q,cfg,rel,Q.novo(rel))
    return dict(esquema=1,antes=antes,depois=depois,sha=a['sha'],rejeicoes=comparar(P,Q,cfg,rel,d['atual'],z)+sem_registro,catalogo=catalogo,
                previsto=a['previsto'],observado=a['observado'],arquivo=e['melhor'],aprovacao=None)


def reverter(nome,ensaio):
    """Recupera bytes em arquivo novo, sem destruir a evidência nem tocar na skin."""
    p = Projeto(nome).pasta
    e = memoria.ler(p,ensaio,'ensaio')
    src = Path(e['antes'])
    if sha(src)!=e['entrada']:
        raise ValueError('cópia inicial mudou')
    dst = src.with_stem('restaurado')
    with dst.open('xb') as f,src.open('rb') as g:
        shutil.copyfileobj(g,f)
    return dict(arquivo=str(dst),identico=sha(dst)==e['entrada'])
