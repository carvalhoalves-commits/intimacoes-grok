"""Estruturas de dados da extração e do resultado da análise."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any


@dataclass(frozen=True)
class Parte:
    """Uma parte processual identificada no texto."""

    polo: str
    nome: str

    def para_dicionario(self) -> dict[str, str]:
        return {"polo": self.polo, "nome": self.nome}


@dataclass(frozen=True)
class Extracao:
    """Dados estruturados extraídos do texto da intimação."""

    tribunal: str | None = None
    numero_processo: str | None = None
    numero_processo_valido: bool | None = None
    partes: tuple[Parte, ...] = ()
    tipo_de_ato: str | None = None
    providencia_exigida: str | None = None
    prazo_em_dias: int | None = None
    base_legal: str | None = None
    data_disponibilizacao: date | None = None
    data_publicacao: date | None = None
    avisos: tuple[str, ...] = field(default_factory=tuple)

    def para_dicionario(self) -> dict[str, Any]:
        return {
            "tribunal": self.tribunal,
            "numero_processo": self.numero_processo,
            "numero_processo_valido": self.numero_processo_valido,
            "partes": [parte.para_dicionario() for parte in self.partes],
            "tipo_de_ato": self.tipo_de_ato,
            "providencia_exigida": self.providencia_exigida,
            "prazo_em_dias": self.prazo_em_dias,
            "base_legal": self.base_legal,
            "data_disponibilizacao": (
                self.data_disponibilizacao.isoformat() if self.data_disponibilizacao else None
            ),
            "data_publicacao": (
                self.data_publicacao.isoformat() if self.data_publicacao else None
            ),
            "avisos": list(self.avisos),
        }
