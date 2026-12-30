"""A ficha do clipe: quem bate, fases, hora do dano, torção e texto. Python -B -m testes.teste_ficha. Sem o jogo."""
import numpy as np

from forja import ficha as fi
from forja.base.cor import H

ALT = 2.


def _corpo(n=30, dano=10):
    """30 quadros, 6 pontos: 0 e 1 são o tronco parado; 2 avança até o dano; 3 é a perna que dá um passo curto; 4 recua no mesmo quadro; 5 é peça guardada longe."""
    X = np.tile(np.array([[0, 0, 1.], [0, .1, 1.5], [.4, .6, 1.2], [.2, 0, 0], [-.4, -.5, 1.4], [0, 0, 1.]]), (n, 1, 1))
    t = np.arange(n)
    golpe = np.interp(t, [0, dano - 3, dano, dano + 1, dano + 8, n - 1], [0, 0, 1, 1.02, 1.02, 0])
    X[:, 2, 1] -= 2 * golpe
    X[:, 3, 1] -= .4 * np.clip(t / dano, 0, 1)
    X[:, 4, 1] += 2 * golpe
    X[dano - 1:, 5] = (0, -60, -40)
    return X


def teste_quem_bate_e_a_medida_que_diz():
    k, pico = fi.quem_bate(_corpo(), ALT, 10)
    assert k == 2 and 8 <= pico <= 10, (k, pico)
    assert fi.quem_bate(_corpo(), ALT)[0] == 2                              # sem saber a hora do dano
    assert fi.quem_bate(_corpo()[:, [0, 1, 3, 4]], ALT, 10) is None         # só o recuo é rápido: não sei
    coice = _corpo()[:, [0, 1, 2]]
    coice[:, 2, 1] = np.interp(np.arange(30), [0, 6, 9, 10, 29], [.6, .6, -.2, 1.4, .6])                    # avança devagar e volta num tranco
    assert fi.quem_bate(coice, ALT, 10) is None
    assert fi.quem_bate(np.repeat(_corpo()[:1], 30, 0), ALT) is None


def _gira(eixo, graus):
    from forja.esqueleto import rot
    M = np.eye(4)
    M[:3, :3] = np.asarray(rot(eixo, graus))[:3, :3]
    return M


def _presa(n=10, gira=90):
    """Duas mãos que andam e giram, e um osso solto (2) que segue a primeira."""
    from forja.esqueleto import mover
    M = np.stack([mover(np.array([.1 * t, -.2 * t, 1.])) @ _gira((0, 0, 1), gira * t / n) for t in range(n)])
    outra = np.stack([mover(np.array([-.3 * t, .1 * t, 1.])) for t in range(n)])
    return np.stack([outra, M, M @ mover(np.array([0, -.4, .1]))], 1)


def _arvore(*pai):
    """Esqueleto falso: o pai de cada osso."""
    from types import SimpleNamespace as NS
    desce = lambda i: [j for j in range(len(pai)) if pai[j] == i or pai[j] >= 0 and j in sum((desce(k) for k in range(len(pai)) if pai[k] == i), [])]
    return NS(pai=np.array(pai), descendentes=desce, nomes=['Outra', 'Mao', 'Arma', 'Ponta', 'Lamina'][:len(pai)])


def _leva(W, i=2, pai=(-1, -1, -1), **parte):
    return fi.quem_leva(_arvore(*pai), parte or dict(mao_l=0, mao_r=1), W, i, ALT)


def teste_quem_leva_a_arma_solta():
    W = _presa()
    assert _leva(W) == (2, 1) and _leva(W, mao_l=0) == (None, None) and _leva(W, cabeca=0) == (None, None)
    um = W.copy()
    um[4, 2, :3, 3] += .5                                                    # solta por um quadro: continua sendo dela
    assert _leva(um) == (2, 1)
    voa = W.copy()
    voa[5:, 2, :3, 3] += (0, -.8, 0)                                         # arremessada: já não é de ninguém
    assert _leva(voa) == (None, None)
    roda = W.copy()
    roda[:, 2] = np.stack([x @ _gira((1, 0, 0), 36 * t) for t, x in enumerate(W[:, 2])])                     # no lugar, mas girando solta
    assert _leva(roda) == (None, None)


