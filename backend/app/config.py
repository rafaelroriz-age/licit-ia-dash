"""Configuração via variáveis de ambiente (nunca versionar valores reais)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

JWT_SECRET_DEV = "dev-secret-troque-em-producao"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    database_url: str = "sqlite:///./local.db"

    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-flash"
    deepseek_base_url: str = "https://api.deepseek.com"
    llm_timeout_s: float = 240.0

    admin_username: str = "admin"
    # hash bcrypt da senha do usuário único (compatibilidade)
    admin_password_hash: str = ""
    # JSON com a lista de usuários: [{"usuario": "...", "senha_hash": "...", "nome": "...", "perfil": "..."}]
    app_users: str = ""
    jwt_secret: str = JWT_SECRET_DEV
    jwt_exp_hours: int = 72

    cron_token: str = ""
    cors_origins: str = "http://localhost:5173,https://rafaelroriz-age.github.io"
    auto_reavaliar_atestados: bool = True
    # Desligado nos testes: os trabalhos rodam na própria requisição.
    jobs_worker: bool = True

    # Gestão do projeto Supabase (botão "Reativar banco de dados")
    supabase_project_ref: str = ""
    supabase_access_token: str = ""
    supabase_refresh_token: str = ""
    supabase_oauth_client_id: str = ""
    supabase_oauth_client_secret: str = ""
    render_api_key: str = ""
    render_service_id: str = ""

    pncp_timeout_s: float = 40.0
    max_upload_mb: int = 20
    max_paginas_ocr_atestado: int = 20
    max_paginas_ocr_edital: int = 16

    def validar_producao(self) -> None:
        """Com banco real, não sobe com o segredo de desenvolvimento, que é público no repositório."""
        if not self.database_url.startswith("sqlite") and self.jwt_secret in ("", JWT_SECRET_DEV):
            raise RuntimeError("Defina JWT_SECRET: com o valor padrão qualquer pessoa poderia criar um login válido.")

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def sqlalchemy_url(self) -> str:
        url = self.database_url
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://") :]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
