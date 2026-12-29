"""Gera `.fantome` (cslol-manager / ltk-manager) e reabre para provar que está íntegro."""
import json
import re
import zipfile
from . import formatos as fm, grafo
from .conferir import conferir
from .projeto import no_disco, pasta_do_jogo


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


def _livre(proj, arqs, no_jogo, pasta, c):
    """Caminho próprio, na `pasta` da skin, para o arquivo `c` que outras skins também usam."""
    x, n = c.split('/'), c.rpartition('/')[2]
    return next(d for d in (f'{pasta}/{n}', f'{pasta}/{x[-3]}_{n}', f'{pasta}/{c.replace("/", "_")}') if d not in arqs and fm.hash_caminho(d) not in no_jogo and not proj.orig(d).exists())


def _reaponta(e, troca):
    """Troca na entrada todo valor que está em `troca`: hash de outra entrada, caminho de arquivo ou hash dele. None tira o valor. -> quantos"""
    def um(v):
        if not isinstance(v, (int, str)) or isinstance(v, bool) or (k := v.lower() if isinstance(v, str) else v) not in troca:
            return v
        feitos.append(k)
        return troca[k]
    feitos = []
    for f in fm.percorrer(e):
        antes = len(feitos)
        if isinstance(f.dado, list):
            d = [tuple(map(um, x)) if isinstance(x, tuple) else um(x) for x in f.dado]
            d = [x for x in d if x is not None and not (isinstance(x, tuple) and None in x)]
        else:
            d = um(f.dado)
        if len(feitos) > antes:
            f.dado = 0 if d is None else d
    return len(feitos)


def so_desta(proj, arqs, no_jogo):
    """O que mudou em efeito de várias skins vai só para esta: a entrada do BIN ligado entra no BIN da skin com nome próprio, e a textura ou malha ganha caminho próprio.

    A Riot guarda quase todo efeito em BIN de várias skins (um do Garen serve a 44): pintar nele o Q desta pintaria o das outras. A etapa edita o arquivo onde ele está. -> [separados]"""
    from . import efeitos as ef
    skins = {m: (rel, *x.groups()) for m in proj.modelos() if (x := re.fullmatch(r'data/characters/(\w+)/skins/skin(\d+)\.bin', rel := proj.rel(m, 'bin')))}
    pasta = lambda ch, n: f'assets/characters/{ch}/skins/' + (f'skin{int(n):02d}' if int(n) else 'base')
    minhas = tuple(pasta(ch, n) + '/' for _, ch, n in skins.values())
    fora = [c for c in arqs if '/particles/' in c and fm.hash_caminho(c) in no_jogo and (not c.startswith(minhas) or '/skins/base/' in c)]
    corpo, feitos, novos = lambda e: fm.nu.bin_gravar(3, [], [(e.hash, e.classe, e.dado)], b''), set(), {}
    for rel, ch, n in skins.values():
        b = fm.Bin(arqs[rel]) if rel in arqs else fm.ler_bin(proj.orig(rel))
        arq = {c: _livre(proj, arqs, no_jogo, pasta(ch, n) + '/particles', c) for c in fora}
        arq |= {fm.hash_caminho(c): fm.hash_caminho(d) for c, d in arq.items()}
        E, muda = {}, {}                                                 # muda: {hash da entrada: hash próprio, ou None se a skin a tirou}
        proprio = lambda h: fm.H(f'characters/{ch}/skins/skin{n}/particles/forja/{h:08x}')
        for l in map(no_disco, ef.ligados(b)):
            if not proj.orig(l).is_file():
                continue
            riot = fm.ler_bin(proj.orig(l)).entradas
            E |= {e.hash: e for e in riot}
            if l in arqs:
                antes, agora = {e.hash: corpo(e) for e in riot}, {e.hash: e for e in fm.Bin(arqs[l]).entradas}
                E |= agora
                muda |= {h: proprio(h) for h, e in agora.items() if antes.get(h) != corpo(e)} | dict.fromkeys(antes.keys() - agora.keys())
                feitos.add(l)
        cita = {h: {v for v in fm.valores(e) if isinstance(v, (int, str))} for h, e in E.items()}
        muda |= {h: proprio(h) for h, v in cita.items() if h not in muda and any((x.lower() if isinstance(x, str) else x) in arq for x in v)}
        while mais := {h: proprio(h) for h, v in cita.items() if h not in muda and not v.isdisjoint(muda)}:
            muda |= mais
        for h, novo in muda.items():
            if novo is not None:
                for f in E[h].dado:
                    if isinstance(f.dado, str) and fm.H(f.dado) == h:    # o caminho de que o hash da entrada saiu
                        f.dado = f'Characters/{ch}/Skins/Skin{n}/Particles/Forja/{h:08x}'
                E[h].hash = novo
                b.entradas.append(E[h])
        mudou = sum(_reaponta(e, muda | arq) for e in b.entradas)
        usados = {x.lower() if isinstance(x, str) else x for e in b.entradas for x in fm.valores(e) if isinstance(x, (int, str))}
        for c in fora:
            if arq[c] in usados or arq[fm.hash_caminho(c)] in usados:
                novos[arq[c]] = arqs[c]
                feitos.add(c)
        if mudou or muda:
            novos[rel] = b.bytes()
    for c in feitos:
        del arqs[c]
    arqs |= novos
    return sorted(feitos)


