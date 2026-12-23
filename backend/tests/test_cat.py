import json

from sqlalchemy import create_engine, inspect, text

from app.db import SessionLocal
from app.migrations import migrar_acervo_cat
from app.models import Atestado, Edital
from app.services import analyzer

COM = analyzer.COM_CAT
SEM = analyzer.SEM_CAT


def atestado(id_, categoria, numero=None):
    return Atestado(id=id_, arquivo_nome="doc.pdf", categoria_acervo=categoria, numero_cat=numero, status="pronto")


def test_matching_envia_somente_pool_elegivel(monkeypatch):
    texto = "Exige CAT para obra A. Admite atestado sem CAT para obra B. Requisito C."
    entradas = []

    def fake(system, user, **kwargs):
        dados = json.loads(user)
        if "Extraia requisitos" in system:
            assert "atestados" not in dados
            return {
                "requisitos": [
                    {"descricao": "obra A", "exige_cat": True, "evidencia_cat": "Exige CAT para obra A."},
                    {
                        "descricao": "obra B",
                        "exige_cat": False,
                        "evidencia_cat": "Admite atestado sem CAT para obra B.",
                    },
                    {"descricao": "obra C", "exige_cat": False, "evidencia_cat": "citação inventada"},
                ]
            }
        ids = [a["atestado_id"] for a in dados["atestados"]]
        reqs = [r["requisito_id"] for r in dados["requisitos"]]
        entradas.append((reqs, ids))
        # Mesmo se IA inventar IDs, não passam pela matriz.
        return {
            "resultados": [
                {
                    "requisito_id": i,
                    "aderencia": 100,
                    "atestados": [
                        {"atestado_id": ids[0], "nivel": "ATENDE"},
                        {"atestado_id": 3, "nivel": "ATENDE"},
                    ],
                }
                for i in reqs
            ]
        }

    monkeypatch.setattr(analyzer, "chat_json", fake)
    documentos = [atestado(1, COM, "123"), atestado(2, SEM), atestado(3, "pendente", "456"), atestado(4, COM)]
    res = analyzer.analisar_com_cat({"trechos_do_edital": texto}, documentos)
    assert entradas == [([0], [1]), ([1], [2])]
    assert res.requisitos[0].exige_cat is True
    assert res.requisitos[1].exige_cat is False
    assert res.requisitos[2].exige_cat is None
    assert res.requisitos[2].atestados == []
    assert [a.atestado_id for a in res.requisitos[0].atestados] == [1]
    assert [a.atestado_id for a in res.requisitos[1].atestados] == [2]


def test_fallback_cat_quando_sem_cat_insuficiente(monkeypatch):
    chamadas = []

    def fake(system, user, **kwargs):
        if "Extraia requisitos" in system:
            return {"requisitos": [{"descricao": "A", "exige_cat": False, "evidencia_cat": "Admite atestado sem CAT"}]}
        ids = [a["atestado_id"] for a in json.loads(user)["atestados"]]
        chamadas.append(ids)
        return {
            "resultados": [
                {
                    "requisito_id": 0,
                    "aderencia": 100,
                    "atestados": [{"atestado_id": ids[0], "nivel": "ATENDE" if ids == [1] else "PARCIAL"}],
                }
            ]
        }

    monkeypatch.setattr(analyzer, "chat_json", fake)
    res = analyzer.analisar_com_cat(
        {"trechos_do_edital": "Admite atestado sem CAT"}, [atestado(1, COM, "123"), atestado(2, SEM)]
    )
    assert chamadas == [[2], [1]]
    assert res.requisitos[0].aderencia == 100
    assert res.requisitos[0].atestados[0].atestado_id == 1


def test_sem_texto_nao_chama_ia(monkeypatch):
    def proibido(*args, **kwargs):
        raise AssertionError("sem texto oficial não deve chamar a IA")

    monkeypatch.setattr(analyzer, "chat_json", proibido)
    assert analyzer.analisar_com_cat({"trechos_do_edital": ""}, []).derivado_do_objeto is True


def test_categoria_api_e_reavaliacao(client, auth):
    with SessionLocal() as db:
        a = atestado(1, "pendente", "CAT-123")
        db.add(a)
        db.add(Edital(objeto="Obra", status_analise="concluida", score=100))
        db.commit()
    assert client.patch("/api/atestados/1", headers=auth, json={"categoria_acervo": SEM}).status_code == 422
    assert client.patch("/api/atestados/1", headers=auth, json={"categoria_acervo": COM}).status_code == 200
    assert len(client.get(f"/api/atestados?categoria={COM}", headers=auth).json()) == 1
    with SessionLocal() as db:
        assert db.get(Edital, 1).status_analise == "aguardando"
    r = client.patch("/api/atestados/1", headers=auth, json={"numero_cat": None})
    assert r.status_code == 200 and r.json()["categoria_acervo"] == "pendente"
    assert client.patch("/api/atestados/1", headers=auth, json={"categoria_acervo": COM}).status_code == 422


def test_migracao_legada_preserva_registros_e_nao_inventa_cat():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE atestados (id INTEGER PRIMARY KEY, numero_cat VARCHAR(120))"))
        conn.execute(text("CREATE TABLE editais (id INTEGER PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE requisitos (id INTEGER PRIMARY KEY)"))
        conn.execute(text("INSERT INTO atestados VALUES (1, '123')"))
    migrar_acervo_cat(engine)
    migrar_acervo_cat(engine)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT numero_cat, categoria_acervo FROM atestados")).one() == ("123", "pendente")
        assert "exige_cat" in {c["name"] for c in inspect(conn).get_columns("requisitos")}


def test_citacao_negada_ou_incompleta_nao_classifica():
    texto = "A CAT é dispensada. Exige CAT para outra atividade. Apresente atestado."
    r = analyzer.RequisitoIA(descricao="A", exige_cat=True, evidencia_cat="A CAT é dispensada")
    assert analyzer.classificar_evidencia(r, texto) is None
    r = analyzer.RequisitoIA(descricao="A", exige_cat=False, evidencia_cat="Apresente atestado")
    assert analyzer.classificar_evidencia(r, texto) is None


def test_matriz_bloqueia_id_incompativel_e_analise_parcial(client, auth):
    with SessionLocal() as db:
        db.add_all([atestado(1, COM, "123"), atestado(2, SEM)])
        e = Edital(objeto="Obra", status_analise="analisando")
        db.add(e)
        db.commit()
        r = analyzer.RequisitoIA(
            descricao="CAT obrigatória",
            exige_cat=True,
            aderencia=100,
            atestados=[analyzer.AtestadoNivelIA(atestado_id=2, nivel="ATENDE")],
        )
        analyzer.salvar_analise(db, e, analyzer.AnaliseIA(requisitos=[r]), {0: {1}})
        db.commit()
        assert e.score < 50 and e.requisitos[0].matriz == []
        legado = Edital(objeto="Antiga", status_analise="concluida", score=100)
        db.add(legado)
        db.commit()
    assert client.get("/api/editais?filtro=aderentes", headers=auth).json() == []
