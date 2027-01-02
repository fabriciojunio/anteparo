"""O que está publicado precisa sair do modelo e do relatório que estão no repositório."""

import json
import re
from pathlib import Path

import pytest

from anteparo.adaptadores.modelo_em_disco import carregar
from anteparo.dominio import escore

RAIZ = Path(__file__).parents[1]
PAINEL = RAIZ / "painel"


@pytest.fixture(scope="module")
def relatorio():
    return json.loads((RAIZ / "resultados" / "relatorio.json").read_text("utf-8"))


@pytest.fixture(scope="module")
def dados():
    return json.loads((PAINEL / "dados.json").read_text("utf-8"))


def test_tabela_da_pagina_e_a_do_modelo(dados):
    modelo = carregar(RAIZ / "modelo" / "anteparo.json")
    assert dados["modelo"]["tabela_de_pontos"] == modelo.escore.tabela()


def test_conta_do_navegador_usa_as_constantes_do_dominio():
    ficha = (PAINEL / "ficha.js").read_text("utf-8")
    lidas = {n: float(v) for n, v in re.findall(r"const ([A-Z_]+) = (\d+);", ficha)}
    assert lidas == {
        "PONTOS_BASE": escore.PONTOS_BASE,
        "CHANCES_NA_BASE": escore.CHANCES_NA_BASE,
        "PONTOS_PARA_DOBRAR": escore.PONTOS_PARA_DOBRAR,
    }


def test_pagina_nao_chama_terceiros():
    html = (PAINEL / "index.html").read_text("utf-8")
    assert "default-src 'none'" in html or "default-src 'self'" in html
    assert not re.findall(r'(?:src|rel="stylesheet" href)="(?:https?:)?//', html)


def test_todo_lugar_usado_pelo_codigo_existe_na_pagina():
    html = (PAINEL / "index.html").read_text("utf-8")
    usados = set(re.findall(r"\$\('([\w-]+)'\)", (PAINEL / "painel.js").read_text("utf-8")))
    assert usados
    assert {u for u in usados if f'id="{u}"' not in html} == set()


def _br(valor, casas):
    return f"{valor:.{casas}f}".replace(".", ",")


def test_numeros_do_leiame_saem_do_relatorio(relatorio, dados):
    texto = (RAIZ / "README.md").read_text("utf-8")
    candidatos = relatorio["comparacao"]["candidatos"]
    familias = [p for p in dados["panorama"] if p["cliente"] == "PF"][-1]
    esperados = [
        *(_br(candidatos[c]["gini"], 3) for c in ("regra", "escore", "árvores")),
        *(_br(100 * e["cobertura"], 1) + "%" for e in relatorio["provisao"]["estagios"][:2]),
        *(_br(100 * c, 1) + "%" for c in relatorio["migracao"]["chance_12m"][:2]),
        _br(familias["inadimplencia"], 2) + "%",
        _br(relatorio["projecao"]["erro_do_modelo"], 2),
    ]
    assert [e for e in esperados if e not in texto] == []


def test_tabela_do_corte_e_a_que_foi_medida(relatorio):
    ficha = (RAIZ / "docs" / "ficha-do-modelo.md").read_text("utf-8")
    campos = ("maus_evitados", "bons_recusados", "inadimplencia_dos_aceitos")
    linhas = [
        " | ".join(_br(100 * c[k], 1) + "%" for k in campos)
        for c in relatorio["corte"]
        if c["parte"]
    ]
    assert len(linhas) == 3
    assert [x for x in linhas if x not in ficha.replace("**", "")] == []
    vinte = next(c for c in relatorio["corte"] if c["parte"] == 0.20)
    leiame = (RAIZ / "README.md").read_text("utf-8")
    assert [k for k in campos if _br(100 * vinte[k], 1) + "%" not in leiame] == []


def test_comparacao_dos_motores_e_a_que_foi_medida():
    medido = json.loads((RAIZ / "resultados" / "dois-motores.json").read_text("utf-8"))
    linhas = sum(m["linhas"] for m in medido["paridade"])
    diferencas = [
        m[c] for m in medido["paridade"] for c in ("so_no_spark", "so_no_dbt", "valores_diferentes")
    ]
    assert set(diferencas) == {0}
    esperados = [f"{linhas:,}".replace(",", ".")]
    esperados += [f"{s:g} s".replace(".", ",") for s in medido["segundos"].values()]
    for arquivo in ("README.md", "docs/adr/0008-segundo-motor-em-spark-e-delta.md"):
        texto = (RAIZ / arquivo).read_text("utf-8")
        assert [e for e in esperados if e not in texto] == [], arquivo
