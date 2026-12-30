"""/api/modelo: o que o navegador recebe para desenhar a cena sozinho. A prova real redesenha o payload com um rasterizador à parte e compara com a imagem da cena.

  .venv/bin/python -B -m testes.teste_visor_modelo
"""
import base64
import io
import json
import re
import sys
import threading
import time
import types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PIL import Image

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from forja import anatomia, visor as V, visor_modelo as m, visor_render as R                # noqa: E402
from forja.visor_projecao import _nucleo                                          # noqa: E402
from teste_visor import cena_boa, offline, pede, servidor                                            # noqa: E402
from teste_visor_render import com_jogo, medida                                   # noqa: E402

CAMPOS = {'versao', 'id', 'clipe', 'folha', 'total', 'quadros', 'vertices', 'ossos', 'posicoes', 'uv', 'indices', 'pesos', 'matrizes', 'texturas', 'grupos', 'visibilidade', 'avisos'}


def abre(r):
    """O payload de volta a arrays, conferindo tipo e tamanho."""
    json.dumps(r, allow_nan=False)
    assert CAMPOS <= r.keys() and r['versao'] == 1, r.keys()
    le = lambda s, t, *f: np.frombuffer(base64.b64decode(s, validate=True), t).reshape(f)
    n, b, q = r['vertices'], r['ossos'], len(r['quadros'])
    a = types.SimpleNamespace(pos=le(r['posicoes'], '<f4', n, 3), uv=le(r['uv'], '<f4', n, 2), ossos=le(r['indices'], '<u2', n, 4), pesos=le(r['pesos'], '<f4', n, 4), X=le(r['matrizes'], '<f4', q, b, 3, 4),
                              faces=[le(g['faces'], '<u4', -1, 3) for g in r['grupos']], textura=[g['textura'] for g in r['grupos']], tex=[])
    for url in r['texturas']:
        assert url.startswith('data:image/png;base64,')
        im = Image.open(io.BytesIO(base64.b64decode(url.partition(',')[2])))
        assert im.mode == 'RGBA'
        a.tex.append(np.asarray(im))
    assert a.ossos.max() < b and max(f.max() for f in a.faces) == n - 1 and set(a.textura) == set(range(len(a.tex)))
    assert all(np.isfinite(x).all() for x in (a.pos, a.uv, a.pesos, a.X)) and len(r['visibilidade']) == q and all(L == sorted(set(L)) and set(L) <= set(range(len(a.faces))) for L in r['visibilidade'])
    return a


def posa(a, i):
    x = np.einsum('nkab,nb->nka', a.X[i][a.ossos], np.c_[a.pos, np.ones(len(a.pos))])
    return (x * a.pesos[..., None]).sum(1)


# ------------------------------------------------------------------ boneco de mentira
def boneco():
    """Corpo opaco com alfa de brilho, capa cortada pelo alfa, arma que vai embora no quadro 1, peça escondida no 2 e vidro sem textura."""
    quadrado = np.array([[-.5, 0, 0], [.5, 0, 0], [.5, 0, 1], [-.5, 0, 1]])
    nomes = ['corpo', 'capa', 'arma', 'vidro']
    bind = np.concatenate([quadrado + [0, -.1 * k, 0] for k in range(4)])
    K = R._Corpo.__new__(R._Corpo)
    K.subs, K.bind, K.uv = nomes, bind, np.tile([[0., 1], [1, 1], [1, 0], [0, 0]], (4, 1))
    K.F = np.concatenate([np.array([[0, 1, 2], [0, 2, 3]]) + 4 * k for k in range(4)])
    K.M, K.reg = np.repeat(range(4), 2), np.zeros(8, int)
    ossos = np.repeat([0, 0, 1, 0], 4)[:, None] * [1, 0, 0, 0]
    K.pele = bind, ossos, np.tile([1., 0, 0, 0], (16, 1))
    sem_capa = R.copy.copy(K)
    fica = K.M != 1
    sem_capa.F, sem_capa.M, sem_capa.reg = K.F[fica], K.M[fica], K.reg[fica]
    W = np.tile(np.eye(4), (4, 3, 1, 1))
    W[1, 1, 0, 3], W[3, 2] = 500, np.nan                                          # a arma a 500 m; o osso 2, sem pele, inválido
    tex = np.zeros((8, 8, 4), np.uint8)
    tex[..., 0] = np.arange(8) * 30
    tex[:, :4, 3] = 255
    F = types.SimpleNamespace(cor_de=lambda a, s: ([], None) if s == 'vidro' else ([dict(corpo=1, arma=1, capa=2)[s]], dict(corte=False) if s != 'capa' else None))
    fonte = types.SimpleNamespace(tex=lambda k, lado=None, T={1: tex, 2: tex.copy()}: T[k])
    return K, tex, R._Aberto(ref=dict(id='x/0'), f=fonte, tintas=R._Texturas(fonte), F=F, a={}, E=types.SimpleNamespace(nomes=['bacia', 'mao', 'solto'], inv=np.eye(4), __len__=None), T=W, W=W, folha='Folha',
                             corpos={'tudo': K, 'sem capa': sem_capa, 'nada': None}, vistas=['tudo', 'tudo', 'sem capa', 'tudo'], avisos=['do clipe'])


