"""Efeitos de um projeto local para o visor ao vivo: a lista do que há e uma sequência curta de imagens de um deles, com `previa_vfx`.

  listar(proj)         [{id, nome, arquivos}], o mudado por último primeiro e os intocados no fim
  renderizar(proj, id) {quadros: [data URL], fps, avisos}

Só lê os arquivos já construídos do projeto (`Projeto(nome, leitura=True)`): nenhuma etapa dele roda, e o que o desenho precisa gravar vai para uma pasta temporária.
Cada arquivo vem do pacote; sem ele, do `original`; sem os dois, do WAD instalado, que só é lido. Os BINs ligados entram todos: é neles que a Riot guarda quase todos os efeitos.
Caminho escrito num BIN ou no skin.toml que saia da pasta do projeto é tratado como arquivo ausente. O id sai do nome do sistema e só vale se `listar` o tiver.
A prévia é a de `./f vfx` e `--cena`: aproximada. Efeito que um clipe, a skin ou a própria forma dele prende ao corpo aparece no personagem; o resto, isolado.
"""
import base64
import copy
import hashlib
import io
import re
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image

from . import efeitos as ef, formatos as fm, grafo, inventario as iv, previa_vfx as pv
from .estudo import campeoes
from .formatos import H, campo, valor
from .projeto import Projeto, no_disco

PX, QUADROS, POR_SEGUNDO = 256, (8, 24), 12         # lado da imagem, mínimo e máximo de imagens, ritmo pedido
DURA, LACO = (.3, 3.), 2.                           # segundos mostrados; efeito sem fim mostra LACO
TEMPO = 8.                                          # segundos de desenho: depois disso vale o que ficou pronto
LARGURA = 220., 400., 1300.                          # do quadro, em unidades do jogo: mínimo isolado, mínimo com o corpo e máximo
EFEITOS, EMISSORES, TAXA, DISPAROS = 400, 80, 5000., 6
MAIOR = {'.tex': 12 << 20, '.dds': 12 << 20}        # bytes por arquivo; os outros, 64 MB
SEM_NADA = b'PROP' + (3).to_bytes(4, 'little') + bytes(8)               # BIN válido e vazio
PRESA = H('VfxPrimitiveAttachedMesh')
FALHAS = (OSError, KeyError, ValueError, IndexError, TypeError, AttributeError, ZeroDivisionError, OverflowError, StopIteration, RuntimeError, MemoryError, SystemExit)
APROXIMADA = 'Prévia aproximada: sem brilho final, materiais nem terreno do jogo, e com sorteio próprio de partículas.'
_UM, _TRAVA, _VISTO = threading.Lock(), threading.Lock(), {}


class _Tempo(Exception):
    pass


