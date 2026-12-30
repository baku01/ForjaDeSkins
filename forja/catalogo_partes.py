"""Partes ponderadas no SKN e agrupamentos de ossos no SKL. Um grupo nominal pode ter ossos irmãos."""
from builtins import id as id_obj
from collections import defaultdict
from hashlib import sha256
import re

import numpy as np

from . import anatomia, estudo, formatos as fm, grafo
from .base import BANCO, banco, medir
from .base import cor as cores
from .esqueleto import Esqueleto, orto
from .estrutura import _log, _vezes_inversa
from .malha import Malha, componentes
from .medidas import entre
from .projeto import Projeto


def _grupos(e):
    """Completa as cadeias da base com grupos seriados, inclusive os de nomes técnicos de efeito."""
    from .anatomia import partes
    corpo = {i for i in partes(e).values() if i is not None} or {
        next((i for i,n in enumerate(e.nomes) if re.fullmatch('(?i)(c_)?(root|pelvis)(_skn)?', n)), 0)}
    nomes = {n.lower(): i for i, n in enumerate(e.nomes)}
    grupos = defaultdict(list)
    for i, n in enumerate(e.nomes):
        m = re.fullmatch(r'(.+?)(\d+)', n.lower())
        if m and re.search(r'whip|tendril|tent|chain|append|lash|dorsal|cauda|tail|ribbon|rope|cable|tubo|vine', m[1]):
            grupos[m[1]].append((int(m[2]), i))
    usados = set()
    for raiz, pares in grupos.items():
        if raiz in nomes and min(pares)[0] == 1:
            pares.append((0, nomes[raiz]))
        c = [i for _, i in sorted(pares)]
        if len(c) < 3 or not (len(set(e.pai[c])) == 1 or np.all(e.pai[c[1:]] == c[:-1])):
            continue
        passos = np.linalg.norm(np.diff(e.bind[c, :3, 3], axis=0), axis=1)
        if passos.min() < .0001 or passos.max() > 6 * np.median(passos):
            continue
        b = int(e.pai[c[0]])
        if b >= 0:
            # Mesmo referencial de estudo.correntes. A âncora continua sendo o pai direto.
            while b >= 0 and b not in corpo:
                b = int(e.pai[b])
            if b < 0:
                b = min(corpo, key=lambda i: np.linalg.norm(e.bind[i,:3,3]-e.bind[c[0],:3,3]))
            usados.update(c)
            yield c, b, 'serie'
    for c, b in estudo.correntes(e, maximo=len(e)):
        if not usados.intersection(c):
            usados.update(c)
            yield c, b, 'correntes'

    # Uma extensão sem nome útil ainda deixa um caminho de influências no SKL.
    candidatos = set(e.infl) - usados - set(anatomia.corpo(e).values())
    filhos = defaultdict(list)
    for i in sorted(candidatos):
        if not re.search(estudo.NAO_E_APENDICE, e.nomes[i]):
            filhos[e.pai[i]].append(int(i))
    for i in sorted(candidatos):
        b = int(e.pai[i])
        if b < 0 or i not in filhos[b] or i in usados:
            continue
        if b in candidatos and b in filhos[e.pai[b]] and len(filhos[b]) == 1:
            continue
        c = [int(i)]
        while len(filhos[c[-1]]) == 1:
            c.append(filhos[c[-1]][0])
        if len(c) >= 3:
            usados.update(c)
            yield c, b, 'hierarquia'
    for i in sorted(set(e.infl) - usados):
        if e.pai[i] >= 0 and re.search(r'(?i)horn|jaw|mandib|claw|fang|spike|pauldron|armor|wing|shield', e.nomes[i]):
            yield [int(i)], int(e.pai[i]), 'osso'


