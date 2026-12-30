"""Detalhe de um clipe da Riot para o visualizador: pele, ossos, cadeias, braços, peças à vista e efeitos, quadro a quadro, mais o que a base distribuída mediu do clipe.

  detalhe(id, clipe, folha=None, superficie=True) -> dict(metricas, eventos, avisos, folha, folhas, total, fps, fonte)

Só consulta: a base abre para leitura e o índice de que `acervo_deformacao` e `acervo_vfx` precisam nasce em memória, com este slot só, e some no fim. Não exige lote indexado.
A pele e os efeitos saem do WAD instalado. Sem ele sobram as medidas da base e o aviso.

Métrica por quadro tem `total` valores, e None é quadro sem medida, nunca zero. Métrica do grupo 'Clipe inteiro' é um número só, repetido em todos os quadros, e a descrição diz isso.
Skin de um .fantome importado (`mod-<hash>-zed/0`) passa por `_montar_pacote`: pose, malha, material e BIN são os do pacote por cima do jogo, como o jogo os carregaria. Nenhum número da base entra, porque ela mediu a skin oficial:
as medidas de clipe (`base:medidas:`, `base:tempos:`, `base:cadeias:`, `base:corpos:`) são refeitas nos arquivos do pacote pelas contas que geraram a base (`_medir_clipe`), com os mesmos ids. A origem de cada métrica diz de onde veio.
O mesmo vale para o clipe oficial que a base só mediu no esqueleto de outra skin. `ausentes` lista o que ficou sem número, com o motivo.
Clipe composto (sequência, sorteio, paralelo) não tem quadros próprios: mede-se uma folha, dita em `folha`. Quem mostra a imagem precisa usar a mesma, e pode impô-la.
"""
import json
import math
import re
import sqlite3
import threading
from collections import OrderedDict
from contextlib import closing
from functools import lru_cache
from types import SimpleNamespace

import numpy as np

from . import acervo_deformacao as ad, acervo_forma as af, acervo_movimento as am, acervo_vfx as av, catalogo, estudo, formatos as fm, linha_vfx
from .base import banco, consulta, cor, dicionario, extrair, medir as bm
from .anatomia import corpo
from .base.catalogo import categoria
from .decisao import sinais
from .estudo import arquivo_do, campeoes
from .malha import Malha
from .referencias.busca import resolver

CARGA = 8_000_000                                                       # triângulos x quadros, a uns 3 s por milhão: acima disto a pele não é medida na hora
GUARDA = 1                                                              # clipes prontos em memória: um recall longo passa de 10 mil eventos, e o servidor já guarda a resposta
CLIPE, CORPO = 'Clipe inteiro', 'Proporções do corpo'
DE_ELENCO = {'galope', 'ritmos'}
DO_GOLPE = set('golpe_ms golpe_em antecipa antecipa_ms antecipa_rel avanca passa segura_ms segura_depois_ms assenta_ms pico_dura_ms golpe_vel bate_ms cabeca_antes_ms'.split())
DA_MARCHA = set('passada cadencia esteira esteira_ms esteira_dir apoio duplo_apoio voo largura_passo pe_altura pe_desliza simetria_passo passos_no_clipe pes_fecham pe_por mao_no_chao sola_alta'.split())
ENTRADA = re.compile(r'lead|_?in$|_?out$|wind|intro|start|variation|passive|homeguard|haste|fast|slow')
FALHAS = (*ad.FALHAS, SystemExit)
UNIDADES = dict([('fracao do pico da ponta', 'fração do pico da ponta')], razao='razão', graus='graus', m='m', ms='ms', cor='cor')
NOMES = dict(extensao='Extensão', compressao='Compressão', rotacao='Rotação', torcao='Torção', alongamento='Alongamento', escala='Escala', comprimento='Comprimento', soma='Soma dos comprimentos', corda='Corda', curvatura='Curvatura',
             escala_local='Escala local', espessura='Espessura', residual='Movimento residual', visibilidade='À vista')
FAMILIAS = dict(superficie='Pele', osso='Ossos', cadeia='Cadeias', membro='Membros', estado='Trocas de estado', submalha='Trocas de estado')
IDENTIDADE = {'conteudo', 'anm', 'ch', 'skin', 'skl', 'categoria', 'cadeia', 'tipo', 'n', 'ordem', 'fps_arquivo'}
_pronto, _trava = OrderedDict(), threading.Lock()


# ------------------------------------------------------------------ formato
def _num(x):
    if x is None or isinstance(x, (str, bytes)):
        return None
    x = float(x)
    return round(x, 5) if math.isfinite(x) else None


def _metrica(id_, nome, grupo, unidade, valores, **k):
    return dict(id=id_, nome=nome, grupo=grupo, unidade=unidade, valores=[_num(x) for x in valores]) | {a: b for a, b in k.items() if b is not None}


def _evento(nome, inicio, fim, grupo, **k):
    return dict(nome=nome, inicio=_num(inicio), fim=_num(fim), grupo=grupo) | {a: b for a, b in k.items() if b is not None}


def _verbete(tabela, coluna):
    """(unidade, origem, o que quer dizer) do dicionário da base. Coluna sem verbete sai como não registrada, em vez de adivinhada."""
    if tabela == 'tempos':
        u, e = sinais.TEMPO.get(coluna, ('unidade não registrada', None))
        return u, None, e
    if tabela == 'corpos':
        if coluna == 'ombros':
            return 'alturas do corpo', None, 'distância entre os cotovelos em repouso dividida pela altura do corpo'
        return ('m' if coluna == 'altura' else 'graus' if coluna == 'curvado' else 'contagem' if coluna == 'ossos' or coluna.startswith('n_') else 'fração da malha' if coluna.startswith('massa_') else 'alturas do corpo'), None, 'proporção do modelo em repouso: é por ela que a base diz que dois corpos se parecem'
    x = (dicionario.CADEIAS if tabela == 'cadeias' else dicionario.MEDIDAS).get(coluna)
    u = x and {'°': 'graus', '°/s': 'graus/s', '°/s²': 'graus/s²', '%': '% da altura', '%/s': '% da altura/s', '%/s²': '% da altura/s²', '%/s³': '% da altura/s³', '%/s⁴': '% da altura/s⁴', '% alt': '% da altura', '°/%': 'graus/% da altura', '1/%': '1/% da altura', '°/quadro': 'graus/quadro', 'n': 'contagem', '0/1': 'sim ou não'}.get(x['unidade'], x['unidade'])
    return (u, x['origem'], x['e']) if x else ('unidade não registrada', None, None)


