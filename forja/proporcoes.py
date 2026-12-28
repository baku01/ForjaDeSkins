"""Medidas locais no repouso do SKL/SKN, sem skinScale e sem consulta ao jogo.

O esqueleto dá os marcos e os eixos. A malha dá a superfície visível, ponderada
pela área dos triângulos. A altura de normalização é da sola ao topo da cabeça
nessa postura. Não se converte uma região desconhecida em medida de tamanho zero.
"""
import hashlib
import re
from pathlib import Path

import numpy as np

from . import acervo_forma as forma
from .anatomia import corpo_amplo, tipo_apendice
from .decisao.referencias import quantil
from .esqueleto import Esqueleto

VERSAO = 'proporcoes1-' + hashlib.sha256(Path(__file__).read_bytes() + forma.VERSAO.encode()
                                       + Path(quantil.__code__.co_filename).read_bytes()).hexdigest()[:16]
LADOS = {'_l': 'e', '_r': 'd'}
SEGMENTOS = dict(braco=('ombro', 'cotovelo'), antebraco=('cotovelo', 'mao'),
                 coxa=('coxa', 'joelho'), canela=('joelho', 'pe'))
JUNTAS = dict(ombro=('braco', ''), cotovelo=('antebraco', 'braco'), pulso=('antebraco', ''),
              joelho=('canela', 'coxa'), tornozelo=('canela', ''))
RAZOES = ('mao', 'antebraco'), ('pe', 'canela'), ('antebraco', 'braco'), ('canela', 'coxa')
DEDO = re.compile(r'(?i)(?:index|middle|ring|pinky|little|finger|thumb)(?:_?\d+|_?[abc]|$)')
ADERECO = re.compile(r'(?i)claw|garra|talon|nail|helmet|hat(?:_|$)|horn|crown|pauldron|shoulderpad|backpack|quiver|'
                      r'earring|accessor|ornament|trinket|mask|goggle|glasses|holster|pouch|vfx|particle|trail|prop(?:_|$)')


