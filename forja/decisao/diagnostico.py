"""Contrato comum da consulta, antes de construir qualquer alternativa."""
import json
from pathlib import Path

from .. import estado
from ..base import BASE, BANCO, cor, procedencia
from ..catalogo_comparacao import consultar as catalogar
from ..projeto import Projeto
from . import cores, movimento, memoria, intencao


def perfil(P):
    cfg = json.loads((P.pasta/'decisao.json').read_text())
    for k in ('textura','mascara'):
        if k in cfg and (Path(cfg[k]).is_absolute() or '..' in Path(cfg[k]).parts):
            raise ValueError('use caminho relativo dentro do projeto')
    if 'principal' in P.modelos():
        for k in ('skl','animacoes'):
            if k in P.modelos()['principal']:
                rel = Path(P.rel('principal',k))
                if rel.is_absolute() or '..' in rel.parts:
                    raise ValueError('arquivo fora do projeto')
    return cfg


def versao(P, rel):
    dados = [BASE/'dados'/n for n in ('intencoes.json','cor_padroes.json','estatistica.json')]
    dados += [BANCO,Path(str(BANCO)+'-wal'),P.pasta/'estado.json']
    if rel:
        dados += [P.orig(rel),P.novo(rel)]
    dados.extend(x for x in P.original.rglob('*') if x.is_file())
    return estado.marca_diagnostico(P.pasta,dados)


def conferir(P,d):
    if versao(P,d['arquivo'])!=d['versao']:
        raise ValueError('versão mudou, diagnostique novamente')


def medir(P,cfg,rel,arq,contra_riot=True):
    completo = 'bin' in P.modelos()['principal'] and arq==P.novo(rel)
    if rel.endswith('.tex'):
        r = cores.medir(*cores.ler(P.pasta,cfg,arq))
        if completo and contra_riot and BANCO.exists():
            r['camera'] = cor.comparar(P)
        return r
    r = movimento.medir_anm(movimento.ler(P,cfg,arq),cfg)
    if completo:
        r['malha'] = movimento.malha(P,rel)
    return r


def _conferir_consulta(P,consulta):
    """A consulta traz comparações prontas: valem as do catálogo de agora, com as mesmas referências."""
    antes = consulta.get('catalogo') or {}
    agora = catalogar(P.pasta,ids=[x['id'] for x in antes.get('registros',[]) if x['papel']=='referencia'])
    if antes.get('assinatura') and antes['assinatura']!=agora['assinatura']:
        raise ValueError('consulta obsoleta, o registro do catálogo mudou')
    if antes.get('estado')!='ok':
        agora = agora | dict(estado='inconclusivo',assinatura=None,motivo=agora['motivo'] or 'consulta feita sem registro provado, refaça')
    return consulta | dict(catalogo=agora)


def diagnosticar(nome, acao='run', pedido='', regiao=None, clipe=None, usuario='local', pedido_id=None, consulta=None):
    P = Projeto(nome)
    p = P.pasta
    hist = estado.ler(p) if (p/'estado.json').exists() else dict(pedidos=[],vereditos=[])
    if pedido_id:
        pedido = estado.item(hist,pedido_id)['fala']
    if not pedido.strip():
        raise ValueError('informe o pedido literal ou seu ID')
    if consulta is not None:
        from . import braco
        cfg = perfil(P) if (p/'decisao.json').is_file() else {}
        return braco.diagnosticar(P,cfg,_conferir_consulta(P,consulta),pedido,usuario)
    leitura = intencao.interpretar(pedido,('animacao','soltas','virada','troca','rosto','cor'))
    cromatico = leitura['cores'] or any(x['dominio']=='cor' for x in leitura['construtos'])
    regiao = regiao or ('rosto' if cromatico else 'tentaculos' if 'soltas' in leitura['regioes'] else 'corpo')
    cat = intencao.categoria(acao) or acao
    if regiao not in ('rosto','tentaculos','soltas'):
        from ..base import relatorio
        from ..projeto import SKINS
        alvo = P.nome if p==(SKINS/P.nome).resolve() else str(p)      # fora de skins/, o nome acharia outro projeto
        if cat=='corre':
            from .corrida import diagnosticar as corrida
            r = corrida(alvo,clipe or 'Run')
        else:
            r = relatorio.dados(alvo,[clipe or acao],contra='riot:'+alvo)
        return memoria.salvar(p,'consulta',pedido=pedido,leitura=leitura,relatorio=r,
                              limite='consulta sem controle automático',versao=estado.marca(p))
    cfg = perfil(P)
    cor_ = regiao=='rosto'
    rel = cfg['textura'] if cor_ else P.anims()[P.nome_anim(clipe or acao)]
    v = versao(P,rel)
    catalogo = catalogar(p)
    provado = catalogo['estado']=='ok'
    atual = medir(P,cfg,rel,P.novo(rel),provado)
    refs = dict(selecionadas=[])
    if provado:
        try:
            original = medir(P,cfg,rel,P.orig(rel))
        except (FileNotFoundError,KeyError,ValueError) as erro:
            original = dict(indisponivel=str(erro))
        refs = cores.referencias(leitura['cores'],atual,P.campeao) if cor_ else movimento.referencias(cat,atual,P.campeao)
        catalogo = catalogar(p,ids=[f"{x['ch']}/{x['skin']}" for x in refs['selecionadas']])      # as linhas que deram os números entram na assinatura
        if catalogo['estado']!='ok':
            refs = dict(selecionadas=[])
    sem_registro = [] if catalogo['estado']=='ok' else ['catálogo inconclusivo: '+catalogo['motivo']]
    if not provado:
        original = dict(indisponivel=sem_registro[0])
    if sem_registro:
        refs['limite'] = sem_registro[0]
    if cor_:
        hip = ['baixo contraste de luminosidade no rosto','competição com destaques do corpo']
        evidencia = dict(contraste=atual['contraste'],area_pct=atual['area_pct'],proxima='conferir foco na câmera em dois fundos')
    else:
        hip = ['base móvel','cadeia rígida','resposta independente']
        causa = atual['localizacao'].get('causa')
        hip.sort(key=lambda h:h!=causa)
        evidencia = dict(local=atual['localizacao'],ancora_m=atual['ancora_m'],amplitude_graus=atual['amp_ponta'],
                         proxima='inspecionar ponta e portador na aceleração, curva e parada')
    contexto = dict(acao=cat,regiao=regiao,arquivo=rel,campeao=P.campeao,projeto=str(p.resolve()))
    fontes,_ = procedencia.conjuntos()
    conjunto = fontes['cor_padroes' if cor_ else 'estatistica']
    return memoria.salvar(p,'diagnostico',catalogo=catalogo,conjunto=conjunto,patch_banco=procedencia._patch(),versao=v,pedido=pedido,pedido_id=pedido_id,contexto=contexto,
        usuario=usuario,arquivo=rel,original=original,atual=atual,referencias=refs,hipoteses=hip,evidencia=evidencia,
        protegidos=[x['id'] for x in hist['pedidos'] if x['situacao']=='aprovado'],
        ultima_aprovacao=next((x for x in reversed(hist['vereditos']) if x['juizo']=='aprovado'),None),
        leitura=leitura,origem='cálculo no arquivo exportado, classificação inferida',confianca='exploratória',
        limite='; '.join([*sem_registro,'sem gameplay, latência de clique indeterminada, sem reconstrução de aprovação sem arquivo']),
        alvo=cfg['mascara'] if cor_ else cfg['cadeia'],unidade='ΔL OKLab' if cor_ else 'graus relativos ao portador')
