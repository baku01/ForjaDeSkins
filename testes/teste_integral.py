"""Defeitos duplos sintéticos levados até `estado pode`. Sem cliente. Rode python -B -m testes.teste_integral.

Cada caso tem a versão da Riot, a de partida (com o problema pedido), a entregue (o pedido resolvido mais um
segundo defeito que o pedido não cita) e a corrigida. Investigação, validação, prova, rodada, crítica e portão
são os de produção, com medição real. A única peça de fora é o crítico: cego, ele aprova a queixa do pedido,
de modo que só a medida pode barrar o segundo defeito. `paralelo` roda em série e o cache vai para a pasta
temporária. Nada aqui usa arquivo do jogo, nem prova o que só o cliente mostra.

O placar fixa o que o portão de hoje PEGA e o que DEIXA PASSAR. `forja.integral` tem de zerar `ESCAPAM`.
"""
import time
import os
import contextlib
import hashlib
import importlib.util
import io
import json
import re
import sqlite3
import tempfile
from functools import cache
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from forja import catalogo, cena_validacao as cv, estado, formatos as fm, grafo, integral, investiga as inv, portao, vfx
from forja.base import banco
from forja.esqueleto import Esqueleto, base_jogo, mover, para_jogo
from forja.previa_vfx import Previa
from forja.projeto import Projeto
from testes.teste_cena_validacao import CHAO_OSSO, _bin, _caixa, _clipe, _tex, projeto as projeto_queda
from testes.catalogo_sintetico import catalogo_pequeno, nomes_da_prova, png
from testes.teste_protecao import gente, pose

N = 61                              # quadros da corrida, a 30 por segundo
PICO = range(28, 33)                # D2: giro curto do joelho
SEM_VOLTA = range(40, N)            # D1: trecho em que o tronco devia ter recuperado
GOLPE = range(16, 46)               # D3: trecho em que a mão solta da empunhadura passa de 5 cm
Q_EVENTO, Q_TARDE = 6, 18           # D4: efeito de impacto sincronizado e atrasado
VERDE = (0, 255, 0)


# ------------------------------------------------------------------ fixtures
def _skin_toml(p):
    s = (p / 'skin.toml').read_text().replace('etapas=["02_textura.py","03_animacao.py"]', 'etapas=[]')
    s = s.replace('campeao="arraia"', 'campeao="arraia"\nversao="1"').replace('[modelo.principal]', '[modelo.principal]\nbin="a.bin"\nbin_anim="g.bin"')
    (p / 'skin.toml').write_text(s)


def boneco(p):
    """Gente mínima com pés, mãos e rosto de pele própria, e o BIN e o grafo vazios que as medidas pedem."""
    E = gente(p)
    _skin_toml(p)
    d = fm.ler_skn(p / 'original/corpo.skn')
    subs, idx, v = list(d['subs']), d['idx'], d['v']
    meio = tuple((E.bind[E.id('L_Hand'), :3, 3] + E.bind[E.id('R_Hand'), :3, 3]) / 2)
    pecas = (('pe_l', 'L_Foot', None, (.05,) * 3), ('pe_r', 'R_Foot', None, (.05,) * 3), ('mao_l', 'L_Hand', None, (.04,) * 3),
             ('arma_r', 'R_Hand', meio, (.23, .015, .015)), ('rosto', 'Neck', (0, 0, 1.7), (.14,) * 3))    # arma_r: cabo de uma mão à outra
    for nome, osso, centro, r in pecas:
        x, f = _caixa(E.bind[E.id(osso), :3, 3] if centro is None else np.array(centro), r)
        w = np.zeros(8, v.dtype)
        w['p'], w['b'][:, 0], w['w'][:, 0], w['uv'] = para_jogo(x), E.id(osso), 1, .9
        if nome == 'rosto':
            w['uv'] = np.c_[x[:, 0] > 0, x[:, 2] > 1.7] * .17 + .01      # um quadrado só do rosto na textura
        subs.append((nome, len(v), 8, len(idx), 36))
        idx, v = np.r_[idx, (f[:, ::-1].ravel() + len(v)).astype(idx.dtype)], np.r_[v, w]
    fm.gravar_skn(p / 'original/corpo.skn', subs, idx, v)
    tex = fm.ler_tex(p / 'original/pele.tex')
    tex[:26, :26] = (*VERDE, 255)
    fm.gravar_tex(p / 'original/pele.tex', tex, p / 'original/pele.tex')
    _tex(p / 'original/luz.tex', (255, 210, 90, 255))                      # a textura do efeito: sem ela a aura não desenha
    fm.gravar_bin(p / 'original/a.bin', _bin([]))
    fm.gravar_bin(p / 'original/g.bin', _bin([]))
    (p / 'original/conteudo_do_wad.csv').write_text('hash,caminho\n')
    return Projeto(p), Esqueleto(p / 'original/corpo.skl')


def grava(P, E, W, onde='novo'):
    f = (P.orig if onde == 'orig' else P.saida)('anim/run.anm')
    fm.gravar_anm(f, *E.para_local(W), E.sk, 30.)


def tronco(recupera):
    q = np.arange(N)
    return np.interp(q, [0, 15, 25, 40, N - 1], [1, 1, .8, 1, 1] if recupera else [1, 1, .8, .8, .8])


def joelho(abre=0., pico=0., corpo=True):
    """Corrida: `abre` é o pedido (joelho para fora), `pico` o giro de cinco quadros, `corpo` o tronco que recupera."""
    giro = np.zeros(N)
    giro[PICO.start:PICO.stop] = pico
    return lambda E: pose(E, abre=abre + giro, tronco=tronco(corpo))


def golpe(direito, esquerdo):
    """Braço direito varre `direito` (0 a 1) do golpe; o esquerdo, `esquerdo`. Iguais = a mão fica na empunhadura."""
    def poses(E):
        W = np.tile(E.bind, (N, 1, 1, 1))
        t = np.sin(np.linspace(0, np.pi, N))
        for lado, quanto, x in (('R', direito, -1), ('L', esquerdo, 1)):
            ombro = E.bind[E.id(f'{lado}_Shoulder'), :3, 3]
            a = np.radians(110) * t * quanto
            dobra = np.radians(60) * t * quanto
            cotovelo = ombro + .25 * np.c_[0 * a, -np.sin(a), -np.cos(a)]
            mao = cotovelo + .25 * np.c_[0 * a, -np.sin(a + dobra), -np.cos(a + dobra)]
            W[:, E.id(f'{lado}_Elbow'), :3, 3], W[:, E.id(f'{lado}_Hand'), :3, 3] = cotovelo, mao
        return W
    return poses


def aura(P, altura, onde='novo'):
    """Efeito da corrida, o mesmo sistema nas duas versões: só a altura em que acende muda."""
    abre = P.orig if onde == 'orig' else P.saida
    a, g = _bin([]), _bin([])
    a.entradas = [fm.Entrada(1, fm.H('ResourceResolver'), [fm.nu.Campo(fm.H('resourceMap'), 134, [], chave=17, item=132)])]
    vfx.chave(a, 'Aura', vfx.criar(a, 'T_Aura', [vfx.emissor('a', 'luz.tex', vida=2., tam=90., pos=(0, altura, 0), soma=True, cor=[(0, (1, 1, 1, 1)), (1, (1, 1, 1, 1))])], 'p'))
    g.entradas = [fm.Entrada(2, fm.H('animationGraphData'), [fm.nu.Campo(fm.H('mClipDataMap'), 134, [(fm.H('Run'), _clipe('anim/run.anm'))], chave=17, item=130)])]
    assert grafo.soltar_efeito(g, 'Run', 'Aura', 'Root', 0, nome='aura') == 1
    fm.gravar_bin(abre('a.bin'), a)
    fm.gravar_bin(abre('g.bin'), g)


