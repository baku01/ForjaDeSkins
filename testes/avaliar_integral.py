"""Avaliação 2x2: índice (congelado atual, ampliado) x ranking (atual, novo). Operação manual, fora da suíte.

    .venv/bin/python -B -m testes.avaliar_integral --ampliado CAMINHO/indice.sqlite

      A atual x atual     B atual x novo     C ampliado x atual     D ampliado x novo

Contrato exigido do motor: `catalogo.buscar(..., ranking='atual'|'novo', objetivo=...)`.
Os dois índices são copiados para uma pasta temporária, anexados só para leitura no lugar de `idx`, e cada um usa a
versão de medidas que ele mesmo guarda. O banco da Forja continua o real, só leitura.
Se o universo comum não tira nada de um braço (índice todo dentro dele, nenhuma peça nem candidato de fora), a passagem constante
reaproveita a livre em vez de repetir as consultas. Com --repeticoes 1 (padrão) a estabilidade entre repetições não é conferida.
Os julgamentos são os de `avaliar_catalogo`, iguais nos quatro braços. Desconhecido não é negativo.
Limite: o grupo `reserva` troca a FORMA do pedido; os positivos vêm da amostra que calibrou. Não é independente.
O grupo `independente` usa outras famílias de conteúdo (ver INDEPENDENTES); é pequeno e não prova anatomia nem função.
O universo constante fixa skins e, por skin, as categorias de ação que os dois índices têm.
CRITERIO é fixado aqui e gravado em criterio.json antes de qualquer consulta.
"""
import argparse
import hashlib
import inspect
import json
import re
import shutil
import sqlite3
import statistics
import tempfile
from contextlib import closing, contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from unittest.mock import patch

from forja import catalogo as c
from forja.catalogo_termos import traduzir
from testes import avaliar_catalogo as a

ANTES = c.RAIZ / '.cache/referencias/integral/antes'
DESTINO = c.RAIZ / '.cache/referencias/integral/avaliacao_2x2'
BRACOS = dict(A=('atual', 'atual'), B=('atual', 'novo'), C=('ampliado', 'atual'), D=('ampliado', 'novo'))
PARES = (('A', 'B'), ('C', 'D'))                    # efeito do ranking: são os que decidem a promoção
PARES_INDICE = (('A', 'C'), ('B', 'D'))             # efeito do índice: só relatados
UNIVERSOS = ('livre', 'constante')
METRICAS = ('rr', 'ndcg', 'recall', 'precisao_minima', 'cobertura', 'diversidade_campeao', 'diversidade_familia', 'ms', 'bytes')


# Famílias fora da calibração: nem tentáculo, capa, cabelo, cauda, asas ou tecido (faixa conta como tecido no motor),
# nem os casos de chifres, garras, fumaça e mandíbula de `avaliar_catalogo`.
# Evidência lida só na base de origem (base/dados/lol.sqlite, patch 16.24.8469498, sha256 bc3e6d1c4a686fc4...), sem índice e sem
# ranking: cadeias + medidas por (ch, conteudo), skin 0, aditivo=0, amplitude de ponta >= 5°, nome da cadeia da família, por ação.
# Cada ação exige duas skins. Sylas fica fora: calibra tentáculos. Prova a peça e a ação medidas, não o que a peça parece.
_THRESH, _BLADES = 'Chain1 Lan_Chain1', {'ksante/0': 'L_Blade_1 L_Blade_Smear_1 R_Blade_Smear_1', 'nilah/0': 'BladeA_1 BladeB_1',
                                         'yasuo/0': 'SwordBlade1'}