def teste_a_ponta_que_desliza_acha_a_mao_pelo_cabo():
    """Lança: cabo (2) firme na mão, meio (3) e ponta (4) que correm para a frente. Prende-se o cabo, com tudo o que desce dele."""
    from forja.esqueleto import mover
    corre = lambda W, k: np.stack([x @ mover(np.array([0, -k * t, 0])) for t, x in enumerate(W[:, 2])])[:, None]
    W = _presa()
    W = np.concatenate([W, corre(W, .1), corre(W, .2)], 1)
    lanca = (-1, -1, -1, 2, 3)
    assert _leva(W, 4, (-1, -1, -1, -1, -1)) == (None, None)
    assert _leva(W, 4, lanca) == (2, 1) and _leva(W, 2, lanca) == (2, 1)
    assert _leva(W, 4, lanca, mao_r=1, cabeca=2) == (None, None), 'cabelo não acha a mão pela cabeça'
    assert _leva(W, 4, (-1, 0, 0, 2, 3), mao_r=1, cotovelo_r=0) == (None, None), 'lâmina do antebraço não sobe'
    assert _leva(W, 4, (-1, -1, 1, 2, 3)) == (None, None), 'o que desce da mão não é solto'


def _modelo(solta):
    """Um personagem falso: raiz, mão e arma, que segue a mão e desce dela (ou não)."""
    from types import SimpleNamespace as NS
    W = np.tile(np.eye(4), (30, 4, 1, 1))
    W[:, 1:3, 1, 3] = -np.interp(np.arange(30), [0, 7, 10, 18, 29], [0, 0, 1, 1, 0])[:, None]
    P, dono = np.array([[0, 0, 1.], [.1, 0, 1.2], [.2, .1, .5], [.3, -.6, 1.25]]), np.array([0, 0, 0, 2])
    pele = lambda E, V, v: np.einsum('nkab,kb->nka', V[:, dono[v]], np.c_[P[v], np.ones(len(v))])[..., :3]
    E = NS(nomes=['Raiz', 'Mao', 'Arma', 'Outra'], pai=[-1, 0, -1 if solta else 1, 0], descendentes=lambda i: [2] if i == 1 and not solta else [])
    return NS(E=E, parte=dict(mao_l=3, mao_r=1), longe=False, alt=ALT, C={}, golpes=set(), magias=[('XBasicAttack', '', 10.)],
              achar=lambda rel: (H('Attack1'), None, 'Attack1'), abrir=lambda c: (W, 30.), pontos=lambda c, q: (np.arange(4), dono),
              massa=NS(P=P, m=np.ones(4), pele=pele, centro=lambda W: W[:, 0, :3, 3]))


def teste_ponta_e_mao_vao_na_ficha():
    antes, fi.apoios = fi.apoios, lambda *a: None
    try:
        a, b = (fi.medir_clipe(_modelo(s), 'x.anm')['bate'] for s in (True, False))
    finally:
        fi.apoios = antes
    assert a['osso'] == b['osso'] == 'Arma' and a['ponta'] == [.3, -.6, 1.25], a
    assert (a['mao'], a['peca'], b['mao'], b['peca']) == ('Mao', 'Arma', None, None), (a, b)                 # a que desce da mão não precisa ser presa


def teste_segura_enquanto_fica_no_lugar():
    x = _corpo()[:, 2] + np.where(np.arange(30) % 2, .01, 0)[:, None]       # treme 1 cm
    f = fi.fases(x, 10, 9, ALT)
    assert f['armar'][0] == 0 and f['bater'][1] >= 10 and f['recolher'][1] == 29, f
    assert f['segurar'][0] <= 12 and 17 <= f['segurar'][1] <= 22, f
    assert [f[a][1] + 1 for a in ('bater', 'segurar')] == [f[b][0] for b in ('segurar', 'recolher')], f


