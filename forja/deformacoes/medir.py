"""Onde e quando a pele deforma num clipe: `medir(E, m, W, fps, materiais, vis)` junta superfície, ossos e cadeias em ocorrências com começo, pico e fim.

Um percentil da malha inteira não vê um defeito pequeno: 1% dos triângulos pode rasgar com o p99 parado. Aqui cada foco tem a própria curva, a do seu pior triângulo, e um triângulo
sozinho basta. Foco é um morro no mapa do pior desvio de cada face, num momento: dois na mesma pele se separam quando o vale entre eles cai à metade do menor, e também quando deformam em
horas ou por tempos diferentes. Senão o maior esconderia o outro. Os momentos vêm dos eventos de cada face, achados enquanto os quadros passam: nenhum evento de face fica fora de um foco.
A malha é percorrida um quadro por vez, em até três voltas (os eventos de cada face, a curva de cada foco, a ficha do pico): nada de triângulo x quadro na memória.

Vale para qualquer esqueleto. O que volta:
  ocorrencias  episódios (`tempo.episodios`) de pele (extensao, compressao), osso (rotacao, torcao) e comprimento (alongamento, escala)
  episodios    os dos outros sinais, no mesmo formato: comprimento, soma, corda, curvatura, escala_local, espessura, residual e as trocas de estado. Separados porque nem todos são razão ou giro
  sinais       a lista de tudo o que se tentou medir, um item por propriedade e alvo, com `estado`: 'medido', 'oculto' (escondido o clipe todo), 'ausente' (não existe aqui, `motivo` diz por quê)
               ou 'inconclusivo' (à vista, mas sem número). Só 'medido' tem mínimo e máximo; `ocorrencias` traz os ids dos episódios das duas listas acima
  cobertura    contagens de faces, e `parametros`: os estados somados por propriedade, região e lado
  curvas       com `detalhe`. `detalhar_faces` faz o mesmo para triângulos escolhidos, um a um. Aqui, `focos` traz a curva de cada foco (o `foco` de cada ocorrência de pele é o id dele) e `sinais` a de cada sinal, pelo id. None é sem medida, nunca zero

É medida, não julgamento. Junta que dobra estica pele também no original; quem diz se é defeito é a comparação, e ela pede catálogo (docs/VALIDACAO.md).
As curvas de osso ao lado de uma ocorrência dizem o que se mexia junto, não a causa.
"""
from functools import partial
from math import isfinite

import numpy as np

from .. import anatomia, medidas
from ..esqueleto import deformar
from ..estudo import correntes
from ..funcional import cadeias_soltas
from . import bracos, superficie, tempo

BLOCO = 32                                                              # quadros posados de uma vez
ENCOLHIDO = .3                                                          # escala do osso que a Riot usa para esconder peça (o mesmo de `integral_medidas` e de `contato.Pele.visto`)
ENTRA, SAI = .05, .025                                                  # desvio da razão contra o repouso: 5% é o corte de `base.medir._estica`
PASSO, VALE = 2 ** .5, 2.                                             # degraus do mapa ao separar focos, e quantas vezes o morro precisa passar do vale
LIMIARES = dict(
    superficie=dict(entrada=ENTRA, saida=SAI, unidade='razao', fonte='base.medir._estica usa 5%; a saída é a metade'),
    cadeia=dict(entrada=ENTRA, saida=SAI, unidade='razao', fonte='base.medir._estica usa 5%; a saída é a metade'),
    **{k: dict(zip(('entrada', 'saida', 'unidade'), tempo.LIMIARES[c][1:]), fonte='tempo.LIMIARES') for k, c in (('rotacao', 'local_graus'), ('torcao', 'torcao_graus'), ('curvatura', 'curvatura_desvio'))})
CURTO = .01                                                             # m no repouso: abaixo disto o erro do próprio ANM já passa do limiar de comprimento
FINO, PONTOS = .003, 6                                                  # m de raio e vértices: menos que isto não diz a grossura de um osso
FIRME = .5                                                              # peso do osso dominante para o vértice contar na grossura dele
RELEVANTE = .05                                                         # parte do peso da face que um osso precisa ter para se falar dele nela (atraso, correlação). Corte técnico, não calibrado: abaixo, sobra de arredondamento e influência residual
SEMELHANTE = 3.                                                         # dois eventos de face com durações mais diferentes que isto não são o mesmo momento
LIMITES = [
    'os limiares separam sinal de ruído, não bom de ruim: não são padrão da Riot nem aprovam',
    'um foco não cruza costura de UV nem troca de região: um defeito em cima da costura sai em duas ocorrências',
    f'dois defeitos ligados e no mesmo momento cujo vale passa da metade do menor podem sair como um foco só; com o vale abaixo de {1 / (VALE * PASSO):.0%} do menor saem sempre separados',
    'o mesmo triângulo pode estar em focos de momentos diferentes; a curva `valores` de um foco vai no máximo até a saída fora do momento dele, e `bruto` é a das mesmas faces sem esse corte',
    f'atraso e correlação só consideram osso com {RELEVANTE:.0%} ou mais do peso da face; `pesos` traz todos. Coincidir no tempo não prova a causa',
    'rotação e torção medem a pose contra o repouso, de 0 a 180 graus: 360 é a mesma pose que 0, e a intensidade da rotação é essa medida menos a mediana dela no clipe (`referencia_graus`). Osso que dá voltas aparece como vários episódios. O caminho andado vem à parte (`caminho_graus`), soma só os passos à vista, cada um pelo lado curto, e por isso é o mínimo',
    'espessura é estimada: distância média da pele firme ao eixo do osso, contra o repouso. Dobrar a junta também a muda, e volume não é medido',
    'comprimento de osso é a distância até o pai; `repouso_m` curto amplia o erro do arquivo',
    'região de osso sem pele própria é a do vizinho mais perto no esqueleto, com metade da confiança',
    'troca de estado é a que o clipe declara (submalha, osso encolhido) ou a que veio em `estados`; troca feita por código do jogo não é vista',
    'pele que passa a maior parte do clipe deformada dá um episódio longo; `surtos` são os trechos em que ela passa da própria mediana, com `intensidade` contra essa mediana',
    'razão contra o repouso: escala proposital do osso também aparece (veja `escala` em `ossos`)',
    'rotação é o afastamento da mediana do próprio clipe: pose torta e parada não gera ocorrência de rotação, a torção sim',
    'atraso_ms é a distância até o pico de rotação mais próximo entre os ossos que pesam na face; correlação e atraso são coincidência no tempo, não causa',
    'escondido é submesh desligada ou osso dominante encolhido; desvanecer por shader não é visto',
    'p95 e area_m2 são da parte do foco ligada ao triângulo crítico, no quadro do pico, com a área do repouso']
SURTO = ('inicio', 'pico', 'fim', 'recuperacao', 'picos', 'inicio_ms', 'pico_ms', 'duracao_ms', 'fase', 'intensidade')
LADO = dict(l='esquerdo', r='direito')


# ------------------------------------------------------------------ apoio
def _json(x):
    """Tipos do numpy viram os do Python; o que não é finito vira None."""
    if type(x) is float:                                                # quase tudo é número e texto: sai antes das outras perguntas
        return float(f'{x:.6g}') if isfinite(x) else None
    if x is None or type(x) in (str, int, bool):
        return x
    if isinstance(x, dict):
        return {str(k): _json(v) for k, v in x.items()}
    if isinstance(x, np.ndarray) and x.ndim:
        x = x.tolist()
    if isinstance(x, (list, tuple)):
        return [_json(v) for v in x]
    if isinstance(x, (np.generic, np.ndarray)):
        x = x.item()
        return _json(x) if type(x) is float else x
    return x


def _p95(x, area):
    """Percentil 95 com cada face pesando a própria área."""
    o = np.argsort(x)
    a = np.cumsum(area[o])
    return float(x[o][min(np.searchsorted(a, .95 * a[-1]), len(o) - 1)])