class _Leitura(Projeto):
    """O projeto sem poder gravar nele nem ler fora dele."""

    def __init__(self, proj, tmp):
        self.__dict__.update(proj.__dict__)
        self.cfg, self.trabalho, self.recusados = copy.deepcopy(proj.cfg), Path(tmp), set()
        self.wad_, self.do_jogo = None, {}
        self.vazio = self.trabalho / 'vazio.bin'
        self.vazio.write_bytes(SEM_NADA)

    def _em(self, base, rel):
        """Caminho de um arquivo ou pasta que existe dentro de `base`, ou None."""
        try:
            p = base / no_disco(rel)
            if not p.resolve().is_relative_to(base.resolve()):
                self.recusados.add('caminho fora do projeto')
                return None
            if p.is_file() and p.stat().st_size > MAIOR.get(p.suffix.lower(), 64 << 20):
                self.recusados.add('arquivo grande demais')
                return None
            return p if p.exists() else None
        except (OSError, ValueError, TypeError, AttributeError):        # caminho que não é texto, byte nulo
            return None

    def _ou(self, p, rel):
        return p or self._instalado(str(rel).lower()) or (self.vazio if str(rel).lower().endswith('.bin') else self.trabalho / 'ausente')

    def _instalado(self, rel):
        """Cópia temporária do arquivo do WAD do campeão, ou None."""
        if rel not in self.do_jogo:
            self.do_jogo[rel] = None
            try:
                self.wad_ = self.wad_ or fm.Wad(campeoes()[self.wad.lower()])
                b = self.wad_.blocos.get(fm.hash_caminho(rel))
                sufixo = Path(rel).suffix
                if b is not None and b[3] <= MAIOR.get(sufixo, 64 << 20):
                    p = self.trabalho / f'jogo_{len(self.do_jogo)}{sufixo if sufixo[1:].isalnum() else ""}'
                    p.write_bytes(self.wad_.ler(b[0]))
                    self.do_jogo[rel] = p
            except (OSError, KeyError, ValueError, SystemExit):
                pass
        return self.do_jogo[rel]

    def orig(self, rel):
        return self._ou(self._em(self.original, rel), rel)

    def novo(self, rel):
        return self._ou(self._em(self.pacote, rel) or self._em(self.pacote, self._pelo_hash(rel)) or self._em(self.original, rel), rel)

    def _pelo_hash(self, rel):
        """O nome no pacote do arquivo que só tem o hash por nome, o que `Projeto.novo` acha. None se não há."""
        try:
            return super().novo(rel).relative_to(self.pacote).as_posix()
        except (OSError, ValueError, TypeError, AttributeError):        # não está no pacote, ou não é caminho
            return None

    def saida(self, rel):
        raise ValueError('a prévia não grava no projeto')

    def anims(self, modelo='principal'):
        d = self.rel(modelo, 'animacoes')
        return {p.stem: f'{d}/{p.name}' for base in (self.original, self.pacote) if (q := self._em(base, d)) for p in sorted(q.glob('*.anm'))}


class _Previa(pv.Previa):
    """`Previa` que desiste no prazo e troca arquivo ilegível por nada, dizendo qual foi."""

    def __init__(self, proj, modelo):
        self.prazo, self.faltas = float('inf'), set()
        super().__init__(proj, modelo=modelo)

    def textura(self, rel):
        chave = (rel or '').lower()
        if chave not in self.tex:
            try:
                super().textura(rel)
            except FALHAS:
                self.faltas.add('textura ilegível')
                self.tex[chave] = np.zeros((4, 4, 4))
        return self.tex[chave]

    def _malha(self, rel):
        if rel not in self.tex:
            try:
                super()._malha(rel)
            except FALHAS:
                self.faltas.add('malha de efeito ausente ou ilegível')
                self.tex[rel] = np.zeros((3, 3)), np.array([[0, 1, 2]]), np.zeros((1, 3, 2))
        return self.tex[rel]

    def particulas(self, k, e, t):
        taxa = float(pv._em(campo(e, 'rate'), 0, 1, [1.])[0])
        if not taxa <= TAXA:                                            # a lista de nascimentos é feita antes do corte
            self.faltas.add(f'emissor com mais de {TAXA:.0f} partículas por segundo')
            return ()
        return super().particulas(k, e, t)

    def _pinta(self, img, e, T, uv, vida, seg, u, q, px, larg):
        """O mesmo desenho, só no quadrado que a partícula ocupa: faísca pequena não paga a imagem inteira."""
        if time.monotonic() > self.prazo:
            raise _Tempo
        if not np.isfinite(T).all():
            return
        k = px / larg
        x, y = px / 2 + T[:, 0] * k, px / 2 - T[:, 1] * k
        x0, y0, x1, y1 = (int(np.clip(a, -1, px + 1)) for a in (np.floor(x.min()) - 1, np.floor(y.min()) - 1, np.ceil(x.max()) + 1, np.ceil(y.max()) + 1))
        if min(x1, y1) <= 0 or max(x0, y0) >= px:
            return
        x0, y0 = max(x0, 0), max(y0, 0)
        lado = max(min(x1, px) - x0, min(y1, px) - y0)
        if lado > .8 * px or campo(e, 'distortionDefinition') is not None:              # a distorção busca pixels em volta
            return self._tenta(img, e, T, uv, vida, seg, u, q, px, larg)
        x0, y0, toda = min(x0, px - lado), min(y0, px - lado), self.fundura
        corte = slice(y0, y0 + lado), slice(x0, x0 + lado)
        try:
            self.fundura = None if toda is None else toda[corte]
            self._tenta(img[corte], e, T + [(px / 2 - x0 - lado / 2) / k, -(px / 2 - y0 - lado / 2) / k, 0], uv, vida, seg, u, q, lado, larg * lado / px)
        finally:
            self.fundura = toda

    def _tenta(self, *a):
        try:
            super()._pinta(*a)
        except (ZeroDivisionError, ValueError, IndexError, TypeError, OverflowError):      # caso real: a folha de quadros do R da Annie tem menos de uma coluna
            self.faltas.add('partícula com um dado que a prévia não sabe desenhar')


