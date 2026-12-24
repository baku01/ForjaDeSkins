"""Abre o .fantome recebido em entrada/pacote, com nomes. Nomes: cliente + textos dos BINs do próprio pacote."""
import csv, zipfile, shutil
from pathlib import Path
from forja import formatos as fm
from forja.projeto import Projeto
A=Path(__file__).parent; P=Projeto(str(A)); D=A/'entrada/pacote'
shutil.rmtree(D,ignore_errors=True); D.mkdir(parents=True)
t=A/'entrada/x.wad'
with zipfile.ZipFile(A/'entrada/zed_simbionte_1.6.0-A.fantome') as z: t.write_bytes(z.read('WAD/Zed.wad.client'))
w=fm.Wad(t); d={h:w.ler(h) for h in w.blocos}; t.unlink()
nome={int(l['hash'],16):l['caminho'] for l in csv.DictReader(open(P.original/'conteudo_do_wad.csv'))}
for n in range(3):
    for m in('zed','zedshadow'): nome[fm.hash_caminho(f'data/characters/{m}/skins/skin{n}.bin')]=f'data/characters/{m}/skins/skin{n}.bin'
def textos(x):
    if isinstance(x,str): yield x
    elif isinstance(x,(list,tuple)):
        for y in x: yield from textos(y)
for h,b in d.items():
    if b[:4] in(b'PROP',b'PTCH'):
        for e in fm.Bin(b).entradas:
            for f in fm.percorrer(e):
                for s in textos(getattr(f,'dado',f)):
                    if '/' in s: nome.setdefault(fm.hash_caminho(s.lower()),s.lower())
sem=0
for h,b in d.items():
    r=nome.get(h)
    if r is None: sem+=1; r=f'sem_nome/{h:016x}.'+repr(b[:8]).strip("b'").replace('\\','_').replace('/','_')
    q=D/r.lower(); q.parent.mkdir(parents=True,exist_ok=True); q.write_bytes(b)
print(len(d),'sem nome',sem)
