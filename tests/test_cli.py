"""Testes da interface de linha de comando, no modo offline."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from intimacoes_grok.cli import main

EXEMPLO = Path(__file__).resolve().parents[1] / "examples" / "contestacao-tjba.txt"


def test_cli_offline_exemplo(capsys: pytest.CaptureFixture[str]) -> None:
    codigo = main(["analisar", "--offline", str(EXEMPLO)])
    assert codigo == 0
    saida = capsys.readouterr().out
    assert "0002468-14.2026.8.05.0000" in saida
    assert "Vencimento:" in saida
    assert "AVISO:" in saida
    # o JSON vem depois do resumo
    bloco = saida[saida.index("{") :]
    carga = json.loads(bloco)
    assert carga["extracao"]["prazo_em_dias"] == 15
    assert carga["prazo"]["vencimento"]


def test_cli_apenas_json(capsys: pytest.CaptureFixture[str]) -> None:
    codigo = main(["analisar", "--offline", "--json", str(EXEMPLO)])
    assert codigo == 0
    carga = json.loads(capsys.readouterr().out)
    assert carga["extracao"]["numero_processo_valido"] is True
    assert "Análise da intimação" not in capsys.readouterr().out


def test_cli_apenas_resumo(capsys: pytest.CaptureFixture[str]) -> None:
    codigo = main(["analisar", "--offline", "--resumo", str(EXEMPLO)])
    assert codigo == 0
    saida = capsys.readouterr().out
    assert "Vencimento:" in saida
    assert '"extracao"' not in saida


def test_cli_texto_direto(capsys: pytest.CaptureFixture[str]) -> None:
    texto = EXEMPLO.read_text(encoding="utf-8")
    codigo = main(["analisar", "--offline", "--resumo", "--texto", texto])
    assert codigo == 0
    assert "Empresa Fictícia Aurora Ltda." in capsys.readouterr().out


def test_cli_arquivo_inexistente(capsys: pytest.CaptureFixture[str]) -> None:
    codigo = main(["analisar", "--offline", "/tmp/nao-existe-intimacao-grok-xyz.txt"])
    assert codigo == 2
    assert "erro:" in capsys.readouterr().err


def test_cli_online_sem_chave(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    codigo = main(["analisar", "--texto", "qualquer texto de intimação fictícia"])
    assert codigo == 2
    assert "XAI_API_KEY" in capsys.readouterr().err


def test_cli_versao(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as ctx:
        main(["--version"])
    assert ctx.value.code == 0
    assert "intimacoes-grok" in capsys.readouterr().out
