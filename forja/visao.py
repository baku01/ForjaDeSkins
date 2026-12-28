"""Medidas 2D da imagem desenhada, com OpenCV: silhueta, pintura, contorno e fluxo óptico. Não abre jogo nem projeto e não grava nada.

  quadro(rgba)                       {chave: número ou None} de uma imagem RGBA de 8 bits (matriz ou PIL)
  contornos(rgba)                    contornos externos simplificados, em fração da imagem
  ler(rgba, regiao)                  o que sobra de um quadro para `clipe`: a imagem pode ser solta em seguida
  clipe(lidos, quadros, total, fps)  -> (métricas no formato do visor, avisos)
  falta()                            por que não dá para medir, ou None

O que estes números não dizem:
- São da projeção, não do corpo. Só se comparam na mesma vista, com os mesmos px e o mesmo enquadramento; área e nitidez mudam com o zoom.
- Silhueta não tem profundidade: braço na frente do tronco some do contorno, e solidez ou simetria mudam só por isso.
- Pintura é a cor crua da textura no desenho da Forja, sem luz, material nem efeito do jogo. Fundo e uma faixa junto à borda ficam de fora.
- Fluxo é estimado pela imagem: superfície lisa, oclusão e passo grande entre quadros o enganam. O que não volta ao lugar na ida e volta é descartado.
  O descontado é só a translação comum. Giro ou zoom da câmera sobram no residual, e translação do corpo inteiro não se distingue da câmera.
- Nada aqui aprova uma skin: são indícios para olhar a imagem.
"""
import math

import numpy as np

try:
    import cv2
except ImportError:
    cv2 = None
else:
    cv2.setNumThreads(1)                                                # quem chama já divide os quadros
    if hasattr(cv2, 'ocl'):
        cv2.ocl.setUseOpenCL(False)

ALFA = 128                          # daqui para cima o pixel é figura
BORDA = 3                           # px tirados da pintura junto à silhueta; maior que o raio dos filtros, então o fundo não entra na conta
MINIMO = 64                         # px de pintura ou de fluxo para o número valer
FORTE = 6.                          # degrau de luminância, em % por px, que conta como borda da pintura
LADO = 220                          # px do lado da cópia usada no fluxo
CONFIA = .3                         # fração da figura que precisa voltar ao lugar na ida e volta
LINHAS, PONTOS = 8, 160             # contornos e pontos por imagem
GRUPO = 'Visão 2D'
METODO = f'OpenCV, alfa ≥ {ALFA}, pintura a mais de {BORDA} px da borda, fluxo DIS de ida e volta a {LADO} px'
REGIOES = {0: ('cabeca', 'cabeça'), 1: ('tronco', 'tronco'), 2: ('bracos', 'braços'), 3: ('pernas', 'pernas'), 4: ('arma', 'arma'), 5: ('solta', 'peças soltas')}      # as de `cor.regioes`
# chave de quadro() -> nome, unidade, o que é
MEDIDAS = dict(
    area=('Área projetada', '% da imagem', 'Pixels da figura sobre a imagem inteira. Depende do enquadramento.'),
    centro_x=('Centro horizontal', 'fração da imagem', 'Centro da área, da esquerda para a direita.'),
    centro_y=('Centro vertical', 'fração da imagem', 'Centro da área, de cima para baixo.'),
    largura=('Largura da silhueta', 'fração da imagem', 'Caixa da figura.'),
    altura=('Altura da silhueta', 'fração da imagem', 'Caixa da figura.'),
    simetria=('Simetria da silhueta', '0 a 1', 'Sobreposição com o próprio espelho no eixo vertical do centro. 1 é simétrica.'),
    solidez=('Solidez da silhueta', '0 a 1', 'Área sobre a do casco convexo. Cai com membros abertos e vãos.'),
    fragmentos=('Pedaços da silhueta', 'contagem', 'Partes separadas na imagem, sem as menores que 0,05% da figura.'),
    fragmentos_area=('Área fora do pedaço maior', '% da figura', 'Quanto da figura está solto do pedaço principal.'),
    contorno=('Recorte do contorno', 'razão', 'Perímetro externo sobre o do círculo de mesma área. Cresce com pontas e reentrâncias.'),
    luminancia=('Luminância da pintura', '%', 'Média da pintura, sem fundo nem borda.'),
    contraste=('Contraste da pintura', '% de luminância', 'Desvio padrão da luminância da pintura.'),
    nitidez=('Nitidez da pintura', '% de luminância', 'Desvio padrão do laplaciano: detalhe de um pixel. Depende do zoom.'),
    bordas=('Bordas na pintura', '% da pintura', f'Pixels com degrau acima de {FORTE:g}% de luminância por px.'))


