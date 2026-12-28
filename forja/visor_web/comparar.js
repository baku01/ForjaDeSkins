/* Painel lateral. A identidade vem da Map do visor, nunca de um rótulo. */
(() => {
'use strict';
// Rótulos de base.relatorio.TEMAS. Os postos vêm exclusivamente da cena.
const nomes = {
  "s": "duração",
  "vel": "velocidade média das pontas",
  "vel_p95": "velocidade nos momentos rápidos",
  "contraste": "contraste rápido × parado",
  "estalo": "pico contra a média",
  "gestos_por_s": "gestos por segundo",
  "gesto_ms": "duração de um gesto",
  "entra_suave": "momento do pico no gesto",
  "forma_vel": "quão pontudo é o pico",
  "freq_dominante": "frequência dominante",
  "tranco_rms": "tranco (jerk)",
  "snap_rms": "variação do tranco (snap)",
  "liso": "lisura geral (LDLJ)",
  "quebra": "mudança de direção por quadro",
  "c1_rel": "maior degrau de velocidade",
  "emenda_rel": "degrau na emenda do ciclo",
  "arco_corda": "arco (caminho ÷ distância)",
  "curvatura": "curvatura do caminho",
  "juntos": "pontas se movem juntas",
  "sobreposicao": "atraso entre as partes",
  "torce": "torção bacia × peito",
  "contra": "bacia e peito em sentido oposto",
  "assimetria": "assimetria da pose",
  "tronco_varre": "quanto o tronco varre",
  "quadril_gira": "giro da bacia",
  "peito_gira": "giro do peito",
  "abertura": "tamanho da silhueta",
  "abertura_varia": "mudança da silhueta",
  "cabeca_estavel": "cabeça × peito (giro)",
  "joelho_varia": "amplitude do joelho",
  "cm_sobe": "sobe e desce do centro de massa",
  "cm_fora_apoio": "centro de massa fora do apoio",
  "cadencia": "passos por segundo",
  "passada": "comprimento da passada",
  "apoio": "tempo de pé no chão",
  "voo": "tempo no ar",
  "pe_desliza": "pé que escorrega",
  "esteira": "velocidade da corrida",
  "pe_altura": "altura do pé",
  "quadril_sobe": "sobe e desce da bacia",
  "antecipa": "tamanho da preparação",
  "antecipa_ms": "tempo de recuo",
  "golpe_ms": "duração do golpe",
  "bate_ms": "hora da batida",
  "golpe_vel": "velocidade do golpe",
  "passa": "quanto passa do ponto",
  "segura_ms": "parada antes do golpe",
  "segura_depois_ms": "parada depois do golpe",
  "assenta_ms": "tempo até assentar",
  "strain_max": "maior esticada",
  "strain_min": "maior achatada",
  "strain_tempo": "tempo deformado",
  "strain_recupera_ms": "tempo de recuperação",
  "tronco_volume": "volume do tronco esticado",
  "volume_varia": "mudança de escala dos ossos"
};
const fin = Number.isFinite, tam = 32;
let A='#c8aa6e', B='#0ac8b9', linhaGrafico='#25374a', ponteiro='#f0e6d2';
const normal = s => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
const formato = new Intl.NumberFormat('pt-BR', {maximumSignificantDigits: 5});
const exato = x => fin(x) ? String(x).replace('.',',') : '—';
function num(x) {
  if (!fin(x)) return '—';
  if (x!==0 && (Math.abs(x)<.001 || Math.abs(x)>=1e6))
    return x.toExponential(2).replace('.',',').replace('e+','e');
  return formato.format(x);
}
const delta = x => (x > 0 ? '+' : '') + num(x);
const base = m => /^base:medidas:[^:]+$/.test(m?.bruto || m?.id);
const posto = m => base(m) && m.tema && m.categoria && fin(m.posto) && m.posto >= 0 && m.posto <= 100 ? m.posto : null;
const presente = m => !!m && (fin(m.n) ? m.n > 0 : m.valores.some(fin));
const tela = m => /^cv:/.test(m?.bruto || m?.id) || m?.grupo==='Visão 2D';
const leitura2D='O OpenCV mede a projeção em tela com a pintura original da cena. Trocar o modo de renderização não refaz a análise. Câmera e oclusões afetam a leitura, que não comprova deformação da malha.';
const fluxo = m => /^cv:fluxo:/.test(m?.bruto || m?.id);
function intervalo(c,q) {
  const i=c.quadros?.indexOf(q);
  if (!(i>0)) return i===0?'Sem imagem anterior':'Sem imagem neste quadro';
  const ant=c.quadros[i-1];
  return 'q'+ant+' → q'+q+' · '+num((q-ant)*1000/c.fps)+' ms';
}
// A classificação vem do produtor. Uma curva sem variação continua sendo uma curva.
function escalar(m) {
  return !!m && (/^(arco|maximo|resumo:.+|base:.+|peca:\d+:resumo:.+)$/.test(m.bruto || m.id) ||
    ['Clipe inteiro','Resumo do clipe','Resumo por peça','Proporções do corpo'].includes(m.grupo));
}
function definicao(m) {
  const k=m.bruto || m.id;
  const dorso={
    'dorso:bacia':'Inclinação da bacia a partir do repouso. Positivo aponta para a frente.',
    'dorso:peito':'Inclinação do peito a partir do repouso. Positivo aponta para a frente.',
    'dorso:arco':'Inclinação do peito menos a da bacia. Positivo indica curva para a frente.',
    'dorso:lado':'Inclinação lateral do peito. Positivo indica a esquerda do personagem.',
    'dorso:torce':'Giro do peito em relação à bacia.',
    'dorso:comprimento':'Comprimento da coluna em relação ao repouso (100%).',
    agora:'Velocidade angular do tronco de perfil. Positivo indica aumento da inclinação para a frente.'
  };
  if (Object.hasOwn(dorso,k)) return dorso[k];
  if (/^apoio_(esquerdo|direito)$/.test(k)) return 'Apoio estimado pelo tornozelo. 1 indica apoio detectado e 0 indica ausência de detecção.';
  const osso=/^osso:\d+:(pos|t|r|s|vel|giro)(?::[xyzw])?$/.exec(k);
  if (osso) return {
    pos:'Posição do osso no espaço do modelo. +X aponta à esquerda do personagem, −Y à frente e +Z para cima.',
    t:'Componente da translação local gravada na animação.',
    r:'Componente do quatérnio local. Isolada, não representa um ângulo em graus.',
    s:'Fator de escala local no eixo indicado.',
    vel:'Distância percorrida pelo osso desde o quadro anterior dividida pelo tempo entre quadros.',
    giro:'Módulo da velocidade angular local desde o quadro anterior.'
  }[osso[1]];
  const coluna=k.replace(/^(base:medidas:|resumo:)/,'');
  return m.descricao || (coluna!==k && Object.hasOwn(nomes,coluna) && nomes[coluna]) || 'A fonte não forneceu uma definição para esta medida.';
}
const binaria=m=>m.unidade==='sim ou não' || m.unidade==='0/1';
function comUnidade(v,m,formatar=num) {
  if (!fin(v)) return 'sem leitura';
  if (binaria(m)) return formatar(v);
  return formatar(v)+(m.unidade?' '+m.unidade:'');
}
function instante(c,q) {
  return 'q'+q+(c?.fps>0?' ('+num(q*1000/c.fps)+' ms)':'');
}
function evolucao(m,q) {
  if (!m) return 'Métrica ausente';
  const v=m.valores[q], ant=m.valores[q-1];
  if (escalar(m)) return comUnidade(v,m);
  const agora='q'+q+' '+comUnidade(v,m);
  if (q===0) return agora+' · início';
  const par='q'+(q-1)+' '+comUnidade(ant,m)+' → '+agora;
  if (!fin(ant) || !fin(v)) return par+' · variação indisponível';
  return par+(v===ant?' · estável':binaria(m)?' · mudou de estado':' · '+comUnidade(v-ant,m,delta));
}
function maximo(m,c) {
  if (!m || escalar(m) || binaria(m)) return '';
  let q=-1, varia=false;
  m.valores.forEach((v,i)=>{
    if (!fin(v)) return;
    if (q>=0 && m.valores[q]!==v) varia=true;
    if (q<0 || v>m.valores[q]) q=i;
  });
  return varia?comUnidade(m.valores[q],m)+' em '+instante(c,q):'';
}
function sentido(l) {
  if (l.erro) return 'Sem comparação · '+l.erro;
  const a=l.a.valores[s.quadroAtivo], b=l.b.valores[s.quadroReferencia];
  if (!fin(a) || !fin(b)) return 'Δ indisponível neste instante. Falta uma leitura do par.';
  if (a===b) return 'A e B têm o mesmo valor'+(escalar(l.a)?'.':' neste instante.');
  if (binaria(l.a)) return 'Estados diferentes · A = '+num(a)+' e B = '+num(b)+'.';
  return 'A está '+comUnidade(Math.abs(a-b),l.a)+(a>b?' acima':' abaixo')+' de B.';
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
function amostras(m,c) {
  if (!tela(m) || !Array.isArray(c?.quadros)) return m;
  // O player mantém a última imagem, mas esse quadro não é outra medição.
  const valores=Array(c.total).fill(null);
  let n=0;
  const inicio=fluxo(m)?1:0;
  for (let i=inicio; i<c.quadros.length; i++) {
    const q=c.quadros[i];
    if (!Number.isInteger(q) || q<0 || q>=c.total || !fin(m.valores[q]) || valores[q]!==null) continue;
    valores[q]=m.valores[q]; n++;
  }
  return {...m,valores,n};
}
function motivo(a,b,s) {
  if (!a || !b) return a ? 'Só no ativo' : 'Só na referência';
  if (!presente(a) || !presente(b)) return 'Sem amostras válidas';
  if (!a.unidade || a.unidade !== b.unidade || /não registrada/.test(a.unidade)) return 'Unidades incompatíveis ou ausentes';
  if (escalar(a)!==escalar(b)) return 'Resumo e curva não são equivalentes';
  if (!a.origem || !b.origem) return 'Origem desconhecida';
  if (temMetodo(a) && temMetodo(b) && a.metodo!==b.metodo) return 'Métodos diferentes';
  if (tela(a) || tela(b)) {
    if (!tela(a) || !tela(b)) return 'Medidas diferentes';
    const vista=s.ativo?.vista, px=resolucao(s.ativo);
    if (typeof vista!=='string' || !vista.trim() || /^(desconhecid[ao]|unknown)$/i.test(vista) || vista!==s.referencia?.vista) return 'Vistas diferentes ou desconhecidas';
    if (!px || px!==resolucao(s.referencia)) return 'Resoluções diferentes ou desconhecidas';
  }
  if (a.grupo !== b.grupo || a.lado !== b.lado || a.regiao !== b.regiao || a.osso !== b.osso) return 'Alvos diferentes';
  if ((a.categoria || b.categoria) && a.categoria !== b.categoria) return 'Categorias diferentes ou ausentes';
  const repouso = m => m.grupo === 'Proporções do corpo' && /^(proporcoes:|base:corpos:)/.test(m.bruto || m.id);
  if (!repouso(a) || !repouso(b)) {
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
function relogio(s) {
  const a = s.ativo, b = s.referencia;
  if (!a || !b) return [];
  const passo = s.modo === 'ms' ? b.fps / a.fps : b.total / a.total;
  // A régua pausada usa o instante inicial do quadro do ativo.
  return Array.from({length:a.total}, (_,q) => Math.floor(q*passo + 1e-6) % b.total);
}
function linha(id,s,qs) {
  const a = amostras(s.ativo?.metricas.get(id),s.ativo), b = amostras(s.referencia?.metricas.get(id),s.referencia), m = a || b;
  const chave = m.bruto || id, item = chave.replace(/^(base:medidas:|resumo:)/,'');
  const tema = base(m) ? a?.tema || b?.tema || '' : '';
  const titulo = (/^(base:medidas:|resumo:)/.test(chave) && Object.hasOwn(nomes,item) && nomes[item]) || m.nome || chave;
  const nome = titulo.replace(/_/g,' ').replace(/^./u, c => c.toUpperCase());
  const cv=tela(m), grupo = cv ? 'Visão 2D' : m.grupo || 'Sem grupo';
  let erro = motivo(a,b,s), pico = -1, q = -1, escala = 0, n = 0, fixo = true;
  if (!erro) {
    const x = a.valores, y = b.valores;
    for (let i=0; i<qs.length; i++) {
      const u = x[i], v = y[qs[i]];
      if (!fin(u) || !fin(v)) continue;
      const d = Math.abs(u-v);
      if (d > pico) { pico = d; q = i; }
      if (u !== x[0] || v !== y[qs[0]]) fixo = false;
      escala = Math.max(escala, Math.abs(u), Math.abs(v)); n++;
    }
    if (!n) erro = 'Sem amostras em comum';
  }
  const pa = posto(a), pb = posto(b);
  const dp = !erro && fin(pa) && fin(pb) && a.tema === b.tema && a.categoria === b.categoria ? pa-pb : null;
  const busca = normal([nome,grupo,tema,cv?'OpenCV tela projeção':'',...[a,b].flatMap(x => x ? [x.nome,x.bruto || x.id,x.lado,x.regiao,x.osso,x.origem,x.metodo,x.unidade] : [])].join(' '));
  return {id,a,b,nome,grupo,cv,tema,pa,pb,dp,erro,pico,q,n,fixo:fixo && n===qs.length,busca,ordem:erro ? -1 : escala ? pico/escala : 0};
}
function distancia(lista) {
  let total=0, usados=0, soma=0;
  for (const l of lista) {
    if (fin(l.pb)) total++;
    if (fin(l.dp)) { usados++; soma+=Math.abs(l.dp); }
  }
  return {total,usados,media:usados*10 > total*7 ? soma/usados : null};
}
let api, painel, timer, versao=0, assinatura, s, qs, linhas=[], grupo='', pagina=0;
let aberto=false, carregando=false, movimentos=[], atraso, continuacao;
const ui={};
function el(tag,classe,texto) {
  const x=document.createElement(tag);
  if (classe) x.className=classe;
  if (texto != null) x.textContent=texto;
  return x;
}
function botao(texto,acao,classe='') {
  const b=el('button',classe,texto); b.type='button'; b.onclick=acao; return b;
}
function seletor(nome,opcoes) {
  const c=el('select'); c.setAttribute('aria-label',nome);
  for (const [valor,titulo] of opcoes) { const o=el('option','',titulo); o.value=valor; c.append(o); }
  c.onchange=()=>listar(0); return c;
}
function fechar() {
  aberto=false;
  clearInterval(timer); clearTimeout(continuacao); clearTimeout(atraso); versao++;
  if (atraso) { assinatura=null; pagina=0; atraso=null; }
  if (carregando) assinatura=null;
  carregando=false;
}
function sair() {
  fechar();
  document.dispatchEvent(new CustomEvent('fechar-comparacao'));
}
function criar(aside) {
  painel=el('section','cp'); painel.setAttribute('aria-labelledby','cp-titulo');
  const topo=el('header'), titulo=el('h2','','Comparar'); titulo.id='cp-titulo';
  ui.tempo=el('span','cp-tempo');
  topo.append(titulo,ui.tempo,botao('Fechar ×',sair));
  const faixa=el('div','cp-faixa');
  ui.a=el('div','cp-a'); ui.b=el('div','cp-b');
  ui.dist=botao('',()=>{ limpar(); ui.filtro.value='postos'; ui.ordem.value='posto'; listar(0); },'cp-dist');
  faixa.append(ui.a,ui.b,ui.dist);
  const filtros=el('div','cp-filtros');
  const familias=el('details','cp-familias');
  ui.familia=el('summary'); familias.append(ui.familia);
  ui.nav=el('nav'); ui.nav.setAttribute('aria-label','Famílias de métricas');
  ui.busca=el('input'); ui.busca.type='search'; ui.busca.placeholder='Buscar métrica ou osso';
  ui.busca.title='Buscar por métrica, osso, lado ou fonte';
  ui.busca.setAttribute('aria-label',ui.busca.title);
  ui.busca.oninput=()=>{
    clearTimeout(atraso);
    atraso=setTimeout(()=>{ atraso=null; listar(0); },100);
  };
  ui.filtro=seletor('Disponibilidade',[['','Todas as métricas'],['cv','Visão 2D · OpenCV'],['postos','Base · Parecidos'],['par','Comparáveis'],['dif','Com diferença'],['igual','Sem diferença'],['a','Só ativo'],['b','Só referência'],['inc','Incompatíveis'],['falha','Com lacunas']]);
  ui.filtro.onchange=()=>{grupo=''; listar(0);};
  ui.ordem=seletor('Ordenação',[['dif','Maior diferença'],['posto','Maior Δ de posto'],['nome','Nome A–Z'],['grupo','Família']]);
  filtros.append(ui.busca,ui.filtro,ui.ordem,botao('Limpar',()=>{limpar(); listar(0);}));
  ui.lista=el('div','cp-lista'); ui.lista.tabIndex=0;
  ui.metodo=el('details','cp-metodo');
  familias.append(ui.nav); ui.familias=familias;
  const opcoes=el('div','cp-opcoes');
  opcoes.append(familias,ui.metodo);
  const colunas=el('div','cp-colunas');
  colunas.append(el('span','','Métrica'),el('span','cp-a','Ativo'),el('span','cp-b','Referência'),el('span','','Δ atual'));
  colunas.title='Δ = ativo menos referência no quadro atual';
  const pe=el('footer');
  ui.conta=el('span'); ui.conta.setAttribute('aria-live','polite');
  ui.ant=botao('‹ Anterior',()=>listar(pagina-1)); ui.prox=botao('Próxima ›',()=>listar(pagina+1));
  ui.pag=el('input'); ui.pag.type='number'; ui.pag.min=1; ui.pag.setAttribute('aria-label','Página');
  ui.pag.onchange=()=>listar(Number(ui.pag.value)-1); ui.de=el('span');
  pe.append(ui.conta,ui.ant,ui.pag,ui.de,ui.prox);
  painel.append(topo,faixa,filtros,opcoes,colunas,ui.lista,pe);
  aside.append(painel);
  if (typeof getComputedStyle==='function') {
    const css=getComputedStyle(painel);
    const cor=(k,padrao)=>css.getPropertyValue(k).trim() || padrao;
    A=cor('--ambar',A); B=cor('--ciano',B);
    linhaGrafico=cor('--linha',linhaGrafico); ponteiro=cor('--txt',ponteiro);
  }
}
function limpar() {
  clearTimeout(atraso); atraso=null;
  grupo=''; ui.busca.value=''; ui.filtro.value=''; ui.ordem.value='dif'; pagina=0;
}
function legenda(x,rotulo,c,acao,q,nome) {
  const contador=el('b','',c?'q'+q:'');
  const linha=el('small','',nome+' · '+(acao || 'ação desconhecida'));
  x.title=[rotulo,acao,c && c.total+' quadros · '+num(c.fps)+' Hz'].filter(Boolean).join(' · ');
  x.replaceChildren(linha,contador,el('strong','',rotulo || 'Sem cena'));
  return contador;
}
function sincronizar(v) {
  if (!s || (s.quadroAtivo===v.quadroAtivo && s.quadroReferencia===v.quadroReferencia)) return;
  s.quadroAtivo=v.quadroAtivo; s.quadroReferencia=v.quadroReferencia;
  ui.qa.textContent=s.ativo?'q'+s.quadroAtivo:'';
  ui.qb.textContent=s.referencia?'q'+s.quadroReferencia:'';
  for (const mover of movimentos) mover();
}
function atualizar() {
  if (!aberto) return;
  const v=api.ler(); if (!v) return;
  const marca=[v.modo,v.acaoAtiva,v.acaoReferencia,v.rotuloAtivo,v.rotuloReferencia,
    ...[v.ativo,v.referencia].flatMap(c=>[c?.metricas,c?.metricas?.size,c?.extras,c?.avisos?.length,c?.vista,c?.quadros,c?.fps,c?.total,c?.imagens,c?.px])];
  if (assinatura && marca.every((x,i)=>x===assinatura[i])) {
    if (!carregando) sincronizar(v);
    return;
  }
  assinatura=marca; carregando=true;
  const geracao=++versao, mapa=relogio(v), ids=[...new Set([...(v.ativo?.metricas.keys() || []),...(v.referencia?.metricas.keys() || [])])];
  const lote=[]; let i=0;
  ui.tempo.textContent='Organizando '+ids.length+' métricas…';
  function parte() {
    if (versao!==geracao || !aberto) return;
    const t=performance.now();
    while (i<ids.length) {
      lote.push(linha(ids[i++],v,mapa));
      if (i%64===0 && performance.now()-t>9) { continuacao=setTimeout(parte,0); return; }
    }
    s={...v}; qs=mapa; linhas=lote; carregando=false;
    ui.qa=legenda(ui.a,s.rotuloAtivo,s.ativo,s.acaoAtiva,s.quadroAtivo,'Ativo');
    ui.qb=legenda(ui.b,s.rotuloReferencia,s.referencia,s.acaoReferencia,s.quadroReferencia,'Referência');
    const d=distancia(linhas), pendente=[s.ativo,s.referencia].some(c=>c?.extras==='buscando');
    ui.dist.title='Base · Parecidos · Distância média dos postos e cobertura da referência';
    ui.dist.replaceChildren(el('small','','Base · Parecidos'),el('strong','',pendente?'Carregando…':fin(d.media)?num(d.media)+' postos':'Cobertura insuficiente'),
      el('span','',d.usados+'/'+d.total+'  ›'));
    ui.tempo.textContent=(s.modo==='ms'?'ms':'Fase')+'  ·  '+linhas.length+' métricas'+(pendente?'  ·  Lendo…':'');
    const avisos=[...new Set([...(s.ativo?.avisos || []),...(s.referencia?.avisos || [])])];
    ui.metodo.replaceChildren(el('summary','','Guia · '+avisos.length+(avisos.length===1?' aviso':' avisos')),
      el('p','','Δ = ativo menos referência. Abra o nome para ver a origem, a unidade e as lacunas. Curva abre o sinal no visor. Pico leva ao maior desvio.'),
      el('p','','Valores nos cursores atuais. Curvas e picos usam o centro de cada quadro da primeira passagem do ativo. Em fase, usamos (q + 0,5) ÷ total. Em ms, a referência repete se acabar antes. Sem interpolar lacunas. A marca coral indica o maior desvio.'),
      el('p','','Maior diferença ordena pelo pico de |Δ| dividido pelo maior módulo dos dois sinais nos pares válidos. Zero se ambos forem sempre zero. Compare apenas eixos equivalentes. Sem par compatível, gráficos separados têm escalas próprias.'),
      el('p','',leitura2D+' Exigimos a mesma vista e resolução. Quadros sem imagem não herdam a leitura anterior.'),
      el('p','','Base · Parecidos usa a média de |Δ de posto| na mesma categoria, com mais de 70% dos postos disponíveis da referência. Menor distância indica maior proximidade. Sem nota global. Resumos locais ficam fora. A segunda barra mostra o percentil de 0 a 100.'),
      ...[s.ativo,s.referencia].map((c,i)=>el('p','',(i?'Referência · ':'Ativo · ')+(c?.fonte || 'Fonte da cena não informada'))),
      ...avisos.map(a=>el('p','',a)));
    listar(pagina,true);
  }
  parte();
}

function grafico(x,y,cursor,pico,percentil=false) {
  const c=el('canvas','cp-graf'); c.width=560; c.height=92;
  const ctx=c.getContext?.('2d'); if (!ctx) return c;
  const n=Math.max(x.length,y.length);
  let min=Infinity,max=-Infinity,barras=true;
  for (const v of [x,y]) for (const z of v) {
    if (!fin(z)) { barras=false; continue; }
    if (z!==v[0]) barras=false;
    min=Math.min(min,z); max=Math.max(max,z);
  }
  if (!fin(min)) return el('span','cp-nota','Sem valores');
  if (barras) {
    const lo=Math.min(0,min), hi=percentil?100:Math.max(0,max);
    const pos=z=>6+548*(z-lo)/(hi-lo || 1);
    for (const [v,cor,h] of [[x,A,14],[y,B,55]]) if (fin(v[0])) {
      ctx.fillStyle=linhaGrafico; ctx.fillRect(6,h,548,20);
      ctx.fillStyle=cor; ctx.fillRect(pos(0),h,pos(v[0])-pos(0),20);
      ctx.fillRect(pos(v[0])-2,h-3,4,26);
    }
  } else {
    const px=i=>5+548*i/Math.max(1,n-1);
    const py=z=>max===min?46:83-74*(z-min)/(max-min);
    ctx.fillStyle=linhaGrafico; ctx.fillRect(0,45,560,2);
    for (const [v,cor] of [[y,B],[x,A]]) {
      ctx.strokeStyle=cor; ctx.lineWidth=3; ctx.beginPath();
      ctx.fillStyle=cor;
      ctx.setLineDash(cor===B?[10,5]:[]);
      for (let i=0;i<v.length;i++) if (fin(v[i])) {
        if (!fin(v[i-1]) && !fin(v[i+1])) {
          ctx.fillRect(px(i)-3,py(v[i])-3,6,6);
          continue;
        }
        if (!fin(v[i-1])) ctx.moveTo(px(i)-2,py(v[i]));
        ctx.lineTo(px(i),py(v[i]));
      }
      ctx.stroke();
    }
    if (pico>=0) {
      ctx.fillStyle='#ff9978'; ctx.fillRect(px(pico)-3,Math.min(py(x[pico]),py(y[pico]))-4,6,Math.abs(py(x[pico])-py(y[pico]))+8);
    }
    // Guarda só a faixa sob o cursor. O traçado do clipe não muda a cada quadro.
    const faixa=el('canvas'); faixa.width=6; faixa.height=c.height;
    const fundo=faixa.getContext('2d');
    let antes=-1;
    function mover() {
      const q=cursor(), novo=q>=0 && q<n?Math.round(px(q)-faixa.width/2):-1;
      if (antes===novo) return;
      if (antes>=0) ctx.drawImage(faixa,antes,0);
      if (novo>=0) {
        fundo.clearRect(0,0,faixa.width,c.height);
        fundo.drawImage(c,novo,0,faixa.width,c.height,0,0,faixa.width,c.height);
        ctx.fillStyle=ponteiro; ctx.fillRect(novo,0,faixa.width,c.height);
      }
      antes=novo;
    }
    mover(); movimentos.push(mover);
  }
  return c;
}
function ficha(l) {
  const {a,b,id,erro}=l, x=a?.valores || [], y=b?.valores || [];
  const m=a||b;
  function escolher() { sair(); api.escolher(id); }
  const div=el('div','cp-linha'), item=el('details');
  div.dataset.metrica=id;
  const nome=el('summary','',l.nome);
  const unidadeComum=(!a || !b || a.unidade===b.unidade) && m.unidade;
  const contexto=[m.lado,m.osso].filter(t=>t && t!=='centro' && !normal(l.nome).includes(normal(t)));
  const familia=l.tema || l.grupo;
  const tipo=/^base:/.test(m.bruto || id)?'Base':/^resumo:/.test(m.bruto || id)?'Resumo':'';
  const rotulo=[tipo,...contexto,unidadeComum].filter(Boolean).join(' · ');
  if (rotulo) nome.append(el('small','',rotulo));
  nome.title=[familia,m.regiao,'Entender a medida e a diferença'].filter(Boolean).join(' · ');
  item.append(nome);
  const resumo=escalar(m), bloco=el('div','cp-leitura');
  const natureza=l.cv?'Projeção 2D':!resumo?'Curva por quadro':
    m.grupo==='Proporções do corpo'?'Modelo em repouso':/^vfx:/.test(m.bruto || id)?'Valor do efeito':'Resumo do clipe';
  const titulo=el('p'), conceito=definicao(m);
  titulo.append(el('b','',natureza+' · '),el('span','',conceito));
  bloco.append(titulo);
  if (l.cv) bloco.append(el('p','cp-cv-texto',leitura2D));
  if (resumo) bloco.append(el('p','','Valor único, sem variação por quadro ou pico temporal próprio.'));
  if (binaria(m) && !/^apoio_/.test(m.bruto || id)) bloco.append(el('p','','1 indica sim e 0 indica não. Uma lacuna significa que falta a leitura.'));
  const ativo=el('p','cp-a'), ref=el('p','cp-b'), diferenca=el('p','cp-sentido');
  bloco.append(ativo,ref,diferenca);
  const fonte=el('details','cp-fonte'), precisao=el('p'), picos=[];
  fonte.append(el('summary','','Fontes e valores sem arredondamento'),precisao);
  for (const [z,t,c] of [[a,'A',s.ativo],[b,'B',s.referencia]]) if (z) {
    const pico=maximo(z,c);
    if (pico) picos.push(t+' '+pico);
    fonte.append(el('p','',[t,z.bruto || z.id,z.grupo,z.regiao,z.lado,z.osso,z.origem || 'Origem ausente',z.categoria,z.metodo!==z.origem && z.metodo].filter(Boolean).join(' · ')));
    if (z.descricao && z.descricao!==conceito) fonte.append(el('p','',z.descricao));
    if (l.cv) fonte.append(el('p','',camera(c)+' · '+(z.n ?? z.valores.filter(fin).length)+' de '+c.total+' quadros medidos'));
  }
  if (picos.length) bloco.append(el('p','','Máximos observados · '+picos.join(' · ')));
  const salto=!erro && !resumo && l.pico>0 && !l.fixo && !!api.ir;
  if (!erro && !resumo) {
    const pico=l.pico===0?'Sem diferença nos pares medidos.':l.fixo?'Diferença constante nos pares medidos.':
      'Maior diferença observada (primeira ocorrência) · '+comUnidade(l.pico,m)+' em A '+instante(s.ativo,l.q)+' e B '+instante(s.referencia,qs[l.q])+'.';
    bloco.append(el('p','',pico+' '+l.n+'/'+qs.length+' pares válidos.'));
    if (fluxo(m) && l.pico>0) bloco.append(el('p','','Intervalos no pico · A '+intervalo(s.ativo,l.q)+' · B '+intervalo(s.referencia,qs[l.q])));
  }
  if (a && api.escolher) bloco.append(el('p','cp-ajuda',(salto?'Use Pico para ir à maior diferença. ':'')+'Use Curva para acompanhar a métrica no visor.'));
  bloco.append(fonte); item.append(bloco);
  function lerQuadro() {
    if (!item.open) return;
    const qa=s.quadroAtivo, qb=s.quadroReferencia;
    ativo.textContent='A · Ativo · '+evolucao(a,qa)+(fluxo(a)?' · '+intervalo(s.ativo,qa):'');
    ref.textContent='B · Referência · '+evolucao(b,qb)+(fluxo(b)?' · '+intervalo(s.referencia,qb):'');
    diferenca.textContent=sentido(l);
    if (fonte.open) precisao.textContent=[a && 'A '+comUnidade(x[qa],a,exato),b && 'B '+comUnidade(y[qb],b,exato),
      !erro && fin(x[qa]) && fin(y[qb]) && 'Δ '+comUnidade(x[qa]-y[qb],a,exato)].filter(Boolean).join(' · ');
  }
  item.ontoggle=fonte.ontoggle=lerQuadro;
  movimentos.push(lerQuadro);
  const curvas=botao('',escolher,'cp-curvas');
  curvas.disabled=!a || !api.escolher;
  curvas.setAttribute('aria-label','Mostrar curva de '+l.nome);
  if (!erro) {
    curvas.append(grafico(x,qs.map(q=>y[q]),()=>s.quadroAtivo,l.pico>0?l.q:-1));
    curvas.title=l.fixo?'Diferença de '+comUnidade(l.pico,m):'Pico |Δ| '+num(l.pico)+' '+m.unidade+' · ativo q'+l.q+' · referência q'+qs[l.q];
  } else {
    if (a) curvas.append(grafico(x,[],()=>s.quadroAtivo,-1));
    if (b) curvas.append(grafico([],y,()=>s.quadroReferencia,-1));
  }
  const valor=(z,cor,p,rotulo)=>{
    const d=botao('',escolher,cor), numero=el('strong'), unidade=el('small');
    d.disabled=!a || !api.escolher;
    d.title=rotulo+' · '+l.nome+(a?' · Mostrar curva':'');
    d.append(el('small','cp-rotulo',rotulo),numero,unidade);
    const mover=()=>{
      const v=z?.valores[cor==='cp-a'?s.quadroAtivo:s.quadroReferencia];
      numero.title=comUnidade(v,z,exato);
      const texto=num(v), u=!z?'Ausente':l.cv && !fin(v)?'Sem leitura':unidadeComum?'':z.unidade || 'Sem unidade';
      if (numero.textContent!==texto) numero.textContent=texto;
      if (unidade.textContent!==u) unidade.textContent=u;
    };
    mover(); movimentos.push(mover);
    if (fin(p)) d.append(el('span','cp-posto','P '+num(p)));
    return d;
  };
  const dif=el('div','cp-delta');
  if (erro) dif.append(el('small','cp-nota',erro));
  else {
    const numero=el('strong');
    dif.append(el('small','cp-rotulo','Δ atual'),numero);
    const mover=()=>{
      const va=x[s.quadroAtivo], vb=y[s.quadroReferencia];
      numero.title=fin(va) && fin(vb)?comUnidade(va-vb,m,exato):'Sem par neste quadro';
      const texto=fin(va) && fin(vb)?delta(va-vb):'—';
      if (numero.textContent!==texto) numero.textContent=texto;
    };
    mover(); movimentos.push(mover);
    const cobertura=l.n+' / '+qs.length+' pares';
    dif.title=l.fixo?'Valor fixo · '+cobertura:cobertura;
    dif.append(el('small','',l.n<qs.length?l.n+'/'+qs.length:''));
    if (salto) dif.append(botao('Pico q'+l.q+' ↗',()=>{ api.ir(l.q); atualizar(); },'cp-pico'));
  }
  if (fin(l.pa) || fin(l.pb)) {
    curvas.append(grafico(fin(l.pa)?[l.pa]:[],fin(l.pb)?[l.pb]:[],-1,-1,true));
    dif.append(el('span','cp-posto',fin(l.dp)?delta(l.dp)+' postos':'Sem par de postos'));
  }
  const ver=botao('Curva ↗',escolher,'cp-ver');
  ver.disabled=!a || !api.escolher; ver.title=a?'Mostrar '+l.nome+' no visor':'Ausente no ativo';
  div.append(item,ver,curvas,valor(a,'cp-a',l.pa,'Ativo'),valor(b,'cp-b',l.pb,'Referência'),dif);
  return div;
}
function camera(c) {
  return (c?.vista || 'Vista desconhecida')+' · '+(resolucao(c) || 'resolução desconhecida');
}
function listar(p,manter=false) {
  if (!s) return;
  const filtro=ui.filtro.value, termos=normal(ui.busca.value).trim().split(/\s+/);
  const aceita={
    cv:l=>l.cv, postos:l=>!!l.tema, par:l=>!l.erro, dif:l=>l.pico>0, igual:l=>l.pico===0,
    a:l=>!l.b,b:l=>!l.a,inc:l=>l.a && l.b && l.erro,
    falha:l=>[l.a,l.b].some(m=>m && (m.n ?? m.valores.filter(fin).length)<m.valores.length) || (!l.erro && l.n<qs.length)
  }[filtro];
  const grupos=new Map(), lista=[];
  let total=0;
  for (const l of linhas) {
    if ((aceita && !aceita(l)) || !termos.every(t=>l.busca.includes(t))) continue;
    total++;
    const g=filtro==='postos'?l.tema:l.grupo;
    if (!grupos.has(g)) grupos.set(g,[0,0,0]);
    const cont=grupos.get(g); cont[l.erro?2:l.pico?0:1]++;
    if (!grupo || grupo===g) lista.push(l);
  }
  const comparar={nome:(a,b)=>a.nome.localeCompare(b.nome,'pt'),grupo:(a,b)=>a.grupo.localeCompare(b.grupo,'pt'),
    posto:(a,b)=>(fin(b.dp)?Math.abs(b.dp):-1)-(fin(a.dp)?Math.abs(a.dp):-1),dif:(a,b)=>b.ordem-a.ordem};
  lista.sort(comparar[ui.ordem.value]);
  const antigo=ui.nav.scrollTop;
  ui.nav.replaceChildren(el('small','',filtro==='postos'?'Temas · Parecidos':'Famílias'));
  function atalho(g,n,cont) {
    const b=botao('',()=>{grupo=g; ui.familias.open=false; listar(0); ui.familia.focus({preventScroll:true});});
    b.setAttribute('aria-pressed',String(g===grupo));
    b.append(el('span','',g || 'Visão geral'),el('b','',n));
    if (cont) {
      const barra=el('div','cp-barra');
      cont.forEach(v=>{const bloco=el('i'); bloco.style.flexGrow=v; barra.append(bloco);});
      b.title=cont[0]+' com diferença · '+cont[1]+' iguais · '+cont[2]+' sem comparação';
      b.append(barra);
    }
    ui.nav.append(b);
  }
  atalho('',total);
  if (grupos.has('Visão 2D')) {
    atalho('Visão 2D',grupos.get('Visão 2D').reduce((a,b)=>a+b),grupos.get('Visão 2D'));
  }
  for (const [g,c] of grupos) if (g!=='Visão 2D') atalho(g,c[0]+c[1]+c[2],c);
  if (grupo && !grupos.has(grupo)) atalho(grupo,0);
  const legenda=el('small','cp-legenda');
  legenda.append(el('span','cp-a','Δ diferente'),el('span','cp-b','igual'),el('span','','sem par'));
  ui.nav.append(legenda);
  ui.nav.scrollTop=antigo;
  ui.familia.textContent=grupo || (filtro==='postos'?'Todos os temas':'Todas as famílias');
  const paginas=Math.max(1,Math.ceil(lista.length/tam));
  pagina=Math.max(0,Math.min(paginas-1,Math.trunc(p)||0));
  const scroll=ui.lista.scrollTop;
  const telaAtiva=filtro==='cv' || grupo==='Visão 2D' || (lista.length && lista.every(l=>l.cv));
  const foco=document.activeElement;
  const anterior=manter && foco?.closest?.('.cp-linha');
  const abertos=new Map();
  if (manter) for (const d of ui.lista.querySelectorAll('.cp-linha > details[open]'))
    abertos.set(d.parentNode.dataset.metrica,!!d.querySelector('.cp-fonte[open]'));
  movimentos=[];
  ui.lista.replaceChildren();
  if (telaAtiva) {
    const ajuda=el('div','cp-cv');
    ajuda.append(el('strong','','Visão 2D'),el('span','cp-a',camera(s.ativo)),el('span','cp-b',camera(s.referencia)),
      el('p','',leitura2D+' Só entram no Δ quadros com leitura dos dois lados. O fluxo parte da imagem anterior disponível.'));
    if (qs.length) ajuda.append(el('p','','O gráfico usa o centro do quadro ativo. Os números seguem os cursores atuais.'));
    ui.lista.append(ajuda);
  }
  for (const l of lista.slice(pagina*tam,(pagina+1)*tam)) {
    const div=ficha(l); ui.lista.append(div);
    if (abertos.has(l.id)) {
      div.firstElementChild.open=true;
      if (abertos.get(l.id)) div.querySelector('.cp-fonte').open=true;
    }
    if (anterior && anterior.dataset.metrica===l.id) {
      const seletor='summary,button';
      const i=[...anterior.querySelectorAll(seletor)].indexOf(foco);
      div.querySelectorAll(seletor)[i]?.focus({preventScroll:true});
    }
  }
  if (!lista.length) ui.lista.append(el('p','cp-vazio',linhas.length?'Nenhuma métrica nestes filtros.':'Nenhuma métrica recebida. Selecione uma cena no visor.'));
  ui.lista.scrollTop=manter?scroll:0;
  ui.conta.textContent=lista.length+' itens';
  if (!manter || foco!==ui.pag) ui.pag.value=pagina+1;
  ui.pag.max=paginas; ui.de.textContent='de '+paginas;
  ui.ant.disabled=!pagina; ui.prox.disabled=pagina+1>=paginas;
}
window.Comparacao={
  ligar(funcoes){api=funcoes;},
  fechar,
  abrir(){
    if (!api?.ler || typeof document==='undefined') return;
    const aside=document.getElementById('painel-comparacao');
    if (!aside) return;
    if (!painel) criar(aside);
    if (!aberto) { aberto=true; timer=setInterval(atualizar,32); }
    atualizar();
  }
};
})();
