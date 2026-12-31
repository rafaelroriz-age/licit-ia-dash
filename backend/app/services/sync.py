"""Sincronização: busca no PNCP → pré-filtro de escopo pelo acervo → análise IA dos melhores candidatos."""

import logging
import threading
from datetime import timedelta

from sqlalchemy import or_, select, update

from ..config import get_settings
from ..db import SessionLocal, agora
from ..models import Atestado, Edital, Job, PerfilBusca, SyncRun
from . import fontes_externas, jobs, pncp
from .analyzer import analisar_edital
from .matcher import PreFiltro, contem_excluida

log = logging.getLogger(__name__)
_agendamento = threading.RLock()
PAGINAS_POR_TERMO = 2
STATUS_REAVALIAVEIS = ("pendente", "aguardando", "descartado_prefiltro", "erro")
ORIGENS_REAVALIACAO = ("atestado", "acervo")
FONTES_EXTERNAS = ("diario", "web")
DIAS_SEM_DATA = 30  # avisos sem data de sessão saem do painel após este prazo, se não houver decisão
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
    """Cria a busca e o trabalho que vai executá-la; se já houver uma ativa, devolve a existente."""
    with _agendamento, SessionLocal() as db:
        jobs.travar_fila(db)
        rodando = db.scalars(select(SyncRun).where(SyncRun.status == "executando").order_by(SyncRun.id.desc())).first()
        if rodando and jobs.tem_job_ativo(db, "sync", rodando.id):
            return rodando, False
        if rodando:
            rodando.status = "erro"
            rodando.finalizado_em = agora()
            rodando.etapa = "Busca anterior expirou; inicie uma nova busca."
        run = SyncRun(origem=origem)
        db.add(run)
        db.flush()
        jobs.enfileirar(db, "sync", run.id)
        db.commit()
        db.refresh(run)
        return run, True


def agendar_reavaliacao_acervo(db) -> None:
    """Pede uma nova busca após mudança no acervo, na mesma transação da mudança.

    Várias mudanças seguidas viram um só trabalho. Se uma busca já estiver rodando, a
    reavaliação espera por ela; se houver atestado sendo lido, espera a leitura terminar.
    """
    if get_settings().auto_reavaliar_atestados:
        jobs.enfileirar(db, "sync", None, {"origem": "atestado"})


def executar_job(job_id: int) -> None:
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        if job.ref_id is None:
            run = SyncRun(origem=(job.dados or {}).get("origem") or "atestado")
            db.add(run)
            db.flush()
            job.ref_id = run.id
            db.commit()
        run_id = job.ref_id
    _executar(run_id, jobs.dono_do_job(job_id))


def _avaliar(
    filtro: PreFiltro,
    perfil: PerfilBusca,
    titulo: str | None,
    objeto: str | None,
    uf: str | None,
    checar_uf: bool = True,
):
    texto = f"{titulo or ''} {objeto or ''}"
    av = filtro.avaliar(texto)
    excl = contem_excluida(texto, perfil.palavras_excluidas or [])
    if checar_uf and perfil.ufs and (uf or "").upper() not in {u.upper() for u in perfil.ufs}:
        motivo = "UF fora do perfil de busca"
    elif excl:
        motivo = f"termo excluído '{excl}'"
    elif av["bloqueio"]:
        motivo = f"fora do escopo ({av['bloqueio']})"
    elif not av["escopo_ok"]:
        motivo = "sem evidência técnica no acervo"
    elif av["score"] < perfil.pre_score_minimo:
        motivo = f"pré-score {av['score']} abaixo do mínimo {perfil.pre_score_minimo}"
    else:
        motivo = None
    return av, motivo


