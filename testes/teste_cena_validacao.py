"""Queda com efeito no mesmo relógio, num projeto sintético mínimo: sem cliente, Blender nem projeto real."""
import contextlib
import io
import json
import struct
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forja import formatos as fm, grafo, vfx                                      # noqa: E402
from forja.esqueleto import base_jogo, mover, para_jogo                           # noqa: E402
from forja.projeto import Projeto                                                 # noqa: E402

FPS, H = 30, fm.H
CHAO_OSSO = 'Buffbone_Glb_Ground_Loc'
# altura da bacia: cai do quadro 0 ao 6, afunda no 8 e assenta no 13. O pé toca no 6.
BACIA = np.interp(np.arange(24), [0, 2, 6, 8, 13, 23], [2.2, 2.1, .9, .6, .9, .9])
PE = np.interp(np.arange(24), [0, 2, 6, 23], [1.3, 1.2, 0, 0])


def _caixa(c, r):
    s = np.array([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float)
    f = np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)])
    return s * r + c, f


def _tex(p, rgba):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(struct.pack('<4sHH4B', b'TEX\0', 16, 16, 0, 20, 0, 0) + bytes([rgba[2], rgba[1], rgba[0], rgba[3]]) * 256)


def _bin(entradas):
    b = object.__new__(fm.Bin)
    b.versao, b.links, b.cauda, b.entradas = 3, [], b'', entradas
    return b


def _clipe(anm='anim/t_b_queda.anm', tick=None, filhos=()):
    C = fm.nu.Campo
    if filhos:
        return C(0, 130, [C(H('mClipNameList'), 128, [H(x) for x in filhos], item=17)], H('ParallelClipData'))
    d = [C(H('mAnimationResourceData'), 131, [C(H('mAnimationFilePath'), 16, anm)], H('AnimationResourceData'))]
    return C(0, 130, d + ([C(H('mTickDuration'), 10, tick)] if tick else []), H('AtomicClipData'))