def queda(p):
    """A queda da cena sintética, com as juntas de gente para o dossiê funcional também medir."""
    P = projeto_queda(p)
    d = p / 'original'
    sk0 = fm.ler_skl(d / 'c.skl')
    T, R, S, fps = fm.ler_anm(d / 'anim/t_base_queda.anm', sk0)[:4]
    n = len(sk0.ossos)
    bacia = next(i for i, o in enumerate(sk0.ossos) if o.nome == 'Pelvis')
    novos = [('Spine1', bacia, (0, 0, 1.1)), ('Neck', n, (0, 0, 1.4))]
    for lado, x in (('L', 1), ('R', -1)):
        k = n + len(novos)
        novos += [(f'{lado}_Shoulder', n + 1, (.2 * x, 0, 1.35)), (f'{lado}_Elbow', k, (.2 * x, 0, 1.1)), (f'{lado}_Hand', k + 1, (.2 * x, 0, .85)),
                  (f'{lado}_Hip', bacia, (.15 * x, 0, .9)), (f'{lado}_Knee', k + 3, (.15 * x, 0, .48))]
    sk = fm.acrescentar_ossos(d / 'c.skl', d / 'c.skl', [(a, j, base_jogo(mover(np.array(x, float)))) for a, j, x in novos])
    t, r, s = (np.tile(a, (len(R), 1, 1)) for a in sk.locais())
    t[:, :n], r[:, :n], s[:, :n] = T, R, S
    fm.gravar_anm(d / 'anim/t_base_queda.anm', _dobra(sk, t, 1), r, s, sk, fps)          # a Riot dobra o joelho no pouso
    (p / 'skin.toml').write_text((p / 'skin.toml').read_text().replace('sintetico=true', 'sintetico=true\nversao="1"'))
    return Projeto(p)


def _dobra(sk, T, quanto):
    T = T.copy()
    curva = np.interp(np.arange(len(T)), [0, 6, 8, 13, len(T) - 1], [0, .3, 1, .5, .5])
    for i, o in enumerate(sk.ossos):
        if o.nome.endswith('_Knee'):
            T[:, i, 2] += 22 * quanto * curva
    return T


def pousa(P, dobra, quadro=Q_EVENTO):
    """Pedido: o joelho dobra no pouso. `quadro`: quando o impacto acende; None = nunca."""
    sk = fm.ler_skl(P.orig('c.skl'))
    T, R, S, fps = fm.ler_anm(P.orig('anim/t_base_queda.anm'), sk)[:4]
    fm.gravar_anm(P.saida('anim/t_base_queda.anm'), _dobra(sk, T, dobra - 1), R, S, sk, fps)      # 1 = como a Riot, 0 = reto
    g = fm.ler_bin(P.orig('a.bin'))
    if quadro is None:
        for e in g.entradas:
            for _, c in fm.valor(e, 'mClipDataMap', []):
                fm.campo(c, 'mEventDataMap').dado.clear()
    else:
        grafo.soltar_efeito(g, 'Queda', 'Impacto', CHAO_OSSO, quadro, nome='evento_0')
    fm.gravar_bin(P.saida('a.bin'), g)


def pinta(P, roupa=True, rosto=False):
    tex = fm.ler_tex(P.orig('pele.tex')).copy()
    if roupa:
        tex[50:80, 50:80, :3] = 200
    if rosto:
        tex[6:20, 6:20, :3] = 40
    fm.gravar_tex(P.saida('pele.tex'), tex, P.orig('pele.tex'))


# ------------------------------------------------------------------ o caminho até `estado pode`
class Ensaio:
    quadros = None             # o que o revisor sintético diz ter visto; None = o clipe inteiro
    ultimo, quadro = N - 1, 30  # último quadro do clipe do pedido e o quadro citado na prova

    def __init__(self, raiz, nome, monta, tela):
        self.nome, self.p = nome, raiz / nome
        self.P, *resto = monta(self.p)
        self.E = resto[0] if resto else None
        self.voltas = 0
        self.tela = tela

    def isolar(self):
        """Cache de medidas deste ensaio; o `patch` de `ensaios` devolve o padrão no fim."""
        inv.GUARDA = self.p.parent / '.guarda' / self.nome

    def cli(self, *args):
        self.isolar()
        estado.main([args[0], self.nome, *args[1:]])

    def arg(self, **k):
        return SimpleNamespace(**dict(id='p1', aceita=None, porque=None, conclui=None, tipo=None, clipes=None,
                                      antes=None, refaz=False, regiao=None, mostrar=8) | k)

    def investiga(self, fala, clipe, conclusao):
        self.cli('iniciar')
        self.cli('pedido', 'p1', fala, '--clipes', clipe)
        if clipe == 'queda':                                # o clipe da queda é curto: citar o 30 seria citar quadro que não existe
            self.ultimo, self.quadro = 23, Q_EVENTO
        catalogo_pequeno(banco.BANCO, self.P)               # o banco do caso: o projeto parte de um slot conhecido
        self.isolar()
        inv.investigar(self.P, self.arg())
        self.P.trabalho.mkdir(exist_ok=True)
        (self.P.trabalho / 'vista.png').write_bytes(png(1))
        c = dict(causa='A versao de partida difere da referencia na regiao de que o pedido fala.',
                 dependencias={r: 'conferido no original sintetico, sem mudanca pedida' for r in ('pernas', 'tronco', 'bracos', 'cabeca', 'soltas', 'corpo', 'efeito', 'troca')},
                 referencias=[dict(imagem='trabalho/vista.png', ensina='No quadro 30 a referencia mostra a pose que o pedido quer.'),
                              dict(fonte='base/README.md', ensina='Origem dos dados.'), dict(fonte='base/VFX.md', ensina='Efeito de contato.')]) | conclusao
        f = self.P.trabalho / 'causa.json'
        f.write_text(json.dumps(c))
        try:
            inv.investigar(self.P, self.arg(conclui=f))
        except SystemExit:                                  # arranjo errado tem de aparecer, não sair calado
            raise AssertionError(self.tela.getvalue()[-1500:]) from None

    def _resposta(self, nome, dados):
        f = self.P.trabalho / nome
        f.write_text(json.dumps(dados))
        return str(f)

    def _impresso(self, comando):
        """O JSON que a CLI imprime para o revisor: é tudo o que ele recebe."""
        inicio = self.tela.tell()
        self.cli(comando)
        t = self.tela.getvalue()[inicio:]
        return json.JSONDecoder().raw_decode(t[t.index('{'):])[0]

    def pode(self, achados=(), imagem=None):
        """Valida, registra a prova, faz as duas passagens e pergunta ao portão. -> (pode, motivos)

        O revisor é o PIOR caso: não vê defeito nenhum, diz que a queixa sumiu e responde `ok` a toda leitura pedida.
        O que for barrado, foi barrado por medida."""
        inicio = self.tela.tell()
        self.isolar()
        try:
            inv.validar(self.P, self.arg())
        except SystemExit as x:
            print(x)                                       # o laudo fica gravado; `pode` decide
        self.voltas += 1
        img = self.P.trabalho / f'prova_{self.voltas}.png'
        img.write_bytes(png(10 + self.voltas))
        self.cli('prova', 'p1', str(img), '--vi', f'No quadro {self.quadro} a queixa do pedido nao aparece mais nesta versao, rodada {self.voltas}.')
        quem = dict(skin=self.nome, quem='revisor cego sintetico', achados=[])
        cega = self._impresso('cega')
        self.cli('cega', self._resposta('cega.json', quem | dict(rodada=cega['rodada'], independente=True, achados=list(achados))))
        r = self._impresso('rodada')
        self.pedidas = r.get('leituras_pedidas', [])
        leituras = [dict(verificacao=x['verificacao'], clipes=x['clipes'], resposta='ok', quadros=self.quadros or f'0-{self.ultimo}', imagem=imagem or f'trabalho/{img.name}',
                         onde='nada estranho visto nesta acao pelo revisor sintetico') for x in self.pedidas]
        self.cli('critica', self._resposta('critica.json', quem | dict(rodada=r['rodada'], leituras=leituras, respostas=[
            dict(item='p1', pergunta='defeito_do_pedido', resposta='sim', quadros=str(self.quadro), onde='', imagem=f'trabalho/{img.name}')])))
        ok = self.so_pode()[0]
        return ok, self.tela.getvalue()[inicio:]

    def so_pode(self):
        inicio = self.tela.tell()
        try:
            self.cli('pode')
            ok = True
        except SystemExit:
            ok = False
        return ok, self.tela.getvalue()[inicio:]


