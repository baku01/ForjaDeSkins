"""O que o projeto já sabe, para continuar sem reabrir o que foi decidido: `./f estado retomar` e `./f estado registrar`.

Cada registro é um arquivo imutável em `.decisoes/<id>.registro` (memoria.guardar) e o índice, com a revisão, fica no `estado.json`.
Quem chama é `estado`: aqui não se importa `estado`, só se recebe o que ele leu.

  Vale o que está no índice. Registro que a gravação interrompida deixou fora dele aparece como lacuna, com o conteúdo, e não muda nada até ser repetido.
  Restrição vale até alguém retirá-la com motivo. Substituir o registro que a criou não a apaga.
  Evidência é conferida uma a uma: vence só a que depende do que mudou.
  Nada aqui aprova: etapa provada é medida, comparação A/B é preferência. Aprovar é `./f estado veredito`.
"""
import fnmatch
import hashlib
import json
import math
import re
import sqlite3
import unicodedata
from functools import cache, lru_cache
from pathlib import Path

from .. import assinaturas
from ..base import BANCO, RAIZ
from ..catalogo_termos import traduzir
from . import memoria

ESQUEMA = 1
RESTAURA = './f base restaurar'
LIMITE = 24_000                  # bytes: registro é resumo, o volume fica no arquivo que a evidência cita
TECLA = dict(q='spell1', w='spell2', e='spell3', r='spell4', p='passive')
LADOS = dict(esquerdo='esquerdo', esquerda='esquerdo', left='esquerdo', direito='direito', direita='direito', right='direito', centro='centro')
# O que olhar junto: mexer numa quase sempre mexe nas outras. O detalhe que falta em `funcional.LIGADAS`, que só tem o membro inteiro.
LIGADAS = dict(
    ombro='braco tronco', braco='ombro antebraco mao', antebraco='braco mao', mao='antebraco braco arma', arma='mao',
    tronco='ombro pescoco quadril soltas', quadril='tronco perna', perna='quadril pe', pe='perna', pescoco='tronco cabeca',
    cabeca='pescoco rosto', rosto='cabeca', soltas='tronco', corpo='')
SOBRE = ('pintura', 'emissor', 'malha', 'rig')              # valem em cima de qualquer região do corpo
ALIAS = {a: k for k, v in dict(
    ombro='ombros shoulder clavicula', braco='bracos arm arms cotovelo', antebraco='antebracos forearm punho pulso', mao='maos hand hands dedo dedos garra garras',
    arma='armas weapon lamina', tronco='torso peito lombo costas dorso coluna spine chest barriga', quadril='bacia cintura hip hips pelvis',
    perna='pernas leg legs coxa joelho canela', pe='pes foot feet', pescoco='neck', cabeca='head', rosto='face boca olho olhos mandibula lingua',
    soltas='tentaculo tentaculos capa cabelo cauda asa asas faixa pano saia', corpo='todo tudo body', pintura='textura texturas cor uv pele',
    emissor='emissores efeito efeitos vfx particula particulas', malha='forma peso pesos', rig='esqueleto osso ossos').items() for a in v.split()}
SUFIXO = dict(textura='.tex', rig='.skl', malha='.skn', animacao='.anm')
CAMPOS = dict(
    escopo=('acoes', 'clipes', 'regioes', 'lados', 'emissores'),
    parametros=('nome', 'unidade', 'valor', 'alvo', 'janela', 'metodo', 'detector', 'origem'),
    restricoes=('texto', 'alcance', 'origem', 'fala', 'parametro', 'min', 'max', 'unidade'),
    retira=('id', 'motivo', 'fala'),
    referencia=('id', 'snapshot', 'arquivo', 'patch', 'papel'),
    evidencias=('nome', 'arquivo', 'diz', 'amostra', 'confianca', 'metodo', 'patch', 'depende'),
    rejeicao=('motivo',),
    etapa=('nome', 'provada_por'))
LISTAS = ('parametros', 'restricoes', 'retira', 'evidencias')
TEXTOS = ('hipotese', 'intervencao', 'proximo')
FRASES = ('pendencias', 'bloqueios')
OPCIONAIS = {'fala', 'parametro', 'min', 'max', 'retira', 'rejeicao', 'substitui', 'lados', 'emissores', 'restricoes.unidade', 'operacao'}      # ausentes sem que isso seja lacuna


class Conflito(ValueError):
    """A revisão esperada não é a atual: outro processo gravou. Retome antes de repetir."""

    def __init__(self, texto, atual):
        super().__init__(texto)
        self.atual = atual


def _exige(ok, texto):
    if not ok:
        raise ValueError(texto)


def _plano(x):
    return ''.join(c for c in unicodedata.normalize('NFD', str(x).lower()) if not unicodedata.combining(c)).strip()


def acao(x):
    """'E' e 'corrida' viram o nome do clipe da Riot; o que não se reconhece fica como veio."""
    x = _plano(x)
    return TECLA.get(x) or traduzir(x)['acao'] or x


def regiao(x):
    """'braço esquerdo' -> ('braco', 'esquerdo')"""
    lado = nome = None
    for w in _plano(x).split():
        if w in LADOS:
            lado = LADOS[w]
        elif w not in ('do', 'da', 'de'):
            _exige(nome is None, f'uma região por vez: {x!r}')
            nome = ALIAS.get(w, w)
    _exige(nome in LIGADAS or nome in SOBRE, f'região {x!r} não existe. Há: ' + ', '.join([*LIGADAS, *SOBRE]))
    return nome, lado


def mesma_acao(a, b):
    """spell3 cobre spell3_toidle, attack cobre attack1; spell1 não cobre spell10."""
    a, b = sorted((_plano(a), _plano(b)), key=len)
    return a == b or b.startswith(a) and (b[len(a)] == '_' or b[len(a)].isdigit() and not a[-1].isdigit())


# ------------------------------------------------------------------ de que depende cada evidência
def _sha(dado):
    return hashlib.sha256(dado).hexdigest()[:16]


def _do_arquivo(f):
    return assinaturas.digest(f).hex()[:16]


