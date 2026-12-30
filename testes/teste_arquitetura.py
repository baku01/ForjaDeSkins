"""Contrato de camadas (docs/ARQUITETURA.md), lido do código com `ast`, sem importar nada da Forja.

Três regras: camada só importa a própria ou uma de baixo; o domínio não lê arquivo, não imprime e não encerra o processo;
não há importação circular. O que já viola está em `arquitetura_excecoes.json`, e a lista só pode encolher:
violação nova reprova, e violação resolvida também, até sair da lista (`python testes/teste_arquitetura.py --gravar`).
"""
import ast
import json
import sys
from collections import Counter
from importlib.util import resolve_name
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1] / 'forja'
EXCECOES = Path(__file__).with_name('arquitetura_excecoes.json')

# de baixo para cima
CAMADAS = {
    'nucleo': 'formatos transformacoes',
    'dominio': '__init__ esqueleto anatomia medidas animacao atuacao malha escultura formas pintura tecido vfx efeitos catalogo_termos base base.medir base.regua_cor '
               'base.dicionario decisao decisao.ajuste decisao.sinais decisao.sequencias decisao.intencao',
    'adaptadores': 'projeto grafo nomes folhas base.banco base.pacote base.procedencia blender.acabar blender.colisao blender.ponte '
                   'blender.render decisao.memoria referencias.prancha',
    'casos': 'arcos base.catalogo base.consulta base.cor base.direcao base.efeitos_censo base.efeitos_pranchas base.efeitos_resumo '
             'base.estatistica base.extrair base.percepcao base.relatorio base.trocas base.ver base.video catalogo catalogo_investigacao '
             'catalogo_partes catalogo_visual chao conferir contato decisao.braco decisao.cores decisao.corrida decisao.demonstracao '
             'decisao.diagnostico decisao.exemplo decisao.fase_visual decisao.intervencao decisao.local decisao.movimento '
             'decisao.observacao decisao.previas decisao.prova_local decisao.recortes decisao.referencias decisao.validacao deforma '
             'dorso empacotar estado estilo estrutura estudo funcional imagens inspecao inventario investiga movimento percepcao pernas '
             'portao previa_vfx protecao cena_validacao qualidade referencias referencias.angulos referencias.animacoes referencias.busca referencias.render '
             'regua regua_vfx ritmo rosto trajeto virada',
    'interface': '__main__ cli base.comandos decisao.comandos referencias.comandos',
}

# Acervo integral. Sem condição de existência: módulo listado que sumir reprova, como qualquer outro.
CAMADAS['casos'] += ' integral integral_medidas catalogo_integral acervo_forma acervo_vfx acervo_movimento catalogo_ranking catalogo_comparacao'

# Validação temporal: a conta é pura (domínio); quem lê projeto e monta item é caso de uso.
CAMADAS['dominio'] += ' temporal'
CAMADAS['casos'] += ' relacoes material_validacao matriz_validacao'

# Deformação: superfície e tempo são conta pura; o resto lê funcional, folhas ou projeto.
CAMADAS['dominio'] += ' deformacoes deformacoes.superficie deformacoes.tempo deformacoes.bracos'
CAMADAS['casos'] += ' deformacoes.medir deformacoes.projeto deformacoes.prancha deformacoes.prancha_acervo deformacoes.mapa acervo_deformacao'

# Memória, assinaturas e efeitos: a medida de imagem é conta pura; a cache de assinaturas lê disco; o resto junta projeto e acervo.
CAMADAS['dominio'] += ' medidas_vfx'
# Visão 2D: medidas de imagem sobre arrays prontos. Quem desenha e entrega os pixels é `visor_render`.
CAMADAS['dominio'] += ' visao'
CAMADAS['adaptadores'] += ' assinaturas visor_cache base.colorimetria'
CAMADAS['casos'] += ' operacao decisao.retomada ensaio_vfx linha_vfx recorte_acao'

# Varredura: todo quadro de todo clipe que o jogo toca, e a régua dela nas skins da Riot. Proporções: a medida, o acervo e a validação.
CAMADAS['casos'] += ' varredura impacto base.varredura proporcoes acervo_proporcoes validacao_proporcoes'

# O visor atende HTTP e a CLI. Os casos de uso reúnem acervo, renderização e medidores da Forja.
CAMADAS['interface'] += ' visor visor_exportacao visor_http'
CAMADAS['casos'] += ' visor_acervo visor_render visor_metricas visor_pacote visor_modelo visor_vivo visor_efeito catalogo_recursos catalogo_disponibilidade construcao decisao.procedencia visor_mudancas visor_projecao visor_catalogo acompanhamento'


