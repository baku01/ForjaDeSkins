"""Medidas e regras partilhadas pelas etapas desta skin."""
import os
from pathlib import Path
from forja import efeitos as ef
from forja.projeto import Projeto

P = Projeto(os.environ.get('FORJA_PROJETO', Path(__file__).parent))
MODELOS = list(P.modelos())
# paleta: tons quentes do original -> primeira cor, tons frios -> segunda (0..1)
REGRA = ef.bicolor((.85, .20, .30), (.35, .55, .95))
