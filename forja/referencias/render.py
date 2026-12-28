"""Referências em leitura. Usa o WAD e o rasterizador de base ver, sem construir Projeto."""
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image

from .. import formatos as fm, qualidade, visao
from ..base import RAIZ, banco, cor, ver
from ..estilo import pintura_do_atlas
from ..estudo import arquivo_do, campeoes, folhas, nome
from . import prancha, angulos
from .animacoes import preferida

CACHE = RAIZ/'.cache/referencias'
LIMITES = ['Projeção ortográfica, câmera do jogo aproximada a 56°, escala de apresentação.',
           'Textura difusa e recorte alfa aproximado. Sem iluminação dinâmica, shaders animados, emissão e partículas.']
LIMITES_VISAO = ['Visão computacional mede a imagem de cada vista já recortada, só nas vistas e quadros pedidos: área, centro, largura e altura são do recorte. Compare na mesma vista e perto do mesmo px_por_m.',
                 'Visão computacional do atlas cobre só os texels usados pelos triângulos à vista na primeira vista em que o material aparece. Indício para abrir a imagem, sem faixa da Riot.']


def hash_de(dados):
    return sha256(dados).hexdigest()


def chave(x):
    return hash_de(json.dumps(x,sort_keys=True,ensure_ascii=False,allow_nan=False).encode())


def _id(x):
    return f'{x:016x}' if isinstance(x,int) else x.lower()


class Fonte(cor.DoJogo):
    """Inclui arquivos ausentes na assinatura. Um material que reaparece invalida o resultado."""
    def __init__(self,wad):
        super().__init__(wad)
        self.lidos = {}

    def bytes(self,x):
        try:
            b = super().bytes(x)
        except KeyError:
            self.lidos[_id(x)] = None
            raise
        self.lidos[_id(x)] = hash_de(b)
        return b


def _valido(info):
    for r in info['fontes']:
        wad = fm.Wad(r['pacote'])
        for k,h in r['arquivos'].items():
            try:
                atual = hash_de(wad.ler(int(k,16) if len(k)==16 and all(c in '0123456789abcdef' for c in k) else k))
            except KeyError:
                atual = None
            if atual!=h:
                return False
    return True


def _recorte(im,K,X,E,foco):
    if not foco:
        caixa = im.getbbox()
        if not caixa:
            raise ValueError('material sem pixels visíveis')
        return im.crop(caixa),caixa[:2]
    p = qualidade.partes(E)
    def ombro(l):
        i = p['cot'+l]
        return int(E.pai[i]) if i is not None and E.pai[i]>=0 else None
    areas = {'ombros':[ombro('E'),ombro('D')], 'cabeca':[p['cabeca']], 'tronco':[p['peito'],p['quadril']]}
    for s,l in [('esquerdo','E'),('direito','D')]:
        areas['braco_'+s] = [ombro(l),p['cot'+l],p['mao'+l]]
        areas['ombro_'+s] = [ombro(l)]
    ids = areas.get(foco)
    if not ids or None in ids:
        raise ValueError(f'foco ausente no rig: {foco}')
    pos = (X @ E.bind)[ids,:3,3]
    c,s = np.cos(K.inclina),np.sin(K.inclina)
    pts = (np.c_[pos[:,0],-pos[:,2]*c-pos[:,1]*s]-K.origem)*K.px_por_m
    margem = np.ptp(E.bind[:,2,3])*K.px_por_m*.135
    caixa = np.r_[pts.min(0)-margem,pts.max(0)+margem].round().astype(int)
    if np.prod((caixa[2:]-caixa[:2]).astype(float)) > 16e6:
        raise ValueError('foco fora da escala do modelo')
    return im.crop(tuple(caixa)),caixa[:2]


