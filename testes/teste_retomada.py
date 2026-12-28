"""Retomada de um pedido por outro processo, sem conversa nem cache. Só fixtures temporárias. Rode python -B -m testes.teste_retomada.

Cada comando é um processo novo, com HOME e FORJA_SKINS temporários. O que o processo B sabe veio do disco do projeto.
Contrato: forja/decisao/retomada.py (registro e leitura) e forja/operacao.py (fluxo normal, aqui por `./f construir` com etapas mínimas).
"""
import json
import os
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ETAPAS = ('01_malha.py', '02_textura.py', '03_animacao.py', '04_efeitos.py')

# Valores únicos: se aparecem na resposta de B, vieram do registro de A.
FALA = 'o braço esquerdo dobra para dentro no golpe qz7'
ANGULO, UNIDADE, JANELA = 17.25, 'graus', 'quadros 13 a 29'
RESTRICAO = 'manter a pintura aprovada do antebraço qz8'
LIMITE_MS, ORIGEM = 437, 'medida do original em Attack1 qz9'
TENTATIVA = 'girar o ombro inteiro qz10'
PENDENTE = 'colisão com o tronco ainda não conferida qz11'


# ------------------------------------------------------------------ o que o agente escreve
def registro(regiao='braco', acao='Attack1', **extra):
    return dict(autor='sessao A', escopo=dict(acoes=[acao], regioes=[regiao])) | extra


def parametro(nome='angulo_cotovelo', alvo=ANGULO, unidade=UNIDADE, **extra):
    return dict(nome=nome, alvo=alvo, valor=alvo, unidade=unidade, janela=JANELA, metodo='medida no quadro', detector='fixture', origem='teste') | extra


def completo():
    return registro(parametros=[parametro()],
                    restricoes=[dict(texto=RESTRICAO, alcance='global', origem='teste'),
                                dict(texto='limite temporal do emissor', alcance='local', origem=ORIGEM, parametro='pico_ms', max=LIMITE_MS, unidade='ms')],
                    pendencias=[PENDENTE])


def rejeitado():
    return registro(intervencao=TENTATIVA, parametros=[parametro('giro_ombro', 40)], rejeicao=dict(motivo='abriu o ombro demais qz12'))


def evidencia(nome, **depende):
    return dict(nome=nome, arquivo=f'trabalho/{nome}.png', diz=f'visto em {nome}', depende=depende)


def com_provas(a, p):
    """Três provas, cada uma presa só ao que a sustenta."""
    (p / 'trabalho').mkdir(exist_ok=True)
    for k in ('pv_cor', 'pv_anim', 'pv_vfx'):
        (p / 'trabalho' / f'{k}.png').write_bytes(k.encode())
    (p / 'original' / 'corpo.tex').write_bytes(b'cor-1')
    (p / 'original' / 'attack1.anm').write_bytes(b'anm-1')
    (p / 'original' / 'fx.bin').write_bytes(bin_de_efeito('a.tex'))
    a.gravado('um', registro(evidencias=[evidencia('pv_cor', textura=['corpo']), evidencia('pv_anim', rig=['corpo'], animacao=['attack1']),
                                         evidencia('pv_vfx', rig=['corpo'], emissor=['sistema_qz*'])]))


def bin_de_efeito(tex):
    from forja import formatos as fm, vfx
    b = object.__new__(fm.Bin)
    b.versao, b.links, b.cauda, b.entradas = 3, [], b'', []
    vfx.criar(b, 'Sistema_qz', [vfx.emissor('brilho', tex)], 'fixtures/fx')
    return fm._nucleo().bin_gravar(3, [], [(e.hash, e.classe, e.dado) for e in b.entradas], b'')


def vencidas(saida):
    return {z['id'].partition(':')[2]: z['estado'] for z in saida['evidencias']['itens']}


def parametros_de(saida):
    return [x for r in saida['registros'] for x in r['parametros']]


# ------------------------------------------------------------------ leitura genérica
def dicionarios(o):
    if isinstance(o, dict):
        yield o
        o = list(o.values())
    if isinstance(o, list):
        for x in o:
            yield from dicionarios(x)


def texto(o):
    return json.dumps(o, ensure_ascii=False)


