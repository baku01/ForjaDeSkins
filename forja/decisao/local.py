"""Consulta sem persistência. Uma ocorrência por apoio, uma observação por campeão externo."""
import hashlib
import json
from pathlib import Path
import re
import sqlite3

import numpy as np

from .. import assinaturas
from ..base import banco, relatorio
from ..projeto import Projeto
from . import corrida, intencao, referencias as ref, sinais


def _apoios(Y, lado, ciclo):
    """Proxy só para canais armazenados. Não mede pressão nem contato no cliente."""
    z = Y[:, 26 if lado == 'direito' else 22]
    if ciclo and np.allclose(Y[0], Y[-1], atol=1e-4, equal_nan=True):
        z = z[:-1]
    if not np.isfinite(z).all() or np.ptp(z) < .03:
        return []
    baixo = z <= z.min() + .35 * np.ptp(z)
    anterior = np.roll(baixo, 1)
    if not ciclo:
        anterior[0] = False
    grupos = []
    for i in np.flatnonzero(baixo & ~anterior):
        ordem = (i + np.arange(len(z))) % len(z) if ciclo else np.arange(i, len(z))
        frames = ordem[:np.count_nonzero(np.logical_and.accumulate(baixo[ordem]))]
        if len(frames) >= 3:
            grupos.append(frames.tolist())
    return grupos


def _pico(x, fps, frames):
    v = np.linalg.norm(np.diff(x, axis=0), axis=1) * fps
    i = int(np.argmax(v))
    return round(float(v[i]), 6), frames[i+1] if v[i] > 1e-7 else None


def medir(Y, fps, lado='esquerdo', fase='apoio_direito', janela=(0,1), *,
          grupos=None, ciclo=True, detalhe=False):
    """Janela inclusiva sobre os instantes amostrados. Índices começam em zero."""
    r = dict(amplitude=None, fps=round(fps, 5), janelas=[])
    if not np.isfinite(fps) or lado not in ('esquerdo','direito') or fps <= 0 or not 0 <= janela[0] < janela[1] <= 1:
        raise ValueError('lado, fps ou janela inválidos')
    i, j = (12,24) if lado == 'esquerdo' else (16,20)
    if len(Y)<2:
        return r | dict(estado='amostra insuficiente')
    if not np.isfinite(Y[:,i:i+3]).any():
        return r | dict(estado='osso sem correspondência')
    if grupos is None:
        if fase == 'clipe':
            grupos = [list(range(len(Y)))]
        elif fase in ('apoio_direito','apoio_esquerdo'):
            grupos = _apoios(Y, fase.split('_')[1], ciclo)
        else:
            raise ValueError('fase desconhecida')
    if not grupos:
        return r | dict(estado='sem contato confiável', alternativa='--quadros A:B ou --ms A:B')
    for g in grupos:
        a,b = [int(np.floor(x*(len(g)-1)+.5)) for x in janela]
        f = g[a:b+1]
        if len(f)<2:
            continue
        X = Y[f,i:i+4]
        mao, cot = X[:,:3], X[:,3]
        if not np.isfinite(mao).all():
            continue
        vel,pico = _pico(mao,fps,f)
        perna = Y[f,j:j+3]
        op = _pico(perna,fps,f)[1] if np.isfinite(perna).all() else None
        w = dict(evento=[g[0],g[-1]], duracao_evento_ms=round(len(g)*1000/fps,2),
                 cruza_ciclo=g[-1]<g[0], frames=f, ms=[round(t*1000/fps,2) for t in f],
                 amplitude=round(float(np.linalg.norm(np.ptp(mao, axis=0))),6),
                 velocidade_max=vel, pico_frame=pico, perna_pico_frame=op,
                 atraso_ms=round((f.index(pico)-f.index(op))*1000/fps,2) if None not in (pico,op) else None,
                 cotovelo_graus=[round(float(k),3) for k in (cot.min(),cot.max())] if np.isfinite(cot).all() else None)
        if detalhe:
            w['canais'] = sinais.CANAIS[i:i+4]+sinais.CANAIS[j:j+3]
            w['curva'] = [[round(float(x),6) if np.isfinite(x) else None for x in linha] for linha in np.c_[X,perna]]
        r['janelas'].append(w)
    if not r['janelas']:
        return r | dict(estado='amostra insuficiente')
    amp = float(np.median([w['amplitude'] for w in r['janelas']]))
    return r | dict(estado='ok', amplitude=amp)


