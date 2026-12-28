"""Os efeitos de uma skin moram quase todos em BINs que ela divide com outras. Python -B -m testes.teste_efeitos_ligados. Sem cliente.

Caso que motivou: projeto novo do Garen base recebia 3 dos 67 efeitos que a skin mostra, e o da Annie nenhum. A skin saía com as habilidades da Riot. Trazer todos cria o outro
problema: quem pinta no BIN de 44 skins pinta as 44. Então a etapa edita o arquivo onde ele está, e o pacote leva só para esta o que mudou."""
import contextlib
import io
import tempfile
from pathlib import Path
from types import SimpleNamespace

from forja import efeitos as ef, empacotar, formatos as fm, inventario as iv, projeto as pj
from testes.teste_cena_validacao import _bin, _tex

H = fm.H
SKIN = 'data/characters/teste/skins/skin3.bin'
MULTI = 'data/characters/teste/teste_multi_skins_skin3_skins_skin4.bin'
LONGO = 'data/characters/teste/teste_multi_' + 'skins_skin3_' * 30 + '.bin'     # 380 letras: não cabe no disco
PASTA, BASE, PARTILHADA = 'assets/characters/teste/skins/skin03', 'assets/characters/teste/skins/base/particles/fumo.tex', 'assets/shared/particles/anel.tex'


def nome(x):
    return f'Characters/Teste/Skins/Skin3/Particles/{x}'


def efeito(x, tex, filho=None):
    C = fm.nu.Campo
    cor = C(H('birthColor'), 131, [C(H('constantValue'), 13, [1., .2, .1, 1.])], H('ValueColor'))
    em = [C(H('emitterName'), 16, 'e'), C(H('texture'), 16, tex), cor]
    if filho:
        em.append(C(H('childParticleSetDefinition'), 130, [C(H('effect'), 17, H(nome(filho)))], H('X')))
    return fm.Entrada(H(nome(x)), ef.SISTEMA, [C(H('complexEmitterDefinitionData'), 128, [C(0, 130, em, H('VfxEmitterDefinitionData'))], item=130), C(H('particleName'), 16, x),
                                               C(H('particlePath'), 16, nome(x)), C(H('objectPath'), 17, H(nome(x)))])


@contextlib.contextmanager
def jogo():
    """Um campeão com a skin 3: um efeito no BIN dela, dois num BIN que ela divide com a skin 4 e um em BIN de nome longo. -> (projeto vazio, WAD do jogo)"""
    C = fm.nu.Campo
    with tempfile.TemporaryDirectory() as t:
        p = Path(t)
        (p / 'original').mkdir()
        (p / 'skin.toml').write_text(f'campeao="teste"\nwad="Teste"\n[modelo.principal]\nskl="{PASTA}/c.skl"\nskn="{PASTA}/c.skn"\nbin="{SKIN}"\nbin_anim="data/characters/teste/animations/skin3.bin"\n'
                                     f'animacoes="{PASTA}/animations"\n[modelo.principal.texturas]\n"*"="{PASTA}/pele.tex"\n')
        todos = ['Proprio', 'Golpe', 'Fagulha', 'Longe']
        mapa = C(H('resourceMap'), 134, [(H(x), H(nome(x))) for x in todos], chave=17, item=132)
        skin = _bin([efeito('Proprio', f'{PASTA}/particles/luz.tex'), fm.Entrada(H('Characters/Teste/Skins/Skin3/Resources'), H('ResourceResolver'), [mapa])])
        skin.links = ['DATA/Characters/Teste/Animations/Skin3.bin', 'DATA/Characters/Teste/Teste.bin', MULTI.upper().replace('.BIN', '.bin'), LONGO]
        arqs = {SKIN: skin.bytes(), MULTI: _bin([efeito('Golpe', f'{PASTA}/particles/luz.tex', 'Fagulha'), efeito('Fagulha', PARTILHADA), efeito('Alheio', BASE)]).bytes(),
                LONGO: _bin([efeito('Longe', BASE)]).bytes(), 'data/characters/teste/teste.bin': _bin([]).bytes()}
        for i, x in enumerate((f'{PASTA}/particles/luz.tex', BASE, PARTILHADA, f'{PASTA}/particles/sobra.tex')):
            _tex(p / 'x.tex', (200, 40 + i, 30, 255))
            arqs[x] = (p / 'x.tex').read_bytes()
        porhash = {fm.hash_caminho(k): v for k, v in arqs.items()}
        (p / 'original' / SKIN).parent.mkdir(parents=True)
        (p / 'original' / SKIN).write_bytes(arqs[SKIN])
        yield pj.Projeto(p), SimpleNamespace(blocos={h: (h,) for h in porhash}, ler=porhash.__getitem__), arqs


