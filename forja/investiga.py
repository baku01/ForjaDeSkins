"""Dois comandos em volta de cada pedido, e o portão que os lê. O modelo decide COMO resolver; aqui se cobra o que precisa estar investigado e provado.

  ./f investigar NOME ID                     antes de mexer: fotografa a skin de agora e levanta suspeitas (Riot × agora) na região do pedido E nas ligadas a ela
  ./f investigar NOME ID --conclui F.json    a sua conclusão: hipóteses, causa, referências vistas e critérios numéricos. O código confere cada um
  ./f investigar NOME --aceita "attack1:tronco.torcao" --porque "..."     escolha nesta versão
  ./f validar NOME                           depois de mexer: cobertura, critérios, regressões em TODOS os clipes e efeitos, estrutura, integridade e pacote

`validar` reutiliza medidas pelo conteúdo das entradas. Contato é guardado por clipe e a análise funcional por modelo, pois compara emendas.

Medidas aceitas nos critérios: `run:pernas.pe_aponta_l` (./f funcional), `vfx:R_Tar_pop_Kill.auge`, `contato:run.pior`, `estrutura:malha.total.nao_variedade`. Alvo: [mínimo, máximo] ou "riot±8".

O que isto NÃO prova: que ficou bonito, nem que o dono vai gostar. Critério que passa não aprova a skin.
"""
import math
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path
import numpy as np
from . import estado, funcional as fu
from .portao import entradas, entrega, ferramenta, pendencias, portao
from .projeto import CACHE, Projeto, paralelo

GUARDA = CACHE / 'validacao'
PESQUISA = dict(pernas=(12, 14), tronco=(15, 16, 17, 19), bracos=(15, 17, 19), cabeca=(22, 23), soltas=(13, 20, 21), troca=(9, 10, 11, 12), efeito=(27, 28, 29, 30, 31, 34, 35), cor=(32, 33, 36), forma=(19, 26), geral=(4, 39))
TIPOS = dict(mostrar=r'^\W*((me )?(gere|gera|mostr\w+|manda)\b|quero (ver|de)\b|(de|vista) (frente|lado|costas|lateral)|frame a frame)', efeito=r'efeito|part[íi]cul|\bult(imate)?\b|\bvfx\b|habilidade|m[íi]ssil|rastro|explos|clar[ãa]o|boca de ult',
             cor=r'\bcor(es)?\b|paleta|escur|apagad|satura|contraste', forma=r'malha|m[úu]sculo|silhueta|textura|rasg|espinho|v[ée]rtice|topolog')


def tipo_da(fala):
    """O que o pedido exige: mostrar (só a imagem), efeito, cor, forma, movimento ou geral."""
    from .decisao.intencao import interpretar
    for k, r in TIPOS.items():
        if re.search(r, fala, re.I):
            return k
    x = interpretar(fala)
    return 'movimento' if x['construtos'] or x['regioes'] or re.search(r'anima|movimen|passada|corrida|\band(a|ar|ando)\b|\bcai\b|aterriss|estica|squash|stretch|pose|golpe|cintura|virad', fala, re.I) else 'geral'


def regioes_da(fala):
    from .decisao.intencao import regioes_da as r
    f = r(fala) + (['tronco'] if re.search(r'cintura|queda|aterriss|\bcai\b|estica|stretch', fala, re.I) else [])
    return list(dict.fromkeys(f)) or ['corpo']


# ------------------------------------------------------------------ medir, guardando pelo conteúdo
def _sha(*xs):
    h = hashlib.sha256()
    for x in xs:
        if isinstance(x, Path) and x.is_file():
            with x.open('rb') as arq:
                h.update(hashlib.file_digest(arq, 'sha256').digest())
        else:
            h.update(hashlib.sha256(x if isinstance(x, bytes) else str(x).encode()).digest())
    return h.hexdigest()[:24]


def _guardado(chave, faz):
    f = GUARDA / f'{chave}.json'
    if f.exists():
        return json.loads(f.read_text())
    r = faz()
    GUARDA.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(r, default=float))
    return r


def efeito(v, nome, px=90):
    """{leitura, auge (ms), some (ms), area}: quando o efeito é mais forte e quando deixa de aparecer. None se quase nada aparece."""
    from . import regua_vfx
    try:
        ts, I, chao = regua_vfx.quadros(v, nome, px, largura=650.)
        if not len(I):
            return None
    except (KeyError, ValueError, IndexError, TypeError, AttributeError):
        return None
    D = np.array([np.abs(i - chao).max(-1) for i in I]); F = np.where(D > .09, D, 0).sum((1, 2)) / px ** 2 * 100
    if not len(F) or F.max() < .05:
        return None
    vivo = np.flatnonzero(F > .1 * F.max())
    return dict(leitura=float(np.sort(F)[-2:].mean()), auge=float(ts[F.argmax()] * 1000), some=float(ts[vivo[-1]] * 1000), area=float((D > .09).mean((1, 2)).max()))


