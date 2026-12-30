"""Prévia local de etapas confiáveis. Só a CLI inicia o acompanhamento.

Cada tentativa começa com o pacote construído, nunca com a prévia anterior.
A cópia protege os dados de trabalho. Não é uma sandbox para código de terceiros.
"""
import os
import runpy
import shutil
import signal
import stat
import subprocess
import sys
import time
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from . import projeto as pj

INTERVALO = .3
LIMITE = 120  # segundos para as etapas de um salvamento
PASTAS = 'original', 'trabalho/base', 'trabalho/pacote'


def _selecionar(p, pedidos):
    todas = p.cfg['etapas']
    escolhidas = set()
    for chave in pedidos:
        candidatas = [e for e in todas if chave and chave in e]
        if len(candidatas) != 1:
            raise ValueError(f'indique uma etapa inequívoca em vez de {chave!r}. Há: {", ".join(todas)}')
        e = candidatas[0]
        if not e.endswith('.py') or Path(e).is_absolute() or '\\' in e or any(x.startswith('.') or not x for x in e.split('/')):
            raise ValueError(f'caminho de etapa inválido: {e}')
        escolhidas.add(e)
    return [e for e in todas if e in escolhidas]


def _sem_links(*caminhos):
    for x in caminhos:
        if x.is_symlink():
            raise ValueError(f'a prévia não segue links: {x}')


def _listar(raiz, codigo=False):
    """Só metadados. Recusa links, dispositivos e arquivos compartilhados por link físico."""
    _sem_links(raiz)
    fila, itens = [raiz] if raiz.exists() else [], {}
    while fila:
        with os.scandir(fila.pop()) as pasta:
            for x in pasta:
                if x.name.startswith('.') or (codigo and x.name in ('original', 'trabalho', 'entrega', 'estado', '__pycache__')):
                    continue
                if x.is_dir(follow_symlinks=False):
                    fila.append(x.path)
                elif not codigo or x.name == 'skin.toml' or x.name.endswith('.py'):
                    s = x.stat(follow_symlinks=False)
                    if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
                        raise ValueError(f'arquivo irregular ou link: {x.path}')
                    itens[Path(x.path).relative_to(raiz)] = s.st_size, s.st_ino, s.st_mtime_ns, s.st_ctime_ns
    return itens


@lru_cache(maxsize=128)
def _imports(arquivo, marca):
    from .estado import _importacoes
    try:
        return _importacoes(arquivo, arquivo.read_bytes())
    except SystemExit as e:
        raise ValueError(str(e)) from None


def _fontes(p, etapas):
    """Segue apenas imports locais de Python, inclusive de pacotes auxiliares."""
    from .estado import clipes_de
    disponiveis = _listar(p.pasta, codigo=True)
    vistos, fila = {Path('skin.toml')}, list(map(Path, etapas))
    while fila:
        f = fila.pop()
        if f in vistos:
            continue
        if f not in disponiveis:
            raise ValueError(f'etapa ausente ou fora das fontes do projeto: {f}')
        vistos.add(f)
        importa = _imports(p.pasta / f, disponiveis[f])
        fila.extend(x for x in (c.relative_to(p.pasta) for c in clipes_de(p.pasta, p.pasta / f, (p.pasta / f).read_bytes())) if x in disponiveis)
        for nivel, nome in importa:
            raizes = [f.parents[nivel - 1]] if nivel else {Path(), *(Path(e).parent for e in etapas)}
            for raiz in raizes:
                mod = raiz.joinpath(*nome.split('.'))
                fila.extend(x for x in (mod.with_suffix('.py'), mod / '__init__.py') if x in disponiveis)
                fila.extend(d / '__init__.py' for d in mod.parents if d / '__init__.py' in disponiveis)
    return {f: disponiveis[f] for f in vistos}


def _etapa():
    """Entrada do processo filho. Uma tarefa de cada vez, inclusive nas chamadas a paralelo."""
    if hasattr(os, 'nice'):
        pj._baixar()
    pj.paralelo = lambda tarefas, processos=1, folego=None: [f(*args) for f, *args in tarefas]
    sys.argv.pop(0)
    sys.path[:0] = [str(Path(sys.argv[0]).parent), os.getcwd()]
    runpy.run_path(sys.argv[0], run_name='__main__')


