"""Acervo integral e ranking do catálogo, com base sintética em pasta temporária. Rode python -B -m testes.teste_inventario_integral.

Banco e índice `idx` são temporários (`catalogo.BANCO` e `catalogo.RAIZ` trocados): nada abre o índice partilhado nem o cliente.
Os adaptadores de domínio são falsos, com o contrato VERSAO/preparar/indexar/consultar. O que se prova é o lote, a consulta e o ranking
do núcleo, não as medidas dos adaptadores reais.
"""
import argparse
import contextlib
import io
import json
import os
import sqlite3
import sys
import tempfile
import time
import types
from pathlib import Path
from unittest.mock import patch

import numpy as np

from forja import acervo_forma, acervo_movimento as am, acervo_vfx, catalogo as c, catalogo_integral as ci, estudo, formatos as fm, projeto
from forja.catalogo_investigacao import _tempo

# ------------------------------------------------------------------ base sintética
TABELAS = dict(
    meta='chave,valor', campeoes='ch,wad,papel,jogavel,morfologia,apendices,ossos,locomocao',
    skins='ch,skin integer,id,nome,raridade,chroma,pai,grafo,skl,skn,tem_malha,modificadores',
    cadeias='conteudo,ch,cadeia,categoria,segue_corr,base_giro,leva_raiz,leva_raiz_ms,leva_meio_ms,leva_ponta_ms,' + ','.join(c.CAMPOS),
    medidas='conteudo,ch,skin,skl,anm,aditivo,n,fps,s,ciclo,golpe_ms', corpos='skl,ch,skin,braco,perna,tronco,pescoco', clipes='grafo,clipe,tipo,categoria,variacao,anm,trilha,mascara,fase,motor,filhos,pares,eventos',
    anms='anm,wad,ch,pasta,arquivo,conteudo,legivel', grafos='grafo,ch,n,clipes,anms,definicoes,passagens,hash', misturas='grafo,de,para,ms,passagem',
    mascaras='grafo,mascara,ossos,ativos,parciais', trilhas='grafo,trilha,prioridade,modo,peso', fases='grafo,fase',
    cores='ch,skin,submeshes,mat_emissivo,mat_fresnel,mat_matcap,mat_animado', cores_formas='ch,skin,forma,origem', vfx_skins='ch,skin',
    vfx_sistemas='ch,skin,sistema,papel,slot,hash,disparo,emissores,distorce,erosao,malhas,desenham,dura_s,visivel_s',
    vfx_eventos='ch,skin,sistema,clipe,categoria,quadro,ate,osso,laco,papel,fps,delta_ms', vfx_emissores='ch,skin,sistema,nome,textura,tex_cor,tex_mult,malha')
SLOTS = (('a', 0, 'malha_a'), ('a', 1, 'malha_a'), ('b', 0, 'malha_b'), ('c', 0, 'malha_c'))


def banco(raiz):
    """Três personagens, quatro slots. a/0 e a/1 partilham malha e esqueleto; c é invocação."""
    f = Path(raiz) / 'lol.sqlite'
    with contextlib.closing(sqlite3.connect(f)) as db, db:
        for t, colunas in TABELAS.items():
            db.execute(f'create table {t}({colunas})')
        db.execute("insert into meta values('patch','ensaio')")
        for ch in 'abc':
            db.execute('insert into campeoes(ch,wad,papel) values(?,?,?)', (ch, ch, 'forma_ou_invocacao' if ch == 'c' else 'campeao'))
        for ch, n, malha in SLOTS:
            db.execute('insert into skins(ch,skin,nome,chroma,skl,skn,tem_malha) values(?,?,?,0,?,?,1)', (ch, n, f'{ch} {n}', 'esq_' + malha, malha))
    return f


@contextlib.contextmanager
def mundo():
    """-> pasta temporária com o banco e o índice anexado dentro dela."""
    with tempfile.TemporaryDirectory() as t:
        raiz = Path(t).resolve()
        indice = c._indice

        def so_temporario(db):
            r = indice(db)
            arq = next(x[2] for x in db.execute('pragma database_list') if x[1] == 'idx')
            assert Path(arq).resolve().is_relative_to(raiz), arq
            return r

        with patch.object(c, 'BANCO', banco(raiz)), patch.object(c, 'RAIZ', raiz), patch.object(c, '_indice', so_temporario):
            yield raiz


def linhas(raiz, sql):
    arq, = (raiz / '.cache/referencias/catalogo').glob('*.sqlite')
    with contextlib.closing(sqlite3.connect(arq)) as db:
        return [tuple(x) for x in db.execute(sql)]


def peca(osso, **metricas):
    return dict(ossos=[osso], submalhas=['corpo'], metricas=metricas, localizacao='costas', ancora='Spine', hierarquia='serial', assinatura='s_' + osso)


def repouso(ref, *pecas):
    """Grava o repouso de um slot no índice temporário, na versão atual das medidas."""
    with ci._sessao() as (db, *_):
        with db:
            db.execute("insert or replace into idx.detalhe values(?,'',?,?)", (ref, c._versao() + ref, json.dumps(list(pecas))))


