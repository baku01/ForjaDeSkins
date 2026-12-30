"""Skins sintéticas que mais de uma prova usa."""
import json
import numpy as np
from forja import formatos as fm
from forja.decisao import exemplo
from forja.esqueleto import Esqueleto, base_jogo, mover, para_jogo, rot, quat
from forja.projeto import Projeto
from testes.teste_cena_validacao import _bin, _caixa, _tex

H, C = fm.H, fm.nu.Campo


def gente(p):
    """Esqueleto mínimo com as juntas que o dossiê funcional reconhece."""
    sk = exemplo.criar(p) / 'original/corpo.skl'
    L = [('Pelvis', 0, (0, 0, 1.)), ('Spine1', 9, (0, 0, 1.2)), ('Neck', 10, (0, 0, 1.5))]
    for l, s in (('L', 1), ('R', -1)):
        k = 9 + len(L)
        L += [(f'{l}_Shoulder', 11, (.2 * s, 0, 1.45)), (f'{l}_Elbow', k, (.2 * s, 0, 1.2)), (f'{l}_Hand', k + 1, (.2 * s, 0, .95)),
              (f'{l}_Hip', 9, (.1 * s, 0, 1.)), (f'{l}_Knee', k + 3, (.1 * s, 0, .5)), (f'{l}_Foot', k + 4, (.1 * s, 0, .05))]
    # `Head` da arraia fica como cabeça; só a altura dela entra na conta.
    fm.acrescentar_ossos(sk, sk, [(n, j, base_jogo(mover(np.array(x, float)))) for n, j, x in L])
    return Esqueleto(sk)


VERDE = (0, 255, 0)
N = 61                              # quadros da corrida, a 30 por segundo
PICO = range(28, 33)                # giro curto do joelho


def _skin_toml(p):
    s = (p / 'skin.toml').read_text().replace('etapas=["02_textura.py","03_animacao.py"]', 'etapas=[]')
    s = s.replace('campeao="arraia"', 'campeao="arraia"\nversao="1"').replace('[modelo.principal]', '[modelo.principal]\nbin="a.bin"\nbin_anim="g.bin"')
    (p / 'skin.toml').write_text(s)


def boneco(p):
    """Gente mínima com pés, mãos e rosto de pele própria, e o BIN e o grafo vazios que as medidas pedem."""
    E = gente(p)
    _skin_toml(p)
    d = fm.ler_skn(p / 'original/corpo.skn')
    subs, idx, v = list(d['subs']), d['idx'], d['v']
    meio = tuple((E.bind[E.id('L_Hand'), :3, 3] + E.bind[E.id('R_Hand'), :3, 3]) / 2)
    pecas = (('pe_l', 'L_Foot', None, (.05,) * 3), ('pe_r', 'R_Foot', None, (.05,) * 3), ('mao_l', 'L_Hand', None, (.04,) * 3),
             ('arma_r', 'R_Hand', meio, (.23, .015, .015)), ('rosto', 'Neck', (0, 0, 1.7), (.14,) * 3))    # arma_r: cabo de uma mão à outra
    for nome, osso, centro, r in pecas:
        x, f = _caixa(E.bind[E.id(osso), :3, 3] if centro is None else np.array(centro), r)
        w = np.zeros(8, v.dtype)
        w['p'], w['b'][:, 0], w['w'][:, 0], w['uv'] = para_jogo(x), E.id(osso), 1, .9
        if nome == 'rosto':
            w['uv'] = np.c_[x[:, 0] > 0, x[:, 2] > 1.7] * .17 + .01      # um quadrado só do rosto na textura
        subs.append((nome, len(v), 8, len(idx), 36))
        idx, v = np.r_[idx, (f[:, ::-1].ravel() + len(v)).astype(idx.dtype)], np.r_[v, w]
    fm.gravar_skn(p / 'original/corpo.skn', subs, idx, v)
    tex = fm.ler_tex(p / 'original/pele.tex')
    tex[:26, :26] = (*VERDE, 255)
    fm.gravar_tex(p / 'original/pele.tex', tex, p / 'original/pele.tex')
    _tex(p / 'original/luz.tex', (255, 210, 90, 255))                      # a textura do efeito: sem ela a aura não desenha
    fm.gravar_bin(p / 'original/a.bin', _bin([]))
    fm.gravar_bin(p / 'original/g.bin', _bin([]))
    (p / 'original/conteudo_do_wad.csv').write_text('hash,caminho\n')
    return Projeto(p), Esqueleto(p / 'original/corpo.skl')


