"""TRS e quaternion num módulo só: as contas, os nomes públicos de `esqueleto` e a ausência de ciclo com `formatos`.

  .venv/bin/python -B -m testes.teste_transformacoes
"""
import ast
import pickle
import subprocess
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from forja import esqueleto, formatos, transformacoes as tf                    # noqa: E402

NOMES = ('trs', 'quat', 'unit')


def _carrega(codigo):
    """Módulos da Forja abertos por um Python novo."""
    fim = '; print(*sorted(m for m in sys.modules if m.startswith("forja")))'
    r = subprocess.run([sys.executable, '-B', '-c', 'import sys; ' + codigo + fim], capture_output=True, text=True, cwd=RAIZ, check=True)
    return r.stdout.split()


def teste_esqueleto_entrega_as_mesmas_funcoes():
    for n in NOMES:
        assert getattr(esqueleto, n) is getattr(tf, n), n
        assert pickle.loads(pickle.dumps(getattr(esqueleto, n))) is getattr(tf, n), n      # o trabalho paralelo as leva por nome


def teste_importacao_leve_e_sem_ciclo():
    assert _carrega('import forja.transformacoes') == ['forja', 'forja.transformacoes']
    assert _carrega('import forja.formatos') == ['forja', 'forja.formatos'], 'a conta só entra quando um osso a pede'
    usa = 'import numpy as np; from forja import formatos as f; f.decompor(np.eye(4)); f.matriz_do_osso(f.Osso("x", -1, 0, np.zeros(10), np.r_[0, 0, 0, 1, 1, 1, 0, 0, 0, 1.]))'
    assert _carrega(usa) == ['forja', 'forja.formatos', 'forja.transformacoes']
    assert _carrega('import forja.esqueleto') == ['forja', 'forja.esqueleto', 'forja.formatos', 'forja.transformacoes']
    de = [x for x in ast.walk(ast.parse(Path(tf.__file__).read_text(encoding='utf8'))) if isinstance(x, (ast.Import, ast.ImportFrom))]
    assert [ast.unparse(x) for x in de] == ['import numpy as np']


def teste_contas_conhecidas():
    s = np.sqrt(.5)
    M = tf.trs([1, 2, 3], [0, 0, 2 * s, 2 * s], [2, 3, 4])                                  # 90° em Z, quaternion sem normalizar
    assert np.allclose(M, [[0, -3, 0, 1], [2, 0, 0, 2], [0, 0, 4, 3], [0, 0, 0, 1]], atol=1e-15)
    q = np.random.default_rng(3).normal(size=(200, 4))
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    volta = tf.quat(tf.trs(np.zeros((200, 3)), q, np.ones((200, 3)))[:, :3, :3])
    assert np.allclose(np.abs((q * volta).sum(1)), 1, atol=1e-12)
    for eixo in range(3):                                                                    # 180°: onde o traço sozinho falha
        R = -np.eye(3)
        R[eixo, eixo] = 1
        assert np.allclose(np.abs(tf.quat(R)), np.r_[np.eye(3)[eixo], 0]), eixo
    assert np.array_equal(tf.unit(np.zeros(3)), np.zeros(3)) and np.allclose(tf.unit([3., 0, 4]), [.6, 0, .8])


def teste_formatos_usa_as_mesmas_contas():
    g = np.random.default_rng(5)
    t, q, e = g.normal(size=3), g.normal(size=4), g.uniform(.5, 2, 3)
    M = tf.trs(t, q, e)
    a, b, c = formatos.decompor(M)
    assert np.array_equal(a, t) and np.allclose(c, e) and np.array_equal(b, tf.quat(M[:3, :3] / c))
    o = formatos.Osso('x', -1, 0, np.zeros(10), np.r_[t, e, q])
    assert np.array_equal(formatos.matriz_do_osso(o), np.linalg.inv(M))


def teste_procedencia_acompanha_a_fonte():
    from forja.base import procedencia as p
    usam = [k for k, (_, m) in p.RESUMOS.items() if '../esqueleto' in m.split()]
    assert usam and all('../transformacoes' in p.RESUMOS[k][1].split() for k in usam)
    assert (Path(p.__file__).parent / '../transformacoes.py').is_file()


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from teste_base import uma
    return sum(uma(n[6:], f).startswith('REPROVADO') for n, f in list(globals().items()) if n.startswith('teste_') and callable(f))


if __name__ == '__main__':
    sys.exit(main())
