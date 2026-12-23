"""O que se VÊ de um efeito, quadro a quadro: `./f vfx NOME Q_tar --medir`.

`inventario` compara como o efeito é CONSTRUÍDO e `vfx` compara com o do próprio Zed; nenhum dos dois via que os nossos liam como novelo de arame: fios finos demais, quase
parados do 0,2 ao 0,5 s. Aqui cada instante vira números, os mesmos em qualquer campeão:
  massa    quanto do desenho sobra quando se tira 4 % da largura da borda (1 = blocos cheios, 0 = só fio)
  risco    comprimento de contorno por área (alto = miúdo, chiado)
  muda     quanto do desenho troca a cada 1/30 s enquanto ele está inteiro (0 = parado)
  escuro   parte mais escura que o chão (matéria) contra luz
  pico     em que ponto da vida a área é a maior;  cai: quanto resta de área a 60 % da vida
"""
import re
import shutil
import tempfile
from pathlib import Path
import numpy as np
from . import efeitos as ef, formatos as fm, inventario as iv
from .formatos import H, valor
from .previa_vfx import CHAO, Previa

MEDIDAS = ('massa', 'risco', 'muda', 'escuro', 'pico', 'cai', 'area')


def riot():
    """{medida: (p10, p50, p90)} de todos os impactos da skin padrão de todos os campeões (`regua_impacto.json`)"""
    from . import regua
    return {k: np.percentile([m[k] for c in regua.ler('impacto').values() for m in c.values()], (10, 50, 90)).tolist() for k in MEDIDAS}


IMPACTO = r'_(ba|aa|q|w|e|r)\d*_.*(tar|hit|imp|cas|pop|kill|explo|burst|swipe|slash)'
FORA = r'indic|range|warn|trail|mis(?!s)|buf|idle|sound|child|glow|shield|ready|tell|telegraph|self_loop'


class DoWad(Previa):
    """A mesma prévia lendo de um WAD (campeão instalado ou mod aberto) em vez de um projeto. w: objeto com ler(caminho)."""

    def __init__(self, w, bins, pasta):
        self.S, self.tex, self.fora, self.fundura, self.O, self.filhos, self.corpo = {}, {}, set(), None, {}, {}, None
        self.w, self.d, self.proj, self.modelo, self.original = w, Path(pasta), None, 'principal', True
        self.le = self.orig = self.pega
        for b in bins:
            for e in b.entradas:
                if e.classe == H('ResourceResolver'):
                    self.filhos.update({k: v for k, v in valor(e, 'resourceMap') or []})
            self.filhos.update({e.hash: valor(e, 'particleName') for e in ef.sistemas(b)})
            for s in ef.sistemas(b):
                self.S[valor(s, 'particleName')] = [e for k in ('complexEmitterDefinitionData', 'simpleEmitterDefinitionData') for e in valor(s, k) or []]

    def pega(self, rel):
        p = self.d / f'{fm.hash_caminho(rel):016x}{Path(rel).suffix}'
        if not p.exists():
            try:
                p.write_bytes(self.w.ler(rel))
            except Exception:                                          # noqa: BLE001 - textura que mora em outro WAD
                return self.d / 'nada'
        return p

    def _preso(self, *a):
        pass

    def _existe(self, rel, k, nome):
        return bool(rel) and self.orig(rel.lower()).exists()

    def textura(self, rel):
        try:
            return super().textura(rel)
        except ValueError:
            self.tex[(rel or '').lower()] = np.ones((4, 4, 4))
            return self.tex[(rel or '').lower()]


def _erode(m, r):
    c = np.pad(m, r).astype(np.int32).cumsum(0).cumsum(1)
    c = np.pad(c, ((1, 0), (1, 0)))
    k = 2 * r + 1
    return (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) == k * k


def quadros(v, nome, px=150, passo=1 / 30, largura=None):
    """(instantes, imagens, chão) do efeito inteiro."""
    f = [iv.emissor(e) for e in v.S[nome]]
    fim = min(max([x['fim'] for x in f if not x['laco']] or [1.5]), 2.)
    ts = np.arange(.5 * passo, fim, passo)
    ts = ts[np.unique(np.linspace(0, len(ts) - 1, min(len(ts), 24)).astype(int))]
    larg = largura or float(np.clip(2.6 * max([x['tamanho'] for x in f if not x['malha']] or [250]), 350, 1300))
    chao = v.quadro(nome, -1., px, larg)
    return ts, [v.quadro(nome, t, px, larg) for t in ts], chao