def projeto(pasta, eventos=(('Queda', 'Impacto', CHAO_OSSO, 6),), clipes=None, bacia=BACIA, pe=PE, emissores=None, parado=None):
    """eventos: (clipe, chave do efeito, osso, quadro). O efeito Impacto acende no evento e dura 0,2 s."""
    p = Path(pasta)
    d = p / 'original'
    (d / 'anim').mkdir(parents=True)
    (p / 'skin.toml').write_text('campeao="teste"\nsintetico=true\nligados=[]\n[modelo.principal]\nskl="c.skl"\nskn="c.skn"\nbin="s.bin"\nbin_anim="a.bin"\n'
                                 'animacoes="anim"\n[modelo.principal.texturas]\n"*"="pele.tex"\n')
    h, i = fm.nu.elf('Root'), [0., 0., 0., 1., 1., 1., 0., 0., 0., 1.]
    raiz = struct.pack('<IIIHH7I', 181, 0x22FD4FC3, 0, 0, 1, 1, 64, 164, 172, 176, 176, 176)
    (d / 'c.skl').write_bytes(raiz.ljust(64, b'\0') + struct.pack('<HhhHIf20fI', 0, 0, -1, 0, h, 1., *i, *i, 16) + struct.pack('<IIHxx', 0, h, 0) + b'Root\0')
    ossos = [('Pelvis', 0, (0, 0, .9)), ('Head', 1, (0, 0, 1.7)), ('L_Foot', 0, (.15, 0, .05)), ('R_Foot', 0, (-.15, 0, .05)), (CHAO_OSSO, 0, (0, 0, 0))]
    sk = fm.acrescentar_ossos(d / 'c.skl', d / 'c.skl', [(n, j, base_jogo(mover(np.array(x)))) for n, j, x in ossos])
    V, F, B = [], [], []
    for osso, c, r in ((1, (0, 0, 1.1), (.25, .15, .35)), (2, (0, 0, 1.7), (.14, .14, .16)), (3, (.15, 0, .05), (.07, .14, .05)), (4, (-.15, 0, .05), (.07, .14, .05))):
        x, f = _caixa(np.array(c), r)
        F.append(f + 8 * len(V)); V.append(x); B += [osso] * 8
    V, F = np.concatenate(V), np.concatenate(F)
    v = np.zeros(len(V), fm.VERTICE[52])
    v['p'], v['uv'], v['b'][:, 0], v['w'][:, 0] = para_jogo(V), .5, B, 1
    fm.gravar_skn(d / 'c.skn', [('corpo', 0, len(v), 0, F.size)], F[:, ::-1].ravel(), v)
    T, R, S = (np.tile(a, (len(bacia), 1, 1)) for a in sk.locais())
    T[:, 1, 1] = np.asarray(bacia) * 100                                          # no jogo o alto é Y
    T[:, 3:5, 1] = np.asarray(pe)[:, None] * 100 + 5
    fm.gravar_anm(d / 'anim/t_b_queda.anm', T, R, S, sk, FPS)
    if parado:                                                                    # altura da bacia no idle1
        T[:, 1, 1] = parado * 100
        fm.gravar_anm(d / 'anim/t_b_idle1.anm', T[:4], R[:4], S[:4], sk, FPS)
    _tex(d / 'pele.tex', (120, 90, 150, 255)); _tex(d / 'luz.tex', (255, 210, 90, 255))
    C = fm.nu.Campo
    skin = _bin([fm.Entrada(1, H('ResourceResolver'), [C(H('resourceMap'), 134, [], chave=17, item=132)])])
    e = emissores or [vfx.emissor('brilho', 'luz.tex', vida=.2, tam=70., pos=(0, 40, 0), soma=True, cor=[(0, (.2, .2, .2, 1)), (.5, (1, 1, 1, 1)), (1, (0, 0, 0, 0))])]
    vfx.chave(skin, 'Impacto', vfx.criar(skin, 'T_Impacto', e, 'p'))
    fm.gravar_bin(d / 's.bin', skin)
    anim = _bin([fm.Entrada(2, H('animationGraphData'), [C(H('mClipDataMap'), 134, [(H(k), c) for k, c in (clipes or {'Queda': _clipe()}).items()], chave=17, item=130)])])
    for i, x in enumerate(eventos):
        assert grafo.soltar_efeito(anim, *x, nome=f'evento_{i}') == 1               # nome repetido trocaria o anterior
    fm.gravar_bin(d / 'a.bin', anim)
    (d / 'conteudo_do_wad.csv').write_text('hash,caminho\n')
    return Projeto(p)


@contextlib.contextmanager
def cena(*a, **k):
    """Projeto temporário e `analisar` já com a saída dentro dele."""
    from forja import cena_validacao as cv
    with tempfile.TemporaryDirectory() as t, contextlib.redirect_stderr(io.StringIO()):
        p = projeto(Path(t) / 'x', *a, **k)
        yield p, lambda clipe='queda', **o: cv.analisar(p, clipe, saida=Path(t) / 'saida/prancha.png', **o)


def pendente(r, trecho):
    assert r['ok'] is False and r['situacao'] == 'inconclusivo' and any(trecho in x for x in r['pendencias']), (trecho, r['pendencias'])


def brilho(**k):
    return [vfx.emissor('brilho', 'luz.tex', **dict(dict(vida=.2, tam=70., pos=(0, 40, 0), soma=True), **k))]


