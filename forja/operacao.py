"""A memória do projeto dentro dos comandos normais: ler antes de agir, registrar o que foi feito e com que parâmetros, e conferir os arquivos antes de repetir o que parou no meio.

Quem guarda e versiona a memória é `estado` (`retomar`, `registrar`, `antes_de_operar`, `depois_de_operar`). Ele chega aqui como argumento, nunca por importação: assim uma etapa da skin pode usar `parametro` sem que toda mudança na Forja a deixe velha.
O diário da operação, com o hash de cada arquivo, fica em `.operacoes`; a memória guarda o resumo. Projeto sem `estado.json` ou sem pedido aberto segue como sempre foi. Nada aqui aprova: só lê, registra ou recusa.

Na etapa:  from forja.operacao import parametro
           graus = parametro('angulo_cotovelo', 20.)        # o `valor` vigente na memória (ou o `alvo`, se só houver ele); 20 se ninguém registrou
O que se lê assim é consumo provado: entra na operação, e o portão recusa a construção se o parâmetro mudar depois.
"""
import hashlib
import json
import math
import os
import re
import sys
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .assinaturas import conferencia, digest

try:
    import fcntl
except ImportError:                                                     # sem trava no Windows: operação aberta conta como interrompida
    fcntl = None

PASTA, AUTOR = '.operacoes', 'forja'                                    # oculta: não entra na marca da skin
GRAVA = dict(extrair='original', construir='pacote', empacotar='entrega')
LE = dict(construir=('original',), empacotar=('original', 'pacote'), investigar=('original', 'pacote'), validar=('original', 'pacote', 'entrega'))
SO_AVISA = ('extrair', 'investigar')                                    # conflito se resolve investigando de novo: recusar aqui fecharia a única saída
_diz = lambda *x: print(*x, file=sys.stderr, flush=True)


# ------------------------------------------------------------------ memória
def ler(estado, p):
    """A memória do projeto, ou None se ele não tem estado."""
    if not (Path(p) / 'estado.json').is_file():
        return None
    try:
        return estado.retomar(Path(p))
    except (ValueError, TimeoutError) as erro:
        sys.exit(f'memória ilegível: {erro}')


def abertos(estado, p):
    return [x['id'] for x in estado.ler(p)['pedidos'] if x['situacao'] == 'aberto'] if (Path(p) / 'estado.json').is_file() else []


def registrar(estado, p, pedido, nome, dados, **operacao):
    """Um registro da ferramenta, no lugar do anterior de mesmo nome. Se outra sessão gravou no meio, lê de novo: aqui só se acrescenta, nada do outro se perde."""
    for _ in range(6):
        m = ler(estado, p)
        velhos = [r['id'] for r in _registros(m, pedido) if r['autor'] == AUTOR and (r['operacao'] or {}).get('nome') == nome]
        try:
            return estado.registrar(Path(p), pedido, dict(autor=AUTOR, substitui=velhos, operacao=dict(nome=nome) | operacao, **dados), m['revisao'])
        except estado.retomada.Conflito:
            continue
        except (ValueError, TimeoutError) as erro:
            sys.exit(f'{pedido}: a memória não aceitou o registro de {nome}: {erro}')
    sys.exit(f'{pedido}: a memória mudou seis vezes seguidas durante o registro. Outra sessão está gravando; tente de novo')


def _registros(m, pedido):
    return [r for r in m['registros'] if r['pedido'] == pedido and not r['substituido_por']]


def parametros(m, pedido):
    """Os que alguém pediu e valem: sem os substituídos, os rejeitados e os critérios que a própria ferramenta copiou. O ID é registro.posição."""
    return [dict(x, id=f'{r["id"]}.{n}', registro=r['id'], pedido=pedido, onde=[*r['escopo']['acoes'], *r['escopo']['clipes']])
            for r in _registros(m, pedido) if r['autor'] != AUTOR and not r['rejeicao'] for n, x in enumerate(r['parametros'])]


