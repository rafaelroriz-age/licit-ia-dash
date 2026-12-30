from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, agora


class Atestado(Base):
    __tablename__ = "atestados"
    __table_args__ = (
        CheckConstraint(
            "categoria_acervo IN ('pendente', 'acervo_tecnico_com_cat', 'acervo_tecnico_sem_cat')",
            name="ck_atestado_categoria_acervo",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    arquivo_nome: Mapped[str] = mapped_column(String(300))
    numero_cat: Mapped[str | None] = mapped_column(String(120))
    categoria_acervo: Mapped[str] = mapped_column(String(32), default="pendente", server_default="pendente", index=True)
    titulo: Mapped[str | None] = mapped_column(String(300))
    profissional: Mapped[str | None] = mapped_column(String(200))
    empresa_contratada: Mapped[str | None] = mapped_column(String(300))
    contratante: Mapped[str | None] = mapped_column(String(300))
    objeto: Mapped[str | None] = mapped_column(Text)
    atividades: Mapped[list] = mapped_column(JSON, default=list)
    data_inicio: Mapped[str | None] = mapped_column(String(20))
    data_fim: Mapped[str | None] = mapped_column(String(20))
    cidade: Mapped[str | None] = mapped_column(String(120))
    uf: Mapped[str | None] = mapped_column(String(2))
    valor: Mapped[float | None] = mapped_column(Float)
    palavras_chave: Mapped[list] = mapped_column(JSON, default=list)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    texto_extraido: Mapped[str | None] = mapped_column(Text)
    paginas: Mapped[int] = mapped_column(Integer, default=0)
    paginas_ocr: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="processando")
    erro: Mapped[str | None] = mapped_column(Text)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=agora)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime, default=agora, onupdate=agora)

    arquivo: Mapped["AtestadoArquivo"] = relationship(
        back_populates="atestado", cascade="all, delete-orphan", uselist=False, lazy="select"
    )


class AtestadoArquivo(Base):
    __tablename__ = "atestado_arquivos"

    atestado_id: Mapped[int] = mapped_column(ForeignKey("atestados.id", ondelete="CASCADE"), primary_key=True)
    nome: Mapped[str] = mapped_column(String(300))
    tamanho: Mapped[int] = mapped_column(Integer)
    dados: Mapped[bytes] = mapped_column(LargeBinary)

    atestado: Mapped[Atestado] = relationship(back_populates="arquivo")


class Edital(Base):
    __tablename__ = "editais"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    numero_controle_pncp: Mapped[str | None] = mapped_column(String(80), unique=True, index=True)
    # pncp | manual | diario (Querido Diário) | web (página cadastrada)
    fonte: Mapped[str] = mapped_column(String(10), default="pncp")
    chave_externa: Mapped[str | None] = mapped_column(String(120), unique=True, index=True)
    orgao_cnpj: Mapped[str | None] = mapped_column(String(20))
    ano: Mapped[int | None] = mapped_column(Integer)
    sequencial: Mapped[int | None] = mapped_column(Integer)
    orgao_nome: Mapped[str | None] = mapped_column(String(300))
    unidade_nome: Mapped[str | None] = mapped_column(String(300))
    uf: Mapped[str | None] = mapped_column(String(2), index=True)
    municipio: Mapped[str | None] = mapped_column(String(120))
    modalidade: Mapped[str | None] = mapped_column(String(120))
    titulo: Mapped[str | None] = mapped_column(String(300))
    objeto: Mapped[str | None] = mapped_column(Text)
    informacao_complementar: Mapped[str | None] = mapped_column(Text)
    valor_estimado: Mapped[float | None] = mapped_column(Float)
    data_publicacao: Mapped[datetime | None] = mapped_column(DateTime)
    data_abertura_proposta: Mapped[datetime | None] = mapped_column(DateTime)
    data_encerramento_proposta: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    cronograma: Mapped[dict] = mapped_column(JSON, default=dict)
    link_pncp: Mapped[str | None] = mapped_column(String(500))
    link_sistema_origem: Mapped[str | None] = mapped_column(String(800))
    palavra_chave_origem: Mapped[str | None] = mapped_column(String(200))

    texto_edital: Mapped[str | None] = mapped_column(Text)
    documento_analisado: Mapped[str | None] = mapped_column(String(300))
    analise_parcial: Mapped[bool] = mapped_column(Boolean, default=False)

    pre_score: Mapped[float | None] = mapped_column(Float)
    score: Mapped[float | None] = mapped_column(Float, index=True)
    faixa: Mapped[str | None] = mapped_column(String(20))
    recomendacao: Mapped[str | None] = mapped_column(String(60))
    justificativa: Mapped[str | None] = mapped_column(Text)
    risco_principal: Mapped[str | None] = mapped_column(Text)
    exige_cat: Mapped[bool | None] = mapped_column(Boolean)
    escopo_compativel: Mapped[bool | None] = mapped_column(Boolean)
    motivo_escopo: Mapped[str | None] = mapped_column(Text)
    consorcio_permitido: Mapped[bool | None] = mapped_column(Boolean)
    evidencia_consorcio: Mapped[str | None] = mapped_column(Text)
    # Registro no conselho, vínculo, equipe mínima: exigências que o acervo não comprova.
    outras_exigencias: Mapped[list] = mapped_column(JSON, default=list)
    # pendente | aguardando | analisando | concluida | erro | descartado_prefiltro
    status_analise: Mapped[str] = mapped_column(String(30), default="pendente", index=True)
    # novo | acompanhando | participar | descartado
    status_usuario: Mapped[str] = mapped_column(String(20), default="novo")
    notas: Mapped[str | None] = mapped_column(Text)
    erro: Mapped[str | None] = mapped_column(Text)
    analisado_em: Mapped[datetime | None] = mapped_column(DateTime)
    # Quem está analisando e até quando a reserva vale (ver services/jobs.py).
    analise_dono: Mapped[str | None] = mapped_column(String(60))
    analise_lease_ate: Mapped[datetime | None] = mapped_column(DateTime)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=agora)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime, default=agora, onupdate=agora)

    requisitos: Mapped[list["Requisito"]] = relationship(
        back_populates="edital",
        cascade="all, delete-orphan",
        order_by="Requisito.ordem",
    )


