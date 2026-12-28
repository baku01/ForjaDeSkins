/* O que a varredura da última construção achou, à mão de quem olha: a lista da doca, as marcas da régua e o texto que diz a um agente qual quadro é este.
   Não pede nada à rede e não muda a cena: recebe o que o servidor diz do projeto e devolve o achado clicado.
   window.Achados = { criar, texto, vistaDaFolha, FOLHA } */
(() => {
  'use strict';
  /* De onde olha cada câmera de ./f folha. As de imagens.VISTAS; o teste compara. */
  const FOLHA = { frente: [-1.2, -5, .9], costas: [1.6, 5, 1.2], lado: [5, -.6, .8], jogo: [-1.2, -4, 4.4], reta: [0, -5, 0], verso: [0, 5, .2], direita: [-5, -.6, .8], cima: [0, -.6, 6] };
  /* A da folha mais perto da câmera da tela, que é o giro do personagem e a inclinação, em graus. */
  function vistaDaFolha(giro, inclinacao) {
    const g = giro * Math.PI / 180, i = inclinacao * Math.PI / 180, d = [-Math.sin(g) * Math.cos(i), -Math.cos(g) * Math.cos(i), Math.sin(i)];
    const perto = n => { const v = FOLHA[n]; return (v[0] * d[0] + v[1] * d[1] + v[2] * d[2]) / Math.hypot(...v); };
    return Object.keys(FOLHA).reduce((a, b) => perto(b) > perto(a) ? b : a);
  }
  const casca = s => /^[\w.-]+$/.test(s) ? s : `'${s.replace(/'/g, "'\\''")}'`;
  /* O que está na tela, em uma linha para ler e outra para rodar. Só skin de projeto tem comando. `osso` e `escala`, em metros: o que o zoom segue. */
  function texto({ projeto, skin, modelo = 'principal', arquivo, rotulo, quadro, total, camera, giro, inclinacao, osso, escala }) {
    const outra = modelo !== 'principal' ? modelo : '', onde = [projeto || skin, outra, rotulo, `quadro ${quadro} de ${total - 1}`, camera, osso && `perto de ${osso}`].filter(Boolean).join(' · ');
    if (!projeto || !arquivo) return onde;
    return `${onde}\n./f folha ${casca(projeto)} ${casca(arquivo)}:${quadro} --contra --vistas ${vistaDaFolha(giro, inclinacao)}` + (outra && ` --modelo ${casca(outra)}`) + (osso ? ` --foco ${osso} --escala ${escala.toFixed(2)}` : '');
  }
  const numero = v => typeof v !== 'number' ? String(v) : v.toLocaleString('pt-BR', { maximumFractionDigits: Math.abs(v) >= 10 ? 0 : 1 });
  const tipoDe = a => a.motivo ? 'proposito' : a.defeito ? 'defeito' : 'conferir';

  /* `lista`: onde as linhas entram. `rotulo(achado)`: o nome do clipe na língua da página. `abrir(achado)`: o clique. `mudou()`: o que vai na régua mudou. */
  function criar({ lista, rotulo, abrir, mudou }) {
    let r = null, chave = '', propositais = false, linhas = [];
    const cria = (tag, classe, ...filhos) => { const e = document.createElement(tag); if (classe) e.className = classe; e.append(...filhos); return e; };
    const conta = (n, um, muitos) => `${n} ${n === 1 ? um : muitos}`;
    function linha(a) {
      const ref = [`${numero(a.valor)} ${a.un}`, a.original != null && `original ${numero(a.original)}`, a.riot != null && `Riot até ${numero(a.riot)}`].filter(Boolean).join(' · ');
      const b = cria('button', 'achado ' + tipoDe(a), cria('b', '', (a.modelo === 'principal' ? '' : a.modelo.replace(/^./u, x => x.toUpperCase()) + ' · ') + rotulo(a)), cria('span', 'q', `q ${a.quadro}`), cria('span', 'diz', a.diz), cria('small', '', ref));
      b.type = 'button'; b.title = [a.motivo && `De propósito: ${a.motivo}`, a.mais.length && `Também em ${a.mais.join(', ')}`, a.clipe ? 'Clique para ver neste clipe e quadro' : 'Nenhum clipe do grafo toca este arquivo'].filter(Boolean).join('\n');
      b.disabled = !a.clipe; b.onclick = () => abrir(a); linhas.push([a, b]); return b;
    }
    /* O laudo do servidor; null: há projeto, mas a varredura nunca rodou. Devolve quantos pedem atenção. */
    function ler(v) {
      const k = v ? [v.quando, v.velha, v.achados.length, v.lacunas.length].join() : 'nada'; r = v; if (k !== chave) { chave = k; montar(); }
      return v ? v.achados.filter(a => !a.motivo).length + v.lacunas.length : 0;
    }
    function montar() {
      linhas = []; if (!r) { lista.replaceChildren(cria('p', 'sub', 'A varredura ainda não rodou neste projeto. Ela roda no fim de ./f construir.')); mudou(); return; }
      const vivos = r.achados.filter(a => !a.motivo), D = vivos.filter(a => a.defeito), meus = r.achados.filter(a => a.motivo), quando = new Date(r.quando).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
      const cabeca = cria('p', 'sub', [D.length && conta(D.length, 'defeito', 'defeitos'), vivos.length > D.length && `${vivos.length - D.length} a conferir`, r.lacunas.length && conta(r.lacunas.length, 'não visto', 'não vistos')].filter(Boolean).join(', ') || 'Nada pendente', ` na varredura de ${quando}.`);
      if (r.velha) cabeca.append(' ', cria('strong', '', 'O pacote mudou depois dela: construa de novo para conferir.'));
      const todos = [cabeca, ...r.lacunas.map(x => cria('p', 'achado defeito', cria('b', '', 'Não visto'), cria('span', 'diz', x))), ...vivos.map(linha)];
      if (meus.length) {
        const d = cria('details', '', cria('summary', '', `${conta(meus.length, 'declarado', 'declarados')} de propósito no skin.toml`), ...meus.map(linha)); d.open = propositais;
        d.addEventListener('toggle', () => { if (propositais !== d.open) { propositais = d.open; mudou(); } }); todos.push(d);
      }
      lista.replaceChildren(...todos); mudou();
    }
    /* As marcas deste arquivo na régua, e a linha do quadro em que se está. Os de propósito só entram com a lista deles aberta. */
    const daqui = (modelo, arquivo) => r ? r.achados.filter(a => a.modelo === modelo && a.arquivo === arquivo && (propositais || !a.motivo)).map(a => ({ quadro: a.quadro, tipo: tipoDe(a) })) : [];
    function aqui(modelo, arquivo, quadro) {
      for (const [a, b] of linhas) { const deste = a.modelo === modelo && a.arquivo === arquivo, k = deste ? a.quadro === quadro ? 'agora' : 'deste' : ''; if (b.dataset.aqui !== k) b.dataset.aqui = k; }
    }
    return { ler, daqui, aqui };
  }
  window.Achados = { criar, texto, vistaDaFolha, FOLHA };
})();
