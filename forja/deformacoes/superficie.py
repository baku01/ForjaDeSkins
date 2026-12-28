"""Quanto cada triângulo de uma skin estica, cisalha e gira na textura, quadro a quadro, com região, lado e ilha de UV.

`preparar(E, m, materiais)` lê o repouso uma vez; `a.medir(P)` mede um quadro. É diagnóstico: não julga nem deduz intenção.
As razões s1 e s2 comparam o quadro com o repouso e saem só da geometria, então existem mesmo sem UV. São as raízes dos autovalores
generalizados de (JᵀJ do quadro, JᵀJ do repouso), J = E U⁻¹. O que depende da textura (direções, eixos, ângulo) sai como nan quando a UV não tem área.
Direção é eixo, não seta: graus em [0, 180), de +U para +V como estão no arquivo, em texels.
`angulo` é a mudança do ângulo entre os eixos U e V na superfície: numa ilha espelhada o mesmo cisalhamento sai com o sinal trocado.
"""
import re
from collections import Counter

import numpy as np

from ..anatomia import corpo_amplo, tipo_apendice

SOLDA, SOLDA_UV = 1e-4, 1e-5        # m e UV: o mesmo critério de costura de acervo_forma._uv
ALTURA = 1e-6                       # m: triângulo mais baixo que isto no repouso é só arredondamento de float32
AREA_UV, ALTURA_UV = 1e-12, 2.4e-7  # UV: abaixo disto o triângulo não tem área na textura
COLAPSO = 1e-3                      # s2 abaixo disto: o triângulo que existia virou linha ou ponto
HERDADA = .5                        # confiança do osso sem nome conhecido, que só herda a região de cima
ISOTROPICO = 1e-3                   # s1/s2 − 1 abaixo disto: não há direção principal
GRADE = 512                         # células por lado na busca de sobreposição
REGIAO = dict(ombro='braco', cotovelo='antebraco', mao='mao', coxa='coxa', joelho='canela', pe='pe', dedo='pe', cabeca='cabeca', pescoco='pescoco', peito='tronco', quadril='quadril')
ARMA = re.compile(r'weapon|sword|(?<!shoulder)blade|(?:^|_)axe|gun(?![a-z])|staff|shield|(?<!el)(?<!hair)bow(?!l)|spear|hammer|scythe|(?:^|_)lance|dagger|shuriken|knife|katana|rifle|pistol|cannon|trident', re.I)
LADO = re.compile(r'(?:^|_)(?:(l|left)|(r|right))(?=_|\d|$)', re.I)
FORA = 'nao_mapeado'


# ------------------------------------------------------------------ ligação
def _componentes(n, a, b):
    """Rótulo de cada um dos n itens ligados pelos pares (a, b)."""
    r = np.arange(n)
    while True:
        x, y = r[a], r[b]
        if (x == y).all():
            return r
        np.minimum.at(r, np.maximum(x, y), np.minimum(x, y))
        while (r != r[r]).any():
            r = r[r]


def _por_chave(chaves):
    """chaves (n, k), -1 não liga: dois itens com uma chave em comum ficam juntos. -> rótulo 0..c-1, pela ordem do primeiro item"""
    n, k = chaves.shape
    c, dono = chaves.ravel(), np.repeat(np.arange(n), k)
    o = np.argsort(c, kind='stable')
    o = o[c[o] >= 0]
    junto = c[o[1:]] == c[o[:-1]]
    return np.unique(_componentes(n, dono[o[:-1]][junto], dono[o[1:]][junto]), return_inverse=True)[1].ravel()


def _arestas(q):
    """Triângulos em índice (n, 3) -> chave de cada aresta (n, 3). Aresta de ponta repetida é -1: só um vértice, não liga ninguém."""
    a, b = q, q[:, [1, 2, 0]]
    return np.where(a == b, -1, np.minimum(a, b) * (int(q.max(initial=0)) + 1) + np.maximum(a, b))


