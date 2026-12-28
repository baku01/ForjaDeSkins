"""Cobertura do acervo por conteúdo e provas de disponibilidade por propriedade.

Recebe a sessão aberta e a função de validade do catálogo. A página limita só as
linhas exibidas, preservando os denominadores de todos os slots solicitados.
"""
import json
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from . import estudo


def _em_blocos(db, sql, chaves, n=500):
    chaves = list(chaves)
    for i in range(0, len(chaves), n):
        yield from db.execute(sql.format(','.join('?' * len(chaves[i:i + n]))), chaves[i:i + n])


def linhas_validas(db, slots, modulos, vale, dominios):
    """-> ({domínio: {(ch, skin): contagens}} só das linhas que servem, {domínio: {(ch, skin): situação}} de todas)"""
    est = {(r['dominio'], r['ch'], r['skin']): r for r in db.execute('select * from idx.acervo_estado')}
    bons, situ = {d: {} for d in dominios}, {d: {} for d in dominios}
    for s in slots:
        k = s['ch'], s['skin']
        for d in dominios:
            e = est.get((d, *k))
            v = vale(d, s, e['versao'], e['quando']) if e is not None and d in modulos else None
            x = 'nao_indexado' if e is None else 'sem_adaptador' if d not in modulos else 'obsoleto' if v is False else 'falha' if e['situacao'] == 'falha' else 'sem_conferir' if v is None else 'atual'
            situ[d][k] = x
            if x in ('atual', 'sem_conferir'):
                bons[d][k] = json.loads(e['contagens'] or '{}')
    return bons, situ


