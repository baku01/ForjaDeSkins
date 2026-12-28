"""Deformação no tempo: quando uma curva sai do repouso, por quanto tempo, quando volta e o que veio depois. Domínio puro: curvas e matrizes entram, números saem.

Tudo sai no mesmo formato, o EPISÓDIO: um trecho em que o desvio passa de `entrada` e só termina ao voltar a `saida` (histerese, `DETECTOR`).
  regiao, tipo       de quem e de que propriedade é a curva. Só se liga compressão a extensão com as duas iguais
  inicio, pico, fim  quadros inteiros a partir de 0, `fim` incluído. Em ciclo o trecho pode cruzar a emenda: `emenda` True, `fim` menor que `inicio`, e `trechos` traz os pedaços em ordem
  recuperacao        primeiro quadro de volta ao repouso; None se o clipe acaba antes, se o dado some logo depois de `fim` ou se a curva inverte sem parar no repouso (`inverte`)
  picos              todos os picos que se destacam, com `proeminencias`; num platô, o quadro do meio (`plato` = [primeiro, último])
  inicio_ms, pico_ms desde o quadro 0. Com `ancora`, também `inicio_da_ancora_ms` e `pico_da_ancora_ms`
  duracao_ms         cada amostra cobre 1/fps: quadros 3 a 5 a 30 por segundo são 100 ms
  fase               onde o pico cai DENTRO do episódio, 0 a 1; `fase_do_clipe` é no clipe inteiro
  intensidade        o desvio no pico, com sinal; `direcao` +1 ou -1
  integral           soma do desvio no tempo, com sinal (unidade x segundo); `tempo_acima_ms`: acima de `entrada`; `meia_altura_ms`: acima da metade do pico
  incerteza_ms       o que a amostragem não distingue em cada tempo
  candidato          um quadro só, ou pico no nível do ruído: olhar, não concluir. `motivos` diz por quê
  inicio_aberto, fim_aberto   o episódio já vinha, ou não acabou, na borda do clipe ou numa lacuna: início e duração são só o que se viu

`entrada` e `saida` estão na unidade da curva e são de quem chama. O ruído da própria curva (None se ela é curta demais para dizer) nunca apaga um episódio: só marca `candidato` e exige mais destaque de um pico secundário.
Nenhum limite depende de campeão, e nada aqui diz se a deformação é boa.
"""
import numpy as np
from .. import medidas
from ..esqueleto import orto, quat, unit

DETECTOR = 'histerese/2'
LACUNA = 0  # nenhuma recuperação nem duração presumida durante uma oclusão
EPS = 1e-9
EMPATE = 1e-6  # fração do pico (e valor absoluto mínimo): as posições são float32, e uma diferença menor que isto não diz qual quadro é o mais alto
# propriedade: (repouso, entrada, saida, unidade). 5% e 8 graus são o que já se nota (`funcional.NOTA`)
LIMIARES = {**{k: (1., .05, .025, 'razao') for k in ('escala', 'soma', 'corda', 'comprimento')},
            **{k: (0., 8., 4., 'graus') for k in ('local_graus', 'global_graus', 'torcao_graus', 'flexao_graus', 'curvatura_desvio')}}


# ------------------------------------------------------------------ o detector
def ruido(x):
    """Desvio-padrão do que treme de um quadro para o outro, pela mediana das quartas diferenças: reta, platô, balanço liso e evento isolado quase não contam.
    None com menos de 12 delas: em curva tão curta um evento e um tremor são a mesma coisa."""
    d = np.diff(np.asarray(x, float), 4)
    d = np.abs(d[np.isfinite(d)])
    return float(1.4826 * np.median(d) / np.sqrt(70)) if len(d) >= 12 else None


def empate(alto):
    """Quanto um valor pode ficar abaixo de `alto` e ainda empatar com ele."""
    return EMPATE * np.maximum(1., np.abs(alto))


def _periodo(x):
    """Amostras distintas de um ciclo: o último quadro costuma repetir o primeiro."""
    a, b = x[0], x[-1]
    return len(x) - 1 if a == b or np.isnan(a) and np.isnan(b) or abs(a - b) <= max(1e-6, 2e-3 * np.nanmax(np.abs(x))) else len(x)


