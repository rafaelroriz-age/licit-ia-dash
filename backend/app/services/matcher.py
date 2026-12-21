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
# Climatização isolada (ex.: manutenção de aparelhos) não basta para caracterizar o escopo das obras.
CATEGORIAS_CORE = set(TAXONOMIA) - {"climatizacao"}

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
    t = normalizar(texto)
    for ex in excluidas:
        e = normalizar(ex).strip()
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


class PreFiltro:
    def __init__(self, atestados: list[dict], textos_editais: list[str] | None = None):
        self.vocab_acervo: set[str] = set()
        self.frases: set[str] = set()
        self.categorias_ativas: set[str] = set()
        texto_acervo = normalizar_frase(" ".join(corpus_atestado(a) for a in atestados))
        for a in atestados:
            self.vocab_acervo.update(tokens(corpus_atestado(a)))
            for kw in a.get("palavras_chave") or []:
                frase = normalizar_frase(str(kw))
                if len(frase.split()) >= 2:
                    self.frases.add(frase)
        for categoria, termos in TAXONOMIA.items():
            if any(_contem_expressao(texto_acervo, normalizar_frase(t)) for t in termos):
                self.categorias_ativas.add(categoria)
        self.n = max(len(textos_editais or []), 1)
        self.idf_padrao = math.log(self.n + 1) + 1

    def categorias(self, texto: str) -> set[str]:
        t = normalizar_frase(texto)
        achadas: set[str] = set()
        for categoria in self.categorias_ativas:
            if any(_contem_expressao(t, normalizar_frase(termo)) for termo in TAXONOMIA[categoria]):
                achadas.add(categoria)
        return achadas

    def frases_encontradas(self, texto: str) -> set[str]:
        t = normalizar_frase(texto)
        return {f for f in self.frases if _contem_expressao(t, f)}

    def avaliar(self, texto: str) -> dict:
        bloqueio = motivo_bloqueio(texto)
        cats = self.categorias(texto)
        cats_core = cats & CATEGORIAS_CORE
        frases = self.frases_encontradas(texto)
        toks = set(tokens(texto))
        comuns = toks & self.vocab_acervo
        if bloqueio:
            return {
                "score": 0.0,
                "bloqueio": bloqueio,
                "categorias": sorted(cats),
                "frases": sorted(frases),
                "termos_comuns": sorted(comuns),
                "escopo_ok": False,
            }
        s_cat = 100.0 if cats_core else 0.0
        s_frase = min(100.0, 60.0 * len(frases))
        s_tok = 100.0 * (1 - math.exp(-len(comuns) / 3.0))
        score = round(0.45 * s_cat + 0.25 * s_frase + 0.30 * s_tok, 1)
        return {
            "score": score,
            "bloqueio": None,
            "categorias": sorted(cats),
            "frases": sorted(frases),
            "termos_comuns": sorted(comuns),
            "escopo_ok": bool(cats_core),
        }

    def score(self, texto_edital: str) -> float:
        """0-100: escopo técnico compatível + frases técnicas + vocabulário compartilhado."""
        return float(self.avaliar(texto_edital)["score"])


def montar_palavras_busca(atestados: list[dict], extras: list[str], usar_atestados: bool, limite: int) -> list[str]:
    contagem: Counter[str] = Counter()
    original: dict[str, str] = {}
    for kw in extras:
        k = normalizar_frase(kw)
        if k:
            contagem[k] += 1000  # extras do usuário primeiro
            original.setdefault(k, kw.strip())
    if usar_atestados:
        kws: list[str] = []
        for a in atestados:
            kws.extend(str(kw) for kw in (a.get("palavras_chave") or []))
        especificas = [kw for kw in kws if normalizar_frase(kw) not in TERMOS_GENERICOS_BUSCA]
        # mantém termos específicos e também termos amplos (ex.: "reforma") como reforço de cobertura
        for kw in especificas + kws:
            k = normalizar_frase(kw)
            if k and len(k) >= 4:
                contagem[k] += 1
                original.setdefault(k, kw.strip())
    return [original[k] for k, _ in contagem.most_common(limite)]