# ------------------------------------------------------------------ adaptadores falsos
class Adaptador(types.ModuleType):
    def __init__(self, nome):
        super().__init__(nome)
        self.VERSAO, self.falhar, self.interromper, self.chamadas, self.consultas = '1', set(), set(), [], []

    def preparar(self, db):
        db.execute('create table if not exists idx.ensaio(dominio,ch,skin,versao)')
        if self.__name__.endswith('vfx'):
            acervo_vfx.preparar(db)

    def indexar(self, db, slot):
        ref = f"{slot['ch']}/{slot['skin']}"
        self.chamadas.append(ref)
        db.execute('insert into idx.ensaio values(?,?,?,?)', (self.__name__, slot['ch'], slot['skin'], self.VERSAO))
        if ref in self.interromper:
            raise KeyboardInterrupt
        if ref in self.falhar:
            raise ValueError('medida impossível em ' + ref)
        return dict(estado='medido', pecas=1)

    def consultar(self, db, slot, **opcoes):
        self.consultas.append(opcoes)
        return dict(estado='indexado', recebeu=opcoes)


@contextlib.contextmanager
def lote():
    A = {d: Adaptador('forja.ensaio_' + d) for d in ci.ADAPTADORES}
    with mundo() as raiz:
        for ch in 'abc':                                    # WAD e fonte do adaptador falsos: são o que assina cada ponto do lote
            (raiz / f'{ch}.wad').write_bytes(ch.encode())
        for d, a in A.items():
            a.__file__ = str(raiz / f'{d}.py')
            Path(a.__file__).write_text('1')
        with patch.dict(sys.modules, {a.__name__: a for a in A.values()}), patch.dict(ci.ADAPTADORES, {d: 'ensaio_' + d for d in A}), \
                patch.object(estudo, 'wad_catalogo', lambda w: raiz / f'{w}.wad'), \
                patch.object(projeto, 'exigir_cliente', lambda patch_: None), patch.object(projeto, 'partida_em_curso', lambda: (False, 'ensaio')):
            yield raiz, A


TODOS = [f'{ch}/{n}' for ch, n, _ in SLOTS]


def rodar(**k):
    return ci.indexar(**dict(ids=TODOS, dominios='forma', piso_gb=0) | k)


def marcas(raiz):
    return {f'{ch}/{n}': s for ch, n, s in linhas(raiz, "select ch,skin,situacao from acervo_estado where dominio='forma'")}


def escritos(raiz):
    return sorted(f'{ch}/{n}' for ch, n in linhas(raiz, 'select ch,skin from ensaio'))


# ------------------------------------------------------------------ lote
def teste_falha_desfaz_so_o_slot_e_a_retomada_pula_o_feito():
    with lote() as (raiz, A):
        forma = A['forma']
        forma.falhar = {'a/1'}
        r = rodar()
        assert r['feitos'] == dict(forma=3) and r['total_de_falhas'] == 1 and list(r['falhas']) == ['a/1:forma'] and r['parada'] is None, r
        assert escritos(raiz) == ['a/0', 'b/0', 'c/0'] and marcas(raiz)['a/1'] == 'falha'          # o que a falha gravou voltou
        assert not A['movimento'].chamadas and not A['vfx'].chamadas and r['versoes'] == dict(forma='1'), r
        forma.chamadas.clear()
        r = rodar()
        assert not forma.chamadas and r['prontos_antes'] == 3 and r['falhas_puladas'] == 1 and r['pendentes_antes'] == 0, r
        forma.falhar = set()
        r = rodar(ids=(), repetir_falhas=True)
        assert forma.chamadas == ['a/1'] and r['feitos'] == dict(forma=1) and marcas(raiz)['a/1'] == 'feito', r


def teste_interrupcao_volta_o_bloco_e_a_retomada_termina():
    with lote() as (raiz, A):
        forma = A['forma']
        forma.interromper = {'c/0'}
        r = rodar(bloco=2)
        assert r['parada'] == 'interrompido' and r['processados'] == 2 and r['restam'] == 2 and r['feitos'] == dict(forma=2), r
        assert escritos(raiz) == sorted(marcas(raiz)) == ['a/0', 'a/1']                             # b/0 já gravado no bloco voltou
        forma.interromper = set()
        forma.chamadas.clear()
        r = rodar(bloco=2)
        assert forma.chamadas == ['b/0', 'c/0'] and r['prontos_antes'] == 2 and r['restam'] == 0 and escritos(raiz) == sorted(TODOS), r


def teste_versao_nova_invalida_so_o_dominio_e_limites_param():
    with lote() as (raiz, A):
        forma = A['forma']
        r = rodar(limite=1)
        assert r['processados'] == 1 and r['restam'] == 3 and r['pendentes_antes'] == 4 and forma.chamadas == ['a/0'], r
        rodar(dominios='forma,vfx')
        for a in A.values():
            a.chamadas.clear()
        forma.VERSAO = '2'
        r = rodar(dominios='forma,vfx')
        assert forma.chamadas == TODOS and not A['vfx'].chamadas and r['prontos_antes'] == 4, r
        assert {v.partition('|')[0] for v, in linhas(raiz, "select versao from acervo_estado where dominio='forma'")} == {'2'}        # VERSAO|assinatura das fontes
        forma.VERSAO = '3'
        with patch.object(ci, 'SEGUIDAS', 2):
            forma.falhar = set(TODOS)
            r = rodar()
        assert 'forma' in r['suspensos'] and r['total_de_falhas'] == 2, r
        forma.VERSAO, forma.falhar = '4', set()
        forma.chamadas.clear()
        r = rodar(piso_gb=1e9)
        assert 'disco' in r['parada'] and not forma.chamadas and r['processados'] == 0, r
        for errado in (dict(limite=0), dict(bloco=0), dict(todos=True), dict(dominios='cor'), dict(ids=['z/0']), dict(ids=['a/9'])):
            try:
                rodar(**errado)
            except ValueError:
                pass
            else:
                raise AssertionError(f'aceitou {errado}')


