"""Autenticação de usuário único: credenciais só em variáveis de ambiente."""

import hmac
import time
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import get_settings

_bearer = HTTPBearer(auto_error=False)


def hash_senha(senha: str) -> str:
    return bcrypt.hashpw(senha.encode(), bcrypt.gensalt(rounds=12)).decode()


def verificar_credenciais(usuario: str, senha: str) -> bool:
    s = get_settings()
    if not s.admin_password_hash:
        return False
    usuario_ok = hmac.compare_digest(usuario.strip().lower(), s.admin_username.strip().lower())
    try:
        senha_ok = bcrypt.checkpw(senha.encode(), s.admin_password_hash.encode())
    except ValueError:
        senha_ok = False
    if not (usuario_ok and senha_ok):
        time.sleep(0.7)  # freio simples contra força bruta
        return False
    return True


def criar_token(usuario: str) -> str:
    s = get_settings()
    agora = datetime.now(UTC)
    payload = {"sub": usuario, "iat": agora, "exp": agora + timedelta(hours=s.jwt_exp_hours)}
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def _decodificar(token: str) -> str:
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sessão inválida ou expirada") from exc
    return str(payload.get("sub", ""))


def usuario_atual(
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> str:
    if cred is None or not cred.credentials:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Não autenticado")
    return _decodificar(cred.credentials)


def usuario_ou_cron(
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
    x_cron_token: str | None = Header(default=None),
) -> str:
    s = get_settings()
    if x_cron_token and s.cron_token and hmac.compare_digest(x_cron_token, s.cron_token):
        return "cron"
    return usuario_atual(cred)
