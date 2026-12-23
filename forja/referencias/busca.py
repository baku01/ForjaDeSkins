"""Pesquisa independente de projetos. O ID de retomada é personagem/slot."""
from difflib import SequenceMatcher
from functools import lru_cache
import hashlib
import json
import re
import sqlite3
import unicodedata

from .. import formatos as fm, projeto
from ..base import banco


def normalizar(texto):
    s = unicodedata.normalize('NFKD', str(texto).casefold())
    return ' '.join(re.findall(r'[a-z0-9]+', ''.join(c for c in s if not unicodedata.combining(c))))


@lru_cache(3)
def _ler_wad(arquivo, local, patch, tamanho, alterado):
    """Carrega duas entradas do plugin. A cache em memória acompanha patch e arquivo."""
    wad = fm.Wad(arquivo)
    prefixo = f'plugins/rcp-be-lol-game-data/global/{local}/v1/'
    raw = wad.ler(prefixo+'skins.json')
    dados = json.loads(raw)
    nomes, etapas = {},{}
    for x in dados.values() if isinstance(dados,dict) else dados:
        nomes[x['id']] = x['name']
        for etapa in (x.get('questSkinInfo') or {}).get('tiers') or []:
            if etapa['id']!=x['id']:
                etapas[etapa['id']] = x['id']
        for c in (x.get('chromas') or []) + ((x.get('questSkinInfo') or {}).get('tiers') or []):
            if c.get('name'):
                nomes.setdefault(c['id'],c['name'])
    try:
        linhas = {str(l['id']):l['name'].strip() for l in json.loads(wad.ler(prefixo+'skinlines.json'))}
    except KeyError:
        linhas = {}
    return nomes, linhas, etapas, dict(arquivo=arquivo.name,entrada=prefixo+'skins.json',
                                sha256=hashlib.sha256(raw).hexdigest(),patch_instalado=patch)


def _locais(patch, idioma):
    local = idioma.lower().replace('-','_')
    if local not in ('pt_br','en_us'):
        raise ValueError('idiomas disponíveis: pt_BR, en_US')
    try:
        jogo = projeto.pasta_do_jogo()
        versao = json.loads((jogo/'content-metadata.json').read_text())['version']
        if not patch or not versao or patch!=versao:
            return {},{},{},dict(aviso='Patch do jogo e do catálogo sem correspondência. Usando nomes do catálogo.',
                              patch_instalado=versao)
        p = jogo.parent/'Plugins/rcp-be-lol-game-data/pt_BR-assets.wad'
        m = p.stat()
        return _ler_wad(p,'pt_br',versao,m.st_size,m.st_mtime_ns)
    except (SystemExit,OSError,KeyError,ValueError,RuntimeError,ImportError):
        return {},{},{},dict(aviso='Metadados pt_BR indisponíveis. Usando nomes locais do catálogo.')


_SELECT = '''SELECT s.ch,s.skin,s.id AS id_riot,s.nome,s.chroma,s.pai,s.linha,s.etiquetas,
    s.tem_malha,k.wad,k.papel FROM skins s JOIN campeoes k ON k.ch=s.ch '''
_ID = re.compile(r'([a-z0-9_]+)/([0-9]{1,5})|([0-9]{1,10})',re.I)


# Formas conhecidas em WADs compartilhados. Um arquivo irmão também pode ser
# uma invocação. Fora desse conjunto, conserve a categoria incerta do catálogo.
_FORMAS = {'shyvanadragon':('shyvana dragao','shyvana dragon'),
           'nidaleecougar':('nidalee puma','nidalee cougar'),
           'elisespider':('elise aranha','elise spider'),
           'gnarbig':('mega gnar','gnar grande')}


