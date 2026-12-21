"""Gestão do projeto Supabase via Management API (status e reativação de projeto pausado)."""

import logging
import threading

import httpx

from ..config import get_settings

log = logging.getLogger(__name__)

MGMT = "https://api.supabase.com/v1"
TOKEN_URL = f"{MGMT}/oauth/token"

_estado: dict[str, str | None] = {"access": None, "refresh": None}
_lock = threading.Lock()

_MENSAGENS = {
    "ACTIVE_HEALTHY": "Banco de dados ativo.",
    "INACTIVE": "Banco de dados pausado por inatividade.",
    "PAUSED": "Banco de dados pausado por inatividade.",
    "COMING_UP": "Banco de dados sendo reativado…",
    "RESTORING": "Restaurando o banco de dados…",
}


class SupabaseAdminError(RuntimeError):
    pass


def configurado() -> bool:
    s = get_settings()
    tem_token = bool(s.supabase_access_token) or bool(
        s.supabase_refresh_token and s.supabase_oauth_client_id and s.supabase_oauth_client_secret
    )
    return bool(s.supabase_project_ref and tem_token)


def _access_atual() -> str | None:
    s = get_settings()
    return _estado.get("access") or s.supabase_access_token or None


def _persistir_no_render(access: str, refresh: str | None) -> None:
    """Persiste os tokens renovados nas variáveis de ambiente do serviço no Render."""
    s = get_settings()
    if not (s.render_api_key and s.render_service_id):
        return
    try:
        c = httpx.Client(
            base_url="https://api.render.com/v1",
            headers={"Authorization": f"Bearer {s.render_api_key}", "Accept": "application/json"},
            timeout=40,
        )
        itens = c.get(f"/services/{s.render_service_id}/env-vars").raise_for_status().json()
        novos: list[dict[str, str]] = []
        for item in itens:
            ev = item.get("envVar", item)
            chave = ev.get("key")
            if not chave or chave in ("SUPABASE_ACCESS_TOKEN", "SUPABASE_REFRESH_TOKEN"):
                continue
            novos.append({"key": chave, "value": ev.get("value") or ""})
        novos.append({"key": "SUPABASE_ACCESS_TOKEN", "value": access})
        if refresh:
            novos.append({"key": "SUPABASE_REFRESH_TOKEN", "value": refresh})
        c.put(f"/services/{s.render_service_id}/env-vars", json=novos).raise_for_status()
        log.info("Tokens de acesso à Supabase atualizados no Render")
    except Exception as exc:  # noqa: BLE001 - melhor esforço, não impede a reativação
        log.warning("Não foi possível persistir os tokens da Supabase no Render: %s", exc)


def _renovar_token() -> str | None:
    s = get_settings()
    with _lock:
        refresh = _estado.get("refresh") or s.supabase_refresh_token
        if not (refresh and s.supabase_oauth_client_id and s.supabase_oauth_client_secret):
            return None
        try:
            r = httpx.post(
                TOKEN_URL,
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": refresh,
                    "client_id": s.supabase_oauth_client_id,
                    "client_secret": s.supabase_oauth_client_secret,
                },
                timeout=30,
            )
        except httpx.HTTPError as exc:
            log.warning("Falha ao renovar token Supabase: %s", exc)
            return None
        if r.status_code != 200:
            log.warning("Renovação do token Supabase falhou (%s): %s", r.status_code, r.text[:200])
            return None
        dados = r.json()
        access = dados.get("access_token")
        novo_refresh = dados.get("refresh_token") or refresh
        if not access:
            return None
        _estado["access"] = access
        _estado["refresh"] = novo_refresh
        threading.Thread(target=_persistir_no_render, args=(access, novo_refresh), daemon=True).start()
        return access


def _requisicao(metodo: str, caminho: str, corpo: dict | None = None) -> httpx.Response:
    s = get_settings()
    if not s.supabase_project_ref:
        raise SupabaseAdminError("SUPABASE_PROJECT_REF não configurado no servidor")
    access = _access_atual()
    if not access:
        access = _renovar_token()
    if not access:
        raise SupabaseAdminError(
            "Reativação automática do banco não está configurada no servidor. "
            "Configure SUPABASE_ACCESS_TOKEN (ou o token de renovação) no Render."
        )
    for tentativa in range(2):
        try:
            r = httpx.request(
                metodo,
                MGMT + caminho,
                headers={"Authorization": f"Bearer {access}", "Accept": "application/json"},
                json=corpo,
                timeout=45,
            )
        except httpx.HTTPError as exc:
            raise SupabaseAdminError(f"Falha ao contatar a Supabase: {exc}") from exc
        if r.status_code == 401 and tentativa == 0:
            access = _renovar_token()
            if not access:
                break
            continue
        if r.status_code == 404:
            raise SupabaseAdminError("Projeto Supabase não encontrado para o SUPABASE_PROJECT_REF informado")
        if r.status_code >= 400:
            raise SupabaseAdminError(f"Supabase respondeu HTTP {r.status_code}: {r.text[:200]}")
        return r
    raise SupabaseAdminError("Token de acesso à Supabase inválido ou expirado. Atualize o SUPABASE_ACCESS_TOKEN.")


def _resposta_status(status: str) -> dict:
    st = status.upper()
    return {
        "configurado": True,
        "status": st,
        "ativo": st == "ACTIVE_HEALTHY",
        "mensagem": _MENSAGENS.get(st, f"Status do banco: {st}"),
    }


def status_projeto() -> dict:
    if not configurado():
        return {
            "configurado": False,
            "status": None,
            "ativo": False,
            "mensagem": "Reativação automática não configurada no servidor.",
        }
    s = get_settings()
    r = _requisicao("GET", f"/projects/{s.supabase_project_ref}")
    return _resposta_status(str(r.json().get("status") or "DESCONHECIDO"))


def reativar_projeto() -> dict:
    if not configurado():
        raise SupabaseAdminError("Reativação automática não configurada no servidor.")
    s = get_settings()
    ref = s.supabase_project_ref
    r = _requisicao("GET", f"/projects/{ref}")
    st = str(r.json().get("status") or "").upper()
    if st == "ACTIVE_HEALTHY":
        return {**_resposta_status(st), "mensagem": "O banco de dados já está ativo."}
    if st in ("INACTIVE", "PAUSED"):
        _requisicao("POST", f"/projects/{ref}/restore")
        return {
            "configurado": True,
            "status": "COMING_UP",
            "ativo": False,
            "mensagem": "Reativação iniciada. O banco fica pronto em até ~3 minutos.",
        }
    return _resposta_status(st)