def _poses(f,F,C,a,op):
    n = op['clipe']
    q = op['quadros']
    evento = None
    if op['fase']:
        from ..decisao.fase_visual import eventos
        if not n or q or op['forma']:
            raise ValueError('fase requer clipe na forma inicial e seleciona os próprios quadros')
        evento = eventos(f'{F.ch}/{F.skin}',n,op['fase'],tuple(op['janela']),
                         lado='direito' if op['foco']=='braco_direito' else 'esquerdo',detalhe=True)
        if evento['estado']!='ok':
            raise ValueError(f"evento indisponível ({evento['estado']}), informe --quadros")
        q = [i for j in evento['janelas'] for i in j['frames']]
        n = evento['folha']
    if op['video'] and not q:
        raise ValueError('selecione --quadros ou --fase para o vídeo')
    if not n:
        if q:
            raise ValueError('informe o clipe dos quadros')
        escolha = cor.parado(f,a,C)
        c = escolha['clipe']
        n = escolha['nome'].split(':')[0]
        q = [escolha['quadro']]
        E = escolha['E']
    else:
        E = cor.Esqueleto(f.arq(a['skl']))
        c = None if n=='bind' else ver._clipe(C,n)
        if c is not None and not evento:
            chaves = {id(campo):nome(h) for h,campo in C.items()}
            alternativas = folhas(C,cor.H(n)) or [c]
            por_nome = {chaves[id(campo)]:campo for campo in alternativas}
            c = por_nome[preferida(n,list(por_nome))]
    if c is None:
        if q and q!=[0]:
            raise ValueError('a pose do esqueleto não tem sequência')
        return E,c,[0],np.eye(4)[None,None,:,:].repeat(len(E),axis=1),dict(clipe='repouso',fps=None)
    arq = arquivo_do(c)
    dados = f.bytes(arq)
    T,R,S,fps,_ = fm.ler_anm(dados,E.sk)
    if fm.valor(c,'mTickDuration'):
        fps = 1/fm.valor(c,'mTickDuration')
    if evento and (evento['sha256']!=hash_de(dados) or evento['rig_sha256']!=f.lidos[_id(a['skl'])] or abs(evento['fps']-fps)>.001):
        raise ValueError('ANM, rig ou relógio diferente da medição')
    if op['amostras']:
        q = np.linspace(0,len(T)-1,min(len(T),op['amostras'])).round().astype(int).tolist()
    q = q or [0]
    if min(q)<0 or max(q)>=len(T):
        raise ValueError(f'quadros fora do clipe, use 0 a {len(T)-1}')
    return E,c,q,E.fk(T[q],R[q],S[q]) @ E.inv,dict(clipe=n,folha=next(nome(h) for h,valor in C.items() if valor is c),anm=_id(arq),fps=round(fps,5),evento=evento,total=len(T))


