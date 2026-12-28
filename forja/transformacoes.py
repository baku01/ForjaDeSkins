"""Translação, rotação e escala em matriz, e a volta para quaternion xyzw. Só numpy, sem referencial: serve ao jogo e ao interno.

Fica abaixo de `formatos` e de `esqueleto`, que usam as mesmas contas. Quem anima continua a pegá-las em `forja.esqueleto`.
"""
import numpy as np


def unit(a):
    return a / np.maximum(1e-9, np.linalg.norm(a, axis=-1, keepdims=True))


def trs(t, q, s):
    q = np.asarray(q, float)
    x, y, z, w = np.moveaxis(q / np.linalg.norm(q, axis=-1, keepdims=True), -1, 0)
    m = np.zeros((*q.shape[:-1], 4, 4))
    m[..., 0, 0], m[..., 0, 1], m[..., 0, 2] = 1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)
    m[..., 1, 0], m[..., 1, 1], m[..., 1, 2] = 2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)
    m[..., 2, 0], m[..., 2, 1], m[..., 2, 2] = 2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)
    m[..., :3, :3] *= np.asarray(s)[..., None, :]
    m[..., :3, 3] = t
    m[..., 3, 3] = 1
    return m


def quat(m):
    """Rotação 3x3 -> quaternion xyzw, estável em qualquer ângulo."""
    m = np.asarray(m, float)
    a, b, c = m[..., 0, 0], m[..., 1, 1], m[..., 2, 2]
    t = np.stack([a - b - c, b - a - c, c - a - b, a + b + c], -1)
    s = [m[..., 0, 1] + m[..., 1, 0], m[..., 0, 2] + m[..., 2, 0], m[..., 1, 2] + m[..., 2, 1]]
    d = [m[..., 2, 1] - m[..., 1, 2], m[..., 0, 2] - m[..., 2, 0], m[..., 1, 0] - m[..., 0, 1]]
    K = np.stack([np.stack([1 + t[..., 0], s[0], s[1], d[0]], -1), np.stack([s[0], 1 + t[..., 1], s[2], d[1]], -1),
                  np.stack([s[1], s[2], 1 + t[..., 2], d[2]], -1), np.stack([d[0], d[1], d[2], 1 + t[..., 3]], -1)], -2)
    q = np.take_along_axis(K, t.argmax(-1)[..., None, None], -2)[..., 0, :]
    return unit(q)