def _executar(run_id: int, dono: str) -> None:
    with SessionLocal() as db:
        run = db.get(SyncRun, run_id)
        if run is None or run.status != "executando":
            return
        try:
            if run.log:
                # Retomada após reinício: a coleta não duplica editais e os já validados não voltam à IA.
                run.encontrados = 0
                _log(db, run, "Retomando a busca após reinício do servidor")
            # Reservas vencidas, ou deixadas por esta mesma busca antes do reinício, voltam para a fila.
            db.execute(
                update(Edital)
                .where(
                    Edital.status_analise == "analisando",
                    or_(
                        Edital.analise_dono == dono,
                        Edital.analise_lease_ate.is_(None),
                        Edital.analise_lease_ate < agora(),
                    ),
                )
                .values(status_analise="aguardando")
                .execution_options(synchronize_session=False)
            )
            db.commit()
            perfil = obter_perfil(db)
            atestados = list(db.scalars(select(Atestado).where(Atestado.status == "pronto")))
            if not atestados:
                # Ao remover o último atestado, não conservar recomendações baseadas em evidências antigas.
                for e in db.scalars(select(Edital).where(Edital.status_analise == "concluida")):
                    e.status_analise = "descartado_prefiltro" if e.fonte == "pncp" else "pendente"
                    e.erro = "Sem atestados processados para comprovar aderência."
                db.commit()
                raise ValueError("Nenhum atestado processado. Cadastre os PDFs dos atestados primeiro.")
            filtro = PreFiltro([atestado_dict(a) for a in atestados])
            termos = filtro.termos_busca(
                perfil.palavras_chave_extra or [], perfil.usar_palavras_atestados, perfil.max_palavras_busca
            )
            if not termos:
                raise ValueError("Sem termos técnicos de busca: revise objetos/atividades do acervo em Atestados.")
            ufs_txt = ", ".join(perfil.ufs or ["todo o Brasil"])
            _log(db, run, f"Perfil técnico: {len(atestados)} atestados, {len(termos)} consultas ({ufs_txt})")
            _log(db, run, f"Consultas selecionadas: {' | '.join(termos)}")

            # 1) busca direcionada e pré-filtro antes de inserir novos editais.
            agora_ = agora()
            vistos: set[str] = set()
            falhas_pncp = sucessos_pncp = descartados_novos = 0
            for i, termo in enumerate(termos, start=1):
                _log(db, run, f"Buscando no PNCP {i} de {len(termos)}: {termo} (perfil do acervo)")
                for pagina in range(1, PAGINAS_POR_TERMO + 1):
                    try:
                        total, itens = pncp.buscar_editais(termo, perfil.ufs or None, pagina)
                        sucessos_pncp += 1
                    except pncp.PncpError as exc:
                        falhas_pncp += 1
                        _log(db, run, f"PNCP falhou para '{termo}': {exc}")
                        break
                    for it in itens:
                        if it.data_encerramento_proposta and it.data_encerramento_proposta <= agora_:
                            continue
                        if it.numero_controle_pncp in vistos:
                            continue
                        vistos.add(it.numero_controle_pncp)
                        run.encontrados += 1
                        existente = db.scalars(
                            select(Edital).where(Edital.numero_controle_pncp == it.numero_controle_pncp)
                        ).first()
                        if existente is None:
                            av, motivo = _avaliar(filtro, perfil, it.titulo, it.objeto, it.uf)
                            if motivo:
                                descartados_novos += 1
                                continue
                            e = novo_edital(it, termo)
                            e.pre_score = av["score"]
                            db.add(e)
                            run.novos += 1
                        else:
                            for campo in ("titulo", "objeto", "uf", "data_encerramento_proposta"):
                                valor = getattr(it, campo)
                                if valor is not None and valor != "":
                                    setattr(existente, campo, valor)
                    db.commit()
                    if pagina * 50 >= total:
                        break

            # 1b) Outras fontes: diários oficiais municipais e páginas cadastradas.
            externos, descartados_ext, falhas_ext = _buscar_externas(db, run, filtro, perfil, termos, agora_)
            descartados_novos += descartados_ext

            # 2) Revalida os registros existentes com o mesmo perfil, inclusive UFs alteradas.
            _log(
                db,
                run,
                f"2. Filtrando pelo acervo: {run.encontrados} encontrados; "
                f"{descartados_novos} novos fora do perfil ignorados",
            )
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
            candidatos: list[Edital] = []
            for e in abertos:
                if e.status_usuario == "descartado" or e.status_analise == "analisando":
                    continue
                manual = e.fonte == "manual" or e.palavra_chave_origem == "importação manual"
                externo = e.fonte in FONTES_EXTERNAS
                if (
                    externo
                    and e.data_encerramento_proposta is None
                    and e.status_usuario == "novo"
                    and e.criado_em
                    and e.criado_em < agora_ - timedelta(days=DIAS_SEM_DATA)
                ):
                    db.delete(e)
                    continue
                if not manual:
                    av, motivo = _avaliar(filtro, perfil, e.titulo, e.objeto, e.uf, checar_uf=not externo or bool(e.uf))
                    e.pre_score = av["score"]
                    if motivo:
                        e.status_analise = "descartado_prefiltro"
                        e.erro = f"Descartado: {motivo}"
                        continue
                if externo and not _tem_documento(e):
                    # Aviso sem edital completo: fica como oportunidade preliminar, sem gastar IA.
                    if e.status_analise == "descartado_prefiltro":
                        e.status_analise, e.erro = "pendente", None
                    continue
                if e.status_analise in STATUS_REAVALIAVEIS or (
                    revalidar_analisados
                    and e.status_analise == "concluida"
                    and (e.analisado_em is None or e.analisado_em < run.iniciado_em)
                ):
                    e.status_analise = "aguardando"
                    e.erro = None
                    candidatos.append(e)
            db.commit()
            candidatos.sort(
                key=lambda e: (
                    -(e.pre_score or 0),
                    e.data_encerramento_proposta or agora_ + timedelta(days=999),
                )
            )
            run.candidatos = len(candidatos)
            fila = [e.id for e in candidatos[: max(0, perfil.max_analises_por_sync - run.analisados)]]
            _log(
                db,
                run,
                f"2. Pré-filtro concluído: {len(candidatos)} na fila de validação; "
                f"{len(fila)} nesta execução; {len(candidatos) - len(fila)} para as próximas buscas",
            )

            # 3) Somente candidatos pré-selecionados (ou importados manualmente) são enviados à IA.
            falhas_ia = 0
            for i, edital_id in enumerate(fila, start=1):
                e_antes = db.get(Edital, edital_id)
                if not e_antes or e_antes.status_usuario == "descartado" or e_antes.status_analise != "aguardando":
                    continue
                if jobs.tem_job_ativo(db, "analise", edital_id):
                    continue  # pedido na tela: o trabalho dele sabe se usa o PDF enviado ou o do PNCP
                titulo_edital = (e_antes.objeto or e_antes.titulo or "")[:80]
                manual = e_antes.fonte == "manual"
                _log(db, run, f"Validando com IA {i} de {len(fila)}: {titulo_edital}")
                analisado = analisar_edital(edital_id, baixar_documentos=not manual, dono=dono)
                db.expire_all()
                run = db.get(SyncRun, run_id)
                if analisado is False:
                    continue  # pedido na tela durante a busca: outro trabalho cuida deste edital
                e = db.get(Edital, edital_id)
                if e and e.status_analise == "concluida":
                    run.analisados += 1
                    if (
                        e.escopo_compativel is not False
                        and e.exige_cat is not None
                        and not e.analise_parcial
                        and (e.score or 0) >= perfil.score_minimo
                    ):
                        run.aderentes += 1
                else:
                    falhas_ia += 1
                db.commit()

            run.status = (
                "erro" if not sucessos_pncp else "parcial" if falhas_pncp or falhas_ia or falhas_ext else "concluido"
            )
            run.finalizado_em = agora()
            resumo = (
                f"{run.encontrados} encontrados (outras fontes: {externos}); "
                f"{descartados_novos} novos ignorados; "
                f"{run.analisados} validados com IA; {run.aderentes} aderentes"
            )
            if falhas_pncp or falhas_ia or falhas_ext:
                resumo += f"; falhas: PNCP {falhas_pncp}, outras fontes {falhas_ext}, IA {falhas_ia}"
            _log(db, run, resumo)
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


