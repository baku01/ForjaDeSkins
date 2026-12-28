"""Dossiê funcional de um clipe: como cada junta FUNCIONA no ciclo inteiro, Riot × antes × agora. Para achar a causa, não a manifestação.

Um joelho "estranho" pode ser alcance, orientação, eixo da dobradiça, torção, fase, o quadril acima ou o pé abaixo: aqui os seis aparecem juntos. As regiões ligadas (`LIGADAS`) vêm
no mesmo dossiê, porque o conserto numa quase sempre mexe na outra. O número é pista: fora do original não é erro, dentro dele não absolve. Quem julga é o olho.

  medida = região.propriedade, ex.: `pernas.joelho_abre_l`. No portão, com o clipe na frente: `run:pernas.joelho_abre_l`.
"""
import json
import re
import numpy as np
from . import arcos, formatos as fm, grafo
from .deforma import medir as tamanhos
from .esqueleto import Esqueleto, orto, quat
from .estrutura import versoes

LIGADAS = dict(pernas=('tronco',), tronco=('pernas', 'bracos', 'soltas'), bracos=('tronco',), cabeca=('tronco',), soltas=('tronco',), corpo=('pernas', 'tronco', 'bracos', 'cabeca', 'soltas'))
# unidade -> o quanto precisa mudar para se notar. Prefixo do nome da propriedade -> unidade.
NOTA = dict(graus=8., razao=.05, ms=50., alt=2.5, corr=.35, vezes=.6)
UNIDADE = (('atraso', 'ms'), ('freada', 'ms'), ('compressao', 'alt'), ('rebote', 'alt'), ('contra', 'corr'), ('estica', 'razao'), ('encolhe', 'razao'), ('alcance', 'razao'), ('pico_por_media', 'vezes'), ('ponta_por_base', 'vezes'), ('separa', 'alt'), ('cruza', 'alt'), ('sobe', 'alt'), ('altura', 'alt'), ('', 'graus'))
DIZ = dict(freada='depois de cair: tempo do pico de queda até a bacia parar (curto = duro)', compressao='quanto a bacia afunda abaixo de onde vai ficar', rebote='quanto ela volta acima antes de assentar',
           entra='quanto a pose salta ao entrar vindo do clipe anterior', sai='quanto a pose salta ao passar ao clipe seguinte',
           joelho_dobra='quanto o joelho dobra e estica (amplitude)', joelho_max='maior dobra do joelho', joelho_abre='para onde o joelho aponta, no meio do ciclo (+ = para fora)', joelho_gira='quanto a direção do joelho muda no ciclo',
           joelho_eixo='bamboleio do eixo da dobradiça (joelho real: pouco)', canela_torce='torção da canela em volta dela mesma', coxa_frente='coxa para a frente e para trás', coxa_lado='coxa para dentro e para fora',
           pe_aponta='para onde a ponta do pé aponta (+ = para fora)', pe_inclina='rolagem do pé, calcanhar à ponta', alcance_min='perna mais encolhida, contra esticada', alcance_max='perna mais esticada', separa_pes='distância lateral média entre os pés',
           cruza_pes='menor distância lateral (negativo = cruza)', bacia_gira='giro da bacia', bacia_tomba='queda lateral da bacia', bacia_inclina='bacia para a frente e para trás', peito_gira='giro dos ombros', torcao='ombros contra bacia',
           contra_giro='−1: ombros giram ao contrário da bacia; +1: em bloco', tronco_inclina='inclinação média do tronco', tronco_varre='quanto o tronco varre', tronco_estica='tronco mais comprido (1 = repouso)', tronco_encolhe='tronco mais curto (1 = repouso)',
           sobe_bacia='sobe e desce da bacia', altura_bacia='altura média da bacia', atraso_peito='o peito chega depois da bacia', cotovelo_dobra='quanto o cotovelo dobra e estica', cotovelo_eixo='bamboleio do eixo do cotovelo', braco_varre='arco do braço em volta do ombro',
           antebraco_torce='torção do antebraço', atraso_mao='a mão chega depois do ombro', estica_braco='braço ou antebraço mais esticado', estica_perna='coxa ou canela mais esticada', cabeca_gira='giro da cabeça contra o peito', cabeca_inclina='cabeça para cima e para baixo',
           atraso_cabeca='a cabeça chega depois do peito', pico_por_media='contraste do tempo: pico ÷ média da velocidade', atraso_ponta='a ponta da peça solta chega depois da base', ponta_por_base='quanto a ponta amplia o que a base faz', dobra_cadeia='quanto a peça se curva no clipe', estica_cadeia='peça solta mais comprida (1 = repouso)')


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def _ang(a, b):
    return np.degrees(np.arccos(np.clip((_unit(a) * _unit(b)).sum(-1), -1, 1)))


