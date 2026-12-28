// Ligações do Visor no Node, sem navegador: ligacoes.js com um corpo inventado e com as cenas de uma página exportada.
// Uso: node testes/visor_ligacoes.cjs [pagina.html | --sintetico]. Sem argumento usa .cache/visor/Visor.html, se houver, só para ler. Não prova a aparência.
'use strict';
const fs = require('fs'), path = require('path'), vm = require('vm');
const RAIZ = path.join(__dirname, '..'), mundo = { console }; mundo.window = mundo; vm.createContext(mundo);
vm.runInContext(fs.readFileSync(path.join(RAIZ, 'forja/visor_web/ligacoes.js'), 'utf8'), mundo);
const G = mundo.Ligacoes; let falhas = 0;
function confere(ok, texto, porque) { console.log(ok ? 'ok    ' : 'FALHOU', texto, ok ? '' : porque ?? ''); if (!ok) falhas++; }

/* Tela que anota. Número não finito é erro na hora. */
function tela() {
  const ops = [], pilha = []; let L = [], arcos = [];
  const n = (...a) => { if (!a.every(Number.isFinite)) throw new Error('coordenada não finita: ' + a); return a; };
  const g = { globalAlpha: 1, lineWidth: 1, strokeStyle: '', fillStyle: '', font: '', ops, pilha,
    createLinearGradient(...v) { return { extremos: n(...v), cores: [], addColorStop(t, cor) { this.cores.push([t, cor]); } }; },
    save() { pilha.push(this.globalAlpha); }, restore() { this.globalAlpha = pilha.pop(); }, beginPath() { L = []; arcos = []; }, moveTo(...a) { L.push([n(...a)]); }, lineTo(...a) { L.at(-1).push(n(...a)); },
    arc(x, y, r) { arcos.push(n(x, y, r)); }, roundRect(...a) { ops.push({ t: 'caixa', a: n(...a), cor: this.fillStyle }); }, rect() {}, fillRect(...a) { n(...a); },
    stroke() { ops.push({ t: 'linha', L, l: this.lineWidth, cor: this.strokeStyle, alfa: this.globalAlpha }); }, fill() { if (arcos.length) ops.push({ t: 'bola', L: arcos, cor: this.fillStyle }); },
    measureText: t => ({ width: 6.6 * t.length }), fillText(t, x, y) { n(x, y); ops.push({ t: 'texto', texto: t, x, y }); } };
  return g;
}
const Z = 440, X = v => v[0] * Z, Y = v => v[1] * Z, OURO = '#c8aa6e';
const pinta = (c, i, op, w = Z) => { const g = tela(); G.desenhar(g, c, i, X, Y, OURO, w, op); if (g.pilha.length) throw new Error('save sem restore'); return g.ops; };
const pares = R => R.linhas.map(([a, b]) => `${a}<${b}`).sort();
/* Pedaços ligados entre si pelas linhas desenhadas. */
function pedacos(linhas, nos) { const d = new Map([...nos].map(n => [n, n])), acha = n => { while (d.get(n) !== n) n = d.get(n); return n; }; for (const [a, b] of linhas) d.set(acha(a), acha(b)); return new Set([...nos].map(acha)).size; }

/* ---------------------------------------------------------------- corpo inventado */
const PAIS = { Root: null, Pelvis: 'Root', Spine1: 'Root', Chest: 'Spine1', Neck: 'Chest', Head: 'Neck', Hair1: 'Head', Hair2: 'Hair1', Hair3: 'Hair2', L_Clavicle: 'Chest', L_Shoulder: 'L_Clavicle', L_Elbow: 'L_Shoulder', L_Meio: 'L_Elbow', L_Hand: 'L_Meio', L_Thumb1: 'L_Hand', L_Hand_Twist: 'L_Elbow',
  L_Hip: 'Pelvis', L_KneeUpper: 'L_Hip', L_KneeLower: 'L_KneeUpper', L_Foot: 'L_KneeLower', L_Toe: 'L_Foot', Sword: null, Sword_Tip: 'Sword', Chao: null };
