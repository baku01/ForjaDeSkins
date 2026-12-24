"""Reproduz o piloto de 19 slots sem misturar o histórico da cache interativa."""
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import time
from tempfile import TemporaryDirectory
from unittest.mock import patch

from forja import catalogo as c
from . import avaliar_catalogo as av

# Coorte reconstruída das linhas remanescentes da versão df989cec343a91f3.
IDS = """ahri/0 aurelionsol/38 belveth/0 diana/11 diana/25 evelynn/24 illaoi/0
jade_swaindemonform/0 kogmaw/10 lucian/72 masteryi/116 mordekaiser/44 nami/51
sylas/46 tryndamere/4 vayne/25 velkoz/0 yasuo/45 zed/31""".split()
ACOES = ['', 'idle1', 'run', 'attack1', 'spell1']
PEDIDOS = {
    'tentáculos nas costas durante a corrida': ('tentáculos', dict(localizacao='costas', acao='run')),
    'tentáculos nos braços': ('tentáculos', dict(localizacao='bracos')),
    'apêndices dorsais articulados': ('apêndices', dict(localizacao='costas', implementacao='esqueleto')),
    'apêndices com movimento orgânico': ('apêndices', dict(comportamento='movimento_organico')),
    'tentáculos visíveis durante a habilidade, sem VFX': ('tentáculos', dict(acao='spell', comportamento='visivel', excluir='vfx')),
}
DESTINO = c.RAIZ / '.cache/referencias/revisao'


def salvar(nome, dados):
    (DESTINO/nome).write_text(json.dumps(dados, ensure_ascii=False, indent=1, allow_nan=False), encoding='utf8')


def preparar():
    with closing(c._abrir()) as db:
        versao = c._indice(db)
        arq = Path(next(r[2] for r in db.execute('pragma database_list') if r[1]=='idx'))
        antes = arq.stat().st_size
        existentes = db.execute('select count(*) from idx.detalhe where chave like ?', (c._versao()+'%',)).fetchone()[0]
        falhas = {}
        t = time.perf_counter()
        for ref in IDS:
            for acao in ACOES:
                try:
                    c.detalhar(ref, acao=acao or None, cor=not acao)
                except (ValueError, KeyError, RuntimeError, OSError, SystemExit) as e:
                    falhas[f'{ref}:{acao}'] = str(e)
        segundos = time.perf_counter() - t
        linhas, geometrias = [], set()
        for ref, acao, dados in db.execute('select id,acao,dados from idx.detalhe where chave like ? order by id,acao',
                                          (c._versao()+'%',)):
            if ref not in IDS or acao not in ACOES or f'{ref}:{acao}' in falhas:
                raise ValueError('índice do ensaio contém entrada inesperada ou desatualizada: '+ref+':'+acao)
            p = json.loads(dados)
            f = c._skin(db, *ref.split('/'))
            geometrias.add((f['skl'],f['skn']))
            linhas.append(dict(id=ref, acao=acao, partes=len(p), com_curva=sum(bool(x.get('curva')) for x in p),
                               sha256=sha256(dados.encode()).hexdigest()))
        esperados = Counter((ref,a) for ref in IDS for a in ACOES if f'{ref}:{a}' not in falhas)
        if Counter((i['id'],i['acao']) for i in linhas) != esperados:
            raise ValueError('cache incompleta')
        return dict(patch=versao, versao_medidas=c._versao(), ids=IDS, acoes=ACOES, cor='repouso', linhas_antes=existentes,
                    geometria=len(geometrias), linhas=linhas, falhas=falhas, segundos=segundos,
                    crescimento=arq.stat().st_size-antes, bytes_indice=arq.stat().st_size)


def auditar(q, enriquecido):
    r = c.buscar(q, pecas=True, enriquecido=enriquecido)
    # Omitir as curvas e medições volumosas, manter a chave de ordenação e o contrafactual de cada peça.
    linhas = []
    for pecas in r['pecas_por_id'].values():
        for x in pecas:
            linhas.append(dict(componente=x['componente'], fonte=x['fonte'], pontuacao=x['pontuacao'],
                               acao=x['evidencia'].get('acao', x['evidencia'].get('categoria')), **x['ranking']))
    return dict(filtros=r['filtros'], exclusoes=r['exclusoes'], recusas=r['recusas'],
                topo=[x['id'] for x in r['candidatos']], pecas=linhas)


def comparar():
    pedidos = {}
    for pedido, (texto, filtros) in PEDIDOS.items():
        natural = c.buscar(pedido)
        estruturada = c.buscar(texto, **filtros)
        igual = all(natural[k] == estruturada[k] for k in ('filtros','candidatos','estado','exclusoes','skins_candidatas'))
        if not igual or natural['filtros']['nao_resolvidos']:
            raise ValueError((pedido, natural['filtros'], estruturada['filtros']))
        pedidos[pedido] = dict(estruturada=[texto,filtros], **natural)
    return pedidos


def executar():
    # Mesmo índice descartável da Forja, em cache de teste isolada. BANCO continua somente leitura.
    DESTINO.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=DESTINO) as pasta, patch.object(c, 'RAIZ', Path(pasta)):
        estado = preparar()
        retomada = preparar()
        if estado['linhas'] != retomada['linhas'] or estado['falhas'] != retomada['falhas']:
            raise ValueError('retomada mudou os pares ou as assinaturas da amostra')
        estado['retomada'] = {k:retomada[k] for k in ('segundos','crescimento','linhas_antes','bytes_indice')}
        salvar('indice.json', estado)
        resultados = {}
        for modo in (False, True):
            nome = 'enriquecida' if modo else 'base'
            resultados[nome] = dict(piloto=av.avaliar(enriquecido=modo),
                                    avaliacao=av.avaliar_expandida(enriquecido=modo))
            salvar(nome+'-ranking.json', {q:auditar(q,modo) for q in av.CONSULTAS})
            print(nome, resultados[nome]['piloto']['resumo'], resultados[nome]['avaliacao']['resumo'], flush=True)
        salvar('avaliacao.json', resultados)
        salvar('pedidos.json', comparar())
        print(DESTINO)


if __name__ == '__main__':
    executar()