def _efeito(pasta, nome, orig):
    from .previa_vfx import Previa
    v = Previa(Projeto(pasta, leitura=True), orig)
    return efeito(v, nome)


class ProjetoExportado(Projeto):
    """Inclui variantes próprias só na medição. As etapas continuam lendo o catálogo original."""
    def anims(self, modelo='principal'):
        d = self.rel(modelo, 'animacoes')
        extras = {p.stem: f'{d}/{p.name}' for p in sorted((self.pacote / d).glob('*.anm'))}
        return super().anims(modelo) | extras


def fotografia(proj, orig=False, efeitos=True):
    """Tudo o que se compara de uma versão: {clipes: {modelo:clipe: medidas}, contato, vfx, erros}. `orig`: a skin da Riot do mesmo projeto."""
    from .esqueleto import Esqueleto
    from .previa_vfx import Previa
    if not orig:
        proj = ProjetoExportado(proj.pasta, leitura=True)
    ab, F, r = proj.orig if orig else proj.novo, ferramenta(), dict(clipes={}, contato={}, vfx={}, erros={}, lista={})
    tarefas = []
    for m in proj.modelos():
        A, skl, skn = proj.anims(m), ab(proj.rel(m, 'skl')), ab(proj.rel(m, 'skn'))
        if len(fu.curtos(proj, None, m)) != len(A):
            r['erros'][m] = 'nomes curtos ambíguos. Confira as variantes deste modelo'
        base = _sha(skl, F, m)
        def todos(m=m, skl=skl):
            E, L = Esqueleto(skl), fu.curtos(proj, None, m)
            if fu.arcos.achar(E) is None:
                return {'!': 'esqueleto sem as juntas de gente: sem dossiê funcional'}
            return fu.ler(proj, ab, L, m, E)
        try:
            C = _guardado('fu_' + _sha(base, *(ab(x) for x in A.values()), *A), todos)
        except Exception as x:                                             # noqa: BLE001  o erro aparece na cobertura, não some
            C = {'!': f'{type(x).__name__}: {str(x)[:160]}'}
        if '!' in C:
            r['erros'][f'{m}:*'] = C.pop('!')
        r['clipes'].update({f'{m}:{c}': fu.linhas(d) for c, d in C.items()})
        r.setdefault('lista', {})[m] = sorted(fu.curtos(proj, None, m))
        if f'{m}:*' not in r['erros']:
            grafo = ab(proj.rel(m, 'bin_anim')) if proj.modelos()[m].get('bin_anim') else ''
            pele = _sha(base, skn, grafo, orig, json.dumps(proj.cfg['colisao'], sort_keys=True, default=str), json.dumps(proj.modelos()[m], sort_keys=True, default=str))
            for n, rel in A.items():
                k = 'ct_' + _sha(pele, ab(rel), n)
                tarefas.append((m, n, k))
    from .contato import _medir
    falta = [x for x in tarefas if not (GUARDA / f'{x[2]}.json').exists()]
    if falta:
        print(f'  medindo contato em {len(falta)} clipes', flush=True)
        for (m, n, k), v in zip(falta, paralelo([(_medir, proj, m, n, orig) for m, n, _ in falta], 3)):
            _guardado(k, lambda v=v: v)
    for m, n, k in tarefas:
        r['contato'][f'{m}:{fu.curto(n)}'] = {d: [float(x[0]), int(x[1]), float(x[2])] for d, x in _guardado(k, dict).items()}
    if efeitos:
        try:
            v = Previa(proj, orig)
            nomes = sorted(k for k in v.S if k)
        except (KeyError, ValueError, FileNotFoundError, SystemExit) as exc:
            r['erros']['vfx'] = str(exc)
            nomes = []
        raizes = [proj.original] if orig else [proj.original, proj.pacote]
        sinal = estado._assinatura([x for raiz in raizes for x in estado._arquivos(raiz)
                                   if x.suffix.lower() in ('.bin', '.tex', '.dds', '.scb', '.sco', '.skn', '.skl')], F)
        if nomes:
            def mede():
                print(f'  medindo {len(nomes)} efeitos', flush=True)
                return dict(zip(nomes, paralelo([(_efeito, str(proj.pasta), n, orig) for n in nomes], 3)))
            r['vfx'] = _guardado('fx_' + _sha(sinal, proj.nome if not orig else 'riot', *nomes), mede)
    return r


