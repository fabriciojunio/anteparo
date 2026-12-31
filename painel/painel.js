import { barras, criar, decimal, desvios, esconderDica, halteres, inteiro, linhas, moldura, porcento, regua } from './graficos.js';
import { chanceDosPontos, lerFaixa, somar } from './ficha.js';

const $ = (id) => document.getElementById(id);
const MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
const mesPorExtenso = (m) => `${MESES[Number(m.slice(5)) - 1]} de ${m.slice(0, 4)}`;
const MESES_INTEIROS = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
const mesNoTexto = (m) => `${MESES_INTEIROS[Number(m.slice(5)) - 1]} de ${m.slice(0, 4)}`;
const noEixo = (m, exato) => (exato ? mesPorExtenso(m) : m.slice(0, 4));
const janeiros = (meses, pular = 1) => meses.flatMap((m, i) => (m.endsWith('-01') && Number(m.slice(0, 4)) % pular === 0 ? [i] : []));
// Os dados já vêm em pontos percentuais.
const taxa = (v, exato) => `${decimal(v, exato || v % 1 ? (exato ? 2 : 1) : 0)}%`;
const trilhoes = (bi) => `R$ ${decimal(bi / 1000, 1)} tri`;
const sinal = (v, casas = 2) => `${v < 0 ? '−' : '+'}${decimal(Math.abs(v), casas)}`;
const de = (lista, cliente) => lista.filter((l) => l.cliente === cliente);
const VARIAVEIS = {
  limite: 'Limite do cartão',
  atraso_atual: 'Meses de atraso hoje',
  maior_atraso: 'Maior atraso no semestre',
  meses_em_atraso: 'Meses com atraso no semestre',
  uso_do_limite: 'Uso do limite no mês',
  uso_medio_do_limite: 'Uso médio do limite',
  crescimento_da_fatura: 'Crescimento da fatura no mês',
  pago_no_semestre: 'Parte da fatura paga no semestre',
  meses_sem_pagar: 'Meses sem pagar nada',
};

function abertura(d) {
  const pf = de(d.panorama, 'PF');
  const hoje = pf.at(-1);
  const minimo = pf.reduce((a, b) => (b.inadimplencia < a.inadimplencia ? b : a));
  const ultimos = Object.fromEntries(['PJ', 'Total'].map((c) => [c, de(d.panorama, c).at(-1)]));
  $('destaque').replaceChildren('De cada R$ 100 emprestados às famílias, ', criar('strong', {}, `R$ ${decimal(hoje.inadimplencia)}`), ' estão em atraso');
  $('destaque-nota').textContent = `É atraso acima de 90 dias, em ${mesNoTexto(hoje.mes)}. Desde ${mesNoTexto(pf[0].mes)}, quando a série começa, o nível nunca esteve tão alto.`;
  const totais = [
    ['Carteira do país', trilhoes(ultimos.Total.carteira_bi)],
    ['Famílias', trilhoes(hoje.carteira_bi)],
    ['Empresas em atraso', taxa(ultimos.PJ.inadimplencia, true)],
    ['Linhas lidas', `${decimal(d.linhas_na_base / 1e6, 1)} milhões`],
  ];
  $('totais').replaceChildren(...totais.map(([n, v]) => criar('div', {}, criar('dt', {}, n), criar('dd', {}, v))));
  $('base-de').textContent = mesNoTexto(hoje.mes);
  const marco = (l) => ({ valor: l.inadimplencia, nome: mesPorExtenso(l.mes) });
  regua($('regua'), {
    teto: 8, atual: hoje.inadimplencia, formato: (v) => taxa(v, true),
    enchentes: [hoje, pf[0], pf.find((l) => l.mes === '2024-10') ?? minimo, minimo].map(marco),
    rotulo: `Régua da inadimplência das famílias, de 0 a 8%. O nível de hoje é ${taxa(hoje.inadimplencia, true)}, e o menor foi ${taxa(minimo.inadimplencia, true)}, em ${mesPorExtenso(minimo.mes)}.`,
  });
}