def teste_corpo_e_efeito_no_mesmo_relogio():
    with cena() as (p, ver):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            r = ver()
        assert r['ok'] is True and not r['pendencias'] and saida.getvalue() == '', r['pendencias']
        assert {k: x['quadro'] for k, x in r['corpo']['marcos'].items()} == dict(contato=6, compressao=8, recuperacao=13)
        e, = r['efeitos']
        assert (e['inicio'], e['pico'], e['fim']) == (6, 9, 11) and e['contra_contato_ms'] == dict(inicio=0, pico=100, fim=166.7)
        assert e['ancora'] == CHAO_OSSO and e['fonte'] == 'grafo_original' and r['cliente'] and r['material']['simulado'] is False
        assert r['sequencia'] == dict(de=0, ate=15, passo=1, mostra_fim_do_clipe=False) and r['camera']['fixa']
        assert [x.name for x in Path(r['imagem']).parent.iterdir()] == ['prancha.png']         # só a prancha, nenhum quadro solto
        assert json.loads(json.dumps(r, allow_nan=False)) == r
        c = {(x['quadro'], x['fundo']): x for x in r['contraste']}
        assert {f for _, f in c} == {'bilgewater', 'rift', 'aram'} and {q for q, _ in c} == {6, 8, 9, 13}
        assert c[9, 'rift']['efeito']['dL'] > 40 and c[13, 'rift']['efeito'] is None            # aceso no pico, apagado depois
        assert c[13, 'rift']['corpo_sem_efeito'] == c[13, 'rift']['corpo_com_efeito']
        assert c[13, 'bilgewater']['corpo_sem_efeito']['dL'] > c[13, 'aram']['corpo_sem_efeito']['dL'] + 10
        assert len({json.dumps(x) for x in r['textura'].values()}) == 1                         # a textura não muda com chão nem efeito


def teste_origem_do_disparo():
    with cena() as (p, ver):
        a = fm.ler_bin(p.orig('a.bin'))
        grafo.soltar_efeito(a, 'Queda', 'Impacto', 'Pelvis', 8, nome='da_skin')
        fm.gravar_bin(p.saida('a.bin'), a)
        r = ver()
        assert {(e['disparo']['quadro'], e['fonte']) for e in r['efeitos']} == {(6, 'grafo_original'), (8, 'grafo_da_skin')} and r['ok']
        assert [e['fonte'] for e in ver(original=True)['efeitos']] == ['grafo_original']
        r = ver(mais=['T_Impacto@7:Pelvis'])
        assert [e['fonte'] for e in r['efeitos']].count('manual') == 1
        pendente(r, 'Aparece duas vezes')
    with cena(eventos=()) as (p, ver):
        r = ver(mais=['T_Impacto@6:' + CHAO_OSSO])                                               # solto por código: mede, e o disparo fica para o jogo
        assert r['ok'] and r['efeitos'][0]['fonte'] == 'manual' and any('posto à mão' in x for x in r['cliente'])
        pendente(ver(mais=['T_Impacto@40:Pelvis']), 'depois do fim do clipe')


def teste_perda_e_deslocamento_no_contato():
    for q in (0, 18):
        with cena() as (p, ver):
            a = fm.ler_bin(p.orig('a.bin'))
            grafo.soltar_efeito(a, 'Queda', 'Impacto', CHAO_OSSO, q, nome='evento_0')
            fm.gravar_bin(p.saida('a.bin'), a)
            r = ver()
            pendente(r, 'evento original ausente')
            pendente(r, 'contato estimado em q6')
            assert r['eventos']['ausentes'][0]['quadro'] == 6 and r['eventos']['atuais'][0]['quadro'] == q
    with cena((('Queda','Impacto',CHAO_OSSO,6), ('Queda','Impacto',CHAO_OSSO,8))) as (p,ver):
        a = fm.ler_bin(p.orig('a.bin'))
        grafo.soltar_efeito(a, 'Queda', 'Impacto', CHAO_OSSO, 8, nome='evento_0')
        fm.gravar_bin(p.saida('a.bin'), a)
        pendente(ver(mais=['T_Impacto@6:Pelvis']), 'evento original ausente')


def teste_variantes_do_grafo():
    clipes = {'Queda': _clipe(), 'Queda2': _clipe(), 'Pai': _clipe(filhos=['Queda2'])}
    with cena((('Pai', 'Impacto', CHAO_OSSO, 6),), clipes) as (p, ver):
        r = ver()
        e, = r['efeitos']
        assert r['ok'] and [x['herdado_do_pai'] for x in e['variantes']] == [True] and len(e['fora_das_variantes']) == 1
        assert any('1 de 2 variantes' in x for x in r['cliente'])
    with cena(clipes={'Queda': _clipe(tick=1 / 60), 'Queda2': _clipe()}) as (p, ver):
        pendente(ver(), 'ritmos diferentes (30, 60)')