def _modelo(ref,wad,op):
    f = Fonte(wad)
    try:
        F = cor.Ficha(f,ref['ch'],int(ref['skin']))
        C = F.grafo()
        formas = F.formas(C)
        mostra,some = F.comeco(formas)
        a = F.aspecto()
        if op['forma']:
            forma = next((x for x in formas if x[0]==op['forma']),None)
            if not forma:
                raise ValueError('forma ausente, opções: '+', '.join(x[0] for x in formas))
            _,_,mostra,some,m,_ = forma
            if m is not None:
                a = F.aspecto(m)
        for k in ['skn','skl']:
            if not a[k] or not f.tem(a[k]):
                raise ValueError(f"{k} indisponível em {wad.name}: {a[k]}")
        E,c,q,X,pose = _poses(f,F,C,a,op)
        if len(q)*len(op['vistas'])*op['tamanho']**2>50e6:
            raise ValueError('prancha extensa, selecione um trecho menor')
        grafo = fm.campo(F.e,'SkinAnimationProperties')
        if op['material']:
            nomes = [z[0] for z in cor.ler_malha(f.arq(a['skn']))['subs']]
            if op['material'].lower() not in {k.lower() for k in nomes}:
                raise ValueError('material ausente, submalhas disponíveis: '+', '.join(nomes))
        ficha = dict(id=ref['id'],nome=ref['nome'],pacote=str(wad),arquivos=f.lidos,aspecto=a,
                     formas=[x[0] for x in formas],forma=op['forma'] or 'inicial',grafo=fm.valor(grafo,'AnimationGraphData') if grafo else None,
                     quadros=q,materiais={},faltas=[],visao=[],**pose)
        linhas = []
        for i,x in zip(q,X):
            rot = pose['clipe']
            if op['material']:
                rot += ' / '+op['material']
            if pose['fps']:
                rot += f"   ·   q{i}   ·   {1000*i/pose['fps']:.1f} ms"
            linha = dict(id=ref['id'],nome=ref['nome'],pose=rot,vistas=[])
            vis = ver._vis(F,c,i,some,mostra) if c else lambda h: h in mostra or h not in F.esconde()|some
            for v in op['vistas']:
                giro,inc = np.radians(angulos.angulo(v))
                G = np.eye(4)
                G[:2,:2] = [[np.cos(giro),-np.sin(giro)],[np.sin(giro),np.cos(giro)]]
                proj = G @ x
                material = op['material']
                def visivel(h):
                    return vis(h) and (not material or h==cor.H(material))
                K = cor.Corpo(f,a,visivel,dict(E=E,X=proj,nome='projetada'),400,inc,resolucao=op['resolucao'])
                if K.pose!='projetada':
                    raise ValueError('pose inválida, tente --clipe bind')
                d = cor.desenhar(f,F,a,K)
                for k in d['ks']:
                    sub = K.subs[k]
                    if sub not in ficha['materiais']:
                        ficha['materiais'][sub] = dict(texturas=F.cor_de(a,sub)[0],material=d['mat'][k],alfa=d['corte'].get(k))
                        if d['T'][k] is not None and not visao.falta():
                            ficha['materiais'][sub]['atlas'] = pintura_do_atlas(d['T'][k],K.uv,K.F[K.M==k])[0]
                        if material and d['T'][k] is not None:
                            ficha['cor_textura'] = prancha.cores(d['T'][k])
                ficha['faltas'] = sorted(set(ficha['faltas']+d['falta']))
                im = Image.fromarray(np.uint8(np.clip(d['im'],0,1)*255))
                im,canto = _recorte(im,K,proj,E,op['foco'])
                if not im.getbbox():
                    raise ValueError('foco sem pixels visíveis')
                fator = a['escala']/K.px_por_m
                if not visao.falta():
                    ficha['visao'].append(dict(quadro=i,vista=v,largura_px=im.width,altura_px=im.height,px_por_m=round(float(1/fator),3),medidas=visao.quadro(np.asarray(im))))
                linha['vistas'].append(dict(imagem=im,origem=np.array(K.origem)*a['escala']+np.array(canto)*fator,largura_m=im.width*fator,altura_m=im.height*fator,vista=v))
                if 'cor' not in linha:
                    linha['cor'] = prancha.cores(im)
                del K,d
            linhas.append(linha)
        if len(linhas)>1:
            prancha.alinhar(linhas)
        return ficha,linhas
    finally:
        f.fecha()


def _versao():
    fontes = [Path(m.__file__) for m in (ver,cor,fm,prancha,qualidade,angulos,visao)] + [Path(__file__)]
    fontes.append(Path(__file__).with_name('animacoes.py'))
    fontes += list((RAIZ/'forja').glob('forja_nucleo.*'))
    fontes += [RAIZ/'forja'/n for n in ('estilo.py','esqueleto.py','transformacoes.py','anatomia.py','medidas.py','estudo.py','grafo.py','nomes.py','decisao/fase_visual.py',
               'decisao/sinais.py','decisao/local.py','decisao/corrida.py','base/relatorio.py','base/medir.py')]
    return chave([hash_de(p.read_bytes()) for p in fontes]+[visao.cv2.__version__ if visao.cv2 else None])


