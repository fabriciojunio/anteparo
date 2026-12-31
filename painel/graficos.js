// Formas de gráfico do painel. Só desenham: não sabem o que é produto ou renda.
// Todo texto entra por textContent. Os rótulos vêm de dado externo.

const SVG = 'http://www.w3.org/2000/svg';
const numero = new Intl.NumberFormat('pt-BR');
export const inteiro = (v) => numero.format(Math.round(v));
export const decimal = (v, casas = 2) =>
  v.toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas });
export const porcento = (v, casas = 0) => `${decimal(v * 100, casas)}%`;

export function criar(nome, atributos = {}, ...filhos) {
  const e = document.createElement(nome);
  return completar(e, atributos, filhos);
}

function desenhar(nome, atributos = {}, ...filhos) {
  return completar(document.createElementNS(SVG, nome), atributos, filhos);
}

function completar(e, atributos, filhos) {
  for (const [k, v] of Object.entries(atributos)) e.setAttribute(k, v);
  e.append(...filhos.map((f) => (typeof f === 'object' ? f : String(f))));
  return e;
}

export function escala([de, ate], [inicio, fim]) {
  const vao = ate - de || 1;
  return (v) => inicio + ((v - de) / vao) * (fim - inicio);
}

export function marcas(maximo, alvo = 4) {
  if (!(maximo > 0)) return [0, 1];
  const bruto = maximo / alvo;
  const base = 10 ** Math.floor(Math.log10(bruto));
  const passo = [1, 2, 2.5, 5, 10].map((m) => m * base).find((p) => p >= bruto);
  const saida = [];
  for (let i = 0; i * passo < maximo + passo * 0.999; i += 1) saida.push(Number((i * passo).toPrecision(12)));
  return saida;
}

export function moldura(alvo, { titulo, sub, series = [], colunas, linhas }) {
  const corpo = criar('div');
  alvo.replaceChildren(criar('h3', {}, titulo));
  if (sub) alvo.append(criar('p', { class: 'sub' }, sub));
  if (series.length > 1) {
    alvo.append(criar('ul', { class: 'legenda' }, ...series.map((s) =>
      criar('li', {}, criar('span', { class: `chave ${s.bola ? 'bola ' : ''}${s.classe}` }), s.nome))));
  }
  alvo.append(corpo, tabela(titulo, colunas, linhas));
  return corpo;
}

function tabela(titulo, colunas, linhas) {
  const cabeca = criar('tr', {}, ...colunas.map((c) => criar('th', { scope: 'col' }, c)));
  const corpo = linhas.map((l) => criar('tr', {}, ...l.map((c) => criar('td', {}, c ?? 'sem dado'))));
  return criar('details', {},
    criar('summary', {}, 'Ver os números em tabela'),
    criar('div', { class: 'rolagem', tabindex: '0', role: 'region', 'aria-label': `Tabela: ${titulo}` },
      criar('table', {}, criar('thead', {}, cabeca), criar('tbody', {}, ...corpo))));
}

function mostrarDica(x, y, titulo, itens) {
  const dica = document.getElementById('dica');
  dica.replaceChildren(criar('div', { class: 'titulo' }, titulo), ...itens.map((i) =>
    criar('div', {}, ...(i.classe ? [criar('span', { class: `chave ${i.classe}` })] : []), criar('strong', {}, i.valor), i.nome ?? '')));
  dica.hidden = false;
  const { width, height } = dica.getBoundingClientRect();
  dica.style.left = `${Math.max(8, Math.min(x + 14, innerWidth - width - 8))}px`;
  dica.style.top = `${Math.max(8, y - height - 14)}px`;
}

export function esconderDica() {
  document.getElementById('dica').hidden = true;
}

function ligarDica(e, conteudo) {
  const abrir = (x, y) => mostrarDica(x, y, ...conteudo());
  e.addEventListener('pointermove', (ev) => abrir(ev.clientX, ev.clientY));
  e.addEventListener('pointerleave', esconderDica);
  e.addEventListener('focus', () => {
    const r = e.getBoundingClientRect();
    abrir(r.left + r.width / 2, r.top);
  });
  e.addEventListener('blur', esconderDica);
}

