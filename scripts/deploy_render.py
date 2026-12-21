"""Cria/atualiza o serviço gratuito no Render e configura o GitHub (variáveis e segredos).

Lê tudo do .env local (nunca versionado). Requer `gh` autenticado.
Uso: python scripts/deploy_render.py
"""

import subprocess
import sys
import time

import httpx
from _comum import ler_env

REPO = "rafaelroriz-age/licit-ia-dash"
NOME = "licit-ia-api"
API = "https://api.render.com/v1"


def gh(*args: str, entrada: str | None = None) -> None:
    subprocess.run(["gh", *args, "-R", REPO], input=entrada, text=True, check=True, capture_output=True)


def main() -> int:
    env = ler_env()
    for k in ("RENDER_API_KEY", "DEEPSEEK_API_KEY", "DATABASE_URL", "ADMIN_PASSWORD_HASH", "JWT_SECRET", "CRON_TOKEN"):
        if not env.get(k):
            print(f"Falta {k} no .env")
            return 1
    c = httpx.Client(base_url=API, headers={"Authorization": f"Bearer {env['RENDER_API_KEY']}",
                                            "Accept": "application/json"}, timeout=60)
    owners = c.get("/owners", params={"limit": 20}).raise_for_status().json()
    owner_id = owners[0]["owner"]["id"]
    env_vars = [
        {"key": "PYTHON_VERSION", "value": "3.12.8"},
        {"key": "DATABASE_URL", "value": env["DATABASE_URL"]},
        {"key": "DEEPSEEK_API_KEY", "value": env["DEEPSEEK_API_KEY"]},
        {"key": "DEEPSEEK_MODEL", "value": env.get("DEEPSEEK_MODEL") or "deepseek-flash"},
        {"key": "ADMIN_USERNAME", "value": env.get("ADMIN_USERNAME") or "admin"},
        {"key": "ADMIN_PASSWORD_HASH", "value": env["ADMIN_PASSWORD_HASH"]},
        {"key": "JWT_SECRET", "value": env["JWT_SECRET"]},
        {"key": "CRON_TOKEN", "value": env["CRON_TOKEN"]},
        {"key": "CORS_ORIGINS", "value": "https://rafaelroriz-age.github.io"},
        {"key": "AUTO_REAVALIAR_ATESTADOS", "value": env.get("AUTO_REAVALIAR_ATESTADOS") or "true"},
    ]
    for key in (
        "APP_USERS",
        "SUPABASE_PROJECT_REF",
        "SUPABASE_ACCESS_TOKEN",
        "SUPABASE_REFRESH_TOKEN",
        "SUPABASE_OAUTH_CLIENT_ID",
        "SUPABASE_OAUTH_CLIENT_SECRET",
        "RENDER_API_KEY",
    ):
        if env.get(key):
            env_vars.append({"key": key, "value": env[key]})
    existentes = c.get("/services", params={"name": NOME, "limit": 20}).raise_for_status().json()
    servico = next((s["service"] for s in existentes if s["service"]["name"] == NOME), None)
    if servico is None:
        payload = {
            "type": "web_service",
            "name": NOME,
            "ownerId": owner_id,
            "repo": f"https://github.com/{REPO}",
            "branch": "main",
            "rootDir": "backend",
            "autoDeploy": "no",
            "envVars": env_vars,
            "serviceDetails": {
                "runtime": "python",
                "plan": "free",
                "region": "virginia",
                "healthCheckPath": "/api/health",
                "envSpecificDetails": {
                    "buildCommand": "pip install -r requirements.txt",
                    "startCommand": "uvicorn app.main:app --host 0.0.0.0 --port $PORT",
                },
            },
        }
        r = c.post("/services", json=payload)
        if r.status_code >= 400:
            print("Erro ao criar serviço:", r.status_code, r.text[:500])
            return 1
        servico = r.json()["service"]
        print("Serviço criado:", servico["id"])
    else:
        print("Serviço já existe:", servico["id"], "— atualizando variáveis e disparando deploy")
        atuais = c.get(f"/services/{servico['id']}/env-vars").raise_for_status().json()
        preservar = {
            item["envVar"]["key"]: item["envVar"].get("value") or ""
            for item in atuais
            if item.get("envVar", {}).get("key") in ("SUPABASE_ACCESS_TOKEN", "SUPABASE_REFRESH_TOKEN")
        }
        for ev in env_vars:
            if ev["key"] in preservar and preservar[ev["key"]]:
                ev["value"] = preservar[ev["key"]]
        env_vars.append({"key": "RENDER_SERVICE_ID", "value": servico["id"]})
        c.put(f"/services/{servico['id']}/env-vars", json=env_vars).raise_for_status()
        c.post(f"/services/{servico['id']}/deploys", json={}).raise_for_status()

    sid = servico["id"]
    url = servico["serviceDetails"]["url"].rstrip("/")
    print("URL:", url)

    gh("variable", "set", "API_URL", "--body", url)
    gh("secret", "set", "RENDER_API_KEY", entrada=env["RENDER_API_KEY"])
    gh("secret", "set", "RENDER_SERVICE_ID", entrada=sid)
    gh("secret", "set", "CRON_TOKEN", entrada=env["CRON_TOKEN"])
    print("GitHub: API_URL, RENDER_API_KEY, RENDER_SERVICE_ID e CRON_TOKEN configurados")
    gh("workflow", "run", "pages.yml")
    print("Frontend sendo republicado com a URL da API")

    print("Aguardando o deploy ficar no ar (build gratuito leva alguns minutos)…")
    inicio = time.time()
    while time.time() - inicio < 1500:
        deploys = c.get(f"/services/{sid}/deploys", params={"limit": 1}).json()
        status = deploys[0]["deploy"]["status"] if deploys else "?"
        print("  deploy:", status)
        if status == "live":
            break
        if status in ("build_failed", "update_failed", "canceled", "deactivated"):
            print("Deploy falhou — veja os logs no painel do Render")
            return 1
        time.sleep(20)
    for _ in range(20):
        try:
            if httpx.get(f"{url}/api/health", timeout=60).json().get("db") == "ok":
                print("API no ar:", url)
                return 0
        except (httpx.HTTPError, ValueError):
            pass
        time.sleep(10)
    print("API não respondeu ao health check")
    return 1


if __name__ == "__main__":
    sys.exit(main())
