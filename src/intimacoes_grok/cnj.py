"""Validação do número do processo no padrão do CNJ.

O dígito verificador segue a Resolução CNJ n. 65/2008: o número de 20
algarismos NNNNNNNAAAAJTROOOO (sem os dois dígitos verificadores) é
multiplicado por 100, toma-se o resto da divisão por 97 e o dígito é
``98 - resto``. Equivale a exigir que o número de 22 algarismos (já com
o DV) seja congruente a 1 módulo 97.

Formato canônico: ``NNNNNNN-DD.AAAA.J.TR.OOOO``.
"""

from __future__ import annotations

import re
from typing import NamedTuple

_COM_PONTUACAO = re.compile(
    r"\b(\d{7})-(\d{2})\.(\d{4})\.(\d)\.(\d{2})\.(\d{4})\b"
)
_SO_DIGITOS = re.compile(r"(?<!\d)(\d{20})(?!\d)")


class NumeroCNJ(NamedTuple):
    """Partes de um número CNJ, com ou sem pontuação na origem."""

    sequencial: int
    dv: int
    ano: int
    segmento: int
    tribunal: int
    origem: int
    original: str

    @property
    def formatado(self) -> str:
        return (
            f"{self.sequencial:07d}-{self.dv:02d}.{self.ano:04d}."
            f"{self.segmento}.{self.tribunal:02d}.{self.origem:04d}"
        )

    @property
    def base(self) -> str:
        """Os 20 algarismos sem o dígito verificador."""
        return (
            f"{self.sequencial:07d}{self.ano:04d}"
            f"{self.segmento}{self.tribunal:02d}{self.origem:04d}"
        )


def calcular_dv(
    sequencial: int,
    ano: int,
    segmento: int,
    tribunal: int,
    origem: int,
) -> int:
    """Calcula o dígito verificador da Resolução CNJ n. 65/2008."""
    base = f"{sequencial:07d}{ano:04d}{segmento}{tribunal:02d}{origem:04d}"
    return 98 - (int(base) * 100 % 97)


def _de_grupos(
    sequencial: str,
    dv: str,
    ano: str,
    segmento: str,
    tribunal: str,
    origem: str,
    original: str,
) -> NumeroCNJ:
    return NumeroCNJ(
        sequencial=int(sequencial),
        dv=int(dv),
        ano=int(ano),
        segmento=int(segmento),
        tribunal=int(tribunal),
        origem=int(origem),
        original=original,
    )


def analisar_cnj(texto: str) -> NumeroCNJ | None:
    """Extrai o primeiro número CNJ encontrado no texto, ou ``None``."""
    if not texto:
        return None
    candidato = texto.strip()
    encontrado = _COM_PONTUACAO.search(candidato)
    if encontrado:
        return _de_grupos(*encontrado.groups(), original=encontrado.group(0))

    compacto = re.sub(r"[\s.\-]", "", candidato)
    encontrado = _SO_DIGITOS.search(compacto)
    if encontrado:
        digitos = encontrado.group(1)
        return _de_grupos(
            digitos[0:7],
            digitos[7:9],
            digitos[9:13],
            digitos[13:14],
            digitos[14:16],
            digitos[16:20],
            original=candidato if len(candidato) <= 25 else digitos,
        )
    return None


def validar_cnj(texto: str) -> bool:
    """Indica se o texto contém (ou é) um número CNJ com dígito verificador correto."""
    numero = analisar_cnj(texto)
    if numero is None:
        return False
    esperado = calcular_dv(
        numero.sequencial, numero.ano, numero.segmento, numero.tribunal, numero.origem
    )
    return numero.dv == esperado


def formatar_cnj(texto: str) -> str | None:
    """Devolve o número no formato canônico, ou ``None`` se não for reconhecível."""
    numero = analisar_cnj(texto)
    return None if numero is None else numero.formatado
