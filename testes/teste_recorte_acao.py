"""Recorte de ação e linha do tempo dos efeitos, sobre um pacote sintético. Rode python -B -m testes.teste_recorte_acao.

O pacote é escrito aqui: SKL, SKN, ANM, BIN e WAD montados por `forja.formatos`, com instantes escolhidos na construção. Os adaptadores são os
de verdade. Só mudam de lugar o banco, o índice, o endereço dos WAD, a pasta do cliente e o espaço livre: nada abre o índice partilhado nem o jogo.

  a/0 e a/1   o mesmo corpo e o mesmo grafo, a 30 quadros por segundo declarados: Run, Spell1 e Idle
  b/0         outro Run, com mais quadros, sem ritmo no grafo e sem efeito nenhum
  c/0         sem grafo de animação
"""
import argparse
import contextlib
import copy
import io
import json
import shutil
import sqlite3
import sys
import tempfile
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from forja import acervo_deformacao as ad, acervo_forma as af, acervo_movimento as am, acervo_vfx as av, catalogo as c, catalogo_integral as ci, estudo, formatos as fm, linha_vfx as lv, projeto, recorte_acao as ra, vfx
from testes.teste_deformacoes import animar, escalar, humano, parado
from testes.teste_inventario_integral import linhas, mundo

H, C = fm.H, fm.nu.Campo
NOMES = 'Run Spell1 Idle Poeira Chama Aura A_Q_Golpe A_Q_Solto'.split()
RECEITA = dict(versao=1, nome='ensaio', selecao=dict(acao='run'), movimento=['amplitude', 'velocidade'], pele=['extensao.s1'], vfx=['disparo', 'fim_tarde', 'vinculo', 'vida_ms', 'pico_ms'], limite=5)
POEIRA, FIM_DA_POEIRA = 10, 16                  # quadros: dispara no 10 e vive 0,2 s a 30 por segundo
ESTICA = 8, 9, 10                               # quadros em que o braço direito cresce 30 %
DOBRA = 3, 8, 13                                # quadros em que o cotovelo esquerdo sai do repouso, chega a 60 graus e volta: o ciclo fecha


def receita(**k):
    return {x: y for x, y in (copy.deepcopy(RECEITA) | k).items() if y is not None}


# ------------------------------------------------------------------ pacote sintético
def _clipe(ch, nome, tique, eventos):
    """eventos: [(chave, osso, quadro ou None)]. Sem quadro, o campo não é escrito, como a Riot faz com o valor de fábrica."""
    d = [C(H('mAnimationResourceData'), 131, [C(H('mAnimationFilePath'), 16, _anm(ch, nome))], H('AnimationResourceData'))]
    d += [C(H('mTickDuration'), 10, tique)] if tique else []
    E = []
    for i, (chave, osso, q) in enumerate(eventos):
        par = C(0, 131, [C(H('mBoneName'), 17, H(osso))], H('ParticleEventDataPair'))
        E.append((H(f'evento_{i}'), C(0, 130, ([] if q is None else [C(H('mStartFrame'), 10, float(q))]) + [C(H('mEffectKey'), 17, H(chave)), C(H('mParticleEventDataPairList'), 128, [par], item=131)], H('ParticleEventData'))))
    return H(nome), C(0, 130, d + ([C(H('mEventDataMap'), 134, E, chave=17, item=130)] if E else []), H('AtomicClipData'))


def _anm(ch, nome):
    return f'assets/characters/{ch}/animations/{nome.lower()}.anm'


def _bin(entradas, links=()):
    b = object.__new__(fm.Bin)
    b.versao, b.links, b.cauda, b.entradas = 3, list(links), b'', entradas
    return b


