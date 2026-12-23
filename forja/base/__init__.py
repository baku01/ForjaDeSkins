"""Base de conhecimento: catálogo, cinemática, trocas, olhar, curvas, cor e estatística de TODO o jogo instalado, e o que compara as nossas animações com isso (`./f base`)."""
from pathlib import Path
RAIZ = Path(__file__).resolve().parents[2]
BASE = RAIZ / 'base'                          # versionado: só números, texto e estado do trabalho
LOCAL = RAIZ / '.cache/base'                  # por osso e por quadro: grande, refeito por `./f base extrair`
BANCO = BASE / 'dados/lol.sqlite'
