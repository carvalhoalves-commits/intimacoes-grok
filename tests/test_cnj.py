"""Testes do dígito verificador e do formato CNJ (Resolução n. 65/2008)."""

from __future__ import annotations

import pytest

from intimacoes_grok.cnj import calcular_dv, formatar_cnj, validar_cnj

# Números fictícios com DV conferido pela fórmula oficial.
VALIDOS = [
    "0002468-14.2026.8.05.0000",
    "0003579-39.2026.8.26.0100",
    "0004680-48.2026.8.07.0001",
    "0000001-30.2010.8.26.0100",
]


@pytest.mark.parametrize("numero", VALIDOS)
def test_numeros_validos(numero: str) -> None:
    assert validar_cnj(numero) is True
    assert formatar_cnj(numero) == numero


def test_dv_conhecido() -> None:
    assert calcular_dv(2468, 2026, 8, 5, 0) == 14
    assert calcular_dv(3579, 2026, 8, 26, 100) == 39
    assert calcular_dv(4680, 2026, 8, 7, 1) == 48


def test_dv_invalido() -> None:
    assert validar_cnj("0002468-15.2026.8.05.0000") is False
    assert validar_cnj("0002468-00.2026.8.05.0000") is False


def test_formato_sem_pontuacao() -> None:
    assert validar_cnj("00024681420268050000") is True
    assert formatar_cnj("00024681420268050000") == "0002468-14.2026.8.05.0000"


def test_extrai_de_texto() -> None:
    texto = "Autos nº 0002468-14.2026.8.05.0000 (feito fictício)"
    assert validar_cnj(texto) is True
    assert formatar_cnj(texto) == "0002468-14.2026.8.05.0000"


def test_texto_sem_numero() -> None:
    assert validar_cnj("sem número") is False
    assert formatar_cnj("sem número") is None
    assert validar_cnj("") is False
    assert validar_cnj("123") is False


def test_congruencia_modulo_97() -> None:
    from intimacoes_grok.cnj import analisar_cnj

    numero = analisar_cnj("0002468-14.2026.8.05.0000")
    assert numero is not None
    # A conferência oficial recai sobre (base * 100 + DV) ≡ 1 (mod 97),
    # e não sobre os 20 algarismos na ordem de exibição (o DV fica no meio).
    assert (int(numero.base) * 100 + numero.dv) % 97 == 1