def _skin(ch, efeitos):
    malha = C(H('skinMeshProperties'), 131, [C(H('skeleton'), 16, f'assets/{ch}/corpo.skl'), C(H('simpleSkin'), 16, f'assets/{ch}/corpo.skn')], H('SkinMeshDataProperties'))
    anima = C(H('SkinAnimationProperties'), 131, [C(H('animationGraphData'), 132, 2)], H('skinAnimationProperties'))
    ocioso = [C(0, 131, [C(H('effectKey'), 17, H('Aura')), C(H('boneName'), 16, 'Spine2')], H('SkinCharacterDataProperties_CharacterIdleEffect'))] if efeitos else []
    b = _bin([fm.Entrada(1, H('SkinCharacterDataProperties'), [malha, anima, C(H('mResourceResolver'), 132, 3), C(H('idleParticlesEffects'), 128, ocioso, item=131)]),
              fm.Entrada(3, H('ResourceResolver'), [C(H('resourceMap'), 134, [], chave=17, item=132)])], [f'data/characters/{ch}/animations/skin0.bin'])
    if efeitos:
        solto, preso = dict(vida=.2, tam=40.), dict(taxa=5., vida=.5, tam=40.)      # o segundo nunca para sozinho
        for nome, k in dict(Poeira=solto, Chama=preso, Aura=preso, A_Q_Golpe=solto, A_Q_Solto=solto).items():
            vfx.chave(b, nome, vfx.criar(b, nome, [vfx.emissor('brilho', 'luz.tex', **k)], f'characters/{ch}/skins/base/particles'))
    return b.bytes()


@lru_cache(1)
def _pacotes():
    """-> ({personagem: bytes do WAD}, {(personagem, clipe): conteúdo do ANM}). Montado uma vez: todo teste parte dos mesmos bytes."""
    W, conteudos = {}, {}
    with tempfile.TemporaryDirectory() as t:
        E, _ = humano(t)
        p = Path(t) / 'p/original'
        for ch, tique, tamanhos in (('a', 1 / 30, dict(Run=31, Spell1=21, Idle=11)), ('b', None, dict(Run=41))):
            arq = {f'assets/{ch}/corpo.{x}': (p / f'corpo.{x}').read_bytes() for x in ('skl', 'skn')}
            for nome, n in tamanhos.items():
                M = parado(E, n) if nome == 'Idle' else animar(E, n, dict(L_Elbow=((1, 0, 0), np.interp(np.arange(n), DOBRA, (0, 60, 0)))))
                if nome == 'Run':
                    for q in ESTICA:
                        escalar(M, E, 'R_Shoulder', q, sx=1.3)
                fm.gravar_anm(p / 'x.anm', *E.para_local(M), E.sk, 30.)
                arq[_anm(ch, nome)] = d = (p / 'x.anm').read_bytes()
                conteudos[ch, nome] = am._conteudo(d)
            eventos = dict(Run=[('Poeira', 'L_Hand', POEIRA), ('Chama', 'R_Hand', None)], Spell1=[('A_Q_Golpe', 'L_Hand', 5)]) if ch == 'a' else {}
            grafo = [_clipe(ch, nome, tique, eventos.get(nome, ())) for nome in tamanhos]
            arq[f'data/characters/{ch}/animations/skin0.bin'] = _bin([fm.Entrada(2, H('animationGraphData'), [C(H('mClipDataMap'), 134, grafo, chave=17, item=130)])]).bytes()
            for skin in (0, 1) if ch == 'a' else (0,):
                arq[f'data/characters/{ch}/skins/skin{skin}.bin'] = _skin(ch, ch == 'a')
            W[ch] = fm.montar_wad(arq)
    return W, conteudos


def _tabelas(db):
    """O que a base sintética do acervo não tinha por que ter, e as linhas do pacote."""
    for t, extras in dict(clipes='tique marcas'.split(), medidas='bate_ms fps n skl'.split(), trilhas='modo peso'.split()).items():
        tem = {x[1] for x in db.execute(f'pragma table_info({t})')}
        for k in extras:
            if k not in tem:
                db.execute(f'alter table {t} add column {k}')
    h = lambda caminho: f'{fm.hash_caminho(caminho):016x}'
    for ch, tique, nomes in (('a', 1 / 30, ('Run', 'Spell1', 'Idle')), ('b', None, ('Run',))):
        db.execute('update skins set grafo=?, skl=?, skn=? where ch=?', (ch + '/0', h(f'assets/{ch}/corpo.skl'), h(f'assets/{ch}/corpo.skn'), ch))
        db.execute('insert into grafos(grafo,ch,n,clipes,anms,definicoes,passagens) values(?,?,?,?,?,0,0)', (ch + '/0', ch, 0, len(nomes), len(nomes)))
        for nome in nomes:
            db.execute('insert into clipes(grafo,clipe,tipo,categoria,anm,tique) values(?,?,?,?,?,?)', (ch + '/0', nome, 'AtomicClipData', dict(Run='corre', Spell1='magia', Idle='parado')[nome], h(_anm(ch, nome)), tique))
            db.execute('insert into anms(anm,conteudo,legivel) values(?,?,1)', (h(_anm(ch, nome)), _pacotes()[1][ch, nome]))