class Requisito(Base):
    __tablename__ = "requisitos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    edital_id: Mapped[int] = mapped_column(ForeignKey("editais.id", ondelete="CASCADE"), index=True)
    ordem: Mapped[int] = mapped_column(Integer, default=0)
    descricao: Mapped[str] = mapped_column(Text)
    categoria: Mapped[str | None] = mapped_column(String(60))
    obrigatorio: Mapped[bool] = mapped_column(Boolean, default=True)
    quantitativo_exigido: Mapped[str | None] = mapped_column(Text)
    exige_cat: Mapped[bool | None] = mapped_column(Boolean)
    evidencia_cat: Mapped[str | None] = mapped_column(Text)
    aderencia: Mapped[float] = mapped_column(Float, default=0)
    # ATENDIDO | PARCIAL | LACUNA
    resultado: Mapped[str] = mapped_column(String(20), default="LACUNA")
    evidencia: Mapped[str | None] = mapped_column(Text)
    lacuna: Mapped[str | None] = mapped_column(Text)
    acao_recomendada: Mapped[str | None] = mapped_column(Text)
    # com_cat | sem_cat | sem_cat_e_com_cat (fallback) | None quando a exigência de CAT é indeterminada
    pasta_consultada: Mapped[str | None] = mapped_column(String(30))

    edital: Mapped[Edital] = relationship(back_populates="requisitos")
    matriz: Mapped[list["MatrizItem"]] = relationship(back_populates="requisito", cascade="all, delete-orphan")


class MatrizItem(Base):
    __tablename__ = "matriz_itens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    requisito_id: Mapped[int] = mapped_column(ForeignKey("requisitos.id", ondelete="CASCADE"), index=True)
    atestado_id: Mapped[int] = mapped_column(ForeignKey("atestados.id", ondelete="CASCADE"), index=True)
    # ATENDE | PARCIAL | NAO
    nivel: Mapped[str] = mapped_column(String(10))
    evidencia: Mapped[str | None] = mapped_column(Text)

    requisito: Mapped[Requisito] = relationship(back_populates="matriz")


class PerfilBusca(Base):
    __tablename__ = "perfil_busca"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    ufs: Mapped[list] = mapped_column(JSON, default=list)
    palavras_chave_extra: Mapped[list] = mapped_column(JSON, default=list)
    palavras_excluidas: Mapped[list] = mapped_column(JSON, default=list)
    usar_palavras_atestados: Mapped[bool] = mapped_column(Boolean, default=True)
    score_minimo: Mapped[int] = mapped_column(Integer, default=70)
    pre_score_minimo: Mapped[int] = mapped_column(Integer, default=45)
    max_palavras_busca: Mapped[int] = mapped_column(Integer, default=20)
    max_analises_por_sync: Mapped[int] = mapped_column(Integer, default=15)
    usar_diarios: Mapped[bool] = mapped_column(Boolean, default=True)
    # [{"nome": str, "url": str, "uf": str | None}]
    fontes_web: Mapped[list] = mapped_column(JSON, default=list)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime, default=agora, onupdate=agora)


class SyncRun(Base):
    __tablename__ = "sync_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    origem: Mapped[str] = mapped_column(String(20), default="manual")
    iniciado_em: Mapped[datetime] = mapped_column(DateTime, default=agora)
    finalizado_em: Mapped[datetime | None] = mapped_column(DateTime)
    # executando | concluido | parcial | erro
    status: Mapped[str] = mapped_column(String(20), default="executando")
    etapa: Mapped[str | None] = mapped_column(String(200))
    encontrados: Mapped[int] = mapped_column(Integer, default=0)
    novos: Mapped[int] = mapped_column(Integer, default=0)
    candidatos: Mapped[int] = mapped_column(Integer, default=0)
    analisados: Mapped[int] = mapped_column(Integer, default=0)
    aderentes: Mapped[int] = mapped_column(Integer, default=0)
    log: Mapped[str | None] = mapped_column(Text)


class Job(Base):
    """Trabalho em segundo plano persistido (ver services/jobs.py)."""

    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # sync | atestado | analise
    tipo: Mapped[str] = mapped_column(String(20), index=True)
    ref_id: Mapped[int | None] = mapped_column(Integer, index=True)
    dados: Mapped[dict] = mapped_column(JSON, default=dict)
    # fila | executando | concluido | erro
    status: Mapped[str] = mapped_column(String(20), default="fila", index=True)
    tentativas: Mapped[int] = mapped_column(Integer, default=0)
    dono: Mapped[str | None] = mapped_column(String(60))
    lease_ate: Mapped[datetime | None] = mapped_column(DateTime)
    executar_apos: Mapped[datetime | None] = mapped_column(DateTime)
    erro: Mapped[str | None] = mapped_column(Text)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=agora)
    iniciado_em: Mapped[datetime | None] = mapped_column(DateTime)
    finalizado_em: Mapped[datetime | None] = mapped_column(DateTime)