def _correlacao(a, b):
    k = np.isfinite(a) & np.isfinite(b)
    a, b = a[k], b[k]
    if len(a) < 6 or min(a.max() - a.min(), b.max() - b.min()) < 1e-6:
        return None
    a, b = a - a.mean(), b - b.mean()
    return float(a @ b / np.sqrt((a @ a) * (b @ b)))


class _Trilhas:
    """Listas de faces cujo pior valor se quer em cada quadro. Posição f é a extensão da face f; f + nf é a compressão dela."""

    def __init__(self, listas, n, janelas=None):
        """`janelas`: por lista, (primeiro, último) quadro de cada face nela; fora disso a face vale no máximo `SAI`. Em ciclo o primeiro pode ser negativo."""
        self.listas, tam = listas, np.array([len(x) for x in listas], int)
        self.janela = None if janelas is None else np.concatenate([np.asarray(j).reshape(-1, 2) for j in janelas] or [np.zeros((0, 2), int)]).T
        self.n, self.bruto = n, None if janelas is None else np.full((n, len(tam)), np.nan)
        self.ordem = np.concatenate(listas) if listas else np.zeros(0, int)
        self.corte, self.dono = np.cumsum(tam) - tam, np.repeat(np.arange(len(tam)), tam)
        self.sinal, self.critico = np.full((n, len(tam)), np.nan), np.full((n, len(tam)), -1)

    def ler(self, q, z):
        if not len(self.ordem):
            return
        x = z[self.ordem]
        if self.janela is not None:
            alto = np.maximum.reduceat(x, self.corte)
            self.bruto[q] = np.where(np.isfinite(alto), np.maximum(alto, 0), np.nan)
            de, ate = self.janela
            x = np.where((de <= q) & (q <= ate) | (de <= q - self.n) & (q - self.n <= ate), x, np.minimum(x, SAI))
        alto = np.maximum.reduceat(x, self.corte)
        with np.errstate(invalid='ignore'):                             # empate numérico: vale a primeira da lista, que no foco é a face mais forte
            onde = np.flatnonzero(x >= alto[self.dono] - tempo.empate(alto)[self.dono])
        t, k = np.unique(self.dono[onde], return_index=True)
        self.critico[q, t] = self.ordem[onde[k]]
        self.sinal[q] = np.where(np.isfinite(alto), np.maximum(alto, 0), np.nan)       # pedaço todo escondido não tem valor


class _Eventos:
    """Os trechos deformados de cada face, achados enquanto os quadros passam, com a histerese de `tempo`. Guarda só os eventos."""

    def __init__(self, nz):
        self.ativo = np.zeros(nz, bool)
        self.de, self.pico, self.alto, self.soma = np.zeros(nz, int), np.zeros(nz, int), np.zeros(nz), np.zeros(nz)
        self.lista = []

    def _fecha(self, k, ate):
        i = np.flatnonzero(k)
        if len(i):
            self.lista.append(np.c_[i, self.de[i], np.full(len(i), ate), self.pico[i], self.alto[i], self.soma[i]])
            self.ativo[i] = False

    def ler(self, q, z):
        self._fecha(self.ativo & ~(z > SAI + tempo.EPS), q - 1)         # face escondida vale -inf: fecha também
        novo = ~self.ativo & (z >= ENTRA - tempo.EPS)
        self.de[novo], self.alto[novo], self.soma[novo] = q, -np.inf, 0
        self.ativo |= novo
        i = np.flatnonzero(self.ativo)
        self.soma[i] += z[i]
        with np.errstate(invalid='ignore'):
            i = i[~(z[i] <= self.alto[i] + tempo.empate(self.alto[i]))]
        self.alto[i], self.pico[i] = z[i], q

    def fim(self, n, ciclo):
        """-> dict de arrays face, de, ate, pico, alto, largura (soma sobre o pico: quadros de um platô equivalente), em ordem de face"""
        self._fecha(self.ativo, n - 1)
        L = np.concatenate(self.lista) if self.lista else np.zeros((0, 6))
        L = L[np.lexsort((L[:, 1], L[:, 0]))]
        if ciclo and len(L):                                            # o que atravessa a emenda é um evento só: começa antes do quadro 0
            a = np.flatnonzero((L[:, 1] == 0) & (L[:, 2] < n - 1))
            b = np.flatnonzero((L[:, 2] == n - 1) & (L[:, 1] > 0))
            _, i, j = np.intersect1d(L[a, 0], L[b, 0], return_indices=True)
            a, b = a[i], b[j]
            troca = L[b, 4] > L[a, 4] + tempo.empate(L[a, 4])
            L[a, 3], L[a, 4] = np.where(troca, L[b, 3] - n, L[a, 3]), np.maximum(L[a, 4], L[b, 4])
            L[a, 1], L[a, 5] = L[b, 1] - n, L[a, 5] + L[b, 5]
            L = np.delete(L, b, 0)
        i = L[:, :4].astype(int).T
        return dict(face=i[0], de=i[1], ate=i[2], pico=i[3], alto=L[:, 4], largura=L[:, 5] / np.maximum(L[:, 4], 1e-9))


def _momentos(ev, k, volta):
    """Separa os eventos `k` de um foco por momento. O mais forte puxa os que estavam ativos no pico dele e duraram parecido; o resto recomeça. Todo evento sai em algum grupo."""
    k = k[np.argsort(-ev['alto'][k], kind='stable')]
    while len(k):
        s, junto = k[0], np.zeros(len(k), bool)
        for d in (0, volta, -volta) if volta else (0,):
            p = ev['pico'][s] + d
            junto |= (ev['de'][k] - 1 <= p) & (p <= ev['ate'][k] + 1)
        r = ev['largura'][k] / ev['largura'][s]
        junto &= (r <= SEMELHANTE) & (r >= 1 / SEMELHANTE)
        junto[0] = True
        yield k[junto]
        k = k[~junto]


class _Grossura:
    """Distância média da pele firme de cada osso ao eixo dele, quadro a quadro, contra a dos mesmos vértices no repouso."""

    def __init__(self, E, m, F, W, eixo):
        dom, usado = m.dominante(), np.zeros(len(m.p), bool)
        usado[F.ravel()] = True
        a, b = np.full(len(E), -1), np.full(len(E), -1)
        for i, (x, y) in eixo.items():
            a[i], b[i] = x, y
        k = np.flatnonzero(usado & (a[dom] >= 0) & (m.w.max(1) >= FIRME * m.w.sum(1)))
        d0 = self._raio(np.asarray(m.p, float)[k], E.bind[a[dom[k]], :3, 3], E.bind[b[dom[k]], :3, 3])
        n = np.bincount(dom[k], minlength=len(E))
        self.serve = (n >= PONTOS) & (np.bincount(dom[k], np.nan_to_num(d0), len(E)) >= FINO * np.maximum(n, 1))
        s = self.serve[dom[k]] & np.isfinite(d0)
        self.k, self.d0, self.dono, self.a, self.b, self.W = k[s], d0[s], dom[k[s]], a, b, W
        self.valor = np.full((len(W), len(E)), np.nan)

    @staticmethod
    def _raio(P, A, B):
        u = B - A
        c = np.linalg.norm(u, axis=1)
        with np.errstate(all='ignore'):
            return np.where(c > 1e-5, np.linalg.norm(np.cross(P - A, u), axis=1) / c, np.nan)

    def ler(self, q, P, ver):
        X = self.W[q, :, :3, 3]
        d = self._raio(P[self.k], X[self.a[self.dono]], X[self.b[self.dono]])
        s = ver[self.k] & np.isfinite(d)
        soma = lambda x: np.bincount(self.dono[s], x[s], self.valor.shape[1])
        num, den = soma(d), soma(self.d0)
        k = den > 0
        self.valor[q, k] = num[k] / den[k]


