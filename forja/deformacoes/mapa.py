"""Panorama dos parâmetros já medidos, por skin e clipe, no universo inteiro. Só lê o acervo: não mede, não grava e não abre banco.

`mapa(db, slots)` recebe a sessão de `catalogo_integral` e linhas de `skins`. Cada slot rende uma linha por clipe do grafo dele, ou uma linha sem clipe, para nenhum sair do denominador.

Nomes de `parametro` (`mapa(...)['nomes']` traz todos): `familia.coluna` (medidas.strain_max, deformacao.s1), só a coluna (strain_max, s1, braco.fracao_ativa), a família ou um tema (strain, rotacao, amplitude, torcao, cadeia, pele, braco).

    medidas, tempos, cadeias  leitura histórica dos ossos, feita uma vez por conteúdo de ANM, no esqueleto de UMA skin. Vale para o slot quando o esqueleto e o ritmo são os mesmos; senão o número vem em `referencia`, nunca em `valor`
    pecas                     sinal dos ossos de cada peça, medido no esqueleto e no ritmo do próprio slot
    superficie                a pele por região, do resumo de cada análise gravada em `def_*`
    deformacao                tudo o que `acervo_deformacao.parametros()` declara, e a sintaxe dele: s1, extensao.s1, sinal.torcao.maximo, braco.<caminho da ficha>. Sinal histórico de osso não o substitui: sem análise gravada fica pendente, com o comando que mede aquele clipe na hora
"""
import json
import re
import shlex
from collections import Counter

import numpy as np

from ..base import dicionario

# Do que mais diz sobre o slot ao que menos diz: é a ordem que escolhe o melhor estado de um slot com vários clipes.
ESTADOS = dict(
    medido='há valor, medido no esqueleto e no ritmo deste slot', analisado='há análise gravada para este clipe; o número sai na página ou em `consulta`', sem_evento='medido com tudo o que o parâmetro pede, e o que ele descreve não aconteceu. Nunca é falta de dado',
    sem_valor='o clipe foi medido, mas falta este número: parte não reconhecida ou motivo não gravado. Não é zero nem sem_evento', outra_malha='medido neste esqueleto com outra malha ou régua de altura, de que este parâmetro depende', outra_categoria='medido neste esqueleto, mas o clipe foi lido como outra ação e este parâmetro depende dela',
    outro_ritmo='medido neste esqueleto em outro ritmo', outro_rig='o mesmo ANM, medido em outro esqueleto', rig_desconhecido='não há como conferir o esqueleto', desatualizado='gravado por outra versão do medidor',
    falha='o medidor tentou e não conseguiu', pendente='dá para medir e ainda não foi medido', ausente='falta a fonte: grafo, esqueleto, malha ou ANM', nao_se_aplica='o parâmetro não existe para este clipe')
N = {k: i for i, k in enumerate(ESTADOS)}
HERDADOS = ('outra_malha', 'outra_categoria', 'outro_ritmo', 'outro_rig', 'rig_desconhecido')

# Por que uma coluna medida está vazia. As condições repetem as de base/medir.py, base/extrair.py e decisao/sinais.py.
VAZIOS = {
    10: ('nao_se_aplica', 'clipe com menos de 3 quadros'), 11: ('nao_se_aplica', 'só existe em clipe de andar ou correr'), 12: ('nao_se_aplica', 'só existe em ataque, magia, emote, controle e saída de ataque'),
    13: ('nao_se_aplica', 'só existe em ciclo'), 14: ('sem_valor', 'bacia e quatro pontas do corpo não foram reconhecidas: sem cobertura'), 15: ('nao_se_aplica', 'clipe curto demais para esta medida'), 16: ('nao_se_aplica', 'só existe fora de ciclo'),
    17: ('sem_valor', 'nenhum membro reconhecido para comparar com o repouso: sem cobertura'), 18: ('nao_se_aplica', 'ANM denso: não guarda chaves de curva'), 19: ('nao_se_aplica', 'camada aditiva: não há pose inteira para o tempo do corpo'),
    20: ('sem_evento', 'nenhuma mão passa da velocidade mínima de golpe'), 21: ('sem_evento', 'a mão não para depois do golpe'), 22: ('sem_evento', 'os pés não formam passada no chão'), 23: ('sem_evento', 'nenhum membro estica mais de 5 %'),
    24: ('sem_evento', 'o esticão não volta a 25 % do pico até o fim do clipe'), 25: ('sem_evento', 'o clipe já começa esticado'), 26: ('sem_evento', 'nenhum gesto entre duas paradas'), 27: ('sem_evento', 'quase nada se mexe'),
    28: ('sem_evento', 'o movimento dessas partes, ou a ligação entre elas, não chega ao mínimo da medida'), 29: ('sem_valor', 'parte do corpo sem osso reconhecido ou com sinal incompleto: sem cobertura'), 30: ('sem_valor', 'vazio na base, sem motivo gravado'), 31: ('sem_valor', 'nenhuma cadeia medida neste clipe: a base não diz se o esqueleto não tem ou se foi pulada'),
    32: ('pendente', 'conteúdo fora desta tabela')}

MARCHAS, GOLPES = ('anda', 'corre', 'corre_rapido'), ('ataque', 'critico', 'magia', 'sai_do_ataque', 'emote', 'controle')
_v = lambda s: frozenset(s.split())
MARCHA = _v('passada cadencia esteira esteira_ms apoio duplo_apoio voo largura_passo pe_altura pe_desliza simetria_passo passos_no_clipe esteira_dir pes_fecham pe_por mao_no_chao galope sola_alta')
GOLPE = _v('bate_ms golpe_em golpe_ms antecipa antecipa_ms antecipa_rel avanca passa segura_ms segura_depois_ms assenta_ms pico_dura_ms golpe_vel')
CURVA = _v('curva_pesada erro_giro erro_reta chaves chaves_por_s chaves_max_s chaves_desigual')
CORPO = re.compile(r'(giro_(quadril|peito|cabeca|mao|pe)|atraso_\w+|sobreposicao|ordem|parada_espalha_ms|(quadril|peito|cabeca)_\w+|contra|torce|olhar_\w+|juntos|assimetria|tronco_(inclina|varre|lado)|(joelho|cotovelo)_\w+|gira_total|desloca)$')
OITO = re.compile(r'(liso|atraso_\w+|sobreposicao|ordem|parada_espalha_ms|cabeca_antes_ms)$')
# De que partes a medida precisa. Só com todas reconhecidas o vazio quer dizer movimento pequeno, e não osso que falta.
PRECISA = {**{f'atraso_{k}': (k,) for k in ('peito', 'cabeca', 'mao', 'pe')}, 'contra': ('peito',), **dict.fromkeys(('cabeca_estavel', 'cabeca_antes_ms'), ('peito', 'cabeca')), **dict.fromkeys(('sobreposicao', 'ordem', 'parada_espalha_ms'), ('peito', 'cabeca', 'mao', 'pe')),
           **dict.fromkeys(GOLPE, ('mao',))}
