// Motor 3D do Visor no Node, sem navegador: modelo.js e modelo.wasm de verdade, com canvas e fetch de mentira.
// Uso: node testes/visor_wasm.cjs [modelo.json cena.json]. Com os dois arquivos, compara cada quadro com a imagem da cena, se ela vier em PNG.
'use strict';
const fs = require('fs'), path = require('path'), zlib = require('zlib');
const WEB = path.join(__dirname, '..', 'forja', 'visor_web'); let falhas = 0, telas = 0;
function confere(ok, texto, porque) { console.log(ok ? 'ok    ' : 'FALHOU', texto, ok ? '' : porque ?? ''); if (!ok) falhas++; }

globalThis.ImageData = class { constructor(data, width, height) { if (data.length !== width * height * 4) throw new Error('ImageData'); Object.assign(this, { data, width, height }); } };
globalThis.document = { createElement: () => { telas++; let l = 0, h = 0; const limpa = c => { c.px = new Uint8Array(l * h * 4); }; return { get width() { return l; }, set width(v) { l = v; limpa(this); }, get height() { return h; }, set height(v) { h = v; limpa(this); }, getContext() { return { putImageData: (im, _x, _y, a = 0, b = 0, w = im.width, h = im.height) => { this.px = this.px.slice(); for (let y = b; y < b + h; y++) this.px.set(im.data.subarray((y * im.width + a) * 4, (y * im.width + a + w) * 4), (y * im.width + a) * 4); } }; } }; } };
let resposta = () => ({ ok: true, status: 200, arrayBuffer: async () => { const b = fs.readFileSync(path.join(WEB, 'modelo.wasm')); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); } }), pedidos = [];
globalThis.fetch = async u => { pedidos.push(u); return resposta(); };
new Function(fs.readFileSync(path.join(WEB, 'modelo.js'), 'utf8'))();
const { preparar } = globalThis.ModeloWasm;

/* ---------------------------------------------------------------- dados inventados */
const b64 = (T, L) => Buffer.from(new T(L.flat(9)).buffer).toString('base64');
const CRC = Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ n >>> 1 : n >>> 1; return n >>> 0; });
function pedaco(t, d) { const b = Buffer.concat([Buffer.from(t), d]), n = Buffer.alloc(4), c = Buffer.alloc(4); let x = ~0; for (const v of b) x = CRC[(x ^ v) & 255] ^ x >>> 8; n.writeUInt32BE(d.length); c.writeUInt32BE(~x >>> 0); return Buffer.concat([n, b, c]); }
/* PNG com um filtro diferente por linha, para exercitar os cinco. */
function png(larg, alt, cor, canais = 4, primeiro = 0, cru0 = false) {
  const L = [], n = larg * canais; let ant = Buffer.alloc(n);
  for (let y = 0; y < alt; y++) {
    const cru = Buffer.from(Array.from({ length: larg }, (_, x) => cor(x, y).slice(0, canais)).flat()), f = cru0 ? 0 : (y + primeiro) % 5, s = Buffer.alloc(n + 1); s[0] = f;
    for (let x = 0; x < n; x++) { const a = x < canais ? 0 : cru[x - canais], b = ant[x], c = x < canais ? 0 : ant[x - canais], e = a + b - c, [pa, pb, pc] = [a, b, c].map(v => Math.abs(e - v)); s[x + 1] = cru[x] - [0, a, b, (a + b) >> 1, pa <= pb && pa <= pc ? a : pb <= pc ? b : c][f]; }
    L.push(s); ant = cru;
  }
  const h = Buffer.alloc(13); h.writeUInt32BE(larg); h.writeUInt32BE(alt, 4); h[8] = 8; h[9] = canais === 4 ? 6 : 2;
  return 'data:image/png;base64,' + Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), pedaco('IHDR', h), pedaco('IDAT', zlib.deflateSync(Buffer.concat(L))), pedaco('IEND', Buffer.alloc(0))]).toString('base64');
}
const lisa = (...c) => png(8, 8, () => c), I = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0], VERMELHO = [255, 0, 0, 255], VERDE = [0, 255, 0, 255];
/* Câmera de frente (-Y): x para a direita, z para cima; um metro é a imagem inteira. */
const FRENTE = [[1, 0, 0, 0], [0, 0, -1, 1]];
/* Quadrado de lado `l` no plano y, com o canto em (x, z), de frente para -Y. */
const quadrado = (x, z, l, y = 0) => [[x, y, z], [x + l, y, z], [x + l, y, z + l], [x, y, z + l]], UV = [[0, 1], [1, 1], [1, 0], [0, 0]], FACES = b => [b, b + 1, b + 2, b, b + 2, b + 3];
function monta({ P, uv, grupos, texturas = [lisa(...VERMELHO)], ossos = 1, matrizes = [[I]], indices, pesos, visibilidade, matriz = FRENTE, desloca, extra }) {
  const n = P.length, nq = matrizes.length, quadros = matrizes.map((_, i) => i * 2);
  const d = { versao: 1, id: 'x/0', clipe: 'Run', folha: 'Run', total: nq * 2, quadros, vertices: n, ossos, posicoes: b64(Float32Array, P), uv: b64(Float32Array, uv || P.map((_, i) => UV[i % 4])), indices: b64(Uint16Array, indices || P.map(() => [0, 0, 0, 0])), pesos: b64(Float32Array, pesos || P.map(() => [1, 0, 0, 0])),
    matrizes: b64(Float32Array, matrizes), texturas, grupos: grupos.map(g => ({ ...g, faces: b64(Uint32Array, g.faces) })), visibilidade: visibilidade || matrizes.map(() => grupos.map((_, k) => k)), avisos: [], ...extra };
  return [d, { quadros, projecao: { matriz, desloca: desloca || matrizes.map(() => [0, 0]) } }];
}
const PX = 200, em = (t, u, v) => { const o = (Math.floor(v * PX) * PX + Math.floor(u * PX)) * 4; return [...t.px.subarray(o, o + 4)]; }, area = t => { let n = 0; for (let i = 3; i < t.px.length; i += 4) n += t.px[i]; return n / 255 / PX / PX; };
const perto = (a, b, f = 2) => a.length === b.length && a.every((x, i) => Math.abs(x - b[i]) <= f), igual = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const recusa = async (f, r) => { try { await f(); return 'não recusou'; } catch (e) { return r.test(e.message) ? '' : e.message; } };
const giro = (a, t = [0, 0, 0], e = [1, 1, 1]) => { const c = Math.cos(a), s = Math.sin(a); return [c * e[0], 0, s * e[2], t[0], 0, e[1], 0, t[1], -s * e[0], 0, c * e[2], t[2]]; };

