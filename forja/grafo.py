"""Grafo de animação: qual .anm cada clipe toca e que submeshes aparecem em cada quadro."""
import collections
import csv
import functools
import re
from . import formatos as fm

PARADO = 'Idle1', 'Idle', 'Idle1_Base', 'Idle_Base'                        # o clipe a que o motor volta quando um golpe acaba e ninguém pediu outro
SEM_VOLTA = 'Recall', 'Death'                                            # acabam com o campeão fora dali: ninguém vê a volta deles ao parado


def caminhos(proj):
    """u64 -> caminho interno, pelo índice gravado em `extrair`."""
    with open(proj.original / 'conteudo_do_wad.csv', encoding='utf8') as f:
        return {int(l['hash'], 16): l['caminho'] for l in csv.DictReader(f)}


def clipes(proj, modelo='principal', original=False):
    """[(hash do clipe, campo do clipe, caminho do .anm)] dos clipes atômicos. Arquivo sem nome conhecido sai com o próprio hash, como a Forja o guarda no pacote."""
    rel = proj.rel(modelo, 'bin_anim')
    b = fm.ler_bin(proj.orig(rel) if original else proj.novo(rel))
    onde, r = caminhos(proj), []
    if not original:                                                   # o arquivo que a skin criou não está no WAD da Riot: sem isto o clipe novo saía como arquivo que falta
        onde |= {fm.hash_caminho(x): x for p in proj.pacote.rglob('*.anm') if (x := p.relative_to(proj.pacote).as_posix().lower())}
    for e in b.entradas:
        for k, c in fm.valor(e, 'mClipDataMap', []) or []:
            if (p := arquivo_do(c)) is not None:
                r.append((k, c, (p if isinstance(p, str) else onde.get(p, f'{p:016x}.anm')).lower()))
    return r


def tocados(proj, modelo='principal', original=False):
    """{caminho do .anm: [hash dos clipes que o tocam]}: tudo o que o jogo pode tocar nesta skin.

    A pasta de animações da skin não responde isso. Três em cada quatro skins da Riot tocam também arquivos da skin base, em média 6 de cada 10: quem lista a pasta
    deixa de converter e de conferir a maior parte. Caso real: o W do Zed 13 toca `skins/base/animations/zed_spell2.anm`; sem conversão para o esqueleto novo, a placa
    do olho saía 35 cm do rosto, e nenhuma medida via."""
    if 'bin_anim' not in proj.modelos()[modelo]:
        return {}
    f = proj.rel(modelo, 'bin_anim')
    f, indice = proj.orig(f) if original else proj.novo(f), proj.original / 'conteudo_do_wad.csv'
    if not f.is_file() or not indice.is_file():                        # projeto que ainda não foi extraído
        return {}
    chave = str(f), f.stat().st_mtime_ns, str(indice), indice.stat().st_mtime_ns
    if chave not in _TOCADOS:
        r = {}
        for k, _, anm in clipes(proj, modelo, original):
            r.setdefault(anm, []).append(k)
        if len(_TOCADOS) > 16:
            _TOCADOS.clear()
        _TOCADOS[chave] = r
    return _TOCADOS[chave]


_TOCADOS = {}                                                          # abrir o grafo custa mais que quase toda medida, e a lista é pedida a cada clipe


def no_original(proj, rel, modelo='principal'):
    """O .anm do original com que comparar `rel`: o mesmo arquivo ou, se a skin trocou o arquivo do clipe, o que o mesmo clipe tocava antes. None: a skin criou o clipe."""
    era, rel = tocados(proj, modelo, True), rel.lower()
    if rel in era or not era:
        return rel
    antes = {k: anm for anm, L in era.items() for k in L}
    return next((antes[k] for k in tocados(proj, modelo).get(rel, ()) if k in antes), None)