def intervalo(valor):
    a,b = map(float, valor.split(':') if isinstance(valor,str) else valor)
    if not 0 <= a < b or not np.isfinite(b):
        raise ValueError('use início:fim, em ordem crescente')
    return a,b


def chave(nome):
    return (nome or '').lower().removesuffix('_base').replace('_','')


def _escopo(p, pedido, acao, clipe, regiao, lado, fase, janela, quadros, ms):
    fala = (pedido or '').lower()
    leitura = intencao.interpretar(fala)
    braco = re.findall(r'(?:braço|braco|mão|cotovelo) (esquerd|direit)[ao]',fala)
    pe = re.search(r'apoio.*?p[ée] (direito|esquerdo)',fala)
    variantes = re.findall(r'\b(?:run(?:_?fast)?|idle\d*)\b',fala)
    avisos = []
    explicito = bool(clipe)
    if not clipe and len(set(variantes))>1:
        raise ValueError('variante ambígua, informe --clipe')
    clipe = clipe or next(iter(variantes),None)
    if not lado and len(set(braco)) == 1:
        lado = braco[0]+'o'
    regiao = intencao.regiao(regiao) or next(iter(leitura['regioes']),None)
    cat = intencao.categoria(acao) if acao else next((intencao.categoria(k) for k in re.findall(r'\w+',fala) if len(k)>1 and intencao.categoria(k)),None)
    if explicito and not acao:
        cat = None
    if acao and not cat:
        cat = acao
    if not clipe and cat=='corre':
        clipe = 'Run'
        avisos.append('corrida interpretada como Run')
    if quadros and ms:
        raise ValueError('escolha --quadros ou --ms')
    if quadros or ms:
        fase = 'quadros' if quadros else 'ms'
    fase = fase or ('apoio_'+pe[1] if pe else 'clipe')
    if not janela and 'meio' in fala and fase.startswith('apoio_'):
        janela = (.35,.65)
        avisos.append('meio usa a convenção configurável --janela 0.35:0.65')
    return dict(projeto=p.nome,versao=p.cfg.get('versao'),campeao=p.campeao,dominio='animacao',acao=cat,
                clipe=clipe,regiao=regiao,lado=lado,articulacoes=['ombro','cotovelo','mao'],fase=fase,
                janela=intervalo(janela or (0,1)), intervalo=intervalo(quadros or ms) if quadros or ms else None,
                interpretacoes=avisos,hipoteses=[x['id'] for x in leitura['construtos']])


def _fonte(p,e,cfg,original):
    """Avalia tanto projetos com grafo quanto o formato local mínimo sem WAD."""
    from .. import formatos as fm
    from ..esqueleto import Esqueleto
    obter = p.orig if original else p.novo
    rig = p.rel('principal','skl')
    nome = e['clipe']
    if 'bin' in p.modelos()['principal']:
        F = relatorio.Fonte(('riot:' if original else '')+str(p.pasta))
        return _do_grafo(F,e,p)
    else:
        arquivos = {f.relative_to(d).as_posix() for d in (p.original,p.pacote)
                    for f in (d/p.rel('principal','animacoes')).glob('*.anm') if f.stem.lower()==nome.lower()}
        if len(arquivos)!=1:
            raise ValueError('variante ambígua ou inexistente')
        rel = arquivos.pop()
        anm,skl = obter(rel).read_bytes(),obter(rig).read_bytes()
        E = Esqueleto(obter(rig))
        T,R,S,fps,_ = fm.ler_anm(anm,E.sk)
        Y = sinais.medir_sinais(E,E.fk(T,R,S),{k:E.id(v) for k,v in cfg['corpo'].items()},cfg['altura'])
        cat,ciclo = intencao.categoria(nome) or e['acao'],cfg.get('ciclo',False)
        alvo,fases,dados = dict(s=(len(Y)-1)/fps),None,dict(clipe=Path(rel).stem)
    return _finalizar(e,dados,cat,rel,anm,skl,Y,fps,ciclo,fases,alvo)


