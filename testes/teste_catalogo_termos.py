"""Vocabulário e tradução do catálogo. Os nomes técnicos vêm do banco do patch 16.24, salvo os marcados como sintéticos."""
import unittest
from forja import catalogo_termos as t


def _tem(nome, faceta):
    return faceta in t.facetas(nome, 'esqueleto', {})


def teste_segmentacao():
    for nome, esperado in {'L_WhipA': 'l whip a', 'RightWing': 'right wing', 'VFX_L_Whip_A1': 'vfx l whip a 1', 'LWing': 'l wing',
                           'L_WingFeatherB_1': 'l wing feather b 1', 'Body_WeaponVFX': 'body weapon vfx', 'JetGLow_L': 'jet glow l',
                           'riotRig:MAT_shaco': 'riot rig mat shaco', 'Q_tar~~~~': 'q tar',
                           'Pony_Tail': 'ponytail', 'TailCoat': 'coattail', 'KnockBack': 'knockback', 'DarkStar': 'darkstar',
                           'Idle_Weponglow01': 'idle wepon glow 01', 'Contrails': 'con trails', '': ''}.items():
        assert ' '.join(t.segmentar(nome)) == esperado, (nome, t.segmentar(nome))


def teste_nomes_positivos():
    for faceta, nomes in dict(
            chicote='L_WhipA VFX_L_Whip_A1 Whip_Left VFXWhip L_Spike_Lasher01 Evelynn_Lashers_Mat',
            asa='RightWing L_wing lwing L_Wing_Mid_Feather1 L_Feather1 wings_mid_open Idle_Wingsglow01 L_winghair1 Galio_Skin40_R_CasWing',
            chifre='Horn L_Horn_Root Smolder_Base_Idle_Lvl0Horns', cabelo='Ponytail1 PonyTail R_Pony1 L_HairFront1 Backhair Haircard04 Bangs1 Hair_R_bang1',
            cauda='Tail Main_Tail1 L_TailA1_SKN Horse_Tail_1 Mtails', tecido='Coattail1 L_JacketCoatTail_1 C_JacketTail1 L_Jacket1 L_Tassle1 Loincloth1 TailCoat',
            tentaculo='C_Tentacle1 Tent_A_1 Tent_AE_1 Btlcast_Tent1 RecallTentacleArm_MAT TendrilTarget', espinho='Thorn L_PauldSpike_Inner',
            capa='BackCape1 L_Capearmor Yorick_Base_idle_anime_capefog', armadura='L_Capearmor Form1Armor L_PauldSpike_Inner L_Pauldron1',
            costas='BackCape1 Backpack BagbackFX1 Darius_Skin67_Idle_Backglow01', faixa='L_Bottom_Ribon1 L_armRibbon1 Vfxribbon Headscarves',
            bracos='L_Arm1 arm_tentacle_1 Forearm_Armor', impacto='Aatrox_Base_AA_Crit_Hit_Tar Janna_Skin46_Recall_Enemy_HIt_Trail E_HasHit',
            emissivo='Ashe_Skin08_Z_AntennaGLow E_TentacleGlowHIT', arma='SwordBlade1 Idle_Weponglow01', membro_extra='L_Limb1 Extra_L_Arm1',
            materializacao='Respawn_02', desmaterializacao='Sword_Despawn01 Recall_dematerialize').items():
        for nome in nomes.split():
            assert _tem(nome, faceta), (nome, faceta, t._nominais(nome))


def teste_nomes_que_enganavam():
    for faceta, nomes in dict(
            asa='Swing AttackSwing Akshan_Base_E_SwingDust_CW Emote_Death_Flowing_Water Head_Feather_C_1 Hat_Feather1',
            cauda='L_Shadow_Body_Detail_2_SKN Target_Detailed Ponytail1 Pony_Tail JacketTail Coattail1 TailCoat Contrail',
            chifre='Thorn Thorns', cabelo='Recall_Chair_Glow Q_Flashbang_Mis Finale_BangHit',
            chicote='Flash_Splash Eye_Lash L_Lasher_Fur01', costas='E_Knockback_Tar KnockBack Joke_Background Taunt_SpinEnd P_Backstab_Timer',
            cabeca='Indicator_Overhead P_headshot_tar R_Trail_ahead Headlight1', cristalino='PrestigeMechaGaren_Body_MAT Talon_base_e_EDGEMESH_unique_1',
            emissivo='AlphaStrikeMissileBegin_audio R_FakeMissiles_GroundHits', armadura='Charm', bracos='Armor Harmony',
            membro_extra='ExtraArmor', flutuante='infernum_swapTo_orbitum', materializacao='Sword_Despawn Recall_dematerialize',
            tentaculo='Content Vent1 Tent_Cloth', organico='Divine', tecido='Probe Headdress', impacto='White').items():
        for nome in nomes.split():
            assert not _tem(nome, faceta), (nome, faceta, t._nominais(nome))
    assert t._nominais('Thorn') == {'espinho'}


