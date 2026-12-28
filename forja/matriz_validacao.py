"""Duas contas sobre os medidores: o que mudou num dado sem curva no tempo, e quais defeitos plantados alguém de fato pega.

  comparar(atual, referencia, contrato=...)   proporção, seção, pesos, eixo, hierarquia, material, eventos: qualquer dicionário de campos
  gerar(casos)                                a matriz propriedade x verificação e as lacunas dela
  ./f verificacoes [--resultados CASOS.json] [--json]

`comparar` não conhece os campos: vai pela forma do dado, e só responde sobre o que existe, é finito e tem o mesmo formato dos dois lados. O resto fica inconclusivo.
Quem chama com dado da Riot consulta o catálogo antes e garante que os lados são da mesma ação, variante e unidade. Curva no tempo não é daqui.

`gerar` não julga: conta o que a campanha de mutações julgou. Só detecção no lugar certo fecha lacuna. Controle é o par saudável: não entra na taxa, e barrá-lo é falso positivo.
Mutação equivalente ou inválida não é defeito e também fica fora. Uma matriz sem lacuna diz que aqueles casos foram pegos, não que a skin está boa.
"""
import json
import math
import sys
from pathlib import Path

RESULTADOS = ('detectada', 'escapou', 'causa_errada', 'inconclusiva', 'controle', 'equivalente', 'invalida')
DEFEITOS = RESULTADOS[:4]                                               # o denominador: todo defeito confirmado, inclusive o que ninguém soube julgar
CAMADAS = ('sintetica', 'exportacao', 'portao')
CASO = ('id', 'propriedade', 'verificacao', 'operador', 'dominio', 'camada', 'resultado', 'localizado')
FOLGA = 1e-9                                                            # arredondamento da conta, não tolerância


# ------------------------------------------------------------------ dois lados de um dado sem tempo
class _Falta(ValueError):
    """O dado não sustenta comparação."""


def _numero(x):
    return type(x) in (int, float)


def _nativo(x):
    """Array e escalar do numpy viram lista e número comuns."""
    if hasattr(x, 'tolist'):
        return x.tolist()
    if isinstance(x, dict):
        return {str(k): _nativo(v) for k, v in x.items()}
    return [_nativo(v) for v in x] if isinstance(x, (list, tuple)) else x


def _onde(caminho):
    return '.'.join(map(str, caminho)) or None


def _diferencas(a, b, tolerancia, caminho=()):
    """[(caminho, atual, referência, desvio ou None)] do que passa da tolerância. Categoria e nome não têm tolerância."""
    aqui = f' em {_onde(caminho)}' if caminho else ''
    if isinstance(a, dict) and isinstance(b, dict):
        r = [((*caminho, k), a.get(k, 'ausente'), b.get(k, 'ausente'), None) for k in sorted(a.keys() ^ b.keys())]
        for k in sorted(a.keys() & b.keys()):
            if a[k] is None or b[k] is None:                             # em mapa, nulo é valor: o osso raiz não tem pai
                r += [] if a[k] is b[k] else [((*caminho, k), a[k], b[k], None)]
            else:
                r += _diferencas(a[k], b[k], tolerancia, (*caminho, k))
        return r
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            raise _Falta(f'{len(a)} valores contra {len(b)}{aqui}')
        return [x for i, (p, q) in enumerate(zip(a, b)) for x in _diferencas(p, q, tolerancia, (*caminho, i))]
    if a is None or b is None:
        raise _Falta(f'sem valor{aqui}')
    if _numero(a) and _numero(b):
        if not (math.isfinite(a) and math.isfinite(b)):
            raise _Falta(f'número inválido{aqui}')
        if tolerancia is None:
            raise _Falta('o contrato não diz a tolerância')
        d = abs(a - b)
        return [(caminho, a, b, d)] if d > tolerancia + FOLGA else []
    if type(a) is not type(b) or not isinstance(a, (str, bool)):
        raise _Falta(f'tipos que não se comparam{aqui}: {type(a).__name__} e {type(b).__name__}')
    return [(caminho, a, b, None)] if a != b else []


