import json
from datetime import datetime, timedelta

from app.services import analyzer, atestados, pncp
from tests.conftest import pdf_escaneado

ATESTADO_IA = {
    "numero_cat": "1020260003249",
    "titulo": "Reforma comercial — AGREX Goiânia",
    "profissional": "Fulano",
    "empresa_contratada": "Construtora X",
    "contratante": "AGREX DO BRASIL LTDA",
    "objeto": "Reforma de edifício comercial com instalações elétricas e rede hidrossanitária",
    "atividades": [{"descricao": "Reforma de edifício de alvenaria", "quantidade": "840,61", "unidade": "m²"}],
    "data_inicio": "2025-06-25",
    "data_fim": "2025-07-15",
    "cidade": "Goiânia",
    "uf": "go",
    "valor": "R$ 2.275.849,55",
    "palavras_chave": ["reforma de edificação", "instalações elétricas"],
    "tags": ["Edificações"],
}

ANALISE_IA = {
    "derivado_do_objeto": False,
    "requisitos": [
        {
            "descricao": "Reforma de edificação com no mínimo 400 m²",
            "categoria": "tecnico-operacional",
            "obrigatorio": True,
            "quantitativo_exigido": "400 m²",
            "aderencia": 100,
            "evidencia": "CAT comprova 840,61 m²",
            "lacuna": None,
            "acao_recomendada": "Selecionar páginas de evidência",
            "atestados": [
                {"atestado_id": 1, "nivel": "ATENDE", "evidencia": "840,61 m²"},
                {"atestado_id": 999, "nivel": "ATENDE", "evidencia": "id inválido é ignorado"},
            ],
        },
        {
            "descricao": "Instalações elétricas",
            "obrigatorio": True,
            "aderencia": 85,
            "evidencia": "Atividade de instalação elétrica",
            "acao_recomendada": "Conferir quantitativo",
            "atestados": [{"atestado_id": 1, "nivel": "PARCIAL", "evidencia": "15 kVA"}],
        },
    ],
    "justificativa": "Acervo compatível.",
    "risco_principal": "Conferir quantitativos",
    "cronograma": {"esclarecimento_ate": "2027-01-05T18:00", "impugnacao_ate": None, "sessao_publica": None},
}


TEXTO_EDITAL_CAT = "QUALIFICAÇÃO TÉCNICA: admitido atestado sem CAT para reforma de 400 m² e instalações elétricas."


def fake_chat_json(system, user, max_tokens=8000):
    if "acervo técnico" in system and "UM documento" in system:
        return ATESTADO_IA
    if "Extraia requisitos" in system:
        return {
            **ANALISE_IA,
            "requisitos": [
                {**r, "exige_cat": False, "evidencia_cat": TEXTO_EDITAL_CAT} for r in ANALISE_IA["requisitos"]
            ],
            "outras_exigencias": [{"descricao": "Registro da empresa no CREA", "clausula": "9.3"}],
        }
    if "Avalie somente os requisitos" in system:
        return {
            "resultados": [
                {**ANALISE_IA["requisitos"][r["requisito_id"]], "requisito_id": r["requisito_id"]}
                for r in json.loads(user)["requisitos"]
            ]
        }
    raise AssertionError("Prompt não previsto")


def test_saude_e_auth(client):
    assert client.get("/api/health").json() == {"status": "ok", "db": "ok"}
    assert client.get("/api/atestados").status_code == 401
    r = client.post("/api/auth/login", json={"usuario": "admin", "senha": "errada"})
    assert r.status_code == 401
    r = client.get("/api/atestados", headers={"Authorization": "Bearer token-falso"})
    assert r.status_code == 401


def test_dois_usuarios(client):
    r = client.post("/api/auth/login", json={"usuario": "admin", "senha": "senha-teste"})
    assert r.status_code == 200 and r.json()["usuario"] == "admin"
    r = client.post("/api/auth/login", json={"usuario": "carlos.duarte", "senha": "senha-carlos-teste"})
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["usuario"] == "Carlos.duarte" and corpo["perfil"] == "usuario"
    headers = {"Authorization": f"Bearer {corpo['token']}"}
    me = client.get("/api/auth/me", headers=headers).json()
    assert me["usuario"] == "Carlos.duarte" and me["nome"] == "Carlos Duarte"
    assert client.post("/api/auth/login", json={"usuario": "Carlos.duarte", "senha": "errada"}).status_code == 401


