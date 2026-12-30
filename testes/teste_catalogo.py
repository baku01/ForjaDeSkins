"""Testes pequenos. A avaliação da base é uma operação separada."""
from unittest.mock import patch
from forja import catalogo as c


def teste_vocabulario_catalogo():
    assert c.termos('tentáculos nas costas') == {'tentaculo','costas'}
    assert c.termos('Follow Through') == {'follow_through'}
    assert 'chicote' not in c.facetas('Flash_Splash', 'vfx', {})
    assert 'cauda' not in c.facetas('JacketTail', 'esqueleto', {})
    assert 'tentaculo' in c.facetas('Tent_A_1','esqueleto',{})
    assert 'ondulacao' not in c.facetas('X','esqueleto',dict(onda=1,atraso_gomo_ms=-10))
    assert 'ondulacao' in c.facetas('X','esqueleto',dict(onda=1,atraso_gomo_ms=12))


def teste_composicao_catalogo():
    itens = [('a',1,'Whip_Left','malha',{},'cores'), ('b',2,'Tentacle01','esqueleto',
             dict(localizacao='costas',gomos=5,vertices=100),'SKL/SKN'),
             ('c',3,'TentacleGlow','vfx',{},'vfx_sistemas')]
    with patch.object(c,'_abrir'),patch.object(c,'_indice',return_value='patch'),patch.object(c,'_itens',return_value=itens),patch.object(c,'_skin',return_value={}):
        ids = lambda q,**kw: {r['id'] for r in c.buscar(q,**kw)['candidatos']}
        assert ids('tentáculos') == {'a/1','b/2','c/3'}
        assert ids('tentáculo',modo='exata',excluir='partículas') == {'b/2'}
        assert ids('tentaculos',localizacao='costas',implementacao='ossos') == {'b/2'}
        assert not ids('tentaculos',localizacao='costas',implementacao='vfx')
        assert ids('glow',modo='parcial') == {'c/3'}
        # Uma inspeção com pesos e localização não desempata consulta só pelo nome.
        itens.append(('a',4,'Tentacle01','esqueleto',dict(gomos=5,conteudo='teste'),'cadeias'))
        assert c.buscar('tentaculo',modo='exata',top=1)['candidatos'][0]['id']=='a/4'


def teste_cadeia_alternativa_em_skins_irmas():
    itens = [('a', i, 'Tentacle' + parte, 'esqueleto', {}, 'SKL/SKN') for i, parte in [(1,'A'), (2,'B')]]
    with patch.object(c,'_abrir'), patch.object(c,'_indice',return_value='patch'), patch.object(c,'_itens',return_value=itens), \
            patch.object(c,'_skin',return_value=dict(skl=1, skn=2, grafo=3)):
        def resultado():
            return [(x['id'], x['parte']) for x in c.buscar('tentaculos')['candidatos']]
        esperado = [('a/1','TentacleA'), ('a/2','TentacleB')]
        assert resultado() == esperado
        itens.append(('a',2,'TentacleA','esqueleto',{},'SKL/SKN'))
        assert resultado() == esperado


def teste_distancia_catalogo():
    a = dict(gomos=5,comp=.7)
    assert c.distancia(a,a,'estrutura')['distancia']==0
    assert c.distancia(a,{},'estrutura') is None
    assert c.distancia(a,a,'movimento') is None
    b = dict(gomos=6,comp=.7)
    assert c.distancia(a,b,'estrutura') == c.distancia(b,a,'estrutura')
    assert c.distancia(a,b,'estrutura')['distancia']>0
    a = dict(onda=.5,propria=.2,torcao=10,atraso_gomo_ms=30)
    b = dict(a,atraso_gomo_ms=float('nan'))
    d = c.distancia(a,b,'movimento')
    assert d['distancia']==.5 and d['cobertura']==.75 and d['erro_rms']==0
    assert 'atraso_gomo_ms' in d['ausentes'][1] and 'atraso_gomo_ms' not in d['ausentes'][0]
    assert c.distancia(b,a,'movimento')['distancia']==.5
    assert c.distancia(a,a,'movimento')['distancia']==0


def teste_selecao_catalogo():
    a = dict(ossos=['VFX_A'],metricas=dict(comp=3,amp_ponta=0))
    b = dict(ossos=['B'],metricas=dict(comp=.5,amp_ponta=8))
    assert c._selecionar([a,b]) == b


