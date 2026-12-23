"""Prancha de RGBA projetado. Escala comum em metros do modelo com skinScale."""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..base import cor

FUNDOS = {'neutro':(32,36,45), 'contraste':(219,224,228), 'escuro':(12,14,19)}
VISTA = dict(frente='Frente',costas='Costas',lado='Perfil',jogo='Câmera do jogo · 56°',diagonal='Três quartos')
VISTA.update(perfil_oposto='Perfil oposto',topo='Superior',baixo='De baixo',**{
    '3q_oposto':'Três quartos oposto','costas_3q':'Costas · 3/4','costas_3q_oposto':'Costas · 3/4 oposto'})


def rotulo(v):
    if v in VISTA:
        return VISTA[v]
    g,i = v.split(':')
    return f'{g}°  /  {i}°'


OURO = '#EEC788'


def fonte(t,b=False):
    for raiz,nome in [('/System/Library/Fonts/Supplemental','Arial Bold.ttf' if b else 'Arial.ttf'),
                      ('','DejaVuSans-Bold.ttf' if b else 'DejaVuSans.ttf'),('C:/Windows/Fonts','arialbd.ttf' if b else 'arial.ttf')]:
        try:
            return ImageFont.truetype(str(Path(raiz)/nome),t)
        except OSError:
            pass
    return ImageFont.load_default(size=t)


def cores(im):
    x = np.asarray(im)
    rgb = x[x[:,:,3]>127,:3]
    if not len(rgb):
        raise ValueError('recorte sem pixels visíveis')
    rgb = rgb[::max(1,len(rgb)//30000)]/255.
    l = cor.oklab(rgb)[:,0]
    return dict(paleta=cor.paleta(rgb,np.ones(len(rgb)),6),contraste_L90_L10=round(float(np.diff(np.percentile(l,[10,90]))[0]),4))


def montar(linhas, fundo, tamanho, foco):
    """Uma linha por referência ou quadro. A caixa de cada vista mantém sua proporção."""
    n = len(linhas[0]['vistas'])
    w,h = tamanho,round(tamanho*1.08)
    gap,topo,rodape = 12,78,80
    cols = 4 if n>5 else n
    grades = (n+cols-1)//cols
    altura = topo+h+rodape+(grades-1)*(h+gap)
    largura = max(510,cols*(w+gap)+gap)
    im = Image.new('RGB',(largura,altura*len(linhas)+8),'#12151C')
    d = ImageDraw.Draw(im)
    escala = min(min((w-30)/v['largura_m'],(h-62)/v['altura_m']) for l in linhas for v in l['vistas'])
    for j,l in enumerate(linhas):
        y = j*altura
        nome = l['nome']
        texto = f"{l['id']}    /    {l['pose']}" + (f"    /    {foco.replace('_',' ')}" if foco else '')
        t = 26
        while t>13 and d.textlength(nome,font=fonte(t,True))>largura-84:
            t-=1
        d.text((19,y+15),f'{j+1:02}',font=fonte(22,True),fill=OURO)
        d.text((64,y+12),nome,font=fonte(t,True),fill='#F4F6FE')
        d.text((65,y+47),texto,font=fonte(15),fill='#B5C2D6')
        for i,v in enumerate(l['vistas']):
            x = (largura-cols*(w+gap)+gap)//2+(i%cols)*(w+gap)
            z = y+topo+(i//cols)*(h+gap)
            d.rounded_rectangle((x,z,x+w,z+h),radius=10,fill=FUNDOS[fundo])
            d.text((x+16,z+13),rotulo(v['vista']),font=fonte(16,True),fill='#272F3F' if fundo=='contraste' else '#CDD6E6')
            a,b = max(1,round(v['largura_m']*escala)),max(1,round(v['altura_m']*escala))
            fg = v['imagem'].resize((a,b),Image.Resampling.LANCZOS)
            im.paste(fg,(x+(w-a)//2,z+37+(h-37-b)//2),fg)
        pal = l['cor']['paleta']
        x = 18
        for k,c in enumerate(pal):
            nx = largura-18 if k==len(pal)-1 else x+round((largura-36)*c['pct']/100)
            d.rectangle((x,y+altura-rodape+16,max(x,nx-2),y+altura-rodape+30),fill=c['hex'])
            x = nx
        d.text((18,y+altura-rodape+42),'Paleta da primeira vista   ·   Textura difusa   ·   Sem partículas',font=fonte(14),fill='#A9B5C7')
    return im,round(escala,3)


def alinhar(linhas):
    """Conserva o deslocamento projetado entre frames. A caixa comum segue a origem do rig."""
    for vistas in zip(*(l['vistas'] for l in linhas)):
        lo = np.min([v['origem'] for v in vistas],axis=0)
        hi = np.max([v['origem']+[v['largura_m'],v['altura_m']] for v in vistas],axis=0)
        for v in vistas:
            k = v['imagem'].width/v['largura_m']
            w,h = np.ceil((hi-lo)*k).astype(int)
            if w*h>16e6:
                raise ValueError('deslocamento excessivo, reduza a janela')
            tela = Image.new('RGBA',(w,h))
            tela.paste(v['imagem'],tuple(np.rint((v['origem']-lo)*k).astype(int)))
            v.update(imagem=tela,largura_m=hi[0]-lo[0],altura_m=hi[1]-lo[1])


def sequencia(linhas,fundo,tamanho,foco):
    """Folha temporal em ordem de ocorrência, incluindo a passagem pelo zero."""
    cols = min(5,len(linhas))
    w,h = tamanho,round(tamanho*1.1)
    largura = cols*(w+10)+10
    altura = 84+((len(linhas)+cols-1)//cols)*(h+12)
    if largura*altura>80e6:
        raise ValueError('prancha extensa, selecione um trecho menor')
    tela = Image.new('RGB',(largura,altura),'#12151C')
    d = ImageDraw.Draw(tela)
    a = linhas[0]
    d.text((18,11),a['nome'],font=fonte(23,True),fill='#F4F6FE')
    d.text((18,44),'   /   '.join([a['id'],a['pose'].split('   ·')[0],rotulo(a['vistas'][0]['vista']),
        (foco or 'corpo').replace('_',' ')]),font=fonte(15),fill=OURO)
    escala = min(min((w-16)/v['largura_m'],(h-48)/v['altura_m']) for l in linhas for v in l['vistas'])
    for i,l in enumerate(linhas):
        v = l['vistas'][0]
        x,y = 10+i%cols*(w+10),75+i//cols*(h+12)
        d.rounded_rectangle((x,y,x+w,y+h),radius=8,fill=FUNDOS[fundo])
        d.text((x+12,y+10),l['pose'].split('   ·   ',1)[1],font=fonte(14,True),
               fill='#272F3F' if fundo=='contraste' else '#CDD6E6')
        b,c = round(v['largura_m']*escala),round(v['altura_m']*escala)
        fg = v['imagem'].resize((b,c),Image.Resampling.LANCZOS)
        tela.paste(fg,(x+(w-b)//2,y+34+(h-34-c)//2),fg)
    return tela,round(escala,3)
