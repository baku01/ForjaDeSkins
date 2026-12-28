"""Skins de um `.fantome` no visor, sem tocar em nada: o pacote fica na memória e cobre o WAD instalado, que só é lido.

  importar(dados, nome, base=None)   -> {skins: [ficha], avisos: [texto]}. Pacote que não dá é ValueError, com o motivo
  fichas()                           as fichas de tudo o que foi importado, na ordem
  obter('mod-<hash>-zed/0')          -> objeto com .base, .ficha, .hash e .fonte(), ou None (também para id oficial)
  limpar()                           esquece tudo
  viva, por_viva, tirar_viva         a skin de um projeto em edição, para `visor_vivo`: `obter` a acha como as outras, e `fichas` não a lista

Aceita o zip (WAD/Zed.wad.client, pasta WAD/Zed.wad.client/ solta ou RAW/) e um .wad.client puro. As skins são achadas pelo hash do BIN de cada
slot do catálogo; o nome do arquivo não vale como prova. Pacote sem BIN de skin precisa da `base`, e ela tem de usar algum arquivo trocado.
O hash é do conteúdo: o mesmo pacote com outro nome ou recomprimido é o mesmo, e vale o primeiro nome.
Nenhum caminho do zip vira arquivo em disco. `.fonte()` abre um leitor novo a cada chamada; quem chama fecha com `.fecha()`.
"""
import hashlib
import io
import json
import re
import threading
import unicodedata
import zipfile
import zlib
from types import SimpleNamespace

try:
    from compression import zstd
except ImportError:                                                 # antes do Python 3.14: o resto do visor funciona, a importação diz o que falta
    zstd = None

from . import estudo, formatos as fm
from .base import banco, cor
from .referencias.busca import _locais

MB = 1 << 20
MAX_ENVIO, MAX_ABERTO, MAX_BLOCO, MAX_ITENS, MAX_GUARDADO = 128 * MB, 1024 * MB, 256 * MB, 20_000, 512 * MB
FORMAS = dict(shyvanadragon='Shyvana (dragão)', nidaleecougar='Nidalee (puma)', elisespider='Elise (aranha)', gnarbig='Mega Gnar')      # as de `visor`, que é camada de cima
FALHAS = (KeyError, ValueError, OSError, StopIteration, IndexError, TypeError, AttributeError, SystemExit)
_IMPORTA, _TRAVA = threading.Lock(), threading.Lock()              # um pacote por vez, pela memória; o registro nunca espera por ele
_PACOTES, _SKINS, _ENVIOS, _VIVAS = {}, {}, {}, {}


# ------------------------------------------------------------------ catálogo
def _slots(*mais):
    """{id: linha} do que o visor mostra. `mais`: outros personagens que também valem, como a sombra que o Zed carrega."""
    if not banco.BANCO.is_file():
        raise ValueError('falta a base lol.sqlite: sem ela não se sabe que skin o pacote troca')
    return {f"{x['ch']}/{x['skin']}": x for x in banco.consultar(
        "SELECT s.ch,s.skin,s.id,s.nome,s.chroma,s.grafo,s.skl,s.skn,k.wad FROM skins s JOIN campeoes k ON k.ch=s.ch WHERE s.tem_malha=1 AND s.grafo IS NOT NULL AND (k.papel='campeao' OR s.ch IN (%s))"
        % ','.join('?' * len((*FORMAS, *mais))), *FORMAS, *mais)}


def _bin_de(x):
    return fm.hash_caminho(f"data/characters/{x['ch']}/skins/skin{x['skin']}.bin")


# ------------------------------------------------------------------ abrir com limite
def _nucleo(f, *a):
    """O leitor nativo em dado de fora: qualquer erro dele, até o pânico do Rust, é arquivo ruim."""
    try:
        return f(*a)
    except BaseException as e:
        if isinstance(e, (KeyboardInterrupt, SystemExit, MemoryError)):
            raise
        raise ValueError(str(e)[:160] or type(e).__name__) from None


