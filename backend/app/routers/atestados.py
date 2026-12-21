from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import usuario_atual
from ..config import get_settings
from ..db import get_db
from ..models import Atestado, AtestadoArquivo
from ..schemas import AtestadoDetalheOut, AtestadoOut, AtestadoUpdate
from ..services import pdf
from ..services.atestados import processar_atestado
from ..services.sync import agendar_reavaliacao_acervo

router = APIRouter(prefix="/atestados", tags=["atestados"], dependencies=[Depends(usuario_atual)])


def _obter(db: Session, atestado_id: int) -> Atestado:
    a = db.get(Atestado, atestado_id)
    if a is None:
        raise HTTPException(404, "Atestado não encontrado")
    return a


@router.get("", response_model=list[AtestadoOut])
def listar(db: Session = Depends(get_db)):
    return list(db.scalars(select(Atestado).order_by(Atestado.criado_em.desc(), Atestado.id.desc())))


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
    db.commit()
    for a in criados:
        background.add_task(processar_atestado, a.id)
    background.add_task(agendar_reavaliacao_acervo)
    return criados


@router.get("/{atestado_id}", response_model=AtestadoDetalheOut)
def detalhe(atestado_id: int, db: Session = Depends(get_db)):
    return _obter(db, atestado_id)


@router.patch("/{atestado_id}", response_model=AtestadoOut)
def atualizar(atestado_id: int, dados: AtestadoUpdate, background: BackgroundTasks, db: Session = Depends(get_db)):
    a = _obter(db, atestado_id)
    alterados = dados.model_dump(exclude_unset=True)
    for campo, valor in alterados.items():
        if campo == "uf" and valor:
            valor = valor.upper()
        setattr(a, campo, valor)
    if a.status == "erro" and a.objeto:
        a.status = "pronto"
        a.erro = None
    db.commit()
    if a.status == "pronto" and any(
        c in alterados for c in ("objeto", "atividades", "palavras_chave", "tags", "titulo")
    ):
        background.add_task(agendar_reavaliacao_acervo)
    return a


@router.delete("/{atestado_id}", status_code=204)
def excluir(atestado_id: int, background: BackgroundTasks, db: Session = Depends(get_db)):
    db.delete(_obter(db, atestado_id))
    db.commit()
    background.add_task(agendar_reavaliacao_acervo)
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
    a.erro = None
    db.commit()
    background.add_task(processar_atestado, a.id)
    background.add_task(agendar_reavaliacao_acervo)
    return a