class _Cena:
    """O clipe posado um quadro por vez, com o que aparece separado do que está escondido."""

    def __init__(self, E, m, W, a, vis):
        self.m, self.a, self.M, self.vis = m, a, W @ E.inv, vis
        self.dom, self.sub = m.dominante(), np.asarray(m.sub)
        self.vivo = np.cbrt(np.abs(np.linalg.det(W[..., :3, :3]))) > ENCOLHIDO
        # a incerteza do repouso cresce com a distância da origem, que o clipe pode aumentar
        longe = max(1., float(np.abs(W[:, np.unique(m.b[m.w > 0]), :3, 3]).max(initial=0)) / max(1., float(np.abs(m.p).max(initial=0))))
        self.imprecisa = ~(a.origem['incerteza'] * longe <= SAI)        # nan também: sem repouso não há razão

    def quadros(self, quais):
        """(quadro, medida, z, face com submesh ligada, face visível, colapsada, posições). z = extensão e compressão emendadas, -inf onde não há medida."""
        for i in range(0, len(quais), BLOCO):
            qs = np.asarray(quais[i:i + BLOCO], int)
            for q, P in zip(qs, deformar(self.m.p, self.m.b, self.m.w, self.M[qs])):
                r = self.a.medir(P)
                ligada = self.vis[q][self.sub[self.a.F[:, 0]]]
                viva = self.vivo[q][self.dom][self.a.F]
                ver = ligada & viva.all(1)
                caiu = ver & r['colapsado'] & ~self.imprecisa
                bom = ver & ~self.imprecisa & ~r['colapsado'] & np.isfinite(r['s1']) & np.isfinite(r['s2'])
                yield int(q), r, np.concatenate([np.where(bom, r['s1'] - 1, -np.inf), np.where(bom, 1 - r['s2'], -np.inf)]), ligada & viva.any(1), ver, caiu, P


# ------------------------------------------------------------------ superfície
def _pedacos(a, ids):
    """`ids` separado nos pedaços conexos."""
    while len(ids):
        p = np.intersect1d(a.conexa(ids, int(ids[0])), ids)
        p = p if len(p) else ids[:1]
        yield p
        ids = np.setdiff1d(ids, p, assume_unique=True)


def _focos(a, ids, alto, centro):
    """Separa `ids` nos morros de `alto` (o pior desvio de cada face no clipe), do topo para a base. Morro que não chega a `VALE` vezes o vale se junta ao vizinho."""
    ids = ids[alto[ids] >= ENTRA]
    if len(ids) < 2:
        return [ids] if len(ids) else []
    dono, topo, antes = np.full(len(alto), -1), [], 0
    for k in range(int(np.log(alto[ids].max() / ENTRA) / np.log(PASSO)), -1, -1):
        nivel = ENTRA * PASSO ** k if k else ENTRA
        acima = ids[alto[ids] >= nivel]
        if len(acima) == antes:
            continue
        antes = len(acima)
        for p in _pedacos(a, acima):
            f = [int(x) for x in np.unique(dono[p]) if x >= 0]
            if not f:
                dono[p] = len(topo)
                topo.append(int(p[alto[p].argmax()]))
                continue
            maior = max(f, key=lambda x: alto[topo[x]])
            f = [x for x in f if x == maior or alto[topo[x]] >= VALE * PASSO * nivel]
            solta = p[~np.isin(dono[p], f)]                             # a encosta fica com o topo mais perto
            if len(solta):
                dono[solta] = np.array(f)[np.linalg.norm(centro[solta][:, None] - centro[[topo[x] for x in f]][None], axis=2).argmin(1)]
    return [ids[dono[ids] == x] for x in np.unique(dono[ids])]


