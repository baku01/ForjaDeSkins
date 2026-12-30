"""`./f ver NOME CLIPE`: uma volta do ciclo. Gera só o clipe, desenha na câmera do jogo, mede e conta a volta quando SAI diferente:
o .anm, ou o que a --etapa gravou. Em trabalho/voltas/fala-N/<modelo>/<nome>/<n>/; só pedido ou veredito que não aprova zera."""
import ast
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

from . import assinaturas, conferir, construcao, estado, ficha, medida_clipe, projeto as pj, tamanhos
from .estudo import categoria
from .ver_folha import copia, folha, gravar

TETO = 3                                    # voltas por clipe e por fala do dono


def _pasta(p, modelo, nome):
    """Onde ficam as voltas. O número da fala sobe a cada pedido do dono e a cada veredito dele que não aprova."""
    f = p.pasta / 'estado.json'
    e = json.loads(f.read_text(encoding='utf8')) if f.is_file() else {}
    falas = len(e.get('pedidos', [])) + sum(v['juizo'] != 'aprovado' for v in e.get('vereditos', []))
    return p.trabalho / 'voltas' / f'fala-{falas}' / modelo / nome


def constantes(f):
    """{'INTENCAO': ..., 'CRITERIOS': [...]} se o arquivo declara as duas, lidas sem rodar. Senão None."""
    try:
        r = {t.id: ast.literal_eval(x.value) for x in ast.parse(f.read_bytes()).body if isinstance(x, ast.Assign)
             for t in x.targets if getattr(t, 'id', None) in ('INTENCAO', 'CRITERIOS')}
    except ValueError:
        raise SystemExit(f'{f.name}: escreva INTENCAO e CRITERIOS como texto direto, sem conta nem nome') from None
    return r if r.get('INTENCAO') and r.get('CRITERIOS') else None


def _congeladas(pasta, L):
    """As da primeira volta que as escreveu."""
    return next((c for n in range(1, len(L) + 1) if (c := constantes(pasta / str(n) / 'fonte.py'))), None)


def _rascunhos(p, arq):
    os.environ['FORJA_PROJETO'], sys.path[:0] = str(p.pasta), [str(p.pasta)]           # o clipe importa o `comum` da skin
    return runpy.run_path(str(arq)).get('RASCUNHOS') or []


def _marcas(p):
    return {f.relative_to(p.pacote).as_posix(): f.stat().st_ctime_ns for f in estado._arquivos(p.pacote) if not f.name.startswith('.')}


def _ler(d):
    return {f.relative_to(d).as_posix(): f.read_bytes() for f in sorted(d.rglob('*')) if f.is_file()}


def _rodar(p, etapa, clipe, rel, letra, params):
    """Uma rodada da etapa. -> {arquivo do pacote: bytes}: de um clipe, o .anm dele; sem `rel`, tudo o que ela regravou."""
    env = {**os.environ, 'PYTHONPATH': str(pj.RAIZ), 'FORJA_PROJETO': str(p.pasta), 'FORJA_RASCUNHO': '',
           'FORJA_CLIPES': clipe if rel and (p.pasta / 'clipes' / f'{clipe}.py').is_file() else '',
           'FORJA_PARAMS': json.dumps(params) if params else ''}
    marcas = _marcas(p)
    x = subprocess.run([sys.executable, str(p.pasta / etapa)], cwd=pj.RAIZ, env=env, capture_output=True, text=True, errors='replace')
    if x.returncode:
        raise SystemExit('\n'.join([*(x.stdout + x.stderr).strip().splitlines()[-12:], f'{etapa} falhou: não conta volta']))
    for linha in re.findall(r'^aviso: .*', x.stdout, re.M):                # só o que a etapa avisa, não a saída toda
        print(f'{letra}: {linha}' if letra else linha)
    alvo = rel and p.no_pacote(rel).relative_to(p.pacote).as_posix()
    gravou = [f for f, m in _marcas(p).items() if marcas.get(f) != m and alvo in (None, f)]
    if not gravou:
        oque = f'{clipe} ({alvo}): ela ou clipes/{clipe}.py precisa gravá-lo, deste modelo' if rel else 'nada no pacote'
        raise SystemExit(f'{etapa} não gravou {oque}. Não conta volta')
    return {f: (p.pacote / f).read_bytes() for f in sorted(gravou)}


