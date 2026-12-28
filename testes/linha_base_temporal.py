"""Linha de base: o que `tronco` e `tronco_fim` deixam passar quando a compressão só muda de hora ou de duração.

    .venv/bin/python -B -m testes.linha_base_temporal            # o pacote `forja` inteiro extraído do commit BASE (só o núcleo Rust é o local)
    .venv/bin/python -B -m testes.linha_base_temporal --atual    # o da árvore de trabalho, para comparar depois

Emite JSON determinístico. Tudo é sintético e vive numa pasta temporária: não abre a base da Riot nem grava no repositório.
O contrato de 100 ms é deste ensaio, não uma regra do jogo."""
import contextlib
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import numpy as np

# Nada de `forja` no topo: na linha de base o pacote inteiro vem do commit, num processo à parte.
RAIZ = Path(__file__).resolve().parents[1]
BASE = '7c58153'
CHAVE, N, FPS = 'principal:run', 32, 30.
NOMES = ('tronco', 'tronco_fim')
CONTRATO = dict(inicio_ms=100., duracao_ms=100., tolerancia_ms=round(1000 / FPS, 3), limiar=.875, escopo='só esta fixture, clipe principal:run',
                convencao='cada amostra q cobre [q/30, (q+1)/30) s; comprimido = valor abaixo do limiar')

SAUDAVEL, ATRASO, DURACAO, AMBOS = (3, 5, .75), (13, 15, .75), (3, 14, .75), (13, 24, .75)
FUNDO, FUNDO_TARDE = (3, 5, .65), (13, 24, .65)


def _aprovacao(clipe=CHAVE):
    return [dict(verificacao='tronco', clipe=clipe, ate=.36, fala='pode encolher mais o tronco na corrida (fala sintética)', referencia='minimo/0')]


# nome: (partida, entregue, exageros). O original é sempre SAUDAVEL.
CASOS = {
    'saudavel': (SAUDAVEL, SAUDAVEL, []),
    'so_atraso': (SAUDAVEL, ATRASO, []),
    'so_duracao': (SAUDAVEL, DURACAO, []),
    'atraso_e_duracao': (SAUDAVEL, AMBOS, []),
    'antes_tambem_ruim': (AMBOS, AMBOS, []),
    'variacao_aprovada_no_escopo': (SAUDAVEL, FUNDO, _aprovacao()),
    'variacao_sem_aprovacao': (SAUDAVEL, FUNDO, []),
    'aprovacao_de_outro_clipe': (SAUDAVEL, FUNDO, _aprovacao('principal:idle1')),
    'variacao_aprovada_em_outra_hora': (SAUDAVEL, FUNDO_TARDE, _aprovacao()),
}


def _git(*a):
    return subprocess.run(['git', *a], cwd=RAIZ, capture_output=True, text=True, check=True).stdout


def _curva(c):
    a, b, v = c
    r = np.ones(N)
    r[a:b + 1] = v
    return r


def _serie(valores):
    """A série exata da referência, sem a compressão do ANM."""
    return dict(series=[dict(propriedade='tronco_comprimento', regiao='tronco', lado='c', variante=None, clipe=CHAVE, unidade='razao', valores=[float(x) for x in valores], fps=FPS)],
                lacunas=[], arquivos={}, clipes={CHAVE: dict(quadros=len(valores), variantes={})})


def _contrato(valores):
    q = np.flatnonzero(np.asarray(valores) < CONTRATO['limiar'])
    inicio, duracao = q[0] * 1000 / FPS, len(q) * 1000 / FPS
    di, dd = inicio - CONTRATO['inicio_ms'], duracao - CONTRATO['duracao_ms']
    fora = [n for n, d in (('inicio', di), ('duracao', dd)) if abs(d) > CONTRATO['tolerancia_ms'] + 1e-6]
    return dict(quadros=[int(q[0]), int(q[-1])], inicio_ms=round(float(inicio), 2), duracao_ms=round(float(duracao), 2),
                delta_inicio_ms=round(float(di), 2), delta_duracao_ms=round(float(dd), 2), fora=fora)


