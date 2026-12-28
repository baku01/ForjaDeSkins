"""Prévia automática em projetos sintéticos. .venv/bin/python -B -m testes.teste_acompanhamento"""
import contextlib
import io
import os
import struct
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from forja import acompanhamento as ac, cli, formatos as fm, projeto as pj
from forja.decisao import exemplo


def tex(n):
    return struct.pack('<4sHH4B', b'TEX\0', 4, 4, 0, 20, 0, 0) + bytes((n, 0, 0, 255)) * 16


@contextlib.contextmanager
def projeto():
    with tempfile.TemporaryDirectory() as t, patch.object(pj, 'SKINS', Path(t).resolve()):
        raiz = pj.SKINS / 'um'
        raiz.mkdir()
        (raiz / 'skin.toml').write_text('campeao="arraia"\netapas=["01_a.py","02_b.py","03_c.py"]')
        p = pj.Projeto(raiz)
        for d in (p.original, p.trabalho / 'base', p.entrega, raiz / 'cores'):
            d.mkdir()
        (p.trabalho / 'base/cor.tex').write_bytes(tex(2))
        p.orig('cor.tex').write_bytes(tex(1))
        p.saida('cor.tex').write_bytes(tex(3))
        (raiz / 'estado.json').write_text('preservar')
        (p.trabalho / 'construido.json').write_text('preservar')
        (raiz / 'cores/__init__.py').write_text('from .tom import cor')
        (raiz / 'cores/tom.py').write_text('cor = 4')
        (raiz / '01_a.py').write_text('''import os
from pathlib import Path
from forja.projeto import Projeto, paralelo
P = Projeto(os.environ['FORJA_PROJETO'])
assert P.pasta == Path.cwd() == Path(__file__).parent
assert os.environ['FORJA_RASCUNHO'] == os.environ['RAYON_NUM_THREADS'] == '1'
assert 'FORJA_PARAMETROS' not in os.environ
assert paralelo([(os.getpid,)]) == [os.getpid()]
assert not any(x.exists() for x in [P.entrega, P.pasta/'estado.json', P.trabalho/'construido.json', P.pasta/'02_b.py', P.trabalho/'previa-viva'])
assert P.orig('cor.tex').read_bytes()[12] == 1 and P.novo('cor.tex').read_bytes()[12] == 3
P.orig('cor.tex').unlink()
P.saida('base.tex').write_bytes((P.trabalho / 'base/cor.tex').read_bytes())
''')
        (raiz / '02_b.py').write_text('raise AssertionError')
        (raiz / '03_c.py').write_text('''from cores import cor
from pathlib import Path
d = Path('trabalho/pacote/base.tex').read_bytes()
Path('trabalho/pacote/cor.tex').write_bytes(d[:12] + bytes((cor, 0, 0, 255))*16)
''')
        yield p


def previa(p):
    return {r: f.read_bytes() for r, f in p.arquivos_previa().items()}


def recusa(f, texto, tipo=ValueError):
    try:
        f()
    except tipo as e:
        assert texto in str(e), e
    else:
        raise AssertionError(f'faltou recusar: {texto}')


def teste_cli_copia_ordem_publicacao_e_interrupcao():
    with projeto() as p, patch.dict(os.environ, FORJA_PARAMETROS='na origem'):
        def pausa(s):
            nonlocal voltas
            voltas += 1
            if voltas == 2:
                assert previa(p) == {'cor.tex': tex(4), 'base.tex': tex(2)}
                if pj.fcntl:
                    novo = p.pasta / 'novo.toml'
                    novo.write_bytes((p.pasta / 'skin.toml').read_bytes())
                    novo.replace(p.pasta / 'skin.toml')
                    recusa(cli.main, 'já há', SystemExit)
                raise KeyboardInterrupt

        voltas = 0
        with patch.object(ac, 'time', SimpleNamespace(sleep=pausa, monotonic=time.monotonic)), \
                patch.object(sys, 'argv', ['f', 'construir', 'um', '--acompanhar', '--etapa', '03', '01']):
            cli.main()
        assert voltas == 2 and not previa(p)
        assert p.orig('cor.tex').read_bytes() == tex(1) and p.novo('cor.tex').read_bytes() == tex(3)
        assert not (p.pacote / 'base.tex').exists()
        assert (p.pasta / 'estado.json').read_text() == (p.trabalho / 'construido.json').read_text() == 'preservar'


def teste_exige_escolha_explicita():
    with projeto() as p, contextlib.redirect_stderr(io.StringIO()), patch.object(ac, '_vigiar') as vigiar:
        for args, erro in [([], '--etapa'), (['--etapa'], '--etapa'), (['--etapa','0'], 'inequívoca'),
                           (['--etapa','03','--desde','01'], '--desde'), (['--etapa','xyz'], 'inequívoca')]:
            with patch.object(sys, 'argv', ['f', 'construir', 'um', '--acompanhar', *args]):
                recusa(cli.main, erro, SystemExit)
        vigiar.assert_not_called()
        p.cfg['etapas'] = ['../03.py']
        recusa(lambda: ac._selecionar(p, ['03']), 'inválido')


