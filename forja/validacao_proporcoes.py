"""As proporções de um projeto: mede cada versão em repouso, situa no acervo e diz o que falta provar.

  medir(modelos, abre)              cada modelo de uma versão. Quem mede é `proporcoes`; o que não deu para medir volta com o motivo
  situar(origens, medidos)          onde cada medida cai no acervo, por `acervo_proporcoes`. `validar` completa o acervo que faltar
  julgar(...)                       os dois itens da validação, só com o que já foi medido: o portão os refaz sem abrir malha
  leitura(...), escrever(r)         a resposta de `./f acervo proporcoes avaliar NOME`

O que bloqueia: parte que o dono mandou manter e mudou, e prova que falta (parte que perdeu a medida, partida não medida, acervo que não responde).
Mudar fora do pedido ou sair da faixa do acervo não reprova: vira UMA leitura do revisor por entrega, do pior para o menor. Percentil não é defeito.
Só biblioteca padrão ao importar: o portão roda sem numpy.
"""
import importlib
import math
import re
from pathlib import Path

from .assinaturas import digest

NOTAVEL = dict(razao=.05, graus=8.)                 # `funcional.NOTA`: o que já se nota. Aqui só escolhe o que mostrar, nunca reprova sozinho
POTENCIA = dict(m=1, m2=2, m3=3)                    # comprimento, área e volume se comparam pela mudança de comprimento equivalente
POUCAS = 20                                         # campeões com a mesma morfologia: com menos, o acervo nunca terá faixa e só o olho responde
PREFIXO = 'proporcao:'
# Região do medidor e as palavras do pedido que falam dela.
_PALAVRAS = dict(braco=r'(?<!ante)bra[çc]o', antebraco=r'antebra[çc]o', ombro=r'ombro', cotovelo=r'cotovelo', pulso=r'\bpulso|\bpunho', mao=r'\bm[ãa]os?\b|garra', dedos=r'\bdedos?\b(?! d[oe]s? p[ée])|garra',
                 coxa=r'\bcoxa', joelho=r'joelho', canela=r'canela|panturrilha', tornozelo=r'tornozelo', pe=r'\bp[ée]s?\b', dedos_pe=r'\bdedos? d[oe]s? p[ée]|\bp[ée]s?\b',
                 cabeca=r'cabe[çc]a|cr[âa]nio|\brosto', pescoco=r'pesco[çc]o', torax=r't[óo]rax|\bpeito|tronco|torso', cintura=r'cintura|barriga|tronco|torso', quadril=r'quadril|\bbacia', dorso=r'\bdorso|costas|lombo|tronco', tronco=r'tronco|torso|coluna')
_GRUPOS = {r'\bbra[çc]os?\b': ('antebraco', 'ombro', 'cotovelo'), r'\bpernas?\b': ('coxa', 'canela', 'joelho', 'tornozelo'), r'\bm[ãa]os?\b': ('dedos', 'pulso')}
_MANTER = re.compile(r'\bn[ãa]o (mex|mud|alter|toqu|troqu)\w*|\bsem (mex|mud|alter|toc|troc)\w*|\b(preserv\w*|mantenha\w*|manter|mant[ée]m|conserv\w*)\b', re.I)
NOMES = dict(mao='mão', pe='pé', dedos_pe='dedos do pé', cabeca='cabeça', torax='tórax', antebraco='antebraço', braco='braço', pescoco='pescoço')
LADOS = {'e': 'esquerdo', 'd': 'direito'}
FEMININO = {'mao', 'coxa', 'canela'}


# ------------------------------------------------------------------ medir
def visiveis(skn, bin_):
    """Submalhas que aparecem no começo, pelo BIN. None: sem BIN, conta a malha toda."""
    from . import formatos as fm
    if bin_ is None:
        return None
    for e in fm.Bin(bin_).entradas:
        if (m := fm.campo(e, 'skinMeshProperties')) is not None:
            some = {fm.H(x) for x in re.split(r'[,\s]+', fm.valor(m, 'initialSubmeshToHide') or '') if x}
            return [s[0] for s in fm.ler_skn(skn)['subs'] if fm.H(s[0]) not in some]
    return None


