"""Motor de aderência: requisitos de qualificação técnica do edital × acervo técnico."""

import json
import logging
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from ..config import get_settings
from ..db import SessionLocal, agora
from ..models import Atestado, Edital, MatrizItem, Requisito
from . import pdf, pncp
from .atestados import extrair_texto_pdf
from .llm import carregar_prompt, chat_json

log = logging.getLogger(__name__)

MAX_CHARS_TRECHOS = 45_000
PADROES_QUALIFICACAO = re.compile(
    r"qualifica[çc][ãa]o\s+t[ée]cnica|capacidade\s+t[ée]cnic|capacita[çc][ãa]o\s+t[ée]cnic|"
    r"atestado|acervo\s+t[ée]cnico|\bCAT\b|parcela[s]?\s+de\s+maior\s+relev|"
    r"experi[êe]ncia\s+(anterior|m[íi]nima|comprovada)|respons[áa]vel\s+t[ée]cnico|"
    r"quantitativo[s]?\s+m[íi]nimo|impugna[çc]|esclarecimento|sess[ãa]o\s+p[úu]blica",
    re.I,
)


# ----------------------------------------------------------------------------- cálculo


def faixa_do_score(score: float) -> str:
    if score >= 90:
        return "alta"
    if score >= 70:
        return "ressalvas"
    return "baixa"


RECOMENDACOES = {
    "alta": "Pode participar",
    "ressalvas": "Participar com ressalvas",
    "baixa": "Não recomendado",
}


def resultado_do_requisito(aderencia: float) -> str:
    if aderencia >= 70:
        return "ATENDIDO"
    if aderencia >= 50:
        return "PARCIAL"
    return "LACUNA"


def calcular_score(requisitos: list[dict[str, Any]]) -> float:
    """Média ponderada (obrigatório peso 1, desejável 0,4). Lacuna obrigatória impede faixa 'alta'."""
    if not requisitos:
        return 0.0
    soma = peso_total = 0.0
    lacuna_obrigatoria = False
    for r in requisitos:
        ader = max(0.0, min(100.0, float(r.get("aderencia") or 0)))
        peso = 1.0 if r.get("obrigatorio", True) else 0.4
        soma += ader * peso
        peso_total += peso
        if r.get("obrigatorio", True) and ader < 50:
            lacuna_obrigatoria = True
    score = soma / peso_total if peso_total else 0.0
    if lacuna_obrigatoria:
        score = min(score, 69.0)
    return round(score, 1)


# ----------------------------------------------------------------------------- texto do edital


def recortar_trechos(texto: str, limite: int = MAX_CHARS_TRECHOS) -> str:
    """Mantém o início (objeto) + janelas ao redor de termos de qualificação técnica."""
    if len(texto) <= limite:
        return texto
    janelas: list[tuple[int, int]] = [(0, 5000)]
    for m in PADROES_QUALIFICACAO.finditer(texto):
        janelas.append((max(0, m.start() - 1200), min(len(texto), m.end() + 3000)))
    janelas.sort()
    unidas: list[list[int]] = []
    for ini, fim in janelas:
        if unidas and ini <= unidas[-1][1]:
            unidas[-1][1] = max(unidas[-1][1], fim)
        else:
            unidas.append([ini, fim])
    partes, total = [], 0
    for ini, fim in unidas:
        trecho = texto[ini:fim]
        if total + len(trecho) > limite:
            trecho = trecho[: max(0, limite - total)]
        if trecho:
            partes.append(trecho)
            total += len(trecho)
        if total >= limite:
            break
    return "\n[...]\n".join(partes)


def texto_de_documento(dados: bytes, nome: str) -> list[tuple[str, bytes]]:
    if pdf.eh_pdf(dados):
        return [(nome, dados)]
    if pdf.eh_zip(dados):
        return pdf.pdfs_de_zip(dados)
    return []