@lru_cache(maxsize=64)
def _sistemas(f, digest):
    """[('sistema' ou 'sistema:emissor', impressão)] de um BIN. A assinatura está na chave: só se abre de novo o BIN que mudou."""
    from .. import formatos as fm
    r = []
    grava = lambda h, classe, dado: _sha(fm._nucleo().bin_gravar(3, [], [(h, classe, dado)], b''))
    for e in fm.Bin(f.read_bytes()).entradas:
        if s := fm.valor(e, 'particleName'):
            r.append((s.lower(), grava(e.hash, e.classe, e.dado)))
            for lista in ('complexEmitterDefinitionData', 'simpleEmitterDefinitionData'):
                r += [(f"{s}:{fm.valor(x, 'emitterName')}".lower(), grava(e.hash, e.classe, list(x.dado))) for x in fm.valor(e, lista) or []]
    return r


class Provas:
    """Impressões do disco de agora. Cada arquivo é lido uma vez, e só se alguma evidência depende dele."""

    def __init__(self, p, marca):
        self.p, self._marca = Path(p).resolve(), marca
        self.sha = cache(_do_arquivo)
        self.marca = cache(lambda: self._marca(p))

    @property
    def jogo(self):
        """{caminho interno: arquivo}: o que vai no pacote e, no que ele não toca, o original."""
        if not hasattr(self, '_jogo'):
            self._jogo = {}
            for raiz in ('original', 'trabalho/pacote'):
                for f in (self.p / raiz).rglob('*'):
                    if f.is_file() and not f.name.startswith('.'):
                        self._jogo[f.relative_to(self.p / raiz).as_posix().lower()] = f
        return self._jogo

    @property
    def emissores(self):
        """{'sistema' ou 'sistema:emissor': impressão}, em minúsculas"""
        if not hasattr(self, '_emissores'):
            r = {}
            for nome, f in sorted(self.jogo.items()):
                if nome.endswith('.bin'):
                    for k, v in _sistemas(f, assinaturas.digest(f)):
                        r.setdefault(k, []).append(v)
            self._emissores = {k: _sha(' '.join(sorted(v)).encode()) for k, v in r.items()}
        return self._emissores

    @property
    def patch(self):
        """O patch do catálogo local, ou None. Nunca baixa o banco."""
        if not hasattr(self, '_patch'):
            self._patch = None
            if BANCO.is_file():
                try:
                    db = sqlite3.connect(f'file:{BANCO}?mode=ro', uri=True)
                    try:
                        self._patch = (db.execute("select valor from meta where chave='patch'").fetchone() or [None])[0]
                    finally:
                        db.close()
                except sqlite3.Error:
                    pass
        return self._patch

    def solto(self, alvo):
        """Arquivo do projeto, ou da ferramenta. Fora dos dois não se cita. Não segue o atalho: `original` pode ser um."""
        for raiz in (self.p, RAIZ):
            f = raiz / alvo
            if '..' not in f.parts and f.is_relative_to(raiz) and f.is_file():
                return f
        return None

    def achar(self, tipo, alvo):
        """{nome concreto: impressão} do que o alvo cobre agora."""
        a = alvo.lower()
        if tipo == 'projeto':
            return {'marca': self.marca()}
        if tipo == 'patch':
            return {'catalogo': self.patch} if self.patch else {}
        if tipo == 'emissor':
            return {k: v for k, v in self.emissores.items() if fnmatch.fnmatchcase(k, a)}
        if tipo in SUFIXO:
            fim = SUFIXO[tipo]
            a = a if a.endswith(fim) else a + fim
            return {k: self.sha(f) for k, f in self.jogo.items() if k.endswith(fim) and (fnmatch.fnmatchcase(k, a) or fnmatch.fnmatchcase(k.rsplit('/', 1)[-1], a))}
        f = self.solto(alvo)
        return {alvo: self.sha(f)} if f else {}

    def congelar(self, ev):
        """O `depende` declarado, com a impressão de cada alvo. Sem declarar, vale o projeto inteiro: qualquer mudança vence a evidência."""
        pedido = ev['depende'] or {'projeto': ['*']}
        r = {}
        for tipo, alvos in pedido.items():
            _exige(tipo in (*SUFIXO, 'emissor', 'metodo', 'arquivo', 'projeto'), f'depende: {tipo!r} não existe. Há: {", ".join(SUFIXO)}, emissor, metodo, arquivo, projeto. O patch vai no campo `patch`')
            _exige(isinstance(alvos, list) and alvos and all(isinstance(x, str) and x for x in alvos), f'depende.{tipo}: lista de nomes')
            for alvo in alvos:
                achou = self.achar(tipo, alvo)
                _exige(achou, f'evidência {ev["nome"]!r}: {tipo} {alvo!r} não existe neste projeto. Sem achar o alvo, a prova nunca venceria')
                r.setdefault(tipo, {})[alvo] = achou
        if ev['patch']:
            r['patch'] = {'catalogo': {'catalogo': ev['patch']}}
        return r

    def conferir(self, ev):
        """-> (valida | vencida | inconclusiva | sem_arquivo, [o que mudou])"""
        mudou, sem_como = [], []
        for tipo, alvos in ev['depende'].items():
            for alvo, antes in alvos.items():
                agora = self.achar(tipo, alvo)
                if tipo == 'patch' and not agora:
                    sem_como.append('patch: sem catálogo local para conferir')
                    continue
                for k in sorted({*antes, *agora}):
                    if antes.get(k) != agora.get(k):
                        mudou.append(dict(tipo=tipo, alvo=k, de=antes.get(k), para=agora.get(k)))
        if ev['arquivo']:
            f = self.solto(ev['arquivo'])
            if not f or self.sha(f) != ev['sha']:
                mudou.append(dict(tipo='evidencia', alvo=ev['arquivo'], de=ev['sha'], para=self.sha(f) if f else None))
        if mudou:
            return 'vencida', mudou
        if sem_como:
            return 'inconclusiva', sem_como
        return ('valida', []) if ev['arquivo'] else ('sem_arquivo', ['só o texto de quem registrou'])


# ------------------------------------------------------------------ do que o agente escreve ao registro
def _objeto(x, campos, onde, falta):
    _exige(isinstance(x, dict), f'{onde}: esperava um objeto')
    if estranhas := set(x) - set(campos):
        raise ValueError(f'{onde}: não conheço {", ".join(sorted(estranhas))}. Há: {", ".join(campos)}')
    r = {k: x.get(k) for k in campos}
    raiz = re.sub(r'\[\d+\]', '', onde)
    falta += [f'{onde}.{k}' for k, v in r.items() if v is None and k not in OPCIONAIS and f'{raiz}.{k}' not in OPCIONAIS]
    return r


