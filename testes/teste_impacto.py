"""O que uma edição alcança, dito antes e medido depois. Python -B -m testes.teste_impacto. Sem cliente.

Casos que motivaram, todos do zed_simbionte_clean: a escama do antebraço esquerdo da sombra era filha da clavícula e a do direito, do cotovelo, e as duas voavam em todo clipe; e quem editava
um golpe só sabia que outros quinze clipes tinham mudado se escrevesse um comparador à mão."""
import contextlib
import io
import shutil
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from forja import construcao, formatos as fm, impacto, integral, projeto as pj, varredura as va
from forja.esqueleto import Esqueleto, base_jogo, em_torno, mover, rot
from testes.teste_varredura import _args, skin


def _linhas(f, P, nome, modelo='principal'):
    return {k.strip(): v for k, v in (x.split(': ', 1) for x in f(pj.ProjetoExportado(P.pasta, leitura=True), modelo, nome) if ': ' in x)}


def _gira(P, E, clipe, osso, graus, quadros=slice(6, 14)):
    """O cotovelo, ou outro osso, gira com tudo o que vem depois dele."""
    W = np.tile(E.bind, (20, 1, 1, 1))
    ramo = E.descendentes(E.id(osso))
    M = em_torno(rot((1, 0, 0), graus), E.bind[E.id(osso), :3, 3])
    for q in range(20)[quadros]:
        W[q, ramo] = M @ W[q, ramo]
    fm.gravar_anm(P.saida(clipe), *E.para_local(W), E.sk, 30.)


def teste_o_osso_diz_o_que_leva_e_onde_a_malha_faz_divisa():
    with skin() as (P, E):
        L = _linhas(impacto.osso, P, 'L_Elbow')
        assert L['pai'].startswith('L_Shoulder') and 'L_Hand' in L['leva junto'], L
        assert 'mao_l (8)' in L['pele'] and 'arma_r' not in L['pele'], 'a pele que segue o ramo, e não a do outro braço'
        assert 'divisa, onde a malha estica se só ele mudar' not in L, 'a fita está entre a mão e o cotovelo, os dois do ramo'
        assert 'L_Elbow' in _linhas(impacto.osso, P, 'L_Hand')['divisa, onde a malha estica se só ele mudar'], 'mexer só na mão estica a fita'
        assert _linhas(impacto.osso, P, 'L_Hand')['leva junto'] == 'nenhum outro osso'


def teste_lado_com_outro_pai_e_dito():
    with skin() as (P, E):
        k = [(n, E.id(pai), base_jogo(mover(E.bind[E.id('L_Elbow' if n[0] == 'L' else 'R_Elbow'), :3, 3]))) for n, pai in (('L_Placa', 'Spine1'), ('R_Placa', 'R_Elbow'))]
        fm.acrescentar_ossos(P.orig('corpo.skl'), P.saida('corpo.skl'), k)
        E = Esqueleto(P.novo('corpo.skl'))
        fm.gravar_anm(P.saida('anim/run.anm'), *E.para_local(np.tile(E.bind, (20, 1, 1, 1))), E.sk, 30.)
        assert 'R_Placa é filho de R_Elbow' in _linhas(impacto.osso, P, 'L_Placa')['pai'] and 'L_Placa é filho de Spine1' in _linhas(impacto.osso, P, 'R_Placa')['pai']
        assert 'é filho de' not in _linhas(impacto.osso, P, 'L_Hand')['pai'], 'os dois lados iguais não são notícia'


def teste_a_peca_e_o_clipe_dizem_com_quem_dividem():
    with skin(('Run', 'anim/run.anm'), ('Dance', 'anim/dance.anm'), trocas=[('Run', 'Dance', .2)]) as (P, E):
        L = _linhas(impacto.submalha, P, 'fita')
        assert '4 vértices, 2 triângulos' in L['tamanho'] and 'L_Hand (2)' in L['ossos que a puxam'] and L['aparece'] == 'em 2 clipes inteiros', L
        assert 'mao_l' in L['textura'], 'a imagem é uma só: pintar uma mexe na outra'
        L = _linhas(impacto.clipe, P, 'run')
        assert 'dance' in L['dá lugar a'] and L['clipes do grafo que o tocam'] == 'Run' and '20 quadros' in L['tamanho'], L


