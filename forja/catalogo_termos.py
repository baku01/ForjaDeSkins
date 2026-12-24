"""Vocabulário do catálogo: nomes técnicos viram facetas e frases viram filtros. Sem banco e sem cliente."""
import re
import unicodedata
from functools import lru_cache

# Vocabulário controlado. A primeira palavra é a faceta canônica.
GRUPOS = """tentaculo tentaculos tentacle tentacles tendril tendrils tentacular tentaculares
chicote chicotes whip whips
apendice apendices appendage appendages
corrente correntes chain chains
cauda caudas tail tails rabo rabos
asa asas wing wings
garra garras claw claws
chifre chifres horn horns
mandibula mandibulas jaw jaws
espinho espinhos spike spikes thorn thorns
arma armas weapon weapons
tecido tecidos pano panos cloth
capa capas manto mantos cape capes cloak cloaks
faixa faixas ribbon ribbons sash
cabelo cabelos hair
armadura armaduras armor armour
costas dorsal dorsais back
bracos braco arms arm mao maos antebraco antebracos
cabeca cabecas head pescoco
ombros ombro shoulder shoulders
quadril cintura hip pelvis
pernas perna leg legs pe pes joelho joelhos coxa coxas
tronco torso peito
esqueleto ossos osso articulado articulados articulada articuladas bone bones
malha malhas submalha submalhas mesh
material materiais
vfx particulas particula particle particles efeito efeitos
ondulacao ondulacoes onda ondas propagacao wave ondulante ondulantes ondulando ondulam
oscilacao oscilacoes oscilante oscilantes oscilando oscilam
inercia inercial arrasto
torcao torcoes twist
elasticidade elastico elasticos elastica elasticas extensivel extensiveis
independente independentes propria
segmentado segmentados segmentada segmentadas
flutuante flutuantes flutuando flutuam
queda quedas
transformacao transformacoes
visivel visiveis visible
cosmico cosmica cosmicos cosmicas cosmic
metalico metalica metalicos metalicas metal
organico organica organicos organicas organic
cristalino cristalina cristalinos cristalinas cristal cristais crystal
translucido translucida translucidos translucidas transparente transparentes
espectral espectrais
energetico energetica energeticos energeticas energia
emissivo emissiva emissivos emissivas emissao brilho brilhos brilhante brilhantes
rastro rastros trail
impacto impactos hit
distorcao distorcoes
dissolucao erosao
fogo fire flame
fumaca smoke
eletricidade lightning
fluido fluida fluidos fluidas liquido liquida liquidos liquidas agua fluid"""
ALIAS = {s: l.split()[0] for l in GRUPOS.splitlines() for s in l.split()}

# Vale sobre o texto de `segmentar`, em minúsculas e um espaço entre tokens. Cada expressão precisa casar tokens inteiros.
# [lrm]? aceita o lado colado em minúscula (lwing). O c fica de fora: c + hair é cadeira.
PADROES = dict(
    tentaculo=r'tent[ai]c(?:l|ul)\w*|tendril\w*|tent(?= (?:[a-z]{1,2}|\d+)\b)', chicote=r'whips?|lash|lashers?', corrente='chain(?:s|ed)?',
    asa=r'[lrm]?wings?|winghair|(?<!head )(?<!hat )feathers?', cauda='[lrm]?tails?|tailspin', garra='[lrm]?claws?', chifre='[lrm]?horns?', mandibula='jaws?',
    capa='[lrm]?cape(?:s|fog|armor)?|cloaks?|mantles?', faixa='ribb?ons?|sash(?:es)?|(?:head)?scar(?:f|fs|ves)',
    cabelo=r'(?:[lrm]|back|head|wing|side|front)?hair\w*|braids?|pony|ponytails?|bangs?(?! hit)',
    tecido=r'(?:loin)?cloth(?:s|es|ing)?|colth|skirt\w*|robes?|sleeves?|dress(?:es)?|coats?|coattails?|jackets?|jackettails?|tassels?|tassles?',
    armadura=r'(?:cape)?armou?r(?:s|ed)?|pauld(?:rons?)?',
    membro_extra=r'extra\b.*\b(?:arm|leg)s?|limbs?|appendages?', flutuante=r'float\w*|orbit(?:s|al|ing)?', suspenso=r'pendants?|dangl\w*',
    costas='dorsal|back|spines?|back(?:hair|pack|board|legs|mis|tar)|bagback', bracos='arms?|forearms?|elbows?|wrists?|wristbow',
    cabeca=r'(?:fore|ulti|initial|buff)?heads?|head(?:gear|band|dress|scarf|scarves|phones|hair|f)|skulls?',
    metalico='metals?|metallic|steel|gold(?:en)?', cristalino=r'crystal\w*|gems?|gemstones?', organico=r'flesh\w*|organic|vines?',
    biomecanico=r'biomech\w*', translucido=r'transluc\w*|transpar\w*', emissivo=r'glow|emiss\w*',
    espectral=r'ghost\w*|spectr\w*', energetico=r'energy\w*', fluido=r'fluids?|water\w*|underwater|liquids?|slim(?:e|es|y)',
    cosmico=r'cosmic\w*|galax\w*|planets?|darkstar', rastro='trails?', fumaca=r'smok\w*',
    fogo=r'fire(?!fly)\w*|(?:wild|fox)fire|flam(?:e|es|ing)|flamethrower', eletricidade=r'lightnings?|electric\w*',
    impacto=r'impacts?|(?:on|global|direct|ground)?hits?|hitsound', transformacao=r'(?:un)?transform\w*|morph\w*',
    materializacao=r'materializ\w*|(?:re)?spawn(?:s|ed|er|ing)?', desmaterializacao=r'vanish\w*|despawn\w*|dematerializ\w*',
    dissolucao=r'dissol\w*', espinho='(?:hate)?spikes?|spikedshell|thorn(?:s|y)?', arma=r'weapons?|wepon|(?:deamon)?swords?|(?:gun)?blades?|scythes?')
