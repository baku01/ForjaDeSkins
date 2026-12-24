"""Estado de uma skin e portão antes de mostrar ao dono: `./f estado ...`. Só biblioteca padrão; não toca na skin nem no pacote.

  ./f estado iniciar NOME                               cria skins/NOME/estado.json
  ./f estado pedido  NOME ID "fala literal" [--clipes run attack1]
  ./f estado prova   NOME ID IMAGEM --vi "quadro 6: ..."   o que você VIU, com número de quadro
  ./f estado rodada NOME                                material cego com assinatura das provas
  ./f estado critica NOME ARQUIVO.json                  resposta do crítico que não viu o trabalho
  ./f estado contesta NOME ID PERGUNTA --vi "quadro 6: ..."  registra discordância sem liberar reprovação central
  ./f estado pode    NOME                               pode mostrar ao dono? sai com 1 se não
  ./f estado veredito NOME ID aprovado|rejeitado "fala literal do dono"
  ./f estado situacao [NOME]                            resumo curto para começar a sessão
  ./f estado gancho                                     gancho Stop: segura quem diz "pronto" sem passar no portão

O que ele NÃO prova: que alguém enxergou a imagem, que a crítica está certa, nem que a frase foi mesmo do dono.
"""
import argparse
import ast
import hashlib
import json
import os
import re
import sys
import tomllib
from datetime import datetime
from functools import lru_cache
from pathlib import Path

SKINS = Path(os.environ.get('FORJA_SKINS') or Path(__file__).resolve().parents[1] / 'skins')
IMAGENS = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.mp4', '.webm', '.mov'}
VOLTAS = 3                       # críticas antes de levar ao dono com ressalvas
RUIM = {'pior_que_antes': 'sim'}  # nas outras perguntas, o ruim é "nao"
RESPOSTAS = ('sim', 'nao', 'igual_ao_original', 'nao_da_para_ver')
PERGUNTAS = Path(__file__).resolve().parents[1] / '.agents/skills/criticar-antes-de-mostrar/references/perguntas.md'
FORA = {'original', 'trabalho', 'entrega', 'referencias', '__pycache__'}      # nem fonte nem dado da skin
SER_IGUAL = re.compile(r'(?<!não )(?<!nao )\b(parec\w+|igua\w+|lembra\w*|ainda|continua\w*|mesm[ao]s?)\b[^.;,]{0,40}\b(origina\w+|padr[ãa]o|base|riot)\b|\bnada (a ver|de novo)|s[óo] (pint|mud|troc)|outra cor|recolori', re.I)      # queixa em que ser igual ao original É o defeito
ASSINATURA = (b'\x89PNG', b'\xff\xd8', b'GIF8', b'RIFF', b'\x1aE\xdf\xa3')


def agora():
    return datetime.now().isoformat(timespec='seconds')


def fontes(p):
    """Código e dados da skin, com subpastas. Fica de fora o que é gerado, cópia antiga (`copia_*`), anotação (`.md`), arquivo oculto e o próprio estado."""
    r = []
    for x in sorted(p.iterdir()):
        if x.name.startswith(('.', 'copia_')) or x.name in FORA or x.name == 'estado.json':
            continue
        r += [f for f in ([x] if x.is_file() else sorted(x.rglob('*'))) if f.is_file() and '__pycache__' not in f.parts and not f.name.startswith('.') and f.suffix != '.md']
    return r


RAIZ = Path(__file__).resolve().parents[1]


def _assinatura(arquivos, *metadados):
    """Inclui o caminho, a ausência e os bytes de cada entrada, sem carregar o pacote em memória."""
    h = hashlib.sha256(json.dumps(metadados, sort_keys=True).encode())
    for f in sorted(set(arquivos)):
        h.update(os.fsencode(f) + b'\0')
        if f.is_file():
            with f.open('rb') as entrada:
                h.update(hashlib.file_digest(entrada, 'sha256').digest())
        else:
            h.update(b'ausente')
    return h.hexdigest()