def _curto(k, modelo='principal'):
    return k.removeprefix(modelo + ':')


def valor(foto, medida, est=None):
    """Número de uma medida numa fotografia; None se não existe."""
    if medida.startswith('vfx:'):
        n, _, p = medida[4:].rpartition('.')
        candidatos = {k.lower(): d for k, d in foto['vfx'].items() if n and k.lower().endswith(n.lower())}
        x = candidatos.get(n.lower()) if len(candidatos) != 1 else next(iter(candidatos.values()))
        return x and x.get(p)
    if medida.startswith('contato:'):
        c, _, p = medida[8:].rpartition('.')
        x = foto['contato'].get(c if ':' in c else 'principal:' + c)
        if not x:
            return None
        return max(d[0] for d in x.values()) if p == 'pior' else x.get(p, [None])[0]
    if medida.startswith('estrutura:'):
        return (est or {}).get(medida[10:])
    c, _, p = medida.rpartition(':')
    return foto['clipes'].get(c if ':' in c else 'principal:' + c, {}).get(p)


def _raiox(proj):
    from .estrutura import medir as raiox
    dados = estado._arquivos(proj.original) + estado._arquivos(proj.trabalho / 'base')
    return _guardado('rx_' + estado._assinatura(dados, ferramenta(), estado.marca(proj.pasta)), lambda: raiox(proj))


def _estruturas(proj):
    """{versão: números rasos} do modelo principal; vazio se o projeto não tem esqueleto de campeão."""
    from .estrutura import plano
    x = _raiox(proj)
    return {v: plano({k: d[k] for k in ('esqueleto', 'malha', 'pesos', 'proporcoes', 'mecanismos')}) for v, d in x['versoes'].items()}, x


# ------------------------------------------------------------------ investigar
def _dir(p):
    d = p / '.investigacao'; d.mkdir(exist_ok=True)
    return d


def _ler(f, senao=None):
    return json.loads(f.read_text(encoding='utf8')) if f.exists() else senao


def _suspeitas(R, N, clipes, regs, n=8):
    """As propriedades mais longe do original em cada clipe, só nas regiões do pedido e nas ligadas."""
    r = {}
    for c in clipes:
        x, y = R['clipes'].get('principal:' + c, {}), N['clipes'].get('principal:' + c, {})
        L = sorted(((abs(x[k] - y[k]) / fu.nota(k.split('.', 1)[1]), k) for k in x.keys() & y.keys() if k.split('.')[0] in regs), reverse=True)
        r[c] = [dict(medida=f'{c}:{k}', riot=x[k], agora=y[k], vezes=round(u, 1), o_que=fu.DIZ.get(re.sub('_[lr]$', '', k.split('.', 1)[1]), '')) for u, k in L[:n] if u >= 1]
    return r


