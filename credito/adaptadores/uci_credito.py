"""Base publica de inadimplencia de cartao de credito (UCI).

Yeh e Lien (2009), "The comparisons of data mining techniques for the
predictive accuracy of probability of default of credit card clients", Expert
Systems with Applications. 30.000 clientes de Taiwan, seis meses de historico,
alvo igual a inadimplencia no mes seguinte.

**Por que esta base e nao uma brasileira.** Nao existe base publica brasileira
de contrato a contrato com inadimplencia rotulada: o que o Banco Central
publica e agregado, e o SCR nao e aberto. Usar uma base real estrangeira e
preferivel a inventar uma brasileira, porque dado sintetico de credito tende a
ser separavel demais e faz qualquer modelo parecer bom. O que **nao** se pode
fazer e tirar conclusao sobre a carteira brasileira a partir dela, e isso esta
declarado no cartao do modelo.

**O que a base tem e o que ela nao tem.** Ela tem seis meses de atraso, fatura
e pagamento por cliente, o que permite construir atraso em dias e exposicao. Ela
**nao** tem data de originacao, prazo nem perda dado o descumprimento. Esses
tres sao reconstruidos com hipotese declarada em `montar_carteira`, e cada
hipotese esta marcada no codigo.
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

URL = (
    "https://archive.ics.uci.edu/ml/machine-learning-databases/00350/"
    "default%20of%20credit%20card%20clients.xls"
)

# PAY_0..PAY_6: -2 sem consumo, -1 pago em dia, 0 rotativo, 1..9 meses de atraso
COLUNAS_ATRASO = ["PAY_0", "PAY_2", "PAY_3", "PAY_4", "PAY_5", "PAY_6"]
COLUNAS_FATURA = [f"BILL_AMT{i}" for i in range(1, 7)]
COLUNAS_PAGAMENTO = [f"PAY_AMT{i}" for i in range(1, 7)]


@dataclass(frozen=True)
class ArquivoBruto:
    caminho: Path
    sha256: str
    bytes_: int

    def como_dict(self) -> dict:
        return {
            "arquivo": self.caminho.name,
            "sha256": self.sha256,
            "bytes": self.bytes_,
            "fonte": URL,
        }


def baixar(destino: Path, forcar: bool = False) -> ArquivoBruto:
    import urllib.request

    destino.mkdir(parents=True, exist_ok=True)
    alvo = destino / "uci_default_credit_card_clients.xls"
    if forcar or not alvo.exists():
        req = urllib.request.Request(
            URL, headers={"User-Agent": "Mozilla/5.0 (pesquisa academica)"}
        )
        with urllib.request.urlopen(req, timeout=180) as r, open(alvo, "wb") as f:
            f.write(r.read())
    h = hashlib.sha256(alvo.read_bytes()).hexdigest()
    return ArquivoBruto(alvo, h, alvo.stat().st_size)


def ler(caminho: Path) -> pd.DataFrame:
    """Le o XLS, que tem duas linhas de cabecalho."""
    df = pd.read_excel(caminho, header=1)
    df = df.rename(columns={"default payment next month": "inadimplente"})
    if "ID" in df.columns:
        df = df.drop(columns=["ID"])
    return df


def dias_de_atraso(df: pd.DataFrame) -> np.ndarray:
    """Converte o codigo PAY_0 do mes mais recente em dias de atraso.

    A base codifica atraso em MESES; o criterio de estagio da IFRS 9 e em
    DIAS. A conversao usa 30 dias por mes, que e a convencao comercial e a
    mesma que a norma usa ao falar em "30 dias de atraso".
    """
    meses = df["PAY_0"].clip(lower=0).to_numpy(dtype=float)
    return meses * 30.0


def exposicao(df: pd.DataFrame) -> np.ndarray:
    """EAD aproximada pela fatura mais recente, com piso em zero.

    Fatura negativa existe na base (credito a favor do cliente) e nao e
    exposicao: vira zero.
    """
    return np.maximum(df["BILL_AMT1"].to_numpy(dtype=float), 0.0)


def utilizacao(df: pd.DataFrame) -> np.ndarray:
    """Fatura sobre limite: a variavel mais previsiva de cartao."""
    limite = df["LIMIT_BAL"].to_numpy(dtype=float)
    return np.where(limite > 0, df["BILL_AMT1"].to_numpy(dtype=float) / limite, 0.0)


def montar_variaveis(df: pd.DataFrame) -> pd.DataFrame:
    """Variaveis derivadas, todas construidas so com informacao do passado.

    A base e um corte transversal com seis meses de historico; o alvo e o mes
    seguinte. Portanto nenhuma variavel aqui pode usar `inadimplente`, e
    nenhuma usa.
    """
    x = pd.DataFrame(index=df.index)
    x["limite"] = df["LIMIT_BAL"]
    x["idade"] = df["AGE"]
    x["sexo"] = df["SEX"]
    x["escolaridade"] = df["EDUCATION"].clip(1, 4)
    x["estado_civil"] = df["MARRIAGE"].clip(0, 3)

    atrasos = df[COLUNAS_ATRASO].clip(lower=0)
    x["atraso_atual"] = atrasos["PAY_0"]
    x["atraso_maximo_6m"] = atrasos.max(axis=1)
    x["meses_com_atraso_6m"] = (atrasos > 0).sum(axis=1)
    x["atraso_medio_6m"] = atrasos.mean(axis=1)
    # piora recente: o atraso de agora contra a media dos cinco anteriores
    x["piora_do_atraso"] = atrasos["PAY_0"] - atrasos[COLUNAS_ATRASO[1:]].mean(axis=1)

    fatura = df[COLUNAS_FATURA]
    pagamento = df[COLUNAS_PAGAMENTO]
    x["utilizacao"] = utilizacao(df)
    x["utilizacao_media_6m"] = fatura.mean(axis=1) / df["LIMIT_BAL"].replace(0, np.nan)
    x["fatura_atual"] = fatura["BILL_AMT1"]
    x["pagamento_atual"] = pagamento["PAY_AMT1"]
    # razao de pagamento: quanto da fatura o cliente de fato pagou
    x["razao_de_pagamento"] = np.where(
        fatura["BILL_AMT1"] > 0,
        pagamento["PAY_AMT1"] / fatura["BILL_AMT1"],
        1.0,
    )
    x["razao_de_pagamento"] = x["razao_de_pagamento"].clip(0, 2)
    x["meses_sem_pagar_6m"] = (pagamento <= 0).sum(axis=1)
    # tendencia da divida: fatura subindo e sinal classico de estresse
    x["tendencia_da_fatura"] = (
        fatura["BILL_AMT1"] - fatura["BILL_AMT6"]
    ) / df["LIMIT_BAL"].replace(0, np.nan)

    return x.replace([np.inf, -np.inf], np.nan).fillna(0.0)


@dataclass(frozen=True)
class HipotesesDeCarteira:
    """O que a base nao tem e precisou ser construido, com o motivo.

    Declarar isto e o que separa um exercicio honesto de um numero inventado.
    Os tres valores saem de faixa publicada e estao no cartao do modelo.
    """

    # 24 meses, nao 12. Cartao rotativo nao tem prazo contratual, entao a
    # IFRS 9 manda usar o periodo em que a instituicao fica exposta ao risco
    # (B5.5.39), que para rotativo e o horizonte comportamental. Com 12 meses
    # a PD vitalicia seria igual a de 12 meses e a classificacao em estagios
    # ficaria sem efeito sobre a provisao, o que esvazia o exercicio inteiro.
    prazo_meses: int = 24
    lgd_base: float = 0.65
    lgd_piso: float = 0.30
    lgd_teto: float = 0.90
    taxa_efetiva_anual: float = 0.18
    fonte_lgd: str = (
        "Cartao rotativo e credito sem garantia; a LGD de carteira sem "
        "colateral fica tipicamente entre 60% e 75%. O valor central de 65% "
        "e uma hipotese do trabalho, nao uma estimativa dos dados, porque a "
        "base nao traz recuperacao."
    )

    def como_dict(self) -> dict:
        return {
            "prazo_meses": self.prazo_meses,
            "lgd_base": self.lgd_base,
            "lgd_piso": self.lgd_piso,
            "lgd_teto": self.lgd_teto,
            "taxa_efetiva_anual": self.taxa_efetiva_anual,
            "fonte_lgd": self.fonte_lgd,
            "aviso": (
                "Prazo, LGD e taxa NAO sao estimados a partir da base: ela nao "
                "tem data de originacao, recuperacao nem prazo. Sao hipoteses "
                "declaradas, e a sensibilidade da provisao a elas esta medida "
                "no experimento 04."
            ),
        }


def lgd_por_perfil(
    x: pd.DataFrame, h: HipotesesDeCarteira = HipotesesDeCarteira()
) -> np.ndarray:
    """LGD modulada pela utilizacao do limite, dentro de piso e teto.

    A base nao permite estimar LGD. O que se pode fazer, e esta feito aqui, e
    deixar a LGD variar de forma monotona com uma variavel plausivel
    (utilizacao alta implica menos folga para recuperar) **dentro de uma faixa
    declarada**, e medir o quanto a provisao depende disso.
    """
    u = np.clip(x["utilizacao"].to_numpy(dtype=float), 0.0, 1.5) / 1.5
    bruto = h.lgd_piso + (h.lgd_teto - h.lgd_piso) * u
    # centraliza na base declarada, preservando a faixa
    desloc = h.lgd_base - float(np.mean(bruto))
    return np.clip(bruto + desloc, h.lgd_piso, h.lgd_teto)
