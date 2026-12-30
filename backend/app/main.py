import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from . import db as dbmod
from .config import get_settings
from .db import Base, SessionLocal
from .migrations import migrar_acervo_cat
from .routers import atestados, auth, editais, sistema
from .services import jobs
from .services.sync import obter_perfil

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    get_settings().validar_producao()
    Base.metadata.create_all(bind=dbmod.engine)
    migrar_acervo_cat(dbmod.engine)
    with SessionLocal() as s:
        obter_perfil(s)
    jobs.recuperar_orfaos()
    jobs.iniciar_worker()
    yield
    jobs.parar_worker()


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
