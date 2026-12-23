"""Registros privados por projeto. Veredito de comparação não aprova a skin."""
import hashlib
import json
import re
import uuid
import time
from pathlib import Path

from .. import estado


def serializar(x):
    return json.dumps(x, ensure_ascii=False, allow_nan=False, sort_keys=True, default=lambda v:v.item())


def hash_de(x):
    return hashlib.sha256(serializar(x).encode()).hexdigest()


def raiz(p):
    return Path(p) / '.decisoes'


def caminho(p, i):
    if not re.fullmatch('[a-f0-9]{24}', i):
        raise ValueError('ID inválido')
    return raiz(p) / (i+'.json')


def salvar(p, tipo, **dados):
    r = dict(esquema=1,tipo=tipo,quando=estado.agora(),**dados)
    i = hash_de(r)[:24]
    dest = caminho(p,i)
    dest.parent.mkdir(exist_ok=True)
    if not dest.exists():
        with dest.open('x') as f:
            f.write(serializar(r))
    return dict(id=i,**r)


def ler(p, i, tipo):
    r = json.loads(caminho(p,i).read_text())
    if r['tipo']!=tipo or hash_de(r)[:24]!=i:
        raise ValueError('tipo incorreto ou registro adulterado')
    return r


def preferencias(p, contexto=None, usuario='local', todas=False):
    casos = []
    for f in raiz(p).glob('*.voto'):
        v = json.loads(f.read_text())
        if v['usuario']!=usuario or (not todas and not v['ativa']):
            continue
        if contexto is None or all(v['contexto'].get(k)==x for k,x in contexto.items()):
            casos.append(v)
    return sorted(casos,key=lambda v:v['quando'],reverse=True)


def avaliar(p, ensaio, escolha, usuario='local', motivo='', regressao='', simulado=False):
    e = ler(p,ensaio,'ensaio')
    if usuario!=e['usuario']:
        raise ValueError('comparação de outro usuário')
    dest = caminho(p,ensaio).with_suffix('.voto')
    if escolha in ('esquecer','invalidar'):
        if not dest.exists():
            raise ValueError('sem escolha anterior')
        if escolha=='esquecer':
            dest.unlink()
            return dict(esquecida=True)
        v = json.loads(dest.read_text())
        v['ativa'] = False
    else:
        if escolha not in ('A','B','empate','nenhuma') or len(e['ordem'])!=2:
            raise ValueError('exige um par avaliado e A, B, empate ou nenhuma')
        alternativa = e['ordem']['AB'.index(escolha)] if escolha in ('A','B') else None
        v = dict(ensaio=ensaio,contexto=e['contexto'],usuario=usuario,escolha=escolha,
                 resultado=alternativa,motivo=motivo,regressao=regressao,ativa=True,
                 origem='simulação' if simulado else 'humana',quando=time.time_ns())
    tmp = dest.with_suffix('.'+uuid.uuid4().hex)
    tmp.write_text(serializar(v))
    tmp.replace(dest)
    return v


def comparar_modelo(p, contexto, usuario='local', minimo=30):
    """Bradley–Terry com utilidade linear e quadrática da dose, dentro de um único contexto."""
    import numpy as np
    linhas = []
    for v in reversed(preferencias(p, contexto, usuario)):
        if v['origem']!='humana' or v['escolha'] not in ('A','B') or v['contexto']!=contexto:
            continue
        e = ler(p,v['ensaio'],'ensaio')
        plano = ler(p,e['plano'],'plano')
        x = [a['valores'][plano['controle']]/plano['limites'][1] for a in e['ordem']]
        linhas.append((*x,int(v['escolha']=='A')))
    if len(linhas)<max(10,minimo):
        return dict(n=len(linhas),estado='dados insuficientes')
    a,b,y = np.array(linhas).T
    X = np.column_stack((a-b,a*a-b*b))
    n = int(.8*len(y))
    beta = np.zeros(2)
    for _ in range(25):
        z = X[:n]
        prob = 1/(1+np.exp(-z@beta))
        H = z.T @ ((prob*(1-prob))[:,None]*z)+np.eye(2)
        beta -= np.linalg.solve(H,z.T@(prob-y[:n])+beta)
    ultima = a[n-1] if y[n-1] else b[n-1]
    regra = np.abs(a[n:]-ultima)<np.abs(b[n:]-ultima)
    return dict(n=len(y),treino=n,reserva=len(y)-n,acerto_modelo=float(np.mean((X[n:]@beta>0)==y[n:])),
                acerto_ultimo=float(np.mean(regra==y[n:])),estado='avaliação temporal, sem ativação automática')