def _textos(x, onde):
    _exige(isinstance(x, list) and all(isinstance(y, str) and y.strip() for y in x), f'{onde}: lista de textos')
    return x


def _texto(r, campos, onde):
    for k in campos:
        _exige(r[k] is None or isinstance(r[k], str) and r[k].strip(), f'{onde}.{k}: texto')


def _finito(v):
    return type(v) in (int, float) and math.isfinite(v)


def _faixa(alvo):
    """(mínimo, máximo), ou None quando o alvo é texto ou desconhecido"""
    if _finito(alvo):
        return alvo, alvo
    if isinstance(alvo, list) and len(alvo) == 2 and all(map(_finito, alvo)):
        return tuple(alvo)
    return None


def _dono_disse(fala, e):
    """A fala citada existe, literal, num pedido ou veredito guardado."""
    return isinstance(fala, str) and len(fala.strip()) > 3 and any(fala.strip() in x['fala'] for x in [*e['pedidos'], *e.get('vereditos', [])])


def normalizar(dados, pedido, e, provas, conhecidas):
    """Confere o que veio e devolve (registro, campos desconhecidos). `conhecidas`: IDs de restrição ativas."""
    falta = []
    dados = _objeto(dados, ('autor', 'substitui', 'operacao', *CAMPOS, *TEXTOS, *FRASES), 'dados', falta)
    _exige(isinstance(dados['autor'], str) and dados['autor'].strip(), 'dados.autor: quem registra')
    r = dict(esquema=ESQUEMA, tipo='retomada', pedido=pedido['id'], fala=pedido['fala'], rejeicoes=pedido.get('rejeicoes', 0), autor=dados['autor'],
             substitui=sorted(set(_textos(dados['substitui'] or [], 'substitui'))), operacao=dados['operacao'])

    s = _objeto(dados['escopo'] or {}, CAMPOS['escopo'], 'escopo', falta)
    s = {k: _textos(v or [], f'escopo.{k}') for k, v in s.items()}
    pares = [regiao(x) for x in s['regioes']]
    r['escopo'] = dict(acoes=sorted({acao(x) for x in s['acoes']}), clipes=sorted({_plano(x) for x in s['clipes']}), regioes=sorted({n for n, _ in pares}),
                       lados=sorted({LADOS.get(_plano(x), _plano(x)) for x in s['lados']} | {l for _, l in pares if l}), emissores=sorted(set(s['emissores'])))
    _exige(set(r['escopo']['lados']) <= set(LADOS.values()), 'escopo.lados: esquerdo, direito ou centro')

    for nome in LISTAS:
        _exige(isinstance(dados[nome] or [], list), f'{nome}: lista')
        r[nome] = [_objeto(x, CAMPOS[nome], f'{nome}[{i}]', falta) for i, x in enumerate(dados[nome] or [])]
    for i, x in enumerate(r['parametros']):
        onde = f'parametros[{i}]'
        _texto(x, ('nome', 'unidade', 'janela', 'metodo', 'detector', 'origem'), onde)
        _exige(x['nome'], f'{onde}.nome: falta')
        for k in ('valor', 'alvo'):
            _exige(x[k] is None or isinstance(x[k], str) or _faixa(x[k]), f'{onde}.{k}: número, [mínimo, máximo] ou texto')
            _exige(not isinstance(x[k], list) or x[k][0] <= x[k][1], f'{onde}.{k}: o mínimo passa do máximo')
    for i, x in enumerate(r['restricoes']):
        onde = f'restricoes[{i}]'
        _texto(x, ('texto', 'origem', 'fala', 'parametro', 'unidade'), onde)
        _exige(x['texto'] and x['origem'] and x['alcance'] in ('global', 'local'), f'{onde}: precisa de texto, origem e alcance global ou local')
        _exige(all(x[k] is None or _finito(x[k]) for k in ('min', 'max')), f'{onde}: min e max são números')
        _exige(x['parametro'] or x['min'] is x['max'] is None, f'{onde}: min e max pedem `parametro`')
        _exige(x['fala'] is None and _plano(x['origem']) != 'dono' or _dono_disse(x['fala'], e), f'{onde}: a fala do dono não está, literal, em nenhum pedido ou veredito')
        x['escopo'] = r['escopo'] if x['alcance'] == 'local' else None
        x['id'] = 'r' + memoria.hash_de([pedido['id'], x])[:12]
    for i, x in enumerate(r['retira']):
        onde = f'retira[{i}]'
        dela = conhecidas.get(x['id'])
        _exige(dela, f'{onde}: restrição {x["id"]!r} não está ativa ou não se retira por registro')
        _exige(isinstance(x['motivo'], str) and len(x['motivo'].strip()) >= 10, f'{onde}: diga o motivo')
        _exige(not dela['fala'] or _dono_disse(x['fala'], e), f'{onde}: esta restrição é do dono. Cite a fala dele, já registrada, que a retira')

    r['referencia'] = _objeto(dados['referencia'], CAMPOS['referencia'], 'referencia', falta) if dados['referencia'] is not None else None
    if r['referencia']:
        x = r['referencia']
        _texto(x, x, 'referencia')
        f = provas.solto(x['arquivo']) if x['arquivo'] else None
        _exige(f or not x['arquivo'], f'referencia.arquivo não existe: {x["arquivo"]}')
        x['sha'] = provas.sha(f) if f else None
    nomes = set()
    for i, x in enumerate(r['evidencias']):
        onde = f'evidencias[{i}]'
        _texto(x, ('nome', 'arquivo', 'diz', 'metodo', 'patch'), onde)
        _exige(x['nome'] and x['nome'] not in nomes, f'{onde}.nome: falta ou repete')
        nomes.add(x['nome'])
        _exige(x['arquivo'] or x['diz'], f'{onde}: cite o arquivo ou o que se viu')
        _exige(x['confianca'] in (None, 'alta', 'media', 'baixa') or _finito(x['confianca']) and 0 <= x['confianca'] <= 1, f'{onde}.confianca: 0 a 1, ou alta, media, baixa')
        f = provas.solto(x['arquivo']) if x['arquivo'] else None
        _exige(f or not x['arquivo'], f'{onde}.arquivo não existe no projeto nem na ferramenta: {x["arquivo"]}')
        _exige(x['depende'] is None or isinstance(x['depende'], dict), f'{onde}.depende: objeto')
        x['sha'] = provas.sha(f) if f else None
        x['depende'] = provas.congelar(x)

    _texto(dados, TEXTOS, 'dados')
    r.update({k: dados[k] for k in TEXTOS})
    r.update({k: _textos(dados[k] or [], k) for k in FRASES})
    r['rejeicao'] = _objeto(dados['rejeicao'], CAMPOS['rejeicao'], 'rejeicao', falta) if dados['rejeicao'] is not None else None
    _exige(r['rejeicao'] is None or isinstance(r['rejeicao']['motivo'], str) and r['rejeicao']['motivo'].strip(), 'rejeicao.motivo: por que foi rejeitada')
    r['etapa'] = _objeto(dados['etapa'], CAMPOS['etapa'], 'etapa', falta) if dados['etapa'] is not None else None
    if r['etapa']:
        x = r['etapa']
        _exige(isinstance(x['nome'], str) and x['nome'].strip(), 'etapa.nome: falta')
        _exige(not re.search(r'aprov', _plano(x['nome'])), 'etapa: aprovar é só com ./f estado veredito')
        x['provada_por'] = _textos(x['provada_por'] or [], 'etapa.provada_por')
        _exige(set(x['provada_por']) <= nomes, 'etapa.provada_por: cite evidências deste registro pelo nome')
    r['desconhecidos'] = sorted(falta)
    _exige(len(memoria.serializar(r).encode()) <= LIMITE, f'registro grande demais (máximo {LIMITE} bytes): guarde o volume num arquivo e cite-o como evidência, ou dependa de menos alvos')
    return r