def gerar(p, etapa, clipe, rel, variantes):
    """Roda a etapa uma vez por (letra, parâmetros); o pacote fica com a última. Se uma falha, ele volta ao que era."""
    antes = assinaturas.pacote(p.pasta)
    with pj.temporaria('ver') as t:
        copia_dele = Path(t) / 'pacote'
        if p.pacote.is_dir():
            pj.clonar(p.pacote, copia_dele)
        try:
            r = {letra: _rodar(p, etapa, clipe, rel, letra, params) for letra, params in variantes}
        except BaseException:
            shutil.rmtree(p.pacote, ignore_errors=True)
            if copia_dele.is_dir():
                shutil.move(copia_dele, p.pacote)
            raise
    estado.parcial(p.pasta, etapa, antes)
    return r


def _versoes(L, versao):
    """(volta, letra, arquivos) de tudo o que está guardado, a volta mais nova primeiro. A letra '' de uma volta de rascunhos é o PARAMS."""
    todas = ((n, x) for n in range(len(L), 0, -1) for x in [*L[n - 1]['letras'], ''])
    return ((n, x, a) for n, x in todas if (a := _ler(versao(n, x))))


def _em_uso(p, L, versao):
    """[volta, letra] cujos arquivos são os que o pacote tem agora; [0, ''] se nenhuma."""
    tem = lambda f, x: (p.pacote / f).is_file() and (p.pacote / f).read_bytes() == x
    return next(([n, letra] for n, letra, a in _versoes(L, versao) if all(tem(*i) for i in a.items())), [0, ''])


def _ficha(p, clipe, modelo):
    try:
        return ficha.ficha(p, clipe, modelo)
    except (Exception, SystemExit) as e:                              # noqa: BLE001  há clipe que a ficha não alcança: a volta segue
        print(f'sem ficha: {str(e)[:120]}')


def _juiz(p, a, clipe, pasta, L, versao):
    valem = _congeladas(pasta, L)
    if not valem:
        raise SystemExit('nenhuma volta guardou INTENCAO e CRITERIOS: escreva as duas no arquivo do clipe ou da etapa e rode `ver` de novo')
    quais = [versao(len(L), x) for x in L[-1]['letras']]
    if not quais and L[-1]['contra'][0]:                                  # só o que de fato estava em uso: nada se supõe
        quais = [versao(*L[-1]['contra']), versao(len(L), '')]
    if len(quais) < 2:
        raise SystemExit('só há uma versão: não há o que comparar. Passou nos critérios e nada bloqueia? Pare')
    print(f'INTENCAO: {valem["INTENCAO"]}', *(f'CRITERIO {i}: {x}' for i, x in enumerate(valem['CRITERIOS'], 1)), sep='\n')
    dados, chave = _ficha(p, clipe, a.modelo), []
    for i, ordem in enumerate((quais, quais[::-1]), 1):
        linhas = [(f'versao {k}', _ler(x)) for k, x in enumerate(ordem, 1)]
        print(f'folha {i}: {folha(p, a.modelo, clipe, linhas, p.trabalho / f"juiz_{i}.png", dados, a.px, a.etapa in ("01", "02"))}')
        chave.append(f'folha {i}: ' + ', '.join(f'{k}=volta {x.parent.name} {x.name}' for k, x in enumerate(ordem, 1)))
    print('só para você, não mande ao juiz: ' + '; '.join(chave))