PADROES = {k: re.compile(rf'\b(?:{v})\b') for k, v in PADROES.items()}

_TOKEN = re.compile(r'[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+')
_CAIXA = re.compile('HIt|GLow')                                   # erros de digitação reais do cliente
_COLADO = re.compile('(vfx|glow|trails?|flames?)')               # weaponvfx, bladeglow e glowtrail escondem dois nomes
# Palavra composta escrita separada. A segunda metade não é peça: PonyTail é cabelo e KnockBack é direção.
_COMPOSTO = re.compile(r'\b(pony|coat|jacket)( )(tails?)\b|\b(knock|push|pull|turn|fall|roll|mana|feed|play)( )(back)\b|'
                       r'\b(back)( )(ground|stab|flip|up|lash)\b|\b(head)( )(shot)\b|\b(over)( )(head)\b|\b(eye)( )(lash(?:es)?)\b|\b(dark)( )(star)\b')


def normal(s):
    return unicodedata.normalize('NFKD', s.lower()).encode('ascii', 'ignore').decode()


def termos(s):
    t = normal(s).replace('follow through', 'follow_through').replace('overlapping action', 'sobreposicao').replace('secondary motion', 'secundario').replace('squash and stretch', 'squash_stretch')
    return {ALIAS.get(x, x) for x in re.findall(r'\w+', t)
            if x not in 'de do da com nas nos na no por e a o as os durante enquanto'.split()
            and (x not in _PALAVRAS_ACAO or x == 'recall')}


@lru_cache(50000)
def segmentar(nome):
    """L_WhipA vira l, whip, a. Separa maiúsculas, siglas, números e separadores e junta os compostos reais."""
    t = ' '.join(_TOKEN.findall(_CAIXA.sub(lambda m: m[0].capitalize(), nome))).lower()
    t = ' '.join(_COLADO.sub(r' \1 ', t).split()).replace('tail coat', 'coattail')
    return tuple(_COMPOSTO.sub(lambda m: m[0].replace(' ', ''), t).split())


@lru_cache(50000)
def _nominais(nome):
    t = ' '.join(segmentar(nome))
    return frozenset(k for k, padrao in PADROES.items() if padrao.search(t))


