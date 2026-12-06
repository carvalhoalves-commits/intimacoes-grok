"""Carrega o prompt de extração empacotado com a biblioteca."""

from __future__ import annotations

from importlib import resources


def carregar_prompt() -> str:
    """Devolve o texto do prompt de extração de intimações."""
    caminho = resources.files("intimacoes_grok.prompts").joinpath("extracao.txt")
    return caminho.read_text(encoding="utf-8").strip() + "\n"