def _achado(propriedade, regiao, limite, valor, quadros=None, unidade=None, **k):
    return dict(propriedade=propriedade, regiao=regiao, quadros=quadros, valor=valor, unidade=unidade, limite=limite) | k


def _campo(nome, a, b, tolerancia, regiao):
    """Um achado por campo, no pior ponto dele."""
    if a in ({}, []) and b in ({}, []):
        raise _Falta('vazio dos dois lados')
    L = _diferencas(a, b, tolerancia)
    if not L:
        return []
    onde, x, y, d = max(L, key=lambda z: math.inf if z[3] is None else z[3])
    return [_achado(nome, regiao, 0 if d is None else tolerancia, x if d is None else d, atual=x, referencia=y, onde=_onde(onde), pontos=len(L))]


def _eventos(nome, a, b, tolerancia, regiao, fps):
    """Pares pelo nome e pelo tempo: a ordem da lista não quer dizer nada."""
    for L in (a, b):
        for x in L:
            if not isinstance(x, dict) or not isinstance(x.get('nome'), str) or not all(_numero(x.get(k)) and math.isfinite(x[k]) for k in ('inicio', 'fim')):
                raise _Falta('evento sem nome, início ou fim que se leia')
    if ruim := next((x['nome'] for x in b if x['fim'] < x['inicio']), None):      # na versão atual isso é defeito, e aparece como fim fora do lugar
        raise _Falta(f'na referência, {ruim} termina antes de começar')
    if tolerancia is None:
        raise _Falta('o contrato não diz a tolerância')
    tempo = lambda x: (x['inicio'], x['fim'])
    trecho = lambda *L: [math.floor(min(q for x in L for q in tempo(x))), math.ceil(max(q for x in L for q in tempo(x)))]
    ms = lambda d: dict(ms=round(d * 1000 / fps, 3)) if fps else {}
    r = []
    for quem in sorted({x['nome'] for x in (*a, *b)}):
        A, B = (sorted((x for x in L if x['nome'] == quem), key=tempo) for L in (a, b))
        if len(A) == len(B):
            pares = list(zip(A, B))
        else:                                                           # sobra o que está mais longe de todos
            pares, livres = [], [list(A), list(B)]
            while all(livres):
                i, j = min(((i, j) for i in range(len(livres[0])) for j in range(len(livres[1]))), key=lambda z: sum(abs(p - q) for p, q in zip(tempo(livres[0][z[0]]), tempo(livres[1][z[1]]))))
                pares.append((livres[0].pop(i), livres[1].pop(j)))
            r += [_achado(f'{nome}.a_mais', regiao, 0, len(A) - len(B), trecho(x), 'eventos', onde=quem) for x in livres[0]]
            r += [_achado(f'{nome}.falta', regiao, 0, len(B) - len(A), trecho(x), 'eventos', onde=quem) for x in livres[1]]
        for x, y in pares:
            for k in ('inicio', 'fim'):
                if (d := abs(x[k] - y[k])) > tolerancia + FOLGA:
                    r.append(_achado(f'{nome}.{k}', regiao, tolerancia, d, trecho(x, y), 'quadros', atual=x[k], referencia=y[k], onde=quem, **ms(d)))
            resto = lambda z: {k: v for k, v in z.items() if k not in ('nome', 'inicio', 'fim')}
            r += [z | dict(quadros=trecho(x, y), onde=quem) for k in sorted(resto(x).keys() | resto(y).keys())
                  for z in _campo(f'{nome}.{k}', {k: resto(x).get(k)}, {k: resto(y).get(k)}, tolerancia, regiao)]
    return r