def teste_sem_evidencia_e_inconclusivo():
    with cena(eventos=()) as (p, ver):
        pendente(ver(), 'nenhum efeito para medir')
        pendente(ver(mais=['Nada@6:Root']), 'efeito não encontrado')
        pendente(ver(mais=['T_Impacto@6:Osso']), 'osso não encontrado')
        pendente(ver(mais=['T_Impacto@x']), 'use efeito@quadro')
        r = ver('nao_existe')
        pendente(r, 'não pôde ser lida')
        assert r['imagem'] == ''
    with cena((('Queda', 'Impacto', CHAO_OSSO, 6), ('Queda', 'SemSistema', CHAO_OSSO, 5), ('Queda', 'Impacto', 'OssoAusente', 7))) as (p, ver):
        r = ver()
        pendente(r, 'não leva a nenhum efeito')
        pendente(r, 'não existe no esqueleto')
    with cena(emissores=brilho(tinta=(0, 0, 0, 0))) as (p, ver):
        r = ver()
        pendente(r, 'não aparece na cena')
        assert r['efeitos'][0]['inicio'] is None
    with cena(emissores=brilho(vida=9.)) as (p, ver):
        r = ver()
        pendente(r, 'Fim não medido')
        assert r['efeitos'][0]['fim'] is None
    with cena(emissores=brilho(taxa=20.)) as (p, ver):                                          # laço: não inventa fim, não fecha a medida
        r = ver()
        pendente(r, 'laço, fim não medido')
        assert r['efeitos'][0]['laco'] and r['efeitos'][0]['fim'] is None and any('laço' in x for x in r['cliente'])


def teste_queda_sem_marco_nao_inventa():
    n = np.arange(24)
    with cena(bacia=np.full(24, .9), pe=np.zeros(24)) as (p, ver):
        r = ver()
        pendente(r, 'queda não detectada')
        assert not r['corpo']['marcos'] and r['efeitos'][0]['pico'] == 9 and Path(r['imagem']).is_file()
    with cena(pe=np.zeros(24)) as (p, ver):
        r = ver()
        pendente(r, 'nunca sai do chão')
        assert 'contato' not in r['corpo']['marcos'] and 'contra_contato_ms' not in r['efeitos'][0]
    with cena(bacia=np.interp(n, [0, 2, 6, 23], [2.2, 2.1, .9, .9])) as (p, ver):
        pendente(ver(), 'sem compressão medível')
    with cena(bacia=np.interp(n, [0, 2, 6, 8, 23], [2.2, 2.1, .9, .4, .9])) as (p, ver):
        pendente(ver(), 'recuperação não termina no clipe')


def teste_volta_parcial_vai_ate_o_fim_do_clipe():
    """36 quadros, fundo no 6 e a bacia ainda subindo no último: a prancha parava no 8 ou no fim do efeito."""
    n, pe = np.arange(36), np.interp(np.arange(36), [0, 1, 4], [1., .9, 0])
    sobe = lambda *z: np.interp(n, [0, 1, 6, 35], [2., 1.9, *z])
    for z in ((.5, 1.4), (.6, .7)):                                                              # a segunda é lenta: cabia na folga e passava por assentada
        for q in (2, 16):
            with cena((('Queda', 'Impacto', CHAO_OSSO, q),), bacia=sobe(*z), pe=pe, parado=1.5) as (p, ver):
                r = ver()
                pendente(r, 'recuperação não termina no clipe')
                v = r['corpo']['retorno']
                assert r['sequencia'] == dict(de=0, ate=35, passo=1, mostra_fim_do_clipe=True) and 'recuperacao' not in r['corpo']['marcos']
                assert v['estado'] == 'parcial' and (v['quadro_fundo'], v['ultimo_quadro']) == (6, 35) and v['tendencia_media']['pct_s'] > 3 and not v['estabilidade_local']['parada']
                assert abs(v['subiu_pct'] - (z[1] - z[0]) / 1.7 * 100) < .1 and abs(v['residual_para_idle1_pct'] - (1.5 - z[1]) / 1.7 * 100) < .1
                assert ['ultimo quadro'] in [x['pose'] for x in r['contraste'] if x['quadro'] == 35]
    with cena(parado=.9) as (p, ver):
        r = ver()
        v = r['corpo']['retorno']
        assert r['ok'] and v['estado'] == 'estabilizada' and v['residual_para_idle1_pct'] == 0 and not r['avisos']
    with cena(parado=1.2) as (p, ver):                                                           # parou, mas agachado: estável e com resto
        r = ver()
        assert r['ok'] and r['corpo']['retorno']['estado'] == 'estabilizada' and any('altura do idle1' in x for x in r['avisos'])


