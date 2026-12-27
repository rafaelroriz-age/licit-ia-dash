from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from ..auth import usuario_atual, usuario_ou_cron
from ..db import agora, get_db
from ..models import Atestado, Edital, SyncRun
from ..schemas import KpisOut, PerfilIn, PerfilOut, SyncRunOut
from ..services import supabase_admin
from ..services.matcher import PreFiltro
from ..services.sync import atestado_dict, executar_sync, iniciar_execucao, obter_perfil

router = APIRouter(tags=["sistema"])


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    try:
        db.execute(text("select 1"))
        status_db = "ok"
    except Exception:  # noqa: BLE001
        status_db = "erro"
    return {"status": "ok", "db": status_db}


@router.get("/infra/supabase", dependencies=[Depends(usuario_atual)])
def supabase_status() -> dict:
    try:
        return supabase_admin.status_projeto()
    except supabase_admin.SupabaseAdminError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post("/infra/supabase/reativar", dependencies=[Depends(usuario_atual)])
def supabase_reativar() -> dict:
    try:
        return supabase_admin.reativar_projeto()
    except supabase_admin.SupabaseAdminError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.get("/perfil", response_model=PerfilOut, dependencies=[Depends(usuario_atual)])
def ler_perfil(db: Session = Depends(get_db)):
    return obter_perfil(db)


@router.get("/perfil/termos", dependencies=[Depends(usuario_atual)])
def termos_perfil(db: Session = Depends(get_db)) -> dict:
    perfil = obter_perfil(db)
    atestados = list(db.scalars(select(Atestado).where(Atestado.status == "pronto")))
    consolidado = PreFiltro([atestado_dict(a) for a in atestados])
    return {
        "atestados": len(atestados),
        "termos": consolidado.termos_busca(
            perfil.palavras_chave_extra or [], perfil.usar_palavras_atestados, perfil.max_palavras_busca
        )
        if atestados
        else [],
    }


@router.put("/perfil", response_model=PerfilOut, dependencies=[Depends(usuario_atual)])
def salvar_perfil(dados: PerfilIn, db: Session = Depends(get_db)):
    perfil = obter_perfil(db)
    valores = dados.model_dump()
    valores["ufs"] = sorted({u.strip().upper()[:2] for u in dados.ufs if u.strip()})
    for chave in ("palavras_chave_extra", "palavras_excluidas"):
        valores[chave] = [p.strip() for p in valores[chave] if p.strip()]
    fontes, urls = [], set()
    for f in valores["fontes_web"]:
        url = f["url"].strip()
        if url not in urls:
            urls.add(url)
            fontes.append({"nome": f["nome"].strip(), "url": url, "uf": (f.get("uf") or "").strip().upper() or None})
    valores["fontes_web"] = fontes
    for campo, valor in valores.items():
        setattr(perfil, campo, valor)
    db.commit()
    return perfil


@router.post("/sync", response_model=SyncRunOut, status_code=202)
def disparar_sync(background: BackgroundTasks, quem: str = Depends(usuario_ou_cron)):
    run, novo = iniciar_execucao("cron" if quem == "cron" else "manual")
    if novo:
        background.add_task(executar_sync, run.id)
    return run


@router.get("/sync/status", response_model=list[SyncRunOut], dependencies=[Depends(usuario_ou_cron)])
def status_sync(db: Session = Depends(get_db)):
    return list(db.scalars(select(SyncRun).order_by(SyncRun.id.desc()).limit(10)))


@router.get("/kpis/resumo", response_model=KpisOut, dependencies=[Depends(usuario_atual)])
def kpis(db: Session = Depends(get_db)):
    perfil = obter_perfil(db)
    agora_ = agora()
    aberto = or_(Edital.data_encerramento_proposta.is_(None), Edital.data_encerramento_proposta > agora_)

    def contar(*cond) -> int:
        return db.scalar(select(func.count()).select_from(Edital).where(*cond)) or 0

    analisado = Edital.status_analise == "concluida"
    nao_descartado = Edital.status_usuario != "descartado"
    validado = (Edital.exige_cat.is_not(None), Edital.analise_parcial.is_(False))
    ultima = db.scalars(select(SyncRun).order_by(SyncRun.id.desc())).first()
    return KpisOut(
        atestados=db.scalar(select(func.count()).select_from(Atestado).where(Atestado.status == "pronto")) or 0,
        atestados_processando=db.scalar(
            select(func.count()).select_from(Atestado).where(Atestado.status == "processando")
        )
        or 0,
        editais_monitorados=contar(aberto),
        analisados=contar(aberto, analisado),
        aderentes=contar(
            aberto,
            analisado,
            nao_descartado,
            Edital.escopo_compativel.is_not(False),
            Edital.exige_cat.is_not(None),
            Edital.analise_parcial.is_(False),
            Edital.score >= perfil.score_minimo,
        ),
        alta=contar(aberto, analisado, nao_descartado, *validado, Edital.faixa == "alta"),
        ressalvas=contar(aberto, analisado, nao_descartado, *validado, Edital.faixa == "ressalvas"),
        baixa=contar(aberto, analisado, nao_descartado, *validado, Edital.faixa == "baixa"),
        recebendo_propostas=contar(
            aberto,
            analisado,
            nao_descartado,
            or_(Edital.data_abertura_proposta.is_(None), Edital.data_abertura_proposta <= agora_),
        ),
        encerrando_7_dias=contar(
            analisado,
            nao_descartado,
            Edital.score >= perfil.score_minimo,
            Edital.escopo_compativel.is_not(False),
            Edital.exige_cat.is_not(None),
            Edital.analise_parcial.is_(False),
            Edital.data_encerramento_proposta > agora_,
            Edital.data_encerramento_proposta <= agora_ + timedelta(days=7),
        ),
        score_minimo=perfil.score_minimo,
        ultima_sync=ultima,
    )
