"""Preenche os números medidos que o manual cita, lendo base/dados/*.json e o banco (só leitura).

    .venv/bin/python docs/manual/numeros.py              escreve nos .md
    .venv/bin/python docs/manual/numeros.py --conferir   só diz o que mudaria (sai com erro se houver diferença)
    .venv/bin/python docs/manual/numeros.py --em revisao troca todos por "(em revisão)": para quando a base estiver sendo medida de novo

No texto, cada número mora entre duas marcas que não aparecem na página:  <!--n CHAVE-->valor<!--/n-->
Chaves:
    ataque.bate_ms          10º – 50º – 90º campeão da categoria (as medidas são as de base/dados/dicionario.json)
    ataque.bate_ms.meio     só o do meio
    corre.strain_max.meio%  vezes 100
    troca.corre>parado.passagem | padrao | ms | giro | mao | pico | entra | sai
    fase.todas.zero | tempo | fracao | fixo | acaso
    marcha.corre.apoio%     idem, para as medidas de marcha; com .meio, só a mediana
    rapido.passada | cadencia | esteira      corrida rápida dividida pela normal
    ordem.sai_da_corrida.quadril.mao.ms | votos     quem chega antes numa passagem: do menor ao maior das três definições, e a votação da menos favorável
    geral.clipes | geral.campeoes | geral.trocas
    fixo.NOME               número que só está escrito no texto de base/*.md: ver FIXOS

FIXOS guarda, junto de cada número, o trecho do documento de onde ele saiu. Se o trecho mudar lá, `--conferir` avisa.
"""
import json
import re
import sys
from functools import cache
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
DADOS = RAIZ / 'base' / 'dados'
MARCA = re.compile(r'(<!--n ([^\s]+?)-->)(.*?)(<!--/n-->)', re.S)

PROVISORIO = False      # True enquanto a base estiver sendo medida de novo: gerar.py põe um aviso nas páginas com número medido

# nome: (o que aparece no manual, documento em base/, trecho que precisa continuar lá)
FIXOS = {
    'bacia_peito_ms': ('2', 'PRINCIPIOS.md', 'a bacia sai só 2 ms antes do peito, e a mão, 20 ms depois'),
    'peito_mao_ms': ('20', 'PRINCIPIOS.md', 'a bacia sai só 2 ms antes do peito, e a mão, 20 ms depois'),
    'ordem_contra': ('um em cada dez', 'PRINCIPIOS.md', 'um campeão em cada dez faz o contrário'),
    'freia_quadros': ('de 1 a 5', 'TRANSICOES.md', 'Braços e cabeça chegam de 3 a 5 quadros depois pelas duas primeiras definições, e de 1 a 3 no eixo'),
    'freia_contra': ('um em dezesseis a um em três', 'TRANSICOES.md', 'de um em dezesseis a um em três campeões fazem o contrário'),
    'duplo_apoio': ('zero', 'ESTATISTICA.md', 'Aqui ele é zero no campeão do meio'),
    'mao_vezes': ('o dobro', 'TRANSICOES.md', 'Ela gira o dobro da média do corpo'),
    'silhueta_vezes': ('seis', 'PRINCIPIOS.md', 'muda seis vezes mais no ataque do que no parado'),
    'segura_antes': ('18', 'PRINCIPIOS.md', 'só 18 % dos ataques'),
    'torce_ataque': ('75', 'PRINCIPIOS.md', 'a torção (75°)'),
    'pico_cortado': ('685', 'TRANSICOES.md', 'pico de 685 % da altura por segundo no campeão do meio, contra 306'),
    'pico_assentado': ('306', 'TRANSICOES.md', 'pico de 685 % da altura por segundo no campeão do meio, contra 306'),
    'morte_seca': ('92 a 97', 'TRANSICOES.md', 'zero em 92 a 97 % dos pares'),
    'noventa_do_giro': ('0,8 e 1,6', 'TRANSICOES.md', 'só estão feitos entre 0,8 e 1,6 s, em clipes que duram de 1,3 a 2 s'),
    'passeia': ('2,8 a 6,5', 'TRANSICOES.md', 'de 2,8 a 6,5 vezes o que separa a primeira pose da última'),
    'vira_tem': ('65', 'VIRADAS.md', 'Em 65 dos 173 campeões o grafo **soma**'),
    'vira_solta': ('23', 'VIRADAS.md', 'Movem **só** cabelo, capa, cauda ou outra parte solta | 23 |'),
    'vira_nao': ('108', 'VIRADAS.md', 'Não encontramos clipe | 108 |'),
    'vira_tau': ('43', 'VIRADAS.md', 'exp(−t / 43 ms)'),
    'vira_t': ('0,67', 'VIRADAS.md', 'T ≈ 0,67 s (de 0,4 a 1,0 s)'),
    'vira_t_faixa': ('0,4 a 1,0', 'VIRADAS.md', 'T ≈ 0,67 s (de 0,4 a 1,0 s)'),
    'vira_resta_300': ('58', 'VIRADAS.md', '| 300 ms | 0 % | 58 % |'),
    'vira_atraso': ('12 a 30', 'VIRADAS.md', '12° a 30° de atraso numa virada de 90°'),
    'auc': ('79', 'PERCEPCAO.md', 'Média: 79 %'),
    'auc_original': ('96 a 100', 'PERCEPCAO.md', 'a melhor medida acerta de 96 a 100 % dos pares; na emenda ruim, 84 %'),
    'queixa': ('15', 'PERCEPCAO.md', '15 % dos casos (por acaso seriam 20 %)'),
    'queixa_acaso': ('20', 'PERCEPCAO.md', '15 % dos casos (por acaso seriam 20 %)'),
    'corre_no_ar': ('17 – 42 – 70', 'ESTATISTICA.md', '| 17 – 42 – 70 % |'),
    'juntas_lendaria': ('62', 'ESTATISTICA.md', 'corrida 62 contra 46'),
    'juntas_padrao': ('46', 'ESTATISTICA.md', 'corrida 62 contra 46'),
    'recuo_tanque': ('31', 'ESTATISTICA.md', 'tanque 31 %'),
    'recuo_atirador': ('7', 'ESTATISTICA.md', 'atirador 7 %'),
    'esteira_base': ('0,99', 'ESTATISTICA.md', 'ela é 0,99 da velocidade base'),
}


