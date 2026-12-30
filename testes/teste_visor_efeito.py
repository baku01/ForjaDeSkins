"""Efeitos do projeto local para o visor ao vivo (`visor_efeito`), num projeto sintético e sem o jogo. Rodar: `.venv/bin/python -B -m testes.teste_visor_efeito`."""
import base64
import contextlib
import io
import os
import struct
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from forja import formatos as fm, previa_vfx as pv, vfx, visor_efeito as v
from forja.projeto import Projeto
from testes.teste_deformacoes import animar, humano
from testes.apoio import bin_ligado as _bin, clipe_de as _clipe

H, C = fm.H, fm.nu.Campo
SKIN, ANIM, LIGADO = 'data/characters/a/skins/skin0.bin', 'data/characters/a/animations/skin0.bin', 'data/characters/a/a_multi.bin'
PASTA, LUZ = 'characters/a/skins/base/particles', 'assets/luz.tex'
TOML = f'''titulo = "Prova"
campeao = "a"
wad = "a"
extrair = []
ligados = []
etapas = ["01_malha.py"]
[modelo.principal]
skn = "assets/a/corpo.skn"
skl = "assets/a/corpo.skl"
animacoes = "assets/characters/a/animations"
bin = "{SKIN}"
bin_anim = "{ANIM}"
ocultar = []
[modelo.principal.texturas]
"*" = "assets/pele.tex"
'''


def tex(cor, alfa=255):
    return struct.pack('<4sHH4B', b'TEX\0', 8, 8, 0, 20, 0, 0) + bytes((*cor[::-1], alfa)) * 64


def ligado(cor=(1, .9, .1, 1), **mais):
    """Os sistemas da Riot de faz de conta: todos num BIN ligado, nenhum no principal."""
    b = _bin([])
    solto = dict(vida=.5, tam=60., tinta=cor)
    for nome, k in dict(Poeira=solto, Solto=solto | dict(tinta=(1, .2, .2, 1)), Aura=dict(taxa=5., vida=.5, tam=40., tinta=(.2, .4, 1, 1)), **mais).items():
        vfx.criar(b, nome, [vfx.emissor('brilho', LUZ, **k)], PASTA)
    return b


def principal(links=(ANIM, LIGADO), nomes=('Poeira', 'Solto', 'Aura')):
    ocioso = C(0, 131, [C(H('effectKey'), 17, H('Aura')), C(H('boneName'), 16, 'Spine2')], H('SkinCharacterDataProperties_CharacterIdleEffect'))
    mapa = C(H('resourceMap'), 134, [(H(n), H(f'{PASTA}/{n}'.lower())) for n in nomes], chave=17, item=132)
    return _bin([fm.Entrada(1, H('SkinCharacterDataProperties'), [C(H('skinMeshProperties'), 131, [C(H('skeleton'), 16, 'assets/a/corpo.skl')], H('SkinMeshDataProperties')),
                                                                 C(H('idleParticlesEffects'), 128, [ocioso], item=131)]), fm.Entrada(3, H('ResourceResolver'), [mapa])], links)


@contextlib.contextmanager
def projeto(campeoes=lambda: {}):
    with tempfile.TemporaryDirectory() as t, patch.object(v, 'campeoes', campeoes), patch.dict(v._VISTO, clear=True):
        t = Path(t).resolve()
        E, _ = humano(t)
        p = t / 'skins/prova'
        escreve = lambda rel, d: ((p / rel).parent.mkdir(parents=True, exist_ok=True), (p / rel).write_bytes(d))
        for x in ('skl', 'skn'):
            escreve(f'original/assets/a/corpo.{x}', (t / f'p/original/corpo.{x}').read_bytes())
        for nome in ('Run', 'Idle1'):
            fm.gravar_anm(t / 'x.anm', *E.para_local(animar(E, 21, dict(L_Elbow=((1, 0, 0), np.linspace(0, 60, 21))))), E.sk, 30.)
            escreve(f'original/assets/characters/a/animations/{nome.lower()}.anm', (t / 'x.anm').read_bytes())
        grafo = [_clipe('a', 'Run', 1 / 30, [('Poeira', 'L_Hand', 4)]), _clipe('a', 'Idle1', 1 / 30, [])]
        escreve('original/' + ANIM, _bin([fm.Entrada(2, H('animationGraphData'), [C(H('mClipDataMap'), 134, grafo, chave=17, item=130)])]).bytes())
        escreve('original/' + SKIN, principal().bytes())
        escreve('original/' + LIGADO, ligado().bytes())
        escreve('original/' + LUZ, tex((255, 255, 255)))
        escreve('original/assets/pele.tex', tex((120, 90, 200)))
        escreve('original/conteudo_do_wad.csv', b'hash,bytes,caminho\n')
        escreve('skin.toml', TOML.encode())
        escreve('01_malha.py', b'raise SystemExit("a previa nao roda etapa do projeto")\n')
        yield Projeto(p, leitura=True), escreve, t