def contagens(db, slots, modulos, bons, situ, dominios):
    """O que os lotes já mediram, sem linha obsoleta nem em falha. `usos` soma por slot; `unicos` conta conteúdo distinto. None é desconhecido, nunca zero."""
    por = {(s['ch'], s['skin']): s for s in slots}
    linhas = {d: dict(conferidas=n['atual'], sem_conferir=n['sem_conferir'], obsoletas=n['obsoleto'], falhas=n['falha']) for d in dominios if (n := Counter(situ[d].values()))}

    def soma(d, *caminho, so=None):
        """Soma um campo das contagens. -> (total ou None, slots que não o informam)"""
        v = []
        for k, x in bons[d].items():
            if so is None or k in so:
                for c in caminho:
                    x = x.get(c) if isinstance(x, dict) else None
                v.append(sum(y for y in x.values() if isinstance(y, (int, float))) if isinstance(x, dict) else x)
        sabidos = [y for y in v if y is not None]
        return (sum(sabidos) if sabidos else None), len(v) - len(sabidos)

    def tipos(d, *caminho, so=None):
        c = Counter()
        for k, x in bons[d].items():
            if so is None or k in so:
                for p in caminho:
                    x = x.get(p) if isinstance(x, dict) else None
                c.update({a: b for a, b in (x or {}).items() if isinstance(b, (int, float))})
        return dict(c.most_common())
    r = dict(linhas=linhas)

    # movimento: a medida é por conteúdo, esqueleto e ritmo; o mesmo ANM em vários slots é uso, não medida nova
    mov = {k: x for k, x in bons['movimento'].items() if x.get('rig') and por[k]['grafo']}
    if bons['movimento']:
        ligados, pecas = defaultdict(set), {}
        for k, x in mov.items():
            ligados[por[k]['grafo']].add(x['rig'])
            pecas[x['rig']] = (x.get('pecas') or {}).get('total')
        citados = {(c, g) for q, c in db.execute('select distinct c.grafo,a.conteudo from clipes c join anms a on a.anm=c.anm') for g in ligados.get(q, ())}
        medidas = [(c, g) for c, g in db.execute('select conteudo,rig from idx.mov_medidas where versao=?', (getattr(modulos['movimento'], 'MEDIDA', modulos['movimento'].VERSAO),)) if (c, g) in citados]
        usos = soma('movimento', 'animacoes', 'medidas')[0]
        r['medidas'] = dict(usos=usos, unicas=len(medidas), por_equivalencia=None if usos is None else usos - len(medidas), conteudos=len({c for c, _ in medidas}), criterio='conteúdo × esqueleto × ritmo')
        r['pares_peca_acao'] = dict(usos=soma('movimento', 'pares', 'total')[0], unicos=sum(pecas[g] or 0 for _, g in medidas), estados_dos_usos={k: v for k, v in tipos('movimento', 'pares').items() if k != 'total'})
        um = set({por[k]['grafo']: k for k in bons['movimento'] if por[k]['grafo']}.values())     # um slot por grafo
        r['transicoes'] = dict(usos=soma('movimento', 'transicoes')[0], unicas=soma('movimento', 'transicoes', so=um)[0], criterio='uma vez por grafo')
        r['eventos'] = dict(usos=soma('movimento', 'eventos')[0], unicos=soma('movimento', 'eventos', so=um)[0], tipos_unicos=tipos('movimento', 'eventos', so=um), criterio='uma vez por grafo')

    # forma: cada bloco é um conteúdo
    tem_bloco = defaultdict(set)
    if bons['forma']:
        usos, unicos = Counter(), defaultdict(set)
        for l in db.execute('select ch,skin,blocos from idx.forma_slots where versao=?', (modulos['forma'].VERSAO,)):
            k = l['ch'], l['skin']
            if k in bons['forma']:
                for n, v in json.loads(l['blocos'] or '{}').items():
                    v = [x for x in (v if isinstance(v, list) else [v]) if x is not None]
                    usos[n] += len(v)
                    unicos[n].update(v)
                    if v:
                        tem_bloco[n].add(k)
        for nome, n in dict(rig='rig', geometria='malha', pesos='corpo', texturas='texturas', materiais='materiais').items():
            r[nome] = dict(usos=usos[n], unicos=len(unicos[n]))

    # efeitos: a entrada é única pelo conteúdo, mesmo em BIN diferentes
    if bons['vfx']:
        ids = [l[0] for l in db.execute('select id,ch,skin from idx.acvfx_slot where versao=?', (modulos['vfx'].VERSAO,)) if (l[1], l[2]) in bons['vfx']]
        bins = {x[0] for x in _em_blocos(db, 'select distinct bin from idx.acvfx_slot_bin where slot in ({})', ids)}
        itens = {x[0]: x[1] or 0 for x in _em_blocos(db, "select distinct i.id,i.emissores from idx.acvfx_bin_item b join idx.acvfx_item i on i.id=b.item where i.tipo='sistema' and b.bin in ({})", bins)}
        r['sistemas'] = dict(usos=soma('vfx', 'contagens', 'sistemas', 'total')[0], unicos=len(itens), com_disparo=soma('vfx', 'contagens', 'sistemas', 'com_disparo')[0], disparo_desconhecido=soma('vfx', 'contagens', 'sistemas', 'sem_disparo_conhecido')[0])
        r['emissores'] = dict(usos=soma('vfx', 'contagens', 'emissores', 'total')[0], unicos=sum(itens.values()))
    r['interacoes'] = dict(encaixes_unicos=(r.get('eventos') or {}).get('tipos_unicos', {}).get('JointSnap', 0) if 'eventos' in r else None, vinculos_de_efeito=soma('vfx', 'contagens', 'vinculos', 'total')[0],
                           vinculos_no_braco=tipos('vfx', 'contagens', 'vinculos', 'no_braco') if bons['vfx'] else None, contato_entre_superficies=None)
    feitas, sem = soma('vfx', 'previas', 'sistemas_desenhados')
    r['previas'] = dict(sistemas_desenhados=feitas, slots_desconhecidos=sem + len(slots) - len(bons['vfx']))
    r['inspecoes'] = dict(feitas=None, motivo='nenhuma tabela registra que alguém olhou a imagem: prévia desenhada não é inspeção')

    # pendências: cada propriedade no seu denominador
    def dado(d, *caminho):
        com = set()
        for k, x in bons[d].items():
            for c in caminho:
                x = x.get(c) if isinstance(x, dict) else None
            if x is not None:
                com.add(k)
        return com
    malha, grafo = (lambda s: s['tem_malha']), (lambda s: s['grafo'])
    pend = {}
    for nome, d, cabe, com in (('pares_peca_acao', 'movimento', grafo, dado('movimento', 'pares')), ('transicoes', 'movimento', grafo, dado('movimento', 'transicoes')), ('eventos', 'movimento', grafo, dado('movimento', 'eventos')),
                               ('rig', 'forma', malha, tem_bloco['rig']), ('geometria', 'forma', malha, tem_bloco['malha']), ('pesos', 'forma', malha, tem_bloco['corpo']), ('texturas', 'forma', malha, tem_bloco['texturas']),
                               ('materiais', 'forma', malha, tem_bloco['materiais']), ('sistemas', 'vfx', lambda s: True, dado('vfx', 'contagens', 'sistemas')), ('previas', 'vfx', lambda s: True, dado('vfx', 'previas', 'sistemas_desenhados'))):
        alvo = [k for k, s in por.items() if cabe(s)]
        c = Counter('com_dado' if k in com else 'atual_sem_dado' if situ[d][k] in ('atual', 'sem_conferir') else situ[d][k] for k in alvo)
        pend[nome] = dict(slots=len(alvo), com_dado=c.pop('com_dado', 0), sem_conferir=sum(k in com and situ[d][k] == 'sem_conferir' for k in alvo), pendentes=sum(c.values()), por_motivo=dict(c))
    lac = Counter(f'{d}: {l}' for d in ('movimento', 'forma', 'vfx') for x in bons[d].values() for l in x.get('lacunas') or ())
    return r | dict(pendencias=pend, lacunas_em_slots=dict(lac.most_common(8)), nota='Só linhas atuais; as de `sem_conferir` entram sem prova de que a fonte é a mesma. Usos somam por slot e repetem conteúdo; únicos são os observados até aqui, não o total do jogo.')


