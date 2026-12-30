"""Medidas de um efeito em imagens prontas. Conta pura: entram arrays, sai um dict que vira JSON. Não lê arquivo nem desenha.

  sete(ts, I, chao, px)          as réguas de `./f vfx NOME --medir`, calibradas em `regua_impacto.json`: a conta não pode mudar sem refazer a régua
  localizar(visto, esperado)     onde a área vista e a esperada divergem, por componente e por contorno. Precisa do OpenCV 4.10 ou mais novo: sem ele sai `inconclusivo`

`localizar` dá região da imagem, não contato nem profundidade em 3D. Nenhum número daqui aprova: quem julga olha a imagem.
"""
import numpy as np

LISTADOS = 12                                                           # componentes descritos um a um; os outros saem somados em `resto`
ALINHA = .7                                                             # área comum depois de alinhar os centros: abaixo disto a forma mudou, e não só o lugar
SETE = ('massa', 'risco', 'muda', 'escuro', 'pico', 'cai', 'area')


# ------------------------------------------------------------------ máscaras
def erode(m, r):
    c = np.pad(m, r).astype(np.int32).cumsum(0).cumsum(1)
    c = np.pad(c, ((1, 0), (1, 0)))
    k = 2 * r + 1
    return (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) == k * k


def _soma(x, r):
    """Soma num quadrado de lado 2r+1 em volta de cada pixel."""
    c = np.pad(np.pad(np.asarray(x, float), r).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    k = 2 * r + 1
    return c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]


def engorda(m, r=1):
    return _soma(m, r) > .5


def _centro(m):
    y, x = np.nonzero(m)
    return np.array([x.mean() + .5, y.mean() + .5]) if len(x) else None


# ------------------------------------------------------------------ geometria no plano comum
def _falta_sobra(v, E, enfeite, ve):
    """-> (o visto que conta, o esperado que não aparece, o visto fora do esperado). Enfeite em cima da forma não é buraco nela."""
    s = v & ~enfeite & ve
    return s, E & ~s & ~(enfeite & v), s & ~E


# ------------------------------------------------------------------ onde, na imagem (OpenCV)
LIMITE_DA_TELA = 'região da imagem 2D no quadro dito: sobrepor na tela não é tocar nem estar na frente em 3D. Localiza para quem julga olhar, não aprova'


def _opencv():
    try:
        import cv2
    except ImportError:
        return None
    return cv2


def _tela(estado='medido', motivo=None, *, janela=None, origem='', **mais):
    cv2 = _opencv()
    if cv2 is None:
        estado, motivo = 'inconclusivo', 'OpenCV não instalado: as divergências não foram localizadas'
    return dict(estado=estado, motivo=motivo, metodo=f'OpenCV {cv2.__version__}: connectedComponentsWithStats e findContours' if cv2 else None, origem=origem, janela_ms=janela and [float(x) for x in janela], limite=LIMITE_DA_TELA) | mais


def _u8(m):
    return np.ascontiguousarray(m, np.uint8)


def _componentes(m, corpo=None, firme=None):
    """Os pedaços de `m`, do maior ao menor: caixa (coluna, linha, largura, altura), centro e o que cada um cobre de cada parte. Nenhum some: do 13º em diante vão somados em `resto`.

    corpo: {parte: máscara} do mesmo quadro. firme: a mesma região com o corte mais duro; o pedaço que não chega a ela é só de borda."""
    n, rotulos, dados, centros = _opencv().connectedComponentsWithStats(_u8(m), connectivity=8)
    ordem = sorted(range(1, n), key=lambda i: (-int(dados[i, 4]), i))
    L = []
    for i in ordem[:LISTADOS]:
        x, y, w, h, area = map(int, dados[i])
        aqui = rotulos[y:y + h, x:x + w] == i
        z = dict(area_px=area, caixa_px=[x, y, w, h], centro_px=[float(centros[i][0]) + .5, float(centros[i][1]) + .5])
        if firme is not None:
            z['firme'] = bool((aqui & firme[y:y + h, x:x + w]).any())
        if corpo:
            comum = {k: int((aqui & c[y:y + h, x:x + w]).sum()) for k, c in corpo.items()}
            z['sobre'] = {k: dict(fracao_do_componente=v / area, fracao_da_parte=v / int(corpo[k].sum())) for k, v in comum.items() if v}
        L.append(z)
    fora = [int(dados[i, 4]) for i in ordem[LISTADOS:]]
    return dict(area_px=int(np.count_nonzero(m)), quantos=n - 1, componentes=L, resto=dict(quantos=len(fora), area_px=sum(fora)))