def ritmo(proj, rel, modelo='principal', original=False):
    """Quadros por segundo com que o JOGO toca o .anm `rel`: 1 / mTickDuration do grafo da skin; 30 se ele não diz. A taxa escrita no arquivo é ignorada pelo motor (base/MOTOR.md).

    Caso real: no Zed 13 o R toca a 50 e a volta dele a 15; medir a 30 dava metade do tempo."""
    if 'bin_anim' not in proj.cfg['modelo'][modelo]:
        return 30.
    b = proj.rel(modelo, 'bin_anim')
    b = proj.orig(b) if original else proj.novo(b)
    return _ritmos(str(b), b.stat().st_mtime_ns).get(fm.hash_caminho(rel.lower()), 30.)


@functools.lru_cache(8)
def _ritmos(bin_anim, _hora):
    """{hash do .anm: quadros por segundo}. Arquivo usado por clipes de ritmos diferentes: vale o ritmo da maioria."""
    r = collections.defaultdict(collections.Counter)
    for e in fm.ler_bin(bin_anim).entradas:
        for _, c in fm.valor(e, 'mClipDataMap', []) or []:
            res = fm.campo(c, 'mAnimationResourceData')
            p = fm.valor(res, 'mAnimationFilePath') if res is not None else None
            if p is not None:
                t = fm.valor(c, 'mTickDuration')
                r[p if isinstance(p, int) else fm.hash_caminho(p.lower())][round(1 / t, 2) if t else 30.] += 1
    return {k: v.most_common(1)[0][0] for k, v in r.items()}


def em_trinta(n, fps):
    """Quadros do clipe que caem em cada 1/30 s, para vídeo a 30: um clipe de 15 dobra, um de 50 pula."""
    return [min(n - 1, round(i * fps / 30)) for i in range(round((n - 1) / fps * 30) + 1)]


def eventos_dos_pais(proj, modelo='principal', original=False):
    """{hash do clipe: [(nome, evento)]} herdados dos clipes que o chamam (paramétrico, seletor, condição, paralelo, sequência).

    Caso real: a Riot escondia o shuriken do Zed no clipe-pai `Spell1`. A prévia só lia o filho e mostrava na mão uma arma que o jogo nunca desenhou.
    """
    rel, r = proj.rel(modelo, 'bin_anim'), {}
    for e in fm.ler_bin(proj.orig(rel) if original else proj.novo(rel)).entradas:
        mapa = dict(fm.valor(e, 'mClipDataMap', []) or [])
        for c in mapa.values():
            ev = fm.valor(c, 'mEventDataMap', []) or []
            fila, vistos = [c] if ev else [], set()
            while fila:
                for f in fm.percorrer(fila.pop()):
                    if not isinstance(f, fm.nu.Campo) or f.hash not in _filhos():
                        continue
                    for k in f.dado if isinstance(f.dado, list) else [f.dado]:
                        if k in mapa and k not in vistos:
                            vistos.add(k)
                            r.setdefault(k, []).extend(ev)
                            fila.append(mapa[k])
    return r


@functools.cache
def _filhos():
    """Hashes dos campos que apontam para outro clipe. No primeiro uso: importar este módulo não exige o núcleo."""
    return {fm.H(x) for x in ('mClipName', 'mClipNameList', 'mTrueConditionClipName', 'mFalseConditionClipName')}


def __getattr__(nome):
    if nome == '_FILHOS':
        return _filhos()
    raise AttributeError(f'module {__name__!r} has no attribute {nome!r}')


def visibilidade(proj, modelo, nomes, original=False):
    """{caminho do .anm: função(quadro) -> conjunto de submeshes visíveis}, a do primeiro clipe que toca o arquivo. As outras em `aparencias`.

    Sem isso a prévia mostra arma errada: muitas skins trocam submesh por evento.
    """
    return {anm: L[0][1] for anm, L in aparencias(proj, modelo, nomes, original).items()}


