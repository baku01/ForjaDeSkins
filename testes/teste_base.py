"""Provas da base de conhecimento (`forja/base`): cada conta contra um caso em que a resposta é conhecida."""
import json
import sqlite3
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forja import formatos as fm                                                  # noqa: E402
from forja.base import banco, dicionario, medir                                          # noqa: E402

perto = lambda a, b, tol: abs(a - b) <= tol

def _exemplo(comprimido=True):
    """Um .anm real de skins/*/original, comprimido ou denso, com o esqueleto dele"""
    from forja import projeto as pj
    from forja.esqueleto import Esqueleto
    for skl in sorted(pj.SKINS.glob('*/original/**/*.skl')):
        for a in sorted(skl.parents[0].rglob('*.anm')) or sorted(pj.SKINS.glob('*/original/**/*.anm')):
            d = a.read_bytes()
            if (d[:8] == b'r3d2canm') == comprimido:
                return Esqueleto(skl), d
    return None

def teste_anm_catmull():
    """O núcleo contra uma Catmull-Rom escrita à parte, nas chaves de translação e giro de um clipe real"""
    x = _exemplo()
    if x is None:
        return 'sem clipe comprimido nos projetos'
    E, d = x
    k = fm.chaves_anm(d)
    assert k['versao'] and len(k['t']) and np.all(np.diff(np.unique(k['t'])) > 0)
    T, R, S, fps, _ = fm.ler_anm(d, E.sk)
    Tr, Rr, *_ = fm.ler_anm(d, E.sk, True)
    # nas próprias chaves as duas leituras coincidem; entre elas, a reta corta o caminho
    assert np.abs(np.linalg.norm(R, axis=-1) - 1).max() < 1e-4
    ang = np.degrees(2 * np.arccos(np.clip(np.abs((R * Rr).sum(-1)), 0, 1)))
    assert .05 < ang.max() < 40, ang.max()
    por = {h: i for i, h in enumerate(o.hash for o in E.sk.ossos)}
    conta = 0
    for q in np.unique(k['osso'][k['tipo'] == 0])[:60]:
        i = por.get(k['hashes'][q])
        t = np.unique(k['t'][(k['osso'] == q) & (k['tipo'] == 0)]) * fps
        for f in np.rint(t[np.abs(t - np.rint(t)) < 2e-3]).astype(int):
            if i is not None and f < len(R):
                assert ang[f, i] < .06, (ang[f, i], f)
                conta += 1
    assert conta > 50

def teste_anm_chaves():
    x = _exemplo()
    if x is None:
        return 'sem clipe comprimido nos projetos'
    k = fm.chaves_anm(x[1])
    assert set(np.unique(k['tipo'])) <= {0, 1, 2} and k['t'].min() >= 0 and k['t'].max() <= k['s'] + 1e-3
    assert k['osso'].max() < len(k['hashes'])
    y = _exemplo(False)
    assert y is None or fm.chaves_anm(y[1]) is None

def _pes(fps=30, T=.7, V=230., apoio=.35, largo=8., sobe=20., voltas=2):
    """Dois pés numa esteira: apoio reto para trás (+Y) à velocidade V, volta suave pelo ar"""
    n = int(round(T * voltas * fps)) + 1
    r = np.zeros((n, 2, 3))
    for k in range(2):
        f = (np.arange(n) / fps / T + .5 * k) % 1
        c = V * T * apoio
        a = np.clip((f - apoio) / (1 - apoio), 0, 1)
        m = V * T * (1 - apoio)                                                  # volta com a mesma velocidade nas pontas (Hermite)
        volta = c / 2 * (2 * a ** 3 - 3 * a ** 2 + 1) + m * (a ** 3 - 2 * a ** 2 + a) - c / 2 * (-2 * a ** 3 + 3 * a ** 2) + m * (a ** 3 - a ** 2)
        r[:, k, 1] = np.where(f < apoio, -c / 2 + V * T * f, volta)
        r[:, k, 2] = 5 + np.where(f < apoio, 0, sobe * np.sin(np.pi * a) ** 2)
        r[:, k, 0] = largo / 2 * (1 - 2 * k)
    return r

def teste_marcha():
    for ap, V in ((.35, 230.), (.6, 120.)):
        m = medir.marcha(_pes(V=V, apoio=ap, T=.8 if ap > .5 else .7), 30., 1.6)
        T = .8 if ap > .5 else .7
        assert perto(m['esteira'], V, .06 * V), m
        assert perto(m['passada'], V * T, .08 * V * T), m
        assert perto(m['apoio'], ap, .11), (ap, m['apoio'])
        assert perto(m['largura_passo'], 8, .3) and perto(m['pe_altura'], 20, 2.2) and perto(m['cadencia'], 2 / T, .2)
        assert (m['voo'] > .1) == (ap < .5) and (m['duplo_apoio'] > .05) == (ap > .5), m
    assert medir.marcha(np.repeat(_pes()[:1], 30, 0), 30.) is None                # parado não é marcha

def teste_derivadas():
    """Seno de 1 Hz: velocidade, aceleração, tranco e snap têm amplitude (2πf)^k, dentro do que o alisamento tira"""
    t = np.arange(61) / 30
    x = 10 * np.sin(2 * np.pi * t)[:, None]
    for ciclo in (True, False):
        d = medir.derivadas(x, 30, ciclo)
        for k in range(1, 5):
            y = d[k][12:-12]
            assert perto(np.abs(y).max() / (10 * (2 * np.pi) ** k), 1, .09), (ciclo, k, np.abs(y).max() / (10 * (2 * np.pi) ** k))

def teste_ciclo():
    """O mesmo passo gravado com e sem o quadro repetido é ciclo; meio passo, uma ida sem volta e a pose parada que salta no fim não são"""
    X = _pes(T=.8)[:49]
    g = np.zeros(2)
    assert medir._fecha(X, g) == (True, False) and medir._fecha(X[:-1], g) == (True, True)
    assert medir._fecha(X[:13], g) == (False, False)
    ida = np.linspace(0, 40, 20)[:, None, None] * np.ones((1, 2, 3))
    salto = np.zeros((20, 2, 3))
    salto[-1] = 6
    assert medir._fecha(ida, g) == (False, False) and medir._fecha(salto, g + 20) == (False, False)
    a, b = medir.marcha(X, 30., 1.6), medir.marcha(np.concatenate([X[:-1], X[:1]]), 30., 1.6)
    assert perto(a['esteira'], b['esteira'], .01) and perto(a['passada'], b['passada'], .01)

