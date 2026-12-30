"""A tabela de cor da CLI: lê a faixa das skins medidas e imprime. A conta, os grupos e o texto de cada linha são de `regua_cor`."""
import json

from .regua_cor import linhas


def padroes():
    from . import BASE
    return json.loads((BASE / 'dados/cor_padroes.json').read_text(encoding='utf8'))


def tabela(valores, Z, grupo='todas', outra=None, so_fora=False):
    """Uma linha por parâmetro: valor, faixa p10/meio/p90, percentil e o que mudar. outra: (nome, {medida: valor}) para pôr ao lado. -> quantos fora"""
    for texto, fora in linhas(valores, Z, grupo, outra, so_fora):
        print(texto)
    return fora