def comparar(atual, referencia, *, contrato=None):
    """-> dict(estado, motivo, achados, lacunas). `contrato`: tolerancia, na unidade do próprio campo (em `eventos`, quadros), e fps, só para dizer o atraso em ms.

    Defeito comprovado reprova mesmo que outro campo não dê para ler: `lacunas` diz qual. A unidade dos campos o dado não traz, então sai nula."""
    contrato = contrato or {}
    limite, fps = contrato.get('tolerancia'), contrato.get('fps')
    limite = limite if _numero(limite) and math.isfinite(limite) and limite >= 0 else None
    fps = fps if _numero(fps) and math.isfinite(fps) and fps > 0 else None
    if not isinstance(atual, dict) or not isinstance(referencia, dict) or not (atual or referencia):
        return dict(estado='inconclusivo', motivo='nenhum campo para comparar', achados=[], lacunas=[])
    a, b = _nativo(atual), _nativo(referencia)
    regiao = b.get('regiao') if isinstance(b.get('regiao'), str) else None
    achados, lacunas = [], []
    for nome in sorted(a.keys() | b.keys()):
        x, y = a.get(nome), b.get(nome)
        try:
            if x is None or y is None:
                raise _Falta('falta ' + ('dos dois lados' if x is y else 'na versão atual' if x is None else 'na referência'))
            achados += _eventos(nome, x, y, limite, regiao, fps) if nome == 'eventos' and isinstance(x, list) and isinstance(y, list) else _campo(nome, x, y, limite, regiao)
        except _Falta as erro:
            lacunas.append(dict(propriedade=nome, motivo=str(erro)))
    sem = 'sem como comparar ' + '; '.join(f'{z["propriedade"]}: {z["motivo"]}' for z in lacunas)
    if achados:
        nomes = ', '.join(dict.fromkeys(z['propriedade'] for z in achados))
        return dict(estado='reprovado', motivo=f'fora da referência: {nomes}' + (f'. Além disso, {sem}' if lacunas else ''), achados=achados, lacunas=lacunas)
    if lacunas:
        return dict(estado='inconclusivo', motivo=sem, achados=[], lacunas=lacunas)
    return dict(estado='aprovado', motivo=f'{len(b)} campos dentro da tolerância', achados=[], lacunas=[])


# ------------------------------------------------------------------ o que os medidores pegam
def _declaradas():
    """{propriedade: verificações do registro integral que a leem}. É o mínimo a cobrir; o que os casos trouxerem de novo entra junto."""
    from .integral import LEITURAS, PINTURA, SERIES
    r = {}
    for nome, s in SERIES.items():
        for p in s['dados']:
            r.setdefault(p, []).append(nome)
    return r | {f'pintura_{m}': ['pintura'] for m in PINTURA}, list(LEITURAS)


def _conferir(casos):
    vistos = set()
    for i, c in enumerate(casos):
        if not isinstance(c, dict) or (falta := [k for k in CASO if k not in c]):
            raise ValueError(f'caso {i}: ' + (f'falta {", ".join(falta)}' if isinstance(c, dict) else 'não é um objeto'))
        if ruins := [k for k in CASO[:-1] if not isinstance(c[k], str) or not c[k]]:
            raise ValueError(f'caso {i}: {", ".join(ruins)} pede texto')
        if c['resultado'] not in RESULTADOS or c['camada'] not in CAMADAS or type(c['localizado']) is not bool:
            raise ValueError(f'caso {c["id"]}: resultado, camada ou localizado fora do contrato')
        if c['id'] in vistos:
            raise ValueError(f'ID repetido: {c["id"]}')
        vistos.add(c['id'])
    return casos


def _papel(c):
    """defeito | controle | fora. Controle que o motor nem julgou chega como `inconclusiva` com `esperado` aprovado: não é defeito que escapou."""
    if c['resultado'] in ('equivalente', 'invalida') or c.get('confirmada') is False:
        return 'fora'
    return 'controle' if c['resultado'] == 'controle' or c.get('esperado') == 'aprovado' else 'defeito'