def _json(x):
    return json.dumps(x,ensure_ascii=False,allow_nan=False,default=lambda v:v.item(),indent=2)


def _resumo(info,dir_,cache):
    fontes = info['fontes']
    dados = []
    for f in fontes:
        dados.append({k:f[k] for k in ('id','nome','forma','clipe','fps','quadros','faltas')})
        if f.get('folha'):
            dados[-1]['folha'] = f['folha']
        if f.get('evento'):
            dados[-1]['detector'] = f['evento']['detector']
        if f.get('visao'):
            dados[-1]['visao'] = f['visao'] if len(f['visao'])<=6 else 'por quadro e vista em dados.json'
    return dict(estado='ok',referencias=dados,patch=info['refs'][0]['patch'],cache=cache,
                imagem=str(dir_/'prancha.png'),detalhes=str(dir_/'dados.json'),
                camera=info['camera'],px_por_m=info['px_por_m'],foco=info['op']['foco'],limitacoes=info['limitacoes'],
                cores=info['cores'][0] if len(fontes)==1 else 'por vista inicial em dados.json',
                inspecao='Abra imagem com Read para conferir pose, recorte, materiais e oclusões.',
                video=str(dir_/'trecho.mp4') if info['op']['video'] else None)


def _video(dest,linhas,fps,fundo,tamanho,foco):
    """Codifica somente os instantes contíguos da sequência na taxa do clipe."""
    import subprocess
    from tempfile import TemporaryDirectory
    from shutil import which
    if not which('ffmpeg'):
        raise ValueError('ffmpeg indisponível')
    with TemporaryDirectory() as tmp:
        folha,_ = prancha.montar(linhas,fundo,tamanho,foco)
        h = (folha.height-8)//len(linhas)
        for i in range(len(linhas)):
            folha.crop((0,h*i,folha.width,h*(i+1))).save(Path(tmp)/f'{i:04}.png')
        subprocess.run(['ffmpeg','-loglevel','error','-y','-framerate',str(fps),'-i',str(Path(tmp)/'%04d.png'),
                        '-vf','pad=ceil(iw/2)*2:ceil(ih/2)*2','-c:v','libx264','-pix_fmt','yuv420p',
                        '-movflags','+faststart',str(dest)],check=True)


