"""Curvas do visor no relógio original. Só usa a pose recebida, sem abrir o cliente."""
import numpy as np
from . import anatomia, dorso, medidas
from .base import medir as base
from .base.catalogo import categoria
from .esqueleto import suavizar


class _Painel:
    def __init__(self, W, fps):
        if not len(W) or not np.isfinite(fps) or fps <= 0:
            raise ValueError('O visor precisa de quadros e ritmo positivo.')
        self.n, self.fps = len(W), float(fps)
        self.metricas, self.eventos, self.avisos = [], [], []

    def por(self, chave, nome, grupo, unidade, v, origem, descricao='', **onde):
        a = np.asarray(v, float)
        if not a.ndim:
            a = np.full(self.n, a)
        if a.shape != (self.n,):
            raise ValueError(f'{chave}: série fora do relógio original')
        vals = a.tolist() if np.isfinite(a).all() else [x if np.isfinite(x) else None for x in a.tolist()]
        self.metricas.append(dict(id=chave, nome=nome, grupo=grupo, unidade=unidade, valores=vals,
                                  origem=origem, descricao=descricao, **onde))

    def resultado(self):
        return dict(metricas=self.metricas, eventos=self.eventos, avisos=list(dict.fromkeys(self.avisos)))


def _perfil(p, E, W, C, ciclo, acrescenta):
    """Mesma projeção e filtro de percepcao.dorso. Nunca fecha uma ação aberta."""
    X = W[..., :3, 3]
    a = np.full(p.n, np.nan)
    v = a.copy()
    ossos = ''
    origem = 'percepcao.dorso · perfil'
    try:
        col = dorso.costas(E)[0]
        i, j = E.id(col[0]), E.id(col[-1])
    except KeyError:
        from .integral_medidas import _caminho
        i = C.get('quadril')
        j = next((C[k] for k in ('pescoco', 'peito') if i is not None and k in C
                  and C[k] != i and _caminho(E, i, C[k])), None)
        if j is None:
            origem = 'Perfil indisponível'
            p.avisos.append('Sem eixo correspondente entre quadril e pescoço ou peito na hierarquia do esqueleto.')
        else:
            origem = 'percepcao.dorso · estimativa'
            p.avisos.append(f'Dorso não confirmado. Tronco, arco, velocidade e máximo são estimativas pelo eixo '
                            f'{E.nomes[i]} → {E.nomes[j]}. Compare apenas eixos anatômicos equivalentes entre esqueletos.')
    if i is not None and j is not None:
        ossos = f'{E.nomes[i]} → {E.nomes[j]}'
        d = X[:, j] - X[:, i]
        ok = np.isfinite(d).all(1) & (np.hypot(d[:, 1], d[:, 2]) > 1e-8)
        for ini, fim in base._trechos(ok):
            z = d[ini:fim + 1]
            ang = np.degrees(np.unwrap(np.arctan2(-z[:, 1], z[:, 2])))
            volta = ciclo and len(z) == p.n and abs(ang[-1] - ang[0]) < 180
            if volta and acrescenta:
                ang = np.r_[ang, ang[0]]
            y = suavizar(ang, .7, volta)
            a[ini:fim + 1] = y[:len(z)]
            if len(z) > 1:
                vel = np.gradient(np.r_[y[-2], y, y[1]])[1:-1] if volta else np.gradient(y)
                v[ini:fim + 1] = vel[:len(z)] * p.fps
    if not np.isfinite(a).all():
        p.avisos.append('Dorso incompleto ou sem projeção lateral. Arco e máximo indisponíveis.')
    if p.n < 2:
        p.avisos.append('Quadro único, sem velocidade.')
    info = dict(origem=origem, regiao='tronco', osso=ossos)
    p.por('tronco', 'Tronco', 'Dorso', '°', a, descricao='Inclinação de perfil, positiva para a frente. Filtro de 0,7 quadro.', **info)
    p.por('arco', 'Arco', 'Dorso', '°', np.ptp(a), descricao='Máximo menos mínimo da inclinação no clipe.', **info)
    p.por('agora', 'Agora', 'Dorso', '°/s', v, descricao='Velocidade angular com sinal.', **info)
    p.por('maximo', 'Máximo', 'Dorso', '°/s', np.max(np.abs(v)), descricao='Maior módulo da velocidade no clipe.', **info)
    if not np.isfinite(W).all():
        p.avisos.append('Pose não finita. Curvatura e medidas articulares indisponíveis.')
        return
    try:
        curvas = dorso.curvas(E, W)
    except KeyError:
        p.avisos.append('Sem bacia e coluna reconhecidas para medir a curvatura.')
        return
    _episodios(p, curvas['comprimento'] / 100, 'tronco', 'comprimento', ciclo)
    for k, nome in dict(bacia='Bacia', peito='Peito', arco='Curvatura peito − bacia', lado='Inclinação lateral',
                        torce='Torção do peito', comprimento='Comprimento contra repouso').items():
        p.por('dorso:' + k, nome, 'Dorso', '%' if k == 'comprimento' else '°', curvas[k], 'dorso.curvas', regiao='tronco')


