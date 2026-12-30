"""O relógio da `Cena` muda quando o corpo anda, nunca para onde; o alvo muda onde a ponta chega; o corpo e a arma se acham sozinhos. Sintético, sem jogo: .venv/bin/python -B -m testes.teste_movimento_novo"""
import tempfile
from pathlib import Path

import numpy as np

from forja import formatos as fm
from forja.animacao import CORPO as NOMES, Animador, corpo_padrao
from forja.atuacao import Cena
from forja.esqueleto import Esqueleto, base_jogo, em_torno, mover, rot
from forja.tecido import balancar
from testes.teste_protecao import gente

N, DANO = 31, 12
CORPO = dict(quadril=['Pelvis'], coluna=['Spine1'], dedao='{}_Foot')


def pessoa(pasta):
    E = gente(pasta)
    for l in 'LR':                                  # braço reto no repouso não diz para que lado o cotovelo dobra; todo campeão dobra um pouco
        E.bind[E.id(f'{l}_Elbow'), 1, 3] = .05
    E.inv = np.linalg.inv(E.bind)
    return E


def doador(E, graus):
    """O corpo inteiro gira `graus` (n,): só o tempo dele interessa."""
    W = np.tile(E.bind, (len(graus), 1, 1, 1))
    for j in range(len(E)):
        L = E.descendentes(j)
        W[:, L] = em_torno(rot((1, 0, 0), graus), W[:, j, :3, 3])[:, None] @ W[:, L]
    return E.para_local(W)


def cena(E):
    base = E.para_local(np.tile(E.bind, (N, 1, 1, 1)))
    c = Cena(E, base, corpo=CORPO, vida=0., arrasto=0.)
    return c.pose(0, mD=(.2, .2, -.3)).pose(6, coluna=(0, 0, -40), mD=(.2, .3, .2)).pose(DANO, coluna=(0, 0, 40), mD=(0, -.45, 0)).pose(N - 1, mD=(.2, .2, -.3))


def mao(c, E):
    return c.fazer().W[:, E.id('R_Hand'), :3, 3]


def teste_relogio_da_o_tempo_e_guarda_as_poses():
    with tempfile.TemporaryDirectory() as t:
        E = pessoa(Path(t) / 'p')
        sem = mao(cena(E), E)
        estouro = doador(E, 25 * np.tanh((np.arange(41) - 19.) / .8))                          # tudo acontece nos dois quadros antes do 20
        com = mao(cena(E).relogio(estouro, DANO, 20), E)
        for q in (0, 6, DANO, N - 1):
            assert np.linalg.norm(com[q] - sem[q]) < .02, f'a pose do quadro {q} é do animador, não do doador'
        v = lambda x: np.linalg.norm(np.diff(x[6:DANO + 1], axis=0), axis=1)
        assert v(com).max() > 1.4 * v(sem).max() and v(com)[:3].max() < .5 * v(sem)[:3].max(), 'segura e estoura, como o doador'
        assert int(v(com).argmax()) >= 3, 'o estouro é junto do dano'


def teste_relogio_pede_os_dois_danos():
    with tempfile.TemporaryDirectory() as t:
        E = pessoa(Path(t) / 'p')
        try:
            cena(E).relogio(doador(E, np.zeros(9)), DANO)
        except ValueError as e:
            assert 'dano' in str(e)
        else:
            raise AssertionError('um dano só desalinha o golpe calado')