def _executar(pasta, etapas):
    env = {k: v for k, v in os.environ.items() if not k.startswith('FORJA_')}
    env.update(PYTHONPATH=str(pj.RAIZ), PYTHONDONTWRITEBYTECODE='1', FORJA_SKINS=str(pasta.parent),
               FORJA_PROJETO=str(pasta), FORJA_RASCUNHO='1', FORJA_SEM_REDE='1', RAYON_NUM_THREADS='1',
               OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', VECLIB_MAXIMUM_THREADS='1')
    comando = [sys.executable, '-B', '-P', '-c', 'from forja.acompanhamento import _etapa; _etapa()']
    if sys.platform == 'darwin':
        comando[:0] = ['/usr/sbin/taskpolicy', '-c', 'background']
    fim = time.monotonic() + LIMITE
    for e in etapas:
        arq = pasta / e
        _sem_links(arq, *arq.parents[:len(Path(e).parts)])
        filho = subprocess.Popen([*comando, str(arq)], cwd=pasta, env=env, stdin=subprocess.DEVNULL, start_new_session=True)
        try:
            if filho.wait(timeout=fim - time.monotonic()):
                raise ValueError(f'{e} falhou ({filho.returncode})')
        except subprocess.TimeoutExpired:
            raise ValueError(f'{e} excedeu o limite de {LIMITE} s') from None
        finally:
            if filho.poll() is None:
                try:
                    if os.name == 'posix':
                        os.killpg(filho.pid, signal.SIGKILL)
                    else:
                        filho.kill()
                except ProcessLookupError:
                    pass
                filho.wait()


def _dados(pasta):
    _sem_links(pasta, pasta / 'trabalho')
    return {Path(d) / f: marca for d in PASTAS for f, marca in _listar(pasta / d).items()}


def _conferir(p, lote, depois):
    from . import formatos, visor_pacote, visor_vivo
    esqueletos = {}
    for rel, dado in lote.items():
        skl = None
        if rel.endswith('.anm'):
            pasta = rel.rsplit('/', 1)[0]
            caminhos = {p.rel(m, 'skl') for m, cfg in p.modelos().items()
                        if cfg.get('animacoes', '').lower().rstrip('/') == pasta}
            if len(caminhos) != 1:
                raise ValueError(f'{rel}: sem esqueleto inequívoco em skin.toml')
            caminho = caminhos.pop()
            if caminho not in esqueletos:
                if Path(caminho) not in depois and Path(caminho) not in _listar(p.original):
                    raise ValueError(f'falta {caminho} para abrir {rel}')
                esqueletos[caminho] = visor_pacote._nucleo(formatos.ler_skl, p.novo(caminho).read_bytes())
            skl = esqueletos[caminho]
        visor_vivo._abre(rel, dado, skl)


def _resultado(p, antes, origem):
    from . import visor_vivo as vivo
    _sem_links(p.pasta, p.trabalho)
    depois = _listar(p.pacote)
    if antes.keys() - depois.keys():
        raise ValueError('a prévia não representa exclusões no pacote')
    lote, total, gravou = {}, 0, False
    for f, marca in depois.items():
        if antes.get(f) == marca or f.suffix[1:].lower() not in vivo.TIPOS:
            continue
        gravou = True
        rel = f.as_posix().lower()
        if marca[0] > vivo.MAX_ARQUIVO:
            raise ValueError(f'{rel} acima do limite do Visor')
        dado = (p.pacote / f).read_bytes()
        if f in antes and marca[0] == antes[f][0] and dado == (origem.pacote / f).read_bytes():
            continue  # regravar todos os clipes não torna todos candidatos ao foco do Visor
        total += len(dado)
        if total > vivo.MAX_GUARDADO or len(lote) >= vivo.MAX_ITENS:
            raise ValueError('saída acima dos limites do Visor')
        if rel in lote:
            raise ValueError(f'dois arquivos para {rel}')
        lote[rel] = dado
    if not gravou:
        raise ValueError('nenhuma saída visual em trabalho/pacote')
    _conferir(p, lote, depois)
    return lote


def _rodada(p, etapas, fontes):
    dados = _dados(p.pasta)
    with pj.temporaria('acompanhar') as tmp:
        pasta = Path(tmp).resolve() / p.nome
        entradas = fontes | dados
        if shutil.disk_usage(tmp).free - sum(m[0] for m in entradas.values()) < 1e9:
            raise ValueError('a cópia deixaria menos de 1 GB livre')
        for rel in entradas:
            destino = pasta / rel
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p.pasta / rel, destino, follow_symlinks=False)
            _sem_links(destino)
        copia = pj.Projeto(pasta)
        if [e for e in copia.cfg['etapas'] if e in etapas] != etapas:
            raise ValueError('a lista de etapas mudou. Reinicie o acompanhamento com a seleção atual')
        antes = _listar(copia.pacote)
        _executar(pasta, etapas)
        lote = _resultado(copia, antes, p)
    if fontes != _fontes(p, etapas):
        return
    if dados != _dados(p.pasta):
        raise ValueError('as entradas ou o pacote mudaram durante a prévia. Salve a etapa de novo')
    _sem_links(p.trabalho / 'previa-viva')
    p.publicar_previa(lote)  # vazio retira a sobreposição quando a etapa voltou ao pacote
    pacote = {f.relative_to('trabalho/pacote'): m for f, m in dados.items() if f.is_relative_to('trabalho/pacote')}
    if pacote != _listar(p.pacote):
        p.limpar_previa()   # a gravação definitiva coincidiu com a publicação
        raise ValueError('o pacote foi gravado durante a publicação e tem prioridade')
    print(f'Prévia no Visor ({len(lote)} arquivos).' if lote else 'Sem diferenças. O Visor voltou ao pacote.', flush=True)


