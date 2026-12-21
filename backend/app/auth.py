"""Autenticação de usuários: credenciais só em variáveis de ambiente."""

import hmac
import json
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import get_settings

_bearer = HTTPBearer(auto_error=False)


def hash_senha(senha: str) -> str:
    return bcrypt.hashpw(senha.encode(), bcrypt.gensalt(rounds=12)).decode()


def carregar_usuarios() -> list[dict[str, Any]]:
    """Lê APP_USERS (JSON) e mantém compatibilidade com ADMIN_USERNAME/ADMIN_PASSWORD_HASH."""
    s = get_settings()
    usuarios: list[dict[str, Any]] = []
    if s.app_users.strip():
        try:
            dados = json.loads(s.app_users)
            if isinstance(dados, list):
                for item in dados:
                    if not isinstance(item, dict):
                        continue
                    usuario = str(item.get("usuario") or "").strip()
                    senha_hash = str(item.get("senha_hash") or "").strip()
                    if usuario and senha_hash:
                        usuarios.append(
                            {
                                "usuario": usuario,
                                "senha_hash": senha_hash,
                                "nome": str(item.get("nome") or usuario),
                                "perfil": str(item.get("perfil") or "usuario"),
                            }
                        )
        except (json.JSONDecodeError, TypeError):
            pass
    if s.admin_password_hash and not any(u["usuario"].lower() == s.admin_username.strip().lower() for u in usuarios):
        usuarios.append(
            {
                "usuario": s.admin_username,
                "senha_hash": s.admin_password_hash,
                "nome": "Administrador",
                "perfil": "admin",
            }
        )
    return usuarios


def verificar_credenciais(usuario: str, senha: str) -> dict[str, Any] | None:
    alvo = usuario.strip().lower()
    for u in carregar_usuarios():
        if not hmac.compare_digest(alvo, u["usuario"].strip().lower()):
            continue
        try:
            ok = bcrypt.checkpw(senha.encode(), u["senha_hash"].encode())
        except ValueError:
            ok = False
        if ok:
            return u
        time.sleep(0.7)  # freio simples contra força bruta
        return None
    time.sleep(0.7)
    return None


def criar_token(usuario: str, perfil: str = "usuario", nome: str | None = None) -> str:
    s = get_settings()
    agora = datetime.now(UTC)
    payload = {
        "sub": usuario,
        "perfil": perfil,
        "nome": nome or usuario,
        "iat": agora,
        "exp": agora + timedelta(hours=s.jwt_exp_hours),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def _payload(token: str) -> dict[str, Any]:
    s = get_settings()
    try:
        return jwt.decode(token, s.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sessão inválida ou expirada") from exc


def _decodificar(token: str) -> str:
    return str(_payload(token).get("sub", ""))


def usuario_atual(
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> str:
    if cred is None or not cred.credentials:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Não autenticado")
    return _decodificar(cred.credentials)


def usuario_info(
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict[str, Any]:
    if cred is None or not cred.credentials:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Não autenticado")
    payload = _payload(cred.credentials)
    usuario = str(payload.get("sub", ""))
    for u in carregar_usuarios():
        if u["usuario"].lower() == usuario.lower():
            return {"usuario": u["usuario"], "nome": u.get("nome") or u["usuario"], "perfil": u.get("perfil")}
    return {
        "usuario": usuario,
        "nome": str(payload.get("nome") or usuario),
        "perfil": str(payload.get("perfil") or "usuario"),
    }


def usuario_ou_cron(
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
    x_cron_token: str | None = Header(default=None),
) -> str:
    s = get_settings()
    if x_cron_token and s.cron_token and hmac.compare_digest(x_cron_token, s.cron_token):
        return "cron"
    return usuario_atual(cred)