# ------------------------------------------------------------------ o clipe
def _grafo_herdado(db, slot):
    """O grafo de outro personagem que esta skin toca, como o da SonaDJGenre01 na DJ Sona. A base deixa vazio; o BIN da skin aponta o grafo, e o hash dele tem um dono só na tabela `grafos`. None sem essa prova."""
    try:
        f = cor.DoJogo(campeoes()[am._wad_de(db, slot)])
    except FALHAS:
        return None
    try:
        alvo = fm.valor(fm.campo(cor.Ficha(f, slot['ch'], int(slot['skin'])).e, 'SkinAnimationProperties'), 'AnimationGraphData')
    except FALHAS:
        return None
    finally:
        f.fecha()
    x = db.execute('select grafo from grafos where hash=?', (f'{alvo:08x}',)).fetchone() if isinstance(alvo, int) else None
    return x and x['grafo']


def _slot(db, ident):
    m = re.fullmatch(r'([^/#:]+)/(\d+)', str(ident).strip().lower())
    x = m and db.execute('select * from skins where ch=? and skin=?', (m[1], int(m[2]))).fetchone()
    if not x:
        raise ValueError(f'skin ausente da base: {ident}. Use personagem/número, como zed/0')
    x = dict(x)
    if not x['grafo'] and (g := _grafo_herdado(db, x)):
        x.update(grafo=g, grafo_herdado=g)
    return x


def _escolher(db, L, pedido, folha):
    """-> (folha medida, todas as folhas, quadros pela base). Entre várias, a da mesma ação, antes de entrada, variação e versão acelerada. O servidor não depende disto: ele já pede a folha que mostra (`visor._toca`)."""
    achados, _ = am._achar(L, pedido)
    if not achados:
        raise ValueError(f'clipe ausente desta skin: {pedido}')
    por, F = {x['clipe'].lower(): x for x in L}, OrderedDict()
    for x in achados:
        for y, _ in am._folhas(por, x)[0]:
            F.setdefault(y['clipe'].lower(), y)
    if not F:
        raise ValueError(f'{pedido} não leva a nenhuma animação')
    n = {k: (db.execute('select n from medidas where conteudo=?', (y['conteudo'],)).fetchone() or [None])[0] for k, y in F.items()}
    if folha is not None:
        if folha.lower() not in F:
            raise ValueError(f'{folha} não é folha de {pedido}. Há: ' + ', '.join(y['clipe'] for y in F.values()))
        k = folha.lower()
    else:
        acao = achados[0]['categoria']
        k = min(F, key=lambda k: (F[k]['categoria'] != acao, bool(ENTRADA.search(k)), 'base' not in k and 'normal' not in k, list(F).index(k)))
    return F[k], [y['clipe'] for y in F.values()], n[k]


# ------------------------------------------------------------------ pele, ossos e braços
def _nome(x):
    p = NOMES.get(x['propriedade'], str(x['propriedade']).replace('_', ' ').capitalize())
    return f"{p}: {str(x['alvo']).replace('/', ' ')}"


def _da_pele(s, dados, avisos):
    """Todo sinal que o medidor leu, com a curva dele, e as curvas dos braços."""
    r = s.medir(dados)
    n, L, C = len(dados['W']), [], r['curvas']
    for x in r['sinais']:
        v = C['sinais'].get(x['id'])
        if x['estado'] != 'medido' or v is None or len(v) != n:
            continue
        L.append(_metrica('def:' + x['id'], _nome(x), 'Superfície' if x['familia'] == 'superficie' else FAMILIAS.get(x['familia'], str(x['familia']).capitalize()), UNIDADES.get(x['unidade'], x['unidade']), v, regiao=x['regiao'], lado=x['lado'],
                          osso=x['alvo'] if x['alvo'] in s.E.nomes else None, origem='medido do ANM e da malha (deformacoes.medir)',
                          descricao=f"Contra o repouso ({x['repouso'] if isinstance(x['repouso'], str) else format(x['repouso'], 'g')})." + (f" Confiança da região: {x['confianca']:.0%}." if x['confianca'] is not None else '') + (' Pior triângulo da região em cada quadro.' if x['familia'] == 'superficie' else '')))
    fora = {}
    for x in r['sinais']:
        if x['estado'] != 'medido':
            fora[x['estado']] = fora.get(x['estado'], 0) + 1
    if fora:
        avisos.append('sinais de deformação sem número neste clipe: ' + ', '.join(f'{v} {k}' for k, v in sorted(fora.items())))
    avisos += [f'deformação: {x}' for x in r['cobertura'].get('lacunas') or []]
    _curvas_dos_bracos(C.get('bracos') or {}, n, L)
    eventos = [e for o in r['ocorrencias'] for e in _episodio(o, n)]
    return L, eventos


def _episodio(o, n):
    """Um episódio de deformação como evento. No ciclo ele pode atravessar a emenda (fim antes do início): vira dois trechos com o mesmo `episodio`, um até o último quadro e outro desde o primeiro."""
    comum = dict(tipo=o['tipo'], regiao=o['regiao'], lado=o['lado'], osso=o.get('osso'), foco=o.get('foco'), submalha=o.get('submalha'), cadeia=o.get('cadeia'), episodio=o['id'], pico=o['pico'], intensidade=_num(o['intensidade']), unidade=UNIDADES.get(o.get('unidade'), o.get('unidade')))
    nome = f"{NOMES.get(o['tipo'], o['tipo'])}: {o['regiao']} {o['lado'] or ''}".strip().replace('_', ' ')
    if o['fim'] >= o['inicio']:
        return [_evento(nome, o['inicio'], o['fim'], 'Deformação', **comum)]
    return [_evento(nome, a, b, 'Deformação', trecho=t, descricao='Atravessa a emenda do ciclo: ' + d, **comum) for a, b, t, d in ((o['inicio'], n - 1, 1, 'continua no começo do clipe.'), (0, o['fim'], 2, 'vem do fim do clipe.'))]