def _vigiar(p, etapas):
    # Só marcamos a versão que tentamos. Um salvamento durante a execução fica para a próxima volta.
    visto = tentado = erro = None
    while True:
        try:
            agora = _fontes(p, etapas)
            if agora == visto and agora != tentado:
                tentado = agora
                _rodada(p, etapas, agora)
            visto, erro = agora, None
        except (OSError, ValueError, KeyError, IndexError, SystemExit) as e:
            if str(e) != erro:
                print(f'Prévia não publicada: {e}', file=sys.stderr, flush=True)
            erro = str(e)
        time.sleep(INTERVALO)


@contextmanager
def _exclusivo(pasta):
    """Trava a pasta porque salvar pelo editor pode substituir até o skin.toml."""
    if not pj.fcntl:
        yield
        return
    fd = os.open(pasta, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            pj.fcntl.flock(fd, pj.fcntl.LOCK_EX | pj.fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('já há um acompanhamento neste projeto') from None
        yield
    finally:
        os.close(fd)


def acompanhar(a):
    if not a.etapa or a.desde is not None or a.extra:
        raise SystemExit('use construir NOME --acompanhar --etapa 03 [04 ...], sem --desde nem --extra')
    if not a.projeto or a.projeto.startswith('.') or Path(a.projeto).name != a.projeto:
        raise SystemExit('indique o nome de um projeto confiável em skins/')
    pasta = pj.SKINS / a.projeto
    try:
        _sem_links(pasta, pasta / 'skin.toml', pasta / 'trabalho', pasta / 'trabalho/previa-viva')
        p = pj.Projeto(pasta, leitura=True)
        etapas = _selecionar(p, a.etapa)
        with _exclusivo(pasta):
            print(f'Acompanhando {p.nome}: {", ".join(etapas)}. Ctrl+C para retirar a prévia.', flush=True)
            try:
                _vigiar(p, etapas)
            except KeyboardInterrupt:
                pass
            finally:
                _sem_links(p.pasta, p.trabalho, p.trabalho / 'previa-viva')
                p.limpar_previa()
    except (OSError, ValueError, KeyError) as e:
        raise SystemExit(str(e)) from None
