"""Contratos do acervo com WAD simulado e SQLite temporário. Rode python -B -m testes.teste_catalogo_extracao."""
import json
from types import SimpleNamespace
from unittest.mock import patch

from forja import catalogo_integral as ci
from testes.teste_inventario_integral import acervo_medido, mundo


def teste_recursos():
    slot = dict(ch='a', skin=0)
    raiz = 'data/characters/a/skins/skin0.bin'
    link = 'data/comum.bin'
    caminhos = [raiz, link, 'assets/a.dds', 'assets/a.tex', 'assets/b.skn', 'assets/c.skl', 'assets/characters/a/solto.anm']
    ids = {nome: i for i, nome in enumerate(caminhos, 1)}
    arquivos = {1: b'raiz', 2: b'ligado', 4: b'textura', 7: b'animacao'}
    bins = {b'raiz': SimpleNamespace(links=[link], entradas=[]),
            b'ligado': SimpleNamespace(links=[raiz], entradas=[SimpleNamespace(tipo=16, dado=caminhos[2:3] + caminhos[4:6])])}
    wad = SimpleNamespace(blocos=arquivos, ler=arquivos.__getitem__)
    with mundo() as pasta:
        local = pasta / 'DATA/FINAL/a.wad.client'
        local.parent.mkdir(parents=True)
        local.write_bytes(b'a')
        outro = local.with_name('b.wad.client')
        outro.write_bytes(b'b')
        dic = pasta / 'nomes.txt'
        dic.write_text('0000000000000007 assets/characters/a/solto.anm\n')
        with patch.object(ci.estudo, 'wad_catalogo', return_value=local), patch.object(ci.projeto, 'pasta_do_jogo', return_value=pasta), \
                patch.object(ci.projeto, 'hashes', lambda *, baixar: dic if not baixar else None), \
                patch.object(ci.fm, 'Wad', lambda p: wad if p == local else SimpleNamespace(blocos={5})), \
                patch.object(ci.fm, 'Bin', bins.__getitem__), patch.object(ci.fm, 'percorrer', lambda x: [x]), \
                patch.object(ci.fm, 'hash_caminho', ids.__getitem__), ci._sessao(('recursos',)) as (db, _, modulos, faltas):
            r = modulos['recursos']
            assert not faltas and r is ci.RECURSOS and r.VERSAO == '1' and not hasattr(r, '__file__')
            assert r.consultar(db, slot) == {'estado': 'não indexado'}
            with db:
                contagens = r.indexar(db, slot)
            assert contagens == dict(estado='com_ausencias', bins=2, bins_ilegiveis=0, citados=5, diretos=1,
                                     no_wad=2, outro_wad=1, outra_extensao=1, ausentes=1)
            resposta = r.consultar(db, slot, limite=2)
            assert resposta['bins_ligados']['total'] == 2
            assert resposta['recursos'] == dict(total=3, mostrados=2, itens=[
                dict(hash='0000000000000006', caminho='assets/c.skl', situacao='ausente', link=0, por='link'),
                dict(hash='0000000000000003', caminho='assets/a.dds', situacao='só com a outra extensão (.dds/.tex)', link=0, por='link')])
            assert [tuple(x) for x in db.execute('select ch,caminho from idx.acervo_orfaos')] == [('a', caminhos[-1])]
            assina, vale, cliente = ci._validade(db, modulos)
            assert cliente and assina('recursos', slot) == '1' and vale('recursos', slot, '1')
            dic.write_text('')
            assert not ci._validade(db, modulos)[1]('recursos', slot, '1')


def teste_disponibilidade_sem_wad():
    with acervo_medido() as pasta:
        with patch.object(ci.estudo, 'wad_catalogo', return_value=pasta / 'nao_existe.wad'):
            r = ci.cobertura(ids=['a'], matriz=True, limite=1)
    d = r['matriz']['disponibilidade']
    assert not r['ha_wad_para_conferir'] and r['procedencia']['patch'] == 'ensaio'
    assert list(d['linhas']) == ['a/0'] and list(d['legenda']) == list(ci.LEGENDA)
    assert d['por_propriedade']['movimento']['sem_conferir'] == 1
    assert r['acervo']['linhas']['forma'] == dict(conferidas=0, sem_conferir=2, obsoletas=0, falhas=0)
    json.dumps(r, allow_nan=False)


if __name__ == '__main__':
    teste_recursos()
    teste_disponibilidade_sem_wad()
    print('ok recursos e disponibilidade')