def investigar(proj, a):
    p = proj.pasta; e = estado.ler(p); d = _dir(p)
    if a.aceita:
        if any(c in a.aceita for c in '*?['):
            sys.exit('aceite só uma medida exata da versão atual')
        if len(a.porque or '') < 40:
            sys.exit('diga em --porque (40 letras ou mais) por que esta piora é uma escolha e o que ela compra')
        f = d / 'aceitas.json'; L = _ler(f, [])
        f.write_text(json.dumps([x for x in L if x['medida'] != a.aceita] + [dict(medida=a.aceita, marca=estado.marca(p), porque=a.porque, quando=estado.agora())], ensure_ascii=False, indent=1), encoding='utf8')
        return print('guardada: o dono vai ouvir esta ressalva')
    if not a.id:
        sys.exit('qual pedido? ' + ', '.join(x['id'] for x in e['pedidos']))
    x = estado.item(e, a.id); f = d / f'{a.id}.json'
    if f.parent != d or a.id in ('aceitas', '.', '..') or a.id.startswith('antes_'):
        sys.exit('ID inválido ou reservado')
    if a.conclui:
        return _concluir(proj, x, f, a)
    tipo = a.tipo or x.get('tipo') or tipo_da(x['fala'])
    if tipo == 'geral' and re.search(r'\bqueda\b', x['fala'], re.I):
        tipo = 'movimento'
    if f.exists() and not a.refaz:
        sys.exit(f'{a.id} já tem fotografia inicial. Use --conclui ou, para nova investigação, --refaz')
    clipes = list(dict.fromkeys(x['clipes'] + (a.clipes or [])))
    for c in clipes:
        proj.nome_anim(c)
    if tipo in ('movimento', 'geral') and not clipes:
        clipes = sorted(fu.curtos(proj))                                    # pedido amplo é amplo: não se encolhe calado
    antes = Projeto(a.antes, leitura=True) if a.antes else proj
    if antes.campeao != proj.campeao or antes.rel('principal', 'bin') != proj.rel('principal', 'bin'):
        sys.exit('a referência de partida precisa ter o mesmo campeão e slot')
    marca = estado.marca(p)
    R, N = fotografia(proj, True), fotografia(antes)
    estrutura, rx = _estruturas(antes)
    N['estrutura'] = estrutura['nova']
    N['riscos'] = rx['riscos']
    if estado.marca(p) != marca:
        sys.exit('a versão mudou durante a investigação')
    foto = d / f'antes_{_sha(json.dumps(N, sort_keys=True))[:12]}.json'
    foto.write_text(json.dumps(N), encoding='utf8')
    regs = [a.regiao] if a.regiao else regioes_da(x['fala'])
    todas = list(dict.fromkeys(y for r in regs for y in fu.regioes(r)))
    from .decisao.intencao import interpretar
    inv = dict(id=a.id, fala=x['fala'], tipo=tipo, clipes=clipes, regioes=regs, ligadas=[r for r in todas if r not in regs], antes=foto.name, antes_de=a.antes or 'agora', marca=estado.marca(p), quando=estado.agora(),
               suspeitas=_suspeitas(R, N, clipes, todas, 8 if len(clipes) < 8 else 3) if tipo in ('movimento', 'geral') else {},
               hipoteses_da_tabela=[dict(causa=h['causa'], olhe=h.get('olhe', '')) for c in interpretar(x['fala'])['construtos'] for h in c['hipoteses']],
               pesquisa=[f'docs/pesquisa p.{n}' for n in dict.fromkeys(n for r in ([*todas] if tipo in ('movimento', 'geral') else [tipo]) for n in PESQUISA.get(r, ()))], conclusao=None)
    inv.update(sha_antes=estado.sha(foto), rejeicoes=x['rejeicoes'], ferramenta=ferramenta())
    if re.search(r'queda|aterriss|impacto', x['fala'], re.I):
        inv['pesquisa'] += [f'docs/pesquisa p.{n}' for n in PESQUISA['efeito']]
        inv['ligadas'] = list(dict.fromkeys([*inv['ligadas'], 'efeito']))
    f.write_text(json.dumps(inv, ensure_ascii=False, indent=1), encoding='utf8')
    print(f'# {a.id}: "{x["fala"]}"\ntipo {tipo}; região {", ".join(regs)}; ligadas a ela: {", ".join(inv["ligadas"]) or "nenhuma"}; clipes: {len(clipes)}')
    for c, L in inv['suspeitas'].items():
        print(f'\n{c}')
        for s in L:
            print(f'  {s["medida"]:42} Riot {s["riot"]:<8g} agora {s["agora"]:<8g} {s["vezes"]:g}x o que se nota   {s["o_que"]}')
    if inv['hipoteses_da_tabela']:
        print('\nhipóteses que costumam explicar esta fala:', *(f'{h["causa"]}  ({h["olhe"]})' for h in inv['hipoteses_da_tabela'][:10]), sep='\n- ')
    print('\nleia:', ', '.join(inv['pesquisa']), '\nraio-X: ./f estrutura', proj.nome, '\n\nSuspeita é pista: abra a imagem do mesmo quadro. Depois conclua com --conclui F.json:\n' + MODELO)


MODELO = '''{"causa": "a causa mecânica, não o sintoma",
 "hipoteses": [{"causa": "...", "medida": "run:pernas.pe_aponta_l", "resultado": "confirmada", "porque": "..."}, {"causa": "...", "medida": "run:pernas.separa_pes", "resultado": "descartada", "porque": "..."}],
 "dependencias": {"tronco": "o que muda lá por causa disto, ou por que não muda", "troca": "como entra e sai do clipe"},
 "referencias": [{"imagem": "trabalho/previas/x.png", "ensina": "o que se vê, com quadro"}, {"fonte": "docs/pesquisa p.31", "ensina": "..."}],
 "criterios": [{"medida": "run:pernas.pe_aponta_l", "alvo": "riot±12"}, {"medida": "run:pernas.separa_pes", "alvo": "riot±8"}]}'''


