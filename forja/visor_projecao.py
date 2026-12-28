"""Câmera ortográfica do Visor, comum à prévia e ao desenho.

A projeção usa apenas as poses já calculadas e as faces visíveis recebidas.
A caixa engloba a cena inteira. O foco aproxima o corpo sem mudar a matriz.
"""
from types import SimpleNamespace

import numpy as np

from . import dorso, imagens, qualidade


def _da_foto(x, y, z):
    """Direção em que fica a câmera do Blender, em `imagens.VISTAS` -> (giro do personagem, inclinação da câmera) que dão a mesma vista, em graus."""
    return float(np.degrees(np.arctan2(-x, -y))), float(np.degrees(np.arctan2(z, np.hypot(x, y))))


# giro do personagem e inclinação da câmera, em graus. Lateral sem inclinação: o eixo aparece com o ângulo verdadeiro. `lado` é o de `base.ver`
VISTAS = {'lateral': (90, 0), 'frente': (0, 8), 'costas': (180, 8), '3q': (35, 20), 'jogo': (0, 56), 'lado': (90, 8), 'topo': (0, 90)}
VISTAS |= {f'foto-{n}' if n in VISTAS else n: _da_foto(*v) for n, v in imagens.VISTAS.items()}      # as das fotos da Forja; `lado` e `foto-lado` mostram lados opostos do corpo
MARGEM = .04                                        # do lado, em volta de tudo o que o clipe ocupa
FOLGA = .08                                         # do lado do foco: dedos, topo da cabeça e ponta do pé, que não são ossos do núcleo
VIAJA = 2.                                          # o clipe ocupa tantas vezes a largura de uma pose: a câmera passa a acompanhar a bacia


# ------------------------------------------------------------------ eixo e câmera
def _coluna(E):
    """Ossos do eixo, da bacia ao pescoço. Rig sem os nomes conhecidos: a cadeia de pais entre o quadril e o peito que a Forja reconhece. [] se nem isso."""
    try:
        return [E.id(n) for n in dorso.costas(E)[0]]
    except KeyError:
        pass
    try:
        p = qualidade.partes(E)
        i, fim, L = p.get('cabeca') if p.get('cabeca') is not None else p['peito'], p['quadril'], []
    except (KeyError, IndexError, TypeError, ValueError, StopIteration):
        return []
    while i is not None and i >= 0 and fim is not None:
        L.append(int(i))
        if i == fim:
            return L[::-1] if len(L) > 1 else []
        i = E.pai[i]
    return []


def _na_tela(P, giro, inc):
    """Pontos internos (..., 3) -> (direita, para baixo) em metros da tela."""
    g, i = np.radians([giro, inc])
    return P @ np.array([[np.cos(g), -np.sin(g), 0], [-np.sin(g) * np.sin(i), -np.cos(g) * np.sin(i), -np.cos(i)]]).T


def longe_do_corpo(z, coluna, longe):
    """(quadros do clipe, ossos): o osso que o clipe manda para fora de cena naquele quadro."""
    K = next((K for K in z.corpos.values() if K is not None), None)
    P = z.W[..., :3, 3]
    centro = P[:, coluna[:1]] if coluna else np.median(P, axis=1, keepdims=True)
    return ~(np.linalg.norm(P - centro, axis=-1) <= longe * np.ptp(K.bind[np.unique(K.F), 2])) if K else np.zeros(P.shape[:2], bool)


def tirados(z, coluna, longe):
    """Aviso com os ossos que o clipe manda para fora de cena, e em que quadros, na conta do clipe inteiro."""
    fora = longe_do_corpo(z, coluna, longe)
    ossos, quais = np.flatnonzero(fora.any(0)), np.flatnonzero(fora.any(1))
    if not len(ossos):
        return []
    nomes = [z.E.nomes[i] for i in ossos]
    return [f'fora de cena entre os quadros {quais[0]} e {quais[-1]}: o clipe leva {", ".join(nomes[:6])}{f" e mais {len(nomes) - 6} ossos" if len(nomes) > 6 else ""} para muito longe do corpo. A peça não é desenhada enquanto está lá; as medidas não mudam']