def teste_nome_que_nao_existe_diz_onde_achar():
    with skin() as (P, _), contextlib.redirect_stdout(io.StringIO()) as s:
        try:
            impacto.comando(P, SimpleNamespace(impacto=['l_hand', 'nao_ha']))
        except SystemExit as e:
            assert 'nao_ha' in str(e.code) and '--ossos' in str(e.code)
        else:
            raise AssertionError('nome errado passou calado')
        assert s.getvalue().startswith('osso L_Hand\n'), 'sem ligar para maiúscula, e o que existe sai'


def teste_o_clipe_vale_pelo_nome_curto():
    """O arquivo da Annie é annie_2012_idle1, e todo comando aceita `idle1`. Só o `--impacto` respondia que não existe."""
    with skin(('Idle1', 'anim/arraia_2012_idle1.anm'), ('Run', 'anim/arraia_2012_run.anm')) as (P, _), contextlib.redirect_stdout(io.StringIO()) as s:
        impacto.comando(P, SimpleNamespace(impacto=['idle1', 'L_Hand']))
        assert s.getvalue().startswith('clipe arraia_2012_idle1\n') and '\nosso L_Hand\n' in s.getvalue(), s.getvalue()[:200]


def _mudou(P, faz):
    antes = P.trabalho / 'antes'
    shutil.rmtree(antes, ignore_errors=True)
    antes.mkdir()
    if P.pacote.is_dir():
        shutil.copytree(P.pacote, antes, dirs_exist_ok=True)
    faz()
    return impacto.mudou(P, antes)


def teste_depois_de_editar_diz_o_clipe_o_osso_e_quanto():
    with skin(('Run', 'anim/run.anm'), ('Dance', 'anim/dance.anm')) as (P, E):
        assert _mudou(P, lambda: None) == [], 'nada mudou'
        x, igual = _mudou(P, lambda: _gira(P, E, 'anim/run.anm', 'L_Elbow', 40))
        assert x.startswith('  1 clipe em Elbow: run ') and '(L_Hand, quadro ' in x and '8 quadros)' in x and igual == '  iguais: 1 clipes', (x, igual)
        cm = float(x.split('run ')[1].split(' cm')[0].replace(',', '.'))
        assert abs(cm - (25 + 10) * 2 * np.sin(np.radians(20))) < 1.5, ('a mão está a 25 cm do cotovelo, e a pele a 10 cm dela', cm)
        assert _mudou(P, lambda: _gira(P, E, 'anim/run.anm', 'L_Elbow', 40)) == [], 'regravar igual não é mudança'
        x, _ = _mudou(P, lambda: fm.gravar_anm(P.saida('anim/run.anm'), *E.para_local(np.tile(E.bind, (26, 1, 1, 1))), E.sk, 30.))
        assert 'de 20 para 26 quadros: run' in x, x


def teste_depois_de_editar_diz_a_peca_e_o_osso_que_ganhou_peso():
    with skin() as (P, E):
        def pesa():
            d = fm.ler_skn(P.novo('corpo.skn'))
            v0, n = next(s[1:3] for s in d['subs'] if s[0] == 'mao_l')
            d['v']['b'][v0:v0 + 3, 0] = E.id('L_Elbow')
            d['v']['p'][v0 + 5, 0] += 2
            fm.gravar_skn(P.saida('corpo.skn'), d['subs'], d['idx'], d['v'])
        x, = _mudou(P, pesa)
        assert x == '  malha: mao_l: forma em 1 vértices, até 2,0 cm; pesos em 3 vértices, para L_Elbow', x


def teste_depois_de_pintar_diz_em_que_parte_do_corpo():
    """Só o nome da textura não ajuda: quem pinta a perna quer saber se o rosto mudou junto."""
    with skin() as (P, E):
        im, d = fm.ler_tex(P.orig('pele.tex')).copy(), fm.ler_skn(P.orig('corpo.skn'))
        v0, n = next(s[1:3] for s in d['subs'] if s[0] == 'mao_l')
        d['v']['uv'][:], d['v']['uv'][v0:v0 + n] = (.1, .1), (.9, .9)
        fm.gravar_skn(P.orig('corpo.skn'), d['subs'], d['idx'], d['v'])
        def pinta(k):
            t = im.copy()
            t[k][..., 0] ^= 128
            fm.gravar_tex(P.saida('pele.tex'), t, P.orig('pele.tex'))
        h = len(im) // 2
        x, = _mudou(P, lambda: pinta(np.s_[h:, h:]))
        assert x.startswith('  pintura pele.tex: ') and 'braço' in x.split(';')[0] and 'tronco' in x.split('; igual em ')[1], x
        P.saida('pele.tex').unlink()
        assert _mudou(P, lambda: pinta(np.s_[:h, h:])) == ['  pintura pele.tex: só onde nenhuma face da malha olha'], 'pintar o canto vazio do atlas também é dito'