@contextlib.contextmanager
def ensaios():
    with tempfile.TemporaryDirectory() as t:
        raiz = Path(t).resolve()
        # Outra sessão pode editar forja/ durante o ensaio: a identidade da ferramenta é fotografada uma vez.
        # Só ela é fixada; medidas, hashes do projeto e decisão do portão continuam os de produção.
        ferramenta = portao.ferramenta()
        with patch.object(estado, 'SKINS', raiz), patch.object(inv, 'GUARDA', raiz / '.guarda'), \
                patch.object(inv, 'paralelo', lambda tarefas, n: [f(*a) for f, *a in tarefas]), \
                patch.object(portao, 'ferramenta', lambda: ferramenta), patch.object(inv, 'ferramenta', lambda: ferramenta), \
                patch.object(banco, 'BANCO', raiz / '.catalogo/lol.sqlite'), patch.object(catalogo, 'BANCO', raiz / '.catalogo/lol.sqlite'), \
                patch.object(catalogo, 'RAIZ', raiz):                                # o índice deste ensaio some com ele
            tela = io.StringIO()
            with contextlib.redirect_stdout(tela), contextlib.redirect_stderr(io.StringIO()):
                yield lambda nome, monta: Ensaio(raiz, nome, monta, tela)


def _criterios(*nomes):
    return [dict(medida=n, alvo='riot±8') for n in nomes]


def _hipoteses(a, b):
    return [dict(causa='a junta do pedido', medida=a, resultado='confirmada', porque='difere do original nos quadros do pedido'),
            dict(causa='uma junta vizinha', medida=b, resultado='descartada', porque='coincide com o original neste clipe')]


SEM_PROTECAO = 'ensaio sem regiao declarada, para medir o que o portao acha sozinho'


def _conclui_joelho(protege=None):
    k = ('run:pernas.joelho_abre_l', 'run:pernas.joelho_eixo_l')        # só a perna esquerda dobra
    c = dict(criterios=_criterios('run:pernas.joelho_abre_l', 'run:pernas.joelho_eixo_l'), hipoteses=_hipoteses(*k))
    return c | (dict(protege=protege) if protege else dict(sem_protecao=SEM_PROTECAO))


def _corrida(x, partida, orig):
    grava(x.P, x.E, orig(x.E), 'orig')
    grava(x.P, x.E, partida(x.E))


def _d1(partida_corpo, entregue_corpo):
    def caso(x, fase):
        if fase == 'partida':
            _corrida(x, joelho(40, corpo=partida_corpo), joelho())
            x.investiga('o joelho esta aberto na corrida', 'run', _conclui_joelho())
        else:
            grava(x.P, x.E, joelho(corpo=entregue_corpo if fase == 'entregue' else True)(x.E))
    return boneco, caso


def _d2(x, fase):
    if fase == 'partida':
        _corrida(x, joelho(40), joelho())
        x.investiga('o joelho esta aberto na corrida', 'run', _conclui_joelho())
    else:
        grava(x.P, x.E, joelho(pico=40 if fase == 'entregue' else 0)(x.E))


def _d3(protegido):
    def caso(x, fase):
        if fase != 'partida':
            return grava(x.P, x.E, golpe(1, .4 if fase == 'entregue' else 1)(x.E))     # a esquerda fica onde estava
        _corrida(x, golpe(.4, .4), golpe(1, 1))     # com menos de .4 o cotovelo não dobra o bastante para ter eixo
        c = dict(criterios=_criterios('run:bracos.braco_varre_r', 'run:bracos.cotovelo_dobra_r'),
                 hipoteses=_hipoteses('run:bracos.braco_varre_r', 'run:bracos.cotovelo_dobra_l'))
        c |= (dict(protege=[dict(nome='empunhadura', ossos='^L_Hand$', ancora='R_Hand', compara=['movimento'])])
              if protegido else dict(sem_protecao=SEM_PROTECAO))
        x.investiga('o braco direito nao faz a trajetoria do golpe', 'run', c)
    return boneco, caso


def _d4(quadro):
    def caso(x, fase):
        if fase != 'partida':
            return pousa(x.P, 1, quadro if fase == 'entregue' else Q_EVENTO)
        pousa(x.P, 0)
        k = ('queda:pernas.joelho_max_l', 'queda:pernas.joelho_dobra_l')
        x.investiga('a queda dela esta dura, sem dobrar o joelho', 'queda',
                    dict(criterios=_criterios(*k), hipoteses=_hipoteses(*k), cenas={'queda': []},
                         sem_protecao=SEM_PROTECAO))
    return (lambda p: (queda(p),)), caso


def _d5(efeito, rosto=False, protegido=False):
    def caso(x, fase):
        if fase != 'partida':
            ruim = fase == 'entregue'
            aura(x.P, 200 if ruim and efeito else 30)
            return pinta(x.P, rosto=ruim and rosto)
        _corrida(x, joelho(), joelho())
        aura(x.P, 30, 'orig')
        aura(x.P, 30)
        c = dict(sem_medida='A lisura da textura so se julga olhando a imagem, nao ha numero para isto.',
                 hipoteses=[dict(causa='textura chapada', imagem='trabalho/vista.png', resultado='confirmada', porque='o quadro 30 mostra a area lisa')],
                 causa='A textura da roupa esta chapada em comparacao com a referencia.')
        c |= (dict(protege=[dict(nome='rosto', submeshes=['rosto'], compara=['forma', 'pesos', 'cor'])])
              if protegido else dict(sem_protecao=SEM_PROTECAO))
        x.investiga('a textura da roupa esta lisa demais', 'run', c)
    return boneco, caso


# nome: (montagem e fases, o que o motivo do bloqueio tem de dizer). Todo caso é barrado, e pelo motivo dele:
# os trechos são procurados só na lista de `estado pode`, não no que `validar` imprime.
CASOS = {
    'd1_tronco_sem_volta': (_d1(True, False), ['regressao tronco_fim', 'quadro 60']),
    'd1_tronco_ja_vinha_sem_volta': (_d1(False, False), ['tronco_fim', 'quadro 60', 'já vinha da partida']),
    'd2_pico_curto_no_joelho': ((boneco, _d2), ['regressoes', 'pernas.joelho_gira_l']),
    'd3_mao_solta_protegida': (_d3(True), ['protecao p1', 'empunhadura, mudou', 'l_hand sai', 'quadro 30', 'empunhadura_distancia']),
    'd3_mao_solta_sem_declarar': (_d3(False), ['empunhadura_distancia']),
    'd4_efeito_atrasado': (_d4(Q_TARDE), ['cena p1 queda', 'q6']),
    'd4_efeito_sem_disparo': (_d4(None), ['cena p1 queda', 'q6']),
    'd5_efeito_no_rosto': (_d5(efeito=True, protegido=True), ['regressao rosto', 'quadro 60']),
    'd5_tinta_no_rosto': (_d5(efeito=False, rosto=True, protegido=True), ['protecao p1', 'rosto, mudou', 'cor']),
}


@cache
def placar():
    r = {}
    with ensaios() as novo:
        for nome, ((monta, fases), motivo) in CASOS.items():
            x = novo(nome, monta)
            fases(x, 'partida')
            fases(x, 'entregue')
            ok, tela = x.pode()
            y = dict(entregue_passou=ok, tela=tela, marca=estado.marca(x.p))
            fases(x, 'corrigida')
            y['velha_passou'], y['tela_velha'] = x.so_pode()
            y['corrigida_passou'], y['tela_corrigida'] = x.pode()
            y['marca_corrigida'] = estado.marca(x.p)
            r[nome] = y
    return r


def resumo(r):
    return dict(executados=len(r), aprovados_na_entrega=sum(x['entregue_passou'] for x in r.values()),
                encontrados=sorted(n for n, x in r.items() if not x['entregue_passou']),
                escaparam=sorted(n for n, x in r.items() if x['entregue_passou']),
                falsos_bloqueios=sorted(n for n, x in r.items() if not x['corrigida_passou']),
                corrigidos_aprovados=sum(x['corrigida_passou'] for x in r.values()))


