"""Camada anti-corrupção do PNCP: só este módulo conhece o formato externo."""

import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import httpx

from ..config import get_settings

log = logging.getLogger(__name__)

SEARCH_URL = "https://pncp.gov.br/api/search/"
CONSULTA_URL = "https://pncp.gov.br/api/consulta/v1"
PNCP_API_URL = "https://pncp.gov.br/pncp-api/v1"
# O PNCP derruba conexões de clientes sem user-agent de navegador.
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36",
    "Accept": "application/json, */*",
}


class PncpError(RuntimeError):
    pass


@dataclass
class EditalPncp:
    numero_controle_pncp: str
    orgao_cnpj: str
    ano: int
    sequencial: int
    orgao_nome: str | None = None
    unidade_nome: str | None = None
    uf: str | None = None
    municipio: str | None = None
    modalidade: str | None = None
    titulo: str | None = None
    objeto: str | None = None
    informacao_complementar: str | None = None
    valor_estimado: float | None = None
    data_publicacao: datetime | None = None
    data_abertura_proposta: datetime | None = None
    data_encerramento_proposta: datetime | None = None
    link_sistema_origem: str | None = None
    extras: dict[str, Any] = field(default_factory=dict)

    @property
    def link_pncp(self) -> str:
        return f"https://pncp.gov.br/app/editais/{self.orgao_cnpj}/{self.ano}/{self.sequencial}"


def parse_data(valor: Any) -> datetime | None:
    if not valor or not isinstance(valor, str):
        return None
    v = valor.strip().replace("Z", "")
    v = re.sub(r"\.\d+", "", v)
    v = re.sub(r"[+-]\d{2}:\d{2}$", "", v)
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(v, fmt)
        except ValueError:
            continue
    return None


def _get(url: str, params: dict[str, Any] | None = None, tentativas: int = 4) -> httpx.Response:
    s = get_settings()
    ultimo: Exception | None = None
    for i in range(tentativas):
        try:
            r = httpx.get(url, params=params, headers=HEADERS, timeout=s.pncp_timeout_s, follow_redirects=True)
            if r.status_code in (429, 500, 502, 503, 504):
                raise PncpError(f"PNCP HTTP {r.status_code}")
            return r
        except (httpx.HTTPError, PncpError) as exc:
            ultimo = exc
            espera = 2 + i * 4
            log.warning("PNCP falhou (%s) em %s; nova tentativa em %ss", exc, url, espera)
            if i + 1 < tentativas:
                time.sleep(espera)
    raise PncpError(f"PNCP indisponível: {ultimo}")


def mapear_item_busca(item: dict[str, Any]) -> EditalPncp | None:
    try:
        cnpj = str(item["orgao_cnpj"])
        ano = int(item["ano"])
        seq = int(item["numero_sequencial"])
    except (KeyError, TypeError, ValueError):
        return None
    return EditalPncp(
        numero_controle_pncp=item.get("numero_controle_pncp") or f"{cnpj}-{ano}-{seq}",
        orgao_cnpj=cnpj,
        ano=ano,
        sequencial=seq,
        orgao_nome=item.get("orgao_nome"),
        unidade_nome=item.get("unidade_nome"),
        uf=item.get("uf"),
        municipio=item.get("municipio_nome"),
        modalidade=item.get("modalidade_licitacao_nome"),
        titulo=item.get("title"),
        objeto=item.get("description"),
        valor_estimado=item.get("valor_global"),
        data_publicacao=parse_data(item.get("data_publicacao_pncp")),
        data_abertura_proposta=parse_data(item.get("data_inicio_vigencia")),
        data_encerramento_proposta=parse_data(item.get("data_fim_vigencia")),
        link_sistema_origem=item.get("link_sistema_origem"),
    )


def buscar_editais(
    termo: str, ufs: list[str] | None = None, pagina: int = 1, tamanho: int = 50
) -> tuple[int, list[EditalPncp]]:
    """Busca editais com recebimento de propostas aberto (mesma busca do portal pncp.gov.br/app/editais)."""
    params: dict[str, Any] = {
        "q": termo,
        "tipos_documento": "edital",
        "ordenacao": "-data",
        "pagina": pagina,
        "tam_pagina": tamanho,
        "status": "recebendo_proposta",
    }
    if ufs:
        params["ufs"] = "|".join(u.upper() for u in ufs)
    r = _get(SEARCH_URL, params)
    if r.status_code != 200:
        raise PncpError(f"Busca PNCP HTTP {r.status_code}")
    try:
        dados = r.json()
        if not isinstance(dados, dict) or not isinstance(dados.get("items"), list):
            raise ValueError("estrutura inesperada")
        total = int(dados.get("total") or 0)
        itens = [e for e in (mapear_item_busca(i) for i in dados["items"] if isinstance(i, dict)) if e]
    except (ValueError, TypeError) as exc:
        raise PncpError("Resposta inválida da busca PNCP") from exc
    if ufs:
        alvo = {u.upper() for u in ufs}
        itens = [e for e in itens if (e.uf or "").upper() in alvo]
    return total, itens


