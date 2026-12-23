"""Piloto controlado por um coordenador fora das sessões. Sem acesso a API de modelo."""
from collections import Counter
from hashlib import sha256
from io import BytesIO
from itertools import combinations, product
import json
import math
from pathlib import Path
from random import Random
import secrets
from subprocess import check_output, run
from tempfile import TemporaryDirectory
from time import monotonic

from PIL import Image

RAIZ = Path(__file__).resolve().parents[1]
BASE = '1379dfd6956344150dc8e3af5709e1498232af32'
PATCH = 'f42d215e2446d383ac30792a8352a502279e71d4223d8cf06026edac7c33fb5c'
TAREFAS = {
    'corrida': 'Investigue a rigidez do braço esquerdo no apoio direito em Run. Ensaie uma correção se necessária.',
    'apendices': 'Avalie a propagação até as pontas dos apêndices dorsais na corrida. Preserve as raízes.',
    'transicao': 'Avalie a passagem de Idle1 para Run. Investigue o possível salto da cabeça.',
    'virada': 'Investigue o atraso da cabeça na virada de −90°. Identifique o que só o cliente confirma.',
    'cor': 'Avalie o contraste dos ombros na câmera do jogo. Preserve o rosto aprovado.',
}
PROJETO = ('ler_projeto', 'editar_copia', 'ver_projeto', 'abrir', 'validar', 'reverter')
VISUAL = PROJETO + ('buscar', 'render', 'comparar')
LIVRE = VISUAL + ('consultar', 'curva')
FERRAMENTAS = dict(A=PROJETO, B=VISUAL, C=LIVRE, D=LIVRE)
COMUM = ('Trabalhe apenas na cópia fornecida. Preserve regiões aprovadas. '
         'Registre a decisão, os motivos e as limitações. Valide toda edição reexportada e mantenha reversão.')


def sha(dados):
    return sha256(dados).hexdigest()


def gravar(p, objeto):
    with p.open('x', encoding='utf8') as f:
        json.dump(objeto, f, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)


def assinatura(p):
    return {str(x.relative_to(p)):sha(x.read_bytes()) for x in sorted(p.rglob('*')) if x.is_file()}


def congeladas(p):
    """Aplique apenas as instruções anteriores à pesquisa visual, sem acessar a árvore de trabalho."""
    patch = Path(__file__).with_name('piloto').joinpath('instrucoes.patch').read_bytes()
    if sha(patch)!=PATCH:
        raise ValueError('delta de instruções alterado')
    def git(*args):
        return check_output(['git', *args], cwd=RAIZ)
    nomes = git('ls-tree', '-r', '--name-only', BASE, '--', 'AGENTS.md', 'CLAUDE.md',
                '.agents/skills', 'docs/DECISAO.md').decode().splitlines()
    for nome in nomes:
        destino = p/nome
        destino.parent.mkdir(exist_ok=True, parents=True)
        destino.write_bytes(git('show', BASE+':'+nome))
    run(['git','apply','--no-index','-'], cwd=p, input=patch, check=True)