@contextlib.contextmanager
def acervo(*com_vfx):
    """-> pasta temporária. com_vfx: os slots já com os efeitos indexados."""
    nomes = {H(n): n for n in NOMES}
    def sem_cliente():
        raise SystemExit('sem cliente no ensaio')

    with mundo() as raiz:
        for ch, d in _pacotes()[0].items():
            (raiz / f'{ch}.wad').write_bytes(d)
        with contextlib.closing(sqlite3.connect(c.BANCO)) as db, db:
            _tabelas(db)
        ad._PLANOS.clear()
        lv._do_grafo.cache_clear()
        with patch.object(estudo, 'wad_catalogo', lambda w: raiz / f'{w}.wad'), patch.object(af, 'pasta_do_jogo', sem_cliente), patch.object(ci.projeto, 'pasta_do_jogo', sem_cliente), \
                patch.object(av, '_nome', lambda h: h if h is None or isinstance(h, str) else nomes.get(h, f'{h:08x}')), \
                patch.object(projeto, 'exigir_cliente', lambda patch_: None), patch.object(projeto, 'partida_em_curso', lambda: (False, 'ensaio')), \
                patch.object(ci.shutil, 'disk_usage', lambda p: SimpleNamespace(total=1 << 40, used=0, free=1 << 39)):
            if com_vfx:
                indexar(com_vfx, 'vfx')
            yield raiz


def indexar(ids, dominios):
    return ci.indexar(ids=list(ids), dominios=dominios)


def recorte(ids, *a, **k):
    """-> os recortes de um ID, ou o retorno inteiro quando os IDs são vários"""
    r = ci.recorte_acao(ids, *a, **k)
    json.dumps(r, allow_nan=False)
    return r['resultados'][0]['recortes'] if isinstance(ids, str) else r


def do(corte, parametro):
    return [x for x in corte['linhas'] if x['parametro'] == parametro]


def falta(corte, parametro):
    return [x['motivo'] for x in corte['desconhecidos']['por_motivo'] if x['parametro'] == parametro]


def recusa(trecho, f, *a, **k):
    try:
        f(*a, **k)
    except ValueError as e:
        assert trecho in str(e), (trecho, str(e))
    else:
        raise AssertionError(f'devia recusar: {trecho}')


# ------------------------------------------------------------------ receita
def teste_receita_recusa_o_que_nao_entende():
    for trecho, r in (('versão', receita(versao=2)), ('cauda', receita(cauda=1)), ('um dos dois', receita(selecao={})), ('um dos dois', receita(selecao=dict(acao='run', clipe='Run'))),
                      ('de 0 a 1', receita(janela=dict(inicio=.6, fim=.4))), ('de 0 a 1', receita(janela=dict(inicio=False))), ('de 0 a 1', receita(janela=dict(fase='salto'))),
                      ('inteiro positivo', receita(limite=0)), ('inteiro positivo', receita(limite=True)), ('xis', receita(movimento=['xis'])), ('xis', receita(pele=['xis'])), ('xis', receita(vfx=['xis'])),
                      ('ao menos um', receita(vfx=[])), ('lado', receita(movimento=dict(parametros=['amplitude'], lado='centro'))), ('osssos', receita(vfx=dict(parametros=['disparo'], osssos='x'))),
                      ('não pede nada', dict(versao=1, selecao=dict(acao='run'))), ('objeto JSON', [])):
        recusa(trecho, ra.conferir, r)