def _superficie(cena, n, episodios, ciclo, grossura):
    """-> ocorrências sem a parte dos ossos (com `_sinal`), grupos, trilhas por grupo, focos, contagens por face, cobertura"""
    a, nf = cena.a, len(cena.a.F)
    G = [g for g in a.grupos if len(g['indices'])]
    grupos = _Trilhas([np.asarray(g['indices'], int) + d for g in G for d in (0, nf)], n)
    alto, eventos = np.full(2 * nf, -np.inf), _Eventos(2 * nf)
    conta = {k: np.zeros(nf, int) for k in ('visivel', 'medida', 'borda')}
    dono = np.full(nf, -1)
    for i, g in enumerate(G):
        dono[g['indices']] = i
    caidas = np.zeros((n, len(G)), int)
    for q, _, z, alguma, ver, caiu, P in cena.quadros(range(n)):
        grupos.ler(q, z)
        eventos.ler(q, z)
        grossura.ler(q, P, cena.vis[q][cena.sub] & cena.vivo[q][cena.dom])
        np.maximum(alto, z, out=alto)
        conta['visivel'] += ver
        conta['medida'] += np.isfinite(z[:nf])
        conta['borda'] += alguma & ~ver
        if caiu.any():
            caidas[q] = np.bincount(dono[caiu & (dono >= 0)], minlength=len(G))

    ev, volta = eventos.fim(n, ciclo), n if ciclo else 0
    donos, listas, janelas, centro = [], [], [], cena.m.p[a.F].mean(1)
    for t, ids in enumerate(grupos.listas):
        baixo = (t % 2) * nf
        for p in _focos(a, np.sort(ids) - baixo, alto[baixo:baixo + nf], centro):
            i, j = np.searchsorted(ev['face'], p + baixo), np.searchsorted(ev['face'], p + baixo, 'right')
            for k in _momentos(ev, np.concatenate([np.arange(x, y) for x, y in zip(i, j)]), volta):
                donos.append(t)
                listas.append(ev['face'][k])
                janelas.append(np.c_[ev['de'][k], ev['ate'][k]])
    T = _Trilhas(listas, n, janelas)
    if listas:
        for q, _, z, *_ in cena.quadros(range(n)):
            T.ler(q, z)

    achados, por_quadro, focos = [], {}, []
    for t, d in enumerate(donos):
        g, tipo, s = G[d // 2], ('extensao', 'compressao')[d % 2], T.sinal[:, t]
        semente = listas[t][0] % nf                                     # a face mais forte do foco. Ela pode semear outro, em outro momento
        foco = f'{g["regiao"]}/{g["lado"]}:{tipo}:f{semente}@{janelas[t][0][0] % n}'
        focos.append(dict(id=foco, grupo=d // 2, tipo=tipo, faces=len(np.unique(listas[t])), valores=s, bruto=T.bruto[:, t], ocorrencias=[]))
        sustenta = float(np.nanmedian(s)) if np.isfinite(s).any() else 0.
        surtos = [x for x in episodios(s - sustenta, g['regiao'], g['lado'], tipo, 'superficie', '') if x['direcao'] > 0] if sustenta >= ENTRA else []
        for e in episodios(s * (-1 if d % 2 else 1), g['regiao'], g['lado'], tipo, 'superficie', f'f{semente}@{janelas[t][0][0] % n}'):
            focos[-1]['ocorrencias'].append(e['id'])
            e.update(foco=foco, **{k: g.get(k) for k in ('ilha', 'submalha', 'material', 'textura', 'confianca')}, _sinal=s, _trilha=t,
                     surtos=[{k: x[k] for k in SURTO} | dict(face=int(T.critico[x['pico'], t]) % nf) for x in surtos if any(de <= x['pico'] <= ate for de, ate in e['trechos'])])
            achados.append(e)
            por_quadro.setdefault(e['pico'], []).append(e)
    for q, r, z, *_ in cena.quadros(sorted(por_quadro)):
        for e in por_quadro[q]:
            t = e.pop('_trilha')
            baixo, f = nf * (e['tipo'] == 'compressao'), int(T.critico[q, t]) % nf
            ids = np.unique(T.listas[t])
            junto = np.asarray(a.conexa(ids[z[ids] >= SAI] - baixo, f), int)
            junto = junto if len(junto) else np.array([f])
            area = np.nan_to_num(a.area[junto])
            e.update(face=f, area_m2=float(area.sum()), faces=len(junto), p95=_p95(z[junto + baixo], area), **{k: r[k][f] for k in ('s1', 's2', 'anisotropia', 'area', 'angulo', 'u', 'v', 'direcao1', 'direcao2')},
                     origem={k: v[f] for k, v in a.origem.items()})
    colapsos = []
    for i in np.flatnonzero(caidas.any(0)):
        k = np.flatnonzero(caidas[:, i])
        colapsos.append({x: G[i].get(x) for x in ('regiao', 'lado', 'ilha', 'submalha', 'osso')} | dict(inicio=k[0], pico=caidas[:, i].argmax(), fim=k[-1], quadros=len(k), faces=caidas[:, i].max()))
    fala = lambda k: dict(faces=int(k.sum()), area_m2=float(np.nan_to_num(a.area[k]).sum()))
    vistas, firme = conta['visivel'] > 0, ~cena.imprecisa
    cobertura = dict(faces=nf, vistas=fala(vistas), ocultas_o_clipe_todo=fala(~vistas), ocultas_em_parte=fala(vistas & (conta['visivel'] < n)), medidas=fala(conta['medida'] > 0),
                     abaixo_da_precisao=fala(vistas & ~firme), sem_numero=fala(vistas & firme & (conta['medida'] == 0)), na_borda_de_osso_encolhido=fala(conta['borda'] > 0), colapso_visivel=colapsos)
    return achados, G, grupos, focos, conta, cobertura


# ------------------------------------------------------------------ sinais
class _Sinais:
    """A lista padronizada do que se tentou medir. Cada item diz o que houve com ele, e o que não tem número não ganha um."""

    def __init__(self):
        self.lista, self.curvas = [], {}

    def __call__(self, familia, propriedade, alvo, regiao, lado, valores=None, *, confianca=None, unidade='razao', repouso=1., oculto=False, ausente=None, motivo=None, achados=(), **mais):
        """valores: curva (n,), nan onde não há medida. oculto: não aparece em quadro nenhum. ausente: por que não existe neste esqueleto ou nesta malha."""
        v = np.zeros(0) if valores is None else np.asarray(valores, float)
        bom = v[np.isfinite(v)]
        estado = 'medido' if len(bom) else 'ausente' if ausente else 'oculto' if oculto else 'inconclusivo'
        i = f'{familia}:{propriedade}:{alvo}'
        self.lista.append(dict(id=i, familia=familia, propriedade=propriedade, alvo=alvo, regiao=regiao, lado=lado, estado=estado, motivo=None if len(bom) else ausente or motivo, confianca=confianca, unidade=unidade, repouso=repouso,
                               quadros_medidos=len(bom), minimo=bom.min() if len(bom) else None, maximo=bom.max() if len(bom) else None, ocorrencias=[e['id'] for e in achados], **mais))
        if len(bom):
            self.curvas[i] = v

    def parametros(self):
        """Os estados somados por propriedade, região e lado. Cadeia que passa por várias regiões conta em cada uma."""
        r = {}
        for x in self.lista:
            for regiao, lado in x.get('regioes') or [(x['regiao'], x['lado'])]:
                y = r.setdefault((x['familia'], x['propriedade'], regiao, lado), dict(medido=0, oculto=0, ausente=0, inconclusivo=0, ocorrencias=0, motivos={}, _c=[]))
                y[x['estado']] += 1
                y['ocorrencias'] += len(x['ocorrencias'])
                if x['motivo']:
                    y['motivos'][x['motivo']] = y['motivos'].get(x['motivo'], 0) + 1
                if x['confianca'] is not None:
                    y['_c'].append(x['confianca'])
        return [dict(familia=f, propriedade=k, regiao=g, lado=l, confianca=float(np.mean(c)) if (c := y.pop('_c')) else None, **y) for (f, k, g, l), y in r.items()]


def _da_pele(sinais, cena, G, grupos, conta, achados):
    """Extensão e compressão por região e lado: o pior dos grupos em cada quadro, e quanto da pele deu para medir."""
    por, area = {}, np.nan_to_num(cena.a.area)
    for i, g in enumerate(G):
        por.setdefault((g['regiao'], g['lado']), []).append(i)
    for (regiao, lado), L in por.items():
        f = np.concatenate([G[i]['indices'] for i in L])
        vista, medida = conta['visivel'][f] > 0, conta['medida'][f] > 0
        fala = lambda k: dict(faces=int(k.sum()), area_m2=float(area[f][k].sum()))
        c = float(np.average([G[i]['confianca'] for i in L], weights=[area[G[i]['indices']].sum() + 1e-12 for i in L]))
        for d, tipo in enumerate(('extensao', 'compressao')):
            v = np.fmax.reduce([grupos.sinal[:, 2 * i + d] for i in L]) * (1 - 2 * d)
            sinais('superficie', tipo, f'{regiao}/{lado}', regiao, lado, v, confianca=c, repouso=0., oculto=not vista.any(), motivo='escondida o clipe todo' if not vista.any() else 'à vista, mas sem número: triângulo degenerado ou abaixo da precisão',
                   achados=[e for e in achados if (e['regiao'], e['lado'], e['tipo']) == (regiao, lado, tipo)], pele=dict(total=fala(vista | True), vista=fala(vista), medida=fala(medida)))


# ------------------------------------------------------------------ ossos e cadeias
def _donos(E, m, a, G):
    """({osso: (região, lado)} pela área de pele que o osso carrega em cada grupo, {osso: confiança}). A confiança é a parte da pele dele nessa região vezes a certeza da região."""
    r = {}
    for g in G:
        v = m.b[a.F[g['indices']]].reshape(-1)
        w = (np.maximum(m.w[a.F[g['indices']]], 0) * np.nan_to_num(a.area[g['indices']])[:, None, None]).reshape(-1)
        soma = np.bincount(v, w, len(E))
        for i in np.flatnonzero(soma > 0):
            r.setdefault(int(i), {}).setdefault((g['regiao'], g['lado']), []).append((soma[i], g['confianca']))
    donos = {i: max(x, key=lambda k: sum(y for y, _ in x[k])) for i, x in r.items()}
    return donos, {i: float(sum(y * c for y, c in r[i][k]) / sum(y for L in r[i].values() for y, _ in L)) for i, k in donos.items()}


class _Rig:
    """Quem é cada osso para as contas: o que tem pele, o que só segura quem tem, quando aparece e em que cadeia está. Não supõe corpo de gente."""

    def __init__(self, E, cena, donos, certeza):
        m = cena.m
        self.E, self.nomes, self.vivo = E, tempo.nomes(E), cena.vivo
        por_sub = np.zeros((len(m.nomes), len(E)), bool)
        for c in range(m.b.shape[1]):
            k = m.w[:, c] > 0
            por_sub[cena.sub[k], m.b[k, c]] = True
        ligada = cena.vis.astype(int) @ por_sub.astype(int) > 0
        self.pele = por_sub.any(0)
        ramo, tem = ligada.copy(), self.pele.copy()                     # do osso para baixo há pele? e ela está ligada?
        for i in reversed(E.ordem):
            if E.pai[i] >= 0:
                ramo[:, E.pai[i]] |= ramo[:, i]
                tem[E.pai[i]] |= tem[i]
        self.usa = [int(i) for i in np.flatnonzero(tem)]
        self.ligado = np.where(self.pele, ligada, ramo)
        self.aparece = self.ligado & cena.vivo
        self.onde, self.certeza = {}, {}
        perto = {}                                                      # região do descendente com pele mais perto, para o osso sem pele e sem pai com região
        for i in reversed(E.ordem):
            perto.setdefault(int(i), donos.get(int(i)))
            if perto[int(i)] and E.pai[i] >= 0 and not perto.get(int(E.pai[i])) and int(E.pai[i]) not in donos:
                perto[int(E.pai[i])] = perto[int(i)]
        for i in map(int, E.ordem):
            if i in donos:
                self.onde[i], self.certeza[i] = donos[i], certeza[i]
            else:
                acima = self.onde.get(int(E.pai[i])) if E.pai[i] >= 0 else None
                x = acima or perto.get(i) or (superficie.FORA, 'centro')
                self.onde[i], self.certeza[i] = x, 0. if x[0] == superficie.FORA else .5 * (self.certeza.get(int(E.pai[i]), 1.) if acima else certeza.get(i, 1.))
        # nas cadeias entra o osso com pele e o que fica entre dois deles; a raiz que só carrega o boneco não mede nada
        abaixo_de_pele = self.pele.copy()
        for i in E.ordem:
            if E.pai[i] >= 0:
                abaixo_de_pele[i] |= abaixo_de_pele[E.pai[i]]
        self.cadeia = {int(i) for i in np.flatnonzero(tem & abaixo_de_pele)}
        self.passo = np.array([np.linalg.norm(E.bind[i, :3, 3] - E.bind[p, :3, 3]) if (p := E.pai[i]) >= 0 else 0. for i in range(len(E))])
        self.ramos = tempo.ramos(E, self.cadeia)
        self.eixo = {}
        for c in self.ramos:                                            # o segmento que serve de eixo a cada osso: até o próximo da cadeia, ou desde o anterior na ponta
            g = ([int(E.pai[c[0]])] if E.pai[c[0]] in self.cadeia else []) + c
            for j, i in enumerate(g):
                longe = lambda L: next((x for x in L if np.linalg.norm(E.bind[x, :3, 3] - E.bind[i, :3, 3]) >= CURTO), None)
                if i in c and (x := longe(g[j + 1:])) is not None:
                    self.eixo[i] = i, x
                elif i in c and (x := longe(g[:j][::-1])) is not None:
                    self.eixo[i] = x, i

    def porque(self, i):
        """Por que o osso não aparece."""
        return 'osso encolhido' if self.ligado[:, i].any() else 'submalha desligada'

    def ficha(self, i):
        return dict(osso=self.nomes[i], osso_original=self.E.nomes[i], osso_indice=i, pele_propria=bool(self.pele[i]))


def _caminho(c, e):
    """O que o osso andou dentro do episódio, ao lado da pose e nunca no lugar dela."""
    p = np.concatenate([c['passo_graus'][de:ate + 1] for de, ate in e['trechos']])
    p = p[np.isfinite(p)]
    return dict(pose_no_pico_graus=c['pose_graus'][e['pico']], caminho_graus=p.sum() if len(p) else None, maior_passo_graus=p.max() if len(p) else None)


def _ossos(E, W, fps, rig, grossura, episodios, sinais, falta):
    """-> curvas por osso com pele à vista, as ocorrências de rotação e torção deles, e os episódios do resto (osso sem pele própria, comprimento, escala, espessura)"""
    curvas, achados, outros = {}, [], []
    vistos = [i for i in rig.usa if rig.aparece[:, i].any()]
    lidas = tempo.rotacoes(E, W, fps, vistos) if vistos else {}
    X = W[..., :3, 3]
    tamanho = np.cbrt(np.abs(np.linalg.det(W[..., :3, :3]) / np.linalg.det(E.bind[:, :3, :3])))
    for i in rig.usa:
        nome, ver, (regiao, lado), pai = rig.nomes[i], rig.aparece[:, i], rig.onde[i], int(E.pai[i])
        comum = dict(confianca=rig.certeza[i], oculto=not ver.any(), motivo=rig.porque(i) if not ver.any() else None, **rig.ficha(i))
        c = {k: np.where(ver, np.asarray(v, float), np.nan) for k, v in lidas.get(nome, {}).items() if np.shape(v) == (len(W),)}
        if c:                                                           # a pose e o caminho são coisas diferentes, e nenhum dos dois conta o que o osso girou escondido
            c.update(pose_graus=np.abs(tempo.na_pose(c['local_graus'], ver)), pose_torcao_graus=tempo.na_pose(c['torcao_graus'], ver))
            c['passo_graus'] = np.where(ver & np.r_[True, ver[:-1]], c['passo_graus'], np.nan)
        if ver.any() and not c:
            falta(f'osso {nome}: sem curva de rotação')
        if c and rig.pele[i]:
            curvas[nome] = c
        for tipo, campo in (('rotacao', 'pose_graus'), ('torcao', 'pose_torcao_graus')):
            v = c.get(campo)
            tem = v is not None and np.isfinite(v).any()
            ref = float(np.nanmedian(v)) if tem and tipo == 'rotacao' else 0.
            L = [{**e, 'osso': nome, 'referencia_graus': ref, **_caminho(c, e)} for e in episodios(v - ref, regiao, lado, tipo, tipo, nome)] if tem else []
            (achados if rig.pele[i] else outros).extend(L)
            sinais('osso', tipo, nome, regiao, lado, v, unidade='graus', repouso=0., achados=L, referencia=ref if tem else None, **(dict(caminho_graus=float(np.nansum(c['passo_graus'])) if c and np.isfinite(c['passo_graus']).any() else None) if tipo == 'rotacao' else {}), **comum,
                   ausente='osso sem comprimento: não há eixo de torção' if tipo == 'torcao' and c and not tem and tempo.eixo_do_osso(E, i) is None else None)
        # a peça escondida não encolheu: sem o pai ou o osso à vista não há comprimento nem escala
        com_pai = ver & rig.vivo[:, pai] if pai >= 0 else ver
        medidas_ = dict(
            comprimento=(np.linalg.norm(X[:, i] - X[:, pai], axis=1) / max(rig.passo[i], 1e-9), com_pai, None if pai in rig.cadeia and i in rig.cadeia and rig.passo[i] >= CURTO else
                         'coincide com o pai no repouso' if pai in rig.cadeia and i in rig.cadeia else 'o pai não faz parte do corpo com pele', dict(repouso_m=rig.passo[i])),
            escala_local=(tamanho[:, i] / np.maximum(tamanho[:, pai], 1e-9) if pai >= 0 else tamanho[:, i], com_pai, None, {}),
            espessura=(grossura.valor[:, i], ver, None if grossura.serve[i] else 'sem pele própria' if not rig.pele[i] else 'pouca pele firme ou osso sem eixo para estimar', dict(estimada=True)))
        for tipo, (v, k, ausente, mais) in medidas_.items():
            v = None if ausente else np.where(k, v, np.nan)
            L = [{**e, 'osso': nome} for e in episodios(v - 1, regiao, lado, tipo, 'cadeia', nome)] if v is not None and np.isfinite(v).any() else []
            outros += L
            sinais('osso', tipo, nome, regiao, lado, v, achados=L, ausente=ausente, **mais, **comum)
    return curvas, achados, outros


def _membros(E, W, rig, donos, episodios, sinais, falta):
    """Comprimento de membro, coluna e peça solta contra o repouso, e tamanho de mão e cabeça: só no esqueleto com todas as juntas de gente."""
    o = anatomia.achar(E)
    if o is None:
        falta('membros: esqueleto sem todas as juntas de gente. O comprimento vem das cadeias do próprio esqueleto')
        return {}, []
    ficha = []
    for k, v in medidas.esticamento(E, W).items():
        parte, _, l = k.rpartition('_') if k[-2:] in ('_l', '_r') else (k, '', '')
        if parte in medidas.MEMBROS:
            ossos = [o[f'{x}_{l}'] for x in medidas.MEMBROS[parte]]
        else:
            ossos = [o['quadril'], o['pescoco']] if parte == 'tronco' else [o[k]]
        ficha.append((k, parte, LADO.get(l, 'centro'), 'escala' if parte in ('mao', 'cabeca') else 'alongamento', ossos, v))
    for k in cadeias_soltas(E, o):
        rep = np.linalg.norm(np.diff(E.bind[k, :3, 3], axis=0), axis=1).sum()
        L = np.linalg.norm(np.diff(W[:, k][..., :3, 3], axis=1), axis=2).sum(1)
        if rep < .05 or L.max() < .05:                                  # 5 cm: o mesmo corte de `integral_medidas._soltas`
            falta(f'cadeia {E.nomes[k[0]]}: curta ou recolhida, não medida')
            continue
        ficha.append(('solta:' + rig.nomes[k[0]], *donos.get(k[0], ('cadeia:' + rig.nomes[k[0]], 'centro')), 'alongamento', k, L / rep))
    curvas, achados = {}, []
    for nome, regiao, lado, tipo, ossos, v in ficha:
        s = np.where(rig.vivo[:, ossos].all(1), v, np.nan)              # osso encolhido esconde a peça: não é compressão
        L = [{**e, 'cadeia': nome, 'ossos_da_cadeia': [rig.nomes[i] for i in ossos]} for e in episodios(s - 1, regiao, lado, tipo, 'cadeia', nome)] if np.isfinite(s).any() else []
        achados += L
        sinais('membro', tipo, nome, regiao, lado, s, confianca=min(rig.certeza[int(i)] for i in ossos), oculto=True, motivo='osso encolhido o clipe todo', achados=L, ossos=[rig.nomes[i] for i in ossos])
        if np.isfinite(s).any():
            curvas[nome] = s
        else:
            falta(f'cadeia {nome}: escondida no clipe todo')
    return curvas, achados


def _cadeias(E, W, fps, rig, episodios, residuais, sinais, membros):
    """Soma, corda, curvatura e o que sobra na ponta, em toda cadeia de três ou mais juntas distintas, tenha o esqueleto a forma que tiver.
    -> (curvas da soma, episódios da soma quando não há `membros`, os outros episódios)"""
    fichas = []
    for c in rig.ramos:
        ancora = [int(E.pai[c[0]])] if E.pai[c[0]] in rig.cadeia else []
        fichas.append(('cadeia:' + rig.nomes[c[0]], ancora + c))
    for c, _ in correntes(E, len(E)):                                   # apêndice cujos ossos são irmãos, e não pai e filho (a cauda da Evelynn)
        if any(E.pai[b] != a for a, b in zip(c, c[1:])) and set(c) <= rig.cadeia:
            fichas.append(('corrente:' + rig.nomes[c[0]], [int(i) for i in c]))
    curvas, somas, outros = {}, [], []
    for nome, c in fichas:
        g = [c[0]]
        for i in c[1:]:                                                 # junta coincidente não tem direção e esconderia a dobra
            if np.linalg.norm(E.bind[i, :3, 3] - E.bind[g[-1], :3, 3]) >= CURTO:
                g.append(i)
        if len(g) < 3:                                                  # um gomo só: já está em `comprimento` do osso
            continue
        passo = np.linalg.norm(np.diff(E.bind[g, :3, 3], axis=0), axis=1)
        peso = {}
        for i, p in zip(g[1:], passo):
            peso[rig.onde[i]] = peso.get(rig.onde[i], 0.) + p
        regiao, lado = max(peso, key=peso.get)
        ver = rig.vivo[:, g].all(1) & rig.ligado[:, g].any(1)
        x, ossos = tempo.cadeia(E, W, g), [rig.nomes[i] for i in g]
        comum = dict(confianca=float(np.average([rig.certeza[i] for i in g[1:]], weights=passo)), oculto=not ver.any(), motivo=None if ver.any() else 'peça escondida o clipe todo', ossos=ossos, regioes=list(peso), repouso_m=float(passo.sum()))
        for tipo, campo, zero in (('soma', 'soma', 1.), ('corda', 'corda', 1.), ('curvatura', 'curvatura_desvio', 0.)):
            v = np.where(ver, x[campo], np.nan)
            fala = 'alongamento' if tipo == 'soma' and not membros else tipo
            L = [{**e, 'cadeia': nome, 'ossos_da_cadeia': ossos} for e in episodios(v - zero, regiao, lado, fala, 'curvatura' if tipo == 'curvatura' else 'cadeia', nome)] if np.isfinite(v).any() else []
            (somas if fala == 'alongamento' else outros).extend(L)
            sinais('cadeia', tipo, nome, regiao, lado, v, unidade='graus' if tipo == 'curvatura' else 'razao', repouso=zero, achados=L, **comum)
            if tipo == 'soma' and not membros and np.isfinite(v).any():
                curvas[nome] = v
        solta = g[1:] if nome.startswith('cadeia:') else g              # a base é o primeiro osso da cadeia; na corrente de irmãos, o pai deles
        s = tempo.sobra(E, W, fps, solta, ver=ver, ciclo=residuais.keywords['ciclo'])
        L = [{**e, 'id': f'{regiao}/{lado}:residual:{nome}:{e["inicio"]}:+', 'lado': lado, 'cadeia': nome, 'ossos_da_cadeia': ossos, 'atraso_ms': None} for e in residuais(E, W, fps, solta, regiao=regiao, curva=s)]
        outros += L
        sinais('cadeia', 'residual', nome, regiao, lado, s['valores'], unidade='fracao do pico da ponta', repouso=0., achados=L, base=rig.nomes[g[0]] if solta is not g else rig.nomes[int(E.pai[g[0]])] if E.pai[g[0]] >= 0 else None, **comum | dict(motivo=comum['motivo'] or s['motivo'] or None))
    return curvas, somas, outros


def _estados(rig, cena, G, ciclo, ancora, fps, estados, sinais):
    """Trocas conhecidas: submalha que liga e desliga, osso que encolhe até sumir, e o que veio em `estados`. O repouso é o primeiro quadro, salvo se `estados` disser outro."""
    m, achados, de_quem = cena.m, [], {}
    for g in G:
        x = de_quem.setdefault(g['submalha'], {}).setdefault((g['regiao'], g['lado']), [0., 0.])
        area = float(np.nan_to_num(cena.a.area[g['indices']]).sum())
        x[0], x[1] = x[0] + area, x[1] + area * g['confianca']
    L = []
    for k, nome in enumerate(m.nomes):
        r = de_quem.get(nome, {(superficie.FORA, 'centro'): [0., 0.]})
        onde = max(r, key=lambda x: r[x][0])
        L.append(('visibilidade', nome, *onde, r[onde][1] / max(sum(x[0] for x in r.values()), 1e-12), ['visivel' if v else 'oculta' for v in cena.vis[:, k]], None, dict(submalha=nome)))
    for i in rig.usa:
        if rig.vivo[:, i].any() != rig.vivo[:, i].all():
            L.append(('osso_encolhido', rig.nomes[i], *rig.onde[i], rig.certeza[i], ['inteiro' if v else 'encolhido' for v in rig.vivo[:, i]], None, rig.ficha(i)))
    for nome, x in (estados or {}).items():
        if len(x['valores']) != len(cena.vis):
            raise ValueError(f'estados[{nome!r}]: {len(x["valores"])} valores para {len(cena.vis)} quadros')
        L.append((x.get('tipo', 'material'), nome, x.get('regiao', superficie.FORA), x.get('lado', 'centro'), x.get('confianca'), list(x['valores']), x.get('repouso'), dict(origem_do_estado='quem chamou')))
    for tipo, nome, regiao, lado, certeza, v, repouso, mais in L:
        E = [{**e, 'id': f'{regiao}/{lado}:{tipo}:{nome}:{e["inicio"]}:{e["estado"]}', 'lado': lado, 'alvo': nome, 'atraso_ms': None} for e in tempo.trocas(v, fps, regiao=regiao, tipo=tipo, repouso=repouso, ciclo=ciclo, ancora=ancora)]
        achados += E
        zero = next((x for x in v if x is not None), None) if repouso is None else repouso
        sinais('estado', tipo, nome, regiao, lado, [np.nan if x is None else float(x != zero) for x in v], unidade='fora do estado de repouso', repouso=zero, confianca=certeza, motivo='estado desconhecido', achados=E, estados=list(dict.fromkeys(x for x in v if x is not None)), **mais)
    return achados


def _associa(e, nomes, m, F, curvas, giros, fps):
    """Põe na ocorrência de superfície os pesos do triângulo crítico, o que os ossos dele faziam no pico e a distância até o pico de rotação."""
    s, v, q = e.pop('_sinal'), F[e['face']], e['pico']
    soma = np.bincount(m.b[v].ravel(), np.maximum(m.w[v], 0).ravel(), len(nomes))
    soma = soma / max(soma.sum(), 1e-12)
    quem = [int(i) for i in np.argsort(-soma, kind='stable') if soma[i] > 0]
    e['pesos'] = {nomes[i]: soma[i] for i in quem}
    e.update(osso=nomes[quem[0]] if quem else None, osso_indice=quem[0] if quem else None, dominancia=soma[quem[0]] if quem else None, ossos=[], atraso_ms=None, atraso_osso=None, atraso_peso=None)
    e.update(ossos_relevantes=[nomes[i] for i in quem if soma[i] >= RELEVANTE], peso_minimo=RELEVANTE, atraso_motivo=None)
    perto = []
    for n in e['ossos_relevantes']:
        c = curvas.get(n)
        if c is None:
            continue
        e['ossos'].append(dict(osso=n, no_pico={k: x[q] for k, x in c.items()}, correlacao=_correlacao(s, c['pose_graus'])))
        for g in giros.get(n, ()):
            d = q - g['pico']
            if e['ciclo']:                                              # o pico mais perto pode estar do outro lado da emenda
                d = (d + e['quadros'] / 2) % e['quadros'] - e['quadros'] / 2
            perto.append((abs(d), -abs(g['intensidade']), d, n, g['pico']))
    if perto:
        _, _, d, n, pico = min(perto)
        e.update(atraso_ms=d * 1000 / fps, atraso_osso=n, atraso_pico_rotacao=pico, atraso_peso=e['pesos'][n])
    else:
        e['atraso_motivo'] = 'nenhum osso com peso relevante na face' if not e['ossos_relevantes'] else 'osso relevante sem curva de rotação' if not e['ossos'] else 'nenhum osso relevante tem episódio de rotação'


def _regioes(G, grupos, curvas, giros, donos, nome):
    """Um resumo por região e lado: o pior da pele no clipe e a rotação dos ossos que mandam ali."""
    r = {}
    for i, g in enumerate(G):
        s = grupos.sinal[:, 2 * i:2 * i + 2]
        if np.isfinite(s).any():
            x = r.setdefault((g['regiao'], g['lado']), [0., 0.])
            x[:] = np.maximum(x, np.nanmax(s, 0))
    saida = []
    for (regiao, lado), (ext, comp) in r.items():
        nomes = [nome[i] for i, d in donos.items() if d == (regiao, lado) and nome[i] in curvas]
        t = [np.nanmax(np.abs(c)) for n in nomes if (c := curvas[n].get('pose_torcao_graus')) is not None and np.isfinite(c).any()]
        g = max((e for n in nomes for e in giros.get(n, ())), key=lambda e: abs(e['intensidade']), default=None)
        saida.append(dict(regiao=regiao, lado=lado, extensao=ext, compressao=comp, torcao_graus=max(t, default=None), pico_rotacao=g and g['pico'], osso_rotacao=g and g['osso']))
    return saida


# ------------------------------------------------------------------ entrada
def _bracos(E, W, fps, m, vis, detalhe, funcoes):
    """`bracos.analisar` lado a lado: um esqueleto que ele não sabe ler não pode derrubar o resto da medida."""
    try:
        return bracos.analisar(E, W, fps, m=m, vis=vis, detalhe=detalhe, funcoes=funcoes)
    except (ValueError, IndexError, KeyError, np.linalg.LinAlgError) as x:
        return {lado: dict(estado='inconclusivo', motivo=f'braços não medidos: {type(x).__name__}: {str(x)[:160]}') for lado in bracos.LADOS}


def _preparar(E, m, W, fps, materiais, vis, analise):
    """Confere as entradas. -> W, a análise da superfície e a cena"""
    W, vis = np.asarray(W, float), np.asarray(vis, bool)
    n = len(W)
    if W.shape != (n, len(E), 4, 4) or not n or not np.isfinite(W).all():
        raise ValueError(f'W precisa ser (quadros, {len(E)}, 4, 4) e finita, veio {W.shape}')
    if vis.shape != (n, len(m.nomes)):
        raise ValueError(f'vis precisa ser ({n}, {len(m.nomes)}), veio {vis.shape}')
    if not np.isfinite(fps) or fps <= 0:
        raise ValueError(f'fps inválido: {fps}')
    a = analise if analise is not None else superficie.preparar(E, m, materiais)
    if len(a.F) != sum(len(f) for f in m.F) or a.V != len(m.p):
        raise ValueError('`analise` é de outra malha')
    return W, a, _Cena(E, m, W, a, vis)


def _detector(fps, ciclo, ancora):
    def episodios(sinal, regiao, lado, tipo, limiar, quem):
        """`quem` (face, osso ou cadeia) entra no id: a mesma região tem vários pedaços começando no mesmo quadro."""
        x = LIMIARES[limiar]
        L = tempo.episodios(sinal, fps, regiao=regiao, tipo=tipo, entrada=x['entrada'], saida=x['saida'], ciclo=ciclo, ancora=ancora)
        L = [{**e, 'id': f'{regiao}/{lado}:{tipo}:{quem}:{e["inicio"]}:{"+" if e["direcao"] > 0 else "-"}', 'lado': lado, 'unidade': x['unidade'], 'atraso_ms': None} for e in L]
        if limiar != 'superficie' and L and abs(meio := float(np.nanmedian(sinal))) >= x['entrada']:       # fora do repouso quase sempre: o que muda está em volta da mediana
            S = tempo.episodios(sinal - meio, fps, regiao=regiao, tipo=tipo, entrada=x['entrada'], saida=x['saida'], ciclo=ciclo, ancora=ancora)
            for e in L:
                e['surtos'] = [{k: y[k] for k in SURTO} for y in S if any(de <= y['pico'] <= ate for de, ate in e['trechos'])]
        return L
    return episodios


def detalhar_faces(E, m, W, fps, materiais, vis, faces, *, ciclo=False, ancora=None, analise=None):
    """A curva inteira e TODOS os episódios de cada face pedida, sozinha, sem passar por foco. As entradas são as de `medir`, e o detector e os limiares também.

    A ocorrência de um foco é a envoltória do pior triângulo em cada quadro: começo, fim e pico de uma face dentro dele podem ser outros. É aqui que se conferem, sob demanda e sem guardar nada.
    faces: índices em concatenate(m.F). -> {quadros, fps, ciclo, limiares, faces: [dict(face, regiao, lado, ilha, submalha, osso, pesos, estado, motivo, quadros_medidos, episodios, curvas)]}
    curvas: extensao e compressao (com sinal, as do detector), s1, s2, area, anisotropia, angulo, u, v, direcao1, direcao2, None onde a face não aparece ou não tem número; `visivel` e `colapsado` dizem qual dos dois."""
    W, a, cena = _preparar(E, m, W, fps, materiais, vis, analise)
    pedidas = np.asarray(faces)
    if pedidas.ndim != 1 or not len(pedidas) or pedidas.dtype.kind not in 'iu' or pedidas.min() < 0 or pedidas.max() >= len(a.F):
        raise ValueError(f'faces: uma lista de inteiros de 0 a {len(a.F) - 1}')
    f, n, nf, episodios = np.array(list(dict.fromkeys(pedidas.tolist()))), len(W), len(a.F), _detector(fps, ciclo, ancora)
    campos = ('s1', 's2', 'area', 'anisotropia', 'angulo', 'u', 'v', 'direcao1', 'direcao2')
    C = {k: np.full((n, len(f)), np.nan) for k in ('extensao', 'compressao', *campos)}
    visivel, colapsado = np.zeros((n, len(f)), bool), np.zeros((n, len(f)), bool)
    for q, r, z, _, ver, caiu, _ in cena.quadros(range(n)):
        visivel[q], colapsado[q] = ver[f], caiu[f]
        for k, x, sinal in (('extensao', z[f], 1), ('compressao', z[f + nf], -1)):
            C[k][q] = np.where(np.isfinite(x), sinal * np.maximum(x, 0), np.nan)
        for k in campos:
            C[k][q] = np.where(ver[f], r[k][f], np.nan)
    nomes, saida = tempo.nomes(E), []
    dono = {int(i): g for g in a.grupos for i in np.intersect1d(g['indices'], f)}
    for j, i in enumerate(map(int, f)):
        g, medida = dono.get(i, {}), np.isfinite(C['extensao'][:, j])
        onde = g.get('regiao', superficie.FORA), g.get('lado', 'centro')
        w = np.bincount(m.b[a.F[i]].ravel(), np.maximum(m.w[a.F[i]], 0).ravel(), len(E))
        w = w / max(w.sum(), 1e-12)
        L = [e for tipo in ('extensao', 'compressao') for e in episodios(C[tipo][:, j], *onde, tipo, 'superficie', f'face{i}')]
        for e in L:
            e.update(face=i, **{k: C[k][e['pico'], j] for k in campos})
        estado = 'medido' if medida.any() else 'oculto' if not visivel[:, j].any() else 'inconclusivo'
        motivo = None if estado == 'medido' else 'escondida o clipe todo' if estado == 'oculto' else 'abaixo da precisão ou degenerada no repouso' if cena.imprecisa[i] else 'colapsada em todos os quadros em que aparece'
        saida.append(dict(face=i, regiao=onde[0], lado=onde[1], ilha=g.get('ilha'), submalha=m.nomes[cena.sub[a.F[i, 0]]], osso=nomes[int(w.argmax())] if w.any() else None, pesos={nomes[k]: w[k] for k in np.argsort(-w, kind='stable') if w[k] > 0},
                          estado=estado, motivo=motivo, quadros_medidos=int(medida.sum()), episodios=L, curvas={k: v[:, j] for k, v in C.items()} | dict(visivel=visivel[:, j], colapsado=colapsado[:, j])))
    return _json(dict(quadros=n, fps=fps, ciclo=bool(ciclo), limiares=LIMIARES['superficie'], faces=saida))


def medir(E, m, W, fps, materiais, vis, *, ciclo=False, ancora=None, detalhe=False, analise=None, funcoes=None, estados=None):
    """Tudo o que deforma, gira, estica e troca num clipe, em qualquer esqueleto. Não lê nem grava arquivo, então serve igual a projeto e a acervo.

    E, m: Esqueleto e Malha do repouso. W: (quadros, ossos, 4, 4) globais internas. fps: o ritmo em que o clipe toca. materiais: {submalha: dict(material, textura, tamanho)}.
    vis: (quadros, submalhas) booleana. ciclo: o último quadro repete o primeiro. ancora: dict(ms, origem) de onde o tempo conta.
    analise: o `superficie.preparar(E, m, materiais)` já feito desta mesma malha, para não repetir a cada clipe. funcoes: {lado: função da mão}, para `bracos`.
    estados: {nome: dict(valores=[um por quadro, None se não se sabe], tipo='material', repouso, regiao, lado, confianca)}, trocas que só quem chama conhece.
    -> dict(ocorrencias, episodios, sinais, cobertura, regioes, bracos, sequencias) e, com `detalhe`, curvas. O formato está no começo do módulo."""
    W, a, cena = _preparar(E, m, W, fps, materiais, vis, analise)
    n, vis, lacunas, sinais, episodios = len(W), cena.vis, [], _Sinais(), _detector(fps, ciclo, ancora)
    donos, certeza = _donos(E, m, a, [g for g in a.grupos if len(g['indices'])])
    rig = _Rig(E, cena, donos, certeza)
    grossura = _Grossura(E, m, a.F, W, rig.eixo)
    pele, G, grupos, focos, conta, cobertura = _superficie(cena, n, episodios, ciclo, grossura)
    _da_pele(sinais, cena, G, grupos, conta, pele)
    ossos, rotacao, outros = _ossos(E, W, fps, rig, grossura, episodios, sinais, lacunas.append)
    cadeias, alonga = _membros(E, W, rig, donos, episodios, sinais, lacunas.append)
    somas, mais, resto = _cadeias(E, W, fps, rig, episodios, partial(tempo.residual, ciclo=ciclo, ancora=ancora), sinais, bool(cadeias))
    cadeias, alonga = cadeias | somas, alonga + mais
    outros += resto + _estados(rig, cena, G, ciclo, ancora, fps, estados, sinais)
    giros = {}
    for e in rotacao:
        if e['tipo'] == 'rotacao':
            giros.setdefault(e['osso'], []).append(e)
    for e in pele:
        _associa(e, rig.nomes, m, a.F, ossos, giros, fps)
    ordem = lambda L: sorted(L, key=lambda e: (-abs(e['intensidade']), e['inicio']))
    cobertura.update(quadros=n, fps=fps, ciclo=bool(ciclo), ancora=ancora, limiares=LIMIARES, limites=LIMITES, lacunas=lacunas, malha=a.resumo, parametros=sinais.parametros(),
                     ossos=dict(total=len(E), com_pele=int(rig.pele.sum()), so_seguram=len(rig.usa) - int(rig.pele.sum()), sem_pele_abaixo=[rig.nomes[i] for i in range(len(E)) if i not in set(rig.usa)],
                                ocultos_o_clipe_todo=[rig.nomes[i] for i in rig.usa if not rig.aparece[:, i].any()]))
    r = dict(ocorrencias=ordem(pele) + ordem(alonga) + ordem(rotacao), episodios=sorted(outros, key=lambda e: (e['tipo'], -abs(e['intensidade']), e['inicio'])), sinais=sinais.lista, cobertura=cobertura,
             regioes=_regioes(G, grupos, ossos, giros, donos, rig.nomes))
    r['bracos'] = _bracos(E, W, fps, m, vis, detalhe, funcoes)
    r['sequencias'] = tempo.ligar(alonga) + tempo.ligar([e for e in outros if e['tipo'] in ('comprimento', 'soma', 'corda', 'escala_local', 'espessura')])
    if detalhe:
        dono = lambda g: {k: g.get(k) for k in ('regiao', 'lado', 'ilha', 'submalha', 'osso')}
        r['curvas'] = dict(
            superficie=[dono(g) | dict(tipo=t, valores=grupos.sinal[:, 2 * i + d] * (1 - 2 * d))
                        for i, g in enumerate(G) for d, t in enumerate(('extensao', 'compressao')) if np.isfinite(grupos.sinal[:, 2 * i + d]).any()],
            focos=[dono(G[f.pop('grupo')]) | f | {k: f[k] * (-1 if f['tipo'] == 'compressao' else 1) for k in ('valores', 'bruto')} for f in focos],
            ossos=ossos, cadeias=cadeias, sinais=sinais.curvas, bracos={lado: d.pop('curvas', None) for lado, d in r['bracos'].items()})
    return _json(r)
