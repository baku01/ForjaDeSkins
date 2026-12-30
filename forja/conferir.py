"""Portão de qualidade: nada é empacotado sem passar por aqui."""
import numpy as np
from . import formatos as fm
from .esqueleto import Esqueleto


def entre_quadros(E, T, R, S):
    """O jogo interpola o LOCAL de cada osso; aqui, quanto cada um foge do caminho reto na metade entre dois quadros, em metros. -> (quadros - 1, J)

    Desconta 30 % do próprio passo: giro rápido faz arco mesmo quando está certo.
    """
    q = R[1:] * np.where((R[1:] * R[:-1]).sum(-1, keepdims=True) < 0, -1, 1) + R[:-1]
    W, M = E.fk(T, R, S), E.fk((T[1:] + T[:-1]) / 2, q / np.maximum(np.linalg.norm(q, axis=-1, keepdims=True), 1e-9), (S[1:] + S[:-1]) / 2)
    p, x = W[:, :, :3, 3], M[:, :, :3, 3]
    return np.maximum(np.linalg.norm(x - (p[1:] + p[:-1]) / 2, axis=-1) - .3 * np.linalg.norm(p[1:] - p[:-1], axis=-1), 0)


def _ossos(proj, m):
    """(esqueleto original, novo, ossos que a pele usa, ossos que movem pele)"""
    E = Esqueleto(proj.novo(proj.rel(m, 'skl')))
    v = fm.ler_skn(proj.novo(proj.rel(m, 'skn')))['v']
    usa = np.zeros(len(E), bool)
    usa[E.infl[np.minimum(v['b'], len(E.infl) - 1)[v['w'] > .05]]] = True
    move = usa.copy()                                                  # move pele: a dele ou a de quem pende dele. O osso do tentáculo que saiu da malha gira e ninguém vê
    for i in reversed(E.ordem):
        if move[i] and E.pai[i] >= 0:
            move[E.pai[i]] = True
    return Esqueleto(proj.orig(proj.rel(m, 'skl'))), E, usa, move


def _clipe(proj, nome, rel, so, E, usa, move):
    """As provas de um clipe. -> (erros, avisos)"""
    erros, avisos = [], []

    def exige(ok, msg):
        if not ok:
            erros.append(msg)
    T0, R0, S0, f0, t0 = fm.ler_anm(proj.orig(rel), so.sk)
    T, R, S, f, t = fm.ler_anm(proj.novo(rel), E.sk)
    exige(len(T) == len(T0), f'{nome}: {len(T0)} -> {len(T)} quadros (quebra eventos e ritmo do golpe)')
    if len(T) != len(T0):
        return erros, avisos
    exige(abs(f - f0) < .01, f'{nome}: fps {f0} -> {f}')
    perdeu = np.flatnonzero(t0 & ~t[:len(so)])
    exige(not len(perdeu), f'{nome}: perdeu trilhas da Riot ({so.nomes[perdeu[0]] if len(perdeu) else ""})')
    if len(T) > 2:
        g = np.degrees(2 * np.arccos(np.clip(np.abs((R[1:] * R[:-1]).sum(-1)), 0, 1)))
        esc = np.linalg.norm(E.fk(T, R, S)[:, :, :3, :3], axis=2).min(2) > .3          # osso encolhido não aparece
        g = g * esc[1:] * esc[:-1] * move
        g0 = np.degrees(2 * np.arccos(np.clip(np.abs((R0[1:] * R0[:-1]).sum(-1)), 0, 1)))
        lim = max(75., g0.max() * 1.15)
        if g.max() > lim:
            q, j = np.unravel_index(g.argmax(), g.shape)
            avisos.append(f'{nome}: {E.nomes[j]} gira {g.max():.0f}° no quadro {q} (original máx {g0.max():.0f}°)')
        d, d0 = entre_quadros(E, T, R, S) * usa, entre_quadros(so, T0, R0, S0)[:, usa[:len(so)]]
        d = d * esc[1:] * esc[:-1]
        if d.max() > max(.04, d0.max() * 1.15):
            q, j = np.unravel_index(d.argmax(), d.shape)
            avisos.append(f'{nome}: {E.nomes[j]} sai {d.max() * 100:.0f} cm do caminho ENTRE os quadros {q} e {q + 1} (original máx {d0.max() * 100:.0f}): confira o pai do osso')
        fo, fn = (np.abs((x[0] * x[-1]).sum(-1)) for x in (R0, R))
        exige(not (fo.min() > .9995 and fn.min() < .999), f'{nome}: o ciclo original fechava e o novo não ({E.nomes[fn.argmin()]})')
    return erros, avisos


