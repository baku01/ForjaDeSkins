"""Virar com peso: o clipe `Turn` que o jogo toca sozinho quando o campeão muda de direção.

O motor gira o modelo quase de estalo; sem este clipe ele vira duro. Hecarim, K'Sante, Gwen, Irelia, Kayle e outros têm um clipe
paramétrico chamado `Turn` (TurnAngleParametricUpdater) numa trilha aditiva (mBlendMode 2), que começa CONTRARIANDO o giro e se
desfaz em 13 a 20 quadros (433 a 633 ms na metade mais curta). O motor mistura os clipes vizinhos: com -180, -90, 0, 90 e 180, um giro de 30° toca um
terço do de 90°. Lido nos arquivos deles:
  - o .anm guarda só a diferença: translação 0, escala 1, rotação identidade = "não mexe";
  - a soma é no referencial do osso (local = base @ diferença): só assim os eixos da arma do K'Sante e da coluna do Hecarim ficam limpos;
  - valor negativo = curva para a ESQUERDA dele, e a contra-rotação é de `valor` graus em volta de +Z (Hecarim -90; Mundo -42 em -55);
  - a cabeça não fica para trás: olha logo para onde vai.
"""
import re
from pathlib import Path
import numpy as np
from . import formatos as fm
from .esqueleto import orto, rot

NOMES = {-180: 'esq_180', -90: 'esq_90', 0: 'reto', 90: 'dir_90', 180: 'dir_180'}
# Medido em 104 clipes de curva de 33 campeões (`./f estudo viradas`): quanto cada parte fica para trás numa curva de 90°, mediana entre campeões, e a forma
# no tempo (um valor a cada 33 ms, fração do pico). Quem reage é o apêndice: 24 dos 33 não giram bacia nem peito, e nenhum gira os pés.
# Já no quadro 0 a parte está atrasada: o motor vira o modelo de uma vez e a contra-rotação segura no lugar o que tem inércia.
MEDIDO = dict(peito=41., raiz=29., meio=60., ponta=96., lado=24.)
FORMA = dict(peito=(.85, .92, .90, .86, .77, .68, .56, .44, .34, .26, .20, .15, .11, .08, .05, .03, .01, 0),
             lado=(0, .40, .98, 1., .90, .76, .55, .35, .17, .04, -.03, -.04, -.02, 0),
             raiz=(1., .97, .93, .89, .84, .77, .68, .58, .49, .40, .30, .20, .12, .06, .02, 0),
             ponta=(.92, 1., .98, .95, .90, .84, .77, .70, .62, .52, .42, .31, .20, .10, .02, -.04, -.06, -.04, -.02, 0))
MEIA_VOLTA = 1.35           # o atraso em 180° é 1 a 1,8 vez o de 90° (mediana 1,35), não o dobro


PROVENIENCIA = dict(versao='virada-1', fonte='estudo viradas', campeoes=33, clipes=104,
                    amplitude='graus para 90°', forma='fração do pico a cada 1/30 s')


def comparar_forma(linhas, parte):
    """Valida uma curva por parte e lado, deixando cada campeão de fora.
    Recebe 16 amostras em fase por curva. O sinal é relativo ao próprio pico."""
    import json
    base = np.asarray(FORMA[parte])
    padrao = np.interp(np.linspace(0, 1, 16), np.linspace(0, 1, len(base)), base)
    padrao /= np.max(np.abs(padrao))
    por = {}
    for x in linhas:
        c = x['curva']
        y = np.asarray(json.loads(c) if isinstance(c, str) else c, float)
        if y.shape != (16,) or not np.isfinite(y).all() or not np.any(y):
            continue
        por.setdefault(x['ch'], set()).add(tuple(y / y[np.argmax(np.abs(y))]))
    r = dict(campeoes=len(por), escolha='constante', origem=PROVENIENCIA, parte=parte)
    if len(por) < 5:
        return dict(r, motivo='menos de cinco campeões')
    Y = np.array([np.median(list(v), axis=0) for v in por.values()])
    fora = np.stack([np.median(np.delete(Y, i, axis=0), axis=0) for i in range(len(Y))])
    a, b = (float(np.abs(Y - p).mean()) for p in (padrao, fora))
    r.update(erro_constante=a, erro_contexto=b, unidade='erro absoluto médio em fração do pico')
    if b + 1e-9 < a:
        r.update(escolha='contexto', forma_em_fase=np.median(Y, axis=0).tolist())
    return r


