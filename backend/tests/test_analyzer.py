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
    assert _limite_aderencia_por_matriz(["PARCIAL"]) == 85
    assert _limite_aderencia_por_matriz(["NAO"]) == 45
    assert _limite_aderencia_por_matriz([]) == 45
