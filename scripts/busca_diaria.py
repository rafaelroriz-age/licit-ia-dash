"""Dispara a busca diária na API e acompanha até o fim (usado pelo GitHub Actions; só biblioteca padrão).

Saída 0: busca concluída, ou parcial (parte das fontes falhou, mas o PNCP foi consultado).
         A parcial vira aviso no resumo da execução, com o motivo.
Saída 1: busca com erro, API fora do ar ou tempo esgotado.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request

INTERVALO_S = 30
LIMITE_S = 90 * 60
FALHAS_SEGUIDAS_MAX = 10  # ~5 min: cobre um reinício ou deploy da API no meio da busca


def chamar(caminho: str, metodo: str = "GET"):
    req = urllib.request.Request(
        os.environ["API_URL"].rstrip("/") + caminho,
        method=metodo,
        headers={"X-Cron-Token": os.environ.get("CRON_TOKEN", ""), "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=90) as r:  # noqa: S310 - URL vem da variável do repositório
        return json.load(r)


def tentar(caminho: str, metodo: str = "GET", tentativas: int = 10, espera: float = 10):
    for i in range(1, tentativas + 1):
        try:
            return chamar(caminho, metodo)
        except (OSError, ValueError) as exc:
            if isinstance(exc, urllib.error.HTTPError) and exc.code in (401, 403):
                raise  # token errado não melhora repetindo
            print(f"{caminho}: {exc} (tentativa {i} de {tentativas})", flush=True)
            if i == tentativas:
                raise
            time.sleep(espera)


def escapar(msg: str) -> str:
    return msg.replace("%", "%25").replace("\r", "").replace("\n", "%0A")


def avisar(nivel: str, titulo: str, msg: str) -> None:
    print(f"::{nivel} title={titulo}::{escapar(msg)}", flush=True)
    resumo = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumo:
        with open(resumo, "a", encoding="utf-8") as f:
            f.write(f"### {titulo}\n\n{msg}\n")


def motivos(run: dict) -> str:
    chaves = ("falhou", "indispon", "não lida")
    linhas = [ln for ln in (run.get("log") or "").splitlines() if any(c in ln for c in chaves)]
    return "\n".join([run.get("etapa") or "", *linhas[:10]]).strip()


def acompanhar(run_id: int) -> int:
    inicio, falhas = time.monotonic(), 0
    while time.monotonic() - inicio < LIMITE_S:
        time.sleep(INTERVALO_S)
        try:
            run = next((r for r in chamar("/api/sync/status") if r["id"] == run_id), None)
            falhas = 0
        except (OSError, ValueError) as exc:
            falhas += 1
            print(f"Status indisponível ({falhas}): {exc}", flush=True)
            if falhas >= FALHAS_SEGUIDAS_MAX:
                avisar("error", "API fora do ar durante a busca", str(exc))
                return 1
            continue
        if run is None:
            avisar("error", "Busca não encontrada", f"A execução {run_id} sumiu do histórico.")
            return 1
        print(f"[{run['status']}] {run.get('etapa') or ''}", flush=True)
        if run["status"] == "concluido":
            return 0
        if run["status"] == "parcial":
            avisar("warning", "Busca concluída com falhas em parte das fontes", motivos(run))
            return 0
        if run["status"] != "executando":
            avisar("error", "Busca não concluída", motivos(run))
            return 1
    avisar("error", "Tempo esgotado", f"A busca {run_id} não terminou em {LIMITE_S // 60} minutos.")
    return 1


def main() -> int:
    if not os.environ.get("API_URL"):
        avisar("error", "Configuração", "Variável API_URL não configurada")
        return 1
    try:
        print(tentar("/api/health"), flush=True)
        run = tentar("/api/sync", "POST", tentativas=3)
    except (OSError, ValueError) as exc:
        avisar("error", "Não foi possível iniciar a busca", str(exc))
        return 1
    print(f"Busca {run['id']} iniciada", flush=True)
    return acompanhar(run["id"])


if __name__ == "__main__":
    sys.exit(main())
