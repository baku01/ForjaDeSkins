"""A sombra é o mesmo simbionte: cada clipe dela sai do clipe NOVO do corpo (roda depois da etapa 03).

Também acerta o grafo dela: o que tocava arquivo da base passa a tocar os nossos, e a sombra intrusa da provocação e da piada some.
"""
import importlib
import sys
import numpy as np
from comum import P
from direcao import VOLTAS
from forja import formatos as fm, grafo
from forja.animacao import curva
from forja.esqueleto import Esqueleto, em_torno, mover, orto, rot, suavizar
from forja.projeto import pasta_do_jogo

S = Esqueleto(P.novo(P.rel('sombra', 'skl')))
M = Esqueleto(P.novo(P.rel('principal', 'skl')))
PASTA = P.rel('sombra', 'animacoes')
# clipe da sombra -> clipe do corpo de onde sai
DE = dict(idle1_sh='idle1', run='run', run_in='run_in', idle_enter_sh='idle_enter', spell1_sh='spell1_0', spell3_sh='spell3',
          spell4_dash='spell4_dash', laugh_sh='laugh', dance_sh='dance', dance_leadin_sh='dance_leadin', joke_sh='joke',
          joke_sh_windup='joke_windup', spinningshuriken_sh='spinningshuriken')
AO_LADO = {'dance_sh', 'dance_leadin_sh', 'joke_sh', 'joke_sh_windup'}   # a Riot põe a sombra em outro lugar, virada, às vezes saindo do chão
# ossos que no corpo viraram fenda e teia da casca (ou têm outro repouso): na sombra continuam sendo as peças dela
PROPRIOS = set(S.ids(r'_(CritA|CritB|WeaponD)_\d$')) | {i for i, n in enumerate(S.nomes) if n not in M.nomes or np.abs(S.bind[i] - M.bind[M.id(n)]).max() > 1e-3}
PAR = np.array([-1 if i in PROPRIOS else M.id(n) for i, n in enumerate(S.nomes)])
EFEITO = np.array([S.pai[i] < 0 and 'buffbone' in n.lower() for i, n in enumerate(S.nomes)])
# sombra intrusa: o servidor (que só conhece a skin padrão) a cria na provocação, na piada e na dança; {clipe: (arquivo da Riot que dá a duração, arquivo nosso)}
# RAW_Dance*: só a sequência 0x890ffcfe os usa, e é ela que o servidor pede no Ctrl+3. A sombra do W, quando ele dança, toca `Dance` e continua à vista
SOME = {'Taunt_SH': ('taunt_sh', 'some_taunt'), 'Joke_SH_Win': ('joke_sh_win', 'some_joke_win'), 'Joke_SH_Loss': ('joke_sh_loss', 'some_joke_loss'),
        'RAW_Dance_Leadin': ('dance_leadin_sh', 'some_dance_leadin'), 'RAW_Dance': ('dance_sh', 'some_dance')}
CHEGA = ('Spawn', 0x8ea9425a, 0x5040db8b, 'Idle1', 0xba9fda17)       # o que uma sombra recém-criada pode estar tocando quando o emote entra


def arquivo(curto):
    return f'{PASTA}/zed_skin13_{curto}.anm'


def reamostrar(T, R, S_, n):
    """Mesmo movimento em n quadros."""
    if len(T) == n:
        return T, R, S_
    x = np.linspace(0, len(T) - 1, n)
    i = np.minimum(x.astype(int), len(T) - 2)
    u = (x - i)[:, None, None]
    b = R[i + 1] * np.where((R[i] * R[i + 1]).sum(-1, keepdims=True) < 0, -1, 1)
    q = R[i] * (1 - u) + b * u
    return T[i] * (1 - u) + T[i + 1] * u, q / np.linalg.norm(q, axis=-1, keepdims=True), S_[i] * (1 - u) + S_[i + 1] * u


def levar(corpo, riot):
    """(T,R,S) do corpo -> esqueleto da sombra, pelo nome do osso. `riot`: clipe original da sombra (duração e peças só dela)."""
    n = len(riot[0])
    corpo = reamostrar(*corpo, n)
    T, R, E_ = (x.copy() for x in riot)
    q = (PAR >= 0) & ~EFEITO                                # de onde saem míssil e poça é a Riot que diz: na sombra não é o mesmo lugar do corpo
    for d, o in zip((T, R, E_), corpo):
        d[:, q] = o[:, PAR[q]]
    return T, R, E_


