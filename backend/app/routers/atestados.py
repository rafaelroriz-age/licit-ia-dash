from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..auth import usuario_atual
from ..config import get_settings
from ..db import get_db
from ..models import Atestado, AtestadoArquivo, Edital
from ..schemas import AtestadoDetalheOut, AtestadoOut, AtestadoUpdate, CategoriaAcervo
from ..services import jobs, pdf
from ..services.sync import agendar_reavaliacao_acervo

router = APIRouter(prefix="/atestados", tags=["atestados"], dependencies=[Depends(usuario_atual)])


def _obter(db: Session, atestado_id: int) -> Atestado:
    a = db.get(Atestado, atestado_id)
    if a is None:
        raise HTTPException(404, "Atestado não encontrado")
    return a


@router.get("", response_model=list[AtestadoOut])
def listar(categoria: CategoriaAcervo | None = None, db: Session = Depends(get_db)):
    stmt = select(Atestado).order_by(Atestado.criado_em.desc(), Atestado.id.desc())
    if categoria:
        stmt = stmt.where(Atestado.categoria_acervo == categoria)
    return list(db.scalars(stmt))


def invalidar_analises(db: Session) -> None:
    # O histórico permanece guardado, mas não deve ser apresentado como comprovação atual.
    db.execute(update(Edital).where(Edital.status_analise == "concluida").values(status_analise="aguardando"))


@router.post("", response_model=list[AtestadoOut], status_code=201)
async def enviar(
    background: BackgroundTasks,
    arquivos: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
):
    limite = get_settings().max_upload_mb * 1024 * 1024
    criados: list[Atestado] = []
    for up in arquivos:
        dados = await up.read()
        nome = (up.filename or "atestado.pdf")[:300]
        if len(dados) > limite:
            raise HTTPException(413, f"{nome}: arquivo maior que {get_settings().max_upload_mb} MB")
        if not pdf.eh_pdf(dados):
            raise HTTPException(415, f"{nome}: envie arquivos PDF")
        a = Atestado(
            arquivo_nome=nome,
            titulo=nome.rsplit(".", 1)[0],
            status="processando",
            atividades=[],
            palavras_chave=[],
            tags=[],
        )
        a.arquivo = AtestadoArquivo(nome=nome, tamanho=len(dados), dados=dados)
        db.add(a)
        criados.append(a)
    db.flush()
    for a in criados:
        jobs.enfileirar(db, "atestado", a.id)
    agendar_reavaliacao_acervo(db)
    db.commit()
    background.add_task(jobs.despertar)
    return criados


@router.get("/{atestado_id}", response_model=AtestadoDetalheOut)
def detalhe(atestado_id: int, db: Session = Depends(get_db)):
    return _obter(db, atestado_id)


@router.patch("/{atestado_id}", response_model=AtestadoOut)
def atualizar(atestado_id: int, dados: AtestadoUpdate, background: BackgroundTasks, db: Session = Depends(get_db)):
    a = _obter(db, atestado_id)
    alterados = dados.model_dump(exclude_unset=True)
    if "numero_cat" in alterados:
        alterados["numero_cat"] = (alterados["numero_cat"] or "").strip() or None
    numero = alterados.get("numero_cat", a.numero_cat)
    categoria = alterados.get("categoria_acervo", a.categoria_acervo)
    if "numero_cat" in alterados and numero != a.numero_cat and "categoria_acervo" not in alterados:
        categoria = "pendente"
        alterados["categoria_acervo"] = categoria
    if categoria is None:
        raise HTTPException(422, "Selecione uma categoria do acervo.")
    if categoria == "acervo_tecnico_com_cat" and (not numero or a.status != "pronto"):
        raise HTTPException(422, "Confirme a CAT no PDF processado e informe seu número.")
    if categoria == "acervo_tecnico_sem_cat" and numero:
        raise HTTPException(422, "Remova o número da CAT ou escolha a categoria com CAT.")
    mudou_categoria = categoria != a.categoria_acervo or numero != a.numero_cat
    for campo, valor in alterados.items():
        if campo == "uf" and valor:
            valor = valor.upper()
        setattr(a, campo, valor)
    if a.status == "erro" and a.objeto:
        a.status = "pronto"
        a.erro = None
    if mudou_categoria:
        invalidar_analises(db)
    if a.status == "pronto" and any(
        c in alterados
        for c in ("objeto", "atividades", "palavras_chave", "tags", "titulo", "categoria_acervo", "numero_cat")
    ):
        agendar_reavaliacao_acervo(db)
    db.commit()
    background.add_task(jobs.despertar)
    return a


@router.delete("/{atestado_id}", status_code=204)
def excluir(atestado_id: int, background: BackgroundTasks, db: Session = Depends(get_db)):
    db.delete(_obter(db, atestado_id))
    invalidar_analises(db)
    agendar_reavaliacao_acervo(db)
    db.commit()
    background.add_task(jobs.despertar)
    return Response(status_code=204)


@router.get("/{atestado_id}/arquivo")
def baixar(atestado_id: int, db: Session = Depends(get_db)):
    a = _obter(db, atestado_id)
    if a.arquivo is None:
        raise HTTPException(404, "Arquivo não encontrado")
    nome = a.arquivo.nome.encode("ascii", "ignore").decode() or "atestado.pdf"
    return Response(
        a.arquivo.dados,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{nome}"'},
    )


@router.post("/{atestado_id}/reprocessar", response_model=AtestadoOut)
def reprocessar(atestado_id: int, background: BackgroundTasks, db: Session = Depends(get_db)):
    a = _obter(db, atestado_id)
    a.status = "processando"
    a.categoria_acervo = "pendente"
    a.erro = None
    a.texto_extraido = None  # reler refaz o OCR
    invalidar_analises(db)
    jobs.enfileirar(db, "atestado", a.id)
    agendar_reavaliacao_acervo(db)
    db.commit()
    background.add_task(jobs.despertar)
    return a
