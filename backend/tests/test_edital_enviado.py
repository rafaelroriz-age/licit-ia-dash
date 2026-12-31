"""O PDF enviado pelo usuário nunca é trocado pelo documento baixado por outra análise em andamento."""

from datetime import timedelta

import pytest

from app.db import SessionLocal, agora
from app.models import Atestado, Edital
from app.routers import editais as rotas
from app.services import analyzer, jobs, pncp, sync

ENVIADO = "texto do PDF enviado"
BAIXADO = "texto baixado do PNCP"


@pytest.fixture()
def edital(client, monkeypatch):
    monkeypatch.setattr(pncp, "detalhe_compra", lambda *a: {})
    monkeypatch.setattr(analyzer, "aplicar_dados_pncp", lambda *a: None)
    monkeypatch.setattr(analyzer, "analisar_com_cat", lambda *a, **kw: analyzer.AnaliseIA())
    monkeypatch.setattr(analyzer, "obter_texto_pncp", lambda e: (BAIXADO, "pncp.pdf", False))
    monkeypatch.setattr(rotas, "extrair_texto_pdf", lambda *a: (ENVIADO, 1, 0))
    with SessionLocal() as db:
        db.add(Atestado(arquivo_nome="cat.pdf", objeto="Levantamento topográfico", status="pronto"))
        e = Edital(
            objeto="Levantamento topográfico",
            uf="GO",
            fonte="pncp",
            orgao_cnpj="1",
            status_analise="aguardando",
            data_encerramento_proposta=agora() + timedelta(days=5),
        )
        db.add(e)
        db.commit()
        return e.id


def enviar(client, auth, eid):
    r = client.post(
        f"/api/editais/{eid}/arquivo", headers=auth, files={"arquivo": ("meu.pdf", b"%PDF-1.4", "application/pdf")}
    )
    assert r.status_code == 200


def conferir(eid):
    with SessionLocal() as db:
        e = db.get(Edital, eid)
        assert (e.texto_edital, e.documento_analisado, e.status_analise) == (ENVIADO, "meu.pdf", "concluida")


def test_envio_durante_o_download(client, auth, edital, monkeypatch):
    def baixar(e):
        enviar(client, auth, edital)
        return BAIXADO, "pncp.pdf", False

    monkeypatch.setattr(analyzer, "obter_texto_pncp", baixar)
    assert analyzer.analisar_edital(edital) is False
    conferir(edital)


def test_analise_iniciada_durante_a_leitura_do_pdf(client, auth, edital, monkeypatch):
    def ler(*a):
        with SessionLocal() as db:
            assert analyzer.reservar_analise(db, edital, "job:999")
        return ENVIADO, 1, 0

    monkeypatch.setattr(rotas, "extrair_texto_pdf", ler)
    enviar(client, auth, edital)
    conferir(edital)


def test_busca_deixa_o_edital_para_o_trabalho_do_envio(client, auth, edital, monkeypatch):
    monkeypatch.setattr(pncp, "buscar_editais", lambda *a, **kw: (0, []))
    monkeypatch.setattr(jobs, "despertar", lambda: None)  # o trabalho do envio ainda espera na fila
    enviar(client, auth, edital)
    sync.iniciar_execucao("cron")
    jobs.executar(jobs.reivindicar("sync"))
    with SessionLocal() as db:
        assert db.get(Edital, edital).texto_edital == ENVIADO
    jobs.executar(jobs.reivindicar("leitura"))
    conferir(edital)
