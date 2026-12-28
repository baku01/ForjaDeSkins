"""Material no tempo: vínculo, shader, passe, textura, máscara, UV e as curvas de alfa, emissão, cor e visibilidade de uma versão contra as de outra.

`comparar(atual, referencia)` recebe dois dicts com os `CAMPOS` e diz `reprovado` (há diferença provada), `aprovado` (tudo medido nos dois lados e nada chegou ao limite) ou `inconclusivo`.
O que falta, não é número, tem outro tamanho ou outro relógio nunca vira aprovação: entra em `medidas` com o motivo. Diferença não é defeito artístico, e ser igual não prova que ficou bom.

Cada campo é um valor só ou {região: valor}, com as mesmas regiões dos dois lados:
  vinculos       {região: material}, sempre por região. Região que só um lado tem é vínculo rompido ou novo
  shader, passe  texto
  espaco         'srgb' ou 'linear': como os números da textura viram luz
  textura        (h, w, 3 ou 4), 0 a 1 ou uint8. Sem alfa vale opaca
  mascara        (h, w) ou (h, w, canais), 0 a 1 ou uint8
  uv             (vértices, 2), na mesma ordem de vértices
  alfa, emissao, cor, visibilidade   um valor por quadro, ou (quadros, canais). None ou NaN é quadro sem medida
  fps            quadros por segundo das curvas
Também aceita `lacunas` ({campo: por que não foi medido}), `catalogo` (a consulta do projeto) e `arquivos` (de onde saiu), como em `medir_projeto`.

Cada achado traz `causa` quando uma operação só explica a diferença inteira (canal trocado, espelho, deslocamento, atraso): é hipótese testada contra os dados. None: nenhuma das testadas explica.
Quem chama com valores soltos responde pelo registro de catálogo deles; com projeto, sem registro igual nos dois lados o resultado é inconclusivo.
"""
from itertools import permutations
from pathlib import Path

import numpy as np

from . import formatos as fm, grafo, integral
from .assinaturas import digest
from .deformacoes import tempo
from .medidas_vfx import linear

CATEGORIAS = ('vinculos', 'shader', 'passe', 'espaco')
IMAGENS = ('textura', 'mascara')
CURVAS = dict(alfa='fracao', emissao='intensidade', cor='intensidade', visibilidade='fracao')
CAMPOS = (*CATEGORIAS, *IMAGENS, 'uv', *CURVAS, 'fps')
EXTRAS = ('lacunas', 'catalogo', 'arquivos')
PISO = 2 / 255                                      # dois níveis de 8 bits: um só é o arredondamento de gravar e reler
LIMITES = {k: PISO for k in (*IMAGENS, 'uv', *CURVAS)}      # na UV é fração da textura, e o padrão nunca passa de um pixel dela
EPS = 1e-6                                          # as texturas chegam em float32


def _de(x, regiao):
    return x.get(regiao) if isinstance(x, dict) else x


def _n(x):
    return round(float(x), 6)


