"""Cenários pequenos, sem cliente, processos paralelos ou renderização."""
import io
import json
import zipfile
from contextlib import contextmanager, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from forja import estado, estrutura, funcional, investiga as inv, portao, varredura
from forja.decisao import exemplo
from forja.projeto import Projeto


def recusa(f):
    try:
        f()
    except SystemExit:
        return
    raise AssertionError('aceitou evidência inválida')


def teste_mexer_no_visor_nao_derruba_medida_nem_investigacao():
    """A assinatura da ferramenta juntava o Visor: cada ajuste na tela pedia para medir e investigar tudo de novo."""
    with TemporaryDirectory() as t, patch.object(estado, 'RAIZ', Path(t)):
        d = Path(t) / 'forja/base'
        d.mkdir(parents=True)
        for nome in 'visor.py', 'visor_http.py', 'conta.py':
            (d.parent / nome).write_text('x = 1')
        antes = portao.ferramenta()
        (d.parent / 'visor.py').write_text('x = 22')
        (d.parent / 'visor_http.py').write_text('x = 22')
        assert portao.ferramenta() == antes
        (d / 'mede.py').write_text('x = 1')
        assert portao.ferramenta() != antes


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


def teste_ressalva_igual_sai_uma_vez_e_a_recusa_nao_repete_a_tabela():
    """Com 17 pedidos abertos, a validação escrevia 110 linhas de ressalva quase iguais e dizia cada falha quatro vezes."""
    ids = dict.fromkeys('abcde')
    assert portao.juntar(['a: olhe a mão', 'b: olhe a mão', 'nota: só isto', 'c: olhe a mão', 'd: outra coisa', 'e: olhe a mão'], ids) == ['a, b, c e mais 1: olhe a mão', 'nota: só isto', 'd: outra coisa']
    falham = ['protecao clean', 'cena vivo attack1', 'criterios pe', 'regressoes']
    dito = lambda *L: [portao.ja_dito(x, falham) for x in L]
    assert all(dito('protecao clean: 3 de 4', 'regressao protecao clean: reprovado. x', 'pedido cena vivo: inconclusivo. y', 'pedido criterio pe: reprovado', 'regressao regressoes: reprovado', 'cena vivo attack1: inconclusiva'))
    assert not any(dito('regressao protecao andar: reprovado', 'qualidade rosto: nao_executado. sombra:run', 'verificações ausentes: varredura', 'o .fantome mudou')), 'o que a tabela não mostrou continua dito'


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
        for origem, destino in (('corpo.skn', 'teste.skn'), ('corpo.skl', 'teste.skl'), ('anim/run.anm', 'anims/a_base_run.anm'), ('pele.tex', 'pele.tex')):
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
            marca, limpa = estado.marca(p), varredura.varrer(projeto)
            ruim = dict(chave='malha estica', diz='a malha estica no ar', valor=240., un='cm² no ar', quadro=3, original=0., riot=23., defeito=True, aceito=None, clipe='run', clipes=['run'])
            for estrago, motivo in ((dict(achados=[ruim]), 'malha estica'), (dict(lacunas=['run: não medido']), 'não medido')):
                with patch.object(varredura, 'varrer', return_value=limpa | estrago):
                    recusa(lambda: inv.validar(projeto, arg))
                assert any(s.startswith('varredura') and motivo in s for s in portao.portao(p, e, marca)[0]), 'defeito demonstrado e lacuna travam a entrega'
            with patch.object(varredura, 'varrer', return_value=limpa | dict(achados=[ruim | dict(defeito=False), ruim | dict(aceito='a capa foi feita para esticar')])):
                inv.validar(projeto, arg)
            assert any('feita para esticar' in s for s in portao.portao(p, e, marca)[1]), 'alerta não trava, e o que é de propósito vai como ressalva'
            inv.validar(projeto, arg)
            laudo = projeto.trabalho / 'validacao.json'
            inteiro = laudo.read_bytes()
            laudo.write_text(json.dumps((v := json.loads(inteiro)) | dict(itens=[i for i in v['itens'] if i['nome'] != 'varredura'])))
            assert any('ausentes: varredura' in s for s in portao.portao(p, e, marca)[0]), 'laudo sem a varredura não vale'
            laudo.write_bytes(inteiro)
            assert not portao.portao(p, e, marca)[0], portao.portao(p, e, marca)[0]
            portao.entrega(p).write_bytes(b'outro')
            assert any('fantome' in s for s in portao.portao(p, e, marca)[0])
            ref.unlink()                                                    # a prévia citada pode sumir: vale a cópia que a investigação guardou
            assert any('fantome' in s for s in portao.portao(p, e, marca)[0]) and not any('referência' in s for s in portao.portao(p, e, marca)[0])
            next((p / '.investigacao/imagens').iterdir()).write_bytes(b'trocada')
            assert any('referência' in s for s in portao.portao(p, e, marca)[0])
            e['pedidos'][0]['rejeicoes'] += 1
            assert any('voltou' in s for s in portao.portao(p, e, marca)[0])


