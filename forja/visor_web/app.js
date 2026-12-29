/* Visor da Forja: o estado, os painéis e os controles. Tudo que aparece vem de /api ou de window.FORJA_OFFLINE. Texto de fora entra só por textContent.
   O tempo é de relogio.js, as cenas de cenas.js, a pintura do palco de palco.js, a das medidas de metricas.js e as contas de zoom de enquadramento.js, carregados antes deste. */
(() => {
'use strict';
const $ = id => document.getElementById(id);
const DEMO = window.FORJA_OFFLINE && typeof window.FORJA_OFFLINE === 'object' ? window.FORJA_OFFLINE : null;
const COMANDO = './f visualizar';
const GUARDA = DEMO ? 'forja.visor.demo.2' : 'forja.visor.2';
/* /?vivo=NOME abre neste projeto. '' pede para escolher, null é o da última visita. */
const TELA = DEMO ? null : new URLSearchParams(location.search).get('vivo');
const TETO = 8, ENQ = window.Enquadramento;
const VERES = { textura: 'Textura', malha: 'Malha', grade: 'Grade UV', calor: 'Alongamento', area: 'Área', forma: 'Forma' };
/* Os mapas da deformação contra o repouso: o que a legenda diz e o número que vira cor, a partir das razões s1 e s2. */
const GRADE = 'Quadriculado aplicado à superfície · laranja U · azul V · compare a mesma região entre poses. As emendas entre ilhas UV interrompem a grade mesmo no repouso. Elas e a densidade diferente vêm do UV original e não provam deformação.';
const FINA = .001;                                        // face com s2 menor que isto virou linha: sem anisotropia, como no motor e na curva
const MAPAS = {
  calor: { pontas: ['−25% compressão', '0', '+25% extensão'], nota: 'Dos dois alongamentos de cada triângulo, o que mais mudou.', valor: (a, b) => Math.abs(a - 1) >= Math.abs(b - 1) ? a - 1 : b - 1, teto: .25, nome: 'Alongamento' },
  area: { pontas: ['−25% menor', '0', '+25% maior'], nota: 'Quanto a área de cada triângulo mudou.', valor: (a, b) => a * b - 1, teto: .25, nome: 'Área' },
  forma: { pontas: ['', '0 igual', '+50% esticado para um lado'], nota: 'Quanto um lado esticou mais que o outro, mesmo com a área igual.', valor: (a, b) => b >= FINA ? a / b - 1 : NaN, teto: .5, nome: 'Forma' }
};
/* Cada painel encaixado à esquerda e o botão que o abre. */
const FERR = { escolha: 'catalogo', movimento: 'ver-movimento', pacotes: 'importar', cameras: 'ver-cameras', exibir: 'ver-ajustes', atalhos: 'ajuda' };
const larguraTela = () => document.documentElement.clientWidth, estreita = () => matchMedia('(max-width: 1000px)').matches;
/* A cor é do personagem: a mesma no painel, nas curvas e na tabela. A e B são o par comparado. */
const LETRAS = 'ABCDEFGH', TINTAS = ['#d9b56c', '#0ac8b9', '#7ea6ff', '#ec8fa8', '#b99cf5', '#e68a4c', '#93d36c', '#cdbe91'];
/* Câmeras por função, com o lado do personagem que aparece. Os ângulos são os medidos na projeção: giro para o lado e altura. As `foto-*`, reta, verso, direita e cima são as das folhas da Forja. */
const VISTAS = [['jogo', 'Câmera do jogo', 'No jogo', 'De frente, 56° do alto'], ['foto-jogo', 'Jogo, girada', 'No jogo', '17° para o lado direito, 47° do alto'],
  ['lateral', 'Lado direito, reto', 'De lado', 'Perfil exato, sem inclinação'], ['lado', 'Lado direito, do alto', 'De lado', 'Perfil exato, 8° do alto'], ['direita', 'Lado direito, girado', 'De lado', '7° para a frente, 9° do alto'], ['foto-lado', 'Lado esquerdo, girado', 'De lado', '7° para a frente, 9° do alto'],
  ['reta', 'Frente, reta', 'De frente', 'Frente exata, sem inclinação'], ['frente', 'Frente, do alto', 'De frente', 'Frente exata, 8° do alto'], ['foto-frente', 'Frente, girada', 'De frente', '14° para o lado direito, 10° do alto'], ['3q', 'Três quartos', 'De frente', '35° para o lado direito, 20° do alto'],
  ['verso', 'Costas, quase retas', 'De costas', 'Costas exatas, 2° do alto'], ['costas', 'Costas, do alto', 'De costas', 'Costas exatas, 8° do alto'], ['foto-costas', 'Costas, giradas', 'De costas', '18° para o lado esquerdo, 13° do alto'],
  ['topo', 'De cima, reto', 'De cima', '90°, sem inclinação'], ['cima', 'De cima, inclinado', 'De cima', '84°, quase reto']];
/* Página exportada antiga só diz `vista`. A nova lista todas em `vistas`. */
const CAMERAS = !DEMO ? VISTAS : (L => L.map(k => VISTAS.find(v => v[0] === k) || [k, k, 'Outras', '']))([...new Set(Array.isArray(DEMO.vistas) && DEMO.vistas.length ? DEMO.vistas.map(String) : [typeof DEMO.vista === 'string' ? DEMO.vista : 'lateral'])]);
const nomeVista = k => (CAMERAS.find(v => v[0] === k) || [k, k])[1], DO_ALTO = new Set(['topo', 'cima']), SEM_CHAO = new Set(['topo', 'cima', 'jogo', 'foto-jogo']);
const VELS = [.1, .25, .5, 1, 2];
const ELENCO = ['Zed', 'Viego', 'Kayn', 'Sett', 'Jax', 'Rengar', 'Yasuo', 'Riven'];
const PALCOS = [['#3d5b73', '#152a40'], ['#75899a', '#4c6276'], ['#132a42', '#050f1b']];
const COR = { ambar: '#c8aa6e', ciano: '#0ac8b9', ref: '#cdbe91', outro: '#5b6f86', linha: '#1c2f45', fraco: '#8c8b82', txt: '#f0e6d2', meio: '#b3ad9c' };
/* Fixa, igual à de estilo.css: na carga fria o estilo pode ainda não ter chegado, e a lida seria a serifada padrão. */
const FONTE = '-apple-system, "SF Pro Text", "Segoe UI", Inter, Roboto, sans-serif';
const { ajustar, vista: vistaDe, meio, dorso } = window.Palco, pinta = window.Palco.criar({ cores: COR, fonte: FONTE }), { letra } = pinta;
const CAMADAS = [['eixo', 'Linha da coluna', 'i-eixo', 'E'], ['vertical', 'Linha vertical', 'i-vertical', 'V'], ['rastro', 'Rastro da coluna', 'i-rastro', 'R'], ['numeros', 'Números das métricas', 'i-numeros', 'N'], ['solo', 'Grade e solo', 'i-solo', 'G'], ['eventos', 'Eventos do quadro', 'i-aviso', 'K'], ['partes', 'Partes que as curvas medem', '', 'P'], ['esqueleto', 'Esqueleto', '', 'O'], ['contornos', 'Contornos da imagem', '', 'D'], ['ligacoes', 'Ligações', '', 'J'], ['trajetoria', 'Trajetória', '', 'U']];
/* Estas quatro têm botão próprio, fora da lista dos Ajustes. */
const COM_BOTAO = { partes: 'btn-pontos', ligacoes: 'btn-ligacoes', trajetoria: 'btn-trajetoria', contornos: 'contornos' };
const id = m => String(m.id);
const ache = re => m => re.test(id(m));
/* Conjuntos: atalhos de seleção sobre o que a cena trouxe, na ordem em que valem a pena ler. */
const CONJUNTOS = [
  ['Corpo inteiro', [/:joelho_dobra$/, /:cotovelo_dobra$/, /^tronco$/, /:mao_velocidade$/, /:cabeca_rotacao_velocidade$/, /:pe_altura$/, /^abertura$/], 11],
  ['Dorso', [/^(tronco|arco|agora|maximo)$/, /^dorso:/, /tronco_(curvatura|torcao|comprimento)/], 14],
  ['Pernas', [/^apoio_/, /joelho_(dobra|abre|torcao)$/, /(coxa|canela|pe)_.*(comprimento|rotacao_velocidade)$/, /joelho_rotacao_velocidade$/], 14],
  ['Braços', [/cotovelo_(dobra|rotacao_velocidade)$/, /(ombro|braco|antebraco|mao)_/], 14],
  ['Ritmo', [/^(agora|maximo)$/, /^apoio_/, /_velocidade$/, /passo_de_rotacao/, /coordenacao/], 14]];

const E = Object.assign({ n: 2, vista: 'lateral', modo: 'fase', vel: 1, repetir: true, camadas: { eixo: false, vertical: false, rastro: false, numeros: false, solo: true, eventos: false, partes: false, esqueleto: false, contornos: false, ligacoes: false, trajetoria: false }, luz: 0, projeto: null,
  sel: null, semCurva: [], filtros: { busca: '', grupo: '', regiao: '', lado: '', osso: '', so: false }, aba: 'metricas', doca: 'achados', lateral: false, extras: true, juntos: true, gradual: false, wasm: true, fisica: true, ver: 'textura', foco: 'auto', focoDe: 2, nitidez: 'equilibrada',
  ref: 2, apoio: '', fx: '', fy: '', grupos: {}, avancado: false, alto: 0, painel: '', leiaute: 4, pacote: '', paineis: [] }, lembrar());
if (DEMO) { E.vista = CAMERAS.some(v => v[0] === DEMO.vista) ? DEMO.vista : CAMERAS[0][0]; E.paineis = []; E.n = 2; }
let catalogo = [], patch = '', avisosCat = [], ativo = 0, aberta = '', pairando = null, proximo = 1;
const paineis = [], linhas = new Map();

function lembrar() {
  let d;
  try { d = JSON.parse(localStorage.getItem(GUARDA)); } catch { d = null; }
  if (!d || typeof d !== 'object') return {};
  if (!(d.leiaute >= 3)) { delete d.painel; delete d.lateral; delete d.alto; }
  if (d.leiaute !== 4) { delete d.doca; delete d.fisica; delete d.camadas; }      // eram o padrão de antes, gravado sem ninguém escolher
  const r = {}, lista = x => Array.isArray(x) ? x.filter(y => typeof y === 'string') : null;
  if (d.n >= 1 && d.n <= TETO) r.n = Math.floor(d.n);
  if (VISTAS.some(v => v[0] === d.vista)) r.vista = d.vista;
  if (d.modo === 'ms') r.modo = 'ms';
  if (VELS.includes(d.vel)) r.vel = d.vel;
  if (VERES[d.ver]) r.ver = d.ver; if (d.foco === 'corpo' || d.foco === 'tudo' && d.focoDe === 2) r.foco = d.foco;      // antes do automático, Inteiro era o padrão e não dizia escolha
  if (d.nitidez === 'fixa') r.nitidez = 'fixa';
  for (const k of ['repetir', 'lateral', 'juntos', 'avancado', 'gradual', 'wasm', 'fisica']) if (typeof d[k] === 'boolean') r[k] = d[k];
  for (const k of ['fx', 'fy']) if (typeof d[k] === 'string') r[k] = d[k];
  if (['metricas', 'fase', 'eventos', 'clipe'].includes(d.aba)) r.aba = d.aba;
  if (['achados', 'curvas', 'tabela', ''].includes(d.doca)) r.doca = d.doca; if (typeof d.projeto === 'string') r.projeto = d.projeto;
  if (['esquerdo', 'direito', ''].includes(d.apoio)) r.apoio = d.apoio;
  if (d.painel === '' || Object.hasOwn(FERR, d.painel)) r.painel = d.painel; if (typeof d.pacote === 'string') r.pacote = d.pacote;
  if (d.conjunto && Number.isInteger(d.conjunto.i) && d.conjunto.i >= 0 && d.conjunto.i < CONJUNTOS.length && lista(d.conjunto.ids)) r.conjunto = { i: d.conjunto.i, ids: lista(d.conjunto.ids) };
  if (Number.isInteger(d.ref) && d.ref >= 0 && d.ref <= TETO) r.ref = d.ref;
  if (Number.isFinite(d.alto) && d.alto >= 0) r.alto = d.alto;
  if (d.grupos && typeof d.grupos === 'object') r.grupos = Object.fromEntries(Object.entries(d.grupos).filter(x => typeof x[1] === 'boolean'));
  if ([0, 1, 2].includes(d.luz)) r.luz = d.luz;
  if (lista(d.sel)) r.sel = lista(d.sel);
  if (lista(d.semCurva)) r.semCurva = lista(d.semCurva);
  if (d.camadas) r.camadas = Object.fromEntries(CAMADAS.map(([k]) => [k, typeof d.camadas[k] === 'boolean' ? d.camadas[k] : k === 'solo']));
  if (d.filtros) r.filtros = { busca: '', so: !!d.filtros.so, ...Object.fromEntries(['busca', 'grupo', 'regiao', 'lado', 'osso'].map(k => [k, typeof d.filtros[k] === 'string' ? d.filtros[k] : ''])) };
  if (Array.isArray(d.paineis)) r.paineis = d.paineis.filter(p => p && typeof p.id === 'string').slice(0, TETO).map(p => ({ id: p.id, clipe: typeof p.clipe === 'string' ? p.clipe : null }));
  return r;
}
let relogioGuarda = 0;
function guardar() {
  clearTimeout(relogioGuarda);
  relogioGuarda = setTimeout(gravar, 200);
}
function gravar() {
  if (!paineis.length) return;                           // sem catálogo, não apaga os painéis da última visita
  if (!PROJ.r) E.paineis = paineis.map(p => ({ id: virtuais.has(p.id) ? (porId(p.id) || {}).base || p.id : p.id, clipe: p.clipe, viva: virtuais.has(p.id) })).filter((g, i, L) => !g.viva || !L.some((x, j) => j !== i && x.id === g.id)).map(({ id, clipe }) => ({ id, clipe }));      // com projeto aberto, quem volta é ele. Ficha ao vivo muda de id: guarda-se a skin de origem, se ela já não está na tela
  try { localStorage.setItem(GUARDA, JSON.stringify(E)); } catch { /* sem armazenamento, as preferências duram só esta visita */ }
}

/* ---------------------------------------------------------------- DOM */
function h(tag, a, ...filhos) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(a || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'class') e.className = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  e.append(...filhos.flat().filter(x => x != null && x !== false));
  return e;
}
const SVG = 'http://www.w3.org/2000/svg';
function icone(nome) {
  const s = document.createElementNS(SVG, 'svg'), u = document.createElementNS(SVG, 'use');
  s.setAttribute('aria-hidden', 'true'); u.setAttribute('href', '#' + nome); s.append(u);
  return s;
}
const trocaIcone = (b, nome) => b.querySelector('use').setAttribute('href', '#' + nome);
const aperta = (b, v) => b.setAttribute('aria-pressed', String(!!v));
const poe = (e, t) => { if (e.textContent !== t) e.textContent = t; };
function segmento(alvo, opcoes, valor, ao) {
  if (alvo.children.length === opcoes.length) { opcoes.forEach(([v, t], i) => { poe(alvo.children[i], t); aperta(alvo.children[i], v === valor); }); return; }
  alvo.replaceChildren(...opcoes.map(([v, t, dica]) => { const b = h('button', { type: 'button', title: dica, onclick: () => ao(v) }, t); aperta(b, v === valor); return b; }));
}
let relogioRecado = 0;
function recado(t) { $('recado').textContent = t; $('recado').classList.add('aberto'); clearTimeout(relogioRecado); relogioRecado = setTimeout(() => $('recado').classList.remove('aberto'), 3200); }
const semAcento = t => String(t ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const casa = (texto, busca) => { const t = semAcento(texto); return semAcento(busca).split(/\s+/).every(x => t.includes(x)); };

/* ---------------------------------------------------------------- dados, de cenas.js */
const { ehVisao, lerAvisos, somarExtras, temMotor, soltar: soltarObjeto } = window.Cenas, cenas = window.Cenas.criar({ demo: DEMO, comando: COMANDO, cameras: CAMERAS.map(v => v[0]) });
const semValor = m => ehVisao(m) ? 'sem leitura' : 'sem dado', { numero, casasDe, valor, delta, apoios, series } = window.Metricas;
/* ---- movimentos: o que é a mesma ação e o que não é */
const HABIL = 'QWER', EMOTES = [[/joke/i, 'Piada'], [/dance/i, 'Dança'], [/laugh/i, 'Risada'], [/taunt/i, 'Provocação']], semNome = n => /^[0-9a-f]{8}$/.test(n);
/* A ação do servidor junta Q, W, E e R em "habilidade" e as interações em "emote". Aqui se separa. null: não dá para saber qual é. */
function subacao(c) {
  if (c.acao === 'habilidade') { const m = /spell[_-]?([1-4])/i.exec(c.nome); return m ? HABIL[m[1] - 1] : null; }
  if (c.acao === 'emote') { const e = EMOTES.find(x => x[0].test(c.nome)); return e ? e[1] : null; }
  if (['outro', 'virada', 'controle de grupo'].includes(c.acao) || !c.acao) return null; return '';
}
const acaoPt = c => { const s = subacao(c), a = c.acao || 'outro'; return c.acao === 'emote' && s ? s : a.replace(/^./u, x => x.toUpperCase()) + (c.acao === 'habilidade' && s ? ' ' + s : ''); };
const rotuloClipe = c => `${acaoPt(c)} · ${!semNome(c.nome) ? c.nome : c.arquivo && !/^[0-9a-f]{16}$/.test(c.arquivo) ? c.arquivo : 'sem nome, ' + c.nome}`;
const mesmoMov = (a, b) => (!a.acao || !b.acao || a.acao === b.acao) && a.nome.toLowerCase() === b.nome.toLowerCase() || !!a.acao && a.acao === b.acao && subacao(a) != null && subacao(a) === subacao(b);
/* O par de um clipe em outra skin: o mesmo nome na mesma ação, senão a mesma ação com o mesmo número, senão o primeiro dela. Nunca outra ação. */
function equivalente(L, c) {
  const S = L.filter(x => mesmoMov(x, c)), n = x => (/(\d+)/.exec(semNome(x.nome) ? '' : x.nome) || [])[1];
  return S.find(x => x.nome === c.nome) || S.find(x => x.nome.toLowerCase() === c.nome.toLowerCase()) || S.find(x => n(x) && n(x) === n(c)) || S[0] || null;
}
function porAcao(L) { const G = new Map(); for (const c of L) { if (!G.has(c.acao)) G.set(c.acao, []); G.get(c.acao).push(c); } return [...G]; }
function encherMov(p) {
  if (p.movDe !== p.id) {
    const ident = p.movDe = p.id; p.ordem = null; p.sel.replaceChildren(h('option', { value: p.clipe || '' }, p.clipe || 'Lendo movimentos'));
    cenas.clipes(ident).then(L => { if (p.movDe !== ident) return; const G = porAcao(L); p.ordem = G.flatMap(x => x[1]);
      p.sel.replaceChildren(...G.map(([a, C]) => h('optgroup', { label: a.replace(/^./u, x => x.toUpperCase()) }, C.map(c => h('option', { value: c.nome }, rotuloClipe(c)))))); marcarMov(p); }, () => { if (p.movDe === ident) p.movDe = ''; });
  }
  marcarMov(p);
}
/* Um botão por ação do personagem ativo. Com os movimentos vinculados, vale para todos. */
const ORDEM = ['Corrida', 'Parado', 'Ataque', 'Q', 'W', 'E', 'R'], acaoCurta = c => acaoPt(c).replace(/^Habilidade /, '');
function montarAcoes() {
  const p = atual(), cx = $('acoes'), L = p && p.ordem || [], G = new Map(); for (const c of L) { const k = acaoCurta(c); if (!/^(Outro|Habilidade|Emote)$/.test(k) && !G.has(k)) G.set(k, c); }
  const run = parecido(L, 'Run', 'corrida'); if (run && G.has(acaoCurta(run))) G.set(acaoCurta(run), run);
  const K = [...G.keys()].sort((a, b) => (ORDEM.indexOf(a) + 1 || 99) - (ORDEM.indexOf(b) + 1 || 99)), chave = p ? p.id + '|' + K.join() : '', agora = p && p.clipe ? acaoCurta({ nome: p.clipe, acao: p.acao }) : '';
  if (cx.dataset.de !== chave) { cx.dataset.de = chave; cx.replaceChildren(...K.map(k => h('button', { type: 'button', 'data-k': k, title: `${rotuloClipe(G.get(k))}. As outras versões estão na lista de cada personagem`, onclick: () => { const q = atual(); if (q) escolherMov(q, G.get(k)); } }, k))); }
  for (const b of cx.children) aperta(b, b.dataset.k === agora);
}
function marcarMov(p) {
  if (p === atual()) montarAcoes();
  const n = p.ordem ? p.ordem.length : 0, L = letraDe(p); p.sel.value = p.clipe || ''; p.sel.disabled = !n; p.ant.disabled = p.prox.disabled = n < 2;
  p.sel.setAttribute('aria-label', `Movimento de ${L}`); p.ant.setAttribute('aria-label', `Movimento anterior de ${L}`); p.prox.setAttribute('aria-label', `Próximo movimento de ${L}`);
}
function andarMov(p, d) { const L = p.ordem; if (!L || L.length < 2) return; const i = L.findIndex(c => c.nome === p.clipe); escolherMov(p, L[i < 0 ? 0 : (i + d + L.length) % L.length]); }
/* A última escolha vence: cada pedido leva um número, e resposta de pedido velho não muda nada. */
function escolherMov(p, c) { p.pediu = (p.pediu || 0) + 1; p.clipe = c.nome; p.acao = c.acao; rotular(); carregar(p); guardar(); if (E.juntos && E.n > 1) propagar(p, c); }
async function propagar(p, c) {
  const faltou = [];
  await Promise.all(visiveis().filter(o => o !== p).map(async o => {
    const t = o.pediu = (o.pediu || 0) + 1, vale = () => o.pediu === t && E.juntos && visiveis().includes(o);
    try { let L, ident; do { ident = o.id; L = await cenas.clipes(ident); if (!vale()) return; } while (o.id !== ident);
      const n = equivalente(L, c); if (!n) faltou.push(o); else if (n.nome !== o.clipe) { o.clipe = n.nome; o.acao = n.acao; carregar(o); } }
    catch { if (vale()) faltou.push(o); }
  }));
  rotular(); guardar(); if (faltou.length && p.clipe === c.nome) recado(`${faltou.map(letraDe).join(', ')} sem ${acaoPt(c)} equivalente. Ficou no movimento anterior.`);
}
function vincular() { E.juntos = !E.juntos; const p = atual(); rotular(); guardar(); if (E.juntos && p && p.clipe && E.n > 1) propagar(p, { nome: p.clipe, acao: p.acao || '' }); }
/* Barra do topo: vínculo dos movimentos e o que se desenha no corpo. */
function barra() {
  const v = visiveis().filter(p => p.clipe && p.acao), c = v.map(p => ({ nome: p.clipe, acao: p.acao })), difere = c.some(x => !mesmoMov(x, c[0])), b = $('vincular');
  b.hidden = E.n < 2; aperta(b, E.juntos); b.classList.toggle('difere', E.juntos && difere); poe($('vincular-texto'), !E.juntos ? 'Movimentos soltos' : difere ? 'Vinculados, ações diferentes' : 'Movimentos vinculados');
  b.title = (E.juntos ? 'Trocar um movimento troca o equivalente nos outros. Clique para soltar' : 'Cada personagem tem o seu movimento. Clique para vincular') + ' (S)';
  const R = $('btn-rastro'), modo = E.gradual ? 'Gradual' : 'Fixo'; poe(R, modo); R.title = E.gradual ? 'O rastro some aos poucos. Clique para deixar o caminho inteiro' : 'O caminho inteiro fica na tela. Clique para sumir aos poucos'; R.setAttribute('aria-label', `Rastro ${modo}. ${R.title}`);
  const P = visiveis().filter(pronta), sem = P.length > 0 && !P.some(p => p.cena.juntas);
  for (const [k, i] of Object.entries(COM_BOTAO)) if (k !== 'contornos') { const x = $(i); aperta(x, E.camadas[k]); x.disabled = sem; x.title = sem ? 'Esta cena não trouxe a posição das articulações' : { partes: 'Articulações que as curvas medem (P)', ligacoes: 'Liga os pontos pelo esqueleto (J)', trajetoria: 'Caminho da articulação em destaque (U)' }[k]; }
}
function parecido(L, nome, acao) { return L.find(c => c.nome === nome) || L.find(c => c.nome.toLowerCase() === String(nome || 'run').toLowerCase()) || (acao && L.find(c => c.acao === acao)) || null; }
/* Sem acento, e também sem pontuação: "kaisa" acha Kai'Sa. */
const indice = x => { const a = semAcento(x); return a + ' ' + a.replace(/[^a-z0-9 ]/g, ''); };
const letraDe = p => LETRAS[paineis.indexOf(p)] || '', tintaDe = p => TINTAS[paineis.indexOf(p)] || COR.ref;
const par = () => [atual(), referencia()].filter(pronta);
/* Uma skin por id: importar de novo o mesmo pacote atualiza a ficha em vez de repetir. */
function juntar(L) {
  const novas = (Array.isArray(L) ? L : []).filter(s => s && s.id != null).map(s => ({ id: String(s.id), campeao: String(s.campeao || s.id), nome: String(s.nome || s.campeao || s.id), slot: Number(s.slot) || 0, croma: !!s.croma, pacote: !!s.pacote, base: s.base ? String(s.base) : '', tipo: s.tipo ? String(s.tipo) : 'campeao', indisponivel: s.indisponivel ? String(s.indisponivel) : '', en: [s.nome_en, s.id_riot].filter(x => x != null).join(' ') }));
  for (const s of novas) s.procura = indice([s.campeao, s.nome, s.en, s.id].join(' '));
  const m = new Map(catalogo.map(s => [s.id, s])); for (const s of novas) m.set(s.id, s);
  catalogo = [...m.values()]; return novas.map(s => m.get(s.id));
}
const porId = ident => catalogo.find(s => s.id === ident);
const visiveis = () => paineis.slice(0, E.n);
const atual = () => paineis[ativo];
const pronta = p => p && p.cena;
function referencia() { const p = E.ref ? paineis[E.ref - 1] : null; return p && E.ref <= E.n && E.ref - 1 !== ativo && p.cena ? p : null; }

/* ---------------------------------------------------------------- painéis */
function criarPainel(ident, clipe) {
  const p = { uid: proximo++, id: ident, clipe, estado: 'espera', cena: null, erro: '', corte: null, vez: 0, desde: 0 };
  p.tela = h('canvas', { role: 'img' }); p.g = p.tela.getContext('2d');
  p.atualizarMira = () => { if (visiveis().includes(p) && p.escala) desenharPainel(p, ...p.escala); };
  const eu = () => paineis.indexOf(p), so = f => x => { x.stopPropagation(); f(); };
  p.num = h('button', { class: 'num', type: 'button', onclick: so(() => ativar(eu())) });
  p.b = h('b'); p.selo = h('span', { class: 'selo', title: 'Importada de um .fantome seu' }, 'Minha');
  p.quem = h('button', { class: 'quem', type: 'button', onclick: so(() => abrirEscolha(eu())) }, p.b, p.selo, icone('i-seta'));
  p.sel = h('select', { class: 'mov-sel', onchange: () => { const c = (p.ordem || []).find(x => x.nome === p.sel.value); if (c) escolherMov(p, c); } });
  p.ant = h('button', { class: 'passo', type: 'button', title: 'Movimento anterior', onclick: so(() => andarMov(p, -1)) }, icone('i-esq')); p.prox = h('button', { class: 'passo', type: 'button', title: 'Próximo movimento', onclick: so(() => andarMov(p, 1)) }, icone('i-dir'));
  p.mov = h('div', { class: 'mov', onclick: e => e.stopPropagation() }, h('label', null, h('span', null, 'Movimento'), p.sel), p.ant, p.prox);
  p.tirar = h('button', { class: 'tirar', type: 'button', title: 'Tirar da tela', onclick: so(() => remover(eu())) }, icone('i-fechar'));
  p.marcador = h('p', { class: 'marcador' }); p.etiqueta = h('p', { class: 'onde' }); p.placar = h('div', { class: 'placar' }); p.aviso = h('div', { class: 'aviso', hidden: true }); p.motor = h('p', { class: 'motor', hidden: true }); p.avisoCorte = h('button', { class: 'corte', type: 'button', hidden: true, title: 'Enquadrado no corpo: arma, capa ou efeito pode sair da tela neste clipe. Clique para ver tudo (H)', onclick: so(() => enquadrar('tudo')) }, 'Recorte possível', h('b', null, 'Ver inteiro')); p.modelo = p.mira = p.ponteiro = p.lugar = null;
  p.lidoA = h('b'); p.lidoB = h('span'); p.lidoC = h('small'); p.lidoD = h('span'); p.lidoJ = h('span', { class: 'osso' }); p.leitura = h('div', { class: 'leitura', hidden: true }, p.lidoA, p.lidoB, p.lidoD, p.lidoJ, p.lidoC);
  p.juntaNome = h('b'); p.juntaOsso = h('small'); p.junta = h('div', { class: 'leitura junta', hidden: true }, p.juntaNome, p.juntaOsso);
  /* Só escuta: não segura o ponteiro nem cancela nada. No toque a leitura fica até tocar em outro lugar. */
  for (const n of ['pointermove', 'pointerdown', 'mousemove']) p.tela.addEventListener(n, e => mirar(p, e));
  arrastarPalco(p); p.tela.addEventListener('click', e => { if (p.arrastou) p.arrastou = false; else fixarFace(p, e); }); p.tela.addEventListener('pointerleave', e => { if (e.pointerType !== 'touch') largarMira(p); }); for (const n of ['pointercancel', 'mouseleave']) p.tela.addEventListener(n, () => largarMira(p));
  p.area = h('div', { class: 'area' }, p.tela, p.marcador, p.etiqueta, p.motor, p.avisoCorte, p.leitura, p.junta, p.aviso);
  p.el = h('article', { class: 'painel', onclick: () => ativar(eu()) }, h('header', { class: 'cabeca' }, p.num, p.quem, p.mov, p.tirar), p.area, p.placar);
  return p;
}
const nomeDe = p => { const s = porId(p.id); return s ? s.nome : p.id; };
const curtoDe = p => { const s = porId(p.id); return s ? s.pacote ? s.nome + ' (minha)' : s.campeao + (s.slot ? ' ' + s.slot : '') : p.id; };
function rotular() {
  visiveis().forEach((p, i) => {
    const n = LETRAS[i], muitos = E.n > 2; p.el.style.setProperty('--p', TINTAS[i]);
    p.num.textContent = n; p.num.disabled = !muitos; p.num.title = muitos ? 'Comparar a partir deste' : ''; p.num.setAttribute('aria-label', muitos ? `Tornar ${n} o ativo` : `Lado ${n}`); aperta(p.num, i === ativo);
    p.b.textContent = nomeDe(p); encherMov(p); const original = !!PROJ.r && p.id === seguido.base; p.selo.hidden = !original && !(porId(p.id) || {}).pacote; poe(p.selo, original ? 'Original' : virtuais.has(p.id) && PROJ.r ? 'Ao vivo' : 'Minha'); p.selo.title = original ? 'A skin da Riot que o projeto troca' : virtuais.has(p.id) ? 'Acompanha a edição de um projeto' : 'Importada de um .fantome seu';
    p.quem.title = `${nomeDe(p)}. Trocar personagem ou skin`; p.quem.setAttribute('aria-label', `Trocar personagem e skin de ${n}: ${nomeDe(p)}`);
    p.tirar.setAttribute('aria-label', `Tirar ${n} da tela`); p.tirar.hidden = !muitos;
    p.tela.setAttribute('aria-label', `${nomeDe(p)}, ${p.clipe || ''}, câmera ${nomeVista(E.vista)}`);
    p.el.classList.toggle('ativo', muitos && i === ativo); p.el.classList.toggle('ref', muitos && i !== ativo && E.ref === i + 1);
  });
  sincronizar(); barra();
  const a = atual(), r = paineis[E.ref - 1]; $('alvo').textContent = a ? `${LETRAS[ativo]}: ${curtoDe(a)}` + (r && E.ref <= E.n && r !== a ? `   ${LETRAS[E.ref - 1]}: ${curtoDe(r)}` : '') : '';
}
function arrumar() {
  if (ativo >= E.n) ativo = 0;
  const v = visiveis(), palco = $('palco');
  if (palco.children.length !== v.length || v.some((p, i) => palco.children[i] !== p.el)) palco.replaceChildren(...v.map(p => p.el));
  segmento($('grade'), [1, 2, 4, 8].map(n => [n, String(n), n + (n > 1 ? ' personagens' : ' personagem')]), E.n, comparar);
  $('adicionar').disabled = E.n >= TETO;
  rotular(); selReferencia(); medirPalco(); conteudo();
}
function comparar(n) {
  n = Math.max(1, Math.min(TETO, n));
  while (paineis.length < n) { const s = sugestao(); if (!s) { recado('O catálogo não tem mais skins para acrescentar.'); break; } const a = atual(), p = criarPainel(s.id, a ? a.clipe : null); p.acao = a ? a.acao : ''; paineis.push(p); }
  E.n = Math.min(n, paineis.length); if (E.n < 3) { ativo = 0; E.ref = E.n; if (E.n < 2) E.ref = 0; }
  arrumar(); guardar();
  visiveis().forEach(p => { if (p.estado === 'espera') carregar(p); });
}
function sugestao() {
  const usados = new Set(paineis.map(p => p.id)), livre = s => !s.indisponivel;
  for (const nome of DEMO ? [] : ELENCO) { const s = catalogo.find(x => x.slot === 0 && !x.pacote && livre(x) && semAcento(x.campeao) === semAcento(nome)); if (s && !usados.has(s.id)) return s; }
  return catalogo.find(s => livre(s) && (DEMO || s.slot === 0 && !s.pacote) && !usados.has(s.id)) || catalogo.find(livre);
}
function remover(i) {
  if (E.n < 2 || !paineis[i]) return;
  const [p] = paineis.splice(i, 1); soltarModelo(p); if (p.corte) p.corte.abort(); p.vez++;
  E.n--; if (E.ref > i + 1) E.ref--; else if (E.ref === i + 1) E.ref = 0;
  mudarAtivo(ativo > i ? ativo - 1 : Math.min(ativo, E.n - 1));
  if (E.n < 3) { ativo = 0; E.ref = 2; }
  arrumar(); guardar();
}
/* Trocar o painel ativo não move o instante: em ms o cursor fica, em fase também. */
function mudarAtivo(i) {
  if (E.ref === i + 1 && E.n > 1) E.ref = ativo !== i ? ativo + 1 : 0;
  ativo = Math.max(0, i);
}
function ativar(i) { if (E.n < 3 || i < 0 || i >= E.n || i === ativo) return; mudarAtivo(i); rotular(); selReferencia(); conteudo(); guardar(); }

function estadoDoPainel(p) {
  const a = p.aviso; clearInterval(p.pulso);
  p.el.setAttribute('aria-busy', String(p.estado === 'carregando'));
  if (p.estado === 'pronto') { a.hidden = true; return; }
  a.hidden = false; a.className = 'aviso' + (p.estado === 'erro' ? ' erro' : p.cena ? ' canto' : '');
  if (p.estado === 'erro') a.replaceChildren(icone('i-aviso'), h('p', null, p.erro), h('button', { class: 'bt', type: 'button', onclick: x => { x.stopPropagation(); carregar(p); } }, 'Tentar de novo'));
  else if (p.cena) a.replaceChildren('Atualizando');
  else {
    const t = h('p', { class: 'sub' }, 'Preparando a cena'); a.replaceChildren(h('div', { class: 'andando' }), t);
    p.pulso = setInterval(() => { const s = Math.round((performance.now() - p.desde) / 1000); if (s > 1) t.textContent = `Desenhando os quadros, ${s} s`; }, 1000);
  }
}
/* `junto`: devolve a cena em vez de mostrá-la, para todos os painéis trocarem de câmera no mesmo quadro. */
async function carregar(p, junto) {
  const mantem = junto && !!p.cena;
  if (p.corte) p.corte.abort(); clearTimeout(completa);
  const corte = p.corte = new AbortController(), vez = ++p.vez, vale = () => vez === p.vez;
  if (!mantem) p.cena = null;
  p.estado = 'carregando'; p.erro = ''; p.desde = performance.now(); estadoDoPainel(p); if (!mantem) conteudo();
  try {
    const L = await cenas.clipes(p.id); if (!vale()) return;
    if (!L.length) throw new Error('Esta skin não tem clipe que se possa tocar aqui.');
    if (!L.some(c => c.nome === p.clipe)) { const pedido = p.clipe; p.clipe = ((pedido && equivalente(L, { nome: pedido, acao: p.acao || '' })) || parecido(L, 'Run', 'corrida') || L[0]).nome; if (pedido) recado(`${nomeDe(p)} não tem ${pedido}. Mostrando ${p.clipe}.`); }
    p.acao = L.find(c => c.nome === p.clipe).acao;
    rotular();
    const id = p.id, clipe = p.clipe, pronto = await cenas.obter({ id, clipe, vista: E.vista, rapido: rapido(id, clipe), sinal: corte.signal, vale });
    if (!pronto) return; const { cena: c, obj } = pronto; if (!vale()) return soltarObjeto(obj);
    const extra = cenas.detalheGuardado(id, clipe); if (E.extras && extra && !c.extras) somarExtras(c, extra, id);
    const entra = () => { if (!vale()) return soltarObjeto(obj); p.cena = c; p.estado = 'pronto'; if (obj) { soltarModelo(p); p.modelo = novoModelo(c, 'wasm'); p.modelo.obj = obj; p.modelo.motivo = obj.avisos || ''; } estadoDoPainel(p); chegar(p); };
    if (junto) return entra;
    entra();
    if (!E.sel) usarConjunto(0, c);
    guardar(); selReferencia(); conteudo();
    extrasDoPar(); completarDepois();
  } catch (x) {
    if (!vale() || x.name === 'AbortError') return;
    const falha = () => { if (vale()) { p.cena = null; p.estado = 'erro'; p.erro = x.message || 'Falhou sem dizer por quê.'; estadoDoPainel(p); } };
    if (junto) return falha;
    falha(); conteudo(); completarDepois();
  }
}
/* ---- o que a prévia não traz: imagens, contornos e medidas OpenCV. São segundos de conta e centenas de MB no servidor: só para quem ligou os contornos, pediu a Visão 2D ou escolheu uma medida dela. O par primeiro, uma cena por vez. */
let completa = 0, pediuVisao = false;
const escolhida = f => (E.sel || []).some(f), querVisao = () => DEMO || pediuVisao || E.camadas.contornos || escolhida(k => /^cv:/.test(k));
function completarDepois(ms = 1200) { clearTimeout(completa); if (!querVisao()) return; completa = setTimeout(completar, ms); }
/* A cena girada à mão é a mesma cena: o que chega depois é da original dela, `de`. */
const cenaDe = p => p.cena && (p.cena.de || p.cena), naTela = c => visiveis().some(p => cenaDe(p) === c);
async function completar() {
  const v = visiveis(); if (!querVisao() || v.some(p => p.estado === 'carregando')) return;      // quem está carregando chama de novo ao terminar
  const p = [...par(), ...v].find(p => p.cena && p.cena.previa && !p.cena.completando && !p.cena.falhaImagem); if (!p || v.some(x => x.cena && x.cena.completando)) return;
  const c = p.cena; c.completando = true; motores();
  try {
    const f = await cenas.completa(c, () => naTela(c));
    if (!cenas.somarCompleta(c, f)) trocarCena(c, f);
  } catch (x) { if (x.name !== 'AbortError') { console.error(x); c.falhaImagem = x.message || 'a leitura falhou'; } }
  c.completando = false; conteudo(); completarDepois(60);
}
/* A cena completa discorda da prévia: vale a completa, inteira, sem misturar. */
function trocarCena(c, f) {
  cenas.substituir(c, f);
  for (const p of visiveis()) if (p.cena === c) p.cena = f; extrasDoPar();
}
/* O instante, a pausa, a seleção e os filtros não mudam. A câmera antiga fica no ar até a nova estar pronta em todos. */
let trocaVista = 0;
async function mudarVista(v) {
  soltarGiro(); if (v === E.vista || !CAMERAS.some(c => c[0] === v)) return;
  E.vista = v; LENTE.x = LENTE.y = 0; const vez = ++trocaVista; controles(); rotular(); guardar();
  paineis.slice(E.n).forEach(p => { if (p.corte) p.corte.abort(); p.vez++; p.cena = null; p.estado = 'espera'; });
  const prontas = await Promise.all(visiveis().map(p => carregar(p, true)));
  for (const f of prontas) if (f) f();      // a que perdeu a vez só solta a malha que preparou
  if (vez !== trocaVista) return;
  if (!E.sel) { const p = visiveis().find(pronta); if (p) usarConjunto(0, p.cena); }
  selReferencia(); conteudo(); extrasDoPar(); completarDepois();
}
const vizinha = d => { const i = CAMERAS.findIndex(v => v[0] === E.vista); mudarVista(CAMERAS[(i + d + CAMERAS.length) % CAMERAS.length][0]); };
/* As medidas completas também custam segundos: chegam com a lista de métricas ou a comparação aberta, ou se uma escolhida não veio na prévia. Falhou, só tenta de novo a pedido. */
const querMedidas = c => DEMO || E.lateral || comparando || escolhida(k => !/^cv:/.test(k) && !c.metricas.has(k));
function extrasDoPar(denovo) { for (const p of par()) if (denovo || !p.cena.falhou && querMedidas(p.cena)) buscarExtras(p); medindo(); }
function medindo() {
  const L = par(), n = L.filter(p => p.cena.extras === true).length, busca = L.some(p => p.cena.extras === 'buscando');
  poe($('medindo'), !L.length ? '' : busca ? `medindo ${n + 1} de ${L.length}` : n < L.length && L.some(p => querMedidas(p.cena)) ? 'medidas incompletas' : '');
  $('comparar').disabled = !L.length;
}
async function buscarExtras(p) {
  const c = cenaDe(p); if (!c || c.extras) return;
  c.extras = 'buscando'; c.falhou = false; peExtras(); medindo();
  try {
    somarExtras(c, await cenas.detalhe(c, () => naTela(c)), c.ident);
  } catch (x) { c.extras = false; if (x.name === 'AbortError') return medindo(); c.falhou = true; c.avisos = [...new Set([...c.avisos, 'Medidas completas: ' + x.message])]; medindo(); recado(`Medidas completas de ${curtoDe(p)}: ${x.message}`); }
  conteudo();
}

/* ---------------------------------------------------------------- tempo, de relogio.js: `relogio.pos` vai de 0 a 1 no trecho da régua */
const relogio = window.Relogio.criar({
  ajustes: E, ativa: () => pronta(atual()), prontas: () => visiveis().filter(pronta).map(p => p.cena), montar: () => montarConteudo(), medir() { medirDoca(); medirPalco(false); }, desenhar: () => desenhar(),
  aoTocar(v) { trocaIcone($('t-tocar'), v ? 'i-pausar' : 'i-tocar'); $('t-tocar').setAttribute('aria-label', v ? 'Pausar' : 'Tocar'); }
});
const { duracao, alcance, mestre, linhaDoTempo, quadroEm, poseEm, lugares, irPara, passo, tocar, redesenhar, atualizarLocal } = relogio;
/* Coberto por uma pintura ou um efeito ampliado, o palco não desenha nem toca. */
const cobrirPalco = sim => relogio.mostrar(!sim);
let docaEm = 0, listaEm = 0;

/* ---------------------------------------------------------------- palco */
function medirPalco(agendar = true) {
  DOCA = null;
  const palco = $('palco'), w = palco.clientWidth, alto = palco.clientHeight, n = E.n;
  let cols = 1, melhor = 0;
  if (estreita()) cols = n > 1 ? 2 : 1;
  else for (let c = 1; c <= n; c++) { const t = Math.min(w / c, alto / Math.ceil(n / c)); if (t > melhor + 1) { melhor = t; cols = c; } }
  if (palco.style.getPropertyValue('--cols') !== String(cols)) palco.style.setProperty('--cols', cols);
  for (const p of visiveis()) {
    const pequeno = p.el.clientWidth < 400 || p.el.clientHeight < 340;
    if (p.el.classList.contains('pequeno') !== pequeno) p.el.classList.toggle('pequeno', pequeno);
  }
  placares(); for (const p of visiveis()) { p.w = p.area.clientWidth; p.h = p.area.clientHeight; }
  if (agendar) redesenhar();
}
/* A métrica em destaque: a última escolhida, ou a que está sob o ponteiro nas curvas. */
let foco = '', sobre = '', falhouLigar = false;
/* Só acha o osso pelo nome que a métrica traz. `A → B` precisa dos dois. Sem nome exato não há marca: nada de palpite. */
function partesDe(c, m) {
  if (!c.juntas || !m || !m.osso) return null;
  const L = m.osso.split('→').map(x => x.trim()).filter(Boolean); if (!L.length || !L.every(n => Object.hasOwn(c.juntas, n))) return null;
  if (L.length === 1) return { pontos: L, linhas: [] };
  const sobe = (de, ate) => { const r = [de]; while (r.at(-1) !== ate) { const n = Object.hasOwn(c.pais, r.at(-1)) ? c.pais[r.at(-1)] : null; if (!n || r.includes(n)) return null; r.push(n); } return r; };
  return { pontos: L, linhas: L.slice(1).map((b, i) => (sobe(b, L[i]) || sobe(L[i], b) || [L[i], b]).filter(n => Object.hasOwn(c.juntas, n))) };
}
function desenharCorpo(g, c, i, X, Y, cor, w, fr, ponteiro) {
  if (!c.juntas) return null; let sob = null; const J = n => meio(c.juntas[n][i], c.juntas[n][i + 1], fr), risca = (L, l, t) => { const P = L.map(J).filter(Boolean); if (P.length < 2) return; g.strokeStyle = t; g.lineWidth = l; g.beginPath(); P.forEach((v, k) => k ? g.lineTo(X(v), Y(v)) : g.moveTo(X(v), Y(v))); g.stroke(); };
  const bola = (v, r, t) => { g.fillStyle = t; g.beginPath(); g.arc(X(v), Y(v), r, 0, 7); g.fill(); };
  if (E.camadas.esqueleto) { for (const n of Object.keys(c.juntas)) { const a = J(n), pai = Object.hasOwn(c.pais, n) ? c.pais[n] : null; if (pai && Object.hasOwn(c.juntas, pai)) { risca([pai, n], 3, '#010a1390'); risca([pai, n], 1.4, '#e3e9eec0'); } if (a) bola(a, 2, '#e3e9ee'); } }
  const L = window.Ligacoes; if (L && typeof L.desenhar === 'function') { g.save(); try { sob = L.desenhar(g, c, i, X, Y, cor, w, { partes: E.camadas.partes, ligacoes: E.camadas.ligacoes, trajetoria: E.camadas.trajetoria, alvo: sobre || foco, curvas: curvasCache, fracao: fr, gradual: E.gradual, ponteiro: E.camadas.partes ? ponteiro : null }); } catch (x) { if (!falhouLigar) { falhouLigar = true; console.error(x); recado('As ligações não puderam ser desenhadas.'); } } g.restore(); }
  if (!ponteiro) return null; if (sob && Number.isFinite(sob.x) && Number.isFinite(sob.y)) return sob; if (!E.camadas.esqueleto) return null;
  /* No Esqueleto completo, o osso mais perto, com o nome do arquivo. */
  let perto = 9; sob = null; for (const n of Object.keys(c.juntas)) { const a = J(n), d = a ? Math.hypot(X(a) - ponteiro[0], Y(a) - ponteiro[1]) : Infinity; if (d < perto) { perto = d; sob = { x: X(a), y: Y(a), osso: n, nome: n }; } }
  return sob;
}
/* ---------------------------------------------------------------- malha em WebAssembly, de modelo.js. A imagem do servidor fica no ar até a malha estar pronta e volta se algo falhar. */
const semRapido = new Set();
function semModelo(c) {
  if (!E.wasm) return 'WebAssembly desligado nos Ajustes'; if (!cenas.trouxeMalha(c)) return 'esta página não trouxe a malha';
  if (typeof WebAssembly !== 'object') return 'este navegador não tem WebAssembly'; if (!temMotor()) return 'o motor da malha não carregou'; return c.projecao ? '' : 'a cena não trouxe a projeção';
}
/* Curva de uma face no tempo, de distorcao.js. Sem o arquivo, nada muda. */
function distorce(nome, ...a) { const D = window.Distorcao; if (D && typeof D[nome] === 'function') try { D[nome](...a); } catch (x) { console.error(x); } }
function soltarModelo(p) { const m = p.modelo; p.modelo = p.pintura = null; if (!m) return; distorce('limpar', p); m.corte.abort(); clearTimeout(m.nitidez); soltarObjeto(m.obj); m.obj = m.tela = null; }
/* Um modelo por personagem à vista, preso à cena que ele desenha. Cena trocada, o modelo dela sai junto. */
function modelos() {
  const v = visiveis(); for (const p of paineis) { if (!v.includes(p) || !p.cena) soltarModelo(p); else if (!p.modelo || p.modelo.cena !== p.cena) pedirModelo(p); }
  /* Sem malha e ainda sem imagem não há o que mostrar: volta ao caminho da cena completa. */
  for (const p of v) if (p.cena && p.cena.previa && p.modelo.estado === 'imagens') { if (E.wasm) semRapido.add(p.cena.ident + '|' + p.cena.clipe); soltarModelo(p); carregar(p); }
  motores();
}
const rapido = (id, clipe) => !DEMO && E.wasm && temMotor() && !semRapido.has(id + '|' + clipe);
const novoModelo = (c, estado, motivo = '') => ({ cena: c, estado, motivo, obj: null, tela: null, corte: new AbortController(), i: -1, fr: 0, rapido: false, px: 0, ver: '', quando: -1e9, fator: .8, nitido: 100, custo: 0, nitidez: 0 });
function pedirModelo(p) {
  soltarModelo(p); const c = p.cena, motivo = semModelo(c), m = p.modelo = novoModelo(c, motivo ? 'imagens' : 'preparando', motivo), vale = () => p.modelo === m && p.cena === c; if (motivo) return;
  cenas.prepararModelo(c, m.corte.signal, vale).then(o => { if (!vale()) return soltarObjeto(o); m.obj = o; m.estado = 'wasm'; m.motivo = o.avisos || ''; }, x => { if (vale() && x.name !== 'AbortError') falhouModelo(m, x); }).then(() => { motores(); redesenhar(); });
}
function falhouModelo(m, x) { console.error(x); const dono = paineis.find(p => p.modelo === m); if (dono) distorce('limpar', dono); soltarObjeto(m.obj); m.obj = m.tela = null; m.estado = 'imagens'; m.motivo = String(x && x.message || x); }
/* A malha na pose pedida. Toda pose pedida é desenhada, nos dois lados; em movimento quem cede é a resolução, pelo custo medido só em movimento. Devolve o modelo, com a pose que está mesmo na tela em m.i e m.fr. */
function poseDoModelo(p, c, i, fr, zoom, janela) {
  const m = p.modelo; if (!m || m.cena !== c || !m.obj) return null;
  const agora = performance.now(), olha = janela.join(), mudou = m.i !== i || m.fr !== fr || m.olha !== olha, recente = agora - m.quando < 150, rapido = relogio.tocando || mudou && recente, arredonda = x => Math.max(160, Math.min(1536, Math.ceil(x / 32) * 32));
  const pleno = arredonda(zoom * janela[2] * Math.min(2, devicePixelRatio || 1)), px = rapido && E.nitidez !== 'fixa' ? Math.min(pleno, arredonda(pleno * m.fator)) : pleno;
  if (m.tela && m.ver === E.ver && !mudou && (m.px === px && m.rapido === rapido || m.rapido && !relogio.tocando && recente)) return m;      // a qualidade cheia vem pelo relógio de m.nitidez
  try { m.tela = m.obj.desenhar(i, px, E.ver, fr, rapido, janela); p.pintura = null; if (!m.tela) throw new Error('o motor não devolveu o desenho'); } catch (x) {
    if (/modo desconhecido/.test(x && x.message) && E.ver !== 'textura') { recado(`O motor daqui ainda não desenha ${VERES[E.ver]}.`); E.ver = 'textura'; conteudo(); return m.tela ? m : null; }
    falhouModelo(m, x); conteudo(); return null;
  }
  if (rapido) {
    const ms = (performance.now() - agora) * (pleno / px) ** 2; m.custo = m.custo ? m.custo * .7 + Math.min(ms, m.custo * 4) * .3 : ms;
    const alvo = Math.max(.6, Math.min(1, Math.sqrt(22 / E.n / Math.max(.1, m.custo)))); if (Math.abs(alvo - m.fator) > .12 || alvo === 1) m.fator = alvo;
  }
  const nitido = Math.round(px / pleno * 100); if (nitido !== m.nitido) { m.nitido = nitido; seloMotor(p); }
  if (mudou) m.quando = agora; Object.assign(m, { i, fr, px, rapido, olha, ver: E.ver }); clearTimeout(m.nitidez); if (rapido) m.nitidez = setTimeout(redesenhar, 200); return m;
}
/* O selo de um painel só aparece quando há o que dizer: a junta que o zoom segue, a malha que não está pronta, a resolução que baixou ou o OpenCV que foi pedido e não chegou. */
function seloMotor(p) {
  const m = p.cena && p.modelo; if (!m) { p.motor.hidden = true; return; }
  const w = m.estado === 'wasm', segue = LENTE.osso ? `Seguindo ${LENTE.osso}` : '', falta = !p.cena.previa || !querVisao() ? '' : p.cena.falhaImagem ? 'sem OpenCV' : 'Lendo com OpenCV', baixa = w && m.nitido < 98;
  const classe = 'motor ' + m.estado + (baixa ? ' baixa' : '');
  if (p.motor.className !== classe) p.motor.className = classe;
  const calado = w && !baixa && !falta && !segue; if (p.motor.hidden !== calado) p.motor.hidden = calado;
  poe(p.motor, w ? [segue, baixa && `Nitidez ${m.nitido}%`, falta].filter(Boolean).join(', ') : m.estado === 'preparando' ? 'Preparando a malha' : E.ver !== 'textura' ? `Imagens: ${m.motivo}` : 'Imagens');
  p.motor.title = w ? 'Malha desenhada aqui com WebAssembly.' + (baixa ? ' Resolução reduzida para manter a fluidez. Volta ao parar, ou escolha Nitidez fixa.' : '') + (p.cena.falhaImagem ? ` As imagens não vieram: ${p.cena.falhaImagem}` : falta ? ' As imagens, os contornos e as medidas OpenCV chegam em seguida.' : '') + (m.motivo ? ' ' + m.motivo : '') : m.estado === 'preparando' ? 'Mostrando a imagem até a malha ficar pronta' : `Mostrando as imagens prontas: ${m.motivo}`;
}
/* O que está na tela de cada um: malha ou imagem, e por quê. */
function motores() {
  const v = visiveis().filter(p => p.cena && p.modelo), usa = v.some(p => p.modelo.obj), outro = E.ver !== 'textura', s = $('ver-modo');
  for (const p of visiveis()) seloMotor(p);
  s.value = E.ver; s.disabled = v.length > 0 && !v.some(p => p.modelo.estado !== 'imagens') && !outro; s.title = s.disabled ? `Só Textura: ${v[0].modelo.motivo}` : 'Como mostrar o corpo (Z)';
  $('legenda').hidden = !(outro && usa); const M = MAPAS[E.ver], barra = $('legenda-calor'); barra.hidden = !M; barra.classList.toggle('meia', E.ver === 'forma');
  if (M) { ['l-menos', 'l-zero', 'l-mais'].forEach((k, j) => poe($(k), M.pontas[j])); barra.setAttribute('aria-label', `Escala fixa de cor: ${M.pontas.filter(Boolean).join(', ')}. Nas pontas a cor não muda mais`); }
  poe($('legenda-texto'), M ? `${M.nota} Contra o repouso. Aponte para ler${window.Distorcao ? ' e clique para acompanhar a face no tempo' : ''}. OpenCV segue a pintura original.` : E.ver === 'grade' ? GRADE : 'Contornos e medidas OpenCV seguem a pintura original.');
  $('legenda').title = (M ? 'Além da ponta da escala a cor não muda mais. ' : '') + 'Contornos e medidas OpenCV continuam lidos da pintura original.';
  $('motor-wasm').checked = E.wasm; $('escala-fisica').checked = E.fisica;
  const P = visiveis().filter(pronta), falta = P.filter(p => !porMetro(p.cena)); poe($('fisica-nota'), falta.length ? `Indisponível: ${falta.map(letraDe).join(', ')} sem a escala do arquivo.` : E.fisica ? 'Um metro e o chão ficam no mesmo lugar em todos. A barra no palco mostra quanto é um metro.' : 'Desligada, cada um segue o enquadramento da própria imagem, e os tamanhos não se comparam.');
}
/* ---- girar à mão: a mesma pose de qualquer ângulo, sem pedir nada ao servidor. `GIRO` são graus, como os da projeção; null é a câmera escolhida na lista. */
let GIRO = null; const RAD = Math.PI / 180;
/* A cena de `p` no giro de agora. As juntas e o eixo vêm dos ossos, e tudo gira em volta do eixo do personagem, à meia altura: o lugar e o tamanho dele não mudam. */
function girar(p) {
  const m = p.modelo, c = cenaDe(p); if (!c || !m || !m.obj || !m.obj.caminho) return; const quer = GIRO && c.projecao && m.obj.caminho((c.eixo_ossos || [])[0]) ? `${GIRO.g} ${GIRO.i}` : '';
  if ((p.cena.giro || '') === quer) return; let n = c;
  if (quer) {
    const M0 = c.projecao.matriz, k = Math.hypot(...M0[0].slice(0, 3)), [cg, sg, ci, si] = [Math.cos(GIRO.g * RAD), Math.sin(GIRO.g * RAD), Math.cos(GIRO.i * RAD), Math.sin(GIRO.i * RAD)], R = [[cg * k, -sg * k, 0], [-sg * si * k, -cg * si * k, -ci * k]];
    const cz = M0[1][2], alto = Math.abs(cz) > .2 * k ? ((c.caixa[1] + c.caixa[3]) / 2 - M0[1][3]) / cz : 1, M = R.map((l, e) => [...l, M0[e][3] + (M0[e][2] - l[2]) * alto]);      // o ponto (0, 0, alto) fica onde estava
    const B = m.obj.caminho(c.eixo_ossos[0]), anda = c.quadros.map((_, i) => R.map(l => l[0] * (B[0] - B[3 * i]) + l[1] * (B[1] - B[3 * i + 1]) + l[2] * (B[2] - B[3 * i + 2]))), viaja = anda.some(d => Math.hypot(...d) > .6), desloca = viaja ? anda : anda.map(() => [0, 0]);
    const leva = (nome, some) => { const P = m.obj.caminho(nome); return c.quadros.map((_, i) => !P || some && !some[i] ? null : M.map((l, e) => l[0] * P[3 * i] + l[1] * P[3 * i + 1] + l[2] * P[3 * i + 2] + l[3] + desloca[i][e])); }, eixo = c.eixo_ossos.map(o => leva(o));
    n = Object.assign(Object.create(c), { de: c, giro: quer, previa: false, contornos: null, vista: GIRO.i > 30 ? 'jogo' : 'livre', fixo: ENQ.corpo(c), projecao: { ...c.projecao, giro: GIRO.g, inclinacao: GIRO.i, matriz: M, desloca }, eixos: c.quadros.map((_, i) => eixo.map(L => L[i]).filter(Boolean)), juntas: c.juntas && {} });      // herda da original: medidas que chegarem nela aparecem aqui
    for (const o of Object.keys(c.juntas || {})) { let L; Object.defineProperty(n.juntas, o, { enumerable: true, get: () => L ||= leva(o, c.juntas[o]) }); }      // são centenas de ossos: só se leva o que alguém olha
  }
  m.obj.mirar(n.projecao.matriz, n.projecao.desloca); p.cena = m.cena = n; p.pintura = null; m.olha = null;      // outra câmera é outro desenho, mesmo com a pose parada
}
/* `dg`, `di`: quantos graus a mais, do personagem e da altura da câmera. */
function girarPor(dg, di) {
  const p = atual(), c = pronta(p), P = c && c.projecao, o = p.modelo && p.modelo.obj; if (!P || P.giro == null) return; if (!o || !o.caminho || !o.caminho((c.eixo_ossos || [])[0])) return recado('Girar à mão precisa da malha desenhada no navegador e da bacia do esqueleto.'); const de = GIRO || { g: P.giro, i: P.inclinacao };
  GIRO = { g: ((Math.round((de.g + dg) * 2) / 2 + 180) % 360 + 360) % 360 - 180, i: Math.max(-30, Math.min(90, Math.round((de.i + di) * 2) / 2)) }; nomeDaCamera(); redesenhar();
}
function soltarGiro() { if (!GIRO) return; GIRO = null; nomeDaCamera(); redesenhar(); }
const cameraDaTela = () => GIRO ? `Girada ${Math.round(GIRO.g)}°, ${Math.round(GIRO.i)}° do alto` : nomeVista(E.vista);
function nomeDaCamera() { poe($('v-nome'), cameraDaTela()); }
/* O que a cor quer dizer sob o ponteiro, lido do próprio desenho deste quadro. Sem leitura, não há caixa. */
const porCento = s => numero((s - 1) * 100, 1, true) + '%';
/* Onde o ponteiro está no painel: dá o nome da articulação e, nos mapas, a leitura da face. */
function mirar(p, e) {
  const onde = [e.clientX, e.clientY, E.ver, p.w, p.h].join(); if (p.ponteiro && p.onde === onde) return; p.onde = onde;      // pointermove e mousemove do mesmo gesto valem um
  const b = p.tela.getBoundingClientRect(); p.ponteiro = b.width && b.height ? [(e.clientX - b.left) * p.w / b.width, (e.clientY - b.top) * p.h / b.height] : null; p.mira = MAPAS[E.ver] ? p.ponteiro : null;
  if (!relogio.tocando && (p.mira || E.camadas.partes || E.camadas.esqueleto || !p.leitura.hidden || !p.junta.hidden)) atualizarLocal(p.atualizarMira);
}
function largarMira(p) { const tinha = p.ponteiro || !p.leitura.hidden || !p.junta.hidden; p.ponteiro = p.mira = null; semLeitura(p); if (tinha) atualizarLocal(p.atualizarMira); }
function semLeitura(p) { p.leitura.hidden = p.junta.hidden = true; }
/* Nome da articulação sob o ponteiro, e o osso do arquivo quando é outro. A caixa só é medida quando o texto muda. */
function mostrarJunta(p, r) {
  const osso = r ? String(r.osso || '') : '', nome = r ? String(r.nome || osso) : '', igual = nome.trim().toLowerCase() === osso.trim().toLowerCase(), junto = !p.leitura.hidden;
  poe(p.lidoJ, junto && nome ? igual ? nome : `${nome}, osso ${osso}` : ''); p.junta.hidden = junto || !nome; if (p.junta.hidden) return;
  if (p.juntaDe !== nome + '|' + osso) { p.juntaDe = nome + '|' + osso; poe(p.juntaNome, nome); poe(p.juntaOsso, igual || !osso ? '' : `Osso ${osso}`); p.junta.style.maxWidth = Math.max(80, p.w - 8) + 'px'; p.juntaTam = [p.junta.offsetWidth || 120, p.junta.offsetHeight || 40]; }
  const [w, a] = p.juntaTam; p.junta.style.left = Math.max(4, Math.min(p.w - w - 4, r.x + 14 + w > p.w - 4 ? r.x - 14 - w : r.x + 14)) + 'px'; p.junta.style.top = Math.max(4, Math.min(p.h - a - 4, r.y - a - 10 < 4 ? r.y + 14 : r.y - a - 10)) + 'px';
}
function faceSob(p) {
  const m = p.modelo, L = p.lugar; if (!p.mira || !L || !MAPAS[E.ver] || !m || !m.obj || !m.tela || m.ver !== E.ver || typeof m.obj.inspecionar !== 'function') return null;
  const u = (p.mira[0] - L[0]) / L[2], v = (p.mira[1] - L[1]) / L[2]; if (!(u >= 0 && u < 1 && v >= 0 && v < 1)) return null;
  try { return m.obj.inspecionar(u, v); } catch (x) { console.error(x); return null; }
}
/* Clique ou toque numa face com medida: ela passa a ser acompanhada. */
function fixarFace(p, e) { mirar(p, e); const r = faceSob(p); if (r && Number.isFinite(r.s1) && Number.isFinite(r.s2)) { distorce('fixar', p, r); p.pintura = null; atualizarLocal(p.atualizarMira); } }
function lerDeformacao(p, g, quadroLido) {
  const r = faceSob(p);
  p.leitura.hidden = !r; if (!r) return;
  const [x, y] = p.mira, M = MAPAS[E.ver], tem = Number.isFinite(r.s1) && Number.isFinite(r.s2), v = tem ? M.valor(r.s1, r.s2) : 0, area = tem && `área ${porCento(r.s1 * r.s2)}`, forma = tem && (r.s2 >= FINA ? `anisotropia ${numero(r.s1 / r.s2, 2)}×` : 'anisotropia sem medida');
  poe(p.lidoA, !tem ? 'Triângulo sem área no repouso: sem medida' : `${M.nome} ${Number.isFinite(v) ? porCento(v + 1) : 'sem medida'}${Math.abs(v) >= M.teto ? ', no limite da cor' : ''}`);
  poe(p.lidoB, tem ? `Alongamentos ${porCento(r.s1)} e ${porCento(r.s2)}` : ''); poe(p.lidoD, tem ? (E.ver === 'area' ? forma : E.ver === 'forma' ? area : `${area}, ${forma}`).replace(/^./u, z => z.toUpperCase()) : '');
  poe(p.lidoC, `${quadroLido}, peça ${r.grupo}, face ${r.triangulo}`);
  for (const [cor, l] of [['#010a13', 3.5], ['#f0e6d2', 1.4]]) { g.strokeStyle = cor; g.lineWidth = l; g.beginPath(); g.arc(x, y, 6, 0, 7); g.stroke(); }
  const w = p.leitura.offsetWidth || 190, a = p.leitura.offsetHeight || 54; p.leitura.style.left = Math.max(4, x + 16 + w > p.w ? x - 16 - w : x + 16) + 'px'; p.leitura.style.top = Math.max(4, Math.min(p.h - a - 4, y - a / 2)) + 'px';
}
function verComo(k) { if (!VERES[k]) return; E.ver = k; for (const p of paineis) p.mira = MAPAS[k] ? p.ponteiro : null; motores(); guardar(); redesenhar(); }
/* Fração da imagem que um metro do arquivo ocupa. */
const { porMetro } = ENQ;
/* ---- enquadramento: Inteiro cabe tudo o que aparece no clipe, Corpo só o corpo e as trajetórias dele, e Auto escolhe um dos dois em cada painel. As contas são de enquadramento.js. O zoom e o arraste valem para todos. */
const LENTE = { z: 1, x: 0, y: 0, osso: '' }, caixaVista = p => p.comum && p.comum.de === p.cena ? p.comum.K : ENQ.caixa(p.cena, E.foco, p.w, p.base);
/* Mesma câmera: todos olham o mesmo pedaço do mundo, com o chão na mesma altura e um metro do mesmo tamanho. Só refaz a caixa quando algo dela muda. */
function juntarCaixas(P) {
  for (const p of P) p.comum = null; const L = E.fisica ? ENQ.comum(P.map(p => ({ caixa: caixaVista(p), metro: porMetro(p.cena), origem: p.cena.projecao && p.cena.projecao.matriz.map(l => l[3]) }))) : null;
  P.forEach((p, i) => { if (!L) return; const v = p.guardaK; p.comum = p.guardaK = v && v.de === p.cena && v.K.every((x, k) => x === L[i][k]) ? v : { de: p.cena, K: L[i] }; });
}
/* Onde a junta está na imagem neste instante. Escondida neste quadro, vale o último em que apareceu. */
function juntaEm(c, n) { const J = c.juntas && c.juntas[n]; if (!J) return null; let { i, fr } = poseEm(c, relogio.pos); const v = meio(J[i], J[i + 1], fr); if (v) return v; while (i > 0 && !J[i]) i--; return J[i]; }
/* O que o zoom mantém no lugar: a junta que ele segue, a mesma em todos os painéis, ou o meio da figura. */
const pivoDe = p => LENTE.osso && juntaEm(p.cena, LENTE.osso) || ENQ.meio(caixaVista(p));
/* Prende o zoom à junta do corpo mais perto do ponteiro que todos na tela têm. Assim os dois lados mostram o mesmo pé ou a mesma mão, em qualquer quadro, clipe e câmera. */
function prender(p, x, y) {
  const V = visiveis().filter(pronta), [ox, oy, l] = p.lugar; let perto = Infinity, osso = '';
  for (const n of Object.keys(p.cena.juntas || {})) { if (!ENQ.CORPO.test(n) || !V.every(q => q.cena.juntas && q.cena.juntas[n])) continue; const v = juntaEm(p.cena, n), d = v ? Math.hypot(ox + v[0] * l - x, oy + v[1] * l - y) : Infinity; if (d < perto) { perto = d; osso = n; } }
  if (osso === LENTE.osso) return; const a = pivoDe(p); LENTE.osso = osso; const b = pivoDe(p); LENTE.x += (b[0] - a[0]) * l; LENTE.y += (b[1] - a[1]) * l;
}
/* Com `p`, o que está em (x, y) dele fica onde está. Afastar até 100% solta o zoom e centra. */
function aproximar(k, p, x, y) {
  const L = p && p.cena && p.lugar; if (!L) ENQ.aproximar(LENTE, k); else { if (k > 1) prender(p, x, y); const P = pivoDe(p); ENQ.aproximar(LENTE, k, x - L[0] - P[0] * L[2], y - L[1] - P[1] * L[2]); }
  if (LENTE.z <= 1) { const z = LENTE.z; ENQ.centrar(LENTE); LENTE.z = z; } lentes(); redesenhar();
}
function enquadrar(foco) { ENQ.centrar(LENTE); if (foco && foco !== E.foco) { E.foco = foco; guardar(); } lentes(); redesenhar(); }
function lentes() {
  const P = visiveis().filter(pronta), tem = !P.length || P.some(p => ENQ.corpo(p.cena)); poe($('z-valor'), Math.round(LENTE.z * 100) + '%'); $('z-valor').classList.toggle('mexido', LENTE.z !== 1 || LENTE.x !== 0 || LENTE.y !== 0);
  for (const p of visiveis()) seloMotor(p); for (const k of ['auto', 'tudo', 'corpo']) aperta($('foco-' + k), E.foco === k); $('foco-corpo').disabled = !tem; $('foco-corpo').title = tem ? 'Só o corpo e as trajetórias dele, sem contar armas e capa (W)' : 'Esta cena não diz onde estão as articulações do corpo'; $('nitidez').value = E.nitidez;
}
/* Arrastar gira. Com Shift, ou com o botão direito ou o do meio, move. Um clique parado continua sendo clique. */
function arrastarPalco(p) {
  let a = null; const fim = () => { p.arrastou = !!(a && a.foi); a = null; p.tela.style.cursor = ''; };
  p.tela.addEventListener('pointerdown', e => { p.arrastou = false; if (pronta(p)) a = { x: e.clientX, y: e.clientY, X: LENTE.x, Y: LENTE.y, foi: false, move: e.shiftKey || e.button > 0 }; });
  p.tela.addEventListener('contextmenu', e => { if (p.arrastou || a) e.preventDefault(); });
  p.tela.addEventListener('pointermove', e => { if (!a) return; const dx = e.clientX - a.x, dy = e.clientY - a.y; if (!a.foi) { if (Math.hypot(dx, dy) < 5) return; a.foi = true; p.tela.style.cursor = 'grabbing'; try { p.tela.setPointerCapture(e.pointerId); } catch { /* ponteiro já solto */ } } if (a.move) { LENTE.x = a.X + dx; LENTE.y = a.Y + dy; lentes(); redesenhar(); } else { girarPor((e.clientX - a.x) / 2, (e.clientY - a.y) / 2); a.x = e.clientX; a.y = e.clientY; } });
  p.tela.addEventListener('pointerup', fim); p.tela.addEventListener('pointercancel', fim);
}
function desenharPainel(p, zoom, porM) {
  const { w, h: H, cena: c } = p; if (!w || !H) return;
  const [claro, escuro] = PALCOS[E.luz], cx = w / 2;
  const K = c && caixaVista(p), { ox, oy, mx, chao: pe } = K ? ENQ.lugar(K, w, p.base, zoom, LENTE, pivoDe(p)) : { ox: cx, oy: 0, mx: 0, chao: p.base };
  const corte = !!c && LENTE.z <= 1 && K !== c.caixa && ENQ.corta(c, { ox, oy }, zoom, w, H); if (p.avisoCorte.hidden === corte) p.avisoCorte.hidden = !corte;
  // Primeiro deixa o motor resolver fração, qualidade e eventual volta à imagem.
  // Ele pode pintar novamente no mesmo canvas, invalidando p.pintura.
  let { i, fr } = c ? poseEm(c, relogio.pos) : {};
  /* Aproximado, o motor desenha só o quadrado que está à vista: a nitidez é a mesma em qualquer zoom. */
  const lado = Math.max(w, H), janela = lado < zoom ? [-ox / zoom, -oy / zoom, lado / zoom] : [0, 0, 1];
  const malha = c && poseDoModelo(p, c, i, fr, zoom, janela), corpo = malha ? malha.tela : c && c.imagens[i];
  if (malha) ({ i, fr } = malha); else fr = 0;
  /* O chão é o do mundo, z = 0, e não a borda de baixo da figura: só assim se vê pé no ar ou enterrado. */
  const P = c && c.projecao, anda = P && P.desloca && P.desloca[i] ? [0, 1].map(e => P.desloca[i][e] + (fr ? (P.desloca[i + 1][e] - P.desloca[i][e]) * fr : 0)) : [0, 0], base = P && P.matriz ? oy + (P.matriz[1][3] + anda[1]) * zoom : pe;
  const inclinada = !!P && Math.abs(P.inclinacao) >= 1, chao = !inclinada && !SEM_CHAO.has(c ? c.vista : E.vista) && base > 0 && base < H + 1;
  const chave = !relogio.tocando && corpo && [
    c, K, corpo, malha, quadroEm(c, relogio.pos), i, fr, w, H, devicePixelRatio, zoom, porM, ox, oy, base, mx, chao, claro,
    c.eixos, c.contornos, c.juntas, c.pais, c.metricas.size, E.ver, E.gradual, tintaDe(p),
    p.ponteiro, p.mira, sobre || foco, window.Ligacoes, curvasCache, ...Object.values(E.camadas)
  ];
  if (chave && p.pintura && chave.length === p.pintura.length && chave.every((v,k) => v === p.pintura[k])) return;
  p.pintura = null;
  const g = ajustar(p.tela, w, H);
  g.drawImage(pinta.fundo(p, w, H, base, zoom, chao, [claro, escuro], E.camadas.solo && !inclinada), 0, 0, w, H);
  if (!c) { semLeitura(p); return; }
  if (E.camadas.solo && chao) { g.fillStyle = '#0000003a'; g.beginPath(); g.ellipse(ox + mx * zoom, base + 2, (K[2] - K[0]) * zoom * .3, Math.max(3, zoom * .012), 0, 0, 7); g.fill(); }
  if (!corpo) { semLeitura(p); return; }
  if (E.camadas.solo && inclinada) pinta.piso(g, vistaDe(ox, oy, zoom), P.matriz, anda);
  g.imageSmoothingQuality = 'high'; if (malha) g.drawImage(corpo, ox + janela[0] * zoom, oy + janela[1] * zoom, janela[2] * zoom, janela[2] * zoom); else g.drawImage(corpo, ox, oy, zoom, zoom);
  const T = vistaDe(ox, oy, zoom);
  g.lineCap = g.lineJoin = 'round'; const e = dorso(c, i, fr);
  if (E.camadas.rastro) pinta.rastro(g, T, p, c, i, fr, e, E.gradual);
  g.globalAlpha = 1;
  if (e && E.camadas.vertical && !DO_ALTO.has(c.vista)) pinta.vertical(g, T, e);
  if (e && E.camadas.eixo) pinta.eixo(g, T, e);
  if (E.camadas.contornos && c.contornos) pinta.contornos(g, T, c.contornos[i], tintaDe(p));
  const junta = desenharCorpo(g, c, i, T.X, T.Y, tintaDe(p), w, fr, p.ponteiro); if (porM) pinta.metro(g, w, H, porM);
  p.lugar = [ox, oy, zoom]; if (malha) distorce('atualizar', p, i, E.ver); lerDeformacao(p, g, fr ? `Entre os quadros ${c.quadros[i]} e ${c.quadros[i + 1]}` : `Quadro ${c.quadros[i]}`); mostrarJunta(p, junta);
  p.pintura = chave;
}
function placares() {
  const tem = escolhidas();
  for (const p of visiveis()) {
    const c = p.cena;
    if (!E.camadas.numeros || !tem.length) {
      if (p.cel?.length) { p.cel = []; p.placar.replaceChildren(); }
      continue;
    }
    const peq = p.el.classList.contains('pequeno'), cabe = Math.max(2, Math.floor((p.el.clientWidth - 20) / (peq ? 92 : 118))) * (p.el.clientHeight > 520 ? 2 : 1);
    const itens = tem.slice(0, cabe).map(k => { const m = c && c.metricas.get(k); return [m, m ? m.nome : nomeMetrica(k)]; });
    if (p.cel?.length === itens.length && itens.every(([m,n], i) => p.cel[i][1] === m && p.cel[i][2] === n)) continue;
    p.cel = [];
    p.placar.replaceChildren(...itens.map(([m,nome]) => {
      const b = h('b'); p.cel.push([b, m, nome]);
      return h('div', { title: nome }, h('span', null, nome), b);
    }));
  }
}
const escolhidas = () => (E.sel || []).filter(k => visiveis().some(p => p.cena && p.cena.metricas.has(k)));
function nomeMetrica(k) { for (const p of paineis) { const m = p.cena && p.cena.metricas.get(k); if (m) return m.nome; } return k; }

/* ---------------------------------------------------------------- desenho por quadro */
function desenhar() {
  if (relogio.oculto) return;
  const v = visiveis(), prontos = v.filter(p => p.cena && p.w && p.h);
  for (const p of v) p.base = Math.max(40, p.h - Math.max(14, p.h * .05)); prontos.forEach(girar);
  juntarCaixas(prontos); const { lados, porM } = ENQ.escalas(prontos.map(p => ({ caixa: caixaVista(p), w: p.w, base: p.base, metro: porMetro(p.cena) })), E.fisica, LENTE.z);
  for (const p of v) {
    const escala = lados[prontos.indexOf(p)] || 0;
    if (!p.escala || p.escala[0] !== escala || p.escala[1] !== porM) p.escala = [escala, porM];
    desenharPainel(p, escala, porM);
    const c = p.cena; if (!c) { poe(p.marcador, ''); poe(p.etiqueta, ''); continue; }
    const q = quadroEm(c, relogio.pos), parte = parteDe(p); poe(p.etiqueta, `${parte && parte.modelo !== 'principal' ? parte.modelo + ' ' : ''}${arquivoDe(p) || c.clipe}:${q}`);
    if (p.cel && p.cel.q !== q) for (const [b, m] of ((p.cel.q = q), p.cel)) { const t = valor(m, q, true); poe(b, t ?? 'sem dado'); b.classList.toggle('nada', t == null); }
    if (!E.camadas.eventos) { poe(p.marcador, ''); continue; }
    const conta = new Map(); for (const e of c.eventos) if (e.inicio <= q && q <= e.fim) { const n = e.nome + (e.aberto ? ' (fim desconhecido)' : ''); conta.set(n, (conta.get(n) || 0) + 1); }
    const evs = [...conta].map(([n, k]) => k > 1 ? `${n} ×${k}` : n), cabe = p.w < 400 ? 1 : 2;
    poe(p.marcador, evs.length ? evs.slice(0, cabe).join('\n') + (evs.length > cabe ? `\ne mais ${evs.length - cabe}` : '') : '');
  }
  const c = mestre(), a = alcance(), q = c ? quadroEm(c, relogio.pos) : 0;
  const campo = $('r-quadro'); if (document.activeElement !== campo && campo.value !== String(q)) campo.value = String(q); poe($('r-total'), '/ ' + (c ? c.total - 1 : 0));
  /* Tocando, a linha do tempo e as marcas andam a cada pose. Só textos cedem: milissegundos até 30 vezes por segundo, listas até 8. Parado, tudo na hora. */
  const agora = performance.now(), vezDe = (antes, ms) => !relogio.tocando || agora - antes >= ms; if (!relogio.tocando) DOCA = null;
  const vista = vistaDasMedidas(); desenharRegua(vista); if (doca() === 'curvas') desenharCurvas(vista); if (latAberta() && E.aba === 'fase') desenharFase(vista);
  if (vezDe(docaEm, 30)) { docaEm = agora; poe($('r-ms'), Math.round(E.modo === 'fase' && c ? q / c.fps * 1000 : linhaDoTempo() * a) + ' ms'); }
  if (!vezDe(listaEm, 120)) return; listaEm = agora;
  const t = $('tempo'); t.setAttribute('aria-valuenow', String(Math.round(relogio.pos * 100))); t.setAttribute('aria-valuetext', `quadro ${q}, ${Math.round(relogio.pos * a)} milissegundos`);
  if (doca() === 'tabela') valoresTabela();
  valoresLista(); if (latAberta() && E.aba === 'eventos') marcarEventos();
}

/* ---------------------------------------------------------------- régua e curvas: aqui as medidas da doca e a dica, em metricas.js a pintura */
/* A coluna dos nomes tem a largura do maior nome e dos maiores valores que podem aparecer, para nada sair cortado. */
let larguraNomes = 0;
/* O que a doca mostra. Sem projeto não há achados, e ficam as curvas. */
const doca = () => E.doca === 'achados' && !PROJ.r ? 'curvas' : E.doca;
const calha = w => doca() !== 'curvas' && !E.camadas.eventos ? 24 : Math.round(Math.max(w < 640 ? 150 : 200, Math.min(larguraNomes, w * (w < 640 ? .46 : .4))));
/* Tamanhos da doca lidos uma vez. Ler layout depois de escrever texto obriga o navegador a refazer a página, a cada quadro. */
let DOCA = null;
function medidasDoca() { if (!DOCA) { const t = $('tempo'), f = $('faixas'); DOCA = { w: t.clientWidth, h: t.clientHeight, fw: f.clientWidth, fh: f.clientHeight, rola: f.scrollTop }; } return DOCA; }
function larguras() { const { w, fw } = medidasDoca(), util = fw || w, G = calha(w); return { w, G, L: Math.max(40, util - G - (w < 640 ? 42 : 54)) }; }
const medidas = window.Metricas.criar({ ajustes: E, relogio, cores: COR, fonte: FONTE, ajustar, letra, semValor });
/* Quem está na tela, do jeito que metricas.js lê. */
function vistaDasMedidas() { const lados = visiveis().map((p, i) => ({ p, c: p.cena, letra: LETRAS[i], cor: TINTAS[i] })); return { lados, at: lados[ativo], ref: referencia() ? lados[E.ref - 1] : null, letra: LETRAS[ativo] }; }
/* O meio do quadro q na régua, de 0 a 1. */
const meioDoQuadro = (c, q) => lugares(c, q)[0] + .5 * (E.modo === 'fase' ? 1 / c.total : 1000 / c.fps / alcance());
function marcasDaRegua() { const p = atual(), c = pronta(p) || null, m = c && parteDe(p); if (!m) { achados.aqui('', '', -1); return []; } const a = arquivoDe(p); achados.aqui(m.modelo, a, quadroEm(c, relogio.pos)); return achados.daqui(m.modelo, a).filter(x => x.quadro < c.total).map(x => ({ x: lugares(c, x.quadro)[0], quadro: x.quadro, tipo: x.tipo })); }
function desenharRegua(vista) { const { w, G, L } = larguras(); medidas.regua($('regua'), vista, { w, H: medidasDoca().h, G, L, marcas: marcasDaRegua() }); }
function desenharCurvas(vista = vistaDasMedidas()) { if (doca() !== 'curvas') return; const { L: chaves, H, alt } = faixasDe(), { G, L } = larguras(), { fw: w, rola } = medidasDoca(); medidas.curvas($('curvas'), vista, { w, H, G, L, alt, rola, chaves }); }
function desenharFase(vista) {
  const t = $('fase'); if (!t || !t.clientWidth) return; const agora = medidas.fase(t, vista, { w: t.clientWidth, H: t.clientHeight, fx: E.fx, fy: E.fy });
  if (agora !== null) poe($('fase-agora'), agora || 'Sem dado do painel ativo neste quadro.');
}
let curvasCache = [];                                    // refeito em medirDoca, não a cada quadro
const comCurva = () => curvasCache;
function faixasDe() { const H = medidasDoca().fh, L = comCurva(); return { L, H, alt: H / Math.max(1, Math.min(L.length || 1, Math.floor(H / 60))) }; }
/* Altura escolhida no puxador. Sem escolha, um quinto da janela. O palco nunca fica com menos de 220. */
function alturaDoca() {
  const teto = Math.max(90, estreita() ? innerHeight * .3 : innerHeight - 52 - 106 - 220), v = Math.round(Math.max(76, Math.min(teto, E.alto || innerHeight * (estreita() ? .13 : .16)))); document.documentElement.style.setProperty('--curvas', v + 'px');
  $('puxador').setAttribute('aria-valuenow', v); $('puxador').setAttribute('aria-valuemin', 76); $('puxador').setAttribute('aria-valuemax', teto); return v;
}
function medirDoca() { alturaDoca(); DOCA = null; const sem = new Set(E.semCurva), novas = escolhidas().filter(k => !sem.has(k));
  if (novas.length !== curvasCache.length || novas.some((k,i) => k !== curvasCache[i])) curvasCache = novas;
  larguraNomes = medidas.larguraDosNomes($('regua').getContext('2d'), vistaDasMedidas(), curvasCache); const { L, H, alt } = faixasDe(); $('altura').style.height = Math.max(0, Math.round(L.length * alt - H)) + 'px'; }
function dica(ev) {
  const d = $('dica'), b = $('faixas').getBoundingClientRect(), { G, L } = larguras(), x = (ev.clientX - b.left - G) / L, { L: Ks, alt } = faixasDe(), k = Ks[Math.floor((ev.clientY - b.top + $('faixas').scrollTop) / alt)];
  if (ev.pointerType !== 'touch' && sobre !== (k || '')) { sobre = k || ''; redesenhar(); }
  if (!k || x < 0 || x > 1 || ev.pointerType === 'touch') { d.hidden = true; return; }
  const S = series(vistaDasMedidas(), k); if (!S) { d.hidden = true; return; } const re = referencia(), sr = S.r.find(s => s.p === re), xx = Math.min(x, 1 - 1e-6);
  d.replaceChildren(h('strong', null, S.base.nome), ...S.r.map(s => { const q = quadroEm(s.c, xx), dl = sr && s !== sr ? delta(s.m, q, sr.m, quadroEm(sr.c, xx), s.p, sr.p) : null; const li = h('p', null, `${letraDe(s.p)}  ${curtoDe(s.p)}, quadro ${q}`, h('b', null, (valor(s.m, q) ?? 'sem dado') + (dl ? `  (${dl})` : ''))); li.style.color = tintaDe(s.p); return li; }));
  d.hidden = false; const D = $('doca').getBoundingClientRect(); d.style.left = Math.max(8, Math.min(D.width - d.offsetWidth - 8, ev.clientX - D.left + 14)) + 'px'; d.style.bottom = D.bottom - ev.clientY + 14 + 'px';
}

/* ---------------------------------------------------------------- tabela: métricas por painel */
let celulas = [], pagina = 0; const POR_PAGINA = 60;
function montarTabela() {
  const v = visiveis(), todas = escolhidas(), paginas = Math.max(1, Math.ceil(todas.length / POR_PAGINA)); celulas = []; pagina = Math.max(0, Math.min(paginas - 1, pagina));
  const linhasT = todas.slice(pagina * POR_PAGINA, (pagina + 1) * POR_PAGINA).map(k => { const dono = [atual(), ...v].map(p => p && p.cena && p.cena.metricas.get(k)).find(Boolean);
    return h('tr', null, h('th', { scope: 'row' }, nomeMetrica(k)), ...v.map(p => { const b = h('b'), s = h('span'); b.style.color = tintaDe(p); celulas.push([b, s, p, k, dono && dono.unidade]); return h('td', null, b, s); })); });
  const cab = v.map((p, i) => { const c = h('th', { scope: 'col' }, `${LETRAS[i]}  ${curtoDe(p)}`); c.style.color = TINTAS[i]; return c; }), vai = d => { pagina += d; montarTabela(); valoresTabela(); $('tabela').scrollTop = 0; };
  $('tabela').replaceChildren(h('table', null, h('thead', null, h('tr', null, h('th', { scope: 'col' }, 'Métrica'), cab)), h('tbody', null, linhasT)),
    ...(paginas > 1 ? [h('div', { class: 'paginas' }, h('button', { class: 'bt', type: 'button', disabled: !pagina, onclick: () => vai(-1) }, 'Anterior'), h('span', null, `Página ${pagina + 1} de ${paginas}, ${todas.length.toLocaleString('pt-BR')} métricas`), h('button', { class: 'bt', type: 'button', disabled: pagina === paginas - 1, onclick: () => vai(1) }, 'Próxima'))] : linhasT.length ? [] : [h('p', { class: 'vazio' }, 'Nenhuma métrica escolhida. Use Escolher métricas.')]));
}
function valoresTabela() {
  const a = atual(), ref = referencia(), qr = ref && quadroEm(ref.cena, relogio.pos);
  for (const [b, s, p, k, u] of celulas) { const c = p.cena, m = c && c.metricas.get(k), q = c ? quadroEm(c, relogio.pos) : 0, tem = m && m.valores[q] != null, d = tem && ref && p === a ? delta(m, q, ref.cena.metricas.get(k), qr, p, ref) : null;
    poe(b, valor(m, q) ?? (!c ? '…' : m ? semValor(m) : 'não tem')); b.className = tem ? '' : 'nada'; poe(s, m && m.unidade !== u ? 'outra unidade' : d ? `${d} contra ${letraDe(ref)}` : ''); }
}

/* ---------------------------------------------------------------- lateral: métricas */
let teto = 200, corteLista = '', olho = null, medidasVisiveis = new Set();
function uniao() { const r = new Map(); for (const p of [atual(), ...visiveis()]) if (p && p.cena) for (const [k, m] of p.cena.metricas) if (!r.has(k)) r.set(k, m); return r; }
function filtradas(U) { const f = E.filtros, S = new Set(E.sel || []); return [...U.values()].filter(m => ['grupo', 'regiao', 'lado', 'osso'].every(k => !f[k] || m[k] === f[k]) && (!f.so || S.has(m.id)) && (!f.busca || casa([m.nome, m.grupo, m.regiao, m.lado, m.osso, m.unidade, m.id].join(' '), f.busca))); }
function selecionar(k, v) { const s = E.sel || (E.sel = []); E.sel = v ? (s.includes(k) ? s : [...s, k]) : s.filter(x => x !== k); }
function doConjunto(i, M) { const [, regras, teto] = CONJUNTOS[i], r = []; for (const re of regras) for (const m of M.filter(ache(re))) if (m.n && r.length < teto && !r.includes(m.id)) r.push(m.id); return r; }
/* O conjunto marcado é o que o usuário escolheu, enquanto a seleção for a dele. Mexeu numa métrica, deixa de ser. */
const mesmos = (a, b) => a.length === b.length && a.every(k => b.includes(k));
function conjuntoAtual() {
  const S = E.sel || []; if (!S.length) return -1; if (E.conjunto && mesmos(E.conjunto.ids, S)) return E.conjunto.i;
  const M = [...uniao().values()]; return CONJUNTOS.findIndex((_, i) => mesmos(doConjunto(i, M), S));
}
function usarConjunto(i, cena) {
  const M = cena ? [...cena.metricas.values()] : [...uniao().values()], r = doConjunto(i, M);
  if (!r.length) return false;
  E.sel = r; E.conjunto = { i, ids: [...r] }; E.semCurva = M.filter(m => r.includes(m.id) && (m.max - m.min < 1e-9 || m.unidade === '0/1')).map(m => m.id); return true;
}
function montarFiltros(U) {
  const nomes = { grupo: 'Grupo', regiao: 'Região', lado: 'Lado', osso: 'Osso' }, n = Object.keys(nomes).filter(k => E.filtros[k]).length;
  $('m-avancado').hidden = !E.avancado; $('m-abre').setAttribute('aria-expanded', String(E.avancado)); $('m-abre').textContent = n ? `Filtros (${n})` : 'Filtros'; $('m-abre').classList.toggle('usado', n > 0); $('m-zera').disabled = !n;
  $('m-filtros').replaceChildren(...Object.entries(nomes).map(([k, t]) => {
    const op = [...new Set([...U.values()].map(m => m[k]).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'pt')); if (E.filtros[k] && !op.includes(E.filtros[k])) op.unshift(E.filtros[k]);
    const s = h('select', { class: E.filtros[k] ? 'cheio' : null, 'data-f': 'f' + k, disabled: !op.length, onchange: x => { E.filtros[k] = x.target.value; montarMetricas(); guardar(); atualizarLocal(valoresLista); } }, h('option', { value: '' }, op.length ? 'Todos' : 'Sem dado'), op.map(o => h('option', { value: o }, o))); s.value = E.filtros[k]; return h('label', null, h('span', null, t), s);
  }));
}
function zerarFiltros(tudo) { E.filtros = { busca: tudo ? '' : E.filtros.busca, grupo: '', regiao: '', lado: '', osso: '', so: tudo ? false : E.filtros.so }; if (tudo) $('m-busca').value = ''; montarMetricas(); guardar(); atualizarLocal(valoresLista); }
function fio(m) {
  const s = document.createElementNS(SVG, 'svg'); s.setAttribute('class', 'fio'); s.setAttribute('viewBox', '0 0 64 22'); s.setAttribute('preserveAspectRatio', 'none'); s.setAttribute('aria-hidden', 'true'); if (!m || !m.n) return s;
  m = window.Metricas.paraDesenho(m);
  const N = m.valores.length, n = m.n < N || (m.linha && m.linha !== m.valores) ? N : Math.min(48, N);
  let L = [];
  function fecha() {
    if (!L.length) return;
    if (L.length === 1) L.push(L[0]);
    const p = document.createElementNS(SVG, 'polyline');
    p.setAttribute('points', L.join(' ')); s.append(p); L = [];
  }
  for (let i = 0; i < n; i++) {
    const t = i / Math.max(1, n - 1), q = Math.round(t * (N - 1)), v = m.valores[q];
    const isolado = m.linha && m.linha[q] == null;
    if (isolado || v == null) fecha();
    if (v == null) continue;
    const y = m.max === m.min ? 11 : 20 - (v - m.min) / (m.max - m.min) * 18;
    L.push((t * 62 + 1).toFixed(1) + ',' + y.toFixed(1));
    if (isolado) fecha();
  }
  fecha(); return s;
}
function montarMetricas() {
  const U = uniao(), sel = E.sel || []; montarFiltros(U);
  const corte = JSON.stringify(E.filtros); if (corte !== corteLista) { corteLista = corte; teto = 200; }
  const L = U.size ? filtradas(U) : [], c = pronta(atual()), topo = $('m-lista').scrollTop, foco = document.activeElement && document.activeElement.dataset && document.activeElement.dataset.f;
  linhas.clear(); medidasVisiveis.clear(); if (olho) olho.disconnect();
  olho = new IntersectionObserver(es => { for (const e of es) e.isIntersecting ? medidasVisiveis.add(e.target.dataset.k) : medidasVisiveis.delete(e.target.dataset.k); atualizarLocal(valoresLista); }, { root: $('m-lista') });
  const marcado = U.size ? conjuntoAtual() : -1; $('m-conjuntos').replaceChildren(...CONJUNTOS.map(([t], i) => h('button', { type: 'button', disabled: !U.size, 'aria-pressed': String(i === marcado), title: `Selecionar as métricas de ${t.toLowerCase()}`, 'data-f': 'conjunto' + i, onclick: () => { if (usarConjunto(i)) { E.filtros.so = false; conteudo(); guardar(); } else recado(`Nenhuma medida de ${t.toLowerCase()} nesta cena. Nem todo personagem tem essa parte.`); } }, t)));
  const gv = grupoVisao(); if (gv) { const v = E.filtros.grupo === gv, b = h('button', { type: 'button', class: 'filtro', title: 'Filtro: a lista mostra só as medidas lidas da imagem. Não muda as métricas selecionadas', 'data-f': 'visao', onclick: () => v ? zerarFiltros(false) : abrirVisao2d() }, 'Filtrar: Visão 2D'); aperta(b, v); $('m-conjuntos').append(b); }
  const grupos = new Map(); for (const m of L) { if (!grupos.has(m.grupo)) grupos.set(m.grupo, []); grupos.get(m.grupo).push(m); }
  const filhos = [], S = new Set(sel), procura = !!(E.filtros.busca || E.filtros.so || E.filtros.grupo || E.filtros.regiao || E.filtros.lado || E.filtros.osso);
  for (const [g, ms] of grupos) {
    const n = ms.filter(m => S.has(m.id)).length, abre = procura ? E.grupos['?' + g] !== false : E.grupos[g] ?? n > 0, k = procura ? '?' + g : g;
    const corpo = h('div', null); if (abre) { for (const m of ms.slice(0, teto)) corpo.append(linhaMetrica(m, c && c.metricas.get(m.id)));
      if (ms.length > teto) corpo.append(h('p', { class: 'vazio' }, `${teto} de ${ms.length}. Busque ou filtre para achar as outras. `, h('button', { class: 'bt', type: 'button', onclick: () => { teto += 300; montarMetricas(); atualizarLocal(valoresLista); } }, 'Mostrar mais'))); }
    filhos.push(h('section', { class: 'gru' }, h('h3', null, h('button', { type: 'button', 'aria-expanded': String(abre), 'data-f': 'g' + g, onclick: () => { E.grupos[k] = !abre; montarMetricas(); guardar(); atualizarLocal(valoresLista); } }, icone('i-seta'), h('b', null, g), h('span', null, n ? `${n} de ${ms.length}` : String(ms.length)))), corpo));
  }
  if (!filhos.length) filhos.push(h('p', { class: 'vazio' }, !U.size ? (visiveis().some(p => p.estado === 'carregando') ? 'As métricas chegam junto com a cena.' : 'Nenhuma cena pronta para medir.') : 'Nenhuma métrica passa por estes filtros.'),
    ...(U.size ? [h('p', { class: 'vazio' }, h('button', { class: 'bt', type: 'button', onclick: () => zerarFiltros(true) }, 'Limpar filtros'))] : []));
  $('m-lista').replaceChildren(...filhos); $('m-lista').scrollTop = topo; for (const l of linhas.values()) olho.observe(l.el);
  if (foco) { const e = [...$('p-metricas').querySelectorAll('[data-f]')].find(x => x.dataset.f === foco); if (e) e.focus({ preventScroll: true }); }
  $('m-so').checked = E.filtros.so; $('m-todas').disabled = !L.length; $('m-nenhuma').disabled = !sel.length; $('m-todas').textContent = L.length && L.length < U.size ? `Selecionar estas ${L.length}` : 'Selecionar todas';
  $('m-conta').textContent = U.size ? `${sel.filter(k => U.has(k)).length.toLocaleString('pt-BR')} de ${U.size.toLocaleString('pt-BR')} selecionadas` : ''; peExtras();
}
function linhaMetrica(m, aqui) {
  const on = (E.sel || []).includes(m.id), cur = on && !E.semCurva.includes(m.id), saida = h('output'), sa = h('b'), sb = h('b'); sa.style.color = tintaDe(atual()); saida.append(sa, sb);
  const cx = h('input', { type: 'checkbox', 'aria-label': 'Selecionar ' + m.nome, 'data-f': 's' + m.id, onchange: x => { selecionar(m.id, x.target.checked); foco = x.target.checked ? m.id : foco === m.id ? '' : foco; conteudo(); guardar(); } }); cx.checked = on;
  const b = h('button', { class: 'curva', type: 'button', disabled: !on, title: on ? 'Mostrar ou esconder a curva' : 'Selecione a métrica para ver a curva', 'aria-label': 'Curva de ' + m.nome, 'data-f': 'c' + m.id, onclick: () => { E.semCurva = cur ? [...E.semCurva, m.id] : E.semCurva.filter(x => x !== m.id); conteudo(); guardar(); } }, icone('i-curva')); aperta(b, cur);
  const sub = [m.lado, m.osso].filter(x => x && !semAcento(m.nome).includes(semAcento(x))).join(', ');
  const nome = h('button', { class: 'nome', type: 'button', 'data-f': 'n' + m.id, 'aria-expanded': String(aberta === m.id), title: m.nome, onclick: () => { aberta = aberta === m.id ? '' : m.id; montarMetricas(); } }, h('b', null, m.nome), sub && h('small', null, sub));
  const el = h('div', { class: 'met' + (on ? ' sel' : ''), 'data-k': m.id }, h('div', null, cx, nome, saida, b)); const vivos = []; el.style.setProperty('--c', TINTAS[ativo]);
  if (aberta === m.id) {
    const f = (s, x) => x == null ? 'sem dado' : numero(x, casasDe(s));
    el.append(h('div', { class: 'mais' }, fio(aqui), m.descricao && h('p', null, m.descricao), h('p', null, `Unidade: ${m.unidade || 'não informada'}. Origem: ${m.origem || 'não informada'}. Id: ${m.bruto}.`),
      h('table', null, h('thead', null, h('tr', null, ['', 'Agora', 'Mín.', 'Média', 'Máx.'].map(t => h('th', { scope: 'col' }, t)))), h('tbody', null, visiveis().map((p, i) => { const s = p.cena && p.cena.metricas.get(m.id), t = h('td'); vivos.push([t, p, s]);
        return h('tr', null, h('td', null, `${LETRAS[i]} ${curtoDe(p)}`), t, ...(s && s.n ? [s.min, s.media, s.max] : [null, null, null]).map(x => h('td', null, s ? f(s, x) : '–'))); })))));
  }
  linhas.set(m.id, { el, sa, sb, m: aqui, vivos }); return el;
}
function valoresLista() {
  if (E.aba !== 'metricas' || !latAberta()) return; const c = pronta(atual()), q = c ? quadroEm(c, relogio.pos) : 0, r = referencia(), qr = r ? quadroEm(r.cena, relogio.pos) : 0;
  for (const k of medidasVisiveis) { const l = linhas.get(k); if (!l) continue; poe(l.sa, valor(l.m, q) ?? '–'); if (r) { poe(l.sb, valor(r.cena.metricas.get(k), qr) ?? '–'); l.sb.style.color = tintaDe(r); } else poe(l.sb, ''); for (const [td, p, s] of l.vivos) poe(td, s && p.cena ? valor({ ...s, unidade: s.unidade === '0/1' ? '0/1' : '' }, quadroEm(p.cena, relogio.pos)) ?? '–' : '–'); }
}
function peExtras() { const v = visiveis().filter(pronta), b = $('m-extras'), busca = v.some(p => p.cena.extras === 'buscando'), falta = v.some(p => !p.cena.extras); b.disabled = busca || !v.length || !falta; b.textContent = busca ? 'Medindo' : falta || !v.length ? 'Medir tudo' : 'Todas as medidas'; }

/* ---------------------------------------------------------------- lateral: fase, eventos e clipe */
function montarFase() {
  const U = [...uniao().values()].filter(m => m.n && m.max - m.min > 1e-9), tem = k => U.some(m => m.id === k), acha = (re, fora) => (U.find(m => re.test(m.id) && m.id !== fora) || U.find(m => m.id !== fora) || {}).id || '';
  const x = tem(E.fx) ? E.fx : acha(/^tronco$/), y = tem(E.fy) ? E.fy : acha(/^agora$/, x);
  if (U.length) { E.fx = x; E.fy = y; }
  const op = (k, t) => { const s = h('select', { 'aria-label': t, disabled: !U.length, onchange: e => { E[k] = e.target.value; montarFase(); guardar(); redesenhar(); } }), g = new Map(); for (const m of U) { if (!g.has(m.grupo)) g.set(m.grupo, h('optgroup', { label: m.grupo })); g.get(m.grupo).append(h('option', { value: m.id }, `${m.nome} (${m.unidade || 'sem unidade'})`)); } s.append(...g.values()); s.value = E[k]; return h('label', { class: 'par' }, h('span', null, t), s); };
  $('p-fase').replaceChildren(h('div', { class: 'filtros' }, op('fx', 'Horizontal'), op('fy', 'Vertical')), U.length > 1 ? h('canvas', { id: 'fase', role: 'img', 'aria-label': 'Diagrama de fase das duas métricas' }) : h('p', { class: 'vazio' }, 'O diagrama precisa de duas métricas que variem no clipe.'), h('p', { class: 'vazio', id: 'fase-agora' }), h('p', { class: 'vazio' }, 'Cada ponto é um quadro. O marcador é a pose atual. A cor é a do personagem.'));
}
let botoesEv = [];
function montarEventos() {
  const c = pronta(atual()); botoesEv = [];
  $('p-eventos').replaceChildren(...(c && c.eventos.length ? c.eventos.map(e => { const b = h('button', { class: 'ev', type: 'button', onclick: () => { tocar(false); irPara(lugares(c, e.inicio)[0] + .5 * (E.modo === 'fase' ? 1 / c.total : 1000 / c.fps / alcance())); } }, h('b', null, e.nome), h('span', null, e.aberto ? `q${e.inicio}, fim desconhecido` : e.fim > e.inicio ? `q${e.inicio} a ${e.fim}` : `q${e.inicio}`), h('small', null, [e.grupo, e.osso].filter(Boolean).join(', ')), h('small', null, Math.round(e.inicio / c.fps * 1000) + ' ms')); botoesEv.push([b, e]); return b; }) : [h('p', { class: 'vazio' }, c ? 'Este clipe não tem eventos registrados.' : 'Os eventos aparecem quando a cena do painel ativo ficar pronta.')]));
}
function marcarEventos() { const c = pronta(atual()); if (!c) return; const q = quadroEm(c, relogio.pos); for (const [b, e] of botoesEv) b.classList.toggle('agora', e.inicio <= q && q <= e.fim); }
function montarClipe() {
  const p = atual(), c = pronta(p), s = p && porId(p.id), F = [];
  if (s) F.push(['Personagem', s.campeao], ['Skin', s.nome], ['Identificador', s.id], ...(s.pacote ? [['Procedência', 'pacote .fantome aberto nesta sessão'], ['Skin de origem', (porId(s.base) || {}).nome || s.base || 'não informada']] : []));
  if (p) F.push(['Clipe', p.clipe || 'não escolhido']);
  if (c) F.push(['Duração', `${Math.round(duracao(c))} ms, ${c.total} quadros`], ['Cadência', numero(c.fps, c.fps % 1 ? 2 : 0) + ' quadros por segundo'], ['Quadros desenhados', c.quadros.length === c.total ? 'todos' : `${c.quadros.length} dos ${c.total}. As métricas usam todos`], ['Fonte', c.fonte || 'não informada']);
  if (patch) F.push(['Versão do jogo', patch]);
  const av = [...new Set([...(p && avisosPac.get(p.id) || []), ...(c ? c.avisos : []), ...avisosCat])];
  $('p-clipe').replaceChildren(h('table', { class: 'fatos' }, h('tbody', null, F.map(([a, b]) => h('tr', null, h('th', { scope: 'row' }, a), h('td', null, b))))), ...av.map(a => h('p', { class: 'nota' }, icone('i-aviso'), h('span', null, a))));
}
/* Tudo que muda quando a cena, a seleção ou o painel ativo mudam. */
function conteudo() { relogio.remontar(); }
function montarConteudo() {
  if (latAberta()) { montarMetricas(); montarAba(); }
  medindo(); visao2d(); barra(); lentes(); modelos();
  medirDoca(); medirPalco(false);
  if (doca() === 'tabela') montarTabela();
  $('csv').disabled = !visiveis().some(pronta) || !(E.sel || []).length;
}
function montarAba() {
  for (const k of ['metricas', 'fase', 'eventos', 'clipe']) { const on = E.aba === k, b = $('aba-' + k); b.setAttribute('aria-selected', String(on)); b.tabIndex = on ? 0 : -1; $('p-' + k).hidden = !on; }
  if (E.aba === 'fase') montarFase(); else if (E.aba === 'eventos') montarEventos(); else if (E.aba === 'clipe') montarClipe();
}
function selReferencia() {
  const s = $('ref'), ap = $('apoio'); s.replaceChildren(h('option', { value: 0 }, 'ninguém'), ...visiveis().map((p, i) => i === ativo ? null : h('option', { value: i + 1 }, `${LETRAS[i]}  ${curtoDe(p)}`)).filter(Boolean));
  if (E.ref > E.n || E.ref === ativo + 1) { if (E.ref) E.ref = E.n > 1 ? (ativo ? 1 : 2) : 0; } s.value = String(E.ref); s.disabled = E.n < 2;
  const c = pronta(atual()), tem = c ? apoios(c).map(m => m.lado) : []; for (const o of ap.options) { o.disabled = !!o.value && !tem.includes(o.value); } ap.disabled = !tem.length; ap.title = tem.length ? 'Estimado pelo tornozelo' : 'Este movimento não tem essa estimativa'; ap.value = E.apoio; s.parentElement && (s.parentElement.hidden = E.n < 3);
}

/* ---------------------------------------------------------------- escolha de personagem, skin e clipe */
const X = { i: 0, id: '', novo: false, vez: 0, vezC: 0, lista: false, lido: '', abertos: new Map(), L: [] };
const FILTROS = [['tudo', 'Tudo', () => true], ['base', 'Só as originais', s => !s.pacote && s.slot === 0], ['skins', 'Skins, sem cromas', s => !s.pacote && s.slot && !s.croma], ['cromas', 'Só cromas', s => s.croma], ['minhas', 'Minhas skins', s => s.pacote], ['outros', 'Outros personagens', s => s.tipo === 'outro'], ['sem', 'Indisponíveis', s => s.indisponivel]];
const plural = (n, um, varios) => `${n.toLocaleString('pt-BR')} ${n === 1 ? um : varios}`;
/* Sem `i`, a biblioteca volta como estava. Com `i`, vai até a skin daquele lado. */
function abrirEscolha(i, mudo) {
  if (!lendoCatalogo) lerCatalogo().catch(x => recado(x.message)); if (!catalogo.length) { abrirPainel('escolha'); return; }
  const novo = i === -1, p = novo ? null : paineis[i ?? X.i] || atual(), vai = !X.lista || i != null && !novo && (X.novo || X.i !== i || X.id !== p.id);
  X.novo = novo && E.n < TETO; if (p) { X.i = paineis.indexOf(p); X.id = p.id; }
  if (vai) { $('e-busca').value = ''; montarTipos(); if (i != null) $('e-tipos').value = 'tudo'; const s = p && porId(p.id); if (s) X.abertos.set(grupoDe(s), true); }
  abrirPainel('escolha'); sincronizar(); if (vai) listarSkins(true); if (!mudo && !estreita()) $('e-busca').focus();
}
function montarTipos() {
  const antes = $('e-tipos').value; $('e-tipos').replaceChildren(...FILTROS.map(([k, t, f]) => [k, t, catalogo.filter(f).length]).filter(([k, , n]) => n || k === 'tudo' || k === 'minhas' && !DEMO).map(([k, t, n]) => h('option', { value: k }, `${t} (${n.toLocaleString('pt-BR')})`))); $('e-tipos').value = [...$('e-tipos').options].some(o => o.value === antes) ? antes : 'tudo';
  $('e-nota').hidden = !DEMO; $('e-nota').textContent = DEMO ? 'Estas são todas as skins desta página.' : '';
}
/* Títulos, lados e marcas acompanham o palco sem refazer as listas: busca e rolagem ficam onde estavam. */
function sincronizar() {
  if (!E.n || !paineis.length) return; if (X.i >= E.n || !paineis[X.i]) X.i = ativo; if (E.n >= TETO) X.novo = false; const p = paineis[X.i]; X.id = p.id;
  $('e-titulo').textContent = X.novo ? 'Adicionar personagem' : 'Personagem e skin';
  for (const [cx, mais] of [['e-lado', true], ['c-lado', false]]) {
    const L = visiveis().map((_, i) => [LETRAS[i], `Trocar em ${LETRAS[i]}`, !(mais && X.novo) && X.i === i, () => { X.i = i; X.novo = false; sincronizar(); }]); if (mais && E.n < TETO) L.push(['+', 'Adicionar outro personagem', X.novo, () => { X.novo = true; sincronizar(); }]);
    const foco = [...$(cx).children].indexOf(document.activeElement); $(cx).replaceChildren(...L.map(([t, d, on, f], i) => { const b = h('button', { type: 'button', title: d, 'aria-label': d, onclick: f }, t); b.style.setProperty('--p', t === '+' ? COR.meio : TINTAS[i]); aperta(b, on); return b; })); if (foco >= 0 && $(cx).children[foco]) $(cx).children[foco].focus();
  }
  const marca = (cx, id) => { for (const b of $(cx).querySelectorAll('.skin')) if (b.dataset.id === id) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current'); };
  marca('e-skins', X.novo ? '' : p.id);
  $('c-quem').textContent = nomeDe(p); $('c-pe').hidden = E.n < 2; $('c-junto').textContent = 'Vincular os movimentos'; $('e-todos').checked = E.juntos;
  if (X.lido === p.id) marca('e-clipes', p.clipe || ''); else if (!$('movimento').hidden && !$('encaixe').hidden) listarClipes();
}
const SECOES = ['Minhas skins', 'Campeões', 'Outros personagens'], secaoDe = s => s.pacote ? 0 : s.tipo === 'outro' ? 2 : 1, grupoDe = s => secaoDe(s) + s.campeao;
/* Todo o resultado entra na lista, em levas para não travar. Nada fica escondido atrás de um limite. */
function listarSkins(rola) {
  X.lista = true; const vez = ++X.vez, busca = semAcento($('e-busca').value).split(/\s+/).filter(Boolean), passa = (FILTROS.find(f => f[0] === $('e-tipos').value) || FILTROS[0])[2];
  const L = catalogo.filter(s => passa(s) && busca.every(x => s.procura.includes(x))), G = new Map(); for (const s of L) { const k = grupoDe(s); if (!G.has(k)) G.set(k, []); G.get(k).push(s); }
  const ordem = [...G].sort((a, b) => a[0][0] - b[0][0] || a[1][0].campeao.localeCompare(b[1][0].campeao, 'pt')), cx = $('e-skins'), varias = new Set(ordem.map(g => g[0][0])).size > 1; let secao = '', i = 0;
  $('e-conta').textContent = L.length ? `${plural(L.length, 'skin', 'skins')} de ${plural(G.size, 'personagem', 'personagens')}` + (L.length < catalogo.length ? `, entre ${catalogo.length.toLocaleString('pt-BR')}` : '') : '';
  cx.replaceChildren(...(L.length ? [] : [h('p', { class: 'vazio' }, $('e-tipos').value === 'minhas' && !busca.length ? 'Você ainda não importou nenhuma skin.' : 'Nada com esse nome. Confira o filtro ao lado da busca.')])); cx.scrollTop = 0;
  const leva = () => {
    if (vez !== X.vez) return;
    for (const fim = i + 50; i < fim && i < ordem.length; i++) { const [k, S] = ordem[i]; if (varias && k[0] !== secao) { secao = k[0]; cx.append(h('h3', null, SECOES[secao])); } cx.append(blocoSkins(k, S, busca.length && ordem.length <= 12)); }
    if (i < ordem.length) setTimeout(leva, 0);
    if (rola) { const eu = cx.querySelector('[aria-current=true]'); if (eu) { rola = false; if (eu.scrollIntoView) eu.scrollIntoView({ block: 'center' }); } }
  };
  leva();
}
function blocoSkins(k, S, abre) {
  S.sort((a, b) => a.croma - b.croma || a.slot - b.slot);
  const itens = () => S.map(s => h('button', { class: 'skin', type: 'button', disabled: !!s.indisponivel, 'data-id': s.id, 'aria-current': !X.novo && s.id === X.id ? 'true' : null, onclick: () => escolherSkin(s) }, h('b', null, s.nome), h('small', null, s.indisponivel || (s.pacote ? 'Minha' : s.croma ? 'Croma' : s.slot ? '' : 'Original'))));
  const corpo = h('div', { class: 'skins' }), cab = h('button', { class: 'campeao', type: 'button' }, icone('i-seta'), h('b', null, S[0].campeao), h('span', null, plural(S.length, 'skin', 'skins')));
  const mostra = v => { cab.setAttribute('aria-expanded', String(v)); corpo.hidden = !v; if (v && !corpo.children.length) corpo.append(...itens()); }; mostra(X.abertos.get(k) ?? !!(abre || S.length === 1 || k[0] === '0'));
  cab.onclick = () => { const v = corpo.hidden; X.abertos.set(k, v); mostra(v); }; return h('section', { class: 'bloco' }, cab, corpo);
}
function escolherSkin(s) {
  let p = X.novo ? null : paineis[X.i];
  if (!p) { if (E.n >= TETO) { recado(`Cabem até ${TETO} personagens.`); return; } p = criarPainel(s.id, (atual() || {}).clipe || null); p.acao = (atual() || {}).acao; paineis.splice(E.n, 0, p); paineis.length = Math.min(paineis.length, TETO); X.i = E.n; X.novo = false; E.n++; if (E.n === 2) E.ref = 2; }
  p.id = s.id; arrumar(); carregar(p); guardar();
}
function abrirMovimento(i) {
  const p = paineis[i ?? X.i] || atual(); if (!p) { abrirPainel('movimento'); return; } if (i != null && X.i !== i) $('c-busca').value = ''; X.i = paineis.indexOf(p); X.novo = false;
  abrirPainel('movimento'); sincronizar(); if (!estreita()) $('c-busca').focus();
}
async function listarClipes() {
  const vez = ++X.vezC, id = X.lido = paineis[X.i].id; X.L = []; $('c-conta').textContent = ''; $('e-clipes').replaceChildren(h('p', { class: 'vazio' }, 'Lendo os movimentos'));
  try { const L = await cenas.clipes(id); if (vez === X.vezC) { X.L = L; mostrarClipes(); } }
  catch (x) { if (vez === X.vezC) $('e-clipes').replaceChildren(h('p', { class: 'vazio' }, x.message), h('p', { class: 'vazio' }, h('button', { class: 'bt', type: 'button', onclick: listarClipes }, 'Tentar de novo'))); }
}
function mostrarClipes() {
  const busca = $('c-busca').value, L = X.L.filter(c => !busca || casa(rotuloClipe(c), busca)), G = new Map(), agora = (paineis[X.i] || {}).clipe; for (const c of L) { if (!G.has(c.acao)) G.set(c.acao, []); G.get(c.acao).push(c); }
  $('c-conta').textContent = plural(L.length, 'movimento', 'movimentos');
  $('e-clipes').replaceChildren(...[...G].map(([a, C]) => h('section', { class: 'bloco' }, h('h3', null, a.replace(/^./u, x => x.toUpperCase())), h('div', { class: 'skins' }, C.map(c => h('button', { class: 'skin', type: 'button', 'data-id': c.nome, 'aria-current': c.nome === agora ? 'true' : null, onclick: () => aplicar(c) }, h('b', null, semNome(c.nome) ? 'Sem nome' : c.nome), h('small', null, semNome(c.nome) ? c.nome : subacao(c) ? acaoPt(c) : '')))))), ...(L.length ? [] : [h('p', { class: 'vazio' }, X.L.length ? 'Nenhum movimento com esse nome.' : 'Esta skin não tem movimento que se possa tocar aqui.')]));
}
function aplicar(c) { const p = paineis[X.i]; if (p) escolherMov(p, c); }

/* ---------------------------------------------------------------- janela de comparação, de comparar.js */
const JANELA = window.Comparacao && typeof window.Comparacao.abrir === 'function' ? window.Comparacao : null;
function lerPar() {
  const a = atual(), r = referencia(), nome = p => p ? `${letraDe(p)}: ${curtoDe(p)}, ${p.clipe || 'sem movimento'}` : '', ca = pronta(a) || null, cr = r ? r.cena : null;
  return { ativo: ca, referencia: cr, rotuloAtivo: nome(a), rotuloReferencia: nome(r), quadroAtivo: ca ? quadroEm(ca, relogio.pos) : 0, quadroReferencia: cr ? quadroEm(cr, relogio.pos) : 0, modo: E.modo, acaoAtiva: (a && a.acao) || '', acaoReferencia: (r && r.acao) || '' };
}
function escolherMetrica(k) {
  k = String(k);
  E.sel = [k, ...(E.sel || []).filter(x => x !== k)]; E.semCurva = E.semCurva.filter(x => x !== k); E.doca = 'curvas'; foco = k; mostrar(); $('faixas').scrollTop = 0; guardar();
  const no = E.camadas.partes && par().some(p => partesDe(p.cena, p.cena.metricas.get(k))); recado(`${nomeMetrica(k)} está no topo das curvas${no ? ' e marcada no corpo' : ''}.`);
}
function irQuadro(q) { const c = pronta(atual()); if (!c || !Number.isFinite(q)) return; tocar(false); irPara(meioDoQuadro(c, Math.max(0, Math.min(c.total - 1, Math.round(q))))); }
function falhouComparacao() { E.doca = 'tabela'; mostrar(); recado('A comparação não abriu. A tabela abaixo mostra as métricas escolhidas.'); }
function abrirComparacao() {
  if (vivo) { fecharComparacao(); return; } if (!par().length) return;
  tocar(false); extrasDoPar(true); if (!JANELA) { falhouComparacao(); return; }
  ultimo = 'dir'; comparando = true; organizar();
}
/* Pelo botão da barra, por Esc ou pelo Fechar de dentro, que avisa por evento. O inspetor volta se estava aberto. */
function fecharComparacao() { if (!comparando) return; devolveFoco('painel-comparacao', 'comparar'); comparando = false; organizar(); }
function ligarComparacao() { try { if (JANELA && JANELA.ligar) JANELA.ligar({ ler: lerPar, escolher: escolherMetrica, ir: irQuadro }); } catch (x) { console.error(x); } $('comparar').onclick = abrirComparacao; $('contornos').onclick = contornos; $('ver-visao').onclick = abrirVisao2d; document.addEventListener('fechar-comparacao', fecharComparacao); }

function setas(lista, campo) {
  const anda = (e, d) => { const L = [...lista.querySelectorAll('button')], i = L.indexOf(document.activeElement) + d; e.preventDefault(); if (i < 0) campo.focus(); else if (L[i]) L[i].focus(); };
  campo.addEventListener('keydown', e => { if (e.key === 'ArrowDown') { const b = lista.querySelector('button'); if (b) { e.preventDefault(); b.focus(); } } });
  lista.addEventListener('keydown', e => { if (e.key === 'ArrowDown') anda(e, 1); if (e.key === 'ArrowUp') anda(e, -1); });
}

/* ---------------------------------------------------------------- pacotes .fantome do dono: só leitura, valem na sessão */
const avisosPac = new Map(), envios = []; let baseEscolhida = '', enviando = false;
const LIMITE = 'Esta página mostra só as cenas que vieram nela e não abre .fantome.';
function abrirPacotes() { if (DEMO) { recado(LIMITE); return; } abrirPainel('pacotes'); listarBases(); desenharEnvios(); }
function listarBases() {
  const b = porId(baseEscolhida), busca = $('p-busca').value; $('p-base-nome').textContent = b ? b.nome : 'detectar pelo arquivo';
  const L = catalogo.filter(s => !s.pacote && !s.indisponivel && (!busca || casa(s.procura, busca))), item = (v, t, d) => h('button', { class: 'item', type: 'button', 'aria-current': v === baseEscolhida ? 'true' : null, onclick: () => { baseEscolhida = v; listarBases(); } }, h('b', null, t), h('span', null, d));
  $('p-bases').replaceChildren(item('', 'Detectar pelo arquivo', 'automático'), ...L.slice(0, 60).map(s => item(s.id, s.nome, s.slot ? s.campeao : 'original')), ...(L.length > 60 ? [h('p', { class: 'vazio' }, `60 de ${L.length}. Busque pelo nome.`)] : L.length ? [] : [h('p', { class: 'vazio' }, 'Nenhuma skin com esse nome.')]));
}
function receber(arquivos) {
  const L = [...arquivos]; if (!L.length) return;
  if (DEMO || !catalogo.length) { DEMO ? recado(LIMITE) : recado('Espere o catálogo abrir e solte de novo.'); return; }
  for (const f of L) { const ruim = !/\.fantome$/i.test(f.name) ? 'Este arquivo não é .fantome.' : !f.size ? 'O arquivo está vazio.' : ''; envios.unshift({ f, base: baseEscolhida, estado: ruim ? 'erro' : 'fila', texto: ruim, fatal: !!ruim, parte: 0, skins: [] }); }
  abrirPacotes(); proximoEnvio();
}
function desenharEnvios() {
  $('p-fila').replaceChildren(...envios.map(e => {
    const anda = e.estado === 'enviando' || e.estado === 'lendo', el = h('div', { class: 'pac' + (e.estado === 'erro' ? ' erro' : '') }, h('b', null, e.f.name));
    if (anda) el.append(h('button', { class: 'bt', type: 'button', onclick: () => e.xhr && e.xhr.abort() }, 'Cancelar'));
    else if (e.estado === 'erro' && !e.fatal) el.append(h('button', { class: 'bt', type: 'button', onclick: () => { e.base = baseEscolhida; e.estado = 'fila'; e.texto = ''; desenharEnvios(); proximoEnvio(); } }, 'Tentar de novo'));
    else el.append(h('span'));
    if (anda) { e.barra = h('progress', { max: 1, 'aria-label': 'Envio de ' + e.f.name }); if (e.estado === 'enviando') e.barra.value = e.parte; el.append(e.barra); }
    const t = { fila: 'Na fila', enviando: 'Abrindo o arquivo', lendo: 'Lendo as skins do pacote', erro: e.texto, pronto: '' }[e.estado]; if (t) el.append(h('p', null, t));
    if (e.estado === 'erro' && !e.fatal) el.append(h('p', { class: 'fraco' }, 'Se a skin de origem não foi reconhecida, escolha-a acima e tente de novo.'));
    for (const s of e.skins) el.append(h('div', { class: 'linha' }, h('span', null, s.nome), h('button', { class: 'bt', type: 'button', onclick: () => ladoALado(s) }, 'Comparar com a original')));
    for (const a of e.avisos || []) el.append(h('p', null, a));
    return el;
  }));
}
function enviar(e) {
  return new Promise((ok, ruim) => {
    const x = e.xhr = new XMLHttpRequest(), par = new URLSearchParams({ nome: e.f.name }); if (e.base) par.set('base', e.base);
    x.open('POST', '/api/fantome?' + par); x.setRequestHeader('Content-Type', 'application/octet-stream'); x.setRequestHeader('Accept', 'application/json');
    x.upload.onprogress = v => { if (v.lengthComputable) { e.parte = v.loaded / v.total; if (e.barra) e.barra.value = e.parte; } };
    x.upload.onload = () => { e.estado = 'lendo'; desenharEnvios(); };
    x.onerror = () => ruim(new Error('O envio parou no meio. Confira se ' + COMANDO + ' continua aberto e se o arquivo ainda está no lugar.')); x.onabort = () => ruim(new Error('Cancelado.'));
    x.onload = () => { let d = null; try { d = JSON.parse(x.responseText); } catch { /* resposta sem JSON: o código explica */ }
      if (x.status >= 200 && x.status < 300 && d && Array.isArray(d.skins)) ok(d);
      else ruim(new Error(d && d.erro ? String(d.erro) : x.status === 404 || x.status === 405 || x.status === 501 ? 'Este visor ainda não abre .fantome. Feche e rode ' + COMANDO + ' de novo.' : `O visor recusou o arquivo (erro ${x.status}).`)); };
    x.send(e.f);
  });
}
async function proximoEnvio() {
  if (enviando) return; const e = envios.findLast(x => x.estado === 'fila'); if (!e) return;
  enviando = true; e.estado = 'enviando'; e.parte = 0; desenharEnvios();
  try {
    const d = await enviar(e), avisos = lerAvisos(d.avisos), L = juntar(d.skins);
    if (!L.length) throw new Error(['O pacote não trouxe nenhuma skin que se possa mostrar.', ...avisos].join(' '));
    e.skins = L; e.avisos = avisos; e.estado = 'pronto'; for (const s of L) { avisosPac.set(s.id, avisos); cenas.renovar(s.id); for (const p of paineis) if (p.id === s.id) p.movDe = ''; }
    E.pacote = L[0].id; X.lista = false; X.lido = ''; ladoALado(L[0]); if (!$('escolha').hidden) abrirEscolha(null, true);
  } catch (x) { e.estado = 'erro'; e.texto = x.message; }
  e.xhr = e.barra = null; enviando = false; desenharEnvios();
  if (envios.some(x => x.estado === 'fila')) proximoEnvio();
}
/* A sua em A e a original em B, sem aumentar quantos estão na tela. */
/* ---- o projeto aberto: a skin dele em A e a original em B. A edição chega como uma skin de id novo a cada mudança, e só ela troca. Quem chama é vivo.js. */
const virtuais = new Set(), seguido = { p: null, id: '', base: '', vez: 0 }, PROJ = { r: null, modelo: 'principal', n: 0 }; let VIVO = null, chegada = null;
function esquecer(ident) { virtuais.delete(ident); catalogo = catalogo.filter(s => s.id !== ident); cenas.esquecer(ident); }
/* Do que está em `p`, a parte do projeto: corpo ou sombra. null: é skin da Riot ou pacote. */
const parteDe = p => PROJ.r && p && virtuais.has(p.id) && (PROJ.r.modelos || []).find(m => m.skin.base === (porId(p.id) || {}).base) || null;
/* O nome do arquivo do clipe à vista, o mesmo que ./f folha e a varredura usam. '' se ninguém sabe. */
function arquivoDe(p) { const c = p && p.cena, m = c && parteDe(p); return !c ? '' : m && (m.arquivos[c.folha] || m.arquivos[c.clipe]) || ((p.ordem || []).find(x => x.nome === c.clipe) || {}).arquivo || ''; }
/* O servidor disse algo do projeto; null: fechou, ou não há nenhum. */
function projetoMudou(r, modelo) {
  const abriu = !r !== !PROJ.r; PROJ.r = r; PROJ.modelo = modelo; if (r) E.projeto = r.nome; else if (VIVO && !VIVO.aberto) E.projeto = '';
  const n = r ? achados.ler(r.varredura || null) : 0; if (abriu || n !== PROJ.n) { PROJ.n = n; mostrar(); rotular(); guardar(); }
  if ((!r || r.estado === 'erro' && !r.skin) && !paineis.length) lerCatalogo().then(montarSalvos, semCatalogo);      // sem projeto que abra, fica o comparador; a faixa diz o motivo
}
const achados = window.Achados.criar({ lista: $('achados'), rotulo: a => rotuloClipe({ nome: a.clipe || a.arquivo, acao: a.acao, arquivo: a.arquivo }), abrir: verAchado, mudou: () => redesenhar() });
/* Um clique no achado: a parte, o clipe, a câmera e o quadro dele, parado. */
async function verAchado(a) {
  const p = visiveis().find(parteDe); tocar(false); chegada = { arquivo: a.arquivo, quadro: a.quadro }; if (a.vista) { soltarGiro(); if (a.vista !== E.vista) { E.vista = a.vista; controles(); } }
  if (!p || a.modelo !== PROJ.modelo) { VIVO.ver(a.modelo, a.clipe); return; }
  if (arquivoDe(p) === a.arquivo && p.cena.vista === E.vista) return chegar(p);
  const L = await cenas.clipes(p.id), c = L.find(c => c.nome === a.clipe); if (!c) { chegada = null; recado(`Este clipe não está na lista: ${a.arquivo}.`); return; } escolherMov(p, c); for (const o of visiveis()) if (o !== p && o.cena && o.cena.vista !== E.vista) carregar(o);
}
function chegar(p) { if (!chegada || p !== atual() || arquivoDe(p) !== chegada.arquivo) return; const q = chegada.quadro; chegada = null; irQuadro(q); }
/* O que está na tela em palavras, com o comando que mostra o mesmo a um agente. */
function textoDaTela() {
  const p = atual(), c = pronta(p) || null; if (!c) return ''; const m = parteDe(p), P = c.projecao || {}, metro = P.matriz ? Math.hypot(...P.matriz[0].slice(0, 3)) : 0;
  return window.Achados.texto({ projeto: m ? PROJ.r.nome : '', skin: nomeDe(p), modelo: m ? m.modelo : 'principal', arquivo: arquivoDe(p), rotulo: rotuloClipe({ nome: c.clipe, acao: p.acao, arquivo: arquivoDe(p) }), quadro: quadroEm(c, relogio.pos), total: c.total,
    camera: cameraDaTela(), giro: P.giro || 0, inclinacao: P.inclinacao || 0, osso: metro && p.lugar ? LENTE.osso : '', escala: metro && p.lugar ? Math.min(p.w, p.h) / (p.lugar[2] * metro) : 0 });
}
async function copiarTela() {
  const t = textoDaTela(); if (!t) return recado('Ainda não há quadro na tela.');
  try { await navigator.clipboard.writeText(t); } catch { const x = h('textarea', { class: 'fora' }); x.value = t; document.body.append(x); x.select(); const foi = document.execCommand('copy'); x.remove(); if (!foi) return recado('O navegador não deixou copiar: ' + t); }
  recado('Copiado: ' + t.split('\n')[0]);
}
/* Projeto ou parte que acaba de abrir: a tela passa a ser ela e a original, no mesmo clipe. */
async function abrirPar(skin, clipe) {
  const vez = ++seguido.vez, antes = paineis[0], quer = clipe || (seguido.base && antes ? antes.clipe : null); if (!porId(skin.base)) juntar([{ id: skin.base, nome: skin.nome_da_base, campeao: skin.campeao, slot: skin.slot }]);
  const L = [skin.id, skin.base].map(i => { const p = criarPainel(i, quer); p.acao = antes ? antes.acao : ''; return p; });
  for (const p of paineis.splice(0, paineis.length, ...L)) { soltarModelo(p); if (p.corte) p.corte.abort(); p.vez++; clearInterval(p.pulso); }
  E.n = 2; ativo = 0; E.ref = 2; Object.assign(seguido, { p: L[0], id: skin.id, base: skin.base }); for (const x of [...virtuais]) if (!paineis.some(y => y.id === x)) esquecer(x);
  arrumar(); guardar(); await Promise.all(L.map(p => carregar(p))); if (!lendoCatalogo) lerCatalogo().catch(() => {}); if (vez !== seguido.vez) return false; if (L[0].estado === 'erro') throw new Error(L[0].erro); return true;
}
/* Prepara tudo num painel fora da tela e só troca quando está pronto. Falhou: o que estava à vista fica. true: entrou. false: um pedido mais novo tomou o lugar. */
async function abrirAoVivo(skin, clipe) {
  if (!skin || typeof skin.id !== 'string' || !skin.id) throw new Error('A edição veio sem a ficha da skin.');
  const novo = !porId(skin.id); if (novo) { juntar([skin]); virtuais.add(skin.id); X.lido = ''; } if (skin.base && (seguido.base !== skin.base || !paineis.length)) return abrirPar(skin, clipe);
  const vez = ++seguido.vez, vale = () => vez === seguido.vez, segue = visiveis().includes(seguido.p) && seguido.p.id === seguido.id, p = segue ? seguido.p : atual(); if (!p) throw new Error('Ainda não há personagem na tela.');
  const dono = p.id;
  const larga = () => { if (novo && !paineis.some(x => x.id === skin.id)) esquecer(skin.id); };
  for (let volta = 0; ; volta++) {
    const vista = E.vista, pedido = p.clipe, t = criarPainel(skin.id, clipe || pedido); t.acao = p.acao; let entra; try { entra = await carregar(t, true); } finally { clearInterval(t.pulso); }
    const some = () => { t.vez++; if (entra) entra(); soltarModelo(t); }; if (!vale()) { some(); larga(); return false; }
    if (!visiveis().includes(p) || p.id !== dono) { some(); larga(); throw new Error('O painel foi trocado enquanto a edição carregava.'); }
    if (E.vista !== vista || !clipe && p.clipe !== pedido) { some(); if (volta < 3) continue; larga(); throw new Error('A tela mudou várias vezes durante o carregamento.'); }
    if (entra) entra(); if (!t.cena) { soltarModelo(t); larga(); completarDepois(); throw new Error(t.erro || 'A edição não abriu.'); }
    if (p.corte) p.corte.abort(); p.vez++; clearInterval(p.pulso); soltarModelo(p); p.pediu = (p.pediu || 0) + 1;
    Object.assign(p, { id: skin.id, clipe: t.clipe, acao: t.acao, cena: t.cena, modelo: t.modelo, estado: 'pronto', erro: '', movDe: '' }); t.modelo = null; seguido.p = p; seguido.id = skin.id; estadoDoPainel(p);
    for (const x of [...virtuais]) if (!paineis.some(y => y.id === x)) esquecer(x);
    rotular(); selReferencia(); guardar(); conteudo(); extrasDoPar(); completarDepois(); return true;
  }
}
function ladoALado(s) {
  const v = visiveis(), resto = paineis.slice(E.n), jaBase = v.find(p => p.id === s.base), jaMod = v.find(p => p.id === s.id), clipe = (jaBase || jaMod || atual() || {}).clipe || null, temBase = !!porId(s.base);
  const b = temBase ? jaBase || criarPainel(s.base, clipe) : null, m = jaMod || criarPainel(s.id, clipe); if (m.clipe !== clipe) { m.clipe = clipe; m.estado = 'espera'; }
  const dupla = [m, b].filter(Boolean), outros = v.filter(p => !dupla.includes(p)), cabem = Math.max(dupla.length, Math.min(TETO, E.n)), ficam = [...dupla, ...outros].slice(0, cabem), fora = [...dupla, ...outros].slice(cabem);
  const guardados = [...fora, ...resto].slice(0, TETO - ficam.length), saem = [...fora, ...resto].filter(p => !guardados.includes(p));
  for (const p of saem) { soltarModelo(p); if (p.corte) p.corte.abort(); p.vez++; clearInterval(p.pulso); }
  paineis.splice(0, paineis.length, ...ficam, ...guardados); E.n = ficam.length; ativo = 0; E.ref = b ? 2 : 0;
  arrumar(); guardar(); for (const p of visiveis()) if (p.estado === 'espera' || p.estado === 'erro' && dupla.includes(p)) carregar(p);
  recado(b ? `${s.nome} ao lado de ${porId(s.base).nome}` + (fora.length ? `. Saiu ${fora.map(curtoDe).join(', ')}` : '') : `${s.nome} aberta. A skin de origem não está no catálogo.`);
}
function ligarPacotes() {
  $('p-soltar').onclick = () => $('p-arquivo').click(); $('p-busca').oninput = listarBases; setas($('p-bases'), $('p-busca'));
  $('p-arquivo').onchange = e => { receber(e.target.files); e.target.value = ''; };
  const traz = e => e.dataTransfer && [...e.dataTransfer.types].includes('Files'), marca = v => document.body.classList.toggle('arrastando', v);
  for (const n of ['dragenter', 'dragover']) addEventListener(n, e => { if (traz(e)) { e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; marca(true); } });
  addEventListener('dragleave', e => { if (!e.relatedTarget) marca(false); });
  addEventListener('drop', e => { marca(false); if (traz(e)) { e.preventDefault(); receber(e.dataTransfer.files); } });
}

/* ---------------------------------------------------------------- CSV */
function baixarCsv() {
  /* Texto que começa com sinal de fórmula leva apóstrofo, para a planilha não executar. */
  const t = v => { v = String(v ?? ''); if (/^[=+\-@\t\r]/.test(v)) v = "'" + v; return /[",\n\r]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; };
  const L = ['painel,id,skin,clipe,vista,metrica,id_original,nome,grupo,unidade,regiao,lado,osso,quadro,ms,fase,valor'];
  visiveis().forEach((p, i) => { const c = p.cena; if (c) for (const k of E.sel) { const m = c.metricas.get(k); if (m) { const a = [i + 1, t(p.id), t(nomeDe(p)), t(p.clipe), t(c.vista), t(m.id), t(m.bruto), t(m.nome), t(m.grupo), t(m.unidade), t(m.regiao), t(m.lado), t(m.osso)].join(','); m.valores.forEach((v, q) => L.push(`${a},${q},${+(q / c.fps * 1000).toFixed(3)},${+(q / c.total).toFixed(5)},${v ?? ''}`)); } } });
  if (L.length < 2) { recado('Nenhum valor selecionado para exportar.'); return; }
  const u = URL.createObjectURL(new Blob(['\ufeff' + L.join('\r\n')], { type: 'text/csv;charset=utf-8' })), a = h('a', { href: u, download: 'forja-metricas.csv' }); document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(u), 5000); recado(`CSV com ${(L.length - 1).toLocaleString('pt-BR')} valores`);
}

/* ---------------------------------------------------------------- controles */
function controles() {
  const iv = CAMERAS.findIndex(v => v[0] === E.vista), cx = $('vistas'); nomeDaCamera(); $('ver-cameras').title = `${cameraDaTela()}. ${GIRO ? '' : (CAMERAS[iv] || [])[3] || ''}. Escolher entre ${CAMERAS.length} (C)`; poe($('v-conta'), CAMERAS.length > 1 ? `${iv + 1} de ${CAMERAS.length}` : ''); $('v-antes').disabled = $('v-depois').disabled = CAMERAS.length < 2;
  if (!cx.children.length) for (const g of new Set(CAMERAS.map(v => v[2]))) { const L = CAMERAS.filter(v => v[2] === g); if (L.length) cx.append(h('section', { role: 'group', 'aria-label': g }, h('h2', null, g), h('div', { class: 'cams' }, L.map(([k, t, , d]) => h('button', { type: 'button', 'data-v': k, onclick: () => { mudarVista(k); } }, h('b', null, t), d && h('small', null, d)))))); }
  for (const b of cx.querySelectorAll('[data-v]')) aperta(b, b.dataset.v === E.vista);
  segmento($('modo'), [['fase', 'Ciclo', 'Os dois começam e terminam juntos'], ['ms', 'Tempo real', 'Cada um na sua duração. O mais curto se repete']], E.modo, trocarModo);
  if (!$('vel').options.length) $('vel').append(...VELS.map(v => h('option', { value: v }, v.toLocaleString('pt-BR') + '×'))); $('vel').value = String(E.vel);
  segmento($('ver-doca'), [...(PROJ.r ? [['achados', PROJ.n ? `Achados ${PROJ.n}` : 'Achados', 'O que a varredura achou neste projeto']] : []), ['curvas', 'Curvas'], ['tabela', 'Tabela']], doca(), v => { E.doca = doca() === v ? '' : v; mostrar(); guardar(); });
  const cam = $('camadas'); if (!cam.children.length) cam.append(...CAMADAS.filter(x => !COM_BOTAO[x[0]]).map(([k, t, , tecla]) => h('label', null, h('input', { type: 'checkbox', 'data-c': k, onchange: () => camada(k) }), h('span', null, t), h('kbd', null, tecla))), h('button', { class: 'bt', type: 'button', onclick: fundo }, 'Mudar o fundo', h('kbd', null, 'B')));
  for (const x of cam.querySelectorAll('input')) x.checked = E.camadas[x.dataset.c];
  $('doca').classList.toggle('com-eventos', E.camadas.eventos); aperta($('t-repetir'), E.repetir); visao2d(); barra();
}
function trocarModo(v) { if (v === E.modo) return; const c = mestre(), q = c ? quadroEm(c, relogio.pos) : 0; E.modo = v; if (c) relogio.pos = E.modo === 'fase' ? (q + .5) / c.total : (q + .5) / c.fps * 1000 / alcance(); controles(); guardar(); redesenhar(); }
/* Contornos e medidas de imagem dependem da câmera: o estado sai das cenas que estão na tela. */
function visao2d() {
  const P = visiveis().filter(pronta), com = P.filter(p => p.cena.contornos && p.cena.contornos.some(L => L.length)), sem = P.filter(p => !com.includes(p)), mede = P.some(p => [...p.cena.metricas.values()].some(ehVisao)), nota = [];
  const b = $('contornos'), vem = P.some(p => p.cena.previa && !p.cena.falhaImagem); b.disabled = !com.length && !vem; aperta(b, !b.disabled && E.camadas.contornos); $('ver-visao').disabled = !mede && !vem;
  if (!P.length) nota.push('Disponível quando a cena terminar de abrir.');
  else if (P.some(p => p.cena.previa)) { const x = P.find(p => p.cena.falhaImagem); nota.push(x ? `A leitura OpenCV falhou: ${x.cena.falhaImagem}` : querVisao() ? 'Lendo as imagens com OpenCV. O resto já funciona.' : 'Contornos e medidas da imagem são lidos quando você pede. Leva de segundos a meio minuto, conforme o clipe.'); }
  else if (!com.length) nota.push(P.some(p => p.cena.contornos) ? 'O OpenCV não achou contorno nas imagens desta câmera.' : 'Esta cena não trouxe contornos.' );
  else if (sem.length) nota.push(`Sem contorno em ${sem.map(letraDe).join(', ')}.`);
  if (P.length && !mede && !P.some(p => p.cena.previa)) nota.push('Também não há medidas de Visão 2D aqui.');
  if (com.length || mede) {
    nota.push(`Lidos da imagem na câmera ${nomeVista(P[0].cena.vista)}. Mostram a silhueta em 2D, simplificada. Não medem profundidade nem a malha, e mudam com a câmera. Vêm da pintura original, qualquer que seja o modo mostrado.`);
    const lidos = c => c.lidos || c.quadros.length, pula = P.filter(p => lidos(p.cena) < p.cena.total); if (pula.length) nota.push(`Leituras: ${pula.map(p => `${letraDe(p)} em ${lidos(p.cena)} de ${p.cena.total} quadros`).join(', ')}. Os outros ficam sem leitura, e a curva não os liga.`);
  }
  poe($('cv-nota'), nota.join(' '));
}
function contornos() { visao2d(); if ($('contornos').disabled) recado($('cv-nota').textContent); else { camada('contornos'); completarDepois(0); motores(); } }
function grupoVisao() { const m = [...uniao().values()].find(ehVisao); return m ? m.grupo : ''; }
function abrirVisao2d() {
  const g = grupoVisao(); if (!g) { pediuVisao = visiveis().some(p => p.cena && p.cena.previa && !p.cena.falhaImagem); completarDepois(0); motores(); visao2d(); recado($('cv-nota').textContent); return; }
  E.filtros = { busca: '', grupo: g, regiao: '', lado: '', osso: '', so: false }; $('m-busca').value = ''; E.grupos['?' + g] = true; E.aba = 'metricas'; abrirLateral(); $('m-lista').scrollTop = 0; $('aba-metricas').focus(); guardar();
}
/* Fixo ou Gradual, para a Trajetória e para o Rastro da coluna. Escolher o modo com a trajetória desligada também a liga. */
function modoRastro() { E.gradual = !E.gradual; if (!$('btn-trajetoria').disabled) E.camadas.trajetoria = true; controles(); barra(); guardar(); redesenhar(); }
function camada(k) { E.camadas[k] = !E.camadas[k]; controles(); guardar(); medirPalco(); }
function fundo() { E.luz = (E.luz + 1) % 3; guardar(); redesenhar(); }
function puxar() {
  const p = $('puxador'); let y = 0, h0 = 0, on = false; const poeAlto = v => { E.alto = Math.max(76, v); E.alto = alturaDoca(); medirDoca(); medirPalco(); };
  const abre = () => { if (!doca()) { E.doca = PROJ.r ? 'achados' : 'curvas'; mostrar(); } };
  p.onpointerdown = e => { if (e.button) return; e.preventDefault(); p.focus({ preventScroll: true }); abre(); on = true; y = e.clientY; h0 = alturaDoca(); p.setPointerCapture(e.pointerId); document.body.classList.add('puxando'); };
  p.onpointermove = e => { if (on) poeAlto(h0 + y - e.clientY); };
  p.onpointerup = p.onpointercancel = () => { if (on) { on = false; document.body.classList.remove('puxando'); guardar(); } };
  p.ondblclick = () => { E.alto = 0; medirDoca(); medirPalco(); guardar(); };
  p.onkeydown = e => { const d = { ArrowUp: 24, ArrowDown: -24 }[e.key]; if (d) { e.preventDefault(); e.stopPropagation(); abre(); poeAlto(alturaDoca() + d); guardar(); } };
}
function mostrar() { const d = doca(); $('achados').hidden = d !== 'achados'; $('faixas').hidden = d !== 'curvas'; $('tabela').hidden = d !== 'tabela'; controles(); organizar(); }
function velocidade(d) { E.vel = VELS[Math.max(0, Math.min(VELS.length - 1, VELS.indexOf(E.vel) + d))]; controles(); guardar(); }
function repetir() { E.repetir = !E.repetir; controles(); guardar(); }

/* ---------------------------------------------------------------- painéis encaixados: um de cada lado, o palco e o tempo sempre à vista */
let ultimo = 'esq', comparando = false, vivo = false; const rolagem = new Map();
const latAberta = () => !$('lateral').hidden;
/* O estado diz o que foi pedido. Se os dois lados não couberem, aparece o último aberto, e o outro volta quando este fechar. */
function organizar() {
  const w = larguraTela(), quer = comparando || E.lateral, dir = comparando ? Math.max(480, Math.min(570, w * .38)) : 320;
  const disputa = !!E.painel && quer && (estreita() || w - 66 - 300 - dir < 460), esq = disputa && ultimo === 'dir' ? '' : E.painel, comDir = quer && !(disputa && ultimo === 'esq'), comp = comDir && comparando;
  const troca = (el, some) => { if (el.hidden === some) return; const L = [...el.querySelectorAll('.rola')]; if (some) for (const x of L) rolagem.set(x, x.scrollTop); el.hidden = some; if (!some) for (const x of L) x.scrollTop = rolagem.get(x) || 0; };
  if (!esq) for (const k in FERR) troca($(k), true); $('encaixe').hidden = !esq; if (esq) for (const k in FERR) troca($(k), k !== esq);
  for (const k in FERR) { aperta($(FERR[k]), k === esq); $(FERR[k]).setAttribute('aria-expanded', String(k === esq)); }
  troca($('lateral'), !comDir || comp); $('painel-comparacao').hidden = !comp;
  for (const [b, v] of [['ver-lateral', comDir && !comp], ['comparar', comp]]) { aperta($(b), v); $(b).setAttribute('aria-expanded', String(v)); }
  const cl = document.body.classList; cl.toggle('com-esquerda', !!esq); cl.toggle('com-lateral', comDir && !comp); cl.toggle('comparando', comp); cl.toggle('sem-lateral', !comDir || comp);
  if (comp !== vivo) { vivo = comp; try { if (comp) JANELA.abrir(); else { if (JANELA.fechar) JANELA.fechar(); if (disputa) comparando = false; } } catch (x) { console.error(x); if (comp) { comparando = vivo = false; $('painel-comparacao').hidden = true; falhouComparacao(); return; } } }
  conteudo();
}
const devolveFoco = (cx, b) => { if ($(cx).contains(document.activeElement)) $(b).focus(); };
function abrirPainel(k) { ultimo = 'esq'; E.painel = k; organizar(); guardar(); }
function fecharPainel() { const k = E.painel; if (!k) return; devolveFoco('encaixe', FERR[k]); E.painel = ''; organizar(); guardar(); }
function alternar(k) {
  if (E.painel === k && !$('encaixe').hidden) { fecharPainel(); return; }
  if (k === 'escolha') abrirEscolha(); else if (k === 'movimento') abrirMovimento(); else if (k === 'pacotes') abrirPacotes(); else { abrirPainel(k); if (k === 'cameras') { const b = $('vistas').querySelector('[aria-pressed=true]'); if (b) b.focus(); } }
}
function abrirLateral() { comparando = false; E.lateral = true; ultimo = 'dir'; organizar(); guardar(); extrasDoPar(); }
function lateral() { if (!latAberta()) { abrirLateral(); return; } devolveFoco('lateral', 'ver-lateral'); E.lateral = false; organizar(); guardar(); }
function recolher() { if (vivo) fecharComparacao(); else if (E.painel && !$('encaixe').hidden && (ultimo === 'esq' || !latAberta())) fecharPainel(); else if (latAberta()) lateral(); else return false; return true; }
const ATALHOS = [['Espaço', 'Tocar ou pausar'], ['Setas', 'Um quadro. Com Shift, dez'], ['Home, End', 'Primeiro e último quadro'], ['+ e −', 'Velocidade'], ['Vírgula, ponto', 'Câmera anterior e próxima'], ['C', 'Escolher a câmera'], ['X', 'Comparar métricas'], ['S', 'Vincular ou soltar os movimentos'], ['P, J, U', 'Pontos, ligações e trajetória'], ['O', 'Esqueleto completo'], ['Z', 'Textura, malha, grade UV e mapas'], ['0', 'Enquadramento automático'], ['H, W', 'Enquadrar tudo, ou só o corpo'], ['Mira na barra', 'Recentralizar: volta ao centro e a 100%, na mesma câmera e pose'], ['Rolar', 'Zoom no que está sob o ponteiro, e a tela segue aquela junta'], ['Arrastar', 'Girar o personagem. Com Shift ou o botão direito, mover'], ['Q', 'Nitidez fixa ou equilibrada'], ['D, F', 'Contornos da imagem e medidas de Visão 2D'], ['T, Y', 'Trocar a skin e o movimento'], ['A', 'Adicionar personagem'], ['1 a 8', 'Mudar o ativo, com três ou mais na tela'], ['/', 'Buscar métrica'], ['E, V, R, N, G, K', 'Coluna, vertical, rastro, números, grade e eventos'], ['B', 'Fundo do palco'], ['L', 'Repetir'], ['M', 'Escolher métricas'], ['I', 'Importar minha skin']];
function teclas(e) {
  const t = e.target, eh = q => !!(t && t.matches && t.matches(q)); if (e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented) return;
  if (e.key === 'Escape') { if (!(eh('input[type=search]') && t.value) && recolher()) e.preventDefault(); return; }
  if (eh('input, select, textarea') && !(t.type === 'checkbox' && e.key !== ' ')) return;
  const k = e.key; if (k === ' ' && t && t.closest && t.closest('button, summary')) return; if (/^Arrow/.test(k) && eh('[role=tab]')) return;
  const c = CAMADAS.find(x => x[3].toLowerCase() === k.toLowerCase());
  if (relogio.oculto) return;                            // palco coberto
  const f = { ' ': () => tocar(!relogio.tocando), ArrowLeft: () => passo(e.shiftKey ? -10 : -1), ArrowRight: () => passo(e.shiftKey ? 10 : 1), Home: () => { tocar(false); irPara(0); }, End: () => { tocar(false); irPara(1); }, '+': () => velocidade(1), '=': () => velocidade(1), '-': () => velocidade(-1), '/': () => { E.aba = 'metricas'; abrirLateral(); $('m-busca').focus(); }, '?': () => alternar('atalhos'),
    a: () => $('adicionar').click(), t: () => abrirEscolha(ativo), y: () => abrirMovimento(ativo), x: abrirComparacao, d: contornos, f: abrirVisao2d, s: () => { if (E.n > 1) vincular(); }, z: () => { const L = Object.keys(VERES); if (!$('ver-modo').disabled) verComo(L[(L.indexOf(E.ver) + 1) % L.length]); }, l: repetir, i: abrirPacotes, m: lateral, b: fundo, h: () => enquadrar('tudo'), 0: () => enquadrar('auto'), w: () => { if (!$('foco-corpo').disabled) enquadrar(E.foco === 'corpo' ? 'tudo' : 'corpo'); }, q: () => { E.nitidez = E.nitidez === 'fixa' ? 'equilibrada' : 'fixa'; lentes(); guardar(); redesenhar(); }, ',': () => vizinha(-1), '.': () => vizinha(1), c: () => alternar('cameras') }[k.length === 1 ? k.toLowerCase() : k] || (c && (() => camada(c[0]))) || (/^[1-8]$/.test(k) && (() => ativar(+k - 1)));
  if (f && catalogo.length) { e.preventDefault(); f(); }
}
function arrasto(el, voltaAoFim) {
  /* Perto de uma marca da régua, vale o quadro dela. */
  let on = false; const vai = e => { const b = el.getBoundingClientRect(), { G, L } = larguras(), x = (e.clientX - b.left - G) / L, m = !voltaAoFim && marcasDaRegua().find(m => Math.abs(m.x - x) * L <= 6); irPara(m ? meioDoQuadro(pronta(atual()), m.quadro) : x); };
  el.addEventListener('pointerdown', e => { const b = el.getBoundingClientRect(); if (e.button || e.clientX - b.left > el.clientWidth || e.clientX - b.left < larguras().G) return; on = true; pairando = relogio.tocando; tocar(false); try { el.setPointerCapture(e.pointerId); } catch { /* ponteiro já solto */ } vai(e); });
  el.addEventListener('pointermove', e => { if (on) vai(e); if (voltaAoFim) dica(e); });
  for (const n of ['pointerup', 'pointercancel']) el.addEventListener(n, () => { if (on) { on = false; if (pairando) tocar(true); } });
  el.addEventListener('pointerleave', () => { $('dica').hidden = true; if (sobre) { sobre = ''; redesenhar(); } });
}
function ligar() {
  ligarPacotes(); ligarComparacao();
  const semVivo = () => { $('ao-vivo').hidden = true; };
  if (DEMO || !window.Vivo || typeof window.Vivo.iniciar !== 'function') semVivo();
  else try { VIVO = window.Vivo.iniciar({ abrir: abrirAoVivo, aoMudar: projetoMudou, lembrado: E.projeto === '' ? null : E.projeto || '', cobrir: cobrirPalco, ...(TELA !== null && { tela: TELA }) }) || null; } catch (x) { console.error(x); semVivo(); }
  $('copiar').onclick = copiarTela; document.addEventListener('copy', e => { if (String(getSelection()) || document.activeElement && document.activeElement.matches && document.activeElement.matches('input, textarea') || !pronta(atual())) return; e.preventDefault(); e.clipboardData.setData('text/plain', textoDaTela()); recado('Copiado: ' + textoDaTela().split('\n')[0]); });
  const vaiQuadro = () => { const q = parseInt($('r-quadro').value, 10); if (Number.isFinite(q)) irQuadro(q); }; $('r-quadro').onkeydown = e => { if (e.key === 'Enter') { vaiQuadro(); $('r-quadro').blur(); } if (e.key === 'Escape') $('r-quadro').blur(); }; $('r-quadro').onfocus = () => $('r-quadro').select(); $('r-quadro').onblur = () => redesenhar();
  $('adicionar').onclick = () => { if (E.n < TETO && catalogo.length) abrirEscolha(-1); }; $('csv').onclick = baixarCsv; $('ver-lateral').onclick = lateral;
  $('t-antes').onclick = () => passo(-1); $('t-depois').onclick = () => passo(1); $('t-tocar').onclick = () => tocar(!relogio.tocando); $('t-repetir').onclick = repetir;
  $('ref').onchange = e => { E.ref = +e.target.value; guardar(); conteudo(); }; $('apoio').onchange = e => { E.apoio = e.target.value; guardar(); redesenhar(); };
  $('m-busca').value = E.filtros.busca; $('m-busca').oninput = e => { E.filtros.busca = e.target.value.trim(); montarMetricas(); guardar(); atualizarLocal(valoresLista); }; $('m-so').onchange = e => { E.filtros.so = e.target.checked; montarMetricas(); guardar(); atualizarLocal(valoresLista); };
  $('m-todas').onclick = () => { E.sel = [...new Set([...(E.sel || []), ...filtradas(uniao()).map(m => m.id)])]; conteudo(); guardar(); }; $('m-nenhuma').onclick = () => { E.sel = []; conteudo(); guardar(); };
  $('m-extras').onclick = () => { visiveis().forEach(buscarExtras); medindo(); };
  const abas = ['metricas', 'fase', 'eventos', 'clipe']; abas.forEach((k, i) => { const vai = j => { E.aba = abas[j]; guardar(); montarAba(); redesenhar(); }; $('aba-' + k).onclick = () => vai(i); $('aba-' + k).onkeydown = e => { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (d) { const j = (i + d + 4) % 4; vai(j); $('aba-' + abas[j]).focus(); } }; });
  for (const k in FERR) $(FERR[k]).onclick = () => alternar(k); for (const k of 'ecpvxa') $(k + '-fechar').onclick = fecharPainel; $('l-fechar').onclick = lateral; $('e-todos').onchange = $('vincular').onclick = vincular; $('btn-rastro').onclick = modoRastro; $('ver-modo').onchange = e => verComo(e.target.value); $('nitidez').onchange = e => { E.nitidez = e.target.value === 'fixa' ? 'fixa' : 'equilibrada'; guardar(); redesenhar(); };
  $('foco-auto').onclick = () => enquadrar('auto'); $('foco-tudo').onclick = () => enquadrar('tudo'); $('foco-corpo').onclick = () => enquadrar('corpo'); $('z-valor').onclick = $('recentralizar').onclick = () => enquadrar(); $('z-menos').onclick = () => aproximar(1 / 1.25); $('z-mais').onclick = () => aproximar(1.25);
  $('palco').addEventListener('wheel', e => { const p = paineis.find(p => p.tela === e.target); if (!p || estreita() && !e.ctrlKey) return; e.preventDefault(); const b = p.tela.getBoundingClientRect(); aproximar(Math.exp(-Math.max(-60, Math.min(60, e.deltaY)) * (e.ctrlKey ? .01 : .004)), p, e.clientX - b.left, e.clientY - b.top); }, { passive: false });
  $('motor-wasm').onchange = e => { E.wasm = e.target.checked; semRapido.clear(); paineis.forEach(soltarModelo); modelos(); guardar(); redesenhar(); }; $('escala-fisica').onchange = e => { E.fisica = e.target.checked; motores(); guardar(); redesenhar(); }; for (const k of ['partes', 'ligacoes', 'trajetoria']) $(COM_BOTAO[k]).onclick = () => camada(k);
  $('e-busca').oninput = $('e-tipos').onchange = () => { X.abertos.clear(); listarSkins(); }; $('c-busca').oninput = mostrarClipes; setas($('e-skins'), $('e-busca')); setas($('e-clipes'), $('c-busca'));
  $('a-lista').replaceChildren(...ATALHOS.flatMap(([k, t]) => [h('dt', null, k), h('dd', null, t)])); $('faixas').addEventListener('scroll', () => { DOCA = null; atualizarLocal(desenharCurvas); }, { passive: true }); arrasto($('tempo')); arrasto($('faixas'), true); addEventListener('keydown', teclas);
  /* O observador só anota. Mudar tamanho dentro dele faz o navegador avisar de novo no mesmo quadro (ResizeObserver loop). */
  const r = new ResizeObserver(() => relogio.remedir()); r.observe($('palco')); r.observe($('doca')); addEventListener('resize', organizar);
  puxar();
  $('m-abre').onclick = () => { E.avancado = !E.avancado; montarMetricas(); guardar(); atualizarLocal(valoresLista); }; $('m-zera').onclick = () => zerarFiltros(false);
  $('vel').onchange = e => { E.vel = +e.target.value; guardar(); }; $('v-antes').onclick = () => vizinha(-1); $('v-depois').onclick = () => vizinha(1);
  addEventListener('pointerdown', e => { for (const p of paineis) if (e.target !== p.tela) largarMira(p); });
  addEventListener('pagehide', gravar);
}
/* O catálogo do jogo leva uns segundos na primeira vez: o projeto não espera por ele. */
let lendoCatalogo = null;
function lerCatalogo() {
  return lendoCatalogo ||= cenas.pedir('/api/catalogo').then(d => {
    const meus = catalogo.filter(s => paineis.some(p => p.id === s.id) || virtuais.has(s.id)); catalogo = []; juntar(d.skins); for (const s of meus) if (!porId(s.id)) catalogo.push(s);
    if (!catalogo.length) throw new Error('O catálogo veio vazio.'); patch = d.patch ? String(d.patch) : ''; avisosCat = lerAvisos(d.avisos); X.lista = false; X.lido = ''; if (paineis.length) rotular(); if (!$('escolha').hidden) listarSkins();
  }).catch(x => { lendoCatalogo = null; throw x; });
}
function semCatalogo(x) { if (!paineis.length) $('palco').replaceChildren(h('div', { class: 'aviso erro' }, icone('i-aviso'), h('p', null, x.message), h('button', { class: 'bt', type: 'button', onclick: comecar }, 'Tentar de novo'))); }
function comecar() {
  const palco = $('palco'), doProjeto = !!(VIVO && VIVO.aberto); palco.style.setProperty('--cols', 1); palco.replaceChildren(h('div', { class: 'aviso' }, h('div', { class: 'andando' }), h('p', { class: 'sub' }, doProjeto ? 'Abrindo o projeto' : 'Abrindo o catálogo')));
  return doProjeto ? null : lerCatalogo().then(montarSalvos, semCatalogo);      // com projeto, quem monta a tela é o Ao vivo, e a lista de skins vem depois dele
}
function montarSalvos() {
  if (paineis.length) return;
  paineis.forEach(soltarModelo); paineis.length = 0;
  X.lista = false; X.lido = ''; $('importar').hidden = !!DEMO; if (DEMO && E.painel === 'pacotes') E.painel = 'escolha';
  /* O pacote já aberto e a skin de origem dele começam lado a lado, na página e no catálogo ao vivo. */
  const minha = catalogo.find(s => s.pacote && !s.indisponivel && porId(s.base)), dupla = minha ? [minha, porId(minha.base)] : [];
  if (DEMO) {
    $('demo').hidden = false; $('demo').textContent = `Esta página tem ${plural(catalogo.length, 'skin', 'skins')} e ${plural(CAMERAS.length, 'câmera', 'câmeras')}. Só aparece o que veio nela.`;
    const L = minha ? dupla : catalogo.filter(s => !s.indisponivel).slice(0, 2);
    for (const s of L) paineis.push(criarPainel(s.id, null));
  }
  else {
    /* Quem já viu este par e montou outra tela recebe a tela dela de volta. */
    const auto = minha && minha.id !== E.pacote && !E.paineis.some(g => porId(g.id)?.pacote); if (auto) { E.n = 2; E.ref = 2; for (const s of dupla) paineis.push(criarPainel(s.id, null)); } if (minha) E.pacote = minha.id;
    if (!auto) for (const g of E.paineis) if (porId(g.id) && !porId(g.id).indisponivel) paineis.push(criarPainel(g.id, g.clipe));
    if (E.paineis.some(g => g.id.startsWith('mod-') && !porId(g.id))) recado('Um pacote da última visita não está aberto. Abra o .fantome de novo.');
  }
  comparar(Math.max(1, DEMO ? paineis.length : E.n)); if (E.painel === 'escolha') abrirEscolha(null, true);
}
ligar(); mostrar(); comecar();
})();
