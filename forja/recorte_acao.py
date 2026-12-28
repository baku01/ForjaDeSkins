"""Recorte de ação: uma receita diz o que olhar numa ação, e a mesma receita se aplica a qualquer skin trocando só o ID.

A receita escolhe a ação ou o clipe, a fase e a janela, o lugar do corpo e os parâmetros de movimento, pele e efeito. Aqui nada é medido: quem responde são as consultas de `acervo_movimento`, `acervo_deformacao` e `acervo_vfx`.
Cada número sai com o relógio em que vale e com a origem: declarado no arquivo, medido na reprodução do arquivo, calculado, inferido ou suposto. Nada é observado no cliente do jogo.
O que não foi lido sai em `desconhecidos`, com o motivo; nunca vira zero."""
import hashlib
import json
import re
from collections import Counter, defaultdict

import numpy as np

from . import acervo_deformacao as ad, acervo_movimento as am

VERSAO = 1                                              # da receita: muda quando uma receita antiga deixar de significar o mesmo
MAX_CLIPES, MAX_PECAS, TUDO = 4, 40, 1_000_000
ONDE = ('lado', 'osso')
BLOCOS = dict(movimento=('parametros', 'componente', *ONDE), pele=('parametros', 'regiao', *ONDE), vfx=('parametros', 'componente', *ONDE))
CAMPOS = ('versao', 'nome', 'nota', 'selecao', 'janela', 'corpo', *BLOCOS, 'guia', 'limite')
MODULO = dict(movimento='movimento', pele='deformacao', vfx='vfx')
RELOGIOS = dict(clipe='quadro do ANM no ritmo do grafo. ms desde o quadro 0; fase_do_clipe de 0 a 1; fase_do_trecho é a fração da ocorrência recortada',
                efeito='ms desde o disparo do efeito, na conta da base. Não é somado ao quadro do clipe: os arquivos não provam a velocidade em que o jogo toca o efeito',
                nenhum='valor sem instante')

# nome: (unidade, relógio, o que é)
MOVIMENTO = dict(
    amplitude=('comprimentos da peça', 'nenhum', 'excursão da ponta vista da base, no trecho'), velocidade=('comprimentos da peça/s', 'clipe', 'maior velocidade da ponta no trecho'),
    aceleracao=('comprimentos da peça/s²', 'clipe', 'maior aceleração da ponta no trecho'), comprimento_min=('razão, repouso = 1', 'clipe', 'peça mais curta no trecho'),
    comprimento_max=('razão, repouso = 1', 'clipe', 'peça mais longa no trecho'), torcao=('graus', 'clipe', 'maior giro em torno do próprio eixo no trecho, com sinal, no osso que mais torce'),
    **{f'clipe.{k}': (dict(amplitude='comprimentos da peça', vel95='comprimentos da peça/s', acel95='comprimentos da peça/s²', giro='graus', torcao='graus', comp_min='razão, repouso = 1', comp_max='razão, repouso = 1', pico='fração do clipe',
                           recupera_ms='ms', atraso_ms='ms', atraso_corr='correlação').get(k, x), 'nenhum', f'do clipe inteiro, a janela não muda este número: {x}') for k, x in am.UNIDADES.items()})
RAZOES = ('s1', 's2', 'area', 'u', 'v')                 # 1 é o repouso: 0,5 é tão forte quanto 2
# nome: (unidade, relógio, origem, eixo do guia, o que é)
VFX = dict(
    disparo=('quadro', 'clipe', 'declarado', 'tempo', 'quando o arquivo manda o efeito nascer'), fim_do_evento=('quadro', 'clipe', 'declarado', 'tempo', 'até quando o evento o mantém'),
    fim_cedo=('quadro', 'clipe', 'calculado', 'tempo', 'o mais cedo que o efeito pode acabar, pela vida escrita nos emissores e pelo ritmo do grafo'), fim_tarde=('quadro', 'clipe', 'calculado', 'tempo', 'o mais tarde que ele pode acabar'),
    vinculo=('nome', 'nenhum', 'calculado', 'validacao', 'confirmado, provavel ou sem uso provado: que prova liga o efeito a este clipe'), marco=('quadro', 'clipe', 'calculado', 'tempo', 'batida, conjuração e primeiro efeito do clipe'),
    vida_ms=('ms', 'efeito', 'calculado', 'tempo', 'fim do último emissor'), pico_ms=('ms', 'efeito', 'calculado', 'tempo', 'maior energia'), visivel_ms=('ms', 'efeito', 'calculado', 'tempo', 'tempo à vista'),
    raio=('unidades do jogo', 'nenhum', 'calculado', 'forma', 'alcance do maior emissor'), area=('unidades do jogo ao quadrado', 'nenhum', 'calculado', 'forma', 'área pintada'),
    contraste=('como na base', 'nenhum', 'calculado', 'valor', 'contraste de valor'), valor=('0 a 1', 'nenhum', 'calculado', 'valor', 'percentil 95 do valor'),
    saturacao=('0 a 1', 'nenhum', 'calculado', 'cor', 'mediana da saturação'), camadas_no_pico=('contagem', 'nenhum', 'calculado', 'forma', 'emissores vivos no pico'),
    emissores=('contagem', 'nenhum', 'declarado', 'forma', 'emissores do sistema'), papel=('nome', 'nenhum', 'inferido', 'gameplay', 'papel lido no nome do sistema'))
