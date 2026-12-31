"""Testes do calculo de perda esperada e da classificacao em estagios.

O que estes testes protegem e o que a norma exige e o codigo pode quebrar sem
dar erro: o estagio errado muda a provisao de 12 meses para vitalicia, e uma
provisao errada por esse motivo nao aparece em nenhuma metrica de modelo.
"""

from __future__ import annotations

import numpy as np
import pytest

from anteparo.dominio.perda_esperada import (
    CriterioDeTransferencia,
    Estagio,
    classificar_estagio,
    pd_vitalicia_de_12m,
    perda_esperada,
    resumo_por_estagio,
)


def test_sem_piora_fica_no_estagio_1():
    e = classificar_estagio(
        pd_atual=np.array([0.10]), pd_originacao=np.array([0.09]),
        dias_de_atraso=np.array([0]),
    )
    assert e[0] == Estagio.UM


def test_piora_relativa_e_absoluta_leva_ao_estagio_2():
    e = classificar_estagio(
        pd_atual=np.array([0.30]), pd_originacao=np.array([0.10]),
        dias_de_atraso=np.array([0]),
    )
    assert e[0] == Estagio.DOIS


def test_piora_relativa_sem_absoluta_nao_transfere():
    """O piso absoluto existe para carteira de PD baixa.

    Sair de 0,1% para 0,3% e o triplo, mas nao e aumento significativo em
    termos economicos. Sem o piso, a carteira inteira migraria no primeiro
    solavanco.
    """
    e = classificar_estagio(
        pd_atual=np.array([0.003]), pd_originacao=np.array([0.001]),
        dias_de_atraso=np.array([0]),
    )
    assert e[0] == Estagio.UM


def test_atraso_de_30_dias_transfere_sozinho():
    """Presuncao refutavel da IFRS 9 5.5.11."""
    e = classificar_estagio(
        pd_atual=np.array([0.05]), pd_originacao=np.array([0.05]),
        dias_de_atraso=np.array([31]),
    )
    assert e[0] == Estagio.DOIS


def test_atraso_de_90_dias_vai_para_o_estagio_3():
    e = classificar_estagio(
        pd_atual=np.array([0.05]), pd_originacao=np.array([0.05]),
        dias_de_atraso=np.array([95]),
    )
    assert e[0] == Estagio.TRES


def test_estagio_3_prevalece_sobre_qualquer_regra():
    """Evidencia de perda manda, mesmo sem piora relativa nenhuma."""
    e = classificar_estagio(
        pd_atual=np.array([0.01]), pd_originacao=np.array([0.90]),
        dias_de_atraso=np.array([120]),
    )
    assert e[0] == Estagio.TRES


def test_marcacao_externa_de_inadimplencia_e_respeitada():
    e = classificar_estagio(
        pd_atual=np.array([0.01]), pd_originacao=np.array([0.01]),
        dias_de_atraso=np.array([0]), ja_inadimplido=np.array([True]),
    )
    assert e[0] == Estagio.TRES


def test_criterio_mais_frouxo_transfere_mais():
    pd_a = np.linspace(0.05, 0.60, 200)
    pd_o = np.full(200, 0.05)
    atraso = np.zeros(200)
    frouxo = classificar_estagio(pd_a, pd_o, atraso, CriterioDeTransferencia(razao_pd=1.5))
    rigido = classificar_estagio(pd_a, pd_o, atraso, CriterioDeTransferencia(razao_pd=5.0))
    assert (frouxo == Estagio.DOIS).sum() > (rigido == Estagio.DOIS).sum()


# ----------------------------------------------------------- PD vitalicia


def test_pd_vitalicia_de_12_meses_e_a_propria_pd():
    p = np.array([0.05, 0.20, 0.50])
    v = pd_vitalicia_de_12m(p, np.full(3, 12.0))
    assert np.allclose(v, p, atol=1e-9)