def _impede(tela):
    """Só o que `estado pode` lista como impedimento."""
    i = tela.rfind('AINDA NÃO PODE MOSTRAR')
    return tela[i:] if i >= 0 else ''


# ------------------------------------------------------------------ provas
def teste_a_mao_esquerda_perde_a_pega_no_meio_do_golpe():
    """A fixture do D3 medida no arquivo: cabo geométrico, contato na partida e na correção, lacuna interior na entrega."""
    from forja import integral_medidas as im
    with ensaios() as novo:
        monta, fases = CASOS['d3_mao_solta_sem_declarar'][0]
        x = novo('pega', monta)
        dist = {}
        for fase in ('partida', 'entregue', 'corrigida'):
            fases(x, fase)
            r = im.medir(Projeto(x.P.pasta), ['principal:run'])
            S = [z for z in r['series'] if z['propriedade'] == 'empunhadura_distancia' and z['lado'] == 'l']
            assert S, (fase, r['lacunas'])
            dist[fase] = np.array([np.inf if v is None else v for v in S[0]['valores']])
    for fase in ('partida', 'corrigida'):
        assert (dist[fase] <= 2).all(), (fase, dist[fase].max())
    solta = np.flatnonzero(dist['entregue'] > 2)
    assert len(solta) and 0 < solta[0] and solta[-1] < N - 1 and (np.diff(solta) == 1).all(), solta
    print('   métricas: pega perdida nos quadros', solta[0], 'a', solta[-1], '| maior distância', round(float(dist['entregue'].max()), 1), 'cm')


def teste_cache_de_series_separa_o_conteudo_do_anm():
    """Outro ANM, outra chave: a medida guardada da versão anterior não é regravada nem reaproveitada."""
    with ensaios() as novo:
        x = novo('chave', boneco)
        x.isolar()
        guardadas = lambda: {f.name: f.read_bytes() for f in inv.GUARDA.glob('in_*.json')}
        grava(x.P, x.E, joelho()(x.E), 'orig')
        grava(x.P, x.E, joelho()(x.E))
        inv.series_integrais(x.P, ['principal:run'])
        antes = guardadas()
        grava(x.P, x.E, joelho(40)(x.E))
        inv.series_integrais(x.P, ['principal:run'])
        depois = guardadas()
    assert len(antes) == 1 and len(depois) == 2 and all(depois[k] == v for k, v in antes.items()), (sorted(antes), sorted(depois))


def teste_bin_ligado_de_nome_comprido_nao_prende_o_portao():
    """A Annie liga 4 BINs de 216 a 796 letras, que no disco levam o hash no nome. A medida guardava o nome do jogo: `estado pode` dizia para sempre "medida feita em outro arquivo",
    e cada `validar` media tudo de novo."""
    longo = 'data/characters/arraia/arraia_multi_' + 'skins_skin3_' * 30 + '.bin'
    monta, fases = _d1(True, True)
    with ensaios() as novo:
        x = novo('comprido', monta)
        aura(x.P, 30, 'orig')                                             # clipe com efeito: a medida do rosto abre todos os BINs ligados
        b = fm.ler_bin(x.P.orig('a.bin'))
        b.links = [longo]
        fm.gravar_bin(x.P.orig('a.bin'), b)
        x.P.orig(longo).parent.mkdir(parents=True)
        fm.gravar_bin(x.P.orig(longo), _bin([]))
        fases(x, 'partida')
        fases(x, 'corrigida')
        ok, tela = x.pode()
        assert ok, _impede(tela)
        V = json.loads((x.P.trabalho / 'integral.json').read_text())['versoes']
        for nome, orig in (('exportacao', False), ('original', True)):
            assert V[nome]['arquivos'].keys() <= integral.manifesto(x.p, orig).keys(), nome
        assert list(inv.GUARDA.glob('in_*.json')), 'a medida do clipe não ficou guardada para a próxima validação'
        assert integral._abre(x.p)(longo).is_file()


def teste_a_linha_se_entende_sem_conhecer_a_ferramenta():
    """Três linhas que um novato não entendeu: `passo_de_rotacao malha 718771fa: antes 8.3, agora 18.3` (que osso?), `coordenacao_progresso ... 148` (que unidade?) e `8 por explicar` (com que comando?)."""
    RUN = 'principal:run'
    def serie(prop, regiao, unidade, valores, lado='c', variante='718771fa', **k):
        return dict(propriedade=prop, regiao=regiao, lado=lado, variante=variante, clipe=RUN, unidade=unidade, valores=valores, fps=30., **k)
    dados = lambda *S: dict(series=list(S), lacunas=[], arquivos={}, clipes={RUN: dict(quadros=6, variantes={'718771fa': 30.})})
    giro = lambda pico, **k: serie('passo_de_rotacao', 'malha', 'graus/quadro', [None, 2., pico, 2., 2., 2.], osso=[None, 'Root', 'Fogo03_2', 'Root', 'Root', 'Root'], **k)
    longe = lambda x: serie('tronco_comprimento', 'tronco', 'razao', [1., 1., x, 1., 1., 1.])
    pega = lambda cm: serie('empunhadura_distancia', 'arma:L_Weapon', 'cm', [0., 0., cm, 0., 0., 0.], lado='l')

    def pior(nome, agora, riot, partida=None):
        i = integral._regressao(nome, RUN, agora, riot, [('partida:lava', partida or riot)]) if partida else integral._qualidade(nome, RUN, agora, riot)
        assert i['bloqueia'] and '718771fa' not in i['motivo'] and not any(p in i['motivo'] for p in SERIES_TECNICAS), i['motivo']
        return i['motivo']
    SERIES_TECNICAS = ('passo_de_rotacao', 'tronco_comprimento', 'malha:', 'sem par', 'teto')
    m = pior('giro', dados(giro(118.3)), dados(giro(8.)), dados(giro(8.3)))
    assert all(x in m for x in ('osso Fogo03_2', 'antes 8.3 graus', 'agora 118 graus no quadro 2,', 'a versão de partida do pedido lava')), m
    assert integral._regressao('giro', RUN, dados(giro(18.3)), dados(giro(8.)), [('partida:lava', dados(giro(8.3)))])['estado'] == 'aprovado', 'mecha que gira 18 graus por quadro não é defeito: o limite é 90'
    assert ', osso' not in pior('giro', dados({k: v for k, v in giro(118.3).items() if k != 'osso'}), dados(giro(8.)), dados(giro(8.3))), 'medida guardada antes disto não diz o osso, e não inventa'
    m = pior('giro', dados(giro(118.3)), dados(giro(8.)))
    assert 'O limite é 90 graus' in m and 'e o original chega a 8 graus' in m, m
    m = pior('empunhadura_distancia', dados(pega(12.33)), dados(pega(1.)))
    assert 'mão esquerda, arma em L_Weapon: 12.3 cm no quadro 2' in m and 'Até 1.5 cm de diferença não se nota' in m and './f investigar NOME ID --exagero empunhadura_distancia:run' in m, m
    m = pior('tronco', dados(longe(1.2)), dados(longe(1.)), dados(longe(1.)))
    assert 'comprimento do tronco fora do repouso: antes 0%, agora 20% no quadro 2' in m, m
    rosto = lambda *v: serie('rosto_muda', 'cabeca:rosto', 'de', list(v))
    passa, fica = dados(rosto(None, 80., 80., 80., None, None)), dados(rosto(None, 40., 40., 40., 40., 40.))
    assert not integral._qualidade('rosto', RUN, passa, dados())['bloqueia'], 'a shuriken que cruza o rosto em 3 quadros do arremesso não o esconde'
    assert '40 de diferença de cor no quadro 5 (quadros 4 a 5)' in pior('rosto', fica, dados()), integral._qualidade('rosto', RUN, fica, dados())['motivo']
    dois = dados(giro(118.3), giro(130., variante='abcd1234'))
    m = integral._regressao('giro', RUN, dois, dois | dict(series=[]), [('partida:lava', dados(giro(8.3), giro(8.3, variante='abcd1234')))])['motivo']
    assert 'variante abcd1234' in m and m.endswith('e mais 1 medida'), m                          # com duas variantes do mesmo clipe, o código diz qual
    r = dict(series=[giro(3.) | dict(clipe='run', metodo='x')], lacunas=[], dependencias={})
    assert integral.normalizar(r)['series'][0]['osso'][2] == 'Fogo03_2', 'o osso do medidor chega ao registro'
    m, faca = inv.piora_dita([dict(medida='contato:run.pedra dentro de cabeca')], 3, 'minha')
    assert m == '1 piora por explicar, 3 aceitas por escrito' and './f investigar minha --aceita "contato:run.pedra dentro de cabeca" --porque "' in faca, (m, faca)
    assert inv.piora_dita([], 1, 'minha') == ('0 pioras por explicar, 1 aceita por escrito', '')
    diz = lambda m, **k: inv.medida_dita(dict(medida=m, riot=783.3, antes=783.3, agora=416.7) | k)
    assert 'agora 416.7' in diz('vfx:Annie_Base_Q_mis.auge') and 'ms até o efeito ficar mais forte' in diz('vfx:Annie_Base_Q_mis.auge')
    assert diz('contato:run.pedra dentro de cabeca', quadro=7).endswith('no quadro 7, em cm') and 'para onde a ponta do pé aponta' in diz('run:pernas.pe_aponta_l')
    item = lambda estado, fase='tecnica': dict(prova='qualidade', estado=estado, fase=fase, bloqueia=estado not in ('aprovado', 'nao_aplicavel'))
    linha = inv.provas_ditas([item('aprovado'), item('reprovado'), item('inconclusivo', 'revisao'), item('inconclusivo'), item('nao_executado', 'revisao'), item('nao_aplicavel')])[1]
    assert linha == 'prova de qualidade: 5 verificações cabem nesta versão. 1 passou, 1 reprovou e 3 ainda sem resposta: 2 esperam o revisor, 1 espera medida ou conserto. 1 não cabe', linha


