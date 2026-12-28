"""O registro de catálogo que sustenta uma comparação de projeto. Só lê: não baixa, não indexa e não toca em `idx`.

`consultar(pasta, ids=('ahri/0',))` prova no banco da Riot de qual personagem/slot o projeto parte: os caminhos de malha e
esqueleto do skin.toml e o conteúdo dos ANMs originais têm de ser os do slot, no patch do banco. Objeto sem par na Riot só vale
com `catalogo_construcao.json`, escrito por `registrar_construcao` e preso ao sha256 de cada arquivo de que ele depende.
Pesquisa livre não precisa de projeto: `consultar(None, ids=('zed/13', 'ahri/0'))`. `consultar_lados` faz o mesmo para os dois lados de uma comparação.
O que não der para provar volta `inconclusivo` com o motivo. Quem compara repassa esse estado, nunca o troca por aprovação.

Abre por `base.banco`, não por `catalogo._abrir()`: `catalogo` importa módulos que chegam a `decisao.local`, que importa este, e o
ciclo voltaria.
"""
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from .assinaturas import digest
from .base import RAIZ, banco
from .formatos import hash_caminho
from .projeto import Projeto

VERSAO = 1
MANIFESTO = 'catalogo_construcao.json'
ID = re.compile(r'([a-z0-9_]+)/(\d+)(?:#.+)?')                     # aceita o id de uma parte (zed/13#esqueleto/Osso) e fica com o slot
TABELAS = {'meta', 'campeoes', 'skins', 'clipes', 'anms'}           # sem uma delas não há prova. As outras viram lacuna do registro
ESPERADAS = ('campeoes', 'grafos', 'clipes', 'misturas', 'anms', 'medidas', 'corpos', 'cores')        # vazia ou ausente vira lacuna; as demais só entram na assinatura
FORA = {'trabalho', 'entrega', 'referencias', '__pycache__', 'estado.json', MANIFESTO}


class _Falta(ValueError):
    pass


def _sha(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(',', ':'), default=bytes.hex).encode()).hexdigest()


def _abrir():
    if not banco.BANCO.is_file():                                   # banco.abrir baixaria 455 MB
        raise _Falta('catálogo da Riot ausente: ./f base restaurar')
    db = banco.abrir(False)
    db.row_factory = sqlite3.Row
    return db


def _patch(db):
    """-> (patch, versão do banco, tabelas presentes)"""
    tem = {r[0] for r in db.execute("select name from sqlite_master where type='table'")}
    if falta := TABELAS - tem:
        raise _Falta('catálogo incompleto, falta ' + ', '.join(sorted(falta)))
    meta = dict(db.execute("select chave,valor from meta where chave in ('patch','versao_do_banco')").fetchall())
    if not meta.get('patch'):
        raise _Falta('o catálogo não diz de qual patch é')
    return meta['patch'], meta.get('versao_do_banco'), tem


def _onde(f, p=None):
    for nome, raiz in (('projeto', p), ('forja', RAIZ)):
        if raiz and f.is_relative_to(raiz):
            return dict(raiz=nome, caminho=f.relative_to(raiz).as_posix(), existe=f.exists())
    return dict(raiz=None, caminho=f.as_posix(), existe=f.exists())


def _linhas_do_slot(t, colunas, s):
    """Como achar na tabela o que é deste slot, pela coluna mais precisa que ela tem. -> (condição, valores) ou None"""
    do_grafo = 'select anm from clipes where grafo=?'
    if t == 'anms':
        return f'anm in ({do_grafo})', [s['grafo']]
    if 'grafo' in colunas:
        return 'grafo=?', [s['grafo']]
    if 'conteudo' in colunas:
        return f'conteudo in (select conteudo from anms where anm in ({do_grafo}))', [s['grafo']]
    if 'skl' in colunas:
        return 'skl=?', [s['skl']]
    if {'ch', 'skin'} <= colunas:
        return 'ch=? and skin=?', [s['ch'], s['skin']]
    if 'ch' in colunas:                                             # `trocas` guarda o grafo nesta coluna
        return 'ch in (?,?)', [s['ch'], s['grafo']]
    return None


