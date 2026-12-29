"""Ponta a ponta via CLI, apenas no projeto descartável da arraia."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from forja.catalogo_comparacao import registrar_construcao
from testes.teste_controle_local import criar


def executar():
    with TemporaryDirectory() as raiz:
        p = criar(Path(raiz)/'teste')
        registrar_construcao(p, 'Arraia sintética do controle do cotovelo')
        def chamar(op,*args):
            return json.loads(subprocess.check_output(['./f','decidir',op,p.name,'--json',*args],
                env=dict(os.environ,FORJA_SKINS=raiz,FORJA_SEM_REDE='1')))
        q = chamar('consultar','--clipe','Run','--lado','esquerdo','--regiao','bracos','--quadros','24:36')
        arquivo = Path(raiz)/'consulta.json'
        arquivo.write_text(json.dumps(q))
        d = chamar('diagnosticar','--consulta',str(arquivo),'--pedido','ensaiar maior flexão na cópia')
        l = chamar('orientar','--diagnostico',d['id'],'--meta','4','--orcamento','2')
        e = chamar('testar','--plano',l['id'])
        v = chamar('validar','--diagnostico',d['id'],'--ensaio',e['id'])
        r = chamar('reverter','--ensaio',e['id'])
        sha = lambda f: hashlib.sha256(Path(f).read_bytes()).hexdigest()
        assert r['identico'] and sha(r['arquivo'])==sha(p/'original/anim/run.anm')==q['atual']['sha256']
        assert not v['rejeicoes'] and v['sha']!=q['atual']['sha256']
        assert v['medidas']['janelas'][0]['frames']==q['atual']['janelas'][0]['frames']
        return dict(simulacao=True,antes=q['atual']['sha256'],depois=v['sha'],restaurado=sha(r['arquivo']),
                    flexao_graus=[v['inicial']['flexao_graus'],v['observado']],
                    amplitude=[q['atual']['amplitude'],v['medidas']['amplitude']],rejeicoes=v['rejeicoes'])


if __name__=='__main__':
    print(json.dumps(executar()))
