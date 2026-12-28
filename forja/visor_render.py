"""Imagens da animação real para o visor: malha, texturas e FK da Forja, com o eixo do dorso projetado na mesma câmera.

  cena('zed/0', 'Run', 'lateral')   quadros em WebP transparente, eixos, métricas e eventos
  previa('zed/0', 'Run', 'lateral') a mesma cena sem as imagens, para o navegador desenhar com `visor_modelo`
  detalhe('zed/0', 'Run')           só métricas e eventos extras, sem desenhar

A câmera é uma só na cena inteira: mesma escala e mesmo enquadramento em todos os quadros, então o que se move na imagem se moveu no clipe.
`projecao['matriz']` (2x4) leva um ponto interno (metros, Z para cima, frente em -Y) a x, y da imagem, de 0 a 1 a partir do canto de cima à esquerda. Em clipe que viaja, some `projecao['desloca'][i]`.
Também vale a skin de um .fantome aberto por `visor_pacote` (id `mod-<hash>-zed/0`): tudo sai do pacote por cima do jogo instalado, e o slot oficial dela só dá nome e referência. Nada é gravado.
As métricas são de `visor_metricas`; aqui nada é medido. Sem luz, partículas nem shader do jogo.
"""
import base64
import copy
import io
import re
import threading
import weakref
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from types import SimpleNamespace

import numpy as np
from PIL import Image

from . import formatos as fm, visao, visor_projecao as _projecao
from .base import banco, cor, ver
from .base.catalogo import categoria                # a mesma que `visor_metricas` usa para saber a ação
from .esqueleto import deformar
from .estudo import arquivo_do, campeoes, folhas, nome
from .projeto import curto
from .referencias.animacoes import preferida
from .referencias.busca import resolver
from .visor_projecao import FOLGA, MARGEM, VIAJA, VISTAS, _coluna, _da_foto, _na_tela, _nucleo, dorso, imagens, qualidade

PX, MAX_QUADROS, FINO = 440, 60, 2                  # lado da imagem, imagens por cena e desenho maior antes de reduzir
LONGE = 10.                                         # alturas da malha em repouso: mais longe da bacia que isto, a peça foi tirada de cena (a Riot manda o osso a quilômetros) e não entra na câmera
SUMIU = .02                                         # do tamanho em repouso: a face que encolhe até isto não se vê. A Riot recolhe assim a arma já lançada e a deixa debaixo do chão, e ali ela só afastaria a câmera
MAX_JUNTAS = 400                                    # ossos projetados por cena; o maior esqueleto da Riot tem 337
_ABRE, _DESENHA, _LISTA = threading.RLock(), threading.RLock(), threading.Lock()
_CENAS, GUARDA = OrderedDict(), 6
TODOS = 600                                         # quadros da prévia e da malha: o clipe inteiro, porque o defeito de um quadro só some na amostra. É o teto de modelo.js
GUARDA_POSE = 16_000_000                            # bytes dos vértices posados que ficam com cada clipe aberto
HASH = re.compile('[0-9a-f]{8}')                    # clipe cujo nome ninguém conhece
# categoria -> como se lê, na ordem da lista. A mesma de `visor.ACOES`, que é camada de cima; o teste compara as duas
ACOES = dict(corre='corrida', corre_rapido='corrida rápida', anda='andar', ataque='ataque', critico='crítico', magia='habilidade', parado='parado', parado_variante='parado, variação', virada='virada',
             entra_na_corrida='entra na corrida', sai_da_corrida='sai da corrida', sai_do_ataque='sai do ataque', sai_da_magia='sai da habilidade', entra_no_passo='entra no passo', sai_do_passo='sai do passo',
             controle='controle de grupo', morte='morte', renasce='renascimento', aparicao='aparição', recall='recall', emote='emote', outro='outro')


def _maior_aresta(V, F):
    P = V[F]
    return np.sqrt(((P - P[:, [1, 2, 0]]) ** 2).sum(2).max(1))


