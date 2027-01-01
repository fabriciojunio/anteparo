"""Contratos de cartão com inadimplência marcada, da UCI.

Yeh e Lien (2009), 30 mil clientes de cartão de Taiwan em 2005, com seis meses
de atraso, fatura e pagamento. Licença CC BY 4.0.

Por que uma base estrangeira: o Banco Central publica a carteira brasileira só
agregada, e não existe base pública brasileira por contrato com o desfecho. A
escolha era usar uma real de outro país ou inventar uma brasileira. Dado
inventado sai separável demais e qualquer modelo parece bom.

O que ela prova é o método. Os números de risco daqui não valem para o Brasil.
"""

from __future__ import annotations

import hashlib
import io
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ..dominio.migracao import faixas_de_atraso

ENDERECO = (
    "https://archive.ics.uci.edu/ml/machine-learning-databases/00350/"
    "default%20of%20credit%20card%20clients.xls"
)
SHA256 = "30c6be3abd8dcfd3e6096c828bad8c2f011238620f5369220bd60cfc82700933"
LIMITE_DE_BYTES = 20_000_000
ARQUIVO = "uci_default_credit_card_clients.xls"
ALVO = "default payment next month"

# Do mês mais antigo (abril) ao mais recente (setembro).
ATRASOS = ["PAY_6", "PAY_5", "PAY_4", "PAY_3", "PAY_2", "PAY_0"]
FATURAS = [f"BILL_AMT{i}" for i in range(6, 0, -1)]
PAGAMENTOS = [f"PAY_AMT{i}" for i in range(6, 0, -1)]
SENSIVEIS = {"SEX": "sexo", "AGE": "idade", "EDUCATION": "escolaridade", "MARRIAGE": "estado_civil"}

# O código "1 mês de atraso" aparece 34 vezes em cinco meses e 3.667 vezes no
# último. A anotação mudou, e a passagem de agosto para setembro mede a mudança
# de código junto com a de risco. Só as quatro anteriores são comparáveis.
PASSAGENS_COMPARAVEIS = 4


class ContratosInvalidos(ValueError):
    pass


def baixar(destino: Path) -> Path:
    """Baixa uma vez e confere o conteúdo contra o SHA-256 conhecido."""
    destino.mkdir(parents=True, exist_ok=True)
    alvo = destino / ARQUIVO
    if not alvo.exists():
        with urllib.request.urlopen(ENDERECO, timeout=180) as r:
            conteudo = r.read(LIMITE_DE_BYTES + 1)
        conferir(conteudo)
        alvo.write_bytes(conteudo)
    return alvo


def conferir(conteudo: bytes) -> None:
    if len(conteudo) > LIMITE_DE_BYTES:
        raise ContratosInvalidos("arquivo maior que o esperado")
    if hashlib.sha256(conteudo).hexdigest() != SHA256:
        raise ContratosInvalidos("o arquivo da UCI mudou: confira antes de usar")


