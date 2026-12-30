"""Extração integral (`./f base extrair`): cada animação do jogo, uma vez por conteúdo, no esqueleto de quem a usa.

Retoma sozinha: cada esqueleto grava o que fez numa transação; rodar de novo só faz o que falta ou o que ficou de uma versão antiga.
  medidas        uma linha por conteúdo de .anm (vários caminhos podem ter o mesmo conteúdo: `anms.conteudo` liga)
  cadeias        uma linha por parte solta (cauda, asa, cabelo, pano, tentáculo) em cada animação
  leis           mola e amortecimento que melhor explicam cada parte solta, por esqueleto
  ossos_feitos   onde está a matriz por osso: `.cache/base/ossos/ESQUELETO.npz` (clipe x osso x medida)
  extracoes      o que foi feito, com que versão, e por que falhou o que falhou
"""
import collections
import json
import time
import numpy as np
from .. import estudo as es, formatos as fm
from ..anatomia import corpo
from ..esqueleto import Esqueleto
from ..medidas import entre
from . import LOCAL, banco, medir
from .catalogo import GALOPES

VERSAO = 3                                                                        # sobe quando a conta muda: refaz tudo
OSSO = ('vel', 'vel95', 'acel95', 'tranco', 'snap', 'giro', 'giro95', 'giro_acel95', 'rom', 'estica_min', 'estica_max', 'escala_min', 'escala_max', 'sobe')
PASTA = LOCAL / 'ossos'


def tarefas(so=None):
    """[(wad, ch, skin, skl, skn, [(conteudo, anm, categoria, modo da trilha, quadros por segundo no jogo, ritmos diferentes em que aparece)])] do que falta."""
    feito = {r['conteudo'] for r in banco.consultar('SELECT conteudo FROM extracoes WHERE versao=? AND ok=1', VERSAO)} if banco.consultar("SELECT 1 x FROM sqlite_master WHERE name='extracoes'") else set()
    q = '''SELECT a.conteudo, a.anm, s.ch, s.skin, s.skl, s.skn, k.wad, c.categoria, c.clipe, c.tique, COALESCE(t.modo,0) modo, a.pasta, a.ch dono, k.papel FROM anms a JOIN clipes c ON c.anm=a.anm
           JOIN skins s ON s.grafo=c.grafo JOIN campeoes k ON k.ch=s.ch LEFT JOIN trilhas t ON t.grafo=c.grafo AND t.trilha=c.trilha WHERE s.chroma=0 OR s.skin=0'''
    melhor, cats, tiques = {}, collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    for r in banco.consultar(q):
        k = r['conteudo']
        cats[k][r['categoria']] += 1
        tiques[k][round(1 / r['tique'], 2) if r['tique'] else 30.] += 1
        nota = (r['papel'] == 'modo_jade', r['dono'] != r['ch'], (r['pasta'] or 'base').lstrip('skin0') != str(r['skin'] or '') and not (r['pasta'] == 'base' and r['skin'] == 0), r['modo'] > 0, r['skin'], r['anm'])
        if k not in melhor or nota < melhor[k][0]:
            melhor[k] = nota, r
    G = collections.defaultdict(list)
    for k, (_, r) in melhor.items():
        if k in feito or so and r['wad'] not in so:
            continue
        cat = next((c for c, _ in cats[k].most_common() if c != 'outro'), 'outro')
        G[r['wad'], r['ch'], r['skin'], r['skl'], r['skn']].append((k, r['anm'], cat, r['modo'], round(1 / r['tique'], 3) if r['tique'] else 30., len(tiques[k])))
    return sorted(((*k, v) for k, v in G.items()), key=lambda x: -len(x[-1]))


def _malha(w, ch, skin, E, skn):
    """-> (massa ou None, escala do personagem no jogo)"""
    esconde, escala = (), 1.
    try:
        for e in fm.Bin(w.ler(f'data/characters/{ch}/skins/skin{skin}.bin')).entradas:
            m = fm.campo(e, 'skinMeshProperties')
            if m is not None:
                esconde = (fm.valor(m, 'initialSubmeshToHide') or '').replace(',', ' ').split()
                escala = fm.valor(m, 'skinScale', 1.) or 1.
    except (KeyError, ValueError):
        pass
    massa = None
    if skn:
        try:
            massa = medir.Massa(E, fm.ler_skn(w.ler(int(skn, 16))), esconde)
        except (KeyError, ValueError, IndexError):
            pass
    return massa, float(escala)