def teste_volta_no_limite_da_folga():
    from forja import cena_validacao as cv
    m, med, falta = cv.marcos(np.array([60, 57, 45, 40, 41, 41, 41.]), np.array([8, 8, 1, 0, 0, 0, 0.]), 30.)
    assert m == dict(contato=2) and med['compressao'] == 1 and med['retorno']['estado'] == 'sem_retorno' and 'sem compressão medível' in falta[0]


def teste_estabilidade_local_tendencia_e_retorno():
    """Três perguntas separadas: os últimos passos pararam? qual a média do fim? quanto a bacia voltou?"""
    from forja import cena_validacao as cv
    def volta(z, fps=30.):
        m, med, falta = cv.marcos(np.array(z, float), np.r_[8, 8, np.zeros(len(z) - 2)], fps)
        r = med['retorno']
        return m, r['estado'], r['estabilidade_local'], r['tendencia_media']['pct_s'], falta
    cai = [60, 57, 45, 40]
    m, estado, local, media, falta = volta(cai + [43] * 6 + [43.9, 43])                          # média zero, mas o último passo cai a 27%/s
    assert estado == 'parcial' and not local['parada'] and local['ultimo_passo_pct_s'] == -27 and media == 0
    assert 'recuperacao' not in m and 'último passo -27.0%/s, média final +0.0%/s' in falta[0]
    m, estado, local, media, falta = volta(cai + [43] * 3)                                       # média alta por causa da subida, já parado
    assert (estado, m['recuperacao'], falta) == ('estabilizada', 4, []) and media == 30
    assert local == dict(parada=True, desde_quadro=4, duracao_ms=66.7, ultimo_passo_pct_s=0)
    m, estado, *_, falta = volta(cai + [43, 43.9] + [43] * 6)                                    # o mesmo tremor, longe do fim, não conta
    assert estado == 'estabilizada' and not falta
    m, estado, *_, falta = volta(cai[:3] + [40] * 90 + [41, 42, 43, 43, 43])                     # a volta só acontece no fim: a mediana a escondia
    assert estado == 'estabilizada' and (m['compressao'], m['recuperacao']) == (3, 94) and not falta
    m, estado, local, _, falta = volta(cai + [44, 45, 43, 41] + [40.2] * 4)                      # voltou e afundou de novo: parada não é recuperação
    assert estado == 'sem_retorno' and local['parada'] and 'recuperacao' not in m and falta
    for fps, passo, espera in ((60., .08, 'parcial'), (60., .03, 'estabilizada')):               # passo miúdo: 4,8%/s ainda sobe, 1,8%/s não se nota
        assert volta(cai + [41.5] + [41.5 + passo * i for i in range(1, 30)], fps)[1] == espera
    n = np.arange(24)
    with cena(bacia=np.interp(n, [0, 2, 6, 8, 21, 23], [2.2, 2.1, .9, .6, .9, .9]), eventos=()) as (p, ver):
        r = ver(mais=['T_Impacto@6:' + CHAO_OSSO])
        assert r['ok'] and r['corpo']['retorno']['estado'] == 'estabilizada' and any('últimos 67 ms' in x for x in r['avisos'])


