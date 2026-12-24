"""Ranking novo do catálogo: restrições na mesma peça e ação, pontos por objetivo e diversidade. Só contas, sem banco nem cliente."""
from collections import defaultdict

# Escala de cada campo: (P95 - P5) / 3,29, como em catalogo.ESCALAS. Patch 16.24.8469498.
# Repouso: 18.874 peças de assinatura distinta. Movimento: cadeias em corre. Efeitos: vfx_sistemas.
# Material é sim ou não por submalha e cor já vem de 0 a 1.
OBJETIVOS = dict(
    proporcao=dict(comp=.481, espessura=.14, diametro_base=.124, diametro_meio=.126, diametro_ponta=.158, afilamento=1.21, fracao_vertices=.0333),
    topologia=dict(vertices=344, triangulos=454, vertices_dominantes=282, pecas=3.04, peso_medio=.259),
    rigging=dict(gomos=2.13, razao_corda=.304, espacamento_cv=.152, curvatura_graus=101),
    material=dict(mat_emissivo=1, mat_fresnel=1, mat_matcap=1, mat_animado=1),
    cor=dict(r=1, g=1, b=1),
    movimento=dict(amp_ponta=21.43, ponta_vel=1.64, freq_hz=.684, onda=.304, propria=.178, torcao=9.38, dobra=35.7, estica=.121),
    interacao=dict(propria=.178, segue_corr=.272, base_giro=79.8, leva_raiz=1.5, oposicao_giro=1),
    sincronizacao=dict(atraso_gomo_ms=185.71, segue_ms=156.85, persiste_ms=151.98, leva_raiz_ms=142, leva_meio_ms=142, leva_ponta_ms=142),
    vfx=dict(desenham=5.78, emissores=6.08, malhas=2.13, dura_s=3.56, visivel_s=2.82))
# Campos em que mais sinal ajuda a enxergar a referência. Sinal grande não é qualidade. Cor não tem.
SINAIS = dict(proporcao='comp espessura', topologia='triangulos vertices_dominantes', rigging='gomos', cor='',
              material='mat_emissivo mat_fresnel mat_matcap mat_animado', movimento='amp_ponta ponta_vel onda',
              interacao='propria base_giro oposicao_giro', sincronizacao='atraso_gomo_ms persiste_ms segue_ms',
              vfx='desenham malhas dura_s')
APELIDOS = dict(estrutura='rigging', forma='proporcao', visual='cor', tempo='sincronizacao')
# O acervo de movimento mede as mesmas ideias em outra unidade. Vale só quando falta o campo da base, com escala própria, e nunca soma com ele.
# Excursão e velocidade em comprimentos da peça: 21,43° na ponta é um arco de 0,374 comprimento.
EQUIVALE = dict(amp_ponta=('amplitude', .374), ponta_vel=('vel95', 1.64), torcao=('torcao', 9.38), segue_ms=('atraso_ms', 156.85),
                segue_corr=('atraso_corr', .272), persiste_ms=('recupera_ms', 151.98))
# Sem objetivo valem só as medidas de repouso, que cobrem todos os slots. Movimento e visibilidade existem onde alguém
# já indexou uma ação, e contar isso premiaria os IDs mais estudados.
GERAL = ('proporcao', 'topologia', 'rigging')
# O que um efeito traz do evento de clipe.
EFEITO = dict(sincronizacao='evento_clipe evento_delta_ms', interacao='evento_osso')
POR_ACAO = ('movimento', 'interacao', 'sincronizacao')

# Não mudam com o clipe. Podem vir do repouso da mesma peça.
ESTATICOS = frozenset(k for o in ('proporcao', 'topologia', 'rigging', 'material', 'cor') for k in OBJETIVOS[o]) | {
    'crescimento_z', 'deslocamento_dorsal', 'localizacao', 'ancora', 'hierarquia', 'assinatura', 'submalhas'}
# O que precisa ter sido medido para negar um comportamento. Fora daqui o indício vem do nome.
MEDIDO_POR = dict(ondulacao='onda atraso_gomo_ms', movimento_organico='onda atraso_gomo_ms amp_ponta', oscilacao='freq_hz amp_ponta',
                  inercia='segue_ms', torcao='torcao', elasticidade='estica', independente='propria', follow_through='persiste_ms',
                  sobreposicao='atraso_gomo_ms', secundario='amp_ponta', segmentado='gomos', distorcao='distorce', dissolucao='erosao',
                  queda='freada', squash_stretch='minimo maximo')
# O que diz se a peça está em cena num clipe.
CENA = ('visibilidade', 'extensao_min', 'extensao_max', 'fracao_retraida')
RETRAIDA = .1               # mesmo corte de catalogo_partes: abaixo de 10% do comprimento de repouso, a cadeia está recolhida
GRUPOS = ('candidatos', 'aproximacoes', 'incertos', 'so_vfx')