def do_boneco(muda=lambda z: None):
    K, tex, z = boneco()
    z.E = type('E', (), dict(nomes=z.E.nomes, inv=z.E.inv, __len__=lambda s: 3))()
    muda(z)
    with patch.object(R, '_abrir', lambda i, c: z), patch.object(R, '_coluna', lambda E: [0]), patch.object(m, '_corpo', lambda z, todas=False: K):
        return m.modelo('x/0', 'Run'), tex


def teste_pecas_quadros_e_alfa():
    r, tex = do_boneco()
    a = abre(r)
    assert (r['id'], r['clipe'], r['folha'], r['total'], r['quadros'], r['vertices'], r['ossos']) == ('x/0', 'Run', 'Folha', 4, [0, 1, 2, 3], 12, 3)
    y = [round(float(a.pos[f[0, 0], 1]), 1) for f in a.faces]                     # qual peça é cada grupo
    vistos = [{y[g] for g in L} for L in r['visibilidade']]
    assert vistos == [{0, -.1, -.2}, {0, -.1}, {0, -.2}, {0, -.1, -.2}], vistos
    de = lambda p: a.tex[a.textura[y.index(p)]]
    assert a.textura[y.index(0)] == a.textura[y.index(-.2)] and len(a.tex) == 2, 'corpo e arma dividem a textura'
    assert (de(0)[..., 3] == 255).all() and (de(0)[..., :3] == tex[..., :3]).all(), 'alfa que não é corte tornaria o corpo transparente'
    assert (de(-.1) == tex).all(), 'a capa leva o alfa dela'
    assert not a.X[3, 2].any() and any('vidro' in x for x in r['avisos']) and 'do clipe' in r['avisos'], r['avisos']


def teste_clipe_longo_vai_inteiro_e_em_poucos_grupos():
    """O defeito de um quadro só some na amostra: vão todos, e o que se mexe em cada um é do próprio quadro. Face que encolhe a nada não parte a peça em grupos."""
    n = 130

    def alonga(z):
        z.T = z.W = np.tile(np.eye(4), (n, 3, 1, 1))
        z.W[:, 0, 2, 3] = np.arange(n) / 100                            # a bacia sobe 1 cm por quadro
        z.W[:, 1, :3, 3] = z.W[:, 0, :3, 3]
        z.W[40:, 1, :3, :3] *= np.linspace(1, 1e-4, n - 40)[:, None, None]
        z.W[90, 1, 0, 3] = 500                                          # a arma fora de cena num quadro só, que a amostra de 60 pularia
        z.vistas = ['sem capa' if q == 77 else 'tudo' for q in range(n)]
    r, _ = do_boneco(alonga)
    a = abre(r)
    assert r['quadros'] == list(range(n)) and len(a.X) == n and abs(a.X[77, 0, 2, 3] - .77) < 1e-6, 'a pose de cada quadro é a dele'
    rep = np.frombuffer(base64.b64decode(r['repouso']), '<f4').reshape(-1, 3)
    assert r['nomes'] == ['bacia', 'mao', 'solto'] and rep.shape == (3, 3) and np.allclose(a.X[77, 0] @ [*rep[0], 1], [0, 0, .77]), 'e diz onde cada osso fica, para a página girar sozinha'
    y = [round(float(a.pos[f[0, 0], 1]), 1) for f in a.faces]
    assert sorted(y) == [-.2, -.1, 0], f'um grupo por peça, e vieram {len(y)}'
    vistos = [{y[g] for g in L} for L in r['visibilidade']]
    assert vistos[77] == {0, -.2} and vistos[90] == {0, -.1} and all(v == {0, -.1, -.2} for q, v in enumerate(vistos) if q not in (77, 90)), 'cada peça some só no quadro em que some'


