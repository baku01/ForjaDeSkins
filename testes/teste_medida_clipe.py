"""O que `medida_clipe` tem de pegar e o que tem de deixar passar. Sintético, menos a última prova, que pula sem o jogo: .venv/bin/python -B -m testes.teste_medida_clipe"""
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from forja import formatos as fm, grafo, medida_clipe as mc
from forja.esqueleto import Esqueleto, base_jogo, em_torno, rot
from forja.projeto import RAIZ
from testes.teste_movimento_novo import armado
from testes.teste_protecao import gente

N = 31
EIXO = dict(quadril=(0, 0, 1), peito=(.2, 0, 1), cabeca=(1, 0, 0), ombro=(1, .3, 0), cotovelo=(1, 0, .4), mao=(0, 1, 0), coxa=(1, 0, 0), joelho=(1, 0, 0), pe=(1, .2, 0))


def golpe(graus=60., bate=12, rapido=1.2, so_braco=False, gira=0.):
    """(n,15,3,3): cada parte vai de um lado ao outro em volta de `bate`; `rapido`: quadros da virada. `gira`: outro eixo, outro movimento."""
    q = np.arange(N, dtype=float)
    Q = []
    for i, p in enumerate(mc.PARTES):
        k, parado = p.split('_')[0], so_braco and p.split('_')[0] not in ('ombro', 'cotovelo', 'mao')
        eixo = rot((0, 1, 0), np.array([gira]))[0] @ np.array(EIXO[k], float)
        Q.append(rot(eixo, (0 if parado else graus) * np.tanh((q - bate - .2 * (i % 3)) / rapido)))
    return np.stack(Q, 1)


def teste_copia_disfarcada_nao_passa_por_nova():
    a = golpe()
    torta = rot((.3, 1, .2), np.array([20.])) @ golpe(50, 13)                              # inclinada, um quadro depois, menor
    r = lambda x, tipo='golpe': [mc.grupos_iguais(x, a, tipo)[g][2] for g in mc.GRUPOS]
    assert r(a) == ['igual'] * 3 and r(a, None) == ['igual'] * 3, 'o mesmo movimento se reconhece em qualquer ação'
    assert r(torta) == ['copia'] * 3
    assert r(golpe(gira=90, bate=20)) == ['novo'] * 3
    assert r(torta, None) == [None] * 3, 'sem calibração não acusa nem absolve'


def teste_estalo_cai_quando_o_golpe_amolece():
    v = lambda **k: mc.estalo(mc.velocidades(golpe(**k)))
    assert v(rapido=5.) < mc.ESTALO * v()


class Prova:
    """Um projeto de mentira: dois ataques e uma corrida em arquivos de verdade."""
    nome = 'prova'

    def __init__(self, pasta, faz=gente):
        self.E, self.pasta = faz(pasta / 'p'), pasta
        self.skl = pasta / 'p/original/corpo.skl'
        self.C = mc.corpo_amplo(self.E)

    def anims(self, modelo='principal'):
        return {c: f'{c}.anm' for c in ('attack1', 'attack2', 'run')}

    def nome_anim(self, c, modelo='principal'):
        return c

    def rel(self, modelo, chave):
        return chave

    def orig(self, rel):
        return self.skl if rel == 'skl' else self.pasta / f'o_{rel}'

    def novo(self, rel):
        return self.skl if rel == 'skl' else self.pasta / f'n_{rel}'

    def grava(self, clipe, Q, anda=0., novo=True):
        """Q: rotações das partes, cada uma vista da mãe, como em `juntas`."""
        W, G = np.tile(self.E.bind, (len(Q), 1, 1, 1)), {}
        for i, p in enumerate(mc.PARTES):
            j, m = self.C[p], G.get(mc.MAE.get(p), np.eye(3))
            G[p], L = m @ Q[:, i], self.E.descendentes(j)
            W[:, L] = em_torno(G[p] @ np.swapaxes(m, -1, -2), W[:, j, :3, 3])[:, None] @ W[:, L]
        W[:, :, 1, 3] -= anda * np.linspace(0, 1, len(Q))[:, None]
        fm.gravar_anm((self.novo if novo else self.orig)(f'{clipe}.anm'), *self.E.para_local(W), self.E.sk, 30.)


