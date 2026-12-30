"""Servidor do visualizador com catálogo e peças de mentira: HTTP de verdade por um par de soquetes, sem abrir porta, jogo, base nem navegador. Rode python -B -m testes.teste_visor."""
import argparse
import http.client
import io
import json
import math
import os
import re
import socket
import sqlite3
import threading
import time
import unicodedata
from contextlib import contextmanager, nullcontext, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, quote, urlsplit

from forja import visor as V, visor_cache, visor_catalogo

FICHAS = {'zed/0': dict(id='zed/0', campeao='Zed', nome='Zed', slot=0, croma=False, forma=False, grafo='zed/0')}
CLIPES = {'Run': dict(nome='Run', acao='corrida', toca='RAW_Run'), 'Spell1': dict(nome='Spell1', acao='habilidade', toca='Spell1')}
TOTAL = 6


def serie(i, valores=None):
    return dict(id=i, nome=i, grupo='dorso', unidade='graus', valores=[1.] * TOTAL if valores is None else valores)


def cena_boa(**troca):
    return dict(id='zed/0', nome='x', clipe='RAW_Run', fps=30, total=TOTAL, vista='lateral', quadros=[0, 3], imagens=['data:image/png;base64,AA=='] * 2, eixos=[[[.5, .5], [.5, .4]]] * 2,
                metricas=[serie('quadril'), serie('maximo'), serie('agora', [math.nan] + [2.] * 5), serie('arco'), serie('tronco')], eventos=[], avisos=[]) | troca


def extra(*metricas, folha='RAW_Run', total=TOTAL, eventos=((1, 1),), avisos=()):
    return lambda *a: dict(total=total, folha=folha, metricas=list(metricas), eventos=[dict(nome='som', inicio=i, fim=f) for i, f in eventos], avisos=list(avisos))


@contextmanager
def servidor(pecas=None, **memoria):
    pecas = {('visor_render', 'cena'): lambda *a: cena_boa(), ('visor_render', 'detalhe'): extra(serie('a')),
             ('visor_acervo', 'detalhe'): extra(serie('a'), serie('b'), avisos=['lacuna']), ('visor_pacote', 'fichas'): lambda: []} | (pecas or {})
    with TemporaryDirectory() as d, patch.object(V, '_skins', lambda: (FICHAS, '1.1', [])), patch.object(V, '_clipes', lambda g: CLIPES), patch.object(V, '_peca', lambda m, f, *a, **k: pecas[m, f](*a, **k)), patch.object(V, 'WEB', Path(d) / 'web'):
        V.WEB.mkdir()
        (V.WEB / 'index.html').write_text('<h1>oi</h1>')
        (V.WEB / 'app.js').write_text('1')
        (Path(d) / 'segredo.js').write_text('segredo')
        (V.WEB / 'atalho.js').symlink_to(Path(d) / 'segredo.js')
        with V.Servidor(0, V.Memoria(**memoria), abrir=False) as s:
            s.server_port = 8765
            yield s


def pede(s, caminho, metodo='GET', corpo=None, **cabecalhos):
    c = http.client.HTTPConnection('127.0.0.1', s.server_port, timeout=10)
    c.sock, outro = socket.socketpair()
    c.sock.settimeout(10)
    s.process_request(outro, ('127.0.0.1', 1))
    try:
        c.request(metodo, caminho, corpo, headers={k.replace('_', '-'): v for k, v in cabecalhos.items()})
        r = c.getresponse()
        corpo = r.read()
        return r.status, json.loads(corpo) if 'json' in r.headers['Content-Type'] and corpo else corpo, r.headers
    finally:
        c.close()


CENA = '/api/cena?id=zed/0&clipe=Run&vista=lateral'


def teste_contrato_das_quatro_rotas():
    with servidor() as s:
        assert s.server_address[0] == '127.0.0.1'
        r = pede(s, '/api/catalogo')[1]
        assert r['patch'] == '1.1' and {k: r['skins'][0][k] for k in ('id', 'campeao', 'nome', 'slot')} == dict(id='zed/0', campeao='Zed', nome='Zed', slot=0) and 'grafo' not in r['skins'][0]
        assert pede(s, '/api/clipes?id=zed/0')[1]['clipes'][0] == CLIPES['Run']
        codigo, r, _ = pede(s, CENA)
        assert codigo == 200 and [x['id'] for x in r['metricas']] == ['tronco', 'arco', 'agora', 'maximo', 'quadril'], r
        assert r['metricas'][2]['valores'][0] is None and r['clipe'] == 'Run' and r['nome'] == 'Zed' and 'RAW_Run' in r['avisos'][-1]
        r = pede(s, '/api/detalhe?id=zed/0&clipe=Run')[1]
        assert [x['id'] for x in r['metricas']] == ['a', 'b'] and len(r['eventos']) == 1 and r['avisos'] == ['Run é composto no jogo. Aqui toca RAW_Run', 'lacuna'] and (r['total'], r['folha']) == (TOTAL, 'RAW_Run'), r


def teste_pedido_errado_diz_o_motivo_em_json():
    with servidor() as s:
        for caminho, codigo in (('/api/cena?id=zed/0&clipe=Run&vista=teto', 400), ('/api/cena?id=zed/0&clipe=Run', 400), (CENA + '&id=zed/0', 400), (CENA + '&outro=1', 400), ('/api/clipes?id=../../etc', 400), ('/api/clipes?id=ZED/0', 400),
                                ('/api/clipes?id=zed/99', 404), ('/api/cena?id=zed/0&clipe=Nada&vista=jogo', 404), ('/api/clipes', 400), ('/api/clipes?id=', 400), ('/api/catalogo?x=1', 400), ('/api/nada', 404)):
            r = pede(s, caminho)
            assert r[0] == codigo and isinstance(r[1]['erro'], str) and r[1]['erro'], (caminho, r[:2])
        assert not s.memoria.prontas


