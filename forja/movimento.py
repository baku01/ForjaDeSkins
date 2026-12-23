"""Quanto cada clipe se mexe e quantas poses diferentes ele tem, contra o da Riot (`./f movimento`).

Mede só os ossos que os dois esqueletos têm no corpo, sem o giro do modelo (cada quadro é alinhado pela frente do quadril):
  caminho    graus que as juntas percorrem por segundo, em média
  variedade  distância entre as duas poses mais diferentes do clipe (cm por junta): baixa = a mesma silhueta o tempo todo
  poses      quantas silhuetas distintas (a mais de LIMIAR da Riot umas das outras)
  braços     quanto varia a altura de cada mão em relação ao ombro
  altura     quanto o quadril sobe e desce
  parado     maior trecho seguido quase sem mudar de pose, em fração do clipe
"""
import numpy as np
from . import formatos as fm
from .esqueleto import Esqueleto, orto

CORPO = ('RootUpper', 'Spine1', 'Spine2', 'Spine3', 'Neck', 'Head', 'L_Clavicle', 'R_Clavicle', 'L_Shoulder', 'R_Shoulder', 'L_Elbow', 'R_Elbow', 'L_Hand', 'R_Hand',
         'L_Hip', 'R_Hip', 'L_KneeLower', 'R_KneeLower', 'L_Foot', 'R_Foot')
CAMPOS = ('caminho', 'variedade', 'poses', 'braços', 'altura', 'parado')


def medir(E, T, R, S, fps, limiar=None, corpo=CORPO):
    """-> ({campo: valor}, limiar de silhueta usado)"""
    o = [E.id(x) for x in corpo if x in E.nomes]
    W = E.fk(T, R, np.ones_like(S))
    P, q = W[:, o][..., :3, 3], W[:, o[0], :3, 3]
    if 'L_Hip' in E.nomes:                       # de frente para onde o quadril olha
        d = W[:, E.id('L_Hip'), :3, 3] - W[:, E.id('R_Hip'), :3, 3]
        a = -np.arctan2(d[:, 1], d[:, 0])
        G = np.stack([np.stack([np.cos(a), -np.sin(a)], -1), np.stack([np.sin(a), np.cos(a)], -1)], 1)
        P = np.concatenate([np.einsum('nij,nkj->nki', G, P[..., :2] - q[:, None, :2]), P[..., 2:]], -1)
    X = P - P[:, :1] * [1, 1, 1]
    L = orto(W[:, o][..., :3, :3])
    rel = np.einsum('nji,nkjl->nkil', L[:, 0], L)
    v = np.degrees(np.arccos(np.clip((np.einsum('nkij,nkij->nk', rel[1:], rel[:-1]) - 1) / 2, -1, 1)))
    D = np.linalg.norm(X[:, None] - X[None], axis=-1).mean(-1) * 100
    lim = limiar or max(4., .35 * D.max())
    vistas = [0]
    for i in range(1, len(X)):
        if D[i, vistas].min() > lim:
            vistas.append(i)
    longe, i = 1, 0                              # maior trecho dentro de um quarto do limiar
    for i in range(len(X)):
        j = i
        while j + 1 < len(X) and D[i, j + 1] < lim * .25:
            j += 1
        longe = max(longe, j - i + 1)
    maos = [np.ptp(W[:, E.id(f'{l}_Hand'), 2, 3] - W[:, E.id(f'{l}_Shoulder'), 2, 3]) * 100 for l in 'LR'] if 'L_Hand' in E.nomes else [0]
    return dict(caminho=v.mean() * fps, variedade=D.max(), poses=len(vistas), braços=np.mean(maos), altura=np.ptp(q[:, 2]) * 100, parado=longe / len(X)), lim


def movimento(proj, a):
    if a.quadros:
        return quadros(proj, a)
    pega = lambda f: Esqueleto(f(proj.rel(a.modelo, 'skl')))
    O, N, linhas = pega(proj.orig), pega(proj.novo), []
    for nome, rel in proj.anims(a.modelo).items():
        if a.clipes and nome not in {proj.nome_anim(c, a.modelo) for c in a.clipes}:
            continue
        r0, lim = medir(O, *fm.ler_anm(proj.orig(rel), O.sk)[:4])
        r1, _ = medir(N, *fm.ler_anm(proj.novo(rel), N.sk)[:4], limiar=lim)
        k = {c: (r1[c] + p) / (r0[c] + p) for c, p in zip(CAMPOS, (15., 3., 0., 6., 4., .05))}      # a folga evita razão enorme onde a Riot quase não mexe
        linhas.append((min(k['caminho'], k['variedade'], k['poses'] ** .5, k['braços'], 1 / max(k['parado'], .2)), nome, r0, r1, k))
    print(f'{"clipe":34s}' + ''.join(f'{c:>17s}' for c in CAMPOS) + '   (Riot > nosso)')
    ruins = 0
    for pior, nome, r0, r1, k in sorted(linhas, key=lambda x: x[0]):
        marca = [c for c in CAMPOS if (k[c] < .7 if c != 'parado' else k[c] > 1.6 and r1[c] > .3) and c != 'altura']
        ruins += bool(marca)
        num = lambda c: f'{r0[c]:.2f} > {r1[c]:.2f}' if c == 'parado' else f'{r0[c]:.0f} > {r1[c]:.0f}'
        print(f'{nome[-34:]:34s}' + ''.join(f'{num(c):>17s}' for c in CAMPOS) + ('   POUCO: ' + ', '.join(marca) if marca else ''))
    print(f'{ruins} de {len(linhas)} clipes se mexem ou variam menos de 70% do da Riot em alguma medida')
    if a.exigir and ruins:
        raise SystemExit(1)


