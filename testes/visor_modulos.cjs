// node testes/visor_modulos.cjs — relogio.js, cenas.js e metricas.js sozinhos, sem página nem app.js.
'use strict';
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const fonte = n => fs.readFileSync(path.join(__dirname, '../forja/visor_web', n), 'utf8');
const abre = (n, mundo) => { const window = mundo.window || {}; new Function('window', ...Object.keys(mundo).filter(k => k !== 'window'), fonte(n))(window, ...Object.entries(mundo).filter(([k]) => k !== 'window').map(x => x[1])); return window; };
const calma = async () => { for (let i = 0; i < 20; i++) await new Promise(r => setImmediate(r)); };
/* Os erros que estes testes provocam de propósito. Qualquer outro reprova. */
const vistos = [], calado = { ...console, error: x => vistos.push(String(x && x.message || x)) }, ESPERADOS = /^(x|A prévia é de outra cena\.|a malha não corresponde a esta cena|A prévia veio sem o enquadramento\.|A prévia não corresponde à cena completa\.)$/;

function relogio() {
  assert.ok(!/requestAnimationFrame/.test(fonte('app.js') + fonte('cenas.js') + fonte('palco.js') + fonte('enquadramento.js')), 'o quadro é pedido só em relogio.js');
  const fila = [], conta = { montar: 0, medir: 0, desenhar: 0 }, avisos = [], ajustes = { modo: 'fase', vel: 1, repetir: true }; let erro = null, A = { total: 8, fps: 8, quadros: [0, 2, 4, 6] }, B = { total: 4, fps: 8, quadros: [0, 1, 2, 3] };
  const { Relogio } = abre('relogio.js', { requestAnimationFrame: f => fila.push(f), console: calado });
  const cria = parado => Relogio.criar({ ajustes, parado, ativa: () => A, prontas: () => [A, B].filter(Boolean), montar: () => conta.montar++, medir: () => conta.medir++, desenhar() { conta.desenhar++; if (erro) throw erro; }, aoTocar: v => avisos.push(v) });
  const roda = t => fila.splice(0).forEach(f => f(t)); let r = cria(false);
  // Um quadro por vez, por mais que se peça. Remontar já mede.
  r.redesenhar(); r.redesenhar(); r.remedir(); r.remontar(); assert.equal(fila.length, 1); roda(0); assert.deepEqual(conta, { montar: 1, medir: 0, desenhar: 1 }); r.remedir(); roda(1); assert.equal(conta.medir, 1); assert.equal(fila.length, 0, 'parado não fica pedindo quadro');
  // Interação local não redesenha tudo; um desenho completo tem precedência.
  let locais = 0; const alvo = () => locais++; r.atualizarLocal(alvo); r.atualizarLocal(alvo); assert.equal(fila.length, 1); roda(2); assert.deepEqual([locais, conta.desenhar], [1, 2]); r.atualizarLocal(alvo); r.redesenhar(); roda(3); assert.deepEqual([locais, conta.desenhar], [1, 3]);
  // Tocar anda pelo tempo e pela velocidade, dá a volta, e um erro de desenho não para.
  r.tocar(true); roda(1000); roda(1100); assert.ok(Math.abs(r.pos - .1) < 1e-9 && fila.length === 1); assert.equal(r.poseEm(A, r.pos).i, 0); assert.ok(r.poseEm(A, r.pos).fr > 0); roda(1105); assert.ok(Math.abs(r.pos - .1) < 1e-9, 'quadro cedo demais não anda'); erro = new Error('x'); roda(1200); erro = null; assert.ok(r.tocando && fila.length === 1 && Math.abs(r.pos - .2) < 1e-9);
  r.pos = .99; roda(1300); assert.ok(r.pos < .1 && r.tocando, 'repete'); ajustes.repetir = false; r.pos = .99; roda(1400); assert.ok(!r.tocando && r.quadroEm(A, r.pos) === 7, 'sem repetir, para no último'); assert.deepEqual(avisos, [true, false]); ajustes.repetir = true; roda(1500);
  // Pausado, tudo no início do quadro do ativo. Passos dão a volta.
  r.pos = 0; r.passo(1); assert.equal(r.pos, 1 / 8); r.passo(-2); assert.equal(r.quadroEm(A, r.pos), 7); assert.equal(r.poseEm(A, r.pos).i, 3); assert.equal(r.poseEm(A, r.pos).fr, 0);
  ajustes.modo = 'ms'; assert.equal(r.alcance(), 1000); assert.deepEqual(r.lugares(B, 1), [.125, .625], 'clipe curto cai duas vezes na régua'); assert.equal(r.quadroEm(B, 5.2 / 8), 1); ajustes.modo = 'fase'; assert.equal(r.pontoEm(A, [1, 1, 1, 1, 1, 1, 1, null]), null, 'lacuna não vira ponto');
  roda(1600); r.mostrar(false); r.tocar(true); r.redesenhar(); assert.equal(fila.length, 0, 'fora da vista não pede quadro'); const m = conta.medir; r.mostrar(true); assert.equal(fila.length, 1); roda(1700); assert.equal(conta.medir, m + 1); r.tocar(false); fila.length = 0;
  A = B = null; r = cria(true); assert.ok(r.oculto); assert.equal(r.alcance(), 0); r.tocar(true); r.passo(1); assert.ok(!r.tocando && fila.length === 0, 'sem cena não toca');
}