def _campos():
    campos = {}

    def campo(k, regiao, descricao, l='', unidade='m'):
        campos[k + l] = dict(regiao=regiao, lado=LADOS.get(l, ''), unidade=unidade, descricao=descricao)

    campo('altura', 'corpo', 'Altura visível em repouso, da sola ao topo da cabeça')
    campo('altura_ossea', 'corpo', 'Cadeia óssea da perna e coluna até a cabeça, sem sola e calota')
    campo('envergadura', 'braco', 'Alcance funcional de ponta a ponta, somando ombros, braços, antebraços e alcance visível das mãos')
    campo('envergadura_repouso', 'braco', 'Distância espacial entre as pontas visíveis das mãos na postura de repouso')
    campo('largura_ombros', 'ombro', 'Distância transversal entre as superfícies externas dos ombros')
    campo('osso_ombros', 'ombro', 'Distância entre os pivôs dos ombros')
    campo('osso_quadril', 'quadril', 'Distância entre os pivôs das coxas')
    campo('osso_tronco', 'tronco', 'Distância entre quadril e peito')
    campo('osso_pescoco', 'pescoco', 'Distância entre pescoço e cabeça')
    campo('comprimento_pescoco', 'pescoco', 'Extensão da superfície do pescoço no eixo até a cabeça')
    campo('altura_cabeca', 'cabeca', 'Extensão da cabeça no eixo do tronco')
    campo('comprimento_dorso', 'dorso', 'Extensão das costas no eixo do tronco')
    campo('relevo_dorso', 'dorso', 'Alcance posterior do tórax em relação ao eixo do tronco')
    for r in ('cabeca', 'torax', 'cintura', 'quadril'):
        campo('largura_' + r, r, 'Extensão transversal da superfície entre os percentis 5 e 95')
        campo('profundidade_' + r, r, 'Extensão da superfície de frente para trás entre os percentis 5 e 95')
    for l in LADOS:
        for r, (a, b) in SEGMENTOS.items():
            campo('osso_' + r, r, f'Distância entre os pivôs de {a} e {b}', l)
        campo('osso_pe', 'pe', 'Distância do tornozelo ao pivô dos dedos do pé', l)
        campo('osso_palma', 'mao', 'Distância do pulso à base do dedo de maior alcance identificado', l)
        campo('osso_dedos', 'dedos', 'Soma dos segmentos desse dedo até o último osso identificado', l)
        campo('alcance', 'braco', 'Soma dos segmentos do ombro ao pulso e do pulso à ponta visível', l)
        campo('comprimento_mao', 'mao', 'Alcance da superfície da mão a partir do pulso, incluindo os dedos', l)
        campo('comprimento_pe', 'pe', 'Extensão horizontal do calcanhar à ponta do pé', l)
        campo('comprimento_dedos', 'dedos', 'Maior alcance visível de um dedo a partir da própria base', l)
        campo('comprimento_dedos_pe', 'dedos_pe', 'Alcance da superfície à frente do pivô dos dedos do pé', l)
        for r in SEGMENTOS:
            campo('comprimento_' + r, r, 'Extensão da superfície no eixo entre os pivôs, percentis 2 a 98', l)
        for r in (*SEGMENTOS, *JUNTAS, 'mao', 'pe'):
            campo('largura_' + r, r, 'Maior dimensão transversal local, ou lateral no pé', l)
            campo('espessura_' + r, r, 'Menor dimensão transversal local, ou vertical no pé', l)
        for a, b in RAZOES:
            campo(a + '_por_' + b, a, f'Comprimento visível de {a} dividido pelo de {b}', l, 'razao')
    campo('espessura_pescoco', 'pescoco', 'Menor dimensão da seção do pescoço')
    campo('largura_pescoco', 'pescoco', 'Maior dimensão da seção do pescoço')
    for k, v in list(campos.items()):
        if v['unidade'] == 'm' and k != 'altura':
            campos[k + '_por_altura'] = dict(v, unidade='razao', descricao=v['descricao'] + ', em frações da altura visível')
    return campos


CAMPOS = _campos()


def _adereco(n):
    return forma.ARMA.search(n) or ADERECO.search(n) or ('elbow' not in n.lower() and tipo_apendice(n) != 'outro')


def _eixo(v):
    d = np.linalg.norm(v)
    return v / d if d > 1e-8 else None


def _faixa(x, w, corte=5):
    a, b = quantil(x, w, [corte, 100 - corte])
    return b - a


