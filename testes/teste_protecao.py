"""Regiões protegidas e regressões de movimento em geometria e poses sintéticas. Sem cliente, render ou projeto real."""
import io
import json
import shutil
import struct
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from forja import estado, formatos as fm, funcional, investiga as inv, portao, protecao
from forja.decisao import exemplo
from forja.esqueleto import Esqueleto, base_jogo, mover, para_jogo, quat, rot
from forja.projeto import Projeto

RUN = 'anim/run.anm'
from testes.catalogo_sintetico import base_sintetica, png


def criar(p):
    """Arraia da Forja com o apêndice em submesh própria: `corpo` (osso Spine) e `cauda` (Tentacle1 a 6)."""
    p = exemplo.criar(p)
    f = p / 'original/corpo.skn'
    d = fm.ler_skn(f)
    n = int((d['v']['b'][:, 0] == 1).sum())
    i = int((d['idx'].reshape(-1, 3).max(1) < n).sum()) * 3
    fm.gravar_skn(f, [('corpo', 0, n, 0, i), ('cauda', n, len(d['v']) - n, i, len(d['idx']) - i)], d['idx'], d['v'])
    return p


def malha(P, muda):
    """Grava uma malha nova a partir da original: `muda(subs, idx, v)` altera no lugar ou devolve outra."""
    d = fm.ler_skn(P.orig('corpo.skn'))
    r = muda(d['subs'], d['idx'], d['v']) or (d['subs'], d['idx'], d['v'])
    fm.gravar_skn(P.saida('corpo.skn'), *r)


def clipe(P, muda):
    E = Esqueleto(P.novo('corpo.skl'))
    T, R, S, fps, _ = fm.ler_anm(P.orig(RUN), E.sk)
    T, R, S = muda(E, T, R, S) or (T, R, S)
    fm.gravar_anm(P.saida(RUN), T, R, S, E.sk, fps)


def compara(P, **campos):
    z = dict(nome='cauda', modelo='principal', submeshes=['cauda'], clipes={'run': RUN}, compara=list(protecao.COMPARA)) | campos
    r = protecao.comparar(P.orig, P.novo, P.modelos()['principal'], z)
    return r['estado'], r['detalhe']


def limpar(P):
    shutil.rmtree(P.pacote, ignore_errors=True)


def teste_regiao_preservada_enquanto_o_resto_muda():
    with TemporaryDirectory() as t:
        P = Projeto(criar(Path(t) / 'a'))
        assert compara(P)[0] == 'ok'

        def outra_ordem(subs, idx, v):
            # O corpo muda de forma e os vértices da cauda são embaralhados: a região é a mesma.
            n, i = subs[0][2], subs[0][4]
            v = v.copy()
            v['p'][:n] *= 1.1
            o = np.random.default_rng(0).permutation(len(v) - n)
            volta = np.argsort(o)
            v[n:] = v[n:][o]
            idx = idx.copy()
            idx[i:] = volta[idx[i:] - n] + n
            return subs, idx, v
        malha(P, outra_ordem)
        assert compara(P)[0] == 'ok', compara(P)
        assert compara(P, submeshes=None, ossos=['Tentacle3', 'Tentacle4'])[0] == 'ok'
        assert compara(P, nome='corpo', submeshes=['corpo'])[0] == 'mudou'


def teste_cada_dimensao_da_regiao_acusa():
    with TemporaryDirectory() as t:
        P = Projeto(criar(Path(t) / 'a'))

        def desloca(subs, idx, v):
            v['p'][-20:] += 1.                                  # 1 cm nas unidades do jogo

        def fura(subs, idx, v):
            (a, b) = subs
            return [a, (*b[:4], b[4] - 30)], idx[:-30], v

        def acrescenta(subs, idx, v):
            a, b = subs
            w = v[-3:].copy()
            w['p'] += para_jogo([.3, 0, 0]).astype('f4')
            return [a, (b[0], b[1], b[2] + 3, b[3], b[4] + 3)], np.r_[idx, np.arange(3) + len(v)], np.r_[v, w]

        def troca_peso(subs, idx, v):
            v['b'][-40:, :2] = 1

        for muda, palavra in ((desloca, 'forma'), (fura, 'triângulos'), (acrescenta, 'forma'), (troca_peso, 'pesos')):
            limpar(P)
            malha(P, muda)
            e, d = compara(P)
            assert e == 'mudou' and palavra in d, (muda.__name__, e, d)

        limpar(P)
        im = fm.ler_tex(P.orig('pele.tex')).copy()
        im[106:112, 62:67, :3] = 255
        fm.gravar_tex(P.saida('pele.tex'), im, P.orig('pele.tex'))
        e, d = compara(P)
        assert e == 'mudou' and 'cor' in d, d
        assert compara(P, compara=['forma', 'pesos', 'movimento'])[0] == 'ok'

        limpar(P)
        clipe(P, lambda E, T, R, S: R.__setitem__((40, E.id('Tentacle2')), quat(rot((1, 0, 0), 20.))))
        e, d = compara(P)
        assert e == 'mudou' and 'quadro 40' in d, d
        limpar(P)
        clipe(P, lambda E, T, R, S: (T[:-5], R[:-5], S[:-5]))
        assert compara(P)[0] == 'mudou'


