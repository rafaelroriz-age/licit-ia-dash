"""Motor de aderência: requisitos de qualificação técnica do edital × acervo técnico."""

import json
import logging
import re
import uuid
from datetime import timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field, StrictBool, field_validator
from sqlalchemy import or_, select, update

from ..config import get_settings
from ..db import SessionLocal, agora
from ..models import Atestado, Edital, MatrizItem, Requisito
from . import fontes_externas, pdf, pncp
from .atestados import extrair_texto_pdf
from .llm import carregar_prompt, chat_json
from .matcher import PreFiltro, normalizar_frase

log = logging.getLogger(__name__)

MAX_CHARS_TRECHOS = 45_000
PADROES_QUALIFICACAO = re.compile(
    r"qualifica[çc][ãa]o\s+t[ée]cnica|capacidade\s+t[ée]cnic|capacita[çc][ãa]o\s+t[ée]cnic|"
    r"atestado|acervo\s+t[ée]cnico|\bCAT\b|parcela[s]?\s+de\s+maior\s+relev|"
    r"experi[êe]ncia\s+(anterior|m[íi]nima|comprovada)|respons[áa]vel\s+t[ée]cnico|"
    r"quantitativo[s]?\s+m[íi]nimo|impugna[çc]|esclarecimento|sess[ãa]o\s+p[úu]blica",
    re.I,
)
# Termos que marcam a seção de habilitação técnica: janela larga e prioridade alta no recorte.
TERMOS_FORTES = re.compile(
    r"qualifica[çc][ãa]o\s+t[ée]cnica|capacidade\s+t[ée]cnic|atestado|acervo\s+t[ée]cnico|\bCAT\b|"
    r"parcela[s]?\s+de\s+maior\s+relev|quantitativo[s]?\s+m[íi]nimo|experi[êe]ncia\s+(anterior|m[íi]nima|comprovada)",
    re.I,
)
# Cronograma, responsável técnico e consórcio: janela curta e prioridade baixa.
TERMOS_FRACOS = re.compile(
    r"respons[áa]vel\s+t[ée]cnico|impugna[çc]|esclarecimento|sess[ãa]o\s+p[úu]blica|cons[óo]rcio",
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
    """Mantém o início (objeto) + as janelas mais densas em termos de qualificação técnica.

    As janelas são escolhidas por prioridade e devolvidas na ordem do documento, para que
    menções de cronograma no início não consumam o espaço da seção de habilitação técnica.
    """
    if len(texto) <= limite:
        return texto
    janelas: list[tuple[int, int, int]] = [(0, 5000, 1000)]
    for m in TERMOS_FORTES.finditer(texto):
        janelas.append((max(0, m.start() - 1200), min(len(texto), m.end() + 3000), 3))
    for m in TERMOS_FRACOS.finditer(texto):
        janelas.append((max(0, m.start() - 300), min(len(texto), m.end() + 700), 1))
    janelas.sort()
    grupos: list[list[int]] = []
    for ini, fim, peso in janelas:
        if grupos and ini <= grupos[-1][1]:
            grupos[-1][1] = max(grupos[-1][1], fim)
            grupos[-1][2] += peso
        else:
            grupos.append([ini, fim, peso])
    escolhidos: list[tuple[int, int]] = []
    total = 0
    for ini, fim, _ in sorted(grupos, key=lambda g: (-g[2], g[0])):
        if total >= limite:
            break
        fim = min(fim, ini + limite - total)
        escolhidos.append((ini, fim))
        total += fim - ini
    return "\n[...]\n".join(texto[ini:fim] for ini, fim in sorted(escolhidos))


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
    exige_cat: StrictBool | None = None
    evidencia_cat: str | None = None
    aderencia: float = 0
    evidencia: str | None = None
    lacuna: str | None = None
    acao_recomendada: str | None = None
    pasta_consultada: str | None = None
    atestados: list[AtestadoNivelIA] = Field(default_factory=list)

    @field_validator("quantitativo_exigido", "evidencia", "lacuna", "acao_recomendada", mode="before")
    @classmethod
    def _str(cls, v: Any) -> Any:
        return None if v is None else str(v)


class ExigenciaDocumentalIA(BaseModel):
    """Exigência de habilitação técnica que o acervo de atestados não comprova (registro, vínculo, equipe)."""

    descricao: str
    clausula: str | None = None

    @field_validator("descricao", "clausula", mode="before")
    @classmethod
    def _str(cls, v: Any) -> Any:
        return None if v is None else str(v)[:600]


class AnaliseIA(BaseModel):
    escopo_compativel: bool = True
    motivo_escopo: str | None = None
    derivado_do_objeto: bool = False
    requisitos: list[RequisitoIA] = Field(default_factory=list)
    outras_exigencias: list[ExigenciaDocumentalIA] = Field(default_factory=list)
    consorcio_permitido: StrictBool | None = None
    evidencia_consorcio: str | None = None
    justificativa: str | None = None
    risco_principal: str | None = None
    cronograma: dict[str, str | None] = Field(default_factory=dict)

    @field_validator("motivo_escopo", "evidencia_consorcio", mode="before")
    @classmethod
    def _motivo(cls, v: Any) -> Any:
        return None if v is None else str(v)

    @field_validator("outras_exigencias", mode="before")
    @classmethod
    def _outras(cls, v: Any) -> Any:
        if not isinstance(v, list):
            return []
        itens = [{"descricao": i} if isinstance(i, str) else i for i in v]
        return [i for i in itens if isinstance(i, dict) and str(i.get("descricao") or "").strip()][:15]


def resumo_atestados(atestados: list[Atestado]) -> list[dict[str, Any]]:
    return [
        {
            "atestado_id": a.id,
            "numero_cat": a.numero_cat,
            "categoria_acervo": a.categoria_acervo,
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


RESERVA_ANALISE = timedelta(minutes=3)  # renovada pelo pulso do trabalho (services/jobs.py)


def reservar_analise(db, edital_id: int, dono: str) -> bool:
    """Reserva atômica: de dois processos que tentam o mesmo edital, só um recebe True."""
    agora_ = agora()
    pego = db.execute(
        update(Edital)
        .where(
            Edital.id == edital_id,
            or_(
                Edital.status_analise != "analisando",
                Edital.analise_dono == dono,
                Edital.analise_lease_ate.is_(None),
                Edital.analise_lease_ate < agora_,
            ),
        )
        .values(status_analise="analisando", analise_dono=dono, analise_lease_ate=agora_ + RESERVA_ANALISE, erro=None)
        .execution_options(synchronize_session=False)
    ).rowcount
    db.commit()
    return bool(pego)


def _ainda_reservado(db, e: Edital, dono: str) -> bool:
    """Trava a linha e confirma que ninguém assumiu, ou pediu nova análise, enquanto a IA respondia."""
    db.refresh(e, with_for_update=True)
    return e.status_analise == "analisando" and e.analise_dono == dono


def analisar_edital(edital_id: int, baixar_documentos: bool = True, dono: str | None = None) -> bool:
    """Analisa e grava o resultado. Retorna False se o edital está, ou passou a estar, com outro trabalho."""
    dono = dono or f"avulso:{uuid.uuid4().hex[:12]}"
    with SessionLocal() as db:
        if not reservar_analise(db, edital_id, dono):
            return False
        e = db.get(Edital, edital_id)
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
            elif (
                e.fonte == "web"
                and fontes_externas.eh_link_pdf(e.link_sistema_origem)
                and (baixar_documentos or not e.texto_edital)
            ):
                try:
                    dados, nome = fontes_externas.baixar_pdf(e.link_sistema_origem or "")
                    texto, _, _ = extrair_texto_pdf(dados, get_settings().max_paginas_ocr_edital)
                    if texto.strip():
                        e.texto_edital = recortar_trechos(texto)
                        e.documento_analisado = nome
                        e.analise_parcial = False
                except fontes_externas.FonteError as exc:
                    log.warning("PDF da página de origem indisponível: %s", exc)
                    e.analise_parcial = True
            # O download demora: se o usuário enviou outro documento nesse meio tempo, vale o dele.
            db.flush()
            if not _ainda_reservado(db, e, dono):
                db.rollback()
                log.info("Documento baixado para o edital %s descartado: outro trabalho assumiu", edital_id)
                return False
            db.commit()

            if e.fonte == "manual" and e.texto_edital:
                e.analise_parcial = False
            trechos = e.texto_edital or ""
            if not trechos.strip():
                e.analise_parcial = True
            entrada = {
                "titulo": e.titulo,
                "objeto": e.objeto,
                "trechos_do_edital": recortar_trechos(trechos),
            }
            analise = analisar_com_cat(entrada, atestados, parcial=e.analise_parcial)
            # A classificação pode ter mudado enquanto a IA processava.
            db.flush()
            db.expire_all()
            if not _ainda_reservado(db, e, dono):
                db.rollback()
                log.info("Análise do edital %s descartada: outro trabalho assumiu", edital_id)
                return False
            atuais = list(db.scalars(select(Atestado).where(Atestado.status == "pronto")))
            permitidos = {
                i: {a.id for a in atuais if elegivel_cat(a, r.exige_cat)} for i, r in enumerate(analise.requisitos)
            }
            salvar_analise(db, e, analise, permitidos)
            db.commit()
            return True
        except Exception as exc:  # noqa: BLE001
            log.exception("Falha ao analisar edital %s", edital_id)
            db.rollback()
            e = db.get(Edital, edital_id)
            if e is None:
                return False  # excluído durante a análise
            if not _ainda_reservado(db, e, dono):
                db.rollback()
                return False
            e.status_analise = "erro"
            e.erro = str(exc)[:1000]
            db.commit()
            return True


COM_CAT = "acervo_tecnico_com_cat"
SEM_CAT = "acervo_tecnico_sem_cat"


def elegivel_cat(a: Atestado, exige_cat: bool | None) -> bool:
    """Pendentes nunca podem comprovar requisito; o número sozinho não comprova a CAT."""
    if a.status != "pronto" or exige_cat is None:
        return False
    com_cat = a.categoria_acervo == COM_CAT and bool((a.numero_cat or "").strip())
    return com_cat if exige_cat else com_cat or a.categoria_acervo == SEM_CAT


class ResultadoMatching(BaseModel):
    requisito_id: int
    aderencia: float = 0
    evidencia: str | None = None
    lacuna: str | None = None
    acao_recomendada: str | None = None
    atestados: list[AtestadoNivelIA] = Field(default_factory=list)


class MatchingIA(BaseModel):
    resultados: list[ResultadoMatching] = Field(default_factory=list)


PADRAO_CAT = re.compile(
    r"\bcat\b|\bcats\b|certidao de acervo tecnico|"
    # Atestado registrado/averbado no conselho equivale a CAT com registro de atestado.
    r"atestados?\b(?:\W+\w+){0,12}?\W+(?:registrad|averbad)\w*\W+(?:\w+\W+){0,3}?(?:crea|cau|conselho)"
)
DISPENSA_CAT = re.compile(r"\bsem cat\b|dispens|nao (?:se )?exig|nao (?:sera )?obrig")
MENCIONA_ART = re.compile(r"\barts?\b(?! \d)|anotac\w* de responsabilidade tecnica")


def _natureza(categoria: str | None) -> str | None:
    c = normalizar_frase(categoria or "")
    return "operacional" if "operacional" in c else "profissional" if "profissional" in c else None


def classificar_evidencia(r: RequisitoIA, texto: str, cat_explicada: set[str] | None = None) -> bool | None:
    """A classificação deve ter citação encontrada no edital, não apenas inferência da IA.

    ``cat_explicada`` traz as naturezas (operacional/profissional) cujos requisitos já têm a
    cláusula de CAT validada. Assim, um requisito técnico-operacional que exige atestado com ART
    não fica indeterminado só porque a CAT do técnico-profissional aparece em outra cláusula.
    """
    evidencia = normalizar_frase(r.evidencia_cat or "")
    if not evidencia or not texto or f" {evidencia} " not in f" {normalizar_frase(texto)} ":
        return None
    menciona_cat = bool(PADRAO_CAT.search(evidencia))
    dispensa_explicita = bool(DISPENSA_CAT.search(evidencia))
    if r.exige_cat is True and (not menciona_cat or dispensa_explicita):
        return None
    if r.exige_cat is False and menciona_cat and not dispensa_explicita:
        return None
    if r.exige_cat is False and PADRAO_CAT.search(normalizar_frase(texto)) and not dispensa_explicita:
        # Quando o edital cita CAT em alguma cláusula, ausência na citação isolada não prova dispensa,
        # salvo se a CAT citada já pertence a requisito de outra natureza (operacional × profissional).
        natureza = _natureza(r.categoria)
        if natureza is None or not (cat_explicada or set()) - {natureza}:
            return None
    return r.exige_cat


def classificar_requisitos(requisitos: list[RequisitoIA], texto: str) -> list[bool | None]:
    """Valida primeiro as exigências de CAT e depois as dispensas, que dependem delas."""
    exige = [classificar_evidencia(r, texto) if r.exige_cat is True else None for r in requisitos]
    explicada = {n for r, c in zip(requisitos, exige, strict=True) if c is True and (n := _natureza(r.categoria))}
    return [
        c if r.exige_cat is True else classificar_evidencia(r, texto, explicada)
        for r, c in zip(requisitos, exige, strict=True)
    ]


def _matching_grupo(
    requisitos: list[tuple[int, RequisitoIA]], atestados: list[Atestado], objeto: str | None = None
) -> dict[int, ResultadoMatching]:
    if not requisitos or not atestados:
        return {}
    entrada = {
        "objeto_edital": objeto,
        "requisitos": [
            {
                "requisito_id": i,
                **r.model_dump(exclude={"atestados", "aderencia", "evidencia", "lacuna", "acao_recomendada"}),
            }
            for i, r in requisitos
        ],
        "atestados": resumo_atestados(atestados),
    }
    bruto = chat_json(carregar_prompt("matching_cat"), json.dumps(entrada, ensure_ascii=False), max_tokens=18000)
    resultados = MatchingIA.model_validate(bruto)
    ids = {a.id for a in atestados}
    validos = {i for i, _ in requisitos}
    saida = {}
    for r in resultados.resultados:
        if r.requisito_id not in validos or r.requisito_id in saida:
            continue
        r.atestados = [a for a in r.atestados if a.atestado_id in ids]
        r.aderencia = min(max(0, r.aderencia), _limite_aderencia_por_matriz([a.nivel for a in r.atestados]))
        if not any(a.nivel != "NAO" for a in r.atestados):
            r.evidencia = None
        saida[r.requisito_id] = r
    return saida


def analisar_com_cat(entrada: dict, atestados: list[Atestado], parcial: bool = False) -> AnaliseIA:
    """Extração independente do acervo; matching com pools elegíveis por requisito."""
    texto = entrada.get("trechos_do_edital") or ""
    if not texto.strip():
        return AnaliseIA(
            derivado_do_objeto=True,
            justificativa="Documentos indisponíveis. Não é possível verificar a exigência de CAT.",
            risco_principal="Anexar o edital completo para validar a habilitação.",
        )
    bruto = chat_json(
        carregar_prompt("extrair_requisitos_cat"), json.dumps(entrada, ensure_ascii=False), max_tokens=10000
    )
    analise = AnaliseIA.model_validate(bruto)
    # Nunca aceitar matches/justificativas produzidos pela extração, que não recebeu acervo.
    perfil = PreFiltro(
        [
            {"objeto": a.objeto, "atividades": a.atividades, "palavras_chave": a.palavras_chave, "tags": a.tags}
            for a in atestados
        ]
    )
    resultado_escopo = perfil.avaliar(entrada.get("objeto") or "")
    analise.escopo_compativel = not bool(resultado_escopo["bloqueio"])
    analise.motivo_escopo = resultado_escopo["bloqueio"]
    analise.risco_principal = None
    classes = [None] * len(analise.requisitos)
    if not analise.derivado_do_objeto:
        classes = classificar_requisitos(analise.requisitos, texto)
    for r, c in zip(analise.requisitos, classes, strict=True):
        r.exige_cat = c
        if r.exige_cat is None:
            r.evidencia_cat = None
        r.aderencia, r.atestados, r.evidencia = 0, [], None
        r.lacuna = None
        r.acao_recomendada = None
        r.pasta_consultada = None
    analise.consorcio_permitido = validar_consorcio(analise, texto)
    if analise.consorcio_permitido is None:
        analise.evidencia_consorcio = None

    com = [a for a in atestados if elegivel_cat(a, True)]
    sem = [a for a in atestados if elegivel_cat(a, False) and a.categoria_acervo == SEM_CAT]
    exige = [(i, r) for i, r in enumerate(analise.requisitos) if r.exige_cat is True]
    dispensa = [(i, r) for i, r in enumerate(analise.requisitos) if r.exige_cat is False]
    resultados = _matching_grupo(exige, com, entrada.get("objeto"))
    sem_resultados = _matching_grupo(dispensa, sem, entrada.get("objeto"))
    # CAT como fallback somente para requisitos sem CAT obrigatória não atendidos pelo acervo sem CAT.
    faltantes = [(i, r) for i, r in dispensa if i not in sem_resultados or sem_resultados[i].aderencia < 70]
    fallback = _matching_grupo(faltantes, com, entrada.get("objeto"))
    resultados.update(sem_resultados)
    for i, r in fallback.items():
        if i not in resultados or r.aderencia > resultados[i].aderencia:
            resultados[i] = r
    com_fallback = {i for i, _ in faltantes if com}
    for i, r in enumerate(analise.requisitos):
        if r.exige_cat is True:
            r.pasta_consultada = "com_cat"
        elif r.exige_cat is False:
            r.pasta_consultada = "sem_cat_e_com_cat" if i in com_fallback else "sem_cat"
        if r.exige_cat is None:
            r.lacuna = "Exigência de CAT indeterminada: revisar o edital."
            r.acao_recomendada = "Conferir a cláusula original de qualificação técnica."
        elif i not in resultados:
            r.lacuna = "Nenhum atestado da categoria elegível comprovou este requisito."
        else:
            m = resultados[i]
            r.aderencia, r.atestados, r.evidencia, r.lacuna, r.acao_recomendada = (
                m.aderencia,
                m.atestados,
                m.evidencia,
                m.lacuna,
                m.acao_recomendada,
            )
        if r.exige_cat is False and MENCIONA_ART.search(normalizar_frase(r.evidencia_cat or "")):
            aviso = "Anexar a ART do profissional vinculada a cada atestado."
            r.acao_recomendada = f"{r.acao_recomendada.rstrip('.')}. {aviso}" if r.acao_recomendada else aviso
    if not analise.requisitos:
        analise.justificativa = "Nenhum requisito de qualificação técnica foi identificado nos trechos lidos do edital."
    if parcial or any(r.exige_cat is None for r in analise.requisitos):
        analise.risco_principal = "Leitura parcial ou requisito de CAT indeterminado; revisar documentação."
    return analise


def validar_consorcio(analise: AnaliseIA, texto: str) -> bool | None:
    """Só aceita a regra de consórcio com citação literal do edital que fale em consórcio."""
    citacao = normalizar_frase(analise.evidencia_consorcio or "")
    if analise.consorcio_permitido is None or "consorci" not in citacao:
        return None
    if f" {citacao} " not in f" {normalizar_frase(texto)} ":
        return None
    veda = bool(re.search(r"\bnao\b.{0,40}\b(?:permitid|admitid|aceit)|\bvedad|\bproibid", citacao))
    return None if veda == analise.consorcio_permitido else analise.consorcio_permitido


def _limite_aderencia_por_matriz(niveis: list[str]) -> float:
    """A aderência não pode superar o que a matriz de comprovação efetivamente comprova."""
    if "ATENDE" in niveis:
        return 100.0
    if "PARCIAL" in niveis:
        return 69.0
    return 45.0


DATA_CRONOGRAMA = re.compile(r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2})?)?$")


def montar_parecer(
    db, requisitos: list[Requisito], escopo: bool, consorcio_permitido: bool | None = None
) -> tuple[str | None, str | None]:
    """Justificativa e risco principal derivados da matriz já validada, sem nova chamada à IA."""
    if not requisitos:
        return None, None
    atendidos = sum(r.resultado == "ATENDIDO" for r in requisitos)
    parciais = sum(r.resultado == "PARCIAL" for r in requisitos)
    lacunas = sum(r.resultado == "LACUNA" for r in requisitos)
    partes = [
        f"{atendidos} de {len(requisitos)} requisito(s) de qualificação técnica atendido(s), "
        f"{parciais} parcial(is) e {lacunas} com lacuna."
    ]
    comprovantes: list[str] = []
    for r in requisitos:
        for m in r.matriz:
            if m.nivel != "ATENDE":
                continue
            a = db.get(Atestado, m.atestado_id)
            nome = f"CAT {a.numero_cat}" if a and a.numero_cat else (a.titulo if a else None) or f"#{m.atestado_id}"
            if nome not in comprovantes:
                comprovantes.append(nome)
    if comprovantes:
        partes.append(f"Comprovação principal: {', '.join(comprovantes[:4])}.")
    obrigatorios = [r for r in requisitos if r.obrigatorio]
    sem_prova = [r for r in obrigatorios if r.resultado == "LACUNA"]
    parcial = [r for r in obrigatorios if r.resultado == "PARCIAL"]
    if not escopo:
        partes.append("O objeto do edital está fora das atividades comprovadas no acervo.")
    if sem_prova:
        saida = (
            "obter novo atestado (o edital veda consórcio)"
            if consorcio_permitido is False
            else "obter novo atestado ou avaliar a formação de consórcio"
        )
        partes.append(f"Há exigência obrigatória sem comprovação: complementar a documentação, {saida}.")
    elif parcial:
        partes.append("Há comprovação parcial: conferir os quantitativos mínimos e selecionar as páginas de evidência.")
    else:
        partes.append("O acervo comprova as exigências obrigatórias identificadas.")
    critico = (sem_prova or parcial or [None])[0]
    risco = None
    if critico is not None:
        risco = critico.descricao
        if critico.quantitativo_exigido:
            risco += f" (exigido: {critico.quantitativo_exigido})"
        if critico.lacuna:
            risco += f" — {critico.lacuna}"
        risco = risco.rstrip(".") + "."
    return " ".join(partes), risco


def salvar_analise(db, e: Edital, analise: AnaliseIA, ids_validos: dict[int, set[int]]) -> None:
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
            exige_cat=r.exige_cat,
            evidencia_cat=r.evidencia_cat,
            aderencia=ader,
            resultado=resultado_do_requisito(ader),
            evidencia=r.evidencia,
            lacuna=r.lacuna,
            acao_recomendada=r.acao_recomendada,
            pasta_consultada=r.pasta_consultada,
        )
        vistos: set[int] = set()
        niveis: list[str] = []
        for item in r.atestados:
            if item.atestado_id in ids_validos.get(ordem, set()) and item.atestado_id not in vistos:
                vistos.add(item.atestado_id)
                niveis.append(item.nivel)
                req.matriz.append(MatrizItem(atestado_id=item.atestado_id, nivel=item.nivel, evidencia=item.evidencia))
        ader = min(ader, _limite_aderencia_por_matriz(niveis))
        if r.exige_cat is None or not any(n != "NAO" for n in niveis):
            req.evidencia = None
        req.aderencia = ader
        req.resultado = resultado_do_requisito(ader)
        e.requisitos.append(req)
        reqs_dict.append({"aderencia": ader, "obrigatorio": r.obrigatorio})
    cats = [r.exige_cat for r in analise.requisitos]
    e.exige_cat = True if True in cats else False if cats and all(c is False for c in cats) else None
    indeterminado = not cats or any(c is None for c in cats)
    if analise.derivado_do_objeto or indeterminado:
        e.analise_parcial = True
    score = calcular_score(reqs_dict)
    if e.analise_parcial:
        score = min(score, 69.0)
    escopo = bool(analise.escopo_compativel)
    if not escopo:
        score = min(score, 30.0)
    e.score = score
    e.faixa = faixa_do_score(score)
    e.recomendacao = (
        "Revisar documentação e exigência de CAT"
        if e.analise_parcial
        else "Fora do escopo do acervo"
        if not escopo
        else RECOMENDACOES[e.faixa]
    )
    e.escopo_compativel = escopo
    e.motivo_escopo = analise.motivo_escopo
    e.consorcio_permitido = analise.consorcio_permitido
    e.evidencia_consorcio = analise.evidencia_consorcio
    e.outras_exigencias = [x.model_dump() for x in analise.outras_exigencias]
    justificativa, risco = montar_parecer(db, e.requisitos, escopo, analise.consorcio_permitido)
    e.justificativa = justificativa or analise.justificativa
    e.risco_principal = " ".join(p for p in (risco, analise.risco_principal) if p) or None
    if analise.derivado_do_objeto:
        e.analise_parcial = True
    crono = dict(e.cronograma or {})
    for k in ("esclarecimento_ate", "impugnacao_ate", "sessao_publica"):
        v = (analise.cronograma or {}).get(k)
        if v and DATA_CRONOGRAMA.match(v.strip()) and not crono.get(k):
            crono[k] = v.strip()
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
