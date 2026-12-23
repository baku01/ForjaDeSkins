"""Azimute do personagem em torno de Z e inclinação da câmera em graus."""
import math
from ..base.ver import VISTAS

FIXAS = {**VISTAS,'perfil_oposto':(-90,8),'3q_oposto':(-35,20),
         'costas_3q':(135,20),'costas_3q_oposto':(-135,20),'topo':(0,90),'baixo':(0,-22)}
NOMES = {'3q':'diagonal','perfil':'lado','superior':'topo'}


def angulo(v):
    if v in FIXAS:
        return FIXAS[v]
    try:
        giro,inc = map(float,v.split(':'))
    except ValueError:
        raise ValueError(f'vista {v!r} desconhecida. Use volta, jogo360, topo ou giro:inclinação') from None
    if not math.isfinite(giro) or not -90<=inc<=90:
        raise ValueError('use giro finito e inclinação entre -90 e 90 graus')
    return giro%360,inc


def expandir(vistas):
    if isinstance(vistas,str):
        vistas = vistas.split(',')
    saida = {}
    for item in vistas:
        item = item.strip().lower()
        inc = {'volta':8,'jogo360':56}.get(item)
        itens = [f'{g}:{inc}' for g in range(0,360,45)] if inc else [NOMES.get(item,item)]
        for v in itens:
            g,i = angulo(v)
            saida.setdefault((g%360,i),v)
    if not saida:
        raise ValueError('informe pelo menos uma vista')
    return list(saida.values())