def teste_ancora_separa_heranca_de_movimento_proprio():
    with TemporaryDirectory() as t:
        P = Projeto(criar(Path(t) / 'a'))
        clipe(P, lambda E, T, R, S: R.__setitem__((slice(None), E.id('Spine')), quat(rot((1, 0, 0), np.full(len(R), 15.)))))
        assert compara(P)[0] == 'mudou'
        assert compara(P, ancora='Spine')[0] == 'ok', compara(P, ancora='Spine')


def teste_ausencia_declarada_nao_e_falha_de_selecao():
    with TemporaryDirectory() as t:
        P = Projeto(criar(Path(t) / 'a'))
        motivo = 'o dono pediu para tirar a cauda nesta versão'
        assert compara(P, ausente=motivo)[0] == 'mudou'          # declarada, mas continua lá

        def tira(subs, idx, v):
            a, b = subs
            return [a, (b[0], a[2], 0, a[4], 0)], idx[:a[4]], v[:a[2]]
        malha(P, tira)
        e, d = compara(P)
        assert e == 'inconclusiva' and 'vazia' in d, (e, d)
        assert compara(P, ausente=motivo)[0] == 'ausente'
        # Nome que não existe é erro do seletor, com ou sem declaração.
        for z in (dict(submeshes=['caudda']), dict(ossos=['Tentacle99'])):
            assert compara(P, **z)[0] == compara(P, **z, ausente=motivo)[0] == 'inconclusiva'


def teste_arma_passada_a_outra_submalha_nao_e_retirada():
    """A arma muda de submalha, com ou sem 1 mm de deslocamento: a região declarada `ausente` continua na malha."""
    from testes.teste_integral import boneco
    respostas = {}
    for mm in (0, 1):
        with TemporaryDirectory() as t:
            P, _ = boneco(Path(t) / 'a')

            def passa(subs, idx, v):
                L = list(subs)
                k = next(i for i, x in enumerate(L) if x[0] == 'arma_r')
                arma, rosto = L[k], L[k + 1]
                v['p'][arma[1]:arma[1] + arma[2], 2] += .1 * mm                     # unidades do jogo: 1 = 1 cm
                L[k:k + 2] = [(arma[0], arma[1], 0, arma[3], 0), (rosto[0], arma[1], arma[2] + rosto[2], arma[3], arma[4] + rosto[4])]
                return L, idx, v
            malha(P, passa)
            respostas[f'{mm} mm'] = compara(P, nome='arma', submeshes=['arma_r'], clipes={}, compara=['forma', 'pesos', 'cor'],
                                            ausente='o dono pediu a mao vazia nesta versao, sem a arma sintetica')
    assert all(e == 'mudou' for e, _ in respostas.values()), respostas


def teste_versao_invalida_e_inconclusiva():
    with TemporaryDirectory() as t:
        P = Projeto(criar(Path(t) / 'a'))
        fim = fm.ler_skn(P.orig('corpo.skn'))['v'][-1:]
        ruim = fim.copy()
        ruim['p'] = np.nan                                      # o núcleo não grava isto: vem de arquivo corrompido
        P.saida('corpo.skn').write_bytes(P.orig('corpo.skn').read_bytes().replace(fim.tobytes(), ruim.tobytes()))
        e, d = compara(P)
        assert e == 'inconclusiva' and ('inválido' in d or 'finita' in d), (e, d)
        limpar(P)
        P.saida('corpo.skn').write_bytes(b'lixo')
        assert compara(P)[0] == 'inconclusiva'
        limpar(P)
        assert compara(P, clipes={'run': 'anim/nao_existe.anm'})[0] == 'inconclusiva'
        # Escondida em todos os quadros das duas versões: a diferença é zero e não prova nada.
        E = Esqueleto(P.orig('corpo.skl'))
        T, R, S, fps, _ = fm.ler_anm(P.orig(RUN), E.sk)
        S[:, E.id('Tentacle1')] = 1e-4
        fm.gravar_anm(P.orig(RUN), T, R, S, E.sk, fps)
        e, d = compara(P)
        assert e == 'inconclusiva' and 'encolhida' in d, (e, d)


