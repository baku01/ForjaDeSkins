"""Arraia mecânica original. Projeto mínimo, sem arquivos do jogo."""
import json
import struct
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .. import formatos as fm
from ..esqueleto import base_jogo, mover, quat, rot


def criar(pasta, fps=30):
    p = Path(pasta)
    p.mkdir(parents=True, exist_ok=False)
    (p / 'skin.toml').write_text('''campeao="arraia"
sintetico=true
etapas=["02_textura.py","03_animacao.py"]
[modelo.principal]
skl="corpo.skl"
skn="corpo.skn"
animacoes="anim"
[modelo.principal.texturas]
"*"="pele.tex"
''')
    for etapa, rel in [('02_textura.py', 'pele.tex'), ('03_animacao.py', 'anim/run.anm')]:
        (p / etapa).write_text(f"""import os, shutil
from forja.projeto import Projeto
P = Projeto(os.environ['FORJA_PROJETO'])
shutil.copyfile(P.orig('{rel}'), P.saida('{rel}'))
""")
    d = p / 'original'
    (d / 'anim').mkdir(parents=True)
    # SKL v0 de uma raiz, demais ossos pelo mesmo escritor usado nas skins.
    h = fm._nucleo().elf('Root')
    ident = [0., 0., 0., 1., 1., 1., 0., 0., 0., 1.]
    raiz = struct.pack('<IIIHH7I', 181, 0x22FD4FC3, 0, 0, 1, 1, 64, 164, 172, 176, 176, 176)
    malha(d / 'corpo.skn')
    sk = d / 'corpo.skl'
    sk.write_bytes(raiz.ljust(64, b'\0') + struct.pack('<HhhHIf20fI', 0, 0, -1, 0, h, 1., *ident, *ident, 16)
                   + struct.pack('<IIHxx', 0, h, 0) + b'Root\0')
    ossos = [('Spine', 0, (0, 0, .9)), ('Head', 1, (0, -.28, 1.1))]
    ossos += [(f'Tentacle{i+1}', 1 if not i else i+2, (0, .15 + .18*i, .9)) for i in range(6)]
    esq = fm.acrescentar_ossos(sk, sk, [(n, j, base_jogo(mover(np.array(x)))) for n, j, x in ossos])
    t = np.arange(4*fps+1) / fps
    T, R, S = (np.tile(a, (len(t), 1, 1)) for a in esq.locais())
    fase = np.clip((t-.5)/3, 0, 1)
    R[:, 1] = quat(rot((0, 1, 0), 32*np.sin(6*np.pi*fase)*np.sin(np.pi*fase)**2))
    R[:, 0] = quat(rot((0, 1, 0), 45*np.clip(t-2, 0, 1)))
    fm.gravar_anm(d / 'anim/run.anm', T, R, S, esq, fps)
    im = Image.new('RGBA', (128, 128))
    a = ImageDraw.Draw(im)
    a.polygon([(4,95),(45,17),(83,17),(124,95),(64,121)], '#17131f')
    for x in [35,93]:
        a.ellipse((x-9,56,x+9,85), '#631885')
        a.line((x,64,64,110), '#bc152b', 6)
    a.ellipse((46,22,82,55), '#411943')
    for x in [57,71]:
        a.ellipse((x-3,36,x+3,40), '#cc202d')
    m = Image.new('L', im.size)
    ImageDraw.Draw(m).ellipse((46,22,82,55), 255)
    m.save(p / 'rosto.png')
    (d / 'pele.tex').write_bytes(struct.pack('<4sHH4B', b'TEX\0',128,128,0,20,0,0)+im.tobytes('raw','BGRA'))
    perfil = dict(sintetico=True, altura=1.1, base='Spine', cadeia=[n for n,_,_ in ossos[2:]],
                  textura='pele.tex', mascara='rosto.png', corpo={'peito':'Spine','quadril':'Root','cabeca':'Head'},
                  raio_m=.12, limite_graus=12, limite_L=.65)
    (p / 'decisao.json').write_text(json.dumps(perfil))
    return p


def malha(destino):
    """Corpo abaulado com duas faces e apêndice afilado com pesos entre gomos."""
    from ..malha import grade, tubo, normais
    from ..esqueleto import para_jogo, dir_jogo
    y, t = np.meshgrid(np.linspace(18,120,45), np.linspace(-1,1,33), indexing='ij')
    largura = np.interp(y,[17,95,121],[18,59,0])
    x = largura*t
    h = np.sqrt(np.maximum(0,1-t*t))*np.sin(np.pi*(y-18)/102)
    uv = np.c_[64+x.ravel(),y.ravel()]/128
    casca = lambda lado: np.c_[x.ravel()*.008,(y.ravel()-91)*.007,.9+lado*.115*h.ravel()]
    f = grade(*y.shape)
    n = len(uv)
    curva = np.c_[np.zeros(31),np.linspace(.15,1.05,31),np.full(31,.9)]
    p,g,u,s = tubo(curva,np.linspace(.061,.006,len(curva)),12,uv=(.47,.84,.53,.86))
    vertices = np.vstack((casca(1),casca(-1),p))
    faces = np.vstack((f,f[:,::-1]+n,g+2*n))
    v = np.zeros(len(vertices),fm.VERTICE[52])
    v['p'] = para_jogo(vertices)
    v['n'] = dir_jogo(normais(vertices,faces))
    v['uv'] = np.vstack((uv,uv,u))
    v['b'][:2*n,0] = 1
    v['w'][:2*n,0] = 1
    i = np.minimum((s*5).astype(int),4)
    v['b'][2*n:,:2] = np.c_[i+3,i+4]
    v['w'][2*n:,:2] = np.c_[1-(s*5-i),s*5-i]
    fm.gravar_skn(destino,[('corpo',0,len(v),0,faces.size)],faces[:,::-1].ravel(),v)
