"""Os parâmetros de cor que decidem se a skin se lê no jogo: o que são, a faixa das 413 skins medidas (173 campeões) e o que mudar quando a sua sai dela."""
import json

# medida: (o que é, se estiver ABAIXO da faixa, se estiver ACIMA)
GRUPOS = {
    'Valor (claro e escuro), na câmera do jogo': dict(
        jogo_L50=('claridade mediana, L* 0-100', 'suba o meio-tom das massas; não acrescente brilho', 'escureça a massa; claro grande apaga o foco'),
        jogo_L5=('os 5 % mais escuros, L*', 'troque o preto por escuro com cor (índigo, vinho, petróleo)', 'falta apoio escuro: aprofunde dobras e base'),
        jogo_L95=('os 5 % mais claros, L*', 'ponha luz nítida em poucos lugares: topo da cabeça, ombro, fio da lâmina', 'branco demais vira reflexo: reduza'),
        jogo_contraste=('desvio de L* no corpo', 'separe as massas em três tons', 'há claro e escuro brigando em peças pequenas')),
    'Três tons: claridade e área': dict(
        jogo_tom_escuro_L=('L* do tom escuro', '', ''), jogo_tom_escuro_pct=('% da área no tom escuro', '', 'abra espaço para o meio-tom'),
        jogo_tom_medio_L=('L* do tom médio', '', ''), jogo_tom_medio_pct=('% da área no tom médio', 'falta meio-tom: a forma vira recorte', ''),
        jogo_tom_claro_L=('L* do tom claro', '', ''), jogo_tom_claro_pct=('% da área no tom claro', 'pouco claro: a silhueta some', 'claro espalhado: junte num foco')),
    'Croma e saturação': dict(
        jogo_C50=('croma mediana, OKLCH', 'a massa está cinza: dê cor à sombra', 'cor forte em área grande cansa: guarde para o acento'),
        jogo_C90=('croma do que é vivo, OKLCH', 'falta uma cor viva de destaque', 'tire cor do realce, não da sombra'),
        jogo_S50=('saturação HSV mediana, %', '', ''), jogo_S90=('saturação HSV alta, %', '', ''),
        jogo_neutro=('% da área sem cor', '', 'área cinza demais'), jogo_temperatura=('-1 fria a +1 quente', '', '')),
    'Paleta': dict(
        jogo_pct1=('% da cor principal', '', 'uma cor só: falta secundária'),
        jogo_destaque_pct=('% da área no acento', 'sem acento: escolha um ponto (arma, símbolo, olho)', 'acento grande deixa de ser acento'),
        jogo_paleta_dE=('distância média entre as cores, CIEDE2000', 'as cores não se separam entre si', ''), jogo_destaque_dE=('distância do acento ao resto, CIEDE2000', 'o acento não salta', '')),
    'Luz pintada': dict(
        luz_vertical=('L* do pé à cabeça na textura', 'pinte o degradê: cabeça e ombros claros, pernas e pés escuros', ''), jogo_L_alto_baixo=('L* da metade de cima menos a de baixo', 'o mesmo degradê', ''),
        oclusao_dL=('L* do exposto menos o escondido', 'escureça dobra, axila e parte de baixo', '')),
    'Foco': dict(
        foco_claro_cabeca=('quantas vezes a cabeça tem mais claro que a média', 'leve o claro para a cabeça ou a arma', ''), foco_claro_junto=('% do claro num lugar só', 'claro espalhado: apague o segundo ponto', '')),
    'Contra o chão': dict(
        rift_dE=('distância média ao chão do Rift, CIEDE2000', 'a skin some no mapa: mude valor ou matiz das massas', ''), rift_dL=('L* do corpo menos o do chão do Rift', '', ''),
        rift_recorte=('% do contorno que difere mais de 10 de L* do chão', 'borda clara (ou bem escura) nas formas do contorno', ''), aram_dE=('distância ao chão do ARAM', '', '')),
    'Leitura de longe e textura': dict(
        px75_contraste=('contraste a 75 px, o tamanho em 1080p', 'aumente as massas; detalhe não sobrevive', ''), px40_resta=('quanto do contraste sobra a 40 px', 'o desenho mora no detalhe miúdo: suba para massas', ''),
        jogo_ruido=('chiado miúdo na câmera', '', 'tire veia, fibra e espinho antes de baixar a força'), tex_L50=('L* da textura; a tela fica uns 9 acima', '', ''), texels_cm=('pontos de textura por cm', 'borrado', '')),
    'Efeitos contra o corpo': dict(
        vfx_L50=('L* dos efeitos', '', ''), vfx_C50=('croma dos efeitos: na Riot, maior que a do corpo em 91 %', 'efeito mais vivo que o corpo', ''),
        vfx_dE=('distância entre corpo e efeito, CIEDE2000', 'o efeito some no corpo', ''), vfx_dmatiz=('giro de matiz do corpo ao efeito, graus: até 60 em 76 %', '', 'efeito de outra família: confira se é de propósito')),
}


def padroes():
    from . import BASE
    return json.loads((BASE / 'dados/cor_padroes.json').read_text(encoding='utf8'))


def paleta(txt):
    """'#34184b 23.89 % primaria, ...' de uma paleta gravada"""
    L = json.loads(txt) if isinstance(txt, str) else txt or []
    return ', '.join(f"{c['hex']} {c['pct']}% {c.get('papel', '')}".strip() for c in L) or 'sem cor medida'


def tabela(valores, Z, grupo='todas', outra=None, so_fora=False):
    """Uma linha por parâmetro: valor, faixa p10/meio/p90, percentil e o que mudar. outra: (nome, {medida: valor}) para pôr ao lado. -> quantos fora"""
    from .cor import _na_regua
    print('medida | valor | ' + (f'{outra[0]} | ' if outra else '') + 'Riot p10 | meio | p90 | percentil | o que é')
    fora = 0
    for g, M in GRUPOS.items():
        L = []
        for k, (oque, baixo, alto) in M.items():
            z = Z['medidas'].get(k, {}).get(grupo)
            if valores.get(k) is None or not z:
                continue
            x = _na_regua(valores[k], z)
            sai = x['desvio']
            fora += bool(sai)
            if so_fora and not sai:
                continue
            L.append(f"{k} | {valores[k]} | " + (f"{outra[1].get(k)} | " if outra else '') + f"{z['p10']} | {z['p50']} | {z['p90']} | {x['percentil']:.0f} | {oque}"
                     + (f"  >> {'ABAIXO' if sai < 0 else 'ACIMA'}: {(baixo if sai < 0 else alto) or 'confira na imagem se foi de propósito'}" if sai else ''))
        if L:
            print(f'-- {g}\n' + '\n'.join(L))
    return fora
