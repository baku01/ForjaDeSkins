"""Acervo de deformação: onde e quando a pele de cada skin da Riot estica, comprime e torce, clipe a clipe. Só entra no lote quando pedido (`--dominios deformacao`).

  preparar(db)                cria as tabelas `idx.def_*`
  calcular(db, slot)          a parte pesada, sem gravar: roda antes de o lote abrir a transação
  indexar(db, slot)           grava o que `calcular` mediu e devolve contagens
  consultar(db, slot, ..)     um slot: do índice ou, no que falta, calculado na hora sem gravar
  padroes(db, ..)             a biblioteca: frequência e distribuições por ação, região, lado, fase, morfologia e função
  evento(db, id, detalhe)     uma ocorrência pelo ID; com detalhe, recalcula o clipe e traz as curvas

A conta é de `deformacoes.medir`. Uma ANÁLISE depende só do que entra nela, e essa é a chave: conteúdo do ANM, do SKL e do SKN (pesos e UV), ritmo do grafo, quadros em que
cada submalha aparece, tamanho das texturas e quais submalhas dividem textura ou material, ciclo, âncora e o código que mede (`MEDIDA`). O medidor recebe marcas neutras (t0, m0)
no lugar dos nomes: cromas dividem a análise, e o nome e o conteúdo reais ficam na aparência de cada slot. Slots com os mesmos usos dividem um CONJUNTO, e nenhum vínculo se perde.

Toda ocorrência é guardada, fraca ou forte, em colunas com 1% de resolução. O valor cheio e o resto da ficha saem de novo com `detalhe`, pelo mesmo ID.
SINAL é cada coisa que o medidor tentou ler (uma região, um osso, uma cadeia), com o estado: medido, oculto, ausente ou inconclusivo. É ele que diz quem entra no denominador:
medido e sem ocorrência é zero de verdade; o que não foi lido não é zero.

OCORRÊNCIA é deformação medida. EVENTO DO GRAFO é o que o arquivo do jogo dispara (encaixe de osso, peça que some): sai à parte.
Clipe que não deu para medir fica com o motivo e fora do denominador. Clipe medido sem ocorrência entra nele. São números, não leitura artística.
"""
import ast
import hashlib
import itertools
import json
import re
import unicodedata
import zlib
from collections import Counter, OrderedDict, defaultdict
from pathlib import Path

import numpy as np

from . import acervo_forma as af, acervo_movimento as am, catalogo
from .base import cor, medir as bm
from .catalogo_termos import normal
from .malha import Malha
from .medidas import entre

TABELAS = dict(
    def_analises='n INTEGER PRIMARY KEY, chave TEXT UNIQUE, versao TEXT, conteudo TEXT, rig TEXT, malha TEXT, ritmo INTEGER, visibilidade TEXT, superficie TEXT, ancora REAL, quadros INTEGER, ciclo INTEGER, alvos INTEGER, resumo BLOB, sinais BLOB, dados BLOB',
    def_alvos='n INTEGER PRIMARY KEY, chave TEXT UNIQUE, dados BLOB',
    def_conjuntos='n INTEGER PRIMARY KEY, chave TEXT UNIQUE, grafo TEXT',
    def_usos='conjunto INTEGER, clipe TEXT, nomes TEXT, categoria TEXT, analise INTEGER, motivo TEXT, composicao TEXT, trilha TEXT, mascara TEXT, eventos TEXT, PRIMARY KEY(conjunto, clipe)',
    def_aparencias='n INTEGER PRIMARY KEY, chave TEXT UNIQUE, dados BLOB',
    def_slots='ch TEXT, skin INTEGER, assinatura TEXT, versao TEXT, estado TEXT, conjunto INTEGER, aparencia INTEGER, dados TEXT, PRIMARY KEY(ch, skin)')
SEM_ROWID = ('def_usos', 'def_slots')
INDICES = ('def_por_analise ON def_usos(analise)', 'def_por_conjunto ON def_slots(conjunto)')
FALHAS = (*am.FALHAS, RuntimeError, AttributeError, StopIteration, MemoryError)
DO_GRAFO = ('SubmeshVisibility', 'JointSnap')           # os eventos do grafo que mudam a pose ou o que aparece
GIRO = 15.                                              # graus: abaixo disto a região conta como parada (o corte de rotação do medidor)
MEDIDOR = Path(__file__).with_name('deformacoes') / 'medir.py'
REGIOES = dict(peito=('tronco',), torax=('tronco',), costas=('tronco',), lombo=('tronco',), coluna=('tronco',), bacia=('quadril',), pelve=('quadril',), rosto=('cabeca',), perna=('coxa', 'canela', 'pe'),
               joelho=('coxa', 'canela'), cotovelo=('braco', 'antebraco'), ombro=('braco', 'tronco'), punho=('antebraco', 'mao'), tornozelo=('canela', 'pe'))
INF = float('inf')
BORDAS = dict(fase=np.linspace(0, 1, 21), forma=np.linspace(0, 1, 11), atraso_ms=np.array([-INF, -400, -200, -100, -50, -17, 17, 50, 100, 200, 400, INF]),
              duracao_ms=np.array([0, 34, 50, 67, 100, 150, 200, 300, 450, 700, 1000, 1500, 3000, INF]), anisotropia=np.array([1, 1.1, 1.25, 1.5, 2, 3, 5, 10, INF]))
PELE = ('extensao', 'compressao')
DE_GIRO = ('rotacao', 'torcao')
LEITURA = dict(alongamento=('alongamento', 'soma'))     # tipo de ocorrência -> propriedades dos sinais que a geram. Os outros têm o mesmo nome
SO_SINAL = ('soma', '_segura_pele')                     # não são tipo de ocorrência: a da soma sai como alongamento
RAZAO, GRAUS = np.array([0, .075, .1, .15, .2, .3, .5, .75, 1, 1.5, 2, 3, 5, INF]), np.array([0, 15, 25, 35, 50, 70, 90, 120, 180, 360, INF])
LIMITES = ['frequência e distribuição situam, não aprovam: nada aqui diz se a deformação é boa ou se foi escolha do artista',
           'região vem do nome do osso e dos pesos', 'clipe aditivo ou mascarado é medido sozinho, sem o que toca por baixo, e fica fora dos padrões',
           'troca de forma por nível, física e shader do cliente não entram']


# ------------------------------------------------------------------ versão
def _assinatura(*raizes):
    """Assinatura do código que as raízes (arquivo, símbolo) alcançam, como `acervo_movimento._alcance`, mas a partir de qualquer módulo."""
    pasta, vistos, fila = Path(__file__).resolve().parent, {}, [(p.resolve(), n) for p, n in raizes]
    while fila:
        x = fila.pop()
        if x not in vistos:
            vistos[x], cita = am._ler_codigo(*x)
            fila += cita
    h = hashlib.blake2b(digest_size=5)
    for (p, nome), codigo in sorted(vistos.items(), key=lambda x: (str(x[0][0]), x[0][1])):
        if codigo:
            h.update(f'{p.relative_to(pasta)}:{nome}:{codigo}'.encode())
    for p in sorted(pasta.glob('forja_nucleo*')):
        h.update(p.read_bytes())
    return h.hexdigest()


def _detector():
    """Assinatura dos arquivos inteiros do medidor: `medir.py` e tudo o que ele importa da pasta dele, por mais longe que esteja. Comentário não conta; o que o arquivo cita fora da pasta entra por `_assinatura`."""
    vistos, fila = {}, [MEDIDOR]
    while fila:
        p = fila.pop()
        if p in vistos or not p.is_file():
            continue
        arvore = ast.parse(p.read_text(encoding='utf8'))
        vistos[p] = ast.dump(arvore)
        for x in ast.walk(arvore):
            if isinstance(x, ast.ImportFrom) and x.level == 1:
                fila += [p.with_name(n + '.py') for n in ([x.module.split('.')[0]] if x.module else [y.name for y in x.names])]
    return hashlib.blake2b(json.dumps(sorted((p.name, x) for p, x in vistos.items())).encode(), digest_size=5).hexdigest(), sorted(p.name for p in vistos)


def impedimento():
    """Por que não dá para medir agora, ou None. O lote pergunta antes de começar, para não marcar falha em cada slot."""
    if not MEDIDOR.is_file():
        return 'forja/deformacoes/medir.py ausente: nada foi medido'
    global _medir
    if _medir is None:
        try:
            from .deformacoes.medir import medir
        except Exception as e:                          # módulo de outro dono, pode estar no meio de uma edição
            return f'o medidor não abre: {type(e).__name__}: {str(e)[:160]}'
        if _detector()[0] != DETECTOR[0]:               # o código carregado precisa ser o que assina as análises
            return 'o medidor mudou depois que este processo abriu: rode de novo'
        _medir = medir


_medir = None


def _medidor():
    if motivo := impedimento():
        raise RuntimeError(motivo)
    return _medir


# ------------------------------------------------------------------ guardar uma análise
# Tempos em quadros, exatos. Reais em degraus de 1% do valor, ou o piso ao lado, o que for maior.
INTEIROS = ('inicio', 'ate_o_pico', 'dura', 'volta', 'n_picos', 'atraso_quadros', 'meia_altura', 'tempo_acima', 'faces')
REAIS = dict(intensidade=1e-3, outro_desvio=1e-3, area_m2=1e-7, p95=1e-3, du=1e-3, dv=1e-3, integral=1e-4)       # piso de cada um, na unidade dele
LINEARES = dict(angulo=1., direcao1=1., direcao2=1., dominancia=.02)                                              # degrau fixo
NOMES = ('tipo', 'regiao', 'lado', 'submalha', 'osso', 'cadeia', 'atraso_osso', 'estado', 'motivos')
MARCAS = ('candidato', 'inicio_aberto', 'fim_aberto', 'inverte', 'constante', 'periodo_curto')
COLUNAS = (*NOMES, *INTEIROS, *REAIS, *LINEARES, 'marcas')
ESTADOS = ('medido', 'oculto', 'ausente', 'inconclusivo')
NADA, PASSO = -32768, .02


def _curto(x):
    if isinstance(x, dict):
        return {str(k): _curto(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, np.ndarray)):
        return [_curto(v) for v in x]
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, (float, np.floating)):
        return float(f'{x:.4g}') if np.isfinite(x) else None
    return int(x) if isinstance(x, np.integer) else x


def _fechar(cabeca, colunas):
    """Cabeçalho JSON e colunas de inteiros de 16 bits -> bytes"""
    A = np.array(colunas, float).reshape(len(colunas), -1)
    if A.size and (A.min() < NADA or A.max() > 32767):
        raise ValueError('número fora da faixa do índice')
    c = json.dumps(cabeca, ensure_ascii=False, separators=(',', ':')).encode()
    return zlib.compress(len(c).to_bytes(4, 'little') + c + b''.join(x.tobytes()[i::2] for x in A.astype('<i2') for i in (0, 1)), 9)


def _abrir(b, k):
    """-> (cabeçalho, k colunas)"""
    b = zlib.decompress(b)
    i = 4 + int.from_bytes(b[:4], 'little')
    x = np.frombuffer(b, np.uint8, offset=i).reshape(k, 2, -1)
    return json.loads(b[4:i]), (x[:, 1].astype(np.uint16) << 8 | x[:, 0]).view(np.int16)


def _degrau(v, piso):
    with np.errstate(invalid='ignore'):
        v = np.arcsinh(np.asarray(v, float) / piso) / PASSO
    return np.where(np.isfinite(v), np.rint(v), NADA)


def _valor(c, piso):
    return np.where(c == NADA, np.nan, np.sinh(c * PASSO) * piso)


def _campos(e, n):
    """Uma ocorrência do medidor nos campos guardados. O que se refaz por conta (ms, fases, s1, s2, área, anisotropia) não ocupa espaço."""
    P = e['quadros']
    quadros, menos1 = lambda k: None if e.get(k) is None else round(e[k] * e['fps'] / 1000), lambda k: None if e.get(k) is None else e[k] - 1
    dura = quadros('duracao_ms')
    return e | dict(ate_o_pico=(e['pico'] - e['inicio']) % P, dura=dura, volta=None if e['recuperacao'] is None else (e['recuperacao'] - e['inicio']) % P - dura, n_picos=len(e['picos']), atraso_quadros=quadros('atraso_ms'),
                    meia_altura=quadros('meia_altura_ms'), tempo_acima=quadros('tempo_acima_ms'), outro_desvio=menos1('s2' if e['tipo'] == 'extensao' else 's1') if e['tipo'] in PELE else None,
                    du=menos1('u'), dv=menos1('v'), motivos='; '.join(e.get('motivos') or ()) or None, periodo_curto=P < n)


def _em_ordem(r):
    """Todas as ocorrências, na ordem que dá a posição do ID."""
    return sorted(r['ocorrencias'] + r['episodios'], key=lambda e: (e['tipo'], e['regiao'], e['lado'], e['inicio'], e['pico'], e['fim'], e['id']))


def _guardar(L, n):
    """[ocorrência] do medidor -> bytes, na ordem recebida"""
    nomes, F = {None: 0}, [_campos(e, n) for e in L]
    reais = lambda k: np.array([np.nan if e.get(k) is None else e[k] for e in F], float)
    inteiro = lambda v: np.where(np.isfinite(v), np.rint(v), NADA)
    C = [[nomes.setdefault(None if e.get(k) is None else str(e[k]), len(nomes)) for e in F] for k in NOMES] + [[NADA if e.get(k) is None else e[k] for e in F] for k in INTEIROS]
    C += [_degrau(reais(k), piso) for k, piso in REAIS.items()] + [inteiro(reais(k) / d) for k, d in LINEARES.items()] + [[sum(bool(e.get(k)) << i for i, k in enumerate(MARCAS)) for e in F]]
    return _fechar(list(nomes)[1:], C)


