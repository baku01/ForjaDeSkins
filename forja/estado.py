"""Estado de uma skin: o que o dono pediu, aprovou e rejeitou. `./f estado ...`

  ./f estado iniciar NOME                               cria skins/NOME/estado.json
  ./f estado pedido  NOME ID "fala literal" [--clipes run attack1]
  ./f estado veredito NOME ID aprovado|rejeitado "fala literal do dono"
  ./f estado situacao [NOME]                            resumo curto para começar a sessão

O que ele NÃO prova: que a frase foi mesmo do dono.
"""
import argparse
import ast
import json
import os
import re
import sys
import tomllib
from datetime import datetime
from functools import lru_cache, wraps
from pathlib import Path
try:
    import fcntl
except ImportError:                                                     # Windows: sem trava
    fcntl = None
from . import assinaturas
from .assinaturas import arquivos as _arquivos, assinar as _assinatura, construido as _construido, fontes, marca, pacote as _pacote

SKINS = Path(os.environ.get('FORJA_SKINS') or Path(__file__).resolve().parents[1] / 'skins')


def agora():
    return datetime.now().isoformat(timespec='microseconds')                    # a ordem das duas passagens sai daqui: em segundos, empatava


RAIZ = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=256)
def _importacoes(f, fonte):
    """Resolve a sintaxe sem executar a etapa, inclusive imports dentro de funções."""
    try:
        arvore = ast.parse(fonte)
    except SyntaxError as x:
        sys.exit(f'{f}, linha {x.lineno}: erro de sintaxe. Conserte e construa de novo')
    nomes = []
    for n in ast.walk(arvore):
        if isinstance(n, ast.Import):
            nomes.extend((0, a.name) for a in n.names)
        elif isinstance(n, ast.ImportFrom):
            if n.module:
                nomes.append((n.level, n.module))
            nomes.extend((n.level, '.'.join(filter(None, (n.module, a.name)))) for a in n.names if a.name != '*')
    return nomes


def clipes_de(p, f, fonte):
    """Os arquivos de `clipes/`, quando `f` é código da skin que percorre essa pasta: são carregados rodando, e nenhum `import` os mostra."""
    if not f.is_relative_to(p) or b'clipes' not in fonte or not any(isinstance(n, ast.Constant) and n.value == 'clipes' for n in ast.walk(ast.parse(fonte))):
        return []
    return sorted((p / 'clipes').rglob('*.py'))


def _dependencias(p, etapa):
    # A etapa roda com o diretório dela e o repositório no caminho de busca.
    # Inclui também módulos locais disponibilizados no caminho do interpretador.
    locais = [Path(d).resolve() for d in sys.path if d and 'site-packages' not in Path(d).parts
              and not Path(d).is_relative_to(sys.base_prefix) and not Path(d).is_relative_to(sys.prefix)]
    raizes = tuple(dict.fromkeys([(p / etapa).parent, p, RAIZ, *locais]))
    vistos, fila = set(), [p / etapa]
    while fila:
        f = fila.pop()
        if f in vistos or not f.is_file():
            continue
        vistos.add(f)
        fonte = f.read_bytes()
        importa = _importacoes(f, fonte)                                   # primeiro: é quem diz o erro de sintaxe
        fila.extend(clipes_de(p, f, fonte))
        for nivel, nome in importa:
            if not nivel and nome.split('.')[0] in sys.stdlib_module_names:
                continue
            for raiz in (f.parents[nivel - 1],) if nivel else raizes:
                caminho = raiz.joinpath(*nome.split('.'))
                modulo = caminho / '__init__.py'                       # a ordem do Python: pacote, módulo, e só então a pasta sem __init__
                if not modulo.is_file():
                    modulo = caminho.with_suffix('.py')
                if modulo.is_file():
                    fila.append(modulo)
                    fila.extend(d / '__init__.py' for d in caminho.parents if d != raiz and d.is_relative_to(raiz))
                    break
    return vistos


def _nucleo():
    return [f for f in (RAIZ / 'forja').glob('forja_nucleo.*') if f.suffix in ('.so', '.pyd')]


def _config(p):
    try:
        return tomllib.loads((p / 'skin.toml').read_text(encoding='utf8'))
    except tomllib.TOMLDecodeError as x:
        sys.exit(f'{p}/skin.toml com erro de sintaxe: {x}')


def da_etapa(p, etapa):
    """Construção: fontes alcançáveis, entradas originais, extensão usada e dados declarados."""
    arquivos = _dependencias(p, etapa)
    if RAIZ / 'forja/formatos.py' in arquivos:
        arquivos.update(_nucleo())
    arquivos.update(f for f in fontes(p) if f.suffix != '.py')
    arquivos.update(_arquivos(p / 'original'))
    arquivos.update(p / f for f in _config(p).get('dependencias', {}).get(etapa, []))
    amb = {k: v for k, v in os.environ.items() if k.startswith('FORJA_')
           and k not in ('FORJA_PROJETO', 'FORJA_RASCUNHO', 'FORJA_SKINS', 'FORJA_HASHES', assinaturas.VARIAVEL)}
    return _assinatura(arquivos, amb, sys.version)


