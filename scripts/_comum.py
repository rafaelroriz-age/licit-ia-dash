"""Utilidades dos scripts: lê credenciais do .env local (nunca versionado)."""

import os
from pathlib import Path

import httpx

RAIZ = Path(__file__).resolve().parent.parent


def ler_env() -> dict[str, str]:
    env: dict[str, str] = {}
    arq = RAIZ / ".env"
    if arq.exists():
        for linha in arq.read_text(encoding="utf-8").splitlines():
            if "=" in linha and not linha.lstrip().startswith("#"):
                k, v = linha.split("=", 1)
                env[k.strip()] = v.strip()
    env.update({k: v for k, v in os.environ.items() if k in env or k.startswith(("API_", "ADMIN_"))})
    return env


def login(api: str, env: dict[str, str]) -> httpx.Client:
    c = httpx.Client(base_url=api.rstrip("/") + "/api", timeout=180)
    for _ in range(20):  # o Render gratuito pode estar dormindo
        try:
            if c.get("/health").status_code == 200:
                break
        except httpx.HTTPError:
            pass
    r = c.post("/auth/login", json={"usuario": env.get("ADMIN_USERNAME", "admin"), "senha": env["ADMIN_PASSWORD"]})
    r.raise_for_status()
    c.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return c