def aparencias(proj, modelo, nomes, original=False):
    """{caminho do .anm: [(hash do clipe, função(quadro) -> submeshes visíveis)]}: um arquivo tocado por dois clipes pode mostrar peças diferentes em cada um."""
    cfg = proj.cfg['modelo'][modelo]
    esc = {fm.H(x.strip()) for x in cfg.get('ocultar', [])}
    h = {fm.H(n): n for n in nomes}
    base = {n for k, n in h.items() if k not in esc}
    r = {}
    for anm, k, ev in trocas_de_peca(proj, modelo, original):
        def f(q, ev=ev):
            v = set(base)
            for ini, fim, mostra, some in ev:
                if ini <= q and (fim is None or fim < 0 or q <= fim):
                    v |= {h[x] for x in mostra if x in h}
                    v -= {h[x] for x in some if x in h}
            return v
        r.setdefault(anm, []).append((k, f))
    return r


def trocas_de_peca(proj, modelo, original=False):
    """[(caminho do .anm, hash do clipe, [(quadro inicial, final, mostra, esconde)])]: o que cada clipe liga e desliga, com o que herda de quem o chama."""
    r, dos_pais = [], eventos_dos_pais(proj, modelo, original)
    for k, c, anm in clipes(proj, modelo, original):
        evs = [e for _, e in [*(fm.valor(c, 'mEventDataMap', []) or []), *dos_pais.get(k, [])] if e.classe == fm.H('SubmeshVisibilityEventData')]
        r.append((anm, k, sorted(((fm.valor(e, 'mStartFrame', 0) or 0, fm.valor(e, 'mEndFrame', -1), fm.valor(e, 'mShowSubmeshList', []) or [],
                                   fm.valor(e, 'mHideSubmeshList', []) or []) for e in evs), key=lambda x: x[0])))
    return r


def trocas_de_clipe(proj, modelo, original=False):
    """{(arquivo que acaba, arquivo que entra): segundos de mistura} das trocas que o grafo escreve, com o clipe de passagem no meio, e da volta ao parado, que o motor faz sozinho.
    De cada par fica a mais seca."""
    rel, r = proj.rel(modelo, 'bin_anim'), {}
    quem = {k: anm for k, _, anm in clipes(proj, modelo, original)}
    for e in fm.ler_bin(proj.orig(rel) if original else proj.novo(rel)).entradas:
        mapa, tab = dict(fm.valor(e, 'mClipDataMap', []) or []), dict(fm.valor(e, 'mBlendDataTable', []) or [])
        chave = {id(c): k for k, c in mapa.items()}

        def ponta(h, fim):
            L = [quem[chave[id(c)]] for c in folhas(mapa, h)]
            if L and mapa[h].classe == fm.H('SequencerClipData'):
                L = L[-1:] if fim else L[:1]
            return set(L)
        for k, x in tab.items():
            a, b, meio = k >> 32, k & 0xffffffff, fm.valor(x, 'mClipName')
            for de, para in [(a, meio), (meio, b)] if meio else [(a, b)]:
                t = tab.get(de << 32 | para)                               # fora da tabela o motor mistura em 0,2 s (base/MOTOR.md)
                t = .2 if t is None or fm.valor(t, 'mClipName') else float(fm.valor(t, 'mTime') or 0)
                for p in ((i, j) for i in ponta(de, True) for j in ponta(para, False)):
                    r[p] = min(t, r.get(p, t))
        parado = next((h for n in PARADO if (h := fm.H(n)) in mapa), None)
        fica = {parado, *map(fm.H, SEM_VOLTA)}
        for p in ((i, j) for k in mapa if parado and k not in fica and k << 32 | parado not in tab for i in ponta(k, True) for j in ponta(parado, False)):
            if p[0] != p[1]:
                r.setdefault(p, .2)
    return r


