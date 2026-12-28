"""Acervo de proporções: cada parte de cada skin da Riot medida em repouso, e onde uma malha nossa cai entre corpos parecidos.

  indexar(ids, limite, ..)            mede o que falta e grava em `idx.prop_analises` e `idx.prop_slots`, no índice do catálogo; o lol.sqlite só é lido. Retoma de onde parou
  cobertura()                         o que a base tem, o que falta e por que falhou
  avaliar(origem, skl, skn, visiveis) só lê: faixa, percentil e estado de cada medida e de cada parte
  ler(origem)                         as medidas cruas de um slot, ou None

Quem mede é `proporcoes.medir`. Uma ANÁLISE depende do conteúdo do SKL e do SKN, das submalhas à vista e do código que mede (`assinatura()`): cromas dividem a análise, e cada slot guarda o vínculo.

A RÉGUA de uma parte nunca é ela mesma: comprimento, área e volume se comparam depois de dividir pela escala do corpo, que sai das OUTRAS regiões contra a base.
COMPARÁVEL é campeão com a mesma morfologia, com mais peso quanto mais parecido nas outras regiões. FAMÍLIA é o campeão com todas as suas skins: pesa como uma, e a da própria origem fica fora.
São números: `alerta` é estar fora de P5 a P95, não defeito. `dentro` também não aprova.
"""
import hashlib
import importlib
import json
import math
import re
import shutil
import time
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import acervo_movimento as am, catalogo, formatos as fm, projeto

TABELAS = dict(
    prop_analises='chave TEXT PRIMARY KEY, versao TEXT, skl TEXT, skn TEXT, visiveis TEXT, estado TEXT, medidas TEXT, lacunas TEXT, motivo TEXT',
    prop_slots='ch TEXT, skin INTEGER, versao TEXT, fonte TEXT, patch TEXT, estado TEXT, analise TEXT, motivo TEXT, PRIMARY KEY(ch, skin)')
FALHAS = (*am.FALHAS, RuntimeError, AttributeError, MemoryError)
POTENCIA = dict(m=1, m2=2, m3=3)                        # unidades que crescem com o corpo. As outras (razao, graus) se comparam como vêm
FAIXA = 5, 50, 95
MINIMO, ALVO = 20, 40                                   # famílias efetivas: com menos de 20 não há P5; a semelhança aperta até sobrarem 40
REGIOES = 3                                             # outras regiões necessárias para haver régua
COMUM = 2.5                                             # desvios: parte nossa mais longe que isto não ajuda a escolher corpos parecidos para as outras, senão uma mão enorme mudaria a faixa da canela
COBERTA = .9                                            # parte das famílias da morfologia que a base precisa ter: antes disso a amostra ainda não representa
PELA_ALTURA = '_por_altura'                             # a mesma medida dividida pela altura, que a cabeça e a perna em exame mudam: fica no banco, e aqui se avalia a crua
BLOCO = 40
LIMITES = ['faixa e percentil situam, não aprovam: alerta é estar longe dos corpos parecidos, não defeito', 'região vem do nome do osso e dos pesos',
           'medido em repouso, com as submalhas que aparecem no começo; troca de forma por nível não entra']


# ------------------------------------------------------------------ banco e versão
def _medidor():
    m = importlib.import_module('.proporcoes', __package__)
    if faltam := [x for x in ('VERSAO', 'CAMPOS', 'medir') if not hasattr(m, x)]:
        raise ValueError(f'forja/proporcoes.py está sem {", ".join(faltam)}')
    return m


@lru_cache(4)
def _assina(versao, arquivo, _hora):
    from .acervo_deformacao import _assinatura
    return f'{versao}.{_assinatura((Path(arquivo), "medir"))}'


def assinatura():
    """A versão declarada e o código que `medir` alcança: mudou a conta, a base antiga deixa de valer."""
    m = _medidor()
    return _assina(str(m.VERSAO), m.__file__, Path(m.__file__).stat().st_mtime_ns)