function panorama(d) {
  const [pf, pj] = ['PF', 'PJ'].map((c) => de(d.panorama, c));
  const meses = pf.map((l) => l.mes);
  const series = [
    { nome: 'Famílias', classe: 's2', valores: pf.map((l) => l.inadimplencia), nomeNoFim: 'Famílias' },
    { nome: 'Empresas', classe: 's1', valores: pj.map((l) => l.inadimplencia), nomeNoFim: 'Empresas' },
  ];
  const corpo = moldura($('g-panorama'), {
    titulo: 'Para as famílias, é o ponto mais alto da série. Para as empresas, o pico foi em 2017',
    sub: 'Parte da carteira com atraso acima de 90 dias.',
    series,
    colunas: ['Mês', 'Famílias', 'Empresas'],
    linhas: meses.map((m, i) => [mesPorExtenso(m), ...series.map((s) => taxa(s.valores[i], true))]).reverse(),
  });
  linhas(corpo, { rotulo: 'Inadimplência por mês', x: meses, series, formato: taxa, formatoX: noEixo, marcasX: janeiros(meses, 2) });
}

function causas(d) {
  const itens = d.causas.map((c) => ({ ...c, nome: c.produto, valor: c.por_pagar_pior + c.por_crescer }));
  const total = itens.reduce((s, i) => s + i.valor, 0);
  const rural = itens.find((i) => i.nome === 'Rural');
  const corpo = moldura($('g-causas'), {
    titulo: `O crédito rural explica ${porcento(rural.valor / total)} da alta das famílias em dois anos`,
    sub: `A taxa subiu ${decimal(total, 1)} pontos desde outubro de 2024. Cada barra é a parte de um produto. O efeito de cada produto soma dois motivos: ele passou a atrasar mais, ou ganhou espaço na carteira.`,
    colunas: ['Produto', 'Total', 'Por atrasar mais', 'Por ganhar espaço'],
    linhas: itens.map((i) => [i.nome, sinal(i.valor), sinal(i.por_pagar_pior), sinal(i.por_crescer)]),
  });
  desvios(corpo, {
    rotulo: 'Pontos percentuais de cada produto na alta', itens: itens.slice(0, 8), formato: (v) => `${sinal(v)} pp`,
    detalhe: (i) => [{ valor: sinal(i.por_pagar_pior), nome: 'por atrasar mais' }, { valor: sinal(i.por_crescer), nome: 'por ganhar espaço' }],
  });
}

function produto(d, nome) {
  const lista = d.produtos.filter((p) => p.produto === nome);
  const meses = lista.map((l) => l.mes);
  const series = [{ nome, classe: 's2', valores: lista.map((l) => l.inadimplencia) }];
  const fim = lista.at(-1);
  const corpo = moldura($('g-produto'), {
    titulo: `${nome}: ${taxa(fim.inadimplencia, true)} em atraso`,
    sub: `Carteira de R$ ${inteiro(fim.carteira_bi)} bilhões, ${taxa(fim.parte, false)} do crédito das famílias.`,
    colunas: ['Mês', 'Em atraso', 'Carteira (R$ bi)'],
    linhas: lista.map((l) => [mesPorExtenso(l.mes), taxa(l.inadimplencia, true), decimal(l.carteira_bi, 1)]).reverse(),
  });
  linhas(corpo, { rotulo: `Inadimplência em ${nome}`, x: meses, series, formato: taxa, formatoX: noEixo, marcasX: janeiros(meses, 2), altura: 220, margemFim: 16 });
}

