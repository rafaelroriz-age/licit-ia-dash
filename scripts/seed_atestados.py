"""Envia todos os PDFs de uma pasta como atestados e aguarda a leitura pela IA.

Uso: python scripts/seed_atestados.py --api https://licit-ia-api.onrender.com [--pasta atestados_locais]
"""

import argparse
import sys
import time

from _comum import RAIZ, ler_env, login

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", required=True)
    ap.add_argument("--pasta", default=str(RAIZ / "atestados_locais"))
    ap.add_argument("--timeout", type=int, default=1800)
    args = ap.parse_args()
    from pathlib import Path

    c = login(args.api, ler_env())
    existentes = {a["arquivo_nome"] for a in c.get("/atestados").json()}
    pdfs = sorted(p for p in Path(args.pasta).glob("*.pdf") if p.name not in existentes)
    print(f"{len(existentes)} já cadastrados; enviando {len(pdfs)}")
    for p in pdfs:
        r = c.post("/atestados", files=[("arquivos", (p.name, p.read_bytes(), "application/pdf"))])
        r.raise_for_status()
        print("  enviado:", p.name)
    inicio = time.time()
    while time.time() - inicio < args.timeout:
        lista = c.get("/atestados").json()
        proc = [a for a in lista if a["status"] == "processando"]
        if not proc:
            break
        print(f"  aguardando IA: {len(proc)} processando…")
        time.sleep(15)
    lista = c.get("/atestados").json()
    for a in lista:
        print(f"[{a['status']}] {a['arquivo_nome']} → {a['titulo']} | OCR págs: {a['paginas_ocr']} | {a['erro'] or ''}")
    return 0 if all(a["status"] == "pronto" for a in lista) else 1


if __name__ == "__main__":
    sys.exit(main())