# ------------------------------------------------------------------ fixtures e processos
class Area:
    def __init__(self, raiz):
        self.raiz, self.skins, self.casa, self.n = raiz, raiz / 'skins', raiz / 'casa', 0
        self.casa.mkdir()
        self.skins.mkdir()

    def env(self):
        return dict(PATH=os.environ.get('PATH', ''), HOME=str(self.casa), XDG_CACHE_HOME=str(self.casa / 'cache'), TMPDIR=str(self.casa),
                    FORJA_SKINS=str(self.skins), FORJA_SEM_REDE='1', PYTHONPATH=str(RAIZ), PYTHONDONTWRITEBYTECODE='1')

    def cmd(self, *args, antes=''):
        programa = ['-c', antes + '\nimport runpy, sys\nsys.argv[0] = "forja"\nrunpy.run_module("forja", run_name="__main__")'] if antes else ['-m', 'forja']
        return [sys.executable, '-B', *programa, 'estado', *args]

    def rodar(self, *args, antes=''):
        return subprocess.run(self.cmd(*args, antes=antes), cwd=RAIZ, env=self.env(), capture_output=True, text=True, timeout=60)

    def ok(self, *args):
        r = self.rodar(*args)
        assert r.returncode == 0, f'{" ".join(args)} -> {r.returncode}: {(r.stderr or r.stdout)[-500:]}'
        return r.stdout

    def projeto(self, nome, pedido='cotovelo', fala=FALA):
        p = self.skins / nome
        (p / 'original').mkdir(parents=True)
        (p / 'skin.toml').write_text('campeao = "arraia"\netapas = ' + json.dumps(list(ETAPAS)) + '\n')
        for etapa in ETAPAS:
            (p / etapa).write_text(f'# {etapa}\n')
        (p / 'original' / 'corpo.skl').write_bytes(b'rig-1')
        self.ok('iniciar', nome)
        self.ok('pedido', nome, pedido, fala, '--clipes', 'Attack1')
        return p

    def retomar(self, nome, pedido='cotovelo', *filtros):
        saida = self.ok('retomar', nome, '--pedido', pedido, *filtros, '--json')
        return json.loads(saida)

    def arquivo(self, dados):
        self.n += 1
        f = self.raiz / f'registro{self.n}.json'
        f.write_text(json.dumps(dados, ensure_ascii=False), encoding='utf8')
        return f

    def args_registrar(self, nome, dados, revisao, pedido='cotovelo'):
        return ('registrar', nome, '--pedido', pedido, '--arquivo', str(self.arquivo(dados)), '--revisao', str(revisao), '--json')

    def registrar(self, nome, dados, pedido='cotovelo'):
        revisao = self.retomar(nome, pedido)['revisao']
        return self.rodar(*self.args_registrar(nome, dados, revisao, pedido))

    def gravado(self, nome, dados, pedido='cotovelo'):
        r = self.registrar(nome, dados, pedido)
        assert r.returncode == 0, f'registrar -> {r.returncode}: {(r.stderr or r.stdout)[-500:]}'
        return json.loads(r.stdout)

    def construir(self, nome):
        return subprocess.run([sys.executable, '-B', '-m', 'forja', 'construir', nome], cwd=RAIZ, env=self.env(), capture_output=True, text=True, timeout=120)


@contextmanager
def area():
    with tempfile.TemporaryDirectory() as d:
        yield Area(Path(d).resolve())


def arvore(p):
    return {str(f.relative_to(p)): f.read_bytes() for f in sorted(p.rglob('*')) if f.is_file()}


def sem_trava(arquivos):
    return {k: v for k, v in arquivos.items() if k != '.decisoes/.trava'}