INDEPENDENTES = {
    'corrente': ('correntes', {
        'run': {'nautilus/0': 'chain_a', 'thresh/0': _THRESH},
        'attack': {'mordekaiser/0': 'Mace_Chain1', 'nautilus/0': 'chain_a', 'thresh/0': _THRESH},
        'idle': {'nautilus/0': 'chain_a', 'thresh/0': 'Lan_Chain1'},
        'spell': {'mordekaiser/0': 'Mace_Chain1', 'nautilus/0': 'chain_a', 'thresh/0': _THRESH}}),
    'arma': ('armas', dict.fromkeys(('run', 'attack', 'spell'), _BLADES)),
    'espinho': ('espinhos', {'spell': {'khazix/0': 'L_Spike1 L_Spike1_scale R_Spike1 R_Spike1_scale',
                                      'naafiri/0': 'L_Spike1 R_Spike1'}}),
}
CRITERIO = (
    'controles exatos sem positivo perdido',
    'nenhuma violação de restrição',
    'reserva (sinônimos): MRR, nDCG e recall sem queda, com um ganho estrito de MRR ou nDCG em algum par',
    'independente: as três famílias medidas, nenhuma com queda de MRR, nDCG, recall ou preenchimento nem positivo perdido, '
    'e um ganho estrito de MRR ou nDCG em algum par',
    'preenchimento e diversidade sem queda',
    'braço A sobre o índice congelado do manifesto, sem acervos integrais',
    'vale nos dois pares (B contra A, D contra C) e nos dois universos; na dúvida, manter',
)


@dataclass(frozen=True)
class Pedido:
    nome: str
    grupo: str                      # piloto (histórico), controle (exato), reserva (sinônimos) ou independente
    texto: str
    familia: str
    fase: str = ''
    funcao: str = ''
    tipo: str = 'positivo'          # positivo, analogia, restricao, negativo, ausente
    filtros: dict = field(default_factory=dict)
    caso: a.Caso | None = None      # julga a peça; sem ele o julgamento é por ID
    alvos: tuple = ()
    objetivo: str = 'movimento'
    comprovadas: dict = field(default_factory=dict)     # peças da família cuja FUNÇÃO pedida não foi provada


def _filtros(caso):
    r = {'implementacao': caso.implementacao}
    if caso.acao:
        r['acao'] = caso.acao
    if caso.localizacao:
        r['localizacao'] = caso.localizacao
    return r


def _caso(consulta, acao='', localizacao=''):
    return next(x for x in a.CASOS if (x.consulta, x.acao, x.localizacao) == (consulta, acao, localizacao))


def pedidos():
    r = []
    for q, alvos in a.CONSULTAS.items():
        r.append(Pedido('piloto ' + q, 'piloto', q, 'tentaculo', alvos=tuple(alvos)))
        r.append(Pedido('exato ' + q, 'controle', q, 'tentaculo', filtros=dict(modo='exata'), alvos=tuple(alvos)))
    for x in a.CASOS:
        nome = ' '.join(filter(None, ('exato', x.consulta, x.acao, x.localizacao, x.implementacao)))
        r.append(Pedido(nome, 'controle', x.consulta, x.consulta, x.acao, tipo='ausente' if x.ausente else 'positivo',
                        filtros=_filtros(x), caso=x, alvos=tuple(x.positivos)))

    def reserva(texto, familia, base, filtros=None, fase='', funcao='', tipo='positivo', comprovadas=None):
        caso = replace(base, consulta=texto)
        r.append(Pedido('reserva ' + texto, 'reserva', texto, familia, fase or base.acao, funcao, tipo,
                        _filtros(base) if filtros is None else filtros, caso, tuple(caso.positivos), comprovadas=comprovadas or {}))

    cauda, asas = _caso('cauda', 'run'), _caso('asas', 'attack')
    # família, por sinônimo; os negativos explícitos do caso de origem continuam valendo
    reserva('rabo', 'cauda', cauda, tipo='negativo')
    reserva('wings', 'asas', asas, tipo='negativo')
    reserva('hair', 'cabelo', _caso('cabelo', 'idle'))
    reserva('panos', 'tecido', _caso('tecido', 'spell'))
    reserva('manto', 'capa', _caso('capa', 'run'))
    # fase e localização ditas na frase, sem filtro explícito
    reserva('rabo na corrida', 'cauda', cauda, dict(implementacao='esqueleto'))
    reserva('asas no ataque', 'asas', asas, dict(implementacao='esqueleto'))
    reserva('capa nas costas na corrida', 'capa', _caso('capa', 'run', 'costas'), dict(implementacao='esqueleto'))
    # função: ainda não há peça julgada por função; só restrições e custo (sem positivos, fora das médias)
    reserva('cauda ondulante', 'cauda', replace(cauda, positivos={}), funcao='ondulacao', tipo='restricao', comprovadas=cauda.positivos)
    reserva('asas oscilantes', 'asas', replace(asas, positivos={}), funcao='oscilacao', tipo='restricao', comprovadas=asas.positivos)
    # analogias e exclusões, julgadas por ID como o piloto
    for texto, alvos, filtros in (('tendrils', a.CONSULTAS['tentaculos'], {}),
                                  ('apêndices nos braços', a.CONSULTAS['tentaculos bracos'], {}),
                                  ('apêndices dorsais', a.CONSULTAS['tentaculos costas'], {}),
                                  ('tentáculos sem vfx', a.CONSULTAS['tentaculos esqueleto'], dict(excluir='vfx'))):
        r.append(Pedido('reserva ' + texto, 'reserva', texto, 'tentaculo',
                        tipo='restricao' if filtros else 'analogia', filtros=filtros, alvos=tuple(alvos)))
    for texto, familia in (('jaws', 'mandibula'), ('smoke', 'fumaca')):
        caso = a.Caso('ausentes', texto, 'malha', {}, ausente=True)
        r.append(Pedido('reserva ausente ' + texto, 'reserva', texto, familia, tipo='ausente',
                        filtros=_filtros(caso), caso=caso))
    for familia, (texto, acoes) in INDEPENDENTES.items():
        for acao, positivos in acoes.items():
            caso = a.Caso('independente', texto, 'esqueleto', positivos, acao=acao)
            r.append(Pedido(f'independente {texto} {acao}', 'independente', texto, familia, acao,
                            filtros=_filtros(caso), caso=caso, alvos=tuple(positivos)))
    return r