def _apoio(p, E, X, C, alt, resumo):
    contatos = {}
    if 'apoio' in resumo:
        pes = X[:, [C['pe_l'], C['pe_r']]] * (100 / alt)
        if resumo['sem_repetir']:
            pes = np.concatenate([pes, pes[:1]])
        base.marcha(pes, p.fps, contatos=contatos)
    if not contatos:
        p.avisos.append('Apoio indisponível sem marcha reconhecida, pés em ciclo e esteira mensurável.')
        return
    p.avisos.append('Apoio estimado pelo tornozelo, pode terminar antes do contato da ponta do pé.')
    for lado, ativo in contatos.items():
        osso = E.nomes[C['pe_l' if lado == 'esquerdo' else 'pe_r']]
        v = np.r_[ativo, ativo[0]][:p.n]
        nome = 'Apoio ' + lado
        p.por('apoio_' + lado, nome, 'Marcha', '0/1', v, 'base.medir.marcha', 'Estimativa pelo tornozelo.', osso=osso, regiao='pe', lado=lado)
        for i, j in base._trechos(v):
            p.eventos.append(dict(nome=nome, inicio=int(i), fim=int(j), grupo='Marcha', osso=osso))


def _episodios(p, curva, regiao, tipo, ciclo):
    from .deformacoes.tempo import episodios
    for e in episodios(curva - 1., p.fps, regiao=regiao, tipo=tipo, ciclo=ciclo):
        sentido = 'Extensão' if e['direcao'] > 0 else 'Compressão'
        nome = f'{sentido} · {regiao}' + (' (candidato)' if e['candidato'] else '')
        for a, b in e['trechos']:
            p.eventos.append(dict(nome=nome, inicio=int(a), fim=int(b), grupo='Extensão articular'))


def _juntas(p, E, W, ciclo):
    from . import integral_medidas as im
    o = im._corpo(E)
    c = im._Coleta(p.n, p.avisos, 'Articulações')
    c.tenta('cinemática', im._cinematica, E, W, o)
    c.tenta('membros', im._membros, E, W, o)
    c.tenta('eixos', im._eixos, E, W, o)
    c.tenta('coordenação', im._coordenacao)
    for x in c.itens:
        k, r, l = x['prop'], x['regiao'], x['lado']
        lado = dict(l='esquerdo', r='direito', c='centro')[l]
        j = k.split('_')[0] + ('_' + l if l != 'c' else '')
        dados = dict(osso=E.nomes[o[j]]) if j in o else {}
        if k.endswith(('_comprimento', '_escala')):
            _episodios(p, x['v'], j, k.split('_')[-1], ciclo)
        unidade = im.UNIDADES[k].replace('graus', '°').replace('/s2', '/s²')
        nome = k.replace('_', ' ') + (' ' + lado if l != 'c' else ' · ' + r)
        p.por(f'junta:{r}:{l}:{k}', nome, 'Articulações', unidade, x['v'] * p.fps ** x['ordem'],
              'integral_medidas', x['metodo'], regiao=r, lado=lado, **dados)