def amansar(R, ossos, sigma=2.):
    """Filtra no tempo as rotações (xyzw) desses ossos."""
    for i in ossos:
        q = R[:, i] * np.cumprod(np.r_[1, np.where((R[1:, i] * R[:-1, i]).sum(-1) < 0, -1, 1)])[:, None]
        q = suavizar(q, sigma)
        R[:, i] = q / np.linalg.norm(q, axis=1, keepdims=True)


def ao_lado(T, R, E_, riot, corpo_riot):
    """Põe a pose onde a Riot põe a sombra em relação ao Zed: deslocamento no chão, para onde olha e o quanto está enterrada."""
    n = len(T)
    a, b = S.fk(*riot), M.fk(*reamostrar(*corpo_riot, n))
    i, j = S.id('RootUpper'), M.id('RootUpper')
    D = orto(a[:, i] @ S.inv[i]) @ np.swapaxes(orto(b[:, j] @ M.inv[j]), 1, 2)
    giro = suavizar(np.degrees(np.unwrap(np.arctan2(D[:, 1, 0] - D[:, 0, 1], D[:, 0, 0] + D[:, 1, 1]))), 4)
    d = a[:, i, :3, 3] - b[:, j, :3, 3]
    d[:, 2] = np.minimum(0, d[:, 2] + .25)          # só o que é enterrar; agachar diferente não conta
    d = suavizar(d, 2)
    W = S.fk(T, R, E_)
    G = np.tile(np.eye(4), (n, 1, 1))
    G[:, :3, :3] = rot((0, 0, 1), giro)
    p = W[:, i, :3, 3]
    G[:, :3, 3] = p + d - np.einsum('nij,nj->ni', G[:, :3, :3], p)
    raizes = [k for k in range(len(S)) if S.pai[k] < 0]
    W[:, raizes] = G[:, None] @ W[:, raizes]
    return S.para_local(W, (T, R, E_), raizes)


def erguer(T, R, E_):
    """A sombra não aparece pronta: sai da poça em 8 quadros, as pontas dos tentáculos primeiro, torcendo, passa um pouco do lugar e assenta."""
    n = len(T)
    W = S.fk(T, R, E_)
    sobe = curva(n, [(0, -2.25), (1.5, -1.75), (4.5, -.62), (7, .07), (8.5, .09), (11, -.03), (13.5, 0), (n - 1, 0)])
    gira = curva(n, [(0, 150), (4.5, 42), (8, -5), (11, 0), (n - 1, 0)])
    raizes = [i for i in range(len(S)) if S.pai[i] < 0 and 'buffbone' not in S.nomes[i].lower()]          # os efeitos ficam no chão
    W[:, raizes] = (mover(np.outer(sobe, [0, 0, 1.])) @ em_torno(rot((0, 0, 1), gira), np.zeros(3)))[:, None] @ W[:, raizes]
    return S.para_local(W, (T, R, E_), raizes)


def entregar(T, R, E_, corpo):
    """Q: o míssil da sombra sai do meio dela, não 0,8 m à frente como o do corpo. O shuriken solto espera por ele perto da mão, em vez de fugir na frente."""
    W, t = S.fk(T, R, E_), np.arange(len(T), dtype=float)
    chao = S.fk(T, R, E_)[:, S.id('Buffbone_Glb_Ground_Loc'), :3, 3] - M.fk(*corpo)[:, M.id('Buffbone_Glb_Ground_Loc'), :3, 3]
    ossos = S.ids('^[LR]_Shuriken(_Offset)?$')
    for i in ossos:
        W[:, i, :3, 3] += .7 * chao[7:9].mean(0) * np.clip((t - 7.5) / 1.5, 0, 1)[:, None]
    return S.para_local(W, (T, R, E_), ossos)


