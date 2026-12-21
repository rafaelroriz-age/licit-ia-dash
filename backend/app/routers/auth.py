from fastapi import APIRouter, Depends, HTTPException, status

from ..auth import criar_token, usuario_info, verificar_credenciais
from ..schemas import LoginIn, TokenOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
def login(dados: LoginIn) -> TokenOut:
    usuario = verificar_credenciais(dados.usuario, dados.senha)
    if usuario is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuário ou senha inválidos")
    return TokenOut(
        token=criar_token(usuario["usuario"], usuario.get("perfil", "usuario"), usuario.get("nome")),
        usuario=usuario["usuario"],
        nome=usuario.get("nome"),
        perfil=usuario.get("perfil", "usuario"),
    )


@router.get("/me")
def me(info: dict = Depends(usuario_info)) -> dict:
    return info
