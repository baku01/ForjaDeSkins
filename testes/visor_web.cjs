// Comportamento do Visor no Node, sem navegador nem dependências: app.js (e comparar.js) sobre um DOM de mentira.
// Uso: node testes/visor_web.cjs [pagina_exportada.html]. Não prova desenho, layout nem clique de verdade.
// Para repetir só os casos comuns a duas versões: node testes/visor_web.cjs --controle [pasta_visor_web]
'use strict';
const fs = require('fs'), path = require('path'), vm = require('vm');
const controle = process.argv[2] === '--controle', nomeControle = 'controle de medidas e componentes brutos';
const WEB = controle && process.argv[3] || path.join(__dirname, '..', 'forja', 'visor_web');
const ler = n => fs.existsSync(path.join(WEB, n)) ? fs.readFileSync(path.join(WEB, n), 'utf8') : null;
const APP = ler('app.js'), COMPARAR = ler('comparar.js'), INDEX = ler('index.html');
const CAMERAS = 'lateral frente costas 3q jogo lado topo foto-frente foto-costas foto-lado foto-jogo reta verso direita cima'.split(' ');
const MODULOS = ['enquadramento.js', 'relogio.js', 'cenas.js', 'palco.js', 'metricas.js', 'achados.js'];                         // o que app.js usa desde o arranque
const ARRANQUE = 'ligar(); mostrar(); comecar();';

let falhas = 0, total = 0;
const igual = (a, b) => JSON.stringify(a) === JSON.stringify(b);
function confere(ok, texto) { total++; console.log(ok ? 'ok    ' : 'FALHOU', texto); if (!ok) falhas++; return !!ok; }
/* A página captura o próprio erro e segue. Aqui ele reprova: o que ela escreve em console.error ou console.warn, ou deixa sem tratar, é falha do teste em curso. */
const erros = [], curto = x => String(x && x.stack || x).split('\n').slice(0, 3).join(' | '), anota = (...a) => { erros.push(a.map(curto).join(' ')); }, reprova = nome => { for (const x of erros.splice(0)) confere(false, `${nome}: erro inesperado: ${x}`); };
let terminou = false;
process.on('exit', () => {
  if (!terminou) console.error('FALHOU suíte encerrada sem resumo');
  if (!terminou || falhas) process.exitCode = 1;
});
async function teste(nome, f) {
  if (controle && nome !== nomeControle) return;
  try { await f(); } catch (x) { confere(false, `${nome}: ${curto(x)}`); }
  await new Promise(r => setImmediate(r)); reprova(nome);
}
const espera = async () => { for (let i = 0; i < 80; i++) await new Promise(r => setImmediate(r)); };

