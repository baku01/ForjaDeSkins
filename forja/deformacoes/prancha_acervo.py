"""A pior deformação de superfície de um slot da biblioteca, em imagem: `gerar(db, slot, clipe='Run', saida='x.png')`. Vale para qualquer skin que `acervo_deformacao.consultar` meça.

Consulta o acervo, refaz no cliente local a pose da ocorrência mais forte do recorte e a entrega a `prancha.desenhar`: repouso, início, pico e recuperação, na mesma câmera.
Só lê o banco e o WAD, e só grava o PNG pedido. Antes de desenhar confere que a análise e os números da face são os da consulta: se não forem, sai inconclusivo e sem imagem.
É medida: não aprova, e a pior do recorte pode ser escolha do artista.
"""
from pathlib import Path

import numpy as np

from .. import acervo_deformacao as ad, acervo_forma as af
from ..base import cor
from ..esqueleto import deformar
from . import prancha, superficie

PELE = ('extensao', 'compressao')
TODAS = 1_000_000                       # sem corte: a pior sai da lista inteira que o acervo guarda
FOLGA = .002                            # razão: a consulta com detalhe responde com quatro algarismos
INDICE, PISO = .02, .002                # o índice arredonda em até 1%, ou 0,001 perto de zero: o dobro cobre as duas pontas da comparação
MESMA = ('tipo', 'regiao', 'lado', 'inicio', 'pico', 'fim')
CAMPOS = ('id', 'regiao', 'lado', 'tipo', 'submalha', 'material', 'textura', 'osso', 'pesos', 'face', 'inicio', 'pico', 'fim', 'recuperacao', 'inicio_ms', 'pico_ms', 'duracao_ms', 'fase_do_clipe', 'intensidade',
          's1', 's2', 'area', 'area_m2', 'p95', 'candidato', 'eventos_do_grafo')


def _cheias(db, slot, pele):
    """As candidatas a pior, com a face, os pesos e o valor cheio. O índice arredonda e não guarda a face: quem empata com a primeira dentro da folga é refeito com detalhe e achado pelo mesmo ID.
    -> ([(clipe, ocorrência)] da mais forte para a menos, None) ou ([], motivo)"""
    corte, L = abs(pele[0][1]['intensidade']) * (1 - INDICE) - PISO, []
    perto = [(c, e) for c, e in pele if abs(e['intensidade']) >= corte]
    for nome in dict.fromkeys(c['clipe'] for c, _ in perto):
        q = ad.consultar(db, slot, clipe=nome, detalhe=True, limite=TODAS)
        d = next((d for d in q.get('clipes', []) if d['clipe'] == nome), {})
        if d.get('estado') != 'medido':
            return [], f'{nome} com detalhe: {d.get("motivo") or q["estado"]}'
        por = {x['id']: x for x in d['ocorrencias']}
        for c, e in perto:
            if c['clipe'] == nome:
                x = por.get(e['id'])
                if x is None or x.get('face') is None or any(x[k] != e[k] for k in MESMA) or not np.isclose(x['intensidade'], e['intensidade'], rtol=INDICE, atol=PISO):
                    return [], f'{nome}: a ocorrência {e["id"]} não voltou a mesma, ou voltou sem a face, com detalhe'
                L.append((c, x))
    return sorted(L, key=lambda y: -abs(y[1]['intensidade'])), None


def _texturas(db, slot, s):
    """-> ([imagem ou None, na ordem das submalhas], {submalha: por que falta})"""
    fonte, motivo = af._fonte(db, slot)
    lidas, faltas = {}, {}
    for n in s.m.nomes:
        ficha = s.reais.get(n, {})
        t = ficha.get('textura')
        if fonte is None or t is None:
            faltas[n] = motivo or ficha.get('falta') or 'sem textura de cor conhecida'
            continue
        if t not in lidas:
            try:
                lidas[t] = cor._abrir_tex(fonte.bytes(int(t, 16)))
            except ad.FALHAS:
                lidas[t] = None
        if lidas[t] is None:
            faltas[n] = 'textura ilegível'
    return [lidas.get(s.reais.get(n, {}).get('textura')) for n in s.m.nomes], faltas


