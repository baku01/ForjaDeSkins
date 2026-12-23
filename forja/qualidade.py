"""Qualidade do movimento, não quantidade (`./f qualidade`): o corpo atua ou só os tentáculos? É liso, tem batida, as partes se soltam?

A Riot não publica número nenhum de animação, só princípios (Clarity in League; Animating Xayah; VFX Style Guide): o primário manda e o
secundário apoia, ruído no mínimo, partes soltas começam e param em tempos separados. Cada medida põe um desses princípios em número, e a
régua são os clipes da própria Riot: o mesmo clipe do campeão dá o alvo, e 13 campeões com cauda, asa, trança ou tentáculo dão a folga.
  corpo      atuação: quanto cabeça, mãos, cotovelos, joelhos e pés andam em relação ao QUADRIL (girar o boneco inteiro não conta), % da altura/s
  mando      quanto do movimento é do corpo e quanto é próprio das partes soltas (sem a carona do corpo e sem a ponta cravada no chão): 1 = só corpo
  segue      a parte solta responde ao corpo? correlação entre a energia dos dois no melhor atraso de 0 a 8 quadros
  liso       LDLJ: jerk sem dimensão, em log, em janelas de meio segundo (Balasubramanian 2015; Melendez-Calderon 2021): não depende de tamanho nem duração
  quebra     graus que a trajetória das pontas vira de um quadro para o outro (arco limpo é baixo)
  contraste  Gini da energia: 0 = tudo igual o tempo todo; alto = estala e descansa
  estalo     pico da energia ÷ média: a Riot segura a preparação quase parada, estala em 2 ou 3 quadros e descansa; espalhado, o golpe não bate
  juntos     correlação entre tronco, cabeça, mãos e pés: perto de 1 tudo mexe e para junto, que é o "duro"
  batida     o corpo acelera e freia na mesma hora que o da Riot? (só golpes: é a hora do dano)
  pé         quanto o pé de apoio escorrega, % da altura por quadro
Nenhuma prevê sozinha o olho humano (arXiv 2505.23301); por isso a nota junta todas e diz qual puxou para baixo. `--provar` estraga clipes da
Riot de propósito e confere que a nota cai.
"""
import json
import re
from pathlib import Path
import numpy as np
from . import formatos as fm
from .esqueleto import Esqueleto, orto
from .movimento import _barras

REGUA = Path(__file__).with_name('regua_qualidade.json')          # só percentis: nenhum dado da Riot
CAMPEOES = 'evelynn illaoi belveth aatrox nilah kaisa akali irelia yone viego kayn rakan ahri'.split()
CAMPOS = ('corpo', 'mando', 'segue', 'liso', 'quebra', 'contraste', 'estalo', 'juntos', 'batida', 'pé')
PESO = dict(corpo=2, mando=2, segue=1, liso=2, quebra=1.5, contraste=1, estalo=1.5, juntos=1, batida=1, pé=1)
RUIM = dict(corpo='menos', mando='menos', segue='menos', liso='menos', quebra='mais', contraste='ambos', estalo='ambos', juntos='mais', batida='menos', pé='mais')
PARTES = dict(quadril=('RootUpper', 'Pelvis', 'C_Pelvis', 'Hip', 'Pevis', 'C_Hip', 'Waist'), peito=('Spine3', 'Chest', 'Spine2', 'C_Chest', 'Spine_c', 'Spine_b', 'Spine', 'Torso_A'), cabeca=('Head', 'C_Head'), maoE=('L_Hand',), maoD=('R_Hand',),
              cotE=('L_Elbow', 'L_Forearm', 'L_Forarm'), cotD=('R_Elbow', 'R_Forearm', 'R_Forarm'), joeE=('L_KneeLower', 'L_Knee', 'L_Calf'), joeD=('R_KneeLower', 'R_Knee', 'R_Calf'), peE=('L_Foot',), peD=('R_Foot',))