def teste_so_os_arquivos_da_pagina():
    with servidor() as s:
        assert pede(s, '/')[1] == b'<h1>oi</h1>' and pede(s, '/app.js')[2]['Content-Type'].startswith('text/javascript')
        for caminho in ('/../segredo.js', '/%2e%2e/segredo.js', '/..%2fsegredo.js', '//segredo.js', '/atalho.js', '/.env', '/visor.py', '/web/', '/app.js/', '/app.js%00.css'):
            r = pede(s, caminho)
            assert r[0] == 404 and 'segredo' not in str(r[1]), (caminho, r[:2])


def teste_so_esta_maquina_e_so_leitura():
    with servidor() as s:
        assert pede(s, '/', Host='exemplo.com')[0] == 403 and pede(s, CENA, Sec_Fetch_Site='cross-site')[0] == 403
        assert pede(s, '/', Host=f'localhost:{s.server_port}')[0] == 200
        for metodo in ('POST', 'PUT', 'DELETE', 'OPTIONS'):
            r = pede(s, CENA, metodo)
            assert r[0] == 501 and r[1]['erro'], (metodo, r[:2])
        r = pede(s, '/', 'HEAD')
        assert r[0] == 200 and r[1] == b'' and "default-src 'self'" in r[2]['Content-Security-Policy'] and r[2]['Access-Control-Allow-Origin'] is None


def teste_pedidos_iguais_fazem_uma_conta():
    feitas = []

    def lenta(*a):
        feitas.append(a)
        time.sleep(.2)
        return cena_boa()
    with servidor({('visor_render', 'cena'): lenta}) as s:
        L = [threading.Thread(target=pede, args=(s, CENA)) for _ in range(6)]
        for x in L:
            x.start()
        for x in L:
            x.join()
        assert pede(s, CENA)[0] == 200 and feitas == [('zed/0', 'RAW_Run', 'lateral')], feitas


def teste_erro_nao_fica_guardado():
    vezes = []

    def falha(*a):
        vezes.append(a)
        if len(vezes) == 1:
            raise SystemExit('sem o jogo')
        if len(vezes) == 2:
            raise ValueError('clipe sem ossos')
        return cena_boa()
    with servidor({('visor_render', 'cena'): falha}) as s:
        assert pede(s, CENA)[:2] == (500, dict(erro='sem o jogo')) and pede(s, CENA)[:2] == (422, dict(erro='clipe sem ossos')) and pede(s, CENA)[0] == 200


def teste_demora_e_fila_tem_limite():
    solta = threading.Event()

    def presa(*a):
        solta.wait(5)
        return cena_boa()
    with servidor({('visor_render', 'cena'): presa}, espera=.05, fila=1) as s:
        try:
            assert pede(s, CENA)[0] == 504 and pede(s, CENA.replace('lateral', 'jogo'))[0] == 503
        finally:
            solta.set()
        s.memoria.espera = 5
        assert pede(s, CENA)[0] == 200


def teste_memoria_tem_teto():
    m = V.Memoria(teto=25)
    for i in range(4):
        m.pegar(i, lambda: 'x' * 8)                                     # 10 bytes cada
    assert list(m.prontas) == [2, 3] and m.bytes == 20 and m.pegar('grande', lambda: 'x' * 90) and 'grande' not in m.prontas
    m.equipe.shutdown()


def teste_memoria_sozinha_nao_sabe_de_http():
    """`visor_cache` diz fila cheia e demora com exceções dela; `visor.Memoria` as traduz em 503 e 504, com o mesmo texto."""
    for M, cheia, lenta in ((visor_cache.Memoria, visor_cache.Ocupada, visor_cache.Demorada), (V.Memoria, V.Erro, V.Erro)):
        m, solta = M(fila=1, juntos=1, espera=.05), threading.Event()
        try:
            for chave, tipo, codigo, diz in (('a', lenta, 504, 'ainda calculando'), ('b', cheia, 503, 'muitas cenas na fila')):
                try:
                    m.pegar(chave, lambda: solta.wait(5))
                    raise AssertionError('não esperou')
                except tipo as x:
                    assert type(x) is tipo and diz in str(x) and getattr(x, 'codigo', codigo) == codigo, x
            assert m.pegar('c', lambda: 1, leve=True) == b'1', 'o que é leve não espera a fila das cenas'
        finally:
            solta.set()
            m.fechar()


def teste_cena_fora_de_sincronia_nao_passa():
    with servidor({('visor_render', 'cena'): lambda *a: cena_boa(metricas=[serie('tronco'), serie('curta', [1.])])}) as s:
        r = pede(s, CENA)[1]
        assert [x['id'] for x in r['metricas']] == ['tronco'] and any('curta' in x for x in r['avisos']) and any('arco, agora, maximo' in x for x in r['avisos']), r['avisos']
    with servidor({('visor_render', 'cena'): lambda *a: cena_boa(imagens=[])}) as s:
        assert pede(s, CENA)[0] == 500


def teste_detalhe_com_uma_fonte_so():
    def cai(*a):
        raise RuntimeError('sem acervo')
    with servidor({('visor_acervo', 'detalhe'): cai}) as s:
        r = pede(s, '/api/detalhe?id=zed/0&clipe=Run')
        assert r[0] == 200 and [x['id'] for x in r[1]['metricas']] == ['a'] and 'sem acervo' in r[1]['avisos'][-1], r[:2]
    with servidor({('visor_acervo', 'detalhe'): cai, ('visor_render', 'detalhe'): cai}) as s:
        assert pede(s, '/api/detalhe?id=zed/0&clipe=Run')[0] == 503


def teste_porta_negada_explica():
    a = SimpleNamespace(porta=8765, sem_abrir=True, exportar=None, amostra=None, fantome=None, base=None, vista=None, vistas=None)
    with patch.object(V, '_sem_rede', lambda: None), patch.object(V, '_peca', lambda *a: None), patch.object(V.Servidor, 'server_bind', side_effect=PermissionError('negado')):
        try:
            V.visualizar(a)
            raise AssertionError('seguiu sem porta')
        except SystemExit as x:
            assert 'negado' in x.code and '--porta 8766' in x.code, x.code


