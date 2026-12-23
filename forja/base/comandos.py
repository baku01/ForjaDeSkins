"""`./f base ...`: a base de conhecimento das animações da Riot pela linha de comando."""
import json
import shutil
import sys
import time
from . import BANCO, BASE

ETAPAS = ('catalogo', 'extrair', 'trocas', 'direcao', 'estatistica', 'percepcao', 'dicionario')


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
    from . import dicionario as m
    return m.gravar()


def base(a):
    if a.acao in ETAPAS or a.acao == 'tudo':
        if shutil.disk_usage(BASE).free < 1e9:
            raise SystemExit('menos de 1 GB livre: abra espaço antes')
        for e in ETAPAS if a.acao == 'tudo' else (a.acao,):
            t = time.time()
            print('==', e, flush=True)
            _roda(e, a)
            print(f'   {time.time() - t:.0f} s', flush=True)
        return
    if a.acao == 'relatorio':
        from . import relatorio
        if not a.quem:
            raise SystemExit('diga quem: ./f base relatorio NOME --contra riot:NOME')
        p, d = relatorio.gravar(a.quem[0], a.quem[1:], a.contra, a.saida)
        print(p, '\n' + str(p.with_suffix('.json')))
        for c in d['clipes']:
            fora = sorted(((abs(m['posto'] - 50), k, m['posto']) for k, m in c['medidas'].items() if m['posto'] is not None and not 10 <= m['posto'] <= 90 and k not in ('chaves', 'juntas')), reverse=True)[:6]
            print(f"{c['pedido']:16s}{c['categoria']:14s} mais longe do meio da Riot: " + ', '.join(f'{k} {p:.0f}' for _, k, p in fora))
        return
    if a.acao == 'quadros':
        from . import relatorio
        from . import ver
        if len(a.quem) == 1 and ver.eh_hash(a.quem[0]):                            # o hash da animação basta: acha quem a toca
            a.quem = list(ver.achar(a.quem[0])[0][:2])
        if len(a.quem) != 2:
            raise SystemExit('./f base quadros QUEM CLIPE | HASH [--saida x.csv]')
        s = a.saida or str(BASE / 'exemplos' / f"{a.quem[0].replace('/', '_').replace(':', '_')}_{a.quem[1]}.csv")
        print(relatorio.quadros(*a.quem, s), 'linhas em', s)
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
            r = consultar(s)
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
                print(' | '.join('' if v is None else str(v)[:60] for v in l.values()))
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
    from .banco import abrir, consultar
    abrir(False).close()                                             # sem banco, para aqui e diz como fazer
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
    cmd('base', base, 'base de conhecimento das animações da Riot: estado, ' + ', '.join(ETAPAS) + ', tudo, relatorio, quadros, ver, medida, sql',
        ('acao', dict(nargs='?', default='estado')), ('quem', dict(nargs='*', help='relatorio: QUEM [clipes]; quadros: QUEM CLIPE ou HASH; ver: QUEM CLIPE:0,4,8 ou HASH; medida: nome; sql: consulta; extrair/trocas: campeões')),
        ('--contra', dict(help='relatorio: com quem comparar (riot:PROJETO, campeão/skin, .fantome)')), ('--saida', dict()), ('--vistas', dict(default='jogo,lado', help='ver: jogo, frente, lado, costas, diagonal')), ('--processos', dict(type=int, default=4)), ('--prioridade', dict(default='baixa', choices=('baixa', 'normal'))), projeto=False)