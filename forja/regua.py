"""Réguas da ferramenta: medidas de TODOS os campeões do jogo instalado, um registro por campeão, guardadas ao lado do código (`regua_*.json`)."""
import json
from functools import cache
from pathlib import Path
import numpy as np
from .anatomia import PROPRIOS, corpo_amplo as corpo, partes_com_reserva as partes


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
    R = dict(zip(C, paralelo([(funcao, c) for c in C], processos, folego=6)))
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


