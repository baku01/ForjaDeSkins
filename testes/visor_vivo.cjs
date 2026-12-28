// node testes/visor_vivo.cjs — DOM, relógio e servidor isolados.
const assert = require('node:assert/strict');
const vm = require('node:vm');
const codigo = require('node:fs').readFileSync(require.resolve('../forja/visor_web/vivo.js'), 'utf8');
const esperar = () => new Promise(resolve => setImmediate(resolve));
let escritas = 0;
const contador = {set(obj, k, v) { escritas++; obj[k] = v; return true; }};
class No {
  constructor() { return new Proxy(this, contador); }
  children = [];
  dataset = new Proxy({}, contador);
  style = {};
  value = '';
  textContent = '';
  classes = new Set();
  classList = {contains: k => this.classes.has(k), toggle: (k,b) => b ? this.classes.add(k) : this.classes.delete(k)};
  setAttribute(k,v) { this[k] = v; }
  append(el) { this.children.push(el); }
  replaceChildren(...itens) { this.children = itens; }
  get options() { return this.children; }
  before(el) { this.painel = el; }
  focus() {}
}
function ambiente(offline, tela, lembrado) {
  const botao = new No(), palco = new No(), urls = [], cenas = [];
  const document = {
    getElementById: k => ({palco, 'ao-vivo': botao, vivo: palco.painel})[k],
    createElement: () => new No(), addEventListener(k,f) { this[k] = f; }
  };
  const estado = {nome:'a', revisao:'1', estado:'pronto', skin:{id:'mod-vivo1-a/0'}, clipe:'Run',
    alterado:'animacao', texturas:[{id:'x+&',nome:'Capa'}, {id:'y',nome:'Corpo'}], efeitos:[{id:'e',nome:'Q'}]};
  const a = {botao, palco, document, urls, cenas, estado, projetos:[{nome:'a'}, {nome:'b'}]};
  a.trocas = []; a.cobertas = []; a.ditos = [];
  a.vista = () => palco.painel.children[1].children[3].hidden ? '3d' : '2d';      // o que a faixa mostra além do palco
  const window = {FORJA_OFFLINE:offline};
  const location = {origin:'http://127.0.0.1:8765'}, history = {replaceState(_, __, url) { a.trocas.push(url); }};
  vm.runInNewContext(codigo, {window, document, location, history, AbortController, URLSearchParams, performance,
    setTimeout(f,ms) { a.intervalo = ms; assert.ok(ms >= 100 && ms <= 2000); assert.ok(!a.timer); return a.timer = f; },
    clearTimeout() { a.timer = null; },
    requestAnimationFrame(f) { return a.raf = f; }, cancelAnimationFrame() { a.raf = null; },
    Image: class extends No { naturalWidth = 32; async decode() { if (this.src.endsWith('bad')) throw Error('PNG inválido'); } },
    FileReader: class { readAsDataURL(b) { this.result = 'data:image/png;base64,' + b.src; this.onload(); } },
    async fetch(url, {signal}) {
      urls.push(url);
      const u = new URL(url, 'http://local');
      if (a.espera) return a.espera(signal);
      if (u.pathname === '/api/vivo' && u.searchParams.has('vez')) {
        assert.equal(u.searchParams.size,2);
        assert.equal(u.searchParams.get('projeto'),'a');
        const vez = Number(u.searchParams.get('vez'));
        return {ok:true, json:async () => a.lote(vez)};
      }
      const dado = u.pathname.endsWith('efeito') ? a.video :
        u.search ? {...estado, nome:u.searchParams.get('projeto')} : {projetos:a.projetos,aviso:'Crie um projeto.'};
      return {ok:true, json:async () => dado, blob:async () => ({type:'image/png',src:a.png || 'ok'})};
    }
  });
  a.vivo = window.Vivo.iniciar({lembrado, aoMudar:(r,m) => a.ditos.push([r,m]), abrir:async (...args) => { if (a.abrir) await a.abrir(...args); if (a.falhaCena) throw Error('Cena inválida'); cenas.push(args); }, cobrir:s => a.cobertas.push(s), ...(tela !== undefined && {tela})});
  a.tick = async () => { const f = a.timer; a.timer = null; f(); await esperar(); };
  return a;
}
(async () => {
  const off = ambiente({});
  assert.ok(off.botao.hidden && !off.palco.painel && !off.urls.length);
  const a = ambiente();
  const {botao, palco, urls, cenas, estado, document} = a;
  const [barra, corpo] = palco.painel.children;
  const [status,projeto,,seguir,fechar] = barra.children;
  const [linha,recurso,nota,tela] = corpo.children;
  const [vista,arquivo,zoom,tocar,grande] = linha.children;
  assert.equal(urls.length,0);
  a.projetos = [];
  botao.onclick(); await esperar();
  assert.match(nota.textContent,/Crie/);
  await semMudanca();
  a.projetos = [{nome:'a'},{nome:'b'}];
  estado.revisao = ''; estado.skin = null;
  await a.tick();
  assert.equal(status.textContent,'Atualizando');
  await semMudanca();
  estado.revisao = '1'; estado.skin = {id:'mod-vivo1-a/0'};
  async function semMudanca() {
    const n = urls.length;
    escritas = 0;
    await a.tick();
    assert.equal(urls.length, n + 1);
    assert.equal(escritas, 0, 'A consulta estável não deve escrever no DOM');
  }
  await a.tick(); await semMudanca();
  assert.deepEqual(cenas,[[estado.skin,'Run']]);
  estado.alterado = 'textura'; estado.revisao = '2';
  await a.tick();
  assert.equal(urls.at(-1),'/api/vivo/textura?projeto=a&revisao=2&id=x%2B%26');
  assert.match(recurso.textContent,/Capa.*anterior/);
  await semMudanca();
  zoom.value = '4'; zoom.onchange();
  assert.equal(tela.children[0].style.width,'128px');
  grande.onclick(); assert.ok(palco.painel.classList.contains('vivo-grande'));
  grande.onclick(); assert.ok(!palco.painel.classList.contains('vivo-grande'));
  arquivo.value = 'y'; arquivo.onchange(); await esperar();
  assert.equal(vista.value,'textura');
  const anterior = tela.children[0];
  estado.alterado = 'efeito'; estado.revisao = '3'; a.png = 'bad';
  await a.tick();
  assert.equal(tela.children[0],anterior);
  assert.match(nota.textContent,/Última/);
  estado.estado = 'erro'; estado.aviso = 'Revisão velha'; a.png = 'ok';
  await a.tick();
  assert.doesNotMatch(nota.textContent,/revisão/i);
  await semMudanca();
  estado.estado = 'pronto'; estado.aviso = ''; a.png = 'ok';
  await a.tick(); assert.ok(urls.filter(u => u.includes('/textura?')).at(-1).endsWith('id=y'));
  a.video = {quadros:['data:image/png;base64,A','data:image/png;base64,B'],fps:1,avisos:['Prévia parcial']};
  vista.value = 'auto'; vista.onchange(); await esperar();
  assert.match(nota.textContent,/parcial/);
  await semMudanca();
  a.raf(performance.now()+1100); assert.ok(tela.children[0].src.endsWith('B'));
  tocar.onclick(); assert.ok(!a.raf);
  const quadro = tela.children[0];
  estado.revisao = '4';
  a.video.quadros[1] = 'https://invalido/';
  await a.tick();
  assert.equal(tela.children[0], quadro);
  assert.match(nota.textContent,/Imagem inválida/);
  a.video.quadros[1] = 'data:image/png;base64,B';
  await a.tick();
  assert.notEqual(tela.children[0], quadro);
  seguir.onclick(); assert.ok(!a.timer);
  seguir.onclick(); await esperar();
  document.hidden = true; document.visibilitychange(); assert.ok(!a.timer);
  document.hidden = false; document.visibilitychange(); await esperar();
  let sinal, soltar;
  a.espera = signal => new Promise(resolve => { sinal = signal; soltar = resolve; });
  await a.tick();
  const n = urls.length;
  projeto.value = 'b'; projeto.onchange();
  assert.ok(sinal.aborted && urls.length === n && !a.timer);
  a.espera = null; estado.alterado = null; estado.clipe = null;
  soltar({ok:true,json:async () => ({...estado,skin:{id:'atrasada'}})});
  await esperar();
  assert.equal(urls.at(-1),'/api/vivo?projeto=b');
  assert.equal(cenas.length,2);
  assert.deepEqual(cenas.at(-1),[estado.skin,null]);
  fechar.onclick();
  assert.ok(!a.raf && !a.timer && palco.painel.hidden);
  await arquivoRemovido();
  await mesmaChave();
  await partes();
  await sozinho();
  await separada();
  await estreiaAutomatica();
  await historico();
  await edicoes();
  console.log('Ao vivo OK · offline, vazio, 3D, PNG, zoom, efeito, pausas, concorrência, remoção, corpo e sombra, nomes, abre sozinho, projeto pedido, foco, edições intermediárias, só fonte e pendências');
})().catch(e => { console.error(e); process.exit(1); });