def _abrir_eventos(b, linha):
    """bytes -> {campo: coluna}, com tudo o que se deduz. Falta é nan, ou None nos nomes."""
    nomes, A = _abrir(b, len(COLUNAS))
    c, nomes = dict(zip(COLUNAS, A)), np.array([None, *nomes], object)
    r = {k: nomes[c[k]] for k in NOMES}
    I = {k: np.where(c[k] == NADA, np.nan, c[k]) for k in INTEIROS}
    r |= {k: _valor(c[k], piso) for k, piso in REAIS.items()} | {k: np.where(c[k] == NADA, np.nan, c[k] * d) for k, d in LINEARES.items()}
    r |= {k: (c['marcas'] >> i & 1).astype(bool) for i, k in enumerate(MARCAS)}
    P, ms = linha['quadros'] - r.pop('periodo_curto'), 1e6 / linha['ritmo']                                          # `ritmo` é fps x 1000
    a, m, d = I['inicio'], I['ate_o_pico'], I['dura']
    v = d + I['volta']
    v = np.where(v <= 0, v + P, v)
    r |= dict(inicio=a, pico=(a + m) % P, fim=(a + d - 1) % P, recuperacao=(a + v) % P, n_picos=I['n_picos'], faces=I['faces'], inicio_ms=a * ms, pico_ms=(a + m) % P * ms, duracao_ms=d * ms, recuperacao_ms=(v - m) * ms,
              atraso_ms=I['atraso_quadros'] * ms, meia_altura_ms=I['meia_altura'] * ms, tempo_acima_ms=I['tempo_acima'] * ms, fase=m / np.maximum(d - 1, 1), fase_do_clipe=(a + m) % P / np.maximum(P - 1, 1),
              direcao=np.sign(r['intensidade']))
    x, y, estica = 1 + r['intensidade'], 1 + r.pop('outro_desvio'), r['tipo'] == 'extensao'
    pele = estica | (r['tipo'] == 'compressao')
    s1, s2 = np.where(pele, np.where(estica, x, y), np.nan), np.where(pele, np.maximum(np.where(estica, y, x), 0), np.nan)       # o degrau pode passar do colapso
    with np.errstate(all='ignore'):
        r |= dict(s1=s1, s2=s2, area=s1 * s2, anisotropia=np.where(s2 >= 1e-3, s1 / s2, np.nan), u=1 + r.pop('du'), v=1 + r.pop('dv'))
    return r


def _dicts(c, quais, chave):
    """Linhas escolhidas como dicionários JSON. O ID é a chave da análise e a posição."""
    inteiros = {'inicio', 'pico', 'fim', 'recuperacao', 'n_picos', 'faces', 'direcao'}
    def um(k, x):
        if x is None or isinstance(x, (str, bool, np.bool_)):
            return bool(x) if isinstance(x, np.bool_) else x
        return None if not np.isfinite(x) else int(x) if k in inteiros else float(f'{x:.4g}')
    return [{k: um(k, v[i]) for k, v in c.items()} | dict(id=f'{chave}.{i}') for i in map(int, quais)]


def _trechos(bom):
    """Máscara por quadro -> [[primeiro, último]]"""
    p = np.flatnonzero(np.diff(np.r_[False, bom, False])).reshape(-1, 2)
    return [[int(a), int(b) - 1] for a, b in p]


def _dos_bracos(r):
    """O que o medidor diz dos braços, sem as curvas. As pausas de cada junta viram quantas e quanto somam."""
    def limpa(x):
        if isinstance(x, dict):
            x = {k: limpa(v) for k, v in x.items() if k not in ('curvas', 'pausas')} | ({'n_pausas': len(x['pausas']), 'pausas_ms': sum(p.get('duracao_ms') or 0 for p in x['pausas'])} if isinstance(x.get('pausas'), list) else {})
        return x
    return limpa(r.get('bracos') or {})


def _compactar(r, n):
    """Retorno do medidor com detalhe -> dict(alvos, resumo, sinais, dados), em bytes. `alvos` é quem são os sinais e se repete entre clipes do mesmo rig; `sinais` é o que cada um deu neste clipe."""
    L, S = _em_ordem(r), r['sinais']
    onde = {}
    for i, e in enumerate(L):
        onde.setdefault(e['id'], i)
    repouso = lambda x: x['repouso'] if isinstance(x['repouso'], (int, float)) else 0.
    alvos = [[x['familia'], x['propriedade'], x['alvo'], x['regiao'], x['lado'], x['unidade'], repouso(x), x.get('osso'), x.get('ossos')] for x in S]
    motivos, partes = {None: 0}, {}
    for i, x in enumerate(S):
        if 0 < x['quadros_medidos'] < n:
            partes[i] = _trechos(np.array([v is not None for v in r['curvas']['sinais'][x['id']]]))
    falta = lambda k: [np.nan if x[k] is None else x[k] - repouso(x) for x in S]
    colunas = [[ESTADOS.index(x['estado']) for x in S], [motivos.setdefault(x['motivo'], len(motivos)) for x in S], _degrau(falta('minimo'), 1e-3), _degrau(falta('maximo'), 1e-3)]
    giro = {}
    for e in L:
        if e['tipo'] == 'rotacao':
            giro[e['regiao'], e['lado']] = max(giro.get((e['regiao'], e['lado']), 0.), abs(e['intensidade']))
    regioes = [{k: x.get(k) for k in ('regiao', 'lado', 'extensao', 'compressao', 'torcao_graus', 'pico_rotacao')} | dict(rotacao_graus=giro.get((x['regiao'], x['lado']))) for x in r['regioes']]
    cobertura = {k: v for k, v in r['cobertura'].items() if k not in ('malha', 'limites', 'limiares', 'ancora', 'parametros', 'ossos')}
    sequencias = [{k: v for k, v in x.items() if k in ('regiao', 'tipo', 'ordem', 'intervalo_ms', 'razao')} | dict(de=onde.get(x['de']), para=onde.get(x['para'])) for x in r['sequencias']]
    return dict(alvos=am._pacote(_curto(alvos)), resumo=am._pacote(_curto(dict(bracos=_dos_bracos(r), regioes=regioes, cobertura=cobertura, sequencias=sequencias))),
                sinais=_fechar([list(motivos)[1:], partes], colunas), dados=_guardar(L, n))


def _ciclo(E, pose):
    """O clipe volta ao começo? A regra é a da base (`medir._fecha`): vale pela pose, não pelo que o jogo faz com ele."""
    W, R = pose['W'], np.where(np.linalg.norm(pose['R'], axis=-1, keepdims=True) < 1e-6, [0., 0, 0, 1], pose['R'])
    if len(W) < 6 or not len(E.infl) or not np.isfinite(W).all():
        return False
    return bool(bm._fecha(W[..., :3, 3][:, E.infl] / bm.altura(E, bm.corpo(E)) * 100, entre(R[0], R[-1])[E.infl])[0])


_AQUI = Path(__file__)
DETECTOR = _detector()                                   # (assinatura, arquivos)
MEDIDA = f'def.{DETECTOR[0]}.' + _assinatura((MEDIDOR, 'medir'), (_AQUI.with_name('malha.py'), 'Malha'), (_AQUI.with_name('esqueleto.py'), 'Esqueleto'), (_AQUI.with_name('acervo_movimento.py'), '_pose'),
                                            (_AQUI, '_compactar'), (_AQUI, '_ciclo')) if MEDIDOR.is_file() else 'def.sem-medidor'


# ------------------------------------------------------------------ um slot aberto
_TAMANHOS = {}                                          # conteúdo da textura -> (largura, altura)


def _marcas(valores):
    """Mesma coisa, mesma marca, pela ordem em que aparece."""
    r = {}
    return [None if v is None else r.setdefault(v, len(r)) for v in valores]


class _Slot:
    """Tudo o que uma skin precisa para ser medida. Lê o cliente e o índice, não grava."""

    def __init__(self, db, slot):
        self.db, self.slot, self.nome = db, slot, am._wad_de(db, slot)
        self.w, self.fonte = am._abrir(self.nome)
        if self.w is None:
            raise OSError('sem o WAD local: ' + self.fonte)
        self.rig = am._rig_id(db, self.nome, slot['skl'], gravar=False)
        if self.rig is None or not slot['skn'] or int(slot['skn'], 16) not in self.w.blocos:
            raise KeyError('SKL ou SKN fora do WAD local')
        self.E, skn = am._modelo(self.nome, slot['skl']).E, self.w.ler(int(slot['skn'], 16))
        self.malha, self.m = am._conteudo(skn), Malha(skn, self.E)
        self.L = am._clipes(db, slot)
        x = am._guardado(db, 'mov_grafos', dict(grafo=slot['grafo']), am._fonte_grafo(self.fonte))
        self.grafo = am._abrir_pacote(x['dados']) if x else am._ler_grafo(db, self.w, slot['grafo'])
        self.pais = am._dos_pais(self.L, self.grafo)
        self.some, formas = am._escondidas(self.w, slot)
        self.lacunas = ['formas por nível não aplicadas: só a inicial foi medida'] if formas else []
        por, self.acima = {x['clipe'].lower(): x for x in self.L}, defaultdict(list)
        for x in self.L:
            for y, _ in am._folhas(por, x)[0] if not x['anm'] else ():
                self.acima[y['clipe']].append(x['clipe'])
        self.fichas, self.reais = self._aparencia()
        self.superficie = am._conteudo(json.dumps(self.fichas, sort_keys=True).encode())
        self._lido, self._pele = (None, None), None

    def _aparencia(self):
        """({submalha: ficha neutra para o medidor}, {submalha: nomes e conteúdos reais}). Sem material legível a pele é medida igual, só que em UV e não em texels."""
        fonte, motivo = af._fonte(self.db, self.slot)
        try:
            if fonte is None:
                raise ValueError(motivo)
            F = cor.Ficha(fonte, self.slot['ch'], self.slot['skin'])
            asp = F.aspecto()
            P = af._pintar(F, fonte, asp, self.m.nomes)
        except FALHAS as e:
            self.lacunas.append(f'material e textura: {str(e)[:120] or type(e).__name__}')
            return {}, {}
        if asp['skn'] and fonte.chave(asp['skn']) != int(self.slot['skn'], 16):
            self.lacunas.append('o BIN aponta outra malha que a da base: medida a da base')
        reais = {}
        for n, (t, _, h, falta) in P.items():
            soma = fonte.identidade(t) if t is not None else None
            if soma and soma not in _TAMANHOS:
                try:
                    x = af._textura(fonte.bytes(t))
                    _TAMANHOS[soma] = [x['largura'], x['altura']]
                except FALHAS as e:
                    falta = f'textura ilegível: {str(e)[:80]}'
            try:
                conteudo = am._conteudo(json.dumps(af._curto(af._material(F, h)), sort_keys=True).encode()) if h is not None else None
            except FALHAS:
                conteudo = None
            reais[n] = dict(textura=None if t is None else f'{t:016x}', conteudo_da_textura=soma, tamanho=_TAMANHOS.get(soma), material=None if h is None else f'{h:08x}', conteudo_do_material=conteudo, falta=falta)
        sem = [n for n, x in reais.items() if not x['tamanho']]
        if sem:
            self.lacunas.append(f'sem tamanho de textura em {len(sem)} submalhas')
        fichas = {}
        for n, t, h in zip(reais, _marcas(x['textura'] for x in reais.values()), _marcas(x['material'] for x in reais.values())):
            fichas[n] = dict(material=None if h is None else f'm{h}', textura=None if t is None else f't{t}', tamanho=reais[n]['tamanho'])
        return fichas, reais

    def ancora(self, x):
        """A batida medida na base, no ritmo deste clipe. Só vale se a medida foi feita num esqueleto de mesmo conteúdo."""
        r = self.db.execute('SELECT m.bate_ms, m.fps, m.skl, k.wad FROM medidas m LEFT JOIN campeoes k ON k.ch=m.ch WHERE m.conteudo=?', (x['conteudo'],)).fetchone()
        if not r or r['bate_ms'] is None or not r['fps']:
            return None
        if r['skl'] != self.slot['skl']:
            outro = self.db.execute('SELECT rig FROM idx.mov_rigs WHERE wad=? AND skl=?', (r['wad'], r['skl'])).fetchone()
            if not outro or outro[0] != self.rig:
                return None
        return dict(ms=round(r['bate_ms'] * r['fps'] / am._ritmo(x), 2), origem='batida medida na base (medidas.bate_ms)')

    def pose(self, x):
        if self._lido[0] != x['anm']:                   # o mesmo ANM em outro ritmo aproveita a pose
            if int(x['anm'], 16) not in self.w.blocos:
                raise KeyError('ANM fora do WAD local')
            d = self.w.ler(int(x['anm'], 16))
            if am._conteudo(d) != x['conteudo']:
                raise ValueError('o ANM local não é o do catálogo')
            p = am._pose(d, self.E)
            self._lido = x['anm'], (p, _ciclo(self.E, p))
        return self._lido[1]

    def preparar(self, x):
        """-> (chave, entradas do medidor, linha da análise sem o resultado)"""
        p, ciclo = self.pose(x)
        n, ev = len(p['W']), am._eventos(self.grafo, self.pais, x['clipe'])
        vis = np.stack([am._visivel([s], self.some, ev, n) for s in self.m.nomes], 1)
        ritmo, ancora = round(am._ritmo(x) * 1000), self.ancora(x)
        linha = dict(versao=MEDIDA, conteudo=x['conteudo'], rig=self.rig, malha=self.malha, ritmo=ritmo, visibilidade=am._conteudo(repr(vis.shape).encode() + np.packbits(vis).tobytes()), superficie=self.superficie,
                     ancora=ancora and ancora['ms'], quadros=n, ciclo=int(ciclo))
        chave = hashlib.blake2b(json.dumps(linha, sort_keys=True).encode(), digest_size=10).hexdigest()
        return chave, dict(W=p['W'], fps=ritmo / 1000, vis=vis, ciclo=ciclo, ancora=ancora), linha

    def medir(self, dados):
        """O retorno inteiro do medidor. As curvas vêm sempre: é por elas que se sabe em que quadros cada sinal foi lido. A pele no repouso é preparada uma vez por slot."""
        mede = _medidor()
        with np.errstate(all='ignore'):
            if self._pele is None:
                from .deformacoes.superficie import preparar as repouso
                self._pele = repouso(self.E, self.m, self.fichas)
            return mede(self.E, self.m, dados['W'], dados['fps'], self.fichas, dados['vis'], ciclo=dados['ciclo'], ancora=dados['ancora'], detalhe=True, analise=self._pele)

    def uso(self, x):
        """O que é deste clipe neste grafo, e não da análise."""
        ev = [[e['tipo'], round(e['inicio'], 2), e['fim'], e.get('de')] for e in am._eventos(self.grafo, self.pais, x['clipe']) if e['tipo'] in DO_GRAFO]
        aditivo = bool(x['modo']) or bool(self._lido[0] == x['anm'] and self._lido[1][0]['aditivo'])
        return dict(clipe=x['clipe'], nomes='|'.join([x['clipe'], *self.acima[x['clipe']]]).lower(), categoria=x['categoria'], motivo=None, composicao='aditivo' if aditivo else 'mascarado' if x['mascara'] else 'inteiro',
                    trilha=x['trilha'], mascara=x['mascara'], eventos=json.dumps(ev, ensure_ascii=False, separators=(',', ':')) if ev else None)