def obter_texto_pncp(e: Edital) -> tuple[str, str | None, bool]:
    """Baixa edital/TR do PNCP. Retorna (texto, documento usado, parcial?)."""
    s = get_settings()
    if not (e.orgao_cnpj and e.ano and e.sequencial):
        return "", None, True
    textos: list[str] = []
    usados: list[str] = []
    parcial = False
    max_documentos = 3
    for arq in pncp.listar_arquivos(e.orgao_cnpj, e.ano, e.sequencial)[:8]:
        if len(usados) >= max_documentos:
            break
        if len(usados) >= 2 and PADROES_QUALIFICACAO.search("\n".join(textos)):
            break
        try:
            dados = pncp.baixar_arquivo(arq["url"])
        except pncp.PncpError as exc:
            log.warning("Não baixou %s: %s", arq.get("url"), exc)
            parcial = True
            continue
        for nome, pdf_bytes in texto_de_documento(dados, arq.get("titulo") or "documento"):
            if len(usados) >= max_documentos:
                break
            try:
                texto, _, _ = extrair_texto_pdf(pdf_bytes, s.max_paginas_ocr_edital)
            except Exception as exc:  # noqa: BLE001
                log.warning("Não leu %s: %s", nome, exc)
                parcial = True
                continue
            if texto.strip():
                textos.append(f"===== DOCUMENTO: {nome} =====\n{texto}")
                usados.append(nome)
    if not textos:
        parcial = True
    return "\n\n".join(textos), ", ".join(usados) or None, parcial


# ----------------------------------------------------------------------------- IA


class AtestadoNivelIA(BaseModel):
    atestado_id: int
    nivel: Literal["ATENDE", "PARCIAL", "NAO"] = "NAO"
    evidencia: str | None = None

    @field_validator("nivel", mode="before")
    @classmethod
    def _nivel(cls, v: Any) -> Any:
        v = str(v or "NAO").upper().replace("Ã", "A").strip()
        return v if v in ("ATENDE", "PARCIAL", "NAO") else "NAO"


class RequisitoIA(BaseModel):
    descricao: str
    categoria: str | None = None
    obrigatorio: bool = True
    quantitativo_exigido: str | None = None
    aderencia: float = 0
    evidencia: str | None = None
    lacuna: str | None = None
    acao_recomendada: str | None = None
    atestados: list[AtestadoNivelIA] = Field(default_factory=list)

    @field_validator("quantitativo_exigido", "evidencia", "lacuna", "acao_recomendada", mode="before")
    @classmethod
    def _str(cls, v: Any) -> Any:
        return None if v is None else str(v)


class AnaliseIA(BaseModel):
    escopo_compativel: bool = True
    motivo_escopo: str | None = None
    derivado_do_objeto: bool = False
    requisitos: list[RequisitoIA] = Field(default_factory=list)
    justificativa: str | None = None
    risco_principal: str | None = None
    cronograma: dict[str, str | None] = Field(default_factory=dict)

    @field_validator("motivo_escopo", mode="before")
    @classmethod
    def _motivo(cls, v: Any) -> Any:
        return None if v is None else str(v)


def resumo_atestados(atestados: list[Atestado]) -> list[dict[str, Any]]:
    return [
        {
            "atestado_id": a.id,
            "numero_cat": a.numero_cat,
            "titulo": a.titulo,
            "contratante": a.contratante,
            "objeto": a.objeto,
            "atividades": a.atividades,
            "periodo": f"{a.data_inicio or '?'} a {a.data_fim or '?'}",
            "local": f"{a.cidade or ''}/{a.uf or ''}",
            "profissional": a.profissional,
            "empresa_contratada": a.empresa_contratada,
        }
        for a in atestados
    ]


def analisar_edital(edital_id: int, baixar_documentos: bool = True) -> None:
    with SessionLocal() as db:
        e = db.get(Edital, edital_id)
        if e is None:
            return
        e.status_analise = "analisando"
        e.erro = None
        db.commit()
        try:
            atestados = list(db.scalars(select(Atestado).where(Atestado.status == "pronto").order_by(Atestado.id)))
            if not atestados:
                raise ValueError("Cadastre ao menos um atestado processado antes de analisar editais")

            if e.fonte == "pncp" and e.orgao_cnpj:
                try:
                    det = pncp.detalhe_compra(e.orgao_cnpj, e.ano or 0, e.sequencial or 0)
                    aplicar_dados_pncp(e, det)
                except pncp.PncpError as exc:
                    log.warning("Detalhe PNCP indisponível: %s", exc)
                if baixar_documentos or not e.texto_edital:
                    texto, doc, parcial = obter_texto_pncp(e)
                    if texto:
                        e.texto_edital = recortar_trechos(texto)
                        e.documento_analisado = doc
                    e.analise_parcial = parcial
            db.commit()

            trechos = e.texto_edital or ""
            if not trechos.strip():
                e.analise_parcial = True
            entrada = {
                "edital": {
                    "orgao": e.orgao_nome,
                    "uf": e.uf,
                    "municipio": e.municipio,
                    "modalidade": e.modalidade,
                    "titulo": e.titulo,
                    "objeto": e.objeto,
                    "informacao_complementar": (e.informacao_complementar or "")[:4000],
                },
                "trechos_do_edital": recortar_trechos(trechos)
                or "(documentos do edital indisponíveis — analise pelo objeto)",
                "atestados": resumo_atestados(atestados),
            }
            bruto = chat_json(
                carregar_prompt("analisar_edital"),
                json.dumps(entrada, ensure_ascii=False, default=str),
                max_tokens=24000,
            )
            analise = AnaliseIA.model_validate(bruto)
            salvar_analise(db, e, analise, {a.id for a in atestados})
            db.commit()
        except Exception as exc:  # noqa: BLE001
            log.exception("Falha ao analisar edital %s", edital_id)
            db.rollback()
            e = db.get(Edital, edital_id)
            if e is not None:
                e.status_analise = "erro"
                e.erro = str(exc)[:1000]
                db.commit()