SETE = ('quadril', 'coluna', 'cabeca', 'bracoE', 'bracoD', 'pernaE', 'pernaD')
# Medidas que passam pela malha (massa, sola do pé, grossura do corpo) e as que dividem pela altura do personagem.
MALHA = MARCHA | _v('cm_alto cm_sobe cm_lado cm_frente cm_vel cm_acel_p95 cm_fora_apoio raio_giro tronco_volume volume_varia esconde penetra penetra_tempo penetra_repouso')
REGUA = re.compile(r'%|cm|m/s|altura|^m$')

PELE = dict(extensao=('razão', 'maior extensão da pele da região no clipe'), compressao=('razão', 'maior compressão da pele da região no clipe'),
            torcao_graus=('graus', 'maior torção dos ossos que movem a região'), rotacao_graus=('graus', 'maior giro local em ocorrência da região'))
ZERO = 1e-3                                             # a resolução do índice: abaixo disto a pele medida não saiu do repouso
TEMAS = dict(strain=r'medidas\.strain_', rotacao=r'\w+\.(giro\w*|rom_medio|gira_total|\w+_gira|olhar_giro|emenda_giro|base_giro|rotacao|rotacao_graus)$', amplitude=r'\w+\.(\w+_amp|amp_\w+|amplitude|rom_medio)$', torcao=r'\w+\.(torce|torcao\w*)$', cadeia=r'cadeias\.')
POR_NATUREZA = dict(pele='pele', braco='braço', bracos='braço')
PRINCIPAIS = ('medidas.strain_max', 'medidas.strain_min', 'medidas.strain_onde', 'medidas.giro_medio', 'medidas.rom_medio', 'medidas.torce', 'tempos.coluna_amp', 'tempos.bracos_amp', 'tempos.pernas_amp', 'cadeias.estica', 'cadeias.torcao_max', 'cadeias.amp_ponta',
              'pecas.amplitude', 'pecas.giro', 'pecas.torcao', 'superficie.extensao', 'superficie.compressao', 'deformacao.s1', 'deformacao.s2', 'deformacao.area', 'deformacao.anisotropia', 'deformacao.rotacao', 'deformacao.torcao', 'deformacao.braco.fracao_ativa')
NATUREZA = dict(medidas='ossos do corpo, leitura histórica', tempos='ossos do corpo, leitura histórica', cadeias='ossos das partes soltas, leitura histórica', pecas='ossos de cada peça, no esqueleto do slot', superficie='pele, por região, da análise nova', deformacao='pele, ossos e braços: o verbete de cada nome diz qual')
DA_BASE, DA_ANALISE = ('medidas', 'tempos', 'cadeias'), ('superficie', 'deformacao')
FONTES = dict(medidas='medidas, por conteudo', tempos='tempos, por conteudo', cadeias='cadeias, por conteudo e cadeia', pecas='idx.mov_medidas, por conteudo, rig e ritmo; nomes em idx.mov_pecas', superficie='idx.def_slots, def_usos e def_analises.resumo', deformacao='idx.def_slots, def_usos, def_analises e def_alvos',
              universo='skins e clipes', conteudo='anms, de clipes.anm', esqueleto='campeoes.wad e idx.mov_rigs, de skins.skl')
FORA = dict(passagens='por conteúdo e parte, com procedência própria: hora em que cada parte chega à pose nova', viradas='por grafo, clipe e valor: clipes que giram o tronco com o alvo', olhar='por grafo, clipe e valor', trocas='por par de clipes, não por clipe', leis='por esqueleto e cadeia, sem clipe', corpos='por esqueleto, sem clipe')
LIMITES = ['valor de osso não diz quanto a pele deforma', 'clipe aditivo ou mascarado foi medido sozinho, sem o que toca por baixo', 'o esqueleto é o conteúdo registrado no índice de movimento: o WAD local não é relido aqui',
           'personagem sem perna ou cabeça reconhecida usa a malha como régua: nele, % da altura pode mudar entre skins do mesmo esqueleto', 'na base, o ritmo é o do clipe que mediu; diferença de até 0,1 quadro por segundo conta como igual']
MAX_LINHAS, MAX_PARTES, BLOCO = 200, 12, 4000
# Colunas que as contas usam, além das que o catálogo de nomes acha sozinho
CLIPES = 'clipe tipo categoria anm tique trilha mascara filhos'
MEDIDAS = 'ch skin skl fps categoria aditivo n ciclo corpo_ok denso bate_ms pe_por passada strain_max giro_peito giro_cabeca giro_mao giro_pe'


def _em_blocos(db, sql, chaves, n=BLOCO):
    """sql com um `(SELECT value FROM json_each(?))`: a lista vai como um parâmetro só, em páginas."""
    for i in range(0, len(chaves), n):
        yield from map(tuple, db.execute(sql, (json.dumps(chaves[i:i + n]),)))


def _tem(db, tabela, onde='idx'):
    return db.execute(f"SELECT 1 FROM {onde}.sqlite_master WHERE type='table' AND name=?", (tabela,)).fetchone() is not None