def facetas(nome, metodo, m):
    t, veto = {metodo}, set()
    # Osso e submalhas chegam na mesma linha. Uma submalha Hair não apaga a cauda do osso ao lado.
    for i, parte in enumerate(nome.split()):
        n = set(_nominais(parte))
        tokens = segmentar(parte)
        if 'cauda' in n and any(x.startswith(('hair', 'jacket', 'coat')) for x in tokens):
            n.discard('cauda')
        if any(x.startswith(('fur', 'hair', 'mask', 'spark', 'glow')) for x in tokens):
            n.discard('chicote')
            if not i:
                veto = {'chicote'}                              # o pelo do chicote usa a submalha dele, sem ser chicote
        t |= n
    t -= veto
    if m.get('freada') is not None:
        t.add('queda')
    if m.get('minimo',1)<.95 and m.get('maximo',1)>1.05:
        t.add('squash_stretch')
    if t & {'capa', 'faixa'}:
        t.add('tecido')
    if (metodo == 'esqueleto' and m.get('gomos',0)>1) or t & {'chicote', 'tentaculo', 'cauda', 'asa', 'membro_extra', 'corrente'}:
        t.add('apendice')
    def v(k):
        return m.get(k) or 0
    for k, ok in dict(segmentado=v('gomos') >= 3, ondulacao=v('onda') >= .6 and v('atraso_gomo_ms') > 0,
                      oscilacao=v('freq_hz') > .2 and v('amp_ponta') > 8, inercia=v('segue_ms') > 100,
                      torcao=v('torcao') > 10, elasticidade=v('estica') > .12, independente=v('propria') > .5,
                      follow_through=v('persiste_ms') > 50, sobreposicao=v('atraso_gomo_ms') > 15,
                      secundario=v('amp_ponta') > 5, distorcao=v('distorce') > 0, dissolucao=v('erosao') > 0,
                      emissivo=v('mat_emissivo') > 0).items():
        if ok:
            t.add(k)
    return t


# Daqui em diante, frases. O que não está em CAMPO é componente ou aparência e sai em `termos`.
CAMPO = {k: campo for campo, ks in dict(
    localizacao='costas bracos cabeca ombros quadril pernas tronco indeterminada',
    implementacao='esqueleto malha material forma vfx',
    comportamento='ondulacao oscilacao inercia torcao elasticidade independente segmentado flutuante queda squash_stretch follow_through '
                  'sobreposicao secundario distorcao dissolucao transformacao materializacao desmaterializacao movimento_organico visivel',
    acao='run walk idle attack spell spell1 spell2 spell3 spell4 death recall emote critico renasce',
    excluir='invocacoes').items() for k in ks.split()}
# Só a tradução lê estas. Uma linha por canônico, expressões separadas por vírgula. O ! inverte o sentido.
EXPRESSOES = """movimento_organico: movimento organico, movimentos organicos, movimentacao organica, animacao organica, organicamente, maneira organica, modo organico, jeito organico, movem de forma organica, move de forma organica, movendo de forma organica, mover de forma organica, movimento natural, movimento fluido, movimentos fluidos, organic motion, organic movement
!movimento_organico: movimento nao organico, movimentos nao organicos
organico: aparencia organica, aspecto organico, forma organica, formas organicas, textura organica, visual organico, organic look
visivel: aparece, aparecem, aparecendo, a mostra
!visivel: oculto, ocultos, oculta, ocultas, escondido, escondidos, escondida, escondidas, invisivel, invisiveis, hidden
squash_stretch: squash and stretch, compressao e extensao
follow_through: follow through
sobreposicao: overlapping action, acao sobreposta
secundario: secondary motion, movimento secundario, movimentos secundarios
membro_extra: membro extra, membros extras, braco extra, bracos extras, extra limb, extra limbs
vfx: efeitos visuais, efeito visual, sistema de particulas, sistemas de particulas
run: corrida, correndo, corre, correm, correr, running
walk: andar, andando, anda, andam, caminhada, caminhando, walking
idle: parado, parada, parados, paradas, repouso
attack: ataque, ataques, atacar, atacando, ataca, atacam, golpe, golpes, ataque basico, ataques basicos
spell: habilidade, habilidades, magia, magias, conjurando, spells, skill, ability
spell4: ultimate, ult, suprema
death: morte, morrendo, morrer, morre
recall: retorno a base
emote: emotes
critico: ataque critico, ataques criticos, critical
renasce: renascendo, renascimento
invocacoes: invocacao"""
_FRASES = {(w,): (k, False) for w, k in ALIAS.items()} | {(k,): (k, False) for k in {*PADROES, *CAMPO}}
for _linha in EXPRESSOES.splitlines():
    _k, _v = _linha.split(': ')
    _FRASES.update({tuple(x.split()): (_k.strip('!'), _k[0] == '!') for x in _v.split(', ')})
_MAIOR = max(map(len, _FRASES))
_PALAVRAS_ACAO = {p[0] for p,(k,_) in _FRASES.items() if len(p)==1 and CAMPO.get(k)=='acao'}
_VARIANTE = re.compile(r'(run|idle|attack|ataque|spell|habilidade|walk|death)(\d+\w*|_\w+)')
_NEGA = set('sem nem exceto menos salvo excluindo excluir tirando nao without except not'.split())
_LIGA = set('e ou nem and or'.split())
_LUGAR = set('na no nas nos em sobre on'.split())
_ENCERRA = _LUGAR | set('com durante enquanto quando during while with'.split())
_DE = set('de do da dos das of'.split())
_NEUTRA = _DE | set('a o as os ao aos um uma uns umas que se por pelo pela seu sua seus suas the in '
                    'ser sao seja sejam ter tem tenha tenham usar usam estar esta estao estejam ficar ficam fica '
                    'peca pecas parte partes componente componentes'.split())
