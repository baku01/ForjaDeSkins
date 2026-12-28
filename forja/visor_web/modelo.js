/* Modelo 3D do Visor desenhado na hora pelo modelo.wasm. A fonte em C e o build ficam em forja/visor_wasm.
   const m = await ModeloWasm.preparar(dados, cena)       dados de /api/modelo, cena de /api/cena com `projecao`
   m.desenhar(i, px, modo, fracao = 0, tocando = false, janela = [0, 0, 1])
                              canvas px x px transparente, no mesmo lugar de cena.imagens[i]. modo: 'textura', 'malha', 'grade' ou um mapa
                              grade: 32 casas no lado maior da textura, quadradas em texels; a cada 4, linha laranja onde U é constante e azul onde V é constante
                              mapas, contra o repouso: 'calor' é o maior desvio entre s1 e s2; 'area', s1 * s2 - 1 (os dois de -25% a +25%); 'forma', s1 / s2 - 1 (de 0 a +50%)
                              cinza é sem medida: degenerado no repouso e, na forma, colapsado na pose (s2 < 0,001)
                              fracao, de 0 a 1, põe a pose entre i e i + 1: osso a osso, pelo arco. Peças à vista são as do quadro i, e o último quadro não tem seguinte.
                              tocando: sem suavizar a borda, umas quatro vezes mais barato. O mapa pinta sempre a medida exata do quadro i, mesmo entre quadros
   m.mirar(matriz, desloca)  a mesma pose de outro ângulo;  m.caminho(osso)  por onde o osso passa no mundo
   m.inspecionar(u, v)        a face à frente no último mapa, de 0 a 1 a partir do alto à esquerda: { grupo, triangulo, s1, s2 } ou null
   m.serie(grupo, triangulo)  as escalas de uma face em cada quadro amostrado: [{ s1, s2 } ou null]. null: peça escondida ou fora de cena, ou sem medida. Não diz se outra peça a cobre
   m.liberar()                solta a memória; depois disso desenhar lança erro
   O canvas é sempre o mesmo e muda no desenho seguinte: use-o antes. Qualquer dado estranho lança Error com o motivo, e quem chama volta às imagens. */
