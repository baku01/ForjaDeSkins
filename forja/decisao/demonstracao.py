"""Roteiro local em processos distintos. Cada execução exige um nome novo."""
import json
import os
import subprocess
from pathlib import Path
from ..projeto import RAIZ
from .memoria import serializar


def executar(nome):
    def rodar(*args):
        return subprocess.check_output([str(RAIZ/'f'),*args],cwd=RAIZ,text=True,
                                       env=os.environ.copy())

    def decidir(op,*args):
        return json.loads(rodar('decidir',op,nome,*args,'--json'))

    projeto = Path(decidir('exemplo')['projeto'])
    rodar('estado','iniciar',nome)
    pedidos = dict(cadeia='os tentáculos parecem colados nas costas',
                   cor='Quero preto, vermelho e roxo. O rosto desaparece no fundo escuro.')
    for chave,fala in pedidos.items():
        rodar('estado','pedido',nome,chave,fala)
    rodar('construir',nome)
    saida = dict(esquema=1,origem='projeto sintético, escolhas simuladas, sem aprovação',projeto=str(projeto))
    for chave in pedidos:
        d = decidir('diagnosticar','--pedido-id',chave,'--acao','run')
        args = ['--diagnostico',d['id'],'--simulado']
        if chave=='cadeia' and not d['referencias'].get('amp_ponta'):
            args += ['--meta','9.6']
        l = decidir('orientar',*args)
        e = decidir('testar','--plano',l['id'])
        v = decidir('validar','--diagnostico',d['id'],'--ensaio',e['id'])
        if v['rejeicoes']:
            raise ValueError(v['rejeicoes'])
        volta = decidir('reverter','--ensaio',e['id'])
        par = json.loads(Path(e['detalhes']).read_text())['ordem']
        i = next(i for i,t in enumerate(par) if t['valores']==l['candidatos'][1])
        voto = decidir('avaliar','--ensaio',e['id'],'--escolha','AB'[i],'--simulado','--motivo','prefiro a dose menor nesta corrida')
        proxima = decidir('orientar',*args)
        outra = decidir('preferencias','--contexto','ataque')
        decidir('avaliar','--ensaio',e['id'],'--escolha','invalidar')
        sem = decidir('orientar',*args)
        if outra or not volta['identico'] or proxima['candidatos'][0]!=voto['resultado']['valores'] or sem['candidatos']!=l['candidatos']:
            raise ValueError('falhou isolamento, reversão ou reordenação')
        saida[chave] = dict(diagnostico=d,plano=l,ensaio=e,validacao=v,reversao=volta,
                            voto_simulado=voto,com_escolha=proxima['candidatos'][0],apos_invalidar=sem['candidatos'][0],
                            preferencias_ataque=outra)
    saida['sequencias'] = decidir('sequencias')
    saida['combinada'] = combinar(projeto,saida,rodar)
    arquivo = projeto/'trabalho/demonstracao.json'
    arquivo.write_text(json.dumps(json.loads(serializar(saida)),ensure_ascii=False,indent=2))
    return dict(esquema=1,demonstracao=str(arquivo),origem=saida['origem'],combinada=saida['combinada'],
                **{k:dict(antes=saida[k]['plano']['inicial'],depois=saida[k]['validacao']['observado'],
                          previas=saida[k]['ensaio']['previas'],com_escolha=saida[k]['com_escolha'],
                          apos_invalidar=saida[k]['apos_invalidar']) for k in pedidos})


def combinar(projeto,saida,rodar):
    """Reconstrói as duas etapas em conjunto na arraia e verifica os dois arquivos finais."""
    import shutil
    from .. import estado
    from ..projeto import Projeto
    from .intervencao import sha
    from .exemplo import criar

    Q = Projeto(criar(projeto/'.decisoes/combinada'))
    tarefas = [('cor','02_textura.py','pele.tex'),('cadeia','03_animacao.py','anim/run.anm')]
    for k,etapa,rel in tarefas:
        origem = Path(saida[k]['validacao']['arquivo']).parents[len(Path(rel).parts)+1]
        shutil.copyfile(origem/etapa,Q.pasta/etapa)
    rodar('construir',str(Q.pasta))
    if estado.desatualizadas(Q.pasta):
        raise ValueError('construção combinada incompleta')
    hashes = {}
    for k,_,rel in tarefas:
        hashes[k] = sha(Q.novo(rel))
        if hashes[k]!=saida[k]['validacao']['sha']:
            raise ValueError('o arquivo mudou depois de combinar as etapas')
    return dict(copia=str(Q.pasta),sha256=hashes,aprovacao=None)