def _local(e, i):
    while i >= 0:
        n = e.nomes[i].lower()
        for chave, busca in [('bracos', 'elbow|arm|hand|wrist|gauntlet|forearm'), ('cabeca', 'head|neck|jaw'),
                             ('ombros', 'clavicle|shoulder'), ('quadril', 'hip|pelvis'), ('pernas', 'thigh|knee|leg|foot')]:
            if re.search(busca, n):
                return chave
        if re.search('spine|chest|torso', n):
            return 'tronco'
        i = e.pai[i]
    return 'indeterminada'


def _geometria(e, m, c, altura, textura):
    p = e.bind[c, :3, 3]
    segmentos = np.diff(p, axis=0)
    comp = np.linalg.norm(segmentos, axis=1).sum()
    tamanhos = np.linalg.norm(segmentos, axis=1)
    peso = (m.w * np.isin(m.b, c)).sum(1)
    usa = peso > .0001
    ids = np.flatnonzero(usa)
    r = dict(gomos=len(c), comp=comp / altura, vertices=len(ids), fracao_vertices=usa.mean(),
             razao_corda=np.linalg.norm(p[-1] - p[0]) / max(comp, 1e-8))
    subs = np.unique(m.sub[ids])
    if comp > 1e-8:
        unit = segmentos[tamanhos > 1e-8] / tamanhos[tamanhos > 1e-8, None]
        r.update(espacamento_cv=tamanhos.std()/tamanhos.mean(),
                 curvatura_graus=np.degrees(np.arccos(np.clip((unit[1:]*unit[:-1]).sum(1), -1, 1))).sum(),
                 crescimento_z=(p[-1,2]-p[0,2])/comp)
    if len(ids):
        r.update(peso_medio=peso[ids].mean(), vertices_dominantes=int((peso >= .5).sum()))
        faces = np.concatenate([m.F[i] for i in subs])
        faces = faces[usa[faces].all(axis=1)]
        r['triangulos'] = len(faces)
        if len(faces):
            pontos, f = np.unique(faces, return_inverse=True)
            r['pecas'] = len(np.unique(componentes(m.p[pontos], f.reshape(-1, 3))))
        fortes = np.flatnonzero(peso >= .5)
        if len(fortes) and comp > 1e-8:
            dist = np.full(len(fortes), np.inf)
            pos = np.zeros(len(fortes))
            inicio = 0.
            for a, v, tamanho in zip(p, segmentos, tamanhos):
                q = m.p[fortes] - a
                t = np.clip((q @ v) / max(v @ v, 1e-12), 0, 1)
                nova = np.linalg.norm(q - t[:, None] * v, axis=1)
                perto = nova < dist
                pos[perto] = (inicio + tamanho*t[perto])/comp
                dist = np.minimum(dist, nova)
                inicio += tamanho
            r['espessura'] = 2 * np.median(dist) / altura
            for i, nome in enumerate(('base','meio','ponta')):
                raio = dist[np.minimum((pos*3).astype(int),2) == i]
                if len(raio):
                    r['diametro_'+nome] = 2*np.median(raio)/altura
            if r.get('diametro_base') and 'diametro_ponta' in r:
                r['afilamento'] = 1-r['diametro_ponta']/r['diametro_base']
        if textura:
            amostras = []
            for i in subs:
                t = textura(m.nomes[i])
                if t is not None:
                    amostras.append(cores._amostra(t, m.uv[ids[m.sub[ids] == i]])[:, :3])
            if amostras:
                r.update(zip('rgb', np.median(np.concatenate(amostras), axis=0)))
    return medir._curto(r), [m.nomes[i] for i in subs]


def _curva_ciclo(local, cena):
    """Sem quadro de fechamento. Fixe a origem antes de reamostrar, inclusive em ciclos de 31 quadros."""
    raio = np.linalg.norm(local-local.mean(0), axis=1).round(9)
    candidatos = np.flatnonzero(raio == raio.max())
    # A mesma pose pode reaparecer antes de movimentos diferentes.
    if len(candidatos)>1 and np.any(local != local[0]):
        for passo in range(len(local)):
            poses = local[(candidatos+passo)%len(local)]
            maior = poses[np.lexsort(poses.T[::-1])[-1]]
            candidatos = candidatos[(poses==maior).all(1)]
            if len(candidatos)==1:
                break
    inicio = candidatos[0]
    y = np.linalg.norm(local-local[inicio], axis=1)/cena
    curva = np.interp(inicio + np.arange(32)*len(y)/32, np.arange(len(y)), y, period=len(y))
    return dict(curva=curva.round(5).tolist(), origem_fase=float(inicio/len(y)))


