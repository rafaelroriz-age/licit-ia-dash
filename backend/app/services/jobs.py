"""Fila de trabalhos no banco: sobrevive a reinício, deploy e suspensão do servidor.

Cada processo tem duas filas, com uma thread cada: ``sync`` (busca de licitações) e ``leitura``
(atestados e análises pedidas na tela). Quem executa renova uma concessão (lease) a cada
HEARTBEAT_S; se o processo morre, a concessão vence e outro processo retoma o trabalho, no
máximo MAX_TENTATIVAS vezes.
"""

import logging
import os
import threading
import uuid
from datetime import timedelta

from sqlalchemy import and_, delete, exists, or_, select, text, update
from sqlalchemy.orm import Session, aliased

from ..config import get_settings
from ..db import SessionLocal, agora
from ..models import Atestado, Edital, Job, SyncRun

log = logging.getLogger(__name__)

LEASE = timedelta(minutes=3)
HEARTBEAT_S = 40
INTERVALO_S = 15
MAX_TENTATIVAS = 3
DIAS_HISTORICO = 30
ATIVOS = ("fila", "executando")
FILAS = {"sync": ("sync",), "leitura": ("atestado", "analise")}
PROCESSO = f"{os.getpid()}-{uuid.uuid4().hex[:8]}"
_TRAVA_PG = 78421504


def dono_do_job(job_id: int) -> str:
    return f"job:{job_id}"