# ------------------------------------------------------------------ índice
def preparar(db):
    """Cria as tabelas próprias. As de movimento guardam esqueletos e grafos que se leem aqui, e nascem vazias se faltarem."""
    am.preparar(db)
    for t, x in TABELAS.items():
        db.execute(f'CREATE TABLE IF NOT EXISTS idx.{t}({x})' + (' WITHOUT ROWID' if t in SEM_ROWID else ''))
        # Índice de formato anterior: só ganha as colunas que faltam. O que já estava gravado fica como está, com a versão antiga, e as consultas o tratam como desatualizado.
        tem = {y[1] for y in db.execute(f'PRAGMA idx.table_info({t})')}
        for c in x.split(', PRIMARY KEY(')[0].split(', '):
            if c.split()[0] not in tem:
                db.execute(f'ALTER TABLE idx.{t} ADD COLUMN {c}')
    for i in INDICES:
        db.execute('CREATE INDEX IF NOT EXISTS idx.' + i)


def limpar(db):
    """Tira o que nenhum slot usa mais. Chamada explícita de quem mantém o índice. -> linhas apagadas por tabela"""
    r = {}
    for t, fica in (('def_conjuntos', 'n IN (SELECT conjunto FROM idx.def_slots WHERE conjunto IS NOT NULL)'), ('def_aparencias', 'n IN (SELECT aparencia FROM idx.def_slots WHERE aparencia IS NOT NULL)'),
                    ('def_usos', 'conjunto IN (SELECT n FROM idx.def_conjuntos)'), ('def_analises', 'n IN (SELECT analise FROM idx.def_usos WHERE analise IS NOT NULL)'),
                    ('def_alvos', 'n IN (SELECT alvos FROM idx.def_analises)')):
        r[t] = db.execute(f'DELETE FROM idx.{t} WHERE NOT {fica}').rowcount
    return r


def _estado_do_slot(slot):
    return 'sem_malha' if not slot['tem_malha'] else 'sem_grafo' if not slot['grafo'] else 'sem_rig' if not slot['skl'] else None


def _assina_slot(db, slot):
    fonte = am._abrir(am._wad_de(db, slot))[1]
    return am._conteudo(json.dumps([VERSAO, MEDIDA, am._fonte_base(db), am._fonte_nomes(), fonte, *(slot[k] for k in ('grafo', 'skl', 'skn'))]).encode())


def _linha(db, slot):
    return db.execute('SELECT * FROM idx.def_slots WHERE ch=? AND skin=?', (slot['ch'], slot['skin'])).fetchone()


def _pronto(db, slot, assinatura):
    r = _linha(db, slot)
    return r if r and r['assinatura'] == assinatura and r['estado'] not in ('falha', 'indisponivel', 'parcial') else None


_PLANOS = OrderedDict()                                 # medido e ainda não gravado: poucos, o lote grava logo em seguida


def calcular(db, slot):
    """Mede o que falta do slot e guarda o plano na memória. Não grava nem lança por defeito do slot: a falha vai no plano, para o lote registrar."""
    slot = dict(slot)
    assinatura = _assina_slot(db, slot)
    if _pronto(db, slot, assinatura):
        return None
    plano = dict(slot=slot, assinatura=assinatura, estado=_estado_do_slot(slot), usos=[], novas={}, lacunas=[], reais={}, motivo=None)
    if plano['estado'] is None:
        if motivo := impedimento():
            plano.update(estado='indisponivel', motivo=motivo)
        else:
            try:
                _calcular(db, slot, plano)
            except FALHAS as e:
                plano.update(estado='falha', motivo=f'{type(e).__name__}: {str(e)[:200]}', usos=[], novas={})
    _PLANOS[slot['ch'], slot['skin']] = plano
    while len(_PLANOS) > 4:
        _PLANOS.popitem(last=False)
    return plano


def _calcular(db, slot, plano):
    s = _Slot(db, slot)
    for x in sorted((x for x in s.L if x['anm']), key=lambda x: (x['anm'], x['clipe'])):
        chave, motivo = None, None
        try:
            chave, dados, linha = s.preparar(x)
            if chave not in plano['novas'] and not db.execute('SELECT 1 FROM idx.def_analises WHERE chave=?', (chave,)).fetchone():
                plano['novas'][chave] = linha | _compactar(s.medir(dados), linha['quadros'])
        except FALHAS as e:                             # um clipe ruim não derruba o slot, e não vira zero
            chave, motivo = None, f'{type(e).__name__}: {str(e)[:120]}'
        plano['usos'].append(s.uso(x) | dict(analise=chave, motivo=motivo))
    medidos = sum(u['analise'] is not None for u in plano['usos'])
    plano.update(estado='sem_animacao' if not plano['usos'] else 'completo' if medidos == len(plano['usos']) else 'parcial' if medidos else 'falha', lacunas=s.lacunas, reais=s.reais)
    if plano['usos'] and not medidos:
        plano['motivo'] = 'nenhum clipe medido: ' + plano['usos'][0]['motivo']


def _linha_unica(db, tabela, chave, **campos):
    """-> n da linha com esta chave, criada se faltar"""
    db.execute(f"INSERT OR IGNORE INTO idx.{tabela}(chave,{','.join(campos)}) VALUES(?{',?' * len(campos)})", (chave, *campos.values()))
    return db.execute(f'SELECT n FROM idx.{tabela} WHERE chave=?', (chave,)).fetchone()[0]


def indexar(db, slot):
    """Grava o slot e devolve contagens. A transação é de quem chama. Sem `calcular` antes, mede aqui mesmo."""
    slot = dict(slot)
    pronto = _pronto(db, slot, _assina_slot(db, slot))
    if pronto:
        return json.loads(pronto['dados']) | dict(reaproveitado=True)
    plano = _PLANOS.pop((slot['ch'], slot['skin']), None)
    if plano is None or plano['assinatura'] != _assina_slot(db, slot):
        plano = calcular(db, slot)
        _PLANOS.pop((slot['ch'], slot['skin']), None)
    ids = {k: _linha_unica(db, 'def_analises', k, **x | dict(alvos=_linha_unica(db, 'def_alvos', am._conteudo(x['alvos']), dados=x['alvos']))) for k, x in plano['novas'].items()}
    conjunto = aparencia = None
    if plano['usos']:
        L = [u | dict(analise=None if u['analise'] is None else ids.get(u['analise']) or db.execute('SELECT n FROM idx.def_analises WHERE chave=?', (u['analise'],)).fetchone()[0]) for u in plano['usos']]
        chave = hashlib.blake2b(json.dumps([slot['grafo'], plano['usos']], sort_keys=True).encode(), digest_size=10).hexdigest()
        novo = db.execute('SELECT 1 FROM idx.def_conjuntos WHERE chave=?', (chave,)).fetchone() is None
        conjunto = _linha_unica(db, 'def_conjuntos', chave, grafo=slot['grafo'])
        if novo:
            db.executemany('INSERT INTO idx.def_usos(conjunto,clipe,nomes,categoria,analise,motivo,composicao,trilha,mascara,eventos) VALUES(?,?,?,?,?,?,?,?,?,?)', [(conjunto, *(u[k] for k in ('clipe', 'nomes', 'categoria', 'analise', 'motivo', 'composicao', 'trilha', 'mascara', 'eventos'))) for u in L])
        aparencia = _linha_unica(db, 'def_aparencias', am._conteudo(json.dumps(plano['reais'], sort_keys=True).encode()), dados=am._pacote(plano['reais']))
    medidas = {u['analise'] for u in plano['usos'] if u['analise']}
    r = dict(id=f"{slot['ch']}/{slot['skin']}", versao=VERSAO, estado=plano['estado'], clipes=dict(total=len(plano['usos']), medidos=sum(u['analise'] is not None for u in plano['usos'])),
             analises=dict(total=len(medidas), novas=len(ids), reusadas=len(medidas) - len(ids)), composicao=dict(Counter(u['composicao'] for u in plano['usos'])),
             sem_medida=dict(Counter(u['motivo'] for u in plano['usos'] if u['motivo']).most_common(5)), lacunas=plano['lacunas'])
    if plano['motivo']:
        r['motivo'] = plano['motivo']
    db.execute('INSERT OR REPLACE INTO idx.def_slots(ch,skin,assinatura,versao,estado,conjunto,aparencia,dados) VALUES(?,?,?,?,?,?,?,?)', (slot['ch'], slot['skin'], plano['assinatura'], VERSAO, plano['estado'], conjunto, aparencia, json.dumps(r, ensure_ascii=False, separators=(',', ':'))))
    return r | dict(reaproveitado=False)


VERSAO = 'deformacao-1.' + _assinatura((_AQUI, '_calcular'), (_AQUI, 'indexar'))


def cobertura(db, slots):
    """O que o índice tem destes slots. Usos somam por slot; análises são conteúdo distinto."""
    pedidos = {(s['ch'], s['skin']) for s in slots}
    linhas = [r for r in db.execute('SELECT ch,skin,versao,estado,conjunto FROM idx.def_slots') if (r['ch'], r['skin']) in pedidos]
    bons = [r for r in linhas if r['versao'] == VERSAO]
    por = Counter(r['conjunto'] for r in bons if r['conjunto'] is not None)
    usos, medidos, analises, motivos = 0, 0, set(), Counter()
    for u in _em_blocos(db, 'SELECT conjunto,analise,motivo FROM idx.def_usos WHERE conjunto IN ({})', por):
        usos += por[u['conjunto']]
        if u['analise'] is None:
            motivos[u['motivo']] += por[u['conjunto']]
        else:
            medidos += por[u['conjunto']]
            analises.add(u['analise'])
    return dict(slots=len(pedidos), indexados=len(bons), obsoletos=len(linhas) - len(bons), faltam=len(pedidos) - len(linhas), estados=dict(Counter(r['estado'] for r in bons)), clipes=dict(usos=usos, medidos=medidos, sem_medida=dict(motivos.most_common(8))),
                analises_unicas=len(analises), usos_por_analise=round(medidos / len(analises), 2) if analises else None, medida=MEDIDA, versao=VERSAO, impedimento=impedimento())


# ------------------------------------------------------------------ filtros
def _em_blocos(db, sql, chaves, n=500):
    chaves = list(chaves)
    for i in range(0, len(chaves), n):
        yield from db.execute(sql.format(','.join('?' * len(chaves[i:i + n]))), chaves[i:i + n])


def _regioes(pedido):
    """-> (regiões aceitas ou None, como o pedido foi lido). O medidor não separa peito de costas."""
    if not pedido:
        return None, None
    p = normal(pedido).replace(' ', '_')
    r = REGIOES.get(p) or REGIOES.get(p.rstrip('s')) or (p,)
    return set(r), None if r == (p,) else f'{pedido} lido como {" + ".join(r)}: é a divisão do medidor'