def _alvo(alvo, riot):
    if isinstance(alvo, str) and (m := re.fullmatch(r'riot\s*(?:±|\+-)\s*(\d+(?:\.\d+)?)', alvo)):
        return None if riot is None else (riot - float(m[1]), riot + float(m[1]))
    if isinstance(alvo, list) and len(alvo) == 2 and all(type(v) in (int, float) and math.isfinite(v) for v in alvo) and alvo[0] <= alvo[1]:
        return tuple(alvo)
    sys.exit(f'alvo {alvo!r} não vale: use [mínimo, máximo] ou "riot±8"')


def _concluir(proj, x, f, a):
    """Confere a conclusão contra os números. Recusa a que não investigou; não opina sobre a solução."""
    inv = _ler(f) or sys.exit(f'rode antes ./f investigar {proj.nome} {x["id"]}')
    if inv.get('conclusao') or inv['marca'] != estado.marca(proj.pasta):
        sys.exit('defina os critérios antes da edição. Para uma revisão retrospectiva use --refaz --antes PROJETO')
    c = json.loads(Path(a.conclui).read_text(encoding='utf8'))
    R, A, (E, _) = fotografia(proj, True), _ler(f.parent / inv['antes']), _estruturas(proj)
    erros, mede = [], inv['tipo'] in ('movimento', 'efeito')
    base = lambda m: valor(A, m, A['estrutura'])
    if len(c.get('causa', '')) < 30:
        erros.append('causa: diga o mecanismo (30 letras ou mais)')
    H = c.get('hipoteses') or []
    causas = {h.get('causa', '').strip().casefold() for h in H}
    if '' in causas or len(causas) < (2 if mede else 1):
        erros.append('hipoteses: descreva a causa e, para movimento ou efeito, teste uma alternativa distinta')
    for h in H:
        if h.get('resultado') not in ('confirmada', 'descartada', 'em_aberto') or len(h.get('porque', '')) < 20:
            erros.append(f'hipótese {h.get("causa", "?")[:40]!r}: resultado confirmada, descartada ou em_aberto, e o porquê')
        if h.get('medida'):
            h['riot'], h['antes'] = valor(R, h['medida'], E.get('riot')), base(h['medida'])
            if h['antes'] is None and h['riot'] is None:
                erros.append(f'medida que não existe: {h["medida"]}')
        elif mede and not any(r.get('imagem') == h.get('imagem') and h.get('imagem') for r in c.get('referencias', [])):
            erros.append(f'hipótese {h.get("causa", "?")[:40]!r}: falta a medida ou a imagem que a testou')
    if H and not any(h.get('resultado') == 'confirmada' for h in H):
        erros.append('nenhuma hipótese confirmada: ainda não há causa')
    for r in inv['ligadas'] if inv['tipo'] == 'movimento' else ():
        if len((c.get('dependencias') or {}).get(r, '')) < 20:
            erros.append(f'dependencias.{r}: diga o que muda ali, ou por que não muda')
    refs = c.get('referencias') or []
    vistas = [r for r in refs if r.get('imagem')]
    for r in vistas:
        g = proj.pasta / r['imagem']
        if not estado.midia(g):
            erros.append(f'referência que não existe: {r["imagem"]}')
        else:
            r['sha_imagem'] = estado.sha(g)
        if len(r.get('ensina', '')) < 30:
            erros.append(f'{r["imagem"]}: diga o que ela ensina, com quadro')
    if not vistas:
        erros.append('referencias: nenhuma imagem do original ou de outra skin aberta')
    if mede and not any(r.get('fonte') for r in refs):
        erros.append('referencias: nenhuma fonte de dados (docs/pesquisa p.N ou base/ARQUIVO.md)')
    if inv['tipo'] == 'movimento' and 'efeito' in inv['ligadas']:
        fontes = {r.get('fonte') for r in refs}
        if not fontes.intersection({'base/VFX.md', *(f'docs/pesquisa p.{n}' for n in PESQUISA['efeito'])}):
            erros.append('queda ou impacto: confronte também o efeito de contato com a pesquisa de VFX')
    for r in refs:
        if not r.get('fonte'):
            continue
        g = re.fullmatch(r'docs/pesquisa p\.(\d+)|base/[\w/-]+\.md', r['fonte'])
        if not g or (g[1] and not 1 <= int(g[1]) <= 42):
            erros.append(f'fonte inválida: {r["fonte"]}')
            continue
        r['arquivo'] = 'docs/pesquisa/FORJA_ANIMACAO_E_VFX.pdf' if g[1] else r['fonte']
        arquivo = estado.RAIZ / r['arquivo']
        if not arquivo.is_file() or not r.get('ensina', '').strip():
            erros.append(f'fonte ausente ou sem interpretação: {r["fonte"]}')
        else:
            r['sha_arquivo'] = estado.sha(arquivo)
    K = c.get('criterios') or []
    if inv['tipo'] == 'movimento' and K:
        escopo = {fu.curto(proj.nome_anim(n)) for n in inv['clipes']}
        if not any(k['medida'].removeprefix('principal:').partition(':')[0] in escopo for k in K):
            erros.append('falta um critério de movimento no clipe do pedido')
    falhava = 0
    for k in K:
        k['riot'], k['antes'] = valor(R, k['medida'], E.get('riot')), base(k['medida'])
        k['faixa'] = _alvo(k.get('alvo'), k['riot'])
        if k['faixa'] is None or k['antes'] is None:
            erros.append(f'{k["medida"]}: não há número para comparar')
        elif k['antes'] is None or not k['faixa'][0] <= k['antes'] <= k['faixa'][1]:
            falhava += 1
    if not K and len(c.get('sem_medida', '').strip()) < 60:
        erros.append('criterios: ao menos um número que diga quando está resolvido (ou `sem_medida`, com 60 letras, dizendo por que só o olho julga)')
    if K and not falhava:
        erros.append('todos os critérios já passavam antes do conserto: nenhum deles mede a queixa')
    if inv['tipo'] == 'efeito' and K and not any(k['medida'].startswith('vfx:') for k in K):
        erros.append('falta um critério do próprio efeito')
    if inv['tipo'] == 'movimento' and K and len({re.sub('_[lr]$', '', k['medida'].rpartition(':')[2]) for k in K}) < 2:
        erros.append('criterios: um só número mede a manifestação. Acrescente um de outra propriedade ligada à causa')
    if erros:
        print('A INVESTIGAÇÃO AINDA NÃO FECHA:', *erros, sep='\n- ')
        sys.exit(1)
    inv['conclusao'] = {**c, 'quando': estado.agora(), 'marca': estado.marca(proj.pasta)}
    f.write_text(json.dumps(inv, ensure_ascii=False, indent=1), encoding='utf8')
    print(f'{x["id"]}: investigação guardada. {len(K)} critérios, {falhava} ainda por cumprir na versão de partida.')


