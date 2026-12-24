"""Sondas no formato final e busca limitada em cópias. Nenhuma escrita no pacote da origem."""
import hashlib
import json
from pathlib import Path
import shutil
import time
import uuid
from contextlib import redirect_stdout
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import numpy as np

from .. import cli, efeitos, formatos as fm
from ..projeto import Projeto
from . import cores, memoria, movimento
from .diagnostico import conferir, medir, perfil
from .ajuste import PARAMETROS


def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def aplicar(P, rel, valores, entrada):
    """Chamado no final da etapa da cópia. Confere o resultado intermediário."""
    cfg = perfil(P)
    src = P.novo(rel)
    if sha(src)!=entrada:
        raise ValueError('a etapa não reproduziu a entrada analisada')
    destino = P.saida(rel)
    if 'braco' in valores:
        from . import braco
        braco.aplicar(P,cfg,rel,valores)
    elif rel.endswith('.tex'):
        a,m = cores.ler(P.pasta,cfg,src)
        if 'bicolor' in valores:
            b = a.copy()
            regra = efeitos.bicolor((.85,.20,.30),(.35,.55,.95))
            b[...,:3] = np.rint(regra(a[...,:3]/255)*255)
        else:
            b = cores.pintar(a,m,valores['rosto.L'])
        fm.gravar_tex(destino,b,src)
    else:
        dados = movimento.ler(P,cfg,src)
        fm.gravar_anm(destino,*movimento.editar(dados,cfg,valores),dados[0].sk,dados[2])


def orientar(nome, diagnostico, meta=None, ignorar=False, orcamento=7, simulado=False):
    P = Projeto(nome)
    p = P.pasta
    d = memoria.ler(p,diagnostico,'diagnostico')
    conferir(P,d)
    if 'braco' in d and d.get('limite'):
        raise ValueError(d['limite'])
    cfg = perfil(P)
    rel = d['arquivo']
    tex = rel.endswith('.tex')
    if rel in cfg.get('arquivos_protegidos',[]):
        raise ValueError('arquivo protegido por aprovação')
    if not 1<=orcamento<=12:
        raise ValueError('orçamento de 1 a 12 alternativas')
    if 'braco' in d:
        from . import braco
        return braco.orientar(P,d,diagnostico,meta,orcamento)
    if not tex and d['atual']['localizacao'].get('causa')!='cadeia rígida' and meta is None:
        raise ValueError('sem evidência de rigidez, reveja a hipótese')
    chave,controle = ('contraste','rosto.L') if tex else ('amp_ponta','soltas.segue')
    unidade,lo,hi,h = ('ΔL OKLab',-.2,.25,.025) if tex else PARAMETROS[controle][:4]
    y = d['atual'][chave]
    ref = d['referencias'].get('amp_ponta')
    if meta is None:
        if tex:
            # Não usar contraste de render como se fosse uma medida da textura.
            meta = y + min(.08, .8*(cfg['limite_L']-d['atual']['L95']))
        elif ref:
            meta = min(.8*cfg['limite_graus'],ref['p75'])
        else:
            raise ValueError('sem referências suficientes, informe --meta em graus')
    if not np.isfinite(meta) or meta<=y:
        raise ValueError('esta operação só aumenta a propriedade, sem ganho solicitado')
    entrada = sha(P.novo(rel))
    sondas = []
    with TemporaryDirectory(dir=P.trabalho) as tmp:
        q = Path(tmp)
        shutil.copyfile(p/'skin.toml',q/'skin.toml')
        shutil.copyfile(p/'decisao.json',q/'decisao.json')
        Q = Projeto(q)
        if tex:
            mascara = q/cfg['mascara']
            mascara.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(p/cfg['mascara'],mascara)
        else:
            sk = P.rel('principal','skl')
            shutil.copyfile(P.novo(sk),Q.saida(sk))
        for passo in (h,h/2):
            efeitos_ = []
            for delta in (-passo,passo):
                shutil.copyfile(P.novo(rel),Q.saida(rel))
                aplicar(Q,rel,{controle:delta},entrada)
                if tex:
                    z = cores.medir(*cores.ler(Q.pasta,cfg,Q.novo(rel)))
                else:
                    z = movimento.medir_anm(movimento.ler(Q,cfg,Q.novo(rel)),cfg)
                efeitos_.append({k:z[k] for k in ([chave,'L95','corpo_L50'] if tex else [chave,'ancora_m','dobra_max','ponta_tranco'])})
            a,b = efeitos_
            sondas.append(dict(h=passo,menos=a,mais=b,central={k:(b[k]-a[k])/(2*passo) for k in b},
                               direita=(b[chave]-y)/passo))
    # Amplitude é par perto do repouso. Usar ramo de arrasto positivo, não antecipação.
    J = sondas[-1]['direita']
    if J<=1e-7 or abs(J-sondas[0]['direita'])>.25*J:
        raise ValueError('efeito ausente ou instável, conferir exportação')
    alvo = min(hi,(meta-y)/J)
    provas = [{controle:round(min(hi,alvo*k),5)} for k in (1,.75,1.5)]
    if tex:
        provas.append({'bicolor':1})
    else:
        provas += [{'amplitude.coluna':.25},{controle:alvo,'amplitude.coluna':.25},{'soltas.propria':.25}]
    casos = memoria.preferencias(p,d['contexto'],d['usuario'])
    casos = [v for v in casos if (v['origem']=='simulação')==simulado]
    usado = None
    provas = [dict(itens) for itens in dict.fromkeys(tuple(sorted(t.items())) for t in provas)]
    if not ignorar and casos and casos[0]['resultado']:
        preferido = casos[0]['resultado']['valores']
        if preferido in provas and not casos[0]['regressao']:
            provas.remove(preferido)
            provas.insert(0,preferido)
            usado = casos[0]['ensaio']
    return memoria.salvar(p,'plano',modelo=memoria.comparar_modelo(p,d['contexto'],d['usuario']),
        diagnostico=diagnostico,versao=d['versao'],arquivo=rel,entrada=entrada,
        controle=controle,unidade=unidade,limites=[lo,hi],anterior=0,metrica=chave,inicial=y,meta=meta,
        sondas=sondas,sensibilidade=J,preferencia=usado,candidatos=provas[:orcamento],orcamento=orcamento,
        etapa='02' if tex else '03',preservar='alfa e pixels fora da máscara' if tex else 'portador, ancoragem, comprimento, duração e poses protegidas',
        reversao='descartar a cópia ou recuperar antes',efeito_colateral='gamut e foco' if tex else 'tranco e penetração')


