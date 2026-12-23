"""Busca offline com catálogo descartável. Nenhum jogo ou projeto necessário."""
from contextlib import contextmanager, closing
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest.mock import patch

from forja.base import banco
from forja.referencias import busca


@contextmanager
def catalogo():
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        jogo = p/'Game'
        jogo.mkdir()
        (jogo/'content-metadata.json').write_text('{"version":"teste"}')
        wad = p/'Plugins/rcp-be-lol-game-data/pt_BR-assets.wad'
        wad.parent.mkdir(parents=True)
        wad.write_bytes(b'mock')
        def ler(caminho):
            if caminho.endswith('skinlines.json'):
                return b'[{"id":73,"name":"Odisseia"}]'
            return json.dumps([dict(id=238013, name='Zed Dizimador de Galáxias',
                chromas=[dict(id=238024,name='Zed Dizimador de Galáxias (Rubi)')]),
                dict(id=238068,name='Zed Dizimador de Galáxias Quântico'),
                dict(id=147001,name='Forma 1',questSkinInfo=dict(tiers=[dict(id=147002,name='Forma 2')]))]).encode()
        with patch.object(banco,'BANCO',p/'lol.sqlite'),patch.dict(os.environ,FORJA_SEM_REDE='1'), \
                patch.object(banco,'baixar',side_effect=AssertionError),patch.object(busca.projeto,'pasta_do_jogo',return_value=jogo), \
                patch.object(busca.fm,'Wad') as pacote:
            pacote.return_value.ler.side_effect = ler
            with closing(sqlite3.connect(banco.BANCO)) as c, c:
                c.executescript("""
                    CREATE TABLE meta(chave,valor);
                    INSERT INTO meta VALUES('patch','teste');
                    CREATE TABLE campeoes(ch,wad,papel);
                    INSERT INTO campeoes VALUES('zed','zed','campeao'),('seraphine','seraphine','campeao'),
                        ('shyvanadragon','shyvana','forma_ou_invocacao');
                    CREATE TABLE skins(ch,skin,id,nome,chroma,pai,linha,etiquetas,tem_malha);
                    INSERT INTO skins VALUES('zed',0,238000,'Zed',0,NULL,'','',1),
                        ('zed',13,238013,'Galaxy Slayer Zed',0,NULL,'73','skinline:odyssey',1),
                        ('zed',24,238024,'Galaxy Slayer Zed (Ruby)',1,13,'73','skinline:odyssey',1),
                        ('zed',68,238068,'Quantum Galaxy Slayer Zed',0,NULL,'73','skinline:odyssey',1),
                        ('seraphine',2,147002,'Second form',0,NULL,'','',1),
                        ('shyvanadragon',0,NULL,NULL,0,NULL,'','',1);
                    CREATE TABLE medidas(conteudo,ch,skin,aditivo);
                    INSERT INTO medidas VALUES('a','zed',13,0),('b','zed',68,0),('c','seraphine',2,1);
                    CREATE TABLE cadeias(ch,cadeia,gomos,amp_ponta,conteudo,tipo,categoria,giro_ponta);
                    INSERT INTO cadeias VALUES('zed','Wing',6,30,'a','asa','corre',10),('zed','Wing',4,15,'b','asa','corre',8),
                        ('seraphine','Wing',15,20,'c','asa','corre',15);
                """)
            yield jogo,wad,pacote


def teste_busca_nome():
    with catalogo():
        for nome in ('Dizimador de Galáxia','dizimador DE galaXIAS!', 'Dizimadr de Galaxias',
                     'Galaxy Slayer Zed','Odisseia','odyssey','238013','ZED/13'):
            assert busca.buscar(nome)['candidatos'][0]['id']=='zed/13',nome
        r = busca.buscar('Dizimador de Galáxia',top=2)
        assert [x['id'] for x in r['candidatos']]==['zed/13','zed/68']
        assert 'plural' in r['candidatos'][0]['motivo'] and r['patch']=='teste'
        assert busca.resolver('zed/13','en_US')['nome']=='Galaxy Slayer Zed'
        assert busca.buscar('Zed')['candidatos'][0]['tipo']=='campeao'
        assert not busca.buscar('zzzxxxyz')['candidatos']


def teste_busca_variantes():
    with catalogo():
        c = busca.buscar('Zed Dizimador de Galáxias (Rubi)')['candidatos'][0]
        assert c['id']=='zed/24' and c['tipo']=='chroma' and c['pai']=='zed/13'
        assert busca.resolver(147002)['tipo']=='forma_alternativa'
        assert busca.buscar('Shyvana dragão')['candidatos'][0]['tipo']=='transformacao'
        try:
            busca.resolver('Zed')
        except ValueError:
            pass
        else:
            raise AssertionError('não resolver nomes ambíguos diretamente')


def teste_busca_dorsal():
    with catalogo():
        r = busca.buscar('apêndices dorsais articulados')
        assert r['cadeias']==2 and r['campeoes_elegiveis']==1
        assert len(r['candidatos'])==1 and r['candidatos'][0]['evidencia']['gomos']==6


def teste_busca_offline():
    with catalogo() as (jogo,wad,pacote):
        assert busca.resolver(238013)['nome']=='Zed Dizimador de Galáxias'
        busca.resolver(238013)
        assert pacote.call_count==1
        wad.write_bytes(b'mock atualizado')
        busca.resolver(238013)
        assert pacote.call_count==2
        (jogo/'content-metadata.json').write_text('{"version":"novo"}')
        r = busca.buscar('238013')
        assert r['candidatos'][0]['nome']=='Galaxy Slayer Zed' and r['fonte_nomes']['aviso']
        banco.BANCO.unlink()
        assert busca.buscar('zed')['estado']=='catálogo indisponível'


if __name__=='__main__':
    teste_busca_nome()
    teste_busca_variantes()
    teste_busca_dorsal()
    teste_busca_offline()
    print('4 testes de busca passaram')
