"""Relatório de animação (`./f base relatorio QUEM [clipes]`): uma página HTML que abre sozinha e o mesmo conteúdo em JSON.

QUEM: projeto (`minha_skin`), projeto original (`riot:minha_skin`), campeão ou skin do jogo (`ahri`, `zed/13`) ou um .fantome. Cada clipe é medido pelo MESMO código da extração e posto na faixa da Riot
da categoria (posição entre os campeões, não nota). Estar fora da faixa é um convite a olhar, não um erro.
"""
import collections
import hashlib
import json
import sqlite3
import tempfile
import zipfile
from pathlib import Path
import numpy as np
from .. import catalogo_comparacao, estudo as es, formatos as fm
from ..projeto import SKINS, Projeto
from . import BASE, banco, dicionario, direcao, extrair as ex, medir, trocas

TEMAS = dict(
    Ritmo=dict(s='duração', vel='velocidade média das pontas', vel_p95='velocidade nos momentos rápidos', contraste='contraste rápido × parado', estalo='pico contra a média', gestos_por_s='gestos por segundo', gesto_ms='duração de um gesto', entra_suave='momento do pico no gesto', forma_vel='quão pontudo é o pico', freq_dominante='frequência dominante'),
    Suavidade=dict(tranco_rms='tranco (jerk)', snap_rms='variação do tranco (snap)', liso='lisura geral (LDLJ)', quebra='mudança de direção por quadro', c1_rel='maior degrau de velocidade', emenda_rel='degrau na emenda do ciclo', arco_corda='arco (caminho ÷ distância)', curvatura='curvatura do caminho'),
    Corpo=dict(juntos='pontas se movem juntas', sobreposicao='atraso entre as partes', torce='torção bacia × peito', contra='bacia e peito em sentido oposto', assimetria='assimetria da pose', tronco_varre='quanto o tronco varre', quadril_gira='giro da bacia', peito_gira='giro do peito', abertura='tamanho da silhueta', abertura_varia='mudança da silhueta', cabeca_estavel='cabeça × peito (giro)', joelho_varia='amplitude do joelho', cm_sobe='sobe e desce do centro de massa', cm_fora_apoio='centro de massa fora do apoio'),
    Marcha=dict(cadencia='passos por segundo', passada='comprimento da passada', apoio='tempo de pé no chão', voo='tempo no ar', pe_desliza='pé que escorrega', esteira='velocidade da corrida', pe_altura='altura do pé', quadril_sobe='sobe e desce da bacia'),
    Golpe=dict(antecipa='tamanho da preparação', antecipa_ms='tempo de recuo', golpe_ms='duração do golpe', bate_ms='hora da batida', golpe_vel='velocidade do golpe', passa='quanto passa do ponto', segura_ms='parada antes do golpe', segura_depois_ms='parada depois do golpe', assenta_ms='tempo até assentar'),
    Forma=dict(strain_max='maior esticada', strain_min='maior achatada', strain_tempo='tempo deformado', strain_recupera_ms='tempo de recuperação', tronco_volume='volume do tronco esticado', volume_varia='mudança de escala dos ossos'))
PARTES = dict(cabeca='cabeça', peito='peito', quadril='quadril', mao_r='mão direita', mao_l='mão esquerda', pe_r='pé direito', pe_l='pé esquerdo')
PEDIDOS = ('parado', 'corre', 'ataque', 'magia', 'virada', 'corre_rapido', 'emote', 'recall', 'morte')


class Camadas:
    """Arquivos do projeto por cima dos da Riot; responde pelo hash ou pelo caminho, como um Wad"""

    def __init__(self, wad, pastas=(), dados=None):
        self.riot, self.sobre = fm.Wad(str(es.campeoes()[wad])), dict(dados or {})
        self.lidos = {}                                                           # hash do caminho -> (resumo do conteúdo, veio do jogo instalado?)
        for p in pastas:                                                          # a última pasta manda
            for f in Path(p).rglob('*'):
                if f.is_file():
                    self.sobre[fm.hash_caminho(f.relative_to(p).as_posix().lower())] = f

    def ler(self, k):
        k = k if isinstance(k, int) else fm.hash_caminho(k.lower())
        x = self.sobre.get(k)
        b = self.riot.ler(k) if x is None else x.read_bytes() if isinstance(x, Path) else x
        self.lidos[k] = hashlib.blake2b(b, digest_size=8).hexdigest(), x is None
        return b