DA_LINHA = ('fim_cedo', 'fim_tarde', 'vinculo', 'marco')
DA_BASE = dict(pico_ms=('energia_pico_s', 1000), visivel_ms=('visivel_s', 1000), raio=('raio', 1), area=('area', 1), contraste=('contraste', 1), valor=('v95', 1), saturacao=('s50', 1), camadas_no_pico=('camadas_no_pico', 1))


def parametros_vfx():
    return dict(estado='ok', familia='vfx', parametros=[dict(nome=k, unidade=u, relogio=r, origem=o, eixo_do_guia=g, o_que=x) for k, (u, r, o, g, x) in VFX.items()], relogios=RELOGIOS,
                como_pedir='ahri/0 --acao Q --vfx --parametro disparo,pico_ms, ou o bloco vfx de uma receita. O princípio por trás: --guia-vfx EIXO', curva='com --detalhe, os intervalos de nascimento e fim de cada emissor, de linha_vfx')


def parametros():
    """O que cada bloco da receita aceita."""
    return dict(receita=dict(versao=VERSAO, campos=list(CAMPOS), blocos={k: list(v) for k, v in BLOCOS.items()}), relogios=RELOGIOS,
                movimento=[dict(nome=k, unidade=u, relogio=r, o_que=x) for k, (u, r, x) in MOVIMENTO.items()], pele=ad.parametros()['parametros'], vfx=parametros_vfx()['parametros'])


# ------------------------------------------------------------------ receita
def conferir(x):
    """A receita validada e completa. Campo desconhecido é recusado: ignorado, ela pareceria ter sido cumprida."""
    if not isinstance(x, dict):
        raise ValueError('a receita é um objeto JSON')
    if x.get('versao') != VERSAO:
        raise ValueError(f"receita na versão {x.get('versao')}: esta ferramenta lê a {VERSAO}")
    _so(x, CAMPOS, 'receita')
    sel, jan, corpo = (_bloco(x, k, c) for k, c in (('selecao', ('acao', 'clipe', 'max_clipes')), ('janela', ('fase', 'inicio', 'fim')), ('corpo', ('regiao', *ONDE))))
    if bool(sel.get('acao')) == bool(sel.get('clipe')):
        raise ValueError('selecao pede acao ou clipe, um dos dois')
    r = dict(versao=VERSAO, nome=x.get('nome'), selecao={k: v for k, v in sel.items() if v is not None} | dict(max_clipes=_inteiro(sel.get('max_clipes', MAX_CLIPES), 'max_clipes')), limite=_inteiro(x.get('limite', 3), 'limite'), guia=_lista(x.get('guia')))
    fase, a, b = jan.get('fase') or 'clipe', jan.get('inicio', 0), jan.get('fim', 1)
    if fase not in am.FASES or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (a, b)) or not 0 <= a < b <= 1:
        raise ValueError(f"janela: fase é {', '.join(am.FASES)}; inicio e fim são frações dela, de 0 a 1 e em ordem")
    r['janela'] = dict(fase=fase, inicio=float(a), fim=float(b))
    for d, campos in BLOCOS.items():
        if x.get(d) is None:
            continue
        y = x[d] if isinstance(x[d], dict) else dict(parametros=x[d])
        _so(y, campos, d)
        # Lugar do corpo vale para o que é do corpo. Efeito solto não está em braço nenhum: só o próprio bloco o filtra.
        herda = {} if d == 'vfx' else {('componente' if k == 'regiao' and d == 'movimento' else k): v for k, v in corpo.items()}
        y = {k: v for k, v in (herda | y).items() if v is not None}
        if y.get('lado') not in (None, 'esquerdo', 'direito', *(('centro',) if d == 'pele' else ())):
            raise ValueError(f"{d}: lado {y['lado']} não vale")
        y['parametros'] = _lista(y.get('parametros'))
        if not y['parametros']:
            raise ValueError(f'{d}: diga ao menos um parâmetro')
        for p in y['parametros']:
            if d == 'pele':
                ad._parametro(p)
            elif p not in (nomes := MOVIMENTO if d == 'movimento' else VFX):
                raise ValueError(f"{d}: parâmetro desconhecido: {p}. Aceita {', '.join(nomes)}")
        if d != 'pele' and 'componente' in y:
            y['componente'] = _lista(y['componente'])
        r[d] = y
    if not any(d in r for d in BLOCOS):
        raise ValueError('a receita não pede nada: falta movimento, pele ou vfx')
    return r


def _so(x, campos, onde):
    if fora := [k for k in x if k not in campos]:
        raise ValueError(f"{onde}: campo desconhecido {', '.join(fora)}. Aceita {', '.join(campos)}")


def _bloco(x, nome, campos):
    y = x.get(nome) or {}
    if not isinstance(y, dict):
        raise ValueError(f'{nome} é um objeto')
    _so(y, campos, nome)
    return y


def _lista(x):
    L = [] if x is None else [x] if isinstance(x, str) else x
    if not isinstance(L, list) or not all(isinstance(v, str) and v.strip() for v in L):
        raise ValueError(f'esperava um nome ou uma lista de nomes, veio {x!r}')
    return list(dict.fromkeys(v.strip() for v in L))