class _Corpo(cor.Corpo):
    """`Corpo` que troca de pose sem reler a malha e sem a conta de exposição, que o desenho não usa."""

    def _pose(self, pose, pos, n, ossos, w):
        self.pele = pos, ossos, w
        return pos, n, 'repouso'

    def _espalha(self, n):
        a, b, c = (self.V[self.F[:, i]] for i in range(3))
        self.area = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2

    fica = None                                                         # as faces que `perto` deixou, na ordem do corpo inteiro; None: todas

    def _fragmentos(self, resolucao=None):
        if resolucao:                                                   # na abertura ainda não há câmera
            super()._fragmentos(resolucao)

    _us = None, None

    def usados(self):
        """Os vértices que as faces usam. A conta fica guardada: um corpo serve a muitos quadros e vistas."""
        if self._us[0] is not self.F:
            usa = np.zeros(len(self.bind), bool)                        # o mesmo que np.unique, sem ordenar dezenas de milhares de índices por quadro
            usa[self.F] = True
            self._us = self.F, np.flatnonzero(usa)
        return self._us[1]

    _lados = None, None

    def arestas(self):
        """A maior aresta de cada face em repouso, também guardada."""
        if self._lados[0] is not self.F:
            self._lados = self.F, _maior_aresta(self.bind, self.F)
        return self._lados[1]

    def perto(self, V, centro, iguais=None):
        """Este corpo sem as faces que têm vértice fora de cena nesta pose, nem as encolhidas a nada. None se não sobra nenhuma. `iguais`: {} do clipe, para os quadros com as mesmas faces dividirem um corpo só."""
        us = self.usados()
        fora = ~(np.linalg.norm(V - centro, axis=1) <= LONGE * np.ptp(self.bind[us, 2]))      # NaN também sai
        fica = ~fora[self.F].any(1)
        antes, a = self.arestas(), V[self.F[:, 0]] - V[self.F[:, 1]]
        sumiu = np.flatnonzero(np.einsum('ij,ij->i', a, a) <= (SUMIU * antes) ** 2)      # uma aresta já descarta quase todas
        sumiu = sumiu[_maior_aresta(V, self.F[sumiu]) <= SUMIU * antes[sumiu]]
        if (antes[sumiu] > 0).any():                                    # a face que já é um ponto em repouso só sai junto
            fica[sumiu] = False
        if fica.all():
            return self
        if iguais is not None and (ja := iguais.get(chave := (id(self), fica.tobytes()))):
            return ja
        K = copy.copy(self)
        K.F, K.M, K.reg, K.fica = self.F[fica], self.M[fica], self.reg[fica], fica
        if iguais is not None and fica.any():
            iguais[chave] = K
        return K if fica.any() else None

    def desenhado(self, V, escala, inclina):
        """Cópia nesta pose, com exatamente `escala` px por metro."""
        K = copy.copy(self)
        K.V, K.inclina = V, inclina
        K._espalha(0)
        u = V[np.unique(K.F)]
        x, y = np.ptp(u[:, 0]), np.ptp(u[:, 2] * np.cos(inclina) + u[:, 1] * np.sin(inclina))
        K._fragmentos(escala * max(y, x / 4, 1e-6))                     # `Corpo` escolhe a escala pela altura ou por um quarto da largura
        return K


# ------------------------------------------------------------------ o clipe aberto
def _clipe(C, n):
    try:
        c = ver._clipe(C, n)
    except SystemExit as e:
        raise ValueError(str(e)) from None
    nomes = {id(x): nome(h) for h, x in C.items()}
    por = {nomes[id(x)]: x for x in folhas(C, cor.H(n)) or [c] if id(x) in nomes}
    cru = next((k for k in por if k.lower() == 'raw_' + n.lower()), None)      # rig antigo guarda em RAW_Run a corrida comum; a primeira variante seria a acelerada
    escolha = preferida(n, list(por)) if por else None
    if cru and not escolha.lower().endswith(('_base', '_0')):
        escolha = cru
    return por[escolha] if por else c, nomes, list(por)