def preparar(destino, arquivos, config, semente=None):
    """Recebe uma seleção explícita de entradas comuns. Nunca copia um diretório de projeto inteiro."""
    if not arquivos or not all(config.get(k) for k in ('modelo','configuracao','limites','ambiente','camera')):
        raise ValueError('faltam entradas ou configuração')
    if any(not 0 < config['limites'][k] < math.inf for k in ('segundos','tokens','custo','tentativas')):
        raise ValueError('limites inválidos')
    base = Path(destino)
    base.mkdir(parents=True, exist_ok=False)
    semente = secrets.randbits(128) if semente is None else semente
    rng = Random(semente)
    tarefas = list(product(TAREFAS,'ABCD'))
    rng.shuffle(tarefas)
    sessoes = {}
    with TemporaryDirectory() as t:
        raiz = Path(t)
        congeladas(raiz)
        for tarefa,grupo in tarefas:
            sid = '%032x'%rng.getrandbits(128)
            p = base/'sessoes'/sid
            p.mkdir(parents=True)
            for nome,corpo in arquivos.items():
                path = Path(nome)
                if (path.is_absolute() or any(k.startswith('.') or k in {'__pycache__','trabalho','entrega'}
                                              for k in path.parts)
                        or path.name in ('CLAUDE.md','AGENTS.md','estado.json','SKILL.md') or not path.parts):
                    raise ValueError('entrada indevida')
                arq = p/'projeto'/path
                arq.parent.mkdir(parents=True, exist_ok=True)
                with arq.open('xb') as f:
                    f.write(corpo)
            if grupo=='D':
                for nome in assinatura(raiz):
                    (p/nome).parent.mkdir(parents=True, exist_ok=True)
                    (p/nome).write_bytes((raiz/nome).read_bytes())
            gravar(p/'sessao.json', dict(pedido=TAREFAS[tarefa], regras=COMUM,
                ferramentas=FERRAMENTAS[grupo], **config))
            sessoes[sid] = dict(grupo=grupo, tarefa=tarefa, arquivos=assinatura(p))
    manifesto = dict(base=BASE, delta=PATCH, configuracao=config, semente=semente,
                     ordem=list(sessoes), sessoes=sessoes)
    gravar(base/'privado.json', manifesto)
    return manifesto


def executar(base, sid, modelo, ferramentas, *, simulado):
    """O adaptador recebe somente bytes da sessão e um despacho fechado. Chaves ficam no coordenador."""
    base = Path(base)
    manifesto = json.loads((base/'privado.json').read_text())
    sessao = manifesto['sessoes'][sid]
    p = base/'sessoes'/sid
    saidas = base/'resultados'/sid
    if assinatura(p)!=sessao['arquivos']:
        raise ValueError('sessão alterada')
    saidas.mkdir(parents=True,exist_ok=False)
    config = json.loads((p/'sessao.json').read_text())
    inicio = monotonic()
    chamadas, imagens = [], {}
    def chamar(nome, /, **args):
        if nome not in config['ferramentas']:
            raise ValueError('ferramenta indisponível nesta sessão')
        evento = dict(nome=nome, argumentos=args, ok=False)
        chamadas.append(evento)
        if nome=='abrir':
            dados,origem = imagens[args['id']]
            # A confirmação vem do adaptador de visão, não de uma declaração do modelo.
            resposta = ferramentas[nome](dados)
            if resposta is not True:
                raise ValueError('sem confirmação de entrega visual')
            evento.update(imagem=sha(dados),origem=origem)
        else:
            resposta = ferramentas[nome](p/'projeto', **args)
            if nome in ('ver_projeto','render','comparar'):
                ident = sha(resposta)
                with Image.open(BytesIO(resposta)) as im:
                    im.verify()
                imagens[ident] = resposta,nome
                evento['imagem'] = ident
                resposta = dict(id=ident)
        evento['ok'] = True
        return resposta
    r = modelo({n:(p/n).read_bytes() for n in sessao['arquivos']}, chamar)
    duracao = monotonic()-inicio
    if not r['decisao'] or type(r['influenciou']) is not bool:
        raise ValueError('registre a decisão e a influência')
    for campo in ('tokens','custo','regressoes','tentativas'):
        valor = r[campo]
        if type(valor) not in ((int,float) if campo=='custo' else (int,)) or not 0<=valor<math.inf:
            raise ValueError('métrica inválida')
    r['segundos'] = duracao
    r['excedeu'] = [k for k,v in config['limites'].items() if r[k]>v]
    dados,origem = imagens[r['resultado']]
    if origem!='ver_projeto':
        raise ValueError('a saída julgada deve vir do projeto')
    with Image.open(BytesIO(dados)) as img:
        # Só pixels. Exclui metadados e o caminho da versão.
        Image.frombytes('RGB',img.size,img.convert('RGB').tobytes()).save(saidas/'saida.png')
    r.update(simulado=simulado,chamadas=chamadas,
             abertas=[x['imagem'] for x in chamadas if x['nome']=='abrir' and x['ok']],
             referencia_vista=any(x.get('origem') in ('render','comparar') for x in chamadas if x['ok']),
             consulta=any(x['nome'] in ('consultar','curva') and x['ok'] for x in chamadas))
    if r['influenciou'] and not (r['referencia_vista'] or r['consulta']):
        raise ValueError('influência sem referência consultada')
    gravar(saidas/'registro.json',r)
    return r