LEGENDA = {'I': 'indexada: medida guardada e completa pelo critério da propriedade', 'i': 'indexada, incompleta: há medida guardada, mas falta parte dela',
           'D': 'sob demanda: sem medida válida guardada; a consulta calcula na hora, com o cliente no patch da base', 'X': 'indisponível: a medição falhou ou a fonte não deu valor',
           'S': 'sem suporte: nenhuma ferramenta do acervo mede ou registra isto', '?': 'desconhecida: sem linha válida e sem como calcular agora, ou linha sem este dado',
           '-': 'não aplicável: o slot não tem a parte, ou a fonte lida confirma que não há nada a medir'}
PROPRIEDADES = dict(
    proporcoes='marcos e razões do esqueleto; completa sem nenhuma razão faltando', geometria='triângulos da malha toda, sem posição inválida, mais caixa e silhueta do que aparece',
    pesos='pesos por região e por junta do que aparece', uv='densidade de UV em todas as submalhas', cores='paleta com cor em toda submalha visível e nenhuma textura faltando',
    materiais='todos os materiais ligados às submalhas lidos', encaixes='JointSnap do grafo: osso preso a outro, declarado pelo clipe', contato_entre_superficies='pele contra pele, chão ou arma',
    clipes='clipes do grafo na base; completa com todos os ANM legíveis', variantes='clipes numerados e seletores da base; incompleta se há clipe sem nome',
    transicoes='pares do grafo com tempo na base, os próprios e os herdados do grafo 0', movimento='toda animação do slot medida neste esqueleto e neste ritmo',
    efeitos='sistemas do slot; completa só com todo disparo conhecido e nenhum arquivo faltando', previa='sistemas de efeito desenhados pelo censo, entre os medidos por ele; sob demanda, ./f referencia render',
    inspecao_no_cliente='alguém olhou no jogo')


def _d(x, *caminho):
    for c in caminho:
        x = x.get(c) if isinstance(x, dict) else None
    return x


