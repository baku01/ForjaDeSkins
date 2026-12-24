"""Avaliação local com julgamentos incompletos. Rode python -m testes.avaliar_catalogo.

O piloto mede IDs. A expansão exige que a própria peça retornada satisfaça
os critérios. Alternativas do mesmo ID dividem um único ganho binário.
Desconhecidos conservam a posição, sem ganho e sem rótulo de erro.
Recall e nDCG são relativos aos positivos conhecidos. Precisão mínima usa k
inclusive quando há menos resultados. Cobertura é a fração julgada dos retornos.
"""
import json
import math
from dataclasses import dataclass, field

from forja.catalogo import buscar, cobertura

# O motor recebe apenas texto. Alvos lidos após cada busca.
CONSULTAS = {'tentaculos': ['sylas/46','nami/51','zed/31','velkoz/0','illaoi/0'],
             'tentaculos bracos': ['sylas/46'], 'tentaculos costas': ['evelynn/24'],
             'tentaculos esqueleto': ['sylas/46','nami/51','zed/31','velkoz/0','illaoi/0']}


@dataclass(frozen=True)
class Caso:
    grupo: str
    consulta: str
    implementacao: str
    positivos: dict[str, str]  # ID -> nomes técnicos alternativos separados por espaço
    acao: str = ''
    localizacao: str = ''
    negativos: dict[str, str] = field(default_factory=dict)
    ausente: bool = False


# Amostra manual do patch 16.24.8469498, sem consultar o ranking.
# cadeias + medidas por (ch, conteudo), aditivo=0, categoria e amplitude de
# ponta positiva. A unidade é a categoria medida, sem inferir visibilidade.
CAUDAS = {'ahri/0': 'Main_Tail1 L_A_Tail1 L_B_Tail1 L_C_Tail1 L_D_Tail1 R_A_Tail1 R_B_Tail1 R_C_Tail1 R_D_Tail1',
          'cassiopeia/0': 'Tail Tail_b_SKN', 'aurelionsol/0': 'Tail0',
          'neeko/0': 'C_Tail1', 'smolder/0': 'Tail1', 'warwick/0': 'Tail1_SKN'}

