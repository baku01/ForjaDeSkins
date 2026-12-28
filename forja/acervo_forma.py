"""Forma de cada slot do catálogo: geometria, rig, pesos, UV, textura e material, lidos do WAD e resumidos no índice `idx`.

Contrato do lote: `VERSAO`, `preparar(db)`, `indexar(db, slot)` e `consultar(db, slot, **opcoes)`. `db` tem a base como banco principal (só leitura) e
o índice anexado como `idx`. A transação é de quem chama: aqui não há commit, rollback nem executescript.

O que se guarda é medida, nunca vértice, peso ou pixel. Cada bloco é identificado pelo conteúdo das entradas (soma do índice do WAD) e por VERSAO:
cromas da mesma malha apontam para o mesmo bloco. O detalhe (um cotovelo, uma submalha, um clipe) sai do WAD só quando pedido.
Comprimentos em cm no repouso, sem o `skinScale`. Medida que não existe fica em `lacunas`, com o motivo, e nunca vira zero.
"""
import hashlib
import json
import math
import re
from collections import Counter, OrderedDict, defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import estudo, formatos as fm
from .anatomia import corpo, corpo_amplo, tipo_apendice
from .base import cor, medir
from .catalogo_termos import normal
from .decisao.sinais import corpo_em_numeros
from .esqueleto import Esqueleto, orto, para_interno
from .percepcao import _casco
from .projeto import pasta_do_jogo


def _versao():
    # Tudo o que entra numa medida guardada. Mudou um, os blocos são refeitos.
    p = Path(__file__).parent
    arquivos = [p / f'{x}.py' for x in ('acervo_forma', 'formatos', 'transformacoes', 'esqueleto', 'anatomia', 'percepcao', 'base/cor', 'base/medir', 'decisao/sinais')]
    return 'forma1-' + hashlib.sha256(b''.join(x.read_bytes() for x in arquivos + sorted(p.glob('forja_nucleo.*')))).hexdigest()[:12]


VERSAO = _versao()
SOLDA = .01                       # cm: vértices mais perto que isto são a mesma posição
AMOSTRAS = 6000                   # pontos da paleta, espalhados por área
VISTAS = ('frente', 'lado', 'topo', 'jogo')
ERROS = (KeyError, ValueError, IndexError, AssertionError, RuntimeError, np.linalg.LinAlgError)
# O nome indica arma, não prova. `bow` sozinho casaria com Elbow, HairBow e Bowl.
ARMA = re.compile(r'(?i)weapon|sword|(?<!shoulder)blade|(?:^|_)axe|gun(?![a-z])|staff|shield|(?<!el)(?<!hair)bow(?!l)|spear|hammer|scythe|(?:^|_)lance|dagger|shuriken|knife|katana|rifle|pistol|cannon|trident')
LADO = dict(esquerdo='l', esquerda='l', left='l', l='l', e='l', direito='r', direita='r', right='r', r='r', d='r')
MARCOS = dict(ombro='ombro', braco='ombro', umero='ombro', cotovelo='cotovelo', antebraco='cotovelo', mao='mao', punho='mao', coxa='coxa', joelho='joelho', canela='joelho', pe='pe',
              tornozelo='pe', cabeca='cabeca', pescoco='pescoco', peito='peito', tronco='peito', quadril='quadril', bacia='quadril')
REGIAO = dict(ombro='braco', cotovelo='antebraco', mao='mao', coxa='coxa', joelho='canela', pe='pe', dedo='pe', cabeca='cabeca', pescoco='cabeca', peito='tronco', quadril='tronco')
ANTES = dict(cotovelo='ombro', mao='cotovelo', joelho='coxa', pe='joelho')
DEPOIS = dict(ombro='cotovelo', cotovelo='mao', coxa='joelho', joelho='pe')
SECOES = dict(geometria='geometria', malha='geometria', topologia='geometria', silhueta='corpo', aabb='corpo', dimensoes='corpo', escala='corpo', rig='rig', esqueleto='rig',
              hierarquia='rig', articulacoes='rig', proporcoes='rig', pesos='pesos', uv='uv', ilhas='uv', textura='textura', paleta='textura', cor='textura', material='material',
              shader='material', arma='arma', armas='arma', acoes='arma', semelhantes='semelhantes', comparacao='semelhantes')
# O que o material declara e o desenho da Forja não executa.
RECURSOS = dict(fresnel='fresnel|rim', emissivo='emissi|bloom|glow', rolagem='scroll|pann|flow', matcap='matcap', dissolucao='dissolve|erosion', iridescencia='iridesc',
                espaco_de_tela='screen_?space|^ss_', deforma_vertice='vertex_?deform|deform_?noise', contorno='outline', especular='specular|^rma')
LIMITES = ('O shader não é executado: luz, fresnel, brilho, transparência misturada e animação do material não entram na paleta nem na silhueta.',
           'Arma, marco e apêndice são reconhecidos pelo nome do osso. É inferência, não função confirmada.',
           'Medidas no repouso e sem física. Visibilidade inicial do BIN, sem níveis, condições nem eventos de clipe.')


# ------------------------------------------------------------------ índice
def preparar(db):
    db.execute('create table if not exists idx.forma_blocos (id integer primary key, tipo text not null, chave blob not null, dados text not null, unique(tipo,chave))')
    db.execute('''create table if not exists idx.forma_slots (ch text not null, skin integer not null, versao text not null, estado text not null, fontes text not null,
                  blocos text not null, aspecto text not null, resumo text not null, lacunas text not null, primary key(ch,skin)) without rowid''')


def limpar(db):
    """Tira blocos que nenhum slot usa mais (patch ou versão antiga). Chamada explícita de quem mantém o índice."""
    return db.execute('''delete from idx.forma_blocos where id not in
        (select j.value from idx.forma_slots s, json_tree(s.blocos) j where j.type='integer')''').rowcount


def _json(x):
    return json.dumps(x, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def _curto(x, casas=3):
    """Pronto para JSON: arredonda, converte numpy e troca não finito por nulo."""
    if isinstance(x, dict):
        return {str(k): _curto(v, casas) for k, v in x.items()}
    if isinstance(x, (list, tuple, np.ndarray)):
        return [_curto(v, casas) for v in x]
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, (float, np.floating)):
        return round(float(x), casas) if math.isfinite(x) else None
    return int(x) if isinstance(x, np.integer) else x


class _Blocos:
    """Bloco por conteúdo. Consulta não grava: o que ela calcular fica numa memória pequena do processo."""
    memoria = OrderedDict()

    def __init__(self, db, gravar):
        self.db, self.gravar, self.novos = db, gravar, Counter()

    def __call__(self, tipo, entradas, calcular):
        chave = hashlib.blake2b(_json([VERSAO, tipo, entradas]).encode(), digest_size=16).digest()
        busca = 'select id,dados from idx.forma_blocos where tipo=? and chave=?'
        if linha := self.db.execute(busca, (tipo, chave)).fetchone():
            return linha[0], json.loads(linha[1])
        if chave in self.memoria:
            self.memoria.move_to_end(chave)
            dados = self.memoria[chave]
        else:
            dados = _json(_curto(calcular()))
            self.memoria[chave] = dados
            if len(self.memoria) > 64:
                self.memoria.popitem(last=False)
        if not self.gravar:
            return None, json.loads(dados)
        # A memória guarda só o conteúdo. A linha é conferida no banco, porque o lote pode ter desfeito a transação.
        self.novos[tipo] += self.db.execute('insert or ignore into idx.forma_blocos(tipo,chave,dados) values(?,?,?)', (tipo, chave, dados)).rowcount
        return self.db.execute(busca, (tipo, chave)).fetchone()[0], json.loads(dados)


# ------------------------------------------------------------------ arquivos do jogo
class _Fonte:
    """WAD com a identidade de cada arquivo. O índice do WAD v3 já traz a soma do conteúdo: provar que nada mudou não exige descompactar."""

    def __init__(self, caminho):
        self.w, self.bins = fm.Wad(caminho), OrderedDict()
        with open(caminho, 'rb') as f:
            cab = f.read(272)
            n = int.from_bytes(cab[268:272], 'little')
            t = np.frombuffer(f.read(32 * n), [('h', '<u8'), ('pos', '<u4', 2), ('tam', '<u4'), ('tipo', '<u4'), ('soma', '<u8')])
        self.soma = dict(zip(t['h'].tolist(), zip(t['soma'].tolist(), t['tam'].tolist()))) if cab[2] == 3 else {}

    @staticmethod
    def chave(x):
        return x if isinstance(x, int) else fm.hash_caminho(x.lower())

    def tem(self, x):
        return self.chave(x) in self.w.blocos

    def bytes(self, x):
        return self.w.ler(self.chave(x))

    def identidade(self, x):
        """Texto curto que muda com o conteúdo; None se o arquivo não está neste WAD."""
        h = self.chave(x)
        if h not in self.w.blocos:
            return None
        if h in self.soma:
            return '%016x%x' % self.soma[h]
        return hashlib.blake2b(self.w.ler(h), digest_size=12).hexdigest()

    def bin(self, x):
        """Interface de `cor.Ficha`, com memória limitada."""
        k = self.chave(x)
        if k not in self.bins:
            try:
                b = fm.Bin(self.bytes(k))
                self.bins[k] = b, {e.hash: e for e in b.entradas}
            except (KeyError, ValueError):
                self.bins[k] = None
            if len(self.bins) > 24:
                self.bins.popitem(last=False)
        self.bins.move_to_end(k)
        return self.bins[k]


@lru_cache(2)
def _aberto(caminho, _hora, _tamanho):
    return _Fonte(caminho)


@lru_cache(1)
def _patch_do_cliente(meta, _hora):
    return json.loads(meta.read_text(encoding='utf8')).get('version')