def falta():
    if cv2 is None:
        return 'OpenCV não está instalado na .venv'
    v = tuple(int(x) for x in cv2.__version__.split('.')[:2])
    return None if (4, 10) <= v < (6, 0) else f'OpenCV {cv2.__version__} fora da faixa aceita, de 4.10 a 5'


def _rgba(x):
    x = np.asarray(x)
    if x.ndim != 3 or x.shape[2] != 4 or x.dtype != np.uint8 or not x.size:
        raise ValueError(f'a imagem precisa ser RGBA de 8 bits, e veio {x.shape} {x.dtype}')
    return x


def _mascara(x):
    return (x[..., 3] >= ALFA).astype(np.uint8)


def _externos(m):
    return cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[-2]


def quadro(rgba):
    """Medidas de uma imagem, nas unidades de MEDIDAS. Figura vazia: área e pedaços 0, o resto None. Sem OpenCV, tudo None."""
    x, r = _rgba(rgba), dict.fromkeys(MEDIDAS)
    if falta():
        return r
    m = _mascara(x)
    alt, larg = m.shape
    n = int(m.sum())
    r |= dict(area=100 * n / m.size, fragmentos=0)
    if not n:
        return r
    M, C = cv2.moments(m, True), _externos(m)
    cx, cy = M['m10'] / n, M['m01'] / n
    x0, y0, l, a = cv2.boundingRect(m)
    esp = cv2.warpAffine(m, np.float64([[-1, 0, round(2 * cx)], [0, 1, 0]]), (larg, alt), flags=cv2.INTER_NEAREST)
    comum = int((m & esp).sum())
    casco = cv2.convexHull(np.concatenate([c + d for c in C for d in np.int32([[[0, 0]], [[1, 0]], [[0, 1]], [[1, 1]]])]))      # cantos dos pixels, não centros
    P = cv2.connectedComponentsWithStats(m, connectivity=8)[2][1:, cv2.CC_STAT_AREA]
    r |= dict(centro_x=(cx + .5) / larg, centro_y=(cy + .5) / alt, largura=l / larg, altura=a / alt, simetria=comum / (2 * n - comum), solidez=n / cv2.contourArea(casco),
              fragmentos=int((P >= max(4, 5e-4 * n)).sum()) or 1, fragmentos_area=100 * (1 - P.max() / n), contorno=sum(cv2.arcLength(c, True) for c in C) / (2 * math.sqrt(math.pi * n)))
    dentro = cv2.erode(m, np.ones((2 * BORDA + 1,) * 2, np.uint8), borderType=cv2.BORDER_CONSTANT, borderValue=0) > 0
    if dentro.sum() >= MINIMO:
        L = cv2.cvtColor(x[..., :3].copy(), cv2.COLOR_RGB2GRAY).astype(np.float32) * (100 / 255)
        g = cv2.magnitude(cv2.Sobel(L, cv2.CV_32F, 1, 0) / 8, cv2.Sobel(L, cv2.CV_32F, 0, 1) / 8)
        r |= dict(luminancia=L[dentro].mean(), contraste=L[dentro].std(), nitidez=cv2.Laplacian(L, cv2.CV_32F)[dentro].std(), bordas=100 * (g[dentro] > FORTE).mean())
    return {k: v if v is None or isinstance(v, int) else round(float(v), 4) for k, v in r.items()}


