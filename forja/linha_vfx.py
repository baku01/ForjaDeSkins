"""Efeitos na linha do tempo do clipe: o que dispara, quando, em que osso, com que filhos, materiais e texturas, no mesmo relógio da deformação.

Vale para um slot da Riot (pelo índice de `acervo_vfx`, sem abrir o WAD) e para os BIN de um projeto ou pacote.
  consultar(db, slot, ..)     um slot: a linha de cada variante do clipe ou da ação
  usos(db, ..)                em que slots, ações, ossos e instantes um sistema, um conteúdo ou uma textura aparece
  referencias(db, ..)         usos compatíveis com um alvo, sem repetir conteúdo, com o critério que cada um cumpre
  linha(ef, clipe, relogio)   a conta, sobre o que `do_slot` ou `dos_arquivos` abriu
  diferenca(a, b)             dois resultados de `linha`. Quem chama consulta o catálogo antes
  preparar(db), indexar(db, slot), limpar(db)   as tabelas `idx.lvfx_*`, feitas só do índice de `acervo_vfx`

VÍNCULO, sempre em relação ao clipe perguntado:
  confirmado        o grafo escreve o disparo neste clipe ou num pai dele, ou o efeito é ocioso da skin e o clipe não mexe nos ociosos
  provavel          o feitiço cita o clipe, o nome do efeito diz a tecla, ou depende de condição do jogo
  sem_uso_provado   tem chave ou está nos BIN, e nenhum arquivo lido o dispara; ou o feitiço cita o clipe e o nome dele diz outra tecla. Não quer dizer sem uso: o código do jogo também dispara
Feitiço não confirma clipe: entre os feitiços cujo nome diz a tecla, 28% citam o clipe de outra (333 de 1.205, neste patch).

PROVA de cada número: `declarado` está no arquivo; `reconstruido` é conta sobre ele; `render` é medida da prévia aproximada, quando a base a tem; `cliente` nunca foi observado aqui.
O que falta sai em `desconhecidos`, com o motivo. Coincidir no tempo com uma deformação não prova a causa.
"""
import hashlib
import json
import math
import re
from collections import Counter, OrderedDict, defaultdict
from contextlib import closing
from functools import lru_cache
from types import SimpleNamespace

from . import acervo_vfx as av, catalogo, formatos as fm
from .base.efeitos_censo import limpo, papel_do_nome, slot as habilidade
from .catalogo_termos import normal

VERSAO = 'linha_vfx/1'
CLASSES = 'confirmado', 'provavel', 'sem_uso_provado'
TECLAS = dict(Q='spell1', W='spell2', E='spell3', R='spell4')
PERTO = 150.                                                            # ms: até onde um disparo é vizinho de uma deformação. Corte de leitura, não padrão medido
FUNDO = 4                                                               # gerações de filhos seguidas
CAMADAS = dict(declarado='escrito no BIN', reconstruido='calculado do que está escrito: quadro em ms e fase, vida pelos extremos do sorteio, lado pelo esqueleto',
               render='prévia aproximada, sem bloom, luz nem material dinâmico; só onde a base a mediu', cliente='não observado: nada aqui foi visto no jogo')
LIMITES = ['o ritmo é o do grafo; velocidade de ataque e de conjuração mudam o tempo no jogo', 'sem uso provado não é sem uso: o código do jogo dispara efeitos que nenhum arquivo lido cita',
           'coincidência no tempo não é causa', 'papel e tecla vêm do nome (inferidos)']
TABELAS = dict(
    lvfx_usos='(id INTEGER PRIMARY KEY, chave BLOB UNIQUE, item INTEGER, nome TEXT, classe TEXT, origem TEXT, papel TEXT, tecla TEXT, clipe TEXT, categoria TEXT, quadro REAL, fps REAL, quadros INTEGER, fase REAL, osso TEXT, lado TEXT, trecho TEXT, pai TEXT)',
    lvfx_tem='(slot INTEGER, uso INTEGER, PRIMARY KEY(slot, uso)) WITHOUT ROWID',
    lvfx_slots='(id INTEGER PRIMARY KEY, ch TEXT, skin INTEGER, versao TEXT, assinatura TEXT, estado TEXT, contagens TEXT, UNIQUE(ch, skin))')
INDICES = dict(lvfx_por_acao='lvfx_usos(categoria, papel)', lvfx_por_item='lvfx_usos(item)', lvfx_por_nome='lvfx_usos(nome)', lvfx_por_uso='lvfx_tem(uso)')
COLUNAS = 'item nome classe origem papel tecla clipe categoria quadro fps quadros fase osso lado trecho pai'.split()


# ------------------------------------------------------------------ miudezas
def _r(x, casas=3):
    return None if x is None or not math.isfinite(x) else round(float(x), casas)


def _limpa(d):
    return {k: v for k, v in d.items() if v is not None and v != [] and v != {}}


def _corta(L, limite):
    return dict(total=len(L), itens=L if limite is None else L[:limite])


def tecla_de(nome):
    """'Q' de Spell1_ToRun, 'ataque' de Attack2, None do resto. Convenção de nome da Riot, não prova."""
    n = (nome or '').lower()
    return next((t for t, s in TECLAS.items() if re.match(s + r'(?!\d)', n)), 'ataque' if re.match(r'attack|crit', n) else None)


def tecla_do_feitico(nome):
    """'W' de ZedWMissile, 'ataque' de AhriBasicAttack2, None quando o nome não diz."""
    m = re.search(r'[a-z](Q|W|E|R)(?=[0-9A-Z]|$)', nome or '')
    return 'ataque' if re.search(r'(Basic|Crit|Extra)Attack', nome or '') else m[1] if m else None


class Relogio:
    """Quadro, ms, fase e ms da âncora são o mesmo instante. fps: o ritmo do grafo. n: quadros do clipe, None se não se sabe (a fase também não). ancora: dict(quadro, origem)."""

    def __init__(self, fps, n=None, fps_de='grafo', ancora=None):
        self.fps, self.n, self.fps_de, self.ancora = float(fps), n, fps_de, ancora

    def ponto(self, q):
        if q is None or not math.isfinite(q):
            return None
        r = dict(quadro=_r(q), ms=_r(q / self.fps * 1000, 1), fase=_r(q / (self.n - 1), 4) if self.n and self.n > 1 else None)
        if self.ancora:
            r['ms_da_ancora'] = _r((q - self.ancora['quadro']) / self.fps * 1000, 1)
        if self.n and q > self.n - 1:
            r['depois_do_clipe'] = True
        return r

    def dizer(self):
        return dict(fps=_r(self.fps), fps_de=self.fps_de, quadros=self.n, duracao_ms=_r((self.n - 1) / self.fps * 1000, 1) if self.n else None,
                    ancora=self.ancora and dict(self.ponto(self.ancora['quadro']), origem=self.ancora['origem']), fase='fração do clipe: 0 no primeiro quadro, 1 no último')


# ------------------------------------------------------------------ abrir: slot do índice ou BIN de projeto
def do_slot(db, slot):
    """Slot já indexado por `acervo_vfx` -> efeitos abertos, ou o dict de falha dele."""
    ch, skin = slot['ch'], int(slot['skin'])
    linha_ = db.execute('select * from idx.acvfx_slot where ch=? and skin=?', (ch, skin)).fetchone()
    if linha_ is None or linha_['versao'] != av.VERSAO:
        return av._falhou(f'{ch}/{skin}', 'nao_indexado' if linha_ is None else 'desatualizado', 'indexe o domínio vfx antes: ausência no índice não é ausência de efeito')

    def fichas(hs):
        F = av._ler_sistemas(db, linha_, hs)
        return {h: (db.execute('select conteudo from idx.acvfx_item where id=?', (i,)).fetchone()[0].hex(), d) for h, (i, _, _, d) in F.items()}
    return SimpleNamespace(ref=f'{ch}/{skin}', m=av._abrir_slot(db, linha_), fichas=fichas, linha=linha_, explicitos=None, lacunas=list(json.loads(linha_['resumo'])['lacunas']), fontes=None,
                           medidas=lambda hs: av._medidas_da_base(db, ch, skin, set(hs)))


_LIDOS = av._Cache(48)


