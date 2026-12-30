"""Consulta rápida às medições da Riot: `./f base clipe annie Attack1` e irmãos. Responde curto, com a faixa da categoria e o próximo comando."""
import difflib
import json
from functools import cache
import numpy as np
from . import BASE
from .banco import consultar
from .relatorio import TEMAS, _posto

SLOTS = {'q': 'Q', 'w': 'W', 'e': 'E', 'r': 'R', 'passiva': 'passiva', 'ataque': 'ataque'}
PRINCIPAIS = ('s', 'vel', 'contraste', 'tranco_rms', 'sobreposicao', 'abertura_varia')


@cache
def _faixas():
    return json.loads((BASE / 'dados/estatistica.json').read_text(encoding='utf8'))['categorias']


@cache
def _dizer():
    return json.loads((BASE / 'dados/dicionario.json').read_text(encoding='utf8'))['medidas']


def _n(v):
    """O valor como está no banco, sem arredondar"""
    return '-' if v is None else str(int(v)) if isinstance(v, float) and v == int(v) else str(v)


def _perto(x, L):
    s = difflib.get_close_matches(x, L, 8, .5) or [y for y in L if x.lower() in y.lower()][:8]
    return ', '.join(s) or ', '.join(sorted(L)[:40])


def _quem(q):
    ch, _, sk = q.lower().partition('/')
    r = consultar('SELECT * FROM skins WHERE ch=? AND skin=?', ch, int(sk or 0) if (sk or '0').isdigit() else -1)
    if not r:
        L = [x['ch'] for x in consultar('SELECT DISTINCT ch FROM skins')]
        raise SystemExit(f'{q!r} não está no banco. ' + (f'{ch} tem as skins ' + ', '.join(str(x['skin']) for x in consultar('SELECT skin FROM skins WHERE ch=? AND chroma=0', ch)) if ch in L else f'Nome interno do jogo (Wukong = monkeyking). Parecidos: {_perto(ch, L)}'))
    return r[0]


def _linhas(grafo, clipe=None):
    return consultar('SELECT c.clipe, c.categoria cat, c.eventos ev, m.* FROM clipes c JOIN anms a ON a.anm=c.anm JOIN medidas m ON m.conteudo=a.conteudo WHERE c.grafo=?' + (' AND lower(c.clipe)=lower(?)' if clipe else '') + ' GROUP BY c.clipe ORDER BY c.categoria, c.clipe', grafo, *([clipe] if clipe else []))


def _p(cat, k, v=None):
    """(p10, p50, p90, posto) da medida na categoria"""
    p = _faixas().get(cat, {}).get('medidas', {}).get(k, {}).get('p')
    return (p[1], p[3], p[5], _posto(v, p) if isinstance(v, (int, float)) else None) if p else (None,) * 4


def campeao(quem):
    s = _quem(quem)
    print(f"{s['nome']} ({s['ch']}/{s['skin']}, {s['raridade']}); animações do grafo {s['grafo']}")
    print('clipe | categoria | ' + ' | '.join(PRINCIPAIS) + '    valor (posto 0-100 entre os campeões)')
    L = _linhas(s['grafo'])
    for r in L:
        print(f"{r['clipe']} | {r['cat']} | " + ' | '.join(_n(r[k]) + (f' ({x[3]:.0f})' if (x := _p(r['cat'], k, r[k]))[3] is not None else '') for k in PRINCIPAIS))
    print('\n'.join(f"  {k}: {_dizer()[k]['e']} [{_dizer()[k]['unidade']}]" for k in PRINCIPAIS))
    if L:
        print(f"próximo: ./f base clipe {quem} {next((r['clipe'] for r in L if r['cat'] == 'ataque'), L[0]['clipe'])}   (todas as medidas) | ./f base cores {quem} | ./f base efeitos {quem} | ./f base ver {quem} CLIPE:0,4,8   (imagem)")


