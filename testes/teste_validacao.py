"""Cenários pequenos, sem cliente, processos paralelos ou renderização."""
import io
import json
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from forja import estado, estrutura, funcional, investiga as inv, portao
from forja.decisao import exemplo
from forja.projeto import Projeto


def recusa(f):
    try:
        f()
    except SystemExit:
        return
    raise AssertionError('aceitou evidência inválida')


def teste_torcao_axial():
    for sinal in (-1, 1):
        graus = sinal*np.arange(191)
        t = np.radians(graus)
        c, s, z = np.cos(t), np.sin(t), np.zeros_like(t)
        axial = np.stack([c,-s,z,s,c,z,z,z,z+1],1).reshape(-1,3,3)
        for angulo in (0, 55):
            u = np.radians(np.minimum(abs(graus),angulo))
            a, b = np.cos(u), np.sin(u)
            transversal = np.stack([z+1,z,z,z,a,-b,z,b,a],1).reshape(-1,3,3)
            giro = funcional._torce(np.broadcast_to(np.eye(3),axial.shape), transversal @ axial,
                                    np.tile([0.,0.,1.],(len(t),1)))
            assert np.max(abs(giro-graus)) < .1


def teste_geometria_e_queda():
    m = SimpleNamespace(p=np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.], [0., 0., 0.], [1., 1., 0.]]),
                        F=[np.array([[0, 1, 2], [3, 2, 4]])], nomes=['teste'])
    t = estrutura.malha(m)['total']
    assert [t[k] for k in ('vertices', 'soldados', 'arestas', 'triangulos', 'pecas')] == [5, 4, 5, 2, 1]
    z = funcional._queda(np.array([100., 95., 70., 55., 62., 65., 60., 60.]), 30.)
    assert z['freada'] > 0 and z['compressao'] == 5 and z['rebote'] == 5
    assert not funcional._queda(np.ones(10), 30.)


def foto(pe=10, joelho=20):
    return dict(clipes={'principal:run': {'pernas.pe_aponta_l': pe, 'pernas.joelho_eixo_l': joelho}},
                contato={'principal:run': {'tranco': [2, 1, 0]}}, erros={}, lista={'principal': ['run']},
                vfx={'X_hit': dict(leitura=10, auge=90, some=300)})


def teste_medidas_e_regressoes():
    a, b, c = foto(), foto(), foto(40)
    c['vfx'].clear()
    assert {x['medida'] for x in inv.pioras(a, b, c)} == {'run:pernas.pe_aponta_l', 'vfx:X_hit.leitura'}
    a['vfx']['Y_hit'] = a['vfx']['X_hit']
    assert inv.valor(a, 'vfx:hit.auge') is None and inv.valor(a, 'vfx:X_hit.auge') == 90
    assert inv.valor(a, 'contato:run.errado') is None
    assert inv._alvo('riot±8', 10) == (2, 18)
    for alvo in ([8, 2], [False, 3], [2, float('inf')], 'riot±.'):
        recusa(lambda: inv._alvo(alvo, 10))


def teste_cenas_por_pedido():
    for fala in ('a queda dela está dura', 'ela cai e não tem impacto', 'o corpo some no chão, sem contraste',
                 'as quedas com efeito estão ruins', 'ela pousa e o efeito não aparece', 'a personagem está ilegível com o efeito'):
        pedido = dict(fala=fala, clipes=['queda'])
        assert inv._exigir_cenas(pedido, {}), fala
        assert not inv._exigir_cenas(pedido, dict(cenas={'queda': []}))
        assert bool(inv._exigir_cenas(pedido, dict(sem_cena='pedido só de corpo'))) == ('efeito' in fala)
    assert not inv._exigir_cenas(dict(fala='joelho aberto na corrida'), {})
    assert not inv._exigir_cenas(dict(fala='efeito de impacto do míssil'), {})
    assert np.isnan(funcional.encolhe_que_fica([1., 1., np.nan]))
    foto = lambda v: dict(tronco=dict(encolhe_que_fica=v))
    assert not funcional.pioras(foto(.2), foto(.2), foto(0))
    assert funcional.pioras(foto(0), foto(0), foto(.2))