def _tem_documento(e: Edital) -> bool:
    # No diário, o link é o diário inteiro, não o edital: só conta o PDF anexado pelo usuário.
    return bool(e.documento_analisado) or (e.fonte == "web" and fontes_externas.eh_link_pdf(e.link_sistema_origem))


def _buscar_externas(db, run: SyncRun, filtro: PreFiltro, perfil: PerfilBusca, termos: list[str], agora_):
    """Fontes além do PNCP. Falhas viram aviso no log e status parcial, nunca erro da busca."""
    lotes: list[tuple[str, list[fontes_externas.Oportunidade]]] = []
    falhas = 0
    if perfil.usar_diarios is not False:
        _log(db, run, "Buscando nos diários oficiais municipais (Querido Diário)")
        try:
            lotes.append(("diários oficiais", fontes_externas.buscar_diarios(termos, perfil.ufs or None)))
        except fontes_externas.FonteError as exc:
            falhas += 1
            lotes.append(("diários oficiais", exc.itens))
            _log(db, run, f"Diários oficiais indisponíveis: {exc}")
    for fonte in perfil.fontes_web or []:
        nome = fonte.get("nome") or fonte.get("url")
        _log(db, run, f"Lendo página cadastrada: {nome}")
        try:
            lotes.append((nome, fontes_externas.buscar_pagina(fonte)))
        except fontes_externas.FonteError as exc:
            falhas += 1
            _log(db, run, f"Página '{nome}' não lida: {exc}")
    encontrados = descartados = 0
    for origem, itens in lotes:
        for o in itens:
            if o.data_sessao and o.data_sessao <= agora_:
                continue
            encontrados += 1
            run.encontrados += 1
            existente = db.scalars(select(Edital).where(Edital.chave_externa == o.chave)).first()
            if existente is not None:
                if o.data_sessao:
                    existente.data_encerramento_proposta = o.data_sessao
                continue
            # Página cadastrada sem UF foi escolhida pelo usuário: não aplica o filtro de UF.
            av, motivo = _avaliar(filtro, perfil, o.titulo, o.objeto, o.uf, checar_uf=bool(o.uf))
            if motivo:
                descartados += 1
                continue
            e = novo_edital_externo(o, origem)
            e.pre_score = av["score"]
            db.add(e)
            run.novos += 1
        db.commit()
    return encontrados, descartados, falhas


def novo_edital_externo(o: fontes_externas.Oportunidade, origem: str) -> Edital:
    return Edital(
        chave_externa=o.chave,
        fonte=o.fonte,
        orgao_nome=o.orgao_nome,
        uf=o.uf,
        municipio=o.municipio,
        modalidade=o.modalidade,
        titulo=o.titulo[:300],
        objeto=o.objeto,
        data_publicacao=o.data_publicacao,
        data_encerramento_proposta=o.data_sessao,
        link_sistema_origem=o.link[:800],
        palavra_chave_origem=origem[:200],
        cronograma={"sessao_publica": o.data_sessao.strftime("%Y-%m-%dT%H:%M")} if o.data_sessao else {},
        status_analise="pendente",
    )