def achar(arqs, w):
    """O que o jogo mostra: {efeito: entrada}, seguindo o mapa da skin pelo BIN do pacote e, depois, pelos do jogo."""
    ler = lambda c: fm.Bin(arqs[c] if c in arqs else w.ler(fm.hash_caminho(c)))
    b = ler(SKIN)
    E = {}
    for c in (SKIN, MULTI, LONGO):
        for e in ler(c).entradas:
            E.setdefault(e.hash, e)
    mapa = next(fm.valor(e, 'resourceMap') for e in b.entradas if e.classe == H('ResourceResolver'))
    return {x: E.get(dict(mapa).get(H(x))) for x in ('Proprio', 'Golpe', 'Fagulha', 'Longe')}, E


def cor(e):
    return tuple(round(x, 3) for x in next(f for f in fm.percorrer(e) if f.classe == H('ValueColor')).dado[0].dado[:3])


def pintar(P, quais, regra=lambda c: c[..., ::-1]):
    for rel, b in iv.bins(P, True):
        if sum(ef.tingir(b, regra, x) for x in quais):
            fm.gravar_bin(P.saida(rel), b)


def pacote(P):
    return {p.relative_to(P.pacote).as_posix(): p.read_bytes() for p in P.pacote.rglob('*') if p.is_file()}


def teste_extrair_traz_os_efeitos_e_o_que_eles_usam():
    with jogo() as (P, w, arqs):
        assert [r for r, _ in iv.bins(P, True)] == [SKIN], 'antes: só o BIN da skin'
        veio = pj.citados(P, w)
        assert set(veio) == {MULTI, LONGO, f'{PASTA}/particles/luz.tex', BASE, PARTILHADA}, veio
        assert pj.citados(P, w) == [], 'o que já está no projeto não muda'
        B = iv.bins(P, True)
        assert [r for r, _ in B] == [SKIN, MULTI, LONGO] and sum(len(ef.sistemas(b)) for _, b in B) == 5
        assert set().union(*(ef.texturas(b) for _, b in B)) == {f'{PASTA}/particles/luz.tex', BASE, PARTILHADA}, 'a etapa pinta só o que a skin usa'


def teste_nome_que_nao_cabe_no_disco():
    curto = pj.no_disco(LONGO)
    assert len(curto.rpartition('/')[2]) == 20 and curto.rpartition('/')[0] == LONGO.rpartition('/')[0] and pj.no_disco(MULTI) == MULTI
    assert fm.hash_caminho(curto) == fm.hash_caminho(LONGO) != fm.hash_caminho(MULTI), 'no pacote ele continua sendo o mesmo arquivo'
    with jogo() as (P, w, arqs):
        pj.citados(P, w)
        P.saida(LONGO).write_bytes(b'novo')
        assert P.orig(LONGO).read_bytes() == arqs[LONGO] and P.novo(LONGO).read_bytes() == b'novo'


def teste_pacote_recebido_guarda_o_arquivo_pelo_hash():
    """Num .fantome de fora, o que nenhum dicionário conhece fica com o hash no lugar do nome. A prévia dos efeitos saía vazia e o inventário dizia que era da Riot."""
    luz = f'{PASTA}/particles/luz.tex'
    with jogo() as (P, w, arqs):
        P.pacote.mkdir(parents=True, exist_ok=True)
        sem_nome = P.pacote / f'{fm.hash_caminho(luz):016x}.tex'
        sem_nome.write_bytes(b'recebido')
        assert P.novo(luz) == P.novo(luz.upper()) == sem_nome and iv.estado(P, luz) == 'forma nova'
        P.saida(luz).write_bytes(b'refeito')
        assert P.novo(luz).read_bytes() == b'refeito' and [p.name for p in P.pacote.rglob('*.tex')] == [sem_nome.name], 'a etapa que o refaz não deixa dois com o mesmo hash no pacote'
        outro = f'{PASTA}/particles/outra.tex'
        assert P.novo(outro) == P.orig(outro) and P.saida(outro).name == 'outra.tex'