# O ciclo: uma volta por clipe.
CAMADAS['casos'] += ' ver ver_folha medida_clipe'
CAMADAS['casos'] += ' ficha tamanhos'

def modulos():
    r = {}
    for p in RAIZ.rglob('*.py'):
        n = '.'.join(p.relative_to(RAIZ).with_suffix('').parts)
        r[(n[:-9] or '__init__') if n.endswith('__init__') else n] = p
    return r


def chamadas(arvore, herdados=None):
    """Resolve os nomes importados, inclusive abreviações como np e db."""
    aliases = dict(herdados or {})
    locais, filhos = [], []
    fila = [arvore]
    while fila:
        x = fila.pop()
        if x is not arvore and isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            filhos.append(x)
            continue
        fila.extend(reversed(list(ast.iter_child_nodes(x))))
        if isinstance(x, ast.Import):
            for a in x.names:
                raiz = a.name.split('.')[0]
                aliases[a.asname or raiz] = a.name if a.asname else raiz
        elif isinstance(x, ast.ImportFrom) and x.module:
            aliases.update((a.asname or a.name, x.module + '.' + a.name) for a in x.names)
        elif isinstance(x, ast.Call):
            locais.append(x)
    for x in locais:
        f = x.func
        if isinstance(f, ast.Name):
            yield x, aliases.get(f.id, f.id)
        elif isinstance(f, ast.Attribute):
            dono = f.value.id if isinstance(f.value, ast.Name) else ''
            yield x, aliases.get(dono, dono) + '.' + f.attr
    for filho in filhos:
        yield from chamadas(filho, aliases)


def importados(n, p, mods):
    pacote = n.split('.') if p.name == '__init__.py' and n != '__init__' else n.split('.')[:-1]
    r = set()
    arvore = ast.parse(p.read_text(encoding='utf8'))
    for x, nome in chamadas(arvore):
        if nome in ('importlib.import_module', 'import_module'):
            kw = {k.arg: k.value for k in x.keywords}
            alvo = x.args[0] if x.args else kw.get('name')
            if not isinstance(alvo, ast.Constant) or not isinstance(alvo.value, str):
                continue
            modulo = alvo.value
            if modulo.startswith('.'):
                base = x.args[1] if len(x.args) > 1 else kw.get('package')
                if isinstance(base, ast.Constant) and isinstance(base.value, str):
                    origem = base.value
                elif isinstance(base, ast.Name) and base.id == '__package__':
                    origem = '.'.join(['forja', *pacote])
                else:
                    continue
                try:
                    modulo = resolve_name(modulo, origem)
                except ImportError:
                    continue
            if modulo.startswith('forja.'):
                r.add(modulo[6:])
    for x in ast.walk(arvore):
        if isinstance(x, ast.ImportFrom):
            partes = (x.module or '').split('.') if x.module else []
            if x.level:
                partes = pacote[:len(pacote) - x.level + 1] + partes
            elif partes[:1] == ['forja']:
                partes = partes[1:]
            else:
                continue
            for a in x.names:
                inteiro = '.'.join(partes + [a.name])
                r.add(inteiro if inteiro in mods else '.'.join(partes))
        elif isinstance(x, ast.Import):
            r.update(a.name[6:] for a in x.names if a.name.startswith('forja.'))
    return {a for a in r if a in mods and a != n}


def efeitos_de_fora(p):
    """O que o domínio não pode fazer: ler ou gravar arquivo, abrir banco, imprimir, encerrar o processo."""
    r = []
    arvore = ast.parse(p.read_text(encoding='utf8'))
    for x in ast.walk(arvore):
        if isinstance(x, ast.Raise) and x.exc is not None and 'SystemExit' in ast.dump(x.exc):
            r.append('encerra')
    for _, chamada in chamadas(arvore):
        dono, _, nome = chamada.rpartition('.')
        if nome == 'print':
            r.append('imprime')
        elif (dono, nome) in (('sys', 'exit'), ('os', '_exit')):
            r.append('encerra')
        elif (nome in ('open', 'read_text', 'read_bytes', 'write_text', 'write_bytes') or chamada == 'sqlite3.connect'
              or dono == 'numpy' and nome in ('load', 'save', 'savez', 'savez_compressed')):
            r.append('arquivo')
    return r