def _um(x, abre, espera):
    r = dict(arquivos={}, visiveis=None, medidas={}, lacunas={}, versao=None, erro=None)
    try:
        P = importlib.import_module('.proporcoes', __package__)
        dados = {}
        for papel in ('skl', 'skn', 'bin'):
            f = Path(abre(x[papel])) if x.get(papel) else None
            if f is None or papel == 'bin' and not f.is_file():
                continue
            dados[papel], r['arquivos'][x[papel]] = f.read_bytes(), digest(f).hex()[:16]
            if espera is not None and espera.get(x[papel]) != r['arquivos'][x[papel]]:
                raise ValueError(f'{x[papel]} não é mais o desta versão')
        if falta := {'skl', 'skn'} - dados.keys():
            raise ValueError(f'skin.toml sem {" e ".join(sorted(falta))}')
        r['visiveis'] = visiveis(dados['skn'], dados.get('bin'))
        if r['visiveis'] == []:
            raise ValueError('o BIN esconde todas as submalhas no começo')
        m = P.medir(dados['skl'], dados['skn'], r['visiveis'])
        r.update(versao=str(P.VERSAO), lacunas={k: str(v) for k, v in m['lacunas'].items()})
        for k, v in m['medidas'].items():
            if isinstance(v, bool) or not math.isfinite(v):
                r['lacunas'].setdefault(k, 'sem valor finito')
            else:
                r['medidas'][k] = float(v)
        if not r['medidas']:
            raise ValueError('nenhuma medida: ' + next(iter(r['lacunas'].values()), 'sem motivo'))
    except (Exception, SystemExit) as e:                    # malha estranha ou módulo ausente: a falta aparece no item, e nada mais para
        r.update(medidas={}, erro=f'{type(e).__name__}: {str(e)[:200]}')
    return r


def medir(modelos, abre, espera=None):
    """{modelo: medida} de uma versão. `modelos`: {nome: {skl, skn, bin}}; `abre(rel)`: o arquivo; `espera`: {rel: hash} que ela precisa ter."""
    return {m: _um(x, abre, espera) for m, x in modelos.items() if x.get('skn')}


def campos():
    """{id: [região, lado, unidade]}, para o portão ler o laudo sem o medidor."""
    try:
        return {k: [c['regiao'], c.get('lado') or '', c['unidade']] for k, c in importlib.import_module('.proporcoes', __package__).CAMPOS.items()}
    except (ImportError, AttributeError):
        return {}


def origens(registros):
    """{modelo: 'zed/13'} do que o catálogo provou ser a partida de cada modelo."""
    return {r['papel'].partition(':')[2] or 'principal': r['id'] for r in registros or [] if str(r.get('papel', '')).startswith('partida')}


def _mudou_demais(t):
    """Mudou mais do que a Riot muda entre skins do mesmo campeão, e dá para notar. A faixa de todos os campeões não vê isso: um pé 48 % mais largo que o do original cabe nela."""
    return bool(t and t['fora'] and abs(t['mudou']) >= 100 * NOTAVEL['razao'])


def _troca(k, t):
    return f'{k} {t["mudou"]:+.0f}% contra o original; entre skins do mesmo campeão a Riot vai de {t["faixa"][0]:+.0f} a {t["faixa"][1]:+.0f}%'


def situar(de, medidos, completa=False):
    """{modelo: avaliação}, sem o que está dentro da faixa. Sem acervo, `erro` diz por quê.

    `completa`: se a base ainda não serve, mede antes todas as skins do jogo: um minuto e meio, uma vez por máquina, patch e versão do medidor."""
    r = {}
    for m, x in medidos.items():
        if x['erro'] or m not in de:
            r[m] = dict(erro=x['erro'] or 'modelo sem slot no catálogo', base={}, medidas={}, destaques=[])
            continue
        try:
            y = importlib.import_module('.acervo_proporcoes', __package__).comparar(de[m], x['medidas'], x['lacunas'])
            r[m] = dict(erro=None, origem=de[m], base=y['base'], destaques=y['destaques'], avisos=y['avisos'],
                        medidas={k: {c: v.get(c) for c in ('estado', 'motivo', 'percentil', 'desvios', 'lado_da_faixa', 'ja_na_origem')} | (dict(troca=t) if _mudou_demais(t := v.get('troca')) else {})
                                 for k, v in y['medidas'].items() if v['estado'] != 'dentro' or _mudou_demais(v.get('troca'))})
        except (Exception, SystemExit) as e:
            r[m] = dict(erro=f'{type(e).__name__}: {str(e)[:200]}', base={}, medidas={}, destaques=[])
    if completa and any(y['base'].get('impedimento') and (y['base'].get('familias_do_jogo') or 0) >= POUCAS for y in r.values()):
        print('medindo as proporções de todas as skins do jogo: um minuto e meio, uma vez só', flush=True)
        try:
            importlib.import_module('.acervo_proporcoes', __package__).indexar()
        except (Exception, SystemExit) as e:                # partida em curso, jogo de outro patch, disco cheio: a prova fica sem régua, e o item diz
            print('  não deu:', e, flush=True)
            return r
        return situar(de, medidos)
    return r