def _marcas(db, tem, s, _feitas={}):
    """{tabela: assinatura das linhas deste slot}, {tabela: quantas}. Validar 17 pedidos perguntava isto 300 vezes: no mesmo processo só se relê quando o arquivo do banco muda."""
    chave = [_sha(s)]
    for f in banco.BANCO, Path(f'{banco.BANCO}-wal'):
        e = f.stat() if f.is_file() else None
        chave += [str(f), *((e.st_ino, e.st_size, e.st_mtime_ns) if e else ())]
    chave = tuple(chave)
    if chave not in _feitas:
        marcas, contagem = dict(skins=_sha(s)), dict(skins=1)
        for t in sorted(x for x in tem if x not in ('meta', 'skins') and not x.startswith('sqlite_')):
            if pede := _linhas_do_slot(t, {c[1] for c in db.execute(f'pragma table_info("{t}")')}, s):
                L = [dict(r) for r in db.execute(f'select * from "{t}" where {pede[0]}', pede[1])]
                marcas[t], contagem[t] = _sha(sorted(map(_sha, L))), len(L)
        _feitas[chave] = marcas, contagem
    return tuple(map(dict, _feitas[chave]))


def _registro(db, tem, s, papel, recursos, limites=()):
    """Tudo o que o banco guarda do slot entra na assinatura: mudou uma linha, a comparação feita antes é de outro catálogo."""
    marcas, contagem = _marcas(db, tem, s)
    return dict(origem='riot', papel=papel, id=f'{s["ch"]}/{s["skin"]}', ch=s['ch'], slot=s['skin'], nome=s.get('nome'), grafo=s['grafo'], skn=s['skn'], skl=s['skl'],
                recursos=[dict(tipo='banco', **_onde(banco.BANCO)), *recursos], contagem=contagem, assinatura=_sha(marcas),
                lacunas=[f'{t}: ' + ('tabela ausente' if t not in tem else 'nenhuma linha deste slot') for t in ESPERADAS if not contagem.get(t)], limites=list(limites))


def _skins(db, onde, *a):
    return [dict(r) for r in db.execute(f'select * from skins where {onde} order by ch,skin', a)]


def _anms(db, P, modelo):
    """ANMs originais do projeto contra o catálogo, byte a byte pelo resumo. -> (iguais, diferentes, fora do catálogo)"""
    r = [], [], []
    d = P.rel(modelo, 'animacoes') if 'animacoes' in P.modelos()[modelo] else None
    for f in sorted(P.orig(d).glob('*.anm')) if d else ():
        x = db.execute('select conteudo from anms where anm=?', (f'{hash_caminho(f"{d}/{f.name}".lower()):016x}',)).fetchone()
        r[2 if not x or not x[0] else x[0] != hashlib.blake2b(f.read_bytes(), digest_size=8).hexdigest()].append(f.name)
    return r


