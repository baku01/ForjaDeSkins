"""O que o jogo toca, e o nome de cada clipe. Python -B -m testes.teste_tocados. Sem cliente.

Caso que motivou: o W do Zed 13 toca `skins/base/animations/zed_spell2.anm`. O arquivo não estava na pasta da skin, então a Forja não o extraía, não o convertia para o
esqueleto novo e não o media, e o relatório dizia "80 de 80 clipes". Outro: `attack1_to_run` era guardado como `run`, e um clipe era julgado com os números do outro."""
import contextlib
import io
import tempfile
from pathlib import Path
from types import SimpleNamespace

from forja import empacotar, formatos as fm, grafo, integral, projeto as pj
from forja.investiga import ProjetoExportado
from testes.teste_cena_validacao import _clipe, projeto

BASE = 'assets/characters/teste/skins/base/animations'
W = f'{BASE}/teste_spell2.anm'


@contextlib.contextmanager
def com_base(extra=()):
    """A cena sintética, com um clipe cujo arquivo mora na pasta da skin base."""
    with tempfile.TemporaryDirectory() as t:
        P = projeto(Path(t) / 'x', clipes={'Queda': _clipe(), 'Spell2': _clipe(W), **dict(extra)})
        yield P


def _guarda(P, rel):
    f = P.original / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(P.orig('anim/t_base_queda.anm').read_bytes())


def teste_nome_curto_tira_so_campeao_e_slot():
    for nome, pasta, certo in (('zed_skin13_attack1_to_run', '', 'attack1_to_run'), ('attack1_to_run', 'zed', 'attack1_to_run'), ('zed_attack_spell4', 'zed', 'attack_spell4'),
                               ('zed_idle1', 'zedshadow', 'idle1'), ('annie_spell1_toidle', 'annie', 'spell1_toidle'), ('spell1_toidle', 'annie', 'spell1_toidle'), ('vi_run', 'viego', 'vi_run'),
                               ('zed', 'zed', 'zed'), ('3229f92c35b83e2e', '', '3229f92c35b83e2e'), ('teste_base_', 'teste', 'base_')):
        assert pj.curto(nome, pasta) == certo, (nome, pj.curto(nome, pasta))
    d = 'assets/characters/zed/skins'
    L = [f'{d}/skin13/animations/zed_skin13_spell2.anm', f'{d}/base/animations/zed_spell2.anm', f'{d}/base/animations/zed_run.anm']
    assert list(pj.curtos(L).values()) == ['spell2', 'zed_spell2', 'run'], 'dois arquivos nunca dividem um nome'


def teste_numero_de_um_clipe_nao_vai_para_o_outro():
    serie = lambda c, v: dict(propriedade='passo_de_rotacao', regiao='corpo', lado='', clipe=c, variante=None, unidade='graus/quadro', valores=[v], fps=30., metodo='x')
    r = integral.normalizar(dict(series=[serie('run', 1.), serie('attack1_to_run', 80.), serie('sombra:idle_in_sh', 2.)], lacunas=[],
                                 dependencias=dict(arquivos={}, clipes={c: dict(quadros=9) for c in ('run', 'attack1_to_run', 'sombra:idle_in_sh')})))
    assert {s['clipe']: s['valores'][0] for s in r['series']} == {'principal:run': 1., 'principal:attack1_to_run': 80., 'sombra:idle_in_sh': 2.}
    assert set(r['clipes']) == {'principal:run', 'principal:attack1_to_run', 'sombra:idle_in_sh'}


def teste_clipe_de_outra_pasta_entra_em_tudo():
    with com_base() as P:
        assert W in grafo.tocados(P) and 'teste_spell2' not in P.anims(), 'sem os bytes não há o que medir'
        _guarda(P, W)
        assert P.anims()['teste_spell2'] == W and P.curtos() == {'queda': 'anim/t_base_queda.anm', 'spell2': W} and P.nome_curto('teste_spell2') == 'spell2'
        cfg = P.cfg
        fora = integral.tocados(P.pasta, cfg)
        assert fora == {'principal': [W]} and integral.clipes(integral.modelos(cfg, fora), integral.manifesto(P.pasta)) == {'principal:queda': 'anim/t_base_queda.anm', 'principal:spell2': W}
        plano = dict(id='w', acao={'principal:queda': 'x'}, tipo='movimento', cenas=[], muda=[])
        antes = integral.manifesto(P.pasta)
        P.saida(W).write_bytes(b'outro')
        arquivos = integral.mudancas([dict(manifesto=antes)], integral.manifesto(P.pasta), cfg, fora)
        assert [a['clipes'] for a in arquivos] == [['principal:spell2']]
        item = integral._alcance([plano], arquivos, [])
        assert item['estado'] == 'inconclusivo' and 'spell2' in item['motivo'], 'o conserto da queda mexeu num clipe que ninguém pediu'
        assert integral._alcance([plano | dict(muda=['*.anm'])], arquivos, [])['estado'] == integral._alcance([plano], arquivos, [dict(medida='mudou:spell2')])['estado'] == 'aprovado'


