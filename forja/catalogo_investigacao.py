"""Comparação por componente fixo. Não gera imagens nem indexa o cliente inteiro."""
from contextlib import closing
import math
import re
import numpy as np

from . import catalogo as cat
from .catalogo_partes import aparicoes

ACOES = {'idle':'idle1','attack':'attack1','spell':'spell1'}
FALHAS = (ValueError, KeyError, OSError, RuntimeError, SystemExit)


def _tempo(a, b):
    """Alinhe só dois ciclos pelo menor RMS circular antes do DTW com banda de 1/8."""
    ciclos = all(p.get('metricas',{}).get('ciclo') for p in (a,b))
    x, y = (np.asarray(p['curva'] if ciclos else p.get('curva_linear',p['curva']),float) for p in (a,b))
    if len(x) != len(y) or len(x)<8 or not np.isfinite([x,y]).all() or min(x.std(),y.std()) < 1e-6:
        return None
    n = len(x)
    fase = 0.
    if ciclos:
        voltas = np.lib.stride_tricks.sliding_window_view(np.r_[y,y[:-1]], n)
        passo = int(np.argmin(np.sum((voltas-x)**2, axis=1)))
        y = voltas[passo]
        fase = (b.get('origem_fase',0)-a.get('origem_fase',0)+passo/n+.5)%1-.5
    banda = n//8
    custo = np.full((n+1,n+1),np.inf)
    custo[0,0] = 0
    for i in range(1,n+1):
        for j in range(max(1,i-banda),min(n,i+banda)+1):
            custo[i,j] = (x[i-1]-y[j-1])**2 + min(custo[i-1,j],custo[i,j-1],custo[i-1,j-1])
    pares = []
    for k in range(-banda,banda+1):
        u,v = x[max(0,-k):n-max(0,k)],y[max(0,k):n-max(0,-k)]
        if min(u.std(),v.std()) > 1e-6:
            pares.append((float(np.corrcoef(u,v)[0,1]),-abs(k),k))
    corr,_,k = max(pares)
    ta,tb = (p['metricas']['duracao_s'] for p in (a,b))
    return dict(dtw=round(math.sqrt(custo[n,n]/n),5), rms=round(float(np.mean((x-y)**2)**.5),5),
                correlacao=round(corr,5), atraso_fase=round(k/(n if ciclos else n-1),5),
                deslocamento_fase=round(fase,5), alinhamento_ciclico=ciclos,
                duracoes_s=[ta,tb], diferenca_ms=round(1000*(tb-ta),2))


def _ler(ref, acao=None, cor=False):
    if re.fullmatch(r'\w+/\d+',ref):
        return cat.detalhar(ref,acao=acao,cor=cor)['partes']
    from .catalogo_partes import projeto
    return projeto(ref,acao,cor)


def _leituras(ref, acoes):
    saida = {}
    for acao in acoes:
        try:
            saida[acao] = _ler(ref,acao)
        except FALHAS as e:
            saida[acao] = str(e)
    return saida


def _perfil(p, leituras):
    clips, lacunas = {}, {}
    for acao,partes in leituras.items():
        if isinstance(partes,str):
            lacunas[acao] = dict(motivo='ação ausente',detalhe=partes)
            continue
        d = next((x for x in partes if x['assinatura']==p['assinatura'] and x['ossos']==p['ossos']),None)
        if not d:
            lacunas[acao] = dict(motivo='peça ausente')
            continue
        vis,m = d.get('visibilidade',{}),d['metricas']
        if vis.get('fracao') == 0:
            lacunas[acao] = dict(motivo='oculta')
        elif d.get('sem_curva') or not d.get('curva'):
            lacunas[acao] = dict(motivo=d.get('sem_curva') or 'sem curva da mesma peça')
        elif vis.get('fracao') != 1:
            lacunas[acao] = dict(motivo='visibilidade parcial ou desconhecida',**vis)
        elif m.get('fracao_retraida',0)>0:
            lacunas[acao] = dict(motivo='comprimento abaixo de 10% do repouso',fracao=round(m['fracao_retraida'],3))
        elif (m.get('amp_ponta') or 0)<1:
            lacunas[acao] = dict(motivo='amplitude da ponta abaixo de 1 grau',amp_ponta=m.get('amp_ponta'))
        else:
            clips[acao] = d
    return clips,lacunas