def _faixa(x):
    return float(np.percentile(x, 97) - np.percentile(x, 3)) if len(x) else 0.


def _roda(x):
    """Menor arco (graus) que contém 94% dos ângulos: não acumula voltas quando a conta passa por um ponto cego."""
    if not len(x):
        return 0.
    x = np.sort(np.mod(x, 360)); n = len(x); k = max(1, int(np.ceil(.94 * n)))
    y = np.r_[x, x + 360]
    return float(min(y[i + k - 1] - y[i] for i in range(n)))


def _abre(y, x):
    return np.degrees(np.unwrap(np.arctan2(y, x)))


def _torce(A, B, eixo):
    """Giro de B contra A em volta de `eixo` (n,3), graus por quadro, a partir do primeiro."""
    R = np.swapaxes(A, 1, 2) @ B
    R = R @ R[0].T
    e = np.einsum('nji,nj->ni', A, eixo)                                    # eixo no referencial de A
    q = quat(R)
    axial = (q[:, :3] * e).sum(1)
    # Meia-volta puramente transversal não define torção. Conserve a última definida.
    valido = np.hypot(axial, q[:, 3]) > 1e-8
    ultimo = np.maximum.accumulate(np.where(valido, np.arange(len(q)), 0))
    return np.degrees(np.unwrap(2 * np.arctan2(axial, q[:, 3])[ultimo]))