def violacoes(pedido, candidatos):
    """Candidatos que desobedecem um filtro pedido (em filtro ou na frase) ou são negativos conhecidos."""
    f = pedido.filtros
    t = traduzir(pedido.texto, **{k: f[k] for k in ('localizacao', 'implementacao', 'excluir', 'acao', 'modo') if k in f})
    ruins = []
    for x in candidatos:
        ev = x.get('evidencia') or {}
        motivos = []
        if t['implementacao'] and x.get('implementacao') not in t['implementacao']:
            motivos.append('implementacao')
        if t['localizacao'] and ev.get('localizacao') not in t['localizacao']:
            motivos.append('localizacao')
        if set(t['excluir']) & set(x.get('facetas') or ()):
            motivos.append('exclusao')
        familia = a._familia((t['acao'] or '').lower())
        if familia in a.CATEGORIAS and ev.get('categoria') not in (None, a.CATEGORIAS[familia]):
            motivos.append('acao')
        pedida, vista = (t['acao'] or '').lower(), str(ev.get('acao') or '').lower().split('_')[0]
        if pedida[-1:].isdigit() and vista and vista != pedida.split('_')[0]:       # pediu Attack1: Attack2 não serve
            motivos.append('variante')
        if pedido.caso and x.get('parte') in pedido.caso.negativos.get(x['id'], '').split():
            motivos.append('negativo conhecido')
        if motivos:
            ruins.append(dict(id=x['id'], parte=x.get('parte'), motivos=motivos))
    return ruins


def _funcao(x):
    """Função declarada pelo motor; sem ela, o nome da peça sem lado nem número."""
    nome = re.sub(r'^[lrc]_|[\d_]+', '', (x.get('parte') or '').lower())
    return x.get('familia') or x.get('implementacao'), x.get('funcao') or nome


def medir(pedido, resposta, k):
    candidatos = resposta['candidatos'][:k]
    item = a._item(pedido.texto, resposta, k, pedido.alvos, pedido.caso)
    n = len(candidatos)
    item.update(nome=pedido.nome, grupo=pedido.grupo, familia=pedido.familia, fase=pedido.fase, funcao=pedido.funcao,
                tipo=pedido.tipo, estado=resposta.get('estado'),
                positivos=sorted({j['id'] for j in item['julgamentos'] if j['rotulo'] == 'positivo'}),
                diversidade_campeao=len({x['id'].split('/')[0] for x in candidatos}) / n if n else None,
                diversidade_familia=len({_funcao(x) for x in candidatos}) / n if n else None,
                violacoes=violacoes(pedido, candidatos))
    for j in item['julgamentos']:           # peça conhecida, função não provada: nem positivo, nem negativo, nem desconhecida
        if j['rotulo'] == 'desconhecido' and j.get('parte') in pedido.comprovadas.get(j['id'], '').split():
            j['rotulo'] = 'funcao_nao_comprovada'
    item['funcao_nao_comprovada'] = sum(j['rotulo'] == 'funcao_nao_comprovada' for j in item['julgamentos'])
    return item


