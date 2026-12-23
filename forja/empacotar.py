"""Gera `.fantome` (cslol-manager / ltk-manager) e reabre para provar que está íntegro."""
import json
import re
import zipfile
from . import formatos as fm
from .conferir import conferir
from .projeto import pasta_do_jogo


def noutro_lugar(b, rel, para):
    """Ficha da skin N (BIN aberto de `rel`) vira a da skin `para`: quem não tem a N vê a skin no lugar da outra. -> caminho interno novo.

    Só mudam o nome da ficha, o da tabela de efeitos e o número da skin. Malha, animação, som e efeitos seguem nos arquivos da N, que todo jogo instalado tem.
    """
    H = fm.H
    c, de = re.fullmatch(r'data/characters/(\w+)/skins/skin(\d+)\.bin', rel).groups()
    nome = lambda n, fim='': H(f'Characters/{c}/Skins/Skin{n}{fim}')
    troca = {nome(de): nome(para), nome(de, '/Resources'): nome(para, '/Resources')}
    achou = {e.hash for e in b.entradas} & set(troca)
    if len(achou) != 2:
        raise SystemExit(f'{rel}: ficha ou tabela de efeitos fora do padrão; não dá para levar à skin {para}')
    for e in b.entradas:
        if e.hash not in troca:
            continue
        for k in ('objectPath', 'mResourceResolver'):
            f = fm.campo(e, k)
            if f is not None:
                f.dado = troca[f.dado]
        f = fm.campo(e, 'championSkinId')
        if f is not None:
            f.dado += para - int(de)
        e.hash = troca[e.hash]
    return f'data/characters/{c}/skins/skin{para}.bin'


def sem_arquivo(arqs, no_jogo):
    """[(BIN de animação, hash do .anm)] que um grafo do pacote toca e que não vai no pacote nem está no jogo (o boneco travaria parado)."""
    tem, f = set(no_jogo) | {fm.hash_caminho(k.lower()) for k in arqs}, []
    for rel, d in arqs.items():
        if rel.endswith('.bin') and '/animations/' in rel:
            for e in fm.Bin(d).entradas:
                for x in fm.percorrer(e):
                    if isinstance(x, fm.nu.Campo) and x.hash == fm.H('mAnimationFilePath'):
                        h = fm.hash_caminho(x.dado.lower()) if isinstance(x.dado, str) else x.dado
                        if h not in tem:
                            f.append((rel, h))
    return f


def montar(proj):
    """{caminho interno: bytes} de tudo o que vai no pacote, inclusive as fichas levadas a outras skins."""
    arqs = {p.relative_to(proj.pacote).as_posix(): p.read_bytes() for p in sorted(proj.pacote.rglob('*')) if p.is_file()}
    iguais = [k for k, d in arqs.items() if proj.orig(k).exists() and proj.orig(k).read_bytes() == d]
    for k in iguais:            # só vai para o pacote o que mudou
        del arqs[k]
    if not arqs:
        raise SystemExit('nada mudou: rode ./f construir antes')
    c = proj.cfg
    for n in c.get('tambem_em', []):        # ex.: [0] = também na skin padrão
        for m in proj.modelos():
            b = fm.ler_bin(proj.novo(proj.rel(m, 'bin')))
            rel = noutro_lugar(b, proj.rel(m, 'bin'), n)
            arqs[rel] = b.bytes()
            print('também em', rel)
    jogo = fm.Wad(pasta_do_jogo() / f'DATA/FINAL/Champions/{proj.wad}.wad.client')
    if falta := sem_arquivo(arqs, jogo.blocos):
        raise SystemExit('animação que não existe no pacote nem no jogo: ' + ', '.join(f'{r} -> {h:016x}' for r, h in falta[:8]))
    return arqs


def empacotar(proj, a=None):
    conferir(proj)
    arqs, c = montar(proj), proj.cfg
    w = fm.montar_wad(arqs)
    proj.entrega.mkdir(exist_ok=True)
    s = proj.entrega / f"{proj.nome}_{c['versao']}.fantome"
    with zipfile.ZipFile(s, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('META/info.json', json.dumps(dict(Name=c['titulo'], Author=c['autor'], Version=c['versao'],
                                                     Description=c['descricao']), ensure_ascii=False, indent=2))
        z.writestr(f'WAD/{proj.wad}.wad.client', w)
        img = proj.entrega / 'capa.png'
        if img.exists():
            z.write(img, 'META/image.png')
    with zipfile.ZipFile(s) as z:
        assert z.testzip() is None
        t = proj.trabalho / 'teste.wad'
        t.write_bytes(z.read(f'WAD/{proj.wad}.wad.client'))
    r = fm.Wad(t)
    assert len(r.blocos) == len(arqs) and all(r.ler(k) == d for k, d in arqs.items())
    t.unlink()
    print(f'{s}  {s.stat().st_size / 1e6:.2f} MB, {len(arqs)} arquivos conferidos byte a byte')
