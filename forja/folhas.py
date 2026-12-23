"""Folhas que um modelo de IA consegue ler. Imagem grande demais chega a ele encolhida, com quadro ilegível: aqui o que não cabe vira outra página."""
from pathlib import Path
import numpy as np
from PIL import Image

LADO = 1700                                                            # px: acima disto a imagem chega reduzida a quem olha
AMOSTRA = 12                                                           # quadros por clipe quando ninguém diz quais


def limpo(txt):
    """Sem acento: a fonte que vem no Pillow não tem todos"""
    import unicodedata
    return unicodedata.normalize('NFKD', txt).encode('ascii', 'ignore').decode()


def colunas(px):
    """Quantas células de `px` cabem lado a lado"""
    return max(1, LADO // px)


def tira(ims, fundo=(0, 0, 0)):
    """Imagens do mesmo tamanho, lado a lado"""
    s = Image.new('RGB', (sum(x.width for x in ims), max(x.height for x in ims)), fundo)
    x = 0
    for i in ims:
        s.paste(i, (x, 0))
        x += i.width
    return s


def pilha(ims, fundo=(0, 0, 0)):
    """Imagens uma embaixo da outra"""
    s = Image.new('RGB', (max(x.width for x in ims), sum(x.height for x in ims)), fundo)
    y = 0
    for i in ims:
        s.paste(i, (0, y))
        y += i.height
    return s


def fatias(x, n):
    return [x[i:i + n] for i in range(0, len(x), n)]


def espalhados(n, quantos=AMOSTRA):
    """Quadros espalhados por igual, com o primeiro e o último"""
    return sorted(set(np.linspace(0, n - 1, min(n, quantos)).round().astype(int).tolist()))


def quadros(texto, n, clipe, teto=None):
    """'0,4,8' ou '3-12' -> lista. Quadro que não existe é erro, nunca outro quadro calado."""
    r = []
    for x in texto.split(','):
        a, _, b = x.partition('-')
        try:
            r += range(int(a), int(b) + 1) if b else [int(a)]
        except ValueError:
            raise SystemExit(f'{clipe}: não entendi os quadros {texto!r}. Use {clipe}:0,4,8 ou {clipe}:3-12') from None
    fora = [x for x in r if not 0 <= x < n]
    if fora or not r:
        raise SystemExit(f'{clipe} vai do quadro 0 ao {n - 1}; pedido: {texto}')
    return r


def gravar(saida, blocos):
    """Empilha blocos (cada um inteiro numa página só) em quantas páginas precisar e diz o que abrir. -> [caminhos]"""
    saida = Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    for v in saida.parent.glob(f'{saida.stem}.p[0-9]*{saida.suffix}'):   # página que sobrou de uma folha maior
        v.unlink()
    P, alto = [[]], 0
    for b in blocos:
        if P[-1] and alto + b.height > LADO:
            P.append([])
            alto = 0
        P[-1].append(b)
        alto += b.height
    R = []
    for i, p in enumerate(P):
        q = saida if not i else saida.with_name(f'{saida.stem}.p{i + 1}{saida.suffix}')
        im = pilha(p)
        im.save(q)
        R.append(q.resolve())
        print(f'imagem{f" {i + 1} de {len(P)}" if len(P) > 1 else ""}: {q.resolve()} ({im.width}x{im.height})' + (': maior que o legível, use --px menor' if max(im.size) > LADO + 60 else ''))
    print('abra e olhe' + (' todas' if len(P) > 1 else '') + ' antes de falar do resultado')
    return R