def _corte(x, saida):
    """Quadro por onde abrir o ciclo sem partir um episódio: no repouso, na troca de sinal ou na maior lacuna. None: nunca volta ao repouso."""
    calmo = np.flatnonzero(np.abs(x) <= saida + EPS)
    if len(calmo):
        return int(calmo[0]), True
    vira = np.flatnonzero(x * np.roll(x, 1) < 0)
    if len(vira):
        return int(vira[0]), False
    nada = np.isnan(x)
    comeco = np.flatnonzero(nada & ~np.roll(nada, 1))
    tamanho = [next(k for k in range(1, len(x) + 1) if not nada[(i + k) % len(x)]) for i in comeco]
    return (int(comeco[int(np.argmax(tamanho))]), False) if tamanho and max(tamanho) > LACUNA else (None, False)


def _trechos(x, entrada, saida):
    """[(primeiro, último, direção, recuperação ou None, inverte)] em índices de `x`."""
    r, dono, a, z = [], 0, 0, 0
    for i, v in enumerate(x):
        if np.isnan(v):
            if dono and i - z > LACUNA:
                r.append((a, z, dono, None, False))
                dono = 0
            continue
        if dono:
            if dono * v > saida + EPS:
                z = i
                continue
            viu, calmo = i == z + 1, abs(v) <= saida + EPS             # com lacuna entre o último ativo e este, não se sabe quando voltou
            r.append((a, z, dono, i if viu and calmo else None, viu and not calmo))
            dono = 0
        if abs(v) >= entrada - EPS:
            dono, a, z = 1 if v > 0 else -1, i, i
    return r + ([(a, z, dono, None, False)] if dono else [])


