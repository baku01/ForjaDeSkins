"""Réguas da ferramenta: medidas de TODOS os campeões do jogo instalado, um registro por campeão, guardadas ao lado do código (`regua_*.json`)."""
import json
from functools import cache
from pathlib import Path
import numpy as np


def arquivo(nome):
    return Path(__file__).with_name(f'regua_{nome}.json')


@cache
def ler(nome):
    return json.loads(arquivo(nome).read_text(encoding='utf8'))


def refazer(nome, funcao, processos=4):
    """funcao('annie') -> medidas do campeão, ou o motivo de não dar. Grava {campeão: medidas}."""
    from .estudo import campeoes
    from .projeto import paralelo
    C = sorted(campeoes())
    R = dict(zip(C, paralelo([(funcao, c) for c in C], processos)))
    ruins = {c: x for c, x in R.items() if not isinstance(x, dict) or not x}
    arquivo(nome).write_text(json.dumps({c: x for c, x in R.items() if c not in ruins}, ensure_ascii=False, separators=(',', ':')), encoding='utf8')
    ler.cache_clear()
    print(f'régua {nome}: {len(C) - len(ruins)} de {len(C)} campeões' + (f'; sem medida: {", ".join(ruins)}' if ruins else ''))
    return ruins


def junta(R):
    """{campeão: {medida: valor ou [valores]}} -> {medida: [todos os valores]}"""
    r = {}
    for x in R.values():
        for k, v in x.items():
            r.setdefault(k, []).extend(v if isinstance(v, list) else [v])
    return r


def faixa(nome, ps=(10, 50, 90)):
    """{medida: percentis} entre todos os valores de todos os campeões"""
    return {k: np.percentile(v, ps).tolist() for k, v in junta(ler(nome)).items()}


def clipes(nome, cats=None):
    """Todos os clipes da skin padrão de um campeão instalado, com a categoria da base. -> (Esqueleto, [(categoria, clipe, T, R, S, fps do jogo)])"""
    import tempfile
    from . import estudo as e, formatos as fm
    from .esqueleto import Esqueleto
    w = fm.Wad(e.campeoes()[nome])
    b = fm.Bin(w.ler(f'data/characters/{nome}/skins/skin0.bin'))
    p = next(f for x in b.entradas for f in fm.percorrer(x) if f.hash == fm.H('skinMeshProperties'))
    C, r, cat, visto = e.grafo_de(w, nome)[0], [], {}, set()
    with tempfile.TemporaryDirectory(prefix='regua_') as d:
        a = Path(d) / 'a'

        def pega(rel):
            a.write_bytes(w.ler(rel if isinstance(rel, int) else rel.lower()))
            return a
        E = Esqueleto(pega(fm.valor(p, 'skeleton')))
        for h, c in C.items():
            q, f = e.categoria_do(C, h, cat), e.arquivo_do(c)
            if f is None or cats and q not in cats or f in visto:
                continue
            visto.add(f)
            try:
                T, R, S, _, _ = fm.ler_anm(pega(f), E.sk)
            except (KeyError, ValueError, IndexError):             # clipe que mora em outro WAD ou de formato antigo
                continue
            t = fm.valor(c, 'mTickDuration')
            r.append((q, e.nome(h), T, R, S, 1 / t if t else 30.))
    return E, r


# Cinco campeões com osso de nome próprio (Vel'Koz, Zac, Lillia, Rek'Sai, Skarner): sem isto ficariam fora da régua
PROPRIOS = dict(quadril=('pelvis_skn', 'root'), peito=('spine3_skn', 'torso_a', 'upper_spine3', 'c_toparmor1'), cabeca=('head_skn', 'eyeball'), mao=('{}_palm_skn', '{}_claw', '{}_arm15'),
                cotovelo=('{}_armnoodle3_skn', '{}_claw_a', '{}_elbowlower', '{}_arm8'), pe=('{}_toe_skn', '{}_legfront_d', '{}_front_foot', '{}_front_kneelower'),
                joelho=('{}_legnoodle3_skn', '{}_legfront_b', '{}_front_knee', '{}_front_kneeupper'))


def corpo(E):
    """{parte: índice do osso}: o reconhecimento da base mais os nomes próprios acima"""
    from .base import medir
    C, N = medir.corpo(E), [n.lower() for n in E.nomes]
    for k, v in PROPRIOS.items():
        for l in ('_l', '_r') if '{}' in v[0] else ('',):
            if k + l not in C and (n := next((x for p in v if (x := p.format(l[1:])) in N), None)):
                C[k + l] = N.index(n)
    return C


def partes(E):
    """As partes do corpo com os nomes de `qualidade`; esqueleto de nomes próprios passa pelo reconhecimento acima"""
    from .qualidade import partes as comuns
    p = {k: i for k, i in comuns(E).items() if i is not None}
    if len(p) < 7:
        C = corpo(E)
        p.update({b: C[a] for a, b in dict(quadril='quadril', peito='peito', cabeca='cabeca', mao_l='maoE', mao_r='maoD', cotovelo_l='cotE', cotovelo_r='cotD', joelho_l='joeE', joelho_r='joeD', pe_l='peE', pe_r='peD').items() if a in C})
    return p
