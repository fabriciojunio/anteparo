"""Dá para prever a inadimplência do país seis meses à frente?

A comparação é com o palpite mais simples: daqui a seis meses estará igual a
hoje. Cada previsão usa só o que já era conhecido na data, uma data por vez. Se
o modelo não ganha do palpite, o resultado é publicado assim mesmo.

O modelo prevê a mudança, não o nível, a partir de três coisas conhecidas no dia:
a mudança recente da própria inadimplência, a dos juros e a do peso das dívidas
na renda. São poucas de propósito: há 15 anos de meses, mas poucos ciclos.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Previsao:
    posicao: np.ndarray
    real: np.ndarray
    modelo: np.ndarray
    palpite: np.ndarray

    @staticmethod
    def _erro(real: np.ndarray, previsto: np.ndarray) -> float:
        return float(np.abs(real - previsto).mean())

    @property
    def erro_do_modelo(self) -> float:
        return self._erro(self.real, self.modelo)

    @property
    def erro_do_palpite(self) -> float:
        return self._erro(self.real, self.palpite)

    @property
    def ganho(self) -> float:
        """Quanto o erro cai com o modelo. Negativo quando o palpite é melhor."""
        return 1 - self.erro_do_modelo / self.erro_do_palpite

    def intervalo_do_ganho(
        self, bloco: int = 12, rodadas: int = 2000, semente: int = 7
    ) -> tuple[float, float]:
        """Intervalo de 95%, sorteando anos inteiros em vez de meses soltos.

        Previsões de meses vizinhos erram juntas. Sortear mês a mês trataria 96
        meses como 96 provas independentes, e o intervalo sairia estreito demais.
        """
        n = len(self.real)
        if n < 2 * bloco:
            raise ValueError("são precisos ao menos dois blocos")
        modelo, palpite = np.abs(self.real - self.modelo), np.abs(self.real - self.palpite)
        rng = np.random.default_rng(semente)
        inicios = rng.integers(0, n - bloco + 1, (rodadas, -(-n // bloco)))
        i = (inicios[:, :, None] + np.arange(bloco)).reshape(rodadas, -1)[:, :n]
        ganhos = 1 - modelo[i].mean(axis=1) / palpite[i].mean(axis=1)
        menor, maior = np.percentile(ganhos, [2.5, 97.5])
        return float(menor), float(maior)


def _ajustar(
    x: np.ndarray, y: np.ndarray, freio: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Mínimos quadrados com freio (ridge), em variáveis padronizadas."""
    media, escala = x.mean(axis=0), x.std(axis=0)
    escala = np.where(escala > 0, escala, 1.0)
    z = np.column_stack([np.ones(len(x)), (x - media) / escala])
    penal = freio * len(x) * np.eye(z.shape[1])
    penal[0, 0] = 0.0
    return np.linalg.solve(z.T @ z + penal, z.T @ y), media, escala


def sinais(taxa: np.ndarray, juros: np.ndarray, renda: np.ndarray, janela: int = 6) -> np.ndarray:
    """O que se sabe em cada mês. Linha com nulo é mês sem história suficiente.

    O peso das dívidas na renda sai um mês depois das outras séries. Entra com um
    mês de defasagem, que é o que estaria disponível no dia da previsão.
    """
    renda = np.concatenate([[np.nan], np.asarray(renda, dtype=float)[:-1]])

    def mudou(serie: np.ndarray, n: int) -> np.ndarray:
        s = np.asarray(serie, dtype=float)
        saida = np.full(len(s), np.nan)
        saida[n:] = s[n:] - s[:-n]
        return saida

    return np.column_stack([mudou(taxa, janela), mudou(juros, janela), mudou(renda, 12)])


def andar_para_frente(
    taxa: np.ndarray, x: np.ndarray, horizonte: int = 6, minimo: int = 60, freio: float = 0.1
) -> Previsao:
    """Refaz o modelo a cada mês, sem usar nada que ainda não tinha acontecido."""
    taxa, x = np.asarray(taxa, dtype=float), np.asarray(x, dtype=float)
    completa = np.isfinite(x).all(axis=1)
    posicoes, modelo = [], []
    for hoje in range(len(taxa) - horizonte):
        if not completa[hoje]:
            continue
        # A resposta de um mês só fica conhecida `horizonte` meses depois. O
        # último exemplo de treino é o que já tinha resposta hoje.
        passado = np.flatnonzero(completa[: max(hoje - horizonte + 1, 0)])
        if len(passado) < minimo:
            continue
        mudanca = taxa[passado + horizonte] - taxa[passado]
        coef, media, escala = _ajustar(x[passado], mudanca, freio)
        modelo.append(taxa[hoje] + coef[0] + ((x[hoje] - media) / escala) @ coef[1:])
        posicoes.append(hoje + horizonte)
    if not posicoes:
        raise ValueError("a série é curta demais para testar previsão")
    pos = np.array(posicoes)
    return Previsao(pos, taxa[pos], np.array(modelo), taxa[pos - horizonte])


def prever_adiante(
    taxa: np.ndarray, x: np.ndarray, horizonte: int = 6, freio: float = 0.1
) -> float:
    """Previsão a partir do último mês, que ainda não tem resposta."""
    taxa, x = np.asarray(taxa, dtype=float), np.asarray(x, dtype=float)
    if not np.isfinite(x[-1]).all():
        raise ValueError("falta dado no último mês")
    passado = np.flatnonzero(np.isfinite(x).all(axis=1)[:-horizonte])
    coef, media, escala = _ajustar(x[passado], taxa[passado + horizonte] - taxa[passado], freio)
    return float(taxa[-1] + coef[0] + ((x[-1] - media) / escala) @ coef[1:])
