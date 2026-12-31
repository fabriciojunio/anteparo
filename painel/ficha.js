// A conta do escore, a mesma de anteparo/dominio/escore.py.

const PONTOS_BASE = 600;
const CHANCES_NA_BASE = 20;
const PONTOS_PARA_DOBRAR = 40;
const FATOR = PONTOS_PARA_DOBRAR / Math.log(2);
const ORIGEM = PONTOS_BASE - FATOR * Math.log(CHANCES_NA_BASE);

export const somar = (pontos) => pontos.reduce((a, b) => a + b, 0);
export const chanceDosPontos = (pontos) => 1 / (1 + Math.exp((pontos - ORIGEM) / FATOR));

const PARTES = new Set(['uso_do_limite', 'uso_medio_do_limite', 'crescimento_da_fatura', 'pago_no_semestre']);
const DINHEIRO = new Set(['limite']);

function numero(nome, bruto) {
  const v = Number(bruto);
  if (PARTES.has(nome)) return `${(v * 100).toLocaleString('pt-BR', { maximumFractionDigits: 0 })}%`.replace(/^-0%$/, '0%');
  if (DINHEIRO.has(nome)) return `${(v / 1000).toLocaleString('pt-BR')} mil`;
  return v.toLocaleString('pt-BR');
}

// Contagem de meses não tem meio termo: "de 1 até 2" é um mês, "menos de 1" é nenhum.
export function lerFaixa(nome, faixa) {
  const [a, b] = faixa.match(/-?[\d.]+(?:e[+-]?\d+)?/g) ?? [];
  if (a === undefined) return faixa;
  const contagem = !PARTES.has(nome) && !DINHEIRO.has(nome);
  if (contagem && faixa.startsWith('menos') && Number(a) === 1) return 'nenhum';
  if (contagem && b !== undefined && Number(b) - Number(a) === 1) return numero(nome, a);
  if (faixa.startsWith('menos')) return `menos de ${numero(nome, a)}`;
  if (faixa.endsWith('ou mais')) return `${numero(nome, a)} ou mais`;
  return contagem ? `${numero(nome, a)} a ${numero(nome, Number(b) - 1)}` : `${numero(nome, a)} a ${numero(nome, b)}`;
}