def _descomprimir(tipo, d, tamanho):
    """O conteúdo de um bloco, parando assim que passa do tamanho declarado: o leitor nativo não tem esse freio."""
    if tipo == 0:
        r = bytes(d)
    elif tipo == 1:
        r = zlib.decompressobj(31).decompress(d, tamanho + 1)
    elif tipo in (3, 4):
        if zstd is None:
            raise ImportError('abrir pacotes pede Python 3.14 ou mais novo na .venv')
        d = bytes(d)
        i = d.find(b'\x28\xb5\x2f\xfd')
        if i < 0 or i and len(d) == tamanho:
            r = d
        else:                                                      # quadros Zstd em fila, às vezes depois de dados crus
            partes, n, d = [d[:i]], i, d[i:]
            while d and n <= tamanho:
                z = zstd.ZstdDecompressor()
                partes.append(z.decompress(d, tamanho + 1 - n))
                n += len(partes[-1])
                if not z.eof and n <= tamanho:
                    raise ValueError('quadro Zstd cortado')
                d = z.unused_data if z.eof else b''
            r = b''.join(partes)
    else:
        raise ValueError(f'compressão {tipo} não suportada')
    if len(r) != tamanho:
        raise ValueError('tamanho diferente do declarado')
    return r


def _do_wad(d, nome, soma):
    """{hash: (bloco, bytes comprimidos)} e {hash: digest do conteúdo}. Todo bloco é aberto uma vez, para nada corrompido entrar."""
    if d[:2] != b'RW':
        raise ValueError(f'{nome} não é um WAD')
    try:
        L = _nucleo(fm._nucleo().wad_indice, d)
    except ValueError as e:
        raise ValueError(f'{nome}: índice corrompido ({e})') from None
    if len(L) > MAX_ITENS:
        raise ValueError(f'{nome}: arquivos demais ({len(L)})')
    r, v = {}, memoryview(d)
    for b in L:
        h, pos, n, tamanho, tipo = b
        soma(tamanho)
        try:
            if pos + n > len(d) or tamanho > MAX_BLOCO:
                raise ValueError('fora dos limites do arquivo')
            conteudo = _descomprimir(tipo, v[pos:pos + n], tamanho)
        except ImportError as e:
            raise ValueError(str(e)) from None
        except (ValueError, zlib.error, *([zstd.ZstdError] if zstd else [])) as e:
            raise ValueError(f'{nome}: arquivo {h:016x} corrompido ({e})') from None
        r[h] = (b, bytes(v[pos:pos + n])), hashlib.blake2b(conteudo, digest_size=12).digest()
    return r


def _solto(d):
    return ((0, 0, len(d), len(d), 0), d), hashlib.blake2b(d, digest_size=12).digest()


def _texto(x, n=120):
    """Nome vindo de fora, para mostrar: uma linha, sem caractere de controle nem de direção."""
    x = ''.join(' ' if c.isspace() else c for c in str(x or '') if c.isspace() or unicodedata.category(c)[0] != 'C')
    return ' '.join(x.split())[:n]