def teste_cor_sem_triangulo_inteiro_e_inconclusiva():
    """Dois vértices na cabeça e um fora em cada triângulo: há seleção e não há nenhum texel dela."""
    with TemporaryDirectory() as t:
        P = Projeto(criar(Path(t) / 'a'))
        d = fm.ler_skn(P.orig('corpo.skn'))
        corpo, cauda = d['subs']
        livres, F = set(range(cauda[1], cauda[1] + cauda[2])), []
        for f in d['idx'][cauda[3]:].reshape(-1, 3).tolist():
            if livres.issuperset(f):
                livres -= set(f)
                F.append(f)
        F = np.array(F)
        E = Esqueleto(P.orig('corpo.skl'))
        v = d['v']
        v['w'][cauda[1]:] = [1, 0, 0, 0]
        v['b'][F[:, :2], 0], v['b'][F[:, 2], 0] = E.id('Head'), E.id('Spine')
        fm.gravar_skn(P.orig('corpo.skn'), [corpo, (*cauda[:4], F.size)], np.r_[d['idx'][:cauda[3]], F.ravel()], v)
        im = fm.ler_tex(P.orig('pele.tex')).copy()
        im[..., :3] = 255
        fm.gravar_tex(P.saida('pele.tex'), im, P.orig('pele.tex'))
        z = dict(submeshes=['cauda'], ossos=['Head'])
        e, detalhe = compara(P, **z, compara=['cor'])
        assert e == 'inconclusiva' and 'cor não foi medida' in detalhe, (e, detalhe)
        assert compara(P, **z, compara=['forma', 'pesos'])[0] == 'ok'
        assert protecao.preparar(P, P.orig, [dict(nome='x', submeshes=['cauda'], ossos='^Head$')], [])[1]       # já se sabe antes de editar


def teste_cor_acompanha_a_uv_que_repete():
    with TemporaryDirectory() as t:
        P = Projeto(criar(Path(t) / 'a'))
        d = fm.ler_skn(P.orig('corpo.skn'))
        corpo, cauda = d['subs']
        n, i = cauda[1], cauda[3]

        def triangulo(*uv):
            v = d['v'][:n + 3].copy()
            v['uv'][n:] = uv
            fm.gravar_skn(P.orig('corpo.skn'), [corpo, ('cauda', n, 3, i, 3)], np.r_[d['idx'][:i], [n, n + 1, n + 2]], v)

        def pinta(colunas):
            im = np.zeros_like(fm.ler_tex(P.orig('pele.tex')))
            fm.gravar_tex(P.orig('pele.tex'), im, P.orig('pele.tex'))
            im[:, colunas, :3] = 255
            fm.gravar_tex(P.saida('pele.tex'), im, P.orig('pele.tex'))
            return compara(P, compara=['cor'])[0]
        for volta in (0, -2):                                   # a mesma região, uma volta à frente ou duas atrás
            triangulo((.75 + volta, .1), (1.25 + volta, .1), (1.25 + volta, .9))
            assert pinta(slice(0, 32)) == pinta(slice(96, 128)) == 'mudou'
            assert pinta(slice(40, 90)) == 'ok'
        triangulo((.5, .1), (1., .1), (1., .9))                 # encostar no limite não é atravessar
        assert pinta(slice(0, 60)) == 'ok' and pinta(slice(100, 128)) == 'mudou'
        triangulo((0, .1), (40, .1), (40, .9))
        assert pinta(slice(0, 32)) == 'inconclusiva'


def teste_cor_com_textura_de_outro_tamanho():
    """A textura da Annie original tem 512 e sem alfa; a da skin nova, 1024. A proteção do rosto ficava inconclusiva para sempre. Cor igual passa, cor diferente reprova, e só o que não se lê fica sem resposta."""
    with TemporaryDirectory() as t:
        P = Projeto(criar(Path(t) / 'a'))
        cor = lambda: compara(P, compara=['cor'])
        im = fm.ler_tex(P.orig('pele.tex')).copy()
        im[..., 3] = 255
        fm.gravar_tex(P.orig('pele.tex'), im, P.orig('pele.tex'))
        maior, menor = im.repeat(2, 0).repeat(2, 1), im.reshape(64, 2, 64, 2, 4).mean((1, 3))
        grava = lambda a, modelo=P.orig('pele.tex'): fm.gravar_tex(P.saida('pele.tex'), a, modelo)
        for a in (maior, menor, maior[:, ::2]):                                         # maior, menor e com outra proporção
            grava(a)
            assert cor()[0] == 'ok', (a.shape, cor())
        for a, (y, x) in ((maior, (slice(212, 224), slice(124, 134))), (menor, (slice(53, 56), slice(31, 34)))):
            a = a.copy()
            a[y, x, :3] = 255                                                           # o mesmo borrão branco que reprova no tamanho original
            grava(a)
            assert cor()[0] == 'mudou' and 'cor: ' in cor()[1], (a.shape, cor())
        # Sem alfa no formato (BC1), a textura é opaca: igual a alfa 255, e diferente de uma região que ficou transparente.
        bc1 = Path(t) / 'bc1.tex'
        bc1.write_bytes(struct.pack('<4sHH4B', b'TEX\0', 4, 4, 0, 10, 0, 0) + bytes(8))
        liso = np.full((128, 128, 4), (90, 40, 120, 255), np.uint8)
        fm.gravar_tex(P.orig('pele.tex'), liso, bc1)
        assert fm.ler_tex(P.orig('pele.tex')).shape == (128, 128, 3)
        bgra = struct.pack('<4sHH4B', b'TEX\0', 1, 1, 0, 20, 0, 0) + bytes(4)
        (Path(t) / 'bgra.tex').write_bytes(bgra)
        for alfa, quer in ((255, 'ok'), (0, 'mudou')):
            grava(liso.repeat(2, 0).repeat(2, 1) * [1, 1, 1, 0] + [0, 0, 0, alfa], Path(t) / 'bgra.tex')
            assert fm.ler_tex(P.novo('pele.tex')).shape == (256, 256, 4) and cor()[0] == quer, (alfa, cor())
        P.saida('pele.tex').write_bytes(bgra[:10])
        assert cor()[0] == 'inconclusiva' and 'ilegível' in cor()[1], cor()