@contextmanager
def _pedido(fala='pé aberto na corrida', clipes=('run',), tipo='movimento'):
    """Projeto pequeno com um pedido já fotografado. -> (projeto, conclui(JSON, **opções) que devolve o que a ferramenta disse, chamada de investigar sem conclusão)"""
    from forja.base import banco
    from testes.catalogo_sintetico import cache_proprio, catalogo_pequeno, png
    with cache_proprio(), TemporaryDirectory() as t, redirect_stdout(io.StringIO()) as tela, patch.object(estado, 'SKINS', Path(t).resolve()), \
            patch.object(banco, 'BANCO', Path(t).resolve() / '.catalogo/lol.sqlite'), \
            patch.object(portao, 'ferramenta', lambda f=portao.ferramenta(): f), patch.object(inv, 'ferramenta', lambda f=portao.ferramenta(): f), \
            patch.object(inv, 'fotografia', lambda proj, orig=False: foto() if orig else foto(42)), \
            patch.object(inv, '_estruturas', return_value=({'nova': {}, 'riot': {}}, {'riscos': []})):
        p = exemplo.criar(estado.SKINS / 'ensaio')
        (p / 'skin.toml').write_text((p / 'skin.toml').read_text().replace('campeao="arraia"', 'campeao="arraia"\nversao="1"').replace('[modelo.principal]', '[modelo.principal]\nbin="a.bin"', 1))
        (p / 'original/anim/attack1.anm').write_bytes((p / 'original/anim/run.anm').read_bytes())
        projeto = Projeto(p)
        catalogo_pequeno(banco.BANCO, projeto)
        estado.main(['iniciar', 'ensaio'])
        estado.main(['pedido', 'ensaio', 'pe', fala, '--clipes', *clipes])
        (projeto.trabalho / 'vista.png').write_bytes(png(1))
        base = dict(id='pe', aceita=None, conclui=None, tipo=tipo, clipes=None, antes=None, refaz=False, regiao=None, mostrar=3)

        def chama(**mais):
            inicio = tela.tell()
            try:
                inv.investigar(projeto, SimpleNamespace(**base | mais))
            except SystemExit as x:
                print(x)
            return tela.getvalue()[inicio:]

        def conclui(c, **mais):
            f = projeto.trabalho / 'causa.json'
            f.write_text(c if isinstance(c, str) else json.dumps(c))
            return chama(conclui=f, **mais)
        yield projeto, conclui, chama


CRIA = dict(tipo='criacao', direcao='arraia de pedra: massa escura e um foco quente no dorso', muda=['*.tex'], sem_protecao='cenário sintético: não há rosto nem região aprovada a guardar',
            referencias=[dict(imagem='trabalho/vista.png', ensina='No quadro 2 o dorso é a parte mais clara do original.')],
            sem_medida='só o olho julga: na câmera do jogo a pele se lê como pedra e o dorso continua sendo a parte mais clara')


def teste_conclusao_diz_todos_os_erros_de_uma_vez():
    """O novato consertava um campo por tentativa, e `sem_medida` dentro de `criterios` caía em KeyError. Agora sai tudo junto, com o lugar de cada campo e um exemplo; `--clipes` fora de hora era ignorado calado."""
    with _pedido() as (projeto, conclui, chama):
        chama()
        ruim = dict(causa='curta', criterio=[1], medida='run:x.y', hipoteses=[dict(causa='pé', resultado='talvez', porque='sei lá', medida='run:nada.disso')], dependencias='tronco igual',
                    referencias=[dict(imagem='trabalho/nao_ha.png', ensina='algo que se vê no quadro 3 desta imagem'), 'base/VFX.md', dict(fonte='livro', ensina='x')],
                    criterios=[dict(sem_medida='só o olho julga'), dict(medida='run:pernas.pe_aponta_l', alvo='perto'), dict(alvo=[0, 1])], muda='*.tex')
        dito = conclui(ruim, clipes=['run', 'attack1'])
        for lugar in ('causa, no topo', 'criterio, no topo', 'medida, no topo', 'hipoteses[0].resultado', 'hipoteses[0].porque', 'hipoteses[0].medida', 'dependencias, no topo', 'referencias[0].imagem', 'referencias[1]',
                      'referencias[2].fonte', 'sem_medida, dentro de criterios[0]', 'criterios[1].alvo', 'criterios[2].medida', 'muda, no topo', '--clipes attack1'):
            linhas = [l for l in dito.splitlines() if l.startswith('- ' + lugar)]
            assert len(linhas) == 1, (lugar, dito)
        assert dito.count('Ex.: ') >= 10 and '"sem_medida": "' in dito and '"criterios": [{' in dito and '--refaz' in dito, dito
        assert 'todos os critérios já passavam' not in dito, 'critério que não se pôde ler não passou nem falhou'
        for x in ('{"causa": ', '[1, 2]'):
            assert 'Traceback' not in (dito := conclui(x)) and ('JSON' in dito), dito
        assert not json.loads((projeto.pasta / '.investigacao/pe.json').read_text())['conclusao']


