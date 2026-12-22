import json

import pytest

from app.services import pncp
from tests.conftest import FIXTURES


def test_mapeia_item_de_busca():
    dados = json.loads((FIXTURES / "pncp_search.json").read_text(encoding="utf-8"))
    itens = [pncp.mapear_item_busca(i) for i in dados["items"]]
    assert all(itens)
    e = itens[0]
    assert e.numero_controle_pncp and e.orgao_cnpj and e.ano and e.sequencial
    assert e.data_encerramento_proposta is not None
    assert e.link_pncp.startswith("https://pncp.gov.br/app/editais/")


def test_mapeia_detalhe():
    d = json.loads((FIXTURES / "pncp_detalhe.json").read_text(encoding="utf-8"))
    e = pncp.mapear_detalhe(d)
    assert e.orgao_cnpj == "46634424000109"
    assert e.ano == 2026 and e.sequencial == 130
    assert e.objeto


def test_parse_referencia():
    assert pncp.parse_referencia("75813675000159-1-000069/2026") == ("75813675000159", 2026, 69)
    assert pncp.parse_referencia("https://pncp.gov.br/app/editais/75813675000159/2026/69") == (
        "75813675000159",
        2026,
        69,
    )
    with pytest.raises(ValueError):
        pncp.parse_referencia("qualquer coisa")


def test_parse_data():
    assert pncp.parse_data("2026-12-16T15:50:29.502739862").hour == 15
    assert pncp.parse_data("2027-01-13T09:00").day == 13
    assert pncp.parse_data(None) is None


def test_busca_filtra_uf(monkeypatch):
    dados = json.loads((FIXTURES / "pncp_search.json").read_text(encoding="utf-8"))

    class Resp:
        status_code = 200

        def json(self):
            return dados

    monkeypatch.setattr(pncp, "_get", lambda url, params=None, tentativas=4: Resp())
    uf = dados["items"][0]["uf"]
    total, itens = pncp.buscar_editais("reforma", [uf])
    assert total == dados["total"]
    assert itens and all(i.uf == uf for i in itens)


def test_resposta_invalida_gera_erro_controlado(monkeypatch):
    class Resp:
        status_code = 200

        def json(self):
            return {"erro": "temporário"}

    monkeypatch.setattr(pncp, "_get", lambda *a, **kw: Resp())
    with pytest.raises(pncp.PncpError):
        pncp.buscar_editais("instalações elétricas")