def teste_selecao_trocada_nao_passa_por_correspondencia():
    with TemporaryDirectory() as t:
        P = Projeto(criar(Path(t) / 'a'))
        n = fm.ler_skn(P.orig('corpo.skn'))['subs'][0][2]

        def inverte(subs, idx, v):                              # os mesmos ossos passam a segurar a outra ponta da cauda
            for c in 'bw':
                v[c][n:] = v[c][n:][::-1].copy()
        z = dict(ossos=['Tentacle1', 'Tentacle2'])
        malha(P, inverte)
        for c in (['forma'], ['forma', 'cor'], ['movimento']):
            e, d = compara(P, **z, compara=c)
            assert e == 'inconclusiva' and 'não é a mesma' in d, (c, e, d)
        assert compara(P, **z)[0] == 'mudou'                    # com os pesos na conta, a diferença é medida

        def inverte_e_embaralha(subs, idx, v):                  # sem a ordem do arquivo, quem casa é a posição
            inverte(subs, idx, v)
            o = np.random.default_rng(0).permutation(len(v) - n)
            v[n:] = v[n:][o]
            idx[subs[0][4]:] = np.argsort(o)[idx[subs[0][4]:] - n] + n
        malha(P, inverte_e_embaralha)
        assert compara(P, **z, compara=['forma'])[0] == 'inconclusiva'

        malha(P, lambda subs, idx, v: ([('corpo', 0, len(v), 0, len(idx)), ('cauda', len(v), 0, len(idx), 0)], idx, v))
        e, d = compara(P, submeshes=None, ossos=['Tentacle4'])  # igual em tudo, mas desenhada pelo material do corpo
        assert e == 'inconclusiva', (e, d)

        def leva(subs, idx, v):
            v['b'][n:, 0], v['w'][n:] = 1, [1, 0, 0, 0]
        malha(P, leva)
        e, d = compara(P, compara=['movimento'])
        assert e == 'mudou' and 'levada por spine' in d, (e, d)

        malha(P, lambda subs, idx, v: v['uv'].__setitem__(slice(n, None), v['uv'][n:] - .3))
        e, d = compara(P, compara=['cor'])
        assert e == 'mudou' and 'UV' in d, (e, d)


def com_grafo(P, destino, **variantes):
    """Grafo com {variante: (arquivo, quadros por segundo do jogo ou None)}."""
    C, H = fm.nu.Campo, fm.H
    clipes = []
    for nome, (anm, fps) in variantes.items():
        d = [C(H('mAnimationResourceData'), 131, [C(H('mAnimationFilePath'), 16, anm)], H('AnimationResourceData'))]
        clipes.append((H(nome), C(0, 130, d + ([C(H('mTickDuration'), 10, 1 / fps)] if fps else []), H('AtomicClipData'))))
    mapa = C(H('mClipDataMap'), 134, clipes, chave=17, item=130)
    destino.write_bytes(fm.nu.bin_gravar(3, [], [(2, H('animationGraphData'), [mapa])], b''))
    P.modelos()['principal']['bin_anim'] = 'a.bin'