# ------------------------------------------------------------------ leitura do conjunto
def abrir(p, e):
    """-> (registros do índice, por ID e em ordem; lacunas). O índice e a revisão mudam juntos, numa troca só: fora dele, nada vale."""
    indice = {x['id']: x for x in e.get('retomada', [])}
    R, lacunas = {}, []
    def lacuna(tipo, i, pedido, texto, **mais):
        lacunas.append(dict(tipo=tipo, registro=i, pedido=pedido, texto=texto, **mais))
    for i, x in indice.items():
        r = memoria.guardado(p, i)
        if r is None:
            lacuna('registro_perdido', i, x['pedido'], 'sumiu ou não confere com o próprio ID. Registre de novo o que ele provava')
        elif r.get('esquema') != ESQUEMA or not {'escopo', 'rejeicao', 'etapa', *LISTAS} <= set(r):
            lacuna('esquema', i, x['pedido'], f'esquema {r.get("esquema")}: esta versão lê {ESQUEMA}')
        else:
            R[i] = dict(r, id=i, quando=x['quando'])
    citados = {i for r in R.values() for i in r['substitui']}
    for i in memoria.guardados(p):
        if i not in indice and i not in citados:
            r = memoria.guardado(p, i) or {}
            lacuna('fora_do_indice', i, r.get('pedido'), 'a gravação parou antes do índice, e isto NÃO vale. Para valer, registre de novo; para descartar, cite o ID em `substitui`',
                   conteudo={k: v for k, v in r.items() if v and k in ('autor', 'escopo', 'operacao', *LISTAS, *TEXTOS, *FRASES, 'rejeicao', 'etapa')})
    return R, lacunas


def vigentes(R):
    """Tira os substituídos. -> (vigentes, {substituído: por quem})"""
    por = {i: r['id'] for r in R.values() for i in r['substitui']}
    return [r for r in R.values() if r['id'] not in por], por


def restricoes(R, e, investigacoes=()):
    """Todas as ativas. As de registro sobrevivem à substituição dele; as de veredito e investigação saem do próprio estado."""
    L = {}
    for r in R.values():                                                       # na ordem: a que foi retirada e registrada de novo volta a valer
        for x in r['retira']:
            L.pop(x['id'], None)
        L.update({x['id']: dict(x, registro=r['id'], pedido=r['pedido']) for x in r['restricoes']})
    base = dict(alcance='local', fala=None, parametro=None, min=None, max=None, unidade=None, registro=None)
    for x in e['pedidos']:
        s = dict(acoes=[], clipes=[_plano(c) for c in x.get('clipes') or []], regioes=[], lados=[], emissores=[])
        if x['situacao'] == 'aprovado':
            L[f'aprovado:{x["id"]}'] = base | dict(id=f'aprovado:{x["id"]}', pedido=x['id'], texto=f'NÃO MEXER, aprovado: "{x["fala"]}"', origem='veredito', escopo=s)
            continue
        for n, v in enumerate(v for v in e.get('vereditos', []) if v['id'] == x['id'] and v['juizo'] == 'rejeitado'):
            i = f'rejeitado:{x["id"]}:{n + 1}'
            L[i] = base | dict(id=i, pedido=x['id'], texto=f'já rejeitado: "{v["fala"]}"', origem='veredito', fala=v['fala'], escopo=s)
        for z in ((dict(investigacoes).get(x['id']) or {}).get('conclusao') or {}).get('protege') or []:
            i = f'protege:{x["id"]}:{z.get("nome")}'
            L[i] = base | dict(id=i, pedido=x['id'], texto=f'proteger {z.get("nome")}' + (f' (ossos {z["ossos"]})' if z.get('ossos') else ''), origem='investigacao', escopo=s)
    return L


class Filtro:
    def __init__(self, pedido=None, acao_=None, regiao_=None):
        self.pedido, self.acao = pedido, acao(acao_) if acao_ else None
        self.regiao, self.lado = regiao(regiao_) if regiao_ else (None, None)
        self.ligadas = [*LIGADAS.get(self.regiao, '').split(), *SOBRE] if self.regiao in LIGADAS else []

    def como_dado(self):
        return dict(pedido=self.pedido, acao=self.acao, regiao=self.regiao, lado=self.lado, ligadas=self.ligadas)

    def toca(self, escopo, pedido=None):
        """None se está fora, ou por que entra. Escopo que ninguém informou entra sempre: não dá para provar que não toca."""
        if self.pedido and pedido and pedido != self.pedido:
            return None
        if escopo is None:
            return 'global'
        porque = []
        if self.acao:
            onde = [*escopo['acoes'], *escopo['clipes']]
            if onde and not any(mesma_acao(self.acao, x) for x in onde):
                return None
            porque += [] if onde else ['ação não informada']
        if self.regiao and self.regiao != 'corpo':
            tem = set(escopo['regioes']) | ({'emissor'} if escopo['emissores'] else set())
            corpo, sobre = tem - set(SOBRE), tem & set(SOBRE)
            if self.lado and escopo['lados'] and not {self.lado, 'centro'} & set(escopo['lados']):
                return None
            if not tem:
                porque.append('região não informada')
            elif self.regiao not in tem and 'corpo' not in tem:
                # Pintura do rosto não entra em "braço"; pintura do ombro, ou sem dizer de onde, entra.
                perto = corpo & set(self.ligadas) or (not corpo and sobre & set(self.ligadas))
                if not perto:
                    return None
                porque.append('ligada: ' + ', '.join(sorted(perto | (sobre & set(self.ligadas)))))
        return '; '.join(porque) or 'direto'