def _estados(P, clipe, **k):
    return {x['nome']: x['estado'] for x in mc.medir(P, clipe, **k)}


def teste_medir_acha_o_golpe_so_de_braco():
    with tempfile.TemporaryDirectory() as t:
        P = Prova(Path(t))
        P.grava('attack1', golpe(), .5, novo=False)
        P.grava('attack1', golpe(gira=90, bate=20), .5)
        assert _estados(P, 'attack1') == dict(copia='ok', estalo='ok', corpo='ok', alcance='nao_sei', pe='nao_sei')
        P.grava('attack1', golpe(gira=90, bate=20, so_braco=True))
        r = mc.medir(P, 'attack1')
        assert r[0]['nome'] == 'corpo' and r[0]['estado'] == 'nota' and 'só o braço' in r[0]['texto'], r
        P.grava('run', golpe(), novo=False)
        P.grava('run', golpe())
        assert _estados(P, 'run') == dict(copia='nota', estalo='nao_sei', pe='nao_sei'), 'onde não houve calibração, diz que não sabe'


def teste_um_grupo_parecido_e_acaso_dois_sao_copia():
    novo, torta = golpe(gira=90, bate=20), rot((.3, 1, .2), np.array([20.])) @ golpe(50, 13)

    def com(fonte, *grupos):
        Q = novo.copy()
        for g in grupos:
            Q[:, mc.GRUPOS[g]] = fonte[:, mc.GRUPOS[g]]
        return Q
    with tempfile.TemporaryDirectory() as t:
        P = Prova(Path(t))
        P.grava('attack1', golpe(), .5, novo=False)
        for Q, estado in ((novo, 'ok'), (com(torta, 'tronco'), 'ok'), (com(torta, 'braços'), 'ok'), (com(torta, 'tronco', 'pernas'), 'nota'), (com(golpe(), 'pernas'), 'nota')):
            P.grava('attack1', Q, .5)
            assert _estados(P, 'attack1')['copia'] == estado, (estado, [x['texto'] for x in mc.medir(P, 'attack1')])


def teste_gemeos_e_resumo():
    with tempfile.TemporaryDirectory() as t:
        P = Prova(Path(t))
        P.grava('attack1', golpe(), novo=False)
        P.grava('attack2', golpe(gira=90, bate=18), novo=False)
        P.grava('run', golpe(30), novo=False)
        for c in ('attack1', 'attack2'):
            P.grava(c, golpe(gira=45))
        P.grava('run', golpe(30))
        assert [x['nome'] for x in mc.gemeos(P, ['attack1', 'attack2', 'run'])] == ['gemeos']
        with patch.object(grafo, 'tocados', lambda *a: []):
            assert mc.resumo(P) == '1 de 3 clipes com o corpo igual ao da Riot'
        P.grava('attack2', golpe(gira=45), novo=False)
        P.grava('attack1', golpe(gira=45), novo=False)
        assert mc.gemeos(P, ['attack1', 'attack2']) == [], 'par que a Riot já fez parecido não é defeito nosso'


def teste_alcance_bloqueia_so_quando_a_ficha_sabe():
    with tempfile.TemporaryDirectory() as t:
        E = gente(Path(t) / 'p')

    def modelo(chega, escondido=0.):
        P = np.zeros((1, 6, 3))
        P[0, :3, 1], P[0, 3:, 1] = -chega, -escondido
        return lambda *a, **k: SimpleNamespace(E=E, dom=np.zeros(6, int), F=np.array([[0, 1, 2], [3, 4, 5]]), M=np.array([0, 1]), matrizes=lambda c: np.zeros(N),
                                               poses=lambda c, q: np.tile(P, (len(q), 1, 1)), mostra=lambda c, q: np.tile([True, False], (len(q), 1)))
    f = dict(n=N, bate=dict(osso='R_Hand', alcance=2., quadro=12, mao=None))

    def estado(m, ficha=f):
        with patch.object(mc, 'Modelo', m):
            return [x['estado'] for x in mc._alcance(None, 'attack1', 'attack1.anm', ficha, 'principal')]
    assert [estado(modelo(x)) for x in (.9, 1.2, 1.8)] == [['bloqueia'], ['nota'], ['ok']]
    assert estado(modelo(.5, escondido=3.)) == ['bloqueia'], 'peça escondida não alcança ninguém'
    assert estado(modelo(.1), dict(bate=None)) == estado(modelo(.1), None) == estado(modelo(.1), dict(n=N, bate=dict(alcance=2., quadro=N + 3, mao=None))) == ['nao_sei']


