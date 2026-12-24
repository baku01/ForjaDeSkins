"""Pintura. A forma (curvatura e direção da malha) volta a acender costas e pernas; tentáculo e corpo são a mesma matéria (preto molhado, reflexo azul).

Ficam como vieram, pixel a pixel: rosto e corpo do Zed, cabeça do simbionte, olhos, boca, língua, garras e o branco do emblema.
"""
import numpy as np
from comum import P, base
from forja import formatos as fm, malha as ml, pintura as pt
from forja.esqueleto import Esqueleto
from PIL import Image

PELE = pt.hexa  # atalho
RAMPA = ([0, .16, .34, .52, .70, .86, 1], ['#0f111b', '#191d2f', '#222d50', '#304f85', '#5d92d2', '#a9d3f8', '#edf7ff'])


def geometria(modelo, tam):
    E = Esqueleto(base(P.rel(modelo, 'skl')))
    M = ml.Malha(base(P.rel(modelo, 'skn')), E)
    F = np.concatenate([f for n, f in zip(M.nomes, M.F) if n in ('Skin13_Mat', 'Suit_MAT')])
    F = F[(M.uv[F][:, :, 1] > .6445).all(1)]                     # só as ilhas do corpo
    # curvatura larga: onde o músculo incha, onde ele afunda (malha soldada pela posição)
    k, inv = np.unique(np.round(M.p, 4), axis=0, return_inverse=True); inv = inv.ravel()
    e = inv[np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])]; e = np.r_[e, e[:, ::-1]]
    gr = np.maximum(1, np.bincount(e[:, 0], minlength=len(k)))
    med = lambda x: np.stack([np.bincount(e[:, 0], x[e[:, 1], j], len(k)) for j in range(x.shape[1])], 1) / gr[:, None]
    n = np.zeros_like(k); np.add.at(n, inv, M.n); n /= np.maximum(1e-9, np.linalg.norm(n, axis=1, keepdims=True))
    s = k.copy()
    for _ in range(5): s = .5 * s + .5 * med(s)
    c = ((k - s) * n).sum(1)[:, None]
    for _ in range(2): c = .5 * c + .5 * med(c)
    for _ in range(22): s = .4 * s + .6 * med(s)                  # escala do músculo inteiro: coxa, dorsal, peitoral
    g = ((k - s) * n).sum(1)[:, None]
    for _ in range(3): g = .5 * g + .5 * med(g)
    u = np.unique(inv[F])                                         # cada escala na própria régua, só com o corpo
    esc = lambda x: np.clip((x - np.median(x[u])) / np.percentile(np.abs(x[u] - np.median(x[u])), 88), -1, 1)
    c = .55 * esc(c) + .60 * esc(g)
    a = np.c_[M.p, M.n, c[inv]]
    m, i = pt.rasterizar(M.uv, F, a, tam, 1.5)
    return m[..., :3], m[..., 3:6], m[..., 6], i >= 0


def dentro(x, m, s):
    """Desfoque que só conhece o que está dentro da ilha: ilha pequena não escurece na borda."""
    w = pt.desfocar(m.astype(float), s)
    y = pt.desfocar(np.where(m if x.ndim == 2 else m[..., None], x, 0), s) / np.maximum(w, 1e-3)[(...,) + (None,) * (x.ndim - 2)]
    return np.where(m if x.ndim == 2 else m[..., None], y, x)