def _restricoes(m):
    """As registradas. As que `estado` deduz de veredito e investigação já são cobradas por protecao.py e pelo portão."""
    return [z for z in m['restricoes'] if z['registro']]


def selo(m, pedido):
    """Identidade do que obriga o trabalho. A revisão sozinha não serve, porque registrar uma operação também a muda."""
    obriga = [[{k: v for k, v in x.items() if k not in ('id', 'registro')} for x in parametros(m, pedido)], [{k: z[k] for k in ('texto', 'parametro', 'min', 'max', 'unidade', 'escopo')} for z in _restricoes(m)]]
    return hashlib.sha256(json.dumps([sorted(json.dumps(x, sort_keys=True, ensure_ascii=False) for x in L) for L in obriga]).encode()).hexdigest()[:16]


def _obriga(m, pedido):
    return bool(parametros(m, pedido) or _restricoes(m))


# ------------------------------------------------------------------ parâmetros
_numero = lambda x: type(x) in (int, float)


def valor(x):
    return x['alvo'] if x['valor'] is None else x['valor']


def faixa(x):
    """(mínimo, máximo) do alvo numérico, ou None. O `valor` é o que se usa ou se mediu, não o que se exige."""
    v = x['alvo']
    return (float(v), float(v)) if _numero(v) else tuple(map(float, v)) if isinstance(v, list) else None


def medida(nome, janela=None):
    """A medida da ferramenta (`run:pernas.pe_aponta_l`) que o nome fixa, ou None. Com janela própria é outra medição, que ela não faz."""
    m = re.fullmatch(r'(?:principal:)?(\w+:[\w.:-]+)', nome or '')
    return m[1] if m and (janela is None or re.search('inteir|complet|todo', janela.lower())) else None


def exigencias(m, pedido):
    """[(id, medida, mínimo, máximo, é restrição)] do que a memória pede em número que a ferramenta mede."""
    r = [(x['id'], medida(x['nome'], x['janela']), *faixa(x), False) for x in parametros(m, pedido) if medida(x['nome'], x['janela']) and faixa(x)]
    return r + [(z['id'], medida(z['parametro']), -math.inf if z['min'] is None else z['min'], math.inf if z['max'] is None else z['max'], True) for z in _restricoes(m) if medida(z['parametro'])]


def contra_criterios(m, pedido, criterios):
    """Os critérios que não cabem na memória. Com o parâmetro, só a faixa que não se toca com a dele: as que se cruzam passam, e `validar` cobra as duas. Com a restrição, a que aceitaria furá-la."""
    r = []
    for i, nome, a, b, dura in exigencias(m, pedido) if m else ():
        for k in criterios:
            f = k.get('faixa')
            if f and k['medida'].removeprefix('principal:') == nome and (f[0] < a or f[1] > b if dura else f[1] < a or f[0] > b):
                r.append(f'{nome}: o critério aceita {f[0]:g} a {f[1]:g}, incompatível com {"a restrição" if dura else "o parâmetro"} {i}, que pede {a:g} a {b:g}')
    return r


def medir(m, pedido, mede):
    """Cada exigência com medida contra o número da versão de agora. `mede(medida)` -> número ou None."""
    r = []
    for i, nome, a, b, _ in exigencias(m, pedido) if m else ():
        v = mede(nome)
        r.append(dict(id=i, medida=nome, faixa=[a, b], agora=v, ok=None if v is None else a <= v <= b))
    return r


def _escolher(P, chave, acao):
    """Os parâmetros que a etapa quis dizer: o do ID, ou os do nome na ação. O portão refaz esta mesma escolha."""
    return [x for x in P if chave in (x['id'], x['nome']) and (acao is None or not x['onde'] or acao.lower() in x['onde'])]