def trocar_submesh(b, troca):
    """Nos eventos de visibilidade: quem mandava mostrar A passa a mostrar B, e ninguém mais esconde B.

    troca: {'Body_MAT': 'Suit_MAT'}; None no destino = a peça nunca mais é mostrada. Serve para uma forma nunca aparecer (ex.: sem a versão humana). -> eventos mudados
    """
    T, novos, n = {fm.H(a): z and fm.H(z) for a, z in troca.items()}, {fm.H(z) for z in troca.values() if z}, 0
    for e in b.entradas:
        for _, c in fm.valor(e, 'mClipDataMap', []) or []:
            for _, ev in fm.valor(c, 'mEventDataMap', []) or []:
                if ev.classe != fm.H('SubmeshVisibilityEventData'):
                    continue
                m, s = fm.valor(ev, 'mShowSubmeshList') or [], fm.valor(ev, 'mHideSubmeshList') or []
                if any(x in T for x in m):
                    m[:] = list(dict.fromkeys(T.get(x, x) for x in m if T.get(x, x)))
                    s[:] = [x for x in s if x not in novos]
                    n += 1
    return n


def nunca_esconder(b, *nomes):
    """Tira as submeshes das listas de esconder (ex.: a arma que cobria a mão deixou de existir naquele clipe). -> eventos mudados"""
    fora, n = {fm.H(x) for x in nomes}, 0
    for e in b.entradas:
        for _, c in fm.valor(e, 'mClipDataMap', []) or []:
            for _, ev in fm.valor(c, 'mEventDataMap', []) or []:
                s = fm.valor(ev, 'mHideSubmeshList') if ev.classe == fm.H('SubmeshVisibilityEventData') else None
                if s and any(x in fora for x in s):
                    s[:] = [x for x in s if x not in fora]
                    n += 1
    return n


def mostrar(proj, b, fim_do_anm, inicio, fim, mostra, esconde, modelo='principal', so_sem=False):
    """Cria num clipe o evento que mostra e esconde submeshes entre dois quadros (ex.: a armadura abre no idle).

    b: BIN de animação. fim_do_anm: final do caminho do .anm. inicio/fim: quadros (None = desde o começo / até o final).
    so_sem: só nos clipes que ainda não têm evento de visibilidade (o mesmo .anm pode servir a vários clipes).
    """
    C, H = fm.nu.Campo, fm.H
    alvo = {k for k, _, p in clipes(proj, modelo, True) if p and p.endswith(fim_do_anm)}
    n = 0
    for e in b.entradas:
        for k, c in fm.valor(e, 'mClipDataMap', []) or []:
            if k not in alvo:
                continue
            if so_sem and any(x.classe == H('SubmeshVisibilityEventData') and fm.valor(x, 'mHideSubmeshList') for _, x in fm.valor(c, 'mEventDataMap', []) or []):
                continue
            d = [C(H(x), 10, float(v)) for x, v in (('mStartFrame', inicio), ('mEndFrame', fim)) if v is not None]
            d += [C(H(x), 128, [H(z) for z in v], item=17) for x, v in (('mShowSubmeshList', mostra), ('mHideSubmeshList', esconde))]
            ev = C(0, 130, d, H('SubmeshVisibilityEventData'))
            m = fm.campo(c, 'mEventDataMap')
            if m is None:
                m = C(H('mEventDataMap'), 134, [], chave=17, item=130)
                c.dado.append(m)
            m.dado.append((H(f'forja_mostra_{n}'), ev))
            n += 1
    return n


def adiar_mostra(proj, b, fim_do_anm, de, para, modelo='principal'):
    """Muda o quadro (início ou fim do evento) em que a Riot troca as submeshes de um clipe (ex.: o corpo de baixo surgia no meio do gesto brusco). -> quadros mudados"""
    H, n = fm.H, 0
    alvo = {k for k, _, p in clipes(proj, modelo, True) if p and p.endswith(fim_do_anm)}
    for e in b.entradas:
        for k, c in fm.valor(e, 'mClipDataMap', []) or []:
            for _, x in (fm.valor(c, 'mEventDataMap', []) or []) if k in alvo else ():
                for q in (fm.campo(x, 'mStartFrame'), fm.campo(x, 'mEndFrame')) if x.classe == H('SubmeshVisibilityEventData') else ():
                    if q is not None and round(q.dado) == de:
                        q.dado, n = float(para), n + 1
    return n