# ---------------------------------------------------------------- quadro a quadro
def por_quadro(m, clipe, quantos=1400, so=None):
    """Movimento de cada quadro, medido na PELE visível (o que o olho vê, com tentáculo, lâmina e tudo). -> dict de vetores por quadro
    anda: cm médios que a pele andou desde o quadro anterior; muda: cm/quadro que a velocidade mudou (o tranco). so: máscara de vértices."""
    from .esqueleto import deformar
    M = m.matrizes(clipe)
    n = len(M)
    vis = m.mostra(clipe, range(n))
    usados = np.unique(m.F[vis.any(0)[m.M]])
    if so is not None:
        usados = usados[so[usados]]
    if not len(usados) or n < 4:
        return None
    usados = usados[np.linspace(0, len(usados) - 1, min(quantos, len(usados))).astype(int)]
    dono = np.zeros(len(m.pos), int)
    for k in range(len(m.nomes)):
        dono[m.F[m.M == k]] = k
    P = deformar(m.pos[usados], m.ossos[usados], m.w[usados], M) * 100
    v = np.diff(P, axis=0)
    ve = vis[1:, dono[usados]] & vis[:-1, dono[usados]]               # peça que aparece ou some não conta como movimento
    peso = np.maximum(ve.sum(1), 1)
    anda = (np.linalg.norm(v, axis=-1) * ve).sum(1) / peso
    a = np.linalg.norm(np.diff(v, axis=0), axis=-1) * (ve[1:] & ve[:-1])
    return dict(anda=anda, muda=a.sum(1) / peso[1:])


def resumo(r):
    """media e pico (cm/quadro) e aspereza = mudança de velocidade / velocidade: 0 é deslizar liso; perto de 1 cada quadro contraria o anterior."""
    v, a = r['anda'], r['muda']
    return dict(media=v.mean(), pico=v.max(), aspereza=a.mean() / max(v.mean(), .3), tranco=a.max())


def _barras(v, topo):
    return ''.join(' ▁▂▃▄▅▆▇█'[int(np.clip(np.ceil(x / topo * 8), 0, 8))] for x in v)


def quadros(proj, a):
    """`./f movimento NOME --quadros`: cm por quadro, nosso contra a Riot, com o desenho da curva. Lista os clipes mais agitados primeiro."""
    from .imagens import Modelo
    O, N, linhas = Modelo(proj, a.modelo, True), Modelo(proj, a.modelo), []
    corpo = np.isin(N.dom, [i for i, x in enumerate(N.E.nomes) if x in O.E.nomes])
    quais = [proj.nome_anim(c, a.modelo) for c in a.clipes] or list(proj.anims(a.modelo))
    for c in quais:
        r = [por_quadro(O, c), por_quadro(N, c), por_quadro(N, c, so=corpo), por_quadro(N, c, so=~corpo)]
        if r[0] is None or r[1] is None:
            continue
        s = [resumo(x) if x else None for x in r]
        linhas.append(((s[1]['media'] + 1) / (s[0]['media'] + 1), c, r, s))
    print(f'{"clipe":30s}{"cm/quadro":>14s}{"só corpo":>10s}{"só extras":>10s}{"pico":>12s}{"tranco":>12s}{"aspereza":>14s}   (Riot > nosso)')
    fora = 0
    for k, c, r, s in sorted(linhas, key=lambda x: -x[0]):
        o, n, co, ex = s
        marca = [nome for nome, x, folga, lim in (('agitado', 'media', 1, 1.35), ('pico', 'pico', 3, 1.35), ('tranco', 'tranco', 2, 1.35)) if (n[x] + folga) / (o[x] + folga) > lim]
        marca += ['áspero'] if n['aspereza'] > max(.45, o['aspereza'] * 1.2) else []
        fora += bool(marca)
        num = lambda x, d=0: f'{o[x]:.{d}f} > {n[x]:.{d}f}'
        print(f"{c[-30:]:30s}{num('media', 1):>14s}{co['media'] if co else 0:>10.1f}{ex['media'] if ex else 0:>10.1f}{num('pico'):>12s}{num('tranco'):>12s}{num('aspereza', 2):>14s}" + ('   ' + ', '.join(marca) if marca else ''))
        if a.clipes:
            topo = max(x['anda'].max() for x in r if x)
            for nome, x in zip(('Riot', 'nosso', 'corpo', 'extras'), r):
                if x:
                    print(f"   {nome:7s}{_barras(x['anda'], topo)}  " + ' '.join(f'{y:.0f}' for y in x['anda'][:40]))
    print(f'{fora} de {len(linhas)} clipes fogem da quantidade de movimento por quadro da Riot')