def _arquivos(pasta):
    return [f for f in pasta.rglob('*') if f.is_file() and not f.name.startswith('.')]


@lru_cache(maxsize=256)
def _importacoes(f, fonte):
    """Resolve a sintaxe sem executar a etapa, inclusive imports dentro de funções."""
    try:
        arvore = ast.parse(fonte)
    except SyntaxError as x:
        sys.exit(f'{f}, linha {x.lineno}: erro de sintaxe. Conserte e construa de novo')
    nomes = []
    for n in ast.walk(arvore):
        if isinstance(n, ast.Import):
            nomes.extend((0, a.name) for a in n.names)
        elif isinstance(n, ast.ImportFrom):
            if n.module:
                nomes.append((n.level, n.module))
            nomes.extend((n.level, '.'.join(filter(None, (n.module, a.name)))) for a in n.names if a.name != '*')
    return nomes


def _dependencias(p, etapa):
    # A etapa roda com o diretório dela e o repositório no caminho de busca.
    # Inclui também módulos locais disponibilizados no caminho do interpretador.
    locais = [Path(d).resolve() for d in sys.path if d and 'site-packages' not in Path(d).parts
              and not Path(d).is_relative_to(sys.base_prefix) and not Path(d).is_relative_to(sys.prefix)]
    raizes = tuple(dict.fromkeys([(p / etapa).parent, p, RAIZ, *locais]))
    vistos, fila = set(), [p / etapa]
    while fila:
        f = fila.pop()
        if f in vistos or not f.is_file():
            continue
        vistos.add(f)
        for nivel, nome in _importacoes(f, f.read_bytes()):
            if not nivel and nome.split('.')[0] in sys.stdlib_module_names:
                continue
            for raiz in (f.parents[nivel - 1],) if nivel else raizes:
                caminho = raiz.joinpath(*nome.split('.'))
                modulo = caminho / '__init__.py' if caminho.is_dir() else caminho.with_suffix('.py')
                if modulo.is_file():
                    fila.append(modulo)
                    fila.extend(d / '__init__.py' for d in caminho.parents if d != raiz and d.is_relative_to(raiz))
                    break
    return vistos


def _nucleo():
    return [f for f in (RAIZ / 'forja').glob('forja_nucleo.*') if f.suffix in ('.so', '.pyd')]


def _config(p):
    try:
        return tomllib.loads((p / 'skin.toml').read_text(encoding='utf8'))
    except tomllib.TOMLDecodeError as x:
        sys.exit(f'{p}/skin.toml com erro de sintaxe: {x}')


def da_etapa(p, etapa):
    """Construção: fontes alcançáveis, entradas originais, extensão usada e dados declarados."""
    arquivos = _dependencias(p, etapa)
    if RAIZ / 'forja/formatos.py' in arquivos:
        arquivos.update(_nucleo())
    arquivos.update(f for f in fontes(p) if f.suffix != '.py')
    arquivos.update(_arquivos(p / 'original'))
    arquivos.update(p / f for f in _config(p).get('dependencias', {}).get(etapa, []))
    amb = {k: v for k, v in os.environ.items() if k.startswith('FORJA_')
           and k not in ('FORJA_PROJETO', 'FORJA_RASCUNHO', 'FORJA_SKINS', 'FORJA_HASHES')}
    return _assinatura(arquivos, amb, sys.version)


def _pacote(p):
    return _assinatura(_arquivos(p / 'trabalho/pacote'))


def marca(p):
    """Aprovação artística vinculada à construção e ao conteúdo exato entregue."""
    return _assinatura(fontes(p), _pacote(p), _construido(p)['etapas'])


