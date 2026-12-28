"""O que se mede de um efeito em imagens, venha ele da prévia, do Blender ou do jogo gravado. Conta pura: entram arrays, sai um dict que vira JSON. Não lê arquivo nem desenha.

  c = Cena(tempo_ms, imagem, sem_efeito, mascaras, ancora, contexto)
  medir(c, janela_ms=(100, 400))                         -> {medidas: {nome: item}, ...}
  geometria(visto, esperado)                             a área desenhada contra a que o golpe acerta, as duas no mesmo plano
  comparar(a, b, variavel='cor', janela_ms=.., registro=..)     dois ensaios em que UMA coisa mudou
  localizar(visto, esperado)                             onde as duas áreas divergem, por componente e por contorno (OpenCV)
  manifesto()                                            nome, unidade, definição, incerteza e o que cada medida exige

Cada item é dict(valor, unidade, origem, janela_ms, incerteza, estado, motivo). `estado`:
  medido         tem valor
  ausente        falta a entrada que a medida exige (máscara, âncora, trajetória), ou não há efeito na janela
  inconclusivo   a entrada existe, mas não responde: o motivo diz por quê, e `limite`, quando há, é só até onde se sabe
  nao_aplicavel  a pergunta não cabe (queda de um efeito contínuo)
Só 'medido' tem número. Nenhum deles aprova: medem, e quem julga olha a imagem.

O efeito é o que muda entre os dois passes. Por isso nada aqui diz que o corpo deformou: a máscara de cada parte é a mesma com e sem efeito, e só o contraste dela muda.
`medir` e `comparar` trazem também `tela`: ONDE, em pixels, está o que as medidas contam, com quadro, janela, método, limite e lacunas. É região da imagem, não contato nem profundidade em 3D, e não entra em medida nenhuma.
Sem OpenCV (4.10 ou mais novo) só `tela` fica inconclusiva.
`sete` são as réguas de `./f vfx NOME --medir`, calibradas em `regua_impacto.json`: a conta não pode mudar sem refazer a régua.
"""
import numpy as np

VISTO = .09                                                             # diferença de cor (sRGB, maior canal) que conta como efeito: a de `cena_validacao` e `investiga.efeito`
FOLGA = .75, 1.33                                                       # o mesmo corte, mais frouxo e mais duro: quanto a medida muda entre os dois é a incerteza dela
MINIMO = .0005                                                          # parte do quadro: menos que isto não é efeito visível
RECORTE = 10.                                                           # L* que separa um contorno do que está em volta
IGUAL = 1.                                                              # L*: abaixo disto o contorno já não existia, e não há o que perder
NEUTRO = .03                                                            # croma OKLab: abaixo disto o matiz é ruído
MIUDO = .002                                                            # parte da área do efeito: pedaço menor não conta como fragmento
COMPRIDO = 1.5                                                          # comprimento sobre largura para um rastro ter direção
PERTO = .02                                                             # escalas: mais perto que isto da mão não há ângulo
PERDA = .5                                                              # parte do contraste que some para o trecho ser listado
DURO = .5                                                               # profundidade relativa que separa centro de borda
MARCOS = .9, .5, .1, .02                                                # partes do pico que marcam queda, dissipação e cauda
REGISTRO = ('fonte', 'registro', 'versao', 'hash', 'compatibilidade')   # o que docs/VALIDACAO.md pede do catálogo em toda comparação
LISTADOS = 12                                                           # componentes descritos um a um; os outros saem somados em `resto`
ALINHA = .7                                                             # área comum depois de alinhar os centros: abaixo disto a forma mudou, e não só o lugar
SETE = ('massa', 'risco', 'muda', 'escuro', 'pico', 'cai', 'area')