def separar(proj, arqs, no_jogo):
    """Animação trocada num arquivo que outras skins do campeão também tocam (o da skin base) vai com caminho próprio, e só o grafo desta skin aponta para ela.

    Sem isso o pacote mudaria a mesma animação em todas elas: o `zed_spell2.anm` da base serve a 13 skins do Zed. -> [caminhos separados]"""
    feitos = set()
    for m in proj.modelos():
        pasta, troca = proj.rel(m, 'animacoes'), {}
        for c in grafo.tocados(proj, m):
            if c in arqs and (c.rpartition('/')[0] != pasta or '/skins/base/' in c) and fm.hash_caminho(c) in no_jogo:
                livre = _livre(proj, arqs, no_jogo, pasta, c)
                troca[fm.hash_caminho(c)], arqs[livre] = livre, arqs[c]
                feitos.add(c)
        if troca:
            rel = proj.rel(m, 'bin_anim')
            b = fm.ler_bin(proj.novo(rel))
            for e in b.entradas:
                for x in fm.percorrer(e):
                    if isinstance(x, fm.nu.Campo) and x.hash == fm.H('mAnimationFilePath'):
                        texto = isinstance(x.dado, str)
                        if novo := troca.get(fm.hash_caminho(x.dado.lower()) if texto else x.dado):
                            x.dado = novo if texto else fm.hash_caminho(novo)
            arqs[rel] = b.bytes()
    for c in feitos:
        del arqs[c]
    return sorted(feitos)


def montar(proj):
    """{caminho interno: bytes} de tudo o que vai no pacote, inclusive as fichas levadas a outras skins."""
    arqs = {p.relative_to(proj.pacote).as_posix(): p.read_bytes() for p in sorted(proj.pacote.rglob('*')) if p.is_file()}
    iguais = [k for k, d in arqs.items() if proj.orig(k).exists() and proj.orig(k).read_bytes() == d]
    for k in iguais:            # só vai para o pacote o que mudou
        del arqs[k]
    if not arqs:
        raise SystemExit('nada mudou: rode ./f construir antes')
    jogo = fm.Wad(pasta_do_jogo() / f'DATA/FINAL/Champions/{proj.wad}.wad.client')
    if L := separar(proj, arqs, jogo.blocos):
        print(f'{len(L)} animações da skin base vão com arquivo próprio, para não mudar as outras skins: ' + ', '.join(x.rpartition('/')[2] for x in L[:8]) + ('…' if len(L) > 8 else ''))
    if L := so_desta(proj, arqs, jogo.blocos):
        print(f'{len(L)} arquivos de efeito que outras skins também usam vão só para esta, com nome próprio')
    c = proj.cfg
    for n in c.get('tambem_em', []):        # ex.: [0] = também na skin padrão
        for m in proj.modelos():
            de = proj.rel(m, 'bin')
            b = fm.Bin(arqs[de]) if de in arqs else fm.ler_bin(proj.orig(de))
            rel = noutro_lugar(b, de, n)
            arqs[rel] = b.bytes()
            print('também em', rel)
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