def _unidade_do_braco(c):
    """Conferidas em deformacoes/bracos.py: posição em metros, desvio e clavícula divididos pelo comprimento do braço, giro em graus."""
    fim = c[-1]
    if fim in ('graus_s', 'graus_s2'):
        return dict(graus_s='graus/s', graus_s2='graus/s²')[fim]
    if 'visivel' in fim:
        return 'sim ou não'
    if c[0] == 'juntas':
        return dict(t='m', q='quatérnio', s='razão').get(fim, 'unidade não registrada')
    if c[0] == 'trajetorias':
        return 'm'
    if c[0] == 'desvios' or fim in ('elevacao_clavicula', 'avanco_clavicula'):
        return 'comprimentos de braço'
    return {'plano_cotovelo': 'direção', 'flexao': 'graus', 'abertura': 'graus', 'axial_ombro': 'graus', 'torcao_antebraco': 'graus'}.get(fim, 'unidade não registrada')


def _do_braco(c):
    if c[0] == 'juntas' and len(c) == 4:
        return dict(t='Posição', q='Giro', s='Escala').get(c[3], c[3]) + dict(pai=' contra o osso pai.', peito=' contra o osso do tronco de onde o braço sai.', global_=' no mundo.').get(c[2], '.')
    if c[0] == 'trajetorias':
        return dict(real='Posição no mundo.', congelado='Posição no mundo se o braço ficasse congelado na pose de referência: o que o tronco sozinho faria.', peito='Posição no referencial do tronco.').get(c[2])
    if c[0] == 'desvios':
        return dict(pose='Distância até o braço congelado: perto de zero, o braço só é levado pelo tronco.', rotacao='Quanto só os giros do braço contribuem.', translacao='Quanto só os deslocamentos dos ossos contribuem.').get(c[2])


def _curvas_dos_bracos(B, n, L):
    """Toda série numérica com um valor por quadro. Vetor vira um eixo por métrica."""
    def entra(lado, caminho, v):
        if isinstance(v, dict):
            for k, y in v.items():
                entra(lado, (*caminho, str(k)), y)
        elif isinstance(v, list) and len(v) == n and caminho[-1] not in ('ms', 'fase'):
            try:
                a = np.array(v, float)
            except (ValueError, TypeError):
                return
            nome, u = ' '.join(caminho).replace('_', ' '), _unidade_do_braco(caminho)
            for i, w in enumerate([a] if a.ndim == 1 else a.T if a.ndim == 2 and a.shape[1] <= 4 else []):
                if np.isfinite(w).any():
                    L.append(_metrica(f"braco:{lado}:{'.'.join(caminho)}" + ('' if a.ndim == 1 else f'.{i}'), nome.capitalize() + ('' if a.ndim == 1 else f" ({'xyzw'[i]})"), 'Braços', u, w, lado=lado, origem='medido do ANM (deformacoes.bracos)', descricao=_do_braco(caminho)))
    for lado, d in B.items():
        if d:
            entra(lado, (), d)


# ------------------------------------------------------------------ efeitos
def _efeitos_do_slot(db, slot, folha):
    av.preparar(db)
    x = av.indexar(db, slot)
    if x['estado'] not in ('ok', 'parcial'):
        raise ValueError(x.get('motivo') or x['estado'])
    r = linha_vfx.consultar(db, slot, clipe=folha, detalhe=True)
    c = next((c for c in r.get('clipes') or [] if c['clipe'].lower() == folha.lower()), None)
    if c is None or c['estado'] != 'ok':
        raise ValueError((c or r).get('motivo') or r['estado'])
    return c