def teste_extrair_traz_o_que_o_grafo_toca():
    with com_base({'Fora': _clipe('assets/characters/outro/so_no_jogo.anm')}) as P:
        dado = P.orig('anim/t_base_queda.anm').read_bytes()
        w = SimpleNamespace(blocos={fm.hash_caminho(W): ['bloco']}, ler=lambda b: dado)
        assert pj.trazer(P, w) == [W] and P.orig(W).read_bytes() == dado
        P.orig(W).write_bytes(b'mexido')
        assert pj.trazer(P, w) == [] and P.orig(W).read_bytes() == b'mexido', 'arquivo que já existe não muda'


def teste_pacote_nao_muda_as_outras_skins():
    with com_base({'W2': _clipe(W)}) as P:
        _guarda(P, W)
        P.saida(W).write_bytes(b'convertido')
        arqs = {W: b'convertido', 'anim/t_base_queda.anm': b'x'}
        assert empacotar.separar(P, dict(arqs), {}) == [], 'arquivo que só existe no pacote não é de mais ninguém'
        assert empacotar.separar(P, arqs, {fm.hash_caminho(W): 1}) == [W]
        assert W not in arqs and arqs['anim/teste_spell2.anm'] == b'convertido' and set(arqs) == {'anim/teste_spell2.anm', 'anim/t_base_queda.anm', 'a.bin'}
        P.saida('a.bin').write_bytes(arqs['a.bin'])
        assert set(grafo.tocados(P)) == {'anim/t_base_queda.anm', 'anim/teste_spell2.anm'}
        P.saida('anim/teste_spell2.anm').write_bytes(b'convertido')
        assert ProjetoExportado(P.pasta, leitura=True).anims()['teste_spell2'] == 'anim/teste_spell2.anm'
        d = 'assets/characters/zed/skins'
        assert list(pj.curtos([f'{d}/base/animations/zed_spell2.anm']).values()) == list(pj.curtos([f'{d}/skin13/animations/zed_spell2.anm']).values()) == ['spell2'], 'o clipe tem o mesmo nome antes e depois'


def teste_clipe_igual_ao_da_riot_num_esqueleto_mudado_nao_se_pula():
    with com_base() as P:
        _guarda(P, W)
        assert P.mudados() == []
        P.saida(W).write_bytes(b'outro')
        assert P.mudados() == ['teste_spell2']
        P.saida('c.skl').write_bytes(P.orig('c.skl').read_bytes() + b'\0')
        assert set(P.mudados()) == set(P.anims()), 'o arquivo é o mesmo, o movimento não'
        assert set(ProjetoExportado(P.pasta, leitura=True).anims()) == set(P.anims())


def teste_clipe_que_a_skin_criou_tem_nome():
    """O grafo guarda só a assinatura do caminho, e o arquivo novo não está na lista do jogo: ele saía como arquivo que falta, e nada o media."""
    novo = 'anim/t_base_nasce.anm'
    with com_base() as P:
        P.saida(novo).write_bytes(P.orig('anim/t_base_queda.anm').read_bytes())
        b = fm.ler_bin(P.orig('a.bin'))
        for _, c in fm.valor(b.entradas[0], 'mClipDataMap'):
            arquivo = c.dado[0].dado[0]
            if arquivo.dado == 'anim/t_base_queda.anm':
                arquivo.tipo, arquivo.dado = 18, fm.hash_caminho(novo)
        fm.gravar_bin(P.saida('a.bin'), b)
        assert novo in grafo.tocados(P) and novo not in grafo.tocados(P, original=True), list(grafo.tocados(P))


if __name__ == '__main__':
    from testes.teste_base import uma
    raise SystemExit(any([uma(n[6:], f).startswith('REPROVADO') for n, f in list(globals().items()) if n.startswith('teste_')]))