def _visivel(F, C, clipe, c, q, some, mostra):
    """`ver._vis` da folha, mais o que o clipe pedido, pai dela, mostra ou esconde."""
    folha, pai = ver._vis(F, c, q, some, mostra), C.get(cor.H(clipe))
    if pai is None or pai is c:
        return folha
    sem, dele = ver._vis(F, fm.Entrada(0, 0, []), q, some, mostra), ver._vis(F, pai, q, some, mostra)
    return lambda h: dele(h) if dele(h) != sem(h) else folha(h)


class _Texturas:
    """A fonte vista por `cor.desenhar`, uma leitura por vez: ela guarda só as últimas texturas, e dois fios que descartam juntos perdem uma peça do desenho."""

    def __init__(self, f):
        self.f, self.tranca = f, threading.Lock()

    def tex(self, x, lado=None):
        with self.tranca:
            return self.f.tex(x, lado)


class _Aberto(SimpleNamespace):
    """O clipe aberto. A fonte `f` segue utilizável enquanto alguém o tiver, e fecha sozinha depois."""


def _pacote(ident):
    """O pacote aberto deste id, ou None se o id é de skin oficial."""
    if not str(ident).startswith('mod-'):
        return None
    from . import visor_pacote
    P = visor_pacote.obter(ident)
    if P is None:
        raise ValueError(f'o pacote {ident} não está aberto. Importe o .fantome de novo')
    return P


def _oficial(ident):
    ref = resolver(ident)
    wad = campeoes().get(ref['wad'])
    if wad is None:
        raise ValueError(f'WAD de {ident} não está nesta instalação')
    return ref, wad


@lru_cache(2)
def _aberto(ident, clipe, _hora):
    ref, wad = _oficial(ident)
    return _ler(ref, cor.DoJogo(wad), clipe)


@lru_cache(2)
def _aberto_do_pacote(ident, clipe, _marca):
    """À parte da oficial: abrir as duas para comparar não expulsa nenhuma."""
    P = _pacote(ident)
    ref, wad = _oficial(P.base)
    z = _ler(ref | dict(id=ident, nome=P.ficha['nome'], base=P.base, pacote=P.hash), P.fonte(), clipe)
    jogo = cor.DoJogo(wad)
    try:
        z.origem = _origem(z, jogo)
    finally:
        jogo.fecha()
    if set(z.origem.values()) == {'jogo'}:
        z.avisos.append('nada do que este clipe usa vem do pacote: malha, esqueleto, animação e texturas são iguais às do jogo')
    return z


def _origem(z, jogo):
    """{parte: 'pacote' ou 'jogo'} pelo conteúdo do que foi aberto: igual, byte a byte, ao da instalação é do jogo."""
    def de(L):
        for x in L:
            try:
                meu = z.f.bytes(x)
            except KeyError:
                continue
            try:
                if jogo.bytes(x) != meu:
                    return 'pacote'
            except KeyError:
                return 'pacote'
        return 'jogo'
    subs = {s for k in z.corpos for s in k}
    return dict(malha=de([z.a['skn']]), esqueleto=de([z.a['skl']]), animacao=de([arquivo_do(z.campo)]), texturas=de(dict.fromkeys(t for s in sorted(subs) for t in z.F.cor_de(z.a, s)[0])))