# ------------------------------------------------------------------ lista
def _id(modelo, nome):
    return 'ef-' + hashlib.sha256(f'{modelo}\0{nome}'.encode()).hexdigest()[:16]


def _emissores(s):
    return [e for k in ('complexEmitterDefinitionData', 'simpleEmitterDefinitionData') for e in valor(s, k) or []]


def _mudou(proj, rel):
    """Hora do arquivo do pacote, em ns, se ele não for igual ao de origem; senão 0."""
    n = proj._em(proj.pacote, rel) or proj._em(proj.pacote, proj._pelo_hash(rel))
    if n is None or not n.is_file():
        return 0
    s, o = n.stat(), proj.orig(rel)
    return 0 if o.is_file() and o.stat().st_size == s.st_size and o.read_bytes() == n.read_bytes() else s.st_mtime_ns


def _sistemas(proj):
    """[dict(id, nome, modelo, sistema, arquivos, quando, ...)]: o mudado por último na frente, depois os da pasta desta skin, depois os das outras, que os BINs ligados também trazem."""
    r, horas, vistos = [], {}, set()
    forma = lambda s: hashlib.sha256(fm.nu.bin_gravar(3, [], [(s.hash, s.classe, s.dado)], b'')).digest()

    def hora(rel):
        if rel not in horas:
            horas[rel] = _mudou(proj, rel)
        return horas[rel]
    for modelo, cfg in proj.modelos().items():
        if 'bin' not in cfg or proj.novo(proj.rel(modelo, 'bin')) == proj.vazio:
            continue
        dela = '/' + re.sub(r'^skin0*(\d+)$', lambda m: f'skin{m[1]}' if int(m[1] or 0) else 'base', Path(proj.rel(modelo, 'bin')).stem) + '/'
        dele = {}                                                       # nome repetido: vale o último BIN, como em `Previa`
        antes = {s.hash: forma(s) for _, b in iv.bins(proj, True, modelo) for s in ef.sistemas(b)}
        for rel, b in iv.bins(proj, False, modelo):
            for s in ef.sistemas(b):
                nome, agora = valor(s, 'particleName'), forma(s)
                if not nome:
                    continue
                usa = sorted({f.dado.lower() for f in fm.percorrer(s) if isinstance(f.dado, str) and f.dado.lower().endswith(('.tex', '.dds', '.scb', '.sco', '.skn'))})
                quando, muda = max([hora(x) for x in usa], default=0), antes.get(s.hash) != agora
                if not muda and all(valor(e, 'disabled') for e in _emissores(s)):
                    dele.pop(nome, None)                                # só som ou marcador: não há imagem
                    continue
                if muda:
                    quando = max(quando, hora(rel), 1)
                dele[nome] = (dict(id=_id(modelo, nome), nome=nome if modelo == 'principal' else f'{nome} ({modelo})', modelo=modelo, sistema=nome, quando=quando, forma=agora, outra=dela not in re.sub(r'/skin0*(\d)', r'/skin\1', (valor(s, 'particlePath') or '').lower()),
                              arquivos=[rel] * muda + usa))                # o BIN só conta para quem mudou nele: senão uma gravação marcaria todos
        r += [x for x in dele.values() if (x['sistema'], x['forma']) not in vistos]      # a sombra costuma usar os mesmos do campeão
        vistos |= {(x['sistema'], x['forma']) for x in dele.values()}
    # Uma etapa regrava o BIN inteiro: a hora dele não diz qual efeito mudou. Quem já foi visto e está igual guarda a hora antiga.
    with _TRAVA:
        for x in r:
            chave, marca = (str(proj.pasta), x['id']), (x['forma'], *(horas.get(a, 0) for a in x['arquivos'] if a.endswith(('.tex', '.dds', '.scb', '.sco', '.skn'))))
            velha = _VISTO.get(chave)
            if velha and velha[0] == marca:
                x['quando'] = min(x['quando'], velha[1])
            _VISTO[chave] = marca, x['quando']
        while len(_VISTO) > 20_000:
            _VISTO.pop(next(iter(_VISTO)))
    return sorted(r, key=lambda x: (-x['quando'], x['outra'], x['nome'].lower()))[:EFEITOS]


