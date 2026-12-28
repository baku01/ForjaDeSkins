"""Deformação de uma ação de um projeto, contra o original, a última aprovada e, se pedido, outro projeto: `diagnosticar('zed_simbionte_ensaio', 'E', prancha='x.png')`.

A ação sai do grafo: E é `Spell3`, com as folhas, os clipes de passagem e as variantes de mesmo prefixo, em cada modelo que a tem. Também vale um clipe ('run', 'sombra:Spell3').
O catálogo é consultado antes. Sem registro provado sobram as medidas deste projeto, e toda comparação fica inconclusiva.
Lê a exportação e o original, sem construir nem alterar o projeto. Só grava a prancha, no caminho pedido; recuperar uma aprovação antiga abre o pacote dela em `.cache`. É medida: não aprova, e diferença não é defeito.
Clipe em camada não é pose inteira: trilha, modo, máscara e pai dizem o que ele é. O `Turn` aditivo sem máscara é medido sobre `Run_Base`, por hipótese; sem base provada sobra a amplitude local do arquivo.
"""
import re
import unicodedata
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from .. import catalogo_comparacao, estado, formatos as fm, grafo, integral, linha_vfx
from ..assinaturas import digest
from ..esqueleto import Esqueleto, deformar
from ..malha import Malha
from ..projeto import ProjetoExportado, abrir_fantome
from ..virada import _vezes
from . import bracos

ACOES = dict(Q='Spell1', W='Spell2', E='Spell3', R='Spell4')
PELE = ('extensao', 'compressao')
PASSAGEM = 'TransitionClipBlendData'
VIRA = {fm.H(n): n for n in ('TurnAngleParametricUpdater', 'TotalTurnAngleParametricUpdater')}
BRACO = ('braco', 'antebraco', 'mao')
PISO = dict(movimento=.005, pele=.005, cor=1., distribuicao=.02, area=.001)      # abaixo disto é arredondamento: comprimentos de braço, razão, 0 a 255, fração, fração
ANIMA = re.compile(r'scroll|speed|rate|wobble|pulse', re.I)              # parâmetro de shader que muda a textura com o tempo
LIMITES = [
    'só o arquivo: mistura entre clipes, física, velocidade do lance, material e efeito solto por código são do jogo',
    'saídas e entradas são medidas como clipes; o trecho misturado entre dois clipes não foi simulado',
    'comparação por região e lado, cada malha contra o próprio repouso: diferença não é defeito, e existir no original não é aceite',
    'braços: hipótese descreve o movimento visto no arquivo, não a intenção; o controle congela o braço no primeiro quadro em que ele existe, preso ao osso do tronco que o leva',
    'camada: só o Turn aditivo sem máscara é composto, sobre Run_Base em fase zero. O jogo pode começá-lo em qualquer fase da corrida e misturar curvas vizinhas',
    'intervenção: mostra quanto a face muda se UM osso ficar na rotação de repouso naquele quadro. É sensibilidade desta pose, não prova da causa artística',
]


def _json(x):
    if isinstance(x, dict):
        return {str(k): _json(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set, np.ndarray)):
        return [_json(v) for v in x]
    if isinstance(x, np.generic):
        x = x.item()
    return (float(f'{x:.6g}') if np.isfinite(x) else None) if isinstance(x, float) else str(x) if isinstance(x, Path) else x


def _simples(x):
    return unicodedata.normalize('NFKD', str(x or '')).encode('ascii', 'ignore').decode().lower()


def _nomes(*alvos):
    """{hash: nome} do que o dicionário local conhece."""
    from ..inspecao import nomes_bin
    try:
        return nomes_bin(*alvos)
    except (OSError, SystemExit):
        return {}


# ------------------------------------------------------------------ uma versão aberta
class _Versao:
    """Original, exportação, aprovada ou outro projeto. Guarda o hash de cada arquivo que abriu."""

    def __init__(self, proj, rotulo, original=False):
        self.proj, self.rotulo, self.original = proj, rotulo, original
        self.arquivos, self.prontos, self.texturas, self.soltos = {}, {}, {}, {}

    def le(self, rel):
        rel = rel.lower()
        f = (self.proj.orig if self.original else self.proj.novo)(rel)
        if rel not in self.arquivos:
            self.arquivos[rel] = dict(sha256=digest(f).hex()[:16], origem='original' if f.is_relative_to(self.proj.original) else 'exportado')
        return f

    def textura(self, rel):
        """uint8 (h, w, canais) ou None se o arquivo não está no projeto."""
        if rel not in self.texturas:
            try:
                self.texturas[rel] = fm.ler_tex(self.le(rel)) if rel else None
            except (OSError, ValueError):
                self.texturas[rel] = None
        return self.texturas[rel]

    def modelo(self, nome):
        if nome not in self.prontos:
            p, cfg = self.proj, self.proj.modelos()[nome]
            E = Esqueleto(self.le(p.rel(nome, 'skl')))
            m = Malha(self.le(p.rel(nome, 'skn')), E)
            onde = {k: v.lower() for k, v in grafo.caminhos(p).items()}
            onde.update((fm.hash_caminho(r.lower()), r.lower()) for r in p.anims(nome).values())
            if not self.original:
                onde.update((int(f.stem, 16), f.name) for f in p.pacote.glob('*.anm') if re.fullmatch('[0-9a-f]{16}', f.stem))
            x = self.prontos[nome] = SimpleNamespace(nome=nome, E=E, m=m, onde=onde, mapa={}, mistura=[], trilhas={}, mascaras={}, acima={}, pais={}, nomes={}, sup=None, feitos={}, pinturas={}, efeitos=None)
            x.fichas, x.extras, escondidas = _materiais(self, nome, m, onde)
            if escondidas is None:
                escondidas = {s.strip().lower() for s in cfg.get('ocultar', [])}
            x.base = np.array([n.lower() not in escondidas for n in m.nomes])
            if cfg.get('bin_anim'):
                b = fm.ler_bin(self.le(p.rel(nome, 'bin_anim')))
                e = next((e for e in b.entradas if fm.valor(e, 'mClipDataMap')), None)
                if e is not None:
                    x.mapa, x.mistura = dict(fm.valor(e, 'mClipDataMap')), fm.valor(e, 'mBlendDataTable') or []
                    x.trilhas, x.mascaras = (dict(fm.valor(e, y) or []) for y in ('mTrackDataMap', 'mMaskDataMap'))
                    x.acima = _acima(x.mapa)
                    x.pais = grafo.eventos_dos_pais(p, nome, self.original)
                    x.nomes = {k: n for k, n in _nomes(*x.mapa, *x.trilhas, *x.mascaras).items() if '/' not in n}      # caminho aqui é colisão de hash, não nome de clipe
        return self.prontos[nome]

    def efeitos(self, x):
        """Os efeitos do modelo pelos BIN desta versão, ou o motivo de não dar."""
        if x.efeitos is None:
            p, rel = self.proj, self.proj.rel(x.nome, 'bin') if 'bin' in self.proj.modelos()[x.nome] else None
            def le(r):
                try:
                    return self.le(r).read_bytes()
                except OSError:
                    return None
            try:
                x.efeitos = linha_vfx.dos_arquivos(le, rel, self.le(p.rel(x.nome, 'skl')).read_bytes(), p.orig(rel).read_bytes() if p.orig(rel).exists() else None) if rel else 'o modelo não declara o BIN da skin'
            except (ValueError, KeyError, OSError, StopIteration) as e:
                x.efeitos = f'efeitos não lidos: {type(e).__name__}: {str(e)[:160]}'
        return x.efeitos

    def arquivo(self, rel):
        """De onde sai uma textura ou malha de efeito. Fora do projeto é da Riot e não foi aberta aqui."""
        if rel not in self.soltos:
            f = (self.proj.orig if self.original else self.proj.novo)(rel)
            self.soltos[rel] = dict(origem='original' if f.is_relative_to(self.proj.original) else 'exportado', sha256=digest(f).hex()[:16]) if f.is_file() else dict(origem='fora do projeto')
        return self.soltos[rel]

    def superficie(self, x):
        from .superficie import preparar
        x.sup = x.sup or preparar(x.E, x.m, x.fichas)
        return x.sup


