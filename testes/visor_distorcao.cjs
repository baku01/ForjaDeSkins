// node testes/visor_distorcao.cjs — só contrato, contas e desenho vetorial em memória.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

class No {
  constructor(tag) {
    this.tag = tag;
    this.children = [];
    this.attrs = {};
  }
  append(...filhos) {
    for (const filho of filhos) {
      filho.pai = this;
      this.children.push(filho);
    }
  }
  remove() { this.pai.children.splice(this.pai.children.indexOf(this), 1); }
  setAttribute(k, v) {
    assert.doesNotMatch(String(v), /NaN|Infinity|undefined/);
    this.attrs[k] = String(v);
  }
  achar(classe) {
    if (this.className === classe || this.attrs.class === classe) return this;
    for (const filho of this.children) {
      const r = filho.achar(classe);
      if (r) return r;
    }
  }
}

const janela = {};
const document = { createElement: tag => new No(tag), createElementNS: (_, tag) => new No(tag) };
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../forja/visor_web/distorcao.js'), 'utf8'), { window: janela, document });
const D = janela.Distorcao;
const face = { grupo: 0, triangulo: 7, s1: 1, s2: 1 };
const escala = (s1, s2) => ({ s1, s2 });
function painel(valores, quadros = [0, 2, 5, 9, 12]) {
  const chamadas = [];
  const obj = { serie(g, t) { chamadas.push([g, t]); return valores; } };
  return { area: new No('div'), cena: { quadros, total: quadros.at(-1) + 1, fps: 25 },
    modelo: { obj, i: 0, ver: 'calor' }, chamadas };
}
const p = painel([escala(1,1), escala(1.25,.8), null, escala(1.5,1.5), escala(1,.4)]);
const caixa = () => p.area.achar('df-face');
const texto = classe => caixa().achar('df-' + classe).textContent;
D.fixar(p, face);
assert.deepEqual(p.chamadas, [[0,7]]);
assert.equal(caixa().achar('df-topo').children[0].textContent, 'Peça 0 · face 7');
assert.equal(texto('pico'), 'Pico S2 -60% · q12 · 480 ms');
assert.match(texto('cobertura'), /5 amostras de 13 quadros · 1 sem medida/);
const svg = caixa().children.find(no => no.tag === 'svg');
assert.equal(svg.achar('df-a').attrs.d.match(/M/g).length, 2); // sem segmento cruzando a lacuna
assert.equal(svg.achar('df-b').attrs.d.match(/M/g).length, 2);
D.atualizar(p, 1, 'area');
assert.equal(texto('quando'), 'q2 · 80 ms');
assert.equal(texto('pico'), 'Pico Δárea +125% · q9 · 360 ms');
assert.equal(texto('derivadas'), 'Δárea 0% · Anisotropia 1,56×');
assert.deepEqual(caixa().achar('df-eixos').children.map(x => x.textContent), ['S1 +25%', 'S2 -20%']);
const cursor = svg.achar('df-agora').pai;
const x = Number(cursor.attrs.transform.match(/translate\(([^ ]+)/)[1]);
assert.ok(Math.abs(x - (4 + 232 * 2 / 12)) < 1e-8); // q original, não 1/4
assert.ok(+cursor.achar('df-a').attrs.cy < 21 && +cursor.achar('df-b').attrs.cy > 21);
D.atualizar(p, 1, 'forma');
assert.equal(texto('pico'), 'Pico Anisotropia 2,5× · q12 · 480 ms');
D.atualizar(p, 2, 'forma');
assert.equal(texto('derivadas'), 'Sem medida neste quadro');
assert.equal(cursor.achar('df-a').attrs.visibility, 'hidden');
assert.equal(cursor.achar('df-b').attrs.visibility, 'hidden');
for (const modo of ['textura','malha','grade']) {
  D.atualizar(p, 2, modo);
  assert.ok(caixa().hidden);
}
for (let i = 0; i < 120; i++) D.atualizar(p, i % 5, 'calor');
assert.equal(caixa().hidden, false);
assert.equal(cursor.achar('df-b').attrs.visibility, 'visible');
assert.equal(p.chamadas.length, 1);
assert.equal(caixa().children.find(no => no.tag === 'svg'), svg);
p.h = 174;
D.atualizar(p, 4, 'calor');
assert.equal(caixa().attrs['data-baixa'], 'sim');
p.h = 480;
D.atualizar(p, 4, 'calor');
assert.equal(caixa().attrs['data-baixa'], 'nao');
assert.equal(p.chamadas.length, 1);

const so = painel([escala(1,1)], [0]);
D.fixar(so, face);
assert.equal(so.area.achar('df-agora').pai.attrs.transform, 'translate(120 0)');
assert.equal(so.area.achar('df-derivadas').textContent, 'Δárea 0% · Anisotropia 1×');
D.atualizar(so, 5, 'area');
assert.equal(so.area.achar('df-quando').textContent, 'Sem quadro');
assert.equal(so.area.achar('df-agora').pai.attrs.visibility, 'hidden');

const outro = painel([escala(1,0), escala(1,.0009), escala(1,.001)], [0,1,2]);
D.fixar(outro, face);
D.atualizar(outro, 0, 'forma');
assert.match(outro.area.achar('df-derivadas').textContent, /Δárea -100% · Anisotropia — \(colapso\)/);
assert.match(outro.area.achar('df-pico').textContent, /1\.000× · q2/);
D.atualizar(outro, 1, 'forma');
assert.match(outro.area.achar('df-derivadas').textContent, /colapso/);
assert.equal(texto('quando'), 'q12 · 480 ms');
const nova = { ...face, triangulo: 0 };
D.fixar(p, nova);
assert.deepEqual(p.chamadas, [[0,7],[0,0]]);
assert.equal(p.area.children.length, 1);
let parou = false;
caixa().achar('df-fechar').onclick({ stopPropagation() { parou = true; } });
assert.ok(parou);
D.atualizar(p, 0, 'calor');
assert.equal(p.area.children.length, 0);
assert.equal(outro.area.children.length, 1);
outro.cena = { ...outro.cena };
D.atualizar(outro, 0, 'calor');
assert.equal(outro.area.children.length, 0);

for (const serie of [null, [], [null], [escala(NaN,1)], [escala(1,null)], [escala(1,-1)]]) {
  const z = painel(serie, [0]);
  D.fixar(z, face);
  assert.equal(z.area.achar('df-pico').textContent, 'Pico indisponível');
  assert.equal(z.area.achar('df-derivadas').textContent, 'Sem medida neste quadro');
  D.limpar(z); D.limpar(z);
}
const z = painel([escala(1.5,.5), escala(1.5,.5)], [0,1]);
D.fixar(z, face);
assert.equal(z.area.achar('df-pico').textContent, 'Pico S1 +50% · q0 · 0 ms');
z.modelo.obj.serie = () => { throw new Error('modelo liberado'); };
D.fixar(z, nova);
assert.equal(z.area.achar('df-cobertura').textContent, 'Série indisponível');
console.log('OK · eixos, área, forma, colapso, lacunas, relógio, picos, modos, seleção e fechamento');