def teste_wad_fonte_e_partida_invalidam_ou_param():
    with lote() as (raiz, A):
        forma = A['forma']
        rodar()
        forma.chamadas.clear()
        assert rodar()['prontos_antes'] == 4 and not forma.chamadas
        (raiz / 'a.wad').write_bytes(b'WAD trocado')                                   # só os slots daquele WAD
        os.utime(raiz / 'a.wad', (time.time() + 10,) * 2)
        r = rodar()
        assert forma.chamadas == ['a/0', 'a/1'] and r['prontos_antes'] == 2, (forma.chamadas, r)
        forma.VERSAO = '2'
        forma.chamadas.clear()
        for estado, trecho in ((True, 'partida aberta'), (None, 'não deu para saber')):
            with patch.object(projeto, 'partida_em_curso', lambda: (estado, 'prova')):
                r = rodar()
            assert trecho in r['parada'] and r['processados'] == 0 and not forma.chamadas, r


def teste_fonte_trocada_sem_data_nova_invalida():
    """Conteúdo é o que vale: WAD reposto com a data antiga, ou código que mede editado sem mudar a VERSAO."""
    with lote() as (raiz, A):
        forma, falhas = A['forma'], []
        rodar()
        antes = (raiz / 'a.wad').stat()
        (raiz / 'a.wad').write_bytes(b'outro conteudo, data antiga')
        os.utime(raiz / 'a.wad', ns=(antes.st_atime_ns, antes.st_mtime_ns))
        forma.chamadas.clear()
        rodar()
        falhas += [] if forma.chamadas == ['a/0', 'a/1'] else [f'WAD trocado com a data antiga refez {forma.chamadas}']
        Path(forma.__file__).write_text('código que mede mudou')
        forma.chamadas.clear()
        rodar()
        falhas += [] if forma.chamadas == TODOS else [f'código que mede editado refez {forma.chamadas}']
        assert not falhas, falhas


# ------------------------------------------------------------------ consulta, comparação e comandos
def teste_consulta_seletiva_limite_e_peca_ausente():
    with lote() as (raiz, A):
        repouso('a/0', peca('Tail1', comp=1.), peca('Wing1', comp=2.))
        repouso('b/0', peca('Tail1', comp=1.))
        rodar(ids=['a/0'])
        r = ci.ficha('a/0', dominios='forma', limite=1)
        assert set(r['dominios']) == {'forma'} and not A['movimento'].consultas and not A['vfx'].consultas
        assert r['pecas']['total'] == 2 and r['pecas']['mostrados'] == 1 and len(r['pecas']['itens']) == 1, r['pecas']
        assert r['dominios']['forma']['indice']['atual'] and r['dominios']['forma']['consulta']['estado'] == 'indexado'
        r = ci.ficha('a/0', dominios='forma', componente='tentaculo', lado='esquerdo')
        assert r['pecas']['total'] == 0 and A['forma'].consultas[-1] == dict(componente='tentaculo', lado='esquerdo'), r['pecas']
        sem = ci.ficha('c/0', dominios='forma')                                                     # nunca indexado
        assert 'pecas' not in sem and any('não indexadas' in x for x in sem['incertezas']) and sem['dominios']['forma']['indice'] == 'falta'
        r = ci.comparar('a/0', 'b/0', dominios='forma')
        assert r['pecas'] == dict(iguais=['Tail1'], so_no_primeiro=['Wing1'], so_no_segundo=[], metodo='assinatura da peça no repouso'), r['pecas']
        assert not r['arquivos']['skn']['iguais'] and ci.comparar('a/0', 'a/1', dominios='forma')['arquivos']['skn']['iguais']
        with patch.dict(ci.ADAPTADORES, vfx='nao_existe'):
            r = ci.ficha('a/0', dominios='vfx,forma')
        assert r['dominios']['vfx']['consulta']['estado'] == 'indisponível' and r['dominios']['forma']['consulta']['estado'] == 'indexado'
        for chamada in (lambda: ci.impacto('a/0', componente='tentaculo'), lambda: ci.ficha('z/0', dominios='forma'),
                        lambda: ci.ficha('a/0', dominios='forma', clipe='run')):
            try:
                chamada()
            except ValueError:
                pass
            else:
                raise AssertionError('aceitou peça, slot ou clipe ausente')


def teste_comandos_do_acervo():
    ap, funcao = argparse.ArgumentParser(), []

    def cmd(nome, f, ajuda, *args, projeto=True):
        assert nome == 'acervo' and projeto is False
        funcao.append(f)
        for n, k in args:
            ap.add_argument(n, **k)

    ci.registrar(cmd)

    def cli(*args):
        saida, codigo = io.StringIO(), 0
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(io.StringIO()):
            try:
                funcao[0](ap.parse_args(args))
            except SystemExit as e:
                codigo = e.code
        return codigo, saida.getvalue()

    with lote() as (raiz, A):
        codigo, tela = cli('indexar', 'a/0', 'b/0', '--dominios', 'forma', '--piso-gb', '0', '--json')
        assert codigo == 0 and json.loads(tela)['feitos'] == dict(forma=2) and tela.count('\n') == 1, (codigo, tela)
        codigo, tela = cli('ficha', 'a/0', '--dominios', 'forma', '--limite', '3')
        assert codigo == 0 and set(json.loads(tela)['dominios']) == {'forma'}, tela
        codigo, tela = cli('comparar', 'a/0', 'b/0', '--dominios', 'forma')
        assert codigo == 0 and json.loads(tela)['ids'] == ['a/0', 'b/0'], tela
        A['forma'].falhar = {'c/0'}
        codigo, tela = cli('indexar', 'c/0', '--dominios', 'forma', '--piso-gb', '0')
        assert codigo == 1 and json.loads(tela)['total_de_falhas'] == 1, (codigo, tela)
        for ruim, trecho in ((('comparar', 'a/0'), 'pede 2'), (('ficha', 'a/0', '--limite', '0'), 'positivo'), (('ficha', 'z/0'), 'ausente'),
                             (('indexar', '--dominios', 'cor'), 'domínio desconhecido')):
            codigo, tela = cli(*ruim)
            assert trecho in str(codigo) and not tela, (ruim, codigo)


