"""Provedores de livros e textos sagrados.

Expõe a API pública mínima do package (``Book``, ``Passage``, ``Provider``,
``ProviderError`` e ``provider_from_api_url``). Os imports dos módulos
concretos são estáticos para preencher o registo de provedores no arranque
e para que o PyInstaller os inclua no executável.
"""

from __future__ import annotations

from functools import lru_cache

from models.books import gutenberg as _gutenberg  # noqa: F401
from models.books import mediawiki as _mediawiki  # noqa: F401
from models.books import providers as _providers  # noqa: F401
from models.books.base import Book, Passage, Provider, ProviderError


@lru_cache(maxsize=64)
def provider_from_api_url(api_url: str) -> Provider | None:
    """Devolve o provedor correspondente à URL da flag ``book`` em religions.json."""
    return Provider.from_url(api_url)