def cegar(base):
    """Distribua somente o subdiretório cego. A chave privada é externa a ele."""
    base = Path(base)
    m = json.loads((base/'privado.json').read_text())
    rng = Random(m['semente']+1)
    pasta = base/'cego'
    pasta.mkdir()
    indice = {(x['tarefa'],x['grupo']):sid for sid,x in m['sessoes'].items()}
    duelos = [(t,list(par)) for t in TAREFAS for par in combinations('ABCD',2)]
    rng.shuffle(duelos)
    chave, cedula = {},[]
    for tarefa,grupos in duelos:
        rng.shuffle(grupos)
        par = '%032x'%rng.getrandbits(128)
        (pasta/par).mkdir()
        chave[par] = dict(tarefa=tarefa, grupos=grupos)
        tamanhos = set()
        for i,g in enumerate(grupos,1):
            origem = base/'resultados'/indice[tarefa,g]/'saida.png'
            with Image.open(origem) as im:
                tamanhos.add(im.size)
            (pasta/par/f'{i}.png').write_bytes(origem.read_bytes())
        if len(tamanhos)!=1:
            raise ValueError('quadros de tamanhos diferentes')
        cedula.append(dict(par=par,pedido=TAREFAS[tarefa],escolha=None))
    gravar(base/'chave.json',chave)
    gravar(pasta/'cedula.json',cedula)
    return cedula


def apurar(base, votos=()):
    base = Path(base)
    m = json.loads((base/'privado.json').read_text())
    chave = json.loads((base/'chave.json').read_text())
    contagens = {'humano':{},'simulado':{}}
    custos = {g:Counter() for g in FERRAMENTAS}
    vistos, sessoes,efeito = set(),{}, {'humano':{},'simulado':{}}
    for sid,x in m['sessoes'].items():
        r = json.loads((base/'resultados'/sid/'registro.json').read_text())
        sessoes[x['tarefa'],x['grupo']] = r
        c = custos[x['grupo']]
        for k in ('tokens','segundos','custo','regressoes','tentativas','influenciou','consulta','referencia_vista'):
            c[k] += r[k]
        c.update(sessoes=1, simuladas=int(r['simulado']), chamadas=len(r['chamadas']),
                 abertas=len(r['abertas']),fora_do_limite=int(bool(r['excedeu'])))
    for voto in votos:
        origem = voto['origem']
        for x in voto['cedula']:
            k = (origem,voto['avaliador'],x['par'])
            if k in vistos or x['escolha'] not in ('1','2','empate','rejeicao'):
                raise ValueError('voto inválido ou duplicado')
            vistos.add(k)
            par = chave[x['par']]
            g = par['grupos']
            selecao = x['escolha']
            resposta = g[int(selecao)-1] if selecao in ('1','2') else selecao
            contagens[origem].setdefault(''.join(sorted(g)),Counter())[resposta] += 1
            # Somente pares adjacentes com a nova ferramenta consultada e influência declarada.
            if sorted(g) in (['A','B'],['B','C']):
                condicao = max(g)
                r = sessoes[par['tarefa'],condicao]
                if r['influenciou'] and r['referencia_vista' if condicao=='B' else 'consulta']:
                    efeito[origem].setdefault(''.join(sorted(g)),Counter())[resposta] += 1
    return dict(custos=custos,votos=contagens,pares_com_influencia=efeito)
