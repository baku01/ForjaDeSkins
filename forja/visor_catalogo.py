"""O catálogo do visor: a ficha de cada skin, o que ela toca e qual clipe representa cada nome.

Recebe as linhas da base local já lidas, e devolve fichas e escolhas. Só `grafos_herdados` abre arquivo, o BIN das skins que tocam o grafo de outro personagem.
Não sabe de HTTP, de pacote aberto nem de quem pergunta: o que falta volta como None, e `visor` diz o erro.
"""
import json
import re
from collections import Counter

from .base import banco
from .formatos import campo, valor
from .projeto import curto

FORMAS = dict(shyvanadragon='Shyvana (dragão)', nidaleecougar='Nidalee (puma)', elisespider='Elise (aranha)', gnarbig='Mega Gnar')
# categoria do banco -> como se lê, na ordem da lista
ACOES = dict(corre='corrida', corre_rapido='corrida rápida', anda='andar', ataque='ataque', critico='crítico', magia='habilidade', parado='parado', parado_variante='parado, variação', virada='virada',
             entra_na_corrida='entra na corrida', sai_da_corrida='sai da corrida', sai_do_ataque='sai do ataque', sai_da_magia='sai da habilidade', entra_no_passo='entra no passo', sai_do_passo='sai do passo',
             controle='controle de grupo', morte='morte', renasce='renascimento', aparicao='aparição', recall='recall', emote='emote', outro='outro')
HASH = re.compile('[0-9a-f]{8}')                                        # clipe cujo nome ninguém conhece


# ------------------------------------------------------------------ skins
def fichas(L, nomes, wads, herdados, tocam):
    """{id: ficha} na ordem da lista. `L`: linhas da base; `nomes`: {id da Riot: nome em português}; `wads`: {nome: arquivo} do jogo instalado, vazio sem ele;
    `herdados`: o de `grafos_herdados`; `tocam`: os grafos com alguma animação."""
    usos = Counter(x['id'] for x in L)
    dono = {x['ch']: nomes.get(x['id']) or x['nome'] for x in L if x['papel'] == 'campeao' and x['skin'] == 0}
    r = []
    for x in L:
        ch, n = x['ch'], x['skin']
        tipo = 'campeao' if x['papel'] == 'campeao' else 'forma' if ch in FORMAS else 'outro'
        id_riot = x['id'] if tipo == 'campeao' or usos[x['id']] == 1 else None      # muito ator repete o número de uma skin que não é ele
        campeao = dono.get(ch) or FORMAS.get(ch) or f'{dono.get(x["wad"], x["wad"].capitalize())} ({ch})'
        nome = nomes.get(id_riot) or x['nome'] or (campeao if n == 0 else f'{campeao}, skin {n}')
        grafo = x['grafo'] or herdados.get((ch, n))
        r.append(dict(id=f'{ch}/{n}', campeao=campeao, nome=nome, nome_en=x['nome'], id_riot=id_riot, slot=n, tipo=tipo, croma=bool(x['chroma']), forma=tipo == 'forma', grafo=grafo,
                      indisponivel='o jogo não está instalado nesta máquina' if not wads else f'os arquivos de {x["wad"]} não vêm nesta instalação do jogo' if x['wad'] not in wads else
                      'o jogo não traz a malha desta skin' if not x['tem_malha'] else 'o arquivo da skin não aponta nenhuma animação conhecida' if not grafo else
                      'a animação que a skin usa não tem nenhum clipe' if grafo not in tocam else None))
    r.sort(key=lambda x: (('campeao', 'forma', 'outro').index(x['tipo']), x['campeao'].casefold(), x['croma'], x['slot']))
    return {x['id']: x for x in r}


