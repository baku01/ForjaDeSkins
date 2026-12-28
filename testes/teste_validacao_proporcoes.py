"""O juízo das proporções sem abrir malha: o que reprova, o que só o olho fecha e o que trava por falta de número. Python -B -m testes.teste_validacao_proporcoes. Sem cliente."""
import contextlib
import io
from unittest.mock import patch

from forja import acervo_proporcoes, validacao_proporcoes as vp

C = dict(comprimento_pescoco=['pescoco', '', 'm'], espessura_braco_l=['braco', 'e', 'm'], espessura_braco_r=['braco', 'd', 'm'], comprimento_mao_l=['mao', 'e', 'm'], torcao_pe_l=['pe', 'e', 'graus'])
BOA = dict(comprimento_pescoco=.10, espessura_braco_l=.08, espessura_braco_r=.08, comprimento_mao_l=.20, torcao_pe_l=10.)
CHEIA = dict(familias_do_jogo=60, impedimento=None)


def modelo(erro=None, lacunas=None, **muda):
    m = {k: v for k, v in (BOA | muda).items() if v is not None}
    return dict(erro=erro, medidas={} if erro else m, lacunas=lacunas or {}, visiveis=['corpo'], arquivos={})


def julga(nova, fala='o braço está grosso', tipo='forma', acervo=None, aceitas=(), mudou=True, **resto):
    """-> {prova: item} de um pedido só, com a partida boa."""
    planos = [dict(dependencias=dict(principal=dict(skn='a.skn', skl='a.skl')), tipo=tipo, fala=fala, criterios=resto.get('criterios', []))]
    laudo = dict(campos=C, exportacao=dict(principal=nova), original=dict(principal=modelo()), avaliacao=dict(principal=dict(erro=None, base=CHEIA, medidas=acervo or {}, destaques=[]) | resto.get('avaliacao', {})))
    faz = lambda prova, verificacao, alvo, estado, motivo, **k: k | dict(prova=prova, estado=estado, motivo=motivo)
    return {i['prova']: i for i in vp.julgar(planos, [dict(proporcoes=dict(principal=modelo()))], [], laudo, [dict(arquivo='a.skn')] if mudou else [], list(aceitas), faz)}


def alerta(p=97., **mais):
    return dict(estado='alerta', motivo=None, percentil=p, desvios=2.5, lado_da_faixa='acima', ja_na_origem=False) | mais


def teste_malha_igual_nao_e_julgada():
    r = julga(modelo(), mudou=False, tipo='movimento', fala='a corrida está dura')
    assert {i['estado'] for i in r.values()} == {'nao_aplicavel'}


def teste_o_que_o_dono_mandou_manter_e_mudou_reprova():
    r = julga(modelo(espessura_braco_l=.05, comprimento_pescoco=.012), 'afine o braço sem mexer no pescoço')
    assert r['regressao']['estado'] == 'reprovado' and 'pescoço: comprimento_pescoco mudou -88%' in r['regressao']['motivo'] and 'pediu para não mexer' in r['regressao']['motivo']
    assert julga(modelo(espessura_braco_l=.05), 'afine o braço sem mexer no pescoço')['regressao']['estado'] == 'aprovado', 'mudou só o que foi pedido'


def teste_mudar_fora_do_pedido_vai_para_o_olho_e_nao_reprova():
    r = julga(modelo(espessura_braco_l=.05, comprimento_mao_l=.26))['regressao']
    assert (r['estado'], r['fase']) == ('inconclusivo', 'revisao') and 'mão esquerda: comprimento_mao_l mudou +30%' in r['motivo']
    assert julga(modelo(comprimento_mao_l=.205))['regressao']['estado'] == 'aprovado', 'menos de 5% não se nota'


def teste_parte_que_perdeu_a_medida_trava_ate_ser_aceita_por_escrito():
    some = modelo(comprimento_mao_l=None, lacunas=dict(comprimento_mao_l='sem osso'))
    r = julga(some)['regressao']
    assert (r['estado'], r['fase']) == ('inconclusivo', 'tecnica') and '--aceita proporcao:mao/e' in r['motivo'] and 'sem osso' in r['motivo']
    r = julga(some, aceitas=[dict(medida='proporcao:mao/e')])['regressao']
    assert r['estado'] == 'aprovado' and 'Aceito por escrito' in r['evidencia']['avisos'][0]
    assert julga(modelo(erro='malha quebrada'))['regressao']['estado'] == 'inconclusivo'