def teste_relogio_e_o_do_grafo():
    with TemporaryDirectory() as t:
        P = Projeto(criar(Path(t) / 'a'))
        E = Esqueleto(P.orig('corpo.skl'))
        T, R, S = (x[:31] for x in fm.ler_anm(P.orig(RUN), E.sk)[:3])
        taxa = lambda destino, fps: fm.gravar_anm(destino, T, R, S, E.sk, fps)
        taxa(P.orig(RUN), 30.)
        taxa(P.saida(RUN), 60.)
        e, d = compara(P)
        assert e == 'mudou' and 'não declara o grafo' in d, d       # sem grafo, resta a taxa do arquivo

        com_grafo(P, P.orig('a.bin'), Run=(RUN, None), RunLento=(RUN, 20.))
        assert compara(P)[0] == 'ok', compara(P)                # 31 poses e tique iguais: ANM de 30 para 60 não muda o tempo
        com_grafo(P, P.saida('a.bin'), Run=(RUN, 30.), RunLento=(RUN, 20.))
        assert compara(P)[0] == 'ok', compara(P)                # escrever o padrão também não
        com_grafo(P, P.saida('a.bin'), Run=(RUN, 30.), RunLento=(RUN, 20.), Outra=(RUN, 50.))
        e, d = compara(P)
        assert e == 'mudou' and 'passou a tocar' in d and '50' in d and d.count('variante') == 1, (e, d)

        taxa(P.saida(RUN), 30.)
        com_grafo(P, P.saida('a.bin'), Run=(RUN, 50.), RunLento=(RUN, 20.))
        e, d = compara(P)
        assert e == 'mudou' and 'a 30 quadros por segundo e passou a tocar a 50' in d and d.count('variante') == 1, (e, d)
        com_grafo(P, P.saida('a.bin'), Run=(RUN, None), RunLento=(RUN, 25.))
        assert f"{fm.H('RunLento'):08x}" in compara(P)[1]       # a maioria a 30 não esconde a variante que mudou
        com_grafo(P, P.saida('a.bin'), Run=('anim/outro.anm', None), RunLento=(RUN, 20.))
        assert 'passou a tocar nada deste arquivo' in compara(P)[1]
        P.saida('a.bin').write_bytes(b'lixo')
        assert compara(P)[0] == 'inconclusiva'

        com_grafo(P, P.orig('a.bin'), Run=('anim/outro.anm', None))
        com_grafo(P, P.saida('a.bin'), Run=('anim/outro.anm', None), Nova=(RUN, 50.))
        assert compara(P)[0] == 'mudou'                         # ninguém tocava, agora toca
        com_grafo(P, P.saida('a.bin'), Run=('anim/outro.anm', None))
        taxa(P.saida(RUN), 60.)
        e, d = compara(P)                                       # ninguém toca nas duas: a taxa do arquivo não vira relógio, e o resultado diz
        assert e == 'ok' and 'nenhuma variante do grafo toca run' in d, (e, d)
        com_grafo(P, P.orig('a.bin'), Run=(RUN, None), RunLento=(RUN, 20.))

        ok, erros = protecao.preparar(P, P.orig, [dict(nome='cauda', submeshes=['cauda'])], ['run'])
        assert not erros and ok[0]['relogio'] == {'run': {f"{fm.H('Run'):08x}": 30., f"{fm.H('RunLento'):08x}": 20.}}
        guarda = Path(t) / 'guarda'
        assert 'a.bin' in protecao.congelar(P, P.orig, ok, guarda)
        com_grafo(P, P.saida('a.bin'), Run=(RUN, 50.), RunLento=(RUN, 20.))
        assert protecao.conferir(P, ok, guarda)[0]['estado'] == 'mudou'
        com_grafo(P, P.saida('a.bin'), Run=(RUN, 30.), RunLento=(RUN, 20.))
        assert protecao.conferir(P, ok, guarda)[0]['estado'] == 'ok'


def teste_preparar_recusa_selecao_ruim():
    with TemporaryDirectory() as t:
        P = Projeto(criar(Path(t) / 'a'))
        ok, erros = protecao.preparar(P, P.novo, [dict(nome='cauda', ossos='^tentacle[1-6]$', ancora='Spine')], ['run'])
        assert not erros and ok[0]['ossos'] == [f'Tentacle{i}' for i in range(1, 7)] and ok[0]['clipes'] == {'run': RUN}
        sem_clipe, erros = protecao.preparar(P, P.novo, [dict(nome='cauda', submeshes=['cauda'])], [])
        assert not erros and 'movimento' not in sem_clipe[0]['compara']
        for z in (dict(nome='x'), dict(nome='x', ossos='^nada$'), dict(nome='x', ossos='('), dict(nome='x', submeshes=['nada']), dict(ossos='Tent'),
                  dict(nome='x', submeshes=['corpo'], ancora='Spine'), dict(nome='x', submeshes=['cauda'], osos='erro'), dict(nome='x', submeshes=['cauda'], clipes=['voa']),
                  dict(nome='x', submeshes=['cauda'], ausente='sim'), dict(nome='x', submeshes=['cauda'], compara=['tudo']), dict(nome='x', ossos='^Head$')):
            r, erros = protecao.preparar(P, P.novo, [z], ['run'])
            assert erros and not r, z
        assert protecao.preparar(P, P.novo, 'rosto', ['run'])[1]