def _ler_bin(b):
    """BIN em bytes -> ({hash: (tipo, nome, leve)}, {hash do sistema: (conteúdo, ficha)}, booleanos escritos nos eventos). O mesmo caminho do índice, sem gravar."""
    digest = av._digere(b)
    if (r := _LIDOS.pega(digest)) is not None:
        return r
    versao, _, E = av._cortar(b)
    leves, fichas, marcas = {}, {}, {}
    for (c, h, corpo), x in zip(E, av._entradas(versao, E)):
        tipo, le = av.LE.get(c, ('outro', av._outro))
        nome, d = le(x)
        if d is None:
            continue
        d = av._abre(av._embala(d))                                     # ida e volta: exatamente o que o índice guardaria
        if tipo == 'sistema':
            fichas[h] = av._digere(c.to_bytes(4, 'little'), corpo).hex(), d
            leves[h] = tipo, nome, av._leve(nome or f'{h:08x}', d)
        elif tipo == 'grafo':
            leves[h] = tipo, nome, {int(k): v for k, v in d.items()}
            for hc, clipe in fm.valor(x, 'mClipDataMap') or []:
                for _, e in fm.valor(clipe, 'mEventDataMap') or []:
                    if e.classe == fm.H('ParticleEventData'):
                        marcas[hc, float(fm.valor(e, 'mStartFrame') or 0), fm.valor(e, 'mEffectKey')] = {n: v for n in ('mIsKillEvent', 'mIsLoop', 'mIsDetachable') if (v := fm.valor(e, n)) is not None}
        else:
            leves[h] = tipo, nome, d
    return _LIDOS.guarda(digest, (leves, fichas, marcas))


@lru_cache(16)
def _emprestar(ref, caminhos):
    """BIN que o projeto não extraiu (feitiços, efeitos de outras skins), como o índice os leu no cliente. -> ({caminho: (leves, fichas)}, conteúdo do BIN da skin no índice, versão do patch)"""
    if not any((catalogo.RAIZ / '.cache/referencias/catalogo').glob('*.sqlite')):
        return {}, None, None
    ch, _, skin = ref.partition('/')
    with closing(catalogo._abrir()) as db:
        patch = catalogo._indice(db)
        if not db.execute("select 1 from idx.sqlite_master where name='acvfx_slot_bin'").fetchone():
            return {}, None, patch
        onde = {k: (b, c) for k, b, c in db.execute('''select s.caminho, s.bin, b.conteudo from idx.acvfx_slot o join idx.acvfx_slot_bin s on s.slot=o.id join idx.acvfx_bin b on b.id=s.bin
                                                       where o.ch=? and o.skin=? and o.versao=?''', (ch, int(skin), av.VERSAO))}
        r = {}
        for c in caminhos:
            if (y := onde.get(av._sinal(fm.hash_caminho(c)))) is None:
                continue
            leves, fichas = {}, {}
            for h, tipo, nome, conteudo, dados in db.execute('select b.h, i.tipo, i.nome, i.conteudo, i.dados from idx.acvfx_bin_item b join idx.acvfx_item i on i.id=b.item where b.bin=?', (y[0],)):
                d = av._abre(dados)
                if tipo == 'sistema':
                    fichas[h] = conteudo.hex(), d
                leves[h] = tipo, nome, av._leve(nome or f'{h:08x}', d) if tipo == 'sistema' else {int(k): v for k, v in d.items()} if tipo == 'grafo' else d
            r[c] = leves, fichas
        raiz = onde.get(av._sinal(fm.hash_caminho(f'data/characters/{ch}/skins/skin{int(skin)}.bin')))
        return r, raiz and raiz[1], patch


def dos_arquivos(le, bin_, skl=None, original=None):
    """Projeto ou pacote. le(caminho interno) -> bytes, ou None se não está nele. original: os bytes do BIN da skin na instalação, para saber se o índice é do mesmo patch.

    BIN ligado que falta no projeto vem do índice da Riot, e cada sistema diz em `fontes` de onde saiu."""
    bin_ = bin_.lower()
    raiz = le(bin_)
    if raiz is None:
        raise ValueError(f'o BIN da skin não está no projeto: {bin_}')
    achado = re.search(r'characters/([^/]+)/skins/skin(\d+)\.bin$', bin_)
    ref = f'{achado[1]}/{int(achado[2])}' if achado else None
    ligados = [bin_, *dict.fromkeys(x.lower() for x in av._cortar(raiz)[1])]
    lidos = {c: b for c in ligados if (b := raiz if c == bin_ else le(c)) is not None}
    faltam = tuple(c for c in ligados if c not in lidos)
    try:
        de_fora, conteudo, patch = _emprestar(ref, faltam) if faltam and ref else ({}, None, None)
    except (ValueError, OSError, catalogo.sqlite3.Error):
        de_fora, conteudo, patch = {}, None, None
    bins, F, fontes, explicitos, lacunas = [], {}, {}, {}, []
    for c in ligados:                                                   # na ordem do jogo: a primeira entrada vence
        if c in lidos:
            leves, fichas, marcas = _ler_bin(lidos[c])
            explicitos.update(marcas)
        elif c in de_fora:
            leves, fichas = de_fora[c]
        else:
            continue
        bins.append(leves)
        for h, x in fichas.items():
            if h not in F:
                F[h], fontes[h] = x, 'projeto' if c in lidos else 'índice da Riot'
    if sem := [c for c in faltam if c not in de_fora]:
        lacunas.append(f'{len(sem)} BIN ligados não estão no projeto nem no índice: os efeitos deles não aparecem aqui')
    if de_fora:
        mesmo = None if original is None or conteudo is None else av._digere(original) == conteudo
        lacunas.append(f'{len(de_fora)} BIN ligados fora do projeto foram lidos do índice da Riot (patch {patch})' + ('' if mesmo else ', que não é o do original do projeto' if mesmo is False else ', sem prova de que é o mesmo patch'))
    esq = None
    if skl is not None:
        sk = fm.ler_skl(skl).ossos
        E = SimpleNamespace(nomes=[o.nome for o in sk], pai=[int(o.pai) for o in sk])
        esq = dict(ossos=E.nomes, pais=E.pai, juntas={j: i for j, i in av.anatomia.corpo_amplo(E).items() if j[:-2] in ('mao', 'cotovelo', 'ombro')})
    return SimpleNamespace(ref=ref, m=av._montar(bins, None, esq), fichas=lambda hs: {h: F[h] for h in hs if h in F}, linha=None, explicitos=explicitos, lacunas=lacunas, fontes=fontes, medidas=lambda hs: {})


# ------------------------------------------------------------------ um clipe
def _classe(v, situacao, acao, nome):
    """-> (classe, por, motivo). acao: a tecla do clipe. nome: o do efeito"""
    o = v['origem']
    if o == 'clipe':
        return 'confirmado', 'evento do clipe' if v['escopo'] == 'proprio' else 'evento do clipe que o chama', None
    if o == 'ocioso':
        return ('confirmado', 'efeito ocioso da skin', None) if situacao != 'condicional' else ('provavel', 'efeito ocioso da skin', 'o clipe mostra ou esconde os ociosos')
    if o == 'condicao':
        return 'provavel', 'efeito persistente com condição', 'só existe quando a condição da skin vale'
    dele = habilidade(nome) or tecla_do_feitico(v.get('feitico'))
    if acao and dele and dele != acao:
        return 'sem_uso_provado', 'feitiço que cita o clipe', f'contradição: o clipe é de {acao} e o nome diz {dele}. O feitiço costuma trazer clipe e quadro que não são os dele'
    return 'provavel', 'feitiço que cita o clipe', 'o feitiço é declaração de regra de jogo: o clipe e o quadro dele muitas vezes não são os que tocam'


def _nascer(e):
    """(primeira, última) partícula, em segundos do disparo"""
    return e.get('espera_s', 0.), av._nasce_ate(e)


def _filhos_de(m, h, ficha):
    """[(filho, cedo, tarde, ao morrer)] em segundos do disparo do pai: o filho nasce com a partícula do emissor ou quando ela morre."""
    r = {}
    for e in ficha.get('emissores', []):
        if e.get('desligado') or not e.get('filhos'):
            continue
        a, b = _nascer(e)
        if morre := bool(e.get('filho_ao_morrer')):
            v, s = e.get('vida_s', 1.), e.get('vida_sorteio') or [1., 1.]
            a, b = (a + v * min(s), b + v * max(s)) if v >= 0 else (math.inf, math.inf)
        for k in e['filhos']:
            for f in m.R.get(k) or [k]:
                if f in m.S:
                    x = r.get(f)
                    r[f] = (a, b, morre) if x is None else (min(a, x[0]), max(b, x[1]), x[2] and morre)
    return [(f, *x) for f, x in r.items()]


