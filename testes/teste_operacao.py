"""A memória dentro de construir, validar, provar e investigar, contra o `estado` de verdade. Só pastas temporárias e projetos sintéticos. Rode python -B -m testes.teste_operacao."""
import json
import math
import os
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from forja import estado, operacao as O  # noqa: E402

UMA = """import os
from pathlib import Path
from forja.operacao import parametro
d = Path(os.environ['FORJA_PROJETO']) / 'trabalho/pacote'
d.mkdir(parents=True, exist_ok=True)
(d / 'a.txt').write_text(str(parametro('angulo', 20.)))
"""
DUAS = """import os, time
from pathlib import Path
d = Path(os.environ['FORJA_PROJETO'])
while (d / '.espera').exists():
    time.sleep(.05)
(d / 'trabalho/pacote/b.txt').write_text('b')
"""
VI = 'No quadro 6 o quadril já virou e o peito ficou para trás nesta versão da corrida'


class Area:
    def __init__(self, raiz):
        self.raiz, self.p = raiz, raiz / 'skins/um'
        (self.p / 'original').mkdir(parents=True)
        (self.p / 'original/a.bin').write_bytes(b'1')
        (self.p / 'skin.toml').write_text('campeao="teste"\nversao="1"\nsintetico=true\netapas=["01_a.py","02_b.py"]\n[modelo.principal]\nskn="a"\nskl="a"\nbin="a.bin"\nanimacoes="x"\n')
        (self.p / '01_a.py').write_text(UMA)
        (self.p / '02_b.py').write_text(DUAS)

    def env(self):
        return {k: v for k, v in os.environ.items() if not k.startswith('FORJA_')} | dict(FORJA_SKINS=str(self.raiz / 'skins'), FORJA_SEM_REDE='1', PYTHONPATH=str(RAIZ), PYTHONDONTWRITEBYTECODE='1')

    def cmd(self, *args):
        return [sys.executable, '-B', '-m', 'forja', *args]

    def f(self, *args):
        return subprocess.run(self.cmd(*args), cwd=RAIZ, env=self.env(), capture_output=True, text=True, timeout=90)

    def pedido(self, i='p1', fala='o braço dobra errado'):
        if not (self.p / 'estado.json').exists():
            assert self.f('estado', 'iniciar', 'um').returncode == 0
        assert self.f('estado', 'pedido', 'um', i, fala).returncode == 0
        return self

    def registra(self, pedido='p1', **dados):
        return estado.registrar(self.p, pedido, dict(autor='teste') | dados, estado.retomar(self.p)['revisao'])

    def angulo(self, valor, pedido='p1', **dados):
        return self.registra(pedido, parametros=[dict(nome='angulo', valor=valor, unidade='graus')], **dados)

    def operacoes(self, nome='construir'):
        return [r['operacao'] for r in estado.retomar(self.p, historico=True)['registros'] if r['autor'] == 'forja' and r['operacao']['nome'] == nome]

    def saiu(self):
        return (self.p / 'trabalho/pacote/a.txt').read_text()

    def interrompe(self):
        """Mata `construir` à força depois da primeira etapa e antes da segunda."""
        (self.p / '.espera').touch()
        h = subprocess.Popen(self.cmd('construir', 'um'), cwd=RAIZ, env=self.env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            fim = time.monotonic() + 30
            while not (self.p / O.PASTA / 'consumo.json').exists():
                assert time.monotonic() < fim and h.poll() is None, 'a construção não chegou ao meio'
                time.sleep(.02)
            yield h
        finally:
            os.killpg(h.pid, signal.SIGKILL)
            h.wait()
            (self.p / '.espera').unlink()


@contextmanager
def area():
    with tempfile.TemporaryDirectory() as d:
        yield Area(Path(d).resolve())


def teste_sem_estado_ou_sem_pedido_nada_muda():
    with area() as a:
        r = a.f('construir', 'um')
        assert r.returncode == 0 and a.saiu() == '20.0', r.stderr
        a.f('estado', 'iniciar', 'um')
        antes = (a.p / 'estado.json').read_bytes()
        assert a.f('construir', 'um').returncode == 0 and (a.p / 'estado.json').read_bytes() == antes
        assert not (a.p / O.PASTA).exists()


def teste_construir_consome_o_valor_e_registra():
    with area() as a:
        a.pedido()
        i = a.angulo(17.25)['id']
        marca = estado.marca(a.p)
        r = a.f('construir', 'um')
        assert r.returncode == 0 and a.saiu() == '17.25' and 'angulo = 17.25' in r.stderr, r.stderr
        x, = a.operacoes()
        assert x['situacao'] == 'concluida' and x['parametros'] == [f'{i}.0'], x
        assert x['antes']['pacote'] != x['depois']['pacote'] and x['antes']['fontes'] == x['depois']['fontes'], x
        assert [(y['id'], y['valor'], y['etapa']) for y in x['consumidos']] == [(f'{i}.0', 17.25, '01_a.py')], x
        assert sorted(f.name for f in (a.p / O.PASTA).iterdir()) == ['consumo.json', 'trava']
        com = estado.marca(a.p)
        O.registrar(estado, a.p, 'p1', 'teste', {})
        assert marca != com == estado.marca(a.p), 'a memória não pode mudar a marca da versão'


def teste_evidencia_vencida_nao_impede_a_proxima_construcao():
    with area() as a:
        a.pedido().angulo(17.25, evidencias=[dict(nome='olho', arquivo='01_a.py', diz='vi no quadro 6', depende=dict(projeto=['*']))])
        r = a.f('construir', 'um')
        assert r.returncode == 0 and 'venceram' in r.stderr, r.stderr
        r = a.f('construir', 'um')
        assert r.returncode == 0, r.stderr


def teste_registros_da_ferramenta_se_substituem():
    with area() as a:
        a.pedido().angulo(1)
        for _ in range(3):
            assert a.f('construir', 'um').returncode == 0
        assert len([r for r in estado.retomar(a.p)['registros'] if r['autor'] == 'forja']) == 1 and len(a.operacoes()) == 3


def teste_valor_trocado_recusa_ate_reconstruir():
    with area() as a:
        a.pedido()
        i = a.angulo(17.25)['id']
        a.f('construir', 'um')
        assert O.recusas(estado, a.p, None, ['p1']) == ([], [])
        a.angulo(23.75, substitui=[i])
        erros, _ = O.recusas(estado, a.p, None, ['p1'])
        assert len(erros) == 1 and '17.25' in erros[0] and '23.75' in erros[0], erros
        a.f('construir', 'um')
        assert O.recusas(estado, a.p, None, ['p1'])[0] == [] and a.saiu() == '23.75'


def teste_padrao_usado_antes_do_registro_recusa():
    with area() as a:
        a.pedido()
        a.f('construir', 'um')
        assert O.recusas(estado, a.p, None, ['p1'])[0] == []
        a.angulo(17.25)
        assert any('20.0' in x and '17.25' in x for x in O.recusas(estado, a.p, None, ['p1'])[0]), 'a construção usou o padrão e a memória pede outro valor'


def teste_mesmo_nome_em_duas_acoes_nao_se_confunde():
    """Por ID e por ação, Run=20 e Attack=30 convivem. Trocado um deles, só ele recusa. Pelo nome, um valor novo recusa."""
    for por_id in (True, False):
        with area() as a:
            a.pedido()
            corre = a.angulo(20, escopo=dict(acoes=[], clipes=['Run'], regioes=[]))['id']
            bate = a.angulo(30, escopo=dict(acoes=[], clipes=['Attack1'], regioes=[]))['id']
            pede = [f"'{i}.0'" for i in (corre, bate)] if por_id else ["'angulo', acao='Run'", "'angulo', acao='Attack1'"]
            (a.p / '01_a.py').write_text(UMA.replace("parametro('angulo', 20.)", f'[parametro({pede[0]}), parametro({pede[1]})]'))
            r = a.f('construir', 'um')
            assert r.returncode == 0 and a.saiu() == '[20, 30]', r.stderr
            assert O.recusas(estado, a.p, None, ['p1']) == ([], []), por_id
            a.angulo(35, substitui=[bate], escopo=dict(acoes=[], clipes=['Attack1'], regioes=[]))
            erros, _ = O.recusas(estado, a.p, None, ['p1'])
            assert len(erros) == 1 and '= 30' in erros[0], (por_id, erros)
    with area() as a:
        a.pedido().angulo(20, escopo=dict(acoes=[], clipes=['Run'], regioes=[]))
        a.f('construir', 'um')
        a.angulo(30, escopo=dict(acoes=[], clipes=['Attack1'], regioes=[]))
        assert len(O.recusas(estado, a.p, None, ['p1'])[0]) == 1, 'pelo nome, refazer a etapa pararia na ambiguidade'


def teste_memoria_mudada_vence_o_laudo_e_operacao_nao():
    with area() as a:
        a.pedido().angulo(1)
        a.f('construir', 'um')
        laudo = dict(memoria=O.vinculo(O.ler(estado, a.p), ['p1']))
        O.registrar(estado, a.p, 'p1', 'validar', {})
        assert O.recusas(estado, a.p, laudo, ['p1'])[0] == []
        a.registra(restricoes=[dict(texto='não mexer na pintura', alcance='global', origem='teste')])
        assert 'memória mudou' in O.recusas(estado, a.p, laudo, ['p1'])[0][0]
        assert 'memória mudou' in O.recusas(estado, a.p, dict(marca='antigo'), ['p1'])[0][0]


def teste_parametro_que_ninguem_le_vira_ressalva():
    with area() as a:
        a.pedido().registra(parametros=[dict(nome='solto', valor=1)])
        a.f('construir', 'um')
        erros, avisos = O.recusas(estado, a.p, None, ['p1'])
        assert not erros and 'solto' in avisos[0], (erros, avisos)


def teste_valores_incompativeis_param_a_etapa():
    with area() as a:
        a.pedido().pedido('p2', 'outra fala').angulo(1)
        a.angulo(2, 'p2')
        r = a.f('construir', 'um')
        assert r.returncode != 0 and 'incompatíveis' in r.stderr and a.operacoes()[-1]['situacao'] == 'falhou', r.stderr


def teste_parametro_rejeitado_nao_e_consumido():
    with area() as a:
        a.pedido().angulo(99, rejeicao=dict(motivo='girou demais'))
        r = a.f('construir', 'um')
        assert a.saiu() == '20.0' and 'girou demais' in r.stderr, r.stderr


def teste_registro_perdido_nao_vira_padrao():
    with area() as a:
        a.pedido()
        i = a.angulo(17.25)['id']
        (a.p / '.decisoes' / f'{i}.registro').unlink()
        r = a.f('construir', 'um')
        assert r.returncode != 0 and 'perdidos' in r.stderr, r.stderr


def teste_conflito_e_bloqueio_param_a_construcao():
    with area() as a:
        a.pedido().registra(bloqueios=['falta a escolha do dono'])
        r = a.f('construir', 'um')
        assert r.returncode != 0 and 'falta a escolha do dono' in r.stderr and not (a.p / 'trabalho/pacote/a.txt').exists(), r.stderr
        with O.operar(estado, a.p, 'investigar', 'p1'):
            pass                                                        # investigar é a saída do conflito: avisa e segue


def teste_o_que_vale_para_varios_pedidos_sai_uma_vez():
    """Com 17 pedidos abertos, `construir` escrevia 50 linhas iguais de restrição antes do laudo da varredura."""
    with area() as a:
        ossos = [f'L_Dedo{i}' for i in range(22)]
        for i in 'p1', 'p2', 'p3', 'p4', 'p5':
            a.pedido(i)
            a.registra(i, restricoes=[dict(texto=f'proteger maos (ossos {ossos})', origem='teste', alcance='local')])
        a.registra('p3', restricoes=[dict(texto='o rosto fica como está', origem='teste', alcance='local')])
        r = a.f('construir', 'um', '--rascunho')
        L = [x for x in (r.stdout + r.stderr).splitlines() if 'restrição' in x or 'memória' in x]
        assert len(L) == 3 and 'p1, p2, p3 e mais 2' in L[0] and L[1].strip() == 'restrição: proteger maos (22 ossos) [p1, p2, p3 e mais 2]', L
        assert L[2].strip().startswith('restrição: o rosto fica como está (') and L[2].endswith('[p3]'), L


def teste_falha_fica_registrada():
    with area() as a:
        a.pedido()
        (a.p / '02_b.py').write_text('raise SystemExit(3)\n')
        r = a.f('construir', 'um')
        x, = a.operacoes()
        assert r.returncode != 0 and x['situacao'] == 'falhou' and 'falhou (3)' in x['motivo'], x


def teste_interrompida_confere_antes_de_repetir():
    with area() as a:
        a.pedido().angulo(5)
        for _ in a.interrompe():
            r = a.f('construir', 'um')
            assert r.returncode != 0 and 'está rodando' in r.stderr, r.stderr
        assert not a.operacoes() and list((a.p / O.PASTA).glob('aberta_*.json')), 'morta à força, a operação fica aberta'
        try:
            with O.operar(estado, a.p, 'validar'):
                raise AssertionError('validou um pacote pela metade')
        except SystemExit as erro:
            assert 'pela metade' in str(erro.code)
        x, = a.operacoes()
        assert x['situacao'] == 'interrompida' and x['mudaram'] == ['trabalho/pacote/a.txt'], x
        r = a.f('construir', 'um')
        assert r.returncode == 0 and 'trabalho/pacote/a.txt' in r.stderr and not list((a.p / O.PASTA).glob('aberta_*')), r.stderr
        with O.operar(estado, a.p, 'validar'):
            pass


def teste_diario_sem_contexto_e_migrado_em_memoria():
    """O esquema das 17:49 de 25/12/2026: sem `contexto` e com `parametros` em lista. Intacto, repete. Com resultado parcial, só quem o refaz passa."""
    for parcial in (False, True):
        with area() as a:
            a.pedido().angulo(5)
            f = a.p / O.PASTA / 'aberta_op_49a0fd433a22.json'
            f.parent.mkdir()
            velho = dict(id='op_49a0fd433a22', comando='construir', argumentos=['01_a.py', '02_b.py'], pedidos=['p1'], inicio='2026-12-25T17:49:12', parametros=['antigo'], antes=O.manifesto(estado, a.p))
            f.write_text(json.dumps(velho))
            if parcial:
                (a.p / 'trabalho/pacote').mkdir(parents=True)
                (a.p / 'trabalho/pacote/a.txt').write_text('pela metade')
            texto = f.read_text()
            try:
                with O.operar(estado, a.p, 'validar'):
                    assert not parcial, 'validou um pacote pela metade'
            except SystemExit as erro:
                assert parcial and 'pela metade' in str(erro.code), erro.code
            x, = a.operacoes()
            assert x['situacao'] == 'interrompida' and x['id'] == velho['id'] and x['inicio'] == velho['inicio'], x
            assert x['mudaram'] == (['trabalho/pacote/a.txt'] if parcial else []), x
            assert [x[k] for k in ('revisao', 'usa', 'parametros', 'venceram')] == [None] * 4 and x['parametros_do_diario'] == ['antigo'], x
            m = estado.retomar(a.p, historico=True)
            assert not m['evidencias']['total'] and not any(r['parametros'] for r in m['registros'] if r['autor'] == 'forja'), 'inventou prova ou parâmetro'
            assert f.read_text() == texto if parcial else not f.exists(), 'o diário só sai quando a pendência se resolve, e nunca é reescrito'
            r = a.f('construir', 'um')
            assert r.returncode == 0 and a.saiu() == '5' and not list(f.parent.glob('aberta_*')), r.stderr
            assert [y['situacao'] for y in a.operacoes()].count('interrompida') == 1, 'a interrupção fica no histórico, uma vez'


def teste_prova_exige_a_memoria_do_laudo():
    from PIL import Image
    with area() as a:
        a.pedido().angulo(5)
        a.f('construir', 'um')
        img, laudo = a.p / 'trabalho/x.png', a.p / 'trabalho/validacao.json'
        time.sleep(.02)
        Image.new('RGB', (8, 8)).save(img)
        laudo.write_text(json.dumps(dict(memoria=dict(p1='outra'))))
        r = a.f('estado', 'prova', 'um', 'p1', str(img), '--vi', VI)
        assert r.returncode != 0 and 'A PROVA NÃO VALE' in r.stderr and estado.ler(a.p)['pedidos'][0]['prova'] is None, r.stderr
        laudo.unlink()
        r = a.f('estado', 'prova', 'um', 'p1', str(img), '--vi', VI)
        assert r.returncode == 0, r.stderr
        z, = [z for z in estado.retomar(a.p)['evidencias']['itens'] if z['nome'] == 'prova']
        assert z['arquivo'] == 'trabalho/x.png' and z['estado'] == 'valida'
        (a.p / '01_a.py').write_text(UMA + '# mudou\n')
        assert [z['estado'] for z in estado.retomar(a.p)['evidencias']['itens'] if z['nome'] == 'prova'] == ['vencida']
        assert a.f('estado', 'prova', 'um').returncode == 2 and 'ABERTO' in a.f('estado', 'situacao', 'um').stdout


def teste_criterio_so_conflita_quando_as_faixas_nao_se_tocam():
    with area() as a:
        a.pedido().registra(parametros=[dict(nome='run:x.y', alvo=[1, 2]), dict(nome='run:x.z', alvo=5), dict(nome='run:x.w', alvo=[1, 2], janela='quadros 3 a 9')],
                            restricoes=[dict(texto='teto do giro', alcance='global', origem='teste', parametro='run:x.t', max=8)])
        m = O.ler(estado, a.p)
        K = lambda nome, *f: [dict(medida=nome, faixa=f)]
        assert len(O.contra_criterios(m, 'p1', K('principal:run:x.y', 3, 4))) == 1
        for cabe in (K('run:x.y', 1.5, 4), K('run:x.z', 5, 9), K('run:x.w', 7, 9), K('run:outra', 7, 9), K('run:x.t', 0, 8)):
            assert not O.contra_criterios(m, 'p1', cabe), cabe
        assert O.contra_criterios(m, 'p1', K('run:x.t', 0, math.inf)), 'critério que aceita furar a restrição'
        assert [x['ok'] for x in O.medir(m, 'p1', {'run:x.y': 1.5, 'run:x.t': 9}.get)] == [True, None, False]


def teste_conclusao_guarda_criterios_e_referencias_e_a_nova_substitui():
    with area() as a:
        a.pedido()
        (a.p / 'trabalho').mkdir()
        (a.p / 'trabalho/ref.png').write_bytes(b'imagem')
        x = dict(id='p1', clipes=['Run'])
        c = dict(causa='o quadril lidera tarde demais', criterios=[dict(medida='run:x.y', faixa=(1., 2.), antes=4., riot=1.5), dict(medida='run:x.z', faixa=(3., math.inf), antes=1., riot=4.)],
                 referencias=[dict(imagem='trabalho/ref.png', ensina='o quadril vira antes do peito', sha_imagem='x')])
        O.da_investigacao(estado, a.p, x, c)
        c['criterios'][0]['faixa'] = (7., 8.)
        O.da_investigacao(estado, a.p, x, c)
        m = O.ler(estado, a.p)
        r, = m['registros']
        assert [k['alvo'] for k in r['parametros']] == [[7., 8.], None] and r['hipotese'] == c['causa'] and not m['conflitos']
        assert m['evidencias']['itens'][0]['arquivo'] == 'trabalho/ref.png' and not O.parametros(m, 'p1'), 'critério da ferramenta não é exigência de quem pediu'


def teste_registro_concorrente_nao_se_perde():
    with area() as a:
        a.pedido()
        velha, real = O.ler(estado, a.p), estado.retomar
        a.registra(pendencias=['de outra sessão'])
        vezes = iter([velha])
        try:
            estado.retomar = lambda p, *b, **k: next(vezes, None) or real(p, *b, **k)
            O.registrar(estado, a.p, 'p1', 'teste', {})
        finally:
            estado.retomar = real
        R = O.ler(estado, a.p)['registros']
        assert len(R) == 2 and any(r['pendencias'] == ['de outra sessão'] for r in R)


if __name__ == '__main__':
    ruins = 0
    for nome, f in [(n, f) for n, f in list(globals().items()) if n.startswith('teste_')]:
        try:
            f()
            print('ok', nome)
        except Exception as erro:
            ruins += 1
            print('FALHOU', nome, type(erro).__name__, str(erro)[-700:])
    sys.exit(bool(ruins))