def ciclos(g):
    """Componentes fortemente conexos com mais de um módulo (Tarjan)."""
    ordem, baixo, pilha, na, r = {}, {}, [], set(), []

    def ir(v):
        ordem[v] = baixo[v] = len(ordem)
        pilha.append(v)
        na.add(v)
        for w in sorted(g[v]):
            if w not in ordem:
                ir(w)
                baixo[v] = min(baixo[v], baixo[w])
            elif w in na:
                baixo[v] = min(baixo[v], ordem[w])
        if baixo[v] == ordem[v]:
            c = []
            while not c or c[-1] != v:
                c.append(pilha.pop())
                na.discard(c[-1])
            if len(c) > 1:
                r.append(' '.join(sorted(c)))

    for v in sorted(g):
        if v not in ordem:
            ir(v)
    return r


def levantar():
    mods = modulos()
    camada = {m: (i, c) for i, (c, nomes) in enumerate(CAMADAS.items()) for m in nomes.split()}
    assert not set(mods) - set(camada), f'declare a camada em CAMADAS: {sorted(set(mods) - set(camada))}'
    assert not set(camada) - set(mods), f'módulo de CAMADAS que não existe mais: {sorted(set(camada) - set(mods))}'
    g = {n: importados(n, p, mods) for n, p in mods.items()}
    return {
        'sobe_de_camada': sorted(f'{a} -> {b}' for a in g for b in g[a] if camada[b][0] > camada[a][0]),
        'dominio_impuro': sorted(f'{m}: {e}' for m, p in mods.items() if camada[m][1] == 'dominio' for e in efeitos_de_fora(p)),
        'ciclos': sorted(ciclos(g)),
    }


def conferir(gravar=False):
    atual = levantar()
    if not gravar or EXCECOES.exists():
        aceito = json.loads(EXCECOES.read_text(encoding='utf8'))
        for regra, lista in atual.items():
            antes, depois = Counter(aceito[regra]), Counter(lista)
            if depois - antes:
                raise AssertionError(f'{regra}, violação nova: {sorted((depois - antes).elements())}')
            if not gravar and antes - depois:
                raise AssertionError(f'{regra}, resolvida (rode com --gravar para tirar da lista): {sorted((antes - depois).elements())}')
    if gravar:
        EXCECOES.write_text(json.dumps(atual, ensure_ascii=False, indent=1) + '\n', encoding='utf8')
    return atual


def teste_camadas_so_melhoram():
    conferir()


def teste_gravar_so_reduz_excecoes():
    from tempfile import TemporaryDirectory
    from unittest.mock import patch
    with TemporaryDirectory() as pasta:
        raiz = Path(pasta)
        arquivo = raiz / 'medidas.py'
        lista = raiz / 'excecoes.json'
        (raiz / 'cli.py').touch()
        with patch.dict(globals(), RAIZ=raiz, EXCECOES=lista, CAMADAS={'dominio':'medidas', 'interface':'cli'}):
            arquivo.write_text('open("antigo")')
            conferir(True)
            original = lista.read_bytes()
            for linha, erro in [
                ('open("novo")', 'medidas: arquivo'),
                ('import sqlite3 as db; db.connect("x")', 'medidas: arquivo'),
                ('from sqlite3 import connect as abrir; abrir("x")', 'medidas: arquivo'),
                ('from sys import exit as sair; sair()', 'medidas: encerra'),
                ('from importlib import import_module; import_module("forja.cli")', 'medidas -> cli'),
                ('import importlib as lib; lib.import_module("forja.cli")', 'medidas -> cli'),
                ('from importlib import import_module; import_module(name="forja.cli")', 'medidas -> cli'),
                ('import importlib; importlib.import_module(".cli", "forja")', 'medidas -> cli'),
                ('import_module(name=".cli", package=__package__)', 'medidas -> cli'),
                ('def a():\n import importlib as lib\n lib.import_module("forja.cli")\ndef b():\n import math as lib', 'medidas -> cli'),
                ('def a():\n import sqlite3 as db\n db.connect("x")\ndef b():\n import math as db', 'medidas: arquivo'),
                ('from . import cli', 'medidas -> cli'),
            ]:
                arquivo.write_text('open("antigo")\n' + linha)
                for gravar in (False, True):
                    try:
                        conferir(gravar)
                    except AssertionError as e:
                        assert erro in str(e) and lista.read_bytes() == original
                    else:
                        raise AssertionError(linha)
            arquivo.write_text('')
            conferir(True)
            assert conferir()['dominio_impuro'] == []


if __name__ == '__main__':
    print('ok', {k: len(v) for k, v in conferir('--gravar' in sys.argv).items()})
