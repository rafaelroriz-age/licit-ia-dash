from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

CategoriaAcervo = Literal["pendente", "acervo_tecnico_com_cat", "acervo_tecnico_sem_cat"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginIn(BaseModel):
    usuario: str
    senha: str


class TokenOut(BaseModel):
    token: str
    usuario: str
    nome: str | None = None
    perfil: str = "usuario"


# ----------------------------------------------------------------- atestados


class AtestadoOut(ORM):
    id: int
    arquivo_nome: str
    numero_cat: str | None
    categoria_acervo: CategoriaAcervo = "pendente"
    titulo: str | None
    profissional: str | None
    empresa_contratada: str | None
    contratante: str | None
    objeto: str | None
    atividades: list[Any] = []
    data_inicio: str | None
    data_fim: str | None
    cidade: str | None
    uf: str | None
    valor: float | None
    palavras_chave: list[str] = []
    tags: list[str] = []
    paginas: int
    paginas_ocr: int
    status: str
    erro: str | None
    criado_em: datetime
    atualizado_em: datetime


class AtestadoDetalheOut(AtestadoOut):
    texto_extraido: str | None


class AtestadoUpdate(BaseModel):
    numero_cat: str | None = Field(default=None, max_length=120)
    categoria_acervo: CategoriaAcervo | None = None
    titulo: str | None = None
    profissional: str | None = None
    empresa_contratada: str | None = None
    contratante: str | None = None
    objeto: str | None = None
    atividades: list[dict[str, Any]] | None = None
    data_inicio: str | None = None
    data_fim: str | None = None
    cidade: str | None = None
    uf: str | None = Field(default=None, max_length=2)
    valor: float | None = None
    palavras_chave: list[str] | None = None
    tags: list[str] | None = None


# ----------------------------------------------------------------- editais


class EditalResumoOut(ORM):
    id: int
    numero_controle_pncp: str | None
    fonte: str
    orgao_nome: str | None
    unidade_nome: str | None
    uf: str | None
    municipio: str | None
    modalidade: str | None
    titulo: str | None
    objeto: str | None
    valor_estimado: float | None
    data_publicacao: datetime | None
    data_abertura_proposta: datetime | None
    data_encerramento_proposta: datetime | None
    cronograma: dict[str, Any] | None = None
    link_pncp: str | None
    pre_score: float | None
    score: float | None
    faixa: str | None
    recomendacao: str | None
    status_analise: str
    status_usuario: str
    analise_parcial: bool
    exige_cat: bool | None = None
    escopo_compativel: bool | None = None
    motivo_escopo: str | None = None
    erro: str | None
    analisado_em: datetime | None
    palavra_chave_origem: str | None


class MatrizItemOut(ORM):
    atestado_id: int
    nivel: str
    evidencia: str | None


class RequisitoOut(ORM):
    id: int
    ordem: int
    descricao: str
    categoria: str | None
    obrigatorio: bool
    quantitativo_exigido: str | None
    exige_cat: bool | None = None
    evidencia_cat: str | None = None
    aderencia: float
    resultado: str
    evidencia: str | None
    lacuna: str | None
    acao_recomendada: str | None
    pasta_consultada: str | None = None
    matriz: list[MatrizItemOut] = []


class AtestadoRefOut(ORM):
    id: int
    numero_cat: str | None
    titulo: str | None
    arquivo_nome: str


class EditalDetalheOut(EditalResumoOut):
    informacao_complementar: str | None
    link_sistema_origem: str | None
    cronograma: dict[str, Any] = {}
    justificativa: str | None
    risco_principal: str | None
    documento_analisado: str | None
    consorcio_permitido: bool | None = None
    evidencia_consorcio: str | None = None
    outras_exigencias: list[dict[str, Any]] = []
    notas: str | None
    requisitos: list[RequisitoOut] = []
    atestados: list[AtestadoRefOut] = []

    @field_validator("outras_exigencias", mode="before")
    @classmethod
    def _outras(cls, v: Any) -> Any:
        return v or []


class EditalCreate(BaseModel):
    titulo: str = Field(min_length=3, max_length=300)
    objeto: str = Field(min_length=10)
    orgao_nome: str | None = None
    uf: str | None = Field(default=None, max_length=2)
    municipio: str | None = None
    modalidade: str | None = None
    valor_estimado: float | None = None
    data_publicacao: datetime | None = None
    data_abertura_proposta: datetime | None = None
    data_encerramento_proposta: datetime | None = None
    link_pncp: str | None = None
    texto_edital: str | None = None
    cronograma: dict[str, Any] | None = None
    analisar: bool = True


class EditalUpdate(BaseModel):
    titulo: str | None = None
    objeto: str | None = None
    orgao_nome: str | None = None
    uf: str | None = Field(default=None, max_length=2)
    municipio: str | None = None
    modalidade: str | None = None
    data_abertura_proposta: datetime | None = None
    data_encerramento_proposta: datetime | None = None
    cronograma: dict[str, Any] | None = None
    status_usuario: str | None = Field(default=None, pattern="^(novo|acompanhando|participar|descartado)$")
    notas: str | None = None


class ImportarPncpIn(BaseModel):
    referencia: str = Field(min_length=10)


# ----------------------------------------------------------------- perfil / sync / kpis


class FonteWeb(BaseModel):
    nome: str = Field(min_length=2, max_length=120)
    url: str = Field(pattern=r"^https?://[^\s]+$", max_length=800)
    uf: str | None = Field(default=None, max_length=2)


class PerfilOut(ORM):
    ufs: list[str]
    palavras_chave_extra: list[str]
    palavras_excluidas: list[str]
    usar_palavras_atestados: bool
    score_minimo: int
    pre_score_minimo: int
    max_palavras_busca: int
    max_analises_por_sync: int
    usar_diarios: bool = True
    fontes_web: list[FonteWeb] = []

    @field_validator("fontes_web", mode="before")
    @classmethod
    def _fontes(cls, v: Any) -> Any:
        return v or []

    @field_validator("usar_diarios", mode="before")
    @classmethod
    def _diarios(cls, v: Any) -> Any:
        return True if v is None else v


class PerfilIn(BaseModel):
    ufs: list[str] = []
    palavras_chave_extra: list[str] = []
    palavras_excluidas: list[str] = []
    usar_palavras_atestados: bool = True
    score_minimo: int = Field(default=70, ge=0, le=100)
    pre_score_minimo: int = Field(default=45, ge=0, le=100)
    max_palavras_busca: int = Field(default=20, ge=1, le=40)
    max_analises_por_sync: int = Field(default=15, ge=0, le=60)
    usar_diarios: bool = True
    fontes_web: list[FonteWeb] = Field(default_factory=list, max_length=30)


class SyncRunOut(ORM):
    id: int
    origem: str
    iniciado_em: datetime
    finalizado_em: datetime | None
    status: str
    etapa: str | None
    encontrados: int
    novos: int
    candidatos: int
    analisados: int
    aderentes: int
    log: str | None


class KpisOut(BaseModel):
    atestados: int
    atestados_processando: int
    editais_monitorados: int
    analisados: int
    aderentes: int
    alta: int
    ressalvas: int
    baixa: int
    recebendo_propostas: int
    encerrando_7_dias: int
    score_minimo: int
    ultima_sync: SyncRunOut | None
