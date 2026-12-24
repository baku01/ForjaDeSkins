"""Projeto de skin: `skins/<nome>/skin.toml` descreve campeão, slot e etapas."""
from __future__ import annotations
import csv
import json
import os
import subprocess
import re
import shutil
import sys
import tomllib
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SKINS = Path(os.environ.get('FORJA_SKINS') or RAIZ / 'skins')
CACHE = RAIZ / '.cache'
URL_HASHES = 'https://raw.communitydragon.org/data/hashes/lol/'
JOGO = [
    '/Applications/League of Legends.app/Contents/LoL/Game',
    'C:/Riot Games/League of Legends/Game',
    'D:/Riot Games/League of Legends/Game',
    '~/Games/league-of-legends/drive_c/Riot Games/League of Legends/Game',
]
BLENDER = ['/Applications/Blender.app/Contents/MacOS/Blender', 'blender',
           'C:/Program Files/Blender Foundation/Blender 5.0/blender.exe']


def pasta_do_jogo():
    for p in [os.environ.get('LOL_GAME'), *JOGO]:
        if p and (Path(p).expanduser() / 'DATA/FINAL/Champions').is_dir():
            return Path(p).expanduser()
    raise SystemExit('Pasta "Game" do LoL não encontrada. Defina LOL_GAME=/caminho/para/Game')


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


class Projeto:
    def __init__(self, nome, *, leitura=False):
        p = Path(nome)
        self.pasta = p.resolve() if (p / 'skin.toml').exists() else SKINS / p.name
        arq = self.pasta / 'skin.toml'
        if not arq.exists():
            raise SystemExit(f'projeto não encontrado: {arq}')
        self.cfg = tomllib.loads(arq.read_text(encoding='utf8'))
        for k, v in (('pares', []), ('partes', {})):                                  # projeto novo não tem [colisao]: `revisar` ainda caça pé, estalo e tranco, e avisa do que não viu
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
        return self.original / rel

    def novo(self, rel):
        """Arquivo da skin, se já foi gerado; senão o original."""
        p = self.pacote / rel
        return p if p.exists() else self.original / rel

    def saida(self, rel):
        p = self.pacote / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def anims(self, modelo='principal'):
        d = self.rel(modelo, 'animacoes')
        return {p.stem: f'{d}/{p.name}' for p in sorted(self.orig(d).glob('*.anm'))}

    def mudados(self, modelo='principal'):
        """Clipes cujo arquivo não é igual, byte a byte, ao da Riot"""
        return [n for n, rel in self.anims(modelo).items() if (p := self.pacote / rel).exists() and p.read_bytes() != self.orig(rel).read_bytes()]

    def nome_anim(self, curto, modelo='principal'):
        """Aceita 'run' ou o nome completo."""
        a = self.anims(modelo)
        if curto in a:
            return curto
        c = [k for k in a if k.endswith('_' + curto)]
        if not c:
            raise SystemExit(f'animação {curto[:60]!r} não existe. Parecidas: ' + ', '.join([k for k in a if curto[:4] in k][:12] or list(a)[:12]))
        return min(c, key=len)


def abrir_fantome(proj, arq):
    """Abre um .fantome da mesma skin em .cache/pacotes, com os caminhos internos no lugar. -> pasta. Não toca no projeto."""
    import hashlib
    import zipfile
    from . import formatos as fm, grafo
    arq = Path(arq)
    d = CACHE / 'pacotes' / f'{arq.stem}_{hashlib.sha256(arq.read_bytes()).hexdigest()[:12]}'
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
                q = d / 'pacote' / (rel or f'{h:016x}.bin')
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


def _baixar():
    try:
        os.nice(10)
    except PermissionError:            # já na prioridade mínima (comando posto em segundo plano com & e nice): o macOS recusa passar do limite
        pass


def paralelo(tarefas, processos=4):
    """[(função, *args)] em processos separados; erro em qualquer uma interrompe a etapa.

    A máquina continua utilizável: prioridade baixa e, somando as threads do Rust, nunca mais que os núcleos dela.
    """
    from concurrent.futures import ProcessPoolExecutor
    livre = shutil.disk_usage(RAIZ).free / 1e9
    if livre < 1:
        sys.exit(f'só {livre:.1f} GB livres no disco: libere espaço antes (com menos de 1 GB o sistema trava por falta de memória virtual)')
    processos = max(1, min(processos, len(tarefas), (os.cpu_count() or 4) - 2))
    os.environ['RAYON_NUM_THREADS'] = str(max(1, os.cpu_count() // processos))
    with ProcessPoolExecutor(processos, initializer=_baixar) as ex:
        return [f.result() for f in [ex.submit(t[0], *t[1:]) for t in tarefas]]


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
    # BINs ligados (partículas costumam morar neles): `ligados` escolhe quais por regex
    for m in proj.cfg['modelo'].values():
        for l in fm.ler_bin(proj.orig(m['bin'].lower())).links:
            if any(re.search(r, l, re.I) for r in proj.cfg.get('ligados', [])):
                d = proj.original / l.lower()
                d.parent.mkdir(parents=True, exist_ok=True)
                d.write_bytes(w.ler(l.lower()))
    proj.original.mkdir(exist_ok=True)
    with open(proj.original / 'conteudo_do_wad.csv', 'w', newline='', encoding='utf8') as f:
        csv.writer(f).writerows([('hash', 'bytes', 'caminho'), *linhas])
    completar(proj)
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


def completar(proj):
    """Acerta no skin.toml malha, esqueleto, textura e submeshes escondidos conforme o BIN: a Riot não segue um padrão de nome."""
    from . import formatos as fm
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
            if not isinstance(v, str) or not proj.orig(v.lower()).exists():
                raise SystemExit(f'{m}: o BIN aponta {k} = {v}, que não está no WAD deste projeto. Ajuste `extrair` no skin.toml')
            t = t.replace(f'"{cfg[k]}"', f'"{v}"')
            cfg[k] = v
        if isinstance(tex, str) and not proj.orig(cfg['texturas']['*'].lower()).exists():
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