def teste_pacote_muda_so_esta_skin():
    with jogo() as (P, w, arqs):
        pj.citados(P, w)
        pintar(P, ['Fagulha', 'Longe'])
        A = pacote(P)
        assert set(A) == {MULTI, pj.no_disco(LONGO)}, 'a etapa edita o arquivo onde o efeito está'
        assert empacotar.so_desta(P, A, w.blocos) == sorted({MULTI, pj.no_disco(LONGO)})
        assert set(A) == {SKIN}, 'nenhum arquivo de outra skin vai no pacote'
        V, E = achar(A, w)
        assert {x: cor(e) for x, e in V.items()} == {'Proprio': (1., .2, .1), 'Golpe': (1., .2, .1), 'Fagulha': (.1, .2, 1.), 'Longe': (.1, .2, 1.)}
        filho = next(f.dado for f in fm.percorrer(V['Golpe']) if f.hash == H('effect'))
        assert cor(E[filho]) == (.1, .2, 1.), 'quem solta o efeito mudado solta o novo, mesmo sem ter mudado'
        assert cor(E[H(nome('Fagulha'))]) == (1., .2, .1), 'o das outras skins segue como era'
        for e in fm.Bin(A[SKIN]).entradas:
            assert e.classe != ef.SISTEMA or H(fm.valor(e, 'particlePath')) == e.hash == fm.valor(e, 'objectPath'), 'nome, caminho e hash da entrada dizem o mesmo'
        assert len({e.hash for e in fm.Bin(A[SKIN]).entradas}) == len(fm.Bin(A[SKIN]).entradas) == 5


def teste_textura_de_fora_ganha_caminho_proprio():
    with jogo() as (P, w, arqs):
        pj.citados(P, w)
        for x in (BASE, PARTILHADA, f'{PASTA}/particles/luz.tex'):
            _tex(P.saida(x), (9, 9, 200, 255))
        A = pacote(P)
        assert empacotar.so_desta(P, A, w.blocos) == sorted([BASE, PARTILHADA])
        assert set(A) == {SKIN, f'{PASTA}/particles/luz.tex', f'{PASTA}/particles/fumo.tex', f'{PASTA}/particles/anel.tex'}, 'a da pasta da skin já é dela'
        V, _ = achar(A, w)
        usa = lambda x: {v for v in fm.valores(V[x]) if isinstance(v, str) and v.endswith('.tex')}
        assert usa('Fagulha') == {f'{PASTA}/particles/anel.tex'} and usa('Longe') == {f'{PASTA}/particles/fumo.tex'} and usa('Golpe') == {f'{PASTA}/particles/luz.tex'}


def teste_efeito_tirado_continua_tirado():
    with jogo() as (P, w, arqs):
        pj.citados(P, w)
        b = fm.ler_bin(P.orig(MULTI))
        b.entradas = [e for e in b.entradas if fm.valor(e, 'particleName') != 'Fagulha']
        fm.gravar_bin(P.saida(MULTI), b)
        A = pacote(P)
        empacotar.so_desta(P, A, w.blocos)
        V, _ = achar(A, w)
        assert V['Fagulha'] is None and next(f.dado for f in fm.percorrer(V['Golpe']) if f.hash == H('effect')) == 0


def teste_sem_mudanca_nada_se_separa():
    with jogo() as (P, w, arqs):
        pj.citados(P, w)
        pintar(P, ['Proprio'])
        A = pacote(P)
        assert set(A) == {SKIN} and (antes := dict(A)) and empacotar.so_desta(P, A, w.blocos) == [] and A == antes


if __name__ == '__main__':
    from testes.teste_base import uma
    raise SystemExit(any([uma(n[6:], f).startswith('REPROVADO') for n, f in list(globals().items()) if n.startswith('teste_')]))