def marca_previa(p):
    """A troca do renderizador exige nova prova visual, sem apagar o histórico artístico."""
    codigo = RAIZ / 'forja'
    return _assinatura([*(codigo / 'blender').glob('*.py'), *_nucleo(),
                        *(codigo / f'{n}.py' for n in ('imagens', 'folhas', 'previa_vfx', 'percepcao',
                                                      'esqueleto', 'grafo', 'formatos', 'virada'))], marca(p))


def marca_diagnostico(p, dados=()):
    """O chamador fornece os caminhos dos resumos/bancos realmente consultados."""
    codigo = RAIZ / 'forja'
    return _assinatura([*(codigo / 'base').glob('*.py'), *(codigo / 'decisao').glob('*.py'),
                        *codigo.glob('regua*.json'), *_nucleo(), *map(Path, dados),
                        *(codigo / f'{n}.py' for n in ('qualidade', 'arcos', 'estudo', 'deforma', 'esqueleto',
                                                      'percepcao', 'ritmo', 'chao', 'dorso', 'trajeto', 'pernas'))],
                       marca(p))


def _construido(p):
    f = p / 'trabalho/construido.json'
    d = json.loads(f.read_text()) if f.exists() else {}
    return d if 'etapas' in d else {'etapas': {}, 'arquivos': []}


def comeca(p, etapa):
    """Antes de rodar a etapa: apaga o carimbo dela e devolve a impressão do código que vai rodar."""
    d = _construido(p)
    if d.get('pacote') != _pacote(p):
        d['etapas'].clear()  # reconstruir só a última não autentica mudanças externas nas anteriores
    d['etapas'].pop(etapa, None)
    (p / 'trabalho').mkdir(exist_ok=True)
    (p / 'trabalho/construido.json').write_text(json.dumps(d, indent=1))
    return da_etapa(p, etapa)


def construiu(p, etapa, antes, inteira=True):
    """Depois de rodar. Só carimba etapa inteira (nem rascunho nem `--extra`) cujo código não mudou enquanto ela rodava."""
    d = _construido(p)
    if inteira and da_etapa(p, etapa) == antes:
        d['etapas'][etapa] = {'marca': antes, 'vez': 1 + max((x['vez'] for x in d['etapas'].values()), default=0)}
    d['pacote'] = _pacote(p)
    d['arquivos'] = sorted(f.relative_to(p).as_posix() for f in (p / 'trabalho/pacote').rglob('*') if f.is_file() and not f.name.startswith('.'))
    (p / 'trabalho/construido.json').write_text(json.dumps(d, indent=1))


def desatualizadas(p):
    """Etapas do skin.toml cujo resultado no pacote não é o do código de agora. Uma etapa usa o que as anteriores gravaram: refeita uma, as seguintes envelhecem."""
    d = _construido(p)
    etapas = _config(p).get('etapas', [])
    if d.get('pacote') != _pacote(p):
        return etapas
    r, vez = [], 0
    for e in etapas:
        x = d['etapas'].get(e, {})
        if r or x.get('marca') != da_etapa(p, e) or x['vez'] < vez:
            r.append(e)
        else:
            vez = x['vez']
    return r


def hora_do_pacote(p):
    """Hora do arquivo mais novo já construído. 0 se nada foi construído."""
    return max((f.stat().st_mtime for f in (p / 'trabalho/pacote').rglob('*') if f.is_file() and not f.name.startswith('.')), default=0)


def perguntas():
    return set(re.findall(r'^\| ([a-z_]+) \| [^|]+ \|$', PERGUNTAS.read_text(encoding='utf8'), re.M)) - {'id'}


def sha(f):
    with f.open('rb') as entrada:
        return hashlib.file_digest(entrada, 'sha256').hexdigest()[:16]


def pasta(nome):
    p = SKINS / Path(nome).name
    if not (p / 'skin.toml').exists():
        sys.exit(f'projeto não encontrado: {p}')
    return p


def ler(p):
    f = p / 'estado.json'
    if not f.exists():
        sys.exit(f'sem estado: rode ./f estado iniciar {p.name}')
    return json.loads(f.read_text(encoding='utf8'))


