"""Testes do cliente HTTP (com transporte falso) e do mock offline."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError

import pytest

from intimacoes_grok.client import (
    DEFAULT_MODEL,
    GrokAPIError,
    GrokConfigError,
    GrokTimeoutError,
    HttpGrokClient,
    MockGrokClient,
    extrair_heuristicamente,
)

EXEMPLOS = Path(__file__).resolve().parents[1] / "examples"


class _Resposta:
    def __init__(self, corpo: bytes, status: int = 200) -> None:
        self._corpo = corpo
        self.status = status

    def read(self) -> bytes:
        return self._corpo

    def getcode(self) -> int:
        return self.status

    def __enter__(self) -> "_Resposta":
        return self

    def __exit__(self, *args: object) -> None:
        return None


def _carga_chat(conteudo: str) -> bytes:
    return json.dumps(
        {"choices": [{"message": {"role": "assistant", "content": conteudo}}]}
    ).encode("utf-8")


def test_http_sucesso_sem_rede() -> None:
    def opener(req: Any, timeout: float) -> _Resposta:
        assert "chat/completions" in req.full_url
        assert req.get_header("Authorization") == "Bearer teste-secreto-xyz"
        assert timeout == 15
        corpo = json.loads(req.data.decode("utf-8"))
        assert corpo["model"] == DEFAULT_MODEL
        assert corpo["response_format"] == {"type": "json_object"}
        return _Resposta(_carga_chat('{"tribunal": "TJBA"}'))

    cliente = HttpGrokClient(api_key="teste-secreto-xyz", timeout=15, retries=1, opener=opener)
    assert cliente.completar([{"role": "user", "content": "oi"}]) == '{"tribunal": "TJBA"}'


def test_http_exige_chave(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    with pytest.raises(GrokConfigError, match="XAI_API_KEY"):
        HttpGrokClient(api_key="")


def test_retries_em_erro_500() -> None:
    chamadas = {"n": 0}
    pausas: list[float] = []

    def opener(req: Any, timeout: float) -> _Resposta:
        chamadas["n"] += 1
        if chamadas["n"] < 3:
            raise HTTPError(req.full_url, 502, "Bad Gateway", hdrs=None, fp=io.BytesIO(b""))  # type: ignore[arg-type]
        return _Resposta(_carga_chat('{"ok": true}'))

    cliente = HttpGrokClient(
        api_key="k",
        retries=3,
        opener=opener,
        pausa=pausas.append,
        timeout=5,
    )
    assert cliente.completar([{"role": "user", "content": "x"}]) == '{"ok": true}'
    assert chamadas["n"] == 3
    assert pausas == [0.5, 1.0]


def test_nao_retenta_erro_401_e_nao_vaza_chave() -> None:
    def opener(req: Any, timeout: float) -> _Resposta:
        corpo = json.dumps({"error": {"message": "invalid key teste-secreto-xyz"}}).encode()
        raise HTTPError(
            req.full_url,
            401,
            "Unauthorized",
            hdrs=None,  # type: ignore[arg-type]
            fp=io.BytesIO(corpo),
        )

    cliente = HttpGrokClient(api_key="teste-secreto-xyz", retries=4, opener=opener, pausa=lambda _: None)
    with pytest.raises(GrokAPIError, match="HTTP 401") as ctx:
        cliente.completar([{"role": "user", "content": "x"}])
    assert "teste-secreto-xyz" not in str(ctx.value)
    assert "[REDACTED]" in str(ctx.value)
    assert ctx.value.status == 401


def test_timeout_vira_erro_proprio() -> None:
    def opener(req: Any, timeout: float) -> _Resposta:
        raise URLError(TimeoutError("timed out"))

    cliente = HttpGrokClient(api_key="k", retries=1, opener=opener, timeout=3)
    with pytest.raises(GrokTimeoutError, match="3s"):
        cliente.completar([{"role": "user", "content": "x"}])


def test_modelo_por_variavel(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XAI_MODEL", "grok-4.5")
    visto: dict[str, str] = {}

    def opener(req: Any, timeout: float) -> _Resposta:
        visto["modelo"] = json.loads(req.data.decode("utf-8"))["model"]
        return _Resposta(_carga_chat("{}"))

    cliente = HttpGrokClient(api_key="k", retries=1, opener=opener)
    cliente.completar([{"role": "user", "content": "x"}])
    assert visto["modelo"] == "grok-4.5"
    cliente.completar([{"role": "user", "content": "x"}], model="grok-4.7")
    assert visto["modelo"] == "grok-4.7"


def test_mock_devolve_resposta_fixa() -> None:
    cliente = MockGrokClient({"tribunal": "TJBA", "prazo_em_dias": 15})
    texto = cliente.completar([{"role": "user", "content": "qualquer"}])
    assert json.loads(texto)["tribunal"] == "TJBA"
    assert len(cliente.chamadas) == 1


def test_mock_heuristico_nos_exemplos() -> None:
    contestacao = (EXEMPLOS / "contestacao-tjba.txt").read_text(encoding="utf-8")
    dados = extrair_heuristicamente(contestacao)
    assert dados["tribunal"] == "Tribunal de Justiça do Estado da Bahia"
    assert dados["numero_processo"] == "0002468-14.2026.8.05.0000"
    assert dados["prazo_em_dias"] == 15
    assert dados["data_disponibilizacao"] == "2026-03-13"
    assert dados["base_legal"] and "335" in dados["base_legal"]
    nomes = {p["nome"] for p in dados["partes"]}
    assert "Joaquim da Silva Figueiredo" in nomes
    assert "Empresa Fictícia Aurora Ltda." in nomes

    apelacao = (EXEMPLOS / "apelacao-tjsp.txt").read_text(encoding="utf-8")
    dados = extrair_heuristicamente(apelacao)
    assert dados["numero_processo"] == "0003579-39.2026.8.26.0100"
    assert dados["prazo_em_dias"] == 15
    assert "1.003" in (dados["base_legal"] or "")

    embargos = (EXEMPLOS / "embargos-tjdft.txt").read_text(encoding="utf-8")
    dados = extrair_heuristicamente(embargos)
    assert dados["numero_processo"] == "0004680-48.2026.8.07.0001"
    assert dados["prazo_em_dias"] == 5
    assert dados["data_disponibilizacao"] == "2026-12-10"