def objetivo_de(pedido, acao, comportamento, implementacao, termos=()):
    """O objetivo pedido manda. Sem pedido, sai dos filtros e a resposta diz que foi inferido."""
    if pedido:
        usado = APELIDOS.get(pedido, pedido)
        if usado not in OBJETIVOS and usado != 'geral':
            raise ValueError('objetivo deve ser um de: ' + ', '.join(['geral', *OBJETIVOS, *APELIDOS]))
        return dict(usado=usado, pedido=pedido, origem='pedido')
    usado = ('vfx' if 'vfx' in {*implementacao, *termos} else 'material' if 'material' in implementacao else
             'movimento' if acao or set(comportamento) - {'visivel', 'segmentado', 'flutuante', 'distorcao', 'dissolucao',
                                                          'transformacao', 'materializacao', 'desmaterializacao'} else 'geral')
    return dict(usado=usado, pedido=None, origem='inferido dos filtros' if usado != 'geral' else 'padrão')


def presenca(m):
    """-> (estado, detalhe). O grafo ligar a submalha não basta: há peça que fica ligada e encolhida a milímetros.

    mostrada: ligada em algum quadro e nunca recolhida. parcial: recolhida em quadros que a medida não diz quais.
    oculta e encolhida: nenhum quadro a mostra. desconhecida: falta o grafo ou o comprimento em cena."""
    vis = (m.get('visibilidade') or {}).get('fracao')
    menor, maior, retraida = (m.get(k) for k in ('extensao_min', 'extensao_max', 'fracao_retraida'))
    if vis == 0:
        return 'oculta', 'oculta pelo grafo'
    if retraida == 1 or maior is not None and maior < RETRAIDA:
        return 'encolhida', 'encolhida a ' + (f'{maior:.1%}' if maior is not None else 'menos de 10%') + ' do repouso'
    if (m.get('sem_curva') or '').startswith('gomo abaixo'):
        return 'desconhecida', 'com gomo colapsado neste clipe, sem comprimento medido'
    if retraida or menor is not None and menor < RETRAIDA:
        return 'parcial', 'recolhida em ' + (f'{retraida:.0%}' if retraida else 'parte') + ' do clipe, sem saber em quais quadros'
    if vis is None:
        return 'desconhecida', 'visibilidade não medida neste clipe'
    if menor is None and retraida is None:
        return 'desconhecida', f'ligada no grafo em {vis:.0%} do clipe, comprimento em cena não medido'
    return 'mostrada', f'visível em {vis:.0%} do clipe'


def sem_cena(leituras):
    """Motivo para duvidar de uma peça que nenhum clipe medido mostra. None sem medida contrária: não medir não pesa contra."""
    cenas = [(presenca(m), m.get('folha') or m.get('acao') or m.get('categoria') or 'clipe sem nome') for m in leituras]
    contra = {clipe: d for (e, d), clipe in cenas if e in ('oculta', 'encolhida')}
    if not contra or any(e in ('mostrada', 'parcial') for (e, _), _ in cenas):
        return None
    sem = sum(e == 'desconhecida' for (e, _), _ in cenas)
    return '; '.join(f'{d} em {c}' for c, d in sorted(contra.items())[:3]) + (f'; {sem} clipes sem medida' if sem else '') + '. Nenhum clipe medido a mostra'