def _fonte(db, tabela, colunas):
    """A tabela da base, com nulo no lugar da coluna que esta versão dela não tem"""
    tem = {x[1] for x in db.execute(f'PRAGMA table_info({tabela})')}
    falta = [c for c in colunas.split() if c not in tem]
    return f"(SELECT *, {', '.join(f'NULL AS {c}' for c in falta)} FROM {tabela})" if falta else tabela


# ------------------------------------------------------------------ nomes
def _novos():
    """{nome: (unidade, o que é, natureza)} do que o medidor de deformação declara, com `sinal.TIPO` aberto em cada tipo"""
    from .. import acervo_deformacao as ad
    x = ad.parametros()
    tipos, r = x['tipos'], {}
    natureza = lambda tipo: 'pele' if tipo in ad.PELE else 'osso'
    for k, v in tipos.items():
        r[k] = v['unidade'], 'intensidade das ocorrências deste tipo', natureza(k)
    for v in x['parametros']:
        nome, e = v['nome'], v['o_que']
        if 'TIPO' in nome:
            r |= {nome.replace('TIPO', k): (y['unidade'], e, natureza(k)) for k, y in tipos.items()}
        else:
            r[nome] = v['unidade'], e, 'braço' if nome.startswith('braco.') else 'pele' if 'pele' in v['escopo'] else 'pele ou osso, conforme a ocorrência'
    return r


def _catalogo(db):
    """-> ({nome: (unidade, o que é, natureza)} de tudo o que se aceita, faltas). As colunas vêm das tabelas: medida nova na base entra sozinha."""
    from .. import acervo_movimento as am
    from ..decisao import sinais
    r, faltas = {}, []
    for fam, verbetes in (('medidas', dicionario.MEDIDAS), ('tempos', sinais.TEMPO), ('cadeias', dicionario.CADEIAS)):
        colunas = [x[1] for x in db.execute(f'PRAGMA table_info({fam})')]
        if not colunas:
            faltas.append(f'a base não tem a tabela {fam}')
        for c in colunas:
            if c not in dicionario.CHAVES:
                v = verbetes.get(c) or (None, 'sem verbete no dicionário da base')
                r[f'{fam}.{c}'] = (*((v['unidade'], v['e']) if isinstance(v, dict) else v), 'osso')
    r |= {f'pecas.{c}': (am.UNIDADES.get(c), 'por peça do esqueleto do slot', 'osso') for c in am.COLUNAS[1:]}
    r |= {f'superficie.{c}': (*v, 'osso' if 'graus' in c else 'pele') for c, v in PELE.items()}
    return r | {f'deformacao.{c}': v for c, v in _novos().items()}, faltas


def _escolher(catalogo, pedido):
    p = str(pedido).strip().lower()
    resto = lambda k: k.partition('.')[2].lower()
    nomes = [k for k in catalogo if k.lower() == p or k.lower().startswith(p + '.')] or [k for k in catalogo if p in TEMAS and re.match(TEMAS[p], k)] or [k for k in catalogo if resto(k) == p or resto(k).startswith(p + '.')]
    if p in POR_NATUREZA:
        nomes = [k for k in catalogo if k in nomes or k.partition('.')[0] in DA_ANALISE and catalogo[k][2] == POR_NATUREZA[p]]
    if not nomes:                                       # composto que a lista não enumera: extensao.s1, braco.juntas.L_Shoulder.amplitude
        from .. import acervo_deformacao as ad
        nome = str(pedido).strip().removeprefix('deformacao.')
        try:
            escopo, tipo, campo = ad._parametro(nome)
        except ValueError:
            pass
        else:
            base = catalogo.get(f'deformacao.{campo}', (None, 'caminho da ficha do braço', None))
            catalogo[f'deformacao.{nome}'] = *base[:2], 'braço' if escopo == 'braco' else 'pele' if tipo in ad.PELE else 'osso'
            nomes = [f'deformacao.{nome}']
    if not nomes:
        perto = [k for k in catalogo if p and p in k.lower()][:12]
        raise ValueError(f'parâmetro desconhecido: {pedido}. ' + (f'Parecidos: {", ".join(perto)}. ' if perto else '') + f'Famílias: {", ".join(NATUREZA)}. Temas: {", ".join((*TEMAS, *POR_NATUREZA))}. Sem parametro, `nomes` traz todos')
    return nomes


# ------------------------------------------------------------------ o universo, em vetores
def _codigos(*listas):
    """Listas -> vetores de inteiros com o mesmo código para o mesmo valor; None vira -1."""
    d = {}
    return [np.array([-1 if x is None else d.setdefault(x, len(d)) for x in L], np.int64) for L in listas]


