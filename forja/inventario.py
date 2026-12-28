"""Inventário de construção: do que são feitos os efeitos e a skin, emissor por emissor, e como a Riot costuma montar.

`./f inventario NOME`           escreve trabalho/inventario.md (skin + todos os efeitos) e resume no terminal
`./f inventario NOME --contra`  mede as mesmas grandezas nas skins da Riot instaladas: é a régua para construir
"""
import re
import shutil
import tempfile
from collections import Counter
from pathlib import Path
import numpy as np
from . import formatos as fm
from .efeitos import MATERIAL, ligados, sistemas
from .formatos import campo, percorrer, valor

# campo ausente = valor de fábrica; a Riot o usa com faíscas de fundo preto sem alfa, então se comporta como luz
MISTURA = {None: 'padrão', 0: 'padrão', 1: 'alfa', 2: 'mult', 3: 'alfa+', 4: 'soma', 5: 'subtrai'}
TEXTURAS = ('texture', 'particleColorTexture', 'erosionMapName', 'textureMult', 'paletteTexture', 'normalMapTexture', 'mSimpleMeshName', 'mMeshName', 'meshName')


def _val(e, nome):
    """Constante de um ValueX; sem constante usa o maior valor da curva."""
    f = campo(e, nome)
    if f is None:
        return None
    if not isinstance(f.dado, list) or not f.dado or not hasattr(f.dado[0], 'dado'):
        return f.dado
    v = valor(f, 'constantValue')
    if v is None and (d := campo(f, 'dynamics')) is not None and (q := valor(d, 'values')):
        return max(q, key=lambda x: float(np.max(np.abs(x))))
    return v


def _curva(e, nome):
    f = campo(e, nome)
    d = campo(f, 'dynamics') if f is not None and isinstance(f.dado, list) else None
    if d is None or not isinstance(d.dado, list) or not valor(d, 'times'):
        return None
    return np.array(valor(d, 'times'), float), np.array(valor(d, 'values'), float).reshape(len(valor(d, 'times')), -1)


def emissor(e):
    """Ficha de um emissor: o que ele desenha, por quanto tempo e em que curva."""
    def num(n, p=0.):
        v = _val(e, n)
        v = v[0] if isinstance(v, (list, tuple)) and v and not hasattr(v[0], 'dado') else v
        return float(v) if isinstance(v, (int, float)) else p
    vida, solto = num('particleLifetime', 1.), bool(valor(e, 'isSingleParticle'))
    tex = {}
    for f in percorrer(e):
        if isinstance(f.dado, str) and re.search(r'\.(tex|dds|scb|sco|skn)$', f.dado, re.I):
            chave = next((n for n in TEXTURAS if fm.H(n) == f.hash), 'malha' if f.dado[-3:].lower() in ('scb', 'sco', 'skn') else 'outra')
            tex.setdefault(chave, f.dado.lower())
    cor, esc = _curva(e, 'Color'), _curva(e, 'scale0')
    r = dict(nome=valor(e, 'emitterName') or '?', texturas=tex, mistura=MISTURA.get(valor(e, 'blendMode'), str(valor(e, 'blendMode'))),
             espera=num('timeBeforeFirstEmission'), dura=0. if solto else min(num('lifetime', 0.), 60.), vida=vida, taxa=num('rate'), unica=solto,
             ordem=valor(e, 'pass') or 0, tamanho=max(map(abs, _val(e, 'birthScale0') or [0])), malha='malha' in tex or any(k.lower().endswith('meshname') for k in tex),
             erosao=campo(e, 'alphaErosionDefinition') is not None, rola=campo(e, 'birthUvScrollRate') is not None or campo(e, 'particleUVScrollRate') is not None,
             chao=bool(valor(e, 'isGroundLayer')), quadros=valor(e, 'numFrames') or 1, distorce=campo(e, 'distortionDefinition') is not None,
             importancia=valor(e, 'importance'), continuo=not solto and num('lifetime', -1) < 0, desligado=bool(valor(e, 'disabled')))
    r['laco'] = vida < 0 or vida > 30 or r['continuo']
    r['fim'] = r['espera'] + r['dura'] + min(max(vida, 0), 30)
    if cor is not None and cor[1].shape[1] == 4:                       # luz que aparece = cor × alfa
        L = cor[1][:, :3].max(1) * cor[1][:, 3]
        r['pico'] = float(cor[0][L.argmax()])
    if esc is not None and len(esc[0]) > 1:
        m = np.abs(esc[1]).max(1)
        r['cresce'] = float(np.interp(.9 * m.max(), np.maximum.accumulate(m) + np.arange(len(m)) * 1e-9, esc[0])) if m.argmax() else 0.
    return r