# ------------------------------------------------------------------ ranking
def _linha(ref, osso, acao, vis=1., **m):
    ch, n = ref.split('/')
    base = dict(localizacao='costas', assinatura='s_' + osso, gomos=6, acao=acao, submalhas=['corpo'], vertices=100,
                visibilidade=dict(fracao=vis, trocas=[]), extensao_min=1., extensao_max=1., fracao_retraida=0.)
    return ch, int(n), osso, 'esqueleto', base | m, 'SKL/SKN'


# o que cada ação mediu. None é o repouso/outros clipes
LEITURAS = {
    'run': [_linha('a/0', 'Tentacle_A', 'run', amp_ponta=40., comp=.2), _linha('a/1', 'Tentacle_A', 'run', amp_ponta=40., comp=.2),
            _linha('a/0', 'Tentacle_A2', 'run', amp_ponta=20., comp=.2), _linha('c/0', 'Tentacle_C', 'run', vis=0., amp_ponta=40., comp=.2),
            _linha('c/0', 'Tentacle_D', 'run', amp_ponta=2., comp=3.)],
    None: [_linha('b/0', 'Tentacle_B', 'idle', amp_ponta=40., comp=.2), _linha('c/0', 'Tentacle_C', 'idle', amp_ponta=40., comp=.2)]}


def _itens(db, acao=None, enriquecido=True, acervos=()):
    return iter(LEITURAS['run'] if acao else LEITURAS[None])


def _ids(grupo):
    return [(x['id'], x['parte']) for x in grupo]


def teste_ranking_novo_exige_mesma_peca_na_mesma_acao():
    with mundo(), patch.object(c, '_itens', _itens):
        r = c.buscar('tentaculo', acao='run', ranking='novo', top=8)
        assert r['ranking'] == 'novo' and r['objetivo'] == dict(usado='movimento', pedido=None, origem='inferido dos filtros'), r['objetivo']
        bons, incertos = _ids(r['candidatos']), _ids(r['incertos'])
        assert bons[0] == ('a/0', 'Tentacle_A') and ('c/0', 'Tentacle_D') in bons, bons
        assert ('b/0', 'Tentacle_B') in incertos and ('b/0', 'Tentacle_B') not in bons, incertos          # visível em outro clipe não vale
        assert not {('c/0', 'Tentacle_C')} & {*bons, *incertos}                                          # oculta na ação: recusa, mesmo visível no idle
        assert r['incertos'][0]['faltam'] and r['totais']['candidatos']['pecas'] > r['totais']['candidatos']['pecas_distintas']
        a = r['candidatos'][0]
        assert a['expansao']['mesmos_arquivos'] == ['a/1'], a['expansao']                                  # mesma peça nos mesmos arquivos conta uma vez
        assert [(x['id'], x['parte']) for x in a['expansao']['outras_pecas']] == [('a/0', 'Tentacle_A2')], a['expansao']
        d = next(x for x in r['candidatos'] if x['parte'] == 'Tentacle_D')
        assert d['papel'] == 'forma_ou_invocacao' and d['funcao'] == 'forma ou invocação' and a['funcao'] == 'costas', (d['funcao'], a['funcao'])
        assert r['limites'] and r['estado'] == 'ok'


def teste_ranking_objetivo_muda_a_ordem_e_o_atual_continua():
    with mundo(), patch.object(c, '_itens', _itens):
        ordem = {o: [x['parte'] for x in c.buscar('tentaculo', acao='run', ranking='novo', objetivo=o)['candidatos']] for o in ('movimento', 'proporcao', 'forma')}
        assert ordem['movimento'][0] == 'Tentacle_A' and ordem['proporcao'][0] == 'Tentacle_D' and ordem['forma'] == ordem['proporcao'], ordem
        velho = c.buscar('tentaculo', acao='run', objetivo='proporcao')
        assert 'ranking' not in velho and 'incertos' not in velho and any('ranking novo' in x for x in velho['filtros']['avisos'])
        assert velho['candidatos'] and all(x['id'] != 'b/0' for x in velho['candidatos'])
        for errado in (dict(ranking='outro'), dict(ranking='novo', objetivo='beleza')):
            try:
                c.buscar('tentaculo', **errado)
            except ValueError:
                pass
            else:
                raise AssertionError(f'aceitou {errado}')