def _limite_aderencia_por_matriz(niveis: list[str]) -> float:
    """A aderência não pode superar o que a matriz de comprovação efetivamente comprova."""
    if "ATENDE" in niveis:
        return 100.0
    if "PARCIAL" in niveis:
        return 85.0
    return 45.0


def salvar_analise(db, e: Edital, analise: AnaliseIA, ids_validos: set[int]) -> None:
    e.requisitos.clear()
    db.flush()
    reqs_dict = []
    for ordem, r in enumerate(analise.requisitos):
        ader = max(0.0, min(100.0, float(r.aderencia or 0)))
        req = Requisito(
            ordem=ordem,
            descricao=r.descricao[:2000],
            categoria=(r.categoria or None),
            obrigatorio=r.obrigatorio,
            quantitativo_exigido=r.quantitativo_exigido,
            aderencia=ader,
            resultado=resultado_do_requisito(ader),
            evidencia=r.evidencia,
            lacuna=r.lacuna,
            acao_recomendada=r.acao_recomendada,
        )
        vistos: set[int] = set()
        niveis: list[str] = []
        for item in r.atestados:
            if item.atestado_id in ids_validos and item.atestado_id not in vistos:
                vistos.add(item.atestado_id)
                niveis.append(item.nivel)
                req.matriz.append(MatrizItem(atestado_id=item.atestado_id, nivel=item.nivel, evidencia=item.evidencia))
        ader = min(ader, _limite_aderencia_por_matriz(niveis))
        req.aderencia = ader
        req.resultado = resultado_do_requisito(ader)
        e.requisitos.append(req)
        reqs_dict.append({"aderencia": ader, "obrigatorio": r.obrigatorio})
    score = calcular_score(reqs_dict)
    escopo = bool(analise.escopo_compativel)
    if not escopo:
        score = min(score, 30.0)
    e.score = score
    e.faixa = faixa_do_score(score)
    e.recomendacao = "Fora do escopo do acervo" if not escopo else RECOMENDACOES[e.faixa]
    e.escopo_compativel = escopo
    e.motivo_escopo = analise.motivo_escopo
    e.justificativa = analise.justificativa
    e.risco_principal = analise.risco_principal
    if analise.derivado_do_objeto:
        e.analise_parcial = True
    crono = dict(e.cronograma or {})
    for k in ("esclarecimento_ate", "impugnacao_ate", "sessao_publica"):
        v = (analise.cronograma or {}).get(k)
        if v and not crono.get(k):
            crono[k] = v
    e.cronograma = crono
    e.status_analise = "concluida"
    e.analisado_em = agora()


def aplicar_dados_pncp(e: Edital, d: pncp.EditalPncp) -> None:
    e.numero_controle_pncp = d.numero_controle_pncp or e.numero_controle_pncp
    e.orgao_cnpj, e.ano, e.sequencial = d.orgao_cnpj, d.ano, d.sequencial
    for campo in (
        "orgao_nome",
        "unidade_nome",
        "uf",
        "municipio",
        "modalidade",
        "objeto",
        "informacao_complementar",
        "valor_estimado",
        "data_publicacao",
        "data_abertura_proposta",
        "data_encerramento_proposta",
        "link_sistema_origem",
    ):
        valor = getattr(d, campo)
        if valor not in (None, ""):
            setattr(e, campo, valor)
    if not e.titulo and d.titulo:
        e.titulo = d.titulo
    e.link_pncp = d.link_pncp