# ------------------------------------------------------------------ movimento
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


def foto(E, W):
    d = funcional.medir(E, W, 30.)
    return dict(clipes={'principal:run': funcional.linhas(d)}, contato={}, vfx={})


def acusa(R, A, N, foco=()):
    return {x['medida'].removeprefix('run:'): x for x in inv.pioras(R, A, N, foco)}


def teste_joelho_melhora_num_eixo_e_piora_no_giro():
    with TemporaryDirectory() as t:
        E = gente(Path(t) / 'a')
        R, A = foto(E, pose(E)), foto(E, pose(E, abre=40))
        foco = {('principal:run', 'pernas')}
        bom, ruim, reto = foto(E, pose(E, abre=4)), foto(E, pose(E, abre=4, gira=11)), foto(E, pose(E, dobra=8))
        k = 'pernas.joelho_abre_l'
        assert inv.valor(A, 'run:' + k) > 35 and inv.valor(ruim, 'run:' + k) < 8
        assert not acusa(R, A, bom, foco)
        # 11° de giro ficavam abaixo da folga geral de 1,5; no joelho de que o dono falou, contam.
        assert not acusa(R, A, ruim) and set(acusa(R, A, ruim, foco)) == {'pernas.joelho_gira_l'}
        # Joelho esticado não tem eixo a medir: a queixa some do número sem ter sido resolvida.
        sumiu = acusa(R, A, reto, foco)
        assert {k, 'pernas.joelho_gira_l', 'pernas.joelho_eixo_l'} <= set(sumiu) and sumiu[k]['agora'] is None
        assert k not in acusa(R, A, reto, {('principal:run', 'bracos')})


def teste_outra_pose_nao_e_piora():
    """Num E refeito a pedido, a direção do joelho deixou de rodar 175 graus e passou a 12, o passo e o alcance mudaram, e a conta cobrava 260 explicações porque a original é diferente."""
    f = lambda **k: dict(clipes={'principal:run': {a.replace('__', '.'): b for a, b in k.items()}}, contato={}, vfx={})
    foco = {('principal:run', 'pernas'), ('principal:run', 'tronco')}
    era = f(pernas__joelho_gira_l=175, pernas__separa_pes=-8, tronco__sobe_bacia=75, tronco__atraso_peito=50)
    assert not acusa(era, era, f(pernas__joelho_gira_l=12, pernas__separa_pes=34, tronco__sobe_bacia=6), foco)
    assert 'direção do joelho muda no ciclo, 175 para 12' in inv.o_que_mudou(era['clipes']['principal:run'], f(pernas__joelho_gira_l=12)['clipes']['principal:run']), 'o revisor recebe o que mudou, sem juízo'
    bom = f(pernas__joelho_gira_l=12)
    assert set(acusa(bom, bom, era, foco)) == {'pernas.joelho_gira_l'}, 'o contrário é piora'
    assert not acusa(f(tronco__torcao=10), f(pernas__joelho_gira_l=5), f(tronco__torcao=10), foco), 'medida que a original não tem não se perde'


def teste_limiar_de_compressao_no_foco():
    def medida(x):
        return dict(clipes={'principal:run': {'tronco.tronco_encolhe': x}}, contato={}, vfx={})
    foco = {('principal:run', 'tronco')}
    assert not acusa(medida(1.), medida(1.), medida(.95), foco)
    assert 'tronco.tronco_encolhe' in acusa(medida(1.), medida(1.), medida(.949), foco)
    assert np.isclose(funcional.encolhe_que_fica([.7, 1., .7, .7]), .3)


def teste_compressao_sem_recuperacao_do_dorso():
    with TemporaryDirectory() as t:
        E = gente(Path(t) / 'a')
        n = 61
        q = np.arange(n)
        cai = np.interp(q, [0, 15, 25, n - 1], [1, 1, .8, .8])
        volta = np.interp(q, [0, 15, 25, 40, n - 1], [1, 1, .8, 1, 1])
        parado, mole, vivo = (foto(E, pose(E, tronco=x)) for x in (np.ones(n), cai, volta))
        m = 'run:tronco.'
        assert inv.valor(vivo, m + inv.FICA) == 0 and abs(inv.valor(mole, m + inv.FICA) - .2) < .01
        assert abs(inv.valor(mole, m + 'tronco_encolhe') - inv.valor(vivo, m + 'tronco_encolhe')) < .01     # o mínimo não distingue os dois
        assert set(acusa(vivo, parado, vivo)) == set()
        assert 'tronco.' + inv.FICA in acusa(vivo, parado, mole)
        assert 'tronco.' + inv.FICA not in acusa(mole, mole, vivo)                                          # recuperar mais que a Riot não é piora
        assert 'tronco.tronco_encolhe' in acusa(parado, parado, vivo)                                       # squash que ninguém pediu


