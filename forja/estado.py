"""Estado de uma skin e portão antes de mostrar ao dono: `./f estado ...`. Biblioteca padrão, mais Pillow e ffprobe para conferir a mídia; não toca na skin nem no pacote.

  ./f estado iniciar NOME                               cria skins/NOME/estado.json
  ./f estado pedido  NOME ID "fala literal" [--clipes run attack1]
  ./f estado prova   NOME ID IMAGEM --vi "quadro 6: ..."   o que você VIU, com número de quadro
  ./f estado cega    NOME                               1ª passagem: ação e mídias, sem a queixa do dono
  ./f estado cega    NOME ARQUIVO.json                  registra o que o revisor achou sem saber o que foi pedido
  ./f estado rodada NOME                                2ª passagem: as falas, as provas e o que só o olho fecha
  ./f estado critica NOME ARQUIVO.json                  resposta do MESMO revisor, que não fez o trabalho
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
import shutil
import subprocess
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
    return datetime.now().isoformat(timespec='microseconds')                    # a ordem das duas passagens sai daqui: em segundos, empatava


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


def geracao(p):
    """Identidade desta construção: muda quando o pacote é refeito, mesmo que saia byte a byte igual. A `marca` só vê o conteúdo."""
    d = p / 'trabalho'
    return _assinatura([], sorted((f.relative_to(d).as_posix(), f.stat().st_mtime_ns) for f in [*_arquivos(d / 'pacote'), d / 'construido.json'] if f.is_file()))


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
    fechado = not abertos and bool(e['pedidos'])
    if fechado:                                                                # aprovado também se demonstra: volta ao que o último laudo julgou
        e = _reabrir(p, e)
        abertos = [x for x in e['pedidos'] if x['situacao'] == 'aberto']
        if not abertos:
            impede.append(f'aprovado sem laudo: nenhuma validação guardada cobre estes pedidos. Registre um pedido novo e rode ./f investigar e ./f validar {p.name}')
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
        elif not midia(p / v['imagem']):
            impede.append(f"{x['id']}: a imagem ou o vídeo da prova não se decodifica ({v['imagem']})")
        elif fora := _vi_fora(p, m, v['vi'], x['clipes']):
            impede.append(f"{x['id']}: prova com quadro inválido, {fora}")
    from .integral import passagens, preserva
    from .portao import portao
    if not abertos:
        return impede, ressalva
    erros, avisos = portao(p, e, m, revisao=True)
    impede.extend(erros)
    ressalva.extend(avisos)
    *_, I, vale = passagens(e, m, _cega(p, e, previa)['rodada'], _rodada(p, e, previa)['rodada'])
    C = vale or I                                                              # quem fez as duas vota; dos outros só conta o "não". Sem par nenhum, o portão já barrou
    if not C:
        impede.append('sem crítica desta versão: skill criticar-antes-de-mostrar')
        return impede, ressalva
    ultima, falas, votos = fechado or e['voltas'] >= VOLTAS, {x['id']: x['fala'] for x in abertos}, {}
    def ruim_(r):
        return r['resposta'] == RUIM.get(r['pergunta'], 'nao') or r['resposta'] == 'igual_ao_original' and (r['pergunta'] == 'efeito_proprio' or r['pergunta'] == 'defeito_do_pedido' and (bool(SER_IGUAL.search(falas[r['item']])) or not preserva(falas[r['item']])))
    velhas = [c | dict(respostas=[r for r in c['respostas'] if r['item'] in falas and ruim_(r)]) for c in e['criticas'] if c['marca'] == m and c not in C]      # trocar a mídia ou refazer o pacote não apaga o "não" dado a esta versão
    for c in [*velhas, *C]:                                                    # um voto por crítica: respondeu por clipe? vale a pior resposta dela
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


def _reabrir(p, e):
    """O estado como era quando o último laudo foi feito: os pedidos que ele julgou voltam a abertos, só nesta cópia."""
    f = p / 'trabalho/validacao.json'
    ids = json.loads(f.read_text(encoding='utf8')).get('investigacoes', {}) if f.is_file() else {}
    return e | dict(pedidos=[x | dict(situacao='aberto') if x['id'] in ids else x for x in e['pedidos']])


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


def _vi_fora(p, m, vi, clipes):
    """None, ou o motivo: o texto cita quadro que o clipe não tem. Sem validação desta versão não há como saber, e `falta` confere depois."""
    from . import integral
    return integral.quadro_fora(vi, clipes, integral.quadros(p, m), r'\bq(?:uadros?)?\s*q?\d+(?:\s*(?:-|–|até)\s*q?\d+)?')


def citou(p, m, vi, clipes):
    if len(vi) < 60 or not re.search(r'quadros?\s*q?\d', vi, re.I):
        sys.exit('diga o que você VIU, citando quadro (ex.: "quadro 6: o quadril já virou e o peito ficou")')
    if x := _vi_fora(p, m, vi, clipes):
        sys.exit(x)


def midia(f):
    """Quantos quadros a imagem ou o vídeo tem, decodificados até o fim. 0: não é mídia, está cortada ou corrompida."""
    if not f.is_file() or f.suffix.lower() not in IMAGENS:
        return 0
    with f.open('rb') as entrada:
        cab = entrada.read(12)
        if cab.startswith(b'\x1aE\xdf\xa3') or cab[4:8] == b'ftyp':
            return _video(f)
        if not cab.startswith(ASSINATURA):
            return 0
        from PIL import Image
        entrada.seek(0)
        try:
            with Image.open(entrada) as im:
                n = getattr(im, 'n_frames', 1)
                for q in range(n):
                    im.seek(q)
                    im.load()
                return n
        except (OSError, SyntaxError, ValueError, EOFError, IndexError, Image.DecompressionBombError):
            return 0


def _video(f):
    if not shutil.which('ffprobe'):
        sys.exit(f'instale o ffmpeg para conferir o vídeo {f.name}, ou use imagem')
    r = subprocess.run(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0', '-show_entries', 'stream=nb_read_frames', '-of', 'csv=p=0', str(f)], capture_output=True, text=True)
    n = r.stdout.strip().strip(',')
    return int(n) if r.returncode == 0 and not r.stderr.strip() and n.isdigit() else 0


def prova(a):
    p = pasta(a.nome); e = ler(p); x = item(e, a.id)
    f = Path(a.imagem).resolve()
    if not midia(f):
        sys.exit(f'não é imagem nem vídeo que exista e se decodifique: {f}')
    if not any(f.is_relative_to((p / x).resolve()) for x in ('trabalho', 'entrega')):
        sys.exit(f'a prova fica em {p}/trabalho ou {p}/entrega: solta na pasta da skin ela contaria como código')
    if f.stat().st_mtime < max(hora_do_pacote(p), *(q.stat().st_mtime for q in fontes(p))):
        sys.exit('a imagem é mais velha que o código ou que o pacote: gere de novo')
    citou(p, marca(p), a.vi, x['clipes'])
    if any((y.get('prova') or {}).get('vi') == a.vi for y in e['pedidos'] if y is not x):
        sys.exit('mesmo texto de outra prova: olhe esta imagem')
    x['prova'] = {'imagem': str(f.relative_to(p.resolve())), 'vi': a.vi, 'sha': sha(f), 'marca': marca(p), 'previa': marca_previa(p), 'quando': agora()}
    gravar(p, e)


def _catalogos(p, e):
    """{pedido aberto: assinatura do catálogo congelada no plano}. Entra no selo das duas passagens: outra base, outra revisão."""
    from . import integral
    invs = {x['id']: integral.ler(p / '.investigacao' / f"{x['id']}.json") or {} for x in e['pedidos'] if x['situacao'] == 'aberto'}
    planos = {i: integral.ler(p / integral.PASTA / v['plano']['arquivo']) or {} for i, v in invs.items() if v.get('plano')}
    return {i: z['catalogo']['assinatura'] for i, z in planos.items() if z.get('catalogo')}


def _comparavel(p, e, m):
    """As passagens comparam versões: sem plano, catálogo em ordem e laudo desta versão, recusa. Prévia sem comparar continua em ./f folha, cena e tela."""
    from . import portao
    if erros := portao.portao(p, e, m, so_base=True)[0]:
        sys.exit('A REVISÃO NÃO PODE COMEÇAR:\n- ' + '\n- '.join(erros))


def _rodada(p, e, previa):
    itens = []
    for x in e['pedidos']:
        if x['situacao'] != 'aberto':
            continue
        v = x.get('prova') or {}
        itens.append(dict(id=x['id'], fala=x['fala'], clipes=x['clipes'], imagem=v.get('imagem'),
                          sha=v.get('sha'), retornos=[j['fala'] for j in e['vereditos'] if j['id'] == x['id'] and j['juizo'] == 'rejeitado']))
    catalogo = _catalogos(p, e)
    return dict(skin=p.name, rodada=_assinatura([PERGUNTAS], previa, geracao(p), itens, catalogo), catalogo=catalogo, pedidos=itens)


def _acao(p, e):
    """(clipes da ação, direções escritas sem a queixa) dos pedidos abertos, pelos planos."""
    from . import integral
    clipes, direcoes = set(), []
    for x in e['pedidos']:
        inv = integral.ler(p / '.investigacao' / f"{x['id']}.json") if x['situacao'] == 'aberto' else None
        if inv and inv.get('plano'):
            z = integral.ler(p / integral.PASTA / inv['plano']['arquivo']) or {}
            clipes |= set(z.get('acao', {}))
            direcoes += [z['direcao']] if z.get('direcao') and x['fala'] not in z['direcao'] else []
    return sorted(clipes), direcoes


def _cega(p, e, previa):
    """Material da passagem cega: nada aqui cita a queixa, a causa nem o que foi mudado."""
    midias = [dict(imagem=x['prova']['imagem'], sha=x['prova']['sha']) for x in e['pedidos'] if x['situacao'] == 'aberto' and x.get('prova')]
    clipes, direcoes = _acao(p, e)
    return dict(skin=p.name, rodada=_assinatura([], 'cega', previa, geracao(p), clipes, direcoes, midias, sorted(_catalogos(p, e).values())), acoes=clipes, direcao=direcoes, midias=midias)


def selos(p, e):
    """(selo da passagem cega, selo da informada) desta construção: pacote refeito pede as duas de novo."""
    previa = marca_previa(p)
    return _cega(p, e, previa)['rodada'], _rodada(p, e, previa)['rodada']


def _json(p, arquivo):
    if not Path(arquivo).is_file():
        sys.exit(f'não achei a resposta: {arquivo}')
    if Path(arquivo).resolve() in [f.resolve() for f in fontes(p)]:
        sys.exit(f'guarde a resposta em {p}/trabalho: solta na pasta da skin ela contaria como código')
    t = Path(arquivo).read_text(encoding='utf8')
    try:
        return json.loads(t[t.index('{'):t.rindex('}') + 1])                    # aceita a cerca de código e o texto em volta
    except ValueError:
        sys.exit('a resposta não é um JSON')


def cega(a):
    """Primeira passagem. Sem ARQUIVO, imprime o que entregar ao revisor; com ele, registra a resposta."""
    from . import integral
    p = pasta(a.nome); e = ler(p); m, previa = marca(p), marca_previa(p)
    _comparavel(p, e, m)
    dados = _cega(p, e, previa)
    if not a.arquivo:
        if not dados['midias'] or any(not (p / x['imagem']).is_file() or sha(p / x['imagem']) != x['sha'] for x in dados['midias']):
            sys.exit('falta prova atual para a passagem cega')
        print(json.dumps(dados, ensure_ascii=False, indent=2))
        return print('\nEntregue isto e as mídias de original, partida e nova, sem a fala do dono. Resposta: {"skin", "rodada", "quem", "independente": true só se quem revisa não editou, '
                     '"achados": [{"regiao", "quadros", "onde": "o que se vê", "gravidade": "bloqueante" ou "observacao", "preexistente": true/false, "imagem"}]}', file=sys.stderr)
    c = _json(p, a.arquivo)
    if not isinstance(c, dict) or c.get('skin') != p.name or c.get('rodada') != dados['rodada'] or not str(c.get('quem') or '').strip() or type(c.get('independente')) is not bool:
        sys.exit(f'passagem cega sem autoria, sem dizer se é independente ou de outra rodada. Entregue a saída de ./f estado cega {p.name}')
    try:
        achados = integral.achados(c, integral.quadros(p, m))
    except ValueError as x:
        sys.exit(str(x))
    if any(x['rodada'] == dados['rodada'] and x['quem'] == c['quem'] for x in e.get('cegas', [])):
        sys.exit('este revisor já fez a passagem cega desta versão: achado da primeira passagem não se apaga')
    e.setdefault('cegas', []).append(dict(quando=agora(), marca=m, geracao=geracao(p), rodada=dados['rodada'], quem=c['quem'], independente=c['independente'], achados=achados))
    gravar(p, e)
    print(f'registrada: {len(achados)} achados' + ('' if c['independente'] else '. Autorrevisão não libera: diga ao dono que faltou revisor independente'))


def rodada(a):
    p = pasta(a.nome)
    previa = marca_previa(p)
    e = ler(p)
    _comparavel(p, e, marca(p))
    dados = _rodada(p, e, previa)
    for x in dados['pedidos']:
        if not x['imagem'] or item(e, x['id'])['prova'].get('previa') != previa or not (p / x['imagem']).is_file() or sha(p / x['imagem']) != x['sha']:
            sys.exit(f"{x['id']}: falta prova atual para a crítica")
    print(json.dumps(dados | _a_ler(p, e), ensure_ascii=False, indent=2))


def _a_ler(p, e):
    """O que o registro integral deixou para o olho, junto do formato da resposta. Fora do selo: só a prova e as falas o definem."""
    from . import integral
    from .portao import ler as abre
    v = abre(p / 'trabalho/validacao.json')
    invs = {x['id']: abre(p / '.investigacao' / f"{x['id']}.json") for x in e['pedidos'] if x['situacao'] == 'aberto'}
    if not v or not v.get('integral') or not all(invs.values()):
        return {}
    erros, _, itens = integral.conferir(p, e, marca(p), v, invs, _config(p), selos(p, e))
    return dict(leituras_pedidas=integral.pendentes(itens), quadros_por_clipe=integral.quadros(p, marca(p)), sem_registro=erros if not itens else [], formato_extra=dict(
        achados='lista como na passagem cega: o que viu agora, inclusive fora do pedido',
        leituras='[{"verificacao", "clipes", "resposta": "ok" ou "defeito", "quadros", "onde": "o que se vê", "imagem"}], uma para cada leitura pedida. `quadros` vale para cada clipe citado: com durações diferentes, "run 0-2, idle1 0-42"',
        retorno='em defeito_do_pedido, "retorno": 1 responde à primeira rejeição, 2 à segunda. Cada uma tem resposta própria'))


def critica(a):
    from . import integral
    p = pasta(a.nome); e = ler(p)
    c = _json(p, a.arquivo)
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
    _comparavel(p, e, m)
    Q = integral.quadros(p, m)
    for r in c['respostas']:
        if x := integral.quadro_fora(r['quadros'], item(e, r['item'])['clipes'], Q):
            sys.exit(f"{r['item']}/{r['pergunta']}: {x}")
    selo = _rodada(p, e, previa)['rodada']
    if c.get('skin') != p.name or c.get('rodada') != selo or not str(c.get('quem') or '').strip():
        sys.exit('crítica sem autoria ou de outra rodada. Envie ao crítico a saída de ./f estado rodada ' + p.name)
    if any(x.get('rodada') == selo and x['respostas'] == c['respostas'] for x in e['criticas']):
        sys.exit('esta crítica já foi registrada')
    e['voltas'] += not e['criticas'] or e['criticas'][-1]['marca'] != m or e['voltas'] == 0       # volta = versão criticada, não crítica
    try:
        extra = dict(achados=integral.achados(c, Q) if 'achados' in c else [], leituras=integral.leituras(p, c, midia, hora_do_pacote(p), Q))
    except ValueError as x:
        sys.exit(str(x))
    e['criticas'].append({'quando': agora(), 'marca': m, 'geracao': geracao(p), 'previa': previa, 'rodada': selo, 'quem': c['quem'], 'respostas': c['respostas'], 'pior': c.get('pior', ''), **extra})
    gravar(p, e)
    print('registrada; volta', e['voltas'], 'de', VOLTAS)
    if e['criticas'][-1] not in integral.passagens(e, m, _cega(p, e, previa)['rodada'], selo)[-1]:
        print(f'Não libera: {c["quem"]} não fez a passagem cega desta rodada como revisor independente')


def contesta(a):
    """Crítico reprova até skin oficial da Riot: dá para discordar, com quadro. O dono ouve os dois lados."""
    p = pasta(a.nome); e = ler(p); x = item(e, a.id); m = marca(p)
    previa = marca_previa(p)
    if not any(r['item'] == a.id and r['pergunta'] == a.pergunta and r['resposta'] in (RUIM.get(a.pergunta, 'nao'), 'igual_ao_original') for c in e['criticas'] if c['marca'] == m for r in c['respostas']):
        sys.exit('nenhuma crítica desta versão reprovou isso')
    citou(p, m, a.vi, x['clipes'])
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
        from . import integral
        x['situacao'] = 'aprovado'
        if medidas := avaliada == atual and integral.guardar_aprovado(p, a.id, atual):
            e['vereditos'][-1]['medidas'] = medidas
        else:
            print('Aprovação guardada sem medidas: esta versão não passou por ./f validar. Nos próximos pedidos, só uma região em `protege` demonstra que ela continua valendo.')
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
            print('Antes de editar, ./f investigar. Depois, ./f validar, prova, cega, rodada, crítica e estado pode. Veja docs/VALIDACAO.md.')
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
    c(cega, ('nome', {}), ('arquivo', dict(nargs='?')))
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