def golpe_do_r(riot):
    """spell4_strike não existe no corpo: a mesma atuação da etapa 03 sobre o clipe dela, com o par de cima dando o bote junto."""
    A = importlib.import_module('03_animacao')
    E = A.E
    t, r, _ = E.sk.locais()
    n = len(riot[0])
    T, R, Sc = np.tile(t, (n, 1, 1)), np.tile(r, (n, 1, 1)), np.ones((n, len(E), 3))
    for k, nome in enumerate(S.nomes):
        if nome in E.nomes:
            for d, o in zip((T, R, Sc), riot):
                d[:, E.id(nome)] = o[:, k]
    curto = 'attack_r'            # nome de ataque: a 03 abre as garras no tempo da Riot e estala a ponta dos tentáculos
    falso, tmp = f'zed_skin13_{curto}', P.trabalho / 'sombra' / 'strike.anm'
    tmp.parent.mkdir(exist_ok=True)

    class Desvio(type(P)):
        def anims(self, modelo='principal'):
            return {**super().anims(modelo), falso: str(tmp)}

        def saida(self, rel):
            return tmp if rel == str(tmp) else super().saida(rel)
    ler, mostra, proj = A.ler, A.pele().m.mostra, A.P
    A.P = Desvio(P.pasta)
    A.ler = lambda nome, orig=True: (T, R, Sc, 30., None) if nome == falso else ler(nome, orig)
    A.pele().m.mostra = lambda c, q: mostra('bind', q)
    A.LEVE[curto] = .5
    A.ALVOS[curto] = A._dois('Tent_A', 2, 6, 11, 19, (.75, -1.6, .8), (1.3, .2, 2.9))
    try:
        A.um(falso)
        return fm.ler_anm(tmp, E.sk)[:3]
    finally:
        A.ler, A.P, A.pele().m.mostra = ler, proj, mostra


def clipes(quais):
    for nome, rel in P.anims('sombra').items():
        curto = nome.removeprefix('zed_skin13_')
        if quais and curto not in quais:
            continue
        T, R, E_, fps, _ = fm.ler_anm(P.orig(rel), S.sk)
        v = VOLTAS.get(DE.get(curto, ''), 1)
        if v > 1:
            T, R, E_ = (np.concatenate([y[:-1]] * (v - 1) + [y]) for y in (T, R, E_))
        riot = (T, R, E_)
        fecha = len(T) > 5 and np.abs((R[0] * R[-1]).sum(-1)).min() > .9995
        if curto == 'spell4_strike':
            novo = levar(golpe_do_r(riot), riot)
        else:
            corpo = f'{P.rel("principal", "animacoes")}/zed_skin13_{DE[curto]}.anm'
            do_corpo = fm.ler_anm(P.novo(corpo), M.sk)[:3]
            novo = levar(do_corpo, riot)
            if do_corpo[2][:, M.id('Lingua_1')].min() < .5:      # o corpo recolhe a língua quando a casca se abre; a sombra não tem casca
                novo[2][:, S.id('Lingua_1')] = 1
                amansar(novo[1], S.ids(r'^Lingua_'))            # escondida no corpo, ela podia dar trancos que aqui apareceriam
            if curto in AO_LADO:
                novo = ao_lado(*novo, riot, fm.ler_anm(P.orig(corpo), M.sk)[:3])
        T, R, E_ = erguer(*novo) if curto == 'idle_enter_sh' else entregar(*novo, do_corpo) if curto == 'spell1_sh' else novo
        if fecha:
            T[-1], R[-1], E_[-1] = T[0], R[0], E_[0]
        fm.gravar_anm(P.saida(rel), T, R, E_, S.sk, fps)
        print(f'sombra {curto:22s}{len(T):4d} <- {DE.get(curto, "o dela + atuação da 03")}')


def sumir():
    """Sombra intrusa invisível: raízes encolhidas e 20 m abaixo do chão (leva junto a fumaça presa no osso dela)."""
    g = fm.Wad(pasta_do_jogo() / f'DATA/FINAL/Champions/{P.wad}.wad.client')
    tmp = P.trabalho / 'sombra' / 'duracao.anm'
    tmp.parent.mkdir(exist_ok=True)
    t, r, _ = S.sk.locais()
    raizes = [k for k in range(len(S)) if S.pai[k] < 0]
    for riot, nosso in SOME.values():
        if arquivo(riot) in P.anims('sombra').values():
            Q, _, _, fps, _ = fm.ler_anm(P.orig(arquivo(riot)), S.sk)
        else:
            tmp.write_bytes(g.ler(f'assets/characters/zedshadow/skins/base/animations/zed_{riot}.anm'))
            Q, _, _, fps, _ = fm.ler_anm(tmp, S.sk)
        n = len(Q)
        T, R, E_ = np.tile(t, (n, 1, 1)), np.tile(r, (n, 1, 1)), np.ones((n, len(S), 3))
        W = S.fk(T, R, E_)
        W[:, raizes, :3, :3] *= .001
        W[:, raizes, 2, 3] = -20
        T, R, E_ = S.para_local(W, (T, R, E_), raizes)
        fm.gravar_anm(P.saida(arquivo(nosso)), T, R, E_, S.sk, fps)
        p = S.fk(T, R, E_)[:, :, :3, 3]
        assert np.abs(p[..., 2] + 20).max() < .1, 'a sombra intrusa não sumiu'
    tmp.unlink(missing_ok=True)