class _Universo:
    """Uma posição por linha do mapa: `slot`, `clipe` (-1 sem clipe) e `conteudo` (-1 sem ANM) são índices em S, C e K."""

    def __init__(self, db, slots):
        self.db, self.S = db, sorted({(s['ch'], s['skin']): dict(s) for s in slots}.values(), key=lambda s: (s['ch'], s['skin']))
        S = self.S
        grafos = sorted({s['grafo'] for s in S if s['grafo']})
        self.C = C = list(_em_blocos(db, f'''SELECT c.grafo, c.clipe, c.tipo, c.categoria, c.anm, a.conteudo, c.tique, c.trilha, c.mascara, t.modo FROM {_fonte(db, 'clipes', CLIPES)} c LEFT JOIN anms a ON a.anm=c.anm
            LEFT JOIN trilhas t ON t.grafo=c.grafo AND t.trilha=c.trilha WHERE c.grafo IN (SELECT value FROM json_each(?)) ORDER BY c.grafo, c.clipe''', grafos, 300))
        faixa = {}
        for i, c in enumerate(C):
            faixa.setdefault(c[0], [i, 0])[1] += 1
        self.faixas = [faixa.get(s['grafo'], (0, 0)) for s in S]
        ini, n = np.array(self.faixas, np.int64).reshape(-1, 2).T
        linhas = np.maximum(n, 1)
        self.comeco = np.cumsum(linhas) - linhas
        self.slot = np.repeat(np.arange(len(S)), linhas)
        self.clipe = np.where(n[self.slot] > 0, np.arange(linhas.sum()) - self.comeco[self.slot] + ini[self.slot], -1)
        # sem clipe, os vetores por clipe são lidos na última posição, que guarda o vazio
        self.K = sorted({c[5] for c in C if c[5]})
        onde = {k: i for i, k in enumerate(self.K)}
        self.conteudo = np.array([onde.get(c[5], -1) for c in C] + [-1], np.int64)[self.clipe]
        self.tem_anm = np.array([c[4] is not None for c in C] + [False])[self.clipe]
        self.ritmo = np.array([round(1000 * (round(1 / c[6], 3) if c[6] else 30.)) for c in C] + [0], np.int64)[self.clipe]        # a conta de acervo_movimento._ritmo
        self.wads = dict(map(tuple, db.execute('SELECT ch, wad FROM campeoes')))
        self.rigs = {(w, k): r for w, k, r in db.execute('SELECT wad, skl, rig FROM idx.mov_rigs')} if _tem(db, 'mov_rigs') else {}
        self.rig = [self.rigs.get((self.wads.get(s['ch'], s['ch']), s['skl'])) for s in S]
        self._base()

    def _base(self):
        """Estado comum a medidas, tempos e cadeias: contra o esqueleto, o ritmo, a malha e a ação de quem mediu cada conteúdo."""
        M = {k: x for k, *x in _em_blocos(self.db, f'''SELECT m.conteudo, m.ch, m.skin, m.skl, m.fps, m.categoria, m.aditivo, m.n, s.skn, s.escala FROM {_fonte(self.db, 'medidas', MEDIDAS)} m LEFT JOIN {_fonte(self.db, 'skins', 'skn escala')} s ON s.ch=m.ch AND s.skin=m.skin
            WHERE m.conteudo IN (SELECT value FROM json_each(?))''', self.K)}
        self.M = [M.get(k) for k in self.K]
        L, c, s = [x or [None] * 9 for x in self.M] + [[None] * 9], self.conteudo, self.slot
        grupo = lambda x: 'marcha' if x in MARCHAS else 'golpe' if x in GOLPES else 'outro'
        par = lambda dele, meu, i, j: (lambda a, b: (a[i], b[j]))(*_codigos(dele, meu))
        rm, rs = par([self.rigs.get((self.wads.get(x[0], x[0]), x[2])) for x in L], self.rig, c, s)
        cm, cs = par([x[0] for x in L], [x['ch'] for x in self.S], c, s)
        mm, ms = par([x[0] and (x[0], x[7], x[8]) for x in L], [(x['ch'], x['skn'], x.get('escala')) for x in self.S], c, s)
        gm, gs = par([x[4] and grupo(x[4]) for x in L], [grupo(x[3]) for x in self.C] + ['outro'], c, self.clipe)
        fps = np.array([x[3] or 0 for x in L], float)[c]
        tem = np.array([x is not None for x in self.M] + [False])[c]
        self.estado_base = np.select([self.clipe < 0, ~self.tem_anm, c < 0, ~tem, (rm < 0) | (rs < 0), rm != rs, np.abs(fps - self.ritmo / 1000) > .1],
                                     [N[k] for k in ('ausente', 'nao_se_aplica', 'ausente', 'pendente', 'rig_desconhecido', 'outro_rig', 'outro_ritmo')], N['medido'])
        self.iguais = dict(regua=cm == cs, malha=mm == ms, acao=gm == gs)
        self.composicao = np.where(self.tem_anm, np.where(np.array([bool(x[9]) for x in self.C] + [False])[self.clipe] | np.array([bool(x[5]) for x in L])[c], 0, np.where(np.array([bool(x[8]) for x in self.C] + [False])[self.clipe], 1, 2)), 3)

    def pecas(self):
        from .. import acervo_movimento as am
        achado = np.full(len(self.slot), -1)
        if _tem(self.db, 'mov_medidas') and self.K:
            onde = {k: i for i, k in enumerate(self.K)}
            G = [(onde[k], r, q, v == am.MEDIDA) for k, r, q, v in self.db.execute('SELECT conteudo, rig, ritmo, versao FROM idx.mov_medidas') if k in onde]
            r_idx, r_slot = _codigos([x[1] for x in G], self.rig)
            chave = lambda k, r, q: (k * (1 << 14) + r) * (1 << 22) + q            # até 16 mil esqueletos e 4 milhões de milésimos de quadro por segundo
            a = chave(np.array([x[0] for x in G], np.int64), r_idx, np.array([x[2] for x in G], np.int64))
            o = np.argsort(a)
            b = chave(self.conteudo, r_slot[self.slot], self.ritmo)
            p = np.minimum(np.searchsorted(a[o], b), max(len(a) - 1, 0))
            if len(a):
                achado = np.where((a[o][p] == b) & (self.conteudo >= 0) & (r_slot[self.slot] >= 0), np.array([x[3] for x in G], int)[o][p], -1)
        sem_rig = np.array([r is None for r in self.rig])[self.slot]
        return np.select([self.clipe < 0, ~self.tem_anm, (self.conteudo < 0) | sem_rig, achado == 1, achado == 0], [N[k] for k in ('ausente', 'nao_se_aplica', 'ausente', 'analisado', 'desatualizado')], N['pendente'])

    def deformacao(self):
        """Estado por linha. Guarda em `def_slots` e `def_usos` o que o índice diz de cada slot e clipe."""
        r = np.where(self.clipe < 0, N['ausente'], np.where(self.tem_anm, N['pendente'], N['nao_se_aplica']))
        r[(self.conteudo < 0) & self.tem_anm | np.array([not s['tem_malha'] or not s['skl'] for s in self.S], bool)[self.slot] & self.tem_anm] = N['ausente']
        self.def_usos, self.def_slots = {}, {}
        if not _tem(self.db, 'def_slots') or not self.db.execute('SELECT 1 FROM idx.def_slots LIMIT 1').fetchone():
            return r
        from .. import acervo_deformacao as ad
        D = {(x['ch'], x['skin']): (x['versao'] == ad.VERSAO, x['conjunto']) for x in self.db.execute('SELECT ch, skin, versao, conjunto FROM idx.def_slots')}
        self.def_slots = {i: D[s['ch'], s['skin']] for i, s in enumerate(self.S) if (s['ch'], s['skin']) in D}
        for q, clipe, a, motivo, composicao, versao in _em_blocos(self.db, '''SELECT u.conjunto, u.clipe, u.analise, u.motivo, u.composicao, a.versao FROM idx.def_usos u LEFT JOIN idx.def_analises a ON a.n=u.analise
                WHERE u.conjunto IN (SELECT value FROM json_each(?))''', sorted({q for _, q in self.def_slots.values() if q is not None}), 300):
            self.def_usos.setdefault(q, {})[clipe] = N['falha'] if a is None else N['analisado'] if versao == ad.MEDIDA else N['desatualizado'], a, motivo, composicao
        for i, (atual, q) in self.def_slots.items():
            usos, (ini, n) = self.def_usos.get(q, {}), self.faixas[i]
            for j in range(n if usos else 0):
                if x := usos.get(self.C[ini + j][1]):
                    r[self.comeco[i] + j] = x[0] if atual else N['desatualizado']
        return r