def _da_riot(db, tem, P, modelo, patch):
    cfg = P.modelos()[modelo]
    if falta := [k for k in ('skn', 'skl') if not cfg.get(k)]:
        raise _Falta(f'modelo {modelo}: skin.toml sem {" e ".join(falta)}')
    malha = [f'{hash_caminho(P.rel(modelo, k)):016x}' for k in ('skn', 'skl')]
    b = re.search(r'characters/([^/]+)/skins/skin(\d+)\.bin$', P.rel(modelo, 'bin')) if cfg.get('bin') else None
    if b:                                                           # chromas dividem a malha com a skin: só o BIN diz o slot
        L = _skins(db, 'ch=? and skin=?', b[1], int(b[2]))
        if not L:
            raise _Falta(f'modelo {modelo}: o catálogo não tem {b[1]}/{int(b[2])}')
        if [L[0]['skn'], L[0]['skl']] != malha:
            raise _Falta(f'modelo {modelo}: em {b[1]}/{int(b[2])} o catálogo aponta outra malha ou outro esqueleto')
    else:
        L = _skins(db, 'skn=? and skl=? and chroma=0', *malha)
        if len(L) != 1:
            raise _Falta(f'modelo {modelo}: ' + ('malha e esqueleto sem registro no catálogo' if not L else 'malha partilhada por ' + ', '.join(f'{s["ch"]}/{s["skin"]}' for s in L)) + '. Informe `bin` no skin.toml')
    s = L[0]
    if modelo == 'principal' and s['ch'] != P.campeao:
        raise _Falta(f'o skin.toml diz {P.campeao}, mas os arquivos são de {s["ch"]}/{s["skin"]}')
    iguais, outros, fora = _anms(db, P, modelo)
    if outros:
        raise _Falta(f'modelo {modelo}: {len(outros)} ANMs originais não são os do patch {patch} ({", ".join(outros[:3])}). Extraia de novo ou atualize o catálogo')
    if not iguais:
        raise _Falta(f'modelo {modelo}: nenhum ANM original do projeto está no catálogo, o patch {patch} não fica provado')
    recursos = [dict(tipo=k, **_onde(P.orig(P.rel(modelo, k)), P.pasta)) for k in ('skn', 'skl', 'animacoes', 'bin', 'bin_anim') if cfg.get(k)]
    r = _registro(db, tem, s, 'partida' if modelo == 'principal' else 'partida:' + modelo, recursos,
                  ['é o original deste projeto, não uma referência independente', 'os ANMs provam o patch; malha, esqueleto e BIN são conferidos só pelo caminho'])
    return r | dict(prova=dict(anms_iguais=len(iguais), anms_fora_do_catalogo=fora))


def _sem_par(db, P):
    """Levanta se o objeto dito original usa malha, esqueleto ou animação da Riot."""
    for m, cfg in P.modelos().items():
        for k in ('skn', 'skl'):
            if cfg.get(k) and (L := _skins(db, f'{k}=?', f'{hash_caminho(P.rel(m, k)):016x}')):
                raise _Falta(f'{P.campeao!r} não está no catálogo, mas o {k} de {m} é de {L[0]["ch"]}/{L[0]["skin"]}. Corrija `campeao` no skin.toml')
    for f in sorted(P.original.rglob('*.anm')):
        if x := db.execute('select ch from anms where conteudo=?', (hashlib.blake2b(f.read_bytes(), digest_size=8).hexdigest(),)).fetchone():
            raise _Falta(f'{P.campeao!r} não está no catálogo, mas {f.name} é uma animação de {x[0]}. Corrija `campeao` no skin.toml')


def _dependencias(P):
    r = {}
    for x in sorted(P.pasta.iterdir()):
        if x.name.startswith(('.', 'copia_')) or x.name in FORA:
            continue
        for f in [x] if x.is_file() else sorted(x.rglob('*')):
            if f.is_file() and '__pycache__' not in f.parts and not f.name.startswith('.') and f.suffix != '.md':
                r[f.relative_to(P.pasta).as_posix()] = digest(f).hex()
    return r


def _da_construcao(db, P):
    _sem_par(db, P)
    arq, comando = P.pasta / MANIFESTO, 'catalogo_comparacao.registrar_construcao(pasta, descricao)'
    if not arq.is_file():
        raise _Falta(f'{P.campeao!r} não existe no catálogo da Riot. Se é um objeto original, registre a construção com {comando}; se não é, corrija `campeao`')
    try:
        m = json.loads(arq.read_text(encoding='utf8'))
        antes, descricao, marca = m['dependencias'], m['descricao'], m['assinatura']
        certo = m['esquema'] == VERSAO and m['origem'] == 'construcao_local' and m['ch'] == P.campeao and isinstance(antes, dict) and marca == _sha([m['ch'], descricao, antes])
    except (ValueError, KeyError, TypeError) as e:
        raise _Falta(f'{MANIFESTO} ilegível: {type(e).__name__} {e}') from None
    if not certo:
        raise _Falta(f'{MANIFESTO} não confere com a própria assinatura ou é de outro objeto. Refaça com {comando}')
    agora = _dependencias(P)
    if mudou := sorted(k for k in antes.keys() | agora.keys() if antes.get(k) != agora.get(k)):
        raise _Falta(f'{MANIFESTO} é de outra versão: mudou {", ".join(mudou[:4])}{"..." if len(mudou) > 4 else ""}. Confira e refaça com {comando}')
    return dict(origem='construcao_local', papel='partida', id=f'local:{P.campeao}', ch=P.campeao, slot=None, nome=descricao, grafo=P.modelos()['principal'].get('bin_anim'), skn=None, skl=None,
                recursos=[dict(tipo='manifesto', **_onde(arq, P.pasta))], contagem=dict(dependencias=len(antes)), assinatura=marca, lacunas=['sem registro da Riot'],
                limites=['objeto original: não é fonte externa e não sustenta faixa da Riot', 'código importado de fora da pasta do projeto não entra no manifesto'])


