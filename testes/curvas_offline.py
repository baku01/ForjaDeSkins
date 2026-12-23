"""Integração com o snapshot versionado, sem acesso ao cliente ou à rede."""
from unittest.mock import patch

from forja.decisao.local import consultar

if __name__ == '__main__':
    with patch('forja.base.relatorio.Fonte', side_effect=AssertionError('abriu cliente')), \
            patch('urllib.request.urlopen', side_effect=AssertionError('acessou rede')):
        r = consultar(referencia='zed/13', somente_base=True, clipe='Run', lado='esquerdo',
                      fase='apoio_direito', janela='0.35:0.65', curva='atual')
        a = r['atual']
        assert a['estado'] == 'ok' and a['origem'] == 'curvas.sqlite'
        assert a['clipe'] == 'Run_Base' and a['fps'] == 30
        assert 'tornozelo' in a['detector'] and a['janelas'][0]['curva']
        assert r['amostra']['campeoes'] >= 5
        print(a['conteudo'], a['amplitude'], r['amostra']['campeoes'])