def soltar_efeito(b, clipe, efeito, osso, inicio=0, nome=None):
    """Evento que solta o efeito (chave do ResourceResolver) preso a um osso quando o clipe chega ao quadro `inicio`.

    clipe: nome ou hash; pode ser o paramétrico, que dispara uma vez só, em vez de em cada filho misturado (a Riot faz os dois). Rodar de novo troca. -> eventos escritos
    """
    C, H, n = fm.nu.Campo, fm.H, 0
    k0 = H(clipe) if isinstance(clipe, str) else clipe
    nome = nome or f'forja_{efeito}'
    for e in b.entradas:
        for k, c in fm.valor(e, 'mClipDataMap', []) or []:
            if k != k0:
                continue
            m = fm.campo(c, 'mEventDataMap')
            if m is None:
                m = C(H('mEventDataMap'), 134, [], chave=17, item=130)
                c.dado.append(m)
            par = C(0, 131, [C(H('mBoneName'), 17, H(osso))], H('ParticleEventDataPair'))
            d = [C(H('mName'), 17, H(nome))] + ([C(H('mStartFrame'), 10, float(inicio))] if inicio else [])
            d += [C(H('mEffectKey'), 17, H(efeito)), C(H('mParticleEventDataPairList'), 128, [par], item=131), C(H('mIsLoop'), 1, False), C(H('mIsKillEvent'), 1, False)]
            m.dado[:] = [(q, x) for q, x in m.dado if q != H(nome)]
            m.dado.append((H(nome), C(0, 130, d, H('ParticleEventData'))))
            n += 1
    return n


def calar_efeitos(proj, b, fim_do_anm, efeitos, modelo='principal'):
    """Tira de um clipe os eventos de partícula com estas chaves de efeito (ex.: o fogo de um adereço que sumiu). -> eventos tirados"""
    H, n = fm.H, 0
    fora = {x if isinstance(x, int) else H(x) for x in efeitos}
    alvo = {k for k, _, p in clipes(proj, modelo, True) if p and p.endswith(fim_do_anm)}
    for e in b.entradas:
        for k, c in fm.valor(e, 'mClipDataMap', []) or []:
            m = fm.valor(c, 'mEventDataMap') if k in alvo else None
            if m:
                antes = len(m)
                m[:] = [(q, x) for q, x in m if not (x.classe == H('ParticleEventData') and fm.valor(x, 'mEffectKey') in fora)]
                n += antes - len(m)
    return n


# ---------------------------------------------------------------- suavidade em jogo: física nas curvas e emendas

def seguir_caminho(b, cadeias, mascara='forja_parado', **padrao):
    """Física em TEMPO REAL do próprio jogo: a cadeia de ossos se atrasa e segue o rastro quando o campeão vira.

    O ANM é gravado olhando sempre para a frente; quem gira o modelo é o motor, na hora. b: BIN da SKIN (não o de animação).
    Grava em `skinMeshProperties/rigPoseModifierData`, o único lugar que o jogo lê (10.026 de 10.026 usos da Riot).
    cadeias: [(osso inicial, osso final, {ajustes})]. Comece no 2º osso da cadeia: o 1º segura a raiz no corpo.
    Ajustes: maximo (graus por osso), amortece, arrasto, frequencia, so_nas_curvas, distancia, mistura, angulo.
    mascara: `mDefaultMaskName`, os pesos usados quando nenhum evento manda. Com a máscara zerada a física fica DESLIGADA
    e só liga nos clipes que `trilha` marcar: assim ela nunca apaga a animação gravada. -> modificadores na ficha
    """
    C, H = fm.nu.Campo, fm.H
    nomes = dict(maximo=('mMaxBoneAngle', 10), amortece=('mDampingValue', 10), arrasto=('mVelMultiplier', 10), frequencia=('mFrequency', 10),
                 so_nas_curvas=('OnlyActivateInTurns', 1), distancia=('ActivationDistance', 10), mistura=('BlendDistance', 10), angulo=('ActivationAngle', 10))
    malha = next(f for e in b.entradas if e.classe == H('SkinCharacterDataProperties') for f in e.dado if f.hash == H('skinMeshProperties'))
    lista = fm.campo(malha, 'rigPoseModifierData')
    if lista is None:
        lista = C(H('rigPoseModifierData'), 128, [], item=130)
        malha.dado.append(lista)
    for ini, fim, aj in cadeias:
        v = {**padrao, **aj}
        d = [C(H('mStartingJointName'), 17, H(ini)), C(H('mEndingJointName'), 17, H(fim))]
        if mascara:
            d.append(C(H('mDefaultMaskName'), 17, H(mascara)))
        d += [C(H(n), t, bool(v[k]) if t == 1 else float(v[k])) for k, (n, t) in nomes.items() if k in v]
        lista.dado[:] = [x for x in lista.dado if fm.valor(x, 'mStartingJointName') != H(ini)]      # rodar de novo troca, não duplica
        lista.dado.append(C(0, 130, d, H('ConformToPathRigPoseModifierData')))
    return len(lista.dado)