def _do_grafo(F,e,p=None):
    from .. import formatos as fm
    nome = e['clipe']
    candidatos = [n for n in F.G.C if n.lower().replace('_','')==nome.lower().replace('_','')]
    if not candidatos:
        candidatos = [n for n in F.G.C if chave(n)==chave(nome)]
    if len(candidatos)!=1:
        raise ValueError('variante ambígua ou inexistente, especifique --clipe')
    c = F.clipe(candidatos[0])
    folha = F.G.C[c['nome']]
    if c['soma'] or folha.get('mascara'):
        raise ValueError('clipe aditivo ou mascarado, falta composição')
    k = int(folha['anm'],16)
    arq = F.w.sobre.get(k) if p else None
    rel = str(arq.relative_to(p.pacote.resolve() if arq.is_relative_to(p.pacote.resolve()) else p.original.resolve())) if arq else None
    anm, skl = F.w.ler(k), F.w.ler(int(F.rig,16))
    m = F.m
    c['fps'] = 1/folha['tique'] if folha['tique'] else fm.ler_anm(anm,m['E'].sk)[3]
    valores = relatorio.medir_clipe(F,c)[0]
    corpo = sinais.corpo_em_numeros(m['E'],m['C'],m['alt'],m['massa'],m['cad'])
    alvo = valores | {'o_'+k:v for k,v in corpo.items()}
    fases = corrida._fases(m,c,valores) if e['fase'].startswith('apoio_') else None
    Y = sinais.medir_sinais(m['E'],c['W'],m['C'],m['alt'])
    cat,fps,ciclo = c['categoria'],c['fps'],bool(valores.get('ciclo'))
    dados = dict(folha=c['nome'],skin=F.skin,clipe=candidatos[0])
    if e.get('referencia'):
        from .fase_visual import vinculo
        dados.update(anm=folha['anm'], mao=vinculo(m,e['lado']))
    return _finalizar(e,dados,cat,rel,anm,skl,Y,fps,ciclo,fases,alvo)


def validar_fase(e, cat):
    if e['acao'] and e['acao']!=cat and (e['acao'],cat) not in {('corre','corre_rapido'),('parado','parado_variante')}:
        raise ValueError(f'ação incompatível com o clipe ({cat})')
    if e['fase'].startswith('apoio_') and cat not in ('corre','anda','corre_rapido'):
        raise ValueError('apoio exige locomoção, use --fase clipe, --quadros ou --ms')


def _finalizar(e,dados,cat,rel,anm,skl,Y,fps,ciclo,fases,alvo):
    validar_fase(e, cat)
    resumo = sinais.resumo(Y,fps,ciclo)
    dados.update(acao=cat,arquivo=rel,sha256=hashlib.sha256(anm).hexdigest(),
                 rig_sha256=hashlib.sha256(skl).hexdigest(), bilateral_global=resumo.get('bracos_amp'))
    return dados, (ciclo,fps,Y), fases, alvo | resumo


def _trecho(e,serie,fases=None,detalhe=False):
    ciclo,fps,Y = serie
    fase = e['fase']
    grupos = None
    detector = 'clipe'
    if e['intervalo']:
        a,b = e['intervalo']
        if fase=='ms':
            a,b = a*fps/1000,b*fps/1000
        elif not a.is_integer() or not b.is_integer():
            raise ValueError('quadros devem ser inteiros')
        grupos = [list(range(round(a),round(b)+1))] if round(b)<len(Y) else [[]]
        detector = fase
    elif fase.startswith('apoio_'):
        detector = 'tornozelo relativo, confiança baixa'
        if fases is not None:
            grupos = [x['frames'] for x in fases['apoios'] if fase=='apoio_'+x['pe']]
            detector = fases['origem']
    return medir(Y,fps,e['lado'],fase,e['janela'],grupos=grupos,ciclo=ciclo,detalhe=detalhe) | dict(detector=detector)


def _assinatura(serie):
    ciclo,fps,Y = serie
    return hashlib.sha256(str((ciclo,round(fps,3))).encode()+np.round(Y,5).astype('<f4').tobytes()).digest()