def corpo(img, modelo, forca=1.):
    p, n, c, m = geometria(modelo, img.shape[0])
    n = n / np.maximum(1e-9, np.linalg.norm(n, axis=-1, keepdims=True))
    q = p.copy(); q[..., 0] = np.abs(q[..., 0])
    L = pt.luz(img); _, sat, val = pt.hsv(img)
    emblema = pt.desfocar(((val > .62) & (sat < .30) & m).astype(float), 1.2)
    cx = np.clip(c, -1, 1)                                   # + ventre do músculo, − sulco
    # fibra larga ao longo do membro: quebra o brilho em pinceladas, sem chiado
    fibra = pt.ruido(q * [1.0, 1.0, .28], 26., 2, 3)
    u = lambda *v: np.array(v) / np.linalg.norm(v)
    cima = np.clip(n @ u(0, -.30, .95), -1, 1)
    frente = np.clip(n @ u(.35, -.85, .40), 0, 1)
    atras = np.clip(n @ u(.35, .80, .48), 0, 1)
    fora = np.clip(n @ u(.93, 0, .36) * 1., 0, 1) if False else np.clip(np.sign(p[..., 0]) * n[..., 0] * .93 + n[..., 2] * .36, 0, 1)
    alto = np.interp(p[..., 2], [0, .35, .8, 1.2, 1.6, 2], [.72, .82, .92, 1, 1.10, 1.12])
    forma = .115 * (.5 + .5 * cima) + .085 * np.maximum(frente, atras) ** 2 + .05 * fora ** 2
    t = (.09 + 1.25 * forma + .13 * cx + .06 * (fibra - .5)) * alto
    # reflexo molhado: borda dura, só no ventre do músculo
    nx = np.sign(p[..., 0]) * n[..., 0]; nl = np.stack([nx, n[..., 1], n[..., 2]], -1)      # lado de fora sempre em +x
    perna = np.clip((1.12 - p[..., 2]) / .15, 0, 1)                # na perna a luz desce: a face é quase vertical e o jogo a vê de cima
    par = lambda a, b: np.clip(np.maximum(np.clip(nl @ a, 0, 1) * (1 - perna), np.clip(nl @ b, 0, 1) * perna), 0, 1)
    esp = np.maximum(par(u(.30, .62, .72), u(.42, .86, .28)), par(u(.35, -.70, .62), u(.45, -.85, .28)))
    esp = np.maximum(esp, .97 * np.clip(nl @ u(.93, 0, .36), 0, 1))
    risca = pt.degrau(esp + .16 * (fibra - .5) + .06 * cx, .925, .985) * pt.degrau(cx, .05, .5) * alto      # o fio de luz
    halo = pt.degrau(esp + .08 * (fibra - .5) + .06 * cx, .66, .95) * pt.degrau(cx, -.45, .45) * alto         # a cama azul em volta dele
    quieto = 1 - .70 * np.clip((1.36 - p[..., 2]) / .16, 0, 1)            # o foco é rosto e emblema: da cintura para baixo o brilho fala baixo
    t = t + .12 * halo * (.45 + .55 * quieto) + .26 * risca * quieto
    novo = pt.rampa(np.clip(t, 0, 1), *RAMPA)
    # sombra vira violeta embaixo: a perna deixa de ser preta sem competir com o peito
    frio = pt.degrau(p[..., 2], 1.15, .2) if False else np.clip((1.15 - p[..., 2]) / .95, 0, 1)
    novo = novo * (1 - .35 * frio[..., None]) + novo * np.array([1.12, .86, 1.10]) * (.35 * frio[..., None])
    # desenho que já existia (sulco e fibra) entra como relevo; veia fina, a que virava chiado, amansa
    mole = dentro(L, m, 2.2); largo = dentro(L, m, 14)
    rel = np.clip((mole + .05) / (largo + .05), .72, 1.22)
    novo = novo * rel[..., None]
    velho = np.maximum(dentro(img, m, 1.1), 0)
    luzv = pt.degrau(pt.luz(velho), .16, .42)[..., None]           # ombro e bíceps já tinham luz: fica
    r = pt.misturar(novo, pt.tela(velho * .46, novo * .55), luzv)
    r = pt.misturar(img, r, forca)
    r = pt.misturar(r, img, np.clip(emblema * 1.6, 0, 1))
    r = pt.dilatar(np.where(m[..., None], r, 0), m, 8)
    sai = img.copy(); zona = pt.desfocar(m.astype(float), 3) > .001
    zona[:int(.6445 * img.shape[0])] = False
    sai[zona] = r[zona]
    return sai, m


def faixas(img):
    """Tentáculo (faixa da direita) e gosma, espinho e garra de braço (faixa da esquerda). u = volta do tubo, v = raiz -> ponta."""
    t = img.shape[0]; out = img.copy()
    for (u0, u1, v0, v1, qual) in ((.8125, .9885, .4125, .6415, 'tent'), (.6595, .8005, .4005, .6415, 'gosma')):
        x = slice(int(u0 * t) - 3, int(u1 * t) + 3); y = slice(int(v0 * t) - 3, int(v1 * t) + 3)
        V, U = np.mgrid[y, x].astype(float); U = np.clip((U / t - u0) / (u1 - u0), 0, 1); V = np.clip((V / t - v0) / (v1 - v0), 0, 1)
        a = img[y, x]; L = pt.desfocar(pt.luz(a), 2.5)
        if qual == 'gosma':                                     # mesma matéria do corpo, sem raio fino
            fino = np.clip(pt.luz(a) - pt.desfocar(pt.luz(a), 6), 0, 1) * (pt.desfocar(pt.luz(a), 6) < .16)     # raio fino sobre fundo escuro
            limpo = np.maximum(a - fino[..., None], 0)
            out[y, x] = pt.misturar(limpo, pt.rampa(np.clip(pt.luz(limpo) * 1.12 + .05, 0, 1), *RAMPA), .85)      # mão, punho e gancho: o mesmo preto do braço
            continue
        ang = (U - .16 + .5) % 1 - .5                           # 0 = crista do dorso, onde estava o fio claro
        d = np.abs(ang) * 2                                     # 1 = ventre
        pinc = pt.ruido(np.stack([U * 1.2, V * .55 + U * .5, 0 * U], -1), 7., 2, 5) - .5
        # mesma matéria e mesma rampa do corpo: preto molhado. O que separa é a forma do brilho, um reflexo largo no dorso e um fio frio na borda.
        gomo = .5 + .5 * np.cos((V * 7 + .35 * pinc) * 2 * np.pi)                                 # o músculo incha e afina ao longo do braço
        cama = pt.degrau(d + .16 * pinc, .50, .10)
        risca = pt.degrau(np.abs(ang + .035) * 2 + .20 * pinc + .05 * (1 - gomo), .19, .07)
        tom = .17 + .27 * cama + .17 * risca * (.85 + .15 * gomo) + .07 * np.exp(-((d - .86) / .12) ** 2)
        tom = tom * (.72 + .28 * pt.degrau(V, 0, .25))
        foice = pt.faixa(U, .60, .72, .03)                              # tira do ventre reservada à lâmina do E: degradê do miolo ao gume
        tom = tom + foice * (.30 * pt.degrau(V, .30, 1.) - .05 * (1 - pt.degrau(V, 0, .4)))
        ponta = pt.degrau(V + .05 * pinc, .70, .98)                     # borda clara na ponta: é o gume das lâminas do E e a extremidade da silhueta
        tom = tom + (.84 - tom) * ponta * (.95 - .20 * d)
        cor = pt.rampa(np.clip(tom, 0, 1), *RAMPA)
        out[y, x] = cor
    # mão: ilha herdada da luva do Zed, puxava para o violeta
    y, x = slice(int(.302 * t), int(.402 * t)), slice(int(.34 * t), int(.468 * t))
    a = img[y, x]; h, sa, _ = pt.hsv(a)
    out[y, x] = pt.misturar(a, pt.rampa(np.clip(pt.luz(a) * 1.15 + .05, 0, 1), *RAMPA), .85 * pt.faixa(h, 200, 330, 20))
    # pele da cabeça: mesmo desenho e mesma luz, só o azul-violeta cede para o preto do corpo. Olho, boca, dente e língua moram fora desta caixa
    y, x = slice(0, int(.274 * t)), slice(int(.657 * t), t)
    a = img[y, x]; h, sa, _ = pt.hsv(a)
    pele = pt.desfocar((pt.faixa(h, 205, 275, 20) * (sa > .16)).astype(float), 1.0)
    out[y, x] = pt.misturar(a, pt.rampa(np.clip(pt.luz(a) * 1.02 + .035, 0, 1), *RAMPA), .75 * pele)
    return out