const larguraDe = (alvo) => Math.max(280, Math.round(alvo.clientWidth || 600));

function tela(alvo, altura, rotulo) {
  const largura = larguraDe(alvo);
  const svg = desenhar('svg', { viewBox: `0 0 ${largura} ${altura}`, role: 'group', 'aria-label': rotulo });
  alvo.replaceChildren(svg);
  return { svg, largura };
}

// Tira marcas do eixo quando a tela é estreita demais para todas.
export function semSobrepor(indices, posicao, minimo = 38) {
  let ultima = -Infinity;
  return indices.filter((i) => {
    if (posicao(i) - ultima < minimo) return false;
    ultima = posicao(i);
    return true;
  });
}

// Linhas com faixa de incerteza opcional, nome no fim e leitura por posição.
export function linhas(alvo, { rotulo, x, series, formato, formatoX = String, teto, base = 0, altura = 260, margemFim = 92, marcasX }) {
  const { svg, largura } = tela(alvo, altura, rotulo);
  const m = { cima: 12, baixo: 28, lado: 48 };
  const maximo = teto ?? Math.max(...series.flatMap((s) => (s.alto ?? s.valores).filter((v) => v !== null)));
  const ys = marcas(maximo - base).map((v) => v + base);
  const ey = escala([base, ys.at(-1)], [altura - m.baixo, m.cima]);
  const ex = escala([0, x.length - 1], [m.lado, largura - margemFim]);
  for (const v of ys) {
    svg.append(
      desenhar('line', { class: 'grade', x1: m.lado, x2: largura - margemFim, y1: ey(v), y2: ey(v) }),
      desenhar('text', { class: 'eixo', x: m.lado - 8, y: ey(v) + 4, 'text-anchor': 'end' }, formato(v)));
  }
  for (const i of semSobrepor(marcasX ?? x.map((_, k) => k), ex)) {
    svg.append(desenhar('text', { class: 'eixo', x: ex(i), y: altura - 8, 'text-anchor': 'middle' }, formatoX(x[i])));
  }
  const fins = [];
  for (const s of series) {
    if (s.baixo) {
      const ida = s.alto.map((v, i) => `${ex(i)},${ey(v)}`);
      const volta = s.baixo.map((v, i) => `${ex(i)},${ey(v)}`).reverse();
      svg.append(desenhar('polygon', { class: `faixa ${s.classe}`, points: [...ida, ...volta].join(' ') }));
    }
    let caminho = '';
    s.valores.forEach((v, i) => {
      if (v === null) return;
      caminho += `${caminho && s.valores[i - 1] !== null ? 'L' : 'M'}${ex(i).toFixed(1)} ${ey(v).toFixed(1)}`;
    });
    svg.append(desenhar('path', { class: `linha ${s.classe}`, d: caminho }));
    const ultimo = s.valores.findLastIndex((v) => v !== null);
    if (s.nomeNoFim) fins.push({ s, i: ultimo, y: ey(s.valores[ultimo]) });
    svg.append(desenhar('circle', { class: `ponto ${s.classe}`, cx: ex(ultimo), cy: ey(s.valores[ultimo]), r: 4.5 }));
  }
  fins.sort((a, b) => a.y - b.y);
  fins.forEach((f, k) => {
    const y = k ? Math.max(f.y, fins[k - 1].usado + 15) : f.y;
    f.usado = y;
    svg.append(desenhar('text', { class: 'forte', x: ex(f.i) + 10, y: y + 4 }, f.s.nomeNoFim));
  });
  leituraPorPosicao(svg, { x, series, formato, formatoX, ex, ey, topo: m.cima, base: altura - m.baixo, inicio: m.lado, fim: largura - margemFim, rotulo });
}