def _ler(ref, f, clipe):
    try:
        F = cor.Ficha(f, ref['ch'], int(ref['skin']))
        C = F.grafo()
        grafo = F.acha(fm.valor(fm.campo(F.e, 'SkinAnimationProperties'), 'AnimationGraphData'))
        c, nomes, variantes = _clipe(C, clipe)
        a = F.aspecto()
        E = cor.Esqueleto(f.arq(a['skl']))
        T, R, S, fps, tem = fm.ler_anm(f.bytes(arquivo_do(c)), E.sk)
        if tique := fm.valor(c, 'mTickDuration'):
            fps = 1 / tique                                             # o relógio do jogo é o do grafo
        mostra, some = F.comeco(F.formas(C))
        subs = [s[0] for s in cor.ler_malha(f.arq(a['skn']))['subs']]
        corpos, vistas = {}, []
        for q in range(len(T)):
            vis = _visivel(F, C, clipe, c, q, some, mostra)
            k = frozenset(s for s in subs if vis(cor.H(s)))
            vistas.append(k)
            if k not in corpos:
                try:
                    corpos[k] = _Corpo(f, a, lambda h, k=k: h in {cor.H(s) for s in k}, dict(E=E, X=None, nome=''), resolucao=None)
                except ValueError:                                      # nenhuma peça visível
                    corpos[k] = None
    except BaseException:
        f.fecha()
        raise
    avisos = []
    if (folha := nomes.get(id(c), clipe)).lower() != clipe.lower():
        avisos.append(f'{clipe} escolhe entre variantes; mostrada: {folha}')
    if not np.all(tem):
        avisos.append(f'o clipe anima {int(np.sum(tem))} de {len(tem)} ossos; os outros ficam em repouso, e no jogo podem vir de outro clipe')
    z = _Aberto(ref=ref, origem=None, f=f, tintas=_Texturas(f), F=F, a=a, E=E, T=T, R=R, S=S, W=E.fk(T, R, S), fps=float(fps), folha=folha, variantes=variantes, C=C, campo=c, trilhas=dict(fm.valor(grafo, 'mTrackDataMap') or []), corpos=corpos, vistas=vistas, avisos=avisos)
    weakref.finalize(z, f.fecha)
    return z


def _abrir(ident, clipe):
    with _ABRE:
        try:
            P = _pacote(ident)
            ref, wad = _oficial(P.base if P else ident)
            hora = wad.stat().st_mtime_ns
            z = _aberto_do_pacote(ident, clipe, (P.hash, hora)) if P else _aberto(ref['id'], clipe, hora)
            z.marca = z.ref['id'], hora                                 # de quem é: o id de pacote leva o hash dele
            return z
        except (SystemExit, KeyError, StopIteration, OSError) as e:
            raise ValueError(f'{ident}, {clipe}: {str(e) or type(e).__name__}') from e


# ------------------------------------------------------------------ os clipes de um pacote
def _toca(C, nome):
    """A folha que representa um clipe composto, pela regra de `visor._toca`: assim o mesmo nome abre a mesma ação na skin oficial e no pacote."""
    folhas, vistos = [], set()

    def desce(n):
        if n in vistos or n not in C:
            return
        vistos.add(n)
        if C[n]['anm']:
            folhas.append(n)
        for f in C[n]['filhos']:
            desce(f)

    def custo(n):
        nomes = [n.lower(), (C[n]['arquivo'] or '').lower()]
        tem = lambda r: any(re.search(r, x) for x in nomes)
        return (C[n]['categoria'] != C[nome]['categoria'], tem(r'homeguard|passive|injured'), tem(r'lead|_in$|in_|runin|_out$|intro|start|end$'), tem(r'-\d|_[1-9]\d+$'), tem(r'var|haste|fast|slow|spin'),
                not tem(r'base|normal|_0$') and nome.lower() not in nomes, folhas.index(n))

    desce(nome)
    return min(folhas, key=custo, default=None)


