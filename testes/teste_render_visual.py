"""Prancha, cache por dependência e erros, com silhueta geométrica sintética."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from forja.referencias import render, prancha
from testes.teste_busca_visual import catalogo


def linha(i=0):
    a = Image.new('RGBA',(48,60))
    d = ImageDraw.Draw(a)
    d.polygon([(4+i,54),(24,5),(44,54)],fill='#973CC9')
    d.ellipse((17,29,33,45),fill='#F6DFA0')
    return dict(id='teste/1',nome='Geometria',pose=f'Teste   ·   q{i}   ·   {i*40} ms',
                cor=prancha.cores(a),vistas=[dict(imagem=a,vista='jogo',largura_m=.8,altura_m=1.,
                                                origem=np.array([i*.1,0.]))])


def teste_cache_visual():
    with catalogo() as (jogo,wad,pacote),TemporaryDirectory() as d:
        original = pacote.return_value.ler.side_effect
        tex = [b'primeira']
        pacote.return_value.ler.side_effect = lambda x:tex[0] if x=='cor.tex' else original(x)
        def modelo(ref,caminho,op):
            return dict(id=ref['id'],nome=ref['nome'],clipe='Teste',fps=25,forma='inicial',quadros=[0],
                        pacote=str(caminho),arquivos={'cor.tex':render.hash_de(tex[0])},faltas=[]),[linha()]
        with patch.object(render,'CACHE',Path(d)),patch.object(render,'campeoes',return_value={'zed':wad}), \
                patch.object(render,'_modelo',side_effect=modelo) as m:
            def obter(**kw):
                return render.renderizar('zed/13','238013',vistas='jogo',tamanho=250,**kw)
            a = obter()
            assert not a['cache'] and len(a['referencias'])==1 and m.call_count==1
            assert 'aproximada' in a['limitacoes'][0] and a['camera']['jogo'][1]==56
            assert obter()['cache'] and m.call_count==1
            tex[0] = b'segunda'
            b = obter()
            assert not b['cache'] and b['imagem']!=a['imagem']
            assert obter(fundo='contraste')['imagem']!=b['imagem']
            with patch.object(render,'_versao',return_value='outra'):
                assert not obter()['cache']
            Path(b['imagem']).write_bytes(b'incorreta')
            assert not obter()['cache']
            with Image.open(b['imagem']) as im:
                im.verify()
            m.side_effect = ValueError('nenhuma textura de cor lida')
            z = obter(material='vidro')
            assert z['imagem'] is None and 'textura' in z['motivo'] and z['referencias'][0]['id']=='zed/13'


def teste_sem_pacote_visual():
    with catalogo(),patch.object(render,'campeoes',return_value={}):
        r = render.renderizar('zed/13')
        assert r['imagem'] is None and 'WAD' in r['motivo']
        assert render.renderizar('zed/13',vistas='cliente_exato')['estado']=='indisponível'


def teste_temporal_visual():
    linhas = [linha(i) for i in range(3)]
    prancha.alinhar(linhas)
    vistas = [l['vistas'][0] for l in linhas]
    assert vistas[0]['imagem'].width==vistas[2]['imagem'].width
    assert vistas[0]['imagem'].getbbox()[0]<vistas[2]['imagem'].getbbox()[0]
    folha,k = prancha.sequencia(linhas,'neutro',240,None)
    assert folha.width>folha.height and k>0


if __name__=='__main__':
    teste_cache_visual()
    teste_sem_pacote_visual()
    teste_temporal_visual()
    with TemporaryDirectory() as d:
        p = Path(d)/'simulacao.mp4'
        linhas = [linha(i) for i in range(8)]
        prancha.alinhar(linhas)
        render._video(p,linhas,25,'neutro',240,None)
        assert p.stat().st_size>100
        print('MP4 sintético',p.stat().st_size,'bytes')


def teste_angulos_e_animacoes():
    from forja.referencias import angulos, por_animacao
    from forja.referencias.animacoes import preferida
    assert preferida('Run',['Run_Homeguard','Run_Base','Run_Fast'])=='Run_Base'
    assert preferida('Spell1',['Spell1_-90','Spell1_0'])=='Spell1_0'
    assert len(angulos.expandir('volta,frente,perfil,costas'))==8
    assert angulos.expandir('225:56,-135:56')==['225:56']
    assert [angulos.angulo(v) for v in angulos.expandir('jogo360')]==[(i,56) for i in range(0,360,45)]
    with catalogo():
        assert render.renderizar('zed/13',vistas='90:92')['imagem'] is None
        assert render.renderizar('zed/13',clipe='Run',amostras=4,quadros='1')['imagem'] is None
    with patch.object(render,'renderizar',return_value=dict(estado='ok',imagem='exemplo.png')) as m:
        r = por_animacao('teste/1','Run, Attack1,Run')
        assert r['geradas']==2 and m.call_count==2 and m.call_args.kwargs['amostras']==5
    l = linha()
    l['vistas'] = [l['vistas'][0] | dict(vista=v) for v in angulos.expandir('volta')]
    im,_ = prancha.montar([l],'neutro',240,None)
    assert im.height>2*240 and im.width<5*240