_CORTE = 'metade da diferença entre o corte do efeito 25% mais frouxo e 33% mais duro; máscara dada: um pixel a mais em volta'
_PASSO = 'metade dos passos vizinhos do marco'
_PLANO = 'um pixel a mais e a menos na área vista'
# nome: (família, unidade, definição, incerteza, o que exige além dos dois passes)
MEDIDAS = {
    'iou': ('geometria', 'fracao', 'área comum sobre a união, sem as decorações', _PLANO, 'esperado'),
    'iou_com_decoracao': ('geometria', 'fracao', 'a mesma, contando as decorações como área do efeito', _PLANO, 'esperado, decoracao'),
    'excedente': ('geometria', 'fracao do esperado', 'área vista fora da esperada', _PLANO, 'esperado'),
    'excedente_longe': ('geometria', 'fracao do esperado', 'a parte do excedente a mais de 10% do raio equivalente da borda esperada', _PLANO, 'esperado'),
    'omissao': ('geometria', 'fracao do esperado', 'área esperada que não aparece', _PLANO, 'esperado'),
    'omissao_centro': ('geometria', 'fracao do centro', f'omissão onde a profundidade passa de {DURO:.0%} da maior; em anel, a profundidade é a da faixa', _PLANO, 'esperado'),
    'omissao_borda': ('geometria', 'fracao da borda', 'omissão no resto da forma', _PLANO, 'esperado'),
    'vazado_preenchido': ('geometria', 'fracao do vazado', 'parte do buraco da forma esperada que o efeito cobre: 0 = anel vazado, 1 = disco', _PLANO, 'esperado com buraco'),
    'borda_desvio': ('geometria', 'raios equivalentes', 'p95 da distância entre o contorno visto e o esperado', _PLANO, 'esperado'),
    'desloca': ('geometria', 'raios equivalentes', 'distância entre os centros de massa', _PLANO, 'esperado'),
    'decoracao_area': ('geometria', 'fracao do esperado', 'área das decorações fora da forma esperada', _PLANO, 'esperado, decoracao'),
    'luz_p5': ('luz', 'Y linear 0..1', 'luminância relativa (sRGB desfeito) dos 5% mais escuros do efeito', _CORTE, ''),
    'luz_p50': ('luz', 'Y linear 0..1', 'luminância mediana do efeito', _CORTE, ''),
    'luz_p95': ('luz', 'Y linear 0..1', 'luminância dos 5% mais claros', _CORTE, ''),
    'luz_estourada': ('luz', 'fracao do efeito', 'pixels com os três canais no teto (253/255)', _CORTE, ''),
    'luz_apagada': ('luz', 'fracao do efeito', 'pixels com os três canais no chão (2/255)', _CORTE, ''),
    'contorno_dL': ('luz', 'L*', 'diferença mediana de claridade entre a borda do efeito e a faixa logo fora', _CORTE, ''),
    'contorno_recorte': ('luz', 'fracao da borda', f'parte da borda com mais de {RECORTE:g} L* de diferença', _CORTE, ''),
    'foco_dL': ('luz', 'L*', 'quanto o foco se afasta do que havia por baixo, mediana', 'máscara dada: um pixel a mais em volta', 'mascara foco'),
    'foco_sobre_secundario': ('luz', 'L*', 'foco_dL menos o mesmo do secundário: negativo = o secundário chama mais', 'máscara dada: um pixel a mais em volta', 'mascaras foco e secundario'),
    'matiz': ('paleta', 'graus OKLCH', 'média circular do matiz pesada pela croma, sem os neutros', _CORTE, ''),
    'matiz_concentracao': ('paleta', '0..1', 'resultante da média circular: 1 = uma cor só, 0 = opostas que se anulam', _CORTE, ''),
    'croma_p50': ('paleta', 'croma OKLab', 'croma mediana, neutros incluídos', _CORTE, ''),
    'croma_p90': ('paleta', 'croma OKLab', 'croma do que é vivo', _CORTE, ''),
    'neutros': ('paleta', 'fracao do efeito', f'parte com croma abaixo de {NEUTRO:g}: branco, cinza e preto', _CORTE, ''),
    'cobertura': ('forma', 'fracao do quadro', 'área do efeito', _CORTE, ''),
    'fragmentos': ('forma', 'contagem', f'pedaços separados com mais de {MIUDO:.1%} da área', _CORTE, ''),
    'fragmentacao': ('forma', 'fracao do efeito', 'área fora do maior pedaço', _CORTE, ''),
    'espessura': ('forma', 'fracao do quadro', 'duas vezes a profundidade mediana na linha do meio da forma', _CORTE, ''),
    'recorte_da_borda': ('forma', 'razao', 'perímetro sobre o do disco de mesma área: 1 = redondo e liso, alto = franjado', _CORTE, ''),
    'maciez_da_borda': ('forma', 'fracao do quadro', 'distância em que o efeito vai de nada à força mediana dele, na borda', _CORTE, ''),
    'inicio': ('tempo', 'ms', 'a leitura passa de 10% do pico pela primeira vez', _PASSO, ''),
    'pico_ms': ('tempo', 'ms', 'instante da maior leitura; no empate, o primeiro', _PASSO, ''),
    'subida': ('tempo', 'ms', 'de 10% a 90% do pico, na entrada', _PASSO, ''),
    'queda': ('tempo', 'ms', 'da última vez em 90% até a última em 50%', _PASSO, ''),
    'dissipacao': ('tempo', 'ms', 'da última vez em 50% até a última em 10%', _PASSO, ''),
    'cauda': ('tempo', 'ms', 'da última vez em 10% até a última em 2%', _PASSO, ''),
    'residuo': ('tempo', 'fracao do pico', 'leitura que resta no último quadro da janela', _CORTE, ''),
    'estouros': ('tempo', 'contagem', 'picos que se destacam 20% do maior', 'contagem: nenhuma', ''),
    'ciclo_emenda': ('tempo', 'passos', 'mudança da imagem na emenda sobre a de um passo comum: 0 = fecha, muito acima de 1 = salto', '', 'contexto ciclo'),
    'ciclo_modulacao': ('tempo', 'fracao do pico', 'quanto a leitura sobe e desce num efeito contínuo', _CORTE, 'contexto ciclo'),
    'ciclo_periodo': ('tempo', 'ms', 'primeira repetição clara da leitura', _PASSO, 'contexto ciclo, duas voltas na janela'),
    'expansao': ('espaco', 'razao', 'raio (p90 a partir da âncora) no auge sobre o do primeiro quadro visível', _CORTE, 'ancora mao_px ou centro_px'),
    'expansao_velocidade': ('espaco', 'escalas/s', 'inclinação do raio enquanto ele cresce', _CORTE, 'ancora e escala_px'),
    'radialidade': ('espaco', '0..1', '1 = espalhado por igual em volta da âncora, 0 = todo para um lado', _CORTE, 'ancora mao_px ou centro_px'),
    'rastro_angulo': ('espaco', 'graus 0..90', 'entre o eixo do rastro e a trajetória', 'metade da diferença com um pixel a mais em volta', 'mascara rastro, trajetoria_px ou rumo_px'),
    'rastro_atras': ('espaco', 'escalas', 'centro do rastro atrás do ponto que anda; negativo = na frente', 'metade da diferença com um pixel a mais em volta', 'mascara rastro, trajetoria_px, escala_px'),
    'origem_distancia': ('origem', 'escalas', 'da mão ao centro do efeito no primeiro quadro visível, sem rastro nem decoração', _CORTE, 'ancora mao_px e escala_px'),
    'origem_angulo': ('origem', 'graus 0..180', 'entre a direção mão-efeito e a mira', _CORTE, 'ancora mao_px, escala_px e mira_px'),
    'origem_ao_longo': ('origem', 'escalas', 'a parte da distância na direção do movimento; negativo = para trás, onde um rastro deliberado fica', _CORTE, 'mais trajetoria_px ou rumo_px'),
    'origem_de_lado': ('origem', 'escalas', 'a parte da distância que o rastro não explica', _CORTE, 'mais trajetoria_px ou rumo_px'),
    'origem_atraso': ('origem', 'ms', 'início do efeito menos o evento da âncora; positivo = depois', _PASSO, 'ancora evento_ms'),
    'corpo_coberto': ('corpo', 'fracao da parte', 'maior parte dela tapada ou tingida pelo efeito num quadro', _CORTE, 'mascara corpo:<parte>'),
    'corpo_perda_contorno': ('corpo', 'fracao', 'contraste de claridade do contorno que some no pior quadro; negativo = o efeito realça', 'metade da diferença com um pixel a mais em volta da parte', 'mascara corpo:<parte>'),
    'corpo_perda_interna': ('corpo', 'fracao', 'desvio de L* dentro da parte que some no pior quadro', 'metade da diferença com um pixel a mais em volta da parte', 'mascara corpo:<parte>'),
    'massa': ('sete', 'fracao', 'quanto sobra do desenho sem 3,5% da largura na borda: 1 = blocos cheios, 0 = só fio', '', 'quatro quadros'),
    'risco': ('sete', 'claridade por pixel', 'contorno por área: alto = miúdo, chiado', '', 'quatro quadros'),
    'muda': ('sete', 'fracao por 1/30 s', 'quanto do desenho troca enquanto ele está inteiro', '', 'quatro quadros'),
    'escuro': ('sete', 'fracao do efeito', 'parte mais escura que o chão', '', 'quatro quadros'),
    'pico': ('sete', 'fracao da vida', 'quando a área é a maior', '', 'quatro quadros'),
    'cai': ('sete', 'fracao do pico', 'área que resta a 60% da vida', '', 'quatro quadros'),
    'area': ('sete', 'fracao do quadro', 'maior área', '', 'quatro quadros'),
}
FAMILIAS = tuple(dict.fromkeys(x[0] for x in MEDIDAS.values()))
# o que cada fator de ensaio tem o direito de mexer; o resto que mudar junto é avisado
VARIAVEIS = dict(cor=('paleta', 'luz', 'corpo'), brilho=('luz', 'paleta', 'corpo', 'forma'), tempo=('tempo', 'origem'), forma=('forma', 'geometria', 'espaco', 'corpo'), posicao=('origem', 'espaco', 'corpo'), fundo=('luz', 'corpo'))


def manifesto():
    return {k: dict(zip(('familia', 'unidade', 'definicao', 'incerteza', 'exige'), x)) for k, x in MEDIDAS.items()}


def item(nome, valor=None, *, origem='', janela=None, incerteza=None, estado=None, motivo=None, **mais):
    """Uma medida no formato comum. Sem valor finito nunca sai 'medido'."""
    ok = valor is not None and bool(np.isfinite(valor))
    if incerteza is not None and not np.isfinite(incerteza):
        incerteza = None
    return dict(valor=float(valor) if ok else None, unidade=MEDIDAS[nome.split(':')[0]][1], origem=origem, janela_ms=janela and [float(x) for x in janela], incerteza=float(incerteza) if ok and incerteza is not None else None,
                estado=(estado or 'medido') if ok else estado if estado not in (None, 'medido') else 'inconclusivo', motivo=motivo, **mais)


# ------------------------------------------------------------------ cor. As contas são as de `base.cor`, que não pode ser importado aqui: fecharia um ciclo com a prévia
def linear(c):
    c = np.asarray(c, float)
    return np.where(c <= .04045, c / 12.92, ((np.maximum(c, 0) + .055) / 1.055) ** 2.4)


def luminancia(c):
    return linear(c) @ [.2126729, .7151522, .0721750]


def claridade(c):
    """L* de 0 a 100"""
    y = luminancia(c)
    return np.where(y > 216 / 24389, 116 * np.cbrt(y) - 16, 24389 / 27 * y)


def matiz_croma(c):
    o = np.cbrt(linear(c) @ np.array([[.4122214708, .5363325363, .0514459929], [.2119034982, .6806995451, .1073969566], [.0883024619, .2817188376, .6299787005]]).T)
    a, b = o @ [1.9779984951, -2.4285922050, .4505937099], o @ [.0259040371, .7827717662, -.8086757660]
    return np.degrees(np.arctan2(b, a)) % 360, np.hypot(a, b)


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


def profundidade(m, moldura=False):
    """Distância euclidiana exata de cada pixel de `m` até o primeiro de fora, em pixels. Fora do quadro conta como fora, salvo `moldura=True`."""
    m = np.pad(np.asarray(m, bool), 1, constant_values=moldura)
    h, w = m.shape
    linha = np.arange(h)[:, None]
    g = np.minimum(linha - np.maximum.accumulate(np.where(m, -h - w, linha), 0), np.minimum.accumulate(np.where(m, 2 * (h + w), linha)[::-1], 0)[::-1] - linha).astype(float) ** 2
    d = g.copy()
    for k in range(1, w):
        if k * k >= d.max():                                            # nenhuma coluna mais longe melhora
            break
        np.minimum(d[:, k:], g[:, :-k] + k * k, out=d[:, k:])
        np.minimum(d[:, :-k], g[:, k:] + k * k, out=d[:, :-k])
    return np.sqrt(d)[1:-1, 1:-1]