def _catalogo_slots():
    """O catálogo inclui formas cujo nome difere do WAD. Não baixe o banco para abrir um pacote."""
    focos = BASE / 'dados/skins_foco.json'
    slots = {(x['ch'], x['ch'], x['skin']) for x in json.loads(focos.read_text())} if focos.exists() else set()
    if banco.BANCO.exists():
        try:
            slots.update((x['wad'], x['ch'], x['skin']) for x in banco.consultar(
                'SELECT wad, ch, skin FROM skins JOIN campeoes USING(ch)'))
        except sqlite3.OperationalError as e:
            if 'no such table' not in str(e):
                raise
    return slots


def _pacote(q, slot=None):
    """Resolve pelo BIN da skin ou do grafo. Uma escolha explícita também aceita pacotes só de textura."""
    catalogo = _catalogo_slots()
    escolha = None
    if slot:
        ch, _, numero = slot.lower().partition('/')
        if not ch or not numero.isdecimal():
            raise SystemExit('use --slot CAMPEAO/ID')
        escolha = ch, int(numero)
        catalogo.add((ch, *escolha))
    with zipfile.ZipFile(q) as z, tempfile.TemporaryDirectory() as pasta:
        wads, candidatos = {}, []
        for i, info in enumerate(z.infolist()):
            if not info.filename.lower().endswith('.wad.client'):
                continue
            wad = Path(info.filename).name.split('.')[0].lower()
            if wad in wads:
                raise SystemExit(f'WAD duplicado no pacote: {wad}')
            tmp = Path(pasta) / str(i)
            tmp.write_bytes(z.read(info))
            wads[wad] = w = fm.Wad(tmp)
            catalogo.add((wad, wad, 0))
            for dono, ch, n in catalogo:
                if dono == wad and any(fm.hash_caminho(f'data/characters/{ch}/{tipo}/skin{n}.bin') in w.blocos
                                       for tipo in ('skins', 'animations')):
                    candidatos.append((wad, ch, n))
        possiveis = candidatos or [x for x in catalogo if x[0] in wads]
        opcoes = [x for x in possiveis if x[1:] == escolha] if escolha else candidatos
        if len(opcoes) != 1:
            nomes = ', '.join(sorted(f'{ch}/{n}' for _, ch, n in candidatos))
            raise SystemExit(f'Slot sem correspondência única ({nomes or "sem BIN reconhecido"}). '
                             'Informe --slot CAMPEAO/ID ou --slot-contra CAMPEAO/ID.')
        wad, ch, n = opcoes[0]
        w = wads[wad]
        return wad, ch, n, {k: w.ler(k) for k in w.blocos}