def _abrir(escrever=False):
    """A base só para leitura, com `idx`, o índice do catálogo, anexado. Consulta não grava em nenhum dos dois."""
    db = catalogo._abrir()
    db.execute('PRAGMA busy_timeout=60000')
    catalogo._indice(db)
    if not escrever:
        db.execute('PRAGMA query_only=1')
        return db
    with db:
        for t, x in TABELAS.items():
            db.execute(f'CREATE TABLE IF NOT EXISTS idx.{t}({x})')
    return db


def _tem(db):
    return db.execute("SELECT count(*) FROM idx.sqlite_master WHERE name IN ('prop_analises','prop_slots')").fetchone()[0] == 2


def _patch(db):
    return db.execute("SELECT valor FROM meta WHERE chave='patch'").fetchone()[0]


# ------------------------------------------------------------------ índice
def _fila(db, ids):
    """Os slots, um por campeão jogável primeiro: qualquer começo do lote já cobre o elenco. Depois, um WAD por vez."""
    L = [dict(r) for r in db.execute('SELECT s.ch,s.skin,s.skl,s.skn,s.chroma,s.tem_malha,k.wad,k.papel FROM skins s JOIN campeoes k ON k.ch=s.ch ORDER BY k.wad,s.ch,s.skin')]
    if ids:
        por = {f"{s['ch']}/{s['skin']}": s for s in L}
        if faltam := [x for x in ids if x not in por]:
            raise ValueError(f'slot que a base não tem: {", ".join(faltam[:5])}')
        return [por[x] for x in ids]
    vistos = set()
    for s in L:
        s['volta'] = 0 if s['papel'] == 'campeao' and s['tem_malha'] and s['ch'] not in vistos else 1
        if not s['volta']:
            vistos.add(s['ch'])
    return sorted(L, key=lambda s: s['volta'])


def _visiveis(skn, some):
    return [x[0] for x in fm.ler_skn(skn)['subs'] if fm.H(x[0]) not in some]


def _limpo(r):
    """O que `medir` devolve, só com número finito. O que não é número vira lacuna, nunca zero."""
    medidas, lacunas = {}, {k: str(v)[:160] for k, v in r.get('lacunas', {}).items()}
    for k, v in r['medidas'].items():
        if isinstance(v, (int, float, np.number)) and math.isfinite(v):
            medidas[k] = float(f'{float(v):.6g}')
        else:
            lacunas.setdefault(k, 'sem valor finito')
    return medidas, lacunas


def _medir_slot(s, versao, prontas, lidos):
    """-> (linha do slot, análise nova ou None)"""
    linha = dict(ch=s['ch'], skin=s['skin'], versao=versao, fonte=s['fonte'], patch=s['patch'], estado='ok', analise=None, motivo=None)
    if not s['tem_malha'] or not s['skl'] or not s['skn']:
        return linha | dict(estado='sem_malha', motivo='o slot não tem SKL e SKN'), None
    w, motivo = am._abrir(s['wad'])
    if w is None:
        return linha | dict(estado='indisponivel', motivo=motivo), None
    try:
        for k in (s['skl'], s['skn']):
            if (s['wad'], k) not in lidos:
                if len(lidos) >= 6:
                    lidos.pop(next(iter(lidos)))
                d = w.ler(int(k, 16))
                lidos[s['wad'], k] = d, am._conteudo(d)
        (skl, a), (skn, b) = lidos[s['wad'], s['skl']], lidos[s['wad'], s['skn']]
        some, _ = am._escondidas(w, s)
        ver = _visiveis(skn, some)
    except FALHAS as e:
        return linha | dict(estado='falha', motivo=f'leitura: {type(e).__name__}: {str(e)[:160]}'), None
    chave = hashlib.blake2b(json.dumps([versao, a, b, ver]).encode(), digest_size=10).hexdigest()
    linha['analise'] = chave
    if chave in prontas:
        return linha | prontas[chave], None
    x = dict(chave=chave, versao=versao, skl=a, skn=b, visiveis=json.dumps(ver), estado='ok', medidas=None, lacunas=None, motivo=None)
    try:
        if not ver:
            raise ValueError('nenhuma submalha aparece no começo')
        medidas, lacunas = _limpo(_medidor().medir(skl, skn, ver))
        x.update(medidas=json.dumps(medidas), lacunas=json.dumps(lacunas, ensure_ascii=False))
        if not medidas:
            x.update(estado='falha', motivo='nenhuma medida: ' + next(iter(lacunas.values()), 'sem motivo'))
    except FALHAS as e:
        x.update(estado='falha', motivo=f'medição: {type(e).__name__}: {str(e)[:160]}')
    prontas[chave] = dict(estado=x['estado'], motivo=x['motivo'])
    return linha | prontas[chave], x