def construir(P,plano,valores,destino):
    """Reexecuta a etapa e todas as seguintes na cópia, incluindo a operação no código da etapa."""
    if any(x.is_symlink() for pasta in P.pasta.iterdir() if pasta.name!='.decisoes'
           for x in (pasta,*pasta.rglob('*'))):
        raise ValueError('cópia requer projeto sem links simbólicos')
    for e in P.cfg['etapas']:
        if not (P.pasta/e).resolve().is_relative_to(P.pasta) or Path(e).is_absolute():
            raise ValueError('etapa externa')
    shutil.copytree(P.pasta,destino,ignore=shutil.ignore_patterns('.decisoes','__pycache__','entrega','.git'))
    Q = Projeto(destino)
    etapa, = [e for e in Q.cfg['etapas'] if plano['etapa'] in e]
    f = Q.pasta/etapa
    if not f.resolve().is_relative_to(Q.pasta):
        raise ValueError('etapa externa')
    with f.open('a') as out:
        out.write(f"""
import os
from forja.projeto import Projeto
from forja.decisao.intervencao import aplicar
aplicar(Projeto(os.environ['FORJA_PROJETO']), {plano['arquivo']!r}, {valores!r}, {plano['entrada']!r})
""")
    with (destino/'trabalho/construcao.log').open('w') as log, redirect_stdout(log):
        cli.construir(SimpleNamespace(projeto=str(destino),desde=etapa,etapa=[],extra=[],rascunho=False,log=log))
    return Q


