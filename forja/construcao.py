"""Executa as etapas de um projeto, para a linha de comando e para as cópias que a decisão ensaia."""
import os
import subprocess
import sys
from pathlib import Path

from . import estado, operacao, projeto as pj


def construir(a):
    """Roda as etapas do skin.toml em ordem. `--etapa` roda só as escolhidas; `--desde`, uma e as seguintes."""
    p = pj.Projeto(a.projeto)
    E = p.cfg['etapas']
    if a.desde:
        i = next((i for i, e in enumerate(E) if a.desde in e), None)
        if i is None:
            raise SystemExit(f'nenhuma etapa com {a.desde!r} em ' + ', '.join(E))
        E = E[i:]
    if faltam := [x for x in a.etapa or [] if not any(x in e for e in E)]:
        raise SystemExit(f'nenhuma etapa com {", ".join(faltam)}. Há: ' + ', '.join(E))
    E = [e for e in E if not a.etapa or any(x in e for x in a.etapa)]
    olha = not (getattr(a, 'log', None) or a.rascunho) and p.cfg.get('modelo')     # a cópia que a decisão ensaia e o rascunho não são uma versão
    if olha:
        _trazer(p)
    with pj.temporaria('antes') as t:
        antes = Path(t) / 'pacote'
        if olha and p.pacote.is_dir():
            pj.clonar(p.pacote, antes)
        _etapas(a, p, E)
        pele = _mudou(p, antes) if antes.is_dir() else True
    if olha:
        if pele:
            _pintura(p)
        _varrer(p)
        _medidas(p)
        _recusa(p)
    print(f'próximo: ./f tela {p.nome} CLIPE:0,4,8   mostra o tamanho que ele tem no jogo, e ./f folha {p.nome} CLIPE:0,4,8 --contra, de perto e ao lado do original. Abra as imagens')


def _etapas(a, p, E):
    with operacao.operar(estado, p.pasta, 'construir', argumentos=[*E, *(['--rascunho'] if a.rascunho else []), *a.extra]) as op:
        for e in E:
            print('==', e, flush=True)
            antes = estado.comeca(p.pasta, e)
            r = subprocess.run([sys.executable, str(p.pasta / e), *a.extra], cwd=pj.RAIZ,
                               stdout=getattr(a, 'log', None),
                               env={**os.environ, 'PYTHONPATH': str(pj.RAIZ), 'FORJA_PROJETO': str(p.pasta),
                                    'FORJA_RASCUNHO': '1' if a.rascunho else '', **op.env()})
            if r.returncode:
                raise SystemExit(f'etapa {e} falhou ({r.returncode})')
            estado.construiu(p.pasta, e, antes, not (a.extra or a.rascunho))   # o portão só aceita etapa refeita inteira
            op.etapa(e)


def _mudou(p, antes):
    """O alcance do que se editou, medido: clipe ou peça que não era para mudar aparece aqui, e a edição que não entrou também. -> a pele mudou, de forma ou de pintura?"""
    from . import impacto
    try:
        L = impacto.mudou(p, antes)
    except (Exception, SystemExit) as e:                               # noqa: BLE001  é ajuda: quem confere a versão é a varredura
        L = [f'  não deu para medir: {type(e).__name__}: {str(e)[:200]}']
    print('esta construção mudou:' if L else 'nada mudou na malha, nas texturas nem nos clipes que o jogo toca', *L, sep='\n')
    return any(x.startswith(('  malha', '  pintura')) for x in L)