def teste_efeito_que_pisca():
    from forja import cena_validacao as cv
    assert cv.envelope(np.array([1, 0, 0, 1, 0.]), 0, False) == (0, 0, 3, [[0, 0], [3, 3]])
    assert cv.envelope(np.array([0, 1, 3, 1, 0.]), 5, False) == (6, 7, 8, [[6, 8]])
    assert cv.envelope(np.array([1, 0, 1.]), 0, False)[2:] == (None, [[0, 0], [2, 2]])
    with cena(emissores=brilho(vida=.04) + brilho(vida=.04, espera=.09)) as (p, ver):            # aceso em 6-7 e 9; o fundo da queda, no 8, está apagado
        r = ver()
        assert r['ok'], r['pendencias']
        assert r['efeitos'][0]['aceso'] == [[6, 7], [9, 9]]
        assert all(x['efeito'] is None for x in r['contraste'] if x['quadro'] == 8) and any(x['efeito'] for x in r['contraste'] if x['quadro'] == 6)


def teste_teto_da_sequencia():
    from unittest.mock import patch
    from forja import cena_validacao as cv
    with patch.object(cv, 'TETO', 10):
        with cena((('Queda', 'Impacto', CHAO_OSSO, 18),)) as (p, ver):                           # efeito 18..23, janela 0..9: intervalos disjuntos
            r = ver()
            pendente(r, 'sequência cortada: vai do 0 ao 9')
            assert r['efeitos'][0]['inicio'] == 18 and Path(r['imagem']).is_file()
        with cena(bacia=np.interp(np.arange(24), [0, 2, 6, 8, 23], [2.2, 2.1, .9, .4, .9])) as (p, ver):
            assert ver()['sequencia']['ate'] == 23                                               # sem recuperação o teto não esconde o fim do clipe


def teste_pose_sem_contraste_nao_fecha():
    from unittest.mock import patch
    from forja import cena_validacao as cv
    with cena() as (p, ver):
        a = fm.ler_bin(p.orig('a.bin'))
        with contextlib.redirect_stdout(io.StringIO()):
            assert grafo.mostrar(p, a, 'queda.anm', 12, None, [], ['corpo']) == 1                # corpo some antes de assentar
        fm.gravar_bin(p.saida('a.bin'), a)
        r = ver()
        pendente(r, 'q13 (recuperacao): contorno do corpo sem contraste medível em bilgewater, rift, aram')
        assert len(r['pendencias']) == 1
    real = cv.contraste
    with cena() as (p, ver), patch.object(cv, 'contraste', lambda *a: real(*a) | dict(efeito=None)):
        r = ver()
        pendente(r, 'há efeito aceso, mas sem contraste medível')
        assert not any(x.startswith('q13') for x in r['pendencias'])                             # efeito já apagado não é falta


def teste_so_contraste_sem_queda():
    """queda=False: mede o contraste com efeito nos picos e no último quadro, e não cobra nem inventa aterrissagem."""
    from unittest.mock import patch
    from forja import cena_validacao as cv
    corpo = lambda r: 'contato' in str(r['corpo']) or 'queda' in ' '.join([*r['pendencias'], *r['estimativas'], *r['cliente']])
    dois = (('Queda', 'Impacto', CHAO_OSSO, 6), ('Queda', 'Impacto', 'Pelvis', 12))
    for b, pe in ((np.full(24, .9), np.zeros(24)), (BACIA, PE)):                                 # parado, e num clipe que por acaso cai
        with cena(dois, bacia=b, pe=pe) as (p, ver):
            r = ver(queda=False)
            assert r['ok'] and r['queda'] is False and r['corpo'] == dict(marcos={}) and not corpo(r), r['pendencias']
            assert [(x['quadro'], x['pose']) for x in r['contraste'] if x['fundo'] == 'rift'] == [(9, ['pico e1']), (15, ['pico e2']), (23, ['ultimo quadro'])]
            assert all(x['efeito'] and x['corpo_com_efeito'] for x in r['contraste'] if x['quadro'] < 23) and Path(r['imagem']).is_file()
            assert (r['sequencia']['de'], r['sequencia']['ate']) == (0, 19) and all('contra_contato_ms' not in e for e in r['efeitos'])
            with patch.object(cv, 'TETO', 10):                                                   # a tira cortada não invalida o contraste, medido fora dela
                r = ver(queda=False)
                assert r['ok'] and any('sequência cortada' in x for x in r['avisos'])
            with patch.object(cv.anatomia, 'partes_com_reserva', return_value={}):               # criatura sem bacia reconhecida
                assert ver(queda=False)['ok'] and not ver()['ok']
            r = ver()
            assert r['queda'] is True and r['ok'] is (b is BACIA)                                # o padrão continua exigindo a queda
    with cena(eventos=()) as (p, ver):
        r = ver(queda=False)
        pendente(r, 'nenhum efeito para medir')
        assert {x['quadro'] for x in r['contraste']} == {23} and not corpo(r)
    with cena(emissores=brilho(taxa=20.)) as (p, ver):
        r = ver(queda=False)
        assert r['ok'] and any('laço, fim não medido' in s for s in r['avisos']), r['pendencias']


