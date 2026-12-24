"""Recortes adicionais. Só comparam medidas com o mesmo significado."""
import hashlib
import sqlite3
from pathlib import Path

import numpy as np

from ..base import banco, relatorio
from ..esqueleto import orto
from . import cores, referencias as ref


def _cor(p, material, mascara):
    if not mascara or not material or Path(mascara).is_absolute() or '..' in Path(mascara).parts:
        raise ValueError('informe material e máscara relativa ao projeto')
    tex = p.modelos()['principal']['texturas'][material]
    if Path(tex).is_absolute() or '..' in Path(tex).parts:
        raise ValueError('textura fora do projeto')
    def medir(arq):
        a,m = cores.ler(p.pasta,dict(mascara=mascara),arq)
        x = cores.medir(a,m)
        return dict(L50=x['L50'],area_pct=x['area_pct'],contraste=x['contraste'],sha256=hashlib.sha256(arq.read_bytes()).hexdigest())
    return dict(atual=medir(p.novo(tex)),original=medir(p.orig(tex)),unidade='L OKLab, UV',
                mascara_sha256=hashlib.sha256((p.pasta/mascara).read_bytes()).hexdigest(),
                limite='sem máscaras equivalentes no catálogo, paleta global excluída')


def _cadeias(F,clipe,segmento):
    c = F.clipe(clipe)
    if c['soma']:
        raise ValueError('clipe aditivo')
    _,linhas,_ = relatorio.medir_clipe(F,c)
    E,W = F.m['E'],c['W']
    valores = {}
    for ids,b in F.m['cad']:
        nome = E.nomes[ids[0]]
        x = next((x for x in linhas if x['cadeia']==nome),None)
        if not x:
            continue
        v = W[:,ids[0],:3,3]-W[:,b,:3,3]
        fixo = np.einsum('nji,nj->ni',orto(W[:,b,:3,:3]),v)
        valores[nome] = {k:x.get(k) for k in ('tipo','gomos','comp','giro_'+segmento,'penetra','estica')}
        pais = []
        i = int(E.pai[ids[0]])
        while i>=0 and i not in pais:
            pais.append(i)
            i = int(E.pai[i])
        tronco = next((i for i in pais if E.nomes[i].lower().startswith(('spine','chest','torso'))),None)
        medidas = valores[nome]
        medidas.update(ancestrais=[E.nomes[i] for i in pais],tronco=E.nomes[tronco] if tronco is not None else None)
        def deslocamento(osso,referencial):
            if referencial is None:
                return None
            z = W[:,osso,:3,3]-W[:,referencial,:3,3]
            local = np.einsum('nji,nj->ni',orto(W[:,referencial,:3,:3]),z)
            return round(float(np.linalg.norm(local-local[0],axis=1).max()),6)
        medidas['deriva_raiz_pai_m'] = deslocamento(ids[0],pais[0] if pais else None)
        medidas['ponta_relativa_tronco_m'] = deslocamento(ids[-1],tronco)
        medidas.update(portador_estimado=E.nomes[b],**{k:x.get(k) for k in
            ('giro_raiz','giro_meio','giro_ponta','atraso_gomo_ms','segue_ms','segue_corr','onda')})
        valores[nome]['deriva_ancora_m'] = float(np.linalg.norm(fixo-fixo[0],axis=1).max())
    return valores,c['categoria']