# ------------------------------------------------------------------ comparar
def parte(c):
    return c[0] + ('/' + c[1] if c[1] else '')


def nome(p):
    regiao, _, lado = p.partition('/')
    n = NOMES.get(regiao, regiao)
    return n + (' ' + (LADOS[lado][:-1] + 'a' if regiao in FEMININO else LADOS[lado]) if lado in LADOS else '')


def mudancas(antes, agora, C):
    """[(vezes o que se nota, id, diferença por escrito)] do que as duas versões têm, do maior ao menor."""
    r = []
    for k in antes.keys() & agora.keys() & C.keys():
        a, b, u = antes[k], agora[k], C[k][2]
        if u == 'graus':
            d = abs(b - a) / NOTAVEL['graus']
            texto = f'{b - a:+.0f} graus'
        elif a > 0 and b > 0:
            d = abs(math.expm1(math.log(b / a) / POTENCIA.get(u, 1))) / NOTAVEL['razao']
            texto = f'{100 * (b / a - 1):+.0f}%'
        else:
            d, texto = (0. if a == b else 99.), f'de {a:.3g} para {b:.3g}'
        r.append((d, k, texto))
    return sorted(r, key=lambda x: (-x[0], x[1]))


def _propria(k, C):
    """A medida é só desta parte? `alcance` e `envergadura` somam o braço à mão, e razão muda quando a outra parte muda."""
    return C[k][2] != 'razao' and C[k][0] in k


def citadas(fala):
    """-> (regiões que o pedido manda mexer, regiões que manda manter), trecho a trecho."""
    muda, fica = set(), set()
    for t in re.split(r'[.;,!?\n]|\bmas\b|\bpor[ée]m\b|(?=\bsem (?:mex|mud|alter|toc|troc))', str(fala), flags=re.I):
        achou = {r for r, p in _PALAVRAS.items() if re.search(p, t, re.I)} | {r for p, L in _GRUPOS.items() if re.search(p, t, re.I) for r in L}
        (fica if _MANTER.search(t) else muda).update(achou)
    return muda, fica - muda


def _mexidos(mapa, partidas, agora, arquivos):
    """Modelos em que a forma em repouso pode ter mudado: pelos hashes da malha e do esqueleto, e pelo que aparece."""
    mudou = {a['arquivo'] for a in arquivos}
    vis = lambda x: x and x.get('visiveis') and sorted(x['visiveis'])
    return [m for m, x in mapa.items() if x.get('skn') and ({x['skn'], x.get('skl')} & mudou or any(m in (q.get('proporcoes') or {}) and vis(q['proporcoes'][m]) != vis(agora.get(m)) for q in partidas))]


# ------------------------------------------------------------------ julgar
def _estado(faltas, violou, ver, bom, nada):
    """O pior primeiro. Número que existe, o revisor fecha olhando; número que falta, não."""
    if violou:
        return 'reprovado', 'tecnica', violou
    if faltas:
        return 'inconclusivo', 'tecnica', faltas
    if ver:
        return 'inconclusivo', 'revisao', ver
    return ('nao_aplicavel', 'tecnica', [nada]) if nada else ('aprovado', 'tecnica', [bom])


def _frase(L):
    return L[0] + (f' (e mais {len(L) - 1}: {"; ".join(x.partition(":")[0] for x in L[1:4])}{"..." if len(L) > 4 else ""})' if len(L) > 1 else '')


