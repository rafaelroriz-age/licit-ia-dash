from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.db import SessionLocal, agora
from app.models import Atestado, Edital
from app.services import fontes_externas as fx
from app.services import pncp, sync

GAZETTES = {
    "total_gazettes": 1,
    "gazettes": [
        {
            "territory_id": "5208707",
            "date": "2026-12-20",
            "scraped_at": "2026-12-21T03:00:00",
            "url": "https://exemplo.gov.br/diario/2026-12-20.pdf",
            "territory_name": "Goiânia",
            "state_code": "GO",
            "excerpts": [
                "AVISO DE LICITAÇÃO PREGÃO ELETRÔNICO Nº 12/2026. Objeto: contratação de empresa para "
                "levantamento topográfico planialtimétrico cadastral. A sessão pública será realizada no dia "
                "15/01/2027 às 09h00 no portal de compras.",
                "Portaria de nomeação de servidor.",
            ],
            "edition": "1234",
            "is_extra_edition": False,
        }
    ],
}

PAGINA = """
<html><head><script>var x = "pregão";</script></head><body>
<nav><a href="/">Início</a></nav>
<table>
 <tr><td>Concorrência 03/2026</td><td>Levantamento topográfico e georreferenciamento de vias.
   Abertura: 20/01/2027 às 14:00</td><td><a href="/arquivos/edital-03.pdf">Edital</a></td></tr>
 <tr><td>Notícia</td><td>Prefeitura inaugura praça</td><td><a href="/noticias/1">Leia</a></td></tr>
 <tr><td>Pregão 9/2026</td><td>Aquisição de material de expediente</td><td><a href="processo/9">Ver</a></td></tr>
</table></body></html>
"""


def test_parse_gazettes_extrai_aviso_modalidade_e_data():
    itens = fx.parse_gazettes(GAZETTES)
    assert len(itens) == 1  # portaria sem termo de licitação é ignorada
    o = itens[0]
    assert o.fonte == "diario" and o.uf == "GO" and o.municipio == "Goiânia"
    assert o.modalidade == "Pregão eletrônico"
    assert o.data_sessao == datetime(2027, 1, 15, 9, 0)
    assert o.chave.startswith("qd:5208707:2026-12-20:")
    assert fx.parse_gazettes(GAZETTES)[0].chave == o.chave  # chave estável para deduplicar


def test_consulta_qd_combina_aviso_e_termos_tecnicos():
    q = fx.montar_consulta_qd(["levantamento topográfico", 'aspas"soltas'])
    assert q.startswith('("aviso de licitação" |')
    assert '+ ("levantamento topográfico" | "aspassoltas")' in q


def test_parse_pagina_agrupa_por_linha_e_prefere_pdf():
    itens = fx.parse_pagina(PAGINA, "https://prefeitura.exemplo.gov.br/licitacoes/", "Prefeitura Exemplo", "go")
    assert [o.link for o in itens] == [
        "https://prefeitura.exemplo.gov.br/arquivos/edital-03.pdf",
        "https://prefeitura.exemplo.gov.br/licitacoes/processo/9",
    ]
    assert itens[0].link_pdf and itens[0].uf == "GO"
    assert itens[0].modalidade == "Concorrência"
    assert itens[0].data_sessao == datetime(2027, 1, 20, 14, 0)
    assert "var x" not in itens[0].objeto


def test_data_so_quando_acompanha_gatilho():
    assert fx.extrair_data_sessao("Publicado em 10/12/2026. Sem sessão definida.") is None
    assert fx.extrair_data_sessao("ABERTURA DAS PROPOSTAS: 31/02/2027") is None  # data inválida


def test_robots_respeitado(monkeypatch):
    class R:
        def __init__(self, status, text=""):
            self.status_code, self.text = status, text

    respostas = {
        "https://bloqueia.exemplo/robots.txt": R(200, "User-agent: *\nDisallow: /licitacoes"),
        "https://livre.exemplo/robots.txt": R(404),
        "https://fora.exemplo/robots.txt": R(503),
    }
    monkeypatch.setattr(fx.httpx, "get", lambda url, **kw: respostas[url])
    fx._robots.clear()
    assert not fx.permitido_por_robots("https://bloqueia.exemplo/licitacoes/2026")
    assert fx.permitido_por_robots("https://bloqueia.exemplo/outra")
    assert fx.permitido_por_robots("https://livre.exemplo/licitacoes")
    assert not fx.permitido_por_robots("https://fora.exemplo/licitacoes")


