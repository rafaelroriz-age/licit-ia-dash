from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..auth import usuario_atual
from ..config import get_settings
from ..db import agora, get_db
from ..models import Atestado, Edital, Requisito
from ..schemas import (
    AtestadoRefOut,
    EditalCreate,
    EditalDetalheOut,
    EditalResumoOut,
    EditalUpdate,
    ImportarPncpIn,
)
from ..services import jobs, pdf, pncp
from ..services.analyzer import aplicar_dados_pncp, recortar_trechos
from ..services.atestados import extrair_texto_pdf
from ..services.sync import obter_perfil

router = APIRouter(prefix="/editais", tags=["editais"], dependencies=[Depends(usuario_atual)])


def _obter(db: Session, edital_id: int) -> Edital:
    e = db.get(Edital, edital_id)
    if e is None:
        raise HTTPException(404, "Edital não encontrado")
    return e


def _em_analise(e: Edital) -> bool:
    return e.status_analise == "analisando" and e.analise_lease_ate is not None and e.analise_lease_ate >= agora()


def _pedir_analise(db: Session, background: BackgroundTasks, e: Edital, baixar: bool) -> None:
    e.status_analise = "aguardando"
    e.erro = None
    jobs.enfileirar(db, "analise", e.id, {"baixar_documentos": baixar})
    db.commit()
    background.add_task(jobs.despertar)


def _aberto():
    return or_(Edital.data_encerramento_proposta.is_(None), Edital.data_encerramento_proposta > agora())


@router.get("", response_model=list[EditalResumoOut])
def listar(
    filtro: str = Query(
        "aderentes", pattern="^(aderentes|outras_fontes|analisados|todos|acompanhando|descartados|encerrados)$"
    ),
    q: str | None = None,
    uf: str | None = None,
    limite: int = Query(300, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    perfil = obter_perfil(db)
    stmt = select(Edital)
    if filtro == "aderentes":
        stmt = stmt.where(
            Edital.status_analise == "concluida",
            Edital.score >= perfil.score_minimo,
            Edital.escopo_compativel.is_not(False),
            Edital.exige_cat.is_not(None),
            Edital.analise_parcial.is_(False),
            Edital.status_usuario != "descartado",
            _aberto(),
        )
    elif filtro == "outras_fontes":
        stmt = stmt.where(
            Edital.fonte.in_(("diario", "web")),
            Edital.status_usuario != "descartado",
            Edital.status_analise != "descartado_prefiltro",
            _aberto(),
        )
    elif filtro == "analisados":
        stmt = stmt.where(Edital.status_analise.in_(("concluida", "erro", "analisando")), _aberto())
    elif filtro == "acompanhando":
        stmt = stmt.where(Edital.status_usuario.in_(("acompanhando", "participar")))
    elif filtro == "descartados":
        stmt = stmt.where(
            or_(
                Edital.status_usuario == "descartado",
                Edital.status_analise == "descartado_prefiltro",
                and_(Edital.status_analise == "concluida", Edital.score < perfil.score_minimo),
            )
        )
    elif filtro == "encerrados":
        stmt = stmt.where(Edital.data_encerramento_proposta <= agora())
    else:
        stmt = stmt.where(_aberto())
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Edital.objeto.ilike(like),
                Edital.orgao_nome.ilike(like),
                Edital.municipio.ilike(like),
                Edital.titulo.ilike(like),
            )
        )
    if uf:
        stmt = stmt.where(func.upper(Edital.uf) == uf.upper())
    if filtro == "outras_fontes":
        stmt = stmt.order_by(Edital.pre_score.desc().nulls_last(), Edital.id.desc())
    elif filtro in ("aderentes", "analisados"):
        stmt = stmt.order_by(Edital.score.desc().nulls_last(), Edital.data_encerramento_proposta.asc())
    else:
        stmt = stmt.order_by(Edital.data_encerramento_proposta.asc().nulls_last(), Edital.id.desc())
    return list(db.scalars(stmt.limit(limite)))