(() => {
  'use strict';
  const MODOS = ['textura', 'malha', 'grade', 'calor', 'area', 'forma'], MAPAS = 3, PAGINA = 65536, FAIXA = 128, FINO = 2, QUADRO = 176, GRUPO = 36, CASAS = 32, LONGE = 10, INTEIRA = [0, 0, 1];      // janela: canto e lado do quadrado desenhado, em fração da imagem
  const MAX = { vertices: 200000, triangulos: 400000, ossos: 1024, quadros: 600, grupos: 256, texturas: 64, lado: 8192, memoria: 512 * 1024 * 1024 };
  const falha = t => { throw new Error('Modelo 3D: ' + t); }, exige = (ok, t) => { if (!ok) falha(t); }, inteiro = (v, a, b) => Number.isInteger(v) && v >= a && v <= b;
  const alinha = (p, n = 16) => Math.ceil(p / n) * n, raiz = typeof window === 'undefined' ? globalThis : window;

  function embutido(s) {
    exige(typeof s === 'string' && s, 'esta página foi exportada sem o motor 3D.'); let b; try { b = atob(s); } catch { falha('o modelo.wasm da página não é base64.'); }
    exige(b.startsWith('\0asm'), 'o modelo.wasm da página está corrompido.'); const r = new Uint8Array(b.length); for (let i = 0; i < b.length; i++) r[i] = b.charCodeAt(i); return r;
  }
  /* Uma compilação para todos os painéis. Se falhar, a próxima chamada tenta de novo. */
  let modulo = null;
  function compilar() {
    return modulo || (modulo = (async () => {
      exige(typeof WebAssembly === 'object', 'este navegador não tem WebAssembly.');
      const pagina = raiz.FORJA_OFFLINE;                          // página exportada: o binário vem dentro dela, em base64
      if (pagina) return WebAssembly.compile(embutido(pagina['/modelo.wasm'])).catch(e => falha(`o modelo.wasm da página não abriu (${e.message}).`));
      const r = await fetch('/modelo.wasm'); exige(r.ok, `modelo.wasm não veio (${r.status}).`);
      return WebAssembly.compile(await r.arrayBuffer());
    })().catch(e => { modulo = null; throw e; }));
  }

  /* ------------------------------------------------------------ leitura */
  function bytes(s, n, nome) {
    exige(typeof s === 'string', `falta ${nome}.`); exige(s.length === Math.ceil(n / 3) * 4, `${nome} tem tamanho diferente do esperado.`);
    let b; try { b = atob(s); } catch { falha(`${nome} não é base64.`); }
    exige(b.length === n, `${nome} tem ${b.length} bytes, e deviam ser ${n}.`);
    const r = new Uint8Array(n); for (let i = 0; i < n; i++) r[i] = b.charCodeAt(i); return r;
  }
  function reais(s, n, nome) { const r = new Float32Array(bytes(s, n * 4, nome).buffer); for (let i = 0; i < n; i++) if (!Number.isFinite(r[i])) falha(`${nome} tem número inválido.`); return r; }

  /* PNG lido aqui, e não por um canvas: o canvas multiplica a cor pelo alfa e apaga a cor dos pixels transparentes, que a bilinear usa. */
  /* A textura é da skin e volta a cada clipe: as últimas ficam descomprimidas, até LIDAS bytes. */
  const lidas = new Map(), LIDAS = 100 << 20;
  function textura(url, k) {
    const t = lidas.get(url); if (t) { lidas.delete(url); lidas.set(url, t); return t.vem; }
    const nova = { vem: png(url, k), n: 0 }; lidas.set(url, nova);
    nova.vem.then(t => { nova.n = t.rgba.length; let soma = 0; for (const x of lidas.values()) soma += x.n; for (const [u, x] of lidas) { if (soma <= LIDAS || x === nova) break; soma -= x.n; lidas.delete(u); } }, () => lidas.delete(url)); return nova.vem;
  }
  async function png(url, k) {
    const nome = `a textura ${k}`; exige(typeof url === 'string' && url.startsWith('data:image/png;base64,'), `${nome} não é PNG.`);
    const s = url.slice(22), fim = s.endsWith('==') ? 2 : s.endsWith('=') ? 1 : 0, b = bytes(s, s.length / 4 * 3 - fim, nome), v = new DataView(b.buffer);
    exige(b.length > 45 && v.getUint32(0) === 0x89504e47 && v.getUint32(4) === 0x0d0a1a0a && v.getUint32(12) === 0x49484452, `${nome} não é PNG.`);
    const w = v.getUint32(16), h = v.getUint32(20), canais = { 2: 3, 6: 4 }[b[25]];
    exige(b[24] === 8 && canais && !b[28], `${nome} precisa ser PNG RGB ou RGBA de 8 bits, sem entrelaçar.`); exige(inteiro(w, 1, MAX.lado) && inteiro(h, 1, MAX.lado) && w * h * 8 <= MAX.memoria, `${nome} é grande demais (${w} x ${h}).`);
    const partes = [];
    for (let p = 8; p + 12 <= b.length;) { const n = v.getUint32(p), t = v.getUint32(p + 4); exige(p + 12 + n <= b.length, `${nome} está cortada.`); if (t === 0x49444154) partes.push(b.subarray(p + 8, p + 8 + n)); if (t === 0x49454e44) break; p += 12 + n; }
    exige(typeof DecompressionStream === 'function', 'este navegador não descompacta PNG.');
    const linha = w * canais, espera = (linha + 1) * h, cru = new Uint8Array(espera); let q = 0;
    try {
      const leitor = new Blob(partes).stream().pipeThrough(new DecompressionStream('deflate')).getReader();
      for (;;) { const { done, value } = await leitor.read(); if (done) break; if (q + value.length > espera) { leitor.cancel().catch(() => {}); q = -1; break; } cru.set(value, q); q += value.length; }
    } catch { q = -1; }
    exige(q === espera, `${nome} está corrompida.`);
    /* Um laço por filtro: escolher o filtro a cada byte levava metade do preparo. */
    const c = canais, r = new Uint8Array(w * h * 4), v8 = c === 4 ? r : new Uint8Array(linha * h);
    for (let y = 0; y < h; y++) {
      const o = y * (linha + 1) + 1, d = y * linha, u = d - linha; let f = cru[o - 1]; exige(f < 5, `${nome} está corrompida.`); if (!y) f = [0, 1, 0, 5, 1][f];      // sem linha de cima ela vale zero
      if (f === 0) v8.set(cru.subarray(o, o + linha), d);
      else if (f === 2) for (let x = 0; x < linha; x++) v8[d + x] = cru[o + x] + v8[u + x];
      else {
        for (let x = 0; x < c; x++) v8[d + x] = cru[o + x] + (f === 3 ? v8[u + x] >> 1 : f === 4 ? v8[u + x] : 0);
        if (f === 1) for (let x = c; x < linha; x++) v8[d + x] = cru[o + x] + v8[d + x - c];
        else if (f === 5) for (let x = c; x < linha; x++) v8[d + x] = cru[o + x] + (v8[d + x - c] >> 1);
        else if (f === 3) for (let x = c; x < linha; x++) v8[d + x] = cru[o + x] + ((v8[d + x - c] + v8[u + x]) >> 1);
        else for (let x = c; x < linha; x++) {
          const a = v8[d + x - c], b = v8[u + x], e = v8[u + x - c], pa = Math.abs(b - e), pb = Math.abs(a - e), pc = Math.abs(a + b - e - e);
          v8[d + x] = cru[o + x] + (pa <= pb && pa <= pc ? a : pb <= pc ? b : e);
        }
      }
    }
    if (c === 3) for (let i = 0, d = 0; d < r.length; i += 3, d += 4) { r[d] = v8[i]; r[d + 1] = v8[i + 1]; r[d + 2] = v8[i + 2]; r[d + 3] = 255; }
    return { larg: w, alt: h, rgba: r };
  }

  /* ------------------------------------------------------------ conferência: nada chega ao wasm sem passar por aqui */
  async function conferir(d, cena) {
    exige(d && typeof d === 'object' && d.versao === 1, 'versão de dados desconhecida.');
    const { vertices: N, ossos: B, quadros: Q } = d;
    exige(inteiro(N, 3, MAX.vertices), 'quantidade de vértices fora do limite.'); exige(inteiro(B, 1, MAX.ossos), 'quantidade de ossos fora do limite.');
    exige(Array.isArray(Q) && inteiro(Q.length, 1, MAX.quadros) && Q.every(Number.isInteger), 'lista de quadros inválida.');
    const p = cena && cena.projecao, M = p && p.matriz, desloca = p && p.desloca, num = (L, n) => Array.isArray(L) && L.length === n && L.every(Number.isFinite);
    exige(Array.isArray(M) && M.length === 2 && M.every(l => num(l, 4)), 'a cena não trouxe a projeção.');
    /* O modelo traz o clipe inteiro. A cena com imagens só tem parte dos quadros: ficam os dela. */
    const onde = Array.isArray(cena.quadros) ? cena.quadros.map(q => Q.indexOf(q)) : Q.map((_, i) => i); exige(onde.length > 0 && onde.every(i => i >= 0), 'o modelo e a cena têm quadros diferentes.');
    exige(Array.isArray(desloca) && desloca.length === onde.length && desloca.every(l => num(l, 2)), 'o deslocamento da câmera não combina com os quadros.');
    const [a, b] = M, ab = Math.hypot(...a.slice(0, 3)), bb = Math.hypot(...b.slice(0, 3)); exige(ab > 0 && Math.abs(ab / bb - 1) < 1e-3 && Math.abs(a[0] * b[0] + a[1] * b[1] + a[2] * b[2]) < 1e-3 * ab * bb, 'a projeção não é ortográfica.');
    const posicoes = reais(d.posicoes, N * 3, 'posicoes'), uv = reais(d.uv, N * 2, 'uv'), pesos = reais(d.pesos, N * 4, 'pesos'), todas = reais(d.matrizes, Q.length * B * 12, 'matrizes'), matrizes = onde.length === Q.length ? todas : new Float32Array(onde.length * B * 12); if (matrizes !== todas) onde.forEach((i, j) => matrizes.set(todas.subarray(i * B * 12, (i + 1) * B * 12), j * B * 12));
    const indices = new Uint16Array(bytes(d.indices, N * 8, 'indices').buffer); for (let i = 0; i < indices.length; i++) if (indices[i] >= B) falha('há vértice preso a um osso que não existe.');
    exige(Array.isArray(d.texturas) && d.texturas.length <= MAX.texturas, 'lista de texturas inválida.'); exige(Array.isArray(d.grupos) && inteiro(d.grupos.length, 1, MAX.grupos), 'lista de grupos inválida.');
    const grupos = []; let total = 0;
    for (const [k, g] of d.grupos.entries()) {
      exige(g && typeof g.faces === 'string', `o grupo ${k} não tem faces.`); const t = g.textura ?? null; exige(t === null || inteiro(t, 0, d.texturas.length - 1), `o grupo ${k} pede uma textura que não existe.`);
      const n = g.faces.length / 4 * 3 - (g.faces.endsWith('==') ? 2 : g.faces.endsWith('=') ? 1 : 0); exige(n % 12 === 0, `as faces do grupo ${k} não formam triângulos.`);
      const faces = new Uint32Array(bytes(g.faces, n, `faces do grupo ${k}`).buffer); for (let i = 0; i < faces.length; i++) if (faces[i] >= N) falha(`o grupo ${k} usa um vértice que não existe.`);
      grupos.push({ inicio: total, n: faces.length / 3, textura: t, corte: g.corte !== false, faces }); total += faces.length / 3; exige(total <= MAX.triangulos, 'triângulos demais.');
    }
    exige(total > 0, 'nenhum triângulo.');
    exige(Array.isArray(d.visibilidade) && d.visibilidade.length === Q.length && d.visibilidade.every(L => Array.isArray(L) && L.every(k => inteiro(k, 0, grupos.length - 1))), 'visibilidade não combina com os quadros.');
    /* Onde ficam as juntas: só para girar à mão. Página antiga não traz. */
    const nomes = Array.isArray(d.nomes) && d.nomes.length === B && typeof d.repouso === 'string' ? d.nomes.map(String) : null, repouso = nomes && reais(d.repouso, B * 3, 'repouso');
    const texturas = []; for (const [k, u] of d.texturas.entries()) texturas.push(await textura(u, k));
    return { N, B, nq: onde.length, nomes, repouso, posicoes, uv, pesos, matrizes, indices, texturas, grupos, total, visibilidade: onde.map(i => [...d.visibilidade[i]]), matriz: M.map(l => [...l]), desloca: desloca.map(l => [...l]) };
  }

  /* Texels por unidade de comprimento de cada grupo, no repouso: escolhe o mipmap como o cor.py, sem trocar de um quadro para o outro. */
  function densidade(D, g) {
    if (g.textura === null) return 0; const t = D.texturas[g.textura], P = D.posicoes, U = D.uv; let au = 0, ap = 0;
    for (let i = 0; i < g.faces.length; i += 3) {
      const [a, b, c] = [g.faces[i], g.faces[i + 1], g.faces[i + 2]], e = [0, 1, 2].map(k => P[3 * b + k] - P[3 * a + k]), f = [0, 1, 2].map(k => P[3 * c + k] - P[3 * a + k]);
      ap += Math.hypot(e[1] * f[2] - e[2] * f[1], e[2] * f[0] - e[0] * f[2], e[0] * f[1] - e[1] * f[0]);
      au += Math.abs((U[2 * b] - U[2 * a]) * (U[2 * c + 1] - U[2 * a + 1]) - (U[2 * b + 1] - U[2 * a + 1]) * (U[2 * c] - U[2 * a]));
    }
    return ap > 0 ? Math.sqrt(au * t.larg * t.alt / ap) : 0;
  }

  /* Casas da grade em cada eixo: 32 no lado maior da textura original, do mesmo tamanho em texels no outro. */
  const casasDe = t => t ? [t.larg, t.alt].map(x => CASAS * x / Math.max(t.larg, t.alt)) : [CASAS, CASAS];

  /* Vértices no mesmo lugar e virados para o mesmo lado, no repouso, dividem a luz da grade. Os de costas um para o outro, como numa capa de duas faces, não. */
  function soldar(D) {
    const P = D.posicoes, N = new Float64Array(D.N * 3), r = new Uint32Array(D.N), lugar = new Map();
    for (const { faces: F } of D.grupos) for (let i = 0; i < F.length; i += 3) {
      const [a, b, c] = [3 * F[i], 3 * F[i + 1], 3 * F[i + 2]], x = P[b] - P[a], y = P[b + 1] - P[a + 1], z = P[b + 2] - P[a + 2], s = P[c] - P[a], t = P[c + 1] - P[a + 1], u = P[c + 2] - P[a + 2], n = [y * u - z * t, z * s - x * u, x * t - y * s];
      for (const v of [a, b, c]) for (let k = 0; k < 3; k++) N[v + k] += n[k];
    }
    for (let i = 0; i < D.N; i++) {
      const k = `${P[3 * i]} ${P[3 * i + 1]} ${P[3 * i + 2]}`, L = lugar.get(k) || []; if (!L.length) lugar.set(k, L);
      const j = L.find(j => N[3 * i] * N[3 * j] + N[3 * i + 1] * N[3 * j + 1] + N[3 * i + 2] * N[3 * j + 2] > 0); if (j === undefined) L.push(i); r[i] = j ?? i;
    }
    return r;
  }

  async function preparar(dados, cena) {
    const [mod, D] = await Promise.all([compilar(), conferir(dados, cena)]);
    let mem = new WebAssembly.Memory({ initial: 2, maximum: MAX.memoria / PAGINA }), w = (await WebAssembly.instantiate(mod, { env: { memory: mem } })).exports;
    exige(w.versao() === 5 && w.tamanhos() === (QUADRO << 16 | GRUPO), 'modelo.wasm é de outra versão do Visor.');
    let topo = alinha(w.__heap_base.value);
    const reserva = n => { const p = topo; topo = alinha(p + n); return p; };
    const crescer = () => { exige(topo <= MAX.memoria, 'o modelo passa do limite de memória.'); const falta = topo - mem.buffer.byteLength; if (falta > 0) try { mem.grow(Math.ceil(falta / PAGINA)); } catch { falha('não há memória para este modelo.'); } };
    const { N, B, nq } = D, posta = [];
    const guarda = L => { const p = reserva(L.byteLength); posta.push([p, new Uint8Array(L.buffer, L.byteOffset, L.byteLength)]); return p; };
    const pRep = guarda(D.posicoes), pUv = guarda(D.uv), pPesos = guarda(D.pesos), pOssos = guarda(D.indices), pMat = guarda(D.matrizes), pFaces = reserva(D.total * 12), pGrupos = reserva(D.grupos.length * GRUPO), pQuadro = reserva(QUADRO), pAchado = reserva(32), pCentros = reserva(nq * 24), pSerie = reserva(nq * 16);
    const pPos = reserva(N * 12), pMeio = reserva(N * 12), pCentro = reserva(B * 12), pPar = reserva(B * w.tamanho_do_par()), pMatMeio = reserva(B * 48), pTela = reserva(N * 12), pUsados = reserva(N), pFora = reserva(N), pSolda = reserva(N * 4), pLuz = reserva(N * 16), pLista = reserva(D.total * 16);
    const mips = D.texturas.map(t => { const L = [{ larg: t.larg, alt: t.alt, p: guarda(t.rgba) }]; for (let k = 2; k <= 16 && Math.min(t.larg, t.alt) >= 4 * k; k *= 2) { const a = L[L.length - 1]; L.push({ larg: a.larg >> 1, alt: a.alt >> 1, p: reserva((a.larg >> 1) * (a.alt >> 1) * 4) }); } return L; });
    crescer();
    { const u8 = new Uint8Array(mem.buffer); for (const [p, b] of posta) u8.set(b, p); }
    for (const L of mips) for (let k = 1; k < L.length; k++) w.reduzir(L[k - 1].p, L[k - 1].larg, L[k - 1].alt, L[k].p);
    for (const L of mips) for (const m of L) m.corta = w.menor_alfa(m.p, m.larg * m.alt) < 77;
    const usados = new Uint8Array(mem.buffer, pUsados, N), F = new Uint32Array(mem.buffer, pFaces, D.total * 3); let nusados = 0; const min = [Infinity, Infinity, Infinity], max = min.map(x => -x);
    usados.fill(0); for (const g of D.grupos) { F.set(g.faces, g.inicio * 3); g.texels = densidade(D, g); for (const v of g.faces) usados[v] = 1; }
    for (let i = 0; i < N; i++) if (usados[i]) { nusados++; for (let k = 0; k < 3; k++) { const x = D.posicoes[3 * i + k]; min[k] = Math.min(min[k], x); max[k] = Math.max(max[k], x); } }
    const corpo = Math.max(...max.map((x, k) => x - min[k]), 1e-6), limite = LONGE * corpo, escala = Math.hypot(D.matriz[0][0], D.matriz[0][1], D.matriz[0][2]), fixo = topo;
    new Uint32Array(mem.buffer, pSolda, N).set(soldar(D));
    { const soma = new Float64Array(B * 4), C = new Float32Array(mem.buffer, pCentro, B * 3);      // o meio da pele de cada osso, no repouso
      for (let i = 0; i < N; i++) for (let k = 0; k < 4; k++) { const p = D.pesos[4 * i + k], o = 4 * D.indices[4 * i + k]; soma[o] += p * D.posicoes[3 * i]; soma[o + 1] += p * D.posicoes[3 * i + 1]; soma[o + 2] += p * D.posicoes[3 * i + 2]; soma[o + 3] += p; }
      for (let b = 0; b < B; b++) for (let k = 0; k < 3; k++) C[3 * b + k] = soma[4 * b + 3] > 0 ? soma[4 * b + k] / soma[4 * b + 3] : 0; }
    const grupos = D.grupos.map(g => ({ inicio: g.inicio, n: g.n, textura: g.textura, corte: g.corte, texels: g.texels, casas: casasDe(g.textura === null ? null : D.texturas[g.textura]) })), { visibilidade, nomes, repouso } = D, caminhos = new Map(); let { matriz, desloca } = D;
    posta.length = D.grupos.length = D.texturas.length = 0; D.posicoes = D.uv = D.pesos = D.matrizes = D.indices = null;      // já estão no wasm

    const tela = document.createElement('canvas'); let ctx = null, imagem = null, u32 = null, f32 = null, f64 = null, montado = 0, pose = -1, par = -1, meio = '', ultimo = '', calor = null, centrado = false, vivo = true;
    /* A memória só cresce, e só quando o tamanho pedido passa do maior até ali. Faixa e saída ficam no fim, depois do que é fixo. */
    function montar(px) {
      if (montado === px) return; topo = fixo; const l = px * FINO, pCor = reserva(l * FAIXA * 4 + 16), pProf = reserva(l * FAIXA * 4 + 16), pSaida = reserva(px * px * 4 + 16);
      crescer(); if (!u32 || u32.buffer !== mem.buffer) { u32 = new Uint32Array(mem.buffer); f32 = new Float32Array(mem.buffer); f64 = new Float64Array(mem.buffer); }
      u32.set([pRep, pPos, pUv, pTela, pFaces, pGrupos, pFora, pCor, pProf, pSaida, N, grupos.length, px], pQuadro / 4);
      tela.width = tela.height = px; ctx = tela.getContext('2d'); exige(ctx, 'sem canvas 2D.'); imagem = new ImageData(new Uint8ClampedArray(mem.buffer, pSaida, px * px * 4), px, px); montado = px;
      u32.fill(0, pSaida / 4, pSaida / 4 + px * px); u32.fill(0, pQuadro / 4 + 20, pQuadro / 4 + 28);      // canvas novo e saída zerada: não há figura anterior
    }
    /* Pose, visibilidade, mipmap e câmera do quadro i, ou de um ponto entre ele e o seguinte. A pose do quadro fica sempre à mão: é ela que o calor mede e que diz o que saiu de cena. */
    function armar(i, px, modo, f, fino, J) {
      if (pose !== i) { pose = -1; w.posar(N, pRep, pOssos, pPesos, pMat + i * B * 48, pPos); w.centrar(N, pPos, pUsados, nusados, pCentros + i * 24); w.afastar(N, pPos, pCentros + i * 24, limite, pFora); pose = i; }
      if (f > 0 && meio !== `${i} ${f}`) {
        const a = pMat + i * B * 48, b = a + B * 48; meio = ''; if (par !== i) { par = -1; w.parear(B, a, b, pCentro, corpo, pPar); par = i; }
        w.interpolar(B, pPar, a, b, pCentro, f, pMatMeio); w.posar(N, pRep, pOssos, pPesos, pMatMeio, pMeio); meio = `${i} ${f}`;
      }
      const q = pQuadro / 4; u32[q + 1] = f > 0 ? pMeio : pPos; u32[q + 12] = px; u32[q + 13] = MODOS.indexOf(modo); u32[q + 14] = fino; u32[q + 15] = pPos; u32[q + 16] = pSolda; u32[q + 17] = pLuz; u32[q + 18] = pLista;
      for (let k = 0; k < grupos.length; k++) {
        const g = grupos[k], o = pGrupos / 4 + k * GRUPO / 4, L = g.textura === null ? null : mips[g.textura], m = L && L[Math.min(L.length - 1, Math.max(0, Math.round(Math.log2(Math.max(g.texels * J[2] / (escala * px * fino), 1e-6)))))];
        u32[o] = g.inicio; u32[o + 1] = g.n; u32[o + 2] = m ? m.p : 0; u32[o + 3] = m ? m.larg : 0; u32[o + 4] = m ? m.alt : 0; u32[o + 5] = g.corte && m && m.corta ? 1 : 0; u32[o + 6] = 0; f32[o + 7] = g.casas[0]; f32[o + 8] = g.casas[1];
      }
      for (const k of visibilidade[i]) u32[pGrupos / 4 + k * GRUPO / 4 + 6] = 1;
      for (let l = 0; l < 2; l++) for (let k = 0; k < 4; k++) f64[pQuadro / 8 + 14 + l * 4 + k] = (matriz[l][k] + (k === 3 ? (f > 0 ? desloca[i][l] * (1 - f) + desloca[i + 1][l] * f : desloca[i][l]) - J[l] : 0)) / J[2];
    }
    /* Leva ao canvas só o retângulo onde a figura está ou estava. */
    function mostrar() {
      const q = pQuadro / 4, [a, b] = [q + 20, q + 24].map(k => u32.subarray(k, k + 4)), vale = [a, b].filter(c => c[2] > c[0]); if (!vale.length) return;
      const x = Math.min(...vale.map(c => c[0])), y = Math.min(...vale.map(c => c[1])), l = Math.max(...vale.map(c => c[2])) - x, h = Math.max(...vale.map(c => c[3])) - y;
      ctx.putImageData(imagem, 0, 0, x, y, l, h); a.set(b);
    }
    return {
      desenhar(i, px, modo = 'textura', fracao = 0, tocando = false, janela = INTEIRA) {
        exige(vivo, 'este modelo já foi liberado.'); exige(inteiro(i, 0, nq - 1), `não há quadro ${i}.`); exige(inteiro(px, 160, 1536), 'o tamanho vai de 160 a 1536 px.'); exige(MODOS.includes(modo), `modo desconhecido: ${modo}.`);
        exige(typeof fracao === 'number' && fracao >= 0 && fracao <= 1, 'a fração vai de 0 a 1.'); if (i === nq - 1) fracao = 0; else if (fracao === 1) { i++; fracao = 0; }
        exige(Array.isArray(janela) && janela.length === 3 && janela.every(Number.isFinite) && janela[2] > 0, 'janela inválida.');
        const fino = tocando ? 1 : FINO, chave = `${i} ${px} ${modo} ${fracao} ${fino} ${janela}`; if (chave === ultimo) return tela;
        ultimo = ''; montar(px); armar(i, px, modo, fracao, fino, janela); w.desenhar(pQuadro); mostrar(); ultimo = chave; if (MODOS.indexOf(modo) >= MAPAS) calor = [i, px, fracao, fino, modo, janela]; return tela;
      },
      inspecionar(u, v) {
        exige(vivo, 'este modelo já foi liberado.'); if (!calor) return null; const [i, px, f, fino, modo, J] = calor; u = (u - J[0]) / J[2]; v = (v - J[1]) / J[2]; if (!(u >= 0 && u < 1 && v >= 0 && v < 1)) return null;
        armar(i, px, modo, f, fino, J); const x = Math.floor(u * px * fino), y = Math.floor(v * px * fino);
        for (const [a, b] of fino === 1 ? [[0, 0]] : [[0, 0], [1, 0], [0, 1], [1, 1]]) if (w.pegar(pQuadro, x ^ a, y ^ b, pAchado)) {      // a amostra sob o ponteiro e, se vazia, as outras do mesmo pixel
          const o = pAchado / 4, s = pAchado / 8 + 2, ok = u32[o + 2] === 1; return { grupo: u32[o], triangulo: u32[o + 1], s1: ok ? f64[s] : null, s2: ok ? f64[s + 1] : null };
        }
        return null;
      },
      /* Outra câmera para as mesmas poses, sem refazer nada: `M` e `d` como `matriz` e `desloca` da cena, na mesma escala. */
      mirar(M, d) { exige(vivo, 'este modelo já foi liberado.'); exige(d.length === nq, 'o deslocamento da câmera não combina com os quadros.'); matriz = M; desloca = d; ultimo = ''; calor = null; },
      /* Por onde o osso passa no mundo: x, y, z de cada quadro. null se o modelo não diz onde ele está. */
      caminho(nome) {
        if (caminhos.has(nome)) return caminhos.get(nome); const b = nomes && vivo ? nomes.indexOf(nome) : -1; if (b < 0) return null;
        const X = new Float32Array(mem.buffer, pMat, nq * B * 12), r = new Float64Array(nq * 3), [x, y, z] = repouso.subarray(3 * b, 3 * b + 3);
        for (let i = 0; i < nq; i++) for (let l = 0; l < 3; l++) { const o = (i * B + b) * 12 + 4 * l; r[3 * i + l] = X[o] * x + X[o + 1] * y + X[o + 2] * z + X[o + 3]; } caminhos.set(nome, r); return r;
      },
      serie(grupo, triangulo) {
        exige(vivo, 'este modelo já foi liberado.'); exige(inteiro(grupo, 0, grupos.length - 1) && inteiro(triangulo, 0, grupos[grupo].n - 1), 'essa face não existe.');
        if (!centrado) { meio = ''; for (let i = 0; i < nq; i++) { w.posar(N, pRep, pOssos, pPesos, pMat + i * B * 48, pMeio); w.centrar(N, pMeio, pUsados, nusados, pCentros + i * 24); } centrado = true; }      // uma vez por modelo
        w.seguir(nq, B, pRep, pOssos, pPesos, pMat, pFaces + 12 * (grupos[grupo].inicio + triangulo), pCentros, limite, pSerie);
        const s = new Float64Array(mem.buffer, pSerie, nq * 2); return visibilidade.map((L, i) => L.includes(grupo) && s[2 * i] >= 0 ? { s1: s[2 * i], s2: s[2 * i + 1] } : null);
      },
      liberar() { if (!vivo) return; vivo = false; ultimo = ''; calor = ctx = imagem = u32 = f32 = f64 = mem = w = null; tela.width = tela.height = 0; }
    };
  }
  raiz.ModeloWasm = { preparar };
})();