function leituraPorPosicao(svg, o) {
  const guia = desenhar('line', { class: 'guia', y1: o.topo, y2: o.base, visibility: 'hidden' });
  const alvo = desenhar('rect', { class: 'alvo', x: o.inicio, y: o.topo, width: o.fim - o.inicio, height: o.base - o.topo, tabindex: 0, role: 'slider', 'aria-label': `${o.rotulo}. Use as setas para ler os valores`, 'aria-valuemin': 0, 'aria-valuemax': o.x.length - 1 });
  let atual = o.x.length - 1;
  const mostrar = (i, cx, cy) => {
    atual = Math.max(0, Math.min(o.x.length - 1, i));
    guia.setAttribute('x1', o.ex(atual));
    guia.setAttribute('x2', o.ex(atual));
    guia.setAttribute('visibility', 'visible');
    const itens = o.series.filter((s) => s.valores[atual] !== null)
      .map((s) => ({ classe: s.classe, nome: s.nome, valor: o.formato(s.valores[atual], true) }));
    alvo.setAttribute('aria-valuenow', atual);
    alvo.setAttribute('aria-valuetext', `${o.formatoX(o.x[atual])}: ${itens.map((i2) => `${i2.nome} ${i2.valor}`).join(', ')}`);
    mostrarDica(cx, cy, o.formatoX(o.x[atual], true), itens);
  };
  const noCentro = (i) => {
    const r = svg.getBoundingClientRect();
    const zoom = r.width / svg.viewBox.baseVal.width;
    mostrar(i, r.left + o.ex(Math.max(0, Math.min(o.x.length - 1, i))) * zoom, r.top + 40);
  };
  const fechar = () => { guia.setAttribute('visibility', 'hidden'); esconderDica(); };
  alvo.addEventListener('pointermove', (ev) => {
    const r = svg.getBoundingClientRect();
    const px = ((ev.clientX - r.left) / r.width) * svg.viewBox.baseVal.width;
    mostrar(Math.round(((px - o.inicio) / (o.fim - o.inicio)) * (o.x.length - 1)), ev.clientX, ev.clientY);
  });
  alvo.addEventListener('pointerleave', fechar);
  alvo.addEventListener('blur', fechar);
  alvo.addEventListener('focus', () => noCentro(atual));
  alvo.addEventListener('keydown', (ev) => {
    const passo = { ArrowRight: 1, ArrowLeft: -1, PageUp: 12, PageDown: -12 }[ev.key];
    if (!passo) return;
    ev.preventDefault();
    noCentro(atual + passo);
  });
  svg.append(guia, alvo);
}

const larguraDoNome = (largura) => Math.min(230, Math.round(largura * 0.42));

// O nome fica ao lado da barra. Se algum não couber, todos sobem para cima da barra:
// cortar o nome esconderia o que a barra mede.
export function lugarDoNome(nomes, largura) {
  const coluna = larguraDoNome(largura);
  const cabe = nomes.every((nome) => nome.length * 6.4 <= coluna - 12);
  return cabe ? { inicio: coluna, sobe: 0, x: coluna - 10, ancora: 'end' } : { inicio: 0, sobe: 20, x: 0, ancora: 'start' };
}

// Barras deitadas. `destaque` pinta uma e deixa as outras em cinza.
export function barras(alvo, { rotulo, itens, formato, detalhe, referencia }) {
  const lugar = lugarDoNome(itens.map((i) => i.nome), larguraDe(alvo));
  const { inicio } = lugar;
  const passo = 26 + lugar.sobe;
  const { svg, largura } = tela(alvo, itens.length * passo + (referencia ? 24 : 6), rotulo);
  const ex = escala([0, Math.max(...itens.map((i) => i.valor), referencia?.valor ?? 0)], [0, largura - inicio - 64]);
  itens.forEach((item, k) => {
    const topo = k * passo + (referencia ? 20 : 2);
    const y = topo + lugar.sobe;
    const w = Math.max(ex(item.valor), 1);
    const r = Math.min(4, w / 2);
    const linha = desenhar('g', {},
      desenhar('text', { class: 'forte', x: lugar.x, y: topo + 15, 'text-anchor': lugar.ancora }, item.nome),
      desenhar('path', { class: `barra ${item.classe ?? 's1'}`, d: `M${inicio} ${y + 3}h${w - r}a${r} ${r} 0 0 1 ${r} ${r}v${16 - 2 * r}a${r} ${r} 0 0 1 ${-r} ${r}h${-(w - r)}z` }),
      desenhar('text', { class: 'eixo', x: inicio + w + 8, y: y + 15 }, formato(item.valor)));
    const alcance = desenhar('rect', { class: 'alvo', x: 0, y: topo, width: largura, height: passo - 2, tabindex: 0, role: 'img', 'aria-label': `${item.nome}: ${formato(item.valor)}` });
    ligarDica(alcance, () => [item.nome, [{ valor: formato(item.valor), nome: '' }, ...(detalhe?.(item) ?? [])]]);
    linha.append(alcance);
    svg.append(linha);
  });
  if (referencia) {
    const x = inicio + ex(referencia.valor);
    svg.append(
      desenhar('line', { class: 'referencia', x1: x, x2: x, y1: 16, y2: itens.length * passo + 20 }),
      desenhar('text', { x, y: 11, 'text-anchor': 'middle' }, referencia.nome));
  }
}