# ------------------------------------------------------------------ região
def _regioes(E):
    """-> [(região, lado)] e confiança por osso: marco do corpo, arma ou apêndice mais próximo acima dele. O lado é o do marco ou o do nome do osso, nunca o da posição."""
    dono = {}
    for k, i in corpo_amplo(E).items():
        nome, _, l = k.partition('_')
        if re.fullmatch(r'(c_)?root', E.nomes[i], re.I):              # a anatomia usa a raiz como reserva da bacia; aqui ela não localiza nada
            continue
        dono.setdefault(i, (REGIAO[nome], dict(l='esquerdo', r='direito').get(l, 'centro')))
    r, certeza = [(FORA, 'centro')] * len(E.nomes), np.ones(len(E.nomes))
    for i in E.ordem:
        n, p = E.nomes[i], int(E.pai[i])
        acima = r[p] if p >= 0 else (FORA, 'centro')
        x = LADO.search(n)
        lado = acima[1] if x is None else 'esquerdo' if x[1] else 'direito'
        if i in dono:
            r[i] = dono[i]
        elif ARMA.search(n):
            r[i] = 'arma', lado
        elif 'elbow' not in n.lower() and (t := tipo_apendice(n)) != 'outro' and acima[0] != 'arma':
            r[i] = t, lado
        else:
            r[i], certeza[i] = (acima[0], lado), 0. if acima[0] == FORA else HERDADA
    return r, certeza


def _pesos_por_face(F, b, w, codigo, k):
    """Soma dos pesos dos três cantos por código do osso. -> (n, k)"""
    n = len(F)
    c = codigo[b[F]].reshape(n, 3 * b.shape[1])
    x = np.where(np.isfinite(w), np.maximum(w, 0), 0)[F].reshape(c.shape)
    return np.bincount((np.arange(n)[:, None] * k + c).ravel(), x.ravel(), n * k).reshape(n, k)


# ------------------------------------------------------------------ conta
def _principais(p, q):
    """Valores singulares da matriz de colunas p e q (n, 3) e o ângulo do maior no plano das colunas. O menor sai da área: não há subtração que perca dígitos."""
    pp, qq, pq = (p * p).sum(1), (q * q).sum(1), (p * q).sum(1)
    area = np.linalg.norm(np.cross(p, q), axis=1)
    s1 = np.sqrt((pp + qq + np.hypot(pp - qq, 2 * pq)) / 2)
    return s1, np.divide(area, s1, out=np.where(np.isfinite(s1), 0., np.nan), where=s1 > 0), area, .5 * np.arctan2(2 * pq, pp - qq)


def _angulo(a, b):
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a, b), axis=1), (a * b).sum(1)))


def _eixo(x, y):
    g = np.degrees(np.arctan2(y, x)) % 180
    return np.where(g >= 180, 0., g)                              # -1e-17 % 180 arredonda para 180