def cruza(a, b):
    """Dois escopos podem falar da mesma coisa? O que falta num deles não separa."""
    if a is None or b is None:
        return True
    A, B = [*a['acoes'], *a['clipes']], [*b['acoes'], *b['clipes']]
    if A and B and not any(mesma_acao(x, y) for x in A for y in B):
        return False
    if a['lados'] and b['lados'] and not set(a['lados']) & set(b['lados']):
        return False
    return not a['regioes'] or not b['regioes'] or 'corpo' in a['regioes'] + b['regioes'] or bool(set(a['regioes']) & set(b['regioes']))


def conflitos(V, L):
    """O que não pode ser verdade ao mesmo tempo. Cada um precisa de decisão antes de editar."""
    r = []
    vale = [(v, x) for v in V if not v['rejeicao'] for x in v['parametros']]
    morto = [(v, x) for v in V if v['rejeicao'] for x in v['parametros']]
    chave = lambda x: _plano(x['nome'])
    def unidade(x, y):
        return x['unidade'] and y['unidade'] and _plano(x['unidade']) != _plano(y['unidade'])
    for n, (v, x) in enumerate(vale):
        for w, y in vale[n + 1:]:
            if v is w or chave(x) != chave(y) or x['janela'] and y['janela'] and _plano(x['janela']) != _plano(y['janela']) or not cruza(v['escopo'], w['escopo']):
                continue
            a, b = _faixa(x['alvo']), _faixa(y['alvo'])
            par = dict(registros=[v['id'], w['id']], pedidos=sorted({v['pedido'], w['pedido']}), restricao=None)
            if x['alvo'] is None or y['alvo'] is None:
                continue
            if unidade(x, y):
                r.append(dict(tipo='unidade', texto=f'{x["nome"]}: {x["unidade"]} num registro e {y["unidade"]} no outro', **par))
            elif max(a[0], b[0]) > min(a[1], b[1]) if a and b else x['alvo'] != y['alvo']:
                r.append(dict(tipo='alvo', texto=f'{x["nome"]}: alvo {x["alvo"]} num registro e {y["alvo"]} no outro', **par))
    for v, x in vale:
        for w, y in morto:
            igual = [k for k in ('alvo', 'valor') if x[k] is not None and x[k] == y[k]]
            if chave(x) == chave(y) and igual and not unidade(x, y) and cruza(v['escopo'], w['escopo']):
                r.append(dict(tipo='ja_rejeitado', texto=f'{x["nome"]}: {igual[0]} {x[igual[0]]} já foi rejeitado: {w["rejeicao"]["motivo"]}', registros=[v['id'], w['id']],
                              pedidos=sorted({v['pedido'], w['pedido']}), restricao=None))
        for z in L.values():
            if not z['parametro'] or _plano(z['parametro']) != chave(x) or not cruza(v['escopo'], z['escopo']):
                continue
            a = _faixa(x['alvo'])
            par = dict(registros=[v['id']], pedidos=sorted({v['pedido'], z['pedido']}), restricao=z['id'])
            if unidade(x, z):
                r.append(dict(tipo='unidade', texto=f'{x["nome"]}: {x["unidade"]} no registro e {z["unidade"]} na restrição', **par))
            elif a and (z['min'] is not None and a[0] < z['min'] or z['max'] is not None and a[1] > z['max']):
                r.append(dict(tipo='restricao', texto=f'{x["nome"]}: alvo {x["alvo"]} fura a restrição "{z["texto"]}"', **par))
    return r


def investigacoes(p, e):
    """O que `./f investigar` já guardou, para a retomada não começar vazia em projeto sem registro."""
    r = {}
    for x in e['pedidos']:
        try:
            r[x['id']] = json.loads((Path(p) / '.investigacao' / f'{x["id"]}.json').read_text(encoding='utf8'))
        except (OSError, ValueError):
            continue
    return r


def conjunto(p, e, provas):
    R, lacunas = abrir(p, e)
    V, por = vigentes(R)
    lacunas = [x for x in lacunas if x['registro'] not in por]
    I = investigacoes(p, e)
    L = restricoes(R, e, I)
    # Pedido aprovado já foi decidido pelo dono: vira "não mexer", e o registro dele deixa de disputar alvo.
    fechados = {x['id'] for x in e['pedidos'] if x['situacao'] == 'aprovado'}
    abertos = [v for v in V if v['pedido'] not in fechados]
    return dict(R=R, V=V, por=por, I=I, L=L, lacunas=lacunas, conflitos=conflitos(abertos, L), abertos=abertos, provas=provas)


def _evidencias(r, provas):
    for x in r['evidencias']:
        estado_, mudou = provas.conferir(x)
        yield {k: x[k] for k in ('nome', 'arquivo', 'diz', 'amostra', 'confianca', 'metodo', 'patch')} | dict(id=f'{r["id"]}:{x["nome"]}', registro=r['id'], pedido=r['pedido'], estado=estado_, mudou=mudou)


def etapa(r, pedido, provas):
    """provada | vencida | declarada (sem evidência que a prove) | rejeitada (o dono recusou depois)"""
    if not r['etapa']:
        return None
    x = dict(nome=r['etapa']['nome'], estado='declarada', porque='nenhuma evidência citada')
    if pedido.get('rejeicoes', 0) > r['rejeicoes']:
        return x | dict(estado='rejeitada', porque='o dono rejeitou depois deste registro')
    provam = [z for z in _evidencias(r, provas) if z['nome'] in r['etapa']['provada_por']]
    if not provam:
        return x
    ruins = [z['nome'] for z in provam if z['estado'] != 'valida']
    return x | (dict(estado='vencida', porque='não vale mais: ' + ', '.join(ruins)) if any(z['estado'] == 'vencida' for z in provam) else
                dict(estado='declarada', porque='sem como conferir: ' + ', '.join(ruins)) if ruins else dict(estado='provada', porque=', '.join(z['nome'] for z in provam)))