def teste_fotografia_le_a_recuperacao_do_anm():
    with TemporaryDirectory() as t, redirect_stdout(io.StringIO()):
        E = gente(Path(t) / 'a')
        P = Projeto(Path(t) / 'a')
        n = 61
        for destino, fim in ((P.orig(RUN), 1.), (P.saida(RUN), .8)):
            W = pose(E, tronco=np.interp(np.arange(n), [0, 15, 25, 40, n - 1], [1, 1, .8, fim, fim]))
            fm.gravar_anm(destino, *E.para_local(W), E.sk, 30.)
        with patch.object(inv, 'GUARDA', Path(t) / 'guarda'), patch.object(inv, 'paralelo', lambda L, k: [{} for _ in L]):
            R, N = inv.fotografia(P, True, efeitos=False), inv.fotografia(P, efeitos=False)
        assert not R['erros'] and not N['erros'], N['erros']
        assert inv.valor(R, 'run:tronco.' + inv.FICA) == 0 and abs(inv.valor(N, 'run:tronco.' + inv.FICA) - .2) < .01
        assert 'tronco.' + inv.FICA in acusa(R, R, N)


def teste_esticar_so_com_diagnostico():
    k = lambda m, antes, *faixa: dict(medida='run:tronco.' + m, antes=antes, faixa=faixa)
    h = [dict(medida='run:tronco.tronco_encolhe', resultado='confirmada')]
    pede, fica = k('tronco_encolhe', 1., .8, .9), k(inv.FICA, 0., 0, .03)
    assert len(inv._deformacao([pede], [])) == 2
    assert len(inv._deformacao([pede], h)) == 1 and 'recuperação' in inv._deformacao([pede], h)[0]
    assert len(inv._deformacao([pede, fica], [dict(h[0], resultado='descartada')])) == 1
    assert not inv._deformacao([pede, fica], h)
    assert not inv._deformacao([k('tronco_encolhe', 1., .95, 1.05), k('torcao', 30, 0, 10)], [])            # guarda e outra medida não pedem squash


# ------------------------------------------------------------------ do pedido ao portão
def _com_rosto(p):
    """Acrescenta no fim da malha original um rosto preso ao osso `Head`."""
    from testes.teste_cena_validacao import _caixa
    E = Esqueleto(p / 'original/corpo.skl')
    d = fm.ler_skn(p / 'original/corpo.skn')
    subs, idx, v = list(d['subs']), d['idx'], d['v']
    x, f = _caixa(E.bind[E.id('Head'), :3, 3], (.1, .1, .1))
    w = np.zeros(8, v.dtype)
    w['p'], w['b'][:, 0], w['w'][:, 0], w['uv'] = para_jogo(x), E.id('Head'), 1, v['uv'][0]
    subs.append(('rosto', len(v), 8, len(idx), 36))
    fm.gravar_skn(p / 'original/corpo.skn', subs, np.r_[idx, (f[:, ::-1].ravel() + len(v)).astype(idx.dtype)], np.r_[v, w])