def imagens(r):
    assert all(q.startswith('data:image/webp;base64,') for q in r['quadros'])
    return np.stack([np.asarray(Image.open(io.BytesIO(base64.b64decode(q.split(',')[1]))).convert('RGB'), float) for q in r['quadros']]) / 255


def do(P, nome):
    return next(x['id'] for x in v.listar(P) if x['nome'] == nome)


def cai(f, *a):
    try:
        f(*a)
    except ValueError as e:
        return str(e)
    raise AssertionError('devia recusar')


def foto(p):
    return {str(f): (f.stat().st_mtime_ns, f.read_bytes() if f.is_file() else None) for f in p.rglob('*')}


def teste_lista_acha_os_ligados_e_poe_o_mudado_na_frente():
    with projeto() as (P, escreve, _):
        L = v.listar(P)
        assert [x['nome'] for x in L] == ['Aura', 'Poeira', 'Solto'] and all(set(x) == {'id', 'nome', 'arquivos'} for x in L)       # `ligados` vazio no skin.toml não esconde ninguém
        assert all(x['arquivos'] == [LUZ] for x in L) and len({x['id'] for x in L}) == 3 and not any('oeira' in x['id'] or '/' in x['id'] for x in L)
        b = ligado()
        vfx.compor(b, 'Solto', [vfx.emissor('novo', 'assets/minha.tex', vida=.5)])
        escreve('trabalho/pacote/' + LIGADO, b.bytes())
        M = v.listar(P)
        assert M[0]['nome'] == 'Solto' and M[0]['arquivos'] == [LIGADO, 'assets/minha.tex'] and {x['id'] for x in M} == {x['id'] for x in L}
        assert all(LIGADO not in x['arquivos'] for x in M[1:])                             # quem só estava no mesmo BIN não mudou


def teste_sistema_criado_no_principal_e_textura_trocada():
    with projeto() as (P, escreve, _):
        b = principal()
        vfx.chave(b, 'Meu', vfx.criar(b, 'Meu', [vfx.emissor('x', LUZ, vida=.4, tam=80.)], PASTA))
        escreve('trabalho/pacote/' + SKIN, b.bytes())
        x = v.listar(P)[0]
        assert x['nome'] == 'Meu' and x['arquivos'] == [SKIN, LUZ] and v.renderizar(P, x['id'])['quadros']
        escreve('trabalho/pacote/' + LUZ, tex((0, 255, 0)))
        verde = imagens(v.renderizar(P, x['id']))
        assert (verde[1:3, ..., 1] - verde[1:3, ..., 0]).max() > .5                         # a textura do pacote vale, não a original


def teste_textura_que_so_tem_o_hash_por_nome_aparece():
    """O pacote guarda pelo hash o arquivo cujo nome ninguém sabia. O míssil do Q do simbionte tinha 7 emissores assim, e a prévia saía vazia."""
    from forja.formatos import hash_caminho
    with projeto() as (P, escreve, _):
        minha, b = 'assets/minha/faisca.tex', principal()
        vfx.chave(b, 'Meu', vfx.criar(b, 'Meu', [vfx.emissor('x', minha, vida=.4, tam=80.)], PASTA))
        escreve('trabalho/pacote/' + SKIN, b.bytes())
        assert any('fora da prévia' in a for a in v.renderizar(P, do(P, 'Meu'))['avisos']), 'sem a textura, o emissor fica de fora e isso é dito'
        escreve(f'trabalho/pacote/{hash_caminho(minha):016x}.tex', tex((0, 255, 0)))
        r = v.renderizar(P, do(P, 'Meu'))
        verde = imagens(r)
        assert not any('fora da prévia' in a for a in r['avisos']) and (verde[1:3, ..., 1] - verde[1:3, ..., 0]).max() > .5, r['avisos']