def _gravar(db, linhas, novas):
    db.execute('BEGIN IMMEDIATE')
    try:
        for t, L in (('prop_analises', novas), ('prop_slots', linhas)):
            for x in L:
                db.execute(f"INSERT OR REPLACE INTO idx.{t}({','.join(x)}) VALUES({','.join('?' * len(x))})", tuple(x.values()))
        db.execute('COMMIT')
    except BaseException:
        db.execute('ROLLBACK')
        raise


def indexar(ids=(), limite=None, repetir_falhas=False, piso_gb=1.5, aviso=None):
    """Mede e grava em blocos curtos: interrompido, perde no máximo um. Slot já feito com o mesmo WAD, patch e código é pulado. `limite` conta slots trabalhados, não pulados."""
    versao, r, t = assinatura(), Counter(), time.perf_counter()
    parou, falhas = None, Counter()
    if projeto.partida_em_curso()[0]:
        raise ValueError('há uma partida em curso: indexe depois dela')
    db = _abrir(True)
    try:
        patch = _patch(db)
        projeto.exigir_cliente(patch)
        fila, fontes, pasta = _fila(db, ids), {}, catalogo.arquivo_idx(db).parent
        feitos = {(x['ch'], x['skin']): x for x in db.execute('SELECT ch,skin,versao,fonte,patch,estado FROM idx.prop_slots')}
        prontas = {x['chave']: dict(estado=x['estado'], motivo=x['motivo']) for x in db.execute('SELECT chave,estado,motivo FROM idx.prop_analises WHERE versao=?', (versao,)) if not (repetir_falhas and x['estado'] == 'falha')}
        faz = []
        for s in fila:
            if s['wad'] not in fontes:
                fontes[s['wad']] = am._abrir(s['wad'])[1]
            s.update(fonte=fontes[s['wad']], patch=patch)
            x = feitos.get((s['ch'], s['skin']))
            if x and (x['versao'], x['fonte'], x['patch']) == (versao, s['fonte'], patch) and not (repetir_falhas and x['estado'] in ('falha', 'indisponivel')):
                r['pulados'] += 1
            else:
                faz.append(s)
        faltavam = len(faz)
        linhas, novas, lidos = [], [], {}
        for i, s in enumerate(faz[:limite]):
            if i % BLOCO == 0 and shutil.disk_usage(pasta).free < piso_gb * 1e9:
                parou = f'disco abaixo de {piso_gb} GB livres'
                break
            linha, nova = _medir_slot(s, versao, prontas, lidos)
            linhas.append(linha)
            novas += [nova] if nova else []
            r[linha['estado']] += 1
            r['analises_novas'] += nova is not None
            if linha['motivo'] and linha['estado'] != 'sem_malha':
                falhas[linha['motivo']] += 1
            if len(linhas) == BLOCO and not r['gravados'] and not r['ok'] and r['falha']:
                parou, linhas, novas = f'nenhum dos primeiros {BLOCO} slots deu certo: o defeito é da ferramenta, nada foi gravado', [], []
                break
            if len(linhas) == BLOCO:
                _gravar(db, linhas, novas)
                r['gravados'] += len(linhas)
                linhas, novas = [], []
                if aviso:
                    aviso(f"{r['gravados']} de {min(faltavam, limite or faltavam)} slots, {r['analises_novas']} análises novas, {r['falha']} falhas, {time.perf_counter() - t:.0f} s")
        if linhas:
            _gravar(db, linhas, novas)
            r['gravados'] += len(linhas)
    finally:
        db.close()
    return dict(versao=versao, patch=patch, pedidos=len(fila), **{k: r[k] for k in ('pulados', 'gravados', 'ok', 'sem_malha', 'falha', 'indisponivel', 'analises_novas')}, faltam=faltavam - r['gravados'],
                motivos=dict(falhas.most_common(8)), parou=parou, segundos=round(time.perf_counter() - t, 1))


