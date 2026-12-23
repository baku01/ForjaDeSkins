"""Camada de decisão: do pedido em palavras ao que mudar na skin, com número.

  intencao       o que a pessoa disse -> hipóteses mensuráveis (`base/dados/intencoes.json`)
  sinais         quando, onde e em que direção cada parte se move, quadro a quadro
  referencias    quais animações da Riot servem para ESTE corpo, ESTA ação e ESTA parte
  diagnostico    a skin de agora contra essas referências e contra o original dela
  ajuste         os parâmetros que se pode mexer num clipe pronto
  intervencao    quanto cada parâmetro muda cada medida, e o menor conjunto que chega ao alvo
  cores          o mesmo caminho para cor e textura
  validacao      antes e depois: chegou? o que piorou?
  memoria        o que foi decidido, medido e julgado

Em Python: `from forja import decisao; decisao.diagnosticar('minha_skin', 'corre', pedido='braços rígidos')` devolve o mesmo dicionário que o comando com `--json`.
"""


def __getattr__(nome):
    """Funções públicas, importadas só quando usadas"""
    from importlib import import_module
    onde = dict(consultar='local', intencoes='intencao', interpretar='intencao',  diagnosticar='diagnostico', orientar='intervencao', validar='validacao', preferencias='memoria', testar='intervencao', avaliar='memoria', reverter='validacao')
    if nome in onde:
        return getattr(import_module(f'.{onde[nome]}', __name__), nome)
    raise AttributeError(nome)
