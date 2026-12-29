"""Rosto em movimento: `./f rosto NOME [clipes]`. Boca que não atua, estala, não casa com o ciclo seguinte ou bate no peito.

A maioria das skins da Riot nem mexe a mandíbula; criatura com boca grande precisa atuar, e boca em piloto automático se nota
(a mesma onda em todos os clipes, mastigando depois de morta). Fotografa cada clipe no quadro de boca mais fechada e mais aberta.
"""
import sys
from types import SimpleNamespace
import numpy as np
from .esqueleto import orto

DESTINO = {'idle': 'idle1', 'run': 'run', 'runfast': 'run_fast', 'trans_to_run': 'run', 'trans_to_run_fast': 'run_fast'}


def graus_da_boca(E, W, mandibula='Jaw', cabeca='Head'):
    """Graus que a mandíbula abre em relação ao repouso, por quadro."""
    h, j = E.id(cabeca), E.id(mandibula)
    R = np.swapaxes(orto(W[:, h] @ E.inv[h]), 1, 2) @ orto(W[:, j] @ E.inv[j])
    return np.degrees(np.arctan2(R[:, 2, 1] - R[:, 1, 2], R[:, 1, 1] + R[:, 2, 2]))


def abertura(m, clipe):
    return graus_da_boca(m.E, m.matrizes(clipe) @ m.E.bind)


def levantar_queixo(a, pele, queixo, peito, vis=None, ciclo=False, sempre=(), maximo=26., voltas=5, limite=.012):
    """Quem urra joga a cabeça para trás. Onde a boca aberta enterra o queixo no peito, pescoço e cabeça sobem até `maximo` graus,
    com rampa suave; o que ainda sobrar sai da abertura da boca, que nunca perde mais da metade. -> graus que a cabeça subiu"""
    from .contato import Corpo, fundo
    from .esqueleto import suavizar
    n, sobe, fecha = a.n, np.zeros(a.n), np.zeros(a.n)
    W0, solta = a.W.copy(), .5 * np.maximum(graus_da_boca(a.E, a.W), 0)

    def topo(x):                                                       # nunca abaixo do que o quadro pede, sem degrau
        k = np.abs(np.arange(-7, 8))
        y = np.pad(x, 7, mode='wrap' if ciclo else 'edge')
        return np.maximum(suavizar(np.max([y[i:i + n] * (.5 + .5 * np.cos(np.pi * k[i] / 8)) for i in range(15)], 0), 1.5, ciclo), 0)
    for _ in range(voltas):
        a.W = W0.copy()
        u = topo(sobe)
        a.girar_local(a.c['pescoco'], (1, 0, 0), -.45 * u)
        a.girar_local(a.c['cabeca'], (1, 0, 0), -.55 * u)
        a.mandibula(-np.minimum(topo(fecha), solta))
        d = fundo(Corpo(pele, a.W, peito, vis, sempre).medir(pele.posar(a.W, queixo))[1])
        if d.max() < limite:
            break
        falta = np.where(d > .6 * limite, d * 330, 0)                  # 1 cm no queixo = uns 3 graus na nuca
        cabe = np.minimum(falta, maximo - np.minimum(sobe, maximo))
        sobe, fecha = sobe + cabe, np.minimum(fecha + falta - cabe, solta)
    return u


def rosto(proj, a):
    from .contato import Corpo, Pele, fundo
    from .imagens import Modelo, folha
    m, o = Modelo(proj, a.modelo), Modelo(proj, a.modelo, True)
    s, cfg = Pele(m), proj.cfg['colisao']
    todos = {c: abertura(m, c) for c in proj.anims(a.modelo)}
    clipes = [proj.nome_anim(c, a.modelo) for c in a.clipes] or list(todos)
    inteiro = {r: k for k, r in proj.anims(a.modelo).items()}
    ciclos = {n: inteiro[r] for n, r in proj.curtos(a.modelo).items()}
    curtos = {c: nome for nome, c in ciclos.items()}
    tr = cfg['partes'].get('tronco')
    queixo, peito = s.parte('^Jaw$', cfg.get('sempre')), s.parte(tr['ossos'], tr.get('submesh')) if tr else []
    print(f'{"clipe":34s}{"boca (graus)":>14s}{"maior passo":>13s}{"queixo no peito":>17s}  avisos      (a Riot: abre no original)')
    ruins, pedir = 0, []
    for c in clipes:
        b, r, av = todos[c], abertura(o, c), []
        passo = np.abs(np.diff(b)).max() if len(b) > 1 else 0
        if len(b) > 12 and np.ptp(b) < 2:
            av.append('parada')
        if passo > 24:
            av.append('estala')
        fim = c.rsplit('_to', 1)
        d = todos.get(ciclos.get(DESTINO.get(fim[1].strip('_')))) if len(fim) == 2 else None
        if d is not None and np.abs(d - b[-1]).min() > 5:
            av.append(f'emenda a {np.abs(d - b[-1]).min():.0f}° do ciclo')
        if c.endswith('death') and np.ptp(b[-max(3, len(b) // 12):]) > 1.5:
            av.append('mexe depois de morto')
        f = 0.
        if len(queixo) and len(peito):
            W = m.matrizes(c) @ m.E.bind
            vis = m.mostra(c, range(len(W)))
            f = float(fundo(Corpo(s, W, peito, vis, cfg.get('sempre', ())).medir(s.posar(W, queixo))[1] * s.visto(W, queixo, vis)).max() * 100)
            if f > 3:
                av.append('queixo afunda')
        ruins += bool(av)
        print(f'{curtos[c]:34s}{b.min():6.0f} a{b.max():4.0f}{passo:12.0f}°{f:14.1f} cm  {", ".join(av):34s}{f"{np.ptp(r):.0f}°" if np.ptp(r) > 1 else ""}')
        pedir.append(f'{c}:{int(b.argmin())},{int(b.argmax())}')
    print(f'{len(clipes)} clipes, {ruins} com aviso')
    if a.fotos:
        folha(proj, SimpleNamespace(clipes=pedir[:a.fotos], modelo=a.modelo, original=False, contra=False, vistas='frente', px=280, escala=.8, foco='Head', saida=proj.trabalho / 'rosto.png'))
    if a.exigir and ruins:
        sys.exit(1)