def travar_fila(db: Session) -> None:
    """Serializa, entre processos, as decisões de criar e pegar trabalhos (até o fim da transação)."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:n)"), {"n": _TRAVA_PG})


def enfileirar(db: Session, tipo: str, ref_id: int | None = None, dados: dict | None = None) -> Job:
    """Grava o trabalho na transação de quem chama; repete o pedido que ainda não começou em vez de duplicar."""
    job = db.scalars(
        select(Job).where(
            Job.tipo == tipo,
            Job.status == "fila",
            Job.ref_id.is_(None) if ref_id is None else Job.ref_id == ref_id,
        )
    ).first()
    if job is None:
        job = Job(tipo=tipo, ref_id=ref_id)
        db.add(job)
    job.dados = dados or {}
    return job


def tem_job_ativo(db: Session, tipo: str, ref_id: int) -> bool:
    return bool(db.scalar(select(exists().where(Job.tipo == tipo, Job.ref_id == ref_id, Job.status.in_(ATIVOS)))))


def _disponivel(agora_):
    return or_(
        and_(Job.status == "fila", or_(Job.executar_apos.is_(None), Job.executar_apos <= agora_)),
        and_(Job.status == "executando", Job.lease_ate < agora_),
    )


def reivindicar(fila: str) -> int | None:
    """Pega o próximo trabalho de forma atômica. Retorna o id, ou None se não houver nada a fazer."""
    with SessionLocal() as db:
        while True:
            travar_fila(db)
            agora_ = agora()
            stmt = select(Job).where(Job.tipo.in_(FILAS[fila]), _disponivel(agora_)).order_by(Job.id)
            if fila == "sync":
                # Uma busca por vez, e só depois que os atestados enviados forem lidos.
                outro = aliased(Job)
                stmt = stmt.where(
                    ~exists().where(
                        or_(
                            and_(outro.tipo == "atestado", outro.status.in_(ATIVOS)),
                            and_(outro.tipo == "sync", outro.status == "executando", outro.lease_ate >= agora_),
                        )
                    )
                )
            job = db.scalars(stmt.limit(1)).first()
            if job is None:
                db.rollback()
                return None
            if job.tentativas >= MAX_TENTATIVAS:
                _encerrar_com_erro(db, job, job.erro or "O servidor reiniciou várias vezes durante o trabalho.")
                db.commit()
                continue
            pego = db.execute(
                update(Job)
                .where(Job.id == job.id, _disponivel(agora_))
                .values(
                    status="executando",
                    dono=PROCESSO,
                    lease_ate=agora_ + LEASE,
                    tentativas=Job.tentativas + 1,
                    iniciado_em=agora_,
                )
                .execution_options(synchronize_session=False)
            ).rowcount
            job_id = job.id
            db.commit()
            if pego:
                return job_id


def renovar(job_id: int) -> bool:
    with SessionLocal() as db:
        ate = agora() + LEASE
        ok = db.execute(
            update(Job)
            .where(Job.id == job_id, Job.dono == PROCESSO, Job.status == "executando")
            .values(lease_ate=ate)
            .execution_options(synchronize_session=False)
        ).rowcount
        if ok:
            db.execute(
                update(Edital)
                .where(Edital.analise_dono == dono_do_job(job_id), Edital.status_analise == "analisando")
                .values(analise_lease_ate=ate)
                .execution_options(synchronize_session=False)
            )
        db.commit()
        return bool(ok)


def _pulsar(job_id: int, fim: threading.Event) -> None:
    while not fim.wait(HEARTBEAT_S):
        try:
            if not renovar(job_id):
                log.warning("Job %s não pertence mais a este processo", job_id)
                return
        except Exception:  # noqa: BLE001 - o banco pode oscilar; tenta no próximo ciclo
            log.exception("Falha ao renovar o job %s", job_id)


def _executar_tipo(job: Job) -> None:
    from . import analyzer, atestados, sync  # evita importação circular

    dados = job.dados or {}
    if job.tipo == "sync":
        sync.executar_job(job.id)
    elif job.tipo == "atestado":
        atestados.processar_atestado(job.ref_id)
    elif job.tipo == "analise":
        analyzer.analisar_edital(
            job.ref_id, baixar_documentos=bool(dados.get("baixar_documentos", True)), dono=dono_do_job(job.id)
        )
    else:
        raise ValueError(f"Tipo de trabalho desconhecido: {job.tipo}")


def executar(job_id: int) -> None:
    fim = threading.Event()
    threading.Thread(target=_pulsar, args=(job_id, fim), daemon=True, name=f"pulso-{job_id}").start()
    erro: str | None = None
    try:
        with SessionLocal() as db:
            job = db.get(Job, job_id)
        _executar_tipo(job)
    except Exception as exc:  # noqa: BLE001 - registrado no job e repetido
        log.exception("Job %s falhou", job_id)
        erro = str(exc)[:1000] or exc.__class__.__name__
    finally:
        fim.set()
    with SessionLocal() as db:
        travar_fila(db)
        job = db.get(Job, job_id)
        if job is None or job.dono != PROCESSO or job.status != "executando":
            return  # a concessão venceu e outro processo assumiu
        if erro is None:
            job.status, job.erro, job.finalizado_em = "concluido", None, agora()
        elif job.tentativas >= MAX_TENTATIVAS:
            _encerrar_com_erro(db, job, erro)
        else:
            job.status, job.erro = "fila", erro
            job.executar_apos = agora() + timedelta(seconds=30 * job.tentativas)
        db.commit()


def _encerrar_com_erro(db: Session, job: Job, erro: str) -> None:
    """Desiste do trabalho e deixa o motivo visível na tela, em vez de um status preso."""
    job.status, job.erro, job.finalizado_em = "erro", erro, agora()
    if job.ref_id is None:
        return
    if job.tipo == "sync":
        run = db.get(SyncRun, job.ref_id)
        if run and run.status == "executando":
            run.status, run.finalizado_em, run.etapa = "erro", agora(), f"Busca interrompida: {erro}"[:200]
    elif job.tipo == "atestado":
        a = db.get(Atestado, job.ref_id)
        if a and a.status == "processando":
            a.status, a.erro = "erro", f"Leitura interrompida: {erro} Clique em Reler."
    elif job.tipo == "analise":
        e = db.get(Edital, job.ref_id)
        if e and e.status_analise in ("aguardando", "analisando"):
            e.status_analise, e.erro = "erro", f"Análise interrompida: {erro}"


def recuperar_orfaos() -> None:
    """No início do processo: ajusta registros 'em andamento' que nenhum trabalho ativo vai concluir."""
    with SessionLocal() as db:
        travar_fila(db)
        agora_ = agora()
        for run in db.scalars(select(SyncRun).where(SyncRun.status == "executando")):
            if not tem_job_ativo(db, "sync", run.id):
                run.status, run.finalizado_em = "erro", agora_
                run.etapa = "Busca interrompida por reinício. Busque novamente para continuar a fila."
        for e in db.scalars(
            select(Edital).where(
                Edital.status_analise == "analisando",
                or_(Edital.analise_lease_ate.is_(None), Edital.analise_lease_ate < agora_),
            )
        ):
            e.status_analise, e.erro = "aguardando", "Validação interrompida; será retomada."
        for a in db.scalars(select(Atestado).where(Atestado.status == "processando")):
            if not tem_job_ativo(db, "atestado", a.id):
                enfileirar(db, "atestado", a.id)
        db.execute(
            delete(Job).where(
                Job.status.in_(("concluido", "erro")), Job.finalizado_em < agora_ - timedelta(days=DIAS_HISTORICO)
            )
        )
        db.commit()


# ----------------------------------------------------------------------------- threads

_parar = threading.Event()
_sinais = {fila: threading.Event() for fila in FILAS}
_threads: list[threading.Thread] = []


def _laco(fila: str) -> None:
    while not _parar.is_set():
        try:
            job_id = reivindicar(fila)
            if job_id is not None:
                executar(job_id)
                despertar()  # terminar uma leitura pode liberar a busca que esperava por ela
                continue
        except Exception:  # noqa: BLE001 - banco fora do ar não pode matar a fila
            log.exception("Fila %s: falha ao buscar trabalho", fila)
        _sinais[fila].wait(INTERVALO_S)
        _sinais[fila].clear()


def iniciar_worker() -> None:
    if not get_settings().jobs_worker or _threads:
        return
    _parar.clear()
    for fila in FILAS:
        t = threading.Thread(target=_laco, args=(fila,), daemon=True, name=f"fila-{fila}")
        _threads.append(t)
        t.start()


def parar_worker() -> None:
    """Não espera o trabalho em curso: a concessão vence e o próximo processo retoma."""
    _parar.set()
    for sinal in _sinais.values():
        sinal.set()
    _threads.clear()


def despertar() -> None:
    """Avisa as filas que há trabalho novo. Sem worker (testes), executa tudo aqui mesmo."""
    if _threads:
        for sinal in _sinais.values():
            sinal.set()
    elif not get_settings().jobs_worker:
        esvaziar()


def esvaziar() -> None:
    while True:
        for fila in ("leitura", "sync"):
            job_id = reivindicar(fila)
            if job_id is not None:
                executar(job_id)
                break
        else:
            return
