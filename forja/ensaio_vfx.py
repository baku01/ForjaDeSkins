"""Ensaio isolado de um efeito: um clipe, um ou dois lados, as mesmas condições. Desenha pela captura de `cena_validacao` e mede com `medidas_vfx`.

  r = ensaiar(dict(projeto='skins/x', clipe='spell3'))                                               mede um lado
  r = ensaiar(dict(projeto='skins/x', clipe='spell3', original=True), dict(projeto='skins/x', clipe='spell3'))      original contra a skin
  r = ensaiar(lado, lado | dict(desligadas=['Sistema/Brilho']))                                      a mesma versão com uma camada desligada

Lado: projeto, clipe, modelo, original, mais (disparos, como em `./f cena`), desligadas (camadas, ver `cena_validacao.camadas`).
Os dois lados usam câmera, tamanho, quadros, fundos, exposição e sorteio do primeiro. O fundo concorrente também sai do efeito do primeiro.
O projeto é aberto só para leitura, com a pasta de trabalho num temporário, e a pasta dele é conferida antes e depois. Nada é gravado sem `saida`, que não pode cair onde o Git guarda.
`tela` guarda, sorteio por sorteio, ONDE na imagem estão as divergências que `medidas_vfx` localizou: caixas, centros e áreas, nunca os pixels. Não entra na dispersão, porque lugar de um sorteio não se junta com o de outro.
Não aprova nem reprova: devolve medidas, dispersão entre sorteios, limites e o que faltou. `mudou` só vale com o registro do catálogo e um fator só.
"""
import contextlib
import copy
import json
import tempfile
from functools import cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from . import cena_validacao as cv, folhas, medidas_vfx as mv
from .base import RAIZ
from .catalogo_comparacao import consultar_lados
from .projeto import ProjetoExportado

QUADROS = 60                                                            # mais que isto numa sequência: anda em passos maiores, e o resultado diz
SEMENTES = 0, 1, 2
PARTES = 'corpo', 'rosto', 'cabeca', 'tronco', 'mao_esquerdo', 'mao_direito'
PAPEIS = 'foco', 'secundario', 'rastro', 'decoracao'                   # o que `medidas_vfx` sabe separar dentro do efeito
LADO = dict(projeto=None, clipe=None, modelo='principal', original=False, mais=(), desligadas=())


def _marca(pasta):
    """Tamanho e hora de cada arquivo: basta para saber se alguém gravou ali."""
    return {str(p.relative_to(pasta)): ((s := p.stat()).st_size, s.st_mtime_ns) for p in sorted(Path(pasta).rglob('*')) if p.is_file()}


@contextlib.contextmanager
def abrir(lado):
    """-> P, v, toca, fora, proj de um lado, sem gravar nada na pasta do projeto."""
    x = LADO | lado
    if sobra := set(lado) - set(LADO):
        raise ValueError(f'lado: não conheço {", ".join(sorted(sobra))}. Há: {", ".join(LADO)}')
    if not x['projeto'] or not x['clipe']:
        raise ValueError('lado: informe projeto e clipe')
    dono = ProjetoExportado(x['projeto'], leitura=True)
    with tempfile.TemporaryDirectory(prefix='forja_ensaio_') as t:
        p = copy.copy(dono)
        p.trabalho, p.anims = Path(t), cache(dono.anims)               # `pacote` continua sendo o exportado; o que o desenho converte vai para o temporário
        P, v = cv.Palco(p, x['clipe'], x['original'], x['modelo']), cv.Previa(p, x['original'], x['modelo'])
        toca, fora = cv.disparos(p, P, v, x['mais'], x['modelo'], x['original'])
        yield SimpleNamespace(P=P, v=v, toca=toca, fora=fora, proj=p, lado=x, camadas=cv.camadas(v, toca))


def janela(a, passo=1.):
    """Do quadro antes do primeiro disparo ao fim do último efeito. -> (quadros, passo usado)"""
    n, L = len(a.P.W), [cv._vida(a.v, x, len(a.P.W), a.P.fps) for x in a.toca]
    de, ate = max(0, min(q for _, q, _ in L) - 1), max(q for _, _, q in L)
    if all(laco for laco, _, _ in L):
        ate = n - 1
    passo = max(passo, float(np.ceil((ate - de + 1) / QUADROS)))
    return [float(q) for q in np.arange(de, ate + 1e-9, passo)], passo