def teste_arma_solta_longe_da_mao_bloqueia():
    with tempfile.TemporaryDirectory() as t:
        P = Prova(Path(t), armado)
        E = Esqueleto(P.skl)
        mao, arma = E.id('R_Hand'), E.descendentes(E.id('Machado'))
        W = np.tile(E.bind, (N, 1, 1, 1))
        fm.gravar_anm(P.orig('attack1.anm'), *E.para_local(W), E.sk, 30.)
        W[:, E.descendentes(mao), 1, 3] -= np.linspace(0, 1, N)[:, None]                   # a mão nova vai à frente; a arma fica no caminho da Riot
        presa = W.copy()
        presa[:, arma] = W[:, [mao]] @ np.linalg.inv(E.bind[mao]) @ E.bind[arma]

        def estado(W, visivel=True, mao='R_Hand', osso='Fio'):
            pele = np.array([[0, -2., 1]] * 6)
            m = SimpleNamespace(E=E, dom=np.repeat([E.id('Head'), arma[0]], 3), F=np.array([[0, 1, 2], [3, 4, 5]]), M=np.array([0, 1]), matrizes=lambda c: W @ E.inv,
                                poses=lambda c, q: np.tile(pele, (len(q), 1, 1)), mostra=lambda c, q: np.tile([True, visivel], (len(q), 1)))
            with patch.object(mc, 'Modelo', lambda *a, **k: m):
                f = dict(n=N, bate=dict(osso=osso, peca=mao and 'Machado', alcance=2., quadro=12, mao=mao))
                return {x['nome']: x['estado'] for x in mc._alcance(P, 'attack1', 'attack1.anm', f, 'principal')}.get('arma')
        perto = presa.copy()
        perto[:, arma, 0, 3] += .2 * E.bind[E.id('Head'), 2, 3]
        assert estado(W) == 'bloqueia' and estado(presa) == 'ok'
        assert estado(perto) == 'nota', 'a própria Riot muda um pouco a pegada: avisa, não bloqueia'
        assert estado(W, visivel=False) is None and estado(W, mao=None, osso='Lamina') is None, 'arma escondida ou que já desce do braço não entra'
        assert estado(W, mao=None) == 'nao_sei', 'solta que a ficha não sabe quem leva: nunca passa calada'
        fio = presa.copy()
        fio[:, E.id('Fio'), 0, 3] += .5
        assert estado(fio) == 'ok', 'mede a peça que se prende à mão, e não a lâmina que se mexe nela'


def teste_pe_que_patina_e_pe_que_da_um_passo():
    def grava(P, clipe, y, z=0., novo=True):
        W = np.tile(P.E.bind, (N, 1, 1, 1))
        L = P.E.descendentes(P.E.id('L_Foot'))
        W[:, L, 1, 3] += np.broadcast_to(y, N)[:, None]
        W[:, L, 2, 3] += np.broadcast_to(z, N)[:, None]
        fm.gravar_anm((P.novo if novo else P.orig)(f'{clipe}.anm'), *P.E.para_local(W), P.E.sk, 30.)
    q = np.arange(N, dtype=float)
    vai, sobe = np.interp(q, [10, 16], [0, -.6]), np.interp(q, [9, 10, 13, 16, 17], [0, .1, .3, .1, 0])
    with tempfile.TemporaryDirectory() as t:
        P = Prova(Path(t))
        f = dict(clipe='attack1', bate=None, apoios={'E L_Foot': [(0, N - 1)], 'D R_Foot': [(0, N - 1)]})
        estado = lambda c='attack1', f=f: mc._desliza(P, f'{c}.anm', f, 'principal')[0]['estado']
        grava(P, 'attack1', 0., novo=False)
        grava(P, 'attack1', vai)
        assert estado() == 'nota' and estado(f=None) == estado(f=f | dict(apoios=None)) == 'nao_sei'
        grava(P, 'attack1', vai, sobe)
        assert estado() == 'ok', 'levantou para dar o passo: não patina'
        # correndo no lugar o pé apoiado anda com o chão; parado nele, patina
        g = f | dict(clipe='run', apoios={'E L_Foot': [(0, N - 1)]})
        grava(P, 'run', .05 * q, novo=False)
        grava(P, 'run', .05 * q)
        assert estado('run', g) == 'ok'
        grava(P, 'run', .02 * q)
        assert estado('run', g) == 'nota'