def _ler(dados, nome):
    """-> ({hash: (guardado, digest)}, info do pacote, avisos)"""
    total, avisos, info, B = 0, [], {}, {}

    def soma(n):
        nonlocal total
        total += n
        if total > MAX_ABERTO:
            raise ValueError(f'o pacote aberto passa de {MAX_ABERTO // MB} MiB')

    def junta(L, de):
        if n := sum(h in B and B[h][1] != x[1] for h, x in L.items()):
            avisos.append(f'{de} troca de novo {n} arquivos que o pacote já trazia; vale o último')
        B.update(L)

    if dados[:2] == b'RW':
        junta(_do_wad(dados, _texto(nome), soma), nome)
        return B, info, avisos
    try:
        z = zipfile.ZipFile(io.BytesIO(dados))
    except (zipfile.BadZipFile, ValueError, NotImplementedError, OSError):
        raise ValueError('o arquivo não é um .fantome (zip) nem um .wad.client') from None
    with z:
        L, vistos = [i for i in z.infolist() if not i.is_dir()], set()
        if len(L) > MAX_ITENS or sum(i.file_size for i in L) > MAX_ABERTO:
            raise ValueError('o pacote tem arquivos demais ou passa do tamanho aceito')
        for i in L:
            p = i.filename.replace('\\', '/')
            if p.startswith('/') or ':' in p or '..' in p.split('/') or '\0' in p:
                raise ValueError(f'caminho inseguro no pacote: {_texto(i.filename, 80)}')
            if p.lower() in vistos:
                raise ValueError(f'caminho repetido no pacote: {_texto(p, 80)}')
            vistos.add(p.lower())

        def abre(i, teto=MAX_BLOCO):
            if i.flag_bits & 1:
                raise ValueError('o pacote tem senha')
            if i.file_size > teto:
                raise ValueError(f'{_texto(i.filename, 80)} passa de {teto // MB} MiB')
            try:
                with z.open(i) as f:
                    d = f.read(i.file_size + 1)
            except (zipfile.BadZipFile, zlib.error, NotImplementedError, OSError, EOFError, RuntimeError, ValueError) as e:
                raise ValueError(f'{_texto(i.filename, 80)} corrompido no zip ({type(e).__name__})') from None
            if len(d) != i.file_size:
                raise ValueError(f'{_texto(i.filename, 80)} corrompido no zip')
            return d

        soltos = {}
        for i in L:
            p = i.filename.replace('\\', '/').lower()
            if p == 'meta/info.json':
                try:
                    info = json.loads(abre(i, MB).decode('utf-8-sig'))
                    info = info if isinstance(info, dict) else {}
                except (ValueError, RecursionError):
                    avisos.append('META/info.json ilegível: o nome é o do arquivo')
            elif re.fullmatch(r'wad/[^/]+\.wad(\.client)?', p):
                junta(_do_wad(abre(i), _texto(i.filename, 80), soma), _texto(i.filename, 80))
            elif m := re.fullmatch(r'(?:raw|wad/[^/]+\.wad(?:\.client)?)/(.+)', p):
                soma(i.file_size)
                soltos[fm.hash_caminho(m[1])] = _solto(abre(i))
        if soltos:
            junta(soltos, 'a pasta solta')
    if not B:
        raise ValueError('o pacote não tem WAD/*.wad.client nem RAW/ com arquivos')
    return B, info, avisos


# ------------------------------------------------------------------ o pacote por cima do jogo
class _Coberto:
    """A mesma interface de `fm.Wad`: o que o pacote traz vem dele, o resto do WAD instalado."""

    def __init__(self, caminho, B):
        self.jogo, self.B = fm.Wad(caminho), B
        self.caminho, self.blocos = self.jogo.caminho, self.jogo.blocos | {h: x[0][0] for h, x in B.items()}

    def ler(self, chave):
        h = chave if isinstance(chave, int) else fm.hash_caminho(chave)
        return fm._nucleo().wad_abrir(*self.B[h][0]) if h in self.B else self.jogo.ler(h)


class _Fonte(cor.DoJogo):
    def __init__(self, caminho, B):
        super().__init__(caminho)
        self.w = _Coberto(caminho, B)


def _abrir_fonte(wad, B):
    try:
        return _Fonte(estudo.wad_catalogo(wad), B)
    except (KeyError, OSError, SystemExit) as e:
        raise ValueError(f'o WAD de {wad} não está nesta instalação, e o pacote depende dele: {str(e)[:120]}') from None


class Skin:
    """Uma skin de um pacote. Não muda depois de criada."""

    def __init__(self, ficha, wad, pacote):
        self._ficha, self._wad, self._pacote = ficha, wad, pacote

    base = property(lambda s: s._ficha['base'])
    hash = property(lambda s: s._pacote.hash)
    ficha = property(lambda s: dict(s._ficha))

    def fonte(self):
        """`cor.DoJogo` com o pacote por cima. É de quem chama, que o fecha."""
        return _abrir_fonte(self._wad, self._pacote.B)


# ------------------------------------------------------------------ que skins ele troca
def _usa(f, x):
    """Hashes que a skin alcança direto: o BIN dela, o do grafo, e os arquivos que os dois citam."""
    r = {_bin_de(x)}
    F = cor.Ficha(f, x['ch'], x['skin'])
    grafo = f"data/characters/{x['grafo'].replace('/', '/animations/skin')}.bin"
    for b in (F.b, *((f.bin(l) or (None,))[0] for l in {grafo, *(l for l in F.links if '/animations/' in l)})):
        if b is None:
            continue
        for e in b.entradas:
            for c in fm.percorrer(e):
                for v in c.dado if isinstance(c.dado, list) else (c.dado,):
                    if isinstance(v, str) and re.search(r'\.\w{3}$', v):
                        r.add(fm.hash_caminho(v.lower()))
                    elif isinstance(v, int) and getattr(c, 'tipo', None) == 18:
                        r.add(v)
    return r | {fm.hash_caminho(l) for l in F.links if '/animations/' in l} | {fm.hash_caminho(grafo)}


