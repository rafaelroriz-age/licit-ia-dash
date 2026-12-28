"""Casos do TR de diagnóstico de manifestações patológicas (AGEHAB): operacional com ART, profissional com CAT."""

import json

from app.models import Atestado, Requisito
from app.services import analyzer

OPERACIONAL = (
    "13.2.1.1. Comprovação da execução dos serviços de levantamento e diagnóstico de manifestações patológicas, "
    "realização de análise estrutural da superestrutura com elaboração dos laudos técnicos conclusivos em área "
    "edificada mínima de 7.443,00 m²."
)
ART = (
    "13.2.1.3. Os atestados deverão estar acompanhados de ART do profissional responsável pelo serviço, emitidos "
    "pelo CREA, não sendo necessário que o mesmo pertença ao quadro técnico da empresa."
)
PROFISSIONAL = (
    "13.2.2. Comprovação da capacidade técnico-profissional, mediante apresentação de Certidão de Acervo Técnico "
    "(CAT), expedida pelo CREA, em nome do profissional, com as respectivas ARTs."
)
CONSORCIO = "34.1. Não será permitida a participação de empresas reunidas em consórcio."
TR = " ".join([OPERACIONAL, ART, PROFISSIONAL, CONSORCIO])


def req(categoria, exige, citacao):
    return analyzer.RequisitoIA(descricao="x", categoria=categoria, exige_cat=exige, evidencia_cat=citacao)


def test_operacional_com_art_nao_fica_indeterminado_quando_cat_e_do_profissional():
    reqs = [req("tecnico-operacional", False, ART), req("técnico-profissional", True, PROFISSIONAL)]
    assert analyzer.classificar_requisitos(reqs, TR) == [False, True]


def test_dispensa_continua_exigindo_cat_explicada_em_outra_natureza():
    # Sem requisito profissional validado, a menção à CAT no texto mantém a dispensa indeterminada.
    assert analyzer.classificar_requisitos([req("tecnico-operacional", False, ART)], TR) == [None]
    # Mesma natureza da CAT validada: não há como provar que a CAT não vale para este requisito.
    reqs = [req("tecnico-profissional", False, ART), req("tecnico-profissional", True, PROFISSIONAL)]
    assert analyzer.classificar_requisitos(reqs, TR) == [None, True]


def test_atestado_registrado_no_crea_equivale_a_cat():
    texto = "9.2. Atestado de capacidade técnica devidamente registrado no CREA, em nome da licitante."
    citacao = "Atestado de capacidade técnica devidamente registrado no CREA"
    assert analyzer.classificar_evidencia(req("tecnico-operacional", True, citacao), texto) is True
    assert analyzer.classificar_evidencia(req("tecnico-operacional", False, citacao), texto) is None


def test_recorte_mantem_cat_do_profissional_em_tr_longo():
    inicio = "OBJETO: diagnóstico de manifestações patológicas. "
    ruido = " ".join(f"Item {i}. Pedidos de esclarecimento e sessão pública. " + "lorem " * 400 for i in range(80))
    texto = inicio + ruido + " 13. QUALIFICAÇÃO TÉCNICA " + TR + " fim " * 3000
    r = analyzer.recortar_trechos(texto)
    assert r.startswith("OBJETO")
    assert len(r) <= analyzer.MAX_CHARS_TRECHOS + 500
    for clausula in ("13.2.1.1", "13.2.1.3", "13.2.2", "34.1"):
        assert clausula in r


def test_resposta_estruturada_pasta_documentos_e_pendencias(monkeypatch):
    chamadas = []

    def fake(system, user, **kwargs):
        if "Extraia requisitos" in system:
            return {
                "requisitos": [
                    {
                        "descricao": "Diagnóstico de manifestações patológicas e laudos em 7.443 m²",
                        "categoria": "tecnico-operacional",
                        "quantitativo_exigido": "7.443,00 m²",
                        "exige_cat": False,
                        "evidencia_cat": ART,
                    },
                    {
                        "descricao": "Análises estruturais e geotécnicas com laudos",
                        "categoria": "tecnico-profissional",
                        "exige_cat": True,
                        "evidencia_cat": PROFISSIONAL,
                    },
                ],
                "outras_exigencias": [
                    {"descricao": "Registro da empresa no CREA", "clausula": "12.4"},
                    "Equipe técnica mínima com engenheiro sênior de 20 anos",
                    {"descricao": ""},
                ],
                "consorcio_permitido": False,
                "evidencia_consorcio": CONSORCIO,
            }
        dados = json.loads(user)
        ids = [a["atestado_id"] for a in dados["atestados"]]
        chamadas.append(([r["requisito_id"] for r in dados["requisitos"]], ids))
        nivel = "PARCIAL" if ids == [2] else "ATENDE"
        return {
            "resultados": [
                {
                    "requisito_id": r["requisito_id"],
                    "aderencia": 60 if nivel == "PARCIAL" else 95,
                    "atestados": [{"atestado_id": ids[0], "nivel": nivel, "evidencia": "laudo de 8.000 m²"}],
                }
                for r in dados["requisitos"]
            ]
        }

    monkeypatch.setattr(analyzer, "chat_json", fake)
    acervo = [
        Atestado(id=1, arquivo_nome="cat.pdf", categoria_acervo=analyzer.COM_CAT, numero_cat="123", status="pronto"),
        Atestado(id=2, arquivo_nome="atestado.pdf", categoria_acervo=analyzer.SEM_CAT, status="pronto"),
    ]
    res = analyzer.analisar_com_cat({"trechos_do_edital": TR}, acervo)
    # Profissional consulta só a pasta com CAT; operacional usa a pasta sem CAT e recorre à com CAT.
    assert chamadas == [([1], [1]), ([0], [2]), ([0], [1])]
    operacional, profissional = res.requisitos
    assert (operacional.exige_cat, operacional.pasta_consultada) == (False, "sem_cat_e_com_cat")
    assert (profissional.exige_cat, profissional.pasta_consultada) == (True, "com_cat")
    assert "ART" in operacional.acao_recomendada
    assert profissional.acao_recomendada is None
    assert res.consorcio_permitido is False
    assert [x.descricao for x in res.outras_exigencias] == [
        "Registro da empresa no CREA",
        "Equipe técnica mínima com engenheiro sênior de 20 anos",
    ]


def test_consorcio_exige_citacao_coerente():
    base = {"evidencia_consorcio": CONSORCIO}
    assert analyzer.validar_consorcio(analyzer.AnaliseIA(consorcio_permitido=False, **base), TR) is False
    assert analyzer.validar_consorcio(analyzer.AnaliseIA(consorcio_permitido=True, **base), TR) is None
    inventada = analyzer.AnaliseIA(consorcio_permitido=True, evidencia_consorcio="Será admitido consórcio.")
    assert analyzer.validar_consorcio(inventada, TR) is None


def test_parecer_nao_sugere_consorcio_vedado():
    reqs = [Requisito(descricao="Laudos", obrigatorio=True, resultado="LACUNA")]
    justificativa, _ = analyzer.montar_parecer(None, reqs, escopo=True, consorcio_permitido=False)
    assert "veda consórcio" in justificativa
    assert "avaliar a formação de consórcio" not in justificativa