class Fonte:
    def __init__(self, quem, slot=None, *, catalogo=False):
        riot = quem.startswith('riot:')
        q = quem.removeprefix('riot:')
        self.quem, self.novos = quem, None
        if slot and not q.endswith('.fantome'):
            raise SystemExit('--slot só vale para .fantome')
        if q.endswith('.fantome'):
            wad, ch, skin, dados = _pacote(q, slot)
            self.origem = dict(tipo='pacote', id=f'{ch}/{skin}')
            self._monta(Camadas(wad, dados=dados), ch, skin)
        elif not catalogo and ((Path(q) / 'skin.toml').is_file() or (SKINS / Path(q).name / 'skin.toml').exists()):
            p = Projeto(q, leitura=True)
            m = p.cfg['modelo']['principal']
            ch, skin = p.campeao, int(''.join(c for c in Path(m['bin']).stem if c.isdigit()) or 0)
            if not riot and not p.pacote.is_dir():
                raise SystemExit(f'{p.pacote} não existe: rode ./f construir {p.nome}')
            self.origem = dict(tipo='riot' if riot else 'projeto', projeto=str(p.pasta))
            self._monta(Camadas(p.wad.lower(), (p.original,) if riot else (p.original, p.pacote)), ch, skin)
        else:
            ch, _, s = q.partition('/')
            r = banco.consultar('SELECT wad FROM campeoes WHERE ch=?', ch.lower())
            if not r:
                raise SystemExit(f'{q!r}: não é projeto, .fantome, campeão nem campeão/skin')
            self.origem = dict(tipo='jogo', id=f'{ch.lower()}/{int(s or 0)}')
            self._monta(Camadas(r[0]['wad']), ch.lower(), int(s or 0))

    def _monta(self, w, ch, skin):
        self.w, self.ch, self.skin = w, ch, skin
        e = next(e for e in fm.Bin(w.ler(f'data/characters/{ch}/skins/skin{skin}.bin')).entradas if fm.campo(e, 'skinMeshProperties') is not None)
        m = fm.campo(e, 'skinMeshProperties')
        h = lambda x: f'{x if isinstance(x, int) else fm.hash_caminho(x.lower()):016x}'
        self.rig = h(fm.valor(m, 'skeleton'))
        self.malha = h(fm.valor(m, 'simpleSkin'))
        self.m = ex.abrir_modelo(w, ch, skin, self.rig, self.malha)
        alvo = fm.valor(fm.campo(e, 'SkinAnimationProperties'), 'animationGraphData')
        L = []
        for s in dict.fromkeys((0, skin)):
            for tent in (s,):
                try:
                    L += [(tent, x) for x in fm.Bin(w.ler(f'data/characters/{ch}/animations/skin{tent}.bin')).entradas if fm.valor(x, 'mClipDataMap')]
                except KeyError:
                    pass
        meu = [x for _, x in L if x.hash == alvo]
        if not meu:                                                               # a skin usa o grafo de outra
            r = banco.consultar('SELECT grafo FROM skins WHERE ch=? AND skin=?', ch, skin) if banco.BANCO.exists() else []
            if not r or not r[0]['grafo']:
                raise SystemExit(f'grafo de {ch}/{skin} indisponível no pacote e no catálogo local')
            n = r[0]['grafo'].split('/')
            meu = [x for x in fm.Bin(w.ler(f'data/characters/{n[0]}/animations/skin{n[1]}.bin')).entradas
                   if fm.valor(x, 'mClipDataMap') and (alvo is None or x.hash == alvo)]
            if not meu:
                raise SystemExit(f'grafo de {ch}/{skin} incompatível com o catálogo local')
        self.G = trocas.Graf.do_bin(f'{ch}/{skin}', [x for s, x in L if s == 0 and x.hash != alvo][:1] + meu[:1])
        self._c = {}

    def clipe(self, n, fim=True):
        """nome -> dict(T,R,S,W,fps,soma) do clipe que toca de fato (numa sequência, o último trecho; fim=False: o primeiro)"""
        f = self.G.folha(n, fim) or self.G.folha(self.G.baixo.get(n.lower(), n), fim)
        if f is None:
            raise SystemExit(f'clipe {n!r} não existe em {self.quem}. Alguns: ' + ', '.join(sorted(self.G.C)[:25]))
        if f not in self._c:
            c = self.G.C[f]
            d = self.w.ler(int(c['anm'], 16))
            T, R, S, _, _ = fm.ler_anm(d, self.m['E'].sk)
            W, R2, _, _, _, _, soma = ex.ler(self.w, d, self.m['E'])
            self._c[f] = dict(nome=f, T=T, R=R, S=S, W=W, fps=1 / c['tique'] if c['tique'] else 30., soma=soma, categoria=c['categoria'], tamanho=len(d))
        return self._c[f]

    def escolher(self, pedidos=(), cobertura=None):
        """Com cobertura, registre também os clipes indisponíveis e os descartes da seleção automática."""
        nomes = list(pedidos)
        if not pedidos:
            for cat in PEDIDOS:
                opcoes = self.G.candidatos(cat) if cat in trocas.QUEM else sorted(
                    n for n, c in self.G.C.items() if c['categoria'] == cat and c['anm'])
                nomes.extend(opcoes[:3 if cat == 'magia' else 1])
        if cobertura is not None:
            cobertura['solicitados'].extend(nomes)
        r, vistos = [], set()
        for n in nomes:
            try:
                c = self.clipe(n)
                if not pedidos and (c['nome'] in vistos or len(c['R']) < 6):
                    raise ValueError('duplicado' if c['nome'] in vistos else 'menos de seis quadros')
                vistos.add(c['nome'])
                r.append((n, c))
            except FALHAS as e:
                if cobertura is not None:
                    _ignorar(cobertura, n, e)
                elif pedidos:
                    raise
        return r