def teste_textura_e_da_skin_e_nao_do_clipe():
    """Trocar de clipe não relê nem recomprime textura nenhuma."""
    contas, desenha = [], m.cor.desenhar

    def conta(tintas, F, a, K):
        contas.append(1)
        return desenha(tintas, F, a, K)
    dono = lambda nome: lambda z: setattr(z, 'marca', (nome, 1))
    with patch.object(m, '_PINTURAS', m.OrderedDict()), patch.object(m.cor, 'desenhar', conta):
        um, _ = do_boneco(dono('x/0'))
        outro, _ = do_boneco(dono('x/0'))
        assert len(contas) == 1 and um['texturas'] == outro['texturas'] and um['avisos'] == outro['avisos'] and any('vidro' in x for x in outro['avisos']), (contas, outro['avisos'])
        do_boneco(dono('x/1'))
        assert len(contas) == 2, 'outra skin é outra pintura'
        do_boneco()
        do_boneco()
        assert len(contas) == 4 and len(m._PINTURAS) == 2, 'sem dono conhecido, nada fica guardado'


def teste_sem_nada_e_grande_demais():
    def recusa(diz, **k):
        try:
            do_boneco(**k)
        except ValueError as x:
            assert diz in str(x), x
        else:
            raise AssertionError('passou: ' + diz)
    recusa('com textura visível', muda=lambda z: z.corpos.update({'tudo': None, 'sem capa': None}))
    with patch.object(m, 'TETO', 100):
        recusa('o limite é')
    with patch.object(m, 'LADO_TEXTURA', 4):
        r, _ = do_boneco()
    assert all(t.shape == (4, 4, 4) for t in abre(r).tex) and any('reduzida 2 vezes' in x for x in r['avisos'])


# ------------------------------------------------------------------ a rota
def payload(**troca):
    return dict(versao=1, id='zed/0', clipe='RAW_Run', folha='RAW_Run', total=6, quadros=[0, 3], vertices=0, ossos=0, texturas=[], grupos=[dict(textura=0, faces='')], visibilidade=[[0], []], avisos=[]) | troca


def teste_rota_com_o_rigor_da_cena():
    rota, vezes = '/api/modelo?id=zed/0&clipe=Run', []

    def faz(*a):
        vezes.append(a)
        return payload()
    with servidor({('visor_modelo', 'modelo'): faz}) as s:
        codigo, r, h = pede(s, rota)
        assert codigo == 200 and r['clipe'] == 'Run' and 'RAW_Run' in r['avisos'][-1] and pede(s, rota.replace('Run', 'run'))[0] == 200 and vezes == [('zed/0', 'RAW_Run')], vezes
        assert "script-src 'self' 'wasm-unsafe-eval'" in h['Content-Security-Policy'] and "'unsafe-eval'" not in h['Content-Security-Policy']
        for caminho, codigo in ((rota + '&vista=jogo', 400), (rota + '&id=zed/0', 400), ('/api/modelo?id=zed/0', 400), ('/api/modelo?id=zed/99&clipe=Run', 404), ('/api/modelo?id=zed/0&clipe=Nada', 404), ('/api/modelo?id=../x&clipe=Run', 400)):
            assert pede(s, caminho)[0] == codigo, caminho
        assert pede(s, rota, Host='exemplo.com')[0] == 403 and pede(s, rota, Sec_Fetch_Site='cross-site')[0] == 403 and len(vezes) == 1
        (V.WEB / 'modelo.wasm').write_bytes(b'\0asm')
        assert pede(s, '/modelo.wasm')[1] == b'\0asm' and pede(s, '/modelo.wasm')[2]['Content-Type'] == 'application/wasm'
    for troca in (dict(visibilidade=[[0]]), dict(visibilidade=[[1], []]), dict(quadros=[0, 6])):
        with servidor({('visor_modelo', 'modelo'): lambda *a: payload(**troca)}) as s:
            assert pede(s, rota)[0] == 500 and not s.memoria.prontas, troca

    def cai(*a):
        raise ValueError('sem malha')
    with servidor({('visor_modelo', 'modelo'): cai}) as s:
        assert pede(s, rota)[:2] == (422, dict(erro='sem malha'))


