/* Uma fila por visor. Só a última seleção pode publicar uma prévia. */
(() => {
  'use strict';
  /* `abrir(skin, clipe)`: põe a skin no palco, ao lado da original. `aoMudar(dados, modelo)`: o que o servidor diz do projeto, ou null se ele fechou.
     `tela`: projeto pedido em /?vivo=NOME, '' para escolher; é só nele que a página fica. `lembrado`: o da última visita, que abre sem clique; null não abre nada.
     `cobrir(sim)`: a pintura ou o efeito ampliado tomou o lugar do palco, ou o devolveu. */
  const endereco = nome => location.origin + '/?' + new URLSearchParams({vivo:nome || ''});
  function iniciar({ abrir, aoMudar = () => {}, tela:pedida = null, lembrado = null, cobrir = () => {} }) {
    const separada = pedida !== null;
    const botao = document.getElementById('ao-vivo'), palco = document.getElementById('palco');
    if (!botao) return;
    if (window.FORJA_OFFLINE) { botao.hidden = true; return; }
    if (!palco || document.getElementById('vivo')) return;

    function criar(pai, tag, classe, texto) {
      const el = document.createElement(tag);
      if (classe) el.className = classe;
      if (texto) el.textContent = texto;
      if (pai) pai.append(el);
      return el;
    }
    function controle(pai, tag, nome, texto) {
      const el = criar(pai, tag, tag === 'button' ? 'bt' : '', texto);
      el.setAttribute('aria-label', nome);
      el.title = nome;
      if (tag === 'button') el.type = 'button';
      return el;
    }
    function opcoes(el, itens, valor) {
      el.replaceChildren();
      for (const [id, titulo] of itens) criar(el, 'option', '', titulo).value = id;
      el.value = valor;
    }
    const painel = criar(null, 'section');
    painel.id = 'vivo';
    painel.hidden = true;
    painel.setAttribute('aria-label', 'Ao vivo');
    painel.onkeydown = e => e.stopPropagation();
    palco.before(painel);
    botao.setAttribute('aria-controls', painel.id);
    botao.setAttribute('aria-expanded', 'false');
    const barra = criar(painel, 'div', 'vivo-barra');
    const estado = criar(barra, 'strong');
    estado.setAttribute('role', 'status');
    const projeto = controle(barra, 'select', 'Projeto acompanhado');
    const partes = criar(barra, 'div', 'seg');
    partes.setAttribute('role', 'group');
    partes.setAttribute('aria-label', 'Corpo ou o que o jogo carrega junto');
    const seguir = controle(barra, 'button', 'Seguir alterações');
    const fechar = controle(barra, 'button', 'Fechar o projeto e ficar só com o comparador', '×');
    const historico = criar(barra, 'div', 'vivo-mudancas');
    const contagem = criar(historico, 'span');
    const escolher = controle(historico, 'select', 'Fixar uma mudança visual');
    const mais = controle(historico, 'button', 'Ver outras mudanças visuais', 'Mais');
    mais.hidden = true;
    const corpo = criar(painel, 'div');
    const linha = criar(corpo, 'div', 'vivo-barra');
    const vista = controle(linha, 'select', 'O que mostrar do projeto');
    opcoes(vista, [['auto','Seguir a edição'], ['modelo','Só o 3D'], ['textura','Ver uma pintura'], ['efeito','Ver um efeito']], 'auto');
    const arquivo = controle(linha, 'select', 'Escolher pintura ou efeito');
    const zoom = controle(linha, 'select', 'Zoom da textura');
    opcoes(zoom, [['0','Ajustar'], ['1','100%'], ['2','200%'], ['4','400%'], ['8','800%']], '0');
    const tocar = controle(linha, 'button', 'Reprodução do efeito');
    const ampliarTela = controle(linha, 'button', 'Ampliar ou restaurar prévia 2D', 'Ampliar');
    const recurso = criar(corpo, 'p', 'vivo-recurso');
    const nota = criar(corpo, 'p');
    nota.setAttribute('role', 'status');
    const tela = criar(corpo, 'div', 'vivo-tela');
    tela.tabIndex = 0;
    tela.setAttribute('aria-label', 'Prévia visual');
    const nomes = {modelo:'3D', textura:'Textura', efeito:'Efeito'};
    function tamanho(grande) {
      painel.classList.toggle('vivo-grande', grande);
      ampliarTela.textContent = grande ? 'Restaurar' : 'Ampliar';
      ampliarTela.setAttribute('aria-pressed', String(grande));
      cobrir(grande);
    }
    ampliarTela.onclick = () => tamanho(!painel.classList.contains('vivo-grande'));
    let projetos = [], dados, tipo, fixo, chave, filme, imagem, lista = true;
    let mudancas = [], selecao = null, ultima = null;
    let completo = null, assinaturaLista = null, inicio = null;
    let carga = null, proxima = null, ritmo = 1000, atividade = 0;
    let seguindo = true, animar = !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    let geracao = 0, ocupado = false, pedido, timer, raf, pendente = false;
    let modelo = 'principal', clipePedido = null;
    const visivel = () => !painel.hidden && !document.hidden;
    function status(texto, aviso = '', erro = false) {
      if (estado.textContent !== texto) estado.textContent = texto;
      if (estado.dataset.erro !== String(erro)) estado.dataset.erro = String(erro);
      if (nota.textContent !== aviso) nota.textContent = aviso;
      if (nota.hidden !== !aviso) nota.hidden = !aviso;
    }
    function reproduzir() {
      cancelAnimationFrame(raf);
      tocar.textContent = animar ? 'Pausar efeito' : 'Tocar efeito';
      tocar.setAttribute('aria-label', tocar.textContent);
      if (!filme || filme.frames.length < 2 || !animar || !visivel()) return;
      const inicio = performance.now(), base = filme.i;
      function passo(t) {
        const i = (base + Math.floor(Math.max(0, t - inicio) * filme.fps / 1000)) % filme.frames.length;
        if (i !== filme.i) {
          filme.i = i;
          tela.replaceChildren(filme.frames[i]);
        }
        raf = requestAnimationFrame(passo);
      }
      raf = requestAnimationFrame(passo);
    }
    function ampliar() {
      if (!imagem) return;
      imagem.style.width = +zoom.value ? imagem.naturalWidth * +zoom.value + 'px' : '';
      imagem.className = +zoom.value ? 'vivo-pixel' : '';
    }
    function mostrar(img, video) {
      filme = video;
      imagem = video ? null : img;
      tela.hidden = !img;
      ampliarTela.hidden = !img;
      if (!img) tamanho(false);
      zoom.hidden = !imagem;
      tocar.hidden = !video || video.frames.length < 2;
      tela.replaceChildren(...(img ? [img] : []));
      ampliar();
      reproduzir();
    }
    function zerar() {
      dados = chave = fixo = tipo = null;
      mudancas = [];
      selecao = ultima = null;
      completo = assinaturaLista = inicio = null;
      historico.hidden = mais.hidden = true;
      ritmo = 1000; atividade = 0;
      vista.value = 'auto';
      modelo = 'principal';
      partes.hidden = true;
      arquivo.hidden = linha.hidden = true;
      recurso.hidden = true;
      mostrar(null);
    }
    zerar();

    async function obter(rota, params, signal) {
      const url = '/api/vivo' + rota + (params ? '?' + new URLSearchParams(params) : '');
      const r = await fetch(url, {signal, cache:'no-store'});
      if (!r.ok) throw Error((await r.json().catch(() => null))?.erro || 'Falha HTTP ' + r.status);
      if (rota !== '/textura') return r.json();
      const png = await r.blob();
      if (png.type !== 'image/png') throw Error('Textura inválida.');
      return new Promise((resolve, reject) => {
        const leitor = new FileReader();
        leitor.onload = () => resolve(leitor.result);
        leitor.onerror = () => reject(Error('Falha ao ler PNG.'));
        leitor.readAsDataURL(png);
      });
    }
    async function decodificar(src, nome) {
      if (typeof src !== 'string' || !/^data:image\/(png|webp|jpeg);base64,/i.test(src)) throw Error('Imagem inválida.');
      const img = new Image();
      img.alt = nome;
      img.src = src;
      await img.decode();
      return img;
    }
    function arquivos() {
      return tipo === 'textura' ? dados.texturas : tipo === 'efeito' ? dados.efeitos : [];
    }
    // Só escreve quando a lista mudou.
    function preencher(el, op, valor) {
      if (el.value !== valor || el.options.length !== op.length ||
          op.some(([id, t], i) => el.options[i].value !== id || el.options[i].textContent !== t))
        opcoes(el, op, valor);
    }
    const tipos = {modelo:'Modelo', animacao:'Movimento', textura:'Pintura', efeito:'Efeito'};
    const acoes = {run:'Corrida', walk:'Caminhada', idle:'Em repouso', attack:'Ataque',
      spell1:'Q', spell2:'W', spell3:'E', spell4:'R', recall:'Retorno', dance:'Dança', death:'Morte'};
    function titulo(texto) {
      const s = String(texto || '').trim();
      if (!s || /[\\/]|mod-vivo|\.py\b/i.test(s)) return '';
      const acao = s.match(/(?:^|[_ -])(spell[1-4]|run|walk|idle|attack|recall|dance|death)(\d*)(?=[_ .-]|$)/i);
      if (acao) return acoes[acao[1].toLowerCase()] + (acao[2] ? ' ' + acao[2] : '');
      if (/[_.:]|[a-z][A-Z]|[0-9a-f]{8}/.test(s)) return '';
      return s;
    }
    // 'Zed_Skin13_Z_Joke_Orb' -> 'Z Joke Orb'. Quem procura o míssil do Q acha pelo nome, e não por número.
    function legivel(nome) {
      const s = String(nome || '').replace(/\.\w{2,4}$/, '').replace(/^[a-z0-9]+_(?:skin_?\d+|base)_(?=.)/i, '').replace(/[_\s]+/g, ' ').trim();
      return /^[0-9a-f]{16}$/i.test(s) ? 'sem nome, ' + s.slice(0,8) : s;
    }
    function peca(item, tipo, itens, i = itens.indexOf(item)) {
      return titulo(item.rotulo || item.peca) || legivel(item.nome) || tipos[tipo] + ' ' + (i + 1);
    }
    /* Corpo, sombra e o que mais o skin.toml tiver. Um só não vira escolha. */
    const nomeDaParte = m => m === 'principal' ? 'Corpo' : m.replace(/^./u, x => x.toUpperCase()).replace(/_/g, ' ');
    const parteDe = r => r.modelos?.find(m => m.modelo === modelo) || null;
    function escolherParte(m, clipe = null) {
      modelo = m;
      clipePedido = clipe;
      selecao = fixo = null;
      vista.value = 'modelo';
      if (ultima) listarPartes(ultima);
      agendar(!dados, true);
    }
    function listarPartes(r) {
      const L = r.modelos || [];
      if (L.length && !parteDe(r)) modelo = 'principal';
      if (partes.hidden !== L.length < 2) partes.hidden = L.length < 2;
      if (partes.children.length !== L.length || L.some((m,i) => partes.children[i].textContent !== nomeDaParte(m.modelo))) {
        partes.replaceChildren();
        for (const m of L) {
          const b = criar(partes, 'button', '', nomeDaParte(m.modelo));
          b.type = 'button';
          b.title = m.modelo === 'principal' ? 'O personagem' : `${nomeDaParte(m.modelo)}, ao lado da original dela`;
          b.onclick = () => { if (modelo !== m.modelo) escolherParte(m.modelo); };
        }
      }
      const agora = L.length + modelo;
      if (partes.dataset.agora === agora) return;
      partes.dataset.agora = agora;
      L.forEach((m,i) => partes.children[i].setAttribute('aria-pressed', String(m.modelo === modelo)));
    }
    function visual(m, r) {
      if (!Object.hasOwn(tipos, m.tipo)) return false;
      if (m.vista === 'modelo') return !!r.skin && (m.tipo !== 'animacao' || !!m.clipe);
      const itens = m.vista === 'textura' ? r.texturas : m.vista === 'efeito' ? r.efeitos : [];
      return !!m.alvo && itens.some(a => a.id === m.alvo);
    }
    function descricao(m, r) {
      const itens = m.vista === 'textura' ? r.texturas : m.vista === 'efeito' ? r.efeitos : [];
      const item = itens.find(a => a.id === m.alvo);
      const detalhe = titulo(m.rotulo || m.peca || m.clipe) || (item ? peca(item,m.vista,itens) : titulo(m.nome));
      const tipo = tipos[m.tipo];
      return [!detalhe.startsWith(tipo) && tipo, detalhe, m.acao === 'restaurado' && 'Restaurado'].filter(Boolean).join(' · ');
    }
    function listarMudancas(r) {
      ultima = r;
      const recentes = Array.isArray(r.mudancas) ? r.mudancas : [];
      const vez = recentes[0]?.vez;
      if (r.inicial === true || (inicio === null && r.inicial == null && r.mudancas_total > 12)) inicio = r.revisao;
      else if (inicio === null && r.estado === 'pronto') inicio = false;
      const assinatura = JSON.stringify([recentes, r.mudancas_total, inicio, r.inicial, selecao?.id, vista.value,
        !!r.skin, r.texturas, r.efeitos]);
      if (assinaturaLista === assinatura) return;
      assinaturaLista = assinatura;
      mudancas = recentes;
      if (completo) {
        const inicio = recentes.findIndex(m => m.vez === completo.vez);
        const primeiro = completo.mudancas[0];
        if (inicio < 0 || recentes[inicio].id !== primeiro.id || recentes[inicio].revisao !== primeiro.revisao ||
            (vez === completo.vez && r.mudancas_total !== completo.total)) completo = null;
        else {
          const atuais = new Map(recentes.filter(m => m.vez === completo.vez).map(m => [m.id,m]));
          mudancas = [...recentes.slice(0,inicio), ...completo.mudancas.map(m => atuais.get(m.id) || m),
            ...recentes.slice(inicio).filter(m => m.vez !== completo.vez)];
        }
      }
      const naVez = mudancas.filter(m => m.vez === vez).length;
      const vistos = new Set();
      mudancas = mudancas.filter(m => {
        if (r.inicial || m.revisao === inicio || !visual(m,r)) return false;
        const alvo = JSON.stringify([m.vista, m.alvo, m.clipe, m.peca]);
        if (vistos.has(alvo)) return false;
        vistos.add(alvo);
        return true;
      });
      const expandir = naVez < r.mudancas_total && mudancas.some(m => m.vez === vez);
      if (mais.hidden !== !expandir) mais.hidden = !expandir;
      const ocultar = !mudancas.length && !selecao;
      if (historico.hidden !== ocultar) historico.hidden = ocultar;
      if (ocultar) return;
      if (contagem.textContent !== 'Foco') contagem.textContent = 'Foco';
      const op = mudancas.map(m => [String(m.id), descricao(m,r)]);
      if (selecao && !mudancas.some(m => m.id === selecao.id)) op.unshift([String(selecao.id), descricao(selecao,r)]);
      const resumo = 'Seguir edições';
      op.unshift(['', resumo]);
      preencher(escolher, op, selecao ? String(selecao.id) : '');
      const titulo = op.find(([id]) => id === escolher.value)?.[1] || resumo;
      if (escolher.title !== titulo) escolher.title = titulo;
    }
    async function abrirLote(lote, g, signal) {
      if (ultima?.mudancas?.[0]?.id !== lote.id || mais.hidden) return;
      const r = await obter('', {projeto:projeto.value, vez:lote.vez}, signal);
      if (g !== geracao) return;
      if (r.vez !== lote.vez || r.total !== ultima.mudancas_total || !Array.isArray(r.mudancas) ||
          r.mudancas.length !== r.total || r.mudancas.some(m => m.vez !== lote.vez || m.revisao !== lote.revisao) ||
          new Set(r.mudancas.map(m => m.id)).size !== r.total || r.mudancas[0]?.id !== lote.id)
        throw Error('Lista incompleta ou alterada. Atualize para tentar outra vez.');
      completo = r;
      assinaturaLista = null;
      listarMudancas(ultima);
      escolher.focus();
    }
    function avisoVisual(texto) {
      return String(texto || '').split('. ').filter(s => !/\.py\b|etapa|constru[ií]|revisão|gravação|sem prévia|mod-vivo|nenhum clipe|[\\/]/i.test(s))
        .map(s => s.replace(/\S+\.(tex|dds|png)\b/gi,'A pintura').replace(/\S+\.anm\b/gi,'O movimento')
          .replace(/\S+\.(skn|skl|bin)\b/gi,'O modelo')).join('. ');
    }
    function automatica(r) {
      // O histórico expandido é só para escolha manual. O que muda o foco
      // automático vem do estado corrente e pode estar atrás de um script.
      const recentes = r.mudancas || [];
      const primeiro = recentes.find(m => m.revisao === r.revisao && visual(m,r));
      if (!primeiro || r.inicial || primeiro.revisao === inicio) return null;
      const lote = recentes.filter(m => m.vez === primeiro.vez && m.revisao === r.revisao && visual(m,r));
      if (primeiro.vista !== 'modelo') return primeiro;
      const movimentos = lote.filter(m => m.tipo === 'animacao');
      if (r.clipe) return movimentos.find(m => m.clipe === r.clipe) || primeiro;
      if (movimentos.length === 1 && !(r.mudancas_total > recentes.length)) return movimentos[0];
      return lote.find(m => m.tipo === 'modelo') || (movimentos.length ? null : primeiro);
    }
    function atividadeDe(r) {
      const anterior = ultima;
      if (r.editando || r.estado === 'gravando' || anterior && anterior.revisao !== r.revisao) {
        atividade = 10;
      }
      ritmo = atividade > 0 ? 220 : Math.min(1500, ritmo + 240);
      if (atividade) atividade--;
    }
    let alvo = pedida;
    const achar = nome => projetos.find(p => p.nome === nome) || projetos.find(p => p.nome.normalize() === nome.normalize());
    function seguirProjeto(nome) {
      alvo = nome;
      history.replaceState(null, '', endereco(nome));
    }
    // O projeto pedido manda: se faltar, diz por quê e espera por ele. Nunca passa para outro.
    function semProjeto(aviso) {
      if (dados || chave) zerar();
      preencher(projeto, [[alvo, alvo ? alvo + ' (ausente)' : 'Escolha um projeto'], ...projetos.map(p => [p.nome, p.titulo || p.nome])], alvo);
      if (projeto.disabled !== !projetos.length) projeto.disabled = !projetos.length;
      if (alvo) return status('Projeto ausente', `Projeto “${alvo}” não encontrado. Confira o nome` +
        (projetos.length ? ', escolha outro na lista' : '') + ' ou espere aqui: se ele voltar, a prévia abre sozinha.', true);
      status(projetos.length ? 'Escolha um projeto' : 'Sem projetos',
        projetos.length ? 'Escolha na lista acima o projeto para acompanhar.' : 'Crie um projeto na Forja para acompanhar as alterações.');
    }
    let avisos = '';
    async function atualizar(g, consultar, signal) {
      if (lista) {
        const r = await obter('', null, signal);
        if (g !== geracao) return;
        projetos = r.projetos;
        const achado = separada && alvo ? achar(alvo) : null;
        if (separada && !achado) return semProjeto(r.aviso);
        if (achado && achado.nome !== alvo) seguirProjeto(achado.nome);
        const nome = separada ? alvo : (projetos.find(p => p.nome === projeto.value) || projetos.find(p => p.nome === lembrado) || projetos[0])?.nome;
        if ((nome || '') !== projeto.value) zerar();
        if (nome || !projeto.disabled) {
          opcoes(projeto, projetos.map(p => [p.nome, p.titulo || p.nome]), nome || '');
          projeto.disabled = !nome;
        }
        if (!nome) { aoMudar(null, modelo); return status('Sem projetos', r.aviso || 'Crie um projeto na Forja para acompanhar as alterações.'); }
        lista = false;
      }
      const nome = projeto.value;
      if (!projetos.some(p => p.nome === nome)) return;
      if (consultar || !dados) {
        const r = await obter('', {projeto:nome}, signal);
        if (g !== geracao) return;
        if (r.nome !== nome) throw Error('Projeto divergente.');
        atividadeDe(r);
        // Uma rajada de scripts pode expulsar a edição visual do histórico curto.
        // O mesmo conteúdo conserva o foco até chegar uma mudança visível.
        if (dados && dados.revisao === r.revisao && r.mudancas?.length &&
            r.mudancas.every(m => !Object.hasOwn(tipos,m.tipo))) {
          for (const k of ['mudancas','mudancas_total','alterado','clipe','inicial']) r[k] = dados[k];
        }
        listarMudancas(r);
        listarPartes(r);
        aoMudar(r, modelo);
        if (!r.revisao || (!r.skin && r.estado !== 'pronto')) {
          const erro = r.estado === 'erro';
          return status(erro ? 'Erro' : 'Atualizando', erro ? avisoVisual(r.aviso) || 'Não foi possível atualizar a imagem.' : '', erro);
        }
        // Mesmo durante a escrita ou depois de um erro pode ter chegado uma
        // imagem válida. O estado descreve o trabalho, não a validade da skin.
        dados = r;
        const titulo = (r.titulo || nome) + ' · Ao vivo';
        if (separada && document.title !== titulo) document.title = titulo;
      }
      if (linha.hidden) linha.hidden = false;
      const {alterado, revisao} = dados, parte = parteDe(dados), skin = parte ? parte.skin : dados.skin;
      const auto = !selecao && vista.value === 'auto';
      const m = selecao || (auto && automatica(dados));
      const legado = !dados.mudancas?.length && !dados.inicial;
      // O clipe do grafo pode estar fora da lista curta, atrás de outras edições.
      const indicado = auto && !dados.inicial && revisao !== inicio && alterado === 'animacao' && dados.clipe;
      const segue = modelo !== 'principal' ? null : indicado && (!m || m.vista === 'modelo') ? indicado :      // a edição é do corpo: a sombra fica no clipe em que está
        m ? m.clipe || null : auto && legado ? dados.clipe : null;
      const clipe = clipePedido || segue;
      const lista2d = {textura:dados.texturas, efeito:dados.efeitos}[alterado];
      const removido = auto && legado && lista2d && !lista2d.length;
      tipo = m ? m.vista : !auto ? vista.value : legado && lista2d?.length ? alterado : 'modelo';
      const itens = arquivos(), idArquivo = m ? m.alvo : fixo;
      const item = idArquivo == null ? itens[0] : itens.find(a => a.id === idArquivo);
      if (arquivo.hidden !== (tipo === 'modelo')) arquivo.hidden = tipo === 'modelo';
      if (!arquivo.hidden) {
        const op = itens.map((a,i) => [a.id, peca(a,tipo,itens,i)]).sort((a,b) => a[1].localeCompare(b[1], 'pt', {numeric:true}));
        if (!item) op.unshift(['', 'Indisponível']);
        preencher(arquivo, op, item?.id || '');
      }
      if (tipo === 'modelo' ? !skin : !item) {
        proxima = null;
        if (dados.estado === 'pronto' && !dados.pendentes?.total && chave && !tela.hidden) {
          chave = null;
          recurso.hidden = true;
          mostrar(null);
        }
        return status('Indisponível', nomes[tipo] + ' indisponível.' + (chave ? ' Última imagem mantida.' : ''), true);
      }
      const nova = JSON.stringify([nome, revisao, tipo, item?.id, tipo === 'modelo' ? segue : null, modelo]);
      const rotulo = item ? peca(item,tipo,itens) : titulo(clipe) || titulo(m?.peca) || 'Modelo 3D';
      const info = {g, nova, tipo, skin, clipe, rotulo, removido, params:{projeto:nome, revisao, id:item?.id}};
      if (carga) {
        proxima = carga.g === g && carga.nova === nova && !clipePedido ? null : info;
      } else apresentar(info);
    }

    function situacao(info) {
      const erro = ultima.estado === 'erro';
      const aviso = avisoVisual(ultima.aviso);
      const p = ultima.pendentes;
      const espera = ultima.estado === 'gravando' || p?.total > 0 &&
        (!p.nomes?.length || p.nomes.some(n => !/\.py$/i.test(n)));
      const texto = erro ? 'Erro' : !seguindo ? 'Pausado' : espera ? 'Atualizando' : nomes[info.tipo];
      status(texto, [aviso || (erro && 'Não foi possível mostrar a última mudança.'), avisos,
        info.removido && 'A imagem saiu da edição. Mostrando o modelo.'].filter(Boolean).join(' '), erro);
    }
    // Uma carga em curso e só a mudança mais recente à espera. O poll continua
    // sem reiniciar a carga em cada escrita, inclusive se a edição não parar.
    async function apresentar(info) {
      const {g, nova, tipo, skin, clipe, params, rotulo} = info;
      if (nova === chave && !clipePedido) return situacao(info);
      const controle = new AbortController();
      carga = {g, nova, controle};
      try {
        if (!chave) status('Carregando');
        let img, video, notas = '';
        if (tipo === 'modelo') {
          if (await abrir(skin, clipe) === false) throw Error('O modelo não abriu.');
          if (clipePedido === clipe) clipePedido = null;
          if (g !== geracao) chave = null;
        } else {
          const r = await obter('/' + tipo, params, controle.signal);
          if (g !== geracao) return;
          if (tipo === 'textura') img = await decodificar(r, rotulo);
          else {
            if (!Array.isArray(r.quadros) || !r.quadros.length || !Number.isFinite(r.fps) || r.fps <= 0)
              throw Error('Efeito sem quadros ou frequência válida.');
            const frames = [];
            for (const src of r.quadros) {
              if (g !== geracao) return;
              frames.push(await decodificar(src, rotulo));
            }
            video = {frames, fps:r.fps, i:0};
            img = frames[0];
            notas = (r.avisos || []).map(avisoVisual).filter(Boolean).join(' ');
          }
        }
        if (g !== geracao) return;
        mostrar(img, video);
        recurso.textContent = new Date().toLocaleTimeString('pt-BR') + ' · ' + rotulo +
          (img ? ' · O palco 3D mantém a vista anterior.' : '');
        recurso.hidden = false;
        chave = nova;
        avisos = notas;
        situacao(info);
      } catch (e) {
        if (g === geracao && !proxima) falha(e);
      } finally {
        carga = null;
        const seguinte = proxima;
        proxima = null;
        if (seguinte && seguinte.g === geracao && visivel()) apresentar(seguinte);
      }
    }
    function falha(e) {
      status('Erro', (avisoVisual(e.message) || 'Não foi possível mostrar a mudança.') +
        (chave ? ' Última imagem mantida.' : ''), true);
    }
    async function executar(consultar, lote) {
      const g = geracao;
      ocupado = true;
      pedido = new AbortController();
      try {
        if (lote) await abrirLote(lote, g, pedido.signal);
        else await atualizar(g, consultar, pedido.signal);
      }
      catch (e) {
        if (g === geracao) falha(e);
      } finally {
        if (lote) mais.disabled = false;
        ocupado = false;
        pedido = null;
        if (pendente) {
          const proximo = pendente;
          pendente = false;
          executar(proximo.consultar, proximo.lote);
        } else if (seguindo && visivel()) {
          // O relógio só consulta. Os controles mudam em resposta ao usuário.
          timer = setTimeout(() => {
            if (seguindo && visivel() && !ocupado) executar(true);
          }, ritmo);
        }
      }
    }
    function agendar(consultar = seguindo, manual = false) {
      geracao++;
      clearTimeout(timer);
      pedido?.abort();
      carga?.controle.abort();
      proxima = null;
      if (pendente?.lote) mais.disabled = false;
      pendente = false;
      seguir.textContent = seguindo ? 'Pausar' : 'Seguir';
      seguir.setAttribute('aria-label', seguir.textContent + ' atualizações');
      seguir.setAttribute('aria-pressed', String(seguindo));
      if (!visivel()) return;
      if (!seguindo && !manual) { status('Pausado', nota.textContent); return; }
      if (ocupado) pendente = {consultar};
      else executar(consultar);
    }
    function exibir(aberto) {
      painel.hidden = !aberto;
      botao.setAttribute('aria-expanded', String(aberto));
      if (ultima) listarMudancas(ultima);
      lista = true;
      if (aberto) {
        seguindo = true;
        status('Buscando');
      } else {
        zerar();
        aoMudar(null, modelo);
        botao.focus();
      }
      agendar();
    }
    botao.onclick = () => exibir(painel.hidden);
    fechar.onclick = () => exibir(false);
    seguir.onclick = () => { seguindo = !seguindo; agendar(); };
    projeto.onchange = () => {
      if (separada) { seguirProjeto(projeto.value); lista = true; }
      zerar();
      agendar(true, true);
    };
    mais.onclick = () => {
      const lote = ultima?.mudancas?.[0];
      if (!visivel() || mais.hidden || mais.disabled || pendente || !Number.isSafeInteger(lote?.vez)) return;
      clearTimeout(timer);
      mais.disabled = true;
      if (ocupado) pendente = {lote};
      else executar(false, lote);
    };
    escolher.onchange = () => {
      selecao = mudancas.find(m => String(m.id) === escolher.value) || null;
      vista.value = 'auto';
      fixo = null;
      if (ultima) listarMudancas(ultima);
      agendar(!dados, true);
    };
    vista.onchange = () => {
      selecao = fixo = null;
      if (ultima) listarMudancas(ultima);
      agendar(false, true);
    };
    arquivo.onchange = () => {
      if (!arquivos().some(a => a.id === arquivo.value)) return;
      fixo = arquivo.value;
      selecao = null;
      vista.value = tipo;
      if (ultima) listarMudancas(ultima);
      agendar(false, true);
    };
    zoom.onchange = ampliar;
    tocar.onclick = () => { animar = !animar; reproduzir(); };
    document.addEventListener('visibilitychange', () => {
      if (!painel.hidden) { if (!document.hidden) lista = true; reproduzir(); agendar(); }      // projeto criado nesse meio-tempo entra na lista
    });
    if (separada || lembrado !== null) exibir(true);
    /* `ver(modelo, clipe)`: troca a parte mostrada e já abre no clipe pedido. */
    return { ver:escolherParte, get aberto() { return !painel.hidden; } };
  }
  window.Vivo = {iniciar};
})();