def _catalogo(texto):
    if not banco.BANCO.is_file():
        raise ValueError('Falta lol.sqlite. Com o jogo instalado, prepare ./f base catalogo')
    meta = banco.consultar("SELECT valor FROM meta WHERE chave='patch'")
    patch = meta[0]['valor'] if meta else None
    ident = _ID.fullmatch(texto)
    if ident and ident[3]:
        rows = banco.consultar(_SELECT+"WHERE k.papel='campeao' AND s.id=?",int(ident[3]))
    elif ident:
        rows = banco.consultar(_SELECT+'WHERE s.ch=? AND s.skin=?',ident[1].lower(),int(ident[2]))
    else:
        q = normalizar(texto)
        forma = next((k for k,v in _FORMAS.items() if q==k or q in v),None)
        if forma:
            rows = banco.consultar(_SELECT+"WHERE k.papel='forma_ou_invocacao' AND s.ch=?",forma)
        else:
            rows = banco.consultar(_SELECT+"WHERE k.papel='campeao'")
    return rows, patch, bool(ident)


def _ficha(x, nomes, linhas, etapas, idioma):
    tipo = x['papel'] if x['papel']!='campeao' else (
        'chroma' if x['chroma'] else 'forma_alternativa' if x['pai'] is not None
        else 'campeao' if x['skin']==0 else 'skin')
    pai = x['pai']
    if x['id_riot'] in etapas:
        tipo,pai = 'forma_alternativa',etapas[x['id_riot']]%1000
    if x['ch'] in _FORMAS:
        tipo = 'transformacao'
    chave = f"{x['ch']}/{x['skin']}"
    pt = nomes.get(x['id_riot'])
    en = x['nome']
    nome = pt if idioma.lower().startswith('pt') and pt else en or pt
    return dict(id=chave,id_riot=x['id_riot'],ch=x['ch'],skin=x['skin'],nome=nome or chave,
                nome_en=en,tipo=tipo,wad=x['wad'],tem_malha=bool(x['tem_malha']),
                pai=f"{x['ch']}/{pai}" if pai is not None else None,
                linhas=[linhas[i] for i in (x['linha'] or '').split(',') if linhas.get(i)])


def _similaridade(q, nome):
    """Correção local de uma grafia. Filtra antes de alinhar caracteres."""
    if not nome:
        return 0
    if q==nome:
        return 1
    if q in nome:
        return .87 + .11*len(q)/len(nome)
    if len(q)<4 or abs(len(q)-len(nome))>max(len(q),len(nome))*.43:
        return 0
    comp = SequenceMatcher(None,q,nome)
    return .93*comp.ratio() if comp.quick_ratio()>.77 else 0


def _pontuar(q,x,nomes,linhas):
    ch = normalizar(x['ch'])
    nomes_skin = [normalizar(n) for n in (nomes.get(x['id_riot']),x['nome']) if n]
    if x['ch'] in _FORMAS:
        return .98,'transformação do campeão'
    if q in nomes_skin:
        return 1,'nome exato'
    if q==ch:
        return (.99 if x['skin']==0 else .86),'campeão'
    pontos = max((_similaridade(q,n) for n in nomes_skin),default=0)
    motivo = 'nome parcial' if any(q in n for n in nomes_skin) else 'grafia aproximada'
    for n in nomes_skin:
        sem_ch = ' '.join(k for k in n.split() if k!=ch)
        if q==sem_ch:
            return .99,'nome sem campeão'
        valor = _similaridade(q,sem_ch)
        if valor>pontos:
            pontos = valor
            if q+'s'==sem_ch:
                motivo = 'sem campeão, plural no catálogo'
            else:
                motivo = 'nome parcial, sem campeão' if q in sem_ch else 'grafia aproximada, sem campeão'
    temas = [linhas.get(i,'') for i in (x['linha'] or '').split(',')]
    temas += re.findall(r'skinline:([^,]+)',x['etiquetas'] or '')
    if any(q==normalizar(t) for t in temas) and pontos<.95:
        return .95,'linha temática'
    return pontos,motivo


