"""Junta os capítulos .md num HTML só, com sumário, busca e imagens embutidas. Abre sem internet.

    .venv/bin/python docs/manual/gerar.py              escreve docs/manual/manual.html
    .venv/bin/python docs/manual/gerar.py --conferir   só confere links, imagens, números e comandos citados

Só entende o Markdown que o manual usa: títulos, parágrafos, listas (um nível), caixas de marcar, tabelas, citações, código, imagens com legenda,
links, negrito e itálico. Sai com erro se um link ou imagem não existir, se um comando `./f` citado não existir, ou se sobrar imagem sem uso.
"""
import argparse
import base64
import html
import io
import re
import sys
import unicodedata
from pathlib import Path

from PIL import Image

import numeros

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
IMG = AQUI / 'img'
ORDEM = ['README.md', *sorted(p.name for p in AQUI.glob('[0-9][0-9]_*.md'))]
LARGURA = 1800                                                        # imagem maior que isto é reduzida: o texto tem 860 px de largura, e o clique amplia
AVISO = 'Alguns números desta página ainda são provisórios: a base está sendo medida de novo. As conclusões não devem mudar.'
erros = []


def ancora(t):
    t = unicodedata.normalize('NFD', re.sub(r'<[^>]+>|[`*]', '', t)).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', t).strip('-')


def embutir(nome):
    p = AQUI / nome
    if not p.exists():
        erros.append(f'imagem que não existe: {nome}')
        return '', 1, 1
    if p.suffix == '.svg':
        t = p.read_text(encoding='utf-8')
        w, h = map(float, re.search(r"viewBox=['\"]0 0 ([\d.]+) ([\d.]+)", t).groups())
        return 'data:image/svg+xml;base64,' + base64.b64encode(t.encode()).decode(), int(w), int(h)
    i = Image.open(p).convert('RGB')
    if i.width > LARGURA:
        i = i.resize((LARGURA, round(i.height * LARGURA / i.width)), Image.LANCZOS)
    b = io.BytesIO()
    i.save(b, 'WEBP', quality=88, method=6)
    return 'data:image/webp;base64,' + base64.b64encode(b.getvalue()).decode(), i.width, i.height


def linha(t, arq):
    """Marcação de dentro de uma linha."""
    guarda = []

    def g(x):
        guarda.append(x)
        return f'\0{len(guarda) - 1}\0'
    t = re.sub(r'`([^`]+)`', lambda m: g(f'<code>{html.escape(m[1])}</code>'), t)

    def link(m):
        rot, u = m[1], m[2]
        if re.match(r'https?://', u):
            return g(f'<a href="{html.escape(u)}" rel="noopener">') + rot + g('</a>')
        alvo = u.split('#')[0]
        if not (AQUI / alvo).exists():
            erros.append(f'{arq}: link quebrado para {u}')
        return g(f'<a href="#{Path(alvo).stem}">') + rot + g('</a>')
    t = re.sub(r'(?<!!)\[([^\]]+)\]\(((?:[^()\s]|\([^()\s]*\))+)\)', link, t)
    t = html.escape(t, quote=False)
    t = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', t)
    t = re.sub(r'(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])', r'<em>\1</em>', t)
    while '\0' in t:
        t = re.sub(r'\0(\d+)\0', lambda m: guarda[int(m[1])], t)
    return t


