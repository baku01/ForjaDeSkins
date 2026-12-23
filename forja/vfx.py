"""Efeito construído do zero: emissores, malhas e a troca de um sistema inteiro da Riot.

Recolorir ou redesenhar por dentro das camadas da Riot deixa a skin com a cara da original: a silhueta de um efeito é a soma dos EMISSORES
(quantos, onde nascem, que malha, em que tempo), não o desenho da textura. `compor` tira os emissores antigos e põe os nossos, guardando nome,
som, duração e alcance do sistema, que são informação de jogo.

Unidades do jogo: Y para cima, frente do projétil em +Z, Zed tem uns 180 de altura.
"""
import numpy as np
from . import efeitos as ef, formatos as fm
from .esqueleto import unit
from .formatos import Campo, H, campo, valor

F32, V2, V3, V4, TEXTO, LISTA, PONTEIRO, EMBUTIDO, OPCAO, SINAL = 10, 11, 12, 13, 16, 128, 130, 131, 133, 135
_ANIM = {F32: 'VfxAnimatedFloatVariableData', V2: 'VfxAnimatedVector2fVariableData', V3: 'VfxAnimatedVector3fVariableData', V4: 'VfxAnimatedColorVariableData'}
_VAL = {F32: 'ValueFloat', V2: 'ValueVector2', V3: 'ValueVector3', V4: 'ValueColor'}
_COMP = {F32: 1, V2: 2, V3: 3, V4: 4}


def _num(v, t):
    if t == F32:
        return float(v)
    v = [float(x) for x in np.ravel(v)]
    return v * 3 if t == V3 and len(v) == 1 else v


def val(nome, t, v=None, curva=None, sorteio=None, classe=None):
    """Campo ValueX: constante, curva [(tempo 0..1, valor)] e sorteio [(mín, máx) ou None por componente], que MULTIPLICA o valor."""
    d = []
    if v is None and curva is None:
        raise ValueError(nome)
    if v is not None:
        d.append(Campo(H('constantValue'), t, _num(v, t)))
    if curva or sorteio:
        a = []
        if sorteio:
            a.append(Campo(H('probabilityTables'), LISTA, [Campo(0, PONTEIRO, [] if s is None else [
                Campo(H('keyTimes'), LISTA, [0., 1.], item=F32), Campo(H('keyValues'), LISTA, [float(x) for x in s], item=F32)], classe=H('VfxProbabilityTableData'))
                for s in sorteio], item=PONTEIRO))
        c = curva or [(0., v)]
        a += [Campo(H('times'), LISTA, [float(q) for q, _ in c], item=F32), Campo(H('values'), LISTA, [_num(x, t) for _, x in c], item=t)]
        d.append(Campo(H('dynamics'), PONTEIRO, a, classe=H(_ANIM[t])))
    return Campo(H(nome), EMBUTIDO, d, classe=H(classe or _VAL[t]))