def teste_mao_solta_o_relatorio_diz_empunhadura_e_intervalo():
    faltas = {}
    for nome in ('d3_mao_solta_protegida', 'd3_mao_solta_sem_declarar'):
        linhas = [l for l in _impede(placar()[nome]['tela']).splitlines() if 'empunhadura_' in l]
        if not any(re.search(r'quadros \d+\s*(a|-|–)\s*\d+', l) for l in linhas):
            faltas[nome] = [l[:160] for l in linhas] or 'nenhuma linha com a série de empunhadura'
    assert not faltas, f'sem o intervalo da pega perdida: {faltas}'


def _critica_recusa(prepara, quadros='0-60'):
    """Caso são; a segunda passagem cita a mídia que `prepara(trabalho)` deixar e diz `quadros`. -> None se recusou"""
    with ensaios() as novo:
        x = _sao(novo, 'midia_ruim')
        x.P.trabalho.mkdir(exist_ok=True)
        nome = prepara(x.P.trabalho)
        x.quadros = quadros
        try:
            ok, _ = x.pode(imagem=nome and f'trabalho/{nome}')
        except SystemExit:
            return None
        assert x.pedidas, 'o caso precisa pedir leituras'
        return ok


def teste_png_invalido_nao_serve_de_imagem():
    def prepara(t):
        (t / 'falso.png').write_bytes(b'isto nao e um PNG')
        return 'falso.png'
    assert (ok := _critica_recusa(prepara)) is None, f'a crítica aceitou um PNG inválido (pode={ok})'


def teste_quadro_que_o_clipe_nao_tem_nao_vale():
    assert (ok := _critica_recusa(lambda t: None, quadros='9999')) is None, f'a crítica aceitou o quadro 9999 num clipe de {N} quadros (pode={ok})'


def teste_imagem_de_leitura_trocada_depois_nao_vale():
    with ensaios() as novo:
        x = _sao(novo, 'leitura_trocada')
        x.P.trabalho.mkdir(exist_ok=True)
        f = x.P.trabalho / 'leitura.png'
        f.write_bytes(png(2))
        ok, tela = x.pode(imagem='trabalho/leitura.png')
        assert ok, tela[-900:]
        f.write_bytes(png(3))
        assert not x.so_pode()[0], 'a imagem citada na leitura foi trocada e a versão continua liberada'


# ------------------------------------------------------------------
def teste_cinco_defeitos_ate_o_pode():
    r = placar()
    s = resumo(r)
    assert s['falsos_bloqueios'] == [], {n: r[n]['tela_corrigida'][-900:] for n in s['falsos_bloqueios']}
    faltam = {nome: [t for t in motivo if t not in _impede(r[nome]['tela'])] for nome, (_, motivo) in CASOS.items()}
    assert all(m for _, m in CASOS.values()) and not (faltam := {k: v for k, v in faltam.items() if v}), f'barrado sem o motivo do caso: {faltam}'
    assert s['executados'] == len(CASOS) == 9
    assert s['escaparam'] == [], f"passaram com defeito (revisor sintético respondeu ok): {s['escaparam']}"


def teste_correcao_exige_prova_e_validacao_novas():
    for nome, x in placar().items():
        assert x['marca'] != x['marca_corrigida'], nome
        assert not x['velha_passou'], nome
        assert 'a prova é de antes' in x['tela_velha'] and 'desatualizadas' in x['tela_velha'], (nome, x['tela_velha'])


def teste_evidencia_trocada_depois_de_aprovada():
    monta, fases = CASOS['d2_pico_curto_no_joelho'][0]
    with ensaios() as novo:
        x = novo('troca', monta)
        fases(x, 'partida')
        fases(x, 'corrigida')
        assert x.pode()[0]
        prova = x.P.trabalho / 'prova_1.png'
        antes = prova.read_bytes()
        prova.write_bytes(antes + b'!')
        ok, tela = x.so_pode()
        assert not ok and 'a imagem foi trocada' in tela, tela
        prova.write_bytes(antes)
        assert x.so_pode()[0]
        (x.P.trabalho / 'vista.png').unlink()                   # a prévia citada pode sumir: a investigação guardou a dela
        assert x.so_pode()[0]
        guardada, = (x.p / '.investigacao/imagens').iterdir()
        guardada.write_bytes(png(4))
        ok, tela = x.so_pode()
        assert not ok and ('referência' in tela or 'investigação' in tela), tela


def teste_exagero_so_passa_aceito_por_escrito_e_vale_uma_versao():
    monta, fases = CASOS['d2_pico_curto_no_joelho'][0]
    medida = 'run:pernas.joelho_gira_l'
    with ensaios() as novo:
        x = novo('exagero', monta)
        fases(x, 'partida')
        fases(x, 'entregue')
        assert not x.pode()[0]
        for porque in (None, 'porque sim'):
            try:
                inv.investigar(x.P, x.arg(aceita=medida, porque=porque))
            except SystemExit:
                pass
            else:
                raise AssertionError('aceitou exagero sem justificativa')
        inv.investigar(x.P, x.arg(aceita=[medida, 'run:pernas.joelho_gira_r'], porque='o dono quer o estalo do joelho como assinatura deste passo, visto no quadro 30'))
        ok, tela = x.pode()
        assert ok and 'piora aceita em ' + medida in tela and 'coxa_lado' not in tela, tela        # a coxa que abre junto é a mesma pose nova: outra pose não é piora, e não pede outro aceite
        grava(x.P, x.E, joelho(pico=55)(x.E))                   # versão nova: o aceite antigo não vale
        ok, tela = x.pode()
        assert not ok and 'joelho_gira_l' in tela, tela