def _relogio(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if np.isfinite(x) and x > 0 else None


def _imagem(x):
    x = np.asarray(x)
    return x.astype(np.float32) / 255 if x.dtype == np.uint8 else x.astype(float)


def _opaca(x):
    return np.dstack([x, np.ones(x.shape[:2])]) if x.ndim == 3 and x.shape[2] == 3 else x


class _Laudo:
    def __init__(self):
        self.achados, self.medidas = [], []

    def falta(self, campo, regiao, motivo):
        self.medidas.append(dict(propriedade=campo, regiao=regiao, estado='inconclusivo', valor=None, unidade=None, limite=None, motivo=motivo))

    def mede(self, campo, regiao, valor, unidade, limite, achados=(), **mais):
        """`achados`: [dict(valor, quadros, causa, ...)] do que chegou ao limite."""
        self.medidas.append(dict(propriedade=campo, regiao=regiao, estado='reprovado' if achados else 'aprovado', valor=valor, unidade=unidade, limite=limite, motivo=None, **mais))
        self.achados += [dict(propriedade=campo, regiao=regiao, unidade=unidade, limite=limite) | dict(quadros=None, causa=None) | a for a in achados]


# ------------------------------------------------------------------ cada tipo de propriedade
def _pares(r, campo, atual, referencia):
    """[(região ou None, valor atual, valor de referência)] do que os dois lados têm. O resto vira lacuna."""
    a, b = atual.get(campo), referencia.get(campo)
    faltam = [(nome, m) for nome, m, x in (('atual', atual, a), ('referência', referencia, b)) if x is None or isinstance(x, dict) and not x]
    if faltam:
        ditos = [f'ausente em {nome}' + (f': {d}' if (d := (m.get('lacunas') or {}).get(campo)) else '') for nome, m in faltam]
        r.falta(campo, None, '; '.join(dict.fromkeys(ditos)))
        return []
    if isinstance(a, dict) != isinstance(b, dict):
        r.falta(campo, None, 'um lado traz um valor por região e o outro, um só')
        return []
    if not isinstance(a, dict):
        return [(None, a, b)]
    L = []
    for k in dict.fromkeys([*b, *a]):
        x, y = a.get(k), b.get(k)
        rompe = campo == 'vinculos' and (k in a) != (k in b) and (x or y)
        if rompe or x is not None and y is not None:
            L.append((k, x, y))
        else:
            r.falta(campo, str(k), 'sem medida em ' + ' e '.join(n for n, v in (('atual', x), ('referência', y)) if v is None))
    return L


def _categoria(r, campo, L):
    antes = {}
    for k, _, y in L:
        antes.setdefault(str(y), []).append(str(k))
    for k, x, y in L:
        regiao = None if k is None else str(k)
        if '' in (x, y):
            r.falta(campo, regiao, 'nome vazio')
            continue
        causa = None
        if campo == 'vinculos' and x != y:
            causa = ('vínculo rompido: a região não tem mais material' if x is None else 'vínculo novo: a referência não tem esta região' if y is None
                     else f'o material era de {", ".join(antes[str(x)])}' if str(x) in antes else 'material que a referência não usa')
        dito = f'{"nenhum" if y is None else y} -> {"nenhum" if x is None else x}'
        r.mede(campo, regiao, dito if x != y else str(x), 'nome', 'igual', [dict(valor=dito, causa=causa)] if x != y else [])


def _explica(a, limite, tentativas):
    """O nome da primeira operação que, aplicada à referência, dá a versão atual inteira."""
    for nome, b in tentativas:
        if b.shape == a.shape and (np.abs(a - b) < limite).all():
            return nome
    return None


def _operacoes(campo, b):
    if campo == 'textura' and b.ndim == 3 and b.shape[2] >= 3:
        for p in permutations(range(3)):
            if p != (0, 1, 2):
                yield 'canais trocados: RGB agora traz o antigo ' + ''.join('RGB'[i] for i in p), b[..., [*p, *range(3, b.shape[2])]]
    yield 'imagem espelhada na horizontal', b[:, ::-1]
    yield 'imagem espelhada na vertical', b[::-1]
    yield 'imagem girada em meia volta', b[::-1, ::-1]
    if campo == 'mascara':
        yield 'máscara invertida', 1 - b


def _imagens(r, campo, k, a, b, limite, espacos=(None, None)):
    a, b = _imagem(a), _imagem(b)
    if campo == 'textura':
        a, b = _opaca(a), _opaca(b)
    if a.shape != b.shape or a.ndim not in (2, 3) or not a.size:
        return r.falta(campo, k, f'tamanhos que não se comparam: {list(a.shape)} e {list(b.shape)}')
    unidade = 'fracao'
    if campo == 'textura' and None not in espacos and espacos[0] != espacos[1] and not np.array_equal(a, b):
        if not {*espacos} <= {'srgb', 'linear'}:                       # números iguais em espaços diferentes: a causa é o espaço, já dita
            return r.falta(campo, k, f'não sei levar {espacos[1]} e {espacos[0]} à mesma luz')
        a, b = (np.concatenate([linear(x[..., :3]), x[..., 3:]], -1) if e == 'srgb' and x.ndim == 3 else linear(x) if e == 'srgb' else x for x, e in zip((a, b), espacos))
        unidade = 'fracao, em luz linear'
    d = np.abs(a - b)
    vale = np.isfinite(d)
    if not vale.all():
        r.falta(campo, k, f'{100 * (~vale).mean():.3g}% dos valores não são número')
        if not vale.any():
            return
    p = np.where(vale, d, 0)
    p = p.max(-1) if p.ndim == 3 else p
    ruim, maior, L = p >= limite - EPS, _n(p.max()), []
    if ruim.any():
        y, x = np.nonzero(ruim)
        L = [dict(valor=maior, causa=_explica(a, limite, _operacoes(campo, b)), area=_n(ruim.mean()), caixa_px=[int(x.min()), int(y.min()), int(x.max()), int(y.max())])]
    r.mede(campo, k, maior, unidade, limite, L, media=[_n(np.nanmean(np.where(np.isfinite(z), z, np.nan))) for z in (b, a)])


def _uv(r, k, a, b, limite):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if a.shape != b.shape or a.ndim != 2 or a.shape[1] != 2 or not len(a):
        return r.falta('uv', k, f'malhas que não se comparam vértice a vértice: {list(a.shape)} e {list(b.shape)}')
    vale = np.isfinite(a - b).all(1)
    if not vale.all():
        r.falta('uv', k, f'{int((~vale).sum())} vértices sem número')
        if not vale.any():
            return
    a, b = a[vale], b[vale]
    d = np.abs(a - b).max(1)
    ruim, maior, L = d >= limite - EPS, _n(d.max()), []
    if ruim.any():
        passo = np.median(a - b, axis=0)
        L = [dict(valor=maior, vertices=_n(ruim.mean()), causa=_explica(a, limite, (
            ('UV espelhada em U', b * [-1, 1] + [1, 0]), ('UV espelhada em V', b * [1, -1] + [0, 1]), ('UV girada em meia volta', 1 - b), ('U e V trocados', b[:, ::-1]),
            (f'UV deslocada por igual: {passo[0]:.4g} em U e {passo[1]:.4g} em V', b + passo))))]
    r.mede('uv', k, maior, 'fracao da textura', limite, L)


def _atraso(a, b, limite, fps):
    """O menor deslocamento no tempo que faz a curva atual ser a de referência no trecho em comum. Só vale se a referência varia nesse trecho."""
    for q in range(1, len(a) // 2 + 1):
        for nome, x, y in (('mais tarde', a[q:], b[:-q]), ('mais cedo', a[:-q], b[q:])):
            if (np.abs(x - y) < limite).all() and np.ptp(y, axis=0).max() >= limite:
                return f'a mesma curva {q} {"quadro" if q == 1 else "quadros"} {nome} ({q * 1000 / fps:.4g} ms)'
    return None


def _curva(r, campo, k, a, b, limite, relogios):
    if None in relogios or not np.isclose(*relogios, rtol=1e-6, atol=0):
        return r.falta(campo, k, 'sem o mesmo relógio nos dois lados')
    a, b, fps = np.asarray(a, float), np.asarray(b, float), relogios[0]
    if a.shape != b.shape or a.ndim not in (1, 2) or not a.size:
        return r.falta(campo, k, f'curvas que não se comparam quadro a quadro: {list(a.shape)} e {list(b.shape)}')
    a, b = a.reshape(len(a), -1), b.reshape(len(b), -1)
    d = a - b
    vale = np.isfinite(d).all(1)
    if not vale.all():
        r.falta(campo, k, f'{int((~vale).sum())} de {len(vale)} quadros sem número')
        if not vale.any():
            return
    d = np.where(vale[:, None], d, 0)
    sinal = np.where(vale, d[np.arange(len(d)), np.abs(d).argmax(1)], np.nan)       # com sinal, no canal que mais mudou
    E = tempo.episodios(sinal, fps, regiao=k or campo, tipo=campo, entrada=limite, saida=limite / 2)
    atraso, L = _atraso(a, b, limite, fps) if E else None, []
    for e in E:
        s = slice(e['inicio'], e['fim'] + 1)
        apagou = (np.abs(a[s]) < limite).all() and (np.abs(b[s]).max(1) >= limite).all()
        L.append(dict(valor=_n(e['intensidade']), quadros=[int(e['inicio']), int(e['fim'])], pico=int(e['pico']), inicio_ms=_n(e['inicio_ms']), duracao_ms=_n(e['duracao_ms']),
                      causa=atraso or ('zerada num trecho em que a referência tem valor' if apagou else None)))
    r.mede(campo, k, _n(sinal[np.nanargmax(np.abs(sinal))]), CURVAS[campo], limite, L)


# ------------------------------------------------------------------ a comparação
def _registro(r, atual, referencia):
    """Medida de projeto só se compara com o mesmo registro de catálogo dos dois lados. -> pode comparar?"""
    C = [m.get('catalogo') for m in (atual, referencia)]
    if C == [None, None]:
        return True
    ruim = next(((c or {}).get('motivo') or 'um dos lados não foi consultado' for c in C if (c or {}).get('estado') != 'ok'), None)
    if ruim is None and C[0].get('assinatura') != C[1].get('assinatura'):
        ruim = 'os dois lados vêm de registros diferentes'
    if ruim:
        r.falta('catalogo', None, ruim)
    return not ruim


def comparar(atual, referencia, *, limites=None):
    """-> dict(estado, motivo, achados, medidas, limites). `limites`: {propriedade: diferença a partir da qual conta}, por cima de `LIMITES`."""
    limites = dict(limites or {})
    if ruins := [k for k, v in limites.items() if k not in LIMITES or _relogio(v) is None]:
        raise ValueError(f'limite precisa ser número positivo de uma destas: {", ".join(LIMITES)}. Recebi {ruins}')
    T, r = LIMITES | limites, _Laudo()
    registrado = _registro(r, atual, referencia)
    for k in dict.fromkeys([*referencia, *atual]):
        if k not in CAMPOS and k not in EXTRAS:
            r.falta(str(k), None, 'propriedade que este módulo não sabe comparar')
    for campo in CATEGORIAS:
        _categoria(r, campo, _pares(r, campo, atual, referencia))
    for k, x, y in _pares(r, 'fps', atual, referencia):
        x, y, onde = _relogio(x), _relogio(y), None if k is None else str(k)
        if x is None or y is None or not np.isclose(x, y, rtol=1e-6, atol=0):
            r.falta('fps', onde, 'relógio inválido' if None in (x, y) else f'relógios diferentes: {y:g} e {x:g} quadros por segundo')
        else:
            r.mede('fps', onde, x, 'quadros/s', 'igual')
    for campo in (*IMAGENS, 'uv', *CURVAS):
        for k, x, y in _pares(r, campo, atual, referencia):
            onde = None if k is None else str(k)
            try:
                if campo in IMAGENS:
                    _imagens(r, campo, onde, x, y, T[campo], [_de(m.get('espaco'), k) for m in (atual, referencia)])
                elif campo == 'uv':
                    lados = [max(np.shape(t)[:2]) for m in (atual, referencia) if np.ndim(t := _de(m.get('textura'), k)) >= 2]
                    _uv(r, onde, x, y, T['uv'] if 'uv' in limites else min([T['uv'], *(1 / n for n in lados if n)]))
                else:
                    _curva(r, campo, onde, x, y, T[campo], [_relogio(_de(m.get('fps'), k)) for m in (atual, referencia)])
            except (TypeError, ValueError) as e:
                r.falta(campo, onde, f'valor ilegível: {str(e)[:120]}')
    nome = lambda x: x['propriedade'] + (f' em {x["regiao"]}' if x['regiao'] else '')
    lista = lambda L: ', '.join(L[:4]) + (f' e mais {len(L) - 4}' if len(L) > 4 else '')
    faltas = [x for x in r.medidas if x['estado'] == 'inconclusivo']
    ditos = [f'{len(r.achados)} {"diferença" if len(r.achados) == 1 else "diferenças"} no limite ou acima: ' + lista(list(dict.fromkeys(map(nome, r.achados))))] if r.achados else []
    if faltas:
        ditos.append('sem evidência para ' + lista([f'{nome(x)} ({x["motivo"]})' for x in faltas]))
    return dict(estado='inconclusivo' if not registrado else 'reprovado' if r.achados else 'inconclusivo' if faltas else 'aprovado',
                motivo='; '.join(ditos) or 'todas as propriedades foram medidas nos dois lados e nenhuma chegou ao limite', achados=r.achados, medidas=r.medidas, limites=T)


# ------------------------------------------------------------------ o que os arquivos de um projeto provam
SEM_MATERIAL = 'sem material declarado'
NAO_MEDIDO = dict(
    espaco='o arquivo de textura não diz em que espaço de cor o jogo a lê',
    mascara='qual canal ou textura o shader usa como máscara não se lê no arquivo',
    alfa='a transparência por quadro é do shader e do jogo, não do arquivo',
    emissao='a emissão por quadro é do shader e do jogo, não do arquivo',
    cor='a cor por quadro é do shader e do jogo, não do arquivo')


def _texto(x):
    return f'{x:08x}' if isinstance(x, int) else str(x)


def _material(e):
    """(shader com macros e chaves ligadas, estado de mistura dos passes) de um StaticMaterialDef. None no que ele não declara."""
    P = [p for t in fm.valor(e, 'techniques') or [] for p in fm.valor(t, 'passes') or []]
    if not P or any(fm.valor(p, 'shader') is None for p in P):
        return None, None
    liga = sorted(str(fm.valor(q, 'name')) for q in fm.valor(e, 'switches') or [] if fm.valor(q, 'on', True))
    macros = sorted(f'{k}={v}' for k, v in fm.valor(e, 'shaderMacros') or [])
    mistura = [' '.join(f'{c}={fm.valor(p, c, "padrão")}' for c in ('blendEnable', 'srcColorBlendFactor', 'dstColorBlendFactor', 'cullEnable', 'depthEnable')) for p in P]
    return ' | '.join([' + '.join(_texto(fm.valor(p, 'shader')) for p in P), *macros, *liga]), ' + '.join(mistura)


def _skin(proj, le, modelo, nomes):
    """{submalha: (material, shader, passe, caminho da textura)} pelo BIN da skin. Sem ele sobra a textura do skin.toml, e o material fica desconhecido."""
    cfg = proj.modelos()[modelo]
    b = fm.ler_bin(le(cfg['bin'])) if cfg.get('bin') else None
    s = next((c for e in b.entradas if (c := fm.campo(e, 'skinMeshProperties')) is not None), None) if b else None
    if s is None:
        tx = cfg.get('texturas') or {}
        return {n: (None, None, None, tx.get(n, tx.get('*'))) for n in nomes}
    onde, r = grafo.caminhos(proj), {}
    mats = {e.hash: e for e in b.entradas if e.classe == fm.H('StaticMaterialDef')}
    troca = {str(fm.valor(o, 'submesh') or '').lower(): o for o in fm.valor(s, 'materialOverride') or []}
    for n in nomes:
        o = troca.get(n.lower(), s)
        k, t = fm.valor(o, 'Material'), fm.valor(o, 'texture') or fm.valor(s, 'texture')
        shader, passe = (SEM_MATERIAL, SEM_MATERIAL) if not k else _material(mats[k]) if k in mats else (None, None)
        if k in mats:
            S = {str(fm.valor(q, 'TextureName') or '').lower(): fm.valor(q, 'texturePath') for q in fm.valor(mats[k], 'samplerValues') or []}
            t = next((v for c, v in S.items() if 'diffuse' in c), None)              # sem amostrador de cor conhecido, a textura fica desconhecida
        elif k:
            t = None
        r[n] = (_texto(k) if k else SEM_MATERIAL, shader, passe, onde.get(t) if isinstance(t, int) else t)
    return r


def medir_projeto(proj, *, original=False, modelo='principal', clipes=None):
    """Os `CAMPOS` que os arquivos provam, por submalha, e as curvas por 'clipe/submalha', para `comparar`. `clipes`: nomes curtos ou inteiros; sem eles, todos os do grafo. Não grava nada no projeto.

    O que é do shader ou do jogo fica em `lacunas`, então a comparação de dois projetos pode reprovar, mas sem outra fonte para esses campos nunca aprova."""
    arquivos, texturas, lacunas = {}, {}, dict(NAO_MEDIDO)
    catalogo = integral.consultar(proj.pasta)

    def le(rel):
        f = (proj.orig if original else proj.novo)(rel.lower())
        arquivos[rel.lower()] = dict(sha256=digest(f).hex()[:16], origem='original' if f.is_relative_to(proj.original) else 'exportado')
        return f

    def textura(rel):
        if rel not in texturas:
            try:
                texturas[rel] = fm.ler_tex(le(rel)) if rel else None
            except (OSError, ValueError) as e:
                texturas[rel] = None
                lacunas['textura'] = f'{rel}: {type(e).__name__}'
        return texturas[rel]

    malha = fm.ler_skn(le(proj.rel(modelo, 'skn')))
    nomes = [s[0] for s in malha['subs']]
    M = _skin(proj, le, modelo, nomes)
    r = dict(vinculos={n: x[0] for n, x in M.items()}, shader={n: x[1] for n, x in M.items()}, passe={n: x[2] for n, x in M.items()}, textura={n: textura(x[3]) for n, x in M.items()},
             uv={n: malha['v']['uv'][v0:v0 + nv].astype(float) for n, v0, nv, *_ in malha['subs']}, visibilidade={}, fps={})
    if proj.modelos()[modelo].get('bin_anim'):
        sk = fm.ler_skl(le(proj.rel(modelo, 'skl')))
        le(proj.rel(modelo, 'bin_anim'))
        for anm, ve in grafo.visibilidade(proj, modelo, nomes, original).items():
            clipe = Path(anm).stem
            if clipes is not None and not any(clipe.lower() == c.lower() or clipe.lower().endswith('_' + c.lower()) for c in clipes):
                continue
            try:
                quadros, fps = len(fm.ler_anm(le(anm), sk)[0]), grafo.ritmo(proj, anm, modelo, original)
            except (OSError, ValueError) as e:
                lacunas['visibilidade'] = f'{clipe}: {type(e).__name__}'
                quadros, fps = 0, None
            vistos = [ve(q) for q in range(quadros)]
            for n in nomes:
                r['visibilidade'][f'{clipe}/{n}'] = [float(n in v) for v in vistos] or None
                r['fps'][f'{clipe}/{n}'] = fps
    if not r['visibilidade']:
        lacunas.setdefault('visibilidade', 'nenhum clipe pedido está no grafo')
        lacunas['fps'] = lacunas['visibilidade']
    return r | dict(lacunas=lacunas, catalogo=catalogo, arquivos=arquivos)
