"""Só o que tem defeito medido ou visto na versão recebida:
1. família de corrida: os dois tentáculos de cima iam em pé, como antena; agora cedem para trás, com a ponta atrasada em cada passo;
2. tentáculo que entra na cabeça, no tronco ou no braço: desvia, com entrada e saída suaves;
3. corrida e parado: mão que raspa a coxa.
4. cintura.py: quadril e peito balançam perto do original e a passada fecha (corria de perna aberta);
5. E: pernas cruzam, peito torce e a queda é a do Zed original; braço e foice recolhem depois do giro, em vez de ficar congelada aberta.
Gesto dos golpes, número de quadros, eventos e raiz ficam como vieram. Cada correção só entra se melhora e não cria estalo."""
import re
import shutil
import sys
import numpy as np
from comum import P, MODELOS, base
import cintura
import principios
import elastico
from forja import contato, formatos as fm
from forja.esqueleto import Esqueleto, em_torno, quat, rot, trs
from forja.imagens import Modelo

SEM_ELASTICO = set()
LADOS = ('BE', 'BD', 'AE', 'AD')                                 # os de baixo cedem primeiro: o arco dos de cima é a silhueta
CORPO = [r'^(Head|Jaw)$', r'^(Neck|Spine[123]|RootUpper|Root_lower)$', r'^[LR]_(Clavicle|Shoulder|Elbow|Hand|Thumb.|Index.|Middle.|Ring.|Pinky.)$', r'^[LR]_(Hip|KneeUpper)$']      # um volume de cada vez: juntos, um esconde o outro
LAMINA = {'AE': 'L_Toe_end_new', 'BE': 'L_Foot_end_temp', 'AD': 'R_Toe_end_new', 'BD': 'R_Foot_end_temp'}      # a lâmina do E mora na ponta (junta 5), mas o osso dela é filho da raiz
CICLOS = r'skin13_(run|run_fast|haste|run_homeguard)$'
ENTRA = r'(to_?run(_?fast)?|run_in|haste_in|run_fast_in|homeguard_runin)$'
SAI = r'(idle_enter|idle_enter_fast|haste_toidle|homeguard_idlein)(_sh)?$'
FICA = r'homeguard_trans_to_run(_fast)?$'


def quanto(nome, n):
    """Parcela da inclinação de corrida em cada quadro."""
    if 'spell3' in nome: return                                   # testado: abria a emenda e cruzava dois tentáculos
    f = np.arange(n) / (n - 1)
    s = lambda x: (lambda y: y * y * (3 - 2 * y))(np.clip(x, 0, 1))
    if re.search(CICLOS, nome) or re.search(FICA, nome): return np.ones(n)
    if re.search(SAI, nome): return 1 - s(np.arange(n) / min(18, n - 1))
    if re.search(ENTRA, nome): return s((f - .35) / .6)


def inclinar(E, W, u, passo, rapido):
    """Giro em torno do eixo lateral, somado da raiz à ponta. `passo`: duas batidas por ciclo, com atraso ao longo do tentáculo."""
    W, f = W.copy(), 2 * np.pi * np.arange(len(W)) / (len(W) - 1)
    for t in LADOS:                                               # a junta 1 não gira: abriria a raiz no ombro. O de baixo cede menos, para o de cima não entrar nele
        for k, g in ((2, 13), (3, 7), (5, 5)) if t[0] == 'A' else ((2, 7), (3, 4)):
            i = E.id(f'Tent_{t}_{k}')
            onda = (1.5 + .7 * k) * np.cos(2 * f - .5 * k + (.6 if t[1] == 'D' else 0)) if passo else 0
            G = em_torno(rot([1, 0, 0], -u * (g * (1.2 if rapido else 1) + onda)), W[:, i, :3, 3])
            d = E.descendentes(i)
            W[:, d] = G[:, None] @ W[:, d]
    return W