/* ---------------------------------------------------------------- DOM de mentira */
const nada = () => new Proxy(function () {}, { get: (t, k) => k === Symbol.toPrimitive ? () => 0 : k === 'then' ? undefined : k in t && k !== 'length' && k !== 'name' ? t[k] : (t[k] = nada()), set: (t, k, v) => (t[k] = v, true), apply: () => nada() });
const todos = e => (e.children || []).flatMap(x => x && x.tag ? [x, ...todos(x)] : []);
const texto = e => typeof e === 'string' ? e : [e.textContent || '', ...(e.children || []).map(texto)].join(' ');
function acha(e, q) {
  const um = s => { const m = /^([\w-]*)(?:#([\w-]+))?(?:\.([\w-]+))?(?:\[([\w-]+)(?:=["']?([^\]"']*)["']?)?\])?$/.exec(s.trim().split(/\s+/).pop()); if (!m) return () => false;
    const [, tag, id, cl, a, v] = m; return x => (!tag || x.tag === tag) && (!id || x.id === id) && (!cl || String(x.className).split(' ').includes(cl)) && (!a || a in x.attrs && (v === undefined || x.attrs[a] === v)); };
  const L = q.split(',').map(um); return todos(e).filter(x => L.some(f => f(x)));
}
/* Largura e altura lidas do cabeçalho do WebP ou PNG da página. A amostra sintética, sem cabeçalho, vale 440. */
function tamanho(u) {
  const b = Buffer.from(String(u).split(',')[1] || '', 'base64'), t = b.toString('latin1', 12, 16);
  if (b.toString('latin1', 1, 4) === 'PNG') return [b.readUInt32BE(16), b.readUInt32BE(20)];
  if (b.length >= 30 && t === 'VP8X') return [1 + b.readUIntLE(24, 3), 1 + b.readUIntLE(27, 3)];
  if (b.length >= 30 && t === 'VP8 ') return [b.readUInt16LE(26) & 16383, b.readUInt16LE(28) & 16383];
  if (b.length >= 25 && t === 'VP8L') { const n = b.readUInt32LE(21); return [1 + (n & 16383), 1 + (n >>> 14 & 16383)]; }
  return [440, 440];
}
function mundo(demo, extra = {}) {
  const ids = {}, modais = [], ouvintes = {};
  const ouve = (k, f) => (ouvintes[k] || (ouvintes[k] = [])).push(f), emite = ev => { for (const f of ouvintes[ev.type] || []) f(ev); return true; };
  const inicial = i => { const m = new RegExp(`<([\\w-]+)\\b[^>]*\\bid="${i}"[^>]*>`).exec(INDEX) || []; const o = el(m[1] || i); o.id = i; o.hidden = /\shidden\b/.test(m[0] || ''); return o; };
  const el = tag => {
    const classes = () => String(o.className || '').split(' ').filter(Boolean);
    const o = { tag, id: '', className: '', children: [], attrs: {}, on: {}, style: nada(), dataset: {}, value: '', textContent: '', hidden: false, disabled: false, open: false, checked: false, options: [], scrollTop: 0, scrollLeft: 0, clientWidth: 900, clientHeight: 500, offsetWidth: 900, offsetHeight: 500, width: 900, height: 500,
      classList: { add: (...c) => { o.className = [...new Set([...classes(), ...c])].join(' '); }, remove: (...c) => { o.className = classes().filter(x => !c.includes(x)).join(' '); }, contains: c => classes().includes(c), toggle: (c, v) => { const poe = v === undefined ? !classes().includes(c) : !!v; o.classList[poe ? 'add' : 'remove'](c); return poe; } },
      setAttribute(k, v) { this.attrs[k] = String(v); if (k === 'id') { this.id = String(v); ids[v] = this; } if (k === 'class') this.className = String(v); if (k === 'value') this.value = String(v); if (k.startsWith('data-')) this.dataset[k.slice(5)] = String(v); },
      getAttribute(k) { return this.attrs[k] ?? null; }, hasAttribute(k) { return k in this.attrs; }, removeAttribute(k) { delete this.attrs[k]; }, toggleAttribute(k, v) { if (v) this.attrs[k] = ''; else delete this.attrs[k]; },
      addEventListener(k, f) { (this.on[k] || (this.on[k] = [])).push(f); }, removeEventListener() {},
      dispara(k, mais) { const ev = { type: k, target: this, currentTarget: this, key: '', preventDefault() {}, stopPropagation() {}, ...mais }; if (this['on' + k]) this['on' + k](ev); for (const f of this.on[k] || []) f(ev); },
      click() { this.dispara('click'); },
      append(...a) { for (const x of a) { if (x && x.tag) { x.parentNode = this; if (x.id) ids[x.id] = x; } this.children.push(x); } }, appendChild(x) { this.append(x); return x; }, prepend(...a) { this.children.unshift(...a); },
      replaceChildren(...a) { this.children = []; this.append(...a); }, insertBefore(x) { this.append(x); return x; }, insertAdjacentElement(_, x) { this.append(x); return x; }, before() {}, after(...a) { this.parentNode && this.parentNode.append(...a); }, remove() {},
      querySelector(q) { return acha(this, q)[0] || el('q'); }, querySelectorAll(q) { return acha(this, q); }, closest() { return null; }, matches(q) { return q.split(',').some(s => { const r = /^([\w-]*)(?:#([\w-]+))?(?:\.([\w-]+))?(?:\[([\w-]+)(?:=["']?([^\]"']*)["']?)?\])?$/.exec(s.trim()); return !!r && (!r[1] || this.tag === r[1]) && (!r[2] || this.id === r[2]) && (!r[3] || String(this.className).split(' ').includes(r[3])) && (!r[4] || r[4] in this.attrs); }); }, contains(x) { return x === this || todos(this).includes(x); },
      focus() {}, blur() {}, select() {}, scrollIntoView() {}, scrollTo() {}, setPointerCapture() {}, showModal() { this.open = true; modais.push(this.id || this.tag); }, show() { this.open = true; }, close() { if (this.open) { this.open = false; this.dispara('close'); } },
      getContext() { const g = nada(); g.getImageData = (x, y, w, h) => ({ data: new Uint8Array(w * h * 4) }); g.measureText = t => ({ width: String(t).length * 6 }); return g; },
      getBoundingClientRect: () => ({ left: 0, top: 0, x: 0, y: 0, width: 900, height: 500, right: 900, bottom: 500 }) };
    Object.defineProperty(o, 'firstElementChild', { get() { return this.children.find(x => x && x.tag) || el('f'); } });
    Object.defineProperty(o, 'firstChild', { get() { return this.children[0] || null; } });
    Object.defineProperty(o, 'isConnected', { get: () => true });
    return o;
  };
  const body = el('body'), doc = { body, head: el('head'), documentElement: el('html'), activeElement: null, fonts: { ready: Promise.resolve() },
    getElementById: i => ids[i] || (ids[i] = inicial(i)), createElement: el, createElementNS: (_, t) => el(t), createTextNode: t => String(t), createDocumentFragment: () => el('frag'),
    addEventListener: ouve, removeEventListener() {}, dispatchEvent: emite, querySelector: q => acha(body, q)[0] || el('q'), querySelectorAll: q => acha(body, q) };
  if (INDEX.includes('id="painel-comparacao"')) body.append(doc.getElementById('painel-comparacao'));
  const c = { document: doc, console: { ...console, error: anota, warn: anota }, URLSearchParams, AbortController, DOMException, performance, queueMicrotask,
    localStorage: { getItem: () => null, setItem() {} }, getComputedStyle: () => ({ fontFamily: 'x', getPropertyValue: () => '' }),
    requestAnimationFrame: () => 1, cancelAnimationFrame() {}, setTimeout: () => 1, clearTimeout() {}, setInterval: () => 1, clearInterval() {}, addEventListener: ouve, removeEventListener() {}, dispatchEvent: emite, Path2D: class { constructor(d) { this.L = d ? d.L.slice() : []; } moveTo(x, y) { this.L.push([x, y, 'm']); } lineTo(x, y) { this.L.push([x, y, 'l']); } },
    CustomEvent: class { constructor(type, o) { this.type = type; Object.assign(this, o); } }, Event: class { constructor(type) { this.type = type; } },
    matchMedia: () => ({ matches: false, addEventListener() {} }), ResizeObserver: class { observe() {} disconnect() {} }, devicePixelRatio: 1, innerWidth: 1280, innerHeight: 800, navigator: {}, location: { hash: '', search: '' },
    Image: class { set src(u) { [this.naturalWidth, this.naturalHeight] = tamanho(u); this.width = this.naturalWidth; this.height = this.naturalHeight; queueMicrotask(() => this.onload()); } }, ...extra };
  c.window = c; c.globalThis = c; if (demo) c.FORJA_OFFLINE = demo;
  vm.createContext(c);
  const tecla = (k, mais) => emite({ type: 'keydown', key: k, target: body, ctrlKey: false, metaKey: false, altKey: false, shiftKey: false, repeat: false, defaultPrevented: false, preventDefault() {}, stopPropagation() {}, ...mais });
  return { c, ids, doc, modais, tecla, emite };
}
const JA = { setTimeout: (f, ms) => { if (!ms) queueMicrotask(f); return 1; } };           // só os adiamentos imediatos (levas) rodam
function abrir(demo, { api, extra, janela } = {}) {
  const m = mundo(demo, janela ? { ...JA, ...extra } : extra);
  if (api) m.c.Comparacao = api;
  if (janela) vm.runInContext(COMPARAR, m.c, { filename: 'comparar.js' });
  if (ler('ligacoes.js')) vm.runInContext(ler('ligacoes.js'), m.c, { filename: 'ligacoes.js' });
  for (const n of MODULOS) vm.runInContext(ler(n), m.c, { filename: n });
  if (!APP.includes(ARRANQUE)) throw new Error('app.js mudou o arranque: ajuste ARRANQUE neste teste');
  vm.runInContext(APP.replace(ARRANQUE, 'window.__v = { desenhar, tocar, set pos(x) { relogio.pos = x; }, E, paineis, quadroEm, mudarVista, larguras, medirDoca, trocarModo, lentes, montarTabela, valoresTabela, montarMetricas, usarConjunto, filtradas, uniao, abrirEscolha: typeof abrirEscolha === "function" ? abrirEscolha : null, get pos() { return relogio.pos; }, get ativo() { return ativo; }, get catalogo() { return catalogo; }, get cameras() { return CAMERAS; } };' + ARRANQUE), m.c, { filename: 'app.js' });
  return { ...m, v: m.c.__v };
}

/* ---------------------------------------------------------------- amostra */
const JUNTAS = [['junta:braco:l:cotovelo_dobra', 'Braços', 'braco', 'esquerdo'], ['junta:perna:r:joelho_dobra', 'Pernas', 'perna', 'direito'], ['junta:braco:r:ombro_elevacao', 'Braços', 'braco', 'direito'], ['junta:mao:l:mao_alcance', 'Mãos', 'mao', 'esquerdo']];
const serie = (id, nome, regiao, lado, valores) => ({ id, nome, grupo: id.startsWith('junta:') ? 'Articulações' : 'Dorso', regiao, lado, unidade: '°', valores });
function amostra({ skins, cameras = CAMERAS, antiga = false }) {
  const D = { vista: cameras[0], '/api/catalogo': { patch: '1.1', skins } };
  if (!antiga) D.vistas = cameras;
  for (const s of skins.filter((x, i) => i < 2 || x.pacote)) {
    D['/api/clipes?id=' + s.id] = { clipes: [{ nome: 'Run', acao: 'corrida' }] };
    for (const vista of cameras) D[`/api/cena?id=${s.id}&clipe=Run&vista=${vista}`] = { id: s.id, clipe: 'Run', vista, total: 8, fps: 30, quadros: [0, 1, 2, 3, 4, 5, 6, 7], imagens: Array(8).fill('data:image/webp;base64,AA=='), eixos: [], eventos: [],
      metricas: [serie('tronco', 'Tronco', 'tronco', 'centro', [1, 2, 3, 4, 5, 6, 7, 8])] };
    D[`/api/detalhe?id=${s.id}&clipe=Run`] = { eventos: [], avisos: [], metricas: JUNTAS.map(([id, , r, l], j) => serie(id, id.split(':').pop() + ' ' + l, r, l, [0, 1, 2, 3, 4, 5, 6, 7].map(q => q * (j + 2) + (s.pacote ? 5 : 0)))) };
  }
  return D;
}
const ZED = { id: 'zed/0', campeao: 'Zed', nome: 'Zed', slot: 0 }, MEU = { id: 'mod-abc-zed/0', campeao: 'Zed', nome: 'Meu Simbionte', slot: 0, pacote: true, base: 'zed/0' };
const grande = [ZED, { id: 'ahri/0', campeao: 'Ahri', nome: 'Ahri', slot: 0 }, ...Array.from({ length: 450 }, (_, i) => ({ id: `teste/${i}`, campeao: 'Teste', nome: `Teste número ${i}`, slot: i + 1, croma: i % 5 === 0 })),
  { id: 'zoe/77', campeao: 'Zoe', nome: 'Zoe Estrela Escondida', slot: 77 }, MEU];

const cenas = w => w.v.paineis.slice(0, w.v.E.n).map(p => p.cena);

(async () => {
  await teste('página', async () => {
    const i = s => INDEX.indexOf(s);
    confere(i('/comparar.css') > 0 && i('/comparar.css') < i('</head>'), 'index.html inclui /comparar.css antes de </head>');
    confere(MODULOS.every(n => i(`src="/${n}"`) > 0 && i(`src="/${n}"`) < i('src="/app.js"')), 'index.html inclui os módulos antes de /app.js, e a exportação leva junto');
    confere(i('/comparar.js') > 0 && i('/comparar.js') < i('/app.js'), 'index.html inclui /comparar.js antes de /app.js');
    confere(COMPARAR !== null && ler('comparar.css') !== null, 'comparar.js e comparar.css existem');
  });

  await teste('catálogo grande', async () => {
    const muitos = [...grande, ...Array.from({ length: 120 }, (_, i) => ({ id: `c${i}/0`, campeao: `M${String(i).padStart(3, '0')}`, nome: `M${i}`, slot: 0 }))];
    const w = abrir(amostra({ skins: muitos }), { extra: { setTimeout: (f, ms) => { if (!ms) queueMicrotask(f); return 1; } } }); await espera();
    w.v.abrirEscolha(0); await espera();
    const lista = () => w.ids['e-skins'], itens = () => acha(lista(), 'button.skin').map(texto), conta = () => w.ids['e-conta'].textContent;
    const busca = async t => { w.ids['e-busca'].value = t; w.ids['e-busca'].dispara('input'); await espera(); return itens(); };
    await busca('');
    const grupos = acha(lista(), 'section.bloco').length;
    confere(grupos === new Set(muitos.map(x => (x.pacote ? 'm' : '') + x.campeao)).size && conta().includes(String(muitos.length)), `todos os ${grupos} personagens entram na lista, em levas`);
    confere((await busca('zoe/77')).length === 1 && itens()[0].includes('Estrela Escondida'), 'acha por id uma skin fora das primeiras 100');
    confere((await busca('estrela escondida')).length === 1, 'acha por nome, sem depender de maiúscula');
    confere((await busca('numero 449')).length >= 1 && itens().every(t => t.includes('449')), 'acha por nome sem acento');
    confere((await busca('nao-existe-zzz')).length === 0 && /Nada com esse nome/.test(texto(lista())), 'busca sem resultado diz que não achou');
    await busca('');
    const filtro = async k => { w.ids['e-tipos'].value = k; w.ids['e-tipos'].dispara('change'); await espera(); return +conta().replace(/\./g, '').split(' ')[0] || 0; };
    for (const [k, f] of [['minhas', x => x.pacote], ['base', x => !x.pacote && x.slot === 0], ['skins', x => !x.pacote && x.slot && !x.croma], ['cromas', x => x.croma], ['tudo', () => true]]) { const n = await filtro(k), certo = muitos.filter(f).length; confere(n === certo, `filtro ${k}: ${n} de ${certo}`); }
  });

  await teste('comparação, juntas e vistas', async () => {
    const ch = { ligar: 0, abrir: 0, api: null };
    const w = abrir(amostra({ skins: [ZED, MEU] }), { api: { ligar: a => { ch.ligar++; ch.api = a; }, abrir: () => { ch.abrir++; } } }); await espera();
    confere(w.v.E.extras === true && cenas(w).every(c => c && c.extras === true), 'na página exportada, que já as traz, as medidas completas entram sem clique');
    confere(cenas(w).length === 2 && cenas(w).every(Boolean), 'original e .fantome abrem lado a lado');
    const M = cenas(w).map(c => c && c.metricas);
    confere(JUNTAS.every(([id]) => M.every(m => m.has(id))), 'juntas novas fora do tronco chegam às duas cenas');
    const [a, b] = M.map(m => m.get(JUNTAS[0][0]).valores);
    confere(!igual(a, b), 'medidas do pacote e do original continuam distintas');
    for (const [i, nome] of ['Braços', 'Pernas'].entries()) { const n = i ? /joelho/ : /cotovelo/; w.v.usarConjunto(i ? 2 : 3); confere(w.v.E.sel.some(k => n.test(k)), `conjunto ${nome} seleciona a junta`); }
    for (const [k, valor] of [['regiao', 'braco'], ['lado', 'direito'], ['grupo', 'Articulações']]) { w.v.E.filtros = { busca: '', [k]: valor }; const r = w.v.filtradas(w.v.uniao()); confere(r.length && r.every(m => m[k] === valor), `filtro ${k}=${valor}: ${r.length}`); }
    w.v.E.filtros = { busca: 'ombro' }; confere(w.v.filtradas(w.v.uniao()).length === 1, 'busca de métrica acha o ombro');
    w.v.E.filtros = { busca: '', grupo: '', regiao: '', lado: '', osso: '', so: false };

    if (!confere(ch.ligar === 1 && ch.api && ['ler', 'escolher', 'ir'].every(k => typeof ch.api[k] === 'function'), `app chama Comparacao.ligar uma vez com ler, escolher e ir (${ch.ligar})`)) return;
    const s = ch.api.ler();
    confere(s.ativo === w.v.paineis[w.v.ativo].cena && s.referencia && s.ativo !== s.referencia && cenas(w).includes(s.referencia) && typeof s.ativo.metricas.get === 'function', 'ler() entrega os objetos cena reais, com Map de métricas');
    confere([s.rotuloAtivo, s.rotuloReferencia].every(t => typeof t === 'string' && /Run/.test(t)) && s.rotuloAtivo !== s.rotuloReferencia, `rótulos com skin e clipe: ${s.rotuloReferencia} x ${s.rotuloAtivo}`);
    confere(Number.isInteger(s.quadroAtivo) && Number.isInteger(s.quadroReferencia) && ['fase', 'ms'].includes(s.modo) && s.acaoAtiva === 'corrida' && s.acaoReferencia === 'corrida', `quadros, modo e ações: ${s.quadroAtivo}, ${s.quadroReferencia}, ${s.modo}, ${s.acaoAtiva}`);
    for (const k of Object.keys(w.v.E.camadas)) w.v.E.camadas[k] = false;
    const t = ch.api.ler(); confere(t.ativo === s.ativo && t.referencia === s.referencia, 'ler() não depende das camadas');
    ch.api.ir(5); confere(ch.api.ler().quadroAtivo === 5, 'ir(5) leva o ativo ao quadro 5');
    const alvo = JUNTAS[3][0]; w.v.E.sel = []; w.v.E.semCurva = [alvo]; ch.api.escolher(alvo); await espera();
    confere(w.v.E.sel.includes(alvo) && !w.v.E.semCurva.includes(alvo), 'escolher(id) põe a métrica fora do tronco na curva');
    const botao = [...Object.values(w.ids), ...todos(w.doc.body)].find(e => /comparar m[eé]tricas/i.test(texto(e)) && e.tag === 'button');
    const marca = /<button\b[^>]*\bid="([\w-]+)"[^>]*>(?:(?!<\/button>)[\s\S])*?Comparar m[eé]tricas/i.exec(INDEX);
    const alvoBotao = marca ? w.doc.getElementById(marca[1]) : botao;
    if (confere(!!alvoBotao, 'existe o botão "Comparar métricas"')) { alvoBotao.click(); await espera(); confere(ch.abrir === 1, `clique chama Comparacao.abrir (${ch.abrir})`); }

    const ids = () => w.v.paineis.slice(0, w.v.E.n).map(p => p.id + '|' + p.clipe), antes = ids(); let boas = 0;
    for (const vista of CAMERAS) { await w.v.mudarVista(vista); await espera(); if (w.v.E.vista === vista && igual(ids(), antes) && cenas(w).every(c => c && c.vista === vista && c.metricas.has(alvo)) && w.v.E.sel.includes(alvo)) boas++; }
    confere(boas === 15, `15 vistas mantêm skins, juntas e seleção (${boas}/15)`);
  });

  await teste('sem a API de comparação', async () => {
    const w = abrir(amostra({ skins: [ZED, MEU] })); await espera();
    confere(cenas(w).every(Boolean) && cenas(w).length === 2, 'app abre e compara sem window.Comparacao');
  });

  await teste('amostra antiga', async () => {
    const w = abrir(amostra({ skins: [ZED, { ...ZED, id: 'ahri/0', campeao: 'Ahri', nome: 'Ahri' }], cameras: ['lateral'], antiga: true })); await espera();
    confere(cenas(w).every(Boolean) && w.v.cameras.length === 1 && w.v.E.vista === 'lateral' && w.ids['v-depois'].disabled === true, 'página só com `vista` abre com uma câmera');
  });

  /* Posto e semelhança: só `base:medidas:*` com tema, mesma categoria e mais de 70% dos postos da referência. */
  const posto = (nome, p, mais) => ({ id: 'base:medidas:' + nome, bruto: 'base:medidas:' + nome, nome, grupo: 'Base', unidade: 'm/s', regiao: '', lado: '', osso: '', origem: 'base: medidas', descricao: '', tema: 'Ritmo', categoria: 'corre', posto: p, valores: [1, 1, 1, 1, 1, 1, 1, 1], n: 8, min: 1, max: 1, media: 1, ...mais });
  const cenaDe = L => ({ total: 8, fps: 30, extras: true, avisos: [], metricas: new Map(L.map(x => [x.id, x])) });
  const painel = m => m.doc.getElementById('painel-comparacao');
  async function janela(a, b) {
    const m = mundo(undefined, JA); vm.runInContext(ler('metricas.js'), m.c); vm.runInContext(COMPARAR, m.c, { filename: 'comparar.js' });
    m.c.Comparacao.ligar({ ler: () => ({ ativo: cenaDe(a), referencia: cenaDe(b), rotuloAtivo: 'A Run', rotuloReferencia: 'B Run', quadroAtivo: 0, quadroReferencia: 0, modo: 'fase', acaoAtiva: 'corrida', acaoReferencia: 'corrida' }), escolher() {}, ir() {} });
    painel(m).hidden = false; m.c.Comparacao.abrir(); await espera();
    return { m, rotulo: texto(acha(painel(m), 'button.cp-dist')[0]).replace(/\s+/g, ' ').trim() };
  }
  const dez = f => Array.from({ length: 10 }, (_, i) => f(i)).filter(Boolean);
  const REF = dez(i => posto('m' + i, 50));
  await teste('postos', async () => {
    const caso = async (nome, ativo, media, usados, total = 10) => {
      const { rotulo } = await janela(ativo, REF);
      confere(rotulo.includes(media === null ? 'Cobertura insuficiente' : `${media} postos`) && rotulo.includes(`${usados}/${total}`), `${nome}: "${rotulo}"`);
    };
    await caso('completa, |Δ| sem sinal', dez(i => posto('m' + i, i % 2 ? 40 : 60)), '10', 10);
    await caso('média fracionada', dez(i => posto('m' + i, i ? 50 : 75)), '2,5', 10);
    await caso('idênticos', REF, '0', 10);
    await caso('parcial acima de 70%', dez(i => i < 8 && posto('m' + i, 70)), '20', 8);
    await caso('exatamente 70% não basta', dez(i => i < 7 && posto('m' + i, 70)), null, 7);
    await caso('sem posto no ativo', dez(i => posto('m' + i, null)), null, 0);
    await caso('outra categoria não compara', dez(i => posto('m' + i, 50, { categoria: 'ataque' })), null, 0);
    await caso('categoria misturada: só a mesma escala', dez(i => posto('m' + i, 60, i < 8 ? {} : { categoria: 'parado' })), '10', 8);
    await caso('outro tema não compara', dez(i => posto('m' + i, 60, i < 3 ? { tema: 'Peso' } : {})), null, 7);
    await caso('unidade trocada não compara', dez(i => posto('m' + i, 60, i < 2 ? { unidade: '°' } : {})), '10', 8);
    await caso('resumo local com posto fica fora', dez(i => ({ ...posto('m' + i, 60), id: 'base:medidas:m' + i, bruto: 'resumo:m' + i })), null, 0);
    const muitas = f => Array.from({ length: 4000 }, (_, i) => ({ ...posto('x' + i, null), id: 'osso:' + i, bruto: 'osso:' + i, tema: '' })).concat(f);
    const { m, rotulo } = await janela(muitas(dez(i => i < 9 && posto('m' + i, 62))), muitas(REF));
    confere(rotulo.includes('12 postos') && rotulo.includes('9/10') && /4\.?010 métricas/.test(texto(painel(m))), `com 4010 métricas, postos no fim: "${rotulo}"`);
    confere(acha(painel(m), 'div.cp-linha').length <= 33, 'lista de milhares é paginada');
    acha(painel(m), 'button.cp-dist')[0].click(); await espera();
    const t = texto(acha(painel(m), 'div.cp-lista')[0]);
    confere(linhas(m).length === 10 && /P 62/.test(t) && /P 50/.test(t) && /\+12 postos/.test(t), 'o rótulo abre só as 10 com posto, mostrando P de cada lado e o Δ');
  });

  /* Pacote e oficial têm a origem escrita diferente. Quem diz que a conta é a mesma é `metodo`, explícito e não vazio. */
  const FAMILIAS = [['Braços', 'braco:l:cotovelo.angulo', 'medido do ANM (deformacoes.bracos)'], ['Superfície', 'def:superficie.braco.esticada', 'medido do ANM e da malha (deformacoes.medir)']];
  const DO_PACOTE = ', arquivos do .fantome Simbionte';
  const malha = ([grupo, id, conta], mais) => ({ id, bruto: id, nome: grupo + ' medida', grupo, unidade: '°', regiao: 'braco', lado: 'esquerdo', osso: '', origem: conta, metodo: conta, descricao: '', tema: '', categoria: '', posto: null, valores: [1, 2, 3, 4, 5, 6, 7, 8], n: 8, min: 1, max: 8, media: 4.5, ...mais });
  function linhas(m) { return acha(painel(m), 'div.cp-linha').filter(x => !x.className.includes('cp-colunas')); }
  const motivoDe = l => acha(l, 'small.cp-nota').map(texto).join(' ').trim();
  await teste('método explícito', async () => {
    const casos = [['mesmo método, origem do pacote diferente', {}, {}, ''], ['métodos distintos', {}, { metodo: 'outra conta' }, 'Métodos diferentes'],
      ['método vazio nos dois', { metodo: '' }, { metodo: '' }, 'Fontes diferentes'], ['método só em branco', { metodo: '  ' }, { metodo: '  ' }, 'Fontes diferentes'],
      ['método só de um lado', {}, { metodo: undefined }, 'Fontes diferentes'], ['mesmo método não perdoa unidade', {}, { unidade: 'cm' }, 'Unidades incompatíveis ou ausentes'],
      ['mesmo método não perdoa alvo', {}, { osso: 'R_Hand' }, 'Alvos diferentes'], ['fonte incerta continua incerta', {}, { origem: 'herdada de outro rig' }, 'Fonte incerta']];
    for (const familia of FAMILIAS) for (const [nome, doAtivo, daRef, motivo] of casos) {
      const { m } = await janela([malha(familia, { origem: familia[2] + DO_PACOTE, ...doAtivo })], [malha(familia, daRef)]);
      const L = linhas(m), veio = L.length === 1 ? motivoDe(L[0]) : `${L.length} linhas`;
      confere(veio === motivo, `${familia[0]}, ${nome}: ${veio || 'comparável'}`);
    }
  });

  /* Pares por família como a própria janela conta e explica, página por página. */
  function porFamilia(w, a, b, nome) {
    const pacote = w.v.paineis.slice(0, w.v.E.n).some(p => String(p.id).startsWith('mod-'));
    const atalho = g => acha(acha(w.doc.body, 'nav')[0], 'button').find(x => acha(x, 'span').map(texto).join('').trim() === g);
    for (const [familia] of FAMILIAS) {
      const da = c => [...c.metricas.values()].filter(x => x.grupo === familia), A = da(a), B = da(b), botao = atalho(familia);
      const juntos = A.map(x => [x, b.metricas.get(x.id)]).filter(x => x[1]);
      const mesmos = juntos.filter(([x, y]) => x.metodo && x.metodo.trim() && x.metodo === y.metodo), origens = mesmos.filter(([x, y]) => x.origem !== y.origem).length;
      const motivos = {}; let pares = 0;
      if (botao) {
        botao.click();
        const proxima = () => acha(w.doc.body, 'button').find(x => /Próxima/.test(texto(x)));
        for (;;) { for (const l of linhas(w)) { const r = motivoDe(l); if (r) motivos[r] = (motivos[r] || 0) + 1; else pares++; } if (!proxima() || proxima().disabled) break; proxima().click(); }
        atalho('Visão geral').click();
      }
      console.log(`      ${nome} · ${familia}: ${pares} pares comparáveis | ${A.length} no ativo, ${B.length} na referência, ${juntos.length} em ambos, ${mesmos.length} com o mesmo método (${origens} com origem escrita diferente) | sem par: ${JSON.stringify(motivos)}`);
      if (!pacote) continue;
      confere(A.length && B.length && mesmos.length, `${nome} · ${familia}: a página traz a família nos dois lados, com \`metodo\``);
      confere(pares > 0, `${nome} · ${familia}: há pares comparáveis entre pacote e oficial (${pares})`);
      confere(!motivos['Fontes diferentes'] || motivos['Fontes diferentes'] <= juntos.length - mesmos.length, `${nome} · ${familia}: mesmo método nunca vira "Fontes diferentes"`);
    }
  }

  /* Visão 2D (`cv:`): contorno por imagem e leitura só nos quadros desenhados. */
  const ehCv = x => /^cv:/.test(x.bruto || x.id);
  const CONTA_CV = 'lido da imagem (OpenCV)';
  const cv = (i, mais) => ({ id: 'cv:m' + i, nome: 'Silhueta ' + i, grupo: 'Visão 2D', unidade: 'px', origem: CONTA_CV, metodo: CONTA_CV, valores: [1 + i, null, 3 + i, null, 5 + i, null, 7 + i, null], ...mais });
  await teste('janela: compatibilidade da Visão 2D', async () => {
    const m2 = { ...cv(0), bruto: 'cv:m0', regiao: '', lado: '', osso: '', descricao: '', tema: '', categoria: '', posto: null, n: 4, min: 1, max: 7, media: 4 };
    const cena = mais => ({ ...cenaDe([{ ...m2 }]), vista: 'lateral', px: 440, quadros: [0, 2, 4, 6], imagens: [], ...mais });
    const casos = [['mesma vista e resolução', {}, ''], ['outra vista', { vista: 'frente' }, 'Vistas diferentes ou desconhecidas'], ['vista ausente', { vista: undefined }, 'Vistas diferentes ou desconhecidas'],
      ['outra resolução', { px: 220 }, 'Resoluções diferentes ou desconhecidas'], ['resolução desconhecida', { px: undefined }, 'Resoluções diferentes ou desconhecidas']];
    for (const [nome, daRef, motivo] of casos) {
      const m = mundo(undefined, JA); vm.runInContext(ler('metricas.js'), m.c); vm.runInContext(COMPARAR, m.c);
      m.c.Comparacao.ligar({ ler: () => ({ ativo: cena(), referencia: cena(daRef), rotuloAtivo: 'A', rotuloReferencia: 'B', quadroAtivo: 0, quadroReferencia: 0, modo: 'fase', acaoAtiva: 'corrida', acaoReferencia: 'corrida' }), escolher() {}, ir() {} });
      painel(m).hidden = false; m.c.Comparacao.abrir(); await espera();
      const L = linhas(m), veio = L.length === 1 ? motivoDe(L[0]) : `${L.length} linhas`;
      confere(veio === motivo, `cv, ${nome}: ${veio || 'comparável'}`);
      if (!motivo) confere(/4 ?\/ ?8/.test(texto(L[0] || { children: [] })), 'cv: conta só os 4 quadros lidos de 8, sem repetir a imagem segurada');
    }
  });
  function comCv(D) {
    for (const [k, c] of Object.entries(D)) if (k.startsWith('/api/cena?')) {
      const dx = k.includes('mod-') ? 3 : 0;
      Object.assign(c, { px: 440, quadros: [0, 2, 4, 6], imagens: c.imagens.slice(0, 4), contornos: [0, 1, 2, 3].map(i => [[[10 + i, 10], [100 + dx, 20], [60, 200]]]) });
      c.metricas.push(cv(0), cv(1, dx ? { valores: [9, null, 9, null, 9, null, 9, null] } : {}));
    }
    return D;
  }
  await teste('app: contornos e Visão 2D', async () => {
    const w = abrir(comCv(amostra({ skins: [ZED, MEU] })), { janela: true }); await espera();
    const b = w.doc.getElementById('contornos'), ligado = () => w.v.E.camadas.contornos;
    confere(cenas(w).every(c => c.contornos && c.contornos.length === c.imagens.length), 'as duas cenas guardam um contorno por imagem');
    confere(!ligado(), 'contornos começam desligados');
    b.click(); confere(ligado() && !b.disabled && b.getAttribute('aria-pressed') === 'true', 'o botão liga os contornos');
    b.click(); confere(!ligado() && b.getAttribute('aria-pressed') === 'false', 'e desliga');
    w.doc.getElementById('ver-visao').click(); await espera();
    const L = w.v.filtradas(w.v.uniao()); confere(L.length === 2 && L.every(x => x.grupo === 'Visão 2D'), `botão "Ver as medidas" filtra a Visão 2D: ${L.length}`);
    confere(/4 de 8 quadros/.test(w.doc.getElementById('cv-nota').textContent), 'a nota diz quantos quadros têm leitura');
    const m = cenas(w)[0].metricas.get('cv:m0'); confere(m && m.n === 4 && m.valores[1] === null, 'quadro sem leitura fica nulo, não zero');
    w.v.E.filtros = { busca: '', grupo: '', regiao: '', lado: '', osso: '', so: false };
    await dupla(w, 'sintética com cv', false);
    const n = porVisao(w); confere(n === 2, `a janela compara as 2 medidas cv (${n})`);
  });
  await teste('app: cena sem contorno ou com contagem errada', async () => {
    const semNada = abrir(amostra({ skins: [ZED, MEU] })); await espera(); semNada.doc.getElementById('contornos').click();
    confere(semNada.doc.getElementById('contornos').disabled === true && !semNada.v.E.camadas.contornos, 'sem contorno o botão fica desligado e nada é ligado');
    const D = comCv(amostra({ skins: [ZED, MEU] })); for (const [k, c] of Object.entries(D)) if (k.startsWith('/api/cena?')) c.contornos = c.contornos.slice(1);
    const w = abrir(D); await espera();
    confere(cenas(w).every(c => c.contornos === null && c.avisos.some(a => /contornos/i.test(a))), 'contagem errada de contornos é descartada com aviso');
  });

  /* Quantas medidas `cv:` a janela aberta compara, contando as páginas da família. */
  function porVisao(w) {
    const atalho = g => acha(acha(w.doc.body, 'nav')[0], 'button').find(x => acha(x, 'span').map(texto).join('').trim() === g), botao = atalho('Visão 2D');
    if (!botao) return 0;
    botao.click(); let pares = 0; const motivos = {}, proxima = () => acha(w.doc.body, 'button').find(x => /Próxima/.test(texto(x)));
    for (;;) { for (const l of linhas(w)) { const r = motivoDe(l); if (r) motivos[r] = (motivos[r] || 0) + 1; else pares++; } if (!proxima() || proxima().disabled) break; proxima().click(); }
    atalho('Visão geral').click();
    if (Object.keys(motivos).length) console.log('      cv sem par: ' + JSON.stringify(motivos));
    return pares;
  }

  /* Uma tela só: nada abre modal e o palco e o tempo continuam à vista. */
  const naTela = (w, onde) => confere(!w.modais.length && !w.doc.getElementById('palco').hidden && !w.doc.getElementById('tempo').hidden, `${onde}: sem modal${w.modais.length ? ' (abriu ' + w.modais + ')' : ''}, palco e tempo à vista`);
  const aberto = w => !painel(w).hidden;
  async function fechar(w) {
    const b = acha(painel(w), 'button').find(x => /fechar/i.test(texto(x) + (x.attrs['aria-label'] || '')));
    if (b) b.click(); else w.doc.dispatchEvent(new w.c.CustomEvent('fechar-comparacao'));
    await espera();
  }

  /* A janela ligada ao app de verdade: o que ela diz tem de bater com as cenas que o app entregou. */
  async function dupla(w, nome, familias = true) {
    w.doc.getElementById('comparar').click(); await espera();
    const botao = acha(w.doc.body, 'button.cp-dist')[0];
    if (!confere(!!botao && cenas(w).length === 2 && cenas(w).every(c => c && c.extras === true), `${nome}: janela aberta sobre a dupla, com medidas completas`)) return;
    const a = cenas(w)[w.v.ativo], b = cenas(w)[1 - w.v.ativo], tem = x => x && /^base:medidas:[^:]+$/.test(x.bruto) && x.tema && x.categoria && x.posto !== null;
    const total = [...b.metricas.values()].filter(tem);
    const par = total.map(y => [a.metricas.get(y.id), y]).filter(([x, y]) => tem(x) && x.n && y.n && x.tema === y.tema && x.categoria === y.categoria && x.unidade && x.unidade === y.unidade);
    const rotulo = texto(botao).replace(/\s+/g, ' ').trim(), m = /(\d+)(?: de |\/)(\d+)/.exec(rotulo), media = par.reduce((t, [x, y]) => t + Math.abs(x.posto - y.posto), 0) / (par.length || 1);
    const todas = new Set([...a.metricas.keys(), ...b.metricas.keys()]).size;
    console.log(`      ${nome}: rótulo "${rotulo}" | comparáveis ${m && m[1]} de ${m && m[2]} | ${a.metricas.size} e ${b.metricas.size} métricas, ${todas} na janela`);
    confere(m && +m[2] === total.length && +m[1] === par.length, `${nome}: contagem bate com as cenas (${par.length} de ${total.length})`);
    confere(par.length * 10 > total.length * 7 ? rotulo.includes(new Intl.NumberFormat('pt-BR', { maximumSignificantDigits: 5 }).format(media) + ' postos') : rotulo.includes('Cobertura insuficiente'), `${nome}: média ou insuficiência certa`);
    confere(texto(w.doc.body).replace(/\./g, '').includes(`${todas} métricas`), `${nome}: a janela organiza as ${todas} métricas`);
    if (familias) porFamilia(w, a, b, nome);
  }
  await teste('dupla sintética no app', async () => {
    const D = amostra({ skins: [ZED, MEU] });
    for (const [s, p] of [[ZED, 50], [MEU, 65]]) D[`/api/detalhe?id=${s.id}&clipe=Run`].metricas.push(...dez(i => { const x = posto('m' + i, p); return { id: x.id, nome: x.nome, grupo: x.grupo, unidade: x.unidade, origem: x.origem, tema: x.tema, categoria: x.categoria, posto: p, valores: x.valores }; }));
    for (const s of [ZED, MEU]) D[`/api/detalhe?id=${s.id}&clipe=Run`].metricas.push(...FAMILIAS.flatMap(f => Array.from({ length: 40 }, (_, i) => { const x = malha(f, { origem: f[2] + (s.pacote ? DO_PACOTE : ''), nome: f[0] + ' ' + i }); return { ...x, id: x.id + '.' + i, bruto: undefined }; })));
    const w = abrir(D, { janela: true }); await espera(); await dupla(w, 'sintética');
  });

  await teste('uma tela só', async () => {
    confere(/<aside\b[^>]*id="painel-comparacao"/.test(INDEX), 'index.html tem <aside id="painel-comparacao">');
    const w = abrir(comCv(amostra({ skins: [ZED, MEU] })), { janela: true }); await espera();
    const id = i => w.doc.getElementById(i);
    confere(painel(w).hidden === true, 'comparação começa escondida');
    id('comparar').click(); await espera();
    confere(aberto(w) && !!acha(painel(w), 'button.cp-dist')[0], '"Comparar métricas" mostra o painel com conteúdo'); naTela(w, 'comparar');
    const pico = acha(painel(w), 'button.cp-pico')[0];
    if (confere(!!pico, 'há botão de ir ao pico')) { const q = +/q(\d+)/.exec(texto(pico))[1]; pico.click(); await espera();
      const c = cenas(w)[w.v.ativo]; confere(w.v.quadroEm(c, w.v.pos) === q, `ir ao pico leva ao quadro ${q}`); naTela(w, 'pico'); }
    if (!aberto(w)) { id('comparar').click(); await espera(); }
    const curva = acha(painel(w), 'button').find(b => /Curva/.test(texto(b)) && !b.disabled);
    if (confere(!!curva, 'há botão de levar a métrica à curva')) { w.v.E.sel = []; curva.click(); await espera(); confere(w.v.E.sel.length === 1, 'trocar seleção pelo painel põe a métrica na curva'); naTela(w, 'seleção'); }
    if (!aberto(w)) { id('comparar').click(); await espera(); }
    await fechar(w); confere(!aberto(w), 'fechar esconde o painel'); naTela(w, 'fechar');
    w.tecla('x'); await espera(); confere(aberto(w), 'atalho X reabre a comparação');
    w.tecla('Escape'); await espera(); confere(!aberto(w), 'Esc fecha a comparação');
    const antes = w.v.pos; w.tecla('ArrowRight'); await espera(); confere(w.v.pos !== antes, 'depois de fechar, a seta volta a andar o tempo');
    w.doc.dispatchEvent(new w.c.CustomEvent('fechar-comparacao')); confere(!aberto(w), 'evento repetido com o painel fechado não quebra');
    for (const [botao, nome] of [['adicionar', 'catálogo'], ['catalogo', 'catálogo completo'], ['importar', 'importação'], ['ajuda', 'ajuda']]) {
      id(botao).click(); await espera(); naTela(w, nome); w.tecla('Escape'); await espera(); }
    const troca = w.v.cameras.length; await w.v.mudarVista('frente'); await espera(); confere(troca === 15 && w.v.E.vista === 'frente', 'depois dos painéis a câmera ainda troca');
  });

  await teste('movimento embutido', async () => {
    const D = comCv(amostra({ skins: [ZED, MEU] }));
    for (const x of [ZED, MEU]) {
      D['/api/clipes?id=' + x.id].clipes.push({ nome: 'Attack1', acao: 'ataque' });
      for (const k of Object.keys(D).filter(k => k.includes(`id=${x.id}&clipe=Run`))) D[k.replace('clipe=Run', 'clipe=Attack1')] = { ...D[k], ...(D[k].clipe ? { clipe: 'Attack1' } : {}) };
    }
    const w = abrir(D, { janela: true }); await espera();
    const id = i => w.doc.getElementById(i), clipes = () => w.v.paineis.slice(0, w.v.E.n).map(p => p.clipe);
    w.tecla('y'); await espera();
    confere(!id('movimento').hidden && !id('encaixe').hidden, 'Y abre o painel de movimento embutido'); naTela(w, 'movimento');
    const botao = () => acha(id('e-clipes'), 'button.skin').find(b => b.attrs['data-id'] === 'Attack1');
    if (!confere(!!botao(), 'o seletor lista o segundo movimento')) return;
    id('e-todos').checked = true; botao().click(); await espera();
    confere(clipes().every(c => c === 'Attack1') && cenas(w).every(c => c && c.extras === true), `trocar pelo seletor muda os painéis e recarrega as medidas: ${clipes()}`); naTela(w, 'troca de movimento');
    id('comparar').click(); await espera();
    const s2 = acha(painel(w), 'button.cp-dist')[0];
    confere(aberto(w) && !!s2 && /Attack1/.test(texto(painel(w))), 'volta à comparação, já no novo movimento, na mesma página'); naTela(w, 'volta à comparação');
  });

  await teste('movimento no personagem, vínculo e ligações', async () => {
    confere(INDEX.indexOf('/ligacoes.js') > 0 && INDEX.indexOf('/ligacoes.js') < INDEX.indexOf('/app.js'), 'index.html inclui /ligacoes.js antes de /app.js');
    const D = comCv(amostra({ skins: [ZED, MEU] })), NOVOS = [['Attack1', 'ataque'], ['Spell1', 'habilidade']];
    for (const x of [ZED, MEU]) {
      D['/api/clipes?id=' + x.id].clipes.push(...NOVOS.map(([nome, acao]) => ({ nome, acao })));
      for (const k of Object.keys(D).filter(k => k.includes(`id=${x.id}&clipe=Run`))) {
        if (D[k].imagens) Object.assign(D[k], { juntas: { Pelvis: Array(4).fill([10, 10]), L_Shoulder: Array(4).fill([20, 20]), L_Elbow: [[30, 30], [31, 31], null, [33, 33]], L_Hand: Array(4).fill([40, 40]) }, pais: { L_Shoulder: 'Pelvis', L_Elbow: 'L_Shoulder', L_Hand: 'L_Elbow' } });
        for (const [n] of NOVOS) D[k.replace('clipe=Run', 'clipe=' + n)] = { ...D[k], ...(D[k].clipe ? { clipe: n } : {}) };
      }
    }
    let fila = [];
    const w = abrir(D, { janela: true, extra: { requestAnimationFrame: f => fila.push(f) } });
    const roda = async () => { for (let i = 0; i < 4; i++) { await espera(); const L = fila; fila = []; for (const f of L) f(1000); } await espera(); };
    const chamadas = [], real = w.c.Ligacoes && w.c.Ligacoes.desenhar;
    if (!confere(typeof real === 'function', 'ligacoes.js define Ligacoes.desenhar')) return;
    w.c.Ligacoes.desenhar = (...a) => { chamadas.push({ i: a[2], op: a[7], c: a[1] }); return real(...a); };
    await roda();
    const id = i => w.doc.getElementById(i), P = () => w.v.paineis.slice(0, w.v.E.n), clipes = () => P().map(p => p.clipe).join(',');
    confere(P().every(p => p.sel && !p.sel.disabled && acha(p.sel, 'optgroup').length === 3 && !p.ant.disabled && !p.prox.disabled), 'cada personagem tem select agrupado por ação e setas');
    const escolhe = (p, n) => { p.sel.value = n; p.sel.dispara('change'); };
    escolhe(P()[0], 'Attack1'); await roda();
    confere(clipes() === 'Attack1,Attack1' && cenas(w).every(c => c && c.extras === true) && P().every(p => p.sel.value === 'Attack1'), 'vinculado: o select troca os dois, com medidas e seletores em dia: ' + clipes()); naTela(w, 'select do personagem');
    P()[0].prox.click(); await roda(); confere(clipes() === 'Spell1,Spell1', 'seta próximo troca em conjunto: ' + clipes());
    P()[0].ant.click(); await roda(); confere(clipes() === 'Attack1,Attack1', 'seta anterior volta: ' + clipes());
    id('vincular').click(); await roda(); confere(!w.v.E.juntos && id('vincular').getAttribute('aria-pressed') === 'false' && /soltos/.test(id('vincular-texto').textContent), 'desvincular fica visível no botão');
    escolhe(P()[0], 'Run'); await roda(); confere(clipes() === 'Run,Attack1', 'solto: cada um no seu movimento: ' + clipes());
    w.tecla('y'); await roda(); const atual = w.v.paineis[w.v.ativo];
    confere(acha(id('e-clipes'), 'button.skin').some(b => b.attrs['data-id'] === atual.clipe && b.attrs['aria-current'] === 'true'), 'o painel de busca marca o movimento escolhido no select: ' + atual.clipe);
    acha(id('e-clipes'), 'button.skin').find(b => b.attrs['data-id'] === 'Spell1').click(); await roda();
    confere(atual.clipe === 'Spell1' && atual.sel.value === 'Spell1', 'escolher no painel de busca atualiza o select do personagem'); w.tecla('Escape');
    id('vincular').click(); await roda(); confere(w.v.E.juntos && new Set(clipes().split(',')).size === 1, 'vincular de novo alinha os dois: ' + clipes());
    const eu = P()[0]; escolhe(eu, 'Run'); escolhe(eu, 'Attack1'); escolhe(eu, 'Spell1'); eu.prox.click(); await roda();
    confere(clipes() === 'Run,Run' && P().every(p => p.sel.value === 'Run' && p.estado === 'pronto' && p.cena), 'troca rápida: vence a última escolha nos dois: ' + clipes());

    const desenha = async () => { chamadas.length = 0; id('t-depois').click(); await roda(); return chamadas; };
    let C = await desenha();
    confere(C.length >= 2 && cenas(w).every(c => C.some(x => x.c === c && x.i === c.quadros.filter(q => q <= w.v.quadroEm(c, w.v.pos)).length - 1)), `o relógio desenha no canvas as duas cenas no quadro atual (${C.length} chamadas)`);
    for (const [botao, chave] of [['btn-pontos', 'partes'], ['btn-ligacoes', 'ligacoes'], ['btn-trajetoria', 'trajetoria']]) {
      const antes = w.v.E.camadas[chave]; chamadas.length = 0; id(botao).click(); await roda();
      const veio = chamadas.length && chamadas[chamadas.length - 1].op[chave];
      confere(w.v.E.camadas[chave] === !antes && veio === !antes && id(botao).getAttribute('aria-pressed') === String(!antes), `${botao} ${antes ? 'desliga' : 'liga'} e o desenho recebe ${veio}`);
      id(botao).click(); await roda(); confere(w.v.E.camadas[chave] === antes, `${botao} volta ao que era`);
    }
    const c = cenas(w)[0], linhasDe = i => w.c.Ligacoes.cena(c, i, {}).linhas.length;
    confere(linhasDe(0) === 3 && linhasDe(2) === 1, `osso sem posição interrompe as linhas sem emendar: ${linhasDe(0)} e ${linhasDe(2)}`);
  });

  await teste('importação e par ao vivo', async () => {
    const D = comCv(amostra({ skins: [ZED, MEU] })), oficial = D['/api/catalogo'].skins.filter(x => !x.pacote), rotas = [];
    const resposta = url => { const u = new URL(url, 'http://x'), q = Object.fromEntries(u.searchParams); rotas.push(u.pathname);
      if (u.pathname === '/api/catalogo') return { patch: '1.1', skins: oficial };
      const k = u.pathname + (q.vista ? `?id=${q.id}&clipe=${q.clipe}&vista=${q.vista}` : q.clipe ? `?id=${q.id}&clipe=${q.clipe}` : `?id=${q.id}`);
      return D[k] || { erro: 'sem ' + k }; };
    let envio;
    const w = abrir(null, { janela: true, extra: { fetch: async u => { const d = resposta(u); return { ok: !d.erro, status: d.erro ? 404 : 200, json: async () => d }; },
      XMLHttpRequest: class { constructor() { this.upload = {}; } open(m, u) { envio = m + ' ' + u; } setRequestHeader() {} abort() {} send() { this.status = 200; this.responseText = JSON.stringify({ skins: [MEU], avisos: [] }); queueMicrotask(() => this.onload()); } } } });
    await espera();
    const id = i => w.doc.getElementById(i);
    id('importar').click(); await espera(); naTela(w, 'abrir importação ao vivo');
    id('p-arquivo').files = [{ name: 'Simbionte.fantome', size: 9 }]; id('p-arquivo').dispara('change'); await espera();
    confere(/^POST \/api\/fantome\?nome=Simbionte\.fantome/.test(envio || ''), 'importação envia o arquivo: ' + envio);
    const ids = w.v.paineis.slice(0, w.v.E.n).map(p => p.id);
    confere(w.v.catalogo.filter(x => x.id === MEU.id).length === 1 && ids.includes(MEU.id) && ids.includes(ZED.id), 'pacote entra no catálogo e abre ao lado do original: ' + ids);
    id('comparar').click(); await espera(); await espera();
    const botao = acha(painel(w), 'button.cp-dist')[0];
    const ativo = w.v.paineis[w.v.ativo], ref = w.v.paineis[w.v.E.ref - 1];
    confere(aberto(w) && !!botao && ativo.id === MEU.id && !!ref && ref.id === ZED.id && [ativo, ref].every(p => p.cena && p.cena.extras === true), `par ao vivo compara o pacote com o original, com medidas completas: ${ativo.id} x ${ref && ref.id}`); naTela(w, 'par ao vivo');
    confere(porVisao(w) > 0, 'par ao vivo tem medidas cv comparáveis');
  });

  await teste('comparar.js', async () => {
    if (!COMPARAR) return confere(false, 'comparar.js ausente: janela não testada');
    const m = mundo(); vm.runInContext(ler('metricas.js'), m.c); vm.runInContext(COMPARAR, m.c, { filename: 'comparar.js' });
    if (!confere(m.c.Comparacao && typeof m.c.Comparacao.abrir === 'function' && typeof m.c.Comparacao.ligar === 'function', 'comparar.js define window.Comparacao.abrir e ligar')) return;
    const cena = d => ({ total: 8, fps: 30, metricas: new Map(JUNTAS.map(([id, , regiao, lado], j) => [id, { id, bruto: id, nome: id.split(':').pop(), grupo: 'Articulações', unidade: '°', regiao, lado, osso: '', origem: '', descricao: '', valores: [0, 1, 2, 3, 4, 5, 6, 7].map(q => q * (j + 1) + d), min: d, max: 7 * (j + 1) + d, media: 3.5 * (j + 1) + d, n: 8 }])) });
    const estado = { ativo: cena(5), referencia: cena(0), rotuloAtivo: 'Meu Simbionte Run', rotuloReferencia: 'Zed Run', quadroAtivo: 2, quadroReferencia: 2, modo: 'fase', acaoAtiva: 'corrida', acaoReferencia: 'corrida' };
    let leu = 0;
    m.c.Comparacao.ligar({ ler: () => { leu++; return estado; }, escolher() {}, ir() {} }); painel(m).hidden = false; m.c.Comparacao.abrir(); await espera();
    const tudo = () => [m.doc.body, ...Object.values(m.ids)].map(texto).join(' ');
    confere(leu > 0 && !m.modais.length && texto(painel(m)).trim().length > 0, 'abrir() lê o app e preenche o painel, sem modal');
    confere(typeof m.c.Comparacao.fechar === 'function', 'comparar.js tem fechar()');
    confere(/cotovelo/i.test(tudo()) && /joelho/i.test(tudo()), 'a janela mostra métricas de braço e perna, não só do tronco');
    confere(!/NaN|undefined|\[object/.test(tudo()), 'sem NaN, undefined ou [object] no texto');
    estado.ativo = null; estado.referencia = null; m.c.Comparacao.abrir(); await espera();
    confere(true, 'sem cena nenhuma não quebra');
  });

  if (process.argv[2]) await teste('página exportada', async () => {
    const html = fs.readFileSync(process.argv[2], 'utf8'), i = html.indexOf('window.FORJA_OFFLINE=') + 21, fim = html.indexOf('};</script>', i) + 1;
    const D = JSON.parse(html.slice(i, fim)), rep = /<script>(\{const o=window\.FORJA_OFFLINE;[\s\S]*?)<\/script>/.exec(html.slice(fim));
    if (rep) vm.runInNewContext(rep[1], { window: { FORJA_OFFLINE: D } });
    confere(igual(D.vistas, CAMERAS), 'a página lista as 15 vistas em ordem');
    console.log(`      arquivo ${process.argv[2]}: ${(html.length / 1e6).toFixed(1)} MB`);
    for (const [k, c] of Object.entries(D)) if (k.startsWith('/api/cena?')) {
      const q = Object.fromEntries(new URLSearchParams(k.split('?')[1])), extra = D[`/api/detalhe?id=${q.id}&clipe=${q.clipe}`] || {};
      const medidas = [...c.metricas, ...(extra.metricas || [])].filter(ehCv), lidos = new Set(c.quadros);
      const comValor = medidas.filter(x => x.valores.some(Number.isFinite)), tracos = Array.isArray(c.contornos) ? c.contornos.filter(L => L.length).length : 0;
      const leituras = c.quadros.filter(f => comValor.some(x => Number.isFinite(x.valores[f]))).length;
      const ok = c.contornos && c.contornos.length === c.imagens.length && tracos > 0 && c.contornos.flat().every(l => l.length > 1 && l.every(v => v.every(Number.isFinite)))
        && comValor.length > 0 && leituras > 0 && medidas.every(x => x.valores.length === c.total && x.valores.every((v, f) => v === null || lidos.has(f)));
      confere(ok, `cv ${q.id} ${q.clipe} ${q.vista}: ${c.total} quadros, ${c.imagens.length} imagens, ${tracos} com contorno, ${comValor.length}/${medidas.length} curvas cv com valor, ${leituras} quadros lidos`);
    }
    const chaves = Object.keys(D).filter(k => k.startsWith('/api/cena?')), pares = [...new Set(chaves.map(k => k.replace(/&vista=.*/, '')))];
    confere(pares.length && pares.every(p => CAMERAS.every(c => { const x = D[`${p}&vista=${c}`]; return x && x.metricas && x.metricas.every(y => y.valores.length === x.total); })), `${pares.length} cenas com as 15 vistas e medidas do tamanho certo`);
    const w = abrir(D, { janela: true }); await espera(); const falta = []; await dupla(w, 'exportada'); await fechar(w);
    for (const vista of CAMERAS) {
      await w.v.mudarVista(vista); await espera();
      const C = cenas(w), fora = C[0] && [...C[w.v.ativo].metricas.values()].find(m => m.n && m.regiao && !/tronco|dorso/i.test(m.regiao + ' ' + m.grupo));
      if (!C.every(Boolean) || !fora) { falta.push(vista); continue; }
      w.v.E.sel = [fora.id]; w.v.E.semCurva = []; if (!w.v.uniao().has(fora.id)) falta.push(vista);
      const b = w.doc.getElementById('contornos'), antes = w.v.E.camadas.contornos; b.click(); const acesso = !b.disabled && w.v.E.camadas.contornos !== antes; if (acesso) b.click();
      w.doc.getElementById('comparar').click(); await espera(); const n = porVisao(w), lidos = C.map(c => c.quadros.length + '/' + c.total);
      await fechar(w);
      confere(acesso && n > 0, `dupla na vista ${vista}: botão de contorno ${acesso ? 'liga' : 'indisponível'}, ${n} medidas cv comparáveis, quadros desenhados ${lidos.join(' e ')}`);
    }
    const pacotes = w.v.catalogo.filter(x => x.pacote), comCena = new Set(chaves.map(k => new URLSearchParams(k.split('?')[1]).get('id')));
    const outros = w.v.catalogo.filter(x => comCena.has(x.id) && !x.pacote && !pacotes.some(p => p.base === x.id));
    confere(pacotes.length > 0 && outros.length > 0, `a página une pacote (${pacotes.map(x => x.id)}) e outros personagens (${outros.map(x => x.id)})`);
    naTela(w, 'exportada');
    for (const o of pacotes.length ? outros : []) {
      const eu = w.v.paineis.findIndex(p => p.id === pacotes[0].id), alvo = eu === 0 ? 1 : 0;
      w.v.abrirEscolha(alvo); const b = w.doc.getElementById('e-busca'); b.value = o.id; b.dispara('input'); await espera();
      const item = acha(w.doc.getElementById('e-skins'), 'button.skin')[0]; if (item) item.click(); await espera(); await espera();
      const C = cenas(w); w.doc.getElementById('comparar').click(); await espera();
      const r = acha(painel(w), 'button.cp-dist')[0];
      confere(w.v.paineis[alvo].id === o.id && C.every(c => c && c.extras === true) && !!r && aberto(w), `pacote x ${o.id}: troca pelo catálogo e compara · ${r ? texto(r).replace(/\s+/g, ' ').trim() : 'sem rótulo'} · ${porVisao(w)} cv comparáveis`);
      await fechar(w);
    }
    confere(!w.modais.length, 'nenhum modal no percurso da página exportada');
    confere(!falta.length, 'nas 15 vistas a página abre e tem curva fora do tronco' + (falta.length ? ': falhou em ' + falta : ''));
  });

  /* ---------------------------------------------------------------- malha no navegador: rastro, câmera lenta e laço. Servidor e motor de mentira. */
  const LENTO = { ...ZED, id: 'ahri/0', campeao: 'Ahri', nome: 'Ahri' };
  async function vivo(gravado, mais = {}, resposta) {
    const D = amostra({ skins: [ZED, LENTO] }), base = D[`/api/cena?id=${ZED.id}&clipe=Run&vista=lateral`], ligacoes = [], malhas = [], caixa = { ...gravado }, laco = []; let hora = 1000;
    const projecao = { px: 440, px_por_m: 200, matriz: [[.4, 0, 0, .5], [0, 0, -.4, .9]] }, leve = { ...base, projecao, caixa: [.2, .1, .8, .9], eixos: base.quadros.map((_, i) => [[.4 + i * .01, .6], [.5 + i * .01, .4]]), juntas: { Head: base.quadros.map((_, i) => [.5 + i * .01, .4]) }, pais: { Head: null }, ...mais.leve }; delete leve.imagens;
    const w = abrir(null, { extra: { performance: { now: () => hora }, IntersectionObserver: class { observe() {} unobserve() {} disconnect() {} }, requestAnimationFrame: f => laco.push(f), localStorage: { getItem: k => caixa[k] ?? null, setItem(k, v) { caixa[k] = String(v); } }, ...mais,
      fetch: async u => { const x = new URL(u, 'http://x'), id = x.searchParams.get('id'), troca = resposta && await resposta(x, id); if (troca) return { ok: false, status: 500, json: async () => ({ erro: troca }) }; const d = { '/api/catalogo': D['/api/catalogo'], '/api/clipes': { clipes: mais.clipes || [{ nome: 'Run', acao: 'corrida' }] }, '/api/previa': { ...leve, id, clipe: x.searchParams.get('clipe'), vista: x.searchParams.get('vista') }, '/api/cena': { ...leve, imagens: base.imagens, contornos: base.quadros.map(() => [[[.2, .2], [.8, .8]]]), id, vista: x.searchParams.get('vista') }, '/api/modelo': { versao: 1, id, clipe: x.searchParams.get('clipe'), quadros: base.quadros, avisos: [] }, '/api/detalhe': D[`/api/detalhe?id=${ZED.id}&clipe=Run`] }[x.pathname];
        return { ok: !!d, status: d ? 200 : 404, json: async () => d || { erro: 'não existe' } }; } } });
    const cria = w.doc.createElement; w.doc.createElement = t => { const e = cria(t), g0 = e.getContext; e.getContext = () => { const g = g0(); g.getImageData = (x, y, a, b) => ({ data: new Uint8Array(a * b * 4).fill(255) }); return g; }; return e; };
    w.c.WebAssembly = WebAssembly; w.c.ModeloWasm = { preparar: async d => ({ desenhar(i, px, modo, fracao, tocando) { hora += 3; malhas.push([d.id, i, fracao, tocando]); return { width: px, height: px }; }, inspecionar: () => ({ grupo: 0, triangulo: 7, s1: 1.1, s2: .9 }), liberar() {} }) };
    w.c.Ligacoes = { desenhar: (g, c, i, X, Y, cor, larg, op) => { ligacoes.push([i, op.fracao, op.gradual]); return op.ponteiro && op.ponteiro[0] > 300 ? { x: 396, y: 4, osso: 'L_Hand', nome: 'Mão esquerda' } : op.ponteiro && op.ponteiro[0] > 200 ? { x: 210, y: 150, osso: 'Head', nome: 'head' } : null; } };
    await espera(); for (const p of w.v.paineis) { p.area.clientWidth = p.w = 400; p.area.clientHeight = p.h = 300; }
    return { ...w, ligacoes, malhas, caixa, quadro(ms) { hora += ms; const L = laco.splice(0); for (const f of L) f(hora); for (const p of w.v.paineis) { p.w = 400; p.h = 300; } return L.length; } };
  }
  await teste('o caro só a pedido', async () => {
    const pedidos = [], fila = [], w = await vivo(undefined, { setTimeout: f => { const t = { f }; fila.push(t); return t; }, clearTimeout: t => { if (t) t.f = null; } }, async x => { pedidos.push(x.pathname); return ''; });
    const id = i => w.doc.getElementById(i), quantos = r => pedidos.filter(p => p === r).length, roda = async () => { for (let k = 0; k < 5; k++) { for (const t of fila.splice(0)) if (t.f) t.f(); await espera(); w.quadro(250); } };
    await roda(); confere(quantos('/api/previa') === 2 && !quantos('/api/detalhe') && !quantos('/api/cena'), 'abrir o par pede só a prévia e a malha: ' + [...new Set(pedidos)]);
    confere(w.v.paineis.every(p => p.motor.hidden), 'sem selo no palco quando não há o que dizer'); confere(!id('contornos').disabled, 'os contornos podem ser pedidos');
    id('ver-lateral').click(); await roda(); confere(quantos('/api/detalhe') === 2 && !quantos('/api/cena'), 'abrir as métricas traz as medidas completas, e só elas');
    id('contornos').click(); w.quadro(250); const diz = w.v.paineis.every(p => /OpenCV/.test(p.motor.textContent) && !p.motor.hidden); await roda(); confere(diz && quantos('/api/cena') === 2 && cenas(w).every(c => c.contornos) && w.v.paineis.every(p => p.motor.hidden), 'ligar os contornos pede a leitura OpenCV, o painel diz enquanto lê, e o selo sai');
  });
  await teste('desenho local em pausa', async () => {
    let abrir, redimensionar;
    const w = await vivo(undefined, {
      Vivo: { iniciar: o => { abrir = o.abrir; } },
      ResizeObserver: class { constructor(f) { redimensionar = f; } observe() {} disconnect() {} }
    });
    // A primeira edição abre o par; as seguintes, que se medem aqui, trocam só o lado dela.
    await abrir({ ...LENTO, id:'mod-vivo000-ahri/0', base:LENTO.id, pacote:true },'Run'); await espera();
    const id = k => w.doc.getElementById(k), [a,b] = w.v.paineis; for (const p of [a,b]) { p.area.clientWidth = p.w = 400; p.area.clientHeight = p.h = 300; } w.v.E.camadas.partes = w.v.E.camadas.ligacoes = true;
    const drenar = () => { for (let i = 0; i < 8 && w.quadro(250); i++); };
    w.v.tocar(false); drenar();
    id('ver-modo').value = 'calor'; id('ver-modo').dispara('change'); drenar();
    // Contamos chamadas à fronteira, não o tempo nem os reflows de um navegador.
    const conta = {};
    function vigiar(el, k) {
      const contexto = el.getContext;
      el.getContext = () => {
        const g = contexto.call(el);
        for (const metodo of ['drawImage','clearRect']) g[metodo] = () => conta[k]++;
        return g;
      };
    }
    vigiar(a.tela,'A'); vigiar(b.tela,'B'); vigiar(id('curvas'),'curvas'); vigiar(id('regua'),'regua');
    for (const e of [id('faixas'),id('tempo')]) for (const k of ['clientWidth','clientHeight','scrollTop']) {
      let valor = e[k];
      Object.defineProperty(e,k,{get() { conta.layout++; return valor; },set(v) { valor = v; }});
    }
    for (const p of [a,b]) {
      let vis = p.leitura.hidden;
      Object.defineProperty(p.leitura,'hidden',{get: () => vis, set(v) { conta[p === a ? 'domA' : 'domB']++; vis = v; }});
      const trocar = p.placar.replaceChildren.bind(p.placar);
      p.placar.replaceChildren = (...filhos) => { conta[p === a ? 'domA' : 'domB']++; trocar(...filhos); };
    }
    const limpar = () => { w.malhas.length = 0; Object.assign(conta,{A:0,B:0,curvas:0,regua:0,layout:0,domA:0,domB:0}); };
    const prova = (nome, ok) => { confere(ok, nome + ' ' + JSON.stringify(conta) + ' WASM=' + w.malhas.length); limpar(); };
    const vazio = () => !w.malhas.length && Object.values(conta).every(n => !n);
    limpar(); drenar(); prova('pausa ociosa', vazio());
    const mirar = () => { a.tela.dispara('pointermove',{clientX:350,clientY:100}); drenar(); };
    mirar(); prova('hover só A', conta.A > 0 && !conta.B && !conta.domB && !conta.layout && !conta.curvas && !w.malhas.length);
    mirar(); prova('ponteiro parado', vazio());
    id('m-busca').value = 'ombro'; id('m-busca').dispara('input'); drenar();
    prova('busca só na lista', vazio());
    id('faixas').scrollTop = 48; id('faixas').dispara('scroll'); drenar();
    prova('rolagem só nas curvas', conta.curvas > 0 && !conta.A && !conta.B && !conta.domA && !conta.domB && !w.malhas.length);
    await abrir({ ...LENTO, id:'mod-vivoabc-ahri/0', base:LENTO.id, pacote:true },'Run');
    await espera(); w.quadro(250);
    // A primeira chamada prova que há pixels na malha. A segunda desenha a pose.
    prova('edição só em A no primeiro RAF em pausa', conta.A === 2 && !conta.B && !conta.domB && conta.curvas === 2 && conta.regua === 2 && w.malhas.length === 2 && w.malhas.every(m => m[0] === a.id) && w.malhas[0][2] === undefined);
    drenar(); prova('pausa depois da edição', vazio());
    w.v.E.camadas.contornos = true; w.v.desenhar(); limpar();
    a.cena.contornos = a.cena.quadros.map(() => [[[0,0],[1,1]]]);
    w.v.desenhar();
    prova('contornos tardios na mesma cena', conta.A > 0 && !conta.B && !w.malhas.length);
    w.c.devicePixelRatio = 2; w.v.desenhar();
    prova('densidade da tela', conta.A > 0 && conta.B > 0);
    a.tela.dispara('pointermove',{clientX:370,clientY:100});
    id('z-mais').click(); drenar();
    prova('zoom compartilhado prevalece sobre hover pendente', conta.A > 0 && conta.B > 0);
    id('btn-pontos').click(); drenar();
    prova('sobreposição compartilhada', conta.A > 0 && conta.B > 0);
    w.v.tocar(true); w.quadro(20); w.quadro(20); limpar();
    await abrir({ ...LENTO, id:'mod-vivodef-ahri/0', base:LENTO.id, pacote:true },'Run');
    await espera();
    redimensionar();
    confere(!conta.layout && !conta.A && !conta.B, 'redimensionar durante a troca só agenda');
    const pos = w.v.pos, callbacks = w.quadro(20);
    // Cada lado compõe fundo e corpo. Régua e curvas limpam e copiam uma vez.
    const umaVez = () => conta.A === 2 && conta.B === 2 && conta.curvas === 2 && conta.regua === 2;
    prova('troca tocando em um RAF', callbacks === 1 && umaVez() && w.v.pos !== pos && w.malhas.some(m => m[0] === a.id && m[3]));
    w.quadro(20); prova('reprodução continua após a troca', umaVez());
    w.v.tocar(false); drenar();
  });
  await teste('rastro fixo ou gradual', async () => {
    const w = await vivo(), b = w.doc.getElementById('btn-rastro'), t = w.doc.getElementById('btn-trajetoria'); w.v.desenhar();
    confere(b.textContent === 'Fixo' && w.ligacoes.at(-1)[2] === false, 'o rastro começa Fixo');
    b.click(); w.v.desenhar(); confere(b.textContent === 'Gradual' && w.v.E.camadas.trajetoria && t.getAttribute('aria-pressed') === 'true' && w.ligacoes.at(-1)[2] === true && /Gradual/.test(b.getAttribute('aria-label')), 'o botão troca para Gradual e liga a trajetória');
    t.click(); confere(!w.v.E.camadas.trajetoria && b.textContent === 'Gradual', 'desligar a trajetória mantém o modo');
    w.emite({ type: 'pagehide' }); const outra = await vivo(w.caixa); outra.v.desenhar(); confere(outra.v.E.gradual === true && outra.doc.getElementById('btn-rastro').textContent === 'Gradual', 'o modo volta ao reabrir a página');
    outra.doc.getElementById('btn-rastro').click(); confere(outra.v.E.gradual === false, 'e volta a Fixo');
  });
  await teste('câmera lenta', async () => {
    const w = await vivo(), v = w.v, N = 8; v.E.modo = 'fase'; for (let k = 0; k < 3; k++) w.quadro(16); confere(w.malhas.length > 0 && cenas(w).every(c => c && c.previa), 'a malha aparece antes das imagens');
    v.E.vel = .1; v.pos = 2 / N; v.tocar(true); w.quadro(16); w.malhas.length = w.ligacoes.length = 0; for (let k = 0; k < 24; k++) w.quadro(13);
    const lado = id => w.malhas.filter(x => x[0] === id), a = lado(ZED.id), b = lado(LENTO.id), tempo = a.map(x => x[1] + x[2]);
    confere(a.length >= 20 && new Set(tempo).size === a.length && tempo.every((x, i) => !i || x > tempo[i - 1]) && a.every(x => x[3] === true), `a 0,1x, ${a.length} poses em 24 quadros de tela, sempre para a frente`);
    confere(a.length === b.length && a.every((x, i) => x[1] === b[i][1] && x[2] === b[i][2]), 'os dois lados na mesma pose'); confere(igual(w.ligacoes.at(-1).slice(0, 2), w.malhas.at(-1).slice(1, 3)), 'pontos e ligações na pose da malha');
    v.tocar(false); w.quadro(400); w.quadro(400); v.desenhar(); const q = v.quadroEm(cenas(w)[0], v.pos), m = w.malhas.at(-1); confere(m[1] === q && m[2] === 0, `pausar mostra a amostra exata, ${q}`);
    w.tecla('ArrowRight'); w.quadro(400); v.desenhar(); confere(w.malhas.at(-1)[1] === q + 1 && w.malhas.at(-1)[2] === 0 && v.quadroEm(cenas(w)[0], v.pos) === q + 1, 'um passo anda uma amostra exata');
    v.pos = .9999; v.tocar(true); w.malhas.length = 0; v.desenhar(); confere(w.malhas.every(x => x[1] === N - 1 && x[2] === 0), 'a última amostra não se mistura com a primeira'); v.tocar(false);
  });
  await teste('nome da articulação', async () => {
    const w = await vivo(), v = w.v, p = v.paineis[0], b = v.paineis[1], fixas = []; v.E.camadas.partes = v.E.camadas.ligacoes = true; w.c.Distorcao = { fixar: (q, r) => fixas.push(r.triangulo) }; w.quadro(16); w.quadro(16); p.tela.getBoundingClientRect = () => ({ left: 0, top: 0, width: 400, height: 300 });
    const vai = (x, y = 100) => { p.tela.dispara('pointermove', { clientX: x, clientY: y, pointerType: 'mouse' }); v.desenhar(); }, px = k => parseFloat(p.junta.style[k]);
    p.junta.offsetWidth = 150; p.junta.offsetHeight = 40; vai(350); confere(!p.junta.hidden && b.junta.hidden && p.juntaNome.textContent === 'Mão esquerda' && p.juntaOsso.textContent === 'Osso L_Hand', 'ponteiro na articulação: nome e osso, só no painel dele');
    confere(px('left') >= 4 && px('left') + 150 <= 396 && px('top') >= 4 && px('top') + 40 <= 296, `no canto, a caixa não corta: ${px('left')}, ${px('top')}`); vai(250); confere(p.juntaNome.textContent === 'head' && p.juntaOsso.textContent === '', 'nome igual ao osso não repete'); vai(50); confere(p.junta.hidden, 'fora da articulação some');
    v.E.vel = .1; v.tocar(true); vai(350); let mede = 0; Object.defineProperty(p.junta, 'offsetWidth', { get: () => (mede++, 150) }); for (let k = 0; k < 10; k++) w.quadro(16); confere(!p.junta.hidden && mede === 0, 'em câmera lenta continua, sem medir a caixa a cada quadro'); v.tocar(false);
    p.tela.dispara('pointerleave', { pointerType: 'mouse' }); confere(p.junta.hidden, 'sair do painel some'); vai(350); w.doc.getElementById('btn-pontos').click(); v.desenhar(); confere(p.junta.hidden, 'esconder os pontos some'); w.doc.getElementById('btn-pontos').click(); v.desenhar(); confere(!p.junta.hidden, 'e volta com eles');
    const s = w.doc.getElementById('ver-modo'); s.value = 'calor'; s.dispara('change'); vai(350); confere(p.junta.hidden && !p.leitura.hidden && p.lidoJ.textContent === 'Mão esquerda, osso L_Hand', 'no mapa, uma caixa só, com o nome junto da leitura'); p.tela.dispara('click', { clientX: 350, clientY: 100 }); confere(igual(fixas, [7]), 'e o clique ainda fixa a face');
    w.c.ModeloWasm = null; p.modelo.obj.inspecionar = () => ({ grupo: 0, triangulo: 7, s1: 1.1, s2: .0005 }); s.value = 'forma'; s.dispara('change'); vai(340); confere(/sem medida$/.test(p.lidoA.textContent) && !/Infinity|NaN|∞/.test(texto(p.leitura)), 'face que virou linha: forma sem medida');
    s.value = 'textura'; s.dispara('change'); const mouse = (n, x, y) => p.tela.dispara(n, { clientX: x, clientY: y }); mouse('mousemove', 351, 100); v.desenhar(); confere(!p.junta.hidden, 'só mousemove também mostra'); mouse('mouseleave'); confere(p.junta.hidden && !p.ponteiro, 'e só mouseleave também some');
    v.E.camadas.esqueleto = true; v.desenhar(); const [ox, oy, zoom] = p.lugar, q = p.modelo.i, em = [ox + (.5 + q * .01) * zoom, oy + .4 * zoom], liga = w.c.Ligacoes; w.c.Ligacoes = { desenhar: () => null }; mouse('mousemove', ...em); v.desenhar(); confere(p.juntaNome.textContent === 'Head' && !p.junta.hidden && !p.juntaOsso.textContent, 'esqueleto completo: nome do osso do arquivo'); mouse('mousemove', em[0] + 30, em[1]); v.desenhar(); confere(p.junta.hidden, 'longe do osso, nada'); v.E.camadas.esqueleto = false; w.c.Ligacoes = liga;
    vai(350); p.cena = null; v.desenhar(); confere(p.junta.hidden && p.leitura.hidden, 'trocar de cena limpa');
  });
  await teste('grade UV', async () => {
    const w = await vivo(), v = w.v, id = i => w.doc.getElementById(i), s = id('ver-modo'); w.quadro(16); w.quadro(16); s.value = 'grade'; s.dispara('change'); v.desenhar(); const objs = () => v.paineis.map(p => p.modelo && p.modelo.obj), antes = objs(), t = id('legenda-texto').textContent;
    confere(!id('legenda').hidden && id('legenda-calor').hidden && ['Quadriculado aplicado à superfície', 'laranja U', 'azul V', 'compare a mesma região entre poses', 'emendas entre ilhas UV interrompem a grade mesmo no repouso', 'não provam deformação'].every(x => t.includes(x)) && /OpenCV/.test(id('legenda').title), 'a legenda diz o que é o quadriculado e o que ele não prova');
    for (const k of ['aba-fase', 'aba-eventos', 'aba-clipe', 'aba-metricas', 'ver-lateral', 'ver-ajustes', 'ver-cameras']) { id(k).click(); w.quadro(16); w.quadro(16); } confere(antes.every((o, i) => o && o === objs()[i]) && v.E.ver === 'grade', 'abas e painéis não refazem a malha nem mudam o modo');
    await v.mudarVista('frente'); await espera(); w.quadro(16); v.desenhar(); confere(v.E.ver === 'grade' && s.value === 'grade' && cenas(w).every(c => c && c.vista === 'frente') && v.paineis.every(p => p.modelo.estado === 'wasm' && p.modelo.ver === 'grade'), 'a troca de câmera continua na grade, com malha nos dois');
  });
  /* Grava o que é desenhado num canvas: pontos do traço e bolas. */
  const gravador = () => { const G = { traco: [], bolas: [], textos: [] }; G.g = new Proxy({ canvas: { clientHeight: 200 } }, { get: (o, n) => n in o ? o[n] : n === 'measureText' ? x => ({ width: String(x).length * 6 }) : n === 'createRadialGradient' ? () => ({ addColorStop() {} }) : n === 'getImageData' ? (x, y, a, b) => ({ data: new Uint8Array(a * b * 4).fill(255) }) : n === 'moveTo' ? (x, y) => { G.traco.push([x, y, 'm']); } : n === 'lineTo' ? (x, y) => { G.traco.push([x, y, 'l']); } : n === 'arc' ? (x, y, r) => { G.bolas.push([x, y, r]); } : n === 'fillText' ? (x, a, b) => { G.textos.push([x, a, b]); } : () => {}, set: (o, n, v) => (o[n] = v, true) }); G.zera = () => { G.traco.length = G.bolas.length = G.textos.length = 0; }; return G; };
  function filtrarComparacao(w, termo, filtro = '') {
    acha(painel(w), 'input').find(x => x.type === 'search').value = termo;
    const f = acha(painel(w), 'select[aria-label="Disponibilidade"]')[0];
    f.value = filtro; f.dispara('change');
    return linhas(w);
  }
  // Este controle também roda sobre os arquivos do visor do HEAD, sem depender da API de rotações.
  await teste(nomeControle, async () => {
    const k='braco:direito:juntas.J.pai.q.', id=q=>k+q;
    for (const caso of ['inteiro','parcial','disjunto']) {
      const D=amostra({skins:[ZED,MEU]});
      for (const [i,s] of [ZED,MEU].entries()) {
        const L=D[`/api/detalhe?id=${s.id}&clipe=Run`].metricas=[];
        const canal=(id,nome,unidade,f)=>L.push({id,nome,unidade,origem:'FK',valores:Array.from({length:8},(_,q)=>f(q))});
        canal('altura','Altura','m',q=>caso==='inteiro' || (i?q<(caso==='parcial'?5:4):q>=4) ? q+1+(caso==='disjunto'?0:i) : null);
        for (const j of [0,1,2,3]) canal(id(j),'XYZW'[j],'quatérnio',q=>
          [.1*(q+1),.2+.01*q,0,i && q===3 && caso!=='inteiro'?null:.6][j]);
      }
      const w=abrir(D,{janela:true}); await espera();
      confere(cenas(w).every((c,i)=>{
        const canais=D[`/api/detalhe?id=${w.v.paineis[i].id}&clipe=Run`].metricas;
        return canais.every(m=>igual(c.metricas.get(m.id).valores,m.valores));
      }), 'Altura e XYZW brutos em todos os quadros dos dois lados · '+caso);
      w.v.pos=4/8; w.doc.getElementById('comparar').click(); await espera();
      const l=filtrarComparacao(w,'altura')[0], sem=caso==='disjunto';
      const d=acha(acha(l,'div.cp-delta')[0],'strong')[0]?.textContent;
      confere(acha(l,'canvas.cp-graf').length===(sem?2:1) && (sem?!d && /Sem amostras em comum/.test(motivoDe(l)):d==='+1'),
        'Altura preserva as curvas e só mostra Δ com par · '+caso);
      confere(igual(['par','inc','falha'].map(f=>filtrarComparacao(w,'altura',f).length),[+!sem,+sem,+(caso!=='inteiro')]),
        'filtros de Altura · '+caso);
      await fechar(w);
      const campo=n=>w.doc.getElementById(n), frente=gravador();
      Object.assign(w.v.E,{aba:'fase',fx:id(0),fy:id(1)});
      campo('lateral').hidden=false; campo('fase').getContext=()=>frente.g;
      const pintar=q=>{ frente.zera(); w.v.pos=q/8; w.v.desenhar(); return frente.bolas.filter(b=>b[2]===5).at(-1); };
      const ponto=pintar(3);
      confere(ponto && /X 0,400 quatérnio, Y 0,230 quatérnio/.test(campo('fase-agora').textContent),
        'fase lê X e Y do quadro 3 · '+caso);
      if (caso!=='inteiro') await teste('interrupção do traço na lacuna de W', async () => {
        w.v.tocar(true);
        confere(ponto && igual(pintar(3.5),ponto) && igual(pintar(2),pintar(2.5)), 'marcador fica na amostra dos dois lados da lacuna de W · '+caso);
        w.v.tocar(false);
      });
    }
  });
  await teste('constância angular e escala do gráfico', async () => {
    const D=amostra({skins:[ZED,MEU]}), a=[.224,.168,0,.96], b=[.28,0,0,.96];
    const casos={eixo:[a,b], escala:[[1,0,0,4],[-3,0,0,-12]], lacuna:[a,b], pico:[b,a]};
    const chave=nome=>'braco:direito:juntas.'+nome+'.pai.q.';
    for (const [i,s] of [ZED,MEU].entries()) {
      const L=D[`/api/detalhe?id=${s.id}&clipe=Run`].metricas=[];
      for (const [nome,par] of Object.entries(casos)) for (const j of [0,1,2,3]) {
        const id=chave(nome)+j;
        L.push({id,nome:id,origem:'ANM',unidade:'quatérnio',valores:Array.from({length:8},(_,q)=>{
          if (i || nome==='pico' && q===0) return +(j===3);
          if (nome==='lacuna' && q===3) return null;
          return par[q%2][j];
        })});
      }
    }
    const w=abrir(D,{janela:true}); await espera(); w.doc.getElementById('comparar').click(); await espera();
    const cria=w.doc.createElement, g=gravador();
    w.doc.createElement=t=>{const e=cria(t); if(t==='canvas') e.getContext=()=>g.g; return e;};
    for (const nome of ['eixo','escala','lacuna']) {
      g.zera();
      const l=filtrarComparacao(w,chave(nome),'dif')[0], titulo=acha(l,'button.cp-curvas')[0].title;
      confere(!acha(l,'button.cp-pico').length && !/Pico/.test(titulo) && titulo.includes(nome==='escala'?'28,072':'32,52'), 'ângulo constante sem pico · '+nome);
      confere(acha(l,'canvas.cp-graf').length===1 && new Set(g.traco.map(p=>p[1])).size<=1 && (nome!=='lacuna'||g.traco.length>0), 'o gráfico não amplia arredondamento · '+nome);
    }
    confere(/Pico q1/.test(texto(filtrarComparacao(w,chave('pico'))[0])), 'pico real preserva a primeira ocorrência entre ângulos equivalentes');
  });
  await teste('rotações na comparação, na curva e no CSV', async () => {
    const D = amostra({ skins: [ZED, MEU] }), pai = 'braco:direito:juntas.J.pai.q.', peito = 'braco:direito:juntas.J.peito.q.';
    const mundo = 'braco:direito:juntas.J.global_.q.', incompleto = 'braco:esquerdo:juntas.J.pai.q.';
    const canal = (id, unidade, valores) => ({ id, nome: id, unidade, valores, origem: 'medição', grupo: 'Braços' });
    const repete = v => Array(8).fill(v);
    for (const [i, s] of [ZED, MEU].entries()) {
      const L = D[`/api/detalhe?id=${s.id}&clipe=Run`].metricas = [];
      const junta = (prefixo, poses) => poses[0].forEach((_, j) => L.push(canal(prefixo + j, 'quatérnio', poses.map(p => p[j]))));
      junta(pai, repete(0).map((_, q) => (i + q) % 2 ? [-.8, .1, -.2, .4] : [.8, -.1, .2, -.4]));
      // Mesmo X, sinal de Y trocado: 90° no início e 180° em q3. Normas diferentes.
      const h = Math.SQRT2 - 1;
      junta(peito, repete(0).map((_, q) => i ? [0, q === 3 ? -2 : -2*h, 0, 2] : [0, q === 3 ? 1 : h, 0, 1]));
      junta(mundo, repete(i ? [-1, 0, 0, .01] : [1, 0, 0, .01]));
      junta(incompleto, repete(i ? [-1, 0, 0] : [1, 0, 0, 0]));
      for (const [j, eixo] of [...'xyzw'].entries()) {
        const v = repete(j === 3 ? (i ? -1 : 1) : 0);
        if (i && j === 2) v[2] = null;
        if (i && j === 3) v[4] = 0;
        L.push({ ...canal('osso:' + (i + 4) + ':r:' + eixo, 'componente', v), nome: 'J · Quatérnio ' + eixo, osso: 'J' });
      }
      L.push(canal('resumo:atraso_pe', 'ms', repete(i ? -.89979 : .91078)), canal('altura', 'm', repete(i ? 900 : 1000)));
    }
    let csv = '';
    const w = abrir(D, { janela: true, extra: { IntersectionObserver: class { observe() {} disconnect() {} }, Blob: class { constructor(partes) { csv = partes.join(''); } }, URL: { createObjectURL: () => 'blob:teste' } } });
    await espera(); w.doc.getElementById('comparar').click(); await espera();
    const ordem = acha(painel(w), 'select[aria-label="Ordenação"]')[0];
    ordem.value = 'dif'; ordem.dispara('change');
    const lista = linhas(w), porId = k => lista.find(l => l.dataset.metrica === k);
    const diferenca = l => acha(acha(l, 'div.cp-delta')[0], 'strong')[0]?.textContent;
    const igualQ = porId(pai + 0), giro = porId(peito + 0), [a, b] = cenas(w), M = w.c.Metricas;
    const local = [...a.metricas.values()].find(m => m.bruto === 'osso:4:r:x' || m.bruto === 'osso:5:r:x');
    confere(diferenca(igualQ) === '0°' && !acha(igualQ, 'button.cp-pico').length && lista.indexOf(igualQ) > lista.indexOf(porId('altura')), 'q e −q dão zero, sem pico e atrás de uma diferença real');
    confere(diferenca(giro) === '90°' && /Pico q3/.test(texto(giro)) && /180 ?°/.test(texto(giro)), 'ângulo pelo quarteto normalizado, com pico de 180° no quadro certo');
    confere(diferenca(porId(mundo + 0)) === '2,2918°' && lista[0] === giro, 'quase opostos no referencial global dão um ângulo pequeno e o pico real vem primeiro');
    confere(!diferenca(porId(incompleto + 0)) && /incompleto/.test(motivoDe(porId(incompleto + 0))), 'sem W no outro lado, não usa o W de outra junta nem compara X isolado');
    confere(lista.filter(l => l.dataset.metrica.startsWith(peito)).length === 1, 'uma rotação ocupa só uma posição');
    confere(diferenca(porId(local.id)) === '0°' && /6\/8 pares válidos/.test(texto(porId(local.id))), 'osso por nome com índices distintos, sem inventar giro em lacuna ou norma zero');
    confere(/^[+-]1,8106$/.test(diferenca(porId('resumo:atraso_pe'))) && lista.indexOf(porId('resumo:atraso_pe')) < lista.indexOf(porId('altura')), 'Δ escalar em ms preservado e ordem relativa, mesmo contra 100 m');
    const k = pai + 0, x = a.metricas.get(k), y = b.metricas.get(k);
    const brutosNaTela = ['a', 'b'].map(c => acha(acha(igualQ, 'button.cp-' + c)[0], 'strong')[0].textContent.split('\n'));
    const originais = w.v.paineis.slice(0,2).map(c => D[`/api/detalhe?id=${c.id}&clipe=Run`].metricas.slice(0,4).map(m => m.valores));
    confere(igual(brutosNaTela, originais.map(v => v.map(e => String(e[0]).replace('.', ',')))) && x.valores[0] === -y.valores[0], 'as duas colunas mostram XYZW distintos com sinal bruto');
    confere(M.delta(x, 0, y, 0) === '0,0°' && M.delta(local, 2, b.metricas.get(local.id), 2) === null, 'a tabela usa o mesmo ângulo e as mesmas lacunas');
    const filtro = acha(painel(w), 'select[aria-label="Disponibilidade"]')[0];
    filtro.value = 'dif'; filtro.dispara('change');
    confere(!linhas(w).some(l => l.dataset.metrica.startsWith(pai)) && linhas(w).some(l => l.dataset.metrica.startsWith(peito)), 'Com diferença exclui a inversão e mantém o giro');
    confere([pai+3, 'osso:4:r:w', 'osso:5:r:y', 'J · Quatérnio z'].every(t => filtrarComparacao(w, t).length === 1), 'busca pelos IDs e nomes de todos os eixos dos dois lados');
    const parciais = filtrarComparacao(w, incompleto, 'falha');
    const parcial = [a,b].find(c => !c.metricas.has(incompleto+3)).metricas.get(incompleto+0);
    confere(parciais.length === 1 && filtrarComparacao(w, incompleto).length === 1 && igual(M.paraDesenho(parcial).valores, parcial.valores), 'W ausente dá uma linha com lacuna e preserva todo o traçado bruto de X');
    await fechar(w);
    w.v.E.filtros.busca=k; w.v.montarMetricas();
    const lateral=w.doc.getElementById('m-lista');
    acha(lateral,'button.nome')[0].click();
    const alturas=acha(lateral,'polyline')[0].attrs.points.split(' ').map(p=>p.split(',')[1]);
    confere(alturas.length===8 && alturas.every(h=>h==='11.0'), 'miniatura lateral contínua e centrada para q e −q');
    const fora = gravador(), cria = w.doc.createElement;
    w.doc.createElement = t => { const e = cria(t); if (t === 'canvas') e.getContext = () => fora.g; return e; };
    w.v.E.sel = [k]; w.v.E.semCurva = []; w.v.E.doca = 'curvas'; w.v.medirDoca(); w.v.desenhar();
    const { G, L } = w.v.larguras(), pontos = fora.traco.filter(([u]) => [1, 2, 3, 4, 5, 6, 7].some(q => Math.abs(u - (G + L*q/8)) < .01));
    confere(pontos.length === 14 && pontos.every(p => p[1] === pontos[0][1]), 'as duas curvas coincidem sem saltar quando muda apenas o sinal');
    w.v.E.sel = [0,1,2,3].map(j=>pai+j); w.doc.getElementById('csv').click();
    const brutos = csv.split('\r\n').slice(1).map(l => l.split(','));
    confere(brutos.length===64 && brutos.every((r,i)=>r[6]===pai+(Math.floor(i/8)%4) && +r[13]===i%8 && +r.at(-1)===originais[Math.floor(i/32)][Math.floor(i/8)%4][i%8]) &&
      Math.abs(+brutos[0].at(-1))===.8 && +brutos[0].at(-1)===-brutos[1].at(-1) && +brutos[0].at(-1)===-brutos[32].at(-1), 'CSV conserva XYZW com os sinais originais de cada quadro dos dois lados');
  });
  await teste('quarteto na tabela desenhada, na curva e nos filtros', async () => {
    const D = amostra({ skins:[ZED, MEU] }), chave = nome => 'braco:direito:juntas.'+nome+'.pai.q.';
    for (const [i,s] of [ZED,MEU].entries()) {
      const L=D[`/api/detalhe?id=${s.id}&clipe=Run`].metricas=[];
      for (const nome of ['metodo','unidade','alternado','escala','desdeInicio','valido']) for (let j=0;j<4;j++) {
        const id=chave(nome)+j, m={id, nome:id, origem:'ANM', metodo:'original', unidade:'quatérnio', grupo:'Braços'};
        if (i && j===3 && ['metodo','unidade'].includes(nome)) m[nome]='outro';
        m.valores=Array.from({length:8},(_,q)=>{
          if (nome==='alternado' && j===1 && q%2===i) return null;
          if (nome==='escala') return (j+1)*(i && q ? -3 : 1);
          if (nome==='desdeInicio') return (j+1)*(i ? 1 : -3);
          return j===(i ? 0 : 3) ? 1 : 0;
        });
        L.push(m);
      }
    }
    const w=abrir(D,{janela:true}); await espera(); w.doc.getElementById('comparar').click(); await espera();
    for (const [nome,motivo] of [['metodo',/Métodos diferentes/],['unidade',/Unidades incompatíveis/]]) {
      const k=chave(nome)+0, [a,b]=cenas(w).map(c=>c.metricas.get(k)), L=filtrarComparacao(w,k);
      confere(motivo.test(motivoDe(L[0])) && w.c.Metricas.delta(a,0,b,0)===null, nome+' divergente em W bloqueia o ângulo de X também na curva');
      w.v.E.sel=[k,chave('valido')+0]; w.v.montarTabela(); w.v.valoresTabela();
      const tabela=acha(w.doc.getElementById('tabela'),'tbody')[0].children;
      confere(tabela.length===2 && !/contra/.test(texto(tabela[0])) && /180,0° contra/.test(texto(tabela[1])), nome+' de W bloqueia só o par incompatível na tabela desenhada');
    }
    const lacunas=filtrarComparacao(w,chave('alternado'),'falha');
    confere(lacunas.length===1 && /Sem amostras em comum/.test(motivoDe(lacunas[0])), 'Y alternado sem par válido aparece em Com lacunas');
    const escala=filtrarComparacao(w,chave('escala'))[0];
    confere(!acha(escala,'button.cp-pico').length && !filtrarComparacao(w,chave('escala'),'dif').length, 'reescalar por −3 não cria pico numérico');
    const k=chave('desdeInicio'), [a,b]=cenas(w).map(c=>c.metricas.get(k+0));
    confere(w.c.Metricas.angulo(a,0,b,0)===0 && filtrarComparacao(w,k,'igual').length===1 &&
      !filtrarComparacao(w,k,'dif').length, '[1,2,3,4] contra −3 vezes ele desde q0 dá zero exato');
  });
  await teste('segunda volta em Tempo real', async () => {
    const D=amostra({skins:[ZED,MEU]}), k='braco:direito:juntas.J.pai.q.';
    const chave=nome=>'braco:direito:juntas.'+nome+'.pai.q.';
    for (const [i,s] of [ZED,MEU].entries()) {
      const n=i?3:8;
      for (const [id,c] of Object.entries(D)) if (id.startsWith('/api/cena?id='+s.id+'&')) {
        c.total=n; c.quadros=c.quadros.slice(0,n); c.imagens=c.imagens.slice(0,n);
      }
      const canais=D[`/api/detalhe?id=${s.id}&clipe=Run`].metricas=[];
      for (const nome of ['J','posterior','zero','limite','nan','semB','incompativel','distintos','semW']) {
        if (!i && nome==='semB') continue;
        for (const j of [0,1,2,3]) {
          if (nome==='distintos' && (i ? j<2 : j>=2)) continue;
          const id=chave(nome)+j, metodo=nome==='incompativel' && i?'outro':'original';
          canais.push({id,nome:id,origem:'ANM',unidade:'quatérnio',metodo,valores:Array.from({length:n},(_,q)=>{
            if (!i && nome==='semW' && j===3) return null;
            if (!i && nome==='posterior' && q<3 && j===3) return null;
            if (!i && q===5 && j===3 && ['zero','limite','nan'].includes(nome)) return {zero:0,limite:1e-6,nan:NaN}[nome];
            if (i && q===1 && ['semB','incompativel'].includes(nome)) return 0;
            return j===(q===3?0:3)?1:0;
          })});
        }
      }
    }
    const w=abrir(D,{janela:true}); await espera(); w.v.E.modo='ms'; w.doc.getElementById('comparar').click(); await espera();
    w.v.pos=3/8; w.c.Comparacao.abrir();
    const l=filtrarComparacao(w,k,'igual')[0], trecho=/primeira passagem|1ª passagem/i;
    confere(/180°/.test(texto(acha(l,'div.cp-delta')[0])) && trecho.test(acha(l,'button.cp-curvas')[0].title), 'Δ atual pode divergir do título limitado à primeira passagem');
    const opcoes=acha(painel(w),'option').filter(o=>['dif','igual'].includes(o.value) && !/Maior/.test(texto(o)));
    confere(opcoes.length===2 && opcoes.every(o=>trecho.test(texto(o))) && /filtros.*primeira passagem/i.test(texto(acha(painel(w),'details.cp-metodo')[0])), 'filtros e guia delimitam a primeira passagem');
    const p=chave('posterior'), linha=filtrarComparacao(w,p)[0], dif=()=>texto(acha(linha,'div.cp-delta')[0]);
    w.v.E.sel=[p+0]; w.v.montarTabela(); w.v.valoresTabela();
    confere(/180°/.test(dif()) && /180,0° contra/.test(texto(w.doc.getElementById('tabela'))), 'A0/B3 mostra 180° no painel e na tabela mesmo sem pares na primeira passagem');
    const ficha=linha.firstElementChild, fonte=acha(linha,'details.cp-fonte')[0];
    ficha.open=fonte.open=true; ficha.ontoggle();
    confere(/Δ 180 ?°/.test(texto(fonte)) && /0\/3 pares válidos/.test(texto(linha)) && !acha(linha,'button.cp-pico').length, 'a ficha distingue o Δ atual da falta de estatística');
    w.v.pos=0; w.c.Comparacao.abrir();
    confere(/—/.test(dif()) && !/Δ 180/.test(texto(fonte)), 'ao voltar para B0, a leitura incompleta volta a ficar indisponível');
    confere(['inc','igual','dif'].every(f=>!filtrarComparacao(w,p,f).length) && filtrarComparacao(w,p,'falha').length===1, 'sem pares na primeira passagem não significa incompatível, igual ou diferente');
    for (const nome of ['zero','limite','nan','semB','incompativel']) {
      confere(filtrarComparacao(w,chave(nome),'falha').length===1,'Com lacunas verifica o clipe inteiro · '+nome);
    }
    const semW=filtrarComparacao(w,chave('semW'),'falha')[0];
    confere(semW && /0\/3 pares válidos/.test(texto(semW)) && !filtrarComparacao(w,chave('semW'),'inc').length, 'W presente mas sempre nulo é lacuna de leitura, sem incompatibilidade');
    confere(!filtrarComparacao(w,k,'falha').length && filtrarComparacao(w,chave('distintos')).length===2, 'clipe íntegro fica fora das lacunas e eixos disjuntos ficam em linhas separadas');
  });
  await teste('amostras brutas isoladas nas curvas de rotação', async () => {
    const D=amostra({skins:[ZED,MEU]}), chave=nome=>'braco:direito:juntas.'+nome+'.pai.q.';
    const casos={meio:[3], inicio:[0], fim:[7], alternada:[0,2,4,6], dupla:[2,3], troca:[3], nula:[3]};
    for (const [i,s] of [ZED,MEU].entries()) {
      const canais=D[`/api/detalhe?id=${s.id}&clipe=Run`].metricas=[];
      for (const [nome,faltas] of Object.entries(casos)) for (const j of [0,1,2,3]) {
        const id=chave(nome)+j;
        canais.push({id,nome:id,origem:'ANM',unidade:'quatérnio',valores:Array.from({length:8},(_,q)=>{
          if ((i || nome==='dupla') && faltas.includes(q)) {
            if (nome==='nula') return 0;
            if (j===3) return null;
          }
          return [-.8,0,0,-.6][j]*(nome==='troca' && q>3 ? -1 : 1);
        })});
      }
    }
    const w=abrir(D,{janela:true,extra:{IntersectionObserver:class {observe(){} disconnect(){}}}});
    await espera(); w.doc.getElementById('comparar').click(); await espera();
    for (const [nome,faltas] of Object.entries(casos)) {
      const l=filtrarComparacao(w,chave(nome),'falha')[0];
      confere(l && texto(l).includes((8-faltas.length)+'/8 pares válidos') && !acha(l,'button.cp-pico').length, 'cobertura sem pico falso · '+nome);
    }
    await fechar(w);
    const fora=gravador(), cria=w.doc.createElement, lateral=w.doc.getElementById('m-lista');
    w.doc.createElement=t=>{const e=cria(t); if(t==='canvas') e.getContext=()=>fora.g; return e;};
    w.v.E.semCurva=[]; w.v.E.doca='curvas';
    for (const [nome,faltas] of Object.entries(casos)) {
      const k=chave(nome)+0;
      w.v.E.filtros.busca=k; w.v.montarMetricas(); acha(lateral,'button.nome')[0].click();
      const trechos=acha(lateral,'polyline').map(p=>p.attrs.points.split(' ').map(t=>t.split(',').map(Number)));
      const isolado=q=>trechos.some(t=>t.length && t.every(([x])=>Math.abs(x-(1+62*q/7))<.06));
      confere(faltas.every(isolado) && trechos.every(t=>t.every(([,y])=>y===t[0][1])), 'miniatura preserva o bruto sem ligar sinais · '+nome);
      w.v.E.sel=[k]; w.v.medirDoca(); fora.zera(); w.v.desenhar();
      const {G,L}=w.v.larguras(), em=q=>x=>Math.abs(x-(G+L*q/8))<.01;
      const pontos=faltas.every(q=>fora.bolas.some(([x])=>em(q)(x)));
      const ligados=fora.traco.filter(([x,,op])=>op==='l' && faltas.some(q=>em(q)(x) || (q<7 && em(q+1)(x))));
      confere(pontos && ligados.length===(nome==='dupla'?0:new Set(faltas.flatMap(q=>[q,q+1]).filter(q=>q>0 && q<8)).size), 'canvas isola a amostra e retoma sem ponte · '+nome);
    }
  });
  await teste('marcador de X em Curvas com um painel', async () => {
    const D=amostra({skins:[ZED]}), canais=D['/api/detalhe?id='+ZED.id+'&clipe=Run'].metricas=[];
    const chave=nome=>'braco:direito:juntas.'+nome+'.pai.q.', casos=['falhaW','semW','falhaX'];
    for (const nome of casos) for (const j of [0,1,2,3]) {
      if (nome==='semW' && j===3) continue;
      const id=chave(nome)+j;
      canais.push({id,nome:id,origem:'ANM',unidade:'quatérnio',valores:Array.from({length:8},(_,q)=>
        q===3 && nome==='falha'+'XYZW'[j] ? null : [.1*(q+1),.2,0,.6][j])});
    }
    const w=abrir(D), frente=gravador(); await espera();
    w.doc.getElementById('curvas').getContext=()=>frente.g;
    const pintar=q=>{ frente.zera(); w.v.pos=q/8; w.v.desenhar(); return frente.bolas.find(b=>b[2]===4.5); };
    for (const nome of casos) {
      Object.assign(w.v.E,{n:1,ref:0,sel:[chave(nome)+0],semCurva:[],doca:'curvas'}); w.v.medirDoca();
      const pontos=Array.from({length:8},(_,q)=>pintar(q)), {G,L}=w.v.larguras();
      confere(pontos.every((p,q)=>nome==='falhaX' && q===3 ? !p : p && Math.abs(p[0]-G-L*q/8)<.01),
        'marcador em cada quadro que tem X · '+nome);
      if (nome==='falhaX') continue;
      w.v.tocar(true);
      confere(pontos[3] && Math.abs(2*pontos[3][1]-pontos[2][1]-pontos[4][1])<.01 &&
        igual(pintar(2.5),pontos[2]) && igual(pintar(3.5),pontos[3]), 'marcador em X=0,400 sem interpolar pela lacuna · '+nome);
      w.v.tocar(false);
    }
  });
  /* Um painel só, série conhecida com lacuna na amostra 4 e pontas bem diferentes. */
  async function linha(modo = 'fase') {
    const w = await vivo(), v = w.v, id = i => w.doc.getElementById(i), fora = gravador(), cria = w.doc.createElement; w.doc.createElement = x => { const e = cria(x); if (x === 'canvas') e.getContext = () => fora.g; return e; };
    for (const [i, H] of [['tempo', 54], ['faixas', 200]]) { id(i).clientWidth = 1000; id(i).clientHeight = H; }
    for (let k = 0; k < 4; k++) { w.quadro(16); await espera(); }
    const V = [0, 10, 4, 8, null, 6, 2, 30], frente = gravador(), regua = gravador(); for (const c of cenas(w)) { const m = c.metricas.get('tronco'); m.valores = V.slice(); m.n = 7; m.min = 0; m.max = 30; }
    id('curvas').getContext = () => frente.g; id('regua').getContext = () => regua.g; v.E.modo = modo; v.E.sel = ['tronco']; v.E.semCurva = []; v.E.doca = 'curvas'; id('faixas').clientWidth = 1001; w.emite({ type: 'resize' }); v.medirDoca(); fora.zera(); v.desenhar();
    const trilha = fora.traco.slice(), pinta = () => { frente.zera(); regua.zera(); id('curvas').chave = id('regua').chave = ''; v.desenhar(); return { x: frente.traco[0][0], bolas: frente.bolas.filter(b => b[2] === 4.5), regua: regua.traco[0][0], textos: frente.textos.map(x => x[0]) }; };
    return { w, v, V, id, pinta, trilha };
  }
  await teste('linha do tempo e marcas a cada pose', async () => {
    const L = await linha(), { w, v, id, pinta, trilha } = L, N = 8, larg = v.larguras(), X = f => larg.G + f / N * larg.L, perto = (a, b) => Math.abs(a - b) < .02, curva = []; for (const p of trilha) if (p[2] === 'l' && curva.at(-1) || p[2] === 'm') curva.push(p);
    const dados = curva.filter(p => p[0] >= larg.G - .01 && [0, 1, 2, 3, 5, 6, 7].some(q => perto(p[0], X(q)))); confere([0, 1, 2, 3, 5, 6, 7].every(q => dados.some(p => perto(p[0], X(q)))), 'cada amostra fica no instante dela, sem meio quadro de desvio');
    v.E.vel = .1; v.pos = 1 / N; v.tocar(true); w.quadro(16); const xs = [], rs = [], bs = []; let junto = true; for (let k = 0; k < 20; k++) { id('curvas').chave = id('regua').chave = ''; w.quadro(13); const p = pinta(); xs.push(p.x); rs.push(p.regua); bs.push(p.bolas[0]); junto = junto && perto(p.bolas[0][0], p.x) && perto(p.x, p.regua); }
    confere(xs.every((x, i) => !i || x > xs[i - 1]) && rs.every((x, i) => !i || x > rs[i - 1]), `a 0,1x, a linha e a marca andam nas 20 poses, de ${xs[0].toFixed(1)} a ${xs.at(-1).toFixed(1)} px`); confere(junto, 'bola, linha e régua no mesmo instante');
    const Y = q => dados.find(p => perto(p[0], X(q)))[1]; v.pos = 1.25 / N; let p = pinta(); confere(perto(p.bolas[0][1], Y(1) + (Y(2) - Y(1)) * .25) && perto(p.x, X(1.25)), 'a bola fica no traço, a um quarto do caminho'); const m = cenas(w)[0].metricas.get('tronco'); confere(p.textos.some(x => /^A +10(?:,0+)?\D*$/.test(x)) && m.valores[1] === 10, 'o número escrito é o da amostra inteira: ' + p.textos.filter(x => /^A /.test(x)));
    v.pos = 3.5 / N; p = pinta(); confere(p.bolas.length && perto(p.bolas[0][0], X(3)) && perto(p.bolas[0][1], Y(3)) && perto(p.x, X(3.5)), 'antes da lacuna a bola espera na última amostra medida, e a linha segue'); v.pos = 4.5 / N; confere(!pinta().bolas.length, 'na lacuna não há bola');
    confere(!trilha.some((a, i) => i && a[2] === 'l' && perto(a[0], X(5)) && perto(trilha[i - 1][0], X(3))), 'o traço não liga a lacuna');
    v.pos = 7.6 / N; p = pinta(); confere(perto(p.bolas[0][0], X(7)) && perto(p.bolas[0][1], Y(7)), 'no fim do clipe a bola fica na última amostra, sem rumo à primeira'); confere(!trilha.some((a, i) => i && a[2] === 'l' && a[0] < trilha[i - 1][0] - 1 && a[0] >= larg.G - .01 && trilha[i - 1][0] >= X(6.9)), 'o ciclo vira sem traço do fim ao começo');
    v.pos = 2.7 / N; v.tocar(false); p = pinta(); confere(v.quadroEm(cenas(w)[0], v.pos) === 2 && perto(p.x, X(2)) && perto(p.regua, X(2)) && perto(p.bolas[0][0], X(2)) && perto(p.bolas[0][1], Y(2)), 'pausar põe linha, marca e bola na amostra da tela');
    w.tecla('ArrowRight'); p = pinta(); confere(perto(p.x, X(3)) && perto(p.bolas[0][1], Y(3)), 'um passo leva à amostra seguinte'); w.tecla('ArrowLeft'); w.tecla('ArrowLeft'); confere(perto(pinta().x, X(1)), 'e volta');
    id('tempo').getBoundingClientRect = () => ({ left: 0, top: 0, width: 1000, height: 54 }); const em = (n, x) => id('tempo').dispara(n, { clientX: x, clientY: 30, button: 0, pointerId: 1 }); em('pointerdown', X(5.4)); p = pinta(); confere(perto(p.x, X(5)) && perto(p.bolas[0][0], X(5)), 'arrastar mostra a amostra sob o ponteiro'); em('pointermove', X(6.2)); confere(perto(pinta().x, X(6)), 'e acompanha'); em('pointerup', X(6.2));
    const k = await linha('ms'); k.v.pos = 2.5 / N; k.v.tocar(true); const g = k.v.larguras(); p = k.pinta(); confere(perto(p.x, g.G + 2.5 / N * g.L) && perto(p.bolas[0][0], p.x), 'em tempo real vale o mesmo'); k.v.trocarModo('fase'); confere(k.v.quadroEm(cenas(k.w)[0], k.v.pos) === 2, 'trocar entre ciclo e tempo real mantém o quadro'); k.v.tocar(false);
  });
  await teste('tempo real com clipe curto repetido', async () => {
    const { w, v, pinta, id } = await linha('ms'), [a, b] = cenas(w); b.total = 5; const m = b.metricas.get('tronco'); m.valores = [1, 2, 3, 4, 20]; m.n = 5; m.max = 20; id('faixas').clientWidth = 1002; v.medirDoca(); const g = v.larguras(), X = f => g.G + f / 8 * g.L; v.tocar(true);
    v.pos = 5.5 / 8; const p = pinta(); confere(v.quadroEm(b, v.pos) === 0 && p.bolas.some(z => Math.abs(z[0] - X(5.5)) < .02), 'o clipe curto recomeça e a bola dele segue a linha'); v.pos = 4.7 / 8; confere(pinta().bolas.some(z => Math.abs(z[0] - X(4)) < .02), 'e no fim dele a bola espera na última amostra'); v.tocar(false); confere(a.total === 8, 'sem mexer no outro');
  });
  await require('./visor_relogio.cjs')({ teste, confere, linha, cenas, gravador });
  if (require.main === module) await teste('saída da suíte interrompida', () => {
    // O processo filho usa o controle curto e troca apenas a prova do relógio, em memória.
    for (const [caso, prova, mensagem] of [
      ['exceção depois de FALHOU', "confere(false,'x'); throw new Error('falha no relógio')", 'falha no relógio'],
      ['promessa sem conclusão', 'await new Promise(()=>{})', 'sem resumo']
    ]) {
      const filho = require('node:child_process').spawnSync(process.execPath, ['-e', `
        require.cache[require.resolve('./visor_relogio.cjs')] = { exports: async ({confere}) => {
          ${prova}
        }};
        require('./visor_web.cjs');
      `, 'visor_web.cjs', '--controle'], {cwd:__dirname, encoding:'utf8'});
      confere(filho.status===1 && !filho.stdout.includes('passaram') && filho.stderr.includes(mensagem) &&
        (mensagem==='sem resumo' || filho.stdout.includes('FALHOU x')),
        'saída não zero · '+caso);
    }
  });
  await teste('nitidez', async () => {
    const w = await vivo(), v = w.v, s = w.doc.getElementById('nitidez'), p = v.paineis[0]; for (let k = 0; k < 3; k++) w.quadro(16); confere(v.E.nitidez === 'equilibrada', 'começa equilibrada'); const lados = []; for (const q of v.paineis) { const m = q.modelo, d = m.obj.desenhar; m.obj.desenhar = (...a) => { lados.push([a[1], a[4]]); for (let k = 0; k < 12; k++) d(...a); return d(...a); }; }
    v.desenhar(); v.pos = .3; v.desenhar(); await espera(); w.quadro(500); w.quadro(500); v.desenhar(); const pleno = Math.max(...lados.map(x => x[0])); lados.length = 0; v.E.vel = .5; v.tocar(true); for (let k = 0; k < 30; k++) w.quadro(16); const menor = Math.min(...lados.map(x => x[0]));
    confere(menor < pleno && menor >= pleno * .6 - 32, `equilibrada cede sem cair demais: ${menor} de ${pleno}`); confere(/^Nitidez \d+%$/.test(p.motor.textContent) && !p.motor.hidden, 'e o painel avisa: ' + p.motor.textContent);
    s.value = 'fixa'; s.dispara('change'); w.quadro(16); lados.length = 0; for (let k = 0; k < 10; k++) w.quadro(16); confere(lados.length && lados.every(x => x[0] === pleno) && !/nitidez/.test(p.motor.textContent), 'fixa toca em resolução cheia, sem aviso'); v.tocar(false); w.emite({ type: 'pagehide' }); const o = await vivo(w.caixa); confere(o.v.E.nitidez === 'fixa', 'a escolha volta ao reabrir');
  });
  await teste('câmeras com o lado certo', async () => {
    const w = await vivo(), nome = Object.fromEntries(w.v.cameras.map(c => [c[0], c[1] + '. ' + c[3]])); confere(w.v.cameras.length === 15 && new Set(w.v.cameras.map(c => c[1])).size === 15, '15 câmeras, nomes sem repetir');
    confere(['lateral', 'lado', 'direita'].every(k => /Lado direito/.test(nome[k])) && /Lado esquerdo/.test(nome['foto-lado']), 'os lados são os do personagem'); confere(!/outro lado/.test(Object.values(nome).join()) && /2°/.test(nome.verso) && /sem inclinação/.test(nome.reta), 'o verso diz a inclinação que tem'); confere(new Set(w.v.cameras.map(c => c[2])).size >= 5, 'agrupadas por função');
  });
  await teste('enquadrar, zoom e foco no corpo', async () => {
    const w = await vivo(), v = w.v, id = i => w.doc.getElementById(i), p = v.paineis[0]; for (let k = 0; k < 3; k++) w.quadro(16); v.desenhar(); const z0 = p.lugar[2]; id('z-mais').click(); v.desenhar(); confere(Math.abs(p.lugar[2] / z0 - 1.25) < 1e-6 && Math.abs(v.paineis[1].lugar[2] - p.lugar[2]) < 1e-6 && id('z-valor').textContent === '125%', 'o zoom vale para todos e mostra a porcentagem');
    let segurou = 0; const L0 = p.lugar.slice(), alvo = [300, 250].map((x, i) => (x - L0[i]) / L0[2]); id('palco').dispara('wheel', { target: p.tela, clientX: 300, clientY: 250, deltaY: -50, ctrlKey: false, preventDefault() { segurou++; } }); v.desenhar(); confere(p.lugar[2] / z0 > 1.2 && segurou === 1, 'rolar aproxima'); confere(Math.hypot(p.lugar[0] + alvo[0] * p.lugar[2] - 300, p.lugar[1] + alvo[1] * p.lugar[2] - 250) < 1e-6, 'e o que está sob o ponteiro fica onde está'); const x0 = p.lugar[0]; p.tela.dispara('pointerdown', { button: 0, shiftKey: true, clientX: 100, clientY: 100 }); p.tela.dispara('pointermove', { clientX: 140, clientY: 100, pointerType: 'mouse' }); p.tela.dispara('pointerup', {}); v.desenhar(); confere(Math.abs(p.lugar[0] - x0 - 40) < 1e-6, 'arrastar com Shift move');
    id('z-valor').click(); v.desenhar(); confere(Math.abs(p.lugar[2] - z0) < 1e-6 && id('z-valor').textContent === '100%', 'um clique volta ao enquadramento'); confere(id('foco-corpo').disabled, 'sem articulações do corpo, o foco fica indisponível');
  });
  await teste('recentralizar', async () => {
    const w = await vivo(), v = w.v, id = i => w.doc.getElementById(i), p = v.paineis[0], b = id('recentralizar'); for (let k = 0; k < 3; k++) w.quadro(16); v.pos = .4; v.desenhar(); const casa = p.lugar.slice(), estado = () => [v.pos, v.E.vista, v.E.foco, v.E.ver, v.paineis.map(q => q.clipe)], antes = estado();
    confere(/id="recentralizar"[^>]*aria-label="Recentralizar"[^>]*title="Recentralizar"[^>]*>\s*<svg><use href="#i-mira"/.test(INDEX) && INDEX.includes('id="i-mira"'), 'ícone de mira, título e nome acessível');
    for (let k = 0; k < 3; k++) id('z-mais').click(); p.tela.dispara('pointerdown', { button: 2, clientX: 100, clientY: 100 }); p.tela.dispara('pointermove', { clientX: 260, clientY: 30, pointerType: 'mouse' }); p.tela.dispara('pointerup', {}); v.desenhar(); confere(Math.abs(p.lugar[2] / casa[2] - 1.25 ** 3) < 1e-6 && Math.abs(p.lugar[1] - casa[1]) > 50 && !b.disabled && !b.hidden, 'com zoom e arraste, o botão continua à mão');
    b.click(); v.desenhar(); confere(p.lugar.every((x, i) => Math.abs(x - casa[i]) < 1e-6) && id('z-valor').textContent === '100%', 'volta ao centro e a 100%'); confere(igual(estado(), antes), 'câmera, pose, foco e modo ficam');
  });
  await teste('cada painel no próprio enquadramento', async () => {
    const w = await vivo(), v = w.v, id = i => w.doc.getElementById(i), [a, b] = v.paineis; for (let k = 0; k < 4; k++) { w.quadro(16); await espera(); }
    const [A, B] = cenas(w); A.caixa = [.04, .08, .96, .96]; B.caixa = [.3, .1, .7, .5]; A.projecao = { ...A.projecao, px_por_m: 57 }; B.projecao = { ...B.projecao, px_por_m: 95 }; v.E.fisica = false; v.E.foco = 'tudo'; v.desenhar(); const cabe = (p, K) => p.lugar[0] + K[0] * p.lugar[2] >= 0 && p.lugar[0] + K[2] * p.lugar[2] <= p.w && p.lugar[1] + K[1] * p.lugar[2] >= 0 && p.lugar[1] + K[3] * p.lugar[2] <= p.h, ocupa = (p, K) => Math.max((K[2] - K[0]) * p.lugar[2] / (p.w - 24), (K[3] - K[1]) * p.lugar[2] / (p.base - 14));
    confere(b.lugar[2] > a.lugar[2] * 1.5 && [[a, A], [b, B]].every(([p, c]) => cabe(p, c.caixa) && Math.abs(ocupa(p, c.caixa) - 1) < 1e-6), 'Inteiro: cada um enche o próprio painel, sem corte'); const z = [a, b].map(p => p.lugar[2]); id('z-mais').click(); v.desenhar(); confere([a, b].every((p, i) => Math.abs(p.lugar[2] / z[i] - 1.25) < 1e-6), 'o zoom manual multiplica os dois');
    id('recentralizar').click(); v.E.fisica = true; v.desenhar(); const metro = (p, c) => p.lugar[2] * c.projecao.px_por_m / c.projecao.px; confere(Math.abs(metro(a, A) / metro(b, B) - 1) < 1e-6 && cabe(a, A.caixa) && cabe(b, B.caixa), 'escala física: o mesmo metro nos dois, sem corte'); id('z-menos').click(); v.desenhar(); confere(Math.abs(metro(a, A) / metro(b, B) - 1) < 1e-6, 'e continua com zoom'); id('recentralizar').click(); v.desenhar();
    v.E.fisica = false; const casa = () => [a, b].map(p => p.lugar.slice()); v.desenhar(); const c0 = casa(); let firme = true; for (let q = 0; q < 8; q++) { v.pos = (q + .5) / 8; v.desenhar(); firme = firme && igual(casa(), c0); } confere(firme, 'o enquadramento não anda com a pose');
  });
  await teste('rastro guardado', async () => {
    const w = await vivo(), v = w.v, p = v.paineis[0], riscos = []; for (let k = 0; k < 3; k++) w.quadro(16); const g = gravador(); p.tela.getContext = () => new Proxy(g.g, { get: (o, n) => n === 'stroke' ? d => { if (d && d.L) riscos.push(d.L.slice()); } : o[n], set: (o, n, x) => (o[n] = x, true) });
    v.E.camadas.rastro = true; v.E.vel = .1; const c = cenas(w)[0], solto = (i, fr, ponta) => { const [ox, oy, z] = p.lugar, L = c.eixos.slice(0, i + 1).map(e => e.at(ponta)); if (fr) L.push([0, 1].map(k => c.eixos[i].at(ponta)[k] + (c.eixos[i + 1].at(ponta)[k] - c.eixos[i].at(ponta)[k]) * fr)); return L.map(e => [ox + e[0] * z, oy + e[1] * z]); }, bate = (d, L) => d.length === L.length && d.every((x, k) => Math.hypot(x[0] - L[k][0], x[1] - L[k][1]) < 1e-6 && (x[2] === 'm') === !k);
    let certo = 0, vezes = 0; const olha = () => { riscos.length = 0; p.pintura = null; v.desenhar(); const [, i, fr] = w.malhas.filter(x => x[0] === ZED.id).at(-1); vezes++; certo += riscos.length === 8 && bate(riscos[0], solto(7, 0, 0)) && bate(riscos[2], solto(i, fr, 0)) && bate(riscos[4], solto(7, 0, -1)) && bate(riscos[6], solto(i, fr, -1)) ? 1 : 0; };
    v.tocar(true); for (const x of [.05, .2, .33, .34, .7, .95, .1, .5]) { v.pos = x; olha(); } confere(certo === vezes, `tocando, voltando e recomeçando: ${certo} de ${vezes} iguais ao caminho refeito`); const todo = p.trilho.L[0].todo; v.pos = .6; olha(); confere(p.trilho.L[0].todo === todo, 'sem refazer o que não mudou'); w.doc.getElementById('z-mais').click(); olha(); confere(certo === vezes && p.trilho.L[0].todo !== todo, 'zoom refaz no lugar certo'); v.tocar(false); v.pos = .3; olha(); confere(certo === vezes, 'pausado também');
  });
  /* O projeto aberto. Servidor e Ao vivo de mentira: o que se prova é o que a página faz com o que eles dizem. */
  const PROJETO = (n, mais) => { const skin = (c, extra) => ({ id: `mod-vivo${n}-${c}/13`, base: `${c}/13`, nome: 'Zé Simbionte', nome_da_base: 'Zé Oficial', campeao: 'Zé', slot: 13, pacote: true, ...extra });
    return { nome: 'zé_1', revisao: String(n), modelos: [{ modelo: 'principal', skin: skin('ze'), arquivos: { Run: 'run', Attack1: 'attack1' } }, { modelo: 'sombra', skin: skin('zesombra'), arquivos: { Run: 'run_sh' } }], varredura: null, ...mais }; };
  const achado = x => ({ modelo: 'principal', clipe: 'Attack1', acao: 'ataque', arquivo: 'attack1', quadro: 5, diz: 'mão dentro da coxa', valor: 4.25, un: 'cm', original: 0, riot: 1.5, defeito: true, motivo: null, vista: null, mais: [], ...x });
  async function doProjeto(gravado, r = PROJETO(1), mais = {}) {
    const op = {}, vistos = [], pedidos = [], Vivo = { iniciar: o => { Object.assign(op, o); return { aberto: true, ver: (...a) => vistos.push(a) }; } };
    const w = await vivo(gravado, { Vivo, clipes: [{ nome: 'Run', acao: 'corrida', arquivo: 'run' }, { nome: 'Attack1', acao: 'ataque', arquivo: 'attack1' }], ...mais }, async x => { pedidos.push(x.pathname + x.search); return ''; });
    const antes = w.v.paineis.length, mede = () => { for (const p of w.v.paineis) { p.area.clientWidth = p.w = 400; p.area.clientHeight = p.h = 300; } for (let k = 0; k < 4; k++) w.quadro(16); };
    if (r) { op.aoMudar(r, 'principal'); await op.abrir(r.modelos[0].skin, null); await espera(); mede(); }
    return { ...w, op, vistos, pedidos, antes, mede, id: i => w.doc.getElementById(i), linhas: () => acha(w.doc.getElementById('achados'), 'button.achado') };
  }
  await teste('projeto ao lado da original', async () => {
    const w = await doProjeto(), v = w.v, [a, b] = v.paineis; confere(w.antes === 0, 'com projeto, nada de outra skin é carregado antes'); confere(!w.pedidos.some(p => /id=(zed|ahri)/.test(p)), 'nem pedido ao servidor');
    confere(igual(v.paineis.map(p => p.id), ['mod-vivo1-ze/13', 'ze/13']) && cenas(w).every(c => c && c.clipe === 'Run'), 'o projeto em A e a original em B, no mesmo clipe'); confere(a.selo.textContent === 'Ao vivo' && b.selo.textContent === 'Original' && !b.selo.hidden && texto(b.b) === 'Zé Oficial', 'e cada um diz o que é');
    confere(v.E.camadas.partes === false && v.E.camadas.ligacoes === false, 'o esqueleto não cobre o corpo'); confere(a.etiqueta.textContent === 'run:' + v.quadroEm(a.cena, v.pos) && b.etiqueta.textContent === 'run:' + v.quadroEm(b.cena, v.pos), 'a captura do palco já diz clipe e quadro: ' + a.etiqueta.textContent);
    v.pos = .4; v.desenhar(); const cenaB = b.cena, r2 = PROJETO(2); w.op.aoMudar(r2, 'principal'); await w.op.abrir(r2.modelos[0].skin, null); confere(v.paineis[0] === a && a.id === 'mod-vivo2-ze/13' && b.cena === cenaB && v.pos === .4, 'a edição seguinte troca só o lado dela, no mesmo instante');
    await w.op.abrir(r2.modelos[1].skin, null); await espera(); confere(igual(v.paineis.map(p => p.id), ['mod-vivo2-zesombra/13', 'zesombra/13']), 'a sombra abre ao lado da original dela'); w.mede(); confere(v.paineis[0].etiqueta.textContent.startsWith('sombra run_sh:'), 'e a etiqueta diz que é a sombra: ' + v.paineis[0].etiqueta.textContent);
    w.emite({ type: 'pagehide' }); const pref = JSON.parse(w.caixa['forja.visor.2']); confere(pref.projeto === 'zé_1' && !pref.paineis.length, 'a página lembra do projeto, e não das skins virtuais');
    let lembrado; await vivo({ 'forja.visor.2': JSON.stringify(pref) }, { Vivo: { iniciar: o => { lembrado = o.lembrado; } } }); confere(lembrado === 'zé_1', 'e abre nele na volta'); await vivo({ 'forja.visor.2': JSON.stringify({ ...pref, projeto: '' }) }, { Vivo: { iniciar: o => { lembrado = o.lembrado; } } }); confere(lembrado === null, 'fechado por quem usa, não volta sozinho');
    let tela; await vivo(undefined, { location: { hash: '', search: '?vivo=Z%C3%A9+1' }, Vivo: { iniciar: o => { tela = o.tela; } } }); confere(tela === 'Zé 1', 'o nome do endereço chega inteiro ao Ao vivo');
  });
  await teste('projeto que não abre, e nenhum projeto', async () => {
    let w = await doProjeto(undefined, null); confere(!w.v.paineis.length && !w.pedidos.some(p => /catalogo/.test(p)), 'com projeto, a lista de skins do jogo não atrasa a abertura');
    w.op.aoMudar({ nome: 'quebrado', estado: 'erro', skin: null, modelos: [], varredura: null }, 'principal'); await espera(); confere(w.v.paineis.length === 2 && cenas(w).every(Boolean), 'projeto que não abre deixa o comparador à mão'); await w.op.abrir(PROJETO(1).modelos[0].skin, null); await espera(); confere(igual(w.v.paineis.map(p => p.id), ['mod-vivo1-ze/13', 'ze/13']), 'e, consertado, toma a tela');
    w = await doProjeto(undefined, null); w.op.aoMudar(null, 'principal'); await espera(); confere(w.v.paineis.length === 2 && w.v.paineis.every(p => !p.id.startsWith('mod-')), 'sem projeto nenhum, abre o comparador');
    const antiga = { n: 2, leiaute: 3, doca: 'curvas', fisica: false, camadas: { partes: true, ligacoes: true, solo: true }, vel: .5, paineis: [] }; w = await vivo({ 'forja.visor.2': JSON.stringify(antiga) }); confere(!w.v.E.camadas.partes && !w.v.E.camadas.ligacoes && w.v.E.fisica && w.v.E.vel === .5, 'a preferência antiga não cobre o corpo com o esqueleto, e o que foi escolhido fica');
    w = await doProjeto(); w.op.aoMudar(null, 'principal'); w.emite({ type: 'pagehide' }); confere(igual(JSON.parse(w.caixa['forja.visor.2']).paineis.map(p => p.id), ['ze/13']), 'fechado o projeto, a original não volta duas vezes');
  });
  await teste('mesma câmera para o par', async () => {
    const w = await doProjeto(), v = w.v, [a, b] = v.paineis, M = [[.4, 0, 0, .5], [0, 0, -.4, .9]]; a.cena.projecao = { px: 440, px_por_m: 176, matriz: M }; b.cena.projecao = { px: 440, px_por_m: 88, matriz: [[.2, 0, 0, .3], [0, 0, -.2, .8]] }; a.cena.caixa = [.2, .1, .8, .9]; b.cena.caixa = [.2, .5, .5, .85]; v.desenhar();
    const em = (p, x, z) => { const Q = p.cena.projecao.matriz, [ox, oy, l] = p.lugar; return [ox + (Q[0][0] * x + Q[0][3]) * l, oy + (Q[1][2] * z + Q[1][3]) * l]; }; let pior = 0; for (const [x, z] of [[0, 0], [1, 0], [0, 1.7], [-.4, .9]]) { const [p, q] = [em(a, x, z), em(b, x, z)]; pior = Math.max(pior, Math.hypot(p[0] - q[0], p[1] - q[1])); }
    confere(pior < 1e-6, `o mesmo ponto do mundo cai no mesmo lugar dos dois painéis: ${pior}`);
    const linha = p => +p.fundo.chave.split(',')[2]; confere(Math.abs(linha(a) - em(a, 0, 0)[1]) < 1e-6 && Math.abs(linha(a) - linha(b)) < 1e-6 && Math.abs(linha(a) - a.lugar[1] - a.comum.K[3] * a.lugar[2]) > 1, 'e a linha do chão é a do mundo, não a borda da figura');
  });
  await teste('girar à mão', async () => {
    const w = await doProjeto(undefined, PROJETO(1), { leve: { eixo_ossos: ['Bacia', 'Head'] } }), v = w.v, [a, b] = v.paineis, M = [[.4, 0, 0, .5], [0, 0, -.4, .9]], ponta = { L_Foot: [.3, -.2, .1], Head: [0, -.1, 1.7], Bacia: [0, 0, .9] }, miras = [], pedidos = w.pedidos.length;
    for (const p of [a, b]) { p.cena.projecao = { px: 440, px_por_m: 176, matriz: M, desloca: Array(8).fill([0, 0]), giro: 90, inclinacao: 0 }; p.cena.juntas = Object.fromEntries(Object.keys(ponta).map(o => [o, Array(8).fill([.5, .5])])); p.cena.juntas.L_Foot[3] = null; Object.assign(p.modelo.obj, { caminho: o => ponta[o] ? Float64Array.from(Array(8).fill(ponta[o]).flat()) : null, mirar: (...x) => miras.push([p, ...x]) }); }
    v.desenhar(); const casa = [a, b].map(p => p.lugar.slice()), base = a.cena, arrasta = (dx, dy, mais) => { a.tela.dispara('pointerdown', { button: 0, clientX: 100, clientY: 100, ...mais }); for (const k of [.5, 1]) a.tela.dispara('pointermove', { clientX: 100 + dx * k, clientY: 100 + dy * k, pointerType: 'mouse' }); a.tela.dispara('pointerup', {}); v.desenhar(); };
    w.malhas.length = 0; arrasta(60, 40); confere([a, b].every(p => w.malhas.some(x => x[0] === p.id)), 'o corpo é redesenhado nos dois, mesmo parado no quadro'); const c = a.cena, P = c.projecao, G = P.giro * Math.PI / 180, I = P.inclinacao * Math.PI / 180; confere(P.giro === 120 && P.inclinacao === 20 && b.cena.projecao.giro === 120 && miras.length === 2, `arrastar gira os dois igual: ${P.giro}°, ${P.inclinacao}°`);
    const certo = ([x, y, z]) => [Math.cos(G) * x - Math.sin(G) * y, -Math.sin(G) * Math.sin(I) * x - Math.cos(G) * Math.sin(I) * y - Math.cos(I) * z].map(t => t * .4), [pe, cab] = ['L_Foot', 'Head'].map(o => c.juntas[o][0]), d = certo(ponta.L_Foot).map((t, k) => t - certo(ponta.Head)[k]);
    confere(Math.hypot(pe[0] - cab[0] - d[0], pe[1] - cab[1] - d[1]) < 1e-9 && c.juntas.L_Foot[3] === null, 'as juntas giram com o corpo, e a escondida continua escondida'); confere([a, b].every((p, i) => igual(p.lugar, casa[i])), 'o tamanho e o lugar não pulam enquanto gira'); confere(w.pedidos.length === pedidos && w.id('v-nome').textContent === 'Girada 120°, 20° do alto', 'sem pedir nada ao servidor, e a câmera diz o ângulo');
    w.id('ver-lateral').click(); await espera(); await espera(); confere(base.extras === true && a.cena !== base && a.cena.extras === true && a.cena.metricas.size > 1, 'medida pedida com o corpo girado chega e aparece'); w.id('ver-lateral').click();
    arrasta(0, 999); confere(a.cena.projecao.inclinacao === 90, 'para no alto'); arrasta(30, 0, { shiftKey: true }); confere(a.cena.projecao.giro === 120 && Math.abs(a.lugar[0] - casa[0][0] - 30) < 1e-6, 'com Shift, move'); w.malhas.length = 0; await v.mudarVista('lateral'); v.desenhar(); confere(w.malhas.length >= 2 && a.cena === base && w.id('v-nome').textContent === 'Lado direito, reto', 'escolher a câmera na lista desfaz o giro');
  });
  await teste('achados da varredura', async () => {
    const V = { quando: Date.UTC(2026, 11, 28, 10), velha: false, lacunas: ['dance: sem original para comparar'], achados: [achado(), achado({ modelo: 'sombra', arquivo: 'run_sh', clipe: 'Run', quadro: 2, defeito: false, diz: 'joelho estala' }), achado({ arquivo: 'run', clipe: 'Run', quadro: 3, diz: 'casca abre', motivo: 'A casca abre em pétalas.' })] };
    const w = await doProjeto(undefined, PROJETO(1, { varredura: V })), v = w.v, L = w.linhas();
    confere(!w.id('achados').hidden && w.id('faixas').hidden, 'com projeto aberto, a doca começa nos achados'); confere(/^Achados 3$/.test(texto(w.id('ver-doca').children[0]).trim()), 'e a aba diz quantos pedem atenção: ' + texto(w.id('ver-doca').children[0]));
    confere(L.length === 3 && /Ataque · Attack1/.test(texto(L[0])) && /q 5/.test(texto(L[0])) && /4,3 cm · original 0 · Riot até 1,5/.test(texto(L[0])) && /Sombra · /.test(texto(L[1])), 'cada linha diz o clipe, o quadro, o que é e os três números: ' + texto(L[0]));
    const D = acha(w.id('achados'), 'details'); confere(D.length === 1 && !D[0].open && acha(D[0], 'button.achado').length === 1 && /1 declarado de propósito/.test(texto(D[0])), 'o que foi declarado de propósito fica à parte, recolhido'); confere(/sem original para comparar/.test(texto(w.id('achados'))), 'o que a varredura não viu também aparece');
    v.tocar(true); L[0].click(); await espera(); w.mede(); const [a, b] = v.paineis; confere(a.cena.clipe === 'Attack1' && b.cena.clipe === 'Attack1' && v.quadroEm(a.cena, v.pos) === 5 && v.quadroEm(b.cena, v.pos) === 5, `um clique leva os dois ao clipe e ao quadro: ${a.etiqueta.textContent}`); confere(L[0].dataset.aqui === 'agora' && L[1].dataset.aqui === '', 'e marca a linha em que se está');
    { const tris = [], g = new Proxy({}, { get: (o, k) => k in o ? o[k] : k === 'measureText' ? t => ({ width: String(t).length * 6 }) : (...a) => { if (k === 'moveTo') tris.push([o.fillStyle, ...a]); }, set: (o, k, x) => (o[k] = x, true) }), t = w.id('regua'); t.chave = null; t.getContext = () => g; v.desenhar(); const M = tris.filter(x => x[2] === 12), X = M.length ? M[0][1] : NaN; confere(M.length === 1 && M[0][0] === '#f0907e' && Number.isFinite(X), 'a régua marca o achado do clipe aberto, e só ele: ' + JSON.stringify(M));
      v.pos = 0; v.desenhar(); w.id('tempo').dispara('pointerdown', { button: 0, pointerId: 1, clientX: X + 5 }); w.id('tempo').dispara('pointerup', {}); v.desenhar(); confere(v.quadroEm(a.cena, v.pos) === 5, 'clicar perto da marca cai no quadro dela'); }
    L[1].click(); confere(igual(w.vistos.at(-1), ['sombra', 'Run']), 'o achado da sombra pede a sombra ao Ao vivo'); const r = PROJETO(1, { varredura: V }); w.op.aoMudar(r, 'sombra'); await w.op.abrir(r.modelos[1].skin, 'Run'); await espera(); w.mede(); confere(v.paineis[0].id.includes('zesombra') && v.quadroEm(v.paineis[0].cena, v.pos) === 2, 'e, quando ela abre, já está no quadro');
    w.op.aoMudar(PROJETO(1, { varredura: { ...V, velha: true, lacunas: [], achados: V.achados.slice(2) } }), 'sombra'); confere(/Nada pendente/.test(texto(w.id('achados'))) && /mudou depois dela/.test(texto(w.id('achados'))) && w.id('ver-doca').children[0].textContent === 'Achados', 'sem pendência diz isso, e avisa quando o pacote é mais novo que a varredura');
    w.op.aoMudar(PROJETO(1), 'sombra'); confere(/ainda não rodou/.test(texto(w.id('achados'))), 'projeto nunca varrido diz por quê'); w.op.aoMudar(null, 'principal'); confere(w.id('achados').hidden && !w.id('faixas').hidden && w.id('ver-doca').children.length === 2, 'sem projeto, a doca volta às curvas');
  });
  await teste('dizer qual quadro', async () => {
    const copiados = [], w = await doProjeto(undefined, PROJETO(1), { navigator: { clipboard: { writeText: async t => { copiados.push(t); } } } }), v = w.v, [a, b] = v.paineis, M = [[.4, 0, 0, .5], [0, 0, -.4, .9]]; for (const p of [a, b]) p.cena.projecao = { px: 440, px_por_m: 176, matriz: M, giro: 90, inclinacao: 0 };
    const campo = w.id('r-quadro'); campo.value = '6'; campo.dispara('keydown', { key: 'Enter' }); v.desenhar(); confere(v.quadroEm(a.cena, v.pos) === 6 && v.quadroEm(b.cena, v.pos) === 6, 'digitar o número leva os dois ao quadro'); campo.value = '999'; campo.dispara('keydown', { key: 'Enter' }); v.desenhar(); confere(v.quadroEm(a.cena, v.pos) === 7, 'e o número grande demais para no último'); campo.value = '6'; campo.dispara('keydown', { key: 'Enter' }); v.desenhar();
    w.id('copiar').click(); await espera(); confere(copiados[0] === "zé_1 · Corrida · Run · quadro 6 de 7 · Lado direito, reto\n./f folha 'zé_1' run:6 --contra --vistas direita", 'o texto copiado diz tudo e traz o comando: ' + copiados[0]);
    a.cena.juntas = b.cena.juntas = { L_Foot: Array(8).fill([.5, .85]), Head: Array(8).fill([.5, .2]) }; a.cena.pais = b.cena.pais = { L_Foot: null, Head: null }; const [ox, oy, l] = a.lugar; w.id('palco').dispara('wheel', { target: a.tela, clientX: ox + .5 * l, clientY: oy + .84 * l, deltaY: -60, preventDefault() {} }); for (let k = 0; k < 5; k++) w.id('z-mais').click(); v.desenhar(); w.id('copiar').click(); await espera();
    confere(/ · perto de L_Foot\n.* --foco L_Foot --escala \d\.\d\d$/.test(copiados[1]), 'com zoom, diz a parte do corpo e pede a folha dela: ' + copiados[1]);
    const F = w.c.Achados; confere(F.vistaDaFolha(0, 56) === 'jogo' && F.vistaDaFolha(180, 8) === 'verso' && F.vistaDaFolha(-90, 5) === 'lado' && F.vistaDaFolha(0, 90) === 'cima' && F.texto({ skin: 'Zed', rotulo: 'Corrida · Run', quadro: 1, total: 9, camera: 'Frente, reta' }) === 'Zed · Corrida · Run · quadro 1 de 8 · Frente, reta', 'cada câmera acha a da folha mais perto, e skin da Riot vai sem comando');
  });
  await teste('foco no corpo', async () => {
    const J = ['Head', 'Pelvis', 'L_Hand', 'R_Hand', 'L_Foot', 'R_Foot', 'Spine1'], juntas = Object.fromEntries(J.map((n, i) => [n, Array(8).fill([.45 + (i % 3) * .05, .4 + i * .05])])); juntas.Weapon = Array(8).fill([.79, .12]);
    const w = await vivo(undefined, { leve: { juntas, pais: {} } }), v = w.v, id = i => w.doc.getElementById(i), p = v.paineis[0]; for (let k = 0; k < 3; k++) { w.quadro(16); await espera(); } id('foco-tudo').click(); v.desenhar(); const z0 = p.lugar[2]; confere(!id('foco-corpo').disabled, 'com as articulações, o foco aparece'); id('foco-corpo').click(); v.desenhar(); confere(p.lugar[2] > z0 * 1.2 && v.E.foco === 'corpo', `o corpo ocupa mais tela: ${(p.lugar[2] / z0).toFixed(2)}×`); w.tecla('h'); v.desenhar(); confere(Math.abs(p.lugar[2] - z0) < 1e-6 && v.E.foco === 'tudo', 'H volta a enquadrar tudo');
  });
  await teste('enquadramento automático', async () => {
    const J = ['Head', 'Pelvis', 'L_Hand', 'R_Hand', 'L_Foot', 'R_Foot', 'Spine1'], juntas = Object.fromEntries(J.map((n, i) => [n, Array(8).fill([.45 + (i % 3) * .05, .4 + i * .05])])), CH = 'forja.visor.2', pronto = async w => { for (let k = 0; k < 4; k++) { w.quadro(16); await espera(); } w.v.desenhar(); return w; };
    const marca = w => ['auto', 'tudo', 'corpo'].filter(k => w.doc.getElementById('foco-' + k).getAttribute('aria-pressed') === 'true').join(), w = await pronto(await vivo(undefined, { leve: { juntas, pais: {} } })), v = w.v, id = i => w.doc.getElementById(i), p = v.paineis[0], [A, B] = cenas(w);
    confere(v.E.foco === 'auto' && marca(w) === 'auto', 'abre no automático'); A.caixa = [.02, .1, .98, .95]; A.foco = [.4, .35, .6, .75]; B.caixa = [.38, .33, .62, .77]; B.foco = [.4, .35, .6, .75]; v.desenhar(); const [a, b] = v.paineis, z = a.lugar[2];
    confere(!a.avisoCorte.hidden && b.avisoCorte.hidden, 'o aviso aparece só no painel que pode cortar'); let firme = true; for (let q = 0; q < 8; q++) { v.pos = q / 8; v.desenhar(); firme = firme && a.lugar[2] === z; } confere(firme, 'não muda com o quadro'); id('z-mais').click(); v.desenhar(); confere(Math.abs(a.lugar[2] / z - 1.25) < 1e-6 && v.E.foco === 'auto', 'zoom não troca a escolha'); id('recentralizar').click(); v.desenhar(); confere(a.lugar[2] === z && v.E.foco === 'auto', 'recentralizar também não');
    a.avisoCorte.click(); v.desenhar(); confere(v.E.foco === 'tudo' && marca(w) === 'tudo' && a.lugar[2] < z * .8 && a.avisoCorte.hidden, 'o aviso leva a Inteiro, sem corte'); w.emite({ type: 'pagehide' }); const salvo = w.caixa[CH]; confere(JSON.parse(salvo).foco === 'tudo', 'a escolha manual é gravada'); w.tecla('0'); v.desenhar(); confere(v.E.foco === 'auto' && a.lugar[2] === z, '0 volta ao automático'); w.tecla('w'); confere(v.E.foco === 'corpo', 'W continua em Corpo'); w.tecla('h'); confere(v.E.foco === 'tudo', 'H continua em Inteiro');
    const volta = async mais => (await vivo({ [CH]: JSON.stringify({ ...JSON.parse(salvo), ...mais }) })).v.E.foco; confere(await volta({}) === 'tudo', 'Inteiro escolhido volta como Inteiro'); confere(await volta({ foco: 'corpo', focoDe: undefined }) === 'corpo', 'Corpo de antes continua'); confere(await volta({ focoDe: undefined }) === 'auto', 'o Inteiro antigo, que era só o padrão, vira automático'); confere(await volta({ foco: 'x' }) === 'auto', 'valor estranho vira automático');
    const sem = await pronto(await vivo()); confere(sem.v.E.foco === 'auto' && sem.v.paineis.every((q, i) => q.avisoCorte.hidden && q.lugar && Math.abs(Math.max((cenas(sem)[i].caixa[2] - cenas(sem)[i].caixa[0]) * q.lugar[2] / (q.w - 24), (cenas(sem)[i].caixa[3] - cenas(sem)[i].caixa[1]) * q.lugar[2] / (q.base - 14)) - 1) < 1e-6), 'sem foco nem articulações: Inteiro, sem aviso');
    const D = amostra({ skins: [ZED, MEU] }); for (const k in D) if (k.startsWith('/api/cena')) D[k].juntas = juntas; const o = abrir(D); await espera(); await espera(); const oc = o.v.paineis[0].cena; confere(o.v.E.foco === 'auto' && oc && !oc.foco, 'página exportada: abre no automático com cena sem foco');
    oc.caixa = [.02, .1, .98, .95]; o.v.desenhar(); confere(!o.v.paineis[0].avisoCorte.hidden, 'e aproxima pelas articulações, com o aviso');
  });
  await teste('ao vivo', async () => {
    let abre = null, falha = '', trava = null; const pedidos = [], w = await vivo(undefined, { Vivo: { iniciar: o => { abre = o.abrir; } } }, async (x, id) => { if (/^mod-vivo/.test(id || '')) { pedidos.push(x.pathname); if (trava && x.pathname === '/api/previa') await trava(id); if (falha === id) return 'arquivo em gravação'; } return ''; }), v = w.v;
    for (let k = 0; k < 3; k++) w.quadro(16); confere(typeof abre === 'function' && !w.doc.getElementById('ao-vivo').hidden, 'com servidor, o visor entrega abrir() ao Vivo'); const ficha = n => ({ id: `mod-vivo${n}-ahri/0`, campeao: 'Ahri', nome: 'Projeto', slot: 0, pacote: true, base: 'ahri/0' }), outro = v.paineis[1].id, vis = () => v.catalogo.filter(s => /^mod-vivo/.test(s.id)).map(s => s.id);
    v.pos = .4; w.doc.getElementById('z-mais').click(); const antes = [v.pos, v.E.vista, w.doc.getElementById('z-valor').textContent]; const r = await abre(ficha('a'), null); confere(r === true && v.paineis[0].id === ficha('a').id && v.paineis[1].id === outro && cenas(w)[0].metricas.size > 0, 'a edição entra no painel ativo, e o outro fica'); confere(igual([v.pos, v.E.vista, w.doc.getElementById('z-valor').textContent], antes), 'posição, câmera e zoom ficam'); confere(v.paineis[0].clipe === 'Run' && pedidos.includes('/api/previa') && pedidos.includes('/api/clipes'), 'mesmo clipe, pelas rotas normais');
    await abre(ficha('b'), 'Run'); confere(v.paineis[0].id === ficha('b').id && igual(vis(), [ficha('b').id]), 'a revisão nova troca a antiga sem acumular fichas'); const cena = v.paineis[0].cena; falha = ficha('c').id; let erro = ''; try { await abre(ficha('c'), null); } catch (x) { erro = x.message; }
    confere(/gravação/.test(erro) && v.paineis[0].id === ficha('b').id && v.paineis[0].cena === cena && v.paineis[0].estado === 'pronto' && igual(vis(), [ficha('b').id]), 'uma falha volta ao Vivo e não mexe no que está na tela: ' + erro);
    let solta; trava = id => id === ficha('d').id ? new Promise(f => { solta = f; }) : null; const lenta = abre(ficha('d'), null); for (let k = 0; k < 20 && !solta; k++) await espera(); const nova = await abre(ficha('e'), null); solta(); const velha = await lenta; confere(nova === true && velha === false && v.paineis[0].id === ficha('e').id && igual(vis(), [ficha('e').id]), 'numa corrida vale o pedido mais novo');
    w.emite({ type: 'pagehide' }); confere(!Object.values(w.caixa).some(x => /mod-vivo/.test(x)), 'a tela guardada não cita a ficha temporária'); confere((await vivo()).doc.getElementById('ao-vivo').hidden, 'sem o módulo, o botão some');
  });
  await teste('conjunto marcado', async () => {
    const w = await vivo(), v = w.v, id = i => w.doc.getElementById(i), B = () => id('m-conjuntos').children, ligados = () => B().filter(b => b.getAttribute('aria-pressed') === 'true').map(b => texto(b).trim()); for (let k = 0; k < 4; k++) { w.quadro(16); await espera(); } if (id('lateral').hidden) id('ver-lateral').click(); await espera(); v.montarMetricas();
    const de = t => B().find(b => texto(b).trim() === t); let certos = 0; const nomes = B().filter(b => !/^Filtrar/.test(texto(b).trim()) && !b.disabled).map(b => texto(b).trim()); for (const n of nomes) { v.E.sel = null; de(n).click(); w.quadro(16); if (v.E.sel) { confere(igual(ligados(), [n]), 'escolher ' + n + ' marca só ele'); certos++; } } confere(certos > 1, certos + ' conjuntos com medida na amostra');
    de(nomes[0]).click(); v.E.sel = [...v.E.sel, 'outra']; v.montarMetricas(); confere(!ligados().length, 'mexer na seleção desmarca'); const f = B().find(b => /^Filtrar: Visão 2D/.test(texto(b).trim())); confere(!f || f.className === 'filtro', 'Visão 2D aparece como filtro, à parte');
  });
  await teste('rolar as curvas em pausa', async () => {
    const w = await vivo(), v = w.v, id = i => w.doc.getElementById(i), f = id('faixas'), g = gravador(), r = gravador(); for (let k = 0; k < 3; k++) w.quadro(16); f.clientHeight = 100; f.clientWidth = 900; v.E.doca = 'curvas'; v.E.sel = ['tronco', 'arco', 'agora']; v.medirDoca(); id('curvas').getContext = () => g.g; id('regua').getContext = () => r.g; v.tocar(false); w.quadro(16);
    const nomes = () => g.textos.length, malhas = w.malhas.length; g.zera(); r.zera(); f.scrollTop = 60; f.dispara('scroll'); w.quadro(16); confere(nomes() > 0 && !r.textos.length && w.malhas.length === malhas, 'só as curvas são refeitas, no quadro seguinte'); g.zera(); w.quadro(16); confere(!nomes(), 'e nada mais fica pendente');
  });
  await teste('laço com série nula', async () => {
    const w = await vivo(), v = w.v, f = w.doc.getElementById('faixas'); f.clientHeight = 200; f.clientWidth = 900; w.quadro(16); v.tocar(true); w.quadro(40); for (const p of v.paineis) p.cena = null; let erro = ''; try { v.desenhar(); } catch (x) { erro = String(x); }
    confere(!erro, 'curva sem métrica em nenhum painel não quebra o desenho' + (erro && ': ' + erro)); let vivos = 0; for (let k = 0; k < 5; k++) vivos += w.quadro(40) > 0; confere(vivos === 5, 'e a reprodução segue');
    v.tocar(false);
  });

  await espera(); reprova('fim');
  if (!total) throw new Error('Nenhuma verificação executada');
  console.log(`${total - falhas}/${total} passaram`);
  terminou = true;
})().catch(erro => { console.error(erro); process.exitCode = 1; });