def completar_mascaras(b, E, como=None):
    """Máscaras de animação são posicionais (um peso por osso, na ordem do SKL): osso novo ficava sem peso.

    Cada osso além do fim da máscara ganha o peso do pai (e assim por diante): tentáculo nas costas vai com o tronco,
    máscara de arma continua só da arma. `como` {osso novo: osso de referência} troca de quem herdar (ex.: língua presa
    na mandíbula, que não entra em "corpo de cima", herdando da cabeça). b: BIN de animação; E: `Esqueleto` NOVO. -> pesos somados
    """
    ref = {E.id(a): E.id(z) for a, z in (como or {}).items()}
    n = 0
    for e in b.entradas:
        for _, m in fm.valor(e, 'mMaskDataMap', []) or []:
            w = fm.valor(m, 'mWeightList')
            if w is None:
                continue
            for i in range(len(w), len(E)):
                p = ref.get(i, int(E.pai[i]))
                assert p < i, 'referência tem de vir antes do osso'
                w.append(float(w[p]) if p >= 0 else 0.)
                n += 1
    return n


def trilha(proj, b, E, cadeias, finais, mascara='forja_trilha', parado='forja_parado', pesos=(.2, .6), tempo=.2, como=None, modelo='principal'):
    """Liga `seguir_caminho` só em alguns clipes, como a Riot faz (Sett, Seraphine, asas do Aatrox na corrida).

    Cria no BIN de ANIMAÇÃO a máscara zerada (`parado`, a padrão), a máscara com peso crescendo da raiz (`pesos[0]`) à
    ponta (`pesos[1]`) de cada cadeia (`mascara`) e, nos clipes cujo .anm se chama como um de `finais` (nome sem
    extensão, casado pelo fim: 'run', 'idle1'), o ConformToPathEventData que a liga. Completa as outras máscaras para o
    esqueleto novo. Pode rodar duas vezes. cadeias: [(osso inicial, osso final)]. -> clipes marcados
    """
    C, H = fm.nu.Campo, fm.H
    e, mapa = next((e, m) for e in b.entradas if (m := fm.campo(e, 'mMaskDataMap')) is not None)
    completar_mascaras(b, E, como)
    zero, sobe = [0.] * len(E), [0.] * len(E)
    for ini, fim in cadeias:
        i, ossos = E.id(fim), []
        while i != E.id(ini):
            ossos.append(i)
            i = int(E.pai[i])
            assert i >= 0, f'{fim} não desce de {ini}'
        ossos = [E.id(ini), *ossos[::-1]]
        for i, p in zip(ossos, [pesos[0] + (pesos[1] - pesos[0]) * k / max(1, len(ossos) - 1) for k in range(len(ossos))]):
            sobe[i] = float(p)
    for nome, w in ((parado, zero), (mascara, sobe)):
        mapa.dado[:] = [(k, v) for k, v in mapa.dado if k != H(nome)]
        mapa.dado.append((H(nome), C(0, 131, [C(H('mWeightList'), 128, w, item=10)], H('MaskData'))))
    onde, n = caminhos(proj), 0
    for _, c in fm.valor(e, 'mClipDataMap', []) or []:
        res = fm.campo(c, 'mAnimationResourceData')
        p = fm.valor(res, 'mAnimationFilePath') if res is not None else None
        p = onde.get(p, '') if isinstance(p, int) else p
        curto = p.rsplit('/', 1)[-1].lower().removesuffix('.anm') if p else ''
        if not any(curto == f or curto.endswith('_' + f) for f in finais):
            continue
        ev = fm.campo(c, 'mEventDataMap')
        if ev is None:
            ev = C(H('mEventDataMap'), 134, [], chave=17, item=130)
            c.dado.append(ev)
        ev.dado[:] = [(k, v) for k, v in ev.dado if k != H('forja_trilha')]
        d = [C(H('mMaskDataName'), 17, H(mascara)), C(H('mBlendInTime'), 10, float(tempo)), C(H('mBlendOutTime'), 10, float(tempo))]
        ev.dado.append((H('forja_trilha'), C(0, 130, d, H('ConformToPathEventData'))))
        n += 1
    return n


