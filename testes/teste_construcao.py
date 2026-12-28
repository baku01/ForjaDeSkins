"""O que `./f construir` promete: ordem, ambiente das etapas, mensagens, falha no meio e carimbos. Projetos sintéticos num temporário, sem jogo nem rede.

  .venv/bin/python -B -m testes.teste_construcao
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forja import cli, construcao, estado, operacao, projeto as pj                          # noqa: E402
from forja.decisao import intervencao                                           # noqa: E402

ETAPAS = '01_malha.py', '02_textura.py', '03_animacao.py'
ETAPA = '''import json, os, sys
from pathlib import Path
from forja.projeto import Projeto
P = Projeto(os.environ['FORJA_PROJETO'])
with open(P.trabalho / 'vistas.jsonl', 'a') as f:
    f.write(json.dumps(dict(etapa=Path(__file__).name, args=sys.argv[1:], onde=os.getcwd(), raiz=os.environ['PYTHONPATH'], rascunho=os.environ['FORJA_RASCUNHO'], parametros='FORJA_PARAMETROS' in os.environ, herda=os.environ.get('DE_FORA'))) + '\\n')
P.saida(Path(__file__).stem + '.txt').write_text('feito')
print('dentro de', Path(__file__).name, flush=True)
'''


@contextlib.contextmanager
def projeto(falha=None, memoria=False):
    """Um projeto de três etapas; `falha` é a que sai com 3; com `memoria` ele tem estado e um pedido aberto."""
    with tempfile.TemporaryDirectory() as t:
        p = Path(t).resolve() / 'um'
        p.mkdir()
        (p / 'skin.toml').write_text('campeao = "arraia"\netapas = ' + json.dumps(ETAPAS) + '\n')
        for e in ETAPAS:
            (p / e).write_text(ETAPA + ('sys.exit(3)\n' if e == falha else ''))
        with patch.object(pj, 'SKINS', p.parent), patch.object(estado, 'SKINS', p.parent, create=True):
            if memoria:
                estado.gravar(p, dict(esquema=1, skin='um', ativa=True, voltas=0, criticas=[], vereditos=[], pedidos=[dict(id='p1', fala='o braço está duro', clipes=['run'], quando=estado.agora(), situacao='aberto', rejeicoes=0, prova=None)]))
            yield p


def args(p, **mais):
    return SimpleNamespace(**(dict(projeto=str(p), desde=None, etapa=None, extra=[], rascunho=False) | mais))


def construir(p, faz=None, **mais):
    """-> (o que saiu neste processo, o que as etapas viram, a saída das etapas, a mensagem de erro ou None)"""
    vistas, erro, log = p / 'trabalho/vistas.jsonl', None, p.parent / 'log.txt'
    vistas.unlink(missing_ok=True)
    with open(log, 'w') as f, contextlib.redirect_stdout(io.StringIO()) as s, contextlib.redirect_stderr(io.StringIO()):
        try:
            (faz or cli.construir)(args(p, log=f, **mais))
        except SystemExit as x:
            erro = x.code
    return s.getvalue(), [json.loads(x) for x in vistas.read_text().splitlines()] if vistas.exists() else [], log.read_text(), erro


def carimbos(p):
    f = p / 'trabalho/construido.json'
    return {k: x['vez'] for k, x in json.loads(f.read_text())['etapas'].items()} if f.exists() else {}


FIM = 'próximo: ./f tela um CLIPE:0,4,8   mostra o tamanho que ele tem no jogo, e ./f folha um CLIPE:0,4,8 --contra, de perto e ao lado do original. Abra as imagens\n'


# ------------------------------------------------------------------
def teste_ordem_ambiente_e_mensagens():
    with projeto() as p, patch.dict(os.environ, DE_FORA='sim'):
        saida, vistas, log, erro = construir(p)
        assert erro is None and saida == ''.join(f'== {e}\n' for e in ETAPAS) + FIM, (erro, saida)
        assert vistas == [dict(etapa=e, args=[], onde=str(pj.RAIZ), raiz=str(pj.RAIZ), rascunho='', parametros=False, herda='sim') for e in ETAPAS], vistas
        assert log == ''.join(f'dentro de {e}\n' for e in ETAPAS), 'com log, a saída das etapas vai para ele'
        assert carimbos(p) == dict(zip(ETAPAS, (1, 2, 3))) and estado.desatualizadas(p) == []


def teste_escolha_das_etapas():
    with projeto() as p:
        quais = lambda **k: [x['etapa'] for x in construir(p, **k)[1]]
        assert quais(desde='02') == list(ETAPAS[1:]) and quais(etapa=['03', '01']) == [ETAPAS[0], ETAPAS[2]], 'a ordem é a do skin.toml'
        assert quais(etapa=[]) == list(ETAPAS) and quais(desde='02', etapa=['malha', 'animacao'][1:]) == [ETAPAS[2]]
        for mais, texto in ((dict(desde='09'), "nenhuma etapa com '09' em 01_malha.py, 02_textura.py, 03_animacao.py"),
                            (dict(etapa=['01', '08', '09']), 'nenhuma etapa com 08, 09. Há: 01_malha.py, 02_textura.py, 03_animacao.py'),
                            (dict(desde='02', etapa=['01']), 'nenhuma etapa com 01. Há: 02_textura.py, 03_animacao.py')):
            assert construir(p, **mais) == ('', [], '', texto), mais
        assert construir(p.parent / 'nao_ha')[3].startswith('projeto não encontrado: ')


def teste_falha_para_na_etapa():
    with projeto(falha=ETAPAS[1]) as p:
        saida, vistas, _, erro = construir(p)
        assert erro == 'etapa 02_textura.py falhou (3)' and [x['etapa'] for x in vistas] == list(ETAPAS[:2]) and FIM not in saida and saida.endswith('== 02_textura.py\n')
        assert carimbos(p) == {ETAPAS[0]: 1} and estado.desatualizadas(p) == list(ETAPAS), 'a etapa que falhou mexeu no pacote: nada fica valendo'


def teste_rascunho_e_extra_nao_carimbam():
    with projeto() as p:
        _, vistas, _, _ = construir(p, rascunho=True)
        assert [x['rascunho'] for x in vistas] == ['1'] * 3 and carimbos(p) == {}
        _, vistas, _, _ = construir(p, etapa=['01'], extra=['--so', 'run'])
        assert vistas[0]['args'] == ['--so', 'run'] and vistas[0]['rascunho'] == '' and carimbos(p) == {}


def teste_operacao_fica_no_diario():
    for falha, situacao in ((None, 'concluida'), (ETAPAS[2], 'falhou')):
        with projeto(falha=falha, memoria=True) as p:
            _, vistas, _, erro = construir(p, desde='02', rascunho=True, extra=['x'])
            assert all(x['parametros'] for x in vistas) and (erro is None) == (falha is None)
            d = p / operacao.PASTA
            assert not list(d.glob('aberta_*.json')), 'nenhuma operação fica aberta'
            r, = [json.loads(f.read_text(encoding='utf8')) for f in (p / '.decisoes').glob('*.registro')]
            assert r['pedido'] == 'p1' and r['intervencao'] == f'./f construir 02_textura.py 03_animacao.py --rascunho x: {situacao}', r
            assert (r['operacao']['nome'], r['operacao']['situacao'], r['operacao']['motivo']) == ('construir', situacao, falha and 'etapa 03_animacao.py falhou (3)'), r
            assert r['operacao']['mudaram'] == ['trabalho/pacote/02_textura.txt', 'trabalho/pacote/03_animacao.txt'], r


def teste_revisar_avisa_quando_o_pacote_nao_e_o_do_codigo():
    """Depois de uma construção que parou na etapa 03, `./f revisar` media o pacote pela metade e respondia "0 defeitos" sem uma palavra."""
    from forja import varredura
    def revisa(p):
        with patch.object(sys, 'argv', ['f', 'revisar', 'um']), patch.object(cli, 'conferir_pedido'), patch.object(cli, 'exigir_catalogo'), \
                patch.object(varredura, 'comando', lambda proj, a: print('0 defeitos')), contextlib.redirect_stdout(io.StringIO()) as s:
            cli.main()
        return s.getvalue()

    def avisa(p, *trechos):
        antes, _, depois = revisa(p).partition('0 defeitos\n')
        assert antes.startswith('ATENÇÃO') and all(x in antes for x in trechos) and './f construir um' in antes and depois.startswith('ATENÇÃO'), (antes, depois)
        return antes
    with projeto() as p:
        avisa(p, 'nada foi construído')
        construir(p)
        assert revisa(p) == '0 defeitos\n', 'pacote em dia não merece aviso'
        (p / ETAPAS[2]).write_text(ETAPA + '# mexida\n')
        assert ETAPAS[1] not in avisa(p, 'mudou depois', ETAPAS[2], '--desde ' + ETAPAS[2])
        (p / ETAPAS[2]).write_text(ETAPA.replace("print('dentro", "sys.exit(3)\nprint('dentro"))
        assert construir(p)[3] == 'etapa 03_animacao.py falhou (3)'
        avisa(p, 'não chegou ao fim', ETAPAS[2])
        (p / ETAPAS[2]).write_text(ETAPA)
        construir(p)
        (p / 'trabalho/pacote/01_malha.txt').write_text('trocado por fora')
        avisa(p, 'por fora', '--desde ' + ETAPAS[0])


def teste_diz_a_parte_quase_sem_pintura():
    """A perna do simbionte (0,9 contra mediana de 2,1) passava porque a média da skin inteira ficava no percentil 87."""
    from forja.base import colorimetria, cor
    z = dict(p10=1., p50=2.1, p90=4., cortes=[.1 * k for k in range(1, 62)])
    regua = dict(medidas={k: dict(todas=z) for k in ('desenho_perna', 'desenho_tronco')})
    def diz(**m):
        s = io.StringIO()
        with contextlib.redirect_stdout(s), patch.object(colorimetria, 'padroes', lambda: regua), patch.object(cor, 'medir_projeto', lambda p: m):
            construcao._pintura(SimpleNamespace(nome='um'))
        return s.getvalue()
    s = diz(desenho_perna=.9, desenho_tronco=3.)
    assert 'quase sem desenho: perna (0.9; na Riot, de 1.0 a 4.0)' in s and 'tronco' not in s and '1 medidas fora da faixa' in s, s
    assert diz(desenho_perna=2., desenho_tronco=3.) == '', 'nada a dizer não vira linha'
    assert 'quase sem desenho' not in diz(desenho_perna=5., desenho_tronco=3.), 'desenho demais é escolha: só a contagem'
    s = io.StringIO()
    with contextlib.redirect_stdout(s), patch.object(cor, 'medir_projeto', lambda p: 1 / 0):
        construcao._pintura(SimpleNamespace(nome='um'))
    assert s.getvalue() == '', 'sem o jogo ou sem a base a construção segue calada'


def teste_erro_da_ferramenta_nao_manda_consertar_no_meio_da_skin():
    """A última linha dizia "conserte em forja/ e siga": o agente largava a skin para mexer na ferramenta, sem o dono saber."""
    with tempfile.TemporaryDirectory() as t, patch.object(pj, 'CACHE', Path(t)), patch.object(sys, 'argv', ['f', 'estilo', 'um']):
        try:
            cli.compara(None)                                           # qualquer exceção que nasça dentro de forja/
        except AttributeError as e:
            try:
                cli.quebrou(e)
            except SystemExit as x:
                dito = str(x)
        assert './f estilo um' in (Path(t) / 'erro.txt').read_text()
    assert dito.startswith('ERRO AttributeError') and 'em forja/cli.py:' in dito and 'defeito da ferramenta, e não da skin' in dito, dito
    assert 'relate ao dono' in dito and 'aval dele' in dito and 'conserte em forja/' not in dito, dito


def teste_pela_linha_de_comando():
    with projeto() as p:
        roda = lambda *a: subprocess.run([sys.executable, '-B', '-m', 'forja', 'construir', 'um', *a], cwd=pj.RAIZ, capture_output=True, text=True, timeout=120, env=os.environ | dict(FORJA_SKINS=str(p.parent), PYTHONDONTWRITEBYTECODE='1'))
        r = roda('--desde', '03')
        assert (r.returncode, r.stdout) == (0, f'== {ETAPAS[2]}\ndentro de {ETAPAS[2]}\n' + FIM), (r.stdout, r.stderr[-300:])
        r = roda('--etapa', '09')
        assert r.returncode == 1 and r.stderr.strip() == 'nenhuma etapa com 09. Há: ' + ', '.join(ETAPAS), r.stderr


def teste_copia_da_decisao_reconstroi_sem_tocar_na_origem():
    with projeto() as p:
        construir(p)
        antes = {f: f.read_bytes() for f in p.rglob('*') if f.is_file()}
        plano, destino = dict(etapa='02', arquivo='a.tex', entrada='x'), p.parent / 'copia'
        with contextlib.redirect_stdout(io.StringIO()) as fora:
            try:
                intervencao.construir(pj.Projeto(p), plano, {'rosto.L': .1}, destino)
            except SystemExit as x:
                erro = x.code
            else:
                raise AssertionError('sem decisao.json a operação acrescentada não pode passar')
        assert erro == 'etapa 02_textura.py falhou (1)' and fora.getvalue() == '', 'o que a construção diz vai para o log da cópia'
        log = (destino / 'trabalho/construcao.log').read_text()
        assert '== 02_textura.py\n' in log and 'dentro de 02_textura.py\n' in log and ETAPAS[0] not in log and FIM not in log, log
        (destino / ETAPAS[1]).write_text(ETAPA)
        assert {f: f.read_bytes() for f in p.rglob('*') if f.is_file()} == antes
        assert "aplicar(Projeto(os.environ['FORJA_PROJETO']), 'a.tex', {'rosto.L': 0.1}, 'x')" not in (p / ETAPAS[1]).read_text()


def teste_copia_da_decisao_ate_o_fim():
    with projeto() as p, tempfile.TemporaryDirectory() as t:
        falso = Path(t) / 'sitecustomize.py'                            # no processo da etapa, `aplicar` só anota com que foi chamada
        falso.write_text('import forja.decisao.intervencao as i\ni.aplicar = lambda P, *a: print("aplicar", P.pasta.name, *a, flush=True)\n')
        original = subprocess.run

        def roda(cmd, **k):
            return original([cmd[0], '-c', f'import sys, runpy\nsys.path.insert(0, {str(pj.RAIZ)!r})\nexec(open({str(falso)!r}).read())\nsys.argv = sys.argv[1:]\nrunpy.run_path(sys.argv[0], run_name="__main__")', *cmd[1:]], **k)
        with patch.object(subprocess, 'run', roda), contextlib.redirect_stdout(io.StringIO()) as fora:
            Q = intervencao.construir(pj.Projeto(p), dict(etapa='02', arquivo='a.tex', entrada='x'), {'rosto.L': .1}, p.parent / 'copia')
        log = (Q.pasta / 'trabalho/construcao.log').read_text()
        assert fora.getvalue() == '' and [x['etapa'] for x in map(json.loads, (Q.trabalho / 'vistas.jsonl').read_text().splitlines())] == list(ETAPAS[1:])
        assert "aplicar copia a.tex {'rosto.L': 0.1} x\n" in log and FIM.replace(' um ', ' copia ') in log, log


def teste_decisao_nao_carrega_a_linha_de_comando():
    codigo = 'import sys, forja.decisao.intervencao, forja.decisao.validacao, forja.decisao.braco; sys.exit("forja.cli" in sys.modules)'
    assert subprocess.run([sys.executable, '-B', '-c', codigo], cwd=pj.RAIZ, timeout=60).returncode == 0, 'caso de uso voltou a importar a interface'


def teste_nomes_antigos_da_procedencia_valem():
    from forja.decisao import braco, diagnostico, procedencia, validacao
    assert intervencao.sha is validacao.sha is braco.sha is procedencia.sha and diagnostico.versao is braco.versao is procedencia.versao
    with projeto() as p, patch.object(estado, 'marca_diagnostico', lambda pasta, dados: (pasta, dados)):
        f = p / 'original/anim/run.anm'
        f.parent.mkdir(parents=True)
        f.write_bytes(b'abc')
        assert procedencia.sha(f) == 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'
        P = pj.Projeto(p)
        geral, clipe = (procedencia.versao(P, x) for x in (None, 'anim/run.anm'))
        assert geral[0] == p and [x.name for x in geral[1][:3]] == ['intencoes.json', 'cor_padroes.json', 'estatistica.json'] and geral[1][5:] == [p / 'estado.json', f], geral
        assert clipe[1] == [*geral[1][:6], P.orig('anim/run.anm'), P.novo('anim/run.anm'), f], 'com arquivo, entram o original e o construído dele'


if __name__ == '__main__':
    falhas = 0
    for n, f in list(globals().items()):
        if n.startswith('teste_'):
            try:
                f()
                print('ok      ', n)
            except (Exception, SystemExit) as x:                        # um erro não esconde os outros testes
                falhas += 1
                print('FALHOU  ', n, type(x).__name__, str(x)[:700])
    sys.exit(bool(falhas))
