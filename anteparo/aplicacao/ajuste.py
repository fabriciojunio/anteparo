"""Do dado bruto ao modelo pronto: escore, nível de 12 meses e referências."""

from __future__ import annotations

import numpy as np

from ..adaptadores.contratos import Contratos, colunas
from ..adaptadores.modelo_em_disco import Modelo
from ..dominio.ancora import Ancora
from ..dominio.discriminacao import distribuicao, leitura_do_psi, psi
from ..dominio.escore import Escore
from ..dominio.migracao import ABSORVENTE, FAIXAS, Migracao
from .provisao import Hipoteses

HORIZONTE = 60
"""Meses de curva guardados, para poder mudar a exposição sem treinar de novo."""


def montar_modelo(contratos: Contratos, escore: Escore, ficha: dict | None = None) -> Modelo:
    curva = Migracao.de_historico(contratos.faixas_comparaveis).chance_acumulada(HORIZONTE)
    x = colunas(contratos.variaveis)
    chance = escore.chance(x)
    pontos = escore.pontuar(x)
    cortes = np.unique(np.quantile(pontos, np.linspace(0, 1, 11)[1:-1]))
    referencia = {
        "pontos": {
            "cortes": cortes.astype(float).tolist(),
            "partes": distribuicao(pontos, cortes).tolist(),
        }
    }
    for v in escore.variaveis:
        referencia[v.nome] = {
            "cortes": list(v.cortes),
            "partes": distribuicao(x[v.nome], np.array(v.cortes)).tolist(),
        }
    return Modelo(
        escore=escore,
        ancora=Ancora.ajustar(chance, contratos.faixas[:, -1], curva[11]),
        curva=curva,
        consumo=float(np.clip(contratos.consumo_ate_inadimplir(), 0, 1).mean()),
        hipoteses=Hipoteses(),
        referencia=referencia,
        ficha=ficha or {},
    )


def monitorar(modelo: Modelo, x: dict[str, np.ndarray]) -> list[dict]:
    """Compara clientes novos com os do ajuste, no escore e em cada variável."""
    linhas = []
    for nome, r in modelo.referencia.items():
        valores = modelo.escore.pontuar(x) if nome == "pontos" else x[nome]
        indice = psi(np.array(r["partes"]), distribuicao(valores, np.array(r["cortes"])))
        linhas.append({"medida": nome, "psi": indice, "leitura": leitura_do_psi(indice)})
    return linhas


def conferir_no_tempo(contratos: Contratos, inicio: int = 2, meses: int = 2) -> list[dict]:
    """Estima a passagem nos primeiros meses e confere nos seguintes."""
    h = contratos.faixas_comparaveis
    if inicio + meses >= h.shape[1]:
        raise ValueError("não há meses comparáveis suficientes para conferir")
    previsto = Migracao.de_historico(h[:, : inicio + 1]).chance_acumulada(meses)[-1]
    saida = []
    for f in range(ABSORVENTE):
        m = h[:, inicio] == f
        chegou = (h[m, inicio + 1 : inicio + meses + 1] == ABSORVENTE).any(axis=1)
        saida.append(
            {
                "faixa": FAIXAS[f],
                "clientes": int(m.sum()),
                "previsto": float(previsto[f]),
                "observado": float(chegou.mean()),
            }
        )
    return saida