def recolher(E, nome, S):
    """Fim do E. Braço esticado e foice ficavam congelados no máximo até o fim (q7 a q15), como se ainda acertassem; na Riot já se fecham aí.
    O giro (q0 a q5) fica igual. O recolhimento é o da própria saída (spell3_toidle, q0 a q6), só que começa antes; as três saídas seguem dali."""
    PASSO = 4                                                     # para na metade e fica no ar, como as lâminas do Zed (q8 a q15); a queda termina de fechar
    ossos = [E.id(f'{l}_{x}') for l in 'LR' for x in ('Shoulder', 'Hand')] + [E.id(x) for x in LAMINA.values()] + E.ids(r'^Gos_B[ED]_1$')
    if re.search('spell3(_sh)?$', nome):
        P0 = P.anims('principal')['zed_skin13_spell3_toidle']; Ep = E if 'Tent_AE_1' in E.nomes and '_sh' not in nome else Esqueleto(base(P.rel('principal', 'skl')))
        saida = fm.ler_anm(base(P0), Ep.sk)[2]
        t = np.interp(np.arange(len(S)), [5, 9, 15], [0, PASSO - .3, PASSO]); mix = np.clip((np.arange(len(S)) - 5) / 2, 0, 1)
        for i in ossos:
            c = saida[:, Ep.id(E.nomes[i])]
            v = np.stack([np.interp(t, np.arange(len(c)), c[:, k]) for k in range(3)], 1)
            S[:, i] = S[:, i] * (1 - mix[:, None]) + v * mix[:, None]
        return set(ossos)
    if 'spell3_to' in nome:
        q = np.interp(np.arange(len(S)), [0, 5, 9], [PASSO, 7, 9]); q[9:] = np.arange(9, len(S)); f = np.floor(q).astype(int); g = np.minimum(f + 1, len(S) - 1); r = (q - f)[:, None, None]
        S[:, ossos] = S[f][:, ossos] * (1 - r) + S[g][:, ossos] * r
        return set(ossos)


def laco_de(modelo, nome):
    laco = next(c for c, r in (('run_fast', 'run_?fast'), ('haste', 'haste'), ('run', '.')) if re.search(r, nome.split('skin13_')[1]))
    return laco if f'zed_skin13_{laco}' in P.anims(modelo) else 'run'


def herdar(E, modelo, nome, T, R, S, W, u):
    """Transição termina (ou começa) com o MESMO ajuste que o laço recebeu, na fase em que ela o encontra: a emenda não abre."""
    rel = P.anims(modelo)[f'zed_skin13_{laco_de(modelo, nome)}']
    A, B = (fm.ler_anm(f(rel), E.sk)[:3] for f in (base, P.novo))
    j = [E.id(f'Tent_{t}_{k}') for t in LADOS for k in (2, 3, 4, 5)]
    ponta = W[-1 if u[-1] > .5 else 0]
    q = int(np.linalg.norm(E.fk(*A)[:, j][..., :3, 3] - ponta[j][:, :3, 3], axis=-1).mean(1).argmin())
    m = lambda r: trs(np.zeros((*r.shape[:-1], 3)), r, np.ones((*r.shape[:-1], 3)))[..., :3, :3]
    R = R.copy()
    for i in j:
        D = np.eye(4); D[:3, :3] = m(A[1][q, i][None])[0].T @ m(B[1][q, i][None])[0]
        d = quat(D[None, :3, :3])[0]; d = d * np.sign(d[3] or 1)
        ang = 2 * np.arccos(np.clip(d[3], -1, 1)); eixo = d[:3] / max(1e-9, np.linalg.norm(d[:3]))
        g = np.zeros((len(R), 4, 4)); g[:, :3, :3] = rot(eixo, np.degrees(ang) * u); g[:, 3, 3] = 1
        R[:, i] = quat(m(R[:, i]) @ g[:, :3, :3])
    return E.fk(T, R, S)