def _comparar(r,alvo,vistos,top,curva):
    e = r['escopo']
    ch,cat = e['campeao'],e['acao']
    ref.quadro.cache_clear()
    ref._regua.cache_clear()
    L,_ = ref.quadro(cat)
    locomocao = next((x['locomocao'] for x in L if x['ch']==ch),None)
    alvo.update(locomocao=locomocao)
    e['locomocao'] = locomocao
    escolhida = r.get('referencia',{})
    def aceita(x):
        if (x['ch'],x['skin']) == (escolhida.get('ch'),escolhida.get('skin')):
            return False
        return chave(x['clipe'])==chave(e['clipe']) and (not locomocao or x['locomocao']==locomocao)
    representantes = {}
    for i in sorted(range(len(L)),key=lambda i:(L[i]['ch'],L[i]['skin'],L[i]['conteudo'])):
        x = L[i]
        if x['ch']!=ch and aceita(x):
            representantes.setdefault(x['ch'],i)
    selecao,eixos = ref.escolher(cat,'bracos',alvo,por_campeao=1,sem=(ch,),aceitar=aceita,
                                 treino=list(representantes.values()))
    internos = [(i,0,1) for i,x in enumerate(L) if aceita(x) and x['ch']==ch and x['skin']!=r['atual'].get('skin')]
    exemplos, externos, proprios, pesos = [],[],[],[]
    faltam = duplicadas = sem_ciclo = sem_janela = 0
    for i,d,w in internos+selecao:
        x = L[i]
        serie = sinais.por_id(x['conteudo'])
        if serie is None:
            faltam += 1
            continue
        if e['fase'].startswith('apoio_') and not serie[0]:
            sem_ciclo += 1
            continue
        assinatura = _assinatura(serie)
        if assinatura in vistos:
            duplicadas += 1
            continue
        vistos.add(assinatura)
        a = _trecho(e,serie,detalhe=curva==x['conteudo'])
        if a['amplitude'] is None:
            sem_janela += 1
            continue
        if curva==x['conteudo']:
            r['curva'] = a | dict(id=curva)
        interno = x['ch']==ch
        if interno:
            proprios.append(a['amplitude'])
        else:
            externos.append(a['amplitude'])
            pesos.append(w)
        exemplos.append(dict(id=x['conteudo'],ch=x['ch'],skin=x['skin'],rig=x['skl'],clipe=x['clipe'],
            motivo='mesmo campeão, movimento distinto' if interno else 'mesma variante, morfologia e contexto',
            distancia=None if interno else round(d,3),amplitude=a['amplitude'],fps=a['fps'],
            eventos=[{k:j[k] for k in ('velocidade_max','cotovelo_graus','pico_frame','atraso_ms')} for j in a['janelas']],
            trechos=[j['frames'] for j in a['janelas']]))
    faixa = ref.faixa(np.array(externos),np.array(pesos))
    r['amostra'] = dict(campeoes=len(externos),mesmo_campeao=len(proprios),
        mediana_proprios=float(np.median(proprios)) if proprios else None,
        sem_ciclo=sem_ciclo,sem_janela=sem_janela,duplicadas=duplicadas,curvas_ausentes=faltam,candidatos=len(internos+selecao),
        eixos=list(eixos),faixa={k:round(faixa[v],6) for k,v in
        [('p10','p10'),('p50','mediana'),('p90','p90')]} if faixa else None)
    r['exemplos'] = (exemplos[:1]+exemplos[len(proprios):]+exemplos[1:len(proprios)] if proprios else exemplos)[:top]
    if not locomocao:
        r['limitacoes'].append('locomoção não catalogada, comparação exploratória')
    if not faixa:
        r['limitacoes'].append('amostra insuficiente para percentis externos (mínimo 5)')
    if faltam:
        r['limitacoes'].append('curva ausente ou incompatível com o catálogo')


def consultar(nome=None, *, pedido='', acao=None, clipe=None, regiao=None, lado=None, fase=None,
              janela=None, quadros=None, ms=None, top=3, curva=None, dominio=None, referencia=None, somente_base=False, **selecao):
    """Relatório de leitura. --curva aceita atual, original ou o ID selecionado."""
    if somente_base and (nome or not referencia or dominio not in (None,'animacao')):
        raise ValueError('--somente-base exige --referencia sem projeto e domínio de animação')
    if nome is None and referencia:
        from .fase_visual import consultar_catalogo
        if dominio in ('soltas','troca','virada'):
            from ..referencias import resolver
            from . import recortes
            ficha = resolver(referencia)
            c = _catalogo(None,ficha['id'])
            return _com_catalogo(recortes.consultar(None,dominio,clipe,top,catalogo=c,referencia=ficha,**selecao),c)
        if dominio not in (None,'animacao') or regiao not in (None,'bracos'):
            raise ValueError('para cor use referencia render com --material ou --foco')
        return consultar_catalogo(referencia,clipe,lado,fase,janela,quadros,ms,acao,top,curva,pedido,somente_base)
    p = Projeto(nome,leitura=True)
    if referencia is not None:
        referencia = _resolvida(referencia)
    c = _catalogo(p,referencia)
    r = _do_projeto(p,pedido,acao,clipe,regiao,lado,fase,janela,quadros,ms,top,curva,dominio,referencia,selecao,c)
    return _com_catalogo(r,c)