def emissor(nome, tex, malha=None, plano='camera', quantos=1, taxa=None, dura=None, vida=1., espera=0., pos=(0, 0, 0), raio=None, tam=None, cresce=None, cor=None, tinta=None,
            soma=False, ordem=0, giro=None, girar=None, vel=None, freio=None, peso=None, sorte=None, some=None, folha=None, preso=True, mundo=True, risco=None,
            trilha=None, chao=False, rola=None, rampa=None, estica=None):
    """Um emissor (VfxEmitterDefinitionData).

    quantos: solta tudo de uma vez; taxa: por segundo, durante `dura` (None = laço sem fim). vida: segundos (-1 = para sempre).
    malha: caminho .scb; plano: 'camera', 'chao' (deitado) ou 'pe' (em pé no mundo). trilha: tamanho do ladrilho de um rastro que segue o emissor.
    raio: nasce em volta, num cilindro. tam: meia-largura (número ou xyz). cresce/cor: curvas [(0..1, valor)]. tinta: rgba fixo.
    some: (mapa de erosão, curva, largura): o que no mapa for MENOR que a curva some. Mapa claro na raiz e escuro na ponta + curva 1.2 -> 0 -> 1.4 = brota e recolhe.
    sorte: {'tam': [(mín, máx), ...], 'giro': ..., 'vel': ..., 'vida': ...} multiplica o valor. risco: estica a gota na direção do voo.
    mundo: não gira com o dono (False para projétil e golpe). preso: segue o alvo.
    """
    s, tam = sorte or {}, (1 if malha else 100.) if tam is None else tam
    e = [val('rate', F32, quantos if taxa is None else taxa), val('particleLifetime', F32, vida, sorteio=s.get('vida')), Campo(H('emitterName'), TEXTO, nome)]
    if taxa is None:
        e += [Campo(H('isSingleParticle'), SINAL, 1), Campo(H('lifetime'), OPCAO, 1. if dura is None else float(dura), item=F32)]
    elif dura is not None:
        e.append(Campo(H('lifetime'), OPCAO, float(dura), item=F32))
    if espera:
        e.append(Campo(H('timeBeforeFirstEmission'), F32, float(espera)))
    if preso:
        e.append(val('bindWeight', F32, 1.))
    if raio is not None:
        r, h = raio if isinstance(raio, tuple) else (raio, 1.)
        e.append(Campo(H('SpawnShape'), PONTEIRO, [Campo(H('radius'), F32, float(r)), Campo(H('height'), F32, float(h))], classe=H('VfxShapeCylinder')))
    if any(pos):
        e.append(val('EmitterPosition', V3, pos))
    if trilha:
        e.append(Campo(H('primitive'), PONTEIRO, [Campo(H('mTrail'), EMBUTIDO, [Campo(H('mMode'), 3, 1), Campo(H('mCutoff'), F32, 1200.), val('mBirthTilingSize', V3, (trilha, 0, 0)),
                                                                              Campo(H('mSmoothingMode'), 3, 1)], classe=H('VfxTrailDefinitionData'))], classe=H('VfxPrimitiveCameraTrail')))
    elif malha:
        e.append(Campo(H('primitive'), PONTEIRO, [Campo(H('mMesh'), EMBUTIDO, [Campo(H('mSimpleMeshName'), TEXTO, malha)], classe=H('VfxMeshDefinitionData'))], classe=H('VfxPrimitiveMesh')))
    elif plano != 'camera':
        e.append(Campo(H('primitive'), PONTEIRO, [], classe=H('VfxPrimitiveArbitraryQuad')))
        giro = giro or ((90, 1, 0) if plano == 'chao' else None)
        if plano == 'chao' and 'giro' not in s:
            s = {**s, 'giro': [None, (0, 360), None]}
    e.append(Campo(H('blendMode'), 3, 4 if soma else 1))
    if tinta is not None or cor is not None:
        e.append(val('color', V4, tinta or cor[0][1], cor))
    if ordem:
        e.append(Campo(H('pass'), 4, int(ordem)))
    if some:
        mapa, c, larg = some
        e.append(Campo(H('alphaErosionDefinition'), PONTEIRO, [val('erosionDriveCurve', F32, None, c), Campo(H('erosionSliceWidth'), F32, float(larg)), Campo(H('erosionMapName'), TEXTO, mapa),
                                                               val('erosionMapChannelMixer', V4, (1, 0, 0, 0))], classe=H('VfxAlphaErosionDefinitionData')))
    if malha or plano != 'camera':
        e.append(Campo(H('disableBackfaceCull'), 1, True))
    e.append(Campo(H('miscRenderFlags'), 3, 1))
    if chao:
        e.append(Campo(H('isGroundLayer'), SINAL, 1))
    if mundo:
        e.append(Campo(H('isLocalOrientation'), SINAL, 0))
    if risco:
        e += [Campo(H('isDirectionOriented'), SINAL, 1), Campo(H('directionVelocityScale'), F32, float(risco))]
    if np.ndim(tam) == 0 and not trilha:
        e.append(Campo(H('isUniformScale'), SINAL, 1))
    if giro:
        e.append(val('birthRotation0', V3, giro, sorteio=s.get('giro')))
    if girar:
        e.append(val('birthRotationalVelocity0', V3, girar, sorteio=s.get('girar')))
    if vel:
        e.append(val('birthVelocity', V3, vel, sorteio=s.get('vel')))
    if freio:
        e.append(val('birthDrag', V3, freio))
    if peso:
        e.append(val('worldAcceleration', V3, (0, -peso, 0), [(0., (0, -peso, 0))], classe='IntegratedValueVector3'))
    e.append(val('birthScale0', V3, tam, sorteio=s.get('tam')))
    if cresce:
        e.append(val('scale0', V3, None, cresce))
    if folha:
        c, l = folha
        e += [Campo(H('texDiv'), V2, [float(c), float(l)]), Campo(H('numFrames'), 5, c * l), Campo(H('isRandomStartFrame'), SINAL, 1)]
    if rola:
        e.append(val('birthUvScrollRate', V2, rola))
    if estica:
        e.append(val('uvScale', V2, estica))
    if rampa:
        e.append(Campo(H('particleColorTexture'), TEXTO, rampa))
    e.append(Campo(H('texture'), TEXTO, tex))
    return Campo(0, PONTEIRO, e, classe=H('VfxEmitterDefinitionData'))