def juntas(z, quadros, corpos, leva, limite):
    """Todo osso na tela. -> ({osso: [[x, y] ou None por imagem]}, {osso: pai ou None}, avisos)

    None só com prova: imagem vazia, osso fora dela ou mandado para longe, recolhido a escala zero, ou cuja pele está toda em peça que não aparece no quadro.
    Estar atrás do corpo não é medido, e osso sem pele própria não é dado por escondido."""
    E, n, avisos = z.E, len(z.E.nomes), []
    with np.errstate(invalid='ignore'):
        P = leva(z.W[quadros][..., :3, 3])
        ve = np.isfinite(P).all(-1) & (P >= 0).all(-1) & (P <= 1).all(-1)
        ve &= np.linalg.norm((z.W[quadros] @ E.inv)[..., :3, :3], axis=(-2, -1)) > 1e-3
    todos = [K for K in z.corpos.values() if K is not None]

    def com_pele(K):
        r, us = np.zeros(n, bool), K.usados()
        r[K.pele[1][us][K.pele[2][us] > 0]] = True
        return r
    tem, guarda = np.any([com_pele(K) for K in todos], axis=0), {}
    for i, K in enumerate(corpos):
        if K is None:
            ve[i] = False
            continue
        k = id(K)
        if k not in guarda:
            guarda[k] = com_pele(K)
        ve[i] &= guarda[k] | ~tem
    fica = {}
    for i, nome_ in enumerate(E.nomes):
        fica.setdefault(nome_, i)                                       # nome repetido: vale o primeiro, como em `Esqueleto.id`
    if len(fica) < n:
        avisos.append(f'{n - len(fica)} ossos com nome repetido no esqueleto: em `juntas` vale o primeiro de cada nome')
    if len(fica) > limite:
        usa = set()
        for i in np.flatnonzero(tem):
            while i >= 0 and i not in usa:
                usa.add(int(i))
                i = int(E.pai[i])
        L = sorted(sorted(fica.values(), key=lambda i: (i not in usa, i))[:limite])
        avisos.append(f'{len(fica) - len(L)} ossos ficaram sem ponto na imagem: o limite é {limite}, e saem primeiro os que não movem a malha')
        fica = {E.nomes[i]: i for i in L}
    lista, vale = np.round(P, 4).transpose(1, 0, 2).tolist(), ve.T.tolist()      # são dezenas de milhares de pontos: um a um, em Python, levava mais de um segundo num clipe longo
    pontos = {k: [p if v else None for p, v in zip(lista[i], vale[i])] for k, i in fica.items()}
    pais = {k: E.nomes[E.pai[i]] if E.pai[i] >= 0 and E.nomes[E.pai[i]] in fica else None for k, i in fica.items()}
    return pontos, pais, avisos


def _nucleo(E):
    """Os ossos do corpo em si: cabeça, tronco, braços e pernas, até a bacia. Arma, corrente, capa e cabelo solto ficam fora. Vazio se o rig não tem isso."""
    try:
        p = {k: int(i) for k, i in qualidade.partes(E).items() if i is not None}
    except (KeyError, IndexError, TypeError, ValueError, StopIteration):
        return np.zeros(0, int)
    if not {'quadril', 'cabeca'} <= p.keys():
        return np.zeros(0, int)
    r = set()
    for i in p.values():
        while i >= 0 and i not in r:
            r.add(i)
            i = -1 if i == p['quadril'] else int(E.pai[i])
    return np.array(sorted(r))


