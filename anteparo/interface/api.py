"""API do escore: recebe seis meses de cartão e devolve pontos, motivos e provisão.

Só lê o modelo que está em disco. Não grava dado de cliente, não registra
conteúdo em log e não acessa a rede.

Subir localmente:
    anteparo servir
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import pandas as pd
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from ..adaptadores.contratos import ATRASOS, FATURAS, PAGAMENTOS, colunas, montar_variaveis
from ..adaptadores.modelo_em_disco import Modelo, carregar
from ..aplicacao.provisao import Carteira
from ..dominio.migracao import FAIXAS, faixas_de_atraso
from .protecao import CabecalhosERegistro, LimiteDePedidos, LimiteDeTamanho

MAIOR_VALOR = 100_000_000

Dinheiro = Annotated[float, Field(ge=0, le=MAIOR_VALOR, allow_inf_nan=False)]
Fatura = Annotated[float, Field(ge=-MAIOR_VALOR, le=MAIOR_VALOR, allow_inf_nan=False)]
Atraso = Annotated[StrictInt, Field(ge=-2, le=9)]


@dataclass(frozen=True)
class Configuracao:
    modelo: Path = Path("modelo/anteparo.json")
    por_minuto: int = 60
    tamanho_maximo: int = 256 * 1024
    mostrar_documentacao: bool = False

    @classmethod
    def do_ambiente(cls) -> Configuracao:
        return cls(
            modelo=Path(os.environ.get("ANTEPARO_MODELO", "modelo/anteparo.json")),
            por_minuto=int(os.environ.get("ANTEPARO_PEDIDOS_POR_MINUTO", "60")),
            mostrar_documentacao=os.environ.get("ANTEPARO_DOCS", "") == "1",
        )


class Cliente(BaseModel):
    """Seis meses, sempre do mais antigo para o mais recente."""

    model_config = ConfigDict(extra="forbid")

    limite: float = Field(gt=0, le=MAIOR_VALOR, allow_inf_nan=False)
    atrasos: list[Atraso] = Field(
        min_length=6, max_length=6, description="Meses de atraso. -2 é mês sem uso, -1 é pago."
    )
    faturas: list[Fatura] = Field(min_length=6, max_length=6)
    pagamentos: list[Dinheiro] = Field(min_length=6, max_length=6)


class Pedido(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clientes: list[Cliente] = Field(min_length=1, max_length=100)


class Motivo(BaseModel):
    variavel: str
    faixa: str
    pontos_perdidos: int


class Avaliacao(BaseModel):
    pontos: int
    situacao: str
    chance_12m: float = Field(description="Chance de chegar a 90 dias de atraso em um ano.")
    estagio: int
    exposicao: float
    provisao: float
    motivos: list[Motivo]


class Resposta(BaseModel):
    versao_do_modelo: str
    resultados: list[Avaliacao]


def _tabela(clientes: list[Cliente]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "LIMIT_BAL": c.limite,
                **dict(zip(ATRASOS, c.atrasos, strict=True)),
                **dict(zip(FATURAS, c.faturas, strict=True)),
                **dict(zip(PAGAMENTOS, c.pagamentos, strict=True)),
            }
            for c in clientes
        ]
    )


def avaliar(modelo: Modelo, clientes: list[Cliente]) -> list[Avaliacao]:
    tabela = _tabela(clientes)
    x = colunas(montar_variaveis(tabela))
    faixas = faixas_de_atraso(tabela[ATRASOS].clip(lower=0).to_numpy())
    carteira = Carteira.de_partes(
        modelo.escore.chance(x),
        faixas,
        tabela["LIMIT_BAL"].to_numpy(dtype=float),
        tabela[FATURAS[-1]].clip(lower=0).to_numpy(dtype=float),
        modelo.ancora,
        modelo.curva,
        modelo.consumo,
    )
    p = carteira.provisionar(modelo.hipoteses, modelo.criterio)
    motivos = modelo.escore.motivos(x)
    return [
        Avaliacao(
            pontos=int(pontos),
            situacao=FAIXAS[carteira.faixa[i]],
            chance_12m=round(float(carteira.chance_12m[i]), 4),
            estagio=int(p.estagio[i]),
            exposicao=round(float(p.exposicao[i]), 2),
            provisao=round(float(p.valor[i]), 2),
            motivos=[Motivo(**m) for m in motivos[i]],
        )
        for i, pontos in enumerate(modelo.escore.pontuar(x))
    ]


def criar_app(modelo: Modelo, configuracao: Configuracao | None = None) -> FastAPI:
    cfg = configuracao or Configuracao()
    versao = str(modelo.ficha.get("versao", "sem versão"))
    app = FastAPI(
        title="Anteparo",
        version=versao,
        docs_url="/docs" if cfg.mostrar_documentacao else None,
        redoc_url=None,
        openapi_url="/openapi.json" if cfg.mostrar_documentacao else None,
    )
    app.add_middleware(LimiteDeTamanho, maximo=cfg.tamanho_maximo)
    app.add_middleware(LimiteDePedidos, por_minuto=cfg.por_minuto)
    app.add_middleware(CabecalhosERegistro)

    @app.exception_handler(RequestValidationError)
    async def entrada_invalida(_: Request, exc: RequestValidationError) -> JSONResponse:
        # A resposta padrão devolve o valor recebido. Aqui volta só onde está o
        # erro, para dado de cliente não aparecer em log de quem chamou.
        campos = [
            {"campo": ".".join(str(p) for p in e["loc"][1:]) or "corpo", "problema": e["type"]}
            for e in exc.errors()[:20]
        ]
        return JSONResponse({"erro": "entrada inválida", "campos": campos}, 422)

    @app.exception_handler(Exception)
    async def falha(_: Request, __: Exception) -> JSONResponse:
        return JSONResponse({"erro": "falha interna"}, 500)

    @app.get("/health")
    def vivo() -> dict:
        return {"estado": "ok"}

    @app.get("/ready")
    def pronto() -> dict:
        return {"estado": "ok", "variaveis": len(modelo.escore.variaveis)}

    @app.get("/v1/modelo")
    def ficha() -> dict:
        return {
            "versao": versao,
            "ficha": modelo.ficha,
            "hipoteses": modelo.hipoteses.como_dict(),
            "criterio": modelo.criterio.como_dict(),
        }

    @app.get("/v1/tabela")
    def tabela() -> dict:
        return {"pontos": modelo.escore.tabela()}

    @app.post("/v1/pontuar")
    def pontuar(pedido: Pedido) -> Resposta:
        return Resposta(versao_do_modelo=versao, resultados=avaliar(modelo, pedido.clientes))

    return app


def app_do_ambiente() -> FastAPI:
    cfg = Configuracao.do_ambiente()
    return criar_app(carregar(cfg.modelo), cfg)