def _fonte(db, slot):
    """-> (fonte, None) ou (None, motivo). Sem cliente ou com patch diferente nada é medido."""
    try:
        meta = pasta_do_jogo() / 'content-metadata.json'
    except SystemExit as e:
        return None, str(e)
    patch = db.execute("select valor from meta where chave='patch'").fetchone()
    if not meta.is_file() or patch is None or _patch_do_cliente(meta, meta.stat().st_mtime_ns) != patch[0]:
        return None, 'patch do cliente diferente do patch da base, ou desconhecido'
    linha = db.execute('select wad from campeoes where ch=?', (slot['ch'],)).fetchone()
    try:
        p = estudo.wad_catalogo(linha[0])
    except (KeyError, TypeError):
        return None, 'WAD do personagem ausente'
    s = p.stat()
    return _aberto(str(p), s.st_mtime_ns, s.st_size), None


# ------------------------------------------------------------------ rig
def _ang(a, b):
    n = np.linalg.norm(a) * np.linalg.norm(b)
    return float(np.degrees(np.arccos(np.clip(a @ b / n, -1, 1)))) if n > 1e-9 else None


def _regioes(E, C):
    """Região de cada osso: a do marco mais próximo acima dele. Arma e peça solta têm região própria."""
    dono = {i: REGIAO[k.partition('_')[0]] + k[len(k.partition('_')[0]):] for k, i in C.items()}
    r = [''] * len(E)
    for i in E.ordem:
        p, n = int(E.pai[i]), E.nomes[i]
        acima = r[p] if p >= 0 else 'sem_marco'
        if i in dono:
            r[i] = dono[i]
        elif ARMA.search(n):
            r[i] = 'arma'
        else:
            r[i] = 'solta' if acima != 'arma' and not re.search('(?i)elbow', n) and tipo_apendice(n) != 'outro' else acima
    return r


def _abaixo(E, i, de):
    while i >= 0 and i != de:
        i = int(E.pai[i])
    return i == de


def _proporcoes(E, C):
    """Comprimentos entre marcos ligados na hierarquia. -> (medidas, lacunas)"""
    P, falta, r = E.bind[:, :3, 3] * 100, {}, {}

    def mede(nome, a, b, ligados=True):
        if a not in C or b not in C:
            falta[nome] = 'sem marco: ' + ', '.join(k for k in (a, b) if k not in C)
        elif C[a] == C[b]:
            falta[nome] = f'{a} e {b} são o mesmo osso'
        elif ligados and not _abaixo(E, C[b], C[a]):
            falta[nome] = f'{E.nomes[C[b]]} não descende de {E.nomes[C[a]]}'
        else:
            r[nome] = float(np.linalg.norm(P[C[a]] - P[C[b]]))
    for l in ('_l', '_r'):
        for nome, a, b in (('braco', 'ombro', 'cotovelo'), ('antebraco', 'cotovelo', 'mao'), ('coxa', 'coxa', 'joelho'), ('canela', 'joelho', 'pe')):
            mede(nome + l, a + l, b + l)
        if r.get('braco' + l) and 'antebraco' + l in r:
            r['alcance' + l] = r['braco' + l] + r['antebraco' + l]
            r['antebraco_por_braco' + l] = r['antebraco' + l] / r['braco' + l]
    for nome, a, b in (('tronco', 'quadril', 'peito'), ('pescoco', 'peito', 'cabeca'), ('ombros', 'ombro_l', 'ombro_r'), ('quadris', 'coxa_l', 'coxa_r')):
        mede(nome, a, b, False)
    if c := medir.ossos(E, C):
        r['corpo'] = c * 100
        r.update({f'{k}_por_corpo': r[k] / r['corpo'] for k in ('braco_l', 'braco_r', 'antebraco_l', 'antebraco_r', 'alcance_l', 'alcance_r', 'ombros') if k in r})
    else:
        falta['corpo'] = 'sem perna, cabeça ou ligação entre elas'
    if (h := medir.pe_a_cabeca(E, C)) > .1:
        r['pe_a_cabeca'] = h * 100
        r.update({f'alcance_por_altura{l}': r['alcance' + l] / r['pe_a_cabeca'] for l in ('_l', '_r') if 'alcance' + l in r})
    else:
        falta['pe_a_cabeca'] = 'sem marco de cabeça'
    return r, falta


def _vinculo(E):
    """Vínculo original (inversa do bind, que prende a pele) contra a pose de repouso (TRS local em cadeia)."""
    T, R, S = E.sk.locais()
    with np.errstate(all='ignore'):
        W = E.fk(T[None], R[None], S[None])[0]
        d = np.linalg.norm(W[:, :3, 3] - E.bind[:, :3, 3], axis=1) * 100
        g = np.full(len(E), np.nan)
        ok = np.isfinite(W).all((1, 2)) & np.isfinite(E.bind).all((1, 2)) & (np.linalg.norm(W[:, :3, :3], axis=1).min(1) > 1e-6)
        if ok.any():
            q = np.swapaxes(orto(E.bind[ok]), 1, 2) @ orto(W[ok])
            g[ok] = np.degrees(np.arccos(np.clip((np.trace(q, axis1=1, axis2=2) - 1) / 2, -1, 1)))
    return d, g, ok


def _rig(dados):
    E = Esqueleto(dados)
    n, C, D = len(E), corpo_amplo(E), corpo(E)
    filhos, fundo = Counter(int(p) for p in E.pai if p >= 0), np.zeros(n, int)
    for i in E.ordem:
        fundo[i] = fundo[E.pai[i]] + 1 if E.pai[i] >= 0 else 0
    prop, falta = _proporcoes(E, C)
    P = E.bind[:, :3, 3]
    juntas = {}
    for k, a in ANTES.items():
        for l in ('_l', '_r'):
            b = 'dedo' if k == 'pe' else DEPOIS.get(k)
            if k + l in C and a + l in C and b and b + l in C and len({C[k + l], C[a + l], C[b + l]}) == 3:
                x = C[k + l]
                acima, p = 0, int(E.pai[x])
                while p >= 0 and p != C[a + l]:
                    acima, p = acima + 1, int(E.pai[p])
                juntas[k + l] = dict(osso=E.nomes[x], angulo=_ang(P[C[a + l]] - P[x], P[C[b + l]] - P[x]), filhos=filhos[x], auxiliares_acima=acima if p >= 0 else None)
    d, g, ok = _vinculo(E)
    fora = np.flatnonzero(~ok | (d > .1) | (g > 1))
    infl, reg = set(E.infl.tolist()), _regioes(E, C)
    armas = [i for i in range(n) if reg[i] == 'arma' and ARMA.search(E.nomes[i])]
    numeros = corpo_em_numeros(E, C, .01, None, [])              # altura .01 m: as distâncias saem em cm
    return dict(ossos=n, influencias=len(E.infl), ossos_influentes=len(infl), raizes=int((E.pai < 0).sum()), pontas=n - len(filhos), ramificacoes=sum(v > 1 for v in filhos.values()),
                profundidade=int(fundo.max()) if n else 0, marcos={k: E.nomes[i] for k, i in C.items()}, marcos_proprios=sorted(set(C) - set(D)), proporcoes=prop, juntas=juntas,
                vinculo_x_repouso=dict(ossos_comparados=int(ok.sum()), denominador=n, diferentes=len(fora), limite='0,1 cm ou 1 grau', maior_cm=float(d[ok].max()) if ok.any() else None,
                                       maior_graus=float(g[ok].max()) if ok.any() else None, exemplos=[E.nomes[i] for i in fora[:6]]),
                armas=[dict(osso=E.nomes[i], pai=E.nomes[E.pai[i]] if E.pai[i] >= 0 else None, ligado_a=_marco_acima(E, C, i), influencia=i in infl)
                       for i in armas[:24]], ossos_de_arma=len(armas),
                numeros={k: numeros.get(k) for k in ('perna', 'braco', 'tronco', 'pescoco', 'ombros', 'base')}, lacunas={'proporcoes.' + k: v for k, v in falta.items()})


def _marco_acima(E, C, i):
    dono, p = {v: k for k, v in C.items()}, int(E.pai[i])
    while p >= 0 and p not in dono:
        p = int(E.pai[p])
    return dono.get(p)