def _materiais(m, d, sub):
    """Materiais que o efeito usa: o do emissor e o que ele troca no corpo enquanto vive."""
    r = OrderedDict()
    def entra(h, papel, submalha=None):
        if h is None:
            return
        x = m.materiais.get(h)
        r.setdefault((h, papel, submalha), _limpa(dict(nome=x and x[1] or av._nome(h), papel=papel, submalha=submalha, texturas={k: av._recurso(v) for k, v in x[2].get('texturas', {}).items()} if x else None,
                                                       muda_no_jogo=bool(x[2].get('dinamico')) or None if x else None, desconhecido=None if x else 'o material não está nos BIN lidos')))
    for e in d.get('emissores', []):
        entra(e.get('material'), 'do emissor')
    for t in d.get('troca_no_corpo', []) + [t for e in d.get('emissores', []) for t in e.get('troca_no_corpo', [])]:
        entra(t.get('material'), 'troca no corpo', sub(t['submalha']) if t.get('submalha') else None)
    return list(r.values())


def _recursos(d):
    r = defaultdict(set)
    for e in d.get('emissores', []):
        for papel, x in e.get('recursos', {}).items():
            r[papel].add(av._recurso(x))
    for t in d.get('troca_no_corpo', []) + [t for e in d.get('emissores', []) for t in e.get('troca_no_corpo', [])]:
        if t.get('textura'):
            r['troca no corpo'].add(av._recurso(t['textura']))
    return {k: sorted(v) for k, v in sorted(r.items())}


def _colecao(d, sub):
    """Submalhas do corpo que o efeito cobre ou repinta."""
    E = d.get('emissores', [])
    return sorted({sub(x) for e in E for x in e.get('submalhas', [])} | {sub(t['submalha']) for t in d.get('troca_no_corpo', []) + [t for e in E for t in e.get('troca_no_corpo', [])] if t.get('submalha')})


def linha(ef, hc, relogio, *, acao=None, osso=None, lado=None, componente=None, trechos=None, ocorrencias=None, arquivos=None, detalhe=False):
    """A linha do tempo de um clipe atômico, sem corte; `resumir` a encurta.

    hc: hash do clipe no grafo. acao: a tecla ou 'ataque', quando o nome do clipe não a diz. trechos: [[primeiro, último quadro]]. ocorrencias: as da deformação, com inicio, pico e fim no mesmo relógio.
    arquivos(caminho) -> dict com o que se sabe do arquivo de textura ou malha, no projeto. detalhe: junta emissor por emissor.
    -> dict(relogio, usos, eventos, nao_resolvidos, sem_uso_provado, cruzamentos, ...)
    """
    m, G, n = ef.m, ef.m.G or {}, relogio.n
    if hc not in G:
        return dict(estado='sem_clipe_no_grafo', motivo='o arquivo toca sem clipe no grafo lido: nenhum disparo está escrito para ele', relogio=relogio.dizer(), usos=dict(total=0, itens=[]))
    J = [tuple(map(float, t)) for t in trechos] if trechos else [(0., math.inf)]
    familia = av._familia(G, hc)
    R = av._Relogio(m, familia, {hc: dict(fps=relogio.fps, J=J, n=n)})
    nome_do_osso, sub, alvo = lambda h: av._nome_do_osso(m.bracos, h), av._nome_de_submalha(m), av._h(osso)
    colas = av._encaixes(m, familia)
    acao = acao or tecla_de(av._nome(hc)) or next((t for k, q in familia.items() if q == 'herdado' and (t := tecla_de(av._nome(k)))), None)
    chamadas, quebrados, neste = OrderedDict(), [], set()
    for v in m.L:
        if v['origem'] in ('filho', 'outro'):
            continue
        v = dict(v, escopo=familia.get(v['clipe']) if v.get('clipe') else dict(ocioso='sempre', condicao='condicional').get(v['origem']))
        if v['escopo'] is None:
            continue
        if v['sistema'] is None:
            quebrados.append(_limpa(dict(origem=v['origem'], chave=av._nome(v['chave']), estado=v['estado'], clipe=v.get('clipe') and av._nome(v['clipe']), feitico=v.get('feitico'), instante=relogio.ponto(v.get('quadro')),
                                         osso=v.get('osso') and nome_do_osso(v['osso']))))
            continue
        neste.add(v['sistema'])
        vistas = R.ver(v)
        if not vistas:
            continue                                                    # fora do trecho pedido
        _, (situacao, motivo, tempos), _ = min(vistas, key=lambda y: av.SITUACOES.index(y[1][0]))
        if osso and alvo not in (v.get('osso'), v.get('alvo')) and not av._passa_por(m.bracos, v, alvo, vistas):
            continue
        braco = av._no_braco(m, v, [(k, a, x[1], [(b, c)], q) for k, x, q in vistas for a, b, c in x[2]])
        if lado and not any(b['lado'] == lado for b in braco):
            continue
        k = v['sistema'], v['origem'], v.get('quadro'), v.get('ate'), v.get('osso'), v.get('alvo'), v.get('condicao')
        x = chamadas.setdefault(k, SimpleNamespace(v=v, situacao=situacao, motivo=motivo, braco=braco, em=[], pai=None, q=(v.get('quadro'),) * 2 if v['origem'] not in ('ocioso', 'condicao') else (None, None)))
        x.em.append(v.get('feitico') or (av._nome(v['clipe']) if v.get('clipe') else None))
    L = list(chamadas.values())
    for x in L:
        x.classe, x.por, x.duvida = _classe(x.v, x.situacao, acao, m.S[x.v['sistema']].nome)

    # o que só o nome liga a esta ação: o jogo dispara por código, sem dizer quando nem onde
    com_dono = {v['sistema'] for v in m.L if v['origem'] in ('clipe', 'ocioso', 'condicao') and v['sistema']}
    saida, so_nome = bool(re.search(r'(?i)_to_?(idle|run|walk|attack|spell)', av._nome(hc))), 0
    if acao:
        dos_feiticos = {v['sistema']: v for v in m.L if v.get('feitico') and v['sistema']}
        for h in sorted(m.com_chave - com_dono - neste, key=lambda h: m.S[h].nome):
            if habilidade(m.S[h].nome) == acao and (saida or osso or lado or trechos):
                so_nome += 1                                            # não dá para dizer que cai no trecho, no osso ou depois do golpe
            elif habilidade(m.S[h].nome) == acao:
                v = dos_feiticos.get(h)
                L.append(SimpleNamespace(v=dict(v, sistema=h) if v else dict(origem='codigo', sistema=h, chave=None, estado='ok'), situacao='incerto', motivo='nada diz quando nem onde', braco=[], em=[v['feitico']] if v else [], pai=None, q=(None, None),
                                         classe='provavel', por='nome do efeito' + (' e feitiço sem este clipe' if v else ''), duvida=f'o nome diz {acao}; o disparo é do código do jogo'))

    fichas, fila = ef.fichas({x.v['sistema'] for x in L}), [(x, 1, {x.v['sistema']}) for x in L]
    while fila:                                                         # os filhos nascem onde o pai estiver, quando a partícula dele nasce ou morre
        x, fundo, vistos = fila.pop(0)
        for f, a, b, morre in _filhos_de(m, x.v['sistema'], fichas.get(x.v['sistema'], (None, {}))[1]):
            if f in vistos or fundo > FUNDO:
                continue
            q = tuple(None if z is None or not math.isfinite(d) else z + d * relogio.fps for z, d in zip(x.q, (a, b)))
            y = SimpleNamespace(v=dict(origem='filho', sistema=f, chave=None, osso=x.v.get('osso'), alvo=x.v.get('alvo')), situacao=x.situacao, motivo='segue o pai', braco=x.braco, em=[], pai=m.S[x.v['sistema']].nome, q=q, sem_teto=not math.isfinite(b),
                                classe=x.classe, por=f'filho de {m.S[x.v["sistema"]].nome}', duvida='nasce quando a partícula do pai morre' if morre else x.duvida)
            if not any(z.v['sistema'] == f and z.pai == y.pai and z.q == q and z.v.get('osso') == y.v['osso'] for z in L):
                L.append(y)
                fichas |= ef.fichas([f]) if f not in fichas else {}
                fila.append((y, fundo + 1, vistos | {f}))
    netos = {x.v['sistema'] for x in L if x.pai}                         # filho não precisa do nome para entrar
    L = [x for x in L if not (x.por.startswith('nome') and x.v['sistema'] in netos)]
    if componente:
        casa = lambda x: av._combina(componente, m.S[x.v['sistema']], fichas.get(x.v['sistema'], (None, {}))[1], [x.v], nome_do_osso)
        L = [x for x in L if casa(x)]
    medidas = ef.medidas([x.v['sistema'] for x in L])
    itens = [_uso(ef, x, fichas.get(x.v['sistema'], (None, {})), relogio, medidas.get(x.v['sistema']), sub, nome_do_osso, colas, arquivos, detalhe) for x in L]
    itens.sort(key=lambda y: (CLASSES.index(y['vinculo']['classe']), y['inicio']['quadro'] if y.get('inicio') else math.inf, y['sistema']))
    soltos = m.com_chave - m.citados
    r = dict(estado='ok', clipe=av._nome(hc), chamado_por=[av._nome(k) for k, q in familia.items() if q == 'herdado'], acao=acao, relogio=relogio.dizer(), trechos=trechos,
             por_classe={c: sum(y['vinculo']['classe'] == c for y in itens) for c in CLASSES}, por_situacao=dict(Counter(y['situacao'] for y in itens)), usos=_corta(itens, None),
             eventos=_corta(_eventos(m, familia, relogio, J if trechos else None, sub, nome_do_osso), None), nao_resolvidos=_corta(quebrados, None),
             sem_uso_provado=dict(no_slot=len(soltos), orfaos=len(m.S.keys() - m.com_chave - m.citados), nesta_acao_so_pelo_nome=sum(y['vinculo']['por'].startswith('nome') for y in itens) + so_nome, omitidos=so_nome and dict(total=so_nome, motivo='ligados à ação só pelo nome: não dá para situá-los num clipe de saída, num trecho nem num osso') or None,
                                  exemplos=sorted(m.S[h].nome for h in soltos if habilidade(m.S[h].nome) != acao)[:40], nota='têm chave e nenhum arquivo lido os dispara'),
             lacunas=ef.lacunas)
    if m.bracos is None:
        r['lacunas'] = r['lacunas'] + ['sem esqueleto lido: lado e cadeia do osso são desconhecidos']
    if ocorrencias is not None:
        r['cruzamentos'] = cruzar(ef, itens, ocorrencias, relogio)
    return r


