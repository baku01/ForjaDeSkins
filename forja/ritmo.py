"""Ritmo: a animação se lê como as da Riot? Mede antecipação, batida, pose segurada e sobreposição de cada clipe.

O que a própria Riot escreveu (Dev: On Animating Xayah; Animating Order and Chaos): 30 quadros por segundo; o golpe pode ser
interrompido por volta do quadro 10, então antecipação e batida cabem nele; antecipação grande SEGURADA por uns 5 quadros,
depois "estala" para o golpe e segue; três poses claras; as partes soltas começam e param em tempos separados.
Confirmado nos arquivos do jogo (`--contra`, 33 golpes de 18 campeões, do 10º ao 90º): batida 7 a 13, preparo 5 a 10, corte 1 a 4.
"""
import re
import sys
import numpy as np

FAIXA = {'batida': (6, 13), 'prepara': (3, 10), 'golpe': (1, 4), 'segura': (5, 99), 'mudanca': (50, 999), 'atraso': (1, 8)}
LEIA = {'batida': 'quadro em que a mão ou a lâmina é mais rápida (a hora do dano)', 'prepara': 'quadros de antecipação antes de estalar',
        'golpe': 'quadros da antecipação até a batida', 'segura': 'quadros com a pose final parada, para o olho ler',
        'mudanca': 'graus que o corpo muda da antecipação para a batida (silhueta)', 'atraso': 'quadros do quadril até a ponta (o corpo puxa, o braço chega depois)'}


def _osso(E, *opcoes):
    baixo = [n.lower() for n in E.nomes]
    return next((baixo.index(x.lower()) for x in opcoes if x.lower() in baixo), None)


def quadril_e_cabeca(E):
    return _osso(E, 'RootUpper', 'Pelvis', 'C_Pelvis', 'Hip', 'Root'), _osso(E, 'Head', 'C_Head')


def _golpe(W, E, pontas, raiz, limite=None):
    """W (n,J,4,4) internas -> dict. Velocidades vistas do chão, em m/quadro."""
    v = lambda ids: np.linalg.norm(np.diff(W[..., :3, 3][:, ids], axis=0), axis=-1)
    n = len(W)
    todas = v(pontas)
    ate = max(6, min(n - 1, int(n * .6), limite or n))                 # um segundo pico (a queda do salto) não é a batida
    k = todas[:ate].max(0).argmax()                                    # a ponta que bate
    s = todas[:, k]
    q = int(s[:ate].argmax())
    a = q
    while a > 0 and s[a - 1] > .35 * s[q]:
        a -= 1
    d = q
    while d < len(s) - 1 and s[d + 1] > .12 * s[q]:
        d += 1
    f = d + 1
    while f < len(s) and s[f] < .12 * s[q]:
        f += 1
    R = W[..., :3, :3][:, E.ids(r'^(RootUpper|Pelvis|Hip|Spine\d?|[LR]_(Shoulder|Elbow))$')]
    R = R / np.maximum(np.linalg.norm(R, axis=-2, keepdims=True), 1e-9)
    D = np.einsum('jab,jab->j', R[a], R[min(q + 1, n - 1)])
    ang = np.degrees(np.arccos(np.clip((D - 1) / 2, -1, 1))).max()
    j = max(0, q - 9)
    quadril = v([raiz])[j:q + 2, 0]
    return dict(batida=q + 1, prepara=a, golpe=q + 1 - a, segura=f - d - 1, mudanca=ang, atraso=q - j - int(quadril.argmax()), ponta=E.nomes[pontas[k]])


CAMERA = np.array([0, -np.cos(np.radians(56)), np.sin(np.radians(56))])          # de onde o jogador vê, com o campeão de frente


