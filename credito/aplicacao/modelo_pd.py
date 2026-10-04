"""Modelo de probabilidade de descumprimento, com o baseline que o justifica.

**A regra do projeto:** nenhum modelo entra sem um comparador sem aprendizado
de maquina ao lado. O Relatorio de Economia Bancaria do Banco Central mostra
que menos da metade das instituicoes compara o modelo com uma alternativa
simples, e e justamente essa comparacao que diz se a complexidade esta pagando.

Tres candidatos, nesta ordem:

1. **regra de atraso** (sem modelo): a PD e a taxa historica de inadimplencia
   da faixa de atraso do cliente. E o que uma area de credito faria numa
   planilha, e e surpreendentemente dificil de bater;
2. **regressao logistica** sobre variaveis transformadas em WOE. E o padrao
   regulatorio, porque cada coeficiente e lido e defendido;
3. **gradiente impulsionado**, que costuma discriminar melhor e explicar pior.

O vencedor nao e o de maior AUC: e o que ganha **depois** de a calibracao e a
estabilidade entrarem na conta, porque a provisao usa a probabilidade como
numero, nao como ordem.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


# ----------------------------------------------------------------------- WOE


@dataclass
class TransformacaoWOE:
    """Peso da evidencia por faixa, com valor de informacao.

    WOE = ln(proporcao de bons / proporcao de maus) na faixa. Duas razoes de
    usar em credito, e nenhuma e estetica:

    - a relacao com o logito vira linear por construcao, entao a logistica
      capta nao linearidade sem perder a leitura do coeficiente;
    - a faixa absorve valor extremo e ausente sem imputacao, e credito e cheio
      dos dois.

    O ajuste e feito **somente no treino**. Aplicar faixas calculadas no
    conjunto inteiro e vazamento, e e um vazamento que nao aparece na metrica
    de treino.
    """

    n_faixas: int = 10
    minimo_por_faixa: int = 50
    suavizacao: float = 0.5
    bordas_: dict[str, np.ndarray] = field(default_factory=dict)
    woe_: dict[str, np.ndarray] = field(default_factory=dict)
    iv_: dict[str, float] = field(default_factory=dict)

    def ajustar(self, x: pd.DataFrame, y: np.ndarray) -> "TransformacaoWOE":
        y = np.asarray(y, dtype=float)
        total_mau, total_bom = y.sum(), (1 - y).sum()
        for col in x.columns:
            v = x[col].to_numpy(dtype=float)
            bordas = np.unique(
                np.quantile(v, np.linspace(0, 1, self.n_faixas + 1))
            )
            if len(bordas) < 3:
                bordas = np.array([-np.inf, np.median(v), np.inf])
            bordas[0], bordas[-1] = -np.inf, np.inf
            idx = np.clip(np.searchsorted(bordas, v, side="right") - 1, 0, len(bordas) - 2)

            woe = np.zeros(len(bordas) - 1)
            iv = 0.0
            for b in range(len(bordas) - 1):
                m = idx == b
                maus = y[m].sum() + self.suavizacao
                bons = (1 - y[m]).sum() + self.suavizacao
                pm = maus / (total_mau + self.suavizacao * (len(bordas) - 1))
                pb = bons / (total_bom + self.suavizacao * (len(bordas) - 1))
                woe[b] = np.log(pb / pm)
                iv += (pb - pm) * woe[b]
            self.bordas_[col] = bordas
            self.woe_[col] = woe
            self.iv_[col] = float(iv)
        return self

    def transformar(self, x: pd.DataFrame) -> pd.DataFrame:
        saida = pd.DataFrame(index=x.index)
        for col in x.columns:
            if col not in self.bordas_:
                continue
            bordas = self.bordas_[col]
            v = x[col].to_numpy(dtype=float)
            idx = np.clip(
                np.searchsorted(bordas, v, side="right") - 1, 0, len(bordas) - 2
            )
            saida[col] = self.woe_[col][idx]
        return saida

    def tabela_de_iv(self) -> pd.DataFrame:
        """Valor de informacao por variavel, com a leitura convencional.

        A faixa acima de 0,5 e rotulada "muito forte, conferir" e nao
        "vazamento". Em credito comportamental, historico de atraso tem IV
        alto por um motivo legitimo: quem atrasou tende a atrasar. Vazamento e
        outra coisa, e so se detecta olhando a ORIGEM da variavel, nao a
        magnitude do IV. A conferencia esta em `conferir_vazamento`.
        """
        def leitura(iv: float) -> str:
            if iv < 0.02:
                return "sem poder"
            if iv < 0.10:
                return "fraco"
            if iv < 0.30:
                return "medio"
            if iv < 0.50:
                return "forte"
            return "muito forte, conferir"

        return (
            pd.DataFrame(
                [
                    {"variavel": k, "iv": v, "leitura": leitura(v)}
                    for k, v in self.iv_.items()
                ]
            )
            .sort_values("iv", ascending=False)
            .reset_index(drop=True)
        )


def conferir_vazamento(
    x: pd.DataFrame, origem_das_variaveis: dict[str, str]
) -> list[dict]:
    """Conferencia de vazamento pela ORIGEM, nao pela magnitude.

    Uma variavel vaza quando usa informacao que so existe depois do desfecho,
    ou que o proprio desfecho determina. Isso nao se descobre olhando IV: um
    IV alto pode ser poder preditivo legitimo, e um vazamento sutil pode ter
    IV modesto. O que resolve e declarar de onde cada variavel vem e conferir
    a janela temporal de cada uma.
    """
    saida = []
    for col in x.columns:
        origem = origem_das_variaveis.get(col, "NAO DECLARADA")
        saida.append(
            {
                "variavel": col,
                "origem": origem,
                "anterior_ao_desfecho": origem != "NAO DECLARADA"
                and "posterior" not in origem.lower(),
                "declarada": origem != "NAO DECLARADA",
            }
        )
    return saida


# ------------------------------------------------------------------- baseline


@dataclass
class RegraDeAtraso:
    """Comparador sem aprendizado de maquina: PD media da faixa de atraso.

    Esta e a alternativa que uma area de credito montaria numa planilha. Se o
    modelo nao ganhar dela por margem relevante, a complexidade nao se paga.
    """

    faixas: tuple[float, ...] = (0, 1, 2, 3, 6)
    pd_por_faixa_: dict[int, float] = field(default_factory=dict)
    pd_global_: float = 0.0

    def _indice(self, atraso: np.ndarray) -> np.ndarray:
        return np.searchsorted(np.asarray(self.faixas), atraso, side="right") - 1

    def ajustar(self, atraso_meses: np.ndarray, y: np.ndarray) -> "RegraDeAtraso":
        y = np.asarray(y, dtype=float)
        self.pd_global_ = float(y.mean())
        idx = self._indice(np.asarray(atraso_meses, dtype=float))
        for b in range(len(self.faixas)):
            m = idx == b
            self.pd_por_faixa_[b] = float(y[m].mean()) if m.sum() >= 30 else self.pd_global_
        return self

    def prever(self, atraso_meses: np.ndarray) -> np.ndarray:
        idx = self._indice(np.asarray(atraso_meses, dtype=float))
        return np.array(
            [self.pd_por_faixa_.get(int(i), self.pd_global_) for i in idx]
        )


# --------------------------------------------------------- fatores prospectivos


@dataclass(frozen=True)
class CenarioMacro:
    """Sobreposicao prospectiva, que a IFRS 9 exige e quase ninguem documenta.

    A norma pede informacao **razoavel e sustentavel sobre o futuro**
    (B5.5.17), nao apenas o historico. Na pratica isso vira um fator que
    multiplica a PD por cenario, e uma media ponderada pelas probabilidades dos
    cenarios.

    O fator aqui e **declarado, nao estimado**: a base nao tem serie macro
    associada, e a API do Banco Central nao esta acessivel neste ambiente. O
    que o projeto entrega e a mecanica correta e a medida de quanto a provisao
    depende dela, nao uma previsao macro.
    """

    nome: str
    peso: float
    multiplicador_pd: float
    descricao: str = ""

    def como_dict(self) -> dict:
        return {
            "nome": self.nome,
            "peso": self.peso,
            "multiplicador_pd": self.multiplicador_pd,
            "descricao": self.descricao,
        }


CENARIOS_PADRAO = (
    CenarioMacro("base", 0.60, 1.00, "atividade e desemprego estaveis"),
    CenarioMacro("adverso", 0.30, 1.35, "desemprego sobe e renda cai"),
    CenarioMacro("otimista", 0.10, 0.85, "atividade acelera"),
)


def aplicar_cenarios(
    pd_base: np.ndarray, cenarios=CENARIOS_PADRAO
) -> tuple[np.ndarray, dict]:
    """PD ponderada pelos cenarios, com o detalhe de cada um.

    Os pesos precisam somar 1; se nao somarem, o resultado deixa de ser uma
    esperanca e vira um numero sem significado. A verificacao e explicita.
    """
    pesos = np.array([c.peso for c in cenarios], dtype=float)
    if not np.isclose(pesos.sum(), 1.0):
        raise ValueError(f"os pesos dos cenarios somam {pesos.sum():.4f}, nao 1")
    p = np.asarray(pd_base, dtype=float)
    por_cenario = {c.nome: np.clip(p * c.multiplicador_pd, 0.0, 1.0) for c in cenarios}
    ponderada = sum(c.peso * por_cenario[c.nome] for c in cenarios)
    detalhe = {
        "cenarios": [c.como_dict() for c in cenarios],
        "pd_media_por_cenario": {k: float(v.mean()) for k, v in por_cenario.items()},
        "pd_media_ponderada": float(np.mean(ponderada)),
        "efeito_da_sobreposicao": float(np.mean(ponderada) / max(np.mean(p), 1e-12)),
    }
    return np.clip(ponderada, 0.0, 1.0), detalhe