def _dos_efeitos(c, total, avisos, procedencia=lambda y: ''):
    """Vida de cada efeito por quadro: 1 enquanto está certo que vive, 0 fora dela, None onde o arquivo não diz. c: a linha do tempo de `linha_vfx`. procedencia(uso) -> o que juntar à origem."""
    q, L, E, soma, emitindo, por = np.arange(total), [], [], np.zeros(total), np.zeros(total), OrderedDict()
    sem = []
    for y in c['usos']['itens']:
        v, i = y['vinculo'], y.get('inicio')
        if v['classe'] == 'sem_uso_provado':
            continue
        if i is None and y['situacao'] != 'persistente':
            sem.append(y['sistema'])
            continue
        osso = (y.get('ossos') or [None])[0]
        vivo, solta = np.ones(total), np.full(total, np.nan)
        if i:
            f = y['fim']
            fim = f.get('declarado') or f.get('tarde')
            cedo, tarde = (f[k]['quadro'] if k in f else i['quadro'] if k == 'cedo' else math.inf for k in ('cedo', 'tarde'))
            vivo = np.where(q < i['quadro'], 0., np.where(q <= cedo, 1., np.where(q <= tarde, np.nan, 0.)))
            vivo[(q >= math.floor(i['quadro'])) & (q < i['quadro'])] = np.nan
            itens = y['emissores'].get('itens', [])
            solta = sum((np.where((q >= e['nasce_de']['quadro']) & (q <= (e['nasce_ate']['quadro'] if 'nasce_ate' in e else math.inf)), 1., 0.) for e in itens if 'nasce_de' in e and not e.get('desligado')), np.zeros(total))
            E.append(_evento(y['sistema'], i['quadro'], fim and fim['quadro'], 'Efeitos', osso=osso, vinculo=v['classe'], papel=y['papel'], descricao=v['por'] + (f"; {v['motivo']}" if v.get('motivo') else ''), desconhecidos=sorted(y['desconhecidos']) or None))
        por.setdefault((y['sistema'], osso, y.get('pai')), []).append((y, vivo, solta))
    for k, ((nome, osso, pai), G) in enumerate(por.items()):
        y, V = G[0][0], np.array([g[1] for g in G])
        vivo = np.where((V == 1).any(0), 1., np.where(np.isnan(V).any(0), np.nan, 0.))
        dito = dict(osso=osso, lado=(y.get('braco') or [{}])[0].get('lado'), origem=f"grafo e BIN de efeitos: {y['vinculo']['classe']}" + procedencia(y))
        L.append(_metrica(f'vfx:{k}:vivo', f'{nome}: vivo', 'Efeitos', 'sim ou não', vivo, descricao=f"{y['vinculo']['por']}. Vazio onde a vida depende do sorteio ou de algo que o arquivo não diz." + (f' Filho de {pai}.' if pai else ''), **dito))
        S = np.array([g[2] for g in G])
        if not np.isnan(S).any():
            L.append(_metrica(f'vfx:{k}:emissores', f'{nome}: emissores soltando', 'Efeitos', 'emissores', S.sum(0), descricao='Reconstruído de espera e duração escritas. Emissor sem fim escrito conta até o fim do clipe.', **dito))
            emitindo += S.sum(0)
        if y['vinculo']['classe'] == 'confirmado':
            soma += vivo
        if rec := y.get('reconstruido'):
            for a, u in (('dura_s', 's'), ('visivel_s', 's')):
                if rec.get(a) is not None:
                    L.append(_metrica(f'vfx:{k}:{a}', f"{nome}: {a[:-2].replace('_', ' ')}", CLIPE, u, [rec[a]] * total, descricao='Valor único do efeito, repetido em todos os quadros. Medido pela base, não no jogo.', osso=osso, origem='base: vfx_sistemas'))
    if por:
        L.insert(0, _metrica('vfx:vivos', 'Efeitos confirmados vivos', 'Efeitos', 'efeitos', soma, origem='grafo e BIN de efeitos', descricao='Inclui os ociosos da skin. Vazio quando a vida de algum deles é incerta.'))
        L.insert(1, _metrica('vfx:emissores', 'Emissores soltando partícula', 'Efeitos', 'emissores', emitindo, origem='grafo e BIN de efeitos', descricao='Só dos efeitos com instante conhecido; os ociosos ficam de fora.'))
    for e in c['eventos']['itens']:
        f = e.get('fim')
        nome = dict(som='Som', visibilidade='Peças', encaixe='Encaixe de osso', ociosos='Efeitos ociosos', opacidade='Opacidade')[e['tipo']]
        que = e.get('som') or ', '.join(([f"mostra {', '.join(map(str, e['mostra']))}"] if e.get('mostra') else []) + ([f"esconde {', '.join(map(str, e['esconde']))}"] if e.get('esconde') else []) + ([f"{e.get('osso')} em {e['encaixa_em']}"] if e.get('encaixa_em') else []))
        E.append(_evento(f'{nome}: {que}' if que else nome, e['inicio']['quadro'], f and f['quadro'], 'Grafo', osso=e.get('osso')))
    for k, m in c.get('marcos', {}).items():
        if k != 'inicio':
            E.append(_evento(k.replace('_', ' ').capitalize(), m['quadro'], m['quadro'], 'Marcos', descricao=m['origem']))
    if sem:
        avisos.append('efeitos ligados a esta ação sem instante escrito, fora da linha: ' + ', '.join(list(dict.fromkeys(sem))[:12]))
    avisos += [f'efeitos: {x}' for x in c['lacunas']]
    avisos.append('efeitos: tempo calculado dos arquivos; nada foi observado no jogo')
    return L, E


# ------------------------------------------------------------------ o que a base mediu
def _da_base(db, slot, x, total, avisos):
    """Um número por clipe. Só se a base mediu este mesmo ANM neste mesmo esqueleto e nesta mesma malha: centro de massa, volume e sola vêm da malha."""
    m = db.execute('select * from medidas where conteudo=?', (x['conteudo'],)).fetchone()
    if m is None:
        avisos.append('a base não tem medidas deste ANM')
        return []
    if m['skl'] != slot['skl']:
        avisos.append(f"a base mediu este ANM no esqueleto de {m['ch']}/{m['skin']}, que não é o desta skin: medidas do clipe omitidas")
        return []
    dono = db.execute('select skn from skins where ch=? and skin=?', (m['ch'], m['skin'])).fetchone()
    if m['ch'] != slot['ch'] or dono is None or dono['skn'] != slot['skn']:
        avisos.append(f"a base mediu este ANM na malha de {m['ch']}/{m['skin']}, que não é a desta skin: medidas do clipe omitidas")
        return []
    ritmo = '' if abs(m['fps'] - am._ritmo(x)) < .05 else f", medida a {m['fps']:g} quadros/s e não a {am._ritmo(x):g}"
    tempos = db.execute('select * from tempos where conteudo=?', (x['conteudo'],)).fetchone()
    cadeias = db.execute('select * from cadeias where conteudo=? and ch=? order by cadeia', (x['conteudo'], slot['ch'])).fetchall()
    corpo = db.execute('select * from corpos where skl=? and ch=? and skin=?', (slot['skl'], m['ch'], m['skin'])).fetchone()
    return _em_metricas(dict(medidas=m, tempos=tempos, cadeias=cadeias, corpos=corpo), x['categoria'], total, None, ritmo)


def _posicoes(m, cat):
    """{medida: dict(posto, tema, categoria)}, o que `./f base parecidos` compara: posto de 0 a 100 entre os campeões na mesma ação, e só nas faixas que a base tem.

    None: a base não tem faixa desta medida nesta ação, ou o clipe é aditivo ou tem menos de 6 quadros, que ela não põe em faixa nenhuma."""
    tema, cabe = {k: t for t, K in consulta.TEMAS.items() for k in K}, not m['aditivo'] and m['n'] >= 6
    try:
        return {k: dict(posto=_num(consulta._p(cat, k, m[k])[3]) if cabe else None, tema=tema.get(k, ''), categoria=cat) for k in m.keys()}
    except (OSError, ValueError, KeyError):                             # sem estatistica.json não há faixa: posto nenhum
        return {k: dict(posto=None, tema=tema.get(k, ''), categoria=cat) for k in m.keys()}