NOME = 'Zed Simbiótico & cia #2'
TELA = '?vivo=Zed%20Simbi%C3%B3tico%20%26%20cia%20%232'


@contextmanager
def ao_vivo(atende=None, nomes=(NOME, 'outro')):
    """O comando sem navegador, sem porta de verdade e sem projeto real. -> (chama, o que abriu, portas pedidas ao sistema)

    `atende`: o Servidor de mentira que já está na porta; None deixa a porta livre."""
    abriu, portas = [], []

    class Conexao(http.client.HTTPConnection):
        def connect(self):
            assert self.host == '127.0.0.1'
            if atende is None:
                raise ConnectionRefusedError
            if isinstance(atende, Exception):
                raise atende
            self.sock, outro = socket.socketpair()
            self.sock.settimeout(5)
            atende.server_port = self.port
            atende.process_request(outro, ('127.0.0.1', 1))

    class Novo(V.Servidor):
        def __init__(self, porta):
            portas.append(porta)
            super().__init__(porta, abrir=False)
            self.server_port = porta

        def serve_forever(self):
            raise KeyboardInterrupt

    def peca(modulo, funcao, *a):
        return dict(projetos=[dict(nome=n, titulo=n) for n in nomes], aviso='' if nomes else 'Nenhum projeto. Crie um') if funcao == 'projetos' else None

    def chama(*argumentos):
        p = argparse.ArgumentParser()
        V.registrar(lambda nome, faz, ajuda, *opcoes, **k: [p.add_argument(n, **o) for n, o in opcoes])
        saida = io.StringIO()
        with redirect_stdout(saida):
            V.visualizar(p.parse_args(argumentos))
        return saida.getvalue()
    vivo = patch.object(V, '_peca', peca) if atende is None or isinstance(atende, Exception) else nullcontext()
    with patch.object(V, '_sem_rede', lambda: None), patch.object(V, 'Servidor', Novo), patch.object(V.webbrowser, 'open', abriu.append), patch.object(V.http.client, 'HTTPConnection', Conexao), vivo:
        yield chama, abriu, portas


def teste_servidor_devolve_a_memoria_solta():
    """No macOS o visor se troca por ele mesmo, uma vez, com o alocador que devolve bloco grande solto. Sem isso ficava com mais de 1 GB parado."""
    trocas, comando = [], ['/x/python', '-m', 'forja', 'visualizar', '--porta', '9']
    for sistema, argv, amb, certo in (('darwin', comando, {}, 1), ('darwin', comando, dict(MallocLargeCache='0'), 0), ('linux', comando, {}, 0), ('darwin', ['/x/python', '-m', 'forja', 'testar'], {}, 0), ('darwin', ['/x/python', 't.py', 'visor'], {}, 0)):
        trocas.clear()
        with patch.object(V.sys, 'platform', sistema), patch.object(V.sys, 'orig_argv', argv), patch.dict(V.os.environ, amb, clear=True), patch.object(V.os, 'execve', lambda *a: trocas.append(a)):
            V._sem_sobra()
        assert len(trocas) == certo, (sistema, argv, amb)
        assert all(t[1] == argv and t[2]['MallocLargeCache'] == '0' and t[2]['MallocSpaceEfficient'] == '1' for t in trocas)


def teste_cameras_do_texto_copiado_sao_as_da_folha():
    """O botão de copiar escolhe a câmera de ./f folha pela direção: as duas listas têm de ser a mesma."""
    from forja import imagens
    achados = (V.WEB / 'achados.js').read_text(encoding='utf8')
    linha = re.search(r'const FOLHA = \{(.*?)\};', achados)[1]
    folha = {k: tuple(float(x) for x in v.split(',')) for k, v in re.findall(r'(\w+): \[([^\]]*)\]', linha)}
    assert folha == {k: tuple(map(float, x)) for k, x in imagens.VISTAS.items()}, folha


def teste_ao_vivo_abre_servidor_novo():
    with ao_vivo() as (chama, abriu, portas):
        t = chama('--ao-vivo', NOME, '--porta', '9001')
        assert f'http://127.0.0.1:9001/{TELA}  (Ctrl+C' in t and abriu == [f'http://127.0.0.1:9001/{TELA}'] and portas == [9001], (t, abriu)
        assert parse_qs(urlsplit(abriu[0]).query) == dict(vivo=[NOME]), 'a página lê o nome exato'
        t = chama('--ao-vivo', NOME, '--porta', '9001', '--sem-abrir')
        assert TELA in t and len(abriu) == 1, 'com --sem-abrir só imprime o link'
        t = chama('--porta', '9002')
        assert t == 'visualizador em http://127.0.0.1:9002/  (Ctrl+C encerra)\n\n' and abriu[-1] == 'http://127.0.0.1:9002/', 'sem a opção, nada muda'
    with ao_vivo(nomes=(unicodedata.normalize('NFD', NOME),)) as (chama, abriu, _):
        chama('--ao-vivo', NOME, '--porta', '9001')
        assert parse_qs(urlsplit(abriu[0]).query)['vivo'] == [unicodedata.normalize('NFD', NOME)], 'vale o nome como está no disco'