def _picos(y, minimo):
    """[(meio, primeiro, último, proeminência)] dos picos de `y` (positivo, NaN nas lacunas), contra zero fora do trecho. O mais alto entra sempre."""
    q = np.flatnonzero(np.isfinite(y))
    v, perto = y[q], max(1e-6, 2e-3 * np.nanmax(y))
    topo, r, i = int(np.flatnonzero(v >= v.max() - empate(v.max()))[0]), [], 0
    while i < len(v):
        j = i
        while j + 1 < len(v) and abs(v[j + 1] - v[i:j + 1].max()) <= perto:
            j += 1
        alto = v[i:j + 1].max()
        if (i == 0 or v[i - 1] < alto) and (j == len(v) - 1 or v[j + 1] < alto):
            lados = []
            for lado in (v[:i][::-1], v[j + 1:]):
                maior = np.flatnonzero(lado > alto)
                lados.append(float(lado[:maior[0]].min(initial=alto)) if len(maior) else 0.)
            p = float(alto - max(lados))
            if p >= minimo or i <= topo <= j:
                maxima = np.flatnonzero(v[i:j + 1] >= alto - empate(alto)) + i
                r.append((int(q[maxima[(len(maxima) - 1) // 2]]), int(q[i]), int(q[j]), p))
        i = j + 1
    return r


def _n(x):
    return round(float(x), 6)


def episodios(sinal, fps, *, regiao, tipo, entrada=.05, saida=.025, ciclo=False, ancora=None):
    """Os episódios de uma curva. `sinal`: desvio com sinal em torno de zero, um valor por quadro, NaN onde não há medida. `ancora`: dict(ms, origem) do evento de referência. -> [dict], em ordem de início"""
    x = np.array([np.nan if v is None else v for v in sinal] if isinstance(sinal, (list, tuple)) else sinal, float)
    if x.ndim != 1:
        raise ValueError('episodios: a curva tem um valor por quadro')
    if not np.isfinite(fps) or fps <= 0:
        raise ValueError(f'episodios: fps inválido, {fps!r}')
    if not (np.isfinite([entrada, saida]).all() and 0 <= saida < entrada):
        raise ValueError('episodios: use 0 <= saida < entrada, na unidade da curva')
    if ancora is not None and not (isinstance(ancora, dict) and np.isfinite(ancora.get('ms', np.nan)) and str(ancora.get('origem') or '').strip()):
        raise ValueError('episodios: ancora é dict(ms=número, origem=texto)')
    x = np.where(np.isfinite(x), x, np.nan)
    if not (np.abs(x) >= entrada - EPS).any():                          # nan não passa: sem dado também não há episódio
        return []
    ms, treme = 1000 / fps, ruido(x)
    ciclo = bool(ciclo) and len(x) >= 4
    P = _periodo(x) if ciclo else len(x)
    x = x[:P]
    corte, repousa = _corte(x, saida) if ciclo else (0, False)
    preso = ciclo and corte is None                                     # ciclo que nunca volta: não há emenda por onde abrir
    k = corte or 0
    z = x[(k + np.arange(P + int(ciclo and repousa))) % P]              # reaberto no repouso, que fecha a volta e dá a recuperação do último
    destaque, r = max(saida, 3 * (treme or 0)), []
    T = _trechos(z, entrada, saida)
    for j, (a, b, d, volta, inverte) in enumerate(T):
        inverte = bool(inverte or ciclo and corte is not None and not repousa and b == P - 1 and d * z[0] < 0)      # o último do ciclo dá no primeiro
        vao = z[T[j - 1][1] + 1:a] if j else np.r_[z[:a], z[T[-1][1] + 1:] if ciclo else []]
        y = d * z[a:b + 1]
        medidos, buracos = np.isfinite(y), np.flatnonzero(np.isnan(y))
        L = _picos(y, destaque)
        alto = float(np.nanmax(y))
        empatados = [p for p in L if np.nanmax(y[p[1]:p[2] + 1]) >= alto - empate(alto)]
        meio, p0, p1, _ = min(empatados, key=lambda p: (k + a + p[0]) % P if ciclo else p[0])      # no empate, o primeiro do relógio do clipe, e não o que o arredondamento escolher
        quadro = lambda i: int((k + i) % P)
        borda = lambda i: preso or not ciclo and not 0 <= i < P or 0 <= i < len(z) and np.isnan(z[i])
        n, i0, i1 = b - a + 1, quadro(a), quadro(b)
        emenda = ciclo and i1 < i0
        abre, fecha = bool(borda(a - 1)), bool(volta is None and not inverte and borda(b + 1))
        constante = n == P and float(np.nanmax(y) - np.nanmin(y)) <= max(1e-6, 2e-3 * alto)
        motivos = [m for m, ha in (('um quadro só', medidos.sum() == 1), ('pico no nível do ruído da curva', alto < 3 * (treme or 0)), ('constante no clipe inteiro: não há evento no tempo', constante)) if ha]
        e = dict(id=f'{regiao}:{tipo}:{i0}:{"+" if d > 0 else "-"}', regiao=regiao, tipo=tipo, inicio=i0, pico=quadro(a + meio), fim=i1, recuperacao=None if volta is None else quadro(volta),
                 picos=[quadro(a + p[0]) for p in L], proeminencias=[_n(p[3]) for p in L], plato=[quadro(a + p0), quadro(a + p1)],
                 inicio_ms=_n(i0 * ms), pico_ms=_n(quadro(a + meio) * ms), duracao_ms=_n(n * ms), recuperacao_ms=None if volta is None else _n((volta - a - meio) * ms),
                 fase=_n(meio / max(n - 1, 1)), fase_do_clipe=_n(quadro(a + meio) / max(P - 1, 1)), intensidade=_n(d * alto), direcao=d,
                 tempo_acima_ms=_n((y >= entrada - EPS).sum() * ms), meia_altura_ms=_n((y >= alto / 2).sum() * ms), integral=_n(d * np.nansum(y) / fps),
                 incerteza_ms=dict(inicio=_n(ms), pico=_n(max(ms / 2, (p1 - p0) * ms / 2)), duracao=_n(ms)), candidato=bool(motivos), motivos=motivos, constante=bool(constante),
                 inicio_aberto=abre, fim_aberto=fecha, inverte=inverte, emenda=bool(emenda), trechos=[[i0, P - 1], [0, i1]] if emenda else [[i0, i1]], lacunas=[quadro(a + int(i)) for i in buracos],
                 lacuna_antes=bool(np.isnan(vao).any()), limiares=dict(entrada=float(entrada), saida=float(saida), ruido=None if treme is None else _n(treme), destaque=_n(destaque)),
                 detector=DETECTOR, fps=float(fps), quadros=P, ciclo=ciclo)
        if ancora is not None:
            e |= dict(ancora=dict(ms=float(ancora['ms']), origem=str(ancora['origem'])), inicio_da_ancora_ms=_n(i0 * ms - ancora['ms']), pico_da_ancora_ms=_n(quadro(a + meio) * ms - ancora['ms']))
        r.append(e)
    return sorted(r, key=lambda e: e['inicio'])


def ligar(L):
    """Compressão que vira extensão, e o contrário. Só entre episódios seguidos da MESMA região e propriedade, sem lacuna no meio e com o segundo começando dentro da duração do mais longo dos dois.

    -> [dict(regiao, tipo, de, para (ids), ordem, intervalo_ms, razao, evidencia)]. Proximidade no tempo é evidência de sequência, não de causa."""
    r, grupos = [], {}
    for e in L:
        parte = tuple(e.get(k) for k in ('lado', 'osso', 'cadeia', 'ilha', 'face', 'submalha'))
        grupos.setdefault((e['regiao'], e['tipo'], e['detector'], e['fps'], e['quadros'], e['ciclo'], parte), []).append(e)
    for (regiao, tipo, _, fps, P, ciclo, _), G in grupos.items():
        G = sorted(G, key=lambda e: e['inicio'])
        for a, b in [*zip(G, G[1:]), *([(G[-1], G[0])] if ciclo and len(G) > 1 else [])]:
            vao = (b['inicio'] - a['fim'] - 1) % P if ciclo else b['inicio'] - a['fim'] - 1
            limite = max(a['duracao_ms'], b['duracao_ms'])
            if a['direcao'] == b['direcao'] or a['candidato'] or b['candidato'] or a['fim_aberto'] or b['inicio_aberto'] or b['lacuna_antes'] or vao * 1000 / fps > limite + EPS:
                continue
            nome = {1: 'extensao', -1: 'compressao'}
            r.append(dict(regiao=regiao, tipo=tipo, de=a['id'], para=b['id'], ordem=f'{nome[a["direcao"]]}>{nome[b["direcao"]]}', intervalo_ms=_n(vao * 1000 / fps), razao=_n(abs(b['intensidade'] / a['intensidade'])),
                          evidencia=dict(quadros=[a['fim'], b['inicio']], limite_ms=limite, incerteza_ms=_n(1000 / fps))))
    return r


def trocas(estados, fps, *, regiao, tipo='material', repouso=None, ciclo=False, ancora=None):
    """Troca de estado (material, submesh visível, textura) no formato comum: um episódio por trecho fora do estado de `repouso`. `estados`: um valor por quadro, None onde não se sabe. Sem `repouso`, o do primeiro quadro conhecido.

    `intensidade` é 1 (trocou) e `estado`/`de` dizem para qual e de qual."""
    vistos = [e for e in estados if e is not None]
    if not vistos:
        return []
    repouso, r = vistos[0] if repouso is None else repouso, []
    for nome in dict.fromkeys(e for e in vistos if e != repouso):
        x = [np.nan if e is None else float(e == nome) for e in estados]
        for e in episodios(x, fps, regiao=regiao, tipo=tipo, entrada=.5, saida=.25, ciclo=ciclo, ancora=ancora):
            antes = next((estados[i] for i in range(e['inicio'] - 1, -1, -1) if estados[i] is not None), estados[e['quadros'] - 1] if e['ciclo'] else None)
            r.append(e | dict(id=f'{e["id"]}:{nome}', estado=nome, de=antes, repouso=repouso, unidade='estado'))
    return sorted(r, key=lambda e: e['inicio'])


# ------------------------------------------------------------------ giro dos ossos
def continuo(q):
    """Quatérnios (n, ..., 4) sem troca de sinal entre quadros: q e -q são o mesmo giro, e o salto entre eles não é movimento. Começa com w >= 0."""
    q = np.array(q, float)
    q[0] *= np.where(q[0][..., 3:] < 0, -1, 1)
    if len(q) > 1:
        s = np.where((q[1:] * q[:-1]).sum(-1) < 0, -1., 1.)
        q[1:] *= np.cumprod(s, axis=0)[..., None]
    return q


def na_pose(graus, ver=None):
    """Ângulo contínuo -> o que a pose mostra: distância até o repouso pelo lado curto, de 0 a 180, com o sinal do lado para onde o giro foi (passando de 180 ele continua o mesmo). 360 e 0 são a mesma pose, e quantas voltas houve não se lê nela.

    A volta dada fora de vista não conta: cada trecho de `ver` (n,) recomeça na volta mais perto do repouso. nan fora dele. Vai a 180 e desce, sem trocar de sinal no meio do giro."""
    x = np.array(graus, float)
    if ver is not None:
        x[~np.asarray(ver, bool)] = np.nan
    ok = np.isfinite(x)
    for i in np.flatnonzero(ok & ~np.r_[False, ok[:-1]]):
        j = i + (int((~ok[i:]).argmax()) if not ok[i:].all() else len(x) - i)
        x[i:j] = np.unwrap(x[i:j], period=360)                          # mais de 180 num quadro é o outro lado do mesmo giro
        x[i:j] -= 360 * np.round(x[i] / 360)
    resto = np.abs(x) % 360
    return np.copysign(np.minimum(resto, 360 - resto), x)


def _escala(E, W, ossos):
    return np.cbrt(np.abs(np.linalg.det(W[:, ossos, :3, :3]) / np.linalg.det(E.bind[ossos, :3, :3])))


def nomes(E):
    """O nome de cada osso, sem repetição: o segundo de mesmo nome vira 'Nome#índice'. É a chave de `rotacoes`."""
    vistos, r = set(), []
    for i, x in enumerate(E.nomes):
        r.append(f'{x}#{i}' if x in vistos else x)
        vistos.add(x)
    return r


def _omega(W, i, R=None):
    """Velocidade angular de um osso no espaço do modelo, por passo: (n-1, 3), em radianos por quadro. `R`: o giro dele, se já foi separado da escala."""
    R = orto(W[:, i]) if R is None else R
    return np.einsum('nij,nj->ni', R[:-1], medidas._giro(quat(R)[:, None])[:, 0])


def _no_quadro(v, n):
    """Do passo para o quadro: média dos dois passos vizinhos, que não atrasa a curva meio quadro. Nas bordas, o único passo que há."""
    return np.zeros((n, *v.shape[1:])) if not len(v) else np.concatenate([v[:1], (v[1:] + v[:-1]) / 2, v[-1:]])


def eixo_comum(E, W, ossos, giros=None):
    """O eixo do modelo em torno do qual estes ossos mais giram, juntos. O sinal é fixo (a maior componente é positiva): sem um eixo só, girar junto e contra-girar têm o mesmo módulo. -> (3,)"""
    w = np.concatenate([_omega(W, i) if giros is None else giros[i] for i in ossos]) if len(W) > 1 and len(ossos) else np.zeros((0, 3))
    if not len(w) or not np.isfinite(w).all() or np.abs(w).max() < 1e-6:
        return np.array([0., 0., 1.])
    e = np.linalg.svd(w, full_matrices=False)[2][0]
    return e * (1. if e[np.abs(e).argmax()] > 0 else -1.)


def _abaixo(E):
    """Quantos ossos há de cada um para baixo, contando ele."""
    r = np.ones(len(E.pai), int)
    for i in reversed(E.ordem):
        if E.pai[i] >= 0:
            r[E.pai[i]] += r[i]
    return r


def eixo_do_osso(E, i, abaixo=None):
    """Direção anatômica do osso no referencial dele em repouso: até o filho com mais ossos abaixo; na ponta, a do pai até ele. None sem comprimento."""
    pai, abaixo = np.asarray(E.pai), _abaixo(E) if abaixo is None else abaixo
    P, filhos = E.bind[:, :3, 3], [int(f) for f in np.flatnonzero(pai == i) if np.linalg.norm(E.bind[f, :3, 3] - E.bind[i, :3, 3]) > 1e-4]
    v = P[max(filhos, key=lambda f: (abaixo[f], np.linalg.norm(P[f] - P[i])))] - P[i] if filhos else P[i] - P[pai[i]] if pai[i] >= 0 else np.zeros(3)
    return unit(orto(E.bind[i][None])[0].T @ v) if np.linalg.norm(v) > 1e-4 else None


def rotacoes(E, W, fps, ossos):
    """{nome do osso: {curva: (n,)}}, contra a pose de repouso. NaN com o osso escondido (escala abaixo de 1%) ou sem resposta.

    local_graus     giro contra o pai; global_graus: contra o modelo. Quatérnio contínuo: vai de 0 a 360 sem dobrar em 180, e por isso depende do caminho: 360 é a pose de 0. Para comparar poses, `na_pose`
    passo_graus     o giro local de um quadro para o seguinte, pelo lado curto, no quadro de chegada (0 no primeiro). A soma é o caminho andado, que não é ângulo de pose nenhuma
    torcao_graus    a parte do giro local em torno do eixo anatômico, com sinal e sem salto, voltas incluídas; flexao_graus: quanto esse eixo saiu do lugar, 0 a 180
    velocidade_graus_s           giro global em torno do `eixo_comum` a todos os `ossos` do pedido, com sinal: peça juntos os que vai comparar
    velocidade_propria_graus_s   a mesma, descontado o pai; velocidade_total_graus_s: o módulo, em torno de qualquer eixo
    escala          tamanho contra o repouso (raiz cúbica do volume)"""
    ossos, W, n, r = [int(i) for i in ossos], np.asarray(W, float), len(W), {}
    todos = sorted({*ossos, *(int(E.pai[i]) for i in ossos if E.pai[i] >= 0)})
    R = dict(zip(todos, np.moveaxis(orto(W[:, todos]), 1, 0))) if todos else {}      # cada osso é pai de vários: uma conta só
    giros = {i: _omega(W, i, x) for i, x in R.items()}
    comum, abaixo, chave = eixo_comum(E, W, ossos, giros), _abaixo(E), nomes(E)
    for i in ossos:
        pai, eixo = int(E.pai[i]), eixo_do_osso(E, i, abaixo)
        G, g0 = R[i], orto(E.bind[i][None])[0]
        A, a0 = (R[pai], orto(E.bind[pai][None])[0]) if pai >= 0 else (np.tile(np.eye(3), (n, 1, 1)), np.eye(3))
        D = (a0.T @ g0).T @ (np.swapaxes(A, 1, 2) @ G)                  # giro local, no referencial do próprio osso em repouso
        ql, qg = continuo(quat(D)), continuo(quat(G @ g0.T))
        angulo = lambda q: np.degrees(2 * np.arctan2(np.linalg.norm(q[:, :3], axis=1), q[:, 3]))
        torce = dobra = np.full(n, np.nan)
        if eixo is not None:
            t, w = ql[:, :3] @ eixo, ql[:, 3]
            ha, torce = np.hypot(t, w) > 1e-3, np.full(n, np.nan)       # eixo virado do avesso (180 graus): a torção não existe
            torce[ha] = np.degrees(2 * np.unwrap(np.arctan2(t[ha], w[ha])))
            dobra = np.degrees(np.arctan2(np.linalg.norm(np.cross(D @ eixo, eixo), axis=1), (D @ eixo) @ eixo))
        w = np.degrees(giros[i]) * fps
        proprio = w - np.degrees(giros[pai]) * fps if pai >= 0 else w
        passo = np.r_[0., 2 * np.degrees(np.arctan2(np.linalg.norm(ql[1:] - ql[:-1], axis=1), np.linalg.norm(ql[1:] + ql[:-1], axis=1))) * 2]
        c = dict(local_graus=angulo(ql), passo_graus=passo, global_graus=angulo(qg), torcao_graus=torce, flexao_graus=dobra, velocidade_graus_s=_no_quadro(w @ comum, n), velocidade_propria_graus_s=_no_quadro(proprio @ comum, n),
                 velocidade_total_graus_s=_no_quadro(np.linalg.norm(w, axis=1), n), escala=_escala(E, W, [i])[:, 0])
        some = c['escala'] < .01
        r[chave[i]] = {k: v if k == 'escala' else np.where(some, np.nan, v) for k, v in c.items()}
    return r


def inversoes(v, limiar=None):
    """Quadros em que a velocidade troca de sentido: o primeiro já além de `limiar` do outro lado. Sem `limiar`, 10% do pico da própria curva: tremor em volta de zero não é inversão."""
    v = np.asarray(v, float)
    if not np.isfinite(v).any() or np.nanmax(np.abs(v)) == 0:
        return []
    limiar, lado, r = .1 * np.nanmax(np.abs(v)) if limiar is None else limiar, 0, []
    for i, x in enumerate(v):
        if np.isfinite(x) and abs(x) > limiar:
            s = 1 if x > 0 else -1
            if lado and s != lado:
                r.append(i)
            lado = s
    return r


def relacionar(a, b, fps, volta=None):
    """Duas velocidades com sinal, em torno do MESMO eixo (`rotacoes` com os dois ossos juntos): b acompanha ou contra-gira, e com que atraso?

    -> dict(sentido 'junto', 'contra' ou None, defasagem_ms (+ = b depois), correlacao com sinal, oposto (fração do movimento em sentidos contrários no mesmo instante), inversoes_a, inversoes_b, unidade, motivo).
    `volta`: quadros de um ciclo. Sem pico claro de correlação, sentido e defasagem são None: número nenhum é inventado."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    if a.shape != b.shape or a.ndim != 1:
        raise ValueError('relacionar: duas curvas do mesmo clipe')
    ha = np.isfinite(a) & np.isfinite(b)
    peso = np.abs(a * b)[ha]
    r = dict(sentido=None, defasagem_ms=None, correlacao=None, oposto=_n(peso[(a * b)[ha] < 0].sum() / peso.sum()) if peso.sum() > 0 else None, inversoes_a=inversoes(a), inversoes_b=inversoes(b), unidade='ms', motivo='')
    if not ha.all():
        return r | dict(motivo='lacuna numa das curvas')
    L = [(nome, s, *medidas._defasa(a, s * b, fps, volta)) for nome, s in (('junto', 1), ('contra', -1))]
    L = [x for x in L if x[2] is not None]
    if not L:
        return r | dict(motivo='sem pico claro de correlação')
    melhor = max(x[3] for x in L)
    nome, s, ms, c = min((x for x in L if x[3] >= melhor - .05), key=lambda x: abs(x[2]))      # numa oscilação, contra-girar e atrasar meio ciclo dão a mesma correlação: vale o menor atraso
    return r | dict(sentido=nome, defasagem_ms=float(ms), correlacao=_n(s * c))


# ------------------------------------------------------------------ cadeias
def ramos(E, quais):
    """Os ossos `quais` em cadeias da raiz à ponta, em qualquer esqueleto e sem olhar nome: na bifurcação segue o filho de ramo mais comprido, e os outros abrem cadeia própria.
    Cada osso cai em uma cadeia só. -> [[ossos]]; quem segura a cadeia é `E.pai` do primeiro."""
    filhos, longe = {int(i): [] for i in quais}, {}
    for i in reversed(E.ordem):
        if i in filhos:
            passo = lambda f: longe[f] + float(np.linalg.norm(E.bind[f, :3, 3] - E.bind[i, :3, 3]))
            filhos[i].sort(key=lambda f: (-passo(f), f))
            longe[i] = passo(filhos[i][0]) if filhos[i] else 0.
            if E.pai[i] in filhos:
                filhos[int(E.pai[i])].append(int(i))
    r = []
    for i in E.ordem:
        if i in filhos and (E.pai[i] not in filhos or filhos[int(E.pai[i])][0] != i):
            c = [i]
            while filhos[c[-1]]:
                c.append(filhos[c[-1]][0])
            r.append([int(x) for x in c])
    return r


def cadeia(E, W, ossos):
    """Curvas (n,) de uma cadeia, da raiz à ponta. soma: comprimento pelos gomos contra o repouso; corda: raiz à ponta em linha reta, contra o repouso; retidao: corda sobre soma, 1 = reta;
    curvatura: soma dos ângulos entre gomos, em graus; curvatura_desvio: menos a do repouso; escala: tamanho médio dos ossos. Dobrar muda a corda e a curvatura; esticar muda a soma."""
    ossos = [int(i) for i in ossos]
    if len(ossos) < 2:
        raise ValueError('cadeia: pelo menos dois ossos, da raiz à ponta')
    def forma(X):
        d = np.diff(X, axis=-2)
        u = unit(d)
        dobra = np.degrees(np.arctan2(np.linalg.norm(np.cross(u[..., :-1, :], u[..., 1:, :]), axis=-1), (u[..., :-1, :] * u[..., 1:, :]).sum(-1))).sum(-1)
        return np.linalg.norm(d, axis=-1).sum(-1), np.linalg.norm(X[..., -1, :] - X[..., 0, :], axis=-1), dobra
    (s, c, g), (s0, c0, g0) = forma(np.asarray(W, float)[:, ossos][..., :3, 3]), forma(E.bind[ossos][:, :3, 3])
    ha = s > 1e-5                                                       # recolhida num ponto: escondida, não encolhida
    v = lambda x: np.where(ha, x, np.nan)
    return dict(soma=v(s / s0 if s0 > 1e-6 else np.nan), corda=v(c / c0 if c0 > 1e-6 else np.nan), retidao=v(c / np.maximum(s, 1e-9)), curvatura=v(g), curvatura_desvio=v(g - g0), escala=v(_escala(E, W, ossos).mean(1)))


def arrasto(E, W, fps, ossos):
    """(base, ponta) em comprimentos da cadeia por segundo, por quadro: quanto o osso que segura a cadeia a arrasta, e quanto a ponta se move por conta própria, vista dele."""
    ossos, W, n = [int(i) for i in ossos], np.asarray(W, float), len(W)
    pai, P = int(E.pai[ossos[0]]), W[:, ossos][..., :3, 3]
    comp = float(np.linalg.norm(np.diff(E.bind[ossos][:, :3, 3], axis=0), axis=-1).sum())
    if len(ossos) < 2 or comp < 1e-6:
        raise ValueError('arrasto: cadeia sem comprimento em repouso')
    B = orto(W[:, pai]) if pai >= 0 else np.tile(np.eye(3), (n, 1, 1))
    gira = np.linalg.norm(_omega(W, pai), axis=1) if pai >= 0 else np.zeros(max(n - 1, 0))
    dentro = np.einsum('nji,nj->ni', B, P[:, -1] - P[:, 0])
    anda = lambda x: np.linalg.norm(np.diff(x, axis=0), axis=-1)
    return _no_quadro((gira + anda(P[:, 0]) / comp) * fps, n), _no_quadro(anda(dentro) / comp * fps, n)


def sobra(E, W, fps, ossos, *, ver=None, ciclo=False):
    """A ponta depois que a base para. `ver`: (n,) booleana, quadros em que a cadeia aparece.

    -> dict(valores, base, ponta, conta, motivo). valores: velocidade própria da ponta sobre o pico dela, só onde a base está abaixo de 25% do pico dela (o corte de `persiste_ms`) e já andou;
    nan no resto, porque com a base andando não há sobra a medir. `conta`: quadros à vista. motivo: por que não há nenhum valor, ou ''."""
    base, ponta = arrasto(E, W, fps, ossos)
    if ver is not None:                                                 # a velocidade de um quadro usa os dois vizinhos
        ver = np.asarray(ver, bool)
        ok = ver & np.r_[ver[1:], ver[-1:]] & np.r_[ver[:1], ver[:-1]]
        base, ponta = np.where(ok, base, np.nan), np.where(ok, ponta, np.nan)
    conta = np.isfinite(base) & np.isfinite(ponta)
    r = dict(valores=np.full(len(base), np.nan), base=base, ponta=ponta, conta=conta, motivo='')
    if not conta.any():
        return r | dict(motivo='sem quadro à vista')
    pb, pp = base[conta].max(), ponta[conta].max()
    if pb < .05:
        return r | dict(motivo='a base não se move: o movimento da ponta é dela, não sobra')
    if pp < .05:
        return r | dict(motivo='a ponta anda menos de 5% do comprimento da cadeia por segundo')
    move = conta & (base >= .25 * pb)
    depois = np.maximum.accumulate(move) if not ciclo else np.ones(len(base), bool)
    return r | dict(valores=np.where(conta & ~move & depois, ponta / pp, np.nan), motivo='' if (conta & ~move & depois).any() else 'a base não para enquanto a cadeia aparece')


def residual(E, W, fps, ossos, *, regiao=None, ciclo=False, ancora=None, ver=None, curva=None):
    """Os episódios de `sobra`, de tipo 'residual'. `curva`: o retorno de `sobra`, se já foi feito.

    Vazio se a base não chega a se mover (aí o movimento da ponta é dela, não sobra) ou se a ponta anda menos de 5% do comprimento da cadeia por segundo."""
    s = sobra(E, W, fps, ossos, ver=ver, ciclo=ciclo) if curva is None else curva
    if s['motivo']:
        return []
    x = np.where(s['conta'], np.nan_to_num(s['valores']), np.nan)       # base andando não abre episódio; quadro escondido é lacuna
    pico = lambda k: _n(np.nanmax(s[k]))
    return [e | dict(unidade='fracao do pico da ponta', pico_da_ponta=pico('ponta'), pico_da_base=pico('base'), unidade_dos_picos='comprimentos/s', cadeia=[E.nomes[int(i)] for i in ossos])
            for e in episodios(x, fps, regiao=regiao or E.nomes[int(ossos[0])], tipo='residual', entrada=.25, saida=.125, ciclo=ciclo, ancora=ancora)]