def teste_osso_e_submalhas():
    # O nome da submalha acrescenta, nunca apaga a faceta do osso.
    assert {'cauda', 'cabelo'} <= t.facetas('Tail1 Hair_Mat', 'esqueleto', {})
    assert 'chicote' in t.facetas('L_Spike_Lasher01 Evelynn_Lashers_Mask_Mat', 'esqueleto', {})
    # O pelo preso à malha do chicote não vira chicote por causa dela.
    assert 'chicote' not in t.facetas('L_Lasher_Fur01 Evelynn_Lashers_Mat', 'esqueleto', {})


def teste_api_anterior():
    assert t.termos('tentáculos nas costas') == {'tentaculo', 'costas'}
    assert t.termos('Follow Through') == {'follow_through'}
    assert t.termos('partículas') == {'vfx'} and t.termos('L_WhipA xyz') == {'l_whipa', 'xyz'}
    assert 'ondulacao' not in t.facetas('X', 'esqueleto', dict(onda=1, atraso_gomo_ms=-10))
    assert {'ondulacao', 'esqueleto'} <= t.facetas('X', 'esqueleto', dict(onda=1, atraso_gomo_ms=12))
    palavras = [x for l in t.GRUPOS.splitlines() for x in l.split()]
    assert len(palavras) == len(set(palavras))


def _confere(texto, filtros=None, avisos=None, **esperado):
    r = t.traduzir(texto, **filtros or {})
    base = dict(termos=[], localizacao=[], implementacao=[], comportamento=[], excluir=[], acao=None, nao_resolvidos=[])
    assert set(r) == {*base, 'avisos'}
    assert {k: v for k, v in r.items() if k != 'avisos'} == base | esperado, (texto, filtros, r)
    if avisos is None:
        assert not r['avisos'], (texto, r['avisos'])
    else:
        assert any(avisos in x for x in r['avisos']), (texto, r['avisos'])


def teste_frases():
    tent = dict(termos=['tentaculo'])
    _confere('tentáculos nas costas durante a corrida', **tent, localizacao=['costas'], acao='run')
    _confere('tentáculos nos braços', **tent, localizacao=['bracos'])
    _confere('apêndices dorsais articulados', termos=['apendice'], localizacao=['costas'], implementacao=['esqueleto'])
    _confere('apêndices com movimento orgânico', termos=['apendice'], comportamento=['movimento_organico'])
    _confere('tentáculos visíveis durante a habilidade, sem VFX', **tent, comportamento=['visivel'], excluir=['vfx'], acao='spell')
    _confere('tentacles on the back during run without vfx', **tent, localizacao=['costas'], excluir=['vfx'], acao='run')
    _confere('squash and stretch queda', comportamento=['squash_stretch', 'queda'])
    _confere('', )


def teste_organico():
    # Aparência é faceta da peça. Movimento é comportamento.
    for frase in ('tentáculos orgânicos', 'tentáculos de aparência orgânica', 'tentáculos de forma orgânica'):
        _confere(frase, termos=['tentaculo', 'organico'])
    _confere('tentáculos que se movem de forma orgânica', termos=['tentaculo'], comportamento=['movimento_organico'])
    _confere('tentáculos orgânicos com movimento orgânico', termos=['tentaculo', 'organico'], comportamento=['movimento_organico'])
    _confere('tentáculos', dict(comportamento='orgânico'), termos=['tentaculo'], comportamento=['movimento_organico'])
    _confere('movimento não orgânico', excluir=['movimento_organico'])


