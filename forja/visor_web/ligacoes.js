/* Ligações do corpo: linhas entre articulações, pontos e caminho do clipe, por cima da imagem.
   Ligacoes.desenhar(g, c, i, X, Y, cor, w, { partes, ligacoes, trajetoria, gradual, alvo, curvas, fracao, ponteiro })
     partes      pontos das articulações (ligado se faltar)      ligacoes    linhas (ligadas se faltar)
     trajetoria  caminho (desligado se faltar)                  alvo        chave da métrica em destaque
     gradual     só os últimos 0,45 s, apagando por idade. O padrão mantém o caminho inteiro.
     curvas      chaves das métricas à vista                    fracao      de 0 a 1 entre as amostras i e i+1
     ponteiro    [x, y] em pixels CSS do painel. Devolve { x, y, osso, nome } no ponto visível mais próximo ou null.
   Só existe linha entre um osso e o pai dele em `c.pais`. Osso sem posição no quadro interrompe a linha: nada é emendado.
   O esqueleto de referência sai das articulações que a Forja mediu (`junta:`) e dos nomes exatos da Riot, com todos os ossos do meio. */
(() => {
  'use strict';
  const ESCURO = '#0a1016', MARFIM = '#fff6e0', CIANO = '#0ac8b9', FONTE = 'system-ui, -apple-system, "Segoe UI", sans-serif';
  const CORPO = /^(?:[LR]_(?:Clavicle|Shoulder|Elbow|Hand|Hip|Knee(?:Upper|Lower)?|Foot|Toe)|Head|Neck|Chest|Pelvis|Spine\d*)$/i;
  const EXTRAS = 6, FILHOS = 4;      // métricas à vista, filhos do osso ativo
  const lista = Array.isArray, finito = Number.isFinite, proprio = Object.prototype.hasOwnProperty;
  const tem = (o, k) => !!o && proprio.call(o, k), limite = (v, a, b) => Math.max(a, Math.min(b, v));
  const bom = v => lista(v) && finito(v[0]) && finito(v[1]) ? v : null;
  const serie = (c, n) => tem(c.juntas, n) && lista(c.juntas[n]) ? c.juntas[n] : [];
  function ponto(L, i, f) {
    const a = bom(L[i]);
    if (!f || i === L.length - 1) return a;
    const b = bom(L[i + 1]);
    if (f === 1) return b;
    return a && b ? [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f] : null;
  }
  const paiDe = (c, n) => { const p = tem(c.pais, n) ? c.pais[n] : null; return typeof p === 'string' && p !== n && tem(c.juntas, p) ? p : null; };
  /* O osso e os antecessores dele, até a raiz. Pais em círculo param na primeira repetição. */
  function subida(c, n) { const r = [], v = new Set(); while (n && !v.has(n)) { v.add(n); r.push(n); n = paiDe(c, n); } return r; }
  const metrica = (c, k) => k && c.metricas && typeof c.metricas.get === 'function' ? c.metricas.get(k) || null : null;
  /* `A → B` são dois ossos. Se um deles não veio, a métrica fica sem lugar no corpo. */
  function ossosDe(c, m) { const L = m && m.osso ? String(m.osso).split('→').map(x => x.trim()).filter(Boolean) : []; return L.length && L.every(n => tem(c.juntas, n)) ? L : []; }

  /* Esqueleto de referência: a menor árvore que une as articulações, pelos pais de verdade. Refeito só se a cena ganhar métricas. */
  const guardados = new WeakMap();
  function modelo(c) {
    const n = c.metricas ? c.metricas.size : 0, g = guardados.get(c); if (g && g.n === n) return g;
    const ancoras = new Set(), pontas = new Set(), medidas = new Set();      // medidas: `l:mao`, `r:pe`..., o que a Forja já mapeou
    for (const m of c.metricas ? c.metricas.values() : []) {
      const id = String(m.bruto || m.id || '').split(':'); if (id[0] !== 'junta') continue;
      for (const o of ossosDe(c, m)) { ancoras.add(o); const t = /^(mao|pe)_/.exec(id[3] || ''); if (t) { pontas.add(o); medidas.add(id[2] + ':' + t[1]); } }
    }
    for (const o of Object.keys(c.juntas)) if (CORPO.test(o)) { ancoras.add(o); const t = /^([LR])_(Hand|Foot)$/i.exec(o); if (t && !medidas.has(t[1].toLowerCase() + (/hand/i.test(t[2]) ? ':mao' : ':pe'))) pontas.add(o); }
    const conta = new Map(), grupos = new Map(), caminhos = [...ancoras].map(a => subida(c, a));
    for (const L of caminhos) { const raiz = L[L.length - 1]; grupos.set(raiz, (grupos.get(raiz) || 0) + 1); for (const o of L) conta.set(o, (conta.get(o) || 0) + 1); }
    const nos = new Set(), pares = new Map();
    for (const L of caminhos) for (let k = 0; k < L.length; k++) { nos.add(L[k]); if (conta.get(L[k]) === grupos.get(L[L.length - 1])) break; pares.set(L[k], L[k + 1]); }   // para no antecessor comum
    const filhos = new Map(); for (const o of Object.keys(c.juntas)) { const p = paiDe(c, o); if (p) filhos.has(p) ? filhos.get(p).push(o) : filhos.set(p, [o]); }
    const r = { n, ancoras, pontas: [...pontas], nos, pares, filhos }; guardados.set(c, r); return r;
  }
  /* Do osso até encostar no esqueleto de referência. */
  function ate(c, M, n, pares) { for (const o of subida(c, n)) { if (M.nos.has(o)) return; const p = paiDe(c, o); if (p) pares.set(o, p); } }
  /* Do osso A ao B pelo antecessor comum. Sem antecessor comum não há caminho, e nenhuma linha é inventada. */
  function entre(c, a, b, pares) {
    const A = subida(c, a), B = subida(c, b), k = A.findIndex(o => B.includes(o)); if (k < 0) return;
    for (let j = 0; j < k; j++) pares.set(A[j], A[j + 1]); for (let j = 0; j < B.indexOf(A[k]); j++) pares.set(B[j], B[j + 1]);
  }

  /* O que vai à tela no quadro i, sem desenhar: { linhas: [[a, b, forte]], pontos: [[osso, tipo]], trilhas, nome }. */
  function cena(c, i, op) {
    op = op || {}; const M = modelo(c), forte = new Map(), extra = new Map(), marcas = new Map();
    for (const o of M.ancoras) marcas.set(o, 'corpo'); for (const o of M.nos) if (!marcas.has(o)) marcas.set(o, 'meio');
    let vistos = new Set();
    for (const k of Array.isArray(op.curvas) ? op.curvas : []) {
      if (vistos.size >= EXTRAS) break; if (k === op.alvo) continue; const L = ossosDe(c, metrica(c, k)); if (L.length !== 1 || vistos.has(L[0])) continue;
      vistos.add(L[0]); ate(c, M, L[0], extra); marcas.set(L[0], 'curva');
    }
    const m = metrica(c, op.alvo), alvos = ossosDe(c, m);
    if (alvos.length === 1) {
      const [o] = alvos, p = paiDe(c, o); if (p) forte.set(o, p);
      const F = M.filhos.get(o) || []; for (const f of (M.nos.has(o) ? F.filter(x => M.nos.has(x)) : F).slice(0, FILHOS)) forte.set(f, o);
    } else for (let k = 1; k < alvos.length; k++) entre(c, alvos[k - 1], alvos[k], forte);
    for (const o of alvos) ate(c, M, o, extra);
    for (const L of [extra, forte]) for (const [a, b] of L) for (const o of [a, b]) if (!marcas.has(o)) marcas.set(o, 'meio');
    for (const o of alvos) marcas.set(o, 'alvo');
    const fracao = Number.isFinite(op.fracao) ? limite(op.fracao, 0, 1) : 0;
    const posicoes = new Map(), linhas = [], pontos = [];
    for (const [o, tipo] of marcas) {
      const p = ponto(serie(c, o), i, fracao);
      if (p) { posicoes.set(o, p); pontos.push([o, tipo]); }
    }
    const pares = extra.size || forte.size ? new Map([...M.pares, ...extra, ...forte]) : M.pares;
    for (const [a, b] of pares) if (posicoes.has(a) && posicoes.has(b)) linhas.push([a, b, forte.get(a) === b]);
    const rastros = op.trajetoria === true ? (alvos.length ? alvos : M.pontas) : [];
    const janela = rastros.length && op.gradual === true ? recentes(c, i, fracao) : null;
    const trilhas = rastros.map(o => {
      if (!janela) return caminho(c, o);
      const L = serie(c, o);
      return janela.map(({ k, f }) => ponto(L, k, f));
    });
    return { linhas, pontos, posicoes, fracao, rastros, trilhas, janela, nome: alvos.length ? String(m.nome || '') : '', alvos };
  }
  /* O percurso independe do relógio. Cada lacuna conserva seu índice, inclusive nas pontas. */
  function caminho(c, n) { return serie(c, n).map(bom); }

  // O relógio é o do clipe. Tanto o corte de 0,45 s quanto o presente podem cair entre amostras.
  function recentes(c, i, f) {
    const Q = c.quadros, duracao = .45 * c.fps;
    if (!Q || !finito(Q[i]) || !finito(duracao) || duracao <= 0) return [];
    if (!(Q[i + 1] > Q[i])) f = 0;
    const agora = f ? Q[i] + f * (Q[i + 1] - Q[i]) : Q[i], inicio = agora - duracao;
    const janela = [{ k: i, f, peso: 1 }];
    for (let k = f ? i : i - 1; k >= 0; k--) {
      if (!finito(Q[k]) || !(Q[k + 1] > Q[k])) break;
      if (Q[k] <= inicio) {
        janela.push({ k, f: (inicio - Q[k]) / (Q[k + 1] - Q[k]), peso: 0 });
        break;
      }
      janela.push({ k, f: 0, peso: (Q[k] - inicio) / duracao });
    }
    return janela.reverse();
  }

  function gradual(g, R, X, Y, cor, e) {
    // O degradê dentro de cada segmento também cobre clipes com amostras muito espaçadas.
    for (const borda of [true, false]) {
      const tinta = borda ? ESCURO : cor;
      g.lineWidth = (borda ? 5.2 : 3.2) * e;
      for (const L of R.trilhas) for (let k = 1; k < L.length; k++) {
        const a = L[k - 1], b = L[k]; if (!a || !b) continue;
        const x = X(a), y = Y(a), u = X(b), v = Y(b);
        if (x === u && y === v) continue;
        const inicio = R.janela[k - 1].peso, fim = R.janela[k].peso;
        g.globalAlpha = (borda ? .8 : 1) * fim;
        const grad = g.createLinearGradient?.(x, y, u, v);
        if (grad && /^#[0-9a-f]{6}$/i.test(tinta)) {
          grad.addColorStop(0, tinta + Math.round(255 * inicio / fim).toString(16).padStart(2, '0'));
          grad.addColorStop(1, tinta);
          g.strokeStyle = grad;
        } else g.strokeStyle = tinta;
        g.beginPath(); g.moveTo(x, y); g.lineTo(u, v); g.stroke();
      }
    }
  }

  function trajetorias(g, R, i, X, Y, cor, e) {
    if (R.janela) return gradual(g, R, X, Y, cor, e);
    // Cada metade termina ou começa na mesma posição interpolada do marcador.
    // Uma linha contínua por sequência válida, sem unir o fim ao início do clipe.
    const t = i + R.fracao;
    for (const [passou, largura, alfa] of [[false, 1.8, .62], [true, 3.2, 1]]) {
      g.beginPath();
      let temTraco = false;
      for (let j = 0; j < R.trilhas.length; j++) {
        const L = R.trilhas[j], atual = R.posicoes.get(R.rastros[j]);
        const inicio = passou ? 0 : Math.floor(t), fim = passou ? Math.ceil(t) : L.length - 1;
        let ligado = false;
        for (let k = Math.max(0, inicio); k <= fim && k < L.length; k++) {
          const p = (passou ? k > t : k < t) ? atual : L[k];
          if (!p) { ligado = false; continue; }
          if (!ligado) g.moveTo(X(p), Y(p));
          // Uma amostra isolada vira um ponto. Na posição atual já há o marcador.
          if (ligado || (p !== atual && !L[k - 1] && !L[k + 1])) { g.lineTo(X(p), Y(p)); temTraco = true; }
          ligado = true;
        }
      }
      if (!temTraco) continue;
      g.globalAlpha = .8; g.strokeStyle = ESCURO; g.lineWidth = (largura + 2) * e; g.stroke();
      g.globalAlpha = alfa; g.strokeStyle = cor; g.lineWidth = largura * e; g.stroke();
    }
  }

  const MARCAS = [['meio', 1.9, 0], ['corpo', 3.6, 1.9], ['curva', 4.6, 2.3], ['alvo', 7, 3.4]];
  const NOMES = { head: 'Cabeça', neck: 'Pescoço', chest: 'Peito', pelvis: 'Pelve', clavicle: 'Clavícula', shoulder: 'Ombro', elbow: 'Cotovelo', hand: 'Mão', hip: 'Quadril', knee: 'Joelho', foot: 'Pé', toe: 'Dedo do pé' };
  function nomeDoOsso(osso) {
    if (!CORPO.test(osso)) return osso;
    const n = osso.toLowerCase();
    if (n.startsWith('spine')) return ('Coluna ' + n.slice(5)).trim();
    if (!n.includes('_')) return NOMES[n] || osso;
    const parte = n.slice(2).replace(/(upper|lower)$/, ''), lado = n[0] === 'l' ? 'esquerd' : 'direit';
    const trecho = n.endsWith('upper') ? ' (superior)' : n.endsWith('lower') ? ' (inferior)' : '';
    return NOMES[parte] + ' ' + lado + (parte === 'hand' || parte === 'clavicle' ? 'a' : 'o') + trecho;
  }

  function proximo(ponteiro, grupos, atuais, P, X, Y, w, h, e) {
    if (!bom(ponteiro)) return null;
    const [px, py] = ponteiro;
    if (px < 0 || px > w || py < 0 || (h > 0 && py > h)) return null;
    const candidatos = [];
    function tenta(osso, raio) {
      const p = P(osso), x = X(p), y = Y(p), d = Math.hypot(px - x, py - y);
      if (x < 0 || x > w || y < 0 || (h > 0 && y > h) || !(d <= raio * e + 2)) return;
      candidatos.push({ x, y, osso, d, r: raio * e });
    }
    for (const [L, r] of grupos) for (const [n] of L) tenta(n, r + 1.4);
    for (const [n] of atuais) tenta(n, 7.5);
    // Um ponto totalmente coberto por outro pintado depois não pode ganhar pela distância.
    let melhor = null;
    for (let i = candidatos.length - 1; i >= 0; i--) {
      const a = candidatos[i];
      if (melhor && a.d >= melhor.d) continue;
      if (candidatos.some((b, j) => j > i && Math.hypot(b.x - a.x, b.y - a.y) + a.r <= b.r)) continue;
      melhor = a;
    }
    if (!melhor) return null;
    const { x, y, osso } = melhor;
    return { x, y, osso, nome: nomeDoOsso(osso) };
  }

  function desenhar(g, c, i, X, Y, cor, w, op) {
    if (!g || !c || !c.juntas || typeof c.juntas !== 'object') return null;
    op = op || {}; const linhas = op.ligacoes !== false, pontos = op.partes !== false; if (!linhas && !pontos && op.trajetoria !== true) return null;
    const R = cena(c, i, op), P = n => R.posicoes.get(n), caixa = Array.isArray(c.caixa) && c.caixa.length === 4 ? c.caixa : [0, 0, 1, 1], alto = Math.abs(Y([0, caixa[3]]) - Y([0, caixa[1]])), e = limite(alto / 420, .65, 1.25);
    const grupos = pontos ? MARCAS.map(([tipo, r, miolo]) => [R.pontos.filter(x => x[1] === tipo), r, miolo]) : [];
    const atuais = R.rastros.filter(P).map(n => [n]);
    const perto = op.ponteiro ? proximo(op.ponteiro, grupos, atuais, P, X, Y, w, g.canvas?.clientHeight, e) : null;
    cor = cor || CIANO; g.save(); g.lineCap = g.lineJoin = 'round';
    const risca = (L, tinta, l) => { if (!L.length) return; g.strokeStyle = tinta; g.lineWidth = l; g.beginPath(); for (const [a, b] of L) { const p = P(a), q = P(b); g.moveTo(X(p), Y(p)); g.lineTo(X(q), Y(q)); } g.stroke(); };
    const bolas = (L, r, tinta) => { if (!L.length) return; g.fillStyle = tinta; g.beginPath(); for (const [n] of L) { const p = P(n), raio = r + (perto?.osso === n ? 1.3 : 0); g.moveTo(X(p) + raio, Y(p)); g.arc(X(p), Y(p), raio, 0, 2 * Math.PI); } g.fill(); };
    if (R.trilhas.length) trajetorias(g, R, i, X, Y, cor, e);
    g.globalAlpha = 1;
    if (linhas) {
      const calmas = R.linhas.filter(x => !x[2]), fortes = R.linhas.filter(x => x[2]);
      g.globalAlpha = .8; risca(calmas, ESCURO, 4.6 * e); g.globalAlpha = 1; risca(calmas, cor, 2 * e);
      risca(fortes, ESCURO, 8.4 * e); risca(fortes, cor, 5.4 * e); risca(fortes, MARFIM, 1.6 * e);
    }
    for (const [L, r, miolo] of grupos) { bolas(L, (r + 1.4) * e, ESCURO); bolas(L, r * e, cor); if (miolo) bolas(L, miolo * e, MARFIM); }
    if (atuais.length) {
      bolas(atuais, 7.5 * e, ESCURO); bolas(atuais, 6 * e, MARFIM); bolas(atuais, 3.8 * e, cor);
    }
    if (R.nome && (linhas || pontos)) rotulo(g, c, i, X, Y, cor, w, R, caixa, e);
    g.restore();
    return perto;
  }
  /* O nome fica ao lado da figura deste quadro, com um fio até a articulação. Se não couber de lado nenhum, vai para o canto de cima. */
  function rotulo(g, c, i, X, Y, cor, w, R, caixa, e) {
    const n = R.alvos[R.alvos.length - 1], p = R.posicoes.get(n); if (!p) return;
    let a = Infinity, b = -Infinity; for (const L of c.contornos && c.contornos[i] || []) for (const v of L) { a = Math.min(a, v[0]); b = Math.max(b, v[0]); } if (!(b > a)) { a = caixa[0]; b = caixa[2]; }
    g.font = `600 12px ${FONTE}`; let t = R.nome; const teto = Math.max(60, Math.min(190, w - 32)), mede = x => g.measureText(x).width;
    if (mede(t) > teto) {                                          // corta no meio: a última palavra costuma ser o lado
      const u = t.split(' ').pop(), fim = u.length < t.length && mede('… ' + u) < teto * .6 ? '… ' + u : '…'; t = t.slice(0, t.length - (fim.length > 1 ? u.length : 0)).trimEnd();
      while (t.length > 1 && mede(t + fim) > teto) t = t.slice(0, -1); t = t.trimEnd() + fim;
    }
    const l = mede(t) + 16, px = X(p), py = Y(p), dir = X([b, 0]) + 12, esq = X([a, 0]) - 12 - l, cabeD = dir + l <= w - 4, cabeE = esq >= 4;
    const naDir = cabeD && (!cabeE || dir - px <= px - esq - l), fora = cabeD || cabeE, x = fora ? naDir ? dir : esq : 8, y = fora ? Math.max(16, py) : 16;
    if (fora) { const fim = naDir ? x : x + l, ini = px + (naDir ? 1 : -1) * 10 * e; if ((fim - ini) * (naDir ? 1 : -1) > 0) for (const [s, k] of [[ESCURO, 3], [cor, 1]]) { g.strokeStyle = s; g.lineWidth = k; g.beginPath(); g.moveTo(ini, py); g.lineTo(fim, y); g.stroke(); } }
    g.fillStyle = '#0a1016e6'; g.beginPath(); if (g.roundRect) g.roundRect(x, y - 11, l, 22, 4); else g.rect(x, y - 11, l, 22); g.fill();
    g.fillStyle = cor; g.fillRect(naDir || !fora ? x : x + l - 2, y - 11, 2, 22); g.fillStyle = MARFIM; g.textBaseline = 'middle'; g.textAlign = 'left'; g.fillText(t, x + 8, y + .5);
  }
  (typeof window === 'undefined' ? globalThis : window).Ligacoes = { desenhar, cena, modelo, caminho };
})();