def teste_percentil_so_chama_o_olho_e_falta_de_regua_trava():
    r = julga(modelo(espessura_braco_l=.12), acervo=dict(espessura_braco_l=alerta()))['qualidade']
    assert (r['estado'], r['fase']) == ('inconclusivo', 'revisao') and 'percentil 97' in r['motivo'], 'estar longe dos corpos parecidos não reprova'
    assert julga(modelo(espessura_braco_l=.09))['qualidade']['estado'] == 'aprovado'
    r = julga(modelo(espessura_braco_l=.12), avaliacao=dict(base=dict(familias_do_jogo=60, impedimento='a base de proporções ainda não foi indexada')))['qualidade']
    assert (r['estado'], r['fase']) == ('inconclusivo', 'tecnica') and './f acervo proporcoes indexar' in r['motivo']
    r = julga(modelo(espessura_braco_l=.12), avaliacao=dict(base=dict(familias_do_jogo=3, impedimento='base parcial')))['qualidade']
    assert r['fase'] == 'revisao', 'corpo raro nunca terá régua: quem fecha é o olho, contra o original'


def teste_mudar_mais_do_que_a_riot_muda_no_mesmo_campeao_chama_o_olho():
    t = dict(mudou=48., faixa=[-33., 33.], percentil=98., fora=True, campeoes=156)
    dentro = lambda **m: dict(estado='dentro', motivo=None, percentil=70., desvios=.5, lado_da_faixa=None, ja_na_origem=False, troca=t | m)
    with patch.object(acervo_proporcoes, 'comparar', lambda *a: dict(base=CHEIA, destaques=[], avisos=[], medidas=dict(espessura_braco_l=dentro(), espessura_braco_r=dentro(fora=False), comprimento_mao_l=dentro(mudou=4.)))):
        y = vp.situar(dict(principal='zed/13'), dict(principal=modelo()))['principal']
    assert set(y['medidas']) == {'espessura_braco_l'}, 'dentro da faixa das trocas, ou pouco demais para se notar, não vira assunto'
    r = julga(modelo(espessura_braco_l=.12), acervo=y['medidas'])['qualidade']
    assert (r['estado'], r['fase']) == ('inconclusivo', 'revisao') and '+48% contra o original; entre skins do mesmo campeão a Riot vai de -33 a +33%' in r['motivo'], r['motivo']
    P = {p['parte']: p for p in vp.leitura('x', '1', dict(principal=modelo()), dict(principal=modelo()), dict(principal=modelo()), dict(principal=y), C)['partes']}
    assert P['braco/e']['estado'] == 'conferir' and '+48% contra o original' in P['braco/e']['diz'] and P['braco/d']['estado'] == 'em ordem', 'a partida igual não esconde o que já veio errado'


def teste_validar_completa_a_base_uma_vez_e_diz_quando_nao_da():
    vazia, cheia, feitas = dict(familias_do_jogo=60, impedimento='a base de proporções ainda não foi indexada'), CHEIA, []
    compara = lambda *_: dict(base=cheia if feitas else vazia, destaques=[], avisos=[], medidas={})
    de, tela = dict(principal='zed/13'), io.StringIO()
    with patch.object(acervo_proporcoes, 'comparar', compara), contextlib.redirect_stdout(tela):
        with patch.object(acervo_proporcoes, 'indexar', lambda: feitas.append(1)):
            assert vp.situar(de, dict(principal=modelo()))['principal']['base'] == vazia and not feitas, 'consulta não mede nada'
            for _ in range(2):
                assert vp.situar(de, dict(principal=modelo()), completa=True)['principal']['base'] == cheia
            assert feitas == [1] and 'uma vez só' in tela.getvalue()
        feitas.clear()
        with patch.object(acervo_proporcoes, 'indexar', side_effect=ValueError('há uma partida em curso')):
            assert vp.situar(de, dict(principal=modelo()), completa=True)['principal']['base'] == vazia
    assert 'não deu: há uma partida em curso' in tela.getvalue()


def teste_o_pedido_diz_o_que_mudar_e_o_que_manter():
    muda, fica = vp.citadas('afine os braços, mas não mexa no pescoço')
    assert {'braco', 'antebraco', 'ombro'} <= muda and fica == {'pescoco'}


if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('teste_'):
            f()
            print('ok  ', n[6:].replace('_', ' '))
