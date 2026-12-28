"""A prévia viva de `Projeto`: lote inteiro ou nada, validade, e nenhum efeito no pacote, no estado ou no portão. Sem jogo nem rede.

  .venv/bin/python -B -m testes.teste_previa_viva
"""
import contextlib
import json
import os
import pickle
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forja import estado, projeto as pj                                         # noqa: E402

SKN, ANM = 'assets/characters/arraia/skins/base/arraia.skn', 'assets/characters/arraia/skins/base/animations/run.anm'


@contextlib.contextmanager
def projeto():
    with tempfile.TemporaryDirectory() as t:
        p = Path(t).resolve() / 'Arraia de Prova'
        p.mkdir()
        (p / 'skin.toml').write_text('campeao = "arraia"\netapas = []\n')
        P = pj.Projeto(str(p))
        P.saida(SKN).write_bytes(b'malha gravada')
        yield P


def lido(P):
    return {rel: f.read_bytes() for rel, f in P.arquivos_previa().items()}


def lotes(P):
    return list((P.trabalho / 'previa-viva').glob('lote-*'))


def recusa(tipo, faz):
    try:
        faz()
    except tipo as x:
        return str(x)
    raise AssertionError('passou')


def teste_lote_completo_troca_o_anterior():
    with projeto() as P:
        assert P.arquivos_previa() == {} and not (P.trabalho / 'previa-viva').exists(), 'perguntar não grava nada'
        P.publicar_previa({SKN.upper(): b'um', ANM: bytearray(b'clipe')})
        assert lido(P) == {SKN: b'um', ANM: b'clipe'}
        antes, hora = P.arquivos_previa(), time.time_ns()
        P.publicar_previa({SKN: b'dois', ANM: b'clipe'})
        agora = P.arquivos_previa()
        assert lido(P) == {SKN: b'dois', ANM: b'clipe'}
        assert all(agora[k].stat().st_ino != antes[k].stat().st_ino for k in agora), 'lote novo, arquivos novos, mesmo o que não mudou'
        horas = {f.stat().st_mtime_ns for f in agora.values()}
        assert len(horas) == 1 and hora <= horas.pop() <= time.time_ns(), 'a hora é a da publicação'
        P.publicar_previa({ANM: b'clipe'})
        assert lido(P) == {ANM: b'clipe'}, 'substitui: o que não veio saiu'
        assert antes[SKN].read_bytes() == b'um' and agora[SKN].read_bytes() == b'dois', 'quem lia um lote trocado há pouco termina'
        fica = P.arquivos_previa()
        P.limpar_previa()
        assert P.arquivos_previa() == {} and fica[ANM].read_bytes() == b'clipe'
        with patch.object(pj, 'FOLGA_DO_LOTE', -1):
            P.publicar_previa({SKN: b'x'})
        assert lido(P) == {SKN: b'x'} and len(lotes(P)) == 1, 'cumprida a folga, os trocados saem do disco'
        P.publicar_previa({})
        assert P.arquivos_previa() == {}


def teste_leitor_so_le():
    """O visor abre com leitura=True: pergunta sem gravar nem apagar, nem o que venceu. Atalho não passa."""
    with projeto() as P:
        P.publicar_previa({SKN: b'x', ANM: b'y'})
        L = pj.Projeto(str(P.pasta), leitura=True)
        foto = lambda: {str(f): f.lstat().st_mtime_ns for f in P.pasta.rglob('*')}
        antes, r = foto(), L.arquivos_previa()
        assert r.keys() == {SKN, ANM} and all(isinstance(f, Path) and f.is_file() and not f.is_symlink() for f in r.values())
        with patch.object(pj.time, 'time_ns', lambda: 2 ** 62):
            assert L.arquivos_previa() == {}
        assert foto() == antes
        r[SKN].unlink()
        r[SKN].symlink_to(P.pacote / SKN)
        assert L.arquivos_previa() == {}
        P.publicar_previa({SKN: b'x'})
        lote = L.arquivos_previa()[SKN].parents[SKN.count('/')]
        lote.rename(P.pasta / 'fora')
        lote.symlink_to(P.pasta / 'fora')
        assert L.arquivos_previa() == {}
        P.publicar_previa({SKN: b'z'})
        assert lido(L) == {SKN: b'z'}
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / 'skin.toml').write_text('campeao = "arraia"\n')
        assert pj.Projeto(t, leitura=True).arquivos_previa() == {} and not (Path(t) / 'trabalho').exists()