def _clipes_do_grafo(f, G, ch=''):
    """{nome: dict(nome, acao, toca, arquivo)} de um grafo aberto. Clipe cujo arquivo a fonte não tem fica fora. O nome do arquivo vem da base ou, nos que a skin criou, do próprio grafo; `arquivo` é o curto, o de ./f folha."""
    anm = {h: a if isinstance(a, int) else fm.hash_caminho(a.lower()) for h, c in G.items() if (a := arquivo_do(c)) and f.tem(a)}
    todos, onde = sorted({f'{a:016x}' for a in anm.values()}), {}
    for i in range(0, len(todos), 500):
        L = todos[i:i + 500]
        onde |= {x['anm']: x['arquivo'] for x in banco.consultar(f'SELECT anm,arquivo FROM anms WHERE anm IN ({",".join("?" * len(L))})', *L)}
    escrito = {h: a.rpartition('/')[2].rpartition('.')[0] for h, c in G.items() if isinstance(a := arquivo_do(c), str)}
    arquivo = lambda h: onde.get(f'{anm[h]:016x}') or escrito.get(h) if h in anm else None
    dono, C = {id(c): h for h, c in G.items()}, {}
    for h, c in G.items():
        n = nome(h)
        k = 'outro' if HASH.fullmatch(n) else categoria(n)
        if k == 'outro' and (L := folhas(G, h)[:1]) and (a := arquivo(dono.get(id(L[0])))):
            k = categoria(a)
        filhos = [x.dado for x in fm.percorrer(c) if x.hash in _FILHOS and isinstance(x.dado, int)] + [x for x in fm.valor(c, 'mClipNameList') or [] if isinstance(x, int)]
        C[n] = dict(categoria=k, anm=h in anm, arquivo=arquivo(h), filhos=[nome(x) for x in filhos])
    ordem = list(ACOES)
    r = [(dict(nome=n, acao=ACOES.get(x['categoria'], 'outro'), toca=t, arquivo=curto(C[t]['arquivo'] or '', ch)), ordem.index(x['categoria']) if x['categoria'] in ACOES else len(ordem)) for n, x in C.items() if (t := _toca(C, n))]
    r.sort(key=lambda x: (x[0]['nome'].lower() != 'run', bool(HASH.fullmatch(x[0]['nome'])), x[1], len(x[0]['nome']), x[0]['nome'].lower()))
    return {x['nome']: x for x, _ in r}


_FILHOS = {fm.H(x) for x in ('mClipName', 'mTrueConditionClipName', 'mFalseConditionClipName')}


@lru_cache(8)
def _clipes_do_pacote(ident, _marca):
    P = _pacote(ident)
    ref, _ = _oficial(P.base)
    f = P.fonte()
    try:
        return _clipes_do_grafo(f, cor.Ficha(f, ref['ch'], int(ref['skin'])).grafo(), ref['ch'])
    finally:
        f.fecha()


def clipes_pacote(ident):
    """{nome: dict(nome, acao, toca, arquivo)} do grafo que vale com o pacote por cima do jogo, na ordem da lista do visor."""
    with _ABRE:
        P = _pacote(ident)
        if P is None:
            raise ValueError(f'{ident} não é de um pacote')
        try:
            return {k: dict(x) for k, x in _clipes_do_pacote(ident, P.hash).items()}
        except (SystemExit, KeyError, StopIteration, OSError) as e:
            raise ValueError(f'{ident}: {str(e) or type(e).__name__}') from e


def _composicao(z, pedido):
    """O que o jogo soma a esta folha e aqui não aparece. -> dict(suportada, motivo)"""
    t = z.trilhas.get(fm.valor(z.campo, 'mTrackDataName'))
    if t is not None and fm.valor(t, 'mBlendMode'):
        return dict(suportada=False, motivo=f'composição não suportada: {z.folha} é aditivo, só a diferença que o jogo soma a outra pose')
    dono, raiz = {id(x): h for h, x in z.C.items()}, cor.H(pedido)
    raiz = raiz if raiz in z.C else int(pedido, 16) if re.fullmatch('[0-9a-f]{8}', pedido) else None
    de = lambda h: {dono[id(x)] for x in folhas(z.C, h) if id(x) in dono}
    eu, dentro, outras = dono[id(z.campo)], de(raiz) if raiz in z.C else set(), set()
    for h, x in z.C.items():
        if x.classe == cor.H('ParallelClipData') and eu in de(h) <= dentro:
            outras |= set().union(*(q for f in fm.valor(x, 'mClipNameList') or [] if eu not in (q := de(f))))
    if alheias := sorted(nome(h) for h in outras if arquivo_do(z.C[h]) != arquivo_do(z.campo)):
        return dict(suportada=False, motivo=f'composição não suportada: {pedido} toca ao mesmo tempo {", ".join(alheias)}. A imagem mostra só {z.folha}')
    if outras:
        return dict(suportada=True, motivo=f'{pedido} toca o mesmo arquivo em {len(outras) + 1} camadas: a pose é a do personagem parado. Andando, o jogo mistura partes do corpo com a corrida, e isso não aparece aqui')
    if fm.valor(z.campo, 'mMaskDataName'):
        return dict(suportada=False, motivo=f'composição não suportada: {z.folha} usa máscara, e no jogo parte do corpo pode vir de outro clipe')
    return dict(suportada=True, motivo=None)


