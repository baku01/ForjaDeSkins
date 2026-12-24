"""F03 e F09. Cada projeto de prova nasce vazio fora de skins/."""
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from forja import estado


def teste_dependencias_da_etapa():
    with TemporaryDirectory() as raiz, patch.object(sys, 'path', [raiz, *sys.path]):
        p = Path(raiz) / 'skin'
        p.mkdir()
        f = Path(raiz) / 'biblioteca'
        f.mkdir()
        (f / '__init__.py').write_text('from . import motor')
        (f / 'motor.py').write_text('ganho = 1')
        (p / 'skin.toml').write_text('etapas = ["01.py", "03.py"]')
        (p / '01.py').write_text('import comum')
        (p / 'comum.py').write_text('from biblioteca import motor')
        (p / '03.py').write_text('import math')
        marca = lambda: estado.da_etapa(p, '01.py')
        a, b = marca(), estado.da_etapa(p, '03.py')
        (f / 'guia.md').write_text('nota')
        (p / 'README.md').write_text('outra nota')
        assert marca() == a
        (f / 'motor.py').write_text('ganho = 2')
        assert marca() != a
        assert estado.da_etapa(p, '03.py') == b


def teste_carimbos_independentes():
    with TemporaryDirectory() as raiz:
        p = Path(raiz)
        (p / 'skin.toml').write_text('etapas = ["01.py"]')
        (p / '01.py').write_text('import forja.formatos')
        pacote = p / 'trabalho/pacote'
        pacote.mkdir(parents=True)
        (pacote / 'a.anm').write_bytes(b'original')
        estado.construiu(p, '01.py', estado.comeca(p, '01.py'))
        assert not estado.desatualizadas(p)
        anteriores = {'vereditos': [{'marca': estado.marca(p), 'juizo': 'aprovado'}],
                      'pedidos': [{'id': 'x', 'situacao': 'aprovado'}]}
        estado.gravar(p, anteriores)
        # Aprovação sem laudo guardado não libera sozinha; os carimbos, porém, estão em dia.
        impede = estado.falta(p, anteriores)[0]
        assert len(impede) == 1 and 'aprovado sem laudo' in impede[0], impede
        (pacote / 'a.anm').write_bytes(b'outro')
        assert estado.desatualizadas(p) == ['01.py']
        estado.construiu(p, '01.py', estado.comeca(p, '01.py'))
        assert any('aprovação' in i for i in estado.falta(p, anteriores)[0])
        assert estado.ler(p) == anteriores
        dado = p / 'trabalho/medidas.json'
        dado.write_text('1')
        previo = estado.marca_previa(p)
        diagnostico = estado.marca_diagnostico(p, [dado])
        dado.write_text('2')
        assert estado.marca_diagnostico(p, [dado]) != diagnostico
        assert estado.marca_previa(p) == previo
        assert not estado.desatualizadas(p)


def teste_calculo_sem_extensao():
    programa = """
import sys
sys.modules['forja.forja_nucleo'] = None
from forja.base import medir, cor
from forja import formatos
assert medir.SIGMA > 0 and cor.lab([1., 0., 0.])[0] > 50
try:
    formatos.H('a')
except SystemExit as erro:
    assert 'preparar.sh' in str(erro)
else:
    raise AssertionError('a operação de BIN exige o núcleo')
"""
    subprocess.run([sys.executable, '-c', programa], cwd=Path(__file__).resolve().parents[1], check=True)


def teste_previa_nucleo_e_dado_externo():
    with TemporaryDirectory() as raiz, patch.object(estado, 'RAIZ', Path(raiz)):
        p = Path(raiz) / 'x'
        p.mkdir()
        (p / 'skin.toml').write_text('etapas = ["03.py"]\n[dependencias]\n"03.py" = ["../curva.json"]')
        (p / '03.py').write_text('from forja import formatos')
        mod = Path(raiz) / 'forja'
        mod.mkdir()
        (mod / 'formatos.py').write_text('from . import forja_nucleo')
        n = mod / 'forja_nucleo.abi3.so'
        n.write_bytes(b'v1')
        a = estado.da_etapa(p, '03.py')
        n.write_bytes(b'v2')
        b = estado.da_etapa(p, '03.py')
        assert b != a
        (Path(raiz) / 'curva.json').write_text('1')
        c = estado.da_etapa(p, '03.py')
        assert c != b
        previa, aprovada = estado.marca_previa(p), estado.marca(p)
        (mod / 'imagens.py').write_text('camera = 1')
        assert estado.marca_previa(p) != previa
        assert estado.marca(p) == aprovada and estado.da_etapa(p, '03.py') == c


def teste_veredito_da_prova_anterior():
    with TemporaryDirectory() as raiz, patch.object(estado, 'SKINS', Path(raiz)):
        p = Path(raiz) / 'x'
        p.mkdir()
        (p / 'skin.toml').write_text('etapas = []')
        marca = estado.marca(p)
        estado.gravar(p, {'pedidos': [{'id': 'a', 'prova': {'marca': marca}, 'situacao': 'aberto'}],
                          'vereditos': []})
        (p / 'codigo.py').write_text('v = 2')
        estado.main(['veredito', 'x', 'a', 'aprovado', 'primeira versão'])
        historico = estado.ler(p)
        assert historico['vereditos'][0]['marca'] == marca
        assert any('aprovação' in m for m in estado.falta(p, historico)[0])


if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('teste_'):
            f()
            print('ok  ', n[6:].replace('_', ' '))