def _em_metricas(M, cat, total, fonte, nota=''):
    """As linhas das tabelas da base, ou as mesmas contas feitas agora, como métricas de valor único. fonte: de onde saíram; None é a própria base. cat: a ação do clipe no grafo."""
    L, posicoes = [], _posicoes(M['medidas'], cat)

    def entra(tabela, linha, prefixo='', grupo=CLIPE, do='clipe'):
        for c in linha.keys() if linha is not None else ():
            v = linha[c]
            if c in IDENTIDADE or isinstance(v, (str, bytes)) or _num(v) is None:
                continue
            u, de, quer = _verbete(tabela, c)
            nome = 'Distância entre cotovelos' if (tabela, c) == ('corpos', 'ombros') else c.replace('_', ' ')
            L.append(_metrica(f'base:{tabela}:{prefixo}{c}', (f'{prefixo[:-1]}: ' if prefixo else '') + nome, grupo, u, [v] * total, origem=(fonte or f'base: {tabela}.{c}') + (f' ({de})' if de else ''),
                              descricao=(f'{quer[0].upper()}{quer[1:]}. ' if quer else '') + f'Valor único do {do}, repetido em todos os quadros{nota if tabela != "corpos" else ""}.') | (posicoes[c] if tabela == 'medidas' else {}))
    entra('medidas', M['medidas'])
    entra('tempos', M.get('tempos'))
    for c in M.get('cadeias') or ():
        entra('cadeias', c, f"{c['cadeia']}.")
    entra('corpos', M.get('corpos'), grupo=CORPO, do='modelo em repouso')
    return L


# ------------------------------------------------------------------ proporções em repouso, sem ANM
@lru_cache(maxsize=GUARDA)
def _medir_proporcoes(skl, skn, visiveis):
    """Reaproveita entre clipes e edições só quando os dois arquivos e a visibilidade coincidem."""
    from . import proporcoes
    return proporcoes.medir(skl, skn, visiveis)


def _nome_proporcao(campo, lado):
    acentos = dict(braco='braço', bracos='braços', antebraco='antebraço', mao='mão', pe='pé',
                   cabeca='cabeça', pescoco='pescoço', torax='tórax', ossea='óssea', area='área')
    partes = re.sub(r'_[lr](?=_|$)', '', campo).split('_')
    nome = ' '.join(acentos.get(x, x) for x in partes).capitalize()
    return nome + {'e': ' · esquerda', 'd': ' · direita'}.get(lado, '')


def _proporcoes(ident, total, avisos, ler_pacote=None):
    from . import proporcoes
    metodo = f'Proporções em repouso (proporcoes.medir {proporcoes.VERSAO})'
    fonte = f'arquivos do pacote {ident}' if ler_pacote else f'base do jogo {ident}'
    try:
        if ler_pacote:
            r = ler_pacote()
        else:
            from . import acervo_proporcoes
            r = acervo_proporcoes.ler(ident)  # o leitor exige o patch e a assinatura completa atuais
            if r and r.get('analise'):
                fonte += f", patch {r.get('patch', 'desconhecido')}, análise {r['analise']}"
        if r is None:
            raise ValueError('sem registro compatível no acervo')
    except (*FALHAS, sqlite3.Error) as e:
        motivo = f'{fonte}: {str(e)[:160]}'
        avisos.append('Proporções em repouso indisponíveis. ' + motivo)
        return [], [dict(id='proporcoes:' + k, motivo=motivo) for k in proporcoes.CAMPOS]
    L, faltam, sem_leitura = [], [], set()
    for campo, meta in proporcoes.CAMPOS.items():
        chave = 'proporcoes:' + campo
        valor = r['medidas'].get(campo)
        motivo = r['lacunas'].get(campo)
        if motivo or valor is None or not math.isfinite(valor):
            sem_leitura.add(meta['regiao'])
            faltam.append(dict(id=chave, motivo=motivo or 'sem medida válida em repouso'))
            continue
        # Preserva a precisão de áreas e volumes pequenos, inclusive abaixo de 1e-5.
        descricao = meta['descricao'].rstrip('.') + '. Valor único do modelo em repouso sem skinScale, repetido em todos os quadros.'
        grau = r.get('confianca', {}).get(campo)
        if grau:
            descricao += ' Confiança ' + ('média' if grau == 'media' else grau) + '.'
        nome = _nome_proporcao(campo, meta['lado'])
        L.append(dict(id=chave, nome=nome, grupo=CORPO, unidade=meta['unidade'], valores=[float(valor)] * total,
                      regiao=meta['regiao'], lado=meta['lado'], metodo=metodo, origem=f'{metodo}. {fonte}', descricao=descricao))
    if faltam:
        regioes = sorted(_nome_proporcao(regiao, '').lower() for regiao in sem_leitura)
        resumo = ', '.join(regioes[:4]) + (f' e mais {len(regioes) - 4} regiões' if len(regioes) > 4 else '')
        avisos.append(f"Proporções em repouso: {len(faltam)} de {len(proporcoes.CAMPOS)} sem leitura. Regiões com lacunas: {resumo}.")
    return L, faltam


# ------------------------------------------------------------------ as contas da base, feitas agora
def _modelo(E, skn, ch, esconde, escala):
    """O que `extrair.abrir_modelo` monta, com a régua do próprio modelo: a base usa a da skin padrão oficial, e aqui ela seria emprestada."""
    C = corpo(E)
    massa = bm.Massa(E, fm.ler_skn(skn), re.split(r'[,\s]+', esconde or ''))
    r = banco.consultar('SELECT locomocao FROM campeoes WHERE ch=?', ch)    # anda com dois pés? É do campeão, não medida de skin
    return dict(E=E, C=C, massa=massa, alt=bm.altura(E, C, massa, bm.regua(E, C, massa, bool(r) and r[0]['locomocao'] == 'dois pés')), cad=estudo.correntes(E), caps=bm.raios(E, C, massa), escala=float(escala or 1.))


