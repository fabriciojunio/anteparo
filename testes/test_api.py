import json
import logging

import pytest
from fastapi.testclient import TestClient

from anteparo.adaptadores.modelo_em_disco import salvar
from anteparo.interface.api import Configuracao, app_do_ambiente, criar_app


@pytest.fixture
def api(modelo):
    return TestClient(criar_app(modelo, Configuracao(por_minuto=10_000)))


def _pontuar(api, *clientes):
    r = api.post("/v1/pontuar", json={"clientes": list(clientes)})
    assert r.status_code == 200, r.text
    return r.json()["resultados"]


def test_bom_e_ruim_saem_em_lados_opostos(api, cliente_bom, cliente_ruim):
    bom, ruim = _pontuar(api, cliente_bom, cliente_ruim)
    assert bom["pontos"] > ruim["pontos"]
    assert bom["chance_12m"] < ruim["chance_12m"]
    assert (bom["situacao"], ruim["situacao"]) == ("em dia", "em atraso")
    assert ruim["estagio"] == 2
    assert "atraso_atual" in {m["variavel"] for m in ruim["motivos"]}


def test_noventa_dias_vai_para_o_estagio_3(api, cliente_ruim, modelo):
    r = _pontuar(api, {**cliente_ruim, "atrasos": [0, 0, 1, 2, 3, 4]})[0]
    assert (r["estagio"], r["chance_12m"], r["situacao"]) == (3, 1, "inadimplente")
    assert r["provisao"] == pytest.approx(modelo.hipoteses.lgd * r["exposicao"], abs=0.01)


def test_sozinho_ou_em_grupo_o_resultado_e_o_mesmo(api, cliente_bom, cliente_ruim):
    juntos = _pontuar(api, cliente_bom, cliente_ruim)
    assert _pontuar(api, cliente_bom) + _pontuar(api, cliente_ruim) == juntos


def test_mesmo_numero_da_carteira_e_da_api(api, contratos, modelo):
    """O cliente pontuado pela API recebe o que a rotina de provisão calcula."""
    from anteparo.adaptadores.contratos import ATRASOS, FATURAS, PAGAMENTOS
    from anteparo.aplicacao.provisao import Carteira

    c = Carteira.montar(contratos, modelo.escore, modelo.ancora, modelo.curva, modelo.consumo)
    p = c.provisionar(modelo.hipoteses, modelo.criterio)
    clientes = [
        {
            "limite": linha["LIMIT_BAL"],
            "atrasos": [int(linha[k]) for k in ATRASOS],
            "faturas": [linha[k] for k in FATURAS],
            "pagamentos": [linha[k] for k in PAGAMENTOS],
        }
        for linha in contratos.bruto.head(100).to_dict("records")
    ]
    for i, r in enumerate(_pontuar(api, *clientes)):
        assert r["provisao"] == pytest.approx(p.valor[i], abs=0.01)
        assert r["estagio"] == p.estagio[i]


def test_ficha_tabela_e_saude(api, modelo):
    assert api.get("/health").json() == {"estado": "ok"}
    assert api.get("/ready").json()["variaveis"] == len(modelo.escore.variaveis)
    assert api.get("/v1/modelo").json()["versao"] == "9.9.9"
    assert api.get("/v1/tabela").json() == {"pontos": modelo.escore.tabela()}


@pytest.mark.parametrize(
    "troca",
    [
        {"limite": 0},
        {"limite": -1},
        {"limite": "NaN"},
        {"limite": 1e12},
        {"atrasos": [0] * 5},
        {"atrasos": [0] * 7},
        {"atrasos": [0, 0, 0, 0, 0, 10]},
        {"atrasos": [0, 0, 0, 0, 0, 1.5]},
        {"atrasos": [0, 0, 0, 0, 0, True]},
        {"faturas": [1e12] * 6},
        {"pagamentos": [-1] * 6},
        {"faturas": None},
        {"sexo": "mulher"},
    ],
)
def test_entrada_invalida(api, cliente_bom, troca):
    r = api.post("/v1/pontuar", json={"clientes": [{**cliente_bom, **troca}]})
    assert r.status_code == 422


@pytest.mark.parametrize("corpo", [{}, {"clientes": []}, {"clientes": [{}] * 101}])
def test_lista_vazia_ou_grande_demais(api, corpo):
    assert api.post("/v1/pontuar", json=corpo).status_code == 422


def test_erro_nao_devolve_o_dado_do_cliente(api, cliente_bom):
    r = api.post("/v1/pontuar", json={"clientes": [{**cliente_bom, "limite": -987654}]})
    assert "987654" not in r.text
    assert r.json()["campos"][0]["campo"] == "clientes.0.limite"


def test_documentacao_so_quando_ligada(modelo):
    assert TestClient(criar_app(modelo)).get("/docs").status_code == 404
    aberta = TestClient(criar_app(modelo, Configuracao(mostrar_documentacao=True)))
    assert aberta.get("/openapi.json").status_code == 200


def test_sobe_com_a_configuracao_do_ambiente(tmp_path, modelo, monkeypatch):
    monkeypatch.setenv("ANTEPARO_MODELO", str(salvar(modelo, tmp_path / "m.json")))
    monkeypatch.setenv("ANTEPARO_PEDIDOS_POR_MINUTO", "5")
    assert TestClient(app_do_ambiente()).get("/ready").status_code == 200


def test_log_sem_dado_do_cliente(api, cliente_bom, caplog):
    with caplog.at_level(logging.INFO, "anteparo.api"):
        _pontuar(api, {**cliente_bom, "limite": 123_457})
    linha = json.loads(caplog.records[-1].message)
    assert (linha["metodo"], linha["status"]) == ("POST", 200)
    assert "123457" not in caplog.text


def test_api_sobe_sem_as_bibliotecas_de_treino():
    """Menos biblioteca na imagem é menos falha para corrigir às pressas."""
    import subprocess
    import sys

    codigo = (
        "import sys, anteparo.interface.api; "
        "sys.exit(any(m in sys.modules for m in ('sklearn', 'duckdb', 'dbt', 'scipy')))"
    )
    assert subprocess.run([sys.executable, "-c", codigo], check=False).returncode == 0