function corpo(mexe) {
  const N = 20, juntas = Object.fromEntries(Object.keys(PAIS).map((n, k) => [n, Array.from({ length: N }, (_, i) => [.2 + k * .02 + i * .005, .1 + k * .03])]));
  const M = [['a', 'junta:bracos:l:cotovelo_giro', 'L_Elbow', 'Giro do cotovelo'], ['b', 'junta:bracos:l:mao_velocidade', 'L_Hand'], ['p', 'junta:pernas:l:pe_velocidade', 'L_Foot'], ['t', 'tronco', 'Pelvis → Neck'], ['h', 'osso:9:pos:x', 'Hair3'], ['s', 'osso:9:pos:y', 'Sword_Tip'], ['x', 'osso:9:pos:z', 'Hair3 → Sword_Tip'], ['n', 'osso:1:pos:x', 'Inexistente'], ['z', 'cv:area', '']];
  const c = { juntas, pais: { ...PAIS }, quadros: Array.from({ length: N }, (_, i) => i), fps: 30, caixa: [.2, .1, .7, .8], contornos: null, metricas: new Map(M.map(([k, bruto, osso, nome]) => [k, { id: k, bruto, osso, nome: nome || k }])) };
  if (mexe) mexe(c); return c;
}
function inventado() {
  const c = corpo(), R = G.cena(c, 3, {});
  confere(R.linhas.length === 15 && R.linhas.every(([a, b]) => PAIS[a] === b), 'só liga osso ao pai verdadeiro', pares(R).join(' '));
  confere(pares(R).includes('L_Hand<L_Meio') && pares(R).includes('L_Meio<L_Elbow'), 'osso intermediário sem nome conhecido entra na linha');
  confere(!R.pontos.some(([n]) => /Hair|Thumb|Twist|Sword|Chao/.test(n)), 'auxiliares ficam fora por padrão');
  confere(pedacos(R.linhas, R.pontos.map(x => x[0])) === 1, 'o corpo é um pedaço só');
  const alvo = k => G.cena(c, 3, { alvo: k }), fortes = Q => Q.linhas.filter(x => x[2]).map(x => `${x[0]}<${x[1]}`).sort().join(' ');
  confere(fortes(alvo('a')) === 'L_Elbow<L_Shoulder L_Meio<L_Elbow', 'métrica ativa destaca o osso e os vizinhos', fortes(alvo('a')));
  confere(fortes(alvo('t')) === 'Chest<Spine1 Neck<Chest Pelvis<Root Spine1<Root', 'A → B segue a hierarquia pelos dois lados', fortes(alvo('t')));
  confere(pares(alvo('h')).join().includes('Hair1<Head') && pedacos(alvo('h').linhas, alvo('h').pontos.map(x => x[0])) === 1, 'auxiliar da métrica ativa chega ligado ao corpo');
  confere(fortes(alvo('s')) === 'Sword_Tip<Sword' && pedacos(alvo('s').linhas, alvo('s').pontos.map(x => x[0])) === 2, 'osso de outra raiz aparece sem linha falsa até o corpo');
  confere(fortes(alvo('x')) === '' && alvo('x').pontos.filter(x => x[1] === 'alvo').length === 2, 'A → B sem ligação: dois pontos e nenhuma linha');
  confere(pares(alvo('n')).join() === pares(R).join() && pares(alvo('z')).join() === pares(R).join() && !alvo('n').nome, 'métrica sem osso conhecido não muda o corpo');
  const curvas = corpo(d => { for (let k = 0; k < 9; k++) { d.juntas['Aux' + k] = d.juntas.Head; d.pais['Aux' + k] = 'Head'; d.metricas.set('m' + k, { id: 'm' + k, bruto: 'osso:' + k, osso: 'Aux' + k, nome: 'm' }); } });
  confere(G.cena(curvas, 0, { curvas: [...curvas.metricas.keys()].filter(k => k[0] === 'm') }).pontos.filter(x => x[1] === 'curva').length === 6, 'métricas à vista param em seis pontos');

  const furo = corpo(d => { d.juntas.L_Meio[3] = null; d.juntas.L_Hand[5] = null; d.juntas.Head[3] = [NaN, 1]; });
  confere(!pares(G.cena(furo, 3, {})).some(x => /L_Meio|Head/.test(x)) && G.cena(furo, 4, {}).linhas.length === 15, 'lacuna interrompe a linha só naquele quadro');
  trajetoria(c, furo);
  gradual();
  ponteiro();
  confere(G.cena(c, 9, { trajetoria: true }).trilhas.length === 2 && !G.cena(c, 9, {}).trilhas.length, 'sem destaque, o caminho é das mãos e dos pés; desligado por padrão');

  const dois = f => corpo(d => { for (const n of Object.keys(PAIS).filter(n => n.startsWith('L_'))) { const r = 'R' + n.slice(1); d.juntas[r] = d.juntas[n]; d.pais[r] = PAIS[n].replace(/^L_/, 'R_'); } f(d); });
  const pontas = f => [...G.modelo(dois(f)).pontas].sort().join(' '), QUATRO = 'L_Foot L_Hand R_Foot R_Hand';
  confere(pontas(d => d.metricas.clear()) === QUATRO && pontas(d => delete d.metricas) === QUATRO, 'sem métricas de junta, as pontas são as duas mãos e os dois pés', pontas(d => d.metricas.clear()));
  confere(G.cena(dois(d => d.metricas.clear()), 9, { trajetoria: true }).trilhas.length === 4, 'sem métricas de junta, são quatro caminhos');
  confere(pontas(() => {}) === QUATRO, 'mapeamento só de um lado é completado pelo nome, sem repetir', pontas(() => {}));
  confere(pontas(d => { d.metricas.get('b').osso = 'L_Meio'; }) === 'L_Foot L_Meio R_Foot R_Hand', 'mão mapeada em outro osso vale no lugar do nome', pontas(d => { d.metricas.get('b').osso = 'L_Meio'; }));

  const so = (op, t) => pinta(c, 3, op).filter(o => o.t === t).length;
  confere(so({}, 'linha') === 2 && so({}, 'bola') > 0 && so({ ligacoes: false }, 'linha') === 0 && so({ ligacoes: false }, 'bola') > 0 && so({ partes: false }, 'bola') === 0 && so({ partes: false }, 'linha') === 2 && pinta(c, 3, { partes: false, ligacoes: false }).length === 0, 'cada camada liga e desliga sozinha');
  const [borda, centro] = pinta(c, 3, {}).filter(o => o.t === 'linha');
  confere(borda.l > centro.l + 1.5 && borda.cor === '#0a1016' && centro.cor === OURO && borda.L.length === 15, 'borda escura por baixo e centro na cor da série');
  for (const w of [1200, 440, 330, 120]) {
    const ops = pinta(c, 3, { alvo: 'a' }, w), k = ops.find(o => o.t === 'caixa').a, livre = k[0] >= .7 * Z || k[0] + k[2] <= .2 * Z || k[1] + k[3] <= 28;
    confere(k[0] >= 0 && k[0] + k[2] <= w + 1 && livre, `rótulo dentro da tela e fora do corpo em ${w} px`, k);
  }
  const comprido = corpo(d => { d.metricas.get('a').nome = 'Cotovelo rotação velocidade angular filtrada esquerdo'; }), escrito = pinta(comprido, 3, { alvo: 'a' }, 900).find(o => o.t === 'texto').texto;
  confere(/^Cotovelo .*… esquerdo$/.test(escrito) && escrito.length * 6.6 <= 190, 'nome comprido é cortado no meio e mantém o lado', escrito);
  const estragos = { 'sem juntas': d => delete d.juntas, 'sem pais': d => delete d.pais, 'sem métricas': d => delete d.metricas, 'sem quadros, fps nem caixa': d => { delete d.quadros; delete d.fps; delete d.caixa; }, 'pais em círculo': d => { d.pais.Root = 'Head'; }, 'junta que não é lista': d => { d.juntas.Head = null; }, 'juntas vazias': d => { d.juntas = {}; }, 'rig sem nomes conhecidos': d => { d.juntas = { osso_a: d.juntas.Head }; d.pais = {}; d.metricas = new Map(); } };
  for (const [nome, f] of Object.entries(estragos)) { let erro = ''; try { const d = corpo(f); for (const i of [0, 5, 99, -1]) pinta(d, i, { alvo: 'a', curvas: ['b', 'h', 'nada'], trajetoria: true }); } catch (x) { erro = x.stack; } confere(!erro, 'não quebra: ' + nome, erro); }
  let erro = ''; try { pinta(null, 0, {}); pinta(corpo(), 0); pinta(corpo(), 0, { curvas: null, alvo: undefined }); } catch (x) { erro = x.stack; } confere(!erro, 'não quebra: cena ou opções ausentes', erro);
}

