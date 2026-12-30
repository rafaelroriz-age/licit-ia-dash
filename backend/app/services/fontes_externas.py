"""Fontes de licitação além do PNCP: camada anti-corrupção, como em pncp.py.

- Querido Diário (API aberta da Open Knowledge Brasil): avisos de licitação nos
  diários oficiais municipais. Contrato conferido no código-fonte da API
  (okfn-brasil/querido-diario-api, rotas GET /cities e GET /gazettes).
- Páginas web cadastradas pelo usuário (prefeituras, órgãos, portais estaduais):
  leitura do HTML público, respeitando o robots.txt de cada site.

Nada da empresa é enviado: só termos técnicos de busca e IDs de municípios.
"""

import hashlib
import logging
import re
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from html import unescape
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

from ..config import get_settings

log = logging.getLogger(__name__)

QD_URL = "https://api.queridodiario.org.br"
# Robôs devem se identificar; sites que exigem navegador não são contornados.
USER_AGENT = "MatchLicitacoesIA/1.0 (monitor de licitacoes; respeita robots.txt)"
HEADERS = {"User-Agent": USER_AGENT, "Accept": "text/html,application/json,application/pdf;q=0.9,*/*;q=0.5"}
IDS_POR_CONSULTA = 40
MAX_ITENS_PAGINA = 60
MAX_PDF_MB = 25
PAUSA_ENTRE_REQUISICOES_S = 1.0
ESPERAS_REPETICAO_S = (5, 20)

TERMOS_AVISO = (
    '"aviso de licitação"',
    '"aviso de pregão"',
    '"edital de licitação"',
    '"tomada de preços"',
    '"concorrência"',
)
PADRAO_LICITACAO = re.compile(
    r"preg(?:[aã]o|[õo]es)|concorr[eê]ncias?|tomada\s+de\s+pre[çc]os|licita[çc](?:[aã]o|[õo]es)|edita(?:l|is)|"
    r"chamamentos?\s+p[úu]blicos?|"
    r"dispensa\s+eletr[ôo]nica|convite",
    re.I,
)
MODALIDADES = (
    ("Pregão eletrônico", r"preg[aã]o\s+eletr[ôo]nico"),
    ("Pregão presencial", r"preg[aã]o\s+presencial"),
    ("Pregão", r"preg[aã]o"),
    ("Concorrência eletrônica", r"concorr[eê]ncia\s+eletr[ôo]nica"),
    ("Concorrência", r"concorr[eê]ncia"),
    ("Tomada de preços", r"tomada\s+de\s+pre[çc]os"),
    ("Dispensa eletrônica", r"dispensa\s+eletr[ôo]nica"),
    ("Chamamento público", r"chamamento\s+p[úu]blico"),
    ("Convite", r"\bconvite\b"),
)
# Sinais de um processo concreto (e não de menu ou migalha de navegação).
SINAL_PROCESSO = re.compile(r"\b\d{1,6}\s*/\s*20\d{2}\b|\bobjeto\b|\bprocesso\b", re.I)
GATILHOS_DATA = re.compile(
    r"abertura|sess[ãa]o\s+p[úu]blica|recebimento\s+das\s+propostas|entrega\s+d[oa]s?\s+(envelopes|propostas)|"
    r"realizar-se-[áa]|ser[áa]\s+realizad[oa]|data\s+da\s+disputa|in[íi]cio\s+da\s+disputa",
    re.I,
)
DATA_HORA = re.compile(
    r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})(?:[^\d]{0,25}?(\d{1,2})\s*[h:]\s*(\d{2})?)?",
)


class FonteError(RuntimeError):
    """Fonte indisponível. ``itens`` guarda o que foi lido antes da falha."""

    def __init__(self, msg: str, itens: "list[Oportunidade] | None" = None) -> None:
        super().__init__(msg)
        self.itens = itens or []


