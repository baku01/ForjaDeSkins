"""De que arquivos uma decisão partiu: a assinatura de um arquivo e a da consulta inteira."""
import hashlib
from pathlib import Path

from .. import estado
from ..base import BASE, BANCO


def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def versao(P, rel):
    dados = [BASE/'dados'/n for n in ('intencoes.json','cor_padroes.json','estatistica.json')]
    dados += [BANCO,Path(str(BANCO)+'-wal'),P.pasta/'estado.json']
    if rel:
        dados += [P.orig(rel),P.novo(rel)]
    dados.extend(x for x in P.original.rglob('*') if x.is_file())
    return estado.marca_diagnostico(P.pasta,dados)
