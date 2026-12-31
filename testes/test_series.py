import json

import pytest

from anteparo.adaptadores.series import SERIES, SerieInvalida, baixar, baixar_serie


def _resposta(*pontos):
    return json.dumps([{"data": d, "valor": v} for d, v in pontos]).encode()


def test_grava_todas_em_um_arquivo(tmp_path):
    pedidos = []

    def abrir(url):
        pedidos.append(url)
        return _resposta(("01/01/2026", "8.36"), ("01/02/2026", "8.40"))

    assert baixar(tmp_path, abrir) == {nome: 2 for nome in SERIES.values()}
    linhas = (tmp_path / "series.csv").read_text("utf-8").splitlines()
    assert linhas[0] == "codigo,nome,mes,valor"
    assert linhas[1] == "21082,inadimplencia_total,2026-01-01,8.36"
    assert len(linhas) == 1 + 2 * len(SERIES)
    assert all(url.startswith("https://api.bcb.gov.br/") for url in pedidos)


@pytest.mark.parametrize(
    "corpo",
    [
        b"<html>",
        b"[]",
        b'{"erro": 1}',
        _resposta(("2026-01-01", "1")),
        _resposta(("01/01/2026", "")),
        _resposta(("01/01/2026", "1"), ("01/01/2026", "2")),
    ],
)
def test_resposta_estranha_nao_entra(tmp_path, corpo):
    with pytest.raises(SerieInvalida):
        baixar(tmp_path, lambda _: corpo)
    assert not (tmp_path / "series.csv").exists()


def test_codigo_desconhecido():
    with pytest.raises(ValueError, match="desconhecida"):
        baixar_serie(1)