def test_supabase_reativar_endpoints(client, auth, monkeypatch):
    from app.services import supabase_admin

    assert client.get("/api/infra/supabase").status_code == 401
    dict_ok = {"configurado": True, "status": "ACTIVE_HEALTHY", "ativo": True, "mensagem": "Banco de dados ativo."}
    monkeypatch.setattr(supabase_admin, "status_projeto", lambda: dict_ok)
    monkeypatch.setattr(supabase_admin, "reativar_projeto", lambda: {**dict_ok, "status": "COMING_UP", "ativo": False})
    assert client.get("/api/infra/supabase", headers=auth).json()["ativo"] is True
    r = client.post("/api/infra/supabase/reativar", headers=auth)
    assert r.status_code == 200 and r.json()["status"] == "COMING_UP"


def test_upload_dispara_reavaliacao(client, auth, monkeypatch):
    from app.routers import atestados as rotas_atestados
    from app.services import sync as sync_mod

    monkeypatch.setattr(atestados, "chat_json", fake_chat_json)
    monkeypatch.setattr(atestados, "transcrever_imagens", lambda imgs, nums: {n: "CAT transcrita " * 10 for n in nums})
    chamadas: list[str] = []

    class FakeSettings:
        auto_reavaliar_atestados = True

    monkeypatch.setattr(sync_mod, "get_settings", lambda: FakeSettings())
    monkeypatch.setattr(sync_mod, "iniciar_execucao", lambda origem: (type("R", (), {"id": 1})(), True))
    monkeypatch.setattr(sync_mod, "executar_sync", lambda run_id: chamadas.append(f"sync:{run_id}"))
    assert rotas_atestados.agendar_reavaliacao_acervo is sync_mod.agendar_reavaliacao_acervo

    r = client.post(
        "/api/atestados", headers=auth, files=[("arquivos", ("cat.pdf", pdf_escaneado(), "application/pdf"))]
    )
    assert r.status_code == 201
    assert chamadas == ["sync:1"]