def _projeto(p):
    p = Path(p)
    if not (p / 'skin.toml').is_file():                             # Projeto procuraria outro de mesmo nome em skins/
        raise _Falta(f'sem skin.toml em {p}')
    try:
        P = Projeto(p, leitura=True)
        P.modelos()['principal']
    except (SystemExit, KeyError, AttributeError, TypeError, ValueError) as e:
        raise _Falta(f'skin.toml incompleto ou ilegível: {type(e).__name__} {e}') from None
    return P


def registrar_construcao(p, descricao):
    """Congela as dependências de um objeto sem par na Riot e devolve o manifesto. Refazer é um ato explícito: `consultar` nunca grava."""
    if len(descricao.strip()) < 15:
        raise ValueError('diga em uma frase o que é o objeto original')
    P = _projeto(p)
    with closing(_abrir()) as db:
        _patch(db)
        if _conhecido(db, P.campeao):
            raise _Falta(f'{P.campeao} existe no catálogo da Riot: a comparação usa o registro dele')
        _sem_par(db, P)
    dep = _dependencias(P)
    m = dict(esquema=VERSAO, origem='construcao_local', ch=P.campeao, descricao=descricao.strip(), dependencias=dep, assinatura=_sha([P.campeao, descricao.strip(), dep]))
    tmp = P.pasta / ('.' + MANIFESTO)
    tmp.write_text(json.dumps(m, ensure_ascii=False, indent=1) + '\n', encoding='utf8')
    tmp.replace(P.pasta / MANIFESTO)
    return m


def _conhecido(db, ch):
    return db.execute('select 1 from campeoes where ch=? union select 1 from skins where ch=?', (ch, ch)).fetchone() is not None


def _bytes_do_catalogo(db, s, arquivos):
    """O que foi lido do cliente é o que o banco mediu? `arquivos`: skn e skl (hash do caminho) e anms {hash do caminho: resumo do conteúdo}."""
    if outros := [k for k in ('skn', 'skl') if arquivos.get(k) and arquivos[k] != s[k]]:
        raise _Falta(f'{s["ch"]}/{s["skin"]}: o arquivo lido aponta outro {" e ".join(outros)}')
    for a, conteudo in arquivos.get('anms', {}).items():
        x = db.execute('select conteudo from anms where anm=?', (a,)).fetchone()
        if not x or x[0] != conteudo:
            raise _Falta(f'{s["ch"]}/{s["skin"]}: a animação {a} ' + ('não está no catálogo' if not x else 'não é a do patch do catálogo'))