def _prova_do_bloco(tipo, x):
    """Um bloco da forma -> {propriedade: (código, motivo)}. O bloco existir não prova que a propriedade foi medida."""
    if tipo == 'rig':
        prop = {k: v for k, v in (_d(x, 'proporcoes') or {}).items() if v is not None}
        falta = any(k.startswith('proporcoes.') for k in _d(x, 'lacunas') or ())
        return dict(proporcoes=('X', 'nenhuma proporção entre marcos') if not prop or not _d(x, 'marcos') else ('i', 'faltam marcos ou razões') if falta or not any('_por_' in k for k in prop) else ('I', None))
    if tipo == 'malha':
        subs = [_d(y, 'uv', 'uv_por_metro') for y in (_d(x, 'submalhas') or {}).values()]
        com = sum(y is not None for y in subs)
        return dict(geometria=('X', 'malha sem triângulo') if not _d(x, 'total', 'triangulos') else ('i', 'posições inválidas') if _d(x, 'integridade', 'nao_finitos') else ('I', None),
                    uv=('X', 'nenhuma submalha com área de UV') if not com else ('i', 'submalha sem área de UV') if com < len(subs) else ('I', None))
    if tipo == 'corpo':
        r, j = _d(x, 'pesos', 'regioes'), _d(x, 'pesos', 'juntas')
        return dict(pesos=('X', 'nenhum osso com peso') if not _d(x, 'pesos', 'ossos_com_peso') else ('I', None) if r and j else ('i', 'sem junta reconhecida'),
                    silhueta=('I', None) if _d(x, 'caixa') and _d(x, 'silhueta') else ('i', 'sem caixa ou silhueta'))
    por = _d(x, 'submalhas') or {}
    return dict(cores=('X', 'sem cor amostrada') if not _d(x, 'cores') else ('I', None) if por and all(_d(y, 'hex') for y in por.values()) else ('i', 'submalha visível sem cor'))


def _provas_da_forma(db, modulos, bons):
    """{(ch, skin): {propriedade: (código, motivo)}} lido do conteúdo dos blocos, nas linhas que servem."""
    if not bons['forma']:
        return {}
    linhas, ids = {}, set()
    for l in db.execute('select ch,skin,blocos,lacunas from idx.forma_slots where versao=?', (modulos['forma'].VERSAO,)):
        if (k := (l['ch'], l['skin'])) in bons['forma']:
            linhas[k] = b, _ = json.loads(l['blocos'] or '{}'), json.loads(l['lacunas'] or '{}')
            ids.update(b[t] for t in ('rig', 'malha', 'corpo', 'paleta') if b.get(t) is not None)
    provas = {i: _prova_do_bloco(t, json.loads(d)) for i, t, d in _em_blocos(db, 'select id,tipo,dados from idx.forma_blocos where id in ({})', ids)}
    saida = {}
    for k, (b, falta) in linhas.items():
        r = {}
        for t, nomes in dict(rig=('proporcoes',), malha=('geometria', 'uv'), corpo=('pesos', 'silhueta'), paleta=('cores',)).items():
            r.update({n: ('X', f'{t}: não medido') for n in nomes} if b.get(t) is None else provas.get(b[t]) or {n: ('?', 'bloco ausente do índice') for n in nomes})
        silhueta = r.pop('silhueta')
        if r['geometria'][0] == 'I' and silhueta[0] != 'I':
            r['geometria'] = 'i', 'sem caixa ou silhueta do que aparece'
        falhou = lambda nome: any(x == nome or x.startswith(nome + '.') for x in falta)
        if r['cores'][0] == 'I' and falhou('textura'):
            r['cores'] = 'i', 'textura ilegível ou ausente'
        m = b.get('materiais')
        lidos = [x for x in m or () if x is not None]
        r['materiais'] = (('X', 'material não lido') if m is None or not lidos and (m or falhou('material')) else ('-', 'nenhum material ligado às submalhas') if not m
                          else ('i', 'material ilegível ou shader sem nome') if len(lidos) < len(m) or falhou('material') else ('I', None))
        saida[k] = r
    return saida


