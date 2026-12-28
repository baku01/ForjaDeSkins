"""O transporte do visor: atende só esta máquina, responde com os cabeçalhos de segurança e transforma falha em {erro: texto} com o código certo.

Não conhece rota, skin nem pacote: as rotas são de `visor.Pedido`.
"""
import re
import sys
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qsl

from . import visor_cache
from .visor_cache import em_json


class Erro(Exception):
    def __init__(self, codigo, texto):
        super().__init__(texto)
        self.codigo = codigo


class Memoria(visor_cache.Memoria):
    """A de `visor_cache`, com a fila cheia e a demora ditas como erro da página."""

    def pegar(self, chave, conta, leve=False):
        try:
            return super().pegar(chave, conta, leve)
        except visor_cache.Ocupada as x:
            raise Erro(503, str(x)) from None
        except visor_cache.Demorada as x:
            raise Erro(504, str(x)) from None


def parametros(texto, *nomes, talvez=()):
    try:
        L = parse_qsl(texto, keep_blank_values=True, strict_parsing=bool(texto), max_num_fields=8, errors='strict')
    except ValueError:
        raise Erro(400, 'parâmetros ilegíveis') from None
    d = dict(L)
    if len(d) != len(L) or not set(nomes) <= set(d) <= {*nomes, *talvez} or not all(0 < len(v) <= 255 and v.isprintable() for v in d.values()):
        raise Erro(400, 'este endereço pede ' + (', '.join(nomes) or 'nenhum parâmetro') + ', uma vez cada')
    return [d.get(k) for k in (*nomes, *talvez)]


class Transporte(BaseHTTPRequestHandler):
    """Quem herda diz as rotas em `do_GET` e `do_POST`, e chama `_atender` com a função que devolve o corpo em JSON ou (tipo, corpo)."""
    protocol_version, server_version, sys_version, timeout = 'HTTP/1.1', 'visor', '', 30

    def _escoar(self, teto):
        """Lê e joga fora o corpo recusado, até `teto` bytes: fechada no meio do envio, a conexão cai e o navegador não mostra o motivo."""
        n = self.headers.get('Content-Length') or ''
        falta = min(int(n), teto) if re.fullmatch(r'[0-9]{1,18}', n) else 1
        try:
            self.connection.settimeout(1)
            while falta > 0 and (x := self.rfile.read1(1 << 20)):
                falta -= len(x)
        except OSError:
            pass

    def _atender(self, faz):
        try:
            codigo, tipo, corpo = 200, 'application/json', faz()
            if isinstance(corpo, tuple):
                tipo, corpo = corpo
        except Erro as x:
            codigo, tipo, corpo = x.codigo, 'application/json', em_json(dict(erro=str(x)))
        except ValueError as x:                                         # a peça entendeu o pedido e diz por que não dá
            codigo, tipo, corpo = 422, 'application/json', em_json(dict(erro=str(x)))
        except SystemExit as x:                                         # a Forja encerra o comando com a explicação; aqui só o pedido falha
            codigo, tipo, corpo = 500, 'application/json', em_json(dict(erro=str(x.code)))
        except Exception as x:
            print(f'visor: {self.path[:200]}: {type(x).__name__}: {x}', file=sys.stderr)
            codigo, tipo, corpo = 500, 'application/json', em_json(dict(erro=f'{type(x).__name__}: {x}'[:300]))
        self._enviar(codigo, tipo, corpo)

    def send_error(self, code, message=None, explain=None):             # método que não existe ou pedido malformado: também em JSON
        self.close_connection = True
        self._enviar(code, 'application/json', em_json(dict(erro=message or 'pedido recusado')))

    def _enviar(self, codigo, tipo, corpo):
        try:
            self.send_response(codigo)
            for k, v in {'Content-Type': tipo + ('; charset=utf-8' if tipo.startswith('text/') or tipo.endswith('json') else ''), 'Content-Length': len(corpo), 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
                         'Referrer-Policy': 'no-referrer', 'Cross-Origin-Resource-Policy': 'same-origin',
                         'Content-Security-Policy': "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"}.items():
                self.send_header(k, str(v))
            if self.close_connection:
                self.send_header('Connection', 'close')
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(corpo)
        except OSError:                                                 # a página fechou antes: a conta fica na memória
            self.close_connection = True

    def _desta_maquina(self):
        porta = self.server.server_port
        if self.headers.get('Host') not in (f'127.0.0.1:{porta}', f'localhost:{porta}') or self.headers.get('Sec-Fetch-Site') == 'cross-site':
            raise Erro(403, 'o visualizador só atende esta máquina')     # nome de fora apontado para cá não lê nada

    def log_message(self, *a):
        pass
