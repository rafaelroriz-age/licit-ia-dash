"""Pré-filtro de escopo (sem IA): direciona a análise para editais compatíveis com o acervo.

Combina três sinais extraídos dos atestados:
1. taxonomia de serviços/obras presentes no acervo (edificações, instalações, estrutura...);
2. frases técnicas (palavras-chave multi-palavra) do acervo;
3. vocabulário técnico compartilhado.
Além disso bloqueia objetos tipicamente fora de escopo (credenciamentos, fornecimento de
bens/materiais, locação, mão de obra terceirizada, eventos etc.) antes de gastar IA.
"""

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable

STOPWORDS = set(
    """
    a o e de da do das dos em no na nos nas um uma uns umas para por com sem sob sobre ao aos as os
    que se ou ate entre conforme pela pelo pelas pelos sua seu suas seus este esta estes estas esse essa
    isso aquele aquela ser sao foi forem tem ter mais menos muito cada todo toda todos todas qualquer
    nao sim como onde quando qual quais the and of
    """.split()
)

# Palavras genéricas de editais que não diferenciam o tipo de serviço.
STOPWORDS_DOMINIO = set(
    """
    contratacao contratar contratada contratante empresa empresas especializada especializado especializadas
    servico servicos prestacao prestar objeto presente licitacao edital pregao eletronico eletronica
    concorrencia dispensa inexigibilidade processo registro precos preco futura futuras eventual eventuais
    municipio municipal prefeitura estado estadual secretaria secretarias federal orgao orgaos fundo
    atender atendimento necessidade necessidades demanda demandas conforme anexo anexos termo referencia
    item itens lote lotes unidade unidades quantidade quantidades valor estimado global total
    execucao executar realizar realizacao visando vista fins finalidade destinado destinada destinados
    acordo condicoes especificacoes especificacao tecnica tecnicas tecnico tecnicos ano anos meses mes dias
    material materiais mao obra inclusive incluindo diversos diversas geral gerais forma regime empreitada
    menor maior desconto percentual lei nº numero sede cidade bairro rua avenida centro
    """.split()
)

# Taxonomia de escopo: termos (sem acento) que caracterizam cada área técnica do acervo.
TAXONOMIA: dict[str, list[str]] = {
    "edificacoes": [
        "edificacao",
        "edificacoes",
        "edificio",
        "edificios",
        "predio",
        "predios",
        "predial",
        "prediais",
        "imovel",
        "imoveis",
        "alvenaria",
        "cobertura",
        "coberturas",
        "telhado",
        "telhados",
        "telhamento",
        "forro",
        "forros",
        "piso",
        "pisos",
        "revestimento",
        "revestimentos",
        "pintura predial",
        "pintura externa",
        "pintura interna",
        "pintura de edificacao",
        "esquadria",
        "esquadrias",
        "drywall",
        "gesso",
        "porcelanato",
        "escola",
        "escolas",
        "creche",
        "creches",
        "hospital",
        "hospitais",
        "unidade basica de saude",
        "unidade de saude",
        "unidade local",
        "unidade administrativa",
        "unidade escolar",
        "unidade prisional",
        "ubs",
        "forum",
        "tribunal",
        "proprio publico",
        "proprios publicos",
        "predios publicos",
        "edificacoes publicas",
        "agencia bancaria",
        "agencias bancarias",
        "ginasio",
        "camara municipal",
        "centro administrativo",
        "centro de saude",
        "posto de saude",
        "clinica",
        "laboratorio",
        "biblioteca",
        "colegio",
        "universidade",
        "instituto",
        "fundacao",
        "delegacia",
        "batalhao",
        "quartel",
        "mercado",
        "galpao",
        "armazem",
        "residencia",
        "apartamento",
        "pavilhao",
        "laje",
        "lajes",
        "varanda",
        "sacada",
    ],
    "instalacoes_eletricas": [
        "instalacao eletrica",
        "instalacoes eletricas",
        "instalacoes prediais",
        "spda",
        "para-raios",
        "para raios",
        "cabeamento estruturado",
        "rede de dados",
        "telefonia",
        "instalacoes telefonicas",
        "tubulacao telefonica",
        "luminaria",
        "luminarias",
        "baixa tensao",
        "quadro de distribuicao",
    ],
    "hidrossanitaria": [
        "hidrossanitaria",
        "hidrossanitarias",
        "hidraulica",
        "hidraulicas",
        "hidraulico",
        "rede de agua",
        "redes de agua",
        "agua potavel",
        "tubulacao",
        "tubulacoes",
        "sanitaria",
        "sanitarias",
        "esgoto",
        "esgotos",
        "caixa d agua",
    ],
    "climatizacao": ["ar condicionado", "ar-condicionado", "climatizacao", "ventilacao"],
    "combate_incendio": [
        "combate a incendio",
        "prevencao de incendio",
        "deteccao de incendio",
        "seguranca contra incendio",
        "sprinkler",
        "hidrante",
        "hidrantes",
        "extintor",
        "extintores",
        "alarme de incendio",
    ],
    "impermeabilizacao": [
        "impermeabilizacao",
        "impermeabilizacoes",
        "impermeabilizante",
        "manta asfaltica",
    ],
    "estrutura_metalica": [
        "estrutura metalica",
        "estruturas metalicas",
        "serralheria",
        "metalica",
        "metalicas",
        "metalico",
        "metalicos",
    ],
    "estrutura_concreto": [
        "estrutura de concreto",
        "estruturas de concreto",
        "concreto armado",
        "recuperacao estrutural",
        "reforco estrutural",
    ],
    "geotecnia": [
        "geotecnia",
        "estudo de solo",
        "fundacao",
        "fundacoes",
        "laudo tecnico",
        "analise estrutural",
        "laudo geotecnico",
        "patologia",
        "patologias",
        "inspecao estrutural",
    ],
}