def _materiais(v, nome, m, onde):
    """O que o BIN da skin manda desenhar em cada submalha. -> ({submalha: dict(material, textura, tamanho)}, {submalha: o que se move no shader}, submalhas escondidas no início)"""
    p = v.proj
    try:
        b = fm.ler_bin(v.le(p.rel(nome, 'bin')))
    except (KeyError, OSError):
        b = None
    s = next((c for e in b.entradas if (c := fm.campo(e, 'skinMeshProperties')) is not None), None) if b else None
    texto = lambda t: onde.get(t, f'{t:016x}') if isinstance(t, int) else t.lower() if t else None
    if s is None:                                                      # sem BIN sobra o que o skin.toml diz
        tx = p.modelos()[nome].get('texturas') or {}
        r = {n: dict(material=None, textura=texto(tx.get(n, tx.get('*')))) for n in m.nomes}
        extras, escondidas = {n: dict(origem='skin.toml, sem material') for n in m.nomes}, None
    else:
        mats = {e.hash: e for e in b.entradas if e.classe == fm.H('StaticMaterialDef')}
        troca = {str(fm.valor(o, 'submesh') or '').lower(): o for o in fm.valor(s, 'materialOverride') or []}
        padrao, nomes, r, extras = (fm.valor(s, 'Material'), fm.valor(s, 'texture')), _nomes(*mats), {}, {}
        for n in m.nomes:
            o = troca.get(n.lower())
            k, t = (fm.valor(o, 'Material'), fm.valor(o, 'texture')) if o is not None else padrao
            e, origem, move = mats.get(k), 'textura do BIN', {}
            if e is not None:
                S = {str(fm.valor(q, 'TextureName') or ''): fm.valor(q, 'texturePath') for q in fm.valor(e, 'samplerValues') or []}
                if d := next((c for c in S if 'diffuse' in c.lower()), None):
                    t, origem = S[d], f'amostrador {d} do material'
                move = {str(fm.valor(q, 'name')): list(fm.valor(q, 'value')) for q in fm.valor(e, 'paramValues') or [] if ANIMA.search(str(fm.valor(q, 'name'))) and any(fm.valor(q, 'value') or [])}
                if fm.campo(e, 'dynamicMaterial') is not None:
                    move['dynamicMaterial'] = 'parâmetro comandado pelo jogo'
            elif k:
                origem += ', material de outro arquivo não lido'
            r[n] = dict(material=nomes.get(k, f'{k:08x}') if isinstance(k, int) and k else k or None, textura=texto(t or padrao[1]))
            extras[n] = dict(origem=origem, **(dict(muda_no_tempo=move) if move else {}))
        escondidas = {x.lower() for x in re.split(r'[,\s]+', fm.valor(s, 'initialSubmeshToHide') or '') if x}
    for x in r.values():
        t = v.textura(x['textura'])
        x['tamanho'] = None if t is None else (t.shape[1], t.shape[0])
    return r, extras, escondidas


# ------------------------------------------------------------------ a ação no grafo
def _chama(x, k):
    return x.nomes.get(k, f'{k:08x}') if isinstance(k, int) else k


def _folhas(x, k):
    """Chaves dos clipes atômicos que k pode tocar."""
    dono = {id(c): q for q, c in x.mapa.items()}
    return list(dict.fromkeys(dono[id(c)] for c in grafo.folhas(x.mapa, k)))


def _trocas(x, grupo):
    """Tabela de misturas de um grupo de clipes. -> [(sentido, vizinho, clipe de passagem ou None, segundos ou None)]"""
    r = {}
    for q, y in x.mistura:
        a, b = q >> 32, q & 0xffffffff
        via = fm.valor(y, 'mClipName') if y.classe == fm.H(PASSAGEM) else None
        for sentido, dentro, fora in (('saida', a, b), ('entrada', b, a)):
            if dentro in grupo and fora not in grupo:
                r[sentido, fora, via] = None if via else float(fm.valor(y, 'mTime') or 0.)
    return [(*k, s) for k, s in r.items()]


def _acao(v, nome, acao):
    """-> ([(chave, papel)], misturas) da ação no modelo, ou None se ele não a tem."""
    x, curto = v.modelo(nome), acao.rpartition(':')[2]
    tecla = ACOES.get(curto.upper())
    alvo = (tecla or curto).lower()
    raizes = [k for k in x.mapa if _chama(x, k).lower() == alvo] or [k for k in (fm.H(alvo),) if k in x.mapa]
    if re.fullmatch('[a-f0-9]{16}', alvo):
        raizes = [k for k, c in x.mapa.items() if grafo.arquivo_do(c) == int(alvo, 16) or
                  (_arquivo(x, c) and fm.hash_caminho(_arquivo(x, c)) == int(alvo, 16))]
        if not raizes:
            return None
    if not raizes and not tecla:
        try:
            rel = v.proj.anims(nome)[v.proj.nome_anim(curto, nome)].lower()
        except SystemExit:
            rel = None
        raizes = [k for k, c in x.mapa.items() if rel and _arquivo(x, c) == rel]
        if rel and not raizes:
            return [(rel, 'arquivo sem clipe no grafo')], []
    papel = {}
    for k in raizes:
        for f in _folhas(x, k):
            papel.setdefault(f, 'acao')
    if not papel:
        return None
    trocas = _trocas(x, {*raizes, *papel})
    if tecla:
        for sentido, _, via, _ in trocas:
            for f in _folhas(x, via) if via else ():
                papel.setdefault(f, sentido)
        for k in x.mapa:
            if _chama(x, k).lower().startswith(alvo + '_'):
                for f in _folhas(x, k):
                    papel.setdefault(f, 'mesmo prefixo no nome')
    return list(papel.items()), trocas


def _arquivo(x, c):
    a = grafo.arquivo_do(c)
    return x.onde.get(a) if isinstance(a, int) else a.lower() if a else None


def _eventos(x, k):
    """Eventos declarados no clipe e nos pais dele, em ordem. É o que o arquivo diz; o que o jogo solta por código não está aqui."""
    subs, ossos, r = {fm.H(n): n for n in x.m.nomes}, {fm.H(n): n for n in x.E.nomes}, []
    tipos = {fm.H(n + 'EventData'): n for n in ('SubmeshVisibility', 'Particle', 'Sound', 'ConformToPath', 'JointSnap', 'IdleParticlesVisibility', 'FaceTarget', 'StopAnimation', 'LockRootOrientation')}
    for herdado, L in ((False, fm.valor(x.mapa[k], 'mEventDataMap') or []), (True, x.pais.get(k) or [])):
        for _, e in L:
            d = dict(tipo=tipos.get(e.classe) or f'{e.classe:08x}', quadro=float(fm.valor(e, 'mStartFrame') or 0), fim=fm.valor(e, 'mEndFrame'), herdado=herdado)
            if d['tipo'] == 'SubmeshVisibility':
                d.update({a: [subs[h] for h in fm.valor(e, c) or [] if h in subs] for a, c in (('mostra', 'mShowSubmeshList'), ('esconde', 'mHideSubmeshList'))})
            if d['tipo'] == 'Particle':
                d.update(efeito=_chama(x, fm.valor(e, 'mEffectKey')), ossos=[_chama(SimpleNamespace(nomes=ossos), fm.valor(p, 'mBoneName')) for p in fm.valor(e, 'mParticleEventDataPairList') or []])
            r.append(d)
    return sorted(r, key=lambda d: d['quadro'])


def _visivel(x, eventos, n, base=None):
    """(quadros, submalhas), com a regra de `grafo.visibilidade`, mas por clipe do grafo: dois clipes podem tocar o mesmo arquivo com eventos diferentes. base: o que a camada de baixo já mostra."""
    r = np.tile(x.base, (n, 1)) if base is None else base.copy()
    for q in range(n):
        for e in eventos:
            if e['tipo'] == 'SubmeshVisibility' and e['quadro'] <= q and (e['fim'] is None or e['fim'] < 0 or q <= e['fim']):
                for campo, valor in (('mostra', True), ('esconde', False)):
                    r[q, [x.m.nomes.index(s) for s in e[campo]]] = valor
    return r


def _acima(mapa):
    """{clipe: [dict(pai, valor, motor)]}: quem o chama direto e, no paramétrico, com que valor."""
    r = {}
    for k, c in mapa.items():
        motor = fm.campo(c, 'Updater')
        pares = {fm.valor(y, 'mClipName'): float(fm.valor(y, 'mValue') or 0) for y in fm.valor(c, 'mParametricPairDataList') or []}
        for f in fm.percorrer(c):
            if isinstance(f, fm.nu.Campo) and f.hash in grafo._FILHOS:
                for y in f.dado if isinstance(f.dado, list) else [f.dado]:
                    if y in mapa and not any(z['pai'] == k for z in r.get(y, ())):
                        r.setdefault(y, []).append(dict(pai=k, valor=pares.get(y), motor=motor and motor.classe))
    return r


def _linhagem(x, k):
    """Todos os que chamam o clipe, do mais próximo ao mais distante: entre o `Turn` e o arquivo pode haver um seletor."""
    r, vistos, nivel = [], {k}, [k]
    while nivel:
        pais = [y for q in nivel for y in x.acima.get(q, ())]
        r += [y for y in pais if y['pai'] not in vistos]
        nivel = list(dict.fromkeys(y['pai'] for y in pais if y['pai'] not in vistos))
        vistos.update(nivel)
    return r


def _herda(x, k, campo):
    """Valor do campo no clipe ou, sem ele, no ascendente mais próximo que o declara. -> (valores, de quem)"""
    nivel, vistos = [k], set()
    while nivel:
        if achou := {y for q in nivel if (y := fm.valor(x.mapa[q], campo))}:
            return achou, 'clipe' if nivel == [k] else 'pai'
        vistos.update(nivel)
        nivel = [y['pai'] for q in nivel for y in x.acima.get(q, ()) if y['pai'] not in vistos]
    return set(), None


