"""Cache de assinaturas (forja/assinaturas.py): reaproveitar nunca pode esconder mudança. Só arquivos temporários. Rode python -B -m testes.teste_assinaturas."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from forja import assinaturas as ass

RAIZ = Path(__file__).resolve().parents[1]
ASSENTA = .12                                                           # s: passa de `FINO` (50 ms); relógio grosso é coberto à parte
sha = lambda b: hashlib.sha256(b).digest()


def _zerar():
    """Como um processo que acabou de abrir."""
    ass._guardado = None
    ass._novos.clear()
    ass._lidos, ass._nivel, ass._refaz, ass._grava = {}, 0, False, True
    ass.contagem.update(lidos=0, reaproveitados=0)


@contextmanager
def area():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d).resolve()
        with patch.object(ass, 'ARQUIVO', d / 'cache' / 'assinaturas.json'), patch.dict(os.environ):
            os.environ.pop(ass.VARIAVEL, None)
            _zerar()
            try:
                yield d
            finally:
                _zerar()


def arquivo(d, nome='a.bin', dados=b'conteudo-1'):
    f = d / nome
    f.write_bytes(dados)
    time.sleep(ASSENTA)
    return f


def novo_processo():
    ass._gravar()
    _zerar()


def le(f, **kw):
    """-> (hash, leu do disco?)"""
    antes = ass.contagem['lidos']
    return ass.digest(f, **kw), ass.contagem['lidos'] > antes


def teste_valor_e_o_do_hashlib_e_reaproveita():
    with area() as d:
        f = arquivo(d)
        assert le(f) == (sha(b'conteudo-1'), True)
        assert le(f) == (sha(b'conteudo-1'), False) and ass.contagem == dict(lidos=1, reaproveitados=1)
        v = arquivo(d, 'vazio', b'')
        assert le(v) == (sha(b''), True) and le(v) == (sha(b''), False)


def teste_reaproveita_de_um_processo_para_outro():
    with area() as d:
        f = arquivo(d)
        codigo = (f'from pathlib import Path\nfrom forja import assinaturas as a\na.ARQUIVO = Path({str(ass.ARQUIVO)!r})\n'
                  f'h = a.digest({str(f)!r})\nprint(h.hex(), a.contagem["lidos"], a.contagem["reaproveitados"])')
        rodar = lambda: subprocess.run([sys.executable, '-B', '-c', codigo], cwd=RAIZ, env=dict(os.environ, PYTHONPATH=str(RAIZ)), capture_output=True, text=True, timeout=60).stdout.split()
        assert rodar() == [sha(b'conteudo-1').hex(), '1', '0']
        assert rodar() == [sha(b'conteudo-1').hex(), '0', '1'], 'o segundo processo releu o que não mudou'


def teste_mesmo_tamanho_com_mtime_devolvido_e_visto():
    with area() as d:
        f = arquivo(d)
        ass.digest(f)
        s = f.stat()
        novo_processo()
        f.write_bytes(b'conteudo-2')
        os.utime(f, ns=(s.st_atime_ns, s.st_mtime_ns))
        assert (f.stat().st_mtime_ns, f.stat().st_size) == (s.st_mtime_ns, s.st_size), 'a fixture devia imitar o arquivo antigo'
        assert le(f) == (sha(b'conteudo-2'), True)


def teste_troca_por_renomear_e_visto():
    with area() as d:
        f = arquivo(d)
        outro = arquivo(d, 'b.bin', b'conteudo-9')
        s = f.stat()
        os.utime(outro, ns=(s.st_atime_ns, s.st_mtime_ns))
        ass.digest(f), ass.digest(outro)
        os.replace(outro, f)
        assert ass.digest(f) == sha(b'conteudo-9')


def teste_recem_escrito_nao_e_guardado():
    with area() as d:
        f = d / 'a.bin'
        f.write_bytes(b'agora')
        with patch.object(ass, '_assentou', lambda *_: False):
            assert le(f)[1] and le(f)[1], 'o que acabou de mudar foi reaproveitado'
        agora = 10 ** 18
        assert not ass._assentou(agora - 1_000_001, agora) and ass._assentou(agora - 100_000_001, agora)
        assert not ass._assentou(agora - 10 ** 9, agora) and ass._assentou(agora - 3 * 10 ** 9, agora), 'relógio de segundos inteiros pede espera maior'
        assert not ass._assentou(agora + 1, agora), 'ctime no futuro nunca assenta'


def _envenenar(f):
    """Cache íntegra, com os metadados certos e o hash errado."""
    s = f.stat()
    corpo = json.dumps(dict(versao=ass.VERSAO, arquivos=[[s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns, sha(b'mentira').hex()]])).encode()
    ass.ARQUIVO.parent.mkdir(exist_ok=True)
    ass.ARQUIVO.write_bytes(hashlib.sha256(corpo).hexdigest().encode() + b'\n' + corpo)
    _zerar()


def teste_conferir_le_de_verdade_e_corrige():
    with area() as d:
        f = arquivo(d)
        _envenenar(f)
        assert le(f) == (sha(b'mentira'), False), 'a fixture devia enganar a chamada simples'
        assert le(f, conferir=True) == (sha(b'conteudo-1'), True)
        novo_processo()
        assert ass.digest(f) == sha(b'conteudo-1'), 'a correção não foi gravada'


def teste_conferencia_le_uma_vez_por_arquivo_e_aninhada_e_a_mesma():
    with area() as d:
        f = arquivo(d)
        _envenenar(f)
        with ass.conferencia():
            assert le(f) == (sha(b'conteudo-1'), True)
            with ass.conferencia():
                assert le(f) == (sha(b'conteudo-1'), False)
            assert os.environ.get(ass.VARIAVEL) == '1' and le(f)[1] is False
        assert ass.VARIAVEL not in os.environ
        assert le(f) == (sha(b'conteudo-1'), False), 'fora dela volta a reaproveitar, já com o valor certo'
        with ass.conferencia():
            assert le(f)[1], 'uma conferência nova lê de novo'


def teste_processo_aberto_dentro_da_conferencia_tambem_le():
    with area() as d:
        f = arquivo(d)
        _envenenar(f)
        codigo = (f'from pathlib import Path\nfrom forja import assinaturas as a\na.ARQUIVO = Path({str(ass.ARQUIVO)!r})\n'
                  f'print(a.digest({str(f)!r}).hex(), a.contagem["lidos"])')
        with ass.conferencia():
            r = subprocess.run([sys.executable, '-B', '-c', codigo], cwd=RAIZ, env=dict(os.environ, PYTHONPATH=str(RAIZ)), capture_output=True, text=True, timeout=60)
        assert r.stdout.split() == [sha(b'conteudo-1').hex(), '1'], r.stdout + r.stderr


def teste_fork_dentro_da_conferencia_le_por_conta_propria():
    if not hasattr(os, 'fork'):
        raise unittest.SkipTest('sem os.fork neste sistema')
    with area() as d:
        f = arquivo(d)
        _envenenar(f)
        with ass.conferencia():
            assert le(f) == (sha(b'conteudo-1'), True)
            r, w = os.pipe()
            filho = os.fork()
            if not filho:                                               # no filho nada sobe: responde pelo tubo e sai sem os avisos do pai
                try:
                    h = [ass.digest(f).hex(), ass.contagem['lidos'], ass.digest(f).hex(), ass.contagem['lidos'], ass.contagem['reaproveitados']]
                    os.write(w, json.dumps(h).encode())
                finally:
                    os._exit(0)
            os.close(w)
            with os.fdopen(r) as saida:
                visto = saida.read()
            os.waitpid(filho, 0)
            certo = sha(b'conteudo-1').hex()
            assert json.loads(visto) == [certo, 1, certo, 1, 1], f'o filho usou a leitura do pai em vez de ler: {visto}'
            assert le(f) == (sha(b'conteudo-1'), False), 'o fork mexeu na conferência do pai'


def teste_cache_estragada_ou_de_outra_versao_nao_derruba():
    with area() as d:
        f = arquivo(d)
        ass.digest(f)
        ass._gravar()
        integra = ass.ARQUIVO.read_bytes()
        corpo = integra.partition(b'\n')[2]
        outra = json.dumps(json.loads(corpo) | dict(versao=ass.VERSAO + 1)).encode()
        torta = json.dumps(dict(versao=ass.VERSAO, arquivos=[[1, 2, 3]])).encode()
        assina = lambda c: hashlib.sha256(c).hexdigest().encode() + b'\n' + c
        for estrago in (b'', b'lixo', integra[:-3], b'0' * 64 + b'\n' + corpo, assina(outra), assina(torta), assina(b'[]')):
            ass.ARQUIVO.write_bytes(estrago)
            _zerar()
            assert le(f) == (sha(b'conteudo-1'), True), estrago[:40]


def teste_cache_que_nao_grava_segue():
    with area() as d:
        f = arquivo(d)
        (d / 'cache').write_bytes(b'arquivo onde devia haver pasta')
        assert le(f) == (sha(b'conteudo-1'), True)
        ass._gravar()
        assert le(f) == (sha(b'conteudo-1'), False) and (d / 'cache').read_bytes() == b'arquivo onde devia haver pasta'


def teste_gravacao_junta_o_que_outro_processo_gravou_e_respeita_o_limite():
    with area() as d:
        a, b, c = (arquivo(d, n, n.encode()) for n in ('a', 'b', 'c'))
        ass.digest(a)
        novo_processo()
        ass.digest(b)
        novo_processo()
        assert not le(a)[1] and not le(b)[1], 'gravar apagou o que já havia'
        with patch.object(ass, 'LIMITE', 2):
            ass.digest(c)
            novo_processo()
            assert [le(x)[1] for x in (b, c, a)] == [False, False, True], 'sai a entrada mais antiga'
        assert not list(ass.ARQUIVO.parent.glob('.assinaturas.*.tmp'))


def teste_arquivo_removido_nao_responde_da_cache():
    with area() as d:
        f = arquivo(d)
        ass.digest(f)
        f.unlink()
        try:
            ass.digest(f)
        except FileNotFoundError:
            return
        raise AssertionError('arquivo removido respondeu da cache')


def teste_arquivo_que_nao_para_da_erro_e_nao_guarda():
    with area() as d:
        f = arquivo(d, 'muda')
        real, n = hashlib.file_digest, [0]

        def mexe(entrada, nome):
            r = real(entrada, nome)
            n[0] += 1
            f.write_bytes(b'x' * (20 + n[0]))
            return r

        with patch.object(ass.hashlib, 'file_digest', mexe), patch.object(ass.time, 'sleep', lambda _: None):
            try:
                ass.digest(f)
            except ass.ArquivoMudando:
                pass
            else:
                raise AssertionError('devolveu hash de um arquivo que não parou')
        assert n[0] == ass.TENTATIVAS and not ass._novos and not ass.contagem['lidos']


def teste_marca_do_projeto_nao_usa_valor_velho():
    from forja import estado
    with area() as d:
        f = arquivo(d, 'etapa.py', b'valor = 1\n')
        antes, s = estado._assinatura([f]), f.stat()
        novo_processo()
        f.write_bytes(b'valor = 2\n')
        os.utime(f, ns=(s.st_atime_ns, s.st_mtime_ns))
        assert estado._assinatura([f]) != antes


def teste_assinatura_da_etapa_nao_muda_na_conferencia():
    from forja import estado
    with area() as d:
        p = d / 'projeto'
        (p / 'original').mkdir(parents=True)
        (p / 'skin.toml').write_text('etapas = ["01.py"]\n')
        arquivo(p, '01.py', b'# etapa\n')
        fora = estado.da_etapa(p, '01.py')
        with ass.conferencia():
            dentro = estado.da_etapa(p, '01.py')
            with ass.conferencia():
                aninhada = estado.da_etapa(p, '01.py')
        assert fora == dentro == aninhada == estado.da_etapa(p, '01.py'), 'conferir mudou a assinatura da etapa: toda construção pareceria velha'
        with patch.dict(os.environ, {ass.VARIAVEL: '1'}):               # o processo filho de uma conferência herda só a variável
            assert estado.da_etapa(p, '01.py') == fora, 'o filho da conferência vê a etapa como velha'


def teste_copia_antiga_em_controle_nao_e_fonte_da_skin():
    """Guardar a versão de partida em `controle/` mudava a assinatura da skin: a investigação dizia que a versão mudou no meio do caminho."""
    from forja import estado
    with area() as d:
        p = d / 'projeto'
        (p / 'original').mkdir(parents=True)
        (p / 'skin.toml').write_text('etapas = ["01.py"]\n')
        arquivo(p, '01.py', b'# etapa\n')
        antes = estado.marca(p)
        (p / 'controle/partida').mkdir(parents=True)
        arquivo(p / 'controle/partida', '01.py', b'# outra\n')
        assert estado.marca(p) == antes
        arquivo(p, 'comum.py', b'# nova\n')
        assert estado.marca(p) != antes


if __name__ == '__main__':
    testes = [(n, f) for n, f in list(globals().items()) if n.startswith('teste_') and callable(f)]
    passaram = pulados = 0
    for nome, f in testes:
        try:
            f()
            passaram += 1
            print('ok', nome)
        except unittest.SkipTest as e:
            pulados += 1
            print('PULADO', nome, e)
        except Exception as e:
            print('FALHOU', nome, type(e).__name__, str(e)[:300])
    print(f'{passaram}/{len(testes)} passaram, {pulados} pulados')
    sys.exit(passaram + pulados != len(testes))