@dataclass(frozen=True)
class Contratos:
    """A base já separada no que cada etapa usa."""

    bruto: pd.DataFrame

    def __post_init__(self) -> None:
        faltam = {*ATRASOS, *FATURAS, *PAGAMENTOS, *SENSIVEIS, "LIMIT_BAL", ALVO} - set(self.bruto)
        if faltam:
            raise ContratosInvalidos(f"faltam colunas: {', '.join(sorted(faltam))}")
        if (self.bruto["LIMIT_BAL"] <= 0).any():
            raise ContratosInvalidos("há limite zerado ou negativo")

    def __len__(self) -> int:
        return len(self.bruto)

    @property
    def desfecho(self) -> np.ndarray:
        return self.bruto[ALVO].to_numpy(dtype=np.int64)

    @property
    def faixas(self) -> np.ndarray:
        """Faixa de atraso em cada mês, do mais antigo ao mais recente."""
        return faixas_de_atraso(self.bruto[ATRASOS].clip(lower=0).to_numpy())

    @property
    def faixas_comparaveis(self) -> np.ndarray:
        return self.faixas[:, : PASSAGENS_COMPARAVEIS + 1]

    @property
    def limite(self) -> np.ndarray:
        return self.bruto["LIMIT_BAL"].to_numpy(dtype=float)

    @property
    def saldo(self) -> np.ndarray:
        """Fatura atual. Negativa é crédito do cliente, não exposição do banco."""
        return np.maximum(self.bruto[FATURAS[-1]].to_numpy(dtype=float), 0.0)

    @property
    def grupos(self) -> pd.DataFrame:
        """Dados sensíveis, só para medir justiça. Não entram no modelo."""
        g = self.bruto
        return pd.DataFrame(
            {
                "sexo": g["SEX"].map({1: "homem", 2: "mulher"}),
                "idade": pd.cut(
                    g["AGE"],
                    [0, 29, 39, 49, 200],
                    labels=["até 29", "30 a 39", "40 a 49", "50 ou mais"],
                ).astype(str),
                "escolaridade": g["EDUCATION"]
                .map({1: "pós-graduação", 2: "graduação", 3: "ensino médio"})
                .fillna("outra"),
            }
        )

    @property
    def variaveis(self) -> pd.DataFrame:
        return montar_variaveis(self.bruto)

    @property
    def variaveis_com_sensiveis(self) -> pd.DataFrame:
        extra = self.bruto[list(SENSIVEIS)].rename(columns=SENSIVEIS)
        return pd.concat([self.variaveis, extra.astype(float)], axis=1)

    def consumo_ate_inadimplir(self, meses: int = 3) -> np.ndarray:
        """Quanto do limite livre foi usado por quem chegou a 90 dias.

        Serve para estimar a exposição no dia da inadimplência, que é maior que o
        saldo de hoje: antes de parar de pagar, a pessoa usa o cartão.
        """
        faixas, limite = self.faixas, self.limite
        fatura = self.bruto[FATURAS].to_numpy(dtype=float)
        partes = []
        for i in range(faixas.shape[1] - meses):
            livre = limite - fatura[:, i]
            m = (
                (faixas[:, i] == 0)
                & (faixas[:, i + 1 : i + meses + 1].max(axis=1) == 2)
                & (livre > 0.1 * limite)
            )
            partes.append((fatura[m, i + meses] - fatura[m, i]) / livre[m])
        return np.concatenate(partes)


def montar_variaveis(df: pd.DataFrame) -> pd.DataFrame:
    """Variáveis do escore, todas de meses anteriores ao desfecho."""
    atraso = df[ATRASOS].clip(lower=0)
    fatura, pago, limite = df[FATURAS], df[PAGAMENTOS], df["LIMIT_BAL"].astype(float)
    atual = fatura[FATURAS[-1]]
    x = pd.DataFrame(index=df.index)
    x["limite"] = limite
    x["atraso_atual"] = atraso[ATRASOS[-1]]
    x["maior_atraso"] = atraso.max(axis=1)
    x["meses_em_atraso"] = (atraso > 0).sum(axis=1)
    x["piora_do_atraso"] = atraso[ATRASOS[-1]] - atraso[ATRASOS[:-1]].mean(axis=1)
    x["uso_do_limite"] = atual / limite
    x["uso_medio_do_limite"] = fatura.mean(axis=1) / limite
    x["crescimento_da_fatura"] = (atual - fatura[FATURAS[0]]) / limite
    x["parte_paga_da_fatura"] = np.where(
        fatura[FATURAS[-2]] > 0, (pago[PAGAMENTOS[-1]] / fatura[FATURAS[-2]]).clip(0, 2), 1.0
    )
    x["pago_no_semestre"] = pago.sum(axis=1) / limite
    x["meses_sem_pagar"] = (pago <= 0).sum(axis=1)
    x["meses_sem_usar"] = (df[ATRASOS] == -2).sum(axis=1)
    return x.astype(float)


def colunas(x: pd.DataFrame) -> dict[str, np.ndarray]:
    """Formato que o escore recebe: um vetor por variável, sem pandas no domínio."""
    return {str(n): x[n].to_numpy(dtype=float) for n in x}


def ler(caminho: Path) -> Contratos:
    conteudo = caminho.read_bytes()
    conferir(conteudo)
    df = pd.read_excel(io.BytesIO(conteudo), header=1).drop(columns="ID")
    # 35 linhas são idênticas em todas as 24 colunas. Em dois lados da divisão
    # de treino e teste, a mesma pessoa vazaria o desfecho.
    return Contratos(df.drop_duplicates().reset_index(drop=True))