def consultar(p,dominio,clipe,top,*,catalogo,cadeia=None,segmento=None,material=None,mascara=None,para=None,angulo=None,referencia=None):
    """`catalogo`: a consulta já feita. Sem `ok`, para nas medidas do próprio alvo: nem faixa nem exemplos de outros campeões."""
    provado = catalogo['estado']=='ok'
    if top<0:
        raise ValueError('top negativo')
    ch = referencia['ch'] if referencia else p.campeao
    def fonte(prefixo=''):
        if referencia:
            return relatorio.Fonte(referencia['id'],catalogo=True)
        return relatorio.Fonte(prefixo+str(p.pasta))
    escopo = dict(projeto=p.nome if p else None,dominio=dominio,clipe=clipe,material=material,mascara=mascara,
                  cadeia=cadeia,segmento=segmento,para=para,angulo=angulo)
    if referencia:
        escopo.update(referencia=referencia['id'],patch=referencia['patch'])
    r = dict(escopo=escopo,decisao='somente investigação',exemplos=[])
    try:
        if dominio=='cor':
            return r | _cor(p,material,mascara)
        if not clipe and dominio!='virada':
            raise ValueError('informe --clipe')
        if dominio=='virada':
            if not angulo or not 0<abs(angulo)<=180:
                raise ValueError('use --angulo assinado entre -180 e 180, sem zero')
            r.update(metodo='cabeça no clipe aditivo TurnAngle do catálogo',unidade='graus',
                     limite='sem observação da orientação após clique no cliente')
            if not banco.BANCO.exists():
                return r | dict(estado='banco ausente')
            if not provado:
                return r
            linhas = banco.consultar("""SELECT ch,grafo,clipe,valor,pico,pico_ms FROM viradas
                WHERE motor='TurnAngle' AND aditivo=1 AND parte='cabeca' AND valor=? ORDER BY ch,grafo""",angulo)
            r['origens_catalogadas'] = [x for x in linhas if x['ch']==ch
                and (not referencia or x['grafo']==referencia['id'])][:top]
            campo = 'pico'
        elif dominio=='troca':
            if not para:
                raise ValueError('informe o destino com --para')
            for k,prefixo in [('atual',''),('original','riot:')]:
                if referencia and prefixo:
                    continue
                misturas = relatorio.misturas(fonte(prefixo),clipe,para)
                r[k] = [{n:x[n] for n in ('de','para','ms','origem','mesma_fase','saida','entrada','etapa')} for x in misturas]
            r.update(metodo='simulação da mistura no grafo',unidade='ms',limite='sem observação no cliente')
            if not banco.BANCO.exists() or len(r['atual'])!=1:
                return r | dict(estado='sem par direto comparável ou sem banco')
            if not provado:
                return r
            linhas = banco.consultar("""SELECT ch AS grafo,de,para,ms,origem FROM trocas
                WHERE de=? AND para=? AND etapa='direta' AND principal=1 ORDER BY ch""",clipe,para)
            for x in linhas:
                x['ch'] = x['grafo'].split('/')[0]
            campo = 'ms'
        elif dominio=='soltas':
            if segmento not in ('raiz','meio','ponta'):
                raise ValueError('informe --segmento raiz, meio ou ponta')
            atuais,cat = _cadeias(fonte(),clipe,segmento)
            if cadeia not in atuais:
                return r | dict(estado='escolha uma cadeia',opcoes=list(atuais),
                    ancoras={k:v['portador_estimado'] for k,v in atuais.items()})
            x = atuais[cadeia]
            r.update(atual=x,unidade='graus',cadeias={k:[v['deriva_ancora_m'],v['penetra']] for k,v in atuais.items()},
                     limite='deriva em m e penetração nas cápsulas por cadeia, sem colisão entre malhas')
            if not referencia:
                r['original'] = _cadeias(fonte('riot:'),clipe,segmento)[0].get(cadeia)
            if not banco.BANCO.exists():
                return r | dict(estado='banco ausente')
            if not provado:
                return r
            ref._cadeias.cache_clear()
            cand,_ = ref.soltas(cat,x['tipo'],x['gomos'],x['comp'],sem=(ch,),k=120)
            campo = 'giro_'+segmento
            linhas = [{k:y[k] for k in ('ch','skin','conteudo','cadeia','clipe','distancia',campo)}
                      for y in cand if y['tipo']==x['tipo']]
        else:
            raise ValueError('domínio desconhecido')
        unicos = {}
        for x in linhas:
            if x['ch']!=ch and x[campo] is not None:
                unicos.setdefault(x['ch'],x)
        v = np.array([x[campo] for x in unicos.values()])
        return r | dict(campo=campo,campeoes=len(v),faixa=ref.faixa(v,np.ones(len(v))),exemplos=list(unicos.values())[:top])
    except (KeyError,ValueError,SystemExit,OSError,sqlite3.Error) as exc:
        return r | dict(estado='recorte indisponível',motivo=str(exc))
