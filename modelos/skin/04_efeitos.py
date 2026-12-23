"""Efeitos: cor no BIN e nas texturas de partícula (as duas se multiplicam; trocar uma só vaza a cor antiga)."""
from comum import MODELOS, P, REGRA
from forja import efeitos as ef, formatos as fm

for modelo in MODELOS:
    rel = P.rel(modelo, 'bin')
    links = fm.ler_bin(P.orig(rel)).links
    # as partículas costumam morar em BINs ligados; só entram os que `ligados` (skin.toml) mandou extrair
    for r in [rel, *(l.lower() for l in links if P.orig(l.lower()).exists() and '/animations/' not in l.lower())]:
        b = fm.ler_bin(P.orig(r))
        print(f'{len(ef.sistemas(b)):4d} efeitos, {ef.tingir(b, REGRA)} cores em {r[-60:]}')
        fm.gravar_bin(P.saida(r), b)
    if not P.cfg.get('ligados'):
        print('BINs ligados fora do projeto (se faltarem efeitos, escolha em `ligados`):', *links, sep='\n  ')
n = 0
for t in sorted(P.original.rglob('particles/*.tex')):
    if not any(k in t.name.lower() for k in ef.NAO_COR):
        rel = t.relative_to(P.original).as_posix()
        ef.recolorir_tex(t, P.saida(rel), REGRA)
        n += 1
print(n, 'texturas de partícula')