def _movimento(e, anim, grupos, altura):
    dados, fps = anim
    t, q, s = fm.ler_anm(dados, e.sk)[:3]
    if len(t) < 8:
        return {e.nomes[c[0]]: f'clipe com {len(t)} quadros' for c, _, _ in grupos}
    w = e.fk(t, q, s)
    x = w[..., :3, 3] * (100 / altura)
    ciclo, repetir = medir._fecha(x[:, e.infl], entre(q[0], q[-1])[e.infl])
    if repetir:
        w, x = (np.concatenate([a, a[:1]]) for a in (w, x))
    cad = [(c, b) for c, b, _ in grupos]
    # Mesma convenção de estrutura.liberdade, aplicada só à ação solicitada.
    rot = _log(_vezes_inversa(np.broadcast_to(q[len(q) // 2], q.shape), q)).transpose(1, 0, 2)
    rot -= rot.mean(axis=1, keepdims=True)
    eixos = np.linalg.svd(rot, full_matrices=False)[2]
    amplitude = np.diff(np.percentile(rot @ eixos.transpose(0, 2, 1), [2, 98], axis=1), axis=0)[0]
    blocos = {}
    linhas, _ = medir._cadeias(e, w, x, {}, fps, cad, altura, ciclo, None, blocos=blocos)
    por_nome = {d['cadeia']: d for d in linhas}
    saida = {}
    corpo = anatomia.corpo(e)
    if {'peito', 'quadril'} <= corpo.keys():
        from .funcional import _queda
        peito, bacia = corpo['peito'], corpo['quadril']
        z = w[:, bacia, 2, 3] * 100 / altura
        repouso = np.linalg.norm(e.bind[peito,:3,3]-e.bind[bacia,:3,3])
        if repouso > .01:
            razao = np.linalg.norm(w[:,peito,:3,3]-w[:,bacia,:3,3],axis=1) / repouso
            queda = _queda(z,fps)
            if queda:
                q0 = int(np.gradient(z).argmin())
                janela = razao[max(0,q0-round(.2*fps)):q0+round(.35*fps)+1]
            else:
                janela = razao
            dados_tronco = dict(minimo=float(janela.min()),maximo=float(janela.max()),**queda)
            # Razão absoluta desde o primeiro quadro, inclusive na janela de queda.
            saida[None] = dados_tronco, np.interp(np.linspace(0,len(razao)-1,32),np.arange(len(razao)),razao).round(5).tolist()
    for c, b in cad:
        n = e.nomes[c[0]]
        # Indexar c e a coluna 3 juntos colocaria os ossos antes dos quadros.
        pontos = w[:, c][..., :3, 3]
        comp = np.linalg.norm(np.diff(e.bind[c, :3, 3], axis=0), axis=1).sum()
        if n not in por_nome:
            # Mesmos cortes de estudo._cadeias, sem inferir imobilidade.
            if comp < .03:
                saida[n] = 'comprimento em repouso abaixo de 3 cm'
            elif not np.isfinite(pontos).all():
                saida[n] = 'posição não finita'
            else:
                minimo = np.linalg.norm(np.diff(pontos, axis=1), axis=2).min()
                saida[n] = (f'gomo abaixo de 0,00001 m (mínimo {minimo:.8g} m)'
                            if minimo < 1e-5 else 'sem medida em estudo._cadeias')
            continue
        rel = w[:, c[-1], :3, 3] - w[:, c[0], :3, 3]
        local = np.einsum('nji,nj->ni', orto(w[:, b]), rel)
        extensao = np.linalg.norm(np.diff(pontos[:len(t)], axis=1), axis=2).sum(1)/comp
        # Em Run os chicotes do Sylas medem de 16% a 41% mais que em repouso.
        cena = max(float(np.median(extensao)), .1) * comp
        y = np.linalg.norm(local[:len(t)] - local[0], axis=1) / cena
        curva = np.interp(np.linspace(0, len(y) - 1, 32), np.arange(len(y)), y)
        valores = {k: v for k, v in por_nome[n].items() if k not in ('tipo', 'cadeia', 'comp', 'gomos') and v is not None}
        valores['eixos_observados'] = int((amplitude[c] > 3).sum())
        valores.update(quadros=len(t), ciclo=bool(ciclo), duracao_s=(len(w)-1)/fps, comp_cena=float(np.median(extensao))*comp/altura,
                       fracao_retraida=float(np.mean(extensao < .1)),
                       extensao_min=float(extensao.min()), extensao_max=float(extensao.max()))
        # Giro horizontal relativo à base em oposição ao giro mundial do portador.
        def giro(v):
            return np.diff(np.unwrap(np.arctan2(v[:,1],v[:,0])))
        base = orto(w[:len(t), b])[:,:,0]
        if min(np.linalg.norm(v[:,:2],axis=1).min() for v in (base,local[:len(t)]/comp)) > .05:
            u, v = giro(base), giro(local[:len(t)])
            if min(u.std(), v.std()) > 1e-5:
                valores['oposicao_giro'] = round(float(-np.corrcoef(u,v)[0,1]),5)
        curvas = dict(curva=curva.round(5).tolist())
        if n in blocos:
            curvas['ultimos_blocos'] = blocos[n]
        if ciclo:
            curvas['curva_linear'] = curvas['curva']  # comparação com ação sem ciclo
            cena = max(float(np.median(extensao[:len(w)-1])), .1)*comp
            curvas.update(_curva_ciclo(local[:-1], cena))
        saida[n] = valores, curvas
    return saida


def _partes(skl, skn, arquivos, altura=None, anim=None, acao=None, textura=None):
    e = Esqueleto(skl)
    m = Malha(skn, e)
    altura = altura or medir.altura(e, anatomia.corpo(e))
    grupos = list(_grupos(e))
    corpo = anatomia.corpo(e)
    dorsal = None
    if {'ombro_l','ombro_r','quadril','peito'} <= corpo.keys():
        pos = lambda k: e.bind[corpo[k], :3, 3]
        dorsal = np.cross(pos('peito')-pos('quadril'), pos('ombro_l')-pos('ombro_r'))
        dorsal /= max(np.linalg.norm(dorsal), 1e-8)
    movimento = _movimento(e, anim, [g for g in grupos if len(g[0]) >= 3], altura) if anim else {}
    assinatura = sha256(sha256(skl).digest() + sha256(skn).digest()).hexdigest()
    resultado = []
    if None in movimento:
        met, curva = movimento[None]
        resultado.append(dict(ossos=[e.nomes[corpo[k]] for k in ('quadril','peito')], pais=[],
                              ancora=e.nomes[corpo['quadril']],portador='quadril',localizacao='tronco',
                              hierarquia='intervalo',metodo='distancia_tronco',metricas=met,submalhas=[],
                              arquivos=arquivos,assinatura=assinatura,acao=acao,curva=curva,fps=float(anim[1])))
    for c, b, metodo in grupos:
        nomes = [e.nomes[i] for i in c]
        met, subs = _geometria(e, m, c, altura, textura)
        pais = [e.nomes[i] if i >= 0 else None for i in e.pai[c]]
        modo = 'unico' if len(c) == 1 else 'serial' if pais[1:] == nomes[:-1] else 'irmaos' if len(set(pais)) == 1 else 'mista'
        local = _local(e, int(e.pai[c[0]]))
        if local == 'tronco' and dorsal is not None:
            met['deslocamento_dorsal'] = round(float((e.bind[c[0], :3, 3] - e.bind[e.pai[c[0]], :3, 3]) @ dorsal / altura),5)
            if met['deslocamento_dorsal'] > .03:
                local = 'costas'
        d = dict(ossos=nomes, pais=pais, ancora=pais[0], portador=e.nomes[b], localizacao=local,
                 hierarquia=modo, metodo=metodo, metricas=met, submalhas=subs, arquivos=arquivos,
                 assinatura=sha256((assinatura + ':' + nomes[0]).encode()).hexdigest())
        if isinstance(movimento.get(nomes[0]), str):
            d['sem_curva'] = movimento[nomes[0]]
        elif nomes[0] in movimento:
            valores, curvas = movimento[nomes[0]]
            met.update(valores)
            d.update(acao=acao, fps=float(anim[1]), assinatura_animacao=sha256(anim[0]).hexdigest(), **curvas)
        resultado.append(d)
    return resultado


def _visibilidade(partes, folha, visiveis, anm=None):
    n = max((d['metricas'].get('quadros',0) for d in partes), default=0)
    quadros = [visiveis(i) for i in range(n)] if visiveis else []
    for d in partes:
        d.update(folha=folha, anm=f'{anm:016x}' if isinstance(anm, int) else anm)
        subs = set(d['submalhas'])
        if subs and quadros:
            ativos = [bool(subs & nomes) for nomes in quadros]
            d['visibilidade'] = dict(fracao=sum(ativos)/n,
                trocas=[i for i in range(1,n) if ativos[i] != ativos[i-1]])


def aparicoes(id, submalhas):
    """Em quais clipes cada submalha aparece e a partir de que quadro. Lê só o grafo e os eventos."""
    from .base.ver import _vis
    ch, slot = id.lower().split('/')
    f = cores.DoJogo(estudo.wad_catalogo(banco.consultar('SELECT wad FROM campeoes WHERE ch=?', ch)[0]['wad']))
    try:
        ficha = cores.Ficha(f, ch, int(slot))
        g = ficha.grafo()
        mostra, some = ficha.comeco(ficha.formas(g))
        saida = {s: [] for s in submalhas}
        for h, clipe in g.items():
            if fm.valor(clipe, 'mAnimationResourceData') is None:
                continue
            eventos = [x for _, x in fm.valor(clipe, 'mEventDataMap') or [] if x.classe == fm.H('SubmeshVisibilityEventData')]
            # A peça também pode voltar quando acaba o evento que a escondia.
            marcos = {0} | {int(fm.valor(x, 'mStartFrame') or 0) for x in eventos}
            marcos |= {int(z) + 1 for x in eventos if (z := fm.valor(x, 'mEndFrame', -1)) is not None and z > 0}
            vis = [(i, _vis(ficha, clipe, i, some, mostra)) for i in sorted(marcos)]
            for s in submalhas:
                quadro = next((i for i, v in vis if v(fm.H(s))), None)
                if quadro is not None:
                    saida[s].append(dict(clipe=estudo.nome(h), quadro=quadro))
        return {s: sorted(v, key=lambda x: x['clipe'].lower()) for s, v in saida.items()}
    finally:
        f.fecha()


def extrair(id, acao=None, cor=False):
    """Lê somente o modelo solicitado. Com ação usa a folha preferida da referência."""
    from .referencias.animacoes import preferida
    ch, slot = id.lower().split('/')
    if not BANCO.is_file():
        raise FileNotFoundError(BANCO)
    registros = banco.consultar('''SELECT k.wad,s.skl,s.skn,c.altura FROM skins s JOIN campeoes k ON k.ch=s.ch
        LEFT JOIN corpos c ON c.ch=s.ch AND c.skin=s.skin AND c.skl=s.skl WHERE s.ch=? AND s.skin=?''', ch, int(slot))
    if not registros or not all(registros[0][k] for k in ('skl', 'skn')):
        raise ValueError(f'{id}: sem SKL/SKN na base')
    r = registros[0]
    f = cores.DoJogo(estudo.wad_catalogo(r['wad']))
    try:
        arquivos = [r['skl'], r['skn']]
        anim = None
        if acao or cor:
            ficha = cores.Ficha(f, ch, int(slot))
            a = ficha.aspecto()
            arquivos.append(f'data/characters/{ch}/skins/skin{int(slot)}.bin')
        if acao:
            g = ficha.grafo()
            nomes = {id_obj(c): estudo.nome(h) for h, c in g.items()}
            folhas = {nomes[id_obj(c)]: c for c in estudo.folhas(g, fm.H(acao))}
            if not folhas:
                perto = sorted(n for n in nomes.values() if n.lower().startswith(acao.lower()))
                raise ValueError(f'{id}: ação {acao} ausente' + ('. Parecidas: ' + ', '.join(perto[:8]) if perto else ''))
            nome_folha = preferida(acao, list(folhas))
            folha = folhas[nome_folha]
            caminho = estudo.arquivo_do(folha)
            arquivos.append(caminho)
            anim = f.bytes(caminho), 1 / (fm.valor(folha, 'mTickDuration') or 1 / 30)

        def textura(sub):
            for caminho in ficha.cor_de(a, sub)[0]:
                if f.tem(caminho):
                    if caminho not in arquivos:
                        arquivos.append(caminho)
                    return f.tex(caminho, 128)
        partes = _partes(*(f.bytes(int(h, 16)) for h in arquivos[:2]), arquivos, r['altura'], anim, acao, textura if cor else None)
        if acao:
            from .base.ver import _vis
            mostra, some = ficha.comeco(ficha.formas(g))
            nomes_sub = {s:fm.H(s) for d in partes for s in d['submalhas']}
            def visiveis(i):
                vis = _vis(ficha, folha, i, some, mostra)
                return {s for s,h in nomes_sub.items() if vis(h)}
            _visibilidade(partes, nome_folha, visiveis, caminho)
        if cor:
            for d in partes:
                materiais = [ficha.cor_de(a, sub)[1] or {} for sub in d['submalhas']]
                for k in ('emissivo', 'fresnel', 'matcap', 'animado'):
                    d['metricas']['mat_' + k] = sum(bool(m.get(k)) for m in materiais)
        return partes
    finally:
        f.fecha()


def projeto(nome, acao=None, cor=False):
    """Mesma análise no modelo principal exportado, sem criar estado nem alterar o projeto."""
    p = Projeto(nome, leitura=True)
    arquivos = [p.rel('principal', k) for k in ('skl', 'skn')]
    anim = None
    if acao:
        try:
            nome_clipe = p.nome_anim(acao.lower())
        except SystemExit:
            nome_clipe = p.nome_anim(acao.lower() + '_0')      # leque direcional: a folha de frente, como nas referências
        rel = p.anims()[nome_clipe]
        arquivos.append(rel)
        anim = p.novo(rel).read_bytes(), grafo.ritmo(p, rel)
    cache = {}

    def textura(sub):
        tx = p.modelos()['principal'].get('texturas', {})
        caminho = tx.get(sub, tx.get('*', '')).lower()
        if caminho and p.novo(caminho).is_file():
            if caminho not in cache:
                cache[caminho] = cores._abrir_tex(p.novo(caminho).read_bytes(), 128)
                arquivos.append(caminho)
            return cache[caminho]
    partes = _partes(*(p.novo(h).read_bytes() for h in arquivos[:2]), arquivos, anim=anim, acao=acao, textura=textura if cor else None)
    if acao:
        nomes = {s for d in partes for s in d['submalhas']}
        _visibilidade(partes, nome_clipe, grafo.visibilidade(p,'principal',nomes).get(rel), rel)
    return partes