def teste_o_editado_por_ultimo_vence_na_mesma_gravacao():
    """Cada etapa regrava o BIN inteiro. A ordem sai de qual efeito mudou, não da hora do arquivo."""
    with projeto() as (P, escreve, t):
        arq = P.pacote / LIGADO
        escreve('trabalho/pacote/' + LIGADO, ligado(Aura2=dict(vida=.5), cor=(0, 1, 0, 1)).bytes())
        os.utime(arq, ns=(10**18, 10**18))
        assert {x['nome'] for x in v.listar(P)[:2]} == {'Aura2', 'Poeira'}
        escreve('trabalho/pacote/' + LIGADO, ligado(Aura2=dict(vida=.7), cor=(0, 1, 0, 1)).bytes())
        os.utime(arq, ns=(2 * 10**18, 2 * 10**18))
        assert [x['nome'] for x in v.listar(P)[:2]] == ['Aura2', 'Poeira']
        escreve('trabalho/pacote/' + LIGADO, ligado(Aura2=dict(vida=.7), cor=(0, .5, 0, 1)).bytes())
        os.utime(arq, ns=(3 * 10**18, 3 * 10**18))
        assert [x['nome'] for x in v.listar(P)[:2]] == ['Poeira', 'Aura2']


def teste_preso_ao_osso_do_clipe_ou_isolado():
    with projeto() as (P, _, _):
        r = v.renderizar(P, do(P, 'Poeira'))
        assert set(r) == {'quadros', 'fps', 'avisos'} and v.QUADROS[0] <= len(r['quadros']) <= v.QUADROS[1] and abs(len(r['quadros']) / r['fps'] - .5) < .01, (len(r['quadros']), r['fps'])
        assert 'aproximada' in r['avisos'][0] and any('clipe run' in a and 'L_Hand' in a and 'quadro 4' in a for a in r['avisos']), r['avisos']
        q = imagens(r)
        assert q.shape[1:] == (v.PX, v.PX, 3)
        alto = lambda q, k: [np.nonzero(m)[0].mean() for m in (q[..., 0] > .8) & (q[..., k] < .4)]
        y = alto(q, 2)
        assert y[0] - y[5] > 4, y                                                  # o cotovelo dobra, a mão sobe na tela e leva o efeito
        aura = v.renderizar(P, do(P, 'Aura'))
        assert any('parado (idle1), no osso Spine2' in a for a in aura['avisos']) and any('não para sozinho' in a for a in aura['avisos'])
        solto = v.renderizar(P, do(P, 'Solto'))
        assert any('isolado' in a for a in solto['avisos'])
        assert np.ptp(alto(imagens(solto)[:6], 1)) < 1


def teste_corpo_ilegivel_cai_para_isolado_e_diz():
    with projeto() as (P, escreve, _):
        escreve('trabalho/pacote/assets/a/corpo.skn', b'gravando...')
        r = v.renderizar(P, do(P, 'Poeira'))
        assert r['quadros'] and any('isolado' in a and 'não pôde ser lido' in a for a in r['avisos']), r['avisos']


def teste_nao_grava_nem_executa():
    with projeto() as (P, _, _):
        antes = foto(P.pasta)
        for x in v.listar(P):
            v.renderizar(P, x['id'])
        assert foto(P.pasta) == antes and not P.trabalho.exists() and P.cfg['ligados'] == []


def teste_caminho_para_fora_do_projeto_nao_e_lido():
    with projeto() as (P, escreve, t):
        (t / 'segredo.tex').write_bytes(tex((255, 0, 255)))
        for alvo in ('../../../segredo.tex', str(t / 'segredo.tex'), 'assets/atalho.tex', 'assets/' + 'x' * 400 + '.tex', 'assets/a\0.tex'):
            b = principal()
            vfx.chave(b, 'Mau', vfx.criar(b, 'Mau', [vfx.emissor('x', alvo, vida=.4, tam=120.), vfx.emissor('y', LUZ, vida=.4, tam=20.)], PASTA))
            escreve('trabalho/pacote/' + SKIN, b.bytes())
            if alvo == 'assets/atalho.tex' and not (P.pacote / alvo).is_symlink():
                (P.pacote / 'assets').mkdir(parents=True, exist_ok=True)
                (P.pacote / alvo).symlink_to(t / 'segredo.tex')
            r = v.renderizar(P, do(P, 'Mau'))
            q = imagens(r)
            assert not ((q[..., 0] > .8) & (q[..., 1] < .3) & (q[..., 2] > .8)).any(), alvo
            assert any('1 emissores fora' in a for a in r['avisos']), r['avisos']
            assert str(t) not in ' '.join(r['avisos'])


def teste_id_so_da_lista():
    with projeto() as (P, _, _):
        for x in ('Poeira', '../skin.toml', 'ef-0000000000000000', '', None, 'x' * 999):
            assert 'efeito' in cai(v.renderizar, P, x)