function renda(d) {
  const ano = $('ano').value;
  const medida = $('rural').value;
  const fim = d.renda.at(-1).ano;
  const valor = (l) => l[medida];
  const antes = new Map(d.renda.filter((l) => l.ano === ano).map((l) => [l.renda, l]));
  const itens = d.renda.filter((l) => l.ano === fim && antes.has(l.renda))
    .map((l) => ({ nome: l.renda, a: valor(antes.get(l.renda)), b: valor(l) }));
  const nomes = [ano, fim];
  const corpo = moldura($('g-renda'), {
    titulo: medida === 'inadimplencia' ? 'Quem ganha menos atrasa mais, e o topo da renda deixou de ser exceção' : 'Sem o crédito rural, o topo da renda sobe bem menos',
    sub: 'Por renda mensal, em salários mínimos. Fica fora quem não tem renda informada.',
    series: nomes.map((n, i) => ({ nome: n, classe: `s${i + 1}`, bola: true })),
    colunas: ['Renda', ...nomes],
    linhas: itens.map((i) => [i.nome, taxa(i.a, true), taxa(i.b, true)]),
  });
  halteres(corpo, { rotulo: 'Inadimplência por renda', itens, nomes, formato: taxa, maximo: 10 });
}

function estados(d) {
  const nomes = ['sem ajuste', 'com a mesma cesta de crédito'];
  const itens = d.estados.map((e) => ({ nome: e.estado, a: e.bruta, b: e.ajustada }));
  const corpo = moldura($('g-estados'), {
    titulo: 'Comparar estados sem ajustar engana',
    sub: 'Um estado com muito crédito imobiliário parece melhor do que é, porque esse crédito quase não atrasa. O ajuste calcula a taxa como se todos tivessem a mesma mistura de produtos.',
    series: nomes.map((n, i) => ({ nome: n[0].toUpperCase() + n.slice(1), classe: `s${i + 1}`, bola: true })),
    colunas: ['Estado', 'Sem ajuste', 'Com ajuste', 'Carteira (R$ bi)'],
    linhas: d.estados.map((e) => [e.estado, taxa(e.bruta, true), taxa(e.ajustada, true), decimal(e.carteira_bi, 1)]),
  });
  halteres(corpo, { rotulo: 'Inadimplência por estado', itens, nomes, formato: taxa, larguraNome: 160 });
}

function economia(d) {
  const e = d.economia;
  const meses = e.map((l) => l.mes);
  const coluna = (nome) => e.map((l) => l[nome]);
  const series = [
    { nome: 'Inadimplência', classe: 's2', valores: coluna('inadimplencia'), nomeNoFim: 'Atraso' },
    { nome: 'Selic ao ano', classe: 's1', valores: coluna('juros'), nomeNoFim: 'Selic' },
    { nome: 'Desemprego', classe: 's3', valores: coluna('desemprego'), nomeNoFim: 'Desemprego' },
  ];
  const corpo = moldura($('g-economia'), {
    titulo: 'O desemprego caiu e o atraso subiu',
    sub: 'Desta vez a alta acompanha os juros. Nos últimos anos, a mudança da Selic em 12 meses andou uns seis meses à frente da mudança do atraso. É coincidência de movimento, e não prova de causa.',
    series,
    colunas: ['Mês', ...series.map((s) => s.nome)],
    linhas: meses.map((m, i) => [mesPorExtenso(m), ...series.map((s) => (s.valores[i] === null ? null : taxa(s.valores[i], true)))]).reverse(),
  });
  linhas(corpo, { rotulo: 'Inadimplência, Selic e desemprego', x: meses, series, formato: taxa, formatoX: noEixo, marcasX: janeiros(meses, 2), altura: 280 });
}