# ------------------------------------------------------------------ a página com a malha dentro
def exporta(com_malha=True, pecas=None, wasm=b'\0asm\1', index='<!doctype html><html><head></head><body><script src="modelo.js"></script><script src="app.js"></script></body></html>', **k):
    with servidor({('visor_modelo', 'modelo'): lambda *a: payload()} | (pecas or {})), TemporaryDirectory() as d:
        (V.WEB / 'index.html').write_text(index)
        (V.WEB / 'modelo.js').write_text('var M=1')
        if wasm:
            (V.WEB / 'modelo.wasm').write_bytes(wasm)
        f = Path(d) / 'a.html'
        f.write_text('antiga')
        try:
            V.exportar(f, 'zed/0:Run', None, 'lateral,jogo', **(dict(com_malha=True) if com_malha else {}), **k)
            return f.read_text(), None
        except SystemExit as x:
            assert f.read_text() == 'antiga' and len(list(Path(d).iterdir())) == 1, 'a página antiga foi trocada ou sobrou arquivo'
            return None, str(x)


def teste_exportar_com_malha():
    t, _ = exporta()
    r = offline(t)
    assert base64.b64decode(r['/modelo.wasm']) == b'\0asm\1' and [k for k in r if 'modelo?' in k] == ['/api/modelo?id=zed/0&clipe=Run'] and r['/api/modelo?id=zed/0&clipe=Run']['clipe'] == 'Run'
    assert sum('/api/cena' in k for k in r) == 2 and t.count("script-src 'unsafe-inline' 'wasm-unsafe-eval';") == 1
    t, _ = exporta(com_malha=False)
    assert 'wasm' not in t and 'api/modelo' not in t, 'sem a opção, a página é a de antes'


def teste_exportar_com_malha_recusa_sem_gravar():
    def cai(*a):
        raise ValueError('sem malha')
    for diz, k in (('modelo.wasm válido', dict(wasm=None)), ('modelo.wasm válido', dict(wasm=b'<html>')), ('carregue modelo.js', dict(index='<html><head></head><body><script src="app.js"></script></body></html>')), ('sem malha', dict(pecas={('visor_modelo', 'modelo'): cai}))):
        t, erro = exporta(**k)
        assert t is None and 'nada foi gravado' in erro and diz in erro, erro
    with patch.object(V, 'PAGINA_MAX', 900):
        assert 'passaria de' in exporta(pecas={('visor_modelo', 'modelo'): lambda *a: payload(posicoes='A' * 900)})[1]


def teste_opcao_so_com_exportar():
    vistos = []
    a = dict(exportar=None, amostra=None, vista=None, vistas=None, porta=1, sem_abrir=True)
    try:
        V._visualizar(types.SimpleNamespace(**a, com_malha=True), [])
    except SystemExit as x:
        assert '--com-malha' in str(x)
    else:
        raise AssertionError('--com-malha sem --exportar passou')
    with patch.object(V, 'exportar', lambda *a, **k: vistos.append(k)):
        V._visualizar(types.SimpleNamespace(**a | dict(exportar='x.html')), [])
        V._visualizar(types.SimpleNamespace(**a | dict(exportar='x.html'), com_malha=True), [])
    assert vistos == [dict(com_malha=False), dict(com_malha=True)], vistos