def teste_formas_de_velocidade():
    """Reta, smoothstep e tranco mínimo têm assinaturas conhecidas (1; 1,5; 1,875) e pico no meio"""
    u = np.linspace(0, 1, 31)
    for y, alvo in ((3 * u ** 2 - 2 * u ** 3, 1.5), (10 * u ** 3 - 15 * u ** 4 + 6 * u ** 5, 1.875)):
        v = np.abs(np.gradient(y * 100, 1 / 30))
        a, p, b = medir._seg(np.r_[np.zeros(4), v, np.zeros(4)], 30, 5.)[0]
        assert perto(v.max() / v.mean(), alvo, .08) and perto((p - a) / (b - a), .5, .06), (v.max() / v.mean(), a, p, b)

def _vai(a, b, n):
    u = np.linspace(0, 1, n, endpoint=False)
    return a + (b - a) * (10 * u ** 3 - 15 * u ** 4 + 6 * u ** 5)

def _bate(*trechos):
    y = np.concatenate(trechos)
    lx, lv, *_ = medir.derivadas(np.stack([y, 0 * y, 0 * y], 1), 30, False)
    return medir._golpe(lx, lv, np.abs(lv[:, 0]), 30)

def teste_golpe():
    """Recuo de 10 em 400 ms, golpe de 60 em 200 ms, passa 5 do descanso; quem volta ao repouso sem passar do ponto dá zero; pausa de 333 ms é vista antes e depois da batida, cada uma no seu lugar"""
    g = _bate(_vai(0, -10, 12), _vai(-10, 50, 6), _vai(50, 45, 10), np.full(8, 45.))
    assert perto(g['antecipa'], 10, 1.5) and perto(g['avanca'], 60, 3) and perto(g['passa'], 5, 1.2), g
    assert perto(g['antecipa_ms'], 370, 70) and perto(g['golpe_ms'], 200, 45) and perto(g['bate_ms'], 500, 40), g
    g = _bate(_vai(0, -10, 12), _vai(-10, 50, 6), np.full(4, 50.), _vai(50, 0, 20), np.zeros(5))
    assert g['passa'] < 1.5, g
    antes, depois = _bate(_vai(0, -10, 6), np.full(10, -10.), _vai(-10, 50, 6), _vai(50, 0, 20)), _bate(_vai(0, -10, 6), _vai(-10, 50, 6), np.full(10, 50.), _vai(50, 0, 10))
    assert antes['segura_ms'] > 250 > 150 > antes['segura_depois_ms'], antes
    assert depois['segura_depois_ms'] > 250 > 150 > depois['segura_ms'], depois

def teste_marcha_de_gente():
    """Caminhada humana: 62 % do ciclo no chão, 24 % com os dois pés, nunca no ar. O calcanhar sobe aos 40 %, a ponta sai aos 62 %: só com o tornozelo a conta erra; com a sola, não"""
    T, V, ap, ca, L, h, n = 1., 80., .62, .40, 8., 4.5, 91
    c, d = V * T, 1 - ap

    def forma(f):
        a = 0. if f <= ca else np.radians(60) * ((f - ca) / (ap - ca)) ** 1.5
        bola = -c * ap / 2 + c * f
        g = lambda dy, dz: (bola + np.hypot(dy, dz) * np.cos(np.arctan2(dz, dy) + a), np.hypot(dy, dz) * np.sin(np.arctan2(dz, dy) + a))
        return np.array([(bola, 0.), g(L + 3, 0.), g(L, h)])                       # ponta, calcanhar, tornozelo
    e = 1e-4
    p0, p1, v1 = forma(0), forma(ap), (forma(ap) - forma(ap - e)) / e
    v0 = np.array([[c, 0.]] * 3)
    r = np.zeros((n, 2, 3, 3))
    for k in range(2):
        for i in range(n):
            f = (i / 30 / T + .5 * k) % 1
            u = (f - ap) / d
            y = forma(f) if f <= ap else (2 * u ** 3 - 3 * u ** 2 + 1) * p1 + (u ** 3 - 2 * u ** 2 + u) * d * v1 + (3 * u ** 2 - 2 * u ** 3) * p0 + (u ** 3 - u ** 2) * d * v0 + [0, 16 * u ** 2 * (1 - u) ** 2 * 6]
            r[i, k, :, 0], r[i, k, :, 1:] = 3 - 6 * k, y
    m = medir.marcha(r[:, :, :2], 30.)
    assert perto(m['apoio'], ap, .06) and perto(m['duplo_apoio'], .24, .1) and m['voo'] < .03 and perto(m['esteira'], V, .05 * V), m
    assert medir.marcha(r[:, :, 2], 30.)['duplo_apoio'] < .1                       # a conta antiga, para lembrar por que mudou

def teste_sola_alta_sem_sola():
    """Vayne 11 corre com o pé no chão, mas a malha não deixa achar a sola: o tornozelo não pode passar por voo. Um voo de verdade (mesma skin) continua sem passada"""
    from forja.base import banco
    v = {r['anm']: r for r in banco.consultar("SELECT anm,sola_alta,passada,pe_por FROM medidas WHERE anm IN ('2c14fc125aad37d4','d006ca36f97d026b','7acc58276a9706c3')")}
    assert all(r['pe_por'] == 0 for r in v.values()) and all(v[k]['sola_alta'] < 5 and v[k]['passada'] > 100 for k in ('2c14fc125aad37d4', 'd006ca36f97d026b')), v
    assert v['7acc58276a9706c3']['sola_alta'] > 10 and v['7acc58276a9706c3']['passada'] is None, v

def teste_mistura_consigo():
    """Corrida misturada com ela mesma: o pé não escorrega nada a mais"""
    from forja.base import trocas as t
    P = _pes(fps=60)[:13]
    e = np.array([0., 230.])
    assert t.escorrega(P, P, P, np.linspace(0, 1, 13), e, e) < 1e-6
    Q = P + np.linspace(0, 12, 13)[:, None, None] * [1, 0, 0]                       # a mistura arrasta o pé 12 para o lado
    assert t.escorrega(Q, P, P, np.linspace(0, 1, 13), e, e) > 1