def _camada(x, k, T, S):
    """O que o grafo e o arquivo dizem da camada em que o clipe toca. estado: 'inteiro', 'turn' (falta compor) ou 'inconclusiva'."""
    if k not in x.mapa:
        return dict(estado='inteiro', fonte='arquivo sem clipe no grafo: camada desconhecida, lido como pose inteira')
    (trilhas, de_t), (mascaras, de_m) = (_herda(x, k, y) for y in ('mTrackDataName', 'mMaskDataName'))
    modos = {int(fm.valor(x.trilhas[y], 'mBlendMode') or 0) if y in x.trilhas else None for y in trilhas} or {0}
    pais = _linhagem(x, k)
    acima = {int(fm.valor(x.trilhas[y], 'mBlendMode') or 0) for p in pais if (y := fm.valor(x.mapa[p['pai']], 'mTrackDataName')) in x.trilhas}
    peso = {y: np.array(fm.valor(x.mascaras[y], 'mWeightList') or [], float) if y in x.mascaras else np.zeros(0) for y in mascaras}
    parcial = {y: w for y, w in peso.items() if len(w) < len(x.E) or w[:len(x.E)].min(initial=1) < .999}
    longos = np.linalg.norm(x.E.sk.locais()[0], axis=-1) > 1                          # unidades do jogo: o corte de `acervo_movimento._pose`
    zerados = float((np.linalg.norm(T[0, longos], axis=-1) < 1e-3).mean()) if longos.sum() >= 5 else 0.
    r = dict(trilha=[_chama(x, y) for y in trilhas], trilha_vem_de=de_t, modo=sorted(modos, key=str), prioridade=[fm.valor(x.trilhas[y], 'mPriority') or 0 for y in trilhas if y in x.trilhas],
             peso_da_trilha=[1. if (w := fm.valor(x.trilhas[y], 'mBlendWeight')) is None else float(w) for y in trilhas if y in x.trilhas],
             mascara=[dict(nome=_chama(x, y), ossos=int((w > 0).sum()), de=len(w), parcial=y in parcial) for y, w in peso.items()], mascara_vem_de=de_m,
             pais=[dict(clipe=_chama(x, p['pai']), valor=p['valor'], motor=VIRA.get(p['motor'], p['motor'] and f'{p["motor"]:08x}')) for p in pais],
             arquivo='diferença' if zerados > .8 else 'pose inteira', translacoes_nulas=zerados)
    def nao(motivo):
        return r | dict(estado='inconclusiva', motivo=motivo)
    if len(modos) > 1 or None in modos:
        return nao('trilha ausente do grafo ou pais em trilhas de modos diferentes')
    modo = next(iter(modos))
    if acima - {modo}:
        return nao(f'o clipe está em trilha de modo {modo} e o pai em modo {sorted(acima - {modo})}')
    if parcial:
        return nao('máscara parcial: o resto do corpo vem de outra camada, que o arquivo não diz qual é')
    if modo == 0:
        return nao('o arquivo guarda diferença, mas a trilha não é aditiva') if zerados > .8 else r | dict(estado='inteiro')
    if modo != 2:
        return nao(f'trilha de modo {modo}: a conta do motor não está provada')
    if not any(p['motor'] in VIRA for p in pais):
        return nao('aditivo sem base: o grafo não diz sobre que clipe ele soma')
    if np.abs(T).max() > 1e-3 or np.abs(S - 1).max() > 1e-3:
        return nao('Turn com translação ou escala: a soma delas não está provada')
    if any(abs(w - 1) > 1e-3 for w in r['peso_da_trilha']):
        return nao('trilha com peso diferente de 1')
    return r | dict(estado='turn')


def _corrida(v, nome, fps, quadros):
    """O clipe de corrida em que o Turn de `quadros` se soma. -> (clipe, None) ou (None, por que não)"""
    x = v.modelo(nome)
    k = fm.H('Run_Base')
    if k not in x.mapa or grafo.arquivo_do(x.mapa[k]) is None:
        L = _folhas(x, fm.H('Run')) if fm.H('Run') in x.mapa else []
        if len(L) != 1:
            return None, 'sem Run_Base, e Run não aponta um clipe só'
        k = L[0]
    b = _abrir(v, nome, k, 'base', False)
    if b.camada['estado'] != 'inteiro':
        return None, f'{b.nome} também é camada'
    if abs(b.fps - fps) > .01:
        return None, f'{b.nome} toca a {b.fps:g} quadros/s e o Turn a {fps:g}'
    if quadros > len(b.W) and not b.ciclo:
        return None, f'{b.nome} não fecha o ciclo e tem {len(b.W)} quadros, menos que os {quadros} do Turn: emendar criaria um salto'
    return b, None


def _analisar(E, W, fps, **k):
    """`bracos.analisar`, em que um esqueleto que ele não lê vira braço inconclusivo e não derruba a pele."""
    try:
        return bracos.analisar(E, W, fps, **k)
    except (ValueError, KeyError, IndexError, np.linalg.LinAlgError) as e:
        return {l: dict(estado='inconclusivo', motivo=f'{type(e).__name__}: {str(e)[:160]}') for l in bracos.LADOS}


def _locais(x, R, diferenca):
    """Giro bruto do arquivo por osso, em graus: vale para qualquer camada, porque não passa pela cadeia.

    bracos e maiores são variação ao longo do clipe. Num arquivo de diferença, `bracos_da_identidade` diz o maior afastamento de "não mexe": pega o desvio parado, que a variação não vê."""
    a = {i: bracos.amplitude(R[:, i]) or 0. for i in range(len(x.E))}
    ramo = set()
    for b in _analisar(x.E, np.repeat(x.E.bind[None], 2, 0), 30.).values():         # o repouso basta para saber quem é o braço
        if b['estado'] == 'medido':
            sobe = _caminho(x.E, x.E.id(b['papeis']['mao']))
            ramo.update(sobe[:sobe.index(x.E.id(b['portador']))])
    return dict(unidade='graus', bracos={x.E.nomes[i]: a[i] for i in sorted(ramo)}, maiores={x.E.nomes[i]: a[i] for i in sorted(a, key=a.get, reverse=True)[:8] if a[i] > 0},
                **(dict(bracos_da_identidade={x.E.nomes[i]: float(np.degrees(2 * np.arctan2(np.linalg.norm(R[:, i, :3], axis=-1), np.abs(R[:, i, 3]))).max()) for i in sorted(ramo)}) if diferenca else {}))


def _abrir(v, nome, k, papel, uma_vez):
    """Um clipe pronto para medir. `k`: chave do grafo ou caminho do arquivo. Camada sem base provada volta com W None."""
    x = v.modelo(nome)
    c = x.mapa.get(k) if isinstance(k, int) else None
    rel = _arquivo(x, c) if c is not None else k
    if not rel:
        raise ValueError(f'{_chama(x, k)}: o grafo aponta um arquivo que não está no projeto')
    T, R, S, taxa, _ = fm.ler_anm(v.le(rel), x.E.sk)
    if not len(T):
        raise ValueError(f'{rel}: clipe vazio')
    tique = fm.valor(c, 'mTickDuration') if c is not None else None
    fps = 1 / tique if tique else 30. if x.mapa else float(taxa)
    eventos, camada, base, sozinha = _eventos(x, k) if c is not None else [], _camada(x, k, T, S), None, None
    locais = _locais(x, R, camada.get('arquivo') == 'diferença')
    if camada['estado'] == 'turn':
        b, motivo = _corrida(v, nome, fps, len(R))
        if b is None:
            camada.update(estado='inconclusiva', motivo='Turn sem base: ' + motivo)
        else:
            q, n = np.arange(len(R)), len(b.W)
            q = np.where(q < n, q, (q - n) % (n - 1) + 1)                             # o último quadro da corrida repete o primeiro, como em `virada.provar`
            camada.update(estado='composta', base=b.nome, quadros_da_base=n, conta='local = base x diferença',
                          hipotese=f'o Turn começa no quadro 0 de {b.nome} e soma com peso 1; o motor não promete essa fase')
            T, R, S, base = b.T[q], _vezes(b.R[q], R), b.S[q], b.vis[q]
            sozinha = b.W[q]
    W = None if camada['estado'] == 'inconclusiva' else x.E.fk(T, R, S)
    usados, n = np.unique(x.m.b[x.m.w > 0]), len(T)
    rotulo = _chama(x, k) if c is not None else Path(rel).stem
    if k in x.mapa and k not in x.nomes and (y := next((y for y in _linhagem(x, k) if y['valor'] is not None), None)):
        rotulo = f'{_chama(x, y["pai"])}[{y["valor"]:g}]'
    ciclo = bool(not uma_vez and camada['estado'] == 'inteiro' and n >= 4 and np.abs(W[0, usados, :3, 3] - W[-1, usados, :3, 3]).max() < .02)
    solta = next((e for e in eventos if e['tipo'] == 'Particle'), None)
    return SimpleNamespace(chave=k, modelo=nome, nome=rotulo, papel=papel, arquivo=rel, T=T, R=R, S=S, W=W, fps=fps, ciclo=ciclo, eventos=eventos,
                           fonte_fps='mTickDuration' if tique else '30, padrão do motor sem mTickDuration' if x.mapa else 'arquivo, projeto sem grafo', vis=_visivel(x, eventos, n, base), camada=camada, amplitude_local=locais, sozinha=sozinha,
                           ancora=dict(ms=solta['quadro'] / fps * 1000, origem=f'partícula {solta["efeito"]} declarada no quadro {solta["quadro"]:g}') if solta else None)


