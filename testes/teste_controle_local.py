"""Simulação original. Nenhum dado do jogo."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from forja import formatos as fm
from forja.decisao import diagnosticar, orientar, testar, validar, reverter, exemplo
from forja.decisao.intervencao import sha
from forja.esqueleto import base_jogo, mover, quat, rot
from forja.projeto import Projeto
from testes.catalogo_sintetico import base_sintetica


def criar(p):
    p = exemplo.criar(p)
    cfg = json.loads((p/'decisao.json').read_text())
    sk = p/'original/corpo.skl'
    ossos = []
    for s,x in [('_l',.22),('_r',-.22)]:
        for nomes,alturas,pai in [(('ombro','cotovelo','mao'),(.92,.68,.43),1),
                                   (('coxa','joelho','pe'),(.8,.4,0.),0)]:
            for nome,z in zip(nomes,alturas):
                cfg['corpo'][nome+s] = nome+s
                ossos.append((nome+s, pai, base_jogo(mover(np.array([x,0.,z])))))
                pai = len(ossos)+8
    esq = fm.acrescentar_ossos(sk, sk, ossos)
    t = np.arange(61)/30
    T,R,S = (np.tile(a,(len(t),1,1)) for a in esq.locais())
    for i,sign in [(12,-1),(18,1)]:
        R[:,i] = quat(rot((1,0,0), 28*np.maximum(0,sign*np.cos(np.pi*t))**2))
    fm.gravar_anm(p/'original/anim/run.anm',T,R,S,esq,30)
    cfg.update(mao_l='livre', eixo_cotovelo_l=[1,0,0], ciclo=True)
    (p/'decisao.json').write_text(json.dumps(cfg))
    return p


def consulta(p):
    return dict(escopo=dict(lado='esquerdo',clipe='run',arquivo='anim/run.anm',regiao='bracos',
                            projeto=p.name,acao='run',fase='apoio_direito'),
                atual=dict(amplitude=0.,janelas=[dict(frames=list(range(24,37)))],
                           sha256=sha(p/'original/anim/run.anm'),rig_sha256=sha(p/'original/corpo.skl')))


def teste_controle_local():
    with TemporaryDirectory() as tmp:
        p = criar(Path(tmp)/'teste')
        with base_sintetica(Projeto(p)):
            from forja.decisao.local import consultar
            q = consultar(p,acao='run',clipe='Run',regiao='bracos',lado='esquerdo',quadros='24:36')
            assert q['estado']=='ok'
            d = diagnosticar(p,pedido='ensaiar a flexão do cotovelo esquerdo',consulta=q)
            plano = orientar(p,d['id'],meta=4,orcamento=2)
            e = testar(p,plano['id'])
            v = validar(p,d['id'],e['id'])
            assert not v['rejeicoes'] and v['aprovacao'] is None
            assert v['observado'] > d['atual']['flexao_graus']
            assert reverter(p,e['id'])['identico']
            assert v['medidas']['janelas'][0]['frames']==q['atual']['janelas'][0]['frames']
            assert v['medidas']['amplitude']>q['atual']['amplitude']
            assert sha(p/'original/anim/run.anm')==q['atual']['sha256'] and not Projeto(p).pacote.exists()

def teste_bloqueios_controle():
    with TemporaryDirectory() as tmp:
        p = criar(Path(tmp)/'teste')
        q = consulta(p)
        q['atual']['janelas'][0]['frames'] = [24,25,26]
        d = diagnosticar(p,pedido='ensaiar',consulta=q)
        assert 'sete quadros' in d['limite']
        for campo in ('sha256','rig_sha256'):
            q = consulta(p)
            q['atual'][campo] = '0'*64
            try:
                diagnosticar(p,pedido='ensaiar',consulta=q)
            except ValueError as erro:
                assert 'obsoleta' in str(erro)
            else:
                raise AssertionError('aceitou consulta obsoleta')
        f = p/'decisao.json'
        cfg = json.loads(f.read_text())
        for alteracao,motivo in [({'eventos':[30]},'protegido'),({'mao_l':'armada'},'mão'),
                                ({'mao_l':None},'mão'),({'eixo_cotovelo_l':[]},'eixo')]:
            f.write_text(json.dumps(cfg|alteracao))
            d = diagnosticar(p,pedido='ensaiar',consulta=consulta(p))
            assert motivo in d['limite']
            try:
                orientar(p,d['id'],meta=3)
            except ValueError as erro:
                assert motivo in str(erro)
            else:
                raise AssertionError('aceitou mão ou pose protegida')
        f.unlink()
        d = diagnosticar(p,pedido='ensaiar',consulta=consulta(p))
        assert 'decisao.json' in d['limite']
        q = consulta(p)
        q['escopo']['clipe']='RunFast'
        d = diagnosticar(p,pedido='ensaiar',consulta=q)
        assert 'grafo' in d['limite']
        assert not Projeto(p).pacote.exists()


def teste_regressoes_exportacao():
    from forja.decisao import braco
    with TemporaryDirectory() as tmp:
        p = criar(Path(tmp)/'teste')
        P,Q = Projeto(p),Projeto(criar(Path(tmp)/'copia'))
        cfg = json.loads((p/'decisao.json').read_text())
        d = diagnosticar(p,pedido='ensaiar',consulta=consulta(p))
        rel = d['arquivo']
        E,(T,R,S),f,C = braco.ler(P,cfg,rel)
        T[30,C['pe_r'],2] += 1.
        R[24,C['cotovelo_l']] = quat(rot((1,0,0),10.))
        fm.gravar_anm(Q.saida(rel),T,R,S,E.sk,f)
        _,falhas = braco.comparar(P,Q,cfg,rel,d)
        for motivo in ('contato','bordas','dose'):
            assert any(motivo in erro for erro in falhas)