CASOS = (
    Caso('acoes', 'cauda', 'esqueleto', CAUDAS, acao='run',
         negativos={'zed/31': 'C_JacketTail1', 'locke/0': 'L_JacketTail_Inner_1 R_JacketTail_Inner_1'}),
    Caso('acoes', 'asas', 'esqueleto', {
        'anivia/0': 'L_Wing R_Wing', 'smolder/0': 'L_InnerWing1 R_InnerWing1',
        'morgana/0': 'L_Wing_Up_Closed_1', 'rakan/0': 'Wing1 Wing_A1 Wing_B1 Wing_B2_SKN',
        'xayah/0': 'Wing_A1 Wing_D1 Wing_Toplayer_AA1 Wing_Toplayer_C1 Wing_Toplayer_D1',
        'belveth/0': 'L_Wing1 R_Wing1 L_Top_Wing1 R_Top_Wing1'}, acao='attack',
        negativos={'neeko/0': 'Head_Feather_C_1 Head_Feather_E_1'}),
    Caso('acoes', 'cabelo', 'esqueleto', {
        'jinx/0': 'Hair_Bank_Front1 L_Hair1 R_Hair1', 'katarina/0': 'Hair_M1 Hair_R_bang1',
        'ahri/0': 'Hair1', 'xayah/0': 'C_Hair1', 'sona/0': 'L_Hair_down L_Hair_up R_Hair_up',
        'aurelionsol/0': 'Hair_Top1'}, acao='idle'),
    Caso('acoes', 'tecido', 'esqueleto', {
        'azir/0': 'Cloth_Front1', 'neeko/0': 'Cloth_Front1', 'soraka/0': 'B_Skirt2_jnt F_Skirt2_jnt',
        'sona/0': 'B_Cloth B_Cloth_L_b B_Cloth_R F_Cloth_L_b B_Skirt F_Skirt'}, acao='spell'),
    Caso('acoes', 'capa', 'esqueleto', {
        'caitlyn/0': 'Cape1', 'leblanc/0': 'C_Cape1_SKN L_Cape1_SKN R_Cape1_SKN L_Mid_Cape1_SKN R_Mid_Cape1_SKN',
        'swain/0': 'BackCape1 L_BackCapeSec1 R_BackCapeSec1 L_FrontCape1 R_FrontCape1'}, acao='run'),

    # Detalhes SKL/SKN já armazenados, com pesos e folhas Attack1 e Spell1.
    Caso('variantes', 'cauda', 'esqueleto', {
        'ahri/0': CAUDAS['ahri/0'], 'cassiopeia/0': CAUDAS['cassiopeia/0']}, acao='attack1'),
    Caso('variantes', 'cabelo', 'esqueleto', {
        'ahri/0': 'Hair1 L_HairFront1 R_HairFront1', 'ashe/17': 'Hair_A Braid_A',
        'cassiopeia/0': 'B_Hair_a', 'diana/11': 'Hair1'}, acao='spell1'),

    # Âncoras Tail_Master,
    # Tail_base, Head e Spine3. Localização anatômica estimada em repouso.
    Caso('localizacao', 'cauda', 'esqueleto', {
        'ahri/0': CAUDAS['ahri/0'], 'cassiopeia/0': 'Tail'}, acao='run', localizacao='quadril'),
    Caso('localizacao', 'cabelo', 'esqueleto', {
        'ahri/0': 'Hair1 L_HairFront1 R_HairFront1', 'diana/11': 'Hair1',
        'aurelionsol/0': 'Hair_Top1'}, acao='run', localizacao='cabeca'),
    Caso('localizacao', 'capa', 'esqueleto', {'vayne/25': 'Cape_01'}, acao='run', localizacao='costas'),

    # Nomes de cores.submeshes e sistemas com desenham > 0 em vfx_sistemas.
    Caso('implementacao', 'asas', 'malha', {
        'kayle/0': 'wings_up', 'morgana/0': 'wings_closed wings_mid_open',
        'xayah/0': 'Xayah_Base_Wing_Mat', 'rakan/0': 'Rakan_Base_Wing_Mat',
        'renata/0': 'Wing_Folded', 'zaahen/0': 'Wings'}),
    Caso('implementacao', 'chifres', 'malha', {
        'aurelionsol/31': 'AurelionSol_Skin31_Horns_Mat', 'leesin/51': 'Horns',
        'lillia/46': 'Horn', 'masteryi/116': 'Horn', 'soraka/37': 'Horn'}),
    Caso('implementacao', 'garras', 'malha', {
        'nunu/0': 'claws_short', 'skarner/0': 'Claws', 'skarner/3': 'LeftClaw RightClaw'}),
    Caso('implementacao', 'fumaca', 'vfx', {
        'akali/0': 'Akali_Base_W_Smoke_Ring_Node Akali_Base_Recall_Smoke_Vanish '
                   'Akali_Base_E_Enemy_Indicator_Smoke Akali_Base_E_Enemy_Indicator_Smoke_red',
        'missfortune/0': 'MissFortune_Base_R_cas_smoke', 'thresh/0': 'Thresh_Base_lantern_smoke',
        'ziggs/0': 'Ziggs_Base_deathSmoke Ziggs_Base_Z_BombSmoke'}),

    # Contrastes limitados aos 1.575 nomes de submalhas de 413 registros.
    # Nenhum jaw/mandib ou smoke/fumaca. Isso não prova ausência em jogo.
    Caso('ausentes', 'mandibula', 'malha', {}, ausente=True),
    Caso('ausentes', 'fumaca', 'malha', {}, ausente=True),
)


# Convenção congelada no avaliador. O motor não fornece os julgamentos.
CATEGORIAS = {'run': 'corre', 'attack': 'ataque', 'idle': 'parado', 'spell': 'magia'}


def _familia(acao):
    return acao.split('_')[0].rstrip('0123456789')


def _julgar(caso, candidato):
    ref, parte = candidato['id'], candidato.get('parte')
    if parte in caso.negativos.get(ref, '').split():
        return 'negativo'
    metodo = candidato.get('implementacao')
    ev = candidato.get('evidencia') or {}
    local = ev.get('localizacao')
    categoria = ev.get('categoria')
    acao = (ev.get('acao') or '').lower()
    if metodo and metodo != caso.implementacao:
        return 'negativo'
    if caso.localizacao and local not in (None, '', 'indeterminada', caso.localizacao):
        return 'negativo'
    if caso.acao:
        familia = _familia(caso.acao)
        if categoria and categoria != CATEGORIAS[familia]:
            return 'negativo'
        if _familia(acao) in CATEGORIAS and _familia(acao) != familia:
            return 'negativo'
        if caso.acao != familia and acao != caso.acao:
            # A categoria por si só não identifica uma variante.
            return 'negativo' if acao and acao != familia else 'desconhecido'
        if not categoria and _familia(acao) != familia:
            return 'desconhecido'
    if not metodo or (caso.localizacao and local != caso.localizacao):
        return 'desconhecido'
    if parte in caso.positivos.get(ref, '').split():
        return 'positivo'
    return 'desconhecido'