def _acao(pedido):
    """-> (função (nomes, categoria) -> bool, leitura). Q, W, E e R são Spell1 a Spell4, pelo nome do clipe ou de quem o chama no grafo."""
    p = (pedido or '').strip().lower()
    if not p:
        return lambda nomes, categoria: True, 'todas as ações'
    if p in ('q', 'w', 'e', 'r'):
        n = 'qwer'.index(p) + 1
        busca = re.compile(rf'(?:^|\|)spell_?{n}(?![0-9])').search
        return lambda nomes, categoria: bool(busca(nomes)), f'{p.upper()}: clipes Spell{n}, pelo nome. Magia de nome próprio não é achada'
    cat = catalogo.ACOES.get(p, p)
    busca = re.compile(rf'(?:^|\|){re.escape(p)}(?:_|\||$)').search
    return lambda nomes, categoria: categoria == cat or p not in catalogo.ACOES and bool(busca(nomes)), f'categoria {cat} ou clipe {pedido}'


def _na_fase(f, a, b):
    """Janela que cruza a volta do ciclo se pede com início maior que fim."""
    return a <= f <= b if a <= b else f >= a or f <= b


def _lado(x):
    if x in (None, 'centro', 'esquerdo', 'direito'):
        return x
    raise ValueError('lado deve ser esquerdo, direito ou centro')


def _liso(x):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(x)).lower() if c.isalnum())


class _Filtro:
    """O pedido de região, lado, osso e janela, aplicado igual às ocorrências, aos sinais que dizem o que foi lido e aos exemplos.

    Região que o medidor não separa neste corpo é procurada no nome do osso, da cadeia e da submalha: `tentaculo`, `whip`. `existentes`: as regiões que há no conjunto consultado."""

    def __init__(self, regiao=None, lado=None, osso=None, inicio=None, fim=None, trechos=None, existentes=()):
        if any(x is not None and not 0 <= x <= 1 for x in (inicio, fim)):
            raise ValueError('inicio e fim são frações do clipe, de 0 a 1')
        self.regs, self.leitura = _regioes(regiao)
        self.texto = None
        if self.regs and not self.regs & set(existentes):
            self.texto, self.regs, self.leitura = _liso(regiao), None, f'{regiao} não é região do medidor aqui: procurada no nome do osso, da cadeia e da submalha'
        self.lado, self.osso, self.trechos = _lado(lado), osso.lower() if osso else None, trechos
        self.janela = None if inicio is None and fim is None else (inicio or 0., 1. if fim is None else fim)
        self._vistos = {}

    def _passa(self, regiao, lado, nomes):
        return (self.regs is None or regiao in self.regs) and (self.lado is None or lado == self.lado) and (self.texto is None or any(self.texto in _liso(x) for x in (regiao, *nomes) if x))

    def quadros(self, n):
        """Quadros da janela, ou None sem janela"""
        if self.trechos is not None:
            q = np.arange(n)
            return np.any([(q >= a) & (q <= b) for a, b in self.trechos], 0) if self.trechos else np.zeros(n, bool)
        return None if self.janela is None else np.array([_na_fase(x, *self.janela) for x in np.arange(n) / max(n - 1, 1)])

    def alvos(self, k, alvos):
        """{tipo de ocorrência: posições dos sinais do pedido}, e {região e lado: posições}. `k`: identidade da lista, para não refazer."""
        if k in self._vistos:
            return self._vistos[k]
        por, pecas = defaultdict(list), [x for x in alvos if x[0] == 'estado']
        da_peca = self.texto is not None and any(self.texto in _liso(x[2]) for x in pecas)            # o texto é uma submalha: a pele dela conta como lida onde houver pele lida
        for i, (familia, prop, alvo, regiao, lado, _, _, osso, ossos) in enumerate(alvos):
            if self._passa(regiao, lado, (osso, alvo, *(ossos or ()))) or da_peca and familia == 'superficie' and self.lado in (None, lado):
                por[prop].append(i)
        r = {tipo: [i for p in LEITURA.get(tipo, (tipo,)) for i in por[p]] for tipo in {x[1] for x in alvos} | set(LEITURA)}
        if self.osso or self.texto and not da_peca:     # a pele só foi lida ali se um osso do pedido segura pele e estava à vista
            onde = {(x[1], x[7]): i for i, x in enumerate(alvos) if x[0] == 'osso'}
            meus = [(i, onde.get(('rotacao', x[7]), i)) for i, x in enumerate(alvos) if x[0] == 'osso' and x[1] == 'espessura' and (not self.osso or (x[7] or '').lower() == self.osso) and self._passa(x[3], x[4], (x[7],))]
            zonas = {(alvos[i][3], alvos[i][4]) for i, _ in meus}
            todas = [i for i, x in enumerate(alvos) if x[0] == 'superficie' and (x[3], x[4]) in zonas]
            for tipo in r:
                if tipo in PELE:
                    r[tipo] = [i for i in todas if alvos[i][1] == tipo]
                elif self.osso:
                    r[tipo] = [i for i in r[tipo] if (alvos[i][7] or '').lower() == self.osso or self.osso in [o.lower() for o in alvos[i][8] or ()]]
            r['_segura_pele'] = meus
        self._vistos[k] = r
        return r

    def vale(self, i, sinais, q):
        """O sinal foi medido em algum quadro do pedido?"""
        return sinais['estado'][i] == 0 and (q is None or bool(q.any()) and (i not in sinais['trechos'] or any(q[a:b + 1].any() for a, b in sinais['trechos'][i])))

    def lidos(self, k, alvos, sinais, n):
        """{tipo: foi lido de fato no pedido?}. Sinal medido só fora da janela não conta."""
        por, q = self.alvos(k, alvos), self.quadros(n)
        r = {tipo: any(self.vale(i, sinais, q) for i in L) for tipo, L in por.items() if tipo not in SO_SINAL}
        if '_segura_pele' in por:
            firma = any(self.vale(giro, sinais, q) and 'sem pele' not in (sinais['motivo'][i] or '') for i, giro in por['_segura_pele'])
            r |= {tipo: r.get(tipo, False) and firma for tipo in PELE}
        return r

    def ocorrencias(self, c, n, alvos, ativas=False):
        """Máscara das ocorrências do pedido. Na janela vale o quadro do pico; com `ativas`, qualquer quadro da ocorrência."""
        m = np.ones(len(c['tipo']), bool)
        if self.regs is not None:
            m &= np.isin(c['regiao'].astype(str), list(self.regs))
        if self.lado is not None:
            m &= c['lado'] == self.lado
        if self.texto is not None:
            nomes = list(zip(c['regiao'], c['osso'], c['cadeia'], c['submalha']))
            serve = {x: any(self.texto in _liso(y) for y in x if y) for x in set(nomes)}
            m &= np.array([serve[x] for x in nomes], bool).reshape(len(m))
        if self.osso is not None:
            meus = {None if x[7] is None else x[7].lower() for x in alvos} & {self.osso}
            cadeias = {x[2] for x in alvos if x[0] in ('membro', 'cadeia') and self.osso in [o.lower() for o in x[8] or ()]}
            m &= np.array([(o or '').lower() in meus or k in cadeias for o, k in zip(c['osso'], c['cadeia'])], bool).reshape(len(m))
        q = self.quadros(n)
        if q is not None and len(m):
            if ativas:
                a, f = c['inicio'].astype(int), c['fim'].astype(int)
                soma = np.r_[0, np.cumsum(q)]
                m &= np.where(a <= f, soma[np.minimum(f, n - 1) + 1] - soma[a], soma[-1] - soma[a] + soma[f + 1]) > 0
            else:
                m &= q[np.minimum(c['pico'].astype(int), n - 1)]
        return m


def _abrir_sinais(b):
    """-> dict(estado, motivo, minimo, maximo (desvio do repouso), trechos {posição: [[a, b]]} dos lidos só em parte do clipe)"""
    (motivos, partes), (e, m, a, b_) = _abrir(b, 4)
    motivos = [None, *motivos]
    return dict(estado=e, motivo=[motivos[i] for i in m], minimo=_valor(a, 1e-3), maximo=_valor(b_, 1e-3), trechos={int(k): v for k, v in partes.items()})


def _coincide(e, do_grafo, n):
    """Eventos do grafo que começam ou acabam durante a ocorrência, com um quadro de folga."""
    trechos = [(e['inicio'], e['fim'])] if e['inicio'] <= e['fim'] else [(e['inicio'], n - 1), (0, e['fim'])]
    return sorted({t for t, a, b, _ in do_grafo for q in (a, b) if q is not None for i, f in trechos if i - 1 <= q <= f + 1})


# ------------------------------------------------------------------ parâmetros
_O = 'ocorrência'
PERTO = '1% do desvio de cada eixo: passa de 10% perto do colapso (s2 abaixo de 0,1). No colapso a anisotropia pode faltar. O cheio sai com --detalhe'
CAMPOS = dict(
    intensidade=('do tipo', 'repouso', '1%', 'desvio no pico, com sinal'), direcao=('1 ou -1', None, 'exata', 'sinal do desvio: + estica, - comprime; em giro, o sentido'),
    inicio_ms=('ms', 'quadro 0', '1 quadro', 'quando passa do limiar de entrada'), pico_ms=('ms', 'quadro 0', '1 quadro', 'quando o desvio é maior'), duracao_ms=('ms', None, '1 quadro', 'do início ao fim'),
    recuperacao_ms=('ms', 'pico', '1 quadro', 'do pico à volta ao repouso; falta quando não volta'), meia_altura_ms=('ms', None, '1 quadro', 'tempo acima da metade do pico'), tempo_acima_ms=('ms', None, '1 quadro', 'tempo acima do limiar de entrada'),
    fase=('0 a 1', 'começo da ocorrência', '1 quadro', 'forma: onde o pico cai dentro da ocorrência'), fase_do_clipe=('0 a 1', 'começo do clipe', '1 quadro', 'onde o pico cai no clipe'),
    atraso_ms=('ms', 'pico de giro mais próximo entre os ossos da face', '1 quadro', '+ = pele depois. Coincidência no tempo, não causa'), n_picos=('contagem', None, 'exata', 'picos que se destacam'),
    integral=('unidade do tipo x s', 'repouso', '1%', 'desvio somado no tempo'), s1=('razão', 'repouso = 1', '1% do desvio', 'maior esticão da face crítica'), s2=('razão', 'repouso = 1', '1% do desvio', 'menor esticão da face crítica'),
    anisotropia=('razão', 's1 = s2 dá 1', PERTO, 's1/s2'), area=('razão', 'repouso = 1', PERTO, 'área da face crítica, s1 x s2'), area_m2=('m²', None, '1%', 'área de repouso do pedaço ligado à face crítica'), faces=('contagem', None, 'exata', 'faces desse pedaço'),
    p95=('desvio da razão', 'repouso = 0', '1%', 'percentil 95 do pedaço, pesado pela área'), u=('razão', 'repouso = 1', '1% do desvio', 'esticão ao longo do eixo U da textura'), v=('razão', 'repouso = 1', '1% do desvio', 'esticão ao longo do eixo V da textura'),
    angulo=('graus', 'ângulo de repouso entre U e V', '1 grau', 'cisalhamento'), direcao1=('graus na textura, 0 a 180', 'de +U para +V', '1 grau', 'eixo do maior esticão'), direcao2=('graus na textura, 0 a 180', 'de +U para +V', '1 grau', 'eixo do menor esticão'),
    dominancia=('0 a 1', None, '0,02', 'peso do osso que mais manda na face'), candidato=('sim ou não', None, 'exata', 'um quadro só, no nível do ruído ou constante: olhar, não concluir'), inicio_aberto=('sim ou não', None, 'exata', 'já vinha quando o clipe ou a leitura começou'),
    fim_aberto=('sim ou não', None, 'exata', 'não acabou dentro do clipe ou da leitura'), constante=('sim ou não', None, 'exata', 'igual no clipe inteiro'), osso=('nome', None, 'exata', 'osso que mais manda na face, ou o que gira'),
    submalha=('nome', None, 'exata', 'submalha da face crítica'), regiao=('nome', None, 'exata', 'região do corpo'), lado=('nome', None, 'exata', 'esquerdo, direito ou centro'), cadeia=('nome', None, 'exata', 'membro ou peça solta'))
SO_PELE = ('atraso_ms', 's1', 's2', 'anisotropia', 'area', 'area_m2', 'faces', 'p95', 'u', 'v', 'angulo', 'direcao1', 'direcao2', 'dominancia', 'submalha')
DO_SINAL = dict(minimo='menor valor no clipe', maximo='maior valor no clipe', amplitude='maior menos menor')
DOS_BRACOS = dict(fracao_ativa=('0 a 1', 'passos em que o braço se mexe por conta própria'), arco_mao=('comprimentos de braço', 'caminho da mão contra o peito'), em_bloco=('sim ou não', 'braço sem giro próprio no cotovelo e no punho'),
                  punho_fixo=('sim ou não', 'punho sem giro próprio'), hipotese=('nome', 'leitura do movimento, não da função da mão'), estado=('nome', 'medido, oculto ou inconclusivo'), **{'janela.duracao_ms': ('ms', 'maior trecho parado com o corpo em movimento')},
                  **{f'maximos.{p}.{k}': ('comprimentos de braço', f'quanto {p} se afasta do controle com {k} congelada') for p in ('cotovelo', 'mao', 'arma') for k in ('pose', 'rotacao', 'translacao')})


