"""Projeto de skin: `skins/<nome>/skin.toml` descreve campeão, slot e etapas."""
from __future__ import annotations
import csv
import json
import os
import subprocess
import re
import shutil
import sys
import tempfile
import time
import tomllib
import urllib.request
from contextlib import contextmanager
from pathlib import Path

try:
    import fcntl
except ImportError:                                                     # sem trava no Windows: ali, um editor por vez na prévia
    fcntl = None

RAIZ = Path(__file__).resolve().parents[1]
SKINS = Path(os.environ.get('FORJA_SKINS') or RAIZ / 'skins')
CACHE = RAIZ / '.cache'
URL_HASHES = 'https://raw.communitydragon.org/data/hashes/lol/'
DESENHA = '.tex', '.dds', '.scb', '.sco', '.skn', '.skl'                 # o que um BIN cita e aparece na tela; animação é com o grafo (`trazer`)
JOGO = [
    '/Applications/League of Legends.app/Contents/LoL/Game',
    'C:/Riot Games/League of Legends/Game',
    'D:/Riot Games/League of Legends/Game',
    '~/Games/league-of-legends/drive_c/Riot Games/League of Legends/Game',
]
VALIDADE, FOLGA_DO_LOTE = 30 * 60, 10                                   # s que uma prévia viva dura sem ser publicada de novo, e que o lote já trocado fica para quem ainda o lê
BLENDER = ['/Applications/Blender.app/Contents/MacOS/Blender', 'blender',
           'C:/Program Files/Blender Foundation/Blender 5.0/blender.exe']


def pasta_do_jogo():
    for p in [os.environ.get('LOL_GAME'), *JOGO]:
        if p and (Path(p).expanduser() / 'DATA/FINAL/Champions').is_dir():
            return Path(p).expanduser()
    raise SystemExit('Pasta "Game" do LoL não encontrada. Defina LOL_GAME=/caminho/para/Game')