# Termos amplos demais para serem usados sozinhos como consulta no PNCP.
TERMOS_GENERICOS_BUSCA = {
    "adaptacao",
    "adaptacoes",
    "ampliacao",
    "ampliacoes",
    "edificacao",
    "edificacoes",
    "predio",
    "predios",
    "imovel",
    "imoveis",
    "acessibilidade",
    "reforma",
    "reformas",
    "construcao",
    "obra",
    "obras",
    "manutencao",
    "instalacao",
    "instalacoes",
    "engenharia",
    "civil",
    "projeto",
    "projetos",
    "servicos",
    "execucao",
    "fornecimento",
    "aquisicao",
    "recuperacao",
    "adequacao",
    "escola",
    "hospital",
    "predial",
    "empresa",
    "comercial",
}
# Contexto de local não comprova uma especialidade técnica por si só.
CONTEXTO_GENERICO = TERMOS_GENERICOS_BUSCA | {
    "escolas",
    "hospitais",
    "creche",
    "creches",
    "universidade",
    "instituto",
    "fundacao",
    "laboratorio",
    "clinica",
    "mercado",
    "forum",
    "tribunal",
    "ubs",
    "delegacia",
    "quartel",
    "residencia",
    "apartamento",
    "laje",
    "pavilhao",
    "galpao",
    "unidade",
    "publico",
    "publica",
    "municipal",
    "banco",
    "edificio",
    "edificios",
    "licenca",
    "licencas",
    "assinatura",
    "renovacao",
}


