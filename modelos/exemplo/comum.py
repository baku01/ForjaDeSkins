"""O que as etapas do exemplo dividem."""
import os
from pathlib import Path
from forja.projeto import Projeto

P = Projeto(os.environ.get('FORJA_PROJETO', Path(__file__).parent))
MODELOS = list(P.modelos())
CANTO = .004, .096, .031, .150         # u0, v0, u1, v1: vão do atlas da Annie que nenhum triângulo usa, visto em `./f inspecionar --uv`. A 01 põe a mecha ali, a 02 pinta