def resumir(itens):
    def media(campo):
        v = [x[campo] for x in itens if x[campo] is not None]
        return sum(v) / len(v) if v else None

    r = a._resumo(itens) if itens else {}
    r.update(diversidade_campeao=media('diversidade_campeao'), diversidade_familia=media('diversidade_familia'),
             violacoes=sum(len(x['violacoes']) for x in itens),
             ms_mediana=statistics.median(x['ms'] for x in itens) if itens else None)
    return r


def resumos(itens):
    cortes = {g: resumir([x for x in itens if x['grupo'] == g]) for g in ('piloto', 'controle', 'reserva')}
    for campo in ('familia', 'fase', 'funcao', 'tipo'):
        cortes['por_' + campo] = {v: resumir([x for x in itens if x['grupo'] == 'reserva' and x[campo] == v])
                                  for v in sorted({x[campo] for x in itens if x['grupo'] == 'reserva' and x[campo]})}
    fora = [x for x in itens if x['grupo'] == 'independente']
    cortes['independente'] = resumir(fora)
    for campo in ('familia', 'fase'):
        cortes['independente_por_' + campo] = {v: resumir([x for x in fora if x[campo] == v]) for v in sorted({x[campo] for x in fora})}
    return cortes


def contraste_de_cobertura(bracos):
    """Efeito do índice sobre o que foi julgado e devolvido (C-A e D-B), por grupo e por família independente."""
    def cortes(itens):
        r = {g: [x for x in itens if x['grupo'] == g] for g in ('piloto', 'controle', 'reserva', 'independente')}
        r.update({'independente ' + f: [x for x in r['independente'] if x['familia'] == f] for f in INDEPENDENTES})
        return r

    saida = {}
    for universo, v in bracos.items():
        for x, y in PARES_INDICE:
            antes, depois = cortes(v[x]), cortes(v[y])
            saida.setdefault(universo, {})[f'{y}-{x}'] = {
                g: {m: [p.get(m), q.get(m)] for m in ('cobertura', 'preenchimento', 'desconhecidos', 'retornados')}
                for g in antes if antes[g] and (p := resumir(antes[g])) and (q := resumir(depois[g]))}
    return saida


def comparar(antes, depois):
    """Ganhos e regressões consulta a consulta (depois - antes)."""
    b = {x['nome']: x for x in depois}
    r = []
    for x in antes:
        y = b[x['nome']]
        delta = {m: None if x[m] is None or y[m] is None else y[m] - x[m] for m in METRICAS}
        sinais = [delta[m] for m in ('rr', 'ndcg', 'recall', 'precisao_minima') if delta[m] is not None]
        perdidos = sorted(set(x['positivos']) - set(y['positivos']))
        efeito = ('regressão' if perdidos or any(v < -1e-12 for v in sinais) else
                  'ganho' if any(v > 1e-12 for v in sinais) else 'igual')
        r.append(dict(nome=x['nome'], grupo=x['grupo'], efeito=efeito, delta=delta, positivos_perdidos=perdidos,
                      positivos_ganhos=sorted(set(y['positivos']) - set(x['positivos'])),
                      entraram=[i for i in y['ids'] if i not in x['ids']], sairam=[i for i in x['ids'] if i not in y['ids']]))
    return r