def cobertura():
    """Vale só o que foi medido com o código e o patch de agora. O resto é obsoleto, e não some."""
    versao, db = assinatura(), _abrir()
    try:
        total, patch = db.execute('SELECT count(*) FROM skins').fetchone()[0], _patch(db)
        L = db.execute('SELECT ch,skin,versao,patch,estado,analise,motivo FROM idx.prop_slots').fetchall() if _tem(db) else []
        bons = [x for x in L if x['versao'] == versao and x['patch'] == patch]
        jogaveis = {x[0] for x in db.execute("SELECT ch FROM campeoes WHERE papel='campeao'")}
    finally:
        db.close()
    return dict(versao=versao, patch=patch, slots=total, indexados=len(bons), obsoletos=len(L) - len(bons), faltam=total - len(bons), estados=dict(Counter(x['estado'] for x in bons)),
                analises=len({x['analise'] for x in bons if x['estado'] == 'ok'}), campeoes=len({x['ch'] for x in bons if x['estado'] == 'ok'} & jogaveis), campeoes_do_jogo=len(jogaveis),
                motivos=dict(Counter(x['motivo'] for x in bons if x['estado'] in ('falha', 'indisponivel')).most_common(12)))


# ------------------------------------------------------------------ a base em memória
def _quantil(v, w, q):
    """Quantil com pesos, pelo meio de cada degrau. `q` de 0 a 100."""
    o = np.argsort(v, kind='stable')
    v, w = v[o], w[o]
    return np.interp(np.asarray(q) / 100 * w.sum(), np.cumsum(w) - w / 2, v)


def _efetivo(w, f, n):
    """Famílias efetivas: (soma)²/soma dos quadrados, com o peso de cada família já somado."""
    p = np.bincount(f, w, n)
    return float(p.sum() ** 2 / (p ** 2).sum()) if p.any() else 0.


def _por_familia(f, n):
    """Cada família soma 1, tenha quantas skins tiver."""
    return 1 / np.bincount(f, minlength=n)[f]