const matriz = [[1, 0, 0, 0], [0, 0, 1, 0]], base = (id, clipe, mais) => ({ id, clipe, vista: 'lateral', total: 2, fps: 30, quadros: [0, 1], eixos: [], projecao: { matriz }, ...mais });
const cena = (id, clipe, mais) => base(id, clipe, { imagens: ['data:image/webp;base64,AA', 'data:image/webp;base64,AA'], metricas: [{ id: 'tronco', nome: 'tronco', valores: [1, 2] }], ...mais }), previa = (id, clipe, mais) => base(id, clipe, { caixa: [.1, .1, .9, .9], ...mais }), malha = (id, clipe) => ({ versao: 1, id, clipe, quadros: [0, 1] });
function rede(resposta, demo = null) {
  const pedidos = [], soltos = [], abertos = { agora: 0, pico: 0 }, tela = tinta => ({ getContext: () => ({ clearRect() {}, drawImage() {}, getImageData: (x, y, w, h) => ({ data: new Uint8Array(w * h * 4).fill(tinta) }) }) });
  const window = { ModeloWasm: { preparar: async d => ({ desenhar: () => ({}), liberar: () => soltos.push(d.id) }) } };
  const { Cenas } = abre('cenas.js', { window, console: calado, document: { createElement: () => tela(255) }, Image: class { set src(_) { queueMicrotask(() => this.onload()); } }, setTimeout: f => setImmediate(f),
    fetch: async (url, { signal } = {}) => { const u = new URL(url, 'http://x'), q = Object.fromEntries(u.searchParams); pedidos.push(u.pathname + ' ' + [q.id, q.clipe].filter(Boolean).join(' ')); abertos.pico = Math.max(abertos.pico, ++abertos.agora); try { const r = await resposta(u.pathname, q, signal, pedidos.length); return { ok: !r.status, status: r.status || 200, json: async () => r.corpo ?? r }; } finally { abertos.agora--; } } });
  return { Cenas, c: Cenas.criar({ demo, comando: './f visualizar', cameras: ['lateral'] }), pedidos, soltos, abertos, window };
}
const quer = (id, mais) => ({ id, clipe: 'Run', vista: 'lateral', rapido: false, vale: () => true, ...mais });
const padrao = (r, q) => r === '/api/cena' ? cena(q.id, q.clipe) : r === '/api/previa' ? previa(q.id, q.clipe) : r === '/api/modelo' ? malha(q.id, q.clipe) : r === '/api/detalhe' ? { metricas: [{ id: 'extra', valores: [1, 1] }] } : { clipes: [{ nome: 'Run', acao: 'corrida' }] };