function trajetoria(c, furo) {
  const op = { trajetoria: true, ligacoes: false, partes: false, alvo: 'b' };
  // O Canvas recebe polilinhas. Inspecione cada segmento entre dois vértices consecutivos.
  const linhas = ops => ops.filter(o => o.t === 'linha' && o.cor === OURO).map(o => ({
    ...o, L: o.L.flatMap(caminho => caminho.slice(1).map((p, i) => [caminho[i], p]))
  }));
  const centro = ops => ops.filter(o => o.t === 'bola' && o.cor === OURO).at(-1)?.L[0];
  const perto = (p, v) => p && Math.hypot(p[0] - X(v), p[1] - Y(v)) < 1e-6;
  const L = c.juntas.L_Hand, inicio = pinta(c, 0, op);
  let inteiro = true;
  for (const i of [0, 8, 8, 19, 0, 17, 2, 0]) {
    const ops = pinta(c, i, op), partes = linhas(ops), segmentos = partes.flatMap(o => o.L);
    inteiro &&= G.caminho(c, 'L_Hand', i).length === L.length && segmentos.length === L.length - 1 &&
      L.slice(1).every((b, k) => segmentos.some(([p, q]) => perto(p, L[k]) && perto(q, b))) &&
      perto(centro(ops), L[i]) && partes.every(o => o.alfa > .4) &&
      (i !== 0 || JSON.stringify(ops) === JSON.stringify(inicio));
  }
  confere(inteiro, 'rastro completo e marcador em zero, pausa, fim, loop e busca, sem salto fim → início');
  const T = G.caminho(furo, 'L_Hand', 8), segmentos = linhas(pinta(furo, 8, op)).flatMap(o => o.L);
  confere(T.length === 20 && T[5] === null && segmentos.length === 17 &&
    !segmentos.some(([p, q]) => perto(p, T[4]) || perto(q, T[6])), 'lacuna mantém os dois trechos sem emendar');
  const d = corpo(a => { a.quadros = [0, 4, 11]; for (const k in a.juntas) a.juntas[k] = a.juntas[k].slice(0, 3);
    a.juntas.L_Hand = [[.1, .8], [.5, .4], [.7, .9]]; });
  const sub = { ...op, fracao: .25 }, atual = [.2, .7], ops = pinta(d, 0, sub);
  const [futuro, passado] = linhas(ops);
  confere(futuro?.L.length === 2 && passado?.L.length === 1 && futuro.alfa < passado.alfa && futuro.l < passado.l &&
    perto(passado.L[0][0], d.juntas.L_Hand[0]) && perto(passado.L[0][1], atual) && perto(futuro.L[0][0], atual) &&
    perto(futuro.L[0][1], d.juntas.L_Hand[1]) && perto(centro(ops), atual), 'a fração separa o percurso já feito do restante no marcador, mesmo sem partes nem ligações');
  const junto = pinta(d, 0, { ...sub, partes: true, ligacoes: true });
  confere(linhas(junto).some(o => o.L.some(([p]) => perto(p, atual) && o.l > passado?.l)) &&
    junto.some(o => o.t === 'bola' && o.cor === OURO && o.L.some(p => perto(p, atual) && p[2] > centro(ops)[2])) &&
    perto(centro(junto), atual) && junto.some(o => o.t === 'texto' && Math.abs(o.y - Y(atual) - .5) < 1e-6),
    'junta, ligação, marcador e rótulo usam o mesmo subquadro');
  confere(JSON.stringify(pinta(d, 0, { ...op, fracao: 1 })) === JSON.stringify(pinta(d, 1, op)) &&
    JSON.stringify(pinta(d, 2, sub)) === JSON.stringify(pinta(d, 2, op)), 'fração um chega à próxima amostra e na última mantém a pose');
  confere([4, 5].every(i => !centro(pinta(furo, i, sub)) && linhas(pinta(furo, i, sub)).flatMap(o => o.L).length === 17 &&
    !pares(G.cena(furo, i, sub)).some(x => x.includes('L_Hand'))), 'subquadro com posição ausente conserva o percurso e não inventa posição');
  const unico = corpo(a => { a.quadros = [0]; for (const k in a.juntas) a.juntas[k] = [a.juntas[k][0]]; });
  confere(perto(centro(pinta(unico, 0, sub)), L[0]), 'clipe de uma amostra mantém o marcador');
}