_APOIO = dict(movimento='comportamento', movimentos='comportamento', movem='comportamento', move='comportamento', movendo='comportamento',
              aparencia='termos', aspecto='termos', visual='termos')
_ADJETIVO = re.compile(r'\w+(?:ad[oa]s?|ive(?:l|is)|antes?|entes?|ic[oa]s?|in[oa]s?|(?<!\btec)id[oa]s?)|dorsa(?:l|is)')
_TECLA = dict(q='spell1', w='spell2', e='spell3', r='spell4', **{str(i): f'spell{i}' for i in range(1, 5)})


def campo_de(k):
    return 'acao' if _VARIANTE.fullmatch(k) else CAMPO.get(k, 'termos')


def _vizinhos(p, i, itens):
    """Campos lidos logo antes e logo depois de uma palavra de apoio (movimento ondulante, ondulação do movimento)."""
    j = next((j for j in range(i + 1, len(p)) if p[j] not in _NEUTRA), len(p))
    depois = next((_FRASES[tuple(p[j:j+z])][0] for z in range(_MAIOR, 0, -1) if tuple(p[j:j+z]) in _FRASES), None)
    antes = itens[-1][0] if itens and p[i-1] in _DE else None
    return {CAMPO.get(k, 'termos') for k in (antes, depois) if k}


def _ler(texto, literal=False, negar=False):
    """Itens (canônico, excluído, veio depois de na/no), palavras sem leitura, fragmentos literais e avisos."""
    brutas = re.findall(r'\w+|[,;.]', texto)
    p = [normal(x) if x not in ',;.' else ',' for x in brutas]
    itens, sobra, fragmentos, avisos = [], [], [], []
    # ligado: a última leitura foi exclusão e um "e" pode continuá-la. herdada: a exclusão atual veio desse "e", sem outro "sem".
    nega = ligado = herdada = pausa = lugar = False
    i = 0
    while i < len(p):
        w = p[i]
        n = next((n for n in range(min(_MAIOR, len(p) - i), 0, -1) if tuple(p[i:i+n]) in _FRASES), 0)
        k, oposto = _FRASES[tuple(p[i:i+n])] if n else (None, False)
        if not k and (v := _VARIANTE.fullmatch(w)):
            k, n = _FRASES[(v[1],)][0] + v[2], 1
        proxima = p[i+n] if n and i + n < len(p) else ''
        if k == 'spell' and proxima in _TECLA:
            # "habilidade e corrida" usa a conjunção. E maiúsculo ou no fim é a tecla.
            if proxima != 'e' or brutas[i+n] == 'E' or i + n + 1 == len(p):
                k, n = _TECLA[proxima], n + 1
        achados = [k] if k else []
        if not k:
            if w == ',':
                pausa, lugar = ligado, False
            elif w in _LIGA and ligado:
                pausa = False
                if w in ('e', 'and') and i + 1 < len(p) and _ADJETIVO.fullmatch(p[i+1]):
                    ligado = False                              # "sem VFX e articulados" volta a falar da peça
                nega = herdada = ligado
            elif w in _NEGA:
                nega, ligado, herdada, pausa = True, False, False, False
            elif w in _ENCERRA:
                lugar = w in _LUGAR
                nega = nega and not herdada                     # "sem ossos e com VFX" pede VFX
                ligado = herdada = pausa = False
            elif w not in _NEUTRA | _LIGA:
                if w not in _APOIO or _APOIO[w] not in _vizinhos(p, i, itens):
                    # Nome técnico no pedido (L_WhipA, feather) usa as mesmas regras dos arquivos.
                    achados = [] if literal and not (nega or negar) else sorted(_nominais(brutas[i]))
                    if achados:
                        avisos.append(f"nome técnico: '{brutas[i]}' lido como {', '.join(achados)}")
                    elif literal and len(w) > 2 and not (nega or negar):
                        fragmentos.append(w)
                        avisos.append(f"fragmento literal: '{w}' procurado dentro dos nomes")
                    else:
                        sobra.append(w or brutas[i].lower())
                        if nega:
                            avisos.append(f"exclusão não aplicada: 'sem {sobra[-1]}' não tem faceta")
                        # "sem excesso de VFX" ainda exclui VFX.
                        ligado, herdada, pausa = nega, False, False
                        nega = nega and i + 1 < len(p) and p[i+1] in _DE
            i += 1
            if not achados:
                continue
        else:
            if pausa and not nega:
                avisos.append(f"vírgula depois de exclusão: '{' '.join(p[i:i+n])}' lido como pedido. Repita 'sem' para excluir")
            if herdada:
                avisos.append(f"'{' '.join(p[i:i+n])}' também excluído, por estar ligado ao 'sem' anterior")
            i += n
        for k in achados:
            itens.append((k, (nega or negar) ^ oposto, lugar))
        ligado, nega, herdada, pausa, lugar = nega, False, False, False, False
    if nega:
        avisos.append('exclusão sem objeto no fim da frase')
    return itens, sobra, fragmentos, avisos