async function edicoes() {
  for (const [tipo,alvo] of [['textura','y'],['efeito','e']]) {
    const a = ambiente(undefined,'a');
    a.video = {quadros:['data:image/png;base64,A'],fps:12,avisos:[]};
    const evento = (vez, tipo, vista, alvo, clipe) => ({
      id:String(vez), vez, revisao:String(vez), tipo, vista, alvo, clipe, nome:'interno_001.skn'
    });
    Object.assign(a.estado,{inicial:true, mudancas:[evento(1,tipo,tipo,alvo)], mudancas_total:1});
    await esperar();
    const [barra,corpo] = a.palco.painel.children, [status,,,,,foco] = barra.children;
    assert.ok(foco.hidden);
    assert.deepEqual(a.cenas,[[a.estado.skin,null]]);
    const mudar = async (n,estado,m,extra={}) => {
      Object.assign(a.estado,{inicial:false,editando:true,estado,revisao:String(n),skin:{id:'modelo'+n},
        mudancas:[m],clipe:m.clipe || null,pendentes:null,aviso:'',...extra});
      await a.tick();
      assert.ok(a.intervalo < 400);
    };
    await mudar(2,'gravando',evento(2,tipo,tipo,alvo));
    assert.ok(a.urls.at(-1).endsWith('id='+alvo));
    assert.equal(a.vista(),'2d');
    assert.equal(status.textContent,'Atualizando');
    assert.ok(!foco.hidden);
    assert.doesNotMatch(foco.children[1].options.map(o => o.textContent).join(' '),/interno|\.skn|\.py/);
    const imagem = corpo.children[3].children[0];
    Object.assign(a.estado,{estado:'pronto'});
    await a.tick();
    Object.assign(a.estado,{mudancas:[{tipo:'fonte',nome:'script.py',vez:3}],pendentes:{total:1,nomes:['script.py']},
      aviso:'Etapa script.py alterada.'});
    escritas = 0;
    await a.tick();
    assert.equal(escritas,0,'só fonte mantém o foco e a imagem');
    a.falhaCena = true;
    const movimento = n => evento(n,'animacao','modelo',null,'Attack'+n);
    await mudar(4,'erro',movimento(4));
    assert.equal(corpo.children[3].children[0],imagem);
    assert.equal(a.vista(),'2d');
    a.falhaCena = false;
    await a.tick();
    assert.equal(status.textContent,'Erro');
    assert.deepEqual(a.cenas.at(-1),[a.estado.skin,'Attack4']);
    await mudar(5,'pronto',movimento(5),{pendentes:{total:1,nomes:['malha.skn']}});
    assert.equal(status.textContent,'Atualizando');
    assert.deepEqual(a.cenas.at(-1),[a.estado.skin,'Attack5']);
    let liberar;
    a.abrir = skin => skin.id === 'modelo6' && new Promise(resolve => { liberar = resolve; });
    for (const n of [6,7,8]) await mudar(n,'gravando',movimento(n));
    liberar(); await esperar();
    assert.deepEqual(a.cenas.map(c => c[1]),[null,'Attack4','Attack5','Attack6','Attack8']);
    Object.assign(a.estado,{estado:'pronto',editando:false});
    for (let i=0;i<18;i++) await a.tick();
    assert.ok(a.intervalo >= 1000);
    assert.equal(a.cenas.length,5);
    await mudar(9,'pronto',evento(9,'modelo','modelo'),{clipe:'Spell3',alterado:'animacao',mudancas_total:90});
    assert.deepEqual(a.cenas.at(-1),[a.estado.skin,'Spell3'],'clipe afetado fora do recorte');
    const vista = corpo.children[0].children[0];
    vista.value = 'modelo'; vista.onchange(); await esperar();
    await mudar(10,'pronto',movimento(10));
    assert.deepEqual(a.cenas.at(-1),[a.estado.skin,null],'3D fixo preserva a pose do palco');
    a.document.hidden = true; a.document.visibilitychange();
    assert.ok(!a.timer && !a.raf);
  }
}
async function aberto(alterado) {
  const a = ambiente(), {estado} = a;
  const muda = (revisao, dados) => { Object.assign(estado, {revisao, skin:{id:`mod-vivo${revisao}-a/0`}}, dados); return a.tick(); };
  estado.alterado = alterado;
  a.video = {quadros:['data:image/png;base64,A'], fps:1, avisos:[]};
  a.botao.onclick(); await esperar();
  const [barra, corpo] = a.palco.painel.children, [linha,recurso,nota,tela] = corpo.children, [vista,arquivo] = linha.children;
  const estavel = async () => { escritas = 0; await a.tick(); assert.equal(escritas, 0, 'A consulta estável não deve escrever no DOM'); };
  return {a, estado, muda, estavel, status:barra.children[0], seguir:barra.children[3], recurso, nota, tela, vista, arquivo,
    imagem:() => tela.children[0], pedidos:() => a.urls.filter(u => /\/(textura|efeito)\?/.test(u)).length};
}
async function historico() {
  const v = await aberto('modelo'), {a,estado} = v;
  const [barra] = a.palco.painel.children, [, , , , , caixa, disco] = barra.children;
  const [quantidade, seletor, mais] = caixa.children;
  const escolher = async id => { seletor.value = id; seletor.onchange(); await esperar(); };
  const entrada = (id, tipo, vista, alvo, clipe) => ({
    id, tipo, vista, alvo, clipe, vez:2, revisao:'2', nome:'arquivo ' + id, acao:'alterado', aviso:''
  });
  const lote = [
    entrada('t','textura','textura','y'), entrada('e','efeito','efeito','e'),
    entrada('r','animacao','modelo',null,'Run'), entrada('q','animacao','modelo',null,'Spell1'),
    {...entrada('s','fonte',null), aviso:'Aguarda construção'},
    {...entrada('x','textura','textura','sumiu'), vez:1, revisao:'1', acao:'removido'},
    {...entrada('h','modelo','modelo'), vez:1, revisao:'1'},
    entrada('z','textura','textura',null)
  ];
  assert.ok(caixa.hidden && !disco);
  await v.muda('2',{mudancas:lote, mudancas_total:6, alterado:'modelo', pendentes:null});
  assert.equal(seletor.options.length,6);
  assert.equal(quantidade.textContent,'Foco');
  assert.ok(mais.hidden, 'o total da última vez não inclui os dois itens anteriores');
  assert.ok(a.urls.at(-1).endsWith('id=y'), 'usa o alvo da alteração, mesmo fora do topo');
  await v.estavel();
  const n = v.pedidos();
  await escolher('t'); assert.equal(v.pedidos(),n);
  await escolher('e'); assert.match(a.urls.at(-1),/efeito.*id=e/);
  await escolher('r'); await escolher('q');
  assert.deepEqual(a.cenas.slice(-2).map(c => c[1]), ['Run','Spell1']);
  const total = a.cenas.length;
  await escolher('q'); await v.estavel();
  assert.equal(a.cenas.length,total);
  assert.ok(!seletor.options.some(o => o.value === 's'));
  assert.ok(!seletor.options.some(o => o.value === 'x'));
  assert.match(seletor.options.find(o => o.value === 'h').textContent,/Modelo/);
  assert.ok(!seletor.options.some(o => o.value === 'z'));
  assert.equal(a.cenas.length,total); assert.equal(v.pedidos(),n+1);
  await escolher('');
  const antiga = v.imagem();
  estado.mudancas = [lote[4],...lote.slice(0,4)];
  await a.tick(); await v.estavel();
  assert.equal(v.imagem(),antiga); assert.doesNotMatch(v.nota.textContent,/última prévia|Aguarda construção/);
  assert.equal(a.cenas.length,total);
  Object.assign(estado,{estado:'gravando', pendentes:{total:4, nomes:['etapa.py','malha.skn']}});
  await a.tick(); await v.estavel();
  assert.equal(v.status.textContent,'Atualizando'); assert.doesNotMatch(v.nota.textContent,/etapa.py|malha.skn/);
  assert.equal(v.imagem(),antiga);
  estado.estado = 'erro'; estado.aviso = 'Revisão incompleta';
  await a.tick(); assert.match(v.nota.textContent,/última mudança/); await v.estavel();
  Object.assign(estado,{estado:'pronto', pendentes:null, aviso:'', mudancas:lote});
  await a.tick(); await v.estavel();
  assert.ok(!disco && !caixa.hidden);
  assert.equal(v.imagem(),antiga);
  await escolher('q');
  const cheio = Array.from({length:72}, (_,i) => ({...entrada('3-'+i,'animacao','modelo',null,'Attack'+i), vez:3}));
  Object.assign(cheio[71], {tipo:'textura',vista:'textura',alvo:'y',clipe:null});
  Object.assign(estado,{mudancas:cheio.slice(0,60), mudancas_total:72});
  await a.tick(); await v.estavel();
  assert.equal(seletor.value,'q');
  assert.equal(seletor.options.length,62);
  assert.ok(!mais.hidden && mais.textContent === 'Mais');
  assert.ok(seletor.options.some(o => o.value === '3-59'));
  await escolher('3-59');
  assert.match(v.recurso.textContent,/Ataque 59/);
  const lotes = () => a.urls.filter(u => u.includes('&vez='));
  assert.equal(lotes().length,0);
  a.lote = vez => ({vez,total:72,mudancas:cheio});
  const pedidos = v.pedidos();
  mais.onclick(); mais.onclick(); await esperar();
  assert.deepEqual(lotes(),['/api/vivo?projeto=a&vez=3']);
  assert.equal(seletor.value,'3-59'); assert.equal(v.pedidos(),pedidos);
  assert.ok(mais.hidden && seletor.options.length === 73);
  await v.estavel(); await v.estavel();
  assert.equal(lotes().length,1);
  await escolher('3-71');
  assert.equal(v.arquivo.value,'y');
  // O poll seguinte começa com outra gravação e só o prefixo da anterior.
  const nova = {...entrada('4-0','fonte',null),vez:4};
  Object.assign(estado,{mudancas:[nova,...cheio.slice(0,59)],mudancas_total:1});
  await a.tick(); await v.estavel();
  assert.ok(mais.hidden && seletor.value === '3-71');
  assert.equal(seletor.options.length,73);
  assert.equal(lotes().length,1);
  const nAntes = a.urls.length;
  a.document.hidden = true; a.document.visibilitychange();
  assert.ok(!a.timer && !a.raf);
  assert.equal(a.urls.length,nAntes);
  a.document.hidden = false; a.document.visibilitychange(); await esperar();
  assert.equal(a.urls.length,nAntes + 2,'de volta à aba: a lista de projetos e o estado');
  await v.estavel();
  // Uma lista parcial pode também trazer itens antigos: só contam os da vez pedida.
  const curtos = [nova, {...nova,id:'4-1',tipo:'modelo',vista:'modelo'}, {...nova,id:'4-2'}];
  Object.assign(estado,{mudancas:[...curtos.slice(0,2),...cheio.slice(0,58)],mudancas_total:3});
  await a.tick();
  assert.equal(mais.hidden,false);
  a.lote = () => ({vez:3,total:72,mudancas:cheio});
  mais.onclick(); await esperar();
  assert.match(v.nota.textContent,/incompleta ou alterada/);
  assert.ok(!mais.disabled && !mais.hidden);
  await a.tick(); await v.estavel();
  assert.equal(lotes().length,2,'não repete falha sem novo clique');
  v.seguir.onclick();
  a.lote = vez => ({vez,total:3,mudancas:curtos});
  mais.onclick(); await esperar();
  assert.ok(!a.timer && mais.hidden,'expandir em pausa não retoma a consulta');
  assert.equal(lotes().at(-1),'/api/vivo?projeto=a&vez=4');
  assert.ok(seletor.options.some(o => o.value === '3-57'));
  assert.equal(new Set(seletor.options.map(o => o.value)).size,seletor.options.length);
}
async function estreiaAutomatica() {
  const nome = 'zed_simbionte_clean', a = ambiente(undefined,nome);
  a.projetos.push({nome});
  const sombra = {tipo:'animacao', nome:'zed_skin13_dance_leadin_sh.anm', acao:'alterado',
    vista:null, alvo:null, clipe:null, aviso:'Nenhum clipe da skin mostrada toca este arquivo.'};
  const lote = (vez,itens) => itens.map((m,i) => ({...m, id:vez+'-'+i, vez, revisao:String(vez)}));
  const eventos = lote(1,Array.from({length:60}, (_,i) => i === 59 ?
    {...sombra, nome:'run.anm', vista:'modelo', clipe:'Run', aviso:''} : sombra));
  const aviso = nome => nome + ' mudou, mas nenhum clipe do grafo desta skin o toca';
  Object.assign(a.estado,{clipe:null, mudancas:eventos, mudancas_total:391, aviso:aviso(sombra.nome)});
  await esperar();
  const [barra,corpo] = a.palco.painel.children, [linha,,nota] = corpo.children;
  const [,historico,mais] = barra.children[5].children;
  assert.deepEqual(a.cenas,[[a.estado.skin,null]]);
  assert.equal(a.vista(),'3d');
  assert.ok(mais.hidden && barra.children[5].hidden);
  assert.doesNotMatch(nota.textContent,/Mantida|Sem prévia|nenhum clipe|_sh.anm/i);
  assert.ok(!historico.options.some(o => o.value === '1-0'));
  assert.equal(nota.textContent,'');
  assert.equal(corpo.children[1].hidden,false);
  historico.value = ''; historico.onchange(); await esperar();
  assert.equal(a.cenas.length,1);
  const outra = {...sombra,nome:'spinningshuriken_sh.anm'};
  Object.assign(a.estado,{revisao:'2', skin:{id:'mod-vivo2-zed/13'}, mudancas_total:82,
    aviso:'Aviso de textura. ' + aviso(outra.nome),
    mudancas:lote(2,[outra,{tipo:'modelo',vista:'modelo',nome:'corpo.skn'},...eventos.slice(2)])});
  await a.tick();
  assert.deepEqual(a.cenas[1],[a.estado.skin,null], 'preserva o clipe no palco sem escolher ANM de gravação antiga');
  assert.equal(barra.children[0].textContent,'3D');
  assert.equal(nota.textContent,'Aviso de textura');
  assert.match(corpo.children[1].textContent,/Modelo 3D/);
  escritas = 0; await a.tick(); assert.equal(escritas,0); assert.equal(a.cenas.length,2);
  const vista = linha.children[0]; vista.value = 'textura'; vista.onchange(); await esperar();
  await a.tick(); assert.equal(a.vista(),'2d'); assert.equal(a.cenas.length,2);
  Object.assign(a.estado,{revisao:'3',skin:{id:'mod-vivo3-zed/13'},clipe:'Spell1',aviso:'',mudancas_total:2,
    mudancas:lote(3,[{...eventos[59],clipe:'Spell1'},eventos[59]])});
  await a.tick(); assert.equal(a.vista(),'2d');
  vista.value = 'auto'; vista.onchange(); await esperar();
  assert.deepEqual(a.cenas.at(-1),[a.estado.skin,'Spell1'], 'foco indicado pelo grafo');
  historico.value = '3-0'; historico.onchange(); await esperar();
  assert.deepEqual(a.cenas.at(-1),[a.estado.skin,'Spell1']);
  const b = ambiente(undefined,'a');
  Object.assign(b.estado,{clipe:null, mudancas:lote(1,[sombra]), mudancas_total:391});
  await esperar();
  assert.deepEqual(b.cenas,[[b.estado.skin,null]], 'sem clipe indicado, o palco escolhe no grafo da revisão');
  assert.doesNotMatch(b.palco.painel.children[1].children[2].textContent,/Mantida|Sem prévia/);
}
async function arquivoRemovido() {
  for (const [tipo, lista] of [['textura','texturas'], ['efeito','efeitos']]) {
    const v = await aberto(tipo), itens = v.estado[lista];
    assert.ok(v.imagem() && !v.tela.hidden);
    await v.muda('2', {[lista]:[]});
    assert.deepEqual(v.a.cenas.at(-1), [v.estado.skin,'Run'], 'automático: abre a revisão 3D');
    assert.equal(v.status.textContent,'3D'); assert.equal(v.status.dataset.erro,'false');
    assert.ok(v.tela.hidden && !v.imagem() && v.arquivo.hidden, 'nada do arquivo removido continua à vista');
    assert.match(v.nota.textContent,/Mostrando o modelo/); assert.match(v.recurso.textContent,/Corrida/);
    await v.estavel();
    await v.muda('1', {[lista]:itens});
    assert.ok(v.imagem() && !v.tela.hidden, 'refazer traz o arquivo de volta'); assert.equal(v.nota.textContent,'');
    // Vista fixa: diz que falta, sem trocar para o 3D nem manter a imagem antiga.
    v.vista.value = tipo; v.vista.onchange(); await esperar();
    const cenas = v.a.cenas.length;
    await v.muda('2', {[lista]:[]});
    assert.equal(v.status.textContent,'Indisponível'); assert.match(v.nota.textContent,/indisponível/); assert.doesNotMatch(v.nota.textContent,/Última/);
    assert.ok(v.tela.hidden && !v.imagem() && v.recurso.hidden); assert.equal(v.arquivo.options[0].textContent,'Indisponível');
    assert.equal(v.a.cenas.length, cenas);
    await v.estavel();
    await v.muda('1', {[lista]:itens});
    assert.ok(v.imagem() && !v.tela.hidden && !v.recurso.hidden, 'a mesma chave recarrega depois de faltar'); assert.equal(v.status.dataset.erro,'false');
  }
  const v = await aberto('textura');
  v.arquivo.value = 'y'; v.arquivo.onchange(); await esperar();
  await v.muda('2', {texturas:[{id:'x+&',nome:'Capa'}]});
  assert.equal(v.status.textContent,'Indisponível', 'o arquivo fixado não vira outro'); assert.ok(!v.imagem());
}
async function mesmaChave() {
  // Erro no arquivo: a imagem válida fica, e a volta limpa o erro.
  let v = await aberto('textura'), img = v.imagem();
  v.a.png = 'bad'; await v.muda('2');
  assert.equal(v.status.textContent,'Erro'); assert.equal(v.imagem(), img);
  v.a.png = 'ok'; await v.muda('1');
  assert.equal(v.status.textContent,'Textura'); assert.equal(v.status.dataset.erro,'false'); assert.equal(v.nota.textContent,''); assert.equal(v.imagem(), img);
  // Erro na mesma chave, na primeira carga: tenta de novo.
  v = await aberto('textura'); v.a.png = 'bad'; v.vista.value = 'efeito'; v.vista.onchange(); await esperar(); v.vista.value = 'textura'; v.vista.onchange(); await esperar();
  assert.equal(v.status.textContent,'Erro'); v.a.png = 'ok'; await v.a.tick(); assert.equal(v.status.textContent,'Textura'); assert.match(v.imagem().src,/ok$/);
  // Erro no 3D: a revisão boa volta, e a que falhou é tentada de novo.
  v = await aberto('modelo'); v.a.falhaCena = true; await v.muda('2'); assert.equal(v.status.textContent,'Erro');
  v.a.falhaCena = false; await v.a.tick(); assert.deepEqual(v.a.cenas.at(-1), [v.estado.skin,'Run']); assert.equal(v.status.textContent,'3D');
  // Mudança: textura, 3D e a mesma textura.
  v = await aberto('textura'); await v.muda('2', {alterado:'animacao'}); assert.ok(!v.imagem()); await v.muda('1', {alterado:'textura'});
  assert.ok(v.imagem() && !v.tela.hidden); assert.match(v.recurso.textContent,/Capa/);
  // Pausa parada: continua à vista, sem baixar de novo.
  v = await aberto('textura'); img = v.imagem(); let n = v.pedidos();
  v.seguir.onclick(); assert.equal(v.status.textContent,'Pausado'); v.seguir.onclick(); await esperar(); assert.equal(v.imagem(), img); assert.equal(v.pedidos(), n); assert.equal(v.status.textContent,'Textura');
  // Pausa no meio da carga: a resposta cortada não conta, e seguir recarrega.
  Object.assign(v.estado, {revisao:'2'}); let solta; const {a} = v; await a.tick(); n = v.pedidos(); img = v.imagem();
  Object.assign(v.estado, {revisao:'3'}); a.espera = () => new Promise(r => { solta = r; }); await a.tick();
  v.seguir.onclick(); a.espera = null; solta({ok:true, json:async () => ({...v.estado, texturas:[]})}); await esperar();
  assert.equal(v.imagem(), img); assert.equal(v.status.textContent,'Pausado');
  v.seguir.onclick(); await esperar(); assert.equal(v.pedidos(), n + 1); assert.notEqual(v.imagem(), img); assert.equal(v.status.textContent,'Textura');
}