def _limiar(tipo):
    """(unidade, repouso, limiares) do tipo, lidos do medidor"""
    from .deformacoes.medir import LIMIARES as L
    x = L.get('superficie' if tipo in PELE else tipo) or (None if tipo in ('residual', 'visibilidade') else L.get('cadeia'))
    if tipo in ('residual', 'visibilidade'):
        return ('fração do pico da ponta' if tipo == 'residual' else 'fora do estado de repouso'), 0, None
    return ('graus' if x['unidade'] == 'graus' else 'desvio da razão'), ('mediana do clipe' if tipo == 'rotacao' else 0), {k: x[k] for k in ('entrada', 'saida', 'fonte') if k in x}


TIPOS = ('extensao', 'compressao', 'rotacao', 'torcao', 'alongamento', 'escala', 'comprimento', 'soma', 'corda', 'curvatura', 'escala_local', 'espessura', 'residual', 'visibilidade')
CIRCULAR = dict(direcao1=180., direcao2=180.)


def parametros():
    """O que `--parametro` aceita, com unidade, referência e tolerância. São os parâmetros NOVOS, medidos clipe a clipe por este domínio; os históricos do acervo inteiro ficam no mapa."""
    L = [dict(nome=k, escopo='ocorrência de pele' if k in SO_PELE else _O, unidade=u, referencia=ref, tolerancia=tol, o_que=x, curva='curvas.focos da ocorrência' if k in SO_PELE or k in ('s1', 's2') else 'curvas.focos ou curvas.sinais')
         for k, (u, ref, tol, x) in CAMPOS.items()]
    L += [dict(nome=f'sinal.TIPO.{k}', escopo='sinal lido (região, osso ou cadeia), com ou sem ocorrência', unidade='a do tipo', referencia='repouso', tolerancia='1% do desvio', o_que=x, curva='curvas.sinais') for k, x in DO_SINAL.items()]
    L += [dict(nome=f'braco.{k}', escopo='braço por lado, só em clipe inteiro', unidade=u, referencia='o próprio peito', tolerancia='4 algarismos', o_que=x, curva='curvas.bracos') for k, (u, x) in DOS_BRACOS.items()]
    return dict(estado='ok', familia='novos', versao=VERSAO, medida=MEDIDA, detector=dict(assinatura=DETECTOR[0], arquivos=DETECTOR[1]), parametros=L,
                tipos={k: dict(zip(('unidade', 'repouso', 'limiar'), _limiar(k))) | (dict(so_sinal='sinal.soma; a ocorrência dela sai como alongamento') if k in SO_SINAL else {}) for k in TIPOS},
                como_pedir=dict(tipo='na frente limita a um tipo: rotacao.duracao_ms, extensao.s1. Só o tipo é a intensidade dele: torcao', braco='braco. aceita também qualquer caminho da ficha: braco.juntas.L_Shoulder.amplitude',
                                valores='AHRI/0 --clipe ou --acao, com --parametro', curva='o mesmo pedido com --detalhe', biblioteca='sem alvo: estatística por família'),
                filtros=dict(biblioteca=['acao', 'regiao', 'lado', 'osso', 'inicio', 'fim', 'morfologia', 'funcao'], slot=['acao ou clipe', 'regiao', 'lado', 'osso', 'inicio', 'fim', 'fase (com clipe)', 'limite', 'pular']),
                estatistica=dict(numeros='mínimo, percentis 5, 10, 25, 50, 75, 90 e 95, máximo, histograma e modas', nomes='parte de cada valor', peso='na biblioteca cada família vale 1; no slot cada valor vale 1', circulares=list(CIRCULAR)),
                historicos='são outra família de números, com outros nomes e versões: ./f acervo deformacao [ID] --mapa --parametro NOME')


def _parametro(pedido):
    """'extensao.s1' -> (escopo, tipo ou None, campo)"""
    p = pedido.strip()
    a, _, resto = p.partition('.')
    a = a.lower()
    if a == 'braco' and resto:
        return 'braco', None, resto
    if a == 'sinal':
        tipo, _, campo = resto.lower().partition('.')
        if tipo in TIPOS and (campo or 'maximo') in DO_SINAL:
            return 'sinal', tipo, campo or 'maximo'
    elif a in TIPOS and a not in SO_SINAL and (resto.lower() or 'intensidade') in CAMPOS:
        return 'ocorrencia', a, resto.lower() or 'intensidade'
    elif not resto and a in CAMPOS:
        return 'ocorrencia', None, a
    raise ValueError(f'parâmetro desconhecido: {pedido}. Veja --parametro lista; os históricos do acervo saem com --mapa')


def _valores(par, A, F):
    """{grupo: (valores, de quem é cada um)} de uma análise. Grupo é o tipo, ou o lado no braço. Lista vazia é lido e sem ocorrência; grupo ausente não foi lido."""
    escopo, tipo, campo = par
    if escopo == 'braco':
        r = {}
        for lado, x in (A['resumo'].get('bracos') or {}).items():
            if F.lado in (None, lado) and x.get('estado') == 'medido' or campo == 'estado' and F.lado in (None, lado):
                for k in campo.split('.'):
                    x = x.get(k) if isinstance(x, dict) else None
                if x is not None and not isinstance(x, (dict, list)):
                    r[lado] = np.array([x], object if isinstance(x, (str, bool)) else float), [lado]
                elif x is None and campo in DOS_BRACOS:                 # lido, e não há: braço que nunca fica parado não tem janela
                    r[lado] = np.zeros(0), []
        return r
    if escopo == 'sinal':
        S, q = A['sinais'], F.quadros(A['n'])
        L = [i for i in F.alvos(A['alvos_n'], A['alvos']).get(tipo, ()) if A['alvos'][i][1] == tipo and F.vale(i, S, q)]
        v = S['maximo'][L] - S['minimo'][L] if campo == 'amplitude' else S[campo][L]
        return {tipo: (v, [A['alvos'][i][2] for i in L])} if L else {}
    r, m = {}, A['quais']
    for t in ([tipo] if tipo else sorted(k for k, x in A['lidos'].items() if x)):
        if A['lidos'].get(t) and (t in PELE or campo not in SO_PELE):
            i = np.flatnonzero(m & (A['c']['tipo'] == t))
            v = A['c'][campo][i]
            tem = np.array([x is not None and x == x for x in v], bool)
            r[t] = v[tem], [f"{A['chave']}.{k}" for k in i[tem]]
    return r


def _resumir(v, w=None, familias=None, circular=None):
    """Estatística de um grupo: percentis com peso, histograma e modas; de nomes e sim ou não, a parte de cada um."""
    w = np.ones(len(v)) if w is None else np.asarray(w, float)
    if not len(v):
        return dict(n=0)
    if v.dtype == object or v.dtype == bool:
        c, fam = defaultdict(float), defaultdict(set)
        for x, y, f in zip(v, w, w if familias is None else familias):
            c[str(x)] += y
            fam[str(x)].add(f)
        total = sum(c.values())
        r = sorted(c.items(), key=lambda x: (-x[1], x[0]))
        return dict(n=len(v), valores=[dict(valor=k, pct=round(100 * x / total, 1)) | ({} if familias is None else dict(familias=len(fam[k]))) for k, x in r[:20]], outros=max(0, len(r) - 20))
    v = v.astype(float)
    if circular:                                        # eixo não tem começo: percentil não diz nada
        bordas = np.linspace(0, circular, 19)
    else:
        o = np.argsort(v, kind='stable')
        meio = (np.cumsum(w[o]) - w[o] / 2) / w.sum()
        pct = lambda q: float(np.interp(q / 100, meio, v[o]))
        a, b = pct(1), pct(99)
        bordas = np.r_[-INF, np.linspace(a, b, 21)[1:-1], INF] if b - a > 1e-9 * max(abs(a), abs(b), 1e-9) else np.array([-INF, INF])
    h = np.bincount(np.clip(np.searchsorted(bordas, v, 'right') - 1, 0, len(bordas) - 2), w, len(bordas) - 1)
    r = dict(n=len(v)) if circular else dict(n=len(v), minimo=float(v.min()), **{f'p{q}': pct(q) for q in (5, 10, 25, 50, 75, 90, 95)}, maximo=float(v.max()))
    return _curto(r | _faixas(100 * h / h.sum(), bordas, circular=bool(circular)))


def _faixas(peso, bordas, familias=None, circular=False):
    """% do peso em cada faixa -> faixas [de, até, %, (famílias)] e modas"""
    faixa = lambda q: [float(f'{b:.4g}') if np.isfinite(b) else None for b in bordas[q:q + 2]]
    quem = lambda q: [] if familias is None else [int(familias[q])]
    return dict(faixas=[[*faixa(q), round(float(peso[q]), 1), *quem(q)] for q in np.flatnonzero(peso)],
                modas=[dict(faixa=faixa(q), pct=round(float(peso[q]), 1)) | ({} if familias is None else dict(familias=int(familias[q]))) for q in _modas(peso, circular)])


# ------------------------------------------------------------------ uma análise aberta
def _ler(linha, chave, alvos_n, alvos, resumo, sinais, dados, F):
    """Uma análise pronta para responder ao pedido `F`"""
    n = linha['quadros']
    A = dict(chave=chave, n=n, linha=linha, alvos_n=alvos_n, alvos=alvos, resumo=resumo, sinais=_abrir_sinais(sinais), c=_abrir_eventos(dados, linha))
    A['quais'], A['lidos'] = F.ocorrencias(A['c'], n, alvos), F.lidos(alvos_n, alvos, A['sinais'], n)
    for tipo in set(A['c']['tipo'][A['quais']]):        # se há ocorrência, foi lido
        A['lidos'][tipo] = True
    return A


def _rotulos(e, reais):
    return e | {k: reais.get(e.get('submalha'), {}).get(k) for k in ('material', 'textura')} if e.get('submalha') else e


def _reais(db, linha):
    x = linha and linha['aparencia'] and db.execute('SELECT dados FROM idx.def_aparencias WHERE n=?', (linha['aparencia'],)).fetchone()
    return am._abrir_pacote(x[0]) if x else {}


def _inteiras(L, bruto, reais):
    """A ficha cheia do medidor por cima da guardada, com os nomes reais de material e textura."""
    if bruto is None:
        return [_rotulos(e, reais) for e in L]
    B = _em_ordem(bruto)
    return [_rotulos(e | _curto({k: v for k, v in B[int(e['id'].rpartition('.')[2])].items() if k != 'id'}), reais) for e in L]


def _curvas(bruto, L, A, F, inteiro, par=None, limite=12):
    """As curvas do que foi mostrado: o foco ou o sinal de cada ocorrência, a pele e os sinais do pedido e, em clipe inteiro, os braços. O que não coube é contado."""
    C, focos = bruto['curvas'], {e.get('foco') for e in L[:limite]}
    pele = sorted((c for c in C['superficie'] if F._passa(c['regiao'], c['lado'], (c['osso'], c['submalha'])) and (F.osso is None or (c['osso'] or '').lower() == F.osso)), key=lambda c: -max((abs(v) for v in c['valores'] if v is not None), default=0))
    nomes = {(e['tipo'], e.get('osso') or e.get('cadeia')) for e in L[:limite] if e['tipo'] not in PELE}
    por = F.alvos(A['alvos_n'], A['alvos'])
    quer = {i for tipo, L_ in por.items() if tipo != '_segura_pele' for i in L_ if any(t == tipo and n == A['alvos'][i][2] for t, n in nomes) or par and par[0] == 'sinal' and par[1] == tipo or tipo in PELE}
    chaves = [k for i in sorted(quer) if (k := ':'.join(A['alvos'][i][:3])) in C['sinais']]
    ossos = {o for e in L[:limite] for o in (e.get('osso'), *(e.get('pesos') or {}))}
    r = dict(focos=[c for c in C['focos'] if c['id'] in focos], superficie=pele[:6], superficie_omitidas=max(0, len(pele) - 6), sinais={k: C['sinais'][k] for k in chaves[:4 * limite]}, sinais_omitidos=max(0, len(chaves) - 4 * limite),
             ossos={k: v for k, v in C['ossos'].items() if k in ossos})
    if not inteiro:
        r['bracos'] = dict(estado='inconclusivo', motivo=SO_INTEIRO)
    else:
        juntas = par is not None and par[0] == 'braco' or F.osso is not None or bool(F.regs and F.regs & {'braco', 'antebraco', 'mao', 'ombro'})
        r['bracos'] = {lado: x if x is None or juntas else {k: v for k, v in x.items() if k != 'juntas'} | dict(juntas_omitidas=dict(quantas=len(x.get('juntas') or ()), como='peça --regiao braco ou --parametro braco.X')) for lado, x in C['bracos'].items() if F.lado in (None, lado)}
    return _curto(r)


SO_INTEIRO = 'clipe aditivo ou mascarado: sem o que toca por baixo, o braço medido não é o que se vê'