def ancora(a, x, quadros, larg, centro, px):
    """De onde o disparo `x` sai, em pixels, pelo osso e pelo relógio do clipe: nunca pelo próprio desenho. Projétil segue a reta que a prévia usa."""
    from .deformacoes.superficie import _regioes as regioes_do_corpo
    P, E = a.P, a.P.m.E
    na_tela = lambda p: (np.array([1, -1.]) * ((np.asarray(p, float) - centro) @ cv.OLHO.T)[..., :2] / larg + .5) * px
    osso = lambda q: P.osso(x['osso'], q)[1]
    if x['voo']:
        rapidez, alto, frente = [*x['voo'], 0., 0.][:3]
        sai = osso(x['quadro']) * [1, 0, 1] + [0, alto, frente]
        caminho = [sai + np.array([0, 0, 1.]) * rapidez * max((q - x['quadro']) / P.fps, 0) for q in quadros]
    else:
        caminho = [osso(q) for q in quadros]
    i = next(i for i, n in enumerate(E.nomes) if n.lower() == x['osso'].lower())
    cabeca = cv.anatomia.partes_com_reserva(E).get('cabeca')
    r = dict(origem=f"osso {x['osso']} e quadro {x['quadro']:g} " + ('do grafo' if x['fonte'] == 'grafo' else 'informados à mão'), evento_ms=x['quadro'] * 1000 / P.fps, centro_px=na_tela(caminho), trajetoria_px=na_tela(caminho))
    if regioes_do_corpo(E)[0][i][0] == 'mao':
        r['mao_px'] = na_tela([osso(q) for q in quadros])
    if cabeca is not None and E.bind[cabeca, 2, 3] > 0:
        r['escala_px'] = float(E.bind[cabeca, 2, 3]) * P.k / larg * px  # altura da cabeça no repouso
    return r


def _sequencia(a, quadros, camera, px, fundos, semente, ev, desligadas):
    """Um sorteio do clipe inteiro -> {fundo: (composição, corpo)}, máscaras do corpo e tempo em ms."""
    I, S, M, t, falha = {f: [] for f in fundos}, {f: [] for f in fundos}, [], [], 0
    for c in cv.capturar(a.P, a.v, a.toca, quadros, [camera], fundos, px=(px,), sementes=(semente,), evs=(ev,), desligadas=desligadas, contas=False):
        f = c['condicao']['fundo']
        I[f].append(c['passes']['composicao'].astype('f4'))
        S[f].append(c['passes']['corpo'].astype('f4'))
        if f == next(iter(fundos)):
            M.append(c['mascaras'])
            t.append(c['relogio']['ms'])
            falha += c['confere']['mascara_refaz_o_corpo'] is False or not c['confere']['profundidade_igual_nos_fundos']
    return {f: (np.stack(I[f]), np.stack(S[f])) for f in fundos}, M, t, falha


def _registro(lados):
    """A consulta ao catálogo no formato que `medidas_vfx.comparar` pede. Sem prova dos dois lados ela diz por quê, e a comparação sai inconclusiva."""
    r = consultar_lados({k: dict(projeto=str(ProjetoExportado(x['projeto'], leitura=True).pasta)) for k, x in lados.items()})
    ids = list(r['lados'].values())
    serve = 'compativel' if r['estado'] == 'ok' and all(i == ids[0] for i in ids) else r['motivo'] or f'partidas diferentes: {ids}'
    return dict(fonte='base/dados/lol.sqlite', registro=', '.join(dict.fromkeys(i for L in ids for i in L)), versao=r['patch'], hash=r['assinatura'], compatibilidade=serve,
                limites=list(dict.fromkeys(z for y in r['registros'] for z in (*y.get('limites', []), *y.get('lacunas', [])))))


def _destino(saida):
    p = Path(saida).resolve()
    if p.is_relative_to(RAIZ) and not p.is_relative_to(RAIZ / '.cache'):
        raise ValueError(f'saida: dentro do repositório, só em .cache. Veio {p}')
    return p


