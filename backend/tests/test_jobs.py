"""Fila persistida: retomada após reinício, exclusão mútua e limite de tentativas (BUS-01, BUS-02)."""

import threading
import time
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.config import Settings, get_settings
from app.db import SessionLocal, agora
from app.models import Atestado, AtestadoArquivo, Edital, Job, SyncRun
from app.services import analyzer, atestados, jobs, pncp, sync


def novo(obj):
    with SessionLocal() as db:
        db.add(obj)
        db.commit()
        return obj.id


def ler(modelo, id_):
    with SessionLocal() as db:
        return db.get(modelo, id_)


def ao_mesmo_tempo(n, fn):
    barreira, saidas = threading.Barrier(n), []

    def alvo():
        barreira.wait()
        saidas.append(fn())

    threads = [threading.Thread(target=alvo) for _ in range(n)]
    [t.start() for t in threads]
    [t.join(30) for t in threads]
    return saidas


def vencer(job_id):
    """Simula a morte do processo que executava: a concessão deixa de ser renovada."""
    with SessionLocal() as db:
        db.get(Job, job_id).lease_ate = agora() - timedelta(seconds=1)
        db.commit()


@pytest.fixture()
def acervo(client):
    return novo(Atestado(arquivo_nome="cat.pdf", objeto="Levantamento topográfico", status="pronto"))


def test_dois_trabalhos_nao_reservam_o_mesmo_edital(client):
    eid = novo(Edital(objeto="Reforma", status_analise="aguardando"))
    donos = iter(range(100))

    def reservar():
        with SessionLocal() as db:
            return analyzer.reservar_analise(db, eid, f"job:{next(donos)}")

    assert sorted(ao_mesmo_tempo(6, reservar)) == [False] * 5 + [True]


def test_dois_processos_nao_pegam_o_mesmo_job(client):
    ids = {novo(Job(tipo="analise", ref_id=i, dados={})) for i in range(3)}
    pegos = ao_mesmo_tempo(6, lambda: jobs.reivindicar("leitura"))
    assert sorted(p for p in pegos if p) == sorted(ids)


def test_reserva_vencida_e_reaproveitada(client):
    passado = agora() - timedelta(minutes=1)
    eid = novo(Edital(objeto="x", status_analise="analisando", analise_dono="job:1", analise_lease_ate=passado))
    with SessionLocal() as db:
        assert analyzer.reservar_analise(db, eid, "job:2")
        assert not analyzer.reservar_analise(db, eid, "job:3")
        assert analyzer.reservar_analise(db, eid, "job:2")  # o próprio dono retoma


def test_resultado_antigo_e_descartado_se_outro_assumiu(acervo, monkeypatch):
    eid = novo(Edital(objeto="Levantamento", fonte="manual", texto_edital="texto", status_analise="aguardando"))

    def ia(*a, **kw):
        with SessionLocal() as db:  # enquanto a IA responde, o usuário pede nova análise
            db.get(Edital, eid).status_analise = "aguardando"
            db.commit()
        return analyzer.AnaliseIA(justificativa="resultado antigo")

    monkeypatch.setattr(analyzer, "analisar_com_cat", ia)
    assert analyzer.analisar_edital(eid, baixar_documentos=False) is False
    e = ler(Edital, eid)
    assert e.status_analise == "aguardando" and e.justificativa is None


def test_busca_interrompida_retoma_sem_repetir_analises(acervo, monkeypatch):
    fim = agora() + timedelta(days=5)
    ids = [
        novo(
            Edital(
                objeto="Levantamento topográfico", uf="GO", status_analise="pendente", data_encerramento_proposta=fim
            )
        )
        for _ in range(3)
    ]
    monkeypatch.setattr(pncp, "buscar_editais", lambda *a, **kw: (0, []))
    chamadas = []

    class Queda(BaseException):
        """Como um SIGKILL: nenhum tratamento de erro do código roda."""

    def analisar(eid, dono=None, **kw):
        with SessionLocal() as db:
            assert analyzer.reservar_analise(db, eid, dono)
        chamadas.append(eid)
        if len(chamadas) == 2:
            raise Queda
        with SessionLocal() as db:
            e = db.get(Edital, eid)
            e.status_analise, e.analisado_em = "concluida", agora()
            db.commit()
        return True

    monkeypatch.setattr(sync, "analisar_edital", analisar)
    run, criado = sync.iniciar_execucao("manual")
    assert criado
    job_id = jobs.reivindicar("sync")
    with pytest.raises(Queda):
        jobs.executar(job_id)
    # O processo novo sobe: a busca segue ativa e não é marcada como erro.
    jobs.recuperar_orfaos()
    assert ler(SyncRun, run.id).status == "executando"
    assert jobs.reivindicar("sync") is None  # concessão ainda válida
    vencer(job_id)
    assert jobs.reivindicar("sync") == job_id
    jobs.executar(job_id)
    assert ler(SyncRun, run.id).status == "concluido"
    assert ler(SyncRun, run.id).analisados == 3
    assert ler(Job, job_id).status == "concluido" and ler(Job, job_id).tentativas == 2
    # O primeiro não volta à IA; o interrompido é refeito; o terceiro roda uma vez.
    assert sorted(chamadas) == sorted([ids[0], ids[1], ids[1], ids[2]])