@router.post("", response_model=EditalDetalheOut, status_code=201)
def criar_manual(dados: EditalCreate, background: BackgroundTasks, db: Session = Depends(get_db)):
    campos = dados.model_dump(exclude={"analisar", "cronograma"})
    e = Edital(**campos, fonte="manual", cronograma=dados.cronograma or {}, status_analise="pendente")
    if e.uf:
        e.uf = e.uf.upper()
    if e.texto_edital:
        e.texto_edital = recortar_trechos(e.texto_edital)
    db.add(e)
    db.commit()
    if dados.analisar:
        _pedir_analise(db, background, e, baixar=False)
    return _detalhe(db, e)


@router.post("/importar-pncp", response_model=EditalDetalheOut, status_code=201)
def importar_pncp(dados: ImportarPncpIn, background: BackgroundTasks, db: Session = Depends(get_db)):
    try:
        cnpj, ano, seq = pncp.parse_referencia(dados.referencia)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    try:
        det = pncp.detalhe_compra(cnpj, ano, seq)
    except pncp.PncpError as exc:
        raise HTTPException(502, f"PNCP: {exc}") from exc
    e = db.scalars(select(Edital).where(Edital.numero_controle_pncp == det.numero_controle_pncp)).first()
    if e is None:
        e = Edital(fonte="pncp", cronograma={}, palavra_chave_origem="importação manual")
        db.add(e)
    aplicar_dados_pncp(e, det)
    db.flush()
    _pedir_analise(db, background, e, baixar=True)
    return _detalhe(db, e)


@router.get("/{edital_id}", response_model=EditalDetalheOut)
def detalhe(edital_id: int, db: Session = Depends(get_db)):
    return _detalhe(db, _obter(db, edital_id))


def _detalhe(db: Session, e: Edital) -> EditalDetalheOut:
    e = db.scalars(
        select(Edital).where(Edital.id == e.id).options(selectinload(Edital.requisitos).selectinload(Requisito.matriz))
    ).one()
    ids = {m.atestado_id for r in e.requisitos for m in r.matriz}
    atestados = list(db.scalars(select(Atestado).where(Atestado.status == "pronto")))
    atestados = [a for a in atestados if a.id in ids] or atestados
    out = EditalDetalheOut.model_validate(e)
    out.atestados = [AtestadoRefOut.model_validate(a) for a in sorted(atestados, key=lambda a: a.id)]
    return out


@router.patch("/{edital_id}", response_model=EditalDetalheOut)
def atualizar(edital_id: int, dados: EditalUpdate, db: Session = Depends(get_db)):
    e = _obter(db, edital_id)
    for campo, valor in dados.model_dump(exclude_unset=True).items():
        if campo == "uf" and valor:
            valor = valor.upper()
        if campo == "cronograma" and valor is not None:
            valor = {**(e.cronograma or {}), **valor}
        setattr(e, campo, valor)
    db.commit()
    return _detalhe(db, e)


@router.delete("/{edital_id}", status_code=204)
def excluir(edital_id: int, db: Session = Depends(get_db)):
    db.delete(_obter(db, edital_id))
    db.commit()
    return Response(status_code=204)


@router.post("/{edital_id}/analisar", response_model=EditalResumoOut)
def analisar(edital_id: int, background: BackgroundTasks, db: Session = Depends(get_db)):
    e = _obter(db, edital_id)
    if not _em_analise(e):  # clique repetido não paga a IA duas vezes
        _pedir_analise(db, background, e, baixar=e.fonte in ("pncp", "web"))
    return e


@router.post("/{edital_id}/arquivo", response_model=EditalResumoOut)
async def enviar_arquivo(
    edital_id: int,
    background: BackgroundTasks,
    arquivo: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Anexa o PDF do edital (cadastro manual): o texto é extraído e o edital reanalisado."""
    e = _obter(db, edital_id)
    dados = await arquivo.read()
    if len(dados) > get_settings().max_upload_mb * 1024 * 1024:
        raise HTTPException(413, "Arquivo grande demais")
    if not pdf.eh_pdf(dados):
        raise HTTPException(415, "Envie um PDF")
    texto, _, _ = extrair_texto_pdf(dados, get_settings().max_paginas_ocr_edital)
    # A leitura do PDF demora: relê o estado atual para cancelar uma análise iniciada nesse intervalo.
    db.refresh(e, with_for_update=True)
    e.texto_edital = recortar_trechos(texto)
    e.documento_analisado = arquivo.filename
    e.analise_parcial = False
    # Documento novo: se havia análise em curso, o resultado dela é descartado.
    _pedir_analise(db, background, e, baixar=False)
    return e
