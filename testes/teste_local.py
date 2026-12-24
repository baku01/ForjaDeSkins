"""Aceite local. Execute python -m testes.teste_local para imprimir o resumo mínimo."""
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np

from forja import catalogo_comparacao, formatos as fm
from forja.base import banco
from forja.decisao import consultar, local, sinais, memoria
from forja.esqueleto import Esqueleto, quat, rot
from forja.projeto import Projeto
from testes.teste_recursos import minima, ausente
from testes.teste_controle_local import criar


@contextmanager
def catalogada():
    """`minima` mais a tabela `anms`, sem a qual a consulta recusa o catálogo inteiro por incompleto."""
    with minima() as chave:
        with closing(banco.abrir()) as db, db:
            db.execute('create table if not exists anms(anm,ch,conteudo)')
            db.execute("insert into anms values('a','minimo',?)",(chave,))
        yield chave


def registrar(p):
    """A arraia é objeto original: entra no catálogo sintético em uso pelo registro de produção, que assina as dependências."""
    catalogo_comparacao.registrar_construcao(p,'arraia de ensaio, objeto original sem par na base')


def provado(r, *ids):
    c = r['catalogo']
    assert c['estado']=='ok' and c['assinatura'] and {'local:arraia',*ids} <= {x['id'] for x in c['registros']}, c


def teste_lateralidade():
    medias = []
    for esq,dir in [(10,10),(0,20),(20,0)]:
        y = np.zeros((31,28))
        onda = np.sin(np.linspace(0,2*np.pi,31))
        onda /= np.diff(np.percentile(onda,[2,98]))[0]*57.3
        y[:,12],y[:,16] = esq*onda,dir*onda
        s = sinais.resumo(y,30,True)
        medias.append(s['bracos_amp'])
        for lado,amp in [('esquerdo',esq),('direito',dir)]:
            r = local.medir(y,30,lado,'clipe',(0,1))
            assert (r['amplitude']==0)==(amp==0)
            assert (r['janelas'][0]['pico_frame'] is None)==(amp==0)
    assert np.allclose(medias,10)


def teste_pausa_e_volta():
    for f in [30,60]:
        t = np.arange(f+1)/f
        y = np.zeros((len(t),28))
        y[:,26] = np.cos(2*np.pi*t)
        valores = []
        for centro in [.5,.1]:
            y[:,12] = np.maximum(t-centro-.1,0)+np.minimum(t-centro+.1,0)
            y[:,12] /= np.ptp(y[:,12])
            assert np.isclose(np.ptp(y[:,12]),1)
            r = local.medir(y,f,janela=(.35,.65))
            valores.append(r['amplitude'])
            a,b = r['janelas'][0]['ms'][::len(r['janelas'][0]['ms'])-1]
            assert abs((a+b)/2-500)<1000/f
        assert valores[0]==0 and valores[1]>0
        y[:,26] *= -1
        y[:,12] = np.sin(2*np.pi*t)
        w = local.medir(y,f,janela=(.35,.65))['janelas'][0]
        assert 0 in w['frames'] and f-1 in w['frames']
        y[:,26] = 0
        assert local.medir(y,f,janela=(.35,.65))['estado']=='sem contato confiável'
        y[:,12:16] = np.nan
        assert local.medir(y,f,janela=(.35,.65))['amplitude'] is None


def teste_minima_local():
    with TemporaryDirectory() as tmp, catalogada() as ident:
        p = criar(Path(tmp)/'teste')
        registrar(p)
        def ler(**kw):
            return consultar(p,pedido='braço esquerdo rígido no meio do apoio do pé direito na corrida.',**kw)
        with patch.object(sinais,'da_categoria',side_effect=AssertionError):
            r = ler(curva=ident)
        provado(r)
        assert r['escopo']['fase']=='apoio_direito'
        assert r['curva']['janelas'][0]['curva'] and r['amostra']['faixa'] is None
        assert r['amostra']['campeoes']==1 and not (p/'trabalho').exists()
        assert ler(lado='direito',fase='clipe')['escopo']['lado']=='direito'
        assert ler(clipe='RunFast')['estado']=='clipe indisponível'
        assert consultar(p,acao='idle',regiao='bracos',lado='esquerdo')['estado'].endswith('ambígua')
        with ausente():
            offline = ler(quadros='24:36')
            assert offline['atual']['amplitude']==0 and not offline['exemplos']
            assert offline['catalogo']['estado']=='inconclusivo' and not offline['diferencas']     # sem a base, só a medida local
        return r


def teste_duplicata_local():
    with TemporaryDirectory() as tmp, catalogada() as ident:
        p = criar(Path(tmp)/'teste')
        registrar(p)
        original = local.ref.quadro
        from functools import lru_cache
        @lru_cache(None)
        def duplicar(cat):
            L,M = original(cat)
            return L+[L[0]|dict(ch='outro')],{k:np.repeat(v,2) for k,v in M.items()}
        with patch.object(local.ref,'quadro',duplicar):
            r = consultar(p,acao='run',lado='esquerdo',regiao='bracos')
            provado(r)
            assert r['amostra']['duplicadas']==1 and r['amostra']['campeoes']==1


