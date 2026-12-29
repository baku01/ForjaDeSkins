/* As medidas na tela: o texto de um valor, as séries que se comparam e a pintura da régua, das curvas e do diagrama de fase. Só desenha no canvas que recebe: não lê painéis, preferências de seleção nem o DOM em volta.
   window.Metricas = { numero, casasDe, valor, delta, angulo, toleranciaAngular, paraDesenho, temLacuna, motivo, escalar, tela, resolucao, apoios, series, criar }
   Uma `vista` diz quem está na tela: { lados, at, ref, letra }. Cada lado é { p, c, letra, cor }: `p` só identifica o painel entre um quadro e outro, `c` é a cena ou null. `at` e `ref` são lados da lista, e `letra` é a do painel ativo.
   criar({ ajustes, relogio, cores, fonte, ajustar, letra, semValor }): `ajustes` é { modo, apoio, camadas: { eventos } }, lido a cada uso; `relogio` é de relogio.js; `ajustar` e `letra`, de palco.js.
   O que não muda com o tempo fica pintado numa chapa, refeita quando a chave dela muda. */
(() => {
  'use strict';
  const MARCA = { defeito: '#f0907e', conferir: '#e8c87a', proposito: '#7f93a8' };
  const colado = u => /^[°%×]/.test(u);
  function numero(v, casas, sinal) {
    const t = Math.abs(v).toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas }), zero = !/[1-9]/.test(t);
    return (zero ? '' : v < 0 ? '−' : sinal ? '+' : '') + t;
  }
  function casasDe(m, curto) { const g = Math.max(Math.abs(m.min), Math.abs(m.max)); if (/^°(\/s)?$/.test(m.unidade)) return curto || g >= 100 ? 0 : 1; return g >= 100 ? 0 : g >= 10 ? (curto ? 0 : 1) : g >= 1 ? 2 : 3; }
  function valor(m, q, curto) {
    const v = m && m.valores[q];
    if (v == null) return null;
    if (m.unidade === '0/1') return v >= .5 ? 'sim' : 'não';
    return numero(v, casasDe(m, curto), m.unidade.includes('/s') && m.min < 0) + (m.unidade ? (colado(m.unidade) ? '' : ' ') + m.unidade : '');
  }
  const presente = m => !!m && (Number.isFinite(m.n) ? m.n > 0 : m.valores.some(Number.isFinite));
  const tela = m => /^cv:/.test(m?.bruto || m?.id) || m?.grupo==='Visão 2D';
  // A classificação vem do produtor. Uma curva sem variação continua sendo uma curva.
  function escalar(m) {
    return !!m && (/^(arco|maximo|resumo:.+|base:.+|peca:\d+:resumo:.+)$/.test(m.bruto || m.id) ||
      ['Clipe inteiro','Resumo do clipe','Resumo por peça','Proporções do corpo'].includes(m.grupo));
  }
  const temMetodo = m => typeof m.metodo === 'string' && !!m.metodo.trim();
  function fonte(m) {
    // _da_malha acrescenta ". NOME. Malha: …; esqueleto: …; animação: …".
    // Só o nome livre fica fora da verificação. Preservar método e procedências.
    if (temMetodo(m) && m.origem.startsWith(m.metodo+'. ')) {
      const i=m.origem.lastIndexOf('. Malha: ');
      if (i>m.metodo.length+2) return m.metodo+m.origem.slice(i);
    }
    return m.origem;
  }
  function resolucao(c) {
    if (!c) return '';
    const px=c.px ?? c.projecao?.px;
    let tamanho=Number.isInteger(px) && px>0 ? px+'×'+px : '';
    for (const im of c.imagens || []) {
      const w=im.naturalWidth ?? im.width, h=im.naturalHeight ?? im.height;
      if (!Number.isInteger(w) || !Number.isInteger(h) || w<=0 || h<=0) return '';
      if (tamanho && tamanho!==w+'×'+h) return '';
      tamanho=w+'×'+h;
    }
    return tamanho;
  }
  function motivoCanal(a,b,s) {
    if (!a.unidade || a.unidade !== b.unidade || /não registrada/.test(a.unidade)) return 'Unidades incompatíveis ou ausentes';
    if (escalar(a)!==escalar(b)) return 'Resumo e curva não são equivalentes';
    if (!a.origem || !b.origem) return 'Origem desconhecida';
    if (temMetodo(a) && temMetodo(b) && a.metodo!==b.metodo) return 'Métodos diferentes';
    if (tela(a) || tela(b)) {
      if (!tela(a) || !tela(b)) return 'Medidas diferentes';
      const vista=s?.ativo?.vista, px=resolucao(s?.ativo);
      if (typeof vista!=='string' || !vista.trim() || /^(desconhecid[ao]|unknown)$/i.test(vista) || vista!==s.referencia?.vista) return 'Vistas diferentes ou desconhecidas';
      if (!px || px!==resolucao(s.referencia)) return 'Resoluções diferentes ou desconhecidas';
    }
    if (a.grupo !== b.grupo || a.lado !== b.lado || a.regiao !== b.regiao || a.osso !== b.osso) return 'Alvos diferentes';
    if ((a.categoria || b.categoria) && a.categoria !== b.categoria) return 'Categorias diferentes ou ausentes';
    const repouso = m => m.grupo === 'Proporções do corpo' && /^(proporcoes:|base:corpos:)/.test(m.bruto || m.id);
    if (s && (!repouso(a) || !repouso(b))) {
      if (s.acaoAtiva && s.acaoReferencia && s.acaoAtiva !== s.acaoReferencia) return 'Ações diferentes';
      if ((!s.acaoAtiva || !s.acaoReferencia || s.acaoAtiva==='outro') && !(a.categoria && a.categoria!=='outro' && a.categoria === b.categoria)) return 'Ação não confirmada';
      if (/medida a [\d.,]+ quadros\/s/.test((a.descricao || '') + (b.descricao || ''))) return 'Ritmo da base divergente';
    }
    const daBase = m => /^base:/.test(m.bruto || m.id) && /^(base: |medido agora nos arquivos .*pela conta)/i.test(m.origem);
    if ([a,b].some(m=>/herdad|incert|outro rig/i.test(fonte(m)) || /herdad|incert|outro rig/i.test(m.metodo))) return 'Fonte incerta';
    const mesmoMetodo = temMetodo(a) && a.metodo === b.metodo;
    if (a.origem !== b.origem && !mesmoMetodo && !(daBase(a) && daBase(b))) return 'Fontes diferentes';
    if ([a,b].some(m => /estimativa/i.test(fonte(m)) && !m.osso)) return 'Eixo incerto';
    if (/^(osso|peca|torcao|vfx):/.test(a.bruto || a.id) && a.nome !== b.nome) return 'Alvos diferentes';
    return '';
  }
  // A decisão é do par inteiro, mesmo ao consultar a diferença de um único eixo na tabela.
  function motivo(a, b, s) {
    if (!a || !b) return a ? 'Só no ativo' : 'Só na referência';
    if (!a.rotacao && !b.rotacao) {
      if (!presente(a) || !presente(b)) return 'Sem amostras válidas';
      return motivoCanal(a, b, s);
    }
    for (let i = 0; i < 4; i++) {
      const x = a.rotacao?.[i], y = b.rotacao?.[i];
      if (!x || !y || x.id !== y.id) return 'Quatérnio incompleto ou incompatível';
      const erro = motivoCanal(x, y, s);
      if (erro) return erro;
    }
    return '';
  }
  // Uma validade por quadro do quarteto, independente do relógio e da presença de outra cena.
  const normasPorRotacao = new WeakMap();
  function normasDe(m) {
    if (!normasPorRotacao.has(m.rotacao)) {
      normasPorRotacao.set(m.rotacao, m.rotacao.find(Boolean).valores.map((_, q) => {
        const v = m.rotacao.map(c => c?.valores[q]);
        const n = v.every(Number.isFinite) ? Math.hypot(...v) : 0;
        return n > 1e-6 && Number.isFinite(n) ? n : 0;
      }));
    }
    return normasPorRotacao.get(m.rotacao);
  }
  function temLacuna(m) {
    return m.rotacao ? normasDe(m).includes(0) : (m.n ?? m.valores.filter(Number.isFinite).length) < m.valores.length;
  }
  function orientacao(m, q) {
    const n = normasDe(m)[q];
    return n ? m.rotacao.map(c => c.valores[q] / n) : null;
  }
  const produto = (a, b) => a.reduce((s, x, i) => s + x * b[i], 0);
  // Oito epsilons na corda unitária cobrem o arredondamento da normalização (cerca de 2e−13 grau).
  const toleranciaAngular = 8 * Number.EPSILON * 360 / Math.PI;
  function angulo(m, q, r, qr) {
    if (!m.rotacao || !r.rotacao || m.rotacao.some((c, i) => !c || c.id !== r.rotacao[i]?.id)) return null;
    const a = orientacao(m, q), b = orientacao(r, qr);
    if (!a || !b) return null;
    // Menor arco entre q e ±r. As cordas dão zero exato para q e −q, mesmo após normalizar.
    const d = Math.hypot(...a.map((x, i) => x - b[i])), s = Math.hypot(...a.map((x, i) => x + b[i]));
    const graus = 4 * Math.atan2(Math.min(d, s), Math.max(d, s)) * 180 / Math.PI;
    return graus <= toleranciaAngular ? 0 : graus;
  }
  const tracos = new WeakMap();
  function paraDesenho(m) {
    if (!m.rotacao) return m;
    if (tracos.has(m)) return tracos.get(m);
    // Escolhe o sinal uma vez por trecho e segue o vizinho mais próximo, inclusive ao cruzar w = 0.
    let anterior = null;
    const v = m.valores.map((x, q) => {
      const a = orientacao(m, q);
      if (!a) { anterior = null; return x; }
      const sinal = (anterior && produto(anterior, a)) || a.reduce((u, z) => Math.abs(z) > Math.abs(u) ? z : u);
      anterior = sinal < 0 ? a.map(z => -z) : a;
      return sinal < 0 ? -x : x;
    });
    let min = Infinity, max = -Infinity;
    for (const x of v) if (x != null) { min = Math.min(min, x); max = Math.max(max, x); }
    // O ponto bruto continua visível quando falta a orientação. Só a linha e a interpolação param.
    const normas = normasDe(m);
    const linha = normas.includes(0) ? v.map((x, q) => normas[q] ? x : null) : v;
    const serie = { valores: v, linha, n: m.n, min, max };
    tracos.set(m, serie);
    return serie;
  }
  function delta(m, q, r, qr, ativo, referencia) {
    if (!m || !r || m.unidade !== r.unidade || m.unidade === '0/1') return null;
    if (m.rotacao || r.rotacao) {
      const s = ativo && referencia && { acaoAtiva: ativo.acao, acaoReferencia: referencia.acao };
      if (motivo(m, r, s)) return null;
      const d = angulo(m, q, r, qr);
      return d == null ? null : numero(d, 1) + '°';
    }
    const a = m.valores[q], b = r.valores[qr];
    return a == null || b == null ? null : numero(a - b, Math.max(casasDe(m), casasDe(r)), true) + (colado(m.unidade) ? m.unidade : m.unidade ? ' ' + m.unidade : '');
  }
  const apoios = c => [...c.metricas.values()].filter(m => /^apoio_/.test(m.id));
  function trechos(c, m) { const r = []; let i = -1; for (let q = 0; q <= c.total; q++) { const s = q < c.total && m.valores[q] >= .5; if (s && i < 0) i = q; if (!s && i >= 0) { r.push([i, q]); i = -1; } } return r; }
  /* Mesma série, mesmo eixo, mesma unidade: o painel ativo manda na unidade, e quem tiver outra não entra. */
  function series({ lados, at }, k) {
    const dono = [at, ...lados].find(l => l && l.c && l.c.metricas.has(k)); if (!dono) return null;
    const u = dono.c.metricas.get(k).unidade, r = [];
    for (const l of lados) {
      const m = l.c && l.c.metricas.get(k);
      if (!m || !m.n || m.unidade !== u) continue;
      const { valores: v, linha = v, min, max } = paraDesenho(m);
      r.push({ ...l, m, v, linha, min, max });
    }
    let a = Math.min(...r.map(s => s.min)), b = Math.max(...r.map(s => s.max)); if (!r.length) { a = 0; b = 1; }
    const f = b - a < 1e-9 ? Math.max(1, Math.abs(b) * .1) : (b - a) * .1;
    return { base: dono.c.metricas.get(k), r, a: a - f, b: b + f, fora: lados.some(l => { const m = l.c && l.c.metricas.get(k); return m && m.unidade !== u; }) };
  }
  const doLado = (S, l) => l ? S.r.find(s => s.p === l.p) : undefined;
  /* O que distingue uma cena de outra para as camadas guardadas. As medidas só entram, nunca mudam. */
  const marcas = new WeakMap(); let marca = 0;
  function marcaDe(c) { if (!c) return '-'; if (!marcas.has(c)) marcas.set(c, ++marca); return marcas.get(c) + ':' + c.metricas.size + ':' + c.eventos.length; }
  function cursor(g, x, y0, y1) { g.strokeStyle = '#010a13'; g.lineWidth = 4; g.beginPath(); g.moveTo(x, y0); g.lineTo(x, y1); g.stroke(); g.strokeStyle = '#fff'; g.lineWidth = 2; g.beginPath(); g.moveTo(x, y0); g.lineTo(x, y1); g.stroke(); }

  function criar({ ajustes, relogio, cores, fonte, ajustar, letra, semValor }) {
    const { alcance, mestre, passoDe, linhaDoTempo, quadroEm, poseEm, pontoEm, lugares } = relogio;
    /* A largura que cabe o maior nome e os maiores valores que podem aparecer. */
    function larguraDosNomes(g, { at, ref }, chaves) {
      let maior = 0;
      for (const k of chaves) {
        const L = [at, ref].map(l => l && l.c && l.c.metricas.get(k)), m = L[0] || L[1]; if (!m) continue; g.font = `600 14px ${fonte}`; let l = g.measureText(m.nome).width; g.font = `600 15px ${fonte}`;
        let v = 0; for (const x of L) if (x) { const c = casasDe(x); v += 20 + Math.max(...[x.min, x.max].map(y => g.measureText(`A  ${numero(y, c, true)}${x.unidade === '0/1' ? '' : ' ' + x.unidade}`).width)); } maior = Math.max(maior, l + 34, v + 24);
      }
      return maior;
    }
    function faixaTempo(c, a, b, f) { const w = (b - a) * passoDe(c); for (const x of lugares(c, a)) f(x, Math.min(1, x + w)); }
    let chapaRegua = null;                                    // faixas de eventos e de apoio, já pintadas. Por quadro só mudam a linha e a marca do quadro
    /* `marcas`: { x de 0 a 1, tipo } dos achados da varredura neste clipe. */
    function regua(tela, vista, { w, H, G, L, marcas = [] }) {
      if (!w) return; const { lados, at, letra: ativa } = vista;
      const c = at && at.c, a = alcance(), q = c ? quadroEm(c, relogio.pos) : 0, x = G + linhaDoTempo() * L, acesos = c && ajustes.camadas.eventos ? c.eventos.map((e, i) => e.inicio <= q && q <= e.fim ? i : '').join('') : '';
      // O número é sempre o da medição. Se faltar a imagem, identifica a pose retida.
      const rotulo = [String(q)];
      if (!relogio.tocando) for (const l of lados) {
        const s = l.c; if (!s || s.quadros.length === s.total) continue;
        const pose = s.quadros[poseEm(s, relogio.pos).i];
        if (pose !== quadroEm(s, relogio.pos)) rotulo.push(l.letra + ' pose q' + pose);
      }
      const nq = rotulo.join(' · ');
      const fixo = [marcaDe(c), acesos, w, H, G, L, a, ajustes.modo, ajustes.camadas.eventos, ajustes.apoio, ativa, devicePixelRatio].join(), chave = fixo + '@' + nq + ',' + x.toFixed(3) + marcas.map(m => m.tipo + m.x.toFixed(4)); if (tela.chave === chave) return; tela.chave = chave;
      if (!chapaRegua || chapaRegua.chave !== fixo) chapaRegua = pintarRegua(chapaRegua, fixo, { w, G, L, H, c, a, q, ativa });
      const g = ajustar(tela, w, H); g.clearRect(0, 0, w, H); g.drawImage(chapaRegua.tela, 0, 0, w, H); if (!a) return; g.textBaseline = 'middle';
      /* A marca do quadro manda: rótulo que encosta nela não entra. */
      g.font = `700 13px ${fonte}`; const lq = Math.min(w, Math.max(26, g.measureText(nq).width + 14)), Xq = Math.max(0, Math.min(w - lq, x - lq / 2));
      g.textAlign = 'left'; for (const r of chapaRegua.rotulos) if (r.x >= Xq + lq + 5 || r.x + r.l <= Xq - 5) letra(g, r.tx, r.x, 10, cores.meio, 12);
      for (const m of marcas) { const X = G + m.x * L; g.fillStyle = MARCA[m.tipo] || cores.meio; g.beginPath(); g.moveTo(X, 12); g.lineTo(X + 4.500, 20); g.lineTo(X - 4.500, 20); g.closePath(); g.fill(); }
      cursor(g, x, 18, H); g.fillStyle = '#f0e6d2'; g.beginPath(); g.roundRect(Xq, 1, lq, 18, 1); g.fill(); g.textAlign = 'center'; letra(g, nq, Xq + lq / 2, 10.5, '#010a13', 13, Math.max(1,lq - 10), 700); g.textAlign = 'left';
    }
    function pintarRegua(velha, chave, { w, G, L, H, c, a, q, ativa }) {
      const tela = velha ? velha.tela : document.createElement('canvas'), g = ajustar(tela, w, H), rotulos = [], evs = ajustes.camadas.eventos, yE = 25, yA = 42; g.clearRect(0, 0, w, H); g.textBaseline = 'middle'; g.textAlign = 'left';
      g.fillStyle = '#0b1f35'; g.fillRect(0, 0, w, 20); if (evs) letra(g, 'Eventos de ' + ativa, 16, yE + 6, cores.meio, 12, G - 26);
      if (a) {
        const fim = ajustes.modo === 'fase' ? 100 : a, bruto = fim / Math.max(2, Math.floor(L / 90)), dez = 10 ** Math.floor(Math.log10(bruto)), un = [1, 2, 5, 10].map(k => k * dez).find(k => k >= bruto); let ate = -1e9; g.font = `400 12px ${fonte}`;
        for (let v = 0; v <= fim + 1e-6; v += un) { const tx = Math.round(v) + (ajustes.modo === 'fase' ? '%' : v ? ' ms' : ''), l = g.measureText(tx).width, x = Math.min(G + v / fim * L - (v ? l / 2 : 0), w - l - 4); if (x < ate + 10) continue; rotulos.push({ tx, x, l }); ate = x + l; }
      }
      if (a && c && evs) {
        let livre = -1; g.fillStyle = '#0b1f35'; g.fillRect(G, yE, L, 13);
        for (const e of c.eventos) { if (/^Apoio /.test(e.nome)) continue; const on = e.inicio <= q && q <= e.fim;
          faixaTempo(c, e.inicio, e.fim + 1, (x, y) => { const X = G + x * L, W = e.aberto ? 2 : Math.max(2, (y - x) * L - 1); g.fillStyle = on ? '#c8aa6e' : e.aberto ? cores.meio : '#3b4a5c'; g.fillRect(X, yE, W, 13); g.font = `12px ${fonte}`; if (X > livre && g.measureText(e.nome).width < W - 8) { letra(g, e.nome, X + 4, yE + 7, on ? '#010a13' : cores.txt, 12); livre = X + W; } }); }
        const S = apoios(c); if (S.length) letra(g, G > 150 ? 'Apoio estimado, esq. e dir.' : 'Apoio E, D', 16, yA + 5, cores.meio, 12, G - 26);
        S.forEach(m => { const y = m.lado === 'direito' ? yA + 6 : yA; for (const [i, j] of trechos(c, m)) faixaTempo(c, i, j, (x, z) => { g.fillStyle = m.lado === ajustes.apoio ? cores.ciano : '#24605f'; g.fillRect(G + x * L, y, Math.max(1, (z - x) * L), 4); }); });
      }
      return { chave, tela, rotulos };
    }
    /* Cada repetição do clipe é um traço à parte: o fim nunca se liga ao começo. O trecho que passa da borda da régua é cortado nela. */
    function curva(g, s, X, Y, cor, l) {
      g.strokeStyle = cor; g.lineWidth = l; g.beginPath(); const V = s.linha, N = s.c.total, rep = lugares(s.c, 0), un = passoDe(s.c), cabe = x => x <= 1 + 1e-9;
      for (const r of rep) { let antes = null; for (let q = 0; q < N; q++) { const v = V[q], x = r + q * un; if (v == null) { antes = null; continue; } if (!cabe(x)) { if (antes) g.lineTo(X(1), Y(antes[1] + (v - antes[1]) * (1 - antes[0]) / (x - antes[0]))); break; } if (antes) g.lineTo(X(x), Y(v)); else g.moveTo(X(x), Y(v)); antes = [x, v]; } }
      g.stroke(); if (s.m.n === N && V === s.v) return;
      g.fillStyle = cor;
      for (const r of rep) for (let q = 0; q < N; q++) {
        const x = r + q * un;
        if (s.v[q] == null || !cabe(x) || (V[q] != null && (V[q - 1] != null || V[q + 1] != null))) continue;
        g.beginPath(); g.arc(X(x), Y(s.v[q]), l * .9, 0, 7); g.fill();
      }
    }
    let chapa = null;                                         // curvas, nomes e escalas já pintados. Por quadro só mudam a linha do tempo, as bolas e os valores
    function curvas(tela, vista, { w, H, G, L, alt, rola, chaves: Ks }) {
      if (!w || !H) return;
      const { lados, at, ref, letra: ativa } = vista, c = at && at.c, Yde = (S, y) => v => y + alt - 9 - (v - S.a) / (S.b - S.a) * (alt - 18), x = G + linhaDoTempo() * L;
      const fixo = [w, H, rola, alt, G, L, ajustes.modo, alcance(), ajustes.apoio, ativa, ref ? ref.letra : '', devicePixelRatio, Ks.join('|'), ...lados.map(l => marcaDe(l.c))].join();
      // A pausa pode mover só a bola da referência, sem mudar a agulha nem os inteiros.
      const vivo = Ks.length ? fixo + '@' + relogio.tocando + ',' + x.toFixed(3) + ',' + lados.map(l => l.c ? quadroEm(l.c, relogio.pos) : '').join() : fixo + '@vazio,' + !!mestre();
      if (tela.chave === vivo) return; tela.chave = vivo;
      if (!Ks.length) { const g = ajustar(tela, w, H); g.clearRect(0, 0, w, H); g.textBaseline = 'middle'; g.textAlign = 'left'; letra(g, mestre() ? 'Nenhuma métrica escolhida. Use Escolher métricas.' : 'As curvas aparecem quando a primeira cena ficar pronta.', 14, H / 2, cores.meio, 13, w - 28); return; }
      if (!chapa || chapa.chave !== fixo) chapa = pintarChapa(chapa, fixo, { Ks, H, alt, G, L, w, rola, vista, c, Yde });
      const g = ajustar(tela, w, H); g.clearRect(0, 0, w, H); g.drawImage(chapa.tela, 0, 0, w, H); g.textBaseline = 'middle'; g.textAlign = 'left';
      for (const { y, S } of chapa.faixas) {
        const Y = Yde(S, y), eu = doLado(S, at), re = doLado(S, ref); cursor(g, x, Math.max(0, y), Math.min(H, y + alt));
        for (const s of [re, eu]) if (s) { const o = pontoEm(s.c, s); if (!o) continue; const bx = G + o.x * L, by = Y(o.v[0]); g.fillStyle = '#010a13'; g.beginPath(); g.arc(bx, by, 6, 0, 7); g.fill(); g.fillStyle = s.cor; g.beginPath(); g.arc(bx, by, 4.5, 0, 7); g.fill(); }
        let xx = 16; for (const [l, s] of [[at, eu], [ref, re]]) { if (!l) continue; const v = s ? valor(s.m, quadroEm(s.c, relogio.pos)) ?? semValor(s.m) : 'não tem'; g.font = `600 15px ${fonte}`; const tx = `${l.letra}  ${v}`, larg = g.measureText(tx).width; letra(g, tx, xx, y + 41, l.cor, 15, Math.max(30, G - xx - 8), 600); xx += larg + 20; }
        if (alt >= 72) { const d = eu && re && delta(eu.m, quadroEm(eu.c, relogio.pos), re.m, quadroEm(re.c, relogio.pos), eu.p, re.p); letra(g, d ? `Diferença ${d}` : S.fora ? 'Há personagem com outra unidade' : '', 16, y + 61, cores.meio, 12, G - 28); }
      }
    }
    function pintarChapa(velha, chave, { Ks, H, alt, G, L, w, rola, vista, c, Yde }) {
      const tela = velha ? velha.tela : document.createElement('canvas'), g = ajustar(tela, w, H), faixas = [], { at, ref } = vista, X = v => G + v * L, sombra = c && ajustes.apoio && apoios(c).find(m => m.lado === ajustes.apoio);
      g.clearRect(0, 0, w, H); g.textBaseline = 'middle'; g.textAlign = 'left'; g.lineJoin = 'round';
      for (let i = Math.floor(rola / alt); i < Ks.length; i++) {
        const y = i * alt - rola; if (y > H) break;
        const S = series(vista, Ks[i]); if (!S) { letra(g, 'Sem dado nesta cena por enquanto', 16, y + 18, cores.meio, 13, w - 32); continue; }      // no meio de uma troca, nenhum painel tem a métrica
        const m = S.base, Y = Yde(S, y), eu = doLado(S, at), re = doLado(S, ref); faixas.push({ y, S });
        g.save(); g.beginPath(); g.rect(0, y, w, alt); g.clip();
        if (sombra) { g.fillStyle = '#ffffff10'; for (const [p, q] of trechos(c, sombra)) faixaTempo(c, p, q, (u, v) => g.fillRect(X(u), y, (v - u) * L, alt)); }
        g.strokeStyle = cores.linha; g.lineWidth = 1; g.beginPath(); g.moveTo(0, Math.round(y) + .5); g.lineTo(w, Math.round(y) + .5); g.stroke();
        if (S.a < 0 && S.b > 0) { g.strokeStyle = '#3a4a5e'; g.setLineDash([3, 4]); g.beginPath(); g.moveTo(G, Y(0)); g.lineTo(G + L, Y(0)); g.stroke(); g.setLineDash([]); }
        for (const s of S.r) if (s !== eu && s !== re) { g.globalAlpha = .55; curva(g, s, X, Y, s.cor, 1.4); g.globalAlpha = 1; }
        for (const s of [re, eu]) if (s) curva(g, s, X, Y, s.cor, 2.4);
        letra(g, m.nome, 16, y + 18, cores.txt, 14, G - 28, 600);
        g.textAlign = 'right'; const k = { ...m, min: S.a, max: S.b }; letra(g, numero(S.b, casasDe(k)), w - 6, y + 11, cores.meio, 12); letra(g, numero(S.a, casasDe(k)), w - 6, y + alt - 9, cores.meio, 12); g.textAlign = 'left';
        g.restore();
      }
      return { chave, tela, faixas };
    }
    let chapaFase = null;
    /* Uma métrica contra a outra. Devolve o que o marcador do painel ativo quer dizer, ou '' se ele não tem dado. null: não há o que desenhar. */
    function fase(tela, vista, { w, H, fx, fy }) {
      const { lados, at, ref: re, letra: ativa } = vista, fixo = [w, H, fx, fy, ajustes.apoio, ativa, re ? re.letra : '', devicePixelRatio, ...lados.map(l => marcaDe(l.c))].join();
      const g = ajustar(tela, w, H); g.clearRect(0, 0, w, H); if (!chapaFase || chapaFase.chave !== fixo) chapaFase = pintarFase(chapaFase, fixo, vista, { w, H, fx, fy }); const { X, Y, px, py } = chapaFase; if (!X || !Y) return null; g.drawImage(chapaFase.tela, 0, 0, w, H);
      function marca(l) {
        const a = doLado(X, l), b = doLado(Y, l), o = a && b && pontoEm(l.c, a, b);
        return o ? [px(o.v[0]), py(o.v[1]), l.cor, a.m, b.m, o.q] : null;
      }
      const r = re && marca(re), a = marca(at);
      for (const z of [r, a]) if (z) { g.fillStyle = '#010a13'; g.beginPath(); g.arc(z[0], z[1], 7, 0, 7); g.fill(); g.fillStyle = z[2]; g.beginPath(); g.arc(z[0], z[1], 5, 0, 7); g.fill(); }
      return a ? `${a[3].nome} ${valor(a[3], a[5])}, ${a[4].nome} ${valor(a[4], a[5])}` : '';
    }
    function pintarFase(velha, chave, vista, { w, H, fx, fy }) {
      const tela = velha ? velha.tela : document.createElement('canvas'), g = ajustar(tela, w, H); g.clearRect(0, 0, w, H);
      const { lados, at, ref: re } = vista, X = series(vista, fx), Y = series(vista, fy); if (!X || !Y) return { chave, tela }; const m = [46, 12, 30, 12], px = v => m[0] + (v - X.a) / (X.b - X.a) * (w - m[0] - m[1]), py = v => H - m[2] - (v - Y.a) / (Y.b - Y.a) * (H - m[2] - m[3]);
      g.strokeStyle = cores.linha; g.lineWidth = 1; g.strokeRect(m[0] + .5, m[3] + .5, w - m[0] - m[1], H - m[2] - m[3]); g.setLineDash([3, 4]); g.strokeStyle = '#3a4a5e'; g.beginPath(); if (X.a < 0 && X.b > 0) { g.moveTo(px(0), m[3]); g.lineTo(px(0), H - m[2]); } if (Y.a < 0 && Y.b > 0) { g.moveTo(m[0], py(0)); g.lineTo(w - m[1], py(0)); } g.stroke(); g.setLineDash([]);
      g.textBaseline = 'middle'; const n = (S, v) => numero(v, casasDe({ ...S.base, min: S.a, max: S.b })); g.textAlign = 'right'; letra(g, n(Y, Y.b), m[0] - 5, m[3] + 6, cores.fraco, 11); letra(g, n(Y, Y.a), m[0] - 5, H - m[2] - 6, cores.fraco, 11); letra(g, n(X, X.b), w - m[1], H - 18, cores.fraco, 11); g.textAlign = 'left'; letra(g, n(X, X.a), m[0], H - 18, cores.fraco, 11); g.textAlign = 'center'; letra(g, X.base.nome, (m[0] + w - m[1]) / 2, H - 9, cores.meio, 11, w - 150);
      const uma = (lado, cor, l) => { const a = doLado(X, lado), b = doLado(Y, lado); if (!a || !b) return; const c = lado.c, ap = l > 1 && lado === at && ajustes.apoio && apoios(c).find(s => s.lado === ajustes.apoio); g.lineWidth = l; g.lineJoin = 'round';
        const lacunas = a.m.n < c.total || b.m.n < c.total || a.linha !== a.v || b.linha !== b.v;
        for (const pinta of ap ? [false, true] : [false]) {
          g.strokeStyle = pinta ? '#f0e6d2' : cor; g.beginPath(); let solto = true;
          for (let q = 0; q < c.total; q++) {
            const u = a.v[q], v = b.v[q];
            if (u == null || v == null || pinta && !(ap.valores[q] >= .5)) { solto = true; continue; }
            const isolado = a.linha[q] == null || b.linha[q] == null;
            if (solto || isolado) g.moveTo(px(u), py(v)); else g.lineTo(px(u), py(v));
            solto = isolado;
            if (!pinta && lacunas) { g.moveTo(px(u) + l, py(v)); g.arc(px(u), py(v), l, 0, 7); g.moveTo(px(u), py(v)); }
          }
          g.stroke();
        }
      };
      for (const l of lados) if (l !== at && l !== re && l.c) uma(l, l.cor + '66', 1); if (re) uma(re, re.cor, 2); uma(at, at.cor, 2);
      return { chave, tela, X, Y, px, py };
    }
    return { larguraDosNomes, regua, curvas, fase };
  }
  window.Metricas = { numero, casasDe, valor, delta, angulo, toleranciaAngular, paraDesenho, temLacuna, motivo, escalar, tela, resolucao, apoios, series, criar };
})();
