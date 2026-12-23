"""Procedência dos resumos gerados pela CLI. Um arquivo legado nunca herda o patch do banco atual."""
import hashlib
import json
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from . import BASE, LOCAL, banco

# Etapa, resumo, módulos cuja mudança exige rever a comparação.
RESUMOS = {
    'extrair': ('erro_interpolacao', 'extrair medir'),
    'trocas': ('trocas_resumo', 'trocas medir'),
    'direcao': ('virada_modelo sequencia', 'direcao medir'),
    'estatistica': ('estatistica', 'estatistica medir extrair'),
    'percepcao': ('percepcao pesos', 'percepcao medir'),
    'dicionario': ('dicionario', 'dicionario'),
    'cor': ('cor_padroes', 'cor colorimetria'),
    'vfx': ('vfx_resumo', 'efeitos_censo efeitos_resumo'),
}


def _patch():
    if banco.BANCO.exists():
        try:
            linhas = banco.consultar("SELECT valor FROM meta WHERE chave='patch'")
            return linhas[0]['valor'] if linhas else None
        except sqlite3.OperationalError:
            return None


def _versao(modulos):
    h = hashlib.sha256()
    for m in modulos.split():
        h.update(Path(__file__).with_name(m + '.py').read_bytes())
    return h.hexdigest()


def registrar(etapa, parcial=False):
    if etapa not in RESUMOS:
        return
    resumos, modulos = RESUMOS[etapa]
    destino = LOCAL / 'procedencia'
    destino.mkdir(parents=True, exist_ok=True)
    for nome in resumos.split():
        arquivo = BASE / 'dados' / (nome + '.json')
        if arquivo.is_file():
            item = dict(patch=_patch(), versao_metricas=_versao(modulos), parcial=parcial,
                        sha256=hashlib.sha256(arquivo.read_bytes()).hexdigest(),
                        gerado_em=datetime.now(timezone.utc).isoformat())
            with tempfile.NamedTemporaryFile(mode='w', dir=destino, delete=False) as tmp:
                json.dump(item, tmp)
            Path(tmp.name).replace(destino / arquivo.name)


def conjuntos():
    patch = _patch()
    dados, problemas = {}, {}
    for resumos, modulos in RESUMOS.values():
        for nome in resumos.split():
            arquivo = BASE / 'dados' / (nome + '.json')
            ficha = LOCAL / 'procedencia' / arquivo.name
            info = json.loads(ficha.read_text()) if ficha.is_file() else {}
            atual = hashlib.sha256(arquivo.read_bytes()).hexdigest() if arquivo.is_file() else None
            if not atual:
                estado = 'ausente'
            elif not info or info.get('sha256') != atual:
                estado = 'procedência desconhecida' if not info else 'arquivo alterado'
                info = {}
            elif info['versao_metricas'] != _versao(modulos):
                estado = 'métricas alteradas'
            elif not patch or not info['patch']:
                estado = 'patch desconhecido'
            elif patch != info['patch']:
                estado = 'patch diferente do catálogo'
            elif info['parcial']:
                estado = 'atualização parcial'
            else:
                estado = 'compatível com o catálogo local'
            dados[nome] = dict(patch=info.get('patch'), versao_metricas=info.get('versao_metricas'),
                               gerado_em=info.get('gerado_em'), sha256=atual, estado=estado)
            if estado != 'compatível com o catálogo local':
                problemas.setdefault(estado, []).append(nome)
    return dados, [f"{estado}: {', '.join(nomes)}" for estado, nomes in problemas.items()]
