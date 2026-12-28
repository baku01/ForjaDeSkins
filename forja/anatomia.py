"""Quem é cada osso: partes do corpo e apêndices reconhecidos pelo nome. Domínio puro: recebe o esqueleto, devolve índices."""
import re


NOMES = dict(quadril=('pelvis', 'c_pelvis', 'hips?', 'c_hips?', 'rootupper', 'c_root', 'root'), pescoco=('neck1?', 'c_neck1?', 'head', 'c_head'), cabeca=('head', 'c_head'),
             ombro=('{}_shoulder', '{}_upperarm', '{}_uparm', '{}_arm'), cotovelo=('{}_elbow', '{}_forearm', '{}_lowerarm'), mao=('{}_hand', '{}_wrist'),
             coxa=('{}_hip', '{}_thigh', '{}_upleg', '{}_upperleg', '{}_leg', '{}_kneeupper'), joelho=('{}_kneelower', '{}_knee', '{}_calf', '{}_lowerleg', '{}_shin'), pe=('{}_foot', '{}_ankle'),
             dedo=('{}_toe[s1]?', '{}_ball', '{}_toebase', '{}_toe_1'))
PARTES = dict(quadril=('RootUpper', 'Pelvis', 'C_Pelvis', 'Hip', 'Pevis', 'C_Hip', 'Waist'), peito=('Spine3', 'Chest', 'Spine2', 'C_Chest', 'Spine_c', 'Spine_b', 'Spine', 'Torso_A'), cabeca=('Head', 'C_Head'), maoE=('L_Hand',), maoD=('R_Hand',),
              cotE=('L_Elbow', 'L_Forearm', 'L_Forarm'), cotD=('R_Elbow', 'R_Forearm', 'R_Forarm'), joeE=('L_KneeLower', 'L_Knee', 'L_Calf'), joeD=('R_KneeLower', 'R_Knee', 'R_Calf'), peE=('L_Foot',), peD=('R_Foot',))
APENDICE = (('cauda', r'tail'), ('asa', r'wing|feather'), ('tentaculo', r'^[lrc]_arm\d|tent|appendage|leg_?back|limb|claw|spike|scyth|hook|tendril'), ('cabelo', r'hair|braid|pony|bang|lock'),
            ('pano', r'cape|cloth|skirt|scarf|coat|robe|ribbon|belt|cloak|loin|flap|sash|tassel|sleeve|drap|dress|bow'))


def achar(E):
    """{parte: índice} pelos nomes que a Riot usa; as de par vêm como 'mao_l'. None se faltar tronco, braço ou perna."""
    N = [n.lower() for n in E.nomes]
    um = lambda ps: next((i for p in ps for i, n in enumerate(N) if re.fullmatch(p, n)), None)
    r = {}
    for k, ps in NOMES.items():
        if '{}' in ps[0]:
            r.update({f'{k}_{l}': um([p.format(l) for p in ps]) for l in 'lr'})
        else:
            r[k] = um(ps)
    return r if all(v is not None for k, v in r.items() if not k.startswith('dedo')) else None


def partes(E):
    baixo = [x.lower() for x in E.nomes]
    r = {k: next((baixo.index(x.lower()) for x in v if x.lower() in baixo), None) for k, v in PARTES.items()}
    if r['quadril'] is None:                                     # bacia sem nome (Vi, Diana, Volibear): é de onde sai a coxa
        r['quadril'] = next((int(E.pai[baixo.index(x)]) for x in ('l_hip', 'spine1', 'spine') if x in baixo and E.pai[baixo.index(x)] >= 0), None)
    return r


def corpo(E):
    """{parte: índice}, só as que existem. Junta os nomes de `arcos` (com ombro e coxa) aos de `qualidade`."""
    N, r = [n.lower() for n in E.nomes], {}
    um = lambda ps: next((i for p in ps for i, n in enumerate(N) if re.fullmatch(p, n)), None)
    for k, ps in NOMES.items():
        for l in ('_l', '_r') if '{}' in ps[0] else ('',):
            r[k + l] = um([p.format(l[1:]) for p in ps])
    q = partes(E)
    for a, b in dict(quadril='quadril', peito='peito', cabeca='cabeca', mao_l='maoE', mao_r='maoD', cotovelo_l='cotE', cotovelo_r='cotD', joelho_l='joeE', joelho_r='joeD', pe_l='peE', pe_r='peD').items():
        if q[b] is not None and (r.get(a) is None or a in ('quadril', 'peito')):
            r[a] = q[b]
    return {k: i for k, i in r.items() if i is not None}