_BASES = ('Attack', 'Attack1', 'Attack2', 'Attack3', 'Attack4', 'Attack5', 'Crit', 'Crit1', *(f'Spell{i}{x}' for i in range(1, 5) for x in ('', 'A', 'B', 'C', '_Cast', '_Hit', '_Dash', '_Channel', '_1', '_2')),
          *(x + y for x in ('Run', 'Idle', 'Run_Fast', 'Run_Homeguard', 'Run_Haste', 'Channel') for y in ('', '1', '2', '3', '4', '_Base', '_Normal')),
          'Joke', 'Joke_Loop', 'Dance', 'Dance_Loop', 'Laugh', 'Laugh_Loop', 'Taunt', 'Taunt_Loop', 'Recall', 'Death', 'Respawn', 'Winddown')
NOMES = {fm.H(b + s): b + s for b in _BASES for s in ('', '_Into', '_In', '_To_Idle', '_ToIdle', '_To_Run', '_ToRun', '_Windup', '_Winddown', '_Leadin')}    # o BIN só guarda o hash do nome


def tipo(nome):
    n = nome.lower()
    if re.search(r'_to_?|_in(to)?$|_enter|winddown|leadin|windup|_trans', n):
        return 'passagem'
    return 'golpe' if re.search(r'attack|spell|crit', n) else 'ciclo' if re.search(r'idle|run|haste|channel', n) else 'gesto'


def partes(E):
    baixo = [x.lower() for x in E.nomes]
    r = {k: next((baixo.index(x.lower()) for x in v if x.lower() in baixo), None) for k, v in PARTES.items()}
    if r['quadril'] is None:                                     # bacia sem nome (Vi, Diana, Volibear): é de onde sai a coxa
        r['quadril'] = next((int(E.pai[baixo.index(x)]) for x in ('l_hip', 'spine1', 'spine') if x in baixo and E.pai[baixo.index(x)] >= 0), None)
    return r


def soltas(E, fora=()):
    """Correntes de 3 ou mais ossos ligados de mesmo nome (Tail1 > Tail2 > Tail3): cauda, asa, trança, tentáculo. -> [[ossos da base à ponta]]"""
    raiz = lambda i: re.sub(r'\d+', '#', E.nomes[i])
    serve = lambda i: E.nomes[i] not in fora and re.search(r'\d', E.nomes[i]) and not re.search(r'(?i)spine|neck|buff|weapon|thumb|index|middle|ring|pinky|finger|toe|grnd|ground|roll|mini', E.nomes[i])
    pai = [int(x) for x in E.pai]
    r = []
    for i in range(len(E)):
        if serve(i) and not any(pai[j] == i and raiz(j) == raiz(i) for j in range(len(E))):
            c = [i]
            while pai[c[0]] >= 0 and serve(pai[c[0]]) and raiz(pai[c[0]]) == raiz(i):
                c.insert(0, pai[c[0]])
            if len(c) >= 3:
                r.append(c)
    return r


def _corr(a, b):
    a, b = a - a.mean(), b - b.mean()
    return float((a * b).sum() / max(np.sqrt((a * a).sum() * (b * b).sum()), 1e-9))


