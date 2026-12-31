"""Séries econômicas do Banco Central (SGS), em um CSV só.

Cada código foi conferido no catálogo de dados abertos ou contra o valor
publicado. A API devolve no máximo dez anos por pedido nas séries diárias; as
daqui são mensais e vêm inteiras.
"""

from __future__ import annotations

import csv
import json
import os
import urllib.request
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

BASE = "https://api.bcb.gov.br/dados/serie/bcdata.sgs"
INICIO = "01/01/2012"
SERIES = {
    21082: "inadimplencia_total",
    21083: "inadimplencia_pj",
    21084: "inadimplencia_pf",
    21112: "inadimplencia_pf_livres",
    24369: "desemprego",
    4189: "selic_ano",
    433: "ipca_mes",
    29037: "endividamento_das_familias",
    29034: "comprometimento_de_renda",
}


class SerieInvalida(RuntimeError):
    """A resposta não tem o formato de série mensal esperado."""


def _abrir(url: str) -> bytes:
    pedido = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(pedido, timeout=60) as r:
        return r.read(5_000_000)


def baixar_serie(codigo: int, abrir: Callable[[str], bytes] = _abrir) -> list[tuple[str, float]]:
    """Pares de mês (AAAA-MM-01) e valor."""
    if codigo not in SERIES:
        raise ValueError(f"série desconhecida: {codigo}")
    texto = abrir(f"{BASE}.{codigo}/dados?formato=json&dataInicial={INICIO}")
    try:
        pontos = [
            (datetime.strptime(p["data"], "%d/%m/%Y").strftime("%Y-%m-01"), float(p["valor"]))
            for p in json.loads(texto)
        ]
    except (ValueError, KeyError, TypeError) as exc:
        raise SerieInvalida(f"resposta inesperada da série {codigo}") from exc
    if not pontos or len({m for m, _ in pontos}) != len(pontos):
        raise SerieInvalida(f"série {codigo} vazia ou com mês repetido")
    return pontos


def baixar(destino: Path, abrir: Callable[[str], bytes] = _abrir) -> dict[str, int]:
    """Grava `series.csv` e devolve quantos meses veio de cada uma."""
    dados = {codigo: baixar_serie(codigo, abrir) for codigo in SERIES}
    destino.mkdir(parents=True, exist_ok=True)
    parcial = destino / "series.parcial"
    with parcial.open("w", encoding="utf-8", newline="") as f:
        saida = csv.writer(f, lineterminator="\n")
        saida.writerow(["codigo", "nome", "mes", "valor"])
        for codigo, pontos in dados.items():
            saida.writerows([codigo, SERIES[codigo], mes, valor] for mes, valor in pontos)
    os.replace(parcial, destino / "series.csv")
    return {SERIES[codigo]: len(pontos) for codigo, pontos in dados.items()}