def _mais_exata(a, b):
    """spell e spell4 falam da mesma ação. Devolve a mais específica, ou None quando divergem."""
    a, b = sorted((a, b), key=len)
    return b if re.fullmatch(re.escape(a) + r'(?:[\d_]\w*)?', b, re.I) else None


def traduzir(texto, *, localizacao='', implementacao='', comportamento='', excluir='', acao=None, modo='associada'):
    """Frase e filtros viram facetas canônicas. O que não foi entendido sai em `nao_resolvidos`, nunca vira filtro calado."""
    if modo not in ('exata', 'associada', 'parcial'):
        raise ValueError('modo deve ser exata, associada ou parcial')
    r = {k: [] for k in ('termos', 'localizacao', 'implementacao', 'comportamento', 'excluir')} | dict(acao=None, nao_resolvidos=[], avisos=[])
    acoes = []

    def por(campo, valor):
        if valor not in r[campo]:
            r[campo].append(valor)

    for origem, valor in (('texto', texto), ('localizacao', localizacao), ('implementacao', implementacao),
                          ('comportamento', comportamento), ('excluir', excluir)):
        itens, sobra, fragmentos, avisos = _ler(valor or '', modo == 'parcial' and origem == 'texto', origem == 'excluir')
        for x in sobra:
            por('nao_resolvidos', x)
        for x in avisos:
            por('avisos', x)
        for k, fora, lugar in itens:
            if origem == 'comportamento' and k == 'organico':
                k = 'movimento_organico'
            campo = campo_de(k)
            if fora:
                por('excluir', k)
                if campo == 'acao':
                    por('avisos', f"'{k}' em excluir não é faceta de componente. Só a investigação por ação sabe descartá-la")
                continue
            if campo == 'excluir':
                por('nao_resolvidos', k)
                por('avisos', f"'{k}' só é aceito como exclusão")
                continue
            if origem not in ('texto', campo):
                por('avisos', f"'{k}' veio em {origem} e foi lido como {campo}")
            elif campo == 'termos' and lugar and r['termos'] and k not in r['termos']:
                por('avisos', f"'{k}' não é localização medida. Exigido como faceta da mesma peça")
            if campo == 'acao':
                acoes.append(k)
            else:
                por(campo, k)
        for x in fragmentos:
            por('termos', x)

    if acao and acao.strip():
        # O filtro explícito manda. Nome de clipe desconhecido passa intacto.
        lidos = _ler(acao)[0]
        k = lidos[0][0] if len(lidos) == 1 and CAMPO.get(lidos[0][0]) == 'acao' and not lidos[0][1] else acao.strip()
        acoes.insert(0, k)
    for k in acoes:
        if r['acao'] is None:
            r['acao'] = k
        elif _mais_exata(r['acao'], k):
            r['acao'] = _mais_exata(r['acao'], k)
        else:
            por('avisos', f"conflito de ação: a consulta aceita uma. Usada '{r['acao']}', ignorada '{k}'")
    for campo, motivo in dict(localizacao='Cada peça tem uma localização', implementacao='Cada peça tem uma implementação').items():
        if len(r[campo]) > 1:
            por('avisos', f"conflito de {campo}: {', '.join(r[campo])}. {motivo}: nenhuma atende a todas")
    pedidos = r['termos'] + r['localizacao'] + r['implementacao'] + r['comportamento']
    for k in r['excluir']:
        if k in pedidos or (r['acao'] and campo_de(k) == 'acao' and re.fullmatch(k + r'(?:[\d_]\w*)?', r['acao'], re.I)):
            por('avisos', f"conflito de exclusão: '{k}' foi pedido e excluído")
    return r
