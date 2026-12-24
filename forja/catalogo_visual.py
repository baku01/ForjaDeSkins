"""Pranchas por fase do clipe. O detalhe usa o osso indicado e seus descendentes."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from .base import cor, ver
from .referencias import angulos, prancha, render
from .referencias.busca import resolver

ENCOLHIDA = .1               # caixa da peça em cena contra o repouso, o mesmo corte de catalogo_partes para o comprimento
PIXELS = 60                  # mínimo para reconhecer algo num desenho de 480 px de altura, cerca de 8 por 8. Escolhido, sem calibração


def _em_cena(K, pesos, nome):
    """-> (faces da peça, dict). Mede no desenho o que o grafo não diz: tamanho em cena e pixels que sobram à frente do corpo."""
    if nome.startswith('material:'):
        alvo = nome.removeprefix('material:').lower()
        faces = np.isin(K.M, [k for k, s in enumerate(K.subs) if s.lower() == alvo])
    else:
        media = pesos[K.F].mean(axis=1)
        faces = media >= .5
        if not faces.any() and (media > 0).any():
            return faces, dict(estado='sem_dominio', motivo='só divide triângulos com outros ossos, nenhum com peso médio de 50%', pixels=0)
    if not faces.any():
        return faces, dict(estado='oculta', motivo='nenhum triângulo ligado', pixels=0)
    us = np.unique(K.F[faces])
    tamanho = float(np.linalg.norm(np.ptp(K.V[us], 0)) / max(np.linalg.norm(np.ptp(K.bind[us], 0)), 1e-9))
    frente = np.r_[K.fp[1:] != K.fp[:-1], True]             # o último fragmento de cada pixel é o da frente
    r = dict(tamanho=round(tamanho, 4), pixels=int(faces[K.ft[frente]].sum()))
    if tamanho < ENCOLHIDA:
        return faces, dict(estado='encolhida', motivo=f'geometria a {tamanho:.1%} do tamanho de repouso', **r)
    if r['pixels'] < PIXELS:
        return faces, dict(estado='tapada', motivo=f"{r['pixels']} pixels à frente do corpo nesta vista", **r)
    return faces, dict(estado='mostrada', **r)


class SemQuadro(ValueError):
    """A peça pedida não aparece em nenhum dos quadros tentados."""


def _vista(f, ficha, aspecto, vis, E, X, vista, ramo, pesos, isolar, esqueleto, foco):
    giro, inc = np.radians(angulos.angulo(vista))
    G = np.eye(4)
    G[:2, :2] = [[np.cos(giro), -np.sin(giro)], [np.sin(giro), np.cos(giro)]]
    pose = G @ X
    K = cor.Corpo(f, aspecto, vis, dict(E=E, X=pose, nome='clipe'), 400, inc, resolucao=480)
    if K.pose != 'clipe':
        raise ValueError('pose inválida para a malha')
    faces, cena = _em_cena(K, pesos, foco) if foco else (None, None)
    if cena and cena['estado'] in ('oculta', 'encolhida') and not esqueleto:
        return None, None, set(), cena
    if isolar and (cena['estado'] in ('mostrada', 'tapada') or not esqueleto):
        manter = faces[K.ft]
        if not manter.any():
            return None, None, set(), dict(dict(motivo='nenhuma face virada para a câmera nesta vista'), **cena) | dict(estado='oculta')
        K.fp, K.ft, K.fuv = K.fp[manter], K.ft[manter], K.fuv[manter]
    d = cor.desenhar(f, ficha, aspecto, K)
    im = Image.fromarray(np.uint8(np.clip(d['im'], 0, 1) * 255))
    caixa = im.getbbox()
    if not caixa:
        raise ValueError('componente sem pixels visíveis')
    pos = (pose @ E.bind)[:, :3, 3]
    xy = np.c_[pos[:, 0], -pos[:, 2]*np.cos(inc) - pos[:, 1]*np.sin(inc)]
    pts = (xy - K.origem) * K.px_por_m
    if ramo and not isolar:
        P = pts[ramo]
        # Ramo colapsado num ponto ainda precisa de contexto em volta.
        folga = np.maximum(32, (160 - np.ptp(P, 0))/2)
        a, b = P.min(0)-folga, P.max(0)+folga
        caixa = tuple(np.r_[a, b].round().astype(int))
        if (b-a).max() > 4096:
            raise ValueError('ramo fora da escala do corpo')
    recorte = im.crop(caixa)
    cores = prancha.cores(recorte if recorte.getbbox() else im)
    if esqueleto:
        pincel = ImageDraw.Draw(im)
        for j in ramo or E.ordem:
            pai = E.pai[j]
            if pai >= 0:
                linha = [tuple(pts[pai]), tuple(pts[j])]
                pincel.line(linha, fill='#172135', width=4)
                pincel.line(linha, fill='#38D9FF', width=2)
            x, y = pts[j]
            pincel.ellipse((x-2, y-2, x+2, y+2), fill='#FFCF55')
    im = im.crop(caixa)
    fator = aspecto['escala']/K.px_por_m
    return dict(imagem=im, origem=np.array(K.origem)*aspecto['escala'] + np.array(caixa[:2])*fator,
                largura_m=im.width*fator, altura_m=im.height*fator, vista=vista), cores, d['falta'], cena


def _detalhe(ref, wad, op):
    f = render.Fonte(wad)
    try:
        ficha = cor.Ficha(f, ref['ch'], ref['skin'])
        C, aspecto = ficha.grafo(), ficha.aspecto()
        mostra, some = ficha.comeco(ficha.formas(C))
        E, c, quadros, poses, meta = render._poses(f, ficha, C, aspecto, op)
        ramo, pesos = [], None
        if op['foco'] and not op['foco'].startswith('material:'):
            from .catalogo_partes import _grupos
            raiz = E.id(op['foco'])
            ramo = next((c for c, _b, _ in _grupos(E) if c[0] == raiz and len(c)>1), None)
            if ramo is None:
                ramo = E.descendentes(raiz)
            malha = cor.ler_malha(f.arq(aspecto['skn']))
            indices = E.infl[np.minimum(malha['b'], len(E.infl)-1)]
            pesos = (malha['v']['w'] * np.isin(indices, ramo)).sum(axis=1)
        linhas, faltas, cenas = [], set(), []
        for q, X in zip(quadros, poses):
            vis = ver._vis(ficha, c, q, some, mostra) if c else lambda h: h in mostra or h not in ficha.esconde() | some
            legenda = f"{meta['clipe']} · q{q}"
            if meta['fps']:
                legenda += f" · {1000*q/meta['fps']:.0f} ms"
            linha = dict(id=ref['id'], nome=ref['nome'], pose=legenda, vistas=[])
            for v in op['vistas']:
                item, cores, falta, cena = _vista(f, ficha, aspecto, vis, E, X, v, ramo, pesos, op['isolar'], op['esqueleto'], op['foco'])
                if cena:
                    cenas.append(dict(quadro=int(q), vista=v, **cena))
                if item is None or op.get('provar') and cena and cena['estado'] != 'mostrada':
                    break
                linha['vistas'].append(item)
                linha.setdefault('cor', cores)
                faltas.update(falta)
            else:
                linhas.append(linha)
                if op.get('provar'):
                    break
        if not linhas:
            raise SemQuadro(f"{op['foco']} não aparece em {meta['clipe']}: " +
                            '; '.join(dict.fromkeys(f"q{c['quadro']} {c['vista']} {c['motivo']}" for c in cenas if c['estado'] != 'mostrada')))
        if len(linhas) > 1:
            prancha.alinhar(linhas)
        return dict(id=ref['id'], pacote=str(wad), arquivos=f.lidos, quadros=quadros,
                    ossos=[E.nomes[j] for j in ramo], faltas=sorted(faltas), cena=cenas, **meta), linhas
    finally:
        f.fecha()


def _guardada(partes, gerar):
    """Prancha em cache por conteúdo. gerar() -> (imagem, escala, fontes, extra)"""
    chave = render.chave([partes, render._versao(), render.hash_de(Path(__file__).read_bytes())])
    pasta = render.CACHE / 'componentes' / chave
    pasta.mkdir(parents=True, exist_ok=True)
    img, dados = pasta/'prancha.png', pasta/'dados.json'
    if dados.exists() and img.exists():
        try:
            info = json.loads(dados.read_text())
            if render._valido(info) and info['sha256'] == render.hash_de(img.read_bytes()):
                return info, img, dados, True
        except (ValueError, KeyError, OSError):
            pass
    im, escala, fontes, extra = gerar()
    with TemporaryDirectory(dir=pasta) as tmp:
        t = Path(tmp)
        im.save(t/img.name)
        info = dict(fontes=fontes, px_por_m=escala, sha256=render.hash_de((t/img.name).read_bytes()), **extra)
        (t/dados.name).write_text(render._json(info))
        (t/img.name).replace(img)
        (t/dados.name).replace(dados)
    return info, img, dados, False


def _prancha(ids, op):
    refs = [resolver(i) for i in ids]
    wads = render.campeoes()

    def gerar():
        fontes, linhas = [], []
        for ref in refs:
            fonte, itens = _detalhe(ref, wads[ref['wad']], op)
            fontes.append(fonte)
            linhas.extend(itens)
        im, escala = prancha.montar(linhas, 'neutro', 320, op['foco'])
        return im, escala, fontes, dict(op=op)
    info, img, dados, cache = _guardada([refs, op, [str(wads[r['wad']]) for r in refs]], gerar)
    limites = list(render.LIMITES)
    if op['isolar']:
        limites.append('Isolamento aproximado por peso médio de pelo menos 50% no ramo do osso.')
    if op['esqueleto']:
        limites.append('Ossos sobrepostos sem teste de profundidade. A caixa da malha pode cortar juntas.')
    for f in info['fontes']:
        limites += dict.fromkeys(f"{f['id']} q{c['quadro']} {c['vista']}: peça {c['estado']}, {c['motivo']}" for c in f.get('cena', []) if c['estado'] != 'mostrada')
    return dict(estado='ok', imagem=str(img), detalhes=str(dados), cache=cache, limitacoes=limites,
                patch=refs[0]['patch'], referencias=[{k: v for k, v in f.items() if k != 'arquivos'} for f in info['fontes']])


FALHAS = (ValueError, KeyError, OSError, StopIteration, SystemExit, RuntimeError, IndexError)


def _miniatura(item, wads):
    """Uma linha por candidato: a peça no primeiro quadro que o desenho comprova. Sem quadro comprovado, o corpo parado e o motivo."""
    ref, m = resolver(item['id']), item['momento']
    wad, efeito = wads[ref['wad']], item['implementacao'] == 'vfx'
    onde = (item.get('evidencia') or {}).get('localizacao')
    # Peça das costas some atrás do corpo na vista de três quartos.
    vista = 'costas' if onde == 'costas' else '3q'
    foco = {'esqueleto': item['parte'], 'malha': 'material:' + item['parte']}.get(item['implementacao'])
    base = dict(vistas=[vista], fase=None, video=False, amostras=None, forma=None, isolar=False, esqueleto=False)
    tentativas = [dict(base, clipe=m['clipe'], quadros=m['quadros'], foco=foco, provar=bool(foco))] if m['clipe'] else []
    if foco:
        tentativas.append(dict(base, clipe=None, quadros=None, foco=foco, provar=True))
    tentativas.append(dict(base, clipe=None, quadros=None, foco=None))
    motivos = []
    for op in tentativas:
        try:
            fonte, linhas = _detalhe(ref, wad, op)
        except FALHAS as e:
            motivos.append(str(e) or 'dados ausentes para a pose')
            continue
        mostra = bool(op['foco'])
        linha = linhas[0]
        linha['pose'] += f"    /    {item['parte']}" + ('' if mostra else ' (efeito não desenhado)' if efeito else ' NÃO aparece aqui')
        quadro = fonte['cena'][-1]['quadro'] if mostra else fonte['quadros'][0]
        return dict(id=item['id'], parte=item['parte'], clipe=fonte['clipe'], quadro=quadro, vista=vista, peca_mostrada=mostra,
                    cena=fonte['cena'], no_momento=bool(op['clipe']), limitacoes=[*m['limitacoes'], *motivos]), linha, fonte
    return dict(id=item['id'], parte=item['parte'], clipe=None, quadro=None, peca_mostrada=False, limitacoes=[*m['limitacoes'], *motivos]), None, None


def miniaturas(itens):
    """Folha de contato da busca nova. A ordem é a dos candidatos e cada linha diz se a peça foi comprovada no desenho."""
    try:
        wads = render.campeoes()
        pedido = [{k: x.get(k) for k in ('id', 'parte', 'implementacao', 'momento')} | dict(onde=(x.get('evidencia') or {}).get('localizacao')) for x in itens]

        def gerar():
            fichas, linhas, fontes = [], [], []
            for x in itens:
                ficha, linha, fonte = _miniatura(x, wads)
                fichas.append(ficha)
                if linha:
                    linhas.append(linha)
                    ficha['linha'] = len(linhas)
                    linha['nome'] = f"{len(linhas)}. {linha['nome']}"
                    fontes.append(fonte)
            if not linhas:
                raise ValueError('nenhum candidato pôde ser desenhado: ' + '; '.join(m for f in fichas for m in f['limitacoes'][-1:]))
            # Uma escala só espremeria a peça pequena ao lado da grande. Cada linha tem a sua.
            folhas = [prancha.montar([l], 'neutro', 240, None)[0] for l in linhas]
            im = Image.new('RGB', (max(f.width for f in folhas), sum(f.height for f in folhas)), '#12151C')
            y = 0
            for f in folhas:
                im.paste(f, (0, y))
                y += f.height
            return im, None, fontes, dict(itens=fichas)
        info, img, dados, cache = _guardada(['miniaturas', pedido, sorted({str(wads[resolver(x['id'])['wad']]) for x in itens})], gerar)
        return dict(estado='ok', imagem=str(img), detalhes=str(dados), cache=cache, itens=info['itens'], comprovadas=sum(x['peca_mostrada'] for x in info['itens']),
                    limitacoes=[*render.LIMITES, 'Cada linha tem escala própria. Vale o número junto do nome.'])
    except FALHAS as exc:
        return dict(estado='indisponível', motivo=str(exc) or 'dados ausentes para a pose', imagem=None)


def renderizar(ids, vistas='todas', acao=None, foco=None, amostras=3, isolar=False, esqueleto=False, quadros=None):
    """Foco anatômico, osso exato ou material:NOME. A ordem dos IDs define a ordem das linhas.

    Com osso, quadro em que a peça está oculta ou encolhida sai da prancha e entra em limitacoes. Se nenhum sobra, o estado é indisponível."""
    try:
        ids = [ids] if isinstance(ids, str) else list(ids)
        vistas = angulos.expandir('frente,costas,lado,3q,jogo' if vistas == 'todas' else vistas)
        quadros = [int(q) for q in quadros.split(',')] if isinstance(quadros, str) else quadros
        if quadros and (not acao or acao == 'bind'):
            raise ValueError('quadros requer --acao com o clipe')
        n = amostras if acao and acao != 'bind' and not quadros else None
        if not ids or (n is not None and n < 1) or len(ids)*len(vistas)*(len(quadros or ()) or n or 1) > 80:
            raise ValueError('use pelo menos uma referência e de 1 a 80 imagens por prancha')
        if isolar and not foco:
            raise ValueError('isolar requer o nome do osso ou material:NOME')
        material = foco.removeprefix('material:') if foco and foco.startswith('material:') else None
        areas = {None, 'ombros', 'cabeca', 'tronco', 'braco_esquerdo', 'braco_direito', 'ombro_esquerdo', 'ombro_direito'}
        if material is not None and (esqueleto or not material):
            raise ValueError('informe material:NOME sem esqueleto ou um osso exato com esqueleto')
        if material or (foco in areas and not isolar and not esqueleto):
            r = render.renderizar(*ids, vistas=vistas, clipe=acao, amostras=n, quadros=quadros, tamanho=320,
                                  foco=None if material else foco, material=material)
        else:
            op = dict(vistas=vistas, clipe=acao, quadros=quadros, fase=None, video=False,
                      amostras=n, foco=foco, isolar=isolar, esqueleto=esqueleto)
            r = _prancha(ids, op)
        if n and r['estado'] == 'ok':
            r['sincronia'] = 'Amostras uniformes por clipe, alinhadas por fase aproximada, sem sincronismo de eventos.'
        return r
    except FALHAS as exc:
        return dict(estado='indisponível', motivo=str(exc) or 'dados ausentes para a pose', imagem=None)