def _medir(v, c, detalhe=False):
    """Clipes que tocam o mesmo arquivo do mesmo jeito dividem a conta."""
    from .medir import medir
    x = v.modelo(c.modelo)
    k = c.arquivo, c.camada.get('base'), round(c.fps, 4), c.ciclo, c.vis.tobytes(), str(c.ancora)
    if not detalhe and (*k, True) in x.feitos:                          # a medida com curvas traz tudo da outra
        return x.feitos[*k, True]
    if (*k, detalhe) not in x.feitos:
        x.feitos[*k, detalhe] = medir(x.E, x.m, c.W, c.fps, x.fichas, c.vis, ciclo=c.ciclo, ancora=c.ancora, detalhe=detalhe, analise=v.superficie(x))
    return x.feitos[*k, detalhe]


# ------------------------------------------------------------------ braços: movimento, pele, malha e pintura
def _bracos(v, c, W=None):
    """A análise de `bracos` com as curvas. W: outra pose do mesmo clipe, como a corrida sem o Turn."""
    x = v.modelo(c.modelo)
    k = 'bracos', c.arquivo, c.camada.get('base'), round(c.fps, 4), c.vis.tobytes(), W is None
    if k not in x.feitos:
        x.feitos[k] = _analisar(x.E, c.W if W is None else W, c.fps, m=x.m, vis=c.vis, detalhe=True)
    return x.feitos[k]


def _pintura(v, c, lado):
    """Cor crua da textura na pele do braço que aparece no clipe, pesada pela área do repouso. Não passa por osso: muda só com textura, UV ou malha."""
    x = v.modelo(c.modelo)
    vivas = c.vis.any(0)
    k = lado, vivas.tobytes()
    if k in x.pinturas:
        return x.pinturas[k]
    sup = v.superficie(x)
    sub = sup.origem['submalha']
    f = np.flatnonzero(np.isin(sup.origem['regiao'], BRACO) & (sup.origem['lado'] == lado) & vivas[sub] & (np.nan_to_num(sup.area) > 0))
    r = dict(faces=len(f), area_m2=float(sup.area[f].sum()), texturas={}, cor=None)
    cor, peso = [], []
    for i in np.unique(sub[f]):
        nome = x.fichas[x.m.nomes[i]]['textura']
        tx, g = v.textura(nome), f[sub[f] == i]
        r['texturas'][x.m.nomes[i]] = v.arquivos[nome]['sha256'] if tx is not None else None
        if tx is None:
            continue
        uv, (h, w) = x.m.uv[sup.F[g]], tx.shape[:2]
        for a in ((1 / 3, 1 / 3, 1 / 3), (2 / 3, 1 / 6, 1 / 6), (1 / 6, 2 / 3, 1 / 6), (1 / 6, 1 / 6, 2 / 3)):       # quatro pontos por face
            q = np.tensordot(uv, a, (1, 0))
            cor.append(tx[np.floor(q[:, 1] * h).astype(int) % h, np.floor(q[:, 0] * w).astype(int) % w, :3].astype(float))
            peso.append(sup.area[g] / 4)
    if cor:
        cor, peso = np.concatenate(cor), np.concatenate(peso)
        peso, luz = peso / peso.sum(), cor @ [.2126, .7152, .0722]
        media = float(peso @ luz)
        r.update(cor=peso @ cor, luminancia=media, contraste=float(np.sqrt(peso @ (luz - media) ** 2)), histograma=np.histogram(luz, 16, (0, 256), weights=peso)[0])
    x.pinturas[k] = r
    return r


def _mao(v, c, lado, W=None):
    """(quadros, 3) da mão no referencial do peito, a partir do ombro do repouso, em comprimentos de braço; nan onde não se vê. None sem braço medido."""
    b, E = _bracos(v, c, W)[lado], v.modelo(c.modelo).E
    if b['estado'] != 'medido':
        return None
    o, cot, mao = (E.id(b['papeis'][k]) for k in ('ombro', 'cotovelo', 'mao'))
    X, z = E.bind[:, :3, 3], b['curvas']
    L = np.linalg.norm(X[cot] - X[o]) + np.linalg.norm(X[mao] - X[cot])
    return np.where((z['visivel'] & z['mao_visivel'])[:, None], (z['trajetorias']['mao']['peito'] - X[o]) / L, np.nan)


def _movimento(A, B, a, b, ritmo_igual):
    """Braço contra braço. pose: quanto a mão está em outro lugar, na média. movimento: o que sobra quando se tira essa média."""
    if a is None or b is None:
        return dict(estado='inconclusiva', motivo=f'atual: {A.get("motivo") or A["estado"]}; outra: {B.get("motivo") or B["estado"]}')
    junto = len(a) == len(b) and ritmo_igual
    if not junto:
        fase = np.linspace(0, 1, 64)
        a, b = (np.stack([np.interp(fase, np.linspace(0, 1, len(y)), y[:, i]) for i in range(3)], 1) for y in (a, b))
    d = a - b
    ok = np.isfinite(d).all(1)
    if not ok.any():
        return dict(estado='inconclusiva', motivo='a mão não aparece nas duas ao mesmo tempo')
    d, media = d[ok], d[ok].mean(0)
    comuns = [n for n in A['juntas'] if n in B['juntas'] and None not in (A['juntas'][n]['amplitude'], B['juntas'][n]['amplitude'])]
    giro = {n: A['juntas'][n]['amplitude'] - B['juntas'][n]['amplitude'] for n in comuns}
    maiores = sorted(giro, key=lambda n: -abs(giro[n]))[:4]
    return dict(estado='comparada', relogio='mesmo quadro' if junto else 'mesma fase', pose=float(np.linalg.norm(media)), movimento=float(np.sqrt(((d - media) ** 2).sum(1).mean())), unidade='comprimentos de braço',
                hipotese=[A['hipotese'], B['hipotese']], arco_mao=[A['arco_mao'], B['arco_mao']], fracao_ativa=[A['fracao_ativa'], B['fracao_ativa']], punho_fixo=[A['punho_fixo'], B['punho_fixo']],
                amplitude_graus={n: [A['juntas'][n]['amplitude'], B['juntas'][n]['amplitude']] for n in maiores})


def _dif_bracos(v, c, w, o):
    """Por lado, o que mudou desta versão para a outra em quatro camadas separadas. Pares são sempre [atual, outra]."""
    P, Q, r = _pares(v, c), _pares(w, o), []
    for lado in bracos.LADOS:
        A, B = _bracos(v, c)[lado], _bracos(w, o)[lado]
        mov = _movimento(A, B, _mao(v, c, lado), _mao(w, o, lado), abs(c.fps - o.fps) < .01)
        pele = {f'{g}_{k}': [P[g, lado][k], Q[g, lado][k]] for g in BRACO for k in ('extensao', 'compressao') if (g, lado) in P and (g, lado) in Q}
        a, b = _pintura(v, c, lado), _pintura(w, o, lado)
        malha = {k: [a[k], b[k]] for k in ('faces', 'area_m2')}
        if a['cor'] is None or b['cor'] is None:
            tinta = dict(estado='inconclusiva', motivo='braço sem textura legível')
        else:
            tinta = dict(estado='comparada', **{k: [a[k], b[k]] for k in ('cor', 'luminancia', 'contraste')}, diferenca_de_cor=float(np.linalg.norm(a['cor'] - b['cor'])),
                         distribuicao=float(np.abs(a['histograma'] - b['histograma']).sum() / 2), mesmos_arquivos=sorted(filter(None, a['texturas'].values())) == sorted(filter(None, b['texturas'].values())))
        muda = dict(movimento=None if mov['estado'] != 'comparada' else max(mov['pose'], mov['movimento']) > PISO['movimento'],
                    pele=any(abs(x - y) > PISO['pele'] for x, y in pele.values()) if pele else None,
                    malha=a['faces'] != b['faces'] or abs(a['area_m2'] - b['area_m2']) > PISO['area'] * max(a['area_m2'], b['area_m2']),
                    pintura=None if tinta['estado'] != 'comparada' else tinta['diferenca_de_cor'] > PISO['cor'] or abs(a['contraste'] - b['contraste']) > PISO['cor'] or tinta['distribuicao'] > PISO['distribuicao'])
        r.append(dict(modelo=c.modelo, clipe=c.nome, lado=lado, mudou=[k for k, y in muda.items() if y], igual=[k for k, y in muda.items() if y is False], inconclusivo=[k for k, y in muda.items() if y is None],
                      movimento=mov, pele=pele, malha=malha, pintura=tinta))
    return r


# ------------------------------------------------------------------ o que cercou a face no pico
def _posar(x, W):
    return deformar(x.m.p, x.m.b, x.m.w, W @ x.E.inv).astype(float)


def _caminho(E, i):
    r = [i]
    while E.pai[r[-1]] >= 0:
        r.append(int(E.pai[r[-1]]))
    return r