def compor(b, sistema, novos, fica=(), filhos=True):
    """Troca os emissores de um sistema pelos nossos. `fica`: nomes antigos que continuam. Quem gerava efeito filho passa o filho ao nosso primeiro emissor. -> tirados"""
    for s in ef.sistemas(b):
        if (valor(s, 'particleName') or '').lower() != sistema.lower():
            continue
        r, velhos, filho = 0, [], None
        for k in ('complexEmitterDefinitionData', 'simpleEmitterDefinitionData'):
            f = campo(s, k)
            if f is None:
                continue
            for e in f.dado:
                if valor(e, 'emitterName') in fica:
                    velhos.append(e)
                else:
                    r += 1
                    filho = filho or campo(e, 'childParticleSetDefinition')
        if filhos and filho is not None:
            novos[0].dado = novos[0].dado + [filho.copiar()]
        s.dado = [f for f in s.dado if f.hash not in (H('complexEmitterDefinitionData'), H('simpleEmitterDefinitionData'))] + [
            Campo(H('complexEmitterDefinitionData'), LISTA, [*velhos, *novos], item=PONTEIRO)]
        return r
    return None


def criar(b, nome, emissores, pasta):
    """Sistema novo num BIN da skin (os da Riot são só os que ela pensou: não há formação do Q na mão, por exemplo). -> caminho, para `chave`

    pasta: a dos sistemas da skin ('Characters/Zed/Skins/Skin13/Particles'). Rodar de novo troca.
    """
    caminho = f'{pasta}/{nome}'
    e = [Campo(H('complexEmitterDefinitionData'), LISTA, list(emissores), item=PONTEIRO), Campo(H('particleName'), TEXTO, nome),
         Campo(H('particlePath'), TEXTO, caminho), Campo(H('objectPath'), TEXTO, caminho)]
    b.entradas[:] = [x for x in b.entradas if x.hash != H(caminho.lower())] + [fm.Entrada(H(caminho.lower()), ef.SISTEMA, e)]
    return caminho


def chave(b, nome, caminho):
    """Dá ao sistema o nome por que os eventos de animação o chamam (ResourceResolver da ficha). Faça em cada modelo que vai usá-lo. -> mapas mudados"""
    n = 0
    for e in b.entradas:
        m = campo(e, 'resourceMap') if e.classe == H('ResourceResolver') else None
        if m is not None:
            m.dado[:] = [(k, v) for k, v in m.dado if k != H(nome)] + [(H(nome), H(caminho.lower()))]
            n += 1
    return n


# ---------------------------------------------------------------- malhas

def curva(p, n):
    """Catmull-Rom por pontos de controle, com passo igual."""
    p = np.asarray(p, float)
    q = np.concatenate([[2 * p[0] - p[1]], p, [2 * p[-1] - p[-2]]])
    t = np.linspace(0, len(p) - 1, 12 * len(p))
    i = np.minimum(t.astype(int), len(p) - 2)
    u = (t - i)[:, None]
    a, b, c, d = q[i], q[i + 1], q[i + 2], q[i + 3]
    x = .5 * (2 * b + (c - a) * u + (2 * a - 5 * b + 4 * c - d) * u ** 2 + (3 * b - a - 3 * c + d) * u ** 3)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(x, axis=0), axis=1))]
    return np.stack([np.interp(np.linspace(0, s[-1], n), s, x[:, k]) for k in range(3)], -1)


