import pytest

from lago import camadas, qualidade


def _falhas(tabela, estados=1):
    return {r.regra for r in qualidade.conferir_prata(tabela, estados) if not r.passou}


def test_amostra_real_passa_em_todas(carteira):
    assert _falhas(carteira) == set()


@pytest.mark.parametrize(
    ("mudanca", "regra"),
    [
        ({"data_base": None}, "mês preenchido"),
        ({"cliente": "XX"}, "cliente é PF ou PJ"),
        ({"cliente": None}, "cliente é PF ou PJ"),
        ({"carteira_ativa": -1.0, "carteira_inadimplencia": -1.0}, "carteira não é negativa"),
        ({"carteira_ativa": None}, "carteira não é negativa"),
        ({"carteira_inadimplencia": 500.0}, "inadimplente cabe na carteira"),
    ],
)
def test_cada_regra_pega_o_seu_defeito(linhas, mudanca, regra):
    assert regra in _falhas(camadas.prata(linhas(mudanca)))


def test_mes_sem_todos_os_estados_e_recusado(linhas):
    assert _falhas(camadas.prata(linhas()), estados=27) == {"cada mês tem 27 estado(s)"}


def test_dinheiro_que_some_no_fato_e_percebido(linhas):
    c = camadas.prata(linhas({}, {"uf": "RJ"}))
    fato = camadas.fato_carteira(c)
    assert qualidade.conferir_soma(c, fato).passou
    assert not qualidade.conferir_soma(c, fato.where("uf = 'SP'")).passou


def test_chave_repetida_e_percebida(linhas):
    c = linhas({}, {})
    assert qualidade.conferir_dimensao(c, "uf").linhas_ruins == 1


def test_exigir_diz_o_que_falhou():
    ruim = qualidade.Resultado("regra x", 3)
    with pytest.raises(qualidade.DadoRecusado, match="regra x: 3"):
        qualidade.exigir([qualidade.Resultado("boa", 0), ruim])
    qualidade.exigir([])