def _superficie(M, C, visiveis):
    """Voto por região, não pelo maior peso isolado. Costura as ilhas de UV por posição."""
    E = M.E
    regioes = forma._regioes(E, C)
    dedos = np.full(len(E), -1, int)
    for i in E.ordem:
        j, n = int(E.pai[i]), E.nomes[i]
        if _adereco(n) or (j >= 0 and regioes[j] == 'fora'):
            regioes[i] = 'fora'
        elif i == C.get('pescoco') or (j >= 0 and regioes[j] == 'pescoco' and i != C.get('cabeca')):
            regioes[i] = 'pescoco'
        elif regioes[i].startswith('mao_'):
            if j >= 0 and dedos[j] >= 0:
                dedos[i] = dedos[j]
            elif DEDO.search(n):
                dedos[i] = i
    m = M.faces(visiveis) & (M.area > 0) & M.finito[M.F].all(1)
    m &= np.array([not _adereco(n) for n in M.nomes], bool)[M.S]
    F = M.F[m]
    if not len(F):
        return {}, dedos, np.zeros(M.n)
    area = np.bincount(F.ravel(), np.repeat(M.area[m] / 3, 3), M.n)
    nomes, grupo = np.unique(regioes, return_inverse=True)
    pesos = np.zeros((M.n, len(nomes)))
    np.add.at(pesos, (np.arange(M.n)[:, None], grupo[M.b]), M.w)
    total = M.w.sum(1)
    k = pesos.argmax(1)
    valido = (area > 0) & (total > 0) & (pesos[np.arange(M.n), k] > .5 * total)
    q = M.pos[F]
    comp = forma._componentes(M.pos.max() + 1, np.r_[q[:, 0], q[:, 1]], np.r_[q[:, 1], q[:, 2]])[M.pos]
    partes = {}
    for i, nome in enumerate(nomes):
        r, l = nome[:-2], nome[-2:]
        marco = (SEGMENTOS[r][0] + l if r in SEGMENTOS else 'quadril' if nome == 'tronco' else nome)
        if marco not in C:
            continue
        u = np.flatnonzero(valido & (k == i))
        if not len(u):
            continue
        # Armas ou garras sem nome também podem ter peso direto na mão.
        # Prefere a peça com mais superfície local, não uma lâmina fina que
        # por acaso encoste no pivô ou tenha área grande longe do corpo.
        if np.any(comp[u] != comp[u[0]]):
            d = np.linalg.norm(M.p[u] * .01 - E.bind[C[marco], :3, 3], axis=1)
            vizinho = SEGMENTOS[r][1] + l if r in SEGMENTOS else {'mao': 'cotovelo', 'pe': 'joelho'}.get(r, '') + l
            if vizinho in C:
                raio = .4 * np.linalg.norm(E.bind[C[vizinho], :3, 3] - E.bind[C[marco], :3, 3])
                perto = d <= max(raio, d.min() * 1.5)
                escolhido = np.bincount(comp[u[perto]], area[u[perto]]).argmax()
            else:
                escolhido = comp[u[d.argmin()]]
            u = u[comp[u] == escolhido]
        if len(np.unique(M.pos[u])) >= 6:
            partes[str(nome)] = u
    return partes, dedos, area