def _controle(c):
    """aprovado | reprovado (falso positivo) | inconclusivo | sem_veredito: o caso não conta o que o motor disse do par saudável"""
    if c['resultado'] != 'controle':
        return 'inconclusivo'
    v = c.get('controle')
    return v if v in ('aprovado', 'reprovado', 'inconclusivo') else 'reprovado' if c.get('bloqueio_errado') else 'sem_veredito'


def _contar(casos):
    D, K = ([c for c in casos if _papel(c) == p] for p in ('defeito', 'controle'))
    r = {k: sum(c['resultado'] == k for c in D) for k in DEFEITOS}
    s = [_controle(c) for c in K]
    return r | dict(localizadas=sum(c['resultado'] == 'detectada' and c['localizado'] for c in D), denominador=len(D), taxa=round(r['detectada'] / len(D), 4) if D else None,
                    controles=dict(total=len(K), aprovados=s.count('aprovado'), falsos_positivos=s.count('reprovado'), inconclusivos=s.count('inconclusivo'), sem_veredito=s.count('sem_veredito')),
                    fora=dict(equivalentes=sum(c['resultado'] == 'equivalente' for c in casos), invalidas=sum(_papel(c) == 'fora' and c['resultado'] != 'equivalente' for c in casos)))


_ABERTAS = dict(escapou='defeito que passou', causa_errada='barrado por outro motivo', inconclusiva='o medidor não respondeu', sem_lugar='pego, mas sem dizer onde',
                falso_positivo='par saudável barrado', controle_sem_resposta='o medidor não respondeu nem ao par saudável', sem_defeito='nenhum defeito confirmado: controle, equivalente e inválida não provam detecção')


def _abertas(casos):
    """[(tipo, casos)] do que impede dizer que esta verificação pega esta propriedade."""
    D = [c for c in casos if _papel(c) == 'defeito']
    r = [(k, [c for c in D if c['resultado'] == k]) for k in DEFEITOS[1:]]
    r += [('sem_lugar', [c for c in D if c['resultado'] == 'detectada' and not c['localizado']]), ('falso_positivo', [c for c in casos if _papel(c) == 'controle' and _controle(c) == 'reprovado']),
          ('controle_sem_resposta', [c for c in casos if _papel(c) == 'controle' and _controle(c) == 'inconclusivo']),
          ('sem_defeito', [] if D else casos)]
    return [(k, L) for k, L in r if L]


def gerar(casos=()):
    """-> dict(esquema, matriz, lacunas, resumo). Caso fora do contrato ou ID repetido: ValueError, sem matriz pela metade."""
    casos = _conferir(list(casos or ()))
    medidas, leituras = _declaradas()
    linhas = {}
    for c in casos:
        linhas.setdefault((c['propriedade'], c['verificacao']), []).append(c)
    matriz, lacunas = [], []
    for (p, v), L in sorted(linhas.items()):
        abertas = _abertas(L)
        provada = [c for c in L if _papel(c) == 'defeito' and c['resultado'] == 'detectada' and c['localizado']]
        matriz.append(dict(propriedade=p, verificacao=v, situacao='coberta' if provada and not abertas else 'parcial' if provada else 'aberta', declarada_em=medidas.get(p, []), **_contar(L),
                           operadores=sorted({c['operador'] for c in provada}), camadas=[k for k in CAMADAS if any(c['camada'] == k for c in provada)]))
        lacunas += [dict(tipo=k, propriedade=p, verificacao=v, motivo=_ABERTAS[k], operadores=sorted({c['operador'] for c in X}), casos=[c['id'] for c in X]) for k, X in abertas]
    com = {p for p, _ in linhas}
    for p in sorted(medidas.keys() - com):
        matriz.append(dict(propriedade=p, verificacao=None, situacao='sem_teste', declarada_em=medidas[p], **_contar([]), operadores=[], camadas=[]))
        lacunas.append(dict(tipo='sem_teste', propriedade=p, verificacao=None, motivo='medida em ' + ', '.join(medidas[p]) + ', e nenhum caso a exercita', operadores=[], casos=[]))
    lacunas += [dict(tipo='sem_medidor', propriedade=p, verificacao=None, motivo='só o revisor independente fecha: não há número a testar', operadores=[], casos=[]) for p in leituras]
    lacunas += [dict(tipo='camada', propriedade=None, verificacao=None, motivo=f'camada {k} sem nenhum defeito confirmado', operadores=[], casos=[]) for k in CAMADAS if not any(c['camada'] == k and _papel(c) == 'defeito' for c in casos)]
    return dict(esquema=1, matriz=matriz, lacunas=lacunas,
                resumo=dict(casos=len(casos), **_contar(casos), linhas={k: sum(x['situacao'] == k for x in matriz) for k in ('coberta', 'parcial', 'aberta', 'sem_teste')},
                            camadas={k: _contar([c for c in casos if c['camada'] == k]) for k in CAMADAS}))