def _sem_conferir(r, provas):
    """Evidências que a etapa exige e que não há como conferir agora: sem o catálogo não se sabe se o patch ainda é o delas."""
    return [z for z in _evidencias(r, provas) if r['etapa'] and z['nome'] in r['etapa']['provada_por'] and z['estado'] == 'inconclusiva']


def _barra(z):
    """Por que esta evidência não sustenta nada agora, e como sair disso. None se sustenta."""
    if z['estado'] == 'vencida':
        return f'{z["id"]} venceu: ' + ', '.join(f'{m["tipo"]} {m["alvo"]}' for m in z['mudou']) + f'. Confira de novo e registre no lugar de {z["registro"]}'
    if z['estado'] == 'inconclusiva':
        return f'{z["id"]} não se confere, ' + ', '.join(z['mudou']) + f'. Rode {RESTAURA}, ou meça de novo e registre no lugar de {z["registro"]}'


def _investigacao(v, marca):
    c = (v or {}).get('conclusao') or {}
    return v and dict(causa=c.get('causa'), direcao=c.get('direcao') if c.get('tipo') == 'criacao' else None, criterios=c.get('criterios') or [], concluida=bool(c), da_versao_atual=v.get('marca') == marca)


def _seguinte(p, x, regs, falta_inv, provas):
    """Próximo comando do pedido: o do registro mais novo, enquanto a etapa dele estiver de pé."""
    nome = Path(p).name
    for r, et in reversed(regs):
        if et and et['estado'] in ('vencida', 'rejeitada'):
            return dict(comando=f'./f estado retomar {nome} --pedido {x["id"]}', porque=f'refaça a etapa {et["nome"]!r}: {et["porque"]}', registro=r['id'])
        if et and (L := _sem_conferir(r, provas)):
            return dict(comando=RESTAURA, porque=f'a etapa {et["nome"]!r} exige {L[0]["nome"]}, que não se confere sem o catálogo', registro=r['id'])
        if r['proximo']:
            return dict(comando=r['proximo'], porque='registro mais recente do pedido', registro=r['id'])
    if falta_inv:
        return dict(comando=f'./f investigar {nome} {x["id"]}', porque='pedido sem investigação concluída', registro=None)
    return dict(comando=f'./f validar {nome}', porque='nenhum registro diz o próximo passo', registro=None)


def montar(p, e, marca, pedido=None, acao=None, regiao=None, desde=0, limite=20, historico=False):
    _exige(type(desde) is int and type(limite) is int and desde >= 0 and 1 <= limite <= 200, 'desde a partir de 0 e limite de 1 a 200')
    _exige(not pedido or any(x['id'] == pedido for x in e['pedidos']), f'pedido {pedido!r} não existe. Há: ' + (', '.join(x['id'] for x in e['pedidos']) or 'nenhum'))
    F, provas = Filtro(pedido, acao, regiao), Provas(p, marca)
    C = conjunto(p, e, provas)
    dentro = {r['id']: x for r in C['V'] if (x := F.toca(r['escopo'], r['pedido']))}
    P = {x['id']: x for x in e['pedidos']}
    vistos = [r for r in C['V'] if r['id'] in dentro]
    evid = [z for r in vistos for z in _evidencias(r, provas)]
    evid.sort(key=lambda z: ('vencida', 'inconclusiva', 'sem_arquivo', 'valida').index(z['estado']))
    pedidos = []
    for x in e['pedidos']:
        if pedido and x['id'] != pedido or not pedido and x['situacao'] == 'aprovado':
            continue
        regs = [(r, etapa(r, x, provas)) for r in vistos if r['pedido'] == x['id']]
        inv = _investigacao(C['I'].get(x['id']), provas.marca()) if x['id'] in C['I'] else None
        pedidos.append(dict(id=x['id'], fala=x['fala'], clipes=x.get('clipes') or [], situacao=x['situacao'], rejeicoes=x.get('rejeicoes', 0),
                            vereditos=[{k: v[k] for k in ('juizo', 'fala', 'quando')} for v in e.get('vereditos', []) if v['id'] == x['id']], investigacao=inv,
                            registros=[r['id'] for r, _ in regs], etapas=[dict(et, registro=r['id']) for r, et in regs if et],
                            pendencias=[y for r, _ in regs for y in r['pendencias']], proximo=_seguinte(p, x, regs, not (inv and inv['concluida']), provas) if x['situacao'] == 'aberto' else None))
    lacunas = list(C['lacunas'])
    for r in vistos:
        lacunas += [dict(tipo='desconhecido', registro=r['id'], pedido=r['pedido'], texto=', '.join(r['desconhecidos']))] if r['desconhecidos'] else []
        ref = r['referencia']
        if ref and ref['sha'] and (not (f := provas.solto(ref['arquivo'])) or provas.sha(f) != ref['sha']):
            lacunas.append(dict(tipo='referencia', registro=r['id'], pedido=r['pedido'], texto=f'o arquivo da referência {ref["id"]} mudou'))
        if ref and ref['patch'] and provas.patch and ref['patch'] != provas.patch:
            lacunas.append(dict(tipo='referencia', registro=r['id'], pedido=r['pedido'], texto=f'referência {ref["id"]} é do patch {ref["patch"]} e o catálogo é do {provas.patch}'))
    lacunas += [dict(tipo='sem_registro', registro=None, pedido=x['id'], texto='nenhum registro no filtro') for x in pedidos if not x['registros'] and x['situacao'] == 'aberto']
    # Restrição e conflito aparecem sempre, inclusive de outro pedido: quem filtra pelo braço precisa saber que o rosto não se mexe.
    ativas = [dict(z, aplica=bool(F.toca(z['escopo']))) for z in C['L'].values()]
    ativas.sort(key=lambda z: (not z['aplica'], z['alcance'] != 'global'))
    choques = [dict(c, no_filtro=any(i in dentro for i in c['registros'])) for c in C['conflitos']]
    choques.sort(key=lambda c: not c['no_filtro'])
    parado = [dict(texto=y, registro=r['id'], pedido=r['pedido']) for r in C['abertos'] if not pedido or r['pedido'] == pedido for y in r['bloqueios']]
    if any(c['no_filtro'] for c in choques):
        proximo = dict(comando=None, porque='resolva o conflito antes de editar: ' + choques[0]['texto'], registro=choques[0]['registros'][0])
    elif parado:
        proximo = dict(comando=None, porque='bloqueado: ' + parado[0]['texto'], registro=parado[0]['registro'])
    else:
        proximo = next((x['proximo'] for x in pedidos if x['proximo']), None) or dict(comando=f'./f estado pedido {Path(p).name} ID "fala"', porque='nenhum pedido aberto', registro=None)
    mostra = [r for r in C['R'].values() if r['id'] in C['por'] and F.toca(r['escopo'], r['pedido'])] if historico else []
    return dict(
        esquema=ESQUEMA, projeto=Path(p).name, revisao=e.get('revisao', 0), filtro=F.como_dado(), livre=not parado and not any(c['no_filtro'] for c in choques),
        conflitos=choques, restricoes=ativas, bloqueios=parado, pedidos=pedidos,
        registros=[{k: v for k, v in r.items() if k not in ('evidencias', 'restricoes', 'esquema', 'tipo', 'fala')} |
                   dict(entra=dentro.get(r['id'], 'histórico'), substituido_por=C['por'].get(r['id'])) for r in [*vistos, *mostra]],
        evidencias=dict(total=len(evid), por_estado={k: sum(z['estado'] == k for z in evid) for k in ('valida', 'vencida', 'inconclusiva', 'sem_arquivo')},
                        desde=desde, limite=limite, proxima=desde + limite if desde + limite < len(evid) else None, itens=evid[desde:desde + limite]),
        lacunas=lacunas, fora_do_filtro=[r['id'] for r in C['V'] if r['id'] not in dentro], substituidos=sorted(C['por']), proximo=proximo)