def teste_a_ponta_acerta_o_alvo_na_janela_toda():
    with tempfile.TemporaryDirectory() as t:
        E = pessoa(Path(t) / 'p')
        i, alvo = E.id('R_Hand'), np.array([-.1, -1.25, 1.1])
        ponta = E.bind[i, :3, 3] + [0, 0, -.7]                                                  # uma espada pendurada na mão
        pes = lambda c: c.pe('L', (0, (.1, 0))).pe('R', (0, (-.1, 0)))
        roda = lambda c: (W := c.fazer().W, (W[:, i] @ E.inv[i] @ np.r_[ponta, 1])[:, :3])
        (Wa, antes), (Wb, depois) = roda(pes(cena(E))), roda(pes(cena(E)).acertar('R_Hand', ponta, alvo, DANO, DANO + 3))
        erro = lambda x: np.linalg.norm(x - alvo, axis=1)[DANO:DANO + 4]
        assert erro(antes).max() > .5 and erro(depois).max() < .05, (erro(antes), erro(depois))
        assert np.abs(Wb - Wa)[:DANO - 3][:, E.descendentes(E.id('Spine1'))].max() < 1e-6, 'a preparação é do animador'
        q, pe = E.id('Pelvis'), E.id('L_Foot')
        assert (Wa - Wb)[DANO, q, 1, 3] > .02, 'o corpo ajuda, não só o braço'
        assert np.linalg.norm((Wb - Wa)[:, pe, :2, 3], axis=1).max() < .03, 'e o pé fica'
        try:
            cena(E).acertar('L_Foot', ponta, alvo, DANO)
        except ValueError as e:
            assert 'prender' in str(e)
        else:
            raise AssertionError('chute não sai da mão')


def religa(E, **pai):
    """Troca o pai de alguns ossos: a cabeça da pessoa sintética não sai do pescoço."""
    for filho, p in pai.items():
        E.pai[E.id(filho)] = E.id(p)
    E.ordem = sorted(range(len(E)), key=lambda i: fundo(E, i))
    return E


def fundo(E, i):
    return 0 if E.pai[i] < 0 else 1 + fundo(E, E.pai[i])


def armado(pasta):
    """A mesma pessoa com o machado pendurado na raiz, como o do Darius, e uma lâmina no antebraço."""
    sk = pasta / 'original/corpo.skl'
    E = gente(pasta)
    L = [('Machado', E.id('Root'), (-.2, 0, .95)), ('Fio', len(E), (-.2, 0, .25)), ('Lamina', E.id('R_Elbow'), (-.2, 0, 1.))]
    fm.acrescentar_ossos(sk, sk, [(n, j, base_jogo(mover(np.array(x, float)))) for n, j, x in L])
    E = religa(Esqueleto(sk), Head='Neck')
    for l in 'LR':
        E.bind[E.id(f'{l}_Elbow'), 1, 3] = .05
    E.inv = np.linalg.inv(E.bind)
    return E


def teste_o_corpo_se_acha_e_a_bacia_leva_o_tronco():
    with tempfile.TemporaryDirectory() as t:
        E = religa(gente(Path(t) / 'p'), Head='Neck', Spine1='Root')          # a coluna sai da raiz e só as pernas saem do Pelvis: 120 dos 173 campeões
        c = corpo_padrao(E)
        assert c['quadril'] == ['Root'] and c['coluna'] == ['Spine1'] and c['perna'][1] == '{}_Knee' and c['clavicula'] is None, dict(c)
        base = E.para_local(np.tile(E.bind, (3, 1, 1, 1)))
        a = Animador(E, base).neutro()
        antes = a.W.copy()
        a.quadril(E.bind[E.id('Root'), :3, 3] + [0, -.2, 0])
        for o in ('Neck', 'R_Hand', 'L_Hip'):
            assert np.allclose((a.W - antes)[:, E.id(o), :3, 3], (0, -.2, 0)), f'{o} ficou para trás'
        assert corpo_padrao(E, dict(coluna=['Spine']))['coluna'] == ['Spine'], 'o que se passa vale'
        E.nomes[E.id('L_Elbow')] = 'Coisa'
        try:
            Cena(E, base).pose(0).pose(2).fazer()
        except ValueError as e:
            assert 'corpo=dict(braco=' in str(e) and 'Coisa' in str(e) and 'KneeLower' not in str(e), e           # os ossos daqui, não os de outro campeão
        else:
            raise AssertionError('esqueleto sem braço reconhecido não pode animar calado')


