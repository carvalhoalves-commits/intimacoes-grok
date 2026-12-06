"""Normalização da citação de base legal extraída do texto da intimação."""

from __future__ import annotations

import re
from typing import Any

_DIPLOMAS = (
    (re.compile(r"c[oó]digo de processo civil", re.I), "CPC"),
    (re.compile(r"\bcpc\b", re.I), "CPC"),
    (re.compile(r"c[oó]digo de processo penal", re.I), "CPP"),
    (re.compile(r"\bcpp\b", re.I), "CPP"),
    (re.compile(r"consolida[cç][aã]o das leis do trabalho", re.I), "CLT"),
    (re.compile(r"\bclt\b", re.I), "CLT"),
    (re.compile(r"constitui[cç][aã]o federal|\b(cf|crfb)\b", re.I), "CF"),
    (re.compile(r"c[oó]digo civil", re.I), "CC"),
    (re.compile(r"\bcc\b", re.I), "CC"),
)

_RE_ARTIGO = re.compile(
    r"""
    art(?:igo|\.)?\s*
    (?P<numero>\d{1,4}(?:\.\d{3})?)
    (?:\s*,?\s*(?:§|par[aá]grafo)\s*(?P<paragrafo>\d+)\s*º?)?
    (?:\s*,?\s*(?:inc(?:iso|\.)?)\s*(?P<inciso>[IVXLC]+|\d+))?
    (?:\s*,?\s*(?:do|da|de)?\s*(?P<diploma>.+))?
    """,
    re.IGNORECASE | re.VERBOSE,
)


def _formatar_artigo(numero: str) -> str:
    digits = numero.replace(".", "")
    if len(digits) >= 4:
        return f"{digits[:-3]}.{digits[-3:]}"
    return digits.lstrip("0") or "0"


def _diploma(trecho: str | None) -> str | None:
    if not trecho:
        return None
    texto = trecho.strip(" .,;")
    if not texto:
        return None
    for padrao, sigla in _DIPLOMAS:
        if padrao.search(texto):
            return sigla
    compacto = re.sub(r"\s+", " ", texto)
    return compacto or None


def normalizar_base_legal(valor: Any) -> str | None:
    """Normaliza a citação (ex.: 'Artigo 1003 §5º CPC' → 'art. 1.003, § 5º, do CPC').

    Se o texto não puder ser interpretado com segurança, devolve uma
    limpeza leve (espaços, 'art.') sem inventar diploma, parágrafo ou
    inciso. Cadeias vazias e null permanecem None.
    """
    if valor is None:
        return None
    texto = re.sub(r"\s+", " ", str(valor)).strip(" .;")
    if not texto or texto.lower() in {"null", "none"}:
        return None

    m = _RE_ARTIGO.search(texto)
    if not m:
        leve = re.sub(r"\bartigos?\b", "art.", texto, flags=re.I)
        leve = re.sub(r"\bArt\.", "art.", leve)
        return re.sub(r"\s+", " ", leve).strip() or None

    numero = _formatar_artigo(m.group("numero"))
    partes = [f"art. {numero}"]
    if m.group("paragrafo"):
        partes.append(f"§ {int(m.group('paragrafo'))}º")
    if m.group("inciso"):
        inc = m.group("inciso").upper() if m.group("inciso").isalpha() else m.group("inciso")
        partes.append(f"inc. {inc}")
    diploma = _diploma(m.group("diploma"))
    corpo = ", ".join(partes)
    if diploma:
        liga = "da" if diploma in {"CF", "CLT"} else "do"
        if "," in corpo:
            return f"{corpo}, {liga} {diploma}"
        return f"{corpo} {liga} {diploma}"
    return corpo