def gerar(db, slot, *, acao=None, clipe=None, regiao=None, lado=None, osso=None, inicio=None, fim=None, saida):
    """Grava a prancha da pior extensão ou compressão do recorte. -> dict JSON com estado, evento, origem, escolha, caminho e incertezas

    db: a sessão do catálogo, com `idx` anexado. slot: linha de `skins`. Diga `acao` ou `clipe`. regiao, lado e osso filtram como em `consultar`. inicio e fim: frações do clipe, de 0 a 1; início maior que fim cruza a volta.
    Pior é a de maior |intensidade|, a ordem da consulta. Na compressão ela não passa de 1, na extensão não tem teto: `escolha.outro_tipo` traz a mais forte do tipo que perdeu.
    estado: 'desenhada', 'sem_ocorrencia' (medido, nada no recorte) ou 'inconclusivo'. Nos dois últimos `caminho` é None e nada é gravado.
    Com `acao`, clipe que não está no índice é medido na hora, um por um.
    """
    saida, slot = Path(saida), dict(slot)
    if saida.suffix.lower() != '.png':
        raise ValueError('a prancha é um PNG')
    if (acao is None) == (clipe is None):
        raise ValueError('diga a ação ou o clipe, um dos dois')
    if any(x is not None and not 0 <= x <= 1 for x in (inicio, fim)):
        raise ValueError('inicio e fim são frações do clipe, de 0 a 1')
    pedido = {k: v for k, v in dict(acao=acao, clipe=clipe, regiao=regiao, lado=lado, osso=osso, inicio=inicio, fim=fim).items() if v is not None}
    q = ad.consultar(db, slot, limite=TODAS, **pedido)
    r = dict(estado='inconclusivo', id=f"{slot['ch']}/{slot['skin']}", pedido=pedido, caminho=None)
    clipes = q.get('clipes', [])
    medidos, sem = [c for c in clipes if c['estado'] == 'medido'], {c['clipe']: c.get('motivo') for c in clipes if c['estado'] != 'medido'}
    if not medidos:
        parecidos = q.get('parecidos')
        return r | dict(motivo=q.get('motivo') or next(iter(sem.values()), None) or q['estado'], **(dict(parecidos=parecidos) if parecidos else {}))

    # clipe em camada é medido sem o que toca por baixo: só entra se o recorte não tem nenhum inteiro
    usados = [c for c in medidos if c['composicao'] == 'inteiro'] or medidos
    pele = sorted(((c, e) for c in usados for e in c['ocorrencias'] if e['tipo'] in PELE), key=lambda x: -abs(x[1]['intensidade']))
    escolha = dict(criterio='maior |intensidade| entre extensão e compressão', ocorrencias=len(pele), clipes=[c['clipe'] for c in usados], em_camada_fora=[c['clipe'] for c in medidos if c not in usados], sem_medida=sem,
                   omitidos=q.get('clipes_omitidos', []))
    if leitura := [x for x in (q.get('acao'), q.get('leitura')) if x]:
        escolha['leitura'] = leitura
    if not pele:
        return r | dict(estado='sem_ocorrencia', motivo='medido, sem extensão nem compressão acima do limiar neste recorte', escolha=escolha)
    cheias, motivo = _cheias(db, slot, pele)
    if motivo:
        return r | dict(motivo=motivo, escolha=escolha)
    c, e = cheias[0]
    escolha['refeitas_com_detalhe'] = len(cheias)
    if outro := next(((d, o) for d, o in pele if o['tipo'] != e['tipo']), None):
        escolha['outro_tipo'] = dict(clipe=outro[0]['clipe']) | {k: outro[1][k] for k in ('id', 'tipo', 'regiao', 'lado', 'pico', 'intensidade')} | dict(precisao='a da consulta sem detalhe')

    try:
        s = ad._Slot(db, slot)
        chave, dados, _ = s.preparar(next(x for x in s.L if x['clipe'] == c['clipe']))
    except ad.FALHAS as x:
        return r | dict(motivo=f'{type(x).__name__}: {str(x)[:200]}', escolha=escolha)
    if chave != c['analise']:
        return r | dict(motivo='a análise refeita não é a da consulta: o arquivo, a base ou o código que mede mudou', escolha=escolha)
    m, W, vis, fps, face, volta = s.m, dados['W'], dados['vis'], dados['fps'], e['face'], e['recuperacao']
    sup, sub = superficie.preparar(s.E, m, s.fichas), np.repeat(np.arange(len(m.F)), [len(f) for f in m.F])
    ms = lambda k: f'q{k} {k / fps * 1000:.0f} ms'
    ultimo = len(W) - 1 if volta is None else volta
    quadros = [(f'início {ms(e["inicio"])}', e['inicio']), (f'pico {ms(e["pico"])}', e['pico']), (f'recuperação {ms(ultimo)}' if volta is not None else f'volta NÃO MEDIDA, fim {ms(ultimo)}', ultimo)]
    poses = deformar(m.p, m.b, m.w, W[[k for _, k in quadros]] @ s.E.inv).astype(float)
    estados = [dict(rotulo='repouso do SKL', P=m.p, vis=vis[e['pico']])] + [dict(rotulo=t, P=P, vis=vis[k]) for (t, k), P in zip(quadros, poses)]
    for x in estados:
        x['med'] = sup.medir(x['P'])
    pico = estados[2]
    if not np.allclose([pico['med'][k][face] for k in ('s1', 's2')], [e['s1'], e['s2']], rtol=FOLGA, atol=FOLGA):
        return r | dict(motivo=f'a face {face} refeita não repete os números da consulta', escolha=escolha)

    l = prancha.legibilidade(pico['P'], m.p, sup.F, pico['vis'][sub], prancha.afetadas(sup, pico['med'], face, e['tipo']))
    tex, faltas = _texturas(db, slot, s)
    patch = db.execute("select valor from meta where chave='patch'").fetchone()[0]
    origem = dict(patch=patch, wad=s.fonte, leitura=c['origem'], indice=q['indice'], versao=q['versao'], medida=q['medida'], analise=chave, anm=c['anm'], conteudo=c['conteudo'], skl=slot['skl'], skn=slot['skn'], rig=s.rig, malha=s.malha,
                  textura=s.reais.get(e['submalha'], {}).get('conteudo_da_textura'), fps=fps, quadros=len(W), ciclo=c['ciclo'], composicao=c['composicao'])
    linhas = [f'{r["id"]} {slot.get("nome") or ""} | {c["clipe"]} | {e["regiao"]} {e["lado"]} | {e["tipo"]} | face {face}',
              f's1 {e["s1"]:.3f}, s2 {e["s2"]:.3f}, área {e["area"]:.3f} do repouso | pedaço de {e["area_m2"] * 1e4:.2f} cm2 | dura {e["duracao_ms"]:.0f} ms, {len(W)} quadros a {fps:g} por segundo',
              f'osso {e["osso"]} | pesos na face: ' + ', '.join(f'{k} {p:.2f}' for k, p in (e.get('pesos') or {}).items()),
              f'no jogo: {l["nota"]}, {l["px_visiveis_de_frente"]:.1f} px de frente ({l["px_sem_oclusao_de_frente"]:.1f} sem oclusão), {l["px_visiveis_no_melhor_rumo"]:.1f} px no melhor rumo ({l["melhor_rumo_graus"]} graus)',
              f'a mais forte de {len(pele)} ocorrências de pele em {len(usados)} clipe(s) do recorte',
              f'patch {patch.split("+")[0]} | {q["medida"]} | análise {e["id"]} | ANM {c["anm"]} | conteúdo {c["conteudo"]}',
              'medida local: não aprova nem reprova']
    d = prancha.desenhar(saida, m=m, sup=sup, tex=tex, tamanhos=[s.fichas.get(n, {}).get('tamanho') for n in m.nomes], estados=estados, face=face, tipo=e['tipo'], linhas=linhas,
                         contra='acervo: esta prancha tem só a versão da Riot')

    duvidas = ['região vem do nome do osso e dos pesos: é inferência']
    if e.get('candidato'):
        duvidas.append('ocorrência candidata: um quadro só, no nível do ruído ou constante no clipe')
    if volta is None:
        duvidas.append('a ocorrência acaba sem volta medida ao repouso: a última coluna é o fim do clipe')
    if c['composicao'] != 'inteiro':
        duvidas.append(f'clipe {c["composicao"]}: medido sozinho, sem o que toca por baixo')
    if faltas:
        duvidas.append(f'cinza, sem textura de cor em {len(faltas)} submalhas: ' + '; '.join(f'{k}, {v}' for k, v in list(faltas.items())[:4]))
    return r | dict(estado='desenhada', caminho=d['caminho'], evento=dict(clipe=c['clipe']) | {k: e.get(k) for k in CAMPOS} | dict(no_jogo={k: l[k] for k in ('nota', 'px_visiveis_de_frente', 'px_visiveis_no_melhor_rumo', 'melhor_rumo_graus')}),
                    origem=origem, escolha=escolha, imagem={k: d[k] for k in ('sha256', 'largura', 'altura', 'faces_no_contorno', 'casa_do_xadrez_texels')}, incertezas=duvidas + s.lacunas + d['limites'])