def _em_cena(p, clips, comuns):
    # A mediana em Run supera o repouso em 16% a 41% nos chicotes do Sylas.
    v = [clips[k]['metricas']['comp_cena'] for k in comuns]
    return p['metricas'] | (dict(comp=round(float(np.median(v)),5)) if v else {})


def _estrutura(alvo,base,p,clips):
    comuns = sorted(k for k in base.keys() & clips.keys()
                    if all(x[k]['metricas'].get('comp_cena') for x in (base,clips)))
    acao = 'run' if 'run' in comuns else next(iter(comuns),None)
    d = _contraste(_em_cena(alvo,base,comuns),_em_cena(p,clips,comuns),'estrutura',acao)
    if d:
        d.update(acoes_em_cena=comuns,acao_escala=acao)
        if not comuns:
            d['aviso'] = 'Sem ação comum válida. Comprimentos em repouso nos dois lados.'
    return d


def _efeitos_presos(db, ref, p, acao):
    """Somas dos efeitos que um evento prende aos ossos da peça. {} sem evento: disparo por script não aparece no grafo."""
    if not re.fullmatch(r'\w+/\d+',ref):
        return {}
    ch,slot = ref.split('/')
    from .formatos import H
    nomes = {x for o in p['ossos'] for x in (o.lower(),f'{H(o):08x}')}
    cat_ = cat._categoria(acao)
    familia = acao in cat.ACOES or acao in cat.ACOES.values()
    sistemas = {}
    for r in db.execute('''select e.sistema,e.osso,e.clipe,e.categoria,s.desenham,s.emissores,s.malhas,s.dura_s,s.visivel_s from vfx_eventos e
                           join vfx_sistemas s using(ch,skin,sistema) where e.ch=? and e.skin=? and e.osso is not null''',(ch,int(slot))):
        if r['osso'].lower() in nomes and (r['categoria']==cat_ if familia else (r['clipe'] or '').lower()==acao):
            sistemas[r['sistema']] = dict(r)
    if not sistemas and (amp := cat._Ampliacao(db,id=ref)):
        sistemas = amp.presos(ch,int(slot),p['ossos'][0],acao)
    saida = {}
    for k in cat.cr.OBJETIVOS['vfx']:
        v = [x for s in sistemas.values() if (x := s.get(k)) is not None]
        if v:
            saida[k] = max(v) if k in ('dura_s','visivel_s') else sum(v)
    return saida | (dict(sistemas=sorted(sistemas)) if sistemas else {})