# ------------------------------------------------------------------ a prévia
def teste_rota_da_previa():
    rota = '/api/previa?id=zed/0&clipe=Run&vista=lateral'
    boa = {k: x for k, x in cena_boa().items() if k != 'imagens'} | dict(caixa=[.1, .1, .9, .96], foco=[.3, .1, .6, .96], projecao=dict(desloca=[[0, 0]] * 2))
    with servidor({('visor_render', 'previa'): lambda *a: boa}) as s:
        codigo, r, _ = pede(s, rota)
        c = pede(s, rota.replace('previa', 'cena'))[1]
        assert codigo == 200 and 'imagens' not in r and r['caixa'] == boa['caixa'] and {k: x for k, x in c.items() if k != 'imagens'} == {k: x for k, x in r.items() if k not in ('caixa', 'foco', 'projecao')}
        assert len(s.memoria.prontas) == 2, 'prévia e cena não dividem a mesma resposta'
        for caminho, codigo in ((rota.replace('lateral', 'teto'), 400), ('/api/previa?id=zed/0&clipe=Run', 400), (rota.replace('Run', 'Nada'), 404)):
            assert pede(s, caminho)[0] == codigo, caminho
    for troca in (dict(caixa=[0, 0, 1]), dict(caixa=[0, 0, 1, None]), dict(foco=[0, 0]), dict(eixos=[]), dict(projecao=dict(desloca=[]))):
        with servidor({('visor_render', 'previa'): lambda *a: boa | troca}) as s:
            assert pede(s, rota)[0] == 500 and not s.memoria.prontas, troca


def teste_previa_e_modelo_nao_esperam_a_cena():
    """Com os dois trabalhadores presos em cenas e a fila delas cheia, o que é leve responde."""
    solta, presas = threading.Event(), [threading.Event(), threading.Event()]

    def cena(i, c, vista, **k):
        presas[vista == 'jogo'].set()
        solta.wait(10)
        return cena_boa()
    boa = {k: x for k, x in cena_boa().items() if k != 'imagens'} | dict(caixa=[0, 0, 1, 1], foco=[0, 0, 1, 1], projecao=dict(desloca=[[0, 0]] * 2))
    with servidor({('visor_render', 'cena'): cena, ('visor_render', 'previa'): lambda *a: boa, ('visor_modelo', 'modelo'): lambda *a: payload()}, fila=2, espera=5) as s:
        L = [threading.Thread(target=pede, args=(s, f'/api/cena?id=zed/0&clipe=Run&vista={v}')) for v in ('lateral', 'jogo')]
        try:
            [x.start() for x in L]
            assert all(x.wait(5) for x in presas)
            assert pede(s, '/api/previa?id=zed/0&clipe=Run&vista=topo')[0] == pede(s, '/api/modelo?id=zed/0&clipe=Run')[0] == 200
            assert pede(s, '/api/cena?id=zed/0&clipe=Run&vista=topo')[0] == 503, 'a fila das cenas continua com limite'
        finally:
            solta.set()
            [x.join() for x in L]


@com_jogo
def teste_modelo_nao_usa_a_trava_do_desenho():
    r = []
    with R._DESENHA:
        f = threading.Thread(target=lambda: r.append(m.modelo('zed/0', 'RAW_Run')), daemon=True)
        f.start()
        f.join(90)
    assert r, 'o modelo esperou a cena'


def teste_texturas_uma_por_vez():
    dentro, pior = [0], [0]

    def tex(x, lado):
        dentro[0] += 1
        pior[0] = max(pior[0], dentro[0])
        time.sleep(.002)
        dentro[0] -= 1
        return x, lado
    t = R._Texturas(types.SimpleNamespace(tex=tex))
    with ThreadPoolExecutor(4) as ex:
        assert list(ex.map(t.tex, range(12))) == [(i, None) for i in range(12)] and pior == [1]


