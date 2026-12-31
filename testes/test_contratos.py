import numpy as np
import pandas as pd
import pytest

from anteparo.adaptadores import contratos as adaptador
from anteparo.adaptadores.contratos import (
    ATRASOS,
    SENSIVEIS,
    Contratos,
    ContratosInvalidos,
    baixar,
    conferir,
    ler,
    montar_variaveis,
)


def test_dado_sensivel_nao_entra_no_modelo(contratos):
    assert not set(SENSIVEIS.values()) & set(contratos.variaveis)
    assert set(SENSIVEIS.values()) <= set(contratos.variaveis_com_sensiveis)


def test_mudar_o_desfecho_nao_muda_as_variaveis(contratos):
    """Vazamento é a variável saber a resposta. Aqui ela nem enxerga a coluna."""
    trocado = contratos.bruto.assign(**{adaptador.ALVO: 1 - contratos.desfecho})
    pd.testing.assert_frame_equal(contratos.variaveis, Contratos(trocado).variaveis)


def test_variaveis_sem_ausente_nem_infinito(contratos):
    assert np.isfinite(contratos.variaveis.to_numpy()).all()


def test_ultimo_mes_fica_fora_da_estimativa(contratos):
    assert contratos.faixas.shape[1] == 6
    assert contratos.faixas_comparaveis.shape[1] == 5
    assert (contratos.faixas[:, :5] == contratos.faixas_comparaveis).all()


def test_o_codigo_de_um_mes_so_aparece_no_ultimo(contratos):
    """É o fato que justifica deixar a última passagem de fora."""
    um_mes = (contratos.bruto[ATRASOS] == 1).sum()
    assert um_mes.iloc[-1] > 100
    assert um_mes.iloc[:-1].sum() < 0.05 * um_mes.iloc[-1]


def test_fatura_negativa_nao_vira_exposicao(contratos):
    assert (contratos.saldo >= 0).all()
    assert (contratos.bruto["BILL_AMT1"] < 0).any()


def test_consumo_do_limite_antes_de_inadimplir(contratos):
    c = contratos.consumo_ate_inadimplir()
    assert len(c) > 20
    assert 0 < np.clip(c, 0, 1).mean() < 1


def test_parte_paga_usa_a_fatura_do_mes_anterior(contratos):
    um = contratos.bruto.head(1).assign(BILL_AMT2=1000, PAY_AMT1=250)
    assert montar_variaveis(um)["parte_paga_da_fatura"].iloc[0] == 0.25


def test_grupos_tem_nome_e_nao_codigo(contratos):
    assert set(contratos.grupos["sexo"]) == {"homem", "mulher"}
    assert contratos.grupos.notna().all().all()


def test_coluna_faltando_e_limite_zerado(contratos):
    with pytest.raises(ContratosInvalidos, match="PAY_0"):
        Contratos(contratos.bruto.drop(columns="PAY_0"))
    with pytest.raises(ContratosInvalidos, match="limite zerado"):
        Contratos(contratos.bruto.assign(LIMIT_BAL=0))


def test_arquivo_trocado_e_recusado(tmp_path):
    falso = tmp_path / adaptador.ARQUIVO
    falso.write_bytes(b"outra coisa")
    with pytest.raises(ContratosInvalidos, match="mudou"):
        ler(falso)
    with pytest.raises(ContratosInvalidos, match="maior"):
        conferir(b"0" * (adaptador.LIMITE_DE_BYTES + 1))


def test_baixa_so_uma_vez_e_confere(tmp_path, monkeypatch):
    import hashlib
    import io

    pedidos = []

    def abrir(*a, **_):
        pedidos.append(a)
        return io.BytesIO(b"planilha")

    monkeypatch.setattr(adaptador.urllib.request, "urlopen", abrir)
    with pytest.raises(ContratosInvalidos):
        baixar(tmp_path)
    assert not list(tmp_path.iterdir())
    monkeypatch.setattr(adaptador, "SHA256", hashlib.sha256(b"planilha").hexdigest())
    assert baixar(tmp_path) == baixar(tmp_path)
    assert len(pedidos) == 2
