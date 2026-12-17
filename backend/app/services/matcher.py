"""Pré-filtro léxico (sem IA): descarta editais claramente fora do acervo antes de gastar IA."""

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


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    return t.lower()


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


class PreFiltro:
    def __init__(self, atestados: list[dict], textos_editais: list[str]):
        self.vocab_acervo: set[str] = set()
        for a in atestados:
            self.vocab_acervo.update(tokens(corpus_atestado(a)))
        n = max(len(textos_editais), 1)
        df: Counter[str] = Counter()
        for t in textos_editais:
            df.update(set(tokens(t)))
        self.idf = {tok: math.log((n + 1) / (c + 0.5)) + 1 for tok, c in df.items()}
        self.idf_padrao = math.log(n + 1) + 1

    def score(self, texto_edital: str) -> float:
        """% (0-100) do vocabulário distintivo do edital que aparece no acervo técnico."""
        toks = set(tokens(texto_edital))
        if not toks or not self.vocab_acervo:
            return 0.0
        total = sum(self.idf.get(t, self.idf_padrao) for t in toks)
        coberto = sum(self.idf.get(t, self.idf_padrao) for t in toks if t in self.vocab_acervo)
        return round(100 * coberto / total, 1) if total else 0.0


def montar_palavras_busca(atestados: list[dict], extras: list[str], usar_atestados: bool, limite: int) -> list[str]:
    contagem: Counter[str] = Counter()
    original: dict[str, str] = {}
    for kw in extras:
        k = normalizar(kw).strip()
        if k:
            contagem[k] += 1000  # extras do usuário primeiro
            original.setdefault(k, kw.strip())
    if usar_atestados:
        for a in atestados:
            for kw in a.get("palavras_chave") or []:
                k = normalizar(str(kw)).strip()
                if len(k) >= 4:
                    contagem[k] += 1
                    original.setdefault(k, str(kw).strip())
    return [original[k] for k, _ in contagem.most_common(limite)]
