"""Permite executar ``python -m intimacoes_grok``."""

from __future__ import annotations

import sys

from intimacoes_grok.cli import main

if __name__ == "__main__":
    sys.exit(main())