function projecao(d) {
  const p = d.projecao;
  const meses = p.serie.map((l) => l.mes);
  const series = [
    { nome: 'O que aconteceu', classe: 's2', valores: p.serie.map((l) => l.real), nomeNoFim: 'Real' },
    { nome: 'Previsto seis meses antes', classe: 's1', valores: p.serie.map((l) => l.modelo), nomeNoFim: 'Previsto' },
  ];
  const diferenca = p.previsao - p.taxa_atual;
  const rumo = Math.abs(diferenca) < 0.1 ? 'ficar' : diferenca > 0 ? 'subir e chegar' : 'cair e ficar';
  const corpo = moldura($('g-projecao'), {
    titulo: `A previsão para daqui a seis meses é ${rumo} em ${decimal(p.previsao, 1)}%`,
    sub: `Cada ponto azul foi calculado só com o que se sabia seis meses antes. O erro médio foi de ${decimal(p.erro_do_modelo)} ponto, contra ${decimal(p.erro_do_palpite)} de quem repetisse o último valor. O ganho é incerto: pode ser quase nulo. Na alta de 2025 e 2026, a previsão ficou abaixo do real.`,
    series,
    colunas: ['Mês', 'Real', 'Previsto'],
    linhas: p.serie.map((l) => [mesPorExtenso(l.mes), taxa(l.real, true), taxa(l.modelo, true)]).reverse(),
  });
  linhas(corpo, { rotulo: 'Real e previsto', x: meses, series, formato: taxa, formatoX: noEixo, marcasX: janeiros(meses) });
}

function provisao(d) {
  const p = d.modelo.provisao;
  const total = p.estagios.find((e) => e.estagio === 'total');
  const nomes = { 'estágio 1': '1: em dia', 'estágio 2': '2: risco subiu', 'estágio 3': '3: não paga' };
  const itens = p.estagios.filter((e) => e !== total).map((e) => ({ ...e, nome: nomes[e.estagio], valor: e.cobertura }));
  const corpo = moldura($('g-estagios'), {
    titulo: `Guardar ${porcento(total.cobertura, 1)} do que está emprestado`,
    sub: 'Parte guardada em cada estágio da regra contábil IFRS 9, adotada no Brasil pela Resolução CMN 4.966.',
    colunas: ['Estágio', 'Contratos', 'Parte guardada'],
    linhas: p.estagios.map((e) => [e.estagio, inteiro(e.contratos), porcento(e.cobertura, 1)]),
  });
  barras(corpo, { rotulo: 'Parte guardada por estágio', itens, formato: (v) => porcento(v, 1), detalhe: (e) => [{ valor: inteiro(e.contratos), nome: 'contratos' }] });

  const ordem = p.cenarios.map((c) => ({ ...c, nome: c.cenario[0].toUpperCase() + c.cenario.slice(1), valor: c.cobertura }));
  const cenarios = moldura($('g-cenarios'), {
    titulo: 'E se a economia piorar?',
    sub: 'Os três cenários vêm da distância entre os meses bons e ruins desde 2012. A provisão final é a média deles, pelo peso.',
    colunas: ['Cenário', 'Peso', 'Parte guardada', 'No estágio 2'],
    linhas: ordem.map((c) => [c.nome, porcento(c.peso), porcento(c.cobertura, 1), porcento(c.parte_no_estagio_2)]),
  });
  barras(cenarios, { rotulo: 'Parte guardada por cenário', itens: ordem, formato: (v) => porcento(v, 1), detalhe: (c) => [{ valor: porcento(c.peso), nome: 'de peso' }, { valor: porcento(c.parte_no_estagio_2), nome: 'no estágio 2' }] });

  const h = p.hipoteses;
  const mudancas = p.sensibilidade.map((s) => ({ ...s, nome: `${s.hipotese[0].toUpperCase()}${s.hipotese.slice(1)}: ${s.valor}`, valor: s.variacao * 100 }))
    .sort((a, b) => b.valor - a.valor);
  const sensibilidade = moldura($('g-sensibilidade'), {
    titulo: 'O que mais muda a conta é o que a base não mede',
    sub: `A base pública não diz quanto se recupera na cobrança. O modelo supõe perda de ${porcento(h.lgd)}, ${h.meses_de_exposicao} meses de exposição e juros de ${porcento(h.juros_ao_ano)} ao ano. Aqui, uma suposição muda por vez.`,
    colunas: ['Suposição', 'Muda a provisão em'],
    linhas: mudancas.map((m) => [m.nome, `${sinal(m.valor, 0)}%`]),
  });
  desvios(sensibilidade, { rotulo: 'Mudança na provisão por suposição', itens: mudancas, formato: (v) => `${sinal(v, 0)}%` });
}

