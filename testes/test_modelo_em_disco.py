import json

import numpy as np
import pytest

from anteparo.adaptadores.contratos import colunas
from anteparo.adaptadores.modelo_em_disco import FORMATO, ModeloInvalido, _resumo, carregar, salvar


def test_volta_igual(tmp_path, modelo, contratos):
    x = colunas(contratos.variaveis.head(300))
    lido = carregar(salvar(modelo, tmp_path / "m" / "modelo.json"))
    assert lido.escore.pontuar(x).tolist() == modelo.escore.pontuar(x).tolist()
    assert lido.curva == pytest.approx(np.asarray(modelo.curva), abs=1e-8)
    assert (lido.ancora, lido.hipoteses, lido.criterio) == (
        modelo.ancora,
        modelo.hipoteses,
        modelo.criterio,
    )


def test_qualquer_alteracao_e_percebida(tmp_path, modelo):
    arquivo = salvar(modelo, tmp_path / "m.json")
    d = json.loads(arquivo.read_text("utf-8"))
    d["hipoteses"]["lgd"] = 0.1
    arquivo.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(ModeloInvalido, match="SHA-256"):
        carregar(arquivo)


@pytest.mark.parametrize(
    ("texto", "erro"),
    [("{", "ilegível"), ("[]", "formato"), ('{"formato": 1}', "formato")],
)
def test_arquivo_que_nao_e_modelo(tmp_path, texto, erro):
    (tmp_path / "m.json").write_text(texto, encoding="utf-8")
    with pytest.raises(ModeloInvalido, match=erro):
        carregar(tmp_path / "m.json")


def test_modelo_ausente_ensina_o_comando(tmp_path):
    with pytest.raises(ModeloInvalido, match="anteparo treinar"):
        carregar(tmp_path / "nada.json")


def test_campo_faltando_com_resumo_certo(tmp_path):
    d = {"formato": FORMATO}
    (tmp_path / "m.json").write_text(json.dumps({**d, "sha256": _resumo(d)}), encoding="utf-8")
    with pytest.raises(ModeloInvalido, match="campo ausente"):
        carregar(tmp_path / "m.json")
