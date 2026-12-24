"""Corrida rígida. Compare hipóteses por região e conserve a fase e o tempo real do apoio."""
import sqlite3
from pathlib import Path

import numpy as np

from ..base import banco, medir, relatorio
from ..esqueleto import orto
from . import referencias as ref, sinais

HIPOTESES = {
    'bracos': ('bracos_amp', -1, 'braços com pouca excursão', 'comparar mão em relação ao ombro no apoio oposto'),
    'corpo': ('juntos', 1, 'pontas aceleram juntas', 'comparar os picos das mãos e dos pés'),
    'tronco': ('contra', 1, 'peito acompanha a pelve', 'conferir os giros no início de cada apoio'),
}


def _fases(m, c, valores):
    """A mesma esteira de medir.marcha. Não alinhe um voo ou uma pose estática como se fosse passada."""
    E, C, W, alt = m['E'], m['C'], c['W'], m['alt']
    if not valores.get('cadencia') or not valores.get('pes_fecham'):
        return None
    if valores.get('sem_repetir'):
        W = np.concatenate((W, W[:1]))
    pes = [C['pe_l'], C['pe_r']]
    if valores.get('pe_por'):
        sola = [m['massa'].sola(E, i, alt) for i in pes]
        X = np.stack([np.stack([W[:, i] @ p for i, p in lado], 1)[..., :3] for lado in sola], 1)
    else:
        X = W[..., :3, 3][:, pes]
    contatos, fps = {}, c['fps']
    medir.marcha(X / alt * 100, fps, contatos=contatos)
    giros = {}
    for k in ('quadril', 'peito', 'ombro_l', 'ombro_r'):
        if k in C:
            i = C[k]
            R = orto(W[:-1, i, :3, :3] @ E.bind[i, :3, :3].T)
            giros[k] = medir._angs(R)[:, 2]
    apoios = []
    for lado, mask in contatos.items():
        for inicio in np.flatnonzero(mask & ~np.roll(mask, 1)):
            n = int(np.argmax(~np.roll(mask, -inicio)))
            indices = (inicio + np.arange(n)) % len(mask)
            apoios.append(dict(pe=lado, frames=indices.tolist(), ms=np.round(indices * 1000 / fps, 2).tolist(),
                               duracao_ms=round(n * 1000 / fps, 2),
                               giro_z_graus={k: np.round(v[indices], 3).tolist() for k, v in giros.items()}))
    return dict(origem='estimativa pela sola' if valores.get('pe_por') else 'estimativa pelo tornozelo',
                fps=fps, apoios=sorted(apoios, key=lambda x: x['frames'][0])) if apoios else None


def _vizinhos(cat, regiao, alvo, ch):
    if not banco.BANCO.exists():
        return [], None
    try:
        L, M = ref.quadro(cat)
        if not L:
            return [], None
        selecao, _ = ref.escolher(cat, regiao, alvo, por_campeao=1, sem=(ch,))
    except sqlite3.OperationalError as erro:
        if 'no such' not in str(erro):
            raise
        return [], None
    nomes, pesos, ids, vistos = [], [], [], set()
    for i, d, peso in selecao:
        x = L[i]
        if x['conteudo'] in vistos:
            continue
        vistos.add(x['conteudo'])
        nomes.append(dict(ch=x['ch'], skin=x['skin'], clipe=x['clipe'], conteudo=x['conteudo'], distancia=round(d, 3)))
        pesos.append(peso)
        ids.append(i)
    k = HIPOTESES[regiao][0]
    faixa = ref.faixa(M[k][ids], np.array(pesos), alvo.get(k)) if ids and k in M else None
    return nomes, faixa


def _hipotese(regiao, valor, original, faixa):
    k, direcao, causa, verificar = HIPOTESES[regiao]
    limite = faixa and faixa['p10' if direcao < 0 else 'p90']
    margem = None if valor is None or limite is None or faixa['p10'] == faixa['p90'] else direcao * (valor - limite)
    return dict(regiao=regiao, causa=causa, metrica=k, valor=valor, original=original,
                unidade=sinais.TEMPO[k][0] if k in sinais.TEMPO else 'correlação',
                delta_original=valor - original if valor is not None and original is not None else None,
                faixa=faixa, margem_na_direcao_da_queixa=margem, verificar=verificar,
                evidencia='insuficiente' if margem is None else 'favorável' if margem > 0 else 'contrária')