def _ficar(p, a, nome, etapa, clipe, arq, L, versao):
    """Repõe no pacote os bytes guardados, sem rodar nada. A fonte só volta se for do clipe: a etapa é de todos."""
    m = re.fullmatch(r'(\d+)([A-C]?)', a.fica.upper())
    n, letra = (int(m[1]), m[2]) if m else (0, '')
    if not 1 <= n <= len(L) or (letra not in L[n - 1]['letras'] or not letra) and (letra or L[n - 1]['letras']):
        raise SystemExit(f'--fica pede uma volta de 1 a {len(L)}, com a letra se ela foi de rascunhos (1B)')
    antes = assinaturas.pacote(p.pasta)
    gravar(p.pacote, _ler(versao(n, letra)))
    estado.parcial(p.pasta, etapa, antes)
    daquela = versao(n, letra).parent / 'fonte.py'
    print(f'{nome}: em uso a volta {n}{letra}, no pacote')
    if not a.etapa and arq.is_file():
        if arq.read_bytes() != daquela.read_bytes():
            guardada = daquela.parents[1] / f'antes-{len(list(daquela.parents[1].glob("antes-*.py"))) + 1}.py'
            shutil.copy(arq, guardada)
            shutil.copy(daquela, arq)
            print(f'clipes/{arq.name} voltou ao dela; o de agora ficou em {guardada}')
    else:
        print(f'a fonte é partilhada e não foi tocada: o `construir` grava o que ela faz hoje. A daquela volta está em {daquela}')
    if letra:
        print(f'ponha no PARAMS do arquivo, senão o `construir` volta ao de antes: {_rascunhos(p, daquela)["ABC".index(letra)]}')