def _conferir(B, x):
    """-> (quantos arquivos que a skin usa vêm do pacote, quantos deles diferem do jogo). Malha ou esqueleto ilegível é ValueError."""
    f = _abrir_fonte(x['wad'], B)
    try:
        usa = _usa(f, x) & B.keys()
        a = cor.Ficha(f, x['ch'], x['skin']).aspecto()
        _nucleo(fm.ler_skl, f.bytes(a['skl']))
        _nucleo(fm.ler_skn, f.bytes(a['skn']))
        jogo = f.w.jogo
        return len(usa), sum(h not in jogo.blocos or hashlib.blake2b(jogo.ler(h), digest_size=12).digest() != B[h][1] for h in usa)
    except ValueError:
        raise
    except FALHAS as e:
        raise ValueError(f'falta ou não abre um arquivo da skin: {str(e)[:120] or type(e).__name__}') from None
    finally:
        f.fecha()


def _candidatas(S, B):
    """Skins do catálogo cuja malha, esqueleto ou animação está no pacote, para dizer o que escolher."""
    tem = {f'{h:016x}' for h in B}
    r = [i for i, x in S.items() if x['skl'] in tem or x['skn'] in tem]
    if not r:
        grafos = {x['grafo'] for x in banco.consultar('SELECT DISTINCT grafo, anm FROM clipes WHERE anm IS NOT NULL') if x['anm'] in tem}
        r = [i for i, x in S.items() if x['grafo'] in grafos]
    return sorted(r, key=lambda i: (S[i]['chroma'] or 0, S[i]['skin'], i))


def _escolher(S, B, base):
    """-> ([(id, arquivos trocados)], avisos)"""
    com_bin, r, avisos, ruins = [i for i, x in S.items() if _bin_de(x) in B], [], [], []
    if not com_bin and base is None:
        c = _candidatas(S, B)
        raise ValueError('o pacote não traz o BIN de nenhuma skin conhecida: diga a base' + (f". Ele mexe em arquivos de {', '.join(c[:6])}" + (f' e mais {len(c) - 6}' if len(c) > 6 else '') if c else ', como zed/0'))
    for i in sorted({*com_bin, *([base] if base else [])}, key=lambda i: (i != base, S[i]['ch'], S[i]['skin'])):
        try:
            usa, muda = _conferir(B, S[i])
        except ValueError as e:
            if i == base:
                raise ValueError(f'{i}: {e}') from None
            ruins.append(f'{i}: {e}')
            continue
        if i == base and not usa:
            raise ValueError(f'o pacote não troca nenhum arquivo que {i} use' + (f": ele traz {', '.join(com_bin[:6])}" if com_bin else ''))
        if muda or i == base:
            r.append((i, muda))
            if not muda:
                avisos.append(f'{i}: os arquivos do pacote são iguais aos do jogo instalado')
        else:
            avisos.append(f'{i} veio no pacote sem nenhuma mudança e ficou de fora')
    if not r:
        raise ValueError('nenhuma skin do pacote pode ser aberta: ' + '; '.join(ruins or avisos)[:400])
    return r, avisos + [f'ficou de fora: {x}' for x in ruins]


# ------------------------------------------------------------------ registro
def _fazer_ficha(p, i, x, muda, S, varias):
    patch = (banco.consultar("SELECT valor FROM meta WHERE chave='patch'") or [{}])[0].get('valor')
    nomes = _locais(patch, 'pt_BR')[0]
    zero = S.get(x['ch'] + '/0', x)
    campeao = FORMAS.get(x['ch']) or nomes.get(zero['id']) or zero['nome'] or x['ch'].capitalize()
    oficial = nomes.get(x['id']) or x['nome'] or i
    return dict(id=f'mod-{p.hash}-{i}', base=i, nome=f'{p.nome} ({oficial})' if varias else p.nome, campeao=campeao, slot=x['skin'], croma=bool(x['chroma']), forma=x['ch'] in FORMAS, pacote=True,
                nome_da_base=oficial, versao=p.versao, autor=p.autor, trocados=muda)


