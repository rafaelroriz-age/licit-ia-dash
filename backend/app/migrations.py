"""Migração aditiva para instalações existentes (PostgreSQL e SQLite)."""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


def migrar_acervo_cat(engine: Engine) -> None:
    """Não move PDFs ou categorias antigas; registros legados ficam pendentes."""
    colunas = {
        "atestados": {
            "categoria_acervo": (
                "VARCHAR(32) NOT NULL DEFAULT 'pendente' CHECK "
                "(categoria_acervo IN ('pendente', 'acervo_tecnico_com_cat', 'acervo_tecnico_sem_cat'))"
            )
        },
        "editais": {
            "exige_cat": "BOOLEAN",
            "chave_externa": "VARCHAR(120)",
            "consorcio_permitido": "BOOLEAN",
            "evidencia_consorcio": "TEXT",
            "outras_exigencias": "JSON",
            "analise_dono": "VARCHAR(60)",
            "analise_lease_ate": "TIMESTAMP",
        },
        "perfil_busca": {"usar_diarios": "BOOLEAN NOT NULL DEFAULT TRUE", "fontes_web": "JSON"},
        "requisitos": {"exige_cat": "BOOLEAN", "evidencia_cat": "TEXT", "pasta_consultada": "VARCHAR(30)"},
    }
    with engine.begin() as conn:
        # Serializa esta migração entre instâncias PostgreSQL.
        if conn.dialect.name == "postgresql":
            conn.execute(text("SELECT pg_advisory_xact_lock(78421503)"))
        inspector = inspect(conn)
        tabelas = set(inspector.get_table_names())
        for tabela, campos in colunas.items():
            if tabela not in tabelas:
                continue  # create_all cria tabelas novas já com as colunas
            existentes = {c["name"] for c in inspector.get_columns(tabela)}
            for nome, ddl in campos.items():
                if nome not in existentes:
                    conn.execute(text(f"ALTER TABLE {tabela} ADD COLUMN {nome} {ddl}"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_atestados_categoria_acervo ON atestados (categoria_acervo)"))
        if "editais" in tabelas:
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_editais_chave_externa ON editais (chave_externa)"))
