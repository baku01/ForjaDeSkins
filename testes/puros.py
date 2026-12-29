"""Execute na raiz com python -m testes.puros. Nenhum substituto do núcleo."""
import os
import sys
import unittest


class PacoteSemNucleo(unittest.TestCase):
    """Pode importar. Só a operação com BIN exige a extensão. Os BINs sintéticos rodam em teste_forja."""
    def test_noutro_lugar(self):
        from forja.empacotar import noutro_lugar
        with self.assertRaisesRegex(SystemExit, 'núcleo Rust não compilado'):
            noutro_lugar(None, 'data/characters/teste/skins/skin1.bin', 0)

    def test_clipe_sem_arquivo(self):
        from forja.empacotar import sem_arquivo
        self.assertEqual(sem_arquivo({}, ()), [])
        with self.assertRaisesRegex(SystemExit, 'núcleo Rust não compilado'):
            sem_arquivo({'data/characters/teste/animations/skin0.bin': b''}, ())


def main():
    os.environ['FORJA_SEM_REDE'] = '1'
    # Bloqueia a importação mesmo em uma máquina que já tem a extensão.
    sys.modules['forja.forja_nucleo'] = None
    from . import teste_recursos, teste_base, teste_cor, teste_forja, teste_audit_medidas, teste_audit_relatorio
    casos = {
        teste_audit_medidas: '''
            normalizador_so_ve_originais_do_treino defasa_constante_fraca_periodica_e_conhecida
            virada_exclui_campeao_e_mantem_constante_no_empate fluir_esgotado serpentear_3m_alvo_4m
        ''',
        teste_audit_relatorio: 'empates',
        teste_base: """
            marcha derivadas ciclo formas_de_velocidade golpe marcha_de_gente
            sola_alta_sem_sola mistura_consigo volume_do_tronco espectro massa
            penetra mistura progresso_para_o_lado_errado locomocao
            altura_nao_muda_com_chapeu altura_nao_depende_do_nome_da_bacia
            altura_nao_muda_com_a_pose delta_theta alinhamento grupos_naturais mola_reconhecida
        """,
        teste_cor: 'ciede2000 espacos_de_cor paleta_e_harmonia regua',
        teste_forja: """
            saia_nao_atravessa_a_perna_e_fecha_o_ciclo pesos_do_pano tentaculo_e_rotacao
            animacao_por_poses mistura_rigida_nao_achata chicote_enrola_e_volta
            entre_quadros_e_novo_pai batida_e_pose_do_golpe
            separar_descruza_os_apendices coluna_de_duas_vertebras_gira_tudo
            serpentear_acerta_o_alvo_sem_esticar qualidade_do_movimento passagens_na_fase
            mando_do_corpo estudo dorso_de_lado esticar dorso_por_quadro arcos
        """,
    }
    provas = unittest.defaultTestLoader.loadTestsFromModule(teste_recursos)
    provas.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(PacoteSemNucleo))
    for modulo, nomes in casos.items():
        for nome in nomes.split():
            prova = getattr(modulo, 'teste_' + nome)
            def executar(f=prova):
                if f in (teste_base.teste_sola_alta_sem_sola, teste_base.teste_locomocao):
                    with teste_recursos.minima():
                        motivo = f()
                else:
                    motivo = f()
                if isinstance(motivo, str):
                    raise AssertionError(f'prova pura não executada: {motivo}')
            provas.addTest(unittest.FunctionTestCase(executar, description=nome))
    return not unittest.TextTestRunner(verbosity=2).run(provas).wasSuccessful()


if __name__ == '__main__':
    sys.exit(main())