@com_jogo
def teste_foco_e_so_do_corpo():
    """No Spell1 do Viego a espada estica a cena de lado; o foco fica com o corpo, e nunca sai da caixa."""
    for ident, clipe, menor in (('viego/0', 'Spell1', .7), ('zed/0', 'RAW_Run', 1.01)):
        z = R._abrir(ident, clipe)
        q = R._amostrados(len(z.T))
        for vista in R.VISTAS:
            e = R._enquadrar(z, q, vista, R.PX)
            a, f = np.reshape(e.caixa, (2, 2)), np.reshape(e.foco, (2, 2))
            assert (f[0] >= a[0] - 1e-9).all() and (f[1] <= a[1] + 1e-9).all() and (f[1] > f[0]).all(), (ident, vista)
            juntas = np.array([e.geometria['juntas'][z.E.nomes[i]] for i in _nucleo(z.E) if None not in e.geometria['juntas'][z.E.nomes[i]]])
            assert len(juntas) and (juntas >= f[0]).all() and (juntas <= f[1]).all(), (ident, vista, 'junta do corpo fora do foco')
            if vista == 'lateral':
                assert (f[1] - f[0]).max() < menor * (a[1] - a[0]).max(), (ident, vista)
    with patch.object(anatomia, 'partes', lambda E: dict(quadril=None, cabeca=3)):
        e = R._enquadrar(z, q, 'jogo', R.PX)
        assert e.foco == e.caixa, 'rig sem corpo reconhecido: o foco é a caixa'


# ------------------------------------------------------------------ prévia ao vivo
def teste_rotas_ao_vivo():
    ficha = dict(id='mod-vivo0a1b2c-zed/0', nome='Meu Zed', campeao='Zed', slot=0, pacote=True, base='zed/0')
    estado = dict(nome='meu_zed', titulo='Meu Zed', revisao='0a1b2c', estado='pronto', aviso='', skin=ficha, alterado='textura', clipe='Run', texturas=[dict(id='t1', nome='corpo')], efeitos=[dict(id='e1', nome='Q')])
    vezes, png = [], b'\x89PNG\r\n\x1a\nresto'

    def faz(nome, r):
        def f(*a):
            vezes.append((nome, *a))
            if a and a[-1] == 'some':
                raise ValueError('esta revisão já mudou')
            return r
        return f
    pecas = {('visor_vivo', 'projetos'): faz('projetos', dict(projetos=[dict(nome='meu_zed', titulo='Meu Zed')])), ('visor_vivo', 'estado'): faz('estado', estado), ('visor_vivo', 'textura'): faz('textura', png),
             ('visor_vivo', 'efeito'): faz('efeito', dict(quadros=['data:image/webp;base64,AA=='], fps=30, avisos=[])), ('visor_pacote', 'obter'): lambda i: types.SimpleNamespace(ficha=ficha) if i == ficha['id'] else None,
             ('visor_render', 'clipes_pacote'): lambda i: dict(Run=dict(nome='Run', acao='corrida', toca='Run_Base')), ('visor_modelo', 'modelo'): lambda i, c: payload(id=i, clipe=c)}
    with servidor(pecas) as s:
        assert pede(s, '/api/vivo')[1] == dict(projetos=[dict(nome='meu_zed', titulo='Meu Zed')])
        r = [pede(s, '/api/vivo?projeto=meu_zed')[1] for _ in range(2)]
        assert r == [estado] * 2 and vezes.count(('estado', 'meu_zed')) == 2 and not s.memoria.prontas, 'o estado não fica guardado'
        q = '?projeto=meu_zed&revisao=0a1b2c&id='
        codigo, corpo, h = pede(s, '/api/vivo/textura' + q + 't1')
        assert codigo == 200 and corpo == png and h['Content-Type'] == 'image/png' and h['Cache-Control'] == 'no-store'
        assert pede(s, '/api/vivo/efeito' + q + 'e1')[1]['fps'] == pede(s, '/api/vivo/efeito' + q + 'e1')[1]['fps'] == 30 and vezes.count(('efeito', 'meu_zed', '0a1b2c', 'e1')) == 1
        assert pede(s, '/api/vivo/textura' + q + 'some')[:2] == (422, dict(erro='esta revisão já mudou')) and pede(s, '/api/vivo/efeito' + q + 'some')[0] == 422
        assert pede(s, f'/api/clipes?id={ficha["id"]}')[1]['clipes'][0]['nome'] == 'Run' and pede(s, f'/api/modelo?id={ficha["id"]}&clipe=Run')[1]['id'] == ficha['id'], 'a skin ao vivo serve nas rotas normais'
        assert pede(s, '/api/clipes?id=mod-vivo999999-zed/0')[0] == 404
        n = len(vezes)
        for caminho in ('/api/vivo?projeto=../x', '/api/vivo?projeto=a/b', '/api/vivo?projeto=.git', '/api/vivo?projeto=a%5Cb', '/api/vivo?projeto=a%00', '/api/vivo?projeto=', '/api/vivo?x=1', '/api/vivo/textura' + q + '../a.png', '/api/vivo/textura' + q + '%2Fetc%2Fpasswd', '/api/vivo/textura?projeto=meu_zed&id=t1', '/api/vivo/efeito' + q + 'e1&id=e2'):
            assert pede(s, caminho)[0] == 400, caminho
        assert pede(s, '/api/vivo', Host='exemplo.com')[0] == 403 and pede(s, '/api/vivo', 'POST')[0] == 501 and len(vezes) == n
    for troca, diz in ((dict(estado='talvez'), 500), (dict(alterado='som'), 500), (dict(skin=dict(id='zed/0')), 500), (dict(skin=None), 200), (dict(alterado=None), 200), (dict(alterado=None, skin=None, clipe=None, revisao='', estado='erro', aviso='skin.toml não abre'), 200)):
        with servidor(pecas | {('visor_vivo', 'estado'): lambda p: estado | troca}) as s:
            assert pede(s, '/api/vivo?projeto=meu_zed')[0] == diz, troca
    vezes.clear()
    with servidor(pecas) as s:
        assert pede(s, '/api/vivo?projeto=Zed%20Simbi%C3%B3tico%20v1.7')[0] == 200 and vezes == [('estado', 'Zed Simbiótico v1.7')], 'espaço e acento valem no nome da pasta'
    with servidor({('visor_vivo', 'projetos'): lambda: dict(projetos=[]), ('visor_vivo', 'textura'): lambda *a: b'<svg>'}) as s:
        r = pede(s, '/api/vivo')[1]
        assert r['projetos'] == [] and 'iniciar' in r['aviso'] and pede(s, '/api/vivo/textura' + q + 't1')[0] == 500