# ------------------------------------------------------------------ consulta de um slot
def consultar(db, slot, *, clipe=None, acao=None, regiao=None, osso=None, lado=None, inicio=None, fim=None, fase=None, componente=None, parametro=None, trechos=None, detalhe=False, limite=5, pular=0, **outras):
    """Um slot. Sem clipe nem ação, o que o índice tem dele. Com eles, as ocorrências mais fortes de cada variante, e as seguintes com `pular`; o que falta é calculado na hora, sem gravar.

    trechos: [[primeiro, último quadro]] já no relógio do acervo; vale o quadro do pico. Fase de apoio exige esse relógio. parametro: valores e estatística dele no lugar das ocorrências.
    detalhe: refaz a conta e traz a ficha inteira de cada ocorrência e as curvas."""
    if outras:
        raise ValueError('opção desconhecida: ' + ', '.join(sorted(outras)))
    slot, par = dict(slot), _parametro(parametro) if parametro else None
    linha, sem_wad = _linha(db, slot), am._abrir(am._wad_de(db, slot))[0] is None
    atual = linha if linha and linha['versao'] == VERSAO and (sem_wad or linha['assinatura'] == _assina_slot(db, slot)) else None
    r = dict(id=f"{slot['ch']}/{slot['skin']}", versao=VERSAO, medida=MEDIDA, indice=atual['estado'] if atual else 'desatualizado' if linha else 'nao_indexado')
    if atual and sem_wad:
        r['aviso'] = 'sem o WAD local para conferir que a fonte é a mesma'
    if estado := _estado_do_slot(slot):
        return r | dict(estado=estado)
    if clipe is None and acao is None:
        return r | dict(estado='indexado' if atual else 'nao_indexado', contagens=json.loads(atual['dados']) if atual else None, pedido='diga --acao ou --clipe para ver as ocorrências')
    if fase not in (None, 'clipe') and trechos is None:
        return r | dict(estado='inconclusivo', motivo='fase de apoio precisa do relógio do acervo: peça com --clipe')
    L = am._clipes(db, slot)
    if clipe is not None:
        achados, _ = am._achar(L, clipe)
        por, folhas = {x['clipe'].lower(): x for x in L}, {}
        for x in achados:
            folhas.update({y['clipe']: y for y, _ in am._folhas(por, x)[0]})
        folhas = list(folhas.values())
    else:
        casa, leitura_da_acao = _acao(acao)
        r['acao'] = leitura_da_acao
        por, acima = {x['clipe'].lower(): x for x in L}, defaultdict(list)
        for x in L:
            for y, _ in am._folhas(por, x)[0] if not x['anm'] else ():
                acima[y['clipe']].append(x['clipe'])
        folhas = [x for x in L if x['anm'] and casa('|'.join([x['clipe'], *acima[x['clipe']]]).lower(), x['categoria'])]
    if not folhas:
        return r | dict(estado='clipe_ausente', parecidos=am._parecidos(clipe or acao, [x['clipe'] for x in L]))
    usos = {u['clipe']: u for u in db.execute(f'SELECT u.*, {DA_ANALISE}, t.dados identidade FROM idx.def_usos u LEFT JOIN idx.def_analises a ON a.n=u.analise LEFT JOIN idx.def_alvos t ON t.n=a.alvos WHERE u.conjunto=?', (atual['conjunto'],))} if atual and atual['conjunto'] else {}
    reais, aberto, saida = _reais(db, atual), None, []
    for x in folhas[:am.MAX_FOLHAS]:
        u, bruto, c = usos.get(x['clipe']), None, dict(clipe=x['clipe'], categoria=x['categoria'], anm=x['anm'], conteudo=x['conteudo'])
        try:
            if u is not None and u['analise'] is not None and u['versao'] == MEDIDA and not detalhe:
                c['origem'], chave, ficha, uso, b = 'índice', u['chave'], dict(u), dict(u), dict(alvos=u['identidade'], **{k: u[k] for k in ('resumo', 'sinais', 'dados')})
            else:
                aberto = aberto or _Slot(db, slot)
                chave, dados, ficha = aberto.preparar(x)
                bruto = aberto.medir(dados)
                c['origem'], b, uso, reais = 'calculado agora, sem gravar', _compactar(bruto, ficha['quadros']), aberto.uso(x), aberto.reais
            alvos = am._abrir_pacote(b['alvos'])
            F = _Filtro(regiao or componente, lado, osso, inicio, fim, trechos, {y[3] for y in alvos})
            A = _ler(ficha, chave, 0, alvos, am._abrir_pacote(b['resumo']), b['sinais'], b['dados'], F)
        except FALHAS as e:
            saida.append(c | dict(estado='inconclusivo', motivo=f'{type(e).__name__}: {str(e)[:200]}'))
            continue
        if F.leitura:
            r['leitura'] = F.leitura
        n, inteiro, do_grafo = ficha['quadros'], uso['composicao'] == 'inteiro', json.loads(uso['eventos'] or '[]')
        E, quais, lidos = A['c'], np.flatnonzero(A['quais']), {k for k, v in A['lidos'].items() if v}
        c.update(estado='medido', analise=chave, fps=ficha['ritmo'] / 1000, quadros=n, ciclo=bool(ficha['ciclo']), composicao=uso['composicao'], por_tipo={k: int((E['tipo'][quais] == k).sum()) for k in sorted(lidos)},
                 nao_lidos=_nao_lidos(A, F, lidos), endereco=f"{r['id']}:{x['clipe']}", cobertura=A['resumo']['cobertura'], eventos_do_grafo=[dict(tipo=t, inicio=a, fim=f, herdado_de=de) for t, a, f, de in do_grafo[:20]])
        if F.quadros(n) is not None:
            c['fora_da_janela'] = int(_Filtro(regiao or componente, lado, osso, existentes={y[3] for y in alvos}).ocorrencias(E, n, alvos).sum()) - len(quais)
        if not lidos and not (par and par[0] == 'braco'):
            c.update(estado='inconclusivo', motivo='nada do pedido foi lido neste clipe: ausente, escondido, fora da janela ou com outro nome')
        forca = sorted(map(int, quais), key=lambda i: (_limiar(E['tipo'][i])[0] == 'graus', -abs(E['intensidade'][i]), i))
        if par:
            c['parametro'] = _do_clipe(par, A, F, inteiro, limite, pular)
            mostra = []
            if c['parametro'].get('estado') == 'inconclusivo':
                c.update(estado='inconclusivo', motivo=c['parametro']['motivo'])
        else:
            mostra = _inteiras(_dicts(E, forca[pular:pular + limite], chave), bruto if detalhe else None, reais)
            c.update(ocorrencias=[e | dict(eventos_do_grafo=_coincide(e, do_grafo, n)) for e in mostra], total=len(forca), regioes=[g for g in A['resumo']['regioes'] if F._passa(g['regiao'], g['lado'], ())][:4 * limite],
                     sequencias=[y for y in A['resumo']['sequencias'] if y['de'] in set(forca)][:limite], bracos=A['resumo']['bracos'] if inteiro else dict(estado='inconclusivo', motivo=SO_INTEIRO))
        if detalhe:
            if par and par[0] == 'ocorrencia':
                mostra = _inteiras(_dicts(E, [i for i in forca if par[1] in (None, E['tipo'][i])][pular:pular + limite], chave), bruto, reais)
            c['curvas'] = _curvas(bruto, mostra, A, F, inteiro, par)
        saida.append(c)
    r.update(estado='ok' if any(c['estado'] == 'medido' for c in saida) else 'inconclusivo', clipes=saida, clipes_omitidos=[x['clipe'] for x in folhas[am.MAX_FOLHAS:]], trechos=trechos,
             precisao='ficha cheia do medidor' if detalhe else 'números do índice, com 1% de resolução; --detalhe traz os cheios', limites=LIMITES)
    json.dumps(r, allow_nan=False)
    return r


DA_ANALISE = 'a.chave, a.versao, a.ritmo, a.quadros, a.ciclo, a.resumo, a.sinais, a.dados'


def _nao_lidos(A, F, lidos):
    """{tipo: por que não há leitura no pedido}. Falta de leitura não é zero."""
    r = {}
    for tipo, L in F.alvos(A['alvos_n'], A['alvos']).items():
        if tipo in lidos or tipo in SO_SINAL or tipo not in TIPOS:
            continue
        m = Counter(A['sinais']['motivo'][i] or ESTADOS[A['sinais']['estado'][i]] for i in L if A['sinais']['estado'][i])
        r[tipo] = m.most_common(1)[0][0] if m else 'fora da janela, ou sem pele à vista nesse osso' if L else 'não há esse sinal no pedido'
    return r


def _do_clipe(par, A, F, inteiro, limite, pular):
    """Os valores de um parâmetro neste clipe, e a estatística deles"""
    if par[0] == 'braco' and not inteiro:
        return dict(estado='inconclusivo', motivo=SO_INTEIRO)
    G = _valores(par, A, F)
    if not G:
        return dict(estado='inconclusivo', motivo='parâmetro sem leitura neste clipe e neste pedido')
    r = {}
    for k, (v, quem) in G.items():
        ordem = range(len(v)) if v.dtype == object or v.dtype == bool else np.argsort(-np.abs(v), kind='stable')
        r[k] = dict(estatistica=_resumir(v, circular=CIRCULAR.get(par[2])), valores=[dict(de=quem[i], valor=_curto(v[i])) for i in list(ordem)[pular:pular + limite]], total=len(v))
    return dict(nome='.'.join(x for x in par[1:] if x), escopo=par[0], grupos=r, **(dict(nota='do clipe inteiro: a janela só escolhe os sinais lidos nela') if par[0] != 'ocorrencia' and F.quadros(A['n']) is not None else {}))


# ------------------------------------------------------------------ ocorrência pelo ID
def evento(db, ident, detalhe=False, limite=12, pular=0):
    """ident: `chave.posição`, ou só a chave da análise. `ahri/0:Spell3:chave.posição` acha a que foi calculada sem gravar. Com `detalhe`, refaz a conta na skin que a usa, confere que a análise é a mesma e traz a ficha inteira e as curvas."""
    *endereco, curto = ident.split(':')
    chave, _, posicao = curto.partition('.')
    if posicao and not posicao.isdigit():
        raise ValueError(f'ID inválido: {ident}')
    if endereco:
        if len(endereco) != 2 or '/' not in endereco[0]:
            raise ValueError('o endereço é SLOT:CLIPE:ID, como ahri/0:Spell3:ID')
        ch, _, skin = endereco[0].lower().partition('/')
        slot = db.execute('SELECT * FROM skins WHERE ch=? AND skin=?', (ch, int(skin) if skin.isdigit() else -1)).fetchone()
        if slot is None:
            raise ValueError(f'slot ausente da base: {endereco[0]}')
        try:
            s, _, x, d = _refazer(db, dict(slot), endereco[1], chave)
        except FALHAS as e:
            return dict(id=ident, estado='inconclusivo', motivo=f'{type(e).__name__}: {str(e)[:200]}', limites=LIMITES)
        return dict(id=ident, estado='ok', medida=MEDIDA, origem='calculado agora, sem gravar', limites=LIMITES) | _mostrar(chave, posicao, d[0], _compactar(d[1], d[0]['quadros']), d[1], s.reais, x, s.uso(x)['composicao'], limite, pular)
    a = db.execute('SELECT a.*, t.dados identidade FROM idx.def_analises a LEFT JOIN idx.def_alvos t ON t.n=a.alvos WHERE a.chave=?', (chave,)).fetchone()
    if a is None:
        raise ValueError(f'análise {chave} ausente do índice: foi calculada sem gravar ou saiu dele. Use evento:SLOT:CLIPE:{curto}')
    usos = [dict(x) for x in db.execute('''SELECT s.ch, s.skin, k.chroma, k.nome, u.clipe, u.composicao, u.eventos, s.aparencia FROM idx.def_usos u JOIN idx.def_slots s ON s.conjunto=u.conjunto
        JOIN skins k ON k.ch=s.ch AND k.skin=s.skin WHERE u.analise=? AND s.versao=? ORDER BY u.composicao<>'inteiro', k.chroma, s.ch, s.skin, u.clipe''', (a['n'], VERSAO))]
    r = dict(id=ident, estado='ok' if a['versao'] == MEDIDA else 'desatualizado', medida=a['versao'], analise={k: a[k] for k in ('conteudo', 'rig', 'malha', 'visibilidade', 'superficie', 'quadros')} | dict(fps=a['ritmo'] / 1000, ciclo=bool(a['ciclo']), ancora_ms=a['ancora']),
             usos=dict(total=len(usos), skins=len({(u['ch'], u['skin']) for u in usos}), itens=[dict(id=f"{u['ch']}/{u['skin']}", nome=u['nome'], chroma=bool(u['chroma']), clipe=u['clipe'], composicao=u['composicao']) for u in usos[:limite]]), limites=LIMITES)
    if a['versao'] != MEDIDA:
        return r | dict(motivo='medida por outra versão do código: indexe de novo antes de ler')
    um = usos[0] if usos else None                      # textura, material e composição são deste uso, dito em `contexto`
    if um:
        r['contexto'] = dict(skin=f"{um['ch']}/{um['skin']}", clipe=um['clipe'], composicao=um['composicao'])
    b = dict(alvos=a['identidade'], **{k: a[k] for k in ('resumo', 'sinais', 'dados')})
    if not detalhe or not um:
        r |= _mostrar(chave, posicao, dict(a), b, None, _reais(db, um), None, um and um['composicao'], limite, pular)
        return r | (dict(detalhe=dict(estado='inconclusivo', motivo='nenhuma skin indexada usa mais esta análise')) if detalhe else {})
    try:
        s, _, x, d = _refazer(db, dict(db.execute('SELECT * FROM skins WHERE ch=? AND skin=?', (um['ch'], um['skin'])).fetchone()), um['clipe'], chave)
        if _compactar(d[1], d[0]['quadros'])['dados'] != a['dados']:
            raise ValueError('a conta refeita não repete as ocorrências guardadas')
    except FALHAS as e:
        return r | _mostrar(chave, posicao, dict(a), b, None, _reais(db, um), None, um['composicao'], limite, pular) | dict(detalhe=dict(estado='inconclusivo', motivo=f'{type(e).__name__}: {str(e)[:200]}'))
    return r | _mostrar(chave, posicao, d[0], b, d[1], s.reais, x, um['composicao'], limite, pular) | dict(detalhe=dict(estado='recalculado'))


