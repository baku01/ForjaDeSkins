"""Comparações cegas dos arquivos reabertos. Esquema dos ossos e textura UV, sem simular o cliente."""
from pathlib import Path
import shutil
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from .. import formatos as fm
from . import movimento


def _cabecalho(im, legenda):
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, im.width, 47), fill='#111724')
    for x, letra in ((20, 'A'), (im.width // 2 + 20, 'B')):
        d.text((x, 10), letra, font=ImageFont.load_default(size=23), fill='#e8f6ff')
        d.text((x+35, 15), legenda, font=ImageFont.load_default(size=15), fill='#a6bacf')
    d.line([(im.width // 2, 0), (im.width // 2, im.height)], fill='#425165')
    return d


def _texturas(arquivos, destino):
    imagens = [Image.fromarray(fm.ler_tex(f)).convert('RGBA') for f in arquivos]
    if imagens[0].size != imagens[1].size:
        raise ValueError('texturas com resoluções diferentes')
    imagens = [ImageOps.contain(i, (416, 416), Image.Resampling.LANCZOS) for i in imagens]
    saida = {}
    for nome, cor in [('fundo_escuro', '#172a30'), ('fundo_claro', '#cfdbd0')]:
        im = Image.new('RGB', (960, 528), cor)
        _cabecalho(im, 'Textura UV   /   fundo ' + cor)
        for j, i in enumerate(imagens):
            im.paste(i, (j*480+(480-i.width)//2, 48+(480-i.height)//2), i)
        caminho = destino / (nome + '.png')
        im.save(caminho)
        saida[nome] = str(caminho)
    return saida


def _projetar(x, eixo):
    """Plano YX ou YZ. Mesma escala e centro nos dois painéis durante o clipe inteiro."""
    q = x[..., [1, eixo]] * [1, -1]
    lo, hi = q.min(axis=(0, 1, 2)), q.max(axis=(0, 1, 2))
    escala = 1 / max(1e-6, *((hi-lo)/[400, 172]))
    return np.rint((q-(lo+hi)/2)*escala).astype(int)


def _animacoes(P, cfg, arquivos, destino):
    a, b = [movimento.medir_anm(movimento.ler(P, cfg, f), cfg) for f in arquivos]
    fps, n = a['fps'], a['n']
    if n != b['n'] or abs(fps-b['fps']) > .001:
        raise ValueError('ANMs com durações ou taxas diferentes não admitem comparação quadro a quadro')
    x = np.array([v['curvas']['mundo_m'] for v in (a, b)])
    if not np.isfinite(x).all():
        raise ValueError('posição inválida na cadeia')
    vistas = [_projetar(x, eixo) for eixo in (0, 2)]
    fonte = ImageFont.load_default(size=14)

    def quadro(i):
        im = Image.new('RGB', (960, 544), '#192536')
        d = _cabecalho(im, f'Cadeia   /   quadro {i:03d}   /   {1000*i/fps:.0f} ms')
        for v, dados in enumerate(vistas):
            y = 48 + 248*v
            d.line((0, y, 960, y), fill='#425165')
            for j in range(2):
                d.text((480*j+20, y+12), ('Superior   Y / X', 'Lateral   Y / Z')[v], font=fonte, fill='#a6bacf')
                centro = [480*j+240, y+136]
                pontos = [tuple(p) for p in (dados[j, i]+centro).tolist()]
                rastro = dados[j, max(0, i-round(fps*.2)):i+1, -1] + centro
                d.line([tuple(p) for p in rastro.tolist()], fill='#b18042', width=3)
                d.line(pontos, fill='#79dce4', width=4)
                for k, (u, w) in enumerate(pontos):
                    r, cor = (8, '#f6f9ff') if k == 0 else (7, '#ffbd58') if k == len(pontos)-1 else (5, '#79dce4')
                    d.ellipse((u-r, w-r, u+r, w+r), fill=cor)
        return im

    # Painel em três instantes de maior separação por terço, sem alterar o tempo do vídeo.
    delta = np.linalg.norm(x[0]-x[1], axis=-1).max(axis=1)
    folha = Image.new('RGB', (960, 544*3))
    for k, trecho in enumerate(np.array_split(np.arange(n), 3)):
        folha.paste(quadro(trecho[np.argmax(delta[trecho])]), (0, k*544))
    folha.save(destino / 'quadros.png')
    saida = {'quadros': str(destino / 'quadros.png')}
    if not shutil.which('ffmpeg'):
        return saida | {'limite': 'ffmpeg ausente, só quadros sincronizados'}
    video = destino / 'comparacao.mp4'
    cmd = ['ffmpeg', '-loglevel', 'error', '-nostdin', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
           '-video_size', '960x544', '-framerate', str(fps), '-i', '-', '-an', '-c:v', 'libx264',
           '-threads', '2', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(video)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        with proc.stdin:
            for i in range(n):
                proc.stdin.write(quadro(i).tobytes())
        if proc.wait():
            raise RuntimeError('falha ao gerar o vídeo de comparação')
    return saida | {'video': str(video)}


def gerar(P, cfg, rel, arquivos, destino):
    """Recebe dois caminhos na ordem já sorteada, sem expor seus nomes na comparação."""
    if len(arquivos) != 2:
        raise ValueError('forneça exatamente duas alternativas')
    destino = Path(destino).resolve()
    tipo = Path(rel).suffix.lower()
    if tipo == '.tex':
        r = _texturas(arquivos, destino)
    elif tipo == '.anm':
        r = _animacoes(P, cfg, arquivos, destino)
    else:
        raise ValueError('prévia disponível para ANM ou TEX')
    if 'skn' in P.modelos()['principal']:
        r.update(_modelo(P,cfg,rel,arquivos,destino))
    return r


def _modelo(P, cfg, rel, arquivos, destino):
    """Mesma malha, pose, câmera, relógio e luz. Cada lado usa os bytes da alternativa."""
    from ..imagens import Modelo
    from ..esqueleto import deformar
    from ..percepcao import pintar
    m = Modelo(P, original=cfg.get('sintetico',False))
    anim = rel.endswith('.anm')
    tex = P.modelos()['principal']['texturas']
    caminhos = [tex.get(n,tex['*']).lower() for n in m.nomes]
    lados = []
    for arq in arquivos:
        if anim:
            T,R,S,fps,_ = fm.ler_anm(arq,m.E.sk)
            poses = deformar(m.pos,m.ossos,m.w,m.E.fk(T,R,S) @ m.E.inv)
            vis = m.mostra(Path(rel).stem,range(len(T)))
        else:
            poses = m.poses('bind')
            vis = m.mostra('bind',[0])
        imagens = [fm.ler_tex(arq if t==rel else P.novo(t)) for t in caminhos]
        lados.append((poses,vis,imagens))
    centro = np.array([0,.15,.63]) if cfg.get('sintetico') else np.zeros(3)
    angulo = -65 if anim else 0
    def par(q, fundo):
        im = Image.new('RGB',(640,342),'#111724')
        _cabecalho(im, f'Malha  /  quadro {q:03d}' if anim else 'Malha  /  repouso')
        for i,(poses,vis,imagens) in enumerate(lados):
            a = pintar(poses[q:q+1]-centro,m.F,m.M,m.uv,imagens,angulo,px=150,alt=cfg['altura'],
                       visivel=vis[q:q+1],largura=2.14,fundo=fundo)[0]
            im.paste(Image.fromarray(a),(320*i,48))
        return np.asarray(im)
    if not anim:
        fotos = {}
        for nome,fundo in [('escuro',(23,42,48)),('claro',(207,219,208))]:
            arq = destino/f'malha_{nome}.png'
            Image.fromarray(par(0,fundo)).save(arq)
            fotos['malha_'+nome] = str(arq)
        return fotos
    n = len(lados[0][0])
    fotos = []
    indices = np.rint(np.linspace(.35,.75,7)*(n-1)).astype(int)
    saida = {}
    if shutil.which('ffmpeg'):
        video = destino/'malha.mp4'
        cmd = ['ffmpeg','-loglevel','error','-nostdin','-y','-f','rawvideo','-pix_fmt','rgb24',
               '-video_size','640x342','-framerate',str(fps),'-i','-','-an','-c:v','libx264',
               '-threads','2','-pix_fmt','yuv420p','-movflags','+faststart',str(video)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
            with proc.stdin:
                for i in range(n):
                    frame = par(i,None)
                    proc.stdin.write(frame.tobytes())
                    if i in indices:
                        fotos.append(frame)
            if proc.wait():
                raise RuntimeError('falha ao gerar vídeo da malha')
        saida['video_malha'] = str(video)
    else:
        fotos = [par(i,None) for i in indices]
    arq = destino/'malha.png'
    Image.fromarray(np.vstack(fotos)).save(arq)
    return saida | dict(malha=str(arq))