def grafos_herdados(L, wads):
    """{(ch, skin): grafo} das skins que tocam o grafo de outro personagem, como a DJ Sona, a do SonaDJGenre01. A base deixa vazio; o BIN da skin diz qual é, e o hash dele tem um dono só na base."""
    if not L:
        return {}
    from .base import cor
    grafos = {x['hash']: x['grafo'] for x in banco.consultar('SELECT hash,grafo FROM grafos')}
    r = {}
    for wad in {x['wad'] for x in L}:
        try:
            f = cor.DoJogo(wads[wad])
        except (OSError, ValueError, SystemExit):
            continue
        try:
            for x in (y for y in L if y['wad'] == wad):
                try:
                    alvo = valor(campo(cor.Ficha(f, x['ch'], x['skin']).e, 'SkinAnimationProperties'), 'AnimationGraphData')
                except (OSError, ValueError, KeyError, StopIteration, AttributeError, SystemExit):
                    continue                                            # sem prova, fica sem grafo e a ficha diz
                if isinstance(alvo, int) and (g := grafos.get(f'{alvo:08x}')):
                    r[x['ch'], x['skin']] = g
        finally:
            f.fecha()
    return r


def cobertura(S):
    """Quantas skins há de cada tipo e quantas não tocam."""
    c = Counter(x.get('tipo', 'campeao') for x in S)
    cromas = sum(x['croma'] for x in S if x.get('tipo', 'campeao') == 'campeao')
    return dict(total=len(S), campeoes=len({x['campeao'] for x in S if x.get('tipo', 'campeao') == 'campeao'}), skins=c['campeao'] - cromas, cromas=cromas, formas=c['forma'], outros=c['outro'], indisponiveis=sum(bool(x.get('indisponivel')) for x in S))


# ------------------------------------------------------------------ clipes
def toca(C, nome):
    """O clipe simples que representa um composto: o da mesma ação, de frente, antes de entrada, variação e versão acelerada. Run de Zed é RAW_Run, não Run_Haste."""
    folhas, vistos = [], set()

    def desce(n):
        if n in vistos or n not in C:
            return
        vistos.add(n)
        if C[n]['anm']:
            folhas.append(n)
        for f in C[n]['filhos']:
            desce(f)

    def custo(n):
        nomes = [n.lower(), (C[n]['arquivo'] or '').lower()]
        tem = lambda r: any(re.search(r, x) for x in nomes)
        return (C[n]['categoria'] != C[nome]['categoria'], tem(r'homeguard|passive|injured'), tem(r'lead|_in$|in_|runin|_out$|intro|start|end$'), tem(r'-\d|_[1-9]\d+$'), tem(r'var|haste|fast|slow|spin'),
                not tem(r'base|normal|_0$') and nome.lower() not in nomes, folhas.index(n))

    desce(nome)
    return min(folhas, key=custo, default=None)


def clipes(L):
    """{nome exato: ficha} dos clipes que tocam alguma animação, na ordem da lista. `L`: as linhas do grafo na base."""
    C = {x['clipe']: dict(x, filhos=json.loads(x['filhos'] or '[]')) for x in L}
    return em_ordem(dict(nome=n, acao=ACOES.get(x['categoria'], 'outro'), toca=t, arquivo=curto(C[t]['arquivo'] or '')) for n, x in C.items() if (t := toca(C, n)))


def em_ordem(L):
    ordem = {x: i for i, x in enumerate(ACOES.values())}
    return {x['nome']: x for x in sorted(L, key=lambda x: (x['nome'].lower() != 'run', bool(HASH.fullmatch(x['nome'])), ordem.get(x['acao'], len(ordem)), len(x['nome']), x['nome'].lower()))}


def achar(C, nome):
    """A ficha do nome exato ou, sem ele, a do que só difere em maiúsculas. None se não há."""
    return C.get(nome) or next((x for n, x in C.items() if n.lower() == nome.lower()), None)


def corridas(A, B):
    """(clipe de A, clipe de B): a mesma corrida nos dois, Run primeiro. Sem nome em comum, a corrida de cada um; sem corrida, o primeiro clipe em comum. None se nem isso."""
    comuns = [n for n in A if n in B]
    corre = lambda C, nomes: next((n for n in nomes if C[n]['acao'] == ACOES['corre']), None)
    if n := corre(A, comuns):
        return n, n
    a, b = corre(A, A), corre(B, B)
    return (a, b) if a and b else (comuns[0], comuns[0]) if comuns else None
