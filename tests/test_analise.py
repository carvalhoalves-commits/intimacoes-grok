"""Testes da análise completa, sempre com o cliente mock (sem rede)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest
from prazos_cpc import calcular_prazo

from intimacoes_grok.analise import analisar
from intimacoes_grok.client import MockGrokClient
from intimacoes_grok.prompt import carregar_prompt

EXEMPLOS = Path(__file__).resolve().parents[1] / "examples"


def test_prompt_empacotado_e_robusto() -> None:
    texto = carregar_prompt()
    baixo = texto.lower()
    assert "JSON" in texto
    assert "numero_processo" in texto
    assert "data_disponibilizacao" in texto
    assert "prazo_em_dias" in texto
    assert "Não invente" in texto or "não invente" in texto
    assert "CNJ" in texto
    assert "tipo_de_ato" in texto
    assert "base_legal" in texto
    assert "art. 1.003, § 5º, do CPC" in texto
    assert "art. 1.023 do CPC" in texto
    assert "art. 335 do CPC" in texto
    assert "null" in baixo
    assert "não presuma" in baixo or "nao presuma" in baixo
    assert "exemplo" in baixo


def test_pipeline_com_resposta_injetada() -> None:
    cliente = MockGrokClient(
        {
            "tribunal": "TJBA",
            "numero_processo": "0002468-14.2026.8.05.0000",
            "partes": [
                {"polo": "autor", "nome": "Joaquim da Silva Figueiredo"},
                {"polo": "réu", "nome": "Empresa Fictícia Aurora Ltda."},
            ],
            "tipo_de_ato": "Intimação para contestação",
            "providencia_exigida": "Apresentar contestação.",
            "prazo_em_dias": 15,
            "base_legal": "art. 335 do CPC",
            "data_disponibilizacao": "2026-03-13",
            "data_publicacao": None,
        }
    )
    resultado = analisar("texto fictício da intimação", cliente=cliente)
    assert resultado.extracao.numero_processo_valido is True
    assert resultado.extracao.prazo_em_dias == 15
    assert resultado.prazo is not None
    esperado = calcular_prazo(15, disponibilizacao=date(2026, 3, 13))
    assert resultado.prazo.vencimento == esperado.vencimento
    assert resultado.prazo.publicacao == esperado.publicacao
    assert "Joaquim da Silva Figueiredo" in resultado.resumo()
    carga = json.loads(resultado.json())
    assert carga["prazo"]["vencimento"] == esperado.vencimento.isoformat()
    # o prompt de sistema foi enviado ao cliente
    assert "system" in {m["role"] for m in cliente.chamadas[0]}


def test_exemplos_ficticios_no_modo_offline() -> None:
    for nome, dias, processo in (
        ("contestacao-tjba.txt", 15, "0002468-14.2026.8.05.0000"),
        ("apelacao-tjsp.txt", 15, "0003579-39.2026.8.26.0100"),
        ("embargos-tjdft.txt", 5, "0004680-48.2026.8.07.0001"),
    ):
        texto = (EXEMPLOS / nome).read_text(encoding="utf-8")
        assert "EXEMPLO FICTÍCIO" in texto
        resultado = analisar(texto, cliente=MockGrokClient())
        assert resultado.extracao.numero_processo == processo
        assert resultado.extracao.numero_processo_valido is True
        assert resultado.extracao.prazo_em_dias == dias
        assert resultado.extracao.base_legal is not None
        assert resultado.extracao.base_legal.startswith("art.")
        assert "CPC" in resultado.extracao.base_legal
        assert resultado.prazo is not None
        assert resultado.prazo.vencimento is not None


def test_cnj_invalido_gera_aviso_e_ainda_calcula_prazo() -> None:
    cliente = MockGrokClient(
        {
            "tribunal": "TJBA",
            "numero_processo": "0002468-15.2026.8.05.0000",
            "partes": [],
            "tipo_de_ato": "Intimação",
            "providencia_exigida": "Contestar",
            "prazo_em_dias": 15,
            "base_legal": "art. 335 do CPC",
            "data_disponibilizacao": "2026-03-13",
            "data_publicacao": None,
        }
    )
    resultado = analisar("texto", cliente=cliente)
    assert resultado.extracao.numero_processo_valido is False
    assert any("dígito verificador" in aviso.lower() or "verificador" in aviso for aviso in resultado.extracao.avisos)
    assert resultado.prazo is not None
    assert "INVÁLIDO" in resultado.resumo()


def test_sem_data_nao_calcula() -> None:
    cliente = MockGrokClient(
        {
            "tribunal": "TJBA",
            "numero_processo": "0002468-14.2026.8.05.0000",
            "partes": [],
            "tipo_de_ato": "Intimação",
            "providencia_exigida": None,
            "prazo_em_dias": 15,
            "base_legal": "art. 335 do CPC",
            "data_disponibilizacao": None,
            "data_publicacao": None,
        }
    )
    resultado = analisar("texto", cliente=cliente)
    assert resultado.prazo is None
    assert resultado.erro_prazo and "data" in resultado.erro_prazo.lower()


def test_aceita_json_envolto_em_cerca_markdown() -> None:
    cliente = MockGrokClient(
        '```json\n{"tribunal": "STJ", "numero_processo": null, "partes": [],'
        ' "tipo_de_ato": "Intimação", "providencia_exigida": null,'
        ' "prazo_em_dias": 5, "base_legal": "art. 1.023 do CPC",'
        ' "data_disponibilizacao": null, "data_publicacao": "2026-04-06"}\n```'
    )
    resultado = analisar("texto", cliente=cliente)
    assert resultado.extracao.tribunal == "STJ"
    assert resultado.prazo is not None
    esperado = calcular_prazo(5, publicacao=date(2026, 4, 6))
    assert resultado.prazo.vencimento == esperado.vencimento


def test_prazo_em_dobro() -> None:
    cliente = MockGrokClient(
        {
            "tribunal": "TJBA",
            "numero_processo": "0002468-14.2026.8.05.0000",
            "partes": [],
            "tipo_de_ato": "Intimação",
            "providencia_exigida": "Contestar",
            "prazo_em_dias": 15,
            "base_legal": "art. 335 do CPC",
            "data_disponibilizacao": "2026-03-13",
            "data_publicacao": None,
        }
    )
    simples = analisar("texto", cliente=cliente)
    dobro = analisar("texto", cliente=cliente, dobro=True)
    assert simples.prazo is not None and dobro.prazo is not None
    assert dobro.prazo.dias == simples.prazo.dias * 2
    assert dobro.prazo.dobro is True


def test_texto_vazio() -> None:
    with pytest.raises(ValueError, match="texto"):
        analisar("   ", cliente=MockGrokClient())


def test_json_invalido() -> None:
    with pytest.raises(ValueError, match="JSON"):
        analisar("texto", cliente=MockGrokClient("isto não é json"))