def teste_escala_e_pedidos_a_mao():
    """A cena usa o skinScale da versão desenhada; nome inteiro não é ambíguo; parâmetro de voo a mais é recusado, não ignorado."""
    from forja import previa_vfx as pv
    C = fm.nu.Campo
    with cena(eventos=()) as (p, ver):
        b = fm.ler_bin(p.orig('s.bin'))
        for x in ('Fogo', 'R_Fogo'):
            vfx.criar(b, x, brilho(), 'p')
        b.entradas.append(fm.Entrada(9, H('SkinCharacterDataProperties'), [C(H('skinMeshProperties'), 131, [C(H('skinScale'), 10, 1.5)], H('SkinMeshDataProperties'))]))
        fm.gravar_bin(p.saida('s.bin'), b)
        novo, riot = pv.Palco(p, 'queda'), pv.Palco(p, 'queda', True)
        assert (novo.k, riot.k) == (150, 100) and np.allclose(novo.osso('Head', 0)[1], 1.5 * riot.osso('Head', 0)[1])
        r = ver(mais=['fogo@6:' + CHAO_OSSO])
        assert r['ok'] and r['efeitos'][0]['efeito'] == 'Fogo', r['pendencias']
        pendente(ver(mais=['ogo@6:Root']), 'serve para 2 efeitos')
        v = pv.Previa(p)
        assert pv.disparos(p, novo, v, ['Fogo@3:Root:1:2:3'])[0][0]['voo'] == [1, 2, 3]
        r, fora = pv.disparos(p, novo, v, ['Fogo@3:Root:1:2:3:4'])
        assert not r and 'use efeito@quadro' in fora[0]


def teste_contraste_com_resposta_conhecida():
    from forja import cena_validacao as cv
    from forja.base import cor
    for L in cv.FUNDOS.values():
        assert abs(cor.lab(cv._tom(L))[0] - L) < .2
    corpo = np.zeros((60, 60), bool)
    corpo[20:40, 20:40] = True
    sem = np.ones((60, 60, 3)) * cv._tom(25.)
    sem[corpo] = cv._tom(45.)
    x = cv.contorno(sem, corpo)
    assert abs(x['dL'] - 20) < .3 and x['recorte_pct'] == 100
    com = sem.copy()
    com[~corpo] = cv._tom(45.)                                                                   # efeito da cor do corpo: o contorno some
    r = cv.contraste(sem, com, corpo)
    assert r['corpo_sem_efeito'] == x and r['corpo_com_efeito'] == dict(dL=0, recorte_pct=0)
    assert abs(r['efeito']['dL'] - 20) < .3 and r['efeito']['cobre_corpo_pct'] == 0
    assert cv.contraste(sem, sem, corpo)['efeito'] is None and cv.contorno(sem, corpo & False) is None


def teste_cena_avisa_o_que_nao_desenha():
    """`./f cena` sumia com efeito pedido errado sem dizer nada."""
    from forja import previa_vfx as pv
    with cena() as (p, _), contextlib.redirect_stdout(io.StringIO()) as s:
        _, _, toca = pv._cena(p, False, SimpleNamespace(clipe='queda:0,6', modelo='principal', mais=['Nada@3:Root'], px=60, largura=620., centro=(0, 90, 60)))
    assert toca == ['T_Impacto@6:' + CHAO_OSSO] and 'Nada@3:Root: efeito não encontrado' in s.getvalue()


if __name__ == '__main__':
    for n, f in [x for x in globals().items() if x[0].startswith('teste_')]:
        f()
        print('ok', n)