def gravar(p, e):
    t = p / f'.estado.{os.getpid()}'
    t.write_text(json.dumps(e, ensure_ascii=False, indent=1) + '\n', encoding='utf8')
    t.replace(p / 'estado.json')


def item(e, i):
    for x in e['pedidos']:
        if x['id'] == i:
            return x
    sys.exit(f'pedido {i!r} não existe. Há: ' + ', '.join(x['id'] for x in e['pedidos']))


def falta(p, e):
    """-> (o que impede de mostrar, ressalvas a dizer ao dono)"""
    m, impede, ressalva = marca(p), [], []
    abertos = [x for x in e['pedidos'] if x['situacao'] == 'aberto']
    if not e['pedidos']:
        impede.append('nenhum pedido: registre a fala do dono com `pedido`')
    elif not abertos and not any(v['juizo'] == 'aprovado' and v['marca'] == m for v in e['vereditos']):
        impede.append('tudo aprovado, mas o código mudou depois da aprovação: registre como `pedido` o que mudou')
    feito = hora_do_pacote(p)
    velhas = desatualizadas(p)
    if not feito or velhas:
        impede.append('o pacote não é o do código de agora: rode ./f construir ' + p.name + (' --desde ' + velhas[0] if velhas else ''))
    if feito and max(f.stat().st_mtime for f in Path(__file__).parent.glob('*.py')) > feito:
        ressalva.append('a ferramenta (forja/) mudou depois da construção: o resultado pode sair diferente ao construir de novo')
    previa = marca_previa(p) if abertos else None
    for x in abertos:
        v = x.get('prova')
        if not v:
            impede.append(f"{x['id']}: sem prova. Abra a comparação com o original e registre o que viu")
        elif v['marca'] != m or v.get('previa') != previa:
            impede.append(f"{x['id']}: a prova é de antes da última mudança")
        elif not (p / v['imagem']).exists():
            impede.append(f"{x['id']}: a imagem sumiu ({v['imagem']})")
        elif sha(p / v['imagem']) != v.get('sha'):
            impede.append(f"{x['id']}: a imagem foi trocada depois da prova: olhe e registre de novo")
        elif (p / v['imagem']).stat().st_mtime < feito:
            impede.append(f"{x['id']}: o pacote foi refeito depois da imagem")
    from .portao import portao
    if not abertos:
        if (p / 'trabalho/validacao.json').exists() or any((p / 'entrega').glob('*.fantome')):
            erros, avisos = portao(p, e, m)
            impede.extend(erros)
            ressalva.extend(avisos)
        return impede, ressalva
    erros, avisos = portao(p, e, m)
    impede.extend(erros)
    ressalva.extend(avisos)
    selo = _rodada(p, e, previa)['rodada']
    C = [c for c in e['criticas'] if c.get('rodada') == selo and c['marca'] == m and c.get('previa') == previa and datetime.fromisoformat(c['quando']).timestamp() + 1 >= feito]
    if not C:
        impede.append('sem crítica desta versão: skill criticar-antes-de-mostrar')
        return impede, ressalva
    ultima, falas, votos = e['voltas'] >= VOLTAS, {x['id']: x['fala'] for x in abertos}, {}
    def ruim_(r):
        return r['resposta'] == RUIM.get(r['pergunta'], 'nao') or r['resposta'] == 'igual_ao_original' and (r['pergunta'] == 'efeito_proprio' or r['pergunta'] == 'defeito_do_pedido' and bool(SER_IGUAL.search(falas[r['item']])))
    for c in C:                                                                # um voto por crítica: respondeu por clipe? vale a pior resposta dela
        dela = {}
        for r in c['respostas']:
            if r['item'] in falas:
                k = r['item'], r['pergunta']
                peso = lambda x: 2 if ruim_(x) else x['resposta'] != 'nao_da_para_ver'
                if k not in dela or peso(r) > peso(dela[k]):
                    dela[k] = {**r, 'quando': c['quando']}
        for k, r in dela.items():
            votos.setdefault(k, []).append(r)
    for i in falas:
        if not any(k[0] == i for k in votos):
            impede.append(f'{i}: o crítico não respondeu sobre ele')
        elif not any(r['resposta'] != 'nao_da_para_ver' for k, v in votos.items() if k[0] == i for r in v):
            impede.append(f'{i}: o crítico não conseguiu julgar nada. Gere a imagem que ele pediu')
        elif not any(r['resposta'] != 'nao_da_para_ver' for r in votos.get((i, 'defeito_do_pedido'), [])):
            impede.append(f'{i}: nenhum crítico disse se a queixa em si foi resolvida (defeito_do_pedido)')
    for (i, q), v in votos.items():
        ruim = [r for r in v if ruim_(r)]
        bom = [r for r in v if r not in ruim and r['resposta'] != 'nao_da_para_ver']
        diz = lambda r: f"{i}/{q}, quadros {r['quadros']}: {r.get('onde', '')}"
        defesa = next((d for d in reversed(e.get('contestadas', [])) if (d['item'], d['pergunta'], d['marca'], d.get('previa')) == (i, q, m, previa)), None)
        if ruim and q in ('defeito_do_pedido', 'pior_que_antes'):
            impede.append(diz(ruim[-1]))
        elif ruim and defesa and defesa['quando'] >= ruim[-1]['quando']:
            ressalva.append(f"{diz(ruim[-1])} (quem fez discorda: {defesa['vi']})")
        elif ruim and len(ruim) >= len(bom):
            (ressalva if ultima else impede).append(diz(ruim[-1]))
        elif ruim:
            ressalva.append(f'{diz(ruim[-1])} (críticos discordam: {len(ruim)} contra {len(bom)})')
        elif bom and bom[-1]['resposta'] == 'igual_ao_original':
            ressalva.append('o original faz igual. ' + diz(bom[-1]))
        elif not bom:
            ressalva.append('não deu para ver. ' + diz(v[-1]))
    return impede, ressalva


