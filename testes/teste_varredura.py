"""A varredura acha o que o dono via e nenhuma medida dizia, e cala no que é normal. Python -B -m testes.teste_varredura. Sem cliente.

Casos que motivaram, todos do zed_simbionte_clean: 168 faces entre a casca do peito e a lâmina (idle3, dance), uma faixa de 35 cm no W porque o arquivo da skin base ficou sem
conversão, o ombro que dá quase uma volta no Q, o pé dentro da cabeça no R. O percentil 99 da malha inteira não via nenhum."""
import contextlib
import io
import json
import re
import tempfile
import warnings
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image

from forja import cli, construcao, contato, formatos as fm, grafo, integral, projeto as pj, varredura as va
from forja.animacao import Animador
from forja.esqueleto import Esqueleto, base_jogo, em_torno, mover, para_jogo, rot
from forja.imagens import Modelo
from testes import teste_cena_validacao as cena
from testes.catalogo_sintetico import nomes_da_prova
from testes.teste_cena_validacao import _bin, _clipe
from testes.teste_integral import boneco
from testes.teste_protecao import gente

C, H = fm.nu.Campo, fm.H


@contextlib.contextmanager
def pessoa():
    with tempfile.TemporaryDirectory() as t:
        yield gente(Path(t) / 'p')