class _Base:
    """As análises comparáveis a uma origem, na ordem dos campos do medidor."""

    def __init__(self, origem, versao, campos):
        ch, _, skin = str(origem).partition('/')
        if not re.fullmatch(r'[a-z0-9_]+', ch) or not skin.isdecimal():
            raise ValueError('origem é campeão/skin, como zed/13')
        db = _abrir()
        try:
            slot = db.execute('SELECT s.ch,k.wad,k.morfologia FROM skins s JOIN campeoes k ON k.ch=s.ch WHERE s.ch=? AND s.skin=?', (ch, int(skin))).fetchone()
            if slot is None:
                raise ValueError(f'a base não tem o slot {origem}')
            self.patch, self.morfologia, tem = _patch(db), slot['morfologia'], _tem(db)
            self.todas = db.execute("SELECT count(DISTINCT wad) FROM campeoes WHERE papel='campeao' AND morfologia IS ? AND wad<>?", (self.morfologia, slot['wad'])).fetchone()[0]
            L = db.execute('''SELECT DISTINCT k.wad,p.analise,a.medidas FROM idx.prop_slots p JOIN campeoes k ON k.ch=p.ch JOIN idx.prop_analises a ON a.chave=p.analise
                WHERE p.versao=? AND p.patch=? AND p.estado='ok' AND k.papel='campeao' AND k.morfologia IS ? AND k.wad<>? ORDER BY k.wad,p.analise''', (versao, self.patch, self.morfologia, slot['wad'])).fetchall() if tem else []
            x = db.execute("SELECT p.versao,p.patch,p.estado,p.motivo,a.medidas,a.lacunas FROM idx.prop_slots p LEFT JOIN idx.prop_analises a ON a.chave=p.analise WHERE p.ch=? AND p.skin=?", (ch, int(skin))).fetchone() if tem else None
            T = db.execute('''SELECT k.wad,min(p.skin),a.medidas FROM idx.prop_slots p JOIN campeoes k ON k.ch=p.ch JOIN idx.prop_analises a ON a.chave=p.analise
                WHERE p.versao=? AND p.patch=? AND p.estado='ok' AND k.papel='campeao' AND k.wad<>? GROUP BY k.wad,p.analise ORDER BY k.wad,min(p.skin)''', (versao, self.patch, slot['wad'])).fetchall() if tem else []
            self.slots = db.execute("SELECT count(*) FROM idx.prop_slots WHERE versao=? AND patch=? AND estado='ok'", (versao, self.patch)).fetchone()[0] if tem else 0
            self.outras = tem and not L and db.execute('SELECT 1 FROM idx.prop_slots LIMIT 1').fetchone() is not None
        finally:
            db.close()
        self.original, self.lacunas, self.sem_original = {}, {}, None
        if x is None or (x['versao'], x['patch']) != (versao, self.patch):
            self.sem_original = f'{origem} não está na base com a versão atual do medidor'
        elif x['estado'] != 'ok':
            self.sem_original = f'{origem} não foi medido: {x["motivo"]}'
        else:
            self.original, self.lacunas = json.loads(x['medidas']), json.loads(x['lacunas'])
        nomes = sorted({l['wad'] for l in L})
        self.f, self.n = np.array([nomes.index(l['wad']) for l in L], int), len(nomes)
        self.nomes = nomes
        self.X = _matriz([json.loads(l['medidas']) for l in L], campos)
        # quanto a Riot muda cada medida de uma skin para outra do mesmo campeão: cada análise contra a primeira dele
        T0, primeira = _matriz([json.loads(l['medidas']) for l in T], campos), np.array([i for i, l in enumerate(T) for _ in (0,) if not i or T[i - 1]['wad'] != l['wad']], int)
        dono = np.searchsorted(primeira, np.arange(len(T)), 'right') - 1
        outra = ~np.isin(np.arange(len(T)), primeira)
        self.trocas, self.quem = _mudanca(T0[primeira[dono[outra]]], T0[outra], campos), dono[outra]

    def impedimento(self):
        if not len(self.X):
            return 'a base de proporções é de outra versão do medidor ou de outro patch: indexe de novo' if self.outras else 'a base de proporções ainda não foi indexada' if self.todas else 'nenhum outro campeão com esta morfologia'
        if self.n < COBERTA * self.todas:
            return f'base parcial: {self.n} de {self.todas} campeões com esta morfologia'
        return None


def _matriz(L, campos):
    """(análises, campos): comprimento, área e volume entram em logaritmo por metro, para que a escala do corpo seja uma soma só. Sem medida é NaN."""
    X = np.full((len(L), len(campos)), np.nan)
    for j, (k, c) in enumerate(campos.items()):
        p = POTENCIA.get(c['unidade'])
        for i, m in enumerate(L):
            v = m.get(k)
            if v is not None and (p is None or v > 0):
                X[i, j] = v if p is None else math.log(v) / p
    return X


def _mudanca(A, B, campos):
    """De A para B, linha a linha, em logaritmo por metro e sem a escala do corpo: a mediana dos comprimentos de osso, ou de tudo o que tem tamanho quando não há osso medido."""
    D = B - A
    r = [j for j, k in enumerate(campos) if k.startswith('osso_')] or [j for j, c in enumerate(campos.values()) if c['unidade'] in POTENCIA]
    D[:, [c['unidade'] not in POTENCIA for c in campos.values()]] = np.nan
    return D - _mediana(D[:, r], 1)[:, None]


def _mediana(X, eixo):
    """Sem aviso quando não há nada: o resultado é NaN."""
    bom = np.isfinite(X).any(eixo)
    r = np.full(bom.shape, np.nan)
    if bom.any():
        r[bom] = np.nanmedian(X[:, bom] if eixo == 0 else X[bom], eixo)
    return r