def contornos(rgba):
    """[[[x, y], ...], ...]: contornos externos, do maior para o menor, de 0 a 1 e com o primeiro ponto repetido no fim. No máximo LINHAS linhas e PONTOS pontos; vão interno não entra."""
    x = _rgba(rgba)
    if falta():
        return []
    m = _mascara(x)
    C = sorted((c for c in _externos(m) if len(c) > 2), key=cv2.contourArea, reverse=True)[:LINHAS]
    folga = max(m.shape) * .002
    while True:
        S = [s for c in C if len(s := cv2.approxPolyDP(c, folga, True)[:, 0]) > 2]
        if sum(len(s) + 1 for s in S) <= PONTOS:
            break
        folga *= 1.3
    t = np.array(m.shape[::-1], float)
    return [[[round(float(a), 4), round(float(b), 4)] for a, b in (np.r_[s, s[:1]] + .5) / t] for s in S]


def ler(rgba, regiao=None):
    """`regiao`: matriz do lado da imagem com o código de REGIOES do que está à frente em cada pixel, 255 no fundo. -> dict pequeno, sem a imagem; None sem OpenCV."""
    if falta():
        return None
    x = _rgba(rgba)
    m, e = _mascara(x), min(1., LADO / max(x.shape[:2]))
    t = max(1, round(x.shape[1] * e)), max(1, round(x.shape[0] * e))
    a = x[..., 3:].astype(np.float32) / 255
    cinza = cv2.cvtColor(np.uint8(x[..., :3] * a + 128 * (1 - a) + .5), cv2.COLOR_RGB2GRAY)
    menor = lambda y, modo: cv2.resize(y, t, interpolation=modo)
    return dict(medidas=quadro(x), contornos=contornos(x), cinza=menor(cinza, cv2.INTER_AREA), mascara=menor(m, cv2.INTER_NEAREST) > 0,
                regiao=None if regiao is None else menor(np.asarray(regiao, np.uint8), cv2.INTER_NEAREST))