function gradual() {
  const op = { partes: false, ligacoes: false, trajetoria: true, gradual: true, alvo: 'b' };
  const cena = fps => corpo(c => {
    c.fps = fps; c.quadros = [0, .1, .3, .7, .9].map(t => t * fps);
    c.juntas.L_Hand = [[0, .5], [.1, .5], [.3, .5], [.7, .5], [.9, .5]];
  });
  const riscos = ops => ops.filter(o => o.t === 'linha' && o.cor.cores?.[1][1] === OURO);
  const perto = (x, y) => Math.abs(x - y) < 1e-6;
  const fim = o => o.L[0][1][0] / Z, inicio = o => o.L[0][0][0] / Z;
  const avanca = (c, i, fracao = 0) => pinta(c, i, { ...op, fracao });
  for (const fps of [10, 30, 60]) {
    const c = cena(fps), ops = avanca(c, 2, .75), [a, b] = riscos(ops);
    confere(riscos(ops).length === 2 && perto(inicio(a), .15) && perto(fim(a), .3) && perto(inicio(b), .3) &&
      perto(fim(b), .6) && perto(ops.at(-1).L[0][0], .6 * Z), `gradual a ${fps} fps recorta 450 ms entre amostras irregulares até o subquadro, sem futuro`);
    confere(a && b && perto(a.alfa, 1/3) && b.alfa === 1 && a.cor.cores[0][1] === OURO + '00' &&
      b.cor.cores[0][1] === OURO + '55' && riscos(avanca(c, 2, .8))[0].alfa < a.alfa,
      `gradual a ${fps} fps apaga pela idade dentro e entre segmentos`);
    const congelado = JSON.stringify(ops);
    confere(JSON.stringify(avanca(c, 2, .75)) === congelado && riscos(avanca(c, 4)).every(o => inicio(o) >= .45 - 1e-6) &&
      riscos(avanca(c, 0)).length === 0 && riscos(avanca(c, 1)).length === 1 && JSON.stringify(avanca(c, 2, .75)) === congelado,
      `gradual a ${fps} fps congela na pausa e respeita busca e loop sem emenda`);
  }
  const c = cena(30), fixo = pinta(c, 1, { ...op, gradual: false });
  confere(JSON.stringify(fixo) === JSON.stringify(pinta(c, 1, { ...op, gradual: undefined })) &&
    !pinta(c, 1, { ...op, trajetoria: false }).length, 'gradual falso preserva o modo fixo e não ativa a trajetória sozinho');
  c.juntas.L_Hand[2] = null;
  confere(riscos(avanca(c, 2, .25)).length === 1 && !avanca(c, 2, .25).some(o => o.t === 'bola') &&
    riscos(avanca(c, 3, .5)).every(o => perto(inicio(o), .7)), 'o gradual não atravessa uma lacuna nem inventa marcador');
  const longo = cena(10); longo.quadros = [0, 20]; longo.juntas.L_Hand = [[0, 0], [1, 0]];
  const L = riscos(avanca(longo, 0, .75));
  confere(L.length === 1 && perto(inicio(L[0]), .525) && perto(fim(L[0]), .75), 'janela inteira dentro de um único intervalo longo');
}