def capitulo(arq):
    """-> (id, título, [(id, título das seções)], html)"""
    bruto = (AQUI / arq).read_text(encoding='utf-8')
    bruto = re.sub(r'^> \*\*Figura do jogo\*\*.*?\)\): (.+)\. <!--figura (\S+)-->$', lambda m: f'![{m[1]}]({m[2]})' if (AQUI / m[2]).exists() else f'> **Figura do jogo ainda não gerada:** {m[1]}.\n', bruto, flags=re.M)
    medido = numeros.PROVISORIO and numeros.MARCA.search(bruto)
    L = re.sub(r'<!--.*?-->', '', bruto, flags=re.S).split('\n')
    cid, titulo, secoes, S, i, L2 = Path(arq).stem, '', [], [], 0, lambda t: linha(t, arq)
    especial = re.compile(r'(#{1,4} |```|> |\||!\[|[-*] |\d+\. )')
    while i < len(L):
        t = L[i]
        if not t.strip():
            i += 1
        elif t.startswith('```'):
            j = next(k for k in range(i + 1, len(L)) if L[k].startswith('```'))
            S.append(f'<pre><code>{html.escape(chr(10).join(L[i + 1:j]))}</code></pre>')
            i = j + 1
        elif m := re.match(r'(#{1,4}) (.+)', t):
            n = len(m[1])
            if n == 1:
                titulo = re.sub(r'[*`]', '', m[2])
                S.append(f'<h1>{L2(m[2])}</h1>')
                if medido:
                    S.append(f'<p class="aviso">{AVISO}</p>')
            else:
                k = f'{cid}--{ancora(m[2])}'
                if n == 2:
                    secoes.append((k, re.sub(r'[*`]', '', m[2])))
                S.append(f'<h{n} id="{k}">{L2(m[2])}</h{n}>')
            i += 1
        elif m := re.match(r'!\[([^\]]*)\]\(([^)]+)\)$', t.strip()):
            u, w, h = embutir(m[2])
            leg = ''
            if i + 1 < len(L) and re.fullmatch(r'\*.+\*', L[i + 1].strip()):
                i += 1
                leg = f'<figcaption>{L2(L[i].strip()[1:-1])}</figcaption>'
            else:
                erros.append(f'{arq}: figura sem legenda: {m[2]}')
            S.append(f'<figure><button class="amplia" aria-label="Ampliar a figura"><img src="{u}" width="{w}" height="{h}" alt="{html.escape(m[1])}" loading="lazy" decoding="async"></button>{leg}</figure>')
            usadas.add(m[2])
            i += 1
        elif t.startswith('|'):
            j = i
            while j < len(L) and L[j].startswith('|'):
                j += 1
            cel = lambda r: [c.strip() for c in re.split(r'(?<!\\)\|', r.strip()[1:-1])]
            cab, corpo = cel(L[i]), [cel(r) for r in L[i + 2:j]]
            for r in corpo:
                if len(r) != len(cab):
                    erros.append(f'{arq}: linha de tabela com {len(r)} células, e não {len(cab)}: {r[0]}')
            S.append('<div class="tabela"><table><thead><tr>' + ''.join(f'<th>{L2(c)}</th>' for c in cab) + '</tr></thead><tbody>'
                     + ''.join('<tr>' + ''.join(f'<td>{L2(c)}</td>' for c in r) + '</tr>' for r in corpo) + '</tbody></table></div>')
            i = j
        elif t.startswith('> '):
            j = i
            while j < len(L) and L[j].startswith('>'):
                j += 1
            S.append(f'<blockquote><p>{L2(" ".join(x[1:].strip() for x in L[i:j]))}</p></blockquote>')
            i = j
        elif m := re.match(r'([-*]|\d+\.) ', t):
            tag, itens = ('ul' if m[1] in '-*' else 'ol'), []
            pad = r'[-*] ' if tag == 'ul' else r'\d+\. '
            while i < len(L) and (re.match(pad, L[i]) or (L[i].startswith('  ') and L[i].strip())):
                if re.match(pad, L[i]):
                    itens.append(re.sub('^' + pad, '', L[i]))
                else:
                    itens[-1] += ' ' + L[i].strip()
                i += 1
            caixa = lambda x: f'<li class="caixa"><label><input type="checkbox"> <span>{L2(x[4:])}</span></label></li>' if x.startswith('[ ] ') else f'<li>{L2(x)}</li>'
            S.append(f'<{tag}{f" start={m[1][:-1]}" if tag == "ol" and m[1] != "1." else ""}>' + ''.join(map(caixa, itens)) + f'</{tag}>')
        else:
            j = i + 1
            while j < len(L) and L[j].strip() and not especial.match(L[j]):
                j += 1
            S.append(f'<p>{L2(" ".join(x.strip() for x in L[i:j]))}</p>')
            i = j
    return cid, titulo, secoes, '\n'.join(S)