def caducos():
    """FIXOS cujo trecho não está mais no documento: o número mudou, ou a frase foi reescrita. Leia o documento e acerte aqui."""
    return [f'{n}: "{t}" não está mais em base/{d}' for n, (_, d, t) in FIXOS.items() if t not in (RAIZ / 'base' / d).read_text(encoding='utf-8')]


@cache
def dados(nome):
    return json.loads((DADOS / f'{nome}.json').read_text(encoding='utf-8'))


def fmt(v, casas=None):
    if casas is None:
        casas = 0 if abs(v) >= 10 or float(v).is_integer() else 1 if abs(v) >= 1 else 2
    s = f'{v:,.{casas}f}'.replace(',', ' ').replace('.', ',').replace(' ', '.')
    return '0' if s in ('-0', '-0,0', '-0,00') else s.replace('-', '−')


def trio(v, k):
    v = [x * k for x in v]
    c = 0 if max(map(abs, v)) >= 10 else 1 if max(map(abs, v)) >= 3 else 2     # as três na mesma precisão
    return ' – '.join('0' if abs(x) < 1e-9 else fmt(x, c) for x in v)


def valor(chave):
    k = 100 if chave.endswith('%') else 1
    p = chave.rstrip('%').split('.')
    if p[0] == 'fixo':
        return FIXOS[p[1]][0]
    if p[0] == 'rapido':
        return fmt(dados('estatistica')['marcha']['rapido_por_corre'][p[1]][2], 1)
    if p[0] == 'ordem':
        o = next((x for x in dados('trocas_resumo')['ordem'][p[1]] if (x['antes'], x['depois']) == (p[2], p[3])), None)
        if o is None:                                    # deixou de passar nas três definições: a linha da tabela tem de sair do texto
            return '(não se confirma mais: tire a linha)'
        d = [o[k] for k in ('t50_ms', 'fica50_ms', 'eixo50_ms')]
        pior = min(d, key=lambda x: x['a_favor'] / x['contra'])
        ms = sorted(x['ms'] for x in d)
        return f'{fmt(ms[0], 0)} a {fmt(ms[-1], 0)}' if p[4] == 'ms' else f"{pior['a_favor']} contra {pior['contra']}"
    if p[0] == 'geral':
        if p[1] == 'trocas':
            return fmt(dados('trocas_resumo')['simuladas'], 0)
        sys.path.insert(0, str(RAIZ))
        from forja.base import banco
        if p[1] == 'clipes':
            return fmt(banco.consultar('SELECT COUNT(*) n FROM medidas')[0]['n'], 0)
        return fmt(dados('trocas_resumo')['tipos']['parado>corre']['campeoes'], 0)
    if p[0] == 'troca':
        t = dados('trocas_resumo')['tipos'][p[1]]
        d = t['direta']
        return {'passagem': lambda: fmt(100 * t['com_passagem'], 0), 'padrao': lambda: fmt(100 * t['padrao_na_direta'], 0), 'ms': lambda: fmt(d['ms'][2], 0), 'giro': lambda: fmt(d['dif_media'][2], 0),
                'mao': lambda: fmt(d['dif_mao'][2], 0), 'pico': lambda: fmt(d['puxao'][2], 1), 'entra': lambda: fmt(t['entra']['dif_media'][2], 0), 'sai': lambda: fmt(t['sai']['dif_media'][2], 1)}[p[2]]()
    if p[0] == 'fase':
        v = dados('trocas_resumo')['fases'][p[1]][p[2]]
        return fmt(v[2], 1) if isinstance(v, list) else fmt(v, 0)
    if p[0] == 'marcha':
        v = dados('estatistica')['marcha']['por_categoria'][p[1]][p[2]]
        return fmt(v[2] * k) if p[3:] == ['meio'] else trio((v[0], v[2], v[4]), k)
    v = dados('estatistica')['categorias'][p[0]]['medidas'][p[1]]['p']
    return fmt(v[3] * k) if p[2:] == ['meio'] else trio((v[1], v[3], v[5]), k)


def main():
    mudou, total = [], 0
    revisao = '--em' in sys.argv
    for f in sorted(AQUI.glob('*.md')):
        s = f.read_text(encoding='utf-8')

        def troca(m):
            nonlocal total
            total += 1
            novo = '(em revisão)' if revisao else valor(m[2])
            if novo != m[3]:
                mudou.append(f'{f.name}: {m[2]}: {m[3] or "vazio"} -> {novo}')
            return m[1] + novo + m[4]
        n = MARCA.sub(troca, s)
        if n != s and '--conferir' not in sys.argv:
            f.write_text(n, encoding='utf-8')
    velhos = caducos()
    print(*mudou, *(f'REVER {v}' for v in velhos), sep='\n')
    print(total, 'números;', len(mudou), 'diferentes;', len(velhos), 'fixos a rever;', 'PROVISÓRIOS' if PROVISORIO else 'finais')
    return 1 if (mudou or velhos) and '--conferir' in sys.argv else 0


if __name__ == '__main__':
    sys.exit(main())
