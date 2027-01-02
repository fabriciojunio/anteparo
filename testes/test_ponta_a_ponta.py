"""Da amostra bruta até o painel e a API, com o dbt de verdade."""

import json
from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient

from anteparo import __version__
from anteparo.adaptadores import contratos as adaptador
from anteparo.interface import linha_de_comando as cli
from anteparo.interface.api import app_do_ambiente

DADOS = Path(__file__).parent / "dados"
ANALISES = Path(__file__).parents[1] / "analises"


@pytest.fixture(scope="module")
def pasta(tmp_path_factory):
    p = tmp_path_factory.mktemp("projeto")
    comando = ["transformar", "--base", str(p / "b.duckdb"), "--bronze", str(DADOS / "bronze")]
    assert cli.main([*comando, "--estados", "1"]) == 0
    return p


@pytest.fixture(scope="module")
def treinado(pasta, contratos):
    com_troca = pytest.MonkeyPatch()
    com_troca.setattr(adaptador, "baixar", lambda _: None)
    com_troca.setattr(adaptador, "ler", lambda _: contratos)
    argumentos = ["--modelo", str(pasta / "m.json")]
    r = ["--relatorio", str(pasta / "r.json"), "--base", str(pasta / "b.duckdb"), "--rodadas", "30"]
    assert cli.main(["treinar", *argumentos, *r]) == 0
    assert cli.main(["provisionar", *argumentos]) == 0
    yield pasta
    com_troca.undo()


def _um(pasta, sql):
    with duckdb.connect(str(pasta / "b.duckdb"), read_only=True) as c:
        return c.execute(sql).fetchall()[0][0]


def test_base_guarda_cada_real_da_amostra(pasta):
    origem = duckdb.sql(
        f"select sum(carteira_ativa) from '{(DADOS / 'bronze').as_posix()}/scrdata_*.parquet'"
    ).fetchall()[0][0]
    assert _um(pasta, "select sum(carteira_ativa) from ouro.fato_carteira") == pytest.approx(origem)
    assert _um(pasta, "select count(distinct mes) from ouro.fato_carteira") == 26


def test_relatorio_tem_tudo_que_a_pagina_mostra(treinado):
    r = json.loads((treinado / "r.json").read_text("utf-8"))
    assert {"comparacao", "corte", "justica", "migracao", "provisao", "projecao"} <= set(r)
    assert r["provisao"]["erro_se_usar_um_mes"] > 1
    assert r["projecao"]["meses_testados"] > 60


def test_painel_em_json_sem_numero_quebrado(treinado):
    saida = treinado / "dados.json"
    base = ["--base", str(treinado / "b.duckdb"), "--relatorio", str(treinado / "r.json")]
    assert cli.main(["painel", *base, "--saida", str(saida)]) == 0
    texto = saida.read_text("utf-8")
    assert "NaN" not in texto
    d = json.loads(texto)
    assert d["meses"] == 26
    assert {len(d["estados"]), len({r["ordem"] for r in d["renda"]})} == {1, 7}


def test_api_responde_com_o_modelo_treinado(treinado, cliente_bom, monkeypatch):
    monkeypatch.setenv("ANTEPARO_MODELO", str(treinado / "m.json"))
    r = TestClient(app_do_ambiente()).post("/v1/pontuar", json={"clientes": [cliente_bom]})
    assert r.status_code == 200
    assert r.json()["versao_do_modelo"] == __version__


def test_monitorar_avisa_pelo_codigo_de_saida(treinado, contratos, tmp_path, capsys):
    igual, outro = tmp_path / "igual.csv", tmp_path / "outro.csv"
    contratos.bruto.to_csv(igual, index=False)
    contratos.bruto.assign(PAY_0=3).to_csv(outro, index=False)
    m = ["--modelo", str(treinado / "m.json")]
    assert cli.main(["monitorar", *m, str(igual)]) == 0
    assert cli.main(["monitorar", *m, str(outro)]) == 2
    assert cli.main(["monitorar", *m, str(tmp_path / "nada.csv")]) == 1
    assert "não foi possível ler" in capsys.readouterr().err


@pytest.mark.parametrize("arquivo", sorted(ANALISES.glob("*.sql")), ids=lambda a: a.stem)
def test_analise_em_sql_roda_e_explica_a_pergunta(pasta, arquivo):
    texto = arquivo.read_text("utf-8")
    assert texto.startswith("-- Pergunta:")
    with duckdb.connect(str(pasta / "b.duckdb"), read_only=True) as c:
        resultado = c.execute(texto)
        assert len(resultado.description) >= 3
        assert resultado.fetchall()