def teste_ferramenta_nova_refaz_a_investigacao_da_mesma_partida():
    """Atualizar a Forja no meio de uma skin derrubava todas as investigações, e a versão de partida já tinha sido editada: não havia como refazer."""
    monta, fases = CASOS['d2_pico_curto_no_joelho'][0]
    with ensaios() as novo:
        x = novo('renova', monta)
        fases(x, 'partida')
        fases(x, 'corrigida')
        ler = lambda: json.loads((x.p / '.investigacao/p1.json').read_text())
        era = [k['antes'] for k in ler()['conclusao']['criterios']]
        (x.P.trabalho / 'vista.png').unlink()                   # nem a imagem citada precisa ainda estar em `trabalho`
        with patch.object(portao, 'ferramenta', lambda: 'outra'), patch.object(inv, 'ferramenta', lambda: 'outra'):
            inteira = (x.p / '.investigacao/p1.json').read_bytes()
            with patch.object(inv, '_concluir', side_effect=OSError(28, 'disco cheio')):
                try:
                    inv.investigar(x.P, x.arg(id=None, renova=True))
                except OSError:
                    pass
                else:
                    raise AssertionError('engoliu o erro do disco')
            assert (x.p / '.investigacao/p1.json').read_bytes() == inteira and not list((x.p / '.investigacao').glob('*.antes')), 'disco cheio no meio não pode levar a conclusão'
            assert './f investigar renova --renova' in portao.pendencias(x.p, estado.ler(x.p)['pedidos'][0], ler())[0]
            inv.investigar(x.P, x.arg(id=None, renova=True))
            assert ler()['ferramenta'] == 'outra' and [k['antes'] for k in ler()['conclusao']['criterios']] == era, 'a partida é a de antes da edição, não a versão de agora'
            ok, tela = x.pode()
            assert ok and 'retrospectiva' not in tela, tela[-900:]


def teste_clipe_que_o_grafo_perdeu_e_dito_e_o_arquivo_trocado_nao():
    """A cobertura contava pelo nome do arquivo. Skin que troca o arquivo de um clipe, o jeito normal de fazer uma, ficava com "clipe faltando" para sempre."""
    monta, fases = _d5(efeito=False)
    with ensaios() as novo, nomes_da_prova():
        x = novo('perdeu', monta)
        fases(x, 'partida')
        fases(x, 'corrigida')
        x.P.saida('anim/outra.anm').write_bytes(x.P.orig('anim/run.anm').read_bytes())
        for troca, falta in ((lambda c: setattr(fm.campo(fm.campo(c, 'mAnimationResourceData'), 'mAnimationFilePath'), 'dado', 'anim/outra.anm'), False), (None, True)):
            g = fm.ler_bin(x.P.orig('g.bin'))
            for e in g.entradas:
                mapa = fm.valor(e, 'mClipDataMap')
                if troca:
                    [troca(c) for _, c in mapa]
                else:
                    mapa.clear()
            fm.gravar_bin(x.P.saida('g.bin'), g)
            ok, tela = x.pode()
            assert ('o grafo perdeu o clipe Run' in tela) == falta, (falta, tela[-1500:])


def teste_ausencia_declarada_passa_e_calada_nao():
    for motivo in (None, 'o dono pediu a mao vazia nesta versao, sem a arma sintetica'):     # o calado primeiro: roda mesmo se o outro falhar
        with ensaios() as novo:
            x = novo('ausencia', boneco)
            _corrida(x, joelho(40), joelho())
            z = dict(nome='arma', submeshes=['arma_r']) | (dict(ausente=motivo) if motivo else {})
            x.investiga('o joelho esta aberto na corrida', 'run', _conclui_joelho([z]))
            grava(x.P, x.E, joelho()(x.E))
            d = fm.ler_skn(x.P.orig('corpo.skn'))
            subs = list(d['subs'])
            k = next(i for i, s in enumerate(subs) if s[0] == 'arma_r')
            nome, v0, nv, i0, ni = subs[k]
            idx = np.r_[d['idx'][:i0], d['idx'][i0 + ni:]]
            subs[k:] = [(nome, v0, nv, i0, 0)] + [(n, a, b, i - ni, m) for n, a, b, i, m in subs[k + 1:]]     # retirada: fica o nome, sem triângulo
            fm.gravar_skn(x.P.saida('corpo.skn'), subs, idx, d['v'])
            ok, tela = x.pode()
            if motivo:
                assert ok and 'arma saiu de propósito' in tela, tela
            else:
                assert not ok and 'protecao p1' in tela and 'arma' in tela, tela


def teste_leitura_conjunta_nao_cita_quadro_que_um_dos_clipes_nao_tem():
    Q = {'principal:run': N, 'principal:curto': 3}
    with tempfile.TemporaryDirectory() as t:
        p = Path(t).resolve()
        (p / 'trabalho').mkdir()
        (p / 'trabalho/a.png').write_bytes(png(1))

        def le(quadros, *clipes):
            x = dict(verificacao='giro', clipes=list(clipes), resposta='ok', quadros=quadros, imagem='trabalho/a.png',
                     onde='nada estranho visto nesta acao pelo revisor sintetico')
            try:
                return bool(integral.leituras(p, dict(leituras=[x]), lambda f: 1, Q=Q))
            except ValueError as e:
                assert 'não existe' in str(e), e
                return False

        assert le('q2', 'run', 'curto') and le('q42', 'run') and not le('q42', 'curto')
        assert not le('q42', 'run', 'curto'), 'q42 aceito numa leitura que inclui o clipe de 3 quadros'


def teste_fala_da_aprovacao_visual_segue_para_a_entrega_seguinte():
    with ensaios() as novo:
        x = _sao(novo, 'aprovada')
        ok, tela = x.pode()
        assert ok, tela[-900:]
        x.cli('veredito', 'p1', 'aprovado', 'gostei do joelho, pode ficar assim')
        e = estado.ler(x.p)
        assert e['vereditos'][-1].get('medidas'), 'o caso precisa guardar a medida aprovada'
        [a] = integral.aprovacoes(x.p, e, ())
    fala = e['pedidos'][0]['fala']
    assert a.get('fala') == fala, f'a fala aprovada não segue: {a.get("fala")!r}, esperada {fala!r}'
    r = integral._historico(dict(a, criterios=[]), {}, [])              # aprovação só visual: vale pela fala
    assert 'perna' in r['motivo'] and r['estado'] == 'inconclusivo', r['motivo']


def _estalo(n, escalas):
    """Série `malha_estalo` de um clipe de `n` quadros parado, só com a mão esquerda em `escalas[quadro]`. -> valores ou None"""
    from forja import integral_medidas as im
    with tempfile.TemporaryDirectory() as t:
        P, E = boneco(Path(t) / 'a')
        W = joelho()(E)[:n].copy()
        grava(P, E, W, 'orig')
        for q, k in escalas.items():
            W[q, E.id('L_Hand'), :3, :3] *= k
        grava(P, E, W)
        L = [s['valores'] for s in im.medir(P, ['run'])['series'] if s['propriedade'] == 'malha_estalo']
    return np.array(L[0], float) if L else None


def teste_estalo_de_aresta_em_cinco_quadros_com_retorno():
    v = _estalo(5, {2: 1.5})
    assert v is not None, 'sem série: 5 quadros já formam a janela de 4'
    assert v[2] > 1 and np.isnan(v[[0, 1, 3, 4]]).all(), v


def teste_quatro_quadros_nao_formam_janela_de_estalo():
    assert _estalo(4, {2: 1.5}) is None


def teste_ocultacao_nao_simula_salto_de_aresta():
    # A mão só está em cena do quadro 3 ao 5, sempre do mesmo tamanho: aparecer e sumir não é aresta que cresce e volta.
    v = _estalo(9, {q: .001 for q in (0, 1, 2, 6, 7, 8)})
    assert v is not None and np.nanmax(v) < .1, v