def _desloca(a, b):
    """De `a` para `b`, (coluna, linha) em pixels, linha para baixo. Só sai 'medido' se alinhar os centros faz as duas formas coincidirem; senão o que mudou foi a forma, ou o quadro cortou uma delas."""
    r = dict(valor_px=None, unidade='px (coluna, linha)', estado='inconclusivo', iou=None, iou_alinhado=None)
    if not a.any() or not b.any():
        return r | dict(estado='ausente', motivo='um dos lados está vazio')
    d = _centro(b) - _centro(a)
    h, w = a.shape
    movida = _opencv().warpAffine(_u8(a), np.float32([[1, 0, round(d[0])], [0, 1, round(d[1])]]), (w, h), flags=_opencv().INTER_NEAREST) > 0
    iou = lambda x: float((x & b).sum() / (x | b).sum())
    r.update(iou=iou(a), iou_alinhado=iou(movida))
    if any(m[[0, -1]].any() or m[:, [0, -1]].any() for m in (a, b)):
        return r | dict(motivo='uma das formas encosta na moldura: o centro dela não é conhecido')
    if r['iou_alinhado'] < ALINHA:
        return r | dict(motivo=f'mesmo alinhadas só coincidem {r["iou_alinhado"]:.0%}: a forma mudou, e a distância entre centros não é deslocamento')
    return r | dict(valor_px=[float(d[0]), float(d[1])], estado='medido', incerteza_px=.5, motivo=None)


def deslocamentos(a, b):
    """O conjunto e, havendo mais de um pedaço, cada par de componentes que se escolhem mutuamente. O que fica sem par é contado, não descartado."""
    r = dict(conjunto=_desloca(a, b), pares=[], sem_par=dict(a=0, b=0))
    cv2 = _opencv()
    (na, ra, da, ca), (nb, rb, db, cb) = (cv2.connectedComponentsWithStats(_u8(m), connectivity=8) for m in (a, b))
    r['quantos'] = dict(a=na - 1, b=nb - 1)
    if min(na, nb) < 2 or max(na, nb) < 3:
        return r | dict(sem_par=dict(a=(na - 1) * (nb < 2), b=(nb - 1) * (na < 2)))
    maiores = lambda d: 1 + np.argsort(-d[1:, 4], kind='stable')[:LISTADOS]
    A, B = maiores(da), maiores(db)
    lado = lambda d, i: np.sqrt(d[i, 4].astype(float))
    custo = np.hypot(*(ca[A][:, None] - cb[B][None]).transpose(2, 0, 1)) + np.abs(lado(da, A)[:, None] - lado(db, B)[None])
    for i, j in enumerate(custo.argmin(1)):
        if custo[:, j].argmin() == i and .5 <= da[A[i], 4] / db[B[j], 4] <= 2:
            r['pares'].append(dict(de_px=[float(v) + .5 for v in ca[A[i]]], para_px=[float(v) + .5 for v in cb[B[j]]]) | _desloca(ra == A[i], rb == B[j]))
    return r | dict(sem_par=dict(a=na - 1 - len(r['pares']), b=nb - 1 - len(r['pares'])))


def _normais(m, pontos):
    """Para onde é fora de `m` em cada ponto (linha, coluna). Linha de um pixel tem os dois lados: fica (0, 0)."""
    cv2 = _opencv()
    f = cv2.GaussianBlur(m.astype(np.float32), (3, 3), 0, borderType=cv2.BORDER_REPLICATE)
    g = -np.stack([cv2.Sobel(f, cv2.CV_32F, dx, 1 - dx, ksize=3, borderType=cv2.BORDER_REPLICATE)[tuple(pontos.T)] for dx in (0, 1)], 1)
    n = np.linalg.norm(g, axis=1, keepdims=True)
    return np.where(n > .05, g / np.maximum(n, 1e-9), 0)


