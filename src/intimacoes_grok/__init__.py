"""intimacoes-grok: extração de intimações com a API do Grok e cálculo de prazo."""

from intimacoes_grok.analise import AnaliseIntimacao, analisar
from intimacoes_grok.client import HttpGrokClient, MockGrokClient
from intimacoes_grok.base_legal import normalizar_base_legal
from intimacoes_grok.cnj import formatar_cnj, validar_cnj
from intimacoes_grok.modelos import Extracao, Parte

__version__ = "0.1.1"
__all__ = [
    "AnaliseIntimacao",
    "Extracao",
    "HttpGrokClient",
    "MockGrokClient",
    "Parte",
    "analisar",
    "formatar_cnj",
    "normalizar_base_legal",
    "validar_cnj",
    "__version__",
]