async function cenas() {
  // Pedido: fila cheia espera e tenta de novo, erro do servidor passa inteiro, rede fora diz o comando.
  let n = 0, t = rede(() => ++n < 3 ? { status: 503, corpo: { erro: 'fila cheia' } } : { ok: 1 }); assert.deepEqual(await t.c.pedir('/api/x'), { ok: 1 }); assert.equal(n, 3);
  t = rede(() => ({ status: 503, corpo: { erro: 'pouca memória' } })); await assert.rejects(t.c.pedir('/api/x'), /^Error: pouca memória$/); assert.equal(t.pedidos.length, 1, '503 que não é fila não insiste');
  n = 0; t = rede(() => (n++, { status: 504, corpo: {} })); await assert.rejects(t.c.pedir('/api/x'), /erro 504/); assert.equal(n, 6); t = rede(() => { throw new Error('caiu'); }); await assert.rejects(t.c.pedir('/api/x'), /Sem resposta do visor\. Confira se \.\/f visualizar/);
  const aborta = new DOMException('', 'AbortError'); t = rede(() => { throw aborta; }); await assert.rejects(t.c.pedir('/api/x'), x => x === aborta);
  // Clipes: um pedido por skin; falha não fica guardada.
  n = 0; t = rede((r, q) => n++ ? padrao(r, q) : { status: 500, corpo: { erro: 'não leu' } }); await assert.rejects(t.c.clipes('a/0'), /não leu/); const [x, y] = await Promise.all([t.c.clipes('a/0'), t.c.clipes('a/0')]); assert.ok(x === y && n === 2); t.c.renovar('a/0'); await t.c.clipes('a/0'); assert.equal(n, 3);
  // Cena completa: duas por vez, cache, e quem perde a vez não chega a pedir.
  t = rede(async (r, q) => { await calma(); return padrao(r, q); }); const todas = await Promise.all(['a', 'b', 'c', 'd'].map(i => t.c.obter(quer(i)))); assert.equal(t.abertos.pico, 2); assert.ok(todas.every(r => r.cena.imagens.length === 2 && r.obj === null)); assert.equal((await t.c.obter(quer('a'))).cena, todas[0].cena); assert.equal(t.pedidos.length, 4); await assert.rejects(t.c.obter(quer('e', { vale: () => false })), { name: 'AbortError' }); assert.equal(t.pedidos.length, 4); t.c.esquecer('a'); await t.c.obter(quer('a')); assert.equal(t.pedidos.length, 5);
  // Caminho rápido: prévia e malha, sem a cena. A malha preparada para quem perdeu a vez é solta.
  t = rede(padrao); let r = await t.c.obter(quer('a', { rapido: true })); assert.ok(r.cena.previa && r.obj && !t.pedidos.some(p => /cena/.test(p))); let vale = true; t.window.ModeloWasm.preparar = async d => { vale = false; return { desenhar: () => ({}), liberar: () => t.soltos.push(d.id) }; }; assert.equal(await t.c.obter(quer('b', { rapido: true, vale: () => vale })), null); assert.deepEqual(t.soltos, ['b']);
  // Prévia de outra cena, malha errada ou motor que falha: cai na cena completa.
  for (const ruim of [(p, q) => p === '/api/previa' ? previa('outra', q.clipe) : padrao(p, q), (p, q) => p === '/api/modelo' ? { ...malha(q.id, q.clipe), quadros: [0] } : padrao(p, q), (p, q) => p === '/api/previa' ? previa(q.id, q.clipe, { caixa: null }) : padrao(p, q)]) { const o = await rede(ruim).c.obter(quer('a', { rapido: true })); assert.ok(!o.cena.previa && !o.obj); }
  // Completar soma no mesmo objeto e guarda o enquadramento; cena diferente não se mistura.
  t = rede(padrao); r = await t.c.obter(quer('a', { rapido: true })); const f = await t.c.completa(r.cena, () => true), K = r.cena.caixa; assert.equal(t.c.somarCompleta(r.cena, f), true); assert.ok(!r.cena.previa && r.cena.imagens.length === 2 && r.cena.metricas.has('tronco') && r.cena.caixa === K); await assert.rejects(t.c.completa(r.cena, () => false), { name: 'AbortError' });
  t = rede((p, q) => p === '/api/cena' ? cena(q.id, q.clipe, { quadros: [0, 1], total: 3, metricas: [] }) : padrao(p, q)); r = await t.c.obter(quer('a', { rapido: true })); const g = await t.c.completa(r.cena, () => true); assert.equal(t.c.somarCompleta(r.cena, g), false); assert.ok(r.cena.previa && !r.cena.imagens.length); t.c.substituir(r.cena, g); assert.equal((await t.c.obter(quer('a'))).cena, g, 'a completa toma o lugar guardado');
  // Detalhe: guardado por clipe.
  t = rede(padrao); r = await t.c.obter(quer('a')); assert.equal(t.c.detalheGuardado('a', 'Run'), undefined); const d = await t.c.detalhe(r.cena, () => true); assert.equal(await t.c.detalhe(r.cena, () => false), d); assert.equal(t.c.detalheGuardado('a', 'Run'), d); t.Cenas.somarExtras(r.cena, d, 'a'); assert.ok(r.cena.metricas.has('extra') && r.cena.extras === true);
  // Página exportada: nada vai à rede, e o que não veio é dito.
  const demo = { '/api/cena?id=a&clipe=Run&vista=lateral': cena('a', 'Run'), '/api/clipes?id=a': { clipes: [{ nome: 'Run' }, { nome: 'Idle' }] }, '/api/detalhe?id=a&clipe=Run': { erro: 'sem medidas' } }; t = rede(padrao, demo); assert.deepEqual((await t.c.clipes('a')).map(c => c.nome), ['Run']); r = await t.c.obter(quer('a')); assert.equal(r.cena.total, 2); await assert.rejects(t.c.detalhe(r.cena, () => true), /sem medidas/); await assert.rejects(t.c.obter(quer('b')), /não veio nesta página/); assert.equal(t.pedidos.length, 0); assert.equal(t.c.trouxeMalha(r.cena), false);
}
function metricas() {
  const fora = [], pincel = lista => new Proxy({}, { get: (o, k) => k in o ? o[k] : k === 'measureText' ? t => ({ width: String(t).length * 6 }) : (...a) => { lista.push([k, ...a]); }, set: (o, k, v) => (o[k] = v, true) });
  const { Relogio } = abre('relogio.js', { requestAnimationFrame: () => 1, console: calado }), { Metricas: M } = abre('metricas.js', { devicePixelRatio: 1, document: { createElement: () => ({ ops: fora, g: pincel(fora) }) } });
  // Texto dos valores.
  const med = (id, unidade, valores, mais) => { const V = valores.filter(v => v != null); return { id, nome: id, unidade, valores, n: V.length, min: Math.min(...V), max: Math.max(...V), lado: '', ...mais }; };
  assert.equal(M.numero(-0.001, 1), '0,0'); assert.equal(M.numero(2, 0, true), '+2'); assert.equal(M.numero(-2.5, 1), '−2,5'); const g1 = med('t', '°', [1, null, -12.34, 5]), g2 = med('t', '°', [2, 3, 4]); assert.equal(M.valor(g1, 2), '−12,3°'); assert.equal(M.valor(g1, 1), null); assert.equal(M.valor(med('s', '0/1', [1, 0]), 1), 'não'); assert.equal(M.valor(med('v', 'm/s', [0, 2]), 1), '2,00 m/s');
  assert.equal(M.delta(g1, 0, g2, 1), '−2,0°'); assert.equal(M.delta(g1, 1, g2, 1), null); assert.equal(M.delta(g1, 0, med('t', 'm', [1]), 0), null, 'unidade diferente não se subtrai');
  // Séries: o ativo manda na unidade, e a cena que falta não atrapalha.
  const cena = (total, L) => ({ total, fps: 8, quadros: Array.from({ length: total }, (_, q) => q), eventos: [], metricas: new Map(L.map(m => [m.id, m])) }), lado = (letra, c) => ({ p: { letra }, c, letra, cor: '#' + letra }), A = lado('A', cena(4, [g1])), B = lado('B', cena(3, [g2])), C = lado('C', cena(1, [med('t', 'm', [1])])), D = lado('D', null), lados = [A, B, C, D];
  const S = M.series({ lados, at: B }, 't'); assert.deepEqual(S.r.map(s => s.letra), ['A', 'B']); assert.equal(S.fora, true); assert.ok(S.a < -12.34 && S.b > 5 && S.r[0].p === A.p); assert.equal(M.series({ lados, at: C }, 't').r.length, 1); assert.equal(M.series({ lados, at: A }, 'x'), null);
  // Desenho: a chapa é pintada uma vez, a pose repetida não pinta nada, e a lacuna fica sem bola.
  const ajustes = { modo: 'fase', vel: 1, repetir: true, apoio: '', camadas: { eventos: true } }, relogio = Relogio.criar({ ajustes, parado: false, ativa: () => A.c, prontas: () => [A.c, B.c], montar() {}, medir() {}, desenhar() {}, aoTocar() {} }), dentro = [];
  const x = M.criar({ ajustes, relogio, cores: { meio: 'm', txt: 't', linha: 'l', ambar: 'a', ciano: 'c', fraco: 'f' }, fonte: 'x', ajustar: t => t.g, letra: (g, t) => g.fillText(String(t)), semValor: () => 'sem dado' }), tela = { g: pincel(dentro) }, vista = () => ({ lados: lados.map(l => ({ ...l })), get at() { return this.lados[0]; }, get ref() { return this.lados[1]; }, letra: 'A' }), onde = { w: 600, H: 80, G: 200, L: 340, alt: 80, rola: 0, chaves: ['t'] };
  const pinta = () => { dentro.length = fora.length = 0; x.curvas(tela, vista(), onde); return { bolas: dentro.filter(o => o[0] === 'arc').length / 2, textos: dentro.filter(o => o[0] === 'fillText').map(o => o[1]), chapa: fora.length }; };
  let r = pinta(); assert.ok(r.chapa > 0 && r.bolas === 2); assert.deepEqual(r.textos, ['A  1,0°', 'B  2,0°', 'Diferença −1,0°']); assert.equal(pinta().textos.length, 0, 'mesma pose, nada a pintar'); relogio.pos = 1 / 4; r = pinta(); assert.equal(r.chapa, 0, 'a chapa fica'); assert.equal(r.bolas, 1, 'lacuna não ganha bola'); assert.ok(r.textos[0] === 'A  sem dado' && r.textos[2] === 'Há personagem com outra unidade'); ajustes.modo = 'ms'; assert.ok(pinta().chapa > 0, 'mudou a régua, refaz'); ajustes.modo = 'fase';
  dentro.length = 0; x.curvas(tela, vista(), { ...onde, chaves: [] }); assert.match(dentro.find(o => o[0] === 'fillText')[1], /Nenhuma métrica escolhida/); x.regua({ g: pincel(dentro) }, { lados: [], at: undefined, ref: null, letra: 'A' }, { w: 600, H: 54, G: 200, L: 340 }); assert.equal(x.fase(tela, vista(), { w: 300, H: 200, fx: 't', fy: 'x' }), null, 'sem uma das métricas não há diagrama'); relogio.pos = 0; assert.equal(x.fase(tela, vista(), { w: 300, H: 200, fx: 't', fy: 't' }), 't 1,0°, t 1,0°'); relogio.pos = 1 / 4; assert.equal(x.fase(tela, vista(), { w: 300, H: 200, fx: 't', fy: 't' }), '');
}
relogio(); metricas(); cenas().then(() => assert.deepEqual(vistos.filter(x => !ESPERADOS.test(x)), [])).then(() => console.log('Módulos OK · relógio, quadro único, pausa, volta, valores, séries, curvas, fase, pedidos, filas, cache, vez perdida, prévia, completar, offline'), x => { console.error(x); process.exitCode = 1; });