def teste_acervo_de_outra_versao_nao_entra_e_ampliacao_pode_ser_desligada():
    with mundo(), patch.object(c, '_itens', lambda db, acao=None, enriquecido=True, ampliacao=None: _itens(db, acao)):
        base = c.buscar('tentaculo', acao='run', ranking='novo')
        with ci._sessao() as (db, *_):
            with db:
                acervo_forma.preparar(db)                     # o esquema real: o que se ensaia é a versão, não a tabela
                db.execute("insert into idx.forma_slots values('a',0,'antiga','medido','{}','{}','{}','{}','{}')")
        for ranking in ('atual', 'novo'):
            r = c.buscar('tentaculo', acao='run', ranking=ranking)
            f = r['ampliacao']['forma']
            assert f['estado'] == 'versão incompatível' and f['registros'] == 0 and f['outras_versoes'] == 1, f
            assert 'ampliacao' not in c.buscar('tentaculo', acao='run', ranking=ranking, ampliacao=False)
        assert _ids(c.buscar('tentaculo', acao='run', ranking='novo')['candidatos']) == _ids(base['candidatos'])


# ------------------------------------------------------------------ tempo
def _curva(fps, pausa):
    """Um segundo, mesma amplitude: metade do tempo parado, no começo (antes de subir) ou no fim (depois de subir).
    Reamostra para 32 pelo tempo, como o catálogo faz, sem normalizar a amplitude."""
    t = np.linspace(0, 1, fps + 1)
    x = np.clip(2 * t - 1 if pausa == 'antes' else 2 * t, 0, 1)
    return dict(curva=np.interp(np.linspace(0, 1, 32), t, x).tolist(), metricas=dict(duracao_s=1.))


def teste_tempo_ignora_a_taxa_e_separa_pausas_opostas():
    for pausa in ('antes', 'depois'):
        r = _tempo(_curva(30, pausa), _curva(60, pausa))
        assert r['rms'] < .01 and r['dtw'] < .01 and r['atraso_fase'] == 0 and r['diferenca_ms'] == 0, (pausa, r)
    for a, b in ((30, 30), (30, 60), (60, 30), (60, 60)):
        antes, depois = _curva(a, 'antes'), _curva(b, 'depois')
        assert np.ptp(antes['curva']) == np.ptp(depois['curva']) == 1
        r = _tempo(antes, depois)
        assert r['rms'] > .4 and r['dtw'] > .2, (a, b, r)          # o alinhamento não engole a pausa
        assert r['atraso_fase'] < 0 < _tempo(depois, antes)['atraso_fase'], r



# ------------------------------------------------------------------ o que o número do acervo não pode esconder
def _clipe_medido(n=41, fps=30, mexe=None, tique=1 / 30):
    """-> (ficha do clipe por `_detalhar`, a peça). `mexe(R, S, osso)` altera a primeira peça do esqueleto do exemplo."""
    from forja.decisao import exemplo
    from forja.esqueleto import Esqueleto
    with tempfile.TemporaryDirectory() as t:
        p = exemplo.criar(Path(t) / 'x')
        E = Esqueleto(p / 'original/corpo.skl')
        rig = am.Rig(E)
        base = am._pose((p / 'original/anim/run.anm').read_bytes(), E)
        T, R, S = (np.tile(base[k][:1], (n, 1, 1)) for k in 'TRS')
        if mexe:
            mexe(R, S, rig.pecas[0]['ossos'][0])
        fm.gravar_anm(p / 'x.anm', T, R, S, E.sk, fps)
        d = (p / 'x.anm').read_bytes()
    x = dict(clipe='Attack1', categoria='ataque', anm='1', conteudo=am._conteudo(d), tique=tique, trilha=None, modo=None, mascara=None, fase=None, marcas=None)
    ctx = types.SimpleNamespace(rig=rig, w=types.SimpleNamespace(blocos={1: None}, ler=lambda h: d), subs={rig.pecas[0]['nome']: ['corpo']}, some=set(),
                                formas=False, eventos=lambda clipe: [], medida=lambda x: None)
    r = am._detalhar(ctx, x, 'Attack1', rig, [0], dict(fase='clipe', inicio=0., fim=1.), False)
    return r, r['pecas'][0]


def teste_meia_volta_no_penultimo_quadro_conta():
    def em(q):
        def mexe(R, S, o):
            R[q, o] = am.md._qmul(R[q, o][None], np.array([[1., 0, 0, 0]]))[0]
        return _clipe_medido(mexe=mexe)[1]['giro']
    medidos = {q: em(q) for q in (38, 39)}
    print('   métricas: giro em graus por quadro alterado', medidos)
    assert medidos[39] == medidos[38] and abs(medidos[38] - 180) < 1, medidos


def teste_grafo_sem_tique_usa_30_mesmo_com_anm_a_60():
    r, _ = _clipe_medido(fps=60, tique=None)
    print('   métricas:', {k: r[k] for k in ('fps', 'fps_do_arquivo', 'tique_declarado', 'duracao_ms')})
    assert r['fps'] == 30 and abs(r['fps_do_arquivo'] - 60) < .01 and not r['tique_declarado'] and abs(r['duracao_ms'] - 40 * 1000 / 30) < .1, r
    assert _clipe_medido(tique=1 / 60)[0]['fps'] == 60


def teste_peca_encolhida_em_attack1_nao_vale_visivel():
    def some(R, S, o):
        S[:, o] = 0.
    r, peca_medida = _clipe_medido(mexe=some)
    print('   métricas: peça com escala 0 em Attack1', {k: peca_medida.get(k) for k in ('visivel', 'amplitude', 'giro')})
    assert peca_medida['visivel'] != 1, f"geometricamente invisível e informada como visível em {peca_medida['visivel']:.0%}"