def comandos():
    """Todo `./f X` citado existe, e toda opção também."""
    sys.path.insert(0, str(RAIZ))
    fonte = (RAIZ / 'forja/cli.py').read_text(encoding='utf-8')
    for arq in ORDEM:
        s = (AQUI / arq).read_text(encoding='utf-8')
        for m in re.finditer(r'\./f ([a-z]+)([^\n`]*)', s):
            if not re.search(rf"['\"]{m[1]}['\"]", fonte):
                erros.append(f'{arq}: comando que não existe: ./f {m[1]}')
            for o in re.findall(r'(?<=\s)--([a-z]+)', m[2].split('#')[0]):
                if not re.search(rf"--{o}\b", fonte):
                    erros.append(f'{arq}: opção que não existe: ./f {m[1]} --{o}')
        for m in re.finditer(r'`((?:base|forja|docs|skins|modelos|\.agents)/[\w./-]+)`', s):
            if not (RAIZ / m[1]).exists() and 'minha_annie' not in m[1]:
                erros.append(f'{arq}: arquivo que não existe: {m[1]}')


ESTILO = """
:root{--papel:#fbf9f4;--tinta:#1d2126;--fraca:#5b626b;--linha:#dfd9cb;--caixa:#f1ede2;--azul:#1a5fae;--laranja:#b8500f;--figura:#fbf8f1;color-scheme:light dark}
@media(prefers-color-scheme:dark){:root{--papel:#15181c;--tinta:#e6e4de;--fraca:#a2a8b0;--linha:#30353c;--caixa:#1e2227;--azul:#82b4ec;--laranja:#f0a066}}
*{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:1.5rem}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
body{margin:0;background:var(--papel);color:var(--tinta);font:17px/1.62 -apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;display:grid;grid-template-columns:300px minmax(0,1fr)}
nav{position:sticky;top:0;height:100vh;overflow:auto;border-right:1px solid var(--linha);padding:1.3rem 1.1rem 3rem;font-size:15px;line-height:1.4}
nav b{display:block;font-size:17px;margin-bottom:.8rem}
nav input{width:100%;font:inherit;padding:.5rem .65rem;border:1px solid var(--linha);border-radius:6px;background:var(--caixa);color:inherit}
nav ol,nav ul{list-style:none;margin:0;padding:0}#sumario{margin-top:1rem}
nav a{display:block;padding:.3rem .5rem;border-radius:5px;color:inherit;text-decoration:none}nav a:hover{background:var(--caixa)}
nav #sumario ul{display:none;margin:0 0 .4rem .7rem;border-left:1px solid var(--linha)}nav #sumario ul a{color:var(--fraca);font-size:14px;padding:.18rem .6rem}
nav li.aqui>a{background:var(--caixa);font-weight:600}nav #sumario li.aqui ul{display:block}
#achados a{border-bottom:1px solid var(--linha);border-radius:0;padding:.55rem .3rem}#achados small{display:block;color:var(--fraca)}#achados mark,main mark{background:#ffd76a;color:#1d2126}
#achados p{color:var(--fraca);margin:.8rem .3rem}
main{padding:2.5rem clamp(1.1rem,5vw,4.5rem) 6rem;min-width:0}
section{max-width:860px;margin:0 auto;padding-bottom:3.5rem}section+section{border-top:1px solid var(--linha);padding-top:3rem}
h1{font-size:2.05rem;line-height:1.2;letter-spacing:-.015em;margin:0 0 1rem;text-wrap:balance}h2{font-size:1.42rem;line-height:1.3;margin:2.6rem 0 .7rem;text-wrap:balance}h3{font-size:1.12rem;margin:1.9rem 0 .5rem}
p{margin:0 0 1rem}li{margin:.28rem 0}ul,ol{padding-left:1.4rem;margin:0 0 1.1rem}
a{color:var(--azul)}code{font:.88em/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:var(--caixa);padding:.08em .32em;border-radius:4px;overflow-wrap:anywhere}
pre{background:var(--caixa);border:1px solid var(--linha);border-radius:8px;padding:.85rem 1rem;overflow:auto;margin:0 0 1.2rem}pre code{background:none;padding:0;overflow-wrap:normal;font-size:.8em}
figure{margin:1.6rem 0 1.9rem}figure img{display:block;width:100%;height:auto;border-radius:8px;background:var(--figura)}figcaption{color:var(--fraca);font-size:.92rem;line-height:1.5;margin-top:.55rem}
.amplia{all:unset;display:block;width:100%;cursor:zoom-in}.amplia:focus-visible{outline:3px solid var(--azul);outline-offset:3px;border-radius:8px}
figure:has(img[data-alta]){max-width:260px}
.tabela{overflow-x:auto;margin:0 0 1.3rem}table{border-collapse:collapse;width:100%;font-size:.93rem;line-height:1.45}th,td{text-align:left;vertical-align:top;padding:.5rem .7rem .5rem 0;border-bottom:1px solid var(--linha)}th{color:var(--fraca);font-weight:600}td{min-width:5.5em}
blockquote{margin:1.3rem 0;padding:.8rem 1.1rem;background:var(--caixa);border-radius:8px}blockquote p{margin:0}
.aviso{font-size:.92rem;background:var(--caixa);color:var(--laranja);padding:.6rem .9rem;border-radius:8px}
.caixa{list-style:none;margin-left:-1.4rem}.caixa label{display:flex;gap:.6rem;align-items:baseline}
dialog{border:0;padding:0;background:#0b0d10;max-width:100vw;max-height:100vh;width:100vw;height:100vh;overflow:auto}dialog img{display:block;margin:auto;min-height:0;max-width:none;cursor:zoom-out}dialog::backdrop{background:#0b0d10}
#menu{display:none}
@media(max-width:900px){body{display:block;font-size:16.5px}#menu{display:flex;align-items:center;justify-content:space-between;position:sticky;top:0;z-index:2;background:var(--papel);border-bottom:1px solid var(--linha);padding:.55rem 1.1rem}
#menu button{font:inherit;padding:.4rem .9rem;border:1px solid var(--linha);border-radius:6px;background:var(--caixa);color:inherit}
nav{display:none;position:fixed;inset:3.4rem 0 0;height:auto;z-index:3;background:var(--papel);border:0}nav.aberto{display:block}nav b{display:none}html{scroll-padding-top:4.2rem}main{padding-top:1.6rem}h1{font-size:1.7rem}h2{font-size:1.3rem}
figure{margin-inline:-.4rem}.amplia{overflow-x:auto}figure img:not([data-alta]){min-width:620px}figure:not(:has([data-alta]))::after{content:"Arraste para o lado, ou toque para ampliar";display:block;font-size:.8rem;color:var(--fraca);opacity:.8;margin-top:.2rem}}
@media print{nav,#menu{display:none}body{display:block}section{break-before:page}}
"""