def clipe_de(ch, nome, tique, eventos):
    """eventos: [(chave, osso, quadro ou None)]. Sem quadro, o campo não é escrito, como a Riot faz com o valor de fábrica."""
    d = [C(H('mAnimationResourceData'), 131, [C(H('mAnimationFilePath'), 16, _anm(ch, nome))], H('AnimationResourceData'))]
    d += [C(H('mTickDuration'), 10, tique)] if tique else []
    E = []
    for i, (chave, osso, q) in enumerate(eventos):
        par = C(0, 131, [C(H('mBoneName'), 17, H(osso))], H('ParticleEventDataPair'))
        E.append((H(f'evento_{i}'), C(0, 130, ([] if q is None else [C(H('mStartFrame'), 10, float(q))]) + [C(H('mEffectKey'), 17, H(chave)), C(H('mParticleEventDataPairList'), 128, [par], item=131)], H('ParticleEventData'))))
    return H(nome), C(0, 130, d + ([C(H('mEventDataMap'), 134, E, chave=17, item=130)] if E else []), H('AtomicClipData'))


def _anm(ch, nome):
    return f'assets/characters/{ch}/animations/{nome.lower()}.anm'


def bin_ligado(entradas, links=()):
    b = object.__new__(fm.Bin)
    b.versao, b.links, b.cauda, b.entradas = 3, list(links), b'', entradas
    return b


def pose(E, abre=0., gira=0., dobra=40., tronco=None, n=61):
    """Perna esquerda dobrada: `abre` aponta o joelho para fora, `gira` faz essa direção oscilar. `tronco`: comprimento por quadro."""
    W = np.tile(E.bind, (n, 1, 1, 1))
    q = E.bind[E.id('L_Hip'), :3, 3]
    yaw = rot((0, 0, 1), abre + gira / 2 * np.sin(np.linspace(0, 2 * np.pi, n)))
    coxa = yaw @ rot((1, 0, 0), np.full(n, -dobra / 2))
    canela = yaw @ rot((1, 0, 0), np.full(n, dobra / 2))
    joelho = q + coxa @ [0, 0, -.5]
    for osso, R, o in (('L_Hip', coxa, q), ('L_Knee', canela, joelho), ('L_Foot', yaw, joelho + canela @ [0, 0, -.45])):
        W[:, E.id(osso), :3, :3], W[:, E.id(osso), :3, 3] = R, o
    if tronco is not None:
        for osso in ('Spine1', 'Neck'):
            W[:, E.id(osso), 2, 3] = 1 + (W[:, E.id(osso), 2, 3] - 1) * tronco
    return W


def grava(P, E, W, onde='novo'):
    f = (P.orig if onde == 'orig' else P.saida)('anim/run.anm')
    fm.gravar_anm(f, *E.para_local(W), E.sk, 30.)


def tronco(recupera):
    q = np.arange(N)
    return np.interp(q, [0, 15, 25, 40, N - 1], [1, 1, .8, 1, 1] if recupera else [1, 1, .8, .8, .8])


def joelho(abre=0., pico=0., corpo=True):
    """Corrida: `abre` é o pedido (joelho para fora), `pico` o giro de cinco quadros, `corpo` o tronco que recupera."""
    giro = np.zeros(N)
    giro[PICO.start:PICO.stop] = pico
    return lambda E: pose(E, abre=abre + giro, tronco=tronco(corpo))


def criar(p):
    """Arraia com braços e pernas, corrida própria e o `decisao.json` que a consulta lê."""
    p = exemplo.criar(p)
    cfg = json.loads((p/'decisao.json').read_text())
    sk = p/'original/corpo.skl'
    ossos = []
    for s,x in [('_l',.22),('_r',-.22)]:
        for nomes,alturas,pai in [(('ombro','cotovelo','mao'),(.92,.68,.43),1),
                                   (('coxa','joelho','pe'),(.8,.4,0.),0)]:
            for nome,z in zip(nomes,alturas):
                cfg['corpo'][nome+s] = nome+s
                ossos.append((nome+s, pai, base_jogo(mover(np.array([x,0.,z])))))
                pai = len(ossos)+8
    esq = fm.acrescentar_ossos(sk, sk, ossos)
    t = np.arange(61)/30
    T,R,S = (np.tile(a,(len(t),1,1)) for a in esq.locais())
    for i,sign in [(12,-1),(18,1)]:
        R[:,i] = quat(rot((1,0,0), 28*np.maximum(0,sign*np.cos(np.pi*t))**2))
    fm.gravar_anm(p/'original/anim/run.anm',T,R,S,esq,30)
    cfg.update(mao_l='livre', eixo_cotovelo_l=[1,0,0], ciclo=True)
    (p/'decisao.json').write_text(json.dumps(cfg))
    return p
