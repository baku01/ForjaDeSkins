"""Registro único das verificações de uma entrega, em três provas que não se compensam: pedido, qualidade e regressao.

  investigar            consulta o catálogo de comparação ANTES da edição
  investigar --conclui  congela o PLANO (falas, critérios, ação completa, lista de verificações esperadas) e a PARTIDA (hash de cada arquivo e séries)
  validar               compara os hashes, mede a ação dos pedidos e grava `trabalho/integral.json` com os números brutos
  portão                refaz pelo disco o catálogo e cada estado. O que está escrito como resultado não vale por si

Quem olha todo quadro de todo clipe é a varredura (`forja/varredura.py`), com a régua medida nas skins da Riot. Aqui ficam as poucas medidas que ela não tem, só na ação dos pedidos,
e só do que é ruim em si. Estar longe da original não é defeito: numa skin de corpo e golpes novos tudo está, e a lista de antes cobrava 1.093 respostas por um pedido só.

Cada série é comparada com a de MESMA propriedade, região, lado e variante. Respostas possíveis para um número:
  passou de um limite com fonte e o original não faz igual   reprovado. Só um exagero que o dono pediu, com referência, alcance e teto, libera
  destoa do original bem além do que se nota, sem norma      inconclusivo: corrige, ou demonstra que é escolha (critério do pedido, exagero do dono, piora aceita por escrito). O olho não libera, nem se já vinha da partida
  destoa pouco; ou passa do limite e o original faz igual    inconclusivo: só o revisor independente fecha, olhando. Nunca vira aviso
  número que outra versão tinha e esta não                   inconclusivo ou nao_executado, sem saída além de medir. Leitura visual não supre número

O portão roda sem renderizador. NÃO prova que ficou bonito, que o revisor abriu a imagem, nem que o jogo mostra igual.
"""
import hashlib
import json
import math
import os
import re
import tempfile
from fnmatch import fnmatch
from pathlib import Path
from . import validacao_proporcoes as proporcoes
from .assinaturas import conferencia, digest
from .projeto import curto, curtos, no_disco

RAIZ = Path(__file__).resolve().parents[1]
ESQUEMA, REGISTRO = 1, 4                            # formato dos arquivos; versão da lista de verificações abaixo
PROVAS = ('pedido', 'qualidade', 'regressao')
ESTADOS = ('aprovado', 'reprovado', 'inconclusivo', 'nao_executado', 'nao_aplicavel')
NOTAVEL = 1.5                                       # vezes a folga: daqui em diante destoar exige demonstração, o mesmo corte de `investiga.pioras`
RIOT = 1.15                                         # até aqui o original "faz igual": a folga de `conferir` e de `investiga.pioras`
SEM_PROGRESSO = 3                                   # versões seguidas sem melhorar antes de exigir outra causa
BLOB, PASTA = 'trabalho/integral.json', '.investigacao/integral'
PASSA = re.compile(r'^(.+?)_to_?(idle|run_?fast|run|haste)$')
PARADO = re.compile(r':(idle1?|run)$')
REF = re.compile(r'[a-z0-9_]+/\d+')
DURA = 4                                            # quadros a 30 por segundo: menos que isso na frente do rosto não se lê

_NOTA = ('forja/funcional.py', 'NOTA = dict(graus=8., razao=.05, ms=50.,')      # o que já se nota
_COR = ('base/COR.md', 'difere mais de 10 de L do chão')


def _v(dimensao, dados, unidade, conta, folga, fonte, metodo, limite=None, ausente='', leitura='', limites=''):
    return dict(dimensao=dimensao, dados=tuple(dados), unidade=unidade, conta=conta, folga=folga, fonte=fonte, metodo=metodo, limite=limite, ausente=ausente, leitura=leitura, limites=limites)


# Sem `limite` não há norma: destoar do original além de `folga` pede investigação.
# ausente: lacuna de `medir` que prova que a peça não existe. leitura: lacuna que prova que a peça existe e não tem medidor.
_SEM_JUNTA = r'juntas não reconhecidas|sem coluna ligando|sem aceleração nem descontinuidade'
SERIES = dict(
    giro=_v('rig', ['passo_de_rotacao'], 'graus/quadro', 'max', 8., ('forja/integral_medidas.py', 'limite=_limite(90.,'), 'maior giro local de um osso visível entre quadros vizinhos', 90., ausente='clipe curto demais para passo_de_rotacao'),
    tronco=_v('geometria', ['tronco_comprimento'], 'razao', 'desvio', .05, _NOTA, 'maior desvio do comprimento de repouso, para mais ou para menos', ausente=_SEM_JUNTA),
    tronco_fim=_v('geometria', ['tronco_comprimento'], 'razao', 'residuo', .05, _NOTA, 'desvio que sobra na mediana do último oitavo', ausente=_SEM_JUNTA),
    empunhadura_distancia=_v('contatos', ['empunhadura_distancia'], 'cm', 'max', 1.5, ('forja/integral_medidas.py', 'pele da mão encostada na arma'), 'menor distância entre a pele da mão e a arma, no pior quadro',
                   ausente=r'empunhadura: nenhuma arma visível|mas mão nenhuma encosta nela', limites='arremesso também aparece'),
    rosto=_v('leitura', ['rosto_muda'], 'dE', 'dura', 12.5, ('base/COR.md', 'Até a cor mais parecida do corpo: 12,5'), f'quanto o efeito muda a cor do rosto (CIEDE2000, percentil 90 dos pixels) por {DURA} quadros seguidos: a arma que passa na frente dele no golpe não o esconde', ausente=r'rosto: (sem cabeça|sem grafo|nenhum efeito)',
             leitura='rosto: não aparece', limites='prévia sem bloom, luz do mapa nem material'),
)
# Sem medidor nem norma: só o revisor independente fecha. `muda`: tipos de arquivo que tornam a leitura necessária; None = toda ação do plano.
LEITURAS = dict(
    movimento=dict(dimensao='movimento', muda=None, metodo='poses, peso, ritmo, arcos, expressão e as curvas sem norma, na ação inteira em velocidade normal'),
    superficie=dict(dimensao='superficie', muda=('malha', 'textura', 'definição da skin'), metodo='textura, UV, normais e material de perto e na câmera do jogo'),
    pesos=dict(dimensao='pesos', muda=('malha', 'esqueleto'), metodo='pele nas juntas nas poses extremas: rasgo, degrau, perda de volume'),
    vfx=dict(dimensao='vfx', muda=('definição da skin', 'efeito ou recurso', 'grafo de animação'), metodo='forma, leitura e tempo de cada efeito alterado, com o corpo'),
)
PEDE = dict(movimento=(), efeito=('definição da skin', 'efeito ou recurso', 'grafo de animação', 'textura'), cor=('textura', 'definição da skin'), forma=('malha', 'textura'), mostrar=(), geral=())
# Onde um valor pode faltar por definição (`integral_medidas`). Fora daqui, quadro sem número é série incompleta.
_PONTAS = {'passo_de_rotacao': 1}                   # quadros sem derivada no começo
_ESCONDE = set()                                    # peça apagada: só vale se o original apaga na mesma fase
_APAGADO = {'rosto_muda', 'empunhadura_distancia'}  # sem efeito aceso não há o que mudar no rosto; arma fora de cena não se segura, e quem diz que ela sumiu é a varredura
# Partes que uma fala cita e os nomes de osso ou submesh que as cobrem.
_PARTES = dict(
    rosto=(r'\brostos?\b|\bfaces?\b|express|\bolh(o|os|ar)\b|\bboca|sobrancelh|queixo|m[áa]scara|sorris', r'face|rosto|head|cabe[cç]a|jaw|eye|mouth|brow|mask'),
    cabeca=(r'cabe[çc]a|\bhead\b', r'head|cabe[cç]a|rosto|face'), pescoco=(r'pesco[çc]o|\bneck\b', r'neck|pesco[cç]o'),
    mao=(r'\bm[ãa]os?\b|garra|\bhands?\b', r'hand|claw|finger|garra|m[ãa]o(?![a-z])'), braco=(r'bra[çc]o|cotovelo|ombro|\barms?\b|shoulder', r'arm(?!o)|elbow|shoulder|clavicle|bra[cç]o|ombro'),
    pe=(r'\bp[ée]s?\b|\bfoot\b|\bfeet\b', r'foot|toe|(?<![a-z])p[eé](?![a-z])'), perna=(r'\bpernas?\b|joelho|coxa|canela|passada|\blegs?\b|knee', r'leg|knee|hip(?!s)|thigh|calf|perna|joelho|coxa'),
    tronco=(r'tronco|lombo|costas|coluna|dors[ao]|quadril|bacia|peito|cintura|torso|spine|chest', r'spine|chest|pelvis|torso|waist|tronco|peito'),
    soltas=(r'tent[áa]cul|\bcapa\b|saia|cabel|cauda|\basas?\b|faixa|\bpano|l[íi]ngua|manto|mecha|cape\b|skirt|\bhair|\btail|\bwings?\b', r'tent|cape|capa|skirt|saia|hair|cabel|tail|cauda|wing|asa|cloth|tongue'))
_PROPS = {p for r in SERIES.values() for p in r['dados']}
_COM_OSSO = {'passo_de_rotacao'}                    # o medidor diz o osso do pior de cada quadro: sem ele, "um osso girou" não leva a lugar nenhum
# Cada verificação como se diz a quem nunca viu a ferramenta. O nome técnico fica na evidência e no começo da linha.
_FALA = dict(giro='maior giro de um osso de um quadro para o outro', tronco='comprimento do tronco fora do repouso', tronco_fim='comprimento do tronco que não volta no fim', empunhadura_distancia='distância da mão até a arma',
             rosto='quanto o efeito muda a cor do rosto')
# Distorção da pintura: só se mede e só se cobra onde a conclusão fixou um limite. Mais alto é sempre pior; razão 1 e 0 grau são iguais ao repouso (em `texel`, 1 é o pixel quadrado na pele).
PINTURA = dict(estica='razao', comprime='razao', anisotropia='razao', eixo_u='razao', eixo_v='razao', cisalha='graus', texel='razao')
LADOS = dict(esquerdo='l', direito='r', centro='c')
_FOLGA = dict(razao=.05, graus=8.)                  # `funcional.NOTA`: o que já se nota, para dizer que piorou
_DA_PINTURA = {f'pintura_{m}{x}' for m in PINTURA for x in ('', '_sem_numero')}
_PROPS |= _DA_PINTURA
_ESCONDE |= _DA_PINTURA


class Falta(ValueError):
    """O dado não sustenta resposta nenhuma."""


# ------------------------------------------------------------------ identidade e arquivos
def sha(f):
    return digest(f).hex()[:16]