def _intervir(v, c, oc):
    """Cópia em memória: um osso por vez fica na rotação local de repouso no quadro do pico, com a cadeia refeita, e a MESMA face é medida de novo."""
    x, face, q = v.modelo(c.modelo), oc['face'], oc['pico']
    E, m, sup, campo = x.E, x.m, v.superficie(x), 's1' if oc['tipo'] == 'extensao' else 's2'
    cantos = sup.F[face]
    usados = [int(i) for i in np.unique(m.b[cantos][m.w[cantos] > 0])]
    P = [_caminho(E, i) for i in usados]
    comum = next((i for i in P[0] if all(i in y for y in P)), None)
    peso = {i: float(m.w[cantos][m.b[cantos] == i].sum() / 3) for i in usados}
    ossos = list(dict.fromkeys(i for y in P for i in (y[:y.index(comum)] if comum is not None else y)))
    ossos = sorted(ossos, key=lambda i: -max((peso[u] for u, y in zip(usados, P) if i in y), default=0))[:10]
    if not ossos:
        return dict(estado='sem_rotacao_relativa', motivo=f'a face segue só {", ".join(E.nomes[i] for i in usados)}: nenhuma rotação local a deforma, procure a escala')
    provas = ossos + ([comum] if comum is not None else [])
    T, R, S = (np.repeat(y[q:q + 1], len(provas) + 1, 0) for y in (c.T, c.R, c.S))
    repouso = E.sk.locais()[1]
    for j, i in enumerate(provas):
        R[j + 1, i] = repouso[i]
    L = []
    for Q in _posar(x, E.fk(T, R, S)):
        d = sup.medir(Q)
        L.append({k: float(d[k][face]) for k in ('s1', 's2', 'area')})
    desvio = lambda d: abs(np.log2(max(d[campo], 1e-3)))
    antes = desvio(L[0])
    corta = [1 - desvio(d) / antes if antes > 1e-9 else 0. for d in L[1:]]
    i = int(np.argmax(corta[:len(ossos)]))
    ficha = lambda j: dict(osso=E.nomes[provas[j]], corta_do_desvio=corta[j], **{f'{k}_depois': n for k, n in L[j + 1].items()})
    return dict(estado='medida', mudanca='rotação local do osso igual à do repouso do SKL, só neste quadro e em memória', face=face, quadro=q, medida=campo, antes=L[0], congelado=ficha(i), peso_na_face=peso.get(provas[i], 0.),
                controle=ficha(len(ossos)) | dict(esperado='perto de zero: ancestral comum gira a face inteira, sem deformar') if comum is not None else None,
                testados={E.nomes[provas[j]]: corta[j] for j in range(len(ossos))},
                leitura=f'congelar {E.nomes[provas[i]]} tira {100 * max(corta[i], 0):.0f}% do desvio desta face, em log2' + ('' if corta[i] >= .5 else '; a maior parte fica: olhe a combinação de ossos, a escala, a translação e os pesos'))


def _cercar(v, c, oc):
    """Legibilidade e intervenção da ocorrência, na face e no quadro do pico."""
    from .prancha import afetadas, legibilidade
    x = v.modelo(c.modelo)
    sup, P = v.superficie(x), _posar(x, c.W[oc['pico']])
    sub = np.repeat(np.arange(len(x.m.F)), [len(f) for f in x.m.F])
    faces = afetadas(sup, sup.medir(P), oc['face'], oc['tipo'])
    return dict(legibilidade=legibilidade(P, x.m.p, sup.F, c.vis[oc['pico']][sub], faces), intervencao=_intervir(v, c, oc))


# ------------------------------------------------------------------ comparar
def _pares(v, c):
    return {(r['regiao'], r['lado']): r for r in _medir(v, c)['regioes']}


def _homologo(outra, c, uma_vez):
    """O mesmo clipe na outra versão: pela chave do grafo e, sem ela, pelo arquivo."""
    if c.modelo not in outra.proj.modelos():
        raise ValueError(f'não tem o modelo {c.modelo}')
    x = outra.modelo(c.modelo)
    k = c.chave if c.chave in x.mapa else next((k for k, y in x.mapa.items() if _arquivo(x, y) == c.arquivo), None if x.mapa else c.arquivo)
    if k is None:
        raise ValueError(f'não tem o clipe {c.nome}')
    o = _abrir(outra, c.modelo, k, c.papel, uma_vez)
    if o.W is None:
        raise ValueError(f'lá é camada sem base: {o.camada["motivo"]}')
    return o


def _comparar(atual, outra, clipes, limite, uma_vez, quer):
    """Região contra região homóloga, cada uma relativa ao próprio repouso. -> (relatório, {(modelo, chave): clipe da outra})"""
    linhas, sem_par, avisos, achados, lados = [], [], [], {}, []
    for c in clipes:
        try:
            o = _homologo(outra, c, uma_vez)
            A, B = _pares(atual, c), _pares(outra, o)
            lados += [y for y in _dif_bracos(atual, c, outra, o) if quer(dict(regiao=' '.join(BRACO), lado=y['lado']))]
        except (ValueError, OSError, KeyError, SystemExit) as e:
            avisos.append(f'{c.modelo}:{c.nome}: {type(e).__name__}: {str(e)[:160]}')
            continue
        achados[c.modelo, c.chave] = o
        if len(c.W) != len(o.W) or abs(c.fps - o.fps) > .01:
            avisos.append(f'{c.modelo}:{c.nome}: {len(c.W)} quadros a {c.fps:g} contra {len(o.W)} a {o.fps:g}; vale o pior de cada um, não o mesmo instante')
        sem_par += [f'{c.modelo}:{c.nome}: {"/".join(k)} só {"nesta" if k in A else "na outra"}' for k in A.keys() ^ B.keys() if quer(dict(regiao=k[0], lado=k[1]))]
        for k in A.keys() & B.keys():
            for medida in ('extensao', 'compressao', 'torcao_graus'):
                a, b = A[k].get(medida), B[k].get(medida)
                if a is not None and b is not None and quer(dict(regiao=k[0], lado=k[1])):
                    linhas.append(dict(modelo=c.modelo, clipe=c.nome, regiao=k[0], lado=k[1], medida=medida, atual=a, outra=b, diferenca=a - b))
    por = {m: sorted((x for x in linhas if x['medida'] == m), key=lambda x: -abs(x['diferenca'])) for m in ('extensao', 'compressao', 'torcao_graus')}
    if not linhas:
        return dict(estado='inconclusiva', motivo='; '.join(avisos) or 'nenhuma região homóloga', maiores_diferencas=[], bracos=lados), achados
    return dict(estado='comparada', pares=len(linhas), aumentou=sum(x['diferenca'] > 0 for x in linhas), diminuiu=sum(x['diferenca'] < 0 for x in linhas),
                maiores_diferencas=[y for L in por.values() for y in L[:limite]], sem_par=sorted(set(sem_par))[:2 * limite], total_sem_par=len(set(sem_par)), avisos=avisos, bracos=lados), achados


def _bytes(raiz):
    """{hash do caminho interno: hash dos bytes}: arquivo sem nome conhecido, como `3229f92c35b83e2e.anm`, casa com o que tem nome."""
    chave = lambda y: int(y.stem, 16) if y.parent == raiz and re.fullmatch('[0-9a-f]{16}', y.stem) else fm.hash_caminho(y.relative_to(raiz).as_posix().lower())
    return {chave(y): digest(y).hex()[:16] for y in raiz.rglob('*') if y.is_file() and not y.name.startswith('.')}


def _levadas(p):
    """Cópias da ficha da skin que só o empacotador cria (`tambem_em`)."""
    return {re.sub(r'skin\d+\.bin$', f'skin{n}.bin', p.rel(m, 'bin').lower()) for n in p.cfg.get('tambem_em', []) for m in p.modelos()}


def _aprovada(p, pacote=None):
    """A última versão que o dono aprovou, se os bytes dela ainda existirem. -> (projeto ou None, 'mesma' se é a versão medida, explicação)

    pacote: o .fantome que está sendo medido. A marca do estado é a da construção na pasta, não a dele: aí só os bytes respondem."""
    if not (p.pasta / 'estado.json').is_file():
        return None, False, 'projeto sem estado: nenhuma aprovação registrada'
    x = next((y for y in reversed(estado.ler(p.pasta).get('vereditos') or []) if y['juizo'] == 'aprovado'), None)
    if x is None:
        return None, False, 'nenhuma versão aprovada pelo dono'
    if x.get('marca') == estado.marca(p.pasta):
        if not pacote:
            return p, True, f'aprovação {x["id"]}: é esta mesma construção'
        q = ProjetoExportado(p.pasta, leitura=True)                          # aberto de novo: `p` aponta para o pacote
        riot, fora = _bytes(p.original), {fm.hash_caminho(k) for k in _levadas(p)}
        a, b = ({k: h for k, h in (riot | _bytes(z)).items() if k not in fora} for z in (p.pacote, q.pacote))
        return (p, True, f'aprovação {x["id"]}: o pacote medido tem os mesmos arquivos') if a == b else (q, False, f'aprovação {x["id"]}: a construção na pasta, diferente do pacote medido')
    ref = x.get('medidas') or {}
    guardado = integral.ler(p.pasta / integral.PASTA / ref['arquivo']) if ref.get('arquivo') else None
    selo = (guardado or {}).get('manifesto')
    if not selo:
        return None, False, f'aprovação {x["id"]} sem identificação dos arquivos: a versão não se recupera'
    original = integral.manifesto(p.pasta, original=True)
    levadas = _levadas(p) - original.keys()
    arquivos = sorted((p.pasta / 'entrega').glob('*.fantome'), key=lambda f: -f.stat().st_mtime)
    for f in ([Path(pacote)] if pacote else []) + arquivos:
        raiz = abrir_fantome(p, f)
        m = original | {y.relative_to(raiz).as_posix().lower(): digest(y).hex()[:16] for y in raiz.rglob('*') if y.is_file() and not y.name.startswith('.')}
        if selo in (integral.selo(m), integral.selo({k: h for k, h in m.items() if k not in levadas})):
            if pacote and f == Path(pacote):
                return p, True, f'aprovação {x["id"]}: é o pacote medido'
            q = ProjetoExportado(p.pasta, leitura=True)
            q.pacote = raiz
            return q, False, f'aprovação {x["id"]}, recuperada de {f.name}'
    return None, False, f'aprovação {x["id"]}: nenhum pacote em entrega/ tem os arquivos daquela versão'