_REGUA = {}


def regua(ch):
    """A régua do campeão (`medir.regua`), lida uma vez da skin padrão. None se não dá para saber."""
    if ch not in _REGUA:
        r = banco.consultar('SELECT s.skl, s.skn, k.wad, k.locomocao FROM skins s JOIN campeoes k ON k.ch=s.ch WHERE s.ch=? AND s.skin=0', ch)
        try:
            w = fm.Wad(str(es.campeoes()[r[0]['wad']]))
            E = Esqueleto(w.ler(int(r[0]['skl'], 16)))
            _REGUA[ch] = medir.regua(E, corpo(E), _malha(w, ch, 0, E, r[0]['skn'])[0], r[0]['locomocao'] == 'dois pés')
        except (KeyError, ValueError, IndexError, TypeError, AssertionError):
            _REGUA[ch] = None
    return _REGUA[ch]


def abrir_modelo(w, ch, skin, skl, skn):
    """Esqueleto, partes, massa, cadeias e cápsulas de um modelo do jogo."""
    E = Esqueleto(w.ler(int(skl, 16)))
    C = corpo(E)
    massa, escala = _malha(w, ch, skin, E, skn)
    return dict(E=E, C=C, alt=medir.altura(E, C, massa, regua(ch)), massa=massa, cad=es.correntes(E), caps=medir.raios(E, C, massa) if massa else None, escala=escala)


def ler(w, anm, E, aditivo=None):
    """-> (W, R, fps do arquivo, bytes, erro de quem lia por reta em graus, ossos rastreados, é aditivo?). aditivo=None: decide pelo conteúdo (translação zero em ossos que em repouso a têm)."""
    d = w.ler(int(anm, 16)) if isinstance(anm, str) else anm
    T, R, S, fps, tem = fm.ler_anm(d, E.sk)
    i = np.flatnonzero(tem) if np.asarray(tem).dtype == bool else np.asarray(tem, int)
    i = i[np.array([np.linalg.norm(E.sk.ossos[j].local[:3]) > 1 for j in i], bool)] if len(i) else i
    if aditivo is None:
        aditivo = len(i) >= 5 and float((np.linalg.norm(T[0, i], axis=-1) < 1e-3).mean()) > .8
    if aditivo:
        return es._sobre_o_repouso(E, R), R, fps, d, None, tem, True
    erro = None
    if fm.chaves_anm(d) is not None and len(E.infl):
        erro = float(entre(fm.ler_anm(d, E.sk, True)[1], R)[:, E.infl].max())
    return E.fk(T, R, S), R, fps, d, erro, tem, False


def chaves(d, E):
    k = fm.chaves_anm(d)
    if k is None:
        return dict(denso=1)
    r = dict(denso=0, curva_pesada=int(bool(k['marcas'] & 4)), erro_giro=float(k['erros'][0]) if len(k['erros']) else None)
    t, osso, tipo = np.asarray(k['t'], float), np.asarray(k['osso']), np.asarray(k['tipo'])
    if not len(t):                                                                # existe na Riot: clipe comprimido sem chave nenhuma (Evelynn 66)
        return dict(r, chaves=0)
    s = max(float(k['s']), 1e-3)
    o = np.lexsort((t, osso, tipo))
    q, u = np.stack([tipo[o], osso[o]], 1).astype(int), t[o]
    novo = np.r_[True, (np.diff(q, axis=0) != 0).any(1)]
    fica = novo | np.r_[True, np.diff(u) > 1e-5]                                  # o arquivo repete a primeira e a última chave
    q, u = q[fica], u[fica]
    ini = np.flatnonzero(np.r_[True, (np.diff(q, axis=0) != 0).any(1)])
    m = np.diff(np.r_[ini, len(u)])
    por = m[q[ini, 0] == 0]
    d1 = np.r_[np.diff(u), 0]
    d1[ini + m - 1] = 0
    k1, soma, quad = m - 1, np.add.reduceat(d1, ini), np.add.reduceat(d1 ** 2, ini)
    c = m >= 5
    cv = np.sqrt(np.maximum(quad[c] / k1[c] - (soma[c] / k1[c]) ** 2, 0)) / (soma[c] / k1[c])
    r.update(chaves=len(t), chaves_por_s=float(np.mean(por) / s) if len(por) else None, chaves_max_s=float(np.max(por) / s) if len(por) else None, chaves_desigual=float(np.mean(cv)) if len(cv) else None)
    return r