def teste_receita_completa_o_padrao_e_herda_o_corpo_so_no_que_e_do_corpo():
    r = ra.conferir(receita(limite=None, corpo=dict(lado='direito', regiao='braco')))
    assert r['janela'] == dict(fase='clipe', inicio=0., fim=1.) and r['limite'] == 3 and r['selecao']['max_clipes'] == ra.MAX_CLIPES, r
    assert r['movimento']['componente'] == ['braco'] and r['pele']['regiao'] == 'braco' and r['movimento']['lado'] == r['pele']['lado'] == 'direito', r
    assert set(r['vfx']) == {'parametros'}, 'efeito solto não está em braço nenhum'


def teste_exemplo_do_guia_e_a_lista_de_parametros():
    exemplo = json.loads((Path(ci.__file__).parents[1] / 'docs/recorte_acao.json').read_text(encoding='utf-8'))
    assert ra.conferir(exemplo)['selecao']['acao'] == 'run'
    P = ra.parametros()
    assert {x['nome'] for x in P['movimento']} == set(ra.MOVIMENTO) and {x['nome'] for x in P['vfx']} == set(ra.VFX) and P['pele']
    assert all(x['relogio'] in ra.RELOGIOS and x['unidade'] and x['origem'] for x in P['vfx']) and set(ra.DA_LINHA) | set(ra.DA_BASE) <= set(ra.VFX)
    assert ci.vfx([], parametro='lista') == ra.parametros_vfx(), 'a lista não precisa de ID nem de índice'


# ------------------------------------------------------------------ recorte
def teste_mesma_receita_em_varios_ids():
    with acervo('a/0', 'a/1', 'b/0'):
        r = recorte(['a/0', 'a/1', 'b/0', 'c/0', 'a/0'], receita())
        X = {x['id']: x for x in r['resultados']}
        assert list(X) == ['a/0', 'a/1', 'b/0', 'c/0'] and [x['estado'] for x in X.values()] == ['ok', 'ok', 'ok', 'nao_se_aplica'], [(i, x['estado'], x.get('motivo')) for i, x in X.items()]
        assert 'grafo' in X['c/0']['motivo'] and X['c/0']['recortes'] == []
        a0, a1, b0 = (X[i]['recortes'][0] for i in ('a/0', 'a/1', 'b/0'))
        sem_id = lambda x: [{k: v for k, v in l.items() if k != 'id'} for l in x['linhas']]
        assert sem_id(a0) == sem_id(a1) and a0['recorte_id'] != a1['recorte_id'], 'mesmo conteúdo, outro endereço'
        assert all(l['id'].startswith(i) for i, x in (('a/0', a0), ('a/1', a1)) for l in x['linhas'] if 'id' in l)
        assert a0['conteudo'] != b0['conteudo'] and (a0['relogio']['quadros_do_clipe'], b0['relogio']['quadros_do_clipe']) == (31, 41)
        assert all(r['versoes'].values()) and r['versoes']['linha_vfx'] == lv.VERSAO, r['versoes']


def teste_eixos_que_nao_se_comparam_sao_ditos():
    with acervo('a/0', 'a/1', 'b/0'):
        so_vfx = receita(movimento=None, pele=None)
        iguais, outro = (recorte(['a/0', i], so_vfx)['entre_ids'] for i in ('a/1', 'b/0'))
        assert iguais['quadro']['vale'] and iguais['ms']['vale'] and iguais['fase_do_trecho']['vale'], iguais
        assert not outro['quadro']['vale'] and not outro['ms']['vale'] and outro['fase_do_trecho']['vale'], outro
        b, = recorte('b/0', so_vfx)
        assert b['relogio']['fps'] == 30 and b['relogio']['fps_declarado'] is False and '30' in b['relogio']['aviso'], 'ritmo suposto é avisado'
        assert recorte(['a/0', 'c/0'], so_vfx)['entre_ids'] is None, 'um só relógio não se compara'