def teste_nada_do_projeto_muda():
    with projeto() as P:
        foto = lambda: (estado.marca(P.pasta), estado.marca_previa(P.pasta), estado.geracao(P.pasta), {str(f): (f.read_bytes(), f.stat().st_mtime_ns) for f in P.pasta.rglob('*') if f.is_file() and 'previa-viva' not in f.parts})
        antes = foto()
        with P.previa() as V:
            V.saida(SKN).write_bytes(b'rascunho')
        assert lido(P) == {SKN: b'rascunho'} and P.novo(SKN).read_bytes() == b'malha gravada' and foto() == antes
        P.limpar_previa()
        assert foto() == antes


def teste_bloco_soma_e_falha_nao_publica():
    with projeto() as P:
        with P.previa() as V:
            assert V.novo(SKN).read_bytes() == b'malha gravada'
            V.saida(SKN).write_bytes(b'nova')
            assert V.novo(SKN).read_bytes() == b'nova' and P.arquivos_previa() == {}, 'só aparece no fim do bloco'
        with P.previa() as V:
            assert V.novo(SKN).read_bytes() == b'nova' and pickle.loads(pickle.dumps(V)).saida(ANM) == V.saida(ANM), 'vale também em outro processo'
            V.saida(ANM).write_bytes(b'pose')
        assert lido(P) == {SKN: b'nova', ANM: b'pose'}

        def quebra():
            with P.previa() as V:
                V.saida(SKN).write_bytes(b'pela metade')
                raise KeyError('no meio')
        recusa(KeyError, quebra)
        with P.previa():
            pass
        assert lido(P) == {SKN: b'nova', ANM: b'pose'}


def teste_entrada_ruim_nao_muda_nada():
    with projeto() as P:
        P.publicar_previa({SKN: b'boa'})
        for rel in ('../fora.skn', '/etc/x', 'a//b', 'a/./b', 'c:/x', 'a\\b', '', '.oculto/x', 'a\0b'):
            assert 'WAD' in recusa(ValueError, lambda: P.publicar_previa({ANM: b'x', rel: b'x'})), rel
        for dado in (b'', 'texto', 3, None):
            recusa(ValueError, lambda: P.publicar_previa({SKN: dado}))
        with patch.object(pj.shutil, 'disk_usage', lambda p: type('D', (), dict(free=1e9))):
            assert '1 GB' in recusa(ValueError, lambda: P.publicar_previa({SKN: b'x'}))
        with patch.object(pj.os, 'replace', side_effect=OSError('disco')):
            recusa(OSError, lambda: P.publicar_previa({SKN: b'x'}))
        for rel in ('../fora.skn', '/etc/x', 'a/../../b', '.x', ''):
            with P.previa() as V:
                recusa(ValueError, lambda: V.saida(rel))
                recusa(ValueError, lambda: V.novo(rel))
        assert lido(P) == {SKN: b'boa'} and len(lotes(P)) == 1
        P.limpar_previa()
        (P.trabalho / 'previa-viva').rename(P.pasta / 'fora')
        (P.trabalho / 'previa-viva').symlink_to(P.pasta / 'fora')
        assert 'atalho' in recusa(ValueError, lambda: P.publicar_previa({SKN: b'x'})) and 'atalho' in recusa(ValueError, P.limpar_previa)