def _medir_clipe(m, anm, fps, cat, modo):
    """As quatro linhas que a extração gravaria deste ANM neste modelo. É `extrair._grupo` e `sinais._grupo` sem banco. m: `_modelo` ou `extrair.abrir_modelo`; fps: o do grafo."""
    E, C = m['E'], m['C']
    with np.errstate(all='ignore'):
        W, R, fps_arq, d, erro, tem, aditivo = extrair.ler(None, anm, E)
        if not np.isfinite(W).all():
            raise ValueError('matriz não finita')
        r, cadeias, _, _ = bm.clipe(E, W, R, fps, cat, C, m['alt'], m['massa'], m['cad'], m['caps'], 100 * m['escala'])
        r.update(extrair.chaves(d, E), erro_reta=erro, fps_arquivo=float(fps_arq), modo_trilha=modo, ossos_do_clipe=int(tem.sum()) if tem.dtype == bool else len(tem))
        tempos = sinais.resumo(sinais.medir_sinais(E, W, C, m['alt']), fps, bool(r['ciclo'])) if not aditivo and len(W) >= 6 else None
    return dict(medidas=dict(categoria=cat, aditivo=int(aditivo), **bm._curto(r)), tempos=tempos, cadeias=cadeias, corpos=sinais.corpo_em_numeros(E, C, m['alt'], m['massa'], m['cad']))


def _ausentes(M):
    """[{id, motivo}] das medidas de clipe que existem na base e aqui não têm número."""
    m, r = M['medidas'], []
    cat, golpe = m['categoria'], m['categoria'] in (*bm.GOLPES, 'sai_do_ataque', 'emote', 'controle')
    for c in dicionario.MEDIDAS:
        if c in IDENTIDADE or _num(m.get(c)) is not None:
            continue
        r.append(dict(id=f'base:medidas:{c}', motivo=f'é texto: {m[c]}' if isinstance(m.get(c), str) else 'conta de elenco inteiro ou lista feita à mão pela base' if c in DE_ELENCO else
                      f'só em golpe; a ação lida é {cat}' if c in DO_GOLPE and not golpe else f'só em quem anda ou corre; a ação lida é {cat}' if c in DA_MARCHA and cat not in bm.MARCHAS else
                      'só em ciclo, e este clipe não volta ao começo' if c.startswith('emenda_') and not m.get('ciclo') else 'a conta não deu número neste clipe ou neste esqueleto'))
    t = M.get('tempos')
    r += [dict(id=f'base:tempos:{c}', motivo='clipe aditivo ou com menos de 6 quadros' if t is None else 'falta a parte do corpo, ou o movimento é pequeno demais para a conta') for c in sinais.TEMPO if t is None or _num(t.get(c)) is None]
    return r


def _refazer(m, anm, fps, cat, modo, total, fonte, avisos):
    """-> (métricas, ausentes, as linhas medidas). O que não deu número vira aviso curto por motivo."""
    M = _medir_clipe(m, anm, fps, cat, modo)
    faltam, por = _ausentes(M), OrderedDict()
    for x in faltam:
        por.setdefault(x['motivo'], []).append(x['id'].split(':')[-1])
    avisos += [f"sem número, {k}: {', '.join(v[:6])}{f' e mais {len(v) - 6}' if len(v) > 6 else ''}" for k, v in por.items()]
    return _em_metricas(M, cat, total, fonte), faltam, M


# ------------------------------------------------------------------ malha: peças à vista e, se couber, a pele
def _da_malha(s, dados, superficie, avisos):
    L, E, total = [_metrica(f'peca:{n}', f'{n}: à vista', 'Peças', 'sim ou não', dados['vis'][:, i], origem='BIN da skin e eventos do grafo', descricao='Submalha ligada neste quadro. Troca feita por código do jogo não aparece.')
                   for i, n in enumerate(s.m.nomes)], [], len(dados['W'])
    triangulos = sum(map(len, s.m.F))
    if not superficie:
        avisos.append('deformação da pele não pedida')
    elif triangulos * total > CARGA:
        avisos.append(f'pele não medida na hora, nem ossos, cadeias, braços e episódios, que saem da mesma conta: {triangulos} triângulos x {total} quadros passa do limite de {CARGA} do visualizador')
    else:
        try:
            a, E = _da_pele(s, dados, avisos)
            L = a + L
        except FALHAS as e:
            avisos.append(f'deformação não medida: {type(e).__name__}: {str(e)[:160]}')
    for x in L:
        x['metodo'] = x['origem']                                       # a conta, igual na oficial e no pacote; a origem ainda ganha a procedência dos arquivos
    return L, E


# ------------------------------------------------------------------ skin de um .fantome
SEM_NADA = b'PROP' + (3).to_bytes(4, 'little') + bytes(8)               # BIN válido e vazio


class _DoPacote(ad._Slot):
    """O que `ad._Slot` entrega ao medidor, sem banco: esqueleto, malha e materiais lidos do pacote por cima do jogo."""

    def __init__(self, E, m, fichas):
        self.E, self.m, self.fichas, self._pele = E, m, fichas, None


def _fichas(F, f, asp, nomes, avisos):
    """{submalha: ficha neutra para o medidor}, na mesma forma de `ad._Slot._aparencia`."""
    try:
        P = af._pintar(F, SimpleNamespace(chave=af._Fonte.chave, tem=f.tem, bytes=f.bytes), asp, nomes)
    except FALHAS as e:
        avisos.append(f'material e textura do pacote não lidos, pele medida em UV: {type(e).__name__}: {str(e)[:120]}')
        return {}
    tamanho = {}
    for t in {x[0] for x in P.values()} - {None}:
        try:
            y = af._textura(f.bytes(t))
            tamanho[t] = [y['largura'], y['altura']]
        except FALHAS:
            pass
    if sem := [n for n, x in P.items() if x[0] not in tamanho]:
        avisos.append(f'sem textura de cor legível em {len(sem)} submalhas: ' + ', '.join(sem[:8]))
    marca = lambda letra, L: [None if k is None else letra + str(k) for k in ad._marcas(L)]
    return {n: dict(material=h, textura=t, tamanho=tamanho.get(x[0])) for (n, x), h, t in zip(P.items(), marca('m', [x[2] for x in P.values()]), marca('t', [x[0] for x in P.values()]))}