# ------------------------------------------------------------------ casos
def teste_outro_processo_recupera_todos_os_campos_so_com_projeto_e_id():
    with area() as a:
        a.projeto('um')
        a.gravado('um', completo())
        a.gravado('um', rejeitado())
        r = a.retomar('um')
        t = texto(r)
        for esperado in (FALA, RESTRICAO, ORIGEM, TENTATIVA, PENDENTE, 'attack1', 'braco'):
            assert esperado in t, f'B não recuperou {esperado!r}'
        x, = [x for x in parametros_de(r) if x['nome'] == 'angulo_cotovelo']
        assert (x['alvo'], x['unidade'], x['janela']) == (ANGULO, UNIDADE, JANELA), x
        z, = [z for z in r['restricoes'] if z['parametro'] == 'pico_ms']
        assert (z['max'], z['unidade'], z['origem']) == (LIMITE_MS, 'ms', ORIGEM), z
        assert any(y['rejeicao'] and y['intervencao'] == TENTATIVA for y in r['registros']), 'tentativa rejeitada sem o porquê'
        assert PENDENTE in r['pedidos'][0]['pendencias']


def teste_retomar_so_le():
    with area() as a:
        p = a.projeto('um')
        a.gravado('um', completo())
        antes = arvore(p)
        a.retomar('um')
        a.retomar('um', 'cotovelo', '--acao', 'Attack1', '--regiao', 'braco')
        assert arvore(p) == antes, 'retomar gravou no projeto'


def teste_saida_em_texto_traz_o_que_nao_se_pode_reabrir():
    with area() as a:
        a.projeto('um')
        a.gravado('um', completo())
        a.gravado('um', rejeitado())
        t = a.ok('retomar', 'um', '--pedido', 'cotovelo')
        assert all(x in t for x in (FALA, RESTRICAO, PENDENTE, 'qz12', str(ANGULO), UNIDADE)), t[:600]


def teste_tentativa_rejeitada_repetida_e_sinalizada():
    with area() as a:
        a.projeto('um')
        velho = a.gravado('um', rejeitado())['id']
        r = a.gravado('um', registro(intervencao=TENTATIVA + ' de novo', parametros=[parametro('giro_ombro', 40)]))
        c, = [c for c in r['conflitos'] if c['tipo'] == 'ja_rejeitado']
        assert velho in c['registros'] and 'qz12' in c['texto'], c
        t = a.retomar('um')
        assert t['livre'] is False and t['proximo']['comando'] is None, t['proximo']


def teste_parametro_fora_do_limite_temporal_conflita():
    with area() as a:
        a.projeto('um')
        a.gravado('um', completo())
        r = a.gravado('um', registro(parametros=[parametro('pico_ms', LIMITE_MS + 100, 'ms')]))
        assert [c['tipo'] for c in r['conflitos']] == ['restricao'], r['conflitos']


def teste_textura_vence_so_as_provas_de_textura():
    with area() as a:
        p = a.projeto('um')
        com_provas(a, p)
        assert vencidas(a.retomar('um')) == dict.fromkeys(('pv_cor', 'pv_anim', 'pv_vfx'), 'valida')
        (p / 'original' / 'corpo.tex').write_bytes(b'cor-2')
        assert vencidas(a.retomar('um')) == dict(pv_cor='vencida', pv_anim='valida', pv_vfx='valida')


def teste_rig_vence_animacao_e_emissor():
    with area() as a:
        p = a.projeto('um')
        com_provas(a, p)
        (p / 'original' / 'corpo.skl').write_bytes(b'rig-2')
        assert vencidas(a.retomar('um')) == dict(pv_cor='valida', pv_anim='vencida', pv_vfx='vencida')


def teste_emissor_alterado_vence_so_a_prova_dele():
    with area() as a:
        p = a.projeto('um')
        com_provas(a, p)
        (p / 'original' / 'fx.bin').write_bytes(bin_de_efeito('b.tex'))
        assert vencidas(a.retomar('um')) == dict(pv_cor='valida', pv_anim='valida', pv_vfx='vencida')


def teste_arquivo_da_prova_substituido_ou_removido_vence():
    with area() as a:
        p = a.projeto('um')
        com_provas(a, p)
        (p / 'trabalho' / 'pv_cor.png').write_bytes(b'outra imagem')
        (p / 'trabalho' / 'pv_anim.png').unlink()
        assert vencidas(a.retomar('um')) == dict(pv_cor='vencida', pv_anim='vencida', pv_vfx='valida')