def medir(id, clipe, E, T, R, S, W, fps):
    """Métricas da cena. Cada valor corresponde ao quadro do ANM, mesmo em ciclos sem repetição."""
    from .base.dicionario import MEDIDAS
    p = _Painel(W, fps)
    X, C = W[..., :3, 3], anatomia.corpo_amplo(E)
    alt = base.altura(E, C)
    resumo = {}
    if len(E.infl) and np.isfinite(W).all() and np.isfinite(R).all():
        with np.errstate(divide='ignore', invalid='ignore'):
            resumo = base.clipe(E, W, R, p.fps, categoria(clipe), C, alt)[0]
    else:
        p.avisos.append('Sem influências ou pose incompleta, resumo indisponível.')
    _perfil(p, E, W, C, resumo.get('ciclo'), resumo.get('sem_repetir'))
    ext = [C[k] for k in base.PONTAS if k in C]
    if len(ext) >= 4:
        abertura = np.ptp(X[:, ext, 0], axis=1) * np.ptp(X[:, ext, 2], axis=1) / alt**2
        p.por('abertura', 'Abertura', 'Corpo', 'altura²', abertura, 'base.medir', 'Largura × altura das extremidades, normalizada pelo repouso.')
    else:
        p.avisos.append('Abertura indisponível, menos de quatro extremidades reconhecidas.')
    _apoio(p, E, X, C, alt, resumo)
    if np.isfinite(W).all():
        with np.errstate(divide='ignore', invalid='ignore'):
            _juntas(p, E, W, resumo.get('ciclo', False))
    for k, v in resumo.items():
        if k not in MEDIDAS or not isinstance(v, (int, float)):
            continue
        d = MEDIDAS[k]
        if k == 'n':
            v = p.n
        texto = dict(altura='Altura estimada pelos ossos em repouso.', fps='Ritmo fornecido ao visor.').get(k, d['e'])
        if k == 'strain_max' and resumo.get('strain_onde'):
            texto += ' · ' + resumo['strain_onde']
        p.por('resumo:' + k, k.replace('_', ' '), 'Resumo do clipe', d['unidade'], v, 'base.medir.clipe', 'Valor do clipe inteiro. ' + texto)
    return p.resultado()


