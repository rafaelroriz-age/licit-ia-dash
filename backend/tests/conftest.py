import io
import json
import os
import tempfile
from pathlib import Path

import bcrypt
import pytest

_TMP = Path(tempfile.mkdtemp())
# TEST_DATABASE_URL aponta para um PostgreSQL descartável: as tabelas são apagadas a cada teste.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD_HASH"] = bcrypt.hashpw(b"senha-teste", bcrypt.gensalt(rounds=4)).decode()
_HASH_CARLOS = bcrypt.hashpw(b"senha-carlos-teste", bcrypt.gensalt(rounds=4)).decode()
os.environ["APP_USERS"] = json.dumps(
    [{"usuario": "Carlos.duarte", "senha_hash": _HASH_CARLOS, "nome": "Carlos Duarte", "perfil": "usuario"}]
)
os.environ["JWT_SECRET"] = "segredo-de-teste-com-mais-de-32-bytes"
os.environ["CRON_TOKEN"] = "cron-teste"
os.environ["DEEPSEEK_API_KEY"] = "chave-falsa"
os.environ["AUTO_REAVALIAR_ATESTADOS"] = "0"
os.environ["JOBS_WORKER"] = "0"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services.fontes_externas import buscar_diarios as buscar_diarios_real  # noqa: E402, F401

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth(client):
    r = client.post("/api/auth/login", json={"usuario": "admin", "senha": "senha-teste"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


def pdf_escaneado() -> bytes:
    """PDF com uma página só de imagem (simula CAT escaneada)."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (600, 800), "white")
    ImageDraw.Draw(img).text((40, 40), "CERTIDAO DE ACERVO TECNICO", fill="black")
    buf = io.BytesIO()
    img.save(buf, "PDF")
    return buf.getvalue()


@pytest.fixture(autouse=True)
def _sem_rede_fontes_externas(monkeypatch):
    """Nenhum teste chama a API real do Querido Diário nem sites de terceiros."""
    from app.services import fontes_externas

    monkeypatch.setattr(fontes_externas, "buscar_diarios", lambda *a, **kw: [])