@dataclass
class Oportunidade:
    chave: str
    fonte: str  # diario | web
    titulo: str
    objeto: str
    link: str
    uf: str | None = None
    municipio: str | None = None
    orgao_nome: str | None = None
    modalidade: str | None = None
    data_publicacao: datetime | None = None
    data_sessao: datetime | None = None

    @property
    def link_pdf(self) -> bool:
        return eh_link_pdf(self.link)


def eh_link_pdf(url: str | None) -> bool:
    return bool(url) and urlparse(url).path.lower().endswith(".pdf")


def limpar_texto(texto: str) -> str:
    return re.sub(r"\s+", " ", unescape(texto or "")).strip()


def detectar_modalidade(texto: str) -> str | None:
    for nome, padrao in MODALIDADES:
        if re.search(padrao, texto, re.I):
            return nome
    return None


def extrair_data_sessao(texto: str) -> datetime | None:
    """Data/hora da sessão ou da entrega das propostas, só quando escrita junto do gatilho."""
    for gatilho in GATILHOS_DATA.finditer(texto or ""):
        trecho = texto[gatilho.end() : gatilho.end() + 160]
        m = DATA_HORA.search(trecho)
        if not m:
            continue
        dia, mes, ano, hora, minuto = m.groups()
        try:
            return datetime(int(ano), int(mes), int(dia), int(hora or 0), int(minuto or 0))
        except ValueError:
            continue
    return None


def _chave(*partes: str) -> str:
    return hashlib.sha1("|".join(limpar_texto(p).lower() for p in partes).encode()).hexdigest()[:20]


def _get_com_repeticao(url: str, params: Any = None, timeout: float | None = None) -> httpx.Response:
    """Para a API pública do Querido Diário, que devolve 503 quando reinicia."""
    for espera in ESPERAS_REPETICAO_S:
        try:
            return _get(url, params, timeout)
        except FonteError as exc:
            log.warning("%s; nova tentativa em %ss", exc, espera)
            time.sleep(espera)
    return _get(url, params, timeout)


def _get(url: str, params: Any = None, timeout: float | None = None) -> httpx.Response:
    try:
        r = httpx.get(
            url,
            params=params,
            headers=HEADERS,
            timeout=timeout or get_settings().pncp_timeout_s,
            follow_redirects=True,
        )
    except httpx.HTTPError as exc:
        raise FonteError(f"{urlparse(url).netloc}: {exc.__class__.__name__}") from exc
    if r.status_code >= 400:
        raise FonteError(f"{urlparse(url).netloc}: HTTP {r.status_code}")
    return r


# ----------------------------------------------------------------------------- robots.txt

_robots: dict[str, tuple[float, RobotFileParser | None]] = {}


def permitido_por_robots(url: str) -> bool:
    """RFC 9309: robots 4xx libera; 5xx ou falha de rede bloqueia por precaução."""
    p = urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    cache = _robots.get(base)
    if cache is None or time.time() - cache[0] > 6 * 3600:
        parser: RobotFileParser | None = RobotFileParser()
        try:
            r = httpx.get(f"{base}/robots.txt", headers=HEADERS, timeout=15, follow_redirects=True)
            if r.status_code >= 500:
                parser = None
            elif r.status_code >= 400:
                parser.parse([])
            else:
                parser.parse(r.text.splitlines())
        except httpx.HTTPError:
            parser = None
        _robots[base] = cache = (time.time(), parser)
    parser = cache[1]
    return parser is not None and parser.can_fetch(USER_AGENT, url)


# ----------------------------------------------------------------------------- Querido Diário

_cidades: tuple[float, list[dict[str, Any]]] | None = None


def cidades_qd() -> list[dict[str, Any]]:
    global _cidades
    if _cidades is None or time.time() - _cidades[0] > 24 * 3600:
        try:
            dados = _get_com_repeticao(f"{QD_URL}/cities", timeout=40).json()
        except ValueError as exc:
            raise FonteError("Querido Diário: resposta inválida") from exc
        _cidades = (time.time(), list(dados.get("cities") or []))
    return _cidades[1]