def clipe(quem, nome):
    s = _quem(quem)
    r = _linhas(s['grafo'], nome)
    if not r:
        filhos = consultar('SELECT filhos FROM clipes WHERE grafo=? AND lower(clipe)=lower(?)', s['grafo'], nome)
        if filhos and filhos[0]['filhos']:
            raise SystemExit(f'{nome} é uma escolha ou sequência de outros clipes: {filhos[0]["filhos"]}. Peça um deles')
        raise SystemExit(f'{quem} não tem o clipe {nome!r}. Parecidos: ' + _perto(nome, [x['clipe'] for x in _linhas(s['grafo'])]))
    r = r[0]
    print(f"{s['nome']}: {r['clipe']} ({r['cat']}), {r['n']} quadros a {_n(r['fps'])} por segundo = {_n(r['s'])} s")
    print('medida | valor | posto | Riot 10% | meio | 90% | unidade | o que é')
    for tema, M in TEMAS.items():
        L = [(k, r[k], _p(r['cat'], k, r[k])) for k in M if r.get(k) is not None]
        if L:
            print(f'-- {tema}')
        for k, v, (a, b, c, z) in L:
            print(' | '.join([k, _n(v), '-' if z is None else f'{z:.0f}', _n(a), _n(b), _n(c), _dizer().get(k, {}).get('unidade', ''), M[k]]))
    print('posto = posição entre os campeões da Riot na mesma categoria: 50 é o meio, não é nota')
    print(f"próximo: ./f base parecidos {quem} {r['clipe']} | ./f base ver {quem} {r['clipe']}:0,4,8 | definição exata: ./f base medida NOME")


def faixa(cat, medidas):
    F = _faixas()
    if cat not in F:
        raise SystemExit(f'categoria {cat!r} não existe. Há: {", ".join(sorted(F))}')
    M = F[cat]['medidas']
    if ruins := [k for k in medidas if k not in M]:
        raise SystemExit(f'{cat} não tem {", ".join(ruins)}. Parecidas: {_perto(ruins[0], list(M))}')
    quais = medidas or [k for t in TEMAS.values() for k in t if k in M]
    print(f"{cat}: {F[cat]['campeoes']} dos 173 campeões têm este tipo de clipe, {F[cat]['clipes']} clipes\nmedida | 10% | 25% | meio | 75% | 90% | unidade | o que é")
    for k in quais:
        d = _dizer().get(k, {})
        print(' | '.join([k, *(_n(x) for x in M[k]['p'][1:6]), d.get('unidade', ''), d.get('e', '')]))
    print(f'próximo: ./f base exemplos {cat} {quais[0]}   (quem fica no meio e nas pontas)')


def _todos(cat, onde='', *a):
    """Os clipes de uma categoria em todas as skins de todos os campeões, cada animação uma vez (com a skin mais antiga que a toca)"""
    return consultar(f"SELECT k.ch, MIN(k.skin) skin, c.clipe, m.* FROM medidas m JOIN anms a ON a.conteudo=m.conteudo JOIN clipes c ON c.anm=a.anm JOIN skins k ON k.grafo=c.grafo JOIN campeoes p ON p.ch=k.ch AND p.papel='campeao' WHERE c.categoria=? {onde} GROUP BY m.conteudo", cat, *a)