def teste_acoes():
    for frase, acao in {'ultimate': 'spell4', 'habilidade R': 'spell4', 'habilidade E': 'spell3', 'spell 4': 'spell4', 'spell2': 'spell2',
                        'ataque básico': 'attack', 'parados': 'idle', 'magia e ultimate': 'spell4'}.items():
        _confere(frase, acao=acao)
    _confere('asas na habilidade e corrida', termos=['asa'], acao='spell', avisos='conflito de ação')
    _confere('asas na corrida', dict(acao='attack'), termos=['asa'], acao='attack', avisos="ignorada 'run'")
    _confere('asas na magia', dict(acao='spell4'), termos=['asa'], acao='spell4')
    for acao in ('attack1', 'spell3_a', 'Spell4_Dash', 'virada'):
        _confere('asas', dict(acao=acao), termos=['asa'], acao=acao)
    _confere('asas', dict(acao='corrida'), termos=['asa'], acao='run')


def teste_exclusoes():
    _confere('cauda sem VFX nem malha nas costas', termos=['cauda'], localizacao=['costas'], excluir=['vfx', 'malha'], avisos='também excluído')
    _confere('sem VFX e articulados', implementacao=['esqueleto'], excluir=['vfx'])
    _confere('cauda sem ossos e com VFX', termos=['cauda'], implementacao=['vfx'], excluir=['esqueleto'])
    _confere('cauda sem VFX, malha', termos=['cauda'], implementacao=['malha'], excluir=['vfx'], avisos='vírgula')
    _confere('cauda sem excesso de VFX', termos=['cauda'], excluir=['vfx'], nao_resolvidos=['excesso'], avisos='não aplicada')
    _confere('sem xyz e VFX', excluir=['vfx'], nao_resolvidos=['xyz'], avisos='não aplicada')
    _confere('tentáculos ocultos', termos=['tentaculo'], excluir=['visivel'])
    _confere('cauda sem ficar escondida', termos=['cauda'], comportamento=['visivel'])
    _confere('cauda sem', termos=['cauda'], avisos='sem objeto')
    _confere('cauda', dict(excluir='recall,invocacoes'), termos=['cauda'], excluir=['recall', 'invocacoes'], avisos='investigação')


def teste_conflitos():
    _confere('cauda', dict(excluir='cauda'), termos=['cauda'], excluir=['cauda'], avisos='pedido e excluído')
    _confere('cauda na corrida', dict(excluir='corrida'), termos=['cauda'], acao='run', excluir=['run'], avisos='pedido e excluído')
    _confere('chicotes nas costas e nos braços', termos=['chicote'], localizacao=['costas', 'bracos'], avisos='conflito de localizacao')
    _confere('cauda', dict(implementacao='ossos vfx'), termos=['cauda'], implementacao=['esqueleto', 'vfx'], avisos='conflito de implementacao')
    _confere('cauda', dict(localizacao='corrida'), termos=['cauda'], acao='run', avisos='lido como acao')
    _confere('tentáculos na cauda', termos=['tentaculo', 'cauda'], avisos='não é localização')


def teste_desconhecidos_e_parcial():
    _confere('tentáculos helicoidais', termos=['tentaculo'], nao_resolvidos=['helicoidais'])
    _confere('tentáculos em movimento', termos=['tentaculo'], nao_resolvidos=['movimento'])
    _confere('AttackSwing', nao_resolvidos=['attackswing'])
    _confere('cauda', dict(localizacao='orelha'), termos=['cauda'], nao_resolvidos=['orelha'])
    _confere('L_WhipA', termos=['chicote'], avisos='nome técnico')
    parcial = dict(modo='parcial')
    _confere('glow', parcial, termos=['glow'], avisos='fragmento literal')
    _confere('tentáculo L_WhipA', parcial, termos=['tentaculo', 'l_whipa'], avisos='fragmento literal')
    _confere('tentáculo sem xyz ab', parcial, termos=['tentaculo'], nao_resolvidos=['xyz', 'ab'], avisos='não aplicada')
    try:
        t.traduzir('cauda', modo='outra')
    except ValueError:
        pass
    else:
        raise AssertionError('modo desconhecido aceito')


if __name__ == '__main__':
    casos = unittest.TestSuite(unittest.FunctionTestCase(f) for nome, f in sorted(globals().items()) if nome.startswith('teste_'))
    raise SystemExit(not unittest.TextTestRunner().run(casos).wasSuccessful())
