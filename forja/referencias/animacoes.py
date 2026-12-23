"""Descoberta dos clipes diretamente no grafo local e pranchas por animação."""
from ..base import cor
from ..estudo import arquivo_do, campeoes, folhas, nome
from .busca import resolver


def preferida(clipe,opcoes):
    for sufixo in ('_base','_0'):
        alvo = clipe.lower()+sufixo
        for n in opcoes:
            if n.lower()==alvo:
                return n
    return opcoes[0]


def animacoes(ident,idioma='pt_BR'):
    ref = resolver(ident,idioma)
    pacote = campeoes().get(ref['wad'])
    if not pacote:
        return dict(estado='WAD ausente',id=ref['id'],clipes=[])
    f = cor.DoJogo(pacote)
    try:
        C = cor.Ficha(f,ref['ch'],ref['skin']).grafo()
        nomes = {id(c):nome(h) for h,c in C.items()}
        clipes = {}
        for h in C:
            opcoes = folhas(C,h)
            if not opcoes or not f.tem(arquivo_do(opcoes[0])):
                continue
            clipes[nome(h)] = list(dict.fromkeys(nomes[id(c)] for c in opcoes if f.tem(arquivo_do(c))))
        return dict(id=ref['id'],nome=ref['nome'],estado='ok' if clipes else 'grafo sem clipes acessíveis',
                    total=len(clipes),clipes=sorted(clipes,key=str.lower),
                    variantes={k:v for k,v in clipes.items() if v!=[k]},
                    padrao={k:preferida(k,v) for k,v in clipes.items() if v!=[k]},
                    criterio='Prioriza a folha _Base, depois _0 e por fim a primeira folha. Selecione o nome ou hash para fixar a variante.')
    finally:
        f.fecha()


def por_animacao(ident,clipes,**opcoes):
    from .render import renderizar
    if isinstance(clipes,str):
        clipes = clipes.split(',')
    pedidos = dict.fromkeys(x.strip() for x in clipes if x.strip())
    if not pedidos:
        raise ValueError('informe os clipes separados por vírgula')
    if not any(opcoes.get(k) for k in ('quadros','fase','amostras')):
        opcoes['amostras'] = 5
    resultados = {}
    for n in pedidos:
        r = renderizar(ident,clipe=n,**opcoes)
        resultados[n] = {k:r[k] for k in ('estado','imagem','detalhes','motivo','referencias','cache','video') if k in r}
    return dict(id=ident,geradas=sum(bool(x['imagem']) for x in resultados.values()),animacoes=resultados)