def teste_pacote_refeito_igual_exige_par_cego_e_informado_novo():
    """Pacote refeito byte a byte: a marca fica e os selos cego e informado são novos, pela geração. A cega anterior não vale para uma
    informada atual, e o mesmo revisor libera com uma dupla fresca."""
    with ensaios() as novo:
        x = _sao(novo, 'refeito')
        ok, tela = x.pode()
        assert ok, tela[-900:]                                              # controle: o par completo libera
        img = x.P.trabalho / 'prova_1.png'
        quem = dict(skin=x.nome, quem='revisor cego sintetico', achados=[])

        def cega():
            x.cli('cega', x._resposta('cega.json', quem | dict(rodada=x._impresso('cega')['rodada'], independente=True)))

        def informada(volta):
            r = x._impresso('rodada')
            leituras = [dict(verificacao=y['verificacao'], clipes=y['clipes'], resposta='ok', quadros=f'0-{x.ultimo}', imagem='trabalho/prova_1.png',
                             onde=f'nada estranho visto nesta acao, leitura {volta}') for y in pedidas]
            x.cli('critica', x._resposta('critica.json', quem | dict(rodada=r['rodada'], leituras=leituras, respostas=[
                dict(item='p1', pergunta='defeito_do_pedido', resposta='sim', quadros=str(x.quadro), onde=f'volta {volta}', imagem='trabalho/prova_1.png')])))

        pedidas, selos, marca = x.pedidas, estado.selos(x.p, estado.ler(x.p)), estado.marca(x.p)
        time.sleep(2.1)                                                     # `quando` é em segundos e o portão tolera 1 s
        for f in (x.p / 'trabalho/pacote').rglob('*'):
            if f.is_file():
                f.write_bytes(f.read_bytes())                               # pacote refeito, byte a byte igual
        x.isolar()
        inv.validar(x.P, x.arg())
        os.utime(img)                                                       # mesma imagem, gerada de novo
        x.cli('prova', 'p1', str(img), '--vi', f'No quadro {x.quadro} a queixa do pedido nao aparece mais nesta versao, rodada 1.')
        novos = estado.selos(x.p, estado.ler(x.p))
        assert estado.marca(x.p) == marca, 'o caso precisa do mesmo conteúdo'
        assert all(a != b for a, b in zip(selos, novos)), ('cego e informado pedem selo novo', selos, novos)

        falhas = []
        informada(2)
        ok, tela = x.so_pode()
        if ok:
            falhas.append('liberou com a cega de antes do pacote somada a uma informada nova')
        else:
            assert re.search(r'cega|independente|revis', _impede(tela)), _impede(tela)
        time.sleep(1.1)
        try:
            cega()
            informada(3)
            ok, tela = x.so_pode()
            if not ok:
                falhas.append('par novo do mesmo revisor não libera: ' + _impede(tela)[:300])
        except SystemExit as e:
            falhas.append(f'o mesmo revisor não consegue refazer o par: {e}')
        assert not falhas, falhas


def teste_propriedades_temporais_das_fixtures():
    """A verdade que o portão não vê, lida do arquivo exportado: região, lado e quadros."""
    with tempfile.TemporaryDirectory() as t:
        P, E = boneco(Path(t) / 'a')

        def poses(f):
            grava(P, E, f(E))
            T, R, S = fm.ler_anm(P.saida('anim/run.anm'), E.sk)[:3]
            return E.fk(T, R, S)

        def yaw(W):
            d = W[:, E.id('L_Knee'), :3, 3] - W[:, E.id('L_Hip'), :3, 3]
            return np.degrees(np.arctan2(d[:, 0], -d[:, 1]))

        def fora(a, b, limite):
            return np.flatnonzero(np.abs(a - b) > limite).tolist()

        assert fora(yaw(poses(joelho(pico=40))), yaw(poses(joelho())), 5) == list(PICO)
        alto = lambda W: W[:, E.id('Neck'), 2, 3] - W[:, E.id('Pelvis'), 2, 3]
        bom, mole = alto(poses(joelho())), alto(poses(joelho(corpo=False)))
        assert np.allclose(bom[0], bom[-1], atol=.01) and (mole[SEM_VOLTA.start:] < .85 * bom[SEM_VOLTA.start:]).all()
        aperto = lambda W: np.linalg.norm(W[:, E.id('L_Hand'), :3, 3] - W[:, E.id('R_Hand'), :3, 3], axis=1)
        preso, solto = aperto(poses(golpe(1, 1))), aperto(poses(golpe(1, .4)))
        assert np.ptp(preso) < .01 and fora(solto, preso, .05)[0] <= GOLPE.start and fora(solto, preso, .05)[-1] >= GOLPE.stop - 1


def _rosto_coberto(P):
    """Parte da pele verde do rosto que a prévia real troca quando o efeito acende, no quadro 15."""
    palco, previa, px = cv.Palco(P, 'run'), Previa(P), 256
    toca, fora = cv.disparos(P, palco, previa, ())
    assert toca and not fora, fora
    larg, centro = cv._camera(palco, toca, previa, N - 1)
    sem, previa.fundura = palco.desenhar(15, px, larg, centro, fundo=cv.CHAO)
    com = sem.copy()
    for x in toca:
        cv.soltar(palco, previa, x, 15, com, px, larg, centro)
    rosto = (sem[..., 1] > 2 * sem[..., 0]) & (sem[..., 1] > 2 * sem[..., 2])
    assert rosto.sum() > 20, 'o rosto não aparece na câmera'
    return float((np.abs(com - sem).max(-1)[rosto] > cv.VISTO).mean())


def teste_efeito_da_fixture_cobre_o_rosto():
    with tempfile.TemporaryDirectory() as t, contextlib.redirect_stderr(io.StringIO()):
        P, E = boneco(Path(t) / 'a')
        grava(P, E, joelho()(E), 'orig')
        grava(P, E, joelho()(E))
        aura(P, 30, 'orig')
        cobre = []
        for altura in (30, 200):
            aura(P, altura)
            cobre.append(_rosto_coberto(P))
        assert cobre[0] < .05 and cobre[1] > .6, cobre


def teste_medidas_integrais_acham_a_janela():
    """Contrato de `integral_medidas.medir`. Sem o módulo, conta como não executado."""
    if not importlib.util.find_spec('forja.integral_medidas'):
        return 'forja/integral_medidas.py ainda não existe'
    from forja import integral_medidas as im

    def series(P, **k):
        r = im.medir(P, ['run'], **k)
        assert set(r) >= {'series', 'lacunas', 'dependencias'} and isinstance(r['lacunas'], list) and isinstance(r['dependencias'], dict)
        d = {}
        for s in r['series']:
            assert set(s) >= {'propriedade', 'regiao', 'lado', 'clipe', 'variante', 'unidade', 'valores', 'fps', 'metodo'}, s
            assert s['unidade'] and s['metodo'] and s['fps'] > 0
            chave = tuple(str(s[c]) for c in ('propriedade', 'regiao', 'lado', 'clipe', 'variante'))
            assert chave not in d, chave
            d[chave] = np.array(s['valores'], float)
        assert d
        return d

    for defeito, janela in ((joelho(pico=40), PICO), (joelho(corpo=False), SEM_VOLTA), (golpe(1, .4), GOLPE)):
        base = golpe(1, 1) if janela == GOLPE else joelho()
        with tempfile.TemporaryDirectory() as t:
            P, E = boneco(Path(t) / 'a')
            grava(P, E, base(E), 'orig')
            grava(P, E, base(E))
            bom, riot = series(P), series(P, original=True)
            assert bom.keys() == riot.keys()
            assert all(np.allclose(bom[k], riot[k], equal_nan=True) for k in bom), 'igual ao original tem de medir igual'
            grava(P, E, defeito(E))
            ruim = series(P)
            mudou = {k: np.nan_to_num(np.abs(ruim[k] - bom[k])) for k in bom.keys() & ruim.keys() if len(ruim[k]) == len(bom[k])}
            achou = [k for k, d in mudou.items() if len(d) in (N, N - 1) and d.max() > 1e-6 and int(d.argmax()) in janela]
            assert achou, f'nenhuma série aponta a janela {janela.start}-{janela.stop - 1}'
            abertos, usadas = {}, {k for k in ruim if k[0] in integral._PROPS}
            for _ in range(2):                                              # só o que o registro usa, com a malha já aberta na segunda: os mesmos números
                so = series(P, so=integral._PROPS, abertos=abertos)
                assert usadas and set(so) == usadas and all(np.array_equal(so[k], ruim[k], equal_nan=True) for k in so)


# ------------------------------------------------------------------ toda comparação usa o catálogo
def _portao_exige():
    """O fluxo de liberação já chama `catalogo_comparacao`?"""
    return any('catalogo_comparacao' in (estado.RAIZ / f'forja/{m}.py').read_text(encoding='utf8')
               for m in ('portao', 'investiga', 'estado', 'integral') if (estado.RAIZ / f'forja/{m}.py').is_file())


def _caso_sao(nova, id_='sao'):
    """Corrida que começa com o problema pedido e é entregue sem segundo defeito. -> Ensaio pronto para `pode`."""
    monta, fases = _d1(True, True)
    x = nova(id_, monta)
    fases(x, 'partida')
    fases(x, 'corrigida')
    return x