# Os limites são os mesmos do desenho e do modelo, inclusive quando trocados no teste.
def _tirados(z, coluna):
    return _projecao.tirados(z, coluna, LONGE)


def _juntas(z, quadros, corpos, leva):
    return _projecao.juntas(z, quadros, corpos, leva, MAX_JUNTAS)


def _tenta(faz, *a):
    """O resultado, ou o texto do erro: medida que falha não apaga a animação."""
    try:
        return faz(*a)
    except Exception as e:                                              # noqa: BLE001
        return f'{type(e).__name__}: {str(e)[:160]}'


def _webp(im):
    b = io.BytesIO()
    im.save(b, 'WEBP', quality=82, method=2)
    return 'data:image/webp;base64,' + base64.b64encode(b.getvalue()).decode()


def _amostrados(total, maximo=MAX_QUADROS):
    """Os quadros do clipe que a cena mostra: o primeiro, o último e os do meio, espalhados por igual."""
    return np.unique(np.linspace(0, total - 1, min(total, maximo)).round().astype(int)).tolist()


def _posar(z, quadros, coluna):
    """Por quadro, (corpo só com o que está em cena, vértices em metros), ou (None, None) se nada aparece. Não depende da câmera: fica com o clipe aberto, se couber em GUARDA_POSE."""
    marca = z.W, z.corpos, z.vistas, z.E
    dono, dele, r = getattr(z, 'posado', None) or (None, None, None)
    if dono is None or dele != quadros or any(a is not b for a, b in zip(dono, marca)):
        r, iguais = [], {}
        for q, x in zip(quadros, z.W[quadros] @ z.E.inv):
            K = z.corpos[z.vistas[q]]
            v = None if K is None else deformar(*K.pele, x)
            if v is not None:
                p = v.astype(float)
                K = K.perto(p, z.W[q, coluna[0], :3, 3] if coluna else np.median(p[K.usados()], axis=0), iguais)
            r.append((K, v) if K is not None else (None, None))
        if sum(v.nbytes + (0 if K.fica is None else K.F.nbytes + K.M.nbytes + K.reg.nbytes) for K, v in r if K is not None) <= GUARDA_POSE:
            z.posado = marca, list(quadros), r
    return [(K, None if v is None else v.astype(float)) for K, v in r]


def _enquadrar(z, quadros, vista, px):
    """Reaproveita as poses do clipe para projetar a prévia e o desenho na mesma câmera. Ela sai no máximo de MAX_QUADROS quadros espalhados, mesmo que `quadros` seja o clipe inteiro: posar todos levaria segundos."""
    coluna, medidos = _coluna(z.E), quadros if len(quadros) <= MAX_QUADROS else _amostrados(len(z.T))
    return _projecao.enquadrar(z, quadros, VISTAS[vista], px, coluna, _posar(z, medidos, coluna), longe=LONGE, max_juntas=MAX_JUNTAS, medidos=medidos)