PROGRAMA = """
const N=document.querySelector('nav'),C=document.querySelector('nav input'),A=document.querySelector('#achados'),U=document.querySelector('#sumario'),D=document.querySelector('dialog');
const limpo=t=>t.normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toLowerCase();
const trechos=[];
document.querySelectorAll('main section').forEach(s=>{let id=s.id,onde=s.dataset.titulo,sub='';
 [...s.children].forEach(e=>{if(/^H[23]$/.test(e.tagName)){id=e.id;sub=e.textContent}
  const itens=e.matches('ul,ol')?[...e.children]:e.matches('.tabela')?[...e.querySelectorAll('tr')]:[e];
  itens.forEach(x=>{const t=(x.tagName==='TR'?[...x.cells].map(c=>c.textContent).join(' · '):x.textContent).trim();if(t)trechos.push({x,onde,sub,t,b:limpo(t),peso:/^H/.test(e.tagName)?2:e.tagName==='PRE'?0:1})})})});
C.addEventListener('input',()=>{const q=limpo(C.value.trim());U.hidden=q.length>1;A.replaceChildren();if(q.length<2)return;
 const p=q.split(/\\s+/),r=trechos.filter(t=>p.every(w=>t.b.includes(w))).sort((a,b)=>b.peso-a.peso).slice(0,40);
 if(!r.length){A.innerHTML='<p>Nada encontrado. Tente uma palavra só.</p>';return}
 r.forEach(t=>{const a=document.createElement('a'),i=Math.max(0,t.b.indexOf(p[0])-35);a.href='#';const s=document.createElement('small');s.textContent=t.onde+(t.sub?' › '+t.sub:'');
  a.append((i?'…':'')+t.t.slice(i,i+110)+(t.t.length>i+110?'…':''),s);
  a.onclick=e=>{e.preventDefault();N.classList.remove('aberto');t.x.scrollIntoView({block:'center'});t.x.animate([{background:'#ffd76a88'},{background:'transparent'}],{duration:2200})};A.append(a)})});
const itens=new Map([...U.querySelectorAll('li[data-c]')].map(l=>[l.dataset.c,l]));
const olho=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){itens.forEach(l=>l.classList.remove('aqui'));itens.get(e.target.id)?.classList.add('aqui')}}),{rootMargin:'-15% 0px -80% 0px'});
document.querySelectorAll('main section').forEach(s=>olho.observe(s));
document.querySelector('#menu button').onclick=()=>N.classList.toggle('aberto');
U.addEventListener('click',()=>N.classList.remove('aberto'));
document.querySelectorAll('.amplia').forEach(b=>{b.onclick=()=>{const i=b.firstChild.cloneNode();i.style.width=Math.max(innerWidth,Math.min(i.width*1.4,1800))+'px';i.style.height='auto';D.replaceChildren(i);D.showModal()}});
D.onclick=()=>D.close();
"""