def _sobreposicao(uv, sinal, atlas, vale):
    """Centros de célula cobertos por mais de um triângulo do mesmo atlas, com a UV repetindo a cada 1. -> (sobreposta, com sentido oposto, testada)"""
    n = len(uv)
    sobre, oposta, testada = (np.zeros(n, bool) for _ in range(3))
    q = uv * GRADE - .5
    with np.errstate(invalid='ignore'):
        ini, fim = np.ceil(q.min(1)), np.floor(q.max(1))
        tam = np.maximum(fim - ini + 1, 0)
        ids = np.flatnonzero(vale & (tam.prod(1) > 0) & (tam.prod(1) <= GRADE * GRADE))
    F, C = [], []
    for bloco in np.array_split(ids, 1 + int(tam[ids].prod(1).sum() // 300_000)) if len(ids) else ():      # em blocos: de uma vez subia 450 MB
        t = tam[bloco].astype(int)
        m = t.prod(1)
        f = np.repeat(np.arange(len(bloco)), m)
        k = np.arange(m.sum()) - np.repeat(np.cumsum(m) - m, m)
        x = ini[bloco][f] + np.stack([k % t[f, 0], k // t[f, 0]], 1)
        T, s = q[bloco][f], sinal[bloco][f]
        dentro = np.ones(len(f), bool)
        for i in range(3):                                          # só o interior: a aresta comum a dois vizinhos não conta duas vezes
            a, d = T[:, i], T[:, (i + 1) % 3] - T[:, i]
            dentro &= s * (d[:, 0] * (x[:, 1] - a[:, 1]) - d[:, 1] * (x[:, 0] - a[:, 0])) > 1e-6 * np.hypot(d[:, 0], d[:, 1])
        c = np.mod(x[dentro], GRADE).astype(np.int64)
        F.append(bloco[f[dentro]])
        C.append((atlas[bloco][f[dentro]] * GRADE + c[:, 1]) * GRADE + c[:, 0])
    if F:
        F, C = np.concatenate(F), np.unique(np.concatenate(C), return_inverse=True)[1].ravel()
        testada[F] = True
        cima, baixo = np.bincount(C, sinal[F] > 0), np.bincount(C, sinal[F] < 0)
        sobre[F[(cima + baixo)[C] > 1]] = True
        oposta[F[np.where(sinal[F] > 0, baixo[C], cima[C]) > 0]] = True
    return sobre, oposta, testada


class Analise:
    """Repouso já medido. F, grupos, area, origem e resumo são dados; `medir` e `conexa` são as contas."""

    def __init__(self, E, m, materiais):
        self.V = len(m.p)
        self.F = np.concatenate([np.asarray(f, int).reshape(-1, 3) for f in m.F] or [np.zeros((0, 3), int)])
        n = len(self.F)
        sub = np.repeat(np.arange(len(m.F)), [len(f) for f in m.F])
        por = {str(k).lower(): v or {} for k, v in (materiais or {}).items()}
        fichas = [por.get(x.lower(), {}) for x in m.nomes]
        tamanhos = [t if (t := f.get('tamanho')) and min(t) > 0 else None for f in fichas]
        com_tamanho = np.array([t is not None for t in tamanhos], bool)[sub]
        lados = np.array([t or (1, 1) for t in tamanhos], float).reshape(-1, 2)[sub]
        X, uv = np.asarray(m.p, float), np.asarray(m.uv, float)

        # geometria do repouso, com a aresta mais longa primeiro: é a base mais firme
        P = X[self.F]
        lado = np.linalg.norm(P[:, [1, 2, 0]] - P, axis=2)
        finita = np.isfinite(lado).all(1)
        self._T = np.take_along_axis(self.F, (np.where(finita, np.nan_to_num(lado).argmax(1), 0)[:, None] + np.arange(3)) % 3, 1)
        e1, e2 = self._bordas(X)
        with np.errstate(all='ignore'):
            a = np.linalg.norm(e1, axis=1)
            dobro = np.linalg.norm(np.cross(e1, e2), axis=1)
            c = dobro / a
            self.area = np.where(finita, dobro / 2, np.nan)
            self._boa = finita & (c > ALTURA)
            self._ia, self._k, self._ic = (np.where(self._boa, x, np.nan) for x in (1 / a, (e1 * e2).sum(1) / a ** 2, 1 / c))

            # textura: U em texels, ou em UV quando o tamanho falta (os eixos e o ângulo não dependem dele)
            U = uv[self._T]
            u1, u2 = U[:, 1] - U[:, 0], U[:, 2] - U[:, 0]
            det = u1[:, 0] * u2[:, 1] - u1[:, 1] * u2[:, 0]
            maior = np.linalg.norm(np.stack([u1, u2, u2 - u1]), axis=2).max(0)
            uv_finita = np.isfinite(U).all((1, 2))
            tem_uv = uv_finita & (np.abs(det) / 2 > AREA_UV) & (np.abs(det) / maior > ALTURA_UV)
            t1, t2 = u1 * lados, u2 * lados
            d = np.where(tem_uv & self._boa, det * lados.prod(1), np.nan)
            self._ju = np.stack([t2[:, 1] / d, -t1[:, 1] / d], 1)              # colunas de U⁻¹: o passo de um texel em U e em V, nas arestas
            self._jv = np.stack([-t2[:, 0] / d, t1[:, 0] / d], 1)
            texel = tem_uv & com_tamanho & self._boa
            self._y1 = np.where(texel[:, None], t1 * self._ia[:, None], np.nan)     # do plano do triângulo para a textura
            self._y2 = np.where(texel[:, None], (t2 - t1 * self._k[:, None]) * self._ic[:, None], np.nan)
            ju, jv = self._eixos(e1, e2)
            self._u0, self._v0, self._a0 = np.linalg.norm(ju, axis=1), np.linalg.norm(jv, axis=1), _angulo(ju, jv)
            s1, s2, area_texel, g = _principais(ju, jv)
            so = lambda x: np.where(texel, x, np.nan)
            sinal = np.where(tem_uv, np.sign(np.where(uv_finita, det, 0)), 0).astype(int)
            pequeno = np.spacing(np.abs(np.nan_to_num(X)).max(initial=1.).astype('f4')).astype(float)
            self.origem = dict(
                escala1=so(s1), escala2=so(s2), anisotropia=so(s1 / s2), direcao1=so(np.where(s1 / s2 - 1 > ISOTROPICO, _eixo(np.cos(g), np.sin(g)), np.nan)),
                u=so(self._u0), v=so(self._v0), angulo=self._a0.copy(), densidade_linear=so(1 / np.sqrt(area_texel)), densidade_area=so(1 / area_texel),
                altura=np.where(finita, c, np.nan), incerteza=np.where(self._boa, 2 * pequeno / c, np.nan), area_uv=np.where(uv_finita, np.abs(det) / 2, np.nan), sinal_uv=sinal,
                uv_degenerada=~tem_uv, geometria_degenerada=~self._boa, sem_tamanho=~com_tamanho, submalha=sub)

        # costura: canto = submalha, posição e UV; aresta igual nos dois cantos liga a ilha
        pos = np.unique(np.rint(np.nan_to_num(X) / SOLDA).astype(np.int64), axis=0, return_inverse=True)[1].ravel()
        q = np.c_[np.repeat(sub, 3), pos[self.F].ravel(), np.rint(np.nan_to_num(uv[self.F].reshape(-1, 2)) / SOLDA_UV).astype(np.int64)]
        canto = np.unique(q, axis=0, return_inverse=True)[1].reshape(-1, 3)
        self._aresta = _arestas(canto)
        self.origem.update(ilha=_por_chave(self._aresta), peca=_por_chave(pos[self.F]))        # peça: basta um vértice soldado, a costura não separa

        # região e lado pelos ossos e pesos originais
        nomes, firme = _regioes(E)
        tipos = sorted(set(nomes) | {(FORA, 'centro')})
        cod = np.array([tipos.index(x) for x in nomes])
        b, w = np.asarray(m.b, int), np.asarray(m.w, float)
        R, O = _pesos_por_face(self.F, b, w, cod, len(tipos)), _pesos_por_face(self.F, b, w, np.arange(len(nomes)), len(nomes))
        total = R.sum(1)
        reg = np.where(total > 0, R.argmax(1), tipos.index((FORA, 'centro')))
        certeza = _pesos_por_face(self.F, b, w * firme[b], cod, len(tipos))[np.arange(n), reg] / np.where(total > 0, total, 1)
        self.origem.update(regiao=np.array([t[0] for t in tipos])[reg], lado=np.array([t[1] for t in tipos])[reg], confianca=certeza, osso=np.where(total > 0, O.argmax(1), -1))

        atlas = [str(f.get('textura') or f.get('material') or x) for f, x in zip(fichas, m.nomes)]
        cada = {x: i for i, x in enumerate(dict.fromkeys(atlas))}
        sobre, oposta, testada = _sobreposicao(uv[self.F], sinal, np.array([cada[x] for x in atlas], int)[sub], tem_uv)
        self.origem.update(sobreposta=sobre, sobreposta_oposta=oposta, sobreposicao_testada=testada)

        # grupo: mesma região e lado dentro da ilha, ligados por aresta
        g = _por_chave(np.where(self._aresta < 0, -1, self._aresta * len(tipos) + reg[:, None]))
        self.origem['grupo'] = g
        ordem = np.argsort(g, kind='stable')
        area = np.nan_to_num(self.area)
        self.grupos = []
        for i in np.split(ordem, np.flatnonzero(np.diff(g[ordem])) + 1) if n else ():
            k, f, peso = i[0], fichas[sub[i[0]]], area[i] if area[i].sum() > 0 else np.ones(len(i))
            o = int((O[i] * peso[:, None]).sum(0).argmax()) if total[i].any() else None
            self.grupos.append(dict(indices=i, regiao=tipos[reg[k]][0], lado=tipos[reg[k]][1], ilha=int(self.origem['ilha'][k]), submalha=m.nomes[sub[k]], material=f.get('material'),
                                    textura=f.get('textura'), osso=None if o is None else E.nomes[o], confianca=float(np.average(certeza[i], weights=peso)), peca=int(self.origem['peca'][k]), area=float(area[i].sum())))
        self.resumo = self._resumir(m.nomes, por, tamanhos, area)

    def _bordas(self, P):
        a, b, c = (P[self._T[:, k]] for k in range(3))
        return b - a, c - a

    def _eixos(self, e1, e2):
        return tuple(e1 * j[:, :1] + e2 * j[:, 1:] for j in (self._ju, self._jv))

    def _resumir(self, nomes, por, tamanhos, area):
        o, total = self.origem, float(area.sum())
        fala = lambda m: dict(faces=int(m.sum()), area_pct=round(100 * float(area[m].sum()) / total, 4) if total > 0 else None)
        g = np.array([len(x['indices']) for x in self.grupos], int)
        conta = lambda m: dict(faces=int(m.sum()), area_m2=float(area[m].sum()), uv_degenerada=fala(m & o['uv_degenerada']), geometria_degenerada=fala(m & o['geometria_degenerada']),
                               sem_tamanho=fala(m & o['sem_tamanho']), nao_mapeadas=fala(m & (o['regiao'] == FORA)), direcao_medivel=fala(m & ~o['uv_degenerada'] & ~o['geometria_degenerada'] & ~o['sem_tamanho']),
                               uv_positiva=fala(m & (o['sinal_uv'] > 0)), uv_negativa=fala(m & (o['sinal_uv'] < 0)), sobreposicao_potencial=fala(m & o['sobreposta']),
                               sobreposicao_de_sentido_oposto=fala(m & o['sobreposta_oposta']), sobreposicao_nao_testada=fala(m & ~o['sobreposicao_testada']))
        regioes = Counter()
        for x in self.grupos:
            regioes[f"{x['regiao']}/{x['lado']}"] += x['area']
        return dict(vertices=self.V, **conta(np.ones(len(self.F), bool)), grupos=len(g), grupos_de_uma_face=int((g == 1).sum()), ilhas=int(o['ilha'].max(initial=-1)) + 1, pecas=int(o['peca'].max(initial=-1)) + 1,
                    regioes_m2={k: float(v) for k, v in regioes.most_common()},
                    submalhas={f'{k}:{x}': conta(o['submalha'] == k) | dict(tem_material=x.lower() in por, tamanho=None if tamanhos[k] is None else [int(y) for y in tamanhos[k]]) for k, x in enumerate(nomes)},
                    materiais_sem_submalha=sorted(set(por) - {x.lower() for x in nomes}),
                    limites=['região, lado e arma vêm do nome do osso e dos pesos: é inferência', 'sobreposição supõe que a UV repete a cada 1 e usa centros de uma grade: diz que pode haver, não por quê',
                             'sentido da UV não prova espelho proposital, e a normal não é usada para acusar inversão', 'visibilidade da submalha não entra'])

    def medir(self, P):
        """Um quadro, posições finais (V, 3) em metros. -> {nome: um valor por face}; nan é ausente. Colapsado mantém s1, s2 e area, e perde anisotropia e ângulo."""
        P = np.asarray(P, float)
        if P.shape != (self.V, 3):
            raise ValueError(f'esperado ({self.V}, 3), veio {P.shape}')
        e1, e2 = self._bordas(P)
        with np.errstate(all='ignore'):
            s1, s2, area, g = _principais(e1 * self._ia[:, None], (e2 - e1 * self._k[:, None]) * self._ic[:, None])
            colapsado = s2 < COLAPSO
            c, s = np.cos(g)[:, None], np.sin(g)[:, None]
            d1, d2 = self._y1 * c + self._y2 * s, self._y2 * c - self._y1 * s
            ha = colapsado & (s1 > COLAPSO) | (s1 / s2 - 1 > ISOTROPICO)            # achatado numa linha ainda tem a direção que sobrou
            eixo = lambda d: np.where(ha, _eixo(d[:, 0], d[:, 1]), np.nan)
            ju, jv = self._eixos(e1, e2)
            return dict(s1=s1, s2=s2, area=area, anisotropia=np.where(colapsado, np.nan, s1 / s2), angulo=np.where(colapsado, np.nan, _angulo(ju, jv) - self._a0),
                        u=np.linalg.norm(ju, axis=1) / self._u0, v=np.linalg.norm(jv, axis=1) / self._v0, direcao1=eixo(d1), direcao2=eixo(d2), colapsado=colapsado)

    def conexa(self, ids, critico):
        """Faces de `ids` (índices ou máscara) ligadas a `critico` por arestas dentro de `ids`, sem cruzar costura nem submalha. Vazio se ele não está em `ids`."""
        ids = np.asarray(ids)
        ids = np.flatnonzero(ids) if ids.dtype == bool else np.unique(ids.astype(int))
        k = np.flatnonzero(ids == critico)
        if not len(k):
            return ids[:0]
        r = _por_chave(self._aresta[ids])
        return ids[r == r[k[0]]]


def preparar(E, m, materiais):
    """E: Esqueleto. m: Malha no repouso. materiais: {submalha: dict(material, textura, tamanho=(largura, altura) ou None)}. Submalha sem ficha é medida e aparece no resumo."""
    return Analise(E, m, materiais)
