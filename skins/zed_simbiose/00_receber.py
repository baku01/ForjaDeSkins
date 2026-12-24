"""Ponto de partida: a versão recebida, arquivo por arquivo, em base/ (imutável) e em trabalho/pacote.
Os .anm citados só por hash ganham nome; as 9 sobras que nenhum BIN cita ficam de fora."""
import shutil
from comum import P, BASE
from forja import formatos as fm
D = P.pasta / 'entrada/pacote'
if not BASE.exists():
    novo, troca = {}, {}
    refs = {}
    for m in ('zed', 'zedshadow'):
        for e in fm.ler_bin(D / f'data/characters/{m}/animations/skin13.bin').entradas:
            for f in fm.percorrer(e):
                if getattr(f, 'hash', 0) == fm.H('mAnimationFilePath') and isinstance(f.dado, int): refs.setdefault(f.dado, m)
    for q in sorted(D.rglob('*')):
        if not q.is_file(): continue
        rel = q.relative_to(D).as_posix()
        if rel.endswith('/skins/skin0.bin'): continue             # o empacotador refaz por `tambem_em`
        if rel.startswith('sem_nome'):
            h = int(q.name[:16], 16)
            if h not in refs: print('sobra sem uso', q.name[:24]); continue
            rel = f'assets/characters/{refs[h]}/skins/skin13/animations/simbionte_{h:016x}.anm'
            troca[h] = fm.hash_caminho(rel)
        novo[rel] = q.read_bytes()
    for m in ('zed', 'zedshadow'):
        r = f'data/characters/{m}/animations/skin13.bin'; b = fm.Bin(novo[r])
        for e in b.entradas:
            for f in fm.percorrer(e):
                if getattr(f, 'hash', 0) == fm.H('mAnimationFilePath') and f.dado in troca: f.dado = troca[f.dado]
        novo[r] = b.bytes()
    for r, d in novo.items():
        s = BASE / r; s.parent.mkdir(parents=True, exist_ok=True); s.write_bytes(d)
shutil.rmtree(P.pacote, ignore_errors=True)
shutil.copytree(BASE, P.pacote)
print(sum(1 for x in P.pacote.rglob('*') if x.is_file()), 'arquivos da versão recebida')