def emendas(proj, b, salto, tempo=.12, ciclos=(), tempo_ciclo=.2, modelo='principal'):
    """Troca seca (mistura < `tempo`) entre clipes cujas poses NÃO se encostam vira mistura suave.

    salto(anm_a, anm_b) -> graus entre o fim de um e o começo do outro. `ciclos`: nomes de clipes de locomoção,
    que entre si misturam por pelo menos `tempo_ciclo`. b: BIN de animação. -> [(de, para, graus, antes, depois)]
    """
    nome = {k: p for k, _, p in clipes(proj, modelo) if p}
    curto = lambda p: p.rsplit('/', 1)[-1][:-4]
    r = []
    for e in b.entradas:
        for k, x in fm.valor(e, 'mBlendDataTable', []) or []:
            c = fm.campo(x, 'mTime')
            a, z = nome.get(k >> 32), nome.get(k & 0xffffffff)
            if c is None or not a or not z or a == z:
                continue
            loco = any(curto(a).endswith('_' + q) for q in ciclos) and any(curto(z).endswith('_' + q) for q in ciclos)
            alvo = tempo_ciclo if loco else tempo
            if c.dado < alvo - 1e-4 and (g := salto(a, z)) > 6:
                r.append((curto(a), curto(z), g, c.dado, alvo))
                c.dado = float(alvo)
    return r


def criar_clipe(b, nome, modelo, anm=None):
    """Clipe novo no grafo, copiado de `modelo` (nome de um que já existe), com as mesmas misturas e eventos.

    Serve quando a ficha vai para outra skin (`tambem_em`): o servidor pede pelo nome clipes que só a skin de destino tem.
    b: BIN de animação. nome/modelo: texto ou hash. anm: caminho interno de outro .anm (só se `modelo` toca um arquivo). -> hash do clipe
    """
    h = lambda x: fm.H(x) if isinstance(x, str) else x
    k, m = h(nome), h(modelo)
    for e in b.entradas:
        mapa = fm.valor(e, 'mClipDataMap')
        if not mapa or m not in dict(mapa):
            continue
        if k in dict(mapa):
            raise ValueError(f'clipe {nome} já existe')
        c = dict(mapa)[m].copiar()
        if anm:
            f = [x for x in fm.percorrer(c) if isinstance(x, fm.nu.Campo) and x.hash == fm.H('mAnimationFilePath')]
            if len(f) != 1:
                raise ValueError(f'{modelo} não toca um arquivo só')
            f[0].dado = anm if isinstance(f[0].dado, str) else fm.hash_caminho(anm.lower())
        mapa.append((k, c))
        mis = fm.valor(e, 'mBlendDataTable') or []
        ja = {q for q, _ in mis}
        for q, x in list(mis):
            a, z = q >> 32, q & 0xffffffff
            for n in {(k if a == m else a, z), (a, k if z == m else z), (k if a == m else a, k if z == m else z)}:
                q2 = n[0] << 32 | n[1]
                if q2 not in ja:
                    ja.add(q2)
                    mis.append((q2, x.copiar()))
        return k
    raise ValueError(f'clipe {modelo} não existe')


