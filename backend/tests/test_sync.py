from datetime import timedelta

from sqlalchemy import select

from app.db import SessionLocal, agora
from app.models import Atestado, Edital
from app.services import pncp, sync


def _acervo():
    with SessionLocal() as db:
        db.add(Atestado(arquivo_nome="cat.pdf", objeto="Levantamento topográfico", status="pronto"))
        db.commit()


def test_sync_revalida_antigos_filtra_uf_e_nao_reanalisa_descartado(client, auth, monkeypatch):
    _acervo()
    fim = agora() + timedelta(days=5)
    with SessionLocal() as db:
        db.add_all(
            [
                Edital(
                    objeto="Renovação anual de assinatura de licenças",
                    fonte="pncp",
                    uf="GO",
                    status_analise="concluida",
                    score=99,
                    data_encerramento_proposta=fim,
                ),
                Edital(objeto="Levantamento topográfico", fonte="pncp", uf="SP", status_analise="pendente"),
                Edital(objeto="Levantamento topográfico", fonte="pncp", uf="GO", status_usuario="descartado"),
                Edital(objeto="Levantamento topográfico", fonte="pncp", uf="GO", status_analise="erro"),
            ]
        )
        db.commit()

    monkeypatch.setattr(pncp, "buscar_editais", lambda *a, **kw: (0, []))
    validacoes = []

    def analisar(eid, **kw):
        validacoes.append(eid)
        with SessionLocal() as db:
            e = db.get(Edital, eid)
            e.status_analise = "concluida"
            e.score = 80
            db.commit()

    monkeypatch.setattr(sync, "analisar_edital", analisar)
    assert client.post("/api/sync", headers=auth).status_code == 202
    with SessionLocal() as db:
        editais = list(db.scalars(select(Edital).order_by(Edital.id)))
        assert [e.status_analise for e in editais] == [
            "descartado_prefiltro",
            "descartado_prefiltro",
            "pendente",
            "concluida",
        ]
        assert validacoes == [editais[-1].id]
        assert "UF" in editais[1].erro


def test_sync_indisponibilidade_pncp_nao_reporta_sucesso(client, auth, monkeypatch):
    _acervo()

    def falhar(*a, **kw):
        raise pncp.PncpError("indisponível")

    monkeypatch.setattr(pncp, "buscar_editais", falhar)
    assert client.post("/api/sync", headers=auth).status_code == 202
    ultimo = client.get("/api/sync/status", headers=auth).json()[0]
    assert ultimo["status"] == "erro" and "falhas: PNCP" in ultimo["etapa"]