def test_sync_inclui_outras_fontes_sem_gastar_ia_em_aviso(client, auth, monkeypatch):
    with SessionLocal() as db:
        db.add(Atestado(arquivo_nome="cat.pdf", objeto="Levantamento topográfico planialtimétrico", status="pronto"))
        db.commit()
    r = client.put(
        "/api/perfil",
        headers=auth,
        json={
            "ufs": ["GO"],
            "usar_diarios": True,
            "fontes_web": [{"nome": "Prefeitura Exemplo", "url": "https://prefeitura.exemplo.gov.br/licitacoes/"}],
        },
    )
    assert r.status_code == 200 and r.json()["fontes_web"][0]["uf"] is None
    monkeypatch.setattr(pncp, "buscar_editais", lambda *a, **kw: (0, []))
    monkeypatch.setattr(fx, "buscar_diarios", lambda *a, **kw: fx.parse_gazettes(GAZETTES))
    monkeypatch.setattr(
        fx,
        "buscar_pagina",
        lambda fonte: fx.parse_pagina(PAGINA, fonte["url"], fonte["nome"], fonte.get("uf")),
    )
    analisados = []

    def analisar(eid, **kw):
        analisados.append(eid)
        with SessionLocal() as db:
            db.get(Edital, eid).status_analise = "concluida"
            db.commit()

    monkeypatch.setattr(sync, "analisar_edital", analisar)
    assert client.post("/api/sync", headers=auth).status_code == 202
    run = client.get("/api/sync/status", headers=auth).json()[0]
    assert run["status"] == "concluido", run["log"]

    with SessionLocal() as db:
        externos = {e.fonte: e for e in db.scalars(select(Edital).where(Edital.fonte.in_(("diario", "web"))))}
        assert set(externos) == {"diario", "web"}  # material de expediente sai no pré-filtro
        diario, web = externos["diario"], externos["web"]
        assert diario.status_analise == "pendente" and diario.cronograma["sessao_publica"] == "2027-01-15T09:00"
        assert analisados == [web.id]  # só o item com PDF do edital vai para a IA

    lista = client.get("/api/editais?filtro=outras_fontes", headers=auth).json()
    assert {e["fonte"] for e in lista} == {"diario", "web"}

    # Nova busca não duplica; aviso antigo sem data e sem decisão sai do painel.
    with SessionLocal() as db:
        db.get(Edital, diario.id).data_encerramento_proposta = None
        db.get(Edital, diario.id).criado_em = agora() - timedelta(days=sync.DIAS_SEM_DATA + 1)
        db.commit()
    monkeypatch.setattr(fx, "buscar_diarios", lambda *a, **kw: [])
    assert client.post("/api/sync", headers=auth).status_code == 202
    with SessionLocal() as db:
        assert db.get(Edital, diario.id) is None
        assert len(list(db.scalars(select(Edital).where(Edital.fonte == "web")))) == 1


def test_falha_em_outra_fonte_deixa_busca_parcial(client, auth, monkeypatch):
    with SessionLocal() as db:
        db.add(Atestado(arquivo_nome="cat.pdf", objeto="Levantamento topográfico", status="pronto"))
        db.commit()
    monkeypatch.setattr(pncp, "buscar_editais", lambda *a, **kw: (0, []))

    def falhar(*a, **kw):
        raise fx.FonteError("api.queridodiario.org.br: ConnectError")

    monkeypatch.setattr(fx, "buscar_diarios", falhar)
    assert client.post("/api/sync", headers=auth).status_code == 202
    run = client.get("/api/sync/status", headers=auth).json()[0]
    assert run["status"] == "parcial" and "outras fontes 1" in run["etapa"]


def test_querido_diario_repete_e_preserva_lotes_lidos(monkeypatch):
    from tests.conftest import buscar_diarios_real

    monkeypatch.setattr(fx.time, "sleep", lambda s: None)
    monkeypatch.setattr(fx, "IDS_POR_CONSULTA", 1)
    cidades = [
        {"territory_id": "1", "state_code": "GO", "availability_date": "2020-01-01"},
        {"territory_id": "2", "state_code": "GO", "availability_date": "2020-01-01"},
        {"territory_id": "3", "state_code": "GO", "availability_date": ""},
    ]
    monkeypatch.setattr(fx, "cidades_qd", lambda: cidades)
    chamadas = []

    class Resposta:
        def json(self):
            return GAZETTES

    def get(url, params=None, timeout=None):
        ids = [v for k, v in params if k == "territory_ids"]
        chamadas.append(ids)
        if ids == ["2"] or len(chamadas) == 1:
            raise fx.FonteError("api: HTTP 503")
        return Resposta()

    monkeypatch.setattr(fx, "_get", get)
    with pytest.raises(fx.FonteError) as erro:
        buscar_diarios_real(["reforma"], ["GO"])
    assert erro.value.itens  # o lote 1 foi lido na segunda tentativa
    assert ["3"] not in chamadas  # município sem cobertura não é consultado
