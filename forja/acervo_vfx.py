"""Acervo de efeitos por slot (personagem/skin), lido dos BIN do cliente instalado, inclusive de slot sem malha e de personagem auxiliar.

  preparar(db)                    cria em `idx` as tabelas que faltam. Nunca apaga nada: pesquisar também passa por aqui
  indexar(db, slot)               lê o que falta do slot -> dict compacto: estado, lacunas e contagens. Sem commit, rollback nem executescript: a transação é de quem chama
  consultar(db, slot, **opcoes)   -> dict JSON com o que foi pedido. Só lê o índice. Abre o WAD apenas com `fase`, `completo`, `previa` ou clipe que a base não mediu

`db`: base principal só de leitura, com `idx` anexado e gravável. `slot`: linha de `skins` (usa `ch` e `skin`).
  limpar(db)                      tira o conteúdo que nenhum slot da versão atual usa. Só a pedido de quem mantém o índice

Opções de `consultar`: clipe (nome ou hash), osso, lado ('esquerdo'/'direito'), fase (clipe, apoio_direito, apoio_esquerdo), inicio e fim (frações de 0 a 1 da fase, ou do clipe inteiro sem fase, a mesma
conta de `acervo_movimento`), quadro_inicio e quadro_fim (a janela em quadros do clipe, inclusive, no lugar das frações), componente (trecho de nome, papel ou faceta), top (itens por lista),
completo (campos crus dos sistemas escolhidos, do WAD), previa (quantos sistemas desenhar, até 4), reversos (que outros slots têm chave para cada sistema, e quem mais usa os recursos dele).

Com janela, `sistemas` e `braco.itens` só trazem o provado: disparo no trecho (acionado) ou vida conhecida que chega a ele (persistente). `condicional` e `incerto` saem à parte, com o motivo.

Evidência: E escrito no arquivo; C calculado do arquivo; S simulado pela prévia; I inferido por nome ou regra. Nada aqui foi observado no cliente. None é "não se sabe", nunca zero.
Cada conteúdo entra uma vez: BIN, sistema, material, grafo, resolvedor e esqueleto são identificados pelo hash dos próprios bytes, e o slot só aponta para eles. As medidas de `vfx_sistemas` e
`vfx_tela` ficam na base e são citadas por referência. O texto integral dos emissores fica no WAD e volta com `completo`, com o hash conferido.
"""
import hashlib
import json
import math
import re
import struct
import zlib
from collections import Counter, OrderedDict, defaultdict
from functools import lru_cache
from types import SimpleNamespace

from . import anatomia, estudo, formatos as fm
from .base.efeitos_censo import FORMAS, MISTURA, PRIMITIVAS, papel_do_nome, slot as habilidade
from .catalogo_termos import facetas, normal, termos
from .formatos import H, percorrer
from .projeto import hashes

VERSAO = 'acervo_vfx/1'
TABELAS = dict(
    acvfx_item='(id INTEGER PRIMARY KEY, conteudo BLOB NOT NULL UNIQUE, tipo TEXT NOT NULL, nome TEXT, emissores INTEGER, dados BLOB NOT NULL)',
    acvfx_bin='(id INTEGER PRIMARY KEY, conteudo BLOB NOT NULL UNIQUE)',
    acvfx_bin_item='(bin INTEGER, h INTEGER, item INTEGER, PRIMARY KEY(bin, h)) WITHOUT ROWID',
    acvfx_usa='(recurso INTEGER, item INTEGER, PRIMARY KEY(recurso, item)) WITHOUT ROWID',
    acvfx_slot='(id INTEGER PRIMARY KEY, ch TEXT, skin INTEGER, versao TEXT, estado TEXT, wad TEXT, marca TEXT, skl INTEGER, resumo TEXT, UNIQUE(ch, skin))',
    acvfx_slot_bin='(slot INTEGER, ordem INTEGER, bin INTEGER, caminho INTEGER, PRIMARY KEY(slot, ordem)) WITHOUT ROWID')
INDICES = dict(acvfx_por_item='acvfx_bin_item(item)', acvfx_por_bin='acvfx_slot_bin(bin)')

_RECURSO = re.compile(rb'(?i)assets/[ -~]{1,240}?\.(?:tex|dds|scb|sco|skn|skl|anm)')
_DONO = re.compile(r'characters/([^/]+)/skins/(base|skin(\d+))/', re.I)
HASH, WAD, LINK = 17, 18, 132                                                 # tipos de campo cujo número é um nome, um arquivo ou outra entrada
CHAVES = {H(k): v for k, v in dict(mMissileEffectKey='missil', mHitEffectKey='impacto', mAfterEffectKey='depois').items()}
CHAVE = {H('effectKey'), H('mEffectKey'), *CHAVES, 0xb4222185}                   # o último, sem nome público, é do BasicSkinAugment

# frases que se repetem em todo registro: com elas o zlib acerta já no primeiro byte
_ZD = ('"sistemas":"caminho":"Characters//Skins/Skin/Particles/","som":"Play_sfx_","emissores":[{"nome":"","forma":"quad de frente","forma":"quad solto","forma":"malha","forma":"malha no corpo",'
       '"nasce_em":"ponto deslocado","nasce_em":"sorteio","nasce_em":"esfera","nasce_em":"cilindro","mistura":1,"mistura":4,"unica":1,"taxa":1.0,"espera_s":"emissor_s":"vida_s":"solta_s":"preso":1.0,'
       '"desloca":[0.0,0.0,0.0],"vel":[0.0,0.0,0.0],"acel":"arrasto":"gira":"orienta":1,"tam":[100.0,100.0,100.0],"tam_sorteio":[[0.5,1.0]],"cresce":"cores":[[0.0,"#ffffff",1.0],[1.0,"#000000",0.0]],'
       '"passe":"importancia":"chao":1,"quadros":4,"rola":1,"erosao":1,"distorce":1,"filhos":["submalhas":['
       '"recursos":{"textura":"assets/characters/skins/base/particles/_mult.tex","mult":"","rampa":"","erosao":"","malha":".scb"}},{"nome":"').encode()


# ------------------------------------------------------------------ miudezas
class _Cache:
    """Os últimos `n` por uso. A chave é sempre conteúdo ou arquivo com data, nunca id de linha: quem chama pode desfazer a transação."""

    def __init__(self, n):
        self.n, self.d = n, OrderedDict()

    def pega(self, k):
        if k in self.d:
            self.d.move_to_end(k)
            return self.d[k]

    def guarda(self, k, v):
        self.d[k] = v
        self.d.move_to_end(k)
        while len(self.d) > self.n:
            self.d.popitem(last=False)
        return v


_PACOTES, _BINS, _PREVIAS = _Cache(2), _Cache(384), _Cache(16)


def esquecer():
    """Esquece o que está em memória: WADs abertos, BINs e prévias."""
    for c in (_PACOTES, _BINS, _PREVIAS):
        c.d.clear()


