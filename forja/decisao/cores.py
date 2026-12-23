"""Mede a textura exportada. A máscara é explícita, em UV e na resolução da textura."""
import json
import numpy as np
from PIL import Image

from .. import estilo, formatos as fm
from ..base import BASE, BANCO, banco, cor
from .referencias import faixa


def ler(p, cfg, arquivo):
    a = fm.ler_tex(arquivo)
    m = np.asarray(Image.open(p / cfg['mascara']).convert('L')) > 127
    if m.shape != a.shape[:2] or not m.any() or m.all():
        raise ValueError('máscara precisa separar rosto e área protegida na resolução da textura')
    return a, m


def pintar(a, m, delta):
    b = a.copy()
    x = cor.oklab(a[m, :3]/255)
    x[:, 0] += delta
    b[m, :3] = np.rint(255*cor.de_oklab(x))
    return b


def medir(a, m):
    im = a/255
    if a.shape[-1] == 3:
        im = np.dstack((im, np.ones(m.shape)))
    vis = im[..., 3] > .5
    if not (vis & m).any() or not (vis & ~m).any():
        raise ValueError('sem amostra visível dentro ou fora do rosto')
    rgb = im[..., :3]
    l = cor.oklab(rgb)[..., 0]
    rosto = l[vis & m]
    corpo = l[vis & ~m]
    resumo = {}
    for k,mask in [('rosto',vis & m),('corpo',vis & ~m)]:
        pixels = rgb[mask]
        resumo[k] = cor.resumo(pixels,np.ones(len(pixels)),k)
    return dict(materiais=resumo,contraste=float(np.median(rosto)-np.median(corpo)), L95=float(np.percentile(rosto,95)),
                area_pct=100*float(m[vis].mean()), estilo_uv=estilo.medir(im),
                L50=float(np.median(rosto)), corpo_L50=float(np.median(corpo)),
                S50=float(np.median(cor.hsv(rgb[vis])[:,1])),
                paleta=cor.paleta(rgb[vis], np.ones(vis.sum())))


def referencias(cores, atual, excluir):
    z = json.loads(cor.PADROES.read_text())
    resumo = z['medidas']['foco_claro_cabeca']['todas']
    r = dict(criterio='ΔE00 bidirecional ponderado por área em UV, uma skin por campeão',
             fonte=str(BASE/'COR.md'), foco_cabeca_jogo=resumo, selecionadas=[])
    if not BANCO.exists():
        return r | dict(limite='só agregados, sem vizinhos individuais')
    paleta = [dict(hex=c,pct=1) for c in cores] or atual['paleta']
    itens = banco.consultar('select ch,skin,tex_paleta,tex_L50,tex_S50,foco_claro_cabeca,vfx_paleta from cores where ch<>? and tex_paleta is not null', excluir)
    for x in itens:
        x['tex_paleta'] = json.loads(x['tex_paleta'])
        x['distancia'] = cor.distancia(x['tex_paleta'], paleta)
    vistos = set()
    for x in sorted(itens, key=lambda a:a['distancia']):
        if x['ch'] in vistos:
            continue
        vistos.add(x['ch'])
        r['selecionadas'].append(x)
        if len(vistos) == 12:
            break
    v = np.array([x['tex_L50'] for x in r['selecionadas']], float)
    return r | dict(tex_L50=faixa(v,np.ones(len(v))), campeoes=len(v), excluidas=len(itens)-len(v))
