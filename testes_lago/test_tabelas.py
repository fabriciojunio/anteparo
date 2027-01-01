"""Gravação de verdade em Delta: repetir, revisar e recusar."""

import shutil

import duckdb
import pytest
from conftest import AMOSTRA, grava

from lago import paridade
from lago.__main__ import main
from lago.carga import arquivos, montar
from lago.qualidade import DadoRecusado
from lago.tabelas import Lago

pytestmark = grava


@pytest.fixture(scope="module")
def cheio(spark, tmp_path_factory):
    lago = Lago(spark, tmp_path_factory.mktemp("lago"))
    resumo = montar(spark, AMOSTRA, lago, estados=1)
    assert (resumo.meses, resumo.linhas) == (26, 120_624)
    return lago


def _total(lago):
    return lago.ler("ouro.fato_carteira").groupBy().sum("carteira_ativa").first()[0]


def test_gravado_bate_com_o_dbt(cheio, base_do_dbt):
    for mart in paridade.MARTS:
        assert paridade.comparar(mart, cheio.ler(f"marts.{mart}"), base_do_dbt).igual


def test_rodar_o_mesmo_mes_de_novo_nao_duplica(spark, cheio):
    linhas, total = cheio.ler("ouro.fato_carteira").count(), _total(cheio)
    montar(spark, AMOSTRA, cheio, meses=["202610"], estados=1)
    assert cheio.ler("ouro.fato_carteira").count() == linhas
    assert _total(cheio) == pytest.approx(total)


def test_mes_a_mes_chega_ao_mesmo_lugar(spark, cheio, tmp_path):
    aos_poucos = Lago(spark, tmp_path / "lago")
    todos = [a[-14:-8] for a in arquivos(AMOSTRA)]
    for pedaco in (todos[:20], todos[20:25], todos[25:]):
        montar(spark, AMOSTRA, aos_poucos, meses=pedaco, estados=1)
    for tabela in ("ouro.fato_carteira", "marts.panorama_mes", "marts.uf_mes"):
        a, b = aos_poucos.ler(tabela), cheio.ler(tabela)
        assert a.count() == b.count()
    assert _total(aos_poucos) == pytest.approx(_total(cheio))


def test_mes_revisado_troca_o_valor_antigo(spark, tmp_path):
    bronze = tmp_path / "bronze"
    bronze.mkdir()
    for mes in ("202609", "202610"):
        shutil.copy(AMOSTRA / f"scrdata_{mes}.parquet", bronze)
    lago = Lago(spark, tmp_path / "lago")
    montar(spark, bronze, lago, estados=1)
    antes = {
        r.mes: r.carteira for r in lago.ler("marts.panorama_mes").where("cliente='Total'").collect()
    }

    alvo = bronze / "scrdata_202610.parquet"
    duckdb.sql(
        f"copy (select * replace (carteira_ativa * 2 as carteira_ativa) "
        f"from '{(AMOSTRA / alvo.name).as_posix()}') to '{alvo.as_posix()}' (format parquet)"
    )
    montar(spark, bronze, lago, meses=["202610"], estados=1)
    depois = {
        r.mes: r.carteira for r in lago.ler("marts.panorama_mes").where("cliente='Total'").collect()
    }

    setembro, outubro = sorted(antes)
    assert depois[setembro] == pytest.approx(antes[setembro])
    assert depois[outubro] == pytest.approx(2 * antes[outubro])
    # A versão antiga continua consultável.
    velha = spark.read.format("delta").option("versionAsOf", 0)
    assert velha.load(lago.caminho("marts.panorama_mes")).count() == len(antes) * 3


def test_dado_ruim_nao_chega_a_ser_gravado(spark, tmp_path):
    lago = Lago(spark, tmp_path / "lago")
    with pytest.raises(DadoRecusado, match="27 estado"):
        montar(spark, AMOSTRA, lago, meses=["202610"], estados=27)
    assert not lago.existe("ouro.fato_carteira")


def test_historico_conta_o_que_foi_feito(cheio):
    operacoes = {v["operacao"] for v in cheio.versoes("ouro.dim_produto")}
    assert "MERGE" in operacoes


def test_mes_sem_arquivo_e_erro_claro(tmp_path):
    with pytest.raises(FileNotFoundError, match="209901"):
        arquivos(AMOSTRA, ["209901"])
    with pytest.raises(FileNotFoundError, match="nenhum"):
        arquivos(tmp_path)


def test_linha_de_comando_falha_sem_quebrar(monkeypatch, spark, tmp_path, capsys):
    from lago import sessao

    monkeypatch.setattr(sessao, "abrir", lambda **_: _SemParar(spark))
    pasta = ["--bronze", str(tmp_path), "--lago", str(tmp_path / "l")]
    assert main(["montar", *pasta]) == 1
    assert "erro: nenhum" in capsys.readouterr().err


class _SemParar:
    """A sessão dos testes é uma só; o comando não pode encerrá-la."""

    def __init__(self, sessao):
        self._sessao = sessao

    def __getattr__(self, nome):
        return getattr(self._sessao, nome)

    def stop(self):
        pass