def _escala(X, centro, regioes, fora, cresce):
    """Quanto cada corpo é maior que a base, em logaritmo, pelas regiões menos `fora`. Cada região vota uma vez, tenha quantas medidas tiver.
    É a média dos votos, com o que se afasta da mediana mais que o desvio comum contado só até ele: parte fora do comum quase não mexe na régua das outras."""
    votos = [_mediana(X[:, j] - centro[j], 1) for r in sorted(set(regioes)) if r != fora and (j := np.flatnonzero((regioes == r) & cresce)).size]
    if not votos:
        return np.full(len(X), np.nan)
    V = np.stack(votos, 1)
    meio = _mediana(V, 1)[:, None]
    longe = 1.4826 * float(np.nanmedian(np.abs(V - meio))) if np.isfinite(V).any() else 0.
    V = np.clip(V, meio - longe, meio + longe)
    r = np.nansum(V, 1) / np.maximum(np.isfinite(V).sum(1), 1)
    r[np.isfinite(V).sum(1) < REGIOES] = np.nan
    return r


def _pesos(Z, regioes, fora, f, n):
    """Peso de cada análise pela semelhança com a última linha de Z nas regiões que não estão em exame. A janela é a menor que ainda deixa `ALVO` famílias efetivas."""
    w0 = _por_familia(f, n)
    D = []
    for r in sorted(set(regioes) - {fora}):
        j = np.flatnonzero((regioes == r) & (np.abs(Z[-1]) <= COMUM))
        if j.size:
            D.append(_media2(Z[:-1, j] - Z[-1, j]))
    if len(D) < REGIOES:
        return None, 0
    D = np.stack(D, 1)
    d = np.sqrt(np.nanmean(np.where(np.isfinite(D).sum(1, keepdims=True) >= max(REGIOES, .6 * D.shape[1]), D, np.inf), 1))
    perto = np.isfinite(d)
    if not perto.any():
        return None, 0
    w0 = np.where(perto, w0, 0)
    peso = lambda h: w0 * np.exp(-.5 * (np.where(perto, d, 0) / h) ** 2)
    a, b = max(float(d[perto].min()), 1e-3) / 8, float(d[perto].max()) * 20 + 1e-3
    if _efetivo(peso(b), f, n) <= ALVO:
        return w0, len(D)
    for _ in range(40):
        h = math.sqrt(a * b)
        a, b = (h, b) if _efetivo(peso(h), f, n) < ALVO else (a, h)
    return peso(b), len(D)


def _media2(X):
    """Média dos quadrados do que há em cada linha. NaN sem nada."""
    bom = np.isfinite(X)
    n = bom.sum(1)
    return np.where(n > 0, np.where(bom, X, 0.).__pow__(2).sum(1) / np.maximum(n, 1), np.nan)


# ------------------------------------------------------------------ avaliação
def _parte(c):
    return c['regiao'] + (f"/{c['lado']}" if c.get('lado') else '')