def iniciar(a):
    p = pasta(a.nome)
    if (p / 'estado.json').exists():
        sys.exit('já existe: não sobrescrevo')
    gravar(p, {'esquema': 1, 'skin': p.name, 'ativa': True, 'voltas': 0, 'pedidos': [], 'criticas': [], 'vereditos': []})
    print('criado', p / 'estado.json')


def pedido(a):
    if not re.fullmatch(r'[\w.-]+', a.id) or a.id in ('.', '..', 'aceitas') or a.id.startswith('antes_'):
        sys.exit('ID inválido ou reservado para evidências')
    p = pasta(a.nome); e = ler(p)
    if any(x['id'] == a.id for x in e['pedidos']):
        sys.exit(f'{a.id!r} já existe. Queixa que voltou se registra com veredito ... rejeitado')
    e['pedidos'].append({'id': a.id, 'fala': a.fala, 'clipes': a.clipes, 'quando': agora(), 'situacao': 'aberto', 'rejeicoes': 0, 'prova': None})
    e['ativa'] = True
    gravar(p, e)


def citou(vi):
    if len(vi) < 60 or not re.search(r'quadros?\s*q?\d', vi, re.I):
        sys.exit('diga o que você VIU, citando quadro (ex.: "quadro 6: o quadril já virou e o peito ficou")')


def midia(f):
    if not f.is_file() or f.suffix.lower() not in IMAGENS:
        return False
    with f.open('rb') as entrada:
        cab = entrada.read(12)
    return cab.startswith(ASSINATURA) or cab[4:8] == b'ftyp'