# ------------------------------------------------------------------ ./f verificacoes
def _ler(arquivo):
    try:
        d = json.loads(Path(arquivo).read_text(encoding='utf8'))
    except (OSError, ValueError) as erro:
        sys.exit(f'{arquivo}: não deu para ler os casos ({erro})')
    if not isinstance(d, dict) or not isinstance(d.get('casos'), list):
        sys.exit(f'{arquivo}: esperado um objeto com a lista `casos`, como o de python -m testes.mutacoes --json')
    return d['casos']


def escrever(r):
    s, k = r['resumo'], r['resumo']['controles']
    print(f'{s["casos"]} casos. Defeitos confirmados: {s["denominador"]}, com {s["detectada"]} detectados ({s["localizadas"]} no lugar certo), {s["escapou"]} que passaram, '
          f'{s["causa_errada"]} barrados por outro motivo e {s["inconclusiva"]} sem resposta')
    print(f'Controles: {k["total"]}, com {k["falsos_positivos"]} barrados à toa, {k["inconclusivos"]} sem resposta e {k["sem_veredito"]} sem veredito guardado. '
          f'Fora da conta: {s["fora"]["equivalentes"]} equivalentes e {s["fora"]["invalidas"]} inválidas')
    print('Linhas: ' + ', '.join(f'{n} {x.replace("_", " ")}' for x, n in s['linhas'].items()))
    for x in r['matriz']:
        if x['situacao'] != 'sem_teste':
            print(f'  {x["situacao"]:8} {x["propriedade"]} por {x["verificacao"]}: {x["detectada"]}/{x["denominador"]}, camadas {", ".join(x["camadas"]) or "nenhuma"}')
    print(f'\nLacunas: {len(r["lacunas"])}')
    for tipo in dict.fromkeys(x['tipo'] for x in r['lacunas']):
        L = [x for x in r['lacunas'] if x['tipo'] == tipo]
        print(f'  {tipo.replace("_", " ")}, {len(L)}: ' + '; '.join((x['propriedade'] or x['motivo']) + (f' ({", ".join(x["operadores"][:4])})' if x['operadores'] else '') for x in L[:12]) + (f'; e mais {len(L) - 12}' if len(L) > 12 else ''))


def _verificacoes(a):
    try:
        r = gerar(_ler(a.resultados) if a.resultados else ())
    except ValueError as erro:
        sys.exit(f'casos recusados: {erro}')
    print(json.dumps(r, ensure_ascii=False, indent=1, allow_nan=False)) if a.json else escrever(r)


def registrar(cmd):
    cmd('verificacoes', _verificacoes, 'o que os medidores pegam, propriedade por propriedade, e o que ninguém testou. Só lê',
        ('--resultados', dict(metavar='CASOS.json', help='casos julgados, de python -m testes.mutacoes --json')), ('--json', dict(action='store_true')), projeto=False)
