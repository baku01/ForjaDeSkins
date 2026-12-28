// Roda forja/visor_web/modelo.js + modelo.wasm no Node, com um canvas de memória. Sem navegador e sem dependências.
// Uso: node testes/visor_paridade.cjs trabalho.json  (escrito por testes/teste_visor_paridade.py)
// trabalho: { modelo_js, wasm, modelo, cena, texturas: {dataURL: {w, h, arquivo}}, pedidos: [{i, px, modo, fracao?, emReproducao?, saida?, inspeciona?}] }
// Pedido sem `saida` só é cronometrado (reprodução). `cenas` (lista) com pedido.cena = índice usa uma câmera por vez; pedido.caixa devolve a caixa dos pixels opacos.
'use strict';
const fs = require('fs'), vm = require('vm'), crypto = require('crypto');
const T = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const marca = b => crypto.createHash('sha256').update(b).digest('hex');   // só para casar bytes e pixels dentro desta execução
const bytesDe = u => Buffer.from(u.slice(u.indexOf(',') + 1), 'base64');
const PIXELS = new Map(Object.entries(T.texturas).map(([u, t]) => [marca(bytesDe(u)), { width: t.w, height: t.h, data: new Uint8ClampedArray(fs.readFileSync(t.arquivo)) }]));
const pixels = b => { const p = PIXELS.get(marca(b)); if (!p) throw new Error('imagem pedida não está entre as texturas do modelo'); return p; };

class ImageData {
  constructor(a, b, c) {
    if (typeof a === 'number') { this.width = a; this.height = b; this.data = new Uint8ClampedArray(a * b * 4); } else { this.data = a; this.width = b; this.height = c ?? a.length / 4 / b; }
  }
}
let caminhos = 0;
function contexto(cv) {
  const ignora = ['save', 'restore', 'beginPath', 'closePath', 'moveTo', 'lineTo', 'arc', 'rect', 'clip', 'setLineDash', 'setTransform', 'resetTransform'];
  const pintaria = ['fill', 'stroke', 'fillText', 'strokeText'];
  const ctx = {
    canvas: cv, globalAlpha: 1, globalCompositeOperation: 'source-over', imageSmoothingEnabled: true,
    createImageData: (w, h) => new ImageData(w, h),
    getImageData(x, y, w, h) { const r = new ImageData(w, h); for (let j = 0; j < h; j++) r.data.set(cv.data.subarray(((y + j) * cv.width + x) * 4, ((y + j) * cv.width + x + w) * 4), j * w * 4); return r; },
    putImageData(im, x, y) { for (let j = 0; j < im.height && y + j < cv.height; j++) cv.data.set(im.data.subarray(j * im.width * 4, (j * im.width + Math.min(im.width, cv.width - x)) * 4), ((y + j) * cv.width + x) * 4); },
    clearRect(x, y, w, h) { for (let j = Math.max(0, y | 0); j < Math.min(cv.height, y + h); j++) cv.data.fill(0, (j * cv.width + Math.max(0, x | 0)) * 4, (j * cv.width + Math.min(cv.width, x + w)) * 4); },
    fillRect() { caminhos++; },
    drawImage(o, ...a) {
      if (ctx.globalCompositeOperation !== 'source-over') throw new Error('canvas de teste só compõe em source-over');
      const [sx, sy, sw, sh, dx, dy, dw, dh] = a.length === 2 ? [0, 0, o.width, o.height, a[0], a[1], o.width, o.height] : a.length === 4 ? [0, 0, o.width, o.height, ...a] : a;
      for (let y = Math.max(0, Math.round(dy)); y < Math.min(cv.height, Math.round(dy + dh)); y++) for (let x = Math.max(0, Math.round(dx)); x < Math.min(cv.width, Math.round(dx + dw)); x++) {
        const u = Math.min(o.width - 1, Math.max(0, Math.floor(sx + (x + .5 - dx) * sw / dw))), v = Math.min(o.height - 1, Math.max(0, Math.floor(sy + (y + .5 - dy) * sh / dh)));
        const s = (v * o.width + u) * 4, d = (y * cv.width + x) * 4, al = o.data[s + 3] / 255 * ctx.globalAlpha, ad = cv.data[d + 3] / 255, so = al + ad * (1 - al);
        for (let k = 0; k < 3; k++) cv.data[d + k] = so ? (o.data[s + k] * al + cv.data[d + k] * ad * (1 - al)) / so : 0;
        cv.data[d + 3] = so * 255;
      }
    },
  };
  for (const n of ignora) ctx[n] = () => {};
  for (const n of pintaria) ctx[n] = () => { caminhos++; };
  return ctx;
}
class Canvas {
  constructor(w = 300, h = 150) { this._w = w; this._h = h; this.style = {}; this.data = new Uint8ClampedArray(w * h * 4); }
  get width() { return this._w; } set width(v) { this._w = v | 0; this.data = new Uint8ClampedArray(this._w * this._h * 4); }
  get height() { return this._h; } set height(v) { this._h = v | 0; this.data = new Uint8ClampedArray(this._w * this._h * 4); }
  getContext(k) { return k === '2d' ? this._c || (this._c = contexto(this)) : null; }
}
class Imagem {
  set src(u) {
    this._src = u;
    try { Object.assign(this, pixels(bytesDe(u))); this.naturalWidth = this.width; this.naturalHeight = this.height; this.complete = true; this._pronta = Promise.resolve(); }
    catch (e) { this._pronta = Promise.reject(e); this._erro = e; }
    this._pronta.then(() => this.onload && this.onload(), e => this.onerror && this.onerror(e));
  }
  get src() { return this._src; }
  decode() { return this._pronta; }
  addEventListener(k, f) { this['on' + k] = f; }
}