def teste_emissor_com_dado_ruim_nao_derruba_os_outros():
    with projeto() as (P, escreve, _):
        b = ligado()
        ruim = vfx.emissor('ruim', LUZ, vida=.5, tam=60.)
        ruim.dado = ruim.dado + [C(H('texDiv'), 16, 'torto')]                          # texto onde vai número
        vfx.compor(b, 'Solto', [ruim, vfx.emissor('bom', LUZ, vida=.5, tam=60., tinta=(1, .2, .2, 1))])
        mudo = vfx.emissor('mudo', LUZ)
        mudo.dado = mudo.dado + [C(H('disabled'), 1, True)]
        vfx.criar(b, 'Mudo', [mudo], PASTA)
        escreve('trabalho/pacote/' + LIGADO, b.bytes())
        r = v.renderizar(P, do(P, 'Solto'))
        q = imagens(r)
        assert any('não sabe desenhar' in a for a in r['avisos']) and ((q[2, ..., 0] > .7) & (q[2, ..., 1] < .5)).sum() > 50
        assert 'emissor ligado' in cai(v.renderizar, P, do(P, 'Mudo'))                    # mexido e apagado: continua na lista, e a frase explica
        (P.pacote / LIGADO).rename(P.original / LIGADO)
        assert 'Mudo' not in {x['nome'] for x in v.listar(P)}


def teste_arquivo_no_meio_da_gravacao_vira_frase():
    with projeto() as (P, escreve, _):
        escreve('trabalho/pacote/' + LIGADO, ligado().bytes()[:200])
        assert 'gravado' in cai(v.listar, P) and 'gravado' in cai(v.renderizar, P, 'ef-0000000000000000')


def teste_projeto_sem_bin_da_lista_vazia():
    with projeto() as (P, _, _):
        for rel in (SKIN, LIGADO):
            (P.original / rel).unlink()
        assert v.listar(P) == []


def teste_ligado_que_so_existe_no_jogo_vem_do_wad():
    """O BIN ligado de nome comprido não cabe no disco: o `extrair` não o traz, e ele vem do WAD, que ninguém grava."""
    longo = 'data/characters/a/' + '_'.join(f'skin{i}' for i in range(60)) + '.bin'
    with tempfile.TemporaryDirectory() as d:
        wad = Path(d) / 'a.wad.client'
        wad.write_bytes(fm.montar_wad({longo: ligado(SoDoJogo=dict(vida=.4, tam=50.)).bytes()}))
        antes = foto(Path(d))
        with projeto(lambda: {'a': wad}) as (P, escreve, _):
            (P.original / LIGADO).unlink()
            escreve('original/' + SKIN, principal((ANIM, longo)).bytes())
            x = next(x for x in v.listar(P) if x['nome'] == 'SoDoJogo')
            assert x['arquivos'] == [LUZ]
            assert v.renderizar(P, x['id'])['quadros']
        assert foto(Path(d)) == antes


def teste_limites_de_tempo_e_de_particulas():
    with projeto() as (P, escreve, _):
        escreve('trabalho/pacote/' + LIGADO, ligado(Chuva=dict(taxa=1e12, dura=1., vida=.5)).bytes())
        assert any('partículas por segundo' in a for a in v.renderizar(P, do(P, 'Chuva'))['avisos'])
        i, conta = do(P, 'Solto'), []

        def relogio():                                                             # cada partícula pintada "custa" meio segundo
            conta.append(1)
            return len(conta) * .5
        with patch.object(v.time, 'monotonic', relogio):
            r = v.renderizar(P, i)
        assert any('pesado' in a for a in r['avisos']) and 2 <= len(r['quadros']) <= v.QUADROS[1] / 2, (len(r['quadros']), r['avisos'])
        with patch.object(v, 'TEMPO', -1.):
            assert 'pesado demais' in cai(v.renderizar, P, i)


def teste_recorte_pinta_igual_a_previa_da_forja():
    """O desenho por recorte só economiza: a imagem é a de `previa_vfx`, com e sem corpo na frente. Sem o deslocamento certo, este teste cai."""
    with projeto() as (P, _, _), tempfile.TemporaryDirectory() as t:
        l = v._Leitura(P, t)
        a, b = v._Previa(l, 'principal'), pv.Previa(l)
        for lado in (None, np.where(np.arange(96)[:, None] < 48, 1e9, -1e9) * np.ones((96, 96))):
            a.fundura = b.fundura = lado
            for onde in ((0, 0, 0), (290, 60, 0), (-335, 0, 40)):
                x, y = (q.quadro('Solto', .2, 96, 700., onde=onde) for q in (a, b))
                assert np.abs(x - y).max() < .02, (onde, np.abs(x - y).max())
                assert (lado is not None) or np.abs(x - x.mean((0, 1))).max() > .3
        assert a.fundura is lado


if __name__ == '__main__':
    for nome, f in list(globals().items()):
        if nome.startswith('teste_'):
            f()
            print('ok', nome)
