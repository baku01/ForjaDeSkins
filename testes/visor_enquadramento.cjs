// node testes/visor_enquadramento.cjs — contas do enquadramento, sem DOM.
const assert = require('node:assert/strict');
const codigo = require('node:fs').readFileSync(require.resolve('../forja/visor_web/enquadramento.js'), 'utf8'), window = {};
new Function('window', codigo)(window);
const Q = window.Enquadramento, perto = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} não é ${b}`);
const NOMES = ['Head', 'Pelvis', 'Spine1', 'L_Hand', 'R_Hand', 'L_Foot', 'R_Foot'], anda = (x, y) => [[x, y], [x + .1, y], null];
const cena = mais => ({ caixa: [.04, .08, .96, .96], projecao: { px: 440, px_por_m: 57.2 }, ...mais });
const juntas = Object.fromEntries(NOMES.map((n, i) => [n, anda(.5 + i * .02, .2 + i * .03)]));
// Inteiro é a caixa da cena, sem filtro. Corpo é o foco mais as trajetórias, dentro dela.
let c = cena({ foco: [.55, .1, .9, .3], juntas: { ...juntas, Dagger: anda(.05, .95) } });
assert.equal(Q.caixa(c, 'tudo'), c.caixa); assert.deepEqual(Q.caixa(c, 'corpo').map(v => +v.toFixed(6)), [.5, .1, .9, .38]);
assert.equal(Q.corpo(c), Q.corpo(c), 'a mesma caixa em todos os quadros');
// Sem foco, articulações com folga. Sem as duas, Inteiro. As que chegam depois valem.
c = cena({ juntas }); const B = Q.corpo(c); assert.ok(B[0] < .5 && B[1] < .2 && B[2] > .72 && B[3] > .38);
c = cena({ juntas: null }); assert.equal(Q.corpo(c), null); assert.equal(Q.caixa(c, 'corpo'), c.caixa); c.juntas = juntas; assert.ok(Q.corpo(c));
c = cena({ juntas: { Head: anda(.5, .5) }, foco: [0, 0, NaN, 1] }); assert.equal(Q.corpo(c), null);
// Cada um cabe no próprio painel. Escala física iguala o metro, e o zoom multiplica os dois casos.
const L = [{ caixa: [.04, .08, .96, .96], w: 585, base: 570, metro: .13 }, { caixa: [.3, .1, .7, .5], w: 400, base: 570, metro: .216 }];
let r = Q.escalas(L, false, 1); perto(r.lados[0], 561 / .92); perto(r.lados[1], 376 / .4); assert.equal(r.porM, 0);
const f = Q.escalas(L, true, 1); perto(f.lados[0] * .13, f.lados[1] * .216); perto(f.porM, f.lados[0] * .13); f.lados.forEach((v, i) => assert.ok(v <= r.lados[i] + 1e-9)); assert.ok(f.lados.some((v, i) => Math.abs(v - r.lados[i]) < 1e-9), 'no maior em que todos cabem');
for (const fisica of [false, true]) Q.escalas(L, fisica, 2).lados.forEach((v, i) => perto(v, Q.escalas(L, fisica, 1).lados[i] * 2));
assert.equal(Q.escalas([L[0], { ...L[1], metro: 0 }], true, 1).porM, 0, 'sem a escala de um, não há física'); assert.deepEqual(Q.escalas([], true, 1), { lados: [], porM: 0 });
// Automático: Inteiro, menos quando o corpo ficaria com menos de 80% do tamanho que tem em Corpo. Números do Spell3 em Lado esquerdo girado, palco de 586 x 610.
{
const W = 586, H = 610, B = H - H * .05, spell = (caixa, foco, corpo, px_por_m) => { const c = cena({ caixa, foco, juntas, projecao: { px: 440, px_por_m } }), [x0, y0, x1, y1] = foco; c.juntas = Object.fromEntries(NOMES.map((n, i) => [n, [[i % 2 ? x0 + .04 : x1 - .04, i % 3 ? y0 + .04 : y1 - .04]]])); return Object.assign(c, { q17: corpo }); };
const longe = spell([.04, .635, .96, .96], [.046, .635, .505, .96], [.137, .643, .396, .941], 59.4), perto1 = spell([.04, .078, .96, .96], [.04, .078, .745, .96], [.182, .2, .542, .908], 98.1);
const alto = (c, escolha, fisica = false, z = 1) => { const L = [longe, perto1].map(p => ({ caixa: Q.caixa(p, escolha, W, B), w: W, base: B, metro: Q.porMetro(p) })), i = c === longe ? 0 : 1, lado = Q.escalas(L, fisica, z).lados[i], em = Q.lugar(L[i].caixa, W, B, lado, { z, x: 0, y: 0 }); return { lado, em, px: (c.q17[3] - c.q17[1]) * lado, dentro: em.ox + c.q17[0] * lado >= 0 && em.ox + c.q17[2] * lado <= W && em.oy + c.q17[1] * lado >= 0 && em.oy + c.q17[3] * lado <= H, corta: Q.corta(c, em, lado, W, H) }; };
assert.equal(Q.modo(longe, 'auto', W, B), 'corpo'); assert.equal(Q.modo(perto1, 'auto', W, B), 'tudo');
{ const a = alto(longe, 'auto'), t = alto(longe, 'tudo'), v = alto(perto1, 'auto'); assert.ok(a.px > t.px * 1.9 && a.px > H * .55 && a.dentro && a.corta, `q17: ${t.px} para ${a.px}`); assert.ok(!t.corta && !v.corta && v.dentro); assert.equal(v.lado, alto(perto1, 'tudo').lado); }
for (const escolha of ['auto', 'tudo', 'corpo']) { const a = alto(longe, escolha, true), v = alto(perto1, escolha, true); perto(a.lado * Q.porMetro(longe), v.lado * Q.porMetro(perto1)); perto(alto(longe, escolha, true, 2).lado, a.lado * 2); }
assert.equal(Q.modo(longe, 'tudo', W, B), 'tudo', 'a escolha manual vale'); assert.equal(Q.modo(perto1, 'corpo', W, B), 'corpo');
const larg = l => Q.modo(cena({ caixa: [0, .4, 1, .6], foco: [.5 - l / 2, .4, .5 + l / 2, .6], juntas: null }), 'auto', W, B); assert.deepEqual([larg(.79), larg(.81)], ['corpo', 'tudo'], 'o limite é 80%');
assert.equal(Q.modo({ ...longe, foco: null }, 'auto', W, B), 'corpo', 'sem foco, pelas articulações'); const nada = { ...longe, foco: undefined, juntas: null }; for (const e of ['auto', 'tudo', 'corpo']) assert.equal(Q.caixa(nada, e, W, B), nada.caixa, 'sem as duas, Inteiro');
}
// Lugar: cabe, centrado e no chão. O meio não anda com o zoom. Recentralizar desfaz tudo.
const lente = { z: 1, x: 0, y: 0 }, em = () => { const lado = Q.escalas([L[0]], false, lente.z).lados[0], p = Q.lugar(L[0].caixa, 585, 570, lado, lente); return { ...p, meio: [p.ox + .5 * lado, p.oy + .52 * lado], x0: p.ox + .04 * lado, x1: p.ox + .96 * lado, y0: p.oy + .08 * lado }; };
const casa = em(); assert.ok(casa.x0 >= 0 && casa.x1 <= 585 && casa.y0 >= 0); perto(casa.chao, 570); perto(casa.x0, 585 - casa.x1);
Q.aproximar(lente, 1.5); em().meio.forEach((v, i) => perto(v, casa.meio[i])); lente.x = 80; lente.y = -30; Q.aproximar(lente, 2); perto(lente.x, 160); Q.aproximar(lente, 99); assert.equal(lente.z, 20); Q.centrar(lente); assert.deepEqual(em(), casa);
// O ponto sob o ponteiro não sai do lugar, em zoom nenhum: aproximar no pé mostra o pé.
{ const K = L[0].caixa, m = [(K[0] + K[2]) / 2, (K[1] + K[3]) / 2], pe = [.8, .93], tela = () => { const e = em(), lado = Q.escalas([L[0]], false, lente.z).lados[0]; return [e.ox + pe[0] * lado, e.oy + pe[1] * lado, e, lado]; };
  const [x, y] = tela(); for (const k of [1.3, 1.3, 2, 4, .5, 1.7]) { const [, , e, lado] = tela(); Q.aproximar(lente, k, x - e.ox - m[0] * lado, y - e.oy - m[1] * lado); const d = tela(); assert.ok(Math.hypot(d[0] - x, d[1] - y) < 1e-6, `andou para ${d.slice(0, 2)}`); } Q.centrar(lente); }
console.log('Enquadramento OK · automático, inteiro, corpo, trajetórias, painel, escala física, zoom e recentralizar');
