import io
import json
import urllib.error
import zipfile

import duckdb
import pytest

from anteparo.adaptadores.banco_central import (
    CHAVES,
    VALORES,
    AnoNaoPublicado,
    Bronze,
    CargaRecusada,
    compactar,
)

CABECALHO = ";".join([*CHAVES, "origem", "indexador", "numero_de_operacoes", *VALORES])


def _linha(uf="SP", origem="Livre", operacoes="10", ativa="1.000,50", vencida="10,00"):
    chaves = f"2026-01-31;{uf};Bancário;PF;PF - Outros;PF - Micro;Rural;Custeio"
    return f"{chaves};{origem};Pré;{operacoes};{ativa};0,00;{vencida};{ativa};{vencida};0,00"


def _csv(*linhas):
    return "\n".join([CABECALHO, *linhas]).encode()


def _zip(itens):
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w") as z:
        for nome, conteudo in itens.items():
            z.writestr(nome, conteudo)
    return saida.getvalue()


class Resposta(io.BytesIO):
    def __init__(self, conteudo, **cabecalhos):
        super().__init__(conteudo)
        self.headers = {"ETag": "abc", "Content-Length": str(len(conteudo)), **cabecalhos}


def _bronze(tmp_path, conteudo, **cabecalhos):
    return Bronze(tmp_path / "b", lambda *_: Resposta(conteudo, **cabecalhos))


def test_soma_o_mes_e_separa_o_que_e_sigilo(tmp_path):
    csv = tmp_path / "scrdata_202601.csv"
    csv.write_bytes(_csv(_linha(), _linha(origem="Direcionado", operacoes="-1"), _linha(uf="RJ")))
    mes = compactar(csv, tmp_path / "m.parquet")
    assert (mes.linhas_na_origem, mes.linhas) == (3, 2)
    assert mes.carteira_ativa == 3001.5
    linha = duckdb.sql(
        f"select operacoes_abertas, grupos_sob_sigilo, carteira_ativa from '{(tmp_path / 'm.parquet').as_posix()}' where uf = 'SP'"
    ).fetchall()[0]
    assert linha == (10, 1, 2001.0)


def test_baixa_registra_e_guarda_so_o_parquet(tmp_path):
    b = _bronze(tmp_path, _zip({"scrdata_202601.csv": _csv(_linha())}))
    recibo, baixou = b.baixar(2026)
    assert baixou
    assert len(recibo.sha256) == 64
    assert b.manifesto()["2026"]["meses"][0]["nome"] == "scrdata_202601"
    assert sorted(p.name for p in b.pasta.iterdir()) == [
        "manifesto.json",
        "scrdata_202601.parquet",
    ]


def test_ano_sem_mudanca_nao_baixa_de_novo(tmp_path):
    b = _bronze(tmp_path, _zip({"scrdata_202601.csv": _csv(_linha())}))
    b.baixar(2026)

    def sem_mudanca(pedido, _):
        assert pedido.get_header("If-none-match") == "abc"
        raise urllib.error.HTTPError(pedido.full_url, 304, "", {}, None)

    b.abrir = sem_mudanca
    assert b.baixar(2026)[1] is False


def test_parquet_apagado_forca_baixar(tmp_path):
    b = _bronze(tmp_path, _zip({"scrdata_202601.csv": _csv(_linha())}))
    b.baixar(2026)
    (b.pasta / "scrdata_202601.parquet").unlink()
    assert b.baixar(2026)[1] is True


@pytest.mark.parametrize(
    "itens",
    [
        {"../../scrdata_202601.csv": b"x"},
        {"C:/scrdata_202601.csv": b"x"},
        {"scrdata_202613.csv": b"x"},
        {"scrdata_202501.csv": b"x"},
        {"leia.exe": b"x"},
        {},
    ],
)
def test_zip_com_conteudo_estranho_e_recusado(tmp_path, itens):
    b = _bronze(tmp_path, _zip(itens))
    with pytest.raises(CargaRecusada):
        b.baixar(2026)
    assert not b.caminho_do_manifesto.exists()


def test_transferencia_cortada_e_resposta_que_nao_e_zip(tmp_path):
    with pytest.raises(CargaRecusada, match="anunciou"):
        _bronze(tmp_path, _zip({"a": b"1"}), **{"Content-Length": "999999"}).baixar(2026)
    with pytest.raises(CargaRecusada, match="não é um zip"):
        _bronze(tmp_path, b"<html>manuten").baixar(2026)


def test_mes_sem_linha_e_recusado(tmp_path):
    with pytest.raises(CargaRecusada):
        _bronze(tmp_path, _zip({"scrdata_202601.csv": _csv()})).baixar(2026)


def test_ano_fora_do_periodo_e_erro_do_servidor(tmp_path):
    def fora_do_ar(pedido, _):
        raise urllib.error.HTTPError(pedido.full_url, 503, "", {}, None)

    b = Bronze(tmp_path, fora_do_ar)
    with pytest.raises(ValueError, match="fora do intervalo"):
        b.baixar(1999)
    with pytest.raises(urllib.error.HTTPError):
        b.baixar(2026)


def test_ano_que_a_origem_ainda_nao_tem(tmp_path):
    def nao_existe(pedido, _):
        raise urllib.error.HTTPError(pedido.full_url, 404, "", {}, None)

    with pytest.raises(AnoNaoPublicado, match="2027"):
        Bronze(tmp_path, nao_existe).baixar(2027)


def test_limite_do_zip(tmp_path, monkeypatch):
    monkeypatch.setattr("anteparo.adaptadores.banco_central.MAIOR_ZIP", 10)
    with pytest.raises(CargaRecusada, match="limite"):
        _bronze(tmp_path, b"x" * 100).baixar(2026)


def test_manifesto_e_legivel(tmp_path):
    b = _bronze(tmp_path, _zip({"scrdata_202601.csv": _csv(_linha())}))
    b.baixar(2026)
    m = json.loads(b.caminho_do_manifesto.read_text("utf-8"))["2026"]
    assert m["meses"][0]["carteira_ativa"] == 1000.5