def _abrir(proj, f, falha):
    """f(leitura) com o projeto confinado numa pasta temporária. Toda falha de arquivo vira ValueError com frase."""
    with tempfile.TemporaryDirectory(prefix='forja_efeito_') as tmp:
        try:
            return f(_Leitura(proj, tmp))
        except FALHAS as e:
            if isinstance(e, ValueError) and getattr(e, 'pronta', False):
                raise
            raise ValueError(f'{falha} agora ({type(e).__name__}). Se ele está sendo gravado, tente de novo em instantes') from e


def _frase(t):
    e = ValueError(t)
    e.pronta = True
    return e


def listar(proj):
    """[{id, nome, arquivos}]: `arquivos` são os caminhos internos de que o efeito depende. [] em projeto ainda sem BIN."""
    return [dict(id=x['id'], nome=x['nome'], arquivos=x['arquivos']) for x in _abrir(proj, _sistemas, 'os efeitos do projeto não puderam ser lidos')]


# ------------------------------------------------------------------ cena
def _do_grafo(proj, v, nome, modelo):
    """Clipes que tocam o efeito: [(herdado, quadro, nome do .anm)], os que o próprio clipe chama primeiro."""
    if 'bin_anim' not in proj.cfg['modelo'][modelo]:
        return []
    r, pais, ha = [], grafo.eventos_dos_pais(proj, modelo), proj.anims(modelo)
    for k, c, anm in grafo.clipes(proj, modelo):
        if not anm or ha.get(Path(anm).stem) != anm:
            continue
        for herdado, L in ((False, valor(c, 'mEventDataMap')), (True, pais.get(k))):
            for _, e in L or []:
                if e.classe == H('ParticleEventData'):
                    s = v.filhos.get(valor(e, 'mEffectKey'))
                    if v.filhos.get(s, s) == nome:
                        r.append((herdado, float(valor(e, 'mStartFrame') or 0), Path(anm).stem))
    return sorted(set(r))


def _da_skin(proj, v, nome, modelo):
    """Osso em que a ficha da skin deixa o efeito sempre aceso, '' se ela não diz o osso, None se não o acende."""
    for e in fm.ler_bin(proj.novo(proj.rel(modelo, 'bin'))).entradas:
        for x in valor(e, 'idleParticlesEffects') or []:
            s = v.filhos.get(valor(x, 'effectKey'))
            if v.filhos.get(s, s) == nome:
                return valor(x, 'boneName') or ''
    return None


def _parado(proj, modelo):
    a = proj.anims(modelo)
    return next((min(c, key=len) for t in ('idle1', 'idle', 'run', '') if (c := [k for k in a if t in k.lower()])), None)