def _mudou_material(a, b, nomes):
    """Por submalha: material, textura, densidade e UV desta versão contra a outra. UV vértice a vértice só com a mesma topologia."""
    def densidade(x, i):
        F, t = x.m.F[i], x.fichas[x.m.nomes[i]]['tamanho']
        if t is None or not len(F):
            return None
        u, X = x.m.uv[F] * t, x.m.p[F]
        d1, d2 = u[:, 1] - u[:, 0], u[:, 2] - u[:, 0]
        area = np.linalg.norm(np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]), axis=1).sum()
        return float(np.sqrt(np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]).sum() / area) / 100) if area > 0 else None
    r = {}
    for i, n in enumerate(a.m.nomes):
        if n not in nomes:
            continue
        x = r[n] = {**a.fichas[n], **a.extras[n], 'triangulos': len(a.m.F[i]), 'texels_por_cm': densidade(a, i)}
        if b is None:
            continue
        j = next((j for j, y in enumerate(b.m.nomes) if y.lower() == n.lower()), None)
        if j is None:
            x['contra_original'] = 'submalha nova'
            continue
        d = {k: dict(original=b.fichas[b.m.nomes[j]][k], atual=a.fichas[n][k]) for k in ('material', 'textura', 'tamanho') if a.fichas[n][k] != b.fichas[b.m.nomes[j]][k]}
        va, vb = np.unique(a.m.F[i]), np.unique(b.m.F[j])
        if len(va) == len(vb) and a.m.F[i].shape == b.m.F[j].shape and (np.searchsorted(va, a.m.F[i]) == np.searchsorted(vb, b.m.F[j])).all():
            y = np.linalg.norm(a.m.uv[va] - b.m.uv[vb], axis=1)
            if (y > 1e-5).any():
                d['uv'] = dict(vertices_movidos=int((y > 1e-5).sum()), maior_deslocamento_uv=float(y.max()))
        else:
            d['uv'] = 'não reconstruível vértice a vértice: a topologia mudou. Compare a densidade'
            d['texels_por_cm_original'] = densidade(b, j)
        x['contra_original'] = d or 'igual'
    return r


# ------------------------------------------------------------------ entrada
def _efeitos(v, c, acao=None, ocorrencias=None, detalhe=False):
    """A linha do tempo dos efeitos do clipe, no relógio e na âncora da deformação. Lê os BIN; não mexe na medida."""
    ef = v.efeitos(v.modelo(c.modelo))
    if isinstance(ef, str):
        return dict(estado='inconclusivo', motivo=ef)
    ancora = c.ancora and dict(quadro=c.ancora['ms'] * c.fps / 1000, origem=c.ancora['origem'])
    r = linha_vfx.linha(ef, c.chave, linha_vfx.Relogio(c.fps, len(c.R), c.fonte_fps, ancora), acao=acao, ocorrencias=ocorrencias, arquivos=v.arquivo, detalhe=detalhe)
    if c.camada['estado'] == 'composta':
        r['base'] = f"{c.camada['base']} toca por baixo: os efeitos dela não estão nesta lista"
    return r | dict(clipe=c.nome)


def _escolher(todas, limite):
    """Extensão e compressão alternadas, da mais intensa para a menos, uma por região antes de repetir região. A mesma face em vários clipes entra uma vez, pelo pior. Um triângulo só basta para entrar."""
    fila = {t: [] for t in PELE}
    vistos = {}
    for c, o in sorted(todas, key=lambda y: -abs(y[1]['intensidade'])):
        if o['tipo'] not in fila:
            continue
        k = c.modelo, o['tipo'], o['face']
        if k in vistos:
            if c.nome not in vistos[k]:
                vistos[k].append(c.nome)
            continue
        vistos[k] = [c.nome]
        fila[o['tipo']].append((c, o, vistos[k]))
    for t, L in fila.items():
        vez, ja = [], {}
        for _, o, _ in L:
            k = o['regiao'], o['lado']
            vez.append(ja.get(k, 0))
            ja[k] = vez[-1] + 1
        fila[t] = [L[i] for i in sorted(range(len(L)), key=vez.__getitem__)]
    return [y[i] for i in range(max(map(len, fila.values()), default=0)) for y in fila.values() if i < len(y)][:limite]


def _curta(c, o, tambem=()):
    campos = ('id','regiao', 'lado', 'tipo', 'submalha', 'material', 'ilha', 'osso', 'cadeia', 'pesos', 'inicio', 'pico', 'fim', 'recuperacao', 'inicio_ms', 'pico_ms', 'duracao_ms', 'fase', 'fase_do_clipe', 'intensidade', 'unidade', 'direcao',
              'atraso_ms', 'atraso_osso', 'face', 's1', 's2', 'anisotropia', 'area', 'area_m2', 'p95')
    return dict(modelo=c.modelo, clipe=c.nome) | {k: o[k] for k in campos if o.get(k) is not None or k == 'recuperacao'} | (dict(tambem_em=[n for n in tambem if n != c.nome]) if len(tambem) > 1 else {})


def _outro_quadro(outra, o, c, q):
    """A outra versão no mesmo quadro, ou na mesma fase se a duração mudou."""
    x = outra.modelo(o.modelo)
    k = q if len(o.W) == len(c.W) else round(q * (len(o.W) - 1) / max(len(c.W) - 1, 1))
    return dict(rotulo=f'{outra.rotulo}, quadro {k}' + ('' if len(o.W) == len(c.W) else ' (mesma fase)'), m=x.m, P=_posar(x, o.W[k]), vis=o.vis[k], tex=[outra.textura(x.fichas[n]['textura']) for n in x.m.nomes])


def _desenhar(v, c, oc, extra, saida, contra, titulo):
    from .prancha import desenhar
    x = v.modelo(c.modelo)
    sup, n, volta = v.superficie(x), len(c.W), oc.get('recuperacao')
    fim = n - 1 if volta is None else int(volta)
    ms = lambda q: f'q{q} {q / c.fps * 1000:.0f} ms'
    estados = [dict(rotulo='repouso do SKL', P=x.m.p, vis=c.vis[oc['pico']])]
    estados += [dict(rotulo=r, P=_posar(x, c.W[q]), vis=c.vis[q]) for r, q in ((f'início {ms(oc["inicio"])}', oc['inicio']), (f'pico {ms(oc["pico"])}', oc['pico']),
                                                                             (f'recuperação {ms(fim)}' if volta is not None else f'NÃO RECUPEROU, fim {ms(fim)}', fim))]
    for e in estados:
        e['med'] = sup.medir(e['P'])
    l, i = extra['legibilidade'], extra['intervencao']
    linhas = [f'{titulo} | {c.modelo}:{c.nome} | {oc["regiao"]} {oc["lado"]} | {oc["tipo"]} | face {oc["face"]}',
              f's1 {oc["s1"]:.3f}, s2 {oc["s2"]:.3f}, área {oc["area"]:.3f} do repouso | pedaço de {oc["area_m2"] * 1e4:.2f} cm2, p95 {oc["p95"]:.3f} | dura {oc["duracao_ms"]:.0f} ms a {c.fps:g} quadros/s',
              'pesos na face: ' + ', '.join(f'{k} {p:.2f}' for k, p in list(oc.get('pesos', {}).items())[:6]),
              f'no jogo: {l["nota"]}, {l["px_visiveis_de_frente"]:.1f} px de frente ({l["px_sem_oclusao_de_frente"]:.1f} sem oclusão), {l["px_visiveis_no_melhor_rumo"]:.1f} px no melhor rumo ({l["melhor_rumo_graus"]} graus)',
              f'ensaio em memória: {i["congelado"]["osso"]} na rotação de repouso leva {i["medida"]} de {i["antes"][i["medida"]]:.3f} a {i["congelado"][i["medida"] + "_depois"]:.3f} na mesma face. Sensibilidade, não causa'
              if i['estado'] == 'medida' else 'ensaio em memória: ' + i['motivo'],
              'medida local: não aprova nem reprova']
    return desenhar(saida, m=x.m, sup=sup, tex=[v.textura(x.fichas[s]['textura']) for s in x.m.nomes], tamanhos=[x.fichas[s]['tamanho'] for s in x.m.nomes],
                    estados=estados, face=oc['face'], tipo=oc['tipo'], linhas=linhas, contra=contra)