def teste_quadro_ms_e_fase_sao_o_mesmo_instante():
    with acervo('a/0'):
        x, = recorte('a/0', receita())
        do_clipe = [l for l in x['linhas'] if l['relogio'] == 'clipe']
        assert len(do_clipe) > 3
        for l in do_clipe:
            assert abs(l['ms'] - l['quadro'] * 1000 / 30) < .1 and abs(l['fase_do_clipe'] - l['quadro'] / 30) < 1e-3, l
        assert all('quadro' not in l and 'fase_do_clipe' not in l for l in x['linhas'] if l['relogio'] != 'clipe'), 'sem relógio do clipe não há quadro'


def teste_valores_da_construcao():
    with acervo('a/0'):
        x, = recorte('a/0', receita())
        poeira = lambda p: next(l for l in do(x, p) if l['alvo']['sistema'] == 'Poeira')
        assert (poeira('disparo')['quadro'], poeira('disparo')['origem'], poeira('disparo')['alvo']['osso']) == (POEIRA, 'declarado', 'L_Hand'), poeira('disparo')
        assert abs(poeira('fim_tarde')['valor'] - FIM_DA_POEIRA) < .01 and poeira('fim_tarde')['origem'] == 'calculado', poeira('fim_tarde')
        assert poeira('vinculo')['valor'] == 'confirmado' and poeira('vida_ms')['valor'] == 200 and poeira('vida_ms')['relogio'] == 'efeito'
        s1 = do(x, 'extensao.s1')
        assert s1 and abs(s1[0]['valor'] - 1.3) < .01 and s1[0]['quadro'] in ESTICA and s1[0]['alvo']['lado'] == 'direito', s1
        v = {l['alvo']['peca']: l for l in do(x, 'velocidade')}
        assert max(v, key=lambda k: v[k]['valor']) == 'braco_esquerdo' and DOBRA[0] <= v['braco_esquerdo']['quadro'] <= DOBRA[-1], ('só o cotovelo esquerdo anda, e só na dobra', v)


def teste_desconhecido_nao_vira_zero():
    with acervo('a/0', 'b/0'):
        x, = recorte('a/0', receita())
        assert not do(x, 'pico_ms') and any('base não mediu' in m for m in falta(x, 'pico_ms')), falta(x, 'pico_ms')
        for p in ('fim_tarde', 'vida_ms'):
            assert all(l['alvo']['sistema'] == 'Poeira' for l in do(x, p)) and falta(x, p), (p, do(x, p))
        chama = next(l for l in do(x, 'disparo') if l['alvo']['sistema'] == 'Chama')
        assert chama['quadro'] == 0 and chama['origem'] == 'suposto' and chama['nota'], 'o quadro que o arquivo não escreve é suposto'
        aura = next(l for l in do(x, 'disparo') if l['alvo']['sistema'] == 'Aura')
        assert aura['valor'] == 'sempre ligado' and aura['relogio'] == 'nenhum' and 'quadro' not in aura, aura
        b, = recorte('b/0', receita())
        assert b['leituras']['vfx']['disparo']['total'] == 0 and not falta(b, 'disparo'), 'lido e sem efeito é zero de verdade'


def teste_janela_recorta_todos_os_dominios():
    with acervo('a/0'):
        dentro, = recorte('a/0', receita(janela=dict(inicio=.2, fim=.5)))
        assert dentro['relogio']['trechos'] == [[6, 15]], dentro['relogio']
        assert any(l['alvo']['sistema'] == 'Poeira' for l in do(dentro, 'disparo')) and do(dentro, 'extensao.s1')
        fora, = recorte('a/0', receita(janela=dict(inicio=.7, fim=1)))
        assert not any(l['alvo']['sistema'] == 'Poeira' for l in do(fora, 'disparo')) and not do(fora, 'extensao.s1'), fora['linhas']
        for x in (dentro, fora):
            (a, b), = x['relogio']['trechos']
            medidas = [l for l in x['linhas'] if l['relogio'] == 'clipe' and l['dominio'] != 'vfx']
            assert all(a <= l['quadro'] <= b and l['fase_do_trecho'] is not None for l in medidas), (a, b, medidas)