class _Repouso:
    def __init__(self, E, M, visiveis):
        self.E, self.M = E, M
        C = corpo_amplo(E)
        if C.get('pescoco') == C.get('cabeca'):
            C.pop('pescoco', None)  # reserva útil na animação, não é um pescoço mensurável
        self.C = C = {k: i for k, i in C.items() if not _adereco(E.nomes[i])}
        self.P = {k: E.bind[i, :3, 3] for k, i in C.items()}
        self.p = M.p * .01
        self.partes, self.dedos, self.area = _superficie(M, C, visiveis)
        self.dono = M.b[np.arange(M.n), M.w.argmax(1)]
        self.valores, self.falta, self.confianca = {}, {}, {}
        self.pontas, self.solas = {}, []
        self.faixa_ombros = {}

    def por(self, k, x, confianca='media'):
        if x is not None and np.isfinite(x) and x > 1e-8:
            self.valores[k] = float(x)
            self.confianca[k] = confianca
        else:
            self.falta[k] = 'medida degenerada ou sem extensão resolvível'

    def ligados(self, a, b):
        return a in self.C and b in self.C and self.C[a] != self.C[b] and forma._abaixo(self.E, self.C[b], self.C[a])

    def ossos(self):
        C, P = self.C, self.P
        prop, falta = forma._proporcoes(self.E, C)
        for k, nome in [('ombros', 'osso_ombros'), ('quadris', 'osso_quadril'), ('tronco', 'osso_tronco')] + [
                (r + l, 'osso_' + r + l) for r in SEGMENTOS for l in LADOS]:
            if k in prop:
                self.por(nome, prop[k] * .01, 'alta')
            else:
                self.falta[nome] = falta[k]
        if 'corpo' in prop and any(all('osso_' + r + l in self.valores for r in ('coxa', 'canela')) for l in LADOS):
            self.por('altura_ossea', prop['corpo'] * .01)
        for a, b, k in [('pescoco', 'cabeca', 'osso_pescoco')] + [('pe' + l, 'dedo' + l, 'osso_pe' + l) for l in LADOS]:
            if self.ligados(a, b):
                self.por(k, np.linalg.norm(P[b] - P[a]), 'alta')
            else:
                self.falta[k] = f'sem marcos distintos e ligados de {a} a {b}'
        for l in LADOS:
            if 'mao' + l not in C:
                continue
            dist, palma = {}, {}
            for i in self.E.ordem:
                raiz = self.dedos[i]
                if raiz < 0 or not forma._abaixo(self.E, i, C['mao' + l]):
                    continue
                j = int(self.E.pai[i])
                if i == raiz:
                    palma[i] = np.linalg.norm(self.E.bind[i, :3, 3] - P['mao' + l])
                    dist[i] = 0.
                elif DEDO.search(self.E.nomes[i]) and j in dist:
                    dist[i] = dist[j] + np.linalg.norm(self.E.bind[i, :3, 3] - self.E.bind[j, :3, 3])
            if dist:
                i = max(dist, key=lambda x: dist[x] + palma[self.dedos[x]])
                self.por('osso_palma' + l, palma[self.dedos[i]])
                self.por('osso_dedos' + l, dist[i])

    def secao(self, k, u, eixo, grau='media'):
        """Seção transversal no plano perpendicular ao membro, orientada pela própria superfície."""
        if len(u) < 6 or eixo is None:
            return
        w = self.area[u]
        x = self.p[u] - np.average(self.p[u], axis=0, weights=w)
        x -= np.outer(x @ eixo, eixo)
        _, v = np.linalg.eigh((x.T * w) @ x)
        a, b = sorted(_faixa(x @ e, w) for e in v[:, 1:].T)
        self.por('largura_' + k, b, grau)
        self.por('espessura_' + k, a, grau)

    def segmentos(self):
        for r, (a, b) in dict(SEGMENTOS, pescoco=('pescoco', 'cabeca')).items():
            for l in (('',) if r == 'pescoco' else LADOS):
                k = r + l
                if k not in self.partes or 'osso_' + k not in self.valores:
                    continue
                u = self.partes[k]
                inicio, fim = self.P[a + l], self.P[b + l]
                eixo = _eixo(fim - inicio)
                t = (self.p[u] - inicio) @ eixo
                d = self.valores['osso_' + k]
                self.por('comprimento_' + k, _faixa(t, self.area[u], 2))
                meio = u[(t >= .2 * d) & (t <= .8 * d)]
                if len(meio) < 6 and t.min() < .2 * d and t.max() > .8 * d:
                    self.secao(k, u, eixo, 'baixa')  # malha grosseira sem anel central
                else:
                    self.secao(k, meio, eixo)
                if not l:
                    continue
                for junta, (principal, adjacente) in JUNTAS.items():
                    if principal != r:
                        continue
                    origem = fim if junta in ('pulso', 'tornozelo') else inicio
                    v = u[np.abs((self.p[u] - origem) @ eixo) <= .16 * d]
                    # Em flexão, corte cada lado da junta em seu próprio eixo.
                    # O pé inteiro, por exemplo, cabe no plano do tornozelo.
                    if adjacente + l in self.partes and 'osso_' + adjacente + l in self.valores:
                        outro = self.partes[adjacente + l]
                        delta = self.P[SEGMENTOS[adjacente][0] + l] - origem
                        v = np.r_[v, outro[np.abs((self.p[outro] - origem) @ delta) <= .16 * (delta @ delta)]]
                    self.secao(junta + l, v, eixo)
                    if junta == 'ombro' and len(v) >= 6:
                        self.faixa_ombros[l] = v

    def mao(self, l):
        k = 'mao' + l
        if k not in self.partes:
            return
        u, o = self.partes[k], self.P[k]
        w, x = self.area[u], self.p[u] - o
        d = np.linalg.norm(x, axis=1)
        faixa = quantil(d, w, [93])[0]
        distal = d >= faixa
        direcao = _eixo(np.average(x[distal], axis=0, weights=w[distal]))
        if direcao is None:
            return
        t = x @ direcao
        alcance = quantil(t, w, [98])[0]
        if alcance <= 1e-8:
            return
        self.por('comprimento_' + k, alcance)
        self.pontas[l] = o + direcao * alcance
        self.secao(k, u[(t >= .15 * alcance) & (t <= .75 * alcance)], direcao)
        raizes = self.dedos[self.dono[u]]
        dedos = []
        for i in np.unique(raizes[raizes >= 0]):
            v = u[raizes == i]
            if len(v) >= 6:
                raio = np.linalg.norm(self.p[v] - self.E.bind[i, :3, 3], axis=1)
                dedos.append(quantil(raio, self.area[v], [98])[0])
        if dedos:
            self.por('comprimento_dedos' + l, max(dedos))

    def pe(self, l):
        k, dedo = 'pe' + l, 'dedo' + l
        if k not in self.partes:
            return
        u = self.partes[k]
        w, x = self.area[u], self.p[u]
        self.solas.append(quantil(x[:, 2], w, [2])[0])
        self.por('espessura_' + k, _faixa(x[:, 2], w))
        eixo = _eixo((self.P[dedo] - self.P[k])[:2]) if 'osso_pe' + l in self.valores else None
        confianca = 'media'
        if eixo is None:
            plano = x[:, :2] - np.average(x[:, :2], axis=0, weights=w)
            a, v = np.linalg.eigh((plano.T * w) @ plano)
            if a[1] <= 1.5 * a[0]:
                return
            eixo, confianca = v[:, 1], 'baixa'
        t = x[:, :2] @ eixo
        self.por('comprimento_' + k, _faixa(t, w, 2), confianca)
        self.por('largura_' + k, _faixa(x[:, :2] @ [-eixo[1], eixo[0]], w), confianca)
        if confianca == 'media':
            self.por('comprimento_dedos_pe' + l, quantil(t, w, [98])[0] - self.P[dedo][:2] @ eixo)

    def tronco(self):
        P, partes = self.P, self.partes
        if 'cabeca' in partes and self.solas:
            u = partes['cabeca']
            topo = quantil(self.p[u, 2], self.area[u], [98])[0]
            self.por('altura', topo - min(self.solas), 'media' if len(self.solas) == 2 else 'baixa')
        if 'quadril' not in P or 'peito' not in P:
            return
        coluna = P['peito'] - P['quadril']
        z = _eixo(coluna)
        if z is None:
            return
        for r in ('ombro', 'coxa'):
            if r + '_l' in P and r + '_r' in P:
                x = P[r + '_l'] - P[r + '_r']
                x = _eixo(x - z * (x @ z))
                if x is not None:
                    break
        else:
            return
        y = np.cross(z, x)  # esquerda em +X, costas em +Y
        if len(self.faixa_ombros) == 2:
            a, b = (quantil(self.p[u] @ x, self.area[u], [q])[0]
                    for u, q in ((self.faixa_ombros['_l'], 95), (self.faixa_ombros['_r'], 5)))
            self.por('largura_ombros', a - b)
        if 'cabeca' in partes:
            u = partes['cabeca']
            for nome, eixo in [('altura', z), ('largura', x), ('profundidade', y)]:
                self.por(nome + '_cabeca', _faixa(self.p[u] @ eixo, self.area[u]))
        if 'tronco' not in partes:
            return
        u = partes['tronco']
        p, w = self.p[u] - P['quadril'], self.area[u]
        t = p @ z / np.linalg.norm(coluna)
        costas = p @ y > 0
        if costas.sum() >= 6:
            self.por('comprimento_dorso', _faixa(p[costas] @ z, w[costas], 2))
        for nome, a, b in [('quadril', -.25, .20), ('cintura', .22, .53), ('torax', .65, 1.25)]:
            m = (t >= a) & (t <= b)
            if m.sum() < 6:
                continue
            frente, tras = quantil(p[m] @ y, w[m], [5, 95])
            self.por('largura_' + nome, _faixa(p[m] @ x, w[m]))
            self.por('profundidade_' + nome, tras - frente)
            if nome == 'torax':
                self.por('relevo_dorso', tras)

    def razoes(self):
        v = self.valores
        for l in LADOS:
            for a, b in RAZOES:
                k, j = 'comprimento_' + a + l, 'comprimento_' + b + l
                if k in v and j in v:
                    self.por(a + '_por_' + b + l, v[k] / v[j], self.confianca[k])
            cadeia = ['osso_braco' + l, 'osso_antebraco' + l, 'comprimento_mao' + l]
            if all(k in v for k in cadeia):
                self.por('alcance' + l, sum(v[k] for k in cadeia))
        if len(self.pontas) == 2:
            self.por('envergadura_repouso', np.linalg.norm(self.pontas['_l'] - self.pontas['_r']))
        if {'alcance_l', 'alcance_r', 'osso_ombros'} <= v.keys():
            self.por('envergadura', v['alcance_l'] + v['alcance_r'] + v['osso_ombros'])
        for k, campo in CAMPOS.items():
            if k in v:
                continue
            if k.endswith('_por_altura'):
                base = k.removesuffix('_por_altura')
                if base in v and 'altura' in v:
                    grau = 'baixa' if 'baixa' in (self.confianca[base], self.confianca['altura']) else 'media'
                    self.por(k, v[base] / v['altura'], grau)
                else:
                    self.falta[k] = 'falta ' + (base if base not in v else 'altura')
            elif k in ('altura', 'altura_ossea'):
                self.falta.setdefault(k, 'sem ligação ou superfície suficiente entre pé e cabeça')
            elif k.startswith('envergadura') or k.startswith('alcance'):
                self.falta.setdefault(k, 'faltam segmentos ligados ou ponta de mão visível')
            elif campo['regiao'].startswith('dedos') or k.startswith('osso_palma'):
                self.falta.setdefault(k, 'sem dedo identificado e ligado ou sem extensão mensurável')
            elif not self.partes:
                self.falta.setdefault(k, 'sem superfície corporal visível com peso suficiente')
            else:
                self.falta.setdefault(k, 'sem marcos ligados ou seção visível suficiente em ' + campo['regiao'])