def ciclo(W, E):
    """Parado e corrida: sobe e desce do quadril (cm), rosto para a câmera (graus: 0 = de frente para ela), emenda (cm)."""
    raiz, k = quadril_e_cabeca(E)
    f = np.einsum('nij,j->ni', W[:, k, :3, :3] @ np.linalg.inv(E.bind[k, :3, :3]), np.array([0, -1., 0]))
    f /= np.linalg.norm(f, axis=1, keepdims=True)
    z = W[:, raiz, 2, 3]
    return dict(sobe=float(np.ptp(z) * 100), rosto=float(np.degrees(np.arccos(np.clip(f @ CAMERA, -1, 1))).mean()),
                olhar=float(np.degrees(np.arcsin(np.clip(f[:, 2], -1, 1))).mean()), emenda=float(np.linalg.norm(W[0, :, :3, 3] - W[-1, :, :3, 3], axis=-1).max() * 100))


def ciclos(proj, a, N, O):
    print('\nparado e corrida' + ''.join(f'{x:>22s}' for x in ('sobe e desce (cm)', 'olhar (° p/ cima)', 'rosto x câmera (°)', 'emenda (cm)')) + '   (nossa / original)')
    for c in proj.anims(a.modelo):
        k = re.sub(r'^.*?_skin\d+_', '', c)
        if (a.clipes and k not in a.clipes) or not re.search(r'(^|_)(idle\d*|run|run_fast|haste|run_homeguard)$', c) or '_to' in c:
            continue
        x, y = (ciclo(m.matrizes(c) @ m.E.bind, m.E) for m in (N, O))
        nota = [t for t, v in (('corrida sem peso: exagere o sobe e desce', 'run' in c and x['sobe'] < .9 * y['sobe']), ('rosto escondido: levante o olhar', x['rosto'] > max(62, y['rosto'] + 6)),
                               ('não fecha', x['emenda'] > 1)) if v]
        print(f'{k[-16:]:16s}' + ''.join(f'{x[q]:14.0f} /{y[q]:6.0f}' for q in ('sobe', 'olhar', 'rosto', 'emenda')) + ('   ' + '; '.join(nota)))


CONTRA = 'darius garen yasuo yone riven fiora jax sett talon camille irelia tryndamere pantheon aatrox kayn sylas ekko akali'.split()


def _campeao(nome):
    """Golpes, corrida e parado de um campeão da Riot, lidos do WAD instalado. -> {medida: [valores]} ou o motivo de não dar."""
    import shutil
    import tempfile
    from pathlib import Path
    from . import formatos as fm
    from .esqueleto import Esqueleto
    from .projeto import pasta_do_jogo
    d = Path(tempfile.mkdtemp(prefix='ritmo_'))
    try:
        w = fm.Wad(next(p for p in (pasta_do_jogo() / 'DATA/FINAL/Champions').glob('*.wad.client') if p.name.lower() == nome + '.wad.client'))

        def pega(rel, arq):
            (d / arq).write_bytes(w.ler(rel if isinstance(rel, int) else rel.lower()))
            return d / arq
        b = fm.ler_bin(pega(f'data/characters/{nome}/skins/skin0.bin', 'a.bin'))
        p = next(f for e in b.entradas for f in fm.percorrer(e) if f.hash == fm.H('skinMeshProperties'))
        E = Esqueleto(pega(fm.valor(p, 'skeleton'), 'a.skl'))
        g = fm.ler_bin(pega(f'data/characters/{nome}/animations/skin0.bin', 'g.bin'))
        clipes = {k: fm.valor(fm.campo(c, 'mAnimationResourceData'), 'mAnimationFilePath') for e in g.entradas for k, c in fm.valor(e, 'mClipDataMap', []) or []
                  if fm.campo(c, 'mAnimationResourceData') is not None}
        (quadril, cabeca), pontas = quadril_e_cabeca(E), E.ids('^[LR]_Hand$')
        if quadril is None or cabeca is None or not pontas:
            return f'! {nome}: esqueleto com outros nomes'
        r = {}
        for tipo, nomes in (('golpe', ('Attack1', 'Attack2', 'Attack3')), ('corrida', ('Run', 'Run_Base', 'Run1', 'Run_Normal')), ('parado', ('Idle1', 'Idle', 'Idle_Base', 'Idle1_Base'))):
            for c in nomes:
                if fm.H(c) not in clipes:
                    continue
                T, R, S, fps, _ = fm.ler_anm(pega(clipes[fm.H(c)], 'a.anm'), E.sk)
                W = E.fk(T, R, S)
                if len(W) < 12:
                    continue
                if tipo == 'golpe':
                    x = _golpe(W, E, pontas, quadril)
                    x['batida'] *= 30 / fps
                    for k in ('batida', 'prepara', 'golpe', 'segura', 'atraso'):
                        r.setdefault(k, []).append(x[k])
                else:
                    z = W[:, quadril, 2, 3]
                    f = np.einsum('nij,j->ni', W[:, cabeca, :3, :3] @ np.linalg.inv(E.bind[cabeca, :3, :3]), np.array([0, -1., 0]))
                    f /= np.linalg.norm(f, axis=1, keepdims=True)
                    alt = E.bind[:, 2, 3].max() - E.bind[:, 2, 3].min()
                    r.setdefault(f'{tipo}: sobe e desce (% da altura)', []).append(float(np.ptp(z) / alt * 100))
                    r.setdefault(f'{tipo}: olhar (° p/ cima)', []).append(float(np.degrees(np.arcsin(np.clip(f[:, 2], -1, 1))).mean()))
                    break
        return r
    except (KeyError, StopIteration, ValueError, AttributeError, TypeError, IndexError) as e:
        return f'! {nome}: {type(e).__name__} {str(e)[:80]}'
    finally:
        shutil.rmtree(d, True)