def prova(a):
    p = pasta(a.nome); e = ler(p); x = item(e, a.id)
    f = Path(a.imagem).resolve()
    if not midia(f):
        sys.exit(f'não é imagem nem vídeo que exista: {f}')
    if not any(f.is_relative_to((p / x).resolve()) for x in ('trabalho', 'entrega')):
        sys.exit(f'a prova fica em {p}/trabalho ou {p}/entrega: solta na pasta da skin ela contaria como código')
    if f.stat().st_mtime < max(hora_do_pacote(p), *(q.stat().st_mtime for q in fontes(p))):
        sys.exit('a imagem é mais velha que o código ou que o pacote: gere de novo')
    citou(a.vi)
    if any((y.get('prova') or {}).get('vi') == a.vi for y in e['pedidos'] if y is not x):
        sys.exit('mesmo texto de outra prova: olhe esta imagem')
    x['prova'] = {'imagem': str(f.relative_to(p.resolve())), 'vi': a.vi, 'sha': sha(f), 'marca': marca(p), 'previa': marca_previa(p), 'quando': agora()}
    gravar(p, e)


def _rodada(p, e, previa):
    itens = []
    for x in e['pedidos']:
        if x['situacao'] != 'aberto':
            continue
        v = x.get('prova') or {}
        itens.append(dict(id=x['id'], fala=x['fala'], clipes=x['clipes'], imagem=v.get('imagem'),
                          sha=v.get('sha'), retornos=[j['fala'] for j in e['vereditos'] if j['id'] == x['id'] and j['juizo'] == 'rejeitado']))
    return dict(skin=p.name, rodada=_assinatura([PERGUNTAS], previa, itens), pedidos=itens)


def rodada(a):
    p = pasta(a.nome)
    previa = marca_previa(p)
    e = ler(p)
    dados = _rodada(p, e, previa)
    for x in dados['pedidos']:
        if not x['imagem'] or item(e, x['id'])['prova'].get('previa') != previa or not (p / x['imagem']).is_file() or sha(p / x['imagem']) != x['sha']:
            sys.exit(f"{x['id']}: falta prova atual para a crítica")
    print(json.dumps(dados, ensure_ascii=False, indent=2))


def critica(a):
    p = pasta(a.nome); e = ler(p)
    if not Path(a.arquivo).is_file():
        sys.exit(f'não achei a crítica: {a.arquivo}')
    t = Path(a.arquivo).read_text(encoding='utf8')
    if Path(a.arquivo).resolve() in [f.resolve() for f in fontes(p)]:
        sys.exit(f'guarde a crítica em {p}/trabalho: solta na pasta da skin ela contaria como código')
    try:
        c = json.loads(t[t.index('{'):t.rindex('}') + 1])                       # aceita a cerca de código e o texto em volta
    except ValueError:
        sys.exit('a crítica não é o JSON do modelo que está em perguntas.md')
    ids, conhece = {x['id'] for x in e['pedidos']}, perguntas()
    if not isinstance(c, dict) or not isinstance(c.get('respostas'), list) or not c['respostas'] or not all(isinstance(r, dict) for r in c['respostas']):
        sys.exit('crítica sem respostas no formato do modelo')
    for r in c['respostas']:
        if r.get('resposta') not in RESPOSTAS:
            sys.exit(f'resposta fora do modelo: {r}')
        if not all(isinstance(r.get(k), str) for k in ('pergunta', 'item')) or r['pergunta'] not in conhece:
            sys.exit(f"pergunta desconhecida: {r.get('pergunta')!r}. Há: " + ', '.join(sorted(conhece)))
        if r.get('item') not in ids:
            sys.exit(f"item desconhecido: {r.get('item')}")
        if not re.search(r'\d', str(r.get('quadros', ''))):
            sys.exit(f"{r['item']}/{r['pergunta']}: falta dizer os quadros")
        x = item(e, r['item'])
        if x['situacao'] != 'aberto' or not x.get('prova') or r.get('imagem') != x['prova']['imagem']:
            sys.exit(f"{r['item']}: a resposta precisa citar a imagem da rodada")
    m = marca(p)
    previa = marca_previa(p)
    selo = _rodada(p, e, previa)['rodada']
    if c.get('skin') != p.name or c.get('rodada') != selo or not str(c.get('quem') or '').strip():
        sys.exit('crítica sem autoria ou de outra rodada. Envie ao crítico a saída de ./f estado rodada ' + p.name)
    if any(x.get('rodada') == selo and x['respostas'] == c['respostas'] for x in e['criticas']):
        sys.exit('esta crítica já foi registrada')
    e['voltas'] += not e['criticas'] or e['criticas'][-1]['marca'] != m or e['voltas'] == 0       # volta = versão criticada, não crítica
    e['criticas'].append({'quando': agora(), 'marca': m, 'previa': previa, 'rodada': selo, 'quem': c['quem'], 'respostas': c['respostas'], 'pior': c.get('pior', '')})
    gravar(p, e)
    print('registrada; volta', e['voltas'], 'de', VOLTAS)