def teste_ao_vivo_usa_o_visor_ja_aberto():
    pecas = {('visor_vivo', 'projetos'): lambda: dict(projetos=[dict(nome=NOME, titulo='x')], aviso=''), ('visor_pacote', 'limpar'): lambda: None}
    with servidor(pecas) as s, ao_vivo(s) as (chama, abriu, portas):
        t = chama('--ao-vivo', NOME, '--porta', '9001', '--sem-abrir')
        assert f'http://127.0.0.1:9001/{TELA}' in t and 'já estava aberto' in t and not abriu and not portas, 'usa o que está aberto e não abre outro'
        chama('--ao-vivo', NOME, '--porta', '9001')
        assert abriu == [f'http://127.0.0.1:9001/{TELA}'] and not portas
        s.server_port = 9001
        assert pede(s, '/' + TELA)[1] == b'<h1>oi</h1>', 'o endereço da tela serve a mesma página'

        with patch.object(V, 'WEB', V.WEB.parent):
            (V.WEB / 'index.html').write_text('<h1>outra</h1>')
            s.RequestHandlerClass = type('Velho', (V.Pedido,), dict(_responder=lambda self: ('text/html', b'<h1>de outra copia</h1>')))
            _recusa('outra cópia ou versão', lambda: chama('--ao-vivo', NOME, '--porta', '9001'))
        s.RequestHandlerClass = type('Antigo', (V.Pedido,), dict(_responder=lambda self: ('text/html', b'<h1>oi</h1>') if self.path == '/' else V._falta('não existe')))
        _recusa("antigo ou não conhece", lambda: chama('--ao-vivo', NOME, '--porta', '9001'))
        s.RequestHandlerClass = type('Alheio', (V.Pedido,), dict(server_version='nginx'))
        _recusa('--porta 9002', lambda: chama('--ao-vivo', NOME, '--porta', '9001'))
        assert len(abriu) == 1 and not portas
    with ao_vivo(TimeoutError()) as (chama, abriu, portas):
        _recusa('não respondeu como o visor', lambda: chama('--ao-vivo', NOME, '--porta', '9001'))
        assert not abriu and not portas


def teste_ao_vivo_recusa_antes_de_abrir():
    with ao_vivo() as (chama, abriu, portas):
        for diz, resto in (('--exportar', ('--exportar', 'a.html')), ('--fantome', ('--fantome', 'x.fantome')), ('--base', ('--base', 'zed/0')), ('--amostra', ('--amostra', 'zed/0:Run')), ('--vista', ('--vista', 'jogo')), ('--vistas', ('--vistas', 'jogo')), ('--com-malha', ('--com-malha',))):
            _recusa('não vale com ' + diz, lambda: chama('--ao-vivo', NOME, *resto))
        for ruim in ('nada', '', '../' + NOME, 'skins/outro', '/etc'):
            _recusa('Há: ' + NOME + ', outro', lambda: chama('--ao-vivo', ruim))
        assert not abriu and not portas
    with ao_vivo(nomes=()) as (chama, abriu, portas):
        _recusa('Crie um', lambda: chama('--ao-vivo', 'x'))


def teste_so_o_visor_abre_navegador():
    """Construir e gravar nunca abrem nem reabrem a tela: nenhum outro módulo da Forja usa o navegador."""
    raiz = Path(V.__file__).parent
    assert [p.relative_to(raiz).as_posix() for p in sorted(raiz.rglob('*.py')) if 'webbrowser' in p.read_text(encoding='utf8')] == ['visor.py']


def teste_ver_nao_baixa_dicionario():
    with TemporaryDirectory() as d, patch.dict(os.environ, FORJA_HASHES=d), patch('urllib.request.urlopen', side_effect=AssertionError('foi à rede')):
        try:
            V._sem_rede()
            raise AssertionError('seguiu sem dicionário')
        except SystemExit as x:
            assert 'hashes.binhashes.txt' in x.code and 'FORJA_HASHES' in x.code


def offline(html):
    """O objeto da página, lido como o navegador leria: do `=` até o fim do script dele."""
    return json.loads(re.search(r'<script>window\.FORJA_OFFLINE=(\{.*?\});</script>', html, re.S)[1])


def teste_pagina_sem_servidor():
    maldosa = cena_boa(avisos=['</script><script>alert(1)</script> \u2028'])
    with servidor({('visor_render', 'cena'): lambda *a: maldosa}), TemporaryDirectory() as d:
        (V.WEB / 'index.html').write_text('<!doctype html><html><head><meta http-equiv="Content-Security-Policy" content="script-src \'self\'"><link rel="stylesheet" href="estilo.css"><script src="app.js" defer></script></head><body><p>oi</p></body></html>')
        (V.WEB / 'estilo.css').write_text('p{color:red}')
        (V.WEB / 'app.js').write_text(r"const s='</script>', e='\d\1'")
        f = V.exportar(Path(d) / 'a.html', 'zed/0:Run,zed/0:run', vistas='lateral')
        t = f.read_text()
        r = offline(t)
        assert list(r) == ['vista', 'vistas', '/api/catalogo', '/api/clipes?id=zed/0', CENA, '/api/detalhe?id=zed/0&clipe=Run'] and r['vista'] == 'lateral' and r['vistas'] == ['lateral'], list(r)
        assert [x['id'] for x in r['/api/catalogo']['skins']] == ['zed/0'] and [x['nome'] for x in r['/api/clipes?id=zed/0']['clipes']] == ['Run']
        assert r[CENA]['avisos'][0] == maldosa['avisos'][0] and r[CENA]['metricas'][2]['valores'][0] is None and len(r['/api/detalhe?id=zed/0&clipe=Run']['metricas']) == 2
        assert t.count('Content-Security-Policy') == 1 and "script-src 'self'" not in t, 'a regra do servidor barraria os scripts embutidos'
        assert t.count('</script>') == 2 and 'src=' not in t and 'href=' not in t and '\u2028' not in t and '<style>p{color:red}</style>' in t, 'texto da cena não vira marcação e nada fica de fora'
        assert t.index('<p>oi') < t.index('FORJA_OFFLINE') < t.index("const s='\\x3C/script>', e='\\d\\1'") < t.index('</body'), 'dados antes do app, app depois do corpo'
        assert [x.name for x in Path(d).iterdir()] == ['a.html']