def teste_fases_pelo_tornozelo():
    import numpy as np
    from types import SimpleNamespace
    from forja.decisao import corrida
    w = np.tile(np.eye(4),(31,8,1,1))
    e = SimpleNamespace(inv=w[0].copy(),infl=list(range(8)),fk=lambda *args:w,
                        para_local=lambda mundo,base,mexidos:base)
    u = (np.arange(31)[:,None]+[0,15])%30
    w[:,1:3,0,3] = 0
    w[:,1:3,1,3] = np.minimum(u,30-u)*.05
    w[:,1:3,2,3] = (u>15)*.2
    fases = corrida._fases(dict(E=e,C=dict(pe_l=1,pe_r=2),alt=1),dict(W=w,fps=30),
                           dict(cadencia=2,pes_fecham=True))
    assert fases['origem']=='estimativa pelo tornozelo'
    assert [(a['pe'],a['frames'],a['duracao_ms']) for a in fases['apoios']]==[
        ('esquerdo',list(range(2,14)),400),('direito',list(range(17,29)),400)]


def teste_catalogo_estabilidade():
    itens = [('a',1,'Whip_Left','malha',{},'cores')]
    itens += [('b',i,'L_WhipA','esqueleto',dict(gomos=i),'SKL/SKN') for i in range(7,15)]
    with patch.object(c,'_abrir'),patch.object(c,'_indice'),patch.object(c,'_itens',return_value=itens),patch.object(c,'_skin',side_effect=lambda db,ch,slot:dict(skl=slot)):
        def ordem():
            return [x['id'] for x in c.buscar('tentaculos',top=100)['candidatos']]
        antes = ordem()
        itens.append(('a',1,'L_WhipA','esqueleto',dict(gomos=6),'SKL/SKN'))
        depois = ordem()
        assert depois.index('a/1')<=antes.index('a/1') and depois.count('a/1')==1


def teste_catalogo_escalas():
    if not c.BANCO.is_file():
        return 'sem banco'
    assert round(c._escala('movimento','idle1')[0]['persiste_ms'],2)==703.05
    assert round(c._escala('movimento','attack1')[0]['estica'],5)==.31411
    a = dict(onda=1,propria=.5,persiste_ms=0)
    d = c.distancia(a,dict(a,persiste_ms=151.98),'movimento','walk')
    assert d['recuo_corrida']==['persiste_ms'] and d['erro_rms']==.57735


def teste_catalogo_visibilidade():
    from forja.catalogo_partes import _visibilidade
    p = dict(metricas=dict(quadros=8),submalhas=['A'])
    _visibilidade([p],'run',lambda i:{'A'} if 2<=i<6 else set())
    assert p['visibilidade']==dict(fracao=.5,trocas=[2,6])


def _sem_cliente():
    import json
    from contextlib import closing
    from forja.base import BANCO
    from forja.projeto import pasta_do_jogo
    if not BANCO.is_file():
        return 'sem banco'
    try:
        meta = pasta_do_jogo()/'content-metadata.json'
    except SystemExit:
        return 'sem o cliente para abrir as peças reais'
    with closing(c._abrir()) as db:
        patch = db.execute("select valor from meta where chave='patch'").fetchone()[0]
    if not meta.is_file() or json.loads(meta.read_text()).get('version') != patch:
        return 'cliente ausente ou de outro patch'


def teste_versoes_das_medidas():
    from pathlib import Path
    from forja.base import procedencia as pr
    from forja.referencias import render

    def versoes():
        r = {k: pr._versao(m) for k, (_, m) in pr.RESUMOS.items()}
        return dict(r, catalogo=c._versao.__wrapped__(), render=render._versao())

    # Simula cada mudança sem tocar nas fontes nem contaminar o lru_cache.
    def ler(p):
        return p.name.encode() + (b'!' if p.name == alterado else b'')

    alterado = None
    with patch.object(Path, 'read_bytes', ler):
        inicial = versoes()
        for alterado in ('grafo.py','nomes.py','estudo.py','medidas.py','anatomia.py','esqueleto.py','formatos.py'):
            atual = versoes()
            assert {k for k in inicial if inicial[k] == atual[k]} == {'dicionario'}, alterado
        for etapa, (_, modulos) in pr.RESUMOS.items():
            for modulo in modulos.split():
                alterado = Path(modulo).name + '.py'
                assert pr._versao(modulos) != inicial[etapa], (etapa, modulo)