// Duas medidas do mesmo item, ligadas por um traço.
export function halteres(alvo, { rotulo, itens, nomes, formato, maximo, larguraNome = 130 }) {
  const passo = 26;
  const { svg, largura } = tela(alvo, itens.length * passo + 28, rotulo);
  const inicio = Math.min(larguraNome, Math.round(largura * 0.36));
  const xs = marcas(maximo ?? Math.max(...itens.flatMap((i) => [i.a, i.b])));
  const ex = escala([0, xs.at(-1)], [inicio, largura - 20]);
  const fundo = itens.length * passo + 4;
  for (const v of xs) {
    svg.append(
      desenhar('line', { class: 'grade', x1: ex(v), x2: ex(v), y1: 0, y2: fundo }),
      desenhar('text', { class: 'eixo', x: ex(v), y: fundo + 18, 'text-anchor': 'middle' }, formato(v)));
  }
  itens.forEach((item, k) => {
    const y = k * passo + 14;
    const alcance = desenhar('rect', { class: 'alvo', x: 0, y: y - 12, width: largura, height: 24, tabindex: 0, role: 'img', 'aria-label': `${item.nome}: ${nomes[0]} ${formato(item.a, true)}, ${nomes[1]} ${formato(item.b, true)}` });
    ligarDica(alcance, () => [item.nome, [
      { classe: 's1', valor: formato(item.a, true), nome: nomes[0] },
      { classe: 's2', valor: formato(item.b, true), nome: nomes[1] }]]);
    svg.append(
      desenhar('text', { class: 'forte', x: inicio - 14, y: y + 4, 'text-anchor': 'end' }, item.nome),
      desenhar('line', { class: 'traco sq', x1: ex(item.a), x2: ex(item.b), y1: y, y2: y }),
      desenhar('circle', { class: 'ponto s1', cx: ex(item.a), cy: y, r: 6 }),
      desenhar('circle', { class: 'ponto s2', cx: ex(item.b), cy: y, r: 6 }),
      alcance);
  });
}

// Barras que saem do zero para os dois lados. Aumento e queda têm cor própria.
export function desvios(alvo, { rotulo, itens, formato, detalhe }) {
  const lugar = lugarDoNome(itens.map((i) => i.nome), larguraDe(alvo));
  const { inicio } = lugar;
  const passo = 28 + lugar.sobe;
  const { svg, largura } = tela(alvo, itens.length * passo + 4, rotulo);
  const folga = 58;
  const menor = Math.min(0, ...itens.map((i) => i.valor));
  const maior = Math.max(0, ...itens.map((i) => i.valor));
  const ex = escala([menor, maior], [inicio + (menor < 0 ? folga : 0), largura - folga]);
  itens.forEach((item, k) => {
    const topo = k * passo + 2;
    const y = topo + lugar.sobe;
    const w = Math.max(Math.abs(ex(item.valor) - ex(0)), 1);
    const r = Math.min(4, w / 2);
    const s = item.valor < 0 ? -1 : 1;
    const giro = s > 0 ? 1 : 0;
    const alcance = desenhar('rect', { class: 'alvo', x: 0, y: topo, width: largura, height: passo - 2, tabindex: 0, role: 'img', 'aria-label': `${item.nome}: ${formato(item.valor)}` });
    ligarDica(alcance, () => [item.nome, [{ valor: formato(item.valor), nome: '' }, ...(detalhe?.(item) ?? [])]]);
    svg.append(
      desenhar('text', { class: 'forte', x: lugar.x, y: topo + 16, 'text-anchor': lugar.ancora }, item.nome),
      desenhar('path', { class: `barra ${s > 0 ? 's2' : 's1'}`, d: `M${ex(0)} ${y + 4}h${s * (w - r)}a${r} ${r} 0 0 ${giro} ${s * r} ${r}v${16 - 2 * r}a${r} ${r} 0 0 ${giro} ${-s * r} ${r}h${-s * (w - r)}z` }),
      desenhar('text', { class: 'eixo', x: ex(item.valor) + s * 8, y: y + 16, 'text-anchor': s > 0 ? 'start' : 'end' }, formato(item.valor)),
      alcance);
  });
  // Com o nome em cima da barra, o eixo vira um traço por barra para não riscar o texto.
  const trechos = lugar.sobe ? itens.map((_, k) => [k * passo + lugar.sobe + 2, (k + 1) * passo]) : [[0, itens.length * passo + 2]];
  svg.append(...trechos.map(([y1, y2]) => desenhar('line', { class: 'zero', x1: ex(0), x2: ex(0), y1, y2 })));
}