def comando(p, a):
    clipe = a.clipe or (a.etapa and next((c for c in sorted(p.anims(a.modelo), key=len) if categoria(c) == 'parado'), None))
    if not clipe:
        raise SystemExit('diga o clipe: ./f ver NOME CLIPE')
    arq = p.pasta / 'clipes' / f'{clipe}.py'
    num = a.etapa or '03'
    etapa = next((e for e in p.cfg['etapas'] if e.startswith(num)), None)
    if not etapa:
        raise SystemExit(f'não há etapa {num} em ' + ', '.join(p.cfg['etapas']))
    completo = p.nome_anim(clipe, a.modelo)                             # nome errado para aqui, antes de gerar
    rel = None if a.etapa else p.anims(a.modelo)[completo]
    if rel and arq.is_file() and arq not in estado._dependencias(p.pasta, etapa):
        raise SystemExit(f'{etapa} não percorre clipes/, e {arq.name} não rodaria. Ponha nela o laço de modelos/skin/03_animacao.py: '
                         "for f in sorted((P.pasta / 'clipes').glob('[!_]*.py'))")
    fonte = p.pasta / etapa if a.etapa or not arq.is_file() else arq
    nome = f'etapa_{a.etapa}' if a.etapa else clipe                     # o teto é por clipe ou por etapa
    pasta = _pasta(p, a.modelo, nome if a.etapa else completo)
    indice = pasta / 'indice.json'
    L = json.loads(indice.read_text(encoding='utf8'))['voltas'] if indice.is_file() else []
    versao = lambda n, letra: pasta / str(n) / (letra or 'saida')

    if a.juiz:
        return _juiz(p, a, clipe, pasta, L, versao)
    if a.fica:
        return _ficar(p, a, nome, etapa, clipe, arq, L, versao)
    em_uso = _em_uso(p, L, versao)
    if len(L) >= TETO:
        n, letra = em_uso
        print(f'{nome}: as {TETO} voltas desta fala acabaram, nada foi gerado. Em uso: {f"volta {n}{letra}" if n else "nenhuma delas"}.',
              f'Mostre ao dono: {pasta / str(n or len(L)) / "imagem.png"}. Só fala nova dele abre outras.', sep='\n')
        return

    agora = constantes(fonte)                                           # escrita errada para antes de gastar volta
    variantes = [('', None)]
    if a.rascunhos:
        R = _rascunhos(p, arq) if arq.is_file() and rel else []
        if not 1 <= len(R) <= 3:
            raise SystemExit(f'--rascunhos pede de 1 a 3 em RASCUNHOS = [dict(...), ...] no arquivo do clipe; há {len(R)}')
        variantes = [*zip('ABC', R), ('', None)]                        # por último o do arquivo: pacote e fonte não divergem
    saidas = gerar(p, etapa, clipe, rel, variantes)
    padrao = saidas.pop('') if a.rascunhos else None
    letras, feito = ''.join(saidas), list(saidas.values())
    if a.rascunhos:                                                     # a mesma folha de rascunhos de novo
        igual = next(([i, ''] for i, v in enumerate(L, 1) if [_ler(versao(i, x)) for x in v['letras']] == feito), None)
    else:                                                               # igual a QUALQUER versão guardada não conta
        igual = next(([n, x] for n, x, guardado in _versoes(L, versao) if guardado == saidas['']), None)
    n, qual = igual or [len(L) + 1, '']
    dados, medidas = _ficha(p, clipe, a.modelo), {}
    if not igual:
        shutil.rmtree(pasta / str(n), ignore_errors=True)               # sobra de uma tentativa que quebrou
        for letra, arquivos in [*saidas.items(), *([('', padrao)] if padrao else [])]:
            gravar(versao(n, letra), arquivos)
        L.append(dict(letras=letras, contra=em_uso))
        shutil.copy(fonte, pasta / str(n) / 'fonte.py')
    for letra, arquivos in saidas.items():
        if rel:                                                         # a medida é do movimento: malha, textura e efeito não têm
            with copia(p, arquivos) as v:
                erros, avisos = conferir.do_clipe(v, a.modelo, completo)       # o que o empacotar diria deste clipe
                empacotar = [dict(nome='pacote', estado=e, texto=x) for e, de in (('bloqueia', erros), ('nota', avisos)) for x in de]
                medidas[letra] = empacotar + medida_clipe.medir(v, clipe, dados, a.modelo)
    c, b = L[n - 1]['contra'] if em_uso == [n, qual] else em_uso
    linhas = [('Riot', None)] + ([(f'volta {c}{b}', _ler(versao(c, b)))] if c and [c, b] != [n, qual] else [])
    linhas += [(x or (f'volta {n}{qual}' if igual else f'nova (volta {n})'), arquivos) for x, arquivos in saidas.items()]
    imagem = folha(p, a.modelo, clipe, linhas, p.trabalho / 'ver.png' if igual else pasta / str(n) / 'imagem.png', dados, a.px, num < '03')
    if not igual:
        shutil.copy(imagem, p.trabalho / 'ver.png')
    indice.write_text(json.dumps(dict(voltas=L)), encoding='utf8')

    print(f'{nome}: volta {len(L)} de {TETO}' + (f' (saiu igual à volta {n}{qual}: não conta)' if igual else ''))
    for letra, M in medidas.items():
        ruins = [x for e in ('bloqueia', 'nota') for x in M if x['estado'] == e]
        texto = '; '.join(('BLOQUEIA ' if x['estado'] == 'bloqueia' else '') + x['texto'] for x in ruins[:3])
        nao = ', '.join(dict.fromkeys(x['nome'] for x in M if x['estado'] == 'nao_sei'))
        for linha in filter(None, (texto or (not nao and 'nada bloqueia nem pede nota'), nao and f'não sei medir: {nao}')):
            print((f'{letra}: ' if letra else '') + linha)
    print(f'imagem (de cima para baixo: {", ".join(x for x, _ in linhas)}): {p.trabalho / "ver.png"}')
    if a.etapa == '01':
        tamanhos.mostrar(p, a.modelo)
    if a.etapa == '02' and not (fora := construcao._pintura(p)):         # a mesma medida que o construir diz
        print('pintura: não deu para medir, julgue na imagem' if fora is None else 'pintura: nenhuma medida fora da faixa da Riot')
    if num == '04':
        print('partícula não aparece nesta folha: julgue o efeito em ./f vfx')
    if not (valem := _congeladas(pasta, L)):
        print(f'sem INTENCAO e CRITERIOS: escreva as duas em {fonte.name}')
    elif valem != agora:
        print('INTENCAO/CRITERIOS mudaram: valem os da primeira volta que os teve')
    de_novo = f'./f ver {p.nome} {clipe}' + (f' --etapa {num}' if a.etapa else '')
    cego = any(x['estado'] == 'nao_sei' for M in medidas.values() for x in M)
    fim = 'O que não sei medir, confira na imagem antes de parar' if cego else 'Passou nos critérios e nada bloqueia: pare'
    fim += '; critério que não passou e volta sobrando: corrija'
    print('abra a imagem.', f'Ficar com uma: {de_novo} --fica {n}{letras[0]}' if letras else f'Piorou? {de_novo} --fica N. {fim}')