FALHAS = (KeyError, ValueError, IndexError, SystemExit, OSError, ZeroDivisionError)


def _ignorar(cobertura, pedido, erro):
    cobertura['ignorados'].append(dict(pedido=pedido, motivo=f'{type(erro).__name__}: {erro}'))


def _posicao(v, p):
    """Cortes repetidos delimitam posições possíveis. Entre cortes distintos use os vizinhos mais próximos."""
    from .estatistica import P
    if v is None or p is None or len(p) != len(P) or not np.isfinite(v) or any(x is None or not np.isfinite(x) for x in p):
        return None
    if v < p[0]:
        posto = 5 / (1 + (p[0] - v) / max(p[3] - p[0], 1e-9) * 4)
    elif v > p[-1]:
        posto = 100 - 5 / (1 + (v - p[-1]) / max(p[-1] - p[3], 1e-9) * 4)
    else:
        iguais = [i for i, x in zip(P, p) if x == v]
        if iguais:
            return dict(centro=(iguais[0] + iguais[-1]) / 2, intervalo=[iguais[0], iguais[-1]], discrimina=bool(p[0] != p[-1]))
        posto = float(np.interp(v, p, P))
    posto = round(posto, 1)
    return dict(centro=posto, intervalo=[posto, posto], discrimina=bool(p[0] != p[-1]))


def _posto(v, p):
    return (_posicao(v, p) or {}).get('centro')


def _regua(v, contra, p, aditivo=False):
    a = _posicao(v, p) if not aditivo else None
    b = _posicao(contra, p) if not aditivo else None
    return dict(riot=p, posto=a and a['centro'], posto_contra=b and b['centro'], posicao=a, posicao_contra=b)


def _curvas(F, c, ossos=None):
    """Séries por quadro: velocidade de cada parte, giro por osso, caminhos, centro de massa. ossos: lista de nomes, para comparar linha a linha"""
    E, C, alt, W = F.m['E'], F.m['C'], F.m['alt'], c['W']
    X = W[..., :3, 3] / alt * 100
    n = len(X)
    ciclo = medir._fecha(X[:, E.infl], es.entre(c['R'][0], c['R'][-1])[E.infl])[0]
    v = np.linalg.norm(medir.derivadas(X, c['fps'], ciclo, 1)[1], axis=-1)
    w = np.degrees(np.linalg.norm(es._giro(c['R']), axis=-1)) * c['fps']
    w = np.r_[w, w[-1:]] if len(w) else np.zeros((n, X.shape[1]))
    partes = {k: C[k] for k in PARTES if k in C}
    for k, (cad, _) in enumerate(F.m['cad'][:4]):
        partes[f'ponta {E.nomes[cad[-1]]}'] = cad[-1]
    ordem = [i for i in _ordem(E) if i in set(E.infl.tolist()) and w[:, i].max() > 5][:90]
    if ossos:
        ordem = [E.nomes.index(n) for n in ossos if n in E.nomes]
    r = dict(ms=[round(1000 * i / c['fps'], 1) for i in range(n)], velocidade={k: np.round(v[:, i], 1).tolist() for k, i in partes.items()}, caminho={k: np.round(X[:, i], 1).tolist() for k, i in partes.items()},
             calor=dict(ossos=[E.nomes[i] for i in ordem], graus_por_s=np.round(w[:, ordem].T).astype(int).tolist()))
    if F.m['massa'] is not None and F.m['massa'].vale.any():
        r['caminho']['centro de massa'] = np.round(F.m['massa'].centro(W) / alt * 100, 1).tolist()
    return r