def comparar(origem, medidas, lacunas=None):
    """O mesmo que `avaliar`, para quem já tem o retorno de `proporcoes.medir`."""
    m = _medidor()
    campos, versao, lacunas = {k: c for k, c in m.CAMPOS.items() if k.removesuffix(PELA_ALTURA) not in m.CAMPOS or not k.endswith(PELA_ALTURA)}, assinatura(), lacunas or {}
    B = _Base(origem, versao, campos)
    ids, regioes = list(campos), np.array([c['regiao'] for c in campos.values()])
    cresce = np.array([c['unidade'] in POTENCIA for c in campos.values()])
    impede = B.impedimento()
    M, partes, contas = {}, {}, {}
    if not impede:
        X = np.vstack([B.X, _matriz([B.original, medidas], campos)])
        n = len(B.X)
        centro = _centro(B.X, B.f, B.n)
        for r in sorted(set(regioes)):
            e = _escala(X, centro, regioes, r, cresce)
            Y = np.where(cresce, X - e[:, None], X)
            q = _faixas(Y[:n], B.f, B.n)
            Z = (Y - q[1]) / np.where((larga := (q[2] - q[0]) / 3.29) > 1e-9, larga, np.nan)
            contas[r] = (Y, e, *_pesos(np.vstack([Z[:n], Z[n + 1]]), regioes, r, B.f, B.n))
    propria = _mudanca(*(_matriz([y], campos) for y in (B.original, medidas)), campos)
    for j, k in enumerate(ids):
        c = campos[k]
        v, o = medidas.get(k), B.original.get(k)
        x = dict(regiao=c['regiao'], lado=c.get('lado'), unidade=c['unidade'], descricao=c['descricao'], valor=v, original=o, mudou_pct=100 * (v / o - 1) if v is not None and o and c['unidade'] in (*POTENCIA, 'razao') else None,
                 estado='inconclusivo', motivo=None, faixa=None, percentil=None, percentil_original=None, n_familias=0, n_efetivo=0., vizinhos=[], ja_na_origem=False)
        if v is None and o is None and not B.sem_original:
            x.update(estado='ausente', motivo=lacunas.get(k) or B.lacunas.get(k) or 'nem a origem tem esta medida')
        elif v is None:
            x['motivo'] = ('a origem tem esta medida e a sua malha não: ' if o is not None else '') + str(lacunas.get(k) or 'o medidor não a devolveu')
        elif impede:
            x['motivo'] = impede
        else:
            x.update(_situar(k, j, c, contas[c['regiao']], B, n))
        M[k] = x | dict(troca=_troca(B, j, c, propria[0, j]))
        partes.setdefault(_parte(c), []).append(k)
    P = {}
    for nome, L in partes.items():
        por = {s: [k for k in L if M[k]['estado'] == s] for s in ('dentro', 'alerta', 'inconclusivo', 'ausente')}
        P[nome] = dict(estado=next(s for s in ('inconclusivo', 'alerta', 'dentro', 'ausente') if por[s]), medidas=len(L), dentro=len(por['dentro']), alertas=por['alerta'], inconclusivas=por['inconclusivo'], ausentes=por['ausente'])
    avisos = [B.sem_original] if B.sem_original else []
    if sobra := sorted(set(medidas) - set(m.CAMPOS)):
        avisos.append(f'medidas fora de CAMPOS, não avaliadas: {", ".join(sobra[:6])}')
    novos = sorted((k for k, x in M.items() if x['estado'] == 'alerta' and not x['ja_na_origem']), key=lambda k: -abs(M[k]['desvios'] or 0))      # os que a edição trouxe, do mais longe ao mais perto
    return dict(estado=next(s for s in ('inconclusivo', 'alerta', 'dentro', 'ausente') if any(p['estado'] == s for p in P.values())), origem=origem,
                base=dict(patch=B.patch, versao=versao, morfologia=B.morfologia, slots=B.slots, familias=B.n, familias_do_jogo=B.todas, analises=len(B.X), impedimento=impede), partes=P, medidas=M, destaques=novos, avisos=avisos, limites=LIMITES)


def _troca(B, j, c, y):
    """A mudança desta medida contra o original e a que a Riot faz entre skins do mesmo campeão (P5 a P95, cada campeão com o mesmo peso), em %. None sem uma das duas.

    A faixa de todos os campeões vai da fada ao gigante: nela cabia um pé 48 % mais largo que o do original, e a conferência dizia "em ordem"."""
    b = np.isfinite(B.trocas[:, j])
    if not np.isfinite(y) or len(set(B.quem[b])) < MINIMO:
        return None
    v, w = B.trocas[b, j], _por_familia(B.quem[b], int(B.quem.max()) + 1)
    q, pc = _quantil(v, w, FAIXA), lambda x: round(100 * math.expm1(POTENCIA[c['unidade']] * float(x)), 1)
    return dict(mudou=pc(y), faixa=[pc(q[0]), pc(q[2])], percentil=round(100 * float(w[v < y].sum() / w.sum()), 1), fora=bool(y < q[0] - 1e-6 or y > q[2] + 1e-6), campeoes=len(set(B.quem[b])))