def _resumo(L):
    """[{nome: item}] de cada semente -> {nome: dispersão, estados e motivos}. Medida ausente numa semente não vira zero."""
    D = cv.dispersao([{n: x['valor'] for n, x in y.items() if x['estado'] == 'medido'} for y in L])
    r = {}
    for n in dict.fromkeys(n for y in L for n in y):
        X = [y[n] for y in L if n in y]
        inc = [x['incerteza'] for x in X if x['incerteza'] is not None]
        r[n] = dict(unidade=X[0]['unidade'], estados=sorted({x['estado'] for x in X}), **({'sementes': D[n], 'incerteza': max(inc) if inc else None} if n in D else {'motivo': next((x['motivo'] for x in X if x['motivo']), None)}))
    return r


def _onde(tela, quadros, **de):
    """A `tela` de uma medição com o sorteio, o fundo e o lado de onde veio. `quadro` nela é a posição na sequência medida: aqui vai também o quadro do clipe."""
    q = tela.get('quadro')
    return de | dict(quadro_do_clipe=None if q is None else {k: float(quadros[i]) for k, i in q.items()} if isinstance(q, dict) else float(quadros[q])) | tela


def _pares(L):
    """[comparar de cada semente] -> estado, motivos e, por medida, a diferença pareada. `mudou` em todas as sementes e no mesmo sentido, ou não mudou."""
    estados = {x['estado'] for x in L}
    r = dict(estado=next(e for e in ('invalido', 'inconclusivo', 'comparavel') if e in estados), motivos=list(dict.fromkeys(m for x in L for m in x['motivos'])), mudou_fora=sorted({f for x in L for f in x['mudou_fora']}), medidas={})
    for n in dict.fromkeys(n for x in L for n in x['medidas']):
        X = [x['medidas'].get(n) for x in L]
        d = [x['diferenca'] for x in X if x and x['diferenca'] is not None]
        if len(d) < len(L):
            r['medidas'][n] = dict(mudou=None, motivo='só um dos lados tem a medida em alguma semente', a=[x and x['a'] for x in X], b=[x and x['b'] for x in X])
            continue
        r['medidas'][n] = dict(unidade=X[0]['unidade'], a=[x['a'] for x in X], b=[x['b'] for x in X], diferenca=cv.dispersao([dict(d=z) for z in d])['d'], incerteza=max((x['incerteza'] or 0) for x in X),
                               mudou=None if r['estado'] != 'comparavel' else all(x['mudou'] for x in X) and (min(d) > 0 or max(d) < 0))
    return r