def restringir(metodo, m, tags, *, local, impl, comp, fora, acao, na_acao):
    """Cada exigência sobre uma peça numa só leitura: atende, falta (não medido) ou viola (medido e contrário)."""
    r = {}

    def por(nome, estado, detalhe):
        r[nome] = dict(estado=estado, detalhe=detalhe)

    onde, vis = m.get('localizacao'), (m.get('visibilidade') or {}).get('fracao')
    osso, efeito = metodo == 'esqueleto', metodo == 'vfx'
    if impl:
        por('implementacao', 'atende' if impl == {metodo} else 'viola', metodo)
    if local:
        if local == {onde}:
            por('localizacao', 'atende', onde)
        elif not onde or onde == 'indeterminada':
            por('localizacao', 'falta', 'âncora fora do corpo reconhecido' if onde else 'sem localização medida')
        else:
            por('localizacao', 'viola', onde)
    if proibidas := sorted((fora - {'visivel'}) & tags):
        por('excluir', 'viola', ', '.join(proibidas))
    if acao:
        por('acao', 'atende' if na_acao else 'falta', m.get('folha') or m.get('acao') or m.get('categoria') or 'evento do efeito' if na_acao
            else 'sem evento registrado na ação' if efeito else 'peça sem medida nesta ação')
    ver = not efeito and (bool(acao) or 'visivel' in comp)
    if osso and m.get('vertices') == 0:
        por('malha', 'viola' if ver else 'falta', 'nenhum vértice preso aos ossos')
    if efeito and 'visivel' in comp:
        por('visivel', 'falta', 'o efeito não tem visibilidade medida')
    cena, detalhe = presenca(m)
    if 'visivel' in fora:
        por('visivel', 'atende' if cena in ('oculta', 'encolhida') else 'viola' if cena == 'mostrada' else 'falta', detalhe)
    elif ver:
        por('visivel', 'atende' if cena == 'mostrada' else 'viola' if cena in ('oculta', 'encolhida') else 'falta', detalhe)
    if acao and not efeito:
        amp, mov = m.get('amp_ponta'), m.get('mov') or {}
        if amp is None and mov.get('estado') in ('medida', 'imovel'):
            # Na régua do acervo, 1° é um arco de 0,0175 comprimento da peça. Gira ou se desloca: qualquer um basta.
            giro, vai = mov.get('giro') or 0, mov.get('amplitude') or 0
            por('movimento', 'atende' if max(giro, vai/.01745) >= 1 else 'viola', f'ossos giram até {giro:.3g}° e a ponta percorre {vai:.3g} do comprimento')
        elif not na_acao or amp is None:
            por('movimento', 'falta', m.get('sem_curva') or dict(sem_trilha='o clipe não anima esta peça', encolhida='peça encolhida no clipe').get(mov.get('estado'))
                or 'movimento da peça não medido')
        elif amp < 1:
            por('movimento', 'viola', f'ponta varia {amp:.2g}°, abaixo de 1°')
        elif cena in ('encolhida', 'parcial'):
            por('movimento', 'falta', detalhe)
        else:
            por('movimento', 'atende', f'ponta varia {amp:.3g}°')
    for k in sorted(comp - {'visivel'}):
        ausentes = [c for c in MEDIDO_POR.get(k, '').split() if m.get(c) is None]
        por(k, 'atende' if k in tags else 'falta' if ausentes else 'viola',
            'medido na mesma leitura' if k in tags else 'sem ' + ', '.join(ausentes) if ausentes else 'medida abaixo do limite'
            if k in MEDIDO_POR else 'nome sem esse indício')
    return r


def pontuar(nome, metodo, m, motivos, termos, restricoes, objetivo, exige_ver):
    """Média simples de parcelas de 0 a 1. Pesos iguais porque não há julgamentos independentes para calibrar outros."""
    p = {}

    def por(k, valor, motivo):
        p[k] = dict(valor=round(valor, 4), motivo=motivo)

    if termos:
        diretos, nominais = set(motivos['diretos']), set(motivos['nominais'])
        pelo_nome = diretos & nominais
        por('correspondencia', (len(pelo_nome) + .5*(len(termos) - len(pelo_nome) - len(motivos['fragmentos'])) + .25*len(motivos['fragmentos'])) / len(termos),
            motivos['analogia'] or ('nome do arquivo' if pelo_nome == set(termos) else 'faceta calculada ou fragmento'))
    if restricoes:
        ok = sum(x['estado'] == 'atende' for x in restricoes.values())
        por('restricoes', ok/len(restricoes), f'{ok} de {len(restricoes)} confirmadas na mesma peça')
    campos = {k: OBJETIVOS[o][k] for o in (GERAL if objetivo == 'geral' else (objetivo,)) for k in OBJETIVOS[o]}
    fortes = ' '.join(SINAIS[o] for o in (GERAL if objetivo == 'geral' else (objetivo,))).split()
    if metodo == 'vfx' and objetivo not in ('cor', 'material'):
        campos = dict.fromkeys(EFEITO[objetivo].split()) if objetivo in EFEITO else OBJETIVOS['vfx']
        fortes = [] if objetivo in EFEITO else SINAIS['vfx'].split()
    lidos, mov = {}, m.get('mov') or {}
    for k, escala in campos.items():
        outro, propria = EQUIVALE.get(k, (None, None))
        if m.get(k) is not None:
            lidos[k] = m[k], escala
        elif mov.get(outro) is not None:
            lidos[k] = mov[outro], propria
    medidos = len(lidos)
    por('evidencia', medidos/len(campos), f'{medidos} de {len(campos)} medidas de {objetivo}')
    if fortes:
        sinais = [abs(v)/(abs(v) + escala) for v, escala in (lidos[k] for k in fortes if k in lidos)]
        por('sinal', sum(sinais)/len(sinais) if sinais else 0, 'magnitude relativa, sem juízo de qualidade' if sinais else 'nada medido')
    if metodo == 'esqueleto':
        cena, detalhe = presenca(m)
        if m.get('vertices') == 0:
            por('presenca', 0, 'sem vértices')
        elif cena in ('oculta', 'encolhida'):
            por('presenca', 0, detalhe)
        elif exige_ver:
            por('presenca', m['visibilidade']['fracao'] if cena == 'mostrada' else 0, detalhe)
        elif cena == 'desconhecida' and nome.lower().startswith('vfx'):
            # Os ossos VFX_ do Sylas ficam ocultos fora das magias. O prefixo só pesa contra, e só sem medida.
            por('presenca', .5, 'não medida, osso com nome de efeito')
    return round(sum(x['valor'] for x in p.values())/len(p), 5), p