function ponteiro() {
  const c = corpo(d => {
    d.juntas.L_Hand[0] = [.1, .1]; d.juntas.L_Hand[1] = [.5, .3];
    d.juntas.R_Hand = [[.32, .2], [.32, .2]]; d.pais.R_Hand = 'Chest';
    d.juntas.Hair3[0] = [.8, .8];
  });
  const x = p => 35 + 300 * p[0], y = p => 14 + 300 * p[1];
  const sobre = (p, op = {}) => {
    const g = tela(); g.canvas = { width: 880, height: 880, clientHeight: 440 };
    const alvo = G.desenhar(g, c, 0, x, y, OURO, 440, { ponteiro: p, fracao: .5, ...op });
    return { alvo, bolas: g.ops.filter(o => o.t === 'bola').flatMap(o => o.L) };
  };
  const normal = sobre(null), esquerda = sobre([126, 74]), direita = sobre([130, 74]);
  confere(esquerda.alvo?.osso === 'L_Hand' && esquerda.alvo.nome === 'Mão esquerda' &&
    Math.abs(esquerda.alvo.x - 125) < 1e-6 && esquerda.alvo.y === 74 && direita.alvo?.osso === 'R_Hand' &&
    direita.alvo.nome === 'Mão direita', 'ponteiro distingue vizinhos pelo centro interpolado em pixels CSS com origem e escala do painel');
  confere(normal.alvo === null && normal.bolas.length === esquerda.bolas.length && esquerda.bolas.some(([a,b,r], i) =>
    Math.abs(a - 125) < 1e-6 && b === 74 && r > normal.bolas[i][2]), 'realce usa o próprio ponto sem acrescentar marcador');
  confere(sobre([65,44]).alvo === null && sobre([125,74], { partes: false }).alvo === null &&
    sobre([125,74], { partes: false, ligacoes: false }).alvo === null && sobre([125,61]).alvo === null &&
    sobre([NaN,74]).alvo === null, 'sem seleção em amostra anterior, linha sem ponto, camada desligada ou fora da tolerância');
  confere(sobre([125,90]).alvo?.nome === 'Cabeça', 'ao sair da mão para a cabeça, o nome acompanha a junta sob o ponteiro');
  confere(sobre([125,74], { partes: false, trajetoria: true, gradual: true }).alvo?.osso === 'L_Hand' &&
    sobre([65,44], { partes: false, trajetoria: true }).alvo === null, 'na trajetória só o marcador atual aceita ponteiro');
  const auxiliar = sobre([275,254], { curvas: ['h'], fracao: 0 }).alvo;
  confere(auxiliar?.osso === 'Hair3' && auxiliar.nome === 'Hair3' && sobre([275,254], { fracao: 0 }).alvo === null,
    'auxiliar visível conserva nome original quando não há tradução segura');
  c.juntas.L_Hand[1] = null;
  confere(sobre([122,74]).alvo === null, 'lacuna na interpolação não oferece ponto invisível');
  c.juntas.L_Meio[0] = [.099, .1];
  confere(sobre([64.7,44], { fracao: 0 }).alvo?.osso === 'L_Hand', 'ponto intermediário coberto pela mão não captura o ponteiro');
}

