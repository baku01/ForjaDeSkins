"""Linha de comando: ./f <comando> <projeto> [opções]. `./f --help` lista tudo."""
import argparse
import os
import re
import shutil
import sys
import textwrap
import traceback
from pathlib import Path
from . import projeto as pj

SO_MEXIDOS = {'arcos', 'dorso', 'trajeto', 'pernas', 'movimento', 'qualidade'}      # sem clipe pedido, medem só o que não se move mais como na Riot


def diagnostico(a):
    ok = True
    for nome, f in (('Python', lambda: sys.version.split()[0]),
                    ('numpy e pillow', lambda: [__import__(m) for m in ('numpy', 'PIL')] and 'ok'),
                    ('núcleo Rust', lambda: __import__('forja.forja_nucleo') and 'ok'),
                    ('LoL', pj.pasta_do_jogo), ('Blender', pj.blender),
                    ('ffmpeg (vídeo, opcional)', lambda: shutil.which('ffmpeg') or 'ausente')):
        try:
            print(f'{nome:40s}', f())
        except (SystemExit, ImportError) as e:
            if not (a.instalacao and nome in ('LoL', 'Blender') and isinstance(e, SystemExit)):
                ok = False
            print(f'{nome:40s} FALTA: {e}')
    h = pj.hashes(baixar=False)
    print(f'{"dicionário de hashes":40s}', h if h.exists() else 'será baixado no primeiro `extrair`')
    livre = shutil.disk_usage(pj.RAIZ).free / 1e9
    print(f'{"disco livre":40s} {livre:.1f} GB' + ('  (ATENÇÃO: abaixo de 2 GB)' if livre < 2 else ''))
    sys.exit(not ok)


def iniciar(a):
    d = pj.SKINS / a.projeto
    if d.exists():
        raise SystemExit(f'{d} já existe. Para continuar nele: ./f estado situacao {a.projeto}')
    wad = pj.wad_do_campeao(a.wad or a.campeao)
    shutil.copytree(pj.RAIZ / 'modelos/skin', d)
    pasta = 'base' if a.skin == 0 else f'skin{a.skin:02d}'
    for p in d.rglob('*'):
        if p.is_file():
            p.write_text(p.read_text(encoding='utf8').replace('__CAMPEAO__', a.campeao.lower())
                         .replace('__WAD__', wad).replace('__NOME__', a.projeto)
                         .replace('__PASTA__', pasta).replace('__N__', str(a.skin)), encoding='utf8')
    from . import estado
    estado.gravar(d, estado.vazio(a.projeto))
    print(f'criado {d}\nregistre o pedido do dono com as palavras dele: ./f estado pedido {a.projeto} ID "fala"\npróximo: ./f extrair {a.projeto}   (copia do jogo só o que a skin usa)')


def extrair(a):
    from . import estado, operacao
    p = pj.Projeto(a.projeto)
    with operacao.operar(estado, p.pasta, 'extrair'):
        return pj.extrair(p)


def construir(a):
    """Roda as etapas do skin.toml em ordem. `--etapa` roda só as escolhidas; `--desde`, uma e as seguintes."""
    if getattr(a, 'acompanhar', False):
        from .acompanhamento import acompanhar
        return acompanhar(a)
    from .construcao import construir as faz
    return faz(a)


def ver(a):
    """Uma volta do ciclo: gera só o clipe, desenha, mede e conta."""
    from .ver import comando
    return comando(pj.Projeto(a.projeto), a)


def ficha(a):
    """Os números que o movimento novo respeita."""
    from .ficha import comando
    return comando(pj.Projeto(a.projeto), a)


def estudo(a):
    """As partes de ESTUDOS com um projeto resolvem pelo catálogo, como as outras comparações."""
    from .estudo import estudo as faz
    if a.parte in ESTUDOS and a.alvo:
        exigir_catalogo(pj.Projeto(a.alvo[0]), argparse.Namespace(comando='estudo', contra=True))
    return faz(a)


def blender(a):
    """Sem MCP: código no Blender em segundo plano, com foto e resumo da cena."""
    from .imagens import ponte
    cod = a.codigo or (Path(a.script).read_text(encoding='utf8') if a.script else '')
    r = ponte(a.cena, cod, a.script or '<codigo>', a.args, a.salvar, a.foto, a.vista)
    print(r['saida'], end='')
    if a.resumo or not cod:
        import json
        print(json.dumps(r['cena'], ensure_ascii=False, indent=1))
    if not r['ok']:
        raise SystemExit(r['erro'])


