"""Sincronização: busca no PNCP → pré-filtro de escopo pelo acervo → análise IA dos melhores candidatos."""

import logging
import threading
from datetime import timedelta

from sqlalchemy import or_, select

from ..config import get_settings
from ..db import SessionLocal, agora
from ..models import Atestado, Edital, PerfilBusca, SyncRun
from . import pncp
from .analyzer import analisar_edital
from .matcher import PreFiltro, contem_excluida, montar_palavras_busca

log = logging.getLogger(__name__)
_lock = threading.Lock()
_pendente = False
PAGINAS_POR_TERMO = 2
STATUS_REAVALIAVEIS = ("pendente", "aguardando", "descartado_prefiltro")
ORIGENS_REAVALIACAO = ("atestado", "acervo")
EXCLUIDAS_PADRAO = [
    "medicamento",
    "genero alimenticio",
    "combustivel",
    "locacao de veiculo",
]


def obter_perfil(db) -> PerfilBusca:
    perfil = db.get(PerfilBusca, 1)
    if perfil is None:
        perfil = PerfilBusca(
            id=1,
            ufs=["GO", "TO", "DF"],
            palavras_chave_extra=[],
            palavras_excluidas=list(EXCLUIDAS_PADRAO),
            pre_score_minimo=45,
        )
        db.add(perfil)
        db.commit()
    return perfil


def atestado_dict(a: Atestado) -> dict:
    return {
        "objeto": a.objeto,
        "titulo": a.titulo,
        "atividades": a.atividades,
        "palavras_chave": a.palavras_chave,
        "tags": a.tags,
    }


def _log(db, run: SyncRun, msg: str) -> None:
    log.info("sync %s: %s", run.id, msg)
    run.etapa = msg[:200]
    run.log = ((run.log or "") + f"[{agora():%H:%M:%S}] {msg}\n")[-20_000:]
    db.commit()


def iniciar_execucao(origem: str) -> tuple[SyncRun, bool]:
    """Cria um SyncRun; se já houver um rodando há menos de 90 min, devolve o existente."""
    with SessionLocal() as db:
        rodando = db.scalars(select(SyncRun).where(SyncRun.status == "executando").order_by(SyncRun.id.desc())).first()
        if rodando and rodando.iniciado_em > agora() - timedelta(minutes=90):
            return rodando, False
        if rodando:
            rodando.status = "erro"
            rodando.etapa = "Interrompido (servidor reiniciou)"
        run = SyncRun(origem=origem)
        db.add(run)
        db.commit()
        db.refresh(run)
        return run, True


def agendar_reavaliacao_acervo() -> None:
    """Chamado após cadastro/edição/exclusão de atestado: reavalia as oportunidades com o novo acervo."""
    global _pendente
    if not get_settings().auto_reavaliar_atestados:
        return
    run, novo = iniciar_execucao("atestado")
    if novo:
        executar_sync(run.id)
    elif not _lock.locked():
        _pendente = True


def executar_sync(run_id: int) -> None:
    if not _lock.acquire(blocking=False):
        return
    try:
        _executar(run_id)
    finally:
        _lock.release()
    _iniciar_reavaliacao_pendente()


def _iniciar_reavaliacao_pendente() -> None:
    global _pendente
    if not _pendente:
        return
    _pendente = False
    run, novo = iniciar_execucao("atestado")
    if novo:
        executar_sync(run.id)