def _uso(ef, x, ficha, relogio, medida, sub, nome_do_osso, colas, arquivos, detalhe):
    v, s, (conteudo, d), ponto = x.v, ef.m.S[x.v['sistema']], ficha, relogio.ponto
    fps, (q0, q1), ate = relogio.fps, x.q, v.get('ate')
    cedo, tarde = (None if q is None else q + f * fps for q, f in zip((q0, q1), s.fins))
    if cedo is not None and ate is not None:
        cedo = min(cedo, max(ate, q0))
    falta = {}
    if q0 is None and v['origem'] not in ('ocioso', 'condicao'):
        falta['instante'] = f"o feitiço {v['feitico']} diz quadro {v['quadro']:g}, sem dizer de que clipe" if v.get('feitico') and v.get('quadro') is not None else 'o arquivo não diz o quadro' if x.pai is None else 'depende do pai, que não tem instante conhecido'
    if v.get('osso') is None:
        falta['osso'] = 'nenhum osso escrito: o jogo decide o lugar'
    elif ef.m.bracos and v['osso'] not in ef.m.bracos.i:
        falta['osso'] = 'o osso escrito não existe no esqueleto'
    if s.sem_fim and ate is None:
        falta['fim'] = f'{s.sem_fim} emissores não param sozinhos e o evento não diz até quando'
    if q0 is not None and x.pai and q1 is None:
        falta['ultimo_nascimento'] = 'o pai solta filhos sem parar'
    marcas = (ef.explicitos or {}).get((v.get('clipe'), v.get('quadro'), v['chave'])) if v['origem'] == 'clipe' else None
    if v['origem'] == 'clipe' and ef.explicitos is None:
        falta['corte'] = 'o índice só guarda marca verdadeira: mIsKillEvent=false (o efeito sobrevive ao fim do clipe) não aparece'
    if v.get('solta') or v.get('mesmo_se_cortar'):
        falta['interrupcao'] = 'marcado para soltar do corpo ou disparar mesmo se o clipe for cortado: o jogo decide'
    ossos = [ef.m.bracos.nomes[i] for i, _ in av._caminho(ef.m.bracos, v['osso'], q0 or 0., colas)[0]] if ef.m.bracos and v.get('osso') else []
    recursos, papel = _recursos(d), papel_do_nome(s.nome)
    declarado = _limpa(dict(origem=v['origem'], em=sorted({e for e in x.em if e}), chave=av._nome(v['chave']) if v.get('chave') else None, quadro=v.get('quadro') if v.get('quadro_escrito', True) else None, ate=ate,
                            osso=nome_do_osso(v['osso']) if v.get('osso') and not x.pai else None, alvo=nome_do_osso(v['alvo']) if v.get('alvo') and not x.pai else None, laco=v.get('laco'), marcas=marcas or None,
                            quadro_omitido=True if v['origem'] == 'clipe' and not v.get('quadro_escrito') else None))
    if v.get('condicao') is not None:
        c = ef.m.skin['condicoes'][v['condicao']]
        declarado['condicao'] = {k: av._dizer(c[k]) for k in ('dono', 'origem') if k in c}
    r = dict(sistema=s.nome, hash=f"{v['sistema']:08x}", conteudo=conteudo, papel=papel, habilidade=habilidade(s.nome), vinculo=_limpa(dict(classe=x.classe, por=x.por, motivo=x.duvida, evidencia='E' if x.classe == 'confirmado' else 'I')),
             situacao=x.situacao, motivo=x.motivo, pai=x.pai, inicio=ponto(q0), ultimo_inicio=ponto(q1) if x.pai and q1 != q0 else None,
             fim=_limpa(dict(declarado=ponto(ate), cedo=ponto(cedo), tarde=ponto(tarde), nao_para_sozinho=True if s.sem_fim else None)), ossos=ossos[:4], braco=[{k: b[k] for k in ('lado', 'trecho', 'ponta', 'situacao', 'por') if k in b} for b in x.braco],
             emissores=dict(total=s.n, ativos=s.ativos, presos=s.presos, malha_no_corpo=s.malha_no_corpo, formas=dict(Counter(e['forma'] for e in d.get('emissores', []) if not e.get('desligado')))),
             submalhas=_colecao(d, sub), filhos=sorted(ef.m.S[f].nome for f in ef.m.filhos.get(v['sistema'], ())), em_ciclo=True if v['sistema'] in ef.m.ciclo else None, materiais=_materiais(ef.m, d, sub), recursos=recursos,
             som={k: d[k] for k in ('som', 'som_continuo', 'voz', 'voz_continua') if k in d}, fonte=ef.fontes and ef.fontes.get(v['sistema']), declarado=declarado)
    if arquivos and recursos:
        r['arquivos'] = {a: y for a in dict.fromkeys(a for L in recursos.values() for a in L) if (y := arquivos(a))}
    if d.get('adianta_s'):
        r['ja_nasce_adiantado_s'] = d['adianta_s']
    if medida:
        r['reconstruido'] = _limpa(dict(fonte=medida['fonte'], dura_s=medida.get('dura_s'), visivel_s=medida.get('visivel_s'), pico=ponto(q0 + medida['energia_pico_s'] * fps) if q0 is not None and medida.get('energia_pico_s') is not None else None))
        if medida.get('desenhado'):
            r['render'] = {k: medida['desenhado'][k] for k in ('t', 'cobre', 'v95', 's50') if k in medida['desenhado']} | dict(fonte='vfx_tela')
    if detalhe:
        r['emissores']['itens'] = [av._dizer_emissor(e, sub) | (dict(desligado=True) if e.get('desligado') else {}) | ({} if q0 is None else _limpa(dict(
            nasce_de=ponto(q0 + a * fps), nasce_ate=ponto(q0 + b * fps), acaba_cedo=ponto(q0 + f[0] * fps), acaba_tarde=ponto(q0 + f[1] * fps))))
            for e in d.get('emissores', []) for (a, b), f in [(_nascer(e), av._limites(e))]]
    return _limpa(r) | dict(fim=r['fim'], desconhecidos=falta)            # vazios também contam: nada se sabe do fim, nada falta


def _eventos(m, familia, relogio, J, sub, nome_do_osso):
    """O resto do que o grafo escreve no mesmo clipe: peça que aparece ou some, som, encaixe, ociosos, opacidade."""
    r = []
    for hc in familia:
        for t, q0, q1, d in m.G.get(hc, {}).get('eventos', []):
            if t not in ('visibilidade', 'som', 'encaixe', 'ociosos', 'opacidade') or J and av._na_janela(q0 or 0., math.inf if q1 is None and t != 'som' else q1, J) is False:
                continue
            r.append(_limpa(dict(tipo=t, inicio=relogio.ponto(q0 or 0.), fim=relogio.ponto(q1), em=av._nome(hc), mostra=[sub(z) for z in d.get('mostra', [])], esconde=[sub(z) for z in d.get('esconde', [])], som=d.get('som'),
                                 osso=nome_do_osso(av._h(d['osso'])) if d.get('osso') else None, encaixa_em=nome_do_osso(av._h(d['encaixa_em'])) if d.get('encaixa_em') else None, opacidade=d.get('opacidade'), aparece=d.get('aparece'))))
    return sorted(r, key=lambda e: (e['inicio']['quadro'], e['tipo']))