def teste_ranking_recusa_ligada_no_grafo_e_encolhida():
    linha = _linha('a/0', 'Tentacle_E', 'attack1', amp_ponta=40., comp=.2, extensao_min=.01, extensao_max=.01)
    with mundo(), patch.object(c, '_itens', lambda db, acao=None, enriquecido=True, acervos=(): iter([linha])):
        r = c.buscar('tentaculo', acao='attack1', ranking='novo')
    assert not r['candidatos'] and not r['incertos'], (r['candidatos'], r['incertos'])


def _no_dominio(folha):
    """`_no_relogio` de movimento sobre um relógio de Attack1, q0–3 a 30 Hz, com a folha que o domínio devolveu."""
    rel = dict(folha='Attack1', anm='1', conteudo='k', fps=30., quadros_do_clipe=41, fase='clipe', janela=[0., .075], trechos=[[0, 3]], ocorrencias=[dict(quadros=[0, 1, 2, 3])])
    m = types.SimpleNamespace(consultar=lambda db, slot, **o: dict(estado='ok', folhas=[folha]))
    return ci._no_relogio(None, 'movimento', m, dict(ch='a', skin=0), rel, {})


FOLHA = dict(anm='1', fps=30., quadros=41, intervalos=[dict(quadros=[0, 3], n=4)], conteudo_confere=True)


def teste_folha_incompativel_nao_cruza_dominios():
    assert _no_dominio(FOLHA)[1] == []
    for nome, troca in (('outra variante', dict(anm='2')), ('Attack2 a 60 Hz', dict(fps=60.)), ('outro comprimento', dict(quadros=31)),
                        ('outros quadros', dict(intervalos=[dict(quadros=[10, 13], n=4)]))):
        assert _no_dominio(FOLHA | troca)[1], f'{nome}: cruzou domínios'


def teste_conteudo_que_nao_confere_nao_cruza_dominios():
    assert _no_dominio(FOLHA | dict(conteudo_confere=False))[1], 'o ANM lido não é o conteúdo que a base descreve e a folha cruzou domínios'


def teste_efeito_no_q10_fica_fora_da_janela_q0_a_q3():
    rel = dict(folha='Attack1', anm='1', conteudo='k', sha256='s', fps=30., quadros_do_clipe=41, fase='clipe', janela=[0., .075], trechos=[[0, 3]],
               ocorrencias=[dict(quadros=[0, 1, 2, 3], ms=[0, 100], evento=[0, 40])], detector='clipe', fonte='ensaio', clipe_pedido='Attack1')
    with mundo():
        with contextlib.closing(sqlite3.connect(c.BANCO)) as db, db:
            db.execute("update skins set grafo='g' where ch='a' and skin=0")
            db.execute('insert into vfx_skins(ch,skin) values(?,?)', ('a', 0))
            for sistema, quadro in (('dentro', 2), ('fora', 10)):
                db.execute('insert into vfx_eventos(ch,skin,clipe,sistema,quadro,fps) values(?,?,?,?,?,30)', ('a', 0, 'Attack1', sistema, quadro))
        with patch.object(ci, '_relogio', lambda *a, **k: (rel, dict(atual={}), [])):
            r = ci.consultar('a/0', 'efeito', clipe='Attack1', inicio=0., fim=.075)
    base = [e for e in r['evidencias'] if e['tema'] == 'efeito' and e['dominio'] == 'base']
    assert base, r['lacunas']
    texto = json.dumps(base, ensure_ascii=False)
    assert 'dentro' in texto and 'fora' not in texto, texto


def teste_lista_de_armas_da_forma_nao_quebra_a_derivacao():
    it = dict(mudanca=dict(eixo='comprimento', sentido='mais'), parte='braco', junta='cotovelo')
    E = [dict(n='E1', tema='proporcoes', papel='alvo', id='a/0', dominio='forma', dados=dict(alcance=50., braco=20., antebraco=20.)),
         dict(n='E2', tema='proporcoes', papel='referência de proporção', id='b', dominio='forma', dados=dict(diferenca_do_braco_pct=-10.)),
         dict(n='E3', tema='arma', papel='alvo', id='a/0', dominio='forma', dados=dict(repouso=[], armas_do_modelo=['weapon'], armas=[['weapon']])),
         dict(n='E4', tema='arma', papel='alvo', id='a/0', dominio='movimento', dados=dict(armas=[dict(osso='weapon', acompanha_a_mao=True, desce_desta_mao=True)]))]
    derivados, lacunas = ci._derivar(it, E, dict(ch='a', skin=0))
    assert any(d['parametro'] == 'arma em weapon' and d['de'] == ['E4'] for d in derivados), (derivados, lacunas)


# ------------------------------------------------------------------ disponibilidade por propriedade
# Lido por nome de coluna. Ordem: proporcoes geometria pesos uv cores materiais | encaixes contato | clipes variantes transicoes movimento | efeitos previa inspecao
DISPONIVEL = {
    'a/0': 'IIIIII IS I-- I IIS',          # tudo medido
    'a/1': 'XiXXXX ?S I-- X -DS',          # tem linha e bloco, quase nada medido
    'b/0': 'iiiiii -S iIi i iiS',          # medido pela metade
    'c/0': '-----* -- --- - ??S',          # sem malha, esqueleto nem grafo: não aplicável
    'd/0': 'DDDDDD DS iIi D XDS',          # sem medida de forma e movimento; efeitos em falha
}


def _esperado():
    colunas = 'proporcoes geometria pesos uv cores materiais encaixes contato_entre_superficies clipes variantes transicoes movimento efeitos previa inspecao_no_cliente'.split()
    return {ref: dict(zip(colunas, t.replace(' ', '').replace('*', '-'), strict=True)) for ref, t in DISPONIVEL.items()}