# Padrões de objetos claramente fora de escopo de obras/serviços de edificação.
FORA_ESCOPO_PADROES: list[tuple[str, str]] = [
    (r"\bcredenciamento\b", "credenciamento"),
    (r"\bcadastramento de (pessoas|empresas|fornecedores|interessados)\b", "cadastramento"),
    (r"\bterceiriza", "terceirização"),
    (r"\b(disponibilizacao|locacao|cessao) de mao de obra\b", "mão de obra terceirizada"),
    (r"\bmao de obra terceirizada\b", "mão de obra terceirizada"),
    (r"\bservicos? de limpeza\b|\blimpeza profunda\b|\bhigienizacao\b", "limpeza"),
    (r"\bvigilancia\b|\bportaria\b|\brecepcao\b", "vigilância/portaria"),
    (r"\balimentacao\b|\bgeneros alimenticios\b|\bmerenda escolar\b", "alimentação"),
    (
        r"\bprotecao individual\b|\bgandola\b|\bfardamento\b|\buniformes?\b|\bcombate a incendio florestal\b",
        "equipamentos/uniformes",
    ),
    (r"\bapoio administrativo\b|\bbrigadista\b", "apoio administrativo"),
    (
        r"\bparceiro privado\b|\bexploracao comercial\b|\bcessao de uso\b|\boutorga\b",
        "concessão/exploração comercial",
    ),
    (
        r"\bassento\b|\bcadeiras?\b|\bpoltrona\b|\bbanco giratorio\b|\bestantes?\b|\bporta-pallets\b",
        "mobiliário",
    ),
    (r"\bcaminhonete\b|\bpick-up\b|\bcaminhao\b|\bonibus\b|\btrator\b|\bimplementos?\b", "veículos"),
    (r"\bmedicamentos?\b|\bfarmac", "medicamentos"),
    (r"\bmobiliario\b|\bmoveis\b|\beletrodomesticos\b", "mobiliário"),
    (r"\bsoftware\b|\blicencas?\b|\bequipamentos? de informatica\b|\btecnologia da informacao\b", "TI"),
    (r"\bpneus?\b|\bcamaras? de ar\b|\bcombustivel\b|\bveiculos?\b|\bfrota\b", "veículos"),
    (r"\beventos?\b|\btendas?\b|\bsonorizacao\b|\bpalcos?\b|\bbrinquedos?\b", "eventos"),
    (
        r"\blocacao de\b.{0,30}\b(veiculos?|caminhonetes?|carros?|equipamentos?|estruturas?|maquinas?|imoveis?)\b|"
        r"\baluguel de\b",
        "locação",
    ),
    (r"\bhospedagem\b|\bhotel\b|\bpousada\b|\bpassagens?\b", "hospedagem"),
    (r"\btransporte escolar\b", "transporte escolar"),
    (r"\bepi\b|\bequipamentos? de protecao individual\b", "EPI"),
    (
        r"\bassistencia (medica|a saude|hospitalar)\b|\bservicos? medicos?\b|\bexames?\b|\bproteses?\b|\bprotese\b",
        "saúde",
    ),
    (r"\btraducao\b|\binterpretacao\b|\blibras\b", "tradução"),
]

_SUPPLY_RE = re.compile(r"\b(aquisicao|aquisicoes|fornecimento|fornecimentos|compra|compras|registro de precos)\b")
_PRODUCT_RE = re.compile(
    r"\b(aparelhos?|equipamentos?|materia(?:l|is)|mobiliario|moveis|eletrodomesticos|produtos|generos|"
    r"medicamentos|pneus|insumos|epi|licencas|software|veiculos?|caminhonetes?|caminhoes?|pick-up|"
    r"embarcacoes?|motores?|barcos?|aeronaves?|utensilios|ferramentas|instrumentos|bens|pecas|"
    r"modulos|estantes?|conjuntos?|materia(?:l|is) de construcao|materia(?:l|is) eletricos?|"
    r"materia(?:l|is) hidraulicos?)\b"
)
_STRONG_WORK_RE = re.compile(
    r"\b(reforma|reformar|reforma de|ampliacao|ampliar|construcao de|execucao de obra|obras? de "
    r"(engenharia|edificacao|reforma|construcao|adequacao|ampliacao)|servicos? de construcao civil|"
    r"servicos? de engenharia|manutencao predial|adequacao de|recuperacao estrutural|"
    r"impermeabilizacao|instalacoes prediais)\b"
)


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    return t.lower()


