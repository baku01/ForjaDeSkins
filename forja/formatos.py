"""Formatos do LoL (SKN, SKL, ANM, TEX, WAD, BIN) em numpy/objetos Python.

Quem lê e grava os bytes é o núcleo em Rust (`nucleo/`); aqui só há a conversão para
arrays. Tudo em coordenadas do JOGO: metros e Z para cima ficam em `forja.esqueleto`.
"""
from __future__ import annotations
from dataclasses import dataclass
from functools import cache
from pathlib import Path
import numpy as np


@cache
def _nucleo():
    """Só exige a extensão ao operar um formato ou acessar uma primitiva nativa."""
    try:
        from . import forja_nucleo
    except ImportError as e:
        raise SystemExit(f'núcleo Rust não compilado ({e}). Rode ./preparar.sh') from e
    return forja_nucleo


def __getattr__(nome):
    if nome == 'nu':
        return _nucleo()
    if nome == 'Campo':
        return _nucleo().Campo
    raise AttributeError(nome)


def _gravar(caminho, dados):
    p = Path(caminho)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(dados)


# ------------------------------------------------------------------ SKN
_CAMPOS = [('p', '<f4', 3), ('b', 'u1', 4), ('w', '<f4', 4), ('n', '<f4', 3), ('uv', '<f4', 2)]
VERTICE = {52: np.dtype(_CAMPOS),
           56: np.dtype(_CAMPOS + [('cor', 'u1', 4)]),
           72: np.dtype(_CAMPOS + [('cor', 'u1', 4), ('tan', '<f4', 4)])}


def ler_skn(caminho):
    """-> dict(subs=[(nome, v0, nv, i0, ni)], idx, v, flags, tipo, cauda), com `idx` sempre contado do começo da malha.
    No SKN 4 as `flags` mudam a leitura: bit 2 = no arquivo o triângulo conta a partir da própria submesh (Tristana 79, Sona 77); bit 1 = há uma paleta
    de ossos por submesh, para passar de 256 influências (Janna 67): u16 com o tamanho e, por submesh, u8 número (bit alto = última), u8 quantidade e as
    influências em u16. Com paleta, `v['b']` sai em u16 já com a influência certa. Lido cru, o corpo sai embaralhado."""
    d = caminho if isinstance(caminho, bytes) else Path(caminho).read_bytes()
    versao, n = int.from_bytes(d[4:6], 'little'), int.from_bytes(d[8:12], 'little')
    o, ossos = 12 + 80 * n, {}
    if versao == 4 and int.from_bytes(d[o:o + 4], 'little') & 1:
        o += 60
        x, fim = o + 2, o + 2 + int.from_bytes(d[o:o + 2], 'little')
        while x < fim:
            ossos[d[x] & 127] = np.frombuffer(d, '<u2', d[x + 1], x + 2)
            x += 2 + 2 * d[x + 1]
        d = d[:o] + d[fim:]
    subs, flags, tipo, tam, idx, v, cauda = _nucleo().skn_ler(d)
    idx, v = np.frombuffer(idx, '<u2').copy(), np.frombuffer(v, VERTICE[tam]).copy()
    if flags & 2:
        idx = idx.astype('<u4')
        for _, v0, _, i0, ni in subs:
            idx[i0:i0 + ni] += v0
        if not len(idx) or idx.max() < 65536:
            idx = idx.astype('<u2')
    if ossos:
        largo = np.zeros(len(v), [(c, '<u2', 4) if c == 'b' else (c, *VERTICE[tam].fields[c][0].subdtype) for c in v.dtype.names])
        for c in v.dtype.names:
            largo[c] = v[c]
        v = largo
        for k, q in ossos.items():
            v0, nv = subs[k][1:3]
            v['b'][v0:v0 + nv] = q[np.minimum(v['b'][v0:v0 + nv], len(q) - 1)]
    return dict(subs=subs, idx=idx, v=v, flags=flags, tipo=tipo, cauda=cauda)


def gravar_skn(caminho, subs, idx, v, flags=0, tipo=0, cauda=b'\0' * 12):
    """Grava SKN 4.1. `v` usa um dos dtypes de VERTICE e `idx` conta do começo da malha. Limite: 65 535 vértices."""
    if np.max(idx) >= len(v):
        raise ValueError('triângulo aponta para vértice inexistente')
    if flags & 1:
        raise ValueError('malha com paleta de ossos por submesh (mais de 256 influências): dá para ler, ainda não para gravar')
    idx = np.array(idx)
    if flags & 2:                                                                 # devolve a contagem que o arquivo tinha
        for _, v0, _, i0, ni in subs:
            idx[i0:i0 + ni] -= v0
    _gravar(caminho, _nucleo().skn_gravar([(n, *map(int, f)) for n, *f in subs], flags, tipo, v.dtype.itemsize,
                                   idx.astype('<u2').tobytes(), v.tobytes(), cauda))


