from datetime import date

import pytest

from anteparo.adaptadores import banco_central, contratos, series
from anteparo.interface import linha_de_comando as cli


@pytest.mark.parametrize(("texto", "anos"), [("2024", [2024]), ("2012-2014", [2012, 2013, 2014])])
def test_periodo(texto, anos):
    assert list(cli._anos(texto)) == anos


@pytest.mark.parametrize("texto", ["x", "2024-2020", "2020-2021-2022", ""])
def test_periodo_invalido(texto):
    with pytest.raises(SystemExit):
        cli.main(["carregar", "--anos", texto])


def test_carregar_passa_por_cada_ano(tmp_path, monkeypatch, capsys):
    vistos = []

    def baixar(self, ano):
        vistos.append(ano)
        return banco_central.Recibo(ano, "", 0, "", "", "", "", []), ano == 2025

    monkeypatch.setattr(banco_central.Bronze, "baixar", baixar)
    monkeypatch.setattr(series, "baixar", lambda _: {})
    monkeypatch.setattr(contratos, "baixar", lambda _: None)
    assert cli.main(["carregar", "--bronze", str(tmp_path), "--anos", "2025-2026"]) == 0
    assert vistos == [2025, 2026]
    assert "2026: 0 meses, sem mudança" in capsys.readouterr().out


def test_em_janeiro_o_ano_corrente_ainda_nao_existe(tmp_path, monkeypatch, capsys):
    este = date.today().year

    def baixar(self, ano):
        if ano == este:
            raise banco_central.AnoNaoPublicado(f"{ano}")
        return banco_central.Recibo(ano, "", 0, "", "", "", "", []), True

    monkeypatch.setattr(banco_central.Bronze, "baixar", baixar)
    monkeypatch.setattr(series, "baixar", lambda _: {})
    monkeypatch.setattr(contratos, "baixar", lambda _: None)
    argumentos = ["carregar", "--bronze", str(tmp_path), "--anos", f"{este - 1}-{este}"]
    assert cli.main(argumentos) == 0
    assert f"{este}: ainda não publicado" in capsys.readouterr().out


def test_ano_passado_faltando_e_erro(tmp_path, monkeypatch, capsys):
    def baixar(self, ano):
        raise banco_central.AnoNaoPublicado(f"{ano}: sem arquivo")

    monkeypatch.setattr(banco_central.Bronze, "baixar", baixar)
    assert cli.main(["carregar", "--bronze", str(tmp_path), "--anos", "2020"]) != 0
    assert "2020: sem arquivo" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("argumentos", "ajuda"),
    [
        (["provisionar", "--modelo", "nada.json"], "anteparo treinar"),
        (["painel", "--relatorio", "nada.json"], "anteparo treinar"),
    ],
)
def test_erro_diz_o_que_rodar(argumentos, ajuda, capsys, monkeypatch):
    monkeypatch.setattr(contratos, "baixar", lambda _: None)
    assert cli.main(argumentos) == 1
    assert ajuda in capsys.readouterr().err


def test_base_ausente_diz_o_que_rodar(tmp_path):
    from anteparo.adaptadores.base import Base, BaseAusente

    with pytest.raises(BaseAusente, match="anteparo transformar"):
        Base(tmp_path / "nada.duckdb").economia()


def test_servidor_nao_acredita_no_endereco_que_o_cliente_escreve(monkeypatch):
    import uvicorn

    visto = {}
    monkeypatch.setattr(uvicorn, "run", lambda *_, **k: visto.update(k))
    monkeypatch.setenv("ANTEPARO_MODELO", "x")
    assert cli.main(["servir"]) == 0
    assert visto["host"] == "127.0.0.1"
    assert visto["proxy_headers"] is False
    assert visto["server_header"] is False