def fichas(b):
    """{nome do sistema: [fichas dos emissores]}"""
    return {valor(s, 'particleName') or f'{s.hash:08x}': [emissor(e) for k in ('complexEmitterDefinitionData', 'simpleEmitterDefinitionData') for e in valor(s, k) or []]
            for s in sistemas(b)}


def lugar(nome):
    """A que ação o efeito pertence, pelo nome que a Riot dá."""
    n = re.sub(r'^[a-z]+_(base_)?(skin\d+_)?', '', nome.lower()) + '_'
    for k, p in (('R', r'^r\d?_|ult'), ('Q', r'^q\d?_'), ('W', r'^w\d?_'), ('E', r'^e\d?_'), ('ataque', r'^(ba|aa|attack|basic)'), ('passiva', r'^p\d?_|passive'),
                 ('emote', 'recall|joke|taunt|dance|laugh|homeguard|respawn|spawn|death|winddown')):
        if re.search(p, n):
            return k
    return 'outro'


def medidas(F):
    """Resumo de construção de vários sistemas, por ação. -> {(ação, medida): [valores]}"""
    r = {}
    for nome, em in F.items():
        em = [e for e in em if not e['desligado']]
        if not em:
            continue
        a = lugar(nome)
        finitos = [e for e in em if not e['laco']]
        junta = {'camadas': len(em), '% soma': 100 * np.mean([e['mistura'] == 'soma' for e in em]), '% com erosão': 100 * np.mean([e['erosao'] for e in em]),
                 '% em malha': 100 * np.mean([e['malha'] for e in em]), 'texturas': len({t for e in em for t in e['texturas'].values()})}
        if finitos:
            junta['duração s'] = max(e['fim'] for e in finitos)
        for k, v in junta.items():
            r.setdefault((a, k), []).append(float(v))
        for e in em:
            for k in ('pico', 'cresce'):
                if k in e and not e['laco']:
                    r.setdefault(('todas', f'{k} (fração da vida)'), []).append(e[k])
    return r