def anexar(p, e, pedido, dados, revisao, marca, quando):
    """Dentro da trava, com `e` recém-lido. Muda `e` e devolve o retorno de `registrar`; quem chama grava o estado se `gravado`."""
    provas = Provas(p, marca)
    C = conjunto(p, e, provas)
    atual, indice = e.get('revisao', 0), {x['id']: x for x in e.get('retomada', [])}
    r = normalizar(dados, pedido, e, provas, {i: z for i, z in C['L'].items() if z['registro']} | _retiradas_iguais(C['R'], dados))
    i = memoria.hash_de(r)[:24]
    while i in indice and i in C['R']:                                         # o mesmo conteúdo já entrou
        if i not in C['por'] or indice[i]['revisao'] - 1 == revisao:           # ainda vale, ou é a mesma chamada repetida
            return _retorno(i, False, atual, r, C, [])
        r['vez'] = r.get('vez', 1) + 1                                         # voltar ao que foi substituído é decisão nova
        i = memoria.hash_de(r)[:24]
    _exige(type(revisao) is int, f'diga a revisão em que você se baseou. Atual: {atual}')
    if revisao != atual:
        raise Conflito(f'você se baseou na revisão {revisao} e o projeto está na {atual}. Rode retomar, confira o que mudou e registre de novo', atual)
    orfaos = {x['registro']: x['pedido'] for x in C['lacunas'] if x['tipo'] == 'fora_do_indice'}
    for x in r['substitui']:
        dono = C['R'][x]['pedido'] if x in C['R'] else orfaos.get(x, indice.get(x, {}).get('pedido'))
        _exige(x in C['R'] or x in orfaos or x in indice, f'substitui: registro {x} não existe')
        _exige(dono in (None, pedido['id']), f'substitui: {x} é do pedido {dono}')
        _exige(x not in C['por'], f'substitui: {x} já foi substituído por {C["por"].get(x)}')
    if i in orfaos:                                                            # a gravação interrompida só vale se os arquivos, lidos de verdade, ainda são os dela
        with assinaturas.conferencia():
            lido = normalizar(dados, pedido, e, Provas(p, marca), {i: z for i, z in C['L'].items() if z['registro']} | _retiradas_iguais(C['R'], dados))
        r = lido | ({'vez': r['vez']} if 'vez' in r else {})
        i = memoria.hash_de(r)[:24]
    memoria.guardar(p, r)
    e['revisao'] = atual + 1
    e['retomada'] = [x for x in e.get('retomada', []) if x['id'] != i] + [dict(id=i, pedido=pedido['id'], revisao=atual + 1, quando=quando)]
    return _retorno(i, True, atual + 1, r, conjunto(p, e, provas), [i] if i in orfaos else [])


def _retiradas_iguais(R, dados):
    """Repetir o mesmo registro cita uma restrição que ele próprio já retirou: ainda é a mesma gravação."""
    L = dados.get('retira') if isinstance(dados, dict) else None
    pedidas = {x.get('id') for x in L or [] if isinstance(x, dict)} if isinstance(L or [], list) else set()
    ja = {x['id'] for r in R.values() for x in r['retira']}
    return {z['id']: z for r in R.values() for z in r['restricoes'] if z['id'] in pedidas & ja}


def _retorno(i, gravado, revisao, r, C, recuperados):
    return dict(id=i, gravado=gravado, repetido=not gravado, revisao=revisao, substitui=r['substitui'], substituido_por=C['por'].get(i), desconhecidos=r['desconhecidos'],
                restricoes=[x['id'] for x in r['restricoes']], conflitos=[c for c in C['conflitos'] if i in c['registros']], recuperados=recuperados)


def pendencias(p, e, marca):
    """Para o portão: o que os registros de pedidos abertos impedem de mostrar."""
    if not e.get('retomada') and not memoria.guardados(p):
        return []
    C = conjunto(p, e, Provas(p, marca))
    P = {x['id']: x for x in e['pedidos']}
    abertos = {i for i, x in P.items() if x['situacao'] == 'aberto'}
    r = [f'conflito entre registros, {c["texto"]}' for c in C['conflitos']]
    r += [f'{z["pedido"]}: registro {z["registro"]} {z["texto"]}' for z in C['lacunas'] if z['tipo'] != 'fora_do_indice' and (z['pedido'] in abertos or z['pedido'] not in P)]
    for x in C['abertos']:
        r += [f'{x["pedido"]}: bloqueado, {y}' for y in x['bloqueios']]
        et = etapa(x, P.get(x['pedido'], {}), C['provas'])
        if et and et['estado'] in ('vencida', 'rejeitada'):
            r.append(f'{x["pedido"]}: etapa {et["nome"]!r} {et["estado"]}, {et["porque"]}')
        elif et:
            r += [f'{x["pedido"]}: etapa {et["nome"]!r}, {_barra(z)}' for z in _sem_conferir(x, C['provas'])]
    return r