def _desenhar(z, quadros, vista, px):
    e = _enquadrar(z, quadros, vista, px)
    corpos, V, desloca, lado, canto = e.corpos, e.V, e.desloca, e.lado, e.canto
    giro, inc = VISTAS[vista]
    g = np.radians(giro)
    G = np.array([[np.cos(g), -np.sin(g), 0], [np.sin(g), np.cos(g), 0], [0, 0, 1.]])
    grande = px * FINO
    escala = grande / lado

    def um(i):
        tela = Image.new('RGBA', (grande, grande))
        if V[i] is None:
            return tela.resize((px, px)), [], np.full((px, px), 255, np.uint8)
        K = corpos[i].desenhado(V[i] @ G.T, escala, np.radians(inc))
        d = cor.desenhar(z.tintas, z.F, z.a, K)
        onde = ((np.array(K.origem) + desloca[i] - canto) * escala).round().astype(int)
        onde = tuple(onde.tolist())
        tela.paste(Image.fromarray(np.uint8(np.clip(d['im'], 0, 1) * 255 + .5)), onde)
        regiao = Image.new('L', tela.size, 255)
        regiao.paste(Image.fromarray(np.uint8(np.where(d['reg'] < 0, 255, d['reg']))), onde)
        return tela.resize((px, px), Image.BOX), d['falta'], np.asarray(regiao.resize((px, px), Image.NEAREST))

    def pronto(i):                                                      # a imagem morre aqui: ficam o webp e o resumo dela
        tela, faltam, regiao = antes if i == cheio else um(i)
        return _webp(tela), faltam, _tenta(visao.ler, tela, regiao)
    cheio = next(i for i, v in enumerate(V) if v is not None)
    antes = um(cheio)                                                   # sozinho: deixa as texturas lidas antes de dividir o trabalho
    with ThreadPoolExecutor(2) as ex:                                   # cada linha ocupa uns 150 MB enquanto desenha
        saida = list(ex.map(pronto, range(len(quadros))))
    lidos = [x for _, _, x in saida]
    if erro := next((x for x in lidos if isinstance(x, str)), None):
        medidas, mais = [], [f'Visão 2D indisponível: {erro}']
    else:
        r = _tenta(visao.clipe, lidos, quadros, len(z.T), z.fps)
        medidas, mais = r if not isinstance(r, str) else ([], [f'Visão 2D indisponível: {r}'])
    avisos = e.avisos + mais
    if faltas := sorted({t for _, x, _ in saida for t in x}):
        avisos.append('peças sem textura de cor legível, não desenhadas: ' + '; '.join(faltas))
    return dict(visao=medidas, contornos=[x['contornos'] if isinstance(x, dict) else [] for x in lidos], imagens=[x for x, _, _ in saida], avisos=avisos + e.depois, caixa=e.caixa, foco=e.foco) | e.geometria


# ------------------------------------------------------------------ o que o visor chama
def _nome_da_medida(folha, pedido):
    """O nome da folha desenhada. Só quando ele é um hash, que não diz a ação, e o clipe pedido diz, vale o pedido."""
    return pedido if re.fullmatch('[0-9a-f]{8}', folha) and categoria(folha) == 'outro' != categoria(pedido) else folha


def _medidas(faz, z, pedido):
    """A medida é do clipe, não da vista: fica com ele enquanto estiver aberto."""
    if (k := (faz, pedido)) not in (guarda := z.__dict__.setdefault('medido', {})):
        guarda[k] = _medir(faz, z, pedido)
    return {n: list(x) for n, x in guarda[k].items()}


def _medir(faz, z, pedido):
    r = faz(z.ref['id'], _nome_da_medida(z.folha, pedido), z.E, z.T, z.R, z.S, z.W, z.fps)
    return dict(metricas=r.get('metricas', []), eventos=r.get('eventos', []), avisos=list(r.get('avisos', [])))


def _fonte(z):
    jogo = f'jogo instalado, patch {z.ref["patch"]} no catálogo; folha {z.folha}'
    if not z.origem:
        return 'arquivos do ' + jogo
    dele = [k for k, x in z.origem.items() if x == 'pacote']
    return f'pacote {z.ref["pacote"][:12]} sobre {z.ref["base"]}; do pacote: {", ".join(dele) or "nada"}; o resto do {jogo}'