def _grupo(wad, ch, skin, skl, skn, itens):
    t0 = time.time()
    w = fm.Wad(str(es.campeoes()[wad]))
    M, C, X, O, nomes = [], [], [], [], []
    try:
        m = abrir_modelo(w, ch, skin, skl, skn)
        E = m['E']
    except (KeyError, ValueError, AssertionError) as e:
        c = banco.abrir()
        with c:
            banco.gravar(c, 'extracoes', [dict(conteudo=k, versao=VERSAO, ok=0, erro=f'modelo: {type(e).__name__} {str(e)[:80]}') for k, *_ in itens], ['conteudo'])
        return 0, len(itens), time.time() - t0
    leis = [es.Lei() for _ in m['cad']]
    refaz = bool(banco.consultar("SELECT 1 FROM sqlite_master WHERE name='leis'") and banco.consultar('SELECT 1 FROM leis WHERE skl=? LIMIT 1', skl))
    for i, (k, anm, cat, modo, ritmo, ritmos) in enumerate(itens):
        try:
            W, R, fps_arq, d, erro, tem, soma = ler(w, anm, E)
            fps = ritmo                                                            # o jogo anda um quadro a cada mTickDuration (1/30 s se não diz), qualquer que seja a taxa do arquivo
            if not np.isfinite(W).all():
                raise ValueError('matriz não finita')
            r, cd, oss, sinais = medir.clipe(E, W, R, fps, cat, m['C'], m['alt'], m['massa'], m['cad'], m['caps'], 100 * m['escala'])
            r.update(chaves(d, E), galope=int(k in GALOPES) if cat in medir.MARCHAS else None, erro_reta=erro, fps_arquivo=float(fps_arq), ritmos=ritmos, modo_trilha=modo, ossos_do_clipe=int(tem.sum()) if tem.dtype == bool else int(len(tem)))
            M.append(dict(conteudo=k, anm=anm, ch=ch, skin=skin, skl=skl, categoria=cat, aditivo=int(soma), **medir._curto(r)))
            C += [dict(conteudo=k, ch=ch, categoria=cat, **x) for x in cd]
            if oss is not None:
                O.append(oss)
                nomes.append(k)
            if len(W) <= 900 and not soma:
                for l, s in zip(leis, sinais):
                    if s is not None and s[1].std(0).max() > .005:
                        l.soma(*s, fps, i)
            X.append(dict(conteudo=k, versao=VERSAO, ok=1, erro=None))
        except (KeyError, ValueError, IndexError, FloatingPointError, np.linalg.LinAlgError, ZeroDivisionError) as e:
            X.append(dict(conteudo=k, versao=VERSAO, ok=0, erro=f'{type(e).__name__} {str(e)[:100]}'))
    arq = f'{ch}_{skin}_{skl[:6]}.npz'
    if O:
        PASTA.mkdir(parents=True, exist_ok=True)
        if (PASTA / arq).exists():                                                 # rodada parcial: junta com o que já havia
            z = np.load(PASTA / arq)
            novo = set(nomes)
            fica = [i for i, x in enumerate(z['clipes']) if x not in novo]
            nomes, O = [*z['clipes'][fica], *nomes], [*z['dados'][fica], *O]
        tmp = PASTA / (arq + '.parcial')                                         # queda no meio da escrita não deixa arquivo quebrado
        with open(tmp, 'wb') as f_:
            np.savez_compressed(f_, clipes=np.array(nomes), ossos=np.array(E.nomes), medidas=np.array(OSSO), dados=np.stack(O))
        tmp.replace(PASTA / arq)
    L = []
    for (c_, b), l in zip(m['cad'], leis):
        a = l.ajuste()
        if a:
            L.append(dict(skl=skl, ch=ch, skin=skin, cadeia=E.nomes[c_[0]], tipo=es.tipo_apendice(E.nomes[c_[0]]), gomos=len(c_), base=E.nomes[b], explica_meio=a[0]['explica'], explica=a[1]['explica'], hz=a[1]['hz'], amort=a[1]['amort']))
    c = banco.abrir()
    with c:
        banco.gravar(c, 'medidas', M, ['conteudo'])
        banco.gravar(c, 'cadeias', C, ['conteudo', 'cadeia'])
        if not refaz:                                                              # rodada parcial não troca uma lei ajustada em todos os clipes por outra de poucos
            banco.gravar(c, 'leis', L, ['skl', 'cadeia'])
        if O:
            banco.gravar(c, 'ossos_feitos', [dict(arquivo=arq, ch=ch, skin=skin, skl=skl, clipes=len(O), ossos=len(E), altura=m['alt'], partes=json.dumps(m['C']), massa=int(m['massa'] is not None))], ['arquivo'])
        banco.gravar(c, 'extracoes', X, ['conteudo'])
    c.close()
    return sum(x['ok'] for x in X), sum(1 - x['ok'] for x in X), time.time() - t0