def teste_a_hora_vem_do_bin_em_quadros_do_clipe():
    M, G = [('XBasicAttack', '', 14.), ('XBasicAttack2', '', 9.), ('XQ', 'Spell1', 5.), ('XQ2', 'Spell1', 11.), ('XW', 'Attack1', 3.)], set()
    assert fi.hora(M, G, {H('Attack1')}, True, 26) == (14., 'castFrame de XBasicAttack')          # a magia que cita o ataque não conta
    assert fi.hora(M, G, {H('Attack2')}, True, 26)[0] == 9.
    assert fi.hora(M, G, {H('Attack1')}, True, 12)[0] is None                                     # o quadro não cabe no clipe
    q, motivo = fi.hora(M, G, {H('Spell1')}, False, 40)
    assert q is None and 'discordam' in motivo
    assert fi.hora(M, G, {H('Dance')}, False, 40)[0] is None


def teste_o_arquivo_leva_ao_nome_com_acao():
    hash_, base = ('attack_1', False, True, True), ('Attack1', True, False, True)      # sem nome no grafo, o rótulo é o do arquivo
    assert fi.melhor_nome([hash_, base]) == 1 and fi.melhor_nome([base, hash_]) == 0
    assert fi.melhor_nome([('Run', True, False, True), ('Run_Base', True, True, True)]) == 1                     # o próprio clipe
    assert fi.melhor_nome([('SpinningShuriken', True, True, True), ('Spell2', True, False, False)]) == 1         # ação conhecida
    assert fi.melhor_nome([('Idle1', True, False, False), ('Dance', True, False, True)]) == 1                    # o que toca no estado comum
    assert fi.melhor_nome([('Spell1', True, True, True), ('Attack1', True, True, True)]) == 1


def teste_torce_e_dobra_em_separado():
    from forja.esqueleto import rot
    I, z = np.tile(np.eye(3), (21, 1, 1)), np.array([0, 0, 1.])
    gira = lambda eixo, g: np.stack([np.asarray(rot(eixo, a))[:3, :3] for a in np.linspace(-g / 2, g / 2, 21)])
    a, b = fi.torcao(I, gira((0, 0, 1), 50), z), fi.torcao(I, gira((1, 0, 0), 40), z)
    assert abs(a['torce'] - 50) < .5 and a['dobra'] < .5, a
    assert abs(b['dobra'] - 40) < .5 and b['torce'] < .5, b
    c = fi.torcao(gira((0, 0, 1), 50), gira((0, 0, 1), 50), z)              # o corpo todo gira junto: nada torce
    assert c['torce'] < .5 and c['dobra'] < .5, c


def teste_o_texto_cabe_e_diz_nao_sei():
    r = dict(clipe='Attack1', categoria='ataque', n=30, fps=30., dano=None, dano_fonte=None, dano_confianca=None, fases=None, apoios=None, bate=None, torcao=None,
             segue=None, nao_sei=dict(dano='nenhum feitiço', bate='nada avança'), entra=None, sai=None, quadril_percurso=0., quadril_trajeto=[[0, 0, 0]] * 30)
    L = fi.dizer(r)
    assert sum('não sei' in x for x in L) == 4, L
    r.update(dano=10., dano_fonte='castFrame de X', dano_confianca='alta', segue='Attack1_Hit', torcao=dict(torce=50., dobra=10.),
             bate=dict(osso='Ponta', mao='R_Hand', peca='Lanca', ponta=[0., 0., 1.], alcance=1.4, altura=1.2, lado=-.4, direcao=[-.9, 0., -.43], quadro=10, pico=9), apoios={'E Pe': [(0, 29)], 'D Pe': []},
             fases=dict(armar=(0, 7), bater=(7, 11), segurar=None, recolher=(12, 29)), entra=dict(pose='começo de Idle1', distancia=.1), sai=dict(pose='começo de Idle1', distancia=.2))
    L = fi.dizer(r)
    assert len(L) <= 15 and not any('não sei' in x for x in L), L
    assert any('Lanca é peça solta, quem a leva é R_Hand' in x for x in L)
    assert any('direita e baixo' in x for x in L) and any('segurar não há' in x for x in L) and any('D Pe não apoia' in x for x in L), L


if __name__ == '__main__':
    from testes.teste_base import uma
    raise SystemExit(any([uma(n[6:], f).startswith('REPROVADO') for n, f in list(globals().items()) if n.startswith('teste_')]))