def testar(a):
    """Todos os `testes/teste_*.py`, ou só os pedidos. Lista escrita à mão deixava módulo novo de fora e quebrava no meio quando um nome não existia."""
    os.environ['FORJA_SEM_REDE'] = '1'                                                  # prova não baixa nada
    sys.path.insert(0, str(pj.RAIZ / 'testes'))
    import teste_base
    ha = [f.stem[6:] for f in sorted((pj.RAIZ / 'testes').glob('teste_*.py'))]
    so = {m.removeprefix('teste_'): t.split(',') if t else [''] for m, _, t in (x.partition(':') for x in a.modulo)}
    if fora := [m for m in so if m not in ha]:
        raise SystemExit(f"não há prova {', '.join(fora)}. Há: {', '.join(ha)}")
    ruins = 0
    for m in so or ha:
        L = [(n, g) for n, g in vars(__import__('teste_' + m)).items() if n.startswith('teste_') and callable(g) and g.__module__.rpartition('.')[2] == 'teste_' + m]
        if not L:
            print(f'fora daqui teste_{m}: roda à parte, como diz o topo do arquivo')
        quais = [(n, g) for n, g in L if any(t in n for t in so.get(m, ['']))]
        if L and not quais:
            raise SystemExit(f"nenhuma prova de {m} tem {' nem '.join(so[m])} no nome")
        ruins += sum(teste_base.uma(f'{m}: {n[6:]}', g).startswith('REPROVADO') for n, g in quais)
    if not so:
        import teste_forja
        teste_forja.no_jogo()
    if ruins:
        sys.exit(f'{ruins} testes reprovados')


def conferir_pedido(p, a):
    """Clipe ou modelo que não existe para aqui, com os nomes parecidos: nenhuma medida segue calada sem ele."""
    from . import virada
    modelo = getattr(a, 'modelo', 'principal')
    if modelo not in p.modelos():
        raise SystemExit(f'modelo {modelo!r} não existe no skin.toml. Há: ' + ', '.join(p.modelos()))
    if not p.anims(modelo):
        raise SystemExit(f'{p.nome} ainda não tem os arquivos do jogo: rode ./f extrair {p.nome}')
    pre = getattr(a, 'prefixo', None) or ''
    for c in [*(getattr(a, 'clipes', None) or ()), *([a.clipe] if getattr(a, 'clipe', None) else ())]:
        nome = virada.separar(c.partition(':')[0])[0]
        if nome != 'bind':
            try:
                p.nome_anim(nome, modelo)
            except SystemExit:
                if pre and pre + nome in p.anims(modelo):
                    continue
                if a.comando not in MOSTRAM:
                    raise
                pj.ProjetoExportado(p.pasta, leitura=True).nome_anim(nome, modelo)


def so_mexidos(p, a):
    """Sem clipe pedido, deixa de fora o que é igual ao da Riot. Dizer que é igual já é comparar: roda depois de `exigir_catalogo`."""
    modelo, pre = getattr(a, 'modelo', 'principal'), getattr(a, 'prefixo', None) or ''
    if a.comando in SO_MEXIDOS and not a.clipes and not pre and getattr(a, 'versao', 'nova') == 'nova' and not any(getattr(a, x, False) for x in ('regua', 'provar', 'refazer', 'original')):
        M, todos = p.mudados(modelo), len(p.anims(modelo))
        if not M:
            print(f'nenhum dos {todos} clipes mudou: são iguais aos da Riot, nada a medir. Para medir mesmo assim, dê o nome do clipe')
            sys.exit(0)
        if len(M) < todos:
            print(f'{todos - len(M)} clipes iguais aos da Riot ficaram de fora; para medir um deles, dê o nome')
            a.clipes = [p.nome_curto(n, modelo) for n in M]


MOSTRAM = {'folha', 'video', 'tela', 'cena', 'revisar'}                               # abrem também o clipe que a skin criou ou trocou de arquivo (`Modelo.arquivo`)
COMPARAM = set('estrutura funcional video arcos deforma pernas trajeto chao dorso colisao revisar ritmo movimento qualidade rosto inventario vfx estilo cor conferir empacotar'.split())      # sempre põem a skin contra a Riot
OPERAM = {'investigar', 'validar', 'empacotar'}                                        # leem a memória do pedido antes e registram a operação; `construir` e `extrair` fazem o mesmo por conta própria
ESTUDOS = ('viradas', 'transicoes', 'comparar', 'fora')                             # partes de `estudo` que põem um projeto contra a Riot