def do_clipe(proj, m, nome):
    """As provas do `empacotar` num clipe só, para o `ver`. -> (erros, avisos)"""
    return _clipe(proj, nome, proj.anims(m)[nome], *_ossos(proj, m))


def achar(proj):
    """Tudo o que o `empacotar` confere. -> (erros, que ele recusa, e avisos)"""
    erros, avisos = [], []

    def exige(ok, msg):
        if not ok:
            erros.append(msg)
    for m in proj.modelos():
        rs, rk = proj.rel(m, 'skn'), proj.rel(m, 'skl')
        o, n = fm.ler_skn(proj.orig(rs)), fm.ler_skn(proj.novo(rs))
        so, E, usa, move = _ossos(proj, m)
        v = n['v']
        exige([s[0] for s in o['subs']] == [s[0] for s in n['subs']], f'{m}: submeshes mudaram de nome/ordem (eventos dependem deles)')
        exige(E.nomes[:len(so)] == so.nomes, f'{m}: ossos da Riot mudaram de posição')
        exige(len(E) <= 255 and len(E.infl) <= 255, f'{m}: {len(E)} ossos / {len(E.infl)} influências (limite 255)')
        exige(v['b'].max() < len(E.infl), f'{m}: influência inexistente')
        soma = v['w'].sum(1)
        exige(np.isfinite(v['p']).all() and np.isfinite(v['n']).all() and np.isfinite(v['uv']).all(), f'{m}: número inválido na malha')
        exige(np.abs(soma - 1).max() < 5e-3, f'{m}: pesos não somam 1 (pior {soma[np.abs(soma - 1).argmax()]:.4f})')
        exige(sum(s[4] for s in n['subs']) == len(n['idx']), f'{m}: faixas de índice não cobrem a malha')
        for nome, v0, nv, i0, ni in n['subs']:
            q = n['idx'][i0:i0 + ni]
            if ni and (q.min() < v0 or q.max() >= v0 + nv):
                erros.append(f'{m}/{nome}: índice fora da faixa da submesh')
        comp = np.linalg.norm(v['n'], axis=1)
        if (np.abs(comp - 1) > .05).mean() > .01:
            avisos.append(f'{m}: normais sem comprimento 1')
        for p in {*proj.cfg['modelo'][m]['texturas'].values()}:
            p = p.lower()
            x, y = proj.orig(p).read_bytes()[:12], proj.novo(p).read_bytes()[:12]
            exige(x[9] == y[9] and x[11] == y[11], f'{p}: formato/mipmap mudou')
        if m != 'principal' and proj.rel(m, 'animacoes') == proj.rel('principal', 'animacoes'):
            continue
        for nome, rel in proj.anims(m).items():
            if proj.no_pacote(rel).exists():
                e, x = _clipe(proj, nome, rel, so, E, usa, move)
                erros += e
                avisos += x
    for p in proj.pacote.rglob('*.bin'):
        fm.ler_bin(p)
    return erros, avisos


def conferir(proj, a=None):
    erros, avisos = achar(proj)
    for x in avisos:
        print('aviso:', x)
    for x in erros:
        print('ERRO: ', x)
    print(f'{len(erros)} erros, {len(avisos)} avisos')
    if erros:
        raise SystemExit(1)