def _dorsais():
    """Indícios numéricos para abrir imagens. Não inferir ancoragem por tema."""
    return banco.consultar("""SELECT c.ch,m.skin,c.cadeia,c.gomos,c.amp_ponta,c.conteudo
        FROM cadeias c JOIN medidas m ON m.conteudo=c.conteudo AND m.ch=c.ch
        JOIN campeoes k ON k.ch=c.ch JOIN skins s ON s.ch=c.ch AND s.skin=m.skin
        WHERE k.papel='campeao' AND s.chroma=0 AND s.tem_malha=1 AND m.skin>0
        AND c.tipo='asa' AND c.categoria='corre' AND m.aditivo=0 AND c.gomos>=4
        AND c.giro_ponta>5 AND c.amp_ponta>5
        AND c.cadeia NOT LIKE '%head%' AND c.cadeia NOT LIKE '%hair%'
        ORDER BY c.gomos DESC,c.ch,m.skin,c.cadeia,c.conteudo""")


def buscar(texto, idioma='pt_BR', top=5):
    texto = str(texto).strip()
    q = normalizar(texto)
    if not q or not isinstance(top,int) or not 1<=top<=50:
        raise ValueError('informe o termo e um limite entre 1 e 50')
    out = dict(consulta=texto,candidatos=[])
    dorsal = q in {'asa','asas','wing','wings'} or bool(re.search(r'\b(?:dorsais|dorsal)\b',q))
    try:
        rows,patch,ident = _catalogo(texto)
        cadeias = _dorsais() if dorsal and not ident else None
    except (sqlite3.Error,ValueError) as exc:
        return out | dict(estado='catálogo indisponível',motivo=str(exc))
    nomes,linhas,etapas,fonte = _locais(patch,idioma)
    fonte = dict(fonte,ingles='lol.sqlite/skins.nome')
    out.update(patch=patch,fonte_nomes=fonte,idioma=idioma,cobertura=len(rows))
    escolhidos = []
    if cadeias is not None:
        out.update(limite='Pré-seleção por cadeias de asa durante corrida. Confirme ancoragem dorsal e visibilidade em imagem.',
                   cadeias=len(cadeias))
        por_id = {(x['ch'],x['skin']):x for x in rows}
        vistos = set()
        for c in cadeias:
            if c['ch'] in vistos:
                continue
            vistos.add(c['ch'])
            x = por_id[c['ch'],c['skin']]
            escolhidos.append(_ficha(x,nomes,linhas,etapas,idioma) | dict(evidencia=c,motivo='asa articulada candidata'))
        out['campeoes_elegiveis'] = len(vistos)
    else:
        ranking = []
        campeao = not ident and any(x['ch']==q for x in rows)
        for x in rows:
            if campeao and x['ch']!=q:
                continue
            pontos,motivo = (1,'identificador exato') if ident else _pontuar(q,x,nomes,linhas)
            if pontos>=.70:
                ranking.append((pontos,motivo,x))
        # Se o nome não especifica a cor, não deixe dezenas de chromas
        # com o mesmo nome ocultarem uma segunda skin plausível.
        ranking.sort(key=lambda t:(t[0]<.99 and bool(t[2]['chroma']),-t[0],t[2]['skin'],t[2]['ch']))
        for pontos,motivo,x in ranking[:top]:
            escolhidos.append(_ficha(x,nomes,linhas,etapas,idioma) | dict(motivo=motivo))
    out['candidatos'] = escolhidos[:top]
    return out | dict(estado='ok' if escolhidos else 'sem correspondência')


def resolver(id, idioma='pt_BR'):
    """Resolve apenas identificadores inequívocos, sem pesquisa aproximada implícita."""
    if not _ID.fullmatch(str(id).strip()):
        raise ValueError('use o ID personagem/slot ou o ID numérico devolvido pela busca')
    r = buscar(id,idioma,2)
    if len(r['candidatos'])!=1:
        raise ValueError(r.get('motivo',f'ID não encontrado ou ambíguo: {id}'))
    return r['candidatos'][0] | dict(patch=r['patch'],fonte_nomes=r['fonte_nomes'])
