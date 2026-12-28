"""Confere os vínculos da validação sem importar o renderizador nem recalcular medidas."""
import json
import re
from . import estado, integral, operacao


def ferramenta():
    """Assinatura do que mede e julga. O Visor só mostra: mexer nele não joga fora medida nem investigação."""
    raiz = estado.RAIZ / 'forja'
    return estado._assinatura([*(f for f in raiz.rglob('*.py') if not f.name.startswith('visor')), *estado._nucleo()])


def entrega(p):
    return p / 'entrega' / f"{p.name}_{estado._config(p).get('versao')}.fantome"


def ler(f):
    return json.loads(f.read_text(encoding='utf8')) if f.is_file() else None


def entradas(p, inv):
    d = p / '.investigacao'
    arquivos = [d / f"{inv['id']}.json", d / inv['antes'], *_protegidos(d, inv)]
    for ref in (inv.get('conclusao') or {}).get('referencias', []):
        if ref.get('imagem'):
            arquivos.append(p / ref['imagem'])
        if ref.get('arquivo'):
            arquivos.append(estado.RAIZ / ref['arquivo'])
    arquivos.extend(f for f, _ in integral.arquivos_do_plano(p, inv))
    return estado._assinatura(arquivos)


def _protegidos(d, inv):
    """{cópia da versão de partida: assinatura}, só do que as regiões protegidas releem."""
    z = inv.get('protegidos') or {}
    return {d / z['pasta'] / rel: s for rel, s in z.get('arquivos', {}).items()}


def pendencias(p, x, inv):
    i = x['id']
    if not inv:
        return [f'{i}: sem investigação. Rode ./f investigar {p.name} {i}']
    if any(inv.get(k) != x[k] for k in ('id', 'fala', 'rejeicoes')) or not set(x['clipes']) <= set(inv['clipes']):
        return [f'{i}: pedido mudou ou voltou. Rode ./f investigar {p.name} {i} --refaz']
    c = inv.get('conclusao')
    if not c:
        return [f'{i}: investigação aberta, sem conclusão']
    erros = []
    if inv.get('ferramenta') != ferramenta():
        erros.append(f'{i}: a ferramenta mudou desde a fotografia inicial. Rode ./f investigar {p.name} --renova, que refaz todos os pedidos com o que já estava escrito')
    if not c.get('criterios') and not c.get('pintura') and not c.get('sem_medida'):
        erros.append(f'{i}: conclusão sem critérios nem justificativa visual')
    pede = ('direcao', 'muda') if c.get('tipo') == 'criacao' else ('causa', 'hipoteses')          # skin ou peça nova não tem defeito a explicar
    if inv.get('marca') != c.get('marca') or not all(c.get(k) for k in pede):
        erros.append(f'{i}: faltam ' + ('a direção e o que muda, vinculados' if 'direcao' in pede else 'causa e hipóteses vinculadas') + ' à versão de partida')
    if 'direcao' in pede and not (c.get('protege') or c.get('sem_protecao')):
        erros.append(f'{i}: criação sem região protegida nem motivo em sem_protecao: falta a proteção')
    foto = p / '.investigacao' / inv['antes']
    if not foto.is_file() or estado.sha(foto) != inv.get('sha_antes'):
        erros.append(f'{i}: fotografia inicial ausente ou alterada')
    guardados = _protegidos(foto.parent, inv)
    if c.get('protege') and (not guardados or any(not f.is_file() or estado.sha(f) != s for f, s in guardados.items())):
        erros.append(f'{i}: cópia de partida das regiões protegidas ausente ou alterada')
    for r in c.get('referencias', []):
        for campo, raiz in [('imagem', p), ('arquivo', estado.RAIZ)]:
            if r.get(campo):
                f = raiz / r[campo]
                if not f.is_file() or estado.sha(f) != r.get('sha_' + campo):
                    erros.append(f'{i}: referência ausente ou alterada em {f}')
    return erros