def julgar(planos, partidas, aprovados, laudo, arquivos, aceitas, faz):
    """-> os itens `proporcao` de regressão (contra partida e aprovadas) e de qualidade (contra o acervo). `laudo`: o que `validar` mediu; `faz`: `integral._item`."""
    mapa, laudo = planos[0]['dependencias'], laudo or {}
    C, agora, original, acervo = (laudo.get(k) or {} for k in ('campos', 'exportacao', 'original', 'avaliacao'))
    formas = [z for z in planos if z['tipo'] == 'forma']
    pedidos = [m if ':' in m else 'principal:' + m for z in planos for k in z['criterios'] if k['medida'].startswith(PREFIXO) for m in [k['medida'].removeprefix(PREFIXO)]]
    falas = [citadas(z['fala']) for z in planos]
    muda, fica = set().union(*(a for z, (a, _) in zip(planos, falas) if z['tipo'] == 'forma')), set().union(*(b for _, b in falas))
    fica -= muda
    mexidos = _mexidos(mapa, partidas, agora, arquivos)
    olha = list(dict.fromkeys([*mexidos, *(['principal'] if muda and 'principal' in mapa else []), *(m.partition(':')[0] for m in pedidos)]))
    escrito = {a['medida'].removeprefix(PREFIXO).removeprefix('principal:') for a in aceitas if a['medida'].startswith(PREFIXO)}
    onde = lambda m, p: nome(p) if m == 'principal' else f'{m}, {nome(p)}'
    alvo = lambda m, p: p if m == 'principal' else f'{m}:{p}'
    violou, faltas, ver, sem_acervo, longe, avisos, numeros = [], [], [], [], [], [], {}
    bases = [('partida', q.get('proporcoes')) for q in partidas] + [('versão aprovada em ' + a['id'], a['proporcoes']) for a in aprovados if a.get('proporcoes')]
    for m in olha:
        x, nesta = agora.get(m) or dict(erro='não medida nesta validação', medidas={}, lacunas={}), {}
        if x['erro']:
            faltas.append(f'{m}: versão nova sem medida, {x["erro"]}')
            continue
        do_criterio = {C[k.partition(':')[2]][0] for k in pedidos if k.partition(':')[0] == m and k.partition(':')[2] in C}
        for rotulo, base in bases:
            b = (base or {}).get(m)
            if m in mexidos and (not b or b['erro']):
                faltas.append(f'{m}: a {rotulo} não foi medida antes da edição' + (f' ({b["erro"]})' if b else '') + '. Repita a investigação a partir dela')
                continue
            if not b:
                continue
            tinha, tem = ({parte(C[k]) for k in y['medidas'] if k in C} for y in (b, x))
            for p in sorted(tinha - tem):
                k = next(k for k in b['medidas'] if k in C and parte(C[k]) == p)
                nesta[p] = 99.
                (avisos if alvo(m, p) in escrito else faltas).append(f'{onde(m, p)}: sem nenhuma medida agora, e a {rotulo} tinha. {x["lacunas"].get(k) or "Sem motivo do medidor"}'
                                                                    + ('. Aceito por escrito' if alvo(m, p) in escrito else f'. Se saiu de propósito: --aceita {PREFIXO}{alvo(m, p)}'))
            for d, k, texto in mudancas(b['medidas'], x['medidas'], C):
                p, r = parte(C[k]), C[k][0]
                if d < 1:
                    break
                numeros.setdefault(f'{m}:{k}', dict(contra=rotulo, mudou=texto))
                if not _propria(k, C):
                    continue
                if p not in nesta:
                    linha = f'{onde(m, p)}: {k} mudou {texto} desde a {rotulo}'
                    if r in fica:
                        violou.append(linha + ', e o dono pediu para não mexer ali')
                    elif not (formas and (r in muda or not muda) or r in do_criterio):
                        ver.append((d, linha + ', fora do que foi pedido. Confira se foi de propósito'))
                nesta[p] = max(nesta.get(p, 0), d)
        # contra o acervo: só as partes que mudaram ou que o pedido cita
        y, partes = acervo.get(m) or dict(erro='não consultado nesta validação', base={}, medidas={}, destaques=[]), {parte(c) for c in C.values()}
        pertinentes = {p for p in partes if p in nesta or p.partition('/')[0] in do_criterio or formas and p.partition('/')[0] in muda}
        if not pertinentes:
            continue
        if not y['erro'] and (impede := y['base'].get('impedimento')):
            if (y['base'].get('familias_do_jogo') or 0) < POUCAS:
                longe.append((0, f'{m}: {impede}, e o jogo não tem corpos parecidos que bastem. Compare com o original'))
            else:
                sem_acervo.append(f'{m}: {impede}. Rode ./f acervo proporcoes indexar')
            continue
        if y['erro']:
            sem_acervo.append(f'{m}: acervo de proporções não respondeu, {y["erro"]}')
            continue
        alertas = {k: v for k, v in y['medidas'].items() if k in C and v['estado'] == 'alerta'}
        for p in sorted(pertinentes):
            K = [k for k in C if parte(C[k]) == p]
            fora = sorted((k for k in K if k in alertas and (not alertas[k]['ja_na_origem'] or p.partition('/')[0] in muda)), key=lambda k: -abs(alertas[k]['desvios'] or 0))
            demais = sorted((k for k in K if 'troca' in y['medidas'].get(k, {}) and _propria(k, C)), key=lambda k: -abs(y['medidas'][k]['troca']['mudou']))
            if demais:
                longe.append((abs(y['medidas'][demais[0]]['troca']['mudou']) / 10, f'{onde(m, p)}: {_troca(demais[0], y["medidas"][demais[0]]["troca"])}. Confira ao lado do original'))
            elif fora:
                a = alertas[fora[0]]
                longe.append((abs(a['desvios'] or 0), f'{onde(m, p)}: {fora[0]} {a["lado_da_faixa"] or "fora"} da faixa de corpos parecidos (percentil {a["percentil"]:g}). Confira ao lado do original'))
            elif not any(k in x['medidas'] for k in K):
                if p.partition('/')[0] in muda | do_criterio and p not in nesta:
                    longe.append((0, f'{onde(m, p)}: nenhuma versão tem medida desta parte do pedido. {next((x["lacunas"][k] for k in K if k in x["lacunas"]), "")}'))
            elif all(y['medidas'].get(k, {}).get('estado') in ('inconclusivo', 'ausente') for k in K):
                longe.append((0, f'{onde(m, p)}: medida sem faixa no acervo. {next((y["medidas"][k]["motivo"] for k in K if k in x["medidas"]), "")}. Compare com o original'))
        if resto := sorted({parte(C[k]) for k, v in alertas.items()} - pertinentes):
            avisos.append(f'{m}: fora da faixa do acervo e fora deste pedido: {", ".join(map(nome, resto[:4]))}{"..." if len(resto) > 4 else ""}')
    nada = '' if olha else 'malha, esqueleto e o que aparece no começo iguais aos da partida'
    textos = lambda L: [t for _, t in sorted(L, key=lambda x: -x[0])]
    metodo = 'comprimentos, seções e razões de cada parte em repouso'
    limites = 'não vê pose, nível nem escala do jogo. Mudar mais que 5% só decide o que mostrar'
    r = []
    for prova, (s, fase, L), como in (('regressao', _estado(faltas, violou, textos(ver), 'nenhuma parte mudou fora do pedido', nada), 'contra a partida e as versões aprovadas'),
                                      ('qualidade', _estado(sem_acervo + (faltas if any('versão nova' in f for f in faltas) else []), [], textos(longe), 'partes do pedido e partes mudadas dentro da faixa do acervo', nada), 'contra corpos parecidos do acervo')):
        r.append(faz(prova, 'proporcao', '', s, _frase(L), fase=fase, dimensao='geometria', metodo=f'{metodo}, {como}', limites=limites,
                     evidencia=dict(lista=L[:20], modelos=olha, **(dict(mudou=dict(list(numeros.items())[:60]), avisos=avisos[:6]) if prova == 'regressao' else dict(acervo={m: y.get('base') for m, y in acervo.items() if m in olha})))))
    return r