def cruzar(ef, itens, ocorrencias, relogio):
    """Que efeito dispara ou vive perto de cada deformação. Só entram os que têm instante; o que é sempre ligado só entra se está no mesmo osso ou na mesma peça.

    `do_pico_ms`: disparo menos pico, negativo quando o efeito vem antes. `lugar`: 'mesma peça', 'mesmo osso', 'mesma cadeia' (um é ancestral do outro, a `passos` de distância), 'outro lugar' ou None sem osso."""
    B, fps, r = ef.m.bracos, relogio.fps, []

    def lugar(y, o):
        if o.get('submalha') and str(o['submalha']).lower() in {str(z).lower() for z in y.get('submalhas', [])}:
            return 'mesma peça', 0
        if not B or not o.get('osso') or not y.get('ossos'):
            return None, None
        dele, meu = [B.nomes[i] for i in B.sobe(fm.H(o['osso']))], y['ossos']
        if dele and dele[0] == meu[0]:
            return 'mesmo osso', 0
        for a, b in ((dele, meu), (meu, dele)):
            if a and b and a[0] in b[:-1]:                              # a raiz é ancestral de tudo: não diz nada
                return 'mesma cadeia', b.index(a[0])
        return 'outro lugar', None
    itens = [y for y in itens if y['vinculo']['classe'] != CLASSES[-1]]
    for o in ocorrencias:
        ini, pico, fim = (o.get(k) for k in ('inicio', 'pico', 'fim'))
        if pico is None:
            continue
        volta = relogio.n - 1 if fim is not None and ini is not None and fim < ini and relogio.n else 0     # ciclo: passa do fim para o começo
        ini, fim, L = pico if ini is None else ini, (pico if fim is None else fim) + volta, []
        for y in itens:
            onde, passos = lugar(y, o)
            if not y.get('inicio'):
                if y['situacao'] == 'persistente' and onde in ('mesma peça', 'mesmo osso'):
                    L.append(dict(sistema=y['sistema'], classe=y['vinculo']['classe'], tempo='sempre ligado', do_pico_ms=None, lugar=onde))
                continue
            q0 = y['inicio']['quadro']
            ate = max(q0, y['fim'].get('cedo', y['inicio'])['quadro'])
            ms = (q0 - pico) / fps * 1000
            tempo = 'dispara durante' if ini <= q0 <= fim else 'vive durante' if q0 < ini <= ate else 'dispara perto' if abs(ms) <= PERTO else None
            if tempo:
                L.append(_limpa(dict(sistema=y['sistema'], classe=y['vinculo']['classe'], tempo=tempo, do_pico_ms=_r(ms, 1), lugar=onde, passos=passos or None)))
        if L:
            ordem = ['mesma peça', 'mesmo osso', 'mesma cadeia', None, 'outro lugar']
            L.sort(key=lambda y: (ordem.index(y.get('lugar')), abs(y['do_pico_ms']) if y.get('do_pico_ms') is not None else math.inf))
            r.append(_limpa(dict(id=o.get('id'), tipo=o.get('tipo'), regiao=o.get('regiao'), lado=o.get('lado'), osso=o.get('osso'), submalha=o.get('submalha'), pico=relogio.ponto(pico), total=len(L), efeitos=L)))
    aqui = [x for x in r if x['efeitos'][0].get('lugar') in ('mesma peça', 'mesmo osso', 'mesma cadeia')]
    r.sort(key=lambda x: x['efeitos'][0].get('lugar') not in ('mesma peça', 'mesmo osso', 'mesma cadeia'))      # estável: dentro de cada grupo fica a ordem recebida
    return dict(ocorrencias=len(ocorrencias), com_efeito_perto=len(r), no_mesmo_lugar=len(aqui), itens=r, perto_ms=PERTO, nota='coincidência no tempo e no lugar, não causa')


def resumir(x, limite=12):
    """A linha encurtada para leitura: o que é, por que está ligado, quando, onde e o que falta saber. Os totais são os da linha inteira."""
    if x.get('estado') != 'ok':
        return x
    def um(y):
        return _limpa({k: y.get(k) for k in ('sistema', 'papel', 'situacao', 'pai', 'inicio', 'submalhas', 'filhos', 'fonte')} | dict(
            vinculo={k: v for k, v in y['vinculo'].items() if k != 'evidencia'}, osso=y.get('ossos', [None])[0] or y['declarado'].get('osso'), braco=[{k: b[k] for k in ('lado', 'trecho', 'ponta') if k in b} for b in y.get('braco', [])],
            emissores=y['emissores']['ativos'], materiais=[z['nome'] for z in y.get('materiais', [])], recursos={k: len(v) for k, v in y.get('recursos', {}).items()})) | dict(
            fim={k: v if v is True else v['ms'] for k, v in y['fim'].items()}, desconhecidos=y['desconhecidos'])
    curta = lambda k, f=lambda y: y: dict(x[k], itens=[f(y) for y in x[k]['itens'][:limite]])
    r = x | dict(usos=curta('usos', um), eventos=curta('eventos'), nao_resolvidos=curta('nao_resolvidos'), sem_uso_provado=dict(x['sem_uso_provado'], exemplos=x['sem_uso_provado']['exemplos'][:limite]), fim_em='ms do clipe')
    if 'itens' in x.get('cruzamentos', {}):
        r['cruzamentos'] = curta('cruzamentos', lambda y: y | dict(efeitos=y['efeitos'][:3]))
    return r


def diferenca(a, b):
    """O que mudou nos efeitos de um clipe, de `b` (referência) para `a`. Efeito é o mesmo pelo nome, pela origem e pelo osso; o instante pode ter mudado."""
    if a.get('estado') != 'ok' or b.get('estado') != 'ok':
        return dict(estado='inconclusiva', motivo=a.get('motivo') or b.get('motivo'))
    def grupos(x):
        r = defaultdict(list)
        for y in x['usos']['itens']:
            r[y['sistema'], y['declarado']['origem'], y['declarado'].get('osso'), y.get('pai')].append(y)
        return r
    A, B, L, iguais = grupos(a), grupos(b), [], 0
    ms = lambda G: sorted(y['inicio']['ms'] for y in G if y.get('inicio'))
    for k in sorted(A.keys() | B.keys(), key=str):
        x, y = A.get(k), B.get(k)
        d = _limpa(dict(sistema=k[0], origem=k[1], osso=k[2], pai=k[3]))
        if x is None or y is None:
            L.append(d | dict(mudou=['entrou' if y is None else 'saiu'], ms=[ms(x or []), ms(y or [])]))
            continue
        mudou = [n for n, z in (('instante', ms(x) != ms(y)), ('conteudo', x[0].get('conteudo') != y[0].get('conteudo')), ('recursos', x[0].get('recursos') != y[0].get('recursos')),
                                ('arquivos', {q: z.get('sha256') for q, z in x[0].get('arquivos', {}).items()} != {q: z.get('sha256') for q, z in y[0].get('arquivos', {}).items()})) if z]
        if mudou:
            L.append(d | dict(mudou=mudou, ms=[ms(x), ms(y)]))
        else:
            iguais += 1
    return dict(estado='comparada', iguais=iguais, mudaram=len(L), itens=L, relogio='mesmo ritmo' if a['relogio']['fps'] == b['relogio']['fps'] else f"ritmos diferentes: {a['relogio']['fps']} e {b['relogio']['fps']} fps")


# ------------------------------------------------------------------ um slot
@lru_cache(64)
def _do_grafo(_base, grafo):
    """{clipe em minúsculas: (nome, categoria, anm, quadros, batida em ms no ritmo do clipe, ritmo)} pela base, sem abrir ANM"""
    with closing(catalogo._abrir()) as db:
        r = {}
        for x in db.execute('''select c.clipe, c.categoria, c.anm, c.tique, m.n, m.bate_ms, m.fps from clipes c left join anms a on a.anm=c.anm left join medidas m on m.conteudo=a.conteudo where c.grafo=?''', (grafo,)):
            fps = 1 / x['tique'] if x['tique'] else 30.
            r[x['clipe'].lower()] = x['clipe'], x['categoria'], x['anm'], x['n'], x['bate_ms'] * x['fps'] / fps if x['bate_ms'] is not None and x['fps'] else None, fps
        return r


