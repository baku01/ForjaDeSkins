"""Prova opcional com instalação local. Não inicia projeto nem usa a rede."""
from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import copyfile
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image

DESTINO = Path('.cache/visual/entrega')


def main():
    DESTINO.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as vazio:
        env = dict(os.environ,FORJA_SEM_REDE='1',FORJA_SKINS=vazio)
        def cli(*args):
            saida = subprocess.check_output(['./f',*args,'--json'],env=env)
            return json.loads(saida)

        def mostrar(nome,*args):
            r = cli('referencia',*args)
            assert r.get('imagem'),r
            f = Path(r['imagem'])
            with Image.open(f) as im:
                im.verify()
            copyfile(f,DESTINO/(nome+'.png'))
            copyfile(r['detalhes'],DESTINO/(nome+'.json'))
            print(nome,sha256(f.read_bytes()).hexdigest(),r['cache'],flush=True)
            return r

        busca = cli('referencia','buscar','Dizimador de Galáxia','--idioma','pt_BR','--top','2','--miniaturas')
        (DESTINO/'busca.json').write_text(json.dumps(busca,ensure_ascii=False,indent=2))
        a,b = busca['candidatos']
        assert a['id']=='zed/13' and a['id_riot']==238013 and b['id']=='zed/68'
        assert all(x['miniatura'] for x in (a,b))
        vistas = ['--vistas','frente,costas,3q,jogo','--fundo','contraste','--tamanho','440']
        um = mostrar('zed','render',a['id'],*vistas)
        outro = cli('referencia','render',str(a['id_riot']),*vistas)
        assert outro['cache'] and outro['imagem']==um['imagem']
        mostrar('variantes','comparar',a['id'],b['id'],'--vistas','frente,3q','--tamanho','330')
        mostrar('armadura','render',a['id'],'--vistas','frente','--material','Suit_MAT','--tamanho','390')
        erro = cli('referencia','render',a['id'],'--material','inexistente')
        assert erro['imagem'] is None and 'ausente' in erro['motivo']
        mostrar('rubi','render','zed/24','--vistas','frente','--tamanho','320')
        asas = cli('referencia','buscar','apêndices dorsais articulados','--top','3')
        (DESTINO/'dorsais-busca.json').write_text(json.dumps(asas,ensure_ascii=False,indent=2))
        ids = [x['id'] for x in asas['candidatos']]
        mostrar('dorsais','comparar',*ids,'--vistas','3q,costas,jogo','--tamanho','310')
        mostrar('ombros','render',ids[1],'--foco','ombros','--vistas','frente,costas,3q','--tamanho','370')
        for x in asas['candidatos']:
            r = cli('decidir','consultar','--referencia',x['id'],'--dominio','soltas','--clipe','Run',
                    '--cadeia',x['evidencia']['cadeia'],'--segmento','ponta')
            assert r['atual']['tronco']
            (DESTINO/(x['ch']+'-cadeia.json')).write_text(json.dumps(r,ensure_ascii=False,indent=2))
        trecho = ['--clipe','Run','--fase','apoio_direito','--janela','0.35:0.65']
        z = mostrar('apoio','render',a['id'],*trecho,'--foco','braco_esquerdo','--vistas','frente','--tamanho','275')
        d = cli('decidir','consultar','--referencia',a['id'],*trecho,'--lado','esquerdo','--curva','referencia')
        assert z['referencias'][0]['quadros']==d['atual']['janelas'][0]['frames']==[17,18,19,20,21]
        assert json.loads(Path(z['detalhes']).read_text())['fontes'][0]['evento']['sha256']==d['atual']['sha256']
        (DESTINO/'medidas.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
        assert not list(Path(vazio).iterdir())


if __name__=='__main__':
    main()