def classe(metodo, motivos, restricoes, quer_vfx):
    """Recusa, grupo da resposta e o que falta medir. Violação medida sempre vence."""
    if any(x['estado'] == 'viola' for x in restricoes.values()):
        return 'recusa'
    if metodo == 'vfx' and not quer_vfx:
        return 'so_vfx'
    if any(x['estado'] == 'falta' for x in restricoes.values()):
        return 'incertos'
    return 'aproximacoes' if motivos['analogia'] or motivos['fragmentos'] else 'candidatos'


def funcao(metodo, m, papel):
    if papel == 'forma_ou_invocacao':
        return 'forma ou invocação'
    if metodo == 'vfx':
        return 'efeito'
    if metodo != 'esqueleto':
        return 'superfície'
    return m.get('localizacao') or 'sem localização'


def ordem_bruta(x):
    ch, slot = x['id'].split('/')
    return -x['pontos'], x['cromo'], ch, int(slot), x['parte']


def variantes(pecas):
    """Mesmos arquivos e mesma peça contam uma vez. Fica a de melhor grupo e evidência. As outras apontam para ela em `igual_a`."""
    grupos = defaultdict(list)
    for x in pecas:
        grupos[x['mesma_peca']].append(x)
    saida = []
    for g in grupos.values():
        g.sort(key=lambda x: (GRUPOS.index(x['grupo']), ordem_bruta(x)))
        saida.append(g[0])
        for x in g[1:]:
            x['igual_a'] = g[0]
    return saida


def diversificar(pecas):
    """Uma peça por modelo e depois desconto por repetição. Recebe em ordem bruta e devolve as escolhidas em ordem final.

    A cada escolha: pontos / (1 + repetição). Repetição soma 1 por peça já escolhida do mesmo personagem,
    0,5 por outro personagem da mesma família (mesmo WAD) e 0,25 pela mesma função. São pesos escolhidos, sem calibração.
    A que perde a vaga do modelo aponta para a escolhida em `irma_de`.
    """
    modelos, filas = {}, defaultdict(list)
    for n, x in enumerate(pecas):
        if x['modelo'] in modelos:
            x['irma_de'] = modelos[x['modelo']]
        else:
            modelos[x['modelo']] = x
            filas[x['familia'], x['id'].split('/')[0], x['funcao']].append((n, x))
    # Dentro da fila a repetição é a mesma, então só a primeira de cada uma disputa.
    filas = {k: v[::-1] for k, v in filas.items()}
    fam, camp, fun = defaultdict(int), defaultdict(int), defaultdict(int)
    final = []

    def valor(k):
        f, c, u = k
        return filas[k][-1][1]['pontos'] / (1 + .5*fam[f] + .5*camp[c] + .25*fun[u])

    while filas:
        k = min(filas, key=lambda k: (-valor(k), filas[k][-1][0]))
        nota = round(valor(k), 5)
        final.append(filas[k].pop()[1])
        final[-1]['valor_diverso'] = nota
        for conta, chave in zip((fam, camp, fun), k):
            conta[chave] += 1
        if not filas[k]:
            del filas[k]
    return final


def visiveis(n, vis):
    """Quadros em que a peça aparece, refeitos da fração e das trocas. None quando as duas leituras cabem."""
    if not vis or n < 1:
        return None
    if vis['fracao'] in (0, 1):
        return list(range(n)) if vis['fracao'] else []
    trocas, opcoes = set(vis['trocas']), []
    for estado in (True, False):
        quadros = []
        for q in range(n):
            estado ^= q in trocas
            if estado:
                quadros.append(q)
        if abs(len(quadros)/n - vis['fracao']) < 1e-6:
            opcoes.append(quadros)
    return opcoes[0] if len(opcoes) == 1 else None


def instante(curva, n, quadros=None):
    """Quadro em que a ponta mais se afasta da primeira pose, entre os visíveis. A curva cobre o clipe em amostras iguais."""
    if not curva or n < 1:
        return None
    pontos = [(v, -i, round(i*(n-1)/max(1, len(curva)-1))) for i, v in enumerate(curva)]
    if quadros is not None:
        pontos = [x for x in pontos if x[2] in set(quadros)]
    return max(pontos)[2] if pontos else None