def _liso(P, fps):
    """P (n,k,3) -> LDLJ médio das pontas em janelas de meio segundo, pesado pela rapidez."""
    v = np.diff(P, axis=0) * fps
    j = np.diff(v, 2, axis=0) * fps ** 2
    L = max(6, min(len(v), int(round(fps / 2))))
    s, soma, peso = np.linalg.norm(v, axis=-1), 0., 0.
    for i in range(0, max(1, len(v) - L + 1), max(1, L // 3)):
        pico = s[i:i + L].max(0)
        T = min(L, len(v) - i) / fps
        J = (j[i:i + L - 2] ** 2).sum(-1).sum(0) / fps * T ** 3 / np.maximum(pico, 1e-6) ** 2
        w = pico * (pico > 5)                                   # quase parado não tem forma para medir
        soma, peso = soma - (np.log(np.maximum(J, 1e-3)) * w).sum(), peso + w.sum()
    return soma / peso if peso else np.nan


def medir(E, W, fps, cadeias, contra=None):
    """W (n,J,4,4) em metros. -> ({medida: valor}, energia do corpo por quadro). contra: energia do mesmo clipe da Riot."""
    p = {k: i for k, i in partes(E).items() if i is not None}
    q = p.get('quadril')
    if q is None or len(p) < 7 or len(W) < 8:
        return None
    z = E.bind[list(p.values()), 2, 3]
    X = W[..., :3, 3] / max(np.ptp(z), .3) * 100                # % da altura do pé à cabeça
    B = orto(W[:, q, :3, :3])
    pontas = [i for k, i in p.items() if k != 'quadril']
    r = {}
    dentro = np.einsum('nji,nkj->nki', B, X[:, pontas] - X[:, [q]])
    atua = np.linalg.norm(np.diff(dentro, axis=0), axis=-1)
    r['corpo'] = atua.mean() * fps
    mundo = np.linalg.norm(np.diff(X[:, [q] + pontas], axis=0), axis=-1)
    energia = mundo.mean(1)
    if cadeias:
        s = []
        for c in cadeias:
            base = int(E.pai[c[0]])
            b = orto(W[:, base, :3, :3])
            ponta = X[:, c[len(c) // 2:]]
            visto = np.linalg.norm(np.diff(np.einsum('nji,nkj->nki', b, ponta - X[:, [base]]), axis=0), axis=-1)
            s.append(np.minimum(visto, np.linalg.norm(np.diff(ponta, axis=0), axis=-1)).mean(1))         # de carona no corpo ou cravada no chão, não está agindo
        s = np.mean(s, 0)
        r['mando'] = atua.mean() / max(atua.mean() + s.mean(), 1e-6)
        c = [_corr(energia[:len(energia) - l], s[l:]) for l in range(0, min(9, len(s) - 5))]
        r['segue'], r['atraso'] = max(c), int(np.argmax(c))
    ext = [p[k] for k in ('cabeca', 'maoE', 'maoD', 'peE', 'peD') if k in p]
    r['liso'] = _liso(X[:, ext], fps)
    v = np.diff(X[:, ext], axis=0)
    s = np.linalg.norm(v, axis=-1)
    w = np.minimum(s[1:], s[:-1])
    ang = np.degrees(np.arccos(np.clip((v[1:] * v[:-1]).sum(-1) / np.maximum(s[1:] * s[:-1], 1e-9), -1, 1)))
    r['quebra'] = float((ang * w).sum() / max(w.sum(), 1e-9))
    o = np.sort(energia)
    n = len(o)
    r['contraste'] = float((2 * np.arange(1, n + 1) - n - 1) @ o / max(n * o.sum(), 1e-9))
    r['estalo'] = float(energia.max() / max(energia.mean(), 1e-6))
    g = [atua[:, [pontas.index(p[k]) for k in ks if k in p]].mean(1) for ks in (('peito',), ('cabeca',), ('maoE',), ('maoD',), ('peE',), ('peD',)) if any(k in p for k in ks)]
    r['juntos'] = float(np.mean([_corr(a, b) for i, a in enumerate(g) for b in g[:i]]))
    pes = [p[k] for k in ('peE', 'peD') if k in p]
    if pes:
        f = X[:, pes]
        apoio = (f[1:, :, 2] < f[..., 2].min(0) + 3) & (f[:-1, :, 2] < f[..., 2].min(0) + 3)
        d = np.diff(f[..., :2], axis=0)
        e = []
        for k in range(len(pes)):                               # pé de apoio só tem dois estados certos: parado, ou levado pelo chão que corre (velocidade constante)
            x = d[apoio[:, k], k]
            r_ = np.linalg.norm(x, axis=-1)
            leva = np.median(x[r_ > .5 * r_.max()], 0) if len(x) and r_.max() > 0 else 0.
            e.append(np.minimum(r_, np.linalg.norm(x - leva, axis=-1)))
        e = np.concatenate(e)
        r['pé'] = float(e.mean()) if len(e) else np.nan
    if contra is not None:
        t = np.linspace(0, 1, 40)
        a, b = (np.interp(t, np.linspace(0, 1, len(x)), x) for x in (energia, contra))
        r['batida'] = max(_corr(a[max(0, k):40 + min(0, k)], b[max(0, -k):40 - max(0, k)]) for k in range(-2, 3))
    return {k: float(x) for k, x in r.items()}, energia


def _campeao(nome, contra=None):
    """Todos os clipes de um campeão da Riot, lidos do jogo instalado e jogados fora. -> [(tipo, medidas, clipe)] ou o motivo de não dar
    contra: {hash do clipe: (energia, ...)} para medir também a batida."""
    import tempfile
    from .projeto import pasta_do_jogo
    with tempfile.TemporaryDirectory(prefix='qualidade_') as d:
        try:
            w = fm.Wad(next(p for p in (pasta_do_jogo() / 'DATA/FINAL/Champions').glob('*.wad.client') if p.name.lower() == nome + '.wad.client'))

            def pega(rel, arq):
                (Path(d) / arq).write_bytes(w.ler(rel if isinstance(rel, int) else rel.lower()))
                return Path(d) / arq
            b = fm.ler_bin(pega(f'data/characters/{nome}/skins/skin0.bin', 'a.bin'))
            p = next(f for e in b.entradas for f in fm.percorrer(e) if f.hash == fm.H('skinMeshProperties'))
            E = Esqueleto(pega(fm.valor(p, 'skeleton'), 'a.skl'))
            g = fm.ler_bin(pega(f'data/characters/{nome}/animations/skin0.bin', 'g.bin'))
            arqs = {fm.valor(fm.campo(c, 'mAnimationResourceData'), 'mAnimationFilePath'): NOMES[k] for e in g.entradas for k, c in fm.valor(e, 'mClipDataMap', []) or []
                    if k in NOMES and fm.campo(c, 'mAnimationResourceData') is not None}
        except (KeyError, StopIteration, ValueError, AttributeError, TypeError, IndexError) as e:
            return f'! {nome}: {type(e).__name__} {str(e)[:80]}'
        cad, r = soltas(E), []
        for a, clipe in arqs.items():
            try:
                T, R, S, fps, _ = fm.ler_anm(pega(a, 'a.anm'), E.sk)
                x = medir(E, E.fk(T, R, S), fps, cad, (contra or {}).get(fm.H(clipe))) if 8 <= len(T) <= 400 else None
            except (KeyError, ValueError, IndexError, AttributeError):
                continue
            if x:
                r.append((tipo(clipe), x[0], clipe))
        return nome, len(cad), r


def regua(nomes=CAMPEOES):
    from .projeto import paralelo
    junto, vale = {}, 0
    for x in paralelo([(_campeao, n) for n in nomes], 3):
        if isinstance(x, str):
            print(x)
            continue
        vale += 1
        print(f'{x[0]}: {x[1]} partes soltas, {len(x[2])} clipes')
        for t, m, _ in x[2]:
            for k, v in m.items():
                if np.isfinite(v):
                    junto.setdefault(t, {}).setdefault(k, []).append(v)
    REGUA.write_text(json.dumps({'campeoes': vale, **{t: {k: [round(float(y), 4) for y in np.percentile(v, (10, 50, 90))] for k, v in m.items()} for t, m in junto.items()}}, indent=1))
    for t, m in junto.items():
        print(f'\n{t}: ' + '  '.join(f'{k} {"/".join(f"{y:.2f}" for y in np.percentile(v, (10, 50, 90)))}' for k, v in m.items()))


def nota(r, alvo, t, faixa):
    """-> (0 a 100, {medida: 0 a 1}). Dentro do que a Riot faz no mesmo clipe = 1; cai com a distância, na folga entre campeões."""
    pts = {}
    for k in CAMPOS:
        x = r.get(k, np.nan)
        if not np.isfinite(x) or (k == 'batida' and t != 'golpe') or (k == 'estalo' and t == 'ciclo') or (k == 'segue' and r.get('mando', 1) > .8):
            continue
        a, m, b = faixa[t].get(k, (.55, .8, .95))               # batida: medida contra o próprio clipe, não entre campeões
        o = alvo.get(k, np.nan)
        o = o if np.isfinite(o) and k not in ('mando', 'segue', 'batida') else m
        folga = max((b - a) / 2, 1e-6)
        if k == 'corpo':
            d, folga = o * .85 - x, max(o * .3, 3.)
        elif k == 'estalo':
            d, folga = abs(np.log(max(x, 1e-3) / max(o, 1e-3))) - np.log(1.8), np.log(1.9)      # razão, para os dois lados (seco demais também é ruim); folga calibrada com o Zed padrão contra o desta skin
        else:
            d = {'menos': o - x, 'mais': x - o, 'ambos': abs(x - o)}[RUIM[k]] - folga * .35
        pts[k] = float(np.exp(-(max(d, 0) / folga) ** 2))
    w = np.array([PESO[k] for k in pts])
    return float(np.exp((w * np.log(np.maximum(list(pts.values()), .05))).sum() / w.sum()) * 100), pts


def _estragos(E, T, R, S, sorte):
    """Os defeitos que o olho acusa, postos de propósito num clipe bom."""
    n = len(T)
    unir = lambda q: q / np.linalg.norm(q, axis=-1, keepdims=True)

    def chaves(ks):
        ks = np.unique(np.clip(ks, 0, n - 1))
        Q, V = R.copy(), T.copy()
        for a, b in zip(ks[:-1], ks[1:]):
            for i in range(a, b + 1):
                u = (i - a) / (b - a)
                s = np.sign((R[a] * R[b]).sum(-1, keepdims=True))
                Q[i], V[i] = unir(R[a] * (1 - u) + R[b] * np.where(s == 0, 1, s) * u), T[a] * (1 - u) + T[b] * u
        return V, Q
    passo = (np.arange(n) // 4) * 4
    m = R.mean(0)
    sinal = np.sign((R * R[:1]).sum(-1, keepdims=True))
    m = unir((R * np.where(sinal == 0, 1, sinal)).mean(0))
    meio = unir(m * .75 + R * np.where((R * m).sum(-1, keepdims=True) < 0, -1, 1) * .25)
    return {'tremor': (T, unir(R + sorte.normal(0, .02, R.shape))), 'aos pulos': (T[passo], R[passo]), 'poucas chaves': chaves(np.linspace(0, n - 1, max(3, n // 12)).astype(int)),
            'corpo parado': (T, meio)}


def provar(proj, a, faixa):
    """A nota separa bom de ruim? Riot contra si mesma, Riot estragada, e a nossa com tentáculos exagerados."""
    O, sorte, tab, nossos = Esqueleto(proj.orig(proj.rel(a.modelo, 'skl'))), np.random.default_rng(7), {}, {}
    for c, rel in proj.anims(a.modelo).items():
        T, R, S, fps, _ = fm.ler_anm(proj.orig(rel), O.sk)
        x = medir(O, O.fk(T, R, S), fps, [])
        if x is None or len(T) > 200:
            continue
        nossos[fm.H(re.sub(r'^.*?_skin\d+_', '', c))] = (x, tipo(c))
        for k, (t, q) in {'intacto': (T, R), **_estragos(O, T, R, S, sorte)}.items():
            y = medir(O, O.fk(t, q, S), fps, [], x[1])
            tab.setdefault(k, []).append(nota(y[0], x[0], tipo(c), faixa)[0])
    outra = _campeao(proj.campeao, {k: v[0][1] for k, v in nossos.items()})          # o Zed padrão contra o desta skin: outra animação, também boa
    for t, m, c in () if isinstance(outra, str) else outra[2]:
        if fm.H(c) in nossos:
            x, t = nossos[fm.H(c)]
            tab.setdefault('outra da Riot', []).append(nota({k: v for k, v in m.items() if k not in ('mando', 'segue')}, x[0], t, faixa)[0])
    print(f'{"clipes da Riot":18s}{"10 %":>7s}{"metade":>8s}{"90 %":>7s}{"pior que o intacto":>21s}')
    for k, v in tab.items():
        print(f'{k:18s}' + '{:7.0f}{:8.0f}{:7.0f}'.format(*np.percentile(v, (10, 50, 90))) + f'{np.mean(np.array(v) < 90):21.0%}')


def qualidade(proj, a):
    if a.regua:
        return regua()
    faixa = json.loads(REGUA.read_text())
    if a.provar:
        return provar(proj, a, faixa)
    O, N = (Esqueleto(f(proj.rel(a.modelo, 'skl'))) for f in (proj.orig, proj.novo))
    cad = soltas(N, fora=set(O.nomes)) or soltas(N)
    quais, linhas, curvas = {proj.nome_anim(c, a.modelo) for c in a.clipes}, [], {}
    for c, rel in proj.anims(a.modelo).items():
        if quais and c not in quais:
            continue
        x = [(E, *fm.ler_anm(f(rel), E.sk)[:4]) for E, f in ((O, proj.orig), (N, proj.novo))]
        o = medir(O, O.fk(*x[0][1:4]), x[0][4], [])
        if o is None:
            continue
        n = medir(N, N.fk(*x[1][1:4]), x[1][4], cad, o[1])
        if max(o[0]['corpo'], n[0]['corpo']) < .5:               # pose de adereço, sem movimento: não há o que julgar
            continue
        g, pts = nota(n[0], o[0], tipo(c), faixa)
        linhas.append((g, c, o[0], n[0], pts))
        curvas[c] = (o[1], n[1])
    print(f'{"clipe":28s}{"nota":>5s}' + ''.join(f'{k:>13s}' for k in CAMPOS) + '   (Riot > nosso; * abaixo do que a Riot faz)')
    casas = dict(corpo=0, mando=2, segue=2, liso=1, quebra=0, contraste=2, estalo=1, juntos=2, batida=2, pé=2)
    for g, c, o, n, pts in sorted(linhas, key=lambda x: x[0]):
        cel = lambda k: (f'{o[k]:.{casas[k]}f} > ' if k in o else '') + f'{n[k]:.{casas[k]}f}' + ('*' if pts.get(k, 1) < .6 else '') if k in n else '-'
        print(f'{c[-28:]:28s}{g:5.0f}' + ''.join(f'{cel(k):>13s}' for k in CAMPOS))
        if quais:                                                # curva do corpo, quadro a quadro: onde acelera e onde descansa
            topo = max(x.max() for x in curvas[c])
            for quem, x in zip(('Riot', 'nosso'), curvas[c]):
                print(f'   {quem:6s}{_barras(x, topo)}  ' + ' '.join(f'{y:.0f}' for y in x[:40]))
    v = np.array([x[0] for x in linhas])
    print(f'nota: média {v.mean():.0f}, pior {v.min():.0f}; {int((v < 60).sum())} de {len(v)} abaixo de 60')
    for k in CAMPOS:
        q = [x[4][k] < .6 for x in linhas if k in x[4]]
        if q:
            print(f'  {k:10s} fora em {sum(q):2d} de {len(q)}')
    if a.exigir and (v < 60).any():
        raise SystemExit(1)
