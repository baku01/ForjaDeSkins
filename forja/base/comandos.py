"""`./f base ...`: a base de conhecimento das animações da Riot pela linha de comando."""
import json
import shutil
import sqlite3
import sys
import time
from . import BANCO, BASE

ETAPAS = ('catalogo', 'extrair', 'trocas', 'direcao', 'estatistica', 'percepcao', 'dicionario')


COMPLETA = ETAPAS + ('cor', 'vfx', 'varredura')
OUTRAS = ('restaurar', 'estado', 'tudo', 'ver', 'medida', 'sql')


def _ajuda():
    from .consulta import ACOES
    return 'Consultas prontas:\n' + '\n'.join(f'  ./f base {k} {v[1]}' for k, v in ACOES.items()) + '\n  ./f base medida NOME: o que é e a faixa em cada categoria\n  ./f base ver QUEM CLIPE:0,4,8: imagem   |   ./f base sql "SELECT ..."'


def _roda(etapa, a):
    n = a.processos
    if etapa == 'catalogo':
        from . import catalogo as m
        return m.catalogar()
    if etapa == 'extrair':
        from . import extrair as m
        m.extrair(a.quem or None, n, a.prioridade)
        return m.erro_da_reta()
    if etapa == 'trocas':
        from . import trocas as m
        return m.rodar(a.quem or None, n)
    if etapa == 'direcao':
        from . import direcao as m
        m.rodar(n)
        m.modelar()
        return m.sequencia()
    if etapa == 'estatistica':
        from . import estatistica as m
        return m.rodar()
    if etapa == 'percepcao':
        from . import percepcao as m
        return m.rodar()
    if etapa == 'cor':
        from . import cor
        cor.extrair(a.quem, n)
        return cor.agregar()
    if etapa == 'vfx':
        from . import efeitos_censo, efeitos_resumo
        efeitos_censo.extrair(a.quem, n)
        return efeitos_resumo.resumir()
    if etapa == 'varredura':
        from . import varredura as m
        if a.quem:
            raise SystemExit('use ./f base varredura sem limitar campeões: a faixa é a de todos')
        return m.rodar(n)
    from . import dicionario as m
    return m.gravar()


def base(a):
    from . import consulta
    if a.completa and (a.acao != 'tudo' or a.quem):
        raise SystemExit('use ./f base tudo --completa sem limitar campeões')
    if a.acao == 'restaurar':
        from .pacote import restaurar
        try:
            return restaurar()
        except (OSError, EOFError, sqlite3.Error) as e:
            raise SystemExit(f'Falha ao restaurar as métricas do repositório: {e}') from e
    if a.acao in consulta.ACOES:
        return consulta.responder(a.acao, a.quem)
    if a.acao not in (*COMPLETA, *OUTRAS):
        raise SystemExit(f'ação {a.acao!r} não existe. ' + _ajuda())
    if a.acao in COMPLETA or a.acao == 'tudo':
        if shutil.disk_usage(BASE).free < 1e9:
            raise SystemExit('menos de 1 GB livre: abra espaço antes')
        from . import procedencia
        etapas = COMPLETA if a.completa else ETAPAS
        for e in etapas if a.acao == 'tudo' else (a.acao,):
            t = time.time()
            print('==', e, flush=True)
            _roda(e, a)
            procedencia.registrar(e, parcial=bool(a.quem))
            print(f'   {time.time() - t:.0f} s', flush=True)
        return
    if a.acao == 'ver':
        from . import ver
        if a.quem and ver.eh_hash(a.quem[0]):
            print('\n'.join(' '.join(x) for x in ver.achar(a.quem[0])[:12]))
        elif len(a.quem) < 2 and not ver.eh_hash(a.quem[0] if a.quem else ''):
            raise SystemExit('./f base ver QUEM CLIPE:0,4,8 [mais clipes] | HASH [0,4,8] [--vistas jogo,frente,lado,costas,diagonal]')
        print(ver.folha(a.quem[0], a.quem[1:], a.vistas.split(','), saida=a.saida))
        return
    if a.acao == 'sql':
        from .banco import consultar
        for s in a.quem:
            try:
                r = consultar(s)
            except sqlite3.Error as e:
                raise SystemExit(f'SQL recusado: {e}. Colunas: ./f base esquema TABELA')
            if a.saida:
                import csv
                with open(a.saida, 'w', newline='') as f:
                    w = csv.DictWriter(f, r[0] if r else ['vazio'])
                    w.writeheader()
                    w.writerows(r)
                print(len(r), 'linhas em', a.saida)
                continue
            print(' | '.join(r[0]) if r else 'nada')
            for l in r[:200]:
                print(' | '.join('' if v is None else str(v) for v in l.values()))
            if len(r) > 200:
                print(f'(mostradas 200 de {len(r)} linhas; todas: --saida x.csv)')
        return
    if a.acao == 'medida':
        d = json.loads((BASE / 'dados/dicionario.json').read_text())
        E = json.loads((BASE / 'dados/estatistica.json').read_text())['categorias']
        for k in a.quem or sorted(d['medidas']):
            x = d['medidas'].get(k) or d['cadeias'].get(k)
            if not x:
                raise SystemExit(f'{k!r} não existe; veja ./f base medida')
            print(f"{k} [{x['unidade']}] ({x['origem']}): {x['e']}")
            for c, y in E.items() if a.quem else ():
                if k in y['medidas']:
                    p = y['medidas'][k]['p']
                    print(f"   {c:18s} 10º {p[1]:<10} meio {p[3]:<10} 90º {p[5]:<10} campeões {y['medidas'][k]['campeoes']}")
        return
    from .banco import consultar
    print(_ajuda())
    if not BANCO.exists():
        return print('sem banco local. Veja ./f base restaurar')
    print(BANCO, f'{BANCO.stat().st_size / 1e6:.0f} MB')
    for t in ('campeoes', 'skins', 'grafos', 'clipes', 'misturas', 'anms', 'medidas', 'cadeias', 'leis', 'trocas', 'passagens', 'viradas', 'olhar', 'cores', 'vfx_sistemas', 'vfx_emissores'):
        try:
            print(f"{t:16s}{consultar(f'SELECT COUNT(*) n FROM {t}')[0]['n']:>10}")
        except Exception:                                                          # tabela que ainda não foi feita
            print(f'{t:16s}{"—":>10}')
    r = consultar('SELECT COUNT(DISTINCT conteudo) t FROM anms')[0]['t']
    e = consultar('SELECT SUM(ok) ok, SUM(1-ok) ruim FROM extracoes')[0]
    print(f"animações distintas {r}, medidas {e['ok']}, falhas {e['ruim']}")


def registrar(cmd):
    cmd('base', base, 'métricas originais da Riot (173 campeões, todas as skins): restaurar, campeao, clipe, faixa, exemplos, parecidos, trocas_de, efeitos, esquema, medida, ver, sql',
        ('acao', dict(nargs='?', default='estado')), ('quem', dict(nargs='*', help='ver: QUEM CLIPE:0,4,8 ou HASH; medida: nome; sql: consulta; extrair/trocas: campeões')),
        ('--completa', dict(action='store_true', help='tudo: inclui cor, VFX e a régua da varredura (horas, requer o jogo)')),
        ('--saida', dict()), ('--vistas', dict(default='jogo,lado', help='ver: jogo, frente, lado, costas, diagonal')), ('--processos', dict(type=int, default=4)), ('--prioridade', dict(default='baixa', choices=('baixa', 'normal'))), projeto=False)