# ------------------------------------------------------------------ colunas da base
def _caso(col):
    """CASE que diz por que a coluna de `medidas` está vazia: 1 com valor, senão um código de VAZIOS."""
    q = [f'm."{col}" IS NOT NULL THEN 1']
    if col in CURVA:
        q += ['m.denso=1 THEN 18']
    else:
        q += ['m.n<3 THEN 10']
        q += [f"m.categoria NOT IN {MARCHAS} THEN 11"] * (col in MARCHA) + [f"m.categoria NOT IN {GOLPES} THEN 12"] * (col in GOLPE)
        q += ['m.ciclo=0 THEN 13'] * (col in ('emenda_c1', 'emenda_rel', 'emenda_giro')) + ['m.ciclo=1 THEN 16'] * (col == 'parada_espalha_ms')
        q += ['coalesce(m.corpo_ok,0)=0 THEN 14'] * bool(CORPO.match(col) or col in GOLPE or col in MARCHA and col != 'galope') + ['m.n<8 THEN 15'] * bool(OITO.match(col) or col in GOLPE)
        q += [f'm.giro_{x} IS NULL THEN 29' for x in PRECISA.get(col, ())]
        q += ['m.bate_ms IS NOT NULL THEN 21'] * (col == 'passa') + ['1 THEN 20'] * (col in GOLPE)
        q += ['m.pe_por IS NOT NULL AND m.passada IS NULL THEN 22'] * (col in MARCHA)
        if col.startswith('strain_'):
            q += ['m.strain_max IS NULL THEN 17'] + ['m.strain_max<=0.05 THEN 23'] * (col not in ('strain_min', 'strain_tempo', 'strain_onde')) + {'strain_recupera_ms': ['1 THEN 24'], 'strain_entra_ms': ['1 THEN 25']}.get(col, [])
        q += ['1 THEN 26'] * (col in ('entra_suave', 'forma_vel', 'gesto_ms', 'gestos_por_s', 'arco_corda')) + ['1 THEN 27'] * (col in ('freq_dominante', 'freq_95', 'c1_rel', 'emenda_rel'))
        q += ['1 THEN 28'] * (col in PRECISA)
    return 'CASE ' + ' '.join('WHEN ' + x for x in q) + ' ELSE 30 END'


def _vazio_no_tempo(col):
    """O fim do CASE de uma coluna de `tempos`, nas condições de decisao/sinais.resumo"""
    parte = col.partition('_')[0]
    usa = dict(coluna_passo=('pernas', 'coluna'), braco_passo=('pernas', 'bracos'), braco_passo_ms=('pernas', 'bracos'), coluna_contra=('quadril', 'coluna'), sincronia=SETE, pico_espalha_ms=SETE).get(col, (parte,) + ('quadril',) * col.endswith('_atraso_ms'))
    q = [f't.{x}_amp IS NULL THEN 29' for x in usa] + ['m.ciclo=0 THEN 13'] * ('_passo' in col) + ['m.n<9 THEN 15'] * ('_passo' in col) + ['m.n<8 THEN 15'] * col.endswith('_atraso_ms')
    return ' '.join('WHEN ' + x for x in q) + ' ELSE 28'


def _codigos_da_base(db, fam, cols, K):
    """(conteúdos x colunas) de códigos: 1 com valor, os de VAZIOS sem ele"""
    medidas = _fonte(db, 'medidas', MEDIDAS)
    if fam == 'medidas':
        sql = f"SELECT m.conteudo, {', '.join(map(_caso, cols))} FROM {medidas} m WHERE m.conteudo IN (SELECT value FROM json_each(?))"
    elif fam == 'tempos':
        falta = 'WHEN t.conteudo IS NULL THEN CASE WHEN m.aditivo=1 THEN 19 WHEN m.n<8 THEN 15 WHEN coalesce(m.corpo_ok,0)=0 THEN 14 ELSE 32 END'
        sql = f"""SELECT m.conteudo, {', '.join(f'CASE WHEN t."{c}" IS NOT NULL THEN 1 {falta} {_vazio_no_tempo(c)} END' for c in cols)} FROM {medidas} m LEFT JOIN tempos t ON t.conteudo=m.conteudo WHERE m.conteudo IN (SELECT value FROM json_each(?))"""
    else:
        falta = 'WHEN count(t.conteudo)=0 THEN CASE WHEN m.n<8 THEN 15 ELSE 31 END'
        sql = f"""SELECT m.conteudo, {', '.join(f'CASE WHEN count(t."{c}")>0 THEN 1 {falta} ELSE {27 if c.startswith("freq_") else 30} END' for c in cols)} FROM {medidas} m LEFT JOIN cadeias t ON t.conteudo=m.conteudo WHERE m.conteudo IN (SELECT value FROM json_each(?)) GROUP BY m.conteudo"""
    onde, r = {k: i for i, k in enumerate(K)}, np.zeros((len(K) + 1, len(cols)), np.uint8)
    L = list(_em_blocos(db, sql, K))
    if L:
        r[[onde[x[0]] for x in L]] = np.array([x[1:] for x in L], np.uint8)
    return r