# ------------------------------------------------------------------ resposta curta de `avaliar`
def leitura(projeto, versao, medidos, partida, original, acervo, C, provisoria=False):
    """Uma linha por parte, da pior à que está em ordem, com o que conferir. Não decide nada."""
    P = []
    for m, x in medidos.items():
        y = acervo.get(m) or {}
        por = {}
        for k, c in C.items():
            por.setdefault(parte(c), []).append(k)
        contra = {r: {k: (d, t) for d, k, t in mudancas(b[m]['medidas'], x['medidas'], C)} for r, b in (('partida', partida), ('original', original)) if b and m in b and not b[m]['erro']}
        for p, K in por.items():
            A = {k: v for k, v in (y.get('medidas') or {}).items() if k in K}
            alerta = sorted((k for k, v in A.items() if v['estado'] == 'alerta'), key=lambda k: (A[k]['ja_na_origem'], -abs(A[k]['desvios'] or 0)))
            base = 'partida' if 'partida' in contra else 'original'
            maior = max(((contra[base][k][0], k) for k in K if k in contra.get(base, {})), default=(0, None))
            tinha = any(k in b[m]['medidas'] for b in (partida, original) if b and m in b for k in K)
            tem = [k for k in K if k in x['medidas']]
            sem_faixa = bool(tem) and all(A.get(k, {}).get('estado') in ('inconclusivo', 'ausente') for k in tem) or bool(tem and (y.get('erro') or not y))
            demais = sorted((k for k in A if 'troca' in A[k] and _propria(k, C)), key=lambda k: -abs(A[k]['troca']['mudou']))
            estado = 'sem medida' if not tem and tinha else 'ausente' if not tem else 'conferir' if demais or [k for k in alerta if not A[k]['ja_na_origem']] else 'sem faixa' if sem_faixa else 'já no original' if alerta else 'em ordem'
            diz = [_troca(demais[0], A[demais[0]]['troca'])] if demais else []
            diz += [f'{alerta[0]} {A[alerta[0]]["lado_da_faixa"] or "fora"} da faixa, percentil {A[alerta[0]]["percentil"]:g}'] if alerta else []
            diz += [f'{maior[1]} {contra[base][maior[1]][1]} desde {"a partida" if base == "partida" else "o original"}'] if maior[0] >= 1 else []
            if estado in ('sem medida', 'sem faixa'):
                diz.append(next((str(v) for k in K for v in [x['lacunas'].get(k) if estado == 'sem medida' else A.get(k, {}).get('motivo')] if v), x['erro'] or y.get('erro') or 'sem motivo'))
            P.append(dict(modelo=m, parte=p, nome=nome(p) if m == 'principal' else f'{m}, {nome(p)}', estado=estado, diz='; '.join(diz), peso=max(abs(A[demais[0]]['troca']['mudou']) / 10 if demais else 0, abs(A[alerta[0]]['desvios'] or 0) if alerta else maior[0]),
                          medidas=[dict(id=k, valor=x['medidas'].get(k), unidade=C[k][2], partida=(partida or {}).get(m, {}).get('medidas', {}).get(k), original=(original or {}).get(m, {}).get('medidas', {}).get(k),
                                        acervo=A.get(k, dict(estado='dentro')) if tem and not y.get('erro') else None, lacuna=x['lacunas'].get(k)) for k in K]))
    ordem = ('sem medida', 'conferir', 'sem faixa', 'já no original', 'em ordem', 'ausente')
    P.sort(key=lambda p: (ordem.index(p['estado']), -p['peso'], p['nome']))
    erros = [f'{m}: {t}' for m, x in medidos.items() for t in dict.fromkeys([x['erro'], (acervo.get(m) or {}).get('erro'), ((acervo.get(m) or {}).get('base') or {}).get('impedimento')]) if t]
    return dict(projeto=projeto, versao=versao, provisoria=provisoria, aviso='PRÉVIA, NÃO VALIDADA' if provisoria else None, arquivos={m: x['arquivos'] for m, x in medidos.items()},
                partida=None if partida else 'nenhuma partida medida para um pedido aberto: a comparação é só com o original', impedimentos=erros,
                origem={m: y.get('origem') for m, y in acervo.items()}, base={m: y.get('base') for m, y in acervo.items()}, contagem={s: n for s in ordem if (n := sum(p['estado'] == s for p in P))}, partes=P,
                limites='mostra o que conferir, não aprova nem reprova. Repouso, sem a escala do jogo')


