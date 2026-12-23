"""Do que a pessoa disse às hipóteses que se pode medir (`base/dados/intencoes.json`).

É uma tabela de partida, não um intérprete: quem entende a frase é o modelo. Ela serve para lembrar as causas que ele não pensaria, sobretudo as OPOSTAS (duro pode ser falta ou excesso de amplitude).
"""
import json
import re
from functools import lru_cache
from ..base import BASE

ACOES = dict(corre='corre run correr corrida correndo running', anda='anda walk andar andando caminhar passo', parado='parado idle espera ocioso', ataque='ataque attack ataques golpe soco attack1 autoattack', critico='critico crit crítico', magia='magia spell habilidade skill skills magias habilidades cast q w e r',
             recall='recall retorno', morte='morte death morrer', emote='emote dance dança danca risada piada provocação provocacao taunt joke laugh', corre_rapido='corre_rapido haste homeguard', virada='virada turn curva', sai_do_ataque='sai_do_ataque', sai_da_magia='sai_da_magia', entra_na_corrida='entra_na_corrida', sai_da_corrida='sai_da_corrida', parado_variante='parado_variante')
REGIOES = dict(bracos=r'bra[çc]o|m[ãa]os?\b|garra|ombro|cotovelo|\barms?\b|hand|shoulder', tronco=r'tronco|lombo|costas|coluna|dorso|dorsal|quadril|bacia|peito|torso|spine|hips?\b|chest|back\b', cabeca=r'cabe[çc]a|pesco[çc]o|\bhead\b|neck', pernas=r'\bpernas?\b|\bp[ée]s?\b|joelho|passada|\blegs?\b|feet|foot|knee',
               soltas=r'tent[áa]cul|capa\b|saia|cabel|cauda|\basas?\b|faixa|pano|l[íi]ngua|manto|mecha|cape|skirt|hair|tail|wing|tentacle|cloth')
ALIAS = dict(braco='bracos', braços='bracos', tentaculos='soltas', tentaculo='soltas', pano='soltas', cabelo='soltas', capa='soltas', cauda='soltas', asa='soltas', costas='tronco', coluna='tronco', quadril='tronco', cabeça='cabeca', perna='pernas', pes='pernas', tudo='corpo')
CORES = dict(preto='#101014', branco='#f0f0f0', cinza='#808080', vermelho='#c02028', vinho='#5c1426', rosa='#e070a0', roxo='#5a2a88', violeta='#7a3cc0', azul='#2850c0', ciano='#30b8d0', turquesa='#28b0a0', verde='#2e9a48', amarelo='#e8c830', dourado='#c89830', laranja='#e07820', marrom='#6a4428', prata='#b0b8c0', bege='#d0b890')


@lru_cache(1)
def tabela():
    return json.loads((BASE / 'dados/intencoes.json').read_text(encoding='utf8'))


def intencoes():
    """[{id, nome, dominio, hipoteses: [{id, causa}]}] para o modelo escolher"""
    return [dict(id=c['id'], nome=c['nome'], dominio=c['dominio'], hipoteses=[dict(id=h['id'], causa=h['causa']) for h in c['hipoteses']]) for c in tabela()['construtos']]


def regioes_da(fala):
    return [k for k, r in REGIOES.items() if re.search(r, fala, re.I)]


def regiao(x):
    x = (x or '').lower()
    x = ALIAS.get(x, x)
    if x and x not in (*REGIOES, 'corpo'):
        raise SystemExit(f'região {x!r} não existe. Há: bracos, tronco, cabeca, pernas, soltas (tentáculo, capa, cabelo, cauda, asa), corpo')
    return x or None


def categoria(x):
    """'run' -> 'corre'; nome de clipe -> None"""
    return next((k for k, v in ACOES.items() if x.lower() in v.split()), None)


def cores_na(fala):
    """Cores citadas, na ordem da frase: nomes em português ou #rrggbb"""
    r = [(m.start(), m[0].lower()) for m in re.finditer(r'#[0-9a-f]{6}', fala, re.I)]
    r += [(m.start(), h) for n, h in CORES.items() for m in re.finditer(rf'\b{n[:-1] if n[-1] in "oa" else n}[oa]?s?\b', fala, re.I)]
    return [h for _, h in sorted(set(r))]


def interpretar(fala=None, dominios=('animacao', 'soltas', 'virada', 'troca', 'rosto')):
    """fala ou id -> dict(construtos: [os que casam], regioes citadas, cores citadas). Nada casou: construtos vazio, e quem chama mostra a lista."""
    T = [c for c in tabela()['construtos'] if c['dominio'] in dominios]
    fala = fala or ''
    ids = {x.strip() for x in re.split(r'[,\s]+', fala)}
    c = [x for x in T if x['id'] in ids] or [x for x in T if re.search(x['palavras'], fala, re.I)]
    return dict(fala=fala, construtos=c, regioes=regioes_da(fala), cores=cores_na(fala))