def teste_cena_medida_ate_portao():
    """A cena medida chega ao `estado pode` pelo plano real, e a prancha trocada depois é recusada."""
    from testes.teste_integral import CASOS, ensaios
    monta, fases = CASOS['d4_efeito_atrasado'][0]
    with ensaios() as novo:
        x = novo('cena', monta)
        fases(x, 'partida')
        fases(x, 'corrigida')
        ok, tela = x.pode()
        assert ok, tela[-900:]
        laudo = json.loads((x.P.trabalho / 'validacao.json').read_text())
        Path(laudo['cenas']['p1']['queda']['imagem']).write_bytes(b'alterada')
        ok, tela = x.so_pode()
        assert not ok and 'prancha' in tela, tela[-900:]


def teste_pacote_com_indice_numerico():
    with TemporaryDirectory() as t:
        p = Path(t)
        (p / 'skin.toml').write_text('campeao="teste"\nversao="1"')
        projeto = Projeto(p)
        projeto.entrega.mkdir()
        with zipfile.ZipFile(portao.entrega(p), 'w') as z:
            z.writestr('WAD/Teste.wad.client', b'wad')
        wad = SimpleNamespace(blocos={42: None}, ler=lambda chave: b'novo')
        with patch('forja.empacotar.montar', return_value={'a.bin': b'novo'}), patch('forja.formatos.hash_caminho', return_value=42), patch('forja.formatos.Wad', return_value=wad):
            assert inv._pacote_igual(projeto)[0]
            wad.blocos[43] = None
            assert not inv._pacote_igual(projeto)[0]
        assert not list(projeto.trabalho.glob('*.wad'))


def teste_investigacao_ate_portao():
    from forja.base import banco
    from testes.catalogo_sintetico import cache_proprio, catalogo_pequeno, png
    with cache_proprio(), TemporaryDirectory() as t, redirect_stdout(io.StringIO()), patch.object(estado, 'SKINS', Path(t).resolve()), \
            patch.object(banco, 'BANCO', Path(t).resolve() / '.catalogo/lol.sqlite'), \
            patch.object(portao, 'ferramenta', lambda f=portao.ferramenta(): f), patch.object(inv, 'ferramenta', lambda f=portao.ferramenta(): f):     # outra sessão edita forja/
        p = estado.SKINS / 'ensaio'
        p.mkdir()
        (p / 'skin.toml').write_text('campeao="teste"\nversao="1"\netapas=[]\n[modelo.principal]\nskn="teste.skn"\nskl="teste.skl"\nbin="teste.bin"\nanimacoes="anims"\n[modelo.principal.texturas]\n"*"="pele.tex"')
        projeto = Projeto(p)
        (p / 'original/anims').mkdir(parents=True)
        modelo = exemplo.criar(Path(t).resolve() / 'arquivos') / 'original'       # as séries integrais leem os arquivos
        for origem, destino in (('corpo.skn', 'teste.skn'), ('corpo.skl', 'teste.skl'), ('anim/run.anm', 'anims/a_b_run.anm'), ('pele.tex', 'pele.tex')):
            (p / 'original' / destino).write_bytes((modelo / origem).read_bytes())
        catalogo_pequeno(banco.BANCO, projeto)
        estado.main(['iniciar', 'ensaio'])
        estado.main(['pedido', 'ensaio', 'pe', 'pé aberto na corrida', '--clipes', 'run'])
        e = estado.ler(p)
        arg = SimpleNamespace(id='pe', aceita=None, conclui=None, tipo='movimento', clipes=None,
                              antes=None, refaz=False, regiao='pernas', mostrar=3)
        dados = foto(42)
        def medir(proj, orig=False):
            return foto() if orig else dados.copy()
        with patch.object(inv, 'fotografia', medir), patch.object(inv, '_estruturas', return_value=({'nova': {}, 'riot': {}}, {'riscos': []})), patch.object(inv, '_roda', return_value=(True, 'ok')), patch.object(inv, '_pacote_igual', return_value=(True, 'ok')):
            recusa(lambda: inv.validar(projeto, arg))
            inv.investigar(projeto, arg)
            recusa(lambda: inv.investigar(projeto, arg))
            ref = projeto.trabalho / 'vista.png'
            ref.write_bytes(png(1))
            c = dict(causa='O pé aponta para fora durante o apoio e abre a silhueta.',
                     hipoteses=[dict(causa='pé', medida='run:pernas.pe_aponta_l', resultado='confirmada', porque='desvio de 32 graus durante o apoio'),
                                dict(causa='joelho', medida='run:pernas.joelho_eixo_l', resultado='descartada', porque='o eixo coincide com o original')],
                     dependencias={'tronco': 'sem diferença no giro da bacia', 'troca': 'a entrada preserva o apoio'},
                     referencias=[dict(imagem='trabalho/vista.png', ensina='No quadro 2 o pé da referência aponta para a frente.'),
                                  dict(fonte='base/README.md', ensina='Conferir a origem dos dados.')],
                     criterios=[dict(medida='run:pernas.pe_aponta_l', alvo='riot±8')],
                     sem_protecao='cenário sintético: o único arquivo que muda é o do movimento pedido')
            arg.conclui = projeto.trabalho / 'causa.json'
            arg.conclui.write_text(json.dumps(c))
            recusa(lambda: inv.investigar(projeto, arg))
            c['criterios'].append(dict(medida='run:pernas.joelho_eixo_l', alvo='riot±8'))
            arg.conclui.write_text(json.dumps(c))
            inv.investigar(projeto, arg)
            projeto.entrega.mkdir()
            portao.entrega(p).write_bytes(b'pacote')
            recusa(lambda: inv.validar(projeto, arg))
            dados = foto()
            inv.validar(projeto, arg)
            marca = estado.marca(p)
            assert not portao.portao(p, e, marca)[0], portao.portao(p, e, marca)[0]
            portao.entrega(p).write_bytes(b'outro')
            assert any('fantome' in s for s in portao.portao(p, e, marca)[0])
            ref.write_bytes(b'trocada')
            assert any('referência' in s for s in portao.portao(p, e, marca)[0])
            e['pedidos'][0]['rejeicoes'] += 1
            assert any('voltou' in s for s in portao.portao(p, e, marca)[0])