def _oficial(base):
    """caminho ou hash -> bytes do WAD oficial, ou None. Só para dizer o que o pacote mudou: nenhum número sai daqui."""
    try:
        w = fm.Wad(campeoes()[resolver(base)['wad']])
    except FALHAS:
        return None
    chave = lambda x: x if isinstance(x, int) else fm.hash_caminho(x.lower())
    return lambda x: w.ler(chave(x)) if chave(x) in w.blocos else None


def _acao_no_pacote(ident, folha):
    """A categoria da base para esta folha, pelo mesmo caminho da lista de clipes do pacote."""
    from . import visor_render
    acao = (visor_render.clipes_pacote(ident).get(folha) or {}).get('acao')
    return next((k for k, y in visor_render.ACOES.items() if y == acao), None) or categoria(folha)


def _montar_pacote(pacote, ident, clipe, folha, superficie):
    from . import visor_render                                          # traz o desenho junto: só quando há pacote
    pedido = folha or clipe
    z, avisos, f = visor_render._abrir(ident, pedido), [], pacote.fonte()
    try:
        ch, skin = pacote.base.split('/')
        F = cor.Ficha(f, ch, int(skin))
        asp, oficial, vistos = F.aspecto(), _oficial(pacote.base), {}

        def de_onde(x):
            if x not in vistos:
                a = oficial and oficial(x)
                vistos[x] = 'sem o jogo para comparar' if oficial is None else 'só existe no pacote' if a is None else 'igual ao jogo' if a == f.bytes(x) else 'do pacote'
            return vistos[x]
        anm = arquivo_do(z.campo)
        p = am._pose(f.bytes(anm), z.E)
        total = len(p['W'])
        if total != len(z.T) or len(z.vistas) != total:
            raise ValueError(f'{ident}, {pedido}: a cena tem {len(z.T)} quadros e a animação do pacote, {total}')
        skn = f.bytes(asp['skn'])
        m = Malha(skn, z.E)
        vis = np.array([[n.split('#')[0] in v for n in m.nomes] for v in z.vistas], bool).reshape(total, len(m.nomes))
        s = _DoPacote(z.E, m, _fichas(F, f, asp, m.nomes, avisos))
        origem = f"{pacote.ficha.get('nome') or ident}. Malha: {de_onde(asp['skn'])}; esqueleto: {de_onde(asp['skl'])}; animação: {de_onde(anm)}"
        if p['aditivo']:
            avisos.append('clipe aditivo: medido sobre o repouso, sem a pose a que o jogo o soma')
        elif fm.valor(z.campo, 'mMaskDataName'):
            avisos.append('clipe mascarado: medido sozinho, sem o que toca por baixo no jogo')
        L, E = _da_malha(s, dict(W=p['W'], fps=z.fps, vis=vis, ciclo=ad._ciclo(z.E, p), ancora=None), superficie, avisos)
        for x in L:
            x['origem'] += '. ' + origem
        try:
            a, b = _efeitos_do_pacote(z, f, f'data/characters/{ch}/skins/skin{int(skin)}.bin', asp, oficial, total, avisos)
            L, E = L + a, E + b
        except FALHAS as e:
            avisos.append(f'efeitos do pacote não lidos: {type(e).__name__}: {str(e)[:160]}')
        faltam = []
        try:
            cat, trilha = _acao_no_pacote(ident, z.folha), z.trilhas.get(fm.valor(z.campo, 'mTrackDataName'))
            modelo = _modelo(z.E, skn, ch, fm.valor(F.m, 'initialSubmeshToHide'), asp['escala'])
            a, faltam, M = _refazer(modelo, f.bytes(anm), round(z.fps, 3), cat, int(fm.valor(trilha, 'mBlendMode') or 0) if trilha is not None else 0, total, 'medido agora nos arquivos do pacote, pela conta que mediu as oficiais', avisos)
            for x in a:
                x['origem'] += '. ' + origem
            L += a
            if (bate := M['medidas'].get('bate_ms')) is not None:
                q = bate * z.fps / 1000
                E.append(_evento('Batida', q, q, 'Marcos', descricao='pico de velocidade da mão que manda, medido no próprio pacote'))
            avisos.append(f'pacote: medidas de clipe feitas como {cat}, a ação lida do nome no grafo; golpe e passada só se medem nas ações deles')
        except FALHAS as e:
            avisos.append(f'pacote: medidas de clipe não feitas: {type(e).__name__}: {str(e)[:160]}')

        def repouso():
            ocultas = F.esconde()
            visiveis = tuple(n for n in m.nomes if fm.H(n) not in ocultas)
            return _medir_proporcoes(f.bytes(asp['skl']), skn, visiveis)

        propor, lacunas = _proporcoes(ident, total, avisos, repouso)
        L.extend(propor)
        faltam.extend(lacunas)
        avisos += ['pacote: ' + origem, 'pacote: a duração desenhada dos efeitos, as viradas, as trocas entre clipes e a paleta ficam de fora: a base só as mediu nas skins oficiais, e o número delas não vale para esta']
    finally:
        f.fecha()
    E.sort(key=lambda e: (e['inicio'], e['nome']))
    r = dict(id=ident, base=pacote.base, pacote=True, clipe=clipe, folha=z.folha, folhas=list(z.variantes), total=total, fps=round(z.fps, 5), metricas=L, eventos=E, avisos=list(dict.fromkeys(avisos)), ausentes=faltam, fonte=f'pacote {pacote.hash[:12]} por cima do jogo instalado')
    json.dumps(r, allow_nan=False)
    return r


