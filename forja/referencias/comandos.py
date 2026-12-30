"""Entrada única para buscas e pranchas do catálogo."""


def registrar(cmd):
    cmd('referencia',executar,'buscar, renderizar ou comparar modelos do catálogo sem projeto',
        ('operacao',dict(choices=['buscar','animacoes','render','comparar'])),('termos',dict(nargs='+')),
        ('--idioma',dict(default='pt_BR')),('--top',dict(type=int,default=5)),('--miniaturas',dict(action='store_true')),
        ('--vistas',dict(default='frente,3q,jogo')),('--clipe --animacao',dict()),('--clipes',dict()),('--amostras',dict(type=int)),('--quadros',dict()),
        ('--foco',dict()),('--forma',dict()),('--material',dict()),('--fase',dict()),('--janela',dict()),
        ('--tamanho',dict(type=int,default=460)),('--fundo',dict(default='neutro')),
        ('--video',dict(action='store_true')),('--json',dict(action='store_true')),projeto=False)


def executar(a):
    import json
    from .animacoes import animacoes, por_animacao
    from .busca import buscar
    from .render import renderizar
    if a.operacao=='animacoes':
        if len(a.termos)!=1:
            raise SystemExit('informe apenas um ID')
        r = animacoes(a.termos[0],a.idioma)
    elif a.operacao=='buscar':
        r = buscar(' '.join(a.termos),a.idioma,a.top)
        if a.miniaturas:
            for x in r['candidatos']:
                z = renderizar(x['id'],idioma=a.idioma,vistas='3q',tamanho=240)
                x['miniatura'] = z.get('imagem')
                if not x['miniatura']:
                    x['limite_miniatura'] = z.get('motivo')
    else:
        if (a.operacao=='render')!=(len(a.termos)==1):
            raise SystemExit('render usa um ID, comparar usa dois ou mais')
        campos = 'idioma vistas amostras quadros foco forma material fase janela tamanho fundo video'.split()
        op = {k:getattr(a,k) for k in campos}
        if a.clipes:
            if a.clipe or a.operacao!='render' or a.video:
                raise SystemExit('use --clipes com render de uma referência em PNG, sem --clipe')
            r = por_animacao(a.termos[0],a.clipes,**op)
        else:
            r = renderizar(*a.termos,clipe=a.clipe,**op)
    print(json.dumps(r,ensure_ascii=False,allow_nan=False,indent=None if a.json else 2))
