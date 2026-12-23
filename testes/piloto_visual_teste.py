"""Prova mecânica. Não roda um modelo e não avalia a aparência de uma skin."""
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from .piloto_visual import FERRAMENTAS, preparar, executar, cegar, apurar

CONFIG = dict(modelo='simulador',configuracao={'temperatura':0}, ambiente='fixture',
              camera='fixa', limites=dict(segundos=10,tokens=300,custo=1,tentativas=2))


def png(cor):
    f = BytesIO()
    Image.new('RGB',(8,8),cor).save(f,format='PNG')
    return f.getvalue()


def simular():
    with TemporaryDirectory() as t:
        raiz = Path(t)/'piloto'
        m = preparar(raiz,{'skin.toml':b'sintetico=true'}, CONFIG, semente=1103)
        a = m['sessoes']
        assert len(a)==20 and FERRAMENTAS['C']==FERRAMENTAS['D']
        def adaptador(arquivos, chamar):
            s = json.loads(arquivos['sessao.json'])
            assert arquivos['projeto/skin.toml']==b'sintetico=true'
            assert not {'privado.json','chave.json','.decisoes','historico'} & arquivos.keys()
            permitido = s['ferramentas']
            assert ('AGENTS.md' in arquivos)==('CLAUDE.md' in arquivos)
            if 'AGENTS.md' in arquivos:
                assert b'Volta de trabalho' in arquivos['AGENTS.md']
            usou = 'render' in permitido
            if usou:
                chamar('buscar',nome='sintético')
                chamar('abrir',id=chamar('render')['id'])
            if 'consultar' in permitido:
                chamar('consultar',lado='esquerdo')
            else:
                try:
                    chamar('consultar')
                except ValueError:
                    pass
                else:
                    raise AssertionError('vazamento de ferramenta')
            imagem = chamar('ver_projeto')
            chamar('abrir',id=imagem['id'])
            return dict(resultado=imagem['id'],tokens=13,custo=0,regressoes=0,tentativas=1,
                        influenciou=usou,decisao='simulação')
        ferramentas = dict(buscar=lambda p,nome:[],render=lambda p:png('black'),
                           consultar=lambda p,lado:0,ver_projeto=lambda p:png('white'),
                           abrir=lambda dados: Image.open(BytesIO(dados)).load() is not None)
        for sid in m['ordem']:
            r = executar(raiz,sid,adaptador,ferramentas,simulado=True)
            assert r['consulta']==(a[sid]['grupo'] in 'CD')
            assert r['referencia_vista']==(a[sid]['grupo']!='A')
        cedula = cegar(raiz)
        assert len(cedula)==30 and all(set(c)=={'par','pedido','escolha'} for c in cedula)
        for i,c in enumerate(cedula):
            c['escolha'] = ('empate','rejeicao','1','2')[i%4]
        voto = dict(origem='simulado',avaliador='fixture',cedula=cedula)
        resumo = apurar(raiz,[voto])
        assert not resumo['votos']['humano']
        assert sum(sum(c.values()) for c in resumo['votos']['simulado'].values())==30
        assert all(c['simuladas']==5 for c in resumo['custos'].values())
        with unittest.TestCase().assertRaises(ValueError):
            apurar(raiz,[voto,voto])
        return resumo


class Piloto(unittest.TestCase):
    def test_piloto(self):
        simular()

    def test_historia_bloqueada(self):
        with TemporaryDirectory() as t, self.assertRaises(ValueError):
            preparar(Path(t)/'a',{'.decisoes/x':b'proibido'},CONFIG)

    def test_entrada_alterada(self):
        with TemporaryDirectory() as t:
            base = Path(t)/'a'
            m = preparar(base,{'skin.toml':b'sintetico=true'},CONFIG)
            sid = m['ordem'][0]
            (base/'sessoes'/sid/'outro.txt').write_text('outra sessão')
            with self.assertRaises(ValueError):
                executar(base,sid,None,{},simulado=True)


if __name__=='__main__':
    print(json.dumps(simular(),ensure_ascii=False))