def rotular(m):
    """-> (rótulo por pixel, -1 fora, tamanho de cada pedaço). Vizinhança de 8."""
    m = np.asarray(m, bool)
    n = np.full(m.shape, -1)
    n[m] = np.arange(m.sum())
    pares = [(n[:, 1:], n[:, :-1]), (n[1:], n[:-1]), (n[1:, 1:], n[:-1, :-1]), (n[1:, :-1], n[:-1, 1:])]
    a, b = (np.concatenate([p[k][(p[0] >= 0) & (p[1] >= 0)] for p in pares]) for k in (0, 1))
    r = np.arange(m.sum())
    while True:
        x, y = r[a], r[b]
        if (x == y).all():
            break
        np.minimum.at(r, np.maximum(x, y), np.minimum(x, y))
        while (r != r[r]).any():
            r = r[r]
    _, r, tam = np.unique(r, return_inverse=True, return_counts=True)
    n[m] = r
    return n, tam


def vazados(m):
    """Os buracos de `m`: o que está fora e não chega à moldura do quadro."""
    fora, _ = rotular(np.pad(~np.asarray(m, bool), 1, constant_values=True))
    return ((fora >= 0) & (fora != fora[0, 0]))[1:-1, 1:-1]


def _eixo(m):
    """-> (direção do eixo maior, comprimento sobre largura) de uma máscara, ou (None, 1)"""
    y, x = np.nonzero(m)
    if len(x) < 6:
        return None, 1.
    v, u = np.linalg.eigh(np.cov(np.stack([x, y])))
    return u[:, 1], float(np.sqrt((v[1] + 1 / 12) / (max(v[0], 0) + 1 / 12)))


def _centro(m):
    y, x = np.nonzero(m)
    return np.array([x.mean() + .5, y.mean() + .5]) if len(x) else None


# ------------------------------------------------------------------ geometria no plano comum
def plano(tamanho=256, lado=1.):
    """O plano em que as duas áreas são postas: quadrado de `lado` unidades (as do golpe), visto de cima, origem no meio, +y para cima."""
    return dict(tamanho=int(tamanho), lado=float(lado))


def _grade(p):
    n = p['tamanho']
    t = ((np.arange(n) + .5) / n - .5) * p['lado']
    return np.meshgrid(t, -t)


def forma(tipo, p, *, raio=None, interno=0., abertura=360., rumo=90., comprimento=None, largura=None, centro=(0., 0.)):
    """A área conhecida do golpe, no plano `p`: 'circulo' (raio), 'anel' (raio, interno), 'setor' (raio, abertura e rumo em graus; interno opcional) ou 'retangulo' (comprimento a partir de `centro` no `rumo`, largura)."""
    x, y = _grade(p)
    x, y, a = x - centro[0], y - centro[1], np.radians(rumo)
    if tipo == 'retangulo':
        if not comprimento or not largura:
            raise ValueError('retangulo pede comprimento e largura')
        u, v = x * np.cos(a) + y * np.sin(a), -x * np.sin(a) + y * np.cos(a)
        return (u >= 0) & (u <= comprimento) & (np.abs(v) <= largura / 2)
    if tipo not in ('circulo', 'anel', 'setor') or not raio or (tipo == 'anel' and not 0 < interno < raio):
        raise ValueError(f'forma {tipo!r}: circulo, setor (raio), anel (raio > interno > 0) ou retangulo')
    d = np.hypot(x, y)
    m = (d <= raio) & (d >= interno)
    return m & (np.abs((np.degrees(np.arctan2(y, x)) - rumo + 180) % 360 - 180) <= abertura / 2) if tipo == 'setor' else m