def test_pd_vitalicia_cresce_com_o_prazo():
    p = np.array([0.10])
    assert (
        pd_vitalicia_de_12m(p, np.array([36.0]))[0]
        > pd_vitalicia_de_12m(p, np.array([24.0]))[0]
        > pd_vitalicia_de_12m(p, np.array([12.0]))[0]
    )


def test_pd_vitalicia_nunca_passa_de_um():
    """O erro que a formula de sobrevivencia evita: pd * prazo/12 estoura."""
    p = np.array([0.40])
    v = pd_vitalicia_de_12m(p, np.array([120.0]))
    assert 0.0 < v[0] < 1.0
    ingenua = pd_vitalicia_de_12m(p, np.array([120.0]), sobrevivencia=False)
    assert ingenua[0] == pytest.approx(1.0)  # saturou no teto


# ------------------------------------------------------------ perda esperada


def test_ecl_e_o_produto_dos_tres():
    r = perda_esperada(
        pd_12m=np.array([0.10]), pd_vitalicia=np.array([0.30]),
        lgd=np.array([0.60]), ead=np.array([1000.0]),
        estagio=np.array([Estagio.UM]),
    )
    assert r["ecl"][0] == pytest.approx(0.10 * 0.60 * 1000.0)


def test_estagio_2_usa_a_pd_vitalicia():
    kw = dict(
        pd_12m=np.array([0.10]), pd_vitalicia=np.array([0.30]),
        lgd=np.array([0.60]), ead=np.array([1000.0]),
    )
    um = perda_esperada(estagio=np.array([Estagio.UM]), **kw)["ecl"][0]
    dois = perda_esperada(estagio=np.array([Estagio.DOIS]), **kw)["ecl"][0]
    assert dois > um
    assert dois == pytest.approx(0.30 * 0.60 * 1000.0)


def test_desconto_reduz_a_provisao():
    kw = dict(
        pd_12m=np.array([0.10]), pd_vitalicia=np.array([0.30]),
        lgd=np.array([0.60]), ead=np.array([1000.0]),
        estagio=np.array([Estagio.DOIS]),
    )
    sem = perda_esperada(**kw)["ecl"][0]
    com = perda_esperada(prazo_meses=np.array([36.0]), taxa_efetiva_anual=0.18, **kw)["ecl"][0]
    assert com < sem


def test_ecl_zero_quando_nao_ha_exposicao():
    r = perda_esperada(
        pd_12m=np.array([0.9]), pd_vitalicia=np.array([0.9]),
        lgd=np.array([0.9]), ead=np.array([0.0]),
        estagio=np.array([Estagio.TRES]),
    )
    assert r["ecl"][0] == 0.0


def test_resumo_soma_a_carteira():
    est = np.array([1, 1, 2, 3])
    ecl = np.array([10.0, 20.0, 50.0, 100.0])
    ead = np.array([100.0, 200.0, 300.0, 150.0])
    r = resumo_por_estagio(est, ecl, ead)
    assert r["total"]["provisao"] == pytest.approx(180.0)
    assert r["total"]["exposicao"] == pytest.approx(750.0)
    assert r["estagio_1"]["contratos"] == 2
    assert r["estagio_3"]["cobertura"] == pytest.approx(100.0 / 150.0)


def test_cobertura_cresce_com_o_estagio_em_carteira_tipica():
    """Propriedade esperada: estagio pior tem cobertura maior."""
    rng = np.random.default_rng(0)
    n = 2000
    pd12 = rng.beta(2, 20, n)
    pdv = pd_vitalicia_de_12m(pd12, np.full(n, 24.0))
    est = classificar_estagio(pdv, pd12, rng.choice([0, 0, 0, 40, 100], n))
    r = perda_esperada(pd12, pdv, np.full(n, 0.65), np.full(n, 1000.0), est)
    resumo = resumo_por_estagio(est, r["ecl"], np.full(n, 1000.0))
    assert resumo["estagio_2"]["cobertura"] > resumo["estagio_1"]["cobertura"]