def _desenhar_bracos(v, clipes, outras, saida, titulo):
    """A prancha dos braços do primeiro clipe da ação que os tem à vista. A outra versão é o original ou, num Turn que ele não tem, a corrida sem o Turn."""
    from .prancha import desenhar_bracos
    c = next((c for c in sorted(clipes, key=lambda c: c.papel != 'acao') if any(b['estado'] == 'medido' for b in _bracos(v, c).values())), None)
    if c is None:
        return dict(estado='nao_desenhada', motivo='nenhum clipe com braço medido')
    def cena(w, o, rotulo, W=None):
        x = w.modelo(o.modelo)
        return dict(rotulo=rotulo, E=x.E, m=x.m, W=o.W if W is None else W, vis=o.vis, tex=[w.textura(x.fichas[n]['textura']) for n in x.m.nomes], lados=_bracos(w, o, W))
    w, pares = outras.get('original', (None, {}))
    o = pares.get((c.modelo, c.chave))
    contra = cena(w, o, 'original') if o else cena(v, c, f'{c.camada["base"]} sem o Turn', c.sozinha) if c.sozinha is not None else 'original não comparado neste clipe: veja comparacoes'
    linhas = [f'{titulo} | {c.modelo}:{c.nome} | braços | {len(c.W)} quadros a {c.fps:g} quadros/s' + (f' | {c.camada["estado"]} sobre {c.camada["base"]}' if c.camada.get('base') else '')]
    for lado, b in _bracos(v, c).items():
        if b['estado'] != 'medido':
            linhas.append(f'{lado}: {b["estado"]}, {b.get("motivo", "")}')
            continue
        j, d = b['janela'], b['maximos']['mao']
        arco = 'mão oculta' if b['arco_mao'] is None else f'arco da mão {b["arco_mao"]:.2f} braços'
        linhas.append(f'{lado}: hipótese {b["hipotese"]}, giro próprio em {100 * b["fracao_ativa"]:.0f}% do tempo, {arco}, ' + (f'parado sobre o peito por {j["duracao_ms"]:.0f} ms desde q{j["inicio"]}' if j else 'sem trecho parado sobre o peito em movimento')
                      + (f', afastamento máximo do congelado {d["pose"]:.3f} (só giro {d["rotacao"]:.3f}, só translação {d["translacao"]:.3f})' if d['pose'] is not None else '') + (f' | olhar antes: {", ".join(b["ressalvas"])}' if b['ressalvas'] else ''))
    linhas += ([c.camada['hipotese']] if c.camada.get('hipotese') else []) + ['medida local: não aprova nem reprova']
    return desenhar_bracos(saida, fps=c.fps, linhas=linhas, contra=contra, **cena(v, c, 'versão medida')) | dict(estado='desenhada', foco=dict(modelo=c.modelo, clipe=c.nome))