@contextlib.contextmanager
def acervo_medido():
    """Cinco slots de quatro personagens, com linhas e blocos escritos à mão no esquema real dos adaptadores."""
    with mundo() as raiz, patch.object(estudo, 'wad_catalogo', lambda w: raiz / f'{w}.wad'), patch.object(projeto, 'exigir_cliente', lambda patch_: None):
        for ch in 'abcd':
            (raiz / f'{ch}.wad').write_bytes(ch.encode())
        with contextlib.closing(sqlite3.connect(c.BANCO)) as db, db:
            db.execute("insert into campeoes(ch,wad,papel) values('d','d','campeao')")
            db.execute("insert into skins(ch,skin,nome,chroma,skl,skn,tem_malha) values('d',0,'d 0',0,'esq_d','malha_d',1)")
            db.execute("update skins set grafo=case when ch='a' then 'a/0' else 'b/0' end where ch in ('a','b','d')")
            db.execute("update skins set skl='', tem_malha=0 where ch='c'")
            for anm, legivel in (('x', 1), ('y', 0)):
                db.execute('insert into anms(anm,conteudo,legivel) values(?,?,?)', (anm, anm, legivel))
            db.executemany('insert into clipes(grafo,clipe,tipo,variacao,anm,eventos) values(?,?,?,?,?,0)',
                           [('a/0', 'run', 'Atomic', '', 'x'), ('b/0', 'run', 'Atomic', '', 'x'), ('b/0', 'attack1', 'Atomic', '1', 'y')])
            db.executemany('insert into grafos(grafo,ch,n,definicoes,passagens) values(?,?,0,?,0)', [('a/0', 'a', 0), ('b/0', 'b', 2)])
            db.execute("insert into misturas(grafo,de,para,ms) values('b/0','run','attack1',200)")
        with ci._sessao(ci.DOMINIOS) as (db, _, modulos, faltas):
            assert not faltas, faltas
            assina = ci._validade(db, modulos)[0]

            def bloco(tipo, dados, n=[0]):
                n[0] += 1
                return db.execute('insert into idx.forma_blocos(tipo,chave,dados) values(?,?,?)', (tipo, str(n[0]), json.dumps(dados))).lastrowid

            def linha(dominio, ref, contagens, situacao='feito'):
                ch, n = ref.split('/')
                db.execute('insert into idx.acervo_estado(ch,skin,dominio,versao,situacao,estado,contagens,quando,segundos) values(?,?,?,?,?,?,?,?,0)',
                           (ch, int(n), dominio, assina(dominio, dict(ch=ch, skin=int(n))), situacao, 'medido', json.dumps(contagens), '2026-01-01T00:00:00'))

            def forma(ref, rig, malha, corpo, paleta, materiais):
                ch, n = ref.split('/')
                b = dict(rig=bloco('rig', rig), malha=bloco('malha', malha), corpo=bloco('corpo', corpo), paleta=bloco('paleta', paleta),
                         materiais=None if materiais is None else [None if m is None else bloco('material', m) for m in materiais])
                db.execute("insert into idx.forma_slots values(?,?,?,'medido','{}',?,'{}','{}','{}')", (ch, int(n), modulos['forma'].VERSAO, json.dumps(b)))
                linha('forma', ref, {})

            def sub(uv):
                return dict(uv=dict(uv_por_metro=uv))

            corpo = dict(caixa=[1], silhueta=[1])
            with db:
                forma('a/0', dict(proporcoes=dict(perna_por_altura=.5), marcos=['pe']), dict(total=dict(triangulos=9), submalhas=dict(corpo=sub(2.))),
                      corpo | dict(pesos=dict(ossos_com_peso=4, regioes=['tronco'], juntas=['pe'])), dict(cores=['#fff'], submalhas=dict(corpo=dict(hex='#fff'))), [dict(shader='s')])
                forma('a/1', {}, dict(total=dict(triangulos=9), submalhas=dict(corpo=sub(None))), {}, {}, None)
                forma('b/0', dict(proporcoes=dict(altura=2.), marcos=['pe']), dict(total=dict(triangulos=9), submalhas=dict(corpo=sub(2.), capa=sub(None)), integridade=dict(nao_finitos=1)),
                      corpo | dict(pesos=dict(ossos_com_peso=4)), dict(cores=['#fff'], submalhas=dict(corpo=dict(hex='#fff'), capa={})), [dict(shader='s'), None])

                def mov(medidas, eventos):
                    return dict(animacoes=dict(chaves_anm=2, por_ritmo=2, medidas=medidas, acessiveis=2), eventos=eventos)

                linha('movimento', 'a/0', mov(2, dict(JointSnapEventData=1)))
                linha('movimento', 'b/0', mov(1, {}))
                linha('movimento', 'a/1', dict(animacoes=mov(0, {})['animacoes']))          # a linha serve, mas não traz os eventos

                def vfx(total, sem=0, desenhados=None, medidos=None):
                    return dict(contagens=dict(sistemas=dict(total=total, sem_disparo_conhecido=sem)), previas=dict(sistemas_desenhados=desenhados, sistemas_medidos=medidos))

                linha('vfx', 'a/0', vfx(2, 0, 2, 2))
                linha('vfx', 'a/1', vfx(0))
                linha('vfx', 'b/0', vfx(3, 1, 1, 2))
                linha('vfx', 'd/0', {}, 'falha')
        yield raiz


def _lido(r):
    d = r['matriz']['disponibilidade']
    return {ref: dict(zip(d['colunas'], codigos, strict=True)) for ref, codigos in d['linhas'].items()}


