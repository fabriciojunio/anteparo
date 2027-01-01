import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { chanceDosPontos, lerFaixa, somar } from './ficha.js';

const { modelo } = JSON.parse(readFileSync(new URL('dados.json', import.meta.url), 'utf8'));

test('600 pontos valem 20 chances contra 1, e 40 pontos dobram', () => {
  assert.ok(Math.abs(chanceDosPontos(600) - 1 / 21) < 1e-12);
  assert.ok(Math.abs(chanceDosPontos(640) - 1 / 41) < 1e-12);
});

test('mais pontos nunca aumentam o risco', () => {
  const chances = [300, 450, 600, 700].map(chanceDosPontos);
  assert.deepEqual([...chances].sort((a, b) => b - a), chances);
});

test('soma os pontos de cada resposta', () => {
  assert.equal(somar([70, 65, -5]), 130);
});

test('faixas saem em português, sem mudar o corte', () => {
  assert.equal(lerFaixa('limite', 'menos de 30000'), 'menos de 30 mil');
  assert.equal(lerFaixa('maior_atraso', 'menos de 1'), 'nenhum');
  assert.equal(lerFaixa('maior_atraso', 'de 1 até 2'), '1');
  assert.equal(lerFaixa('meses_em_atraso', '2 ou mais'), '2 ou mais');
  assert.match(lerFaixa('uso_do_limite', 'de 0.32 até 0.9'), /^32% a 90%$/);
});

test('toda faixa publicada tem leitura própria dentro da variável', () => {
  const vistas = new Set();
  for (const { variavel, faixa } of modelo.tabela_de_pontos) {
    const chave = `${variavel}: ${lerFaixa(variavel, faixa)}`;
    assert.ok(!vistas.has(chave), `repetida: ${chave}`);
    vistas.add(chave);
  }
});