def teste_volume_do_tronco():
    """Tronco esticado 1,36 vez afastando o osso ganha 1,36 vez de volume, e a escala dos ossos não vê"""
    from types import SimpleNamespace as N
    g = np.random.default_rng(0)
    z, a = g.uniform(0, 1, 300), g.uniform(0, 2 * np.pi, 300)
    M = medir.Massa.__new__(medir.Massa)
    M.P, M.dono, M.area, M._guarda = np.stack([.2 * np.cos(a), .2 * np.sin(a), z], 1), np.where(z < .5, 0, 1), np.ones(300), {}
    M.O, M.w = np.tile([0, 1, 0, 0], (300, 1)), np.stack([1 - z, z, 0 * z, 0 * z], 1)
    E = N(inv=np.stack([np.eye(4), np.linalg.inv(np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 1.], [0, 0, 0, 1]]))]), pai=np.array([-1, 0]))
    W = np.tile(np.eye(4), (2, 2, 1, 1))
    W[0, 1, 2, 3], W[1, 1, 2, 3] = 1., 1.36
    Q = M.pele(E, W, np.arange(300))
    Q = Q - Q.mean(1, keepdims=True)
    V = np.sqrt(np.linalg.det(np.einsum('nqa,nqb->nab', Q, Q) / 300))
    assert perto(V[1] / V[0], 1.36, .02), V

def teste_espectro():
    t = np.arange(121) / 30
    f, f95 = medir._espectro(np.sin(2 * np.pi * 2 * t)[:, None, None] * [[[5., 0, 0]]], 30, True)
    assert perto(f, 2, .01) and f95 <= 2.3

def teste_massa():
    """Casca de um cubo presa a um osso: o centro de massa é o centro do cubo e anda com o osso"""
    q = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], float) * 100
    F = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
    v = np.zeros(8, fm.VERTICE[52])
    v['p'], v['w'][:, 0] = q, 1
    E = NS(infl=np.array([0]), inv=np.eye(4)[None], bind=np.eye(4)[None], __len__=None)
    class Falso(NS):
        def __len__(self):
            return 1
    E = Falso(infl=np.array([0]), inv=np.eye(4)[None], bind=np.eye(4)[None])
    m = medir.Massa(E, dict(v=v, idx=F.ravel().astype('<u2'), subs=[('a', 0, 8, 0, 36)]))
    W = np.tile(np.eye(4), (2, 1, 1, 1))
    W[1, 0, :3, 3] = [0, 0, 2]
    c = m.centro(W)
    assert np.allclose(c[0], [-.5, -.5, .5]) and np.allclose(c[1] - c[0], [0, 0, 2]), c

def teste_penetra():
    f = medir._fundo(np.array([[0, .1, .5], [0, 1, .5], [0, 0, 1.3]]), np.zeros(3), np.array([0, 0, 1.]), .25)
    assert np.allclose(f, [.15, -.75, -.05])

def teste_mistura():
    """SLERP anda ângulo igual por peso; NLERP coincide nas pontas e no meio e erra entre elas; peso por junta e cascata seguem a definição"""
    from forja.base import trocas as t
    from forja.estudo import entre
    a, b = np.array([[0, 0, 0, 1.]]), np.array([[np.sin(np.radians(60)), 0, 0, np.cos(np.radians(60))]])      # 120°
    u = np.linspace(0, 1, 13)
    q = t.slerp(np.repeat(a, 13, 0), np.repeat(b, 13, 0), u)
    assert np.allclose(entre(q, a), 120 * u, atol=1e-4)
    assert np.allclose(t.slerp(a, -b, np.array([.5])), t.slerp(a, b, np.array([.5])), atol=1e-9)                # caminho curto
    e = entre(q, t.nlerp(np.repeat(a, 13, 0), np.repeat(b, 13, 0), u))
    assert e[[0, 6, 12]].max() < 1e-4 and 2 < e.max() < 2.5, e.max()          # 2,2° em 120°
    T = lambda x: (np.full((5, 2, 3), x), np.tile(a, (5, 2, 1)), np.ones((5, 2, 3)))
    w = np.stack([np.linspace(0, 1, 5), np.zeros(5)], 1)
    assert np.allclose(t.misturar(T(0.), T(10.), w)[0][:, :, 0], w * 10)                                       # a junta 2 não se mexe: máscara 0
    c = t.cascata(np.array([0, .5, 1.]), np.array([.4, 1.]), .4)
    assert np.allclose(c, [[0, 0], [1, 0], [1, 1]])
    R = np.stack([t.slerp(a, b, np.array([x])) for x in t.CURVAS['smoothstep'](np.linspace(0, 1, 21))])
    assert np.allclose(np.array(t.progresso(R))[:, 0], t.CURVAS['smoothstep'](np.linspace(0, 1, 21)), atol=1e-3)

def teste_progresso_para_o_lado_errado():
    """Junta que vai 40° para o lado errado e termina em +10°: desvio não conta como chegada, por nenhuma das duas contas; e quem passa do ponto passa só no eixo"""
    from forja.base import trocas as t
    g = np.r_[np.linspace(0, -40, 13), np.linspace(-40, 10, 13)[1:]]
    q = lambda g, e=(1, 0, 0): np.c_[np.sin(np.radians(g) / 2)[:, None] * np.array(e), np.cos(np.radians(g) / 2)][:, None]
    falta, eixo = t.progresso(q(g))
    assert falta[0].min() < -3.9 and eixo[0].min() < -3.9 and np.argmax(falta[0] >= .5) >= 22 and np.argmax(eixo[0] >= .5) >= 22
    f, e = t.progresso(q(np.r_[np.linspace(0, 60, 9), np.linspace(60, 40, 5)[1:]]))
    assert f[0].max() < 1.001 and abs(e[0].max() - 1.5) < 1e-3
    f, e = t.progresso(q(np.linspace(0, -260, 25)))                                # chega a +100° dando a volta: não termina em 1, e `_passagem` deixa "no eixo" vazio
    assert abs(f[0, -1] - 1) < 1e-6 and abs(e[0, -1] - 1) > 1

def teste_locomocao():
    """A lista escrita à mão só tem campeão que existe, cada um uma vez, e está no banco"""
    from forja.base import banco, catalogo
    L = [x for v in catalogo.LOCOMOCAO.values() for x in v.split()]
    tem = {r['ch']: r['locomocao'] for r in banco.consultar("SELECT ch, locomocao FROM campeoes WHERE papel='campeao'")}
    assert len(L) == len(set(L)) and set(L) <= set(tem) and all(tem.values()) and sum(v != 'dois pés' for v in tem.values()) == len(L)

