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


def teste_critica_diz_o_que_falta_e_a_rodada_da_o_modelo():
    """A recusa era "crítica sem respostas no formato do modelo", e nenhuma saída trazia o modelo nem as perguntas."""
    import contextlib
    import io
    import json
    from testes.catalogo_sintetico import png
    vi = 'quadro 6: o quadril já virou e o peito ficou para trás; quadro 10: a mão chega por último'
    with TemporaryDirectory() as raiz, patch.object(estado, 'SKINS', Path(raiz)), patch('forja.portao.portao', return_value=([], [])):
        p = Path(raiz) / 'x'
        (p / 'trabalho/pacote').mkdir(parents=True)
        (p / 'skin.toml').write_text('etapas = []')

        def roda(*a):
            with contextlib.redirect_stdout(io.StringIO()) as s:
                try:
                    estado.main(list(a))
                except SystemExit as x:
                    print(x)
            return s.getvalue()

        def critica(m):
            (p / 'trabalho/c.json').write_text(json.dumps(m))
            return roda('critica', 'x', str(p / 'trabalho/c.json'))

        def rodada(*ids):
            for i in ids:
                img = p / f'trabalho/{i}.png'
                img.write_bytes(png(len(i)))
                assert roda('prova', 'x', i, str(img), '--vi', f'{i}, {vi}') == ''
            return json.loads(roda('rodada', 'x'))
        roda('iniciar', 'x')
        roda('pedido', 'x', 'andar', 'todo duro')
        Q, r = estado.perguntas(), rodada('andar')
        m = r['modelo']
        assert (m['skin'], m['rodada']) == ('x', r['rodada']) and {x['pergunta']: x['diz'] for x in m['respostas']} == Q and len(Q) == 15, m
        assert all((x['item'], x['imagem'], x['resposta']) == ('andar', 'trabalho/andar.png', '') for x in m['respostas']) and set(m) >= {'quem', 'achados', 'leituras', 'pior'}
        for vazia in ({k: v for k, v in m.items() if k != 'respostas'}, m, m | dict(respostas=['sim'])):
            dito = critica(vazia)
            assert 'andar/defeito_do_pedido: A queixa do dono, lida ao pé da letra' in dito and 'corpo_atua: Tapando' in dito and './f estado rodada x' in dito, dito
        assert not estado.ler(p)['criticas']
        for x in m['respostas']:
            if x['pergunta'] in ('defeito_do_pedido', 'pes'):
                x.update(resposta='sim', quadros='6', onde='o pé fica no lugar')
        dito = critica(m)
        assert 'sem autoria' in dito, 'sem passagem cega o modelo não inventa quem revisou'
        branca = [dict(verificacao='movimento', clipes=['principal:run'], resposta='', quadros='', onde='', imagem='trabalho/andar.png')]
        dito = critica(m | dict(quem='olho', leituras=branca))
        assert 'registrada' in dito and 'leitura de movimento em run' in dito, 'a linha em branco não derruba a crítica, e é cobrada: ' + dito
        estado.gravar(p, estado.ler(p) | dict(criticas=[], voltas=0))
        dito = critica(m | dict(quem='olho'))
        assert 'registrada' in dito and 'sem resposta' not in dito, dito
        guardada = estado.ler(p)['criticas'][0]['respostas']
        assert [x['pergunta'] for x in guardada] == ['defeito_do_pedido', 'pes'] and not any('diz' in x for x in guardada), 'pergunta em branco é a que não cabia, e o texto dela não vai para o estado'
        # Rejeição tem resposta própria: o modelo já traz a linha dela, e a crítica que a esquece ouve na hora.
        roda('veredito', 'x', 'andar', 'rejeitado', 'o joelho continua duro')
        m = rodada('andar')['modelo']
        volta, = [x for x in m['respostas'] if x.get('retorno') == 1]
        assert volta['pergunta'] == 'defeito_do_pedido' and 'o joelho continua duro' in volta['diz'], volta
        m['respostas'] = [x | dict(resposta='sim', quadros='6', onde='solto agora') for x in m['respostas'] if x['pergunta'] == 'defeito_do_pedido' and 'retorno' not in x]
        dito = critica(m | dict(quem='olho'))
        assert 'registrada' in dito and 'sem resposta' in dito and 'andar/defeito_do_pedido, retorno 1' in dito and 'o joelho continua duro' in dito, dito
        # Skin nova não é queixa: a pergunta é se o pedido está na imagem.
        roda('pedido', 'x', 'pedra', 'quero uma de pedra')
        (p / '.investigacao').mkdir()
        (p / '.investigacao/pedra.json').write_text(json.dumps(dict(conclusao=dict(tipo='criacao'))))
        diz = {x['item']: x['diz'] for x in rodada('andar', 'pedra')['modelo']['respostas'] if x['pergunta'] == 'defeito_do_pedido' and 'retorno' not in x}
        assert 'queixa' in diz['andar'] and 'queixa' not in diz['pedra'] and 'O que o dono pediu' in diz['pedra'], diz
        # Com muitos pedidos o modelo traz a obrigatória de cada um, e as outras perguntas saem uma vez só.
        for i in ('corrida', 'golpes'):
            roda('pedido', 'x', i, f'{i} sem peso')
        r = rodada('corrida', 'golpes')
        assert {x['pergunta'] for x in r['modelo']['respostas']} == {'defeito_do_pedido'} and len(r['modelo']['respostas']) == 5 and r['perguntas'] == Q


if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('teste_'):
            f()
            print('ok  ', n[6:].replace('_', ' '))