def _pecas(p, E, R, W):
    from . import acervo_movimento as am
    rig = am.Rig(E)
    if rig.faltam:
        p.avisos.append('Peças não reconhecidas: ' + ', '.join(rig.faltam))
    if not rig.pecas:
        return
    pose = dict(W=W, R=R)
    s = am._sinais(rig, pose, p.fps)
    canais = dict(extensao=('Extensão da cadeia', 'razão', s['comprimento']),
                  escala=('Escala da ponta', 'razão', s['escala']),
                  alcance=('Alcance', 'comprimentos', np.linalg.norm(s['D'], axis=-1)),
                  velocidade=('Velocidade', 'comprimentos/s', np.linalg.norm(s['v'], axis=-1)),
                  aceleracao=('Aceleração', 'comprimentos/s²', np.linalg.norm(s['a'], axis=-1)))
    for j, eixo in enumerate('xyz'):
        canais[eixo] = ('Ponta ' + eixo.upper(), 'comprimentos', s['D'][..., j])
    # O leitor entrega a pose completa, mas não indica quais trilhas estão no ANM.
    # Usar a cinemática de todas as juntas disponíveis, sem inferir estado de trilha.
    resumo = None
    if 3 <= p.n <= 512 and np.isfinite(R).all():
        disponiveis = (np.linalg.norm(R, axis=-1) > 1e-6).all(0)
        resumo, _ = am._resumir(rig, dict(pose, trilha=disponiveis), p.fps)
    elif p.n > 512:
        p.avisos.append('Resumo por peça omitido acima de 512 quadros pelo custo quadrático do giro.')
    unidades = ('', 'comprimentos', 'comprimentos/s', 'comprimentos/s²', '°', '°', 'razão', 'razão', 'fração', 'ms', 'ms', 'correlação')
    for k, item in enumerate(rig.pecas):
        nome = item['nome']
        onde = dict(regiao=item['tipo'], lado=item['lado'] or 'centro', osso=E.nomes[rig.ponta[k]])
        for chave, (rotulo, u, a) in canais.items():
            v = a[:p.n, k]
            if np.isfinite(v).any():
                p.por(f'peca:{k}:{chave}', f'{nome} · {rotulo}', 'Peças', u, v, 'acervo_movimento',
                      'Ponta no referencial da base. Comprimentos em relação ao repouso.', **onde)
        if resumo is not None:
            for chave, u, valor in zip(am.COLUNAS[1:], unidades[1:], resumo[k, 1:]):
                if np.isfinite(valor):
                    p.por(f'peca:{k}:resumo:{chave}', f'{nome} · {chave}', 'Resumo por peça', u, valor,
                          'acervo_movimento', 'Clipe inteiro, pose completa. ' + am.UNIDADES[chave], **onde)
    for j, (k, i, _) in enumerate(rig.torce):
        item = rig.pecas[k]
        p.por(f'torcao:{k}:{i}', f'Torção · {E.nomes[i]}', 'Peças', '°', s['torcao'][:p.n, j], 'acervo_movimento',
              'Giro axial local desde o quadro zero.', osso=E.nomes[i], regiao=item['tipo'], lado=item['lado'] or 'centro')


def detalhe(id, clipe, E, T, R, S, W, fps):
    """Canais adicionais de peças, transformações locais e posições do modelo, sem reamostrar."""
    from .deformacoes.superficie import _regioes
    p = _Painel(W, fps)
    if np.isfinite(W).all() and np.isfinite(R).all():
        with np.errstate(divide='ignore', invalid='ignore'):
            _pecas(p, E, R, W)
    else:
        p.avisos.append('Pose incompleta, sem medidas por peça.')
    regioes, _ = _regioes(E)
    X = W[..., :3, 3]
    vel = np.linalg.norm(np.diff(X, axis=0), axis=-1) * p.fps
    giro = np.degrees(np.linalg.norm(medidas._giro(R), axis=-1)) * p.fps
    valido = np.linalg.norm(R, axis=-1) > 1e-6
    giro[~(valido[:-1] & valido[1:])] = np.nan
    canais = [('pos', 'Posição', 'm', X, 'FK'), ('t', 'Translação', 'un. do jogo', T, 'ANM local'),
              ('r', 'Quatérnio', 'componente', R, 'ANM local'), ('s', 'Escala', 'razão', S, 'ANM local')]
    for i, (regiao, lado) in enumerate(regioes):
        osso = E.nomes[i]
        onde = dict(regiao=regiao, lado=lado, osso=osso)
        for chave, rotulo, unidade, dados, fonte in canais:
            for j, eixo in enumerate('xyzw'[:dados.shape[-1]]):
                p.por(f'osso:{i}:{chave}:{eixo}', f'{osso} · {rotulo} {eixo.upper()}', 'Ossos', unidade,
                      dados[:, i, j], fonte, **onde)
        for chave, nome, u, a in [('vel', 'Velocidade', 'm/s', vel), ('giro', 'Giro local', '°/s', giro)]:
            p.por(f'osso:{i}:{chave}', f'{osso} · {nome}', 'Ossos', u, np.r_[np.nan, a[:, i]],
                  'FK' if chave == 'vel' else 'ANM local', 'Do quadro anterior ao atual.', **onde)
    return p.resultado()