def medir(v, nome, px=150):
    """{medida: valor} ou None se quase nada aparece."""
    try:
        ts, I, chao = quadros(v, nome, px)
    except (KeyError, ValueError, IndexError, TypeError, AttributeError):
        return None
    D = [np.abs(i - chao).max(-1) for i in I]
    A = np.array([(d > .09).mean() for d in D])
    if len(A) < 4 or A.max() < .006:
        return None
    vivos = np.flatnonzero(A > .4 * A.max())
    r = max(1, round(.035 * np.sqrt(A.max()) * px))                      # proporcional ao tamanho do efeito: não depende da ampliação
    massa, risco, escuro = [], [], []
    for k in vivos:
        m = D[k] > .09
        massa.append(_erode(m, r).sum() / m.sum())
        L = I[k].mean(-1)
        g = np.abs(np.diff(L, axis=0))[:, 1:] + np.abs(np.diff(L, axis=1))[1:]
        risco.append(g[m[1:, 1:]].mean())
        escuro.append((L < chao.mean(-1) - .06)[m].mean())
    dt = float(np.median(np.diff(ts)))
    muda = [np.abs(I[k + 1] - I[k]).max(-1).sum() / max(1, (np.maximum(D[k], D[k + 1])).sum()) / (dt * 30) for k in vivos if k + 1 < len(I)]
    return dict(massa=float(np.mean(massa)), risco=float(np.mean(risco)), muda=float(np.median(muda)) if muda else 0., escuro=float(np.mean(escuro)),
                pico=float(ts[A.argmax()] / ts[-1]), cai=float(np.interp(.6 * ts[-1], ts, A) / A.max()), area=float(A.max()))


def do_campeao(nome, skin=0, w=None, extra=(), quantos=None):
    """-> (nome, {sistema: medidas}) dos impactos e golpes de um campeão instalado (ou de um mod: w)."""
    from . import estudo as e
    d = tempfile.mkdtemp(prefix='regua_vfx_')
    try:
        w = w or fm.Wad(e.campeoes()[nome])
        b = fm.Bin(w.ler(f'data/characters/{nome}/skins/skin{skin}.bin'))
        B = [b]
        for l in [*b.links, *extra]:
            try:
                B.append(fm.Bin(w.ler(l.lower())))
            except Exception:                                          # noqa: BLE001
                pass
        v, r = DoWad(w, B, d), {}
        for s in sorted(v.S):
            if quantos and len(r) >= quantos:
                break
            if s and re.search(IMPACTO, s.lower()) and not re.search(FORA, s.lower()):
                m = medir(v, s)
                if m:
                    r[s] = m
        return nome, r
    except Exception as x:                                             # noqa: BLE001
        return nome, {'erro': f'{type(x).__name__} {x}'}
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _padrao(nome):
    """Impactos da skin padrão de um campeão, para a régua: {efeito: medidas}"""
    r = do_campeao(nome)[1]
    return r.get('erro') or {s: {k: round(v, 4) for k, v in m.items()} for s, m in r.items()} or 'nenhum impacto com nome conhecido'


def _um(proj, nome):
    return nome, medir(Previa(proj), nome)


def contra_a_riot(proj, v, nomes):
    from . import regua
    from .projeto import paralelo
    RIOT, C = riot(), regua.ler('impacto')
    print(f'régua: {sum(map(len, C.values()))} impactos de {len(C)} campeões')
    print(f'{"efeito":36}' + ''.join(f'{m:>9}' for m in MEDIDAS))
    for i, q in enumerate(('p10', 'p50', 'p90')):
        print(f'{"Riot " + q:36}' + ''.join(f'{RIOT[m][i]:8.2f} ' for m in MEDIDAS))
    for n, d in paralelo([(_um, proj, n) for n in nomes], 3):
        print(f'{n[-36:]:36}' + (''.join(f'{d[m]:8.2f}' + ('*' if not RIOT[m][0] <= d[m] <= RIOT[m][2] else ' ') for m in MEDIDAS) if d else ' quase nada aparece'))
    print('* fora do p10–p90 da Riot. risco alto = fio fino, chiado; cai alto = não some; massa baixa = só linha')