def teste_filtro_de_lado():
    with acervo('a/0'):
        for lado, tem in (('direito', True), ('esquerdo', False)):
            x, = recorte('a/0', receita(movimento=None, vfx=None, corpo=dict(lado=lado)))
            assert bool(do(x, 'extensao.s1')) is tem and x['dominios']['pele']['filtro'] == dict(lado=lado), (lado, x['linhas'])


def teste_acao_q_e_clipe_ausente():
    with acervo('a/0'):
        x, = recorte('a/0', receita(selecao=dict(acao='Q'), pele=None))
        assert x['clipe'] == 'Spell1' and [(l['alvo']['sistema'], l['quadro']) for l in do(x, 'disparo') if l['relogio'] == 'clipe'] == [('A_Q_Golpe', 5)], do(x, 'disparo')
        r = recorte(['a/0'], receita(selecao=dict(clipe='NaoExiste')))['resultados'][0]
        assert r['estado'] == 'nao_se_aplica' and r['motivo'] and r['recortes'] == [], r


def teste_apoio_que_nao_se_acha_e_inconclusivo():
    with acervo('a/0'):
        x, = recorte('a/0', receita(selecao=dict(clipe='Spell1'), janela=dict(fase='apoio_direito')))
        assert x['estado'] == 'inconclusivo' and 'apoio_direito' in x['motivo'] and 'linhas' not in x, x


def teste_limite_conta_o_que_ficou_de_fora():
    with acervo('a/0'):
        todos, um = (recorte('a/0', receita(limite=n))[0] for n in (50, 1))
        for dominio, L in todos['leituras'].items():
            for p, conta in L.items():
                assert um['leituras'][dominio][p] == dict(total=conta['total'], mostradas=min(1, conta['total'])), p
        assert len(do(um, 'velocidade')) == 1 and do(um, 'velocidade')[0] == max(do(todos, 'velocidade'), key=lambda l: l['valor']), 'fica a mais forte'


def teste_id_do_recorte():
    with acervo('a/0'):
        ident = lambda **k: recorte('a/0', receita(movimento=None, pele=None, **k))[0]['recorte_id']
        assert ident() == ident(nome='outro') and ident() != ident(janela=dict(fim=.5)), 'o nome não muda o recorte, a janela muda'


def teste_curvas_so_com_detalhe():
    with acervo('a/0'):
        curto, longo = (recorte('a/0', receita(), detalhe=d)[0] for d in (False, True))
        assert 'curvas' not in curto and set(longo['curvas']) == {'movimento', 'pele', 'vfx'} and longo['curvas']['movimento']
        item = next(y for y in longo['curvas']['vfx']['itens'] if y['sistema'] == 'Poeira')
        assert abs(item['emissores'][0]['acaba_tarde']['quadro'] - FIM_DA_POEIRA) < .01, item


def teste_arquivo_que_mudou_nao_empresta_numero():
    with acervo('a/0'):
        with contextlib.closing(sqlite3.connect(c.BANCO)) as db, db:
            db.execute("update anms set conteudo='outro'")
        x, = recorte('a/0', receita())
        assert x['estado'] == 'inconclusivo' and 'catálogo' in x['motivo'] and 'linhas' not in x, x


def teste_dominio_que_falha_nao_leva_os_outros():
    def estoura(*a, **k):
        raise ValueError('ensaio')
    with acervo('a/0'), patch.object(ad, 'consultar', estoura):
        x, = recorte('a/0', receita())
        assert x['estado'] == 'parcial' and x['dominios']['pele']['estado'] == 'falha' and x['dominios']['vfx']['estado'] == x['dominios']['movimento']['estado'] == 'conferido', x['dominios']
        assert do(x, 'velocidade') and do(x, 'disparo') and 'pele' not in x['leituras']


def teste_sem_efeitos_indexados_e_desconhecido():
    with acervo():
        x, = recorte('a/0', receita(pele=None))
        assert x['estado'] == 'parcial' and x['dominios']['vfx']['estado'] == 'desconhecido' and 'nao_indexado' in str(x['dominios']['vfx']['motivo']), x['dominios']
        assert not [l for l in x['linhas'] if l['dominio'] == 'vfx'] and 'vfx' not in x['leituras'], 'ausência no índice não é ausência de efeito'