def territorios_qd(ufs: list[str] | None) -> list[dict[str, Any]]:
    alvo = {u.upper() for u in ufs or []}
    cidades = [c for c in cidades_qd() if not alvo or str(c.get("state_code", "")).upper() in alvo]
    # A lista traz todos os municípios do país; só os que têm data de cobertura possuem diários na base.
    return [c for c in cidades if c.get("availability_date")] or cidades


def montar_consulta_qd(termos: list[str]) -> str:
    """Sintaxe simple_query_string do OpenSearch: + é E, | é OU, aspas são frase."""
    tecnicos = " | ".join(f'"{t.replace(chr(34), "")}"' for t in termos if t.strip())
    return f"({' | '.join(TERMOS_AVISO)}) + ({tecnicos})"


def buscar_diarios(
    termos: list[str], ufs: list[str] | None, dias: int = 20, por_consulta: int = 50
) -> list[Oportunidade]:
    if not termos:
        return []
    territorios = territorios_qd(ufs)
    if ufs and not territorios:
        return []
    ids = [str(c["territory_id"]) for c in territorios]
    lotes = [ids[i : i + IDS_POR_CONSULTA] for i in range(0, len(ids), IDS_POR_CONSULTA)] or [[]]
    desde = (date.today() - timedelta(days=dias)).isoformat()
    saida: dict[str, Oportunidade] = {}
    falhas: list[str] = []
    for i, lote in enumerate(lotes):
        if i:
            time.sleep(PAUSA_ENTRE_REQUISICOES_S)
        params: list[tuple[str, Any]] = [
            ("querystring", montar_consulta_qd(termos)),
            ("published_since", desde),
            ("excerpt_size", 900),
            ("number_of_excerpts", 3),
            ("size", por_consulta),
            ("sort_by", "descending_date"),
        ] + [("territory_ids", t) for t in lote]
        try:
            dados = _get_com_repeticao(f"{QD_URL}/gazettes", params=params, timeout=60).json()
        except (FonteError, ValueError) as exc:
            falhas.append(str(exc))
            if not saida:
                break  # API fora do ar: não insiste nos demais lotes
            continue
        for o in parse_gazettes(dados):
            saida.setdefault(o.chave, o)
    if falhas:
        raise FonteError(f"{falhas[0]} ({len(falhas)} de {len(lotes)} consultas falharam)", list(saida.values()))
    return list(saida.values())


def parse_gazettes(dados: dict[str, Any]) -> list[Oportunidade]:
    saida = []
    for g in dados.get("gazettes") or []:
        cidade, uf = g.get("territory_name"), (g.get("state_code") or "").upper() or None
        try:
            publicado = datetime.fromisoformat(str(g.get("date")))
        except ValueError:
            publicado = None
        for trecho in g.get("excerpts") or []:
            texto = limpar_texto(trecho)
            if len(texto) < 40 or not PADRAO_LICITACAO.search(texto):
                continue
            modalidade = detectar_modalidade(texto)
            saida.append(
                Oportunidade(
                    chave=f"qd:{g.get('territory_id')}:{g.get('date')}:{_chave(texto)}",
                    fonte="diario",
                    titulo=f"{modalidade or 'Aviso de licitação'} — diário oficial de {cidade}/{uf}",
                    objeto=texto[:4000],
                    link=g.get("url") or g.get("txt_url") or QD_URL,
                    uf=uf,
                    municipio=cidade,
                    modalidade=modalidade,
                    data_publicacao=publicado,
                    data_sessao=extrair_data_sessao(texto),
                )
            )
    return saida


# ----------------------------------------------------------------------------- páginas web

BLOCOS = {"tr", "li", "article", "p", "div", "section", "dd", "h1", "h2", "h3", "h4", "h5", "h6"}
IGNORAR = {"script", "style", "noscript", "head", "nav", "footer"}


