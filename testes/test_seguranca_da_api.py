"""Tentativas de ataque contra a API, uma por risco do OWASP API Top 10 aplicável."""

import json

import pytest
from fastapi.testclient import TestClient

from anteparo.interface.api import Configuracao, criar_app
from anteparo.interface.protecao import LimiteDePedidos


@pytest.fixture
def cliente(modelo):
    cfg = Configuracao(por_minuto=10_000, tamanho_maximo=2_000)
    return TestClient(criar_app(modelo, cfg), raise_server_exceptions=False)


@pytest.mark.parametrize("rota", ["/health", "/v1/tabela", "/nao-existe"])
def test_toda_resposta_leva_os_cabecalhos(cliente, rota):
    h = cliente.get(rota).headers
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "DENY"
    assert "default-src 'none'" in h["content-security-policy"]
    assert h["cache-control"] == "no-store"
    assert len(h["x-request-id"]) == 32
    assert "access-control-allow-origin" not in h


def test_corpo_grande_e_recusado_pelo_tamanho_anunciado(cliente):
    r = cliente.post("/v1/pontuar", content=b"x" * 3_000)
    assert r.status_code == 413


def test_corpo_grande_sem_tamanho_anunciado_tambem_para(cliente):
    """Envio em pedaços não traz Content-Length; o corte é durante a leitura."""

    def pedacos():
        for _ in range(50):
            yield b"x" * 100

    assert cliente.post("/v1/pontuar", content=pedacos()).status_code == 413


def test_tamanho_anunciado_invalido(cliente):
    r = cliente.post("/v1/pontuar", content=b"{}", headers={"content-length": "-1"})
    assert r.status_code == 400


def test_limite_de_pedidos_por_endereco(modelo):
    c = TestClient(criar_app(modelo, Configuracao(por_minuto=3)))
    codigos = [c.get("/v1/tabela").status_code for _ in range(5)]
    assert codigos == [200, 200, 200, 429, 429]
    assert c.get("/v1/tabela").headers["retry-after"] == "60"
    assert c.get("/health").status_code == 200


def test_trocar_o_x_forwarded_for_nao_escapa_do_limite(modelo):
    c = TestClient(criar_app(modelo, Configuracao(por_minuto=2)))
    codigos = [
        c.get("/v1/tabela", headers={"x-forwarded-for": f"10.0.0.{i}"}).status_code
        for i in range(4)
    ]
    assert codigos == [200, 200, 429, 429]


def test_limite_volta_com_o_tempo_e_nao_cresce_sem_fim():
    agora = [0.0]
    limite = LimiteDePedidos(None, por_minuto=1, enderecos=100, relogio=lambda: agora[0])
    assert limite._permitir("a")
    assert not limite._permitir("a")
    agora[0] = 60
    assert limite._permitir("a")
    for i in range(1_000):
        limite._permitir(str(i))
    assert len(limite.baldes) == 100


@pytest.mark.parametrize(
    "texto",
    [
        "'; drop table marts.mart_perfil; --",
        "<script>alert(document.cookie)</script>",
        "{{7*7}} ${7*7}",
        "../../../../etc/passwd%00.json",
        "\u202e\u0000",
    ],
)
def test_texto_hostil_em_campo_de_numero(cliente, cliente_bom, texto):
    for campo in ("limite", "atrasos", texto):
        corpo = json.dumps({"clientes": [{**cliente_bom, campo: texto}]})
        r = cliente.post("/v1/pontuar", content=corpo, headers={"content-type": "application/json"})
        assert r.status_code == 422
        assert "application/json" in r.headers["content-type"]


@pytest.mark.parametrize("corpo", [b"", b"{", b"null", b"[]", b"[" * 1_500, b"\xff\xfe"])
def test_json_quebrado_nao_derruba(cliente, corpo):
    r = cliente.post("/v1/pontuar", content=corpo, headers={"content-type": "application/json"})
    assert r.status_code in (400, 422)
    assert "Traceback" not in r.text


@pytest.mark.parametrize("metodo", ["put", "patch", "delete"])
def test_metodo_nao_previsto(cliente, metodo):
    assert getattr(cliente, metodo)("/v1/pontuar").status_code == 405


def test_falha_interna_nao_mostra_detalhe(modelo, cliente_bom, monkeypatch):
    def quebra(*_):
        raise RuntimeError("caminho C:/interno/segredo")

    c = TestClient(criar_app(modelo), raise_server_exceptions=False)
    monkeypatch.setattr("anteparo.interface.api.avaliar", quebra)
    r = c.post("/v1/pontuar", json={"clientes": [cliente_bom]})
    assert r.status_code == 500
    assert r.json() == {"erro": "falha interna"}


def test_nao_ha_rota_de_escrita_nem_de_arquivo(cliente):
    for rota in ("/v1/modelo/../../pyproject.toml", "/static/x", "/.env", "/v1/treinar"):
        assert cliente.get(rota).status_code == 404