def _item(i):
    ev = i['evidencia'] or {}
    return dict(estado=i['estado'], motivo=i['motivo'], origem=i['origem'], localizacao=[dict(serie=x['serie'], quadro=x['quadro'], quadros=x['quadros']) for x in ev.get('trechos', [])])


def _julgar(integral, nome, agora, riot, partida, exageros):
    bases = [('a partida', partida)]
    return dict(tabela=[dict(serie=integral._onde(k), valor=round(float(z[0]), 4), quadro=int(z[1])) for k, z in integral.tabela(agora, CHAVE, integral.SERIES[nome], riot).items() if z],
                qualidade=_item(integral._qualidade(nome, CHAVE, agora, riot, bases, exageros)),
                regressao=_item(integral._regressao(nome, CHAVE, agora, riot, bases, exageros)))


def _fotografia(E, P, onde):
    """Os detectores de fora do registro integral, lidos do ANM."""
    from forja import formatos as fm, funcional
    f = (P.orig if onde == 'orig' else P.novo)('anim/run.anm')
    T, R, S = fm.ler_anm(f, E.sk)[:3]
    return dict(clipes={CHAVE: funcional.linhas(funcional.medir(E, E.fk(T, R, S), FPS))}, contato={}, vfx={})


def _contato(P, original):
    from forja import contato
    contato._medir.g.clear()
    return {k: [round(float(v[0]), 2), int(v[1])] for k, v in contato._medir(P, 'principal', 'run', original).items()}


def _conferir(P):
    from forja import conferir
    tela = io.StringIO()
    with contextlib.redirect_stdout(tela):
        try:
            conferir.conferir(P)
        except SystemExit:
            pass
    return tela.getvalue().strip().splitlines()


def _outros(integral, agora, riot, partida, exageros):
    """(prova, verificação) -> estado, para todas as outras séries do registro e o relógio."""
    bases = [('a partida', partida)]
    r = {}
    for nome in integral.SERIES:
        if nome not in NOMES:
            r[f'qualidade:{nome}'] = integral._qualidade(nome, CHAVE, agora, riot, bases, exageros)['estado']
            r[f'regressao:{nome}'] = integral._regressao(nome, CHAVE, agora, riot, bases, exageros)['estado']
    return r | {f'{i["prova"]}:{i["verificacao"]}': i['estado'] for i in integral._relogio(CHAVE, agora, bases)}


