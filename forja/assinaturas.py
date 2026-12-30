"""O sha256 de um arquivo sem reler o que não mudou, nem de um processo para o outro.

  digest(f)                    -> 32 bytes, o sha256 dos bytes inteiros. Lê só se o arquivo mudou desde a última leitura
  digest(f, conferir=True)     lê de verdade, haja o que houver na cache
  with conferencia():          tudo o que chamar `digest` aqui dentro lê de verdade, uma vez por arquivo: a segunda aproveita a primeira
  contagem                     {'lidos', 'reaproveitados'} deste processo
  chave(*xs), assinar(arquivos)   o de um conjunto: para guardar uma conta pronta, ou para saber se algum arquivo mudou, sumiu ou trocou de lugar
  marca(p)                     a identidade de uma versão da skin: as fontes, o pacote e as etapas construídas

O valor é o de sempre, então nada que já está gravado muda:
  hashlib.file_digest(entrada, 'sha256').digest()              vira digest(f)
  hashlib.sha256(f.read_bytes()).hexdigest()[:16]              vira digest(f).hex()[:16]
Se os bytes já estão na memória, continue com hashlib: `digest` lê o disco, que pode não ser mais o que você leu.

Quando usar `conferencia`: na validação final e ao retomar uma operação interrompida. No resto, a chamada simples basta e ninguém precisa pedir conferência.
Ela vale para todas as threads e, pela variável FORJA_CONFERIR, para os processos abertos dentro dela. Cada processo lê o arquivo uma vez. Processo que já estava aberto não fica sabendo:
abra a conferência antes do `paralelo`. Uma dentro da outra é a mesma.

O que prova que o arquivo não mudou: dev, ino, tamanho, mtime_ns e ctime_ns, todos iguais. Devolver o mtime não engana, porque isso mesmo muda o ctime, que programa nenhum escolhe.
Não se guarda o que mudou há tão pouco tempo que outra escrita caberia no mesmo instante do relógio do disco: esse é lido de novo na próxima.
Ficam de fora, e só `conferir` os vê: disco com defeito, relógio do sistema mexido para o instante exato da escrita anterior e escrita por mmap ainda não descarregada.
No Windows o ctime é a data de criação e não prova nada: lá todo arquivo é lido sempre.

A cache é `.cache/assinaturas.json`: pode ser apagada a qualquer hora. Se estiver estragada, for de outra versão ou não puder ser gravada, os arquivos são lidos, sem erro. Nada é gravado em projeto.
"""
import hashlib
import json
import os
import stat
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

ARQUIVO = Path(__file__).resolve().parents[1] / '.cache/assinaturas.json'
VERSAO = 1
VARIAVEL = 'FORJA_CONFERIR'
LIMITE = 20000                                                          # entradas guardadas: as mais antigas saem
TENTATIVAS = 6                                                          # leituras de um arquivo que não para de mudar
GRAVA_A_CADA = 1.                                                       # s: uma morte súbita perde no máximo isto de cache
FINO, GROSSO = 50_000_000, 2_000_000_000                                # ns: o passo do relógio do disco, com folga. Ext4 anda de 4 em 4 ms; HFS+ e FAT, de 1 a 2 s
PROVA = os.name != 'nt'                                                 # o ctime é a hora da última mudança?

contagem = dict(lidos=0, reaproveitados=0)


class ArquivoMudando(OSError):
    """O arquivo mudou em todas as tentativas: nenhum hash dele seria o de um conteúdo que existiu."""


_trava = threading.RLock()
_guardado = None                                                        # {(dev, ino): (tamanho, mtime_ns, ctime_ns, sha256 hex)}; None = ainda não lido do disco
_novos = {}                                                             # o que falta gravar
_nivel, _lidos, _herdados, _antes = 0, {}, {}, None                     # conferência aberta aqui, a que veio de quem abriu este processo e o valor anterior da variável
_ultima, _marcado, _grava, _refaz = time.monotonic(), False, True, False


def _apos_fork():
    global _trava, _marcado
    _trava, _marcado = threading.RLock(), False                         # a do pai podia estar presa, e o aviso de saída dele não vale aqui
    _novos.clear()
    _lidos.clear()                                                      # a conferência continua aberta aqui, mas o que o pai leu não foi este processo que leu
    _herdados.clear()
    contagem.update(lidos=0, reaproveitados=0)


if hasattr(os, 'register_at_fork'):
    os.register_at_fork(after_in_child=_apos_fork)