def teste_prova_de_alvo_inexistente_e_recusada():
    with area() as a:
        p = a.projeto('um')
        (p / 'trabalho').mkdir()
        (p / 'trabalho' / 'pv.png').write_bytes(b'pv')
        antes = arvore(p)
        r = a.registrar('um', registro(evidencias=[evidencia('pv', textura=['nao_existe'])]))
        assert r.returncode == 1 and sem_trava(arvore(p)) == sem_trava(antes), (r.returncode, r.stdout[-300:])


def teste_projetos_e_pedidos_isolados():
    with area() as a:
        a.projeto('um')
        a.projeto('dois', fala='pedido do projeto dois qz20')
        a.ok('pedido', 'um', 'outro', 'pedido vizinho qz21')
        dados = completo()
        dados['restricoes'] = []                                       # restrição global vale para o projeto todo, de propósito
        a.gravado('um', dados)
        for r in (a.retomar('dois'), a.retomar('um', 'outro')):
            assert not any(x in texto(r) for x in (FALA, PENDENTE, 'angulo_cotovelo')), texto(r)[:400]
        assert 'qz20' not in texto(a.retomar('um')) and 'qz21' not in texto(a.retomar('um'))


def teste_filtros_de_acao_e_regiao():
    with area() as a:
        a.projeto('um')
        a.gravado('um', completo())
        a.gravado('um', registro('perna', 'Run', pendencias=['joelho na corrida qz30']))
        a.gravado('um', registro('braco', 'Run', pendencias=['mão na corrida qz31']))
        ver = lambda *f: texto(a.retomar('um', 'cotovelo', *f)['registros'])
        t = ver('--acao', 'Attack1', '--regiao', 'braco')
        assert PENDENTE in t and 'qz30' not in t and 'qz31' not in t, t[:400]
        t = ver('--acao', 'Run', '--regiao', 'perna')
        assert 'qz30' in t and PENDENTE not in t and 'qz31' not in t, t[:400]
        assert all(x in ver() for x in (PENDENTE, 'qz30', 'qz31'))
        assert RESTRICAO in texto(a.retomar('um', 'cotovelo', '--regiao', 'perna')['restricoes']), 'restrição global some ao filtrar'
        assert a.rodar('retomar', 'um', '--pedido', 'cotovelo', '--regiao', 'asinha_qz', '--json').returncode == 1


def teste_substituicao_troca_o_valor_e_mantem_a_restricao():
    with area() as a:
        a.projeto('um')
        velho = a.gravado('um', completo())['id']
        a.gravado('um', registro(substitui=[velho], parametros=[parametro(alvo=23.75)]))
        r = a.retomar('um')
        assert [x['alvo'] for x in parametros_de(r) if x['nome'] == 'angulo_cotovelo'] == [23.75] and velho in r['substituidos']
        assert RESTRICAO in texto(r['restricoes']), 'substituir o registro apagou a restrição aprovada'
        assert not r['conflitos'], r['conflitos']
        h = a.ok('retomar', 'um', '--pedido', 'cotovelo', '--historico', '--json')
        assert velho in h and str(ANGULO) in h


def teste_repetir_o_mesmo_registro_nao_duplica():
    with area() as a:
        a.projeto('um')
        um, dois = a.gravado('um', completo()), a.gravado('um', completo())
        assert (dois['id'], dois['gravado'], dois['revisao']) == (um['id'], False, um['revisao']), dois


def teste_sem_autoaprovacao():
    with area() as a:
        p = a.projeto('um')
        for extra in (dict(situacao='aprovado'), dict(veredito=dict(juizo='aprovado')), dict(etapa=dict(nome='aprovado', provada_por=[]))):
            assert a.registrar('um', registro(**extra)).returncode == 1, extra
        a.gravado('um', registro(etapa=dict(nome='feito', provada_por=[])))
        r = a.retomar('um')
        assert r['pedidos'][0]['etapas'][0]['estado'] == 'declarada', 'etapa sem prova virou provada'
        e = json.loads((p / 'estado.json').read_text())
        assert [x['situacao'] for x in e['pedidos']] == ['aberto'] and not e['vereditos']
        assert a.rodar('pode', 'um').returncode != 0, 'o portão abriu sem prova nem crítica'


