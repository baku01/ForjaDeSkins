/* Uma face fixa por painel. O índice i é da imagem, q é do clipe original. */
(() => {
  'use strict';
  const selecoes = new WeakMap();
  const modos = ['calor', 'area', 'forma'];
  const finito = Number.isFinite;
  const formato = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 2 });
  const numero = v => Math.abs(v) >= 10000 || (v && Math.abs(v) < .01)
    ? v.toExponential(1).replace('.', ',') : formato.format(v);
  const percentual = v => finito(v) ? (v > 0 ? '+' : '') + numero(v) + '%' : '—';
  const razao = v => finito(v) ? numero(v) + '×' : '—';
  const rotulo = { calor: 'Eixo', area: 'Δárea', forma: 'Anisotropia' };

  function medida(r) {
    if (!r || !finito(r.s1) || !finito(r.s2) || r.s2 < 0 || r.s1 < r.s2) return null;
    const a = (r.s1 - 1) * 100, b = (r.s2 - 1) * 100;
    if (!finito(a) || !finito(b)) return null;
    // Mesmo limiar de colapso de deformacoes.superficie. A área ainda é mensurável.
    const area = (r.s1 * r.s2 - 1) * 100, forma = r.s2 < 1e-3 ? null : r.s1 / r.s2;
    const eixo = Math.abs(a) >= Math.abs(b) ? 'S1' : 'S2';
    return { a, b, eixo, calor: eixo === 'S1' ? a : b, area, forma };
  }

  function preparar(cena, serie) {
    const q = cena.quadros;
    const ok = Array.isArray(serie) && serie.length === q.length;
    const valores = q.map((_, i) => ok ? medida(serie[i]) : null);
    const picos = { calor: null, area: null, forma: null };
    let validas = 0, escala = 0;
    valores.forEach((v, i) => {
      if (!v) return;
      validas++;
      escala = Math.max(escala, Math.abs(v.calor));
      for (const modo of modos) {
        const pico = picos[modo];
        // Maior desvio em módulo, conservando o sinal e a primeira ocorrência.
        if (finito(v[modo]) && (!pico || Math.abs(v[modo]) > Math.abs(pico.valor)))
          picos[modo] = { i, valor: v[modo], nome: modo === 'calor' ? v.eixo : rotulo[modo] };
      }
    });
    const fim = (cena.total || q[q.length - 1] + 1) - 1;
    const x = i => fim > 0 ? 4 + 232 * q[i] / fim : 120;
    const y = v => escala ? 21 - 17 * (v / escala) : 21;
    return { q, valores, picos, x, y, validas, ok };
  }

  function el(tag, classe, texto) {
    const e = document.createElement(tag);
    e.className = classe;
    if (texto != null) e.textContent = texto;
    return e;
  }
  function svg(tag, atributos) {
    const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [nome, valor] of Object.entries(atributos)) e.setAttribute(nome, String(valor));
    return e;
  }
  function grafico(d) {
    const g = svg('svg', { viewBox: '0 0 240 42', preserveAspectRatio: 'none', 'aria-hidden': true });
    g.append(svg('path', { class: 'df-zero', d: 'M0 21H240' }));
    for (const eixo of ['a', 'b']) {
      let caminho = '';
      d.valores.forEach((v, i) => {
        if (!v) return;
        const x = d.x(i).toFixed(2), y = d.y(v[eixo]).toFixed(2);
        caminho += (d.valores[i-1] ? 'L' : 'M') + x + ' ' + y;
        if (!d.valores[i-1] && !d.valores[i+1]) caminho += 'h0.1';
      });
      g.append(svg('path', { class: 'df-' + eixo, d: caminho }));
    }
    d.ponta = svg('path', { class: 'df-ponta', d: 'M-3 0H3L0 4Z' });
    d.cursor = svg('g', {});
    d.s1 = svg('circle', { class: 'df-a', r: 3.4 });
    d.s2 = svg('circle', { class: 'df-b', r: 2.2 });
    d.cursor.append(svg('path', { class: 'df-agora', d: 'M0 0V42' }), d.s1, d.s2);
    g.append(d.ponta, d.cursor);
    return g;
  }
  function tempo(cena, q) {
    return 'q' + q + (finito(cena.fps) && cena.fps > 0 ? ' · ' + numero(1000 * q / cena.fps) + ' ms' : ' · sem tempo');
  }

  function limpar(p) {
    const d = selecoes.get(p);
    if (!d) return;
    d.caixa.remove();
    selecoes.delete(p);
  }

  function fixar(p, r) {
    limpar(p);
    const obj = p?.modelo?.obj, cena = p?.cena;
    if (!p?.area || !cena?.quadros?.length || !r || !Number.isInteger(r.grupo) || !Number.isInteger(r.triangulo)) return;
    let serie;
    try { serie = obj?.serie?.(r.grupo, r.triangulo); }
    catch { serie = null; } // O painel continua utilizável mesmo sem a série.
    const d = preparar(cena, serie);
    d.cena = cena;
    d.obj = obj;
    const caixa = d.caixa = el('section', 'df-face');
    caixa.setAttribute('aria-label', 'Distorção da face em relação ao repouso. S1 é a maior escala principal e S2 a menor.');
    const topo = el('div', 'df-topo');
    const fechar = el('button', 'df-fechar', '×');
    fechar.type = 'button';
    fechar.setAttribute('aria-label', 'Fechar curva de distorção');
    fechar.onpointerdown = e => e.stopPropagation();
    fechar.onclick = e => { e.stopPropagation(); limpar(p); };
    d.quando = el('span', 'df-quando');
    topo.append(el('strong', '', 'Peça ' + r.grupo + ' · face ' + r.triangulo), d.quando, fechar);
    const eixos = el('div', 'df-eixos');
    d.a = el('b', 'df-a'); d.b = el('b', 'df-b');
    eixos.append(d.a, d.b);
    d.derivadas = el('div', 'df-derivadas');
    d.pico = el('div', 'df-pico');
    const total = cena.total || d.q.length;
    const faltam = d.q.length - d.validas;
    const situacao = !d.ok ? 'Série indisponível' : !d.validas ? 'Sem medidas válidas' :
      d.q.length + (d.q.length === 1 ? ' amostra' : ' amostras') + (total > d.q.length ? ' de ' + total + ' quadros' : '') +
      (faltam ? ' · ' + faltam + ' sem medida' : '');
    caixa.append(topo, grafico(d), eixos, d.derivadas, d.pico, el('small', 'df-cobertura', situacao));
    p.area.append(caixa);
    selecoes.set(p, d);
    atualizar(p, p.modelo?.i, p.modelo?.ver || 'calor');
  }

  function atualizar(p, i, modo) {
    const d = selecoes.get(p);
    if (!d) return;
    if (d.cena !== p.cena || d.obj !== p.modelo?.obj) { limpar(p); return; }
    const esconder = !modos.includes(modo);
    if (d.caixa.hidden !== esconder) d.caixa.hidden = esconder;
    if (d.caixa.hidden) return;
    const baixa = p.h > 0 && p.h < 245;
    if (baixa !== d.baixa) {
      d.baixa = baixa;
      d.caixa.setAttribute('data-baixa', baixa ? 'sim' : 'nao');
    }
    if (d.modo !== modo) {
      d.modo = modo;
      const pico = d.picos[modo];
      d.ponta.setAttribute('visibility', pico ? 'visible' : 'hidden');
      if (pico) d.ponta.setAttribute('transform', 'translate(' + d.x(pico.i) + ' 0)');
      d.pico.textContent = pico ? 'Pico ' + pico.nome + ' ' + (modo === 'forma' ? razao(pico.valor) : percentual(pico.valor)) +
        ' · ' + tempo(d.cena, d.q[pico.i]) : 'Pico indisponível';
    }
    if (d.i === i && Object.hasOwn(d, 'i')) return;
    d.i = i;
    const dentro = Number.isInteger(i) && i >= 0 && i < d.q.length;
    const v = dentro ? d.valores[i] : null;
    d.quando.textContent = dentro ? tempo(d.cena, d.q[i]) : 'Sem quadro';
    d.cursor.setAttribute('visibility', dentro ? 'visible' : 'hidden');
    if (dentro) d.cursor.setAttribute('transform', 'translate(' + d.x(i) + ' 0)');
    for (const ponto of [d.s1,d.s2]) ponto.setAttribute('visibility', v && dentro ? 'visible' : 'hidden');
    if (v) {
      d.s1.setAttribute('cy', d.y(v.a));
      d.s2.setAttribute('cy', d.y(v.b));
    }
    d.a.textContent = 'S1 ' + percentual(v?.a);
    d.b.textContent = 'S2 ' + percentual(v?.b);
    d.derivadas.textContent = !v ? 'Sem medida neste quadro' : 'Δárea ' + percentual(v.area) +
      ' · Anisotropia ' + (v.forma === null ? '— (colapso)' : razao(v.forma));
  }
  window.Distorcao = { fixar, atualizar, limpar };
})();