def _boneco(agacha=0., topo=1.6):
    """perna de 40 + 40 cm, coluna de 50, pescoço de 20; `agacha` dobra o joelho e a coluna sem mudar osso nenhum"""
    from types import SimpleNamespace as N
    s, c = np.sin(agacha), np.cos(agacha)
    p = np.array([[0, 0, .8 * c], [0, .5 * s, .8 * c + .5 * c], [0, .5 * s, .8 * c + .5 * c + .2], [0, 0, .8 * c], [0, -.4 * s, .4 * c], [0, 0, 0.]])
    b = np.tile(np.eye(4), (6, 1, 1))
    b[:, :3, 3] = p
    return N(bind=b, pai=np.array([-1, 0, 1, 0, 3, 4])), dict(quadril=0, peito=1, cabeca=2, coxa_l=3, joelho_l=4, pe_l=5), N(P=np.c_[np.zeros((100, 2)), np.linspace(0, topo, 100)], area=np.ones(100), dono=np.full(100, 2))

def teste_altura_nao_muda_com_chapeu():
    """Mesmo esqueleto, malha com chapéu enorme: sem a régua do campeão a altura pula; com ela, não"""
    from forja.base import medir
    E, C, m = _boneco()
    chapeu = _boneco(topo=4.)[2]
    assert abs(medir.altura(E, C, m) - 1.5) < 1e-9 and medir.altura(E, C, chapeu) > 3
    for bipede in (True, False):
        assert abs(medir.altura(E, C, chapeu, medir.regua(E, C, m, bipede)) - 1.5) < 1e-9
    E.pai, E.bind = np.r_[E.pai, 2], np.concatenate([E.bind, E.bind[[2]]])          # na própria skin padrão: arma em osso filho da cabeça, como o lança-foguetes do Heimerdinger
    arma = _boneco(topo=1.6)[2]
    arma.dono[50:], arma.P[50:, 2] = 6, 4
    assert medir.regua(E, C, arma, True)[1] == 1

def teste_altura_nao_depende_do_nome_da_bacia():
    """Esqueleto antigo em que o osso achado como "quadril" é a cintura, acima de onde as coxas nascem"""
    from forja.base import medir
    E, C, m = _boneco()
    C['quadril'] = 1
    assert abs(medir.ossos(E, C) - 1.5) < 1e-9

def teste_altura_nao_muda_com_a_pose():
    """Os mesmos ossos agachados em repouso: a altura em pé encolhe, a régua de quem anda com dois pés não, seja qual for a skin padrão"""
    from forja.base import medir
    E, C, m = _boneco()
    A, _, ma = _boneco(1.)
    assert medir.pe_a_cabeca(A, C) < 1. and abs(medir.ossos(A, C) - 1.5) < 1e-9
    for x, y in ((E, m), (A, ma)):
        g = medir.regua(x, C, y, True)
        assert abs(medir.altura(E, C, m, g) - medir.altura(A, C, ma, g)) < 1e-9 and abs(medir.altura(E, C, m, g) - 1.5) < 1e-9

def teste_delta_theta():
    from forja.base import direcao as d
    assert np.allclose(d.delta([1, 0], [0, 1]), 90) and np.allclose(d.delta([0, 1], [1, 0]), -90)
    a = np.radians(np.array([170., -170, 10, -10]))
    b = np.radians(np.array([-170., 170, -10, 180]))
    v = lambda x: np.stack([np.cos(x), np.sin(x)], -1)
    assert np.allclose(d.delta(v(a), v(b)), [20, -20, -20, -170])                 # passa pelo corte de 180° pelo lado curto
    assert d.vizinhos([-90, 0, 90], 30) == (0, 90, 1 / 3) and d.vizinhos([-90, 0, 90], 200)[2] == 0
    from forja.esqueleto import rot
    G = np.tile(np.eye(4), (5, 1, 1, 1))
    W = G.copy()
    W[:, 0, :3, :3] = rot((0, 0, 1), -np.array([0, 10., 20, 30, 40]))              # gira para a direita dele
    class F(NS):
        def __len__(self):
            return 1
    m = dict(E=F(nomes=['Head'], bind=np.eye(4)[None]), C={'cabeca': 0}, cad=[], alt=1.)
    y = d.resposta(m, W, G)['cabeca']
    assert np.allclose(y[0], [0, 10, 20, 30, 40]) and np.allclose(y[1], 0) and np.allclose(y[2], 0)
    W[:, 0, :3, :3] = rot((1, 0, 0), np.array([0, 5., 10, 15, 20]))                # topo para -Y: para a frente
    assert np.allclose(d.resposta(m, W, G)['cabeca'][2], [0, 5, 10, 15, 20])

def _sem_cliente():
    from forja import projeto
    from forja.base import BANCO
    if not BANCO.is_file():
        return 'sem catálogo'
    try:
        projeto.pasta_do_jogo()
    except SystemExit:
        return 'sem os WAD do jogo instalado'

def teste_viradas_dos_dois_lados():
    """O clipe central também gira. Os dois lados precisam descontar esse movimento."""
    import tempfile
    from unittest.mock import patch
    from forja import estudo
    from forja.base import direcao
    from forja.base.trocas import Graf
    from forja.decisao import exemplo
    from forja.esqueleto import Esqueleto, quat, rot
    from testes.teste_cena_validacao import _bin, _clipe
    pares = [(-90, 'esquerda'), (0, 'centro'), (90, 'direita')]
    with tempfile.TemporaryDirectory() as t:
        p = exemplo.criar(Path(t) / 'arraia') / 'original'
        E = Esqueleto(p / 'corpo.skl')
        cabeca = E.id('Head')
        T, R, S = (np.tile(x, (7, 1, 1)) for x in E.sk.locais())
        arquivos, clipes, finais = {}, {}, {}
        for angulo, nome in pares:
            folha = nome + '_base'
            caminho = f'anim/{folha}.anm'
            R[:, cabeca] = quat(rot((0, 1, 0), np.linspace(0, 10 + angulo, len(R))))
            fm.gravar_anm(p / caminho, T, R, S, E.sk)
            arquivos[caminho] = (p / caminho).read_bytes()
            finais[angulo] = fm.ler_anm(arquivos[caminho], E.sk)[1][-1, cabeca]
            clipes[nome] = _clipe(filhos=[folha])
            clipes[folha] = _clipe(caminho, tick=1/30)
        mapa = fm.nu.Campo(fm.H('mClipDataMap'), 134, [(fm.H(n), c) for n, c in clipes.items()], chave=17, item=130)
        arquivos['grafo.bin'] = _bin([fm.Entrada(1, fm.H('AnimationGraphData'), [mapa])]).bytes()
        wad = p / 'arraia.wad.client'
        wad.write_bytes(fm.montar_wad(arquivos))
        w = fm.Wad(wad)
        with patch.object(estudo, 'nomes_bin', return_value={fm.H(n): n for n in clipes}), patch.object(estudo, 'nomes_anm', return_value={}):
            g = Graf.do_bin('arraia/0', fm.Bin(w.ler('grafo.bin')).entradas)
        m = dict(E=E, C={'cabeca': cabeca}, cad=[], alt=1.)
        clipe = dict(pares=json.dumps(pares), motor='LookAtSpellTargetAngle', categoria='magia')
        cache = {}
        r = direcao._clipe(m, w, g, 'olhar', clipe, cache)
        assert set(cache) == {f'{fm.hash_caminho(c):016x}' for c in arquivos if c.endswith('.anm')}, list(cache)
    assert sorted(x['valor'] for x in r) == [-90, 90]
    # O ANM quantiza a rotação. A distância entre os quatérnios gravados independe do cálculo de giro de direcao.
    for x in r:
        a, b = finais[0], finais[x['valor']]
        arco = 2 * np.degrees(np.arccos(abs(a @ b) / (np.linalg.norm(a) * np.linalg.norm(b))))
        assert x['ref'] == 0 and round(arco, 1) == 90 and perto(x['pico'], arco, .001), (x, arco)

