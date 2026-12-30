"""O ciclo: um arquivo por clipe, `./f ver` e o que ele não pode estragar. Projeto sintético num temporário, sem jogo nem rede.

  .venv/bin/python -B -m testes.teste_ver
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forja import acompanhamento, estado, projeto as pj, varredura, ver, ver_folha           # noqa: E402
from forja.imagens import Modelo                                                               # noqa: E402
from forja.percepcao import pintar                                                             # noqa: E402
from forja.decisao import exemplo                                                              # noqa: E402

MODELO = Path(__file__).resolve().parents[1] / 'modelos/skin/03_animacao.py'
CLIPE = '''INTENCAO = 'sobe o corpo'
CRITERIOS = ['o corpo sobe no meio']
PARAMS = dict(k=1.0)
RASCUNHOS = [dict(k=2.0), dict(k=3.0)]


def fazer(base, ficha, k):
    T, R, S = base
    T = T.copy()
    T[:, 0, 2] += k * .05
    return T, R, S
'''


@contextlib.contextmanager
def projeto():
    """A arraia sintética com a etapa 03 do modelo e um clipe em `clipes/`."""
    with tempfile.TemporaryDirectory() as t, patch.object(pj, 'SKINS', Path(t).resolve()), patch.object(estado, 'SKINS', Path(t).resolve()):
        d = exemplo.criar(Path(t).resolve() / 'um')
        shutil.copy(MODELO, d / '03_animacao.py')
        (d / 'comum.py').write_text('import os\nfrom forja.projeto import Projeto\nP = Projeto(os.environ["FORJA_PROJETO"])\n')
        (d / 'clipes').mkdir()
        (d / 'clipes/run.py').write_text(CLIPE)
        _fala(d, 'p1')
        yield pj.Projeto(d)


def _fala(d, *ids, vereditos=()):
    pedidos = [dict(id=i, fala='x', clipes=['run'], quando=estado.agora(), situacao='aberto', rejeicoes=0, prova=None) for i in ids]
    vereditos = [dict(quando=estado.agora(), id=i, juizo=j, fala='y') for i, j in vereditos]
    estado.gravar(d, estado.vazio('um') | dict(pedidos=pedidos, vereditos=vereditos))


def rodar(p, **a):
    a = SimpleNamespace(**dict(clipe='run', etapa=None, modelo='principal', rascunhos=False, fica=None, juiz=False, px=30) | a)
    with contextlib.redirect_stdout(io.StringIO()) as saida:
        ver.comando(p, a)
    return saida.getvalue()


def editar(p, velho, novo, arq='clipes/run.py'):
    f = p.pasta / arq
    assert velho in f.read_text()
    f.write_text(f.read_text().replace(velho, novo))


def anm(p):
    return p.no_pacote('anim/run.anm').read_bytes()


def teste_volta_conta_pelo_anm_e_para_no_teto():
    with projeto() as p:
        assert 'volta 1 de 3' in rodar(p) and (p.trabalho / 'ver.png').is_file()
        editar(p, "'sobe o corpo'", "'outra frase'")
        editar(p, 'def fazer', '# nota\ndef fazer')
        s = rodar(p)
        assert 'volta 1 de 3 (saiu igual à volta 1: não conta)' in s and 'valem os da primeira' in s, s
        editar(p, 'k=1.0', 'k=1.5')
        assert 'volta 2 de 3' in rodar(p)
        editar(p, 'k=1.5', 'k=1.7')
        assert 'volta 3 de 3' in rodar(p)
        antes = anm(p)
        editar(p, 'k=1.7', 'k=1.9')
        s = rodar(p)
        assert 'voltas desta fala acabaram' in s and 'imagem.png' in s and anm(p) == antes, s
        _fala(p.pasta, 'p1', vereditos=[('p1', 'aprovado')])                  # aprovar não zera
        assert 'voltas desta fala acabaram' in rodar(p)
        _fala(p.pasta, 'p1', vereditos=[('p1', 'rejeitado')])                 # o dono rejeitou: outra contagem
        assert 'volta 1 de 3' in rodar(p)


def teste_falha_nao_conta():
    with projeto() as p:
        editar(p, '    return T, R, S', '    raise ValueError("quebrado")')
        try:
            rodar(p)
        except SystemExit as e:
            assert 'quebrado' in str(e) and 'não conta volta' in str(e)
        else:
            raise AssertionError('clipe quebrado passou')
        editar(p, 'raise ValueError("quebrado")', 'return T, R, S')
        assert 'volta 1 de 3' in rodar(p)


def teste_fica_repoe_os_bytes_e_guarda_a_fonte_de_agora():
    with projeto() as p:
        rodar(p)
        um, fonte = anm(p), (p.pasta / 'clipes/run.py').read_text()
        editar(p, 'k=1.0', 'k=4.0')
        rodar(p)
        assert anm(p) != um
        editar(p, 'k=4.0', 'k=7.7')                                            # edição que ainda não passou pelo ver
        (p.pasta / 'comum.py').write_text('raise SystemExit("a etapa não roda no --fica")')
        s = rodar(p, fica='1')
        assert anm(p) == um and (p.pasta / 'clipes/run.py').read_text() == fonte
        guardada = next(p.trabalho.glob('voltas/*/*/run/antes-1.py'))
        assert 'k=7.7' in guardada.read_text() and str(guardada) in s, s


def teste_fica_sem_clipes_nao_toca_na_fonte_partilhada():
    with projeto() as p:
        shutil.rmtree(p.pasta / 'clipes')
        etapa = p.pasta / '03_animacao.py'
        fonte = ("import os\nfrom forja import formatos as fm\nfrom comum import P\nfrom forja.esqueleto import Esqueleto\nK = 1\n"
                 "E = Esqueleto(P.orig(P.rel('principal', 'skl')))\nrel = P.anims()['run']\nT, R, S, *_ = fm.ler_anm(P.orig(rel), E.sk)\n"
                 "fm.gravar_anm(P.saida(rel), T + K * .05, R, S, E.sk, 30)\n")
        etapa.write_text(fonte)
        rodar(p)
        um = anm(p)
        editar(p, 'K = 1', 'K = 2', '03_animacao.py')
        rodar(p)
        editar(p, 'K = 2', 'K = 3', '03_animacao.py')
        s = rodar(p, fica='1')
        assert anm(p) == um and 'K = 3' in etapa.read_text() and 'partilhada' in s and 'fonte.py' in s, s


def teste_falha_no_meio_devolve_o_pacote():
    with projeto() as p:
        rodar(p)
        antes = anm(p)
        editar(p, '[dict(k=2.0), dict(k=3.0)]', "[dict(k=2.0), dict(k='quebra')]")
        try:
            rodar(p, rascunhos=True)
        except SystemExit:
            pass
        else:
            raise AssertionError('rascunho quebrado passou')
        assert anm(p) == antes


def teste_desenhar_e_medir_nao_escrevem_no_pacote():
    with projeto() as p:
        rodar(p)
        editar(p, 'k=1.0', 'k=4.0')
        rodar(p)
        antes = {f: f.stat().st_ctime_ns for f in p.pacote.rglob('*') if f.is_file()}
        rodar(p, juiz=True)
        assert antes == {f: f.stat().st_ctime_ns for f in p.pacote.rglob('*') if f.is_file()}


def teste_em_uso_e_o_que_o_pacote_tem():
    with projeto() as p:
        rodar(p, rascunhos=True)                                              # o pacote fica com PARAMS, que não é A, B nem C
        editar(p, 'k=1.0', 'k=4.0')
        rodar(p)
        assert json.loads(next(p.trabalho.glob('voltas/*/*/run/indice.json')).read_text())['voltas'][1]['contra'] == [1, '']                       # o PARAMS, não um rascunho
        rodar(p, fica='1B')                                               # repõe também o arquivo daquela volta
        editar(p, 'k=1.0', 'k=5.0')
        rodar(p)
        assert json.loads(next(p.trabalho.glob('voltas/*/*/run/indice.json')).read_text())['voltas'][2]['contra'] == [1, 'B']


def teste_rascunhos_sem_escolha_nao_supoem_o_primeiro():
    with projeto() as p:
        rodar(p, rascunhos=True)                                              # o pacote fica com o PARAMS (k=1), que não é A nem B
        editar(p, 'k=1.0', 'k=4.0')
        s = rodar(p)
        assert 'volta 1, nova (volta 2)' in s, s
        s = rodar(p, juiz=True)
        assert 'volta 1 saida' in s and 'volta 1 A' not in s, s


def teste_igual_a_qualquer_versao_guardada_nao_conta():
    with projeto() as p:
        rodar(p, rascunhos=True)
        rodar(p, fica='1B')
        editar(p, 'k=1.0', 'k=3.0')                                           # o que o --fica manda pôr no PARAMS
        s = rodar(p)
        assert 'volta 1 de 3 (saiu igual à volta 1B: não conta)' in s, s


def teste_clipes_pela_metade_o_resto_roda_a_etapa_inteira():
    with projeto() as p:
        etapa = p.pasta / '03_animacao.py'
        etapa.write_text(etapa.read_text() + "\nif not os.environ.get('FORJA_CLIPES'):\n"
                         "    P.saida('anim/dance.anm').write_bytes(P.orig('anim/run.anm').read_bytes())\n")
        shutil.copy(p.orig('anim/run.anm'), p.orig('anim/dance.anm'))
        original = pj.Projeto.anims
        with patch.object(pj.Projeto, 'anims', lambda self, m='principal': original(self, m) | {'dance': 'anim/dance.anm'}):
            assert 'dance: volta 1 de 3' in rodar(p, clipe='dance')


def teste_aviso_da_etapa_aparece_e_nao_passa_para_o_clipe_seguinte():
    with projeto() as p:
        editar(p, '    return T, R, S', "    from forja.atuacao import Cena\n    Cena.avisos.append(f'acertar: faltaram {k} m')\n    return T, R, S")
        shutil.copy(p.pasta / 'clipes/run.py', p.pasta / 'clipes/zz.py')
        shutil.copy(p.orig('anim/run.anm'), p.orig('anim/zz.anm'))
        editar(p, "Cena.avisos.append(f'acertar: faltaram {k} m')", 'pass', 'clipes/zz.py')
        with (p.pasta / 'comum.py').open('a') as f:                            # um segundo clipe, que a etapa também veja
            f.write("antes = P.anims\nP.anims = lambda m='principal': antes(m) | {'zz': 'anim/zz.anm'}\n")
        s = rodar(p)
        assert s.count('aviso: run: acertar: faltaram 1.0 m') == 1 and 'clipes gravados' not in s, s
        s = rodar(p, rascunhos=True)
        assert 'A: aviso: run: acertar: faltaram 2.0 m' in s and 'B: aviso: run: acertar: faltaram 3.0 m' in s, s
        etapa = subprocess.run([sys.executable, str(p.pasta / '03_animacao.py')], capture_output=True, text=True,
                               env={**os.environ, 'PYTHONPATH': str(pj.RAIZ), 'FORJA_PROJETO': str(p.pasta), 'FORJA_CLIPES': ''})
        assert 'aviso: run:' in etapa.stdout and 'aviso: zz:' not in etapa.stdout, etapa.stdout + etapa.stderr


def teste_o_que_o_empacotar_acusa_aparece_no_ver_e_no_construir():
    from forja import conferir, construcao, formatos as fm
    from forja.esqueleto import Esqueleto
    with projeto() as p:
        E = Esqueleto(p.orig(p.rel('principal', 'skl')))
        T, R, S, fps, _ = fm.ler_anm(p.orig('anim/run.anm'), E.sk)
        R[-1] = R[0]                                                           # o original fecha o ciclo
        fm.gravar_anm(p.orig('anim/run.anm'), T, R, S, E.sk, fps)
        editar(p, '    return T, R, S', '    R = R.copy()\n    R[len(R) // 2, 0] = [1., 0., 0., 0.]\n    R[-1, 0] = [1., 0., 0., 0.]\n    return T, R, S')
        s = rodar(p)
        assert 'BLOQUEIA run: o ciclo original fechava e o novo não (' in s and 'ENTRE os quadros' in s, s
        erros, avisos = conferir.achar(p)
        assert all(x in s for x in [*erros, *avisos[:1]]), (s, erros, avisos)        # a mesma frase, da mesma função
        with contextlib.redirect_stdout(io.StringIO()) as saida:
            construcao._recusa(p)
        assert saida.getvalue().startswith('o empacotar recusaria: run: o ciclo') and saida.getvalue().count('\n') == 1


def teste_etapa_de_malha_e_de_pintura_mostra_a_peca_de_varios_lados_e_diz_a_medida():
    fonte = ("import os\nfrom forja.projeto import Projeto\nP = Projeto(os.environ['FORJA_PROJETO'])\n"
             "P.saida('pele.tex').write_bytes(P.orig('pele.tex').read_bytes() + b'1')\n")
    medidas = (patch.object(ver.tamanhos, 'mostrar', lambda *a: print('PROPORÇÕES')),
               patch.object(ver.construcao, '_pintura', lambda p: print('pintura quase sem desenho: braço')))
    for etapa, frase in (('01_malha.py', 'PROPORÇÕES'), ('02_textura.py', 'pintura quase sem desenho')):
        with projeto() as p, medidas[0], medidas[1]:
            toml = p.pasta / 'skin.toml'
            toml.write_text(toml.read_text().replace('"02_textura.py"', f'"{etapa}"'))
            (p.pasta / etapa).write_text(fonte)
            desenhou = []
            espia = lambda V, *a, **k: desenhou.append((len(V), a[4], k['inclina'])) or pintar(V, *a, **k)
            with patch.object(ver_folha, 'pintar', espia):
                s = rodar(pj.Projeto(p.pasta), etapa=etapa[:2], px=60)
            assert {x[0] for x in desenhou} == {1} and len(desenhou) == 2 * 6, desenhou      # um quadro, seis vistas, duas linhas
            assert {(g, i) for _, g, i in desenhou} == {(g, i) for _, g, i, _ in ver_folha.PECA}
            assert frase in s and 'volta sobrando: corrija' in s and max(Image.open(p.trabalho / 'ver.png').size) <= 2000, s


def teste_nada_bloqueia_so_quando_mediu():
    cego = [dict(nome='alcance', estado='nao_sei', texto='alcance: não sei')]
    with projeto() as p, patch.object(ver.medida_clipe, 'medir', lambda *a: cego):
        s = rodar(p)
        assert 'não sei medir: alcance' in s and 'nada bloqueia nem pede nota' not in s, s


def teste_recusa_antes_de_gastar_volta():
    for velho, novo, onde, diz, extra in (
            ("glob('[!_]*.py')", "glob('*.nada')", '03_animacao.py', 'não gravou run', {}),
            ("'sobe o corpo'", "'sobe ' + 'o corpo'", 'clipes/run.py', 'texto direto', {}),
            ('[dict(k=2.0), dict(k=3.0)]', '[dict(k=2.0)] * 4', 'clipes/run.py', 'de 1 a 3', dict(rascunhos=True))):
        with projeto() as p:
            editar(p, velho, novo, onde)
            try:
                rodar(p, **extra)
            except SystemExit as e:
                assert diz in str(e), e
            else:
                raise AssertionError(diz)
            assert not list(p.trabalho.glob('voltas/*/*/run/1'))
    with projeto() as p:
        (p.pasta / '03_animacao.py').write_text('x = 1\n')
        try:
            rodar(p)
        except SystemExit as e:
            assert 'não percorre clipes/' in str(e) and 'glob' in str(e), e
        else:
            raise AssertionError('etapa que ignora clipes/ passou')


def teste_modelo_na_pasta_e_etapa_sem_clipe_acha_o_parado_pelo_nome_curto():
    anims = lambda self, m='principal': {'melee_2012_idle': 'anim/run.anm', 'idlein': 'anim/run.anm'}      # sem `idle1` no nome
    with projeto() as p, patch.object(pj.Projeto, 'anims', anims):
        assert '--etapa' in rodar(p, clipe=None, etapa=p.cfg['etapas'][1][:2])
        assert list(p.trabalho.glob('voltas/*/principal/etapa_*/1'))
        assert 'melee_2012_idle --etapa' in rodar(p, clipe=None, etapa=p.cfg['etapas'][1][:2])


def teste_intencao_escrita_so_na_segunda_volta_vale():
    with projeto() as p:
        editar(p, "INTENCAO = 'sobe o corpo'\n", '')
        rodar(p)
        editar(p, 'CRITERIOS', "INTENCAO = 'agora sim'\nCRITERIOS")
        editar(p, 'k=1.0', 'k=4.0')
        assert 'INTENCAO' not in rodar(p).split('imagem (')[1].split('abra a imagem')[0]


def teste_osso_novo_nao_marca_todos_os_clipes_como_mexidos():
    from forja import construcao
    with projeto() as p:
        rodar(p)
        assert construcao._mexidos(p) == {'run'}
        p.saida(p.rel('principal', 'skl')).write_bytes(b'outro esqueleto')
        p.no_pacote('anim/run.anm').write_bytes(p.orig('anim/run.anm').read_bytes())
        assert construcao._mexidos(p) == set()


def teste_construir_diz_os_golpes_gemeos_numa_linha():
    from forja import construcao, medida_clipe
    pares = [dict(texto=f'par {i}') for i in range(3)]
    with patch.object(medida_clipe, 'resumo', lambda p: 'resumo'), patch.object(medida_clipe, 'gemeos', lambda p, c: pares):
        with contextlib.redirect_stdout(io.StringIO()) as saida:
            construcao._medidas(SimpleNamespace(anims=lambda: {}))
    assert saida.getvalue() == 'resumo\npar 0; par 1 e mais 1\n'


def teste_rascunhos_numa_volta_e_escolha_pela_letra():
    with projeto() as p:
        s = rodar(p, rascunhos=True)
        assert 'volta 1 de 3' in s and '\nA: ' in s and '\nB: ' in s, s
        pasta = next(p.trabalho.glob('voltas/*/*/run/1'))
        A, B = (pasta / 'A/anim/run.anm').read_bytes(), (pasta / 'B/anim/run.anm').read_bytes()
        assert A != B and anm(p) not in (A, B)                                # o pacote fica com o do arquivo, não com o último rascunho
        s = rodar(p, fica='1b')
        assert anm(p) == B and "ponha no PARAMS" in s and "'k': 3.0" in s, s
        assert (p.pasta / 'clipes/run.py').read_text() == CLIPE                # a ferramenta não reescreve código


def teste_etapa_de_textura_conta_pelo_que_gravou():
    with projeto() as p:
        fonte = ("import os\nfrom forja.projeto import Projeto\nP = Projeto(os.environ['FORJA_PROJETO'])\n"
                 "INTENCAO = 'escurece'\nCRITERIOS = ['pele escura']\nK = 1\n"
                 "P.saida('pele.tex').write_bytes(P.orig('pele.tex').read_bytes() + bytes([K]))\n")
        etapa = p.cfg['etapas'][0]                                            # a de textura
        (p.pasta / etapa).write_text(fonte)
        textura = lambda: p.no_pacote('pele.tex').read_bytes()
        um = dict(clipe='run', etapa=etapa[:2])
        assert f'etapa_{etapa[:2]}: volta 1 de 3' in rodar(p, **um)
        primeira = textura()
        assert 'não conta' in rodar(p, **um)
        editar(p, 'K = 1', 'K = 2', etapa)
        assert 'volta 2 de 3' in rodar(p, **um) and textura() != primeira
        assert 'folha 2:' in rodar(p, juiz=True, **um) and textura() != primeira       # desenhar a volta 1 não troca o pacote
        assert 'volta 1 de 3' in rodar(p)                                              # o clipe tem a contagem dele
        rodar(p, fica='1', **um)
        assert textura() == primeira and 'K = 2' in (p.pasta / etapa).read_text()   # a fonte da etapa é de todos


def teste_folha_recorta_nas_figuras_e_mostra_o_que_vem_depois_do_dano():
    assert ver_folha.quadros(66, dict(dano=10)) == [0, 5, 10, 15, 37, 65]
    assert ver_folha.quadros(66, dict(dano=10.5))[2] == 11                                  # nunca antes da batida
    assert ver_folha.quadros(66, dict(dano=10.5, bate=dict(quadro=12)))[2] == 12
    assert ver_folha.quadros(30, dict(dano=20)) == [0, 10, 20, 22, 24, 29]                      # um quarto do que resta vem antes
    with projeto() as p:
        rodar(p, px=130)
        im = np.array(Image.open(p.trabalho / 'ver.png').convert('RGB'), int)
        assert max(im.shape) <= 2000
        figura = np.abs(im[..., 0] - im[..., 2]) > 4                                          # o chão é cinza esverdeado: r == b
        celula = im.shape[1] // len(ver_folha.quadros(len(Modelo(p).matrizes('run')), None))
        x = np.nonzero(figura)[1] % celula
        assert (x.max() - x.min()) / celula > .8, (x.min(), x.max(), celula)


def teste_juiz_usa_o_congelado_e_recusa_sem_ele():
    with projeto() as p:
        rodar(p)
        editar(p, "'sobe o corpo'", "'mudei'")
        editar(p, 'k=1.0', 'k=4.0')
        rodar(p)
        s = rodar(p, juiz=True)
        assert 'INTENCAO: sobe o corpo' in s and 'folha 2:' in s and (p.trabalho / 'juiz_2.png').is_file(), s
    with projeto() as p:
        editar(p, "INTENCAO = 'sobe o corpo'\n", '')
        assert 'sem INTENCAO e CRITERIOS' in rodar(p)
        try:
            rodar(p, juiz=True)
        except SystemExit as e:
            assert 'INTENCAO' in str(e)
        else:
            raise AssertionError('o juiz aceitou sem intenção')


def teste_ver_so_derruba_o_carimbo_da_etapa_dos_clipes():
    with projeto() as p:
        for e in p.cfg['etapas']:
            p.saida('pele.tex').write_bytes(p.orig('pele.tex').read_bytes())
            estado.construiu(p.pasta, e, estado.comeca(p.pasta, e))
        assert not estado.desatualizadas(p.pasta)
        rodar(p)
        assert estado.desatualizadas(p.pasta) == ['03_animacao.py']


@contextlib.contextmanager
def skin(**arquivos):
    with tempfile.TemporaryDirectory() as t:
        p = Path(t).resolve()
        (p / 'skin.toml').write_text('etapas = ["01.py", "03.py"]')
        for nome, texto in arquivos.items():
            f = p / nome.replace('__', '/').replace('_py', '.py')
            f.parent.mkdir(exist_ok=True)
            f.write_text(texto)
        yield p


def _marcas(p):
    return estado.da_etapa(p, '01.py'), estado.da_etapa(p, '03.py')


def teste_clipe_editado_so_desatualiza_a_etapa_que_percorre_a_pasta():
    with skin(**{'01_py': 'x = 1', '03_py': "P = 1\nlista = 'clipes'", 'clipes__a_py': 'import apoio', 'apoio_py': 'g = 1'}) as p:
        m1, m3 = _marcas(p)
        (p / 'clipes/a.py').write_text('import apoio\nx = 2')
        assert estado.da_etapa(p, '01.py') == m1 and estado.da_etapa(p, '03.py') != m3
        m3 = estado.da_etapa(p, '03.py')
        (p / 'apoio.py').write_text('g = 2')                                  # módulo que só um clipe importa
        assert estado.da_etapa(p, '01.py') == m1 and estado.da_etapa(p, '03.py') != m3
        m3 = estado.da_etapa(p, '03.py')
        (p / 'clipes/b.py').write_text('x = 1')                               # clipe novo
        assert estado.da_etapa(p, '03.py') != m3


def teste_skin_antiga_com_clipes_py_continua_igual():
    for extra in ({}, {'clipes__a_py': 'x = 1'}):                              # e com a pasta ao lado, o Python importa o .py
        with skin(**{'01_py': 'x = 1', '03_py': 'import clipes', 'clipes_py': 'g = 1'} | extra) as p:
            m1, m3 = _marcas(p)
            (p / 'clipes.py').write_text('g = 2')
            assert estado.da_etapa(p, '01.py') == m1 and estado.da_etapa(p, '03.py') != m3


def teste_previa_viva_copia_os_clipes_e_o_que_eles_importam():
    with skin(**{'01_py': 'x = 1', '03_py': "x = 'clipes'", 'clipes__a_py': 'import apoio', 'apoio_py': 'g = 1'}) as p:
        fontes = lambda *e: {x.as_posix() for x in acompanhamento._fontes(SimpleNamespace(pasta=p), list(e))}
        assert {'clipes/a.py', 'apoio.py'} <= fontes('01.py', '03.py')
        assert 'clipes/a.py' not in fontes('01.py')


def teste_construir_narra_so_o_clipe_mexido():
    x = dict(chave='malha', diz='rasga', valor=9., un='cm', original=None, riot=None, defeito=True, aceito=None, mudou='', quadro=1, excesso=1., casos={})
    r = dict(achados=[x | dict(clipe='run', clipes=['run']), x | dict(clipe='dance', clipes=['dance']), x | dict(clipe='joke', clipes=['joke'], mudou='piorou')],
             clipes=3, quadros=9, segundos=0, medidos=0, lacunas=[], corrigidos=[], notas=[])
    L = '\n'.join(varredura.dizer(r, 'um', mexidos={'run'}))
    assert 'run:1' in L and 'joke:1' in L and 'dance:1' not in L and 'mais 1 achados em clipes que você não mexeu' in L, L
    assert 'dance:1' in '\n'.join(varredura.dizer(r, 'um'))


if __name__ == '__main__':
    from testes.teste_base import uma
    sys.exit(any(uma(n[6:], f).startswith('REPROVADO') for n, f in list(globals().items()) if n.startswith('teste_')))