def _palco(proj, v, nome, modelo, avisos):
    """-> (Palco, disparos) com o efeito preso ao personagem, ou None. O motivo de não prender vai para os avisos."""
    toques, osso = _do_grafo(proj, v, nome, modelo), _da_skin(proj, v, nome, modelo)
    forma = any(v._classe(e) == PRESA for e in v.S[nome])
    if not toques and osso is None and not forma:
        avisos.append('Efeito isolado: nenhum clipe nem a ficha da skin o prende ao personagem. No jogo, a habilidade decide onde ele nasce.')
        return None
    clipe = toques[0][2] if toques else _parado(proj, modelo)
    try:
        P = pv.Palco(proj, clipe, modelo=modelo)
        if toques:
            L = [x for x in pv.disparos(proj, P, v, modelo=modelo)[0] if x['efeito'] == nome][:DISPAROS]
            if L:
                onde = ', '.join(dict.fromkeys(x['osso'] for x in L))
                avisos.append(f'Preso ao personagem como o clipe {clipe} manda: {onde}, a partir do quadro {min(x["quadro"] for x in L):g}.')
            else:
                L = [dict(efeito=nome, osso=None, quadro=toques[0][1], voo=None, fim_marcado=None)]
                avisos.append(f'O clipe {clipe} chama o efeito sem um osso que exista no esqueleto: ele foi posto na origem do modelo.')
        else:
            certo = next((n for n in P.m.E.nomes if n.lower() == (osso or '').lower()), None)
            L = [dict(efeito=nome, osso=certo, quadro=0., voo=None, fim_marcado=None)]
            avisos.append(f'Preso ao personagem parado ({clipe}), ' + (f'no osso {certo}, como a ficha da skin manda.' if certo else
                          'na origem do modelo: a ficha da skin não diz um osso que exista.' if osso is not None else 'porque ele é uma pele sobre o corpo. Nenhum clipe diz quando ele toca.'))
            P.volta = len(P.W)                                          # parado é ciclo: o corpo recomeça enquanto o efeito segue
            P.W = np.tile(P.W, (int(np.ceil(DURA[1] * P.fps / P.volta)) + 1, 1, 1, 1))
        return P, L
    except FALHAS as e:
        avisos.append(f'Efeito isolado: ele é preso ao personagem, mas o corpo ou o clipe não pôde ser lido ({type(e).__name__}).')
        return None


def _duracao(v, nome, marcado):
    """(segundos mostrados, avisos)"""
    fins, laco = [], False
    for s in [nome, *(f for e in v.S[nome] for f in v._filhos(e))]:
        for x in (iv.emissor(e) for e in v.S[s]):
            if not x['desligado']:
                laco |= x['laco']
                fins += [] if x['laco'] else [x['fim']]
    pede = max([*fins, *([marcado or LACO] if laco else [])], default=DURA[0])
    dura = float(np.clip(pede, *DURA))
    return dura, [f'O efeito não para sozinho: aparecem os primeiros {dura:.1f} s.'] * bool(laco) + [f'O efeito dura {pede:.1f} s, e aparecem os primeiros {dura:.1f} s.'] * (not laco and pede > dura + .01)


def _enquadra(desenha, dura, minimo):
    """Largura do quadro em que cabe o que o efeito pinta, medida em miniaturas: o tamanho escrito no emissor não diz quanto dele aparece."""
    px, longe = 64, 0.
    for u in (.1, .3, .55, .8):
        try:
            antes, img = desenha(u * dura, px, LARGURA[2])
        except _Tempo:
            return LARGURA[2]
        y, x = np.nonzero(np.abs(img - antes).max(-1) > .08)
        if len(x):
            longe = max(longe, np.abs(np.r_[x, y] + .5 - px / 2).max() / px)
    return float(np.clip(2.3 * longe * LARGURA[2], minimo, LARGURA[2])) if longe else max(minimo, 700.)


def _imagem(x):
    b = io.BytesIO()
    Image.fromarray(np.uint8(np.clip(np.nan_to_num(x), 0, 1) * 255)).save(b, 'WEBP', quality=80, method=2)
    return 'data:image/webp;base64,' + base64.b64encode(b.getvalue()).decode()


