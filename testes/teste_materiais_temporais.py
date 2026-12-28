"""Materiais no tempo contra `forja.material_validacao.comparar`: controles saudáveis e um defeito por vez. Tudo sintético, sem cliente nem projeto real.

  .venv/bin/python -B -m testes.teste_materiais_temporais [PASTA]   # com PASTA, grava também o PNG e o laudo de `demonstrar`
"""
import copy
import io
import json
import sys
import tempfile
import contextlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forja import folhas                                                        # noqa: E402

ESTADOS = ('aprovado', 'reprovado', 'inconclusivo')
N = 10


def api():
    from forja import material_validacao                                        # tarde: o módulo nasce em paralelo
    return material_validacao


def _srgb_para_linear(x):
    return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)


def material():
    """Canais diferentes entre si e nada simétrico: troca de canal, de UV ou de máscara tem de aparecer."""
    y, x = np.mgrid[0:16, 0:16] / 15.
    t = np.stack([.2 + .6 * x, .1 + .3 * y, .7 - .4 * x, np.ones_like(x)], -1)
    return dict(vinculos={'corpo': 'pele', 'arma': 'metal'}, shader='sintetico/liso', passe='base', textura=t, espaco='srgb',
                mascara=(x < .25).astype(float), uv=np.array([(0, 0), (1, 0), (1, 1), (.25, .75)], float),
                alfa=[1.] * N, emissao=[.2, .3, .4, .5, .6, .6, .5, .4, .3, .2], cor=[.5] * N, visibilidade=[1.] * N, fps=30.)


def com(**k):
    return material() | k


def ver(atual, referencia=None, **k):
    """Chama a API e confere a forma do retorno e que ela não mexe na entrada."""
    referencia = material() if referencia is None else referencia
    antes = [copy.deepcopy(atual), copy.deepcopy(referencia)]
    r = api().comparar(atual, referencia, **k)
    for a, d in zip(antes, (atual, referencia)):
        assert a.keys() == d.keys() and all(np.array_equal(a[c], d[c], equal_nan=True) if isinstance(a[c], np.ndarray) else repr(a[c]) == repr(d[c]) for c in a), 'comparar alterou a entrada'
    json.dumps(r, allow_nan=False)
    assert r['estado'] in ESTADOS and isinstance(r['motivo'], str) and r['motivo'] and isinstance(r['achados'], list) and 'medidas' in r, r
    for x in r['achados']:
        assert {'propriedade', 'quadros', 'valor', 'unidade', 'limite', 'regiao'} <= set(x), x
        q = x['quadros']
        assert q is None or len(q) == 2 and 0 <= q[0] <= q[1] < N, x
    return r


def reprova(atual, *nomes, referencia=None):
    """Reprovado, e com um achado na propriedade do defeito: reprovar por outro motivo não conta."""
    r = ver(atual, referencia)
    meus = [x for x in r['achados'] if any(n in x['propriedade'] for n in nomes)]
    assert r['estado'] == 'reprovado' and meus, (nomes, r['estado'], r['motivo'], r['achados'])
    return meus


def teste_controle_identico_aprovado():
    r = ver(material())
    assert r['estado'] == 'aprovado' and not r['achados'], r


def teste_controle_copias_e_ordem_das_chaves():
    a = dict(reversed(list(com(textura=material()['textura'].astype(np.float32).astype(float), vinculos={'arma': 'metal', 'corpo': 'pele'}).items())))
    r = ver(a, material() | dict(textura=material()['textura'].astype(np.float32).astype(float)))
    assert r['estado'] == 'aprovado', r


def teste_mascara_independente():
    m = material()['mascara']
    reprova(com(mascara=m[:, ::-1].copy()), 'mascara')                          # mesma área e média, outro lugar


def teste_espaco_de_cor():
    reprova(com(espaco='linear'), 'espaco', 'textura', 'cor')                   # mesmos números lidos em outro espaço


def teste_canais_trocados():
    reprova(com(textura=material()['textura'][..., [2, 1, 0, 3]].copy()), 'textura', 'cor', 'canal')


def _brilho_localizado():
    base = material()['textura'].copy()
    base[..., :3] = .4
    b = base.copy()
    b[..., :3] = .4 - .6 * 16 / (256 - 16)
    b[4:8, 4:8, :3] = 1.
    assert abs(b.mean() - base.mean()) < 1e-12
    return base, b


def teste_brilho_localizado_de_media_igual():
    base, b = _brilho_localizado()
    r = ver(com(textura=base), com(textura=base))
    assert r['estado'] == 'aprovado', r
    reprova(com(textura=b), 'textura', 'brilho', 'emissao', referencia=com(textura=base))


def teste_estalo_de_emissao_com_a_mesma_media():
    e = np.array(material()['emissao'])
    f = e - .5 / (N - 1)
    f[5] = e[5] + .5
    assert abs(f.mean() - e.mean()) < 1e-12
    x = reprova(com(emissao=f.tolist()), 'emissao', 'brilho')
    assert any(q['quadros'] and q['quadros'][0] <= 5 <= q['quadros'][1] for q in x), x


def teste_dois_materiais_trocados():
    x = reprova(com(vinculos={'corpo': 'metal', 'arma': 'pele'}), 'vinculo', 'material')
    onde = ' '.join(f"{q['regiao']} {q['valor']}" for q in x)
    assert 'corpo' in onde and 'arma' in onde, x