def _triagem(origem, componente, alvo, equivalentes, top, excluir, objetivo='movimento'):
    # Alterna achados nominais e vizinhos numéricos. O detalhe decide a anatomia.
    nomes = cat.buscar(componente,implementacao='esqueleto',modo='associada' if equivalentes else 'exata',
                       top=min(100,top*4))['candidatos']
    # O nome acha a skin. A peça é escolhida depois, porque a homônima pode estar oculta.
    # Primeiro uma skin de cada campeão. Skins irmãs costumam repetir a mesma peça.
    por_ch, ordem = {}, []
    for x in nomes:
        ch = x['id'].split('/')[0]
        por_ch[ch] = por_ch.get(ch,0)+1
        ordem.append((por_ch[ch],len(ordem),x['id']))
    filas = [[(ref,None,'nome') for _,_,ref in sorted(ordem)]]
    if equivalentes:
        with closing(cat._abrir()) as db:
            cat._indice(db)
            # O objetivo abre a própria fila. Medida de repouso não depende da ação, e a lista sem ação cobre todos os slots.
            proprias = [] if objetivo in ('movimento','estrutura','tempo','vfx') else [objetivo]
            for dim in (*proprias,'movimento','estrutura'):
                melhores = {}
                fixa = dim in proprias and dim not in cat.cr.POR_ACAO
                for ch,slot,nome,_,m,_ in cat._itens(db,None if fixa else alvo.get('acao') or 'run'):
                    if fixa and m.get('vertices') == 0:
                        continue
                    d = cat.distancia(alvo['metricas'],m,dim,alvo.get('acao') or 'run')
                    ref = f'{ch}/{slot}'
                    if d and (d['distancia'],nome)<melhores.get(ref,(math.inf,'')):
                        melhores[ref] = d['distancia'],nome
                filas.append([(ref,n,dim) for ref,(_,n) in sorted(melhores.items(),key=lambda x:x[1])])
    from itertools import zip_longest
    vistos = set()
    for grupo in zip_longest(*filas):
        for item in grupo:
            if item and item[0]!=origem and item[:2] not in vistos:
                vistos.add(item[:2])
                yield item
                if len(vistos)>=top*3:
                    return


def _resumo(p, clips, lacunas):
    return dict(raiz=p['ossos'][0],cadeia=p['ossos'],ancora=p['ancora'],localizacao=p['localizacao'],
                hierarquia=p['hierarquia'],assinatura=p['assinatura'],submalhas=p['submalhas'],
                estrutura=p['metricas'],visual=p.get('verificacao_visual'),
                clipes={k:dict(folha=v.get('folha'),anm=v.get('anm'),fps=v['fps'],
                               assinatura=v.get('assinatura_animacao'),quadros=v['metricas']['quadros'],
                               duracao_ms=round(1000*v['metricas']['duracao_s'],2),
                               persiste_ms=v['metricas'].get('persiste_ms'),ultimos_blocos=v.get('ultimos_blocos'))
                        for k,v in clips.items()},lacunas=lacunas)


def _contraste(a,b,dim,acao='run'):
    d = cat.distancia(a,b,dim,acao)
    if d:
        escala,_ = cat._escala(dim,acao)
        campos = sorted(d['campos'],key=lambda k:abs(a[k]-b[k])/escala[k])
        d.update(proximo=campos[0],divergente=campos[-1],
                 valores={k:[a[k],b[k]] for k in (campos[0],campos[-1])})
    return d


def _movimento(a,b,acao):
    d = _contraste(a['metricas'],b['metricas'],'movimento',acao)
    if d and 'persiste_ms' in d['campos']:
        avisos = ['Últimos intervalos acima de 25% de cada pico. Podem pertencer a impulsos diferentes.']
        if a.get('assinatura_animacao') != b.get('assinatura_animacao') or a['fps'] != b['fps']:
            avisos.append('Clipes ou relógios diferentes. Equivalência de evento não demonstrada.')
        for p in (a,b):
            for sinal,bloco in p.get('ultimos_blocos',{}).items():
                if bloco['isolado']:
                    avisos.append(f"{p['ossos'][0]} {sinal}: intervalo isolado {bloco['inicio']}.")
        d.update(avisos=avisos,persiste_ms=[p['metricas']['persiste_ms'] for p in (a,b)])
    return d


def _sem_dados(objetivo):
    return dict(vfx='Nenhum evento de clipe prende efeito aos ossos das duas peças nas mesmas ações. Efeito de script não aparece no grafo.').get(
        objetivo,'As peças não têm campos comuns suficientes deste objetivo. Os outros grupos continuam válidos.')