def _refazer(db, slot, clipe, chave):
    s = _Slot(db, slot)
    x = next((x for x in s.L if x['clipe'].lower() == clipe.lower() and x['anm']), None)
    if x is None:
        raise ValueError(f'clipe {clipe} ausente do slot, ou sem animação própria')
    nova, dados, linha = s.preparar(x)
    if nova != chave:
        raise ValueError('o arquivo, a base ou o código que mede mudou: refazer dá outra análise')
    return s, nova, x, (linha, s.medir(dados))


def _mostrar(chave, posicao, linha, b, bruto, reais, x, composicao, limite, pular):
    """A ocorrência pedida, ou a página da análise, com curvas quando há o retorno do medidor."""
    F, alvos = _Filtro(), am._abrir_pacote(b['alvos'])
    A = _ler(linha, chave, 0, alvos, am._abrir_pacote(b['resumo']), b['sinais'], b['dados'], F)
    n = len(A['c']['tipo'])
    if posicao:
        if int(posicao) >= n:
            raise ValueError(f'a análise {chave} guarda {n} ocorrências: não há a de posição {posicao}')
        L = _inteiras(_dicts(A['c'], [int(posicao)], chave), bruto, reais)
        r = dict(ocorrencia=L[0])
    else:
        L = _inteiras(_dicts(A['c'], range(min(pular, n), min(pular + limite, n)), chave), bruto, reais)
        r = dict(ocorrencias=L, ocorrencias_guardadas=n, bracos=A['resumo']['bracos'] if composicao == 'inteiro' else dict(estado='inconclusivo', motivo=SO_INTEIRO))
    if bruto is not None:
        if posicao:                                     # as curvas de uma ocorrência são as da região dela
            F = _Filtro(L[0]['regiao'], L[0]['lado'], existentes={L[0]['regiao']})
        r['curvas'] = _curvas(bruto, L, A, F, composicao == 'inteiro')
    return r


# ------------------------------------------------------------------ biblioteca
def _modas(x, circular=False):
    """Posições dos picos separados por um vale de verdade: entre dois deles a curva cai a 75% do menor. Uma média entre dois picos apontaria para onde quase nada acontece."""
    x = np.asarray(x, float)
    k = len(x)
    if not x.sum():
        return []
    v = (np.roll(x, 1) + 2 * x + np.roll(x, -1)) / 4 if circular else np.convolve(np.pad(x, 1), [.25, .5, .25], 'valid')
    fica = []
    for i in np.argsort(-v, kind='stable'):
        if v[i] < .15 * v.max():
            break
        def separa(j):
            a, b = sorted((int(i), j))
            vales = [v[a:b + 1].min()] + ([min(v[b:].min(), v[:a + 1].min())] if circular else [])
            return max(vales) <= .75 * v[i]             # no ciclo há dois caminhos entre os picos, e os dois precisam cair
        if all(separa(j) for j in fica):
            fica.append(int(i))
    return sorted(fica)


def _familias(analises):
    """{personagem: família}. Uma família só para quem divide a malha ou ao menos metade das animações: modo de jogo e forma repetem o campeão e não são outra evidência.
    Uma animação avulsa em comum não une dois campeões."""
    dono, tem, malhas, quem = {}, defaultdict(set), defaultdict(set), defaultdict(set)
    for a in analises:
        for c in a['chs']:
            dono[c] = c
            tem[c].add(a['conteudo'])
            malhas[a['malha']].add(c)
            quem[a['conteudo']].add(c)

    def raiz(x):
        while dono[x] != x:
            x = dono[x]
        return x
    pares = Counter((x, y) for cs in quem.values() for x in cs for y in cs if x < y)
    ligados = [(x, y) for (x, y), n in pares.items() if n >= .5 * min(len(tem[x]), len(tem[y]))] + [(min(cs), c) for cs in malhas.values() for c in cs]
    for x, y in ligados:
        p, q = raiz(x), raiz(y)
        dono[max(p, q)] = min(p, q)
    return {c: raiz(c) for c in dono}


def _personagens(db, morfologia, funcao):
    r = {}
    for x in db.execute('SELECT * FROM campeoes'):
        x = dict(x)
        papeis = {normal(p) for k in ('papel', 'classe', 'classe2', 'subclasse') for p in re.split(r'[,\s]+', x.get(k) or '') if p}
        if (not morfologia or normal(morfologia) in normal(x.get('morfologia') or '')) and (not funcao or normal(funcao) in papeis or normal(funcao).replace(' ', '_') in {p.replace(' ', '_') for p in papeis}):
            r[x['ch']] = x
    if not r:
        raise ValueError('nenhum personagem com essa morfologia e função')
    return r


class _Biblioteca:
    """Os clipes inteiros que o índice tem de uma ação e de um grupo de personagens, e quem usa cada análise."""

    def __init__(self, db, acao, morfologia, funcao):
        self.db = db
        casa, self.leitura = _acao(acao)
        self.pessoas = _personagens(db, morfologia, funcao)
        todos = [s for s in db.execute('SELECT ch,skin,nome,chroma,grafo,skl,tem_malha FROM skins') if s['ch'] in self.pessoas]
        self.na_base = {(s['ch'], s['skin']): s for s in todos if not _estado_do_slot(s)}
        self.donos, obsoletos = defaultdict(list), 0
        for s in db.execute('SELECT ch,skin,versao,conjunto FROM idx.def_slots WHERE conjunto IS NOT NULL ORDER BY ch,skin'):
            if (s['ch'], s['skin']) in self.na_base:
                if s['versao'] == VERSAO:
                    self.donos[s['conjunto']].append((s['ch'], s['skin']))
                else:
                    obsoletos += 1
        n, m = len(self.na_base), sum(map(len, self.donos.values()))
        self.cobertura = dict(slots=len(todos), sem_o_que_medir=dict(Counter(e for s in todos if (e := _estado_do_slot(s)))), mediveis=n, indexados=m, obsoletos=obsoletos, faltam=n - m - obsoletos)
        self.usos, self.fora, self.sem = defaultdict(list), Counter(), Counter()
        for u in _em_blocos(db, 'SELECT * FROM idx.def_usos WHERE conjunto IN ({})', self.donos):
            if not casa(u['nomes'], u['categoria']):
                continue
            k = len(self.donos[u['conjunto']])
            if u['analise'] is None:
                self.sem[u['motivo']] += k
            elif u['composicao'] != 'inteiro':
                self.fora[u['composicao']] += k
            else:
                self.usos[u['analise']].append(u)
        self.lista = []
        for a in _em_blocos(db, 'SELECT n,chave,versao,conteudo,malha,ritmo,quadros,ciclo,alvos FROM idx.def_analises WHERE n IN ({})', self.usos):
            if a['versao'] != MEDIDA:
                self.fora['medida por outra versão'] += sum(len(self.donos[u['conjunto']]) for u in self.usos[a['n']])
                continue
            self.lista.append(dict(a) | dict(chs={ch for u in self.usos[a['n']] for ch, _ in self.donos[u['conjunto']]}))
        self.alvos = {x['n']: am._abrir_pacote(x['dados']) for x in _em_blocos(db, 'SELECT n,dados FROM idx.def_alvos WHERE n IN ({})', {a['alvos'] for a in self.lista})}
        self.regioes = {x[3] for L in self.alvos.values() for x in L}
        familia = _familias(self.lista)
        for a in self.lista:
            a['familia'] = familia[min(a['chs'])]
        self.lista.sort(key=lambda a: (a['familia'], a['conteudo'], a['n']))
        self.por_n = {a['n']: a for a in self.lista}

    def abrir(self, F, quais=None):
        """As análises abertas, em ordem de família e animação, poucas por vez na memória."""
        L = self.lista if quais is None else [self.por_n[n] for n in quais]
        for i in range(0, len(L), 200):
            bloco = {x['n']: x for x in _em_blocos(self.db, 'SELECT n,resumo,sinais,dados FROM idx.def_analises WHERE n IN ({})', [a['n'] for a in L[i:i + 200]])}
            for a in L[i:i + 200]:
                x = bloco[a['n']]
                yield a, _ler(a, a['chave'], a['alvos'], self.alvos[a['alvos']], am._abrir_pacote(x['resumo']), x['sinais'], x['dados'], F)

    def grupos(self, F):
        """((família, animação), [(análise, aberta)]): a unidade que conta uma vez, seja quantas malhas a usem"""
        return itertools.groupby(self.abrir(F), key=lambda x: (x[0]['familia'], x[0]['conteudo']))

    def conta(self, ns):
        quem = {s for n in ns for u in self.usos[n] for s in self.donos[u['conjunto']]}
        return dict(campeoes=len({c for c, _ in quem if self.pessoas[c]['papel'] == 'campeao'}), personagens=len({c for c, _ in quem}), skins=sum(not self.na_base[s]['chroma'] for s in quem), cromas=sum(bool(self.na_base[s]['chroma']) for s in quem),
                    clipes=len({(self.na_base[self.donos[u['conjunto']][0]]['grafo'], u['clipe']) for n in ns for u in self.usos[n]}), animacoes=len({self.por_n[n]['conteudo'] for n in ns}), analises=len(ns), familias=len({self.por_n[n]['familia'] for n in ns}))

    def exemplo(self, n):
        """A skin que mostra a análise: a de menor número que não é croma."""
        a = self.por_n[n]
        u, s = min(((u, s) for u in self.usos[n] for s in self.donos[u['conjunto']]), key=lambda x: (bool(self.na_base[x[1]]['chroma']), x[1], x[0]['clipe']))
        return dict(skin=f'{s[0]}/{s[1]}', nome=self.na_base[s]['nome'], clipe=u['clipe'], familia=a['familia'], quadros=a['quadros'], fps=a['ritmo'] / 1000)


def _bordas(tipo):
    lim = GRAUS if tipo in (*DE_GIRO, 'curvatura') else RAZAO
    r = dict(intensidade=np.r_[-lim[:0:-1], lim], duracao_ms=BORDAS['duracao_ms'], fase=BORDAS['forma'], fase_do_clipe=BORDAS['fase'], ciclo=BORDAS['fase'])
    return r | dict(atraso_ms=BORDAS['atraso_ms'], anisotropia=BORDAS['anisotropia']) if tipo in PELE else r