def antes(p, e, marca, operacao, pedido=None, acao=None, regiao=None, usa=(), revisao=None):
    _exige(isinstance(operacao, str) and operacao.strip(), 'diga a operação')
    t = montar(p, e, marca, pedido, acao, regiao, limite=200)
    usa, impede = sorted(set(usa)), []
    if revisao is not None and revisao != t['revisao']:
        impede.append(f'revisão {revisao} vencida: o projeto está na {t["revisao"]}')
    impede += [f'conflito: {c["texto"]}' for c in t['conflitos'] if c['no_filtro']] + [f'bloqueado: {b["texto"]}' for b in t['bloqueios']]
    R, _ = abrir(p, e)
    por, provas = vigentes(R)[1], Provas(p, marca)
    ativas = {z['id'] for z in t['restricoes']}
    for u in usa:
        if u in ativas:
            continue
        m = re.fullmatch(r'([a-f0-9]{24})(?:\.(0|[1-9][0-9]*)|:(.+))?', u)       # registro, registro.posição do parâmetro ou registro:evidência
        dono, posicao, nome = m.groups() if m else (None, None, None)
        if dono in por:
            impede.append(f'{u} foi substituído por {por[dono]}')
            continue
        r = R.get(dono)
        E = [z for z in _evidencias(r, provas) if nome in (None, z['nome'])] if r else []
        if not r or nome and not E or posicao and int(posicao) >= len(r['parametros']):
            impede.append(f'{u} não é registro, parâmetro, evidência nem restrição ativa')
            continue
        impede += filter(None, map(_barra, E))                                 # quem se apoia no registro se apoia em cada evidência dele
    validas = [z['id'] for r in R.values() if r['id'] not in por for z in _evidencias(r, provas) if z['estado'] == 'valida']
    return dict(operacao=operacao, revisao=t['revisao'], usa=usa, filtro=t['filtro'], segue=not impede, impede=impede,
                restricoes=[z for z in t['restricoes'] if z['aplica']], vencidas=[z['id'] for z in t['evidencias']['itens'] if z['estado'] == 'vencida'], validas=validas)


def venceram(p, e, marca, contexto):
    """Evidências que valiam antes da operação e agora não valem."""
    R, _ = abrir(p, e)
    provas = Provas(p, marca)
    eram = set(contexto.get('validas', []))
    return [z['id'] for r in R.values() if any(i.startswith(r['id'] + ':') for i in eram) for z in _evidencias(r, provas) if z['id'] in eram and z['estado'] != 'valida']


# ------------------------------------------------------------------ para quem lê
def _num(x):
    return 'desconhecido' if x is None else f'{x[0]:g} a {x[1]:g}' if isinstance(x, list) else f'{x:g}' if _finito(x) else str(x)


def escrever(t):
    f = t['filtro']
    s = [f'# {t["projeto"]}, revisão {t["revisao"]}']
    s += ['filtro: ' + ', '.join(f'{k} {f[k]}' for k in ('pedido', 'acao', 'regiao', 'lado') if f[k]) + (f'; junto: {", ".join(f["ligadas"])}' if f['ligadas'] else '')] if any(f[k] for k in ('pedido', 'acao', 'regiao')) else []
    def bloco(titulo, L):
        if L:
            s.extend(['', titulo, *('- ' + x for x in L)])
    bloco('CONFLITOS, resolva antes de editar', [c['texto'] + f' [{", ".join(c["registros"])}]' + ('' if c['no_filtro'] else ' (fora do filtro)') for c in t['conflitos']])
    bloco('BLOQUEIOS', [f'{b["pedido"]}: {b["texto"]}' for b in t['bloqueios']])
    bloco('RESTRIÇÕES ATIVAS', [f'{z["alcance"]}{"" if z["aplica"] else ", fora do filtro"}: {z["texto"]} ({z["origem"]}, {z["id"]})' for z in t['restricoes']])
    R = {r['id']: r for r in t['registros']}
    for x in t['pedidos']:
        s += ['', f'## {x["id"]}, {x["situacao"]}' + (f', rejeitado {x["rejeicoes"]}x' if x['rejeicoes'] else ''), f'"{x["fala"]}"']
        if x['investigacao']:
            i = x['investigacao']
            s.append(f'direção da criação: {i["direcao"]}' if i['direcao'] else 'causa investigada: ' + (i['causa'] or 'desconhecida, investigação sem conclusão'))
        for i in x['registros']:
            r = R[i]
            s.append(f'- {i}, de {r["autor"]}, {(r["quando"] or "hora desconhecida")[:16]} ({r["entra"]})')
            s += [f'    {k}: {r[k] or "desconhecida"}' for k in ('hipotese', 'intervencao')]
            s += [f'    rejeitada: {r["rejeicao"]["motivo"]}'] if r['rejeicao'] else []
            s += [f'    {y["nome"]}: {_num(y["valor"])}, alvo {_num(y["alvo"])}, em {_num(y["unidade"])}, janela {_num(y["janela"])}, método {_num(y["metodo"])}' for y in r['parametros']]
        s += [f'etapa {et["nome"]}: {et["estado"]}, {et["porque"]}' for et in x['etapas']]
        s += [f'pendente: {y}' for y in x['pendencias']]
    E = t['evidencias']
    bloco(f'EVIDÊNCIAS, {E["desde"] + 1} a {E["desde"] + len(E["itens"])} de {E["total"]}: ' + ', '.join(f'{n} {k}' for k, n in E['por_estado'].items() if n) if E['itens'] else '',
          [f'{z["estado"]} {z["id"]}: {z["diz"] or z["arquivo"]}' + (' | mudou: ' + ', '.join(m if isinstance(m, str) else f'{m["tipo"]} {m["alvo"]}' for m in z['mudou']) if z['mudou'] else '') for z in E['itens']])
    s += [f'mais: --desde {E["proxima"]}'] if E['proxima'] is not None else []
    bloco('LACUNAS', [f'{z["tipo"]} {z["registro"] or z["pedido"] or ""}: {z["texto"]}' for z in t['lacunas']])
    s += ['', f'fora do filtro: {len(t["fora_do_filtro"])} registros'] if t['fora_do_filtro'] else []
    s += ['', 'próximo: ' + (f'{t["proximo"]["comando"]}  ({t["proximo"]["porque"]})' if t['proximo']['comando'] else t['proximo']['porque'])]
    return '\n'.join(s)
