"""Confere os vínculos da validação sem importar o renderizador nem recalcular medidas."""
import json
from . import estado


def ferramenta():
    raiz = estado.RAIZ / 'forja'
    return estado._assinatura([*raiz.rglob('*.py'), *estado._nucleo()])


def entrega(p):
    return p / 'entrega' / f"{p.name}_{estado._config(p).get('versao')}.fantome"


def ler(f):
    return json.loads(f.read_text(encoding='utf8')) if f.is_file() else None


def entradas(p, inv):
    d = p / '.investigacao'
    arquivos = [d / f"{inv['id']}.json", d / inv['antes']]
    for ref in (inv.get('conclusao') or {}).get('referencias', []):
        if ref.get('imagem'):
            arquivos.append(p / ref['imagem'])
        if ref.get('arquivo'):
            arquivos.append(estado.RAIZ / ref['arquivo'])
    return estado._assinatura(arquivos)


def pendencias(p, x, inv):
    i = x['id']
    if not inv:
        return [f'{i}: sem investigação. Rode ./f investigar {p.name} {i}']
    if any(inv.get(k) != x[k] for k in ('id', 'fala', 'rejeicoes')) or not set(x['clipes']) <= set(inv['clipes']):
        return [f'{i}: pedido mudou ou voltou. Rode ./f investigar {p.name} {i} --refaz']
    c = inv.get('conclusao')
    if not c:
        return [f'{i}: investigação aberta, sem causa nem critério']
    erros = []
    if inv.get('ferramenta') != ferramenta():
        erros.append(f'{i}: a ferramenta mudou desde a fotografia inicial. Repita a investigação na versão de partida')
    if not c.get('criterios') and not c.get('sem_medida'):
        erros.append(f'{i}: conclusão sem critérios nem justificativa visual')
    if inv.get('marca') != c.get('marca') or not c.get('hipoteses') or not c.get('causa'):
        erros.append(f'{i}: faltam causa e hipóteses vinculadas à versão de partida')
    foto = p / '.investigacao' / inv['antes']
    if not foto.is_file() or estado.sha(foto) != inv.get('sha_antes'):
        erros.append(f'{i}: fotografia inicial ausente ou alterada')
    for r in c.get('referencias', []):
        for campo, raiz in [('imagem', p), ('arquivo', estado.RAIZ)]:
            if r.get(campo):
                f = raiz / r[campo]
                if not f.is_file() or estado.sha(f) != r.get('sha_' + campo):
                    erros.append(f'{i}: referência ausente ou alterada em {f}')
    return erros


def portao(p, e, m):
    d = p / '.investigacao'
    erros, avisos, assinaturas = [], [], {}
    for x in e['pedidos']:
        if x['situacao'] != 'aberto':
            continue
        i = x['id']
        inv = ler(d / f'{i}.json')
        faltas = pendencias(p, x, inv)
        erros.extend(faltas)
        if faltas:
            continue
        assinaturas[i] = entradas(p, inv)
        c = inv['conclusao']
        if c.get('sem_medida'):
            avisos.append(f"{i}: só avaliação visual. {c['sem_medida']}")
        if inv['antes_de'] != 'agora':
            avisos.append(f"{i}: investigação retrospectiva com {inv['antes_de']}")
    v = ler(p / 'trabalho/validacao.json')
    if not v or v.get('marca') != m or v.get('ferramenta') != ferramenta():
        return erros + [f'medidas ausentes ou desatualizadas. Rode ./f validar {p.name}'], avisos
    if any(v['investigacoes'].get(i) != s for i, s in assinaturas.items()) or v.get('excecoes') != estado._assinatura([d / 'aceitas.json']):
        erros.append('investigação ou ressalvas mudaram. Repita ./f validar')
    obrigatorios = {'cobertura', 'estrutura', 'regressoes'}
    for i in assinaturas:
        inv = ler(d / f'{i}.json')
        if inv['conclusao'].get('criterios'):
            obrigatorios.add('criterios ' + i)
    if not estado._config(p).get('sintetico'):
        obrigatorios.update(('integridade', 'pacote'))
        arq = entrega(p)
        if not arq.is_file() or v.get('entrega') != estado._assinatura([arq]):
            erros.append('o .fantome mudou ou sumiu depois da validação')
    for i in v['itens']:
        obrigatorios.discard(i['nome'])
        if i['ok'] is not True:
            erros.append(f"{i['nome']}: {i['detalhe']}" + (f" ({i['lista'][0]})" if i['lista'] else ''))
    if obrigatorios:
        erros.append('verificações ausentes: ' + ', '.join(sorted(obrigatorios)))
    avisos.extend(v.get('avisos', []))
    avisos.extend(f"piora aceita em {z['medida']}: {z['porque']}" for z in v['aceitas'] if z['casos'])
    return erros, avisos
