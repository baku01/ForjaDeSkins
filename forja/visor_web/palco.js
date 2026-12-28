/* A pintura do palco em canvas 2D: fundo, grade, rastro, coluna, vertical, contornos e barra de metro. Só desenha o que recebe: não lê preferências nem o relógio.
   window.Palco = { ajustar, vista, meio, dorso, criar }
   criar({ cores, fonte }) devolve os pincéis. `T` é de vista(): onde a imagem da cena está no canvas. `p` guarda o que não precisa ser refeito a cada pose, em p.fundo e p.trilho. */
(() => {
  'use strict';
  const SOME = .45;                                         // segundos do clipe que o rastro gradual leva para sumir, como em ligacoes.js
  /* Tela na densidade do aparelho, até 2, com o traço em pixels de CSS. */
  function ajustar(tela, w, hh) {
    const d = Math.min(2, devicePixelRatio || 1), W = Math.round(w * d), H = Math.round(hh * d);
    if (tela.width !== W || tela.height !== H) { tela.width = W; tela.height = H; }
    const g = tela.getContext('2d'); g.setTransform(d, 0, 0, d, 0, 0); return g;
  }
  const meio = (a, b, f) => f && a && b ? [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f] : a;
  /* Da fração da imagem para o canvas. */
  const vista = (ox, oy, zoom) => ({ ox, oy, zoom, X: v => ox + v[0] * zoom, Y: v => oy + v[1] * zoom });
  /* A coluna na amostra i, andada `fr` até a seguinte quando as duas têm os mesmos pontos. */
  function dorso(c, i, fr) { const a = c.eixos[i], b = c.eixos[i + 1]; return fr && a && b && a.length === b.length ? a.map((v, j) => meio(v, b[j], fr)) : a; }
  function traco(g, { X, Y }, e, cor, l) { g.strokeStyle = cor; g.lineWidth = l; g.beginPath(); e.forEach((v, k) => k ? g.lineTo(X(v), Y(v)) : g.moveTo(X(v), Y(v))); g.stroke(); }
  /* Fundo, grade e chão não mudam com o tempo: pintados uma vez por tamanho, zoom e luz. */
  function fundo(p, w, H, base, zoom, chao, [claro, escuro], grade) {
    const chave = [w, H, base, zoom, chao, claro, grade, devicePixelRatio].join(); if (p.fundo && p.fundo.chave === chave) return p.fundo.tela;
    const tela = p.fundo ? p.fundo.tela : document.createElement('canvas'), g = ajustar(tela, w, H), cx = w / 2; p.fundo = { chave, tela };
    const f = g.createRadialGradient(cx, base * .6, 10, cx, base * .6, Math.max(w, H) * .75); f.addColorStop(0, claro); f.addColorStop(1, escuro);
    g.fillStyle = f; g.fillRect(0, 0, w, H); if (!grade) return tela;
    const u = Math.max(18, (zoom || Math.min(w, H)) * .1);
    g.lineWidth = 1; g.strokeStyle = '#ffffff12'; g.beginPath();
    for (let x = cx % u; x < w; x += u) { g.moveTo(Math.round(x) + .5, 0); g.lineTo(Math.round(x) + .5, chao ? base : H); }
    for (let y = chao ? base - u : base % u + Math.floor((H - base % u) / u) * u; y > 0; y -= u) { g.moveTo(0, Math.round(y) + .5); g.lineTo(w, Math.round(y) + .5); }
    g.stroke();
    if (chao) { g.fillStyle = '#00000024'; g.fillRect(0, base, w, H - base); g.strokeStyle = '#ffffff50'; g.beginPath(); g.moveTo(0, Math.round(base) + .5); g.lineTo(w, Math.round(base) + .5); g.stroke(); }
    return tela;
  }
  /* O chão em câmera inclinada: a grade de z = 0 a cada meio metro, em volta do pé da cena. Uma linha só faria parecer enterrado o pé que está mais à frente. `d`: o deslocamento da câmera neste quadro. */
  function piso(g, T, M, d) {
    const em = (x, y) => [0, 1].map(e => M[e][0] * x + M[e][1] * y + M[e][3] + d[e]); g.strokeStyle = '#ffffff3a'; g.lineWidth = 1; g.beginPath();
    for (let k = -3; k <= 3; k++) for (const [a, b] of [[em(k / 2, -1.5), em(k / 2, 1.5)], [em(-1.5, k / 2), em(1.5, k / 2)]]) { g.moveTo(T.X(a), T.Y(a)); g.lineTo(T.X(b), T.Y(b)); }
    g.stroke();
  }
  const pontasDe = new WeakMap();                           // as duas pontas do dorso em cada amostra, por cena
  function pontas(c) { let r = pontasDe.get(c); if (!r) pontasDe.set(c, r = [L => L[0], L => L[L.length - 1]].map(f => [f, c.eixos.map(L => L ? f(L) : null)])); return r; }
  /* O rastro fixo guardado em caminhos na tela: o inteiro não muda, e o que passou só cresce uma amostra. Refaz quando o enquadramento muda ou o clipe recomeça. */
  function rastroDe(p, c, { ox, oy, zoom }, i) {
    const chave = [ox, oy, zoom].join(); let R = p.trilho; if (!R || R.c !== c || R.chave !== chave) R = p.trilho = { c, chave, L: pontas(c).map(([, P]) => ({ P, todo: segue(new Path2D(), P, 0, P.length - 1), foi: null, ate: -1 })) };
    function segue(d, P, de, ate) { for (let k = de; k <= ate; k++) if (P[k]) d[k && P[k - 1] ? 'lineTo' : 'moveTo'](ox + P[k][0] * zoom, oy + P[k][1] * zoom); return d; }
    for (const x of R.L) { if (!x.foi || i < x.ate) { x.foi = new Path2D(); x.ate = -1; } if (i > x.ate) { segue(x.foi, x.P, x.ate + 1, i); x.ate = i; } }
    return R.L;
  }

  function criar({ cores, fonte }) {
    function letra(g, t, x, y, cor, tam, max, peso) { g.fillStyle = cor; g.font = `${peso || 400} ${tam || 12}px ${fonte}`; t = String(t); if (max && g.measureText(t).width > max) { while (t.length > 1 && g.measureText(t + '…').width > max) t = t.slice(0, -1); t += '…'; } g.fillText(t, x, y); }
    function metro(g, w, H, porM) {
      const m = [2, 1, .5, .25, .1].find(x => x * porM <= w * .3) || .1, l = m * porM, x = 12, y = H - 12;
      for (const [cor, e] of [['#010a13', 4], ['#f0e6d2', 1.6]]) { g.strokeStyle = cor; g.lineWidth = e; g.beginPath(); g.moveTo(x, y - 4); g.lineTo(x, y); g.lineTo(x + l, y); g.lineTo(x + l, y - 4); g.stroke(); }
      g.textBaseline = 'middle'; g.textAlign = 'left'; letra(g, m.toLocaleString('pt-BR') + ' m', x + 4, y - 9, '#f0e6d2', 11, 0, 600);
    }
    function rastro(g, T, p, c, i, fr, e, gradual) {
      const { X, Y } = T;
      /* Fixo: o caminho inteiro das duas pontas do dorso fica à vista, claro o que falta e cheio o que passou. Gradual: só o fim, que some com a idade. Nenhum dos dois traz o fim do clipe para o começo. */
      const Q = c.quadros, agora = Q[i] + (fr ? (Q[i + 1] - Q[i]) * fr : 0), some = k => Math.max(0, 1 - (agora - k) / c.fps / SOME);
      for (let k = 5; k > 0; k--) { const r = i - k >= 0 && c.eixos[i - k]; if (r && some(Q[i - k])) { g.globalAlpha = gradual ? .4 * some(Q[i - k]) : .4 - k * .06; traco(g, T, r, cores.ambar, 1.5); } }
      const fixo = gradual ? null : rastroDe(p, c, T, i);
      for (const [n, [ponta, P]] of pontas(c).entries()) {
        const aqui = e ? ponta(e) : null, risco = (L, cor, l, a) => { g.globalAlpha = a; g.strokeStyle = cor; g.lineWidth = l; g.beginPath(); let solto = true; for (const v of L) { if (!v) solto = true; else { solto ? g.moveTo(X(v), Y(v)) : g.lineTo(X(v), Y(v)); solto = false; } } g.stroke(); };
        if (gradual) { const foi = [...P.slice(0, i + 1), aqui]; for (let k = 1; k <= i + (fr > 0); k++) { const a = some(k <= i ? Q[k] : agora); if (a && foi[k] && foi[k - 1]) { risco([foi[k - 1], foi[k]], '#010a13', 5, .6 * a); risco([foi[k - 1], foi[k]], cores.ambar, 2.8, a); } } }
        else {
          const { todo } = fixo[n]; let { foi } = fixo[n]; if (fr && aqui) { foi = new Path2D(foi); foi[P[i] ? 'lineTo' : 'moveTo'](X(aqui), Y(aqui)); }
          for (const [d, cor, l, a] of [[todo, '#010a13', 3.4, .5], [todo, '#f0e6d2', 1.3, .6], [foi, '#010a13', 5, .6], [foi, cores.ambar, 2.8, 1]]) { g.globalAlpha = a; g.strokeStyle = cor; g.lineWidth = l; g.stroke(d); }
        }
        if (aqui) for (const [cor, r] of [['#010a13', 5.4], [cores.ambar, 4], ['#f0e6d2', 1.7]]) { g.globalAlpha = 1; g.fillStyle = cor; g.beginPath(); g.arc(X(aqui), Y(aqui), r, 0, 7); g.fill(); }
      }
    }
    /* A vertical que sobe da bacia, do tamanho da coluna. */
    function vertical(g, T, e) { let L = 0; for (let k = 1; k < e.length; k++) L += Math.hypot(e[k][0] - e[k - 1][0], e[k][1] - e[k - 1][1]); g.lineCap = 'butt'; traco(g, T, [e[0], [e[0][0], e[0][1] - L]], cores.ciano, 1.5); g.lineCap = 'round'; }
    function eixo(g, T, e) { const { X, Y } = T, l = Math.max(3, Math.min(6, T.zoom * .011)); traco(g, T, e, '#010a13a0', l + 2.5); traco(g, T, e, cores.ambar, l); g.fillStyle = '#f0e6d2'; for (const v of e) { g.beginPath(); g.arc(X(v), Y(v), l * .45, 0, 7); g.fill(); } }
    function contornos(g, { X, Y }, linhas, cor0) { for (const [cor, l] of [['#010a13b0', 4], [cor0, 1.8]]) { g.strokeStyle = cor; g.lineWidth = l; g.beginPath(); for (const L of linhas) { L.forEach((v, k) => k ? g.lineTo(X(v), Y(v)) : g.moveTo(X(v), Y(v))); if (L.length > 2) g.closePath(); } g.stroke(); } }
    return { letra, metro, fundo, piso, rastro, vertical, eixo, contornos };
  }
  window.Palco = { ajustar, vista, meio, dorso, criar };
})();