def test_leitura_retoma_depois_do_ocr(client, monkeypatch):
    a = Atestado(arquivo_nome="a.pdf", status="processando", texto_extraido="--- Página 1 ---\ntexto já lido")
    a.arquivo = AtestadoArquivo(nome="a.pdf", tamanho=1, dados=b"%PDF-")
    aid = novo(a)
    monkeypatch.setattr(atestados, "extrair_texto_pdf", lambda *a: pytest.fail("não deveria repetir o OCR"))
    monkeypatch.setattr(atestados, "chat_json", lambda *a, **kw: {"titulo": "Obra", "objeto": "Reforma"})
    jobs.recuperar_orfaos()  # leitura sem trabalho ativo volta para a fila
    jobs.esvaziar()
    assert ler(Atestado, aid).status == "pronto" and ler(Atestado, aid).titulo == "Obra"


def test_desiste_apos_tres_quedas_e_mostra_o_motivo(client):
    run, _ = sync.iniciar_execucao("cron")
    for _ in range(jobs.MAX_TENTATIVAS):
        job_id = jobs.reivindicar("sync")
        vencer(job_id)
    assert jobs.reivindicar("sync") is None
    assert ler(Job, job_id).status == "erro"
    r = ler(SyncRun, run.id)
    assert r.status == "erro" and "reiniciou" in r.etapa


def test_falha_repete_com_espera(client, monkeypatch):
    jid = novo(Job(tipo="analise", ref_id=1, dados={}))

    def falhar(*a, **kw):
        raise RuntimeError("banco oscilou")

    monkeypatch.setattr(analyzer, "analisar_edital", falhar)
    jobs.executar(jobs.reivindicar("leitura"))
    j = ler(Job, jid)
    assert j.status == "fila" and j.executar_apos > agora() and j.erro == "banco oscilou"
    assert jobs.reivindicar("leitura") is None


def test_busca_unica_e_reavaliacao_agrupada(acervo, monkeypatch):
    class Cfg:
        auto_reavaliar_atestados = True

    monkeypatch.setattr(sync, "get_settings", lambda: Cfg())
    run, criado = sync.iniciar_execucao("manual")
    assert criado and sync.iniciar_execucao("cron")[0].id == run.id
    ativo = jobs.reivindicar("sync")
    for _ in range(3):
        with SessionLocal() as db:
            sync.agendar_reavaliacao_acervo(db)
            db.commit()
    with SessionLocal() as db:
        assert len(list(db.scalars(select(Job).where(Job.status == "fila")))) == 1
    assert jobs.reivindicar("sync") is None  # espera a busca em curso
    monkeypatch.setattr(pncp, "buscar_editais", lambda *a, **kw: (0, []))
    jobs.executar(ativo)
    leitura = novo(Job(tipo="atestado", ref_id=999, dados={}))
    assert jobs.reivindicar("sync") is None  # espera o atestado ser lido
    jobs.executar(jobs.reivindicar("leitura"))
    assert ler(Job, leitura).status == "concluido"
    jobs.esvaziar()
    with SessionLocal() as db:
        assert [r.origem for r in db.scalars(select(SyncRun).order_by(SyncRun.id))] == ["manual", "atestado"]


def test_orfaos_da_versao_antiga(client):
    rid = novo(SyncRun())
    eid = novo(Edital(objeto="Reforma predial", status_analise="analisando"))
    jobs.recuperar_orfaos()
    assert ler(SyncRun, rid).status == "erro"
    assert ler(Edital, eid).status_analise == "aguardando"


def test_clique_repetido_nao_gera_segunda_analise(client, auth):
    ate = agora() + timedelta(minutes=2)
    eid = novo(Edital(objeto="x", status_analise="analisando", analise_dono="job:1", analise_lease_ate=ate))
    assert client.post(f"/api/editais/{eid}/analisar", headers=auth).status_code == 200
    with SessionLocal() as db:
        assert db.scalars(select(Job)).first() is None


def test_worker_em_segundo_plano_processa_e_para(client, monkeypatch):
    class Cfg:
        jobs_worker = True

    feitos = []
    monkeypatch.setattr(jobs, "get_settings", lambda: Cfg())
    monkeypatch.setattr(analyzer, "analisar_edital", lambda ref, **kw: feitos.append(ref))
    jobs.iniciar_worker()
    threads = list(jobs._threads)
    try:
        novo(Job(tipo="analise", ref_id=5, dados={}))
        jobs.despertar()
        limite = time.time() + 10
        while not feitos and time.time() < limite:
            time.sleep(0.05)
        assert feitos == [5]
    finally:
        jobs.parar_worker()
        [t.join(10) for t in threads]
    assert not any(t.is_alive() for t in threads)


def test_producao_recusa_segredo_padrao():
    ruim = Settings(database_url="postgresql://x/y", jwt_secret="dev-secret-troque-em-producao", _env_file=None)
    with pytest.raises(RuntimeError):
        ruim.validar_producao()
    get_settings().validar_producao()


def test_sem_documento_nunca_recomenda_participar(acervo, monkeypatch):
    """BUS-03: sem edital lido, o resultado é preliminar e não entra em Aderentes."""
    eid = novo(Edital(objeto="Levantamento topográfico", fonte="manual", status_analise="aguardando"))
    monkeypatch.setattr(analyzer, "chat_json", lambda *a, **kw: pytest.fail("não deveria chamar a IA"))
    assert analyzer.analisar_edital(eid, baixar_documentos=False)
    e = ler(Edital, eid)
    assert e.analise_parcial and e.score < 70 and e.exige_cat is None
    assert "Revisar" in e.recomendacao and "edital completo" in e.risco_principal