def _embala(x):
    z = zlib.compressobj(9, zdict=_ZD)
    return z.compress(json.dumps(x, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()) + z.flush()


def _abre(b):
    return json.loads(zlib.decompressobj(zdict=_ZD).decompress(b))


def _digere(*b):
    h = hashlib.blake2b(VERSAO.encode(), digest_size=12)                       # conteúdo lido por outra versão é outro item
    for x in b:
        h.update(x)
    return h.digest()


def _n(x):
    """Quatro algarismos; o que não é número finito vira None"""
    return float(f'{x:.4g}') if isinstance(x, (int, float)) and math.isfinite(x) else None


def _sinal(h):
    return h - (1 << 64) if h >> 63 else h


def _arq(x):
    """Hash do caminho, venha ele escrito ou já em número"""
    return x if isinstance(x, int) else fm.hash_caminho(x.lower())


@lru_cache(1)
def _tem_nomes():
    return all(hashes(f, baixar=False).exists() for f in estudo.CLASSES)


@lru_cache(20000)
def _nome(h):
    """Nome público do hash; sem dicionário local fica o hexadecimal, sem baixar nada"""
    return None if h is None else h if isinstance(h, str) else estudo.nome(h) if _tem_nomes() else f'{h:08x}'


# ------------------------------------------------------------------ BIN em fatias: só vira objeto o que ainda não está no índice
def _cortar(d):
    """-> (versão, ligados, [(classe, hash, corpo sem o hash)]). O corpo é o que identifica o conteúdo: a mesma ficha com outro nome de entrada é a mesma ficha."""
    try:
        if d[:4] != b'PROP':
            raise ValueError('BIN sem PROP')
        versao, p, links = *struct.unpack_from('<I', d, 4), 8, []
        if versao >= 2:
            n, p = *struct.unpack_from('<I', d, p), p + 4
            for _ in range(n):
                k, = struct.unpack_from('<H', d, p)
                links.append(d[p + 2:p + 2 + k].decode())
                p += 2 + k
        n, p = *struct.unpack_from('<I', d, p), p + 4
        classes, p, r = struct.unpack_from(f'<{n}I', d, p), p + 4 * n, []
        for c in classes:
            tam, h = struct.unpack_from('<II', d, p)
            if tam < 6 or p + 4 + tam > len(d):
                raise ValueError('entrada passa do fim do BIN')
            r.append((c, h, d[p + 8:p + 4 + tam]))
            p += 4 + tam
        return versao, links, r
    except (struct.error, UnicodeDecodeError) as e:
        raise ValueError(f'BIN truncado: {e}') from None


def _entradas(versao, E):
    """Só estas entradas, lidas pelo núcleo. E: [(classe, hash, corpo)] -> [Entrada]"""
    if not E:
        return []
    mini = b'PROP' + struct.pack('<I', versao) + (b'\0' * 4 if versao >= 2 else b'') + struct.pack(f'<I{len(E)}I', len(E), *(c for c, _, _ in E))
    return fm.Bin(mini + b''.join(struct.pack('<II', len(b) + 4, h) + b for _, h, b in E)).entradas


class _Pacote:
    """WAD de um personagem, com o hash de cada arquivo já lido."""

    def __init__(self, caminho):
        self.caminho, self.w, self.digest = caminho, fm.Wad(caminho), {}

    def ler(self, k):
        d = self.w.ler(k)
        self.digest[k] = _digere(d)
        return d

    def hash(self, k):
        if k not in self.digest:
            self.ler(k)
        return self.digest[k]


def _wad(db, ch):
    """-> (nome do WAD, caminho, marca). O nome vem de `campeoes`: a invocação mora no WAD do dono."""
    r = db.execute('select wad from campeoes where ch=?', (ch,)).fetchone()
    nome = r[0] if r else ch
    p = estudo.wad_catalogo(nome)
    s = p.stat()
    return nome, p, f'{p.name}:{s.st_size}:{s.st_mtime_ns}'


def _pacote(p, marca):
    return _PACOTES.pega(marca) or _PACOTES.guarda(marca, _Pacote(p))


# ------------------------------------------------------------------ campos -> dados simples
def _c(o, nomes):
    """{nome: Campo} dos campos pedidos. nomes: {hash: nome}"""
    return {nomes[f.hash]: f for f in (o.dado if o is not None and isinstance(o.dado, list) else ()) if isinstance(f, fm.Campo) and f.hash in nomes}


def _tab(s):
    return {H(x): x for x in s.split()}


def _v(d, n, padrao=None):
    x = d[n].dado if n in d else padrao
    return x[0] if isinstance(x, tuple) and len(x) == 2 and x[1] is True else x      # nome que o cliente novo grava como (hash de 64 bits, marca)


def _sem_vazio(d):
    return {k: v for k, v in d.items() if v is not None and v != [] and v != {} and v != ''}


def _cru(o):
    """Estrutura qualquer do BIN em JSON: classe em '_', campo pelo hash, e '#xxxxxxxx' no que é nome e não número. Serve às condições, que são árvores de forma livre."""
    if isinstance(o, fm.Campo):
        d, nome = o.dado, o.tipo in (HASH, WAD, LINK) or getattr(o, 'item', 0) in (HASH, WAD, LINK)
        if o.classe:
            return {'_': o.classe, **{str(f.hash): _cru(f) for f in d or [] if isinstance(f, fm.Campo)}}
        return [_cru(x) if not (nome and isinstance(x, int)) else f'#{x:08x}' for x in d] if isinstance(d, list) else f'#{d:08x}' if nome and isinstance(d, int) else _cru(d)
    if isinstance(o, tuple) and len(o) == 2 and o[1] is True:
        return f'#{o[0]:016x}'
    if isinstance(o, (list, tuple)):
        return [_cru(x) for x in o]
    return _n(o) if isinstance(o, float) else o if o is None or isinstance(o, (int, str, bool)) else str(o)


def _dizer(x):
    """`_cru` com os nomes públicos no lugar dos hashes"""
    if isinstance(x, dict):
        return {**({'tipo': _nome(x['_'])} if '_' in x else {}), **{_nome(int(k)): _dizer(v) for k, v in x.items() if k != '_'}}
    if isinstance(x, list):
        return [_dizer(y) for y in x]
    return _nome(int(x[1:], 16)) if isinstance(x, str) and re.fullmatch('#[0-9a-f]{8}', x) else x


def _hashes_de(x):
    """Todos os nomes em hash citados numa estrutura `_cru`"""
    if isinstance(x, dict):
        x = list(x.values())
    if isinstance(x, list):
        return {h for y in x for h in _hashes_de(y)}
    return {int(x[1:], 16)} if isinstance(x, str) and re.fullmatch('#[0-9a-f]{8}', x) else set()


# ------------------------------------------------------------------ emissor e sistema
_VX = _tab('constantValue dynamics')
_DIN = _tab('times values probabilityTables')
_PROB = _tab('keyValues')


def _lista(x):
    return x if isinstance(x, list) else [x]


def _valor(f):
    """ValueX -> (constante, instantes, valores, sorteio [[menor, maior] ou None por componente]). O sorteio MULTIPLICA o valor."""
    if f is None:
        return None, None, None, None
    if not isinstance(f.dado, list) or f.dado and not isinstance(f.dado[0], fm.Campo):
        return _lista(f.dado), None, None, None
    d = _c(f, _VX)
    c, y, t, s = _v(d, 'constantValue'), None, None, None
    if 'dynamics' in d:
        q = _c(d['dynamics'], _DIN)
        t, y = _v(q, 'times') or None, [_lista(v) for v in _v(q, 'values') or []] or None
        s = [[_n(min(k)), _n(max(k))] if (k := _v(_c(p, _PROB), 'keyValues')) else None for p in _v(q, 'probabilityTables') or []]
        s = s if any(s) else None
        if not t or not y or len(t) != len(y):
            t = y = None
    return _lista(c) if c is not None else y[0] if y else None, t, y, s


def _hexa(c):
    return '#%02x%02x%02x' % tuple(round(min(max(v, 0.), 1.) * 255) for v in c[:3])


def _cores(nasce, vida):
    """Cor de nascença x cor ao longo da vida, SEM a textura -> ([[fração da vida, cor, opacidade]] no começo, no auge e no fim, maior canal)."""
    if nasce[0] is None and vida[0] is None:
        return None, None
    n = (nasce[0] or [1.] * 4) + [1.] * 4
    t, y = (vida[1], vida[2]) if vida[1] else ([0.], [vida[0] or [1.] * 4])
    p = [[max(a * b, 0.) for a, b in zip(n[:4], (v + [1.] * 4)[:4])] for v in y]
    k = max(range(len(p)), key=lambda i: max(p[i][:3]) * min(p[i][3], 1.))
    return [[_n(t[i]), _hexa(p[i]), _n(min(p[i][3], 1.))] for i in sorted({0, k, len(p) - 1})], _n(max(max(c[:3]) for c in p))


_EM = _tab('emitterName primitive SpawnShape blendMode particleLifetime rate isSingleParticle lifetime timeBeforeFirstEmission particleLinger emitterLinger period timeActiveDuringPeriod bindWeight '
           'EmitterPosition birthVelocity velocity worldAcceleration acceleration birthAcceleration birthDrag drag birthOrbitalVelocity birthRotationalVelocity0 birthRotation0 isDirectionOriented birthScale0 '
           'scale0 isUniformScale birthColor Color pass importance isGroundLayer useNavmeshMask disabled texture particleColorTexture textureMult alphaErosionDefinition paletteDefinition '
           'distortionDefinition reflectionDefinition fieldCollectionDefinition childParticleSetDefinition numFrames texDiv birthUvScrollRate particleUVScrollRate emitterUvScrollRate CustomMaterial '
           'materialOverrideDefinitions Audio Filtering FlexShapeDefinition falloffTexture emissionMeshName emissionSurfaceDefinition isLocalOrientation particleIsLocalOrientation ChanceToNotExist '
           'MaximumRateByVelocity isFollowingTerrain renderPhaseOverride')
_SUB = dict(textureMult='mult', alphaErosionDefinition='erosao', paletteDefinition='paleta', distortionDefinition='normal', reflectionDefinition='reflexo', primitive='malha', emissionSurfaceDefinition='emite_de')
_FIM = dict(scb='malha', sco='malha', skn='malha', skl='esqueleto', anm='animacao')
_FORMA = _tab('emitOffset radius height Size')
_OV = _tab('subMeshName baseTexture transitionTexture Material priority transitionSample')
_SUBMALHAS, _TRAVA, _FILHO, _OSSOS = {H('mSubmeshesToDraw'), H('mSubmeshesToDrawAlways')}, H('mLockMeshToAttachment'), {H('effectKey'), H('effect')}, H('boneToSpawnAt')


def _trocas(f):
    """materialOverrideDefinitions: o efeito troca a textura ou o material do corpo enquanto vive"""
    return [_sem_vazio(dict(submalha=_v(d, 'subMeshName'), textura=_v(d, 'baseTexture'), transicao=_v(d, 'transitionTexture'), material=_v(d, 'Material'), prioridade=_v(d, 'priority')))
            for d in (_c(x, _OV) for x in f.dado or [])]


def _emissor(e):
    """Ficha estática de um emissor. Falta de campo fica fora do dict: o jogo não grava o que está no valor de fábrica."""
    d = _c(e, _EM)
    V = {k: _valor(d.get(k)) for k in ('particleLifetime', 'rate', 'bindWeight', 'birthScale0', 'scale0', 'birthColor', 'Color', 'EmitterPosition')}
    pr, forma, vida, taxa = d.get('primitive'), d.get('SpawnShape'), V['particleLifetime'], V['rate']
    seis = lambda v: None if v is None else [_n(x) for x in v]
    um = lambda n: _n(_v(d, n)) if n in d and not isinstance(_v(d, n), list) else (seis(_valor(d.get(n))[0]) or [None])[0]
    vetor = lambda *n: next((seis(c) for k in n if k in d and (c := _valor(d[k])[0]) and any(c)), None)
    sinal = lambda n: 1 if _v(d, n) else None
    r, rec = {}, {}
    for k, papel in (('texture', 'textura'), ('particleColorTexture', 'rampa'), ('falloffTexture', 'queda'), ('emissionMeshName', 'emite_de')):
        if _v(d, k):
            rec[papel] = _v(d, k)
    for k, papel in _SUB.items():
        for f in percorrer(d[k]) if k in d else ():
            if isinstance(f.dado, str) and '.' in f.dado[-5:] or f.tipo == WAD and f.dado:
                fim = f.dado.rsplit('.', 1)[-1].lower() if isinstance(f.dado, str) else ''
                rec.setdefault(_FIM.get(fim, papel), f.dado)
            elif k == 'primitive' and f.hash in _SUBMALHAS:
                r.setdefault('submalhas', []).extend(x for x in f.dado or [] if x not in r['submalhas'])
            elif k == 'primitive' and f.hash == _TRAVA and f.dado:
                r['malha_presa'] = 1
    if forma is not None:
        q = _c(forma, _FORMA)
        r['desloca'] = seis(_valor(q.get('emitOffset'))[0])
        r['area_de_nascer'] = _sem_vazio(dict(raio=_n(_v(q, 'radius')), altura=_n(_v(q, 'height')), caixa=seis(_v(q, 'Size'))))
    if 'childParticleSetDefinition' in d:
        P = list(percorrer(d['childParticleSetDefinition']))
        r['filhos'] = [f.dado for f in P if f.hash in _FILHO and f.dado]
        r['filhos_osso'] = [x for f in P if f.hash == _OSSOS for x in _lista(f.dado) if x]
        r['filho_ao_morrer'] = 1 if any(f.hash == H('childEmitOnDeath') and f.dado for f in P) else None
    tam, curva = V['birthScale0'], V['scale0']
    if curva[1]:
        a, b = (max(map(abs, y[:1] if _v(d, 'isUniformScale') else y)) for y in (curva[2][0], curva[2][-1]))
        r['cresce'] = _n(b / a) if a > 1e-3 else None
    r['cores'], hdr = _cores(V['birthColor'], V['Color'])
    dura = um('lifetime')
    r.update(nome=_v(d, 'emitterName'), forma=PRIMITIVAS.get(pr.classe, f'{pr.classe:08x}') if pr is not None else 'quad de frente', nasce_em=FORMAS.get(forma.classe, 'outra') if forma is not None else None,
             mistura=_v(d, 'blendMode'), desligado=sinal('disabled'), unica=sinal('isSingleParticle'), taxa=_n(max(v[0] for v in taxa[2])) if taxa[2] else (seis(taxa[0]) or [None])[0],
             espera_s=um('timeBeforeFirstEmission'), emissor_s=dura if dura is None or dura >= 0 else None, vida_s=(seis(vida[0]) or [None])[0], vida_sorteio=(vida[3] or [None])[0],
             solta_s=um('particleLinger'), solta_emissor_s=um('emitterLinger'), periodo_s=um('period'), ativo_s=um('timeActiveDuringPeriod'),
             preso=(seis(V['bindWeight'][0]) or [None])[0], preso_varia=1 if V['bindWeight'][1] and len({v[0] for v in V['bindWeight'][2]}) > 1 else None, posicao=seis(V['EmitterPosition'][0]),
             vel=vetor('birthVelocity', 'velocity'), acel=vetor('worldAcceleration', 'birthAcceleration', 'acceleration'), arrasto=vetor('birthDrag', 'drag'), orbita=vetor('birthOrbitalVelocity'),
             gira=vetor('birthRotationalVelocity0'), giro=vetor('birthRotation0'), orienta=sinal('isDirectionOriented'), tam=seis(tam[0]), tam_sorteio=tam[3], hdr=hdr if hdr and hdr > 1 else None,
             passe=_v(d, 'pass'), importancia=_v(d, 'importance'), chao=sinal('isGroundLayer'), so_onde_anda=sinal('useNavmeshMask'), segue_terreno=sinal('isFollowingTerrain'),
             quadros=_v(d, 'numFrames'), folha=seis(_v(d, 'texDiv')), rola=1 if {'birthUvScrollRate', 'particleUVScrollRate', 'emitterUvScrollRate'} & d.keys() else None,
             erosao=1 if 'alphaErosionDefinition' in d else None, distorce=1 if 'distortionDefinition' in d else None, ruido=1 if 'fieldCollectionDefinition' in d else None,
             escala_com_alvo=1 if 'FlexShapeDefinition' in d else None, taxa_por_velocidade=1 if 'MaximumRateByVelocity' in d else None, some_por_sorte=um('ChanceToNotExist'),
             material=next((f.dado for f in percorrer(d['CustomMaterial']) if f.tipo == LINK), None) if 'CustomMaterial' in d else None,
             troca_no_corpo=_trocas(d['materialOverrideDefinitions']) if 'materialOverrideDefinitions' in d else None,
             som=next((f.dado for f in percorrer(d['Audio']) if isinstance(f.dado, str) and f.dado), None) if 'Audio' in d else None, filtro=_cru(d['Filtering']) if 'Filtering' in d else None, recursos=rec)
    return _sem_vazio(r)


_SI = _tab('particleName particlePath complexEmitterDefinitionData simpleEmitterDefinitionData soundOnCreateDefault soundPersistentDefault voiceOverOnCreateDefault voiceOverPersistentDefault buildUpTime '
           'overrideScaleCap visibilityRadius mIsPoseAfterimage materialOverrideDefinitions scaleDynamicallyWithAttachedBone transform')


def _sistema(x):
    d = _c(x, _SI)
    return _v(d, 'particleName'), _sem_vazio(dict(
        caminho=_v(d, 'particlePath'), som=_v(d, 'soundOnCreateDefault'), som_continuo=_v(d, 'soundPersistentDefault'), voz=_v(d, 'voiceOverOnCreateDefault'), voz_continua=_v(d, 'voiceOverPersistentDefault'),
        adianta_s=_n(_v(d, 'buildUpTime')), escala_teto=_n(_v(d, 'overrideScaleCap')), raio_visivel=_n(_v(d, 'visibilityRadius')), copia_da_pose=1 if _v(d, 'mIsPoseAfterimage') else None,
        escala_do_osso=1 if _v(d, 'scaleDynamicallyWithAttachedBone') else None, transforma=1 if 'transform' in d else None,
        troca_no_corpo=_trocas(d['materialOverrideDefinitions']) if 'materialOverrideDefinitions' in d else None,
        emissores=[_emissor(e) for k in ('complexEmitterDefinitionData', 'simpleEmitterDefinitionData') for e in _v(d, k) or []]))


def sem_fim(e):
    """O emissor não para sozinho: vida negativa, ou emissão contínua sem duração escrita (C, a mesma conta do censo)"""
    return e.get('vida_s', 1.) < 0 or not e.get('unica') and 'emissor_s' not in e


def fim(e):
    """Segundos do disparo até a última partícula, pela vida média do sorteio; None se não para sozinho"""
    return None if sem_fim(e) else e.get('espera_s', 0.) + (0. if e.get('unica') else e['emissor_s']) + e.get('vida_s', 1.) * sum(e.get('vida_sorteio') or [1., 1.]) / 2


def _limites(e):
    """O mais cedo e o mais tarde que o emissor acaba, pelos extremos do sorteio da vida. Infinito se não para sozinho"""
    if sem_fim(e):
        return math.inf, math.inf
    v, s = e.get('vida_s', 1.), e.get('vida_sorteio') or [1., 1.]
    return tuple(_nasce_ate(e) + v * x for x in (min(s), max(s)))


def _nasce_ate(e):
    """Segundos do disparo até a última partícula nascer"""
    return e.get('espera_s', 0.) + (0. if e.get('unica') else e.get('emissor_s', math.inf))


# ------------------------------------------------------------------ as outras entradas do BIN
_SK = _tab('championSkinName skinParent mResourceResolver SkinAnimationProperties skinMeshProperties idleParticlesEffects PersistentEffectConditions SkinUpgradeData SkinAudioProperties iconSquare iconCircle '
           'iconAvatar loadscreen extraCharacterPreloads objectPath')
_ML = _tab('skeleton simpleSkin texture Material materialOverride initialSubmeshToHide submesh')
_OC = _tab('effectKey boneName targetBoneName Position')
_CO = _tab('OwnerCondition SourceCondition PersistentVfxs SubmeshesToShow SubmeshesToHide')
_AU = _tab('bankUnits tagEventList name events voiceOver')
_EV = _tab('mStartFrame mEndFrame mEffectKey mParticleEventDataPairList mBoneName mTargetBoneName mIsLoop mIsKillEvent mIsDetachable mScalePlaySpeedWithAnimation mFireIfAnimationEndsEarly mShowSubmeshList '
           'mHideSubmeshList mSoundName mJointNameToOverride mJointNameToSnapTo mShow mTargetAlpha mTimeToFade SkipIfPastEndFrame')
_CL = _tab('mAnimationResourceData mAnimationFilePath mTickDuration mEventDataMap mClipDataMap')
_CLIPES = {H(x) for x in ('mClipName', 'mClipNameList', 'mTrueConditionClipName', 'mFalseConditionClipName')}
_FE = _tab('mScriptName mSpell mAnimationName castFrame missileSpeed mMissileSpec mHitBoneName mImgIconName SpellEventToAudioEventSuffix movementComponent mStartBoneName mTargetBoneName mSpeed mInitialSpeed '
           'mMinSpeed mMaxSpeed mAcceleration mMissileWidth mLifetime mTracksTarget mOffsetInitialTargetHeight mTargetHeightAugment useAnimatorFramerate')
_MA = _tab('name samplerValues TextureName texturePath dynamicMaterial textures options parameters staticSwitch switches driver')
SITUACOES = 'acionado', 'persistente', 'condicional', 'incerto'                # da mais certa para a menos
PAPEIS = dict(projetil='missil', projeteis='missil', misseis='missil', ocioso='persistente', condicao='persistente', persistentes='persistente')
LONGE = 2000.                                                                 # unidades do jogo: osso além disto foi jogado para fora de cena
MAX_FOLHAS = 8                                                                # como em acervo_movimento
FASES = 'clipe', 'apoio_direito', 'apoio_esquerdo'
EVENTOS = {H(k): v for k, v in dict(ParticleEventData='efeito', SubmeshVisibilityEventData='visibilidade', SoundEventData='som', JointSnapEventData='encaixe', IdleParticlesVisibilityEventData='ociosos',
                                    FadeEventData='opacidade').items()}


def _malha(m):
    d = _c(m, _ML)
    return _sem_vazio(dict(skl=_v(d, 'skeleton'), skn=_v(d, 'simpleSkin'), textura=_v(d, 'texture'), material=_v(d, 'Material'), esconde=re.split(r'[,\s]+', (_v(d, 'initialSubmeshToHide') or '').strip()),
                           trocas=[_sem_vazio(dict(submalha=_v(q, 'submesh'), textura=_v(q, 'texture'), material=_v(q, 'Material'))) for q in (_c(x, _ML) for x in _v(d, 'materialOverride') or [])]))


def _ociosos(L):
    return [_sem_vazio(dict(chave=_v(d, 'effectKey'), osso=_v(d, 'boneName'), alvo=_v(d, 'targetBoneName'), posicao=[_n(v) for v in _v(d, 'Position') or []])) for d in (_c(x, _OC) for x in L or [])]


def _skin(x):
    d = _c(x, _SK)
    som = _c(d.get('SkinAudioProperties'), _AU)
    return _v(d, 'championSkinName'), _sem_vazio(dict(
        pai=_v(d, 'skinParent'), resolvedor=_v(d, 'mResourceResolver'), grafo=next((f.dado for f in _v(d, 'SkinAnimationProperties') or [] if f.hash == H('animationGraphData')), None),
        malha=_malha(d.get('skinMeshProperties')), ociosos=_ociosos(_v(d, 'idleParticlesEffects')),
        condicoes=[_sem_vazio(dict(dono=_cru(q['OwnerCondition']) if 'OwnerCondition' in q else None, origem=_cru(q['SourceCondition']) if 'SourceCondition' in q else None,
                                   efeitos=_ociosos(_v(q, 'PersistentVfxs')), mostra=_v(q, 'SubmeshesToShow'), esconde=_v(q, 'SubmeshesToHide'))) for q in (_c(c, _CO) for c in _v(d, 'PersistentEffectConditions') or [])],
        niveis=[h for f in percorrer(d['SkinUpgradeData']) if f.hash == H('mGearSkinUpgrades') for h in f.dado or []] if 'SkinUpgradeData' in d else None,
        bancos=[_sem_vazio(dict(nome=_v(q, 'name'), eventos=len(_v(q, 'events') or []), voz=1 if _v(q, 'voiceOver') else None)) for q in (_c(b, _AU) for b in _v(som, 'bankUnits') or [])],
        icones={k: next((f.dado for f in percorrer(d[k]) if f.tipo == WAD or isinstance(f.dado, str)), None) if isinstance(_v(d, k), list) else _v(d, k)
                for k in ('iconSquare', 'iconCircle', 'iconAvatar', 'loadscreen') if _v(d, k)}, auxiliares=_v(d, 'extraCharacterPreloads')))


def _nivel(x):
    """GearSkinUpgrade: forma ou nível da skin, com o próprio resolvedor, malha, ociosos e retrato"""
    r = dict(resolvedor=[])
    for f in percorrer(x):
        n = _GE.get(f.hash)
        if n == 'resourceMap':
            r['resolvedor'] += [[k, v] for k, v in f.dado or []]
        elif n == 'OverrideIdleEffects':
            r['ociosos'] = _ociosos(f.dado)
        elif n == 'skinMeshProperties':
            r['malha'] = _malha(f)
        elif n in ('mCharacterSubmeshesToShow', 'mCharacterSubmeshesToHide'):
            r['mostra' if n.endswith('Show') else 'esconde'] = list(f.dado or [])
        elif n:
            r.setdefault('icones', {})[n] = f.dado
    return None, _sem_vazio(r)


_GE = _tab('resourceMap OverrideIdleEffects skinMeshProperties mCharacterSubmeshesToShow mCharacterSubmeshesToHide mPortraitIcon SquarePortraitIcon mSelfOnlyPortraitIcon')


def _evento(e):
    """[tipo, começo escrito ou None, fim ou None, dados]. Fim negativo é "sem fim marcado"."""
    d = _c(e, _EV)
    q1 = _v(d, 'mEndFrame')
    marca = {k: 1 for k, n in (('laco', 'mIsLoop'), ('mata', 'mIsKillEvent'), ('solta', 'mIsDetachable'), ('ritmo_do_clipe', 'mScalePlaySpeedWithAnimation'), ('mesmo_se_cortar', 'mFireIfAnimationEndsEarly')) if _v(d, n)}
    pares = [_sem_vazio(dict(osso=_v(p, 'mBoneName'), alvo=_v(p, 'mTargetBoneName'))) for p in (_c(p, _EV) for p in _v(d, 'mParticleEventDataPairList') or [])]
    dados = dict(chave=_v(d, 'mEffectKey'), pares=pares, mostra=_v(d, 'mShowSubmeshList'), esconde=_v(d, 'mHideSubmeshList'), som=_v(d, 'mSoundName'), osso=_v(d, 'mJointNameToOverride'),
                 encaixa_em=_v(d, 'mJointNameToSnapTo'), aparece=int(bool(_v(d, 'mShow'))) if e.classe == H('IdleParticlesVisibilityEventData') else None, opacidade=_n(_v(d, 'mTargetAlpha')), **marca)
    return [EVENTOS.get(e.classe, e.classe), _n(_v(d, 'mStartFrame')), _n(q1) if q1 is not None and q1 >= 0 else None, _sem_vazio(dados)]


def _grafo(x):
    r = {}
    for h, c in next((f.dado for f in x.dado if f.hash == H('mClipDataMap')), None) or []:
        d = _c(c, _CL)
        filhos = [k for f in percorrer(c) if f.hash in _CLIPES for k in _lista(f.dado) if isinstance(k, int)]
        a = _v(_c(d.get('mAnimationResourceData'), _CL), 'mAnimationFilePath')
        r[h] = _sem_vazio(dict(tipo=c.classe, anm=f'{_arq(a):016x}' if a else None, tique=_n(_v(d, 'mTickDuration')), filhos=list(dict.fromkeys(filhos)), eventos=[_evento(e) for _, e in _v(d, 'mEventDataMap') or []]))
    return None, r


def _feitico(x):
    d = _c(x, _FE)
    s = _c(d.get('mSpell'), _FE)
    m = _c(s.get('mMissileSpec'), _FE)
    v = _c(m.get('movementComponent'), _FE)
    num = lambda n: next((_n(_v(q, n)) for q in (v, m) if n in q), None)
    chaves = [[CHAVES.get(f.hash, 'outro'), f.dado] for f in percorrer(d['mSpell']) if f.hash in CHAVE and isinstance(f.dado, int) and f.dado] if 'mSpell' in d else []
    missil = _sem_vazio(dict(
        movimento=v and _v(m, 'movementComponent') is not None and m['movementComponent'].classe or None, osso=_v(v, 'mStartBoneName') or _v(m, 'mStartBoneName'), alvo=_v(v, 'mTargetBoneName') or _v(m, 'mTargetBoneName'),
        velocidade=num('mSpeed') or _n(_v(s, 'missileSpeed')), inicial=num('mInitialSpeed'), minima=num('mMinSpeed'), maxima=num('mMaxSpeed'), aceleracao=num('mAcceleration'), largura=num('mMissileWidth'),
        vida_s=num('mLifetime'), persegue=int(bool(_v(v, 'mTracksTarget'))) if 'mTracksTarget' in v else None, altura=num('mOffsetInitialTargetHeight'), altura_alvo=num('mTargetHeightAugment'))) if m else None
    return _v(d, 'mScriptName'), _sem_vazio(dict(clipe=_v(s, 'mAnimationName'), quadro=_n(_v(s, 'castFrame')), chaves=chaves, missil=missil, osso_do_acerto=_v(s, 'mHitBoneName'), icones=_v(s, 'mImgIconName'),
                                                 sons=[b for _, b in _v(s, 'SpellEventToAudioEventSuffix') or []]))


def _material(x):
    d = _c(x, _MA)
    din = _c(d.get('dynamicMaterial'), _MA)
    trocas = [_sem_vazio(dict(amostra=_v(q, 'name'), opcoes=[_sem_vazio(dict(textura=next((f.dado for f in o.dado or [] if f.hash == H('TextureName')), None),
                                                                            quando=_cru(k) if (k := _c(o, _MA).get('driver')) is not None else None)) for o in _v(q, 'options') or []])) for q in (_c(t, _MA) for t in _v(din, 'textures') or [])]
    nome = _v(d, 'name')
    return f'{nome:016x}' if isinstance(nome, int) else nome, _sem_vazio(dict(
        texturas={_v(q, 'TextureName') or '?': _v(q, 'texturePath') for q in (_c(s, _MA) for s in _v(d, 'samplerValues') or []) if _v(q, 'texturePath')}, dinamico=1 if 'dynamicMaterial' in d else None, trocas=trocas,
        parametros=[_sem_vazio(dict(nome=_v(q, 'name'), quando=sorted({f.classe for f in percorrer(q['driver']) if f.classe} | {q['driver'].classe}) if 'driver' in q else None))
                    for k in ('parameters', 'staticSwitch') for q in (_c(p, _MA) for p in _v(din, k) or [])]))


def _outro(x):
    """Entrada de outra classe: só interessa se cita chave de efeito"""
    k = [f.dado for f in percorrer(x) if f.hash in CHAVE and isinstance(f.dado, int) and f.dado]
    return (None, dict(classe=x.classe, chaves=list(dict.fromkeys(k)))) if k else (None, None)


LE = {H(k): v for k, v in dict(VfxSystemDefinitionData=('sistema', _sistema), SkinCharacterDataProperties=('skin', _skin), GearSkinUpgrade=('nivel', _nivel), AnimationGraphData=('grafo', _grafo),
                               SpellObject=('feitico', _feitico), StaticMaterialDef=('material', _material),
                               ResourceResolver=('resolvedor', lambda x: (None, dict(mapa=[[k, v] for f in x.dado if f.hash == H('resourceMap') for k, v in f.dado or []])))).items()}


# ------------------------------------------------------------------ gravar uma vez por conteúdo
def preparar(db):
    """Cria o que falta em `idx`, sem apagar nada. O conteúdo gravado por outra VERSAO fica até o slot ser indexado de novo: a versão faz parte da chave, e as duas não se misturam."""
    for t, cols in TABELAS.items():
        db.execute(f'create table if not exists idx.{t}{cols}')
    for i, onde in INDICES.items():
        db.execute(f'create index if not exists idx.{i} on {onde}')


def limpar(db):
    """Tira BINs e itens que nenhum slot usa mais (patch ou versão antiga). -> quantos itens saíram"""
    db.execute('delete from idx.acvfx_bin where id not in (select bin from idx.acvfx_slot_bin)')
    db.execute('delete from idx.acvfx_bin_item where bin not in (select id from idx.acvfx_bin)')
    n = db.execute('delete from idx.acvfx_item where id not in (select item from idx.acvfx_bin_item) and id not in (select skl from idx.acvfx_slot where skl is not null)').rowcount
    db.execute('delete from idx.acvfx_usa where item not in (select id from idx.acvfx_item)')
    return n


def _leve(nome, d):
    """O que basta para contar e ligar, sem segurar a ficha inteira na memória"""
    E = d.get('emissores', [])
    at = [e for e in E if not e.get('desligado')]
    m = _DONO.search(d.get('caminho', '') + '/')
    fins = [_limites(e) for e in at] or [(0., 0.)]
    # Até quando o osso importa: o emissor preso o segue enquanto vive, o solto só enquanto nasce partícula.
    osso = [f if e.get('preso', 0) > 0 or e['forma'] == 'malha no corpo' else (_nasce_ate(e),) * 2 for e, f in zip(at, fins)] or [(0., 0.)]
    return SimpleNamespace(nome=nome, n=len(E), ativos=len(at), presos=sum(e.get('preso', 0) > 0 for e in at), sem_fim=sum(map(sem_fim, at)), fim=max((f for e in at if (f := fim(e)) is not None), default=None),
                           fins=tuple(map(max, zip(*fins))), osso_ate=tuple(map(max, zip(*osso))),
                           filhos=list(dict.fromkeys(k for e in at for k in e.get('filhos', []))), troca=len(d.get('troca_no_corpo', [])) + sum(len(e.get('troca_no_corpo', [])) for e in at),
                           malha_no_corpo=sum(e['forma'] == 'malha no corpo' for e in at), som=int(any(k in d for k in ('som', 'som_continuo', 'voz', 'voz_continua'))),
                           dono=(m[1].lower(), int(m[3] or 0)) if m else None)


def _item(db, digest, tipo, nome, dados, recursos=(), emissores=None):
    i = db.execute('insert into idx.acvfx_item(conteudo,tipo,nome,emissores,dados) values(?,?,?,?,?)', (digest, tipo, nome, emissores, _embala(dados))).lastrowid
    db.executemany('insert or ignore into idx.acvfx_usa values(?,?)', [(_sinal(h), i) for h in {_arq(r) for r in recursos}])
    return i


def _id_do_item(db, digest):
    r = db.execute('select id from idx.acvfx_item where conteudo=?', (digest,)).fetchone()
    return r[0] if r else None


def _bin(db, pac, k):
    """BIN do WAD -> (id no índice, conteúdo). Já indexado, nem é fatiado: o hash dos bytes responde."""
    digest = pac.hash(k)
    r = db.execute('select id from idx.acvfx_bin where conteudo=?', (digest,)).fetchone()
    if r:
        return r[0], _BINS.pega(digest) or _BINS.guarda(digest, _carregar(db, r[0]))
    versao, _, E = _cortar(pac.ler(k))
    ids, novos = {}, OrderedDict()
    for c, h, corpo in E:
        d = _digere(struct.pack('<I', c), corpo)
        if (i := _id_do_item(db, d)) is not None:
            ids[h] = i
        else:
            novos.setdefault(d, (c, corpo, []))[2].append(h)
    lidas = _entradas(versao, [(c, H_[0], corpo) for c, corpo, H_ in novos.values()])
    for (d, (c, corpo, H_)), x in zip(novos.items(), lidas):
        tipo, le = LE.get(c, ('outro', _outro))
        nome, dados = le(x)
        if dados is None:
            continue
        rec = {m.decode('ascii') for m in _RECURSO.findall(corpo)} | {f.dado for f in percorrer(x) if isinstance(f, fm.Campo) and f.tipo == WAD and f.dado} if tipo in ('sistema', 'material') else ()
        i = _item(db, d, tipo, nome, dados, rec, len(dados.get('emissores', [])) if tipo == 'sistema' else None)
        ids.update((h, i) for h in H_)
    b = db.execute('insert into idx.acvfx_bin(conteudo) values(?)', (digest,)).lastrowid
    db.executemany('insert into idx.acvfx_bin_item values(?,?,?)', [(b, h, i) for h, i in ids.items()])
    return b, _BINS.guarda(digest, _carregar(db, b))


def _carregar(db, b):
    """{hash da entrada: (tipo, nome, ficha)}: sistema vem leve, o resto inteiro"""
    r = {}
    for h, tipo, nome, dados in db.execute('select b.h, i.tipo, i.nome, i.dados from idx.acvfx_bin_item b join idx.acvfx_item i on i.id=b.item where b.bin=?', (b,)):
        d = _abre(dados)
        r[h] = tipo, nome, _leve(nome or f'{h:08x}', d) if tipo == 'sistema' else {int(k): v for k, v in d.items()} if tipo == 'grafo' else d
    return r


def _esqueleto(db, pac, k):
    """Id do item com nomes, pais e juntas dos braços. O mesmo SKL serve a dezenas de slots."""
    d = _digere(b'skl', pac.hash(k))
    if (i := _id_do_item(db, d)) is not None:
        return i
    sk = fm.ler_skl(pac.ler(k)).ossos
    E = SimpleNamespace(nomes=[o.nome for o in sk], pai=[int(o.pai) for o in sk])
    juntas = {j: i for j, i in anatomia.corpo_amplo(E).items() if j[:-2] in ('mao', 'cotovelo', 'ombro')}
    return _item(db, d, 'esqueleto', None, dict(ossos=E.nomes, pais=E.pai, juntas=juntas))


# ------------------------------------------------------------------ o slot montado: quem chama quem
class _Bracos:
    """De que lado e em que trecho do braço está um osso, pela hierarquia do SKL. Nome de osso em hash ou em texto."""
    TRECHO = (('mao', 'mão'), ('cotovelo', 'antebraço'), ('ombro', 'braço'))

    def __init__(self, d):
        self.nomes, self.pais, self.j = d['ossos'], d['pais'], {i: k for k, i in reversed(d['juntas'].items())} if d else {}
        self.i = {H(n): i for i, n in reversed(list(enumerate(self.nomes)))}

    def sobe(self, h):
        """Índices do osso até a raiz"""
        i, r = self.i.get(h, -1), []
        while i >= 0 and i not in r:
            r.append(i)
            i = self.pais[i]
        return r

    def onde(self, h):
        """-> (lado, trecho) ou None quando o osso não desce do braço"""
        for n, i in enumerate(self.sobe(h)):
            if i in self.j:
                k, l = self.j[i].rsplit('_', 1)
                trecho = dict(self.TRECHO)[k]
                return 'esquerdo' if l == 'l' else 'direito', 'abaixo da mão' if n and k == 'mao' else trecho


def _h(x):
    return None if not x else x if isinstance(x, int) else H(x)


def _montar(bins, h_skin, esq):
    """Junta os BINs do slot (o primeiro que tem a entrada vence, como no jogo) e liga origem -> chave -> sistema. -> SimpleNamespace"""
    tudo = {}
    for b in bins:
        for h, x in b.items():
            tudo.setdefault(h, x)
    tipo = lambda t: {h: x for h, x in tudo.items() if x[0] == t}
    S = {h: x[2] for h, x in tipo('sistema').items()}
    skin = next(x[2] for h, x in bins[0].items() if x[0] == 'skin' and (h_skin is None or h == h_skin))
    ficha = lambda h: tudo[h][2] if h in tudo else None
    niveis = [(f'nivel{i}', ficha(h)) for i, h in enumerate(skin.get('niveis', []), 1)]
    R, do_nivel = {k: [v] for k, v in (ficha(skin.get('resolvedor')) or dict(mapa=[]))['mapa']}, {}
    for n, g in niveis:
        for k, v in (g or {}).get('resolvedor', []):
            if v not in R.setdefault(k, []):                                    # a mesma chave leva a outro sistema em cada nível: nenhum some
                R[k].append(v)
                do_nivel.setdefault(v, n)
    G = ficha(skin.get('grafo'))
    L = []

    def liga(origem, chave, **k):
        alvos = R.get(chave) or ([chave] if chave in S else [])                 # filho pode apontar direto para a entrada
        for a in alvos or [None]:
            estado = 'ok' if a in S else 'sem_resolvedor' if not alvos else 'chave_nula' if not a else 'sistema_ausente'
            L.append(dict(origem=origem, chave=chave, sistema=a if a in S else None, estado=estado, **{q: v for q, v in k.items() if v is not None}))

    for hc, c in (G or {}).items():
        for t, q0, q1, d in c.get('eventos', []):
            if t == 'efeito':
                for p in d.get('pares') or [{}]:
                    liga('clipe', d.get('chave'), clipe=hc, quadro=q0 or 0., quadro_escrito=q0 is not None, ate=q1, osso=_h(p.get('osso')), alvo=_h(p.get('alvo')), laco=d.get('laco'), mata=d.get('mata'),
                         solta=d.get('solta'), mesmo_se_cortar=d.get('mesmo_se_cortar'))
    for h, (_, n, d) in tipo('feitico').items():
        for papel, k in d.get('chaves', []):
            m = d.get('missil', {}) if papel == 'missil' else {}
            liga(papel, k, feitico=n, clipe=_h(d.get('clipe')), quadro=d.get('quadro'), osso=_h(m.get('osso')), alvo=_h(m.get('alvo') if m else d.get('osso_do_acerto') if papel == 'impacto' else None))
    for fonte, O in [('skin', skin.get('ociosos', []))] + [(n, (g or {}).get('ociosos', [])) for n, g in niveis]:
        for o in O:
            liga('ocioso', o.get('chave'), variante=fonte if fonte != 'skin' else None, osso=_h(o.get('osso')), alvo=_h(o.get('alvo')))
    for i, c in enumerate(skin.get('condicoes', [])):
        for o in c.get('efeitos', []):
            liga('condicao', o.get('chave'), condicao=i, osso=_h(o.get('osso')), alvo=_h(o.get('alvo')))
    for h, s in S.items():
        for k in s.filhos:
            liga('filho', k, pai=h)
    for h, (_, _, d) in tipo('outro').items():
        for k in d['chaves']:
            liga('outro', k, classe=d['classe'])
    com_chave = {v for A in R.values() for v in A if v in S}
    filhos = defaultdict(set)
    for v in L:
        if v['origem'] == 'filho' and v['sistema']:
            filhos[v['pai']].add(v['sistema'])
    return SimpleNamespace(S=S, skin=skin, R=R, G=G, L=L, niveis=niveis, do_nivel=do_nivel, com_chave=com_chave, filhos=filhos, ciclo=_ciclos(filhos), materiais=tipo('material'), feiticos=tipo('feitico'),
                           bracos=_Bracos(esq) if esq else None, citados={v['sistema'] for v in L if v['sistema']},
                           ausentes=sorted({v for A in R.values() for v in A if v and v not in S}), nulas=sum(not any(A) for A in R.values()))


def _ciclos(filhos):
    """Sistemas que voltam a si mesmos pela linha dos filhos"""
    r = set()
    for h in filhos:
        fila, vistos = list(filhos[h]), set()
        while fila:
            x = fila.pop()
            if x == h:
                r.add(h)
                break
            if x not in vistos:
                vistos.add(x)
                fila += filhos.get(x, ())
    return r


def _relacao(dono, ch, skin, pai):
    """De quem é o sistema, pelo caminho que a Riot escreveu nele (I)"""
    return ('desconhecido' if dono is None else 'próprio' if dono == (ch, skin) else 'outro personagem' if dono[0] != ch else 'skin de origem' if dono[1] == pai else 'base' if not dono[1] else 'outra skin')


def _tem(db, tabela):
    return db.execute('select 1 from main.sqlite_master where name=?', (tabela,)).fetchone() is not None


def _base_medida(db, ch, skin):
    """Denominador da base: quantos sistemas deste slot o censo mediu e desenhou. None: o censo não passou por ele."""
    if not _tem(db, 'vfx_skins') or not db.execute('select 1 from vfx_skins where ch=? and skin=?', (ch, skin)).fetchone():
        return dict(sistemas_medidos=None, sistemas_desenhados=None)
    n = lambda t: db.execute(f'select count(*) from {t} where ch=? and skin=?', (ch, skin)).fetchone()[0] if _tem(db, t) else None
    return dict(sistemas_medidos=n('vfx_sistemas'), sistemas_desenhados=n('vfx_tela'))


def _contar(m, ch, skin):
    S, L, pai = m.S.values(), m.L, m.skin.get('pai')
    lado = Counter(o[0] for v in L if m.bracos and v.get('osso') and (o := m.bracos.onde(v['osso'])))
    ev = Counter(t if isinstance(t, str) else 'outros' for c in (m.G or {}).values() for t, *_ in c.get('eventos', []))
    orfaos = m.S.keys() - m.com_chave - m.citados
    return dict(
        sistemas=dict(total=len(m.S), com_chave=len(m.com_chave), com_disparo=len(m.citados), sem_disparo_conhecido=len(m.com_chave - m.citados), orfaos=len(orfaos), ausentes=len(m.ausentes),
                      vazios=sum(not s.n for s in S), sem_fim=sum(s.sem_fim > 0 for s in S), com_filhos=len(m.filhos), em_ciclo=len(m.ciclo), de_nivel=len(m.do_nivel), trocam_material=sum(s.troca > 0 for s in S),
                      donos=dict(Counter(_relacao(s.dono, ch, skin, pai) for s in S))),
        emissores=dict(total=sum(s.n for s in S), ativos=sum(s.ativos for s in S), presos=sum(s.presos for s in S), com_chave=sum(m.S[h].n for h in m.com_chave)),
        vinculos=dict(total=len(L), por_origem=dict(Counter(v['origem'] for v in L)), por_estado=dict(Counter(v['estado'] for v in L)), no_braco=dict(lado) if m.bracos else None),
        chaves=dict(total=len(m.R), nulas=m.nulas), clipes=None if m.G is None else dict(total=len(m.G), com_efeito=len({v['clipe'] for v in L if v['origem'] == 'clipe'})),
        eventos=None if m.G is None else dict(ev), materiais=dict(total=len(m.materiais), dinamicos=sum('dinamico' in x[2] for x in m.materiais.values()), trocam_textura=sum('trocas' in x[2] for x in m.materiais.values())),
        feiticos=len(m.feiticos), missil=sum('missil' in x[2] for x in m.feiticos.values()), condicoes=len(m.skin.get('condicoes', [])), icones=len(m.skin.get('icones', {})), bancos_de_som=len(m.skin.get('bancos', [])))


def _falhou(ref, estado, motivo):
    return dict(id=ref, versao=VERSAO, estado=estado, motivo=str(motivo)[:200], contagens=None)


def indexar(db, slot):
    """Um slot -> dict compacto. Com o mesmo WAD (tamanho e data) devolve o que está gravado; com WAD trocado, só o conteúdo novo é lido. Slot ilegível não grava linha: tentar de novo é seguro."""
    slot = dict(slot)
    ch, skin = slot['ch'], int(slot['skin'])
    ref = f'{ch}/{skin}'
    try:
        nome, p, marca = _wad(db, ch)
    except (KeyError, OSError, SystemExit) as e:
        return _falhou(ref, 'sem_wad', e)
    velho = db.execute('select estado, marca, resumo from idx.acvfx_slot where ch=? and skin=? and versao=?', (ch, skin, VERSAO)).fetchone()
    if velho and velho[1] == marca:
        return dict(id=ref, versao=VERSAO, estado=velho[0], reaproveitado=True, **json.loads(velho[2]), previas=_base_medida(db, ch, skin))
    try:
        pac = _pacote(p, marca)
        raiz = fm.hash_caminho(f'data/characters/{ch}/skins/skin{skin}.bin')
        if raiz not in pac.w.blocos:
            return _falhou(ref, 'falha', 'bin_ausente: o BIN da skin não está no WAD do dono')
        links = [fm.hash_caminho(l.lower()) for l in _cortar(pac.ler(raiz))[1]]
        usados = [raiz, *dict.fromkeys(k for k in links if k in pac.w.blocos and k != raiz)]
        ids, bins = zip(*(_bin(db, pac, k) for k in usados))
        skin_ = next((x[2] for x in bins[0].values() if x[0] == 'skin'), None)
        if skin_ is None:
            return _falhou(ref, 'falha', 'bin_ilegivel: o BIN não tem SkinCharacterDataProperties')
        malha, faltas = skin_.get('malha', {}), []
        skl = malha.get('skl') and _arq(malha['skl'])
        i_skl = _esqueleto(db, pac, skl) if skl in pac.w.blocos else None
    except (ValueError, OSError, KeyError, struct.error) as e:
        return _falhou(ref, 'falha', f'bin_ilegivel: {type(e).__name__}: {e}')
    m = _montar(bins, None, _abre(db.execute('select dados from idx.acvfx_item where id=?', (i_skl,)).fetchone()[0]) if i_skl else None)
    if len(set(links)) > len(usados) - 1:
        faltas.append(f'{len(set(links)) - len(usados) + 1} BIN ligados fora do WAD')
    faltas += [t for t, x in (('sem malha', _arq(malha['skn']) in pac.w.blocos if malha.get('skn') else None), ('sem esqueleto', i_skl), ('sem grafo de animação', m.G),
                              ('sem resolvedor de efeitos', m.skin.get('resolvedor'))) if not x]
    if slot.get('skl') and skl and slot['skl'] != f'{skl:016x}':
        faltas.append('o esqueleto do WAD não é o da base: patch diferente')
    resumo = dict(lacunas=faltas, bins=len(ids), contagens=_contar(m, ch, skin))
    db.execute('delete from idx.acvfx_slot_bin where slot in (select id from idx.acvfx_slot where ch=? and skin=?)', (ch, skin))
    db.execute('delete from idx.acvfx_slot where ch=? and skin=?', (ch, skin))
    estado = 'parcial' if faltas else 'ok'
    i = db.execute('insert into idx.acvfx_slot(ch,skin,versao,estado,wad,marca,skl,resumo) values(?,?,?,?,?,?,?,?)',
                   (ch, skin, VERSAO, estado, nome, marca, i_skl, json.dumps(resumo, ensure_ascii=False, separators=(',', ':')))).lastrowid
    db.executemany('insert into idx.acvfx_slot_bin values(?,?,?,?)', [(i, o, b, _sinal(k)) for o, (b, k) in enumerate(zip(ids, usados))])
    return dict(id=ref, versao=VERSAO, estado=estado, reaproveitado=False, **resumo, previas=_base_medida(db, ch, skin))


# ------------------------------------------------------------------ consultar
LIMITES = ['Nada foi observado no cliente. Área, contraste, oclusão e pico vêm da base (C) ou da prévia aproximada (S), sem bloom, luz do mapa nem material dinâmico.',
           'Sistema com chave e sem disparo conhecido é chamado pelo código do jogo: o instante e o osso não estão nos arquivos lidos.',
           'cores é a cor do BIN, sem a textura. Papel, habilidade e dono são inferidos pelo nome e pelo caminho.']


def _abrir_slot(db, linha):
    bins = []
    for i, digest in db.execute('select b.id, b.conteudo from idx.acvfx_slot_bin s join idx.acvfx_bin b on b.id=s.bin where s.slot=? order by s.ordem', (linha['id'],)).fetchall():
        bins.append(_BINS.pega(digest) or _BINS.guarda(digest, _carregar(db, i)))
    e = db.execute('select dados from idx.acvfx_item where id=?', (linha['skl'],)).fetchone() if linha['skl'] else None
    return _montar(bins, None, _abre(e[0]) if e else None)


def _familia(G, h):
    """{clipe: relação com o pedido}: ele, os que ele chama (folha) e os que o chamam (herdado: o evento do pai também dispara)"""
    r = {h: 'proprio'}
    for relacao, vizinhos in (('folha', lambda x: G.get(x, {}).get('filhos', [])), ('herdado', lambda x: [k for k, c in G.items() if x in c.get('filhos', [])])):
        fila = [h]
        while fila:
            for y in vizinhos(fila.pop()):
                if y in G and y not in r:
                    r[y] = relacao
                    fila.append(y)
    return r


def _clipe(G, pedido):
    """Hash do clipe pedido por nome ou hexadecimal, ou None"""
    return next((h for h in (H(pedido), int(pedido, 16) if re.fullmatch('[0-9a-fA-F]{8}', pedido) else None) if h in G), None)


def _trechos(quadros):
    """[quadros em ordem] -> [(de, até)] contínuos. O apoio que cruza o fim do ciclo vira dois."""
    r = []
    for q in quadros:
        if r and q == r[-1][1] + 1:
            r[-1][1] = q
        else:
            r.append([q, q])
    return [tuple(x) for x in r]


def _quadros_do_clipe(db, linha, anm):
    """Quantos quadros tem o ANM, pela base ou pelo WAD. -> (n ou None, de onde)"""
    if _tem(db, 'medidas') and (x := db.execute('select n from medidas where anm=? and ch=? limit 1', (anm, linha['ch'])).fetchone()):
        return x[0], 'medidas da base'
    try:
        _, p, marca = _wad(db, linha['ch'])
        return fm._nucleo().anm_ler(_pacote(p, marca).w.ler(int(anm, 16)), [], False)[0], 'ANM do WAD'
    except (KeyError, ValueError, OSError, SystemExit):
        return None, 'o ANM não pôde ser lido'


def _janela(db, linha, clipe, anm, fase, lado, fracao, quadros):
    """Onde olhar no clipe. As frações valem para cada trecho da fase, como em `acervo_movimento`. -> (condição, [(de, até)] ou None se não foi possível saber)"""
    r = dict(fase=fase, fracao=None if quadros else list(fracao), estado='ok')
    if quadros:
        return r | dict(unidade='quadro do clipe', trechos=[[None if math.isinf(x) else x for x in quadros]]), [quadros]
    if fase == 'clipe':
        n, de = _quadros_do_clipe(db, linha, anm) if anm else (None, 'o clipe não toca um ANM próprio')
        if not n:
            return r | dict(estado='janela_indisponivel', motivo=de), None
        a, b = (int(x * (n - 1) + .5) for x in fracao)
        return r | dict(unidade='quadro do clipe', quadros_do_clipe=n, quadros_de=de, trechos=[[a, b]], evidencia='C'), [(a, b)]
    if not linha['skl']:
        return r | dict(estado='fase_indisponivel', motivo='slot sem esqueleto: o apoio exige o corpo'), None
    from .decisao.fase_visual import eventos
    try:
        x = eventos(f"{linha['ch']}/{linha['skin']}", clipe, fase, tuple(fracao), lado or 'esquerdo')
    except (ValueError, KeyError, OSError, SystemExit, StopIteration, RuntimeError, IndexError, AttributeError) as e:
        return r | dict(estado='fase_indisponivel', motivo=f'{type(e).__name__}: {e}'[:200]), None
    J = [t for w in x.get('janelas') or [] for t in _trechos(w.get('frames') or [])]
    if not J:
        return r | dict(estado='fase_indisponivel', detector=x.get('detector'), motivo='o apoio não foi observado neste clipe'), None
    return r | dict(unidade='quadro do clipe', trechos=[list(t) for t in J], apoios=len(x['janelas']), detector=x.get('detector'), evidencia='C'), J


def _nome_de_submalha(m):
    M = [m.skin.get('malha', {})] + [(g or {}).get('malha', {}) for _, g in m.niveis]
    N = {H(n): n for x in M for n in [*x.get('esconde', []), *(t.get('submalha') for t in x.get('trocas', []))] if n}
    return lambda h: h if isinstance(h, str) else N.get(h) or _nome(h)


def _dizer_vinculo(v, m):
    """Vínculo com nomes. A evidência é do vínculo escrito no arquivo, não de o jogo o ter disparado."""
    osso = lambda h: None if h is None else _nome_do_osso(m.bracos, h)
    r = {k: x for k, x in v.items() if k not in ('chave', 'sistema', 'clipe', 'osso', 'alvo', 'pai', 'classe', 'braco')}
    r.update(chave=_nome(v['chave']), sistema=m.S[v['sistema']].nome if v['sistema'] else None, evidencia='E')
    for k, f in (('clipe', _nome), ('osso', osso), ('alvo', osso), ('classe', _nome), ('pai', lambda h: m.S[h].nome)):
        if k in v:
            r[k] = f(v[k])
    if m.bracos and v.get('osso') and v['osso'] not in m.bracos.i:
        r['osso_ausente'] = True
    if v.get('condicao') is not None:
        c = m.skin['condicoes'][v['condicao']]
        r['condicao'] = {k: _dizer(c[k]) for k in ('dono', 'origem') if k in c}
    return r


def _encaixes(m, clipes):
    """JointSnap dos clipes: [(osso colado, destino, começo, fim, clipe)]. Sem fim escrito, vale até o clipe acabar"""
    return [(d.get('osso'), d.get('encaixa_em'), q0 or 0., math.inf if q1 is None else q1, hc)
            for hc in clipes for t, q0, q1, d in (m.G or {}).get(hc, {}).get('eventos', []) if t == 'encaixe']


def _caminho(B, h, q, colas):
    """Do osso à raiz como estão no quadro q: o osso encaixado sobe pelo destino do encaixe, não pelo pai. -> ([(índice, passos desde o último encaixe)], encaixe usado, houve encaixes rivais)"""
    i, r, n, usado, rivais, vistos = B.i.get(h, -1), [], 0, None, False, set()
    while i >= 0 and i not in vistos:
        vistos.add(i)
        r.append((i, n))
        vivos = [c for c in colas if B.i.get(c[0]) == i and c[2] <= q <= c[3]]
        if vivos:
            usado, rivais = max(vivos, key=lambda c: c[2]), rivais or len({c[1] for c in vivos}) > 1
            i, n = B.i.get(usado[1], -1), 0
        else:
            i, n = B.pais[i], n + 1
    return r, usado, rivais


def _instantes(a, b, colas):
    """Os trechos de [a, b] em que nenhum encaixe começa nem acaba: [(de, até)]"""
    c = sorted({a, *(x for k in colas for x in (k[2], math.nextafter(k[3], math.inf)) if a < x <= b and x < math.inf)})
    return [(x, math.nextafter(y, -math.inf) if y > x else y) for x, y in zip(c, c[1:])] + [(c[-1], b)]


def _no_braco(m, v, vistas):
    """Em que braço o vínculo está, quando, e com que certeza. vistas: [(folha, situação, motivo, [(de, até)], encaixes)] -> [dict], um por ponta e lado.
    O alvo do míssil e o osso do acerto são de quem recebe o feitiço: não entram."""
    B, r = m.bracos, OrderedDict()
    if B is None:
        return []
    for ponta, h in (('origem', v.get('osso')), ('alvo', None if v.get('feitico') or v['origem'] in ('missil', 'impacto', 'depois') else v.get('alvo'))):
        for folha, situacao, motivo, trechos, colas in vistas if h else ():
            for a, b in trechos:
                for de, ate in _instantes(a, b, colas):
                    caminho, cola, rivais = _caminho(B, h, de, colas)
                    i, n = next(((i, n) for i, n in caminho if i in B.j), (None, 0))
                    if i is None:
                        continue
                    k, l = B.j[i].rsplit('_', 1)
                    duvida = 'dois encaixes ao mesmo tempo no mesmo osso' if rivais else motivo if situacao == 'incerto' else None
                    r.setdefault((ponta, 'esquerdo' if l == 'l' else 'direito'), []).append(dict(
                        situacao='incerto' if duvida else situacao, trecho='abaixo da mão' if n and k == 'mao' else dict(B.TRECHO)[k], de=de, ate=ate, folha=folha, motivo=duvida,
                        por='hierarquia do esqueleto' if cola is None else f'encaixe de {_nome_do_osso(B, cola[0])} em {_nome_do_osso(B, cola[1])} no clipe {_nome(cola[4])}, do quadro {cola[2]:g}'
                            + (f' ao {cola[3]:g}' if cola[3] < math.inf else ' ao fim do clipe'), evidencia='C' if cola is None else 'E'))
    saida = []
    for (ponta, lado), L in r.items():
        x = min(L, key=lambda x: SITUACOES.index(x['situacao']))                 # vale a mais certa; a dúvida só aparece quando é tudo o que há
        certos = [y for y in L if (y['situacao'] == 'incerto') == (x['situacao'] == 'incerto')]
        quando = [_sem_vazio(dict(folha=_nome(y['folha']) if y['folha'] else None, de=_n(y['de']), ate=_n(y['ate']), situacao=y['situacao'])) for y in certos]
        saida.append(_sem_vazio(dict(lado=lado, trecho=x['trecho'], ponta=ponta, por=x['por'], evidencia=x['evidencia'], situacao=x['situacao'], motivo=x['motivo'], quando=[y for i, y in enumerate(quando) if y not in quando[:i]][:8])))
    return saida


def _nome_do_osso(B, h):
    return B.nomes[B.i[h]] if B and h in B.i else _nome(h)


def _impacto(m, v, b):
    """O que muda no efeito se o braço mudar. O giro herdado foi conferido em poucos campeões (base/VFX.md), por isso é inferência."""
    s = m.S.get(v['sistema'])
    r = {k: x for k, x in _dizer_vinculo(v, m).items() if k in ('origem', 'sistema', 'clipe', 'feitico', 'quadro', 'ate', 'osso', 'alvo', 'escopo', 'na_janela', 'estado')} | b
    if s is None:
        return r | dict(efeito='sistema fora dos arquivos do slot: alcance desconhecido')
    soltos = s.ativos - s.presos
    r['emissores'] = dict(ativos=s.ativos, presos=s.presos, soltos=soltos, malha_no_corpo=s.malha_no_corpo)
    r['efeito'] = '; '.join(filter(None, [
        'muda onde o projétil parece nascer; a trajetória é do jogo' if v['origem'] == 'missil' else 'muda a ponta de chegada' if b['ponta'] == 'alvo' else None,
        f'{s.presos} emissores acompanham posição e giro do osso enquanto vivem' if s.presos else None,
        f'{soltos} nascem no osso e depois seguem sozinhos: muda o lugar e a direção de nascer' if soltos > 0 else None,
        f'{s.malha_no_corpo} desenham sobre a malha e deformam com ela' if s.malha_no_corpo else None])) or None
    return r | dict(evidencia_do_efeito='I')


def _na_janela(q0, q1, J):
    """'comeca' dentro da janela, 'continua' vindo de antes, False fora dela, None quando ela não foi medida ou o evento começou antes e não diz quando acaba"""
    if J is None:
        return None
    if any(a <= q0 <= b for a, b in J):
        return 'comeca'
    if q1 is None:
        return None if any(q0 <= b for _, b in J) else False
    return 'continua' if any(q0 <= b and q1 >= a for a, b in J) else False


def _tempo(v, s, w):
    """Um vínculo numa folha. -> (situação, motivo, [(situação, de, até)] em que o osso importa) ou None se ele está fora da janela.

    acionado: o disparo cai na janela. persistente: disparou antes e está vivo pelo fim escrito no evento ou pela vida mínima calculada. condicional: depende de condição do jogo.
    incerto: pode estar vivo, mas os arquivos não provam. Começar depois da janela só a alcança na volta seguinte do clipe, e isso também é incerto.
    """
    J, fps, n = w['J'], w['fps'], w['n']
    tudo = J or [(0., math.inf)]
    if v.get('escopo') in ('sempre', 'condicional') or v['origem'] in ('ocioso', 'condicao'):
        x = 'condicional' if v['origem'] == 'condicao' or w['ociosos'] else 'persistente'
        return x, 'o clipe tem evento que mostra ou esconde os ociosos' if v['origem'] == 'ocioso' and w['ociosos'] else 'depende da condição da skin' if x == 'condicional' else 'efeito ocioso da skin', [(x, *t) for t in tudo]
    q0, ate = v.get('quadro'), v.get('ate')
    if q0 is None:
        return 'incerto', 'o instante do disparo não está nos arquivos', [('incerto', *t) for t in tudo]
    if J is None:
        return 'incerto', 'a janela não foi medida nesta folha', [('incerto', q0, q0)]
    cedo, tarde = (q0 + x * fps for x in (s.fins if s else (0., math.inf)))      # vida do sistema: o que é certo e o que é possível
    if ate is not None:
        cedo = min(cedo, max(ate, q0))
    elif cedo == math.inf:
        cedo = q0                                                               # não para sozinho e o evento não diz até quando
    if n:
        cedo = min(cedo, max(n - 1, q0))                                        # o que passa do fim do clipe já é de outra volta ou de outro clipe
    osso = (0., 0.) if v['origem'] == 'missil' else s.osso_ate if s else (0., math.inf)      # o míssil larga a mão ao sair
    dentro = lambda fim_: [(max(a, q0), min(b, fim_)) for a, b in J if max(a, q0) <= min(b, fim_)]
    vivo = [('persistente', *t) for t in dentro(min(cedo, q0 + osso[0] * fps))]
    if any(a <= q0 <= b for a, b in J):
        return 'acionado', None, [('acionado', q0, q0), *vivo]
    if dentro(cedo):
        return 'persistente', 'fim escrito no evento' if ate is not None and cedo >= min(ate, n - 1 if n else ate) else 'vida mínima calculada dos emissores', vivo
    if dentro(tarde):
        motivo = 'o sistema não está nos BINs do slot' if s is None else 'começou antes da janela, não para sozinho e o evento não diz até quando' if tarde == math.inf and ate is None else 'começou antes da janela e só chega a ela pelo que passa do fim conhecido'
        return 'incerto', motivo, [('incerto', *t) for t in dentro(q0 + osso[1] * fps)]
    volta = n - 1 if n else max(b for _, b in J)
    if tarde > volta and any(tarde - volta >= a for a, _ in J):
        return 'incerto', f'começa no quadro {q0:g}, depois da janela: só a alcança se o clipe repetir', [('incerto', *t) for t in J] if q0 + osso[1] * fps > volta else []


def _por_folha(G, janelas, hc, conta):
    """O evento de um clipe composto dispara em cada folha que ele toca, e a janela de cada uma é outra. -> (resposta, {folha: resposta} quando elas diferem)"""
    abaixo = _familia(G, hc) if hc not in janelas else {hc: 'proprio'}
    R = {k: conta(w) for k, w in janelas.items() if abaixo.get(k) in ('proprio', 'folha')}
    V = set(R.values())
    geral = 'comeca' if 'comeca' in V else 'continua' if 'continua' in V else None if None in V or not V else False
    return geral, {_nome(k): x or ('fora' if x is False else 'desconhecido') for k, x in R.items()} if len(V) > 1 else None


class _Relogio:
    """As folhas em que cada vínculo toca, com os encaixes que valem em cada uma. O encaixe de uma variante não vale na outra."""

    def __init__(self, m, familia, janelas):
        self.m, self.G, self.familia, self.janelas, self.abaixo, self.c = m, m.G or {}, familia, janelas, {}, {}

    def _baixo(self, hc):
        if hc not in self.abaixo:
            self.abaixo[hc] = _familia(self.G, hc)
        return self.abaixo[hc]

    def _folha(self, k, raiz):
        """Folha k tocada a partir de `raiz` -> (condições, encaixes)"""
        if (k, raiz) not in self.c:
            ambito = self.familia if self.familia is not None else self._baixo(raiz)
            clipes = [x for x, q in self._baixo(k).items() if q != 'folha' and x in ambito]
            G = self.G
            w = (self.janelas or {}).get(k) or dict(fps=1 / G[k]['tique'] if G[k].get('tique') else 30., J=[(0., math.inf)], n=None)
            self.c[k, raiz] = w | dict(ociosos=any(t == 'ociosos' for x in clipes for t, *_ in G[x].get('eventos', []))), _encaixes(self.m, clipes)
        return self.c[k, raiz]

    def ver(self, v):
        """-> [(folha, tempo, encaixes)], uma por folha em que ele não está fora da janela"""
        hc, s = v.get('clipe'), self.m.S.get(v['sistema'])
        raiz = next(iter(self.familia)) if self.familia is not None else hc if hc in self.G else None
        if raiz is None:                                                        # sem clipe: só a hierarquia em repouso é certa
            r = [(None, _tempo(v, s, dict(fps=30., J=[(0., math.inf)], n=None, ociosos=False)), [])]
            if self.m.bracos and v['origem'] in ('ocioso', 'condicao'):         # e nos clipes que encaixam o osso, ele muda de lugar
                if None not in self.c:
                    self.c[None] = _encaixes(self.m, self.G)
                sobe = {self.m.bracos.nomes[i] for h in (v.get('osso'), v.get('alvo')) if h for i in self.m.bracos.sobe(h)}
                r += [(c[4], ('incerto', 'só no clipe que encaixa o osso', [('incerto', c[2], c[3])]), [c]) for c in self.c[None] if _nome_do_osso(self.m.bracos, c[0]) in sobe][:MAX_FOLHAS]
            return r
        folhas = [k for k, q in self._baixo(raiz).items() if q != 'herdado' and 'anm' in self.G[k]]
        if hc in self.G:
            folhas = [k for k in folhas if self._baixo(hc).get(k) in ('proprio', 'folha')]
        if self.janelas is not None:
            fora = not [k for k in folhas if k in self.janelas]
            folhas = [k for k in folhas if k in self.janelas]
            if fora:
                return [(None, ('incerto', 'nenhuma folha medida toca este evento', []), [])]
        return [(k, x, colas) for k in folhas or [raiz] for w, colas in [self._folha(k, raiz)] if (x := _tempo(v, s, w))]


def _ler_sistemas(db, linha, hs):
    """{hash: (id do item, id do BIN, caminho do BIN, ficha inteira)} pela ordem dos BINs do slot"""
    r, hs = {}, list(hs)
    for a in range(0, len(hs), 400):
        q = hs[a:a + 400]
        for h, i, b, k, dados in db.execute(f'''select x.h, x.item, x.bin, s.caminho, i.dados from idx.acvfx_slot_bin s join idx.acvfx_bin_item x on x.bin=s.bin join idx.acvfx_item i on i.id=x.item
                                                where s.slot=? and x.h in ({','.join('?' * len(q))}) order by s.ordem''', (linha['id'], *q)):
            if h not in r:
                r[h] = i, b, k, _abre(dados)
    return r


_MEDE = 'papel papel_por disparo dura_s energia_pico_s visivel_s raio area contraste v95 g50 s50 camadas_no_pico'.split()


def _medidas_da_base(db, ch, skin, hs):
    """Medidas já existentes, lidas da base pela identidade da entrada (o mesmo hash no mesmo personagem é a mesma entrada). {hash: dict}"""
    if not _tem(db, 'vfx_sistemas'):
        return {}
    r = {}
    for x in db.execute('select * from vfx_sistemas where ch=? order by skin<>?', (ch, skin)):
        h = int(x['hash'], 16)
        if h in hs and h not in r:
            r[h] = dict(fonte=dict(tabela='vfx_sistemas', id=f"{ch}/{x['skin']}", sistema=x['sistema']), evidencia='C', **{k: x[k] for k in _MEDE if k in x.keys()})
            t = db.execute('select t, cobre, v95, s50 from vfx_tela where ch=? and skin=? and sistema=?', (ch, x['skin'], x['sistema'])).fetchone() if _tem(db, 'vfx_tela') else None
            if t:
                r[h]['desenhado'] = dict(tabela='vfx_tela', evidencia='S', **dict(t))
    return r


def _alcance(db, bins):
    """{BIN: quantos slots indexados o ligam}. É alcance do arquivo, não uso do sistema."""
    return {b: db.execute('select count(*) from idx.acvfx_slot_bin where bin=?', (b,)).fetchone()[0] for b in bins}


def _quem_usa(db, linha, bins, hs):
    """{hash do sistema: [slots com chave para ele]}, entre os slots já indexados que ligam os mesmos BINs"""
    r = defaultdict(list)
    q = ','.join('?' * len(bins))
    for x in db.execute(f'select distinct o.* from idx.acvfx_slot o join idx.acvfx_slot_bin s on s.slot=o.id where s.bin in ({q}) and o.id<>? and o.versao=? order by o.ch, o.skin', (*bins, linha['id'], VERSAO)).fetchall():
        for h in _abrir_slot(db, x).com_chave & hs:
            r[h].append(f"{x['ch']}/{x['skin']}")
    return r


def _passa_por(B, v, alvo, vistas):
    """Algum osso do vínculo desce do osso pedido, pela hierarquia ou por encaixe, num instante em que importa?"""
    if not B or alvo not in B.i:
        return False
    return any(B.i[alvo] in (i for i, _ in _caminho(B, h, de, colas)[0]) for h in (v.get('osso'), v.get('alvo')) if h
               for _, x, colas in vistas for _, a, b in x[2] for de, _ in _instantes(a, b, colas))


def _ausentes(db, linha, hs, top):
    """Sistemas que o resolvedor cita e os BINs do slot não têm. Procura nos slots já indexados do mesmo WAD: é o caso das formas auxiliares, que usam os da dona."""
    achados = defaultdict(list)
    for a in range(0, len(hs), 400):
        q = hs[a:a + 400]
        for h, nome, ch, skin in db.execute(f'''select distinct x.h, i.nome, o.ch, o.skin from idx.acvfx_slot o join idx.acvfx_slot_bin s on s.slot=o.id join idx.acvfx_bin_item x on x.bin=s.bin
                                                join idx.acvfx_item i on i.id=x.item where o.wad=? and i.tipo='sistema' and x.h in ({','.join('?' * len(q))}) order by o.ch, o.skin''', (linha['wad'], *q)):
            achados[h].append((nome, f'{ch}/{skin}'))
    ordem = sorted(hs, key=lambda h: h not in achados)
    return dict(total=len(hs), achados_em_outro_slot=len(achados), itens=[dict(hash=f'{h:08x}', nome=achados[h][0][0] if h in achados else None, slots=[x for _, x in achados.get(h, [])[:4]]) for h in ordem[:top]],
                nota='o resolvedor aponta, mas a entrada não está nos BINs do slot. A busca só cobre os slots deste WAD já indexados')


def _quem_mais_usa(db, item, d, top):
    """Cada textura ou malha do sistema -> quantos outros sistemas e materiais do índice a citam, e alguns nomes. Trocar o arquivo muda todos eles."""
    r = []
    for x in dict.fromkeys(_recurso(v) for e in d.get('emissores', []) for v in e.get('recursos', {}).values()):
        h = _sinal(int(x, 16) if re.fullmatch('[0-9a-f]{16}', x) else _arq(x))
        n = db.execute('select count(*) from idx.acvfx_usa where recurso=? and item<>?', (h, item)).fetchone()[0]
        r.append(dict(recurso=x, outros=n, exemplos=[y[0] for y in db.execute('select i.nome from idx.acvfx_usa u join idx.acvfx_item i on i.id=u.item where u.recurso=? and u.item<>? order by i.id limit 4', (h, item))]))
    return sorted(r, key=lambda x: -x['outros'])[:top]


def _recurso(x):
    return x.lower() if isinstance(x, str) else f'{x:016x}'


def _dizer_emissor(e, sub):
    r = {k: v for k, v in e.items() if k not in ('filhos', 'filtro', 'material', 'submalhas', 'troca_no_corpo', 'mistura', 'recursos')}
    r.update(mistura=MISTURA.get(e.get('mistura'), str(e.get('mistura'))), sem_fim=sem_fim(e), fim_s=_n(fim(e)), recursos={k: _recurso(v) for k, v in e.get('recursos', {}).items()})
    if 'filtro' in e:
        r['filtro'] = _dizer(e['filtro'])
    if 'submalhas' in e:
        r['submalhas'] = [sub(x) for x in e['submalhas']]
    if 'material' in e:
        r['material'] = _nome(e['material'])
    if 'troca_no_corpo' in e:
        r['troca_no_corpo'] = [_dizer_troca(t, sub) for t in e['troca_no_corpo']]
    return r


def _dizer_troca(t, sub):
    return {k: sub(v) if k == 'submalha' else _nome(v) if k == 'material' else _recurso(v) if k in ('textura', 'transicao') else v for k, v in t.items()}


def _combina(texto, s, d, V, nome_do_osso):
    """O pedido livre casa com nome, papel, habilidade, forma ou camada do sistema, com o que o solta ou com o osso em que ele nasce?"""
    n, q = normal(texto).replace(' ', '_'), {PAPEIS.get(x, x) for x in termos(texto)}
    ossos = [nome_do_osso(v[k]) for v in V for k in ('osso', 'alvo') if v.get(k)]
    nomes = [s.nome, habilidade(s.nome) or '', *ossos] + [x for e in d.get('emissores', []) for x in (e.get('nome', ''), e['forma'])]
    return any(n in normal(x).replace(' ', '_') for x in nomes) or bool(q & {papel_do_nome(s.nome), *(PAPEIS.get(v['origem'], v['origem']) for v in V)}) or bool(q) and any(q <= facetas(x, 'vfx', {}) for x in (s.nome, *ossos) if x)


def consultar(db, slot, *, clipe=None, osso=None, lado=None, inicio=None, fim=None, fase=None, componente=None, quadro_inicio=None, quadro_fim=None, top=12, completo=False, previa=0, reversos=False, **resto):
    """Detalhe seletivo de um slot já indexado. Sem filtro, os sistemas com disparo vêm primeiro e os órfãos por último; `denominadores` diz quantos havia, quantos casaram e quantos foram mostrados."""
    slot = dict(slot)
    ch, skin = slot['ch'], int(slot['skin'])
    ref = f'{ch}/{skin}'
    linha = db.execute('select * from idx.acvfx_slot where ch=? and skin=?', (ch, skin)).fetchone()
    if linha is None:
        return _falhou(ref, 'nao_indexado', 'rode indexar antes: ausência no índice não é ausência de efeito')
    if linha['versao'] != VERSAO:
        return _falhou(ref, 'desatualizado', f"gravado por {linha['versao']}: indexe de novo")
    if lado not in (None, 'esquerdo', 'direito'):
        raise ValueError("lado: 'esquerdo' ou 'direito'")
    fase = normal(fase or 'clipe').replace(' ', '_')
    if fase not in FASES:
        raise ValueError('fase deve ser ' + ', '.join(FASES))
    fracao = tuple(float(p if x is None else x) for x, p in ((inicio, 0), (fim, 1)))
    if not 0 <= fracao[0] < fracao[1] <= 1:
        raise ValueError('inicio e fim são frações da fase, de 0 a 1 e em ordem crescente (35 a 65 % = 0.35 e 0.65). Para quadros, use quadro_inicio e quadro_fim')
    quadros = None if quadro_inicio is None and quadro_fim is None else (-math.inf if quadro_inicio is None else float(quadro_inicio), math.inf if quadro_fim is None else float(quadro_fim))
    if quadros and (quadros[1] < quadros[0] or fase != 'clipe' or fracao != (0, 1)):
        raise ValueError('quadro_inicio e quadro_fim vêm em ordem e não se somam a fase, inicio ou fim')
    recorta = bool(quadros) or fase != 'clipe' or fracao != (0, 1)
    if recorta and not clipe:
        raise ValueError('fase, inicio, fim e quadros exigem um clipe')
    m, resumo = _abrir_slot(db, linha), json.loads(linha['resumo'])
    G, top, avisos = m.G or {}, max(1, int(top)), []
    cond = dict(clipe=clipe, osso=osso, lado=lado, janela=None, componente=componente)
    r = dict(id=ref, versao=VERSAO, estado=linha['estado'], origem=dict(wad=linha['wad'], arquivo_igual_ao_indexado=_mesmo_wad(db, ch, linha['marca'])), lacunas=resumo['lacunas'], condicoes=cond,
             contagens=resumo['contagens'], avisos=avisos, limites=LIMITES)
    if desconhecidas := sorted(k for k, v in resto.items() if v is not None):
        avisos.append('opções ignoradas: ' + ', '.join(desconhecidas))
    familia, janelas = None, None
    if clipe and m.G is None:
        return r | dict(estado='sem_grafo', motivo='o slot não tem grafo de animação: nenhum clipe pode ser consultado')
    if clipe:
        hc = _clipe(G, clipe)
        if hc is None:
            import difflib
            nomes = sorted(map(_nome, G))
            return r | dict(estado='clipe_ausente', sugestoes=difflib.get_close_matches(clipe, nomes, 8, .4) or nomes[:20])
        familia = _familia(G, hc)
        folhas = [k for k, q in familia.items() if 'anm' in G[k] and q != 'herdado']
        ritmo = lambda k: 1 / G[k]['tique'] if G[k].get('tique') else 30.
        cond.update(clipe=_nome(hc), relacionados={_nome(k): q for k, q in list(familia.items())[1:40]},
                    folhas=[dict(clipe=_nome(k), anm=G[k]['anm'], fps=_n(ritmo(k)), fps_de='grafo' if G[k].get('tique') else 'padrão de 30: o grafo não diz') for k in folhas[:MAX_FOLHAS]], folhas_omitidas=list(map(_nome, folhas[MAX_FOLHAS:])))
        if recorta:
            janelas = {}
            for k, x in zip(folhas[:MAX_FOLHAS], cond['folhas']):
                x['janela'], J = _janela(db, linha, _nome(k), G[k]['anm'], fase, lado, fracao, quadros)
                x['quadros'] = x['janela'].get('quadros_do_clipe') or _quadros_do_clipe(db, linha, G[k]['anm'])[0]
                janelas[k] = dict(fps=ritmo(k), J=J, n=x['quadros'])
            sem = [x for x in cond['folhas'] if x['janela']['estado'] != 'ok']
            cond['janela'] = dict(fase=fase, fracao=None if quadros else list(fracao), folhas_medidas=len(cond['folhas']) - len(sem), folhas_sem_medida=len(sem), unidade='quadro de cada folha')
            if len(sem) == len(cond['folhas']):
                r['estado'] = sem[0]['janela']['estado'] if sem else 'janela_indisponivel'
                avisos.append('a janela não pôde ser medida em nenhuma folha: os itens são do clipe inteiro e na_janela é desconhecido')
            elif sem:
                avisos.append(f'{len(sem)} folhas sem janela medida, com o motivo em cada uma: nelas na_janela é desconhecido')
            if folhas[MAX_FOLHAS:]:
                avisos.append(f'só as {MAX_FOLHAS} primeiras folhas entram na janela. Fixe uma pelo nome')
    na_janela = None if janelas is None else lambda k, conta: _por_folha(G, janelas, k, conta)

    # vínculos que casam com o pedido
    relogio, alvo = _Relogio(m, familia, janelas), _h(osso)
    medida = janelas is None or any(w['J'] is not None for w in janelas.values())
    if osso and (m.bracos is None or alvo not in m.bracos.i):
        avisos.append(f'{osso} não está no esqueleto lido: só vínculos que citam este nome')
    no_corpo = bool(componente) and 'bracos' in termos(componente)               # mão e braço são lugar, não nome de efeito
    V, duvida = [], []
    for v in m.L:
        v = dict(v)
        if familia is not None:
            v['escopo'] = familia.get(v.get('clipe')) if v['origem'] == 'clipe' or v.get('clipe') else dict(ocioso='sempre', condicao='condicional').get(v['origem'])
            if v['escopo'] is None:
                continue
        vistas = relogio.ver(v)
        if not vistas:
            continue
        v['braco'] = _no_braco(m, v, [(k, a, x[1], [(b, c)], colas) for k, x, colas in vistas for a, b, c in x[2]])
        k, x, _ = min(vistas, key=lambda y: SITUACOES.index(y[1][0]))
        if familia is not None:
            v['tempo'] = _sem_vazio(dict(situacao=x[0], motivo=x[1], por_folha={_nome(k): y[0] for k, y, _ in vistas if k} if len({y[0] for _, y, _ in vistas}) > 1 or janelas and 1 < len(janelas) != len(vistas) else None))
        if recorta:
            v['na_janela'] = dict(acionado='comeca', persistente='sempre' if v['origem'] == 'ocioso' else 'continua', condicional='condicional').get(x[0])
        if osso and alvo not in (v.get('osso'), v.get('alvo')) and not _passa_por(m.bracos, v, alvo, vistas):
            continue
        if lado or no_corpo:
            nele = [b for b in v['braco'] if lado in (None, b['lado'])]
            if not nele:
                continue
            incerto = all(b['situacao'] == 'incerto' for b in nele)
        else:
            incerto = x[0] == 'incerto'
        (duvida if incerto and recorta and medida else V).append(v)               # o que os arquivos não provam não escolhe sistema: sai à parte
    filtrado = familia is not None or bool(osso or lado or no_corpo)
    escolha = list(dict.fromkeys(v['sistema'] for v in V if v['sistema'])) if filtrado else [*dict.fromkeys(v['sistema'] for v in m.L if v['sistema']), *sorted(m.com_chave - m.citados, key=lambda h: m.S[h].nome)]
    if filtrado:                                                              # o filho nasce onde o pai estiver
        for h in escolha:
            escolha += [f for f in sorted(m.filhos.get(h, ())) if f not in escolha]
    else:
        escolha += sorted(m.S.keys() - set(escolha), key=lambda h: m.S[h].nome)
    if componente and not no_corpo:
        candidatos = list(dict.fromkeys([*escolha, *(v['sistema'] for v in duvida if v['sistema'])]))
        F, dele = _ler_sistemas(db, linha, candidatos), defaultdict(list)
        for v in V + duvida:
            dele[v['sistema']].append(v)
        casa = {h for h in candidatos if _combina(componente, m.S[h], F[h][3], dele[h], lambda h: _nome_do_osso(m.bracos, h))}
        escolha, V, duvida = [h for h in escolha if h in casa], [v for v in V if v['sistema'] in casa], [v for v in duvida if v['sistema'] in casa]
    if componente and not escolha:
        avisos.append(f'nenhum sistema do pedido casa com {componente!r} por nome, papel, forma, disparo ou osso. A busca é por nome: não prova que o efeito não exista')
    detalha = bool(filtrado or componente or completo or previa)
    casaram, escolha = len(escolha), escolha[:top]
    F, hs = _ler_sistemas(db, linha, escolha), set(escolha)
    base, alcance = _medidas_da_base(db, ch, skin, hs), _alcance(db, {F[h][1] for h in escolha})
    usa = _quem_usa(db, linha, sorted({F[h][1] for h in escolha}), hs) if reversos and escolha else None
    sub, pais = _nome_de_submalha(m), defaultdict(set)
    for a, B in m.filhos.items():
        for b in B:
            pais[b].add(m.S[a].nome)
    por_sistema, chaves = defaultdict(list), defaultdict(list)
    for v in V if filtrado else m.L:
        if v['origem'] != 'filho':
            por_sistema[v['sistema']].append(v)
    for k, A in m.R.items():
        for a in A:
            chaves[a].append(_nome(k))
    r['sistemas'], vezes = [], Counter(s.nome for s in m.S.values())
    for h in escolha:
        s, (item, b, _, d) = m.S[h], F[h]
        disparos = por_sistema[h]
        r['sistemas'].append(dict(
            id=f'{ref}#vfx/{s.nome}' + ('' if vezes[s.nome] == 1 else f'~{h:08x}'), nome=s.nome, hash=f'{h:08x}', papel=dict(valor=papel_do_nome(s.nome), evidencia='I'), habilidade=dict(valor=habilidade(s.nome), evidencia='I'),
            dono=dict(valor=f'{s.dono[0]}/{s.dono[1]}' if s.dono else None, relacao=_relacao(s.dono, ch, skin, m.skin.get('pai')), evidencia='I'),
            situacao='com disparo' if h in m.citados else 'com chave, disparo desconhecido' if h in m.com_chave else 'órfão neste slot', variante=m.do_nivel.get(h), chaves=chaves[h][:6],
            disparos=dict(total=len(disparos), itens=[_dizer_vinculo(v, m) for v in disparos[:6]]), pais=sorted(pais[h]), filhos=sorted(m.S[f].nome for f in m.filhos.get(h, ())), em_ciclo=h in m.ciclo,
            partilha=dict(slots_que_ligam_o_bin=alcance[b], conteudos_iguais=db.execute('select count(*) from idx.acvfx_bin_item where item=?', (item,)).fetchone()[0],
                          **(dict(slots_com_chave=len(usa[h]), exemplos=usa[h][:12], recursos=_quem_mais_usa(db, item, d, top)) if usa is not None else {})),
            tempo=dict(sem_fim=s.sem_fim > 0, fim_s=_n(s.fim) if not s.sem_fim else None, emissores_sem_fim=s.sem_fim, evidencia='C'),
            **{k: v for k, v in d.items() if k in ('som', 'som_continuo', 'voz', 'voz_continua', 'adianta_s', 'escala_teto', 'raio_visivel', 'copia_da_pose', 'escala_do_osso')},
            troca_no_corpo=[_dizer_troca(t, sub) for t in d.get('troca_no_corpo', [])], emissores=dict(total=s.n, ativos=s.ativos, presos=s.presos, evidencia='E', itens=[_dizer_emissor(e, sub) for e in d.get('emissores', [])[:top]] if detalha else None),
            base=base.get(h)))
    braco = [(v, b) for v in V + duvida for b in v['braco'] if lado in (None, b['lado'])]
    dos = lambda *q: [_impacto(m, v, b) for v, b in braco if b['situacao'] in q][:top]
    certos = [x for x in braco if x[1]['situacao'] in SITUACOES[:2]]
    r['braco'] = dict(estado='sem esqueleto lido' if m.bracos is None else 'ok', juntas_reconhecidas=sorted(m.bracos.j.values()) if m.bracos else None, vinculos=len(certos) if m.bracos else None,
                      por_lado=dict(Counter(b['lado'] for _, b in certos)) if m.bracos else None, por_situacao={k: sum(b['situacao'] == k for _, b in braco) for k in SITUACOES} if m.bracos else None,
                      itens=dos(*SITUACOES[:2]), condicionais=dos('condicional'), incertos=dos('incerto'),
                      aviso='vinculos, por_lado e itens só contam o que os arquivos provam: disparo no trecho ou persistência com fim conhecido. Condicional e incerto saem à parte. '
                            'Osso de arma ou buffbone que não desce do braço só conta nos quadros em que o clipe o encaixa nele. Se ele imita a mão por animação própria, regrave os dois juntos.')
    if recorta:
        r['incertos'] = dict(total=len(duvida), itens=[_dizer_vinculo(v, m) for v in duvida[:top]])
        if duvida:
            avisos.append(f'{len(duvida)} vínculos podem estar vivos no trecho, sem prova nos arquivos: estão em incertos, com o motivo, e não entram em sistemas')
    r['vinculos'] = [_dizer_vinculo(v, m) for v in V if v['estado'] != 'ok'][:top]
    r.update(_ao_redor(db, m, familia, sub, top, ch, linha, na_janela))
    n = len(m.S)
    if not detalha:
        avisos.append('visão geral: os emissores saem um a um quando há clipe, osso, lado ou componente no pedido')
    r['ciclos'] = dict(total=len(m.ciclo), sistemas=sorted(m.S[h].nome for h in m.ciclo)[:top])
    r['orfaos'] = dict(total=len(o := sorted(m.S.keys() - m.com_chave - m.citados, key=lambda h: m.S[h].nome)), exemplos=[m.S[h].nome for h in o[:top]], nota='estão nos BINs ligados, sem chave neste slot. Outro slot pode usá-los')
    r['ausentes'] = _ausentes(db, linha, m.ausentes, top)
    r['denominadores'] = dict(
        sistemas=dict(no_slot=n, casaram=casaram, mostrados=len(escolha)),
        emissores=dict(no_slot=sum(s.n for s in m.S.values()), nos_mostrados=sum(m.S[h].n for h in escolha), mostrados=sum(min(m.S[h].n, top) for h in escolha) if detalha else 0),
        vinculos=dict(no_slot=len(m.L), casaram=len(V), incertos=len(duvida) if recorta else None, na_janela={str(k or 'desconhecido'): n for k, n in Counter(v['na_janela'] for v in V).items()} if recorta else None),
        previas=dict(**_base_medida(db, ch, skin), com_medida_entre_mostrados=len(base), pedidas=0, feitas=0),
        slots_indexados=db.execute('select count(*) from idx.acvfx_slot').fetchone()[0])
    if (completo or previa) and escolha:
        _do_wad(db, linha, m, r, F, escolha, V, familia, janelas, completo, min(int(previa), 4))
    return r


def _mesmo_wad(db, ch, marca):
    try:
        return _wad(db, ch)[2] == marca
    except (KeyError, OSError, SystemExit):
        return None


def _ao_redor(db, m, familia, sub, top, ch, linha, na_janela):
    """O que muda na tela sem ser partícula: peças, texturas, materiais, som, ícones, variantes e personagens auxiliares do mesmo WAD"""
    vis, som, G = [], [], m.G or {}
    for hc in familia if familia is not None else G:
        for t, q0, q1, d in G.get(hc, {}).get('eventos', []):
            x = dict(clipe=_nome(hc), quadro=q0 or 0., ate=q1, evidencia='E')
            if na_janela:                                                     # troca de peça sem fim marcado dura até o clipe acabar; o som, ninguém sabe
                x['na_janela'], por = na_janela(hc, lambda w: _na_janela(q0 or 0., math.inf if q1 is None and t != 'som' else q1, w['J']))
                if x['na_janela'] is False:
                    continue
                if por:
                    x['por_folha'] = por
            if t in ('visibilidade', 'ociosos', 'opacidade'):
                vis.append(x | dict(tipo=dict(visibilidade='submalha', ociosos='efeitos ociosos').get(t, t), **{k: [sub(z) for z in v] if k in ('mostra', 'esconde') else v for k, v in d.items()}))
            elif t == 'som':
                som.append(x | dict(som=d.get('som'), laco=bool(d.get('laco')), mata=bool(d.get('mata'))))
    M, malha = m.materiais, m.skin.get('malha', {})
    no_corpo = {malha.get('material'), *(t.get('material') for t in malha.get('trocas', []))} - {None}
    mats = sorted(M, key=lambda h: (h not in no_corpo, 'trocas' not in M[h][2], M[h][1] or ''))
    variantes = [dict(tipo='nível ou forma', nome=n, sistemas_proprios=sum(q == n for q in m.do_nivel.values()), mostra=[sub(x) for x in (g or {}).get('mostra', [])], esconde=[sub(x) for x in (g or {}).get('esconde', [])],
                      troca_malha='skn' in (g or {}).get('malha', {}), estado='ok' if g else 'entrada ausente', evidencia='E') for n, g in m.niveis]
    variantes += [dict(tipo='condição', nome=f'condicao{i}', quando={k: _dizer(c[k]) for k in ('dono', 'origem') if k in c}, efeitos=len(c.get('efeitos', [])), mostra=[sub(x) for x in c.get('mostra', [])],
                       esconde=[sub(x) for x in c.get('esconde', [])], evidencia='E') for i, c in enumerate(m.skin.get('condicoes', []))
                  if familia is None or not (a := _hashes_de([c.get('dono'), c.get('origem')]) & G.keys()) or a & familia.keys()]
    parentes = [x[0] for x in db.execute('select ch from campeoes where wad=? and ch<>? order by ch', (linha['wad'], ch))]
    return dict(
        visibilidade=dict(escondidas_no_comeco=malha.get('esconde', []), eventos=len(vis) if m.G is not None else None, itens=vis[:top]),
        materiais=dict(total=len(M), no_corpo=len(no_corpo), ausentes=sum(h not in M for h in no_corpo), itens=[dict(
            nome=M[h][1] or f'{h:08x}', no_corpo=h in no_corpo, texturas={k: _recurso(v) for k, v in M[h][2].get('texturas', {}).items()}, dinamico=bool(M[h][2].get('dinamico')), evidencia='E',
            trocas_de_textura=[dict(amostra=t.get('amostra'), opcoes=[dict(textura=_recurso(o['textura']) if 'textura' in o else None, quando=_dizer(o.get('quando'))) for o in t.get('opcoes', [])]) for t in M[h][2].get('trocas', [])],
            parametros=[dict(nome=p.get('nome'), quando=[_nome(c) for c in p.get('quando', [])]) for p in M[h][2].get('parametros', [])]) for h in mats[:top]]),
        sons=dict(bancos=m.skin.get('bancos', []), eventos_no_clipe=len(som) if m.G is not None else None, itens=som[:top], evidencia='E'),
        icones=dict(skin={k: _recurso(v) for k, v in m.skin.get('icones', {}).items()}, niveis={n: {k: _recurso(v) for k, v in g['icones'].items()} for n, g in m.niveis if g and 'icones' in g},
                    habilidades={n or f'{h:08x}': d['icones'] for h, (_, n, d) in m.feiticos.items() if 'icones' in d}, evidencia='E'),
        projeteis=[dict(feitico=n or f'{h:08x}', clipe=d.get('clipe'), quadro_do_disparo=d.get('quadro'), **{k: _nome(v) if k == 'movimento' else v for k, v in d['missil'].items()}, evidencia='E')
                   for h, (_, n, d) in m.feiticos.items() if 'missil' in d and (familia is None or _h(d.get('clipe')) in familia)][:top],
        variantes=dict(total=len(variantes), itens=variantes[:top]), auxiliares=dict(carregados_com_a_skin=m.skin.get('auxiliares', []), no_mesmo_wad=parentes))


# ------------------------------------------------------------------ de volta ao WAD, só a pedido
def _do_wad(db, linha, m, r, F, escolha, V, familia, janelas, completo, previa):
    """Reabre as entradas escolhidas. O conteúdo tem de ser o indexado: se o WAD mudou, diz isso em vez de misturar versões."""
    pr = r['denominadores']['previas']
    pr['pedidas'] = min(previa, len(escolha))
    r['previas'] = []
    if not r['origem']['arquivo_igual_ao_indexado']:
        r['avisos'].append('o WAD mudou ou não está instalado: sem campos completos nem prévia até indexar de novo')
        return
    nome, p, marca = _wad(db, linha['ch'])
    pac, abertas = _pacote(p, marca), {}
    alvos = escolha if completo else []
    for k in {F[h][2] for h in alvos}:
        versao, _, E = _cortar(pac.ler(k & (1 << 64) - 1))
        abertas.update((x.hash, x) for x in _entradas(versao, [e for e in E if e[1] in alvos and F[e[1]][2] == k]))
    for x in r['sistemas'] if completo else ():
        e = abertas.get(int(x['hash'], 16))
        x['completo'] = {_nome(f.hash): _dizer(_cru(f)) for f in e.dado} if e is not None else None
    if previa:
        r['previas'] = _previas(pac, linha, m, escolha[:previa], V, familia, janelas)
        pr.update(feitas=sum(bool(x.get('leitura')) for x in r['previas']), aparecem=sum(x['estado'] == 'ok' for x in r['previas']))


def _previas(pac, linha, m, hs, V, familia, janelas):
    chave = lambda h, v: (linha['marca'], linha['ch'], linha['skin'], h, *((v or {}).get(k) for k in ('clipe', 'quadro', 'osso')), str(janelas))
    feitas, f, cena = [], None, None
    try:
        for h in hs:
            v = _do_clipe(V, h, familia)
            if (x := _PREVIAS.pega(chave(h, v))) is None:
                if f is None:
                    from .base.cor import DoJogo
                    f = DoJogo(pac.caminho)
                try:
                    cena = cena or _Cena(f, linha['ch'], linha['skin'], m)
                    x = _PREVIAS.guarda(chave(h, v), cena.medir(h, v, familia, janelas))
                except (KeyError, ValueError, OSError, IndexError, StopIteration, SystemExit, RuntimeError) as e:
                    x = dict(sistema=m.S[h].nome, estado='falhou', motivo=f'{type(e).__name__}: {str(e)[:160]}', evidencia='S')
            feitas.append(x)
    finally:
        if f is not None:
            f.fecha()
    return feitas


def _do_clipe(V, h, familia):
    """O vínculo que põe o sistema em cena: o evento do clipe, ou o efeito persistente preso a um osso. None: a prévia sai sem corpo, com o motivo"""
    if familia is None:
        return None
    L = [v for v in V if v['sistema'] == h and v.get('osso') and v['origem'] in ('clipe', 'ocioso', 'condicao')]
    v = min(L, key=lambda v: v['origem'] != 'clipe', default=None)
    return v if v is None or v['origem'] == 'clipe' else v | dict(clipe=next(iter(familia)), persistente=True)


class _Cena:
    """A prévia de `previa_vfx` sem projeto: texturas, malhas, corpo e pose vêm do WAD, num temporário que some no fim."""
    PX, AMOSTRAS = 120, 16

    def __init__(self, f, ch, skin, m):
        from . import cena_validacao as cv, previa_vfx as pv
        from .base import cor, efeitos_censo
        self.f, self.m, self.cv, self.pv, self.cor, self.censo = f, m, cv, pv, cor, efeitos_censo
        self.F = cor.Ficha(f, ch, skin)
        S = {}
        for l in (None, *self.F.links):
            b = self.F.b if l is None else (f.bin(l) or (None,))[0]
            for e in b.entradas if b else ():
                if e.hash in m.S and e.classe == H('VfxSystemDefinitionData'):
                    S.setdefault(e.hash, e)
        self.S = S
        vezes = Counter(s.nome for s in m.S.values())
        nomes = {h: m.S[h].nome + ('' if vezes[m.S[h].nome] == 1 else f'~{h:08x}') for h in S}

        class DoWad(pv.Previa):
            """`Previa` lê textura e malha por caminho de projeto; aqui, do WAD"""
            def __init__(p):
                p.le = p.orig = p._extrai
                p.S = p.O = {nomes[h]: [e for k in ('complexEmitterDefinitionData', 'simpleEmitterDefinitionData') for e in fm.valor(x, k) or []] for h, x in S.items()}
                p.tex, p.fora, p.fundura, p.corpo, p.proj, p.modelo, p.original = {}, set(), None, None, None, 'principal', True
                p.filhos = {**nomes, **{k: nomes[A[0]] for k, A in m.R.items() if A[0] in nomes}}

            def _extrai(p, rel):
                q = f.d / f'{_arq(rel):016x}'
                if not q.exists() and f.tem(rel):
                    q.write_bytes(f.bytes(rel))
                return q

            def textura(p, rel):
                import numpy as np
                k = _recurso(rel) if rel else ''
                if k not in p.tex:
                    p.tex[k] = f.tex(rel, 256).astype(float) / 255 if rel and f.tem(rel) else np.ones((4, 4, 4))
                    f.t.clear()
                return p.tex[k]

            def _existe(p, rel, k, nome):
                return bool(rel) and f.tem(rel)

            def _preso(p, img, e, P, *a):
                if p.corpo is None:                                             # sem pose escolhida não se inventa corpo
                    p.fora.add(('', fm.valor(e, 'emitterName')))
                    return
                pv.Previa._preso(p, img, e, P, *a)

        self.v, self.nomes, self.palcos = DoWad(), nomes, {}

    def palco(self, folha, familia):
        """Corpo no clipe, com as peças que os eventos do grafo mostram e escondem"""
        if folha in self.palcos:
            return self.palcos[folha]
        import numpy as np
        from .esqueleto import Esqueleto, deformar, para_interno
        f, F, m, pv = self.f, self.F, self.m, self.pv
        a, c = F.aspecto(), m.G[folha]
        E, d = Esqueleto(f.bytes(a['skl'])), self.cor.ler_malha(f.bytes(a['skn']))
        T, R, S, _, _ = fm.ler_anm(f.bytes(int(c['anm'], 16)), E.sk)
        w = d['v']['w'].astype(float)
        ossos = np.where(w > 0, E.infl[np.minimum(d['b'], len(E.infl) - 1)], 0)
        subs, pos, W = [s for s in d['subs'] if s[4] >= 3], para_interno(d['v']['p']), E.fk(T, R, S)
        ev = sorted(((q0 or 0., math.inf if q1 is None else q1, x) for k in familia if familia[k] != 'folha' or k == folha for t, q0, q1, x in m.G[k].get('eventos', []) if t == 'visibilidade'), key=lambda x: x[0])

        def mostra(_, quadros):
            r = []
            for q in quadros:
                v = {H(s[0]) for s in subs} - F.esconde()
                for q0, q1, x in ev:
                    if q0 <= q <= q1:
                        v = (v | set(x.get('mostra', []))) - set(x.get('esconde', []))
                r.append([H(s[0]) in v for s in subs])
            return np.array(r)

        def poses(_, quadros):
            V = deformar(pos, ossos, w, W[np.clip(np.asarray(quadros, int), 0, len(W) - 1)] @ E.inv)
            return np.where(np.abs(V).max(-1, keepdims=True) > LONGE / 100, [0., 0., -.5], V)      # a Riot esconde peça jogando o osso a quilômetros: vai para baixo do chão, fora do desenho e da câmera
        P = object.__new__(pv.Palco)
        P.m = SimpleNamespace(E=E, uv=d['v']['uv'].astype(float), F=np.concatenate([d['idx'][s[3]:s[3] + s[4] // 3 * 3].reshape(-1, 3)[:, [0, 2, 1]] for s in subs]),
                              M=np.concatenate([np.full(s[4] // 3, k) for k, s in enumerate(subs)]), mostra=mostra, poses=poses)
        P.clipe, P.k, P.W, P.fps, P.tex = _nome(folha), 100. * a['escala'], W, 1 / c['tique'] if c.get('tique') else 30., []
        for s in subs:
            t = next((x for x in F.cor_de(a, s[0])[0] if f.tem(x)), None)
            P.tex.append(f.tex(t, 256)[..., :3].astype(float) / 255 if t else np.full((4, 4, 3), .5))
            f.t.clear()
        self.palcos[folha] = P
        return P

    def medir(self, h, v, familia, janelas):
        """Um sistema sozinho: no clipe e no osso que o soltam, ou no chão vazio quando o disparo não é conhecido. -> dict (S)"""
        import numpy as np
        cv, pv, p, PX, nome = self.cv, self.pv, self.v, self.PX, self.nomes[h]
        L, E, _ = self.censo.sistema(self.S[h], self.censo.Texturas(self.f))
        fichas = [cv.iv.emissor(e) for e in cv._emissores(p, nome)]
        r = dict(sistema=self.m.S[h].nome, estado='ok', evidencia='S', observado_no_cliente=False,
                 medida=dict(evidencia='C', **{k: self.censo._limpo(L).get(k) for k in ('area', 'raio', 'contraste', 'v95', 'g50', 's50', 'energia_pico_s', 'visivel_s', 'camadas_no_pico')}))
        if not fichas:
            return r | dict(estado='sem emissor ligado', leitura=None)
        laco, dura = any(x['laco'] for x in fichas), min(max(x['fim'] for x in fichas), cv.SOBRA)
        P, J, falta = None, None, 'o sistema não tem, neste pedido, clipe com osso que o solte: desenhado sozinho no chão'
        if v is not None:
            podem = [v['clipe']] if 'anm' in self.m.G[v['clipe']] else [k for k, q in _familia(self.m.G, v['clipe']).items() if 'anm' in self.m.G[k] and k in familia and q != 'herdado']
            folha = next((k for k in podem if janelas and (janelas.get(k) or {}).get('J')), podem[0] if podem else None)
            J = (janelas or {}).get(folha, {}).get('J')
            try:
                P = self.palco(folha, familia)
                x = dict(efeito=nome, osso=self.m.bracos.nomes[self.m.bracos.i[v['osso']]], quadro=v.get('quadro', 0.), voo=None)
                if v.get('persistente') and laco:
                    x['quadro'] = -2 * P.fps                                    # já estava ligado quando o clipe começou
            except (KeyError, ValueError, StopIteration, AttributeError) as e:
                P, falta = None, f'sem corpo: {type(e).__name__} {str(e)[:100]}'
        p.corpo, p.fundura = None, None
        p.fora.clear()
        if P is not None:
            q0 = max(x['quadro'], 0.)
            fim_ = len(P.W) - 1 if laco else q0 + dura * P.fps
            vale = [z for z in range(math.ceil(q0), max(math.ceil(q0), int(fim_)) + 1) if not J or any(a <= z <= b for a, b in J)]
            if not vale:
                return r | dict(estado='fora da janela', leitura=None)
            q = [vale[z] for z in sorted({int(z) for z in np.linspace(0, len(vale) - 1, self.AMOSTRAS)})]
            perto = [z for z in (q0, *q) if np.abs(P.osso(x['osso'], z)[1]).max() < LONGE]
            if not perto:
                return r | dict(estado='osso fora de cena', motivo=f"o clipe joga {x['osso']} para longe: o efeito nasce onde ninguém vê, ou o jogo o põe em outro lugar", leitura=None)
            larg, centro = cv._camera(P, [x | dict(quadro=perto[0])], p, perto[-1])

            def cena(z, tapa=True, fundo=pv.CHAO):
                sem, fundura = P.desenhar(z, PX, larg, centro, fundo=fundo)
                p.fundura = fundura if tapa else None
                return sem, pv.soltar(P, p, x, z, sem.copy(), PX, larg, centro), fundura > -1e8
            t = lambda z: z / P.fps
        else:
            larg, centro, q = float(np.clip(2.6 * max([z['tamanho'] for z in fichas if not z['malha']] or [250]), 350, 1300)), (0, 90, 0), [float(z) for z in np.linspace(0, dura, self.AMOSTRAS + 1)[1:]]

            def cena(z, tapa=True, fundo=pv.CHAO):
                sem = np.ones((PX, PX, 3)) * fundo
                return sem, p.quadro(nome, z, PX, larg, centro=centro, img=sem.copy()), np.zeros((PX, PX), bool)
            t = lambda z: z
        D = [np.abs(com - sem).max(-1) for sem, com, _ in map(cena, q)]
        leitura = np.array([np.where(d > cv.VISTO, d, 0).sum() for d in D]) / PX ** 2 * 100
        k = int(leitura.argmax())
        r.update(condicoes=dict(clipe=_nome(v['clipe']) if P else None, folha=P.clipe if P else None, janela=[list(map(float, z)) for z in J if not any(map(math.isinf, z))] if J else None, osso=x['osso'] if P else None, quadro_do_disparo=x['quadro'] if P else None, persistente=bool(v.get('persistente')) if P else None, corpo=P is not None, motivo_sem_corpo=None if P else falta,
                                camera='jogo a 56 graus, ortográfica', largura=round(float(larg), 1), px=PX, amostras=len(q), fundo='chão médio da prévia', visto=cv.VISTO),
                 camadas_fora=sorted({str(b) for _, b in p.fora}), leitura=dict(unidade='% da tela x contraste', instantes=[_n(t(z)) for z in q], relogio='do clipe, em s' if P else 'do disparo, em s', valores=[_n(float(z)) for z in leitura]))
        if leitura[k] < cv.MINIMO:
            return r | dict(estado='não aparece', pico=None, area_pct=None, contraste=None, oclusao=None)
        z = q[k]
        sem, com, corpo = cena(z)
        r['pico'] = dict(instante_s=_n(t(z)), quadro=z if P else None, leitura=_n(float(leitura[k])), na_borda_da_amostra=k in (0, len(q) - 1), cortado_pela_camera=bool((D[k][[0, -1]] > cv.VISTO).any() or (D[k][:, [0, -1]] > cv.VISTO).any()))
        r['area_pct'] = _n(100 * float((D[k] > cv.VISTO).mean()))
        r['contraste'] = {n: cv.contraste(*(y := cena(z, fundo=cv._tom(Lum)))[:2], y[2])['efeito'] for n, Lum in cv.FUNDOS.items()}
        if P is not None:
            livre = np.abs(cena(z, tapa=False)[1] - sem).max(-1) > cv.VISTO
            r['oclusao'] = dict(tapado_pelo_corpo_pct=_n(100 * max(0., 1 - float((D[k] > cv.VISTO).sum()) / livre.sum())) if livre.any() else None,
                                cobre_o_corpo_pct=_n(100 * float((D[k] > cv.VISTO)[corpo].mean())) if corpo.any() else None, nota='só o corpo do próprio campeão; terreno, tropas e paredes não entram')
        else:
            r['oclusao'] = None
        return r
