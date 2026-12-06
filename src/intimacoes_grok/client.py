"""Clientes da API do Grok (xAI) e modo offline.

A API é chamada no endpoint compatível com o OpenAI Chat Completions:
``POST https://api.x.ai/v1/chat/completions``. A chave vem da variável
de ambiente ``XAI_API_KEY`` (ou do parâmetro ``api_key``). O modelo
padrão é ``grok-4.7`` e pode ser trocado por ``XAI_MODEL`` ou pelo
argumento ``model``.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Protocol
from urllib.parse import urljoin

DEFAULT_MODEL = "grok-4.7"
DEFAULT_BASE_URL = "https://api.x.ai/v1"
DEFAULT_TIMEOUT = 60.0
DEFAULT_RETRIES = 3
ENV_API_KEY = "XAI_API_KEY"
ENV_MODEL = "XAI_MODEL"
ENV_BASE_URL = "XAI_API_BASE"


class GrokError(Exception):
    """Erro genérico na comunicação com a API do Grok."""


class GrokConfigError(GrokError):
    """Configuração ausente ou inválida (por exemplo, falta a chave)."""


class GrokTimeoutError(GrokError):
    """A requisição excedeu o tempo limite."""


class GrokAPIError(GrokError):
    """A API recusou a requisição ou devolveu uma resposta inválida."""

    def __init__(self, mensagem: str, *, status: int | None = None) -> None:
        super().__init__(mensagem)
        self.status = status


class GrokClient(Protocol):
    """Contrato mínimo usado pela análise: devolve o conteúdo textual."""

    def completar(self, mensagens: list[dict[str, str]], *, model: str | None = None) -> str:
        """Envia as mensagens e devolve o texto da resposta do modelo."""


def _redigir(texto: str, segredo: str | None) -> str:
    if not segredo:
        return texto
    return texto.replace(segredo, "[REDACTED]")


def _ler_conteudo_chat(carga: dict[str, Any]) -> str:
    escolhas = carga.get("choices") or []
    if not escolhas:
        raise GrokAPIError("A API não devolveu nenhuma escolha de resposta.")
    mensagem = escolhas[0].get("message") or {}
    conteudo = mensagem.get("content")
    if isinstance(conteudo, list):
        partes = []
        for item in conteudo:
            if isinstance(item, dict) and item.get("type") in {"text", "output_text"}:
                partes.append(item.get("text") or "")
            elif isinstance(item, str):
                partes.append(item)
        conteudo = "".join(partes)
    if not isinstance(conteudo, str) or not conteudo.strip():
        raise GrokAPIError("A API devolveu uma resposta sem conteúdo textual.")
    return conteudo


class HttpGrokClient:
    """Cliente HTTP da API Chat Completions da xAI, com tentativas e tempo limite."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        retries: int = DEFAULT_RETRIES,
        opener: Callable[[urllib.request.Request, float], Any] | None = None,
        pausa: Callable[[float], None] | None = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else os.environ.get(ENV_API_KEY, "")
        self.base_url = (
            (base_url or os.environ.get(ENV_BASE_URL) or DEFAULT_BASE_URL).rstrip("/") + "/"
        )
        self.model = model or os.environ.get(ENV_MODEL) or DEFAULT_MODEL
        self.timeout = float(timeout)
        self.retries = max(1, int(retries))
        self._opener = opener
        self._pausa = pausa or time.sleep
        if not self.api_key:
            raise GrokConfigError(
                "Informe a chave da API do Grok pela variável de ambiente "
                "XAI_API_KEY ou pelo parâmetro api_key."
            )

    def completar(self, mensagens: list[dict[str, str]], *, model: str | None = None) -> str:
        corpo = {
            "model": model or self.model,
            "messages": mensagens,
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }
        dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        url = urljoin(self.base_url, "chat/completions")
        requisicao = urllib.request.Request(
            url,
            data=dados,
            method="POST",
            headers={
                "Content-Type": "application/json; charset=utf-8",
                "Authorization": f"Bearer {self.api_key}",
                "User-Agent": "intimacoes-grok/0.1.0",
            },
        )

        ultimo_erro: Exception | None = None
        tentativas = self.retries
        for tentativa in range(1, tentativas + 1):
            try:
                return self._uma_chamada(requisicao)
            except GrokAPIError as exc:
                ultimo_erro = exc
                if exc.status is not None and exc.status < 500 and exc.status != 429:
                    raise
                if tentativa >= tentativas:
                    raise
            except GrokTimeoutError as exc:
                ultimo_erro = exc
                if tentativa >= tentativas:
                    raise
            espera = min(8.0, 0.5 * (2 ** (tentativa - 1)))
            self._pausa(espera)
        assert ultimo_erro is not None
        raise ultimo_erro

    def _uma_chamada(self, requisicao: urllib.request.Request) -> str:
        abrir = self._opener or (lambda req, timeout: urllib.request.urlopen(req, timeout=timeout))
        try:
            with abrir(requisicao, self.timeout) as resposta:
                bruto = resposta.read()
                status = getattr(resposta, "status", None) or resposta.getcode()
        except TimeoutError as exc:
            raise GrokTimeoutError(
                f"A chamada à API do Grok excedeu {self.timeout:.0f}s."
            ) from exc
        except urllib.error.HTTPError as exc:
            detalhe = _redigir(_ler_corpo_erro(exc), self.api_key)
            status = exc.code
            mensagem = f"A API do Grok devolveu HTTP {status}"
            if detalhe:
                mensagem = f"{mensagem}: {detalhe}"
            raise GrokAPIError(mensagem, status=status) from exc
        except urllib.error.URLError as exc:
            motivo = exc.reason
            if isinstance(motivo, TimeoutError) or "timed out" in str(motivo).lower():
                raise GrokTimeoutError(
                    f"A chamada à API do Grok excedeu {self.timeout:.0f}s."
                ) from exc
            raise GrokAPIError(_redigir(f"Falha de rede ao chamar a API do Grok: {motivo}", self.api_key)) from exc

        if status and int(status) >= 400:
            raise GrokAPIError(
                _redigir(f"A API do Grok devolveu HTTP {status}", self.api_key),
                status=int(status),
            )
        try:
            carga = json.loads(bruto.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise GrokAPIError("A API do Grok devolveu um corpo que não é JSON.") from exc
        if not isinstance(carga, dict):
            raise GrokAPIError("A API do Grok devolveu um JSON inesperado.")
        if carga.get("error"):
            raise GrokAPIError(_redigir(f"A API do Grok recusou a requisição: {carga['error']}", self.api_key))
        return _ler_conteudo_chat(carga)


def _ler_corpo_erro(exc: urllib.error.HTTPError) -> str:
    try:
        corpo = exc.read().decode("utf-8", errors="replace")
    except Exception:
        return ""
    corpo = corpo.strip()
    if not corpo:
        return ""
    try:
        carga = json.loads(corpo)
    except json.JSONDecodeError:
        return corpo[:400]
    erro = carga.get("error", carga)
    if isinstance(erro, dict):
        return str(erro.get("message") or erro)[:400]
    return str(erro)[:400]


_RE_DATA_ISO = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_RE_DATA_BR = re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b")
_RE_PRAZO = re.compile(
    r"prazo.{0,80}?(\d{1,3})\s*(?:\([^)]{0,30}\)\s*)?dias",
    re.IGNORECASE | re.DOTALL,
)
_RE_ARTIGO = re.compile(
    r"(art(?:igo|\.)?\s*[\d.]+(?:\s*,?\s*(?:§|par[aá]grafo)\s*\d+º?)?(?:\s*,?\s*(?:do|da)\s+[A-Za-zÇçÁáÉéÍíÓóÚú.]+)?)",
    re.IGNORECASE,
)
_RE_CAMPO = re.compile(
    r"^(Tribunal|Ato|Providência|Providencia|Disponibilização|Disponibilizacao|"
    r"Publicação|Publicacao|Intimação|Intimacao)\s*:\s*(.+)$",
    re.IGNORECASE,
)
_RE_PARTE = re.compile(
    r"^(Autor|Réu|Reu|Apelante|Apelado|Agravante|Agravado|Embargante|"
    r"Embargado|Exequente|Executado|Reclamante|Reclamada|Impetrante|"
    r"Impetrado|Querelante|Querelado)\s*:\s*(.+)$",
    re.IGNORECASE,
)
_RE_PROCESSO = re.compile(
    r"(?:Processo(?:\s+n[ºo°]?)?|n[ºo°])\s*[:.]?\s*([0-9.\-]+)",
    re.IGNORECASE,
)


def _data_do_texto(texto: str) -> str | None:
    encontrado = _RE_DATA_ISO.search(texto)
    if encontrado:
        return encontrado.group(1)
    encontrado = _RE_DATA_BR.search(texto)
    if encontrado:
        dia, mes, ano = encontrado.groups()
        return f"{ano}-{mes}-{dia}"
    return None


class MockGrokClient:
    """Cliente offline que não acessa a rede.

    Se ``resposta`` for uma string ou um dicionário, esse valor é
    devolvido. Se for uma função, ela recebe as mensagens e devolve o
    JSON. Se for omitida, o cliente aplica um extrator heurístico
    determinístico, suficiente para os exemplos do repositório e para
    testes sem rede.
    """

    def __init__(self, resposta: str | dict[str, Any] | Callable[..., str] | None = None) -> None:
        self.resposta = resposta
        self.chamadas: list[list[dict[str, str]]] = []

    def completar(self, mensagens: list[dict[str, str]], *, model: str | None = None) -> str:
        del model
        self.chamadas.append(mensagens)
        if callable(self.resposta):
            return self.resposta(mensagens)
        if isinstance(self.resposta, dict):
            return json.dumps(self.resposta, ensure_ascii=False)
        if isinstance(self.resposta, str):
            return self.resposta
        texto_usuario = ""
        for mensagem in reversed(mensagens):
            if mensagem.get("role") == "user":
                texto_usuario = mensagem.get("content") or ""
                break
        return json.dumps(extrair_heuristicamente(texto_usuario), ensure_ascii=False)


def extrair_heuristicamente(texto: str) -> dict[str, Any]:
    """Extrator local e determinístico, usado apenas no modo offline."""
    from intimacoes_grok.cnj import formatar_cnj

    tribunal = None
    tipo = None
    providencia = None
    disponibilizacao = None
    publicacao = None
    partes: list[dict[str, str]] = []

    for linha in texto.splitlines():
        bruta = linha.strip()
        if not bruta or bruta.startswith("#"):
            continue
        campo = _RE_CAMPO.match(bruta)
        if campo:
            nome, valor = campo.group(1).lower(), campo.group(2).strip()
            if nome == "tribunal":
                tribunal = valor
            elif nome == "ato":
                tipo = valor
            elif nome in {"providência", "providencia"}:
                providencia = valor
            elif nome in {"disponibilização", "disponibilizacao"}:
                disponibilizacao = _data_do_texto(valor)
            elif nome in {"publicação", "publicacao", "intimação", "intimacao"}:
                publicacao = _data_do_texto(valor)
            continue
        parte = _RE_PARTE.match(bruta)
        if parte:
            partes.append({"polo": parte.group(1).lower().replace("reu", "réu"), "nome": parte.group(2).strip()})
            continue
        if tribunal is None and re.search(r"\b(Tribunal|TJ[A-Z]{1,3}|TRF|TRT|STJ|STF|TST)\b", bruta):
            tribunal = bruta

    numero = None
    proc = _RE_PROCESSO.search(texto)
    if proc:
        numero = formatar_cnj(proc.group(1)) or proc.group(1).strip()
    if numero is None:
        numero = formatar_cnj(texto)

    prazo = None
    encontrado_prazo = _RE_PRAZO.search(texto)
    if encontrado_prazo:
        prazo = int(encontrado_prazo.group(1))

    from intimacoes_grok.base_legal import normalizar_base_legal

    base = None
    encontrado_art = _RE_ARTIGO.search(texto)
    if encontrado_art:
        base = normalizar_base_legal(encontrado_art.group(1))

    if tipo is None:
        baixo = texto.lower()
        if "embargos de declaração" in baixo:
            tipo = "Intimação para oposição de embargos de declaração"
        elif "contestação" in baixo or "contestacao" in baixo:
            tipo = "Intimação para apresentar contestação"
        elif "apelação" in baixo or "apelacao" in baixo:
            tipo = "Intimação sobre sentença / prazo de apelação"

    if disponibilizacao is None:
        for linha in texto.splitlines():
            if re.search(r"disponibiliz", linha, re.IGNORECASE):
                disponibilizacao = _data_do_texto(linha)
                break
    if publicacao is None:
        for linha in texto.splitlines():
            if re.search(r"publica[cç][aã]o|intima[cç][aã]o em", linha, re.IGNORECASE):
                publicacao = _data_do_texto(linha)
                if publicacao:
                    break

    return {
        "tribunal": tribunal,
        "numero_processo": numero,
        "partes": partes,
        "tipo_de_ato": tipo,
        "providencia_exigida": providencia,
        "prazo_em_dias": prazo,
        "base_legal": base,
        "data_disponibilizacao": disponibilizacao,
        "data_publicacao": publicacao,
    }