def teste_consulta_verificavel():
    from testes.piloto_catalogo import PEDIDOS
    itens = [
        ('a', 1, 'BackTentacle', 'malha', {}, 'cores.submeshes'),
        ('b', 2, 'L_WhipA', 'esqueleto', dict(ancora='Elbow', localizacao='bracos', gomos=6), 'SKL/SKN'),
        ('c', 3, 'L_WhipB', 'esqueleto', dict(ancora='Spine', localizacao='costas', gomos=4,
            visibilidade={'fracao': 0}), 'SKL/SKN'),
        ('d', 4, 'Tentacle1', 'esqueleto', dict(localizacao='costas', gomos=6, visibilidade={'fracao': 1},
            onda=.75, atraso_gomo_ms=32, amp_ponta=10), 'SKL/SKN'),
        ('d', 4, 'Tentacle2', 'esqueleto', dict(localizacao='quadril', gomos=3), 'SKL/SKN'),
        ('e', 5, 'OrganicTentacle', 'vfx', {}, 'vfx_sistemas')]
    with patch.object(c,'_abrir'), patch.object(c,'_indice',return_value='patch'), patch.object(c,'_skin',return_value={}), \
            patch.object(c,'_itens',side_effect=lambda db,a,e: [] if a=='spell9' else itens):
        for q,(texto,filtros) in PEDIDOS.items():
            x,y = c.buscar(q), c.buscar(texto, **filtros)
            assert all(x[k] == y[k] for k in ('filtros','estado','exclusoes','candidatos'))
        assert c.termos(next(iter(PEDIDOS))) == {'tentaculo','costas'}
        d = c.buscar(next(iter(PEDIDOS)), pecas=True)
        assert list(d['pecas_por_id']) == ['d/4']
        assert d['exclusoes']['oculta pelo grafo']==1
        assert c.buscar('tentáculos na habilidade E')['filtros']['acao']=='spell3'
        assert c.buscar('tentáculos na Spell4_Dash')['filtros']['acao']=='spell4_dash'
        assert c.buscar('tentáculos',acao='spell9')['estado']=='acao_sem_cobertura'
        assert c.buscar('asas')['estado']=='sem_correspondencia'
        assert c.buscar('asas helicoidais')['estado']=='expressao_desconhecida'
        assert c.buscar('apêndices com movimento orgânico')['candidatos'][0]['id']=='d/4'
        assert c.buscar('apêndices de aparência orgânica')['candidatos'][0]['id']=='e/5'
        assert c.buscar('tentáculos nos braços')['candidatos'][0]['motivos']['analogia']
        d = c.buscar('tentaculos',pecas=True,top=1)
        assert len(d['candidatos'])==1 and len(d['pecas_por_id']['d/4'])==2
        assert {x['ranking']['motivo'] for x in d['pecas_por_id']['d/4']} == {'outra peça da skin','no topo'}
        assert c.buscar('tentáculos sem VFX')['exclusoes']['exclusão: vfx']==1
        for acao in ('attack1','spell3_a'):
            r = c.buscar('tentáculos', acao=acao, excluir=acao)
            assert not r['candidatos'] and acao in r['filtros']['nao_resolvidos']
        assert not c._combina(dict(ossos=['BackTentacle'], submalhas=[], metricas={}, localizacao='bracos'), 'tentáculos nas costas')


def teste_repeticao_independe_da_ordem_de_leitura():
    linhas = [('x', 0, 'Tentacle1', 'esqueleto', dict(gomos=n), 'SKL/SKN') for n in (2, 6)]
    for itens in (linhas, linhas[::-1]):
        with patch.object(c,'_abrir'), patch.object(c,'_indice',return_value='patch'), \
                patch.object(c,'_skin',return_value={}), patch.object(c,'_itens',return_value=itens):
            r = c.buscar('tentáculos', pecas=True)
        assert r['examinadas'] == 2 and r['exclusoes'] == {'repetição': 1}
        assert r['candidatos'][0]['evidencia']['gomos'] == 6


def teste_observacao_exige_a_mesma_sequencia():
    patch = '16.24.8469498+branch.releases-16-24.content.release'
    import json
    from pathlib import Path
    notas = json.loads(Path(c.__file__).with_name('catalogo_observacoes.json').read_text())[patch]
    for assinatura, registro in notas.items():
        for anm, obs in registro['sequencias'].items():
            p = dict(assinatura=assinatura, anm=anm, folha=obs['folha'])
            assert c._observacao(p, patch, obs['id'])['quadros'] == obs['quadros']
            assert not c._observacao(p, patch, 'outro')
            assert not c._observacao(p | dict(anm='outro'), patch, obs['id'])
            assert not c._observacao(p | dict(folha='outra'), patch, obs['id'])