def _do_jogo(quem, clipe, pasta, novo=None):
    """Uma `Prova` com o esqueleto e um clipe de verdade, lidos do jogo. `novo`: osso que a malha do exemplo acrescenta na cabeça."""
    from forja.base import ver
    try:
        f, F = ver.abrir(f'{quem}/0')
    except (Exception, SystemExit) as e:                                                    # noqa: BLE001
        raise unittest.SkipTest(f'sem o jogo ou sem o banco: {e}') from e
    anm = next(ver.arquivo_do(c) for c in ver.folhas(F.grafo(), ver.cor.H(clipe)))
    (pasta / 'p/original').mkdir(parents=True)
    for de, para in ((F.aspecto()['skl'], 'p/original/corpo.skl'), (anm, 'o_attack1.anm')):
        (pasta / para).write_bytes(Path(f.arq(de)).read_bytes())
    skl = pasta / 'p/original/corpo.skl'
    if novo:
        E = Esqueleto(skl)
        fm.acrescentar_ossos(skl, skl, [(novo, E.id('Head'), base_jogo(E.bind[E.id('Head')]))])
    P = Prova(pasta, lambda p: Esqueleto(skl))
    return P, fm.ler_anm(P.orig('attack1.anm'), P.E.sk)


def teste_exemplos_da_casa_sao_novos_e_o_da_riot_inclinado_nao():
    guia = (RAIZ / '.agents/skills/animar-corpo/references/cena-e-contato.md').read_text()
    receita = next(x for x in re.findall(r'```python\n(.*?)```', guia, re.S) if 'def fazer' in x)
    for quem, osso, codigo in (('annie', 'Brasa', (RAIZ / 'modelos/exemplo/clipes/attack1.py').read_text()), ('garen', None, receita)):
        with tempfile.TemporaryDirectory() as t:
            P, (T, R, S, fps, _) = _do_jogo(quem, 'attack1', Path(t), osso)
            m = {}
            with patch.dict(sys.modules, comum=SimpleNamespace(P=P)):
                exec(codigo, m)                                                             # noqa: S102 (código da casa)
            fm.gravar_anm(P.novo('attack1.anm'), *m['fazer']((T, R, S), None, **m['PARAMS']), P.E.sk, fps)
            r = next(x for x in mc.medir(P, 'attack1') if x['nome'] == 'copia')
            assert r['estado'] == 'ok', (quem, r['texto'])
            W, torto = P.E.fk(T, R, S), np.empty((len(T), len(P.E), 4, 4))
            eixo = {P.C[p]: rot((np.cos(i), np.sin(2 * i), .5), np.array([20.]))[0] for i, p in enumerate(mc.PARTES)}
            for j in P.E.ordem:                                                             # cada junta 20 graus fora, sempre os mesmos
                L = (W[:, j] if P.E.pai[j] < 0 else np.linalg.inv(W[:, P.E.pai[j]]) @ W[:, j]).copy()
                if j in eixo:
                    L[:, :3, :3] = L[:, :3, :3] @ eixo[j]
                torto[:, j] = L if P.E.pai[j] < 0 else torto[:, P.E.pai[j]] @ L
            fm.gravar_anm(P.novo('attack1.anm'), *P.E.para_local(torto), P.E.sk, fps)
            r = next(x for x in mc.medir(P, 'attack1') if x['nome'] == 'copia')
            assert r['estado'] == 'nota', (quem, r['texto'])


if __name__ == '__main__':
    from testes.teste_base import uma
    raise SystemExit(any([uma(n[6:], f).startswith('REPROVADO') for n, f in list(globals().items()) if n.startswith('teste_')]))