# ------------------------------------------------------------------ validar
def pioras(R, A, N):
    """Regressões contra a versão de partida, em tudo o que se mede: [{medida, riot, antes, agora, quanto}]"""
    from .contato import LIMITE
    r = []
    for c in N['clipes']:
        x, y, z = R['clipes'].get(c, {}), A['clipes'].get(c, {}), N['clipes'][c]
        for k in x.keys() & y.keys() & z.keys():
            u = fu.nota(k.split('.', 1)[1]); da, dn = abs(y[k] - x[k]) / u, abs(z[k] - x[k]) / u
            if dn > da + 1 and dn > 1.5:
                r.append(dict(medida=f'{_curto(c)}:{k}', riot=x[k], antes=y[k], agora=z[k], quanto=round(dn - da, 1)))
    for c, D in N['contato'].items():
        for k, (v, q, pct) in D.items():
            o, w = (R['contato'].get(c, {}).get(k) or [0.])[0], (A['contato'].get(c, {}).get(k) or [0.])[0]
            lim = LIMITE.get(k, 1.5)
            if c in A['contato'] and v > max(o * 1.15, lim) and v > w + .15 * lim:
                r.append(dict(medida=f'contato:{_curto(c)}.{k}', riot=o, antes=w, agora=v, quadro=q, quanto=round((v - w) / lim, 1)))
    atuais = {k.lower(): d for k, d in N['vfx'].items()}
    for s in A['vfx']:
        z = atuais.get(s.lower())
        x = next((d for k, d in R['vfx'].items() if k.lower() == s.lower()), None)
        y = next((d for k, d in A['vfx'].items() if k.lower() == s.lower()), None)
        if x and y and z is None:
            r.append(dict(medida=f'vfx:{s}.leitura', riot=x['leitura'], antes=y['leitura'], agora=0., quanto=9.))
        if not (x and y and z):
            continue
        if z['leitura'] < .7 * x['leitura'] and z['leitura'] < .9 * y['leitura']:
            r.append(dict(medida=f'vfx:{s}.leitura', riot=x['leitura'], antes=y['leitura'], agora=z['leitura'], quanto=round(3 * (1 - z['leitura'] / x['leitura']), 1)))
        for k, u in (('auge', 60.), ('some', 200.)):
            da, dn = abs(y[k] - x[k]) / u, abs(z[k] - x[k]) / u
            if dn > da + 1 and dn > 1.5:
                r.append(dict(medida=f'vfx:{s}.{k}', riot=x[k], antes=y[k], agora=z[k], quanto=round(dn - da, 1)))
    return sorted(r, key=lambda x: -x['quanto'])