def referencia(parte, valor, excluir=None):
    """Consulta do banco. Nunca altera o gesto padrão ou decide sua amplitude."""
    from .base import banco
    if parte not in ('peito', 'raiz', 'ponta') or abs(valor) != 90:
        raise ValueError('comparação só para peito, raiz ou ponta em ±90°')
    linhas = banco.consultar("""SELECT DISTINCT ch, curva FROM viradas
        WHERE motor IN ('TurnAngle','TotalTurnAngle') AND aditivo=1 AND valor=?
        AND parte LIKE ? AND abs(pico)>3 AND ch<>?""",
        valor, 'peito' if parte == 'peito' else 'solta:%:' + parte, excluir or '')
    return dict(comparar_forma(linhas, parte), valor=valor, fonte='viradas/aditivo/v1', excluido=excluir)


def _forma(q, t, atraso=0.):
    y = np.array(FORMA[q], float)
    r = np.interp(t - atraso, np.arange(len(y)), y, right=0)
    return r


def diferenca(E, valor, raiz, cabeca=(), pendentes=(), n=21, corpo=(), peito=MEDIDO['peito'], inclina=0., ponta=MEDIDO['ponta'], leva=None):
    """(T, R, S) aditivos de uma curva de `valor` graus.

    raiz: osso vertical que leva o corpo todo (fica parado: os pés já saem no rumo novo, como na Riot). corpo: [(osso, fração)] da bacia ao peito que dividem os
    `peito` graus de atraso.
    inclina: graus que o corpo deita para dentro da curva (moto). A Riot quase não faz isso (base/VIRADAS.md): 0 por padrão; é escolha de estilo. cabeca: [(osso, fração)] que devolvem o giro: o rosto olha logo o destino.
    pendentes: [[ossos da raiz à ponta]] ou {'ossos': [...], 'ponta': graus, 'frente': fração do lado que varreria a frente do corpo}: o atraso cresce até `ponta` na última junta.
    leva: graus que a raiz da cadeia já recebe do corpo (padrão: `peito` se houver `corpo`)."""
    t = np.arange(n, dtype=float)
    f = np.sign(valor) * (abs(valor) / 90. if abs(valor) <= 90 else 1 + (MEIA_VOLTA - 1) * (abs(valor) - 90) / 90.)
    R = np.tile(np.eye(3), (n, len(E), 1, 1))

    def poe(osso, G):
        i = E.id(osso)
        B = orto(E.bind[i][None])[0]
        R[:, i] = R[:, i] @ (B.T @ G @ B)
    corpo = list(corpo) or [(raiz, 1.)]
    for osso, parte in corpo:
        poe(osso, rot((0, 0, 1), peito * f * parte * _forma('peito', t)) @ rot((0, 1, 0), -inclina * f * parte * _forma('lado', t)))      # deita para dentro da curva: esquerda é +X
    for osso, parte in cabeca:
        poe(osso, rot((0, 0, 1), -peito * f * parte * _forma('peito', t)) @ rot((0, 1, 0), .6 * inclina * f * parte * _forma('lado', t)))
    base = peito if leva is None else leva
    for c in pendentes:
        c = c if isinstance(c, dict) else dict(ossos=c)
        k, alvo = len(c['ossos']), c.get('ponta', ponta)
        x = E.bind[E.id(c['ossos'][-1]), 0, 3] - E.bind[E.id(c['ossos'][0]), 0, 3]
        varre = np.sign(f) * np.sign(x) * (abs(x) > .1) < 0                                 # ficar para trás leva esta para a FRENTE do corpo: cobriria o rosto
        falta = max(alvo - base, 0) * (c.get('frente', .6) if varre else 1.)
        peso = np.linspace(.5, 1.5, k)
        for j, osso in enumerate(c['ossos']):
            s = j / max(1, k - 1)
            y = (1 - s) * _forma('raiz', t) + s * _forma('ponta', t, .5)
            poe(osso, rot((0, 0, 1), falta * f * peso[j] / peso.sum() * y))
    R[-1] = np.eye(3)
    from .esqueleto import base_jogo, quat
    M = np.tile(np.eye(4), (n, len(E), 1, 1))
    M[..., :3, :3] = R
    q = quat(base_jogo(M)[..., :3, :3])
    q *= np.where(q[..., 3:] < 0, -1, 1)
    return np.zeros((n, len(E), 3)), q, np.ones((n, len(E), 3))