def marca_previa(p):
    """A troca do renderizador exige nova prova visual, sem apagar o histórico artístico."""
    codigo = RAIZ / 'forja'
    return _assinatura([*(codigo / 'blender').glob('*.py'), *_nucleo(),
                        *(codigo / f'{n}.py' for n in ('imagens', 'folhas', 'previa_vfx', 'percepcao',
                                                      'esqueleto', 'transformacoes', 'grafo', 'formatos', 'virada'))], marca(p))


def marca_diagnostico(p, dados=()):
    """O chamador fornece os caminhos dos resumos/bancos realmente consultados."""
    codigo = RAIZ / 'forja'
    return _assinatura([*(codigo / 'base').glob('*.py'), *(codigo / 'decisao').glob('*.py'),
                        *codigo.glob('regua*.json'), *_nucleo(), *map(Path, dados),
                        *(codigo / f'{n}.py' for n in ('qualidade', 'arcos', 'estudo', 'deforma', 'esqueleto', 'transformacoes',
                                                      'percepcao', 'ritmo', 'chao', 'dorso', 'trajeto', 'pernas'))],
                       marca(p))


def comeca(p, etapa):
    """Antes de rodar a etapa: apaga o carimbo dela e devolve a impressão do código que vai rodar."""
    d = _construido(p)
    if d.get('pacote') != _pacote(p):
        d['etapas'].clear()  # reconstruir só a última não autentica mudanças externas nas anteriores
    d['etapas'].pop(etapa, None)
    (p / 'trabalho').mkdir(exist_ok=True)
    (p / 'trabalho/construido.json').write_text(json.dumps(d, indent=1))
    return da_etapa(p, etapa)


def construiu(p, etapa, antes, inteira=True):
    """Depois de rodar. Só carimba etapa inteira (nem rascunho nem `--extra`) cujo código não mudou enquanto ela rodava."""
    d = _construido(p)
    if inteira and da_etapa(p, etapa) == antes:
        d['etapas'][etapa] = {'marca': antes, 'vez': 1 + max((x['vez'] for x in d['etapas'].values()), default=0)}
    d['pacote'] = _pacote(p)
    d['arquivos'] = sorted(f.relative_to(p).as_posix() for f in (p / 'trabalho/pacote').rglob('*') if f.is_file() and not f.name.startswith('.'))
    (p / 'trabalho/construido.json').write_text(json.dumps(d, indent=1))


def parcial(p, etapa, pacote_antes):
    """Um pedaço de `etapa` regravou o pacote (`./f ver`): só o carimbo dela cai, e as outras continuam valendo."""
    d = _construido(p)
    if d.get('pacote') != pacote_antes:
        return                                                         # já não era o pacote construído: não há o que preservar
    d['etapas'].pop(etapa, None)
    d['pacote'] = _pacote(p)
    d['arquivos'] = sorted(f.relative_to(p).as_posix() for f in _arquivos(p / 'trabalho/pacote') if not f.name.startswith('.'))
    (p / 'trabalho/construido.json').write_text(json.dumps(d, indent=1))


def desatualizadas(p):
    """Etapas do skin.toml cujo resultado no pacote não é o do código de agora. Uma etapa usa o que as anteriores gravaram: refeita uma, as seguintes envelhecem."""
    d = _construido(p)
    etapas = _config(p).get('etapas', [])
    if d.get('pacote') != _pacote(p):
        return etapas
    r, vez = [], 0
    for e in etapas:
        x = d['etapas'].get(e, {})
        if r or x.get('marca') != da_etapa(p, e) or x['vez'] < vez:
            r.append(e)
        else:
            vez = x['vez']
    return r


def hora_do_pacote(p):
    """Hora do arquivo mais novo já construído. 0 se nada foi construído."""
    return max((f.stat().st_mtime for f in (p / 'trabalho/pacote').rglob('*') if f.is_file() and not f.name.startswith('.')), default=0)


def geracao(p):
    """Identidade desta construção: muda quando o pacote é refeito, mesmo que saia byte a byte igual. A `marca` só vê o conteúdo."""
    d = p / 'trabalho'
    return _assinatura([], sorted((f.relative_to(d).as_posix(), f.stat().st_mtime_ns) for f in [*_arquivos(d / 'pacote'), d / 'construido.json'] if f.is_file()))


def pasta(nome):
    p = SKINS / Path(nome).name
    if not (p / 'skin.toml').exists():
        sys.exit(f'projeto não encontrado: {p}')
    return p