def mapear_detalhe(d: dict[str, Any]) -> EditalPncp:
    orgao = d.get("orgaoEntidade") or {}
    unidade = d.get("unidadeOrgao") or {}
    cnpj = str(orgao.get("cnpj") or "")
    ano = int(d.get("anoCompra") or 0)
    seq = int(d.get("sequencialCompra") or 0)
    return EditalPncp(
        numero_controle_pncp=d.get("numeroControlePNCP") or f"{cnpj}-{ano}-{seq}",
        orgao_cnpj=cnpj,
        ano=ano,
        sequencial=seq,
        orgao_nome=orgao.get("razaoSocial"),
        unidade_nome=unidade.get("nomeUnidade"),
        uf=unidade.get("ufSigla"),
        municipio=unidade.get("municipioNome"),
        modalidade=d.get("modalidadeNome"),
        titulo=f"{d.get('tipoInstrumentoConvocatorioNome') or 'Edital'} nº {d.get('numeroCompra') or seq}/{ano}",
        objeto=d.get("objetoCompra"),
        informacao_complementar=d.get("informacaoComplementar"),
        valor_estimado=d.get("valorTotalEstimado"),
        data_publicacao=parse_data(d.get("dataPublicacaoPncp")),
        data_abertura_proposta=parse_data(d.get("dataAberturaProposta")),
        data_encerramento_proposta=parse_data(d.get("dataEncerramentoProposta")),
        link_sistema_origem=d.get("linkSistemaOrigem"),
        extras={"situacao": d.get("situacaoCompraNome"), "srp": d.get("srp")},
    )


def detalhe_compra(cnpj: str, ano: int, seq: int) -> EditalPncp:
    r = _get(f"{CONSULTA_URL}/orgaos/{cnpj}/compras/{ano}/{seq}")
    if r.status_code != 200:
        raise PncpError(f"Compra não encontrada no PNCP (HTTP {r.status_code})")
    return mapear_detalhe(r.json())


def listar_arquivos(cnpj: str, ano: int, seq: int) -> list[dict[str, Any]]:
    r = _get(f"{PNCP_API_URL}/orgaos/{cnpj}/compras/{ano}/{seq}/arquivos")
    if r.status_code != 200:
        return []
    arquivos = [a for a in r.json() if a.get("statusAtivo", True)]

    def prioridade(a: dict[str, Any]) -> tuple[int, int]:
        tipo = (a.get("tipoDocumentoNome") or "").lower()
        titulo = (a.get("titulo") or "").lower()
        if "termo de refer" in tipo or "termo" in titulo and "refer" in titulo:
            p = 1
        elif "edital" in tipo or "edital" in titulo:
            p = 0
        elif "projeto" in tipo or "estudo" in tipo:
            p = 3
        elif "aviso" in titulo:
            p = 4
        else:
            p = 2
        return (p, int(a.get("sequencialDocumento") or 0))

    return sorted(arquivos, key=prioridade)


def baixar_arquivo(url: str, max_bytes: int = 40 * 1024 * 1024) -> bytes:
    r = _get(url, tentativas=3)
    if r.status_code != 200:
        raise PncpError(f"Download falhou (HTTP {r.status_code})")
    if len(r.content) > max_bytes:
        raise PncpError("Arquivo grande demais")
    return r.content


_RE_CONTROLE = re.compile(r"(\d{14})-\d-(\d{1,6})/(\d{4})")
_RE_LINK = re.compile(r"(\d{14})/(\d{4})/(\d{1,6})")


def parse_referencia(texto: str) -> tuple[str, int, int]:
    """Aceita nº de controle PNCP (CNPJ-1-SEQ/ANO) ou link pncp.gov.br/app/editais/CNPJ/ANO/SEQ."""
    t = texto.strip()
    m = _RE_CONTROLE.search(t)
    if m:
        return m.group(1), int(m.group(3)), int(m.group(2))
    m = _RE_LINK.search(t)
    if m:
        return m.group(1), int(m.group(2)), int(m.group(3))
    raise ValueError("Informe o link do edital no PNCP ou o número de controle (ex.: 00000000000000-1-000123/2026)")