class _Soma:
    """O que se junta de um tipo de ocorrência, família a família, sem guardar as ocorrências."""

    def __init__(self, tipo):
        self.bordas = _bordas(tipo)
        self.partes, self.lidas, self.com, self.eventos, self.no_grafo = defaultdict(list), set(), set(), 0, 0
        self.h, self.n, self.sem_valor = {k: {} for k in self.bordas}, Counter(), Counter()
        self.candidatos, self.meios = defaultdict(lambda: defaultdict(list)), []

    def grupo(self, familia, L):
        """L: [(n, aberta, posições)] das análises de uma animação em que o tipo foi lido"""
        com = [x for x in L if len(x[2])]
        self.lidas |= {x[0] for x in L}
        self.partes[familia].append(len(com) / len(L))
        for n, A, i in com:
            self.com.add(n)
            self.eventos += len(i)
            c, ciclo, forca = A['c'], bool(A['linha']['ciclo']), np.abs(A['c']['intensidade'][i])
            self.meios.append(float(np.median(forca)))
            for k, bordas in self.bordas.items():
                if k in ('ciclo', 'fase_do_clipe') and ciclo != (k == 'ciclo'):
                    continue
                v = c['fase_do_clipe' if k == 'ciclo' else k][i]
                bom = np.isfinite(v)
                self.n[k] += int(bom.sum())
                self.sem_valor[k] += int((~bom).sum())
                q = np.clip(np.searchsorted(bordas, v[bom], 'right') - 1, 0, len(bordas) - 2)
                h = self.h[k].setdefault(familia, np.zeros(len(bordas) - 1))
                h += np.bincount(q, minlength=len(h)) / len(i) / len(com)
            q = np.clip(np.searchsorted(BORDAS['fase'], c['fase_do_clipe'][i], 'right') - 1, 0, 19)
            firme = ~c['candidato'][i]
            for x in np.unique(q):
                vaga = self.candidatos[ciclo, int(x)][familia]
                if len(vaga) < 6:                       # poucas por família e fase: as primeiras animações na ordem do conteúdo, que é um hash
                    dentro = np.flatnonzero((q == x) & firme) if (firme & (q == x)).any() else np.flatnonzero(q == x)
                    y = dentro[np.argsort(forca[dentro], kind='stable')[len(dentro) // 2]]
                    vaga.append((not firme[y], float(forca[y]), n, int(i[y])))

    def histogramas(self):
        r = {}
        for k, H in self.h.items():
            nome = dict(fase='forma', fase_do_clipe='fase', ciclo='fase_em_ciclo').get(k, k)
            if not self.n[k]:
                if self.sem_valor[k]:
                    r[nome] = dict(n=0, sem_valor=self.sem_valor[k])
                continue
            anima = {f: sum(x > 0 for x in L) for f, L in self.partes.items()}
            peso = sum(h / anima[f] for f, h in H.items())
            r[nome] = dict(n=self.n[k], sem_valor=self.sem_valor[k]) | _faixas(100 * peso / peso.sum(), self.bordas[k], sum((h > 0).astype(int) for h in H.values()), k == 'ciclo')
        return r

    def exemplos(self, h, limite):
        """[(n, posição, moda)]: um por família, revezando as modas da fase, com a intensidade mais perto da mediana e não a mais extrema"""
        meio, grupos = float(np.median(self.meios)) if self.meios else 0., []
        for nome, ciclo in (('fase', False), ('fase_em_ciclo', True)):
            for m in (h.get(nome) or {}).get('modas') or []:
                x = int(np.argmin(np.abs(BORDAS['fase'][:-1] - m['faixa'][0])))
                L = sorted((c, abs(np.log(max(f, 1e-6) / max(meio, 1e-6))), n, i, familia) for familia, V in self.candidatos[ciclo, x].items() for c, f, n, i in V)
                grupos.append((m['pct'], [(n, i, familia, m['faixa']) for _, _, n, i, familia in L]))
        grupos, r, vistas = [g for _, g in sorted(grupos, key=lambda x: -x[0])], [], set()
        while len(r) < limite and any(grupos):
            for g in grupos:
                while g and g[0][2] in vistas:
                    g.pop(0)
                if g and len(r) < limite:
                    n, i, f, moda = g.pop(0)
                    vistas.add(f)
                    r.append((n, i, moda))
        return r


def _frequencia(partes, lidas, com):
    """partes: {família: [parte com ocorrência de cada animação lida]}. Família em que tudo foi lido e nada aconteceu entra com zero."""
    f = np.array([np.mean(L) for L in partes.values()])
    return dict(por_familia=round(float(f.mean()), 4), familias=len(f), familias_com=int((f > 0).sum()), quartis=[round(float(x), 4) for x in np.percentile(f, [25, 50, 75])], sem_controle=round(len(com) / len(lidas), 4))


def padroes(db, *, acao=None, regiao=None, lado=None, osso=None, inicio=None, fim=None, morfologia=None, funcao=None, parametro=None, limite=5):
    """O que os clipes indexados fazem. inicio e fim: fração do clipe em que cai o pico; início maior que fim atravessa a volta do ciclo.

    O denominador de cada tipo são as análises em que ele foi LIDO no pedido inteiro: na região, no lado, no osso e na janela. Lido e sem ocorrência é zero e conta; o que não foi lido sai, com a conta em `nao_lidas`.
    A frequência controla famílias: dentro de cada uma, cada animação conta uma vez, seja quantas skins a usem; depois cada família vale 1. Ao lado vai a conta sem controle.
    parametro: a distribuição de um só parâmetro, com o mesmo denominador e os mesmos pesos."""
    par = _parametro(parametro) if parametro else None
    if any(x is not None and not 0 <= x <= 1 for x in (inicio, fim)):
        raise ValueError('inicio e fim são frações do clipe, de 0 a 1')
    _lado(lado)
    B = _Biblioteca(db, acao, morfologia, funcao)
    F = _Filtro(regiao, lado, osso, inicio, fim, existentes=B.regioes)
    r = dict(estado='ok', pedido={k: v for k, v in dict(acao=acao, regiao=regiao, lado=lado, osso=osso, inicio=inicio, fim=fim, morfologia=morfologia, funcao=funcao, parametro=parametro).items() if v is not None},
             leitura=[x for x in (B.leitura, F.leitura) if x], cobertura=B.cobertura, versao=VERSAO, medida=MEDIDA, clipes_sem_medida=dict(B.sem.most_common(5)), fora_dos_padroes=dict(B.fora))
    if par:
        x = _distribuicao(B, F, par, limite)
    else:
        x = _tipos(B, F, limite)
    if x is None:
        return r | dict(estado='inconclusivo', motivo='nenhum slot indexado neste filtro' if not B.cobertura['indexados'] else 'nada do pedido foi lido nos clipes medidos dessa ação', indexar='./f acervo indexar PERSONAGEM --dominios deformacao')
    r |= x | dict(como_ler=dict(peso='cada família vale 1, dividida entre as animações e os valores dela', faixas='[de, até, % do peso, famílias]. Vazio na ponta é sem limite', modas='cada pico separado por um vale. Duas modas são dois jeitos de fazer: não tire a média',
                                forma='onde o pico cai dentro da própria ocorrência: 0 ataca de uma vez, 1 cresce até o fim', atraso_ms='pico da pele contra o pico de giro mais próximo dos ossos dela, + = pele depois. Coincidência no tempo, não causa',
                                denominador='só o que foi lido no pedido. Ocorrência fraca entra', precisao='números do índice, com 1% de resolução'), limites=LIMITES)
    json.dumps(r, allow_nan=False)
    return r


def _tipos(B, F, limite):
    somas, lidas, pouca = {}, set(), []
    for (familia, _), G in B.grupos(F):
        por = defaultdict(list)
        for a, A in G:
            tipos = [k for k, v in A['lidos'].items() if v]
            if not tipos:
                continue
            lidas.add(a['n'])
            for tipo in tipos:
                por[tipo].append((a['n'], A, np.flatnonzero(A['quais'] & (A['c']['tipo'] == tipo))))
            pouca += _giro_e_pele(a, A, F)
        for tipo, L in por.items():
            x = somas.get(tipo) or somas.setdefault(tipo, _Soma(tipo))
            x.grupo(familia, L)
            for n, A, i in L:
                do_grafo = [y for u in B.usos[n] for y in json.loads(u['eventos'] or '[]')] if len(i) else ()
                if do_grafo:
                    x.no_grafo += sum(bool(_coincide(dict(inicio=a, fim=b), do_grafo, A['n'])) for a, b in zip(A['c']['inicio'][i], A['c']['fim'][i]))
    if not lidas:
        return None
    tipos, quer = {}, {}
    for tipo, x in sorted(somas.items(), key=lambda x: (-len(x[1].com), x[0])):
        h = x.histogramas()
        quer[tipo] = x.exemplos(h, limite)
        tipos[tipo] = dict(unidade=_limiar(tipo)[0], denominador=B.conta(x.lidas), nao_lidas=len(lidas) - len(x.lidas), com_ocorrencia=B.conta(x.com) | dict(eventos=x.eventos), frequencia=_frequencia(x.partes, x.lidas, x.com),
                           coincidem_com_evento_do_grafo=x.no_grafo, histogramas=h, exemplos=[])
    abertas = {a['n']: A for a, A in B.abrir(F, sorted({n for L in quer.values() for n, _, _ in L}))}
    for tipo, L in quer.items():
        for n, i, moda in L:
            e = _dicts(abertas[n]['c'], [i], abertas[n]['chave'])[0]
            tipos[tipo]['exemplos'].append(B.exemplo(n) | {k: e[k] for k in ('regiao', 'lado', 'osso', 'cadeia', 'inicio', 'pico', 'fim', 'fase_do_clipe', 'intensidade', 'duracao_ms', 'atraso_ms')} | dict(moda_da_fase=moda, evento=e['id']))
    return dict(denominador=B.conta(lidas) | dict(analises_sem_ocorrencia=len(lidas - {n for x in somas.values() for n in x.com}), nao_lidas=len(B.lista) - len(lidas)), tipos=tipos, pouca_distorcao_com_giro=_pouca_distorcao(pouca, F, B, limite))


def _distribuicao(B, F, par, limite):
    """Um parâmetro só. Cada grupo (tipo, ou lado do braço) tem o próprio denominador."""
    G = defaultdict(lambda: dict(v=[], w=[], f=[], partes=defaultdict(list), lidas=set(), com=set(), onde=[]))
    for (familia, _), L in B.grupos(F):
        por = defaultdict(list)
        for a, A in L:
            for k, (v, quem) in _valores(par, A, F).items():
                por[k].append((a['n'], v, quem))
        for k, itens in por.items():
            g, com = G[k], [x for x in itens if len(x[1])]
            g['lidas'] |= {x[0] for x in itens}
            g['partes'][familia].append(len(com) / len(itens))
            for n, v, quem in com:
                g['com'].add(n)
                g['v'].append(v)
                g['w'].append(np.full(len(v), 1 / len(com) / len(v)))
                g['f'].append((familia, len(v)))
                g['onde'].append((n, quem) if len(g['onde']) < 20000 else None)
    if not G:
        return None
    grupos = {}
    for k, g in sorted(G.items(), key=lambda x: (-len(x[1]['com']), x[0])):
        x = dict(denominador=B.conta(g['lidas']), frequencia=_frequencia(g['partes'], g['lidas'], g['com']))
        if g['v']:
            v, familias = np.concatenate(g['v']), np.repeat([f for f, _ in g['f']], [n for _, n in g['f']])
            anima = {f: sum(y > 0 for y in L) for f, L in g['partes'].items()}
            x['estatistica'] = _resumir(v, np.concatenate(g['w']) / np.array([anima[f] for f in familias]), familias, CIRCULAR.get(par[2]))
            if v.dtype != object and v.dtype != bool and par[2] not in CIRCULAR:
                x['exemplos'] = _perto_da_mediana(g, x['estatistica']['p50'], B, limite)
        grupos[k] = x
    unidade = {k: _limiar(k)[0] if par[0] != 'braco' else DOS_BRACOS.get(par[2], ('a da ficha do braço',))[0] for k in grupos} if par[2] in ('intensidade', *DO_SINAL) or par[0] == 'braco' else CAMPOS[par[2]][0]
    return dict(parametro=dict(nome='.'.join(x for x in (par[1], par[2]) if x), escopo=par[0], unidade=unidade, janela='escolhe os sinais lidos nela; o valor é do clipe inteiro' if par[0] == 'sinal' and F.janela else
                               'não se aplica ao braço, que é do clipe inteiro' if par[0] == 'braco' and F.janela else None), grupos=grupos)


def _perto_da_mediana(g, meio, B, limite):
    """Um por família, o valor mais perto da mediana"""
    L = []
    for v, (f, _), onde in zip(g['v'], g['f'], g['onde']):
        if onde:
            i = int(np.argmin(np.abs(v - meio)))
            L.append((abs(float(v[i]) - meio), f, onde[0], onde[1][i], float(v[i])))
    r, vistas = [], set()
    for _, f, n, quem, v in sorted(L):
        if f not in vistas and len(r) < limite:
            vistas.add(f)
            r.append(B.exemplo(n) | dict(valor=_curto(v), de=quem, analise=B.por_n[n]['chave']))
    return r


def _giro_e_pele(a, A, F):
    """[(distorção, abaixo do limiar?, giro, n, região, lado)] das regiões do pedido em que giro e pele foram lidos. Com janela ou osso só as ocorrências dizem o que houve ali; sem eles, o extremo do clipe."""
    S, X, q, por = A['sinais'], A['alvos'], F.quadros(A['n']), F.alvos(A['alvos_n'], A['alvos'])
    if not all(A['lidos'].get(t) for t in PELE):
        return []
    c, recorta = A['c'], q is not None or F.osso is not None
    zona = defaultdict(lambda: [[], []])
    for k, tipos in enumerate((PELE, DE_GIRO)):
        for tipo in tipos:
            for i in por.get(tipo, ()):
                if F.vale(i, S, q):
                    zona[X[i][3], X[i][4]][k].append(i)
    ativas = F.ocorrencias(c, A['n'], X, True) if recorta else None
    r = []
    for (regiao, lado), (pele, giro) in zona.items():
        if not pele or not giro:
            continue
        aqui = (c['regiao'] == regiao) & (c['lado'] == lado)
        g = np.abs(c['intensidade'][aqui & A['quais'] & np.isin(c['tipo'].astype(str), DE_GIRO)]).max(initial=0)
        if g < GIRO:
            continue
        if recorta:
            d = np.abs(c['intensidade'][aqui & ativas & np.isin(c['tipo'].astype(str), PELE)]).max(initial=0)
        else:
            d = np.nanmax(np.abs([S['minimo'][pele], S['maximo'][pele]]))
        r.append((float(d), bool(recorta and d == 0), float(g), a['n'], regiao, lado))
    return r


def _pouca_distorcao(L, F, B, limite):
    """Clipes em que a região gira de verdade e a pele quase não deforma: a referência de que dá para girar sem rasgar. Um por família."""
    if not L:
        return dict(estado='inconclusivo', motivo=f'nenhuma região deste pedido com pele lida e giro medido de {GIRO:g} graus ou mais')
    corte = max(GIRO, float(np.median([x[2] for x in L])))
    muito = sorted((x for x in L if x[2] >= corte), key=lambda x: (x[0], -x[2], B.por_n[x[3]]['chave']))
    r, familias = [], set()
    for d, abaixo, giro, n, regiao, lado in muito:
        f = B.por_n[n]['familia']
        if f not in familias and len(r) < limite:
            familias.add(f)
            r.append(B.exemplo(n) | dict(regiao=regiao, lado=lado, giro_graus=_curto(giro), distorcao=_curto(d), abaixo_do_limiar=abaixo, pior_que_pct=round(100 * sum(x[0] < d for x in muito) / len(muito), 1), analise=B.por_n[n]['chave']))
    return dict(estado='ok', giro_minimo_graus=round(corte, 1), regioes_comparadas=len(muito), mediana_da_distorcao=round(float(np.median([x[0] for x in muito])), 4), exemplos=r,
                medida_por='ocorrências ativas no recorte: abaixo do limiar de entrada sai 0' if F.osso or F.janela else 'extremo do clipe',
                nota='giro é o maior afastamento da pose mediana do clipe ou a maior torção, na região. Pouca distorção aqui é número baixo, não prova de bom acabamento')