def extrair(so=None, processos=5, prioridade='baixa'):
    """Roda o que falta. Interrompeu? É só chamar de novo. prioridade 'normal' disputa a máquina com os outros programas: só a pedido de quem usa a máquina."""
    import os
    from concurrent.futures import ProcessPoolExecutor, as_completed
    from ..projeto import _baixar
    L = tarefas(so)
    tot, t0 = sum(len(x[-1]) for x in L), time.time()
    print(f'{tot} animações por medir, {len(L)} esqueletos', flush=True)
    if not L:
        return 0
    os.environ['RAYON_NUM_THREADS'] = '1'
    os.environ['OPENBLAS_NUM_THREADS'] = os.environ['VECLIB_MAXIMUM_THREADS'] = '1'
    ok = ruim = 0
    marca = t0
    with ProcessPoolExecutor(processos, initializer=_baixar if prioridade == 'baixa' else None) as ex:
        F = {ex.submit(_grupo, *x): x for x in L}
        for f in as_completed(F):
            try:
                a, b, _ = f.result()
            except Exception as e:                                                 # um esqueleto com defeito não cala o resto: fica dito e segue pendente
                x = F[f]
                a, b = 0, len(x[-1])
                print(f'FALHOU {x[1]}/{x[2]} ({b} clipes): {type(e).__name__} {str(e)[:200]}', flush=True)
            ok, ruim = ok + a, ruim + b
            if time.time() - marca > 20:
                marca = time.time()
                print(f'{ok + ruim}/{tot}  falhas {ruim}  {marca - t0:.0f} s', flush=True)
    print(f'feito: {ok} medidas, {ruim} falhas, {time.time() - t0:.0f} s', flush=True)
    return ok


def reabrir(onde):
    """Marca para medir de novo só os clipes que uma conta mudada pode alterar: onde = condição SQL sobre `medidas`. O valor antigo fica até a medida nova entrar."""
    c = banco.abrir()
    with c:
        n = c.execute(f'DELETE FROM extracoes WHERE conteudo IN (SELECT conteudo FROM medidas WHERE {onde})').rowcount
    c.close()
    return n


def erro_da_reta():
    """Quanto errava quem lia as chaves por reta (o jogo usa Catmull-Rom): maior erro de giro de cada clipe, em graus -> dados/erro_interpolacao.json"""
    from . import BASE
    v = np.array([r['e'] for r in banco.consultar('SELECT erro_reta e FROM medidas WHERE erro_reta IS NOT NULL')])
    r = dict(clipes=len(v), graus_no_pior_osso_e_quadro={f'p{p}': round(float(np.percentile(v, p)), 2) for p in (10, 25, 50, 75, 90, 99)}, acima_de_1_grau=round(float((v > 1).mean()), 3), acima_de_5_graus=round(float((v > 5).mean()), 3),
             nota='Pior osso no pior quadro do clipe, não a média. Clipes sem compressão não têm este erro e ficam fora.')
    (BASE / 'dados/erro_interpolacao.json').write_text(json.dumps(r, ensure_ascii=False, indent=1))
    return r