def _atraso(a, b, fps, ciclo):
    """ms que b chega depois de a, pela correlação das velocidades. nan se um dos dois quase não se mexe ou se não andam juntos."""
    a, b = np.gradient(a, axis=0), np.gradient(b, axis=0)
    a, b = a - a.mean(0), b - b.mean(0)
    if min(np.abs(a).max(), np.abs(b).max()) < 1e-4 or len(a) < 8:
        return np.nan
    n, K = len(a), min(int(.35 * fps), len(a) // 3)
    def c(k):
        if ciclo:
            x, y = a, np.roll(b, -k, 0)
        else:
            x, y = (a[:n - k], b[k:]) if k >= 0 else (a[-k:], b[:n + k])
        return float((x * y).sum() / max(1e-12, np.sqrt((x * x).sum() * (y * y).sum())))
    C = [c(k) for k in range(-K, K + 1)]
    i = int(np.argmax(C))
    return (i - K) / fps * 1000 if C[i] > .4 else np.nan


def _queda(z, fps):
    """Aterrissagem: só quando a bacia cai mais de 12% da altura. É o que se lê como duro ou macio."""
    v = np.gradient(z) * fps
    q = int(v.argmin())
    if v[q] > -60 or z[:q + 1].max() - z[q:].min() < 12:
        return {}
    para = next((k for k in range(q, len(v)) if v[k] > .15 * v[q]), len(v) - 1)
    fim = float(np.median(z[-max(2, len(z) // 8):])); b = q + int(z[q:].argmin())
    return dict(freada=(para - q) / fps * 1000, compressao=max(0., fim - z[b]), rebote=max(0., float(z[b:].max()) - fim))


PASSA = re.compile(r'^(.+?)_to_?(idle|run_?fast|run|haste)$')


def trocas(E, poses, o):
    """{clipe de passagem: {entra, sai}}: giro médio das juntas do corpo, em graus, entre a ponta dele e a do vizinho. Vizinho que gira em ciclo vale na melhor fase."""
    J = sorted({i for i in o.values() if i is not None})
    acha = lambda *n: next((poses[k] for k in n if k in poses), None)
    def longe(a, B):
        d = np.abs((a[None, J] * B[:, J]).sum(-1)).clip(0, 1)
        return float(np.degrees(2 * np.arccos(d)).mean(1).min())
    r = {}
    for c, R in poses.items():
        m = PASSA.match(c)
        if m:
            de, para = acha(m[1]), acha(*dict(idle=('idle1', 'idle'), run=('run',), haste=('haste',)).get(m[2], ('run_fast', 'runfast', 'haste')))
            r[c] = {k: round(v, 3) for k, v in dict(entra=de is not None and longe(R[0], de[-1:]), sai=para is not None and longe(R[-1], para if m[2] != 'idle' else para[:1])).items() if v is not False}
    return r


def cadeias_soltas(E, o):
    """Cadeias de 3 ou mais ossos com peso que não são o corpo: [[índices da base à ponta]]"""
    corpo = set()
    for k, i in o.items():
        while i is not None and i >= 0:
            corpo.add(i); i = E.pai[i]
    dedos = {j for l in 'lr' for j in E.descendentes(o[f'mao_{l}'])} | {j for l in 'lr' for j in E.descendentes(o[f'pe_{l}'])} | set(E.descendentes(o['cabeca']))
    pesa = set(int(i) for i in E.infl)
    filhos = lambda i: [j for j in range(len(E)) if E.pai[j] == i]
    r = []
    for i in range(len(E)):
        if i in corpo or i in dedos or i not in pesa or E.pai[i] in pesa and E.pai[i] not in corpo and len(filhos(E.pai[i])) == 1:
            continue
        c = [i]
        while len(f := [j for j in filhos(c[-1]) if j in pesa]) == 1:
            c.append(f[0])
        if len(c) >= 3:
            r.append(c)
    return r


# Ruim em si: o ideal é nenhum, ou o tamanho de repouso, e só crescer é piora. O resto é estilo: longe da original é outra pose, não defeito, e quem julga é o olho.
# Caso real: num E refeito a pedido, a direção do joelho deixou de rodar 175° e passou a 12°, e a conta chamava isso de piora porque a original roda 175°.
FEIO = dict.fromkeys(('joelho_abre', 'joelho_gira', 'joelho_eixo', 'canela_torce', 'pe_aponta', 'cotovelo_eixo', 'antebraco_torce', 'entra', 'sai'), abs) | dict(
    contra_giro=float, encolhe_que_fica=float, tronco_encolhe=lambda v: 1 - v, **dict.fromkeys(('estica_perna', 'estica_braco', 'estica_cadeia', 'tronco_estica'), lambda v: v - 1))


def piora(prop, riot, antes, agora):
    """Quanto piorou, em vezes o que se nota, além da original e da partida. 0 no que é só estilo."""
    mau = FEIO.get(re.sub('_[lr]$', '', prop))
    return max(0., mau(agora) - max(mau(riot), mau(antes))) / nota(prop) if mau else 0.


def encolhe_que_fica(t):
    """Encurtamento residual no último oitavo. O movimento de outra junta não define a janela."""
    fim = t[-max(2, len(t) // 8):]
    return max(0., 1 - float(np.median(fim))) if len(fim) and np.isfinite(fim).all() else np.nan


def medir(E, W, fps):
    """{região: {propriedade: número}}. Nada aqui depende da malha; `nan` = não se aplica."""
    o = arcos.achar(E)
    if o is None or len(W) < 4:
        return {}
    ciclo = bool(np.abs(W[0, :, :3, 3] - W[-1, :, :3, 3]).max() < .02)
    p = {k: W[:, i, :3, 3] for k, i in o.items() if i is not None}
    R = {k: orto(W[:, i]) for k, i in o.items() if i is not None}
    alt = float(E.bind[o['cabeca'], 2, 3])
    q = p['coxa_l'] - p['coxa_r']                                           # esquerda do corpo
    lado = _unit(q * [1, 1, 0]); frente = np.stack([lado[:, 1], -lado[:, 0], 0 * lado[:, 0]], 1)
    f_ = lambda v: (v * frente).sum(1)
    l_ = lambda v: (v * lado).sum(1)
    tam = tamanhos(E, W)
    P, T, B, C, S = {}, {}, {}, {}, {}

    for l, s in (('l', 1), ('r', -1)):
        a, m, b = p[f'coxa_{l}'], p[f'joelho_{l}'], p[f'pe_{l}']
        dobra = _ang(m - a, b - m)
        n = np.cross(m - a, b - m); vale = dobra > 15
        polo = m - (a + b) / 2
        polo = polo - _unit(b - a) * (polo * _unit(b - a)).sum(1, keepdims=True)
        aponta = np.degrees(np.arctan2(s * l_(polo), f_(polo)))[vale]        # 0 = para a frente
        P[f'joelho_dobra_{l}'], P[f'joelho_max_{l}'] = _faixa(dobra), float(dobra.max())
        if vale.sum() > 2:
            c = np.degrees(np.angle(np.exp(1j * np.radians(aponta)).mean()))
            P[f'joelho_abre_{l}'], P[f'joelho_gira_{l}'] = float(c), _faixa((aponta - c + 180) % 360 - 180)
            e = np.einsum('nji,nj->ni', R[f'joelho_{l}'][vale], _unit(n[vale]))
            P[f'joelho_eixo_{l}'] = float(np.percentile(_ang(e, np.broadcast_to(_unit(e.mean(0)), e.shape)), 90))
        P[f'canela_torce_{l}'] = _roda(_torce(R[f'joelho_{l}'], R[f'pe_{l}'], _unit(b - m)))
        d = m - a
        P[f'coxa_frente_{l}'] = _faixa(_abre(f_(d), -d[:, 2]))
        P[f'coxa_lado_{l}'] = _faixa(np.degrees(np.arcsin(np.clip(s * l_(_unit(d)), -1, 1))))
        L = np.linalg.norm(E.bind[o[f'coxa_{l}'], :3, 3] - E.bind[o[f'joelho_{l}'], :3, 3]) + np.linalg.norm(E.bind[o[f'joelho_{l}'], :3, 3] - E.bind[o[f'pe_{l}'], :3, 3])
        r = np.linalg.norm(b - a, axis=1) / L
        P[f'alcance_min_{l}'], P[f'alcance_max_{l}'] = float(r.min()), float(r.max())
        if f'dedo_{l}' in p:
            t = p[f'dedo_{l}'] - b
            chato = np.linalg.norm(t[:, :2], axis=1) > .6 * np.linalg.norm(t, axis=1)      # pé em pé não aponta para lado nenhum
            if chato.sum() > 2:
                P[f'pe_aponta_{l}'] = float(np.degrees(np.angle(np.exp(1j * np.arctan2(s * l_(t), f_(t)))[chato].mean())))
            P[f'pe_inclina_{l}'] = _faixa(np.degrees(np.arcsin(np.clip(_unit(t)[:, 2], -1, 1))))
        P[f'estica_perna_{l}'] = float(max(tam[f'coxa_{l}'].max(), tam[f'canela_{l}'].max()))

        a, m, b = p[f'ombro_{l}'], p[f'cotovelo_{l}'], p[f'mao_{l}']
        dobra = _ang(m - a, b - m); vale = dobra > 15
        B[f'cotovelo_dobra_{l}'] = _faixa(dobra)
        if vale.sum() > 2:
            e = np.einsum('nji,nj->ni', R[f'cotovelo_{l}'][vale], _unit(np.cross(m - a, b - m)[vale]))
            B[f'cotovelo_eixo_{l}'] = float(np.percentile(_ang(e, np.broadcast_to(_unit(e.mean(0)), e.shape)), 90))
        d = _unit(np.einsum('nji,nj->ni', R['pescoco'], b - a))
        B[f'braco_varre_{l}'] = float(np.degrees(np.arccos(np.clip((d @ d.T).min(), -1, 1))))
        B[f'antebraco_torce_{l}'] = _roda(_torce(R[f'cotovelo_{l}'], R[f'mao_{l}'], _unit(b - m)))
        B[f'atraso_mao_{l}'] = _atraso(a - p['quadril'], b - a, fps, ciclo)
        B[f'estica_braco_{l}'] = float(max(tam[f'braco_{l}'].max(), tam[f'antebraco_{l}'].max()))
    x = l_(p['pe_l'] - p['pe_r']) / alt * 100
    P['separa_pes'], P['cruza_pes'] = float(x.mean()), float(x.min())

    om = p['ombro_l'] - p['ombro_r']; t = p['pescoco'] - p['quadril']
    bg, pg = _abre(q[:, 1], q[:, 0]), _abre(om[:, 1], om[:, 0])
    T['bacia_gira'], T['peito_gira'], T['torcao'] = _faixa(bg), _faixa(pg), _faixa(pg - bg)
    T['bacia_tomba'] = _faixa(np.degrees(np.arcsin(np.clip(_unit(q)[:, 2], -1, 1))))
    up = np.einsum('nij,j->ni', R['quadril'], orto(E.bind[o['quadril']]).T @ [0, 0, 1.])
    T['bacia_inclina'] = _faixa(_abre(f_(up), up[:, 2]))
    v1, v2 = np.gradient(bg), np.gradient(pg)
    T['contra_giro'] = float(np.corrcoef(v1, v2)[0, 1]) if min(np.ptp(v1), np.ptp(v2)) > .3 else np.nan
    i = _abre(f_(t), t[:, 2])
    T['tronco_inclina'], T['tronco_varre'] = float(np.median(i)), _faixa(i)
    T['tronco_estica'], T['tronco_encolhe'] = float(tam['tronco'].max()), float(tam['tronco'].min())
    T['encolhe_que_fica'] = encolhe_que_fica(tam['tronco'])
    T['sobe_bacia'], T['altura_bacia'] = _faixa(p['quadril'][:, 2]) / alt * 100, float(p['quadril'][:, 2].mean() / alt * 100)
    T.update(_queda(p['quadril'][:, 2] / alt * 100, fps))
    T['atraso_peito'] = _atraso(p['quadril'] - p['quadril'].mean(0), p['pescoco'] - p['pescoco'].mean(0), fps, ciclo)
    v = np.linalg.norm(np.diff(np.stack([p[k] for k in ('mao_l', 'mao_r', 'pescoco', 'pe_l', 'pe_r')], 1), axis=0), axis=2).mean(1)
    T['pico_por_media'] = float(np.percentile(v, 97) / max(v.mean(), 1e-6)) if v.mean() > 1e-4 else np.nan

    rel = np.swapaxes(R['pescoco'], 1, 2) @ R['cabeca']; rel = rel @ rel[0].T
    C['cabeca_gira'] = float(np.degrees(np.arccos(np.clip((np.trace(rel, axis1=1, axis2=2) - 1) / 2, -1, 1))).max())
    h = np.einsum('nij,j->ni', R['cabeca'], orto(E.bind[o['cabeca']]).T @ [0, -1., 0])
    C['cabeca_inclina'] = _faixa(np.degrees(np.arcsin(np.clip(h[:, 2], -1, 1))))
    C['atraso_cabeca'] = _atraso(p['pescoco'], p['cabeca'], fps, ciclo)

    K = []
    for c in cadeias_soltas(E, o):
        x = W[:, c][..., :3, 3]
        gomos = np.linalg.norm(np.diff(x, axis=1), axis=2).sum(1); rep = np.linalg.norm(np.diff(E.bind[c][:, :3, 3], axis=0), axis=1).sum()
        if gomos.max() < .05 or rep < .05:                                  # encolhida: escondida neste clipe
            continue
        pai = max(E.pai[c[0]], 0); Rp, op = orto(W[:, pai]), W[:, pai, :3, 3]
        loc = np.einsum('nji,nkj->nki', Rp, x - op[:, None])
        a_, b_ = loc[:, 1] - loc[:, 0], loc[:, -1] - loc[:, -2]
        anda = lambda u: float(np.degrees(np.arccos(np.clip((_unit(u) @ _unit(u).T).min(), -1, 1))))
        K.append(dict(atraso_ponta=_atraso(_unit(a_), _unit(b_), fps, ciclo), ponta_por_base=min(20., anda(b_) / max(1., anda(a_))), dobra_cadeia=_faixa(_ang(a_, b_)), estica_cadeia=float(gomos.max() / rep)))
    if K:
        with np.errstate(all='ignore'):
            S = {k: float(np.nanmedian([c[k] for c in K])) if any(np.isfinite(c[k]) for c in K) else np.nan for k in K[0]}
    return {r: {k: (round(float(v), 3) if np.isfinite(v) else None) for k, v in d.items()} for r, d in dict(pernas=P, tronco=T, bracos=B, cabeca=C, soltas=S).items() if d}


def nota(prop):
    if prop in ('tronco_estica', 'tronco_encolhe'):
        return NOTA['razao']
    return NOTA[next(u for k, u in UNIDADE if prop.startswith(k))]


def ler(proj, abre, clipes, modelo='principal', E=None):
    """{clipe curto: medir()}. Clipe que não existe nesta versão fica de fora."""
    E = E or Esqueleto(abre(proj.rel(modelo, 'skl')))
    r, poses, o = {}, {}, arcos.achar(E)
    ritmos = {}
    grafo_declarado = proj.modelos()[modelo].get('bin_anim')
    if grafo_declarado:
        b = abre(proj.rel(modelo, 'bin_anim'))
        ritmos = grafo._ritmos(str(b), b.stat().st_mtime_ns)
    for c, rel in clipes.items():
        f = abre(rel)
        if f.exists():
            T, R, S, fps = fm.ler_anm(f, E.sk)[:4]
            r[c] = medir(E, E.fk(T, R, S), ritmos.get(fm.hash_caminho(rel.lower()), 30.) if grafo_declarado else fps)
            poses[c] = np.asarray(R, float)
    if o:
        for c, d in trocas(E, poses, o).items():
            if d and r[c]:
                r[c]['troca'] = d
    return r


def curtos(proj, pedidos=None, modelo='principal'):
    """{nome curto: caminho}; sem `pedidos`, todos."""
    A = proj.anims(modelo)
    return {c: A[proj.nome_anim(c, modelo)] for c in pedidos} if pedidos else proj.curtos(modelo)


def linhas(v):
    """{'pernas.joelho_abre_l': 3.2, ...}"""
    return {f'{r}.{k}': x for r, d in (v or {}).items() for k, x in d.items() if x is not None}


def pioras(riot, antes, agora, folga=1.5):
    """O que é ruim em si e cresceu além da original e da partida. -> [(medida, riot, antes, agora, quanto)]"""
    R, A, N = linhas(riot), linhas(antes), linhas(agora)
    r = [(k, R[k], A[k], N[k], p) for k in R.keys() & A.keys() & N.keys() if (p := piora(k.split('.', 1)[1], R[k], A[k], N[k])) > folga + 1e-9]
    return [(*x[:4], round(x[4], 1)) for x in sorted(r, key=lambda x: -x[4])]


def regioes(r):
    return ([r, *LIGADAS[r]] if r != 'corpo' else list(LIGADAS['corpo'])) + ['troca']


def escrever(clipe, V, regs, tudo=False):
    nomes = list(V)
    s = [f'## {clipe}', '', '| propriedade | ' + ' | '.join(nomes) + ' | o que é |', '|---' * (len(nomes) + 2) + '|']
    L = {v: linhas(x) for v, x in V.items()}
    for k in sorted({k for x in L.values() for k in x}, key=lambda k: (regs.index(k.split('.')[0]) if k.split('.')[0] in regs else 99, k)):
        reg, prop = k.split('.', 1)
        if reg not in regs:
            continue
        a, b = L['riot'].get(k), L['nova'].get(k)
        longe = a is not None and b is not None and abs(a - b) / nota(prop)
        if not tudo and (longe is False or longe < 1) and prop[-2:] == '_r':
            continue
        s.append(f'| {"**" if longe and longe >= 2 else ""}{k}{"**" if longe and longe >= 2 else ""} | ' + ' | '.join('–' if L[v].get(k) is None else f'{L[v][k]:g}' for v in nomes) + f' | {DIZ.get(prop.removesuffix("_l").removesuffix("_r"), "")} |')
    return '\n'.join(s) + '\n'


def comando(proj, a):
    """./f funcional NOME CLIPE... --regiao pernas: grava trabalho/estrutura/funcional_<clipe>.md e mostra a tabela."""
    clipes = curtos(proj, a.clipes or None, a.modelo)
    D = {v: ler(proj, abre, clipes, a.modelo) for v, abre in versoes(proj, a.modelo).items()}
    regs = regioes(a.regiao)
    d = proj.trabalho / 'estrutura'; d.mkdir(parents=True, exist_ok=True)
    (d / 'funcional.json').write_text(json.dumps(D, ensure_ascii=False), encoding='utf8')
    if not a.clipes:                                                        # visão geral: onde cada clipe mais se afasta do original
        for c in clipes:
            x, y = linhas(D['riot'].get(c)), linhas(D['nova'].get(c))
            m = sorted(((abs(x[k] - y[k]) / nota(k.split('.', 1)[1]), k) for k in x.keys() & y.keys() if k.split('.')[0] in regs), reverse=True)[:a.mostrar]
            print(f'{c:24}' + '; '.join(f'{k} {x[k]:g} -> {y[k]:g}' for u, k in m if u >= 2))
        return
    for c in clipes:
        t = escrever(c, {v: D[v].get(c, {}) for v in D}, regs, a.tudo)
        (d / f'funcional_{c}.md').write_text(t, encoding='utf8')
        print(t)
        if 'recebida' in D and (p := pioras(D['riot'].get(c), D['recebida'].get(c), D['nova'].get(c))):
            print('piorou contra a partida e contra a Riot:', *(f'{k}: Riot {r:g}, antes {x:g}, agora {y:g}' for k, r, x, y, _ in p), sep='\n- ')
    print('\nNúmero longe do original (em negrito) é pista. Abra a imagem do mesmo quadro antes de dizer que é defeito.')
