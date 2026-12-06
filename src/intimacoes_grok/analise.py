"""Orquestra a extração pelo Grok e o cálculo do prazo pelo prazos-cpc."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from prazos_cpc import ResultadoPrazo, calcular_prazo

from intimacoes_grok.client import GrokClient
from intimacoes_grok.cnj import formatar_cnj, validar_cnj
from intimacoes_grok.modelos import Extracao, Parte
from intimacoes_grok.base_legal import normalizar_base_legal
from intimacoes_grok.prompt import carregar_prompt

_CERCA_JSON = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)


@dataclass(frozen=True)
class AnaliseIntimacao:
    """Resultado completo: extração, prazo calculado e avisos."""

    extracao: Extracao
    prazo: ResultadoPrazo | None = None
    erro_prazo: str | None = None

    def resumo(self) -> str:
        """Relatório em português para leitura humana."""
        ext = self.extracao
        linhas = [
            "Análise da intimação (resultado auxiliar — confira antes de usar)",
            "",
        ]
        linhas.append(f"Tribunal:                 {ext.tribunal or 'não identificado'}")
        if ext.numero_processo:
            if ext.numero_processo_valido is True:
                situacao = "dígito verificador CNJ válido"
            elif ext.numero_processo_valido is False:
                situacao = "dígito verificador CNJ INVÁLIDO"
            else:
                situacao = "formato CNJ não reconhecido"
            linhas.append(f"Processo:                 {ext.numero_processo} ({situacao})")
        else:
            linhas.append("Processo:                 não identificado")
        if ext.partes:
            descricao = "; ".join(f"{p.polo}: {p.nome}" for p in ext.partes)
            linhas.append(f"Partes:                   {descricao}")
        else:
            linhas.append("Partes:                   não identificadas")
        linhas.append(f"Ato:                      {ext.tipo_de_ato or 'não identificado'}")
        linhas.append(
            f"Providência exigida:      {ext.providencia_exigida or 'não identificada'}"
        )
        if ext.prazo_em_dias is not None:
            base = f" ({ext.base_legal})" if ext.base_legal else ""
            linhas.append(f"Prazo legal indicado:     {ext.prazo_em_dias} dia(s){base}")
        else:
            linhas.append("Prazo legal indicado:     não identificado")

        if self.prazo is not None:
            linhas.append("")
            linhas.append(self.prazo.descrever())
        elif self.erro_prazo:
            linhas.append("")
            linhas.append(f"Cálculo do prazo:         {self.erro_prazo}")

        if ext.avisos:
            linhas.append("")
            linhas.append("Avisos:")
            for aviso in ext.avisos:
                linhas.append(f"- {aviso}")

        linhas.append("")
        linhas.append(
            "AVISO: Este resultado é apenas um auxílio. O advogado deve conferir "
            "o texto da intimação, o prazo aplicável, o calendário do tribunal e "
            "eventuais feriados locais antes de qualquer ato ou protocolo."
        )
        return "\n".join(linhas)

    def para_dicionario(self) -> dict[str, Any]:
        carga: dict[str, Any] = {"extracao": self.extracao.para_dicionario()}
        if self.prazo is not None:
            carga["prazo"] = {
                "disponibilizacao": (
                    self.prazo.disponibilizacao.isoformat()
                    if self.prazo.disponibilizacao
                    else None
                ),
                "publicacao": self.prazo.publicacao.isoformat(),
                "inicio": self.prazo.inicio.isoformat(),
                "vencimento": self.prazo.vencimento.isoformat(),
                "dias": self.prazo.dias,
                "dobro": self.prazo.dobro,
                "dias_contados": [dia.isoformat() for dia in self.prazo.dias_contados],
            }
        else:
            carga["prazo"] = None
        carga["erro_prazo"] = self.erro_prazo
        return carga

    def json(self, *, indent: int = 2) -> str:
        return json.dumps(self.para_dicionario(), ensure_ascii=False, indent=indent)


def analisar(
    texto: str,
    *,
    cliente: GrokClient,
    model: str | None = None,
    dobro: bool = False,
    feriados_locais: str | None = None,
) -> AnaliseIntimacao:
    """Extrai os dados do texto e, se possível, calcula o vencimento do prazo."""
    if not texto or not texto.strip():
        raise ValueError("Informe o texto da intimação ou publicação.")

    mensagens = [
        {"role": "system", "content": carregar_prompt()},
        {
            "role": "user",
            "content": (
                "Extraia os dados estruturados da intimação ou publicação a seguir.\n\n"
                + texto.strip()
            ),
        },
    ]
    bruto = cliente.completar(mensagens, model=model)
    dados = _carregar_json(bruto)
    extracao = _montar_extracao(dados)
    prazo, erro = _calcular(extracao, dobro=dobro, feriados_locais=feriados_locais)
    return AnaliseIntimacao(extracao=extracao, prazo=prazo, erro_prazo=erro)


def _carregar_json(bruto: str) -> dict[str, Any]:
    texto = bruto.strip()
    cerca = _CERCA_JSON.search(texto)
    if cerca:
        texto = cerca.group(1).strip()
    try:
        dados = json.loads(texto)
    except json.JSONDecodeError as exc:
        raise ValueError(
            "A resposta do modelo não é um JSON válido. Tente outra vez ou use --offline."
        ) from exc
    if not isinstance(dados, dict):
        raise ValueError("A resposta do modelo não é um objeto JSON.")
    return dados


def _parse_data(valor: Any) -> date | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    texto = str(valor).strip()
    if not texto or texto.lower() in {"null", "none"}:
        return None
    try:
        return date.fromisoformat(texto[:10])
    except ValueError:
        m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", texto)
        if not m:
            return None
        dia, mes, ano = m.groups()
        try:
            return date(int(ano), int(mes), int(dia))
        except ValueError:
            return None


def _parse_prazo(valor: Any) -> int | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        return valor if valor > 0 else None
    try:
        numero = int(str(valor).strip())
    except (TypeError, ValueError):
        return None
    return numero if numero > 0 else None


def _parse_texto(valor: Any) -> str | None:
    if valor is None:
        return None
    texto = str(valor).strip()
    return texto or None


def _montar_extracao(dados: dict[str, Any]) -> Extracao:
    avisos: list[str] = []
    numero_bruto = _parse_texto(dados.get("numero_processo"))
    numero = None
    valido: bool | None = None
    if numero_bruto:
        formatado = formatar_cnj(numero_bruto)
        numero = formatado or numero_bruto
        if formatado:
            valido = validar_cnj(formatado)
            if not valido:
                avisos.append(
                    "O número do processo não passou na verificação do dígito "
                    "verificador do CNJ (Resolução n. 65/2008). Confira a transcrição."
                )
        else:
            valido = False
            avisos.append(
                "O número do processo não está no formato CNJ "
                "(NNNNNNN-DD.AAAA.J.TR.OOOO)."
            )

    partes: list[Parte] = []
    brutas = dados.get("partes") or []
    if isinstance(brutas, list):
        for item in brutas:
            if not isinstance(item, dict):
                continue
            nome = _parse_texto(item.get("nome"))
            polo = _parse_texto(item.get("polo")) or "parte"
            if nome:
                partes.append(Parte(polo=polo, nome=nome))

    data_disp = _parse_data(dados.get("data_disponibilizacao"))
    data_pub = _parse_data(dados.get("data_publicacao"))
    if dados.get("data_disponibilizacao") and data_disp is None:
        avisos.append("Não foi possível interpretar a data de disponibilização.")
    if dados.get("data_publicacao") and data_pub is None:
        avisos.append("Não foi possível interpretar a data de publicação/intimação.")

    return Extracao(
        tribunal=_parse_texto(dados.get("tribunal")),
        numero_processo=numero,
        numero_processo_valido=valido,
        partes=tuple(partes),
        tipo_de_ato=_parse_texto(dados.get("tipo_de_ato")),
        providencia_exigida=_parse_texto(dados.get("providencia_exigida")),
        prazo_em_dias=_parse_prazo(dados.get("prazo_em_dias")),
        base_legal=normalizar_base_legal(dados.get("base_legal")),
        data_disponibilizacao=data_disp,
        data_publicacao=data_pub,
        avisos=tuple(avisos),
    )


def _calcular(
    extracao: Extracao,
    *,
    dobro: bool,
    feriados_locais: str | None,
) -> tuple[ResultadoPrazo | None, str | None]:
    if extracao.prazo_em_dias is None:
        return None, "Não há prazo em dias identificável no texto; o vencimento não foi calculado."
    if extracao.data_disponibilizacao is None and extracao.data_publicacao is None:
        return None, (
            "Não há data de disponibilização nem de publicação/intimação; "
            "o vencimento não foi calculado."
        )
    try:
        resultado = calcular_prazo(
            extracao.prazo_em_dias,
            disponibilizacao=extracao.data_disponibilizacao,
            publicacao=extracao.data_publicacao,
            dobro=dobro,
            feriados_locais=feriados_locais,
        )
    except ValueError as exc:
        return None, str(exc)
    return resultado, None
