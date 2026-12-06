"""Testes da normalização da base legal e do prompt refinado (modo offline)."""

from __future__ import annotations

from intimacoes_grok.analise import analisar
from intimacoes_grok.base_legal import normalizar_base_legal
from intimacoes_grok.client import MockGrokClient


def test_normalizar_formas_comuns() -> None:
    assert normalizar_base_legal(None) is None
    assert normalizar_base_legal("  ") is None
    assert normalizar_base_legal("art. 335 do CPC") == "art. 335 do CPC"
    assert normalizar_base_legal("Artigo 335 do Código de Processo Civil") == "art. 335 do CPC"
    assert normalizar_base_legal("Art. 1003, §5º, CPC") == "art. 1.003, § 5º, do CPC"
    assert normalizar_base_legal("art. 1.003 § 5 do CPC") == "art. 1.003, § 5º, do CPC"
    assert normalizar_base_legal("artigo 1.023, CPC") == "art. 1.023 do CPC"
    assert normalizar_base_legal("Art. 1.003, paragrafo 5, do CPC") == "art. 1.003, § 5º, do CPC"
    assert normalizar_base_legal("art. 5, inc. II, da Constituição Federal") == "art. 5, inc. II, da CF"


def test_normalizar_nao_inventa_diploma() -> None:
    assert normalizar_base_legal("art. 335") == "art. 335"
    assert "CPC" not in (normalizar_base_legal("prazo legal indicado no despacho") or "")


def test_pipeline_normaliza_base_legal_do_modelo() -> None:
    cliente = MockGrokClient(
        {
            "tribunal": "TJBA",
            "numero_processo": "0002468-14.2026.8.05.0000",
            "partes": [],
            "tipo_de_ato": "Intimação para apresentar contestação",
            "providencia_exigida": "Apresentar contestação.",
            "prazo_em_dias": 15,
            "base_legal": "Artigo 335 do Código de Processo Civil",
            "data_disponibilizacao": "2026-03-13",
            "data_publicacao": None,
        }
    )
    resultado = analisar("texto fictício", cliente=cliente)
    assert resultado.extracao.base_legal == "art. 335 do CPC"
    assert "art. 335 do CPC" in resultado.resumo()


def test_pipeline_paragrafo_da_apelacao() -> None:
    cliente = MockGrokClient(
        {
            "tribunal": "TJSP",
            "numero_processo": "0003579-39.2026.8.26.0100",
            "partes": [],
            "tipo_de_ato": "Intimação da sentença / abertura do prazo de apelação",
            "providencia_exigida": "Interpor apelação.",
            "prazo_em_dias": 15,
            "base_legal": "art. 1.003 §5º CPC",
            "data_disponibilizacao": "2026-06-22",
            "data_publicacao": None,
        }
    )
    resultado = analisar("texto fictício de apelação", cliente=cliente)
    assert resultado.extracao.tipo_de_ato is not None
    assert "apelação" in resultado.extracao.tipo_de_ato.lower()
    assert resultado.extracao.base_legal == "art. 1.003, § 5º, do CPC"
