"""Respostas do visor em JSON, guardadas na memória, com uma conta só por pedido e duas filas: a das cenas desenhadas e a do que é leve. Não sabe de HTTP nem do que calcula."""
import json
import math
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, TimeoutError as Demorou


def limpo(x):
    if isinstance(x, dict):
        return {str(k): limpo(v) for k, v in x.items()}
    if hasattr(x, 'tolist'):
        x = x.tolist()
    if isinstance(x, (list, tuple)):
        return [limpo(v) for v in x]
    return None if isinstance(x, float) and not math.isfinite(x) else x


def _de_matriz(x):
    if hasattr(x, 'tolist'):
        return x.tolist()
    raise TypeError(type(x).__name__)


def em_json(x):
    """Quase nada precisa de limpeza, e limpar número a número levava meio segundo num clipe longo: só o que o codificador recusa, como NaN, passa por `limpo`."""
    como = dict(ensure_ascii=False, allow_nan=False, separators=(',', ':'))
    try:
        return json.dumps(x, default=_de_matriz, **como).encode()
    except (TypeError, ValueError):
        return json.dumps(limpo(x), **como).encode()


class Ocupada(Exception):
    """A fila daquele tipo de conta está cheia."""


class Demorada(Exception):
    """A espera acabou antes da conta, que segue e fica guardada."""


class Memoria:
    """Respostas prontas, as usadas por último, até `teto` bytes. Dois pedidos iguais ao mesmo tempo fazem uma conta só. Erro não se guarda."""

    def __init__(self, teto=64_000_000, juntos=2, fila=32, espera=120.):
        self.teto, self.fila, self.espera = teto, fila, espera
        self.prontas, self.andando, self.bytes, self.trava = OrderedDict(), {}, 0, threading.Lock()
        self.equipe = ThreadPoolExecutor(juntos, thread_name_prefix='visor')
        self.leves = ThreadPoolExecutor(juntos, thread_name_prefix='visor-leve')

    def fechar(self):
        for x in (self.equipe, self.leves):
            x.shutdown(wait=False, cancel_futures=True)

    def pegar(self, chave, conta, leve=False):
        """`leve`: conta de um segundo ou dois, que não espera atrás das cenas desenhadas nem ocupa a fila delas."""
        with self.trava:
            if chave in self.prontas:
                self.prontas.move_to_end(chave)
                return self.prontas[chave]
            f, _ = self.andando.get(chave, (None, leve))
            if f is None:
                if sum(x == leve for _, x in self.andando.values()) >= self.fila:
                    raise Ocupada('muitas cenas na fila. Espere as que estão carregando')
                f = (self.leves if leve else self.equipe).submit(self._fazer, chave, conta)
                self.andando[chave] = f, leve
        try:
            return f.result(self.espera)
        except Demorou:
            raise Demorada('ainda calculando. Peça de novo em instantes') from None

    def _fazer(self, chave, conta):
        try:
            dado = em_json(conta())
            with self.trava:
                if len(dado) <= self.teto:
                    self.prontas[chave] = dado
                    self.bytes += len(dado)
                while self.bytes > self.teto:
                    self.bytes -= len(self.prontas.popitem(last=False)[1])
            return dado
        finally:
            with self.trava:
                self.andando.pop(chave, None)
