"""Linha de comando: ./f <comando> <projeto> [opções]. `./f --help` lista tudo."""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path
from . import projeto as pj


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
        raise SystemExit(f'{d} já existe')
    shutil.copytree(pj.RAIZ / 'modelos/skin', d)
    pasta = 'base' if a.skin == 0 else f'skin{a.skin:02d}'
    for p in d.rglob('*'):
        if p.is_file():
            p.write_text(p.read_text(encoding='utf8').replace('__CAMPEAO__', a.campeao.lower())
                         .replace('__WAD__', a.wad or a.campeao.capitalize()).replace('__NOME__', a.projeto)
                         .replace('__PASTA__', pasta).replace('__N__', str(a.skin)), encoding='utf8')
    print('criado', d, '\npróximo: confira skin.toml e rode  ./f extrair', a.projeto)


def construir(a):
    """Roda as etapas do skin.toml em ordem. `--etapa` roda só as escolhidas; `--desde`, uma e as seguintes."""
    from . import estado
    p = pj.Projeto(a.projeto)
    E = p.cfg['etapas']
    if a.desde:
        i = next((i for i, e in enumerate(E) if a.desde in e), None)
        if i is None:
            raise SystemExit(f'nenhuma etapa com {a.desde!r} em ' + ', '.join(E))
        E = E[i:]
    for e in E:
        if a.etapa and not any(x in e for x in a.etapa):
            continue
        print('==', e, flush=True)
        antes = estado.comeca(p.pasta, e)
        r = subprocess.run([sys.executable, str(p.pasta / e), *a.extra], cwd=pj.RAIZ,
                           env={**__import__('os').environ, 'PYTHONPATH': str(pj.RAIZ), 'FORJA_PROJETO': str(p.pasta),
                                'FORJA_RASCUNHO': '1' if a.rascunho else ''})
        if r.returncode:
            raise SystemExit(f'etapa {e} falhou ({r.returncode})')
        estado.construiu(p.pasta, e, antes, not (a.extra or a.rascunho))       # o portão só aceita etapa refeita inteira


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
    sys.path.insert(0, str(pj.RAIZ / 'testes'))
    import teste_forja
    teste_forja.main()
    import teste_base
    ruins = teste_base.main()
    for m in ('teste_cor', 'teste_vfx'):                                       # provas soltas: cada uma é uma função que estoura se falhar
        for n, g in vars(__import__(m)).items():
            if n.startswith('teste_') and callable(g):
                ruins += teste_base.uma(('vfx_' if m == 'teste_vfx' else '') + n[6:], g).startswith('REPROVADO')
    if ruins:
        sys.exit(f'{ruins} testes reprovados')