def teste_protecao_ate_o_portao():
    with TemporaryDirectory() as t, redirect_stdout(io.StringIO()) as tela, patch.object(estado, 'SKINS', Path(t).resolve()):
        p = criar(estado.SKINS / 'ensaio')
        s = (p / 'skin.toml').read_text().replace('campeao="arraia"', 'campeao="arraia"\nversao="1"').replace('[modelo.principal]', '[modelo.principal]\nbin="a.bin"', 1)
        (p / 'skin.toml').write_text(s)
        P = Projeto(p)
        _com_rosto(p)                                  # a arraia não tem vértice na cabeça: sem rosto não há rosto a proteger
        with base_sintetica(P):
            estado.main(['iniciar', 'ensaio'])
            estado.main(['pedido', 'ensaio', 'velho', 'a cor do rosto'])
            estado.main(['veredito', 'ensaio', 'velho', 'aprovado', 'gostei'])
            estado.main(['pedido', 'ensaio', 'pe', 'pé aberto na corrida', '--clipes', 'run'])
            e = estado.ler(p)
            medidas = lambda pe: dict(clipes={'principal:run': {'pernas.pe_aponta_l': pe, 'pernas.joelho_eixo_l': 20}}, contato={'principal:run': {}}, erros={}, lista={'principal': ['run']}, vfx={})
            agora = medidas(42)
            arg = SimpleNamespace(id='pe', aceita=None, conclui=None, tipo='movimento', clipes=None, antes=None, refaz=False, regiao='pernas', mostrar=3)

            def recusa(f, palavra):
                tela.truncate(0)
                try:
                    f()
                except SystemExit as x:
                    assert palavra in tela.getvalue() + str(x), (palavra, tela.getvalue(), x)
                else:
                    raise AssertionError('devia recusar: ' + palavra)
            with patch.object(inv, 'fotografia', lambda proj, orig=False: medidas(10) if orig else agora), \
                    patch.object(inv, '_estruturas', return_value=({'nova': {}, 'riot': {}}, {'riscos': []})):
                inv.investigar(P, arg)
                (P.trabalho / 'vista.png').write_bytes(png(1))
                c = dict(causa='O pé aponta para fora durante o apoio e abre a silhueta.',
                         hipoteses=[dict(causa='pé', medida='run:pernas.pe_aponta_l', resultado='confirmada', porque='desvio de 32 graus durante o apoio'),
                                    dict(causa='joelho', medida='run:pernas.joelho_eixo_l', resultado='descartada', porque='o eixo coincide com o original')],
                         dependencias=dict(tronco='sem diferença no giro da bacia', troca='a entrada preserva o apoio'),
                         referencias=[dict(imagem='trabalho/vista.png', ensina='No quadro 2 o pé da referência aponta para a frente.'), dict(fonte='base/README.md', ensina='Conferir a origem dos dados.')],
                         criterios=[dict(medida='run:pernas.pe_aponta_l', alvo='riot±8'), dict(medida='run:pernas.joelho_eixo_l', alvo='riot±8')])

                def conclui(**mais):
                    arg.conclui = P.trabalho / 'causa.json'
                    arg.conclui.write_text(json.dumps(c | mais))
                    inv.investigar(P, arg)
                recusa(conclui, 'já aprovou velho')
                recusa(lambda: conclui(protege=[]), 'lista vazia')
                recusa(lambda: conclui(sem_protecao='não precisa'), '40 letras')
                recusa(lambda: conclui(protege=[dict(nome='cauda', submeshes=['rabo'])]), 'não acha rabo')
                # O rosto foi aprovado sem medida guardada: só a cauda protegida não demonstra que ele segue igual.
                conclui(protege=[dict(nome='cauda', submeshes=['cauda'])])
                recusa(lambda: inv.validar(P, arg), 'regressao historico')
                shutil.rmtree(p / '.investigacao')               # recomeça: a conclusão correta também é escrita antes de editar
                arg.conclui = None
                inv.investigar(P, arg)
                rosto = dict(nome='rosto', submeshes=['rosto'], compara=['forma', 'pesos', 'cor', 'movimento'])
                conclui(protege=[dict(nome='cauda', submeshes=['cauda']), rosto])
                guarda = p / '.investigacao/protecao_pe'
                assert {f.relative_to(guarda).as_posix() for f in guarda.rglob('*') if f.is_file()} == {'corpo.skl', 'corpo.skn', 'pele.tex', RUN}

                agora = medidas(12)
                escala = lambda k: malha(P, lambda subs, idx, v: v['p'].__setitem__(slice(0, subs[0][2]), v['p'][:subs[0][2]] * k))
                escala(1.05)                       # corpo inchado fora da região protegida: a cauda passa, e ninguém pediu para mexer na malha
                recusa(lambda: inv.validar(P, arg), 'mudou o que nenhum pedido pede: corpo.skn')
                shutil.copyfile(p / 'original/corpo.skn', P.saida('corpo.skn'))
                escala(1.001)                      # fora da região protegida e fora do pedido: só com o motivo escrito
                inv.investigar(P, SimpleNamespace(**vars(arg) | dict(aceita='mudou:corpo.skn', porque='o corpo incha um milésimo de propósito neste ensaio da proteção')))
                inv.validar(P, arg)
                marca = estado.marca(p)
                assert not portao.portao(p, e, marca)[0], portao.portao(p, e, marca)[0]

                laudo = p / 'trabalho/validacao.json'
                v = json.loads(laudo.read_text())
                v['itens'] = [i for i in v['itens'] if not i['nome'].startswith('protecao')]
                laudo.write_text(json.dumps(v))
                assert any('protecao pe' in x for x in portao.portao(p, e, marca)[0])

                malha(P, lambda subs, idx, v: v['p'].__setitem__(slice(-28, -8), v['p'][-28:-8] + 1))     # os 8 últimos são o rosto
                recusa(lambda: inv.validar(P, arg), 'cauda, mudou')
                malha(P, lambda subs, idx, v: ([subs[0], ('cauda', subs[0][2], 0, subs[0][4], 0)], idx[:subs[0][4]], v[:subs[0][2]]))
                recusa(lambda: inv.validar(P, arg), 'cauda, inconclusiva')
                (guarda / 'corpo.skn').write_bytes(b'trocada')
                recusa(lambda: inv.validar(P, arg), 'cópia de partida')


if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('teste_'):
            f()
            print('ok  ', n[6:].replace('_', ' '))