def garra(img):
    """Garra gigante dos ataques e espinho da passiva (textura das armas): vinha salpicada e arroxeada. O salpico vira fibra ao longo do dedo, na rampa do corpo."""
    t = img.shape[0]; L = pt.luz(img); m = t // 2
    liso = np.empty_like(L)
    liso[:m] = L[:m]; k = np.hanning(t // 14 | 1); k /= k.sum()
    cheio = np.pad(L[:m], ((len(k) // 2,) * 2, (0, 0)), 'edge')
    fibra = np.apply_along_axis(lambda c: np.convolve(c, k, 'valid'), 0, cheio)
    ponta = pt.degrau(np.arange(m) / t, .40, .46)[:, None]                 # a ponta clara da garra fica como veio
    liso[:m] = pt.desfocar(fibra, t / 512) * (1 - ponta) + L[:m] * ponta
    liso[m:] = pt.desfocar(L[m:], t / 170)
    nova = pt.rampa(np.clip(liso * .92 + .02, 0, 1), *RAMPA)
    f = np.concatenate([.92 * (1 - ponta) * np.ones((m, t)), np.full((t - m, t), .85)])
    return pt.misturar(img, nova, f)


if __name__ == '__main__':
    A = 'assets/characters/zed/skins/skin13/zed_skin013_weapons_tx_cm.tex'
    fm.gravar_tex(P.saida(A), garra(fm.ler_tex(base(A))[..., :3] / 255.) * 255, base(A))
    R = 'assets/characters/zed/skins/skin13/zed_skin013_tx_cm.tex'
    img = fm.ler_tex(base(R))[..., :3] / 255.
    a, m = corpo(img, 'principal')
    a = faixas(a)
    fm.gravar_tex(P.saida(R), a * 255, base(R))
    # sombra: mesma UV. A cor dela sai da nova pela mesma conta que levava a pele antiga à sombra antiga
    RS = 'assets/characters/zedshadow/skins/skin13/zed_skin013_shadow_tx_cm.tex'
    s = fm.ler_tex(base(RS))[..., :3] / 255.
    H = img.shape[0]; zona = m.copy()
    zona[int(.4025 * H):int(.640 * H), int(.662 * H):int(.986 * H)] = True
    X = lambda x: np.c_[x.reshape(-1, 3), np.sqrt(np.clip(x, 0, 1)).reshape(-1, 3), np.ones(x[..., 0].size)]
    A, *_ = np.linalg.lstsq(X(img[zona][None]), s[zona], rcond=None)
    novo = np.clip(X(a[zona][None]) @ A, 0, 1)
    so = s.copy(); so[zona] = novo; so = pt.dilatar(so, zona, 6)
    fora = ~zona & (np.abs(so - s).max(-1) > 0) & (s.max(-1) > .10)
    so[fora] = s[fora]
    fm.gravar_tex(P.saida(RS), so * 255, base(RS))
    print('sombra: erro da conta', float(np.abs(X(img[zona][None]) @ A - s[zona]).mean().round(3)))
    z = lambda x: float(np.percentile(pt.luz(x)[m], 50))
    print(f'corpo: luminância mediana {z(img):.3f} -> {z(a):.3f}')
