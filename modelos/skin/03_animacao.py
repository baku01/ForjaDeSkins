"""Animação: um arquivo por clipe em `clipes/`, com o nome curto dele. Sem arquivo, a animação da Riot já serve.

clipes/NOME.py:
  INTENCAO = 'uma frase'              CRITERIOS = ['até 3, que se veem ou se medem']
  PARAMS = dict(forca=1.)             RASCUNHOS = [dict(forca=.7), dict(forca=1.3)]     # opcional, para `./f ver --rascunhos`
  def fazer(base, ficha, **params):   # base = (T, R, S) da Riot; devolve (T, R, S)

`./f ver NOME CLIPE` roda só o clipe pedido; `./f construir` roda todos.
"""
import json
import os
import runpy

from comum import P
from forja import formatos as fm
from forja.atuacao import Cena
from forja.esqueleto import Esqueleto
from forja.ficha import ficha

so = os.environ.get('FORJA_CLIPES')                          # quais gravar; ler outro clipe da Riot é sempre livre
outros = json.loads(os.environ.get('FORJA_PARAMS') or '{}')  # parâmetros de um rascunho
E = Esqueleto(P.novo(P.rel('principal', 'skl')))
feitos = []
for arq in sorted((P.pasta / 'clipes').glob('[!_]*.py')):
    if so and arq.stem not in so.split(','):
        continue
    c = runpy.run_path(str(arq))
    rel = P.anims()[P.nome_anim(arq.stem)]
    T, R, S, fps, _ = fm.ler_anm(P.orig(rel), E.sk)
    try:
        numeros = ficha(P, arq.stem)
    except (Exception, SystemExit) as e:                     # clipe que a ficha não alcança: `fazer` recebe None
        print(f'{arq.stem}: sem ficha, {e}')
        numeros = None
    T, R, S = c['fazer']((T, R, S), numeros, **{**c.get('PARAMS', {}), **outros})
    for x in Cena.avisos:                                     # o `./f ver` repassa as linhas que começam por `aviso: `
        print(f'aviso: {arq.stem}: {x}')
    Cena.avisos.clear()
    fm.gravar_anm(P.saida(rel), T, R, S, E.sk, fps)
    feitos.append(arq.stem)
print('clipes gravados:', ', '.join(feitos) or 'nenhum, ficam as animações da Riot')