def test_fluxo_completo(client, auth, monkeypatch):
    monkeypatch.setattr(atestados, "chat_json", fake_chat_json)
    monkeypatch.setattr(analyzer, "chat_json", fake_chat_json)
    monkeypatch.setattr(atestados, "transcrever_imagens", lambda imgs, nums: {n: "CAT transcrita " * 10 for n in nums})

    # --- atestado (upload de PDF escaneado → visão → extração)
    r = client.post(
        "/api/atestados", headers=auth, files=[("arquivos", ("cat.pdf", pdf_escaneado(), "application/pdf"))]
    )
    assert r.status_code == 201, r.text
    aid = r.json()[0]["id"]
    a = client.get(f"/api/atestados/{aid}", headers=auth).json()
    assert a["status"] == "pronto", a["erro"]
    assert a["paginas_ocr"] == 1
    assert a["uf"] == "GO" and a["valor"] == 2275849.55
    assert a["atividades"][0]["quantidade"] == 840.61
    assert a["categoria_acervo"] == "pendente"
    assert (
        client.patch(
            f"/api/atestados/{aid}", headers=auth, json={"categoria_acervo": "acervo_tecnico_com_cat"}
        ).status_code
        == 200
    )

    r = client.post("/api/atestados", headers=auth, files=[("arquivos", ("x.txt", b"nao e pdf", "text/plain"))])
    assert r.status_code == 415

    r = client.patch(f"/api/atestados/{aid}", headers=auth, json={"tags": ["Edificações", "Elétrica"]})
    assert r.json()["tags"] == ["Edificações", "Elétrica"]
    assert client.get(f"/api/atestados/{aid}/arquivo", headers=auth).content[:5] == b"%PDF-"

    # --- perfil
    r = client.put(
        "/api/perfil",
        headers=auth,
        json={
            "ufs": ["go", "to"],
            "palavras_chave_extra": [],
            "palavras_excluidas": ["aquisicao de"],
            "score_minimo": 70,
        },
    )
    assert r.json()["ufs"] == ["GO", "TO"]

    # --- sync com PNCP simulado
    fim = datetime.now() + timedelta(days=10)
    itens = [
        pncp.EditalPncp(
            "11111111000111-1-000001/2026",
            "11111111000111",
            2026,
            1,
            orgao_nome="Prefeitura A",
            uf="GO",
            objeto="Reforma de edificação da escola com instalações elétricas e hidrossanitárias",
            data_encerramento_proposta=fim,
        ),
        pncp.EditalPncp(
            "22222222000122-1-000002/2026",
            "22222222000122",
            2026,
            2,
            orgao_nome="Prefeitura B",
            uf="GO",
            objeto="Aquisição de medicamentos",
            data_encerramento_proposta=fim,
        ),
        pncp.EditalPncp(
            "33333333000133-1-000003/2026",
            "33333333000133",
            2026,
            3,
            orgao_nome="Prefeitura C",
            uf="TO",
            objeto="Aquisição de material elétrico para reforma",
            data_encerramento_proposta=fim,
        ),
    ]
    consultas = []

    def buscar(termo, ufs=None, pagina=1, tamanho=50):
        consultas.append(termo)
        return len(itens), itens

    monkeypatch.setattr(pncp, "buscar_editais", buscar)
    preview = client.get("/api/perfil/termos", headers=auth).json()
    assert preview["atestados"] == 1
    assert "reforma de edificacao" in preview["termos"]
    monkeypatch.setattr(pncp, "detalhe_compra", lambda *a: (_ for _ in ()).throw(pncp.PncpError("off")))
    monkeypatch.setattr(analyzer, "obter_texto_pncp", lambda e: (TEXTO_EDITAL_CAT, "edital.pdf", False))

    assert client.post("/api/sync", headers={"X-Cron-Token": "errado"}).status_code == 401
    r = client.post("/api/sync", headers={"X-Cron-Token": "cron-teste"})
    assert r.status_code == 202
    run = client.get("/api/sync/status", headers=auth).json()[0]
    assert run["status"] == "concluido", run["log"]
    assert run["encontrados"] == 3 and run["novos"] == 1
    assert run["analisados"] == 1 and run["aderentes"] == 1
    assert consultas == preview["termos"]
    assert "2 novos ignorados" in run["etapa"]

    aderentes = client.get("/api/editais?filtro=aderentes", headers=auth).json()
    assert len(aderentes) == 1
    ed = client.get(f"/api/editais/{aderentes[0]['id']}", headers=auth).json()
    assert ed["score"] == 84.5 and ed["faixa"] == "ressalvas"
    assert len(ed["requisitos"]) == 2
    assert [m["atestado_id"] for m in ed["requisitos"][0]["matriz"]] == [aid]
    assert ed["cronograma"]["esclarecimento_ate"] == "2027-01-05T18:00"
    assert aderentes[0]["cronograma"]["esclarecimento_ate"] == "2027-01-05T18:00"
    assert ed["analise_parcial"] is False and ed["exige_cat"] is False
    # Justificativa e risco vêm da matriz validada, não de texto fixo.
    assert ed["justificativa"].startswith("1 de 2 requisito(s)")
    assert "CAT 1020260003249" in ed["justificativa"]
    assert "conferir os quantitativos" in ed["justificativa"]
    assert ed["risco_principal"] == "Instalações elétricas."
    # Parecer estruturado: pasta consultada por requisito e exigências que o acervo não comprova.
    assert {r["pasta_consultada"] for r in ed["requisitos"]} <= {"sem_cat", "sem_cat_e_com_cat"}
    assert ed["outras_exigencias"] == [{"descricao": "Registro da empresa no CREA", "clausula": "9.3"}]
    assert ed["consorcio_permitido"] is None

    descartados = client.get("/api/editais?filtro=descartados", headers=auth).json()
    assert len(descartados) == 0  # novos fora do perfil não são armazenados

    k = client.get("/api/kpis/resumo", headers=auth).json()
    assert k["atestados"] == 1 and k["aderentes"] == 1 and k["ressalvas"] == 1 and k["editais_monitorados"] == 1

    # --- CRUD edital manual
    r = client.post(
        "/api/editais",
        headers=auth,
        json={
            "titulo": "Edital manual",
            "objeto": "Reforma de prédio público com 500 m²",
            "uf": "go",
            "texto_edital": TEXTO_EDITAL_CAT,
            "data_encerramento_proposta": fim.isoformat(timespec="minutes"),
        },
    )
    assert r.status_code == 201, r.text
    mid = r.json()["id"]
    ed = client.get(f"/api/editais/{mid}", headers=auth).json()
    assert ed["fonte"] == "manual" and ed["status_analise"] == "concluida" and ed["uf"] == "GO"
    r = client.patch(f"/api/editais/{mid}", headers=auth, json={"status_usuario": "participar", "notas": "ok"})
    assert r.json()["status_usuario"] == "participar"
    assert client.patch(f"/api/editais/{mid}", headers=auth, json={"status_usuario": "xx"}).status_code == 422
    assert len(client.get("/api/editais?filtro=acompanhando", headers=auth).json()) == 1
    assert client.delete(f"/api/editais/{mid}", headers=auth).status_code == 204
    assert client.get(f"/api/editais/{mid}", headers=auth).status_code == 404

    # --- exclusão de atestado remove da matriz
    assert client.delete(f"/api/atestados/{aid}", headers=auth).status_code == 204
    assert client.get("/api/atestados", headers=auth).json() == []