def teste_catalogo_grafo_prevalece_no_mesmo_anm():
    import sqlite3, json
    from contextlib import closing
    with closing(sqlite3.connect(':memory:')) as db:
        db.row_factory = sqlite3.Row
        db.executescript("""attach ':memory:' as idx;
            create table idx.detalhe (id, acao, chave, dados);
            create table idx.elos (ch,skin,cadeia,categoria,linha);
            create table cores_formas(ch,skin,forma,origem);
            create table cores(ch,skin,submeshes,mat_emissivo);
            create table vfx_sistemas(ch,skin,sistema,distorce,erosao,emissores,malhas,slot);
            insert into idx.elos values ('x',0,'Tentacle1','corre',1);
            create table medidas(conteudo,anm);
            insert into medidas values ('abc','001');
            create table cadeias(conteudo,segue_corr,""" + ','.join(c.CAMPOS) + """);
            insert into cadeias(conteudo) values ('abc');""")
        p = dict(ossos=['Tentacle1'],metricas={},localizacao='tronco',ancora='Spine',
                 hierarquia='serial',assinatura='a',submalhas=['A'],visibilidade={'fracao':0},anm='001')
        db.execute('insert into idx.detalhe values(?,?,?,?)',('x/0','run',c._versao(),json.dumps([p])))
        assert not list(c._itens(db,'run_rare'))
        assert [x[4]['visibilidade']['fracao'] for x in c._itens(db,'run')] == [0,0]
        assert [x[4]['visibilidade']['fracao'] for x in c._itens(db) if x[2]=='Tentacle1'] == [0,0]
        db.execute("update medidas set anm='002'")
        assert 'visibilidade' not in list(c._itens(db,'run'))[-1][4]


def teste_wad_catalogo_resolve_auxiliar_sem_virar_campeao():
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from forja import estudo
    with TemporaryDirectory() as t:
        pasta = Path(t) / 'DATA/FINAL/Champions'
        pasta.mkdir(parents=True)
        for n in ('Ahri.wad.client', 'Ahri.pt_BR.wad.client', 'TFTChampion.wad.client'):
            (pasta / n).write_bytes(b'')
        with patch.object(estudo, 'pasta_do_jogo', return_value=Path(t)):
            assert estudo.wad_catalogo('ahri') == pasta / 'Ahri.wad.client'
            assert estudo.wad_catalogo('tftchampion') == pasta / 'TFTChampion.wad.client'
            assert estudo.campeoes() == {'ahri': pasta / 'Ahri.wad.client'}


def teste_piloto_indice_recusa_par_repetido_ou_ausente():
    import importlib, json, sqlite3
    piloto = importlib.import_module('testes.piloto_catalogo')
    pares = [('a/0', ''), ('a/0', 'run'), ('b/1', ''), ('b/1', 'run')]
    def preparar(linhas):
        db = sqlite3.connect(':memory:')                     # preparar() fecha a conexão
        db.execute("attach ':memory:' as idx")
        db.execute('create table idx.detalhe (id, acao, chave, dados)')
        db.executemany('insert into idx.detalhe values(?,?,?,?)',
                       [(ref, acao, f'v{i}', json.dumps([{}])) for i, (ref, acao) in enumerate(linhas)])
        with patch.object(piloto, 'IDS', ['a/0', 'b/1']), patch.object(piloto, 'ACOES', ['', 'run']), \
                patch.object(c, '_abrir', return_value=db), patch.object(c, '_indice', return_value='patch'), \
                patch.object(c, '_versao', return_value='v'), patch.object(c, 'detalhar'), \
                patch.object(c, '_skin', return_value=dict(skl=1, skn=2)):
            return piloto.preparar()
    r = preparar(pares)
    assert [(x['id'], x['acao']) for x in r['linhas']] == pares and r['falhas'] == {}
    for caso, linhas in (('repetido', pares + pares[-1:]), ('ausente', pares[:-1]), ('troca', pares[:-1] + pares[:1])):
        try:
            preparar(linhas)
        except ValueError as e:
            assert 'cache incompleta' in str(e), (caso, e)
        else:
            raise AssertionError('aceitou par ' + caso)