def teste_desaparecimento_de_2_quadros():
    v = [1.] * N
    v[4] = v[5] = 0.
    x = reprova(com(visibilidade=v), 'visibilidade')
    assert [q['quadros'] for q in x] == [[4, 5]], x


def teste_alfa_apagado_num_trecho():
    a = [1.] * N
    a[7] = a[8] = 0.
    x = reprova(com(alfa=a), 'alfa')
    assert [q['quadros'] for q in x] == [[7, 8]], x


def teste_curva_de_ativacao_atrasada():
    e = material()['emissao']
    reprova(com(emissao=e[-3:] + e[:-3]), 'emissao')


def teste_uv_espelhada():
    u = material()['uv'].copy()
    u[:, 0] = 1 - u[:, 0]
    reprova(com(uv=u), 'uv')


def teste_shader_e_passe():
    reprova(com(shader='sintetico/outro'), 'shader')
    reprova(com(passe='aditivo'), 'passe')


def teste_nada_medido_nao_aprova():
    assert ver({}, {})['estado'] == 'inconclusivo'
    assert ver({}, material())['estado'] == 'inconclusivo'


def teste_observavel_que_some_nao_aprova():
    """Cada campo presente na referência e ausente na atual: nunca aprovado."""
    ruins = {}
    for campo in material():
        a = material()
        del a[campo]
        r = ver(a)
        if r['estado'] != 'inconclusivo':
            ruins[campo] = r['estado']
    assert not ruins, ruins


def teste_quadro_sem_numero_e_relogio_diferente():
    for k in (dict(visibilidade=[1.] * 4 + [None] * 2 + [1.] * 4), dict(emissao=[float('nan')] * N), dict(emissao=material()['emissao'][:6]), dict(fps=60.), dict(fps=0.)):
        r = ver(com(**k))
        assert r['estado'] != 'aprovado', (k, r)


def teste_medir_projeto_sintetico():
    from teste_cena_validacao import projeto
    with tempfile.TemporaryDirectory() as t, contextlib.redirect_stderr(io.StringIO()):
        p = projeto(Path(t) / 'x')
        antes = {f: f.read_bytes() for f in p.original.rglob('*') if f.is_file()}
        a, b = api().medir_projeto(p, original=True), api().medir_projeto(p)
        assert isinstance(a, dict) and isinstance(b, dict) and a, (a, b)
        r = api().comparar(b, a)
        json.dumps(r, allow_nan=False)
        assert r['estado'] in ('aprovado', 'inconclusivo') and r['motivo'], r        # skin sem mudança: nunca reprovada
        assert antes == {f: f.read_bytes() for f in p.original.rglob('*') if f.is_file()}


# ------------------------------------------------------------------ demonstração para inspeção a olho
def demonstrar(pasta):
    """Grava `desaparecimento.png`, `brilho.png` e `laudo.json` em `pasta`. -> {nome: caminho}. A imagem mostra os dados de entrada; o veredito é o de produção."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)

    def celula(tex, visivel, texto):
        rgb = (np.clip(tex[..., :3], 0, 1) * 255).round().astype(np.uint8) if visivel else np.full((16, 16, 3), (255, 0, 255) if visivel is None else (0, 0, 0), np.uint8)
        im = Image.new('RGB', (160, 182), (48, 48, 48))
        im.paste(Image.fromarray(rgb).resize((160, 160), Image.NEAREST), (0, 22))
        ImageDraw.Draw(im).text((4, 6), texto, fill=(255, 255, 255))
        return im

    saida, laudo = {}, {}
    t = material()['textura']
    some = [1.] * N
    some[4] = some[5] = 0.
    base, claro = _brilho_localizado()
    for nome, ref, atual, linhas in (
            ('desaparecimento', material(), com(visibilidade=some),
             [[celula(t, v, f'{q} q{i} vis={v:g}') for i, v in enumerate(s)] for q, s in (('ref', [1.] * N), ('nova', some))]),
            ('brilho', com(textura=base), com(textura=claro),
             [[celula(base, 1, f'ref media={base[..., :3].mean():.3f}'), celula(claro, 1, f'nova media={claro[..., :3].mean():.3f}')]])):
        folhas.gravar(pasta / f'{nome}.png', [folhas.tira(x) for x in linhas])
        saida[nome] = str(pasta / f'{nome}.png')
        laudo[nome] = api().comparar(atual, ref)
    (pasta / 'laudo.json').write_text(json.dumps(laudo, ensure_ascii=False, indent=1, sort_keys=True, allow_nan=False), encoding='utf8')
    saida['laudo'] = str(pasta / 'laudo.json')
    return saida


def teste_demonstracao_reproduzivel():
    with tempfile.TemporaryDirectory() as t:
        a, b = demonstrar(Path(t) / 'a'), demonstrar(Path(t) / 'b')
        assert all(Path(a[k]).read_bytes() == Path(b[k]).read_bytes() for k in a)
        d = json.loads(Path(a['laudo']).read_text())
        assert all(x['estado'] == 'reprovado' for x in d.values()), d


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from teste_base import uma
    ruins = sum(uma(n[6:], f).startswith('REPROVADO') for n, f in list(globals().items()) if n.startswith('teste_') and callable(f))
    if sys.argv[1:]:
        print(demonstrar(sys.argv[1]))
    return ruins


sys.path.insert(0, str(Path(__file__).resolve().parent))
if __name__ == '__main__':
    sys.exit(main())