def teste_viradas_de_camille():
    """A Camille grava -90, 0 e 90: os dois lados têm de aparecer, cada um contra o clipe do zero"""
    if motivo := _sem_cliente():
        return motivo
    from forja.base import direcao
    g = banco.consultar("SELECT s.grafo g, s.skl, c.clipe FROM clipes c JOIN skins s ON s.grafo=c.grafo WHERE s.ch='camille' AND s.skin=0 AND c.motor LIKE 'LookAtSpellTargetAngle%' LIMIT 1")
    if not g:
        return 'sem catálogo'
    from forja import estudo as es, formatos as fm
    from forja.base import extrair as ex
    from forja.base.trocas import Graf
    w = fm.Wad(str(es.campeoes()['camille']))
    G = Graf(g[0]['g'])
    r = direcao._clipe(ex.abrir_modelo(w, 'camille', 0, g[0]['skl'], None), w, G, g[0]['clipe'], G.C[g[0]['clipe']], {})
    gravados = {float(v) for v, _ in json.loads(G.C[g[0]['clipe']]['pares']) if 5 <= abs(v)}
    assert {x['valor'] for x in r} == gravados, ({x['valor'] for x in r}, gravados)

def teste_categorias_no_resumo():
    """Nenhuma categoria com 20 clipes ou mais some do resumo (o ataque já sumiu: `HAVING n` lia a coluna de quadros)"""
    p = Path(__file__).resolve().parents[1] / 'base/dados/estatistica.json'
    if not p.exists():
        return 'sem estatística'
    c = {r['categoria'] for r in banco.consultar("SELECT m.categoria FROM medidas m JOIN campeoes k ON k.ch=m.ch WHERE m.aditivo=0 AND m.n>=6 AND m.corpo_ok=1 AND k.papel='campeao' GROUP BY 1 HAVING COUNT(*)>=20")}
    assert c <= set(json.loads(p.read_text())['categorias']), c - set(json.loads(p.read_text())['categorias'])

def teste_dicionario():
    """Toda coluna gravada tem verbete, e nenhum verbete ficou órfão"""
    from forja.base import BANCO, banco
    a, b = dicionario.gravar()
    assert a >= 90
    if BANCO.exists():
        for t, onde in (('medidas', dicionario.MEDIDAS), ('cadeias', dicionario.CADEIAS)):
            cols = [r['name'] for r in banco.consultar(f"SELECT name FROM pragma_table_info('{t}')")]
            assert not dicionario.falta(cols, onde), dicionario.falta(cols, onde)

def _banco_de_prova(ch, pasta):
    """Cópia pequena do banco, só com um campeão, para mexer sem tocar no de verdade"""
    from forja.base import BANCO
    c = sqlite3.connect(f"file:{pasta / 'p.sqlite'}", uri=True)
    c.execute(f"ATTACH 'file:{BANCO}?mode=ro' AS v")
    for t, onde in (('campeoes', 'ch=?'), ('skins', 'ch=? AND skin=0'), ('clipes', "grafo=?||'/0'"), ('trilhas', "grafo=?||'/0'"), ('anms', 'ch=?')):
        c.execute(f'CREATE TABLE {t} AS SELECT * FROM v.{t} WHERE {onde}', (ch,))
    c.commit()
    c.close()
    return pasta / 'p.sqlite'

def _wad_de_prova(pasta):
    """Doze ANMs distintos, com o SKL e a malha da arraia. A extração lê um WAD de verdade."""
    from contextlib import closing
    from forja.decisao import exemplo
    p = exemplo.criar(pasta / 'arraia') / 'original'
    arquivos = {nome: (p / nome).read_bytes() for nome in ('corpo.skl', 'corpo.skn')}
    h = lambda nome: f'{fm.hash_caminho(nome):016x}'
    sk = fm.ler_skl(p / 'corpo.skl')
    T, R, S, fps, _ = fm.ler_anm(p / 'anim/run.anm', sk)
    with closing(banco.abrir()) as c, c:
        c.executescript("""
            CREATE TABLE campeoes(ch, wad, papel, locomocao);
            INSERT INTO campeoes VALUES ('arraia', 'arraia', 'campeao', 'voa');
            CREATE TABLE skins(ch, skin, grafo, skl, skn, chroma);
            CREATE TABLE trilhas(grafo, trilha, modo);
            CREATE TABLE clipes(grafo, clipe, anm, categoria, tique, trilha);
            CREATE TABLE anms(ch, anm, conteudo, pasta);
        """)
        c.execute("INSERT INTO skins VALUES ('arraia', 0, 'arraia/0', ?, ?, 0)", (h('corpo.skl'), h('corpo.skn')))
        for i in range(12):
            nome = f'anim/run{i}.anm'
            n = 24 + i
            fm.gravar_anm(p / nome, T[:n], R[:n], S[:n], sk, fps)
            arquivos[nome] = (p / nome).read_bytes()
            c.execute("INSERT INTO clipes VALUES ('arraia/0', ?, ?, 'corre', 1./30, 0)", (f'Run{i}', h(nome)))
            c.execute("INSERT INTO anms VALUES ('arraia', ?, ?, 'base')", (h(nome), f'clipe{i}'))
    wad = pasta / 'arraia.wad.client'
    wad.write_bytes(fm.montar_wad(arquivos))
    return wad