def tranco(W, ids, ciclo):
    """Maior mudança de velocidade de um quadro para o outro, em metros."""
    p = W[:, ids, :3, 3]
    if ciclo: p = np.concatenate([p, p[1:3]])
    return np.linalg.norm(np.diff(p, 2, axis=0), axis=-1).max() if len(p) > 2 else 0.


def so_mudou(E, W0, W, ossos):
    """Ossos cujo movimento próprio (em relação ao pai) mudou. Os outros guardam o TRS de origem: refeito da matriz, osso sob escala torta
    dava a mesma pose no quadro e se esticava ENTRE os quadros (a língua, no fim da corrida para casa)."""
    def local(X, i): return np.linalg.pinv(X[:, E.pai[i]]) @ X[:, i] if E.pai[i] >= 0 else X[:, i]
    return [i for i in sorted(ossos) if np.abs(local(W, i) - local(W0, i)).max() > 1e-5]


def um(modelo, nome, rel):
    r = fazer(modelo, nome, rel); print(r, flush=True)


def fazer(modelo, nome, rel):
    m = Modelo(P, modelo); E = m.E; pele = contato.Pele(m)
    T, R, S, fps, _ = fm.ler_anm(base(rel), E.sk)
    n = len(T); mexe, nota = set(), []
    tau = cintura.segurar(nome, n)
    if (tau != np.arange(n)).any():
        solto, calmo = E.ids(r'^Tent_'), np.interp(np.arange(n), [0, 8, 14, n - 1], [0, 8, 12.5, n - 1])      # o tentáculo não acelera com o corpo: subia de trás até acima da cabeça em um quadro
        L = [cintura.no_tempo(X[:, solto], calmo, q) for X, q in ((T, False), (R, True), (S, False))]
        T, R, S = cintura.no_tempo(T, tau), cintura.no_tempo(R, tau, True), cintura.no_tempo(S, tau)
        for X, Y in zip((T, R, S), L): X[:, solto] = Y
        nota.append('segura o agachamento')
    tau = principios.relogio(E, E.fk(T, R, S), nome)
    if (tau != np.arange(n)).any(): T, R, S = cintura.no_tempo(T, tau), cintura.no_tempo(R, tau, True), cintura.no_tempo(S, tau); nota.append('arma, estala e segura')
    S = S.copy(); k = recolher(E, nome, S)
    if k: mexe |= k; nota.append('braço e foice recolhem')
    W0 = E.fk(T, R, S); W = W0.copy()
    ciclo = np.abs(W[0] - W[-1]).max() < 1e-3
    vis = m.mostra(nome, range(n))
    u = quanto(nome, n)
    x = cintura.do_clipe(E, modelo, nome, W, u, laco_de(modelo, nome))
    if x is not None:
        W, pe = cintura.soltar(E, W, x, cintura.PASSADA.get(laco_de(modelo, nome) if not ciclo else nome.split('skin13_')[1]) if u is not None else None, u, ciclo)
        mexe |= set(E.descendentes(E.id('RootUpper'))) | set(E.descendentes(E.id('Root_lower')))
        nota.append(f'cintura até {np.abs(x[:, :5]).max():.0f}° (pé {pe * 100:.1f} cm)')
    if 'skin13_spell3' in nome:
        W, pe = cintura.giro_do_E(E, modelo, nome, W)
        mexe |= set(E.descendentes(E.id('RootUpper'))) | set(E.descendentes(E.id('Root_lower')))
        nota.append(f'pernas, salto e torção do Zed (pé {pe * 100:.1f} cm)')
    tronco = set(E.descendentes(E.id('RootUpper'))) | set(E.descendentes(E.id('Root_lower')))
    if k := principios.achar(principios.BASE, nome): W = principios.base_do_zed(E, modelo, nome, W, k); mexe |= tronco; nota.append('quadril e pernas do Zed')
    if re.search('spell1_toidle(_sh)?$', nome): W = principios.queda_do_Q(E, W); nota.append('assenta em cadeia')
    if 'spell3_to' in nome: W, pe = principios.queda(E, W, nome); nota.append(f'amortece e assenta (pé {pe * 100:.1f} cm)')
    elif re.search('spell3(_sh)?$', nome): W = principios.no_ar(E, W); nota.append('vivo no ar')
    elif principios.achar(principios.DANO, nome): W, pe = principios.golpe(E, W, nome); mexe |= tronco; nota.append(f'arma e acompanha (pé {pe * 100:.1f} cm)')
    elif (Y := principios.arranque(E, modelo, nome, W)) is not None: W, pe, dz, dr = Y; mexe |= tronco; nota.append(f'arranque {dz.min() * 100:.0f}/{dz.max() * 100:+.0f} cm, torção {np.abs(dr).max():.0f}° (pé {pe * 100:.1f} cm)')
    elif (Y := principios.laco(E, W, nome)) is not None: W = Y; mexe |= tronco; nota.append('atraso em cadeia')
    if u is not None:
        W = (inclinar(E, W, u, True, 'skin13_run' not in nome or 'fast' in nome or 'homeguard' in nome) if re.search(CICLOS, nome)
             else herdar(E, modelo, nome, *E.para_local(W, base=(T, R, S), ossos=so_mudou(E, W0, W, mexe)), W0, u))
        for t in LADOS: mexe |= set(E.ids(f'^Tent_{t}_'))
        nota.append('inclina')

    def tentar(ids, juntas, corpo, maximo, nome_):
        nonlocal W
        cor = contato.Corpo(pele, W, corpo, vis)
        ii, ver = contato._visiveis(pele, W, ids, vis)
        soma = lambda X: float((np.maximum(cor.medir(pele.posar(X, ii))[1] * ver - .012, 0)).max(1).sum())
        a = soma(W)
        if a < .02: return
        d = E.descendentes(juntas[0]); melhor = (a, W, None)
        ref = max(tranco(W, d, ciclo), .03)
        ops = [corpo] + ([np.unique(np.concatenate(corpo))] if isinstance(corpo, list) else [])      # volumes separados e juntos: cada jeito resolve contatos que o outro não vê

        def candidatos():
            for alvo in ops:
                for sua in (1.6, 3.):
                    X = contato.afastar(pele, W, [(ids, [(j, p) for j, p in zip(juntas, (.35, .5, .7))])], alvo, vis, ciclo, suave=sua, maximo=maximo)
                    yield X
                    if n > 130 and alvo is ops[0] and sua > 2: return                     # clipe longo: só as tentativas que mais acertam
                    if maximo > 20: yield contato.desviar(pele, X, [(ids, juntas[:2])], alvo, vis, ciclo, graus=(4, 7, 11, 16, 22), rampa=6)
                if maximo > 20: yield contato.desviar(pele, W, [(ids, juntas[:2])], alvo, vis, ciclo, graus=(4, 7, 11, 16, 22), rampa=6)
        for Y in candidatos():
            b = soma(Y)
            muda = np.linalg.norm(Y[:, d, :3, 3] - W[:, d, :3, 3], axis=-1).max(1).mean() * (maximo > 20)      # contato pequeno não paga desvio grande: a silhueta vale mais
            if b < a * .85 and b + muda < melhor[0] and tranco(Y, d, ciclo) < ref * 1.15: melhor = (b + muda, Y, b)
            if melhor[0] < .12: break
        if melhor[2] is not None:
            W = melhor[1]; mexe.update(d); nota.append(f'{nome_} {a * 100:.0f}→{melhor[2] * 100:.0f}')
        else: nota.append(f'{nome_} {a * 100:.0f} mantido')

    if re.search(CICLOS + r'|_idle\d(_sh)?$|spell1_(0|90|-90|180|-180|sh|toidle)|attack(pass2|\d_to_run|\d$)', nome):
        coxa = pele.parte(r'^[LR]_(Hip|KneeUpper)$', passo=2)
        for l in 'LR':
            tentar(pele.parte(rf'^{l}_(Elbow|Hand|Thumb.|Index.|Middle.|Ring.|Pinky.)$', passo=3), [E.id(f'{l}_Shoulder'), E.id(f'{l}_Elbow')], coxa, 14., f'mão {l}')
    corpo = [pele.parte(c, passo=2) for c in CORPO]
    for t in LADOS if not re.search('spell3|dance|recall|respawn', nome) else ():      # no E braço e tentáculo se fundem para virar a foice; nos emotes o desvio criava outro cruzamento. Testado e desfeito
        tentar(pele.parte(rf'^Tent_{t}_[3-6]$', passo=3), [E.id(f'Tent_{t}_{k}') for k in (2, 3, 4)],
               corpo + [pele.parte(rf'^Tent_{o}_[4-6]$', passo=4) for o in LADOS if o != t and n <= 130], 40., t)
    solta = 0.
    for t, l in LAMINA.items():                                   # lâmina presa à ponta: recolhida, no centro dela; aberta, segue o giro da junta
        i, j = E.id(l), E.id(f'Tent_{t}_5')
        G = W[:, j] @ np.linalg.inv(W0[:, j]) @ W0[:, i]
        some = S[:, i].max(1) < .05
        G[some, :3, 3] = W[some, j, :3, 3]
        fuga = np.linalg.norm(G[:, :3, 3] - W0[:, i, :3, 3], axis=1).max()
        if fuga > .01: W[:, i] = G; mexe.add(i); solta = max(solta, np.linalg.norm(W0[some, i, :3, 3] - W0[some, j, :3, 3], axis=1).max() if some.any() else 0)
    if solta > .03: nota.append(f'lâmina guardada escapava {solta * 100:.0f} cm')
    if not mexe and ('Tent_AE_1' not in E.nomes or 'spinning' in nome):
        shutil.copyfile(base(rel), P.saida(rel))                  # sem isto ficaria o arquivo da rodada anterior
        return f'{modelo} {nome}: intocado'
    if ciclo: W[-1] = W[0]
    T2, R2, S2 = E.para_local(W, base=(T, R, S), ossos=so_mudou(E, W0, W, mexe))
    d = np.abs(E.fk(T2, R2, S2)[:, :, :3, 3] - W[:, :, :3, 3]).max((0, 2)) * 100
    if d.max() > .5: nota.append(f'GRAVADO DIFERE {d.max():.1f} cm em {E.nomes[int(d.argmax())]} (e mais {(d > .5).sum() - 1})')
    if modelo + '/' + nome not in SEM_ELASTICO:
        T2, S2, diz = elastico.aplicar(E, modelo, nome, T2, R2, S2, E.fk(T2, R2, S2), LAMINA, ciclo); nota.append(diz)
        mexe |= set(range(len(E)))
    fm.gravar_anm(P.saida(rel), T2, R2, S2, E.sk, fps)
    fora = [i for i in range(len(E)) if i not in mexe]
    erro = np.abs(E.fk(*fm.ler_anm(P.saida(rel), E.sk)[:3])[:, fora, :3, 3] - W0[:, fora, :3, 3]).max() * 100 if fora else 0.
    return f'{modelo} {nome}: ' + ', '.join(nota) + f' | resto do corpo {erro:.3f} cm'


if __name__ == '__main__':
    from forja.projeto import paralelo
    so = re.compile(sys.argv[1]) if len(sys.argv) > 1 else None
    t = [(um, mod, n, rel) for mod in MODELOS for n, rel in P.anims(mod).items() if base(rel).exists() and (not so or so.search(mod + ' ' + n))]
    t.sort(key=lambda x: -base(x[3]).stat().st_size)
    laco = lambda x: bool(re.search(CICLOS, x[2]))
    paralelo([x for x in t if laco(x)] or [(print, '')], 6)      # os laços primeiro: as transições herdam deles
    paralelo([x for x in t if not laco(x)] or [(print, '')], 6)