def teste_nomes_de_sempre_valem_quando_existem():
    class Zed:
        nomes = ['Root', 'RootUpper', 'Root_lower', 'Spine1', 'Spine2', 'Spine3', 'Neck', 'Head', 'Jaw', *(f'{l}_{x}' for l in 'LR' for x in (
            'Clavicle', 'Shoulder', 'Elbow', 'Hand', 'Hip', 'KneeUpper', 'KneeLower', 'Foot', 'Toe'))]
        pai = np.array([-1, 0, 0, 1, 3, 4, 5, 6, 7, *(x for k in (9, 18) for x in (5, k, k + 1, k + 2, 2, k + 4, k + 5, k + 6, k + 7))])
        descendentes = Esqueleto.descendentes
        ordem = range(27)
    assert dict(corpo_padrao(Zed())) == NOMES, 'skin pronta não muda um bit'


def teste_arma_solta_anda_com_a_mao_e_acerta():
    with tempfile.TemporaryDirectory() as t:
        E = armado(Path(t) / 'p')
        mao, arma, fio = (E.id(x) for x in ('R_Hand', 'Machado', 'Fio'))
        W0 = np.tile(E.bind, (N, 1, 1, 1))
        W0[:, [arma, fio], 0, 3] -= np.linspace(0, 1, N)[:, None]                              # na Riot ele segue caminho próprio
        base, ponta, alvo = E.para_local(W0), E.bind[fio, :3, 3], np.array([-.1, -1.25, 1.1])
        faz = lambda f: f(Cena(E, base, vida=0.).pose(0, mD=(.2, .2, -.3)).pose(DANO, coluna=(0, 0, 40), mD=(0, -.45, 0)).pose(N - 1, mD=(.2, .2, -.3))).fazer().saida()
        try:
            faz(lambda c: c.acertar('Machado', ponta, alvo, DANO))
        except ValueError as e:
            assert 'prender' in str(e)
        else:
            raise AssertionError('sem prender, a arma vai sozinha')
        W = E.fk(*faz(lambda c: c.prender('Machado', 'R_Hand', 0).acertar('Machado', ponta, alvo, DANO)))
        junto = np.linalg.inv(W[:, mao]) @ W[:, arma]
        assert np.abs(junto - junto[0]).max() < 1e-4, 'a pegada não muda'
        p = (W[:, arma] @ E.inv[arma] @ np.r_[ponta, 1])[DANO:DANO + 4, :3]
        assert np.linalg.norm(p - alvo, axis=1).max() < .08, p
        W = E.fk(*faz(lambda c: c.acertar('Lamina', E.bind[E.id('R_Elbow'), :3, 3] + [0, 0, -.8], (-.1, -1.05, 1.2), DANO)))
        p = (W[:, E.id('Lamina')] @ E.inv[E.id('Lamina')] @ np.r_[E.bind[E.id('R_Elbow'), :3, 3] + [0, 0, -.8], 1])[DANO:DANO + 4, :3]
        assert np.linalg.norm(p - (-.1, -1.05, 1.2), axis=1).max() < .08, p


def teste_a_mira_entra_sem_virar_a_mao_num_quadro():
    with tempfile.TemporaryDirectory() as t:
        E = pessoa(Path(t) / 'p')
        i, pai = E.id('R_Hand'), E.id('R_Elbow')
        for lado in ((0, 0, .7), (-.7, 0, 0), (0, .5, .5)):                                      # a lâmina vem de outro lado que não o do alvo
            ponta = E.bind[i, :3, 3] + lado
            Cena.avisos.clear()
            W = cena(E).acertar('R_Hand', ponta, (-.1, -1.25, 1.1), DANO, DANO + 6).fazer().W
            R = np.swapaxes(W[:, pai, :3, :3], 1, 2) @ W[:, i, :3, :3]
            giro = np.degrees(np.arccos(np.clip((np.einsum('nab,nab->n', R[1:], R[:-1]) - 1) / 2, -1, 1)))
            assert giro.max() < 45, (lado, giro.round())                                        # a Riot aqui está parada: vale o piso, 30, mais o que a pose gira
            p = (W[:, i] @ E.inv[i] @ np.r_[ponta, 1])[DANO, :3]
            falta = np.linalg.norm(p - (-.1, -1.25, 1.1))
            assert falta < .1 or Cena.avisos, 'ou acerta, ou diz'