def promover(bracos):
    """Critério fixado antes de medir. `bracos`: {universo: {A..D: [itens]}}. Na dúvida, mantém o anterior."""
    motivos, ganhou, ganhou_fora = [], False, False
    for universo in UNIVERSOS:
        for x, y in PARES:
            onde = f'{universo} {y} contra {x}'
            antes, depois = bracos.get(universo, {}).get(x), bracos.get(universo, {}).get(y)
            if not antes or not depois:
                motivos.append(f'inconclusivo: {onde} sem medidas')
                continue
            perdidos = [q['nome'] for q in comparar(antes, depois) if q['grupo'] == 'controle' and q['positivos_perdidos']]
            if perdidos:
                motivos.append(f'{onde}: perdeu positivo de controle exato em {perdidos}')
            rx, ry = resumir(antes), resumir(depois)
            if ry['violacoes']:
                motivos.append(f'{onde}: {ry["violacoes"]} violações de restrição')
            vx, vy = (resumir([q for q in v if q['grupo'] == 'reserva']) for v in (antes, depois))
            for m, p, q in ([('mrr da reserva', vx.get('mrr'), vy.get('mrr')), ('ndcg da reserva', vx.get('ndcg'), vy.get('ndcg')),
                             ('recall da reserva', vx.get('recall'), vy.get('recall')), ('preenchimento', rx.get('preenchimento'), ry.get('preenchimento'))]
                            + [(d, rx[d], ry[d]) for d in ('diversidade_campeao', 'diversidade_familia')]):
                if p is None or q is None:
                    motivos.append(f'inconclusivo: {onde} sem {m}')
                elif q < p - 1e-12:
                    motivos.append(f'{onde}: {m} caiu de {p:.4f} para {q:.4f}')
                elif q > p + 1e-12 and m in ('mrr da reserva', 'ndcg da reserva'):
                    ganhou = True
            fx, fy = ([q for q in v if q['grupo'] == 'independente'] for v in (antes, depois))
            medidas = {q['familia'] for q in fx if q['alvos']}
            if falta := sorted(set(INDEPENDENTES) - medidas):
                motivos.append(f'inconclusivo: {onde} sem as famílias independentes {falta}')
            if perdidos := [q['nome'] for q in comparar(fx, fy) if q['positivos_perdidos']]:
                motivos.append(f'{onde}: perdeu positivo independente em {perdidos}')
            for familia in sorted(medidas):
                p, q = (resumir([z for z in v if z['familia'] == familia]) for v in (fx, fy))
                for m in ('mrr', 'ndcg', 'recall', 'preenchimento'):
                    if p.get(m) is None or q.get(m) is None:
                        motivos.append(f'inconclusivo: {onde} sem {m} da família {familia}')
                    elif q[m] < p[m] - 1e-12:
                        motivos.append(f'{onde}: {m} da família {familia} caiu de {p[m]:.4f} para {q[m]:.4f}')
                    elif q[m] > p[m] + 1e-12 and m in ('mrr', 'ndcg'):
                        ganhou_fora = True
    if not ganhou_fora:
        motivos.append('inconclusivo: nenhum ganho estrito de MRR ou nDCG nas famílias independentes')
    if not ganhou:
        motivos.append('inconclusivo: nenhum ganho estrito de MRR ou nDCG na reserva')
    return dict(decisao='manter' if motivos else 'promover', motivos=motivos)


def _sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for bloco in iter(lambda: f.read(1 << 20), b''):
            h.update(bloco)
    return h.hexdigest()


def manifesto(p):
    return {nome: h for h, nome in (linha.split(maxsplit=1) for linha in p.read_text().splitlines() if linha.strip())}


def congelar(origem, destino, esperado=None):
    """Cópia consistente (mesmo com o índice em uso), sem escrever na origem. -> sha256 da cópia."""
    origem = Path(origem).resolve()
    if not origem.is_file():
        raise ValueError(f'índice ausente: {origem}')
    if esperado:
        if (h := _sha(origem)) != esperado:
            raise ValueError(f'índice congelado mudou: {origem} tem {h}, o manifesto diz {esperado}')
        shutil.copyfile(origem, destino)
    else:
        with closing(sqlite3.connect(origem.as_uri() + '?mode=ro', uri=True)) as de, \
                closing(sqlite3.connect(destino)) as para:
            de.backup(para)
    return _sha(destino)


def descrever(copia):
    """Versão de medidas predominante, todas as versões e as skins que o índice cobre."""
    with closing(sqlite3.connect(Path(copia).as_uri() + '?mode=ro', uri=True)) as db:
        versoes = dict(db.execute('''select substr(chave,1,instr(chave,':')),count(distinct id) from detalhe
                                     group by 1 order by 2 desc,1'''))
        if not versoes:
            raise ValueError(f'índice sem detalhes: {copia}')
        versao = next(iter(versoes))
        skins = {(ch, int(slot)) for ch, slot in
                 (r[0].split('/') for r in db.execute('select distinct id from detalhe where chave like ?', (versao + '%',)))}
        skins |= {(ch, int(slot)) for ch, slot in db.execute('select distinct ch,skin from elos')}
        acoes = {(*_skin(ref), c._categoria(acao.lower())) for ref, acao in
                 db.execute("select id,acao from detalhe where chave like ? and acao<>''", (versao + '%',))}
        acoes |= {(ch, int(slot), cat) for ch, slot, cat in db.execute('select ch,skin,categoria from elos')}
        acervos = sorted(n for n, in db.execute("select name from sqlite_master where type='table'")
                         if n.startswith(('mov_', 'forma_', 'acvfx_')))
    return dict(versao=versao, versoes=versoes, skins=skins, acoes=acoes, acervos=acervos)