def _fluxo(dis, A, B, dt, tamanho):
    """O que andou de A para B. Velocidades em tamanhos por segundo. -> {chave: número}, só o que valeu"""
    ma, mb = A['mascara'], B['mascara']
    if not ma.any() or not mb.any() or not dt > 0 or not tamanho > 0:
        return {}
    ida, volta = dis.calc(A['cinza'], B['cinza'], None), dis.calc(B['cinza'], A['cinza'], None)
    alt, larg = ma.shape
    X, Y = np.meshgrid(np.arange(larg, dtype=np.float32), np.arange(alt, dtype=np.float32))
    X, Y = X + ida[..., 0], Y + ida[..., 1]
    leva = lambda y: cv2.remap(y, X, Y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    erro = np.linalg.norm(ida + leva(volta), axis=-1)
    bom = ma & (leva(mb.astype(np.float32)) > .5) & (erro < np.maximum(1, .1 * np.linalg.norm(ida, axis=-1)))
    r = dict(confianca=100 * bom.sum() / ma.sum())
    if bom.sum() < MINIMO or bom.sum() < CONFIA * ma.sum():
        return r
    k = 1 / (dt * tamanho)
    todo = np.median(ida[bom], axis=0)
    resto = np.linalg.norm(ida - todo, axis=-1) * k
    r |= dict(movimento=np.linalg.norm(ida[bom], axis=-1).mean() * k, global_x=todo[0] * k, global_y=todo[1] * k, residual=resto[bom].mean())
    if A['regiao'] is not None:
        for c, (chave, _) in REGIOES.items():
            de = ma & (A['regiao'] == c)
            if (n := (de & bom).sum()) >= MINIMO / 2 and n >= CONFIA * de.sum():
                r['residual:' + chave] = resto[de & bom].mean()
    return r


_S = 'tamanhos/s'
_NOTA = ' Do quadro desenhado anterior a este. Tamanho é a raiz da área mediana da figura no clipe.'
FLUXO = dict(movimento=('Movimento na imagem', _S, 'Velocidade média da figura pelo fluxo óptico.' + _NOTA),
             global_x=('Deslocamento comum horizontal', _S, 'Mediana do fluxo, positiva para a direita. A câmera que segue o corpo já tirou o percurso.' + _NOTA),
             global_y=('Deslocamento comum vertical', _S, 'Mediana do fluxo, positiva para baixo.' + _NOTA),
             residual=('Movimento próprio', _S, 'Média do que sobra do fluxo sem o deslocamento comum: membros e deformação.' + _NOTA),
             confianca=('Fluxo confirmado', '% da figura', f'Pixels que voltam ao lugar na ida e volta. Abaixo de {100 * CONFIA:g}%, o fluxo do quadro fica sem valor.'))
FLUXO |= {f'residual:{k}': (f'Movimento próprio, {n}', _S, 'O mesmo, só onde esta região está à frente na imagem.' + _NOTA) for k, n in REGIOES.values()}


def clipe(lidos, quadros, total, fps):
    """`lidos`: saída de `ler` de cada quadro desenhado, na ordem de `quadros`. -> (métricas com um valor por quadro original, avisos). Quadro não desenhado é None."""
    if motivo := falta():
        return [], [f'Visão 2D indisponível: {motivo}']
    if len(lidos) != len(quadros) or not fps > 0:
        raise ValueError('um resumo por quadro desenhado, e ritmo positivo')
    avisos, metricas = [], []

    def por(chave, nome, unidade, v, texto, **onde):
        y = [None] * total
        for q, a in zip(quadros, v):
            y[q] = None if a is None or not math.isfinite(a) else round(float(a), 4)
        if any(a is not None for a in y):
            metricas.append(dict(id='cv:' + chave, nome=nome, grupo=GRUPO, unidade=unidade, valores=y, origem='visao', metodo=METODO, descricao=texto + ' Vale para esta vista.', **onde))
    for k, (nome, unidade, texto) in MEDIDAS.items():
        por(k, nome, unidade, [x['medidas'][k] for x in lidos], texto)
    cheias = [a for x in lidos if (a := x['medidas']['area'])]
    if not cheias:
        return metricas, ['Visão 2D: nenhuma figura para medir']
    meio = float(np.median(cheias))
    por('area_relativa', 'Área contra a mediana do clipe', 'razão', [x['medidas']['area'] / meio for x in lidos], 'Área projetada sobre a mediana dos quadros desenhados. Não depende do zoom.')
    F, tamanho = [{}], math.sqrt(meio / 100 * lidos[0]['cinza'].size)
    try:
        dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
        dis.setFinestScale(1)                                           # a escala 0 custa o triplo e muda uns 8% nos membros
        F += [_fluxo(dis, a, b, (q - p) / fps, tamanho) for a, b, p, q in zip(lidos, lidos[1:], quadros, quadros[1:])]
    except (cv2.error, AttributeError) as e:
        F = [{}] * len(lidos)
        avisos.append(f'Visão 2D: fluxo óptico indisponível ({str(e)[:100]})')
    for k, (nome, unidade, texto) in FLUXO.items():
        por('fluxo:' + k, nome, unidade, [f.get(k) for f in F], texto, **(dict(regiao=k.partition(':')[2]) if ':' in k else {}))
    if ruins := sum(len(f) == 1 for f in F):
        avisos.append(f'Visão 2D: fluxo óptico sem confiança em {ruins} de {len(F) - 1} passagens, que ficam sem valor')
    if len(quadros) < total:
        avisos.append(f'Visão 2D medida nos {len(quadros)} quadros desenhados de {total}. Os outros ficam sem valor')
    return metricas, avisos
