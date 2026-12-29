/* As cenas do Visor: pedir, ler, conferir, guardar e completar. Não conhece painéis nem controles.
   window.Cenas = { ehVisao, lerAvisos, somarExtras, temMotor, soltar, criar }
   criar({ demo, comando, cameras }): `demo` são as respostas da página exportada, ou null com servidor; `comando` entra no texto de quando ele não responde; `cameras` são os nomes das que esta página tem.
   Quem pede passa `vale`, () => o pedido ainda interessa. Pedido que perdeu a vez devolve null ou cai com AbortError, e nunca muda o que está guardado de outro. */
(() => {
  'use strict';
  const abortado = () => new DOMException('', 'AbortError');
  const espera = ms => new Promise(r => setTimeout(r, ms));
  class Ausente extends Error {}
  /* Em `osso:4:pos:x`, `peca:0:escala`, `torcao:1:2` e `vfx:` o número é a posição no arquivo daquele personagem: o osso 4 de um não é o 4 do outro.
     A chave troca o índice pelo osso e pelo nome. Só o que tem os dois iguais se compara. */
  const LOCAL = /^(osso|peca|torcao|vfx):/;
  function chaveDe(m) {
    const k = String(m.id); if (!LOCAL.test(k) && !/:\d+(:|$)/.test(k)) return k;
    return JSON.stringify([k.replace(/:\d+(?=:|$)/g, ':#'), String(m.osso ?? ''), String(m.nome ?? '')]);
  }
  const ehVisao = m => /^cv:/.test(m.bruto) || m.grupo === 'Visão 2D';
  // Na mesma cena, o ID bruto separa ossos, lados e referenciais. Entre cenas vale a chave de chaveDe.
  function juntarRotacoes(metricas) {
    const grupos = new Map();
    for (const m of metricas.values()) {
      if (!/^(braco:[^:]+:juntas\..+\.(pai|peito|global_)\.q\.[0-3]|osso:\d+:r:[xyzw])$/.test(m.bruto)) continue;
      const grupo = m.bruto.slice(0, -1), eixo = m.bruto.at(-1);
      if (!grupos.has(grupo)) grupos.set(grupo, Array(4).fill(null));
      m.eixo = grupo.startsWith('osso:') ? 'xyzw'.indexOf(eixo) : Number(eixo);
      const canais = grupos.get(grupo);
      canais[m.eixo] = { ...m };
      m.rotacao = canais;
    }
  }
  function lerMetricas(L, total, avisos, dono) {
    const r = new Map(), vezes = new Map(), ids = new Set(); L = (Array.isArray(L) ? L : []).filter(m => m && m.id != null && !ids.has(String(m.id)) && ids.add(String(m.id)));
    for (const m of L) { const k = chaveDe(m); vezes.set(k, (vezes.get(k) || 0) + 1); }
    for (const m of L) {
      let chave = chaveDe(m); if (vezes.get(chave) > 1) chave = JSON.stringify([chave, dono, String(m.id)]);      // nome repetido no mesmo rig: não dá para saber o par no outro
      if (!Array.isArray(m.valores) || m.valores.length !== total) { avisos.push('A métrica ' + (m.nome || m.id) + ' veio com quantidade de quadros diferente do clipe e ficou de fora.'); continue; }
      let min = Infinity, max = -Infinity, soma = 0, n = 0;
      const valores = m.valores.map(v => { if (typeof v !== 'number' || !Number.isFinite(v)) return null; min = Math.min(min, v); max = Math.max(max, v); soma += v; n++; return v; });
      const t = k => m[k] == null ? '' : String(m[k]);
      r.set(chave, { id: chave, bruto: String(m.id), nome: (t('nome') || String(m.id)).replace(/^./u, x => x.toUpperCase()), grupo: t('grupo') || 'Sem grupo', unidade: t('unidade').replace(/^graus/, '°').replace('/s2', '/s²'), regiao: t('regiao'), lado: t('lado'), osso: t('osso'),
        origem: t('origem'), metodo: t('metodo'), descricao: t('descricao'), valores, posto: Number.isFinite(m.posto) && m.posto >= 0 && m.posto <= 100 ? m.posto : null, tema: t('tema'), categoria: t('categoria'), min: n ? min : 0, max: n ? max : 0, media: n ? soma / n : null, n });
    }
    juntarRotacoes(r);
    return r;
  }
  const lerEventos = (L, total) => (Array.isArray(L) ? L : []).filter(x => x && Number.isFinite(x.inicio)).map(x => ({ nome: String(x.nome || 'Evento'), inicio: Math.max(0, Math.min(total - 1, x.inicio)),
    fim: Math.max(0, Math.min(total - 1, Number.isFinite(x.fim) ? Math.max(x.fim, x.inicio) : x.inicio)), grupo: x.grupo ? String(x.grupo) : '', osso: x.osso ? String(x.osso) : '', aberto: !!x.fim_desconhecido })).sort((a, b) => a.inicio - b.inicio);
  const lerAvisos = L => (Array.isArray(L) ? L : []).map(String);

  async function lerCena(d, dono, previa, caixa) {
    const total = d.total, fps = d.fps;
    if (!Number.isInteger(total) || total < 1 || !(fps > 0)) throw new Error('A cena veio sem duração válida.');
    if (previa ? !Array.isArray(d.quadros) || !d.quadros.length || !d.quadros.every((q, i, L) => Number.isInteger(q) && q >= 0 && q < total && (!i || q > L[i - 1])) : !Array.isArray(d.imagens) || !d.imagens.length || !Array.isArray(d.quadros) || d.quadros.length !== d.imagens.length) throw new Error('A cena veio sem as imagens dos quadros.');
    const n = d.quadros.length, K = d.caixa; if (previa && !(Array.isArray(K) && K.length === 4 && K.every(v => Number.isFinite(v) && v > -1 && v < 2) && K[2] - K[0] > .01 && K[3] - K[1] > .01)) throw new Error('A prévia veio sem o enquadramento.');
    const avisos = lerAvisos(d.avisos);
    const imagens = await Promise.all((previa ? [] : d.imagens).map(u => new Promise((ok, ruim) => {
      if (!/^data:image\/(webp|png|jpeg);base64,/.test(u)) return ruim(new Error('A cena trouxe uma imagem em formato não aceito.'));
      const i = new Image(); i.onload = () => ok(i); i.onerror = () => ruim(new Error('Uma imagem da cena não abriu.')); i.src = u;
    })));
    const ponto = p => Array.isArray(p) && Number.isFinite(p[0]) && Number.isFinite(p[1]);
    const eixos = d.quadros.map((_, i) => { const e = d.eixos && d.eixos[i]; return Array.isArray(e) && e.length > 1 && e.every(ponto) ? e : null; });
    if (!eixos.some(Boolean)) avisos.push('Este clipe não trouxe o eixo do dorso.');
    /* Onde cada osso cai em cada imagem. Cena antiga não traz, e osso com contagem errada fica de fora. */
    const objeto = o => o && typeof o === 'object' && !Array.isArray(o) ? o : null, juntas = objeto(d.juntas) && Object.fromEntries(Object.entries(d.juntas).filter(([, L]) => Array.isArray(L) && L.length === n).map(([k, L]) => [k, L.map(v => ponto(v) ? v : null)]));
    const pais = objeto(d.pais) ? Object.fromEntries(Object.entries(d.pais).filter(x => typeof x[1] === 'string')) : {};
    /* Contornos externos do OpenCV, uma lista de linhas por imagem. Sem o campo, ou com contagem errada, fica null: nada é deduzido. */
    let contornos = null; if (Array.isArray(d.contornos)) { if (d.contornos.length === n) contornos = d.contornos.map(L => (Array.isArray(L) ? L : []).filter(l => Array.isArray(l) && l.length > 1 && l.every(ponto))); else avisos.push('Os contornos vieram com quantidade de imagens diferente da cena e ficaram de fora.'); }
    /* Projeção da imagem, para o motor da malha e a escala física. Incompleta fica null: sem ela só há a imagem. */
    const P = objeto(d.projecao), num4 = l => Array.isArray(l) && l.length === 4 && l.every(Number.isFinite);
    const projecao = P && Array.isArray(P.matriz) && P.matriz.length === 2 && P.matriz.every(num4) && (P.desloca == null || Array.isArray(P.desloca) && P.desloca.length === n && P.desloca.every(ponto)) ? { ...P, desloca: P.desloca || d.quadros.map(() => [0, 0]) } : null;
    if (previa && !projecao) throw new Error('A prévia veio sem a projeção.');
    return { projecao, eixo_ossos: Array.isArray(d.eixo_ossos) ? d.eixo_ossos.map(String) : [], folha: d.folha ? String(d.folha) : '', contornos, juntas, pais, fps, total, quadros: d.quadros, imagens, eixos, previa: !!previa, foco: Array.isArray(d.foco) ? d.foco : null, caixa: previa ? K : caixa || caixaDe(imagens), metricas: lerMetricas(d.metricas, total, avisos, dono), eventos: lerEventos(d.eventos, total), avisos, fonte: d.fonte ? String(d.fonte) : '', nome: String(d.nome || ''), extras: false };
  }
  /* Até onde o corpo vai em todos os quadros: dá o enquadramento e a altura do solo. */
  function caixaDe(imagens) {
    const N = 96, c = document.createElement('canvas'); c.width = c.height = N;
    const g = c.getContext('2d', { willReadFrequently: true });
    let x0 = N, y0 = N, x1 = -1, y1 = -1;
    for (const i of imagens) {
      g.clearRect(0, 0, N, N); g.drawImage(i, 0, 0, N, N);
      const d = g.getImageData(0, 0, N, N).data;
      for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) if (d[(y * N + x) * 4 + 3] > 40) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
    }
    return x1 < 0 ? [0, 0, 1, 1] : [x0 / N, y0 / N, (x1 + 1) / N, (y1 + 1) / N];
  }
  const perto = (a, b) => a.length === b.length && a.every((v, i) => Array.isArray(v) ? perto(v, b[i]) : Math.abs(v - b[i]) < 1e-3);
  /* A prévia traz o clipe inteiro, e a cena com imagens, no máximo 60 quadros dele. */
  const cabeEm = (f, c) => f.quadros.every(q => c.quadros.includes(q));
  const mesmaCena = (c, f) => c.total === f.total && cabeEm(f, c) && (!c.folha || !f.folha || c.folha === f.folha) && !!f.projecao && perto(c.projecao.matriz, f.projecao.matriz) && perto(f.quadros.map(q => c.projecao.desloca[c.quadros.indexOf(q)]), f.projecao.desloca);
  function somarExtras(c, d, dono) {
    const avisos = [], chave = e => [e.nome, e.inicio, e.fim, e.osso].join('|'), vistos = new Set(c.eventos.map(chave));
    for (const [k, m] of lerMetricas(d.metricas, c.total, avisos, dono)) if (!c.metricas.has(k) && (!ehVisao(m) || d.vista === c.vista)) c.metricas.set(k, m);      // leitura de imagem só vale na câmera dela
    c.eventos = c.eventos.concat(lerEventos(d.eventos, c.total).filter(e => !vistos.has(chave(e)))).sort((a, b) => a.inicio - b.inicio);
    c.avisos = [...new Set([...c.avisos, ...lerAvisos(d.avisos), ...avisos])]; c.extras = true;
  }
  /* ---- malha em WebAssembly, de modelo.js */
  const temMotor = () => typeof WebAssembly === 'object' && !!window.ModeloWasm && typeof window.ModeloWasm.preparar === 'function';
  function soltar(o) { try { if (o && o.liberar) o.liberar(); } catch (x) { console.error(x); } }
  /* Canvas vazio não passa por modelo: algum quadro que tem peça visível precisa ter tinta. */
  function conferirDesenho(o, d, c) {
    const V = c.quadros.map(q => (d.visibilidade || [])[(d.quadros || []).indexOf(q)]), com = c.quadros.map((_, i) => i).filter(i => !Array.isArray(V[i]) || V[i].length), prova = [...new Set([com[0], com[com.length >> 1]])].filter(i => i != null);
    if (!prova.some(i => { const N = 48, t = document.createElement('canvas'); t.width = t.height = N; const g = t.getContext('2d', { willReadFrequently: true }); g.drawImage(o.desenhar(i, 160, 'textura'), 0, 0, N, N); const a = g.getImageData(0, 0, N, N).data; for (let k = 3; k < a.length; k += 4) if (a[k] > 40) return true; return false; })) throw new Error('a malha saiu vazia');
  }
  /* Guarda por último o que acabou de ser usado, e só os `n` mais novos. */
  function lembrar(M, k, v, n) { M.delete(k); M.set(k, v); while (M.size > n) M.delete(M.keys().next().value); return v; }

  function criar({ demo, comando, cameras }) {
    const listas = new Map(), guardadas = new Map(), detalhes = new Map(), malhas = new Map();
    async function pedir(rota, par, sinal) {
      if (demo) {
        const chave = rota + (par ? '?' + Object.entries(par).map(([k, v]) => k + '=' + v).join('&') : '');
        if (!Object.hasOwn(demo, chave)) throw new Ausente('Esta cena não veio nesta página.');
        const d = demo[chave];
        if (d && d.erro) throw new Error(String(d.erro));
        return d;
      }
      const url = rota + (par ? '?' + new URLSearchParams(par) : '');
      for (let vez = 0; ; vez++) {
        let r, d = null;
        try { r = await fetch(url, { signal: sinal, headers: { Accept: 'application/json' } }); }
        catch (x) { if (x.name === 'AbortError') throw x; throw new Error('Sem resposta do visor. Confira se ' + comando + ' continua aberto no terminal.'); }
        try { d = await r.json(); } catch (x) { if (x.name === 'AbortError') throw x; }
        if (r.ok && d && typeof d === 'object') return d;
        const texto = d && d.erro ? String(d.erro) : 'O visor respondeu com erro ' + r.status;
        if ((r.status === 504 && vez < 5) || (r.status === 503 && /fila/.test(texto) && vez < 8)) { await espera(1500); if (sinal && sinal.aborted) throw new DOMException('', 'AbortError'); continue; }
        throw new Error(texto);
      }
    }
    /* O que completa a cena já na tela vai um por vez: o servidor desenha duas, e a outra vaga fica para o que a pessoa pedir agora. */
    let filaFundo = Promise.resolve(), preparo = Promise.resolve();
    function noFundo(f) { const r = filaFundo.then(f); filaFundo = r.catch(() => {}); return r; }
    /* No máximo duas cenas por vez: desenhar é pesado para a máquina. */
    const fila = []; let andando = 0;
    function naVez(f) { return new Promise((ok, ruim) => { fila.push(() => f().then(ok, ruim).finally(() => { andando--; gira(); })); gira(); }); }
    function gira() { while (andando < 2 && fila.length) { andando++; fila.shift()(); } }
    function clipes(ident) {
      if (!listas.has(ident)) {
        const p = pedir('/api/clipes', { id: ident }).then(d => (Array.isArray(d.clipes) ? d.clipes : []).filter(c => c && c.nome != null).map(c => ({ nome: String(c.nome), acao: c.acao ? String(c.acao) : 'outro', arquivo: c.arquivo ? String(c.arquivo) : '' }))
          .filter(c => !demo || cameras.some(v => Object.hasOwn(demo, `/api/cena?id=${ident}&clipe=${c.nome}&vista=${v}`))));
        listas.set(ident, p); p.catch(() => listas.delete(ident));
      }
      return listas.get(ident);
    }
    /* A textura é da skin e vem igual em cada clipe: fica uma cópia só dela, e cabem mais malhas prontas. */
    const texturas = new Map(), umaSo = t => { const u = texturas.get(t) || t; return lembrar(texturas, u, u, 16); };
    const chaveModelo = c => `/api/modelo?id=${c.ident}&clipe=${c.clipe}`;
    async function dadosDoModelo(id, clipe, sinal) {
      const k = chaveModelo({ ident: id, clipe }), d = malhas.get(k) || await pedir('/api/modelo', { id, clipe }, sinal);
      if (d.versao !== 1) throw new Error('a malha veio em versão desconhecida'); if (d.id !== id || d.clipe !== clipe) throw new Error('a malha não corresponde a esta cena');
      if (Array.isArray(d.texturas)) d.texturas = d.texturas.map(umaSo); return lembrar(malhas, k, d, 16);
    }
    /* Uma preparação por vez, para a tela seguir respondendo. Pedido que perdeu a vez nem começa. */
    async function prepararModelo(c, sinal, vale) {
      const d = await dadosDoModelo(c.ident, c.clipe, sinal);
      if (d.folha && c.folha && d.folha !== c.folha || !Array.isArray(d.quadros) || !cabeEm(c, d)) throw new Error('a malha não corresponde a esta cena');
      const r = preparo.then(async () => {
        if (!vale()) throw abortado(); const o = await window.ModeloWasm.preparar(d, c);
        try { if (!vale()) throw abortado(); conferirDesenho(o, d, c); o.avisos = lerAvisos(d.avisos).join(' '); return o; } catch (x) { soltar(o); throw x; }
      });
      preparo = r.catch(() => {}); return r;
    }
    const chaveCena = c => [c.ident, c.clipe, c.vista].join('|');
    /* A cena pronta para a tela: { cena, obj }, com `obj` a malha preparada ou null. null: perdeu a vez, e o que preparou já foi solto. */
    async function obter({ id, clipe, vista, rapido, sinal, vale }) {
      let c = guardadas.get([id, clipe, vista].join('|')), obj = null; const guarda = x => { x.vista = vista; x.ident = id; x.clipe = clipe; return lembrar(guardadas, chaveCena(x), x, 16); };      // com o clipe inteiro, cada uma pode ter dezenas de milhares de pontos
      /* Caminho rápido: a malha basta para mostrar e animar. Só aparece pronta e conferida. Qualquer falha cai na cena completa. */
      if ((!c || c.previa) && rapido) try {
        if (!c) {
          const [d] = await Promise.all([pedir('/api/previa', { id, clipe, vista }, sinal), dadosDoModelo(id, clipe, sinal)]); if (!vale()) return null;
          if (d.id != null && d.id !== id || d.clipe != null && d.clipe !== clipe || d.vista != null && d.vista !== vista) throw new Error('A prévia é de outra cena.');
          c = await lerCena(d, id, true); if (!vale()) return null; c.vista = vista; c.ident = id; c.clipe = clipe;
        }
        obj = await prepararModelo(c, sinal, vale); c.falhaImagem = ''; guarda(c);
      } catch (x) { if (!vale() || x.name === 'AbortError') return null; console.error(x); c = null; }
      else if (c && c.previa) c = null;
      if (!c) c = guarda(await naVez(async () => { if (!vale()) throw abortado(); return lerCena(await pedir('/api/cena', { id, clipe, vista }, sinal), id); }));
      if (!vale()) { soltar(obj); return null; }
      return { cena: c, obj };
    }
    /* A cena completa de uma prévia, sem pressa. */
    const completa = (c, vale) => noFundo(async () => { if (!vale()) throw abortado(); return lerCena(await pedir('/api/cena', { id: c.ident, clipe: c.clipe, vista: c.vista }), c.ident, false, c.caixa); });
    /* Soma `f`, a completa, à prévia `c`. No mesmo objeto, e com o enquadramento da prévia: quem olha não vê salto, e a malha continua valendo. false: não é a mesma cena, e nada mudou. */
    function somarCompleta(c, f) {
      if (!mesmaCena(c, f)) return false;
      const chave = e => [e.nome, e.inicio, e.fim, e.osso].join('|'), tem = new Set(c.eventos.map(chave));
      for (const [k, m] of f.metricas) if (!c.metricas.has(k)) c.metricas.set(k, m);
      c.eventos = c.eventos.concat(f.eventos.filter(e => !tem.has(chave(e)))).sort((a, b) => a.inicio - b.inicio);
      c.avisos = [...new Set([...c.avisos, ...f.avisos])]; c.juntas = c.juntas || f.juntas; c.fonte = c.fonte || f.fonte; 
      /* Contorno só no quadro em que foi lido; a imagem serve até a próxima. */
      let j = 0; const onde = c.quadros.map(q => { while (j + 1 < f.quadros.length && f.quadros[j + 1] <= q) j++; return j; });
      c.contornos = f.contornos && c.quadros.map((q, i) => f.quadros[onde[i]] === q ? f.contornos[onde[i]] : []); c.imagens = onde.map(i => f.imagens[i]); c.lidos = f.quadros.length; c.previa = false; return true;
    }
    /* A cena completa discorda da prévia: vale a completa, inteira, sem misturar. */
    function substituir(c, f) {
      f.caixa = caixaDe(f.imagens); console.error('A prévia não corresponde à cena completa.'); f.vista = c.vista; f.ident = c.ident; f.clipe = c.clipe; const k = chaveCena(c); if (guardadas.get(k) === c) guardadas.set(k, f);
    }
    /* As medidas completas de um clipe. Atrás de uma prévia vão pela fila de fundo. */
    const detalheGuardado = (id, clipe) => detalhes.get(id + '|' + clipe);
    async function detalhe(c, vale) {
      const d = detalheGuardado(c.ident, c.clipe) || await (c.previa ? noFundo : naVez)(() => { if (!vale()) throw abortado(); return pedir('/api/detalhe', { id: c.ident, clipe: c.clipe }); });
      detalhes.set(c.ident + '|' + c.clipe, d); while (detalhes.size > 16) detalhes.delete(detalhes.keys().next().value); return d;
    }
    /* A skin mudou no servidor: clipes e malhas dela são lidos de novo. */
    function renovar(id) { listas.delete(id); for (const k of malhas.keys()) if (k.startsWith(`/api/modelo?id=${id}&`)) malhas.delete(k); }
    function esquecer(id) { renovar(id); for (const M of [guardadas, detalhes]) for (const k of M.keys()) if (k.startsWith(id + '|')) M.delete(k); }
    const trouxeMalha = c => !demo || Object.hasOwn(demo, chaveModelo(c));
    return { pedir, clipes, obter, completa, somarCompleta, substituir, detalhe, detalheGuardado, prepararModelo, trouxeMalha, renovar, esquecer };
  }
  window.Cenas = { ehVisao, lerAvisos, somarExtras, temMotor, soltar, criar };
})();