def teste_recorte_recusa_quem_nao_e_slot():
    with acervo():
        for ids in ('a', ['a/0', 'projeto']):
            recusa('slots', ci.recorte_acao, ids, receita())
        recusa('em que skins', ci.recorte_acao, [], receita())


def teste_vfx_e_o_recorte_so_com_efeitos():
    with acervo('a/0'):
        r = ci.vfx('a/0', acao='run', parametro='disparo,fim_tarde', limite=5)
        igual = recorte(['a/0'], receita(nome=None, movimento=None, pele=None, vfx=['disparo', 'fim_tarde']))
        assert r['resultados'] == igual['resultados'] and r['receita_sha256'] == igual['receita_sha256']
        recusa('xis', ci.vfx, 'a/0', acao='run', parametro='xis')


def teste_linha_de_comando():
    ap, funcao = argparse.ArgumentParser(), []

    def cmd(nome, f, ajuda, *args, projeto=True):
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
        return codigo or 0, saida.getvalue()

    with acervo('a/0', 'a/1') as raiz:
        (raiz / 'r.json').write_text(json.dumps(receita(pele=None)), encoding='utf-8')
        codigo, tela = cli('deformacao', 'a/0', 'a/1', '--recorte', str(raiz / 'r.json'), '--json')
        assert codigo == 0 and [x['estado'] for x in json.loads(tela)['resultados']] == ['ok', 'ok'], (codigo, tela[:300])
        codigo, tela = cli('deformacao', 'a/0', '--acao', 'run', '--vfx', '--parametro', 'disparo', '--json')
        assert codigo == 0 and do(json.loads(tela)['resultados'][0]['recortes'][0], 'disparo'), (codigo, tela[:300])
        (raiz / 'r.json').write_text('{', encoding='utf-8')
        codigo, tela = cli('deformacao', 'a/0', '--recorte', str(raiz / 'r.json'), '--json')
        assert 'JSON' in str(codigo) and not tela, (codigo, tela)
        codigo, tela = cli('indexar', 'b/0', '--dominios', 'linha_vfx', '--json')
        assert codigo == 1 and json.loads(tela)['esperam']['linha_vfx']['slots'] == 1, (codigo, tela)


# ------------------------------------------------------------------ linha do tempo dos efeitos
def _da_linha(ref, **k):
    x = ci.ficha(ref, 'linha_vfx', **k)['dominios']['linha_vfx']
    return x, x['consulta']


def teste_linha_vfx_so_entra_quando_citada():
    assert ci._dominios(None) == list(ci.DOMINIOS) and not set(ci.SOB_PEDIDO) & set(ci.DOMINIOS)
    assert ci._dominios('linha_vfx') == ['linha_vfx'] and ci._dominios('linha_vfx,vfx') == ['vfx', 'linha_vfx'], 'o vfx vem antes, em qualquer ordem'
    recusa('linha_vfx', ci._dominios, 'xis')
    with acervo('a/0'):
        assert 'linha_vfx' not in ci.cobertura(['a/0'])['dominios']


def teste_linha_vfx_espera_o_vfx_sem_marcar_falha():
    with acervo() as raiz:
        r = indexar(['a/0', 'b/0'], 'linha_vfx')
        assert r['esperam']['linha_vfx']['slots'] == 2 and 'vfx,linha_vfx' in r['esperam']['linha_vfx']['motivo'] and r['total_de_falhas'] == 0, r
        assert linhas(raiz, 'select * from acervo_estado') == [], 'marcada como falha, ela sobreviveria à chegada do vfx'
        k = ci.cobertura(['a/0', 'b/0'], dominios='linha_vfx')
        assert k['sob_pedido']['linha_vfx'] | dict(versao=0) == dict(versao=0, slots=2, indexados=0, desatualizados=0, faltam=2, sem_vfx_atual=2, usos=None, unicos=None, por_classe=None), k['sob_pedido']
        assert 'deformacao' not in k['dominios'] and _da_linha('a/0')[1]['estado'] == 'nao_indexado'
        r = indexar(['a/0', 'b/0'], 'linha_vfx,vfx')
        assert not r['esperam'] and r['total_de_falhas'] == 0 and r['feitos'] == dict(vfx=2, linha_vfx=2), r