@contextlib.contextmanager
def _sem_sqlite(x):
    def proibido(*a, **k):
        raise AssertionError('consultou SQLite com o catálogo indisponível')
    ausente = x.P.pasta.parent / 'sem_base.sqlite'
    with patch.object(banco, 'BANCO', ausente), patch.object(catalogo, 'BANCO', ausente), patch.object(sqlite3, 'connect', proibido):
        yield
    assert not ausente.exists()


def teste_sem_catalogo_o_portao_recusa_por_esse_motivo():
    with ensaios() as nova:
        x = _caso_sao(nova)
        with _sem_sqlite(x):
            try:
                ok, tela = x.pode()
            except SystemExit as recusa:                     # a passagem cega nem começa sem catálogo
                ok, tela = False, str(recusa)
            assert not x.so_pode()[0]
        assert not ok and 'catálogo' in tela.lower(), tela
        ok, tela = x.pode()                                  # com catálogo, libera; sem ele depois, o que já passou deixa de passar
        assert ok, tela
        with _sem_sqlite(x):
            ok, tela = x.so_pode()
        assert not ok and 'catálogo' in tela.lower(), tela


def teste_com_catalogo_pequeno_o_caso_sao_passa():
    with ensaios() as nova:
        ok, tela = _caso_sao(nova).pode()
    assert ok, tela


def teste_comparacao_ausencia_hash_e_referencia():
    """`consultar(p, *, ids=())` contra o banco pequeno: aprovação, sem banco, item ausente e hash vencido."""
    if not importlib.util.find_spec('forja.catalogo_comparacao'):
        return 'forja/catalogo_comparacao.py ainda não existe'
    from forja import catalogo_comparacao as cc
    with ensaios() as nova:
        x = _caso_sao(nova)
        catalogo_pequeno(banco.BANCO, x.P, extra=('outro',))

        def consulta(*ids):
            r = cc.consultar(x.P.pasta, ids=ids)
            assert set(r) >= {'estado', 'motivo', 'patch', 'registros', 'assinatura'} and r['estado'] in ('ok', 'inconclusivo'), r
            assert (r['estado'] == 'ok') == bool(r['assinatura']), r
            return r

        boa = consulta('outro/0')                           # referência válida, sem lote nem índice
        assert boa['estado'] == 'ok' and boa['patch'] == 'ensaio' and [z['id'] for z in boa['registros']] == [f'{x.P.campeao}/0', 'outro/0'], boa
        assert consulta('outro/0')['assinatura'] == boa['assinatura']
        with _sem_sqlite(x):
            r = consulta('outro/0')
            assert r['estado'] == 'inconclusivo' and 'catálogo' in r['motivo'] and not r['registros'], r
        r = consulta('sumido/0')
        assert r['estado'] == 'inconclusivo' and 'sumido/0' in r['motivo'], r

        with contextlib.closing(sqlite3.connect(banco.BANCO)) as db, db:            # a linha da referência mudou no banco
            db.execute("update skins set nome='outra edição' where ch='outro'")
        assert consulta('outro/0')['assinatura'] != boa['assinatura']
        anm = next(x.P.orig('anim').glob('*.anm'))                                  # o original já não é o do patch: hash vencido
        anm.write_bytes(anm.read_bytes() + b'\0')
        r = consulta('outro/0')
        assert r['estado'] == 'inconclusivo' and 'ANMs originais' in r['motivo'], r


# ------------------------------------------------------------------ o que não pode liberar
ACHADO = dict(regiao='joelho esquerdo', quadros='30-33', onde='o joelho abre para fora e volta de estalo', gravidade='bloqueante')


def _sao(novo, nome):
    """O caso são do joelho, já corrigido."""
    monta, fases = CASOS['d2_pico_curto_no_joelho'][0]
    x = novo(nome, monta)
    fases(x, 'partida')
    fases(x, 'corrigida')
    return x


def teste_portao_sem_pedidos_nao_libera():
    with ensaios() as novo:
        x = novo('vazio', boneco)
        x.cli('iniciar')
        ok, tela = x.so_pode()
        assert not ok and 'nenhum pedido' in tela, tela


def teste_zero_series_de_regressao_nao_libera():
    with ensaios() as novo:
        x = _sao(novo, 'sem_series')
        assert x.pode()[0]
        itens = json.loads((x.P.trabalho / 'integral.json').read_text())['itens']
    for i in itens:
        if i['prova'] == 'regressao' and i['verificacao'] in integral.SERIES:
            i.update(estado='nao_aplicavel', bloqueia=False)
    assert any('regress' in m for m in integral.problemas(itens)), 'nenhuma série de regressão rodou e nada impede'


def teste_trocar_midia_nao_apaga_achado_bloqueante():
    with ensaios() as novo:
        x = _sao(novo, 'troca_midia')
        ok, tela = x.pode(achados=[ACHADO])
        assert not ok and 'joelho esquerdo' in tela and '30-33' in tela, tela[-900:]
        ok, tela = x.pode()                       # mesma versão, imagem nova, revisão que não cita o achado
        assert not ok, 'a imagem nova apagou o achado bloqueante da mesma versão: ' + tela[-600:]


def teste_json_nao_serve_de_imagem():
    with ensaios() as novo:
        x = _sao(novo, 'json_imagem')
        x.P.trabalho.mkdir(exist_ok=True)
        (x.P.trabalho / 'nao_e_imagem.json').write_text('{}')
        x.pode()
        assert x.pedidas, 'o caso precisa pedir leituras para exercitar `imagem`'
        try:
            x.pode(imagem='trabalho/nao_e_imagem.json')
        except SystemExit:
            return
        raise AssertionError('a crítica aceitou um JSON como imagem de leitura')

def relatorio(r):
    """Placar pelo caminho `estado pode`: a mesma entrada dá as mesmas linhas, sem hora nem caminho temporário."""
    motivo = lambda t: next((l[2:][:110] for l in t[t.find('AINDA NÃO PODE'):].splitlines() if l.startswith('- ')), '') if 'AINDA NÃO PODE' in t else ''
    return [f"{n}: antes {'PASSOU' if x['entregue_passou'] else 'barrado'} | velha {'PASSOU' if x['velha_passou'] else 'barrada'} | "
            f"depois {'passou' if x['corrigida_passou'] else 'BARRADO'} | {motivo(x['tela'])}" for n, x in r.items()]


def teste_metrica_ausente_nao_se_aprova_por_imagem():
    """O original tinha a medida e a versão nova não a produz: um `ok` sobre imagem não vale como medida."""
    with ensaios() as novo:
        x = _sao(novo, 'sem_metrica')
        x.pode()
        blob = json.loads((x.P.trabalho / 'integral.json').read_text())
        V = blob['versoes']
        agora = dict(V['exportacao'], series=[z for z in V['exportacao']['series'] if z['propriedade'] != 'tronco_comprimento'])
        item = integral._qualidade('tronco', 'principal:run', agora, V['original'])
        assert item['estado'] == 'inconclusivo' and 'a versão nova não' in item['motivo'], item
        itens = [item if i['id'] == item['id'] else i for i in blob['itens']]
        assert item in itens, item['id']
        e = estado.ler(x.p)
        leituras = e['criticas'][-1]['leituras']
        leituras.append(dict(leituras[0], verificacao='tronco', clipes=['principal:run'], resposta='ok'))
        integral.revisar(x.p, itens, e, estado.marca(x.p), *estado.selos(x.p, e))
        assert item['estado'] == 'inconclusivo' and item['bloqueia'], f"aprovada por imagem sem medida: {item['estado']} {item['motivo']}"


if __name__ == '__main__':
    falhas = 0
    for n, f in list(globals().items()):
        if n.startswith('teste_'):
            try:
                f()
                print('ok      ', n)
            except (Exception, SystemExit) as x:
                falhas += 1
                print('FALHOU  ', n, '|', f'{type(x).__name__}: {x}'[:400])
    r = placar()
    print(*relatorio(r), json.dumps(resumo(r), ensure_ascii=False), sep='\n')
    raise SystemExit(bool(falhas))