# ------------------------------------------------------------------ SKL
@dataclass
class Osso:
    nome: str
    pai: int
    hash: int
    local: np.ndarray       # t3 s3 q4 (xyzw)
    inversa: np.ndarray


@dataclass
class Skl:
    ossos: list
    influencias: np.ndarray

    def locais(self):
        """Pose local do repouso: T, R, S."""
        a = np.array([o.local for o in self.ossos])
        return a[:, :3], a[:, 6:], a[:, 3:6]


def ler_skl(caminho):
    o, i = _nucleo().skl_ler(caminho if isinstance(caminho, bytes) else Path(caminho).read_bytes())
    return Skl([Osso(n, p, h, np.array(l), np.array(v)) for n, p, h, l, v in o], np.array(i, int))


def matriz_do_osso(o):
    """Matriz global (bind) do osso em coordenadas do jogo."""
    from .transformacoes import trs
    e = np.where(np.abs(o.inversa[3:6]) < 1e-9, 1., o.inversa[3:6])             # osso sem uso com a matriz zerada (Kha'Zix skin 2)
    return np.linalg.inv(trs(o.inversa[:3], o.inversa[6:], e))


def decompor(M):
    """4x4 -> translação, quaternion xyzw, escala."""
    from .transformacoes import quat
    e = np.linalg.norm(M[:3, :3], axis=0)
    return M[:3, 3], quat(M[:3, :3] / e), e


def acrescentar_ossos(origem, destino, novos, liberar=()):
    """Acrescenta ossos no FIM do SKL. `novos`: [(nome, pai, global do jogo 4x4)].

    As máscaras de animação da Riot são posicionais: nunca inserir no meio, renomear ou
    reordenar. `liberar`: índices de ossos que já existem e a malha nova quer usar.
    """
    raw = Path(origem).read_bytes()
    G = [matriz_do_osso(o) for o in ler_skl(origem).ossos]
    r = []
    for nome, pai, M in novos:
        G.append(np.asarray(M, float))
        x = [np.concatenate([(d := decompor(m))[0], d[2], d[1]]).tolist() for m in (np.linalg.inv(G[pai]) @ G[-1], np.linalg.inv(G[-1]))]
        r.append((nome, pai, *x))
    _gravar(destino, _nucleo().skl_acrescentar(raw, r, [int(x) for x in liberar]))
    return ler_skl(destino)


def reparentar(origem, destino, mapa):
    """Troca o pai de ossos sem mexer na posição de repouso nem na ordem. mapa: {índice do osso: índice do novo pai}.

    Para osso emprestado que passa a servir outra peça: o jogo interpola o local de cada osso entre dois quadros, então peça do rosto
    pendurada no braço sai voando no meio de um golpe, mesmo com todos os quadros certos. O pai precisa vir antes do filho.
    Grave de novo TODOS os clipes desses ossos.
    """
    d = bytearray(Path(origem).read_bytes())
    ossos = ler_skl(origem).ossos
    G = [matriz_do_osso(o) for o in ossos]
    o = np.frombuffer(d, '<i4', 1, 20)[0]
    for i, pai in mapa.items():
        if not 0 <= pai < i:
            raise ValueError(f'{ossos[i].nome}: o pai ({pai}) tem de vir antes do filho ({i})')
        r = int(o) + 100 * i
        if np.frombuffer(d, '<i2', 2, r + 2).tolist() != [i, ossos[i].pai]:
            raise ValueError('SKL com registro de osso fora do formato esperado')
        d[r + 4:r + 6] = np.int16(pai).tobytes()
        t, q, e = decompor(np.linalg.inv(G[pai]) @ G[i])
        d[r + 16:r + 56] = np.concatenate([t, e, q]).astype('<f4').tobytes()
    _gravar(destino, bytes(d))