def _clipes(db, slot):
    g = slot['grafo'] if 'grafo' in dict(slot) else db.execute('select grafo from skins where ch=? and skin=?', (slot['ch'], int(slot['skin']))).fetchone()[0]
    return _do_grafo(catalogo.BANCO.stat().st_mtime_ns, g) if g else {}


def _escolher(G, base, clipe, acao):
    """Folhas do pedido, na ordem do grafo. acao: Q, W, E, R, uma categoria da base (corre, ataque) ou o que `catalogo` traduz (run, attack)."""
    nomes = {k: av._nome(k) for k in G}
    if clipe is not None:
        h = av._clipe(G, clipe)
        raizes = [] if h is None else [h]
    elif acao.upper() in TECLAS:
        raizes = [k for k, n in nomes.items() if tecla_de(n) == acao.upper()]
    else:
        cat = catalogo.ACOES.get(acao.lower(), acao.lower())
        raizes = [k for k, n in nomes.items() if cat in (n.lower(), base.get(n.lower(), (0, None))[1])]
    r = OrderedDict()
    for k in raizes:
        for f, q in av._familia(G, k).items():
            if q != 'herdado' and 'anm' in G[f]:
                r.setdefault(f, nomes[f])
    return r


def _marcos(m, hc, familia, base, relogio):
    """Instantes que servem de âncora, com a origem de cada um."""
    ev = sorted(q0 or 0. for k in familia for t, q0, _, _ in m.G.get(k, {}).get('eventos', []) if t == 'efeito')
    acao = next((t for k in familia if (t := tecla_de(av._nome(k)))), None)
    casts = sorted({(tecla_do_feitico(n) != acao, d['quadro'], n or f'{h:08x}') for h, (_, n, d) in m.feiticos.items() if d.get('quadro') is not None and av._h(d.get('clipe')) in familia and tecla_do_feitico(n) in (None, acao)})
    bate = base.get(av._nome(hc).lower(), (None,) * 6)[4]
    r = dict(inicio=dict(quadro=0., origem='primeiro quadro do clipe'))
    if ev:
        r['primeiro_efeito'] = dict(quadro=ev[0], origem='primeiro disparo de efeito escrito no clipe ou num pai')
    if bate is not None:
        r['batida'] = dict(quadro=bate * relogio.fps / 1000, origem='batida medida na base (medidas.bate_ms), no ritmo deste clipe')
    if casts:
        r['conjuracao'] = dict(quadro=casts[0][1], origem=f'castFrame de {casts[0][2]}, que cita o clipe: provável')
    return r


def consultar(db, slot, *, clipe=None, acao=None, osso=None, lado=None, inicio=None, fim=None, fase=None, componente=None, trechos=None, quadro_inicio=None, quadro_fim=None, ancora=None, deformacao=None, detalhe=False, limite=12, pular=0, **outras):
    """A linha do tempo dos efeitos num slot já indexado por `acervo_vfx`.

    trechos: [[primeiro, último quadro]] do relógio do acervo; sem ele, a janela sai de fase, inicio e fim, como em `acervo_vfx`. ancora: 'batida', 'primeiro_efeito', 'conjuracao' ou 'inicio'; sem ela, a primeira que existir.
    deformacao: a resposta de `acervo_deformacao.consultar` do mesmo pedido: as ocorrências entram em `cruzamentos` se o ANM, os quadros e o ritmo forem os mesmos."""
    if fora := sorted(k for k, v in outras.items() if v is not None):
        raise ValueError('opção desconhecida: ' + ', '.join(fora))
    if lado not in (None, 'esquerdo', 'direito'):
        raise ValueError("lado: 'esquerdo' ou 'direito'")
    if clipe is not None and acao is not None:
        raise ValueError('diga o clipe ou a ação, não os dois')
    if ancora not in (None, 'batida', 'primeiro_efeito', 'conjuracao', 'inicio'):
        raise ValueError('ancora: batida, primeiro_efeito, conjuracao ou inicio')
    slot, fase = dict(slot), normal(fase or 'clipe').replace(' ', '_')
    fracao = tuple(float(p if x is None else x) for x, p in ((inicio, 0), (fim, 1)))
    if fase not in av.FASES or not 0 <= fracao[0] < fracao[1] <= 1:
        raise ValueError('fase: ' + ', '.join(av.FASES) + '. inicio e fim são frações de 0 a 1, em ordem')
    quadros = None if quadro_inicio is None and quadro_fim is None else (-math.inf if quadro_inicio is None else float(quadro_inicio), math.inf if quadro_fim is None else float(quadro_fim))
    recorta = trechos is not None or quadros is not None or fase != 'clipe' or fracao != (0, 1)
    if recorta and clipe is None:
        raise ValueError('fase, janela e quadros exigem um clipe')
    ef = do_slot(db, slot)
    if isinstance(ef, dict):
        return ef
    m, base = ef.m, _clipes(db, slot)
    r = dict(id=ef.ref, versao=VERSAO, fonte=dict(indice=av.VERSAO, wad=ef.linha['wad'], arquivo_igual_ao_indexado=av._mesmo_wad(db, slot['ch'], ef.linha['marca'])), provas=CAMADAS, limites=LIMITES)
    if m.G is None:
        return r | dict(estado='sem_grafo', motivo='o slot não tem grafo de animação')
    if clipe is None and acao is None:
        L = [v for v in m.L if v['origem'] == 'clipe' and v['sistema']]
        return r | dict(estado='ok', lacunas=ef.lacunas, contagens=dict(sistemas=len(m.S), disparos_em_clipes=len(L), clipes_com_efeito=len({v['clipe'] for v in L}), sem_uso_provado=len(m.com_chave - m.citados)), pedido='diga clipe ou ação para ver a linha do tempo')
    folhas = _escolher(m.G, base, clipe, acao)
    if not folhas:
        return r | dict(estado='clipe_ausente', motivo=f'nenhum clipe do grafo casa com {clipe or acao!r}')
    saida = []
    for k, nome in list(folhas.items())[pular:pular + av.MAX_FOLHAS]:
        g, b = m.G[k], base.get(nome.lower())
        n = b[3] if b and b[2] == g['anm'] else None
        if n is None:
            n = av._quadros_do_clipe(db, ef.linha, g['anm'])[0]
        rel, familia = Relogio(1 / g['tique'] if g.get('tique') else 30., n, 'grafo' if g.get('tique') else '30, padrão do motor sem mTickDuration'), av._familia(m.G, k)
        marcos = _marcos(m, k, familia, base, rel)
        if ancora and ancora not in marcos:
            saida.append(dict(clipe=nome, estado='sem_ancora', motivo=f'{ancora} não é conhecida neste clipe', marcos=sorted(marcos)))
            continue
        rel.ancora = marcos[ancora or next(x for x in ('batida', 'primeiro_efeito', 'conjuracao', 'inicio') if x in marcos)]
        T, janela = trechos, None
        if recorta and trechos is None:
            janela, T = av._janela(db, ef.linha, nome, g['anm'], fase, lado, fracao, quadros)
            if T is None:
                saida.append(dict(clipe=nome, estado=janela['estado'], motivo=janela['motivo']))
                continue
        D, sem = _da_deformacao(deformacao, nome, g['anm'], rel) if deformacao is not None else (None, None)
        x = linha(ef, k, rel, acao=acao.upper() if acao and acao.upper() in TECLAS else None, osso=osso, lado=lado, componente=componente, trechos=[[None if math.isinf(q) else q for q in t] for t in T] if T and not any(math.isinf(q) for t in T for q in t) else
                  [[max(0., t[0]), min(t[1], n - 1 if n else 1e9)] for t in T] if T else None, ocorrencias=D, detalhe=detalhe)
        x = x if detalhe else resumir(x, limite)
        x.update(anm=g['anm'], categoria=b and b[1], marcos={q: rel.ponto(y['quadro']) | dict(origem=y['origem']) for q, y in marcos.items()})
        if janela:
            x['janela'] = {q: janela[q] for q in ('fase', 'fracao', 'detector', 'evidencia') if janela.get(q) is not None}
        if sem:
            x['cruzamentos'] = dict(estado='inconclusivo', motivo=sem)
        saida.append(x)
    r.update(estado='ok' if any(x['estado'] == 'ok' for x in saida) else saida[0]['estado'] if saida else 'clipe_ausente', clipes=saida, folhas=len(folhas), omitidas=list(folhas.values())[pular + av.MAX_FOLHAS:])
    json.dumps(r, allow_nan=False)
    return r