def teste_comparar_entra_antes_do_app():
    with servidor() as s:
        def pagina(corpo, **arquivos):
            (V.WEB / 'index.html').write_text(f'<head><link rel="stylesheet" href="/estilo.css"></head><body>{corpo}</body>')
            for n, x in (dict(estilo='E{}') | arquivos).items():
                (V.WEB / (n + ('.css' if '{' in x else '.js'))).write_text(x)
            return ''.join(V._pagina())
        app, dele = '<script src="/app.js" defer></script>', '<script src="/comparar.js" defer></script>'
        t = pagina(app)
        assert t.count('<script') == 1 and t.count('<style') == 1, 'sem os arquivos, nada muda'
        (V.WEB / 'comparar.css').write_text('C{}')
        (V.WEB / 'comparar.js').write_text('COMPARA')
        for corpo in (dele + app, app + dele, app):
            t = pagina(corpo, app='PRINCIPAL')
            assert t.count('COMPARA') == 1 and t.index('COMPARA') < t.index('PRINCIPAL') and t.index('E{}') < t.index('C{}') < t.index('</head'), t
        assert (V.WEB / 'index.html').read_text().count('script') == 2, 'o HTML do disco fica como estava'
        assert pede(s, '/comparar.js')[1] == b'COMPARA' and pede(s, '/comparar.css')[2]['Content-Type'].startswith('text/css')
        t = pagina('<script type="module" src="/comparar.js"></script>' + app)
        assert t.count('<script type="module">') == 2 and t.index('COMPARA') < t.index('PRINCIPAL'), 'módulo ao lado de script comum rodaria depois dele'
        for js in ("import { x } from './outro.js'", "import './outro.js'", "const x = await import('./outro.js')"):
            (V.WEB / 'comparar.js').write_text(js)
            _recusa('importa outro arquivo', lambda: pagina(app))