def contesta(a):
    """Crítico reprova até skin oficial da Riot: dá para discordar, com quadro. O dono ouve os dois lados."""
    p = pasta(a.nome); e = ler(p); item(e, a.id); m = marca(p)
    previa = marca_previa(p)
    if not any(r['item'] == a.id and r['pergunta'] == a.pergunta and r['resposta'] in (RUIM.get(a.pergunta, 'nao'), 'igual_ao_original') for c in e['criticas'] if c['marca'] == m and c.get('previa') == previa for r in c['respostas']):
        sys.exit('nenhuma crítica desta versão reprovou isso')
    citou(a.vi)
    if any(d['vi'] == a.vi and (d['item'], d['pergunta']) != (a.id, a.pergunta) for d in e.get('contestadas', [])):
        sys.exit('mesmo texto de outra defesa: diga o que se vê para esta pergunta')
    e.setdefault('contestadas', []).append({'item': a.id, 'pergunta': a.pergunta, 'vi': a.vi, 'marca': m, 'previa': previa, 'quando': agora()})
    gravar(p, e)


def pode(a):
    p = pasta(a.nome); impede, ressalva = falta(p, ler(p))
    if impede:
        print('AINDA NÃO PODE MOSTRAR:', *impede, sep='\n- ')
        sys.exit(1)
    print('Pode mostrar ao dono. Não é "pronto": quem aprova é ele.')
    if ressalva:
        print('Diga junto:', *ressalva, sep='\n- ')


def veredito(a):
    p = pasta(a.nome); e = ler(p); x = item(e, a.id)
    prova = x.get('prova') or {}
    atual = marca(p)
    avaliada = prova.get('marca', atual)
    e['vereditos'].append({'quando': agora(), 'id': a.id, 'juizo': a.juizo, 'fala': a.fala,
                           'marca': avaliada, 'prova': prova or None})
    if avaliada != atual:
        print('Veredito guardado na versão da prova. A saída atual mudou e exige nova revisão.')
    e['voltas'] = 0
    if a.juizo == 'aprovado':
        x['situacao'] = 'aprovado'
    else:
        x.update(situacao='aberto', prova=None, rejeicoes=x['rejeicoes'] + 1)
        if x['rejeicoes'] >= 2:
            print(f"{a.id}: rejeitado {x['rejeicoes']} vezes. A hipótese está errada: troque de mecanismo, não de número.")
    gravar(p, e)


