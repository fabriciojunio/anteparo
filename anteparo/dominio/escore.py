"""Escore de crédito em pontos, do jeito que um comitê consegue ler.

Cada variável é cortada em faixas, e cada faixa recebe o peso da evidência (WOE):
o logaritmo da razão entre a parte dos bons e a parte dos maus que caem ali. Uma
regressão logística junta as variáveis, e o resultado vira pontos inteiros. A
soma dos pontos de cada cliente é o escore, então a explicação é a própria conta.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

PONTOS_BASE = 600
CHANCES_NA_BASE = 20.0
PONTOS_PARA_DOBRAR = 40.0
_FATOR = PONTOS_PARA_DOBRAR / np.log(2)
_ORIGEM = PONTOS_BASE - _FATOR * np.log(CHANCES_NA_BASE)


@dataclass(frozen=True)
class Variavel:
    """Uma variável já cortada. `cortes` separa `len(cortes) + 1` faixas."""

    nome: str
    cortes: tuple[float, ...]
    woe: tuple[float, ...]
    valor_de_informacao: float

    def faixa(self, valores: np.ndarray) -> np.ndarray:
        return np.searchsorted(self.cortes, np.asarray(valores, dtype=float), side="right")

    def evidencia(self, valores: np.ndarray) -> np.ndarray:
        return np.asarray(self.woe)[self.faixa(valores)]

    def descrever(self, i: int) -> str:
        c = self.cortes
        if not c:
            return "qualquer valor"
        if i == 0:
            return f"menos de {c[0]:g}"
        if i == len(c):
            return f"{c[-1]:g} ou mais"
        return f"de {c[i - 1]:g} até {c[i]:g}"


def _woe(bons: np.ndarray, maus: np.ndarray) -> tuple[np.ndarray, float]:
    b, m = bons + 0.5, maus + 0.5
    pb, pm = b / b.sum(), m / m.sum()
    w = np.log(pb / pm)
    return w, float(((pb - pm) * w).sum())


def cortar(
    nome: str, valores: np.ndarray, mau: np.ndarray, faixas: int = 10, minimo: float = 0.03
) -> Variavel:
    """Corta por quantil e funde faixas até a evidência andar num sentido só.

    Sem isso, o cliente que melhora um pouco poderia perder pontos por cair numa
    faixa que o acaso deixou pior. Só o treino entra aqui.
    """
    v, y = np.asarray(valores, dtype=float), np.asarray(mau, dtype=float)
    if not np.isfinite(v).all():
        raise ValueError(f"{nome} tem valor ausente")
    cortes = [
        c for c in np.unique(np.quantile(v, np.linspace(0, 1, faixas + 1)[1:-1])) if c > v.min()
    ]
    # Variável de contagem concentra quase tudo no zero, e o quantil não corta.
    if len(np.unique(v)) <= faixas:
        cortes = list(np.unique(v)[1:])

    def contar(cs: list[float]) -> tuple[np.ndarray, np.ndarray]:
        i = np.searchsorted(cs, v, side="right")
        n = len(cs) + 1
        maus = np.bincount(i, weights=y, minlength=n)
        return np.bincount(i, minlength=n) - maus, maus

    sentido = np.sign(np.corrcoef(v, y)[0, 1]) if v.std() > 0 and y.std() > 0 else 1.0
    while cortes:
        bons, maus = contar(cortes)
        total, taxa = bons + maus, maus / np.maximum(bons + maus, 1)
        pequena = np.flatnonzero(total < minimo * len(v))
        fora = np.flatnonzero(np.diff(taxa) * sentido < 0)
        if pequena.size:
            i = int(pequena[0])
            cortes.pop(min(i, len(cortes) - 1) if i == 0 else i - 1)
        elif fora.size:
            cortes.pop(int(fora[0]))
        else:
            break
    w, iv = _woe(*contar(cortes))
    return Variavel(nome, tuple(map(float, cortes)), tuple(map(float, w)), iv)


@dataclass(frozen=True)
class Escore:
    variaveis: tuple[Variavel, ...]
    pesos: tuple[float, ...]
    intercepto: float

    def __post_init__(self) -> None:
        if len(self.variaveis) != len(self.pesos) or not self.variaveis:
            raise ValueError("cada variável precisa de um peso")

    @property
    def nomes(self) -> tuple[str, ...]:
        return tuple(v.nome for v in self.variaveis)

    def tabela(self) -> list[dict]:
        """Pontos de cada faixa. É o modelo inteiro, em uma página."""
        parcela = (_ORIGEM - _FATOR * self.intercepto) / len(self.variaveis)
        return [
            {
                "variavel": v.nome,
                "faixa": v.descrever(i),
                "pontos": round(parcela - _FATOR * peso * w),
            }
            for v, peso in zip(self.variaveis, self.pesos, strict=True)
            for i, w in enumerate(v.woe)
        ]

    def _pontos_por_variavel(self, x: dict[str, np.ndarray]) -> np.ndarray:
        parcela = (_ORIGEM - _FATOR * self.intercepto) / len(self.variaveis)
        return np.column_stack(
            [
                np.round(parcela - _FATOR * peso * v.evidencia(x[v.nome]))
                for v, peso in zip(self.variaveis, self.pesos, strict=True)
            ]
        )

    def pontuar(self, x: dict[str, np.ndarray]) -> np.ndarray:
        return self._pontos_por_variavel(x).sum(axis=1).astype(int)

    def chance(self, x: dict[str, np.ndarray]) -> np.ndarray:
        """Chance de atrasar no mês seguinte, calculada dos pontos inteiros.

        Sair dos pontos, e não da regressão, garante que o número da tela e o da
        tabela impressa são o mesmo.
        """
        return 1 / (1 + np.exp((self.pontuar(x) - _ORIGEM) / _FATOR))

    def motivos(self, x: dict[str, np.ndarray], quantos: int = 3) -> list[list[dict]]:
        """Onde cada cliente perdeu mais pontos em relação à melhor faixa."""
        pontos = self._pontos_por_variavel(x)
        parcela = (_ORIGEM - _FATOR * self.intercepto) / len(self.variaveis)
        melhor = np.array(
            [
                max(round(parcela - _FATOR * p * w) for w in v.woe)
                for v, p in zip(self.variaveis, self.pesos, strict=True)
            ]
        )
        perdidos = melhor - pontos
        saida = []
        for linha, perda in enumerate(perdidos):
            ordem = np.argsort(-perda, kind="stable")[:quantos]
            saida.append(
                [
                    {
                        "variavel": self.variaveis[j].nome,
                        "faixa": self.variaveis[j].descrever(
                            int(self.variaveis[j].faixa(x[self.variaveis[j].nome][[linha]])[0])
                        ),
                        "pontos_perdidos": int(perda[j]),
                    }
                    for j in ordem
                    if perda[j] > 0
                ]
            )
        return saida
