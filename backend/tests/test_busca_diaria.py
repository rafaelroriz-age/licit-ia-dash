"""Script do agendamento diário: o que deixa o GitHub Actions vermelho e o que só avisa."""

import importlib.util
import urllib.error
from pathlib import Path

import pytest

ARQ = Path(__file__).resolve().parents[2] / "scripts" / "busca_diaria.py"


@pytest.fixture()
def bd(monkeypatch):
    spec = importlib.util.spec_from_file_location("busca_diaria", ARQ)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setenv("API_URL", "http://api")
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setattr(mod.time, "sleep", lambda s: None)
    return mod


def roteiro(bd, monkeypatch, respostas):
    fila = iter(respostas)

    def chamar(caminho, metodo="GET"):
        if caminho == "/api/health":
            return {"status": "ok"}
        if metodo == "POST":
            return {"id": 7}
        r = next(fila)
        if isinstance(r, Exception):
            raise r
        return [{"id": 8, "status": "executando", "etapa": "outra busca"}, {"id": 7, "log": "", **r}]

    monkeypatch.setattr(bd, "chamar", chamar)
    return bd.main()


@pytest.mark.parametrize(("status", "saida"), [("concluido", 0), ("parcial", 0), ("erro", 1)])
def test_status_final(bd, monkeypatch, capsys, status, saida):
    log = "[07:11:11] Diários oficiais indisponíveis: ConnectError"
    passos = [{"status": "executando", "etapa": "x"}, {"status": status, "etapa": "fim", "log": log}]
    assert roteiro(bd, monkeypatch, passos) == saida
    texto = capsys.readouterr().out
    if status == "parcial":
        assert "::warning" in texto and "ConnectError" in texto
    if status == "erro":
        assert "::error" in texto


def test_queda_passageira_da_api_nao_derruba(bd, monkeypatch):
    queda = urllib.error.URLError("reiniciando")
    assert roteiro(bd, monkeypatch, [queda, queda, {"status": "concluido", "etapa": "fim"}]) == 0


def test_api_fora_do_ar_falha(bd, monkeypatch):
    assert roteiro(bd, monkeypatch, [urllib.error.URLError("fora")] * 10) == 1