def _da_deformacao(d, nome, anm, rel):
    """Ocorrências do mesmo clipe na resposta de deformação, só se o relógio for o mesmo. -> (lista, motivo da recusa)"""
    c = next((c for c in d.get('clipes') or [] if str(c.get('clipe')).lower() == nome.lower()), None)
    if c is None or 'ocorrencias' not in c:
        return None, 'a deformação deste clipe não veio na resposta'
    if c.get('anm') != anm or abs(c['fps'] - rel.fps) > .05 or rel.n not in (None, c['quadros']):
        return None, f"relógios diferentes: ANM {c.get('anm')}, {c.get('fps')} fps e {c.get('quadros')} quadros contra {anm}, {rel.fps:g} e {rel.n}"
    return c['ocorrencias'], None


# ------------------------------------------------------------------ todos os slots
def preparar(db):
    for t, cols in TABELAS.items():
        db.execute(f'create table if not exists idx.{t}{cols}')
    for i, onde in INDICES.items():
        db.execute(f'create index if not exists idx.{i} on {onde}')


def limpar(db):
    """Tira usos que nenhum slot tem mais. -> quantos saíram"""
    return db.execute('delete from idx.lvfx_usos where id not in (select uso from idx.lvfx_tem)').rowcount


def _linhas(ef, base):
    """Os usos de um slot em linhas de tabela, sem repetir. O que não se sabe fica nulo."""
    m, G, r = ef.m, ef.m.G or {}, OrderedDict()
    item = {}
    melhor = {}

    def entra(h, **k):
        x = tuple((dict(nome=m.S[h].nome, papel=papel_do_nome(m.S[h].nome), tecla=habilidade(m.S[h].nome)) | k).get(c) for c in COLUNAS[1:])
        r.setdefault((h, x))
        if CLASSES.index(k['classe']) < CLASSES.index(melhor.get(h, CLASSES[-1])):
            melhor[h] = k['classe']
    for v in m.L:
        h = v['sistema']
        if h is None or v['origem'] in ('filho', 'outro'):
            continue
        hc, k = v.get('clipe'), dict(origem=v['origem'], osso=av._nome_do_osso(m.bracos, v['osso']) if v.get('osso') else None)
        if m.bracos and v.get('osso') and (o := m.bracos.onde(v['osso'])):
            k.update(lado=o[0], trecho=o[1])
        k['classe'] = _classe(dict(v, escopo='proprio'), None, tecla_de(av._nome(hc)) if hc is not None else None, m.S[h].nome)[0]
        if hc is not None and hc in G:
            nome = av._nome(hc)
            folhas = [f for f, q in av._familia(G, hc).items() if q != 'herdado' and 'anm' in G[f]]
            L = {(x[3], x[5]) for f in folhas if (x := base.get(av._nome(f).lower())) and x[3]}
            n, fps = next(iter(L)) if len(L) == 1 else (None, 1 / G[hc]['tique'] if G[hc].get('tique') else None)
            q, y = v.get('quadro'), base.get(nome.lower())
            k.update(clipe=nome, categoria=y and y[1], quadro=q, fps=_r(fps), quadros=n, fase=_r(q / (n - 1), 4) if q is not None and n and n > 1 else None)
        elif hc is not None:
            k.update(clipe=av._nome(hc), quadro=v.get('quadro'))        # o feitiço cita um clipe que este grafo não tem
        entra(h, **k)
    for h in m.com_chave - m.citados:
        entra(h, origem='codigo', classe='provavel' if habilidade(m.S[h].nome) else 'sem_uso_provado')
    fila, vistos = [h for h, _ in r], set()
    while fila:
        h = fila.pop()
        for f in m.filhos.get(h, ()):
            if (h, f) not in vistos:
                vistos.add((h, f))
                entra(f, origem='filho', pai=m.S[h].nome, classe=melhor.get(h, CLASSES[-1]))
                fila.append(f)
    return list(r)


def indexar(db, slot):
    """Os usos do slot, tirados do índice de `acervo_vfx`: não abre WAD. Sem commit: a transação é de quem chama."""
    slot = dict(slot)
    ch, skin = slot['ch'], int(slot['skin'])
    ef = do_slot(db, slot)
    if isinstance(ef, dict):
        return dict(id=ef['id'], versao=VERSAO, estado='falha', motivo=f"vfx {ef['estado']}: {ef['motivo']}", contagens=None)
    marca = f"{av.VERSAO}|{ef.linha['marca']}|{ef.linha['id']}"
    velho = db.execute('select estado, contagens from idx.lvfx_slots where ch=? and skin=? and versao=? and assinatura=?', (ch, skin, VERSAO, marca)).fetchone()
    if velho:
        return dict(id=ef.ref, versao=VERSAO, estado=velho[0], reaproveitado=True, contagens=json.loads(velho[1]))
    L = _linhas(ef, _clipes(db, slot))
    itens = {}
    for h, i in db.execute('select x.h, x.item from idx.acvfx_slot_bin s join idx.acvfx_bin_item x on x.bin=s.bin where s.slot=? order by s.ordem', (ef.linha['id'],)):
        itens.setdefault(h, i)                                          # a primeira entrada vence, como no jogo
    ids = []
    for h, x in L:
        x = (itens[h], *x)
        chave = hashlib.blake2b(repr((VERSAO, x)).encode(), digest_size=12).digest()
        db.execute(f"insert or ignore into idx.lvfx_usos(chave,{','.join(COLUNAS)}) values(?{',?' * len(COLUNAS)})", (chave, *x))
        ids.append(db.execute('select id from idx.lvfx_usos where chave=?', (chave,)).fetchone()[0])
    db.execute('delete from idx.lvfx_tem where slot in (select id from idx.lvfx_slots where ch=? and skin=?)', (ch, skin))
    db.execute('delete from idx.lvfx_slots where ch=? and skin=?', (ch, skin))
    por = Counter(x[COLUNAS.index('classe') - 1] for _, x in L)
    contagens = dict(usos=len(L), sistemas=len({h for h, _ in L}), por_classe={c: por.get(c, 0) for c in CLASSES}, orfaos=len(ef.m.S.keys() - ef.m.com_chave - ef.m.citados))
    estado = 'parcial' if ef.lacunas else 'ok'
    i = db.execute('insert into idx.lvfx_slots(ch,skin,versao,assinatura,estado,contagens) values(?,?,?,?,?,?)', (ch, skin, VERSAO, marca, estado, json.dumps(contagens))).lastrowid
    db.executemany('insert or ignore into idx.lvfx_tem values(?,?)', [(i, u) for u in ids])
    return dict(id=ef.ref, versao=VERSAO, estado=estado, reaproveitado=False, contagens=contagens, lacunas=ef.lacunas)


def _cobertura(db):
    tem = db.execute('select count(*) from idx.lvfx_slots where versao=?', (VERSAO,)).fetchone()[0]
    total = db.execute('select count(*) from skins').fetchone()[0]
    return dict(slots_indexados=tem, slots=total, completa=tem == total, nota=None if tem == total else 'ausência aqui não é ausência no jogo: faltam slots')


def _achar(db, limite, **q):
    """Linhas de lvfx_usos pelos campos dados. item aceita lista."""
    onde, args = [], []
    for k, v in q.items():
        if v is None:
            continue
        L = list(v) if isinstance(v, (list, tuple, set)) else [v]
        onde.append(f"u.{k} in ({','.join('?' * len(L))})" if k != 'nome' else 'u.nome=? collate nocase')
        args += L
    return db.execute('select u.*, i.conteudo from idx.lvfx_usos u join idx.acvfx_item i on i.id=u.item' + (' where ' + ' and '.join(onde) if onde else '') + ' order by u.id limit ?', (*args, limite)).fetchall()


def _donos(db, ids, limite):
    """Slots que têm algum destes usos: contagem e exemplos, a skin antes dos cromas dela."""
    L = db.execute(f'''select distinct s.ch, s.skin, k.nome, k.chroma from idx.lvfx_tem t join idx.lvfx_slots s on s.id=t.slot join skins k on k.ch=s.ch and k.skin=s.skin where t.uso in ({','.join('?' * len(ids))}) and s.versao=?
                       order by k.chroma, s.ch, s.skin''', (*ids, VERSAO)).fetchall()
    return dict(total=len(L), cromas=sum(bool(x['chroma']) for x in L), personagens=len({x['ch'] for x in L}), exemplos=[dict(id=f"{x['ch']}/{x['skin']}", nome=x['nome']) for x in L[:limite]])


def _dizer_linha(u):
    return _limpa({k: u[k] for k in COLUNAS if k != 'item'} | dict(conteudo=u['conteudo'].hex(), ms=_r(u['quadro'] / u['fps'] * 1000, 1) if u['quadro'] is not None and u['fps'] else None,
                                                                 desconhecidos=[k for k, v in (('instante', u['quadro']), ('fase', u['fase']), ('osso', u['osso']), ('clipe', u['clipe'])) if v is None]))