def _pacote_igual(proj):
    """O .fantome desta versão tem os mesmos bytes da construção? -> (ok, detalhe). ok=None: ainda não há pacote."""
    from . import formatos as fm
    from .empacotar import montar
    s = entrega(proj.pasta)
    if not s.exists():
        return None, 'ainda não empacotada'
    arqs = {fm.hash_caminho(k): v for k, v in montar(proj).items()}
    with zipfile.ZipFile(s) as z:
        esperado = f'WAD/{proj.wad}.wad.client'
        if [n for n in z.namelist() if n.lower().endswith('.wad.client')] != [esperado] or z.testzip():
            return False, 'WAD ausente, extra ou arquivo corrompido'
        t = proj.trabalho / f'.confere_{_sha(s)[:8]}.wad'
        t.write_bytes(z.read(esperado))
    try:
        w = fm.Wad(t)
        dif = [k for k, d in arqs.items() if k not in w.blocos or w.ler(k) != d] + [k for k in w.blocos if k not in arqs]
    finally:
        t.unlink()
    return not dif, f'{s.name}: {len(arqs)} arquivos iguais' if not dif else f'{s.name} é de outra construção: {len(dif)} arquivos diferentes. Rode ./f empacotar {proj.nome}'


def _roda(proj, *cmd):
    r = subprocess.run([sys.executable, '-m', 'forja', *cmd], capture_output=True, text=True, cwd=estado.RAIZ)
    fim = [x for x in (r.stdout + r.stderr).splitlines() if x.strip()]
    return r.returncode == 0, ' | '.join(fim[-1:])[:300]