class Base:
    """lol.sqlite de mentira: um campeão com croma e skin de grafo alheio, uma forma e atores com e sem material."""
    BANCO = Path(__file__)

    def __init__(self):
        self.db = sqlite3.connect(':memory:', check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""CREATE TABLE meta(chave,valor); INSERT INTO meta VALUES('patch','1.1');
            CREATE TABLE campeoes(ch,papel,wad); CREATE TABLE skins(ch,skin,id,nome,chroma,grafo,tem_malha); CREATE TABLE clipes(grafo,anm);
            INSERT INTO campeoes VALUES('zed','campeao','zed'),('gnarbig','forma_ou_invocacao','gnar'),('zedshadow','forma_ou_invocacao','zed'),('jade_zed','modo_jade','zed'),('tftchampion','forma_ou_invocacao','tftchampion');
            INSERT INTO skins VALUES('zed',0,238000,'Zed',0,'zed/0',1),('zed',1,238001,'Shockblade Zed',0,'zed/0',1),('zed',2,238002,'Shockblade Zed (Ruby)',1,'zed/0',1),('zed',6,238006,'DJ Zed',0,NULL,1),('zed',7,238007,'Zed Mudo',0,NULL,1),
                ('gnarbig',0,NULL,NULL,0,'gnarbig/0',1),('zedshadow',0,238001,NULL,0,'zed/0',1),('zedshadow',1,NULL,NULL,0,'zed/0',0),('zedshadow',2,NULL,NULL,0,'vazio/0',1),('jade_zed',301,60238301,NULL,0,'zed/0',1),('tftchampion',0,NULL,NULL,0,'zed/0',1);
            INSERT INTO clipes VALUES('zed/0','a'),('gnarbig/0','a'),('dj/6','a'),('vazio/0',NULL)""")

    def consultar(self, sql, *a):
        return [dict(x) for x in self.db.execute(sql, a)]


def teste_nenhuma_skin_some_do_catalogo():
    nomes = {238000: 'Zed', 238001: 'Zed Lâmina do Trovão', 60238301: 'Zed Clássico'}
    base, vistos = Base(), []

    def herda(L, wads):
        vistos.extend((x['ch'], x['skin']) for x in L)
        return {('zed', 6): 'dj/6'}
    V._skins.cache_clear()
    try:
        with patch.object(V, 'banco', base), patch.object(V, '_locais', lambda *a: (nomes, {}, {}, {})), patch.object(V, 'campeoes', lambda: dict(zed=1, gnar=1)), patch.object(V, '_grafos_herdados', herda), patch.object(V, '_peca', lambda *a: []):
            r = V.catalogo()
            S = {x['id']: x for x in r['skins']}
            assert len(S) == 11 and [x['tipo'] for x in r['skins']] == ['campeao'] * 5 + ['forma'] + ['outro'] * 5, 'todas entram, e as jogáveis vêm antes'
            assert r['cobertura'] == dict(total=11, campeoes=1, skins=4, cromas=1, formas=1, outros=5, indisponiveis=4), r['cobertura']
            assert {k: S['zed/1'][k] for k in ('nome', 'nome_en', 'id_riot', 'indisponivel')} == dict(nome='Zed Lâmina do Trovão', nome_en='Shockblade Zed', id_riot=238001, indisponivel=None) and S['zed/2']['croma']
            assert S['zedshadow/0']['nome'] == 'Zed (zedshadow)' and S['zedshadow/0']['id_riot'] is None, 'o ator repete o número da skin 1, e não ganha o nome dela'
            assert S['jade_zed/301']['nome'] == 'Zed Clássico' and S['gnarbig/0']['campeao'] == 'Mega Gnar'
            assert vistos == [('zed', 6), ('zed', 7)] and S['zed/6']['indisponivel'] is None and V._ficha('zed/6')['grafo'] == 'dj/6', 'grafo de outro personagem, provado pelo BIN'
            for i, diz in (('zed/7', 'animação'), ('zedshadow/1', 'malha'), ('zedshadow/2', 'nenhum clipe'), ('tftchampion/0', 'não vêm nesta instalação')):
                assert diz in S[i]['indisponivel'], S[i]
                try:
                    V.clipes(i)
                    raise AssertionError(f'{i} tocou')
                except V.Erro as x:
                    assert x.codigo == 422 and S[i]['indisponivel'] in str(x)
    finally:
        V._skins.cache_clear()


def teste_cobertura_da_base_real():
    from forja.base import banco
    if not banco.BANCO.is_file():
        return 'sem lol.sqlite'
    try:
        V.campeoes()
    except SystemExit:
        return 'sem o jogo instalado'
    S = V._skins()[0]
    base = {f'{x["ch"]}/{x["skin"]}': x for x in banco.consultar('SELECT s.ch,s.skin,s.id,s.nome,s.chroma,k.papel FROM skins s JOIN campeoes k ON k.ch=s.ch')}
    assert S.keys() == base.keys() and len(base) == banco.consultar('SELECT count(*) n FROM skins')[0]['n'], 'nem a menos nem inventada'
    deles = [x for x in S.values() if x['tipo'] == 'campeao']
    assert {x['id'] for x in deles} == {i for i, x in base.items() if x['papel'] == 'campeao'} and all(x['id_riot'] and x['nome'] and x['nome_en'] for x in deles)
    assert not [x['id'] for x in deles if x['indisponivel']] and S['sona/6']['grafo'] == 'sonadjgenre01/6', 'toda skin de campeão toca'


def teste_exportacao_que_falha_nao_grava():
    def cai(*a):
        raise ValueError('sem ossos')
    with servidor({('visor_render', 'cena'): cai}), TemporaryDirectory() as d:
        (V.WEB / 'index.html').write_text('<head></head><body></body>')
        (Path(d) / 'a.html').write_text('antiga')
        for destino, amostra, diz in (('a.html', 'zed/0:Run', 'sem ossos'), ('a.html', 'zed/0:Nada,nada/7:Run', 'nada/7'), ('a.html', ',', '--amostra'), ('a.txt', 'zed/0:Run', '.html'), ('nao/ha.html', 'zed/0:Run', '.html')):
            try:
                V.exportar(Path(d) / destino, amostra)
                raise AssertionError(f'gravou {destino} com {amostra}')
            except SystemExit as x:
                assert diz in x.code, x.code
        assert [(x.name, x.read_text()) for x in Path(d).iterdir()] == [('a.html', 'antiga')]


def teste_pagina_com_todas_as_vistas():
    vistos = []

    def render(i, c, v):
        vistos.append(v)
        return cena_boa(vista=v, avisos=[v]) | (dict(metricas=[serie('tronco', [9.] * TOTAL)]) if v == 'topo' else {})
    with servidor({('visor_render', 'cena'): render}), TemporaryDirectory() as d:
        (V.WEB / 'index.html').write_text('<head></head><body></body>')
        r = offline((t := V.exportar(Path(d) / 'a.html', 'zed/0:Run').read_text()))
        de = lambda v: r[CENA.replace('lateral', v)]
        assert r['vista'] == 'lateral' and tuple(r['vistas']) == V.VISTAS == tuple(vistos) and len(vistos) == len(set(vistos)) == 15 and sum('/api/detalhe' in k for k in r) == 1, r['vistas']
        assert de('jogo')['medidas_de'] == CENA and 'metricas' not in de('jogo') and de('jogo')['avisos'][0] == 'jogo' and len(de('jogo')['imagens']) == 2
        assert 'medidas_de' not in de('topo') and de('topo')['metricas'][0]['valores'][0] == 9 and len(de('lateral')['metricas']) == 5, 'medida diferente não é trocada pela da primeira'
        assert t.index('FORJA_OFFLINE={') < t.index('delete c.medidas_de') < t.index('</body')
        r = offline((t := V.exportar(Path(d) / 'a.html', 'zed/0:Run', 'jogo', 'frente, jogo,frente').read_text()))
        assert r['vista'] == 'jogo' and r['vistas'] == ['frente', 'jogo'] and offline(V.exportar(Path(d) / 'a.html', 'zed/0:Run', None, 'topo').read_text())['vista'] == 'topo'
        for k, diz in ((dict(vista='cima', vistas='jogo'), 'não está em --vistas'), (dict(vistas='jogo,teto'), 'desconhecida: teto'), (dict(vistas=','), '--vistas pede')):
            _recusa(diz, lambda: V.exportar(Path(d) / 'b.html', 'zed/0:Run', **k))
        with patch.object(V, 'PAGINA_MAX', 3000):
            _recusa('passaria de', lambda: V.exportar(Path(d) / 'b.html', 'zed/0:Run'))
        espaco = iter([2e9, 2e9, 2e9])
        with patch.object(V.shutil, 'disk_usage', lambda p: SimpleNamespace(free=next(espaco, 1e9))):
            _recusa('menos de 1 GB', lambda: V.exportar(Path(d) / 'b.html', 'zed/0:Run'))
        assert [x.name for x in Path(d).iterdir()] == ['a.html'], 'parada no meio não deixa resto'


def teste_vistas_das_fotos_da_forja():
    from forja.imagens import VISTAS
    assert [x.removeprefix('foto-') for x in V.VISTAS[7:]] == list(VISTAS), 'as direções de imagens.VISTAS, na mesma ordem'


def _recusa(diz, f):
    try:
        f()
    except SystemExit as x:
        assert diz in str(x.code), x.code
    else:
        raise AssertionError(f'aceitou: {diz}')


def teste_detalhe_segue_o_relogio_da_cena():
    pede_detalhe = lambda **p: _detalhe({('visor_' + k, 'detalhe'): f for k, f in p.items()})
    longas = [serie(f'x{i}', [1.] * 9) for i in range(7)]
    r = pede_detalhe(render=extra(serie('a')), acervo=extra(*longas, serie('b'), total=9, eventos=((0, 5), (4, 8), (-1, 0), (9, 9), (3, 2))))
    assert r['total'] == TOTAL and [x['id'] for x in r['metricas']] == ['a', 'b'], 'a maioria com outro tamanho não manda'
    assert [(x['inicio'], x['fim'], x.get('fim_original')) for x in r['eventos']] == [(1, 1, None), (0, 5, None), (4, 5, 8)] and any('7 métricas de fora' in x for x in r['avisos']) and any('3 eventos de fora' in x for x in r['avisos']), r
    r = pede_detalhe(render=extra(serie('a')), acervo=extra(serie('b'), folha='Run_Haste', eventos=((2, 2),)))
    assert [x['id'] for x in r['metricas']] == ['a'] and len(r['eventos']) == 1 and any('Run_Haste' in x for x in r['avisos']), 'mesmo tamanho, outro movimento'
    assert [x['id'] for x in pede_detalhe(acervo=extra(serie('b'), folha='raw_run'))['metricas']] == ['a', 'b'], 'maiúscula não separa folha'
    r = pede_detalhe(render=lambda *a: dict(metricas=[], eventos=[], avisos=[]))
    assert [x['id'] for x in r['metricas']] == ['a', 'b'] and "não informou 'total'" in r['avisos'][-1], r['avisos']


def teste_evento_sem_fim_ou_sem_inicio():
    r = _detalhe({('visor_acervo', 'detalhe'): extra(eventos=((2., None), (2., 2.), (0, None), (None, 3), (None, None), (math.nan, 1), (4, math.nan)))})
    assert [(x['inicio'], x['fim'], x.get('fim_desconhecido', False)) for x in r['eventos']] == [(1, 1, False), (2, 2, True), (2, 2, False), (0, 0, True), (4, 4, True)], r['eventos']
    assert '3 eventos sem instante de início, fora da linha do tempo' in r['avisos'] and not any('de fora:' in x for x in r['avisos']), r['avisos']


def teste_folha_sem_nome_leva_o_clipe_pedido():
    vistos = []

    def peca(nome, faz):
        def f(*a, **k):
            vistos.append((nome, a[1], k))
            return faz(*a)
        return f
    codigos = {'Run': dict(nome='Run', acao='corrida', toca='cc7e3fac'), 'cc7e3fac': dict(nome='cc7e3fac', acao='corrida', toca='cc7e3fac')}
    e = extra(folha='cc7e3fac')
    pecas = {('visor_render', 'cena'): peca('cena', lambda *a: cena_boa()), ('visor_render', 'detalhe'): peca('detalhe', e), ('visor_acervo', 'detalhe'): peca('acervo', e)}
    with patch.dict(CLIPES, codigos), servidor(pecas) as s:
        for clipe in codigos:
            assert pede(s, CENA.replace('Run', clipe))[0] == pede(s, f'/api/detalhe?id=zed/0&clipe={clipe}')[0] == 200
    com = dict(pedido='Run')
    assert vistos == [(n, 'cc7e3fac', k) for p in (com, {}) for n, k in (('cena', p), ('detalhe', p), ('acervo', {}))], vistos
    vistos.clear()
    with servidor(pecas) as s:
        pede(s, CENA)
    assert vistos == [('cena', 'RAW_Run', {})], 'folha com nome não precisa do pedido'


def _detalhe(pecas):
    with servidor(pecas) as s:
        codigo, r, _ = pede(s, '/api/detalhe?id=zed/0&clipe=Run')
        assert codigo == 200, r
        return r


MOD = 'mod-ab12cd34-zed/0'


class Pacotes:
    """visor_pacote de mentira, e os clipes que visor_render leria dele."""

    def __init__(self, skins=1, clipes=None):
        self.skins, self.abertos, self.pedidos, self.limpo = skins, {}, [], 0
        self.clipes = clipes or {n: dict(nome=n, acao=a, toca=n) for n, a in (('Attack1', 'ataque'), ('Run', 'corrida'))}
        V._clipes_do_pacote.cache_clear()

    def importar(self, dados, nome='skin.fantome', base=None):
        self.pedidos.append((dados, nome, base))
        if dados == b'ruim':
            raise ValueError('não é um .fantome')
        L = [dict(id=f'mod-ab12cd34-zed/{i}', base='zed/0', nome=f'Meu Zed {i}', campeao='Zed', slot=i, pacote=True) for i in range(self.skins)]
        self.abertos |= {x['id']: x for x in L}
        return dict(skins=L, avisos=['sem ícone'])

    def limpar(self):
        self.limpo += 1

    @property
    def pecas(self):
        return {('visor_pacote', 'importar'): self.importar, ('visor_pacote', 'fichas'): lambda: list(self.abertos.values()), ('visor_pacote', 'limpar'): self.limpar,
                ('visor_pacote', 'obter'): lambda i: SimpleNamespace(ficha=self.abertos[i]) if i in self.abertos else None, ('visor_render', 'clipes_pacote'): lambda i: self.clipes}


def envia(s, corpo=b'zip', caminho='/api/fantome?nome=meu.fantome', **k):
    return pede(s, caminho, 'POST', corpo, **{'Content_Type': 'application/octet-stream'} | k)


def teste_pacote_entra_no_catalogo_e_toca():
    p, vistos = Pacotes(), []

    def render(*a):
        vistos.append(a)
        return cena_boa()
    with servidor(p.pecas | {('visor_render', 'cena'): render, ('visor_render', 'detalhe'): extra(serie('a'), folha='Run'), ('visor_acervo', 'detalhe'): extra(serie('b'), folha='Run')}) as s:
        cena_dele = CENA.replace('zed/0', MOD)
        assert pede(s, cena_dele)[0] == pede(s, f'/api/clipes?id={MOD}')[0] == 404 and len(pede(s, '/api/catalogo')[1]['skins']) == 1
        codigo, r, _ = envia(s, caminho='/api/fantome?base=zed/0&nome=' + quote('C:\\é/meu.fantome'))
        assert codigo == 200 and r['skins'][0]['id'] == MOD and r['avisos'] == ['sem ícone'] and p.pedidos == [(b'zip', 'meu.fantome', 'zed/0')], (r, p.pedidos)
        assert [x['id'] for x in pede(s, '/api/catalogo')[1]['skins']] == ['zed/0', MOD], 'catálogo antigo não fica guardado, e o pacote vem depois das skins do jogo'
        assert [x['nome'] for x in pede(s, f'/api/clipes?id={MOD}')[1]['clipes']] == ['Run', 'Attack1']
        r = pede(s, cena_dele)[1]
        assert (r['id'], r['nome'], r['clipe']) == (MOD, 'Meu Zed 0', 'Run') and vistos == [(MOD, 'Run', 'lateral')], (r['id'], vistos)
        assert [x['id'] for x in pede(s, f'/api/detalhe?id={MOD}&clipe=Run')[1]['metricas']] == ['a', 'b']


def teste_envio_de_pacote_recusado():
    p = Pacotes()
    with servidor(p.pecas) as s, patch.object(V, 'PACOTE_MAX', 1 << 20):
        aqui = f'http://127.0.0.1:{s.server_port}'
        for codigo, k in ((403, dict(Host='exemplo.com')), (403, dict(Origin='http://exemplo.com')), (403, dict(Origin='null')), (403, dict(Origin='http://127.0.0.1:3000')), (403, dict(Sec_Fetch_Site='same-site')), (403, dict(Sec_Fetch_Site='cross-site')),
                          (415, dict(Content_Type='text/plain')), (415, dict(Content_Type='multipart/form-data')), (411, dict(Content_Length='-1')), (411, dict(Transfer_Encoding='chunked')), (400, dict(corpo=b'')), (413, dict(corpo=b'x' * ((1 << 20) + 1))),
                          (400, dict(caminho='/api/fantome')), (400, dict(caminho='/api/fantome?nome=a&x=1')), (400, dict(caminho='/api/fantome?nome=a&base=../x')), (404, dict(caminho='/api/fantome?nome=a&base=zed/99')), (501, dict(caminho='/api/catalogo'))):
            r = envia(s, **k)
            assert r[0] == codigo and r[1]['erro'] and not p.pedidos, (codigo, k.keys(), r[:2])
        assert envia(s, b'ruim')[:2] == (422, dict(erro='não é um .fantome')) and pede(s, '/api/fantome')[0] == 404
        assert envia(s, Origin=aqui, Sec_Fetch_Site='same-origin')[0] == 200, 'recusa anterior não prende as próximas'
        assert envia(s, caminho=f'/api/fantome?nome=a&base={MOD}')[0] == 400, 'pacote não é base de pacote'


def teste_exportar_pacote_contra_o_original():
    a = dict(porta=8765, sem_abrir=True, amostra=None, vista=None, vistas='lateral', base=None)
    p = Pacotes(skins=2)
    with servidor(p.pecas), TemporaryDirectory() as d, patch.object(V, '_sem_rede', lambda: None):
        (V.WEB / 'index.html').write_text('<head></head><body></body>')
        (Path(d) / 'meu.fantome').write_bytes(b'zip')
        V.visualizar(SimpleNamespace(**a, fantome=[f'{d}/meu.fantome'], exportar=f'{d}/a.html'))
        r = offline((Path(d) / 'a.html').read_text())
        assert [x['id'] for x in r['/api/catalogo']['skins']] == ['zed/0', MOD] and CENA in r and CENA.replace('zed/0', MOD) in r and p.limpo == 1, list(r)
        for k, diz in ((dict(fantome=[f'{d}/nada.fantome']), 'não é um arquivo'), (dict(fantome=None, base='zed/0'), '--fantome'), (dict(fantome=[f'{d}/meu.fantome'], base='zed/99'), 'zed/99')):
            try:
                V.visualizar(SimpleNamespace(**a | dict(exportar=f'{d}/b.html') | k))
                raise AssertionError(k)
            except SystemExit as x:
                assert diz in x.code and not (Path(d) / 'b.html').exists(), x.code


def teste_corrida_em_comum_ou_equivalente():
    fala = lambda **k: {n: dict(nome=n, acao=a.replace('_', ' '), toca=n) for n, a in k.items()}
    for dele, par in ((fala(Run='corrida', Spell1='habilidade'), ('Run', 'Run')), (fala(Spell1='habilidade', Corre='corrida'), ('Run', 'Corre')), (fala(Spell1='habilidade'), ('Spell1', 'Spell1')), (fala(Outro='outro'), None)):
        p = Pacotes(clipes=dele)
        with servidor(p.pecas):
            p.importar(b'zip')
            assert V._corridas(MOD, 'zed/0') == par, (dele, V._corridas(MOD, 'zed/0'))


def teste_nome_de_clipe_com_simbolos():
    with patch.dict(CLIPES, {'Run_-90 é': dict(nome='Run_-90 é', acao='corrida', toca='Run_-90 é')}), servidor() as s:
        assert pede(s, '/api/cena?id=zed/0&vista=jogo&clipe=' + quote('Run_-90 é'))[1]['clipe'] == 'Run_-90 é'


def teste_o_run_e_a_corrida_de_frente():
    def grafo(*L):
        return {n: dict(clipe=n, categoria=c, anm='x' if not f else None, arquivo=a, filhos=f) for n, c, a, f in L}
    zed = grafo(('Run', 'corre', None, ['Run_Haste', 'N']), ('N', 'corre', None, ['RAW_Run_Leadin', 'RAW_Run']), ('Run_Haste', 'corre_rapido', 'run_haste', []), ('RAW_Run_Leadin', 'corre', 'run_leadin', []), ('RAW_Run', 'corre', 'run', []))
    mundo = grafo(('Run', 'corre', None, ['Run_Homeguard', 'Run_-90', '50d288ad', 'Run_90', 'Run']), ('Run_Homeguard', 'corre_rapido', 'run_homeguard', []), ('Run_-90', 'corre', 'run_-90', []), ('50d288ad', 'corre', 'run', []), ('Run_90', 'corre', 'run_90', []))
    jinx = grafo(('Run', 'corre', None, ['Runin_BASE', 'Run_Base']), ('Runin_BASE', 'corre', 'minigun_run_in', []), ('Run_Base', 'corre', 'minigun_run', []))
    assert [visor_catalogo.toca(C, 'Run') for C in (zed, mundo, jinx)] == ['RAW_Run', '50d288ad', 'Run_Base'] and visor_catalogo.toca(grafo(('A', 'corre', None, ['sumiu'])), 'A') is None


if __name__ == '__main__':
    for nome, f in list(globals().items()):
        if nome.startswith('teste_'):
            x = f()
            print('pulado: ' + x if isinstance(x, str) else 'ok', nome)