def teste_concorrencia_nao_perde_escrita():
    with area() as a:
        a.projeto('um')
        rev = a.retomar('um')['revisao']
        marcas = [f'concorrente qz4{i}' for i in range(6)]
        comandos = [a.cmd(*a.args_registrar('um', registro(pendencias=[m]), rev)) for m in marcas]
        filhos = [subprocess.Popen(c, cwd=RAIZ, env=a.env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for c in comandos]
        saidas = [f.communicate(timeout=90) for f in filhos]
        venceram = [m for f, m in zip(filhos, marcas) if f.returncode == 0]
        t = texto(a.retomar('um'))
        assert len(venceram) == 1, f'{len(venceram)} escritas sobre a mesma revisão: {saidas[0][1][-300:]}'
        assert venceram[0] in t and not any(m in t for m in marcas if m != venceram[0])
        for f, (saida, erro) in zip(filhos, saidas):
            assert f.returncode == 0 or f.returncode == 3 and json.loads(saida)['erro'] == 'revisao' and 'Traceback' not in erro, (f.returncode, erro[-300:])


def teste_revisao_velha_e_recusada_sem_gravar():
    with area() as a:
        p = a.projeto('um')
        rev = a.retomar('um')['revisao']
        a.gravado('um', completo())
        antes = arvore(p)
        r = a.rodar(*a.args_registrar('um', registro(pendencias=['qz50']), rev))
        assert r.returncode == 3 and arvore(p) == antes, (r.returncode, r.stdout[-300:])


CORTE = 'import os, signal, pathlib\n_troca = pathlib.Path.replace\ndef corta(origem, destino):\n    if pathlib.Path(destino).name.endswith(SUFIXO): os.kill(os.getpid(), signal.SIGKILL)\n    return _troca(origem, destino)\npathlib.Path.replace = corta'


def _interrompe(sufixo):
    with area() as a:
        a.projeto('um')
        a.gravado('um', completo())
        antes = a.retomar('um')
        dados = registro(pendencias=['escrita cortada qz60'])
        r = a.rodar(*a.args_registrar('um', dados, antes['revisao']), antes=CORTE.replace('SUFIXO', repr(sufixo)))
        assert r.returncode == -9, f'o ponto de interrupção não foi atingido (saída {r.returncode}: {r.stderr[-200:]})'
        depois = a.retomar('um')
        a.gravado('um', dados)
        return antes, depois, a.retomar('um')


def teste_interrupcao_antes_do_registro_preserva_o_anterior():
    antes, depois, fim = _interrompe('.registro')
    assert depois == antes and 'qz60' in texto(fim)


def teste_interrupcao_antes_do_indice_nao_perde_o_registro():
    antes, depois, fim = _interrompe('estado.json')
    assert depois['revisao'] == antes['revisao'] and any(z['tipo'] == 'fora_do_indice' for z in depois['lacunas']) and 'qz60' in texto(depois), depois['lacunas']
    assert not any(z['tipo'] == 'fora_do_indice' for z in fim['lacunas']) and texto(fim['registros']).count('qz60') == 1, fim['lacunas']


def teste_entrada_invalida_nao_grava():
    with area() as a:
        p = a.projeto('um')
        rev = a.retomar('um')['revisao']
        antes = arvore(p)
        ruim = a.raiz / 'ruim.json'
        ruim.write_text('{"parametros": [')
        for args in (('registrar', 'um', '--pedido', 'cotovelo', '--arquivo', str(ruim), '--revisao', str(rev), '--json'),
                     a.args_registrar('um', completo(), rev, pedido='nao_existe'),
                     a.args_registrar('um', registro(campo_estranho=1), rev),
                     a.args_registrar('um', registro(parametros=[parametro(alvo=[30, 10])]), rev)):
            r = a.rodar(*args)
            assert r.returncode != 0 and 'Traceback' not in r.stderr, (args[:4], r.returncode, r.stderr[-300:])
        assert sem_trava(arvore(p)) == sem_trava(antes)


def teste_parametro_sem_unidade_fica_declarado_como_desconhecido():
    with area() as a:
        a.projeto('um')
        x = parametro()
        del x['unidade']
        r = a.gravado('um', registro(parametros=[x]))
        assert 'parametros[0].unidade' in r['desconhecidos'], r['desconhecidos']
        assert any(z['tipo'] == 'desconhecido' and 'unidade' in z['texto'] for z in a.retomar('um')['lacunas'])


# ------------------------------------------------------------------ fluxo normal: ./f construir usa a memória
ETAPA_LE = """import os
from pathlib import Path
from forja.operacao import parametro
d = Path(os.environ['FORJA_PROJETO']) / 'trabalho/pacote'
d.mkdir(parents=True, exist_ok=True)
(d / 'angulo.txt').write_text(str(parametro('angulo_cotovelo', 20.0)))
"""


def teste_construir_sem_registro_segue_funcionando():
    with area() as a:
        a.projeto('um')
        r = a.construir('um')
        assert r.returncode == 0 and 'Traceback' not in r.stderr, f'{r.returncode}: {(r.stderr or r.stdout)[-400:]}'


def teste_construir_consome_o_parametro_e_mostra_a_memoria():
    with area() as a:
        p = a.projeto('um')
        (p / '03_animacao.py').write_text(ETAPA_LE)
        a.gravado('um', completo())
        a.gravado('um', rejeitado())
        antes = a.retomar('um')['revisao']
        r = a.construir('um')
        assert r.returncode == 0, f'{r.returncode}: {(r.stderr or r.stdout)[-400:]}'
        assert (p / 'trabalho/pacote/angulo.txt').read_text() == str(ANGULO), 'a etapa usou o padrão e ignorou a memória'
        assert all(x in r.stderr for x in (RESTRICAO, 'qz12', PENDENTE)), f'construir não disse o que já estava decidido: {r.stderr[-500:]}'
        depois = a.retomar('um')
        assert depois['revisao'] > antes and 'construir' in texto(depois), 'a operação não ficou registrada'


def teste_construcao_com_valor_velho_nao_passa_no_portao():
    with area() as a:
        p = a.projeto('um')
        (p / '03_animacao.py').write_text(ETAPA_LE)
        velho = a.gravado('um', completo())['id']
        r = a.construir('um')
        assert r.returncode == 0, f'{r.returncode}: {(r.stderr or r.stdout)[-400:]}'
        a.gravado('um', registro(substitui=[velho], parametros=[parametro(alvo=23.75)]))
        assert a.rodar('pode', 'um').returncode != 0
        # Sem validação o `pode` para antes da memória. A recusa que o portão usa depois dela é cobrada direto, em outro processo.
        codigo = 'from forja import estado, operacao\nprint(operacao.recusas(estado, estado.pasta("um"), None, ["cotovelo"])[0])'
        r = subprocess.run([sys.executable, '-B', '-c', codigo], cwd=RAIZ, env=a.env(), capture_output=True, text=True, timeout=60)
        assert r.returncode == 0 and 'angulo_cotovelo' in r.stdout and '--desde 03_animacao.py' in r.stdout, (r.stdout + r.stderr)[-500:]


def teste_construir_interrompido_e_conferido_depois():
    with area() as a:
        p = a.projeto('um')
        (p / '03_animacao.py').write_text('import os, signal\nos.kill(os.getppid(), signal.SIGKILL)\n')
        a.gravado('um', completo())
        r = a.construir('um')
        assert r.returncode == -9, f'{r.returncode}: {(r.stderr or r.stdout)[-400:]}'
        (p / '03_animacao.py').write_text('# retomado\n')
        r = a.construir('um')
        assert r.returncode == 0 and 'interrompida' in r.stderr, f'{r.returncode}: {r.stderr[-400:]}'
        h = a.ok('retomar', 'um', '--pedido', 'cotovelo', '--historico', '--json')       # resolvida pela repetição: sai do vigente, fica no histórico
        assert 'construir 01_malha.py 02_textura.py 03_animacao.py 04_efeitos.py: interrompida' in h, 'a interrupção não ficou na memória'


if __name__ == '__main__':
    testes = [(n, f) for n, f in list(globals().items()) if n.startswith('teste_') and callable(f)]
    passaram = 0
    for nome, f in testes:
        try:
            f()
            passaram += 1
            print('ok', nome)
        except Exception as e:
            print('FALHOU', nome, type(e).__name__, str(e)[:300].replace('\n', ' '))
    print(f'{passaram}/{len(testes)} passaram')
    sys.exit(passaram != len(testes))