def ensaiar(a, b=None, *, fator=None, fundos=None, sementes=SEMENTES, px=160, ev=0., rumo=0., quadros=None, passo=1., larg=None, centro=None, partes=PARTES, papeis=None, disparo=0, esperado=None, janela_ms=None, medidor=None, saida=None):
    """Ver o começo do módulo. -> dict pronto para JSON.

    fator: nome do que muda de `a` para `b` ('cor', 'brilho', 'tempo', 'forma', 'posicao' ou outro). Sem ele, é o campo do lado que difere. O mesmo nome diz a `medidas_vfx` o que não devia ter mudado junto.
    fundos: {nome: cor sRGB ou par}; sem ele, escuro, claro e concorrente. sementes: a 0 é a da prévia. ev: exposição simulada, em pontos. rumo: graus da câmera em volta do personagem.
    papeis: {'foco' | 'secundario' | 'rastro' | 'decoracao': [camadas]}; a máscara de cada um é onde a tela muda ao desligá-las. esperado: área do golpe, já na imagem (h, w).
    medidor: função que recebe cada captura do quadro de pico, com os quatro passes, máscaras e mistura, e devolve dict de números. Soma-se às medidas de `cena_validacao.medir_passes`.
    saida: PNG com os passes no pico; o JSON sai ao lado."""
    lados = {'a': LADO | a} | ({'b': LADO | b} if b is not None else {})
    destino = _destino(saida) if saida else None
    if estranhos := set(papeis or {}) - set(PAPEIS):
        raise ValueError(f'papeis: não conheço {", ".join(sorted(estranhos))}. Há: {", ".join(PAPEIS)}')
    if len(set(sementes)) != len(sementes) or not sementes:
        raise ValueError('sementes: uma ou mais, sem repetir')
    difere = [k for k in LADO if b is not None and lados['a'][k] != lados['b'][k]]
    if b is not None and not difere:
        raise ValueError('os dois lados são iguais: não há o que comparar')
    pastas = {ProjetoExportado(x['projeto'], leitura=True).pasta for x in lados.values()}
    antes = {p: _marca(p) for p in pastas}
    registro = _registro(lados) if b is not None else None             # antes de abrir qualquer versão para comparar
    r = dict(versao=1, lados={}, limites=cv.LIMITES_DA_CAPTURA, avisos=[], registro=registro, simulado='prévia da Forja, não é o jogo')

    with contextlib.ExitStack() as pilha, cv.girar(rumo):
        abertos = {k: pilha.enter_context(abrir(x)) for k, x in lados.items()}
        for k, x in abertos.items():
            r['lados'][k] = {n: list(z) if isinstance(z, tuple) else str(z) if isinstance(z, Path) else z for n, z in x.lado.items()} | dict(disparos=[{n: z for n, z in y.items() if n in ('efeito', 'osso', 'quadro', 'voo', 'fonte')} for y in x.toca], nao_desenhado=x.fora, camadas=x.camadas)
            if not x.toca:
                raise ValueError(f'lado {k}: nenhum efeito neste clipe. Se quem solta é o código do jogo, informe em `mais`. {"; ".join(x.fora)}')
        A = abertos['a']
        usado = passo
        if quadros is None:
            quadros, usado = janela(A, passo)
        if usado > 1:
            r['avisos'].append(f'a sequência anda de {usado:g} em {usado:g} quadros: marcos de tempo e estouros curtos ficam mais grossos')
        larg0, centro0 = cv._camera(A.P, A.toca, A.v, max(quadros))
        # `girar` já está valendo para o ensaio inteiro: aqui o rumo da câmera é zero
        camera = dict(nome=f'jogo, 56 graus, rumo {rumo:g}', larg=float(larg or larg0), centro=centro0 if centro is None else tuple(centro), rumo=0)
        # o pico e a cor do concorrente saem de uma passada pequena, no chão do Rift e com a primeira semente
        sonda = [(q, c['passes']) for q in quadros for c in cv.capturar(A.P, A.v, A.toca, [q], [camera], dict(rift=tuple(cv._tom(cv.FUNDOS['rift']))), px=(96,), sementes=sementes[:1], desligadas=A.lado['desligadas'], contas=False)]
        leitura = [np.where((d := np.abs(c['composicao'] - c['corpo']).max(-1)) > cv.VISTO, d, 0).mean() for _, c in sonda]
        pico, melhor = sonda[int(np.argmax(leitura))]
        if not max(leitura):
            r['avisos'].append('nada aparece no chão do Rift: o efeito não chega ao corte de leitura em nenhum quadro')
        fundos = fundos or cv.fundos_de_prova(melhor['corpo'], melhor['composicao'])
        r['condicoes'] = dict(camera=dict(nome=camera['nome'], largura=round(camera['larg'], 1), centro=[round(float(z), 1) for z in camera['centro']], fixa=True), px=px, px_por_unidade=round(px / camera['larg'], 3), tela_do_jogo_px_por_unidade=round(cv.TELA, 3), ev=ev,
                              fundos={k: np.round(np.asarray(z, float), 4).tolist() for k, z in fundos.items()}, sementes=list(sementes), quadros=[float(q) for q in quadros], fps={k: x.P.fps for k, x in abertos.items()}, pico=pico, visto=cv.VISTO)
        if len({x.P.fps for x in abertos.values()}) > 1:
            r['avisos'].append('os lados tocam em ritmos diferentes: o par é por quadro do clipe, e os ms não coincidem')

        Z = {f: {k: [] for k in abertos} for f in fundos}
        pares = {f: [] for f in fundos}
        r['tela'] = dict(procedencia=dict(fonte='medidas_vfx sobre os passes deste ensaio', simulado=r['simulado'], camera=camera['nome'], px=px, quadro='posição em condicoes.quadros', registro=registro), lados={f: {k: [] for k in abertos} for f in fundos}, pares={f: [] for f in fundos})

        def mede(k, f, s):
            x = mv.medir(cenas[k, f], janela_ms=janela_ms, esperado=esperado)
            Z[f][k].append(x['medidas'])
            r['tela']['lados'][f][k].append(_onde(x['tela'], quadros, semente=s, fundo=f, lado=k))
        for s in sementes:
            cenas = {}
            for k, x in abertos.items():
                fora = tuple(x.lado['desligadas'])
                imagens, M, t, falha = _sequencia(x, quadros, camera, px, fundos, s, ev, fora)
                if falha:
                    r['avisos'].append(f'lado {k}, semente {s}: em {falha} quadros a máscara refeita não coincide com o corpo desenhado')
                mascaras = {f'corpo:{n}': np.stack([m.get(n, np.zeros((px, px), bool)) for m in M]) for n in partes if any(n in m for m in M)}
                sem = {n: _sequencia(x, quadros, camera, px, fundos, s, ev, fora + tuple(L))[0] for n, L in (papeis or {}).items()}
                onde = ancora(x, x.toca[disparo], quadros, camera['larg'], np.array(camera['centro'], float), px)
                for f, (I, S) in imagens.items():
                    papel = {n: np.abs(I - y[f][0]).max(-1) > cv.VISTO for n, y in sem.items()}
                    contexto = dict(camera=camera['nome'], largura=camera['larg'], px=px, ev=ev, semente=s, fundo=f) | {n: x.lado[n] for n in LADO}
                    if fator:
                        contexto = {n: z for n, z in contexto.items() if n not in difere} | {fator: k}
                    cenas[k, f] = mv.Cena(t, np.clip(I, 0, 1), np.clip(S, 0, 1), mascaras | papel, onde, contexto)
            for f in fundos:
                for k in abertos:
                    mede(k, f, s)
                if b is None:
                    continue
                todo = janela_ms or (max(cenas[k, f].t[0] for k in abertos), min(cenas[k, f].t[-1] for k in abertos))
                pares[f].append(mv.comparar(cenas['a', f], cenas['b', f], variavel=fator or difere[0], janela_ms=todo, registro=registro, esperado=esperado))
                r['tela']['pares'][f].append(_onde(pares[f][-1]['tela'], quadros, semente=s, fundo=f, variavel=fator or difere[0]))
        r['sequencia'] = {f: {k: _resumo(L) for k, L in y.items()} for f, y in Z.items()}
        if b is not None:
            r['comparacao'] = {f: _pares(L) for f, L in pares.items()}

        # o pico, com as contas de mistura e oclusão, que são caras demais para o clipe inteiro
        no_pico, celulas = {k: {f: [] for f in fundos} for k in abertos}, []
        for k, x in abertos.items():
            for c in cv.capturar(x.P, x.v, x.toca, [pico], [camera], fundos, px=(px,), sementes=sementes, evs=(ev,), desligadas=x.lado['desligadas']):
                z = c['condicao']
                no_pico[k][z['fundo']].append(cv.medir_passes(c) | (dict(externo=medidor(c)) if medidor else {}))
                if destino and z['semente'] == sementes[0]:
                    celulas.append(_linha(c, f'{k} {z["fundo"]} q{pico:g} s{z["semente"]}'))
        r['pico'] = {k: {f: cv.dispersao(L) for f, L in y.items()} for k, y in no_pico.items()}
        if b is not None:
            r['pico']['b_menos_a'] = {f: cv.parear(no_pico['a'][f], no_pico['b'][f]) for f in fundos}
    r['projeto_intacto'] = all(_marca(p) == antes[p] for p in pastas)
    if not r['projeto_intacto']:
        r['avisos'].append('a pasta do projeto mudou durante o ensaio. O ensaio não grava nela: outra sessão pode ter gravado, então repita')
    if len(sementes) < 3:
        r['avisos'].append('menos de três sementes: a dispersão quase não informa')
    if destino:
        r['imagens'] = [str(p) for p in folhas.gravar(destino, celulas)]
        destino.with_suffix('.json').write_text(json.dumps(r, ensure_ascii=False, indent=1, default=_cru), encoding='utf8')
    return r


def _cru(x):
    return x.tolist() if hasattr(x, 'tolist') else str(x)


def _linha(c, nome):
    """Os quatro passes lado a lado e, por último, onde o efeito aparece (verde) e onde o corpo o tapa (vermelho)."""
    I, v = c['passes'], c['visto']
    onde = I['corpo'] * .45
    onde[v['com_corpo']] = [.25, .8, .35]
    onde[v['sem_corpo'] & ~v['com_corpo']] = [.85, .25, .2]
    return folhas.tira([cv._bloco(I[k], (nome, k)) for k in cv.PASSES] + [cv._bloco(onde, (nome, 'verde aparece, vermelho tapado'))])