// Dá espaço entre os rótulos sem tirar nenhum do lugar mais do que o preciso.
export function espalhar(alturas, minimo) {
  const ordem = alturas.map((y, i) => ({ y, i })).sort((a, b) => a.y - b.y);
  for (let k = 1; k < ordem.length; k += 1) ordem[k].y = Math.max(ordem[k].y, ordem[k - 1].y + minimo);
  const saida = [];
  for (const { y, i } of ordem) saida[i] = y;
  return saida;
}

// A régua de margem de rio: placa amarela, dentes a cada quarto de ponto, a água no nível
// de hoje e, à esquerda, o anteparo que a segura.
export function regua(alvo, { rotulo, teto, atual, enchentes, formato }) {
  const altura = 420;
  const largura = 300;
  const ey = escala([0, teto], [altura - 10, 26]);
  const placa = { x: 150, w: 62 };
  const parede = 12;
  const svg = desenhar('svg', { viewBox: `0 0 ${largura} ${altura}`, role: 'img', 'aria-label': rotulo, preserveAspectRatio: 'xMinYMax slice' });
  const nivel = ey(atual);
  const onda = () => {
    let d = `M${parede} ${nivel}`;
    for (let x = parede; x < 1500; x += 60) d += 'q15 -5 30 0t30 0';
    return d;
  };
  svg.append(
    desenhar('path', { class: 'agua', d: `${onda()}V${altura + 400}H${parede}z` }),
    desenhar('rect', { class: 'parede', x: parede - 10, y: nivel - 70, width: 10, height: altura + 400 }),
    desenhar('rect', { class: 'placa', x: placa.x, y: 0, width: placa.w, height: altura + 400 }));
  for (let v = 0; v < teto; v += 1) {
    const passo = (ey(v) - ey(v + 1)) / 4;
    const direita = v % 2 === 1;
    for (const k of [0, 2]) {
      svg.append(desenhar('rect', { class: 'dente', x: direita ? placa.x + placa.w - 20 : placa.x, y: ey(v) - (k + 1) * passo, width: 20, height: passo }));
    }
    svg.append(desenhar('text', { class: 'na-placa', x: direita ? placa.x + 14 : placa.x + 40, y: ey(v) - passo * 1.2, 'text-anchor': 'middle' }, v));
  }
  // O nível de hoje fica escrito acima da linha d'água, para a onda não cruzar o número.
  const alturas = espalhar(enchentes.map((e) => ey(e.valor) - (e.valor === atual ? 26 : 0)), 38);
  enchentes.forEach((e, i) => svg.append(
    desenhar('path', { class: 'enchente', fill: 'none', d: `M${placa.x} ${ey(e.valor)}L${placa.x - 14} ${alturas[i]}H${placa.x - 24}` }),
    desenhar('text', { x: placa.x - 30, y: alturas[i] - 1, 'text-anchor': 'end' }, formato(e.valor)),
    desenhar('text', { class: 'menor', x: placa.x - 30, y: alturas[i] + 15, 'text-anchor': 'end' }, e.nome)));
  svg.append(desenhar('path', { class: 'crista', d: onda() }));
  alvo.replaceChildren(svg);
}