def situacao(a):
    if not a.nome and not any(SKINS.glob('*/estado.json')):
        print('Nenhuma skin tem estado.json ainda: `./f estado iniciar NOME`, depois `pedido` com a fala dele.')
    ps = [pasta(a.nome)] if a.nome else [f.parent for f in sorted(SKINS.glob('*/estado.json'))]
    for p in ps:
        e = ler(p)
        if not (a.nome or e.get('ativa')):
            continue
        print(f"## {p.name}")
        if any(x['situacao'] == 'aberto' for x in e['pedidos']):
            print('Antes de editar, ./f investigar. Depois, ./f validar, prova, rodada, crítica e estado pode. Veja docs/VALIDACAO.md.')
        for x in e['pedidos']:
            r = f" (rejeitado {x['rejeicoes']}x)" if x['rejeicoes'] else ''
            print(f"- {'NÃO MEXER, aprovado' if x['situacao'] == 'aprovado' else 'ABERTO'}{r} {x['id']}: \"{x['fala']}\"")
        for v in e['vereditos'][-3:]:
            print(f"- ele disse em {v['quando'][:10]}, {v['juizo']}: \"{v['fala']}\"")


DIZ = re.compile(r'(?<!não )(?<!nao )\b(est[áa] pront[ao]|ficou pront[ao]|pront[ao] para|terminei|conclu[íi]|finalizad[ao]|pode testar|j[áa] (pode|d[áa]))|(?<!não )(?<!nao )\bpront[ao]\s*[!.]', re.I)
NEGA = re.compile(r'\b(n[ãa]o|nenhum\w*|falta\w*|ainda|antes de|quando)\b', re.I)
DE_SKIN = re.compile(r'\b(skin|clipes?|anima\w+|corrida|tent[áa]culos?|efeitos?|fantome|vers[ãa]o)\b', re.I)


def diz_pronto(t):
    """Alguma frase afirma que terminou, sem negar nem ressalvar na mesma frase"""
    return any(DIZ.search(f) and not NEGA.search(f) for f in re.findall(r'[^.!?\n]+[.!?]?', t))


def gancho(a):
    """Só age se a última mensagem diz que terminou, fala de skin e há skin ativa. Na segunda vez deixa passar, para não prender a sessão."""
    try:
        d = json.load(sys.stdin)
        t = d.get('last_assistant_message') or ''
        if d.get('stop_hook_active') or not (diz_pronto(t) and DE_SKIN.search(t)):
            return
        for f in sorted(SKINS.glob('*/estado.json')):
            e = json.loads(f.read_text(encoding='utf8'))
            if e.get('ativa') and any(x['situacao'] == 'aberto' for x in e['pedidos']):
                impede, _ = falta(f.parent, e)
                if impede:
                    print(f'Você disse que terminou, mas {f.parent.name} não passou no portão:', *impede[:6], 'Resolva, ou diga ao dono o que falta, sem dizer "pronto".', sep='\n- ', file=sys.stderr)
                    sys.exit(2)
    except (ValueError, OSError, KeyError, AttributeError, TypeError, SyntaxError) as x:      # gancho quebrado não pode travar o trabalho
        print('estado.py gancho:', x, file=sys.stderr)


def main(args=None):
    z = argparse.ArgumentParser(prog='./f estado', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = z.add_subparsers(dest='c', required=True)
    def c(f, *args):
        q = s.add_parser(f.__name__); q.set_defaults(f=f)
        for n, k in args:
            q.add_argument(n, **k)
    c(iniciar, ('nome', {}))
    c(pedido, ('nome', {}), ('id', {}), ('fala', {}), ('--clipes', dict(nargs='*', default=[])))
    c(prova, ('nome', {}), ('id', {}), ('imagem', {}), ('--vi', dict(required=True)))
    c(rodada, ('nome', {}))
    c(critica, ('nome', {}), ('arquivo', {}))
    c(contesta, ('nome', {}), ('id', {}), ('pergunta', {}), ('--vi', dict(required=True)))
    c(pode, ('nome', {}))
    c(veredito, ('nome', {}), ('id', {}), ('juizo', dict(choices=['aprovado', 'rejeitado'])), ('fala', {}))
    c(situacao, ('nome', dict(nargs='?')))
    c(gancho)
    a = z.parse_args(args)
    a.f(a)


if __name__ == '__main__':
    main()