def parametro(nome, padrao=..., acao=None):
    """Para a etapa: o valor vigente do parâmetro (por nome ou ID; `acao` é a ação ou o clipe do registro), anotado como consumido. Valores diferentes para o mesmo nome param a etapa: escolher é de quem registra."""
    f = os.environ.get('FORJA_PARAMETROS')
    M = json.loads(Path(f).read_text(encoding='utf8')) if f else dict(parametros=[], perdidos=[])
    achados = _escolher(M['parametros'], nome, acao)
    if not achados and M['perdidos']:
        sys.exit(f'parâmetro {nome!r}: há registros da memória perdidos ({", ".join(M["perdidos"])}), e ele pode estar num deles. Sem isso o padrão entraria calado')
    if not achados and padrao is ...:
        sys.exit(f'parâmetro {nome!r} não está na memória dos pedidos abertos. Registre com ./f estado registrar, ou dê um padrão à etapa')
    if len({json.dumps(valor(x)) for x in achados}) > 1:
        sys.exit(f'parâmetro {nome!r} tem valores incompatíveis: ' + '; '.join(f'{x["pedido"]} pede {valor(x)} ({x["id"]})' for x in achados) + '. Passe o ID ou a ação, ou substitua o registro que não vale')
    if f:
        with open(f + '.usos', 'a', encoding='utf8') as saida:
            for x in achados or [dict(id=None, nome=nome, pedido=None, valor=padrao)]:
                saida.write(json.dumps(dict(id=x['id'], nome=x['nome'], pedido=x['pedido'], valor=valor(x) if achados else padrao, acao=acao, chave=nome), ensure_ascii=False, default=str) + '\n')
    return valor(achados[0]) if achados else padrao


def _consumo(p):
    f = Path(p) / PASTA / 'consumo.json'
    return json.loads(f.read_text(encoding='utf8')) if f.is_file() else {}


# ------------------------------------------------------------------ arquivos
def _trocar(f, dados):
    t = f.with_name(f'.{f.name}.{os.getpid()}')
    t.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding='utf8')
    os.replace(t, f)


def manifesto(estado, p):
    """{grupo: {arquivo: sha}} do que uma operação lê ou grava."""
    p = Path(p)
    pasta = lambda d: [f for f in sorted(d.rglob('*')) if f.is_file() and not f.name.startswith('.')]
    grupos = dict(fontes=estado.fontes(p), original=pasta(p / 'original'), pacote=pasta(p / 'trabalho/pacote'), entrega=pasta(p / 'entrega'))
    return {g: {f.relative_to(p).as_posix(): digest(f).hex()[:16] for f in L} for g, L in grupos.items()}


def resumo(m):
    return {g: hashlib.sha256(json.dumps(x, sort_keys=True).encode()).hexdigest()[:16] for g, x in m.items()}


def diferencas(a, b):
    """{grupo: [arquivos que mudaram, sumiram ou nasceram]}"""
    r = {g: sorted(k for k in a[g].keys() | b[g].keys() if a[g].get(k) != b[g].get(k)) for g in a}
    return {g: L for g, L in r.items() if L}