def tubo(p, raio, aneis=16, lados=7, chato=1., cima=(0, 1, 0)):
    """Tentáculo: tubo ao longo da curva. raio: [(0..1, r)]. chato < 1 achata em garra (fina na direção `cima`). UV: u = volta, v = raiz -> ponta. -> V, F, UV"""
    c, s = curva(p, aneis), np.linspace(0, 1, aneis)
    r = np.interp(s, *np.array(raio, float).T)
    t = unit(np.gradient(c, axis=0))
    lado = np.cross(t, cima)
    lado = np.where(np.linalg.norm(lado, axis=1, keepdims=True) < .2, np.cross(t, (.3, 0, 1.)), lado)
    lado = unit(lado)
    for i in range(1, aneis):                                          # sem torção de um anel para o outro
        x = lado[i - 1] - t[i] * (lado[i - 1] @ t[i])
        lado[i] = unit(.75 * unit(x) + .25 * lado[i] * (1 if lado[i] @ x >= 0 else -1))
        lado[i] = unit(lado[i] - t[i] * (lado[i] @ t[i]))
    alto = np.cross(lado, t)
    a = 2 * np.pi * np.arange(lados) / lados
    V = c[:, None] + r[:, None, None] * (np.cos(a)[None, :, None] * lado[:, None] + chato * np.sin(a)[None, :, None] * alto[:, None])
    F, UV = [], []
    for i in range(aneis - 1):
        for k in range(lados):
            q = [(i, k), (i + 1, k), (i + 1, k + 1), (i, k + 1)]
            for tri in ((0, 1, 2), (0, 2, 3)):
                F.append([q[j][0] * lados + q[j][1] % lados for j in tri])
                UV.append([[q[j][1] / lados, s[q[j][0]]] for j in tri])
    return V.reshape(-1, 3), np.array(F), np.array(UV)


def juntar(*partes):
    n, V, F, U = 0, [], [], []
    for v, f, u in partes:
        V.append(v), F.append(f + n), U.append(u)
        n += len(v)
    return np.concatenate(V), np.concatenate(F), np.concatenate(U)


def em_volta(f, n, sem=1, solto=.35):
    """n cópias giradas em torno do eixo vertical; f(i, rng) devolve uma malha apontada para +Z."""
    g, r = np.random.default_rng(sem), []
    for i in range(n):
        a = 2 * np.pi * (i + g.uniform(-solto, solto)) / n
        V, F, U = f(i, g)
        r.append((V @ np.array([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], [np.sin(a), 0, np.cos(a)]]), F, U))
    return juntar(*r)


def garras(V, F, UV, n=3, raio=9., aneis=14, abre=1.):
    """Arco de golpe da Riot -> n garras que rasgam no MESMO arco, sentido e tempo. Lê a faixa (u = ao longo, v = através) e corre garras dentro dela."""
    u, v, p = UV.reshape(-1, 2)[:, 0], UV.reshape(-1, 2)[:, 1], V[F].reshape(-1, 3)
    if len(np.unique(np.round(u, 2))) < len(np.unique(np.round(v, 2))):
        u, v = v, u
    k = np.linspace(u.min(), u.max(), 12)
    borda = []
    for x in k:                                                        # nesta altura do arco, a borda de dentro e a de fora
        q = np.abs(u - x) < (k[1] - k[0]) * .75
        a, b = q & (v <= np.quantile(v[q], .25)), q & (v >= np.quantile(v[q], .75))
        borda.append((p[a].mean(0), p[b].mean(0)))
    A, B = np.array(borda).swapaxes(0, 1)
    r = []
    for i in range(n):
        m = .5 + abre * ((i + .5) / n - .5)
        ini = .10 * abs(i - (n - 1) / 2)
        c = (A * (1 - m) + B * m)[int(ini * 12):12 - int(ini * 12)]
        r.append(tubo(c, [(0, .4), (.25, raio * .7), (.65, raio), (.88, raio * .55), (1, .3)], aneis, 6, .55))
    return juntar(*r)