def teste_peca_que_a_riot_guarda_longe_nao_anda_quilometros():
    with skin() as (P, E):
        def guarda(z):
            W = np.tile(E.bind, (20, 1, 1, 1))
            W[:, E.id('L_Hand'), 2, 3] += z
            fm.gravar_anm(P.saida('anim/run.anm'), *E.para_local(W), E.sk, 30.)
        guarda(5000.)
        assert not [x for x in _mudou(P, lambda: guarda(9000.)) if ' cm' in x], 'de longe para longe não é notícia'


def teste_furo_e_face_do_avesso_sao_ditos():
    """A costura do pé novo do simbionte abriu dois furos e o escultor virou 68 triângulos entre os dedos: só se via de perto, como um risco escuro."""
    with skin() as (P, E):
        def corta(quantas, vira=0):
            d = fm.ler_skn(P.orig('corpo.skn'))
            i0, n = next(s[3:5] for s in d['subs'] if s[0] == 'mao_l')
            for k in range(quantas):
                d['idx'][i0 + 3 * k:i0 + 3 * k + 3] = d['idx'][i0]            # face sem área: some da superfície e deixa o buraco
            F = d['idx'][i0:i0 + n].reshape(-1, 3)
            F[-vira:] = F[-vira:, ::-1] if vira else F[-vira:]
            fm.gravar_skn(P.saida('corpo.skn'), d['subs'], d['idx'], d['v'])
        L = _mudou(P, lambda: corta(1))
        assert '  malha: mais 3 arestas abertas (furo, ou borda de peça nova): L_Hand (3)' in L and not [x for x in L if 'avesso' in x], L
        L = _mudou(P, lambda: corta(0, 4))
        assert '  malha: mais 4 triângulos do avesso, que o jogo não desenha: L_Hand (4)' in L and not [x for x in L if 'abertas' in x], L


def teste_construir_diz_o_que_mudou_e_nao_cai_por_isso():
    with skin(('Run', 'anim/run.anm'), ('Dance', 'anim/dance.anm')) as (P, E):
        etapa = P.pasta / '03_animacao.py'
        etapa.write_text('import os, shutil\nfrom forja.projeto import Projeto\nP = Projeto(os.environ["FORJA_PROJETO"])\nshutil.copy(P.pasta / "novo.anm", P.saida("anim/run.anm"))\n')
        t = P.pasta / 'skin.toml'
        t.write_text(t.read_text().replace('etapas=[]', 'etapas=["03_animacao.py"]'))
        shutil.copy(P.orig('anim/run.anm'), P.pasta / 'novo.anm')

        def roda(**k):
            s = io.StringIO()
            with contextlib.redirect_stdout(s), patch.object(integral, 'consultar', lambda p: dict(estado='ok')), patch.object(va, 'varrer', lambda p: 1 / 0):
                construcao.construir(_args(P.pasta, **k))
            return s.getvalue()
        assert 'mudou' not in roda(), 'a primeira construção não tem com o que comparar'
        assert 'nada mudou' in roda(), 'a edição que não entrou é dita'
        _gira(P, E, 'anim/run.anm', 'L_Elbow', 40)
        shutil.move(P.saida('anim/run.anm'), P.pasta / 'novo.anm')
        shutil.copy(P.orig('anim/run.anm'), P.saida('anim/run.anm'))
        s = roda()
        assert 'esta construção mudou' in s and '1 clipe em Elbow: run' in s and [x.name for x in P.trabalho.iterdir() if 'antes' in x.name] == [], s
        assert 'mudou' not in roda(rascunho=True)
        with patch.object(impacto, 'mudou', lambda *a: 1 / 0):
            assert 'próximo:' in roda(), 'o que mudou é ajuda: não derruba a construção'


if __name__ == '__main__':
    from testes.teste_base import uma
    raise SystemExit(any([uma(n[6:], f).startswith('REPROVADO') for n, f in list(globals().items()) if n.startswith('teste_')]))