function ficha(d) {
  const porVariavel = Map.groupBy(d.modelo.tabela_de_pontos, (l) => l.variavel);
  const selecoes = [...porVariavel].map(([nome, faixas]) => {
    const melhor = faixas.reduce((a, b) => (b.pontos > a.pontos ? b : a));
    const opcoes = faixas.map((f) => {
      const o = criar('option', { value: f.pontos }, lerFaixa(nome, f.faixa));
      o.selected = f === melhor;
      return o;
    });
    const s = criar('select', { id: `f-${nome}` }, ...opcoes);
    $('campos').append(criar('label', {}, VARIAVEIS[nome], s));
    return s;
  });
  const { calibracao } = d.modelo;
  const media = calibracao.reduce((s, l) => s + l.clientes * l.observado, 0) / calibracao.reduce((s, l) => s + l.clientes, 0);
  const atualizar = () => {
    const pontos = somar(selecoes.map((s) => Number(s.value)));
    $('resultado').replaceChildren(
      criar('strong', {}, `${inteiro(pontos)} pontos`),
      criar('span', {}, `${porcento(chanceDosPontos(pontos), 1)} de chance de não pagar no mês seguinte. Na carteira toda, foram ${porcento(media)}.`));
  };
  $('ficha').addEventListener('change', atualizar);
  $('ficha').addEventListener('submit', (ev) => ev.preventDefault());
  atualizar();
}

function qualidade(d) {
  const { candidatos, diferencas, clientes_lacrados: lacrados } = d.modelo.comparacao;
  const nomes = { regra: 'Regra: só o atraso', escore: 'Escore em pontos', 'árvores': 'Árvores de decisão', 'árvores com dados sensíveis': 'Árvores + sexo e idade' };
  const itens = Object.entries(candidatos).map(([k, v]) => ({ ...v, nome: nomes[k], valor: v.gini, classe: k === 'escore' ? 's1' : 'sq' }));
  const perda = diferencas['árvores menos escore'];
  const corpo = moldura($('g-comparacao'), {
    titulo: 'O escore perde um pouco para as árvores, e fica',
    sub: `Gini em ${inteiro(lacrados)} clientes que nenhum modelo viu. As árvores ganham por ${decimal(perda.gini, 3)} (entre ${decimal(perda.menor, 3)} e ${decimal(perda.maior, 3)}). Em troca, o escore se explica em uma tabela.`,
    colunas: ['Modelo', 'Gini', 'KS', 'Brier'],
    linhas: itens.map((i) => [i.nome, decimal(i.gini, 3), decimal(i.ks, 3), decimal(i.brier, 3)]),
  });
  barras(corpo, { rotulo: 'Gini por modelo', itens, formato: (v) => decimal(v, 3), detalhe: (i) => [{ valor: decimal(i.ks, 3), nome: 'de KS' }] });

  const c = d.modelo.calibracao;
  const series = [
    { nome: 'Previsto', classe: 's1', valores: c.map((l) => l.previsto * 100), nomeNoFim: 'Previsto' },
    { nome: 'Aconteceu', classe: 's2', valores: c.map((l) => l.observado * 100), nomeNoFim: 'Aconteceu' },
  ];
  const calibracao = moldura($('g-calibracao'), {
    titulo: 'A chance prevista bate com a que aconteceu?',
    sub: 'Clientes lacrados em dez grupos, do menor risco ao maior.',
    series,
    colunas: ['Grupo', 'Clientes', 'Previsto', 'Aconteceu'],
    linhas: c.map((l, i) => [String(i + 1), inteiro(l.clientes), porcento(l.previsto, 1), porcento(l.observado, 1)]),
  });
  linhas(calibracao, { rotulo: 'Previsto e observado por grupo de risco', x: c.map((_, i) => i + 1), series, formato: taxa, formatoX: (v, exato) => (exato ? `Grupo ${v}` : String(v)), margemFim: 78, altura: 230 });
}