def teste_pedido_de_criacao_ate_o_portao():
    """Skin nova não tem defeito a explicar: `causa` e `hipoteses` saíam inventadas. Direção, o que muda, proteção e referência continuam obrigatórias, e o conserto não mudou."""
    with _pedido('quero uma arraia de pedra', tipo='cor') as (projeto, conclui, chama):
        p, dito = projeto.pasta, chama()
        assert '"tipo": "criacao"' in dito and '"causa"' in dito and dito.index('"tipo": "criacao"') < dito.index('"causa"'), 'sem nada construído, o modelo de criação vem primeiro'
        for falta in ('direcao', 'muda', 'sem_protecao', 'referencias', 'sem_medida'):
            dito = conclui({k: v for k, v in CRIA.items() if k != falta})
            assert 'AINDA NÃO FECHA' in dito and any(l.startswith(f'- {x}') for l in dito.splitlines() for x in (falta, dict(sem_protecao='protege', sem_medida='criterios').get(falta, falta))), (falta, dito)
        assert 'fala do dono' in conclui(CRIA | dict(direcao='quero uma arraia de pedra, bem pesada'))
        assert '"criacao"' in conclui(CRIA | dict(tipo='nova'))
        dito = conclui({k: v for k, v in CRIA.items() if k != 'tipo'})
        assert '- causa, no topo' in dito and '- hipoteses, no topo' in dito, 'sem `tipo`, é conserto e pede causa'
        assert 'investigação guardada' in conclui(CRIA), 'criação completa entra sem causa'
        e, f = estado.ler(p), p / '.investigacao/pe.json'
        x, guardada = e['pedidos'][0], json.loads(f.read_text())
        assert portao.pendencias(p, x, guardada) == []
        assert any('criação' in a and 'massa escura' in a for a in portao.portao(p, e, estado.marca(p))[1]), 'o dono ouve que não houve causa investigada'
        assert 'direção da criação: arraia de pedra' in estado.retomada.escrever(estado.retomar(p)), 'quem retoma vê a direção, e não "causa desconhecida"'
        for tira, palavra in (('direcao', 'direção'), ('muda', 'direção'), ('sem_protecao', 'proteção'), ('tipo', 'causa')):
            c = {k: v for k, v in guardada['conclusao'].items() if k != tira}
            assert any(palavra in z for z in portao.pendencias(p, x, guardada | dict(conclusao=c))), tira
        estado.main(['veredito', 'ensaio', 'pe', 'rejeitado', 'não parece pedra'])
        chama(refaz=True)
        assert 'já rejeitou' in conclui(CRIA | dict(rejeicoes=[dict(fala='não parece pedra', verifica=['visual'])])), 'rejeitado, há um defeito a explicar'
        antes = json.loads(f.read_text())['tipo']
        chama(refaz=True, tipo=None)
        assert json.loads(f.read_text())['tipo'] == antes, 'repetir a investigação não troca o tipo que alguém já corrigiu à mão'


def teste_modelos_impressos_servem():
    """O que a ferramenta manda copiar tem de passar pela própria conferência de forma."""
    for modelo in (inv.MODELO, inv.CRIACAO):
        c, fim = json.JSONDecoder().raw_decode(modelo)
        assert inv._forma(c)[1] == [], (inv._forma(c)[1], modelo[:80])
    for k, (forma, exemplo) in inv.CAMPOS.items():
        c = json.loads('{' + exemplo + '}')
        assert list(c) == [k] and isinstance(c[k], forma) and inv._forma(c)[1] == [], k
    for k, n in dict(causa=30, direcao=30, sem_protecao=40, sem_medida=60).items():
        assert len(json.loads('{' + inv.CAMPOS[k][1] + '}')[k]) >= n, f'o exemplo de {k} não passa pelo próprio mínimo'
    assert set(json.JSONDecoder().raw_decode(inv.CRIACAO)[0]) >= {'tipo', 'direcao', 'muda', 'protege', 'referencias', 'sem_medida'}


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
            (original.original / d / 'a_base_run.anm').touch()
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
