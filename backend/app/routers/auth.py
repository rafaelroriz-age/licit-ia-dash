from fastapi import APIRouter, Depends, HTTPException, status

from ..auth import criar_token, usuario_atual, verificar_credenciais
from ..config import get_settings
from ..schemas import LoginIn, TokenOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
def login(dados: LoginIn) -> TokenOut:
    if not verificar_credenciais(dados.usuario, dados.senha):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuário ou senha inválidos")
    usuario = get_settings().admin_username
    return TokenOut(token=criar_token(usuario), usuario=usuario)


@router.get("/me")
def me(usuario: str = Depends(usuario_atual)) -> dict:
    return {"usuario": usuario}