def _efeitos_do_pacote(z, f, bin_, asp, oficial, total, avisos):
    """O grafo e os BIN que o jogo leria com o pacote instalado. O que não está nem no pacote nem no WAD do campeão falta, e é dito: nada vem do índice da Riot."""
    faltam, da_riot, lidos, mudados = [], set(), 0, 0

    def le(rel):
        nonlocal lidos, mudados
        if not f.tem(rel):
            if rel == bin_:
                return None
            faltam.append(rel)
            return SEM_NADA                                             # devolver None faria `dos_arquivos` completar com o índice oficial
        b, a = f.bytes(rel), oficial and oficial(rel)
        lidos, mudados = lidos + 1, mudados + (a != b)
        if a is not None:
            da_riot.update(conteudo for conteudo, _ in linha_vfx._ler_bin(a)[1].values())
        return b
    ef = linha_vfx.dos_arquivos(le, bin_, f.bytes(asp['skl']))
    hc = next((h for h, x in z.C.items() if x is z.campo), None)
    c = linha_vfx.linha(ef, hc, linha_vfx.Relogio(z.fps, total, 'grafo do pacote', None), detalhe=True)
    if c['estado'] != 'ok':
        raise ValueError(c.get('motivo') or c['estado'])
    if faltam:
        avisos.append(f'efeitos: {len(faltam)} BIN ligados não estão no pacote nem no WAD do campeão, e os efeitos deles não aparecem')
    if oficial:
        avisos.append(f'efeitos: {mudados} dos {lidos} BIN lidos são do pacote; os outros são iguais aos do jogo')
    return _dos_efeitos(c, total, avisos, lambda y: '' if oficial is None else '. Efeito igual ao do jogo' if y['conteudo'] in da_riot else '. Efeito alterado ou criado pelo pacote')


# ------------------------------------------------------------------ tudo
def _montar(ident, clipe, folha, superficie):
    with closing(catalogo._abrir()) as db:
        db.execute("attach database ':memory:' as idx")
        db.isolation_level = None                                       # nada a confirmar: só o índice em memória é escrito
        ad.preparar(db)
        slot, avisos = _slot(db, ident), []
        if not slot['grafo']:
            raise ValueError(f'{ident} não tem grafo de animação na base, e o BIN dela não aponta nenhum que a base conheça')
        if slot.get('grafo_herdado'):
            avisos.append(f"os clipes são do grafo de {slot['grafo']}, que o BIN desta skin aponta; pose e malha são as dela")
        x, folhas, total = _escolher(db, am._clipes(db, slot), clipe, folha)
        s = dados = None
        try:
            s = ad._Slot(db, slot)
            _, dados, _ = s.preparar(x)
            total = len(dados['W'])
        except FALHAS as e:
            avisos.append(f'arquivos do jogo não lidos, sem pele nem peças: {type(e).__name__}: {str(e)[:160]}')
        if not total:
            raise ValueError('nem o jogo instalado nem a base dizem quantos quadros o clipe tem')
        if len(folhas) > 1:
            avisos.append(f"{clipe} é composto: medida só a folha {x['clipe']}, de {', '.join(folhas)}")
        L, E = [], []
        if s is not None:
            avisos += [f'skin: {y}' for y in s.lacunas]
            if (modo := s.uso(x)['composicao']) != 'inteiro':
                avisos.append(f'clipe {modo}: medido sozinho, sem o que toca por baixo no jogo')
            L, E = _da_malha(s, dados, superficie, avisos)
        try:
            a, b = _dos_efeitos(_efeitos_do_slot(db, slot, x['clipe']), total, avisos)
            L, E = L + a, E + b
        except FALHAS as e:
            avisos.append(f'efeitos não lidos: {type(e).__name__}: {str(e)[:160]}')
        notas, faltam = [], []
        base = _da_base(db, slot, x, total, notas)
        if not base and s is not None:
            try:
                modelo = extrair.abrir_modelo(s.w, slot['ch'], slot['skin'], slot['skl'], slot['skn'])
                base, faltam, _ = _refazer(modelo, s.w.ler(int(x['anm'], 16)), round(am._ritmo(x), 3), x['categoria'], x['modo'] or 0, total, 'medido agora nos arquivos desta skin, pela conta da base', avisos)
                notas = [f'{y.split(":")[0]}: refeitas agora nos arquivos desta skin' for y in notas]
            except FALHAS as e:
                notas.append(f'medidas do clipe não refeitas: {type(e).__name__}: {str(e)[:160]}')
        L, avisos = L + base, avisos + notas
        propor, lacunas = _proporcoes(f"{slot['ch']}/{slot['skin']}", total, avisos)
        L.extend(propor)
        faltam.extend(lacunas)
        patch = db.execute("select valor from meta where chave='patch'").fetchone()[0]
        E.sort(key=lambda e: (e['inicio'], e['nome']))
        r = dict(id=f"{slot['ch']}/{slot['skin']}", clipe=clipe, folha=x['clipe'], folhas=folhas, total=total, fps=am._ritmo(x), metricas=L, eventos=E, avisos=list(dict.fromkeys(avisos)), ausentes=faltam,
                 fonte=f"base do patch {patch}" + (', ANM, malha e BIN do jogo instalado' if s is not None else ''))
        json.dumps(r, allow_nan=False)
        return r


def detalhe(id, clipe, folha=None, superficie=True):
    """Erro de pedido sai como ValueError, com a frase pronta para mostrar. Uma conta por vez; o clipe já feito volta da memória. O resultado é partilhado: quem chama não o altera."""
    k, pacote = (str(id).lower(), str(clipe).lower(), folha and folha.lower(), bool(superficie)), None
    if k[0].startswith('mod-'):
        from . import visor_pacote
        if (pacote := visor_pacote.obter(id)) is None:                  # antes da memória: pacote descartado não continua respondendo
            raise ValueError(f'pacote não importado nesta sessão: {id}')
    with _trava:
        if k in _pronto:
            _pronto.move_to_end(k)
            return _pronto[k]
        r = _pronto[k] = _montar_pacote(pacote, id, clipe, folha, superficie) if pacote else _montar(id, clipe, folha, superficie)
        while len(_pronto) > GUARDA:
            _pronto.popitem(last=False)
        return r
