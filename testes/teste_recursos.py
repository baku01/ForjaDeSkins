"""Bases descartáveis para testar a consulta sem cliente, rede nem dados do jogo."""
import os
import sqlite3
import unittest
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from forja import base
from forja.base import banco, comandos
from forja.decisao import referencias, sinais


@contextmanager
def ausente():
    with TemporaryDirectory() as tmp:
        lol = Path(tmp) / 'lol.sqlite'
        curvas = Path(tmp) / 'curvas.sqlite'
        with patch.dict(os.environ, FORJA_SEM_REDE='1'), patch.object(base, 'BANCO', lol), \
                patch.object(comandos, 'BANCO', lol), patch.object(banco, 'BANCO', lol), patch.object(sinais, 'ARQ', curvas):
            yield


def _catalogo(c):
    # Recorte numérico de 16.24, independente da lista manual que a prova verifica.
    grupos = {
        'dois pés': 'minimo vayne',
        'montado ou veículo': 'corki kled nunu rell rumble sejuani',
        'quatro patas ou mais': 'chogath hecarim kogmaw lillia naafiri reksai skarner urgot',
        'voa, desliza ou rasteja': 'anivia aurelionsol belveth cassiopeia janna karthus kassadin kayle lissandra malzahar morgana nami nocturne seraphine smolder sona syndra velkoz vex xerath yuumi zilean',
    }
    banco.gravar(c, 'campeoes', [dict(ch=ch, locomocao=g, papel='campeao', classe='teste', wad=ch)
                                 for g, nomes in grupos.items() for ch in nomes.split()], ['ch'])
    banco.gravar(c, 'medidas', [dict(anm=a, conteudo=a, sola_alta=h, passada=p, pe_por=0) for a, h, p in (
        ('2c14fc125aad37d4', -.34467, 147.09), ('d006ca36f97d026b', -.47849, 330.43),
        ('7acc58276a9706c3', 16.074, None))], ['conteudo'])


@contextmanager
def minima():
    """Um Run inventado e um recorte só para as duas provas de catálogo."""
    with ausente():
        chave = 'run-minimo'
        y = np.zeros((31, len(sinais.CANAIS)), dtype='<f4')
        t = np.linspace(0, 2 * np.pi, len(y))
        for lado, s in [('E', 1), ('D', -1)]:
            y[:, sinais.IDX[f'braco{lado}_frente']] = .2 * s * np.sin(t)
            y[:, sinais.IDX[f'braco{lado}_cotovelo']] = 60 + 12 * s * np.cos(t)
            y[:, sinais.IDX[f'perna{lado}_frente']] = -.4 * s * np.sin(t)
            y[:, sinais.IDX[f'perna{lado}_alto']] = -.8 - .2 * s * np.cos(t)
        with closing(banco.abrir()) as c, c:
            c.executemany('INSERT INTO meta VALUES(?,?)', [('patch', 'teste'), ('versao_do_banco', str(banco.VERSAO))])
            _catalogo(c)
            rig = dict(ch='minimo', skin=0, skl='rig')
            banco.gravar(c, 'skins', [dict(**rig, nome='Teste', raridade='base', grafo='g', escala=1., skn='malha')], ['ch', 'skin'])
            banco.gravar(c, 'clipes', [dict(anm='a', clipe='Run', grafo='g')], ['grafo', 'clipe'])
            banco.gravar(c, 'medidas', [dict(**rig, conteudo=chave, categoria='corre', aditivo=0, n=31, fps=30., s=1.,
                                             quadril_alto=.98, corpo_ok=1, ciclo=1, anm='a')], ['conteudo'])
            banco.gravar(c, 'tempos', [dict(conteudo=chave, **sinais.resumo(y.astype(float), 30., True))], ['conteudo'])
            cols = ('perna braco tronco pescoco ombros quadril_alto base curvado altura massa_tronco massa_cabeca '
                    'massa_braco massa_perna massa_solto massa_arma')
            banco.gravar(c, 'corpos', [dict(**rig, **dict.fromkeys(cols.split(), .25))], ['skl', 'ch', 'skin'])
        with closing(sinais._abrir(True)) as c, c:
            c.execute("INSERT OR REPLACE INTO meta VALUES('patch','teste')")
            c.execute("INSERT INTO curvas VALUES(?,'corre','minimo',0,'rig',31,30,1,?,?)", (chave, sinais.VERSAO, y.tobytes()))
        try:
            yield chave
        finally:
            referencias.quadro.cache_clear()
            referencias._regua.cache_clear()


class Recursos(unittest.TestCase):
    def test_ausente_sem_rede(self):
        with ausente(), patch.object(banco, 'baixar', side_effect=AssertionError):
            self.assertEqual(sinais.disponibilidade()['estado'], 'banco_ausente')
            self.assertIsNone(sinais.por_id('x'))
            with self.assertRaisesRegex(banco.SemBanco, 'base curvas'):
                sinais._abrir()
            self.assertFalse(sinais.ARQ.exists())
            self.assertFalse(banco.BANCO.exists())

    def test_versao_cobertura_e_id(self):
        with minima() as k:
            self.assertEqual(sinais.disponibilidade(True)['cobertura']['compativeis'], 1)
            ciclo, fps, y = sinais.por_id(k)
            self.assertEqual((ciclo, fps, y.shape), (True, 30, (31, 28)))
            self.assertIsNone(sinais.por_id('outro'))
            with closing(sqlite3.connect(sinais.ARQ)) as c, c:
                c.execute('UPDATE curvas SET versao=versao-1')
            self.assertIsNone(sinais.por_id(k))
            self.assertEqual(sinais.disponibilidade()['estado'], 'esquema_antigo')

    def test_esquema_e_recurso_parcial(self):
        with minima():
            sinais.ARQ.unlink()
            self.assertEqual(sinais.disponibilidade()['estado'], 'curvas_ausentes')
            with closing(banco.abrir()) as c, c:
                c.execute('DROP TABLE tempos')
            self.assertEqual(sinais.disponibilidade()['estado'], 'esquema_antigo')

    def test_patch_e_rig(self):
        with minima() as k:
            with closing(sqlite3.connect(sinais.ARQ)) as c, c:
                c.execute("UPDATE meta SET valor='outro' WHERE chave='patch'")
            self.assertEqual(sinais.disponibilidade()['estado'], 'patch_incompativel')
            self.assertIsNone(sinais.por_id(k))
            with closing(sqlite3.connect(sinais.ARQ)) as c, c:
                c.execute("DELETE FROM meta WHERE chave='patch'")
                c.execute("UPDATE curvas SET skl='outro'")
            self.assertTrue(sinais.disponibilidade()['avisos'])
            self.assertEqual(sinais.disponibilidade(True)['estado'], 'bases_incompativeis')
            self.assertIsNone(sinais.por_id(k))

    def test_despacho_e_retomada(self):
        from types import SimpleNamespace
        from contextlib import redirect_stdout
        from io import StringIO
        self.assertIn('curvas', comandos.COMPLETA)
        self.assertNotIn('curvas', comandos.ETAPAS)
        with minima(), redirect_stdout(StringIO()) as saida:
            comandos.base(SimpleNamespace(acao='curvas', completa=False, quem=[], processos=1))
            self.assertIn('Nenhuma animação pendente', saida.getvalue())