# ------------------------------------------------------------------ ANM
def ler_anm(caminho, sk, reta=False):
    """ANM (caminho ou bytes) -> (T, R xyzw, S, fps, rastreados) denso, na ordem dos ossos do SKL.

    Clipe comprimido guarda poucas chaves, e o jogo as liga por Catmull-Rom (LeagueToolkit, `CurveSampler`). `reta=True` liga por reta, como a ferramenta fazia: só para medir o erro."""
    d = caminho if isinstance(caminho, bytes) else Path(caminho).read_bytes()
    n, fps, t, r, s, tem = _nucleo().anm_ler(d, [(o.hash, o.local.tolist()) for o in sk.ossos], reta)
    f = lambda b, c: np.frombuffer(b, '<f4').reshape(n, len(sk.ossos), c).astype(float)
    return f(t, 3), f(r, 4), f(s, 3), fps, np.array(tem)


def chaves_anm(caminho):
    """Chaves cruas de um ANM comprimido -> dict(versao, marcas, s, fps, erros, hashes, osso, tipo (0 R, 1 T, 2 S), t em segundos) ou None (clipe denso: um valor por quadro)."""
    d = caminho if isinstance(caminho, bytes) else Path(caminho).read_bytes()
    k = _nucleo().anm_chaves(d)
    if k is None:
        return None
    return dict(zip(('versao', 'marcas', 's', 'fps', 'erros', 'hashes', 'osso', 'tipo', 't'), (*k[:6], *(np.frombuffer(x, 'u1') if isinstance(x, bytes) else np.array(x) for x in k[6:]))))


def gravar_anm(caminho, T, R, S, sk, fps=30.):
    """Grava ANM v5 com todos os ossos do SKL."""
    if R.shape[1] != len(sk.ossos):
        raise ValueError(f'{R.shape[1]} ossos na animação, {len(sk.ossos)} no SKL')
    b = lambda a: np.asarray(a).astype('<f4').tobytes()
    _gravar(caminho, _nucleo().anm_gravar(len(R), fps, [o.hash for o in sk.ossos], b(T), b(R), b(S)))


# ------------------------------------------------------------------ TEX
def ler_tex(caminho):
    """-> uint8 (h, w, 3) quando não há alfa no formato, senão (h, w, 4)."""
    w, h, cod, d = _nucleo().tex_ler(Path(caminho).read_bytes())
    a = np.frombuffer(d, np.uint8).reshape(h, w, 4).copy()
    return a[..., :3] if cod in (10, 11) else a


def gravar_tex(caminho, img, modelo):
    """Grava `img` com o formato, flags e mipmaps do .tex `modelo`."""
    a = np.uint8(np.clip(np.rint(np.asarray(img, float)), 0, 255))
    if a.shape[2] == 3:
        a = np.dstack([a, np.full(a.shape[:2], 255, np.uint8)])
    _gravar(caminho, _nucleo().tex_gravar(a.tobytes(), a.shape[1], a.shape[0], Path(modelo).read_bytes()))


# ------------------------------------------------------------------ WAD
def _scb(d):
    """-> (onde começam os vértices, onde começam as faces, nº de vértices, nº de faces). A versão 3.2 tem um campo a mais, que diz se há cor por vértice.

    Com o bit 1 ligado, o arquivo ainda traz cor por face DEPOIS das faces: contar as faces a partir do fim lia lixo em 6 % das malhas da Riot.
    """
    import struct
    maior, menor = struct.unpack_from('<HH', d, 8)
    nv, nf, _ = struct.unpack_from('<III', d, 140)
    novo = maior >= 3 and menor == 2
    p = 180 if novo else 176
    cor = novo and struct.unpack_from('<I', d, 176)[0] == 1
    return p, p + nv * (16 if cor else 12) + 12, nv, nf


def ler_scb(caminho):
    """Malha de efeito (r3d2Mesh 3.x) -> (vértices (n,3), faces (m,3), uv por canto (m,3,2))."""
    d = Path(caminho).read_bytes()
    p, pf, nv, nf = _scb(d)
    f = np.frombuffer(d, np.dtype([('i', '<u4', 3), ('m', 'S64'), ('u', '<f4', 3), ('v', '<f4', 3)]), nf, pf)
    return np.frombuffer(d, '<f4', nv * 3, p).reshape(-1, 3).astype(float), f['i'].astype(int), np.stack([f['u'], f['v']], -1).astype(float)


def mover_scb(origem, destino, V):
    """Regrava a malha de efeito com outras posições; faces, UV e cor de vértice ficam."""
    d = bytearray(Path(origem).read_bytes())
    p, _, nv, _ = _scb(d)
    if len(V) != nv:
        raise ValueError('mover_scb não muda a quantidade de vértices')
    d[p:p + nv * 12] = np.ascontiguousarray(V, '<f4').tobytes()
    _gravar(destino, bytes(d))


