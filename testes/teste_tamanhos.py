"""Proporções contra um corpo sintético de medidas conhecidas. .venv/bin/python -B -m testes.teste_tamanhos"""
import contextlib
import io
from types import SimpleNamespace as NS

import numpy as np

from forja import inspecao, tamanhos as pr
from forja.anatomia import corpo_amplo
from forja.esqueleto import mover
from forja.malha import tubo


class Corpo:
    """Em T, 1,6 m até a junta da cabeça, um tubo por parte. Faz de `imagens.Modelo`: E, pos, F, ossos, w e visivel."""

    def __init__(self, mao=.2, pe=.24, r_mao=.03, r_pe=.05, r_braco=.05, torax=.16, escala=1., mao_r=None, fino=13, chapeu=False, gola=False,
                 espada=False, punho=0, sem=()):
        self.nomes, self.pai, B, P, F, O, self.escondida = [], [], [], [], [], [], []

        def osso(nome, pai, p):
            self.nomes.append(nome), self.pai.append(pai), B.append(mover(np.array(p, float) * escala))
            return len(B) - 1

        def pele(i, a, b, r, vista=True, fino=fino):
            p, f, _, _ = tubo(np.linspace(a, b, fino), r, 12)
            F.append(f.reshape(-1, 3) + sum(map(len, P))), P.append(p * escala), O.append(np.full(len(p), i))
            self.escondida.append(np.full(len(F[-1]), not vista))
        bacia = osso('Pelvis', -1, (0, 0, .9))
        peito = osso('Spine3', bacia, (0, 0, 1.3))
        cabeca = osso('Head', osso('Neck', peito, (0, 0, 1.48)), (0, 0, 1.6))
        pele(bacia, (0, 0, .88), (0, 0, 1.2), torax), pele(peito, (0, 0, 1.2), (0, 0, 1.42), torax), pele(cabeca, (0, 0, 1.6), (0, 0, 1.8), .09)
        if chapeu:
            pele(cabeca, (0, 0, 1.8), (0, 0, 2.3), .2)
        if gola:
            pele(peito, (0, .2, 1.45), (0, .2, 1.9), .3)
        for l, s, m in (('L_', 1, mao), ('R_', -1, mao_r or mao)):
            ombro = osso(l + 'Shoulder', peito, (s * .2, 0, 1.4))
            cotovelo = osso(l + 'Elbow', ombro, (s * .5, 0, 1.4))
            pulso = osso(l + 'Hand', cotovelo, (s * .75, 0, 1.4))
            coxa = osso(l + 'Hip', bacia, (s * .1, 0, .9))
            joelho = osso(l + 'Knee', coxa, (s * .1, 0, .47))
            tornozelo = osso(l + 'Foot', joelho, (s * .1, 0, .05))
            pele(ombro, (s * .2, 0, 1.4), (s * .5, 0, 1.4), r_braco), pele(cotovelo, (s * .5, 0, 1.4), (s * .75, 0, 1.4), r_braco)
            pele(coxa, (s * .1, 0, .9), (s * .1, 0, .47), .07), pele(joelho, (s * .1, 0, .47), (s * .1, 0, .05), .07)
            pele(pulso, (s * .75, 0, 1.4), (s * (.75 + m), 0, 1.4), r_mao), pele(tornozelo, (s * .1, .06, .05), (s * .1, .06 - pe, .05), r_pe)
            if punho:                                                  # peça larga e curta no antebraço, com tantos anéis
                pele(cotovelo, (s * .6, 0, 1.4), (s * .65, 0, 1.4), .1, fino=punho)
            if espada:                                                 # osso próprio na mão, e uma peça escondida presa à própria mão
                pele(osso(l + 'Weapon', pulso, (s * .8, 0, 1.4)), (s * .8, 0, 1.4), (s * 3, 0, 1.4), .1)
                pele(pulso, (s * .8, 0, 1.4), (s * 3, 0, 1.4), .1, vista=False)
        self.nomes = [n if n not in sem else f'Osso{i}' for i, n in enumerate(self.nomes)]
        self.E = self
        self.bind, self.inv = np.array(B), np.linalg.inv(np.array(B))
        self.pos, self.F, self.ossos = np.concatenate(P), np.concatenate(F), np.concatenate(O)[:, None]
        self.w, self.visivel = np.ones(self.ossos.shape), ~np.concatenate(self.escondida)

    def __len__(self):
        return len(self.nomes)

    def id(self, n):
        return self.nomes.index(n)

    def descendentes(self, i):
        i = self.id(i) if isinstance(i, str) else i
        L = [i]
        for j in range(len(self.pai)):
            if self.pai[j] in L:
                L.append(j)
        return L[1:]


def medir(**k):
    M = Corpo(**k)
    return pr.medir(M.pos, M.F[M.visivel], M.ossos, M.w, M.E)


def desvios(novo, orig=None):
    return {(k, l, m): d for d, k, l, m, *_ in pr.comparar(novo, orig or medir())[0]}