def grafo_da_sombra():
    C, H = fm.nu.Campo, fm.H
    rel = P.rel('sombra', 'bin_anim')
    b = fm.ler_bin(P.orig(rel))
    onde = lambda x: fm.hash_caminho(x.lower())

    def trocar(campo, novo):
        campo.dado = onde(novo) if isinstance(campo.dado, int) else novo
    # nada de tocar a base: os equivalentes são os clipes do simbionte
    base = {onde(f'assets/characters/zedshadow/skins/base/animations/zed_{a}.anm'): arquivo(z)
            for a, z in (('idle1', 'idle1_sh'), ('attack_spell4', 'spell4_strike'), ('spawn', 'idle_enter_sh'))}
    n = 0
    for e in b.entradas:
        for f in fm.percorrer(e):
            if isinstance(f, C) and f.hash == H('mAnimationFilePath') and (k := f.dado if isinstance(f.dado, int) else onde(f.dado)) in base:
                trocar(f, base[k])
                n += 1
    for nome in SOME:
        if nome.startswith('Joke'):                 # os outros já existem no grafo da 13
            grafo.criar_clipe(b, nome, 'Taunt_SH')
    pecas = [s[0] for s in fm.ler_skn(P.novo(P.rel('sombra', 'skn')))['subs']]
    some = {H(x) for x in SOME}
    for e in b.entradas:
        for k, c in fm.valor(e, 'mClipDataMap', []) or []:
            for nome, (_, nosso) in SOME.items():
                if k != H(nome):
                    continue
                trocar(fm.campo(fm.campo(c, 'mAnimationResourceData'), 'mAnimationFilePath'), arquivo(nosso))
                esconde = C(H('mHideSubmeshList'), 128, [H(x) for x in pecas], item=17)
                ev = C(0, 130, [esconde], H('SubmeshVisibilityEventData'))
                fm.campo(c, 'mEventDataMap').dado[:] = [(H('forja_some'), ev)]      # sem o portal nem o brilho de chegada
        for k, x in fm.valor(e, 'mBlendDataTable', []) or []:
            if (k & 0xffffffff) in some and (t := fm.campo(x, 'mTime')) is not None:
                t.dado = 0.                                                          # entrar já sumida: misturar mostraria a sombra encolhendo
        t = fm.valor(e, 'mBlendDataTable')
        if t:                                                                        # par que a Riot não listou usa o tempo padrão, que é maior que zero
            tem, x = {k for k, _ in t}, next(x for _, x in t if fm.campo(x, 'mTime') is not None)
            num = lambda c: H(c) if isinstance(c, str) else c
            for a in (*CHEGA, *SOME):
                for z in (*SOME, 0x890ffcfe):
                    if (k := num(a) << 32 | num(z)) not in tem:
                        t.append((k, C(x.hash, x.tipo, [C(H('mTime'), 10, 0.)], x.classe)))
    assert grafo.soltar_efeito(b, 0x1b735632, 'Zed_Q_Forma', 'R_Shuriken')           # o Q da sombra também se forma na mão dela (`Spell1` toca este e o gêmeo 0x2d8938d7 juntos: um basta)
    grafo.trocar_submesh(b, {'Silverware_Mat': None})      # talheres e babador seguem o piquenique da Riot, que a pose do corpo não senta para fazer
    fm.gravar_bin(P.saida(rel), b)
    print(f'grafo da sombra: {n} clipes da base apontados para os nossos; {", ".join(SOME)} somem')


if __name__ == '__main__':
    clipes([x for x in sys.argv[1:] if x in DE or x == 'spell4_strike'])
    sumir()
    grafo_da_sombra()