@com_jogo
def teste_previa_e_a_cena_sem_as_imagens():
    """Tudo o que a prévia diz é igual ao da cena, a caixa fecha a silhueta, e nenhum pixel é desenhado."""
    with medida():
        for vista in ('jogo', 'lateral'):
            with patch.object(R.cor, 'desenhar', side_effect=AssertionError('a prévia desenhou')):
                p = R.previa('zed/0', 'RAW_Run', vista)
            c = R.cena('zed/0', 'RAW_Run', vista)
            assert c.keys() - p.keys() == {'imagens', 'contornos'} and p.keys() <= c.keys()
            assert all(p[k] == c[k] for k in p if k not in ('metricas', 'avisos')) and p['metricas'] == c['metricas'][:len(p['metricas'])] and set(p['avisos']) <= set(c['avisos'])
            tela = np.any([np.asarray(Image.open(io.BytesIO(base64.b64decode(x.partition(',')[2]))))[..., 3] > 127 for x in c['imagens']], 0)
            y, x = np.nonzero(tela)
            borda = np.array([x.min(), y.min(), x.max() + 1, y.max() + 1]) / R.PX
            assert np.abs(borda - p['caixa']).max() < .012, (vista, borda, p['caixa'])


@com_jogo
def teste_pose_guardada_nao_muda_o_resultado():
    z = R._abrir('zed/0', 'RAW_Run')
    q, col = R._amostrados(len(z.T)), R._coluna(z.E)
    z.posado = None
    a, b = R._posar(z, q, col), R._posar(z, q, col)
    assert z.posado and all(x is y and (v == w).all() for (x, v), (y, w) in zip(a, b)) and len(R._posar(z, q[:3], col)) == 3
    z.posado = None
    with patch.object(R, 'GUARDA_POSE', 0):
        R._posar(z, q, col)
        assert z.posado is None


