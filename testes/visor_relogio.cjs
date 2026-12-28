// Chamado por visor_web.cjs. Lê os pontos que chegaram ao canvas, sem limpar as chaves.
module.exports = async ({ teste, confere, linha, cenas, gravador }) => {
  const perto = (a,b) => Math.abs(a - b) < 1e-7;
  async function par(modo) {
    const t = await linha(modo), { w, v, id } = t, [a,b] = cenas(w);
    b.total = 5; b.quadros = [0,1,2,3,4];
    Object.assign(b.metricas.get('tronco'), { valores:[1,2,3,4,5], n:5, max:5 });
    const curvas = gravador(), regua = gravador();
    id('curvas').getContext = () => curvas.g;
    id('regua').getContext = () => regua.g;
    id('faixas').clientWidth += 10; v.medirDoca();
    const {G,L} = v.larguras();
    function pintar() {
      curvas.zera(); regua.zera(); v.desenhar();
      return curvas.bolas.filter(z => z[2] === 4.5).map(z => (z[0] - G) / L);
    }
    return { ...t, a, b, pintar, regua, agulha: () => (regua.traco[0]?.[0] - G) / L };
  }
  await teste('relógio de dois ciclos na pausa', async () => {
    const { v, w, b, pintar, agulha } = await par('fase'), seg = v.paineis[1].modelo;
    v.tocar(true); v.pos = 3/8;
    const antes = pintar();
    confere(antes.length === 2 && antes.every(x => perto(x,3/8)) && seg.i === 1 && seg.fr === .875, 'seguidor fluido entre q1 e q2');
    v.tocar(false);
    const pausa = pintar();
    confere(pausa.length === 2 && perto(pausa[0],1/5) && perto(pausa[1],3/8) && seg.fr === 0, 'a agulha não mudou, mas a bola do seguidor voltou à amostra');
    w.malhas.length = 0;
    confere(!pintar().length && !w.malhas.length, 'repetir a pausa não repinta nem chama a malha');
    v.tocar(true); v.pos = 3.7/8; pintar(); v.tocar(false);
    const pontos = pintar();
    confere(perto(agulha(),3/8) && seg.i === 1 && perto(pontos[0],1/5) && v.quadroEm(b,v.pos) === 1, 'pausar alinha todos ao início do quadro do ativo');
    w.tecla('ArrowRight'); pintar();
    confere(perto(agulha(),4/8) && seg.i === 2, 'o passo muda um quadro do ativo e alinha o seguidor');
  });
  await teste('virada e lacunas', async () => {
    const { v, a, b, pintar, regua, agulha } = await par('ms'), seg = v.paineis[1].modelo;
    v.tocar(true); v.pos = 4.9999995/8; pintar();
    confere(v.quadroEm(b,v.pos) === 0 && seg.i === 0 && seg.fr === 0, 'na tolerância da virada q0 não ganha fração de q1');
    v.pos = 4.9/8;
    const fim = pintar();
    confere(fim.length === 1 && perto(fim[0],4/8) && seg.i === 4 && seg.fr === 0, 'ativo sem dado e seguidor na última pose, sem ponte para q0');
    v.pos = 5.75/8; pintar(); v.tocar(false); pintar();
    confere(perto(agulha(),5/8) && seg.i === 0 && seg.fr === 0, 'pausa conserva a volta do clipe curto');
    a.quadros = [0,2,4,7]; v.pos = 3/8;
    const bolas = pintar();
    confere(perto(agulha(),3/8) && bolas.some(x => perto(x,3/8)) && v.paineis[0].modelo.i === 1 &&
      regua.textos.some(([t]) => /pose.*2/i.test(t)), 'q3 mantém a medição e identifica a pose q2 no clipe esparso');
  });
  await teste('relógio da comparação e do palco', async () => {
    const arquivo = require.resolve('../forja/visor_web/comparar.js');
    const fonte = require('node:fs').readFileSync(arquivo, 'utf8');
    const janela = {};
    require('node:vm').runInNewContext(fonte.replace('function relogio(s)', 'window.ler = relogio; function relogio(s)'), {window:janela});
    for (const modo of ['fase','ms']) {
      const { v, a, b, pintar } = await par(modo);
      a.fps = 30; b.fps = 60;
      const esperado = modo === 'fase' ? [0,0,1,1,2,3,3,4] : [0,2,4,1,3,0,2,4];
      const mapa = janela.ler({ativo:a, referencia:b, modo});
      const bate = esperado.every((q,i) => {
        v.pos = (i + .75) / a.total; v.tocar(false); pintar();
        return mapa[i] === q && v.quadroEm(b,v.pos) === q && v.paineis[1].modelo.i === q;
      });
      confere(bate, 'ativo 30 Hz e seguidor 60 Hz em ' + modo + ' usam o mesmo instante na comparação e no palco');
    }
  });
};
