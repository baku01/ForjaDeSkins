"""Camada de decisão: do pedido em palavras ao que mudar na skin, com número.

  intencao       o que a pessoa disse -> hipóteses mensuráveis (`base/dados/intencoes.json`)
  sinais         quando, onde e em que direção cada parte se move, quadro a quadro
  referencias    quais animações da Riot servem para ESTE corpo, ESTA ação e ESTA parte
  cores          o mesmo caminho para cor e textura
"""


def __getattr__(nome):
    """Funções públicas, importadas só quando usadas"""
    from importlib import import_module
    onde = dict(consultar='local', intencoes='intencao', interpretar='intencao')
    if nome in onde:
        return getattr(import_module(f'.{onde[nome]}', __name__), nome)
    raise AttributeError(nome)