def portao(p, e, m, revisao=False, so_base=False):
    """`revisao`: cobra também as duas passagens do revisor, que só existem depois de `validar`. `so_base`: só o que torna qualquer comparação inválida
    (investigação, plano, catálogo e laudo desta versão), para as passagens recusarem antes de o revisor olhar. -> (o que impede, ressalvas)"""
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
        if c.get('tipo') == 'criacao':
            avisos.append(f"{i}: criação, sem causa investigada. Direção: {c['direcao']}")
        if c.get('sem_medida'):
            avisos.append(f"{i}: só avaliação visual. {c['sem_medida']}")
        if c.get('sem_cena'):
            avisos.append(f"{i}: sem composição com efeito. {c['sem_cena']}")
        if not c.get('protege'):
            avisos.append(f"{i}: nenhuma região protegida foi comparada. {c.get('sem_protecao') or 'A conclusão não disse por quê'}")
        avisos.extend(f"{i}: {z['nome']} saiu de propósito. {z['ausente']}" for z in c.get('protege') or [] if z.get('ausente'))
        if parados := [z['nome'] for z in c.get('protege') or [] if not z.get('ausente') and 'movimento' not in z['compara']]:
            avisos.append(f"{i}: regiões protegidas sem comparar o movimento: {', '.join(parados)}")
        if inv['antes_de'] != 'agora' and not inv.get('copia'):
            avisos.append(f"{i}: investigação retrospectiva com {inv['antes_de']}")
    if not any(x['situacao'] == 'aberto' for x in e['pedidos']):
        erros.append('nenhum pedido em julgamento')
    if so_base and not erros:
        invs = {i: ler(d / f'{i}.json') for i in assinaturas}
        planos, partidas, _, faltas = integral.abrir(p, e, invs)
        erros = faltas or integral.recusas(p, planos, partidas, invs)
    v = ler(p / 'trabalho/validacao.json')
    if not v or v.get('marca') != m or v.get('ferramenta') != ferramenta():
        return erros + [f'medidas ausentes ou desatualizadas. Rode ./f validar {p.name}'], juntar(avisos, assinaturas)
    if any(v['investigacoes'].get(i) != s for i, s in assinaturas.items()) or v.get('excecoes') != estado._assinatura([d / 'aceitas.json']):
        erros.append('investigação ou ressalvas mudaram. Repita ./f validar')
    faltas, ditos = operacao.recusas(estado, p, v, assinaturas)
    erros.extend(faltas)
    avisos.extend(ditos)
    if so_base:
        return erros, juntar(avisos, assinaturas)
    obrigatorios, falham = {'cobertura', 'estrutura', 'regressoes'}, {x['nome'] for x in v['itens'] if x['ok'] is not True}
    for i in assinaturas:
        inv = ler(d / f'{i}.json')
        if inv['conclusao'].get('criterios'):
            obrigatorios.add('criterios ' + i)
        if inv['conclusao'].get('protege'):
            obrigatorios.add('protecao ' + i)
            regioes = v.get('protecoes', {}).get(i, [])
            if f'protecao {i}' not in falham and ([z['nome'] for z in regioes] != [z['nome'] for z in inv['conclusao']['protege']]
                    or any(z.get('estado') not in ('ok','ausente') for z in regioes)):
                erros.append(f'{i}: seleção protegida incompleta ou não preservada')
        for clipe in inv['conclusao'].get('cenas', {}):
            obrigatorios.add(f'cena {i} {clipe}')
            cena = v.get('cenas', {}).get(i, {}).get(clipe, {})
            imagens = cena.get('pranchas', {})
            if f'cena {i} {clipe}' not in falham and (cena.get('ok') is not True or not imagens or
                    any(not (p / f).is_file() or estado.sha(p / f) != s for f,s in imagens.items())):
                erros.append(f'{i}: cena {clipe} inconclusiva ou prancha ausente ou alterada')
    if not estado._config(p).get('sintetico'):
        obrigatorios.update(('varredura', 'integridade', 'pacote'))
        arq = entrega(p)
        if not arq.is_file() or v.get('entrega') != estado._assinatura([arq]):
            erros.append('o .fantome mudou ou sumiu depois da validação')
    for i in v['itens']:
        obrigatorios.discard(i['nome'])
        if i['ok'] is not True:
            erros.append(f"{i['nome']}: {i['detalhe']}" + (f" ({i['lista'][0]})" if i['lista'] else '') + (f". {i['faca']}" if i.get('faca') else ''))
    if obrigatorios:
        erros.append('verificações ausentes: ' + ', '.join(sorted(obrigatorios)))
    if assinaturas:
        invs = {i: ler(d / f'{i}.json') for i in assinaturas}
        faltas, ditos, _ = integral.conferir(p, e, m, v, invs, estado._config(p), estado.selos(p, e) if revisao else None)
        erros.extend(faltas)
        avisos.extend(ditos)
    avisos.extend(v.get('avisos', []))
    avisos.extend(f"piora aceita em {z['medida']}: {z['porque']}" for z in v['aceitas'] if z['casos'])
    return erros, juntar(avisos, {*assinaturas, *(c for L in v.get('cenas', {}).values() for c in L)})


def juntar(avisos, ids):
    """A ressalva que vale para vários pedidos, ou para vários clipes, sai uma vez, com a lista deles. Com 17 abertos eram 110 linhas quase iguais, e a que importava sumia no meio."""
    r = {}
    for s in avisos:
        i, _, t = s.partition(': ')
        r.setdefault(t if i in ids else s, []).extend([i] if i in ids else [])
    return [f'{", ".join(D[:3])}{f" e mais {len(D) - 3}" if len(D) > 3 else ""}: {t}' if D else t for t, D in r.items()]


def ja_dito(erro, falham):
    """A recusa repete uma linha que a tabela de `validar` já mostrou? falham: os nomes das linhas que não passaram."""
    quem = re.sub('^(pedido|qualidade|regressao) ', '', erro.partition(':')[0]).replace('criterio ', 'criterios ')
    return any(quem in (n, ' '.join(n.split()[:2])) for n in falham)