def teste_ultimo_salvamento_durante_execucao():
    with projeto() as p:
        etapas, chamadas = ['03_c.py'], []
        assert set(map(str, ac._fontes(p, etapas))) == {'skin.toml', '03_c.py', 'cores/__init__.py', 'cores/tom.py'}
        def executar(pasta, _):
            n = int((pasta / 'cores/tom.py').read_text()[-1])
            chamadas.append(n)
            (pasta / 'trabalho/pacote/cor.tex').write_bytes(tex(n))
            if n == 4:
                for i in (5, 6):
                    (p.pasta / 'cores/tom.py').write_text(f'cor = {i}')
            else:
                (p.pasta / '02_b.py').write_text('pass')
        voltas = 0
        def pausa(s):
            nonlocal voltas
            voltas += 1
            assert previa(p) == ({} if voltas < 4 else {'cor.tex': tex(6)})
            if voltas == 7:
                raise KeyboardInterrupt
        with patch.object(ac, '_executar', executar), patch.object(ac, 'time', SimpleNamespace(sleep=pausa)), contextlib.suppress(KeyboardInterrupt):
            ac._vigiar(p, etapas)
        assert chamadas == [4, 6]


def teste_falha_link_e_retorno_ao_pacote():
    with projeto() as p:
        etapas = ['01_a.py']
        p.publicar_previa({'cor.tex': tex(7)})
        def tentar(codigo, erro=None):
            (p.pasta / etapas[0]).write_text("from pathlib import Path\nf=Path('trabalho/pacote/cor.tex')\n" + codigo)
            def rodar():
                ac._rodada(p, etapas, ac._fontes(p, etapas))
            if erro:
                recusa(rodar, erro)
                assert previa(p) == {'cor.tex': tex(7)}
            else:
                rodar()
        tentar('f.write_bytes(b"x")\nraise SystemExit(3)', 'falhou')
        tentar('f.write_bytes(b"x")', 'não abre')
        tentar('f.unlink()\nf.symlink_to("outro.tex")', 'link')
        with patch.object(ac, 'LIMITE', .05):
            tentar('import time\ntime.sleep(10)', 'excedeu')
        p.orig('atalho').symlink_to(p.pacote)
        tentar('pass', 'link')
        p.orig('atalho').unlink()
        tentar('f.write_bytes(f.read_bytes())')
        assert not previa(p)


def teste_pacote_definitivo_tem_prioridade():
    with projeto() as p:
        etapas = ['01_a.py']
        def rodar():
            ac._rodada(p, etapas, ac._fontes(p, etapas))
        def executar(pasta, _):
            (pasta / 'trabalho/pacote/cor.tex').write_bytes(tex(9))
            p.saida('outro.tex').write_bytes(tex(5))
        with patch.object(ac, '_executar', executar), patch.object(p, 'publicar_previa') as publica:
            recusa(rodar, 'mudaram')
            publica.assert_not_called()
        publicar = p.publicar_previa
        def durante(lote):
            p.saida('cor.tex').write_bytes(tex(8))
            publicar(lote)
        with patch.object(p, 'publicar_previa', durante):
            recusa(rodar, 'prioridade')
        assert p.novo('cor.tex').read_bytes() == tex(8) and not previa(p)


def teste_so_anm_diferente_com_esqueleto_da_sombra():
    with tempfile.TemporaryDirectory() as t:
        pasta = exemplo.criar(Path(t) / 'arraia')
        with (pasta / 'skin.toml').open('a') as f:
            f.write('\n[modelo.sombra]\nskl="sombra.skl"\nanimacoes="sombra"\n')
        p = pj.Projeto(pasta)
        (p.pasta / '03_animacao.py').write_text("""from pathlib import Path
for f in Path('trabalho/pacote').rglob('*.anm'):
    f.write_bytes(f.read_bytes() if f.stem != 'alvo' else Path('original/anim/run.anm').read_bytes())
""")
        anm = p.orig('anim/run.anm').read_bytes()
        for i in range(80):
            p.saida(f'anim/{i}.anm').write_bytes(anm)
        p.saida('sombra/alvo.anm').write_bytes(anm + b'\0')
        p.saida('sombra.skl').write_bytes(p.orig('corpo.skl').read_bytes())
        p.orig('corpo.skl').write_bytes(b'o principal nao serve a sombra')
        etapas = ['03_animacao.py']
        with patch.object(fm, 'ler_anm', wraps=fm.ler_anm) as abrir:
            ac._rodada(p, etapas, ac._fontes(p, etapas))
            abrir.assert_called_once()
        assert previa(p) == {'sombra/alvo.anm': anm}


if __name__ == '__main__':
    for nome, teste in list(globals().items()):
        if nome.startswith('teste_'):
            teste()
            print('ok', nome)
