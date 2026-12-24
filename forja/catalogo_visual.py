"""Pranchas por fase do clipe. O detalhe usa o osso indicado e seus descendentes."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from .base import cor, ver
from .referencias import angulos, prancha, render
from .referencias.busca import resolver


def _vista(f, ficha, aspecto, vis, E, X, vista, ramo, pesos, isolar, esqueleto):
    giro, inc = np.radians(angulos.angulo(vista))
    G = np.eye(4)
    G[:2, :2] = [[np.cos(giro), -np.sin(giro)], [np.sin(giro), np.cos(giro)]]
    pose = G @ X
    K = cor.Corpo(f, aspecto, vis, dict(E=E, X=pose, nome='clipe'), 400, inc, resolucao=480)
    if K.pose != 'clipe':
        raise ValueError('pose inválida para a malha')
    if isolar:
        selecionados = pesos[K.F].mean(axis=1) >= .5
        manter = selecionados[K.ft]
        if not manter.any():
            raise ValueError('nenhum triângulo visível com peso médio de 50% no ramo')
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
        a, b = P.min(0)-32, P.max(0)+32
        caixa = tuple(np.r_[a, b].round().astype(int))
        if (b-a).max() > 4096:
            raise ValueError('ramo fora da escala do corpo')
    cores = prancha.cores(im.crop(caixa))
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
                largura_m=im.width*fator, altura_m=im.height*fator, vista=vista), cores, d['falta']


def _detalhe(ref, wad, op):
    f = render.Fonte(wad)
    try:
        ficha = cor.Ficha(f, ref['ch'], ref['skin'])
        C, aspecto = ficha.grafo(), ficha.aspecto()
        mostra, some = ficha.comeco(ficha.formas(C))
        E, c, quadros, poses, meta = render._poses(f, ficha, C, aspecto, op)
        ramo, pesos = [], None
        if op['foco']:
            from .catalogo_partes import _grupos
            raiz = E.id(op['foco'])
            ramo = next((c for c, _b, _ in _grupos(E) if c[0] == raiz and len(c)>1), None)
            if ramo is None:
                ramo = E.descendentes(raiz)
            malha = cor.ler_malha(f.arq(aspecto['skn']))
            indices = E.infl[np.minimum(malha['b'], len(E.infl)-1)]
            pesos = (malha['v']['w'] * np.isin(indices, ramo)).sum(axis=1)
        linhas, faltas = [], set()
        for q, X in zip(quadros, poses):
            vis = ver._vis(ficha, c, q, some, mostra) if c else lambda h: h in mostra or h not in ficha.esconde() | some
            legenda = f"{meta['clipe']} · q{q}"
            if meta['fps']:
                legenda += f" · {1000*q/meta['fps']:.0f} ms"
            linha = dict(id=ref['id'], nome=ref['nome'], pose=legenda, vistas=[])
            for v in op['vistas']:
                item, cores, falta = _vista(f, ficha, aspecto, vis, E, X, v, ramo, pesos, op['isolar'], op['esqueleto'])
                linha['vistas'].append(item)
                linha.setdefault('cor', cores)
                faltas.update(falta)
            linhas.append(linha)
        if len(linhas) > 1:
            prancha.alinhar(linhas)
        return dict(id=ref['id'], pacote=str(wad), arquivos=f.lidos, quadros=quadros,
                    ossos=[E.nomes[j] for j in ramo], faltas=sorted(faltas), **meta), linhas
    finally:
        f.fecha()


def _prancha(ids, op):
    refs = [resolver(i) for i in ids]
    wads = render.campeoes()
    chave = render.chave([refs, op, render._versao(), render.hash_de(Path(__file__).read_bytes()),
                          [str(wads[r['wad']]) for r in refs]])
    pasta = render.CACHE / 'componentes' / chave
    pasta.mkdir(parents=True, exist_ok=True)
    img, dados = pasta/'prancha.png', pasta/'dados.json'
    info = None
    if dados.exists() and img.exists():
        try:
            anterior = json.loads(dados.read_text())
            if render._valido(anterior) and anterior['sha256'] == render.hash_de(img.read_bytes()):
                info = anterior
        except (ValueError, KeyError, OSError):
            pass
    cache = info is not None
    if not cache:
        fontes, linhas = [], []
        for ref in refs:
            fonte, itens = _detalhe(ref, wads[ref['wad']], op)
            fontes.append(fonte)
            linhas.extend(itens)
        im, escala = prancha.montar(linhas, 'neutro', 320, op['foco'])
        with TemporaryDirectory(dir=pasta) as tmp:
            t = Path(tmp)
            im.save(t/img.name)
            info = dict(fontes=fontes, op=op, px_por_m=escala, sha256=render.hash_de((t/img.name).read_bytes()))
            (t/dados.name).write_text(render._json(info))
            (t/img.name).replace(img)
            (t/dados.name).replace(dados)
    limites = list(render.LIMITES)
    if op['isolar']:
        limites.append('Isolamento aproximado por peso médio de pelo menos 50% no ramo do osso.')
    if op['esqueleto']:
        limites.append('Ossos sobrepostos sem teste de profundidade. A caixa da malha pode cortar juntas.')
    return dict(estado='ok', imagem=str(img), detalhes=str(dados), cache=cache, limitacoes=limites,
                patch=refs[0]['patch'], referencias=[{k: v for k, v in f.items() if k != 'arquivos'} for f in info['fontes']])


def renderizar(ids, vistas='todas', acao=None, foco=None, amostras=3, isolar=False, esqueleto=False):
    """Foco anatômico, osso exato ou material:NOME. A ordem dos IDs define a ordem das linhas."""
    try:
        ids = [ids] if isinstance(ids, str) else list(ids)
        vistas = angulos.expandir('frente,costas,lado,3q,jogo' if vistas == 'todas' else vistas)
        n = amostras if acao and acao != 'bind' else None
        if not ids or (n is not None and n < 1) or len(ids)*len(vistas)*(n or 1) > 80:
            raise ValueError('use pelo menos uma referência e de 1 a 80 imagens por prancha')
        if isolar and not foco:
            raise ValueError('isolar requer o nome do osso ou material:NOME')
        material = foco.removeprefix('material:') if foco and foco.startswith('material:') else None
        areas = {None, 'ombros', 'cabeca', 'tronco', 'braco_esquerdo', 'braco_direito', 'ombro_esquerdo', 'ombro_direito'}
        if material is not None and (esqueleto or not material):
            raise ValueError('informe material:NOME sem esqueleto ou um osso exato com esqueleto')
        if material or (foco in areas and not isolar and not esqueleto):
            r = render.renderizar(*ids, vistas=vistas, clipe=acao, amostras=n, tamanho=320,
                                  foco=None if material else foco, material=material)
        else:
            op = dict(vistas=vistas, clipe=acao, quadros=None, fase=None, video=False,
                      amostras=n, foco=foco, isolar=isolar, esqueleto=esqueleto)
            r = _prancha(ids, op)
        if n and r['estado'] == 'ok':
            r['sincronia'] = 'Amostras uniformes por clipe, alinhadas por fase aproximada, sem sincronismo de eventos.'
        return r
    except (ValueError, KeyError, OSError, StopIteration, SystemExit, RuntimeError, IndexError) as exc:
        return dict(estado='indisponível', motivo=str(exc) or 'dados ausentes para a pose', imagem=None)