def _par(x):
    """(skin, categoria de ação) de uma leitura do índice; None quando não depende de ação."""
    if len(x) < 6 or x[5] not in ('SKL/SKN', 'cadeias', 'mov_medidas'):
        return None
    cat = c._categoria((x[4].get('acao') or x[4].get('categoria') or '').lower())
    return (x[0], int(x[1]), cat) if cat else None


@contextmanager
def abrir_com(copia, versao, universo=None, observar=None, acoes=None):
    """Faz o motor ler `copia` como idx. Com `universo`, só entram as skins dele; com `acoes`, só essas ações delas.
    `observar=(skins, fora, acoes)`: sem restringir, anota em `fora` cada skin ou ação lida fora do universo comum."""
    itens = c._itens

    def indice(db):
        db.execute('attach database ? as idx', (Path(copia).as_uri() + '?mode=ro',))
        return db.execute("select valor from meta where chave='patch'").fetchone()[0]

    def restritos(*args, **kw):
        return (x for x in itens(*args, **kw) if (x[0], int(x[1])) in universo
                and (acoes is None or (par := _par(x)) is None or par in acoes))

    def observados(*args, **kw):
        skins, fora, comuns = observar
        for x in itens(*args, **kw):
            if (x[0], int(x[1])) not in skins:
                fora.add((x[0], int(x[1])))
            if (par := _par(x)) and par not in comuns:
                fora.add(par)
            yield x

    def limpar():
        if calibrar := getattr(c, '_calibrar', None):
            getattr(calibrar, 'cache_clear', lambda: None)()

    limpar()
    try:
        with patch.object(c, '_indice', indice), patch.object(c, '_versao', lambda: versao), \
                patch.object(c, '_itens', restritos if universo is not None else observados if observar else itens):
            yield
    finally:
        limpar()


def _skin(ref):
    ch, slot = ref.split('/')
    return ch, int(slot)


def rodar(lista, ranking, k, repeticoes, universo=None):
    aceita = inspect.signature(c.buscar).parameters
    itens = []
    for p in lista:
        extra = dict(objetivo=p.objetivo) if 'objetivo' in aceita else {}
        respostas = [c.buscar(p.texto, top=k, enriquecido=True, ranking=ranking, **p.filtros, **extra)
                     for _ in range(repeticoes)]
        ids = [[(x['id'], x.get('parte')) for x in r['candidatos']] for r in respostas]
        if any(v != ids[0] for v in ids):
            raise ValueError(f'ranking instável entre repetições: {p.nome}')
        r = respostas[0] | dict(ms=statistics.median(x['ms'] for x in respostas))
        if universo is not None:
            r['candidatos'] = [x for x in r['candidatos'] if _skin(x['id']) in universo]
        itens.append(medir(p, r, k))
    return itens


