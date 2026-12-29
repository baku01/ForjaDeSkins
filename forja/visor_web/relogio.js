/* O relógio do Visor: onde o tempo está, o que isso quer dizer em cada cena e o único requestAnimationFrame da página. Não conhece o DOM.
   `pos` vai de 0 a 1 no trecho da régua.
   window.Relogio.criar({
     ajustes,              { modo: 'fase' | 'ms', vel, repetir }, lido a cada uso
     ativa, prontas,       () => cena do painel ativo ou nada; () => cenas à vista, na ordem dos painéis
     parado,               true: começa fora da vista, sem desenhar nem tocar
     montar, medir,        o que refazer antes do próximo desenho, quando pedido por remontar() ou remedir()
     desenhar, aoTocar     a pintura da pose; aviso de tocar (true) ou pausar (false)
   }) */
(() => {
  'use strict';
  function criar({ ajustes, ativa, prontas, parado, montar, medir, desenhar, aoTocar }) {
    let pos = 0, tocando = false, antes = 0, pedido = 0, erroVisto = '';
    const duracao = c => c.total / c.fps * 1000;
    function mestre() { return ativa() || prontas()[0] || null; }
    function alcance() {                                     // ms que a régua cobre
      if (ajustes.modo === 'fase') { const c = mestre(); return c ? duracao(c) : 0; }
      return Math.max(0, ...prontas().map(duracao));
    }
    /* Pausado, todos os lados partem do início do quadro do ativo, inclusive em outra volta. */
    const passoDe = c => ajustes.modo === 'fase' ? 1 / c.total : 1000 / c.fps / alcance();
    const noInstante = (c, x) => x / passoDe(c);
    const inteiro = f => Math.floor(f + 1e-6);
    function linhaDoTempo(x = pos) {
      if (tocando) return x;
      const c = mestre(); if (!c) return x;
      const passo = passoDe(c);
      return inteiro(x / passo) * passo;
    }
    function quadroEm(c, x) {
      const n = inteiro(noInstante(c, linhaDoTempo(x)));
      return ((n % c.total) + c.total) % c.total;
    }
    /* O índice da pose é da cena amostrada. A fração usa a mesma volta que o quadro inteiro. */
    function poseEm(c, x) {
      const f = noInstante(c, linhaDoTempo(x)), n = inteiro(f), q = n % c.total, Q = c.quadros;
      let i = 0; while (i + 1 < Q.length && Q[i + 1] <= q) i++;
      if (!tocando || i + 1 >= Q.length) return { i, fr: 0 };
      const fase = (q - Q[i] + Math.max(0, f - n)) / (Q[i + 1] - Q[i]);
      return { i, fr: Math.floor(Math.max(0, Math.min(.999, fase)) * 64) / 64 };
    }
    /* Cada série é um vetor ou { v, linha }. O marcador usa a amostra disponível em v.
       Só anda até a seguinte se a linha ligar as duas em todos os eixos. */
    function pontoEm(c, ...series) {
      const f = noInstante(c, linhaDoTempo()), n = inteiro(f), q = n % c.total;
      const valores = series.map(s => s.v ?? s);
      if (valores.some(V => V[q] == null)) return null;
      const ligado = s => { const V = s.linha ?? s; return V[q] != null && V[q + 1] != null; };
      const fr = tocando && q + 1 < c.total && series.every(ligado) ? Math.max(0, f - n) : 0;
      return { q, x: (n + fr) * passoDe(c), v: valores.map(V => fr ? V[q] + (V[q + 1] - V[q]) * fr : V[q]) };
    }
    /* Onde o quadro q cai na régua. Em ms o clipe curto se repete, então pode haver mais de um lugar. */
    function lugares(c, q) {
      if (ajustes.modo === 'fase') return [q / c.total];
      const r = [], a = alcance(); for (let k = 0; (k * c.total + q) / c.fps * 1000 < a - 1e-6 && k < 200; k++) r.push((k * c.total + q) / c.fps * 1000 / a);
      return r;
    }
    function irPara(x) { pos = linhaDoTempo(Math.max(0, Math.min(1 - 1e-6, x))); redesenhar(); }
    function passo(n) {
      const c = mestre(); if (!c) return; tocar(false);
      const passo = passoDe(c), k = Math.max(1, Math.ceil(1 / passo - 1e-6));
      irPara(((inteiro(pos / passo) + n) % k + k) % k * passo);
    }
    function tocar(v) {
      if (v && !mestre()) return;
      if (v && !ajustes.repetir && pos > .995) pos = 0;
      tocando = v; if (!v) pos = linhaDoTempo();
      antes = 0; aoTocar(v); redesenhar();
    }
    // Em pausa, agrupa interações locais. Um desenho completo sempre tem precedência.
    const locais = new Set();
    /* Fora da vista, o palco não desenha nem toca. Ao voltar, mede de novo e segue da mesma pose. */
    let oculto = parado, remedir = false, remontar = false;
    function mostrar(v) { if (oculto === !v) return; oculto = !v; antes = 0; if (v) { remedir = true; redesenhar(); } }
    function redesenhar() { locais.clear(); if (oculto) return; if (!pedido) pedido = requestAnimationFrame(quadro); }
    function atualizarLocal(alvo) {
      if (oculto || pedido && !locais.size) return;
      locais.add(alvo);
      if (!pedido) pedido = requestAnimationFrame(quadro);
    }
    let ultimoQuadro = -1e9;
    function quadro(t) {
      pedido = 0; if (oculto) return;
      // Uma troca também mede a tela. O RAF do relógio compõe a pose uma única vez.
      if (remontar) {
        remontar = remedir = false;
        try { montar(); }
        catch (x) { if (tocando) redesenhar(); throw x; }
      } else if (remedir) { remedir = false; medir(); }
      if (locais.size) {
        const alvos = [...locais]; locais.clear();
        if (!tocando) {
          try { for (const atualizar of alvos) atualizar(); }
          catch (x) { console.error(x); redesenhar(); }
          return;
        }
      }
      if (tocando) {
        if (t - ultimoQuadro < 11.5) return redesenhar();      // em telas de 120 Hz, um quadro sim, outro não: o olho não vê, e a máquina agradece
        ultimoQuadro = t;
        const a = alcance();
        if (a && antes) { pos += Math.min(100, t - antes) * ajustes.vel / a; if (pos >= 1) { if (ajustes.repetir) pos %= 1; else { pos = 1 - 1e-6; tocar(false); } } }
        antes = t;
      }
      /* Um erro de desenho não para a reprodução. */
      try { desenhar(); } catch (x) { if (String(x) !== erroVisto) { erroVisto = String(x); console.error(x); } }
      if (tocando) redesenhar();
    }
    return {
      get pos() { return pos; }, set pos(x) { pos = x; }, get tocando() { return tocando; }, get oculto() { return oculto; },
      duracao, alcance, mestre, passoDe, linhaDoTempo, quadroEm, poseEm, pontoEm, lugares, irPara, passo, tocar, redesenhar, atualizarLocal, mostrar,
      remontar() { remontar = true; redesenhar(); }, remedir() { remedir = true; redesenhar(); }
    };
  }
  window.Relogio = { criar };
})();