def consultar_lados(lados):
    """Os dois lados de uma comparação, cada um com o seu registro. `lados`: {rótulo: dict(projeto=pasta, arquivos={...}) ou dict(id='zed/13', arquivos={...})}.

    -> o dict de `consultar`, mais `lados`: {rótulo: ids} e `provados`: {rótulo: quantos ANMs lidos são os do banco}. `arquivos`, opcional, prova que os bytes lidos são os do banco (ver `_bytes_do_catalogo`)."""
    r = dict(estado='inconclusivo', motivo='', versao=VERSAO, patch=None, banco=None, assinatura=None, registros=[], lados={}, provados={})
    faltas, feitos = [] if lados else ['nenhum lado informado'], {}
    for rotulo, x in lados.items():
        chave = str(x['projeto']) if x.get('projeto') else x.get('id')
        if not chave:
            faltas.append(f'{rotulo}: procedência desconhecida')
            continue
        if chave not in feitos:
            feitos[chave] = consultar(x['projeto']) if x.get('projeto') else consultar(None, ids=[chave])
        q = feitos[chave]
        r['patch'], r['banco'] = r['patch'] or q['patch'], r['banco'] or q['banco']
        r['lados'][rotulo] = [y['id'] for y in q['registros']]
        r['registros'] += [y for y in q['registros'] if (y['id'], y['papel']) not in {(z['id'], z['papel']) for z in r['registros']}]
        if q['estado'] != 'ok':
            faltas.append(f'{rotulo}: {q["motivo"]}')
            continue
        dono = next((y for y in q['registros'] if y['papel'] in ('partida', 'referencia')), None)
        if x.get('arquivos') and dono['origem'] == 'riot':
            try:
                with closing(_abrir()) as db:
                    _bytes_do_catalogo(db, _skins(db, 'ch=? and skin=?', dono['ch'], dono['slot'])[0], x['arquivos'])
                r['provados'][rotulo] = len(x['arquivos'].get('anms', {}))
            except (_Falta, sqlite3.Error, OSError) as e:
                faltas.append(f'{rotulo}: {e}')
    if faltas:
        return r | dict(motivo='; '.join(dict.fromkeys(faltas)))
    marcas = {(y['id'], y['papel']): y['assinatura'] for y in r['registros']}
    return r | dict(estado='ok', assinatura=_sha([VERSAO, r['patch'], sorted((k, v) for k, v in r['lados'].items()), sorted((*k, v) for k, v in marcas.items())]))


def exigir(r):
    """Devolve a consulta provada ou para com o motivo: comparação sem registro não chega a ser feita."""
    if r['estado'] != 'ok':
        raise SystemExit(f'COMPARAÇÃO RECUSADA, catálogo inconclusivo: {r["motivo"]}')
    return r


def resumo(r):
    return f'catálogo: {", ".join(x["id"] for x in r["registros"])}, patch {r["patch"]}, assinatura {r["assinatura"][:16]}'


def consultar(p, *, ids=()):
    """-> dict JSON: estado ('ok' ou 'inconclusivo'), motivo, versao, patch, banco, assinatura, registros. `ids`: referências externas, personagem/slot.
    `p=None`: pesquisa livre, só as referências.

    Os registros provados vêm mesmo quando outro falta; `assinatura` só existe em 'ok'."""
    r = dict(estado='inconclusivo', motivo='', versao=VERSAO, patch=None, banco=None, assinatura=None, registros=[])
    ids = [ids] if isinstance(ids, str) else list(ids)
    faltas = [] if p is not None or ids else ['sem projeto e sem referência: nada a consultar']
    try:
        P = _projeto(p) if p is not None else None
        with closing(_abrir()) as db:
            r['patch'], r['banco'], tem = _patch(db)
            conhecido = P and _conhecido(db, P.campeao)
            for m in () if P is None else P.modelos() if conhecido else ('principal',):
                try:
                    r['registros'].append(_da_riot(db, tem, P, m, r['patch']) if conhecido else _da_construcao(db, P))
                except _Falta as e:
                    faltas.append(str(e))
            tenho = {x['id'] for x in r['registros']}
            for i in dict.fromkeys(str(x).lower() for x in ids):
                m = ID.fullmatch(i)
                L = _skins(db, 'ch=? and skin=?', m[1], int(m[2])) if m else []
                if not L:
                    faltas.append(f'referência {i!r} ausente do catálogo. Use personagem/slot, como ahri/0')
                elif (x := f'{L[0]["ch"]}/{L[0]["skin"]}') not in tenho:
                    tenho.add(x)
                    r['registros'].append(_registro(db, tem, L[0], 'referencia', [], ['só o que o banco mediu; os arquivos do cliente não foram abertos']))
    except (_Falta, sqlite3.Error, OSError) as e:
        faltas.append(str(e) if isinstance(e, _Falta) else f'catálogo ou projeto ilegível: {type(e).__name__} {e}')
    if faltas:
        return r | dict(motivo='; '.join(faltas))
    return r | dict(estado='ok', assinatura=_sha([VERSAO, r['patch'], sorted((x['id'], x['papel'], x['assinatura']) for x in r['registros'])]))
