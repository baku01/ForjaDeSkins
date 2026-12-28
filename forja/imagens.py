"""Prévias sem abrir o jogo: calcula a pose em numpy e manda o Blender só desenhar."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from . import anatomia, folhas, formatos as fm, grafo, projeto as pj, virada
from .esqueleto import Esqueleto, deformar, para_interno, rot
from .projeto import rodar_blender

VISTAS = {'frente': (-1.2, -5, .9), 'costas': (1.6, 5, 1.2), 'lado': (5, -.6, .8), 'jogo': (-1.2, -4, 4.4),
          'reta': (0, -5, 0), 'verso': (0, 5, .2), 'direita': (-5, -.6, .8), 'cima': (0, -.6, 6)}
SEM_PARES = 'AVISO: nenhuma colisão foi conferida: o skin.toml não tem `pares` em [colisao] (modelo em modelos/exemplo/colisao.toml)'
TODAS = ('frente', 'costas', 'lado', 'direita', 'cima', 'jogo')


class Modelo:
    """Malha + esqueleto + texturas de um projeto, original ou nova."""

    def __init__(self, proj, modelo='principal', original=False, mostrar=None, textura=True):
        """`textura=False`: para medir. Não converte textura para trabalho/previa."""
        cfg = proj.cfg['modelo'][modelo]
        pega = proj.orig if original else proj.novo
        self.proj, self.modelo, self.original, self.pega = proj, modelo, original, pega
        if textura and not original and pega(cfg['skn'].lower()) == proj.orig(cfg['skn'].lower()):
            print('AVISO: a malha ainda é a original (textura e clipe já construídos aparecem). Para gravar a sua: ./f construir', proj.pasta.name, '--etapa 01', file=sys.stderr)
        self.E = Esqueleto(pega(cfg['skl'].lower()))
        d = fm.ler_skn(pega(cfg['skn'].lower()))
        self.d, v = d, d['v']
        self.pos, self.uv = para_interno(v['p']), v['uv'].astype(float)
        self.ossos, self.w = self.E.infl[v['b']], v['w'].astype(float)
        self.ossos = np.where(self.w > 0, self.ossos, 0)
        self.dom = self.ossos[np.arange(len(v)), self.w.argmax(1)]
        self.nomes = [s[0] for s in d['subs']]
        F, M = [], []
        for k, (n, v0, nv, i0, ni) in enumerate(d['subs']):
            F.append(d['idx'][i0:i0 + ni].reshape(-1, 3)[:, [0, 2, 1]].astype(int))
            M.append(np.full(ni // 3, k))
        self.F, self.M = np.concatenate(F), np.concatenate(M)
        esc = {x.strip().lower() for x in cfg.get('ocultar', [])}
        vis = [k for k, n in enumerate(self.nomes) if (n.lower() not in esc if mostrar is None else n in mostrar)]
        self.visivel = np.isin(self.M, vis)
        self.vis_clipe = grafo.aparencias(proj, modelo, self.nomes, original) if mostrar is None and cfg.get('bin_anim') else {}
        tx = cfg['texturas']
        self.tex = [self._png(tx.get(n, tx['*'])) if textura else '' for n in self.nomes]

    def _png(self, rel):
        p = self.pega(rel.lower())
        q = self.proj.trabalho / 'previa' / (('o_' if self.original else 'n_') + p.stem + '.png')
        if not q.exists() or q.stat().st_mtime < p.stat().st_mtime:
            q.parent.mkdir(exist_ok=True)
            t = q.with_suffix(f'.{os.getpid()}.png')
            Image.fromarray(fm.ler_tex(p)[..., :3]).save(t)
            t.replace(q)
        return str(q)

    def arquivo(self, clipe):
        """O .anm que esta versão toca com este nome. O clipe que a skin criou ou trocou de arquivo não está na lista do original: vale a da versão, e o original responde com o que tocava no lugar."""
        onde = self.__dict__.setdefault('_onde', {})                       # procurar relê a pasta e o grafo, e uma cena pergunta a cada quadro
        if clipe not in onde:
            onde[clipe] = self._procurar(clipe)
        return onde[clipe]

    def _procurar(self, clipe):
        nome = virada.separar(clipe)[0]
        try:
            return self.proj.anims(self.modelo)[self.proj.nome_anim(nome, self.modelo)]
        except SystemExit:
            dela = pj.ProjetoExportado(self.proj.pasta, leitura=True)
            rel = dela.anims(self.modelo)[dela.nome_anim(nome, self.modelo)]
        if self.original and not (rel := grafo.no_original(dela, rel, self.modelo)):
            raise SystemExit(f'{nome}: a skin criou este clipe, não há original para pôr ao lado')
        return rel

    def matrizes(self, clipe, passo=None):
        """Matrizes de skinning (quadros, J, 4, 4) de um clipe."""
        if clipe == 'bind':
            return np.tile(np.eye(4), (1, len(self.E), 1, 1))
        T, R, S, _, _ = fm.ler_anm(self.pega(self.arquivo(clipe)), self.E.sk)
        if vira := virada.separar(clipe)[1]:
            return virada.provar(self.E, T, R, S, vira, passo, None if self.original else self.pega) @ self.E.inv
        if passo is not None:
            f = np.clip(passo, 0, len(T) - 1)
            T, R, S = T[f], R[f], S[f]
        return self.E.fk(T, R, S) @ self.E.inv

    def poses(self, clipe, quadros=None):
        return deformar(self.pos, self.ossos, self.w, self.matrizes(clipe, quadros))

    def centro(self, osso, clipe, quadros, P):
        """Onde o osso está em cada quadro de P: a pele mais presa a ele, ou a própria junta, se ele não tem pele (a raiz, por exemplo)."""
        i = self.E.id(osso)
        k = ((self.ossos == i) * self.w).sum(1) > .5
        return P[:, k].mean(1) if k.any() else (self.matrizes(clipe, quadros) @ self.E.bind)[:, i, :3, 3]

    def mostra(self, clipe, quadros):
        """(quadros, submeshes) visível, segundo os eventos do clipe; padrão do BIN sem eventos."""
        return self.aparencias(clipe, quadros)[0]

    def aparencias(self, clipe, quadros):
        """[(quadros, submeshes)], uma por aparência diferente: dois clipes do grafo podem tocar o mesmo arquivo e mostrar peças diferentes. A primeira é a de `mostra`."""
        L = [] if clipe == 'bind' else self.vis_clipe.get(self.arquivo(clipe), [])
        r = {}
        for _, f in L:
            v = np.array([[n in ha for n in self.nomes] for ha in map(f, quadros)]).reshape(-1, len(self.nomes))
            r.setdefault(v.tobytes(), v)
        return list(r.values()) or [np.tile([bool(self.visivel[self.M == k].any()) for k in range(len(self.nomes))], (len(quadros), 1))]

    def salvar(self, arq, P, vis=None):
        ver = self.visivel if vis is None else vis.any(0)[self.M]
        F, M = self.F[ver], self.M[ver]
        usados = np.unique(F)          # só o que aparece, para o enquadramento valer
        P = P[:, usados].copy()
        if vis is not None:            # submesh apagada no quadro: colapsa num ponto do corpo
            dono = np.zeros(len(self.pos), int)
            for k in range(len(self.nomes)):
                dono[self.F[self.M == k]] = k
            for q in range(len(P)):
                m = vis[q][dono[usados]]
                P[q, ~m] = P[q, m if m.any() else ~m].mean(0)      # corpo todo escondido: junta tudo no meio dele
        np.savez(arq, P=P, tris=np.searchsorted(usados, F), uv=self.uv[usados], mat=M)
        return dict(npz=str(arq), texturas=self.tex)


def _pasta(proj, nome):
    """Pasta temporária só deste processo: prévias podem rodar ao mesmo tempo. Apagada ao sair."""
    import atexit
    d = proj.trabalho / f'{nome}_{os.getpid()}'
    d.mkdir()
    atexit.register(shutil.rmtree, d, True)
    return d


def _vistas(a):
    v = list(TODAS) if a.vistas == 'todas' else a.vistas.split(',')
    if fora := [x for x in v if x not in VISTAS]:
        raise SystemExit(f'vista desconhecida: {", ".join(fora)}. Há: {", ".join(VISTAS)} ou todas')
    return v


def _pedidos(m, pedidos):
    """'run:0,4,8', 'run:3-12' ou 'run' (amostra espalhada) -> (clipe, quadros)"""
    for c in pedidos:
        nome, _, q = c.partition(':')
        n = len(m.matrizes(nome))
        if q:
            q = folhas.quadros(q, n, nome)
        else:
            q = folhas.espalhados(n)
            if len(q) < n:
                print(f'{nome}: {len(q)} de {n} quadros, espalhados. Para outros: {nome}:0,4,8 ou {nome}:0-{min(n - 1, 11)}')
        yield nome, q


def rotulo(im, txt):
    try:
        f = ImageFont.load_default(size=15)
    except TypeError:
        f = ImageFont.load_default()
    ImageDraw.Draw(im).text((8, 6), folhas.limpo(txt), fill=(235, 235, 235), font=f)
    return im


def altura(proj, modelo):
    """Metros do campeão em repouso, só o que aparece: o enquadramento sai dela, igual para a Riot e para a nossa."""
    m = Modelo(proj, modelo, True)
    return float(np.ptp(m.pos[np.unique(m.F[m.visivel])][:, 2]))


def _fotos(proj, a, original, vistas):
    """Fotografa os quadros pedidos. -> (rótulos, {(quadro, vista): imagem})"""
    m = Modelo(proj, a.modelo, original)
    d = _pasta(proj, 'folha_o' if original else 'folha')
    P, nomes, V, alvos = [], [], [], []
    for c, q in _pedidos(m, a.clipes or ['bind']):
        P.append(m.poses(c, q))
        nomes += [f'{c}:{x}' for x in q]
        V.append(m.mostra(c, q))
        if a.foco:
            alvos += m.centro(a.foco, c, q, P[-1]).tolist()
    o = m.salvar(d / 'a.npz', np.concatenate(P), np.concatenate(V))
    rodar_blender('render.py', dict(objetos=[o], vistas={v: VISTAS[v] for v in vistas}, px=[a.px, a.px], escala=a.escala or (.7 if a.foco else 1.45 * altura(proj, a.modelo)), alvos=alvos or None,
                                    saida=str(d), seguir=True), d)
    acha = lambda i, v: d / (f'{i:04d}_{v}.png' if len(vistas) > 1 else f'{i:04d}.png')
    return nomes, {(i, v): Image.open(acha(i, v)).convert('RGB') for i in range(len(nomes)) for v in vistas}


def folha(proj, a):
    vistas, cab = _vistas(a), folhas.colunas(a.px)
    nomes, novo = _fotos(proj, a, a.original, vistas)
    if a.contra:                   # por vista: a linha da Riot em cima, a nossa embaixo, mesmos quadros
        _, riot = _fotos(proj, a, True, vistas)
        L = [folhas.pilha([folhas.tira([rotulo(f[i, v], f'{quem} {nomes[i]} {v}') for i in q]) for f, quem in ((riot, 'Riot'), (novo, 'nossa'))])
             for v in vistas for q in folhas.fatias(range(len(nomes)), cab)]
    else:                          # as vistas de um quadro ficam juntas na mesma linha, se couberem
        ims = [rotulo(novo[i, v], f'{n} {v}') for i, n in enumerate(nomes) for v in vistas]
        L = [folhas.tira(x) for x in folhas.fatias(ims, max(1, cab // len(vistas)) * len(vistas) if len(vistas) <= cab else cab)]
    return folhas.gravar(a.saida or proj.trabalho / 'folha.png', L)


def retrato(proj, clipe, quadro=0, vista=(-1.2, -5, .2), px=(924, 1680), escala=2., foco='Head', desloca=(0, 0, 0), modelo='principal'):
    """Uma pose em alta, fundo transparente, para tela de carregamento e capa. -> imagem RGBA (0..255, float)."""
    m = Modelo(proj, modelo)
    d = _pasta(proj, f'retrato{abs(hash((clipe, quadro, tuple(px), tuple(vista)))) % 9999}')
    P = m.poses(clipe, [quadro])
    alvo = (m.centro(foco, clipe, [quadro], P)[0] + desloca).tolist()
    o = m.salvar(d / 'a.npz', P, m.mostra(clipe, [quadro]))
    rodar_blender('render.py', dict(objetos=[o], vistas={'v': vista}, px=list(px), escala=escala, alvos=[alvo], saida=str(d), transparente=True, aa='16'), d)
    return np.asarray(Image.open(d / '0000.png').convert('RGBA'), float)


def tempo_da_mistura(proj, modelo, original, de, para):
    """Segundos que o jogo leva de um clipe a outro (arquivos), lidos do grafo. 0 = troca seca. Par sem entrada na tabela leva 0,2 s (padrão do motor, segundo a lol-meta-wiki)."""
    from . import estudo as es
    b = fm.ler_bin((proj.orig if original else proj.novo)(proj.rel(modelo, 'bin_anim')))
    e, C = next((e, dict(m)) for e in b.entradas if (m := fm.valor(e, 'mClipDataMap')))
    h = lambda x: x if isinstance(x, int) else fm.hash_caminho(x.lower())
    dono = {k: {h(grafo.arquivo_do(f)) for f in grafo.folhas(C, k)[:1] if grafo.arquivo_do(f)} for k in C}
    v = [float(fm.valor(x, 'mTime', .2) or 0.) for k, x in fm.valor(e, 'mBlendDataTable', []) or []
         if x.classe != fm.H('TransitionClipBlendData') and h(de) in dono.get(k >> 32, ()) and h(para) in dono.get(k & 0xffffffff, ())]
    return max(v) if v else .2


def emendar(m, proj, pedidos):
    """Vários clipes seguidos, como no jogo: 'idle1:0-20 run_in run:0-30 run@90:0-27 idle_enter'. A mistura usa o tempo do grafo com peso LINEAR, como o motor (lol-meta-wiki); a direção depois de uma virada continua valendo. Sai a 30 por segundo, no ritmo que o jogo toca cada clipe. -> (vértices, visibilidade, ["clipe quadro ms"] por quadro)"""
    P, V, nomes, antes, rumo = [], [], [], None, 0.
    for ped in pedidos:
        ped, _, q = ped.partition(':')
        c, vira = virada.separar(ped)
        rel = m.arquivo(c)
        T, R, S, _, _ = fm.ler_anm(m.pega(rel), m.E.sk)
        fps = grafo.ritmo(proj, rel, m.modelo, m.original)
        a, b = (int(x) for x in q.split('-')) if q else (0, len(T) - 1)
        q = a + np.array(grafo.em_trinta(b - a + 1, fps))
        n = len(T)
        k = np.where(q < n, q, (q - n) % max(1, n - 1) + 1)
        if vira:
            W = virada.provar(m.E, T, R, S, vira, q - a, None if m.original else m.pega) if a == 0 else virada.provar(m.E, *(x[(np.arange(n) + a) % max(1, n - 1)] for x in (T, R, S)), vira, q - a, None if m.original else m.pega)
        else:
            x = [T[k], R[k], S[k]]
            if antes:
                ms = tempo_da_mistura(proj, m.modelo, m.original, antes[0], rel)
                f = min(int(round(ms * 30)), len(q))
                if f:
                    (Ta, Ra, Sa), w = antes[1], (np.arange(f) + 1.)[:, None, None] / (f + 1)
                    sinal = np.where((x[1][:f] * Ra).sum(-1, keepdims=True) < 0, -1, 1)
                    r = Ra * sinal * (1 - w) + x[1][:f] * w
                    x = [np.concatenate([y0 * (1 - w) + y[:f] * w, y[f:]]) for y0, y in ((Ta, x[0]), (Ra, x[1]), (Sa, x[2]))]
                    x[1][:f] = r / np.linalg.norm(r, axis=-1, keepdims=True)
            W = m.E.fk(*x)
        G = np.eye(4)
        G[:3, :3] = rot((0, 0, 1), rumo)
        P.append(deformar(m.pos, m.ossos, m.w, G @ W @ m.E.inv))
        V.append(m.mostra(c, np.minimum(k, n - 1)))
        nomes += [f'{ped} q{x} {x / fps * 1000:.0f} ms' for x in q]
        rumo -= vira
        antes = rel, (T[k[-1]], R[k[-1]], S[k[-1]])
    return np.concatenate(P), np.concatenate(V), nomes


def video(proj, a):
    if not shutil.which('ffmpeg'):
        raise SystemExit('instale o ffmpeg para gerar vídeo')
    A, N = Modelo(proj, a.modelo, True), Modelo(proj, a.modelo)
    d, olhar = _pasta(proj, 'video'), []
    a.ate = a.ate or (10**6 if a.emenda else 120)
    partes, vistas = [], _vistas(a)

    def reduz(p, i):
        im = Image.open(p).convert('RGB')
        ImageDraw.Draw(im).text((8, im.height - 24), f'quadro {i} do mp4, {i / 30 * 1000:.0f} ms', fill=(235, 235, 235), font=ImageFont.load_default(size=15))
        return im.resize((folhas.LADO // 2, round(im.height * folhas.LADO / 2 / im.width)), Image.LANCZOS)
    for k, (c, _) in enumerate([('sequencia', None)] if a.emenda else [x.partition(':')[::2] for x in a.clipes or ['idle1', 'run', 'attack1']]):
        obj, larg, nomes = [], [], None
        for m, lado in ((A, 'original'), (N, 'nova')):
            if a.emenda:
                P, V, nomes = emendar(m, proj, a.clipes)
            else:
                P = m.poses(c)
                q = grafo.em_trinta(len(P), grafo.ritmo(proj, m.arquivo(c), a.modelo, m.original))
                P, V = P[q], m.mostra(c, q)
            n = len(P)
            if n < 60 and n < a.ate and not a.emenda:
                P, V = (np.concatenate([x[:-1], x[:-1], x[:1]]) for x in (P, V))
            obj.append(m.salvar(d / f'{k}_{lado}.npz', P[:a.ate], V[:a.ate]))
            x = np.load(obj[-1]['npz'])['P'][..., 0]
            larg.append((np.percentile(x, .5), np.percentile(x, 99.5)))
        sep = max(1.35, (larg[0][1] - larg[1][0] + .15) / 2)       # peça larga não invade o modelo vizinho
        cabe = 2 * max(sep - larg[0][0], sep + larg[1][1]) + .2
        for v in vistas:
            esq = 1 if VISTAS[v][1] < 0 else -1      # original sempre à esquerda do vídeo
            obj[0]['dx'], obj[1]['dx'] = float(-sep * esq), float(sep * esq)
            q = d / f'{k}_{v}'
            rodar_blender('render.py', dict(objetos=obj, vistas={v: VISTAS[v]}, px=[1200, 700], escala=float(a.escala or max(2.7 * altura(proj, a.modelo), cabe)),
                                            saida=str(q), seguir=True, formato='JPEG'), d)
            for i, p in enumerate(sorted(q.glob('*.jpg'))):
                rotulo(Image.open(p), f"{nomes[i] if nomes else c}   original | nova{f'   {a.lento}x mais lento' if a.lento > 1 else ''}").save(p, quality=93)
            f = sorted(q.glob('*.jpg'))
            um = len(f) if a.emenda or 2 * n - 1 != len(f) else n        # clipe curto toca duas vezes: basta olhar a primeira
            olhar += [reduz(f[i], i) for i in folhas.espalhados(um, 24 if a.emenda else folhas.AMOSTRA)]
            mp4 = d / f'{k}_{v}.mp4'
            subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-framerate', f'{30 / a.lento:g}', '-i', str(q / '%04d.jpg'), '-c:v', 'libx264',
                            '-crf', '20', '-r', '30', '-pix_fmt', 'yuv420p', str(mp4)], check=True)
            shutil.rmtree(q)
            partes.append(mp4)
        for o in obj:
            Path(o['npz']).unlink()
    (d / 'l.txt').write_text(''.join(f"file '{p.name}'\n" for p in partes))
    saida = Path(a.saida or proj.trabalho / 'comparacao.mp4')
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'concat', '-i', str(d / 'l.txt'), '-c', 'copy', '-movflags',
                    '+faststart', str(saida)], check=True)
    print(f'vídeo, para o dono: {saida.resolve()}\no mesmo em quadros, para você:')
    folhas.gravar(saida.with_suffix('.quadros.png'), [folhas.tira(x) for x in folhas.fatias(olhar, 2)])


def colisao(proj, a):
    """Tabela: % de quadros com cruzamento e média de pares, original x nova."""
    cfg = proj.cfg['colisao']
    if not cfg['pares']:
        sys.exit(SEM_PARES)
    M = {lado: Modelo(proj, a.modelo, lado == 'original') for lado in ('original', 'nova')}
    prontas = {lado: anatomia.volumes(m.E) for lado, m in M.items()}       # braço, perna, canela, cabeça e tronco, como na varredura
    usadas = sorted({x for p in cfg['pares'] for x in p})
    if falta := [x for x in usadas if x not in cfg['partes'] and x not in prontas['nova']]:
        sys.exit(f'[colisao] do skin.toml: não sei o que é {", ".join(falta)}. Partes prontas neste esqueleto: {", ".join(sorted(prontas["nova"])) or "nenhuma"}. '
                 f'Outra peça se declara em [colisao.partes.{falta[0]}], com ossos = "padrão do osso que mais puxa a pele dela"')
    clipes = [c for c in a.clipes] or list(proj.anims(a.modelo))
    d = _pasta(proj, 'colisao')
    tudo = {}
    for lado, m in M.items():
        partes = {}
        for n in usadas:
            p = cfg['partes'].get(n, {})
            alvo = np.isin(m.dom, m.E.ids(p['ossos']) if p else [m.E.id(x) for x in prontas[lado].get(n, ())])
            f = alvo[m.F].all(1) & m.visivel
            if 'submesh' in p:
                f &= np.isin(m.M, [i for i, x in enumerate(m.nomes) if x in p['submesh']])
            idx = np.unique(m.F[f])
            partes['v_' + n], partes['f_' + n] = idx, np.searchsorted(idx, m.F[f])
            if lado == 'nova' and not len(idx):
                print(f'AVISO: {n}: nenhuma face visível desta malha tem osso dominante {p.get("ossos", "do corpo")!r}. Os pares com ela não foram medidos', file=sys.stderr)
        pares = [p for p in cfg['pares'] if all(len(partes['f_' + x]) for x in p)]
        arq = {}
        for c in clipes:
            n = len(m.matrizes(c))
            arq[c] = str(d / f'{c}.npz')
            np.savez(arq[c], P=m.poses(c, np.arange(0, n, a.passo)), **partes)
        rodar_blender('colisao.py', dict(clipes=arq, pares=pares, saida=str(d / f'{lado}.json')), d)
        tudo[lado] = json.loads((d / f'{lado}.json').read_text())
        for p in arq.values():
            Path(p).unlink()
    print(f"{'clipe':34s}{'par':26s}{'original':>16s}{'nova':>16s}   (% quadros / média de pares)")
    for c in clipes:
        for p in sorted({*tudo['original'][c], *tudo['nova'][c]}):
            t = [f'{np.mean(np.array(q) > 0) * 100:4.0f}% {np.mean(q):7.1f}' if (q := tudo[l][c].get(p)) else '-' for l in ('original', 'nova')]
            print(f'{c[-33:]:34s}{p:26s}{t[0]:>16s}{t[1]:>16s}')


def ponte(cena=None, codigo='', nome='<codigo>', args=(), salvar=None, foto=None, vista=None):
    """Equivalente local do Blender MCP. Devolve dict(ok, saida, erro, cena)."""
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        rodar_blender('ponte.py', dict(codigo=codigo, nome=nome, args=list(args), salvar=salvar and str(Path(salvar).resolve()),
                                       foto=foto and str(Path(foto).resolve()), vista=vista, saida=f'{t}/r.json'), t, cena)
        return json.loads(Path(f'{t}/r.json').read_text())