def retificar(mascara, matriz, p):
    """Leva uma máscara da imagem para o plano comum. matriz: 3x3, (x, y, 1) do plano -> (coluna, linha, 1) da imagem, a menos de escala. -> (máscara no plano, o que a imagem alcança do plano)

    Vale só para o que está deitado NO plano: o que tem altura cai deslocado, e isso não se desfaz com uma imagem só."""
    x, y = _grade(p)
    q = np.stack([x, y, np.ones_like(x)], -1) @ np.asarray(matriz, float).T
    with np.errstate(all='ignore'):
        u, v = q[..., 0] / q[..., 2], q[..., 1] / q[..., 2]
    h, w = np.shape(mascara)
    ve = np.isfinite(u) & np.isfinite(v) & (q[..., 2] * np.sign(q[p['tamanho'] // 2, p['tamanho'] // 2, 2]) > 0) & (u >= 0) & (u < w) & (v >= 0) & (v < h)
    m = np.zeros(x.shape, bool)
    m[ve] = np.asarray(mascara, bool)[v[ve].astype(int), u[ve].astype(int)]
    return m, ve


def _falta_sobra(v, E, enfeite, ve):
    """-> (o visto que conta, o esperado que não aparece, o visto fora do esperado). Enfeite em cima da forma não é buraco nela."""
    s = v & ~enfeite & ve
    return s, E & ~s & ~(enfeite & v), s & ~E


def geometria(visto, esperado, decoracao=None, visivel=None, janela=None):
    """A área desenhada contra a conhecida, as duas no mesmo plano. decoracao: o que é enfeite declarado, fora da conta principal. visivel: o que a imagem alcança; o resto não entra e é dito."""
    visto, esperado = np.asarray(visto, bool), np.asarray(esperado, bool)
    if visto.shape != esperado.shape or visto.ndim != 2:
        raise ValueError(f'geometria: máscaras do mesmo plano, vieram {visto.shape} e {esperado.shape}')
    nomes = [k for k, x in MEDIDAS.items() if x[0] == 'geometria']
    ve = np.ones(visto.shape, bool) if visivel is None else np.asarray(visivel, bool)
    alcanca = float((esperado & ve).sum() / max(esperado.sum(), 1))
    comum = dict(origem='máscaras no plano comum', janela=janela)
    if not (esperado & ve).any():
        return {k: item(k, estado='ausente', motivo='forma esperada vazia ou fora da imagem', **comum) for k in nomes}
    enfeite = np.zeros_like(visto) if decoracao is None else np.asarray(decoracao, bool) & ve
    E, area = esperado & ve, float((esperado & ve).sum())
    raio, dentro, fora, buraco = np.sqrt(esperado.sum() / np.pi), profundidade(esperado), profundidade(~esperado, True), vazados(esperado) & ve
    ate_borda = profundidade(~(esperado & ~erode(esperado, 1)), True)
    miolo = E & (dentro >= DURO * dentro.max())

    def conta(v):
        (s, falta, sobra), r = _falta_sobra(v, E, enfeite, ve), {}
        dentro_dele = E & ~falta
        r['iou'] = dentro_dele.sum() / max((E | sobra).sum(), 1)
        r['iou_com_decoracao'] = (E & v).sum() / (E | (v & ve)).sum() if decoracao is not None else None
        r['excedente'], r['excedente_longe'], r['omissao'] = sobra.sum() / area, (sobra & (fora > .1 * raio)).sum() / area, falta.sum() / area
        r['omissao_centro'] = (falta & miolo).sum() / max(miolo.sum(), 1)
        r['omissao_borda'] = (falta & ~miolo).sum() / (E & ~miolo).sum() if (E & ~miolo).any() else None
        r['vazado_preenchido'] = (s & buraco).sum() / buraco.sum() if buraco.any() else None
        borda = s & ~erode(s, 1) & erode(ve, 1)
        r['borda_desvio'] = np.percentile(ate_borda[borda], 95) / raio if borda.any() else None
        r['desloca'] = np.hypot(*(_centro(s) - _centro(E))) / raio if s.any() else None
        r['decoracao_area'] = (enfeite & ~E).sum() / area if decoracao is not None else None
        return r

    a, mais, menos = conta(visto), conta(engorda(visto)), conta(erode(visto, 1))
    motivo = dict(iou_com_decoracao='sem máscara de decoração', decoracao_area='sem máscara de decoração', vazado_preenchido='a forma esperada não tem buraco', omissao_borda='forma fina demais para separar a borda')
    r = {}
    for k in nomes:
        inc = None if a[k] is None else max((abs(x[k] - a[k]) for x in (mais, menos) if x[k] is not None), default=None)
        r[k] = item(k, a[k], incerteza=0. if k == 'decoracao_area' and a[k] is not None else inc, estado=None if a[k] is not None else 'ausente' if k in motivo else 'inconclusivo', motivo=None if a[k] is not None else motivo.get(k, 'nada visto no plano'), alcance=alcanca, **comum)
        if alcanca < .98 and r[k]['estado'] == 'medido':
            r[k]['motivo'] = f'a imagem alcança {alcanca:.0%} da forma esperada: o resto não foi medido'
    return r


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


def _tela_da_cena(c, vivos, medidas, janela, geometrica):
    """`tela` de `medir`: os pedaços do efeito no quadro de maior área e, em cada parte do corpo, o que a cobre no pior quadro que `corpo_coberto` achou."""
    r = _tela(origem=c.origem, janela=janela, lacunas=[], geometria=geometrica)
    if r['estado'] != 'medido':
        return r
    if not len(vivos):
        return r | dict(estado='ausente', motivo='nada visível na janela')
    q = int(max(vivos, key=lambda x: c.efeito(x).sum()))
    corpo = {n[6:]: m for n, m in c.m.items() if n.startswith('corpo:')}
    partes, r['lacunas'] = _partes({n: m[q] for n, m in corpo.items()})
    r.update(quadro=q, instante_ms=float(c.t[q]), efeito=_componentes(c.efeito(q), partes, _duro(c, q)), corpo={})
    for n, m in corpo.items():
        x = medidas[f'corpo_coberto:{n}']
        if x['estado'] != 'medido':
            r['corpo'][n] = dict(estado=x['estado'], motivo=x['motivo'])
            continue
        k = int(np.abs(c.t - x['pior_ms']).argmin())
        r['corpo'][n] = dict(estado='medido', motivo=None, quadro=k, instante_ms=float(c.t[k])) | _componentes(c.efeito(k) & m[k], firme=_duro(c, k))
    if geometrica is None:
        r['lacunas'].append('sem área esperada: contorno do aviso, falta e sobra não foram localizados')
    return r


def _duro(c, q):
    """O efeito que resiste ao corte vizinho: mais duro, ou um pixel a menos na máscara dada."""
    return erode(c.efeito(q), 1) if 'efeito' in c.m else c.efeito(q, 1)


def _mole(c, q):
    return engorda(c.efeito(q)) if 'efeito' in c.m else c.efeito(q, -1)


def _tela_do_par(a, b, pares, ta, variavel, janela, estado, sem_par):
    """`tela` de `comparar`: no mesmo instante, o que só um lado mostra e o que os dois mostram diferente. Localiza no quadro em que a tela mais diverge e diz em que trechos há divergência."""
    r = _tela(estado, None if estado == 'comparavel' else 'a comparação não é conclusiva: ver `motivos`', origem=f'a: {a.origem}; b: {b.origem}', janela=janela, lacunas=[], quadros_pareados=len(pares), quadros_sem_par=sem_par)
    if r['metodo'] is None:
        return r
    if not pares:
        return r | dict(estado='inconclusivo', motivo='nenhum quadro no mesmo instante')
    if any(sem_par.values()):
        r['lacunas'].append(f'quadros da janela sem par no mesmo instante, não comparados: {sem_par["a"]} de a, {sem_par["b"]} de b')
    if variavel == 'fundo':
        r['lacunas'].append('o fundo mudou: a diferença de cor dentro do efeito não separa um do outro e não foi localizada')
    if variavel == 'tempo':
        r['lacunas'].append('o fator é o tempo: no mesmo instante, a diferença de lugar ou de forma pode ser só atraso')

    def classes(i, j):
        x, y = a.efeito(i), b.efeito(j)
        return dict(so_a=x & ~y, so_b=y & ~x) | ({} if variavel == 'fundo' else dict(aparencia=x & y & (np.abs(a.I[i] - b.I[j]).max(-1) > VISTO)))
    area = np.array([sum(np.count_nonzero(m) for m in classes(i, j).values()) for i, j in pares]) / a.D[0].size
    i, j = pares[int(area.argmax())]
    r.update(trechos_ms=_trechos(ta, [x for x, _ in pares], area >= MINIMO), fracao_do_quadro=float(area.max()), quadro=dict(a=int(i), b=int(j)), instante_ms=float(ta[i]))
    corpo = {n[6:]: a.m[n][i] for n in a.m if n.startswith('corpo:')}
    partes, faltam = _partes(corpo)
    r['lacunas'] += faltam
    firme = dict(so_a=_duro(a, i) & ~_mole(b, j), so_b=_duro(b, j) & ~_mole(a, i), aparencia=np.abs(a.I[i] - b.I[j]).max(-1) > VISTO * FOLGA[1])
    r['divergencias'] = {n: _componentes(m, partes, firme[n]) for n, m in classes(i, j).items()}
    return r | dict(deslocamento=deslocamentos(a.efeito(i), b.efeito(j)))


# ------------------------------------------------------------------ a cena
class Cena:
    """Os passes de um ensaio, conferidos. Ver o começo do módulo e `manifesto` para o que cada medida usa.

    tempo_ms: (n,), crescente, em passo livre. imagem: (n, h, w, 3) sRGB 0..1. sem_efeito: a mesma câmera e pose sem o efeito, (n, h, w, 3) ou (h, w, 3).
    mascaras: 'efeito' (se faltar, é onde os passes diferem), 'foco', 'secundario', 'rastro', 'decoracao' e 'corpo:<parte>', (n, h, w) ou (h, w).
    ancora: origem (texto: de onde veio, e não pode ser o próprio efeito), mao_px e centro_px (x, y), escala_px (altura do corpo, por exemplo), evento_ms, mira_px, trajetoria_px (n, 2) ou rumo_px, para câmera que acompanha.
    contexto: o que define o ensaio (camera, fundo, cor, ...). `ciclo`: True (o último quadro repete o primeiro) ou o período em ms. `rastro_deliberado`: o efeito deve ficar para trás de quem o solta."""

    def __init__(self, tempo_ms, imagem, sem_efeito, mascaras=None, ancora=None, contexto=None):
        self.t, self.I = np.asarray(tempo_ms, float), np.asarray(imagem, float)
        if self.I.ndim != 4 or self.I.shape[-1] != 3 or self.t.shape != self.I.shape[:1] or not len(self.t):
            raise ValueError(f'imagem precisa ser ({len(self.t) if self.t.ndim else "n"}, h, w, 3), veio {self.I.shape}')
        if not np.isfinite(self.t).all() or (np.diff(self.t) <= 0).any():
            raise ValueError('tempo_ms precisa ser finito e crescente')
        S = np.asarray(sem_efeito, float)
        if S.shape not in (self.I.shape, self.I.shape[1:]):
            raise ValueError(f'sem_efeito precisa ter a forma da imagem, veio {S.shape}')
        for k, x in (('imagem', self.I), ('sem_efeito', S)):
            if not np.isfinite(x).all() or x.min() < -1e-6 or x.max() > 1 + 1e-6:
                raise ValueError(f'{k} precisa ser sRGB de 0 a 1')
        self.S, self.m, self.ancora, self.contexto = np.broadcast_to(S, self.I.shape), {}, dict(ancora or {}), dict(contexto or {})
        for k, x in (mascaras or {}).items():
            x = np.asarray(x, bool)
            if k not in ('efeito', 'foco', 'secundario', 'rastro', 'decoracao') and not k.startswith('corpo:'):
                raise ValueError(f'máscara desconhecida: {k!r}')
            if x.shape not in (self.I.shape[:3], self.I.shape[1:3]):
                raise ValueError(f'máscara {k}: esperava {self.I.shape[:3]}, veio {x.shape}')
            self.m[k] = np.broadcast_to(x, self.I.shape[:3])
        for k, forma_ in (('mao_px', 2), ('centro_px', 2), ('trajetoria_px', 2), ('mira_px', 2), ('rumo_px', 2)):
            if self.ancora.get(k) is not None:
                x = np.asarray(self.ancora[k], float)
                if x.shape not in ((2,), (len(self.t), 2)) or k == 'trajetoria_px' and x.ndim != 2:
                    raise ValueError(f'ancora {k}: (x, y) ou um por quadro, veio {x.shape}')
                self.ancora[k] = np.broadcast_to(x, (len(self.t), 2))
        self.D = np.abs(self.I - self.S).max(-1)
        self.origem = 'máscara dada' if 'efeito' in self.m else f'diferença entre os passes acima de {VISTO:g}'
        fonte = str(self.ancora.get('origem') or '').strip().lower()
        self.sem_ancora = 'âncora sem `origem`' if not fonte else 'âncora tirada do próprio efeito: mediria o efeito contra ele mesmo' if fonte.startswith('efeito') else None

    def efeito(self, q, jeito=0):
        """jeito: 0 o efeito, -1 e 1 as duas versões vizinhas que dão a incerteza."""
        if 'efeito' in self.m:
            return engorda(self.m['efeito'][q], 1) if jeito == 1 else self.m['efeito'][q]
        return self.D[q] > VISTO * {0: 1., -1: FOLGA[0], 1: FOLGA[1]}[jeito]

    def principal(self, q, jeito=0):
        """O efeito sem o que foi declarado rastro ou decoração."""
        m = self.efeito(q, jeito)
        for k in ('rastro', 'decoracao'):
            if k in self.m:
                m = m & ~self.m[k][q]
        return m

    def leitura(self, jeito=0):
        """(n,) quanto o efeito muda a tela em cada quadro: % da tela vezes diferença."""
        return np.array([self.leitura_em(q, jeito) for q in range(len(self.t))])

    def leitura_em(self, q, jeito=0):
        return np.where(self.efeito(q, jeito), self.D[q], 0).mean() * 100

    def ponto(self, *nomes):
        return next((self.ancora[k] for k in nomes if self.ancora.get(k) is not None), None)

    def rumo(self):
        """(n, 2) direção unitária do movimento na tela, ou None sem movimento."""
        p, r = self.ancora.get('trajetoria_px'), self.ancora.get('rumo_px')
        if p is not None and len(self.t) > 1:
            r = np.gradient(p, self.t, axis=0)
        if r is None:
            return None
        c = np.linalg.norm(r, axis=1, keepdims=True)
        return np.where(c > 1e-9, r / np.maximum(c, 1e-9), np.nan) if (c > 1e-9).any() else None


# ------------------------------------------------------------------ um quadro
def _na_borda(L, m, r):
    """|L* de cada pixel da borda de `m` menos o da faixa de fora|"""
    fora = _soma(~m, r)
    borda = m & engorda(~m) & (fora > .5)
    return np.abs(L[borda] - _soma(np.where(m, 0, L), r)[borda] / fora[borda])


def _luz(I, m, r):
    Y, C, d = luminancia(I[m]), I[m], _na_borda(claridade(I), m, r)
    p = np.percentile(Y, (5, 50, 95))
    return dict(luz_p5=p[0], luz_p50=p[1], luz_p95=p[2], luz_estourada=(C.min(-1) >= 253 / 255).mean(), luz_apagada=(C.max(-1) <= 2 / 255).mean(),
                contorno_dL=np.median(d) if len(d) else np.nan, contorno_recorte=(d > RECORTE).mean() if len(d) else np.nan)


def _paleta(I, m):
    h, c = matiz_croma(I[m])
    vivo = c >= NEUTRO
    z = (c[vivo] * np.exp(1j * np.radians(h[vivo]))).sum() / c[vivo].sum() if vivo.mean() >= .02 else np.nan      # quase tudo neutro: o matiz que sobra não é do efeito
    return dict(matiz=np.degrees(np.angle(z)) % 360 if np.isfinite(z) and abs(z) > .05 else np.nan, matiz_concentracao=abs(z), croma_p50=np.median(c), croma_p90=np.percentile(c, 90), neutros=1 - vivo.mean())


def _forma(D, m):
    h, (_, tam), p = m.shape[0], rotular(m), profundidade(m)
    viz = np.stack([np.roll(np.pad(p, 1), s, (0, 1))[1:-1, 1:-1] for s in ((0, 1), (0, -1), (1, 0), (-1, 0))])
    meio = m & (p >= viz.max(0) - 1e-9)                                 # linha do meio: nenhum vizinho é mais fundo
    x = np.pad(m, 1).astype(int)
    lados = np.abs(np.diff(x, axis=0)).sum() + np.abs(np.diff(x, axis=1)).sum()
    gy, gx = np.gradient(D)
    borda = m & engorda(~m)
    g = np.hypot(gx, gy)[borda]
    return dict(cobertura=m.mean(), fragmentos=(tam >= max(MIUDO * m.sum(), 2)).sum(), fragmentacao=1 - tam.max() / m.sum(), espessura=np.median(2 * p[meio] - 1) / h,
                recorte_da_borda=lados * np.pi / 4 / (2 * np.sqrt(np.pi * m.sum())),          # contar lados de pixel alonga a curva em 4/pi
                maciez_da_borda=np.median(D[m]) / np.median(g) / h if len(g) and np.median(g) > 1e-6 else np.nan)


def _dL(L, S, m):
    return float(np.median(np.abs(L[m] - S[m]))) if m.any() else np.nan


def _pesada(v, w):
    """Mediana com peso: o tempo que cada quadro ficou na tela, para o passo não mudar a resposta."""
    o = np.argsort(v)
    c = np.cumsum(w[o])
    return float(np.interp(.5 * c[-1], c - w[o] / 2, v[o]))


def _circular(v, w):
    return float(np.degrees(np.angle((w * np.exp(1j * np.radians(v))).sum())) % 360)


def _arco(a, b):
    return abs((a - b + 180) % 360 - 180)


# ------------------------------------------------------------------ tempo
def _cruza(t, y, corte, ultima=False):
    """-> (instante em que y cruza o corte, incerteza), pela primeira vez subindo ou pela última descendo. None se já começa ou ainda termina acima."""
    k = np.flatnonzero(y >= corte)
    if not len(k):
        return None
    i, j = (k[-1], k[-1] + 1) if ultima else (k[0], k[0] - 1)
    if not 0 <= j < len(t):
        return None
    return t[i] + (corte - y[i]) / (y[j] - y[i]) * (t[j] - t[i]), abs(t[j] - t[i]) / 2


def _estouros(y):
    """Máximos que se destacam 20% do maior: entre dois deles a curva desce pelo menos isso."""
    minimo, n, sobe, topo, fundo = .2 * y.max(), 0, True, -np.inf, 0.
    for v in [*y, 0.]:
        if sobe:
            topo = max(topo, v)
            if topo - v >= minimo:
                n, sobe, fundo = n + 1, False, v
        else:
            fundo = min(fundo, v)
            if v - fundo >= minimo:
                sobe, topo = True, v
    return n


def curva(t, y, ciclo=False, janela=None, origem='leitura', dentro=None):
    """Os marcos de um sinal que sobe e desce. t em ms, em passo livre. Efeito contínuo não tem começo, queda nem cauda.

    dentro: (n,) booleana, os quadros da janela, seguidos. Os vizinhos de fora só servem para achar onde a curva cruza um corte na ponta: o pico e o resíduo são da janela."""
    t, y = np.asarray(t, float), np.asarray(y, float)
    dentro = np.ones(len(t), bool) if dentro is None else np.asarray(dentro, bool)
    pontas = np.flatnonzero(dentro)[[0, -1]] if dentro.any() else (0, 0)
    comum, r = dict(origem=origem, janela=janela or (t[0], t[-1])), {}
    nomes = ('inicio', 'pico_ms', 'subida', 'queda', 'dissipacao', 'cauda', 'residuo', 'estouros')
    if dentro.sum() < 3 or y[dentro].max() <= 0:
        vazio = dentro.any() and y[dentro].max() <= 0
        return {k: item(k, estado='ausente' if vazio else 'inconclusivo', motivo='nada visível na janela' if vazio else 'menos de três quadros na janela', **comum) for k in nomes}
    if ciclo:
        return {k: item(k, estado='nao_aplicavel', motivo='efeito contínuo: ver ciclo_*', **comum) for k in nomes}
    alto = y[dentro].max()
    k = int(np.flatnonzero(dentro & (y >= alto * (1 - 1e-6)))[0])                  # diferença menor que a do arredondamento é empate
    vizinhos = np.diff(t)[max(k - 1, 0):k + 1]
    sobe, desce = _cruza(t[:k + 1], y[:k + 1], .1 * alto), [_cruza(t[k:], y[k:], c * alto, True) for c in MARCOS]
    noventa = _cruza(t[:k + 1], y[:k + 1], .9 * alto)
    ja = 'o efeito já está na tela quando a janela começa'
    r['inicio'] = item('inicio', sobe and sobe[0], incerteza=sobe and sobe[1], motivo=None if sobe else ja, **comum)
    r['pico_ms'] = item('pico_ms', t[k], incerteza=vizinhos.max() / 2, motivo='o pico está na ponta da janela: pode ser maior fora dela' if k in pontas else None, estado='inconclusivo' if k == pontas[1] else None, **comum)
    if k == pontas[1]:
        r['pico_ms'].update(valor=None, incerteza=None, limite=float(t[k]))
    r['subida'] = item('subida', noventa[0] - sobe[0] if sobe and noventa else None, incerteza=sobe[1] + noventa[1] if sobe and noventa else None, motivo=None if sobe and noventa else ja, **comum)
    for nome, a, b in (('queda', 0, 1), ('dissipacao', 1, 2), ('cauda', 2, 3)):
        A, B = desce[a], desce[b]
        r[nome] = item(nome, B[0] - A[0] if A and B else None, incerteza=A[1] + B[1] if A and B else None, motivo=None if A and B else f'ainda acima de {MARCOS[b if A else a]:.0%} do pico no fim da janela', **comum)
        if A and not B:
            r[nome]['limite'] = float(t[-1] - A[0])                     # dura pelo menos isto
    r['residuo'] = item('residuo', y[pontas[1]] / alto, **comum)
    r['estouros'] = item('estouros', _estouros(y[dentro]), incerteza=0., **comum)
    return r


def _ciclo(c, k, y, comum):
    """Um efeito contínuo: fecha na emenda, quanto pulsa e de quanto em quanto."""
    nomes, volta, t = ('ciclo_emenda', 'ciclo_modulacao', 'ciclo_periodo'), c.contexto.get('ciclo'), c.t
    if not volta:
        return {n: item(n, estado='nao_aplicavel', motivo='o contexto não declara ciclo', **comum) for n in nomes}
    r, passos = {}, [np.abs(c.I[i + 1] - c.S[i + 1] - c.I[i] + c.S[i]).mean() for i in range(len(t) - 1)]
    j = len(t) - 1 if volta is True else int(np.abs(t - t[0] - volta).argmin())
    if len(t) < 4 or j < 2 or volta is not True and abs(t[j] - t[0] - volta) > np.median(np.diff(t)) / 2:
        r['ciclo_emenda'] = item('ciclo_emenda', motivo='os quadros não cobrem uma volta', **comum)
    elif np.median(passos) < 1e-6:
        r['ciclo_emenda'] = item('ciclo_emenda', motivo='efeito parado: não há passo comum para comparar', **comum)
    else:
        r['ciclo_emenda'] = item('ciclo_emenda', np.abs(c.I[j] - c.S[j] - c.I[0] + c.S[0]).mean() / np.median(passos), **comum)
    r['ciclo_modulacao'] = item('ciclo_modulacao', 1 - y.min() / y.max() if y.max() > 0 else None, motivo=None if y.max() > 0 else 'nada visível na janela', **comum)
    dt = float(np.median(np.diff(t[k]))) if len(k) > 1 else 0
    u = np.interp(np.arange(t[k[0]], t[k[-1]] + dt / 2, dt), t[k], y) if dt else y
    u, achou = u - u.mean(), None
    if len(u) >= 8 and u.std() > .02 * max(y.max(), 1e-12):
        ac = np.array([np.corrcoef(u[:-d], u[d:])[0, 1] if u[:-d].std() > 1e-12 and u[d:].std() > 1e-12 else 0 for d in range(1, len(u) // 2 + 1)])
        achou = next((d + 1 for d in range(1, len(ac)) if ac[d] > .7 and ac[d] >= ac[d - 1] and (d + 1 == len(ac) or ac[d] > ac[d + 1]) and ac[:d].min() < .3), None)
    r['ciclo_periodo'] = item('ciclo_periodo', achou and achou * dt, incerteza=dt / 2, motivo=None if achou else 'sem repetição clara em duas voltas dentro da janela', **comum)
    return r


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


# ------------------------------------------------------------------ espaço e origem
def _espaco(c, vivos, janela):
    comum, r = dict(origem=c.origem, janela=janela), {}
    centro, escala, t = c.ponto('centro_px', 'mao_px'), c.ancora.get('escala_px'), c.t
    nomes = ('expansao', 'expansao_velocidade', 'radialidade')
    if c.sem_ancora or centro is None:
        r.update({k: item(k, estado='ausente', motivo=c.sem_ancora or 'âncora sem mao_px nem centro_px', **comum) for k in nomes})
    elif not len(vivos):
        r.update({k: item(k, estado='ausente', motivo='nada visível na janela', **comum) for k in nomes})
    else:
        def conta(jeito):
            R, Z = [], []
            for q in vivos:
                y, x = np.nonzero(c.principal(q, jeito))
                d = np.stack([x + .5, y + .5], 1) - centro[q]
                g = np.linalg.norm(d, axis=1)
                R.append(np.percentile(g, 90) if len(g) else np.nan)
                Z.append(1 - np.hypot(*(d[g > 1e-6] / g[g > 1e-6, None]).mean(0)) if (g > 1e-6).any() else np.nan)
            R = np.array(R)
            if not np.isfinite(R).any():
                return dict.fromkeys(nomes, np.nan)
            k = int(np.nanargmax(R))
            cresce = np.isfinite(R[:k + 1])
            v = np.polyfit(t[vivos[:k + 1]][cresce], R[:k + 1][cresce], 1)[0] * 1000 / escala if escala and cresce.sum() >= 2 else np.nan
            return dict(expansao=R[k] / R[0] if R[0] > 0 else np.nan, expansao_velocidade=v, radialidade=np.nanmedian(Z))
        a, b, d = conta(0), conta(-1), conta(1)
        for k in nomes:
            falta = 'âncora sem escala_px' if k == 'expansao_velocidade' and not escala else 'o raio não cresce em dois quadros' if k == 'expansao_velocidade' else 'sem raio no primeiro quadro'
            r[k] = item(k, a[k], incerteza=abs(b[k] - d[k]) / 2, estado='ausente' if falta.startswith('âncora') else None, motivo=None if np.isfinite(a[k]) else falta, **comum)
    rumo, rastro = c.rumo(), c.m.get('rastro')
    motivo = 'sem máscara de rastro' if rastro is None else c.sem_ancora or ('sem trajetória nem rumo' if rumo is None else None)
    if motivo:
        return r | {k: item(k, estado='ausente', motivo=motivo, **comum) for k in ('rastro_angulo', 'rastro_atras')}
    comum['origem'] = 'máscara rastro e ' + str(c.ancora['origem'])
    G, A = [[], []], [[], []]
    p = c.ponto('trajetoria_px', 'mao_px', 'centro_px')
    for q in vivos:
        for j, m in enumerate((rastro[q], engorda(rastro[q]))):
            u, longo = _eixo(m)
            if np.isfinite(rumo[q]).all() and rastro[q].any():
                G[j].append(np.degrees(np.arccos(min(abs(u @ rumo[q]), 1))) if u is not None and longo >= COMPRIDO else np.nan)
                A[j].append(-(_centro(m) - p[q]) @ rumo[q] / escala if escala and p is not None else np.nan)
    med = lambda x: float(np.nanmedian(x)) if np.isfinite(x).any() else np.nan
    G, A = [med(np.array(x)) for x in G], [med(np.array(x)) for x in A]
    r['rastro_angulo'] = item('rastro_angulo', G[0], incerteza=abs(G[0] - G[1]), motivo=None if np.isfinite(G[0]) else f'rastro parado, vazio ou sem direção (comprimento abaixo de {COMPRIDO:g} vezes a largura)', **comum)
    r['rastro_atras'] = item('rastro_atras', A[0], incerteza=abs(A[0] - A[1]), estado=None if escala and p is not None else 'ausente', motivo=None if np.isfinite(A[0]) else 'sem escala_px, ponto de referência ou rastro em movimento', **comum)
    return r


def _origem(c, vivos, janela, inicio):
    nomes, comum, r = ('origem_distancia', 'origem_angulo', 'origem_ao_longo', 'origem_de_lado'), dict(origem=str(c.ancora.get('origem') or ''), janela=janela), {}
    evento, mao, escala, mira, rumo = c.ancora.get('evento_ms'), c.ancora.get('mao_px'), c.ancora.get('escala_px'), c.ancora.get('mira_px'), c.rumo()
    if c.sem_ancora or evento is None:
        r['origem_atraso'] = item('origem_atraso', estado='ausente', motivo=c.sem_ancora or 'âncora sem evento_ms', **comum)
    else:
        r['origem_atraso'] = item('origem_atraso', None if inicio['valor'] is None else inicio['valor'] - evento, incerteza=inicio['incerteza'], estado='nao_aplicavel' if inicio['estado'] == 'nao_aplicavel' else None, motivo=inicio['motivo'], **comum)
    falta = c.sem_ancora or ('âncora sem mao_px ou escala_px' if mao is None or not escala else 'nada visível na janela' if not len(vivos) else None)
    if falta:
        return r | {k: item(k, estado='ausente', motivo=falta, **comum) for k in nomes}
    q = next((int(x) for x in vivos if c.principal(x).any()), None)
    if q is None:
        return r | {k: item(k, motivo='só há rastro ou decoração', **comum) for k in nomes}
    comum['quadro'] = q
    V = [(_centro(m) - mao[q]) / escala if (m := c.principal(q, j)).any() else np.full(2, np.nan) for j in (0, -1, 1)]
    misto = c.contexto.get('rastro_deliberado') and 'rastro' not in c.m
    def poe(k, f, motivo=None, estado=None):
        v = [np.nan] * 3 if motivo else [f(x) for x in V]
        r[k] = item(k, v[0], incerteza=np.nanmax(np.abs(np.array(v[1:]) - v[0])) if np.isfinite(v[1:]).any() else None, estado=estado, motivo=motivo, **comum)
    tarde = c.t[q] > c.t[vivos[0]]
    poe('origem_distancia', lambda x: np.hypot(*x), 'rastro deliberado sem máscara: o centro mistura os dois. Use origem_de_lado' if misto else None)
    if tarde and r['origem_distancia']['estado'] == 'medido':
        r['origem_distancia']['motivo'] = 'o primeiro quadro visível só tem rastro ou decoração: medido no seguinte'
    alvo = None if mira is None else mira[q] - mao[q]
    perto = np.hypot(*V[0]) < PERTO
    sem = 'âncora sem mira_px' if alvo is None or np.hypot(*alvo) < 1e-9 else None
    poe('origem_angulo', lambda x: np.degrees(np.arccos(np.clip(x @ alvo / max(np.hypot(*x) * np.hypot(*alvo), 1e-12), -1, 1))), sem or (r['origem_distancia']['motivo'] if misto else 'o efeito nasce na mão: não há direção' if perto else None), 'ausente' if sem else None)
    parado = 'sem trajetória nem rumo no quadro' if rumo is None or not np.isfinite(rumo[q]).all() else None
    poe('origem_ao_longo', lambda x: x @ rumo[q], parado, 'ausente' if parado else None)
    poe('origem_de_lado', lambda x: abs(x[0] * rumo[q][1] - x[1] * rumo[q][0]), parado, 'ausente' if parado else None)
    return r


# ------------------------------------------------------------------ corpo
def _trechos(t, k, sim):
    """Os trechos [primeiro, último] em ms em que `sim` vale nos quadros vizinhos `k`."""
    r = []
    for i, x in enumerate(sim):
        if x:
            if i and sim[i - 1]:
                r[-1][1] = float(t[k[i]])
            else:
                r.append([float(t[k[i]])] * 2)
    return r


def _corpo(c, k, janela):
    """A mesma parte do corpo com e sem o efeito, no mesmo quadro e com a mesma máscara: só a leitura dela pode mudar. Não diz nada sobre deformação."""
    r = {}
    for nome, M in c.m.items():
        if not nome.startswith('corpo:'):
            continue
        parte, raio = nome[6:], max(2, c.I.shape[1] // 60)
        T, P, X = [], [], []
        for q in k:
            m = M[q]
            if m.sum() < 6:
                T.append([np.nan] * 3), P.append([np.nan] * 2), X.append([np.nan] * 2)
                continue
            T.append([c.efeito(q, j)[m].mean() for j in (0, -1, 1)])
            a, b, p, z = claridade(c.S[q]), claridade(c.I[q]), [], []
            for n in (m, engorda(m)):
                da, db = _na_borda(a, n, raio), _na_borda(b, n, raio)
                p.append(1 - np.median(db) / np.median(da) if len(da) and np.median(da) >= IGUAL else np.nan)
                z.append(1 - b[n].std() / a[n].std() if a[n].std() >= IGUAL else np.nan)
            P.append(p), X.append(z)
        T, P, X = np.array(T).reshape(-1, 3), np.array(P).reshape(-1, 2), np.array(X).reshape(-1, 2)
        comum = dict(origem=f'máscara {nome}, igual nos dois passes', janela=janela, parte=parte)
        some = np.isnan(T).all()
        for chave, v, vizinha, porque in (('corpo_coberto', T[:, 0], T[:, 1] - T[:, 2], ''), ('corpo_perda_contorno', P[:, 0], P[:, 0] - P[:, 1], f'o contorno já tinha menos de {IGUAL:g} L* sem o efeito'), ('corpo_perda_interna', X[:, 0], X[:, 0] - X[:, 1], f'a parte já era lisa sem o efeito (menos de {IGUAL:g} L*)')):
            n = f'{chave}:{parte}'
            if not np.isfinite(v).any():
                r[n] = item(n, estado='ausente' if some else None, motivo='parte fora da imagem na janela' if some else porque, **comum)
                continue
            i = int(np.nanargmax(v))
            r[n] = item(n, v[i], incerteza=abs(vizinha[i]) / 2, pior_ms=float(c.t[k[i]]), trechos_ms=_trechos(c.t, k, np.nan_to_num(v, nan=-9.) >= PERDA), quadros_sem_medida=int(np.isnan(v).sum()), **comum)
    return r


# ------------------------------------------------------------------ entrada
def medir(c, *, janela_ms=None, esperado=None, matriz=None, no_plano=None):
    """Tudo o que os passes permitem medir. janela_ms: (início, fim) no relógio da cena; sem ela, a cena inteira. As sete réguas são sempre da vida inteira.

    esperado: a área conhecida do golpe. Com `no_plano` (de `plano`) e `matriz` (de `retificar`) ela está no plano do golpe; sem os dois, já está na imagem. Medida no quadro de maior área dentro da janela.
    Em cada quadro vale o que aparece; o valor é a mediana no tempo dos quadros visíveis, com o menor e o maior ao lado."""
    t = c.t
    de, ate = (t[0], t[-1]) if janela_ms is None else map(float, janela_ms)
    if ate < de:
        raise ValueError(f'janela_ms: {de:g} vem depois de {ate:g}')
    k, janela = np.flatnonzero((t >= de - 1e-6) & (t <= ate + 1e-6)), (de, ate)
    r, comum = {}, dict(origem=c.origem, janela=janela)
    avisos = [] if de >= t[0] - 1e-6 and ate <= t[-1] + 1e-6 else [f'a janela passa da cena, que vai de {t[0]:g} a {t[-1]:g} ms']
    vivos = np.array([q for q in k if c.efeito(q).mean() >= MINIMO], int)
    peso, raio = np.gradient(t) if len(t) > 1 else np.ones(1), max(2, c.I.shape[1] // 60)
    por_quadro = [n for n, x in MEDIDAS.items() if x[0] in ('luz', 'paleta', 'forma')]

    def quadro(q, jeito):
        m = c.efeito(q, jeito)
        if not m.any():
            return dict.fromkeys(por_quadro, np.nan)
        x = _luz(c.I[q], m, raio) | _paleta(c.I[q], m) | _forma(c.D[q], m)
        if 'foco' in c.m:
            L, S = claridade(c.I[q]), claridade(c.S[q])
            pega = lambda n: engorda(c.m[n][q]) if jeito == 1 else c.m[n][q]
            x['foco_dL'] = _dL(L, S, pega('foco'))
            x['foco_sobre_secundario'] = x['foco_dL'] - _dL(L, S, pega('secundario') & ~pega('foco')) if 'secundario' in c.m else np.nan
        return x

    V = {j: [quadro(q, j) for q in vivos] for j in (0, -1, 1)}
    for n in por_quadro:
        if n.startswith('foco') and ('foco' not in c.m or n == 'foco_sobre_secundario' and 'secundario' not in c.m):
            r[n] = item(n, estado='ausente', motivo='sem máscara de ' + ('foco' if 'foco' not in c.m else 'secundario'), **comum)
            continue
        if not len(vivos):
            r[n] = item(n, estado='ausente', motivo='nada visível na janela' if len(k) else 'nenhum quadro na janela', **comum)
            continue
        junta, x = _circular if n == 'matiz' else _pesada, {}
        for j in V:
            v = np.array([y.get(n, np.nan) for y in V[j]], float)
            ok = np.isfinite(v)
            x[j] = junta(v[ok], peso[vivos][ok]) if ok.any() else np.nan
            if not j:
                v0, ok0 = v, ok
        inc = _arco(x[-1], x[1]) / 2 if n == 'matiz' else abs(x[-1] - x[1]) / 2
        r[n] = item(n, x[0], incerteza=inc, motivo=None if np.isfinite(x[0]) else 'quase tudo neutro ou cores opostas: não há um matiz' if n.startswith('matiz') else 'sem borda ou área para medir', quadros=int(ok0.sum()),
                    **({} if n == 'matiz' or not ok0.any() else dict(minimo=float(v0[ok0].min()), maximo=float(v0[ok0].max()))), **comum)
    y = {j: np.array([c.leitura_em(q, j) for q in k]) for j in (0, -1, 1)} if len(k) else {j: np.zeros(1) for j in (0, -1, 1)}
    if len(vivos) and len(k):
        lado = np.arange(max(k[0] - 1, 0), min(k[-1] + 2, len(t)))
        r |= curva(t[lado], [c.leitura_em(q) for q in lado], bool(c.contexto.get('ciclo')), janela, c.origem, np.isin(lado, k)) | _ciclo(c, k, y[0], comum)
        for n, f in (('residuo', lambda s: s[-1] / s.max()), ('ciclo_modulacao', lambda s: 1 - s.min() / s.max())):
            if r[n]['estado'] == 'medido' and y[-1].max() > 0 and y[1].max() > 0:
                r[n]['incerteza'] = float(abs(f(y[-1]) - f(y[1])) / 2)
    else:
        r |= {n: item(n, estado='ausente', motivo='nada visível na janela' if len(k) else 'nenhum quadro na janela', **comum) for n, x in MEDIDAS.items() if x[0] == 'tempo'}
    r |= _espaco(c, vivos, janela) | _origem(c, vivos, janela, r['inicio']) | _corpo(c, k, janela)
    s = sete(t / 1000, c.I, c.S, c.I.shape[1]) if t[-1] > 0 else None
    r |= {n: item(n, s and s[n], origem=f'diferença entre os passes acima de {VISTO:g}', janela=(t[0], t[-1]), estado=None if s else 'ausente', motivo=None if s else 'menos de quatro quadros ou quase nada aparece') for n in SETE}
    onde = None
    if esperado is not None and len(vivos):
        q = max(vivos, key=lambda x: c.efeito(x).sum())
        M, ve = {n: c.m[n][q] for n in ('decoracao',) if n in c.m} | dict(efeito=c.efeito(q)), None
        if matriz is not None and no_plano is not None:
            M, ve = {n: retificar(x, matriz, no_plano) for n, x in M.items()}, None
            ve, M = M['efeito'][1], {n: x[0] for n, x in M.items()}
        r |= {n: x | dict(quadro=int(q)) for n, x in geometria(M['efeito'], esperado, M.get('decoracao'), ve, janela).items()}
        onde = localizar(M['efeito'], esperado, M.get('decoracao'), ve, {n[6:]: x[q] for n, x in c.m.items() if n.startswith('corpo:')}, janela, 'imagem' if ve is None else 'plano do golpe') | dict(quadro=int(q), instante_ms=float(t[q]))
    else:
        r |= {n: item(n, estado='ausente', motivo='sem área esperada' if esperado is None else 'nada visível na janela', **comum) for n, x in MEDIDAS.items() if x[0] == 'geometria'}
    return dict(medidas=r, contexto={a: b for a, b in c.contexto.items()}, ancora=c.ancora.get('origem'), janela_ms=[de, ate], quadros=len(k), quadros_visiveis=len(vivos), passo_ms=float(np.median(np.diff(t))) if len(t) > 1 else None, avisos=avisos, tela=_tela_da_cena(c, vivos, r, janela, onde))


def comparar(a, b, *, variavel, janela_ms, registro=None, relogio='cena', **quais):
    """Dois ensaios no mesmo intervalo de ms, com UM fator trocado. variavel: a chave do contexto que muda. relogio: 'cena', ou 'evento' para contar do evento de cada âncora.
    registro: a consulta ao catálogo (docs/VALIDACAO.md), dict com fonte, registro, versao, hash e compatibilidade. Sem ela a comparação é inconclusiva.

    -> dict(estado, motivos, medidas {nome: dict(a, b, diferenca, incerteza, mudou, unidade)}, mudou_fora, tela). estado: 'comparavel', 'inconclusivo' ou 'invalido' (mais de um fator mudou). `mudou` só sai de comparação válida e de medida com incerteza (as sete réguas não têm), e não diz qual é melhor."""
    motivos, invalido, pares = [], [], []
    x, y = a.contexto, b.contexto
    difere = sorted(k for k in {*x, *y} if k not in x or k not in y or not np.array_equal(x[k], y[k]))
    if difere != [variavel]:
        invalido.append(f'o contexto difere em {difere or "nada"}, e a variável do ensaio é {variavel!r}')
    if a.I.shape[1:] != b.I.shape[1:]:
        invalido.append(f'quadros de tamanhos diferentes: {a.I.shape[1:3]} e {b.I.shape[1:3]}')
    zero = [0., 0.]
    if relogio == 'evento':
        zero = [c.ancora.get('evento_ms') for c in (a, b)]
        if None in zero or a.sem_ancora or b.sem_ancora:
            return dict(estado='inconclusivo', motivos=['relógio do evento pede evento_ms e origem nas duas âncoras'], variavel=variavel, janela_ms=list(janela_ms), relogio=relogio, medidas={}, mudou_fora=[], tela=_tela('inconclusivo', 'sem relógio comum não há par de quadros', janela=janela_ms))
    elif relogio != 'cena':
        raise ValueError("relogio: 'cena' ou 'evento'")
    J = [(janela_ms[0] + z, janela_ms[1] + z) for z in zero]
    if not invalido:                                                    # um segundo fator pode vir escondido nos passes, sem estar no contexto
        ta, tb = a.t - zero[0], b.t - zero[1]
        pares = [(i, j) for i, z in enumerate(ta) if janela_ms[0] - 1e-6 <= z <= janela_ms[1] + 1e-6 and abs(tb[j := int(np.abs(tb - z).argmin())] - z) < 1]
        if variavel != 'fundo' and any(np.abs(a.S[i] - b.S[j]).mean() > 1 / 255 for i, j in pares):
            invalido.append('o passe sem efeito também mudou: fundo, câmera ou pose')
        if any((n in a.m) != (n in b.m) or n in a.m and n in b.m and any((a.m[n][i] != b.m[n][j]).any() for i, j in pares) for n in {*a.m, *b.m} if n.startswith('corpo:')):
            invalido.append('as máscaras do corpo mudaram')
        for n in ('escala_px', 'mao_px', 'centro_px', 'mira_px', 'trajetoria_px', 'rumo_px'):
            u, v = a.ancora.get(n), b.ancora.get(n)
            if n == 'escala_px':
                igual = u == v
            else:
                igual = u is v is None or u is not None and v is not None and all(np.allclose(u[i], v[j], atol=.5) for i, j in pares)
            if not igual:
                invalido.append(f'a âncora também mudou: {n}')
        if not pares:
            motivos.append('nenhum quadro no mesmo instante: não se confirma que o passe sem efeito é o mesmo')
    falta = [k for k in REGISTRO if not (registro or {}).get(k)]
    if falta:
        motivos.append('consulta ao catálogo sem ' + ', '.join(falta))
    elif str(registro['compatibilidade']).strip().lower() not in ('compativel', 'compatível', 'sim', 'true'):
        motivos.append(f'registro do catálogo incompatível: {registro["compatibilidade"]}')
    R = [medir(c, janela_ms=j, **quais) for c, j in zip((a, b), J)]
    motivos += [f'{n}: {x}' for n, z in zip('ab', R) for x in z['avisos']]
    estado = 'invalido' if invalido else 'inconclusivo' if motivos else 'comparavel'
    M = {}
    for n in R[0]['medidas']:
        u, v = R[0]['medidas'][n], R[1]['medidas'].get(n)
        if v is None or u['estado'] != 'medido' or v['estado'] != 'medido':
            if v and u['estado'] != v['estado']:                        # sumiu ou apareceu: não vira zero
                M[n] = dict(a=u['valor'], b=v['valor'], diferenca=None, incerteza=None, mudou=None, unidade=u['unidade'], estados=[u['estado'], v['estado']], motivos=[u['motivo'], v['motivo']])
            continue
        tempo = u['unidade'] == 'ms' and n in ('inicio', 'pico_ms')
        d = (v['valor'] - zero[1] * tempo) - (u['valor'] - zero[0] * tempo)
        d = (d + 180) % 360 - 180 if n == 'matiz' else d
        inc = None if u['incerteza'] is None or v['incerteza'] is None else u['incerteza'] + v['incerteza']
        M[n] = dict(a=u['valor'], b=v['valor'], diferenca=d, incerteza=inc, mudou=None if estado != 'comparavel' or inc is None else bool(abs(d) > inc + 1e-6 * max(1, abs(u['valor']))), unidade=u['unidade'])
    familia = lambda n: MEDIDAS[n.split(':')[0]][0]
    if invalido:
        onde = _tela('invalido', 'mais de um fator mudou: o lugar da diferença não diria de qual deles ela vem', janela=janela_ms)
    else:
        na_janela = [int(((z >= janela_ms[0] - 1e-6) & (z <= janela_ms[1] + 1e-6)).sum()) for z in (ta, tb)]
        onde = _tela_do_par(a, b, pares, ta, variavel, janela_ms, estado, dict(a=na_janela[0] - len(pares), b=max(na_janela[1] - len({j for _, j in pares}), 0)))
    fora = sorted({familia(n) for n, x in M.items() if x['mudou'] and variavel in VARIAVEIS and familia(n) not in (*VARIAVEIS[variavel], 'sete')})
    return dict(estado=estado, motivos=invalido + motivos, variavel=variavel, janela_ms=[float(z) for z in janela_ms], relogio=relogio, registro=registro, medidas=M, mudou_fora=fora, tela=onde)
