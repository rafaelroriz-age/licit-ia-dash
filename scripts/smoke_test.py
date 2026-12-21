"""Teste ponta a ponta contra a API publicada.

Uso: python scripts/smoke_test.py --api https://licit-ia-api.onrender.com [--sync]
"""

import argparse
import sys
import time

import httpx
from _comum import ler_env, login

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def ok(cond: bool, msg: str) -> None:
    print(("OK   " if cond else "FALHA") + " " + msg)
    if not cond:
        raise SystemExit(1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", required=True)
    ap.add_argument("--origin", default="https://rafaelroriz-age.github.io")
    ap.add_argument("--sync", action="store_true", help="dispara uma busca no PNCP e espera terminar")
    args = ap.parse_args()
    base = args.api.rstrip("/") + "/api"
    env = ler_env()

    h = httpx.get(f"{base}/health", timeout=120).json()
    ok(h == {"status": "ok", "db": "ok"}, f"health {h}")
    ok(httpx.get(f"{base}/atestados", timeout=60).status_code == 401, "rota sem token → 401")
    r = httpx.post(f"{base}/auth/login", json={"usuario": "admin", "senha": "senha-errada"}, timeout=60)
    ok(r.status_code == 401, "senha errada → 401")
    pre = httpx.options(
        f"{base}/auth/login",
        headers={"Origin": args.origin, "Access-Control-Request-Method": "POST",
                 "Access-Control-Request-Headers": "content-type"},
        timeout=60,
    )
    ok(pre.headers.get("access-control-allow-origin") == args.origin, f"CORS para {args.origin}")

    c = login(args.api, env)
    ats = c.get("/atestados").json()
    prontos = [a for a in ats if a["status"] == "pronto"]
    ok(len(prontos) >= 1, f"{len(prontos)}/{len(ats)} atestados prontos")
    ok(all(a["objeto"] for a in prontos), "todos os atestados prontos têm objeto extraído")

    if args.sync:
        c.post("/sync").raise_for_status()
        inicio = time.time()
        while time.time() - inicio < 3600:
            run = c.get("/sync/status").json()[0]
            print("   ", run["etapa"])
            if run["status"] != "executando":
                break
            time.sleep(20)
        ok(run["status"] == "concluido", f"sync {run['status']}: {run['encontrados']} encontrados, "
           f"{run['analisados']} analisados, {run['aderentes']} aderentes")

    k = c.get("/kpis/resumo").json()
    print("    KPIs:", {x: k[x] for x in ("atestados", "editais_monitorados", "analisados", "aderentes", "alta", "ressalvas", "baixa")})
    analisados = c.get("/editais?filtro=analisados").json()
    concluidos = [e for e in analisados if e["status_analise"] == "concluida"]
    ok(len(concluidos) >= 1, f"{len(concluidos)} editais analisados pela IA")
    det = c.get(f"/editais/{concluidos[0]['id']}").json()
    ok(len(det["requisitos"]) >= 1 and any(r["matriz"] for r in det["requisitos"]), "edital com requisitos e matriz")

    novo = c.post("/editais", json={"titulo": "Teste smoke", "objeto": "Teste automatizado de cadastro manual",
                                    "analisar": False})
    ok(novo.status_code == 201, "cria edital manual")
    eid = novo.json()["id"]
    ok(c.patch(f"/editais/{eid}", json={"notas": "smoke"}).json()["notas"] == "smoke", "atualiza edital")
    ok(c.delete(f"/editais/{eid}").status_code == 204, "exclui edital")
    ok(c.get(f"/editais/{eid}").status_code == 404, "edital excluído não existe mais")
    print("\nTudo certo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
