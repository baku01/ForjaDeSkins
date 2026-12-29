"""Ritmo: a animação se lê como as da Riot? Mede antecipação, batida, pose segurada e sobreposição de cada clipe.

O que a própria Riot escreveu (Dev: On Animating Xayah; Animating Order and Chaos): 30 quadros por segundo; o golpe pode ser
interrompido por volta do quadro 10, então antecipação e batida cabem nele; antecipação grande SEGURADA por uns 5 quadros,
depois "estala" para o golpe e segue; três poses claras; as partes soltas começam e param em tempos separados.
A faixa vem dos arquivos do jogo: 633 golpes da skin padrão dos 173 campeões, do 10º ao 90º (`--contra` mostra; `--regua` mede de novo).
"""
import re
import sys
import numpy as np



def _faixa():
    """{medida: (mínimo, máximo)} dos 173 campeões. Segurar a pose e mudar muito de silhueta não têm teto."""
    from . import regua
    f = regua.faixa('ritmo')
    return {k: (int(np.floor(f[k][0])), 999 if k in ('segura', 'mudanca') else int(np.ceil(f[k][2]))) for k in MEDIDAS}


MEDIDAS = ('batida', 'prepara', 'golpe', 'segura', 'mudanca', 'atraso')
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
    ang = np.degrees(np.arccos(np.clip((D - 1) / 2, -1, 1))).max() if len(D) else np.nan      # esqueleto sem esses nomes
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


def _pontas(E, C):
    """As mãos; quem não tem mão bate com o que tiver"""
    return [C[k] for k in ('mao_l', 'mao_r') if k in C] or [i for k, i in C.items() if k not in ('quadril', 'peito')]


def _campeao(nome):
    """Golpes, corrida e parado da skin padrão de um campeão. -> {medida: [valores]} ou o motivo de não dar."""
    from .regua import clipes, corpo
    try:
        E, L = clipes(nome, ('ataque', 'corre', 'parado'))
    except (KeyError, StopIteration, ValueError, AttributeError, TypeError, IndexError) as e:
        return f'{type(e).__name__} {str(e)[:80]}'
    C, r = corpo(E), {}
    if 'quadril' not in C or not _pontas(E, C):
        return 'sem osso de quadril conhecido'
    for cat, _, T, R, S, fps in L:
        W = E.fk(T, R, S)
        if len(W) < 12:
            continue
        if cat == 'ataque':
            x = _golpe(W, E, _pontas(E, C), C['quadril'])
            if x['batida'] < 3 and x['prepara'] == 0:                  # começa no pico: é a continuação de outro golpe
                continue
            for k in MEDIDAS:
                if np.isfinite(x[k]):
                    r.setdefault(k, []).append(round(float(x[k]) * (1 if k == 'mudanca' else 30 / fps), 3))
        else:
            tipo, z = 'corrida' if cat == 'corre' else 'parado', W[:, C['quadril'], 2, 3]
            r.setdefault(f'{tipo}: sobe e desce (% da altura)', []).append(round(float(np.ptp(z) / np.ptp(E.bind[:, 2, 3]) * 100), 3))
            if 'cabeca' in C:
                f = np.einsum('nij,j->ni', W[:, C['cabeca'], :3, :3] @ np.linalg.inv(E.bind[C['cabeca'], :3, :3]), np.array([0, -1., 0]))
                f /= np.maximum(np.linalg.norm(f, axis=1, keepdims=True), 1e-9)
                r.setdefault(f'{tipo}: olhar (° p/ cima)', []).append(round(float(np.degrees(np.arcsin(np.clip(f[:, 2], -1, 1))).mean()), 3))
    return r


def contra(refazer=False):
    """A régua: o que TODOS os campeões da Riot fazem de fato, medido nos arquivos do jogo."""
    from . import regua
    if refazer:
        regua.refazer('ritmo', _campeao)
    J = regua.junta(regua.ler('ritmo'))
    print(f'{len(regua.ler("ritmo"))} campeões da Riot\n{"medida":38s}{"10 %":>8s}{"metade":>8s}{"90 %":>8s}{"clipes":>8s}')
    for k, v in J.items():
        print(f'{k:38s}' + ''.join(f'{x:8.1f}' for x in np.percentile(v, (10, 50, 90))) + f'{len(v):8d}')


def ritmo(proj, a):
    if a.contra or a.regua:
        return contra(a.regua)
    from .imagens import Modelo
    N, O = Modelo(proj, a.modelo), Modelo(proj, a.modelo, True)
    clipes = a.clipes or [c for c in proj.anims(a.modelo) if '_to' not in c and any(x in c for x in ('attack', 'spell1', 'spell2'))]
    FAIXA = _faixa()
    print('faixa dos 173 campeões da Riot (10º ao 90º): ' + ', '.join(f'{k} {i}-{j if j < 999 else "…"}' for k, (i, j) in FAIXA.items()))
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
        nome = re.sub('^.*?_skin[0-9]+_', '', c)[-26:]
        print(f'{nome:26s}' + ''.join(f'{x[k]:7.0f}{"*" if k in fora else " "}/{y[k]:5.0f}  ' for k in FAIXA) + f'   {x["ponta"]}')
    print(f'{len(clipes) - ruins} de {len(clipes)} dentro; * = fora da faixa e longe do original (o tempo do original manda: é a hora do dano)')
    for k, t in LEIA.items():
        print(f'  {k}: {t}')
    ciclos(proj, a, N, O)
    if a.exigir and ruins:
        sys.exit(1)