def reproduzir(atual=False):
    """Roda no processo corrente: quem chama já escolheu de onde vem o `forja`."""
    from forja import catalogo_comparacao, integral, integral_medidas as medidas, investiga as inv
    from testes.catalogo_sintetico import base_sintetica
    from testes.teste_integral import boneco, grava
    from testes.teste_protecao import pose
    hashes = {m.__name__.rpartition('.')[2]: hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()[:16] for m in (integral, medidas)}
    with tempfile.TemporaryDirectory() as t:
        P, E = boneco(Path(t) / 'a')
        monta = lambda c, onde='novo': grava(P, E, pose(E, tronco=_curva(c), n=N), onde)
        monta(SAUDAVEL, 'orig')
        with base_sintetica(P):
            cat = catalogo_comparacao.consultar(P.pasta)
            saida = dict(
                esquema=1,
                versao=dict(base=_git('rev-parse', BASE).strip(), fonte='arvore' if atual else BASE, sha256=hashes),
                catalogo=dict(tipo='sintético (testes.catalogo_sintetico.base_sintetica)', estado=cat['estado'], motivo=cat['motivo'], patch=cat['patch'], assinatura=cat['assinatura'],
                              registros=[dict(id=x['id'], papel=x['papel'], assinatura=x['assinatura']) for x in cat['registros']],
                              compatibilidade='mesmo esqueleto, clipe run, 32 amostras a 30 Hz; original, partida e entregue são o mesmo boneco',
                              limites=['nada vem da Riot nem do jogo', 'a pele da fixture não segue a coluna: detectores de superfície do tronco não são exercitados']),
                entradas=dict(amostras=N, fps=FPS, base=1.0, clipe=CHAVE, original=dict(quadros=SAUDAVEL[:2], valor=SAUDAVEL[2]), contrato=CONTRATO,
                              casos={n: dict(partida=dict(quadros=a[:2], valor=a[2]), entregue=dict(quadros=b[:2], valor=b[2]), exageros=x) for n, (a, b, x) in CASOS.items()}))
            if cat['estado'] != 'ok':
                return saida | dict(resultado='inconclusivo: catálogo sem registro, nada foi comparado')
            medir = lambda original=False: integral.normalizar(medidas.medir(P, ['run'], original=original))
            riot, R, c_riot = medir(True), _fotografia(E, P, 'orig'), _contato(P, True)
            anm = lambda c: (monta(c), dict(dados=medir(), foto=_fotografia(E, P, 'novo'), contato=_contato(P, False), conferir=_conferir(P)))[1]
            resultados, controle = {}, None
            for nome, (antes, depois, exageros) in CASOS.items():
                A, Z = anm(antes), anm(depois)
                comprimento = next(s['valores'] for s in Z['dados']['series'] if s['propriedade'] == 'tronco_comprimento')
                outros = _outros(integral, Z['dados'], riot, A['dados'], exageros)
                curvas = {(s['propriedade'], s['regiao'], s['lado']): s['valores'] for s in Z['dados']['series']}
                fora = dict(series=outros, investiga_pioras=inv.pioras(R, A['foto'], Z['foto'], {(CHAVE, 'tronco')}), contato=Z['contato'], conferir=Z['conferir'], curvas=curvas)
                controle = controle or fora                                  # o primeiro caso é o saudável
                resultados[nome] = dict(
                    contrato=_contrato(comprimento),
                    serie_exata={n: _julgar(integral, n, _serie(_curva(depois)), _serie(_curva(SAUDAVEL)), _serie(_curva(antes)), exageros) for n in NOMES},
                    anm_exportado={n: _julgar(integral, n, Z['dados'], riot, A['dados'], exageros) for n in NOMES},
                    outros_detectores=dict(
                        registro_integral={k: v for k, v in fora['series'].items() if v != controle['series'].get(k)},
                        nao_aprovados_ja_no_saudavel=sorted(k for k, v in controle['series'].items() if v not in ('aprovado', 'nao_aplicavel')) if nome == 'saudavel' else None,
                        investiga_pioras=fora['investiga_pioras'],
                        contato_diferente_do_saudavel={k: v for k, v in fora['contato'].items() if v[0] != controle['contato'].get(k, [None])[0]},      # só o valor: quadro de zero é ruído
                        conferir_diferente_do_saudavel=[x for x in fora['conferir'] if x not in controle['conferir']],
                        series_com_curva_diferente_do_saudavel=sorted({k[0] for k, v in fora['curvas'].items() if v != controle['curvas'].get(k)})))
    passa = lambda r, nivel: all(r[nivel][n][p]['estado'] in ('aprovado', 'nao_aplicavel') for n in NOMES for p in ('qualidade', 'regressao'))
    return saida | dict(resultados=resultados, escapes={nivel: [n for n, r in resultados.items() if r['contrato']['fora'] and passa(r, nivel)] for nivel in ('serie_exata', 'anm_exportado')})


def na_base():
    """-> o JSON da linha de base: `git archive BASE forja` numa pasta temporária, à frente no caminho de um processo novo."""
    with tempfile.TemporaryDirectory() as t:
        with tarfile.open(fileobj=io.BytesIO(subprocess.run(['git', 'archive', BASE, 'forja'], cwd=RAIZ, capture_output=True, check=True).stdout)) as tar:
            tar.extractall(t, filter='data')
        for f in (RAIZ / 'forja').glob('forja_nucleo*'):                    # binário ignorado pelo git
            shutil.copy(f, Path(t) / 'forja' / f.name)
        codigo = 'import sys, runpy; sys.path[:0] = sys.argv[1:3]; sys.argv = ["x", "--filho"]; runpy.run_module("testes.linha_base_temporal", run_name="__main__")'
        r = subprocess.run([sys.executable, '-B', '-c', codigo, t, str(RAIZ)], cwd=t, capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(f'linha de base falhou:\n{r.stderr[-2000:]}')
        return json.loads(r.stdout)


if __name__ == '__main__':
    r = reproduzir('--atual' in sys.argv) if {'--atual', '--filho'} & set(sys.argv) else na_base()
    print(json.dumps(r, ensure_ascii=False, indent=1))