# Cinco campeões com osso de nome próprio (Vel'Koz, Zac, Lillia, Rek'Sai, Skarner): sem isto ficariam fora da régua
PROPRIOS = dict(quadril=('pelvis_skn', 'root'), peito=('spine3_skn', 'torso_a', 'upper_spine3', 'c_toparmor1'), cabeca=('head_skn', 'eyeball'), mao=('{}_palm_skn', '{}_claw', '{}_arm15'),
                cotovelo=('{}_armnoodle3_skn', '{}_claw_a', '{}_elbowlower', '{}_arm8'), pe=('{}_toe_skn', '{}_legfront_d', '{}_front_foot', '{}_front_kneelower'),
                joelho=('{}_legnoodle3_skn', '{}_legfront_b', '{}_front_knee', '{}_front_kneeupper'))


def corpo_amplo(E):
    """{parte: índice do osso}: o reconhecimento da base mais os nomes próprios acima"""
    C, N = corpo(E), [n.lower() for n in E.nomes]
    for k, v in PROPRIOS.items():
        for l in ('_l', '_r') if '{}' in v[0] else ('',):
            if k + l not in C and (n := next((x for p in v if (x := p.format(l[1:])) in N), None)):
                C[k + l] = N.index(n)
    return C


def volumes(E):
    """{braco, perna, canela, cabeca, tronco: nomes dos ossos}: o corpo em volumes, para conferir contato sem ninguém declarar nada. Arma e apêndice ficam fora."""
    C, r = corpo_amplo(E), {}

    def desce(a, b, pontas):
        """De `a` até `b`, mais as pontas de `b` (dedos). Vazio se `b` não desce de `a`."""
        L = [b]
        while L[-1] != a and E.pai[L[-1]] >= 0:
            L.append(int(E.pai[L[-1]]))
        return L + [i for i in E.descendentes(b) if re.search(pontas, E.nomes[i], re.I)] if L[-1] == a else []
    for k, de, ate, pontas in (('braco', 'cotovelo', 'mao', r'thumb|index|middle|ring|pink|finger'), ('perna', 'coxa', 'pe', r'toe|ball'), ('canela', 'joelho', 'pe', r'toe|ball')):
        r[k] = [i for l in ('_l', '_r') if de + l in C and ate + l in C for i in desce(C[de + l], C[ate + l], pontas)]
    if 'cabeca' in C:
        r['cabeca'] = [C['cabeca'], *(i for i in E.descendentes(C['cabeca']) if re.search(r'jaw|chin|face', E.nomes[i], re.I))]
        # tronco: os ossos que ligam cabeça, ombros e coxas. Não dá para descer da bacia à cabeça: em 143 de 173 campeões as duas saem de um osso comum
        saem = {C[k] for k in ('cabeca', 'ombro_l', 'ombro_r', 'coxa_l', 'coxa_r') if k in C}
        fora = {i for k in (*saem, C.get('pescoco', C['cabeca'])) for i in E.descendentes(k)}
        leva = {i: saem & set(E.descendentes(i)) for i in range(len(E.nomes)) if i not in fora}
        juntos = [i for i, s in leva.items() if s == saem]                                  # do osso comum para cima é a raiz do modelo
        r['tronco'] = [i for i, s in leva.items() if (len(s) > 1 or C['cabeca'] in s) and (s < saem or not set(juntos) & set(E.descendentes(i)) - {i})]
    return {k: sorted({E.nomes[i] for i in v}) for k, v in r.items() if v}


def lados(E):
    """'l', 'r' ou '' para cada osso, pela árvore: nem todo nome diz o lado."""
    C, r = corpo_amplo(E), [''] * len(E.nomes)
    for k in ('ombro', 'cotovelo', 'mao', 'coxa', 'joelho', 'pe'):
        for l in 'lr':
            for i in E.descendentes(C[f'{k}_{l}']) if f'{k}_{l}' in C else ():
                r[i] = l
    return r


def partes_com_reserva(E):
    """As partes do corpo com os nomes de `qualidade`; esqueleto de nomes próprios passa pelo reconhecimento acima"""
    p = {k: i for k, i in partes(E).items() if i is not None}
    if len(p) < 7:
        C = corpo_amplo(E)
        p.update({b: C[a] for a, b in dict(quadril='quadril', peito='peito', cabeca='cabeca', mao_l='maoE', mao_r='maoD', cotovelo_l='cotE', cotovelo_r='cotD', joelho_l='joeE', joelho_r='joeD', pe_l='peE', pe_r='peD').items() if a in C})
    return p


def tipo_apendice(n):
    return next((k for k, r in APENDICE if re.search(r, n.lower())), 'outro')