def _provas_do_grafo(db):
    """{grafo: {propriedade: (código, motivo)}} do que a base já guarda por grafo."""
    hexa = '[0-9a-f]' * 8
    r = defaultdict(dict)
    for g, atomicos, sem_anm, variantes, sem_nome in db.execute(f"""select c.grafo,sum(c.tipo='Atomic'),sum(c.tipo='Atomic' and coalesce(a.legivel,0)=0),
            sum(coalesce(c.variacao,'')<>'' or c.tipo in ('Selector','ConditionBool','ConditionFloat','SwitchInt')),sum(c.clipe glob '{hexa}') from clipes c left join anms a on a.anm=c.anm group by 1"""):
        r[g]['clipes'] = ('X', 'nenhum ANM legível') if sem_anm == atomicos else ('i', 'ANM ausente ou ilegível') if sem_anm else ('I', None)
        r[g]['variantes'] = ('i' if variantes else '?', 'clipe sem nome conhecido') if sem_nome else ('I', None) if variantes else ('-', 'nenhuma variante no grafo')
    guardadas = dict(tuple(x) for x in db.execute('select grafo,count(*) from misturas group by 1'))
    for g, ch, n, total in db.execute('select grafo,ch,n,definicoes from grafos'):
        # O grafo derivado só guarda o que difere do grafo 0: o resto dos pares está lá.
        proprias = guardadas.get(g, 0)
        ha = proprias + (guardadas.get(f'{ch}/0', 0) if n else 0)
        r[g]['transicoes'] = ('?', 'total de definições desconhecido') if total is None else ('-', 'nenhuma transição definida') if not total else ('I', None) if ha >= total else ('i', 'par sem tempo na base') if ha else ('X', 'nenhum par na base')
    return r


def disponibilidade(db, slots, modulos, bons, situ, cliente):
    """Por slot, um código por propriedade: o que está medido de verdade, não o que tem linha ou bloco. -> {(ch, skin): [(código, motivo, domínio)]}"""
    dono = dict(tuple(r) for r in db.execute('select ch,wad from campeoes'))

    @lru_cache(None)
    def tem_wad(ch):
        try:
            return cliente is None and Path(estudo.wad_catalogo(dono[ch])).is_file()
        except (KeyError, OSError, SystemExit):
            return False
    forma, grafos = _provas_da_forma(db, modulos, bons), _provas_do_grafo(db)

    def do_lote(d, k, na_hora, prova):
        """prova(contagens) só roda em linha que serve; sem ela, a situação da linha decide."""
        x = situ[d][k]
        if k in bons[d]:
            return *(prova(bons[d][k]) or ('?', 'linha sem este dado')), d
        if x in ('falha', 'sem_adaptador'):
            return 'X', x, d
        return ('D' if na_hora and tem_wad(k[0]) else '?'), x, d

    def movimento(x):
        a = _d(x, 'animacoes')
        if not isinstance(a, dict) or None in (a.get('chaves_anm'), a.get('por_ritmo'), a.get('medidas')):
            return None
        if not a['chaves_anm']:
            return '-', 'o grafo não toca animação'
        if not a['medidas']:
            return 'X', 'nenhuma animação medida'
        return ('I', None) if a['medidas'] >= a['por_ritmo'] and a.get('acessiveis') == a['chaves_anm'] and not _d(x, 'pares', 'nao_finita') else ('i', 'animação fora do WAD ou sem medida')

    def encaixes(x):
        e = _d(x, 'eventos')
        return None if not isinstance(e, dict) else ('I', None) if any('JointSnap' in n for n in e) else ('-', 'nenhum JointSnap no grafo')

    def efeitos(x):
        s = _d(x, 'contagens', 'sistemas')
        if _d(s, 'total') is None:
            return None
        if s.get('ausentes') or _d(x, 'lacunas'):
            return ('i' if s['total'] else 'X'), 'arquivo ou sistema citado ausente'
        return ('-', 'nenhum sistema no slot') if not s['total'] else ('i', 'disparo feito pelo código do jogo') if s.get('sem_disparo_conhecido') is None or s['sem_disparo_conhecido'] else ('I', None)

    def previa(s, k):
        feitos, medidos = (_d(bons['vfx'].get(k), 'previas', c) for c in ('sistemas_desenhados', 'sistemas_medidos'))
        if feitos:
            return ('I', None, 'vfx') if medidos and feitos >= medidos else ('i', 'só parte dos sistemas desenhada', 'vfx')
        return ('D' if s['tem_malha'] and tem_wad(k[0]) else '?'), 'nenhum desenho guardado', None
    saida = {}
    for s in slots:
        k = s['ch'], s['skin']
        g, malha, grafo = grafos.get(s['grafo'], {}), bool(s['tem_malha']), bool(s['grafo'])
        r = {n: do_lote('forma', k, True, lambda _, n=n: forma.get(k, {}).get(n)) if (s['skl'] if n == 'proporcoes' else malha) else ('-', 'sem esqueleto' if n == 'proporcoes' else 'sem malha', None)
             for n in ('proporcoes', 'geometria', 'pesos', 'uv', 'cores', 'materiais')}
        for n in ('clipes', 'variantes', 'transicoes'):
            r[n] = (*g.get(n, ('X', 'grafo ausente da base ou sem clipes')), None) if grafo else ('-', 'sem grafo', None)
        r['encaixes'] = do_lote('movimento', k, True, encaixes) if grafo else ('-', 'sem grafo', None)
        r['movimento'] = do_lote('movimento', k, True, movimento) if grafo and s['skl'] else ('-', 'sem grafo ou esqueleto', None)
        for n in ('encaixes', 'movimento'):
            if r[n][0] == 'D' and 'clipes' not in g:                                      # sem clipe na base não há o que calcular
                r[n] = 'X', 'grafo ausente da base ou sem clipes', 'movimento'
        r['contato_entre_superficies'] = ('S', 'não medido', None) if malha else ('-', 'sem malha', None)
        r['efeitos'] = do_lote('vfx', k, False, efeitos)                                  # sem linha, o adaptador não responde: é preciso indexar
        r['previa'], r['inspecao_no_cliente'] = previa(s, k), ('S', 'nenhum registro', None)
        saida[k] = [r[n] for n in PROPRIEDADES]
    return saida