const buscar = globalThis.fetch;
const define = (k, value) => Object.defineProperty(globalThis, k, { value, configurable: true, writable: true });
define('window', globalThis); define('self', globalThis); define('location', new URL('http://127.0.0.1/'));
define('ImageData', ImageData); define('Image', Imagem); define('OffscreenCanvas', Canvas);
define('createImageBitmap', async o => o instanceof Blob ? { ...pixels(Buffer.from(await o.arrayBuffer())), close() {} } : o);
define('document', { createElement: t => t === 'canvas' ? new Canvas() : t === 'img' ? new Imagem() : {}, currentScript: { src: 'http://127.0.0.1/modelo.js' }, querySelector: () => null, addEventListener() {}, baseURI: 'http://127.0.0.1/' });
define('fetch', async (u, o) => {
  const s = String(u.url || u);
  if (s.startsWith('data:')) return buscar(s, o);
  if (/\.wasm(\?|$)/.test(s)) return new Response(fs.readFileSync(T.wasm), { headers: { 'Content-Type': 'application/wasm' } });
  throw new Error('o motor pediu um endereço fora do contrato: ' + s.slice(0, 120));
});

(async () => {
  vm.runInThisContext(fs.readFileSync(T.modelo_js, 'utf8'), { filename: T.modelo_js });
  if (!globalThis.ModeloWasm || typeof ModeloWasm.preparar !== 'function') throw new Error('modelo.js não definiu window.ModeloWasm.preparar');
  const tempos = [], achados = [], caixas = [];
  let m = null, qual;
  for (const p of T.pedidos) {
    if (!m || p.cena !== qual) { if (m) m.liberar(); qual = p.cena; m = await ModeloWasm.preparar(T.modelo, T.cenas ? T.cenas[qual] : T.cena); }
    const t0 = performance.now(), cv = m.desenhar(p.i, p.px, p.modo, p.fracao || 0, !!p.emReproducao);
    tempos.push(+(performance.now() - t0).toFixed(1));
    if (!cv || cv.width !== p.px || cv.height !== p.px) throw new Error(`desenhar(${p.i}, ${p.px}, ${p.modo}) devolveu ${cv && cv.width + 'x' + cv.height}`);
    if (p.inspeciona) achados.push(m.inspecionar(...p.inspeciona));
    if (p.caixa) {
      const a = cv.getContext('2d').getImageData(0, 0, p.px, p.px).data;
      let x0 = p.px, y0 = p.px, x1 = -1, y1 = -1;
      for (let y = 0; y < p.px; y++) for (let x = 0; x < p.px; x++) if (a[(y * p.px + x) * 4 + 3] > 127) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; y1 = y; }
      caixas.push([x0, y0, x1 + 1, y1 + 1]);
    }
    if (p.saida) fs.writeFileSync(p.saida, Buffer.from(cv.getContext('2d').getImageData(0, 0, p.px, p.px).data.buffer));
  }
  m.liberar();
  console.log(JSON.stringify({ tempos_ms: tempos, desenho_por_caminho: caminhos, achados, caixas }));
})().catch(e => { console.error('ERRO ' + (e && e.stack || e)); process.exit(1); });