def _inteiro(x, nome):
    if isinstance(x, bool) or not isinstance(x, int) or x < 1:
        raise ValueError(f'{nome} é um inteiro positivo')
    return x


def _sha(x):
    return hashlib.sha256(json.dumps(x, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


# ------------------------------------------------------------------ relógio
def _sem_nome(n):
    return bool(re.fullmatch('[0-9a-f]{8}', n))


def _folhas(db, slot, sel):
    """-> (clipes que tocam um ANM, como o pedido foi lido)"""
    L = am._clipes(db, slot)
    por = {x['clipe'].lower(): x for x in L}
    if sel.get('clipe'):
        achados, como = am._achar(L, sel['clipe'])
        return list({y['clipe']: y for x in achados for y, _ in am._folhas(por, x)[0]}.values()), f"clipe {sel['clipe']}" + (f', achado por {como}' if como else '')
    casa, leitura = ad._acao(sel['acao'])
    acima = defaultdict(list)
    for x in L:
        for y, _ in am._folhas(por, x)[0] if not x['anm'] else ():
            acima[y['clipe']].append(x['clipe'])
    nomes = lambda x: [x['clipe'], *sorted(acima[x['clipe']])]
    r = [x | dict(chamado_por=nomes(x)[1:]) for x in L if x['anm'] and casa('|'.join(nomes(x)).lower(), x['categoria'])]
    # Primeiro o clipe de nome igual ao pedido, ou o que ele toca; depois os de nome mais curto. Nome em hexadecimal é clipe cujo nome não se conhece.
    pedido = sel['acao'].strip().lower()
    return sorted(r, key=lambda x: (pedido not in [n.lower() for n in nomes(x)], all(map(_sem_nome, nomes(x))), min(map(len, nomes(x))), x['clipe'])), leitura


def _relogio(m, db, slot, x, jan):
    """-> (relógio, folha da consulta de movimento, motivo da falta). Vale para qualquer corpo: não depende de haver braço."""
    r = m.consultar(db, slot, clipe=x['clipe'], **jan)
    f = next((f for f in r.get('folhas') or [] if f['anm'] == x['anm']), None)
    if f is None or f.get('intervalos') is None:
        return None, f, f"o ANM não pôde ser aberto ({(f or r).get('motivo') or (f or r).get('estado')}): sem ele não há quadro conferido"
    if not f['conteudo_confere']:
        return None, f, 'o ANM local não é o do catálogo: as medidas do índice não valem para ele'
    if not f['intervalos']:
        return None, f, f"fase {jan['fase']} indisponível: {f['detector']}"
    n, ocorrencias = f['quadros'], []
    for i in f['intervalos']:
        a, b = i['quadros']
        if a > b:                                       # a volta do ciclo pode ou não repetir o último quadro
            fim = n - 1 if (n - a) + b + 1 == i['n'] else n - 2
            q = [*range(a, fim + 1), *range(b + 1)]
        else:
            q = list(range(a, b + 1))
        ocorrencias.append(dict(evento=i['evento'], quadros=q))
    trechos = []
    for o in ocorrencias:
        q = o['quadros']
        cortes = [0, *(i for i in range(1, len(q)) if q[i] != q[i - 1] + 1), len(q)]
        trechos += [[q[i], q[j - 1]] for i, j in zip(cortes, cortes[1:])]
    return dict(folha=x['clipe'], anm=x['anm'], conteudo=x['conteudo'], fps=f['fps'], fps_declarado=f['tique_declarado'], quadros_do_clipe=n, fase=jan['fase'], janela=[jan['inicio'], jan['fim']], detector=f['detector'], ocorrencias=ocorrencias, trechos=trechos), f, None


def _instante(rel, q):
    """Um quadro do clipe nas unidades do recorte. Fora do trecho, fase_do_trecho é None."""
    n, dentro = rel['quadros_do_clipe'], (None, None)
    for k, o in enumerate(rel['ocorrencias']):
        Q = o['quadros']
        i = next((i for i, a in enumerate(Q) if a <= q < a + 1 and (q == a or i + 1 < len(Q))), None)
        if i is not None:
            dentro = k, round((i + q - Q[i]) / (len(Q) - 1), 4) if len(Q) > 1 else 0.
            break
    return dict(relogio='clipe', quadro=int(q) if q == int(q) else round(q, 2), ms=round(q * 1000 / rel['fps'], 2), fase_do_clipe=round(q / (n - 1), 4) if n > 1 else 0., fase_do_trecho=dentro[1], ocorrencia=dentro[0])


def _linha(dominio, parametro, valor, unidade, origem, alvo, tempo=None, **mais):
    if isinstance(valor, (float, np.floating)):
        valor = float(f'{valor:.5g}')
    return dict(dominio=dominio, parametro=parametro, valor=valor, unidade=unidade, origem=origem, alvo={k: v for k, v in alvo.items() if v is not None}, **(tempo or dict(relogio='nenhum')), **{k: v for k, v in mais.items() if v is not None})


class _Saida:
    """Linhas de um recorte. Por parâmetro ficam as mais fortes, e o que não coube é contado."""

    def __init__(self, limite):
        self.limite, self.linhas, self.leituras, self.falta = limite, [], {}, []

    def por(self, dominio, parametro, L, **mais):
        """L: linhas em ordem de força. Lista vazia é lido e sem ocorrência."""
        self.leituras.setdefault(dominio, {})[parametro] = dict(total=len(L), mostradas=min(len(L), self.limite)) | mais
        self.linhas += L[:self.limite]

    def sem(self, dominio, parametro, motivo, **alvo):
        self.falta.append(dict(dominio=dominio, parametro=parametro, motivo=motivo, **{k: v for k, v in alvo.items() if v is not None}))


# ------------------------------------------------------------------ domínios
def _movimento(m, db, slot, rel, folha, pede, jan, s, detalhe):
    onde = {k: pede[k] for k in ONDE if k in pede}
    pecas, ausentes, omitidas = {}, [], 0
    trecho = [p for p in pede['parametros'] if not p.startswith('clipe.')]
    for alvo in pede.get('componente') or [None]:
        filtro = onde | (dict(componente=alvo) if alvo else {})
        r = m.consultar(db, slot, clipe=rel['folha'], **jan, **filtro)
        f = next((f for f in r.get('folhas') or [] if f['anm'] == rel['anm']), None)
        if f is None or not f.get('pecas'):
            ausentes.append(dict(alvo=alvo or pede.get('osso') or pede.get('lado') or 'corpo', motivo=r['estado'] if f is None else f.get('estado', 'sem peças')))
            continue
        if 'series_omitidas' in r or not filtro and trecho:      # a consulta só dá série para poucas peças por vez
            nomes = [p['peca'] for p in f['pecas']]
            omitidas += max(0, len(nomes) - MAX_PECAS)
            for nome in nomes[:MAX_PECAS]:
                y = m.consultar(db, slot, clipe=rel['folha'], **jan, componente=nome)
                z = next((f for f in y.get('folhas') or [] if f['anm'] == rel['anm']), None)
                pecas.update({p['peca']: p for p in (z or {}).get('pecas') or [] if p['peca'] == nome})
        else:
            pecas.update({p['peca']: p for p in f['pecas']})
    curvas = {}
    for p in pede['parametros']:
        (unidade, relogio, _), L, antes = MOVIMENTO[p], [], len(s.falta)
        for nome, x in pecas.items():
            if x['estado'] not in ('medida', 'imovel'):
                s.sem('movimento', p, f"peça {x['estado'] or 'sem estado'}", peca=nome)
                continue
            if p.startswith('clipe.'):
                v = x.get(p[6:])
                if v is None:
                    s.sem('movimento', p, 'não se aplica ou não assentou no clipe', peca=nome)
                else:
                    L.append(_linha('movimento', p, v, unidade, 'medido', dict(peca=nome), escopo='clipe inteiro'))
                continue
            if not x.get('series'):
                s.sem('movimento', p, 'sem série neste trecho: clipe curto demais ou peça fora da consulta', peca=nome)
            for k, (z, visivel) in enumerate(zip(x.get('series') or [], x.get('visivel_no_intervalo') or [None] * 99)):
                v, q, osso = _pico(p, z)
                if v is None:
                    s.sem('movimento', p, 'a peça não tem osso que torça' if p == 'torcao' and not z['torcao_graus'] else 'sem valor no trecho: um quadro só não dá excursão', peca=nome)
                    continue
                L.append(_linha('movimento', p, v, unidade, 'medido', dict(peca=nome, osso=osso), _instante(rel, q) if q is not None else dict(relogio='nenhum', ocorrencia=k), **(dict(visivel=visivel) if visivel is not None else {})))
        L.sort(key=lambda y: -abs(y['valor'] - (1 if p.startswith('comprimento') or p in ('clipe.comp_min', 'clipe.comp_max') else 0)))
        if L or pecas and len(s.falta) == antes:
            s.por('movimento', p, L)
        if detalhe and not p.startswith('clipe.'):
            for y in L[:s.limite]:
                nome = y['alvo']['peca']
                curvas.setdefault(nome, [{k: z[k] for k in ('quadros', 'ms', 'relativo', 'velocidade', 'aceleracao', 'comprimento', 'torcao_graus')} for z in pecas[nome]['series']])
    for a in ausentes:
        s.sem('movimento', '*', a['motivo'], peca=a['alvo'])
    return dict(estado='conferido' if pecas else 'desconhecido', pecas_lidas=len(pecas), pecas_omitidas=omitidas, medida=am.MEDIDA), curvas


def _pico(p, z):
    """-> (valor, quadro, osso) de um parâmetro numa série"""
    if p == 'amplitude':
        return z['resumo']['amplitude'], None, None
    if p == 'torcao':
        T = [(abs(v), v, q, o) for o, V in z['torcao_graus'].items() for v, q in zip(V, z['quadros']) if v is not None]
        return max(T, key=lambda x: x[0])[1:] if T else (None, None, None)
    v = np.array(z['comprimento'] if p.startswith('comprimento') else z[p], float)
    v = v if v.ndim == 1 else np.linalg.norm(v, axis=1)
    if not np.isfinite(v).any():
        return None, None, None
    i = int(np.nanargmin(v) if p == 'comprimento_min' else np.nanargmax(v))
    return float(v[i]), z['quadros'][i], None


def _pele(consulta, rel, pede, s, detalhe):
    """consulta(**filtros) -> (resposta da deformação no relógio, divergências)"""
    onde = {k: pede[k] for k in ('regiao', *ONDE) if k in pede}
    pares = {p: ad._parametro(p) for p in pede['parametros']}
    da_ocorrencia = [p for p, x in pares.items() if x[0] == 'ocorrencia']
    achar = lambda r: next((c for c in r.get('clipes') or [] if c.get('conteudo') == rel['conteudo']), None)
    r, div = consulta(**onde, limite=TUDO if da_ocorrencia else 1)
    c = achar(r)
    if div or c is None or c['estado'] != 'medido':
        return dict(estado='incompativel' if c and c['estado'] == 'medido' else 'desconhecido', motivo=(c or {}).get('motivo') or div), {}
    por = defaultdict(list)
    for e in c['ocorrencias']:
        por[e['tipo']].append(e)
    for p in da_ocorrencia:
        _, tipo, campo = pares[p]
        for t in [tipo] if tipo else sorted(ad.PELE if campo in ad.SO_PELE else c['por_tipo'].keys() | c['nao_lidos'].keys()):
            nome = f'{t}.{campo}'
            if t not in c['por_tipo']:
                s.sem('pele', nome, c['nao_lidos'].get(t, 'não há esse sinal no pedido'))
                continue
            L, unidade = [], ad._limiar(t)[0] if campo in ('intensidade', 'p95') else ad.CAMPOS[campo][0]
            for e in por[t]:
                if e.get(campo) is None:
                    s.sem('pele', nome, 'a ocorrência não tem esse campo', ocorrencia=e['id'])
                    continue
                q = e['inicio'] if campo.startswith('inicio') else e['fim'] if campo.startswith('fim') else e['pico']
                L.append(_linha('pele', nome, e[campo], unidade, 'medido', {k: e.get(k) for k in ('regiao', 'lado', 'osso', 'cadeia', 'submalha')}, _instante(rel, q), id=f"{c['endereco']}:{e['id']}"))
            if campo not in ad.CIRCULAR:                # direção não tem maior nem menor: fica a ordem de força da ocorrência
                L.sort(key=lambda y: 0 if not isinstance(y['valor'], (int, float)) else -abs(np.log(max(y['valor'], 1e-6))) if campo in RAZOES else -abs(y['valor']))
            s.por('pele', nome, L)
    for p, (escopo, tipo, campo) in pares.items():
        if escopo == 'ocorrencia':
            continue
        if escopo == 'braco':                           # a ficha do braço já veio na resposta: pedir de novo seria medir de novo
            _braco(p, campo, c['bracos'], pede.get('lado'), s)
            continue
        x, div = consulta(**onde, parametro=p, limite=TUDO)
        x = (achar(x) or {}).get('parametro') or {}
        if div or not x.get('grupos'):
            s.sem('pele', p, x.get('motivo') or div or 'sem leitura')
            continue
        s.por('pele', p, [_linha('pele', p, v['valor'], ad._limiar(tipo)[0], 'medido', dict(sinal=v['de']), escopo='clipe inteiro') for g in x['grupos'].values() for v in g['valores']])
    curvas = {}
    if detalhe:
        for chave in dict.fromkeys((x[1] if x[0] == 'ocorrencia' else p) for p, x in pares.items()):
            z = achar(consulta(**onde, detalhe=True, limite=s.limite, **(dict(parametro=chave) if chave else {}))[0]) or {}
            curvas[chave or 'todos os tipos'] = z.get('curvas')
    return dict(estado='conferido', analise=c['analise'], medida=ad.MEDIDA, origem=c['origem'], composicao=c['composicao']), curvas


def _braco(p, campo, bracos, lado, s):
    if 'estado' in bracos:                              # em clipe aditivo ou mascarado vem só o motivo, sem os lados
        return s.sem('pele', p, bracos.get('motivo') or bracos['estado'])
    L, antes = [], len(s.falta)
    for nome, x in bracos.items():
        if lado not in (None, nome):
            continue
        v = x if campo == 'estado' or x.get('estado') == 'medido' else {}
        for k in campo.split('.'):
            v = v.get(k) if isinstance(v, dict) else None
        if v is None or isinstance(v, (dict, list)):
            s.sem('pele', p, x.get('motivo') or (f"braço {x['estado']}" if x.get('estado') != 'medido' else 'a ficha do braço não tem esse número'), lado=nome)
        else:
            L.append(_linha('pele', p, v, ad.DOS_BRACOS.get(campo, ('a da ficha do braço',))[0], 'inferido' if campo == 'hipotese' else 'medido', dict(lado=nome), escopo='clipe inteiro'))
    if L or len(s.falta) == antes:
        s.por('pele', p, L)


def _versao_da_linha():
    try:
        from . import linha_vfx as lv
        return lv.VERSAO
    except ImportError:
        return None


def _linha_do_tempo(db, slot, rel, pede):
    """Os efeitos na linha do tempo de `linha_vfx`, no relógio do recorte. -> (itens, marcos, motivo da falta)"""
    try:
        from . import linha_vfx as lv
    except ImportError as e:
        return [], {}, f'linha_vfx indisponível: {e}'
    itens, marcos = {}, {}
    for alvo in pede.get('componente') or [None]:
        r = lv.consultar(db, slot, clipe=rel['folha'], trechos=rel['trechos'], detalhe=True, componente=alvo, **{k: pede[k] for k in ONDE if k in pede})
        c = next((c for c in r.get('clipes') or [] if c.get('anm') == rel['anm']), None)
        if c is None or c['estado'] != 'ok':
            return [], {}, f"linha do tempo: {(c or r).get('motivo') or (c or r).get('estado')}"
        x = c['relogio']
        if abs(x['fps'] - rel['fps']) > .05 or x['quadros'] != rel['quadros_do_clipe']:
            return [], {}, f"relógio diferente: {x['fps']} fps e {x['quadros']} quadros contra {rel['fps']} e {rel['quadros_do_clipe']}"
        marcos = c['marcos']
        for y in c['usos']['itens']:
            itens[json.dumps([y['sistema'], y['declarado'], y.get('pai'), y.get('inicio')], sort_keys=True)] = y
    return list(itens.values()), marcos, None


def _da_linha(p, itens, marcos, rel, s):
    unidade, _, origem, _, _ = VFX[p]
    if p == 'marco':
        return s.por('vfx', p, [_linha('vfx', p, x['quadro'], unidade, origem, dict(marco=k), _instante(rel, x['quadro']), fonte=x['origem']) for k, x in sorted(marcos.items(), key=lambda y: y[1]['quadro']) if k != 'inicio'])
    L, vistos = [], set()
    for y in itens:
        alvo = dict(sistema=y['sistema'], papel=y['papel'], osso=y['declarado'].get('osso'))
        mais = dict(vinculo=y['vinculo']['classe'], situacao=y['situacao'])
        if p == 'vinculo':
            if (chave := (y['sistema'], y['vinculo']['classe'], y['vinculo'].get('por'))) not in vistos:
                vistos.add(chave)
                L.append(_linha('vfx', p, y['vinculo']['classe'], unidade, origem if y['vinculo']['classe'] == 'confirmado' else 'inferido', alvo, por=y['vinculo'].get('por'), motivo=y['vinculo'].get('motivo'), situacao=y['situacao']))
        elif x := y['fim'].get(p[4:]):
            L.append(_linha('vfx', p, x['quadro'], unidade, origem, alvo, _instante(rel, x['quadro']), **mais))
        else:
            s.sem('vfx', p, y['desconhecidos'].get('fim') or y['desconhecidos'].get('instante') or 'sem instante de nascimento não há instante de fim', sistema=y['sistema'])
    if p != 'vinculo':
        L.sort(key=lambda y: y['valor'])
    if L or not itens:
        s.por('vfx', p, L)


def _vfx(consulta, tempo, rel, pede, s, detalhe):
    """tempo() -> a linha do tempo de `linha_vfx`, só chamada se a receita a usa"""
    sistemas, disparos, incertos, omitidos = {}, defaultdict(dict), {}, 0
    for alvo in pede.get('componente') or [None]:
        r, div = consulta(**{k: pede[k] for k in ONDE if k in pede}, **(dict(componente=alvo) if alvo else {}), top=200)
        if div:
            return dict(estado='incompativel' if r.get('trechos') or r.get('estado') == 'ok' else 'desconhecido', motivo=div), {}
        for t in r['trechos']:
            z = t['resposta']
            omitidos += z['denominadores']['sistemas']['casaram'] - z['denominadores']['sistemas']['mostrados']
            incertos.update({(v.get('sistema'), v.get('quadro'), v.get('osso')): v for v in z['incertos']['itens']})
            for x in z['sistemas']:
                sistemas[x['id']] = x
                omitidos_do = x['disparos']['total'] - len(x['disparos']['itens'])
                x['disparos_omitidos'] = omitidos_do
                for v in x['disparos']['itens']:
                    disparos[x['id']][v['origem'], v.get('clipe'), v.get('quadro'), v.get('ate'), v.get('osso'), v.get('alvo'), v.get('chave')] = v
    if any(p in DA_BASE for p in pede['parametros']) and sistemas and not any(x['base'] for x in sistemas.values()):
        aviso = 'a base não mediu os efeitos desta skin'
    else:
        aviso = None
    itens, marcos, sem = tempo() if detalhe or any(p in DA_LINHA for p in pede['parametros']) else ([], {}, None)
    for p in pede['parametros']:
        if p in DA_LINHA:
            s.sem('vfx', p, sem) if sem else _da_linha(p, itens, marcos, rel, s)
            continue
        (unidade, relogio, origem, _, _), L = VFX[p], []
        for ident, x in sistemas.items():
            alvo, V = dict(sistema=x['nome'], papel=x['papel']['valor']), list(disparos[ident].values())
            # Condicional e persistente também entram: sem isto, a área de um efeito que só às vezes toca pareceria ser da ação.
            situacoes = sorted({(v.get('tempo') or {}).get('situacao') or 'desconhecida' for v in V}) or ['filho de outro efeito' if x['pais'] else 'desconhecida']
            if relogio == 'clipe':
                sem_hora = Counter()
                for v in V:
                    q = v.get('quadro') if p == 'disparo' else v.get('ate')
                    situacao = (v.get('tempo') or {}).get('situacao')
                    if q is None:
                        sem_hora[v['origem'], situacao] += 1
                        continue
                    suposto = p == 'disparo' and v.get('quadro_escrito') is False
                    L.append(_linha('vfx', p, q, unidade, 'suposto' if suposto else origem, alvo | dict(osso=v.get('osso')), _instante(rel, q), id=ident, disparado_por=v['origem'], situacao=situacao, **(dict(nota='o evento não escreve o quadro: vale o padrão, 0') if suposto else {})))
                for (de, situacao), n in sem_hora.items():
                    if p == 'disparo' and situacao == 'persistente':
                        L.append(_linha('vfx', p, 'sempre ligado', 'estado', 'declarado', alvo | dict(ossos=sorted({v['osso'] for v in V if v.get('osso') and v.get('quadro') is None})), id=ident, disparado_por=de, situacao=situacao, vinculos=n))
                    else:
                        s.sem('vfx', p, f'{de}: o arquivo não diz o quadro' if p == 'disparo' else f'{de}: o arquivo não diz até quando', sistema=x['nome'])
                if x['disparos_omitidos']:
                    s.sem('vfx', p, f"{x['disparos_omitidos']} disparos além dos listados pela consulta", sistema=x['nome'])
                continue
            if p == 'papel':
                v = x['papel']['valor']
            elif p == 'emissores':
                v = x['emissores']['total']
            elif p == 'vida_ms':
                v = None if x['tempo']['fim_s'] is None else x['tempo']['fim_s'] * 1000
            else:
                campo, escala = DA_BASE[p]
                v = (x['base'] or {}).get(campo)
                v = None if v is None else v * escala
            if v is None:
                s.sem('vfx', p, 'o efeito não tem fim próprio' if p == 'vida_ms' else 'sem papel no nome' if p == 'papel' else aviso or 'a base não tem esse número para o efeito', sistema=x['nome'])
            else:
                L.append(_linha('vfx', p, v, unidade, origem, alvo, dict(relogio='efeito', ms=round(v, 2)) if relogio == 'efeito' else None, id=ident, situacao=', '.join(situacoes)))
        if relogio == 'clipe':
            L.sort(key=lambda y: (isinstance(y['valor'], str), y.get('quadro') or 0))
        else:
            L.sort(key=lambda y: -y['valor'] if isinstance(y['valor'], (int, float)) else 0)
        if L or not sistemas:
            s.por('vfx', p, L)
    for v in list(incertos.values())[:s.limite]:
        s.sem('vfx', '*', 'incerto: ' + ((v.get('tempo') or {}).get('motivo') or 'os arquivos não provam que esteja vivo no trecho'), sistema=v.get('sistema'))
    return dict(estado='conferido', sistemas=len(sistemas), sistemas_omitidos=omitidos, incertos=len(incertos), **(dict(aviso=aviso) if aviso else {})), {} if not detalhe else dict(estado='indisponivel', motivo=sem) if sem else dict(
        estado='ok', total=len(itens), nota='intervalos em que cada emissor nasce e acaba, no relógio do clipe: conta sobre o que está escrito, sem o brilho de cada quadro', itens=[
            {k: y.get(k) for k in ('sistema', 'conteudo', 'papel', 'vinculo', 'situacao', 'inicio', 'fim', 'ossos', 'desconhecidos')} | dict(emissores=[{k: e[k] for k in ('nome', 'forma', 'mistura', 'cores', 'vida_s', 'nasce_de', 'nasce_ate', 'acaba_cedo', 'acaba_tarde') if k in e} for e in y['emissores']['itens']])
            for y in itens[:4 * s.limite]])


# ------------------------------------------------------------------ recorte
def _um(db, slot, x, receita, modulos, no_relogio, detalhe):
    r = dict(clipe=x['clipe'], chamado_por=[n for n in x.get('chamado_por') or [] if not _sem_nome(n)] or None, categoria=x['categoria'], anm=x['anm'], conteudo=x['conteudo'])
    try:
        rel, folha, motivo = _relogio(modulos['movimento'], db, slot, x, receita['janela'])
    except am.FALHAS as e:
        rel, folha, motivo = None, None, f'{type(e).__name__}: {str(e)[:200]}'
    if rel is None:
        return r | dict(estado='inconclusivo', motivo=motivo)
    n, s, dominios, curvas = rel['quadros_do_clipe'], _Saida(receita['limite']), {}, {}
    r['relogio'] = {k: rel[k] for k in ('fps', 'fps_declarado', 'quadros_do_clipe', 'fase', 'janela', 'detector', 'trechos')} | dict(
        duracao_ms=round((n - 1) * 1000 / rel['fps'], 2), ocorrencias=[dict(evento=o['evento'], de=o['quadros'][0], ate=o['quadros'][-1], quadros=len(o['quadros']), ms=[round(o['quadros'][i] * 1000 / rel['fps'], 2) for i in (0, -1)]) for o in rel['ocorrencias']])
    if not rel['fps_declarado']:
        r['relogio']['aviso'] = 'o grafo não declara o ritmo: ms supõe 30 quadros por segundo'
    for d in BLOCOS:
        if d not in receita:
            continue
        pede, antes = receita[d], (len(s.linhas), len(s.falta))
        consulta = lambda **livres: no_relogio(db, MODULO[d], modulos[MODULO[d]], slot, rel, livres)
        try:
            if MODULO[d] not in modulos:
                raise ValueError('domínio indisponível nesta sessão')
            if d == 'movimento':
                dominios[d], c = _movimento(modulos['movimento'], db, slot, rel, folha, pede, receita['janela'], s, detalhe)
            else:
                dominios[d], c = _pele(consulta, rel, pede, s, detalhe) if d == 'pele' else _vfx(consulta, lambda: _linha_do_tempo(db, slot, rel, pede), rel, pede, s, detalhe)
            if detalhe:
                curvas[d] = c
        except am.FALHAS as e:                          # um domínio que falha não leva os outros, e não deixa linha pela metade
            del s.linhas[antes[0]:], s.falta[antes[1]:]
            s.leituras.pop(d, None)
            dominios[d] = dict(estado='falha', motivo=f'{type(e).__name__}: {str(e)[:200]}')
        dominios[d]['filtro'] = {k: v for k, v in pede.items() if k != 'parametros'}
    if folha.get('aditivo') or folha.get('mascara') or folha.get('modo_trilha'):
        r['aviso'] = 'clipe aditivo ou mascarado: no jogo ele toca somado a outro, que não está aqui'
    ordem = dict(clipe=0, efeito=1, nenhum=2)
    estados = [y['estado'] for y in dominios.values()]
    r.update(estado='ok' if set(estados) == {'conferido'} else 'parcial' if 'conferido' in estados else 'inconclusivo', dominios=dominios, leituras=s.leituras, linhas=sorted(s.linhas, key=lambda y: (ordem[y['relogio']], y.get('quadro') or 0)),
             desconhecidos=dict(total=len(s.falta), por_motivo=[dict(dominio=d, parametro=p, motivo=m, vezes=k) for (d, p, m), k in Counter((y['dominio'], y['parametro'], str(y['motivo'])) for y in s.falta).most_common(None if detalhe else 12)]))
    return r | (dict(curvas=curvas) if detalhe else {})


def _entre(L):
    """Em que eixos os recortes de IDs diferentes podem ser postos lado a lado. Nenhuma diferença é calculada aqui."""
    R = [(i, c) for i, x in L for c in x['recortes'] if 'relogio' in c]
    if len({i for i, _ in R}) < 2:
        return None
    todos = lambda f: len({json.dumps(f(c['relogio'])) for _, c in R}) == 1
    quadro, fase = todos(lambda x: [x['fps'], x['quadros_do_clipe']]), todos(lambda x: [x['fase'], x['detector'], x['janela']])
    ms = all(c['relogio']['fps_declarado'] for _, c in R)
    return dict(quadro=dict(vale=quadro, motivo='mesmo ritmo e mesmo número de quadros' if quadro else 'ritmo ou número de quadros diferentes: o mesmo quadro é outro instante'),
                ms=dict(vale=ms, motivo='ritmo declarado em todos' if ms else 'há recorte com ritmo suposto em 30'),
                fase_do_trecho=dict(vale=fase, motivo='mesma fase, janela e detector' if fase else 'fase achada por detectores diferentes'),
                fora=[i for i, x in L if not any('relogio' in c for c in x['recortes'])], nota='Compare só nos eixos que valem. Clipes de nome igual podem ser ações diferentes: confira a categoria e a imagem')


def aplicar(db, slots, receita, modulos, no_relogio, detalhe=False):
    """A receita conferida em cada slot. no_relogio: a consulta de um domínio que confere ANM, ritmo e quadros contra o relógio dado."""
    sha, r = _sha({k: v for k, v in receita.items() if k != 'nome'}), []
    versoes = dict(movimento=am.VERSAO, deformacao=ad.VERSAO, medida=ad.MEDIDA, vfx=getattr(modulos.get('vfx'), 'VERSAO', None), linha_vfx=_versao_da_linha() if 'vfx' in receita else None)
    if 'movimento' not in modulos:
        raise ValueError('sem o domínio movimento não há relógio para o recorte')
    for slot in slots:
        ident, slot = f"{slot['ch']}/{slot['skin']}", dict(slot)
        x = dict(nome=slot['nome'], procedencia={k: slot[k] for k in ('grafo', 'skl', 'skn')})
        folhas, leitura = _folhas(db, slot, receita['selecao']) if slot['grafo'] else ([], 'o slot não tem grafo de animação')
        n = receita['selecao']['max_clipes']
        x.update(selecao=leitura, recortes=[_um(db, slot, f, receita, modulos, no_relogio, detalhe) for f in folhas[:n]], clipes_omitidos=[f['clipe'] for f in folhas[n:]])
        for c in x['recortes']:
            c['recorte_id'] = _sha([sha, ident, slot['skn'], slot['skl'], c['conteudo'], versoes])[:16]
        estados = {c['estado'] for c in x['recortes']}
        x['estado'] = 'nao_se_aplica' if not folhas else 'ok' if estados == {'ok'} else 'inconclusivo' if estados == {'inconclusivo'} else 'parcial'
        if not folhas:
            x['motivo'] = 'nenhum clipe deste slot casa com a seleção: ' + leitura
        r.append((ident, x))
    return dict(tipo='recorte de ação', receita=receita, receita_sha256=sha, resultados=[dict(id=i) | x for i, x in r], entre_ids=_entre(r), relogios=RELOGIOS, versoes=versoes,
                origens=dict(declarado='escrito no arquivo do jogo', medido='lido ao reproduzir a animação e a malha do arquivo', calculado='conta sobre o arquivo, na prévia aproximada da base', inferido='lido no nome ou na hierarquia', suposto='o arquivo não diz: vale o padrão'),
                limites='Nada foi observado no cliente. Número igual não prova qualidade igual: veja a imagem antes de decidir')