def bola(c, r, n=14):
    """Esfera fechada: (vértices, faces) com a normal para fora."""
    a, b = np.meshgrid(np.linspace(0, 2 * np.pi, n, endpoint=False), np.linspace(.12, np.pi - .12, n // 2), indexing='ij')
    v = np.c_[(np.sin(b) * np.cos(a)).ravel(), (np.sin(b) * np.sin(a)).ravel(), np.cos(b).ravel()] * r + c
    k, m = n // 2, []
    for i in range(n):
        for j in range(k - 1):
            p, q = i * k + j, (i + 1) % n * k + j
            m += [(p, p + 1, q + 1), (p, q + 1, q)]
    return v, np.array(m)


def pele(E, *pecas):
    """[(submalha, vértices, faces, osso ou um osso por vértice)] -> Superficie"""
    V, F, sub, b, nomes, n = [], [], [], [], [], 0
    for nome, v, f, osso in pecas:
        V.append(v); F.append(np.asarray(f) + n); n += len(v)
        nomes += [] if nome in nomes else [nome]
        sub += [nomes.index(nome)] * len(v)
        b += [E.id(x) for x in ([osso] * len(v) if isinstance(osso, str) else osso)]
    b = np.c_[b, np.zeros((n, 3), int)]
    return va.Superficie(E, np.concatenate(V), np.concatenate(F), sub, nomes, b, np.tile([1., 0, 0, 0], (n, 1)))


def fita(E, lado=.08, x=.2):
    """Duas faces entre a mão e o cotovelo: a região pequena que some em qualquer percentil. O repouso tem 1 cm."""
    z = E.bind[E.id('L_Hand'), 2, 3]
    return 'fita', np.array([(x, 0, z), (x + lado, 0, z), (x, 0, z + .01), (x + lado, 0, z + .01)]), [(0, 1, 3), (0, 3, 2)], ['L_Hand', 'L_Hand', 'L_Elbow', 'L_Elbow']


def corpo(E):
    v, f = bola((0, 0, 1.2), .16, 40)                                    # 1.560 faces que não esticam: a fita é 0,1% da malha
    return 'corpo', v, f, 'Spine1'


def mexe(E, osso, quadros, d, n=60):
    W = np.tile(E.bind, (n, 1, 1, 1))
    W[quadros, E.id(osso), :3, 3] += d
    return W


def medida(S, W, **mais):
    return va.medir(S, W) | dict(contato={}) | mais


def nada(**mais):
    """A medida de um clipe em que nada acontece."""
    return dict(quadros=60, rasgo=[], emenda=[], solta=[], some={}, tem=dict(emenda=[], solta=[], osso=[]), contato={}, camera=dict(ar=(0, -1, 0)), giro={}, dobra={}, tranco={}, estalo={},
                chao={g: dict(cm=0., quadro=0, osso='', quadros=0) for g in ('pé', 'corpo', 'peça')}) | mais


def teste_duas_faces_em_tres_quadros_sao_achadas_e_o_clipe_normal_nao():
    with pessoa() as E:
        S = pele(E, corpo(E), fita(E))
        r = va.medir(S, mexe(E, 'L_Hand', slice(20, 23), (0, 0, -.6)))
        x, = r['rasgo']
        assert (x['peca'], x['ossos'], x['n'], x['quadros']) == ('fita', ['L_Elbow', 'L_Hand'], 2, 3) and 20 <= x['quadro'] <= 22 and abs(x['cm'] * S.escala - 60) < 3, x
        assert x['ar'][0] > va.AR / 4 and 20 <= x['ar'][1] <= 22, 'nada do corpo atrás da faixa: ela cruza o ar'
        assert np.percentile(np.linalg.norm(np.diff(S.p[S.arestas], axis=1), axis=-1), 99) < .1, 'nem uma aresta passa de 10 cm em repouso'
        andou = np.tile(E.bind, (60, 1, 1, 1))
        andou[:, :, 1, 3] -= np.linspace(0, 3, 60)[:, None]                 # o corpo todo anda 3 m: nada estica
        assert va.medir(S, andou)['rasgo'] == [] and va.medir(S, mexe(E, 'L_Hand', slice(20, 23), (.02, 0, 0)))['rasgo'] == []


def teste_osso_repetido_no_vertice_conta_uma_vez():
    """Peso passado para um osso que o vértice já tinha fica em duas parcelas. Cada uma parecia menor que a do vizinho, ninguém puxava, e a culpa ia para a raiz, que nem tem pele."""
    with pessoa() as E:
        mao, cot = E.id('L_Hand'), E.id('L_Elbow')
        p, F = np.array([(0, 0, 1.), (.1, 0, 1), (0, 0, 1.1)]), np.array([(0, 1, 2)])
        S = va.Superficie(E, p, F, [0, 0, 0], ['x'], [(cot, cot, mao, 0), (cot, mao, 0, 0), (cot, mao, 0, 0)], [(.3, .3, .4, 0), (.5, .5, 0, 0), (.5, .5, 0, 0)])
        assert {tuple(sorted(x)) for x in S.par.tolist()} == {tuple(sorted((mao, cot)))}, [[E.nomes[i] for i in x] for x in S.par]
        assert np.allclose(S.w.sum(1), 1)


def teste_rasgo_na_frente_do_corpo_tambem_se_ve():
    """A faixa branca que cruza o peito tem corpo atrás em todo rumo em que aparece, e só contava a que cruza o ar."""
    with pessoa() as E:
        z = E.bind[E.id('L_Hand'), 2, 3] - .7                                                 # a câmera olha de cima: um manto embaixo fica atrás da fita em todo rumo
        S = pele(E, corpo(E), ('manto', np.array([(-2., -2, z), (2, -2, z), (2, 2, z), (-2, 2, z)]), [(0, 1, 2), (0, 2, 3)], 'Spine1'), fita(E))
        rasga, estica = (medida(S, mexe(E, 'L_Hand', slice(10, 40), (0, 0, -d))) for d in (.6, .11))
        for r, vezes in (rasga, 60), (estica, 12):
            x, = r['rasgo']
            assert abs(x['longa'] - vezes) < 3 and x['vista'][0] > 25, x
        assert rasga['camera']['ar'][0] > va.AR and estica['camera']['ar'][0] == 0, 'onze vezes o repouso na frente do corpo é pele que estica; sessenta é rasgo'
        assert [(x['chave'], x['defeito']) for x in va.julgar(rasga, medida(S, mexe(E, 'L_Hand', [], 0)), 'magia') if 'malha' in x['chave']] == [('malha estica', True)]


def teste_so_e_defeito_no_ar_e_alem_do_original():
    with pessoa() as E:
        larga = fita(E, lado=.3)
        fora = medida(pele(E, corpo(E), larga), mexe(E, 'L_Hand', slice(20, 23), (0, 0, -.6)))
        limpo = medida(pele(E, corpo(E), larga), mexe(E, 'L_Hand', slice(0, 0), 0))
        x, = [x for x in va.julgar(fora, limpo, 'magia') if x['defeito']]
        assert x['chave'] == 'malha estica' and x['valor'] > va.AR and x['original'] == 0
        assert va.julgar(fora, fora, 'magia') == [] == va.julgar(limpo, limpo, 'magia'), 'o que a Riot já mostra igual não é nosso'
        dentro = 'fita', np.array([(-.02, 0, 1.2), (.02, 0, 1.2), (-.02, 0, 1.205), (.02, 0, 1.205)]), larga[2], larga[3]
        r = medida(pele(E, corpo(E), dentro), mexe(E, 'L_Hand', slice(20, 23), (0, 0, .12)))
        assert r['rasgo'] and r['camera']['vista'][0] == 0 and 'malha estica' not in {x['chave'] for x in va.julgar(r, limpo, 'magia')}, 'esticada dentro do corpo ninguém vê'


def teste_rasgo_pequeno_nao_some_atras_do_grande():
    """Só quatro quadros por clipe eram fotografados, os de maior soma: uma faixa escondida no corpo o clipe inteiro tomava as fotos da que aparecia em três quadros."""
    with pessoa() as E:
        dentro = 'dentro', np.array([(-.02, 0, 1.2), (.02, 0, 1.2), (-.02, 0, 1.205), (.02, 0, 1.205)]), [(0, 1, 3), (0, 3, 2)], ['R_Hand', 'R_Hand', 'R_Elbow', 'R_Elbow']
        W = mexe(E, 'R_Hand', slice(0, 60), (0, 0, .12))
        W[40:43, E.id('L_Hand'), 2, 3] -= .6
        r = medida(pele(E, corpo(E), dentro, fita(E, .3)), W)
        x = next(x for x in r['rasgo'] if x['peca'] == 'fita')
        assert x['ar'][0] > va.AR and 40 <= x['ar'][1] < 43 and r['camera']['sem_foto'] == 0, r['rasgo']


def teste_peca_longe_e_bicho_grande_cabem_na_foto():
    """A câmera mirava na média das faces, com janela tirada do osso da cabeça: uma pedra guardada longe ou um bicho de cabeça baixa deixavam o rasgo fora da imagem."""
    with pessoa() as E:
        v, f = bola((14, 0, .5), .3, 60)
        W = mexe(E, 'L_Hand', slice(20, 23), (0, 0, -.6))
        assert medida(pele(E, corpo(E), fita(E, .3), ('pedra', v, f, 'Root')), W)['camera']['ar'][0] > va.AR
        T = np.array([(x, y, z) for x in (-2., 2.) for y in (-2., 2.) for z in (0., 2.)])[[(0, 1, 2), (5, 6, 7), (0, 3, 6), (1, 4, 7)]]
        with patch.object(va, 'pe_a_cabeca', lambda E, C: .5):
            assert va._escala(E, {}, T) > 3 * .5 * 1.1 / 1.9, 'cabeça a meio metro do chão e quatro metros de corpo: a régua não é a do osso'
        with patch.object(va, 'pe_a_cabeca', lambda E, C: 1.7):
            assert abs(va._escala(E, {}, T * .3) - 1.7 * 1.1 / 1.9) < 1e-9


def teste_ponta_presa_em_osso_encolhido_aparece():
    """O osso encolhe para esconder a mão e vai para longe: a face que ele divide com o braço vira um espinho. Aresta com uma ponta escondida era jogada fora."""
    with pessoa() as E:
        S, W = pele(E, corpo(E), fita(E, .3), ('luva', *bola((.4, 0, .9), .04), 'L_Hand')), mexe(E, 'L_Hand', slice(20, 23), (0, 0, -.6))
        W[20:23, E.id('L_Hand'), :3, :3] *= .01
        assert [x['peca'] for x in medida(S, W)['rasgo']] == ['fita'], 'a luva encolheu inteira e não estica nada'


def teste_rasgo_novo_de_um_lado_nao_se_esconde_no_do_outro():
    with pessoa() as E:
        n, v, f, _ = fita(E, .3)
        S = pele(E, corpo(E), fita(E, .3), ('fita_d', v * [-1, 1, 1], f, ['R_Hand', 'R_Hand', 'R_Elbow', 'R_Elbow']))
        velho = mexe(E, 'L_Hand', slice(20, 23), (0, 0, -.6))
        novo = velho.copy()
        novo[30:33, E.id('R_Hand'), 2, 3] -= .6
        x, = [x for x in va.julgar(medida(S, novo), medida(S, velho), 'magia') if x['chave'] == 'malha estica']
        assert x['defeito'] and sorted(x['ossos']) == ['R_Elbow', 'R_Hand'] and x['original'] == 0 and 30 <= x['quadro'] < 33, x


def teste_emenda_e_peca_solta_sao_ditas():
    """As duas eram medidas em todo clipe e nunca chegavam ao laudo."""
    with pessoa() as E:
        a = 'a', np.array([(.2, 0, 1.), (.3, 0, 1.), (.3, 0, 1.1)]), [(0, 1, 2)], 'L_Hand'
        b = 'b', np.array([(.2, 0, 1.), (.3, 0, 1.), (.2, 0, .9)]), [(0, 2, 1)], 'L_Elbow'
        placa = 'placa', *bola((0, -.19, 1.2), .03), 'R_Hand'
        S, W = pele(E, corpo(E), a, b, placa), mexe(E, 'L_Hand', slice(5, 9), (0, .08, 0))
        W[20:30, E.id('R_Hand'), 1, 3] -= .5
        L = {x['chave']: x for x in va.julgar(medida(S, W), medida(S, mexe(E, 'L_Hand', [], 0)), 'magia')}
        assert abs(L['emenda abre']['valor'] * S.escala - 8) < .3 and L['peça se afasta']['valor'] * S.escala > 40 and not any(x['defeito'] for x in L.values()), L
        sem = pele(E, corpo(E))                                                                # o original não tem a placa nem a emenda: 8 e 50 cm são o que a Riot também mostra
        with patch.object(va, '_regua', lambda: {'todas': {'emenda do corpo': [0, 0, 17, 250], 'solta': [8, 33, 220, 600]}}):
            abriu = lambda o: {x['chave'] for x in va.julgar(medida(S, W), medida(o, mexe(E, 'L_Hand', [], 0)), 'magia')} & {'emenda abre', 'peça se afasta'}
            assert not abriu(sem) and len(abriu(S)) == 2, 'a faixa da Riot não esconde o que o original mantém fechado'


def teste_corpo_que_se_parte_no_meio_e_defeito():
    """Caso real: na sombra do Zed cada metade do tronco puxava para a própria clavícula, e a coluna abria até 7 cm em 13 clipes. A faixa da Riot, com capa e casaco no meio, só avisava a partir de 19."""
    with pessoa() as E:
        lado = lambda s, osso: (s, np.array([(0, .2, 1.4), (0, .2, 1.5), (.1 if s == 'l' else -.1, .2, 1.45)]), [(0, 1, 2)], osso)
        W = mexe(E, 'L_Shoulder', slice(5, 9), (.06, 0, 0))
        W[5:9, E.id('L_Hip'), 0, 3] += .06
        with patch.object(va, '_regua', lambda: {'todas': {'emenda': [0, 0, 17, 250], 'emenda do corpo': [0, 0, 2.5, 13]}}):
            acha = lambda a, b, velho=None: [x for x in va.julgar(medida(pele(E, corpo(E), lado('l', a), lado('r', b)), W), velho, 'magia') if x['chave'] == 'emenda abre']
            x, = acha('L_Shoulder', 'R_Shoulder')
            assert x['defeito'] and x['valor'] > 3 and 'se parte no meio' in x['diz'], x
            x, = acha('L_Hip', 'Spine1')
            assert not x['defeito'] and x['riot'] == 2.5, 'dentro do corpo, mas não os dois lados do mesmo osso: para conferir, pela faixa do corpo'
            assert not acha('L_Shoulder', 'L_Shoulder'), 'mesmo osso dos dois lados não abre'


def teste_escama_que_foge_do_corpo_nao_se_esconde_atras_da_arma_que_voa():
    """Caso real: duas escamas do antebraço da sombra flutuavam a 13-27 cm do braço em todo clipe. Medidas, e caladas: 95% das peças da Riot vão até 220 cm, porque a conta juntava espada arremessada."""
    with pessoa() as E:
        S, W = pele(E, corpo(E), ('escama', *bola((0, -.19, 1.2), .03), 'Tentacle1')), mexe(E, 'Tentacle1', slice(20, 30), (0, -.25, 0))
        with patch.object(va, '_regua', lambda: {'todas': {'solta': [8, 33, 220, 600], 'solta do corpo': [0, 1, 8, 20]}}):
            foge = lambda: [x for x in va.julgar(medida(S, W), None, 'magia') if x['chave'] == 'peça se afasta']
            assert not foge(), 'sem peso nenhum no corpo é arma: vale a faixa das peças livres'
            esc = np.flatnonzero(S.dom == E.id('Tentacle1'))
            S.b[esc, 1], S.w[esc] = E.id('Spine1'), (.7, .3, 0, 0)
            x, = foge()
            assert x['riot'] == 8 and not x['defeito'] and x['quadro'] in range(20, 30), x


def teste_peca_que_some_aparece_ou_pisca():
    """Um machado que surge por um quadro no meio da corrida, a arma guardada que volta e a mão que não volta: nenhuma régua via, e o dono via."""
    with pessoa() as E:
        arma = 'arma', *bola((.3, -.3, 1.), .05), 'Tentacle6'
        S, i = pele(E, corpo(E), arma), E.id('Tentacle6')
        def faz(quadros, escala):
            W = np.tile(E.bind, (60, 1, 1, 1))
            W[quadros, i, :3, :3] *= escala
            return medida(S, W)
        inteira, guardada, pisca, volta = faz([], 1), faz(slice(0, 60), .01), faz([30], .01), faz(slice(40, 60), .01)
        assert inteira['some'] == {} and guardada['some']['Tentacle6'][:1] == [100] and pisca['some']['Tentacle6'][2:] == [1, 30] and volta['some']['Tentacle6'][2] == 0
        diz = lambda n, o: [(x['chave'], x['valor'], x['original'], x['quadro'], x['defeito']) for x in va.julgar(n, o, 'corre') if x['chave'].startswith('peça')]
        assert diz(pisca, inteira) == [('peça pisca', 1, 0, 30, True)] and diz(pisca, pisca) == []
        assert diz(guardada, inteira) == [('peça some', 100, 0, 30, False)] and diz(inteira, guardada) == [('peça aparece', 100, 0, 30, False)]
        assert diz(volta, inteira) == [('peça some', 33, 0, 50, False)] and diz(volta, volta) == []
        sem = medida(pele(E, corpo(E)), np.tile(E.bind, (60, 1, 1, 1)))                        # peça que só a nossa malha tem: some quando quem edita quiser, mas piscar se diz
        assert diz(guardada, sem) == [] and diz(pisca, sem) == [('peça pisca', 1, 0, 30, False)]


def teste_corpo_inteiro_que_some_e_defeito():
    """A dança da sombra do dono: o corpo encolhido a 0,1% o clipe todo, com uma arma escondida também. O laudo dizia só `peça some`, junto com as armas de outros dez clipes."""
    with pessoa() as E:
        tronco = va.anatomia.volumes(E)['tronco'][0]
        v, f = bola((0, 0, 1.2), .16, 20)
        S = pele(E, ('corpo', v, f, tronco), ('mao', *bola(E.bind[E.id('L_Hand'), :3, 3], .05), 'L_Hand'), ('arma', *bola((.3, -.3, 1.), .05), 'Tentacle6'))
        def faz(quadros, *ossos):
            W = np.tile(E.bind, (60, 1, 1, 1))
            W[np.ix_(quadros, [E.id(x) for x in ossos])] *= np.array([.001, .001, .001, 1])
            return medida(S, W)
        inteiro, sem_arma, sumiu, morre = faz([]), faz(range(60), 'Tentacle6'), faz(range(60), tronco, 'L_Hand', 'Tentacle6'), faz(range(50, 60), tronco, 'L_Hand')
        diz = lambda n, o: [(x['chave'], x['valor'], x['original'], x['defeito']) for x in va.julgar(n, o, 'danca')]
        assert diz(sumiu, inteiro) == [('corpo some', 100, 0, True)], diz(sumiu, inteiro)
        assert diz(sem_arma, inteiro) == [('peça some', 100, 0, False)] and diz(sumiu, sumiu) == []
        assert diz(morre, inteiro) == [('corpo some', 17, 0, True)] and diz(faz(range(56, 60), tronco), inteiro) == [], 'sumir no fim, até 15% do clipe, é o que muita morte faz'


def teste_arma_guardada_no_chao_nao_esconde_o_pe_enterrado():
    with pessoa() as E:
        o = E.bind[:, :3, 3]
        S = pele(E, corpo(E), ('pes', *bola(o[E.id('L_Foot')] + (0, 0, .06), .05), 'L_Foot'), ('arma', *bola((0, 0, -3), .1), 'Tentacle6'))
        parado = medida(S, mexe(E, 'L_Foot', [], 0))
        r = medida(S, mexe(E, 'L_Foot', slice(10, 40), (0, 0, -.4)))
        assert r['chao']['peça']['cm'] == parado['chao']['peça']['cm'] > 200, r['chao']
        x, = [x for x in va.julgar(r, parado, 'magia') if 'chão' in x['chave']]
        assert x['chave'] == 'pé abaixo do chão' and x['osso'] == 'L_Foot' and x['valor'] * S.escala > 25 and not x['defeito'], x


def teste_emenda_aberta_e_peca_escondida():
    with pessoa() as E:
        a = 'a', np.array([(.2, 0, 1.), (.3, 0, 1.), (.3, 0, 1.1)]), [(0, 1, 2)], 'L_Hand'
        b = 'b', np.array([(.2, 0, 1.), (.3, 0, 1.), (.2, 0, .9)]), [(0, 2, 1)], 'L_Elbow'
        S, W = pele(E, corpo(E), a, b), mexe(E, 'L_Hand', slice(5, 9), (0, .05, 0))
        x, = va.medir(S, W)['emenda']
        assert x['ossos'] == ['L_Elbow', 'L_Hand'] and x['n'] == 2 and x['quadros'] == 4 and abs(x['cm'] * S.escala - 5) < .2, x
        vis = np.ones((60, 3), bool)
        vis[:, 1] = False
        assert va.medir(S, W, vis)['emenda'] == [], 'peça que o clipe esconde não abre emenda'


def teste_giro_de_quase_uma_volta_nao_vira_o_arco_curto():
    with pessoa() as E:
        i, W = E.id('L_Shoulder'), np.tile(E.bind, (30, 1, 1, 1))
        for q, g in enumerate(np.interp(np.arange(30), [0, 5, 15, 29], [0, 0, 324, 324])):
            W[q, i] = em_torno(rot((0, 0, 1), float(g)), E.bind[i, :3, 3]) @ E.bind[i]
        r = medida(pele(E, corpo(E)), W)
        assert abs(r['giro']['ombro_l'][0] - 324) < 1 and r['giro']['ombro_r'][0] < 1, r['giro']
        L = va.julgar(r, medida(pele(E, corpo(E)), np.tile(E.bind, (30, 1, 1, 1))), 'magia')
        assert 'giro ombro' in {x['chave'] for x in L} and not any(x['defeito'] for x in L), 'giro pode ser a intenção: mostra o número e deixa quem edita decidir'


def teste_pe_dentro_da_cabeca_sem_ninguem_declarar_par():
    with pessoa() as E:
        o = E.bind[:, :3, 3]
        V, F = zip(*(bola(o[E.id(x)], r) for x, r in (('Head', .16), ('L_Foot', .05))))
        n = [len(v) for v in V]
        b = np.repeat([E.id('Head'), E.id('L_Foot')], n)
        m = SimpleNamespace(E=E, pos=np.concatenate(V), F=np.r_[F[0], F[1] + n[0]], ossos=np.c_[b, np.zeros((sum(n), 3), int)], w=np.tile([1., 0, 0, 0], (sum(n), 1)), dom=b, nomes=['corpo'],
                            d=dict(subs=[('corpo', 0, sum(n), 0, 0)]), original=False, proj=SimpleNamespace(cfg=dict(colisao=dict(pares=[], partes={}))))
        assert ('canela', 'cabeca') in contato.pares(m)[0]
        W = mexe(E, 'L_Foot', slice(10, 30), o[E.id('Head')] - o[E.id('L_Foot')])
        cm, q, pct, _, osso, seu = contato.medir(contato.Pele(m), W, np.ones((60, 1), bool))['canela dentro de cabeca']
        assert cm > va.FUNDO and 10 <= q < 30 and abs(pct - 100 / 3) < 1 and osso == 'L_Foot' and list(seu) == ['l'] and seu['l'][4] == 100, (cm, q, pct, osso, seu)
        rapido = contato.medir(contato.Pele(m), mexe(E, 'L_Foot', [10, 11], o[E.id('Head')] - o[E.id('L_Foot')]), np.ones((60, 1), bool))['canela dentro de cabeca'][5]
        assert rapido['l'][0] > va.FUNDO and rapido['l'][4] == 0, 'dois quadros em sessenta: a fundura se diz, a pele que ficou lá dentro não'
        r = lambda *x: nada(contato={'canela dentro de cabeca': {'l': x}})
        x, = va.julgar(r(cm, q, pct, osso, 33), r(.5, 0, 0, osso, 0), 'magia')
        assert x['defeito'] and not va.julgar(r(cm, q, pct, osso, 33), r(cm, 0, 30, osso, 33), 'magia')


def teste_criatura_sem_mao_nem_pe_se_mede_como_as_outras():
    """Anivia, Bard, Vel'Koz: 21 campeões ficavam inteiros sem medida porque `contato.medir` procurava L_Hand e Foot pelo nome."""
    with tempfile.TemporaryDirectory() as t:
        P = cena.projeto(Path(t) / 'x')
        d = P.orig('c.skl').read_bytes()
        P.orig('c.skl').write_bytes(d.replace(b'L_Foot', b'L_Fole').replace(b'R_Foot', b'R_Fole').replace(b'Head', b'Hoad'))
        r = va.varrer(P)
        assert r['lacunas'] == [] and r['quadros'] == 24 and any('contato entre partes do corpo não conferido' in x for x in r['notas']), r


@contextlib.contextmanager
def skin(*clipes, trocas=()):
    """Projeto com grafo: {clipe: arquivo}, todos com o movimento parado no original. `trocas`: [(de, para, segundos)], ou o nome do clipe de passagem no lugar dos segundos."""
    with tempfile.TemporaryDirectory() as t, nomes_da_prova():
        P, E = boneco(Path(t) / 'x')
        d, (_, v, f, ossos) = fm.ler_skn(P.orig('corpo.skn')), fita(E, .3)
        w = np.zeros(4, d['v'].dtype)
        w['p'], w['b'][:, 0], w['w'][:, 0], w['uv'] = para_jogo(v), [E.id(x) for x in ossos], 1, .5
        fm.gravar_skn(P.orig('corpo.skn'), [*d['subs'], ('fita', len(d['v']), 4, len(d['idx']), 6)], np.r_[d['idx'], (np.array(f)[:, ::-1].ravel() + len(d['v'])).astype(d['idx'].dtype)], np.r_[d['v'], w])
        clipes = dict(clipes or [('Run', 'anim/run.anm')])
        mistura = [(H(a) << 32 | H(b), C(0, 130, [C(H('mClipName'), 17, H(s))], H('TransitionClipBlendData')) if isinstance(s, str) else C(0, 130, [C(H('mTime'), 10, s)], H('TimeBlendData'))) for a, b, s in trocas]
        fm.gravar_bin(P.original / 'g.bin', _bin([fm.Entrada(2, H('animationGraphData'), [C(H('mClipDataMap'), 134, [(H(k), _clipe(v)) for k, v in clipes.items()], chave=17, item=130),
                                                                                         C(H('mBlendDataTable'), 134, mistura, chave=9, item=130)])]))
        for f in set(clipes.values()):
            P.orig(f).parent.mkdir(parents=True, exist_ok=True)
            fm.gravar_anm(P.orig(f), *E.para_local(np.tile(E.bind, (20, 1, 1, 1))), E.sk, 30.)
        yield P, E


def _poe(P, E):
    """A mão foge 60 cm do cotovelo em 8 quadros da corrida, e a fita entre os dois estica."""
    fm.gravar_anm(P.saida('anim/run.anm'), *E.para_local(mexe(E, 'L_Hand', slice(6, 14), (0, 0, -.6), 20)), E.sk, 30.)


def _esferas(E, *partes, original=False):
    """Pele de `contato` só com esferas: [(osso, centro, raio)]"""
    V, F, b, n = [], [], [], 0
    for osso, c, r in partes:
        v, f = bola(c, r, 24)
        V.append(v); F.append(f + n); b += [E.id(osso)] * len(v); n += len(v)
    b = np.array(b)
    return contato.Pele(SimpleNamespace(E=E, pos=np.concatenate(V), F=np.concatenate(F), ossos=np.c_[b, np.zeros((n, 3), int)], w=np.tile([1., 0, 0, 0], (n, 1)), dom=b, nomes=['corpo'],
                                        d=dict(subs=[('corpo', 0, n, 0, 0)]), original=original, proj=SimpleNamespace(cfg=dict(colisao=dict(pares=[], partes={})))))


def teste_mao_no_meio_do_corpo_conta_em_qualquer_tamanho():
    """A 17 cm da pele a conta dava zero: mão no centro de um peito largo era "fora", e num corpo maior bastava a coxa."""
    with pessoa() as E:
        c, mao = E.bind[E.id('Spine1'), :3, 3], E.bind[E.id('L_Hand'), :3, 3]
        for t in 1., 2.:
            P = _esferas(E, ('Spine1', c, .2 * t), ('L_Hand', mao, .04 * t))
            cm, _, pct, _, _, seu = contato.medir(P, mexe(E, 'L_Hand', slice(0, 60), c - mao), np.ones((60, 1), bool), t)['braco dentro de tronco']
            assert cm / t > 15 and pct == 100 and seu['l'][4] == 100, (t, cm, seu)


def teste_lingua_que_fura_o_queixo_e_achada_e_a_que_sai_pela_boca_nao():
    """A língua atravessava o lábio em metade dos quadros do parado: era a queixa do dono, e contato nenhum media, porque língua e boca são a mesma cabeça."""
    with tempfile.TemporaryDirectory() as t:
        sk = Path(t) / 'p/original/corpo.skl'
        gente(Path(t) / 'p')
        base = len(fm.ler_skl(sk).ossos)
        fm.acrescentar_ossos(sk, sk, [(f'Lingua_{i}', 11 if i == 1 else base + i - 2, base_jogo(mover(np.array([0, -.02 - .06 * i, 1.55])))) for i in range(1, 5)])
        E = Esqueleto(sk)
        queixo = np.array([(x, y, z) for y in (-.16, -.17) for x, z in ((-.1, 1.3), (.1, 1.3), (.1, 1.54), (-.1, 1.54))])      # chapa de 1 cm, logo abaixo do caminho dela
        chapa = [(0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6)]
        fita_ = np.array([(x, -.05 - .06 * k, 1.55) for k in range(1, 6) for x in (-.02, .02)] * 2)
        S = pele(E, ('boca', queixo, chapa, 'Neck'), ('lingua', fita_, [(a + z, b + z, c + z) for z in (0, 10) for k in range(0, 8, 2) for a, b, c in ((k, k + 1, k + 2), (k + 1, k + 3, k + 2))], [f'Lingua_{min(k, 4)}' for k in range(1, 6) for _ in 'ab'] * 2))
        assert S.tem['apendice'] == ['Lingua_1'], S.apendices
        def cai(graus, quadros):
            W = np.tile(E.bind, (60, 1, 1, 1))
            j = E.id('Lingua_2')
            W[quadros, j:] = em_torno(rot((1, 0, 0), graus), E.bind[j, :3, 3]) @ W[quadros, j:]
            return W
        fura, sai = medida(S, cai(40., slice(0, 30))), medida(S, cai(-10., slice(0, 30)))
        (pct, q, casa, passa), = fura['atravessa'].values()
        assert pct == passa == 50 and 0 <= q < 30 and casa == 'Neck' and not sai['atravessa'], (fura['atravessa'], sai['atravessa'])
        achou, = [x for x in va.julgar(fura, sai, 'parado') if 'atravessa' in x['chave']]
        assert achou['defeito'] and achou['ossos'] == ['Lingua_1', 'Neck'] and not [x for x in va.julgar(fura, fura, 'parado') if 'atravessa' in x['chave']], 'o que o original já faz igual não é nosso'
        assert not va.medir(S, cai(40., slice(0, 30)), np.tile([True, False], (60, 1)))['atravessa'], 'língua escondida não fura nada'


def teste_o_que_a_varredura_acusa_serve_de_criterio_do_pedido():
    """Quem investigava o Q escreveu "a investigação não mede volta do ombro, a varredura mede" e fechou sem número: 5 das 17 queixas de uma skin tinham o número pronto do outro lado."""
    from forja import investiga as inv
    with tempfile.TemporaryDirectory() as t:
        P = cena.projeto(Path(t) / 'x', parado=.9)
        laudo = dict(achados=[dict(tipo='giro ombro', casos={'queda': 120, 'outro': 30}), dict(tipo='giro ombro', casos={'queda': 323})])
        nova, riot, sem = (dict(contato={}) for _ in range(3))
        with patch.object(va, 'varrer', lambda proj: laudo):
            inv._citadas(nova, P, ['varredura:queda.giro ombro'])
            inv._citadas(riot, P, ['varredura:queda.giro ombro'], True)
            inv._citadas(sem, P, ['queda:pernas.joelho_max_l'])
        assert inv.valor(nova, 'varredura:queda.giro ombro') == 323 and inv.valor(nova, 'varredura:idle1.giro ombro') == inv.valor(riot, 'varredura:queda.giro ombro') == 0
        assert inv.valor(nova, 'varredura:nao_existe.giro ombro') is None and 'varredura' not in sem, 'sem citação a varredura não roda'
        assert [inv._clipe_da(x) for x in ('varredura:queda.giro ombro', 'contato:run.braco dentro de tronco', 'principal:run:pernas.joelho_max_l')] == ['queda', 'run', 'run'], 'critério da varredura conta como do clipe do pedido'


def teste_golpe_que_abre_tarde_e_menor_que_o_original():
    """O E do simbionte: a lâmina abria tanto quanto a da Riot, mas nos quadros 4 e 5 de 16, e cobria o corpo do 0 ao 2. O máximo e a média do clipe saíam iguais e nada acusava; o dono viu."""
    with pessoa() as E:
        S = pele(E, corpo(E), *[('corpo', *bola(E.bind[E.id(o), :3, 3], .12), o) for o in ('Head', 'L_Hand', 'R_Hand', 'L_Foot', 'R_Foot')])
        def gira(abre):
            """As duas mãos a 1,6 m do corpo nos quadros `abre`, girando; nos outros, junto dele."""
            W = np.tile(E.bind, (16, 1, 1, 1))
            for q in range(16):
                g, r = .5 * q, 1.6 if q in abre else .25
                for l, s in (('L_Hand', 1), ('R_Hand', -1)):
                    W[q, E.id(l), :3, 3] = s * r * np.cos(g), s * r * np.sin(g), 1.1
            return medida(S, W)
        riot, tarde = gira(range(0, 6)), gira(range(4, 10))
        assert abs(max(riot['tela']) - max(tarde['tela'])) < .1 * max(riot['tela']) and abs(np.mean(riot['tela']) - np.mean(tarde['tela'])) < .1 * np.mean(riot['tela']), 'máximo e média não veem'
        diz = lambda n, o, cat='magia': [x for x in va.julgar(n, o, cat) if x['chave'] == 'golpe menor']
        x, = diz(tarde, riot)
        assert x['valor'] > 45 and x['quadro'] < 4 and not x['defeito'] and '6 quadros em que o original' in x['diz'], x
        assert 'original' not in va._linha(x | dict(clipe='spell3', clipes=['spell3'])).split('% a menos')[1], 'os dois números já estão na frase'
        assert not diz(riot, riot) and not diz(gira(range(0, 12)), riot), 'abrir igual ou por mais tempo não é achado'
        assert not diz(tarde, riot, 'parado') and not diz(tarde, None), 'só golpe se compara, e só com original'


def teste_peca_nova_no_rosto_e_achada_sem_ninguem_declarar():
    """Annie de um novato: a pedra do ombro atravessava o rosto em 13 quadros do ataque e a varredura dizia 0, porque presa ao tronco ela contava como tronco e o par não estava no skin.toml."""
    with skin() as (P, E):
        cabeca, ombro = np.array([0, 0, 1.7]), np.array([.12, -.05, 1.30])

        def poe(rel, *bolas):
            d = fm.ler_skn(P.orig('corpo.skn') if rel == P.saida else rel('corpo.skn'))
            subs, idx, v = list(d['subs']), d['idx'], d['v']
            for nome, c, r, osso in bolas:
                p, f = bola(c, r, 24)
                w = np.zeros(len(p), v.dtype)
                w['p'], w['b'][:, 0], w['w'][:, 0], w['uv'] = para_jogo(p), E.id(osso), 1, .5
                subs.append((nome, len(v), len(p), len(idx), f.size))
                idx, v = np.r_[idx, (np.asarray(f)[:, ::-1].ravel() + len(v)).astype(idx.dtype)], np.r_[v, w]
            fm.gravar_skn(rel('corpo.skn'), subs, idx, v)
        poe(P.orig, ('cranio', cabeca, .12, 'Head'))

        def com(onde, osso):
            poe(P.saida, ('espinho', onde, .03, osso))
            va._ABERTO.clear()
            m, _, s = va._abrir(pj.ProjetoExportado(P.pasta, leitura=True), 'principal', False)
            W = np.tile(E.bind, (20, 1, 1, 1))
            W[6:14, E.id('Head'), :3, 3] += ombro - cabeca                      # a cabeça desce até o ombro em 8 quadros
            return len(contato._peca_nova(m)), contato.medir(s, W, np.ones((20, len(m.nomes)), bool)).get('peca nova dentro de cabeca')
        n, x = com(ombro, 'Spine1')
        assert n and x[0] > 5 and x[1] in range(6, 14) and x[2] == 40, (n, x)
        n, x = com(cabeca, 'Spine1')
        assert n and x[0] < .1, ('a gola que já nasce dentro da cabeça não conta', x)
        assert com(ombro, 'L_Hand')[0] == com(ombro, 'Head')[0] == 0, 'no braço os pares do corpo já a conferem, e na cabeça ela mora'
    va._ABERTO.clear()


def teste_contato_e_por_lado_e_por_duracao():
    """Só o pior dos dois lados era comparado, e só a fundura: o braço direito dentro da coxa passava porque no original o esquerdo já entrava."""
    r = lambda **l: nada(contato={'braco dentro de perna': {k: (cm, 5, pct, k.upper() + '_Hand', pele) for k, (cm, pct, pele) in l.items()}})
    with patch.object(va, '_regua', lambda: {'todas': {'braco dentro de perna': [0, 2, 9, 11], 'braco dentro de perna: pele': [0, 0, 3, 10]}}):
        julga = lambda n, o: [(x['osso'], x['defeito']) for x in va.julgar(n, o, 'magia')]
        assert julga(r(l=(14, 50, 0), r=(20, 50, 0)), r(l=(14, 50, 0), r=(0, 0, 0))) == [('R_Hand', True)]
        assert julga(r(l=(10, 60, 0)), r(l=(10, 5, 0))) == [('L_Hand', False)], 'a mesma fundura, 12 vezes mais tempo: para conferir'
        assert julga(r(l=(10, 60, 45)), r(l=(10, 60, 0))) == [('L_Hand', True)], 'a mesma fundura, e agora quase metade do braço está lá dentro'
        assert julga(r(l=(10, 60, 45)), r(l=(10, 60, 40))) == []


def teste_estalo_de_um_quadro():
    """A mão sai 80 cm do lugar num quadro e volta no outro. O passo do quadro vizinho é igual, e por isso o `tranco` não via."""
    with pessoa() as E, patch.object(va, '_regua', lambda: {'todas': {'estalo mao': [0, 0, 5, 30], 'estalo corpo': [0, 0, 1, 5]}}):
        S = pele(E, corpo(E))
        parado, W = medida(S, mexe(E, 'L_Hand', [], 0)), mexe(E, 'L_Hand', [30], (0, -.8, 0))
        r = medida(S, W)
        assert abs(r['estalo']['mao_l'][0] * S.escala - 80) < 1 and r['estalo']['mao_l'][1] == 30, r['estalo']
        assert [(x['chave'], x['defeito'], x['quadro']) for x in va.julgar(r, parado, 'magia')] == [('estalo mao', True, 30)]
        assert va.julgar(r, r, 'magia') == []
        soco = mexe(E, 'L_Hand', [], 0)
        soco[:, E.id('L_Hand'), 1, 3] -= np.interp(np.arange(60), [20, 23, 32], [0, .8, 0])
        assert medida(S, soco)['estalo']['mao_l'][0] == 0, 'golpe rápido não é estalo'
        corre = mexe(E, 'L_Hand', [], 0)
        corre[:, E.id('L_Hand'), 0, 3] += np.linspace(0, 8, 60)                                # 14 cm por quadro: o estalo no meio do golpe passava, só se via com a mão parada
        limpo = medida(S, corre)
        corre[30, E.id('L_Hand'), 1, 3] -= .5
        x, = [x for x in va.julgar(medida(S, corre), limpo, 'magia') if x['defeito']]
        assert limpo['estalo']['mao_l'][0] == 0 and (x['chave'], x['quadro']) == ('estalo mao', 30) and abs(x['valor'] * S.escala - 50) < 2, x
        depressa = mexe(E, 'L_Hand', [], 0)
        depressa[:, E.id('L_Hand'), 0, 3] += .8 * np.sin(np.arange(60) / 2)                    # 40 cm por quadro, dando a volta: aí o desvio de 30 cm não ganha do passo, mas sai do caminho
        limpo = medida(S, depressa)
        depressa[31, E.id('L_Hand'), 1, 3] -= .3
        assert [(x['chave'], x['quadro'], x['defeito']) for x in va.julgar(medida(S, depressa), limpo, 'magia')] == [('tranco mao', 31, False)]
        treme = mexe(E, 'L_Hand', slice(10, 50, 2), (0, -.2, 0))
        assert medida(S, treme)['estalo']['mao_l'][0] < 21 and not [x for x in va.julgar(medida(S, treme), parado, 'magia') if x['defeito']], 'tremor de vários quadros é intenção'
        W = mexe(E, 'L_Hand', [], 0)
        W[30, :, 0, 3] += .8
        assert [x['chave'] for x in va.julgar(medida(S, W), parado, 'magia') if x['defeito']] == ['estalo corpo'], 'o corpo inteiro pula de lado num quadro'


def _com(P, chave, valor):
    t = P.pasta / 'skin.toml'
    t.write_text(t.read_text().partition('\n[varredura.intencional]')[0] + f'\n[varredura.intencional]\n{json.dumps(chave)} = {json.dumps(valor, ensure_ascii=False)}\n')
    return pj.Projeto(P.pasta)


def teste_repete_so_o_que_mudou_e_diz_o_que_e_novo_e_o_que_sumiu():
    with skin(('Run', 'anim/run.anm'), ('Idle1', 'anim/idle1.anm')) as (P, E):
        r = va.varrer(P)
        assert (r['clipes'], r['quadros'], r['medidos'], r['achados'], r['lacunas']) == (2, 40, 2, [], []), 'dois arquivos iguais são medidos uma vez em cada versão'
        assert va.varrer(P)['medidos'] == 0
        _poe(P, E)
        r = va.varrer(P)
        novos = {x['chave'] for x in r['achados'] if x['mudou'] == 'novo'}
        assert r['medidos'] == 1 and novos and all(x['clipes'] == ['run'] for x in r['achados']), 'só o clipe que mudou é medido, e o defeito nasce com nome'
        assert {x['mudou'] for x in va.varrer(P)['achados']} == {''}, 'a segunda vez não repete como novidade'
        with patch.object(va.portao, 'ferramenta', lambda: 'outra regra'):
            assert not (r := va.varrer(P))['corrigidos'] and {x['mudou'] for x in r['achados']} == {''}, 'regra nova: o que muda no laudo não foi a skin que mudou'
        assert {x['mudou'] for x in va.varrer(P)['achados']} == {''}
        P.saida('anim/run.anm').unlink()
        r = va.varrer(P)
        assert r['achados'] == [] and {x['chave'] for x in r['corrigidos']} == novos
        assert 'corrigido' in '\n'.join(va.dizer(r, 'x'))


def teste_saida_cortada_e_ciclo_que_nao_fecha():
    """O E do dono acabava com o braço a um metro de onde a volta para o parado começa; no original as duas poses são a mesma."""
    arq = {c: f'anim/{c.lower()}.anm' for c in ('Spell3', 'Spell3_ToIdle', 'Idle1', 'Idle2', 'Run')}
    with skin(*arq.items(), trocas=[('Spell3', 'Idle1', 'Spell3_ToIdle'), ('Idle1', 'Run', .1), ('Idle2', 'Run', 0.)]) as (P, E):
        assert {tuple(x.split('/')[1][:-4] for x in k): round(v, 2) for k, v in grafo.trocas_de_clipe(P, 'principal').items()} == {
            ('spell3', 'spell3_toidle'): .2, ('spell3_toidle', 'idle1'): .2, ('idle1', 'run'): .1, ('idle2', 'run'): 0., ('run', 'idle1'): .2, ('idle2', 'idle1'): .2}, 'fora da tabela o motor mistura em 0,2 s'
        assert va.varrer(P)['achados'] == []
        fm.gravar_anm(P.saida(arq['Spell3']), *E.para_local(mexe(E, 'L_Hand', slice(12, 20), (.4, 0, 0), 20)), E.sk, 30.)
        L = {x['chave']: x for x in va.varrer(P)['achados']}
        x = L['fim de spell3']
        assert not x['defeito'] and x['quadro'] == 19 and 'spell3_toidle' in x['diz'] and 'mão esquerda' in x['diz'] and x['depois'][0::2] == ('spell3_toidle', 0) and x['valor'] > va.SALTO, x
        assert L['ciclo não fecha']['clipes'] == ['spell3'] and not {k for k in L if 'começo de' in k}
        P.saida(arq['Spell3']).unlink()
        fm.gravar_anm(P.saida(arq['Run']), *E.para_local(mexe(E, 'L_Hand', slice(0, 20), (.6, 0, 0), 20)), E.sk, 30.)
        L = {x['chave']: x['diz'] for x in va.varrer(P)['achados'] if 'não encosta' in x['diz']}
        assert L.keys() == {'começo de run', 'fim de run'} and 'idle1' in L['começo de run'] and 'idle2' in L['começo de run'], 'as duas trocas têm uma causa só; a outra é a volta ao parado'


def teste_golpe_que_nao_volta_ao_parado_novo():
    """O parado da skin foi refeito e um ataque ficou com o fim do parado antigo: a mão saltava 1 m na volta. O grafo não escreve essa troca, o motor é que a faz."""
    arq = {c: f'anim/{c.lower()}.anm' for c in ('Attack1', 'Attack2', 'Recall', 'Idle1')}
    with skin(*arq.items()) as (P, E):
        assert va.varrer(P)['achados'] == []
        novo = mexe(E, 'L_Hand', slice(0, 20), (.6, 0, 0), 20)
        for c in 'Idle1', 'Attack2':
            fm.gravar_anm(P.saida(arq[c]), *E.para_local(novo), E.sk, 30.)
        x, = [x for x in va.varrer(P)['achados'] if 'não encosta' in x['diz']]
        assert x['chave'] == 'fim de attack1' and 'idle1' in x['diz'] and '200 ms' in x['diz'] and not x['defeito'], 'o ataque refeito encosta, e o recall acaba com o campeão em outro lugar'


def teste_corrida_que_deixa_de_fechar_e_troca_que_so_existe_na_versao():
    """No fim da corrida o pé está a um passo do começo: por isso ela não contava como ciclo, e deixar de fechar passava calado."""
    def corre(E, falta=0.):
        W = np.tile(E.bind, (20, 1, 1, 1))
        W[:, E.id('L_Foot'), 1, 3] += .4 * np.sin(2 * np.pi * np.arange(20) / 20)
        W[:, E.id('L_Hand'), 1, 3] += np.linspace(0, falta, 20)
        return E.para_local(W)
    with skin(('Run', 'anim/run.anm'), ('Idle1', 'anim/idle1.anm'), trocas=[('Run', 'Idle1', .2)]) as (P, E):
        for f in 'run', 'idle1':
            fm.gravar_anm(P.orig(f'anim/{f}.anm'), *corre(E), E.sk, 30.)
        assert va.varrer(P)['achados'] == [], 'o passo que falta para fechar é o da própria corrida'
        fm.gravar_anm(P.saida('anim/run.anm'), *corre(E, .5), E.sk, 30.)
        x, = [x for x in va.varrer(P)['achados'] if x['chave'] == 'ciclo não fecha']
        assert x['clipes'] == ['run'] and 'mão esquerda' in x['diz'] and x['valor'] > 20
        com = {('anim/run.anm', 'anim/idle1.anm'): .2}
        with patch.object(grafo, 'trocas_de_clipe', lambda p, m, original=False: {} if original else com):
            assert any('run para idle1' in x and 'sem comparação' in x for x in va.varrer(P)['notas'])


def teste_o_que_mudou_e_dito_por_clipe_e_osso():
    """Um osso que sai da conta muda o nome do achado: o laudo dizia que o defeito velho foi corrigido e que nasceu outro."""
    g = lambda ossos, defeito=True, **casos: dict(chave='malha estica ' + '+'.join(ossos), tipo='malha estica', raizes=ossos, casos=casos, defeito=defeito, diz='')
    velho = [g(['casca', 'weapond'], idle3=240., dance=200.)]
    L = [g(['casca'], idle3=120., dance=190.)]
    assert va._comparar(L, velho, {'idle3', 'dance'}) == [] and L[0]['mudou'] == 'melhorou'
    L = [g(['casca'], idle3=240., dance=200., laugh=150.)]
    assert va._comparar(L, velho, {'idle3', 'dance', 'laugh'}) == [] and L[0]['mudou'] == 'piorou', 'o mesmo achado chegou a outro clipe'
    L = [g(['head'], run=240.)]
    fora, = va._comparar(L, velho, {'idle3', 'run'})
    assert L[0]['mudou'] == 'novo' and fora['clipes'] == ['idle3'], 'dance não foi medido agora: ninguém sabe se está corrigido'
    assert va._comparar(L, velho, {'run'}) == []
    # o mesmo tipo de achado no campeão e na sombra, ou dois que dividem um osso: sem mudança nenhuma o laudo dizia que os dois melhoraram
    chao = lambda chave, raizes=(), **casos: dict(chave=chave, tipo='corpo abaixo do chão', raizes=list(raizes), casos={k.replace('__', ':'): v for k, v in casos.items()}, defeito=False, diz='')
    dois = lambda: [chao('corpo abaixo do chão', run=9.), chao('sombra: corpo abaixo do chão', sombra__run=30.), chao('a', ['hand', 'weapon'], idle=8.), chao('b', ['hand', 'toe'], joke=8.)]
    assert va._comparar(L := dois(), dois(), {'run', 'sombra:run', 'idle', 'joke'}) == [] and {x['mudou'] for x in L} == {''}, [x['mudou'] for x in L]
    fora, = va._comparar(L := dois()[1:], dois(), {'run', 'sombra:run', 'idle', 'joke'})
    assert fora['chave'] == 'corpo abaixo do chão' and {x['mudou'] for x in L} == {''}, 'corrigido no campeão não é melhora na sombra'


def teste_arquivo_que_so_guarda_diferenca_se_conhece_pelo_conteudo():
    with skin(('Run', 'anim/run.anm'), ('Soma', 'anim/soma.anm')) as (P, E):
        T, R, S = E.para_local(np.tile(E.bind, (20, 1, 1, 1)))
        fm.gravar_anm(P.orig('anim/soma.anm'), T * 0, R * 0 + [0, 0, 0, 1], S, E.sk, 30.)
        r = va.varrer(P)
        assert r['clipes'] == 1 and r['achados'] == [] and any('1 arquivos guardam só a diferença' in x for x in r['notas']), r
        assert not E.aditivo(T, np.ones(len(E.nomes), bool))


def teste_a_categoria_e_a_do_clipe():
    assert va.categoria(['Spell3_ToRun'], 'zed_run_fast') == va.categoria(['Spell3_ToRun']) != 'corre_rapido' == va.categoria([], 'zed_run_fast') == va.categoria(['Xyz'], 'zed_run_fast')


def teste_a_faixa_da_riot_pesa_no_juizo():
    m = lambda cm: nada(contato={'braco dentro de perna': {'l': (cm, 5, 50 if cm else 0, 'L_Hand', 0)}})
    with patch.object(va, '_regua', lambda: {'magia': {'braco dentro de perna': [0, 2, 15, 32]}, 'todas': {'braco dentro de perna': [0, 2, 9, 11]}}):
        (a,), (b,), (c,) = (va.julgar(m(v), m(0), cat) for v, cat in ((14, 'magia'), (40, 'magia'), (14, 'categoria com poucos exemplos')))
        assert (a['defeito'], a['riot'], b['defeito'], c['defeito'], c['riot']) == (False, 15, True, True, 9), 'defeito é mais fundo que em 99% dos clipes da Riot daquela categoria'
    assert set(json.loads(va.REGUA.read_text())['categorias']) >= {'todas', 'corre', 'parado', 'ataque', 'magia', 'morte'}


def teste_o_que_nao_deu_para_ver_e_dito_e_trava():
    with skin(('Run', 'anim/run.anm'), ('Fora', 'assets/characters/x/skins/base/animations/x_fora.anm')) as (P, E):
        P.orig('assets/characters/x/skins/base/animations/x_fora.anm').unlink()
        P.saida('anim/run.anm').write_bytes(b'r3d2anmd' + bytes(40))
        r = va.varrer(P)
        assert len(r['lacunas']) == 2 and any('x_fora.anm não está no projeto' in x for x in r['lacunas']) and any('run: não medido na skin da versão' in x for x in r['lacunas']), r['lacunas']
        assert sum('NÃO VISTO' in x for x in va.dizer(r, 'x')) == 2 and r['clipes'] == 0
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                va.comando(P, SimpleNamespace(clipes=[], fotos=0, exigir=True))
                raise AssertionError('lacuna passou por aprovação')
            except SystemExit as e:
                assert e.code == 1


def teste_arquivo_que_ficou_com_as_trilhas_do_esqueleto_velho():
    """O osso mudou de pai e o .anm não foi reescrito: a peça sai do lugar. Reescrito, não acusa."""
    with skin() as (P, E):
        W = np.tile(E.bind, (20, 1, 1, 1))
        W[:, E.id('L_Foot'), 2, 3] += np.linspace(0, .4, 20)
        fm.gravar_anm(P.orig('anim/run.anm'), *E.para_local(W), E.sk, 30.)
        assert va.varrer(P)['achados'] == []
        fm.reparentar(P.orig('corpo.skl'), P.saida('corpo.skl'), {E.id('L_Foot'): E.id('Spine')})
        A = Esqueleto(P.novo('corpo.skl'))
        r = va.varrer(P)
        x, = r['achados']
        assert x['chave'] == 'sem conversão' and x['defeito'] and x['osso'] == 'L_Foot' and x['valor'] > 10, x
        fm.gravar_anm(P.saida('anim/run.anm'), *A.para_local(W), A.sk, 30.)
        assert va.varrer(P)['achados'] == [], 'com as trilhas no pai novo a pose é a mesma'


def teste_clipe_que_a_skin_trocou_de_arquivo_abre_dos_dois_lados():
    """A dança da sombra tocava um arquivo da skin base e passou a tocar um da skin. A varredura mandava ver com `./f folha`, e a linha de comando respondia que o clipe não existe."""
    with skin(('Dance', 'base/dance.anm'), ('Run', 'anim/run.anm')) as (P, E):
        b = fm.ler_bin(P.orig('g.bin'))
        for x in fm.percorrer(b.entradas[0]):
            if x.dado == 'base/dance.anm':
                x.dado = 'anim/nova.anm'
        fm.campo(b.entradas[0], 'mClipDataMap').dado.append((H('Criado'), _clipe('anim/criado.anm')))
        fm.gravar_bin(P.saida('g.bin'), b)
        for nome in 'nova', 'criado':
            fm.gravar_anm(P.saida(f'anim/{nome}.anm'), *E.para_local(mexe(E, 'L_Hand', slice(0, 20), (.1, 0, 0), 20)), E.sk, 30.)
        r = va.varrer(P)
        assert (r['clipes'], r['lacunas']) == (3, []) and {x['par'] for x in r['achados'] if x['clipe'] == 'nova'} <= {'dance'}, r['lacunas']
        va._ABERTO.clear()
        assert 'erro' not in va._clipe(pj.ProjetoExportado(P.pasta, leitura=True), 'principal', 'nova', False)
        assert 'erro' not in (r := va._clipe(P, 'principal', 'dance', True)), r                  # o original ficava aberto com a lista de clipes da versão, e o que só ele toca "não existia"
        nosso, dela = Modelo(P, textura=False), Modelo(P, original=True, textura=False)
        assert nosso.arquivo('nova') == 'anim/nova.anm' and dela.arquivo('nova') == 'base/dance.anm' and dela.arquivo('dance') == nosso.arquivo('dance') == 'base/dance.anm'
        assert np.abs(nosso.matrizes('nova') - dela.matrizes('nova')).max() > .09 and nosso.mostra('nova', [0]).shape == dela.mostra('nova', [0]).shape
        try:
            dela.matrizes('criado')
        except SystemExit as x:
            assert 'a skin criou' in str(x)
        else:
            raise AssertionError('clipe sem original comparado com outro')
        pede = lambda comando, c: cli.conferir_pedido(P, SimpleNamespace(comando=comando, modelo='principal', clipes=[c]))
        for comando in 'folha', 'video', 'tela', 'revisar':
            pede(comando, 'nova:3')
        for comando, c in ('folha', 'nao_ha'), ('arcos', 'nova'):
            try:
                pede(comando, c)
            except SystemExit:
                continue
            raise AssertionError(f'{comando} aceitou {c}')
        with contextlib.redirect_stdout(io.StringIO()):
            va.comando(P, SimpleNamespace(clipes=['nova'], fotos=0, exigir=False))


def teste_a_folha_mostra_cada_estado_das_pecas_pelo_lado_que_se_ve():
    """A pele do corpo de dentro saía pelas costas do traje em nove clipes. Medida nenhuma separa isso do que a Riot faz com cabelo e saia, e nenhuma foto do ciclo mostrava as costas com o traje aberto."""
    with skin(('Run', 'anim/run.anm'), ('Dance', 'anim/dance.anm')) as (P, E):
        W = np.tile(E.bind, (20, 1, 1, 1))
        W[9:12] = em_torno(rot((1, 0, 0), 50), W[0, E.id('Spine1'), :3, 3]) @ W[9:12]                         # curva para a frente: é aí que a câmera, que olha de cima, vê as costas
        fm.gravar_anm(P.saida('anim/dance.anm'), *E.para_local(W), E.sk, 30.)

        def aparencias(m, clipe, quadros):
            v = np.ones((len(quadros), len(m.nomes)), bool)
            if m.arquivo(clipe) == 'anim/dance.anm':
                v[5:, m.nomes.index('fita')] = False
                v[18:] = False
            return [v]
        with patch.object(Modelo, 'aparencias', aparencias):
            todas, sem = va._lados(pj.ProjetoExportado(P.pasta, leitura=True))                              # o estado em que não se vê nada fica de fora
            assert all(todas[2]) and sum(sem[2]) == len(sem[2]) - 1, 'primeiro o que dura mais, depois o que descobre o que a fita tapava'
            L = {lado: x for lado, *x in sem[1]}
            assert L['costas'][0] == 'dance' and 9 <= L['costas'][1] < 12 and L['costas'][2] == 180 and not 9 <= L['peito'][1] < 12 and L['peito'][2] == 0, L
            with contextlib.redirect_stdout(io.StringIO()) as s:
                va.comando(P, SimpleNamespace(clipes=[], fotos=1, exigir=False))
        with Image.open(P.trabalho / 'aparencias.png') as im:
            assert im.size == (4 * 390, 2 * 390) and 'cada estado das peças (2)' in s.getvalue()


def teste_quadro_em_que_nada_aparece_ainda_vira_foto():
    """A sombra some inteira nos emotes, e a média de nenhum ponto enchia de NaN a malha que vai para a folha."""
    with skin() as (P, E), warnings.catch_warnings():
        warnings.simplefilter('error')
        m = Modelo(P, original=True, textura=False)
        m.tex, vis = [], np.ones((4, len(m.nomes)), bool)
        vis[1, 0], vis[2:] = False, False
        X = np.load(m.salvar(P.trabalho / 'foto.npz', m.poses('run', range(4)), vis)['npz'])['P']
        assert np.isfinite(X).all() and np.ptp(X[0], axis=0).max() > 1 and np.ptp(X[1], axis=0).max() > .01 and np.ptp(X[2:], axis=1).max() < 1e-5


def teste_foco_num_osso_sem_pele_fica_na_junta():
    """`./f folha --foco Root_lower` saía vazia e sem aviso: nenhum vértice é mais dele que dos outros, e o centro da foto era a média de nada."""
    with skin() as (P, E):
        _poe(P, E)
        m = Modelo(P, textura=False)
        q, W = [0, 8], E.fk(*fm.ler_anm(P.novo('anim/run.anm'), E.sk)[:3])
        X, tem = m.poses('run', q), {b: ((m.ossos == E.id(b)) * m.w).sum(1).max() > .5 for b in E.nomes}
        sem, com = next(b for b in E.nomes if not tem[b]), next(b for b in E.nomes if tem[b])
        assert np.allclose(m.centro(sem, 'run', q, X), W[q, E.id(sem), :3, 3], atol=1e-4)
        assert np.isfinite(m.centro(com, 'run', q, X)).all()


def teste_pisar_nao_prende_o_pe_com_o_corpo_embaixo_do_chao():
    """No nascer e no fim do R o corpo sai do chão. Preso no chão com a bacia abaixo dele, o pé levava a perna para cima das costas."""
    with pessoa() as E:
        onde = lambda o: E.bind[E.id(o), :3, 3]
        s = _esferas(E, ('L_Foot', onde('L_Foot'), .05), ('R_Foot', onde('R_Foot'), .05), ('Spine1', onde('Spine1'), .15))
        def pisa(z):
            W = np.tile(E.bind, (60, 1, 1, 1))
            W[:, 1:, 2, 3] += z[:, None]
            a = Animador(E, E.para_local(W), dict(perna=['{}_Hip', '{}_Knee', '{}_Foot']))
            return W, contato.pisar(a, s).W
        baixo = lambda W, l: s.posar(W, s.parte(f'^{l}_Foot$'))[..., 2].min(1)
        for l in 'LR':
            W, N = pisa(np.interp(np.arange(60), [0, 20], [-1.4, 0]))
            pe, quadril = E.id(f'{l}_Foot'), E.id(f'{l}_Hip')
            assert np.abs(N[:12, pe, :3, 3] - W[:12, pe, :3, 3]).max() < .01 and (N[:, pe, 2, 3] < N[:, quadril, 2, 3]).all(), 'com o corpo embaixo do chão a perna fica como veio'
            assert np.linalg.norm(np.diff(N[:, pe, :3, 3], axis=0), axis=1).max() < .2 and baixo(N, l)[24:].min() > -.005, 'e chega ao chão sem pulo'
            W, N = pisa(np.interp(np.arange(60), [20, 25, 35, 40], [0, -.12, -.12, 0]))
            assert baixo(W, l).min() < -.11 and baixo(N, l).min() > -.005, 'pé que só afunda continua subindo até o chão'


def teste_de_proposito_so_com_motivo_no_skin_toml():
    with skin() as (P, E):
        _poe(P, E)
        r = va.varrer(P)
        assert va.pendentes(r)
        t = P.pasta / 'skin.toml'
        t.write_text(t.read_text() + '\n[varredura.intencional]\n' + ''.join(re.search(r'intencional\]: (.+)', s)[1].replace('...', 'o braço é de borracha, pedido do dono') + '\n' for s in va.dizer(r, 'x', True) if 'se este é' in s))
        r = va.varrer(pj.Projeto(P.pasta))
        assert not va.pendentes(r) and r['achados'] and any('braço é de borracha' in x for x in va.dizer(r, 'x', True)), 'aceito não trava, mas o dono ouve'
        L = [dict(chave='malha estica', clipe=c, valor=v, defeito=True, excesso=1., diz='', ossos=['L_Hand']) for c, v in (('run', 100.), ('run', 400.), ('idle1', 90.))]
        a, b = va.agrupar(L, {'malha estica hand': dict(ate=120, clipes=['run'], motivo='é assim')})
        assert (a['aceito'], a['casos'], b['aceito'], b['casos']) == (None, {'run': 400., 'idle1': 90.}, 'é assim', {'run': 100.}), 'vale no clipe e até o valor declarados: pior ou noutro clipe é defeito'
        assert any('não vale sem' in x for x in va.varrer(_com(P, 'malha estica hand', 'só o motivo'))['notas'])


def _args(p, **k):
    return SimpleNamespace(**(dict(projeto=str(p), desde=None, etapa=None, extra=[], rascunho=False) | k))


def teste_construir_avisa_na_hora_e_nao_cai_por_causa_da_varredura():
    with skin() as (P, E):
        def roda(estado_do_catalogo='ok', **k):
            s = io.StringIO()
            with contextlib.redirect_stdout(s), patch.object(integral, 'consultar', lambda p: dict(estado=estado_do_catalogo, motivo='sem registro')):
                construcao.construir(_args(P.pasta, **k))
            return s.getvalue()
        assert 'varredura: 1 clipes e 20 quadros' in roda()
        _poe(P, E)
        s = roda()
        assert 'DEFEITO novo' in s and '[' in s and len(s.splitlines()) < 12, s
        assert 'varredura' not in roda(rascunho=True) and 'varredura' not in roda(log=io.StringIO()), 'rascunho e cópia de ensaio não são versão'
        assert 'inconclusiva, catálogo: sem registro' in roda('inconclusivo'), 'sem registro no catálogo nada é comparado'
        with patch.object(va, 'varrer', lambda p: 1 / 0):
            s = roda()
        assert 'NÃO RODOU' in s and 'ZeroDivisionError' in s and 'próximo:' in s


if __name__ == '__main__':
    from testes.teste_base import uma
    raise SystemExit(any([uma(n[6:], f).startswith('REPROVADO') for n, f in list(globals().items()) if n.startswith('teste_')]))