def _travar(f):
    """Arquivo aberto e trancado, ou None se outro processo vivo o tem. A trava some com o processo, mesmo morto à força."""
    h = open(f, 'a+', encoding='utf8')
    try:
        if fcntl:
            fcntl.flock(h, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return h
    except OSError:
        h.close()


# ------------------------------------------------------------------ a operação
def _agora():
    return datetime.now().isoformat(timespec='seconds')


def _do_diario(x):
    """O que o diário sabe da memória lida no início. O de antes de haver `contexto` não guardou revisão nem de quem era cada parâmetro: fica nulo e dito, com a lista dele como veio."""
    if 'contexto' in x:
        return lambda i: dict(revisao=x['contexto']['revisao'], usa=x['contexto']['usa'], parametros=[k for k, dono in x['parametros'].items() if dono == i])
    return lambda i: dict(revisao=None, usa=None, parametros=None, parametros_do_diario=x.get('parametros'), desconhecidos=['revisao', 'usa', 'parametros', 'venceram'])


def _anotar(estado, p, x, situacao, dados=None, **mais):
    """O resumo da operação na memória de cada pedido dela que continua aberto."""
    vivos, sabe = abertos(estado, p), _do_diario(x)
    for i in x['pedidos']:
        if i in vivos:
            registrar(estado, p, i, x['comando'], dict(intervencao=f'./f {x["comando"]} {" ".join(x["argumentos"])}'.strip() + f': {situacao}', **(dados or {})), id=x['id'], situacao=situacao, inicio=x['inicio'],
                      antes=resumo(x['antes']), **sabe(i), **mais)


def _interrompidas(estado, p, comando):
    """O que ficou aberto sem dono vivo. Confere os hashes, diz o que mudou e recusa o comando que leria um resultado pela metade. -> [(diário, comando que o resolve ou None)]"""
    r = []
    for f in sorted((p / PASTA).glob('aberta_*.json')):
        trava = _travar(f)
        if trava is None:
            x = json.loads(f.read_text(encoding='utf8') or '{}')
            if comando in GRAVA or x.get('comando') in GRAVA:
                sys.exit(f'./f {x.get("comando")} está rodando neste projeto desde {x.get("inicio")}. Espere terminar: os dois mexem nos mesmos arquivos')
            continue
        with trava:
            try:
                x = json.loads(f.read_text(encoding='utf8'))
            except ValueError:                                          # morreu antes de anotar: não chegou a agir
                f.unlink()
                continue
            with conferencia():                                         # depois de uma morte súbita, só vale o que se lê do disco
                mudou = diferencas(x['antes'], manifesto(estado, p))
            lista = [k for L in mudou.values() for k in L]
            _diz(f'interrompida: ./f {x["comando"]} de {x["inicio"]} não terminou. ' + (f'Conferidos os hashes, mudaram desde então: {", ".join(lista[:6])}' + (f' e mais {len(lista) - 6}' if len(lista) > 6 else '') if lista else 'Conferidos os hashes, nada mudou: pode repetir'))
            if not (f.with_suffix('.conferida')).exists():
                venceram = estado.depois_de_operar(p, x['contexto'])['venceram'][:20] if 'contexto' in x else None      # sem o que valia antes, não há como saber
                _anotar(estado, p, x, 'interrompida', dict(pendencias=[f'./f {x["comando"]} parou no meio. ' + (f'{len(lista)} arquivos mudaram desde o início' if lista else 'Nenhum arquivo mudou')]), mudaram=lista[:20], total_mudou=len(lista), venceram=venceram)
                f.with_suffix('.conferida').touch()
            grupo = GRAVA.get(x['comando'])
            if grupo in mudou and grupo in LE.get(comando, ()):
                sys.exit(f'./f {comando} leria um resultado pela metade: {grupo} mudou desde ./f {x["comando"]}, que não terminou. Repita antes ./f {x["comando"]} {p.name}')
            r.append((f, x['comando'] if grupo in mudou else None))
    return r


def mostrar(m, pedidos):
    """O que a sessão precisa saber antes de agir, em poucas linhas. O que vale para vários pedidos sai uma vez só: com 17 abertos eram 50 linhas iguais, e o laudo sumia no fim delas.
    O resto está em ./f estado retomar."""
    num = lambda v: 'desconhecido' if v is None else ' a '.join(f'{y:g}' for y in v) if isinstance(v, list) else f'{v:g}' if _numero(v) else v
    enxuto = lambda t: re.sub(r"\(ossos \[([^\]]*)\]\)", lambda x: f'({n} ossos)' if (n := x[1].count(',') + 1) > 4 else x[0], ' '.join(t.split()))
    blocos = {}
    for i in pedidos:
        R = _registros(m, i)
        for titulo, L in (('parâmetro', [(f'{x["nome"]} = {num(x["valor"])}, alvo {num(x["alvo"])}, em {num(x["unidade"])}, janela {num(x["janela"])}', x['id']) for x in parametros(m, i)]),
                          ('restrição', [(z['texto'], z['id']) for z in m['restricoes'] if z['alcance'] == 'global' or z['pedido'] == i]),
                          ('já rejeitada', [(f'{r["intervencao"] or r["hipotese"] or "sem descrição"}: {r["rejeicao"]["motivo"]}', r['id']) for r in R if r['rejeicao']]),
                          ('pendência', [(y, '') for r in R for y in r['pendencias']]),
                          ('evidência vencida', [(z['id'], '') for z in m['evidencias']['itens'] if z['pedido'] == i and z['estado'] == 'vencida'])):
            for texto, de in L:
                blocos.setdefault(titulo, {}).setdefault(enxuto(texto), {})[i] = de
    lista = lambda P: ', '.join(P[:3]) + (f' e mais {len(P) - 3}' if len(P) > 3 else '')
    if blocos:
        _diz(f'memória de {lista(pedidos)}, revisão {m["revisao"]}:')
    for titulo, L in blocos.items():
        cabe = 0 if titulo == 'evidência vencida' else 8                     # o nome dela é um código: basta saber quantas e onde ver
        for texto, donos in list(L.items())[:cabe]:
            de = next(iter(donos.values())) if len(set(donos.values())) == 1 else ''                     # a restrição global tem o mesmo registro em todos
            _diz(f'  {titulo}: {texto}' + (f' ({de})' if de else '') + (f' [{lista(list(donos))}]' if len(pedidos) > 1 else ''))
        if len(L) > cabe:
            _diz(f'  {"e mais " if cabe else ""}{len(L) - cabe} do tipo {titulo}: ./f estado retomar {m["projeto"]} --pedido {pedidos[0] if len(pedidos) == 1 else "ID"}')


class Operacao:
    """O que está em curso. `env` vai para as etapas; `etapa(nome)` guarda o que cada uma consumiu."""

    def __init__(self, x, f, m):
        self.x, self.f, self.m, self.consumo = x, f, m, {}
        self.arquivo = f.with_name(f'parametros_{x["id"]}.json')
        self.usos = Path(str(self.arquivo) + '.usos')

    def env(self):
        self.usos.unlink(missing_ok=True)
        _trocar(self.arquivo, dict(parametros=[y for i in self.x['pedidos'] for y in parametros(self.m, i)], perdidos=[z['registro'] for z in self.m['lacunas'] if z['tipo'] in ('registro_perdido', 'esquema')]))
        return {'FORJA_PARAMETROS': str(self.arquivo)}

    def etapa(self, nome):
        L = [json.loads(z) for z in self.usos.read_text(encoding='utf8').splitlines()] if self.usos.is_file() else []
        self.consumo[nome] = [y for k, y in enumerate(L) if y not in L[:k]]
        f = self.f.with_name('consumo.json')
        _trocar(f, _consumo(self.f.parent.parent) | {nome: self.consumo[nome]})


class _Nenhuma:
    """Projeto sem memória: os comandos seguem iguais."""
    env = staticmethod(dict)
    etapa = staticmethod(lambda nome: None)


@contextmanager
def operar(estado, p, comando, pedido=None, argumentos=()):
    """Lê a memória, confere o que parou no meio, abre o diário com os hashes e, na saída, registra `concluida` ou `falhou`. Morta no meio (ou Ctrl+C), fica aberta para a próxima conferir."""
    p = Path(p)
    pedidos = [i for i in abertos(estado, p) if pedido in (None, i)]
    if not pedidos:
        yield _Nenhuma()
        return
    m = ler(estado, p)
    mostrar(m, pedidos)
    P = {y['id']: i for i in pedidos for y in parametros(m, i)}
    # Em `usa` só as restrições: citar o registro do parâmetro cobraria as evidências dele, e toda construção as vence. A revisão já acusa parâmetro trocado.
    contexto = estado.antes_de_operar(p, comando, pedido, usa={z['id'] for z in _restricoes(m)}, revisao=m['revisao'])
    if contexto['impede']:
        texto = '\n- '.join([f'a memória impede ./f {comando}. Veja ./f estado retomar {p.name}', *contexto['impede']])
        if comando not in SO_AVISA:
            sys.exit(texto)
        _diz(texto.replace('impede', 'tem pendência que impedirá construir e validar depois de', 1))
    d = p / PASTA
    d.mkdir(exist_ok=True)
    x = dict(id=f'op_{uuid.uuid4().hex[:12]}', comando=comando, argumentos=[str(a) for a in argumentos][:20], pedidos=pedidos, inicio=_agora(), parametros=P, contexto=contexto)
    f = d / f'aberta_{x["id"]}.json'
    with open(d / 'trava', 'a+') as entrada:                            # dois comandos não entram juntos
        if fcntl:
            fcntl.flock(entrada, fcntl.LOCK_EX)
        baixar = _interrompidas(estado, p, comando)
        x['antes'] = manifesto(estado, p)
        trava = _travar(f)
        trava.write(json.dumps(x, ensure_ascii=False))                  # no mesmo arquivo: trocar por outro soltaria a trava
        trava.flush()
    op = Operacao(x, f, m)
    situacao, motivo = 'concluida', None
    try:
        yield op
    except SystemExit as erro:
        if erro.code not in (None, 0):
            situacao, motivo = 'falhou', str(erro.code)[:300]
        raise
    except Exception as erro:
        situacao, motivo = 'falhou', f'{type(erro).__name__}: {erro}'[:300]
        raise
    except BaseException:
        situacao = None                                                 # Ctrl+C: fica aberta
        raise
    finally:
        try:
            if situacao:
                depois = manifesto(estado, p)
                lista = [k for L in diferencas(x['antes'], depois).values() for k in L]
                fim = ler(estado, p)
                mudou = [i for i in pedidos if selo(fim, i) != selo(m, i)]
                if mudou:
                    _diz(f'{", ".join(mudou)}: a memória mudou durante ./f {comando}. O resultado é da versão anterior dela')
                venceram = estado.depois_de_operar(p, contexto)['venceram']
                if venceram:
                    _diz('evidências que venceram com esta operação: ' + ', '.join(venceram[:8]) + (f' e mais {len(venceram) - 8}' if len(venceram) > 8 else ''))
                _anotar(estado, p, x, situacao, fim=_agora(), depois=resumo(depois), mudaram=lista[:20], total_mudou=len(lista), consumidos=[dict(y, etapa=e) for e, L in op.consumo.items() for y in L][:60], venceram=venceram[:20], motivo=motivo, memoria_mudou=mudou)
                f.unlink(missing_ok=True)
                for g, falta in baixar if situacao == 'concluida' else ():
                    if falta is None or falta == comando and not (comando == 'construir' and estado.desatualizadas(p)):
                        g.unlink(missing_ok=True)
                        g.with_suffix('.conferida').unlink(missing_ok=True)
        finally:
            trava.close()
            op.arquivo.unlink(missing_ok=True)
            op.usos.unlink(missing_ok=True)


# ------------------------------------------------------------------ investigação, prova e portão
def da_investigacao(estado, p, x, c):
    """O que a conclusão ensina a quem retomar: a causa ou a direção da criação, os critérios com a faixa resolvida e as referências, cada uma presa ao arquivo dela."""
    fim = lambda k: all(map(math.isfinite, k['faixa']))
    K = [dict(nome=k['medida'], alvo=[float(v) for v in k['faixa']] if fim(k) else None, metodo='./f funcional' if fim(k) else f'./f funcional, de {k["faixa"][0]:g} a {k["faixa"][1]:g}', origem=f'critério da investigação, partida {k["antes"]:g}') for k in c.get('criterios') or []]
    E = []
    for n, r in enumerate(c.get('referencias') or []):
        arquivo = r.get('imagem') or r.get('arquivo')
        E.append(dict(nome=f'referencia_{n + 1}', arquivo=arquivo, diz=r.get('ensina', '')[:600] or None, metodo=r.get('fonte'), depende=dict(arquivo=[arquivo])))
    dito = dict(hipotese=c['causa'][:2000]) if c.get('causa') else dict(intervencao=f'criação: {c["direcao"]}'[:2000])          # skin ou peça nova não tem defeito a explicar
    registrar(estado, p, x['id'], 'investigacao', dict(escopo=dict(acoes=[], clipes=x.get('clipes') or [], regioes=[]), parametros=K, evidencias=E, **dito))


def do_laudo(estado, p, pedido, marca):
    """A validação em ordem como evidência. Vence quando muda a versão, o laudo ou a investigação. Não é aprovação."""
    laudo = 'trabalho/validacao.json'
    registrar(estado, p, pedido, 'validacao', dict(evidencias=[dict(nome='validacao', arquivo=laudo, diz=f'medidas em ordem na versão {marca[:16]}. Falta o olho do dono', metodo='./f validar', depende=dict(projeto=['*'], arquivo=[laudo, f'.investigacao/{pedido}.json']))]))


def vinculo(m, pedidos):
    """O que o laudo guarda: a memória com que cada pedido foi validado. Sem a revisão, que toda operação muda."""
    return {i: selo(m, i) for i in pedidos} if m else {}


def recusas(estado, p, laudo, pedidos):
    """(o que impede, ressalvas) por causa da memória: ela mudou depois do laudo, ou a construção usou um valor que não vale mais."""
    erros, avisos, m = [], [], ler(estado, p) if pedidos else None
    if m is None:
        return erros, avisos
    P = [x for i in pedidos for x in parametros(m, i)]
    for i in pedidos:
        guardado = ((laudo or {}).get('memoria') or {}).get(i)
        if laudo and (guardado != selo(m, i) if guardado else _obriga(m, i)):
            erros.append(f'{i}: a memória mudou depois da validação. Rode ./f validar {Path(p).name}')
    lidos = set()
    for etapa, L in _consumo(p).items():
        for y in L:
            if y['pedido'] and y['pedido'] not in pedidos:
                continue
            agora = _escolher(P, y.get('chave', y['nome']), y['acao'])
            lidos |= {x['id'] for x in agora}
            if any(valor(x) != y['valor'] for x in agora) or y['pedido'] and not agora:
                erros.append(f'{etapa} foi construída com {y["nome"]} = {y["valor"]}, e a memória agora diz {" e ".join(str(valor(x)) for x in agora) or "que ele não vale mais"}. Rode ./f construir {Path(p).name} --desde {etapa}')
    conferidos = {i for k in pedidos for i, *_ in exigencias(m, k)}
    soltos = [f'{x["nome"]} ({x["id"]})' for x in P if x['id'] not in lidos | conferidos]
    if soltos:
        avisos.append('parâmetros que nenhuma etapa leu e nenhuma medida confere: ' + ', '.join(soltos))
    return erros, avisos


def no_estado(estado, args):
    """`./f estado ...`. A prova só entra se a memória ainda é a do laudo, e fica registrada com a versão de que depende."""
    import argparse
    z = argparse.ArgumentParser(add_help=False, exit_on_error=False)
    for k in ('nome', 'id', 'imagem'):
        z.add_argument(k)
    z.add_argument('--vi', required=True)
    try:
        a = z.parse_args(args[1:]) if args[:1] == ['prova'] and not {'-h', '--help'} & set(args) else None
    except (argparse.ArgumentError, SystemExit):
        a = None                                                        # quem explica o erro de uso é o próprio comando
    p = a and estado.pasta(a.nome)
    if not a or a.id not in abertos(estado, p):
        return estado.main(args)
    f = p / 'trabalho/validacao.json'
    if erros := recusas(estado, p, json.loads(f.read_text(encoding='utf8')) if f.is_file() else None, [a.id])[0]:
        sys.exit('A PROVA NÃO VALE:\n- ' + '\n- '.join(erros))
    estado.main(args)
    prova = estado.item(estado.ler(p), a.id)['prova']
    registrar(estado, p, a.id, 'prova', dict(evidencias=[dict(nome='prova', arquivo=prova['imagem'], diz=prova['vi'], metodo='olho do agente', depende=dict(projeto=['*']))]))