async function inventado() {
  /* cobertura, lugar e fundo */
  let [d, c] = monta({ P: quadrado(.25, .5, .25), grupos: [{ textura: 0, faces: FACES(0) }] }), m = await preparar(d, c), t = m.desenhar(0, PX, 'textura');
  confere(t.width === PX && Math.abs(area(t) - .0625) < 1e-6 && igual(em(t, .3, .3), VERMELHO) && igual(em(t, .3, .6), [0, 0, 0, 0]) && igual(em(t, .2, .3), [0, 0, 0, 0]), 'quadrado no lugar exato e fundo transparente', [area(t), em(t, .3, .3)]);
  const antes = t.px; confere(m.desenhar(0, PX, 'textura') === t && t.px === antes, 'o mesmo quadro não é redesenhado'); m.desenhar(0, 300, 'textura'); m.desenhar(0, PX, 'textura'); confere(Buffer.compare(t.px, antes) === 0 && telas === 1, 'trocar de tamanho e voltar dá os mesmos pixels, no mesmo canvas');

  /* profundidade: a câmera está em -Y. As duas ordens de face dão o mesmo resultado */
  for (const ordem of [[0, 1], [1, 0]]) {
    [d, c] = monta({ P: [...quadrado(.2, .2, .4, 0), ...quadrado(.4, .4, .4, -.3)], texturas: [lisa(...VERMELHO), lisa(...VERDE)], grupos: ordem.map(k => ({ textura: k, faces: FACES(4 * k) })) }); m = await preparar(d, c); t = m.desenhar(0, PX, 'textura');
    confere(igual(em(t, .5, .5), VERDE) && igual(em(t, .3, .7), VERMELHO), `quem está mais perto da câmera (-Y) cobre, na ordem ${ordem}`, em(t, .5, .5));
  }
  [d, c] = monta({ P: quadrado(.2, .2, .4), grupos: [{ textura: 0, faces: [0, 2, 1, 0, 3, 2] }] }); confere(area((await preparar(d, c)).desenhar(0, PX, 'textura')) === 0, 'face de costas não aparece');
  /* de cima: direita +X, baixo -Y, câmera em +Z */
  [d, c] = monta({ P: [[.2, -.6, 0], [.6, -.6, 0], [.6, -.2, 0], [.2, -.2, 0], [.2, -.6, .5], [.6, -.6, .5], [.6, -.2, .5], [.2, -.2, .5]], texturas: [lisa(...VERMELHO), lisa(...VERDE)], grupos: [{ textura: 1, faces: FACES(4) }, { textura: 0, faces: FACES(0) }], matriz: [[1, 0, 0, 0], [0, -1, 0, 0]] });
  t = (await preparar(d, c)).desenhar(0, PX, 'textura'); confere(igual(em(t, .4, .4), VERDE), 'de cima, a peça mais alta cobre', em(t, .4, .4));

  /* recorte, repetição, bilinear, grupo sem textura e PNG */
  const furada = png(8, 8, x => x < 4 ? [0, 0, 255, 255] : [0, 0, 255, 0]);
  [d, c] = monta({ P: [...quadrado(.2, .2, .4, 0), ...quadrado(.2, .2, .4, -.3)], texturas: [lisa(...VERMELHO), furada], grupos: [{ textura: 1, faces: FACES(4) }, { textura: 0, faces: FACES(0) }] }); m = await preparar(d, c); t = m.desenhar(0, PX, 'textura');
  confere(igual(em(t, .3, .6), [0, 0, 255, 255]) && igual(em(t, .5, .6), VERMELHO), 'alfa cortado deixa ver o que está atrás', [em(t, .3, .6), em(t, .5, .6)]);
  const rampa = png(16, 16, (x, y) => [x * 16, y * 16, 0, 255]), quatro = [[0, 1.5], [2, 1.5], [2, -.5], [0, -.5]];
  [d, c] = monta({ P: quadrado(.2, .2, .4), uv: quatro, texturas: [rampa], grupos: [{ textura: 0, faces: FACES(0) }] }); t = (await preparar(d, c)).desenhar(0, PX, 'textura');
  const espera = (u, v) => [u, v].map(k => { const x = (((k % 1) + 1) % 1) * 16 - .5, i = Math.floor(x), f = x - i; return ((i + 16) % 16) * 16 * (1 - f) + ((i + 1) % 16) * 16 * f; });
  let pior = 0; for (const [u, v] of [[.253, .453], [.31, .53], [.45, .7], [.55, .77], [.41, .61]]) { const x = (Math.floor(u * PX) + .5) / PX, y = (Math.floor(v * PX) + .5) / PX, e = espera((x - .2) * 5, -.5 + (y - .4) * 5), g = em(t, u, v); pior = Math.max(pior, Math.abs(e[0] - g[0]), Math.abs(e[1] - g[1])); }
  confere(pior <= 9, 'UV repete fora de 0 a 1, negativa inclusive, com bilinear', pior);
  const rgb = png(9, 7, (x, y) => [x * 20, y * 30, 200, 255], 3); [d, c] = monta({ P: quadrado(.1, .1, .8), texturas: [rgb], grupos: [{ textura: 0, faces: FACES(0) }] }); t = (await preparar(d, c)).desenhar(0, PX, 'textura'); confere(perto(em(t, .5, .5), [80, 90, 200, 255], 3), 'PNG RGB e os cinco filtros de linha', em(t, .5, .5));
  for (const canais of [3, 4]) { let difere = 0; for (let f = 0; f < 5; f++) { const cor = (x, y) => [(x * 37 + y * 91) & 255, (x * y * 13) & 255, (x * 5 + 200 - y) & 255, 100 + (x * 9 + y * 3) % 156], leva = async fonte => { const [d, c] = monta({ P: quadrado(0, 0, 1), texturas: [fonte], grupos: [{ textura: 0, faces: FACES(0) }] }); return Buffer.from((await preparar(d, c)).desenhar(0, 256, 'textura').px); }; if (Buffer.compare(await leva(png(16, 16, cor, canais, f)), await leva(png(16, 16, cor, canais, 0, true)))) difere++; } confere(!difere, `PNG de ${canais} canais dá os mesmos pixels com qualquer filtro, primeira linha inclusive`, difere); }
  [d, c] = monta({ P: [...quadrado(.2, .2, .4, 0), ...quadrado(.2, .2, .4, -.3)], grupos: [{ textura: 0, faces: FACES(0) }, { textura: null, faces: FACES(4) }] }); m = await preparar(d, c); confere(igual(em(m.desenhar(0, PX, 'textura'), .3, .7), VERMELHO), 'peça sem textura não tapa nem pinta');

  /* skinning, visibilidade, deslocamento da câmera e peça mandada para longe */
  const T = (x, z, y = 0) => [1, 0, 0, x, 0, 1, 0, y, 0, 0, 1, z];
  [d, c] = monta({ P: quadrado(.2, .2, .2), ossos: 3, matrizes: [[I, I, I], [T(.1, 0), T(.3, .2), I]], indices: [0, 1, 2, 3].map(() => [0, 1, 0, 0]), pesos: [0, 1, 2, 3].map(() => [.5, .5, 0, 0]), desloca: [[0, 0], [.1, -.05]], grupos: [{ textura: 0, faces: FACES(0) }] }); m = await preparar(d, c); t = m.desenhar(1, PX, 'textura');
  { const [so] = [await preparar(d, { quadros: [d.quadros[1]], projecao: { ...c.projecao, desloca: [c.projecao.desloca[1]] } })]; confere(Buffer.compare(so.desenhar(0, PX, 'textura').px, m.desenhar(1, PX, 'textura').px) === 0, 'cena com parte dos quadros: cada um com a pose dele'); t = m.desenhar(1, PX, 'textura'); }
  { const so = await preparar(d, c), todo = so.desenhar(1, 800, 'textura').px, J = so.desenhar(1, 200, 'textura', 0, false, [.5, .5, .25]).px; let igual_ = true; for (let y = 0; y < 200; y++) for (let x = 0; x < 200; x++) for (let k = 0; k < 4; k++) if (J[(y * 200 + x) * 4 + k] !== todo[((y + 400) * 800 + x + 400) * 4 + k]) igual_ = false; confere(igual_, 'a janela visível sai com a nitidez da imagem inteira, no mesmo lugar'); }
  { const so = await preparar(d, c), pontos = [[.503, .55], [.62, .52], [.69, .64], [.3, .3]], le = () => pontos.map(p => so.inspecionar(...p)); so.desenhar(1, PX, 'calor'); const todo = le(); so.desenhar(1, PX, 'calor', 0, false, [.45, .45, .3]); confere(todo.slice(0, 3).every(Boolean) && igual(le(), todo), 'com zoom, a face sob o ponteiro é a mesma', [todo, le()]); }
  { const repouso = [[.3, 0, .3], [.1, 0, .1], [0, 0, 0]], so = await preparar({ ...d, nomes: ['Bacia', 'Mao', 'Pe'], repouso: b64(Float32Array, repouso) }, c), lado = [[0, 1, 0, .2], [0, 0, -1, .7]], dl = [[0, 0], [.05, 0]];
    const outra = await preparar(d, { ...c, projecao: { matriz: lado, desloca: dl } }), certo = outra.desenhar(1, PX, 'malha').px.slice(); so.desenhar(1, PX, 'malha'); so.mirar(lado, dl); confere(Buffer.compare(so.desenhar(1, PX, 'malha').px, certo) === 0, 'girar é o mesmo que abrir a cena naquela câmera');
    const P = so.caminho('Bacia'), M = [.1, 0, 0].map((x, k) => repouso[0][k] + x); confere(perto([...P.slice(0, 3)], repouso[0], 1e-6) && perto([...P.slice(3, 6)], M, 1e-6) && so.caminho('Bacia') === P && so.caminho('Nada') === null && m.caminho('Bacia') === null, 'o osso no mundo, quadro a quadro', [...P]); }
  const x0 = .5, y1 = .8 - .1 - .05; confere(Math.abs(area(t) - .04) < 1e-6 && em(t, x0 + .003, y1 - .003)[3] === 255 && em(t, x0 - .003, y1 - .003)[3] === 0 && em(t, x0 + .003, y1 + .003)[3] === 0, 'quatro influências e deslocamento do quadro', area(t));
  [d, c] = monta({ P: [...quadrado(.2, .2, .2), ...quadrado(.6, .2, .2)], matrizes: [[I], [I]], visibilidade: [[0, 1], [1]], grupos: [{ textura: 0, faces: FACES(0) }, { textura: 0, faces: FACES(4) }] }); m = await preparar(d, c); confere(em(m.desenhar(0, PX), .3, .7)[3] === 255 && em(m.desenhar(1, PX), .3, .7)[3] === 0 && em(m.desenhar(1, PX), .7, .7)[3] === 255, 'peça escondida some só no quadro dela');
  const osso = P => P.map((_, i) => [i < 8 ? 0 : 1, 0, 0, 0]), longe = [...quadrado(.2, .2, .2), ...quadrado(.5, .2, .2), ...quadrado(.4, .6, .2)];
  for (const [nome, foi] of [['para baixo', T(0, -5e4)], ['na direção da câmera', T(0, 0, -5e4)]]) { [d, c] = monta({ P: longe, ossos: 2, matrizes: [[I, I], [I, foi]], indices: osso(longe), grupos: [{ textura: 0, faces: [...FACES(0), ...FACES(4), ...FACES(8), 0, 1, 10] }] }); m = await preparar(d, c); confere(Math.abs(area(m.desenhar(1, PX)) - .08) < 1e-6, `peça mandada 50 km ${nome} sai sem deixar risco`, area(m.desenhar(1, PX))); }

  { const [d, c] = monta({ P: quadrado(.1, .1, .2), matrizes: [[I], [T(.6, .6)], [I]], visibilidade: [[0], [0], []], grupos: [{ textura: 0, faces: FACES(0) }] }), um = await preparar(d, c); let sujo = 0; for (const [i, px, modo, f, toca] of [[0, 200, 'textura', 0, false], [1, 200, 'textura', 0, true], [0, 200, 'grade', .5, true], [2, 200, 'textura', 0, false], [1, 320, 'calor', 0, false], [0, 200, 'malha', 0, true], [2, 200, 'grade', 0, true], [0, 200, 'textura', 0, false]]) { const a = Buffer.from(um.desenhar(i, px, modo, f, toca).px), b = Buffer.from((await preparar(d, c)).desenhar(i, px, modo, f, toca).px); if (Buffer.compare(a, b)) sujo++; } confere(!sujo, 'figura que anda, some ou muda de tamanho não deixa rastro no canvas', sujo); }

  /* malha e grade */
  [d, c] = monta({ P: quadrado(.1, .1, .8), grupos: [{ textura: 0, faces: FACES(0) }] }); m = await preparar(d, c); t = m.desenhar(0, PX, 'malha');
  const claro = (u, v) => [-1, 0, 1].some(i => [-1, 0, 1].some(j => em(t, u + i / PX, v + j / PX)[1] > 120)); confere(claro(.5, .5) && claro(.101, .3) && !claro(.3, .4) && !claro(.7, .6), 'malha mostra as arestas, diagonal inclusive', [em(t, .5, .5), em(t, .3, .4)]);
  [d, c] = monta({ P: [...quadrado(.1, .1, .8, 0), ...quadrado(.35, .3, .5, -.3)], grupos: [{ textura: 0, faces: [...FACES(0), ...FACES(4)] }] }); m = await preparar(d, c); t = m.desenhar(0, PX, 'malha'); confere(!claro(.6, .4) && claro(.6, .45) && claro(.2, .8), 'aresta de trás não atravessa a frente', em(t, .6, .4));

  /* calor: escalas conhecidas, com giro e translação por cima */
  const AZUL = [25, 60, 200, 255], CLARO = [240, 240, 235, 255], QUENTE = [200, 25, 20, 255];
  const prova = async (mat, P = quadrado(-.1, -.1, .2)) => { const [d, c] = monta({ P, matrizes: [[mat]], grupos: [{ textura: 0, faces: FACES(0) }], matriz: [[1, 0, 0, .5], [0, 0, -1, .5]] }); const m = await preparar(d, c), t = m.desenhar(0, PX, 'calor'); return [em(t, .5025, .4875), m.inspecionar(.5025, .4875)]; };
  const casos = [['só giro e translação', giro(1.1, [.03, 2, -.02]), CLARO, 1, 1], ['estica 25% com giro', giro(.7, [0, 0, 0], [1.25, 1, 1]), QUENTE, 1.25, 1], ['satura acima', giro(.4, [0, 0, 0], [1, 1, 1.9]), QUENTE, 1.9, 1], ['comprime 25%', giro(-.6, [0, 0, 0], [1, 1, .75]), AZUL, 1, .75], ['meia rampa', giro(0, [0, 0, 0], [1.125, 1, 1]), [245, 165, 90, 255], 1.125, 1],
    ['maior desvio com sinal: comprime mais do que estica', giro(.3, [0, 0, 0], [1.1, 1, .7]), AZUL, 1.1, .7], ['empate vence a extensão', giro(0, [0, 0, 0], [1.25, 1, .75]), QUENTE, 1.25, .75]];
  for (const [nome, mat, cor, s1, s2] of casos) { const [v, f] = await prova(mat); confere(perto(v, cor, 3) && f && Math.abs(f.s1 - s1) < 1e-5 && Math.abs(f.s2 - s2) < 1e-5, 'calor: ' + nome, JSON.stringify([v, f])); }
  { const a = .5, [v, f] = await prova([1, 0, a, 0, 0, 1, 0, 0, 0, 0, 1, 0]), s = Math.sqrt(1 + a * a / 4) + a / 2; confere(Math.abs(f.s1 - s) < 1e-5 && Math.abs(f.s2 - 1 / s) < 1e-5 && perto(v, QUENTE), 'calor: cisalhamento dá s1 e s2 da conta exata', JSON.stringify(f)); }

  /* o repouso degenerado só ganha área na pose */
  const linha = [[.2, 0, .2], [.4, 0, .2], [.6, 0, .2], [.2, 0, .6]]; [d, c] = monta({ P: linha, ossos: 2, matrizes: [[I, T(0, .5)]], indices: [[0, 0, 0, 0], [0, 0, 0, 0], [1, 0, 0, 0], [0, 0, 0, 0]], grupos: [{ textura: 0, faces: [0, 1, 2] }] }); m = await preparar(d, c); t = m.desenhar(0, PX, 'calor');
  confere(igual(em(t, .4, .7), [120, 120, 120, 255]) && igual(m.inspecionar(.4, .7), { grupo: 0, triangulo: 0, s1: null, s2: null }), 'degenerado no repouso fica cinza e sem escala', JSON.stringify([em(t, .4, .7), m.inspecionar(.4, .7)]));

  /* inspecionar */
  [d, c] = monta({ P: [...quadrado(.2, .2, .4, 0), ...quadrado(.2, .2, .4, -.3)], matrizes: [[I], [I]], texturas: [lisa(...VERMELHO), furada], visibilidade: [[0, 1], [1]], grupos: [{ textura: 1, faces: FACES(4) }, { textura: 0, faces: FACES(0) }] }); m = await preparar(d, c);
  confere(m.inspecionar(.3, .7) === null, 'inspecionar antes de qualquer calor é null'); m.desenhar(0, PX, 'calor'); const p = (u, v) => { const f = m.inspecionar(u, v); return f && [f.grupo, f.triangulo]; };
  confere(igual(p(.3, .75), [0, 0]) && igual(p(.25, .5), [0, 1]) && igual(p(.55, .7), [1, 0]) && p(.1, .1) === null && p(.99999, .5) === null && p(1, 1) === null && p(-1, 0) === null && p(NaN, 0) === null, 'inspecionar respeita profundidade, transparência e vazio', JSON.stringify([p(.3, .75), p(.25, .5), p(.55, .7), p(.1, .1)]));
  t = m.desenhar(1, 300, 'textura'); confere(igual(p(.3, .75), [0, 0]) && t === m.desenhar(1, 300, 'textura') && igual(em(m.desenhar(1, PX, 'textura'), .3, .7), VERMELHO), 'inspecionar vale o último calor e não estraga o desenho seguinte');
  t = m.desenhar(0, PX, 'calor'); let erra = 0; for (let y = 0; y < PX; y += 3) for (let x = 0; x < PX; x += 3) if ((m.inspecionar((x + .5) / PX, (y + .5) / PX) !== null) !== (t.px[(y * PX + x) * 4 + 3] > 0)) erra++; confere(!erra, 'inspecionar e o desenho concordam sobre onde há figura', erra);

  /* recusas */
  const base = extra => { const [d, c] = monta({ P: quadrado(.2, .2, .4), grupos: [{ textura: 0, faces: FACES(0) }] }); return [{ ...d, ...extra }, c]; }, ruim = [['versão', { versao: 2 }, /versão/], ['pesos curtos', { pesos: 'AAAA' }, /pesos/], ['posição infinita', { posicoes: b64(Float32Array, [Infinity, ...Array(11).fill(0)]) }, /número inválido/], ['osso inexistente', { indices: b64(Uint16Array, Array(16).fill(1)) }, /osso que não existe/],
    ['vértice inexistente', { grupos: [{ textura: 0, faces: b64(Uint32Array, [0, 1, 4]) }] }, /vértice que não existe/], ['face incompleta', { grupos: [{ textura: 0, faces: b64(Uint32Array, [0, 1]) }] }, /triângulos/], ['textura inexistente', { grupos: [{ textura: 1, faces: b64(Uint32Array, [0, 1, 2]) }] }, /textura que não existe/], ['grupo inexistente', { visibilidade: [[1]] }, /visibilidade/], ['JPEG', { texturas: ['data:image/jpeg;base64,AAAA'] }, /não é PNG/],
    ['PNG cortado', { texturas: [lisa(...VERDE).slice(0, 90)] }, /textura 0/], ['base64 ruim', { uv: '*'.repeat(44) }, /base64|uv/], ['vértices demais', { vertices: 1e9 }, /vértices/], ['sem dados', { matrizes: undefined }, /matrizes/]];
  for (const [nome, extra, r] of ruim) { const x = await recusa(() => preparar(...base(extra)), r); confere(!x, 'recusa ' + nome, x); }
  [d, c] = base({}); let x = await recusa(() => preparar(d, { ...c, quadros: [7] }), /quadros diferentes/); confere(!x, 'recusa cena de outro clipe', x); x = await recusa(() => preparar(d, {}), /projeção/); confere(!x, 'recusa cena sem projeção', x); x = await recusa(() => preparar(null, c), /versão/); confere(!x, 'recusa dados ausentes', x);
  m = await preparar(d, c); for (const [a, r] of [[[1, PX, 'textura'], /quadro/], [[0, 100, 'textura'], /160 a 1536/], [[0, 200.5, 'textura'], /160 a 1536/], [[0, PX, 'raio'], /modo/]]) { x = await recusa(() => m.desenhar(...a), r); confere(!x, 'recusa desenhar ' + a, x); }
  confere(m.desenhar(0, 1536, 'textura').width === 1536, 'tamanho máximo'); m.liberar(); m.liberar(); x = await recusa(() => m.desenhar(0, PX), /liberado/); confere(!x, 'depois de liberar, desenhar lança', x);
  confere(pedidos.length === 1 && pedidos[0] === '/modelo.wasm', 'o wasm é pedido uma vez só', pedidos.length);
}
/* Escalas do osso em x e z, sem giro. */
/* A grade: neutra, com linhas finas, contínua onde a UV é contínua. O quadro ocupa 0,1 a 0,9 da imagem. */
async function grade() {
  const L = 800, no = (t, u, v) => { const o = (Math.floor(v * L) * L + Math.floor(u * L)) * 4; return [...t.subarray(o, o + 4)]; }, pinta = async (o, px = L) => { const [d, c] = monta(o); return Buffer.from((await preparar(d, c)).desenhar(0, px, 'grade').px); };
  const dif = (a, b) => { let m = 0; for (let i = 0; i < a.length; i++) m = Math.max(m, Math.abs(a[i] - b[i])); return m; }, neutro = c => Math.max(...c.slice(0, 3)) - Math.min(...c.slice(0, 3)) <= 1;
  const um = { P: quadrado(.1, .1, .8), grupos: [{ textura: null, faces: FACES(0) }] }, t = await pinta(um), p = (i, n) => .1 + .8 * i / n + 1e-4;
  const casa = (i, j) => no(t, p(i + .5, 32), p(j + .5, 32)); confere(neutro(casa(1, 1)) && neutro(casa(2, 1)) && casa(2, 1)[0] - casa(1, 1)[0] > 50 | casa(1, 1)[0] - casa(2, 1)[0] > 50 && igual(casa(1, 1), casa(2, 2)), 'grade: casas neutras que se alternam', [casa(1, 1), casa(2, 1)]);
  const lu = no(t, p(8, 32), p(9.5, 32)), lv = no(t, p(9.5, 32), p(8, 32)); let cor = 0, n = 0; for (let i = 0; i < t.length; i += 4) if (t[i + 3]) { n++; if (!neutro([...t.subarray(i, i + 3)])) cor++; }
  confere(lu[0] > lu[2] + 60 && lv[2] > lv[0] + 60 && neutro(no(t, p(9.5, 32), p(9.5, 32))) && cor / n < .06, 'grade: linha fina laranja em U constante e azul em V constante', [lu, lv, cor / n]);

  /* textura retangular: casas quadradas em texels, e o mipmap não muda nada */
  const ret = { P: quadrado(.1, .1, .8), texturas: [png(128, 32, () => VERMELHO)], grupos: [{ textura: 0, faces: FACES(0) }] }, r = await pinta(ret), rc = (i, j) => no(r, p(i + .5, 32), p(j + .5, 8)); confere(igual(rc(1, 1), rc(2, 2)) && !igual(rc(1, 1), rc(2, 1)) && !igual(rc(1, 1), rc(1, 2)) && igual(rc(1, 1), no(r, p(1.5, 32), p(1.2, 8))), 'grade: textura 128 x 32 dá 32 x 8 casas');
  const grande = { ...um, texturas: [png(512, 512, () => VERMELHO)], grupos: [{ textura: 0, faces: FACES(0) }] }, g8 = await pinta(grande); let mip = dif(g8, t); const g4 = await pinta(grande, 200), v4 = await pinta(um, 200); mip = Math.max(mip, dif(g4, v4)); confere(mip === 0, 'grade: igual com qualquer mipmap da textura', mip);

  /* a mesma folha em 200 triângulos, com diagonais trocadas, vértices soltos, UV por vários ladrilhos e grupos com e sem recorte */
  const tile = [[-.7, 2.1], [1.9, 2.1], [1.9, -.5], [-.7, -.5]], inteira = await pinta({ P: quadrado(.1, .1, .8), uv: tile, texturas: [lisa(...VERDE)], grupos: [{ textura: 0, faces: FACES(0) }] }), P = [], uv = [], A = [], B = []; let s = 5; const acaso = () => (s = s * 16807 % 2147483647) / 2147483647 - .5;
  const nos = Array.from({ length: 11 }, (_, i) => Array.from({ length: 11 }, (_, j) => [i / 10 + (i % 10 ? acaso() * .07 : 0), j / 10 + (j % 10 ? acaso() * .07 : 0)]));
  for (let i = 0; i < 10; i++) for (let j = 0; j < 10; j++) { const q = [nos[i][j], nos[i + 1][j], nos[i + 1][j + 1], nos[i][j + 1]], T = acaso() > 0 ? [0, 1, 2, 0, 2, 3] : [0, 1, 3, 1, 2, 3]; for (const k of T) { const [x, z] = q[k]; ((i + j) % 2 ? A : B).push(P.length); P.push([.1 + .8 * x, 0, .1 + .8 * z]); uv.push([-.7 + 2.6 * x, 2.1 - 2.6 * z]); } }
  const partida = { P, uv, texturas: [lisa(...VERDE)], grupos: [{ textura: 0, faces: A }, { textura: 0, faces: B, corte: false }] };
  for (const px of [800, 320, 160]) { const [a, b] = [await pinta(partida, px), px === L ? inteira : await pinta({ P: quadrado(.1, .1, .8), uv: tile, texturas: [lisa(...VERDE)], grupos: [{ textura: 0, faces: FACES(0) }] }, px)]; let ruim = 0, k = 0; for (let i = 0; i < a.length; i += 4) { k++; if (Math.max(...[0, 1, 2, 3].map(e => Math.abs(a[i + e] - b[i + e]))) > 3) ruim++; } confere(ruim / k < 5e-4, `grade: UV contínua em 200 triângulos é igual à folha inteira em ${px} px`, `${ruim} de ${k}`); }

  /* costura de verdade continua aparecendo */
  const ilha = await pinta({ P: [...quadrado(.1, .1, .4), ...quadrado(.5, .1, .4)], uv: [[0, .5], [.5, .5], [.5, 0], [0, 0], [.515, .5], [1.015, .5], [1.015, 0], [.515, 0]], grupos: [{ textura: null, faces: [...FACES(0), ...FACES(4)] }] }); let salto = 0; for (let k = 0; k < 40; k++) salto += Math.abs(no(ilha, .497, .52 + k * .009)[0] - no(ilha, .503, .52 + k * .009)[0]) > 20; confere(salto > 15, 'grade: costura entre ilhas não é disfarçada', salto);

  /* luz: dobra leve com os vértices duplicados, e capa de duas faces */
  const dobra = async sep => { const y = .12, V = [[.1, y, .1], [.5, 0, .1], [.5, 0, .9], [.1, y, .9], [.5, 0, .1], [.9, y, .1], [.9, y, .9], [.5, 0, .9]], u = [[0, 1], [.5, 1], [.5, 0], [0, 0], [.5, 1], [1, 1], [1, 0], [.5, 0]].map(([a, b]) => [a * .02 + .005, b * .02 + .005]); return pinta({ P: V.map((v, i) => sep && i > 3 ? [v[0], v[1] + 1e-3, v[2]] : v), uv: u, grupos: [{ textura: null, faces: [...FACES(0), ...FACES(4)] }], matriz: [[.8, -.6, 0, .1], [0, 0, -1, 1]] }); };
  const passo = z => { let m = 0; for (let x = 60; x < 700; x++) { const a = no(z, x / L, .5), b = no(z, (x + 1) / L, .5); if (a[3] === 255 && b[3] === 255) m = Math.max(m, Math.abs(a[0] - b[0])); } return m; };
  confere(passo(await dobra(false)) <= 2 && passo(await dobra(true)) > 8, 'grade: a luz não salta na aresta de uma dobra', [passo(await dobra(false)), passo(await dobra(true))]);
  const capa = await pinta({ ...um, grupos: [{ textura: null, faces: [...FACES(0), 0, 2, 1, 0, 3, 2] }] }), capa2 = await pinta({ P: [...um.P, ...um.P], grupos: [{ textura: null, faces: [...FACES(0), 4, 6, 5, 4, 7, 6] }] }); confere(dif(capa2, t) <= 1 && capa.some(x => x), 'grade: capa de duas faces não apaga a luz', dif(capa2, t));

  /* casa menor que o pixel */
  const mil = await pinta({ ...um, uv: UV.map(([a, b]) => [a * 37.3, b * 37.3]) }, 200); let lo = 255, hi = 0; for (let y = 30; y < 170; y++) for (let x = 30; x < 170; x++) { const v = mil[(y * 200 + x) * 4]; lo = Math.min(lo, v); hi = Math.max(hi, v); } confere(hi - lo <= 14, 'grade: casa menor que o pixel vira cinza, sem cintilar', [lo, hi]);
}
async function mapas() {
  const pinta = async (mat, modo) => { const [d, c] = monta({ P: quadrado(-.1, -.1, .2), matrizes: [[mat]], grupos: [{ textura: 0, faces: FACES(0) }], matriz: [[1, 0, 0, .5], [0, 0, -1, .5]] }), m = await preparar(d, c), t = m.desenhar(0, PX, modo); return [em(t, .5025, .4975), m.inspecionar(.5025, .4975)]; };
  const NEUTRO = [240, 240, 235, 255], AZUL = [25, 60, 200, 255], QUENTE = [200, 25, 20, 255], CINZA = [120, 120, 120, 255], esc = (x, z, a = 0) => giro(a, [0, 0, 0], [x, 1, z]);
  for (const [nome, modo, mat, cor] of [['área preservada com forma mudada é neutra', 'area', esc(1.25, .8, .9), NEUTRO], ['área +25%', 'area', esc(1.25, 1), QUENTE], ['área -25%', 'area', esc(1, .75, .4), AZUL], ['área +12,5%', 'area', esc(1.125, 1), [245, 165, 90, 255]], ['forma: crescer por igual é neutro', 'forma', esc(1.4, 1.4, .3), NEUTRO], ['forma +50%', 'forma', esc(1.5, 1), QUENTE], ['forma: encolher um lado também é positivo', 'forma', esc(1, 1 / 1.25), [245, 165, 90, 255]], ['forma: colapsado é cinza', 'forma', esc(1, 5e-4), CINZA]]) {
    let [v, f] = await pinta(mat, modo); if (modo === 'forma' && cor === CINZA) { const [d, c] = monta({ P: quadrado(-.1, -.1, .2), matrizes: [[mat]], grupos: [{ textura: 0, faces: FACES(0) }], matriz: [[1, 0, 0, .5], [0, 0, -1, .4999]] }), m = await preparar(d, c); let t = m.desenhar(0, 1536, modo).px, k = 3; while (k < t.length && !t[k]) k += 4; v = k < t.length ? [...t.subarray(k - 3, k), 255] : CINZA; f = true; }
    confere(perto(v, cor, 3) && f, 'mapa ' + nome, JSON.stringify([v, f]));
  }
}
/* Um braço que gira em volta de um ombro longe da origem. */
async function subquadro() {
  const P = quadrado(-.1, -.1, .2), gira = (a, x = .5, z = .5) => giro(a, [x, 0, z]), pinta = (m, ...a) => Buffer.from(m.desenhar(...a).px), lado = Buffer.compare;
  let [d, c] = monta({ P, matrizes: [[gira(0)], [gira(Math.PI / 2)], [gira(Math.PI)]], grupos: [{ textura: 0, faces: FACES(0) }] }), m = await preparar(d, c);
  const a0 = pinta(m, 0, PX, 'textura'), a1 = pinta(m, 1, PX, 'textura'), a2 = pinta(m, 2, PX, 'textura');
  confere(!lado(pinta(m, 0, PX, 'textura', 0), a0) && !lado(pinta(m, 0, PX, 'textura', 1), a1) && !lado(pinta(m, 1, PX, 'textura', 1), a2) && !lado(pinta(m, 2, PX, 'textura', .7), a2), 'fração 0 e 1 são os quadros exatos, e o último não tem seguinte');
  let encolhe = 0; for (let k = 1; k < 10; k++) encolhe = Math.max(encolhe, Math.abs(area({ px: pinta(m, 0, PX, 'textura', k / 10) }) - .04)); confere(encolhe < 2e-4, 'num giro de 90° a peça não encolhe entre os quadros', encolhe);
  let torto = 0; for (const f of [.1, .25, .5, .8]) { const [e, k] = monta({ P, matrizes: [[gira(f * Math.PI / 2)]], grupos: [{ textura: 0, faces: FACES(0) }] }), r = pinta(await preparar(e, k), 0, PX, 'textura'), b = pinta(m, 0, PX, 'textura', f); let n = 0; for (let i = 3; i < r.length; i += 4) n += Math.abs(r[i] - b[i]); torto = Math.max(torto, n / 255 / PX / PX); } confere(torto < 1e-3, 'o giro anda pelo arco em velocidade constante', torto);

  /* visibilidade do quadro i, osso que salta e escala zero */
  const T = (x, z) => [1, 0, 0, x, 0, 1, 0, 0, 0, 0, 1, z], dois = [...quadrado(.1, .1, .2), ...quadrado(.1, .4, .2), ...quadrado(.6, .4, .2)], osso = dois.map((_, i) => [i < 8 ? 0 : 1, 0, 0, 0]), G = [{ textura: 0, faces: [...FACES(0), ...FACES(4)] }, { textura: 0, faces: FACES(8) }];
  [d, c] = monta({ P: dois, ossos: 4, indices: osso, matrizes: [[I, I, I, I], [T(.1, 0), T(.1, 0), T(.1, 0), T(.1, 0)]], visibilidade: [[0, 1], [0]], grupos: G }); m = await preparar(d, c); let t = { px: pinta(m, 0, PX, 'textura', .5) };
  confere(em(t, .7, .5)[3] === 255 && em(t, .64, .5)[3] === 0 && em(t, .84, .5)[3] === 255 && Math.abs(area(t) - .12) < 1e-6, 'peça visível em i fica visível até i + 1, no lugar do meio', area(t));
  for (const [nome, foi] of [['para fora', T(0, -5e4)], ['pela tela', T(-9, 0)]]) { [d, c] = monta({ P: dois, ossos: 4, indices: osso, matrizes: [[I, I, I, I], [I, foi, I, I]], grupos: G }); m = await preparar(d, c); confere(!lado(pinta(m, 0, PX, 'textura', .6), pinta(m, 0, PX, 'textura')), 'osso que salta ' + nome + ' espera o quadro seguinte, sem passear'); }
  [d, c] = monta({ P, matrizes: [[gira(0)], [giro(0, [.5, 0, .5], [0, 0, 0])]], grupos: [{ textura: 0, faces: FACES(0) }] }); m = await preparar(d, c); confere(Math.abs(area({ px: pinta(m, 0, PX, 'textura', .5) }) - .01) < 1e-4, 'osso que recolhe a zero encolhe sem quebrar');
  [d, c] = monta({ P, matrizes: [[gira(0)], [gira(0)]], desloca: [[0, 0], [.2, .1]], grupos: [{ textura: 0, faces: FACES(0) }] }); m = await preparar(d, c); t = { px: pinta(m, 0, PX, 'textura', .5) }; confere(em(t, .505, .55)[3] === 255 && em(t, .495, .55)[3] === 0 && em(t, .695, .55)[3] === 255, 'a câmera também anda entre os quadros');

  /* o mapa mede o quadro, não o meio do caminho */
  [d, c] = monta({ P, matrizes: [[giro(0, [.5, 0, .5], [1.125, 1, 1])], [giro(2, [.5, 0, .5], [1.6, 1, .5])]], grupos: [{ textura: 0, faces: FACES(0) }] }); m = await preparar(d, c); const so = m.desenhar(0, PX, 'calor'), v0 = em(so, .5025, .4975), i0 = m.inspecionar(.5025, .4975), p0 = Buffer.from(so.px); const meio = m.desenhar(0, PX, 'calor', .5), i5 = m.inspecionar(.5025, .4975);
  confere(igual(em(meio, .5025, .4975), v0) && i5 && i0 && i5.s1 === i0.s1 && i5.s2 === i0.s2 && lado(p0, Buffer.from(meio.px)) !== 0, 'entre quadros a figura anda, e cor e s1, s2 são os do quadro medido', JSON.stringify([i0, i5]));

  /* tocando: mesma figura, borda sem suavizar */
  t = { px: pinta(m, 0, PX, 'textura', .3, true) }; const s = { px: pinta(m, 0, PX, 'textura', .3) }; let meia = 0; for (let i = 3; i < t.px.length; i += 4) if (t.px[i] % 255) meia++; confere(!meia && Math.abs(area(t) - area(s)) < 2e-3 && !lado(pinta(m, 0, PX, 'textura', .3), s.px), 'tocando desenha a mesma figura sem suavizar, e parar devolve a qualidade');
  m.desenhar(0, PX, 'calor', .5, true); confere(m.inspecionar(.5025, .4975).s1 === i0.s1 && m.inspecionar(.01, .01) === null, 'inspecionar funciona tocando');

  /* série de uma face */
  [d, c] = monta({ P: dois, ossos: 4, indices: osso, visibilidade: [[0, 1], [0], [0, 1], [0, 1]], matrizes: [[I, I, I, I], [I, giro(0, [0, 0, 0], [1.2, 1, 1]), I, I], [I, giro(.8, [0, 0, 0], [1.3, 1, .9]), I, I], [I, T(0, -5e4), I, I]], grupos: G }); m = await preparar(d, c); const antes = pinta(m, 0, PX, 'calor', .4), S = m.serie(1, 1);
  confere(S.length === 4 && Math.abs(S[0].s1 - 1) < 1e-5 && S[1] === null && Math.abs(S[2].s1 - 1.3) < 1e-5 && Math.abs(S[2].s2 - .9) < 1e-5 && S[3] === null, 'série dá s1 e s2 por quadro e null na peça escondida ou fora de cena', JSON.stringify(S));
  m.desenhar(1, PX, 'textura'); confere(!lado(pinta(m, 0, PX, 'calor', .4), antes) && m.serie(0, 0).every(x => x && Math.abs(x.s1 - 1) < 1e-5), 'a série não estraga o desenho');
  for (const [a, r] of [[[2, 0], /não existe/], [[0, 4], /não existe/], [[0, -1], /não existe/]]) { const x = await recusa(() => m.serie(...a), r); confere(!x, 'recusa série ' + a, x); }
  for (const x of [-.1, 1.1, NaN, '0']) { const e = await recusa(() => m.desenhar(0, PX, 'textura', x), /fração/); confere(!e, 'recusa fração ' + x, e); }
}
async function semWasm() {
  new Function(fs.readFileSync(path.join(WEB, 'modelo.js'), 'utf8'))(); const boa = resposta; resposta = () => ({ ok: false, status: 404 }); const [d, c] = monta({ P: quadrado(.2, .2, .4), grupos: [{ textura: 0, faces: FACES(0) }] });
  const x = await recusa(() => globalThis.ModeloWasm.preparar(d, c), /404/); resposta = boa; let y = ''; try { (await globalThis.ModeloWasm.preparar(d, c)).desenhar(0, PX); } catch (e) { y = e.message; } confere(!x && !y, 'sem o wasm lança erro claro, e a tentativa seguinte funciona', x || y);
}
async function offline() {
  const js = fs.readFileSync(path.join(WEB, 'modelo.js'), 'utf8'), bom = fs.readFileSync(path.join(WEB, 'modelo.wasm')).toString('base64'), [d, c] = monta({ P: quadrado(.2, .2, .4), grupos: [{ textura: 0, faces: FACES(0) }] }), n = pedidos.length;
  const abre = s => { globalThis.FORJA_OFFLINE = s === undefined ? {} : { '/modelo.wasm': s }; new Function(js)(); return globalThis.ModeloWasm.preparar(d, c); };
  const t = (await abre(bom)).desenhar(0, PX); confere(igual(em(t, .3, .7), VERMELHO) && pedidos.length === n, 'página exportada usa o binário embutido, sem fetch');
  for (const [nome, s, r] of [['ausente', undefined, /sem o motor 3D/], ['que não é texto', [1], /sem o motor 3D/], ['fora do base64', '***', /não é base64/], ['de outra coisa', Buffer.from('oi, mundo').toString('base64'), /corrompido/], ['cortado', bom.slice(0, 4000), /não abriu/]]) { const x = await recusa(() => abre(s), r); confere(!x && pedidos.length === n, 'binário embutido ' + nome + ' é recusado com motivo', x); }
  delete globalThis.FORJA_OFFLINE;
}
async function real(fd, fc) {
  const d = JSON.parse(fs.readFileSync(fd, 'utf8')), c = JSON.parse(fs.readFileSync(fc, 'utf8')); let t = performance.now(); const m = await preparar(d, c); console.log(`       ${d.id} ${d.clipe}: ${d.vertices} vértices, preparar ${(performance.now() - t).toFixed(0)} ms`);
  for (const px of [440, 880, 1536]) for (const modo of ['textura', 'malha', 'grade', 'calor']) { m.desenhar(0, px, modo); t = performance.now(); const n = Math.min(12, d.quadros.length - 1); for (let i = 1; i <= n; i++) m.desenhar(i, px, modo); console.log(`       ${px} px ${modo}: ${((performance.now() - t) / n).toFixed(1)} ms por quadro`); }
  t = performance.now(); for (let k = 0; k < 200; k++) m.inspecionar(.3 + k / 500, .5); console.log(`       inspecionar: ${((performance.now() - t) / 200).toFixed(2)} ms`);
  return m;
}
module.exports = { preparar, real };
if (require.main === module) (async () => { await inventado(); await grade(); await mapas(); await subquadro(); await semWasm(); await offline(); if (process.argv[3]) await real(process.argv[2], process.argv[3]); console.log(falhas ? `${falhas} falhas` : 'tudo certo'); process.exitCode = falhas ? 1 : 0; })().catch(e => { console.error(e); process.exitCode = 1; });