def teste_vence_e_cede_ao_pacote():
    with projeto() as P:
        P.publicar_previa({SKN: b'x'}, validade=60)
        with patch.object(pj.time, 'time_ns', lambda n=time.time_ns(): n + 59 * 10 ** 9):
            assert lido(P)
        for passou in (61, -5):                                         # venceu, ou o relógio voltou
            with patch.object(pj.time, 'time_ns', lambda n=time.time_ns(): n + passou * 10 ** 9):
                assert P.arquivos_previa() == {}
        P.saida('.DS_Store').write_bytes(b'x')
        assert lido(P), 'arquivo oculto do sistema não é gravação'
        P.saida(ANM).write_bytes(b'outro arquivo, gravado de verdade')
        assert P.arquivos_previa() == {}
        P.publicar_previa({SKN: b'x'})
        velho = P.pacote / SKN
        velho.write_bytes(b'malha trocada')
        os.utime(velho, (1, 1))
        assert P.arquivos_previa() == {}, 'cópia que mantém a data antiga também conta'


def teste_quem_ja_varreu_nao_varre_de_novo():
    with projeto() as P:
        P.publicar_previa({SKN: b'x', ANM: b'y'})
        ve = {k: (*m, 'o caminho no disco') for k, m in pj._marcas(P.pacote).items()}
        with patch.object(pj.os, 'walk', side_effect=AssertionError('varreu')):
            assert P.arquivos_previa(ve).keys() == {SKN, ANM}
            assert P.arquivos_previa({}) == {}, 'o arquivo do pacote sumiu'
            assert P.arquivos_previa(ve | {'outro.tex': (2 ** 62, 1, 1, 'x')}) == {}, 'gravado depois'
            assert P.arquivos_previa(ve | {ANM: (1, 1, 1, 'x')}) == {}, 'o pacote passou a ter o que não tinha'


def teste_indice_estragado_e_como_nao_haver():
    with projeto() as P:
        P.publicar_previa({SKN: b'x'})
        f = P.trabalho / 'previa-viva/atual.json'
        bom = json.loads(f.read_text())
        (P.pasta / 'segredo').write_bytes(b'x')
        um = bom['arquivos'][SKN]
        A = [None, [], 3, 'x', {}, {SKN: None}, {SKN: um[:1]}, {SKN: [1, 5]}, {SKN: [1, ['a', 1, 1]]}, {SKN: ['1', None]}, {'../../../segredo': [1, None]}, {str(P.pasta / 'segredo'): [1, None]}, {SKN.upper(): um}]
        L = [bom | {k: v} for k, V in dict(lote=['../../original', 'lote-sumiu', 3, None, ['x'], ''], quando=['1', None, 1e30, True, []], validade=['9', None, {}, float('nan')], arquivos=A).items() for v in V]
        for ruim in (b'', b'\xff\xfe', b'[]', b'{}', b'null', b'"x"', b'[' * 200_000, *(json.dumps(x).encode() for x in L), *(json.dumps({k: v for k, v in bom.items() if k != fora}).encode() for fora in bom)):
            f.write_bytes(ruim)
            assert P.arquivos_previa() == {}, ruim[:300]
            with P.previa() as V:
                assert V.novo(SKN).read_bytes() == b'malha gravada'
        f.unlink()
        f.mkdir()
        assert P.arquivos_previa() == {}
        f.rmdir()
        P.publicar_previa({SKN: b'y'})
        assert lido(P) == {SKN: b'y'}


def teste_leitor_nunca_ve_metade():
    """Dois editores publicam sem parar; cada lote tem o mesmo número nos dois arquivos."""
    with projeto() as P:
        fim, erros, vistos = threading.Event(), [], set()

        def edita(k):
            try:
                for n in range(60):
                    P.publicar_previa({SKN: b'%d-%d' % (k, n), ANM: b'%d-%d' % (k, n)})
            except BaseException as x:
                erros.append(x)
        T = [threading.Thread(target=edita, args=(k,)) for k in (1, 2)]
        [x.start() for x in T]
        while any(x.is_alive() for x in T):
            if r := lido(P):
                assert r.keys() == {SKN, ANM} and r[SKN] == r[ANM], r
                vistos.add(r[SKN])
        [x.join() for x in T]
        assert not erros and vistos and lido(P)[SKN] in (b'1-59', b'2-59'), (erros, len(vistos))


if __name__ == '__main__':
    for nome, f in list(globals().items()):
        if nome.startswith('teste_'):
            f()
            print('ok', nome)