def contra(nomes):
    """A régua: o que os campeões da Riot fazem de fato, medido nos arquivos do jogo."""
    from .projeto import paralelo
    R = paralelo([(_campeao, n) for n in nomes], 4)
    junto = {}
    for x in R:
        if isinstance(x, str):
            print(x)
            continue
        for k, v in x.items():
            junto.setdefault(k, []).extend(v)
    print(f'{sum(isinstance(x, dict) for x in R)} campeões da Riot\n{"medida":38s}{"10 %":>8s}{"metade":>8s}{"90 %":>8s}{"clipes":>8s}')
    for k, v in junto.items():
        print(f'{k:38s}' + ''.join(f'{x:8.1f}' for x in np.percentile(v, (10, 50, 90))) + f'{len(v):8d}')


def ritmo(proj, a):
    if a.contra is not None:
        return contra(a.contra or CONTRA)
    from .imagens import Modelo
    N, O = Modelo(proj, a.modelo), Modelo(proj, a.modelo, True)
    clipes = a.clipes or [c for c in proj.anims(a.modelo) if '_to' not in c and any(x in c for x in ('attack', 'spell1', 'spell2'))]
    print('faixa que a Riot descreve: ' + ', '.join(f'{k} {i}-{j if j < 99 else "…"}' for k, (i, j) in FAIXA.items()))
    print(f'{"clipe":26s}' + ''.join(f'{k:>16s}' for k in FAIXA) + '   ponta        (nossa / original)')
    ruins = 0
    for c in clipes:
        r = []
        for m in (O, N):
            W = m.matrizes(proj.nome_anim(c)) @ m.E.bind
            if len(W) < 15:                                            # pose de apoio, não é golpe
                break
            r.append(_golpe(W, m.E, m.E.ids('^[LR]_(Hand|Middle2)$'), quadril_e_cabeca(m.E)[0], r and r[0]['batida'] + 6))
        if len(r) < 2:
            clipes = [z for z in clipes if z != c]
            continue
        y, x = r
        fora = [k for k, (i, j) in FAIXA.items() if not i <= round(x[k]) <= j and abs(x[k] - y[k]) > 1]
        ruins += bool(fora)
        print(f'{re.sub('^.*?_skin[0-9]+_', '', c)[-26:]:26s}' + ''.join(f'{x[k]:7.0f}{"*" if k in fora else " "}/{y[k]:5.0f}  ' for k in FAIXA) + f'   {x["ponta"]}')
    print(f'{len(clipes) - ruins} de {len(clipes)} dentro; * = fora da faixa e longe do original (o tempo do original manda: é a hora do dano)')
    for k, t in LEIA.items():
        print(f'  {k}: {t}')
    ciclos(proj, a, N, O)
    if a.exigir and ruins:
        sys.exit(1)