def diagnosticar(nome, acao, *, regiao=None, detalhe=False, prancha=None, limite=5, comparar=None, pacote=None):
    """Deformação da ação inteira de um projeto.

    nome: projeto. acao: Q, W, E, R, um clipe do grafo ou um arquivo de animação, com 'modelo:' na frente se for um só. regiao: filtra por região, lado, osso ou submalha.
    detalhe: junta tudo o que `medir` devolve: curvas, regiões, ocorrências (`todas`), episódios e sinais, estes três pelo filtro, e cobertura, limites e método inteiros. prancha: caminho do PNG; NOME.bracos.png sai ao lado. pacote: .fantome a medir no lugar da construção. limite: quantas ocorrências e diferenças voltam. comparar: outro projeto, ou o mesmo quando se mede um pacote.
    acao também aceita o hash de 16 dígitos do .anm no WAD.
    Cada clipe traz em `efeitos` a linha do tempo de `linha_vfx`, no relógio e na âncora da deformação; cada comparação, o que mudou neles.
    -> dict JSON com estado, clipes, piores, mais_extensas, ossos_e_cadeias, comparacoes, materiais, prancha, limites, catalogo e procedencia
    """
    if limite < 1:
        raise ValueError('limite começa em 1')
    if prancha is not None and Path(prancha).suffix.lower() != '.png':
        raise ValueError('a prancha é um PNG')
    p = ProjetoExportado(nome, leitura=True)
    catalogo = catalogo_comparacao.consultar(p.pasta)                    # antes de abrir qualquer versão para comparar
    if pacote:
        p.pacote = abrir_fantome(p, pacote)
        p.cfg['versao'] = Path(pacote).stem
    provado, filtro = catalogo['estado'] == 'ok', _simples(regiao)
    quer = lambda o: not filtro or filtro in _simples(' '.join(str(o.get(k) or '') for k in ('regiao', 'lado', 'osso', 'cadeia', 'submalha')))
    uma_vez = acao.rpartition(':')[2].upper() in ACOES
    v, so, lacunas, clipes, saltos = _Versao(p, f'pacote {Path(pacote).name}' if pacote else 'exportação'), acao.rpartition(':')[0], [], [], []
    if so and so not in p.modelos():
        raise ValueError(f'modelo {so!r} não existe. Há: {", ".join(p.modelos())}')
    for m in [so] if so else p.modelos():
        achou = _acao(v, m, acao)
        if achou is None:
            lacunas.append(f'{m}: sem a ação {acao} no grafo')
            continue
        x = v.modelo(m)
        for k, papel in achou[0]:
            try:
                clipes.append(_abrir(v, m, k, papel, uma_vez))
            except (ValueError, OSError, SystemExit) as e:
                lacunas.append(f'{m}:{_chama(x, k)}: não medido: {type(e).__name__}: {str(e)[:160]}')
        saltos += [dict(modelo=m, sentido=s, vizinho=_chama(x, z), passagem=_chama(x, via) if via else None, segundos=t) for s, z, via, t in achou[1]]
    cat = {k: catalogo[k] for k in ('estado', 'motivo', 'patch', 'versao', 'banco', 'assinatura')} | dict(registros=[{k: y.get(k) for k in ('papel', 'id', 'assinatura', 'limites')} for y in catalogo['registros']])
    soltos, clipes = [c for c in clipes if c.W is None], [c for c in clipes if c.W is not None]
    r = dict(estado='medido' if clipes else 'inconclusivo' if soltos else 'sem_clipe', projeto=p.nome, versao=p.cfg.get('versao'), acao=acao, regiao=regiao, catalogo=cat)
    if pacote:
        r['pacote_sha256'] = digest(pacote).hex()
    tecla = acao.rpartition(':')[2].upper() if uma_vez else None
    mostra = lambda e: e if detalhe else linha_vfx.resumir(e, max(limite, 8))
    solto = lambda c: dict(modelo=c.modelo, clipe=c.nome, papel=c.papel, arquivo=Path(c.arquivo).name, estado='inconclusivo', motivo=c.camada['motivo'], quadros=len(c.R), fps=c.fps, camada=c.camada, amplitude_local=c.amplitude_local, eventos=c.eventos, efeitos=mostra(_efeitos(v, c, tecla, None, detalhe)))
    if not clipes:
        return _json(r | dict(motivo='; '.join([f'{c.modelo}:{c.nome}: {c.camada["motivo"]}' for c in soltos] + lacunas) or 'nenhum clipe', clipes=[solto(c) for c in soltos], piores=[], comparacoes={}, limites=LIMITES, procedencia=_procedencia([v])))

    todas = []
    for c in clipes:
        c.medida = _medir(v, c, detalhe)
        todas += [(c, o) for o in c.medida['ocorrencias'] if quer(o)]
    piores = _escolher(todas, limite)
    pele = [(c, o) for c, o in todas if o['tipo'] in PELE]
    extensas = sorted(pele, key=lambda y: -abs(np.log2(max(y[1]['s1' if y[1]['tipo'] == 'extensao' else 's2'], 1e-3))) * y[1]['area_m2'])[:max(1, limite // 2)]
    ossos = {}
    for c, o in todas:
        if o['tipo'] not in PELE and abs(o['intensidade']) > abs(ossos.get(o['tipo'], (0, dict(intensidade=0)))[1]['intensidade']):
            ossos[o['tipo']] = c, o

    # comparações: só com o catálogo provado
    comparacoes, outras = {}, {}                                     # outras: {rótulo: (versão, {(modelo, chave): clipe dela})}
    def contra(rotulo, faz):
        if not provado:
            comparacoes[rotulo] = dict(estado='inconclusiva', motivo='catálogo inconclusivo: ' + catalogo['motivo'])
            return
        try:
            outra, explica = faz()
            if not isinstance(outra, _Versao):
                comparacoes[rotulo] = dict(estado=outra, motivo=explica)
                return
            comparacoes[rotulo], pares = _comparar(v, outra, clipes, limite, uma_vez, quer)
        except (ValueError, OSError, KeyError, SystemExit) as e:
            comparacoes[rotulo] = dict(estado='inconclusiva', motivo=f'{type(e).__name__}: {str(e)[:200]}')
            return
        outras[rotulo] = outra, pares
        if explica:
            comparacoes[rotulo]['fonte'] = explica
    contra('original', lambda: (_Versao(p, 'original', True), ''))
    def aprovada():
        q, mesma, explica = _aprovada(p, pacote)
        return ('mesma_construcao' if mesma else 'inconclusiva' if q is None else _Versao(q, 'última aprovada')), explica
    contra('ultima_aprovada', aprovada)
    if comparar is not None:
        def outro():
            q = ProjetoExportado(comparar, leitura=True)
            z = catalogo_comparacao.consultar(q.pasta)
            cat['comparar'] = {k: z[k] for k in ('estado', 'motivo', 'patch', 'assinatura')}
            if z['estado'] != 'ok':
                return 'inconclusiva', 'catálogo inconclusivo: ' + z['motivo']
            ids = [[y['id'] for y in w['registros'] if y['papel'] == 'partida'] for w in (catalogo, z)]
            if q.campeao != p.campeao or ids[0] != ids[1]:
                return 'inconclusiva', f'partidas diferentes: {ids[0]} e {ids[1]}'
            return _Versao(q, q.nome), f'projeto {q.nome}, versão {q.cfg.get("versao")}'
        contra('projeto', outro)

    for c in clipes:                                                 # o que o Turn acrescenta aos braços da corrida
        if provado and c.sozinha is not None:
            A, B = _bracos(v, c), _bracos(v, c, c.sozinha)
            c.camada['efeito_nos_bracos'] = {l: _movimento(A[l], B[l], _mao(v, c, l), _mao(v, c, l, c.sozinha), True) for l in bracos.LADOS}

    for c in clipes:
        c.efeitos = _efeitos(v, c, tecla, [o for o in c.medida['ocorrencias'] if quer(o)], detalhe)
    for rotulo, (w, pares) in outras.items():                        # só entra aqui versão que o catálogo provou
        L = comparacoes[rotulo]['efeitos'] = []
        for c in clipes:
            if d := pares.get((c.modelo, c.chave)):
                L.append(dict(modelo=c.modelo, clipe=c.nome) | linha_vfx.diferenca(c.efeitos, _efeitos(w, d, tecla)))

    # ficha das escolhidas
    feitos = {}
    chave = lambda c, o: (c.modelo, c.chave, o.get('id') or (o['tipo'], o['face'], o['pico']))
    def completar(c, o, tambem=()):
        k = chave(c, o)
        if k not in feitos:
            try:
                feitos[k] = _cercar(v, c, o)
            except (ValueError, KeyError, np.linalg.LinAlgError) as e:
                feitos[k] = None
                lacunas.append(f'{c.nome}, face {o["face"]}: ficha do pico não medida: {type(e).__name__}: {str(e)[:160]}')
        y = _curta(c, o, tambem) | (feitos[k] or {})
        h = {rotulo: {m: z[m] for m in ('extensao', 'compressao', 'torcao_graus')} if (z := _pares(w, q[c.modelo, c.chave]).get((o['regiao'], o['lado']))) else None
             for rotulo, (w, q) in outras.items() if (c.modelo, c.chave) in q}
        return y | (dict(regiao_nas_outras=h) if h else {})
    L = [completar(*y) for y in piores]
    M = [completar(*y) for y in extensas]

    # a prancha foca a pior; se ela não se lê no jogo, a primeira que se lê ganha a sua, em NOME.legivel.png
    if prancha is not None:
        fichas = dict(estado='nao_desenhada', motivo='nenhuma ocorrência de superfície' + (f' em {regiao!r}' if regiao else ''))
        focos = [(piores[0][0], piores[0][1], Path(prancha))] if piores else []
        ficha_de = lambda c, o: feitos.get(chave(c, o))
        riot, pares = outras.get('original', (None, {}))
        if focos and (f := ficha_de(*focos[0][:2])) and not f['legibilidade']['nota'].startswith('legível'):
            focos += [(c, o, Path(prancha).with_name(Path(prancha).stem + '.legivel.png')) for c, o in [(c, o) for c, o, _ in piores] + extensas if o is not piores[0][1] and (g := ficha_de(c, o)) and g['legibilidade']['nota'].startswith('legível')][:1]
        for i, (c, o, saida) in enumerate(focos):
            if (f := ficha_de(c, o)) is None:
                fichas = dict(estado='nao_desenhada', motivo='sem a ficha do pico, veja lacunas')
                break
            par = pares.get((c.modelo, c.chave))
            outra = _outro_quadro(riot, par, c, o['pico']) if par else 'original não comparado: ' + (comparacoes['original'].get('motivo') or 'clipe sem par')
            d = _desenhar(v, c, o, f, saida, outra, f'{p.nome} {p.cfg.get("versao", "")}') | dict(estado='desenhada', foco=dict(modelo=c.modelo, clipe=c.nome, face=o['face'], tipo=o['tipo'], pico=o['pico']))
            fichas = d if not i else fichas | dict(legivel=d)
        fichas['bracos'] = _desenhar_bracos(v, clipes, outras, Path(prancha).with_name(Path(prancha).stem + '.bracos.png'), f'{p.nome} {p.cfg.get("versao", "")}')

    vistas = {m: {n for c in clipes if c.modelo == m for i, n in enumerate(v.modelo(m).m.nomes) if c.vis[:, i].any()} for m in dict.fromkeys(c.modelo for c in clipes)}
    riot = outras.get('original', (None,))[0]
    def completo(c):
        """A medida inteira do clipe. Chave que `medir` ganhar depois passa como veio."""
        z, cob = c.medida, c.medida['cobertura']
        acha = lambda o: quer(o) or quer(dict(osso=o.get('alvo'), cadeia=' '.join(str(y) for par in o.get('regioes') or [] for y in par)))       # sinal traz o osso em `alvo`, e a cadeia, as regiões por que passa
        listas = {k: [o for o in z.get(k) or [] if acha(o)] for k in ('ocorrencias', 'episodios', 'sinais')}
        return {k: y for k, y in z.items() if k not in ('ocorrencias', 'bracos')} | dict(
            curvas=z.get('curvas'), sequencias=z.get('sequencias'), todas=listas['ocorrencias'], episodios=listas['episodios'], sinais=listas['sinais'], filtro=dict(regiao=regiao, **{k: dict(mostrados=len(y), total=len(z.get(k) or [])) for k, y in listas.items()}),
            cobertura=cob, lacunas=cob.get('lacunas') or [], limites=cob.get('limites') or [],
            metodo=dict(limiares=cob.get('limiares'), detectores=sorted({str(o['detector']) for k in ('ocorrencias', 'episodios') for o in z.get(k) or [] if o.get('detector')}), bracos=bracos.VERSAO))
    def clipe(c):
        troca = [dict(quadro=q, acendem=[n for i, n in enumerate(v.modelo(c.modelo).m.nomes) if c.vis[q, i] and not c.vis[q - 1, i]], apagam=[n for i, n in enumerate(v.modelo(c.modelo).m.nomes) if c.vis[q - 1, i] and not c.vis[q, i]])
                 for q in range(1, len(c.vis)) if (c.vis[q] != c.vis[q - 1]).any()]
        cob = c.medida['cobertura']
        lados = c.medida['bracos'] if detalhe else {l: b | (dict(juntas={n: {k: z for k, z in j.items() if k not in ('pausas', 'eixos')} for n, j in b['juntas'].items()}) if 'juntas' in b else {}) for l, b in c.medida['bracos'].items()}
        y = dict(modelo=c.modelo, clipe=c.nome, papel=c.papel, arquivo=Path(c.arquivo).name, quadros=len(c.W), fps=c.fps, fonte_fps=c.fonte_fps, ciclo=c.ciclo, ancora=c.ancora, eventos=c.eventos,
                 visiveis_no_inicio=[n for i, n in enumerate(v.modelo(c.modelo).m.nomes) if c.vis[0, i]], trocas_de_submalha=troca, ocorrencias=sum(quer(o) for o in c.medida['ocorrencias']), total_episodios=len(c.medida.get('episodios') or []),
                 cobertura={k: cob[k] for k in ('faces', 'vistas', 'medidas', 'abaixo_da_precisao', 'colapso_visivel') if k in cob}, lacunas=(cob.get('lacunas') or [])[:5], camada=c.camada, amplitude_local=c.amplitude_local, bracos=lados, efeitos=mostra(c.efeitos))
        return y | (completo(c) if detalhe else {})
    resumo = [f for x in ('saida', 'entrada') for f in [s for s in saltos if s['sentido'] == x][:None if detalhe else 12]]
    return _json(r | dict(
        clipes=[clipe(c) for c in clipes] + [solto(c) for c in soltos], misturas=resumo, total_misturas=len(saltos), total_ocorrencias=len(todas), piores=L, mais_extensas=M, ossos_e_cadeias=[_curta(c, o) for c, o in ossos.values()],
        comparacoes=comparacoes, materiais={m: _mudou_material(v.modelo(m), riot.modelo(m) if riot else None, n) for m, n in vistas.items()},
        **(dict(prancha=fichas) if prancha is not None else {}), lacunas=lacunas, limites=LIMITES + ([] if not any(y.get('muda_no_tempo') for m in vistas for y in v.modelo(m).extras.values())
                                                                                             else ['há material com parâmetro que muda no tempo (`muda_no_tempo`): o shader não é simulado, e a UV medida é a do arquivo']),
        provas_dos_efeitos=linha_vfx.CAMADAS, procedencia=_procedencia([v, *(w for w, _ in outras.values())])))


def _procedencia(versoes):
    pasta = Path(__file__).parent
    return dict(ferramenta={f.name: digest(f).hex()[:16] for f in sorted(pasta.glob('*.py'))},
                versoes={w.rotulo: dict(projeto=w.proj.nome, versao='original' if w.original else w.proj.cfg.get('versao'), arquivos=w.arquivos) for w in versoes})
