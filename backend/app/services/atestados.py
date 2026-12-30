"""Ingestão de atestados/CATs: texto (ou visão para escaneados) + extração estruturada por IA."""

import logging
from typing import Any

from pydantic import BaseModel, Field, field_validator

from ..config import get_settings
from ..db import SessionLocal
from ..models import Atestado
from . import pdf
from .llm import carregar_prompt, chat_json, transcrever_imagens

log = logging.getLogger(__name__)
LOTE_OCR = 6


class AtividadeIA(BaseModel):
    descricao: str
    quantidade: float | None = None
    unidade: str | None = None

    @field_validator("quantidade", mode="before")
    @classmethod
    def _num(cls, v: Any) -> Any:
        if isinstance(v, str):
            v = v.replace(".", "").replace(",", ".") if "," in v else v
            try:
                return float(v)
            except ValueError:
                return None
        return v


class AtestadoIA(BaseModel):
    numero_cat: str | None = None
    titulo: str | None = None
    profissional: str | None = None
    empresa_contratada: str | None = None
    contratante: str | None = None
    objeto: str | None = None
    atividades: list[AtividadeIA] = Field(default_factory=list)
    data_inicio: str | None = None
    data_fim: str | None = None
    cidade: str | None = None
    uf: str | None = None
    valor: float | None = None
    palavras_chave: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)

    @field_validator("valor", mode="before")
    @classmethod
    def _valor(cls, v: Any) -> Any:
        if isinstance(v, str):
            limpo = v.replace("R$", "").replace(" ", "")
            if "," in limpo:
                limpo = limpo.replace(".", "").replace(",", ".")
            try:
                return float(limpo)
            except ValueError:
                return None
        return v

    @field_validator("uf", mode="before")
    @classmethod
    def _uf(cls, v: Any) -> Any:
        if isinstance(v, str):
            v = v.strip().upper()[:2]
            return v or None
        return v

    @field_validator("numero_cat", "data_inicio", "data_fim", mode="before")
    @classmethod
    def _str(cls, v: Any) -> Any:
        return None if v is None else str(v)


def extrair_texto_pdf(dados: bytes, max_ocr: int) -> tuple[str, int, int]:
    """Retorna (texto com marcadores de página, nº páginas, nº páginas lidas por visão)."""
    textos = pdf.extrair_paginas(dados)
    sem_texto = pdf.paginas_sem_texto(textos)[:max_ocr]
    if sem_texto:
        for i in range(0, len(sem_texto), LOTE_OCR):
            lote = sem_texto[i : i + LOTE_OCR]
            imagens = pdf.renderizar_paginas_jpeg(dados, lote)
            numeros = [p + 1 for p in lote]
            transcrito = transcrever_imagens(imagens, numeros)
            for idx, num in zip(lote, numeros, strict=True):
                textos[idx] = transcrito.get(num, textos[idx])
    partes = [f"--- Página {i + 1} ---\n{t.strip()}" for i, t in enumerate(textos) if t.strip()]
    return "\n\n".join(partes), len(textos), len(sem_texto)


def processar_atestado(atestado_id: int) -> None:
    s = get_settings()
    with SessionLocal() as db:
        a = db.get(Atestado, atestado_id)
        if a is None or a.arquivo is None or a.status != "processando":
            return
        a.erro = None
        db.commit()
        try:
            texto = a.texto_extraido or ""
            if not texto.strip():  # preenchido só quando um reinício interrompeu depois do OCR
                texto, paginas, ocr = extrair_texto_pdf(a.arquivo.dados, s.max_paginas_ocr_atestado)
                a.texto_extraido = texto[:200_000]
                a.paginas = paginas
                a.paginas_ocr = ocr
                db.commit()
            if not texto.strip():
                raise ValueError("Não foi possível ler texto do PDF")
            bruto = chat_json(
                carregar_prompt("extrair_atestado"),
                f"Arquivo: {a.arquivo_nome}\n\nTexto do documento:\n{texto[:80_000]}",
                max_tokens=12000,
            )
            dados = AtestadoIA.model_validate(bruto)
            a.numero_cat = dados.numero_cat
            a.titulo = (dados.titulo or a.arquivo_nome)[:300]
            a.profissional = dados.profissional
            a.empresa_contratada = dados.empresa_contratada
            a.contratante = dados.contratante
            a.objeto = dados.objeto
            a.atividades = [at.model_dump() for at in dados.atividades]
            a.data_inicio = dados.data_inicio
            a.data_fim = dados.data_fim
            a.cidade = dados.cidade
            a.uf = dados.uf
            a.valor = dados.valor
            a.palavras_chave = [k.strip() for k in dados.palavras_chave if k.strip()][:12]
            a.tags = [t.strip() for t in dados.tags if t.strip()][:10]
            a.status = "pronto"
            db.commit()
        except Exception as exc:  # noqa: BLE001 - o erro é mostrado ao usuário no card
            log.exception("Falha ao processar atestado %s", atestado_id)
            db.rollback()
            a = db.get(Atestado, atestado_id)
            if a is not None:
                a.status = "erro"
                a.erro = str(exc)[:1000]
                db.commit()