def _confere_contas(d, esperado):
    """Cada propriedade no seu denominador, e cada personagem com [I, i, denominador] dos slots dele."""
    assert set(d['por_propriedade']) == set(d['colunas']) == set(next(iter(esperado.values())))
    for col, p in d['por_propriedade'].items():
        codigos = [v[col] for v in esperado.values()]
        assert {x: p[x] for x in ci.LEGENDA} == {x: codigos.count(x) for x in ci.LEGENDA}, (col, p, codigos)
        alvo = sum(x != '-' for x in codigos)
        assert p['denominador'] == alvo and p['percentual'] == (round(100 * codigos.count('I') / alvo, 2) if alvo else None), (col, p)
        assert p['sem_conferir'] == 0, (col, p)
    for ch, contas in d['por_campeao']['linhas'].items():
        for col, conta in zip(d['colunas'], contas, strict=True):
            codigos = [v[col] for ref, v in esperado.items() if ref.split('/')[0] == ch]
            assert conta == [codigos.count('I'), codigos.count('i'), sum(x != '-' for x in codigos)], (ch, col, conta, codigos)


def teste_disponibilidade_separa_registro_de_propriedade_com_totais_e_paginas():
    esperado = _esperado()
    with acervo_medido():
        r = ci.cobertura(matriz=True, limite=40)
        d, lido = r['matriz']['disponibilidade'], _lido(r)
        assert lido == esperado, {(k, col): (lido[k][col], v) for k, x in esperado.items() for col, v in x.items() if lido[k][col] != v}
        _confere_contas(d, esperado)
        # O domínio conta a linha gravada; a matriz, a propriedade medida. a/1 está "coberto" sem UV, pesos, cor nem material.
        assert r['dominios']['forma']['percentual'] > d['por_propriedade']['uv']['percentual']
        assert r['matriz']['linhas']['a/1'][r['matriz']['colunas'].index('forma')] == 'medido' and lido['a/1']['uv'] == 'X'
        vistos = {}
        for pular in range(len(esperado)):                                # uma linha por página: o personagem `a` fica partido
            p = ci.cobertura(matriz=True, limite=1, pular=pular)
            q = p['matriz']['disponibilidade']
            (ref, codigos), = _lido(p).items()
            vistos[ref] = codigos
            ch = ref.split('/')[0]
            assert q['por_propriedade'] == d['por_propriedade'], (pular, 'o total mudou com a página')
            assert q['por_campeao']['total'] == 4 and q['por_campeao']['mostrados'] == 1 and q['por_campeao']['linhas'] == {ch: d['por_campeao']['linhas'][ch]}, (pular, q['por_campeao'])
        assert vistos == esperado
        fim = ci.cobertura(matriz=True, pular=99)['matriz']['disponibilidade']
        assert not fim['linhas'] and not fim['por_campeao']['linhas'] and fim['por_propriedade'] == d['por_propriedade']
        so = ci.cobertura(ids=['a'])['matriz']['disponibilidade']                  # recorte: o denominador é o dos slots pedidos
        _confere_contas(so, {k: v for k, v in esperado.items() if k.startswith('a/')})
        assert so['por_campeao']['total'] == 1


def teste_disponibilidade_acusa_perda_de_cobertura_com_o_registro_no_lugar():
    def perdeu(antes, depois):
        return {(ref, col): depois[ref][col] for ref, v in antes.items() for col, x in v.items() if x != depois[ref][col]}

    with acervo_medido():
        def tira_cor(db):
            db.execute("delete from idx.forma_blocos where id in (select json_extract(blocos,'$.paleta') from idx.forma_slots where ch='a' and skin=0)")

        def velha(db):
            db.execute("update idx.acervo_estado set versao='antiga' where ch='a' and skin=0 and dominio='movimento'")

        antes = ci.cobertura(matriz=True)
        for muda, perdas in ((tira_cor, {('a/0', 'cores'): '?'}), (velha, {('a/0', 'movimento'): 'D', ('a/0', 'encaixes'): 'D'})):
            with ci._sessao() as (db, *_):
                with db:
                    muda(db)
            depois = ci.cobertura(matriz=True)
            assert perdeu(_lido(antes), _lido(depois)) == perdas, perdeu(_lido(antes), _lido(depois))
            for col in {col for _, col in perdas}:
                a, b = (r['matriz']['disponibilidade']['por_propriedade'][col] for r in (antes, depois))
                assert b['I'] == a['I'] - 1 and b['denominador'] == a['denominador'] and b['percentual'] < a['percentual'], (col, a, b)
            antes = depois
        # sem cliente, o que era calculável na hora vira desconhecido; o medido fica
        with patch.object(projeto, 'exigir_cliente', side_effect=ValueError('sem cliente no ensaio')):
            sem = ci.cobertura(matriz=True)
        mudou = perdeu(_lido(antes), _lido(sem))
        assert mudou == {(ref, col): '?' for ref, v in _lido(antes).items() for col, x in v.items() if x == 'D'} and mudou, mudou
        assert sem['matriz']['disponibilidade']['cliente'] == 'sem cliente no ensaio'


if __name__ == '__main__':
    falhas = 0
    for n, f in list(globals().items()):
        if n.startswith('teste_'):
            try:
                f()
                print('ok      ', n)
            except (Exception, SystemExit) as x:
                falhas += 1
                print('FALHOU  ', n, '|', f'{type(x).__name__}: {x}'[:300])
    raise SystemExit(bool(falhas))
