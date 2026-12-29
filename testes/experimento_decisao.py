"""Ablação mecânica local. Execução com python -m testes.experimento_decisao.

Uma tentativa por condição na reserva. Os votos simulados são colhidos antes,
em dois candidatos de calibração. Não atribuir essas regras a um agente humano.
"""
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from forja import formatos as fm
from forja.catalogo_comparacao import registrar_construcao
from forja.decisao import avaliar, diagnosticar, orientar, testar
from forja.decisao import exemplo, memoria, sequencias
from forja.projeto import Projeto

PEDIDOS = {
    'cadeia': ('os tentáculos parecem colados nas costas', 9.6, 'soltas.segue', .35),
    'cor': ('Quero preto, vermelho e roxo. O rosto desaparece no fundo escuro.', .175, 'rosto.L', .025),
}


def caso(p,chave):
    pedido,meta,controle,h = PEDIDOS[chave]
    registrar_construcao(p, 'Arraia sintética da calibração')
    d = diagnosticar(p,pedido=pedido)
    # Calibração em arquivo distinto, antes de alterar a versão de entrada.
    l = orientar(p,d['id'],meta,orcamento=2)
    e = testar(p,l['id'],previas=False)
    if len(e['ordem'])!=2:
        raise ValueError('calibração sem par')
    letra = 'AB'[min(range(2),key=lambda i:e['ordem'][i]['observado'])]
    avaliar(p,e['id'],letra,simulado=True,motivo='preferência simulada pela dose menor')
    P = Projeto(p)
    rel = d['arquivo']
    if chave=='cadeia':
        sk = fm.ler_skl(P.orig('corpo.skl'))
        T,R,S,f,_ = fm.ler_anm(P.orig(rel),sk)
        # Postura inicial deslocada, conservando a dinâmica relativa à base.
        T[:,0,0] += 5
        fm.gravar_anm(P.saida(rel),T,R,S,sk,f)
    else:
        a = fm.ler_tex(P.orig(rel))
        a[36:40,55:59,0] -= 5
        fm.gravar_tex(P.saida(rel),a,P.orig(rel))
    # A etapa da reserva deve reproduzir exatamente o novo arquivo de partida.
    shutil.copyfile(P.novo(rel),p/('reserva'+Path(rel).suffix))
    etapa = '03_animacao.py' if chave=='cadeia' else '02_textura.py'
    with (p/etapa).open('a') as out:
        out.write(f"\nshutil.copyfile(P.pasta/'reserva{Path(rel).suffix}', P.saida('{rel}'))\n")
    registrar_construcao(p, 'Arraia sintética com a etapa e a entrada da reserva')
    r = {}
    for nome in ['pedido','original','B','C','D']:
        inicio = monotonic()
        d = diagnosticar(p,pedido=pedido)
        metrica = 'amp_ponta' if chave=='cadeia' else 'contraste'
        if nome in ('C','D'):
            plano = orientar(p,d['id'],meta,orcamento=1,simulado=nome=='D')
        else:
            # O avaliador mede tudo. A política só vê a entrada da condição.
            if nome=='pedido':
                dose = h
            elif nome=='original':
                dose = h if d['original'][metrica]<meta else 0
            else:
                dose = 2*h if d['atual'][metrica]<meta else 0
            from forja.decisao.intervencao import sha
            plano = memoria.salvar(p,'plano',diagnostico=d['id'],arquivo=rel,
                entrada=sha(P.novo(rel)),metrica=metrica,inicial=d['atual'][metrica],meta=meta,
                controle=controle,sensibilidade=0,candidatos=[{controle:dose}],etapa=etapa[:2])
        e = testar(p,plano['id'],previas=False)
        t = e['tentativas'][0]
        r[nome] = dict(versao=d['versao'],dose=t['valores'],observado=t['observado'],meta=meta,
                       erro=abs(t['observado']-meta),rejeicoes=t['rejeicoes'],preferencia=plano.get('preferencia'),
                       tentativas=1,sondas=4 if nome in ('C','D') else 0,segundos=monotonic()-inicio)
    assert len({x['versao'] for x in r.values()})==1
    assert r['D']['preferencia']==e_calibracao(p,d['contexto'])
    return r


def e_calibracao(p,contexto):
    return memoria.preferencias(p,contexto)[0]['ensaio']


def executar():
    r = dict(esquema=1,condicao_A='sem edição comparável congelada na partida',humano=None,
             tokens=None,api=0,origem='ablação de regras determinísticas, sem modelo de linguagem')
    with TemporaryDirectory() as tmp:
        for k in PEDIDOS:
            r[k] = caso(exemplo.criar(Path(tmp)/k,60),k)
    s = sequencias.demonstrar()
    r['transicao'] = s['melhor']
    r['virada'] = s['viradas']
    r['corrida'] = 'consulta separada com ./f decidir corrida annie --json, sem edição'
    return r


if __name__=='__main__':
    print(json.dumps(executar(),ensure_ascii=False,indent=2,allow_nan=False))