def _depende(fam, col, unidade):
    """De que, além do esqueleto e do ritmo, o número depende: a malha, a régua de altura ou a ação em que o clipe foi lido."""
    escala = REGUA.search(unidade or '') or col in GOLPE or (fam, col) == ('cadeias', 'comp')
    return 'malha' if col in MALHA else 'regua' if escala and fam != 'tempos' else None, fam == 'medidas' and (col in MARCHA or col in GOLPE)


def _vale(u, malha, acao):
    """Estado de cada linha para um parâmetro da base, antes de olhar se há valor"""
    r = u.estado_base
    if acao:
        r = np.where((r == N['medido']) & ~u.iguais['acao'], N['outra_categoria'], r)
    return np.where((r == N['medido']) & ~u.iguais[malha], N['outra_malha'], r) if malha else r


# ------------------------------------------------------------------ contas
def _partes(u, estado):
    """Linhas e slots por estado. Cada conta soma o total: a dos slots usa o melhor estado de cada um."""
    nomes = list(ESTADOS)
    melhor = np.minimum.reduceat(estado, u.comeco)
    return dict(linhas={nomes[i]: int(n) for i, n in enumerate(np.bincount(estado, minlength=len(nomes))) if n}, slots={nomes[i]: int(n) for i, n in enumerate(np.bincount(melhor, minlength=len(nomes))) if n})


COLUNAS = ('medido', 'sem_evento', 'nao_se_aplica', 'sem_valor', 'pendente', 'outra_malha', 'outra_categoria', 'com_referencia', 'slots_medidos', 'slots_com_valor')


def _por_parametro(u, nomes, catalogo, codigos):
    """{nome: contagens na ordem de COLUNAS}. As sete primeiras repartem as linhas `medido` da família."""
    grupos, r, de = {}, {}, np.array([N['medido']] * 10 + [N[VAZIOS[i][0]] if i in VAZIOS else N['medido'] for i in range(10, 40)])
    for nome in nomes:
        fam, _, col = nome.partition('.')
        if fam in DA_BASE:
            grupos.setdefault((fam, *_depende(fam, col, catalogo[nome][0])), []).append(nome)
    for (fam, malha, acao), dele in grupos.items():
        estado = _vale(u, malha, acao)
        bom, herda = np.flatnonzero(estado == N['medido']), np.flatnonzero(np.isin(estado, [N[k] for k in HERDADOS]))
        peso, resto = (np.bincount(u.conteudo[i], minlength=len(u.K) + 1) for i in (bom, herda))
        fixos = [int((estado == N[k]).sum()) for k in ('outra_malha', 'outra_categoria')]
        for nome in dele:
            v = codigos[fam][1][:, codigos[fam][0].index(nome)]
            n = np.bincount(de[v], weights=peso, minlength=len(N)).astype(int)
            tem = v == 1
            slots = np.zeros(len(u.S), bool)
            slots[u.slot[bom[tem[u.conteudo[bom]]]]] = True
            medidos = int(slots.sum())
            slots[u.slot[herda[tem[u.conteudo[herda]]]]] = True
            r[nome] = [*(int(n[N[k]]) for k in COLUNAS[:5]), *fixos, int(resto[tem].sum()), medidos, int(slots.sum())]
    return {k: r[k] for k in nomes if k in r}


# ------------------------------------------------------------------ a página
def _numero(x):
    return None if isinstance(x, float) and not np.isfinite(x) else round(x, 5) if isinstance(x, float) else x


def _cortar(itens):
    return dict(total=len(itens), itens=itens[:MAX_PARTES])