def gravar_scb(destino, V, F, UV):
    """Malha de efeito nova (r3d2Mesh 3.2, sem cor de vértice). V (n,3) em unidades do jogo, Y para cima; UV por canto (m,3,2)."""
    import struct
    V, F, UV = np.asarray(V, '<f4'), np.asarray(F, '<u4'), np.asarray(UV, '<f4')
    if F.max() >= len(V):
        raise ValueError('face aponta para vértice inexistente')
    f = np.zeros(len(F), np.dtype([('i', '<u4', 3), ('m', 'S64'), ('u', '<f4', 3), ('v', '<f4', 3)]))
    f['i'], f['m'], f['u'], f['v'] = F, b'lambert1', UV[..., 0], UV[..., 1]
    _gravar(destino, b'r3d2Mesh' + struct.pack('<HH', 3, 2) + b'\0' * 128 + struct.pack('<III', len(V), len(F), 2) + V.min(0).tobytes() + V.max(0).tobytes()
            + struct.pack('<I', 0) + V.tobytes() + b'\0' * 12 + f.tobytes())


class Wad:
    """WAD aberto só para leitura; cada bloco é lido quando pedido."""

    def __init__(self, caminho):
        self.caminho = Path(caminho)
        with open(caminho, 'rb') as f:
            cab = f.read(272)
            cab += f.read(32 * int.from_bytes(cab[268:272], 'little'))
        self.blocos = {b[0]: b for b in _nucleo().wad_indice(cab)}

    def ler(self, chave):
        b = self.blocos[chave if isinstance(chave, int) else hash_caminho(chave)]
        with open(self.caminho, 'rb') as f:
            f.seek(b[1])
            return _nucleo().wad_abrir(b, f.read(b[2]))


def hash_caminho(p):
    """Caminho (ou arquivo cujo nome já é o hash em hexadecimal, como 00aa….bin, em qualquer pasta) -> u64."""
    base = Path(p).stem
    if len(base) == 16:                                                 # nenhum arquivo do jogo se chama assim
        try:
            return int(base, 16)
        except ValueError:
            pass
    return _nucleo().hash_caminho(p)


def montar_wad(arquivos):
    """{caminho interno: bytes} -> bytes do WAD."""
    return _nucleo().wad_montar([(hash_caminho(p), d) for p, d in arquivos.items()])


# ------------------------------------------------------------------ BIN
class Entrada:
    __slots__ = ('hash', 'classe', 'dado')

    def __init__(self, hash, classe, dado):
        self.hash, self.classe, self.dado = hash, classe, dado


class Bin:
    def __init__(self, dados):
        self.versao, self.links, e, self.cauda = _nucleo().bin_ler(dados)
        self.entradas = [Entrada(*x) for x in e]

    def bytes(self):
        return _nucleo().bin_gravar(self.versao, self.links, [(e.hash, e.classe, e.dado) for e in self.entradas], self.cauda)


def ler_bin(caminho):
    """Lê e exige regravação idêntica: garante que editar não corrompe o resto."""
    raw = Path(caminho).read_bytes()
    b = Bin(raw)
    if b.bytes() != raw:
        raise ValueError(f'BIN não regrava idêntico: {caminho}')
    return b


def gravar_bin(caminho, b):
    _gravar(caminho, b.bytes())


def H(nome):
    return _nucleo().fnv1a(nome)


def campo(o, nome):
    """Campo direto de uma entrada, Pointer ou Embed, pelo nome."""
    k = H(nome) if isinstance(nome, str) else nome
    return next((f for f in (o.dado or []) if f.hash == k), None)


def valor(o, nome, padrao=None):
    f = campo(o, nome)
    return f.dado if f is not None else padrao


def percorrer(o):
    """Todos os campos aninhados, inclusive dentro de listas, mapas e opções."""
    yield o
    d = o.dado
    for x in d if isinstance(d, list) else (d,):
        for y in x if isinstance(x, tuple) else (x,):
            if isinstance(y, _nucleo().Campo):
                yield from percorrer(y)


def valores(o):
    """Todo valor solto de uma entrada: textos, números e hashes, inclusive os de dentro de listas, mapas e opções."""
    for f in percorrer(o):
        for x in f.dado if isinstance(f.dado, list) else (f.dado,):
            for y in x if isinstance(x, tuple) else (x,):
                if y is not None and not isinstance(y, (list, _nucleo().Campo)):
                    yield y