if __name__ == '__main__':
    a = argparse.ArgumentParser(description='gera manual.html e confere')
    a.add_argument('--conferir', action='store_true')
    a = a.parse_args()
    usadas = set()
    caps = [capitulo(x) for x in ORDEM]
    comandos()
    erros += [f'imagem sem uso: img/{p.name}' for p in sorted(IMG.iterdir()) if f'img/{p.name}' not in usadas]
    for x in ORDEM:
        s = (AQUI / x).read_text(encoding='utf-8')
        erros += [f'{x}: marca vazia: {m[2]}' for m in numeros.MARCA.finditer(s) if not m[3]]
        if x[0].isdigit() and not ('No fim deste capítulo você vai saber' in s and '## Exercício' in s):
            erros.append(f'{x}: falta o começo ou o exercício')
    erros += numeros.caducos()
    if not a.conferir:
        menu = ''.join(f'<li data-c="{c}"><a href="#{c}">{html.escape("Começo" if c == "README" else t)}</a><ul>'
                       + ''.join(f'<li><a href="#{k}">{html.escape(s)}</a></li>' for k, s in secs) + '</ul></li>' for c, t, secs, _ in caps)
        corpo = ''.join(f'<section id="{c}" data-titulo="{html.escape(t)}">{h}</section>' for c, t, _, h in caps)
        corpo = re.sub(r'(width="(\d+)" height="(\d+)")', lambda m: m[1] + (' data-alta' if int(m[3]) > 1.4 * int(m[2]) else ''), corpo)
        t = caps[0][1]
        saida = AQUI / 'manual.html'
        saida.write_text(f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(t)}</title><style>{ESTILO}</style></head><body>'
                         f'<div id="menu"><strong>Manual</strong><button>Capítulos e busca</button></div><nav aria-label="Capítulos"><b>{html.escape(t)}</b><input type="search" placeholder="Buscar" aria-label="Buscar no manual"><div id="achados"></div><ol id="sumario">{menu}</ol></nav>'
                         f'<main>{corpo}</main><dialog aria-label="Figura ampliada"></dialog><script>{PROGRAMA}</script></body></html>', encoding='utf-8')
        print(saida, f'{saida.stat().st_size / 1e6:.1f} MB,', len(caps), 'páginas,', len(usadas), 'figuras')
    print(*erros, sep='\n')
    print(len(erros), 'problemas')
    sys.exit(1 if erros else 0)