class _Pagina:
    def __init__(self, u, catalogo, nomes, estados, codigos):
        self.u, self.catalogo, self.nomes, self.estados, self.codigos = u, catalogo, nomes, estados, codigos

    def linha(self, i):
        u = self.u
        s, c = u.S[u.slot[i]], u.C[u.clipe[i]] if u.clipe[i] >= 0 else None
        ident = f"{s['ch']}/{s['skin']}"
        r = dict(id=ident, nome=s['nome'], chroma=bool(s['chroma']), clipe=c and c[1], grafo=s['grafo'], esqueleto=dict(skl=s['skl'], rig=u.rig[u.slot[i]]), malha=s['skn'])
        if c is None:
            r['motivo'] = 'slot sem grafo de animação' if not s['grafo'] else 'grafo sem clipe no catálogo'
        else:
            r.update(tipo=c[2], categoria=c[3], anm=c[4], conteudo=c[5], ritmo=int(u.ritmo[i]) / 1000 if c[4] else None, trilha=c[7], mascara=c[8], composicao=('aditivo', 'mascarado', 'inteiro', None)[u.composicao[i]])
            if c[4] is None:
                x = u.db.execute('SELECT filhos FROM clipes WHERE grafo=? AND clipe=?', (c[0], c[1])).fetchone()
                r['filhos'] = json.loads(x[0] or '[]')
            else:
                r['chave'] = dict(conteudo=c[5], rig=u.rig[u.slot[i]], malha=s['skn'], ritmo=int(u.ritmo[i]))
            alvo = f'{ident} --clipe {shlex.quote(c[1])}'
            r['consulta'] = dict(deformacao=f'./f acervo deformacao {alvo} --parametro NOME', ossos=f'./f acervo consultar {alvo} --dominios movimento')      # NOME: qualquer um da família deformacao
        fams = dict.fromkeys(n.partition('.')[0] for n in self.nomes)
        r['familias'] = {f: self._familia(f, i, c) for f in fams}
        abertas = {f: self._abrir(f, i, c) for f in fams}
        r['leituras'] = {n: self._leitura(n, i, r['familias'], abertas) for n in self.nomes}
        return r

    def _familia(self, fam, i, c):
        u, nome = self.u, list(ESTADOS)[self.estados[fam][i]]
        r = dict(estado=nome)
        s = u.S[u.slot[i]]
        if nome == 'nao_se_aplica':
            r['motivo'] = f'clipe {c[2]}: escolhe ou encadeia os filhos e não tem ANM próprio'
        elif nome == 'ausente':
            r['motivo'] = 'slot sem clipe' if c is None else 'ANM fora do catálogo' if c[5] is None else 'slot sem malha ou esqueleto' if not s['tem_malha'] or not s['skl'] else 'esqueleto fora dos WADs lidos'
        elif fam in DA_ANALISE:
            atual, q = u.def_slots.get(int(u.slot[i]), (None, None))
            x = u.def_usos.get(q, {}).get(c[1])
            r['motivo'] = {'pendente': 'slot ainda não analisado' if atual is None else 'clipe fora da análise gravada do slot', 'falha': x and x[2]}.get(nome) or ESTADOS[nome]
        elif nome not in ('medido', 'analisado'):
            r['motivo'] = ESTADOS[nome]
        if fam in DA_BASE and u.conteudo[i] >= 0 and (m := u.M[u.conteudo[i]]):
            r['medido_em'] = dict(id=f'{m[0]}/{m[1]}', skl=m[2], rig=u.rigs.get((u.wads.get(m[0], m[0]), m[2])), malha=m[7], fps=m[3], categoria=m[4], quadros=m[6])
        return r

    def _abrir(self, fam, i, c):
        """O registro da família para a linha, já descompactado, ou None"""
        u = self.u
        if c is None or c[5] is None:
            return None
        from .. import acervo_movimento as am
        if fam in DA_BASE:
            return [dict(x) for x in u.db.execute(f'SELECT * FROM {fam} WHERE conteudo=?' + ' ORDER BY cadeia' * (fam == 'cadeias'), (c[5],))]
        if self.estados[fam][i] != N['analisado']:
            return None
        if fam == 'pecas':
            m = u.db.execute('SELECT dados FROM idx.mov_medidas WHERE conteudo=? AND rig=? AND ritmo=?', (c[5], u.rig[u.slot[i]], int(u.ritmo[i]))).fetchone()
            p = u.db.execute('SELECT dados FROM idx.mov_pecas WHERE rig=? AND versao=?', (u.rig[u.slot[i]], am.VERSAO)).fetchone()
            A, P = am._matriz(m), am._abrir_pacote(p['dados'])['pecas'] if p else []
            return [dict(peca=P[k]['nome'] if len(P) == len(A) else f'peça {k}, sem nome no índice', estado=am.ESTADOS[int(v[0])], **{x: _numero(float(z)) for x, z in zip(am.COLUNAS[1:], v[1:])}) for k, v in enumerate(A)]
        from .. import acervo_deformacao as ad
        n = u.def_usos[u.def_slots[int(u.slot[i])][1]][c[1]][1]
        if fam == 'superficie':
            x = u.db.execute('SELECT chave, resumo FROM idx.def_analises WHERE n=?', (n,)).fetchone()
            return dict(chave=x['chave'], regioes=am._abrir_pacote(x['resumo'])['regioes'])
        x = dict(u.db.execute('SELECT a.*, t.dados identidade FROM idx.def_analises a JOIN idx.def_alvos t ON t.n=a.alvos WHERE a.n=?', (n,)).fetchone())
        alvos = am._abrir_pacote(x['identidade'])
        F = ad._Filtro(existentes={y[3] for y in alvos})
        return ad._ler(x, x['chave'], 0, alvos, am._abrir_pacote(x['resumo']), x['sinais'], x['dados'], F), F

    def _gravado(self, col, A, F, inteiro):
        """O que a análise gravada diz do parâmetro. Lista vazia só vira sem_evento quando todos os tipos pedidos foram lidos."""
        from .. import acervo_deformacao as ad
        par = ad._parametro(col)
        x = ad._do_clipe(par, A, F, inteiro, 3, 0)
        if 'grupos' not in x:
            return dict(estado='sem_valor', motivo=x['motivo'])
        G = {k: dict(total=g['total'], maiores=g['valores'], **{y: g['estatistica'][y] for y in ('minimo', 'p50', 'maximo') if y in g['estatistica']}) for k, g in x['grupos'].items()}
        nao = {} if par[0] == 'braco' else {k: m for k, m in ad._nao_lidos(A, F, set(G)).items() if k == par[1] or par[1] is None and (k in ad.PELE or par[2] not in ad.SO_PELE)}
        if any(g['total'] for g in G.values()):
            r = dict(estado='medido', valor=G)
        elif nao or not G:
            r = dict(estado='sem_valor', motivo='nenhuma ocorrência no que foi lido, mas parte do pedido não foi lida')
        else:
            r = dict(estado='sem_evento', motivo='lido, sem ocorrência acima do limiar do medidor')
        return r | (dict(nao_lidos=nao) if nao else {})

    def _leitura(self, nome, i, familias, abertas):
        fam, _, col = nome.partition('.')
        u, dados = self.u, abertas[fam]
        if fam == 'superficie':
            if dados is None:
                return dict(estado=familias[fam]['estado'])                 # o motivo está em `familias`; o comando, em `consulta` da linha
            com = sorted((dict(regiao=x['regiao'], lado=x['lado'], valor=x[col]) for x in dados['regioes'] if x.get(col) is not None), key=lambda x: -abs(x['valor']))
            if not com:
                return dict(estado='sem_valor', motivo='nenhuma região trouxe este número: escondida, sem pele ou sem ocorrência', analise=dados['chave'])
            if abs(com[0]['valor']) < ZERO:
                return dict(estado='sem_evento', motivo='pele medida, sem sair do repouso', regioes=len(com), analise=dados['chave'])
            return dict(estado='medido', valor=_cortar(com), analise=dados['chave'])
        if fam == 'deformacao':
            r = self._gravado(col, *dados, u.def_usos[u.def_slots[int(u.slot[i])][1]][u.C[u.clipe[i]][1]][3] == 'inteiro') if dados else {k: v for k, v in familias[fam].items() if k in ('estado', 'motivo')}
            if u.clipe[i] >= 0 and r['estado'] != 'ausente':            # composto também: a consulta desce aos filhos
                r['consulta'] = f"./f acervo deformacao {u.S[u.slot[i]]['ch']}/{u.S[u.slot[i]]['skin']} --clipe {shlex.quote(u.C[u.clipe[i]][1])}" + f' --parametro {shlex.quote(col)}'
            return r | (dict(analise=dados[0]['chave']) if dados else {})
        if fam == 'pecas':
            if dados is None:
                return dict(estado=familias[fam]['estado'])
            com = sorted((dict(peca=x['peca'], valor=x[col]) for x in dados if x[col] is not None), key=lambda x: -abs(x['valor']))
            r = dict(estado='medido', valor=_cortar(com)) if com else dict(estado='sem_valor', motivo='nenhuma peça tem este número neste clipe: em `pecas`, o estado de cada uma')
            return r | dict(pecas=dict(Counter(x['estado'] for x in dados)))
        estado = list(ESTADOS)[int(_vale(u, *_depende(fam, col, self.catalogo[nome][0]))[i])]
        if estado not in ('medido', *HERDADOS):
            return dict(estado=estado)
        nomes, V = self.codigos[fam]
        codigo = int(V[u.conteudo[i], nomes.index(nome)])
        valor = None if codigo != 1 else _cortar([dict(cadeia=x['cadeia'], tipo=x['tipo'], valor=x[col]) for x in dados if x[col] is not None]) if fam == 'cadeias' else dados[0][col]
        if estado == 'medido':
            return dict(estado='medido', valor=valor) if codigo == 1 else dict(zip(('estado', 'motivo'), VAZIOS[codigo]))
        return dict(estado=estado, referencia=valor) if codigo == 1 else dict(estado=estado, referencia=None, na_origem=dict(zip(('estado', 'motivo'), VAZIOS[codigo])))