def usos(db, *, sistema=None, conteudo=None, recurso=None, acao=None, clipe=None, osso=None, lado=None, papel=None, classe=None, limite=12, pular=0):
    """Em que contextos algo aparece, entre os slots indexados. Contexto igual em vários slots é um item só, com quantos e quais o têm.

    sistema: nome do efeito. conteudo: o hash que `linha` devolve (o mesmo efeito com outro nome). recurso: caminho da textura ou malha, ou o hash de 16 dígitos. acao: Q, W, E, R ou categoria."""
    if all(x is None for x in (sistema, conteudo, recurso, acao, clipe, osso)):
        raise ValueError('diga sistema, conteudo, recurso, acao, clipe ou osso')
    item = None
    if conteudo is not None:
        item = {x[0] for x in db.execute('select id from idx.acvfx_item where conteudo=?', (bytes.fromhex(conteudo),))}
    if recurso is not None:
        h = int(recurso, 16) if re.fullmatch('[0-9a-f]{16}', recurso.lower()) else av._arq(recurso)
        achou = {x[0] for x in db.execute('select item from idx.acvfx_usa where recurso=?', (av._sinal(h),))}
        item = achou if item is None else item & achou
    r = dict(versao=VERSAO, cobertura=_cobertura(db), limites=LIMITES)
    if item is not None and (not item or len(item) > 900):
        return r | dict(estado='amplo' if item else 'ausente', motivo=f'{len(item)} efeitos usam este arquivo: junte outro filtro' if item else 'nenhum efeito do índice tem isto', total=len(item), itens=[])
    tecla = acao.upper() if acao and acao.upper() in TECLAS else None
    L = _achar(db, 1 << 30, item=item, nome=sistema, clipe=clipe, osso=osso, lado=lado, papel=papel, classe=classe, tecla=tecla, categoria=None if tecla or not acao else catalogo.ACOES.get(acao.lower(), acao.lower()))
    grupos = OrderedDict()                                              # o mesmo nome no mesmo lugar e quadro é um contexto, ainda que cada croma tenha a própria cor
    for u in sorted(L, key=lambda u: (CLASSES.index(u['classe']), u['id'])):
        grupos.setdefault(tuple(u[k] for k in COLUNAS if k != 'item'), []).append(u)
    G = list(grupos.values())
    return r | dict(estado='ok' if G else 'ausente', total=len(G), por_classe=dict(Counter(g[0]['classe'] for g in G)),
                    itens=[_dizer_linha(g[0]) | dict(conteudos=len({u['item'] for u in g}), slots=_donos(db, [u['id'] for u in g][:900], 6)) for g in G[pular:pular + limite]])


def referencias(db, alvo, *, evitar=(), limite=8, so_confirmados=True):
    """Usos da Riot compatíveis com `alvo`, para estudar. Compatível é: mesma ação e mesmo papel. O resto ordena e sai em `criterios`: cumpre, difere ou não se sabe.

    alvo: dict com categoria (corre, ataque, magia..) e papel (missil, impacto, golpe..), obrigatórios, e o que mais se souber: tecla, lado, trecho, fase, dura_s, formas (lista), origem. `alvo_de` o monta de um uso de `linha`.
    evitar: personagens fora da busca, com as invocações e formas do mesmo WAD. Um item por família: variantes numeradas do mesmo personagem no mesmo papel e na mesma tecla contam como uma. Compatível não é aprovado nem melhor."""
    if faltam := [k for k in ('categoria', 'papel') if not alvo.get(k)]:
        raise ValueError('o alvo precisa de ' + ' e '.join(faltam))
    L = _achar(db, 20000, categoria=alvo['categoria'], papel=alvo['papel'], classe='confirmado' if so_confirmados else ('confirmado', 'provavel'))
    dono, wad = {}, dict(tuple(x) for x in db.execute('select ch, wad from campeoes'))
    for a in range(0, len(L), 900):
        q = [u['id'] for u in L[a:a + 900]]
        for u, ch, skin, chroma in db.execute(f'''select t.uso, s.ch, s.skin, k.chroma from idx.lvfx_tem t join idx.lvfx_slots s on s.id=t.slot join skins k on k.ch=s.ch and k.skin=s.skin
                                                  where s.versao=? and t.uso in ({','.join('?' * len(q))}) order by k.chroma, s.ch, s.skin''', (VERSAO, *q)):
            dono.setdefault(u, (ch, skin))
    casa = lambda ch: wad.get(ch) or ch                                  # invocação e forma alternativa moram no WAD do dono: são ele
    fora = {casa(x.lower()) for x in evitar}
    simples = ('tecla', 'lado', 'trecho', 'origem')

    def nota(u):
        c = {k: None if u[k] is None else 'cumpre' if u[k] == alvo[k] else 'difere' for k in simples if alvo.get(k) is not None}
        if alvo.get('fase') is not None:
            c['fase'] = None if u['fase'] is None else 'cumpre' if abs(u['fase'] - alvo['fase']) <= .1 else 'difere'
        return c
    pesa = lambda c: sum({'cumpre': 1, 'difere': -1, None: 0}[x] for x in c.values())
    grupos = OrderedDict()
    for u in L:
        if u['id'] in dono and casa(dono[u['id']][0]) not in fora:
            grupos.setdefault((casa(dono[u['id']][0]), u['papel'], u['tecla'], re.sub(r'\d+', '', limpo(u['nome']))), []).append((u, nota(u)))
    perto = lambda u: abs(u['fase'] - alvo['fase']) if alvo.get('fase') is not None and u['fase'] is not None else 1.
    chefes = sorted(((min(g, key=lambda x: (-pesa(x[1]), perto(x[0]), x[0]['id'])), g) for g in grupos.values()), key=lambda x: (-pesa(x[0][1]), perto(x[0][0]), dono[x[0][0]['id']]))[:max(60, 6 * limite)]
    prontos = []
    for (u, c), g in chefes:                                            # duração e forma pedem a ficha: só dos que sobraram
        d = av._abre(db.execute('select dados from idx.acvfx_item where id=?', (u['item'],)).fetchone()[0])
        s = av._leve(u['nome'], d)
        formas = sorted({e['forma'] for e in d.get('emissores', []) if not e.get('desligado')})
        if alvo.get('dura_s'):
            c['dura_s'] = None if s.fim is None or s.sem_fim else 'cumpre' if .5 <= max(s.fim, 1e-3) / alvo['dura_s'] <= 2 else 'difere'
        if alvo.get('formas'):
            c['formas'] = 'cumpre' if set(formas) & set(alvo['formas']) else 'difere'
        ch, skin = dono[u['id']]
        prontos.append((pesa(c), perto(u), _dizer_linha(u) | dict(id=f'{ch}/{skin}', criterios={k: v or 'desconhecido' for k, v in c.items()}, dura_s=_r(s.fim) if s.fim is not None and not s.sem_fim else None, nao_para_sozinho=bool(s.sem_fim), formas=formas,
                                                                  emissores=s.ativos, variantes=len({x['item'] for x, _ in g}), slots=_donos(db, [x['id'] for x, _ in g][:900], 3))))
    prontos.sort(key=lambda x: (-x[0], x[1], x[2]['id']))
    vistos, saida = set(), []
    for _, _, x in prontos:                                             # um conteúdo só entra uma vez, mesmo em personagens diferentes
        if x['conteudo'] not in vistos:
            vistos.add(x['conteudo'])
            saida.append(x)
    return dict(versao=VERSAO, estado='ok' if saida else 'ausente', alvo=alvo, cobertura=_cobertura(db), usos_lidos=len(L), familias=len(grupos), itens=saida[:limite], so_confirmados=so_confirmados,
                nota='compatibilidade de contexto, não qualidade: abra a imagem antes de escolher', limites=LIMITES)


def alvo_de(uso, categoria):
    """O alvo de `referencias` a partir de um uso de `linha` e da categoria do clipe."""
    b = (uso.get('braco') or [{}])[0]
    i, f = uso.get('inicio'), uso['fim'].get('tarde')
    return _limpa(dict(categoria=categoria, papel=uso['papel'], tecla=uso.get('habilidade'), lado=b.get('lado'), trecho=b.get('trecho'), fase=i and i.get('fase'), origem=uso['declarado']['origem'],
                       dura_s=_r((f['ms'] - i['ms']) / 1000) if i and f and not uso['fim'].get('nao_para_sozinho') else None, formas=sorted(uso['emissores']['formas'])))