def cena(id, clipe, vista='lateral', pedido=None, *, px=PX, maximo=MAX_QUADROS):
    """Uma cena do contrato de /api/cena, com `projecao`, `eixo_ossos`, `juntas` ({osso: um [x, y] ou None por imagem}), `pais` ({osso: pai, None na raiz}), `contornos` (polilinhas da silhueta por imagem), `caixa` e `foco` (os da `previa`), `folha`, `variantes` e `composicao` a mais. ValueError com o motivo quando não dá.
    De pacote vêm também `base`, `pacote` (hash) e `origem` ({parte: 'pacote' ou 'jogo'}).

    `pedido`: o clipe que a pessoa escolheu, quando `clipe` já é a folha dele. Só serve para dizer a ação à medida se a folha for um hash."""
    _exige_vista(vista)
    if not 160 <= px <= 480 or not 1 <= maximo <= MAX_QUADROS:
        raise ValueError(f'use px de 160 a 480 e no máximo {MAX_QUADROS} quadros')
    z = _abrir(id, clipe)
    total, k = len(z.T), (z.ref['id'], clipe, vista, px, maximo)
    aquecer()
    with _DESENHA:
        guardado = _CENAS.get(k)
        if guardado is None or guardado[0] is not z.W:                  # clipe reaberto: o jogo pode ter mudado
            quadros = _amostrados(total, maximo)
            guardado = _CENAS[k] = z.W, quadros, _desenhar(z, quadros, vista, px)
            while len(_CENAS) > GUARDA:
                _CENAS.popitem(last=False)
        _CENAS.move_to_end(k)
    _, quadros, desenho = guardado
    desenho = dict(desenho)
    vistas = desenho.pop('visao')
    r = _montar(z, clipe, vista, quadros, desenho, pedido)
    return r | dict(metricas=r['metricas'] + vistas)


def previa(id, clipe, vista='lateral', pedido=None):
    """A `cena` sem pixel nenhum, para quem desenha o modelo no navegador: sem `imagens`, `contornos` nem as medidas tiradas da imagem.

    `caixa`: [x0, y0, x1, y1] da imagem, de 0 a 1, que contém todos os vértices visíveis em todos os quadros, com `desloca` já somado. `foco` é o mesmo só do corpo, sem arma, corrente nem capa: serve para aproximar, não para cortar."""
    _exige_vista(vista)
    z = _abrir(id, clipe)
    quadros = _amostrados(len(z.T), TODOS)
    e = _enquadrar(z, quadros, vista, PX)
    return _montar(z, clipe, vista, quadros, e.geometria | dict(avisos=e.avisos + e.depois, caixa=e.caixa, foco=e.foco), pedido)


def _exige_vista(vista):
    if vista not in VISTAS:
        raise ValueError(f'vista {vista!r} desconhecida. Há: ' + ', '.join(VISTAS))


def _montar(z, clipe, vista, quadros, desenho, pedido):
    """O que a cena e a prévia têm em comum: identificação, composição, métricas do movimento, avisos e fonte."""
    from .visor_metricas import medir
    junto = _composicao(z, pedido or clipe)
    try:
        m = _medidas(medir, z, pedido or clipe)
    except Exception as e:                                              # noqa: BLE001  a animação continua útil, e a falta fica dita
        m = dict(metricas=[], eventos=[], avisos=[f'métricas indisponíveis: {type(e).__name__}: {str(e)[:160]}'])
    return dict(id=z.ref['id'], nome=z.ref['nome'], clipe=clipe, fps=round(z.fps, 5), total=len(z.T), vista=vista, quadros=list(quadros), folha=z.folha, variantes=z.variantes, composicao=junto) | desenho | m | dict(
        avisos=[junto['motivo']] * bool(junto['motivo']) + z.avisos + desenho['avisos'] + m['avisos'], fonte=_fonte(z), **(dict(base=z.ref['base'], pacote=z.ref['pacote'], origem=z.origem) if z.origem else {}))


def aquecer():
    """Deixa lida a lista de texturas que não são pintura. Quem desenha passa por aqui antes, para dois pedidos não lerem ao mesmo tempo."""
    with _LISTA:
        cor.de_dados()


def detalhe(id, clipe, pedido=None):
    """Métricas extras do mesmo clipe, sem desenhar. `pedido` é como em `cena`. `total` e `folha` são os da cena: servem para conferir que as duas falam do mesmo clipe."""
    from .visor_metricas import detalhe as medir
    z = _abrir(id, clipe)
    m = _medidas(medir, z, pedido or clipe)
    junto = _composicao(z, pedido or clipe)
    return m | dict(avisos=[junto['motivo']] * bool(junto['motivo']) + z.avisos + m['avisos'], total=len(z.T), folha=z.folha)