def ler(p):
    f = p / 'estado.json'
    if not f.exists():
        sys.exit(f'sem estado: rode ./f estado iniciar {p.name}')
    return json.loads(f.read_text(encoding='utf8'))


def item(e, i):
    for x in e['pedidos']:
        if x['id'] == i:
            return x
    sys.exit(f'pedido {i!r} não existe. Há: ' + ', '.join(x['id'] for x in e['pedidos']))


def gravar(p, e):
    assinaturas.trocar(p / 'estado.json', json.dumps(e, ensure_ascii=False, indent=1) + '\n')


def _um_por_vez(f):
    """Comando que lê, muda e grava: sem a trava, dois agentes ao mesmo tempo perdem o que um deles registrou."""
    @wraps(f)
    def g(a):
        with open(pasta(a.nome) / '.trava', 'a+') as h:
            if fcntl:
                fcntl.flock(h, fcntl.LOCK_EX)
            return f(a)
    return g


def vazio(nome):
    return {'esquema': 1, 'skin': nome, 'ativa': True, 'voltas': 0, 'pedidos': [], 'criticas': [], 'vereditos': []}


@_um_por_vez
def iniciar(a):
    p = pasta(a.nome)
    if (p / 'estado.json').exists():
        sys.exit('já existe: não sobrescrevo')
    gravar(p, vazio(p.name))
    print('criado', p / 'estado.json')


if __name__ == '__main__':
    main()


@_um_por_vez
def pedido(a):
    if not re.fullmatch(r'[\w.-]+', a.id):
        sys.exit('ID inválido')
    p = pasta(a.nome); e = ler(p)
    if any(x['id'] == a.id for x in e['pedidos']):
        sys.exit(f'{a.id!r} já existe. Queixa que voltou se registra com veredito ... rejeitado')
    e['pedidos'].append({'id': a.id, 'fala': a.fala, 'clipes': a.clipes, 'quando': agora(), 'situacao': 'aberto', 'rejeicoes': 0, 'prova': None})
    e['ativa'] = True
    gravar(p, e)


@_um_por_vez
def veredito(a):
    p = pasta(a.nome); e = ler(p); x = item(e, a.id)
    e['vereditos'].append({'quando': agora(), 'id': a.id, 'juizo': a.juizo, 'fala': a.fala, 'marca': marca(p)})
    if a.juizo == 'aprovado':
        x['situacao'] = 'aprovado'
    else:
        x.update(situacao='aberto', rejeicoes=x['rejeicoes'] + 1)
        if x['rejeicoes'] >= 2:
            print(f"{a.id}: rejeitado {x['rejeicoes']} vezes. A hipótese está errada: troque de mecanismo, não de número.")
    gravar(p, e)


def situacao(a):
    if not a.nome and not any(SKINS.glob('*/estado.json')):
        print('Nenhuma skin tem estado.json ainda: `./f estado iniciar NOME`, depois `pedido` com a fala dele.')
    ps = [pasta(a.nome)] if a.nome else [f.parent for f in sorted(SKINS.glob('*/estado.json'))]
    for p in ps:
        e = ler(p)
        if not (a.nome or e.get('ativa')):
            continue
        print(f"## {p.name}")
        if any(x['situacao'] == 'aberto' for x in e['pedidos']):
            print(f'Ciclo: ./f ficha {p.name} CLIPE, ./f ver {p.name} CLIPE (até 3 voltas), ./f construir {p.name} e ./f empacotar {p.name}. Veja AGENTS.md.')
        for x in e['pedidos']:
            r = f" (rejeitado {x['rejeicoes']}x)" if x['rejeicoes'] else ''
            print(f"- {'NÃO MEXER, aprovado' if x['situacao'] == 'aprovado' else 'ABERTO'}{r} {x['id']}: \"{x['fala']}\"")
        for v in e['vereditos'][-3:]:
            print(f"- ele disse em {v['quando'][:10]}, {v['juizo']}: \"{v['fala']}\"")


def main(args=None):
    z = argparse.ArgumentParser(prog='./f estado', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = z.add_subparsers(dest='c', required=True)
    def c(f, *args):
        q = s.add_parser(f.__name__); q.set_defaults(f=f)
        for n, k in args:
            q.add_argument(n, **k)
    c(iniciar, ('nome', {}))
    c(pedido, ('nome', {}), ('id', {}), ('fala', {}), ('--clipes', dict(nargs='*', default=[])))
    c(veredito, ('nome', {}), ('id', {}), ('juizo', dict(choices=['aprovado', 'rejeitado'])), ('fala', {}))
    c(situacao, ('nome', dict(nargs='?')))
    a = z.parse_args(args)
    a.f(a)


if __name__ == '__main__':
    main()