def tensao(p0, p, f):
    """Quanto cada triângulo esticou em relação ao repouso: maior e menor escala (1 = intacto). p (k,N,3)."""
    def base(q):
        a, b = q[..., f[:, 1], :] - q[..., f[:, 0], :], q[..., f[:, 2], :] - q[..., f[:, 0], :]
        return a, b
    a, b = base(p0)
    x = a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-9)
    n = np.cross(a, b)
    y = np.cross(n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-12), x)
    M = np.stack([np.stack([(a * x).sum(-1), (b * x).sum(-1)], -1), np.stack([(a * y).sum(-1), (b * y).sum(-1)], -1)], -2)
    ok = np.abs(np.linalg.det(M)) > 1e-9
    M[~ok] = np.eye(2)
    A, B = base(p)
    G = np.stack([A, B], -1) @ np.linalg.inv(M)
    C = np.swapaxes(G, -1, -2) @ G
    t, d = C[..., 0, 0] + C[..., 1, 1], np.linalg.det(C)
    r = np.sqrt(np.maximum(t * t / 4 - d, 0))
    return np.where(ok, np.sqrt(np.maximum(t / 2 + r, 0)), 1), np.where(ok, np.sqrt(np.maximum(t / 2 - r, 0)), 1)


def esticamento(proj, a):
    """Duas causas de textura esticada, medidas em separado:

    UV: textura com densidade diferente nos dois sentidos já no repouso (conserta-se na etapa de malha/pintura).
    POSE: triângulo que cresce ao mover (conserta-se nos pesos). Dobra normal vai até ~1.6; acima de 2 aparece.
    """
    from .imagens import Modelo
    m = Modelo(proj, a.modelo, a.original)
    uv = np.c_[m.uv, 0 * m.uv[:, :1]]
    dom = m.ossos[np.arange(len(m.ossos)), m.w.argmax(1)]
    print('UV no repouso: razão entre a direção mais e a menos esticada (1 = quadrado)')
    alto, baixo = tensao(uv, m.pos, m.F)
    area = np.linalg.norm(np.cross(m.pos[m.F[:, 1]] - m.pos[m.F[:, 0]], m.pos[m.F[:, 2]] - m.pos[m.F[:, 0]]), axis=1)
    rz = alto / np.maximum(baixo, 1e-9)
    for k, n in enumerate(m.nomes):
        q = (m.M == k) & (area > 1e-10)
        if q.any():
            o = np.argsort(rz[q])
            c = np.cumsum(area[q][o]) / area[q].sum()
            print(f'  {n:20s} mediana {rz[q][o][np.searchsorted(c, .5)]:5.2f}   p90 {rz[q][o][min(len(o) - 1, np.searchsorted(c, .9))]:6.2f}   {area[q][rz[q] > 3].sum() / area[q].sum() * 100:4.0f}% da área acima de 3')
    print('POSE: área esticada mais de 2x (só peças visíveis), pior quadro e onde')
    linhas = []
    for c in a.clipes or list(proj.anims(a.modelo)):
        rel = proj.nome_anim(c, a.modelo)
        qs = np.arange(0, 400, a.passo)
        W = m.matrizes(c)
        qs = qs[qs < len(W)]
        from .esqueleto import deformar
        P = deformar(m.pos, m.ossos, m.w, W[qs])
        v = m.mostra(c, qs)[:, m.M]
        esc = np.cbrt(np.abs(np.linalg.det(W[qs][:, :, :3, :3])))[:, dom[m.F]].max(-1)   # osso que a animação aumenta de propósito
        al = tensao(m.pos, P, m.F)[0] / np.maximum(esc, .3)
        r = (al > 2) & v & (esc > .3)
        pct = (r * area).sum(1) / np.maximum((v * area).sum(1), 1e-9) * 100
        k = int(pct.argmax())
        ossos, n = np.unique(dom[m.F[r[k]]], return_counts=True)
        o = np.argsort(-n)[:4]
        linhas.append((pct[k], f'  {c:28s} {pct[k]:5.2f}% da área no quadro {qs[k]:3d}   máx {al[k][v[k] & (esc[k] > .3)].max():5.1f}x   {[m.E.nomes[i] for i in ossos[o]]}'))
    print(f'  média dos piores quadros: {np.mean([x for x, _ in linhas]):.2f}%')
    for _, l in sorted(linhas, reverse=True):
        print(l)