def _com_banco_de_prova(f, ch='annie'):
    import tempfile
    from unittest.mock import patch
    from forja.base import extrair as ex
    sem_cliente = _sem_cliente()
    with tempfile.TemporaryDirectory() as d:
        raiz = Path(d)
        db = raiz / 'p.sqlite' if sem_cliente else _banco_de_prova(ch, raiz)
        with patch.object(banco, 'BANCO', db), patch.object(ex, 'PASTA', raiz / 'ossos'), patch.object(ex, '_REGUA', {}):
            if sem_cliente:
                with patch.object(ex.es, 'campeoes', return_value={'arraia': _wad_de_prova(raiz)}):
                    return f(banco, ex)
            return f(banco, ex)

def teste_retoma():
    """Parou no meio: a volta só pede o que falta, e o total fecha"""
    def f(banco, ex):
        L = ex.tarefas()
        todos = {k for x in L for k, *_ in x[-1]}
        assert len(todos) > 10
        g = L[0]
        ex._grupo(*g[:-1], g[-1][:4])                                             # só quatro clipes e cai
        falta = {k for x in ex.tarefas() for k, *_ in x[-1]}
        assert todos - falta == {x[0] for x in g[-1][:4]}, (len(todos), len(falta))
        ex._grupo(*g[:-1], g[-1][4:8])
        assert len({k for x in ex.tarefas() for k, *_ in x[-1]}) == len(todos) - 8
        z = np.load(next(ex.PASTA.glob('*.npz')))
        assert len(z['clipes']) == len(z['dados']) == 8 and not list(ex.PASTA.glob('*.parcial'))
    return _com_banco_de_prova(f)

def teste_sem_repetir():
    """Rodar duas vezes dá o mesmo banco, linha por linha"""
    def f(banco, ex):
        g = ex.tarefas()[0]
        foto = lambda: {t: banco.consultar(f'SELECT * FROM {t} ORDER BY conteudo') for t in ('medidas', 'cadeias', 'extracoes') if banco.consultar('SELECT 1 FROM sqlite_master WHERE name=?', t)}
        ex._grupo(*g[:-1], g[-1][:5])
        a = foto()
        ex._grupo(*g[:-1], g[-1][:5])
        assert foto() == a and len(a['medidas']) == 5
    return _com_banco_de_prova(f, 'ahri')

def teste_relatorio():
    """Posição entre campeões é monótona e fecha nas pontas; pesos somam a mistura inteira; a página carrega os dados"""
    import tempfile
    from forja.base import BANCO, BASE, relatorio as r
    p = [1, 2, 3, 5, 8, 13, 21]
    v = [r._posto(x, p) for x in (-50, 1, 2, 5, 6, 21, 500)]
    assert v == sorted(v) and v[1] == 5 and v[3] == 50 and v[5] == 95 and 0 <= v[0] < 5 and 95 < v[-1] <= 100, v
    if not BANCO.exists():
        return 'sem catálogo'
    from forja.projeto import hashes
    if not hashes(baixar=False).is_file():
        return 'sem dicionário hashes.game.txt'
    with tempfile.TemporaryDirectory() as d:
        q, x = r.gravar('annie', ['Run', 'Idle1'], saida=Path(d) / 'a.html', pares=[('Idle1', 'Run')])
        assert [c['categoria'] for c in x['clipes']] == ['corre', 'parado']
        for t in x['trocas']:
            assert t['peso_do_novo'][0] == 0 and t['peso_do_novo'][-1] == 1 and all(y[-1] < 1 for y in t['falta_para_a_pose'].values())
        n = len(x['clipes'][0]['curvas']['ms'])
        assert all(len(y) == n for y in (*x['clipes'][0]['curvas']['velocidade'].values(), *x['clipes'][0]['curvas']['calor']['graus_por_s']))
        h = q.read_text()
        assert '/*DADOS*/null' not in h and json.loads(q.with_suffix('.json').read_text())['campeao'] == 'annie' and BASE.exists()

def teste_alinhamento():
    """DTW: só o ritmo conta como ritmo. Pose deslocada, gesto maior e o mesmo clipe mais lento não são desencontro"""
    from forja.base import relatorio as r
    t = np.linspace(0, 1, 60)
    faz = lambda u, sobe=0., vezes=1., s=1.: dict(ms=(t * 1000 * s).tolist(), caminho=dict(mao_r=(vezes * np.stack([30 * np.sin(3 * u), 0 * u, 50 * u + sobe], 1)).tolist()))
    tarde = r.alinhar(faz(t ** 2), faz(t))
    assert tarde['e_tempo_pct'] > 80 and tarde['maior_desvio_pct'] > 15 and tarde['desvio_medio_pct'] > 8, tarde      # t² chega depois
    for x in (faz(t, 10.), faz(t, 0., 1.4), faz(t)):
        y = r.alinhar(x, faz(t))
        assert y['e_tempo_pct'] <= 3 and y['desvio_medio_pct'] < 1.5, y
    y = r.alinhar(faz(t, s=1.5), faz(t))
    assert y['duracao_ms'] == [1500, 1000] and y['e_tempo_pct'] <= 3

def teste_grupos_naturais():
    """Separa duas nuvens que existem, não inventa grupo numa nuvem só, e o Rand ajustado dá 1 na mesma divisão e perto de 0 no acaso"""
    from forja.base import estatistica as e
    g = np.random.default_rng(1)
    A, B = np.r_[g.normal(size=(50, 4)), g.normal(size=(50, 4)) + 6], g.normal(size=(100, 8))
    r, certo = e._kmeans(A, 2, g), np.repeat([0, 1], 50)
    assert e.rand_ajustado(r, certo) == 1 and e.silhueta(A, r) > .7
    assert e.silhueta(B, e._kmeans(B, 3, g)) < .25 and abs(e.rand_ajustado(g.integers(0, 2, 2000), g.integers(0, 2, 2000))) < .02

