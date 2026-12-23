import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from . import db as dbmod
from .config import get_settings
from .db import Base, SessionLocal, agora
from .migrations import migrar_acervo_cat
from .models import Atestado, Edital, SyncRun
from .routers import atestados, auth, editais, sistema
from .services.sync import obter_perfil

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def _limpar_tarefas_interrompidas() -> None:
    """Um deploy/reinício mata tarefas em background; não deixe runs/atestados presos em 'executando'."""
    with SessionLocal() as s:
        for run in s.scalars(select(SyncRun).where(SyncRun.status == "executando")):
            run.status = "erro"
            run.finalizado_em = agora()
            run.etapa = "Busca interrompida por reinício. Busque novamente para continuar a fila."
        for edital in s.scalars(select(Edital).where(Edital.status_analise == "analisando")):
            edital.status_analise = "aguardando"
            edital.erro = "Validação interrompida; será retomada na próxima busca."
        for a in s.scalars(select(Atestado).where(Atestado.status == "processando")):
            a.status = "erro"
            a.erro = "Leitura interrompida pelo reinício do servidor; clique em Reler."
        s.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=dbmod.engine)
    migrar_acervo_cat(dbmod.engine)
    _limpar_tarefas_interrompidas()
    with SessionLocal() as s:
        obter_perfil(s)
    yield


def criar_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Painel Match Licitações IA",
        version="1.0.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_list,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for r in (auth.router, atestados.router, editais.router, sistema.router):
        app.include_router(r, prefix="/api")

    @app.get("/", include_in_schema=False)
    def raiz():
        return RedirectResponse("/api/docs")

    return app


app = criar_app()