def _render(proj, ident):
    alvo = next((x for x in _sistemas(proj) if x['id'] == ident), None)
    if alvo is None:
        raise _frase('efeito não encontrado neste projeto: abra a lista de novo')
    nome, modelo, avisos = alvo['sistema'], alvo['modelo'], [APROXIMADA]
    v = _Previa(proj, modelo)
    if nome not in v.S:
        raise _frase('o efeito mudou enquanto era aberto: abra a lista de novo')
    if not any(not valor(e, 'disabled') for e in v.S[nome]):
        raise _frase('este efeito não tem emissor ligado: não há o que desenhar')
    if len(v.S[nome]) > EMISSORES:
        avisos.append(f'Desenhados {EMISSORES} de {len(v.S[nome])} emissores.')
        v.S[nome] = v.S[nome][:EMISSORES]
    cena = _palco(proj, v, nome, modelo, avisos)
    if cena:
        P, L = cena
        q0 = min(x['quadro'] for x in L)
        fim = max((x['fim_marcado'] or 0 for x in L), default=0)
        dura, mais = _duracao(v, nome, (fim - q0) / P.fps if fim > q0 else None)
        anda = np.array([P.osso(L[0]['osso'], q0 + t * P.fps)[1] if L[0]['osso'] else [0, 0, 0.] for t in np.linspace(0, dura, 8)])
        centro = (anda.min(0) + anda.max(0)) / 2 * [1, 0, 1] + [0, 90, 0]             # clipe que avança continua no quadro
        minimo = max(LARGURA[1], float(np.ptp(anda[:, [0, 2]], axis=0).max()) + 350)
        if q0 + dura * P.fps > len(P.W):
            mais.append('O efeito dura mais que o clipe: o corpo fica parado no último quadro.')

        def desenha(t, px, larg):
            q = q0 + t * P.fps
            img, v.fundura = P.desenhar(q % getattr(P, 'volta', np.inf), px, larg, centro)
            antes = img.copy()
            for x in L:
                if x['osso']:
                    pv.soltar(P, v, x, q, img, px, larg, centro)
                else:
                    v.corpo = P.pele
                    v.quadro(nome, t, px, larg, centro=centro, img=img, voa=False)
            return antes, img
    else:
        dura, mais = _duracao(v, nome, None)
        minimo = LARGURA[0]
        v.S[nome] = [e for e in v.S[nome] if v._classe(e) != PRESA]         # sem corpo, a pele não tem onde pousar
        if v.voa(nome):
            mais.append(f'Efeito com rastro: mostrado voando para a direita a {pv.VOO:.0f} unidades por segundo.')
        chao = {}

        def desenha(t, px, larg):
            if px not in chao:
                Y = pv.grade(px, px)
                chao[px] = np.ones((px, px, 3)) * pv.CHAO * (.9 + .25 * pv.ruido(np.stack([*Y, 0 * Y[0]], -1), 7, 4, 3))[..., None]
            return chao[px], v.quadro(nome, t, px, larg, img=chao[px].copy())
    v.prazo = time.monotonic() + TEMPO
    larg = _enquadra(desenha, dura, minimo)
    n = int(np.clip(np.ceil(dura * POR_SEGUNDO), *QUADROS))
    fps, prontos = n / dura, {}
    try:
        for i in [*range(0, n, 2), *range(1, n, 2)]:                    # metade do ritmo primeiro: se o tempo acabar, a sequência ainda anda certa
            if time.monotonic() > v.prazo:
                raise _Tempo
            prontos[i] = _imagem(desenha(i / fps, PX, larg)[1])
    except _Tempo:
        prontos, fps = {i: x for i, x in prontos.items() if i % 2 == 0}, fps / 2
        if len(prontos) < 2:
            raise _frase('este efeito é pesado demais para a prévia ao vivo. Use ./f vfx, que não tem limite de tempo') from None
        mais.append('Efeito pesado: a prévia saiu com metade das imagens' + (f' e só até {max(prontos) / (2 * fps):.1f} s.' if len(prontos) < (n + 1) // 2 else '.'))
    fora = sorted({str(b) for a, b in v.fora if a == nome})
    if fora:
        mais.append(f'{len(fora)} emissores fora da prévia, por textura ou malha que o projeto não tem: ' + ', '.join(fora[:6]) + (' e outros.' if len(fora) > 6 else '.'))
    mais += [f'Parte do efeito ficou de fora: {x}.' for x in sorted(v.faltas | proj.recusados)]
    return dict(quadros=[prontos[i] for i in sorted(prontos)], fps=round(fps, 3), avisos=avisos + mais)


def renderizar(proj, id):
    """{quadros, fps, avisos}. ValueError, com frase para a pessoa, se o id não é da lista ou não há o que desenhar. Um desenho por vez no processo."""
    if not isinstance(id, str) or len(id) > 40:
        raise ValueError('efeito inválido')
    with _UM:
        return _abrir(proj, lambda p: _render(p, id), 'o efeito não pôde ser desenhado')
