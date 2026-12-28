/* Contas do enquadramento, sem DOM. Caixas são [x0, y0, x1, y1] em fração da imagem da cena e valem para o clipe inteiro: nada anda de um quadro para outro.
   window.Enquadramento = { CORPO, meio, corpo, modo, caixa, porMetro, escalas, comum, lugar, corta, aproximar, centrar } */
(() => {
  'use strict';
  const FOLGA = 24, TOPO = 14, MENOR = 20, LEGIVEL = .8, PERTO = 20, CORPO = /^(?:[LR]_(?:Clavicle|Shoulder|Elbow|Hand|Hip|Knee(?:Upper|Lower)?|Foot|Toe)|Head|Neck|Chest|Pelvis|Spine\d*)$/i;
  const guardadas = new WeakMap();
  const serve = K => Array.isArray(K) && K.length === 4 && K.every(Number.isFinite) && K[2] - K[0] > .02 && K[3] - K[1] > .02;
  const dentro = (r, K) => [Math.max(K[0], r[0]), Math.max(K[1], r[1]), Math.min(K[2], r[2]), Math.min(K[3], r[3])];
  /* Por onde passam as articulações do corpo. Menos de seis não descrevem um corpo. */
  function articulacoes(c) {
    const N = Object.keys(c.juntas || {}).filter(n => CORPO.test(n)), r = [Infinity, Infinity, -Infinity, -Infinity]; if (N.length < 6) return null;
    for (const n of N) for (const v of c.juntas[n]) if (v) { r[0] = Math.min(r[0], v[0]); r[1] = Math.min(r[1], v[1]); r[2] = Math.max(r[2], v[0]); r[3] = Math.max(r[3], v[1]); }
    return r.every(Number.isFinite) ? r : null;
  }
  /* O corpo e as trajetórias dele: o `foco` da cena, que é medido na malha. Sem ele, as articulações com folga para a carne em volta. null: a cena não diz onde o corpo está. */
  function corpo(c) {
    if (c.fixo !== undefined) return c.fixo;                // cena girada à mão: o enquadramento é o de antes, e nada pula enquanto ela gira
    const g = guardadas.get(c); if (g && g.juntas === c.juntas && g.foco === c.foco && g.caixa === c.caixa) return g.r;      // as articulações podem chegar depois, com a cena completa
    const J = articulacoes(c), F = serve(c.foco) ? c.foco : null; let r = null;
    if (F) r = J ? [Math.min(F[0], J[0]), Math.min(F[1], J[1]), Math.max(F[2], J[2]), Math.max(F[3], J[3])] : F;
    else if (J) { const f = Math.max(J[2] - J[0], J[3] - J[1]) * .11; r = [J[0] - f, J[1] - f * 1.3, J[2] + f, J[3] + f * .6]; }
    if (r) r = dentro(r, c.caixa); if (!serve(r)) r = null;
    guardadas.set(c, { juntas: c.juntas, foco: c.foco, caixa: c.caixa, r }); return r;
  }
  const cabe = ([x0, y0, x1, y1], w, base) => Math.min(Math.max(1, w - FOLGA) / (x1 - x0), Math.max(1, base - TOPO) / (y1 - y0));
  /* O enquadramento que vale neste painel: 'tudo' ou 'corpo'. No automático é Inteiro, menos quando ele deixaria o corpo com menos de 80% do tamanho que tem em Corpo.
     Só depende do clipe e do tamanho do painel: não muda com o quadro, o zoom nem a escala física. Sem saber onde está o corpo, é Inteiro. */
  function modo(c, escolha, w, base) {
    const K = escolha === 'tudo' ? null : corpo(c); if (!K) return 'tudo';
    return escolha === 'corpo' || cabe(c.caixa, w, base) < LEGIVEL * cabe(K, w, base) ? 'corpo' : 'tudo';
  }
  const caixa = (c, escolha, w, base) => modo(c, escolha, w, base) === 'corpo' ? corpo(c) : c.caixa;
  /* Fração da imagem por metro. 0: a cena não traz a escala do arquivo. */
  const porMetro = c => { const p = c.projecao, f = p && p.px > 0 && p.px_por_m > 0 ? p.px_por_m / p.px : 0; return Number.isFinite(f) ? f : 0; };
  /* Lado da imagem, em pixels, para cada item { caixa, w, base, metro }. Cada um cabe no próprio painel, porque a imagem de cada cena tem uma escala.
     Com `fisica`, e todos com escala, um metro tem o mesmo tamanho em todos, no maior em que todos cabem. `z` multiplica todos. */
  function escalas(L, fisica, z) {
    const meus = L.map(p => Math.max(MENOR, cabe(p.caixa, p.w, p.base)));
    if (!fisica || !L.length || !L.every(p => p.metro > 0)) return { lados: meus.map(v => v * z), porM: 0 };
    const porM = Math.min(...meus.map((v, i) => v * L[i].metro)) * z; return { lados: L.map(p => porM / p.metro), porM };
  }
  const meio = K => [(K[0] + K[2]) / 2, (K[1] + K[3]) / 2];
  /* A mesma câmera para todos os itens { caixa, metro, origem }: a caixa que contém todas, medida do pé da cena, na fração de imagem de cada um. null com um só, ou se falta a escala ou a origem de alguém. */
  function comum(L) {
    if (L.length < 2 || !L.every(p => p.metro > 0 && p.origem && p.origem.every(Number.isFinite))) return null;
    const U = [0, 1, 2, 3].map(k => Math[k < 2 ? 'min' : 'max'](...L.map(p => (p.caixa[k] - p.origem[k % 2]) / p.metro))); return L.map(p => U.map((v, k) => p.origem[k % 2] + v * p.metro));
  }
  /* Canto da imagem na tela. A figura apoia no chão e fica centrada; com zoom, `pivo` não sai do lugar: o meio dela ou a junta que o zoom segue. */
  function lugar(K, w, base, lado, lente, pivo = meio(K)) {
    const [mx, my] = meio(K), oy = base - (K[3] - my) * lado / lente.z - pivo[1] * lado + lente.y;
    return { ox: w / 2 - pivo[0] * lado + lente.x, oy, mx, chao: oy + K[3] * lado };
  }
  /* Alguma parte do clipe passa da borda do painel? */
  const corta = (c, { ox, oy }, lado, w, h) => ox + c.caixa[0] * lado < -1 || oy + c.caixa[1] * lado < -1 || ox + c.caixa[2] * lado > w + 1 || oy + c.caixa[3] * lado > h + 1;
  /* `dx`, `dy`: do pivô na tela ao ponto que não deve sair do lugar. Sem eles, é o meio do painel. */
  function aproximar(lente, k, dx = -lente.x, dy = -lente.y) { const z = Math.max(.5, Math.min(PERTO, lente.z * k)), r = z / lente.z; lente.z = z; lente.x += dx * (1 - r); lente.y += dy * (1 - r); }
  function centrar(lente) { lente.z = 1; lente.x = lente.y = 0; lente.osso = ''; }
  window.Enquadramento = { CORPO, meio, corpo, modo, caixa, porMetro, escalas, comum, lugar, corta, aproximar, centrar };
})();
