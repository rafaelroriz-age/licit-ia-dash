from app.services.matcher import (
    PreFiltro,
    contem_excluida,
    montar_palavras_busca,
    motivo_bloqueio,
    tokens,
)

ATESTADO = {
    "objeto": "Reforma de edifício comercial com instalações elétricas e hidrossanitárias",
    "atividades": [
        {"descricao": "Reforma de edificação de alvenaria", "quantidade": 840.61, "unidade": "m²"},
        {"descricao": "Instalação de rede hidrossanitária"},
        {"descricao": "Impermeabilização"},
    ],
    "palavras_chave": ["reforma de edificação", "instalações elétricas", "impermeabilização"],
    "tags": ["Edificações"],
}


def test_tokens_remove_acentos_e_genericos():
    t = tokens("Contratação de empresa especializada para REFORMA da Edificação")
    assert "reform" in t and "edific" in t
    assert not any(x.startswith("contra") for x in t)


def test_prefiltro_ordena_relevantes():
    editais = [
        "Contratação de empresa para reforma de edificação da escola municipal com impermeabilização",
        "Aquisição de medicamentos para a farmácia básica",
        "Pavimentação asfáltica de vias urbanas",
    ]
    f = PreFiltro([ATESTADO], editais)
    s = [f.score(e) for e in editais]
    assert s[0] > 50
    assert s[0] > s[1] and s[0] > s[2]
    assert s[1] < 20


def test_palavras_busca_prioriza_extras_e_dedup():
    termos = montar_palavras_busca([ATESTADO, ATESTADO], ["Saneamento"], True, 3)
    assert termos[0] == "Saneamento"
    assert len(termos) == 3
    assert montar_palavras_busca([ATESTADO], [], False, 10) == []


def test_termo_excluido():
    assert contem_excluida("AQUISIÇÃO DE material de limpeza", ["aquisicao de"]) == "aquisicao de"
    assert contem_excluida("Reforma do prédio", ["aquisicao de"]) is None


def test_bloqueia_fora_de_escopo():
    assert motivo_bloqueio("CHAMAMENTO PÚBLICO PARA CREDENCIAMENTO DE FORNECEDORES DE MATERIAIS") == "credenciamento"
    assert motivo_bloqueio("FORNECIMENTO E INSTALAÇÃO DE APARELHOS DE AR-CONDICIONADO SPLIT")
    assert motivo_bloqueio("Aquisição de medicamentos para a farmácia básica")
    assert motivo_bloqueio("Prestação de serviços continuados de disponibilização de mão de obra terceirizada")
    assert motivo_bloqueio("Credenciamento de tradutores públicos") == "credenciamento"
    assert motivo_bloqueio("Obras de pavimentação asfáltica e drenagem em vias urbanas") is None


def test_prefiltro_escopo_estrito():
    f = PreFiltro([ATESTADO])
    reforma = f.avaliar("Reforma e ampliação da escola municipal com instalações elétricas e hidrossanitárias")
    assert reforma["escopo_ok"] and reforma["score"] >= 45 and reforma["bloqueio"] is None

    pneus = f.avaliar("Serviços prestados na reforma de pneus")
    assert not pneus["escopo_ok"] and pneus["score"] < 45

    pav = f.avaliar("Execução de obra de pavimentação asfáltica com drenagem em vias urbanas")
    assert not pav["escopo_ok"] and pav["score"] < 45

    cred = f.avaliar("Credenciamento de empresas para manutenção de ar condicionado")
    assert cred["bloqueio"] == "credenciamento" and cred["score"] == 0


def test_consultas_usam_objeto_atividades_e_tags_sem_keywords():
    a = {
        "objeto": "Levantamento topográfico",
        "atividades": [{"descricao": "Georreferenciamento de imóveis rurais"}],
        "tags": ["Cartografia digital"],
    }
    termos = montar_palavras_busca([a], [], True, 20)
    assert "levantamento topografico" in termos
    assert "cartografia digital" in termos
    assert any("georreferenciamento" in t for t in termos)
    assert PreFiltro([a]).avaliar("Contratação de levantamento topográfico cadastral")["escopo_ok"]
    assert not PreFiltro([a]).avaliar("Renovação de licenças de software")["escopo_ok"]


def test_genericos_nao_entram_nem_abrem_escopo():
    a = {"palavras_chave": ["reforma", "obras", "empresa", "manutenção", "engenharia", "Instalações elétricas"]}
    termos = montar_palavras_busca([a], [], True, 20)
    assert not {"reforma", "obras", "empresa", "manutencao", "engenharia"} & set(termos)
    assert "instalacoes eletricas" in termos
    f = PreFiltro([a])
    assert not f.avaliar("Renovação anual de assinatura de licenças de software")["escopo_ok"]


def test_bloqueio_nao_exclui_obra_com_licenca():
    f = PreFiltro([ATESTADO])
    assert f.avaliar("Reforma de edificação com instalações elétricas e licença ambiental")["escopo_ok"]
    assert not f.avaliar("Renovação de licenças de software para a escola")["escopo_ok"]