class _LeitorPagina(HTMLParser):
    """Agrupa texto e links por bloco; o bloco mais interno vence na deduplicação."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.pilha: list[dict[str, Any]] = [{"texto": [], "links": []}]
        self.ignorando = 0
        self.link_atual: dict[str, Any] | None = None
        self.blocos: list[tuple[str, list[tuple[str, str]]]] = []

    def handle_starttag(self, tag, attrs):
        if tag in IGNORAR:
            self.ignorando += 1
        elif tag in BLOCOS:
            self.pilha.append({"texto": [], "links": []})
        elif tag == "a":
            href = dict(attrs).get("href")
            if href and not href.startswith(("#", "javascript:", "mailto:")):
                self.link_atual = {"href": href, "texto": []}

    def handle_endtag(self, tag):
        if tag in IGNORAR:
            self.ignorando = max(0, self.ignorando - 1)
        elif tag == "a" and self.link_atual is not None:
            for bloco in self.pilha:
                bloco["links"].append((self.link_atual["href"], limpar_texto(" ".join(self.link_atual["texto"]))))
            self.link_atual = None
        elif tag in BLOCOS and len(self.pilha) > 1:
            bloco = self.pilha.pop()
            texto = limpar_texto(" ".join(bloco["texto"]))
            self.pilha[-1]["texto"].append(texto)
            if bloco["links"]:
                self.blocos.append((texto, bloco["links"]))

    def handle_data(self, data):
        if self.ignorando:
            return
        self.pilha[-1]["texto"].append(data)
        if self.link_atual is not None:
            self.link_atual["texto"].append(data)


def parse_pagina(html: str, url_base: str, nome: str, uf: str | None) -> list[Oportunidade]:
    leitor = _LeitorPagina()
    leitor.feed(html)
    leitor.close()
    vistos: set[str] = set()
    saida: list[Oportunidade] = []
    for texto, links in leitor.blocos:
        if len(texto) < 40 or len(texto) > 3000 or not PADRAO_LICITACAO.search(texto):
            continue
        absolutos = [(urljoin(url_base, h), t) for h, t in links]
        absolutos = [(h, t) for h, t in absolutos if urlparse(h).scheme in ("http", "https")]
        if not absolutos:
            continue
        if not SINAL_PROCESSO.search(texto) and not any(eh_link_pdf(h) for h, _ in absolutos):
            continue
        link = next((h for h, _ in absolutos if eh_link_pdf(h)), absolutos[0][0])
        if link in vistos:
            continue
        vistos.add(link)
        modalidade = detectar_modalidade(texto)
        saida.append(
            Oportunidade(
                chave=f"web:{_chave(link)}",
                fonte="web",
                titulo=f"{modalidade or 'Licitação'} — {nome}"[:300],
                objeto=texto[:4000],
                link=link,
                uf=(uf or "").upper()[:2] or None,
                orgao_nome=nome[:300],
                modalidade=modalidade,
                data_sessao=extrair_data_sessao(texto),
            )
        )
        if len(saida) >= MAX_ITENS_PAGINA:
            break
    return saida


def buscar_pagina(fonte: dict[str, Any]) -> list[Oportunidade]:
    url = str(fonte.get("url") or "").strip()
    if urlparse(url).scheme not in ("http", "https"):
        raise FonteError(f"URL inválida: {url}")
    if not permitido_por_robots(url):
        raise FonteError(f"{urlparse(url).netloc}: o robots.txt do site não permite leitura automática desta página")
    r = _get(url, timeout=40)
    if "html" not in r.headers.get("content-type", "html"):
        raise FonteError(f"{urlparse(url).netloc}: a página não é HTML")
    return parse_pagina(r.text, str(r.url), str(fonte.get("nome") or urlparse(url).netloc), fonte.get("uf"))


def baixar_pdf(url: str) -> tuple[bytes, str]:
    """PDF do edital vindo de página cadastrada; respeita robots.txt e limite de tamanho."""
    if not permitido_por_robots(url):
        raise FonteError("o robots.txt do site não permite baixar o documento")
    r = _get(url, timeout=90)
    dados = r.content
    if len(dados) > MAX_PDF_MB * 1024 * 1024:
        raise FonteError("documento grande demais")
    if not dados.startswith(b"%PDF"):
        raise FonteError("o link não entregou um PDF")
    return dados, urlparse(str(r.url)).path.rsplit("/", 1)[-1] or "edital.pdf"