def main():
    P = argparse.ArgumentParser(prog='f', description='Forja de Skins de League of Legends')
    s = P.add_subparsers(required=True, metavar='comando')

    def cmd(nome, f, ajuda, *args, projeto=True):
        q = s.add_parser(nome, help=ajuda, description=ajuda)
        if projeto:
            q.add_argument('projeto')
        for n, k in args:
            q.add_argument(*n.split(), **k)
        q.set_defaults(f=f)

    def tarde(modulo, func):
        def g(a):
            m = __import__(f'forja.{modulo}', fromlist=[func])
            return getattr(m, func)(pj.Projeto(a.projeto), a)
        return g

    cmd('diagnostico', diagnostico, 'confere dependências, jogo, Blender e disco', projeto=False)
    cmd('iniciar', iniciar, 'cria skins/<projeto> a partir do modelo',
        ('--campeao', dict(required=True)), ('--skin', dict(type=int, default=0)),
        ('--wad', dict(help='nome do WAD se diferente do campeão')))
    cmd('blender', blender, 'executa código no Blender, descreve a cena e tira foto (substitui o MCP)',
        ('--cena', dict(help='.blend para abrir')), ('--script', dict()), ('--codigo', dict()), ('--args', dict(nargs='*', default=[])),
        ('--salvar', dict(help='grava o .blend depois')), ('--foto', dict(help='PNG de saída')),
        ('--vista', dict(help='frente, costas, lado, cima, jogo')), ('--resumo', dict(action='store_true')), projeto=False)
    cmd('extrair', lambda a: pj.extrair(pj.Projeto(a.projeto)), 'copia do jogo os arquivos usados e gera prévias PNG')
    cmd('inspecionar', tarde('inspecao', 'inspecionar'), 'malha, materiais, ossos, animações e eventos',
        ('--modelo', dict(default='principal')), ('--ossos', dict(action='store_true')),
        ('--eventos', dict(action='store_true')), ('--uv', dict(action='store_true', help='desenha a UV sobre a textura')))
    cmd('construir', construir, 'executa as etapas do projeto', ('--etapa', dict(nargs='*', help='só estas: 03')), ('--desde', dict(help='desta em diante: 03 roda 03, 04...')),
        ('--rascunho', dict(action='store_true', help='etapas pesadas em meia resolução, para olhar rápido')),
        ('--extra', dict(nargs='*', default=[])))
    ver = [('clipes', dict(nargs='*', help='run:0,10,20 ou bind')), ('--modelo', dict(default='principal')),
           ('--original', dict(action='store_true')), ('--vistas', dict(default='frente,costas', help='frente, costas, lado, cima, jogo... ou todas')),
           ('--px', dict(type=int, default=420)), ('--escala', dict(type=float)), ('--saida', dict()),
           ('--foco', dict(help='osso no centro da imagem (ex.: Head, L_Hand); use com --escala pequena'))]
    cmd('folha', tarde('imagens', 'folha'), 'folha de contato com quadros escolhidos', *ver,
        ('--contra', dict(action='store_true', help='por vista: Riot em cima, a nossa embaixo, mesmos quadros')))
    cmd('video', tarde('imagens', 'video'), 'vídeo lado a lado original x novo', *ver, ('--ate', dict(type=int, help='limite de quadros (120; na emenda, sem limite)')),
        ('--lento', dict(type=float, default=1, help='câmera lenta: 3 = um terço da velocidade')),
        ('--emenda', dict(action='store_true', help='um clipe depois do outro, com o tempo de mistura do grafo: idle1:0-20 run_in run:0-30 run@90:0-27 idle_enter')))
    cmd('tela', tarde('percepcao', 'comando'), 'o que se VÊ na câmera do jogo (56 graus, todos os rumos, tamanho real): folha, vídeo sincronizado de várias versões, ou --medir contra a Riot',
        ('clipes', dict(nargs='*', help='run:0,4,8 attack1 (com --emenda, a sequência)')), ('--versoes', dict(nargs='*', default=['riot', 'nova'], help='riot, nova ou rótulo=pasta de um pacote ou .fantome')),
        ('--rumos', dict(default='0,90,180,315', help='graus: 0 = de frente para a câmera')), ('--px', dict(type=int, default=75, help='altura do corpo; 75 = tamanho em 1080p')), ('--largura', dict(type=float, default=3.6, help='quadro em alturas do corpo')),
        ('--video', dict(action='store_true')), ('--emenda', dict(action='store_true')), ('--lento', dict(type=float, default=1)), ('--zoom', dict(type=int, default=1)), ('--voltas', dict(type=int, default=3)),
        ('--medir', dict(action='store_true', help='tabela contra a régua de 170 campeões')), ('--saida', dict()))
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
    cmd('revisar', tarde('contato', 'revisar'), 'caça detalhes em TODOS os clipes: membro dentro do corpo, pé no chão, tranco; com fotos',
        ('clipes', dict(nargs='*')), ('--modelo', dict(default='principal')), ('--mostrar', dict(type=int, default=40)),
        ('--fotos', dict(type=int, default=0, help='fotografa os N piores')), ('--exigir', dict(action='store_true', help='falha se sobrar defeito')))
    cmd('ritmo', tarde('ritmo', 'ritmo'), 'os golpes se leem como os da Riot? antecipação, batida, pose segurada, sobreposição',
        ('clipes', dict(nargs='*')), ('--modelo', dict(default='principal')), ('--contra', dict(nargs='*', help='mede campeões da Riot no jogo instalado, ex.: darius garen; vazio = 18 deles')),
        ('--exigir', dict(action='store_true', help='falha se algum clipe ficar fora')))
    cmd('movimento', tarde('movimento', 'movimento'), 'quanto o corpo se mexe e quantas poses diferentes cada clipe tem, contra o da Riot',
        ('clipes', dict(nargs='*')), ('--modelo', dict(default='principal')), ('--exigir', dict(action='store_true', help='falha se algum clipe variar bem menos que o da Riot')),
        ('--quadros', dict(action='store_true', help='cm que a pele anda em cada quadro e quanto a velocidade muda de um para o outro: agitado, pico, tranco, áspero')))
    cmd('qualidade', tarde('qualidade', 'qualidade'), 'o movimento é bom, e não só muito? corpo x partes soltas, suavidade, arcos, contraste, sobreposição, batida; nota contra a Riot',
        ('clipes', dict(nargs='*')), ('--modelo', dict(default='principal')), ('--exigir', dict(action='store_true', help='falha se algum clipe ficar abaixo de 60')),
        ('--regua', dict(action='store_true', help='refaz a régua com campeões do jogo instalado')), ('--provar', dict(action='store_true', help='estraga clipes da Riot de propósito e confere que a nota cai')))
    cmd('estudo', lambda a: __import__('forja.estudo', fromlist=['x']).estudo(a), 'mede as animações da Riot no jogo instalado e compara um projeto com os padrões', ('parte', dict(help='sistema, extrair, viradas, transicoes, padroes, medir, comparar, fora')),
        ('alvo', dict(nargs='*', help='conjuntos (evelynn, zed/skin13) ou o projeto')), ('--md', dict(help='grava a tabela neste arquivo')), ('--saida', dict(help='nome do retrato (medir) ou qual retrato julgar')), ('--original', dict(action='store_true', help='mede a animação da Riot em vez da nossa')), ('--limite', dict(type=int, default=0, help='quantos conjuntos nesta rodada')), projeto=False)
    cmd('rosto', tarde('rosto', 'rosto'), 'a boca atua? parada, estalo, emenda, queixo no peito; com fotos do rosto',
        ('clipes', dict(nargs='*')), ('--modelo', dict(default='principal')), ('--fotos', dict(type=int, default=0, help='fotografa a boca fechada e aberta dos N primeiros')),
        ('--exigir', dict(action='store_true')))
    cmd('inventario', tarde('inventario', 'inventario'), 'como a skin e cada efeito são construídos: camadas, tempos, curvas, texturas e o que ainda é da Riot',
        ('--modelo', dict(default='principal')), ('--contra', dict(nargs='*', help='mede a construção de skins da Riot, ex.: kaisa/14; vazio = 24 delas')),
        ('--exigir', dict(action='store_true', help='falha se alguma textura de efeito não tiver forma nova')))
    cmd('vfx', tarde('previa_vfx', 'vfx'), 'prévia de efeitos sem abrir o jogo: original em cima, novo embaixo',
        ('efeitos', dict(nargs='*', help='trecho do nome, ex.: Q_tar E_cas')), ('--quadros', dict(type=int, default=6)), ('--px', dict(type=int, default=220)),
        ('--largura', dict(type=float, help='campo de visão em unidades do jogo')), ('--saida', dict()),
        ('--medir', dict(action='store_true', help='matéria e tempo de cada efeito (massa, risco, cai…) contra 118 impactos de 12 campeões da Riot')),
        ('--exigir', dict(action='store_true', help='falha se algum efeito ficar menos legível que o original')))
    cmd('cena', tarde('previa_vfx', 'cena'), 'o corpo num clipe com os efeitos que ele dispara e o projétil: de onde a habilidade nasce?',
        ('clipe', dict(help='spell1_0:0,2,4,6,7,8,9')), ('--mais', dict(nargs='*', help='efeito@quadro:osso[:rapidez[:altura[:frente]]], ex.: Q_Mis@7.5:Buffbone_Glb_Ground_Loc:1700:100')),
        ('--contra', dict(action='store_true', help='original em cima, novo embaixo')), ('--original', dict(action='store_true')), ('--modelo', dict(default='principal')),
        ('--px', dict(type=int, default=300)), ('--largura', dict(type=float, default=620.)), ('--centro', dict(type=float, nargs=3, default=(0, 90, 60))),
        ('--colunas', dict(type=int, default=7)), ('--saida', dict()))
    cmd('estilo', tarde('estilo', 'estilo'), 'a skin parece do jogo? mede valor, cor, ruído e contorno na câmera do jogo contra campeões da Riot',
        ('--contra', dict(nargs='*', help='campeao/skin, ex.: khazix/0 zed/11; padrão: 16 campeões escuros')), ('--pose', dict(default='bind', help='idle1:0')),
        ('--modelo', dict(default='principal')), ('--exigir', dict(action='store_true', help='falha se algo ficar fora da faixa')))
    from .base.comandos import registrar
    registrar(cmd)
    cmd('testar', testar, 'provas automáticas da ferramenta (sem arquivos da Riot) e ida e volta das skins extraídas', projeto=False)
    cmd('empacotar', tarde('empacotar', 'empacotar'), 'gera e reabre o .fantome')
    cmd('estado', lambda a: None, 'o que o dono pediu, aprovou e rejeitou, e se já pode mostrar a ele: `./f estado --help`', projeto=False)
    if sys.argv[1:2] == ['estado']:                                                  # tem subcomandos próprios
        from . import estado
        return estado.main(sys.argv[2:])
    a = P.parse_args()
    a.f(a)