def _mapa(mapa, situ, mostrar, cliente):
    """O mapa compacto da matriz. As linhas seguem a página; as contas são de todos os slots pedidos."""
    por, campeoes = {}, defaultdict(lambda: [[0, 0, 0] for _ in PROPRIEDADES])
    for i, n in enumerate(PROPRIEDADES):
        c, motivos, sem = Counter(), Counter(), 0
        for k, l in mapa.items():
            x, motivo, d = l[i]
            c[x] += 1
            if motivo and x != '-':
                motivos[f'{x} {motivo}'] += 1
            sem += x in 'Ii' and d is not None and situ[d][k] == 'sem_conferir'
            conta = campeoes[k[0]][i]
            conta[0] += x == 'I'
            conta[1] += x == 'i'
            conta[2] += x != '-'
        alvo = len(mapa) - c['-']
        por[n] = dict(denominador=alvo, **{x: c[x] for x in LEGENDA}, sem_conferir=sem, percentual=round(100 * c['I'] / alvo, 2) if alvo else None, motivos=dict(motivos.most_common(4)))
    usados = dict.fromkeys(k[0] for k in mostrar)
    return dict(legenda=LEGENDA, colunas=list(PROPRIEDADES), criterios=PROPRIEDADES, linhas={f'{k[0]}/{k[1]}': ''.join(x[0] for x in mapa[k]) for k in mostrar}, por_propriedade=por,
                por_campeao=dict(total=len(campeoes), mostrados=len(usados), formato='por coluna: [I, i, denominador], em todos os slots pedidos do personagem', linhas={ch: campeoes[ch] for ch in usados}),
                cliente=cliente or 'no patch da base',
                nota='`percentual` conta só I. O denominador tira os não aplicáveis. `sem_conferir` são medidas guardadas sem WAD para provar que a fonte é a mesma. Sob demanda não foi testada slot a slot.')