def dtw(D):
    """Alinhamento no tempo (dynamic time warping) sobre a matriz de distâncias -> (custo médio, caminho [(i, j)]). O passo na diagonal pesa 2 (forma simétrica): com peso 1 ela sai mais barata e o alinhamento nunca a deixa."""
    n, m = D.shape
    A = np.full((n + 1, m + 1), np.inf)
    A[0, 0] = 0
    L, d = A.tolist(), D.tolist()
    for i in range(1, n + 1):
        a, b, c = L[i - 1], L[i], d[i - 1]
        for j in range(1, m + 1):
            b[j] = min(a[j - 1] + 2 * c[j - 1], a[j] + c[j - 1], b[j - 1] + c[j - 1])
    i, j, k = n, m, []
    while i and j:
        k.append((i - 1, j - 1))
        i, j = min(((i - 1, j - 1, 2), (i - 1, j, 1), (i, j - 1, 1)), key=lambda q: L[q[0]][q[1]] + q[2] * d[i - 1][j - 1])[:2]
    k.reverse()
    return L[n][m] / (n + m), k


def alinhar(a, b):
    """Quanto da diferença entre dois clipes é RITMO e quanto é POSE. O caminho no tempo (DTW) é achado com cada parte centrada e na mesma escala, para pose deslocada ou gesto maior não passar por atraso; depois mede-se quanto esse caminho reduz a distância real (% da altura).
    A duração vai à parte: tudo aqui é em fração do clipe. a, b = saída de `_curvas`."""
    partes = [k for k in PARTES if k in a['caminho'] and k in b['caminho']]
    if not partes or min(len(a['ms']), len(b['ms'])) < 6:
        return None
    n = min(120, max(len(a['ms']), len(b['ms'])))
    f = lambda x: np.stack([np.stack([np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(x['ms'])), np.array(x['caminho'][k], float)[:, e]) for e in range(3)], 1) for k in partes], 1)
    A, B = f(a), f(b)
    norma = lambda X: (X - (X.min(0) + X.max(0)) / 2) / np.maximum(np.linalg.norm(np.ptp(X, axis=0), axis=-1) / 2, .5)[None, :, None]      # pelos extremos, que não mudam com o ritmo; parte que mexe menos de 0,5 % da altura não vira ruído gigante
    U, V = norma(A), norma(B)
    _, k = dtw(np.linalg.norm(U[:, None] - V[None], axis=-1).mean(-1) + .02 * np.abs(np.subtract.outer(np.arange(n), np.arange(n))) / n)      # preço pequeno por sair do tempo: empate fica na diagonal
    i, j = np.array(k).T
    direto, alinhado = float(np.linalg.norm(A - B, axis=-1).mean()), float(np.linalg.norm(A[i] - B[j], axis=-1).mean())
    fora = (i - j) / max(n - 1, 1) * 100
    pior = int(np.argmax(np.abs(fora)))
    ta, tb = a['ms'][-1] / max(n - 1, 1), b['ms'][-1] / max(n - 1, 1)
    passo = max(1, len(k) // 24)
    return dict(sem_alinhar=round(direto, 2), alinhado=round(min(alinhado, direto), 2), e_tempo_pct=round(100 * max(0, 1 - alinhado / direto)) if direto > .05 else 0, desvio_medio_pct=round(float(np.abs(fora).mean()), 1), maior_desvio_pct=round(float(fora[pior]), 1),
                onde_ms=[round(float(i[pior] * ta)), round(float(j[pior] * tb))], duracao_ms=[round(a['ms'][-1]), round(b['ms'][-1])], instantes=[[round(float(p * ta)), round(float(q * tb))] for p, q in k[::passo]])


def _ordem(E):
    """ossos em profundidade: o pai antes, cada membro junto"""
    f = collections.defaultdict(list)
    for i, p in enumerate(E.pai):
        f[int(p)].append(i)
    r, pilha = [], list(reversed(f[-1]))
    while pilha:
        i = pilha.pop()
        r.append(i)
        pilha += reversed(f[i])
    return r


def medir_clipe(F, c, unidade=100.):
    m = F.m
    a, cad, ossos, _ = medir.clipe(m['E'], c['W'], c['R'], c['fps'], c['categoria'], m['C'], m['alt'], m['massa'], m['cad'], m['caps'], unidade * m['escala'])
    return a, cad, ossos


def misturas(F, a, b):
    """A troca como o jogo a faz: direta, ou entrando e saindo de um clipe de passagem"""
    p = F.G.tempo(a, b)[2]
    if p and F.G.folha(p):
        return [mistura(F, a, p, f'entra na passagem {p} ({a} → {b})'), mistura(F, p, b, f'sai da passagem {p} ({a} → {b})')]
    return [mistura(F, a, b, 'troca direta')]


def mistura(F, a, b, etapa='', saida=None):
    """Uma mistura: pesos por quadro, diferença e velocidade por parte. -> dict"""
    G, E, C = F.G, F.m['E'], F.m['C']
    A, B = F.clipe(a), F.clipe(b, False)
    ms, origem, passagem = G.tempo(a, b)
    if passagem:
        ms, origem = trocas.PADRAO, 'padrão'
    ca, cb = (x['categoria'] not in trocas.SOLTO for x in (A, B))
    na, nb = len(A['R']), len(B['R'])
    saida = (na - 1) * (.25 if ca else 1.) if saida is None else saida
    fase = G.C[A['nome']]['fase'] and G.C[A['nome']]['fase'] == G.C[B['nome']]['fase']
    entrada = (saida / A['fps'] * B['fps']) % (nb - 1) if fase else 0.
    X, Y = (A['T'], A['R'], A['S']), (B['T'], B['R'], B['S'])
    wj = trocas.pesos(G, E)
    W, t, peso = trocas.simular(F.m, X, Y, A['fps'], B['fps'], ms, saida, entrada, ca, cb, w=wj)
    masc = G.C[B['nome']]['mascara']
    P = W[..., :3, 3] / F.m['alt'] * 100
    v = np.linalg.norm(np.diff(P, axis=0), axis=-1) * 60
    partes = {k: C[k] for k in PARTES if k in C}
    qa, qb = trocas._amostra(X, [saida], ca)[1][0], trocas._amostra(Y, [entrada], cb)[1][0]
    d = es.entre(qa, qb)
    alvo = trocas._amostra(Y, entrada + np.maximum(t, 0) / 1000 * B['fps'], cb)[1]
    R = trocas.misturar(trocas._amostra(X, saida + t / 1000 * A['fps'], ca), trocas._amostra(Y, entrada + np.maximum(t, 0) / 1000 * B['fps'], cb), peso)[1]
    falta = es.entre(R, alvo)
    return dict(de=a, para=b, toca=[A['nome'], B['nome']], etapa=etapa, ms=ms, origem=origem, mesma_fase=bool(fase), saida=round(float(saida), 2), entrada=round(float(entrada), 2), t=np.round(t, 1).tolist(), peso_do_novo=np.round(peso if peso.ndim == 1 else peso[:, E.infl].mean(1), 3).tolist(),
                peso_por_osso=({E.nomes[i]: np.round(peso[:, i], 2).tolist() for i in E.infl} if wj else None), pesos=f'cascata {G.cascata:g}: da raiz para as pontas (forma inferida)' if wj else f'o clipe novo usa a máscara {masc}: só vale se outra trilha estiver tocando junto' if masc else 'iguais para todos os ossos',
                giro_entre_as_poses={E.nomes[i]: round(float(d[i]), 1) for i in np.argsort(-d) if d[i] > 3 and i in set(E.infl.tolist())},
                falta_para_a_pose={k: np.round(falta[:, i], 1).tolist() for k, i in partes.items()}, velocidade={k: np.round(np.r_[v[:1, i], v[:, i]], 1).tolist() for k, i in partes.items()})


def catalogar(F, O=None):
    """O registro de cada lado: do projeto pela pasta, do pacote e do jogo pelo personagem/slot. Sem projeto também vale.
    Toda animação da Riot que este lado já leu (clipe, troca, passagem, virada) tem de ser a que o banco mediu; no original e no jogo, também malha e esqueleto."""
    lados = {}
    for rotulo, X in (('quem', F), ('contra', O)):
        if X is None:
            continue
        x = lados[rotulo] = dict(getattr(X, 'origem', {}))
        if not x:
            continue
        da_riot = x['tipo'] in ('riot', 'jogo')                                   # em projeto e pacote, só o que não foi trocado e veio do jogo
        lidos = {a: X.w.lidos.get(int(a, 16)) for a in {c['anm'] for c in X.G.C.values() if c['anm']}}
        x['arquivos'] = dict(anms={f'{int(a, 16):016x}': y[0] for a, y in lidos.items() if y and (da_riot or y[1])}) | (dict(skn=X.malha, skl=X.rig) if da_riot else {})
    r = catalogo_comparacao.consultar_lados(lados)
    if any(x.get('tipo') == 'pacote' for x in lados.values()):
        r['limites'] = ['.fantome: o registro é o do slot que ele troca; o conteúdo do pacote não vem do catálogo']
    return r


def dados(quem, clipes=(), contra=None, pares=None, *, slot=None, slot_contra=None):
    """Tudo que a página mostra, já calculado. Põe `quem` na faixa da Riot e contra `contra`: sem o registro dos dois lados no catálogo, recusa."""
    from .procedencia import conjuntos
    F = Fonte(quem, slot) if isinstance(quem, str) else quem
    O = Fonte(contra, slot_contra) if isinstance(contra, str) else contra
    quem = quem if isinstance(quem, str) else F.quem
    contra = contra if O is None or isinstance(contra, str) else O.quem
    cobertura = {k: dict(solicitados=[], processados=[], ignorados=[]) for k in ('clipes', 'comparacoes', 'pares')}
    clips, comparacoes, transicoes = cobertura.values()
    escolhidos = F.escolher(clipes, clips)
    for pedido, _ in escolhidos if O is not None else ():
        try:
            O.clipe(pedido)                                                       # lê já, para a prova vir antes da conta
        except FALHAS:                                                            # o motivo vai para `cobertura` logo abaixo
            pass
    lidos = lambda: [len(X.w.lidos) for X in (F, O) if X is not None]
    catalogo = catalogo_comparacao.exigir(catalogar(F, O))
    provados = lidos()
    fontes, avisos = conjuntos()
    est = json.loads((BASE / 'dados/estatistica.json').read_text()) if (BASE / 'dados/estatistica.json').exists() else {}
    fx = est.get('categorias', {})
    L = []
    for pedido, c in escolhidos:
        try:
            a, cad, _ = medir_clipe(F, c)
            meu, o = _curvas(F, c), None
        except FALHAS as e:
            _ignorar(clips, pedido, e)
            continue
        clips['processados'].append(pedido)
        if O is not None:
            comparacoes['solicitados'].append(pedido)
            try:
                x = O.clipe(pedido)
                o = dict(medidas=medir_clipe(O, x)[0], **_curvas(O, x, meu['calor']['ossos']))
                comparacoes['processados'].append(pedido)
            except FALHAS as e:
                _ignorar(comparacoes, pedido, e)
        f = fx.get(c['categoria'], {}).get('medidas', {})
        nat = est.get('natural', {}).get(c['categoria'], {})                       # só quando há grupos de verdade (na corrida: comum, saltadora, deslizante)
        g = next((g for g in nat['grupos'] if F.ch in g['campeoes']), None) if nat.get('existe') else None
        if g and (len(g['campeoes']) < 8 or c['soma']):
            g = None
        L.append(dict(pedido=pedido, clipe=c['nome'], categoria=c['categoria'], aditivo=bool(c['soma']), medidas={k: dict(valor=v, contra=(q := (o or {}).get('medidas', {}).get(k)), **_regua(v, q, f.get(k, {}).get('p'), c['soma'])) for k, v in a.items() if v is not None},
                      tipo=dict(campeao=F.ch, n=len(g['campeoes']), de=len(nat['grupos']), exemplos=[x for x in g['campeoes'] if x != F.ch][:4]) if g else None,
                      cadeias=cad, curvas=meu, contra={k: v for k, v in o.items() if k != 'medidas'} if o else None, alinhamento=alinhar(meu, o) if o and o.get('caminho') else None))
        for k, m in L[-1]['medidas'].items() if g else ():
            if k in g['medidas']:
                q = g['medidas'][k]
                m['tipo'] = _regua(m['valor'], m['contra'], q)
    nomes = {c['categoria']: c['pedido'] for c in reversed(L)}
    if pares is None:
        pares = [(nomes[a], nomes[b]) for a, b in (t.split('>') for t in ('parado>corre', 'corre>parado', 'parado>ataque', 'ataque>corre', 'corre>ataque', 'corre>magia', 'magia>corre')) if a in nomes and b in nomes]
    T = []
    for a, b in pares:
        try:
            transicoes['solicitados'].append([a, b])
            T += misturas(F, a, b)
            transicoes['processados'].append([a, b])
        except FALHAS as e:
            _ignorar(transicoes, [a, b], e)
    V = []
    for n, c in F.G.C.items():
        k = (c['motor'] or '').replace('ParametricUpdater', '')
        if k in direcao.VIRA + direcao.RUMO + direcao.OLHA:
            V += direcao._clipe(F.m, F.w, F.G, n, c, {})
    if lidos() != provados:                                                       # trocas, passagens e viradas abriram outras animações
        catalogo = catalogo_comparacao.exigir(catalogar(F, O))
    U = {k: d for k, d in dicionario.MEDIDAS.items() if any(k in l['medidas'] for l in L)}
    return dict(catalogo=catalogo, cobertura=cobertura, conjuntos=fontes, avisos=avisos, quem=quem, contra=contra, campeao=F.ch, skin=F.skin, altura_m=round(F.m['alt'], 3), ossos=len(F.m['E']), clipes=L, trocas=T, viradas=[dict(v, curva=json.loads(v['curva'])) for v in V if v['mexe']], temas=TEMAS, dicionario=U,
                notas=[catalogo_comparacao.resumo(catalogo), 'Posição aproximada, centro do intervalo em empates. Faixa constante não discrimina. 50 = o campeão do meio da Riot na mesma categoria. Não é nota de qualidade.', 'Origem de cada medida (extraída, calculada, estimada) no dicionário.', 'Mistura simulada: peso linear, giro pelo caminho curto, 0,2 s quando a tabela não diz (comunidade; o jogo não foi instrumentado).', 'Física em tempo real (molas, pano, olhar procedural) não aparece aqui.'])


def quadros(quem, clipe, destino):
    """Por quadro e por osso, sem resumo: posição (% da altura), giro local, escala, velocidade, aceleração, tranco, giro por segundo -> CSV"""
    F = Fonte(quem)
    c = F.clipe(clipe)
    E, X = F.m['E'], c['W'][..., :3, 3] / F.m['alt'] * 100
    ciclo = medir._fecha(X[:, E.infl], es.entre(c['R'][0], c['R'][-1])[E.infl])[0]
    _, v, a, j, s = (list(medir.derivadas(X, c['fps'], ciclo)) + [None] * 5)[:5]
    w = np.r_[es._giro(c['R']), np.zeros((1, len(E), 3))] * c['fps']
    m = lambda y: np.linalg.norm(y, axis=-1)
    with open(destino, 'w') as f:
        f.write('quadro,ms,osso,pai,x,y,z,qx,qy,qz,qw,escala_x,escala_y,escala_z,vel,acel,tranco,estalido,giro_graus_s\n')
        for i in range(len(X)):
            for k in range(len(E)):
                f.write(f"{i},{1000 * i / c['fps']:.1f},{E.nomes[k]},{E.nomes[E.pai[k]] if E.pai[k] >= 0 else ''}," + ','.join(f'{y:.4g}' for y in (*X[i, k], *c['R'][i, k], *c['S'][i, k], m(v[i, k]), m(a[i, k]), m(j[i, k]), m(s[i, k]), np.degrees(m(w[i, k])))) + '\n')
    return len(X) * len(E)


def gravar(quem, clipes=(), contra=None, saida=None, pares=None, *, slot=None, slot_contra=None):
    d = dados(quem, clipes, contra, pares, slot=slot, slot_contra=slot_contra)
    p = Path(saida) if saida else BASE / 'exemplos' / (quem.replace(':', '_').replace('/', '_').removesuffix('.fantome').split('/')[-1] + '.html')
    p.parent.mkdir(parents=True, exist_ok=True)
    t = json.dumps(d, ensure_ascii=False, separators=(',', ':'), default=float)
    p.with_suffix('.json').write_text(t)
    p.write_text((Path(__file__).parent / 'relatorio.html').read_text().replace('/*DADOS*/null', t.replace('</', '<\\/')))
    return p, d