def diagnosticar(quem, clipe='Run'):
    """Projeto contra a origem da mesma skin. Para uma skin do catálogo a própria medição já é a origem."""
    F = relatorio.Fonte(quem)
    projeto = (relatorio.SKINS / Path(quem).name / 'skin.toml').exists() and not quem.startswith('riot:')
    origem_nome = 'riot:' + quem if projeto else f'{F.ch}/{F.skin}' if quem.endswith('.fantome') and banco.BANCO.exists() else None
    O = relatorio.Fonte(origem_nome) if origem_nome else None
    d = relatorio.dados(F, [clipe], contra=O, pares=[])
    saida = dict(esquema=1, quem=quem, clipe=clipe, catalogo=d['catalogo'], cobertura=d['cobertura'], avisos=d['avisos'],
                 estatistica=d['conjuntos']['estatistica'], hipoteses=[], referencias={})
    if not d['clipes'] or d['clipes'][0]['categoria'] not in ('corre', 'corre_rapido') or d['clipes'][0]['aditivo']:
        return saida | dict(estado='corrida de corpo inteiro indisponível')
    atual = d['clipes'][0]
    cat = atual['categoria']
    valores = {k: m['valor'] for k, m in atual['medidas'].items()}
    origem = {k: m['contra'] for k, m in atual['medidas'].items()}
    m, c = F.m, F.clipe(clipe)
    def temporais(fonte, animacao, ciclo):
        modelo = fonte.m
        Y = sinais.medir_sinais(modelo['E'], animacao['W'], modelo['C'], modelo['alt'])
        return sinais.resumo(Y, animacao['fps'], bool(ciclo))
    valores.update(temporais(F, c, valores.get('ciclo')))
    if O and atual['contra']:
        origem.update(temporais(O, O.clipe(clipe), origem.get('ciclo')))
    corpo = sinais.corpo_em_numeros(m['E'], m['C'], m['alt'], m['massa'], m['cad'])
    alvo = valores | {'o_' + k: v for k, v in corpo.items()}
    if banco.BANCO.exists():
        try:
            rows = banco.consultar('SELECT locomocao FROM campeoes WHERE ch=?', F.ch)
            if rows:
                alvo.update(rows[0])
        except sqlite3.OperationalError:
            saida['avisos'].append('locomoção não catalogada')
    for regiao, (k, *_) in HIPOTESES.items():
        nomes, faixa = _vizinhos(cat, regiao, alvo, F.ch)
        selecionadas = nomes if faixa else []
        metodo = 'morfologia e contexto, um clipe por campeão, sem o próprio campeão'
        if not faixa:
            metodo = 'resumo da categoria, sem vizinhança'
            medida = atual['medidas'].get(k, {})
            p = medida.get('riot')
            if p:
                faixa = dict(p10=p[1], mediana=p[3], p90=p[5])
        saida['referencias'][regiao] = dict(metodo=metodo, selecionadas=selecionadas)
        saida['hipoteses'].append(_hipotese(regiao, valores.get(k), origem.get(k), faixa))
    saida['hipoteses'].sort(key=lambda h: ('favorável', 'contrária', 'insuficiente').index(h['evidencia']))
    saida.update(perfil=perfil_medido(cat,F.ch,valores),acao=cat, original=O.quem if O else None, fase=_fases(m, c, valores),
                 preservar={k: valores.get(k) for k in ('cadencia', 'pe_desliza', 'emenda_rel', 'torce', 'vel_p95')},
                 estado='hipóteses para inspeção visual')
    if O and atual['contra']:
        saida['fase_original'] = _fases(O.m, O.clipe(clipe), origem)
    return saida


def perfil_medido(cat, ch, valores):
    """Aproximação pelas medianas publicadas, sem retreinar os agrupamentos."""
    import json
    from ..base import BASE
    arq = BASE/'dados/estatistica.json'
    if not arq.exists():
        return None
    z = json.loads(arq.read_text())
    grupo = z['natural'].get(cat,{})
    if not grupo.get('existe'):
        return None
    gs = grupo['grupos']
    origem = next((i for i,g in enumerate(gs) if ch in g['campeoes']),None)
    eixos = {}
    for k in ('cadencia','passada','voo','apoio','pe_altura','quadril_sobe','largura_passo','s','cm_sobe','giro_pe','quadril_alto','tronco_inclina','quadril_balanca'):
        if valores.get(k) is None or not all(k in g['medidas'] for g in gs):
            continue
        cortes = z['categorias'][cat]['medidas'][k]['p']
        if cortes[4]>cortes[2]:
            eixos[k] = [(valores[k]-g['medidas'][k][3])/(cortes[4]-cortes[2]) for g in gs]
    dist = np.mean(np.abs(list(eixos.values())),axis=0).tolist() if len(eixos)>=3 else []
    estimado = int(np.argmin(dist)) if dist else None
    return dict(origem=origem,estimado=estimado,eixos=list(eixos),distancias=dist,
                tamanhos=[len(g['campeoes']) for g in gs],metodo='distância absoluta média em intervalos interquartis',
                diverge=origem!=estimado if None not in (origem,estimado) else None)