def compara(a):
    """Este pedido compara versões? `folha` e `cena` sem `--contra` e `tela` de uma versão só são prévia."""
    contra = getattr(a, 'contra', None)
    return a.comando in COMPARAM or contra not in (None, False) or a.comando == 'tela' and (a.medir or len(a.versoes) != 1)


def exigir_catalogo(p, a):
    """Toda comparação resolve pelo catálogo local. Sem registro que a sustente, para aqui com o motivo: nada é comparado às escuras."""
    if not compara(a):
        return
    from . import integral
    previa = f'\nPrévia sem comparar: ./f folha {p.nome} CLIPE, ./f cena {p.nome} CLIPE ou ./f tela {p.nome} CLIPE --versoes nova'
    ids = [x if '/' in x else x + '/0' for x in a.contra] if isinstance(getattr(a, 'contra', None), list) else []
    r = integral.consultar(p.pasta, ids)
    if r['estado'] != 'ok':
        sys.exit(f'COMPARAÇÃO RECUSADA, catálogo inconclusivo: {r["motivo"]}{previa}')
    print(f'catálogo: {", ".join(x["id"] for x in r["registros"])}, patch {r["patch"]}, assinatura {r["assinatura"][:16]}', file=sys.stderr)
    versoes = [x.partition('=')[::2] if '=' in x else (x, x) for x in getattr(a, 'versoes', None) or ()]                    # o mesmo corte de `percepcao.comando`: a pasta pode ter `=`
    for rotulo, pasta in [*versoes, *((x, x) for x in [getattr(a, 'versao', None)] if x)]:
        if pasta in ('riot', 'nova'):
            continue
        nome, motivo = integral.vincular(p.pasta, pasta, r)
        if not nome:
            sys.exit(f'COMPARAÇÃO RECUSADA, versão {rotulo} sem vínculo com o catálogo: {motivo}{previa}')
        print(f'versão {rotulo}: {nome}', file=sys.stderr)


def pacote_velho(p):
    """'' ou o aviso de que o pacote que vai ser medido não é o do código de agora: zero defeito numa versão que sobrou não diz nada da que o agente acha que fez."""
    from . import assinaturas, estado
    velhas = estado.desatualizadas(p.pasta)
    if not velhas:
        return ''
    d = assinaturas.construido(p.pasta)
    parou = [e for e in p.cfg['etapas'] if e not in d['etapas']]
    if not estado.hora_do_pacote(p.pasta):
        diz = 'nada foi construído, e o que segue mede o original contra ele mesmo'
    elif parou:
        diz = f'a última construção não chegou ao fim. Falta a etapa {", ".join(parou)}, que falhou, foi interrompida ou saiu só como rascunho'
    elif d.get('pacote') != assinaturas.pacote(p.pasta):
        diz = 'o pacote foi mexido por fora depois de construído'
    else:
        diz = f'o código de {", ".join(velhas)}, ou algo que ele importa, mudou depois que o pacote foi feito'
    return f'ATENÇÃO: o pacote medido não é o do código de agora: {diz}.\n  "0 defeitos" aqui não vale para a sua versão. Rode ./f construir {p.nome} --desde {velhas[0]} e meça de novo.'


def quebrou(e):
    """Defeito da ferramenta, não de quem chamou: uma linha que diz onde, e o rastro inteiro num arquivo."""
    arq = pj.CACHE / 'erro.txt'
    arq.parent.mkdir(exist_ok=True)
    arq.write_text(f'./f {" ".join(sys.argv[1:])}\n\n{traceback.format_exc()}', encoding='utf8')
    nossos = [(q, n, f) for q, n, f in re.findall(r'File "(.+?)", line (\d+), in (\S+)', ''.join(traceback.format_exception(e.__cause__ or e))) if q.startswith(str(pj.RAIZ)) and '.venv' not in q]
    onde = f'{Path(nossos[-1][0]).relative_to(pj.RAIZ)}:{nossos[-1][1]}, em {nossos[-1][2]}' if nossos else 'fora da forja'
    sys.exit(f'ERRO {type(e).__name__}: {e}\n  em {onde}\n  rastro inteiro: {arq}\nSe a entrada está certa, isto é defeito da ferramenta, e não da skin. Siga a skin pelo que não depende deste comando e relate ao dono com a linha acima. Em forja/ só se mexe com o aval dele')