def enquadrar(z, quadros, angulos, px, coluna, posados, *, longe, max_juntas, medidos=None):
    """A câmera da cena e tudo o que sai dela sem desenhar. `geometria` vai para a página; `avisos` vêm antes dos do desenho, e `depois`, no fim.
    `medidos`: os quadros de `posados`, de onde sai a câmera, quando `quadros` é o clipe inteiro. Os dois começam no mesmo."""
    medidos = quadros if medidos is None else medidos
    giro, inc = angulos
    avisos, caixas = [], []
    corpos, V = map(list, zip(*posados))
    nucleo, meus, dele = _nucleo(z.E), {}, np.full((len(medidos), 2, 2), np.nan)
    for i, (q, K, v) in enumerate(zip(medidos, corpos, V)):
        if v is not None:
            us = K.usados()
            t = _na_tela(v[us], giro, inc)
            if not np.isfinite(t).all():
                raise ValueError(f'pose inválida no quadro {q}')
            caixas.append((t.min(0), t.max(0)))
            if id(us) not in meus:                                      # `us` segue vivo em K até o fim da conta
                _, ossos, pesos = K.pele
                meus[id(us)] = np.isin(ossos[us, pesos[us].argmax(1)], nucleo)
            if (m := meus[id(us)]).any():
                dele[i] = t[m].min(0), t[m].max(0)
        else:
            caixas.append((np.full(2, np.nan),) * 2)
    B = np.array(caixas)                                                # (quadros, mínimo e máximo, x e y)
    if np.isnan(B).all():
        raise ValueError('nenhuma peça visível em quadro algum')
    avisos += tirados(z, coluna, longe)
    desloca, junto = np.zeros((len(quadros), 2)), np.zeros((len(medidos), 2))
    larguras = B[:, 1] - B[:, 0]
    if coluna and (np.nanmax(B[:, 1], 0) - np.nanmin(B[:, 0], 0) > VIAJA * np.nanmax(larguras)).any():
        bacia = _na_tela(z.W[:, coluna[0], :3, 3], giro, inc)
        anda = bacia[quadros[0]] - bacia
        desloca, junto = anda[quadros], anda[medidos]
        avisos.append('o clipe viaja mais que o próprio corpo: a câmera acompanha a bacia, e o percurso está em projecao.desloca')
    B = B + junto[:, None]
    lo, hi = np.nanmin(B[:, 0], 0), np.nanmax(B[:, 1], 0)
    lado = max((hi - lo).max(), 1e-6) / (1 - 2 * MARGEM)
    canto = np.array([(lo[0] + hi[0] - lado) / 2, hi[1] + MARGEM * lado - lado])       # centrado na largura, apoiado embaixo
    caixa = np.clip([(lo - canto) / lado, (hi - canto) / lado], 0, 1)
    foco = caixa
    if not np.isnan(dele).all():
        dele += junto[:, None]
        a, b = (np.nanmin(dele[:, 0], 0) - canto) / lado, (np.nanmax(dele[:, 1], 0) - canto) / lado
        foco = np.clip([a - FOLGA * (b - a).max(), b + FOLGA * (b - a).max()], *caixa)
    depois = []
    antes = np.searchsorted(medidos, quadros, 'right') - 1                # entre dois medidos vale o corpo do anterior, se o grafo mostra as mesmas peças
    todos = [corpos[i] if q == medidos[i] or z.vistas[q] == z.vistas[medidos[i]] else z.corpos[z.vistas[q]] for q, i in zip(quadros, antes)]
    if vazios := [int(q) for q, K in zip(quadros, todos) if K is None]:
        depois.append(f'nenhuma peça visível nos quadros {vazios}')
    leva = lambda P: (_na_tela(P, giro, inc) + desloca[:, None] - canto) / lado      # (quadros, ossos, 3) -> fração da imagem
    pontos, pais, mais = juntas(z, quadros, todos, leva, max_juntas)
    depois += mais
    eixos = []
    if coluna:
        P = leva(z.W[quadros][:, coluna][..., :3, 3])
        eixos = np.round(P, 5).tolist()
    else:
        depois.append('o esqueleto não tem bacia e coluna reconhecíveis: eixo do dorso ausente')
        eixos = [[] for _ in quadros]
    M = np.c_[_na_tela(np.eye(3), giro, inc).T, -canto] / lado
    geometria = dict(eixos=eixos, eixo_ossos=[z.E.nomes[i] for i in coluna], juntas=pontos, pais=pais,
                     projecao=dict(tipo='ortografica', giro=giro, inclinacao=inc, px=px, matriz=[[float(x) for x in l] for l in M], desloca=[[float(x) for x in l] for l in desloca / lado],
                                   px_por_m=float(px / lado / z.a['escala']), chao_y=float(M[1, 3]) if not desloca.any() and inc == 0 else None))
    return SimpleNamespace(corpos=corpos, V=V, desloca=desloca, lado=lado, canto=canto, caixa=caixa.ravel().tolist(), foco=foco.ravel().tolist(), geometria=geometria, avisos=avisos, depois=depois)