def normalizar_frase(texto: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", normalizar(texto)).strip()


def radical(token: str) -> str:
    # Radical grosseiro (6 primeiros caracteres) funciona bem para PT em textos técnicos curtos.
    return token[:6] if len(token) > 6 else token


def tokens(texto: str) -> list[str]:
    saida = []
    for tok in re.findall(r"[a-z0-9]+", normalizar(texto)):
        if len(tok) < 3 or tok.isdigit() or tok in STOPWORDS or tok in STOPWORDS_DOMINIO:
            continue
        saida.append(radical(tok))
    return saida


def _contem_expressao(texto_norm: str, expressao: str) -> bool:
    alvo = f" {texto_norm} "
    return f" {expressao} " in alvo


def corpus_atestado(a: dict) -> str:
    partes = [a.get("objeto") or "", a.get("titulo") or ""]
    for at in a.get("atividades") or []:
        if isinstance(at, dict):
            partes.append(str(at.get("descricao") or ""))
        else:
            partes.append(str(at))
    # palavras-chave e tags com peso dobrado
    for kw in (a.get("palavras_chave") or []) + (a.get("tags") or []):
        partes += [str(kw), str(kw)]
    return " ".join(partes)


def contem_excluida(texto: str, excluidas: Iterable[str]) -> str | None:
    t = normalizar_frase(texto)
    for ex in excluidas:
        e = normalizar_frase(ex)
        if e and e in t:
            return ex
    return None


def motivo_bloqueio(texto: str) -> str | None:
    """Detecta objetos tipicamente fora do escopo de obras/serviços técnicos do acervo."""
    t = normalizar_frase(texto)
    if not t:
        return None
    for padrao, motivo in FORA_ESCOPO_PADROES:
        if re.search(padrao, t):
            return motivo
    if _SUPPLY_RE.search(t) and _PRODUCT_RE.search(t) and not _STRONG_WORK_RE.search(t):
        return "fornecimento/aquisição de bens"
    return None


def campos_tecnicos(a: dict) -> list[str]:
    atividades = [
        str(at.get("descricao") or "") if isinstance(at, dict) else str(at) for at in a.get("atividades") or []
    ]
    return [
        str(a.get("objeto") or ""),
        *atividades,
        *map(str, a.get("palavras_chave") or []),
        *map(str, a.get("tags") or []),
    ]


def _especificos(texto: str) -> set[str]:
    return {
        radical(p)
        for p in normalizar_frase(texto).split()
        if len(p) >= 3 and not p.isdigit() and p not in STOPWORDS | STOPWORDS_DOMINIO | CONTEXTO_GENERICO
    }


def _termo_util(frase: str) -> bool:
    palavras = frase.split()
    if not palavras or len(palavras) > 6:
        return False
    if len(palavras) == 1:
        return bool(_especificos(frase)) and len(frase) >= 4
    # Objeto técnico composto (ex.: reforma predial), ou atividade específica.
    return bool(_especificos(frase)) or (
        bool(_STRONG_WORK_RE.search(frase)) and any(p in CONTEXTO_GENERICO for p in palavras[1:])
    )


def _frases_campo(texto: str) -> set[str]:
    """Frases curtas do próprio acervo, sem enviar o texto integral do atestado ao PNCP."""
    palavras = normalizar_frase(texto).split()
    frases = set()
    for i, p in enumerate(palavras):
        if p in STOPWORDS | STOPWORDS_DOMINIO or len(p) < 3 or p.isdigit():
            continue
        for tamanho in (2, 3, 4):
            trecho = palavras[i : i + tamanho]
            if (
                len(trecho) != tamanho
                or trecho[-1] in STOPWORDS | STOPWORDS_DOMINIO
                or any(p.isdigit() or p in {"e", "ou", "com", "para", "sem", "incluindo"} for p in trecho)
            ):
                continue
            frase = " ".join(trecho)
            if _termo_util(frase):
                frases.add(frase)
    return frases


class PreFiltro:
    """Perfil consolidado e estável, independente do lote retornado pelo PNCP."""

    def __init__(self, atestados: list[dict], textos_editais: list[str] | None = None):
        self.vocab_acervo: set[str] = set()
        self.frases: set[str] = set()
        self.categorias_ativas: set[str] = set()
        self.termos_diretos: set[str] = set()
        self.contagem: Counter[str] = Counter()
        for a in atestados:
            campos = campos_tecnicos(a)
            texto = normalizar_frase(" ".join(campos))
            self.vocab_acervo.update(_especificos(texto))
            locais: dict[str, int] = {}
            for kw in (a.get("palavras_chave") or []) + (a.get("tags") or []):
                frase = normalizar_frase(str(kw))
                if _termo_util(frase):
                    self.termos_diretos.add(frase)
                    locais[frase] = 12 if len(frase.split()) > 1 else 8
            for categoria, termos in TAXONOMIA.items():
                for termo in termos:
                    termo = normalizar_frase(termo)
                    if (_termo_util(termo) or _STRONG_WORK_RE.search(texto)) and _contem_expressao(texto, termo):
                        self.categorias_ativas.add(categoria)
                    if _termo_util(termo) and _contem_expressao(texto, termo):
                        locais[termo] = max(locais.get(termo, 0), 7 if " " in termo else 5)
            for campo in campos[: 1 + len(a.get("atividades") or [])]:
                if _termo_util(normalizar_frase(campo)) and len(normalizar_frase(campo).split()) <= 3:
                    frase = normalizar_frase(campo)
                    locais[frase] = max(locais.get(frase, 0), 9)
                    if " " not in frase:
                        self.termos_diretos.add(frase)
                for frase in _frases_campo(campo):
                    locais[frase] = max(locais.get(frase, 0), 4 + min(len(_especificos(frase)), 3))
            for frase, peso in locais.items():
                self.contagem[frase] += peso
                if " " in frase:
                    self.frases.add(frase)

    def categorias(self, texto: str) -> set[str]:
        t = normalizar_frase(texto)
        return {
            categoria
            for categoria in self.categorias_ativas
            if any(
                (_termo_util(normalizar_frase(termo)) or _STRONG_WORK_RE.search(t))
                and _contem_expressao(t, normalizar_frase(termo))
                for termo in TAXONOMIA[categoria]
            )
        }

    def frases_encontradas(self, texto: str) -> set[str]:
        t = normalizar_frase(texto)
        return {f for f in self.frases if _contem_expressao(t, f)}

    def termos_busca(self, extras: list[str], usar_atestados: bool, limite: int) -> list[str]:
        # Extras são escolhas explícitas; termos automáticos genéricos ficam de fora.
        resultados: dict[str, str] = {}
        for kw in extras:
            k = normalizar_frase(kw)
            if k:
                resultados.setdefault(k, kw.strip())
        if usar_atestados:
            for frase in sorted(self.contagem, key=lambda f: (-self.contagem[f], -len(f.split()), f)):
                resultados.setdefault(frase, frase)
        return list(resultados.values())[:limite]

    def avaliar(self, texto: str) -> dict:
        norm = normalizar_frase(texto)
        cats = self.categorias(texto)
        frases = self.frases_encontradas(texto)
        diretos = {f for f in self.termos_diretos if _contem_expressao(norm, f)}
        comuns = _especificos(texto) & self.vocab_acervo
        obra = bool(_STRONG_WORK_RE.search(norm))
        # Uma categoria não substitui a evidência do atestado; exige ação de obra
        # ou coincidência técnica. Fora da taxonomia, frases/vocabulário do acervo
        # permitem por exemplo topografia, saneamento e serviços não prediais.
        escopo = bool(frases or diretos or len(comuns) >= 2 or (cats and obra))
        bloqueio = motivo_bloqueio(texto) if self.categorias_ativas else None
        # Obras que incluem insumos ou licenças não são automaticamente editais de bens/TI.
        if bloqueio and obra and (frases or (cats and comuns)) and bloqueio != "credenciamento":
            if not re.match(r"^(aquisicao|fornecimento|compra)\b", norm):
                bloqueio = None
        if bloqueio:
            escopo = False
        score = 0.0
        if escopo:
            score = round(
                min(100.0, 45 + 15 * bool(frases or diretos) + 10 * bool(cats) + 30 * (1 - math.exp(-len(comuns) / 3))),
                1,
            )
        return {
            "score": score,
            "bloqueio": bloqueio,
            "categorias": sorted(cats),
            "frases": sorted(frases | diretos),
            "termos_comuns": sorted(comuns),
            "escopo_ok": escopo,
        }

    def score(self, texto_edital: str) -> float:
        return float(self.avaliar(texto_edital)["score"])


def montar_palavras_busca(atestados: list[dict], extras: list[str], usar_atestados: bool, limite: int) -> list[str]:
    return PreFiltro(atestados).termos_busca(extras, usar_atestados, limite)