def _pintura(p):
    """A pintura contra a da Riot, em duas linhas no máximo. A parte sem desenho sai pelo nome: na média da skin inteira, o emblema e os dentes escondiam uma perna quase lisa."""
    try:
        from .base import colorimetria, cor, regua_cor
        Z, seu = colorimetria.padroes()['medidas'], cor.medir_projeto(p)
        fora = [(k, o_que, x) for M in regua_cor.GRUPOS.values() for k, (o_que, *_) in M.items() if seu.get(k) is not None and (z := Z.get(k, {}).get('todas')) and (x := regua_cor._na_regua(seu[k], z))['desvio']]
    except (Exception, SystemExit):                                    # noqa: BLE001  é ajuda, e pede a base e o jogo: sem eles a construção segue
        return
    if lisa := [f'{o_que} ({x["valor"]:.1f}; na Riot, de {x["faixa"][0]:.1f} a {x["faixa"][1]:.1f})' for k, o_que, x in fora if k.startswith('desenho_') and x['desvio'] < 0]:
        print(f'pintura quase sem desenho: {", ".join(lisa)}. Marque músculo, dobra e brilho com borda: skill pintar-textura-e-uv')
    if fora:
        print(f'cor: {len(fora)} medidas fora da faixa das skins da Riot. Quais, e o que fazer: ./f cor {p.nome}')


def _trazer(p):
    """Antes das etapas: animação que o jogo toca nesta skin e o projeto não tem ficaria sem conversão e sem conferência."""
    try:
        L = pj.trazer(p)
    except (SystemExit, OSError):
        return                                                         # sem o jogo aqui: a varredura diz o que não viu
    if L:
        print(f'trouxe do jogo {len(L)} animações que esta skin toca e o projeto não tinha: {", ".join(x.rsplit("/", 1)[-1] for x in L[:6])}{"..." if len(L) > 6 else ""}', flush=True)


def _medidas(p):
    """Uma linha com o que as medidas de clipe têm a dizer do conjunto, e outra se há golpes que são o mesmo."""
    from . import medida_clipe
    try:
        print(medida_clipe.resumo(p))
        if pares := medida_clipe.gemeos(p, p.anims()):
            print('; '.join(x['texto'] for x in pares[:2]) + (f' e mais {len(pares) - 2}' if pares[2:] else ''))
    except (Exception, SystemExit) as e:                               # noqa: BLE001  é nota: a construção segue
        print(f'resumo dos clipes não saiu: {type(e).__name__}: {str(e)[:200]}')


def _recusa(p):
    """Numa linha, o que o `empacotar` recusaria, com o clipe e o osso."""
    from .conferir import achar
    try:
        if erros := achar(p)[0]:
            print('o empacotar recusaria: ' + '; '.join(erros[:3]) + (f' e mais {len(erros) - 3}' if erros[3:] else ''))
    except (Exception, SystemExit) as e:                               # noqa: BLE001  é aviso: quem recusa é o empacotar
        print(f'não deu para ver o que o empacotar recusaria: {type(e).__name__}: {str(e)[:200]}')


def _mexidos(p):
    """Os rótulos, como a varredura os escreve, dos clipes cujo .anm já não é o da Riot. Osso novo não conta todos como mexidos."""
    mexido = lambda rel: (f := p.no_pacote(rel)).is_file() and f.read_bytes() != p.orig(rel).read_bytes()
    return {('' if m == 'principal' else m + ':') + p.nome_curto(n, m)
            for m, cfg in p.modelos().items() if 'animacoes' in cfg for n, rel in p.anims(m).items() if mexido(rel)}


def _varrer(p):
    """Depois das etapas: o que o jogo vai mostrar de errado, por causa. Não derruba a construção, que está feita. O que não foi visto fica dito, e a entrega cobra."""
    from . import integral, varredura
    try:
        r = integral.consultar(p.pasta)
        print(*(varredura.dizer(varredura.varrer(p), p.nome, mexidos=_mexidos(p)) if r['estado'] == 'ok' else [f'varredura inconclusiva, catálogo: {r["motivo"]}']), sep='\n')
    except (Exception, SystemExit) as e:                               # noqa: BLE001  defeito da varredura não pode passar por skin sem defeito
        print(f'varredura NÃO RODOU, e esta versão ficou sem conferência: {type(e).__name__}: {str(e)[:200]}')