GRUPOS = {                                                                           # `./f --help`: pelo que se quer fazer
    'O caminho de uma skin, nesta ordem': 'iniciar extrair inspecionar ficha ver construir revisar folha empacotar video',
    'Um pedido do dono, do registro à entrega': 'estado investigar validar',
    'Ver': 'visualizar tela video cena vfx',
    'O movimento, contra o original e a Riot': 'funcional qualidade ritmo movimento arcos pernas dorso trajeto deforma chao colisao rosto',
    'Malha, textura, cor e efeitos': 'estrutura conferir esticamento estilo cor inventario',
    'Como a Riot faz': 'catalogo referencia decidir base acervo estudo',
    'A ferramenta': 'diagnostico testar verificacoes blender'}


def guia(ajudas):
    """A lista de `./f --help`. Comando que ninguém pôs num grupo aparece no fim, nunca some."""
    juntos = {t: x.split() for t, x in GRUPOS.items()}
    juntos['Outros'] = [c for c in ajudas if c not in sum(juntos.values(), [])]
    linha = lambda c: textwrap.fill(ajudas[c], 118, initial_indent=f'  {c:14}', subsequent_indent=' ' * 16)
    return '\n\n'.join('\n'.join([t, *map(linha, L)]) for t, L in juntos.items() if L)


