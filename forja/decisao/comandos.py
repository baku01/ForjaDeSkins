"""Interface compacta. IDs referenciam documentos completos na pasta privada da skin."""


def registrar(cmd):
    cmd('decidir', executar, 'diagnóstico, controle, cópia de teste e memória local',
        ('operacao',dict(choices='consultar exemplo demonstrar diagnosticar orientar testar validar reverter preferencias avaliar corrida observar sequencias'.split())),
        ('nome',dict(nargs='?')), ('--pedido',dict()), ('--pedido-id',dict()), ('--acao',dict()),
        ('--referencia',dict(help='ID do catálogo para comparar o mesmo trecho')), ('--lado',dict(choices=['esquerdo','direito'])), ('--fase',dict()), ('--janela',dict()),
        ('--quadros',dict()), ('--ms',dict()), ('--top',dict(type=int,default=3)),
        ('--dominio',dict(choices=['animacao','soltas','cor','troca','virada'])),
        ('--cadeia',dict()), ('--segmento',dict()), ('--material',dict()), ('--mascara',dict()),
        ('--para',dict()), ('--angulo',dict(type=float)), ('--curva',dict()), ('--somente-base',dict(action='store_true', help='braços da referência pelas curvas offline, sem abrir o cliente')), ('--consulta',dict()),
        ('--regiao',dict()), ('--clipe',dict()), ('--usuario',dict(default='local')),
        ('--diagnostico',dict()), ('--plano',dict()), ('--ensaio',dict()), ('--contexto',dict()),
        ('--meta',dict(type=float)), ('--orcamento',dict(type=int,default=7)),
        ('--ignorar',dict(action='store_true')), ('--simulado',dict(action='store_true')),
        ('--escolha',dict(choices=['A','B','empate','nenhuma','invalidar','esquecer'])),
        ('--motivo',dict(default='')), ('--regressao',dict(default='')),
        ('--json',dict(action='store_true')), projeto=False)


def compacto(p,r):
    from .memoria import caminho
    chaves = ('id','tipo','esquema','versao','pedido','contexto','conjunto','patch_banco','evidencia','hipoteses','limite','controle','unidade',
              'metrica','inicial','meta','sensibilidade','preferencia','candidatos','preservar','melhor','parada','previas','custo')
    out = {k:r[k] for k in chaves if k in r}
    out['detalhes'] = str(caminho(p,r['id']))
    if 'referencias' in r:
        a = r['referencias']
        out['referencias'] = {k:v for k,v in a.items() if k not in ('selecionadas','camera','foco_cabeca_jogo')}
        out['amostra'] = [{k:x[k] for k in ('ch','skin','distancia')} for x in a['selecionadas'][:3]]
    if 'tentativas' in r:
        out['testes'] = [{k:t[k] for k in ('valores','observado','previsto','rejeicoes')} for t in r['tentativas']]
    return out


def executar(a):
    import json
    from ..projeto import SKINS, Projeto
    from . import diagnosticar, orientar, testar, validar, reverter, preferencias, avaliar, exemplo, memoria, intencao
    op = a.operacao
    def exige(k):
        if not getattr(a,k):
            raise SystemExit(f'{op} exige --{k}')
        return getattr(a,k)
    if op=='sequencias':
        from .sequencias import demonstrar
        r = demonstrar()
    elif not a.nome and not (op=='consultar' and a.referencia):
        raise SystemExit('informe o nome')
    elif op=='consultar':
        from .local import consultar
        try:
            r = consultar(a.nome, **{k:getattr(a,k) for k in
                'pedido acao clipe regiao lado fase janela quadros ms top curva referencia somente_base dominio cadeia segmento material mascara para angulo'.split()})
        except ValueError as erro:
            raise SystemExit(str(erro))
    elif op=='demonstrar':
        from .demonstracao import executar as demonstrar
        r = demonstrar(a.nome)
    elif op=='exemplo':
        import re
        if not re.fullmatch('[a-zA-Z0-9_-]+',a.nome):
            raise SystemExit('nome simples, sem caminhos')
        r = dict(projeto=str(exemplo.criar(SKINS/a.nome)),sintetico=True)
    elif op=='observar':
        from .observacao import observar
        r = observar(a.nome,para=a.clipe or 'Run')
    elif op=='corrida':
        from .corrida import diagnosticar as correr
        r = correr(a.nome,a.clipe or 'Run')
    else:
        p = Projeto(a.nome).pasta
        if op=='diagnosticar':
            from pathlib import Path
            q = json.loads(Path(a.consulta).read_text()) if a.consulta else None
            r = diagnosticar(p,a.acao or 'run',a.pedido or '',a.regiao,a.clipe,a.usuario,a.pedido_id,consulta=q)
        elif op=='orientar':
            r = orientar(p,exige('diagnostico'),a.meta,a.ignorar,a.orcamento,a.simulado)
        elif op=='testar':
            r = testar(p,exige('plano'))
        elif op=='validar':
            r = validar(p,exige('diagnostico'),exige('ensaio'))
        elif op=='reverter':
            r = reverter(p,exige('ensaio'))
        elif op=='preferencias':
            ctx = {'acao':intencao.categoria(a.contexto) or a.contexto} if a.contexto else {}
            r = preferencias(p,ctx,a.usuario,todas=True)
        else:
            r = avaliar(p,exige('ensaio'),exige('escolha'),a.usuario,a.motivo,a.regressao,a.simulado)
        if isinstance(r,dict) and 'id' in r:
            r = compacto(p,r)
    texto = memoria.serializar(r)
    print(texto if a.json else json.dumps(json.loads(texto),ensure_ascii=False,indent=2))