def partida_em_curso():
    """-> (True, False ou None, prova). O sandbox do macOS pode negar `ps`; aí valem os logs da partida, e nunca o silêncio deles.

    O r3dlog passa mais de 20 minutos sem escrever numa partida normal e termina com `Close() exit`. O lockfile só diz que o cliente está aberto.
    """
    try:
        cmd = ['tasklist'] if os.name == 'nt' else ['ps', 'axo', 'pid=,command=']
        saida = subprocess.run(cmd, capture_output=True, text=True, timeout=10, check=True).stdout
        if re.search(r'/Game/LeagueofLegends|League of Legends\.exe', saida):
            return True, 'processo do jogo'
        if os.name == 'nt' or re.search(r'(?m)^\s*1\s', saida):              # sem o processo 1, a lista veio cortada
            return False, 'lista de processos'
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        lol = pasta_do_jogo().parent
        cliente = 'cliente aberto' if (lol / 'lockfile').exists() else 'cliente fechado'
        pastas = sorted((p for p in (lol / 'Logs/GameLogs').iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime)
        if not pastas:
            return None, f'ps negado e nenhum log de partida, {cliente}'
        logs = sorted(pastas[-1].glob('*r3dlog.txt'))
        fonte = logs[-1] if logs else pastas[-1]
        minutos = (time.time() - fonte.stat().st_mtime) / 60
        fim = b''
        if logs:
            with open(fonte, 'rb') as f:
                f.seek(max(0, fonte.stat().st_size - 4096))
                fim = f.read()
        if b'r3dRenderLayer::Close() exit' in fim:
            return False, f'ps negado, a última partida registrou o fim, {cliente}'
        return minutos < 45, f'ps negado, último log sem registro de fim há {minutos:.0f} min, {cliente}'
    except (OSError, SystemExit) as e:
        return None, f'ps negado e logs inacessíveis: {e}'


def exigir_cliente(patch):
    meta = pasta_do_jogo() / 'content-metadata.json'
    tem = json.loads(meta.read_text()).get('version') if meta.is_file() else None
    if tem != patch:
        raise ValueError(f'o cliente está em {tem or "patch desconhecido"} e a base em {patch}. O lote misturaria versões')


def blender():
    import shutil
    for p in [os.environ.get('BLENDER'), *BLENDER]:
        if p and (Path(p).is_file() or shutil.which(p)):
            return p
    raise SystemExit('Blender não encontrado. Defina BLENDER=/caminho/do/executável')


def hashes(nome='hashes.game.txt', baixar=True):
    """Dicionário hash -> nome da comunidade (CommunityDragon). Cada arquivo é baixado uma vez (o maior, `hashes.game.txt`, tem ~235 MB)."""
    p = Path(os.environ.get('FORJA_HASHES', CACHE / 'hashes')) / nome
    if p.exists() or not baixar:
        return p
    if os.environ.get('FORJA_SEM_REDE'):
        raise SystemExit(f'Falta o dicionário local {nome}. Para curvas de uma referência sem cliente, use ./f decidir consultar --referencia ID --somente-base com clipe e lado.')
    p.parent.mkdir(parents=True, exist_ok=True)
    print('baixando', URL_HASHES + nome, flush=True)
    tmp = p.with_suffix('.parcial')
    req = urllib.request.Request(URL_HASHES + nome, headers={'User-Agent': 'forja-de-skins'})
    with urllib.request.urlopen(req) as r, open(tmp, 'wb') as o:
        while bloco := r.read(1 << 20):
            o.write(bloco)
    tmp.rename(p)
    return p


def wad_do_campeao(nome):
    """'annie' -> 'Annie', o nome do arquivo no jogo instalado. Campeão que não existe para aqui."""
    import difflib
    L = {p.name.split('.')[0].lower(): p.name.split('.')[0] for p in (pasta_do_jogo() / 'DATA/FINAL/Champions').glob('*.wad.client') if p.name.count('.') == 2}
    if nome.lower() not in L:
        raise SystemExit(f'o jogo instalado não tem o campeão {nome!r}. Vale o nome interno (Wukong = monkeyking). Parecidos: ' + (', '.join(difflib.get_close_matches(nome.lower(), L, 6, .5)) or 'nenhum'))
    return L[nome.lower()]


def curto(nome, pasta=''):
    """'zed_skin13_attack1_to_run' -> 'attack1_to_run': tira o campeão e o slot, e só eles. Sem slot no nome, `pasta` (a do personagem) diz se a primeira palavra é o campeão.

    Contar sublinhados cortava também a ação: 'attack1_to_run' virava 'run', e as medidas de um clipe iam parar no outro."""
    if m := re.match(r'[a-z0-9]+_(?:skin_?\d+|base)_(?=.)', nome, re.I):
        return nome[m.end():]
    dono, _, resto = nome.partition('_')
    return resto if resto and (dono.lower() == pasta.lower() or len(dono) > 2 and pasta.lower().startswith(dono.lower())) else nome


def curtos(caminhos):
    """{caminho do .anm: nome curto}, sem repetir. Na ordem recebida: o primeiro fica com o nome curto, o outro com o do arquivo ou, se nem ele basta, com a pasta da skin na frente."""
    r, usados = {}, set()
    for c in caminhos:
        x, n = c.split('/'), Path(c).stem
        for nome in (curto(n, x[2] if len(x) > 5 else ''), n, f'{x[-3]}_{n}' if len(x) > 2 else c, c):
            if nome.lower() not in usados:
                break
        usados.add(nome.lower())
        r[c] = nome
    return r


def no_disco(rel):
    """Como o arquivo do jogo se chama na pasta do projeto. O BIN ligado leva no nome todas as skins que o usam, até 90, e não cabe no disco (255 bytes): fica com o hash."""
    pasta, _, nome = str(rel).rpartition('/')
    if len(nome) <= 200:
        return rel
    from .formatos import hash_caminho
    return f'{pasta}/{hash_caminho(rel):016x}{Path(nome[-12:]).suffix}'


class Projeto:
    def __init__(self, nome, *, leitura=False):
        p = Path(nome)
        self.pasta = p.resolve() if (p / 'skin.toml').exists() else SKINS / p.name
        arq = self.pasta / 'skin.toml'
        if not arq.exists():
            raise SystemExit(f'projeto não encontrado: {arq}')
        self.cfg = tomllib.loads(arq.read_text(encoding='utf8'))
        for k, v in (('pares', []), ('partes', {})):                                  # projeto novo não tem [colisao]: os pares do corpo saem do esqueleto (`contato.pares`)
            self.cfg.setdefault('colisao', {}).setdefault(k, v)
        self.nome = self.pasta.name
        self.campeao = self.cfg['campeao'].lower()
        self.wad = self.cfg.get('wad', self.campeao.capitalize())
        self.original = self.pasta / 'original'
        self.trabalho = self.pasta / 'trabalho'
        self.pacote = self.trabalho / 'pacote'      # espelho dos caminhos internos do WAD
        self.entrega = self.pasta / 'entrega'
        if not leitura:
            self.trabalho.mkdir(exist_ok=True)

    # cada `[modelo.<x>]` do TOML é uma malha do jogo (ex.: campeão e sombra)
    def modelos(self):
        return self.cfg['modelo']

    def rel(self, modelo, campo):
        return self.cfg['modelo'][modelo][campo].lower()

    def orig(self, rel):
        return self.original / no_disco(rel)

    def novo(self, rel):
        """Arquivo da skin, se já foi gerado; senão o original."""
        p = self.no_pacote(rel)
        return p if p.exists() else self.orig(rel)

    def saida(self, rel):
        p = self.no_pacote(rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def no_pacote(self, rel):
        """Onde `rel` está no pacote. Num .fantome recebido, o que nenhum dicionário conhece fica com o hash no lugar do nome: para o jogo é o mesmo arquivo, e não pode haver dois.

        Caso real: os 40 arquivos dos efeitos do simbionte estavam no pacote, a prévia saía vazia e o inventário dizia "da Riot"."""
        p = self.pacote / no_disco(rel)
        if p.exists():
            return p
        from .formatos import hash_caminho
        return next(self.pacote.glob(f'{hash_caminho(str(rel)):016x}.*'), p)

    DA_RIOT = True                                                     # `anims` e os nomes saem do grafo original

    def anims(self, modelo='principal'):
        """{nome: caminho} de todo .anm que o jogo pode tocar nesta skin: os da pasta dela e os que o grafo busca fora, quase sempre na skin base.

        Quem grava com `P.saida(caminho)` pode gravar todos. Na hora de empacotar, o arquivo que outra skin também toca ganha caminho próprio (`empacotar.separar`)."""
        from . import grafo
        return self._listar(self._da_pasta(modelo), grafo.tocados(self, modelo, True), self.orig)

    def _da_pasta(self, modelo):
        d = self.rel(modelo, 'animacoes')
        return [f'{d}/{p.name}' for p in sorted(self.orig(d).glob('*.anm'))]

    @staticmethod
    def _listar(da_pasta, tocados, abre):
        r, ja = {Path(c).stem: c for c in da_pasta}, {c.lower() for c in da_pasta}
        for c in sorted(tocados):
            if c not in ja and abre(c).is_file():                      # sem os bytes não há o que medir: a varredura diz quais faltam
                x, n = c.split('/'), Path(c).stem
                r[n if n not in r else f'{x[-3]}_{n}' if len(x) > 2 else c] = c
        return r

    def curtos(self, modelo='principal'):
        """{nome curto: caminho}, na ordem de `anims`."""
        return {n: c for c, n in curtos(self.anims(modelo).values()).items()}

    def nome_curto(self, nome, modelo='principal'):
        """O nome curto de 'run' ou do nome completo."""
        rel = self.anims(modelo)[self.nome_anim(nome, modelo)]
        return next(n for n, c in self.curtos(modelo).items() if c == rel)

    def mudados(self, modelo='principal'):
        """Clipes que já não se movem como os da Riot: o arquivo mudou, ou é o mesmo tocado num esqueleto que mudou (o caso que ninguém olha)."""
        igual = lambda rel: not (p := self.pacote / rel).exists() or p.read_bytes() == self.orig(rel).read_bytes()
        A = self.anims(modelo)
        return [n for n, rel in A.items() if not igual(rel)] if igual(self.rel(modelo, 'skl')) else list(A)

    def nome_anim(self, curto, modelo='principal'):
        """O nome em `anims` de 'run', do nome completo ou do nome no grafo. Nesta ordem: exato, grafo, sem sublinhado nem caixa, fim do nome. Dois candidatos param com a lista:
        'attack1' no Jax devolvia calado `spell3_attack1`, e o ataque básico é `attack_1`."""
        from . import grafo
        a, curtos_ = self.anims(modelo), self.curtos(modelo)
        if curto in a:
            return curto
        dono = {v.lower(): k for k, v in a.items()}
        if curto in curtos_:
            return dono[curtos_[curto].lower()]
        G = [dono[r] for r in grafo.do_nome(self, curto, modelo, self.DA_RIOT) if r in dono]
        if len(G) == 1:
            return G[0]
        quer = grafo.liso(curto)
        c = {k for k in a if grafo.liso(k) == quer} | {dono[v.lower()] for n, v in curtos_.items() if grafo.liso(n) == quer}
        fim = {k for k in a if k.lower().endswith('_' + curto.lower())}
        c = sorted(c or fim & {*G} or G or fim)                         # clipe do grafo que escolhe entre arquivos: vale o que também termina no nome pedido
        if len(c) > 1:
            raise SystemExit(f'animação {curto[:60]!r}: há {len(c)}, escreva qual: ' + ', '.join(c))
        if not c:
            raise SystemExit(f'animação {curto[:60]!r} não existe. Parecidas: ' + ', '.join([k for k in a if curto[:4].lower() in k.lower()][:12] or list(a)[:12]))
        return c[0]

    # A prévia viva: o que o editor quer mostrar antes de gravar. Só o visor a lê. Ela não entra em `novo`, no pacote, no estado, no portão nem na entrega.
    # Em `trabalho/previa-viva`, `atual.json` aponta para a pasta do lote. O lote nunca muda depois de pronto.
    @contextmanager
    def previa(self):
        """Mostra no visor o que os gravadores de sempre fariam, sem tocar no pacote:

            with P.previa() as V:
                malha.gravar(V.saida(rel), E)
                fm.gravar_anm(V.saida(clipe), T, R, S, E.sk, fps)

        No fim do bloco publica tudo junto. Acumula: soma ao que já estava em prévia, até `limpar_previa`. Se o bloco falha, nada muda. `V.novo` já vê o que está em prévia."""
        with temporaria('previa') as d:
            V = _Previa(self, Path(d))
            yield V
            if novos := {rel: p.read_bytes() for rel, p in V.gravados().items()}:
                self.publicar_previa({rel: p.read_bytes() for rel, p in self.arquivos_previa().items()} | novos)

    def publicar_previa(self, arquivos, validade=VALIDADE):
        """`arquivos`: {caminho no WAD: bytes}, tudo o que deve ficar em prévia; o que não vier sai dela. O visor vê o lote inteiro ou o anterior, nunca metade. Vazio limpa.
        Recusa com ValueError, sem mudar nada. Se cada arquivo abre e se a malha serve ao esqueleto, quem confere é o visor."""
        lote = {}
        for rel, dado in arquivos.items():
            if not isinstance(dado, (bytes, bytearray, memoryview)) or not len(dado):
                raise ValueError(f'{rel}: a prévia pede os bytes do arquivo, e não vazio')
            lote[_do_wad(rel)] = dado
        if not lote:
            return self.limpar_previa()
        with self._trava_da_previa() as raiz:
            if shutil.disk_usage(raiz).free - sum(memoryview(x).nbytes for x in lote.values()) < 1e9:
                raise ValueError('sem espaço para a prévia: o disco ficaria com menos de 1 GB livre')
            pasta, quando = Path(tempfile.mkdtemp(prefix='lote-', dir=raiz)), time.time_ns()
            try:
                for rel, dado in lote.items():
                    p = pasta / rel
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(dado)
                    os.utime(p, ns=(quando, quando))                    # todos com a hora da publicação, que diz ao visor o que é mais novo
                x = dict(lote=pasta.name, quando=quando, validade=validade, arquivos={rel: [memoryview(dado).nbytes, _marca_de(self.pacote / rel)] for rel, dado in lote.items()})
                self._aposentar(raiz, pasta)
                (raiz / 'atual.novo').write_text(json.dumps(x), encoding='utf8')
                os.replace(raiz / 'atual.novo', raiz / 'atual.json')
            except BaseException:
                shutil.rmtree(pasta, ignore_errors=True)
                raise

    def limpar_previa(self):
        """Tira a prévia: o visor volta ao que está no pacote. Os bytes do último lote só saem do disco na próxima publicação ou limpeza."""
        if (self.trabalho / 'previa-viva').is_dir():
            with self._trava_da_previa() as raiz:
                self._aposentar(raiz)
                (raiz / 'atual.json').unlink(missing_ok=True)

    def _aposentar(self, raiz, nasce=None):
        """O lote que vai sair conta a folga a partir de agora; os que já a cumpriram, ou ficaram de um processo morto, são apagados. `nasce` é o que ainda não está no índice."""
        atual = self._lote_da_previa()
        if atual and (raiz / atual['lote']).is_dir():
            os.utime(raiz / atual['lote'])
        for d in raiz.glob('lote-*'):
            if d != nasce and time.time() - d.stat().st_mtime > FOLGA_DO_LOTE:
                shutil.rmtree(d, ignore_errors=True)

    def arquivos_previa(self, pacote=None):
        """{caminho no WAD, minúsculo e com /: arquivo temporário} do lote em prévia. Vazio se não há, se venceu ou se o pacote foi gravado depois dela.
        Não lê conteúdo nem grava nada, e serve a `Projeto(nome, leitura=True)`. São arquivos comuns, com a hora da publicação; seguem legíveis por FOLGA_DO_LOTE s depois de trocados.
        `pacote`: {caminho minúsculo: (hora em ns, tamanho, inode, ...)} de tudo o que há em `self.pacote`, para quem já o varreu; sem ele, a varredura é feita aqui."""
        x = self._lote_da_previa()
        if not x or not 0 <= time.time_ns() - x['quando'] < x['validade'] * 1e9:
            return {}
        raiz = self.trabalho / 'previa-viva'
        r = {rel: raiz / x['lote'] / rel for rel in x['arquivos']}
        if any(d.is_symlink() for d in {raiz, *(d for p in r.values() for d in (p, *p.parents[:p.as_posix().count('/') - raiz.as_posix().count('/') - 1]))}):
            return {}
        if any((_marca_de(p) or [0, None])[1] != x['arquivos'][rel][0] for rel, p in r.items()):
            return {}
        ha = _marcas(self.pacote) if pacote is None else pacote         # com qualquer gravação de verdade depois dela, vale o pacote
        if any(m[0] > x['quando'] for m in ha.values()) or any(list(ha.get(rel, ()))[:3] != (base or []) for rel, (_, base) in x['arquivos'].items()):
            return {}
        return r

    def _lote_da_previa(self):
        """O índice, só se tudo nele tem a forma que `publicar_previa` dá. Índice estragado é como não haver."""
        try:
            x = json.loads((self.trabalho / 'previa-viva/atual.json').read_text(encoding='utf8'))
            certo = re.fullmatch(r'lote-\w+', x['lote']) and type(x['quando']) is int and type(x['validade']) in (int, float) and x['arquivos'] and all(
                _do_wad(rel) == rel and type(n) is int and (base is None or [type(v) for v in base] == [int] * 3) for rel, (n, base) in x['arquivos'].items())
            return x if certo else None
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            return None

    @contextmanager
    def _trava_da_previa(self):
        raiz = self.trabalho / 'previa-viva'
        if raiz.is_symlink():
            raise ValueError(f'{raiz} é um atalho: apague-o, e a prévia volta a funcionar')
        raiz.mkdir(parents=True, exist_ok=True)
        with open(raiz / '.trava', 'a') as f:
            if fcntl:
                fcntl.flock(f, fcntl.LOCK_EX)
            yield raiz


class ProjetoExportado(Projeto):
    """Tudo o que o jogo toca com o pacote de agora, inclusive o que a skin criou ou desviou para arquivo próprio. As etapas continuam lendo o catálogo original."""
    DA_RIOT = False

    def anims(self, modelo='principal'):
        from . import grafo
        L = self._da_pasta(modelo)
        ja = {c.lower() for c in L}
        d = self.rel(modelo, 'animacoes')
        L += [c for p in sorted((self.pacote / d).glob('*.anm')) if (c := f'{d}/{p.name}').lower() not in ja]
        return self._listar(L, grafo.tocados(self, modelo), self.novo)


class _Previa(Projeto):
    """O projeto dentro de `with P.previa()`: grava numa pasta provisória, e caminho que sairia dela é ValueError."""

    def __init__(self, dono, pasta):
        self.__dict__.update(dono.__dict__)
        self.dono, self.pacote = dono, pasta

    def saida(self, rel):
        return super().saida(_do_wad(rel))

    def novo(self, rel):
        p = self.pacote / _do_wad(rel)
        return p if p.exists() else self.dono.arquivos_previa().get(_do_wad(rel)) or self.dono.novo(rel)

    def gravados(self):
        return {p.relative_to(self.pacote).as_posix(): p for p in sorted(self.pacote.rglob('*')) if p.is_file() and p.name[0] != '.'}


def _do_wad(rel):
    """O caminho em minúsculas, se ele fica dentro da pasta em que for posto; senão ValueError."""
    partes = str(rel).lower().split('/')
    if any(not x or x[0] == '.' or re.search(r'[\\:\0]', x) for x in partes):
        raise ValueError(f'caminho que não é do WAD: {str(rel)[:120]!r}')
    return no_disco('/'.join(partes))


def _marcas(raiz):
    """{caminho minúsculo: [hora, tamanho, inode]} de tudo o que há na pasta, fora os ocultos."""
    r = {}
    for pasta, dentro, nomes in os.walk(raiz):
        dentro[:] = [d for d in dentro if d[0] != '.']
        r.update((os.path.relpath(p, raiz).replace(os.sep, '/').lower(), m) for n in nomes if n[0] != '.' and (m := _marca_de(p := os.path.join(pasta, n))))
    return r


def _marca_de(p):
    """[hora, tamanho, inode], ou None sem arquivo."""
    try:
        s = os.stat(p)
        return [s.st_mtime_ns, s.st_size, s.st_ino]
    except OSError:
        return None


def abrir_fantome(proj, arq):
    """Abre um .fantome da mesma skin em .cache/pacotes, com os caminhos internos no lugar. -> pasta. Não toca no projeto."""
    import zipfile
    from . import formatos as fm, grafo
    from .assinaturas import digest
    arq = Path(arq)
    d = CACHE / 'pacotes' / f'{arq.stem}_{digest(arq).hex()[:12]}'
    if (d / '.completo').exists():
        return d / 'pacote'
    nomes = dict(grafo.caminhos(proj))
    nomes.update((fm.hash_caminho(r), r) for f in proj.pacote.rglob('*') if f.is_file() for r in [f.relative_to(proj.pacote).as_posix().lower()])
    sem = 0
    with zipfile.ZipFile(arq) as z:
        for w in [n for n in z.namelist() if n.lower().endswith('.wad.client')]:
            t = d / 'x.wad.client'
            t.parent.mkdir(parents=True, exist_ok=True)
            t.write_bytes(z.read(w))
            for h in (a := fm.Wad(t)).blocos:
                rel = nomes.get(h)
                sem += rel is None
                q = d / 'pacote' / no_disco(rel or f'{h:016x}.bin')
                if not q.resolve().is_relative_to(d.resolve()):
                    raise SystemExit(f'caminho estranho no pacote: {rel}')
                q.parent.mkdir(parents=True, exist_ok=True)
                q.write_bytes(a.ler(h))
            t.unlink()
    if not (d / 'pacote').is_dir():
        raise SystemExit(f'{arq} não traz WAD dentro')
    if sem:
        print(f'{arq.name}: {sem} arquivos sem nome conhecido (peças novas da versão antiga); se alguma parte faltar na imagem, é por isso')
    (d / '.completo').write_text('')
    return d / 'pacote'


def temporaria(nome):
    """Pasta temporária da ferramenta, que some no fim. A de quem foi morto à força fica para trás (num dia de Visor eram 22, 696 MB): ao abrir uma nova, saem as de processos que já não existem."""
    for d in Path(tempfile.gettempdir()).glob('forja_*_*') if os.name == 'posix' else ():
        dono = d.name.split('_')[1]
        try:
            os.kill(int(dono), 0)                                          # não mata: só pergunta se existe
        except ProcessLookupError:
            shutil.rmtree(d, ignore_errors=True)
        except (ValueError, OSError, OverflowError):
            pass
    return tempfile.TemporaryDirectory(prefix=f'forja_{os.getpid()}_{nome}_')


def clonar(de, para):
    """Copia arquivo ou pasta. No Mac a cópia não ocupa disco: os blocos só se separam quando um dos dois lados muda. `para` ainda não existe."""
    if sys.platform == 'darwin':
        import ctypes
        if not ctypes.CDLL(None).clonefile(os.fsencode(de), os.fsencode(para), 0):
            return
    (shutil.copytree if Path(de).is_dir() else shutil.copyfile)(de, para)


def _baixar():
    try:
        os.nice(10)
    except PermissionError:            # já na prioridade mínima (comando posto em segundo plano com & e nice): o macOS recusa passar do limite
        pass


def paralelo(tarefas, processos=4, folego=None):
    """[(função, *args)] em processos separados; erro em qualquer uma interrompe a etapa. `folego`: depois de quantas tarefas por processo todos saem e entram outros. Quem percorre o elenco inteiro
    precisa dele: os WAD abertos ficam na memória, e em 15 campeões um processo passava de 2 GB.

    A máquina continua utilizável: prioridade baixa e, somando as threads do Rust, nunca mais que os núcleos dela.
    """
    from concurrent.futures import ProcessPoolExecutor
    livre = shutil.disk_usage(RAIZ).free / 1e9
    if livre < float(os.environ.get('FORJA_DISCO') or 1):                  # quem manda na máquina pode aceitar menos
        sys.exit(f'só {livre:.1f} GB livres no disco: libere espaço antes (com menos de 1 GB o sistema trava por falta de memória virtual). Se o dono da máquina mandar seguir assim mesmo: FORJA_DISCO=0.5 ./f ...')
    processos = max(1, min(processos, len(tarefas), (os.cpu_count() or 4) - 2))
    os.environ['RAYON_NUM_THREADS'] = str(max(1, os.cpu_count() // processos))
    r, lote = [], processos * folego if folego else len(tarefas)            # em lotes, e não com `max_tasks_per_child`: com ele o Python 3.14 para de repor os processos e a espera não acaba
    for i in range(0, len(tarefas), max(1, lote)):
        with ProcessPoolExecutor(processos, initializer=_baixar) as ex:
            r += [f.result() for f in [ex.submit(t[0], *t[1:]) for t in tarefas[i:i + lote]]]
    return r


def extrair(proj):
    """Copia do WAD instalado só o que o projeto usa. O jogo nunca é alterado."""
    from . import formatos as fm
    from PIL import Image
    fonte = pasta_do_jogo() / f'DATA/FINAL/Champions/{wad_do_campeao(proj.wad)}.wad.client'
    w = fm.Wad(fonte)
    padroes = [re.compile(x, re.I) for x in proj.cfg['extrair']]
    linhas = []
    with open(hashes(), encoding='utf8') as f:
        for l in f:
            h, _, p = l.rstrip('\n').partition(' ')
            b = w.blocos.get(int(h, 16))
            if b is None:
                continue
            linhas.append((h, b[3], p))
            if any(r.search(p) for r in padroes):
                d = proj.original / p
                d.parent.mkdir(parents=True, exist_ok=True)
                d.write_bytes(w.ler(b[0]))
    proj.original.mkdir(exist_ok=True)
    with open(proj.original / 'conteudo_do_wad.csv', 'w', newline='', encoding='utf8') as f:
        csv.writer(f).writerows([('hash', 'bytes', 'caminho'), *linhas])
    completar(proj, w)
    if veio := citados(proj, w):
        print(f'{len(veio)} arquivos dos efeitos desta skin vêm de fora do que `extrair` pede, muitos divididos com outras skins')
    if de_fora := trazer(proj, w):
        print(f'{len(de_fora)} animações vêm de outra pasta, quase sempre a da skin base, e o jogo as toca nesta skin: ' + ', '.join(Path(c).stem for c in de_fora[:8]) + ('…' if len(de_fora) > 8 else ''))
    n = 0
    for t in proj.original.rglob('*.tex'):
        try:
            Image.fromarray(fm.ler_tex(t)).save(t.with_suffix('.png'))
            n += 1
        except ValueError as e:
            print('sem prévia:', t.name, e, file=sys.stderr)
    for h in ('hashes.bintypes.txt', 'hashes.binfields.txt', 'hashes.binhashes.txt'):      # nomes dos eventos em `inspecionar --eventos` (~30 MB)
        try:
            hashes(h)
        except OSError as e:
            print(f'sem {h} ({e}): os eventos aparecem como números', file=sys.stderr)
    arqs = sum(1 for p in proj.original.rglob('*') if p.is_file())
    print(f'{len(w.blocos)} blocos no WAD, {len(linhas)} com nome; {arqs} arquivos em {proj.original} ({n} prévias PNG)')
    print(f'próximo: ./f inspecionar {proj.nome} --eventos')


def _copiar(proj, w, c):
    """Copia do jogo o arquivo que ainda não está no projeto. -> copiou? O que já existe não muda."""
    from . import formatos as fm
    d = proj.orig(c)
    if d.exists() or not (b := w.blocos.get(fm.hash_caminho(c))):
        return False
    d.parent.mkdir(parents=True, exist_ok=True)
    d.write_bytes(w.ler(b[0]))
    return True


def trazer(proj, w=None):
    """Copia do jogo as animações que o grafo da skin toca e que ainda não estão no projeto. -> [caminhos trazidos]. O jogo só é lido, e arquivo que já existe não muda."""
    from . import formatos as fm, grafo
    faltam = [c for m in proj.modelos() for c in grafo.tocados(proj, m, True) if not proj.orig(c).is_file()]
    if not faltam:
        return []
    w = w or fm.Wad(pasta_do_jogo() / f'DATA/FINAL/Champions/{wad_do_campeao(proj.wad)}.wad.client')
    return [c for c in dict.fromkeys(faltam) if _copiar(proj, w, c)]


def citados(proj, w):
    """Copia do jogo os BINs ligados ao da skin e as texturas e malhas que todos eles citam. -> [caminhos trazidos]

    O BIN da skin guarda poucos dos efeitos que ela mostra (7% na mediana das skins base, nenhum em 49 campeões). Sem os ligados, a skin nova sai com as habilidades da Riot."""
    from . import efeitos as ef, formatos as fm
    r = []
    for m in proj.modelos():
        rel = proj.rel(m, 'bin')
        L = [rel, *ef.ligados(fm.ler_bin(proj.orig(rel)))]
        r += [l for l in L if _copiar(proj, w, l)]
        for b in (fm.ler_bin(proj.orig(l)) for l in L if proj.orig(l).is_file()):
            r += [c for c in dict.fromkeys(x.lower() for e in b.entradas for x in fm.valores(e) if isinstance(x, str) and x.lower().endswith(DESENHA)) if _copiar(proj, w, c)]
    return r


def completar(proj, w):
    """Acerta no skin.toml malha, esqueleto, textura e submeshes escondidos conforme o BIN: a Riot não segue um padrão de nome. O que ele aponta fora de `extrair` vem do WAD `w`."""
    from . import formatos as fm

    def tem(c):
        return isinstance(c, str) and (_copiar(proj, w, c.lower()) or proj.orig(c.lower()).exists())
    with open(proj.original / 'conteudo_do_wad.csv', encoding='utf8') as f:
        onde = {int(l['hash'], 16): l['caminho'] for l in csv.DictReader(f)}
    nome = lambda x: onde.get(x, x) if isinstance(x, int) else x
    arq = proj.pasta / 'skin.toml'
    t = arq.read_text(encoding='utf8')
    for m, cfg in proj.cfg['modelo'].items():
        if proj.orig(cfg['skn'].lower()).exists() and proj.orig(cfg['skl'].lower()).exists():
            continue
        b = fm.ler_bin(proj.orig(cfg['bin'].lower()))
        p = next(f for e in b.entradas for f in fm.percorrer(e) if f.hash == fm.H('skinMeshProperties'))
        novo = dict(skn=nome(fm.valor(p, 'simpleSkin')), skl=nome(fm.valor(p, 'skeleton')))
        tex = nome(fm.valor(p, 'texture'))
        for k, v in novo.items():
            if not tem(v):
                raise SystemExit(f'{m}: o BIN aponta {k} = {v}, que não está no WAD de {proj.wad}. Confira `wad` e `bin` no skin.toml')
            t = t.replace(f'"{cfg[k]}"', f'"{v}"')
            cfg[k] = v
        if isinstance(tex, str) and not proj.orig(cfg['texturas']['*'].lower()).exists() and tem(tex):
            t = t.replace(f'"{cfg["texturas"]["*"]}"', f'"{tex}"')
            cfg['texturas']['*'] = tex
        esc = (fm.valor(p, 'initialSubmeshToHide') or '').replace(',', ' ').split()
        if esc and not cfg.get('ocultar'):
            t = t.replace('ocultar = []', 'ocultar = [' + ', '.join(f'"{x}"' for x in esc) + ']', 1)
            cfg['ocultar'] = esc
        print(f'skin.toml completado pelo BIN ({m}): {novo["skn"].rsplit("/", 1)[-1]}, textura {str(tex).rsplit("/", 1)[-1]}')
    arq.write_text(t, encoding='utf8')


def rodar_blender(script, trabalho, pasta, cena=None):
    arq = Path(pasta) / (Path(script).stem + '.json')
    arq.write_text(json.dumps(trabalho))
    cmd = [blender(), '-b', *([str(cena)] if cena else []), '--factory-startup', '-t', '4', '--python-exit-code', '1',
           '-P', str(Path(__file__).parent / 'blender' / script), '--', str(arq)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit('Blender falhou:\n' + '\n'.join((r.stdout + r.stderr).splitlines()[-25:]))
    return r.stdout