def teste_metros():
    r = medir()
    for c, x in {('mao', '_l', 'comprimento'): .2, ('mao', '_l', 'largura'): .06, ('pe', '_r', 'comprimento'): .24, ('pe', '_r', 'largura'): .1,
                 ('braco', '_l', 'comprimento'): .55, ('braco', '_l', 'largura'): .1, ('perna', '_r', 'comprimento'): .85,
                 ('tronco', '', 'largura'): .32, ('tronco', '', 'fundo'): .32, ('envergadura', '', 'total'): 1.9,
                 ('altura', '', 'total'): 1.8, ('cabeca', '', 'comprimento'): .2, ('tronco', '', 'comprimento'): .5}.items():
        assert abs(r[c] - x) < .08 * x, (c, r[c], x)


def teste_a_parte_que_mudou_vem_primeiro():
    for muda, parte in ((dict(mao=.3), 'mao'), (dict(r_pe=.09), 'pe'), (dict(r_braco=.08), 'braco'), (dict(torax=.24), 'tronco')):
        L = pr.comparar(medir(**muda), medir())[0]
        assert L[0][1] == parte and L[0][0] > 40, (muda, L[:3])
        assert L[0][2] == '', 'os dois lados mudaram igual: uma linha só'
    assert desvios(medir(mao=.3))['envergadura', '', 'total'] > 8


def teste_um_lado_so_diz_qual():
    L = pr.comparar(medir(mao_r=.3), medir())[0]
    assert L[0][1:4] == ('mao', '_r', 'comprimento'), L[0]
    assert 'mão direita, comprimento' in pr.linhas(medir(mao_r=.3), medir())[1]


def teste_o_que_nao_e_tamanho_nao_conta():
    """Personagem maior por inteiro, malha mais densa, arma e peça escondida: nenhuma parte destoa."""
    for muda in (dict(escala=1.3), dict(fino=40), dict(espada=True)):
        d = desvios(medir(**muda))
        assert max(map(abs, d.values())) < 6, (muda, max(d.items(), key=lambda x: abs(x[1])))


def teste_conta_a_area_e_nao_os_vertices():
    d = desvios(medir(punho=80), medir(punho=3))
    assert abs(d['braco', '', 'largura']) < 3, d['braco', '', 'largura']


def teste_chapeu_e_gola():
    d = desvios(medir(chapeu=True))
    assert d['altura', '', 'total'] > 20 and abs(d['mao', '', 'comprimento']) < 1, 'o chapéu não encolhe o resto do corpo'
    d = desvios(medir(gola=True))
    assert abs(d['tronco', '', 'fundo']) < 6, ('gola acima dos ombros não é tronco', d['tronco', '', 'fundo'])


def teste_vertice_solto():
    M = Corpo()
    v = np.flatnonzero(M.ossos[:, 0] == M.id('L_Hand'))[-1]
    M.pos[v] += (.4, 0, 0)
    r = pr.medir(M.pos, M.F, M.ossos, M.w, M.E)
    assert r['mao', '_l', 'comprimento'] < .5, r['mao', '_l', 'comprimento']


def teste_pouca_pele_e_nao_sei():
    M = Corpo()
    da_mao = np.isin(M.F, np.flatnonzero(M.ossos[:, 0] == M.id('L_Hand'))).all(1)
    F = np.concatenate([M.F[~da_mao], M.F[da_mao][:2]])
    r = pr.medir(M.pos, F, M.ossos, M.w, M.E)
    assert ('mao', '_l', 'comprimento') not in r and ('mao', '_r', 'comprimento') in r and ('envergadura', '', 'total') not in r


def teste_nao_sei():
    r = medir(sem=('Head',))
    assert 'cabeca' not in corpo_amplo(Corpo(sem=('Head',)))
    s = pr.linhas(r, r)
    assert 'sem altura' in s[0] and 'não sei' in s[-1] and 'cabeça' in s[-1] and 'nenhuma parte' in s[1], s


def teste_comando():
    """A opção mede a versão nova contra a original, sai antes do raio-X e cabe em doze linhas."""
    antes, pr.Modelo = pr.Modelo, lambda proj, modelo, original, textura: Corpo() if original else Corpo(
        mao=.3, pe=.3, r_mao=.05, r_pe=.08, r_braco=.07, torax=.2)
    try:
        with contextlib.redirect_stdout(io.StringIO()) as s:
            inspecao.inspecionar(None, NS(modelo='principal', proporcoes=True))
    finally:
        pr.Modelo = antes
    L = s.getvalue().splitlines()
    assert len(L) <= 12 and L[1].startswith('  * ') and '+' in L[1], L
    x = [abs(float(l[31:36])) for l in L[1:]]
    assert x == sorted(x, reverse=True), x


def teste_corda_nao_e_dedo():
    M = Corpo(espada=True)
    M.nomes[M.id('L_Weapon')], M.nomes[M.id('R_Weapon')] = 'Kama_String', 'R_RingFinger'
    R = pr.regioes(M)
    assert M.id('Kama_String') not in R['mao_l'] and M.id('R_RingFinger') in R['mao_r']


if __name__ == '__main__':
    from testes.teste_base import uma
    raise SystemExit(any([uma(n[6:], f).startswith('REPROVADO') for n, f in list(globals().items()) if n.startswith('teste_')]))