# ------------------------------------------------------------------ a cache no disco
def _abrir():
    """O que está gravado, ou {} se faltar, estiver estragado ou for de outra versão. A primeira linha é o sha256 do resto."""
    try:
        soma, _, corpo = ARQUIVO.read_bytes().partition(b'\n')
        if hashlib.sha256(corpo).hexdigest().encode() != soma:
            return {}
        d = json.loads(corpo)
        if d['versao'] != VERSAO:
            return {}
        r = {}
        for dev, ino, *resto, h in d['arquivos']:
            if len(resto) != 3 or not all(type(x) is int for x in (dev, ino, *resto)) or len(bytes.fromhex(h)) != 32:
                return {}
            r[dev, ino] = (*resto, h)
        return r
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {}


def _gravar():
    """Junta o novo ao que outros processos gravaram e troca o arquivo de uma vez. Dois ao mesmo tempo: um perde entradas, que serão lidas de novo."""
    global _ultima, _grava, _refaz
    with _trava:
        if not _novos or not _grava:
            return
        _ultima, tmp = time.monotonic(), None
        todos = {} if _refaz else _abrir()
        for k, x in _novos.items():
            todos.pop(k, None)                                          # volta para o fim da fila: as do começo são as mais antigas
            todos[k] = x
        corpo = json.dumps(dict(versao=VERSAO, arquivos=[[*k, *x] for k, x in list(todos.items())[-LIMITE:]]), separators=(',', ':')).encode()
        try:
            ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
            n, tmp = tempfile.mkstemp(prefix='.assinaturas.', suffix='.tmp', dir=ARQUIVO.parent)
            with os.fdopen(n, 'wb') as saida:
                saida.write(hashlib.sha256(corpo).hexdigest().encode() + b'\n' + corpo)
            os.replace(tmp, ARQUIVO)
            _novos.clear()
            _refaz = False
        except OSError:                                                 # pasta só de leitura, disco cheio: segue sem gravar neste processo
            _grava = False
            if tmp:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass


def _guardar(chave, x):
    global _marcado, _refaz
    velho = _guardado.get(chave)
    if velho and velho[:3] == x[:3] and velho[3] != x[3]:               # mesmos metadados, outros bytes: neste disco eles não provam nada do que está guardado
        _guardado.clear()
        _novos.clear()
        _refaz = True
    if velho == x and not _refaz:
        return
    _guardado[chave] = _novos[chave] = x
    if not _marcado:                                                    # `atexit` não roda nos processos do multiprocessing; isto roda nos dois
        from multiprocessing import util
        util.Finalize(None, _gravar, exitpriority=1)
        _marcado = True
    if time.monotonic() - _ultima >= GRAVA_A_CADA:
        _gravar()


# ------------------------------------------------------------------ a leitura
def _meta(s):
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def _assentou(ctime_ns, agora):
    """Já passou o bastante para que outra escrita tivesse outro ctime? Relógio sem frações de milissegundo é tratado como grosso; ctime no futuro nunca assenta."""
    return agora - ctime_ns > (FINO if ctime_ns % 1_000_000 else GROSSO)


def _ler(f):
    """-> (metadados, sha256, se dá para guardar). Só devolve o hash de um conteúdo que ficou parado do começo ao fim da leitura e que ainda é o do caminho `f`."""
    for i in range(TENTATIVAS):
        if i:
            time.sleep(.01 * 2 ** i)
        agora = time.time_ns()
        with open(f, 'rb', buffering=0) as entrada:
            s = os.fstat(entrada.fileno())
            comum = stat.S_ISREG(s.st_mode)
            h, lidos = hashlib.file_digest(entrada, 'sha256').digest(), entrada.tell() if comum else 0
            depois = os.fstat(entrada.fileno())
        if not comum:
            return _meta(s), h, False
        try:
            no_caminho = os.stat(f)
        except FileNotFoundError:                                       # sumiu ou está sendo trocado: a próxima volta diz qual dos dois
            continue
        if _meta(s) == _meta(depois) == _meta(no_caminho) and lidos == s.st_size:
            return _meta(s), h, PROVA and _assentou(s.st_ctime_ns, agora)
    raise ArquivoMudando(f'{os.fspath(f)}: mudou durante {TENTATIVAS} leituras seguidas')


