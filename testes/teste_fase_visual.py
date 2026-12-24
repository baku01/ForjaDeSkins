"""Provas sem WAD para o alinhamento de uma referência visual escolhida."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from forja.decisao import fase_visual as fase, local
from testes.teste_controle_local import criar
from testes.teste_local import catalogada, provado, registrar
from testes.teste_recursos import minima


def teste_vinculo_visual():
    E = SimpleNamespace(nomes=['L_Elbow','L_Hand','L_Weapon0'],descendentes=lambda i: [0,1,2] if i==0 else [1])
    m = dict(E=E, C=dict(cotovelo_l=0,mao_l=1), massa=SimpleNamespace(m=[1,1,0]))
    assert fase.vinculo(m,'esquerdo')==dict(empunhadura='desconhecida')
    m['massa'].m[2] = .1
    assert fase.vinculo(m,'esquerdo')['vinculo']=='cotovelo'
    assert fase.vinculo(m,'direito')==dict(empunhadura='desconhecida')


def teste_alinhamento_visual():
    y = np.zeros((31,28))
    y[:,12] = np.sin(np.linspace(0,2*np.pi,31))
    y[:,16] = np.nan
    y[:,8] = [179]*28+[-179]*3
    y[:,26] = -np.cos(np.linspace(0,2*np.pi,31))
    serie = True,30.,y
    dados = dict(acao='corre',folha='Run_Base',anm='abcd',sha256='arq',rig_sha256='rig',skin=0)
    F = SimpleNamespace(ch='minimo',skin=0,w=SimpleNamespace(sobre={}))
    contato = dict(origem='estimativa pela sola',apoios=[
        dict(pe='direito',frames=[27,28,29,0,1,2,3]),
        dict(pe='esquerdo',frames=[5,6,7]),
        dict(pe='direito',frames=[12,13,14,15,16,17,18])])
    with minima(), patch.object(fase.relatorio,'Fonte',return_value=F), patch.object(local,'_do_grafo') as medir:
        medir.return_value = (dados,serie,contato,{})
        r = fase.eventos('minimo/0','Run','apoio_direito',(.35,.65),detalhe=True)
        a,b = r['janelas']
        assert a['frames']==[29,0,1] and b['frames']==[14,15,16]
        assert a['cruza_ciclo'] and a['ms']==[966.67,0,33.33]
        assert a['amplitude_oposta'] is None and a['excursao_peito_graus']==2
        assert len(a['curva'])==3 and a['curva'][1][0]==0
        medir.return_value = (dados,serie,None,{})
        r = fase.eventos('minimo/0','Run','apoio_direito')
        assert r['estado']=='sem contato confiável' and r['amplitude'] is None


def teste_escolha_visual():
    from forja.referencias import busca
    with TemporaryDirectory() as tmp,catalogada():
        p = criar(Path(tmp)/'teste')
        registrar(p)
        escopo = dict(clipe='Run',lado='esquerdo',regiao='bracos',fase='clipe')
        ficha = dict(id='minimo/0',nome='Mínimo')
        def medir(quem,e,detalhe):
            y = np.zeros((31,28))
            serie = True,30.,y
            dados = dict(id=quem,ch='minimo',skin=0,acao='corre',sha256='arq',rig_sha256='rig')
            return dados | local._trecho(e,serie,detalhe=detalhe),serie
        with patch.object(busca,'resolver',return_value=ficha), patch.object(fase,'_medir',medir):
            r = local.consultar(p,**escopo,referencia='123',curva='referencia')
            provado(r,'minimo/0')
            assert r['escopo']['referencia']=='minimo/0'
            assert r['referencia']['comparavel'] and r['referencia']['amplitude']==0
            assert r['curva']['janelas'][0]['curva'] and r['amostra']['campeoes']==0
            assert r['referencia']['mesmo_arquivo_e_rig']==[]
        with patch.object(busca,'resolver',side_effect=ValueError('ID ausente')):
            r = local.consultar(p,**escopo,referencia='desconhecida')
            assert r['atual']['estado']=='ok' and r['referencia']['estado']=='indisponível'
            assert 'referencia' not in r['diferencas']
        assert not (p/'trabalho').exists()


def teste_referencia_sem_registro_nao_e_medida_nem_comparada():
    from forja.referencias import busca
    proibido = lambda onde: patch.object(*onde,side_effect=AssertionError('comparou sem catálogo'))
    with TemporaryDirectory() as tmp,catalogada():
        p = criar(Path(tmp)/'teste')
        escopo = dict(clipe='Run',lado='esquerdo',regiao='bracos',fase='clipe',curva='referencia')
        # projeto sem registro; depois, projeto registrado com referência que a base não tem
        for ident,motivo in (('minimo/0','registrar_construcao'),('outro/0',"'outro/0' ausente")):
            if ident=='outro/0':
                registrar(p)
            with patch.object(busca,'resolver',return_value=dict(id=ident,nome='X')), proibido((fase,'_medir')), proibido((local,'_comparar')):
                r = local.consultar(p,**escopo,referencia='123')
            assert r['estado']!='ok' and r['catalogo']['estado']=='inconclusivo' and motivo in r['catalogo']['motivo'], r['catalogo']
            assert r['referencia']['comparavel'] is False and r['referencia']['estado']=='indisponível' and 'amplitude' not in r['referencia']
            assert r['atual']['estado']=='ok' and 'curva' not in r and 'amostra' not in r and not r['diferencas']


if __name__=='__main__':
    teste_vinculo_visual()
    teste_alinhamento_visual()
    teste_escolha_visual()
    teste_referencia_sem_registro_nao_e_medida_nem_comparada()