function grupos(d) {
  const { sexo, idade, escolaridade } = d.modelo.justica;
  const anos = (g) => (/^\d|^até/.test(g) ? `${g} anos` : g);
  const jovensPrimeiro = [...idade.grupos].sort((a, b) => b.grupo.startsWith('até') - a.grupo.startsWith('até'));
  const itens = [...sexo.grupos, ...jovensPrimeiro, ...escolaridade.grupos]
    .map((g) => ({ nome: anos(g.grupo)[0].toUpperCase() + anos(g.grupo).slice(1), a: g.sinalizados * 100, b: g.inadimplencia * 100, clientes: g.clientes, falsos: g.alarmes_falsos }));
  const nomes = ['sinalizados pelo escore', 'não pagaram'];
  const corpo = moldura($('g-grupos'), {
    titulo: 'O escore trata os grupos de forma parecida?',
    sub: 'O modelo não recebe nenhum destes dados. A conferência compara quantos ele sinaliza com quantos de fato não pagaram. O grupo "outra" em escolaridade é pequeno, e nele a medida oscila muito.',
    series: nomes.map((n, i) => ({ nome: n[0].toUpperCase() + n.slice(1), classe: `s${i + 1}`, bola: true })),
    colunas: ['Grupo', 'Clientes', 'Sinalizados', 'Não pagaram', 'Alarme falso'],
    linhas: itens.map((i) => [i.nome, inteiro(i.clientes), taxa(i.a, true), taxa(i.b, true), porcento(i.falsos, 1)]),
  });
  halteres(corpo, { rotulo: 'Sinalizados e inadimplentes por grupo', itens, nomes, formato: taxa });
}

function preencher(select, valores, atual) {
  select.replaceChildren(...valores.map((v) => {
    const o = criar('option', { value: v }, v);
    o.selected = v === atual;
    return o;
  }));
}

function montar(d) {
  const ultimo = d.produtos.at(-1).mes;
  const produtos = d.produtos.filter((p) => p.mes === ultimo).sort((a, b) => b.carteira_bi - a.carteira_bi).map((p) => p.produto);
  preencher($('produto'), produtos, 'Rural');
  const anos = [...new Set(d.renda.map((l) => l.ano))];
  preencher($('ano'), anos.slice(0, -1), '2024');
  ficha(d);
  const doProduto = () => produto(d, $('produto').value);
  const daRenda = () => renda(d);
  $('produto').addEventListener('change', doProduto);
  $('ano').addEventListener('change', daRenda);
  $('rural').addEventListener('change', daRenda);
  document.querySelectorAll('main section').forEach((s) => { s.hidden = false; });
  $('aviso').hidden = true;
  const desenharTudo = () => {
    panorama(d); causas(d); doProduto(); daRenda(); estados(d);
    economia(d); projecao(d); provisao(d); qualidade(d); grupos(d);
  };
  abertura(d);
  desenharTudo();
  let largura = innerWidth;
  let espera;
  addEventListener('resize', () => {
    if (innerWidth === largura) return;
    largura = innerWidth;
    clearTimeout(espera);
    espera = setTimeout(desenharTudo, 150);
  });
  addEventListener('scroll', esconderDica, { passive: true });
  // As seções nascem escondidas, então o navegador não achou a âncora sozinho.
  document.getElementById(location.hash.slice(1))?.scrollIntoView();
}

try {
  const resposta = await fetch('dados.json');
  if (!resposta.ok) throw new Error(`dados.json respondeu ${resposta.status}`);
  montar(await resposta.json());
} catch (erro) {
  console.error(erro);
  $('destaque').textContent = 'A inadimplência do Brasil e quanto guardar para ela';
  $('aviso').hidden = false;
  $('aviso').textContent = 'Não foi possível carregar os dados. Recarregue a página ou tente mais tarde.';
}