def contornos(visto, esperado, visivel=None):
    """Cada contorno da área esperada, o de fora e os de dentro (o buraco de um anel), contra a borda vista que olha para o mesmo lado. Num anel fino a borda de fora não passa pela de dentro.

    `contornado`: parte do contorno com borda vista a até `tolerancia_px`. `desvio_px`: mediana ao longo da normal, positivo = a borda vista está para fora da área do golpe. `falhas`: os arcos sem borda, com o ângulo a partir do centro da forma (0 = direita, 90 = cima da imagem)."""
    cv2 = _opencv()
    ve = np.ones(esperado.shape, bool) if visivel is None else visivel
    dentro, meio, raio = erode(ve, 1), _centro(esperado), np.sqrt(esperado.sum() / np.pi)
    tolera, alcance = max(1.5, .05 * raio), max(3., .5 * raio)
    V = np.argwhere(visto & ~erode(visto, 1) & dentro)
    nv = _normais(visto, V)
    r = []
    linhas, arvore = cv2.findContours(_u8(esperado), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)[-2:]
    for linha, (_, _, _, pai) in zip(linhas, arvore[0] if arvore is not None else ()):
        todos = np.unique(linha.reshape(-1, 2)[:, ::-1], axis=0)
        P = todos[dentro[tuple(todos.T)]]
        x = dict(tipo='externo' if pai < 0 else 'interno', pontos=len(todos), fora_da_imagem=1 - len(P) / len(todos), tolerancia_px=float(tolera), contornado=None, desvio_px=None, incerteza_px=None, estado='ausente', motivo='contorno fora da imagem', falhas=None)
        r.append(x)
        if not len(P):
            continue
        perto, desvio, ne = np.full(len(P), np.inf), np.full(len(P), np.nan), _normais(esperado, P)
        for i in range(0, len(P) if len(V) else 0, 256):                # em lotes: a borda franjada tem milhares de pontos
            v = V[None] - P[i:i + 256, None]
            n = ne[i:i + 256]
            lado = n @ nv.T
            d = np.where((lado > .5) | ~nv.any(1)[None] | ~n.any(1)[:, None], np.hypot(v[..., 0], v[..., 1]), np.inf)
            j = d.argmin(1)
            k = np.arange(len(j))
            perto[i:i + 256], desvio[i:i + 256] = d[k, j], (v[k, j] * n).sum(1)
        tem, falta = perto <= alcance, np.zeros(esperado.shape, bool)
        falta[tuple(P[perto > tolera].T)] = True
        falhas = _componentes(falta)
        for z in falhas['componentes']:
            dx, dy = np.array(z['centro_px']) - meio
            z['angulo'] = float(np.degrees(np.arctan2(-dy, dx)) % 360)
            z['fracao_do_contorno'] = z['area_px'] / len(P)
        x.update(contornado=float((perto <= tolera).mean()), estado='medido', falhas=falhas, motivo=None if tem.mean() >= .5 else f'desvio sem número: menos da metade do contorno tem borda vista a até {alcance:.1f} px')
        if tem.mean() >= .5:
            x.update(desvio_px=float(np.median(desvio[tem])), incerteza_px=1.)
        if len(P) < len(todos):
            x['motivo'] = '; '.join(filter(None, (x['motivo'], f'{1 - len(P) / len(todos):.0%} do contorno fora da imagem: não medido')))
    return r


def _partes(corpo):
    """-> ({parte: máscara} com a união delas em `personagem`, lacunas)"""
    cheias = {k: np.asarray(x, bool) for k, x in (corpo or {}).items() if np.any(x)}
    lacunas = [f'{k}: fora da imagem neste quadro' for k in (corpo or {}) if k not in cheias] if corpo else ['sem máscara de corpo: a sobreposição com o personagem não foi medida']
    return cheias | (dict(personagem=np.logical_or.reduce(list(cheias.values()))) if cheias else {}), lacunas