def _resolvida(referencia):
    """O ID personagem/slot. Referência que não resolve segue como veio, e o catálogo a recusa."""
    from ..referencias.busca import resolver
    try:
        return resolver(referencia)['id']
    except (ValueError,KeyError,OSError,SystemExit,sqlite3.Error):
        return str(referencia)


def _catalogo(p,referencia=None):
    """Vem antes de qualquer comparação. Quem compara recebe esta consulta e, sem `ok`, entrega só as medidas individuais."""
    from ..catalogo_comparacao import consultar as catalogar
    return catalogar(p.pasta if p else None,ids=() if referencia is None else (referencia,))


def _com_catalogo(r,c):
    """Anexa a consulta e, sem registro provado, diz por que não há comparação."""
    r['catalogo'] = c
    if c['estado']!='ok':
        r.setdefault('limitacoes',[]).append('catálogo inconclusivo: '+c['motivo']+'. Só medidas individuais: nada foi comparado com original, aprovado, referência nem outros campeões')
        if r.get('estado','ok')=='ok':
            r['estado'] = 'catálogo inconclusivo'
    return r


def _do_projeto(p,pedido,acao,clipe,regiao,lado,fase,janela,quadros,ms,top,curva,dominio,referencia,selecao,catalogo):
    provado = catalogo['estado']=='ok'
    if top<0:
        raise ValueError('top negativo')
    if dominio and dominio!='animacao':
        if referencia is not None:
            raise ValueError('--referencia exige uma consulta de movimento dos braços')
        from . import recortes
        return recortes.consultar(p,dominio,clipe,top,catalogo=catalogo,**selecao)
    e = _escopo(p,pedido,acao,clipe,regiao,lado,fase,janela,quadros,ms)
    if referencia is not None:
        e['referencia'] = str(referencia)
    limites = []
    r = dict(escopo=e,disponibilidade=sinais.disponibilidade(),limitacoes=limites,
             favoravel=[],contraria=[],aprovado=None,original=None,exemplos=[],
             unidades=dict(amplitude='comprimentos de braço',velocidade_max='braços/s',
                           bilateral_global='escala sinais.resumo, arco equivalente',atraso_ms='mão menos perna oposta'),
             metodo='Mão relativa ao ombro no peito, norma das excursões XYZ, mediana dos eventos. Faixa contextual ponderada, até 24 campeões externos.',
             decisao='somente investigação')
    if e['regiao']!='bracos' or not e['lado'] or not e['clipe']:
        return r | dict(estado='escopo incompleto ou variante ambígua',necessario='--regiao bracos --lado esquerdo|direito --clipe NOME')
    cfg = json.loads((p.pasta/'decisao.json').read_text()) if (p.pasta/'decisao.json').exists() else {}
    e['funcao'] = cfg.get('mao_l' if e['lado']=='esquerdo' else 'mao_r','desconhecida')
    vistos = set()
    for fonte in ('atual','original'):
        try:
            d,serie,fases,perfil = _fonte(p,e,cfg,fonte=='original')
        except (KeyError,ValueError,SystemExit,OSError) as exc:
            if fonte=='atual':
                return r | dict(estado='clipe indisponível',motivo=str(exc))
            limites.append('original indisponível: '+str(exc))
            break
        if fonte=='atual':
            alvo = perfil
            e.update({k:d[k] for k in ('acao','clipe','arquivo')})
        elif d.get('skin')!=r['atual'].get('skin'):
            limites.append('slot original incompatível')
            break
        vistos.add(_assinatura(serie))
        a = _trecho(e,serie,fases,detalhe=curva==fonte)
        if referencia is not None:
            from .fase_visual import contexto
            contexto(a,serie,e['lado'])
        r[fonte] = d | a
        if curva==fonte:
            r['curva'] = a | dict(id=fonte)
            r[fonte]['janelas'] = [{k:v for k,v in j.items() if k not in ('curva','canais')} for j in a['janelas']]
        if e['fase'].startswith('apoio_'):
            r[fonte]['amplitude_proxy'] = _trecho(e,serie)['amplitude']
    a = r['atual']
    r['estado'] = a['estado']
    if (p.pasta/'estado.json').exists():
        aprovados = [v for v in reversed(json.loads((p.pasta/'estado.json').read_text(encoding='utf8')).get('vereditos',[])) if v['juizo']=='aprovado']
        if aprovados:
            marca = assinaturas.marca(p.pasta)
            recuperado = next((v for v in aprovados if v.get('marca')==marca),None)
            r['aprovado'] = dict(id=aprovados[0]['id'],estado='artefato indisponível',amplitude=None)
            if recuperado:
                r['aprovado'].update(id=recuperado['id'],estado='mesma construção',amplitude=a['amplitude'],
                                     sha256=a['sha256'],rig_sha256=a['rig_sha256'])
                if recuperado!=aprovados[0]:
                    limites.append('aprovação mais recente sem artefato: '+str(aprovados[0]['id']))
    if not r['aprovado']:
        limites.append('sem aprovação registrada')
    if e['fase'].startswith('apoio_'):
        limites.append('Apoio estimado, resolução de um quadro. Catálogo usa os 35% inferiores da excursão vertical do tornozelo relativo, sem sola.')
    limites.append('Função das mãos externas desconhecida. Rigs e durações podem diferir. Diferença pode ser intencional.')
    if referencia is not None and provado:
        from .fase_visual import anexar
        anexar(r,vistos,curva)
    elif referencia is not None:
        r['referencia'] = dict(id=referencia,estado='indisponível',motivo='não medida, catálogo inconclusivo',comparavel=False)
    if r['disponibilidade']['estado']!='ok':
        limites.append('sem faixa externa, permanecem as medições locais disponíveis')
    elif provado:
        _comparar(r,alvo,vistos,top,curva)
    if curva and 'curva' not in r:
        limites.append('ID ausente ou fora da seleção atual' if provado else 'curva externa não consultada, catálogo inconclusivo')
    if a['detector'].startswith('tornozelo'):
        limites.append('confirme o apoio por --quadros ou --ms antes de editar')
    r['diferencas'] = {}
    if not provado:
        return r
    def comparar(nome,x,y):
        if x is None or y is None:
            return
        delta = round(x-y,6)
        r['diferencas'][nome] = delta
        if delta:
            r['favoravel' if delta<0 else 'contraria'].append('excursão menor que '+nome if delta<0 else 'excursão maior que '+nome)
    if referencia is not None and r['referencia'].get('comparavel'):
        r['diferencas']['referencia'] = round(a['amplitude']-r['referencia']['amplitude'],6)
    if r['aprovado']:
        comparar('aprovado',a['amplitude'],r['aprovado']['amplitude'])
    if r['original']:
        o = r['original']
        if a['detector']==o['detector']:
            comparar('original',a['amplitude'],o['amplitude'])
        else:
            comparar('original_proxy',a.get('amplitude_proxy'),o.get('amplitude_proxy'))
            limites.append('detectores locais diferentes, delta calculado pelo tornozelo')
    faixa = r.get('amostra',{}).get('faixa')
    if r.get('amostra',{}).get('mediana_proprios') is not None:
        r['diferencas']['mesmo_campeao'] = None if a.get('amplitude_proxy',a['amplitude']) is None else round(
            a.get('amplitude_proxy',a['amplitude'])-r['amostra']['mediana_proprios'],6)
    if faixa:
        proxy = a.get('amplitude_proxy',a['amplitude'])
        if proxy is not None and faixa['p10'] <= proxy <= faixa['p90']:
            r['diferencas']['p50'] = round(proxy-faixa['p50'],6)
            r['contraria'].append('excursão dentro de P10–P90, sem evidência de baixa amplitude extrema')
        else:
            comparar('p50',proxy,faixa['p50'])
    return r
