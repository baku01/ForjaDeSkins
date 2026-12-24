"""Integração local com projeto original e exportadores nativos."""
import json
from tempfile import TemporaryDirectory
from pathlib import Path
import numpy as np

from forja.decisao import diagnosticar, orientar, testar, validar, avaliar, preferencias, reverter
from forja.decisao import exemplo, memoria, movimento
from forja.projeto import Projeto
from testes.catalogo_sintetico import base_sintetica


def teste_mesma_media_em_fases_opostas():
    base = np.r_[np.zeros(15),np.ones(15)*10]
    ponta = base / 10
    zero = np.zeros(30)
    assert movimento.localizar(base,ponta,zero,30)['estado']=='sem indício'
    d = movimento.localizar(base,ponta[::-1],zero,30)
    assert d['trechos'][0]['frames']==[15,29] and d['causa']=='cadeia rígida'
    assert movimento.localizar(base,ponta,ponta*.02,30)['causa']=='base móvel'
    assert movimento.localizar(zero,ponta,zero,30)['estado']=='insuficiente'


def teste_cadeia_30_60():
    with TemporaryDirectory() as tmp:
        for f in (30,60):
            p = exemplo.criar(Path(tmp)/str(f),f)
            cfg = json.loads((p/'decisao.json').read_text())
            x = movimento.ler(Projeto(p),cfg,p/'original/anim/run.anm')
            r = movimento.medir_anm(x,cfg)
            assert abs(r['localizacao']['trechos'][0]['ms'][0]-1033)<50
            assert r['amp_ponta']==0 and r['n']==4*f+1


def teste_plano_obsoleto():
    with TemporaryDirectory() as tmp:
        p = exemplo.criar(Path(tmp)/'teste')
        d = diagnosticar(p,pedido='preto e roxo')
        (p/'02_textura.py').write_text('print("outra versão")')
        try:
            orientar(p,d['id'])
        except ValueError as e:
            assert 'versão mudou' in str(e)
        else:
            raise AssertionError('aceitou fonte modificada')


def teste_exportacao_memoria_e_reversao():
    with TemporaryDirectory() as tmp:
        p = exemplo.criar(Path(tmp)/'teste')
        with base_sintetica(Projeto(p)):
            for pedido,meta in [('os tentáculos parecem colados nas costas',9.6),('preto vermelho e roxo',.175)]:
                d = diagnosticar(p,pedido=pedido)
                l = orientar(p,d['id'],meta)
                e = testar(p,l['id'],previas=False)
                assert e['pedido']==pedido and len(e['ordem'])==2 and e['parecer'] is None
                assert any(t['rejeicoes'] for t in e['tentativas'])
                v = validar(p,d['id'],e['id'])
                assert not v['rejeicoes'] and v['aprovacao'] is None
                assert reverter(p,e['id'])['identico'] and not Projeto(p).pacote.exists()
                assert memoria.ler(p,d['id'],'diagnostico')['esquema']==1
                # Voto simulado na alternativa de menor dose, independentemente da letra.
                i = next(i for i,x in enumerate(e['ordem']) if x['valores']==l['candidatos'][1])
                avaliar(p,e['id'],'AB'[i],motivo='mais discreto',simulado=True)
                assert not preferencias(p,{'acao':'ataque'}) and not preferencias(p,usuario='outro')
                assert orientar(p,d['id'],meta)['preferencia'] is None
                assert orientar(p,d['id'],meta,simulado=True)['candidatos'][0]==l['candidatos'][1]
                avaliar(p,e['id'],'invalidar')
                assert orientar(p,d['id'],meta,simulado=True)['candidatos']==l['candidatos']
                avaliar(p,e['id'],'empate',regressao='tronco',simulado=True)
                assert preferencias(p)[0]['regressao']=='tronco'
                avaliar(p,e['id'],'esquecer')
                assert preferencias(p,todas=True)==[]
                Path(v['arquivo']).write_bytes(b'alterada')
                try:
                    validar(p,d['id'],e['id'])
                except ValueError as err:
                    assert 'alterada' in str(err)
                else:
                    raise AssertionError('não detectou troca de arquivo')

def teste_grupo_nao_e_vizinhanca():
    from forja.decisao.corrida import perfil_medido
    a,b,c = [perfil_medido('corre',ch,{}) for ch in ('zed','khazix','yuumi')]
    assert a['origem']==b['origem']!=c['origem']
    assert a['tamanhos'][a['origem']]==116 and c['tamanhos'][c['origem']]==19
    assert a['estimado'] is None
    assert perfil_medido('ataque','zed',{}) is None


def teste_sem_banco_abstem():
    from unittest.mock import patch
    from forja.decisao import cores
    with TemporaryDirectory() as d:
        with patch.object(movimento,'BANCO',Path(d)/'ausente'),patch.object(cores,'BANCO',Path(d)/'ausente'):
            assert not movimento.referencias('corre',{},'x')['selecionadas']
            r = cores.referencias([],{},'x')
            assert not r['selecionadas'] and r['foco_cabeca_jogo']['n']>0
        assert memoria.comparar_modelo(d,{})['estado']=='dados insuficientes'


def teste_malha_deformada_e_fundos():
    from forja.decisao import previas, diagnostico
    from forja.imagens import Modelo
    from PIL import Image
    with TemporaryDirectory() as tmp:
        p = exemplo.criar(Path(tmp)/'teste')
        P = Projeto(p)
        m = Modelo(P,original=True)
        assert np.allclose(m.w.sum(axis=1),1)
        assert m.poses('run',[0,42]).shape==(2,len(m.pos),3)
        r = previas.gerar(P,diagnostico.perfil(P),'pele.tex',[P.orig('pele.tex')]*2,P.trabalho)
        for k in ('malha_claro','malha_escuro'):
            a = np.asarray(Image.open(r[k]))[48:]
            assert np.array_equal(a[:,:320],a[:,320:]) and np.ptp(a)>50


def teste_protecao_e_mascara_invalida():
    from forja.decisao.cores import ler
    from PIL import Image
    with TemporaryDirectory() as tmp:
        p = exemplo.criar(Path(tmp)/'teste')
        cfg = json.loads((p/'decisao.json').read_text())
        cfg['arquivos_protegidos'] = ['pele.tex']
        (p/'decisao.json').write_text(json.dumps(cfg))
        d = diagnosticar(p,pedido='o rosto está escuro',regiao='rosto')
        try:
            orientar(p,d['id'])
        except ValueError as erro:
            assert 'protegido' in str(erro)
        else:
            raise AssertionError('aceitou arquivo previamente protegido')
        Image.new('L',(128,128)).save(p/'rosto.png')
        try:
            ler(p,cfg,p/'original/pele.tex')
        except ValueError as erro:
            assert 'máscara' in str(erro)
        else:
            raise AssertionError('aceitou máscara vazia')