def main():
    P = argparse.ArgumentParser(prog='f', description='Forja de Skins de League of Legends. As opções de cada comando: ./f COMANDO --help', formatter_class=argparse.RawDescriptionHelpFormatter)
    s, ajudas = P.add_subparsers(required=True, metavar='comando'), {}

    def cmd(nome, f, ajuda, *args, projeto=True):
        q, ajudas[nome] = s.add_parser(nome, description=ajuda), ajuda
        if nome == 'construir':
            q.allow_abbrev = False  # só a opção por extenso autoriza executar código a cada salvamento
        if projeto:
            q.add_argument('projeto')
        for n, k in args:
            q.add_argument(*n.split(), **k)
        q.set_defaults(f=f, comando=nome)

    def tarde(modulo, func):
        def g(a):
            m = __import__(f'forja.{modulo}', fromlist=[func])
            p = pj.Projeto(a.projeto)
            conferir_pedido(p, a)
            exigir_catalogo(p, a)
            so_mexidos(p, a)
            if a.comando == 'revisar' and (aviso := pacote_velho(p)):
                print(aviso, flush=True)
                try:
                    return getattr(m, func)(p, a)
                finally:
                    print(aviso, flush=True)                            # de novo no fim: a lista é longa, e quem lê só o final não pode perder isto
            if a.comando not in OPERAM:
                return getattr(m, func)(p, a)
            from . import estado, operacao
            with operacao.operar(estado, p.pasta, a.comando, getattr(a, 'id', None), sys.argv[3:]):
                return getattr(m, func)(p, a)
        return g

    cmd('diagnostico', diagnostico, 'confere dependências, jogo, Blender e disco',
        ('--instalacao', dict(action='store_true', help='avisa se faltar LoL ou Blender sem reprovar a instalação da Forja')), projeto=False)
    cmd('iniciar', iniciar, 'cria skins/<projeto> a partir do modelo',
        ('--campeao', dict(required=True)), ('--skin', dict(type=int, default=0)),
        ('--wad', dict(help='nome do WAD se diferente do campeão')))
    cmd('blender', blender, 'executa código no Blender, descreve a cena e tira foto (substitui o MCP)',
        ('--cena', dict(help='.blend para abrir')), ('--script', dict()), ('--codigo', dict()), ('--args', dict(nargs='*', default=[])),
        ('--salvar', dict(help='grava o .blend depois')), ('--foto', dict(help='PNG de saída')),
        ('--vista', dict(help='frente, costas, lado, cima, jogo')), ('--resumo', dict(action='store_true')), projeto=False)
    cmd('extrair', extrair, 'copia do jogo os arquivos usados e gera prévias PNG')
    cmd('inspecionar', lambda a: tarde(*(('impacto', 'comando') if a.impacto else ('inspecao', 'inspecionar')))(a), 'malha, materiais, ossos, animações e eventos',
        ('--modelo', dict(default='principal')), ('--ossos', dict(action='store_true')),
        ('--eventos', dict(action='store_true')), ('--uv', dict(action='store_true', help='desenha a UV sobre a textura')),
        ('--proporcoes', dict(action='store_true', help='tamanho de cada parte do corpo, nova contra original')),
        ('--impacto', dict(nargs='+', metavar='ALVO', help='antes de editar um osso, uma submalha ou um clipe: o que ele alcança')))
    cmd('estrutura', tarde('estrutura', 'comando'), 'raio-X comparado com a Riot: ossos, cadeias, malha, topologia, proporções, pesos, graus de liberdade e mecanismos do jogo',
        ('clipes', dict(nargs='*', help='só estes na conta dos graus de liberdade')), ('--modelo', dict(default='principal')), ('--exigir', dict(action='store_true', help='falha se houver diferença grave')))
    cmd('funcional', tarde('funcional', 'comando'), 'como cada junta funciona no clipe inteiro (eixo, orientação, torção, alcance, fase, contra-giro, esticar), Riot x antes x agora, com as regiões ligadas',
        ('clipes', dict(nargs='*', help='sem clipe: onde cada um mais se afasta do original')), ('--regiao', dict(default='corpo', choices=['pernas', 'tronco', 'bracos', 'cabeca', 'soltas', 'corpo'])), ('--modelo', dict(default='principal')),
        ('--tudo', dict(action='store_true', help='os dois lados, mesmo iguais ao original')), ('--mostrar', dict(type=int, default=5)))
    cmd('investigar', tarde('investiga', 'investigar'), 'antes de mexer: fotografa a skin, aponta suspeitas na região do pedido e nas ligadas, e confere a sua conclusão (causa, hipóteses, referências, critérios)',
        ('id', dict(nargs='?', help='o pedido de ./f estado')), ('--clipes', dict(nargs='*')), ('--regiao', dict(choices=['pernas', 'tronco', 'bracos', 'cabeca', 'soltas', 'corpo'])), ('--tipo', dict(choices=['mostrar', 'movimento', 'efeito', 'cor', 'forma', 'geral'])),
        ('--antes', dict(help='outro projeto como ponto de partida (ex.: a skin recebida); sem isto, a skin de agora')), ('--conclui', dict(help='JSON com a sua conclusão')), ('--refaz', dict(action='store_true')),
        ('--renova', dict(action='store_true', help='a ferramenta mudou: refaz as contas de todos os pedidos abertos, com a conclusão que já estava escrita')),
        ('--aceita', dict(nargs='+', help='medidas exatas que pioraram de propósito nesta versão, com um motivo só')), ('--porque', dict()),
        ('--exagero', dict(help='VERIFICACAO:CLIPE que o dono quer exagerada, ex.: giro:run. Pede --ate, --referencia e --fala')), ('--ate', dict(type=float, help='teto do exagero, na unidade da verificação')),
        ('--referencia', dict(help='personagem/slot do catálogo')), ('--fala', dict(help='trecho literal do dono')))
    cmd('validar', tarde('investiga', 'validar'), 'depois de mexer: cobertura, critérios, regressões, estrutura, integridade e pacote. Reutiliza medições compatíveis',
        ('--mostrar', dict(type=int, default=12)))
    cmd('construir', construir, 'executa as etapas do projeto', ('--etapa', dict(nargs='*', help='só estas: 03')), ('--desde', dict(help='desta em diante: 03 roda 03, 04...')),
        ('--acompanhar', dict(action='store_true', help='só em projeto confiável: executa --etapa em cópia local ao iniciar e ao salvar, para prévia no Visor. Ctrl+C retira a prévia')),
        ('--rascunho', dict(action='store_true', help='etapas pesadas em meia resolução, para olhar rápido')),
        ('--extra', dict(nargs='*', default=[])))
    cmd('ficha', ficha, 'os números que o movimento novo de um clipe respeita: tempo, dano, apoios e alcance', ('clipes', dict(nargs='+')), ('--modelo', dict(default='principal')))
    cmd('ver', ver, 'uma volta do ciclo: gera só o clipe, põe ao lado do original na câmera do jogo, mede e conta (3 por fala do dono)', ('clipe', dict(nargs='?')),
        ('--etapa', dict(choices=('01', '02', '04'), help='volta de malha, textura ou efeito: roda a etapa inteira e desenha no CLIPE (o parado, se omitido)')),
        ('--rascunhos', dict(action='store_true', help='até 3 versões, de RASCUNHOS no arquivo do clipe, numa folha só')), ('--fica', dict(metavar='N', help='repõe o clipe da volta N (1B: rascunho B)')),
        ('--juiz', dict(action='store_true', help='intenção, critérios e a folha nas duas ordens, sem dizer qual é qual')),
        ('--modelo', dict(default='principal')), ('--px', dict(type=int, default=130, help='altura do corpo na imagem')))
    ver_ = [('clipes', dict(nargs='*', help='run:0,10,20, run:3-12, run (amostra) ou bind')), ('--modelo', dict(default='principal')),
           ('--original', dict(action='store_true')), ('--vistas', dict(default='frente,costas', help='frente, costas, lado, cima, jogo... ou todas')),
           ('--px', dict(type=int, default=420)), ('--escala', dict(type=float)), ('--saida', dict()),
           ('--foco', dict(help='osso no centro da imagem (ex.: Head, L_Hand); use com --escala pequena'))]
    cmd('folha', tarde('imagens', 'folha'), 'folha de contato com quadros escolhidos', *ver_,
        ('--contra', dict(action='store_true', help='por vista: Riot em cima, a nossa embaixo, mesmos quadros')))
    cmd('video', tarde('imagens', 'video'), 'original x novo lado a lado: .mp4 para o dono e a folha .quadros.png para você', *ver_, ('--ate', dict(type=int, help='limite de quadros (120; na emenda, sem limite)')),
        ('--lento', dict(type=float, default=1, help='câmera lenta: 3 = um terço da velocidade')),
        ('--emenda', dict(action='store_true', help='um clipe depois do outro, com o tempo de mistura do grafo: idle1:0-20 run_in run:0-30 run@90:0-27 idle_enter')))
    cmd('tela', tarde('percepcao', 'comando'), 'o que se VÊ na câmera do jogo (56 graus, todos os rumos, tamanho real): folha, vídeo sincronizado de várias versões, ou --medir contra a Riot',
        ('clipes', dict(nargs='*', help='run:0,4,8 attack1 (com --emenda, a sequência)')), ('--versoes', dict(nargs='*', default=['riot', 'nova'], help='riot, nova ou rótulo=pasta de um pacote ou .fantome')),
        ('--rumos', dict(default='0,90,180,315', help='graus: 0 = de frente para a câmera')), ('--px', dict(type=int, default=75, help='altura do corpo; 75 = tamanho em 1080p')), ('--largura', dict(type=float, default=2.6, help='quadro em alturas do corpo')),
        ('--video', dict(action='store_true')), ('--emenda', dict(action='store_true')), ('--lento', dict(type=float, default=1)), ('--zoom', dict(type=int, default=1)), ('--voltas', dict(type=int, default=3)),
        ('--medir', dict(action='store_true', help='tabela contra a régua de todos os campeões')), ('--saida', dict()))
    cmd('arcos', tarde('arcos', 'comando'), 'tronco, mãos, coxas, joelhos e pés: quanto varrem, velocidade e tranco, contra todos os campeões da Riot na mesma categoria de clipe',
        ('clipes', dict(nargs='*')), ('--versao', dict(default='nova', help='nova, riot ou a pasta de um pacote')), ('--original', dict(action='store_true', help='põe o clipe original ao lado')),
        ('--prefixo', dict(default=None)), ('--mostrar', dict(type=int, default=40)), ('--tudo', dict(action='store_true')), ('--refazer', dict(action='store_true', help='mede a Riot de novo')),
        ('--pes', dict(help='desenha neste PNG o caminho, a altura e o ângulo da sola de cada pé, Riot x nosso (os clipes tocam em sequência)')))
    cmd('deforma', tarde('deforma', 'comando'), 'esticar e achatar: quanto cada membro muda de tamanho por clipe, contra o repouso e contra a Riot',
        ('clipes', dict(nargs='*')), ('--versao', dict(default='nova')), ('--minimo', dict(type=float, default=4., help='só mostra quem varia mais que isto, em pontos')), ('--quadros', dict(action='store_true')))
    cmd('pernas', tarde('pernas', 'comando'), 'pernas contra o corpo e o chão: passada, abertura, joelho, altura e apoio, clipe a clipe contra o original',
        ('clipes', dict(nargs='*')), ('--versao', dict(default='nova')), ('--prefixo', dict(default=None)), ('--quadros', dict(action='store_true')))
    cmd('trajeto', tarde('trajeto', 'comando'), 'rastreia quadril, cabeça, mãos, joelhos, pés e pontas: onde começam, onde terminam, caminho e pico, contra o original',
        ('clipes', dict(nargs='*')), ('--versao', dict(default='nova')), ('--prefixo', dict(default=None)), ('--quadros', dict(action='store_true')))
    cmd('chao', tarde('chao', 'comando'), 'quanto mão, pé e tentáculo passam do chão, por quadro, contra o original',
        ('clipes', dict(nargs='*')), ('--versao', dict(default='nova')), ('--prefixo', dict(default=None)), ('--limite', dict(type=float, default=8.)))
    cmd('dorso', tarde('dorso', 'comando'), 'a curva das costas por quadro: bacia, peito, arco, torção e comprimento, contra o original',
        ('clipes', dict(nargs='*')), ('--versao', dict(default='nova')), ('--prefixo', dict(default=None)), ('--quadros', dict(action='store_true')))
    cmd('conferir', tarde('conferir', 'conferir'), 'valida malha, pesos, ossos, animações, texturas e referências',
        ('--clipes', dict(nargs='*')))
    cmd('esticamento', tarde('conferir', 'esticamento'), 'mede textura esticada: pela UV e pela pose',
        ('clipes', dict(nargs='*')), ('--modelo', dict(default='principal')), ('--original', dict(action='store_true')),
        ('--passo', dict(type=int, default=4)))
    cmd('colisao', tarde('imagens', 'colisao'), 'mede interseção entre partes (skin.toml [colisao])',
        ('clipes', dict(nargs='*')), ('--modelo', dict(default='principal')), ('--passo', dict(type=int, default=3)))
    cmd('revisar', tarde('varredura', 'comando'), 'todo quadro de todo clipe que o jogo toca, contra o original: malha esticada, corpo que se abre, membro dentro do corpo, giro, salto, chão; com fotos',
        ('clipes', dict(nargs='*', help='só o que aparece nestes')), ('--fotos', dict(type=int, default=0, help='fotografa os N piores e, sem clipe, cada estado das peças')),
        ('--exigir', dict(action='store_true', help='falha se sobrar defeito ou clipe não visto')))
    cmd('ritmo', tarde('ritmo', 'ritmo'), 'os golpes se leem como os da Riot? antecipação, batida, pose segurada, sobreposição',
        ('clipes', dict(nargs='*')), ('--modelo', dict(default='principal')), ('--contra', dict(action='store_true', help='mostra a régua: a faixa de todos os campeões da Riot')), ('--regua', dict(action='store_true', help='mede de novo todos os campeões no jogo instalado')),
        ('--exigir', dict(action='store_true', help='falha se algum clipe ficar fora')))
    cmd('movimento', tarde('movimento', 'movimento'), 'quanto o corpo se mexe e quantas poses diferentes cada clipe tem, contra o da Riot',
        ('clipes', dict(nargs='*')), ('--modelo', dict(default='principal')), ('--exigir', dict(action='store_true', help='falha se algum clipe variar bem menos que o da Riot')),
        ('--quadros', dict(action='store_true', help='cm que a pele anda em cada quadro e quanto a velocidade muda de um para o outro: agitado, pico, tranco, áspero')))
    cmd('qualidade', tarde('qualidade', 'qualidade'), 'o movimento é bom, e não só muito? corpo x partes soltas, suavidade, arcos, contraste, sobreposição, batida; nota contra a Riot',
        ('clipes', dict(nargs='*')), ('--modelo', dict(default='principal')), ('--exigir', dict(action='store_true', help='falha se algum clipe ficar abaixo de 60')),
        ('--regua', dict(action='store_true', help='refaz a régua com campeões do jogo instalado')), ('--provar', dict(action='store_true', help='estraga clipes da Riot de propósito e confere que a nota cai')))
    cmd('estudo', estudo, 'mede as animações da Riot no jogo instalado e compara um projeto com os padrões', ('parte', dict(help='sistema, extrair, viradas, transicoes, padroes, medir, comparar, fora')),
        ('alvo', dict(nargs='*', help='conjuntos (evelynn, zed/skin13) ou o projeto')), ('--md', dict(help='grava a tabela neste arquivo')), ('--saida', dict(help='nome do retrato (medir) ou qual retrato julgar')), ('--original', dict(action='store_true', help='mede a animação da Riot em vez da nossa')), ('--limite', dict(type=int, default=0, help='quantos conjuntos nesta rodada')), projeto=False)
    cmd('rosto', tarde('rosto', 'rosto'), 'a boca atua? parada, estalo, emenda, queixo no peito; com fotos do rosto',
        ('clipes', dict(nargs='*')), ('--modelo', dict(default='principal')), ('--fotos', dict(type=int, default=0, help='fotografa a boca fechada e aberta dos N primeiros')),
        ('--exigir', dict(action='store_true')))
    cmd('inventario', tarde('inventario', 'inventario'), 'como a skin e cada efeito são construídos: camadas, tempos, curvas, texturas e o que ainda é da Riot',
        ('--modelo', dict(default='principal')), ('--contra', dict(nargs='*', help='mede a construção de skins da Riot, ex.: kaisa/14; vazio = a skin padrão dos 173 campeões')), ('--regua', dict(action='store_true', help='mede de novo todos os campeões')),
        ('--exigir', dict(action='store_true', help='falha se alguma textura de efeito não tiver forma nova')))
    cmd('vfx', tarde('previa_vfx', 'vfx'), 'prévia de efeitos sem abrir o jogo: original em cima, novo embaixo',
        ('efeitos', dict(nargs='*', help='trecho do nome, ex.: Q_tar E_cas')), ('--quadros', dict(type=int, default=6)), ('--px', dict(type=int, default=220)),
        ('--largura', dict(type=float, help='campo de visão em unidades do jogo')), ('--saida', dict()),
        ('--medir', dict(action='store_true', help='matéria e tempo de cada efeito (massa, risco, cai…) contra os impactos de todos os campeões da Riot')), ('--regua', dict(action='store_true', help='mede de novo todos os campeões (minutos)')),
        ('--exigir', dict(action='store_true', help='falha se algum efeito ficar menos legível que o original')))
    cmd('cena', tarde('previa_vfx', 'cena'), 'o corpo num clipe com os efeitos que ele dispara e o projétil: de onde a habilidade nasce?',
        ('clipe', dict(help='spell1_0:0,2,4,6,7,8,9')), ('--mais', dict(nargs='*', help='efeito@quadro:osso[:rapidez[:altura[:frente]]], ex.: Q_Mis@7.5:Buffbone_Glb_Ground_Loc:1700:100')),
        ('--contra', dict(action='store_true', help='original em cima, novo embaixo')), ('--original', dict(action='store_true')), ('--modelo', dict(default='principal')),
        ('--px', dict(type=int, default=300)), ('--largura', dict(type=float, default=620.)), ('--centro', dict(type=float, nargs=3, default=(0, 90, 60))),
        ('--colunas', dict(type=int, default=5)), ('--saida', dict()))
    cmd('estilo', tarde('estilo', 'estilo'), 'a skin parece do jogo? mede valor, cor, ruído e contorno na câmera do jogo contra todos os campeões da Riot',
        ('--contra', dict(nargs='*', help='skins para pôr ao lado na prancha, ex.: khazix/0 zed/11; sem isto, os 9 campeões mais parecidos')), ('--regua', dict(action='store_true', help='mede de novo todos os campeões (minutos)')), ('--pose', dict(help='CLIPE:QUADRO, ou bind (repouso). Sem isto, idle1:0')),
        ('--modelo', dict(default='principal')), ('--exigir', dict(action='store_true', help='falha se algo ficar fora da faixa')))
    cmd('cor', tarde('base.cor', 'comando'), 'colorimetria da sua skin contra 413 da Riot: paleta, claridade, croma, contraste, três tons, foco, distância do chão e leitura de longe',
        ('--contra', dict(default='todas', help='todas, raridade:base, raridade:legendary, classe:mage...')), ('--tudo', dict(action='store_true', help='mostra também o que está dentro da faixa')))
    from .decisao.comandos import registrar as registrar_decisao
    registrar_decisao(cmd)
    from .referencias.comandos import registrar as registrar_referencia
    registrar_referencia(cmd)
    from .catalogo import registrar as registrar_catalogo
    registrar_catalogo(cmd)
    from .catalogo_integral import registrar as registrar_acervo
    registrar_acervo(cmd)
    from .matriz_validacao import registrar as registrar_matriz
    registrar_matriz(cmd)
    from .visor import registrar as registrar_visor
    registrar_visor(cmd)
    from .base.comandos import registrar
    registrar(cmd)
    cmd('testar', testar, 'provas automáticas da ferramenta (sem arquivos da Riot) e ida e volta das skins extraídas',
        ('modulo', dict(nargs='*', help='só estas: varredura, ou forja:contato,desviar pelas que têm um dos trechos no nome')), projeto=False)
    cmd('empacotar', tarde('empacotar', 'empacotar'), 'gera e reabre o .fantome')
    cmd('estado', lambda a: None, 'o que o dono pediu, aprovou e rejeitou, e se já pode mostrar a ele: `./f estado --help`', projeto=False)
    if sys.argv[1:2] == ['estado']:                                                  # tem subcomandos próprios
        from . import estado, operacao
        return operacao.no_estado(estado, sys.argv[2:])
    P.epilog = guia(ajudas)
    a = P.parse_args(sys.argv[1:] or ['--help'])
    try:
        a.f(a)
    except BrokenPipeError:
        sys.stderr.close()
    except Exception as e:
        quebrou(e)