/* Corpo e sombra são skins da mesma revisão: trocar a parte abre a outra, a edição não puxa a sombra de volta, e ninguém procura "Efeito 37". */
async function partes() {
  const a = ambiente(), {estado, cenas} = a, fichas = n => ['zed','zedshadow'].map(c => ({id:`mod-vivo${n}-${c}/13`}));
  const revisao = (n, mais) => { const [corpo,sombra] = fichas(n); Object.assign(estado, {revisao:String(n), skin:corpo, modelos:[{modelo:'principal',skin:corpo},{modelo:'sombra',skin:sombra}], ...mais}); };
  revisao(1, {inicial:true}); a.botao.onclick(); await esperar();
  const [barra,corpo] = a.palco.painel.children, seg = barra.children[2], [linha] = corpo.children, [vista,arquivo] = linha.children;
  assert.deepEqual(seg.children.map(b => b.textContent), ['Corpo','Sombra']); assert.deepEqual(seg.children.map(b => b['aria-pressed']), ['true','false']);
  assert.equal(cenas.at(-1)[0].id, 'mod-vivo1-zed/13'); assert.equal(a.ditos.at(-1)[0].revisao, '1'); assert.equal(a.ditos.at(-1)[1], 'principal');
  seg.children[1].onclick(); await esperar();
  assert.deepEqual(cenas.at(-1), [{id:'mod-vivo1-zedshadow/13'}, null]); assert.deepEqual(seg.children.map(b => b['aria-pressed']), ['false','true']);
  revisao(2, {inicial:false, clipe:'Attack1', alterado:'animacao'}); await a.tick();
  assert.deepEqual(cenas.at(-1), [{id:'mod-vivo2-zedshadow/13'}, null], 'a edição do corpo atualiza a sombra sem trocar o clipe dela');
  escritas = 0; await a.tick(); assert.equal(escritas, 0);
  // Um achado do corpo: volta para ele já no clipe pedido, uma vez só.
  a.vivo.ver('principal','Spell3'); await esperar(); const n = cenas.length;
  assert.deepEqual(cenas.at(-1), [{id:'mod-vivo2-zed/13'}, 'Spell3']); await a.tick(); await a.tick(); assert.equal(cenas.length, n, 'o pedido vale uma vez');
  // Um modelo só não vira escolha.
  revisao(3); estado.modelos.pop(); await a.tick(); assert.ok(seg.hidden);
  // Nome de verdade, em ordem.
  estado.efeitos = [{id:'2',nome:'Zed_Skin13_W_Trail'},{id:'1',nome:'Zed_Skin13_Q_Missile'},{id:'3',nome:'fb6b44f1cd59bada'}]; a.video = {quadros:['data:image/png;base64,A'],fps:12,avisos:[]};
  vista.value = 'efeito'; await a.tick(); vista.onchange(); await esperar(); await esperar();
  assert.deepEqual(arquivo.options.map(o => o.textContent), ['Q Missile','sem nome, fb6b44f1','W Trail']);
}
/* A tela comum abre no projeto da última visita ou, sem ela, no mexido por último. Fechado, não volta sozinho. */
async function sozinho() {
  let a = ambiente(undefined, undefined, ''); await esperar(); assert.ok(!a.palco.painel.hidden); assert.equal(a.urls[1], '/api/vivo?projeto=a'); assert.equal(a.cenas.length, 1); assert.ok(a.vivo.aberto);
  a = ambiente(undefined, undefined, 'b'); await esperar(); assert.equal(a.urls[1], '/api/vivo?projeto=b');
  a.palco.painel.children[0].children[4].onclick(); assert.ok(a.palco.painel.hidden && !a.timer); assert.deepEqual(a.ditos.at(-1), [null,'principal']);
  a = ambiente(undefined, undefined, 'sumiu'); await esperar(); assert.equal(a.urls[1], '/api/vivo?projeto=a', 'o lembrado que não existe mais não prende ninguém');
  a = ambiente(undefined, undefined, null); await esperar(); assert.ok(a.palco.painel.hidden && !a.urls.length);
  a = ambiente(undefined, undefined, null); a.projetos.length = 0; a.botao.onclick(); await esperar(); assert.deepEqual(a.ditos.at(-1), [null,'principal']);
}
async function separada() {
  const abre = async (tela, prepara = () => {}) => { const a = ambiente(undefined, tela); prepara(a); await esperar(); const [barra, corpo] = a.palco.painel.children, [status,projeto,,,fechar] = barra.children, [linha,recurso,nota,quadro] = corpo.children; return {a, status, projeto, fechar, linha, recurso, nota, quadro}; };
  // Abre sozinha, no projeto pedido, sem ser o primeiro da lista.
  let v = await abre('b');
  assert.ok(!v.a.palco.painel.hidden && !v.fechar.hidden && !v.a.botao.hidden, 'é a mesma tela, com os mesmos botões');
  assert.equal(v.a.urls[1],'/api/vivo?projeto=b'); assert.equal(v.a.vista(),'3d'); assert.deepEqual(v.a.cenas.at(-1),[v.a.estado.skin,'Run']); assert.equal(v.a.trocas.length, 0); assert.equal(v.a.document.title,'b · Ao vivo');
  // Textura toma o palco. Desfazer volta ao 3D.
  Object.assign(v.a.estado, {revisao:'2', alterado:'textura'}); await v.a.tick(); assert.equal(v.a.vista(),'2d'); assert.ok(!v.a.palco.painel.classList.contains('vivo-grande') && !v.a.cobertas.includes(true), 'a pintura abre na faixa, e o palco continua à vista e vivo'); const grande = v.linha.children[4]; assert.ok(!grande.hidden); grande.onclick(); assert.equal(v.a.cobertas.at(-1), true, 'ampliada, cobre o palco'); grande.onclick(); assert.equal(v.a.cobertas.at(-1), false); grande.onclick();
  const texturas = v.a.estado.texturas; Object.assign(v.a.estado, {revisao:'1', texturas:[]}); await v.a.tick(); assert.equal(v.a.vista(),'3d'); assert.ok(!v.a.palco.painel.classList.contains('vivo-grande')); assert.equal(v.a.cobertas.at(-1), false, 'e devolve o palco quando a pintura some'); assert.equal(v.status.textContent,'3D');
  // Erro depois de um conteúdo válido não esvazia a tela.
  const n = v.a.cenas.length; Object.assign(v.a.estado, {estado:'erro', aviso:'pele.tex não abre'}); await v.a.tick(); assert.equal(v.a.cenas.length, n); assert.match(v.nota.textContent,/pintura não abre/);
  // Vista fixa sem arquivo: diz que falta, e não mostra outra coisa como se fosse ela.
  Object.assign(v.a.estado, {estado:'pronto', aviso:'', texturas}); await v.a.tick(); const vista = v.linha.children[0]; vista.value = 'textura'; vista.onchange(); await esperar(); assert.equal(v.a.vista(),'2d'); Object.assign(v.a.estado, {revisao:'3', texturas:[]}); await v.a.tick(); assert.equal(v.a.vista(),'3d'); assert.equal(v.status.textContent,'Indisponível');
  // Espaço, acento em outra forma Unicode: acha o certo e corrige o endereço.
  const nome = 'Zé da Névoa'; v = await abre(nome.normalize('NFC'), a => a.projetos.push({nome:nome.normalize('NFD')}));
  assert.equal(new URL(v.a.urls[1],'http://x').searchParams.get('projeto'), nome.normalize('NFD')); assert.equal(v.a.trocas.length, 1);
  // Ausente: diz qual e por quê, não pede nada de outro, não escreve à toa e espera por ele.
  v = await abre('Sumido 1'); assert.equal(v.status.textContent,'Projeto ausente'); assert.equal(v.status.dataset.erro,'true'); assert.match(v.nota.textContent,/“Sumido 1”.*encontrado/); assert.equal(v.projeto.value,'Sumido 1');
  escritas = 0; await v.a.tick(); await v.a.tick(); assert.equal(escritas, 0); assert.ok(v.a.urls.every(u => u === '/api/vivo') && !v.a.cenas.length && v.a.vista() === '3d'); assert.equal(v.a.trocas.length, 0);
  v.a.projetos = [...v.a.projetos, {nome:'Sumido 1'}]; await v.a.tick(); assert.equal(v.a.urls.at(-1),'/api/vivo?projeto=Sumido+1'); assert.equal(v.a.cenas.length, 1);
  // ?vivo= vazio: espera a escolha, e o endereço passa a dizer qual é.
  v = await abre(''); assert.equal(v.status.textContent,'Escolha um projeto'); assert.equal(v.status.dataset.erro,'false'); assert.ok(!v.a.cenas.length && !v.projeto.disabled); assert.equal(v.projeto.options[0].value,'');
  v.projeto.value = 'b'; v.projeto.onchange(); await esperar(); assert.equal(v.a.trocas.at(-1),'http://127.0.0.1:8765/?vivo=b'); assert.equal(v.a.cenas.length, 1); assert.deepEqual(v.projeto.options.map(o => o.value), ['a','b']);
  // Sem projeto nenhum.
  v = await abre('', a => { a.projetos.length = 0; }); assert.equal(v.status.textContent,'Sem projetos'); assert.ok(v.projeto.disabled);
}
