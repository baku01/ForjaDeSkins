"""Grupo de corrida, cor sem banco e máscara de cor, num projeto sintético."""
import json
from tempfile import TemporaryDirectory
from pathlib import Path

from forja.decisao import exemplo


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
        with patch.object(cores,'BANCO',Path(d)/'ausente'):
            r = cores.referencias([],{},'x')
            assert not r['selecionadas'] and r['foco_cabeca_jogo']['n']>0


def teste_mascara_vazia_e_recusada():
    from forja.decisao.cores import ler
    from PIL import Image
    with TemporaryDirectory() as tmp:
        p = exemplo.criar(Path(tmp)/'teste')
        cfg = json.loads((p/'decisao.json').read_text())
        Image.new('L',(128,128)).save(p/'rosto.png')
        try:
            ler(p,cfg,p/'original/pele.tex')
        except ValueError as erro:
            assert 'máscara' in str(erro)
        else:
            raise AssertionError('aceitou máscara vazia')