# ------------------------------------------------------------------ contra a imagem da cena
def desenha(a, r, projecao, i, px):
    """Rasterizador só da prova: não usa nada de `cor`. Um ponto por pixel, sem suavizar."""
    M = np.array(projecao['matriz'])
    P = posa(a, i)
    t = (np.c_[P, np.ones(len(P))] @ M.T + projecao['desloca'][i]) * px
    z = P @ np.cross(M[0, :3], -M[1, :3])                                         # para a câmera
    im, fundo = np.zeros((px, px, 4)), np.full((px, px), -np.inf)
    for g in r['visibilidade'][i]:
        T = a.tex[a.textura[g]]
        for f in a.faces[g]:
            p = t[f]
            u, v = p[1] - p[0], p[2] - p[0]
            d = u[0] * v[1] - u[1] * v[0]
            if d >= 0:
                continue
            lo, hi = np.ceil(p.min(0) - .5).astype(int), np.floor(p.max(0) - .5).astype(int)
            y, x = np.mgrid[lo[1]:hi[1] + 1, lo[0]:hi[0] + 1]
            q = np.stack([x + .5, y + .5], -1) - p[0]
            b, c = (q[..., 0] * v[1] - q[..., 1] * v[0]) / d, (u[0] * q[..., 1] - u[1] * q[..., 0]) / d
            dentro = (b >= 0) & (c >= 0) & (b + c <= 1)
            y, x, w = y[dentro], x[dentro], np.stack([1 - b - c, b, c], -1)[dentro]
            uv, zz = w @ a.uv[f] % 1, w @ z[f]
            cor = T[(uv[:, 1] * T.shape[0]).astype(int) % T.shape[0], (uv[:, 0] * T.shape[1]).astype(int) % T.shape[1]]
            ok = (zz > fundo[y, x]) & (cor[:, 3] >= 255 * m.CORTE)
            fundo[y[ok], x[ok]], im[y[ok], x[ok], :3], im[y[ok], x[ok], 3] = zz[ok], cor[ok, :3], 255
    return im


def compara(ident, clipe, vistas, quais):
    r = m.modelo(ident, clipe)
    a = abre(r)
    piores = []
    with medida():
        for vista in vistas:
            c = R.cena(ident, clipe, vista)
            assert (c['quadros'], c['total'], c['folha']) == (r['quadros'], r['total'], r['folha'])
            for i in quais:
                dela = np.asarray(Image.open(io.BytesIO(base64.b64decode(c['imagens'][i].partition(',')[2])))).astype(float)
                minha = desenha(a, r, c['projecao'], i, R.PX)
                A, B = dela[..., 3] > 127, minha[..., 3] > 0
                cor = np.abs(dela[..., :3] - minha[..., :3])[A & B].mean()
                piores.append(((A & B).sum() / (A | B).sum(), cor))
                assert piores[-1][0] > .96 and cor < 16, (ident, clipe, vista, i, piores[-1])
    return r, a, piores


@com_jogo
def teste_zed_run_igual_a_cena():
    r, a, piores = compara('zed/0', 'RAW_Run', ('jogo', 'lateral'), (0, 11))
    z = R._abrir('zed/0', 'RAW_Run')
    assert r['ossos'] == len(z.E) and a.X.shape[0] == len(r['quadros']) and np.allclose(a.X, (z.W[r['quadros']] @ z.E.inv)[:, :, :3], atol=1e-5)
    assert not re.search('webp', ' '.join(x[:30] for x in r['texturas'])), 'esta rota não desenha'


if __name__ == '__main__':
    from teste_base import uma
    ruins = [n for n, f in list(globals().items()) if n.startswith('teste_') and callable(f) and uma(n[6:], f).startswith('REPROVADO')]
    sys.exit(bool(ruins))