/* ---------------------------------------------------------------- página exportada */
function pagina(arquivo) {
  const s = fs.readFileSync(arquivo, 'utf8'), a = s.indexOf('window.FORJA_OFFLINE={') + 'window.FORJA_OFFLINE='.length, D = JSON.parse(s.slice(a, s.indexOf('</script>', a)).trim().replace(/;$/, ''));
  const cenas = [];
  for (const [k, d] of Object.entries(D)) {
    if (!k.startsWith('/api/cena')) continue; const u = new URL(k, 'http://x').searchParams, metricas = d.metricas || (D[d.medidas_de] || {}).metricas || [];
    cenas.push({ id: u.get('id'), clipe: u.get('clipe'), vista: u.get('vista'), c: { juntas: d.juntas, pais: d.pais, quadros: d.quadros, fps: d.fps, contornos: d.contornos, caixa: [0, 0, 1, 1], metricas: new Map(metricas.map(m => [m.id, { ...m, bruto: m.id }])) } });
  }
  return cenas;
}
const MEMBROS = { braco: ['Hand', 'Elbow', 'Shoulder', 'Clavicle'], perna: ['Toe', 'Foot', 'KneeLower', 'KneeUpper', 'Hip'] };
function real(arquivo) {
  const cenas = pagina(arquivo), porId = new Map(); let ms = 0, quadros = 0, pior = 0, rastros = 0;
  for (const x of cenas) {
    const { c } = x, M = G.modelo(c), k = `${x.id} ${x.clipe}`, r = porId.get(k) || { vistas: new Set(), linhas: M.pares.size, quadros: 0, inteiros: 0, erradas: 0, curtas: 0, fora: 0, membros: true, longa: 0, min: 1e9 }; porId.set(k, r); r.vistas.add(x.vista);
    r.pontas = [...M.pontas].sort().join(' '); r.ids = [...new Set([...c.metricas.keys()].map(k => k.split(':')).filter(k => k[0] === 'junta' && /^(mao|pe)_/.test(k[3] || '')).map(k => `${k[1]}:${k[2]}:${k[3].split('_')[0]}`))].sort().join(' '); if (r.pontas !== 'L_Foot L_Hand R_Foot R_Hand') r.membros = false;
    for (const l of 'LR') for (const L of Object.values(MEMBROS)) if (!L.every(n => M.nos.has(`${l}_${n}`))) r.membros = false;
    const fim = c.quadros.length - 1;
    for (const [i, fracao] of [[0, 0], [Math.floor(fim / 2), fim ? .5 : 0], [fim, 0]]) {
      const ops = pinta(c, i, { trajetoria: true, partes: false, ligacoes: false, fracao }).filter(o => o.cor === OURO);
      const trechos = ops.filter(o => o.t === 'linha').flatMap(o => o.L);
      const marcadores = ops.find(o => o.t === 'bola')?.L || [];
      const ok = M.pontas.every((n, j) => {
        const a = c.juntas[n][i], b = fracao ? c.juntas[n][i + 1] : a, p = marcadores[j];
        return a && b && p && Math.hypot(p[0] - (X(a) + X(b)) / 2, p[1] - (Y(a) + Y(b)) / 2) < 1e-6;
      });
      if (ok && trechos.reduce((s, L) => s + L.length - 1, 0) === 4 * (fim + Number(fracao > 0))) rastros++;
      else confere(false, `rastro incompleto ou deslocado em ${k} ${x.vista}, amostra ${i} + ${fracao}`);
    }
    const alvo = [...c.metricas.values()].find(m => /→/.test(m.osso || '')), op = { trajetoria: true, alvo: alvo && alvo.id, curvas: [...c.metricas.keys()].slice(0, 40) };
    for (let i = 0; i < c.quadros.length; i++) {
      const R = G.cena(c, i, {}); r.quadros++; r.min = Math.min(r.min, R.linhas.length); if (R.linhas.length === M.pares.size && pedacos(R.linhas, M.nos) === 1) r.inteiros++;
      let vis = 0; for (const [a, b] of R.linhas) { const p = c.juntas[a][i], q = c.juntas[b][i], d = Math.hypot(X(p) - X(q), Y(p) - Y(q)); if (c.pais[a] !== b) r.erradas++; if (d >= 1.5) vis++; r.longa = Math.max(r.longa, d); if ([...p, ...q].some(v => v < 0 || v > 1)) r.fora++; }
      r.visiveis = Math.min(r.visiveis ?? 1e9, vis);
      const t = process.hrtime.bigint(); pinta(c, i, op); const dt = Number(process.hrtime.bigint() - t) / 1e6; ms += dt; quadros++; pior = Math.max(pior, dt);
    }
  }
  for (const [k, r] of porId) confere(r.vistas.size === 15 && r.linhas >= 20 && r.erradas === 0 && r.fora === 0 && r.membros && r.inteiros === r.quadros,
    `${k}: ${r.vistas.size} vistas, ${r.linhas} linhas, ${r.inteiros}/${r.quadros} quadros inteiros num pedaço só, no mínimo ${r.visiveis} com 1,5 px ou mais, maior ${r.longa.toFixed(0)} px de ${Z}`, JSON.stringify({ ...r, vistas: r.vistas.size }));
  confere(rastros === 3 * cenas.length && rastros > 0, `${rastros} verificações das quatro trajetórias no início, subquadro e fim do clipe`);
  console.log('       ids de mão e pé na página:', [...new Set([...porId.values()].map(r => r.ids))].join(' | '), '-> pontas:', [...new Set([...porId.values()].map(r => r.pontas))].join(' | '));
  confere(ms / quadros < 1, `custo da conta, sem o canvas: ${(ms / quadros).toFixed(3)} ms por quadro em ${quadros} quadros, pior ${pior.toFixed(1)} ms`);
  return cenas;
}
if (require.main === module) {
  inventado();
  const arquivo = process.argv[2] || path.join(RAIZ, '.cache/visor/Visor.html');
  if (arquivo !== '--sintetico') {
    if (fs.existsSync(arquivo)) real(arquivo); else console.log('pulado: não há página exportada em', arquivo);
  }
  console.log(falhas ? `${falhas} falhas` : 'tudo certo'); process.exitCode = falhas ? 1 : 0;
}
module.exports = { G, tela, pagina, pinta, X, Y };
