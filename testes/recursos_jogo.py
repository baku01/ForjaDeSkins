"""Integração opcional. Reextrai um Run de Vayne em pasta descartável usando o jogo e o catálogo locais."""
from contextlib import closing
from types import SimpleNamespace

from forja.base import banco, comandos
from forja.decisao import sinais
from .teste_recursos import minima


def main():
    if not banco.BANCO.is_file():
        raise SystemExit('Requer catálogo e medidas locais de ./f base tudo.')
    patch = banco.consultar("SELECT valor FROM meta WHERE chave='patch'")[0]['valor']
    m = banco.consultar("""SELECT m.conteudo,m.ch,m.skin,m.anm,m.skl,m.fps,m.ciclo,m.categoria,m.aditivo,m.corpo_ok,m.n,
                                   k.wad,s.skn FROM medidas m JOIN campeoes k USING(ch)
                           JOIN skins s ON s.ch=m.ch AND s.skin=m.skin
                           WHERE m.ch='vayne' AND m.skin=0 AND m.categoria='corre' AND m.aditivo=0 AND m.n>=6
                           ORDER BY m.conteudo LIMIT 1""")[0]
    with minima():
        sinais.ARQ.unlink()
        with closing(banco.abrir()) as c, c:
            c.execute("UPDATE meta SET valor=? WHERE chave='patch'", (patch,))
            c.execute('DELETE FROM medidas')
            c.execute('DROP TABLE corpos')
            c.execute('DROP TABLE tempos')
            c.execute("UPDATE campeoes SET wad=? WHERE ch='vayne'", (m.pop('wad'),))
            banco.gravar(c, 'skins', [dict(ch='vayne', skin=0, skn=m.pop('skn'))], ['ch', 'skin'])
            banco.gravar(c, 'medidas', [m], ['conteudo'])
        comandos.base(SimpleNamespace(acao='curvas', completa=False, quem=[], processos=1))
        assert sinais.disponibilidade(True)['cobertura']['compativeis'] == 1
        ciclo, fps, y = sinais.por_id(m['conteudo'])
        assert fps == m['fps'] and ciclo == bool(m['ciclo']) and y.shape[1] == len(sinais.CANAIS)
        print(m['conteudo'], y.shape, fps, 'Hz')


if __name__ == '__main__':
    main()