def teste_o_alvo_vem_antes_da_velocidade():
    with tempfile.TemporaryDirectory() as t:
        E = pessoa(Path(t) / 'p')
        i, alvo, base = E.id('R_Hand'), np.array([-.1, -1.725, 1.1]), E.para_local(np.tile(E.bind, (N, 1, 1, 1)))
        for lado in ((0, 0, -1.3), (0, 0, 1.3), (-1.3, 0, 0)):                                  # arma longa, e a pose passa muito do ponto logo depois do dano
            for antes in (4, 3, 2.5, 2):
                c = Cena(E, base, corpo=CORPO, vida=0., arrasto=0.).pose(0, mD=(.2, .2, -.3)).pose(DANO - antes, coluna=(0, 0, -40), mD=(.2, .3, .2))
                c.pose(DANO, coluna=(0, 0, 40), mD=(0, -.45, 0)).pose(DANO + 2, True, coluna=(0, 0, 95), mD=(-.4, -.1, .3)).pose(N - 1)
                ponta = E.bind[i, :3, 3] + lado
                W = c.acertar('R_Hand', ponta, alvo, DANO, DANO + 8).fazer().W
                erro = np.linalg.norm((W[:, i] @ E.inv[i] @ np.r_[ponta, 1])[DANO:DANO + 9, :3] - alvo, axis=1).max()
                assert erro < .08, (lado, antes, erro)


def teste_pano_balanca_com_o_corpo_novo():
    with tempfile.TemporaryDirectory() as t:
        E = armado(Path(t) / 'p')
        W = np.tile(E.bind, (N, 1, 1, 1))
        base = E.para_local(W)
        W[:, :, 1, 3] -= np.interp(np.arange(N), [8, 11], [0, .8])[:, None]
        novo = E.para_local(W)
        assert balancar(E, novo, base, []) is novo, 'quem não tem pano sai como entrou'
        pano = [E.id('Machado'), E.id('Fio')]
        V = E.fk(*balancar(E, novo, base, [pano]))
        fora = [j for j in range(len(E)) if j not in pano]
        assert np.allclose(V[:, fora], W[:, fora], atol=1e-5), 'o corpo não se mexe'
        assert V[11, pano[1], 1, 3] - W[11, pano[1], 1, 3] > .03, 'a ponta fica para trás quando o corpo avança'


def teste_golpe_curto_avisa_quanto_faltou():
    with tempfile.TemporaryDirectory() as t:
        E = pessoa(Path(t) / 'p')
        ponta = E.bind[E.id('R_Hand'), :3, 3] + [0, 0, -.7]
        Cena.avisos.clear()
        a = cena(E).acertar('R_Hand', ponta, (-.1, -1.25, 1.1), DANO).fazer()
        assert not Cena.avisos and 'acertar' not in a.fora, Cena.avisos
        a = cena(E).acertar('R_Hand', ponta, (-.1, -2.6, 1.1), DANO).fazer()
        p = (a.W[:, E.id('R_Hand')] @ E.inv[E.id('R_Hand')] @ np.r_[ponta, 1])[DANO:DANO + 4, :3]
        falta = np.linalg.norm(p - (-.1, -2.6, 1.1), axis=1).max()
        assert falta > .5 and f'{falta:.2f} m' in a.fora['acertar'] and a.fora['acertar'] in Cena.avisos.pop(), a.fora


if __name__ == '__main__':
    from testes.teste_base import uma
    raise SystemExit(any([uma(n[6:], f).startswith('REPROVADO') for n, f in list(globals().items()) if n.startswith('teste_')]))