def teste_malha_por_submesh():
    """SKN 4.1 com índices locais e duas paletas diferentes para os mesmos índices de osso."""
    import struct
    import tempfile
    subs = [('a', 0, 3, 0, 3), ('b', 3, 3, 3, 3)]
    cab = struct.pack('<IHHI', 0x112233, 4, 1, len(subs))
    cab += b''.join(struct.pack('<64s4I', nome.encode(), *faixa) for nome, *faixa in subs)
    indices = struct.pack('<6H', 0, 1, 2, 2, 0, 1)
    v = np.zeros(6, fm.VERTICE[52])
    v['p'] = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (0, 1, 1)]
    v['b'] = [[0, 1, 0, 1], [1, 0, 1, 0], [1, 1, 0, 0]] * 2
    v['w'] = [.4, .3, .2, .1]
    # O bit alto identifica a última paleta. A segunda precisa de mais de oito bits por influência.
    paletas = struct.pack('<BBHHBBHH', 0, 2, 7, 42, 0x81, 2, 300, 517)
    for flags in (2, 3):
        extra = struct.pack('<H', len(paletas)) + paletas if flags == 3 else b''
        dados = cab + struct.pack('<5I40x', flags, 6, 6, 52, 0) + extra + indices + v.tobytes() + bytes(12)
        d = fm.ler_skn(dados)
        assert d['flags'] == flags and d['subs'] == subs
        assert d['idx'].tolist() == [0, 1, 2, 5, 3, 4], (flags, d['idx'])
        assert np.array_equal(d['v']['w'], v['w']) and np.array_equal(d['v']['p'], v['p'])
        if flags == 3:
            esperado = [[7, 42, 7, 42], [42, 7, 42, 7], [42, 42, 7, 7],
                        [300, 517, 300, 517], [517, 300, 517, 300], [517, 517, 300, 300]]
            assert d['v']['b'].tolist() == esperado, d['v']['b']
        else:
            assert np.array_equal(d['v']['b'], v['b'])
            with tempfile.TemporaryDirectory() as t:
                arq = Path(t) / 'duas.skn'
                fm.gravar_skn(arq, subs, d['idx'], d['v'], flags)
                assert fm.nu.skn_ler(arq.read_bytes())[4] == indices

def teste_malha_por_submesh_real():
    """SKN novo: triângulo contado a partir da submesh e paleta de ossos por submesh (56 malhas da Riot saíam embaralhadas); grava de volta igual"""
    import tempfile
    from forja import estudo as es, formatos as fm
    from forja.base import banco
    from forja.esqueleto import Esqueleto
    if motivo := _sem_cliente():
        return motivo
    for ch, skin, flags in (('tristana', 79, 2), ('janna', 67, 3), ('ahri', 0, 0)):
        k = banco.consultar('SELECT s.skn, s.skl, k.wad FROM skins s JOIN campeoes k ON k.ch=s.ch WHERE s.ch=? AND s.skin=?', ch, skin)[0]
        w = fm.Wad(str(es.campeoes()[k['wad']]))
        d, E = fm.ler_skn(w.ler(int(k['skn'], 16))), Esqueleto(w.ler(int(k['skl'], 16)))
        assert d['flags'] == flags and d['v']['b'].max() < len(E.infl)
        for nome, v0, nv, i0, ni in d['subs']:
            q = d['idx'][i0:i0 + ni].astype(int)
            assert ni == 0 or (q.min() >= v0 and q.max() < v0 + nv), (ch, nome)
        if flags & 1:
            assert d['v']['b'].dtype == np.uint16, (ch, 'influências da paleta ainda em 8 bits')
        else:
            with tempfile.TemporaryDirectory() as t:
                p = Path(t) / 'a.skn'
                fm.gravar_skn(p, d['subs'], d['idx'], d['v'], d['flags'], d['tipo'], d['cauda'])
                r = fm.ler_skn(p)
                assert (r['idx'] == d['idx']).all() and r['v'].tobytes() == d['v'].tobytes()

