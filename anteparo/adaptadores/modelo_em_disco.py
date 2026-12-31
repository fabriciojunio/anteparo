"""O modelo inteiro em um JSON legível, sem pickle.

Abrir um pickle executa o que estiver dentro dele: um arquivo de modelo trocado
viraria execução de código no servidor. O escore é uma tabela de pontos, então
cabe em texto, e dá para revisar uma troca de versão num diff comum.

O arquivo leva o próprio SHA-256. Conteúdo que não bate é recusado.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from ..aplicacao.provisao import Hipoteses
from ..dominio.ancora import Ancora
from ..dominio.escore import Escore, Variavel
from ..dominio.perda_esperada import CriterioDeTransferencia

FORMATO = 2


class ModeloInvalido(RuntimeError):
    """O arquivo está incompleto, alterado ou em outro formato."""


@dataclass(frozen=True)
class Modelo:
    escore: Escore
    ancora: Ancora
    curva: np.ndarray
    """Chance acumulada de inadimplir: uma linha por mês, uma coluna por faixa."""
    consumo: float
    hipoteses: Hipoteses = Hipoteses()
    criterio: CriterioDeTransferencia = CriterioDeTransferencia()
    referencia: dict[str, dict[str, list[float]]] = field(default_factory=dict)
    ficha: dict = field(default_factory=dict)

    def como_dict(self) -> dict:
        return {
            "formato": FORMATO,
            "escore": asdict(self.escore),
            "ancora": {str(k): v for k, v in self.ancora.deslocamentos.items()},
            "curva": np.asarray(self.curva).round(8).tolist(),
            "consumo": self.consumo,
            "hipoteses": self.hipoteses.como_dict(),
            "criterio": self.criterio.como_dict(),
            "referencia": self.referencia,
            "ficha": self.ficha,
        }


def _resumo(conteudo: dict) -> str:
    texto = json.dumps(conteudo, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(texto.encode()).hexdigest()


def salvar(modelo: Modelo, arquivo: Path) -> Path:
    # Ida e volta pelo JSON: tupla vira lista antes do resumo, como na leitura.
    conteudo = json.loads(json.dumps(modelo.como_dict(), ensure_ascii=False))
    arquivo = Path(arquivo)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    texto = json.dumps({**conteudo, "sha256": _resumo(conteudo)}, ensure_ascii=False, indent=1)
    arquivo.write_text(texto + "\n", encoding="utf-8")
    return arquivo


def carregar(arquivo: Path) -> Modelo:
    try:
        d = json.loads(Path(arquivo).read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ModeloInvalido(f"{arquivo} não existe. Rode: anteparo treinar") from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ModeloInvalido(f"{arquivo} está ilegível") from exc
    if not isinstance(d, dict) or d.get("formato") != FORMATO:
        raise ModeloInvalido(f"{arquivo} não está no formato {FORMATO}")
    if _resumo({k: v for k, v in d.items() if k != "sha256"}) != d.get("sha256"):
        raise ModeloInvalido(f"{arquivo} não bate com o próprio SHA-256")
    try:
        e = d["escore"]
        return Modelo(
            escore=Escore(
                tuple(
                    Variavel(
                        v["nome"], tuple(v["cortes"]), tuple(v["woe"]), v["valor_de_informacao"]
                    )
                    for v in e["variaveis"]
                ),
                tuple(e["pesos"]),
                e["intercepto"],
            ),
            ancora=Ancora({int(k): v for k, v in d["ancora"].items()}),
            curva=np.array(d["curva"]),
            consumo=d["consumo"],
            hipoteses=Hipoteses(**d["hipoteses"]),
            criterio=CriterioDeTransferencia(**d["criterio"]),
            referencia=d["referencia"],
            ficha=d["ficha"],
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ModeloInvalido(f"{arquivo} tem campo ausente ou inválido") from exc