def medir(skl, skn, visiveis=None):
    """Bytes SKL e SKN e nomes de submalhas visíveis (None = todas). Um valor ou uma lacuna por campo."""
    if not isinstance(skl, bytes) or not isinstance(skn, bytes):
        raise ValueError('esperados bytes SKL e SKN')
    try:
        E = Esqueleto(skl)
        if not len(E) or not np.isfinite(E.bind).all() or np.any((E.pai < -1) | (E.pai >= len(E))):
            raise ValueError('esqueleto sem marcos válidos')
        if not len(E.infl) or np.any((E.infl < 0) | (E.infl >= len(E))):
            raise ValueError('paleta de influências inválida')
        M = forma._Modelo(skn, E)
        if not len(M.F) or M.fora or M.sem_osso or not np.isfinite(M.w).all() or (M.w < 0).any():
            raise ValueError('triângulos ou pesos incompatíveis com o esqueleto')
    except (AssertionError, IndexError, TypeError, KeyError, RuntimeError, np.linalg.LinAlgError) as e:
        raise ValueError(f'SKL ou SKN inválido: {e}') from e
    r = _Repouso(E, M, visiveis)
    r.ossos()
    r.segmentos()
    for l in LADOS:
        r.mao(l)
        r.pe(l)
    r.tronco()
    r.razoes()
    return dict(versao=VERSAO, medidas=r.valores, lacunas=r.falta, confianca=r.confianca,
                marcos={k: E.nomes[i] for k, i in r.C.items()},
                limites=['Repouso sem skinScale. Medidas de superfície são estimativas por área e pesos, sem material ou animação.',
                         'Confiança alta para distâncias entre pivôs, média para superfície inferida e baixa para eixos ou apoio incompletos.',
                         'Roupa ou adereço fundido à pele sem identificação própria pode contar. A abertura dos dedos afeta o alcance.'])