def localizar(visto, esperado, decoracao=None, visivel=None, corpo=None, janela=None, espaco='imagem'):
    """Onde estão a `omissao`, o `excedente`, o `desloca` e a borda que `geometria` mede, com as mesmas máscaras. espaco: 'imagem', ou 'plano do golpe' quando elas passaram por `retificar`: ali o corpo não cabe, porque tem altura."""
    visto, esperado = np.asarray(visto, bool), np.asarray(esperado, bool)
    if visto.shape != esperado.shape or visto.ndim != 2:
        raise ValueError(f'localizar: máscaras do mesmo plano, vieram {visto.shape} e {esperado.shape}')
    r = _tela(origem=f'máscaras vista e esperada, {espaco}', janela=janela, espaco=espaco, lacunas=[])
    if r['estado'] != 'medido':
        return r
    ve = np.ones(visto.shape, bool) if visivel is None else np.asarray(visivel, bool)
    E, enfeite = esperado & ve, np.zeros_like(visto) if decoracao is None else np.asarray(decoracao, bool) & ve
    if not E.any():
        return r | dict(estado='ausente', motivo='forma esperada vazia ou fora da imagem')
    no_plano = espaco != 'imagem'
    partes, r['lacunas'] = ({}, ['corpo não projetado: ele tem altura, e o plano do golpe só vale para o que está deitado nele']) if no_plano else _partes(corpo)
    if not ve[esperado].all():
        r['lacunas'].append(f'{1 - ve[esperado].mean():.0%} da área esperada está fora da imagem: nada se diz dela')
    s, falta, sobra = _falta_sobra(visto, E, enfeite, ve)
    r['divergencias'] = dict(falta=_componentes(falta, partes, _falta_sobra(engorda(visto), E, enfeite, ve)[1]), sobra=_componentes(sobra, partes, _falta_sobra(erode(visto, 1), E, enfeite, ve)[2]))
    return r | dict(contornos=contornos(s, esperado, ve), deslocamento=deslocamentos(E, s))


# ------------------------------------------------------------------ as réguas
def sete(ts, I, chao, px):
    """As sete réguas de `regua_vfx`: {medida: valor} ou None se quase nada aparece. ts em segundos. A régua da Riot foi feita com esta conta."""
    chao = np.asarray(chao, float)
    fundo = (lambda k: chao[k]) if chao.ndim == 4 else (lambda k: chao)
    D = [np.abs(i - fundo(k)).max(-1) for k, i in enumerate(I)]
    A = np.array([(d > .09).mean() for d in D])
    if len(A) < 4 or A.max() < .006:
        return None
    vivos = np.flatnonzero(A > .4 * A.max())
    r = max(1, round(.035 * np.sqrt(A.max()) * px))                      # proporcional ao tamanho do efeito: não depende da ampliação
    massa, risco, escuro = [], [], []
    for k in vivos:
        m = D[k] > .09
        massa.append(erode(m, r).sum() / m.sum())
        L = I[k].mean(-1)
        g = np.abs(np.diff(L, axis=0))[:, 1:] + np.abs(np.diff(L, axis=1))[1:]
        risco.append(g[m[1:, 1:]].mean())
        escuro.append((L < fundo(k).mean(-1) - .06)[m].mean())
    dt = float(np.median(np.diff(ts)))
    muda = [np.abs(I[k + 1] - I[k]).max(-1).sum() / max(1, (np.maximum(D[k], D[k + 1])).sum()) / (dt * 30) for k in vivos if k + 1 < len(I)]
    return dict(massa=float(np.mean(massa)), risco=float(np.mean(risco)), muda=float(np.median(muda)) if muda else 0., escuro=float(np.mean(escuro)),
                pico=float(ts[A.argmax()] / ts[-1]), cai=float(np.interp(.6 * ts[-1], ts, A) / A.max()), area=float(A.max()))