def escrever(r, detalhe=False):
    """Primeira leitura: o pior, a parte e o que conferir. `detalhe`: uma linha por parte."""
    s = [f'{r["projeto"]}, versão {r["versao"]}' + (f'  ** {r["aviso"]} **' if r['aviso'] else '')]
    ruins = [p for p in r['partes'] if p['estado'] in ('sem medida', 'conferir')]
    if r['impedimentos']:
        s.append('INCONCLUSIVO: ' + r['impedimentos'][0])
    if ruins:
        s += [f'pior: {ruins[0]["nome"]}. {ruins[0]["diz"]}', 'confira: ' + ('se a parte saiu de propósito e por que não se mede' if ruins[0]['estado'] == 'sem medida' else 'a parte ao lado do original, na mesma vista e escala')]
        if len(ruins) > 1:
            s.append(f'também: {", ".join(p["nome"] for p in ruins[1:5])}{"..." if len(ruins) > 5 else ""}')
    elif not r['impedimentos']:
        s.append('nada novo fora da faixa. Isso não aprova: só diz que não há número a conferir')
    if r['partida']:
        s.append(r['partida'])
    if detalhe:
        s += [f'  {p["estado"]:15}{p["nome"]:{max(len(q["nome"]) for q in r["partes"]) + 2}}{p["diz"]}' for p in r['partes']]
    else:
        s.append(', '.join(f'{n} {k}' for k, n in r['contagem'].items()) + '. --detalhe mostra cada parte')
    return '\n'.join(s)