# ------------------------------------------------------------------ malha
class _Modelo:
    """SKN em cm, com a frente em −Y, e os pesos já em índice de osso."""

    def __init__(self, skn, E=None):
        d = fm.ler_skn(skn)
        v, i = d['v'], d['idx'].astype(np.int64)
        self.E, self.n, self.tipo = E, len(v), v.dtype.itemsize
        self.p, self.uv = para_interno(v['p']) * 100, v['uv'].astype(float)
        self.normal_nula = np.linalg.norm(v['n'], axis=1) < 1e-6
        self.nomes, F, S, self.fora = [], [], [], 0
        for nome, v0, nv, i0, ni in d['subs']:
            f = i[i0:i0 + ni // 3 * 3].reshape(-1, 3)[:, [0, 2, 1]]
            bom = ((f >= v0) & (f < min(v0 + nv, len(v)))).all(1)
            self.fora += int((~bom).sum())
            F.append(f[bom])
            S.append(np.full(int(bom.sum()), len(self.nomes)))
            self.nomes.append(nome if nome not in self.nomes else f'{nome}#{len(self.nomes)}')
        self.F, self.S = np.concatenate(F or [np.zeros((0, 3), int)]), np.concatenate(S or [np.zeros(0, int)])
        self.sub = np.full(self.n, -1)
        self.sub[self.F.ravel()] = np.repeat(self.S, 3)
        self.finito = np.isfinite(self.p).all(1) & np.isfinite(self.uv).all(1)
        P = np.where(self.finito[:, None], self.p, 0)
        c = np.cross(P[self.F[:, 1]] - P[self.F[:, 0]], P[self.F[:, 2]] - P[self.F[:, 0]])
        self.area = np.linalg.norm(c, axis=1) / 2
        q = np.rint(P / SOLDA).astype(np.int64)
        q -= q.min(0) if len(q) else 0
        lado = q.max(0) + 1 if len(q) else np.ones(3, int)
        self.pos = np.unique((q[:, 0] * lado[1] + q[:, 1]) * lado[2] + q[:, 2], return_inverse=True)[1].ravel()
        if E is not None:
            b, self.w = v['b'].astype(int), v['w'].astype(float)
            self.sem_osso = int(((b >= len(E.infl)) & (self.w > 0)).any(1).sum())
            self.b = np.where(self.w > 0, E.infl[np.minimum(b, len(E.infl) - 1)], 0)

    def faces(self, nomes=None):
        """Máscara das faces das submalhas pedidas."""
        return np.ones(len(self.F), bool) if nomes is None else np.isin(self.S, [k for k, n in enumerate(self.nomes) if n in nomes])


def _componentes(n, a, b):
    """Peças ligadas pelos pares (a, b), sem laço por aresta. -> rótulo de cada um dos n."""
    r = np.arange(n)
    while True:                                 # cada volta junta raízes; as cadeias se achatam em potências de dois
        x, y = r[a], r[b]
        if (x == y).all():
            return r
        np.minimum.at(r, np.maximum(x, y), np.minimum(x, y))
        while (r != r[r]).any():
            r = r[r]


def _pecas(g, f):
    if not len(f):
        return 0
    q = g[f]
    u, i = np.unique(q, return_inverse=True)
    i = i.reshape(-1, 3)
    return len(np.unique(_componentes(len(u), np.r_[i[:, 0], i[:, 1]], np.r_[i[:, 1], i[:, 2]])))


def _arestas(q):
    """Triângulos em índice -> (chaves das arestas, usos, usos no sentido crescente)"""
    a, b = q.ravel(), q[:, [1, 2, 0]].ravel()
    k, i, n = np.unique(np.minimum(a, b) * (int(q.max(initial=0)) + 1) + np.maximum(a, b), return_inverse=True, return_counts=True)
    return k, n, np.bincount(i.ravel(), a < b, len(k))


def _topologia(M, m):
    f = M.F[m]
    q = M.pos[f]
    bons = (q[:, 0] != q[:, 1]) & (q[:, 1] != q[:, 2]) & (q[:, 2] != q[:, 0])
    _, n, d = _arestas(q[bons])
    posicoes, soldadas = len(np.unique(q)), len(np.unique(q[bons]))
    return dict(vertices=len(np.unique(f)), posicoes=posicoes, triangulos=len(f), arestas=len(n), arestas_no_arquivo=len(_arestas(f)[0]), pecas=_pecas(M.pos, f[bons]),
                borda=int((n == 1).sum()), nao_variedade=int((n > 2).sum()), sentido_trocado=int(((n == 2) & (d != 1)).sum()), degenerados=int((~bons).sum()),
                repetidos=int(bons.sum()) - len(np.unique(np.sort(q[bons], 1), axis=0)), euler=soldadas - len(n) + int(bons.sum()), area_cm2=float(M.area[m].sum()))


def _uv(M, m):
    """Ilha = triângulos ligados por cantos de mesma posição e mesma UV. Densidade em quadrados de UV por metro (P5, P50, P95), pesada pela área."""
    f, a = M.F[m], M.area[m]
    U = M.uv[f]
    s = ((U[:, 1, 0] - U[:, 0, 0]) * (U[:, 2, 1] - U[:, 0, 1]) - (U[:, 1, 1] - U[:, 0, 1]) * (U[:, 2, 0] - U[:, 0, 0])) / 2
    us = np.unique(f)
    canto = np.full(M.n, -1)
    canto[us] = np.unique(np.c_[M.pos[us], np.rint(M.uv[us] * 1e5).astype(np.int64)], axis=0, return_inverse=True)[1].ravel()
    total, vale = a.sum(), (a > 1e-6) & (np.abs(s) > 1e-12)
    r = dict(ilhas=_pecas(canto, f), area_uv_pct=100 * float(np.abs(s).sum()), sem_area_uv_pct=100 * float(a[np.abs(s) <= 1e-12].sum() / total) if total > 0 else None,
             espelhada_pct=100 * float(min(a[s > 0].sum(), a[s < 0].sum()) / total) if total > 0 else None,
             fora_0_1_pct=100 * float(((M.uv[us] < -1e-4) | (M.uv[us] > 1.0001)).any(1).mean()) if len(us) else None)
    r['uv_por_metro'] = (100 * cor.quantis(np.sqrt(np.abs(s[vale]) / a[vale]), a[vale], (5, 50, 95))).tolist() if vale.any() else None
    return r


def _caixa(p):
    return dict(minimo=p.min(0), maximo=p.max(0), dimensoes=np.ptp(p, 0)) if len(p) else None


def _malha(skn):
    M = _Modelo(skn)
    usados = np.unique(M.F)
    subs = {n: _topologia(M, M.S == k) | dict(uv=_uv(M, M.S == k), caixa=_caixa(M.p[np.unique(M.F[M.S == k])])) for k, n in enumerate(M.nomes) if (M.S == k).any()}
    return dict(vertices_no_arquivo=M.n, bytes_por_vertice=M.tipo, cor_por_vertice=M.tipo > 52, tangente=M.tipo > 56, submalhas=subs, total=_topologia(M, M.faces()),
                integridade=dict(vertices_sem_uso=M.n - len(usados), nao_finitos=int((~M.finito).sum()), normais_nulas=int(M.normal_nula[usados].sum()), triangulos_fora_da_submalha=M.fora,
                                 submalhas_vazias=[n for k, n in enumerate(M.nomes) if not (M.S == k).any()], solda_cm=SOLDA))


def _silhueta(p, F, vista, lado=192):
    """Triângulos cheios projetados sem perspectiva, dos dois lados da face."""
    c, s = np.cos(cor.INCLINA), np.sin(cor.INCLINA)
    x, y = dict(frente=(p[:, 0], -p[:, 2]), lado=(p[:, 1], -p[:, 2]), topo=(p[:, 0], p[:, 1]), jogo=(p[:, 0], -(p[:, 2] * c + p[:, 1] * s)))[vista]
    q = np.stack([x, y], -1)
    u, f = np.unique(F, return_inverse=True)
    q = q[u]
    tam = np.ptp(q, 0)
    k = .96 / max(tam.max(), 1e-6)
    b = lambda a, t: np.ascontiguousarray(a, t).tobytes()
    dono = np.frombuffer(fm.nu.rasterizar(b((q - q.min(0)) * k + .02, '<f4'), b(f, '<i4'), b(np.zeros(len(u)), '<f4'), 1, lado, 0.)[1], '<i4').reshape(lado, lado)
    cheio = dono >= 0
    area = cheio.sum() / (k * lado) ** 2
    return dict(largura_cm=tam[0], altura_cm=tam[1], area_cm2=area, ocupa_caixa=min(1., area / max(tam.prod(), 1e-6)), ocupa_casco=min(1., _casco(cheio)) if cheio.any() else None)


def _corpo(skl, skn, visiveis):
    """O que aparece no começo: caixa, silhueta e pesos por região. Denominador: vértices usados por estas submalhas."""
    E = Esqueleto(skl)
    M, C = _Modelo(skn, E), corpo_amplo(E)
    m = M.faces(visiveis)
    F = M.F[m]
    us = np.unique(F)
    if not len(us) or not len(E.infl):
        raise ValueError('nenhuma submalha visível com triângulos')
    va = np.bincount(F.ravel(), np.repeat(M.area[m] / 3, 3), M.n)[us]
    nomes, cod = np.unique(_regioes(E, C), return_inverse=True)
    b, w = M.b[us], M.w[us]
    J = np.zeros((len(us), len(E)), np.float32)
    np.add.at(J, (np.arange(len(us))[:, None], b), w)
    R = np.stack([J[:, cod == k].sum(1) for k in range(len(nomes))], 1)
    dona = R.argmax(1)
    regioes = {str(n): dict(com_peso=int((R[:, k] > 0).sum()), dominantes=int((dona == k).sum()), area_pct=100 * float((R[:, k] * va).sum() / max(va.sum(), 1e-9)))
               for k, n in enumerate(nomes) if (R[:, k] > 0).any()}
    onde = {str(n): k for k, n in enumerate(nomes)}
    juntas = {}
    for k, a in ANTES.items():
        for l in ('_l', '_r'):
            x, y = onde.get(REGIAO[a] + l), onde.get(REGIAO[k] + l)
            if x is not None and y is not None:
                juntas[k + l] = dict(mistura=int(((R[:, x] > .1) & (R[:, y] > .1)).sum()), dos_dois_lados=int(((R[:, x] > .1) | (R[:, y] > .1)).sum()))
    arma = onde.get('arma')
    com_arma = {str(n): int(((R[:, arma] > .01) & (R[:, k] > .01)).sum()) for k, n in enumerate(nomes) if k != arma} if arma is not None else {}
    e = _arestas(F)[0]
    base = int(F.max()) + 1
    onde_v = np.full(M.n, -1)
    onde_v[us] = np.arange(len(us))
    x, y = onde_v[e // base], onde_v[e % base]
    salto = np.concatenate([np.abs(J[i] - J[j]).sum(1) / 2 for i, j in zip(np.array_split(x, 1 + len(x) // 8000), np.array_split(y, 1 + len(y) // 8000))])
    usa = (w > 0).sum(1)
    com = np.flatnonzero(J.sum(0) > 0)
    return dict(vertices=len(us), posicoes=len(np.unique(M.pos[us])), triangulos=len(F), area_cm2=float(M.area[m].sum()), caixa=_caixa(M.p[us]),
                silhueta={v: _silhueta(M.p, F, v) for v in VISTAS},
                pesos=dict(por_vertice={str(k): int((usa == k).sum()) for k in range(5) if (usa == k).any()}, soma_errada=int((np.abs(w.sum(1) - 1) > .02).sum()),
                           influencia_invalida=M.sem_osso, ossos_com_peso=len(com), influencias_sem_peso=len(set(E.infl.tolist()) - set(com.tolist())),
                           salto_p95=float(np.percentile(salto, 95)) if len(salto) else None, saltos_fortes_pct=100 * float((salto > .6).mean()) if len(salto) else None,
                           regioes=regioes, juntas=juntas, vertices_com_arma_e=com_arma))


# ------------------------------------------------------------------ textura e material
def _textura(dados):
    if dados[:4] == b'DDS ':
        a = cor._abrir_tex(dados, 512)
        return dict(largura=int.from_bytes(dados[16:20], 'little'), altura=int.from_bytes(dados[12:16], 'little'), formato='DDS', mipmaps=None, bytes=len(dados), **_alfa(a, True))
    cod = dados[9]
    return dict(largura=int.from_bytes(dados[4:6], 'little'), altura=int.from_bytes(dados[6:8], 'little'), formato={10: 'BC1', 11: 'BC1', 12: 'BC3', 20: 'BGRA8'}.get(cod, f'código {cod}'),
                mipmaps=bool(dados[11] & 1), bytes=len(dados), **_alfa(cor._abrir_tex(dados, 512), cod not in (10, 11)))


def _alfa(a, existe):
    # Alfa baixo é um fato do pixel. Se ele recorta ou guarda outro dado depende do material.
    return dict(canal_alfa=existe, alfa_baixo_pct=100 * float((a[..., 3] < 77).mean()) if existe else None)


def _paleta(skn, pinturas):
    """Paleta por área da malha visível. pinturas: {submalha: (textura uint8 ou None, recorta)}. Recorte e submalha sem textura ficam fora da conta e no denominador."""
    M = _Modelo(skn)
    m = M.faces(pinturas)
    F, S, A = M.F[m], M.S[m], M.area[m]
    if A.sum() <= 0:
        raise ValueError('sem área visível')
    n = AMOSTRAS
    t = np.searchsorted(np.cumsum(A) / A.sum(), (np.arange(n) + .5) / n).clip(0, len(F) - 1)
    u = np.sort(np.random.default_rng(3).random((n, 2)), axis=1)
    uv = np.einsum('nkc,nk->nc', M.uv[F[t]], np.stack([u[:, 0], u[:, 1] - u[:, 0], 1 - u[:, 1]], -1))
    c, usa, corta = np.zeros((n, 3)), np.zeros(n, bool), np.zeros(n, bool)
    por = {}
    for k, nome in enumerate(M.nomes):
        s = S[t] == k
        if nome not in pinturas or not s.any():
            continue
        tex, recorta = pinturas[nome]
        por[nome] = dict(area_pct=100 * float(s.mean()), hex=None)
        if tex is None:
            continue
        x = cor._amostra(tex, uv[s])
        c[s], corta[s] = x[:, :3], (x[:, 3] < .3) & recorta
        usa[s] = ~corta[s]
        if usa[s].any():
            por[nome]['hex'] = cor.hexa(x[usa[s], :3].mean(0))
    return dict(cores=cor.paleta(c[usa], np.ones(int(usa.sum())), 6) if usa.sum() >= 50 else None, submalhas=por,
                denominador=dict(amostras=n, area_cm2=float(A.sum()), usada_pct=100 * float(usa.mean()), recortada_pct=100 * float(corta.mean()),
                                 sem_textura_pct=100 * float((~usa & ~corta).mean())))


def _nome(x):
    return estudo.nome(x) if isinstance(x, int) else x


def _material(F, h):
    """O que o BIN declara. `chave ligada` é interruptor ativo; `só declarado` é textura ou parâmetro presente, que não prova uso."""
    e = F.acha(h)
    S = [fm.valor(q, 'TextureName') or '' for q in fm.valor(e, 'samplerValues') or []]
    chaves = {fm.valor(q, 'name') or '': bool(fm.valor(q, 'on', True)) for q in fm.valor(e, 'switches') or []}
    par = {fm.valor(q, 'name') or '': any(fm.valor(q, 'value') or []) for q in fm.valor(e, 'paramValues') or []}
    ligadas = sorted(k for k, v in chaves.items() if v)
    passes = [dict(shader=x if isinstance(x := fm.valor(p, 'shader'), (str, type(None))) else f'{x:08x}', mistura=bool(fm.valor(p, 'blendEnable', False)),
                   fatores=[fm.valor(p, k) for k in ('srcColorBlendFactor', 'dstColorBlendFactor')], dois_lados=fm.valor(p, 'cullEnable', True) is False)
              for t in fm.valor(e, 'techniques') or [] for p in fm.valor(t, 'passes') or []]
    dinamico = fm.campo(e, 'dynamicMaterial')
    recursos = {}
    for k, r in RECURSOS.items():
        if any(re.search(r, n, re.I) for n in ligadas):
            recursos[k] = 'chave ligada'
        elif any(re.search(r, n, re.I) for n in [*S, *(n for n, v in par.items() if v)]):
            recursos[k] = 'só declarado'
    return dict(passes=passes, macros=dict(fm.valor(e, 'shaderMacros') or []), amostradores=sorted(S), chaves_ligadas=ligadas, chaves=len(chaves), parametros=len(par),
                parametros_nao_nulos=sum(par.values()), parametros_dinamicos=[_nome(fm.valor(q, 'name')) for q in fm.valor(dinamico, 'parameters') or []] if dinamico is not None else [],
                recorta_alfa=bool((F.material(h) or {}).get('corte')), nao_simulado=recursos)


def _pintar(F, fonte, asp, nomes):
    """{submalha: (hash da textura de cor ou None, recorta, hash do material, motivo)}, com as mesmas recusas de `cor.desenhar`."""
    r, vistas = {}, {}
    for n in nomes:
        caminhos, mat = F.cor_de(asp, n.split('#')[0])
        h = asp['ov'].get(n.split('#')[0].lower(), (None, None))
        h = None if h[0] else h[1] or asp['mat']
        escolha, motivo = None, 'material sem textura de cor'
        for z in caminhos:
            k = fonte.chave(z)
            if k not in vistas:
                vistas[k] = None
                if k in cor.de_dados():
                    vistas[k] = 'a textura guarda máscaras; a cor vem do shader'
                elif not fonte.tem(k):
                    vistas[k] = 'textura fora do WAD do personagem'
                else:
                    try:
                        y = cor._abrir_tex(fonte.bytes(k), 64)[..., :3].reshape(-1, 3).astype(int)
                        if np.ptp(y, 0).max() < 4 and not 5 < y.mean() < 250:
                            vistas[k] = 'textura lisa preta ou branca; a cor vem do shader'
                    except ERROS as e:
                        vistas[k] = f'textura ilegível: {e}'
            motivo = vistas[k]
            if motivo is None:
                escolha = k
                break
        r[n] = escolha, mat is None or mat['corte'], h if h and F.acha(h) is not None else None, motivo
        if h and F.acha(h) is None:
            r[n] = *r[n][:3], motivo or 'material apontado pelo BIN não foi encontrado'
    return r


# ------------------------------------------------------------------ um slot
def _avaliar(db, slot, fonte, gravar):
    """Tudo o que se guarda de um slot. -> dict(estado, fontes, blocos, dados, aspecto, resumo, lacunas, novos)"""
    ch, skin = slot['ch'], int(slot['skin'])
    guarda, falta, ids, dados = _Blocos(db, gravar), {}, {}, {}
    fontes = {}

    def fonte_de(*caminhos):
        fontes.update({fonte.chave(x): fonte.identidade(x) for x in caminhos if x is not None})
    fonte_de(f'data/characters/{ch}/skins/skin{skin}.bin')

    def bloco(nome, entradas, calcular):
        try:
            ids[nome], dados[nome] = guarda(nome, entradas, calcular)
        except ERROS as e:
            falta[nome] = f'{type(e).__name__}: {str(e)[:120]}'
    F = asp = None
    try:
        F = cor.Ficha(fonte, ch, skin)
        asp = F.aspecto()
        fonte_de(*F.links)
    except (*ERROS, StopIteration, AttributeError) as e:
        falta['material'] = falta['textura'] = falta['visibilidade'] = f'BIN da skin: {str(e)[:100] or type(e).__name__}'
    skl, skn = (fonte.chave(asp[k]) if asp and asp[k] else int(slot[k], 16) if slot[k] else None for k in ('skl', 'skn'))
    fonte_de(skl, skn)
    i_skl, i_skn = fontes.get(skl), fontes.get(skn)
    if i_skl:
        bloco('rig', [i_skl], lambda: _rig(fonte.bytes(skl)))
        falta.update(dados.get('rig', {}).get('lacunas', {}))
    else:
        falta['rig'] = 'SKL ausente'
    if i_skn:
        bloco('malha', [i_skn], lambda: _malha(fonte.bytes(skn)))
    else:
        falta['malha'] = 'SKN ausente'
    aspecto, resumo = dict(submalhas={}), {}
    if 'malha' in dados:
        nomes = list(dados['malha']['submalhas'])
        some = F.esconde() if F else set()
        ver = [n for n in nomes if fm.H(n.split('#')[0]) not in some]
        aspecto['escondidas'] = [n for n in nomes if n not in ver] if F else None
        if not ver:
            falta['corpo'] = 'o BIN esconde todas as submalhas no começo'
        elif i_skl:
            bloco('corpo', [i_skl, i_skn, ver], lambda: _corpo(fonte.bytes(skl), fonte.bytes(skn), ver))
        else:
            falta['corpo'] = 'SKL ausente'
        if F:
            _aparencia(F, fonte, asp, nomes, ver, skn, i_skn, bloco, guarda, fontes, falta, ids, dados, aspecto)
    if F:
        if fm.valor(fm.campo(F.e, 'SkinUpgradeData') or fm.Entrada(0, 0, []), 'mGearSkinUpgrades') or fm.valor(F.e, 'PersistentEffectConditions'):
            falta['visibilidade.formas'] = 'há níveis ou condições no BIN; só o começo foi medido'
        aspecto['bin'] = {k: _curto(v) for k in ('selfIllumination', 'fresnel', 'fresnelColor', 'reflectionFresnel', 'reflectionFresnelColor', 'overrideBoundingBox')
                          if (v := fm.valor(F.m, k)) is not None}
    g, r, c = dados.get('malha', {}).get('total', {}), dados.get('rig', {}), dados.get('corpo', {})
    resumo = dict(vertices=g.get('vertices'), posicoes=g.get('posicoes'), arestas=g.get('arestas'), triangulos=g.get('triangulos'), submalhas=len(aspecto['submalhas']) or None,
                  visiveis=len(aspecto['submalhas']) - len(aspecto.get('escondidas') or []) if aspecto['submalhas'] else None, ossos=r.get('ossos'), influencias=r.get('influencias'),
                  marcos=len(r['marcos']) if r else None, ossos_de_arma=r.get('ossos_de_arma'), ossos_com_peso=c.get('pesos', {}).get('ossos_com_peso'),
                  ilhas_uv=sum(s['uv']['ilhas'] for s in dados['malha']['submalhas'].values()) if g else None,
                  texturas=len(ids.get('texturas', [])) if F and g else None, materiais=len(ids.get('materiais', [])) if F and g else None)
    # parcial: falta um bloco inteiro. com_lacunas: todos medidos, com alguma propriedade sem valor.
    estado = 'sem_malha' if not i_skn else 'falha' if 'malha' not in dados else 'parcial' if {'rig', 'corpo', 'paleta'} - set(dados) else 'com_lacunas' if falta else 'completo'
    return dict(estado=estado, fontes=_assinar(fontes), blocos=ids, dados=dados, aspecto=aspecto, resumo=resumo, lacunas=falta, novos=dict(guarda.novos))


def _aparencia(F, fonte, asp, nomes, ver, skn, i_skn, bloco, guarda, fontes, falta, ids, dados, aspecto):
    try:
        P = _pintar(F, fonte, asp, nomes)
    except (*ERROS, AttributeError, TypeError) as e:
        falta['material'] = falta['textura'] = f'{type(e).__name__}: {str(e)[:120]}'
        return
    abertas = lru_cache(12)(lambda k: cor._abrir_tex(fonte.bytes(k), 512))
    tex, mat = [], []
    ids['texturas'], ids['materiais'], dados['texturas'], dados['materiais'] = [], [], [], []
    for n, (t, _, h, motivo) in P.items():
        if motivo:
            falta[f'textura.{n}'] = motivo
        if t is not None and t not in tex:
            fontes[t] = fonte.identidade(t)
            i, d = guarda('textura', [fontes[t]], lambda t=t: _textura(fonte.bytes(t)))
            tex.append(t)
            ids['texturas'].append(i)
            dados['texturas'].append(d)
        if h is not None and h not in mat:
            try:
                d = _curto(_material(F, h))
                i, d = guarda('material', d, lambda d=d: d)
            except (*ERROS, AttributeError, TypeError) as e:
                falta[f'material.{n}'] = f'{type(e).__name__}: {str(e)[:100]}'
                i, d = None, None
            mat.append(h)
            ids['materiais'].append(i)
            dados['materiais'].append(d)
        q = dados['malha']['submalhas'][n]['uv']['uv_por_metro']
        x = dados['texturas'][tex.index(t)] if t is not None else None
        # [textura, material, texels por cm]: as duas primeiras são posições em `texturas` e `materiais`
        aspecto['submalhas'][n] = [tex.index(t) if t is not None else None, mat.index(h) if h is not None else None,
                                   round(q[1] / 100 * math.sqrt(x['largura'] * x['altura']), 2) if x and q else None]
    aspecto['texturas'], aspecto['materiais'] = [f'{t:016x}' for t in tex], [f'{h:08x}' for h in mat]
    shaders = [p['shader'] for m in dados['materiais'] if m for p in m['passes']]
    if any(x and re.fullmatch('[0-9a-f]{8}', x) and not re.search('[g-z_/]', _nome(int(x, 16))) for x in shaders):
        falta['material.shader'] = 'nome do shader fora do dicionário local; fica o hash'
    if ver and any(P[n][0] is not None for n in ver):
        entrada = [i_skn, [[n, fontes.get(P[n][0]), bool(P[n][1])] for n in ver]]
        bloco('paleta', entrada, lambda: _paleta(fonte.bytes(skn), {n: (abertas(P[n][0]) if P[n][0] is not None else None, bool(P[n][1])) for n in ver}))
    elif ver:
        falta['paleta'] = 'nenhuma submalha visível tem textura de cor legível'


def _assinar(fontes):
    """Quais arquivos sustentam o slot e uma soma das identidades. Arquivo que falta também conta: se aparecer, o slot é refeito."""
    ordem = sorted(fontes)
    return dict(arquivos=[f'{h:016x}' for h in ordem], soma=hashlib.blake2b(_json([fontes[h] for h in ordem]).encode(), digest_size=16).hexdigest())


def _vale(linha, fonte):
    if linha is None or linha['versao'] != VERSAO:
        return False
    f = json.loads(linha['fontes'])
    return _assinar({h: fonte.identidade(h) for x in f['arquivos'] for h in [int(x, 16)]}) == f


def _linha(db, ch, skin):
    return db.execute('select * from idx.forma_slots where ch=? and skin=?', (ch, int(skin))).fetchone()


def indexar(db, slot):
    """Mede e grava um slot. -> resumo compacto. Slot com as mesmas fontes e a mesma versão não é refeito."""
    ident = f"{slot['ch']}/{slot['skin']}"
    fonte, motivo = _fonte(db, slot)
    if fonte is None:
        return dict(id=ident, estado='indisponivel', reuso=False, motivo=motivo, contagens={}, novos={}, lacunas=['tudo'])
    linha = _linha(db, slot['ch'], slot['skin'])
    if _vale(linha, fonte):
        return dict(id=ident, estado=linha['estado'], reuso=True, contagens=json.loads(linha['resumo']), novos={}, lacunas=sorted(json.loads(linha['lacunas'])))
    r = _avaliar(db, slot, fonte, True)
    db.execute('insert or replace into idx.forma_slots values(?,?,?,?,?,?,?,?,?)', (slot['ch'], int(slot['skin']), VERSAO, r['estado'],
               *(_json(r[k]) for k in ('fontes', 'blocos', 'aspecto', 'resumo', 'lacunas'))))
    return dict(id=ident, estado=r['estado'], reuso=False, contagens=r['resumo'], novos=r['novos'], lacunas=sorted(r['lacunas']))


# ------------------------------------------------------------------ consulta
def _guardado(db, linha):
    ids = json.loads(linha['blocos'])
    pega = lambda i: json.loads(db.execute('select dados from idx.forma_blocos where id=?', (i,)).fetchone()[0]) if i is not None else None
    return dict(estado=linha['estado'], aspecto=json.loads(linha['aspecto']), resumo=json.loads(linha['resumo']), lacunas=json.loads(linha['lacunas']),
                dados={k: [pega(i) for i in v] if isinstance(v, list) else pega(v) for k, v in ids.items()})


@lru_cache(2)
def _modelo(fonte, skl, skn):
    E = Esqueleto(fonte.bytes(skl))
    return E, _Modelo(fonte.bytes(skn), E)


def _arquivos(slot):
    if not slot['skl'] or not slot['skn']:
        raise ValueError('slot sem SKL ou SKN na base')
    return int(slot['skl'], 16), int(slot['skn'], 16)


def _resolver(pedido, E, submalhas):
    """Texto livre -> (seção, marco, osso, submalha). O que não casar volta tudo nulo."""
    if not pedido:
        return None, None, None, None
    t = normal(str(pedido)).strip().replace(' ', '_')
    if E is not None:
        baixo = [n.lower() for n in E.nomes]
        if t in baixo:
            return None, None, baixo.index(t), None
    if s := next((s for s in submalhas if normal(s) == t), None):
        return None, None, None, s
    if t in SECOES:
        return SECOES[t], None, None, None
    partes = t.split('_')
    return None, next((MARCOS[p] for p in partes if p in MARCOS), None), None, None


def _pesos_de(M, C, i, visiveis, marco=None, lado=''):
    """Pesos de um osso e, se ele é uma junta, a passagem do membro de cima para o de baixo."""
    E = M.E
    F = M.F[M.faces(visiveis)]
    us = np.unique(F)
    b, w, p = M.b[us], M.w[us], M.p[us]
    total = lambda ossos: (w * np.isin(b, ossos)).sum(1)
    x = total([i])
    tem = x > 0
    va = np.bincount(F.ravel(), np.repeat(M.area[M.faces(visiveis)] / 3, 3), M.n)[us]
    r = dict(osso=E.nomes[i], pai=E.nomes[E.pai[i]] if E.pai[i] >= 0 else None, influencia=bool(i in E.infl),
             denominador=dict(vertices=len(us), posicoes=len(np.unique(M.pos[us])), escopo='submalhas visíveis no começo'),
             com_peso=int(tem.sum()), posicoes_com_peso=len(np.unique(M.pos[us][tem])), dominantes=int((x > .5).sum()), exclusivos=int((x > .999).sum()),
             area_pct=100 * float((x * va).sum() / max(va.sum(), 1e-9)))
    if not tem.any():
        r['lacuna'] = 'nenhum vértice visível usa este osso'
        return r
    r['peso'] = dict(medio=x[tem].mean(), p5_p50_p95=np.percentile(x[tem], (5, 50, 95)), base='vértices com peso neste osso')
    sub = M.sub
    r['por_submalha'] = {M.nomes[k]: dict(com_peso=int((tem & (sub[us] == k)).sum()), vertices=int((sub[us] == k).sum())) for k in np.unique(sub[us][tem])}
    juntos = [(int(((w > 0) & (b == j)).any(1)[tem].sum()), int(j)) for j in np.unique(b[tem][w[tem] > 0]) if j != i]
    r['divide_com'] = [dict(osso=E.nomes[j], vertices=n, peso_medio=total([j])[tem & (total([j]) > 0)].mean()) for n, j in sorted(juntos, reverse=True)[:6]]
    cima, baixo = (C.get(q + lado) if q else None for q in (ANTES.get(marco), DEPOIS.get(marco)))
    if marco in ANTES and cima is not None and baixo is not None:
        reg = np.array(_regioes(E, C))
        A, B = (total(np.flatnonzero(reg == REGIAO[q] + lado)) for q in (ANTES[marco], marco))
        J = E.bind[i, :3, 3] * 100
        a, c = E.bind[cima, :3, 3] * 100 - J, E.bind[baixo, :3, 3] * 100 - J
        q = A + B > .5
        ta, tc = (p[q] - J) @ a / np.linalg.norm(a), (p[q] - J) @ c / np.linalg.norm(c)
        s, parte = np.where(tc >= ta, tc, -ta), (B / np.maximum(A + B, 1e-9))[q]
        meio = (parte > .1) & (parte < .9)
        k = np.linalg.norm(a), np.linalg.norm(c)
        cortes = np.r_[-np.inf, -k[0] * np.array([.5, .25, .1]), 0, k[1] * np.array([.1, .25, .5]), np.inf]
        faixas = [dict(de_cm=u, ate_cm=v, vertices=int(z.sum()), peso_de_baixo=parte[z].mean() if z.any() else None) for u, v in zip(cortes, cortes[1:]) for z in [(s >= u) & (s < v)]]
        r['passagem'] = dict(de=REGIAO[ANTES[marco]] + lado, para=REGIAO[marco] + lado, vertices=int(q.sum()), misturados=int(meio.sum()),
                             faixa_misturada_cm=np.percentile(s[meio], (5, 95)) if meio.sum() >= 3 else None, faixas=faixas,
                             nota='distância ao longo dos ossos; zero na junta, negativo no membro de cima; nulo = sem limite')
        ossos = [j for j in np.flatnonzero(reg == REGIAO[marco] + lado) if j != i and total([j]).any()]
        r['auxiliares_da_regiao'] = [E.nomes[j] for j in ossos[:8]]
    return r


def _membro(M, C, prop, lado, visiveis):
    """Proporções do braço, com a grossura da malha em volta de cada osso."""
    r = {k: prop[k + lado] for k in ('braco', 'antebraco', 'alcance', 'antebraco_por_braco', 'alcance_por_altura') if k + lado in prop}
    for k in ('braco', 'antebraco', 'alcance'):              # as razões por corpo são gravadas com o lado no meio do nome
        if f'{k}{lado}_por_corpo' in prop:
            r[f'{k}_por_corpo'] = prop[f'{k}{lado}_por_corpo']
    E, us = M.E, np.unique(M.F[M.faces(visiveis)])
    dono = M.b[us][np.arange(len(us)), M.w[us].argmax(1)]
    for nome, a, b in (('braco', 'ombro', 'cotovelo'), ('antebraco', 'cotovelo', 'mao')):
        if a + lado in C and b + lado in C:
            q = M.p[us][dono == C[a + lado]]
            o, d = E.bind[C[a + lado], :3, 3] * 100, (E.bind[C[b + lado], :3, 3] - E.bind[C[a + lado], :3, 3]) * 100
            if len(q) >= 6 and d @ d > 1e-6:
                t = np.clip((q - o) @ d / (d @ d), 0, 1)
                r[f'grossura_{nome}'] = dict(raio_mediano_cm=np.median(np.linalg.norm(q - o - t[:, None] * d, axis=1)), vertices=len(q))
    return r


def _armas(db, slot, M, C, lados, visiveis):
    """Arma ligada ao antebraço por hierarquia, por peso e por ação."""
    E = M.E
    reg = np.array(_regioes(E, C))
    us = np.unique(M.F[M.faces(visiveis)])
    b, w = M.b[us], M.w[us]
    na = np.flatnonzero(reg == 'arma')
    A = (w * np.isin(b, na)).sum(1)
    pesos = {int(i): int(((b == i) & (w > 0)).any(1).sum()) for i in na}
    r = dict(ossos_de_arma=len(na), com_peso_visivel=sum(v > 0 for v in pesos.values()), vertices_com_arma=int((A > 0).sum()), vertices=len(us),
             armas=[dict(osso=E.nomes[i], pai=E.nomes[E.pai[i]] if E.pai[i] >= 0 else None, ligado_a=_marco_acima(E, C, i), vertices=pesos[int(i)])
                    for i in sorted(na, key=lambda i: (-pesos[int(i)], i))[:10]], lados={})
    mascaras = {x['mascara']: json.loads(x['pesos']) for x in db.execute('select mascara,pesos from mascaras where grafo=?', (slot['grafo'],))}
    clipes = db.execute('select clipe,categoria,mascara from clipes where grafo=? and anm is not null order by clipe', (slot['grafo'],)).fetchall()
    eventos = db.execute('select clipe,sistema,osso from vfx_eventos where ch=? and skin=? and osso is not null', (slot['ch'], slot['skin'])).fetchall()
    for l in lados:
        i = C.get('cotovelo' + l)
        if i is None:
            r['lados'][l[1:]] = dict(lacuna='sem marco de cotovelo')
            continue
        ante = [j for j in range(len(E)) if _abaixo(E, j, i)]
        B = (w * np.isin(b, [j for j in ante if reg[j] == 'antebraco' + l])).sum(1)
        T = (w * np.isin(b, [j for j in ante if reg[j] == 'mao' + l])).sum(1)
        acoes = defaultdict(Counter)
        exemplos = defaultdict(list)
        for c in clipes:
            m = mascaras.get(c['mascara']) if c['mascara'] else None
            k = 'corpo_inteiro' if not c['mascara'] else 'mascara_desconhecida' if m is None or i >= len(m) else 'antebraco_na_mascara' if m[i] > 0 else 'antebraco_fora'
            acoes[c['categoria']][k] += 1
            if len(exemplos[k]) < 6:
                exemplos[k].append(c['clipe'])
        nomes = {E.nomes[j].lower() for j in ante}
        ev = [e for e in eventos if nomes & set(e['osso'].lower().split(','))]
        r['lados'][l[1:]] = dict(antebraco=E.nomes[i], armas_abaixo=[E.nomes[j] for j in na if j in ante][:10], vertices_antebraco_e_arma=int(((A > .01) & (B > .01)).sum()),
                                 vertices_mao_e_arma=int(((A > .01) & (T > .01)).sum()),
                                 acoes=dict(clipes=len(clipes), por_categoria={k: dict(v) for k, v in sorted(acoes.items())}, exemplos=dict(exemplos)),
                                 efeitos=dict(presos_do_cotovelo_para_baixo=len(ev), eventos_com_osso=len(eventos), exemplos=[dict(e) for e in ev[:6]]))
    if not clipes:
        r['lacuna'] = 'sem clipes atômicos deste grafo na base'
    if not eventos:
        r['lacuna_efeitos'] = 'vfx_eventos não tem evento com osso para este slot; ausência na base não prova ausência no jogo'
    return r


def _janela(n, inicio, fim):
    a, b = (float(x) if x is not None else y for x, y in ((inicio, 0.), (fim, 1.)))
    if not 0 <= a <= b <= 1:
        raise ValueError('inicio e fim são frações do clipe, de 0 a 1, com inicio até fim')
    a, b = (math.floor(x * (n - 1) + .5) for x in (a, b))         # metade sobe, como no domínio movimento: a mesma fração cai no mesmo quadro
    return np.arange(a, b + 1)


def _relogio(c, do_arquivo=None):
    """O tempo do jogo: um quadro a cada mTickDuration do clipe no grafo, 30 por segundo se o campo falta. A taxa do ANM só informa. Sem grafo (c nulo), fps nulo."""
    r = dict(fps=None, fonte='sem grafo: ritmo desconhecido', fps_do_arquivo=do_arquivo)
    if c is None:
        return r
    t = fm.valor(c, 'mTickDuration')
    if not t:
        return r | dict(fps=30., fonte='padrão de 30, o grafo não diz')
    if not math.isfinite(t) or t < 0:
        return r | dict(fonte=f'mTickDuration inválido no grafo: {t}')
    return r | dict(fps=1 / t, fonte='mTickDuration do grafo')


def _clipe(db, slot, fonte, M, C, nome, lados, inicio, fim):
    """O braço e a arma num clipe: dobra do cotovelo, faixas gravadas e a que osso a arma fica presa."""
    from .base.ver import _vis
    from .referencias.animacoes import preferida
    E, F = M.E, cor.Ficha(fonte, slot['ch'], int(slot['skin']))
    g = F.grafo()
    if not g:
        return dict(clipe=nome, relogio=_relogio(None), lacuna='slot sem grafo legível: nada liga o clipe a um ANM nem diz o ritmo')
    nomes = {id(c): estudo.nome(h) for h, c in g.items()}
    h = int(nome, 16) if re.fullmatch('[0-9a-f]{8}', nome) and int(nome, 16) in g else fm.H(nome)
    folhas = {nomes[id(c)]: c for c in estudo.folhas(g, h)}
    if not folhas:
        perto = sorted(n for n in nomes.values() if normal(nome)[:4] in n.lower())
        return dict(clipe=nome, lacuna='clipe ausente do grafo ou sem ANM', parecidos=perto[:8])
    folha = preferida(nome, list(folhas))
    c = folhas[folha]
    caminho = fonte.chave(estudo.arquivo_do(c))
    r = dict(clipe=nome, folha=folha, outras_folhas=[n for n in folhas if n != folha][:8], anm=f'{caminho:016x}')
    if not slot['grafo']:
        r['grafo_na_base'] = 'nenhum: o BIN aponta um grafo que a base não liga a este slot; clipe e ritmo vêm do BIN, e as tabelas da base não os cobrem'
    if not fonte.tem(caminho):
        return r | dict(lacuna='ANM fora do WAD do personagem')
    if x := db.execute('select m.aditivo from anms a join medidas m on m.conteudo=a.conteudo where a.anm=?', (r['anm'],)).fetchone():
        r['aditivo'] = bool(x[0])
    else:
        r.update(aditivo=None, lacuna_aditivo='ANM sem medida na base: não se sabe se a pose é absoluta')
    if m := fm.valor(c, 'mMaskDataName'):
        r['mascara'] = _nome(m)
    T, R, S, do_arquivo, tem = fm.ler_anm(fonte.bytes(caminho), E.sk)
    r['relogio'] = _relogio(c, do_arquivo)
    fps = r['relogio']['fps']
    if len(ritmos := {_relogio(x)['fps'] for x in folhas.values()}) > 1:
        r['relogio']['outras_folhas_fps'] = sorted(ritmos - {fps}, key=lambda x: x or 0)
    q = _janela(len(T), inicio, fim)
    r['janela'] = dict(quadros=[int(q[0]), int(q[-1])], ms=[1000 * q[0] / fps, 1000 * q[-1] / fps] if fps else None, quadros_medidos=len(q), quadros_do_clipe=len(T), fps=fps)
    if r.get('aditivo'):
        return r | dict(lacuna='clipe aditivo: sem a base, a pose absoluta não tem sentido')
    W = E.fk(T[q], R[q], S[q])
    X = W[..., :3, 3] * 100
    tamanho = np.linalg.norm(W[..., :3, :3], axis=2).min(2)
    r['lados'] = {}
    for l in lados:
        marcos = [C.get(k + l) for k in ('ombro', 'cotovelo', 'mao')]
        if None in marcos:
            r['lados'][l[1:]] = dict(lacuna='faltam marcos do braço')
            continue
        o, k, z = marcos
        ang = np.array([v if (v := _ang(a, b)) is not None else np.nan for a, b in zip(X[:, o] - X[:, k], X[:, z] - X[:, k])])
        P = E.bind[:, :3, 3]
        bom = np.isfinite(ang)
        r['lados'][l[1:]] = dict(faixas_gravadas={E.nomes[i]: bool(tem[i]) for i in marcos}, quadros_validos=int(bom.sum()), angulo_no_repouso=_ang(P[o] - P[k], P[z] - P[k]),
                                 angulo_do_cotovelo=dict(minimo=ang[bom].min(), maximo=ang[bom].max(), amplitude=np.ptp(ang[bom]), nota='180 = braço esticado') if bom.any() else None)
    us = np.unique(M.F[M.faces()])
    conta = Counter(M.b[us][M.w[us] > 0].tolist())
    armas = sorted((i for i in range(len(E)) if _regioes_de(E)[i] == 'arma' and conta[i]), key=lambda i: -conta[i])
    sub = {M.nomes[s] for i in armas for s in np.unique(M.S[(M.b[M.F] == i).any(2).any(1)])}
    vis = [_vis(F, c, int(i), set(), set()) for i in q]
    r['armas'] = []
    suportes = [C[k + l] for k in ('mao', 'cotovelo') for l in ('_l', '_r') if k + l in C]
    for i in armas[:4]:
        ok = tamanho[:, i] > 1e-3
        d = dict(osso=E.nomes[i], faixa_gravada=bool(tem[i]), quadros_encolhida=int((~ok).sum()))
        if ok.sum() >= 2:
            desvios = []
            for s in suportes:
                z = ok & (tamanho[:, s] > 1e-3)
                if z.sum() >= 2:
                    L = np.einsum('nji,nj->ni', orto(W[z][:, s]), X[z, i] - X[z, s])
                    desvios.append((float(np.linalg.norm(L - L.mean(0), axis=1).max()), float(np.linalg.norm(L, axis=1).mean()), s))
            if desvios:
                x = min(desvios)
                d.update(suporte_mais_estavel=E.nomes[x[2]], desvio_cm=x[0], distancia_media_cm=x[1], acompanha=x[0] < 1)
        r['armas'].append(d)
    if len(armas) > 4:
        r['armas_omitidas'] = len(armas) - 4
    r['submalhas_de_arma'] = {s: dict(quadros_visivel=sum(bool(v(fm.H(s.split('#')[0]))) for v in vis), quadros=len(q)) for s in sorted(sub)[:8]}
    return r


@lru_cache(2)
def _regioes_de(E):
    return _regioes(E, corpo_amplo(E))


CAMPOS = ('perna', 'braco', 'tronco', 'pescoco', 'ombros', 'base')


def _dados(db, slot):
    """Blocos de um slot: do índice, se ainda valem, ou medidos agora sem gravar. -> (dados, origem)"""
    fonte, motivo = _fonte(db, slot)
    if fonte is None:
        return {}, motivo
    linha = _linha(db, slot['ch'], slot['skin'])
    return (_guardado(db, linha)['dados'], 'índice') if _vale(linha, fonte) else (_avaliar(db, slot, fonte, False)['dados'], 'calculado agora')


def _cotovelos(d):
    """{lado: braço e mistura de pesos}, nos mesmos termos para qualquer corpo."""
    prop, juntas = (d.get('rig') or {}).get('proporcoes', {}), ((d.get('corpo') or {}).get('pesos') or {}).get('juntas', {})
    r = {}
    for l in 'lr':
        j = juntas.get('cotovelo_' + l)
        r[l] = dict(antebraco_por_braco=prop.get('antebraco_por_braco_' + l), vertices_do_braco=j and j['dos_dois_lados'], misturados=j and j['mistura'],
                    misturados_pct=100 * j['mistura'] / j['dos_dois_lados'] if j and j['dos_dois_lados'] else None)
    return r


def _semelhantes(db, slot, d, top=5):
    """Corpos de outros campeões com o mesmo plano, pela tabela `corpos` da base: razões sobre perna + tronco + pescoço, que não dependem da régua de altura."""
    def razoes(x):
        s = sum(x[k] or math.nan for k in ('perna', 'tronco', 'pescoco'))
        return {k: x[k] / s for k in CAMPOS if x[k] is not None} if math.isfinite(s) else {}
    patch = db.execute("select valor from meta where chave='patch'").fetchone()[0]
    meu = razoes(d['rig']['numeros'])
    plano = db.execute('select morfologia from campeoes where ch=?', (slot['ch'],)).fetchone()[0]
    r = dict(registro=dict(catalogo='tabelas corpos, campeoes e skins da base, com os blocos deste domínio', patch=patch, versao=VERSAO, id=f"{slot['ch']}/{slot['skin']}", skl=slot['skl'], skn=slot['skn'],
                           compatibilidade=f'mesmo plano de corpo ({plano}), repouso, um corpo por campeão, sem o próprio campeão',
                           incertezas='plano e marcos vêm do nome dos ossos; semelhança de proporção não prova função igual'))
    if 'braco' not in meu or d['rig']['marcos_proprios']:
        return r | dict(estado='inconclusivo', lacuna='este rig não tem perna, tronco, pescoço ou braço com marcos comuns')
    # Um corpo por campeão: a skin mais baixa medida. Senão, quem tem mais skins pesaria mais.
    linhas = db.execute(f'''select c.ch,min(c.skin) skin,{','.join('c.' + k for k in CAMPOS)} from corpos c join campeoes k on k.ch=c.ch
        where k.papel='campeao' and k.morfologia is ? and c.ch<>? group by c.ch''', (plano, slot['ch'])).fetchall()
    outros = [(x, q) for x in linhas if 'braco' in (q := razoes(x))]
    if len(outros) < 5:
        return r | dict(estado='inconclusivo', lacuna=f'só {len(outros)} corpos comparáveis no plano {plano}', campeoes_do_plano=len(linhas))
    escala = {}
    for k in meu:
        v = [q[k] for _, q in outros if k in q]
        if len(v) >= 5 and (w := float(np.subtract(*np.percentile(v, (95, 5)))) / 3.29) > 1e-6:
            escala[k] = w
    notas = []
    for x, q in outros:
        comuns = [k for k in escala if k in q]
        if len(comuns) >= 3 and 'braco' in comuns:
            notas.append((math.sqrt(sum(((meu[k] - q[k]) / escala[k]) ** 2 for k in comuns) / len(comuns)), x['ch'], x['skin'], q['braco'], len(comuns)))
    corpos = []
    for w, ch, skin, braco, n in sorted(notas)[:top]:
        irmao = dict(db.execute('select * from skins where ch=? and skin=?', (ch, skin)).fetchone())
        y, origem = _dados(db, irmao)
        corpos.append(dict(id=f'{ch}/{skin}', nome=irmao['nome'], skl=irmao['skl'], skn=irmao['skn'], distancia=w, campos_comuns=n, braco=braco,
                           diferenca_do_braco_pct=100 * (meu['braco'] / braco - 1), pesos=origem, cotovelo=_cotovelos(y)))
    v = np.array([q['braco'] for _, q in outros])
    return r | dict(estado='ok', denominador='perna + tronco + pescoço', minhas_razoes=meu, meu_cotovelo=_cotovelos(d), campeoes_comparados=len(notas), campeoes_do_plano=len(linhas),
                    escala='(P95−P5)/3,29 entre estes campeões', braco_percentil=100 * float((v < meu['braco']).mean()), corpos=corpos,
                    nota='Menor distância é corpo mais parecido nestes campos. Não aprova nem reprova a forma.')


def _atlas(M, m, lado=512):
    """Quanto do quadrado de UV está pintado e quanto se sobrepõe. Só para UV entre 0 e 1."""
    f = M.F[m]
    u, i = np.unique(f, return_inverse=True)
    b = lambda a, t: np.ascontiguousarray(a, t).tobytes()
    U = M.uv[u]
    if ((U < -1e-4) | (U > 1.0001)).any():
        return dict(lacuna='UV fora de 0 a 1: a textura repete')
    dono = np.frombuffer(fm.nu.rasterizar(b(U, '<f4'), b(i, '<i4'), b(np.zeros(len(u)), '<f4'), 1, lado, 0.)[1], '<i4')
    T = M.uv[f]
    soma = np.abs((T[:, 1, 0] - T[:, 0, 0]) * (T[:, 2, 1] - T[:, 0, 1]) - (T[:, 1, 1] - T[:, 0, 1]) * (T[:, 2, 0] - T[:, 0, 0])).sum() / 2
    cobre = float((dono >= 0).mean())
    return dict(cobertura_pct=100 * cobre, sobreposicao=soma / cobre if cobre else None, resolucao=lado, nota='sobreposição 1 = nenhuma; 2 = cada texel usado duas vezes em média')


def _secao(nome, d, asp, sub=None):
    """Recorte do que já está medido."""
    malha, mat = d.get('malha') or {}, d.get('materiais') or []
    so = lambda x: {k: v for k, v in x.items() if sub in (None, k)}
    if nome == 'geometria':
        return {k: v for k, v in malha.items() if k != 'submalhas'} | dict(submalhas={n: {k: v for k, v in s.items() if k != 'uv'} for n, s in so(malha.get('submalhas', {})).items()})
    if nome == 'uv':
        return {n: s['uv'] | dict(triangulos=s['triangulos'], texels_por_cm=(asp['submalhas'].get(n) or [None] * 3)[2]) for n, s in so(malha.get('submalhas', {})).items()}
    if nome == 'textura':
        t = asp.get('texturas', [])
        return dict(paleta=d.get('paleta'), texturas={t[i]: x for i, x in enumerate(d.get('texturas') or [])},
                    submalhas={n: dict(textura=t[x[0]] if x[0] is not None else None, texels_por_cm=x[2]) for n, x in so(asp['submalhas']).items()})
    if nome == 'material':
        usa = {x[1] for x in so(asp['submalhas']).values() if x[1] is not None}
        h = asp.get('materiais', [])
        return dict(materiais={h[i]: dict(submalhas=[n for n, x in asp['submalhas'].items() if x[1] == i], **(mat[i] or {})) for i in sorted(usa)},
                    sem_material=[n for n, x in so(asp['submalhas']).items() if x[1] is None], bin=asp.get('bin'))
    if nome == 'pesos':
        return (d.get('corpo') or {}).get('pesos')
    return d.get(nome)


def consultar(db, slot, *, clipe=None, osso=None, lado=None, inicio=None, fim=None, fase=None, componente=None, **outras):
    """Resumo do slot e o detalhe pedido.

    componente: seção (geometria, rig, pesos, uv, textura, material, silhueta, arma, semelhantes), parte do corpo (cotovelo, antebraço...) ou submalha.
    osso: nome exato no SKL, ou parte do corpo. lado: esquerdo ou direito; sem ele, os dois. clipe: nome no grafo. inicio e fim: frações do clipe, 0 a 1, ignoradas quando há `fase` de marcha.
    """
    ident = f"{slot['ch']}/{slot['skin']}"
    r = dict(id=ident, versao=VERSAO, estado=None, unidades='cm no repouso, sem skinScale', escala=slot['escala'], lacunas={}, limites=list(LIMITES))
    fonte, motivo = _fonte(db, slot)
    linha = _linha(db, slot['ch'], slot['skin'])
    if fonte is None:
        if linha is None:
            return r | dict(estado='indisponivel', lacunas=dict(tudo=motivo))
        x, r['origem'] = _guardado(db, linha), 'índice, sem conferir as fontes'
        r['lacunas']['detalhe'] = motivo
    elif _vale(linha, fonte):
        x, r['origem'] = _guardado(db, linha), 'índice'
    else:
        x, r['origem'] = _avaliar(db, slot, fonte, False), 'calculado agora, sem gravar'
    d, asp = x['dados'], x['aspecto']
    r.update(estado=x['estado'], contagens=x['resumo'])
    r['lacunas'].update(x['lacunas'])
    if fase is not None:
        if fase != 'clipe':                      # a fração seria da fase, que só o movimento sabe achar: recortar o clipe por ela mediria outro trecho
            r['lacunas']['fase'] = 'fase de marcha é medida no domínio movimento; aqui vale o clipe inteiro'
            inicio = fim = None
    for k, v in outras.items():
        if v is not None:
            r['lacunas'][f'opcao.{k}'] = 'opção desconhecida neste domínio'
    l = LADO.get(normal(str(lado)).strip()) if lado else None
    if lado and l is None:
        r['lacunas']['lado'] = f'{lado!r}: use esquerdo ou direito'
    r['componentes'] = dict(secoes=sorted(set(SECOES.values())), partes=sorted((d.get('rig') or {}).get('marcos', {})), submalhas=list(asp['submalhas']))
    pediu = [p for p in (componente, osso) if p]
    if not pediu and not clipe and not lado:
        rig, corpo_ = d.get('rig') or {}, d.get('corpo') or {}
        r['resumo'] = dict(rig={k: rig.get(k) for k in ('ossos', 'influencias', 'profundidade', 'vinculo_x_repouso', 'proporcoes')}, geometria=(d.get('malha') or {}).get('total'),
                           integridade=(d.get('malha') or {}).get('integridade'), corpo={k: corpo_.get(k) for k in ('vertices', 'triangulos', 'caixa', 'silhueta')},
                           pesos={k: v for k, v in corpo_.get('pesos', {}).items() if k not in ('regioes', 'vertices_com_arma_e')}, paleta=d.get('paleta'), escondidas=asp.get('escondidas'))
        return _curto(r)
    E = M = None
    if fonte is not None:
        try:
            E, M = _modelo(fonte, *_arquivos(slot))
        except ERROS as e:
            r['lacunas']['detalhe'] = f'{type(e).__name__}: {e}'
    submalhas = list(asp['submalhas']) or list((d.get('malha') or {}).get('submalhas', {}))
    alvos = [_resolver(p, E, submalhas) for p in pediu] or ([] if clipe else [(None, 'cotovelo', None, None)])
    visiveis = [n for n in submalhas if n not in (asp.get('escondidas') or [])]
    C = corpo_amplo(E) if E is not None else {}
    lados = ['_' + l] if l else ['_l', '_r']
    r['detalhe'] = s = {}
    tentar = lambda nome, f: _tentar(r['lacunas'], s, nome, f)
    rig = d.get('rig') or {}
    for pedido, (secao, marco, i, sub) in zip(pediu or ['braço'], alvos):
        if not any(z is not None for z in (secao, marco, i, sub)):
            r['lacunas'][f'pedido.{pedido}'] = 'não é seção, parte, submalha nem osso deste modelo'
        elif secao == 'semelhantes':
            tentar('semelhantes', lambda: _semelhantes(db, slot, d))
        elif secao == 'arma':
            if M is not None:
                tentar('arma', lambda: _armas(db, slot, M, C, lados, visiveis))
        elif secao:
            s[secao] = _secao(secao, d, asp)
        elif sub is not None:
            t = _secao('textura', d, asp, sub)
            usada = t['submalhas'][sub]['textura'] if sub in t['submalhas'] else None
            s['submalha'] = dict(nome=sub, escondida_no_comeco=sub in (asp.get('escondidas') or []), geometria=_secao('geometria', d, asp, sub)['submalhas'].get(sub), uv=_secao('uv', d, asp, sub).get(sub),
                                 textura=dict(hash=usada, **(t['texturas'].get(usada) or {})), cor_media=((t['paleta'] or {}).get('submalhas') or {}).get(sub), material=_secao('material', d, asp, sub))
            if M is not None:
                tentar('atlas', lambda: _atlas(M, M.faces([sub])))
        elif M is None:
            continue
        elif i is not None:
            nome = next((k for k, v in C.items() if v == i), '')
            tentar('pesos', lambda: {E.nomes[i]: _pesos_de(M, C, i, visiveis, nome[:-2] if nome[-2:] in ('_l', '_r') else nome, nome[-2:] if nome[-2:] in ('_l', '_r') else '')})
        else:
            pares = [(marco, '')] if marco in C else [(marco, q) for q in lados]
            for k, q in pares:
                if k + q not in C:
                    r['lacunas'][f'marco.{k + q}'] = 'marco não reconhecido neste rig'
            tentar('pesos', lambda: {k + q: _pesos_de(M, C, C[k + q], visiveis, k, q) for k, q in pares if k + q in C})
            if marco in ('ombro', 'cotovelo', 'mao'):
                if proprios := sorted(set(rig.get('marcos_proprios', [])) & {k + q for k in ('ombro', 'cotovelo', 'mao') for q in lados}):
                    r['lacunas']['marcos_proprios'] = 'reconhecidos por nome próprio deste campeão, não comparáveis com braço comum: ' + ', '.join(proprios)
                tentar('proporcoes_do_braco', lambda: {q[1:]: _membro(M, C, rig['proporcoes'], q, visiveis) for q in lados} | dict(corpo_cm=rig['proporcoes'].get('corpo'), pe_a_cabeca_cm=rig['proporcoes'].get('pe_a_cabeca')))
                s['juntas'] = {k: v for k, v in rig.get('juntas', {}).items() if k[-2:] in lados and k[:-2] in ('cotovelo', 'mao')}
                tentar('arma', lambda: _armas(db, slot, M, C, lados, visiveis))
                tentar('semelhantes', lambda: _semelhantes(db, slot, d))
    if clipe and M is not None:
        tentar('clipe', lambda: _clipe(db, slot, fonte, M, C, str(clipe), lados, inicio, fim))
    elif inicio is not None or fim is not None:
        r['lacunas']['janela'] = 'inicio e fim só valem com clipe'
    return _curto(r)


def _tentar(falta, saida, nome, calcular):
    try:
        saida[nome] = calcular()
    except (*ERROS, TypeError) as e:
        falta['detalhe.' + nome] = f'{type(e).__name__}: {str(e)[:160]}'
