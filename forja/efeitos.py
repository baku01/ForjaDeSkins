"""Efeitos: cor de partícula, material e textura de VFX.

Uma partícula tem a cor em DOIS lugares, multiplicados: o BIN (birthColor/color, com curvas) e a textura.
Trocar só um deles deixa a cor antiga vazando. Materiais do personagem (brilho, camada que rola) também
ficam no BIN e NÃO aparecem na prévia: sempre rode `f inspecionar --eventos` e leia os overrides.
"""
import re

import numpy as np
from . import formatos as fm
from .formatos import H, campo, percorrer, valor

SISTEMA, MATERIAL, COR = H('VfxSystemDefinitionData'), H('StaticMaterialDef'), H('ValueColor')
VETOR4 = 13
NAO_COR = ('distort', 'normal', 'erod', 'erosion', 'mask', 'noise')      # textura-dado: nunca recolorir


def ligados(b):
    """BINs ligados ao da skin em que moram efeitos, quase todos feitos para várias skins. Os outros dois que ela liga são o do grafo de animação e o do campeão."""
    return list(dict.fromkeys(l.lower() for l in b.links if '/animations/' not in l.lower() and not re.search(r'/(\w+)/\1\.bin$', l.lower())))


def sistemas(b, filtro=''):
    return [e for e in b.entradas if e.classe == SISTEMA and filtro.lower() in (valor(e, 'particleName') or '').lower()]


def cores(no):
    """Listas [r, g, b, a] editáveis de um sistema/emissor: constantes, curvas e fresnel."""
    for f in percorrer(no):
        if f.hash == H('fresnelColor') and f.tipo == VETOR4 and f.dado:
            yield f.dado
        if f.classe == COR and isinstance(f.dado, list):
            v = campo(f, 'constantValue')
            if v is not None and v.dado:
                yield v.dado
            d = campo(f, 'dynamics')
            if d is not None and isinstance(d.dado, list):
                for x in valor(d, 'values') or []:
                    if isinstance(x, list):
                        yield x


def bicolor(quente, frio, corte=.05, claro=.55):
    """Regra de cor: tons quentes -> `quente`, frios -> `frio`, brancos ficam brancos, intensidade igual (vale HDR)."""
    q, k = np.array(quente, float), np.array(frio, float)

    def f(rgb):
        rgb = np.asarray(rgb, float)
        hi, lo = rgb.max(-1, keepdims=True), rgb.min(-1, keepdims=True)
        s = hi - lo
        r, g, b = np.moveaxis(rgb, -1, 0)
        alvo = np.where(((r > b * 1.15) & (r >= g * .9))[..., None], q, k)
        x = np.clip(lo / np.maximum(hi, 1e-8) / claro, 0, 1)      # quase branco no original continua quase branco
        return np.where(s > corte * hi, lo + s * (alvo * (1 - x) + x), rgb)
    return f


def tingir(b, regra, filtro='', pular=()):
    """Aplica a regra a todas as cores dos sistemas. -> quantas mudaram"""
    n = 0
    for s in sistemas(b, filtro):
        for em in (valor(s, 'complexEmitterDefinitionData') or []) + (valor(s, 'simpleEmitterDefinitionData') or []):
            if any(p in (valor(em, 'emitterName') or '').lower() for p in pular):
                continue
            for c in cores(em):
                novo = regra(np.array(c[:3]))
                if np.abs(novo - c[:3]).max() > 1e-3:
                    c[:3] = [float(x) for x in novo]
                    n += 1
    return n


def texturas(b):
    """Texturas de cor que os efeitos do BIN usam, sem as de dado (`NAO_COR`)."""
    citadas = {x.lower() for s in sistemas(b) for x in fm.valores(s) if isinstance(x, str) and x.lower().endswith('.tex')}
    return {t for t in citadas if not any(k in t.rpartition('/')[2] for k in NAO_COR)}


def emissores(b, filtro=''):
    """(nome do sistema, emissor) de todos os sistemas."""
    for s in sistemas(b, filtro):
        for em in (valor(s, 'complexEmitterDefinitionData') or []) + (valor(s, 'simpleEmitterDefinitionData') or []):
            yield valor(s, 'particleName') or '', em


def trocar_textura(b, trocas):
    """Aponta os efeitos para arquivos próprios. Arquivo partilhado (assets/shared, outra skin, base) nunca é sobrescrito:
    mudaria outros campeões. `trocas`: {trecho do caminho antigo: caminho novo}. -> quantas"""
    n = 0
    for _, em in emissores(b):
        for f in percorrer(em):
            if isinstance(f.dado, str):
                novo = next((v for k, v in trocas.items() if k in f.dado.lower()), None)
                if novo:
                    f.dado, n = novo, n + 1
    return n


def encorpar(b, texturas, tinta=(1., 1., 1.), pular=()):
    """Luz somada -> matéria opaca nos emissores que usam essas texturas: somar não desenha preto, gosma precisa tapar o fundo.
    O apagar que estava na cor (até o preto) passa para o alfa, senão a mancha escura ficaria até sumir de uma vez. -> quantos"""
    n = 0
    for nome, em in emissores(b):
        t, m = (valor(em, 'texture') or '').lower(), campo(em, 'blendMode')
        if m is None or m.dado != 4 or not any(x in t for x in texturas) or any(x in nome.lower() for x in pular):
            continue
        L = [c for c in cores(em) if len(c) == 4]
        pico = max([max(c[:3]) for c in L] or [1])
        for c in L:
            f = max(c[:3]) / max(pico, 1e-6)
            c[3], c[:3] = float(c[3] * min(1, f * 1.4)), [float(x) for x in tinta]
        m.dado, n = 1, n + 1
    return n


def ganho(b, sistema, k, texturas=(), alfa=1.):
    """Multiplica o brilho (HDR) das camadas de um sistema: devolve a leitura que `./f vfx` acusou como perdida. -> camadas"""
    n = 0
    for _, em in emissores(b, sistema):
        t = (valor(em, 'texture') or '').lower()
        if texturas and not any(x in t for x in texturas):
            continue
        c = campo(em, 'Color') or campo(em, 'birthColor')
        for x in cores(c) if c is not None else ():
            x[:3] = [float(v * k) for v in x[:3]]
            if alfa != 1 and len(x) == 4:                              # matéria escura se lê pela opacidade, não pelo brilho
                x[3] = float(min(1, x[3] * alfa))
        n += c is not None
    return n


def material(b, **valores):
    """Muda parâmetros de shader por nome em todos os materiais do BIN. -> {nome: quantos}"""
    r = {}
    for e in b.entradas:
        if e.classe != MATERIAL:
            continue
        for p in valor(e, 'paramValues') or []:
            n = valor(p, 'name')
            v = campo(p, 'value')
            if n in valores and v is not None:
                v.dado[:] = [float(x) for x in valores[n]]
                r[n] = r.get(n, 0) + 1
    return r


def recolorir_tex(origem, destino, regra):
    a = fm.ler_tex(origem)
    c = regra(a[..., :3].astype(float) / 255) * 255
    fm.gravar_tex(destino, np.concatenate([c, a[..., 3:]], -1) if a.shape[-1] == 4 else c, origem)