def skin(b, skn=None, skl=None, anim=None):
    """Ficha da skin: malha, ossos, materiais, texturas, clipes e o que é ligado à animação."""
    r, eventos = {}, Counter()
    if skn is not None:
        r.update({'vértices': len(skn['v']), 'triângulos': len(skn['idx']) // 3, 'submalhas': len(skn['subs'])})
    if skl is not None:
        r['ossos'] = len(skl.ossos)
    mats = [e for e in b.entradas if e.classe == MATERIAL]
    r['materiais próprios'] = len(mats)
    r['texturas em materiais'] = len({f.dado.lower() for m in mats for f in percorrer(m) if isinstance(f.dado, str) and f.dado.lower().endswith(('.tex', '.dds'))})
    r['sistemas de efeito'] = len(sistemas(b))
    if anim is not None:
        clipes = set()
        for e in anim.entradas:
            for _, c in valor(e, 'mClipDataMap', []) or []:
                if (m := campo(c, 'mAnimationResourceData')) is not None:
                    clipes.add(valor(m, 'mAnimationFilePath'))
                for _, ev in valor(c, 'mEventDataMap', []) or []:
                    eventos[ev.classe] += 1
        r['clipes'] = len(clipes)
        for k in ('ParticleEventData', 'SoundEventData', 'SubmeshVisibilityEventData', 'JointSnapEventData', 'ConformToPathEventData'):
            r[k.replace('EventData', '') + ' (eventos)'] = eventos[fm.H(k)]
    return r


def _riot(alvo):
    """Uma skin da Riot lida do WAD instalado: -> (ficha, medidas) ou o motivo de não dar. O temporário some."""
    from .projeto import pasta_do_jogo
    nome, n = alvo.split('/')
    d = Path(tempfile.mkdtemp(prefix='inventario_'))
    try:
        w = fm.Wad(next(p for p in (pasta_do_jogo() / 'DATA/FINAL/Champions').glob('*.wad.client') if p.name.lower() == nome + '.wad.client'))

        def pega(rel):
            (d / 'x').write_bytes(w.ler(rel.lower()))
            return d / 'x'
        b = fm.ler_bin(pega(f'data/characters/{nome}/skins/skin{n}.bin'))
        F, anim, varias = fichas(b), None, 0
        for l in b.links:
            if '/animations/' in l.lower() or re.search(r'skin0*%s[_.]' % n, l.lower()) or 'base' in l.lower():
                try:
                    x = fm.ler_bin(pega(l))
                except (KeyError, StopIteration, ValueError):
                    continue
                F.update(fichas(x))
                varias += len(sistemas(x))
                if '/animations/' in l.lower():
                    anim = x
        p = next(f for e in b.entradas for f in percorrer(e) if f.hash == fm.H('skinMeshProperties'))
        s = skin(b, fm.ler_skn(pega(valor(p, 'simpleSkin'))), fm.ler_skl(pega(valor(p, 'skeleton'))), anim)
        s['sistemas de efeito'] = len(F)
        return s, medidas(F)
    except Exception as e:                                             # noqa: BLE001 - um campeão fora do padrão não para a pesquisa
        return f'! {alvo}: {type(e).__name__} {e}'
    finally:
        shutil.rmtree(d, ignore_errors=True)


ORDEM = ('ataque', 'passiva', 'Q', 'W', 'E', 'R', 'emote', 'outro', 'todas')


def _padrao(nome):
    """Construção da skin padrão de um campeão, para a régua"""
    x = _riot(nome + '/0')
    return x if isinstance(x, str) else {**{k: v for k, v in x[0].items()}, **{' · '.join(k): v for k, v in x[1].items()}}


def _tabela(junto, nossa):
    print(f'\n{"":34s}{"10 %":>9s}{"metade":>9s}{"90 %":>9s}{"nossa":>9s}')
    for k, v in junto.items():
        n = nossa.get(k)
        n = '' if n is None else f'{np.median(n):9.1f}'
        print(f'{(" · ".join(k) if isinstance(k, tuple) else k):34s}' + ''.join(f'{x:9.1f}' for x in np.percentile(v, (10, 50, 90))) + n)


def contra(nomes, minhas):
    """Sem nomes: a régua guardada, com a skin padrão dos 173 campeões. Com nomes (kaisa/14): só essas, lidas do jogo."""
    from . import regua
    from .projeto import paralelo
    if not nomes:
        J = regua.junta(regua.ler('construcao'))
        ficha = {k: v for k, v in J.items() if ' · ' not in k}
        print(f'\n{len(regua.ler("construcao"))} campeões da Riot, skin padrão')
        _tabela(ficha, minhas[0])
        L = {tuple(k.split(' · ')): v for k, v in J.items() if ' · ' in k}
        return _tabela(dict(sorted(L.items(), key=lambda x: (ORDEM.index(x[0][0]), x[0][1]))), minhas[1])
    S, M, n = {}, {}, 0
    for x in paralelo([(_riot, a) for a in nomes], 4):
        if isinstance(x, str):
            print(x)
            continue
        n += 1
        for onde, y in ((S, x[0]), (M, x[1])):
            for k, v in y.items():
                onde.setdefault(k, []).extend(v if isinstance(v, list) else [v])
    print(f'\n{n} skins da Riot')
    _tabela(S, minhas[0])
    _tabela(dict(sorted(M.items(), key=lambda x: (ORDEM.index(x[0][0]), x[0][1]))), minhas[1])


def bins(proj, original=False, modelo='principal'):
    """(caminho, Bin) da skin e dos ligados a ela que `extrair` trouxe: é nos ligados que a Riot guarda quase todos os efeitos."""
    le = proj.orig if original else proj.novo
    rel = proj.rel(modelo, 'bin')
    b = fm.ler_bin(le(rel))
    return [(rel, b)] + [(l, fm.ler_bin(p)) for l in ligados(b) if (p := le(l)).is_file()]


def curto(t):
    return re.sub(r'^.*/|\.(tex|dds|scb|sco)$', '', t)


def estado(proj, rel):
    """forma nova · só cor · rampa (dado de tempo, não é desenho) · intocada · da Riot (fora do pacote)"""
    if re.search(r'/(color|default|alpha_|sivir.*distort|distort-heat)|flicker|gradientv?\.tex$', rel) and 'trail_gradient' not in rel:
        return 'rampa'
    o, n = proj.orig(rel), proj.no_pacote(rel)
    if not n.exists():
        return 'da Riot' if not o.exists() else 'intocada'
    if not o.exists():
        return 'forma nova'
    if o.read_bytes() == n.read_bytes():
        return 'intocada'
    if not rel.endswith('.tex'):
        return 'forma nova'
    a, b = (fm.ler_tex(x).astype(float) for x in (o, n))
    if a.shape[:2] != b.shape[:2]:
        return 'forma nova'

    def forma(x):
        y = x[..., :3].max(-1) * (x[..., 3] / 255 if x.shape[-1] == 4 else 1)
        return (y - y.mean()) / (y.std() + 1e-6)
    return 'só cor' if (forma(a) * forma(b)).mean() > .985 else 'forma nova'


def inventario(proj, a):
    B, O = bins(proj, modelo=a.modelo), dict(bins(proj, True, a.modelo))
    F = {k: v for _, b in B for k, v in fichas(b).items()}
    ficha = skin(B[0][1], fm.ler_skn(proj.novo(proj.rel(a.modelo, 'skn'))), fm.ler_skl(proj.novo(proj.rel(a.modelo, 'skl'))), fm.ler_bin(proj.novo(proj.rel(a.modelo, 'bin_anim'))))
    antes = skin(O[B[0][0]], fm.ler_skn(proj.orig(proj.rel(a.modelo, 'skn'))), fm.ler_skl(proj.orig(proj.rel(a.modelo, 'skl'))), fm.ler_bin(proj.orig(proj.rel(a.modelo, 'bin_anim'))))
    ficha['sistemas de efeito'] = antes['sistemas de efeito'] = len(F)
    if a.regua:
        from . import regua
        regua.refazer('construcao', _padrao)
    if a.contra is not None or a.regua:
        return contra(a.contra, ({k: [v] for k, v in ficha.items()}, medidas(F)))
    usos = {}
    for s, em in F.items():
        for e in em:
            for t in e['texturas'].values():
                usos.setdefault(t, []).append(s)
    est = {t: estado(proj, t) for t in usos}
    L = ['# Inventário de construção', '', '## Skin', '', '| | original | nova |', '|---|---|---|'] + [f'| {k} | {antes.get(k, "")} | {v} |' for k, v in ficha.items()]
    L += ['', '## Efeitos', '', 'tempo = espera + emissão + vida, em segundos; pico e cresce = fração da vida.']
    for s, em in sorted(F.items(), key=lambda x: (lugar(x[0]), x[0])):
        L += ['', f'### {s} ({lugar(s)}, {len(em)} camadas)', '', '| ordem | camada | mistura | tempo | taxa | tamanho | pico | cresce | recursos | feito de |', '|---|---|---|---|---|---|---|---|---|---|']
        for e in sorted(em, key=lambda e: e['ordem']):
            rec = ' '.join(k for k in ('malha', 'erosao', 'rola', 'chao', 'distorce', 'laco', 'desligado') if e[k]) + (f' {e["quadros"]}q' if e['quadros'] > 1 else '')
            L.append(f'| {e["ordem"]} | {e["nome"]} | {e["mistura"]} | {e["espera"]:.2f}+{e["dura"]:.2f}+{e["vida"]:.2f} | {"única" if e["unica"] else round(e["taxa"], 1)} | {e["tamanho"]:.0f} | '
                     f'{e.get("pico", ""):.4} | {e.get("cresce", ""):.4} | {rec} | '.replace('| 0.0 |', '| 0 |') + ', '.join(f'{curto(t)} *({est[t]})*' for t in e['texturas'].values()) + ' |')
    L += ['', '## Texturas e malhas de efeito', '', '| arquivo | estado | usos |', '|---|---|---|'] + [f'| {t} | {est[t]} | {len(u)} |' for t, u in sorted(usos.items())]
    velhas = {(k, i): e['mistura'] for _, b in O.items() for k, v in fichas(b).items() for i, e in enumerate(v)}
    pretos = sorted({f'{k}/{e["nome"]}' for k, v in F.items() for i, e in enumerate(v) if e['mistura'] == 'alfa' and velhas.get((k, i)) != 'alfa'
                     and (t := e['texturas'].get('texture')) and proj.novo(t).exists() and fm.ler_tex(proj.novo(t)).shape[-1] == 3})
    s = proj.trabalho / 'inventario.md'
    s.write_text('\n'.join(L) + '\n', encoding='utf8')
    for k, v in ficha.items():
        print(f'{k:28s}{antes.get(k, ""):>8}{v:>8}')
    print(f'{len(F)} efeitos, {sum(map(len, F.values()))} camadas, {len(usos)} arquivos:', dict(Counter(est.values())))
    parados = [t for t, x in est.items() if x in ('intocada', 'da Riot', 'só cor')]
    for x in ('intocada', 'da Riot', 'só cor'):
        t = [curto(q) + '.' + q[-3:] for q in parados if est[q] == x]
        if t:
            print(f'  {x}: ' + ', '.join(sorted(t)))
    print(s)
    if pretos:
        raise SystemExit('alfa com textura sem alfa (vira quadrado preto): ' + ', '.join(pretos))
    if a.exigir and any(est[t] not in ('forma nova', 'rampa') for t in usos if t.endswith('.tex')):
        raise SystemExit('há textura de efeito sem forma nova')