def teste_mola_reconhecida():
    """Controle positivo da lei da mola: uma mola de verdade (2 Hz), partindo do repouso, é reconhecida; ruído sem relação com o corpo, não. O caso é favorável de propósito: em cadeia 3D que já começa em movimento a auditoria mostrou que a conta quase nunca reconhece."""
    from forja.estudo import Lei
    g = np.random.default_rng(1)
    def lei(liga):
        l = Lei()
        for k in range(8):
            u = np.apply_along_axis(np.convolve, 0, g.normal(size=(90, 3)), np.hanning(9), 'same') * 30
            x = v = np.zeros(3)
            y, w = [], 2 * np.pi * 2
            for i in range(90 * 20):
                v = v + (u[i // 20] - w * w * x - 2 * .25 * w * v) / 600
                x = x + v / 600
                if i % 20 == 19:
                    y.append(x)
            y = np.array(y) if liga else np.apply_along_axis(np.convolve, 0, g.normal(size=(90, 3)), np.hanning(9), 'same')
            l.soma(np.c_[u, g.normal(size=(90, 3))], np.stack([y * .5, y], 1), False, 30., k)
        return l.ajuste()[1]
    a, b = lei(True), lei(False)
    assert a['explica'] > .85 and 1.3 <= a['hz'] <= 2.5, a
    assert b['explica'] < .15, b

def teste_instrucoes_apontam_para_o_que_existe():
    """AGENTS.md e skills: cabeçalho que os agentes leem, tabela igual às pastas, comandos e caminhos citados existem"""
    import re, subprocess, tomllib
    raiz = Path(__file__).resolve().parents[1]
    agents = (raiz / 'AGENTS.md').read_text()
    pastas = sorted((raiz / '.agents/skills').glob('*/SKILL.md'))
    nomes = {f.parent.name for f in pastas}
    assert nomes == set(re.findall(r'\| `([a-z-]+)` \|', agents)), 'a tabela do AGENTS.md não bate com .agents/skills'
    for f in pastas:
        c = re.match(r'---\nname: ([a-z-]+)\ndescription: "([^"\n]+)"\n---\n', f.read_text())
        assert c and c[1] == f.parent.name and len(c[2]) <= 1024, f'cabeçalho inválido: {f}'
    cli = set(re.findall(r"cmd\('([a-z_]+)'", (raiz / 'forja/cli.py').read_text()))
    # base, estudo etc. entram na lista por outro caminho: pergunta ao próprio f
    ajuda = subprocess.run([str(raiz / 'f'), '--help'], capture_output=True, text=True).stdout
    assert 'iniciar' in ajuda and 'Outros' not in ajuda, 'comando novo entra num grupo de `cli.GRUPOS`'
    for f in [raiz / 'AGENTS.md', raiz / 'docs/COMANDOS.md', *(raiz / '.agents/skills').rglob('*.md')]:
        t = f.read_text()
        for x in set(re.findall(r'\./f ([a-z_]+)', t)):
            assert x in cli or re.search(rf'\b{x}\b', ajuda), f'{f.name} cita ./f {x}, que não existe'
        for x in set(re.findall(r'`((?:base|docs|forja|modelos|references|\.agents|\.claude)/[\w./-]+\.(?:md|py|json|toml))`', t)):
            assert (raiz / x).exists() or (f.parent / x).exists() or (f.parents[1] / x).exists(), f'{f} cita {x}, que não existe'
    critico = tomllib.loads((raiz / '.codex/agents/critico_de_skin.toml').read_text())['developer_instructions'].strip()
    assert critico == (raiz / '.claude/agents/critico-de-skin.md').read_text().split('---\n', 2)[2].strip(), 'o crítico do Codex e o do Claude divergem'

def teste_guias_na_ordem_que_funciona():
    """O passo a passo é o ciclo, na ordem. O AGENTS cabe numa página. Nenhum texto manda para investigar, validar, provas e portão, que não acharam defeito e comiam a sessão."""
    import re
    raiz = Path(__file__).resolve().parents[1]
    ler = lambda f: (raiz / f).read_text(encoding='utf8')
    ditos = lambda t: list(dict.fromkeys(a + b for a, b in re.findall(r'\./f ((?:estado )?[a-z]+)(?: NOME)?(?: ID)?( --conclui)?', t)))
    formais = {'investigar', 'validar', 'estado retomar', 'estado prova', 'estado cega', 'estado rodada', 'estado critica', 'estado pode'}
    passo = ler('docs/PASSO_A_PASSO.md')
    assert len(passo.splitlines()) <= 45
    ordem = ['iniciar', 'estado pedido', 'extrair', 'inspecionar', 'folha', 'estilo', 'ver', 'ficha', 'inventario', 'vfx', 'construir', 'empacotar', 'video']
    assert ditos(passo) == ordem, ditos(passo)
    guia = ler('AGENTS.md')
    assert len(guia.split()) <= 650
    for f in [raiz / 'AGENTS.md', raiz / 'README.md', *(raiz / 'docs').glob('*.md'), *(raiz / '.agents/skills').glob('*/SKILL.md')]:
        assert not formais & set(ditos(f.read_text(encoding='utf8'))), f'{f} manda para a entrega formal, que saiu'
    cli = set(re.findall(r"cmd\('([a-z_]+)'", (raiz / 'forja/cli.py').read_text(encoding='utf8')))
    for f in [*(raiz / '.agents/skills').rglob('*.md'), *(raiz / 'docs').glob('*.md'), *(raiz / 'modelos').rglob('*.md')]:
        for x in re.findall(r'-m forja\.(?:base\.)?(\w+)', f.read_text(encoding='utf8')):
            assert x not in cli, f'{f.name} manda rodar o módulo {x}, e existe ./f {x}'

def teste_sem_a_base_o_erro_traz_o_comando():
    """Sem o banco, a leitura tentava baixar 455 MB de um endereço que não existe mais, e mandava medir o jogo inteiro. Ele está em base/metricas."""
    from unittest.mock import patch
    with patch.object(banco, 'BANCO', Path('/nada/lol.sqlite')):
        try:
            banco.abrir(False)
        except banco.SemBanco as e:
            assert './f base restaurar' in str(e)
        else:
            raise AssertionError('abriu um banco que não existe')

def teste_diagnostico_da_instalacao():
    """Instalar antes do jogo é possível. O diagnóstico normal continua exigindo LoL e Blender."""
    import contextlib, io
    from unittest.mock import patch
    from forja import cli

    def roda(instalacao):
        with contextlib.redirect_stdout(io.StringIO()) as tela:
            try:
                cli.diagnostico(NS(instalacao=instalacao))
            except SystemExit as e:
                return e.code, tela.getvalue()
        raise AssertionError('diagnóstico sem código de saída')

    with patch.object(cli.pj, 'pasta_do_jogo', side_effect=SystemExit('sem cliente')), \
            patch.object(cli.pj, 'blender', side_effect=SystemExit('sem render')):
        codigo, aviso = roda(True)
        assert codigo == 0 and 'FALTA: sem cliente' in aviso and 'FALTA: sem render' in aviso
        assert roda(False)[0] == 1
        with patch.dict(sys.modules, {'forja.forja_nucleo': None}):
            assert roda(True)[0] == 1

def teste_testar_so_o_pedido():
    """`./f testar MODULO:trecho`: pedido que não acha prova nenhuma não pode sair verde, e prova pulada não conta como certa."""
    import contextlib, io
    from forja import cli
    with contextlib.redirect_stdout(io.StringIO()) as t:
        cli.testar(NS(modulo=['base:alinhamento']))
    assert t.getvalue().split() == ['ok', 'base:', 'alinhamento'], t.getvalue()
    for x in ('nada_disso', 'base:nada_disso'):
        try:
            cli.testar(NS(modulo=[x]))
        except SystemExit as e:
            assert 'nada_disso' in str(e)
        else:
            raise AssertionError(x)

    def sem_jogo():
        raise unittest.SkipTest('sem o jogo')
    with contextlib.redirect_stdout(io.StringIO()):
        assert uma('x', sem_jogo) == uma('x', lambda: 'sem o jogo') == 'pulado: sem o jogo' and uma('x', lambda: None) == 'ok'

def uma(n, f):
    """Roda uma prova e escreve a linha. Uma prova reprovada não esconde as outras."""
    try:
        x = f()
        r = f'pulado: {x}' if isinstance(x, str) else 'ok'
    except unittest.SkipTest as e:
        r = f'pulado: {e}'
    except (Exception, SystemExit) as e:                                         # noqa: BLE001
        from forja.base import BANCO, banco
        # clone novo: o banco (470 MB) não vai no repositório, refaz com `./f base tudo`
        r = 'pulado: sem banco' if isinstance(e, (sqlite3.OperationalError, banco.SemBanco)) and not BANCO.exists() else f'REPROVADO: {type(e).__name__} {str(e)[:300]}'
    print(f"{r.split(':')[0]:9s}", n.replace('_', ' '), '' if r == 'ok' else r.split(': ', 1)[1])
    return r

def main(so=()):
    return sum(uma(n[6:], f).startswith('REPROVADO') for n, f in list(globals().items()) if n.startswith('teste_') and (not so or any(x in n for x in so)))

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