def teste_sem_registro_ou_registro_vencido_nao_compara():
    with TemporaryDirectory() as tmp, catalogada():
        p = criar(Path(tmp)/'teste')
        kw = dict(acao='run',lado='esquerdo',regiao='bracos')

        def nada_comparado(motivo):
            with patch.object(local,'_comparar',side_effect=AssertionError('comparou sem catálogo')):
                r = consultar(p,**kw)
            assert r['estado']!='ok' and r['catalogo']['estado']=='inconclusivo' and not r['catalogo']['assinatura'], r['catalogo']
            assert motivo in r['catalogo']['motivo'], r['catalogo']['motivo']
            assert r['atual']['estado']=='ok' and r['atual']['amplitude'] is not None       # a medida individual fica
            assert 'amostra' not in r and not (r['exemplos'] or r['diferencas'] or r['favoravel'] or r['contraria']), r

        nada_comparado('registrar_construcao')
        registrar(p)
        provado(consultar(p,**kw))                                                     # controle: o mesmo projeto, registrado
        cfg = p/'decisao.json'
        cfg.write_text(cfg.read_text()+' ')                                            # um byte a mais: a assinatura venceu
        nada_comparado('outra versão')


def teste_recortes():
    with TemporaryDirectory() as tmp,ausente():
        p = criar(Path(tmp)/'teste')
        c = consultar(p,dominio='cor',material='*',mascara='rosto.png')
        assert c['atual']==c['original'] and 0<c['atual']['area_pct']<100
        assert consultar(p,dominio='virada',angulo=0)['estado']=='recorte indisponível'
        assert consultar(p,dominio='virada',angulo=-90)['estado']=='banco ausente'
        assert not (p/'trabalho').exists()


def teste_aditivo_e_aprovacao():
    from unittest.mock import MagicMock
    with TemporaryDirectory() as tmp,ausente():
        p = criar(Path(tmp)/'teste')
        (p/'estado.json').write_text('{"vereditos":[{"id":"a","juizo":"aprovado"}]}')
        kw = dict(clipe='Run',lado='esquerdo',regiao='bracos')
        r = consultar(p,**kw)
        assert r['aprovado']['estado']=='artefato indisponível'
        arq = p/'skin.toml'
        arq.write_text(arq.read_text().replace('skl=', 'bin="skin0.bin"\nskl='))
        F = MagicMock()
        F.G.C = {'Run':{}}
        F.clipe.return_value = {'nome':'Run','soma':True}
        with patch.object(local.relatorio,'Fonte',return_value=F):
            r = consultar(p,**kw)
        assert 'aditivo' in r['motivo'] and 'atual' not in r


def teste_catalogo_vem_antes_de_comparar_e_inconclusivo_nao_julga():
    """Com catálogo inconclusivo as medidas locais ficam, mas nada de delta nem de julgamento."""
    with TemporaryDirectory() as tmp, minima():
        p = criar(Path(tmp)/'teste')
        P = Projeto(p)
        E = Esqueleto(P.orig('corpo.skl'))
        T,R,S,fps,_ = fm.ler_anm(P.orig('anim/run.anm'),E.sk)
        fm.gravar_anm(P.saida('anim/run.anm'),T,R,S,E.sk,fps)                    # entregue: o braço como estava, parado
        R[:,E.id('ombro_l')] = quat(rot((1,0,0), 28*np.sin(np.linspace(0,2*np.pi,len(R)))))
        fm.gravar_anm(P.orig('anim/run.anm'),T,R,S,E.sk,fps)                     # no original ele balança: agora a excursão é menor
        saidas, ordens, comparar = {}, {}, local._comparar
        for estado in ('ok','inconclusivo'):
            eventos = ordens[estado] = []

            def catalogo(*a,**k):
                eventos.append('catalogo')
                return dict(estado=estado,motivo='' if estado=='ok' else 'ensaio: sem registro',registros=[],assinatura='x' if estado=='ok' else None)

            def comparando(*a,**k):
                eventos.append('comparar')
                return comparar(*a,**k)

            with patch.object(catalogo_comparacao,'consultar',catalogo), patch.object(local,'_comparar',comparando):
                saidas[estado] = local.consultar(p,clipe='Run',lado='esquerdo',regiao='bracos')
    bom, ruim = saidas['ok'], saidas['inconclusivo']
    assert bom['atual']['amplitude'] < bom['original']['amplitude'] and bom['diferencas'] and bom['favoravel'], bom     # controle
    falhas = [f'{k}: catálogo consultado na ordem {v}' for k,v in ordens.items() if not v or v[0]!='catalogo']
    falhas += [f'inconclusivo publica {k}: {ruim.get(k)}' for k in ('diferencas','favoravel','contraria') if ruim.get(k)]
    if ruim['estado']=='ok':
        falhas.append('inconclusivo sai como ok')
    assert not falhas, falhas


if __name__=='__main__':
    teste_lateralidade()
    teste_pausa_e_volta()
    teste_duplicata_local()
    teste_sem_registro_ou_registro_vencido_nao_compara()
    teste_recortes()
    teste_aditivo_e_aprovacao()
    teste_catalogo_vem_antes_de_comparar_e_inconclusivo_nao_julga()
    print(memoria.serializar(teste_minima_local()))