def _executar(run_id: int) -> None:
    with SessionLocal() as db:
        run = db.get(SyncRun, run_id)
        if run is None:
            return
        try:
            perfil = obter_perfil(db)
            atestados = list(db.scalars(select(Atestado).where(Atestado.status == "pronto")))
            if not atestados:
                raise ValueError("Nenhum atestado processado. Cadastre os PDFs dos atestados primeiro.")
            dicts = [atestado_dict(a) for a in atestados]
            termos = montar_palavras_busca(
                dicts, perfil.palavras_chave_extra or [], perfil.usar_palavras_atestados, perfil.max_palavras_busca
            )
            if not termos:
                raise ValueError("Sem palavras-chave de busca: configure-as em Configurações.")
            ufs_txt = ", ".join(perfil.ufs or ["todo o Brasil"])
            _log(db, run, f"Buscando no PNCP com {len(termos)} termos extraídos do acervo ({ufs_txt})")

            # 1) busca + upsert
            agora_ = agora()
            vistos: set[str] = set()
            for termo in termos:
                for pagina in range(1, PAGINAS_POR_TERMO + 1):
                    try:
                        total, itens = pncp.buscar_editais(termo, perfil.ufs or None, pagina)
                    except pncp.PncpError as exc:
                        _log(db, run, f"PNCP falhou para '{termo}': {exc}")
                        break
                    for it in itens:
                        if it.data_encerramento_proposta and it.data_encerramento_proposta < agora_:
                            continue
                        if it.numero_controle_pncp in vistos:
                            continue
                        vistos.add(it.numero_controle_pncp)
                        run.encontrados += 1
                        existente = db.scalars(
                            select(Edital).where(Edital.numero_controle_pncp == it.numero_controle_pncp)
                        ).first()
                        if existente is None:
                            db.add(novo_edital(it, termo))
                            run.novos += 1
                        else:
                            existente.data_encerramento_proposta = (
                                it.data_encerramento_proposta or existente.data_encerramento_proposta
                            )
                    db.commit()
                    if pagina * 50 >= total:
                        break

            # 2) pré-filtro de escopo sobre TODOS os editais abertos (limpa falsos positivos antigos)
            abertos = list(
                db.scalars(
                    select(Edital).where(
                        or_(
                            Edital.data_encerramento_proposta.is_(None),
                            Edital.data_encerramento_proposta > agora_,
                        )
                    )
                )
            )
            revalidar_analisados = run.origem in ORIGENS_REAVALIACAO
            filtro = PreFiltro(dicts, [f"{e.titulo or ''} {e.objeto or ''}" for e in abertos])
            candidatos: list[tuple[Edital, bool]] = []
            for e in abertos:
                if e.fonte == "manual":
                    if e.status_analise in ("pendente", "aguardando", "descartado_prefiltro"):
                        candidatos.append((e, False))
                    continue
                texto = f"{e.titulo or ''} {e.objeto or ''}"
                av = filtro.avaliar(texto)
                e.pre_score = av["score"]
                excl = contem_excluida(e.objeto or "", perfil.palavras_excluidas or [])
                motivo = (
                    f"termo excluído '{excl}'"
                    if excl
                    else (f"fora do escopo ({av['bloqueio']})" if av["bloqueio"] else None)
                )
                dentro_do_escopo = (
                    not excl and av["escopo_ok"] and not av["bloqueio"] and av["score"] >= perfil.pre_score_minimo
                )
                if not dentro_do_escopo:
                    e.status_analise = "descartado_prefiltro"
                    e.erro = f"Descartado: {motivo}" if motivo else None
                    continue
                e.erro = None
                if e.status_analise in STATUS_REAVALIAVEIS:
                    e.status_analise = "aguardando"
                    candidatos.append((e, False))
                elif revalidar_analisados and e.status_analise in ("concluida", "erro"):
                    candidatos.append((e, True))
            db.commit()

            candidatos.sort(
                key=lambda par: (
                    -(par[0].pre_score or 0),
                    par[0].data_encerramento_proposta or agora_ + timedelta(days=999),
                )
            )
            run.candidatos = len(candidatos)
            fila = [e.id for e, _ in candidatos[: perfil.max_analises_por_sync]]
            dentro_escopo = sum(
                1 for e in abertos if e.fonte != "manual" and e.status_analise != "descartado_prefiltro"
            )
            _log(
                db,
                run,
                f"Pré-filtro pelo acervo: {run.candidatos} candidatos de {len(abertos)} editais abertos "
                f"({dentro_escopo} dentro do escopo técnico); validando {len(fila)} com IA",
            )

            # 3) análise IA
            total_fila = len(fila)
            for i, edital_id in enumerate(fila, start=1):
                e_antes = db.get(Edital, edital_id)
                titulo_edital = ((e_antes.objeto if e_antes else None) or "")[:80]
                _log(db, run, f"Validando com IA {i} de {total_fila}: {titulo_edital}")
                analisar_edital(edital_id)
                db.expire_all()
                run = db.get(SyncRun, run_id)
                run.analisados = i
                e = db.get(Edital, edital_id)
                if e and e.status_analise == "concluida" and (e.score or 0) >= perfil.score_minimo:
                    run.aderentes += 1
                db.commit()

            run.status = "concluido"
            run.finalizado_em = agora()
            _log(
                db,
                run,
                f"Concluído: {run.aderentes} aderentes após validar {run.analisados} editais com IA "
                f"({run.candidatos} dentro do escopo de {run.encontrados} encontrados)",
            )
        except Exception as exc:  # noqa: BLE001
            log.exception("Sync %s falhou", run_id)
            db.rollback()
            run = db.get(SyncRun, run_id)
            if run:
                run.status = "erro"
                run.finalizado_em = agora()
                _log(db, run, f"Erro: {exc}")


def novo_edital(it: pncp.EditalPncp, termo: str) -> Edital:
    return Edital(
        numero_controle_pncp=it.numero_controle_pncp,
        fonte="pncp",
        orgao_cnpj=it.orgao_cnpj,
        ano=it.ano,
        sequencial=it.sequencial,
        orgao_nome=it.orgao_nome,
        unidade_nome=it.unidade_nome,
        uf=it.uf,
        municipio=it.municipio,
        modalidade=it.modalidade,
        titulo=it.titulo,
        objeto=it.objeto,
        valor_estimado=it.valor_estimado,
        data_publicacao=it.data_publicacao,
        data_abertura_proposta=it.data_abertura_proposta,
        data_encerramento_proposta=it.data_encerramento_proposta,
        link_pncp=it.link_pncp,
        link_sistema_origem=it.link_sistema_origem,
        palavra_chave_origem=termo[:200],
        cronograma={},
        status_analise="pendente",
    )