def teste_rodada_nao_reutiliza_prova():
    x = dict(id='um', fala='joelho', clipes=['run'], situacao='aberto', prova=dict(imagem='a.png', sha='1'))
    e = dict(pedidos=[x], vereditos=[])
    selo = lambda: estado._rodada(Path('x'), e, 'versao')['rodada']
    velho = selo()
    x['prova']['sha'] = '2'
    assert selo() != velho
    novo = selo()
    e['vereditos'].append(dict(id='um', juizo='rejeitado', fala='ainda'))
    assert selo() != novo


def teste_variantes_exportadas():
    with TemporaryDirectory() as t:
        p = Path(t)
        (p / 'skin.toml').write_text('campeao="teste"\n[modelo.principal]\nanimacoes="corpo"\n[modelo.sombra]\nanimacoes="sombra"')
        original = Projeto(p)
        exportado = inv.ProjetoExportado(p)
        for m, d in [('principal', 'corpo'), ('sombra', 'sombra')]:
            (original.original / d).mkdir(parents=True)
            (original.original / d / 'a_b_run.anm').touch()
            original.saida(d + '/variante_extra.anm').touch()
            assert set(funcional.curtos(original, modelo=m)) == {'run'}
            assert set(funcional.curtos(exportado, modelo=m)) == {'run', 'variante_extra'}


def teste_instrucoes_portateis():
    raiz = estado.RAIZ
    assert '@AGENTS.md' in (raiz / 'CLAUDE.md').read_text()
    guia = (raiz / 'AGENTS.md').read_text()
    for frase in ('docs/VALIDACAO.md', './f investigar', './f validar', './f estado pode'):
        assert frase in guia
    for caminho in ('.claude/agents/critico-de-skin.md', '.codex/agents/critico_de_skin.toml', estado.PERGUNTAS):
        texto = (raiz / caminho).read_text()
        assert 'rodada' in texto and 'defeito_do_pedido' in texto
    readme = (raiz / 'README.md').read_text()
    for tipo in ('pdf', 'pptx'):
        doc = f'docs/pesquisa/FORJA_ANIMACAO_E_VFX.{tipo}'
        assert doc in readme and (raiz / doc).is_file()


if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('teste_'):
            f()
            print('ok  ', n[6:].replace('_', ' '))