def investigar(origem, componente, *, referencias=(), localizacao='', objetivo='movimento',
               acoes='idle,run,attack,spell', incluir_equivalentes=False, excluir='', top=8):
    if not componente or not 1<=top<=100:
        raise ValueError('informe --componente e top de 1 a 100')
    if objetivo not in cat.ESCALAS and objetivo not in cat.cr.OBJETIVOS and objetivo != 'tempo':
        raise ValueError('objetivo da investigação: ' + ', '.join(dict.fromkeys([*cat.cr.OBJETIVOS,*cat.ESCALAS,'tempo'])))
    fora = cat.termos(excluir)
    pedidos = [x.strip().lower() for x in acoes.split(',') if x.strip()]
    acoes = list(dict.fromkeys(ACOES.get(x,x) for x in pedidos if x not in fora))
    if not acoes:
        raise ValueError('nenhuma ação selecionada')
    partes = [p for p in _ler(origem,cor=True) if cat._combina(p,componente)]
    if not partes:
        raise ValueError('componente ausente na origem')
    alvo = cat._selecionar(partes)
    base,faltas = _perfil(alvo,_leituras(origem,acoes))
    guia = base.get('run') or next(iter(base.values()),alvo)
    fila = ([(ref,None,'manual') for ref in referencias] if referencias else
            _triagem(origem,componente,guia,incluir_equivalentes,top,fora,objetivo))
    with closing(cat._abrir()) as db:
        papeis = dict(db.execute('select ch,papel from campeoes'))
    grupos = {k:[] for k in dict.fromkeys([objetivo,'estrutura','forma','movimento','tempo','visual'])}
    rejeitados, evidencias = [], {}
    for ref,nome,via in fila:
        motivo = dict(id=ref,parte=nome,via=via)
        papel = papeis.get(ref.split('/')[0])
        if 'invocacoes' in fora and papel=='forma_ou_invocacao':
            rejeitados.append(dict(**motivo,motivo=papel))
            continue
        try:
            itens = _ler(ref,cor=True)
        except FALHAS as e:
            rejeitados.append(dict(**motivo,motivo=str(e)))
            continue
        candidatos = []
        for p in itens:
            raiz = p['ossos'][0]
            if nome and raiz!=nome:
                continue
            tags = cat.facetas(' '.join([raiz,*p['submalhas']]),'esqueleto',p['metricas'])
            direto = cat._combina(p,componente)
            if not direto and not incluir_equivalentes:
                continue
            if not p['metricas'].get('vertices') or len(p['ossos'])<2:
                continue
            if (localizacao and p['localizacao'] not in cat.termos(localizacao)) or fora & tags:
                rejeitados.append(dict(id=ref,parte=raiz,motivo='localização ou exclusão',
                                        localizacao=p['localizacao'],ancora=p['ancora']))
                continue
            candidatos.append((direto,p))
        if not candidatos:
            if not rejeitados or rejeitados[-1]['id']!=ref:
                rejeitados.append(dict(**motivo,motivo='sem grupo ponderado correspondente'))
            continue
        # Peça em cena e em movimento vem antes. Uma homônima oculta não representa a skin.
        leituras = _leituras(ref,acoes)
        opcoes = []
        for direto,p in candidatos:
            clips,lacunas = _perfil(p,leituras)
            d = _estrutura(alvo,base,p,clips)
            opcoes.append((-len(clips.keys() & base.keys()),not direto,d['distancia'] if d else math.inf,p['ossos'][0],p,clips,lacunas))
        # O nome RecallTorso não basta: a peça do Zed Galante também aparece no R. Valem os eventos do grafo.
        escondidas = [o for o in opcoes if any(v['motivo']=='oculta' for v in o[6].values())]
        cenas = {}
        if escondidas:
            try:
                cenas = aparicoes(ref,sorted({s for o in escondidas for s in o[4]['submalhas']}))
            except FALHAS as e:
                rejeitados.append(dict(**motivo,motivo='aparições não lidas: '+str(e)))
        if 'recall' in fora:
            for o in escondidas:
                onde = {x['clipe'].lower() for s in o[4]['submalhas'] for x in cenas.get(s,[])}
                if not o[5] and onde and all(n.startswith('recall') for n in onde):
                    opcoes.remove(o)
                    rejeitados.append(dict(id=ref,parte=o[3],motivo='só aparece no recall'))
        # A analogia entra ao lado da peça pedida, nunca no lugar dela.
        pedidas = [o for o in opcoes if not o[1]]
        analogas = [o for o in opcoes if o[1]]
        escolhidas = [min(v,key=lambda x:x[:4]) for v in (pedidas,analogas) if v]
        if pedidas and escolhidas[0][0]<0:
            escolhidas = escolhidas[:1]
        escondidas = [o for o in escondidas if o in opcoes and (not o[1] or not pedidas)]
        ocultas = {}
        if escondidas:
            subs = sorted({s for o in escondidas for s in o[4]['submalhas']})
            ocultas = dict(ocultas=dict(pecas=[o[3] for o in escondidas],
                aparece_em={s:dict(total=len(cenas[s]),clipes=cenas[s][:12]) for s in subs if s in cenas}))
        for _,analogo,_,raiz,p,clips,lacunas in escolhidas:
            chave = ref+'#esqueleto/'+raiz
            if chave in evidencias:
                continue
            evidencias[chave] = dict(**_resumo(p,clips,lacunas),**({} if analogo and pedidas else ocultas),via=via,papel=papel,
                classificacao='analogia a verificar' if analogo else 'indício nominal',
                diferencas={k:[alvo[k],p[k]] for k in ('localizacao','hierarquia','ancora') if alvo[k]!=p[k]})
            # O objetivo novo entra pela porta das medidas que ele usa: repouso, ação ou efeito preso.
            for dim in dict.fromkeys(['estrutura','forma','visual',*([objetivo] if objetivo in cat.cr.OBJETIVOS and objetivo not in (*cat.cr.POR_ACAO,'vfx') else [])]):
                d = _estrutura(alvo,base,p,clips) if dim=='estrutura' else _contraste(alvo['metricas'],p['metricas'],dim)
                if d:
                    grupos[dim].append(dict(id=chave,**d))
            for dim in dict.fromkeys(['movimento','tempo',*([objetivo] if objetivo in (*cat.cr.POR_ACAO,'vfx') else [])]):
                medidas = {}
                for k in acoes:
                    if k in base and k in clips:
                        a,b = base[k],clips[k]
                        if dim=='vfx':
                            with closing(cat._abrir()) as db:
                                cat._indice(db)
                                x,y = (_efeitos_presos(db,r,q,k) for r,q in ((origem,alvo),(ref,p)))
                            d = _contraste(x,y,'vfx',k)
                            if d:
                                d['sistemas'] = [x['sistemas'],y['sistemas']]
                        else:
                            d = _tempo(a,b) if dim=='tempo' else _movimento(a,b,k) if dim=='movimento' else _contraste(a['metricas'],b['metricas'],dim,k)
                        if d:
                            medidas[k] = d
                if medidas:
                    media = sum(d.get('dtw',d.get('distancia')) for d in medidas.values())/len(medidas)
                    grupos[dim].append(dict(id=chave,distancia=round(media,5),acoes=medidas))
    for dim,linhas in grupos.items():
        linhas.sort(key=lambda x:(-len(x.get('acoes',{})),x['distancia'],x['id']))
        del linhas[top:]
    rejeitados = [r for i,r in enumerate(rejeitados) if r not in rejeitados[:i]]
    return dict(origem=origem,alvo=_resumo(alvo,base,faltas),acoes=acoes,objetivo=objetivo,
                rankings=grupos,evidencias=evidencias,descartes=rejeitados,
                **({} if grupos[objetivo] or objetivo=='movimento' else dict(objetivo_sem_dados=_sem_dados(objetivo))),
                limites='Amostra de cadeias. Visibilidade por submalha e folha. Cor difusa. DTW em fase. '
                        'Total 0 em aparece_em: nenhum evento do grafo mostra a peça. Forma, equipamento ou efeito podem mostrá-la. '
                        'Não confirma física, função, aparência em movimento ou uso no jogo.')
