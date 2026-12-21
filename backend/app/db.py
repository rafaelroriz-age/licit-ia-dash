from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

# O Brasil não tem horário de verão desde 2019: usamos UTC-3 fixo.
# Todas as datas são gravadas "ingênuas" (sem tz) no horário de Brasília, igual ao PNCP.
BRT = timezone(timedelta(hours=-3))


def agora() -> datetime:
    return datetime.now(BRT).replace(tzinfo=None, microsecond=0)


class Base(DeclarativeBase):
    pass


def _make_engine(url: str):
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=3,
        max_overflow=2,
        pool_recycle=300,
        connect_args={"connect_timeout": 8},
    )


engine = _make_engine(get_settings().sqlalchemy_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def reset_engine(url: str) -> None:
    """Usado nos testes para apontar para outro banco."""
    global engine
    engine = _make_engine(url)
    SessionLocal.configure(bind=engine)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