def digest(f, *, conferir=False):
    """O sha256 dos bytes de `f`, em 32 bytes. Arquivo que falta ou não abre dá o erro de `open`; o que não para de mudar, `ArquivoMudando` (é um OSError).

    conferir: lê mesmo que a cache conheça o arquivo. Dentro de uma `conferencia` isso já vale para todos, e a leitura feita nela é aproveitada até ela fechar."""
    global _guardado
    s = os.stat(f)
    chave, resto = _meta(s)[:2], _meta(s)[2:]
    with _trava:
        if _guardado is None:
            _guardado = _abrir()
        nesta = _lidos if _nivel else _herdados if os.environ.get(VARIAVEL) else None
        x = _guardado.get(chave) if nesta is None and not conferir else nesta.get(chave) if nesta is not None else None
        if PROVA and x and x[:3] == resto:
            contagem['reaproveitados'] += 1
            return bytes.fromhex(x[3])
    meta, h, serve = _ler(f)
    with _trava:
        contagem['lidos'] += 1
        if serve:
            x = (*meta[2:], h.hex())
            _guardar(meta[:2], x)
            if nesta is not None:
                nesta[meta[:2]] = x
    return h


@contextmanager
def conferencia():
    """Aqui dentro `digest` lê cada arquivo de verdade, uma vez. O que é lido renova a cache comum."""
    global _nivel, _lidos, _antes
    with _trava:
        if not _nivel:
            _lidos, _antes = {}, os.environ.get(VARIAVEL)
            os.environ[VARIAVEL] = '1'
        _nivel += 1
    try:
        yield
    finally:
        with _trava:
            _nivel -= 1
            if not _nivel:
                _lidos = {}
                if _antes is None:
                    os.environ.pop(VARIAVEL, None)
                else:
                    os.environ[VARIAVEL] = _antes


# ------------------------------------------------------------------ conjuntos de arquivos
FORA = {'original', 'trabalho', 'entrega', 'referencias', 'controle', '__pycache__'}      # nem fonte nem dado da skin; `controle` guarda cópias de versões antigas


def chave(*xs):
    """24 dígitos de textos, bytes e arquivos, para guardar uma conta pronta."""
    h = hashlib.sha256()
    for x in xs:
        if isinstance(x, Path) and x.is_file():
            h.update(digest(x))
        else:
            h.update(hashlib.sha256(x if isinstance(x, bytes) else str(x).encode()).digest())
    return h.hexdigest()[:24]


def fontes(p):
    """Código e dados da skin, com subpastas. Fica de fora o que é gerado, cópia antiga (`copia_*`), anotação (`.md`), arquivo oculto e o próprio estado."""
    r = []
    for x in sorted(p.iterdir()):
        if x.name.startswith(('.', 'copia_')) or x.name in FORA or x.name == 'estado.json':
            continue
        r += [f for f in ([x] if x.is_file() else sorted(x.rglob('*'))) if f.is_file() and '__pycache__' not in f.parts and not f.name.startswith('.') and f.suffix != '.md']
    return r


def assinar(arquivos, *metadados):
    """Inclui o caminho, a ausência e os bytes de cada entrada, sem carregar o pacote em memória."""
    h = hashlib.sha256(json.dumps(metadados, sort_keys=True).encode())
    for f in sorted(set(arquivos)):
        h.update(os.fsencode(f) + b'\0')
        if f.is_file():
            h.update(digest(f))
        else:
            h.update(b'ausente')
    return h.hexdigest()


def arquivos(pasta):
    return [f for f in pasta.rglob('*') if f.is_file() and not f.name.startswith('.')]


def pacote(p):
    return assinar(arquivos(p / 'trabalho/pacote'))


def marca(p):
    """Aprovação artística vinculada à construção e ao conteúdo exato entregue."""
    return assinar(fontes(p), pacote(p), construido(p)['etapas'])


def trocar(f, texto):
    """Grava num temporário só deste processo, na mesma pasta, e troca de uma vez: quem lê vê o arquivo velho ou o novo, nunca a metade. -> hash do que foi gravado"""
    f, dados = Path(f), texto.encode()
    f.parent.mkdir(parents=True, exist_ok=True)
    n, tmp = tempfile.mkstemp(prefix=f'.{f.name}.{os.getpid()}.', suffix='.tmp', dir=f.parent)
    try:
        with os.fdopen(n, 'wb') as saida:
            saida.write(dados)
        os.replace(tmp, f)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return hashlib.sha256(dados).hexdigest()[:16]


def ferramenta():
    """Assinatura do que mede. O Visor só mostra: mexer nele não joga fora medida."""
    raiz = Path(__file__).resolve().parent
    return assinar([*(f for f in raiz.rglob('*.py') if not f.name.startswith('visor')), *(f for f in raiz.glob('forja_nucleo.*') if f.suffix in ('.so', '.pyd'))])


def construido(p):
    f = p / 'trabalho/construido.json'
    d = json.loads(f.read_text()) if f.exists() else {}
    return d if 'etapas' in d else {'etapas': {}, 'arquivos': []}