def _dcg(posicoes):
    return sum(1 / math.log2(i + 1) for i in posicoes)


def _item(consulta, resposta, k, alvos, caso=None):
    if type(k) is not int or k < 1:
        raise ValueError('k deve ser um inteiro positivo')
    alvos = set(alvos)
    candidatos = resposta['candidatos'][:k]
    ids = [x['id'] for x in candidatos]
    vistos, pos, julgamentos = set(), [], []
    for i, x in enumerate(candidatos, 1):
        if caso is None:
            rotulo = 'positivo' if x['id'] in alvos else 'desconhecido'
        else:
            rotulo = _julgar(caso, x)
        julgamento = dict(id=x['id'], rotulo=rotulo)
        if caso:
            ev = x.get('evidencia') or {}
            julgamento.update(parte=x.get('parte'), implementacao=x.get('implementacao'),
                              localizacao=ev.get('localizacao'), acao=ev.get('acao'), categoria=ev.get('categoria'))
        julgamentos.append(julgamento)
        if rotulo == 'positivo' and x['id'] not in vistos:
            vistos.add(x['id'])
            pos.append(i)
    julgados = sum(j['rotulo'] != 'desconhecido' for j in julgamentos)
    return dict(consulta=consulta, ids=ids, julgamentos=julgamentos, alvos=len(alvos), acertos=len(pos),
                retornados=len(ids), julgados=julgados, desconhecidos=len(ids)-julgados,
                cobertura=julgados/len(ids) if ids else None, preenchimento=len(ids)/k,
                ms=resposta['ms'], bytes=len(json.dumps(resposta, ensure_ascii=False).encode('utf-8')),
                rr=(1/pos[0] if pos else 0) if alvos else None,
                recall=len(pos)/len(alvos) if alvos else None,
                precisao_minima=len(pos)/k if alvos else None,
                ndcg=_dcg(pos)/_dcg(range(1, min(k, len(alvos))+1)) if alvos else None,
                abstencao=not ids if caso and caso.ausente else None)


def _resumo(itens):
    """Médias por consulta aplicável, custos totais e cobertura sobre retornos."""
    def media(campo):
        valores = [x[campo] for x in itens if x[campo] is not None]
        return sum(valores)/len(valores) if valores else None

    totais = {c: sum(x[c] for x in itens)
              for c in ('ms', 'bytes', 'retornados', 'julgados', 'desconhecidos', 'acertos', 'alvos')}
    n = totais['retornados']
    return dict(consultas=len(itens), com_positivos=sum(bool(x['alvos']) for x in itens),
                mrr=media('rr'), recall=media('recall'), ndcg=media('ndcg'),
                precisao_minima=media('precisao_minima'), abstencao=media('abstencao'),
                cobertura=totais['julgados']/n if n else None, preenchimento=media('preenchimento'),
                **totais)


def avaliar(k=8, enriquecido=True):
    """Piloto histórico por ID. cobertura permanece a cobertura do catálogo."""
    itens = []
    for q in CONSULTAS:
        r = buscar(q, top=k, enriquecido=enriquecido)
        itens.append(_item(q, r, k, CONSULTAS[q]))
    resumo = _resumo(itens)
    return dict(k=k, mrr=resumo['mrr'], itens=itens, cobertura=cobertura(enriquecido), resumo=resumo)


def avaliar_expandida(k=8, enriquecido=True):
    """Apenas filtros públicos chegam a buscar. Os controles medem retorno vazio."""
    itens = []
    for caso in CASOS:
        filtros = {'implementacao': caso.implementacao}
        if caso.acao:
            filtros['acao'] = caso.acao
        if caso.localizacao:
            filtros['localizacao'] = caso.localizacao
        r = buscar(caso.consulta, top=k, enriquecido=enriquecido, **filtros)
        item = _item(caso.consulta, r, k, caso.positivos, caso)
        itens.append(dict(grupo=caso.grupo, filtros=filtros, **item))
    grupos = {g: _resumo([x for x in itens if x['grupo'] == g])
              for g in dict.fromkeys(x['grupo'] for x in itens)}
    return dict(k=k, resumo=_resumo(itens), grupos=grupos, itens=itens)


if __name__ == '__main__':
    print(json.dumps(dict(base=avaliar(enriquecido=False), enriquecida=avaliar(),
                          expandida=dict(base=avaliar_expandida(enriquecido=False),
                                         enriquecida=avaliar_expandida())), ensure_ascii=False, indent=2))