def mapa(db, slots, *, parametro=None, limite=10, pular=0):
    """O que já se sabe de cada skin e clipe, e o que falta. db: sessão de `catalogo_integral`. slots: linhas de `skins`.

    Sem `parametro`: a cobertura de todos e, na página, os principais. Com ele, só os escolhidos (nomes aceitos no alto do arquivo).
    -> dict JSON:
      universo    denominadores exatos: slots, linhas (uma por clipe do grafo de cada slot, mais uma por slot sem clipe), clipes sem ANM próprio, conteúdos distintos, composição
      familias    por família, linhas e slots em cada estado. As duas contas somam o denominador
      parametros  {nome: [contagens na ordem de `colunas`]} do que vem da base. `iguais_a_familia`: em pecas, superficie e deformacao cada nome tem a contagem da família, porque separar mais pediria abrir cada análise
      linhas      a página, na ordem personagem, skin, clipe. Cada leitura traz estado e valor; medida em outras condições vem em `referencia`, que não é o número deste slot. Em deformacao, `consulta` mede na hora, sem gravar
      nomes, verbetes, estados, fontes, faltas, fora_do_mapa, limites"""
    if limite < 0 or pular < 0:
        raise ValueError('limite e pular não podem ser negativos')
    if not slots:
        raise ValueError('nenhum slot para mapear')
    catalogo, faltas = _catalogo(db)
    nomes = _escolher(catalogo, parametro) if parametro else list(catalogo)
    mostrar = nomes if parametro else [n for n in PRINCIPAIS if n in catalogo]
    fams = list(dict.fromkeys(n.partition('.')[0] for n in nomes))
    u = _Universo(db, slots)
    analise = u.deformacao() if set(fams) & set(DA_ANALISE) else None
    estados = {f: u.estado_base if f in DA_BASE else analise if f in DA_ANALISE else u.pecas() for f in fams}
    codigos = {}
    for f in fams:
        if f in DA_BASE:
            dele = [n for n in nomes if n.startswith(f + '.')]
            codigos[f] = dele, _codigos_da_base(db, f, [n.partition('.')[2] for n in dele], u.K)
    total, fim = len(u.slot), pular + min(limite, MAX_LINHAS)
    pagina = _Pagina(u, catalogo, mostrar, estados, codigos)
    sem_clipe = [u.S[i] for i in u.slot[u.clipe < 0]]
    r = dict(
        universo=dict(slots=len(u.S), slots_com_clipe=len(u.S) - len(sem_clipe), slots_sem_grafo=sum(not s['grafo'] for s in sem_clipe), slots_com_grafo_vazio=sum(bool(s['grafo']) for s in sem_clipe), slots_sem_malha=sum(not s['tem_malha'] for s in u.S),
                      slots_sem_esqueleto_lido=sum(x is None for x in u.rig), linhas=total, usos=int((u.clipe >= 0).sum()), usos_com_anm=int(u.tem_anm.sum()), usos_sem_anm_proprio=int(((u.clipe >= 0) & ~u.tem_anm).sum()), conteudos=len(u.K),
                      composicao=dict(zip(('aditivo', 'mascarado', 'inteiro'), map(int, np.bincount(u.composicao, minlength=4))))),
        familias={f: dict(natureza=NATUREZA[f], fonte=FONTES[f], parametros=sum(n.startswith(f + '.') for n in nomes), **_partes(u, estados[f])) for f in fams},
        colunas=list(COLUNAS), parametros=_por_parametro(u, nomes, catalogo, codigos), iguais_a_familia={f: [n for n in nomes if n.startswith(f + '.')] for f in fams if f not in DA_BASE},
        pagina=dict(total=total, pular=pular, mostradas=max(0, min(fim, total) - pular), proxima=fim if limite and fim < total else None), linhas=[pagina.linha(i) for i in range(pular, min(fim, total))],
        verbetes={n: dict(zip(('unidade', 'e', 'natureza'), catalogo[n])) for n in mostrar}, estados=ESTADOS, fontes={k: v for k, v in FONTES.items() if k in fams or k not in NATUREZA}, fora_do_mapa=FORA, faltas=faltas, limites=LIMITES)
    if parametro:
        r['parametro'] = parametro
    else:
        r['nomes'] = {f: [n.partition('.')[2] for n in catalogo if n.startswith(f + '.')] for f in NATUREZA} | dict(temas=[*TEMAS, *POR_NATUREZA])
    return r