def validar(proj, a):
    p = proj.pasta; e = estado.ler(p); d = _dir(p); m = estado.marca(p)
    abertos = [x for x in e['pedidos'] if x['situacao'] == 'aberto']
    I = {x['id']: _ler(d / f'{x["id"]}.json') for x in abertos}
    erros = [msg for x in abertos for msg in pendencias(p, x, I[x['id']])]
    if erros or not abertos:
        sys.exit('\n'.join(erros) or 'nenhum pedido aberto')
    assinaturas = {k: entradas(p, v) for k, v in I.items()}
    versao, pacote, excecoes = ferramenta(), estado._assinatura([entrega(p)]), estado._assinatura([d / 'aceitas.json'])
    avisos = []
    print('medindo e reutilizando comparações válidas...', flush=True)
    R, N = fotografia(proj, True), fotografia(proj)
    E, rx = _estruturas(proj)
    itens = []
    def diz(nome, ok, detalhe, lista=()):
        itens.append(dict(nome=nome, ok=ok, detalhe=detalhe, lista=list(lista)))
    esperados = [f'{k}:{c}' for k, L in N['lista'].items() for c in L]
    originais = {f'{k}:{c}' for k, L in R['lista'].items() for c in L}
    extras = set(esperados) - originais
    if extras:
        avisos.append('sem clipe equivalente na Riot: ' + ', '.join(sorted(extras)))
    faltam = [c for c in esperados if c not in N['clipes'] or c not in N['contato'] or
              (c in originais and (c not in R['clipes'] or (R['clipes'][c] and not N['clipes'][c])))]
    vazios = [c for c in esperados if c not in faltam and not N['clipes'][c]]
    falhas = [*faltam, *(f'{v} {k}: {s}' for v, foto in [('Riot', R), ('nova', N)] for k, s in foto['erros'].items())]
    falhas.extend(sorted(originais - set(esperados)))
    declarados = {rel for m in proj.modelos() for rel in ProjetoExportado(p, leitura=True).anims(m).values()}
    falhas.extend(f'ANM fora dos modelos: {arq.relative_to(proj.pacote)}' for arq in proj.pacote.rglob('*.anm')
                  if arq.relative_to(proj.pacote).as_posix() not in declarados)
    if vazios:
        avisos.append('clipes sem medidas funcionais: ' + ', '.join(vazios))
    if not proj.cfg.get('colisao', {}).get('pares'):
        avisos.append('sem pares de colisão em skin.toml')
    for c, medidas in N['contato'].items():
        for a1, a2 in proj.cfg.get('colisao', {}).get('pares', []):
            if f'{a1} dentro de {a2}' not in medidas:
                falhas.append(f'{c}: par sem medição, {a1} e {a2}')
    if any(i['tipo'] == 'efeito' for i in I.values()) and not all(any(f['vfx'].values()) for f in (R, N)):
        falhas.append('efeitos sem comparação mensurável')
    sem_leitura = [s for s, v in N['vfx'].items() if not v]
    if sem_leitura:
        avisos.append('efeitos sem leitura mensurável: ' + ', '.join(sem_leitura))
    medidos = len(esperados) - len(faltam) - len(vazios)
    diz('cobertura', medidos > 0 and not falhas, f'{medidos} de {len(esperados)} clipes, {len(N["contato"])} com contato, {len(N["vfx"]) - len(sem_leitura)} efeitos medidos', falhas)
    for x in abertos:
        inv = I[x['id']]
        c = (inv or {}).get('conclusao')
        for k in (c or {}).get('criterios', []):
            k['agora'] = valor(N, k['medida'], E.get('nova'))
            k['ok'] = k['agora'] is not None and k['faixa'][0] <= k['agora'] <= k['faixa'][1]
        if c and c.get('criterios'):
            ruim = [k for k in c['criterios'] if not k['ok']]
            t = lambda k: f'{k["medida"]}: antes {_n(k["antes"])}, agora {_n(k["agora"])}, alvo {_n(k["faixa"][0])} a {_n(k["faixa"][1])}, Riot {_n(k["riot"])}'
            diz(f'criterios {x["id"]}', not ruim, f'{len(c["criterios"]) - len(ruim)} de {len(c["criterios"])}', map(t, ruim))
    partidas = {(inv or {}).get('antes') for inv in I.values()} - {None}
    P = {}
    for f in partidas:
        partida = _ler(d / f)
        removidos = sorted(partida['clipes'].keys() - N['clipes'].keys())
        if partida['erros']:
            diz('comparação inicial', False, 'erros na versão de partida', partida['erros'].items())
        if removidos:
            diz('clipes removidos', False, 'faltam variantes da versão de partida', removidos)
        for q in pioras(R, partida, N):
            if q['medida'] not in P or P[q['medida']]['quanto'] < q['quanto']:
                P[q['medida']] = q
    aceitas = [z for z in _ler(d / 'aceitas.json', []) if z.get('marca') == m]
    novas = [q for q in P.values() if q['medida'] not in {z['medida'] for z in aceitas}]
    t = lambda q: f'{q["medida"]}: Riot {_n(q["riot"])}, antes {_n(q["antes"])}, agora {_n(q["agora"])}' + (f' (quadro {q["quadro"]})' if 'quadro' in q else '')
    if partidas:
        diz('regressoes', not novas, f'{len(novas)} por explicar, {len(P) - len(novas)} aceitas', map(t, sorted(novas, key=lambda q: -q['quanto'])))
    if rx:
        anteriores = [_ler(d / f)['riscos'] for f in partidas]
        graves = [y for y in rx['riscos'] if y['grave'] and any(y not in riscos for riscos in anteriores)]
        diz('estrutura', not graves, f'{len(rx["riscos"])} diferenças com efeito no movimento, {len(graves)} graves criadas por nós', (f'{y["titulo"]}: {y["efeito"]}' for y in graves))
    if not proj.cfg.get('sintetico'):
        ok, fim = _roda(proj, 'conferir', str(p))
        diz('integridade', ok, fim)
        ok, fim = _pacote_igual(proj)
        diz('pacote', ok, fim)
    if m != estado.marca(p) or pacote != estado._assinatura([entrega(p)]) or versao != ferramenta():
        sys.exit('a construção, a ferramenta ou o pacote mudou durante a validação')
    r = dict(marca=m, ferramenta=versao, entrega=pacote, excecoes=excecoes, quando=estado.agora(), itens=itens, avisos=avisos,
             aceitas=[dict(z, casos=int(z['medida'] in P)) for z in aceitas], investigacoes=assinaturas,
             criterios={k: v['conclusao'].get('criterios', []) for k, v in I.items()}, regressoes=list(P.values()))
    (proj.trabalho / 'validacao.json').write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding='utf8')
    for i in itens:
        print(f'{"ok   " if i["ok"] else "falta" if i["ok"] is None else "FALHA"} {i["nome"]:28} {i["detalhe"]}')
        for z in i['lista'][:a.mostrar]:
            print('       -', z)
        if len(i['lista']) > a.mostrar:
            print(f'       ... e mais {len(i["lista"]) - a.mostrar}: trabalho/validacao.json')
    erros, avisos = portao(p, e, m)
    for aviso in avisos:
        print('Ressalva:', aviso)
    if erros:
        sys.exit('\n'.join(erros))
    print('Medidas em ordem. Agora as provas e o crítico: ./f estado rodada ' + proj.nome)


def _n(v):
    return '–' if v is None else f'{v:.4g}'