def por_no_grafo(b, arquivos, modelo, prioridade=9):
    """Cria a trilha aditiva e o clipe `Turn`. b: BIN de animação; arquivos: {valor: caminho interno do .anm}; modelo: nome de um clipe atômico existente."""
    C, H = fm.nu.Campo, fm.H
    e, mapa = next((e, m) for e in b.entradas if (m := fm.valor(e, 'mClipDataMap')) and H(modelo) in dict(m))
    if H('Turn') in dict(mapa):
        raise ValueError('já existe um clipe Turn')
    base = dict(mapa)[H(modelo)]
    trilhas = fm.valor(e, 'mTrackDataMap')
    if H('Turn') not in dict(trilhas):
        trilhas.append((H('Turn'), C(0, 131, [C(H('mPriority'), 3, prioridade), C(H('mBlendMode'), 3, 2)], H('TrackData'))))
    pares = []
    for v, rel in sorted(arquivos.items()):
        c = base.copiar()
        c.dado[:] = [f for f in c.dado if f.hash in (H('mAnimationResourceData'), H('mTrackDataName'))]      # sem evento nem marca de repetição: toca uma vez
        fm.campo(c, 'mTrackDataName').dado = H('Turn')
        f = fm.campo(fm.campo(c, 'mAnimationResourceData'), 'mAnimationFilePath')
        f.dado = rel if isinstance(f.dado, str) else fm.hash_caminho(rel.lower())
        nome = H('Turn_' + NOMES.get(v, str(v)))
        mapa.append((nome, c))
        pares.append(C(0, 131, [C(H('mClipName'), 17, nome)] + ([C(H('mValue'), 10, float(v))] if v else []), H('ParametricPairData')))
    mapa.append((H('Turn'), C(0, 130, [C(H('mTrackDataName'), 17, H('Turn')), C(H('Updater'), 130, [], H('TurnAngleParametricUpdater')),
                                       C(H('mParametricPairDataList'), 128, pares, item=131)], H('ParametricClipData'))))
    return len(pares)


VIRA_EM = 4         # na prova, o jogo gira o modelo neste quadro


def separar(clipe):
    """'run@-90' -> ('run', -90): na prova (`./f folha NOME run@-90`), corre e vira. Sem número, (clipe, 0)."""
    m = re.fullmatch(r'(.+)@([+-]?\d+)', clipe)                       # com @: `spell1_-90` é nome de clipe da Riot
    return (m[1], int(m[2])) if m else (clipe, 0)


def provar(E, T, R, S, valor, passo=None, pega=None):
    """Matrizes no mundo de um clipe em ciclo que vira `valor` graus no quadro VIRA_EM, com o clipe `Turn` gravado (pega: acha o arquivo) ou sem ele."""
    q = np.arange(VIRA_EM + 24) if passo is None else np.asarray(passo)
    n = len(T)
    k = np.where(q < n, q, (q - n) % max(1, n - 1) + 1)
    W = E.fk(T[k], R[k], S[k])
    d = q - VIRA_EM
    alvo = pega and pega(arquivo(valor))
    if alvo and Path(alvo).exists():
        _, r, _, _, _ = fm.ler_anm(alvo, E.sk)
        i = np.clip(d, 0, len(r) - 1)
        r = np.where((d >= 0)[:, None, None], r[i], [0, 0, 0, 1.])
        W = E.fk(T[k], _vezes(R[k], r), S[k])
    G = np.tile(np.eye(4), (len(q), 1, 1, 1))
    G[d >= 0, 0, :3, :3] = rot((0, 0, 1), -valor)
    return G @ W


def _vezes(a, b):
    x1, y1, z1, w1 = np.moveaxis(a, -1, 0)
    x2, y2, z2, w2 = np.moveaxis(b, -1, 0)
    return np.stack([w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2], -1)


def arquivo(valor):
    """Caminho interno do .anm de uma curva. A pasta é da ferramenta: nunca bate com arquivo da Riot."""
    return f'assets/forja/virada/turn_{NOMES.get(valor, valor)}.anm'


def criar(proj, b, E, valores=(-180, -90, 0, 90, 180), modelo='Idle1_Base', fps=30, **como):
    """Grava os .anm e põe o `Turn` no BIN de animação `b`. como: os ajustes de `diferenca`."""
    for v in valores:
        fm.gravar_anm(proj.saida(arquivo(v)), *diferenca(E, v, **como), E.sk, fps)
    return por_no_grafo(b, {v: arquivo(v) for v in valores}, modelo)