def _centro(X, f, n):
    return _faixas(X, f, n)[1]


def _faixas(Y, f, n):
    """(3, campos): P5, P50 e P95, cada família com o mesmo peso."""
    r = np.full((3, Y.shape[1]), np.nan)
    for j in range(Y.shape[1]):
        if (b := np.isfinite(Y[:, j])).any():
            r[:, j] = _quantil(Y[b, j], _por_familia(f[b], n), FAIXA)
    return r


def _situar(k, j, c, conta, B, n):
    Y, e, w, _ = conta
    if not np.isfinite(Y[n + 1, j]):
        return dict(motivo=f'sem régua: menos de {REGIOES} outras regiões medidas' if c['unidade'] in POTENCIA else 'valor que não se compara')
    if w is None:
        return dict(motivo=f'menos de {REGIOES} outras regiões para achar corpos parecidos')
    b = np.isfinite(Y[:n, j]) & (w > 0)
    f = B.f[b]
    # A skin que não tem a medida não pode tirar peso das irmãs que têm.
    junto = np.bincount(B.f[w > 0], w[w > 0], B.n)
    p = w[b] * (junto / np.maximum(np.bincount(f, w[b], B.n), 1e-300))[f]
    N, familias = _efetivo(p, f, B.n), len(set(f))
    r = dict(n_familias=familias, n_efetivo=round(N, 1))
    if N < MINIMO:
        return r | dict(motivo=f'só {N:.0f} famílias efetivas com esta medida; o mínimo é {MINIMO}')
    v = Y[:n, j][b]
    q = _quantil(v, p, FAIXA)
    folga = 1e-6 * max(1., float(np.abs(q).max()))
    percentil = lambda y: round(100 * float(p[v < y - folga].sum() + .5 * p[np.abs(v - y) <= folga].sum()) / float(p.sum()), 1) if np.isfinite(y) else None
    fora = lambda y: bool(np.isfinite(y) and (y < q[0] - folga or y > q[2] + folga))
    pot = POTENCIA.get(c['unidade'])
    volta = (lambda y: float(math.exp(pot * (y + e[n + 1])))) if pot else float
    y, o = Y[n + 1, j], Y[n, j]
    soma = np.bincount(f, p, B.n)
    larga = (q[2] - q[0]) / 3.29
    return r | dict(estado='alerta' if fora(y) else 'dentro', faixa=[volta(x) for x in q], percentil=percentil(y), percentil_original=percentil(o), ja_na_origem=fora(o), desvios=round(float((y - q[1]) / larga), 2) if larga > 1e-9 else None,
                    lado_da_faixa='abaixo' if y < q[0] - folga else 'acima' if y > q[2] + folga else None, vizinhos=[B.nomes[i] for i in np.argsort(-soma, kind='stable')[:5] if soma[i] > 0])


def avaliar(origem, skl, skn, visiveis=None):
    """`skl` e `skn` são os bytes do resultado exportado, e `visiveis` as submalhas que aparecem no começo (None: todas)."""
    medidas, lacunas = _limpo(_medidor().medir(skl, skn, visiveis))
    return comparar(origem, medidas, lacunas)


def ler(origem):
    """As medidas cruas de um slot da base, ou None se ele não está nela com a versão e o patch de agora."""
    ch, _, skin = str(origem).partition('/')
    if not skin.isdecimal():
        raise ValueError('origem é campeão/skin, como zed/13')
    versao, db = assinatura(), _abrir()
    try:
        x = db.execute('SELECT p.*,a.medidas,a.lacunas,a.visiveis FROM idx.prop_slots p JOIN idx.prop_analises a ON a.chave=p.analise WHERE p.ch=? AND p.skin=? AND p.versao=? AND p.patch=?', (ch, int(skin), versao, _patch(db))).fetchone() if _tem(db) else None
    finally:
        db.close()
    if x is None or x['estado'] != 'ok':
        return None
    return dict(origem=origem, medidas=json.loads(x['medidas']), lacunas=json.loads(x['lacunas']), visiveis=json.loads(x['visiveis']), analise=x['analise'], versao=versao, patch=x['patch'])
