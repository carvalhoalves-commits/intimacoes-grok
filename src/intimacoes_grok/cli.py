"""Interface de linha de comando de ``intimacoes-grok``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from intimacoes_grok import __version__
from intimacoes_grok.analise import analisar
from intimacoes_grok.client import (
    DEFAULT_MODEL,
    DEFAULT_RETRIES,
    DEFAULT_TIMEOUT,
    ENV_MODEL,
    GrokConfigError,
    GrokError,
    HttpGrokClient,
    MockGrokClient,
)


def _montar_analisador() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="intimacoes-grok",
        description=(
            "Lê o texto de uma intimação ou publicação (DJEN, PJe), extrai os "
            "dados com a API do Grok e calcula o vencimento do prazo pelo "
            "CPC/2015, com a biblioteca prazos-cpc."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"intimacoes-grok {__version__}",
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    analisar_cmd = sub.add_parser(
        "analisar",
        help="Analisar o texto de uma intimação ou publicação e calcular o prazo.",
    )
    origem = analisar_cmd.add_mutually_exclusive_group()
    origem.add_argument(
        "arquivo",
        nargs="?",
        help="Arquivo de texto (use - para ler a entrada padrão).",
    )
    origem.add_argument(
        "--texto",
        help="Texto da intimação passado diretamente na linha de comando.",
    )
    analisar_cmd.add_argument(
        "--offline",
        action="store_true",
        help="Não chama a API: usa um extrator local (mock) sem acesso à rede.",
    )
    analisar_cmd.add_argument(
        "--model",
        default=None,
        help=(
            f"Modelo da API do Grok (padrão: variável {ENV_MODEL} ou {DEFAULT_MODEL})."
        ),
    )
    analisar_cmd.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help=f"Tempo limite de cada chamada, em segundos (padrão: {DEFAULT_TIMEOUT:.0f}).",
    )
    analisar_cmd.add_argument(
        "--retries",
        type=int,
        default=DEFAULT_RETRIES,
        help=f"Número de tentativas em caso de falha transitória (padrão: {DEFAULT_RETRIES}).",
    )
    analisar_cmd.add_argument(
        "--dobro",
        action="store_true",
        help="Contar o prazo em dobro (arts. 180, 183, 186 ou 229 do CPC).",
    )
    analisar_cmd.add_argument(
        "--feriados-locais",
        metavar="ARQUIVO",
        help="Arquivo com feriados locais (uma data ISO por linha), passado ao prazos-cpc.",
    )
    saida = analisar_cmd.add_mutually_exclusive_group()
    saida.add_argument(
        "--json",
        action="store_true",
        help="Imprimir apenas o JSON (sem o resumo em português).",
    )
    saida.add_argument(
        "--resumo",
        action="store_true",
        help="Imprimir apenas o resumo em português (sem o JSON).",
    )
    return parser


def _ler_texto(args: argparse.Namespace) -> str:
    if args.texto is not None:
        return args.texto
    if not args.arquivo:
        if sys.stdin.isatty():
            raise ValueError(
                "Informe um arquivo, use --texto, ou redirecione o conteúdo para a entrada padrão."
            )
        return sys.stdin.read()
    if args.arquivo == "-":
        return sys.stdin.read()
    caminho = Path(args.arquivo)
    try:
        return caminho.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"Não foi possível ler {caminho}: {exc}") from exc


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada da CLI. Retorna código de saída no estilo Unix."""
    parser = _montar_analisador()
    args = parser.parse_args(argv)

    try:
        texto = _ler_texto(args)
    except ValueError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2

    if args.offline:
        cliente: HttpGrokClient | MockGrokClient = MockGrokClient()
    else:
        try:
            cliente = HttpGrokClient(timeout=args.timeout, retries=args.retries, model=args.model)
        except GrokConfigError as exc:
            print(f"erro: {exc}", file=sys.stderr)
            return 2

    try:
        resultado = analisar(
            texto,
            cliente=cliente,
            model=args.model,
            dobro=args.dobro,
            feriados_locais=args.feriados_locais,
        )
    except ValueError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2
    except GrokError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(resultado.json())
    elif args.resumo:
        print(resultado.resumo())
    else:
        print(resultado.resumo())
        print()
        print(resultado.json())
    return 0


if __name__ == "__main__":
    sys.exit(main())
