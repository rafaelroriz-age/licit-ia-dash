from app.services.analyzer import (
    _limite_aderencia_por_matriz,
    calcular_score,
    faixa_do_score,
    recortar_trechos,
    resultado_do_requisito,
)


def test_score_ponderado():
    assert calcular_score([{"aderencia": 100, "obrigatorio": True}, {"aderencia": 80, "obrigatorio": True}]) == 90
    assert calcular_score([]) == 0


def test_lacuna_obrigatoria_impede_alta():
    s = calcular_score([{"aderencia": 100, "obrigatorio": True}] * 5 + [{"aderencia": 10, "obrigatorio": True}])
    assert s <= 69
    assert faixa_do_score(s) == "baixa"


def test_desejavel_pesa_menos():
    s = calcular_score([{"aderencia": 100, "obrigatorio": True}, {"aderencia": 40, "obrigatorio": False}])
    assert 80 < s < 90


def test_faixas_iguais_a_demo():
    assert faixa_do_score(95) == "alta"
    assert faixa_do_score(75) == "ressalvas"
    assert faixa_do_score(60) == "baixa"
    assert resultado_do_requisito(70) == "ATENDIDO"
    assert resultado_do_requisito(55) == "PARCIAL"
    assert resultado_do_requisito(10) == "LACUNA"


def test_recorte_prioriza_qualificacao():
    texto = "OBJETO: reforma. " + ("lorem ipsum " * 20000) + " 9.1 QUALIFICAÇÃO TÉCNICA: atestado de 500 m². "
    texto += "dolor " * 20000
    r = recortar_trechos(texto, limite=20000)
    assert len(r) <= 20000 + 200
    assert "QUALIFICAÇÃO TÉCNICA" in r
    assert r.startswith("OBJETO")


def test_aderencia_limitada_pela_matriz():
    assert _limite_aderencia_por_matriz(["ATENDE", "NAO"]) == 100
    assert _limite_aderencia_por_matriz(["PARCIAL"]) == 69
    assert _limite_aderencia_por_matriz(["NAO"]) == 45
    assert _limite_aderencia_por_matriz([]) == 45


def test_parecer_indica_consorcio_quando_ha_lacuna_obrigatoria():
    from app.models import Requisito
    from app.services.analyzer import montar_parecer

    reqs = [
        Requisito(
            descricao="Pavimentação asfáltica",
            obrigatorio=True,
            resultado="LACUNA",
            quantitativo_exigido="5.000 m²",
            lacuna="Nenhum atestado comprova",
        ),
        Requisito(descricao="Drenagem", obrigatorio=False, resultado="ATENDIDO"),
    ]
    justificativa, risco = montar_parecer(None, reqs, escopo=True)
    assert justificativa.startswith("1 de 2 requisito(s)")
    assert "consórcio" in justificativa
    assert risco == "Pavimentação asfáltica (exigido: 5.000 m²) — Nenhum atestado comprova."
    assert montar_parecer(None, [], escopo=True) == (None, None)


def test_cronograma_aceita_apenas_datas_iso():
    from app.services.analyzer import DATA_CRONOGRAMA

    assert DATA_CRONOGRAMA.match("2027-01-05T18:00")
    assert DATA_CRONOGRAMA.match("2027-01-05")
    assert not DATA_CRONOGRAMA.match("3 dias úteis antes da sessão")
