"""Cliente mínimo da API DeepSeek (formato OpenAI chat/completions), com JSON mode e visão."""

import base64
import json
import logging
import re
import time
from pathlib import Path
from typing import Any

import httpx

from ..config import get_settings

log = logging.getLogger(__name__)
PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"


class LLMError(RuntimeError):
    pass


def carregar_prompt(nome: str) -> str:
    return (PROMPTS_DIR / f"{nome}.md").read_text(encoding="utf-8")


def _post(payload: dict[str, Any]) -> dict[str, Any]:
    s = get_settings()
    if not s.deepseek_api_key:
        raise LLMError("DEEPSEEK_API_KEY não configurada no servidor")
    url = s.deepseek_base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {s.deepseek_api_key}", "Content-Type": "application/json"}
    ultimo_erro: Exception | None = None
    for tentativa in range(4):
        try:
            r = httpx.post(url, json=payload, headers=headers, timeout=s.llm_timeout_s)
            if r.status_code in (429, 500, 502, 503, 504):
                raise LLMError(f"DeepSeek HTTP {r.status_code}")
            if r.status_code >= 400:
                raise LLMError(f"DeepSeek HTTP {r.status_code}: {r.text[:300]}")
            return r.json()
        except (httpx.HTTPError, LLMError) as exc:
            ultimo_erro = exc
            if isinstance(exc, LLMError) and "HTTP 4" in str(exc) and "429" not in str(exc):
                raise
            espera = 2**tentativa * 3
            log.warning("Falha na DeepSeek (%s), nova tentativa em %ss", exc, espera)
            time.sleep(espera)
    raise LLMError(f"DeepSeek indisponível: {ultimo_erro}")


def _conteudo(resp: dict[str, Any]) -> tuple[str, str]:
    """Retorna (conteúdo, finish_reason). O modelo pode gastar o limite em raciocínio e truncar o JSON."""
    try:
        escolha = resp["choices"][0]
        return (escolha["message"].get("content") or "").strip(), escolha.get("finish_reason") or ""
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError("Resposta inesperada da DeepSeek") from exc


def _extrair_json(texto: str) -> dict[str, Any]:
    texto = texto.strip()
    if texto.startswith("```"):
        texto = re.sub(r"^```(?:json)?", "", texto).rstrip("`").strip()
    try:
        dados = json.loads(texto)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", texto, re.S)
        if not m:
            raise
        dados = json.loads(m.group(0))
    if not isinstance(dados, dict):
        raise LLMError("JSON retornado não é um objeto")
    return dados


def chat_json(system: str, user: str | list[dict[str, Any]], max_tokens: int = 12000) -> dict[str, Any]:
    """Chamada com response_format=json_object; repete em resposta vazia/truncada/JSON inválido."""
    s = get_settings()
    payload = {
        "model": s.deepseek_model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    limite = max_tokens
    ultimo: Exception | None = None
    for _ in range(4):
        payload["max_tokens"] = limite
        texto, motivo = _conteudo(_post(payload))
        if motivo == "length":
            ultimo = LLMError("Resposta truncada da DeepSeek (limite de tokens)")
            limite = min(limite * 2, 96_000)
            continue
        if not texto:
            ultimo = LLMError("Resposta vazia da DeepSeek")
            continue
        try:
            return _extrair_json(texto)
        except (json.JSONDecodeError, LLMError) as exc:
            ultimo = exc
    raise LLMError(f"Não foi possível obter JSON válido da IA: {ultimo}")


def transcrever_imagens(imagens_jpeg: list[bytes], numeros_pagina: list[int]) -> dict[int, str]:
    """Transcreve páginas escaneadas usando o modelo com visão. Retorna {nº página: texto}."""
    s = get_settings()
    instrucao = carregar_prompt("transcrever_paginas")
    partes: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": instrucao + "\n\nPáginas enviadas, nesta ordem: " + ", ".join(str(n) for n in numeros_pagina),
        }
    ]
    for img in imagens_jpeg:
        b64 = base64.b64encode(img).decode()
        partes.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}", "detail": "high"}})
    payload = {
        "model": s.deepseek_model,
        "messages": [{"role": "user", "content": partes}],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    limite = 6000 * len(imagens_jpeg) + 4000
    ultimo: Exception | None = None
    for _ in range(4):
        payload["max_tokens"] = limite
        texto, motivo = _conteudo(_post(payload))
        if motivo == "length":
            ultimo = LLMError("Transcrição truncada da DeepSeek (limite de tokens)")
            limite = min(limite * 2, 96_000)
            continue
        if not texto:
            ultimo = LLMError("Resposta vazia da DeepSeek")
            continue
        try:
            dados = _extrair_json(texto)
            saida: dict[int, str] = {}
            for p in dados.get("paginas", []):
                try:
                    saida[int(p.get("pagina"))] = str(p.get("texto") or "")
                except (TypeError, ValueError):
                    continue
            if saida:
                return saida
            ultimo = LLMError("Transcrição vazia")
        except (json.JSONDecodeError, LLMError) as exc:
            ultimo = exc
    raise LLMError(f"Falha na transcrição das páginas escaneadas: {ultimo}")