def _gerar(refs,op):
    import os
    from tempfile import TemporaryDirectory
    from ..projeto import pasta_do_jogo
    wads = campeoes()
    if any(x['wad'] not in wads for x in refs):
        raise ValueError('WAD local ausente: '+', '.join(x['wad'] for x in refs if x['wad'] not in wads))
    meta = pasta_do_jogo()/'content-metadata.json'
    patch = json.loads(meta.read_text())['version'] if meta.is_file() else None
    params = dict(refs=refs,op=op,versao=_versao(),patch_jogo=patch,
                  pacotes=[str(wads[x['wad']]) for x in refs],
                  camera={v:angulos.angulo(v) for v in op['vistas']})
    if banco.BANCO.is_file():
        params['catalogo'] = [(p.stat().st_size,p.stat().st_mtime_ns) for p in
            (banco.BANCO,Path(str(banco.BANCO)+'-wal')) if p.exists()]
    base = CACHE/chave(params)
    idx = base/'atual'
    if idx.exists():
        try:
            d = base/idx.read_text()
            info = json.loads((d/'dados.json').read_text())
            if _valido(info) and all(hash_de((d/k).read_bytes())==v for k,v in info['saidas'].items()):
                return _resumo(info,d,True)
        except (ValueError,OSError,KeyError):
            pass
    fontes,linhas = [],[]
    for ref in refs:
        fonte,itens = _modelo(ref,wads[ref['wad']],op)
        fontes.append(fonte)
        linhas.extend(itens)
    temporal = len(refs)==1 and len(linhas)>1 and len(op['vistas'])==1
    montar = prancha.sequencia if temporal else prancha.montar
    im,escala = montar(linhas,op['fundo'],op['tamanho'],op['foco'])
    limites = list(LIMITES)
    if not patch or patch!=refs[0]['patch']:
        limites.append('patch do jogo ausente ou diferente do catálogo')
    if any(x['faltas'] for x in fontes):
        limites.append('materiais sem textura legível foram omitidos, confira faltas')
    if 'jogo' in op['vistas']:
        limites.append('O enquadramento amplia o modelo para leitura e não reproduz o zoom do cliente.')
    limites += [f'Visão computacional indisponível: {motivo}'] if (motivo := visao.falta()) else LIMITES_VISAO
    if op['foco']:
        limites.append('recorte projetado pelos ossos, inclui possíveis oclusões')
    info = params | dict(fontes=fontes,cores=[x['cor'] for x in linhas],px_por_m=escala,limitacoes=limites)
    d = base/chave([x['arquivos'] for x in fontes])
    d.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=base) as tmp:
        t = Path(tmp)
        im.save(t/'prancha.png')
        if op['video']:
            f = fontes[0]
            if len(fontes)>1 or len(linhas)<2 or any((b-a)%f['total']!=1 for a,b in zip(f['quadros'],f['quadros'][1:])):
                raise ValueError('vídeo exige uma referência e quadros consecutivos de uma ocorrência')
            _video(t/'trecho.mp4',linhas,f['fps'],op['fundo'],op['tamanho'],op['foco'])
        info['saidas'] = {p.name:hash_de(p.read_bytes()) for p in t.iterdir()}
        (t/'dados.json').write_text(_json(info))
        for arq in t.iterdir():
            os.replace(arq,d/arq.name)
        (t/'atual').write_text(d.name)
        os.replace(t/'atual',idx)
    return _resumo(info,d,False)


def renderizar(*ids,vistas='frente,3q,jogo',idioma='pt_BR',clipe=None,quadros=None,foco=None,
               fase=None,janela=None,forma=None,material=None,fundo='neutro',tamanho=460,video=False,amostras=None):
    from .busca import resolver
    from ..decisao.local import intervalo
    refs = {}
    try:
        for nome in ids:
            ref = resolver(nome,idioma)
            refs[ref['id']] = ref
        if not refs:
            raise ValueError('informe um ID do catálogo')
        if not all(x.get('tem_malha') for x in refs.values()):
            raise ValueError('sem geometria registrada no catálogo para '+', '.join(k for k,x in refs.items() if not x.get('tem_malha')))
        vistas = angulos.expandir(vistas)
        if amostras is not None and (not clipe or clipe=='bind' or quadros or fase or video or amostras<1):
            raise ValueError('amostras requer um clipe, contagem positiva e nenhum outro seletor de tempo')
        if isinstance(quadros,str):
            quadros = [int(i) for i in quadros.split(',')]
        if janela and not fase:
            raise ValueError('especifique --fase clipe ou o apoio para aplicar a janela')
        if fundo not in prancha.FUNDOS or not 180<=tamanho<=900:
            raise ValueError('fundo desconhecido ou tamanho fora de 180 a 900')
        op = dict(vistas=vistas,clipe=clipe,amostras=amostras,quadros=quadros,foco=foco,fase=fase,
                  janela=intervalo(janela or (0,1)),forma=forma,material=material,fundo=fundo,
                  tamanho=tamanho,video=video,resolucao=min(1000,max(420,tamanho*(2 if foco else 1)+120)))
        return _gerar(list(refs.values()),op)
    except (OSError,SystemExit,ValueError,KeyError,StopIteration,RuntimeError) as exc:
        return dict(estado='indisponível',referencias=list(refs.values()),motivo=str(exc) or 'BIN sem dados da skin',imagem=None)