def importar(dados, nome='skin.fantome', base=None):
    """Registra as skins de um pacote. -> {skins, avisos}. Repetir devolve as mesmas fichas."""
    if not isinstance(dados, (bytes, bytearray, memoryview)) or not len(dados):
        raise ValueError('o pacote veio vazio')
    if len(dados) > MAX_ENVIO:
        raise ValueError(f'o pacote passa de {MAX_ENVIO // MB} MiB')
    dados, S = bytes(dados), _slots()
    base = (str(base).strip().lower() or None) if base is not None else None
    if base and base not in S:
        raise ValueError(f'base desconhecida: {_texto(base, 60)}. É personagem/slot, como zed/0')
    envio = hashlib.sha256(dados).digest(), base
    with _IMPORTA:
        if r := _ENVIOS.get(envio):
            return _copia(r)
        B, info, avisos = _ler(dados, nome)
        ident = hashlib.blake2b(b''.join(h.to_bytes(8, 'little') + B[h][1] for h in sorted(B)), digest_size=8).hexdigest()
        p = _PACOTES.get(ident)
        if p is None:
            arquivo = re.sub(r'(?i)\.(fantome|zip|wad\.client|wad)$', '', re.split(r'[/\\]', str(nome or ''))[-1])
            p = SimpleNamespace(hash=ident, B=B, nome=_texto(info.get('Name')) or _texto(arquivo) or 'Pacote', versao=_texto(info.get('Version'), 40), autor=_texto(info.get('Author'), 80))
            if sum(len(x[0][1]) for q in (*_PACOTES.values(), p) for x in q.B.values()) > MAX_GUARDADO:
                raise ValueError(f'os pacotes abertos passam de {MAX_GUARDADO // MB} MiB: reinicie o visor para esquecer os antigos')
        achadas, mais = _escolher(S, p.B, base)
        novas = [_SKINS.get(f'mod-{ident}-{i}') or Skin(_fazer_ficha(p, i, S[i], muda, S, len(achadas) > 1), S[i]['wad'], p) for i, muda in achadas]
        r = dict(skins=[s.ficha for s in novas], avisos=avisos + mais)
        with _TRAVA:
            _PACOTES[ident] = p
            _SKINS.update((s._ficha['id'], s) for s in novas)
            _ENVIOS[envio] = r
        return _copia(r)


def _copia(r):
    return dict(skins=[dict(x) for x in r['skins']], avisos=list(r['avisos']))


def fichas():
    with _TRAVA:
        return [s.ficha for s in _SKINS.values()]


def obter(ident):
    with _TRAVA:
        return (_SKINS.get(ident) or _VIVAS.get(ident)) if isinstance(ident, str) else None


def viva(digest, base, B, nome, versao='', autor=''):
    """A skin `base` com os arquivos `B` ({hash: (guardado, digest)}) por cima do jogo. -> Skin, ainda fora do registro. Arquivo que não abre é ValueError."""
    S = _slots(base.partition('/')[0])
    if base not in S:
        raise ValueError(f'{_texto(base, 60)} não é uma skin que o visor mostra')
    p = SimpleNamespace(hash=f'vivo{digest}', B=B, nome=_texto(nome) or 'Projeto', versao=_texto(versao, 40), autor=_texto(autor, 80))
    return Skin(_fazer_ficha(p, base, S[base], _conferir(B, S[base])[1], S, False), S[base]['wad'], p)


def por_viva(skin):
    with _TRAVA:
        _VIVAS[skin._ficha['id']] = skin


def tirar_viva(ident):
    """Quem já tem uma `fonte()` aberta continua lendo até fechá-la."""
    with _TRAVA:
        _VIVAS.pop(ident, None)


def limpar():
    """Quem já tem uma `fonte()` aberta continua lendo até fechá-la."""
    with _IMPORTA, _TRAVA:
        for d in (_PACOTES, _SKINS, _ENVIOS, _VIVAS):
            d.clear()