def testar(nome,plano,previas=True):
    from .validacao import catalogar, comparar
    P = Projeto(nome)
    p = P.pasta
    t = time.monotonic()
    l = memoria.ler(p,plano,'plano')
    d = memoria.ler(p,l['diagnostico'],'diagnostico')
    conferir(P,d)
    cfg,rel = perfil(P),d['arquivo']
    tamanho = sum(x.stat().st_size for pasta in p.iterdir() if pasta.name not in ('.decisoes','entrega')
                  for x in (pasta,*pasta.rglob('*')) if x.is_file())
    if shutil.disk_usage(p).free - tamanho*len(l['candidatos']) < 10**9:
        raise ValueError('espaço insuficiente para as cópias, reduza --orcamento')
    pasta = memoria.raiz(p)/uuid.uuid4().hex
    pasta.mkdir()
    catalogo = catalogar(p)                       # uma consulta vale para todas as cópias: partem da mesma skin
    sem_registro = [] if catalogo['estado']=='ok' else ['catálogo inconclusivo: '+catalogo['motivo']]
    antes = pasta/('antes'+P.novo(rel).suffix)
    shutil.copyfile(P.novo(rel),antes)
    tentativas = []
    for i,valores in enumerate(l['candidatos']):
        Q = construir(P,l,valores,pasta/str(i))
        arquivo = Q.novo(rel)
        if 'braco' in d:
            from . import braco
            z,falhas = braco.comparar(P,Q,cfg,rel,d)
        else:
            z = medir(Q,cfg,rel,arquivo)
            falhas = comparar(P,Q,cfg,rel,d['atual'],z)
        if 'braco' not in d and not rel.endswith('.tex'):
            from ..trajeto import comparar as trajeto
            ponta = lambda r: 100*np.array(r['curvas']['mundo_m'])[:,-1]
            z['trajeto_cm'] = {k:v for k,v in trajeto(ponta(d['atual']),ponta(z)).items()
                               if np.isfinite(v).all()}
        valor = z[l['metrica']]
        ganho = abs(l['inicial']-l['meta'])-abs(valor-l['meta'])
        if ganho <= (.002 if rel.endswith('.tex') else .1):
            falhas.append('sem ganho acima da resolução')
        falhas = falhas+sem_registro
        x = valores.get(l['controle'],0)
        tentativas.append(dict(valores=valores,previsto=l['inicial']+l['sensibilidade']*x if 'sensibilidade' in l else None,observado=valor,
            ganho=ganho,rejeicoes=falhas,arquivo=str(arquivo),sha=sha(arquivo),medidas=z))
    conferir(P,d)
    validas = [a for a in tentativas if not a['rejeicoes']]
    melhor = max(validas,key=lambda a:a['ganho'],default=None)
    ordem = [{k:a[k] for k in ('valores','sha','arquivo','observado')} for a in validas[:2]]
    # Alternância dentro do mesmo contexto, inclusive quando outras regiões se intercalam.
    anteriores = 0
    for f in memoria.raiz(p).glob('*.json'):
        r = json.loads(f.read_text())
        if r['tipo']=='ensaio' and r['contexto']==d['contexto'] and r['usuario']==d['usuario'] and len(r['ordem'])==2:
            anteriores += 1
    if anteriores%2:
        ordem.reverse()
    fotos = {}
    if previas and melhor and 'braco' not in d:
        from .previas import gerar
        for nome_,arquivos in [('comparacao',[antes,Path(melhor['arquivo'])]),('cega',[Path(x['arquivo']) for x in ordem])]:
            if len(arquivos)==2:
                dest = pasta/nome_
                dest.mkdir()
                fotos[nome_] = gerar(P,cfg,rel,arquivos,dest)
    return memoria.salvar(p,'ensaio',plano=plano,diagnostico=l['diagnostico'],contexto=d['contexto'],usuario=d['usuario'],
        pedido=d['pedido'],versao=d['versao'],catalogo=catalogo,antes=str(antes),entrada=l['entrada'],tentativas=tentativas,
        melhor=melhor['arquivo'] if melhor else None,ordem=ordem,previas=fotos,parecer=None,
        parada='grade limitada concluída' if melhor else 'sem ganho válido, manter origem',
        custo=dict(segundos=time.monotonic()-t,tentativas=len(tentativas),sondas=0 if 'braco' in d else 4,api=0,tokens=None))