def avaliar(ampliado, atual=ANTES / 'indice.sqlite', destino=DESTINO, k=8, repeticoes=1, lista=None):
    parametros = inspect.signature(c.buscar).parameters
    if 'ranking' not in parametros:
        raise ValueError('catalogo.buscar ainda não aceita ranking=atual|novo')
    lista = pedidos() if lista is None else lista
    atual, ampliado, destino = Path(atual).resolve(), Path(ampliado).resolve(), Path(destino)
    congelados = manifesto(ANTES / 'manifesto.sha256') if atual == (ANTES / 'indice.sqlite').resolve() else {}
    esperado = next((h for n, h in congelados.items() if n.endswith('antes/indice.sqlite')), None)
    if congelados and not esperado:
        raise ValueError('manifesto sem o hash do índice congelado')
    with tempfile.TemporaryDirectory() as pasta:
        copias = {n: Path(pasta).resolve() / f'{n}.sqlite' for n in ('atual', 'ampliado')}
        precisa = sum(p.stat().st_size for p in (atual, ampliado) if p.is_file())
        if (livre := shutil.disk_usage(pasta).free) < 1.1 * precisa:
            raise ValueError(f'disco sem espaço para as cópias: {precisa / 1e9:.1f} GB de índices, {livre / 1e9:.1f} GB livres')
        hashes = dict(atual=congelar(atual, copias['atual'], esperado), ampliado=congelar(ampliado, copias['ampliado']))
        info = {n: descrever(p) for n, p in copias.items()}
        universo = info['atual']['skins'] & info['ampliado']['skins']
        acoes = info['atual']['acoes'] & info['ampliado']['acoes']
        destino.mkdir(parents=True, exist_ok=True)
        (destino / 'criterio.json').write_text(json.dumps(CRITERIO, ensure_ascii=False, indent=1), encoding='utf8')   # antes de medir
        bracos, cobertura, reaproveitados = {u: {} for u in UNIVERSOS}, {}, []
        for braco, (indice, ranking) in BRACOS.items():
            fora = set()
            with abrir_com(copias[indice], info[indice]['versao'], observar=(universo, fora, acoes)):
                livre_ = bracos['livre'][braco] = rodar(lista, ranking, k, repeticoes)
                cobertura[braco] = c.cobertura(True)
            if info[indice]['skins'] <= universo and info[indice]['acoes'] <= acoes and not fora and all(_skin(i) in universo for q in livre_ for i in q['ids']):
                bracos['constante'][braco] = livre_
                reaproveitados.append(braco)
                continue
            with abrir_com(copias[indice], info[indice]['versao'], universo, acoes=acoes):
                bracos['constante'][braco] = rodar(lista, ranking, k, repeticoes, universo)
        mudou = [n for n, p in copias.items() if _sha(p) != hashes[n]]
        if mudou:
            raise ValueError(f'a avaliação escreveu nas cópias: {mudou}')
    decisao = promover(bracos)
    if not esperado or info['atual']['acervos']:
        decisao = dict(decisao='manter', motivos=decisao['motivos'] + [
            'inconclusivo: o braço A não está no índice congelado do manifesto' if not esperado else
            f"inconclusivo: o índice congelado tem acervos integrais {info['atual']['acervos']}"])
    diagnostico = dict(
        k=k, repeticoes=repeticoes, bracos_definidos=BRACOS, sha256=hashes, constante_reaproveitada=reaproveitados,
        criterio=CRITERIO, atual_congelado=bool(esperado), contraste_cobertura=contraste_de_cobertura(bracos),
        indices={n: dict(origem=str(p), versao=info[n]['versao'], versoes=info[n]['versoes'], skins=len(info[n]['skins']),
                        acoes=len(info[n]['acoes']), acervos=info[n]['acervos'])
                 for n, p in (('atual', atual), ('ampliado', ampliado))},
        universo=dict(constante=len(universo), acoes_constantes=len(acoes), **{f'so_{n}': sorted(f'{ch}/{s}' for ch, s in info[n]['skins'] - universo)
                                                  for n in info}),
        cobertura=cobertura, decisao=decisao, itens=bracos,
        comparacoes={u: {f'{y}-{x}': comparar(bracos[u][x], bracos[u][y]) for x, y in PARES + PARES_INDICE}
                     for u in UNIVERSOS})
    resumo = dict(decisao=decisao, criterio=CRITERIO, contraste_cobertura=diagnostico['contraste_cobertura'], bracos={u: {b: resumos(v) for b, v in bracos[u].items()} for u in UNIVERSOS},
                  efeitos={u: {par: {e: [q['nome'] for q in qs if q['efeito'] == e] for e in ('ganho', 'regressão')}
                               for par, qs in v.items()} for u, v in diagnostico['comparacoes'].items()})
    for nome, dados in (('diagnostico.json', diagnostico), ('resumo.json', resumo)):
        (destino / nome).write_text(json.dumps(dados, ensure_ascii=False, indent=1, allow_nan=False), encoding='utf8')
    return resumo


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument('--ampliado', required=True)
    args.add_argument('--atual', default=ANTES / 'indice.sqlite')
    args.add_argument('--destino', default=DESTINO)
    args.add_argument('--k', type=int, default=8)
    args.add_argument('--repeticoes', type=int, default=1)
    v = args.parse_args()
    r = avaliar(v.ampliado, v.atual, v.destino, v.k, v.repeticoes)
    print(json.dumps(r['decisao'], ensure_ascii=False, indent=1))
    print(Path(v.destino).resolve())