def teste_linha_vfx_retoma_e_reaproveita_conteudo():
    with acervo('a/0', 'a/1') as raiz:
        assert indexar(['a/0'], 'linha_vfx')['feitos'] == dict(linha_vfx=1)
        r = indexar(['a/0', 'a/1'], 'linha_vfx')
        assert (r['prontos_antes'], r['pendentes_antes'], r['feitos']) == (1, 1, dict(linha_vfx=1)), r
        x = ci.cobertura(['a/0', 'a/1'], dominios='linha_vfx')['sob_pedido']['linha_vfx']
        assert x['indexados'] == 2 and x['usos'] == 2 * x['unicos'] == sum(x['por_classe'].values()), x
        assert x['unicos'] == linhas(raiz, 'select count(*) from lvfx_usos')[0][0], 'os dois slots partilham cada uso'


def teste_linha_vfx_refaz_quando_o_vfx_muda_de_versao():
    with acervo('a/0'):
        indexar(['a/0'], 'linha_vfx')
        with patch.object(av, 'VERSAO', 'ensaio/2'):
            assert indexar(['a/0'], 'linha_vfx')['esperam']['linha_vfx']['slots'] == 1, 'vfx de outra versão não serve de base'
        with patch.object(lv, 'VERSAO', 'ensaio/2'):
            assert ci.cobertura(['a/0'], dominios='linha_vfx')['sob_pedido']['linha_vfx']['desatualizados'] == 1
            assert indexar(['a/0'], 'linha_vfx')['feitos'] == dict(linha_vfx=1)


def teste_linha_vfx_no_relogio_do_acervo():
    with acervo('a/0'), ci._sessao(('movimento', 'linha_vfx')) as (db, _, modulos, faltas):
        assert not faltas, faltas
        slot = dict(ci._slot(db, 'a/0'))
        x, = ra._folhas(db, slot, dict(clipe='Run'))[0]

        def ver(a, b, **outro):
            rel, _, motivo = ra._relogio(modulos['movimento'], db, slot, x, dict(fase='clipe', inicio=a, fim=b))
            assert rel, motivo
            r, div = ci._no_relogio(db, 'linha_vfx', modulos['linha_vfx'], slot, rel | outro, {})
            return {u['sistema']: u for u in r['clipes'][0]['usos']['itens']}, div

        uso, div = ver(.2, .5)
        assert div == [] and uso['Poeira']['inicio']['quadro'] == POEIRA and uso['Poeira']['vinculo']['classe'] == 'confirmado', (div, uso)
        assert abs(uso['Poeira']['fim']['tarde'] - FIM_DA_POEIRA * 1000 / 30) < .1, ('a resposta curta dá o fim em ms', uso['Poeira']['fim'])
        uso, div = ver(.7, 1.)
        assert div == [] and 'Poeira' not in uso, (div, list(uso))
        for outro in (dict(fps=24.), dict(quadros_do_clipe=99), dict(anm='0' * 16)):
            assert ver(.2, .5, **outro)[1], ('relógio que não é o do efeito tem de divergir', outro)


def teste_linha_vfx_separa_provado_de_provavel():
    with acervo('a/0'):
        y = _da_linha('a/0', clipe='Spell1')[1]['clipes'][0]
        uso = {u['sistema']: u for u in y['usos']['itens']}
        assert uso['A_Q_Golpe']['vinculo']['classe'] == 'confirmado' and uso['A_Q_Golpe']['inicio']['quadro'] == 5, uso['A_Q_Golpe']
        solto = uso['A_Q_Solto']                                      # tem chave e nome de Q, e nenhum arquivo o dispara
        assert solto['vinculo']['classe'] == 'provavel' and 'inicio' not in solto and 'instante' in solto['desconhecidos'], solto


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
