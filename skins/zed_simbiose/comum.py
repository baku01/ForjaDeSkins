"""Caminhos partilhados. BASE é a versão recebida: as etapas leem dela e gravam em P.saida, então repetir não acumula."""
import os
from pathlib import Path
from forja.projeto import Projeto
P = Projeto(os.environ.get('FORJA_PROJETO', Path(__file__).parent))
MODELOS = list(P.modelos())
BASE = P.trabalho / 'base'
def base(rel): return BASE / rel.lower()