def exemplos(cat, medida):
    """Animações no alto, no meio e embaixo, entre todas as skins de todos os campeões: referência para abrir e olhar."""
    M = _faixas().get(cat, {}).get('medidas', {})
    if medida not in M:
        faixa(cat, [medida])
    L = sorted(_todos(cat, f'AND m."{medida}" IS NOT NULL'), key=lambda x: x[medida])
    n = len(L)
    print(f"{medida}: {_dizer()[medida]['e']} [{_dizer()[medida]['unidade']}]; {n} animações de {cat} de {len({x['ch'] for x in L})} campeões, todas as skins")
    for t, x in (('menores', L[:6]), ('no meio', L[max(0, n // 2 - 3):n // 2 + 3]), ('maiores', L[-6:][::-1])):
        print(f'{t}: ' + ' | '.join(f"{y['ch']}/{y['skin']} {y['clipe']} {_n(y[medida])}" for y in x))
    y = L[n // 2]
    print(f"próximo: ./f base ver {y['ch']}/{y['skin']} {y['clipe']}:0,4,8")


def parecidos(quem, nome):
    """Os clipes de outros campeões mais próximos deste, na mesma categoria: medidas em postos, para uma unidade não mandar nas outras."""
    s = _quem(quem)
    r = _linhas(s['grafo'], nome)
    if not r:
        return clipe(quem, nome)
    r = r[0]
    K = [k for t in TEMAS.values() for k in t if isinstance(r.get(k), (int, float)) and k in _faixas()[r['cat']]['medidas']]
    L = _todos(r['cat'], 'AND k.ch<>?', s['ch'])
    P = lambda x: np.array([np.nan if (z := _p(r['cat'], k, x.get(k))[3]) is None else z for k in K], float)
    a = P(r)
    D = sorted(((float(np.nanmean(np.abs(b - a))), x, b) for x in L if np.isfinite(b := P(x)).sum() > .7 * len(K)), key=lambda x: x[0])
    D = sorted({x['ch']: (d, x, b) for d, x, b in reversed(D)}.values(), key=lambda x: x[0])[:8]                     # de cada campeão, só o mais próximo
    print(f"mais parecidos com {quem} {r['clipe']} ({r['cat']}, {len(K)} medidas), entre {len(L)} animações de todas as skins\nclipe | distância média em postos | duração | diferença")
    for d, x, b in D:
        o = [k for k in np.argsort(-np.nan_to_num(np.abs(b - a)))[:3]]
        print(f"{x['ch']}/{x['skin']} {x['clipe']} | {d:.1f} | {_n(x['s'])} s | difere em " + ', '.join(f"{K[k]} ({b[k]:.0f} contra {a[k]:.0f})" for k in o))
    if D:
        print(f"próximo: ./f base ver {D[0][1]['ch']}/{D[0][1]['skin']} {D[0][1]['clipe']}   (referência ensina tempo e pose; não se copia a animação)")


def trocas(quem, de=None):
    s = _quem(quem)
    L = consultar('SELECT de, para, ms, passagem FROM misturas WHERE grafo=?' + (' AND lower(de)=lower(?)' if de else '') + ' ORDER BY de, para', s['grafo'], *([de] if de else []))
    nome = lambda x: len(x) != 8 or not all(c in '0123456789abcdef' for c in x)
    V = [x for x in L if nome(x['de']) and nome(x['para'])]
    if not L:
        raise SystemExit(f'{quem}: o grafo não escreve mistura' + (f' saindo de {de}' if de else '') + '. Par sem entrada leva 200 ms (padrão do motor, segundo a comunidade)')
    print(f"{s['nome']}: tempo de mistura escrito no grafo (ms). Par que não aparece leva 200")
    for x in V:
        print(f"{x['de']} -> {x['para']} | {_n(x['ms'])}" + (f" | passa por {x['passagem']}" if x['passagem'] else ''))
    print(f'{len(V)} pares com nome; {len(L) - len(V)} só com hash (todos: ./f base sql "SELECT * FROM misturas WHERE grafo=\'{s["grafo"]}\'")')


def efeitos(quem, slot=None):
    """Como a Riot constrói os efeitos desta skin: papel, camadas, duração, luz."""
    s = _quem(quem)
    if slot and slot.lower() not in SLOTS:
        raise SystemExit(f'habilidade {slot!r}: use q, w, e, r, passiva ou ataque')
    L = consultar("SELECT * FROM vfx_sistemas WHERE ch=? AND skin=? AND papel<>'vazio'" + (' AND slot=?' if slot else '') + ' ORDER BY slot, sistema', s['ch'], s['skin'], *([SLOTS[slot.lower()]] if slot else []))
    if not L:
        raise SystemExit(f'sem efeitos medidos para {quem}' + (f' em {slot}' if slot else ''))
    print('efeito | papel | tecla | camadas | dura s | pico s | some s | valor 5/50/95 | saturação 50 | disparo')
    for x in L:
        print(' | '.join([x['sistema'], x['papel'], x['slot'] or '-', _n(x['desenham']), _n(x['dura_s']), _n(x['energia_pico_s']), _n(x['visivel_s']), '/'.join(_n(x[k]) for k in ('v5', 'v50', 'v95')), _n(x['s50']), x['disparo'] or '-']))
    if slot:
        x = max(L, key=lambda x: x['desenham'] or 0)
        print(f"\ncamadas de {x['sistema']}:\ncamada | primitiva | mistura | vida s | atraso s | tamanho | cor nasce > pico > some | textura")
        for y in consultar('SELECT * FROM vfx_emissores WHERE ch=? AND skin=? AND sistema=? AND desligado=0 ORDER BY ordem', x['ch'], x['skin'], x['sistema']):
            print(' | '.join([y['nome'] or '-', y['primitiva'] or '-', y['mistura'] or '-', _n(y['vida_s']), _n(y['atraso_s']), _n(y['tam_x']), ' > '.join(y[k] or '-' for k in ('cor_nasce', 'cor_pico', 'cor_fim')), (y['textura'] or '-').rsplit('/', 1)[-1]]))
    else:
        print(f'próximo: ./f base efeitos {quem} q   (só a tecla, com as camadas do maior efeito)')


def cores(quem=None, contra='todas'):
    """Colorimetria: a faixa das 413 skins, os parâmetros de uma delas ou quem usa uma cor (#rrggbb)"""
    from . import colorimetria as co, regua_cor as rc
    Z = co.padroes()
    if quem and quem.startswith('#'):
        return _quem_usa(quem)
    if quem and quem not in Z['medidas']['jogo_L50']:
        s = _quem(quem)
        r = consultar('SELECT * FROM cores WHERE ch=? AND skin=?', s['ch'], s['skin'])
        if not r:
            tem = ', '.join(f"{x['ch']}/{x['skin']}" for x in consultar('SELECT ch, skin FROM cores WHERE ch=? ORDER BY skin', s['ch']))
            raise SystemExit(f"{quem} não teve a cor medida (só padrão, lendária, mítica, ultimate, exaltada e transcendente). Deste campeão há: {tem}")
        r = r[0]
        print(f"{r['nome']} ({r['ch']}/{r['skin']}, {r['raridade']}). Contra {contra}: {Z['medidas']['jogo_L50'][contra]['n']} skins")
        for k, n in (('jogo_paleta', 'na câmera do jogo'), ('tex_paleta', 'na textura'), ('vfx_paleta', 'dos efeitos')):
            print(f'paleta {n}: {rc.paleta(r[k])}')
        co.tabela(r, Z, contra)
        return print(f'próximo: ./f estilo NOME   (a sua skin na câmera do jogo) | ./f base cores "{r["jogo_hex1"]}"   (quem usa esta cor)')
    g = quem or 'todas'
    c = Z['chao']['rift']
    print(f"faixa de {Z['medidas']['jogo_L50'][g]['n']} skins ({g}). Unidades: {Z['unidades']}\nmedida | p10 | p25 | meio | p75 | p90 | o que é")
    for t, M in rc.GRUPOS.items():
        print(f'-- {t}')
        for k, (oque, *_) in M.items():
            if z := Z['medidas'][k].get(g):
                print(' | '.join([k, *(str(z[q]) for q in ('p10', 'p25', 'p50', 'p75', 'p90')), oque]))
    print(f"chão do Rift: L50 {c['L50']}, matiz {c['h']}, paleta {rc.paleta(c['paleta'])}")
    print('grupos: ' + ', '.join(k for k in Z['medidas']['jogo_L50'] if not k.startswith('linha')) + '   (./f base cores raridade:legendary)')
    print('próximo: ./f base cores annie | ./f base cores zed/11 raridade:legendary | ./f estilo NOME   (a sua)')


def _quem_usa(h):
    import re
    from .cor import ciede2000, de_hexa, lab
    if not re.fullmatch('#[0-9a-fA-F]{6}', h):
        raise SystemExit('cor no formato #34184b, entre aspas')
    a, L = lab(de_hexa(h.lower())), []
    for r in consultar('SELECT ch, skin, nome, jogo_paleta FROM cores'):
        for c in json.loads(r['jogo_paleta'] or '[]'):
            L.append((float(ciede2000(a, lab(de_hexa(c['hex'])))), r, c))
    print(f'skins com cor mais próxima de {h} na câmera do jogo (dE: até 2 é a mesma cor, até 10 é parente)')
    for d, r, c in sorted(L, key=lambda x: x[0])[:12]:
        print(f"{r['ch']}/{r['skin']} | {r['nome']} | {c['hex']} | {c['pct']}% da área, {c.get('papel', '')} | dE {d:.1f}")


def esquema(tabela=None):
    """Tabelas e colunas para quem vai escrever SQL"""
    T = [x['name'] for x in consultar("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite%' ORDER BY name")]
    if tabela and tabela not in T:
        raise SystemExit(f'tabela {tabela!r} não existe. Há: {", ".join(T)}')
    for t in [tabela] if tabela else T:
        C = [x['name'] for x in consultar(f'SELECT name FROM pragma_table_info(\'{t}\')')]
        print(f'{t}: ' + ', '.join(C if tabela else [*C[:14], *(['...'] if len(C) > 14 else [])]))
        if tabela:
            print('\n'.join(f"  {c}: {_dizer()[c]['e']} [{_dizer()[c]['unidade']}]" for c in C if c in _dizer()))
            r = consultar(f'SELECT * FROM {t} LIMIT 1')
            print('exemplo:', {k: v for k, v in list(r[0].items())[:12]} if r else 'vazia')
    if not tabela:
        print("ligações: clipes.anm = anms.anm; anms.conteudo = medidas.conteudo = cadeias.conteudo; skins.grafo = clipes.grafo; campeoes.papel = 'campeao' tira tropas e monstros\n"
              'uma tabela com o que é cada coluna: ./f base esquema medidas | consulta: ./f base sql "SELECT ..."')


ACOES = {'campeao': (campeao, 'QUEM: os clipes e as medidas principais', 1, 1), 'clipe': (clipe, 'QUEM CLIPE: todas as medidas, com a faixa da Riot', 2, 2),
         'faixa': (lambda c, *m: faixa(c, m), 'CATEGORIA [medidas]: 10%, meio e 90% dos campeões', 1, 99), 'exemplos': (exemplos, 'CATEGORIA MEDIDA: clipes no alto, no meio e embaixo', 2, 2),
         'parecidos': (parecidos, 'QUEM CLIPE: referências mais próximas', 2, 2), 'trocas_de': (trocas, 'QUEM [CLIPE]: tempo de mistura entre clipes', 1, 2),
         'efeitos': (efeitos, 'QUEM [q w e r]: papel, camadas, tempo e cor', 1, 2), 'cores': (cores, '[QUEM | #rrggbb | raridade:legendary] : claridade, croma, tons, paleta, foco, chão', 0, 2),
         'esquema': (esquema, '[TABELA]: colunas, para escrever SQL', 0, 1)}


def responder(acao, args):
    f, ajuda, de, ate = ACOES[acao]
    if not de <= len(args) <= ate:
        raise SystemExit(f'./f base {acao} {ajuda}')
    f(*args)