def selo(x):
    return hashlib.sha256(json.dumps(x, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def ler(f):
    f = Path(f)
    return json.loads(f.read_text(encoding='utf8')) if f.is_file() else None


def trocar(f, texto):
    """Grava num temporário só deste processo, na mesma pasta, e troca de uma vez: quem lê vê o arquivo velho ou o novo, nunca a metade. -> hash do que foi gravado"""
    f, dados = Path(f), texto.encode()
    f.parent.mkdir(parents=True, exist_ok=True)
    n, tmp = tempfile.mkstemp(prefix=f'.{f.name}.{os.getpid()}.', suffix='.tmp', dir=f.parent)
    try:
        with os.fdopen(n, 'wb') as saida:
            saida.write(dados)
        os.replace(tmp, f)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return hashlib.sha256(dados).hexdigest()[:16]


def gravar(f, x):
    return trocar(f, json.dumps(x, ensure_ascii=False, separators=(',', ':'), allow_nan=False))


def achar_clipe(c, chaves):
    """A chave 'modelo:clipe' de `chaves` para um nome dito de qualquer jeito: curto, com campeão e slot, com ou sem modelo. None se não há."""
    m, _, n = str(c).rpartition(':')
    por = {k.lower(): k for k in chaves}
    return next((por[k] for x in (n, curto(n)) if (k := f'{m or "principal"}:{x}'.lower()) in por), None)


def _abre(p, original=False):
    """abre(rel) da versão exportada, com o original no que ela não trocou, como em `manifesto`."""
    p = Path(p)
    return lambda rel: f if not original and (f := p / 'trabalho/pacote' / no_disco(rel)).is_file() else p / 'original' / no_disco(rel)


def manifesto(p, original=False):
    """{caminho no disco (`no_disco`): hash} da versão exportada (o pacote por cima do original) ou só do original."""
    r = {}
    for raiz in (p / 'original', *(() if original else (p / 'trabalho/pacote',))):
        for f in sorted(raiz.rglob('*')):
            if f.is_file() and not f.name.startswith('.'):
                r[f.relative_to(raiz).as_posix().lower()] = f
    return {k: sha(f) for k, f in r.items()}


def modelos(cfg, de_fora=None):
    """{modelo: {papel: caminho}} do skin.toml. `texturas` vem como lista, e também `de_fora`, a resposta de `tocados`."""
    return {m: {k: str(v[k]).lower() for k in ('skl', 'skn', 'bin', 'bin_anim', 'animacoes') if v.get(k)}
            | dict(texturas=sorted({str(t).lower() for t in (v.get('texturas') or {}).values()})) | (dict(de_fora=de_fora[m]) if (de_fora or {}).get(m) else {}) for m, v in (cfg.get('modelo') or {}).items()}


def tocados(p, cfg, original=False):
    """{modelo: [.anm que o grafo da versão toca de fora da pasta de animações da skin]}, quase sempre os da skin base. Sem eles o portão aprovava sem olhar o que o jogo mostra."""
    from . import grafo                                                     # abrir o BIN precisa de numpy; o resto do portão, não
    from .projeto import Projeto
    proj, r = Projeto(p, leitura=True), {}
    for m, x in modelos(cfg).items():
        if L := sorted(c for c in grafo.tocados(proj, m, original) if x.get('animacoes') and c.rpartition('/')[0] != x['animacoes']):
            r[m] = L
    return r


def clipes(mapa, arquivos):
    """{modelo:clipe curto: caminho do .anm} do que existe em `arquivos`: os da pasta de animações e os que o grafo busca fora dela."""
    r = {}
    for m, x in mapa.items():
        if x.get('animacoes'):
            L = [rel for rel in sorted(arquivos) if rel.endswith('.anm') and rel.rpartition('/')[0] == x['animacoes']]
            r |= {f'{m}:{n}': rel for rel, n in curtos([*L, *(rel for rel in x.get('de_fora', ()) if rel in arquivos)]).items()}
    return r


# ------------------------------------------------------------------ catálogo: toda comparação resolve por aqui
def consultar(p, ids=()):
    """Registro da base local para o campeão e slot do projeto e para as referências externas. Sem ele, `inconclusivo` com o motivo; nunca um substituto calado."""
    ids = tuple(sorted(set(ids)))
    def nada(motivo):
        return dict(estado='inconclusivo', motivo=motivo, versao=None, patch=None, registros=[], assinatura=None, ids=list(ids))
    try:
        from . import catalogo_comparacao
    except ImportError as x:
        return nada(f'catálogo de comparação indisponível: {x}')
    try:
        r = catalogo_comparacao.consultar(Path(p), ids=ids)
    except (OSError, ValueError, KeyError, SystemExit) as x:
        return nada(f'consulta ao catálogo falhou: {type(x).__name__}: {x}')
    if not isinstance(r, dict) or not {'estado', 'motivo', 'versao', 'patch', 'registros', 'assinatura'} <= r.keys():
        return nada('resposta do catálogo fora do contrato')
    if r['estado'] == 'ok' and not (r['registros'] and r['assinatura'] and r['versao']):
        return nada('o catálogo respondeu ok sem registro, versão ou assinatura')
    return dict(json.loads(json.dumps(r)), ids=list(ids))


def reconferir(p, guardado):
    """-> (estado, motivo) da consulta congelada contra a base de agora."""
    if not guardado:
        return 'inconclusivo', 'nenhuma consulta ao catálogo antes da edição. Repita a investigação'
    if guardado['estado'] != 'ok':
        return 'inconclusivo', f'na investigação: {guardado["motivo"]}. Repita quando o catálogo responder'
    r = consultar(p, guardado['ids'])
    if r['estado'] != 'ok':
        return 'inconclusivo', r['motivo']
    return ('aprovado', f'base {r["versao"]}, patch {r["patch"]}, assinatura {str(r["assinatura"])[:16]}') if r['assinatura'] == guardado['assinatura'] else ('inconclusivo', 'o registro do catálogo mudou desde a investigação. Repita a investigação')


def versoes(planos, partidas, aprovados, original, agora, m):
    """Catálogo das versões comparadas: {nome: {papel, origem, versao, manifesto, evidencia}}. Só índice e hashes, sem cópia dos dados."""
    r = dict(original=dict(papel='original', origem='original/', versao=selo(original), manifesto=selo(original), evidencia=BLOB),
             exportacao=dict(papel='exportacao', origem='trabalho/pacote/', versao=m, manifesto=selo(agora), evidencia=BLOB))
    for z, q in zip(planos, partidas):
        r[f'partida:{z["id"]}'] = dict(papel='partida', origem=q['origem'], versao=q['marca'], manifesto=selo(q['manifesto']), evidencia=z['partida'])
    for a in aprovados:
        r[f'aprovado:{a["id"]}'] = dict(papel='ultima_aprovada', origem=a.get('origem'), versao=a.get('marca'), manifesto=a.get('manifesto'), evidencia=a.get('evidencia'))
    return r


# ------------------------------------------------------------------ séries
def _prefixo(chave):
    return chave.removeprefix('principal:')


def normalizar(r):
    """Confere o contrato de `integral_medidas.medir`, põe clipe, lado e unidade numa forma só e guarda só o que o registro usa. Contrato quebrado é exceção."""
    if not isinstance(r, dict) or not isinstance(r.get('series'), list) or not isinstance(r.get('lacunas'), list) or not isinstance(r.get('dependencias'), dict):
        raise ValueError('medir devolve um dict com series (lista), lacunas (lista) e dependencias (dict)')
    def chave(c):
        m, _, n = str(c).rpartition(':')
        return f'{m or "principal"}:{n}'                                    # o nome já vem curto: cortar de novo juntava attack1_to_run com run
    S, vistos = [], set()
    for s in r['series']:
        falta = [k for k in ('propriedade', 'regiao', 'lado', 'clipe', 'variante', 'unidade', 'valores', 'fps', 'metodo') if k not in s]
        if falta:
            raise ValueError(f'série {s.get("propriedade")!r} sem {", ".join(falta)}')
        k = tuple(s[x] for x in ('propriedade', 'regiao', 'lado', 'clipe', 'variante'))
        if k in vistos:
            raise ValueError(f'série repetida: {k}')
        vistos.add(k)
        mudo = f'{s["propriedade"]} ({s["regiao"]}, {s["lado"]}): nenhum quadro mensurável'
        if s['propriedade'] in _PROPS and f'{s["clipe"]}: {mudo}' not in r['lacunas']:                    # o medidor disse que não há número: valor de outra origem não entra
            S.append({x: s[x] for x in ('propriedade', 'regiao', 'lado', 'variante', 'valores', 'fps')} | dict(clipe=chave(s['clipe']), unidade=str(s['unidade']).lower()) | ({'osso': list(s['osso'])} if s['propriedade'] in _COM_OSSO and s.get('osso') else {}))
    d = r['dependencias']
    return dict(series=S, lacunas=[str(x) for x in r['lacunas']], arquivos={no_disco(k.lower()): v['sha256'][:16] for k, v in d.get('arquivos', {}).items()},
                clipes={chave(k): dict(quadros=v['quadros'], variantes={x['variante']: x['fps'] for x in v.get('variantes', [])}) for k, v in d.get('clipes', {}).items()})


def juntar(L):
    r = dict(series=[], lacunas=[], arquivos={}, clipes={})
    for x in L:
        r['series'] += x['series']
        r['lacunas'] += [y for y in x['lacunas'] if y not in r['lacunas']]
        r['arquivos'] |= x['arquivos']
        r['clipes'] |= x['clipes']
    return r


def recortar(dados, C):
    """Só os clipes de C, para guardar com uma aprovação."""
    pre = tuple(_prefixo(c) + ':' for c in C)
    return dados | dict(series=[s for s in dados['series'] if s['clipe'] in C], clipes={c: v for c, v in dados['clipes'].items() if c in C}, lacunas=[x for x in dados['lacunas'] if x.startswith(pre)])


def _numero(s, r):
    """(valor, quadro) de uma série, ou None se ela não tem o que responder. Valor maior é sempre mais longe do repouso ou da continuidade."""
    v, fps = s['valores'], s['fps']
    certo = lambda x: type(x) in (int, float) and math.isfinite(x)
    if s['unidade'] != r['unidade'].lower():
        raise Falta(f'{s["propriedade"]} em {s["unidade"]}, o registro espera {r["unidade"]}')
    if not certo(fps) or fps <= 0 or not isinstance(v, list) or any(x is not None and not certo(x) for x in v):
        raise Falta(f'{s["propriedade"]}: relógio ou valor inválido')
    if r['conta'] == 'residuo':
        fim = sorted(x for x in v[-max(2, len(v) // 8):] if x is not None)
        n = len(fim)
        return (abs((fim[(n - 1) // 2] + fim[n // 2]) / 2 - 1), len(v) - 1) if n else None
    return max(((x, q) for q, x in enumerate(_curva(s, r)) if x is not None), default=None)


def _curva(s, r):
    """O que a conta mede em cada quadro, None onde não há número."""
    v = s['valores']
    if r['conta'] == 'dura':                                                # em cada quadro, o menor dos últimos: só cresce o que ficou
        n = max(1, round(DURA * s['fps'] / 30))
        return [None if q + 1 < min(n, len(v)) or None in (w := v[max(0, q + 1 - n):q + 1]) else min(w) for q in range(len(v))]
    faz = (lambda x: abs(x - 1)) if r['conta'] in ('desvio', 'residuo') else (lambda x: x)
    return [None if x is None else faz(x) for x in v]


def _trecho(s, r, q, limiar):
    """[primeiro, último] quadro seguido em que a curva passa de `limiar`, em volta do pico `q`. No resíduo, o trecho que chega ao fim."""
    acima = [x is not None and x > limiar + 1e-9 for x in _curva(s, r)]
    if r['conta'] == 'residuo':
        q = next((i for i in range(len(acima) - 1, len(acima) - 1 - max(2, len(acima) // 8), -1) if i >= 0 and acima[i]), q)
    if not acima[q]:
        return None
    a = b = q
    while a and acima[a - 1]:
        a -= 1
    while b < len(acima) - 1 and acima[b + 1]:
        b += 1
    return [a, b]


def _quando(x):
    """' no quadro 30 (quadros 16 a 45)': o pico e o trecho seguido em volta dele."""
    if x['quadro'] is None:
        return ''
    return f' no quadro {x["quadro"]}' + (f' (quadros {x["quadros"][0]} a {x["quadros"][1]})' if x['quadros'] and x['quadros'][0] != x['quadros'][1] else '')


def _piores(L):
    """A pior série de cada propriedade e lado, de uma lista já em ordem de gravidade."""
    r = {}
    for x in L:
        r.setdefault((x['propriedade'], x['lado']), x)
    return list(r.values())


def _demais(L, valor, r):
    """O que segue a primeira no motivo: a pior das outras propriedades e lados, e quantas medidas ficaram sem citar."""
    P = _piores(L)[1:4]
    n = len(L) - 1 - len(P)
    return ''.join(f'; {x["lugar"] or x["serie"]}: {_num(r, x[valor])}{_quando(x)}' for x in P) + (f', e mais {n} medida{"s" if n > 1 else ""}' if n else '')


def _num(r, v):
    """O número com a unidade que se lê: razão é quanto se afasta do tamanho de repouso."""
    return f'{v * 100:.3g}%' if r['unidade'] == 'razao' else f'{v:.3g} ' + {'dE': 'de diferença de cor', 'graus/quadro': 'graus'}.get(r['unidade'], r['unidade'])


def _lugar(k, dados, s=None, q=None):
    """Onde a medida está, por extenso: o osso do pior quadro ou a mão e a arma. O código da variante só aparece quando o clipe tem mais de uma."""
    _, regiao, lado, variante = k
    tipo, _, alvo = regiao.partition(':')
    ossos = (s or {}).get('osso') or []
    onde = f'{dict(l="mão esquerda", r="mão direita").get(lado, "mão")}, arma em {alvo}' if tipo.startswith('arma') else f'osso {ossos[q]}' if q is not None and q < len(ossos) and ossos[q] else ''
    varias = len({z[3] for z in dados if z[:3] == k[:3]}) > 1
    return ', '.join(filter(None, (onde, f'variante {variante}' if varias else '')))


def _frase(nome, lugar):
    return ', '.join(filter(None, (_FALA[nome], lugar)))


def _quem(base):
    tipo, _, i = str(base).partition(':')
    return {'partida': f'a versão de partida do pedido {i}', 'aprovado': f'a versão aprovada em {i}'}.get(tipo, str(base))


def _pega(s):
    """A mão segura mesmo esta arma: encostada em metade dos quadros. Arma que só passa perto da outra mão não é pega. Vale para tudo o que não é empunhadura."""
    v = sorted(x for x in s['valores'] if x is not None) if s['propriedade'] == 'empunhadura_distancia' else [0]
    return bool(v) and v[len(v) // 2] <= 2


def _devidas(chave, agora, antes, r, T):
    """As séries que outra versão mede e esta não, e que ela deve. Arma que saiu de cena não deve nada aqui: a varredura cobra a peça que some. Arma à vista com a mão longe o clipe inteiro é mão solta."""
    longe = lambda k: f'{_prefixo(chave)}: arma {k[1].partition(":")[2]}: a mão {k[2]} fica a mais de 15 cm dela o clipe inteiro' in agora['lacunas']
    S = _series(antes, chave)
    return [k for k, z in tabela(antes, chave, r).items() if z is not None and T.get(k) is None and (k[0] != 'empunhadura_distancia' or longe(k) and _pega(S[k]))]


def tabela(dados, chave, r):
    """{(propriedade, regiao, lado, variante): (valor, quadro) ou None}: nada se agrega antes de comparar."""
    return {k: _numero(s, r) for k, s in _series(dados, chave).items() if k[0] in r['dados']}


def _par(O, k):
    """O número do original para esta série. Variante criada pela skin compara com a única que o original tem do mesmo clipe; com mais de uma, fica sem par."""
    z = _igual(O, k)
    return z and z[0]


def _igual(O, k):
    L = [O[k]] if k in O else [z for q, z in O.items() if q[:3] == k[:3]]
    return L[0] if len(L) == 1 else None


def _series(dados, chave):
    return {(s['propriedade'], s['regiao'], s['lado'], s['variante']): s for s in dados['series'] if s['clipe'] == chave}


def furos(dados, chave, r, riot):
    """{série: [quadros sem número que nada explica]}. Ponta de derivada e peça que o original também apaga na mesma fase não são furo."""
    S, O, F = _series(dados, chave), _series(riot, chave), {}
    for k, s in S.items():
        prop, v, n = k[0], s['valores'], len(s['valores'])
        if prop not in r['dados'] or prop in _APAGADO:
            continue
        a = _PONTAS.get(prop, 0)
        L = [q for q in range(a, n) if v[q] is None]
        if L and prop in _ESCONDE and (o := _igual(O, k)):
            w = o['valores']
            perto = 0 if len(w) == n else 1                             # duração diferente: um quadro de arredondamento
            def some(q):                                                    # a ponta sem derivada do original não prova que a peça some
                j = max(round(q * (len(w) - 1) / max(n - 1, 1)), a)
                return any(w[i] is None for i in range(max(a, j - perto), min(len(w), j + perto + 1)))
            L = [q for q in L if not some(q)]
        elif L and prop in _ESCONDE and f'{_prefixo(chave)}: {prop} ({k[1]}, {k[2]}): nenhum quadro mensurável' in riot['lacunas']:
            L = []                                                          # o original não mostra a peça em quadro nenhum
        if L:
            F[k] = L
    return F


def _incompleta(nome, chave, agora, riot):
    """'' ou o motivo: o que se compara tem quadros sem número no meio."""
    S = _series(agora, chave)
    F = [(_frase(nome, _lugar(k, S)), L) for k, L in furos(agora, chave, SERIES[nome], riot).items()]
    if not F:
        return ''
    onde, L = max(F, key=lambda x: len(x[1]))
    return f'{len(F)} medida{"s com buracos" if len(F) > 1 else " com buraco"}. {onde}: sem número em {len(L)} quadros, a partir do {L[0]}, e nada explica. Olhar a imagem não supre o número'


def _onde(k):
    return ' '.join(str(x) for x in k if x and x != 'c')


# ------------------------------------------------------------------ itens
def _item(prova, verificacao, alvo, estado, motivo, **k):
    i = dict(id=':'.join(filter(None, (prova, verificacao, k.get('pedido'), alvo))), prova=prova, verificacao=verificacao, dimensao=verificacao, alvo=alvo, pedido=None, fase='tecnica', estado=estado,
             bloqueia=estado not in ('aprovado', 'nao_aplicavel'), motivo=motivo, evidencia=None, criterio=None, fonte=None, metodo='', limites='', origem=None)
    if set(k) - set(i) or estado not in ESTADOS or prova not in PROVAS:
        raise ValueError(f'item inválido: {prova} {verificacao} {estado} {sorted(set(k) - set(i))}')
    return i | k


def _exagero(exageros, nome, chave, valor):
    """O dono pediu este exagero, aqui e até este número?"""
    return next((x for x in exageros if x['verificacao'] == nome and x['clipe'] == chave and valor <= x['ate'] + 1e-9), None)


_MEDIDA = re.compile(r'(?:(\w+):)?([^:.]+):(\w+)\.(\w+?)(?:_([lr]))?')


def ditas(planos, aceitas):
    """Medidas que alguém já demonstrou querer longe do original: critério do pedido cujo alvo exclui o número da Riot, ou piora desta versão aceita por escrito. -> {medida: motivo}"""
    r = {k['medida']: f'critério do pedido {z["id"]}, alvo {k["faixa"][0]:.4g} a {k["faixa"][1]:.4g}' for z in planos for k in z['criterios'] if k.get('riot') is not None and not k['faixa'][0] <= k['riot'] <= k['faixa'][1]}
    return r | {z['medida']: f'piora aceita por escrito nesta versão: {z["porque"]}' for z in aceitas if z.get('casos')}


def _dita(D, chave, k):
    """O motivo escrito que cobre esta série: mesmo clipe, região, lado e junta. Não se estende a outra junta nem ao outro lado."""
    prop, regiao, lado, _ = k
    for medida, porque in (D or {}).items():
        g = _MEDIDA.fullmatch(medida)
        if g and f'{g[1] or "principal"}:{g[2]}' == chave and (g[3], g[5] or 'c') == (regiao, lado) and prop.startswith((g[4].partition('_')[0] + '_', regiao + '_')):
            return dict(medida=medida, porque=porque)
    return None


def _sem_serie(faz, r, chave, agora, outras):
    """Nenhuma série desta propriedade: só uma lacuna que diga por quê separa "não existe" de "não foi medido". Número que outra versão tinha é obrigatório, e o olho não o substitui."""
    L = [x for x in agora['lacunas'] if x.startswith(_prefixo(chave) + ':')]
    motivo = lambda padrao: next((x for x in L if padrao and re.search(padrao, x)), None)
    if chave not in agora['clipes']:
        return faz('nao_executado', next(iter(L), 'clipe não medido'))
    quebrou, porque = motivo(' não medido: '), motivo(rf'\b({"|".join(map(re.escape, r["dados"]))}) \(.*nenhum quadro mensurável') or motivo(r['leitura']) or motivo(r['ausente'])
    if tinham := [n for n, d in outras if _devidas(chave, agora, d, r, {})]:
        return faz('inconclusivo', f'{", ".join(map(_quem, tinham))} tinha esta medida e a versão nova não: {motivo("fica a mais de 15 cm") or porque or quebrou or "sem lacuna que explique"}. Olhar a imagem não supre o número')
    if r['dados'] == ('empunhadura_distancia',):
        return faz('nao_aplicavel', 'nenhuma arma em cena nesta versão. Se ela sumiu sem querer, a varredura diz')
    return faz('nao_aplicavel', f'sem número em nenhuma versão: {porque}') if porque else faz('nao_executado', quebrou or f'{r["dados"][0]}: sem série nem lacuna que explique')


def _qualidade(nome, chave, agora, riot, partidas=(), exageros=(), D=None):
    r = SERIES[nome]
    faz = lambda estado, motivo, **k: _item('qualidade', nome, chave, estado, motivo, **dict(dimensao=r['dimensao'], fonte=list(r['fonte']), metodo=r['metodo'], limites=r['limites'],
                                                                                                criterio=dict(limite=r['limite'], folga=r['folga'], unidade=r['unidade'])) | k)
    try:
        T, O, P = tabela(agora, chave, r), tabela(riot, chave, r), [tabela(d, chave, r) for _, d in partidas]
    except Falta as x:
        return faz('inconclusivo', str(x))
    if not T:
        return _sem_serie(faz, r, chave, agora, [('o original', riot), *partidas])
    sumiu = _devidas(chave, agora, riot, r, T)
    furo = _incompleta(nome, chave, agora, riot)
    if not any(T.values()) and not sumiu and not furo:
        return faz('nao_aplicavel', f'{len(T)} séries sem quadros bastantes para esta conta, como no original')
    ruins, longes, investiga, exagerou = [], [], [], []
    S, R = _series(agora, chave), _series(riot, chave)
    for k, z in T.items():
        if z is None:
            continue
        (v, q), o = z, _par(O, k)
        teto = r['limite'] if r['limite'] is not None else r['folga'] + (o or 0.)
        if v <= teto + 1e-9 or (era := _igual(R, k)) and not _pega(era):
            continue
        x = dict(serie=_onde(k), lugar=_lugar(k, S, S[k], q), propriedade=k[0], lado=k[2], valor=round(v, 4), quadro=q, quadros=_trecho(S[k], r, q, teto), original=o, partida=next((p[k][0] for p in P if p.get(k)), None), limite=round(teto, 4))
        if e := _exagero(exageros, nome, chave, v):
            exagerou.append(x | dict(porque=f'exagero pedido pelo dono, "{e["fala"]}", até {e["ate"]:g}, referência {e["referencia"]}'))
        elif r['limite'] is None and (e := _dita(D, chave, k)):
            exagerou.append(x | e)
        elif r['limite'] is not None:
            (investiga if o is not None and v <= o * RIOT + 1e-9 else ruins).append((v / max(teto, 1e-9), x))
        else:
            passa = (v - (o or 0.)) / r['folga']
            (longes if passa > NOTAVEL + 1e-9 else investiga).append((passa, x))
    lidas = sum(z is not None for z in T.values())
    pior = [x for _, x in sorted(ruins or longes or investiga, key=lambda x: -x[0])]
    ev = dict(series=len(T), trechos=_piores(pior), fora=pior[:12], total_fora=len(pior), exageros=exagerou[:12], sem_par=[_onde(k) for k in sumiu[:12]])
    if sumiu and not ruins:
        L = [_frase(nome, _lugar(k, R)) for k in sumiu]
        return faz('inconclusivo', f'o original mede e a versão nova ficou sem número em {len(L)} caso{"s" if len(L) > 1 else ""}: {"; ".join(L[:3])}. Olhar a imagem não supre o número', evidencia=ev)
    if furo and not ruins:
        return faz('inconclusivo', furo, evidencia=ev)
    if pior:
        x = pior[0]
        o, conta = x['original'], f'{_frase(nome, x["lugar"])}: {_num(r, x["valor"])}{_quando(x)}'
        conta += _demais(pior, 'valor', r) + f'. O limite é {_num(r, r["limite"])}, ' + ('e o original não tem esta medida' if o is None else f'e o original chega a {_num(r, o)}' if ruins else f'mas o original também passa, com {_num(r, o)}') if r['limite'] is not None else \
            (', e o original não tem esta medida' if o is None else f', contra {_num(r, o)} no original') + _demais(pior, 'valor', r) + f'. Até {_num(r, r["folga"])} de diferença não se nota'
        origem = 'original' if o is not None and r['limite'] is not None and o > x['limite'] else 'partida' if x['partida'] is not None and x['partida'] > x['limite'] else 'nova'
        if ruins:
            return faz('reprovado', conta, evidencia=ev, origem=origem)
        if longes:
            return faz('inconclusivo', conta + f'. Corrija ou, se foi o dono quem pediu assim, registre com ./f investigar NOME ID --exagero {nome}:{_prefixo(chave)} --ate N --referencia CAMPEÃO/SLOT --fala "o que ele disse"', evidencia=ev, origem=origem)
        return faz('inconclusivo', conta + '. Quem decide é o revisor, olhando', fase='revisao', evidencia=ev, origem=origem)
    if exagerou:
        return faz('aprovado', f'{len(exagerou)} séries longe do original com motivo escrito. {_frase(nome, exagerou[0]["lugar"])}: {exagerou[0]["porque"]}', evidencia=ev, origem='exagero')
    return faz('aprovado', f'{lidas} séries ' + ('dentro do limite' if r['limite'] is not None else 'sem destoar do original além da folga'), evidencia=dict(series=len(T), sem_numero=len(T) - lidas))


def _regressao(nome, chave, agora, riot, bases, exageros=(), D=None):
    """`bases`: [(quem, dados)]. Piora = afastar-se do original mais do que a base se afastava, na mesma série; onde há limite, só conta o que passou dele. Sem nenhum par comparado, nunca aprova."""
    r = SERIES[nome]
    faz = lambda estado, motivo, **k: _item('regressao', nome, chave, estado, motivo, **dict(dimensao=r['dimensao'], fonte=list(r['fonte']), metodo=r['metodo'] + ', série a série contra a partida e o aprovado', limites=r['limites'],
                                                                                                criterio=dict(folga=r['folga'])) | k)
    bases = [(q, d) for q, d in bases if chave in d['clipes']]
    if not bases:
        return faz('nao_aplicavel', 'o clipe não existia na partida nem em versão aprovada')
    try:
        T, O, B = tabela(agora, chave, r), tabela(riot, chave, r), [(q, tabela(d, chave, r)) for q, d in bases]
    except Falta as x:
        return faz('inconclusivo', str(x))
    if not any(any(b.values()) for _, b in B):
        return faz('nao_aplicavel', 'nenhuma versão anterior tinha número para esta medida')
    if not T:
        return _sem_serie(faz, r, chave, agora, bases)
    pior, sumiu, dito, comparadas = [], [], [], 0
    S = _series(agora, chave)
    for quem, b in B:
        sumiu += [f'{_frase(nome, _lugar(k, b))} ({_quem(quem)})' for k in _devidas(chave, agora, dict(bases)[quem], r, T)]
        antes = _series(dict(bases)[quem], chave)
        for k, z in b.items():
            if z is None or T.get(k) is None or not _pega(antes[k]):
                continue
            comparadas += 1
            (v, q), o = T[k], _par(O, k) or 0.
            piorou = max(0., v - o) - max(0., z[0] - o)
            if piorou <= r['folga'] + 1e-9 or v <= (r['limite'] or 0.) or _exagero(exageros, nome, chave, v):
                continue
            x = dict(serie=_onde(k), lugar=_lugar(k, S, S[k], q), propriedade=k[0], lado=k[2], base=quem, antes=round(z[0], 4), agora=round(v, 4), quadro=q, quadros=_trecho(S[k], r, q, max(o, z[0]) + r['folga']), original=_par(O, k))
            if r['limite'] is None and (e := _dita(D, chave, k)):
                dito.append(x | e)
            else:
                pior.append((piorou, x))
    pior = [x for _, x in sorted(pior, key=lambda x: -x[0])]
    ev = dict(comparadas=comparadas, trechos=_piores(pior), pioras=pior[:12], sem_par=sumiu[:12], aceitas=dito[:12])
    if pior:
        x = pior[0]
        return faz('reprovado', f'{_frase(nome, x["lugar"])}: antes {_num(r, x["antes"])}, agora {_num(r, x["agora"])}{_quando(x)}, comparando com {_quem(x["base"])}' + _demais(pior, 'agora', r), origem='nova', evidencia=ev)
    if sumiu:
        return faz('inconclusivo', f'{len(sumiu)} medida{"s perderam" if len(sumiu) != 1 else " perdeu"} o número: {"; ".join(sumiu[:3])}. Olhar a imagem não supre o número', evidencia=ev)
    if not comparadas:
        return faz('nao_aplicavel', 'a arma que as versões anteriores seguravam não está em cena nesta. Se ela sumiu sem querer, a varredura diz')
    if furo := _incompleta(nome, chave, agora, riot):
        return faz('inconclusivo', furo, evidencia=ev)
    return faz('aprovado', f'{comparadas} séries sem piora além de {r["folga"]:g}' + (f', fora {len(dito)} com motivo escrito' if dito else ''), evidencia=ev)


def _relogio(chave, agora, bases):
    """Quadros, ritmo e variantes têm de fechar entre si; depois, contra as versões anteriores."""
    q = lambda e, m, **k: _item('qualidade', 'relogio', chave, e, m, dimensao='tempo', metodo='quadros e ritmo de cada série contra a ficha do clipe e das variantes no grafo', **k)
    g = lambda e, m, **k: _item('regressao', 'variantes', chave, e, m, dimensao='tempo', metodo='variantes, quadros e ritmo contra a partida e o aprovado', **k)
    f, bases = agora['clipes'].get(chave), [(n, d['clipes'][chave]) for n, d in bases if chave in d['clipes']]
    if not f:
        L = [x for x in agora['lacunas'] if x.startswith(_prefixo(chave) + ':')]
        return [q('nao_executado', next(iter(L), 'clipe não medido')), g('nao_executado' if bases else 'nao_aplicavel', 'clipe não medido')]
    ruins = []
    for s in agora['series']:
        if s['clipe'] != chave:
            continue
        if f['variantes'] and s['variante'] not in f['variantes'] or f['variantes'] and s['fps'] != f['variantes'][s['variante']] or not s['fps'] > 0:
            ruins.append(f'{s["propriedade"]} {s["variante"]}: {s["fps"]} por segundo')
        elif len(s['valores']) != f['quadros']:
            ruins.append(f'{s["propriedade"]}: {len(s["valores"])} valores para {f["quadros"]} quadros')
    r = [q('reprovado', f'{len(ruins)} séries fora do relógio: {ruins[0]}') if ruins else q('aprovado', f'{f["quadros"]} quadros, variantes no grafo: {len(f["variantes"])}', evidencia=f)]
    if not bases:
        return [*r, g('nao_aplicavel', 'o clipe não existia nas versões anteriores')]
    sumiu = [f'{v} ({n})' for n, b in bases for v in b['variantes'] if v not in f['variantes']]
    mudou = [f'{n}: {b["quadros"]} quadros, {b["variantes"]}' for n, b in bases if b['quadros'] != f['quadros'] or any(f['variantes'].get(v, x) != x for v, x in b['variantes'].items())]
    if sumiu:
        return [*r, g('reprovado', f'variantes que sumiram: {", ".join(sumiu)}', origem='nova')]
    return [*r, g('inconclusivo', f'a duração mudou. Agora {f["quadros"]} quadros; {mudou[0]}', fase='revisao', evidencia=f) if mudou else g('aprovado', 'mesmas variantes, quadros e ritmo')]


# ------------------------------------------------------------------ limite de distorção da pintura
def alvo_da_pintura(k):
    return f'{k["clipe"]}:{k["regiao"]}.{k["medida"]}_{LADOS[k["lado"]]}'


def _da_pintura(k):
    """(propriedade, regiao, lado) da série. A tolerância entra no nome: número medido com outra não se compara."""
    return f'pintura_{k["medida"]}', f'pintura:{k["regiao"]}@{k["area_pct"]:g}', LADOS[k['lado']]


def pinturas(L, acao):
    """Os limites escritos na conclusão, conferidos e numa forma só. -> (limites, erros). O número é de quem conclui: aqui não há valor padrão nem limite para toda skin."""
    certo = lambda x: type(x) in (int, float) and math.isfinite(x)
    bons, erros, campos = [], [], {'clipe', 'regiao', 'lado', 'medida', 'max', 'area_pct', 'porque'}
    if not isinstance(L, list) or not all(isinstance(k, dict) for k in L):
        return [], ['pintura: lista de objetos com ' + ', '.join(sorted(campos))]
    for n, k in enumerate(L, 1):
        clipe, area, ruins = achar_clipe(k.get('clipe'), acao), k.get('area_pct', 0), []
        if sobra := set(k) - campos:
            ruins.append(f'campo desconhecido: {", ".join(sorted(sobra))}')
        if not clipe:
            ruins.append(f'clipe {k.get("clipe")!r} fora da ação do pedido: ' + ', '.join(map(_prefixo, acao)))
        if not isinstance(k.get('regiao'), str) or not k['regiao'].strip():
            ruins.append('diga a regiao')
        if k.get('lado') not in LADOS:
            ruins.append('lado: ' + ', '.join(LADOS))
        if k.get('medida') not in PINTURA:
            ruins.append('medida: ' + ', '.join(PINTURA))
        elif not certo(k.get('max')) or k['max'] < (1 if PINTURA[k['medida']] == 'razao' else 0):
            ruins.append('max: número, ' + ('razão de 1 para cima' if PINTURA[k['medida']] == 'razao' else 'graus de 0 para cima'))
        if not certo(area) or not 0 <= area < 100:
            ruins.append('area_pct: de 0 a menos de 100, quanto da área visível pode passar do máximo')
        if len(str(k.get('porque') or '').strip()) < 20:
            ruins.append('porque: de onde saiu o máximo, em 20 letras ou mais')
        if ruins:
            erros.append(f'pintura {n}: ' + '; '.join(ruins))
            continue
        k = dict(clipe=clipe, regiao=k['regiao'].strip(), lado=k['lado'], medida=k['medida'], max=float(k['max']), area_pct=float(area), porque=k['porque'].strip())
        if alvo_da_pintura(k) in map(alvo_da_pintura, bons):
            erros.append(f'pintura {n}: {alvo_da_pintura(k)} já tem limite')
        else:
            bons.append(k)
    return bons, erros


def por_clipe(L):
    """{clipe: [(regiao, lado, medida, area_pct)]}: o que o medidor precisa abrir, e só isso."""
    r = {}
    for k in L:
        r.setdefault(k['clipe'], set()).add((k['regiao'], k['lado'], k['medida'], k['area_pct']))
    return {c: sorted(x) for c, x in r.items()}


def _lida(dados, k):
    """O pior quadro deste limite numa versão: dict(valor, quadro, quadros, sem_numero, falta). `falta` diz por que o número não sustenta aprovação; '' se sustenta."""
    chave, (prop, regiao, lado), r = k['clipe'], _da_pintura(k), dict(conta='max', unidade=PINTURA[k['medida']])
    S = {p: [s for s in dados['series'] if (s['clipe'], s['propriedade'], s['regiao'], s['lado']) == (chave, p, regiao, lado)] for p in (prop, prop + '_sem_numero')}
    x = dict(valor=None, quadro=None, quadros=None, sem_numero=None, falta='')
    try:
        V = [(*z, s) for s in S[prop] if (z := _numero(s, r))]
        X = [z[0] for s in S[prop + '_sem_numero'] if (z := _numero(s, dict(conta='max', unidade='%')))]
    except Falta as e:
        return x | dict(falta=str(e))
    if V:
        v, q, s = max(V, key=lambda z: z[0])
        x.update(valor=v, quadro=q, quadros=_trecho(s, r, q, k['max']))
    x['sem_numero'] = max(X, default=None)
    if x['sem_numero'] is not None and x['sem_numero'] > k['area_pct'] + 1e-9:
        x['falta'] = f'{x["sem_numero"]:.3g}% da área visível sem número (UV ou triângulo sem área, ou textura sem tamanho), e o limite tolera {k["area_pct"]:g}%'
    elif not V or not X:
        L = [y for y in dados['lacunas'] if y.startswith(_prefixo(chave) + ':')]
        x['falta'] = next((y for p in (f'({regiao}, {lado})', 'pintura não medido', 'clipe não medido') for y in L if p in y), 'esta versão não tem a medida de pintura')
    return x


def partida_da_pintura(L, partida, riot):
    """Põe em cada limite o número de antes e o do original. -> erros: limite que a própria partida não consegue medir não serve de critério."""
    erros = []
    for k in L:
        a, o = _lida(partida, k), _lida(riot, k)
        k.update(antes=a['valor'], riot=o['valor'])
        if a['falta']:
            erros.append(f'pintura {_prefixo(alvo_da_pintura(k))}: sem número na versão de partida. {a["falta"]}')
    return erros


def _pintura(z, k, agora, riot, bases):
    """Um limite, três respostas: o pedido (cumpriu o que foi fixado?), a qualidade (o valor absoluto, mesmo que já viesse assim) e a regressão (contra a partida e a aprovada, descontado o que o original já tem).

    Só passar do limite escrito reprova. Piora dentro dele vai para o revisor, e distância do original, sozinha, é informada e não barra."""
    chave, alvo, u, (prop, regiao, lado) = k['clipe'], alvo_da_pintura(k), PINTURA[k['medida']], _da_pintura(k)
    dele, folga, n, o = f'partida:{z["id"]}', _FOLGA[u], _lida(agora, k), _lida(riot, k)
    B = {quem: _lida(d, k) for quem, d in bases if chave in d['clipes']}
    antes = dict(bases).get(dele)
    falta = n['falta']
    if not falta and antes:
        some = next((L for s, L in furos(agora, chave, dict(dados=[prop], conta='max'), antes).items() if s[1:3] == (regiao, lado)), None)
        falta = some and f'a região sumiu em {len(some)} quadros que a partida mostra, a partir do {some[0]}'
    ev = dict(agora=n, original=o['valor'], contra={quem: x['valor'] for quem, x in B.items()})
    faz = lambda prova, estado, motivo, **x: _item(prova, 'pintura', alvo, estado, motivo, **dict(
        pedido=z['id'], dimensao='superficie', evidencia=ev, fonte=['critério do pedido', k['porque']], criterio=dict(limite=k['max'], area_pct=k['area_pct'], folga=folga, unidade=u),
        metodo='distorção de cada triângulo visível, no pior quadro, depois de descontar a área tolerada', limites='região e lado vêm do nome do osso e dos pesos; não vê shader nem se a arte disfarça') | x)
    num = lambda v: 'sem número' if v is None else f'{v:.3g}'
    passou = n['valor'] is not None and n['valor'] > k['max'] + 1e-9
    onde = _quando(dict(propriedade=prop, quadro=n['quadro'], quadros=n['quadros']))
    conta = f'{num(n["valor"])}{onde}, máximo {k["max"]:.3g} com {k["area_pct"]:g}% da área de tolerância'
    estado = 'reprovado' if passou else ('nao_executado' if chave not in agora['clipes'] else 'inconclusivo') if falta else 'aprovado'
    alem = lambda v: v is not None and v > k['max'] + 1e-9
    origem = ('original' if alem(o['valor']) else 'partida' if alem((B.get(dele) or n)['valor']) and dele in B else 'nova') if passou else None
    r = [faz('pedido', estado, conta if passou or not falta else falta),
         faz('qualidade', estado, (conta if passou or not falta else falta) + f'. Original {num(o["valor"])}, partida {num((B.get(dele) or {}).get("valor"))}', origem=origem)]
    # o original desconta: chegar aonde ele está não é piora, passar dele mais do que a base passava é
    excesso = lambda v: max(0., v - (o['valor'] or 0.))
    piora = {quem: excesso(n['valor']) - excesso(x['valor']) for quem, x in B.items() if x['valor'] is not None and n['valor'] is not None}
    mudos = [quem for quem in B if quem != dele and quem not in piora]
    ev = ev | dict(comparadas=len(piora), sem_numero=mudos)
    lista = ', '.join(f'{quem} {num(x["valor"])}' for quem, x in B.items()) + f', original {num(o["valor"])}'
    if ruim := [quem for quem, d in piora.items() if d > folga + 1e-9]:
        motivo = f'agora {num(n["valor"])}{onde}, pior que {", ".join(ruim)}. Antes: {lista}'
        return [*r, faz('regressao', 'reprovado', motivo, origem='nova') if passou or falta else faz('regressao', 'inconclusivo', motivo + '. Dentro do máximo fixado: olhar se a piora aparece', fase='revisao', origem='nova')]
    if falta or dele not in piora or B[dele]['falta']:
        return [*r, faz('regressao', 'inconclusivo', falta or f'a partida não tem o número: {B[dele]["falta"] if dele in B else "clipe ausente"}')]
    return [*r, faz('regressao', 'aprovado', f'agora {num(n["valor"])}, sem piora além de {folga:g}. Antes: {lista}')]


# ------------------------------------------------------------------ plano, antes de editar
def acao_completa(pedidos, todos):
    """{clipe: motivo}: os do pedido, a ação de onde cada passagem vem e TODAS as passagens dessa ação. Pedido sem clipe leva o parado e a corrida: sem ação nenhuma não há série que compare."""
    r = {c: 'citado no pedido' for c in pedidos} or {c: 'o pedido não cita clipe: o que mais se vê no jogo' for c in [c for c in sorted(todos) if PARADO.search(c)] or sorted(todos)[:1]}
    def origem(c):
        m, _, nome = c.partition(':')
        g = PASSA.match(nome)
        return f'{m}:{g[1]}' if g else None
    donas = {origem(c) or c for c in r}
    for c in sorted(todos):
        if c in donas:
            r.setdefault(c, 'a ação que a passagem pedida termina')
        elif origem(c) in donas:
            r.setdefault(c, f'passagem que sai de {origem(c).partition(":")[2]}')
    return dict(sorted(r.items()))


def compartilhados(mapa):
    """{arquivo: [quem usa]}, só os de mais de um uso: mexer nele muda também o que o pedido não citou."""
    r = {}
    for m, x in mapa.items():
        for papel, rel in x.items():
            for q in rel if isinstance(rel, list) else [rel]:
                r.setdefault(q, []).append(f'{m}.{papel}')
    return {k: v for k, v in sorted(r.items()) if len(v) > 1}


def rejeicoes(e, i):
    return [v['fala'] for v in e.get('vereditos', []) if v['id'] == i and v['juizo'] == 'rejeitado']


def intencoes(fala, rejeitadas, c):
    """-> (intenções, rejeições, erros). Sem `intencoes`, a fala inteira é uma só. Toda rejeição entra, com resposta própria do revisor."""
    ha, erros = [f'criterio:{k["medida"]}' for k in c.get('criterios') or []] + [f'cena:{n}' for n in c.get('cenas') or {}] + [f'pintura:{alvo_da_pintura(k)}' for k in c.get('pintura') or []], []
    I = c.get('intencoes') or [dict(fala=fala, verifica=ha or ['visual'])]
    R = c.get('rejeicoes') or [dict(fala=f, verifica=['visual']) for f in rejeitadas]
    if not all(isinstance(L, list) and all(isinstance(x, dict) and isinstance(x.get('verifica'), list) and x['verifica'] for x in L) for L in (I, R)):
        return [], [], ['intencoes e rejeicoes: listas de objetos com `fala` e `verifica` (lista)']
    erros += [f'intencoes: {x.get("fala")!r} não é um trecho literal do pedido' for x in I if not str(x.get('fala') or '').strip() or x['fala'] not in fala]
    if [x.get('fala') for x in R] != rejeitadas:
        erros.append('rejeicoes: uma para cada rejeição do dono, na ordem e com a fala literal: ' + '; '.join(map(repr, rejeitadas)))
    erros += [f'{x.get("fala")!r}: `verifica` aceita "visual" ou ' + ', '.join(ha) for x in [*I, *R] if any(k != 'visual' and k not in ha for k in x['verifica'])]
    return *([{q: x[q] for q in ('fala', 'muda', 'verifica') if q in x} for x in L] for L in (I, R)), erros


_MUDA = re.compile(r'(?<!não )(?<!nao )(?<!nem )\b(corr[ie][jg]\w*|corre[çc]\w*|consert\w*|arrum\w*|ajust\w*|melhor\w*|resolv\w*|mud\w+|troqu\w*|troc\w+|alter\w+|tir[ae]\w*|remov\w*|elimin\w*|acab(?:e|a|ar|em)|precis\w*|dev[ei]\w*|aument\w*|diminu\w*|reduz\w*|suaviz\w*|aceler\w*|adicion\w*|acrescent\w*|bot[ae]\w*|coloqu\w*|coloca\w*|fa[çz]\w*|refa[çz]\w*|deix\w*|mais|menos|maior\w*|menor\w*|sem)\b', re.I)
_RESTAURA = re.compile(r'\b(volt(?:e|a|ar|em)|restaur\w*|devolv\w*|recuper\w*|igua\w*|como)\b[^.;,]{0,40}\b(origina\w+|padr[ãa]o|riot|era|estava|antes)\b|\b(preserv\w*|mantenha\w*|manter|mant[ée]m|conserv\w*)\b|\bn[ãa]o (mex|mud|alter|toqu|troqu)\w*', re.I)
_QUEIXA = re.compile(r'(?<!não )(?<!nao )\b(parec\w+|est[áa]\w*|ficou|fica|ainda|continua\w*|s[óo])\b[^.;,]{0,40}\b(igua\w+|mesm\w+|origina\w+|riot)\b', re.I)


def preserva(fala):
    """O dono pediu para manter ou voltar ao original? Só então `igual_ao_original` prova o pedido. Fala que também pede mudança não conta: nela o revisor responde `sim` ou `nao`."""
    junta = r'\be\b(?!\s+(?:[oa]s?|d[oa]s?|n[oa]s?|seus?|suas?|tod[oa]s?|de)\b)'         # "a cor e o brilho" é um pedido só; "a cor e corrija" são dois
    fala = re.sub(r'\b(n[ãa]o\s+\w+)\s+mais\b', r'\1', str(fala), flags=re.I)
    partes = [x for x in re.split(rf'[.;,!?\n]|\bmas\b|\bpor[ée]m\b|{junta}', fala, flags=re.I) if re.search(r'\w', x)]
    como = re.compile(r'\bdeix\w*(?=[^.;,]*\b(como|igual)\b)', re.I)                      # "deixe como era" manda voltar, não mudar
    return bool(partes) and all(_RESTAURA.search(x) and not _QUEIXA.search(x) and not _MUDA.search(como.sub('', x)) for x in partes)


def externas(c, exageros=()):
    """IDs de outras skins em que a conclusão se apoia: cada um é resolvido pelo catálogo."""
    return sorted({str(r['id']) for r in c.get('referencias') or [] if r.get('id')} | {x['referencia'] for x in exageros})


def _conteudo(x, rejeitadas, inv):
    """O que o plano copia do pedido e da conclusão. O portão refaz e compara: mudou um dos dois, o plano não vale."""
    c = inv['conclusao']
    I, R, _ = intencoes(x['fala'], rejeitadas, c)
    return dict(id=x['id'], fala=x['fala'], tipo=inv['tipo'], intencoes=I, rejeicoes=R, causa=c.get('causa'), direcao=c.get('direcao', ''),
                criterios=[dict(medida=k['medida'], faixa=list(k['faixa']), antes=k.get('antes'), riot=k.get('riot')) for k in c.get('criterios') or []],
                cenas=sorted(c.get('cenas') or {}), queda=bool(c.get('medir_queda')), protege=[z['nome'] for z in c.get('protege') or []],
                regioes=[dict(nome=z['nome'], alvo=[*(z.get('ossos') or []), *(z.get('submeshes') or [])], compara=list(z.get('compara') or []), clipes=sorted(f'{z.get("modelo", "principal")}:{curto(k)}' for k in z.get('clipes') or {}))
                         for z in c.get('protege') or []],
                sem_protecao=c.get('sem_protecao'), muda=c.get('muda') or [], exageros=inv.get('exageros') or [], **(dict(pintura=c['pintura']) if c.get('pintura') else {}))


def esperar(z):
    """A lista que o plano promete, item a item, já com o que não tem medidor. Ela só pode crescer a partir daqui."""
    r = []
    def poe(prova, verificacao, alvo, dimensao, quando, dados, metodo, pedido=None, fase='tecnica'):
        r.append(dict(id=':'.join(filter(None, (prova, verificacao, pedido, alvo))), prova=prova, verificacao=verificacao, alvo=alvo, dimensao=dimensao, quando=quando, dados=dados, metodo=metodo, fase=fase, bloqueia=True))
    for k in z['criterios']:
        poe('pedido', 'criterio', k['medida'], 'intencao', 'sempre', 'fotografia da exportação', 'faixa fixada antes da edição', z['id'])
    for k in z.get('pintura') or []:
        for prova in PROVAS:
            poe(prova, 'pintura', alvo_da_pintura(k), 'superficie', 'sempre', list(_da_pintura(k)), 'máximo fixado antes da edição', z['id'])
    for n in z['cenas']:
        poe('pedido', 'cena', n, 'vfx', 'sempre', 'cena_validacao', 'corpo e efeito no mesmo relógio', z['id'])
        poe('qualidade', 'contorno', n, 'leitura', 'com cena', 'cena_validacao', 'contorno do corpo sem e com efeito', z['id'])
        if z['queda']:
            poe('qualidade', 'impacto', n, 'vfx', 'pedido de queda', 'cena_validacao', 'contato do pé contra os trechos acesos', z['id'])
    for n, _ in enumerate(z['intencoes'], 1):
        poe('pedido', 'intencao', str(n), 'intencao', 'sempre', 'critérios e cenas ligados', 'todos os ligados passam', z['id'], 'revisao')
    for n, _ in enumerate(z['rejeicoes'], 1):
        poe('pedido', 'rejeicao', str(n), 'intencao', 'pedido rejeitado', 'segunda passagem do revisor', 'resposta própria com imagem', z['id'], 'revisao')
    for n in z['protege'] or ['']:
        poe('regressao', 'protecao', n, 'protecao', 'sempre', 'malha, pesos, cor e movimento' if n else 'a conclusão', 'região relida' if n else 'motivo escrito antes da edição', z['id'])
    poe('qualidade', 'catalogo', '', 'catalogo', 'sempre', 'base local', 'consulta congelada antes e refeita no portão', z['id'])
    for c in z['acao']:
        for nome, v in SERIES.items():
            for prova in ('qualidade', 'regressao'):
                poe(prova, nome, c, v['dimensao'], 'a peça existe no clipe', list(v['dados']), v['metodo'])
        poe('qualidade', 'relogio', c, 'tempo', 'sempre', 'ficha do clipe', 'quadros e ritmo fecham')
        poe('regressao', 'variantes', c, 'tempo', 'o clipe já existia', 'ficha do clipe', 'nenhuma variante some')
        poe('qualidade', 'movimento', c, 'movimento', 'sempre', 'SEM MEDIDOR', LEITURAS['movimento']['metodo'], fase='revisao')
    for nome, v in LEITURAS.items():
        if v['muda']:
            poe('qualidade', nome, '', v['dimensao'], 'mudou ' + ', '.join(v['muda']), 'SEM MEDIDOR', v['metodo'], fase='revisao')
    if z.get('proporcoes'):                             # plano de antes desta medida continua valendo como foi prometido
        for prova in ('regressao', 'qualidade'):
            poe(prova, 'proporcao', '', 'geometria', 'mudou malha, esqueleto ou o que aparece, ou pedido de forma', 'proporcoes.medir', 'cada parte em repouso')
    for prova, nome in (('regressao', 'alcance'), ('regressao', 'dependencias'), ('regressao', 'regressoes'), ('regressao', 'estrutura'), ('qualidade', 'cobertura')):
        poe(prova, nome, '', nome, 'sempre', './f validar', 'laudo da validação')
    for nome in ('revisao_cega', 'revisao_informada'):
        poe('qualidade', nome, '', 'revisao', 'sempre', 'revisor independente', 'duas passagens', fase='revisao')
    return r


def _versao_nova(p, x, plano):
    pasta = p / PASTA / x['id']
    n = 1 + max((int(f.stem[1:]) for f in pasta.glob('v*.json')), default=0)
    anterior = pasta / f'v{n - 1}.json'
    plano |= dict(versao=n, anterior=sha(anterior) if anterior.is_file() else None)
    return dict(versao=n, arquivo=f'{x["id"]}/v{n}.json', sha=gravar(pasta / f'v{n}.json', plano))


def planejar(p, x, e, inv, cfg, partida, riot, chaves, base):
    """Grava a partida e a próxima versão do plano. -> referência que a investigação guarda."""
    mapa = modelos(cfg, partida.get('de_fora'))
    todos = clipes(mapa, partida['manifesto'])
    if partida.get('pasta'):
        partida = partida | dict(proporcoes=proporcoes.medir(mapa, _abre(partida['pasta']), partida['manifesto']))
    dados = selo(partida)
    arquivo = f'partida_{dados}.json'
    ref = dict(arquivo=arquivo, sha=gravar(p / PASTA / x['id'] / arquivo, partida))
    acao = acao_completa(chaves, todos)
    dito = _conteudo(x, rejeicoes(e, x['id']), inv)
    antigos = [f'{i["id"]}: {i["motivo"]}' for i in (*(_pintura(dito, k, partida['dados'], riot, [])[1] for k in dito.get('pintura', [])), *(_qualidade(n, c, partida['dados'], riot) for c in acao for n in SERIES)) if i['bloqueia']]
    plano = dict(esquema=ESQUEMA, registro=REGISTRO, **dito, clipes=sorted(chaves), acao=acao, dependencias=mapa, compartilhados=compartilhados(mapa), catalogo=base, proporcoes=1,
                 aprovados=[y['id'] for y in e['pedidos'] if y['situacao'] == 'aprovado' and y['id'] != x['id']], preexistentes=antigos, partida=ref)
    return _versao_nova(p, x, plano | dict(esperados=esperar(plano)))


def exagerar(p, x, e, inv, verificacao, clipe, ate, referencia, fala):
    """O dono quer este exagero: nova versão do plano, com alcance, teto, referência do catálogo e a fala dele. -> (referência, erros)"""
    plano, _, erros = abrir_plano(p, x, e, inv)
    if erros:
        return None, erros
    chave = clipe if ':' in clipe else 'principal:' + clipe
    dele = [y['fala'] for y in e['pedidos']] + [v['fala'] for v in e['vereditos']]
    if verificacao not in SERIES:
        erros.append(f'{verificacao}: exagero vale para ' + ', '.join(SERIES))
    if type(ate) not in (int, float) or not math.isfinite(ate) or ate <= 0:
        erros.append('--ate: diga o teto, na unidade da verificação')
    if not REF.fullmatch(referencia or ''):
        erros.append('--referencia: personagem/slot do catálogo')
    if len(str(fala or '').strip()) < 12 or not any(fala in y for y in dele):
        erros.append('--fala: trecho literal do que o dono disse, num pedido ou veredito já registrado')
    if erros:
        return None, erros
    novo = dict(verificacao=verificacao, clipe=chave, ate=float(ate), referencia=referencia, fala=fala)
    inv['exageros'] = [y for y in inv.get('exageros') or [] if (y['verificacao'], y['clipe']) != (verificacao, chave)] + [novo]
    base = consultar(p, externas(inv['conclusao'], inv['exageros']))
    if base['estado'] != 'ok':
        return None, [f'a referência não se resolve no catálogo: {base["motivo"]}']
    if any(y['id'] == referencia and y['papel'].startswith('partida') for y in base['registros']):
        return None, [f'--referencia: {referencia} é o original de que esta versão se afasta. Cite outra skin que faça assim']
    return _versao_nova(p, x, plano | dict(exageros=inv['exageros'], catalogo=base)), []


def arquivos_do_plano(p, inv):
    """[(arquivo, hash esperado)] que o plano e a partida congelaram."""
    ref = inv.get('plano') or {}
    if not ref:
        return []
    f = p / PASTA / ref['arquivo']
    q = (ler(f) or {}).get('partida')
    return [(f, ref['sha'])] + ([(f.parent / q['arquivo'], q['sha'])] if q else [])


def abrir_plano(p, x, e, inv):
    """-> (plano, partida, erros). Refeito a partir do pedido, das rejeições e da conclusão de agora."""
    i, L = x['id'], arquivos_do_plano(p, inv)
    if not L:
        return None, None, [f'{i}: sem plano integral. Rode ./f investigar {p.name} {i} --refaz e conclua antes de editar']
    if len(L) < 2 or any(not f.is_file() or sha(f) != s for f, s in L):
        return None, None, [f'{i}: plano ou partida ausente ou alterado']
    plano, partida = ler(L[0][0]), ler(L[1][0])
    if (plano.get('esquema'), plano.get('registro')) != (ESQUEMA, REGISTRO):
        return None, None, [f'{i}: plano de outra versão do registro. Repita a investigação']
    novo = json.loads(json.dumps(({'pintura': []} if 'pintura' in plano else {}) | _conteudo(x, rejeicoes(e, i), inv)))       # tirar o limite da conclusão também derruba o plano
    mudou = [k for k, v in novo.items() if plano.get(k) != v] + (['esperados'] if plano['esperados'] != json.loads(json.dumps(esperar(plano))) else [])
    return plano, partida, [f'{i}: o plano não corresponde mais a {", ".join(mudou)}'] if mudou else []


# ------------------------------------------------------------------ o que mudou, e se algum pedido pedia
def mudancas(partidas, agora, cfg, de_fora):
    """[{arquivo, tipos, motivo, clipes}] do que é diferente da partida. Sai dos hashes, não do que o autor diz ter mudado."""
    mapa = modelos(cfg, de_fora)
    todos, r, usos = clipes(mapa, agora), [], compartilhados(mapa)
    for rel in sorted({k for q in partidas for k in q['manifesto'].keys() | agora.keys() if q['manifesto'].get(k) != agora.get(k)}):
        achou = {}
        for m, x in mapa.items():
            dele = [c for c in todos if c.startswith(m + ':')]
            for papel, tipo in (('skl', 'esqueleto'), ('bin_anim', 'grafo de animação'), ('skn', 'malha'), ('bin', 'definição da skin')):
                if rel == x.get(papel):
                    achou.setdefault(tipo, []).extend(dele)
            if rel in x['texturas']:
                achou.setdefault('textura', []).extend(dele)
            if rel.endswith('.anm') and (dele := [c for c in dele if todos[c] == rel] or [f'{m}:{curto(Path(rel).stem)}'] * (rel.rpartition('/')[0] == x.get('animacoes'))):
                achou.setdefault('animação', []).extend(dele)               # sem dono em `todos`: o clipe sumiu desta versão
        if not achou and rel.rpartition('.')[2] in ('bin', 'tex', 'dds', 'scb', 'sco'):
            achou['efeito ou recurso'] = list(todos)
        r.append(dict(arquivo=rel, tipos=list(achou), motivo=f'{rel} mudou desde a partida' + (f', partilhado por {", ".join(usos[rel])}' if rel in usos else ''), clipes=sorted({c for C in achou.values() for c in C})))
    return r


def _alcance(planos, arquivos, aceitas, saiu=False):
    """Conserto que mexe no que ninguém pediu é a origem de metade dos defeitos novos. Clipe fora da ação dos pedidos, malha, textura ou efeito que nenhum deles pede: desfaz, ou diz que era para mudar. `saiu`: há peça declarada como retirada, e tirar peça muda a malha."""
    livres = {t for z in planos for t in PEDE[z['tipo']]} | ({'malha'} if saiu else set()) | ({'definição da skin', 'efeito ou recurso', 'grafo de animação'} if any(z['cenas'] for z in planos) else set())
    acao, padroes = {c for z in planos for c in z['acao']}, [g.lower() for z in planos for g in z['muda']]
    ditos = {x['medida'].removeprefix('mudou:') for x in aceitas if x['medida'].startswith('mudou:')}
    pedido = lambda a: any(fnmatch(a['arquivo'], g) for g in padroes) or a['tipos'] and all(t in livres or t == 'animação' and set(a['clipes']) <= acao for t in a['tipos'])
    nome = lambda a: ', '.join(map(_prefixo, a['clipes'])) if a['tipos'] == ['animação'] else '/'.join(a['arquivo'].split('/')[-3:])
    fora = [a for a in arquivos if a['tipos'] and not pedido(a) and nome(a) not in ditos and 'tudo' not in ditos]
    faz = lambda e, m, **k: _item('regressao', 'alcance', '', e, m, metodo='arquivos mudados desde a partida contra o que os pedidos precisam mexer', evidencia=dict(mudaram=len(arquivos), fora=[nome(a) for a in fora][:60]), **k)
    if not fora:
        return faz('aprovado', f'{len(arquivos)} arquivos mudados, todos do pedido')
    return faz('inconclusivo', f'mudou o que nenhum pedido pede: {"; ".join(nome(a) for a in fora[:6])}{f" e mais {len(fora) - 6}" if len(fora) > 6 else ""}. Desfaça, ou diga que era para mudar: ./f investigar NOME --aceita "mudou:{nome(fora[0])}" --porque "...". '
               'Se a skin inteira muda, mudou:tudo, ou `muda` na conclusão')


def _faixa(k, agora):
    if type(agora) not in (int, float) or not math.isfinite(agora):
        return 'inconclusivo', 'medida ausente na versão nova'
    return 'aprovado' if k['faixa'][0] <= agora <= k['faixa'][1] else 'reprovado', f'agora {agora:.4g}, alvo {k["faixa"][0]:.4g} a {k["faixa"][1]:.4g}'


def _pedido(z, laudo):
    i, r = z['id'], []
    medidos = {k['medida']: k.get('agora') for k in (laudo.get('criterios') or {}).get(i) or []}
    for k in z['criterios']:
        e, m = _faixa(k, medidos.get(k['medida']))
        r.append(_item('pedido', 'criterio', k['medida'], e, m, pedido=i, dimensao='intencao', evidencia=dict(antes=k['antes'], agora=medidos.get(k['medida'])), criterio=dict(faixa=k['faixa']), metodo='fixado antes da edição', limites='critério que passa não aprova a skin'))
    for n in z['cenas']:
        c = ((laudo.get('cenas') or {}).get(i) or {}).get(n)
        falta = (c or {}).get('pendencias') or []
        r.append(_item('pedido', 'cena', n, 'nao_executado' if not c else 'aprovado' if c.get('ok') is True and not falta else 'inconclusivo', 'cena não medida' if not c else '; '.join(falta[:3]) or 'medição completa',
                       pedido=i, dimensao='vfx', evidencia=dict(pranchas=(c or {}).get('pranchas')), metodo='corpo e efeito no mesmo relógio', limites='prévia sem bloom, chão nem emenda'))
        if z['queda']:
            r.append(_impacto(i, n, c or {}))
        r.append(_contorno(i, n, c or {}))
    r += [_item('pedido', 'intencao', str(n), 'nao_executado', f'"{x["fala"]}": falta a segunda passagem do revisor', pedido=i, fase='revisao', evidencia=dict(verifica=x['verifica'], igual_serve=preserva(x['fala']))) for n, x in enumerate(z['intencoes'], 1)]
    return r + [_item('pedido', 'rejeicao', str(n), 'nao_executado', f'"{x["fala"]}": falta a resposta do revisor', pedido=i, dimensao='intencao', fase='revisao', evidencia=dict(verifica=x['verifica'], igual_serve=preserva(x['fala']))) for n, x in enumerate(z['rejeicoes'], 1)]


def _impacto(i, n, cena):
    """O efeito está aceso quando o pé toca? Sai dos marcos e dos intervalos medidos, não do `ok` da cena."""
    faz = lambda e, m, **k: _item('qualidade', 'impacto', n, e, m, pedido=i, dimensao='vfx', metodo='contato do pé contra os trechos acesos de cada efeito sem laço', limites='não distingue o impacto certo de outro efeito que coincida', **k)
    q = ((cena.get('corpo') or {}).get('marcos') or {}).get('contato')
    if not q:
        return faz('inconclusivo' if cena else 'nao_executado', 'contato do pé não medido')
    E = [e for e in cena.get('efeitos') or [] if not e.get('laco')]
    aceso = [e['efeito'] for e in E if any(a <= q['quadro'] <= b for a, b in e.get('aceso') or [])]
    perto = min((abs(e['contra_contato_ms']['inicio']) for e in E if (e.get('contra_contato_ms') or {}).get('inicio') is not None), default=None)
    return faz('aprovado' if aceso else 'reprovado', f'contato no quadro {q["quadro"]}: ' + (', '.join(aceso) or 'nenhum efeito aceso' + ('' if perto is None else f', o mais perto a {perto:g} ms')), evidencia=dict(contato=q['quadro'], acesos=aceso))


def _contorno(i, n, cena):
    faz = lambda e, m, **k: _item('qualidade', 'contorno', n, e, m, pedido=i, dimensao='leitura', fonte=list(_COR), metodo='contorno do corpo contra o chão, sem e com efeito, nos três mapas', limites='corpo inteiro; o rosto tem item próprio', **k)
    L = [x for x in cena.get('contraste') or [] if x.get('efeito')]
    if not L or any(not x.get('corpo_sem_efeito') or not x.get('corpo_com_efeito') for x in L):
        return faz('inconclusivo' if cena else 'nao_executado', 'sem quadro com efeito e borda mensurável para medir o contorno')
    ruim = [x for x in L if x['corpo_com_efeito']['dL'] < 10 <= x['corpo_sem_efeito']['dL']]
    if not ruim:
        return faz('aprovado', f'{len(L)} poses com efeito sem perder o contorno', evidencia=dict(poses=len(L)))
    x = min(ruim, key=lambda x: x['corpo_com_efeito']['dL'])
    return faz('inconclusivo', f'q{x["quadro"]} em {x["fundo"]}: o efeito derruba o contorno de {x["corpo_sem_efeito"]["dL"]:g} para {x["corpo_com_efeito"]["dL"]:g} L*. Investigar', fase='revisao', evidencia=dict(quadros=[[x['quadro'], x['fundo']] for x in ruim]))


def partes_da(fala):
    """Partes do corpo que a fala cita, por `_PARTES`."""
    return [k for k, (r, _) in _PARTES.items() if re.search(r, str(fala), re.I)]


def cobre(regiao, parte, fala, clipes):
    """A região protegida demonstra esta parte? Pelo osso ou submesh que ela seleciona, nunca pelo nome que o autor deu a ela."""
    alvos = [x for x in regiao['alvo'] if re.search(_PARTES[parte][1], x, re.I)]
    lados = {g[1].lower() for x in alvos if (g := re.search(r'(?:^|_)([lr])(?:_|$)', x, re.I))}
    pede = {l for l, r in (('l', r'esquerd'), ('r', r'direit')) if re.search(r, fala, re.I)} or {'l', 'r'}
    return bool(alvos) and (not lados or pede <= lados) and {'forma', 'pesos', 'cor', 'movimento'} <= set(regiao['compara']) and all(achar_clipe(c, regiao['clipes']) for c in clipes)


def _historico(a, laudo, planos):
    """Uma aprovação do dono continua valendo? Com medida guardada, compara. Sem ela, só demonstra a região protegida que cobre a parte aprovada."""
    i = a['id']
    faz = lambda e, m, **k: _item('regressao', 'historico', i, e, m, metodo='critérios da versão aprovada, medidos de novo', **k)
    if a.get('erro'):
        return faz('inconclusivo', a['erro'])
    if a.get('criterios'):
        agora = (laudo.get('historico') or {}).get(i) or {}
        L = [(k['medida'], *_faixa(k, agora.get(k['medida']))) for k in a['criterios']]
        ruim = [x for x in L if x[1] != 'aprovado']
        return faz(ruim[0][1] if ruim else 'aprovado', '; '.join(f'{m}: {d}' for m, _, d in ruim) or f'{len(L)} critérios mantidos', evidencia=agora)
    fala, clipes = a.get('fala') or '', a.get('clipes_do_pedido') or []
    partes = partes_da(fala)
    if not partes:
        return faz('inconclusivo', f'aprovação sem medida guardada, e a fala não diz que parte do corpo ela cobre: "{fala[:80]}"')
    usadas, falta = [], []
    for parte in partes:
        P = [z for y in planos for g in y['regioes'] if cobre(g, parte, fala, clipes) for z in (laudo.get('protecoes') or {}).get(y['id']) or [] if z['nome'] == g['nome']]
        usadas += P
        falta += [] if P else [parte]
    if ruim := [z['nome'] for z in usadas if z.get('estado') == 'mudou']:
        return faz('reprovado', 'região aprovada mudou: ' + ', '.join(ruim))
    if falta:
        return faz('inconclusivo', f'aprovação de {", ".join(falta)} sem medida guardada e sem região protegida que cubra essa parte, os dois lados e os clipes aprovados, com forma, pesos, cor e movimento. Declare `protege` numa nova investigação')
    if ruim := [z['nome'] for z in usadas if z.get('estado') != 'ok']:
        return faz('inconclusivo', 'região aprovada não comparada: ' + ', '.join(ruim))
    return faz('aprovado', 'região aprovada igual à da partida: ' + ', '.join(dict.fromkeys(z['nome'] for z in usadas)), limites='aprovação antiga, sem número guardado: vale só a região protegida')


def registro(planos, partidas, aprovados, arquivos, blob, laudo, catalogo, sintetico=False):
    """Todos os itens esperados, cada um com o estado que os números sustentam. A lista sai do plano e dos hashes; os números só preenchem."""
    agora, riot, r = blob['versoes']['exportacao'], blob['versoes']['original'], []
    exageros, D = [x for z in planos for x in z['exageros']], ditas(planos, laudo.get('aceitas') or [])
    ps = [(f'partida:{z["id"]}', q['dados']) for z, q in zip(planos, partidas)]
    bases = ps + [(f'aprovado:{a["id"]}', a['dados']) for a in aprovados if a.get('dados')]
    for z in planos:
        r += _pedido(z, laudo)
        for k in z.get('pintura') or []:
            r += _pintura(z, k, agora, riot, bases)
        r.append(_item('qualidade', 'catalogo', '', *catalogo[z['id']], pedido=z['id'], metodo='consulta congelada antes da edição contra a base de agora', evidencia={k: z['catalogo'][k] for k in ('versao', 'patch', 'assinatura', 'ids')}))
        L = {x['nome']: x for x in (laudo.get('protecoes') or {}).get(z['id']) or []}
        for nome in z['protege']:
            x = L.get(nome)
            r.append(_item('regressao', 'protecao', nome, 'nao_executado' if not x else dict(ok='aprovado', ausente='aprovado', mudou='reprovado').get(x['estado'], 'inconclusivo'), x['detalhe'] if x else 'região não comparada', pedido=z['id'], metodo='malha, pesos, cor e movimento relidos da partida e da exportação'))
        if not z['protege']:
            dito = str(z['sem_protecao'] or '').strip()
            r.append(_item('regressao', 'protecao', '', *(('aprovado', dito) if len(dito) >= 40 else ('inconclusivo', 'nenhuma região protegida nem motivo escrito em `sem_protecao`')), pedido=z['id'], metodo='motivo escrito antes da edição'))
    r.append(_alcance(planos, arquivos, laudo.get('aceitas') or [], any(x.get('estado') == 'ausente' for L in (laudo.get('protecoes') or {}).values() for x in L)))
    acao = {c for z in planos for c in z['acao']}
    for c in sorted(acao | {c for a in aprovados for c in a.get('clipes', [])}):      # fora daqui é com a varredura, que mede todo clipe, mudado ou não
        for nome in SERIES:
            r += [_qualidade(nome, c, agora, riot, ps, exageros, D), _regressao(nome, c, agora, riot, bases, exageros, D)]
        r += _relogio(c, agora, bases)
    por = {}
    for x in laudo.get('varredura') or []:
        por.setdefault(x['clipe'] if ':' in x['clipe'] else 'principal:' + x['clipe'], []).append(x['diz'])
    r += [_item('qualidade', 'varredura', c, 'inconclusivo', '; '.join(L), dimensao='defeitos', fase='revisao', evidencia=L, metodo='todo quadro de todo clipe contra o original e a faixa da Riot. As fotos: ./f revisar NOME --fotos 12') for c, L in sorted(por.items())]
    pede = lambda nome, alvo, motivo: _item('qualidade', nome, alvo, 'nao_executado', motivo, dimensao=LEITURAS[nome]['dimensao'], fase='revisao', metodo=LEITURAS[nome]['metodo'], limites='sem medidor: só o revisor independente fecha')
    for c in sorted(acao):
        so = [i for i in r if i['alvo'] == c and i['prova'] == 'qualidade' and i['motivo'].startswith('sem número em nenhuma versão') and SERIES[i['verificacao']]['leitura'] and re.search(SERIES[i['verificacao']]['leitura'], i['motivo'])]
        mudou = (laudo.get('estilo') or {}).get(c)
        r.append(pede('movimento', c, 'falta a leitura do revisor' + (f'. Olhe também o que nenhuma versão tem em número: {", ".join(i["verificacao"] for i in so)}' if so else '') + (f'. O que mais mudou: {mudou}' if mudou else '')) | dict(evidencia=[i['motivo'] for i in so]))
    for nome, v in LEITURAS.items():
        if v['muda']:
            M = [a['arquivo'] for a in arquivos if set(a['tipos']) & set(v['muda'])]
            r.append(pede(nome, '', 'falta a leitura do revisor. Mudaram ' + ', '.join(M[:4])) if M else pede(nome, '', '') | dict(estado='nao_aplicavel', bloqueia=False, motivo='nenhum arquivo destes mudou desde a partida: ' + ', '.join(v['muda']) + '. O que já existia fica com a passagem cega'))
    r += proporcoes.julgar(planos, partidas, aprovados, blob.get('proporcoes'), arquivos, [a for a in laudo.get('aceitas') or [] if a.get('marca') == blob.get('marca')], _item)
    soltos = [a['arquivo'] for a in arquivos if not a['tipos']]
    r.append(_item('regressao', 'dependencias', '', 'inconclusivo' if soltos else 'aprovado', 'mudou fora do mapa de dependências: ' + ', '.join(soltos[:4]) if soltos else f'{len(arquivos)} arquivos mudados, todos com destino conhecido', metodo='hash de cada arquivo da partida contra a exportação', evidencia=arquivos[:40]))
    r += [_historico(a, laudo, planos) for a in aprovados]
    for prova, nome in (('regressao', 'regressoes'), ('regressao', 'estrutura'), ('qualidade', 'cobertura'), *(() if sintetico else (('qualidade', 'integridade'), ('qualidade', 'pacote')))):
        x = next((i for i in laudo['itens'] if i['nome'] == nome), None)
        r.append(_item(prova, nome, '', 'nao_executado' if x is None else {True: 'aprovado', False: 'reprovado'}.get(x['ok'], 'inconclusivo'), 'não está no laudo' if x is None else str(x['detalhe']), evidencia=dict(lista=list((x or {}).get('lista') or [])[:20]), metodo='./f validar'))
    r += [_item('qualidade', n, '', 'nao_executado', m, dimensao='revisao', fase='revisao') for n, m in (('revisao_cega', 'falta a primeira passagem do revisor'), ('revisao_informada', 'falta a segunda passagem do revisor'))]
    ids = [i['id'] for i in r]
    if rep := sorted({i for i in ids if ids.count(i) > 1}):
        raise ValueError(f'verificações repetidas: {", ".join(rep[:4])}')
    return r


# ------------------------------------------------------------------ as duas passagens
def quadros(p, m):
    """{clipe: quantos quadros} da versão `m`, pela validação dela. Vazio se ela não foi medida."""
    blob = ler(p / BLOB) or {}
    return {c: v['quadros'] for c, v in blob['versoes']['exportacao']['clipes'].items()} if blob.get('marca') == m else {}


NUMERO = r'(?<![A-Za-zÀ-ÿ_\d])[qQ]?(\d+)'            # o 1 de attack1 não é quadro


def quadro_fora(citados, clipes, Q, numero=NUMERO, todos=False):
    """None, ou o motivo: um quadro citado que não existe no clipe dele.

    O número vale para o clipe dito antes ("run 0-2, idle1 0-42") ou logo depois ("quadro 42 da idle1"); sem nome, vale para CADA clipe de `clipes`.
    `todos`: cada clipe precisa do seu número. Sem clipe conhecido, vale o mais longo da ação."""
    if not Q:
        return None
    pedidos = {str(x).rpartition(':')[2].lower(): k for x in clipes or [] if (k := achar_clipe(x, Q))}
    C = list(dict.fromkeys(pedidos.values()))
    nomes = {c.partition(':')[2].lower(): c for c in Q if c not in C} | pedidos | {c.partition(':')[2].lower(): c for c in C}
    nome = '|'.join(map(re.escape, sorted(nomes, key=len, reverse=True)))
    ditos, soltos, atual = {}, [], None
    for g in re.finditer(rf'(?<!\w)(?P<clipe>{nome})(?!\w)|(?P<quadro>{numero})', str(citados), re.I):
        if g['clipe']:
            atual = nomes[g['clipe'].lower()]
            continue
        depois = re.match(rf'\s*(?:d[aeo]|n[ao]|em)\s+(?:clipe\s+)?({nome})(?!\w)', str(citados)[g.end():], re.I)
        dele = nomes[depois[1].lower()] if depois else atual
        (ditos.setdefault(dele, []) if dele else soltos).extend(int(x) for x in re.findall(r'\d+', g['quadro']))
    if not ditos and not soltos:
        return 'nenhum número de quadro'
    for c in [*C, *(c for c in ditos if c not in C)]:
        L = ditos.get(c, []) + (soltos if c in C else [])
        if ruim := [x for x in L if x >= Q[c]]:
            return f'quadro {ruim[0]} não existe em {_prefixo(c)}: o clipe vai de 0 a {Q[c] - 1}' + ('. Diga o clipe antes do quadro, como "run 0-2, idle1 0-42"' if len(C) > 1 else '')
        if todos and not L:
            return f'falta o quadro de {_prefixo(c)}'
    n = max(Q.values())
    ruim = [x for x in soltos if x >= n] if not C else []
    return f'quadro {ruim[0]} não existe: o clipe mais longo vai de 0 a {n - 1}' if ruim else None


def achados(c, Q=None):
    """Lista conferida dos achados de uma passagem. Exceção diz o que falta. `Q`: `quadros` da versão."""
    L = c.get('achados')
    if not isinstance(L, list) or not all(isinstance(x, dict) for x in L):
        raise ValueError('`achados` é uma lista, vazia se nada foi visto')
    for x in L:
        if len(str(x.get('onde') or '')) < 15 or not re.search(r'\d', str(x.get('quadros') or '')) or not x.get('regiao') or x.get('gravidade') not in ('bloqueante', 'observacao'):
            raise ValueError(f'achado incompleto: {x}. Use regiao, quadros, onde (o que se vê) e gravidade bloqueante ou observacao')
        if x := quadro_fora(x['quadros'], (), Q):
            raise ValueError(f'achado com {x}')
    return [{k: x[k] for k in ('regiao', 'quadros', 'onde', 'gravidade', 'imagem', 'preexistente') if k in x} for x in L]


def leituras(p, c, midia, desde=0, Q=None):
    """Respostas do revisor ao que não tem norma ou medidor, presas ao hash da imagem ou do vídeo que ele cita. `midia(f)`: quantos quadros o arquivo mostra, 0 se não se decodifica. `desde`: hora do pacote que ele devia mostrar. `Q`: `quadros` da versão."""
    L = c.get('leituras') or []
    if not isinstance(L, list) or not all(isinstance(x, dict) for x in L):
        raise ValueError('`leituras` é uma lista de objetos')
    r = []
    for x in L:
        f = (p / str(x.get('imagem') or '')).resolve()
        if x.get('verificacao') not in {*SERIES, *LEITURAS, 'varredura', 'contorno', 'variantes', 'achado', 'pintura', 'proporcao'} or x.get('resposta') not in ('ok', 'defeito') or len(str(x.get('onde') or '')) < 30 or not re.search(r'\d', str(x.get('quadros') or '')):
            raise ValueError(f'leitura incompleta: {x}. Use verificacao, clipes, resposta ok ou defeito, quadros, onde (30 letras ou mais) e imagem')
        if not midia(f) or not any(f.is_relative_to((p / d).resolve()) for d in ('trabalho', 'entrega')):
            raise ValueError(f'leitura sem imagem nem vídeo da rodada que se decodifique: {x.get("imagem")}')
        citados = [str(y).rpartition(':')[0] for y in x.get('clipes') or []] if x['verificacao'] == 'pintura' else x.get('clipes')      # ali o alvo é clipe:região.medida_lado
        if fora := quadro_fora(x['quadros'], citados, Q, todos=True):
            raise ValueError(f'leitura de {x["verificacao"]}: {fora}')
        if f.stat().st_mtime < desde:
            raise ValueError(f'leitura com imagem mais velha que o pacote: {x.get("imagem")}')
        r.append({k: x[k] for k in ('verificacao', 'resposta', 'quadros', 'onde', 'imagem')} | dict(clipes=[c if ':' in c else 'principal:' + c for c in x.get('clipes') or []], sha=sha(f)))
    return r


def _fecha(b, c):
    """A cega `b` e a crítica `c` são do mesmo revisor independente, sobre a mesma construção, nesta ordem? Registro sem geração não prova."""
    return b.get('independente') is True and bool(c.get('geracao')) and all(b.get(k) == c.get(k) for k in ('quem', 'marca', 'geracao')) and b['quando'] <= c['quando']


def passagens(e, m, selo_cego, selo_informado):
    """-> (cegas desta construção, as de revisor independente, críticas desta construção, as críticas que fecham o par). Os selos vêm de `estado.selos` e mudam quando o pacote é refeito."""
    C = [c for c in e.get('cegas', []) if c['rodada'] == selo_cego and c['marca'] == m]
    I = [c for c in e.get('criticas', []) if c.get('rodada') == selo_informado and c['marca'] == m]
    return C, [c for c in C if c.get('independente') is True], I, [c for c in I if any(_fecha(b, c) for b in C)]


def revisar(p, itens, e, m, selo_cego, selo_informado):
    """Preenche os itens da fase `revisao`. A segunda passagem só vale do mesmo revisor, depois da primeira, na mesma construção."""
    C, fora, I, vale = passagens(e, m, selo_cego, selo_informado)
    graves = [x for c in [*e.get('cegas', []), *e.get('criticas', [])] if c['marca'] == m for x in c.get('achados') or [] if x['gravidade'] == 'bloqueante']      # da versão, com qualquer mídia: trocar a imagem não apaga
    nesta = [c for c in e.get('criticas', []) if c['marca'] == m]              # o "não" e o defeito também ficam: valem com qualquer mídia, de qualquer revisor, até a versão mudar
    por = {i['id']: i for i in itens}

    def poe(i, estado, motivo, **k):
        i.update(estado=estado, motivo=motivo, bloqueia=estado != 'aprovado', **k)
    if graves:
        poe(por['qualidade:revisao_cega'], 'reprovado', '; '.join(f'{x["regiao"]}, quadros {x["quadros"]}: {x["onde"]}' for x in graves[:4]), evidencia=dict(achados=graves))
    elif C:
        poe(por['qualidade:revisao_cega'], *(('aprovado', 'revisor independente sem achado bloqueante: ' + ', '.join(c['quem'] for c in fora)) if fora else ('inconclusivo', 'só há autorrevisão, que não aprova: diga ao dono que faltou revisor independente')))
    if I:
        poe(por['qualidade:revisao_informada'], *(('aprovado', 'o mesmo revisor confrontou o pedido') if vale else ('inconclusivo', 'a segunda passagem precisa ser do revisor independente que fez a primeira, depois dela')))
    for i in itens:
        if i['fase'] != 'revisao':
            continue
        if i['prova'] == 'pedido':
            n = int(i['alvo']) if i['verificacao'] == 'rejeicao' else None
            L = [r for c in vale for r in c['respostas'] if r['item'] == i['pedido'] and r['pergunta'] == 'defeito_do_pedido' and r.get('retorno') == n and r['resposta'] != 'nao_da_para_ver']
            ruim = [r for c in nesta for r in c['respostas'] if r['item'] == i['pedido'] and r['pergunta'] == 'defeito_do_pedido' and r.get('retorno') == n and (r['resposta'] == 'nao' or r['resposta'] == 'igual_ao_original' and not i['evidencia']['igual_serve'])]
            presos = [por[f'pedido:{v.partition(":")[0]}:{i["pedido"]}:{v.partition(":")[2]}'] for v in i['evidencia']['verifica'] if v != 'visual']
            if falhou := [x['id'] for x in presos if x['estado'] != 'aprovado']:
                poe(i, 'reprovado', f'{i["motivo"].partition(": falta")[0]}: não passou {falhou[0]}')
            elif ruim or L:
                r = (ruim or L)[-1]
                poe(i, 'reprovado' if ruim else 'aprovado', f'quadros {r["quadros"]}: ' + ('igual ao original não prova mudança. ' if ruim and r['resposta'] == 'igual_ao_original' else '') + (r.get('onde') or ''), limites='igual ao original' if r['resposta'] == 'igual_ao_original' else '')
        elif i['verificacao'] in {*LEITURAS, 'achado'} or i['estado'] == 'inconclusivo' and i['evidencia']:      # o olho julga o que não tem medidor ou um número que existe, nunca um número que falta
            alvo = i['alvo'] if ':' in i['alvo'] or not i['alvo'] else 'principal:' + i['alvo']
            L = [x for c in vale for x in c.get('leituras') or [] if x['verificacao'] == i['verificacao'] and (alvo in x['clipes'] or not alvo) and (p / x['imagem']).is_file() and sha(p / x['imagem']) == x['sha']]
            if L:
                x = next((x for x in L if x['resposta'] == 'defeito'), L[-1])
                poe(i, 'reprovado' if x['resposta'] == 'defeito' else 'aprovado', f'revisor, quadros {x["quadros"]}: {x["onde"]}. Antes da leitura: {i["motivo"]}')
    for x in [x for c in nesta for x in c.get('leituras') or [] if x['resposta'] == 'defeito']:
        L = [i for i in itens if i['verificacao'] == x['verificacao'] and i['prova'] != 'pedido' and (i['prova'] == 'qualidade' or i['fase'] == 'revisao')
             and (not i['alvo'] or (i['alvo'] if ':' in i['alvo'] else 'principal:' + i['alvo']) in x['clipes'])]
        for i in L or [por['qualidade:revisao_informada']]:                     # sem item próprio, o defeito fica na passagem
            if i['estado'] != 'reprovado' and i['origem'] != 'exagero':          # o que o dono pediu por escrito não é do revisor
                poe(i, 'reprovado', f'revisor viu defeito em {x["verificacao"]}, quadros {x["quadros"]}: {x["onde"]}')
    return itens


def anteriores(e, m):
    """Achado bloqueante de outra versão fica de pé até um revisor independente, depois da passagem cega dele, olhar uma versão mais nova e dizer que saiu."""
    cegas, criticas = e.get('cegas', []), e.get('criticas', [])
    firme = lambda c: any(_fecha(b, c) for b in cegas)
    fechados = {a for c in criticas if c['marca'] != m and firme(c) for x in c.get('leituras') or [] if x['verificacao'] == 'achado' and x['resposta'] == 'ok' for a in x['clipes']}
    r = {}
    for c in [*cegas, *criticas]:
        for x in c.get('achados') or [] if c['marca'] != m else ():
            alvo = f'achado:{selo([c["marca"], x])[:8]}'
            if x['gravidade'] == 'bloqueante' and alvo not in fechados:
                r[alvo] = _item('qualidade', 'achado', alvo, 'nao_executado', f'visto em versão anterior, falta dizer se saiu: {x["regiao"]}, quadros {x["quadros"]}: {x["onde"]}', dimensao='revisao', fase='revisao', evidencia=x, metodo='olhe a mesma região e os mesmos quadros')
    return list(r.values())


def cobertura(itens):
    """Contas separadas por prova: o que se aplica, o que rodou e o que passou não são a mesma coisa."""
    r = {}
    for p in PROVAS:
        L = [i for i in itens if i['prova'] == p]
        n = {s: sum(i['estado'] == s for i in L) for s in ESTADOS}
        r[p] = dict(esperados=len(L), aplicaveis=len(L) - n['nao_aplicavel'], executados=n['aprovado'] + n['reprovado'], **n, para_o_revisor=sum(i['fase'] == 'revisao' and i['bloqueia'] for i in L))
    return r


def problemas(itens, revisao=False):
    """-> o que impede, uma linha por verificação e estado. Prova sem nada aprovado não passa, mesmo sem reprovação."""
    grupos = {}
    for i in itens:
        if i['bloqueia'] and (revisao or i['fase'] == 'tecnica'):
            grupos.setdefault((i['prova'], i['verificacao'], i['pedido'] or '', i['estado'], i['origem'] or ''), []).append(i)
    r = []
    for (prova, nome, pedido, estado, origem), L in grupos.items():
        alvo = lambda i: i['alvo'].removeprefix('principal:')
        r.append(' '.join(filter(None, (prova, nome, pedido))) + f': {estado}' + (', já vinha da partida' if origem == 'partida' else '') + f'. {alvo(L[0])}{": " if L[0]["alvo"] else ""}{L[0]["motivo"]}'
                 + (f' (e {", ".join(map(alvo, L[1:5]))}{"..." if len(L) > 5 else ""})' if len(L) > 1 else ''))
    for p in PROVAS:
        if not any(i['prova'] == p and i['estado'] == 'aprovado' for i in itens) and (revisao or any(i['prova'] == p and i['fase'] == 'tecnica' for i in itens)):
            r.append(f'prova de {p} sem nenhuma verificação aprovada')
    if not any(i['prova'] == 'regressao' and i['verificacao'] in SERIES and i['estado'] in ('aprovado', 'reprovado') and (i['evidencia'] or {}).get('comparadas') for i in itens):
        r.append('prova de regressao sem nenhuma série comparada com a partida ou com versão aprovada')
    return r


def pendentes(itens):
    """O que a segunda passagem precisa responder em `leituras`, uma entrada por verificação: [{verificacao, clipes, porque, como, casos}]. `casos`: o que olhar em cada clipe, quando não é o mesmo em todos."""
    r = {}
    for i in itens:
        if i['fase'] == 'revisao' and i['prova'] != 'pedido' and i['bloqueia'] and not i['verificacao'].startswith('revisao_'):
            x = r.setdefault((i['verificacao'], i['alvo'] if i['verificacao'] == 'achado' else ''), dict(verificacao=i['verificacao'], clipes=[], porque=i['motivo'], como=i['metodo']))
            x['clipes'] += [i['alvo']] if i['alvo'] and i['alvo'] not in x['clipes'] else []
            x.setdefault('casos', {})[i['alvo']] = i['motivo']
    return [{k: v for k, v in x.items() if k != 'casos' or len(set(v.values())) > 1} for x in r.values()]


def fontes():
    """Limite cujo trecho de origem sumiu do repositório: o número ficou sem dono."""
    r = []
    for arq, trecho in sorted({v['fonte'] for v in SERIES.values()}):
        f = RAIZ / arq
        if not f.is_file() or trecho not in f.read_text(encoding='utf8'):
            r.append(f'limite sem fonte: {arq} não traz mais {trecho!r}')
    return r


# ------------------------------------------------------------------ aprovações guardadas e tentativas
def guardar_aprovado(p, i, m):
    """Congela o que foi medido na versão que o dono aprovou. None se aquela versão não foi validada."""
    v, blob = ler(p / 'trabalho/validacao.json') or {}, ler(p / BLOB)
    if v.get('marca') != m or not blob or (v.get('integral') or {}).get('sha') != sha(p / BLOB) or i not in blob['planos']:
        return None
    plano = ler(p / PASTA / blob['planos'][i]['arquivo']) or {}
    C = sorted(plano.get('acao', {}))
    x = dict(id=i, fala=plano.get('fala', ''), marca=m, origem='trabalho/pacote/', manifesto=blob['catalogo']['exportacao']['manifesto'], clipes=C, criterios=plano.get('criterios', []), dados=recortar(blob['versoes']['exportacao'], C), proporcoes=(blob.get('proporcoes') or {}).get('exportacao'))
    f = f'aprovados/{i}.json'
    return dict(arquivo=f, sha=gravar(p / PASTA / f, x))


def aprovacoes(p, e, fora):
    """O que o dono aprovou por último, com a medida guardada se houver. `fora`: pedidos que esta entrega já julga."""
    r = []
    for x in e['pedidos']:
        if x['situacao'] != 'aprovado' or x['id'] in fora:
            continue
        ref = next((v for v in reversed(e['vereditos']) if v['id'] == x['id'] and v['juizo'] == 'aprovado'), {}).get('medidas')
        f = ref and p / PASTA / ref['arquivo']
        dito = dict(id=x['id'], fala=x['fala'], clipes_do_pedido=list(x.get('clipes') or []))      # com ou sem medida, a aprovação continua presa ao que o dono disse
        r.append(dito if not ref else dito | ler(f) | dict(evidencia=ref) if f.is_file() and sha(f) == ref['sha'] else dict(id=x['id'], erro='medida da versão aprovada ausente ou alterada'))
    return r


def _placar(itens):
    """[quantos impedem, quanto os critérios ainda estão fora da faixa]"""
    longe = 0.
    for i in itens:
        if i['verificacao'] == 'criterio' and i['estado'] == 'reprovado':
            (a, b), v = i['criterio']['faixa'], i['evidencia']['agora']
            longe += max(a - v, v - b) / max(b - a, 1e-6)
    return [sum(i['bloqueia'] and i['fase'] == 'tecnica' for i in itens), round(longe, 2)]


def tentativas(p, planos):
    """As versões medidas sob estas mesmas causas. Causa nova zera a conta; exagero ou releitura, não."""
    x = ler(p / PASTA / 'tentativas.json') or {}
    return x.get('versoes', []) if x.get('causas') == [z['causa'] or z['direcao'] for z in planos] else []          # criação não tem causa: a tentativa é a direção


def anotar(p, planos, m, itens):
    L = [x for x in tentativas(p, planos) if x['marca'] != m] + [dict(marca=m, placar=_placar(itens))]
    gravar(p / PASTA / 'tentativas.json', dict(causas=[z['causa'] or z['direcao'] for z in planos], versoes=L))


def parado(L):
    """As últimas versões não melhoraram o melhor placar de antes delas, e ainda há o que impede?"""
    if len(L) <= SEM_PROGRESSO:
        return False
    P = [tuple(x['placar']) for x in L]
    return min(P[-SEM_PROGRESSO:]) >= min(P[:-SEM_PROGRESSO]) and P[-1][0] > 0


# ------------------------------------------------------------------ montar em `validar`, refazer no portão
def abrir(p, e, invs):
    """-> (planos, partidas, aprovados, erros)"""
    erros, planos, partidas = fontes(), [], []
    for x in e['pedidos']:
        if x['id'] in invs:
            z, q, L = abrir_plano(p, x, e, invs[x['id']])
            erros += L
            if z:
                planos.append(z); partidas.append(q)
    return planos, partidas, aprovacoes(p, e, set(invs)), erros


def resolver(p, planos, partidas, invs):
    """{pedido: (estado, motivo)}. Valem as três consultas: a de antes da edição, a do plano (com as referências externas) e a da partida, quando ela é outro projeto."""
    r = {}
    for z, q in zip(planos, partidas):
        L = [reconferir(p, g) for g in (invs[z['id']].get('catalogo'), z['catalogo'])]
        if q['origem'] != 'agora':
            s, motivo = reconferir(Path(q.get('pasta') or q['origem']), q.get('catalogo'))
            L.insert(0, (s, f'versão de partida {q["origem"]}: {motivo}'))
        r[z['id']] = next((x for x in L if x[0] != 'aprovado'), L[-1])
    return r


def recusas(p, planos, partidas, invs):
    """O que impede qualquer comparação, uma linha por pedido."""
    return [f'{i}: COMPARAÇÃO RECUSADA, catálogo {s}: {motivo}' for i, (s, motivo) in resolver(p, planos, partidas, invs).items() if s != 'aprovado']


def vincular(p, pasta, base):
    """A versão em `pasta` tem registro? -> (nome, motivo). Vale o pacote de um projeto que o catálogo resolve para o mesmo slot de `base`, ou os bytes de uma versão que este projeto congelou."""
    p, pasta = Path(p), Path(pasta).resolve()
    dono = next((d for d in pasta.parents if (d / 'skin.toml').is_file()), None)
    if dono and pasta == dono / 'trabalho/pacote':
        r = consultar(dono)
        if r['estado'] != 'ok':
            return None, r['motivo']
        slots = lambda L: {x['id'] for x in L if x['papel'].startswith('partida')}
        return (f'{dono.name}, exportação {selo(manifesto(dono))}', '') if slots(r['registros']) == slots(base['registros']) else (None, f'{dono.name} parte de {", ".join(sorted(slots(r["registros"])))}, outro slot')
    if not pasta.is_dir():
        return None, 'só a pasta do pacote de um projeto ou uma versão congelada têm registro. Um .fantome solto, não'
    dela = {f.relative_to(pasta).as_posix().lower(): sha(f) for f in sorted(pasta.rglob('*')) if f.is_file() and not f.name.startswith('.')}
    s = selo(manifesto(p, True) | dela) if dela else None
    for f in sorted((p / PASTA).glob('*/*.json')):
        x = ler(f) if f.name.startswith('partida_') or f.parent.name == 'aprovados' else None
        if x and s == (x['manifesto'] if isinstance(x['manifesto'], str) else selo(x['manifesto'])):
            return f'{f.parent.name}/{f.stem}, versão congelada', ''
    return None, 'os arquivos não são os de nenhuma versão congelada deste projeto'


def _proporcoes(p, planos, cfg, original, agora):
    """As duas versões medidas em repouso e onde a nova cai no acervo. A assinatura dele é a própria resposta, fora da do catálogo geral."""
    mapa = modelos(cfg)
    x = dict(campos=proporcoes.campos(), original=proporcoes.medir(mapa, _abre(p, True), original), exportacao=proporcoes.medir(mapa, _abre(p), agora))
    return json.loads(json.dumps(x | dict(avaliacao=proporcoes.situar(proporcoes.origens(planos[0]['catalogo']['registros']), x['exportacao'], completa=not cfg.get('sintetico')))))


def _acervo_mudou(planos, x, itens):
    """O acervo de proporções responde hoje o mesmo que respondeu em `validar`? Só pergunta pelos modelos que esta entrega julga."""
    M = {m for i in itens if i['verificacao'] == 'proporcao' for m in i['evidencia']['modelos']} & (x or {}).get('exportacao', {}).keys()
    if not M:
        return []
    agora = json.loads(json.dumps(proporcoes.situar(proporcoes.origens(planos[0]['catalogo']['registros']), {m: x['exportacao'][m] for m in M})))
    return sorted(m for m in M if agora[m] != x['avaliacao'].get(m))


def montar(p, e, m, laudo, invs, cfg, medidos):
    """Grava o registro da versão. `medidos`: {'original', 'exportacao'} no formato de `normalizar`. -> (referência para o laudo, itens)"""
    planos, partidas, aprovados, erros = abrir(p, e, invs)
    if erros:
        raise ValueError('; '.join(erros))
    agora, original = manifesto(p), manifesto(p, True)
    arquivos = mudancas(partidas, agora, cfg, tocados(p, cfg))
    blob = dict(esquema=ESQUEMA, registro=REGISTRO, marca=m, ferramenta=laudo['ferramenta'], planos={z['id']: invs[z['id']]['plano'] for z in planos}, catalogo=versoes(planos, partidas, aprovados, original, agora, m), versoes=medidos,
                proporcoes=_proporcoes(p, planos, cfg, original, agora))
    itens = registro(planos, partidas, aprovados, arquivos, blob, laudo, resolver(p, planos, partidas, invs), cfg.get('sintetico'))
    blob |= dict(itens=itens, cobertura=cobertura(itens))
    anotar(p, planos, m, itens)
    return dict(sha=gravar(p / BLOB, blob)), itens


@conferencia()
def conferir(p, e, m, laudo, invs, cfg, selos=None):
    """Refaz tudo pelo disco, com cada arquivo lido de verdade uma vez, sem confiar na cache de hashes: planos, catálogo, hashes, itens e estados. `selos` (cego, informado) inclui as duas passagens. -> (erros, avisos, itens)"""
    planos, partidas, aprovados, erros = abrir(p, e, invs)
    ref, blob, refaz = laudo.get('integral') or {}, ler(p / BLOB), f'. Rode ./f validar {p.name}'
    if erros or not planos:
        return erros or ['nenhum plano integral para conferir'], [], []
    if not blob or ref.get('sha') != sha(p / BLOB):
        return ['registro integral ausente ou alterado' + refaz], [], []
    if (blob.get('esquema'), blob.get('registro'), blob.get('marca'), blob.get('ferramenta')) != (ESQUEMA, REGISTRO, m, laudo.get('ferramenta')):
        return ['registro integral de outra versão' + refaz], [], []
    agora, original = manifesto(p), manifesto(p, True)
    if blob['catalogo'] != json.loads(json.dumps(versoes(planos, partidas, aprovados, original, agora, m))):
        return ['o catálogo de versões não corresponde ao disco: original, partida, aprovada ou exportação mudou' + refaz], [], []
    for nome, atual in (('exportacao', agora), ('original', original)):
        if velhos := [k for k, s in blob['versoes'][nome]['arquivos'].items() if atual.get(k) != s]:
            erros.append(f'medida de {nome} feita em outro arquivo: {", ".join(velhos[:3])}' + refaz)
        if velhos := [k for x in ((blob.get('proporcoes') or {}).get(nome) or {}).values() for k, s in x['arquivos'].items() if atual.get(no_disco(k)) != s]:
            erros.append(f'proporções de {nome} medidas em outro arquivo: {", ".join(velhos[:3])}' + refaz)
    if trocou := [z['id'] for z, q in zip(planos, partidas) if q['original'] != selo(original)]:
        erros.append(f'{", ".join(trocou)}: o original mudou desde a partida. Repita a investigação')
    arquivos = mudancas(partidas, agora, cfg, tocados(p, cfg))
    itens = registro(planos, partidas, aprovados, arquivos, blob, laudo, resolver(p, planos, partidas, invs), cfg.get('sintetico'))
    ids = {i['id']: i['estado'] for i in itens}
    if some := sorted({x['id'] for z in planos for x in z['esperados']} - ids.keys()):
        erros.append(f'{len(some)} verificações prometidas no plano não foram montadas: {", ".join(some[:4])}')
    escritos = {i['id']: i['estado'] for i in blob['itens']}
    if dif := sorted(k for k in ids.keys() | escritos.keys() if ids.get(k) != escritos.get(k)):
        erros.append(f'{len(dif)} verificações não correspondem ao registro: {", ".join(dif[:4])}' + refaz)
    if mudou := _acervo_mudou(planos, blob.get('proporcoes'), itens):
        erros.append(f'o acervo de proporções mudou desde a validação, em {", ".join(mudou)}' + refaz)
    if parado(tentativas(p, planos)):
        erros.append(f'{SEM_PROGRESSO} versões seguidas sem progresso com a mesma causa. Pare e entregue o diagnóstico, ou investigue outra causa com --refaz')
    avisos = [f'{i["verificacao"]} em {i["alvo"].removeprefix("principal:")}, {i["motivo"]}' for i in itens if i['prova'] == 'qualidade' and i['motivo'].startswith('sem número em nenhuma versão') and SERIES[i['verificacao']]['leitura'] and re.search(SERIES[i['verificacao']]['leitura'], i['motivo'])]
    avisos += [f'{i["verificacao"]} em {i["alvo"].removeprefix("principal:")}: {i["motivo"]}' for i in itens if i['origem'] == 'exagero' and i['prova'] == 'qualidade']
    avisos += [f'pintura em {_prefixo(i["alvo"])}: {", ".join(i["evidencia"]["sem_numero"])} não guardou esta medida, e a comparação com ela não foi feita' for i in itens if i['prova'] == 'regressao' and i['verificacao'] == 'pintura' and i['evidencia'].get('sem_numero')]
    avisos += [f'proporção: {t}' for i in itens if i['verificacao'] == 'proporcao' and i['prova'] == 'regressao' for t in i['evidencia']['avisos']]
    if selos:
        itens += anteriores(e, m)
        revisar(p, itens, e, m, *selos)
    return erros + problemas(itens, bool(selos)), avisos, itens