def grafo_de(w, ch, skin=0):
    """(clipes {hash: Campo}, entrada do grafo) ou None"""
    try:
        b = fm.Bin(w.ler(f'data/characters/{ch}/animations/skin{skin}.bin'))
    except KeyError:
        return None
    for e in b.entradas:
        m = fm.valor(e, 'mClipDataMap')
        if m:
            return dict(m), e
    return None


def arquivo_do(c):
    a = fm.campo(c, 'mAnimationResourceData')
    return fm.valor(a, 'mAnimationFilePath') if a is not None else None


def comum(clipes, h, sorteio=True, fundo=0):
    """O clipe atômico que toca no estado comum: condição falsa ou menor valor. Sorteio e sequência não têm estado comum: vale a primeira folha, ou None sem `sorteio`."""
    c, v = clipes.get(h), fm.valor
    if c is None or fundo > 8 or arquivo_do(c):
        return c
    pares = sorted(v(c, 'mConditionFloatPairDataList') or v(c, 'mParametricPairDataList') or [], key=lambda x: abs(v(x, 'mValue') or 0))
    for x in [v(c, 'mFalseConditionClipName'), *(v(x, 'mClipName') for x in pares)]:
        if x and (r := comum(clipes, x, sorteio, fundo + 1)) is not None:
            return r
    L = folhas(clipes, h)
    return L[0] if L and (sorteio or len({arquivo_do(x) for x in L}) == 1) else None


@functools.lru_cache(8)
def _mapa(f, _hora):
    return {k: c for e in fm.ler_bin(f).entradas for k, c in fm.valor(e, 'mClipDataMap', []) or []}


def liso(nome):
    """'attack_01' e 'Attack1' -> 'attack1'."""
    return re.sub(r'(?<!\d)0+(?=\d)', '', nome).replace('_', '').lower()


def do_nome(proj, nome, modelo='principal', original=False):
    """[.anm] que o clipe `nome` do grafo toca. O nome do arquivo não diz isso: o Attack1 do Jax toca `attack_1.anm`, e o Spell2, `crit.anm`.
    O clipe que escolhe entre arquivos responde com o do estado comum, se ele leva o nome pedido; senão com todos, porque o estado comum às vezes é outro (o Run da Kayle é o da base)."""
    if 'bin_anim' not in proj.modelos()[modelo]:
        return []
    f = proj.rel(modelo, 'bin_anim')
    f = proj.orig(f) if original else proj.novo(f)
    if not f.is_file():
        return []
    C = _mapa(f, f.stat().st_mtime_ns)
    onde = {fm.hash_caminho(r): r for r in tocados(proj, modelo, original)}
    rel = lambda c: p.lower() if isinstance(p := arquivo_do(c), str) else onde.get(p, f'{p:016x}.anm')
    L, c = list(dict.fromkeys(rel(x) for x in folhas(C, fm.H(nome)))), comum(C, fm.H(nome), False)
    return [rel(c)] if c is not None and liso(nome) in liso(rel(c).rsplit('/', 1)[-1]) else L


def folhas(clipes, h, fundo=0):
    """Clipes atômicos que um clipe pode tocar (seletor, sequência, paramétrico, condição, paralelo). -> [Campo]"""
    c = clipes.get(h)
    if c is None or fundo > 5:
        return []
    if arquivo_do(c) is not None:
        return [c]
    r = []
    for f in fm.percorrer(c):
        if f is not c and f.hash in (fm.H('mClipName'), fm.H('mTrueConditionClipName'), fm.H('mFalseConditionClipName')) and isinstance(f.dado, int):
            r += folhas(clipes, f.dado, fundo + 1)
    for q in ('mClipNameList',):
        for x in fm.valor(c, q, []) or []:
            r += folhas(clipes, x if isinstance(x, int) else x.dado, fundo + 1)
    return r
