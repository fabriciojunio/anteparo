"""Todos os números publicados, gerados de uma vez só e guardados em JSON."""

from __future__ import annotations

from dataclasses import asdict

import numpy as np
import pandas as pd

from ..adaptadores.contratos import Contratos
from ..adaptadores.modelo_em_disco import Modelo
from ..dominio.cenarios import da_historia
from ..dominio.discriminacao import calibracao, cortar_a_fila
from ..dominio.justica import por_grupo, resumir
from ..dominio.migracao import FAIXAS, Migracao, intervalo_da_chance, teste_de_memoria
from ..dominio.projecao import andar_para_frente, prever_adiante, sinais
from .ajuste import conferir_no_tempo
from .provisao import Carteira, ponderar, sensibilidade
from .treino import Resultado

HORIZONTE_DA_PROJECAO = 6
PIORES = 0.20
"""Parte dos clientes que uma equipe de cobrança conseguiria procurar."""
PARTES_RECUSADAS = (0.10, 0.20, 0.30)


def _justica(contratos: Contratos, r: Resultado) -> dict:
    p = r.previsto["escore"]
    limiar = float(np.quantile(p, 1 - PIORES))
    y, grupos = contratos.desfecho[r.lacrado], contratos.grupos.iloc[r.lacrado]
    return {n: resumir(por_grupo(y, p, grupos[n].to_numpy(), limiar)) for n in grupos}


def _cortes(y: np.ndarray, p: np.ndarray) -> list[dict]:
    linhas = [{"parte": k, **asdict(cortar_a_fila(y, p, k))} for k in PARTES_RECUSADAS]
    sem_corte = {"parte": 0.0, "recusados": 0.0, "maus_evitados": 0.0, "bons_recusados": 0.0}
    return [{**sem_corte, "inadimplencia_dos_aceitos": float(y.mean())}, *linhas]


def _migracao(contratos: Contratos, rodadas: int) -> dict:
    h = contratos.faixas_comparaveis
    m = Migracao.de_historico(h)
    menor, maior = intervalo_da_chance(h, 12, rodadas)
    return {
        "faixas": list(FAIXAS),
        "matriz": m.matriz.tolist(),
        "chance_12m": m.chance_acumulada(12)[-1].tolist(),
        "menor": menor.tolist(),
        "maior": maior.tolist(),
        "memoria": teste_de_memoria(h),
        "conferencia": conferir_no_tempo(contratos),
    }


def projetar(economia: pd.DataFrame) -> dict:
    taxa = economia["taxa"].to_numpy(dtype=float)
    x = sinais(taxa, economia["juros"].to_numpy(), economia["renda"].to_numpy())
    p = andar_para_frente(taxa, x, HORIZONTE_DA_PROJECAO)
    menor, maior = p.intervalo_do_ganho()
    meses = economia["mes"].dt.strftime("%Y-%m").to_numpy()
    return {
        "horizonte": HORIZONTE_DA_PROJECAO,
        "meses_testados": len(p.real),
        "erro_do_modelo": p.erro_do_modelo,
        "erro_do_palpite": p.erro_do_palpite,
        "ganho": p.ganho,
        "ganho_menor": menor,
        "ganho_maior": maior,
        "mes_base": str(meses[-1]),
        "taxa_atual": float(taxa[-1]),
        "previsao": prever_adiante(taxa, x, HORIZONTE_DA_PROJECAO),
        "serie": [
            {"mes": str(meses[i]), "real": float(a), "modelo": round(float(b), 3)}
            for i, a, b in zip(p.posicao, p.real, p.modelo, strict=True)
        ],
    }


def provisao_do_modelo(contratos: Contratos, modelo: Modelo, economia: pd.DataFrame) -> dict:
    h, criterio = modelo.hipoteses, modelo.criterio
    c = Carteira.montar(contratos, modelo.escore, modelo.ancora, modelo.curva, modelo.consumo)
    chance_do_mes = modelo.escore.chance(
        {n: contratos.variaveis[n].to_numpy(dtype=float) for n in modelo.escore.nomes}
    )
    em_dia = c.faixa == 0
    return {
        "estagios": c.provisionar(h, criterio).resumo(),
        **ponderar(c, da_historia(economia["taxa"].to_numpy(dtype=float)), h, criterio),
        "sensibilidade": sensibilidade(c, h, criterio),
        "hipoteses": h.como_dict(),
        "criterio": criterio.como_dict(),
        "consumo_do_limite": modelo.consumo,
        # Erro da primeira versão, guardado para não voltar: a chance do mês
        # seguinte era usada como se fosse a de doze meses.
        "erro_se_usar_um_mes": float(chance_do_mes[em_dia].mean() / c.chance_12m[em_dia].mean()),
    }


def montar(
    contratos: Contratos,
    resultado: Resultado,
    modelo: Modelo,
    economia: pd.DataFrame,
    rodadas: int = 1000,
) -> dict:
    real = contratos.desfecho[resultado.lacrado]
    return {
        "clientes": len(contratos),
        "comparacao": resultado.comparar(contratos.desfecho, rodadas),
        "calibracao": calibracao(real, resultado.previsto["escore"]).faixas,
        "corte": _cortes(real, resultado.previsto["escore"]),
        "tabela_de_pontos": resultado.escore.tabela(),
        "informacao": [
            {"variavel": v.nome, "valor": v.valor_de_informacao}
            for v in sorted(resultado.escore.variaveis, key=lambda v: -v.valor_de_informacao)
        ],
        "justica": _justica(contratos, resultado),
        "migracao": _migracao(contratos, rodadas),
        "provisao": provisao_do_modelo(contratos, modelo, economia),
        "projecao": projetar(economia),
    }
