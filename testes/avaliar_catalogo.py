"""Amostra de descoberta com julgamentos incompletos. Rodar da raiz com python -m testes.avaliar_catalogo."""
import json
import math
from forja.catalogo import buscar, cobertura

# O motor recebe apenas texto. Alvos lidos após cada busca.
CONSULTAS = {'tentaculos': ['sylas/46','nami/51','zed/31','velkoz/0','illaoi/0'],
             'tentaculos bracos': ['sylas/46'], 'tentaculos costas': ['evelynn/24'],
             'tentaculos esqueleto': ['sylas/46','nami/51','zed/31','velkoz/0','illaoi/0']}


def avaliar(k=8, enriquecido=True):
    itens = []
    for q in CONSULTAS:
        r = buscar(q,top=k,enriquecido=enriquecido)
        ids = [x['id'] for x in r['candidatos']]
        alvos = CONSULTAS[q]
        pos = [i for i,x in enumerate(ids,1) if x in alvos]
        dcg = lambda l: sum(1/math.log2(i+1) for i in l)
        itens.append(dict(consulta=q,ids=ids,ms=r['ms'],bytes=len(json.dumps(r,ensure_ascii=False).encode()),
                          rr=1/min(pos) if pos else 0,recall=len(pos)/len(alvos),
                          precisao_minima=len(pos)/k,ndcg=dcg(pos)/dcg(range(1,min(k,len(alvos))+1))))
    return dict(k=k,mrr=sum(x['rr'] for x in itens)/len(itens),itens=itens,cobertura=cobertura(enriquecido))


if __name__=='__main__':
    print(json.dumps(dict(base=avaliar(enriquecido=False), enriquecida=avaliar()),ensure_ascii=False,indent=2))
